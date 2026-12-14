// Логотип ЭВРИКШОТ — минималистичный цветок.
//
// Форма одна на все поверхности: меню, заставка, иконка вкладки, «яблочная»
// иконка, сплэш и лончер APK. Параметры берутся из shared/gamedata.json
// (блок brand), поэтому веб и настольная версия рисуют ровно один и тот же
// знак — за этим следит tools/parity-test.mjs.
//
// Лепесток — эллипс, повёрнутый на свой угол: это самая простая форма, которая
// и читается как цветок, и одинаково рисуется в canvas, в SVG и в pygame
// (полигон из точек). Одна и та же функция даёт контур всем трём движкам.

import DATA from '../shared/gamedata.json' with { type: 'json' };

export const BRAND = DATA.brand;
export const BRAND_VIEW = 64;
const CENTER = BRAND_VIEW / 2;

/**
 * Контур одного лепестка — эллипс, повёрнутый наружу.
 * Возвращает массив [x, y] в сетке 64×64 (центр цветка — 32, 32).
 */
export function petalPolygon(P = BRAND, index = 0, steps = 28) {
  const { petals, petalInner, petalOuter, petalWidth } = P;
  const a = (petalOuter - petalInner) / 2;      // полуось вдоль лепестка
  const b = petalWidth;                          // полуось поперёк
  const dc = (petalOuter + petalInner) / 2;      // центр эллипса от центра цветка
  const ang = (Math.PI * 2 * index) / petals - Math.PI / 2;
  const ca = Math.cos(ang), sa = Math.sin(ang);
  const cx = CENTER + ca * dc;
  const cy = CENTER + sa * dc;
  const out = [];
  for (let i = 0; i < steps; i++) {
    const t = (Math.PI * 2 * i) / steps;
    // точка эллипса в локальных осях: наружу по x, поперёк по y
    const lx = Math.cos(t) * a;
    const ly = Math.sin(t) * b;
    out.push([cx + ca * lx - sa * ly, cy + sa * lx + ca * ly]);
  }
  return out;
}

/** Все лепестки цветка — готовый список контуров. */
export function flowerPetals(P = BRAND, steps = 28) {
  const out = [];
  for (let i = 0; i < P.petals; i++) out.push(petalPolygon(P, i, steps));
  return out;
}

/** Круг сердцевины как полигон — чтобы у платформ был один примитив. */
export function corePolygon(P = BRAND, steps = 24) {
  const out = [];
  for (let i = 0; i < steps; i++) {
    const t = (Math.PI * 2 * i) / steps;
    out.push([CENTER + Math.cos(t) * P.core, CENTER + Math.sin(t) * P.core]);
  }
  return out;
}

const pathOf = (pts) => pts.map(([x, y], i) => `${i ? 'L' : 'M'}${x.toFixed(2)} ${y.toFixed(2)}`).join('') + 'Z';

/** d-атрибут SVG для всего цветка. */
export function flowerPathData(P = BRAND) {
  return [...flowerPetals(P), corePolygon(P)].map(pathOf).join('');
}

/** Готовый SVG-контур (для разметки меню и заставки). */
export function flowerSVG({ color = 'currentColor', coreColor = null, className = '' } = {}) {
  const d = [...flowerPetals()].map(pathOf).join('');
  const core = coreColor ? `<path d="${pathOf(corePolygon())}" fill="${coreColor}" fill-rule="evenodd"/>` : '';
  return `<svg viewBox="0 0 ${BRAND_VIEW} ${BRAND_VIEW}"${className ? ` class="${className}"` : ''} aria-hidden="true">`
    + `<path d="${d}" fill="${color}"/>${core}</svg>`;
}

/** Нарисовать цветок в canvas (favicon, иконки, сплэш). */
export function drawFlower(ctx, size, { color = BRAND.petalColor, coreColor = null, core = true } = {}) {
  const k = size / BRAND_VIEW;
  ctx.save();
  ctx.scale(k, k);
  ctx.fillStyle = color;
  ctx.beginPath();
  for (const petal of flowerPetals()) {
    petal.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)));
    ctx.closePath();
  }
  ctx.fill();
  if (core) {
    ctx.fillStyle = coreColor || 'rgba(10,17,28,0.55)';
    ctx.beginPath();
    for (const [x, y] of corePolygon()) {
      const first = ctx.__first === undefined;
      if (first) { ctx.moveTo(x, y); ctx.__first = false; } else ctx.lineTo(x, y);
    }
    ctx.closePath();
    ctx.fill();
  }
  ctx.restore();
}

/**
 * Подставить цветок во все места разметки, помеченные data-flower.
 * Меню и заставка используют один и тот же контур — правка формы в
 * shared/gamedata.json меняет оба знака сразу.
 */
export function mountFlowerMarks(doc = document) {
  const svg = flowerSVG({ color: 'currentColor' });
  for (const el of doc.querySelectorAll('[data-flower]')) {
    if (el.querySelector('svg')) continue;
    el.innerHTML = svg;
  }
}
