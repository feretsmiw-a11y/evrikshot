import { shade, roundRect } from './utils.js';

const STOCKED = new Set(['smg', 'rifle', 'shotgun', 'sniper', 'marksman', 'crossbow', 'lmg']);
const OPTIC = new Set(['sniper', 'marksman']);
const CURVED_MAG = new Set(['rifle', 'marksman']);
const WEAPON_SPRITES = new Map();
const MAX_WEAPON_SPRITES = 96;

function polygon(ctx, points, fill, outline, lineWidth) {
  ctx.beginPath();
  ctx.moveTo(points[0][0], points[0][1]);
  for (let i = 1; i < points.length; i++) ctx.lineTo(points[i][0], points[i][1]);
  ctx.closePath();
  ctx.fillStyle = fill;
  ctx.fill();
  if (outline) {
    ctx.strokeStyle = outline;
    ctx.lineWidth = lineWidth;
    ctx.stroke();
  }
}

/** Draw a shared, readable weapon silhouette in local +X shooting direction. */
export function drawWeaponModel(ctx, weapon, x, y, length) {
  if (!weapon?.stats || !Number.isFinite(length) || length <= 0) return;
  const id = weapon.id;
  const s = length / 40;
  const h = Math.max(3.6, 6 * s);
  const dark = '#141b26';
  const shell = '#2c3748';
  const mid = '#46566c';
  const light = '#8d9eb3';
  const accent = weapon.color || '#f4c55b';
  const stock = STOCKED.has(id);
  const left = x;
  const right = x + length;
  const cy = y;
  const bodyX = left + length * (stock ? 0.18 : 0.06);
  const bodyW = length * (id === 'pistol' ? 0.56 : id === 'deagle' ? 0.6 : 0.43);
  const bodyH = id === 'deagle' || id === 'lmg' ? h * 1.18 : h;
  const bodyY = cy - bodyH / 2;
  const muzzleStart = left + length * (id === 'pistol' ? 0.62 : id === 'deagle' ? 0.68 : 0.64);

  ctx.lineJoin = 'round';
  ctx.lineCap = 'round';

  // Stocks are separate from the receiver so rifles read as long arms at a glance.
  if (stock) {
    polygon(ctx, [
      [left, cy - h * 0.35], [left + length * 0.11, cy - h * 0.52],
      [bodyX + length * 0.02, cy - h * 0.34], [bodyX + length * 0.02, cy + h * 0.34],
      [left + length * 0.12, cy + h * 0.5], [left, cy + h * 0.28],
    ], shell, dark, Math.max(0.8, s * 1.3));
    ctx.strokeStyle = light;
    ctx.lineWidth = Math.max(0.7, s * 0.8);
    ctx.beginPath();
    ctx.moveTo(left + length * 0.035, cy - h * 0.23);
    ctx.lineTo(bodyX, cy - h * 0.2);
    ctx.moveTo(left + length * 0.035, cy + h * 0.18);
    ctx.lineTo(bodyX, cy + h * 0.19);
    ctx.stroke();
  }

  // Barrel, muzzle ring, and a narrow steel highlight.
  roundRect(ctx, muzzleStart, cy - h * 0.19, right - muzzleStart, h * 0.38, h * 0.12);
  ctx.fillStyle = dark;
  ctx.fill();
  ctx.fillStyle = mid;
  ctx.fillRect(muzzleStart + 1, cy - h * 0.13, Math.max(1, right - muzzleStart - 3), h * 0.13);
  ctx.fillStyle = light;
  ctx.fillRect(muzzleStart + length * 0.05, cy - h * 0.14, Math.max(1, (right - muzzleStart) * 0.56), Math.max(0.7, h * 0.06));
  ctx.fillStyle = dark;
  ctx.fillRect(right - Math.max(1.5, s * 1.6), cy - h * 0.28, Math.max(1.5, s * 1.6), h * 0.56);
  // Machined muzzle brake: a steel collar, two ports and a narrow bore highlight.
  ctx.fillStyle = shell;
  ctx.fillRect(right - Math.max(3, s * 3.4), cy - h * 0.3, Math.max(1, s * 0.7), h * 0.6);
  ctx.fillStyle = '#0b1018';
  for (const portY of [-0.13, 0.08]) {
    ctx.fillRect(right - Math.max(2.5, s * 2.7), cy + h * portY, Math.max(1, s * 0.9), Math.max(0.7, h * 0.08));
  }
  ctx.fillStyle = '#dce7f3';
  ctx.fillRect(right - Math.max(1.2, s * 1.25), cy - h * 0.18, Math.max(0.6, s * 0.45), h * 0.36);

  // Main receiver with a raised top plane and a small rarity-colored detail.
  roundRect(ctx, bodyX, bodyY, bodyW, bodyH, Math.max(1, s * 1.8));
  ctx.fillStyle = dark;
  ctx.fill();
  ctx.strokeStyle = '#101620';
  ctx.lineWidth = Math.max(0.8, s * 1.1);
  ctx.stroke();
  roundRect(ctx, bodyX + 1, bodyY + 1, bodyW - 2, bodyH * 0.56, Math.max(0.8, s));
  ctx.fillStyle = shell;
  ctx.fill();
  ctx.fillStyle = mid;
  ctx.fillRect(bodyX + bodyW * 0.12, bodyY + bodyH * 0.18, bodyW * 0.45, Math.max(0.8, h * 0.12));
  ctx.fillStyle = accent;
  ctx.fillRect(bodyX + bodyW * 0.66, bodyY + bodyH * 0.18, Math.max(1, bodyW * 0.16), Math.max(1, h * 0.18));

  // Ejection port, charging handle and receiver pins give every firearm a
  // readable machined side instead of a single flat block.
  const portX = bodyX + bodyW * (id === 'pistol' || id === 'deagle' ? 0.17 : 0.48);
  const portW = Math.max(2.2, bodyW * (id === 'lmg' ? 0.24 : 0.2));
  roundRect(ctx, portX, cy - h * 0.02, portW, Math.max(1.2, h * 0.24), Math.max(0.6, s * 0.55));
  ctx.fillStyle = '#101722';
  ctx.fill();
  ctx.fillStyle = '#8799ad';
  ctx.fillRect(portX + portW * 0.12, cy + h * 0.01, Math.max(0.7, portW * 0.68), Math.max(0.65, h * 0.04));
  ctx.fillStyle = dark;
  ctx.fillRect(portX + portW + h * 0.16, cy - h * 0.08, Math.max(1, s * 1.3), Math.max(1, h * 0.18));
  for (const pinX of [bodyX + bodyW * 0.12, bodyX + bodyW * 0.88]) {
    ctx.beginPath();
    ctx.arc(pinX, cy + bodyH * 0.23, Math.max(0.55, s * 0.42), 0, Math.PI * 2);
    ctx.fillStyle = '#a7b6c8';
    ctx.fill();
    ctx.beginPath();
    ctx.moveTo(pinX - s * 0.3, cy + bodyH * 0.23);
    ctx.lineTo(pinX + s * 0.3, cy + bodyH * 0.23);
    ctx.strokeStyle = '#273345';
    ctx.lineWidth = Math.max(0.45, s * 0.3);
    ctx.stroke();
  }
  if (id === 'pistol' || id === 'deagle') {
    // Rear slide serrations and front sight make handguns distinct from rifles.
    for (let i = 0; i < 4; i++) {
      const sx = bodyX + bodyW * 0.1 + i * Math.max(1.1, s * 1.35);
      ctx.strokeStyle = '#111823';
      ctx.lineWidth = Math.max(0.5, s * 0.45);
      ctx.beginPath();
      ctx.moveTo(sx, bodyY + bodyH * 0.09);
      ctx.lineTo(sx + s * 0.55, bodyY + bodyH * 0.45);
      ctx.stroke();
    }
    ctx.fillStyle = light;
    ctx.fillRect(bodyX + bodyW * 0.08, bodyY - h * 0.12, Math.max(1, s * 1.2), Math.max(1, h * 0.12));
  }

  // Pistol grip, trigger, and trigger guard.
  const gripX = bodyX + bodyW * (id === 'pistol' || id === 'deagle' ? 0.56 : 0.34);
  polygon(ctx, [
    [gripX, cy + bodyH * 0.26], [gripX + h * 0.62, cy + bodyH * 0.22],
    [gripX + h * 0.88, cy + h * 1.35], [gripX + h * 0.24, cy + h * 1.45],
  ], shell, dark, Math.max(0.8, s));
  ctx.strokeStyle = light;
  ctx.lineWidth = Math.max(0.7, s * 0.65);
  ctx.beginPath();
  ctx.moveTo(gripX + h * 0.18, cy + h * 0.48);
  ctx.lineTo(gripX + h * 0.58, cy + h * 1.18);
  ctx.stroke();
  ctx.strokeStyle = dark;
  ctx.lineWidth = Math.max(0.8, s);
  ctx.beginPath();
  ctx.moveTo(gripX - h * 0.16, cy + bodyH * 0.18);
  ctx.quadraticCurveTo(gripX + h * 0.34, cy + h * 1.08, gripX + h * 0.94, cy + bodyH * 0.28);
  ctx.stroke();
  ctx.fillStyle = light;
  ctx.fillRect(gripX + h * 0.18, cy + bodyH * 0.12, Math.max(1, h * 0.12), Math.max(1, h * 0.18));

  // Weapon-specific magazine and receiver features.
  if (id === 'smg') {
    const mx = bodyX + bodyW * 0.56;
    roundRect(ctx, mx, cy + bodyH * 0.3, h * 0.62, h * 1.45, Math.max(0.8, s));
    ctx.fillStyle = dark;
    ctx.fill();
    ctx.fillStyle = mid;
    ctx.fillRect(mx + 1, cy + bodyH * 0.4, Math.max(0.8, h * 0.12), h * 1.13);
  } else if (CURVED_MAG.has(id)) {
    const mx = bodyX + bodyW * 0.48;
    ctx.beginPath();
    ctx.moveTo(mx, cy + bodyH * 0.28);
    ctx.lineTo(mx + h * 0.62, cy + bodyH * 0.36);
    ctx.lineTo(mx + h * 0.95, cy + h * 1.02);
    ctx.quadraticCurveTo(mx + h * 0.9, cy + h * 1.55, mx + h * 0.35, cy + h * 1.65);
    ctx.lineTo(mx - h * 0.18, cy + h * 1.1);
    ctx.closePath();
    ctx.fillStyle = dark;
    ctx.fill();
    ctx.strokeStyle = light;
    ctx.lineWidth = Math.max(0.7, s * 0.75);
    ctx.stroke();
    ctx.fillStyle = mid;
    ctx.fillRect(mx + h * 0.14, cy + h * 0.65, Math.max(0.8, h * 0.12), h * 0.56);
  } else if (id === 'lmg') {
    const mx = bodyX + bodyW * 0.38;
    roundRect(ctx, mx, cy + bodyH * 0.28, bodyW * 0.48, h * 1.25, Math.max(1, s));
    ctx.fillStyle = dark;
    ctx.fill();
    ctx.strokeStyle = light;
    ctx.lineWidth = Math.max(0.8, s * 0.7);
    ctx.stroke();
    ctx.fillStyle = accent;
    ctx.fillRect(mx + bodyW * 0.12, cy + bodyH * 0.44, Math.max(1, bodyW * 0.12), h * 0.82);
  } else if (id === 'shotgun') {
    // Long magazine tube below the barrel plus a ribbed wooden pump.
    roundRect(ctx, muzzleStart - length * 0.1, cy + h * 0.22, right - muzzleStart + length * 0.06, h * 0.22, h * 0.1);
    ctx.fillStyle = dark;
    ctx.fill();
    roundRect(ctx, bodyX + bodyW * 0.7, cy + h * 0.17, bodyW * 0.46, h * 0.5, h * 0.12);
    ctx.fillStyle = shade(accent, -0.28);
    ctx.fill();
    ctx.strokeStyle = dark;
    ctx.lineWidth = Math.max(0.7, s * 0.7);
    ctx.stroke();
  }

  // Compact revolver cylinder makes the heavy sidearm distinct from the pistol.
  if (id === 'deagle') {
    ctx.beginPath();
    ctx.arc(bodyX + bodyW * 0.48, cy + bodyH * 0.22, h * 0.32, 0, Math.PI * 2);
    ctx.fillStyle = mid;
    ctx.fill();
    ctx.strokeStyle = light;
    ctx.lineWidth = Math.max(0.8, s * 0.8);
    ctx.stroke();
    ctx.fillStyle = dark;
    ctx.fillRect(bodyX + bodyW * 0.44, cy + bodyH * 0.22 - h * 0.08, h * 0.18, h * 0.16);
  }

  // Raised optic and top rail distinguish precision rifles from the other guns.
  if (OPTIC.has(id)) {
    const ox = bodyX + bodyW * 0.38;
    roundRect(ctx, ox, cy - h * 1.02, length * 0.2, h * 0.34, h * 0.14);
    ctx.fillStyle = dark;
    ctx.fill();
    ctx.strokeStyle = light;
    ctx.lineWidth = Math.max(0.8, s * 0.7);
    ctx.stroke();
    ctx.fillStyle = accent;
    ctx.fillRect(ox + length * 0.07, cy - h * 0.96, Math.max(1, length * 0.06), h * 0.18);
    ctx.fillStyle = mid;
    ctx.fillRect(bodyX + bodyW * 0.36, cy - h * 0.62, bodyW * 0.44, h * 0.12);
  }
  if (['smg', 'rifle', 'marksman', 'sniper', 'lmg'].includes(id)) {
    ctx.fillStyle = light;
    ctx.fillRect(bodyX + bodyW * 0.2, cy - h * 0.72, bodyW * 0.62, Math.max(0.8, h * 0.1));
    for (let i = 0; i < 3; i++) {
      ctx.fillRect(bodyX + bodyW * (0.28 + i * 0.15), cy - h * 0.9, Math.max(0.7, s * 0.55), h * 0.18);
    }
  }

  // Crossbow limbs and taut string; the bolt runs along the top of its stock.
  if (id === 'crossbow') {
    const limbX = left + length * 0.72;
    ctx.strokeStyle = shade(accent, -0.18);
    ctx.lineWidth = Math.max(1.4, s * 2.1);
    ctx.beginPath();
    ctx.moveTo(limbX, cy - h * 1.75);
    ctx.quadraticCurveTo(limbX + length * 0.13, cy, limbX, cy + h * 1.75);
    ctx.stroke();
    ctx.strokeStyle = light;
    ctx.lineWidth = Math.max(0.8, s * 0.65);
    ctx.beginPath();
    ctx.moveTo(limbX, cy - h * 1.7);
    ctx.lineTo(left + length * 0.45, cy);
    ctx.lineTo(limbX, cy + h * 1.7);
    ctx.stroke();
    ctx.fillStyle = '#f2e4c5';
    ctx.fillRect(left + length * 0.22, cy - Math.max(0.65, s * 0.45), length * 0.54, Math.max(1, s * 0.9));
    polygon(ctx, [
      [right - length * 0.05, cy], [right - length * 0.14, cy - h * 0.28],
      [right - length * 0.14, cy + h * 0.28],
    ], '#f2e4c5', dark, Math.max(0.6, s * 0.5));
  }

  // Folding bipods are visible only on the long-range and support weapons.
  if (id === 'sniper' || id === 'lmg') {
    const bx = left + length * 0.72;
    ctx.strokeStyle = light;
    ctx.lineWidth = Math.max(0.8, s * 0.8);
    ctx.beginPath();
    ctx.moveTo(bx, cy + h * 0.25);
    ctx.lineTo(bx - length * 0.04, cy + h * 1.25);
    ctx.moveTo(bx, cy + h * 0.25);
    ctx.lineTo(bx + length * 0.08, cy + h * 1.25);
    ctx.stroke();
  }
}

