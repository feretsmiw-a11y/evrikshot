// Иконки приложения: цветок ЭВРИКШОТ рисуется Canvas-ом и отдаётся как PNG,
// поэтому в репозитории не нужно держать бинарных ассетов. Форма общая с
// меню/заставкой — см. src/brand.js и shared/gamedata.json (блок brand).

function canvas(size) {
  const c = document.createElement('canvas');
  c.width = size;
  c.height = size;
  return c;
}

import { drawFlower, BRAND } from './brand.js';

/**
 * Знак игры для иконок: минималистичный цветок на тёмном фоне.
 * Форма общая с меню и заставкой (shared/gamedata.json → brand).
 */
function drawEmblem(ctx, size, { maskable = false, mono = false } = {}) {
  const s = size / 128;
  ctx.save();
  ctx.scale(s, s);

  // фон: тёмный градиент; в maskable режиме он уходит под обрезку системы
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

  // тёплое свечение за цветком — знак не «висит» в пустоте
  const halo = ctx.createRadialGradient(64, 62, 4, 64, 62, 58);
  halo.addColorStop(0, mono ? 'rgba(190,200,214,0.20)' : 'rgba(255,209,102,0.24)');
  halo.addColorStop(1, 'rgba(255,209,102,0)');
  ctx.fillStyle = halo;
  ctx.fillRect(0, 0, 128, 128);

  // сам цветок: в обычной иконке крупно, в maskable — с запасом на обрезку
  const flower = maskable ? 84 : 96;
  const color = mono ? '#e4eaf2' : BRAND.petalColor;
  ctx.translate(64 - flower / 2, 64 - flower / 2);
  drawFlower(ctx, flower, { color, coreColor: mono ? 'rgba(13,23,40,0.6)' : 'rgba(210,150,50,0.55)' });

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
