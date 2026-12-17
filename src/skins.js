// Персонажи каталога и пиксельные спрайты лобби.
//
// Единый источник правды — shared/gamedata.json:
//   • skins и skinCategories — каталог уникальных персонажей, их sprite-grid и категории;
//   • hero/battleHero — безопасные fallback-сетки для старых или неполных данных.
// Каждый персонаж имеет собственную форму, одежду и аксессуары, а не только другую палитру.
// Выбранный герой отображается в лобби и бою; боты получают другие образы из каталога.

import DATA from '../shared/gamedata.json' with { type: 'json' };
import { shade } from './utils.js';

export const SKIN_LIST = DATA.skins || [];
export const SKIN_CATEGORIES = DATA.skinCategories || [];
export const SKIN_CATEGORY_BY_ID = Object.fromEntries(SKIN_CATEGORIES.map((category) => [category.id, category]));
export const HERO = DATA.hero || { cols: 24, rows: 34, grid: [], palette: {} };
export const BATTLE_HERO = DATA.battleHero || {
  cols: HERO.cols,
  rows: HERO.rows,
  idle: HERO.grid,
  walk: [],
  pivot: { x: 12, y: 32 },
  palette: HERO.palette,
};
export const DEFAULT_SKIN = 'crimson';

export const SKIN_BY_ID = Object.fromEntries(SKIN_LIST.map((s) => [s.id, s]));
/** Пары [основной, акцент] — в том же порядке, что и в shared/gamedata.json. */
export const SKIN_PAIRS = SKIN_LIST.map((s) => [s.main, s.accent]);

export function skinById(id) {
  return SKIN_BY_ID[id] || SKIN_BY_ID[DEFAULT_SKIN] || SKIN_LIST[0] || { id: 'crimson', name: 'АЛЫЙ', main: '#ff6b6b', accent: '#ffd93d' };
}

export function skinPair(id) {
  const s = skinById(id);
  return [s.main, s.accent];
}

/** Уникальная idle-сетка выбранного персонажа; старые записи используют общий fallback. */
export function heroGridForSkin(skinOrId, pose = 0) {
  const skin = typeof skinOrId === 'string' ? skinById(skinOrId) : skinOrId;
  const art = skin?.sprite;
  if (pose > 0 && art?.walk?.[pose - 1]) return art.walk[pose - 1];
  return art?.idle || HERO.grid;
}

/** Idle + четыре индивидуальных шага для боя, с fallback на общие кадры. */
export function heroFramesForSkin(skinOrId) {
  const skin = typeof skinOrId === 'string' ? skinById(skinOrId) : skinOrId;
  const art = skin?.sprite;
  if (art?.idle?.length) return [art.idle, ...(art.walk || [])];
  return [BATTLE_HERO.idle, ...(BATTLE_HERO.walk || [])];
}

/** Все персонажи или только персонажи из выбранной категории. */
export function skinsInCategory(categoryId = 'all') {
  return categoryId === 'all' ? SKIN_LIST : SKIN_LIST.filter((skin) => skin.category === categoryId);
}

/** Развернуть палитру героя под выбранную раскраску. */
export function heroPalette(skin) {
  const out = {};
  for (const [k, v] of Object.entries(HERO.palette || {})) {
    if (v === '@main') out[k] = skin.main;
    else if (v === '@light') out[k] = shade(skin.main, 0.34);
    else if (v === '@dark') out[k] = shade(skin.main, -0.34);
    else if (v === '@accent') out[k] = skin.accent;
    else if (v === '@accentDark') out[k] = shade(skin.accent, -0.3);
    else out[k] = v;
  }
  return out;
}

/**
 * SVG пиксельного героя в выбранной раскраске.
 * Каждая клетка сетки — квадрат 1×1, shape-rendering: crispEdges держит
 * пиксели чёткими на любом размере.
 */
export function heroSVG(skinId, cls = '') {
  const skin = skinById(skinId);
  const pal = heroPalette(skin);
  const cols = HERO.cols;
  const rows = HERO.rows;
  const grid = heroGridForSkin(skin);
  let cells = '';
  (grid || []).forEach((row, y) => {
    let x = 0;
    while (x < row.length) {
      const ch = row[x];
      const col = pal[ch];
      if (!col || ch === '.') { x++; continue; }
      // одинаковые подряд клетки — одним прямоугольником
      let run = 1;
      while (row[x + run] === ch) run++;
      cells += `<rect x="${x}" y="${y}" width="${run}" height="1" fill="${col}"/>`;
      x += run;
    }
  });
  return `<svg class="px-hero ${cls}" viewBox="0 0 ${cols} ${rows}" shape-rendering="crispEdges" `
    + `role="img" aria-label="Персонаж: ${skin.name}">${cells}</svg>`;
}

/** Вставить героя в контейнер (лобби, заставка). */
export function mountHero(host, skinId) {
  if (!host) return;
  host.innerHTML = heroSVG(skinId);
}