function getWeaponSprite(weapon, length) {
  if (typeof document === 'undefined' || typeof document.createElement !== 'function') return null;
  const key = JSON.stringify([weapon.id, weapon.color || '', length]);
  const cached = WEAPON_SPRITES.get(key);
  if (cached) {
    WEAPON_SPRITES.delete(key);
    WEAPON_SPRITES.set(key, cached);
    return cached;
  }

  const scale = Math.max(1, Math.min(2, Number(globalThis.window?.devicePixelRatio) || 1));
  const s = length / 40;
  const h = Math.max(3.6, 6 * s);
  const padX = Math.ceil(Math.max(4, length * 0.025));
  const padY = Math.ceil(Math.max(8, h * 2.1 + 3));
  const width = Math.ceil(length + padX * 2);
  const height = Math.ceil(padY * 2);
  const canvas = document.createElement('canvas');
  canvas.width = Math.ceil(width * scale);
  canvas.height = Math.ceil(height * scale);
  const ctx = canvas.getContext('2d');
  if (!ctx) return null;
  ctx.scale(scale, scale);
  ctx.translate(padX, padY);
  drawWeaponModel(ctx, weapon, 0, 0, length);

  const sprite = { canvas, padX, padY, width, height };
  while (WEAPON_SPRITES.size >= MAX_WEAPON_SPRITES) {
    WEAPON_SPRITES.delete(WEAPON_SPRITES.keys().next().value);
  }
  WEAPON_SPRITES.set(key, sprite);
  return sprite;
}

/** Blit the cached model at its left edge and vertical center. */
export function drawWeaponSprite(ctx, weapon, x, y, length) {
  const sprite = getWeaponSprite(weapon, length);
  if (!sprite) {
    drawWeaponModel(ctx, weapon, x, y, length);
    return;
  }
  ctx.drawImage(sprite.canvas, x - sprite.padX, y - sprite.padY, sprite.width, sprite.height);
}
