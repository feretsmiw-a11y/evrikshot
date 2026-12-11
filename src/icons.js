// Icon generator: draws the game emblem with the Canvas API and returns PNG
// bytes, so no binary assets need to live in the repo.

function canvas(size) {
  const c = document.createElement('canvas');
  c.width = size;
  c.height = size;
  return c;
}

function drawEmblem(ctx, size, { maskable = false, mono = false } = {}) {
  const s = size / 128;
  ctx.save();
  ctx.scale(s, s);

  // background
  if (!maskable) {
    const g = ctx.createLinearGradient(0, 0, 128, 128);
    if (mono) {
      g.addColorStop(0, '#1b2330');
      g.addColorStop(1, '#0d1219');
    } else {
      g.addColorStop(0, '#152238');
      g.addColorStop(0.55, '#0f1a2b');
      g.addColorStop(1, '#0a111c');
    }
    ctx.fillStyle = g;
    ctx.beginPath();
    const r = 26;
    ctx.moveTo(r, 0);
    ctx.arcTo(128, 0, 128, 128, r);
    ctx.arcTo(128, 128, 0, 128, r);
    ctx.arcTo(0, 128, 0, 0, r);
    ctx.arcTo(0, 0, 128, 0, r);
    ctx.closePath();
    ctx.fill();
  } else {
    ctx.fillStyle = '#0d1728';
    ctx.fillRect(0, 0, 128, 128);
  }

  const inset = maskable ? 1.0 : 1.0;

  // hexagon shield
  const cx = 64, cy = 64, R = 44 * inset;
  ctx.beginPath();
  for (let i = 0; i < 6; i++) {
    const a = (Math.PI / 3) * i - Math.PI / 2;
    const x = cx + Math.cos(a) * R;
    const y = cy + Math.sin(a) * R * 1.05;
    if (i === 0) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  }
  ctx.closePath();
  const gold = mono ? '#c9d1da' : '#ffd166';
  ctx.strokeStyle = gold;
  ctx.lineWidth = 6;
  ctx.lineJoin = 'round';
  ctx.stroke();

  ctx.save();
  ctx.globalAlpha = 0.16;
  ctx.fillStyle = gold;
  ctx.fill();
  ctx.restore();

  // inner chevrons (fort-wall motif)
  ctx.strokeStyle = gold;
  ctx.lineWidth = 5.5;
  ctx.lineCap = 'round';
  ctx.beginPath();
  ctx.moveTo(44, 46);
  ctx.lineTo(84, 46);
  ctx.moveTo(44, 62);
  ctx.lineTo(72, 62);
  ctx.moveTo(44, 78);
  ctx.lineTo(84, 78);
  ctx.stroke();

  // little ramp arrow bottom-right
  ctx.fillStyle = mono ? '#eef2f7' : '#ffffff';
  ctx.beginPath();
  ctx.moveTo(80, 92);
  ctx.lineTo(94, 92);
  ctx.lineTo(94, 78);
  ctx.closePath();
  ctx.fill();

  ctx.restore();
}

export function iconPNG(size, opts = {}) {
  const c = canvas(size);
  const ctx = c.getContext('2d');
  drawEmblem(ctx, size, opts);
  return c.toDataURL('image/png');
}

export function iconBlobURL(size, opts = {}) {
  return iconPNG(size, opts);
}

export function buildFavicons() {
  // inline favicon
  let link = document.querySelector('link[rel="icon"]');
  if (!link) {
    link = document.createElement('link');
    link.rel = 'icon';
    document.head.appendChild(link);
  }
  link.href = iconPNG(64);
  link.type = 'image/png';

  const apple = document.createElement('link');
  apple.rel = 'apple-touch-icon';
  apple.href = iconPNG(144);
  document.head.appendChild(apple);
}

export const MASKABLE_ICON_SIZES = [192, 512];
