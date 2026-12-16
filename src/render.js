// All world + HUD rendering. Pure canvas 2D, no assets.

import { clamp, TAU, rgba, shade, randRange, lerp, formatTime, roundRect } from './utils.js';
import { MAP_W, MAP_H } from './mapgen.js';
import { BUILD_PIECES } from './build.js';
import { STORM_PHASES } from './game.js';
import { ITEMS } from './weapons.js';
import { BATTLE_HERO, heroPalette, skinById } from './skins.js';
import { drawWeaponSprite } from './weapon-model.js';
import { interpolateRenderAngle, interpolateRenderValue } from './render-interpolation.js';

const GROUND_SCALE = 0.5;
const BATTLE_HERO_CACHE = new Map();
const BATTLE_HERO_FRAMES = [BATTLE_HERO.idle, ...(BATTLE_HERO.walk || [])];
const BATTLE_HERO_FLASH_CACHE = new WeakMap();

function battleHeroFlashFrame(frameIndex) {
  const grid = BATTLE_HERO_FRAMES[frameIndex];
  const cached = BATTLE_HERO_FLASH_CACHE.get(grid);
  if (cached) return cached;
  const { cols, rows } = BATTLE_HERO;
  const canvas = document.createElement('canvas');
  canvas.width = cols;
  canvas.height = rows;
  const ctx = canvas.getContext('2d');
  ctx.fillStyle = '#fff';
  for (let y = 0; y < rows; y++) {
    const row = grid?.[y] || '';
    let x = 0;
    while (x < cols) {
      if (!row[x] || row[x] === '.') { x++; continue; }
      let end = x + 1;
      while (end < cols && row[end] === row[x]) end++;
      ctx.fillRect(x, y, end - x, 1);
      x = end;
    }
  }
  BATTLE_HERO_FLASH_CACHE.set(grid, canvas);
  return canvas;
}

/** Cached sprite atlas: one body canvas per skin and one shared hit-flash mask per pose. */
function battleHeroSprite(skinId) {
  const skin = skinById(skinId);
  const cached = BATTLE_HERO_CACHE.get(skin.id);
  if (cached) return cached;
  const { cols, rows } = BATTLE_HERO;
  const palette = heroPalette(skin);
  const body = document.createElement('canvas');
  body.width = cols * BATTLE_HERO_FRAMES.length;
  body.height = rows;
  const ctx = body.getContext('2d');
  for (let frameIndex = 0; frameIndex < BATTLE_HERO_FRAMES.length; frameIndex++) {
    const grid = BATTLE_HERO_FRAMES[frameIndex];
    const xOffset = frameIndex * cols;
    for (let y = 0; y < rows; y++) {
      const row = grid?.[y] || '';
      let x = 0;
      while (x < cols) {
        const ch = row[x] || '.';
        const color = ch === '.' ? null : palette[ch];
        if (!color) { x++; continue; }
        let end = x + 1;
        while (end < cols && row[end] === ch) end++;
        ctx.fillStyle = color;
        ctx.fillRect(xOffset + x, y, end - x, 1);
        x = end;
      }
    }
  }
  const sprite = {
    body,
    flash: BATTLE_HERO_FRAMES.map((_, index) => battleHeroFlashFrame(index)),
    walkCount: Math.max(0, BATTLE_HERO_FRAMES.length - 1),
  };
  BATTLE_HERO_CACHE.set(skin.id, sprite);
  return sprite;
}

function pixelPanel(ctx, x, y, w, h, fill, frame, thickness = 2) {
  const left = Math.round(x), top = Math.round(y), width = Math.round(w), height = Math.round(h);
  const cut = 2;
  ctx.fillStyle = fill;
  ctx.fillRect(left + cut, top, width - cut * 2, height);
  ctx.fillRect(left, top + cut, width, height - cut * 2);
  ctx.fillStyle = frame;
  ctx.fillRect(left + cut, top, width - cut * 2, thickness);
  ctx.fillRect(left + cut, top + height - thickness, width - cut * 2, thickness);
  ctx.fillRect(left, top + cut, thickness, height - cut * 2);
  ctx.fillRect(left + width - thickness, top + cut, thickness, height - cut * 2);
}

export class Renderer {
  constructor(canvas) {
    this.canvas = canvas;
    this.ctx = canvas.getContext('2d');
    this.qualityScale = 1;      // множитель из настроек (низкое/среднее/высокое)
    this.dpr = Math.min(2, window.devicePixelRatio || 1);
    this.ground = null;
    this.groundSeed = null;
    this.groundFeatures = null;
    this.groundFeaturesSeed = null;
    this.propSpriteCache = new Map();
    this._buildingPropCache = false;
    this.vw = 0;
    this.vh = 0;
    this.time = 0;
    this.renderAlpha = 1;
    this.renderCamera = { x: 0, y: 0, shake: 0, zoom: 1 };
    this.renderStorm = {};
  }

  /** Настройки графики: плотность пикселей и количество частиц. */
  setQuality(preset) {
    this.quality = preset || null;
    this.qualityScale = preset?.dpr ?? 1;
    this.dpr = Math.max(1, Math.min(2.5, (window.devicePixelRatio || 1) * this.qualityScale));
    this.particleScale = preset?.particles ?? 1;
    if (typeof this.onQuality === 'function') this.onQuality(this.particleScale);
    this.resize();
  }

  resize() {
    const w = window.innerWidth;
    const h = window.innerHeight;
    this.vw = w;
    this.vh = h;
    this.canvas.width = Math.floor(w * this.dpr);
    this.canvas.height = Math.floor(h * this.dpr);
    this.canvas.style.width = w + 'px';
    this.canvas.style.height = h + 'px';
  }

  /** Плитка мелкой травы в полном разрешении: текстура земли остаётся мягкой,
   *  а отдельные травинки, камешки и цветы рисуются на весь экран паттерном —
   *  картинка не «мылится» при увеличении и не занимает десятки мегабайт. */
  _buildDetailTile() {
    if (this.detailTile) return this.detailTile;
    const size = 320;
    const c = document.createElement('canvas');
    c.width = size;
    c.height = size;
    const g = c.getContext('2d');
    let seed = 20240607;
    const rnd = () => {
      seed = (seed * 1664525 + 1013904223) >>> 0;
      return seed / 4294967296;
    };
    const blade = (x, y, h, col, w) => {
      g.strokeStyle = col;
      g.lineWidth = w;
      g.beginPath();
      g.moveTo(x, y);
      g.quadraticCurveTo(x + (rnd() - 0.5) * 3, y - h * 0.6, x + (rnd() - 0.5) * 4, y - h);
      g.stroke();
    };
    // тёмные кустики травы с подсвеченными кончиками
    for (let i = 0; i < 190; i++) {
      const x = rnd() * size;
      const y = rnd() * size;
      const n = 2 + ((rnd() * 3) | 0);
      for (let k = 0; k < n; k++) {
        const bx = x + (rnd() - 0.5) * 14;
        const by = y + (rnd() - 0.5) * 8;
        const h = 5 + rnd() * 7;
        blade(bx, by, h, `rgba(58,112,60,${0.5 + rnd() * 0.3})`, 1.2);
        blade(bx + 1.5, by, h * 0.8, `rgba(168,214,132,${0.42 + rnd() * 0.3})`, 1);
      }
    }
    // редкие светлые травинки — «солнечные» пучки
    for (let i = 0; i < 45; i++) {
      const x = rnd() * size;
      const y = rnd() * size;
      for (let k = 0; k < 4; k++) {
        blade(x + (rnd() - 0.5) * 10, y + (rnd() - 0.5) * 6, 6 + rnd() * 8,
          `rgba(198,238,150,${0.35 + rnd() * 0.25})`, 1);
      }
    }
    // камешки
    for (let i = 0; i < 14; i++) {
      const x = rnd() * size;
      const y = rnd() * size;
      const r = 1.4 + rnd() * 2.2;
      g.fillStyle = 'rgba(150,152,142,0.75)';
      g.beginPath();
      g.ellipse(x, y, r, r * 0.8, rnd() * TAU, 0, TAU);
      g.fill();
      g.fillStyle = 'rgba(206,208,192,0.85)';
      g.beginPath();
      g.ellipse(x - r * 0.3, y - r * 0.35, r * 0.5, r * 0.4, 0, 0, TAU);
      g.fill();
    }
    // цветы
    for (let i = 0; i < 10; i++) {
      const x = rnd() * size;
      const y = rnd() * size;
      const petal = ['#f7e6a4', '#f8c6d4', '#d4dcf6', '#fbd98f'][(rnd() * 4) | 0];
      g.fillStyle = petal;
      for (let q = 0; q < 4; q++) {
        const a = (q * Math.PI) / 2;
        g.beginPath();
        g.arc(x + Math.cos(a) * 1.8, y + Math.sin(a) * 1.8, 1.8, 0, TAU);
        g.fill();
      }
      g.fillStyle = '#fdf6cf';
      g.fillRect(x - 0.9, y - 0.9, 1.8, 1.8);
    }
    this.detailTile = c;
    return c;
  }

  _buildGround(map) {
    // Dense terrain texture is season-stable; only the light geometry overlay changes per match.
    const season = map.season || 'summer';
    if (!this.ground || this.groundSeed !== season) this._buildGroundBase(season);
    const featuresSeed = `${map.seed}:${season}`;
    if (!this.groundFeatures || this.groundFeaturesSeed !== featuresSeed) {
      this._buildGroundFeatures(map, featuresSeed);
    }
  }

  _buildGroundBase(season) {
    const c = this.ground || document.createElement('canvas');
    const width = Math.floor(MAP_W * GROUND_SCALE);
    const height = Math.floor(MAP_H * GROUND_SCALE);
    if (c.width !== width) c.width = width;
    if (c.height !== height) c.height = height;
    const g = c.getContext('2d');
    const s = GROUND_SCALE;

    const winter = season === 'winter' || season === 'winter_night';
    const night = season === 'winter_night';
    const palette = winter
      ? (night
        ? ['#93a9c9', '#889fc2', '#7d95b9']
        : ['#e9f1fb', '#dfe9f6', '#d3e0f0'])
      : ['#7cc06a', '#74b862', '#6aac59'];

    // base gradient grass (зимой — снег)
    const bg = g.createLinearGradient(0, 0, c.width, c.height);
    bg.addColorStop(0, palette[0]);
    bg.addColorStop(0.5, palette[1]);
    bg.addColorStop(1, palette[2]);
    g.fillStyle = bg;
    g.fillRect(0, 0, c.width, c.height);

    const seedBySeason = { summer: 0x45565249, winter: 0x57494e54, winter_night: 0x4e494748 };
    let seed = seedBySeason[season] || seedBySeason.summer;
    const rnd = () => {
      seed = (seed * 1664525 + 1013904223) >>> 0;
      return seed / 4294967296;
    };
    // мелкая текстура по всей карте: без неё крупные планы выглядят «пластиком»
    if (winter) {
      // наст: короткие светлые штрихи и голубые тени в ложбинках
      for (let i = 0; i < 30000; i++) {
        const x = rnd() * c.width;
        const y = rnd() * c.height;
        const dark = rnd() < 0.45;
        g.fillStyle = night
          ? (dark ? 'rgba(96,120,156,0.34)' : 'rgba(206,222,244,0.32)')
          : (dark ? 'rgba(186,206,232,0.34)' : 'rgba(255,255,255,0.62)');
        const len = (1.2 + rnd() * 1.6) * s;
        g.fillRect(x, y, Math.max(1, 1.4 * s), len);
      }
    } else {
      for (let i = 0; i < 42000; i++) {
        const x = rnd() * c.width;
        const y = rnd() * c.height;
        const dark = rnd() < 0.55;
        g.fillStyle = dark ? 'rgba(48,102,54,0.30)' : 'rgba(158,214,124,0.26)';
        const len = (1.4 + rnd() * 1.8) * s;
        g.fillRect(x, y, Math.max(1, 1.1 * s), len);
      }
    }
    // крупные пятна биома: мягкие переливы зелёного, чтобы поле не было плоским
    for (let i = 0; i < 220; i++) {
      const x = rnd() * c.width;
      const y = rnd() * c.height;
      const r = (80 + rnd() * 220) * s;
      const tone = winter
        ? (night ? ['120,146,186', '150,172,208', '104,128,168', '168,188,220', '132,156,194']
          : ['206,222,242', '255,255,255', '186,206,232', '240,246,255', '222,234,248'])[(rnd() * 5) | 0]
        : ['72,138,70', '104,174,96', '66,126,74', '118,180,92', '92,158,78'][(rnd() * 5) | 0];
      const grd = g.createRadialGradient(x, y, 0, x, y, r);
      grd.addColorStop(0, `rgba(${tone},0.10)`);
      grd.addColorStop(1, `rgba(${tone},0)`);
      g.fillStyle = grd;
      g.beginPath();
      g.arc(x, y, r, 0, TAU);
      g.fill();
    }
    // тени рельефа и световые пятна (объём земли)
    for (let i = 0; i < 110; i++) {
      const x = rnd() * c.width;
      const y = rnd() * c.height;
      const rx = (160 + rnd() * 420) * s;
      const ry = rx * (0.5 + rnd() * 0.4);
      const dark = rnd() < 0.55;
      const grd = g.createRadialGradient(x, y, 0, x, y, rx);
      grd.addColorStop(0, dark ? 'rgba(30,66,36,0.10)' : 'rgba(206,232,160,0.09)');
      grd.addColorStop(1, 'rgba(0,0,0,0)');
      g.save();
      g.translate(x, y);
      g.scale(1, ry / rx);
      g.fillStyle = grd;
      g.beginPath();
      g.arc(0, 0, rx, 0, TAU);
      g.fill();
      g.restore();
    }
    // пучки высокой травы: тёмное основание и светлый кончик (читаемее точек).
    // На зимних картах травы нет — иначе посреди сугробов торчит зелёная щетина.
    for (let i = 0; i < (winter ? 0 : 5200); i++) {
      const bx = rnd() * c.width;
      const by = rnd() * c.height;
      const dark = rnd() < 0.6;
      const main = dark ? 'rgba(46,96,52,0.75)' : 'rgba(140,196,108,0.7)';
      const tip = dark ? 'rgba(96,156,84,0.85)' : 'rgba(196,236,160,0.85)';
      const n = 3 + ((rnd() * 5) | 0);
      g.strokeStyle = main;
      g.lineWidth = 1.4 * s;
      for (let k = 0; k < n; k++) {
        const ox = (rnd() - 0.5) * 14 * s;
        const oy = (rnd() - 0.5) * 9 * s;
        const h = (2 + rnd() * 5) * s;
        g.beginPath();
        g.moveTo(bx + ox, by + oy);
        g.lineTo(bx + ox + (rnd() - 0.5) * 2 * s, by + oy - h);
        g.stroke();
        g.fillStyle = tip;
        g.fillRect(bx + ox - 0.6 * s, by + oy - h - 1, 1.4 * s, 1.4 * s);
      }
    }
    // цветы и камешки (зимой — только редкие камни в снегу)
    for (let i = 0; i < (winter ? 260 : 900); i++) {
      const x = rnd() * c.width;
      const y = rnd() * c.height;
      const k = winter ? 0.6 + rnd() * 0.4 : rnd();
      if (k < 0.55) {
        const petal = ['#f4e2a0', '#f6c2d0', '#ced6f0', '#f7d98e'][(rnd() * 4) | 0];
        g.fillStyle = petal;
        for (let q = 0; q < 4; q++) {
          const a = (q * Math.PI) / 2;
          g.beginPath();
          g.arc(x + Math.cos(a) * 1.6, y + Math.sin(a) * 1.6, 1.5, 0, TAU);
          g.fill();
        }
        g.fillStyle = '#fbf3c8';
        g.fillRect(x - 0.7, y - 0.7, 1.4, 1.4);
      } else if (k < 0.85) {
        const r = (1.5 + rnd() * 2.5) * s;
        g.fillStyle = 'rgba(152,154,142,0.9)';
        g.beginPath();
        g.ellipse(x, y, r, r * 0.8, rnd() * TAU, 0, TAU);
        g.fill();
        g.fillStyle = 'rgba(196,198,184,0.9)';
        g.beginPath();
        g.ellipse(x - r * 0.3, y - r * 0.3, r * 0.55, r * 0.45, 0, 0, TAU);
        g.fill();
      } else {
        g.strokeStyle = 'rgba(120,128,116,0.5)';
        g.lineWidth = 1.2;
        g.beginPath();
        g.arc(x, y, (4 + rnd() * 6) * s, 0, TAU);
        g.stroke();
      }
    }

    this.ground = c;
    this.groundSeed = season;
  }

  _buildGroundFeatures(map, featuresSeed) {
    const c = this.groundFeatures || document.createElement('canvas');
    const width = Math.floor(MAP_W * GROUND_SCALE);
    const height = Math.floor(MAP_H * GROUND_SCALE);
    if (c.width !== width) c.width = width;
    if (c.height !== height) c.height = height;
    const g = c.getContext('2d');
    const s = GROUND_SCALE;
    const winter = map.season === 'winter' || map.season === 'winter_night';
    const night = map.season === 'winter_night';
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.globalAlpha = 1;
    g.globalCompositeOperation = 'source-over';
    g.setLineDash([]);
    g.clearRect(0, 0, c.width, c.height);

    // zone tints (per-map transparent overlay)
    for (const z of map.zones) {
      const grd = g.createRadialGradient(z.x * s, z.y * s, 0, z.x * s, z.y * s, z.r * s * 1.1);
      const hues = winter
        ? (night ? ['#a8bcd8', '#9cb2d2', '#b3c6de', '#a2b8d6', '#adc0da', '#9ab0d0']
          : ['#f6faff', '#eef5fe', '#f2f8ff', '#e9f1fb', '#f8fbff', '#edf4fd'])
        : ['#8ecf78', '#a8cf6c', '#79c98c', '#9bd07a', '#87c76f', '#a3d17a'];
      grd.addColorStop(0, hues[z.name.length % hues.length]);
      grd.addColorStop(1, 'rgba(255,255,255,0)');
      g.fillStyle = grd;
      g.beginPath();
      g.arc(z.x * s, z.y * s, z.r * s * 1.1, 0, TAU);
      g.fill();
    }

    // lakes
    for (const l of map.lakes) {
      // shore
      g.fillStyle = winter ? (night ? '#b6c6dc' : '#f4f9ff') : '#cbbd93';
      g.beginPath();
      g.arc(l.x * s, l.y * s, l.r * s + 5, 0, TAU);
      g.fill();
      const wg = g.createRadialGradient(l.x * s, l.y * s, 0, l.x * s, l.y * s, l.r * s);
      if (winter) {
        // замерзшее озеро: матовый лёд с голубым центром
        wg.addColorStop(0, night ? '#9dbcd8' : '#cfe6f5');
        wg.addColorStop(0.7, night ? '#8fb0cf' : '#bfdcef');
        wg.addColorStop(1, night ? '#a6c2dc' : '#e4f2fb');
      } else {
        wg.addColorStop(0, '#2f7fae');
        wg.addColorStop(0.7, '#3a90bd');
        wg.addColorStop(1, '#63b3d6');
      }
      g.fillStyle = wg;
      g.beginPath();
      g.arc(l.x * s, l.y * s, l.r * s, 0, TAU);
      g.fill();
      g.strokeStyle = 'rgba(255,255,255,0.35)';
      g.lineWidth = 1;
      for (let k = 0; k < 5; k++) {
        g.beginPath();
        g.arc(l.x * s, l.y * s, (l.r * s * (0.3 + k * 0.15)), 0.3, 2.2);
        g.stroke();
      }
    }

    // roads
    for (const road of map.roads) {
      g.lineJoin = 'round';
      g.lineCap = 'round';
      g.strokeStyle = winter ? (night ? '#7c92b6' : '#c2d4e8') : '#a98d63';
      g.lineWidth = (road.w + 14) * s;
      g.globalAlpha = 0.55;
      g.beginPath();
      road.pts.forEach((p, i) => (i ? g.lineTo(p.x * s, p.y * s) : g.moveTo(p.x * s, p.y * s)));
      g.stroke();
      g.globalAlpha = 1;
      g.strokeStyle = winter ? (night ? '#a8bcd6' : '#eef5fe') : '#d8c9a8';
      g.lineWidth = road.w * s;
      g.beginPath();
      road.pts.forEach((p, i) => (i ? g.lineTo(p.x * s, p.y * s) : g.moveTo(p.x * s, p.y * s)));
      g.stroke();
      g.setLineDash([10 * s, 12 * s]);
      g.strokeStyle = 'rgba(255,255,255,0.55)';
      g.lineWidth = 2 * s;
      g.beginPath();
      road.pts.forEach((p, i) => (i ? g.lineTo(p.x * s, p.y * s) : g.moveTo(p.x * s, p.y * s)));
      g.stroke();
      g.setLineDash([]);
    }

    // building foundations & interiors
    for (const b of map.buildings) {
      g.save();
      g.translate(b.x * s, b.y * s);
      g.fillStyle = 'rgba(0,0,0,0.16)';
      g.fillRect(3 * s, 4 * s, b.w * s, b.h * s);
      // floor
      const fg = g.createLinearGradient(0, 0, b.w * s, b.h * s);
      fg.addColorStop(0, '#e7dcc7');
      fg.addColorStop(1, '#d7c9b1');
      g.fillStyle = fg;
      g.fillRect(0, 0, b.w * s, b.h * s);
      // plank lines
      g.strokeStyle = 'rgba(140,120,95,0.35)';
      g.lineWidth = 1;
      for (let i = 1; i < b.h / 30; i++) {
        g.beginPath();
        g.moveTo(0, i * 30 * s);
        g.lineTo(b.w * s, i * 30 * s);
        g.stroke();
      }
      // Floor stays uncluttered: old translucent furniture patches read as
      // unexplained floating rectangles in the middle of combat screenshots.
      g.restore();
    }

    this.groundFeatures = c;
    this.groundFeaturesSeed = featuresSeed;
  }

  draw(game, dt, touch) {
    this.renderAlpha = clamp(Number.isFinite(game.renderAlpha) ? game.renderAlpha : 1, 0, 1);
    this.time = Number.isFinite(game.renderTime) ? game.renderTime : game.time;
    Object.assign(this.renderCamera, game.camera);
    this.renderCamera.x = interpolateRenderValue(game.camera, 'x', this.renderAlpha);
    this.renderCamera.y = interpolateRenderValue(game.camera, 'y', this.renderAlpha);
    if (game.storm) {
      this.renderStorm ||= {};
      Object.assign(this.renderStorm, game.storm);
      for (const field of ['x', 'y', 'r', 'timer', 'shrinkT']) {
        this.renderStorm[field] = interpolateRenderValue(game.storm, field, this.renderAlpha);
      }
    } else {
      this.renderStorm = null;
    }
    // Раскладку HUD выбираем по режиму управления, а не только по ширине окна:
    // телефон в ландшафте (844×390) — всё ещё тач, но vw > 700.
    this.touchMode = !!game.touchMode;
    const ctx = this.ctx;
    ctx.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
    ctx.clearRect(0, 0, this.vw, this.vh);
    ctx.fillStyle = '#3f7a4d';
    ctx.fillRect(0, 0, this.vw, this.vh);

    const scale = clamp(Math.min(this.vw / 1500, this.vh / 900), 0.72, 1.4);
    game.scale = scale;
    game.viewW = this.vw;
    game.viewH = this.vh;

    const shakeX = (Math.random() - 0.5) * this.renderCamera.shake;
    const shakeY = (Math.random() - 0.5) * this.renderCamera.shake;
    const camX = this.renderCamera.x + shakeX;
    const camY = this.renderCamera.y + shakeY;

    ctx.save();
    ctx.translate(this.vw / 2, this.vh / 2);
    ctx.scale(scale, scale);
    ctx.translate(-camX, -camY);

    const view = {
      x: camX - this.vw / (2 * scale) - 80,
      y: camY - this.vh / (2 * scale) - 80,
      w: this.vw / scale + 160,
      h: this.vh / scale + 160,
    };

    this._buildGround(game.map);
    // ground image
    ctx.imageSmoothingEnabled = true;
    ctx.drawImage(this.ground, 0, 0, MAP_W, MAP_H);
    ctx.drawImage(this.groundFeatures, 0, 0, MAP_W, MAP_H);

    // мелкая трава и камешки в полном разрешении — только в видимой части карты.
    // На снегу трава не растёт: детальный слой там выключен, иначе посреди
    // сугробов торчала бы зелёная щетина.
    const winterMap = game.map.season === 'winter' || game.map.season === 'winter_night';
    const detailOff = winterMap ? 0 : (this.quality?.detail === 0.6 ? 0.55 : 1);
    if (detailOff > 0) {
      if (!this.detailPattern) {
        this.detailPattern = ctx.createPattern(this._buildDetailTile(), 'repeat');
      }
      if (this.detailPattern?.setTransform && typeof DOMMatrix !== 'undefined') {
        this.detailPattern.setTransform(new DOMMatrix([1, 0, 0, 1, 0, 0]));
      }
      ctx.save();
      ctx.globalAlpha = 0.85 * detailOff;
      ctx.fillStyle = this.detailPattern;
      ctx.fillRect(view.x, view.y, view.w, view.h);
      ctx.restore();
    }

    // map edge vignette / water border
    this._drawMapBorder(ctx, view);

    // lakes shimmer
    this._drawWaterShimmer(ctx, game, view);

    // Название текущей зоны остаётся под миникартой; большие полупрозрачные
    // подписи мира убраны, чтобы не закрывать центр игрового поля.

    // loot, chests
    this._drawLoot(ctx, game, view);

    // builds under players (floors), ramps
    this._drawBuilds(ctx, game, view, 'floor');
    this._drawBuilds(ctx, game, view, 'ramp');

    // props
    this._drawProps(ctx, game, view);

    // building roofs/walls
    this._drawBuildings(ctx, game, view);

    // builds above props
    this._drawBuilds(ctx, game, view, 'wall');

    // ghosts
    if (game.buildGhost && game.state === 'playing') this._drawGhost(ctx, game.buildGhost);

    // pickaxe swing / muzzle flashes are part of player draw
    this._drawPlayers(ctx, game, view);

    // depth pass: props south of the player sit in front of them
    this._drawProps(ctx, game, view, interpolateRenderValue(game.player, 'y', this.renderAlpha));

    // bullets + particles
    game.bullets.draw(ctx, this.renderCamera, { hitMarkers: this.hitMarkers, alpha: this.renderAlpha });
    game.particles.drawWaves(ctx, this.renderAlpha);
    game.particles.draw(ctx, this.renderAlpha);
    if (this.damageNumbers !== false) game.particles.drawTexts(ctx, this.renderAlpha);

    // storm
    this._drawStorm(ctx, game, view);

    ctx.restore();

    // пост-обработка кадра — та же, что на компьютере: блум, тёплый свет, виньетка
    this._postProcess(ctx, game);

    // зима: снегопад поверх кадра (в экранных координатах — дешево и не зависит
    // от зума), чтобы карта сразу читалась как новогодняя
    if (game.map.season === 'winter' || game.map.season === 'winter_night') {
      this._drawSnowfall(ctx, game);
    }

    if (touch?.enabled && (game.state === 'playing' || game.state === 'paused')) {
      touch.draw(ctx, game, this.vw, this.vh);
    }

    // HUD
    if (game.state === 'playing' || game.state === 'dead' || game.state === 'won') {
      this._drawTopBar(ctx, game);
      this._drawMinimap(ctx, game);
      this._drawLevelDash(ctx, game);
      this._drawHotbar(ctx, game);
      this._drawFeed(ctx, game);
      this._drawCrosshair(ctx, game);
      this._drawDamageVignette(ctx, game);
      this._drawPickupHint(ctx, game);
      this._drawBuildHint(ctx, game);
    }
  }

  // ---------------------------------------------------------- пост-обработка
  // Тот же финальный проход, что в настольной версии, но собранный из готовых
  // градиентов (без попиксельных чтений кадра — так держится 60 fps на телефоне).
  // Порядок: тёплый свет сверху → прохладная тень снизу → виньетка.
  _postProcess(ctx, game) {
    const preset = this.quality || {};
    if (preset.postFX === false) return;
    const k = preset.postFX ?? 1;            // сила эффекта из настроек графики
    if (k <= 0.02) return;
    const w = this.vw;
    const h = this.vh;
    ctx.save();
    // 1. тёплые лучи солнца сверху — очень мягко, чтобы картинка не «выгорала»
    const warm = ctx.createLinearGradient(0, 0, 0, h * 0.42);
    warm.addColorStop(0, `rgba(255, 226, 170, ${0.07 * k})`);
    warm.addColorStop(0.55, `rgba(255, 214, 150, ${0.025 * k})`);
    warm.addColorStop(1, 'rgba(255, 214, 150, 0)');
    ctx.fillStyle = warm;
    ctx.fillRect(0, 0, w, h * 0.42);
    // 2. прохладный низ — мягкий «наклон земли», даёт глубину
    const cool = ctx.createLinearGradient(0, h * 0.68, 0, h);
    cool.addColorStop(0, 'rgba(14, 32, 26, 0)');
    cool.addColorStop(1, `rgba(14, 32, 26, ${0.24 * k})`);
    ctx.fillStyle = cool;
    ctx.fillRect(0, h * 0.68, w, h * 0.32);
    // 3. виньетка: лёгкое затемнение краёв, центр кадра не трогаем
    const vig = ctx.createRadialGradient(w / 2, h / 2, Math.min(w, h) * 0.46,
      w / 2, h / 2, Math.max(w, h) * 0.78);
    vig.addColorStop(0, 'rgba(4, 10, 8, 0)');
    vig.addColorStop(1, `rgba(4, 10, 8, ${0.30 * k})`);
    ctx.fillStyle = vig;
    ctx.fillRect(0, 0, w, h);
    // 4. шторм: фиолетовая дымка только по краям кадра
    const st = this.renderStorm || game.storm;
    if (st && st.state === 'shrink') {
      const storm = ctx.createRadialGradient(w / 2, h / 2, Math.min(w, h) * 0.35,
        w / 2, h / 2, Math.max(w, h) * 0.8);
      storm.addColorStop(0, 'rgba(120, 86, 214, 0)');
      storm.addColorStop(1, `rgba(120, 86, 214, ${0.26 * k})`);
      ctx.fillStyle = storm;
      ctx.fillRect(0, 0, w, h);
    }
    ctx.restore();
  }

  /** Снегопад: 90 медленных хлопьев, на «Метели» — вдвое плотнее и с ветром. */
  _drawSnowfall(ctx, game) {
    const night = game.map.season === 'winter_night';
    const w = this.vw;
    const h = this.vh;
    const count = night ? 130 : 80;
    const t = this.time;
    ctx.save();
    ctx.lineCap = 'round';
    for (let i = 0; i < count; i++) {
      const seed = i * 12.9898;
      const drift = (t * (26 + (i % 5) * 9) + seed * 40) % (h + 120);
      const x = ((Math.sin(seed) * 0.5 + 0.5) * w + Math.sin(t * 0.5 + i) * 22 + drift * 0.24) % w;
      const y = drift - 60;
      const size = 1 + (i % 3) * 0.7;
      const alpha = (night ? 0.5 : 0.75) * (0.5 + ((i % 4) / 4));
      ctx.fillStyle = `rgba(255,255,255,${alpha.toFixed(3)})`;
      ctx.beginPath();
      ctx.arc(x, y, size, 0, TAU);
      ctx.fill();
    }
    ctx.restore();
  }

  /** Мягкое свечение — только там, где действительно светло (вспышки, взрывы). */
  _glow(ctx, x, y, r, color, alpha = 0.5) {
    if (alpha <= 0 || r <= 0) return;
    const g = ctx.createRadialGradient(x, y, 0, x, y, r);
    g.addColorStop(0, rgba(color, alpha));
    g.addColorStop(0.45, rgba(color, alpha * 0.35));
    g.addColorStop(1, rgba(color, 0));
    ctx.fillStyle = g;
    ctx.beginPath();
    ctx.arc(x, y, r, 0, TAU);
    ctx.fill();
  }

  _drawMapBorder(ctx, view) {
    ctx.save();
    ctx.strokeStyle = 'rgba(24,60,44,0.65)';
    ctx.lineWidth = 26;
    ctx.strokeRect(0, 0, MAP_W, MAP_H);
    ctx.strokeStyle = 'rgba(140,205,235,0.35)';
    ctx.lineWidth = 6;
    ctx.strokeRect(-3, -3, MAP_W + 6, MAP_H + 6);
    ctx.restore();
  }

  _drawWaterShimmer(ctx, game, view) {
    if (game.map.season === 'winter' || game.map.season === 'winter_night') return; // лёд не блестит
    ctx.save();
    for (const l of game.map.lakes) {
      if (l.x + l.r < view.x || l.x - l.r > view.x + view.w) continue;
      if (l.y + l.r < view.y || l.y - l.r > view.y + view.h) continue;
      ctx.strokeStyle = 'rgba(255,255,255,0.18)';
      ctx.lineWidth = 2;
      for (let k = 0; k < 3; k++) {
        const rr = l.r * (0.35 + k * 0.2);
        const off = Math.sin(this.time * 0.8 + k) * l.r * 0.04;
        ctx.beginPath();
        ctx.arc(l.x, l.y, rr + off, this.time * 0.2 + k, this.time * 0.2 + k + 1.5);
        ctx.stroke();
      }
    }
    ctx.restore();
  }

  _drawAdrenalineLoot(ctx, item, time, pop = 1) {
    const pulse = 0.78 + Math.sin(time * 3.6 + (item.bob || 0)) * 0.08;
    const bob = Math.sin(time * 3 + (item.bob || 0)) * 2.5;
    ctx.save();
    ctx.translate(item.x, item.y + bob - 20 * (1 - pop));
    ctx.globalAlpha = 0.2 + 0.8 * pop;
    ctx.scale(pulse * (0.72 + 0.28 * pop), pulse * (0.72 + 0.28 * pop));

    // Тёплое внутреннее свечение и небольшой ромб под предметом.
    const glow = ctx.createRadialGradient(0, 0, 1, 0, 0, 26);
    glow.addColorStop(0, 'rgba(255,221,128,0.42)');
    glow.addColorStop(0.48, 'rgba(255,158,67,0.18)');
    glow.addColorStop(1, 'rgba(255,145,45,0)');
    ctx.fillStyle = glow;
    ctx.beginPath();
    ctx.arc(0, 0, 26, 0, TAU);
    ctx.fill();
    ctx.fillStyle = 'rgba(17,12,26,0.58)';
    ctx.beginPath();
    ctx.ellipse(0, 13, 11, 4.5, 0, 0, TAU);
    ctx.fill();

    // Объёмная ампула: стеклянная колба, пурпурный раствор, крышка и игла.
    ctx.rotate(-0.48);
    ctx.lineJoin = 'round';
    ctx.fillStyle = '#f5ecff';
    ctx.beginPath();
    ctx.moveTo(-3.4, -8);
    ctx.lineTo(3.4, -8);
    ctx.lineTo(3.4, 5.8);
    ctx.quadraticCurveTo(3.4, 8.4, 0, 9.2);
    ctx.quadraticCurveTo(-3.4, 8.4, -3.4, 5.8);
    ctx.closePath();
    ctx.fill();
    ctx.fillStyle = '#a947dc';
    ctx.beginPath();
    ctx.moveTo(-2, 0.2);
    ctx.lineTo(2, 0.2);
    ctx.lineTo(2, 5.8);
    ctx.quadraticCurveTo(2, 7, 0, 7.4);
    ctx.quadraticCurveTo(-2, 7, -2, 5.8);
    ctx.closePath();
    ctx.fill();
    ctx.fillStyle = '#fff8e8';
    roundRect(ctx, -4.5, -10.5, 9, 3.2, 1.2);
    ctx.fill();
    ctx.fillStyle = '#d7c9e8';
    ctx.fillRect(-2.4, -13, 4.8, 2.6);
    ctx.beginPath();
    ctx.moveTo(-1, 9);
    ctx.lineTo(1, 9);
    ctx.lineTo(0, 14.5);
    ctx.closePath();
    ctx.fill();
    ctx.fillStyle = 'rgba(255,255,255,0.82)';
    ctx.fillRect(-1.8, -6, 1, 4.5);

    ctx.restore();
  }

  _drawLoot(ctx, game, view) {
    const t = this.time;
    for (const l of game.loot) {
      if (l.x < view.x || l.x > view.x + view.w || l.y < view.y || l.y > view.y + view.h) continue;
      const popT = l.popAt == null ? 1 : clamp((t - l.popAt) / 0.36, 0, 1);
      const pop = popT < 1 ? 1 - Math.pow(1 - popT, 3) : 1;
      if (l.type === 'item' && l.itemId === 'adrenaline' && !l.taken && !l.expired) {
        this._drawAdrenalineLoot(ctx, l, t, pop);
        continue;
      }
      const bob = Math.sin(t * 3 + l.bob) * 2.5;
      ctx.save();
      ctx.translate(l.x, l.y + bob - 20 * (1 - pop));
      ctx.globalAlpha = 0.2 + 0.8 * pop;
      ctx.scale(0.72 + 0.28 * pop, 0.72 + 0.28 * pop);
      if (l.type === 'weapon') {
        const col = l.weapon.color;
        // glow beam
        const grd = ctx.createRadialGradient(0, 0, 0, 0, 0, 26);
        grd.addColorStop(0, rgba(col, 0.5));
        grd.addColorStop(1, rgba(col, 0));
        ctx.fillStyle = grd;
        ctx.beginPath();
        ctx.arc(0, 0, 26, 0, TAU);
        ctx.fill();
        ctx.fillStyle = 'rgba(0,0,0,0.22)';
        ctx.beginPath();
        ctx.ellipse(0, 12 - bob, 13, 5, 0, 0, TAU);
        ctx.fill();
        ctx.rotate(-0.35 + Math.sin(t * 2 + l.bob) * 0.06);
        // Один и тот же узнаваемый силуэт используется в руках и в луте.
        const st = l.weapon.stats;
        const len = Math.max(20, st.len * 0.78);
        drawWeaponSprite(ctx, l.weapon, -len / 2, 0, len);
        // ammo badge
        ctx.rotate(0.35);
        ctx.fillStyle = 'rgba(10,12,20,0.72)';
        roundRect(ctx, -13, 13, 26, 13, 4);
        ctx.fill();
        ctx.fillStyle = col;
        ctx.font = '900 9px system-ui, sans-serif';
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText(l.weapon.short, 0, 19.6);
      } else {
        const col = l.color;
        const grd = ctx.createRadialGradient(0, 0, 0, 0, 0, 22);
        grd.addColorStop(0, rgba(col, 0.45));
        grd.addColorStop(1, rgba(col, 0));
        ctx.fillStyle = grd;
        ctx.beginPath();
        ctx.arc(0, 0, 22, 0, TAU);
        ctx.fill();
        ctx.fillStyle = col;
        ctx.strokeStyle = 'rgba(255,255,255,0.75)';
        ctx.lineWidth = 1.6;
        if (l.itemId === 'shield') {
          ctx.beginPath();
          ctx.moveTo(0, -9);
          ctx.lineTo(8, -4);
          ctx.lineTo(8, 4);
          ctx.lineTo(0, 10);
          ctx.lineTo(-8, 4);
          ctx.lineTo(-8, -4);
          ctx.closePath();
          ctx.fill();
          ctx.stroke();
          ctx.fillStyle = '#fff';
          ctx.font = '900 9px system-ui';
          ctx.textAlign = 'center';
          ctx.textBaseline = 'middle';
          ctx.fillText('+', 0, 0);
        } else if (l.itemId === 'ammo') {
          ctx.fillStyle = '#76541f';
          roundRect(ctx, -10, -7, 20, 14, 3);
          ctx.fill();
          ctx.fillStyle = col;
          roundRect(ctx, -8, -5, 16, 10, 2);
          ctx.fill();
          ctx.fillStyle = '#fff5d7';
          for (const x of [-4, 0, 4]) {
            ctx.beginPath();
            ctx.moveTo(x - 1.5, 3);
            ctx.lineTo(x - 1.5, -1);
            ctx.lineTo(x, -4);
            ctx.lineTo(x + 1.5, -1);
            ctx.lineTo(x + 1.5, 3);
            ctx.closePath();
            ctx.fill();
          }
        } else if (l.itemId === 'medkit') {
          // Жёсткий аптечный футляр: светлая кромка, красная крышка и ручка.
          ctx.fillStyle = shade(col, -0.55);
          roundRect(ctx, -10, -7, 20, 15, 3);
          ctx.fill();
          ctx.fillStyle = '#f4f7fc';
          roundRect(ctx, -8.5, -6, 17, 13, 2.5);
          ctx.fill();
          ctx.strokeStyle = 'rgba(24,33,46,0.72)';
          ctx.lineWidth = 1;
          ctx.stroke();
          ctx.fillStyle = shade(col, -0.12);
          roundRect(ctx, -6.5, -4.6, 13, 9.6, 2);
          ctx.fill();
          ctx.fillStyle = shade(col, 0.22);
          ctx.fillRect(-5.4, -3.7, 10.8, 1.1);
          ctx.fillStyle = '#fff';
          ctx.fillRect(-1.45, -2.8, 2.9, 6);
          ctx.fillRect(-3, -1.25, 6, 2.5);
          ctx.strokeStyle = '#d6dfec';
          ctx.lineWidth = 1.4;
          roundRect(ctx, -3.1, -9, 6.2, 3.2, 1.4);
          ctx.stroke();
        } else {
          roundRect(ctx, -9, -6, 18, 13, 3);
          ctx.fill();
          ctx.stroke();
          ctx.fillStyle = '#fff';
          ctx.fillRect(-5, -1.5, 10, 3);
          ctx.fillRect(-1.5, -5, 3, 10);
        }
      }
      ctx.restore();
    }

    // chests
    for (const c of game.chests) {
      if (c.x < view.x || c.x > view.x + view.w || c.y < view.y || c.y > view.y + view.h) continue;
      ctx.save();
      ctx.translate(c.x, c.y);
      const openedAt = Number.isFinite(c.openedAt) ? c.openedAt : t - 1;
      const openT = c.opened ? clamp((t - openedAt) / 0.4, 0, 1) : 0;
      const openEase = 1 - Math.pow(1 - openT, 3);
      if (!c.opened) {
        const pulse = 0.6 + Math.sin(t * 3) * 0.2;
        const grd = ctx.createRadialGradient(0, 0, 0, 0, 0, 40);
        grd.addColorStop(0, `rgba(255,214,89,${0.35 * pulse})`);
        grd.addColorStop(1, 'rgba(255,214,89,0)');
        ctx.fillStyle = grd;
        ctx.beginPath();
        ctx.arc(0, 0, 40, 0, TAU);
        ctx.fill();
      } else if (openT < 1) {
        this._glow(ctx, 0, -5, 38, '#ffd166', 0.42 * (1 - openT));
      }
      ctx.fillStyle = 'rgba(0,0,0,0.25)';
      ctx.beginPath();
      ctx.ellipse(0, 14, 17, 6, 0, 0, TAU);
      ctx.fill();

      if (!c.opened) {
        ctx.fillStyle = '#8b5a2b';
        roundRect(ctx, -17, -12, 34, 24, 4);
        ctx.fill();
        ctx.strokeStyle = '#5a3617';
        ctx.lineWidth = 2;
        ctx.stroke();
        ctx.fillStyle = '#f2c14e';
        ctx.fillRect(-17, -4, 34, 4);
        ctx.fillRect(-4, -12, 8, 24);
      } else {
        ctx.fillStyle = '#6b4722';
        roundRect(ctx, -17, -4, 34, 16, 4);
        ctx.fill();
        ctx.fillStyle = 'rgba(24,16,9,0.9)';
        roundRect(ctx, -12, -5, 24, 9, 2);
        ctx.fill();
        if (openT < 1) {
          ctx.fillStyle = rgba('#ffd166', 0.34 * (1 - openT));
          roundRect(ctx, -9, -4, 18, 6, 2);
          ctx.fill();
        }
        ctx.fillStyle = '#c8943a';
        ctx.fillRect(-14, 3, 4, 8);
        ctx.fillRect(10, 3, 4, 8);
        ctx.fillRect(-16, 5, 32, 3);
      }

      // The lid swings back over 0.4 seconds; no per-frame animation state is needed.
      ctx.save();
      ctx.translate(0, -7);
      ctx.rotate(-1.12 * openEase);
      ctx.fillStyle = c.opened ? '#6b4722' : '#8b5a2b';
      roundRect(ctx, -17, -6, 34, 11, 4);
      ctx.fill();
      ctx.strokeStyle = '#5a3617';
      ctx.lineWidth = 2;
      ctx.stroke();
      ctx.fillStyle = '#f2c14e';
      ctx.fillRect(-17, -1, 34, 3);
      ctx.fillRect(-4, -6, 8, 11);
      ctx.restore();

      ctx.textAlign = 'center';
      if (!c.opened) {
        ctx.fillStyle = '#ffe9a8';
        roundRect(ctx, -2.5, 2, 5, 6, 1.5);
        ctx.fill();
        ctx.fillStyle = 'rgba(255,255,255,0.85)';
        ctx.font = '900 10px system-ui';
        ctx.fillText('F', 0, -22 + Math.sin(t * 5 + c.x) * 1.2);
      } else if (openT > 0.65) {
        ctx.fillStyle = '#ffd166';
        ctx.font = '900 11px system-ui';
        ctx.fillText('пусто', 0, -20);
      }
      ctx.restore();
    }
  }

  _drawBuilds(ctx, game, view, layer) {
    const t = this.time;
    for (const piece of game.builds.list) {
      if (piece.dead || piece.layer !== layer) continue;
      const r = game.builds.rectOf(piece.cx, piece.cy);
      if (r.x + r.w < view.x || r.x > view.x + view.w) continue;
      if (r.y + r.h < view.y || r.y > view.y + view.h) continue;
      if (piece.dead && t - (piece.deadAt || 0) > 0.4) continue;
      const age = piece.dead ? Math.max(0, Math.min(1, 1 - (t - (piece.deadAt || t)) / 0.4)) : 1;
      const pop = 0.9 + 0.1 * Math.max(0, Math.min(1, (t - (piece.born || 0)) * 12));
      const hpK = clamp(piece.hp / piece.maxHp, 0, 1);
      ctx.save();
      const cx = r.x + r.w / 2, cy = r.y + r.h / 2;
      ctx.translate(cx, cy);
      ctx.scale(pop, pop);
      ctx.translate(-cx, -cy);
      ctx.globalAlpha = age;
      const base = piece.color;
      if (layer === 'floor') {
        ctx.fillStyle = shade(base, -0.12);
        roundRect(ctx, r.x + 2, r.y + 2, r.w - 4, r.h - 4, 5);
        ctx.fill();
        ctx.strokeStyle = shade(base, -0.35);
        ctx.lineWidth = 2;
        ctx.stroke();
        ctx.strokeStyle = shade(base, 0.2);
        ctx.lineWidth = 2;
        for (let i = 1; i < 4; i++) {
          ctx.beginPath();
          ctx.moveTo(r.x + 5, r.y + (r.h / 4) * i);
          ctx.lineTo(r.x + r.w - 5, r.y + (r.h / 4) * i);
          ctx.stroke();
        }
      } else if (layer === 'ramp') {
        const rot = piece.rot ?? 0;
        ctx.translate(cx, cy);
        ctx.rotate((rot * Math.PI) / 2);
        ctx.translate(-cx, -cy);
        const g = ctx.createLinearGradient(r.x, r.y, r.x + r.w, r.y + r.h);
        g.addColorStop(0, shade(base, 0.18));
        g.addColorStop(1, shade(base, -0.2));
        ctx.fillStyle = g;
        roundRect(ctx, r.x + 1, r.y + 1, r.w - 2, r.h - 2, 4);
        ctx.fill();
        ctx.strokeStyle = shade(base, -0.35);
        ctx.lineWidth = 2.2;
        ctx.stroke();
        // direction chevrons
        ctx.fillStyle = 'rgba(255,255,255,0.35)';
        for (let i = 0; i < 2; i++) {
          const x = r.x + r.w * (0.3 + i * 0.34);
          ctx.beginPath();
          ctx.moveTo(x - 6, r.y + 12);
          ctx.lineTo(x + 8, cy);
          ctx.lineTo(x - 6, r.y + r.h - 12);
          ctx.lineTo(x - 1, r.y + r.h - 12);
          ctx.lineTo(x + 13, cy);
          ctx.lineTo(x - 1, r.y + 12);
          ctx.closePath();
          ctx.fill();
        }
      } else {
        // wall — wooden panel
        ctx.fillStyle = 'rgba(0,0,0,0.22)';
        roundRect(ctx, r.x + 4, r.y + 6, r.w - 4, r.h - 2, 5);
        ctx.fill();
        const g = ctx.createLinearGradient(r.x, r.y, r.x, r.y + r.h);
        g.addColorStop(0, shade(base, 0.22));
        g.addColorStop(0.5, base);
        g.addColorStop(1, shade(base, -0.28));
        ctx.fillStyle = g;
        roundRect(ctx, r.x + 1.5, r.y + 1.5, r.w - 3, r.h - 5, 5);
        ctx.fill();
        ctx.strokeStyle = shade(base, -0.42);
        ctx.lineWidth = 2.4;
        ctx.stroke();
        ctx.strokeStyle = shade(base, -0.22);
        ctx.lineWidth = 1.6;
        for (let i = 1; i < 3; i++) {
          ctx.beginPath();
          ctx.moveTo(r.x + 5, r.y + (r.h / 3) * i);
          ctx.lineTo(r.x + r.w - 5, r.y + (r.h / 3) * i);
          ctx.stroke();
        }
        // nails
        ctx.fillStyle = shade(base, -0.5);
        for (const [nx, ny] of [[8, 8], [r.w - 8, 8], [8, r.h - 12], [r.w - 8, r.h - 12]]) {
          ctx.beginPath();
          ctx.arc(r.x + nx, r.y + ny, 1.6, 0, TAU);
          ctx.fill();
        }
      }
      // damage overlay
      if (hpK < 0.999) {
        ctx.globalAlpha = age * (1 - hpK) * 0.55;
        ctx.strokeStyle = '#2a2118';
        ctx.lineWidth = 1.4;
        const seed = (piece.cx * 7 + piece.cy * 13) % 5;
        for (let i = 0; i < 3; i++) {
          ctx.beginPath();
          ctx.moveTo(r.x + 8 + i * 14, r.y + 6 + ((seed + i * 9) % 20));
          ctx.lineTo(r.x + 16 + i * 14, r.y + 22 + ((seed + i * 7) % 18));
          ctx.stroke();
        }
      }
      ctx.restore();
    }
  }

  _getPropSprite(prop, game) {
    if (!['tree', 'rock', 'crate', 'barrel'].includes(prop.kind)
      || typeof document === 'undefined' || typeof document.createElement !== 'function') return null;

    const season = prop.kind === 'rock' ? game.map.season : '';
    const key = JSON.stringify([prop.kind, prop.r, prop.c, !!prop.snow, season,
      prop.kind === 'tree' ? (prop.sway ?? 0) : 0]);
    let sprite = this.propSpriteCache.get(key);
    if (sprite) {
      // Недавно использованные спрайты остаются в кэше, а смена карты не даёт
      // расти ему без ограничений.
      this.propSpriteCache.delete(key);
      this.propSpriteCache.set(key, sprite);
      return sprite;
    }

    const r = Math.max(1, Number(prop.r) || 1);
    const tree = prop.kind === 'tree';
    const marginX = tree ? 2.15 * r + 4 : r + 8;
    const marginY = tree ? 1.15 * r + 4 : r + 8;
    const canvas = document.createElement('canvas');
    canvas.width = Math.ceil(tree ? 4.3 * r + 8 : 2 * r + 16);
    canvas.height = Math.ceil(tree ? 3.5 * r + 8 : 2 * r + 16);
    const spriteCtx = canvas.getContext('2d');
    if (!spriteCtx) return null;

    try {
      spriteCtx.translate(marginX, marginY);
      const cachedProp = {
        ...prop,
        x: 0,
        y: 0,
        // Повреждение меняется в игре, а его лёгкий hit-flash рисуется отдельно.
        hp: prop.maxHp ?? prop.hp,
        maxHp: prop.maxHp ?? prop.hp,
      };
      this._buildingPropCache = true;
      this._drawProps(spriteCtx, { props: [cachedProp], map: game.map },
        { x: -r - 1, y: -r - 1, w: 2 * r + 2, h: 2 * r + 2 });
    } catch {
      return null;
    } finally {
      this._buildingPropCache = false;
    }

    sprite = { canvas, anchorX: marginX, anchorY: marginY };
    // Ограниченный LRU: спрайты между рендер-кадрами переиспользуются, но
    // долгие матчи с разными картами/сезонами не накапливают canvas бесконечно.
    while (this.propSpriteCache.size >= 128) {
      this.propSpriteCache.delete(this.propSpriteCache.keys().next().value);
    }
    this.propSpriteCache.set(key, sprite);
    return sprite;
  }

  _drawProps(ctx, game, view, minY = null) {
    const t = this.time;
    for (const p of game.props) {
      if (p.hp <= 0) continue;
      if (minY != null && p.y <= minY) continue;
      if (p.x + p.r < view.x || p.x - p.r > view.x + view.w) continue;
      if (p.y + p.r < view.y || p.y - p.r > view.y + view.h) continue;
      if (!this._buildingPropCache) {
        const sprite = this._getPropSprite(p, game);
        if (sprite) {
          ctx.save();
          if (p.kind === 'tree') {
            // Крона и ствол вращаются одной лёгкой амплитудой. Дорогая заливка,
            // тень и детали дерева уже запечены в спрайте.
            ctx.translate(p.x, p.y);
            ctx.rotate(Math.sin(t * 1.4 + (p.sway || 0)) * 0.05);
            ctx.drawImage(sprite.canvas, -sprite.anchorX, -sprite.anchorY);
            if (p.hp < p.maxHp) {
              ctx.fillStyle = 'rgba(255,255,255,0.22)';
              ctx.beginPath();
              ctx.arc(0, 0, p.r * 1.1, 0, TAU);
              ctx.fill();
            }
          } else {
            ctx.drawImage(sprite.canvas, p.x - sprite.anchorX, p.y - sprite.anchorY);
          }
          ctx.restore();
          continue;
        }
      }
      ctx.save();
      ctx.translate(p.x, p.y);
      if (p.kind === 'tree') {
        const sway = this._buildingPropCache ? 0 : Math.sin(t * 1.4 + (p.sway || 0)) * 0.05;
        // мягкая тень под кроной (радиальная, а не эллипс-плашка)
        ctx.save();
        ctx.translate(p.r * 0.35, p.r * 0.9);
        ctx.scale(1, 0.5);
        const tsh = ctx.createRadialGradient(0, 0, 2, 0, 0, p.r * 1.5);
        tsh.addColorStop(0, 'rgba(6,16,10,0.34)');
        tsh.addColorStop(0.7, 'rgba(6,16,10,0.14)');
        tsh.addColorStop(1, 'rgba(6,16,10,0)');
        ctx.fillStyle = tsh;
        ctx.beginPath();
        ctx.arc(0, 0, p.r * 1.5, 0, TAU);
        ctx.fill();
        ctx.restore();
        // ствол с корой: два тона и корни
        const bark = '#6b4a2b';
        ctx.fillStyle = shade(bark, -0.25);
        ctx.beginPath();
        ctx.moveTo(-p.r * 0.3, p.r * 0.9);
        ctx.lineTo(-p.r * 0.14, p.r * 0.06);
        ctx.lineTo(p.r * 0.14, p.r * 0.06);
        ctx.lineTo(p.r * 0.3, p.r * 0.9);
        ctx.closePath();
        ctx.fill();
        ctx.fillStyle = bark;
        ctx.fillRect(-p.r * 0.16, p.r * 0.05, p.r * 0.32, p.r * 0.8);
        ctx.fillStyle = 'rgba(255,236,204,0.18)';
        ctx.fillRect(-p.r * 0.14, p.r * 0.05, p.r * 0.1, p.r * 0.78);
        ctx.strokeStyle = shade(bark, -0.4);
        ctx.lineWidth = 1.2;
        for (let i = 0; i < 3; i++) {
          const yy = p.r * (0.18 + i * 0.2);
          ctx.beginPath();
          ctx.moveTo(-p.r * 0.12, yy);
          ctx.lineTo(p.r * 0.12, yy + p.r * 0.04);
          ctx.stroke();
        }
        ctx.rotate(sway);
        // крона: тёмная подложка, основной объём, свет с левого верха и блики листвы
        const c = p.c;
        const deep = shade(c, -0.34);
        const lit = shade(c, 0.26);
        const bright = shade(c, 0.44);
        // рваный контур: крупные комки вплотную к общему кругу, без «шипов»
        ctx.fillStyle = deep;
        for (let i = 0; i < 6; i++) {
          const a = (i / 6) * TAU + (p.sway || 0);
          ctx.beginPath();
          ctx.arc(Math.cos(a) * p.r * 0.42, Math.sin(a) * p.r * 0.4 + 3,
                  p.r * 0.6, 0, TAU);
          ctx.fill();
        }
        const body = ctx.createRadialGradient(-p.r * 0.34, -p.r * 0.44, p.r * 0.12, 0, 0, p.r * 1.08);
        body.addColorStop(0, bright);
        body.addColorStop(0.28, lit);
        body.addColorStop(0.7, c);
        body.addColorStop(1, shade(c, -0.46));
        ctx.fillStyle = body;
        ctx.beginPath();
        ctx.arc(0, 0, p.r * 0.96, 0, TAU);
        ctx.fill();
        // тёмный низ кроны: под листвой глубокая тень, объём читается сразу
        ctx.save();
        ctx.globalAlpha = 0.5;
        const under = ctx.createRadialGradient(p.r * 0.2, p.r * 0.5, p.r * 0.1, p.r * 0.15, p.r * 0.45, p.r * 0.95);
        under.addColorStop(0, shade(c, -0.6));
        under.addColorStop(1, rgba(c, 0));
        ctx.fillStyle = under;
        ctx.beginPath();
        ctx.arc(0, 0, p.r * 0.96, 0, TAU);
        ctx.fill();
        ctx.restore();
        // листва: короткие светлые мазки-«листики» в верхней левой части
        ctx.save();
        ctx.globalAlpha = 0.55;
        ctx.fillStyle = bright;
        for (let i = 0; i < 10; i++) {
          const a = -2.6 + i * 0.26;
          const rr = p.r * (0.42 + (i % 3) * 0.12);
          ctx.beginPath();
          ctx.ellipse(Math.cos(a) * rr, Math.sin(a) * rr, p.r * 0.13, p.r * 0.08, a, 0, TAU);
          ctx.fill();
        }
        ctx.restore();
        ctx.fillStyle = shade(c, 0.2);
        ctx.beginPath();
        ctx.arc(-p.r * 0.34, -p.r * 0.46, p.r * 0.3, 0, TAU);
        ctx.fill();
        // снежные шапки на ёлке: зимняя карта читается сразу, коллайдер тот же
        if (p.snow) {
          ctx.save();
          ctx.globalAlpha = 0.92;
          ctx.fillStyle = '#f4f9ff';
          for (let i = 0; i < 5; i++) {
            const a = -2.5 + i * 0.62;
            const rr = p.r * (0.56 + (i % 2) * 0.16);
            ctx.beginPath();
            ctx.ellipse(Math.cos(a) * rr, Math.sin(a) * rr - p.r * 0.12,
              p.r * 0.3, p.r * 0.16, a + 0.4, 0, TAU);
            ctx.fill();
          }
          ctx.beginPath();
          ctx.ellipse(0, -p.r * 0.72, p.r * 0.44, p.r * 0.2, 0, 0, TAU);
          ctx.fill();
          ctx.restore();
        }
        // hit dust
        if (p.hp < p.maxHp) {
          ctx.fillStyle = 'rgba(255,255,255,0.22)';
          ctx.beginPath();
          ctx.arc(0, 0, p.r * 1.1, 0, TAU);
          ctx.fill();
        }
      } else if (p.kind === 'rock') {
        ctx.fillStyle = 'rgba(0,0,0,0.22)';
        ctx.beginPath();
        ctx.ellipse(4, 6, p.r, p.r * 0.55, 0, 0, TAU);
        ctx.fill();
        ctx.fillStyle = shade(p.c, -0.15);
        ctx.beginPath();
        ctx.moveTo(-p.r, p.r * 0.4);
        ctx.lineTo(-p.r * 0.6, -p.r * 0.7);
        ctx.lineTo(p.r * 0.2, -p.r);
        ctx.lineTo(p.r, -p.r * 0.1);
        ctx.lineTo(p.r * 0.7, p.r * 0.8);
        ctx.lineTo(-p.r * 0.4, p.r * 0.9);
        ctx.closePath();
        ctx.fill();
        ctx.fillStyle = shade(p.c, 0.28);
        ctx.beginPath();
        ctx.moveTo(-p.r * 0.5, -p.r * 0.4);
        ctx.lineTo(p.r * 0.1, -p.r * 0.85);
        ctx.lineTo(p.r * 0.55, -p.r * 0.15);
        ctx.lineTo(-p.r * 0.2, 0);
        ctx.closePath();
        ctx.fill();
        if (game.map.season === 'winter' || game.map.season === 'winter_night') {
          ctx.fillStyle = 'rgba(244, 249, 255, 0.9)';
          ctx.beginPath();
          ctx.moveTo(-p.r * 0.5, -p.r * 0.42);
          ctx.lineTo(p.r * 0.08, -p.r * 0.86);
          ctx.lineTo(p.r * 0.5, -p.r * 0.2);
          ctx.lineTo(-p.r * 0.1, -p.r * 0.14);
          ctx.closePath();
          ctx.fill();
        }
      } else if (p.kind === 'crate') {
        const r = p.r;
        ctx.fillStyle = 'rgba(0,0,0,0.24)';
        ctx.fillRect(-r + 4, -r + 6, r * 2, r * 2);
        // bevelled front plane with a darker right/bottom edge for depth
        ctx.fillStyle = shade(p.c, -0.42);
        ctx.beginPath();
        ctx.moveTo(-r, -r + 2);
        ctx.lineTo(r - 1, -r + 2);
        ctx.lineTo(r + 3, -r + 6);
        ctx.lineTo(r + 3, r + 2);
        ctx.lineTo(r - 1, r - 2);
        ctx.lineTo(-r, r - 2);
        ctx.closePath();
        ctx.fill();
        const wood = ctx.createLinearGradient(-r, -r, r, r);
        wood.addColorStop(0, shade(p.c, 0.22));
        wood.addColorStop(0.48, p.c);
        wood.addColorStop(1, shade(p.c, -0.22));
        ctx.fillStyle = wood;
        ctx.fillRect(-r, -r, r * 2 - 3, r * 2 - 3);
        ctx.strokeStyle = shade(p.c, -0.55);
        ctx.lineWidth = 2.5;
        ctx.strokeRect(-r, -r, r * 2 - 3, r * 2 - 3);
        // Three uneven boards and a pair of reinforced diagonal braces.
        ctx.strokeStyle = 'rgba(73,47,25,0.58)';
        ctx.lineWidth = 1.1;
        for (const x of [-r * 0.34, r * 0.34]) {
          ctx.beginPath();
          ctx.moveTo(x, -r + 4);
          ctx.lineTo(x + (x < 0 ? 1.2 : -1.2), r - 5);
          ctx.stroke();
        }
        ctx.strokeStyle = shade(p.c, -0.48);
        ctx.lineWidth = Math.max(2.4, r * 0.12);
        ctx.beginPath();
        ctx.moveTo(-r + 3, -r + 3);
        ctx.lineTo(r - 5, r - 5);
        ctx.moveTo(r - 5, -r + 3);
        ctx.lineTo(-r + 3, r - 5);
        ctx.stroke();
        ctx.strokeStyle = 'rgba(255,225,174,0.32)';
        ctx.lineWidth = Math.max(0.8, r * 0.035);
        ctx.beginPath();
        ctx.moveTo(-r + 4, -r + 3);
        ctx.lineTo(r - 6, r - 6);
        ctx.moveTo(r - 6, -r + 3);
        ctx.lineTo(-r + 4, r - 6);
        ctx.stroke();
        // Small metal corner plates and nail heads make it read as a crate, not a tile.
        ctx.fillStyle = '#778394';
        for (const [x, y] of [[-r + 3, -r + 3], [r - 8, -r + 3], [-r + 3, r - 8], [r - 8, r - 8]]) {
          roundRect(ctx, x, y, 5, 5, 1.2);
          ctx.fill();
          ctx.fillStyle = '#d4dce5';
          ctx.beginPath();
          ctx.arc(x + 2.5, y + 2.5, 0.9, 0, TAU);
          ctx.fill();
          ctx.fillStyle = '#778394';
        }
        ctx.fillStyle = 'rgba(255,255,255,0.22)';
        ctx.fillRect(-r + 2, -r + 2, r * 1.2, 2);
      } else if (p.kind === 'barrel') {
        const r = p.r;
        ctx.fillStyle = 'rgba(0,0,0,0.24)';
        ctx.beginPath();
        ctx.ellipse(4, 5, r * 1.05, r * 0.65, 0, 0, TAU);
        ctx.fill();
        const g = ctx.createRadialGradient(-r * 0.3, -r * 0.34, 1, 0, 0, r * 1.08);
        g.addColorStop(0, shade(p.c, 0.34));
        g.addColorStop(0.48, p.c);
        g.addColorStop(1, shade(p.c, -0.34));
        ctx.fillStyle = g;
        ctx.beginPath();
        ctx.arc(0, 0, r, 0, TAU);
        ctx.fill();
        // Top rim, inset lid, and concentric steel hoops.
        ctx.strokeStyle = 'rgba(22,28,36,0.85)';
        ctx.lineWidth = Math.max(2, r * 0.1);
        ctx.beginPath();
        ctx.arc(0, 0, r * 0.86, 0, TAU);
        ctx.stroke();
        ctx.strokeStyle = 'rgba(198,211,225,0.68)';
        ctx.lineWidth = Math.max(0.8, r * 0.035);
        ctx.beginPath();
        ctx.arc(-r * 0.02, -r * 0.02, r * 0.78, 0, TAU);
        ctx.stroke();
        ctx.strokeStyle = 'rgba(35,43,54,0.72)';
        ctx.lineWidth = Math.max(1.4, r * 0.07);
        for (const k of [0.48, 0.68]) {
          ctx.beginPath();
          ctx.arc(0, 0, r * k, Math.PI * 1.05, Math.PI * 1.95);
          ctx.stroke();
        }
        // Lid seams and the bung plug.
        ctx.strokeStyle = 'rgba(25,31,39,0.48)';
        ctx.lineWidth = Math.max(0.7, r * 0.025);
        for (let i = 0; i < 6; i++) {
          const a = (i / 6) * TAU;
          ctx.beginPath();
          ctx.moveTo(Math.cos(a) * r * 0.24, Math.sin(a) * r * 0.24);
          ctx.lineTo(Math.cos(a) * r * 0.7, Math.sin(a) * r * 0.7);
          ctx.stroke();
        }
        ctx.fillStyle = shade(p.c, -0.42);
        ctx.beginPath();
        ctx.arc(r * 0.2, -r * 0.12, Math.max(2, r * 0.13), 0, TAU);
        ctx.fill();
        ctx.fillStyle = 'rgba(225,235,245,0.75)';
        ctx.beginPath();
        ctx.arc(r * 0.2, -r * 0.12, Math.max(0.8, r * 0.045), 0, TAU);
        ctx.fill();
        ctx.strokeStyle = 'rgba(255,255,255,0.3)';
        ctx.lineWidth = Math.max(0.8, r * 0.035);
        ctx.beginPath();
        ctx.arc(-r * 0.13, -r * 0.14, r * 0.64, -2.55, -1.15);
        ctx.stroke();
      }
      ctx.restore();
    }
  }

  _drawBuildings(ctx, game, view) {
    for (const b of game.map.buildings) {
      if (b.x + b.w < view.x || b.x > view.x + view.w) continue;
      if (b.y + b.h < view.y || b.y > view.y + view.h) continue;
      // мягкая контактная тень: несколько слоёв вместо одной жёсткой плашки
      ctx.save();
      for (let k = 3; k >= 0; k--) {
        ctx.fillStyle = `rgba(12,22,16,${0.06 + k * 0.035})`;
        roundRect(ctx, b.x + 4 + k * 3, b.y + 5 + k * 3, b.w, b.h, 6 + k * 2);
        ctx.fill();
      }
      // roof (top strip) to give a sense of depth
      const roi = ctx.createLinearGradient(b.x, b.y, b.x, b.y + b.h);
      roi.addColorStop(0, 'rgba(255,255,255,0.45)');
      roi.addColorStop(0.12, 'rgba(255,255,255,0.0)');
      ctx.fillStyle = roi;
      ctx.fillRect(b.x, b.y, b.w, b.h);
      ctx.restore();

      ctx.save();
      roundRect(ctx, b.x, b.y, b.w, b.h, 6);
      ctx.clip();
      // wall segments
      for (const w of game.buildingWalls) {
        if (w.building !== b) continue;
        if (w.x + w.w < view.x || w.x > view.x + view.w) continue;
        if (w.y + w.h < view.y || w.y > view.y + view.h) continue;
        ctx.save();
        const vertical = w.h > w.w;
        const g = vertical
          ? ctx.createLinearGradient(w.x, w.y, w.x + w.w, w.y)
          : ctx.createLinearGradient(w.x, w.y, w.x, w.y + w.h);
        g.addColorStop(0, '#e5d6bb');
        g.addColorStop(0.45, '#c3ad8b');
        g.addColorStop(1, '#8d7758');
        ctx.fillStyle = g;
        ctx.fillRect(w.x, w.y, w.w, w.h);
        ctx.strokeStyle = 'rgba(74,62,46,0.9)';
        ctx.lineWidth = 1.6;
        ctx.strokeRect(w.x, w.y, w.w, w.h);
        ctx.strokeStyle = 'rgba(255,255,255,0.22)';
        ctx.lineWidth = 1;
        if (vertical) {
          ctx.beginPath();
          ctx.moveTo(w.x + 2.5, w.y + 1);
          ctx.lineTo(w.x + 2.5, w.y + w.h - 1);
          ctx.stroke();
        } else {
          ctx.beginPath();
          ctx.moveTo(w.x + 1, w.y + 2.5);
          ctx.lineTo(w.x + w.w - 1, w.y + 2.5);
          ctx.stroke();
        }
        // brick texture
        ctx.strokeStyle = 'rgba(120,104,84,0.3)';
        ctx.lineWidth = 1;
        if (vertical) {
          for (let y = w.y + 14; y < w.y + w.h; y += 16) {
            ctx.beginPath();
            ctx.moveTo(w.x + 2, y);
            ctx.lineTo(w.x + w.w - 2, y);
            ctx.stroke();
          }
        } else {
          for (let x = w.x + 16; x < w.x + w.w; x += 20) {
            ctx.beginPath();
            ctx.moveTo(x, w.y + 2);
            ctx.lineTo(x, w.y + w.h - 2);
            ctx.stroke();
          }
        }
        ctx.restore();
      }
      ctx.restore();
      // doorway frames
      ctx.save();
      for (const d of b.doors) {
        let x, y, w2, h2;
        const t = 14;
        const gap = 54;
        if (d.side === 'top') { w2 = gap; h2 = t; x = b.x + b.w * d.pos - w2 / 2; y = b.y; }
        else if (d.side === 'bottom') { w2 = gap; h2 = t; x = b.x + b.w * d.pos - w2 / 2; y = b.y + b.h - t; }
        else if (d.side === 'left') { w2 = t; h2 = gap; x = b.x; y = b.y + b.h * d.pos - h2 / 2; }
        else { w2 = t; h2 = gap; x = b.x + b.w - t; y = b.y + b.h * d.pos - h2 / 2; }
        ctx.fillStyle = 'rgba(70,55,40,0.35)';
        ctx.fillRect(x, y, w2, h2);
      }
      ctx.restore();
    }
  }

  _drawGhost(ctx, ghost) {
    const r = ghost.rect;
    ctx.save();
    const col = ghost.ok ? '#7CFFA0' : '#FF6B6B';
    // Только четыре уголка: без заливки и полной рамки, чтобы в центре
    // экрана больше не появлялся полупрозрачный прямоугольник.
    ctx.globalAlpha = 0.92;
    ctx.strokeStyle = col;
    ctx.lineWidth = 2.5;
    ctx.lineCap = 'butt';
    const c = Math.min(12, r.w * 0.22, r.h * 0.22);
    for (const [ox, oy, sx, sy] of [[0, 0, 1, 1], [r.w, 0, -1, 1], [0, r.h, 1, -1], [r.w, r.h, -1, -1]]) {
      ctx.beginPath();
      ctx.moveTo(r.x + ox + sx * c, r.y + oy);
      ctx.lineTo(r.x + ox, r.y + oy);
      ctx.lineTo(r.x + ox, r.y + oy + sy * c);
      ctx.stroke();
    }
    if (ghost.piece === 'ramp') {
      ctx.save();
      ctx.translate(r.x + r.w / 2, r.y + r.h / 2);
      ctx.rotate(((ghost.rot || 0) * Math.PI) / 2);
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.moveTo(-r.w * 0.28, r.h * 0.28);
      ctx.lineTo(r.w * 0.28, -r.h * 0.28);
      ctx.lineTo(r.w * 0.14, -r.h * 0.28);
      ctx.moveTo(r.w * 0.28, -r.h * 0.28);
      ctx.lineTo(r.w * 0.28, -r.h * 0.14);
      ctx.stroke();
      ctx.restore();
    }
    ctx.restore();
  }

  _drawPlayers(ctx, game, view) {
    const alpha = this.renderAlpha;
    const list = game.players
      .filter((p) => {
        const x = interpolateRenderValue(p, 'x', alpha);
        const y = interpolateRenderValue(p, 'y', alpha);
        return p.alive && x + 40 > view.x && x - 40 < view.x + view.w
          && y + 40 > view.y && y - 40 < view.y + view.h;
      })
      .sort((a, b) => interpolateRenderValue(a, 'y', alpha) - interpolateRenderValue(b, 'y', alpha));

    for (const p of list) {
      const isYou = p === game.player;
      const x = interpolateRenderValue(p, 'x', alpha);
      const y = interpolateRenderValue(p, 'y', alpha);
      const angle = interpolateRenderAngle(p, alpha);
      const stepPhase = interpolateRenderValue(p, 'stepPhase', alpha);
      const walking = p.walking ?? p.moving;
      const hero = battleHeroSprite(p.skinId);
      const walkPhase = ((Number(stepPhase) || 0) % TAU + TAU) % TAU;
      const walkIndex = walking && hero.walkCount
        ? Math.floor((walkPhase / TAU) * hero.walkCount) : -1;
      const frameIndex = walkIndex < 0 ? 0 : walkIndex + 1;
      const spriteH = p.r * 2.8;
      const spriteScale = spriteH / BATTLE_HERO.rows;
      const spriteW = spriteH * BATTLE_HERO.cols / BATTLE_HERO.rows;
      const pivotX = (BATTLE_HERO.pivot?.x ?? BATTLE_HERO.cols / 2) * spriteScale;
      const pivotY = (BATTLE_HERO.pivot?.y ?? BATTLE_HERO.rows) * spriteScale;
      const spriteBox = [-spriteW / 2, -spriteH / 2, spriteW, spriteH];
      const facingLeft = Math.cos(angle) < -1e-6;
      const footLocalX = (pivotX - spriteW / 2) * (facingLeft ? -1 : 1);
      const footLocalY = pivotY - spriteH / 2;
      const footX = footLocalX;
      const footY = footLocalY;
      ctx.save();
      // Корпус остаётся вертикальным над коллизией; pivot держит тень у ног.
      ctx.translate(x, y);

      // мягкая тень под фактической точкой контакта ступней
      ctx.save();
      ctx.translate(footX, footY);
      ctx.scale(1, 0.46);
      const sh = ctx.createRadialGradient(0, 0, 2, 0, 0, 20);
      sh.addColorStop(0, 'rgba(8,16,10,0.34)');
      sh.addColorStop(0.6, 'rgba(8,16,10,0.16)');
      sh.addColorStop(1, 'rgba(8,16,10,0)');
      ctx.fillStyle = sh;
      ctx.beginPath();
      ctx.arc(0, 0, 20, 0, TAU);
      ctx.fill();
      ctx.restore();

      // A short directional streak makes the dash readable without spawning
      // extra particles or allocating an off-screen surface every frame.
      if (p.dashT > 0) {
        const k = clamp(p.dashT / 0.16, 0, 1);
        const length = 24 + 28 * k;
        ctx.save();
        ctx.rotate(p.dashAng);
        const streak = ctx.createLinearGradient(-length, 0, -5, 0);
        streak.addColorStop(0, 'rgba(92,178,255,0)');
        streak.addColorStop(0.72, `rgba(92,178,255,${0.48 * k})`);
        streak.addColorStop(1, `rgba(225,248,255,${0.84 * k})`);
        ctx.strokeStyle = streak;
        ctx.lineCap = 'round';
        ctx.lineWidth = 14 * k;
        ctx.beginPath();
        ctx.moveTo(-length, 0);
        ctx.lineTo(-7, 0);
        ctx.stroke();
        ctx.strokeStyle = `rgba(230,248,255,${0.72 * k})`;
        ctx.lineWidth = Math.max(1, 3 * k);
        ctx.beginPath();
        ctx.moveTo(-length * 0.76, -5);
        ctx.lineTo(-9, -5);
        ctx.moveTo(-length * 0.64, 5);
        ctx.lineTo(-9, 5);
        ctx.stroke();
        ctx.restore();
      }

      // build indicator
      if (p.buildMode) {
        ctx.strokeStyle = 'rgba(255,190,80,0.9)';
        ctx.lineWidth = 2;
        ctx.setLineDash([4, 4]);
        ctx.beginPath();
        ctx.arc(0, 0, 27, 0, TAU);
        ctx.stroke();
        ctx.setLineDash([]);
      }

      // ramp arrow
      if (p.buildMode && p.buildPiece === 'ramp') {
        ctx.save();
        ctx.rotate((p.rampRot * Math.PI) / 2);
        ctx.fillStyle = 'rgba(255,190,80,0.85)';
        ctx.beginPath();
        ctx.moveTo(-6, -34);
        ctx.lineTo(6, -34);
        ctx.lineTo(0, -46);
        ctx.closePath();
        ctx.fill();
        ctx.restore();
      }

      // Исходный боевой спрайт всегда стоит вертикально: голова сверху, ноги снизу.
      // Влево он смотрит зеркально, но никогда не ложится при повороте к прицелу.
      const sourceX = frameIndex * BATTLE_HERO.cols;
      const smoothing = ctx.imageSmoothingEnabled;
      ctx.save();
      if (facingLeft) ctx.scale(-1, 1);
      ctx.imageSmoothingEnabled = false;
      ctx.drawImage(hero.body, sourceX, 0, BATTLE_HERO.cols, BATTLE_HERO.rows, ...spriteBox);
      if (p.hurtT > 0) {
        ctx.globalAlpha = Math.min(1, Math.max(0, p.hurtT) * 0.9);
        ctx.drawImage(hero.flash[frameIndex], ...spriteBox);
      }
      ctx.imageSmoothingEnabled = smoothing;
      ctx.restore();

      // Оружие лежит поверх корпуса и отдельно следует за прицелом.
      const w = p.weapon;
      if (w) {
        const st = w.stats;
        ctx.save();
        ctx.rotate(angle);
        ctx.translate(st.sx - (p.reloading ? 4 : 0), st.sy - 1);
        drawWeaponSprite(ctx, w, -6, 0, st.len + 6);
        ctx.restore();
      }

      // Кирка остаётся в руках, но не подменяет форму бойца.
      if (!p.buildMode && p.picking === 'pickaxe' && !p.isBot) {
        const swing = p.swingT > 0 ? Math.sin((1 - p.swingT) * Math.PI) * 0.7 : 0;
        ctx.save();
        ctx.rotate(angle);
        ctx.translate(24, 0);
        ctx.rotate(swing - 0.2);
        ctx.strokeStyle = '#8a5a33';
        ctx.lineWidth = 4;
        ctx.beginPath();
        ctx.moveTo(0, 0);
        ctx.lineTo(16, 0);
        ctx.stroke();
        ctx.fillStyle = '#cfd6df';
        ctx.beginPath();
        ctx.moveTo(14, -2);
        ctx.lineTo(26, -10);
        ctx.lineTo(28, -6);
        ctx.lineTo(18, 2);
        ctx.closePath();
        ctx.fill();
        ctx.restore();
      }

      // health bar above heads (bots)
      if (!isYou) {
        const bw = 42;
        const y = -p.r - 18;
        ctx.fillStyle = 'rgba(0,0,0,0.5)';
        roundRect(ctx, -bw / 2, y, bw, 6, 3);
        ctx.fill();
        ctx.fillStyle = p.isBot ? '#ff6b6b' : '#5ee07a';
        roundRect(ctx, -bw / 2 + 0.5, y + 0.5, (bw - 1) * clamp(p.hp / p.maxHp, 0, 1), 5, 2.5);
        ctx.fill();
        if (p.shield > 0) {
          ctx.fillStyle = '#59a8ff';
          roundRect(ctx, -bw / 2 + 0.5, y - 4, (bw - 1) * clamp(p.shield / p.maxShield, 0, 1), 3, 1.5);
          ctx.fill();
        }
        ctx.fillStyle = 'rgba(255,255,255,0.9)';
        ctx.font = '700 10px system-ui, sans-serif';
        ctx.textAlign = 'center';
        ctx.fillText(p.name, 0, y - 8);
      } else {
        // player marker ring
        ctx.strokeStyle = 'rgba(255,255,255,0.5)';
        ctx.lineWidth = 1.5;
        ctx.beginPath();
        ctx.arc(0, 0, p.r + 5, 0, TAU);
        ctx.stroke();
      }
      if (p.adrenalineT > 0) {
        ctx.strokeStyle = rgba(ITEMS.adrenaline.color, 0.9);
        ctx.lineWidth = 2;
        ctx.setLineDash([3, 3]);
        ctx.beginPath();
        ctx.arc(0, 0, p.r + 8, 0, TAU);
        ctx.stroke();
        ctx.setLineDash([]);
      }

      // storm shimmer on player
      if (p.inStorm) {
        ctx.fillStyle = 'rgba(160,110,255,0.18)';
        ctx.beginPath();
        ctx.arc(0, 0, p.r + 4, 0, TAU);
        ctx.fill();
      }
      ctx.restore();
    }
  }

  _drawStorm(ctx, game, view) {
    const s = this.renderStorm || game.storm;
    ctx.save();
    // Тренировка: шторм не активен — вместо фиолетовой заливки только спокойный контур.
    if ((game.modePreset?.stormScale ?? 1) === 0) {
      ctx.setLineDash([10, 16]);
      ctx.lineWidth = 2;
      ctx.strokeStyle = 'rgba(120,200,255,0.16)';
      ctx.beginPath();
      ctx.arc(s.x, s.y, s.r, 0, TAU);
      ctx.stroke();
      ctx.setLineDash([]);
      ctx.restore();
      return;
    }
    // darken everything outside circle using even-odd
    ctx.beginPath();
    ctx.rect(view.x - 100, view.y - 100, view.w + 200, view.h + 200);
    ctx.arc(s.x, s.y, s.r, 0, TAU, true);
    ctx.fillStyle = 'rgba(112,70,205,0.30)';
    ctx.fill('evenodd');

    // edge glow
    const t = this.time;
    ctx.lineWidth = 10;
    ctx.strokeStyle = 'rgba(170,120,255,0.55)';
    ctx.beginPath();
    ctx.arc(s.x, s.y, s.r, 0, TAU);
    ctx.stroke();
    ctx.lineWidth = 3;
    ctx.strokeStyle = `rgba(230,205,255,${0.6 + Math.sin(t * 5) * 0.2})`;
    ctx.beginPath();
    ctx.arc(s.x, s.y, s.r + Math.sin(t * 3) * 1.5, 0, TAU);
    ctx.stroke();

    // next circle preview
    if (s.state === 'wait') {
      ctx.setLineDash([12, 12]);
      ctx.lineWidth = 2.5;
      ctx.strokeStyle = 'rgba(255,255,255,0.55)';
      ctx.beginPath();
      ctx.arc(s.tx, s.ty, s.tr, 0, TAU);
      ctx.stroke();
      ctx.setLineDash([]);
    } else {
      ctx.setLineDash([12, 12]);
      ctx.lineWidth = 2.5;
      ctx.strokeStyle = 'rgba(255,255,255,0.4)';
      ctx.beginPath();
      ctx.arc(s.tx, s.ty, s.tr, 0, TAU);
      ctx.stroke();
      ctx.setLineDash([]);
    }

    // lightning flecks around the edge
    for (let i = 0; i < 26; i++) {
      const a = (i / 26) * TAU + t * 0.15;
      const rr = s.r + Math.sin(t * 2 + i) * 8;
      const x = s.x + Math.cos(a) * rr;
      const y = s.y + Math.sin(a) * rr;
      if (x < view.x - 50 || x > view.x + view.w + 50 || y < view.y - 50 || y > view.y + view.h + 50) continue;
      ctx.fillStyle = `rgba(210,180,255,${0.4 + Math.random() * 0.4})`;
      ctx.beginPath();
      ctx.arc(x, y, 2.5, 0, TAU);
      ctx.fill();
    }
    ctx.restore();
  }

  // ------------------------------------------------------------------ HUD
  /** Верх HUD: ОДНА компактная плашка — живые, убийства, шторм и опыт. */
  _drawTopBar(ctx, game) {
    const hud = this._hudTop();
    const p = game.player;
    const s = this.renderStorm || game.storm;
    const inStorm = s.state === 'shrink';
    const phase = STORM_PHASES[Math.min(s.phase, STORM_PHASES.length - 1)];
    const k = inStorm
      ? 1 - s.timer / Math.max(0.001, s.shrinkDur)
      : 1 - s.timer / Math.max(0.001, phase.wait);
    const pillW = hud.pillW;
    const pillH = hud.pillH;
    const x0 = hud.pillCX - pillW / 2;
    const y0 = hud.pillTop;
    const portrait = hud.portrait;

    ctx.save();
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';

    // стеклянная плашка с мягкой тенью
    this._pill(x0, y0, pillW, pillH, 'rgba(10,15,25,0.72)');
    const bg = ctx.createLinearGradient(0, y0, 0, y0 + pillH);
    bg.addColorStop(0, 'rgba(24,32,48,0.55)');
    bg.addColorStop(1, 'rgba(12,18,30,0.35)');
    ctx.fillStyle = bg;
    roundRect(ctx, x0 + 1, y0 + 1, pillW - 2, pillH - 2, pillH / 2 - 1);
    ctx.fill();
    ctx.strokeStyle = inStorm ? 'rgba(255,124,224,0.38)' : 'rgba(255,255,255,0.11)';
    ctx.lineWidth = 1;
    roundRect(ctx, x0 + 0.5, y0 + 0.5, pillW - 1, pillH - 1, pillH / 2);
    ctx.stroke();

    // ---- левая часть: живые / убийства --------------------------------
    const colW = portrait ? 58 : Math.min(84, pillW * 0.26);
    const numY = y0 + (portrait ? 17 : 20);
    const labY = numY + 14;
    ctx.fillStyle = '#ffffff';
    ctx.font = `900 ${portrait ? 17 : 19}px system-ui, sans-serif`;
    ctx.fillText(`${game.aliveCount}`, x0 + colW * 0.5, numY);
    ctx.fillStyle = '#9aa7b8';
    ctx.font = '800 8px system-ui, sans-serif';
    ctx.fillText('ЖИВЫХ', x0 + colW * 0.5, labY);
    ctx.strokeStyle = 'rgba(255,255,255,0.12)';
    ctx.beginPath();
    ctx.moveTo(x0 + colW, y0 + 9);
    ctx.lineTo(x0 + colW, y0 + pillH - 9);
    ctx.stroke();
    ctx.fillStyle = '#ffd166';
    ctx.font = `900 ${portrait ? 17 : 19}px system-ui, sans-serif`;
    ctx.fillText(`${game.kills}`, x0 + colW * 1.5, numY);
    ctx.fillStyle = '#9aa7b8';
    ctx.font = '800 8px system-ui, sans-serif';
    ctx.fillText('УБИЙСТВ', x0 + colW * 1.5, labY);
    ctx.strokeStyle = 'rgba(255,255,255,0.12)';
    ctx.beginPath();
    ctx.moveTo(x0 + colW * 2, y0 + 9);
    ctx.lineTo(x0 + colW * 2, y0 + pillH - 9);
    ctx.stroke();

    // ---- правая часть: шторм + опыт -----------------------------------
    const rx0 = x0 + colW * 2 + (portrait ? 9 : 12);
    const rx1 = x0 + pillW - (portrait ? 11 : 14);
    const rw = rx1 - rx0;
    const timerText = formatTime(Math.ceil(s.timer));
    const stormLabel = inStorm ? `СЖИМАЕТСЯ ${timerText}` : `ШТОРМ ${timerText}`;
    const stormY = portrait ? y0 + 11 : y0 + 13;

    if (portrait) {
      // Портрет: книзу места мало — «УР N» уходит на вторую строку
      // (вместо подписи «РЫВОК»), поэтому в одну строку ничего не слипается.
      ctx.textAlign = 'left';
      ctx.font = '900 10px system-ui, sans-serif';
      ctx.fillStyle = inStorm ? '#ffb3f0' : '#d3c4ff';
      ctx.fillText(stormLabel, rx0, stormY);
      if (p) {
        ctx.textAlign = 'right';
        ctx.fillStyle = '#ffd166';
        ctx.fillText(`УР ${p.level || 1}`, rx1, stormY);
      }
      ctx.fillStyle = 'rgba(30,26,48,0.9)';
      roundRect(ctx, rx0, stormY + 8, rw, 3.5, 1.75);
      ctx.fill();
      ctx.fillStyle = inStorm ? '#ff7ce0' : '#9f7cff';
      roundRect(ctx, rx0, stormY + 8, rw * clamp(k, 0, 1), 3.5, 1.75);
      ctx.fill();
      if (p) {
        const need = 120 * Math.max(1, p.level || 1);
        const xpK = clamp((p.xp || 0) / need, 0, 1);
        const ready = 1 - clamp((p.dashCd || 0) / 1.6, 0, 1);
        ctx.fillStyle = 'rgba(24,32,46,0.95)';
        roundRect(ctx, rx0, stormY + 16, rw, 3.5, 1.75);
        ctx.fill();
        ctx.fillStyle = '#ffd166';
        roundRect(ctx, rx0, stormY + 16, rw * xpK, 3.5, 1.75);
        ctx.fill();
        ctx.textAlign = 'left';
        ctx.font = '800 8px system-ui, sans-serif';
        ctx.fillStyle = 'rgba(150,168,190,0.95)';
        ctx.fillText(`${Math.round(p.xp || 0)} / ${Math.round(need)}`, rx0, stormY + 27);
        ctx.textAlign = 'right';
        ctx.fillStyle = ready >= 1 ? '#96dcff' : '#7d8ea3';
        ctx.fillText(ready >= 1 ? 'РЫВОК ГОТОВ' : `РЫВОК ${(p.dashCd || 0).toFixed(1)}`, rx1, stormY + 27);
      }
      ctx.restore();
      return;
    }

    ctx.textAlign = 'left';
    ctx.font = '900 10px system-ui, sans-serif';
    ctx.fillStyle = inStorm ? '#ffb3f0' : '#d3c4ff';
    ctx.fillText(stormLabel, rx0, stormY);
    if (p) {
      ctx.textAlign = 'right';
      ctx.fillStyle = '#ffd166';
      ctx.fillText(`УР ${p.level || 1}`, rx1, stormY);
    }
    ctx.fillStyle = 'rgba(30,26,48,0.9)';
    roundRect(ctx, rx0, y0 + 21, rw, 4, 2);
    ctx.fill();
    ctx.fillStyle = inStorm ? '#ff7ce0' : '#9f7cff';
    roundRect(ctx, rx0, y0 + 21, rw * clamp(k, 0, 1), 4, 2);
    ctx.fill();
    if (p) {
      const need = 120 * Math.max(1, p.level || 1);
      const xpK = clamp((p.xp || 0) / need, 0, 1);
      const ready = 1 - clamp((p.dashCd || 0) / 1.6, 0, 1);
      ctx.fillStyle = 'rgba(24,32,46,0.95)';
      roundRect(ctx, rx0, y0 + 30, rw, 3.5, 1.75);
      ctx.fill();
      ctx.fillStyle = '#ffd166';
      roundRect(ctx, rx0, y0 + 30, rw * xpK, 3.5, 1.75);
      ctx.fill();
      ctx.textAlign = 'left';
      ctx.font = '800 8px system-ui, sans-serif';
      ctx.fillStyle = 'rgba(150,168,190,0.95)';
      ctx.fillText(`${Math.round(p.xp || 0)} / ${Math.round(need)}`, rx0, y0 + 42);
      ctx.textAlign = 'right';
      ctx.fillStyle = ready >= 1 ? '#96dcff' : '#7d8ea3';
      ctx.fillText(ready >= 1 ? 'РЫВОК ГОТОВ' : `РЫВОК ${(p.dashCd || 0).toFixed(1)}`, rx1, y0 + 42);
    }
    ctx.restore();
  }

  // ---------------------------------------------------------- подсказка-цель
  _drawLevelDash(ctx, game) {
    const p = game.player;
    if (!p) return;
    const cx = this.vw / 2;
    const st = game.stats || {};
    let goal = null;
    if (!p.buildMode && p.mats >= 10 && (st.built || 0) === 0 && game.time > 12) {
      goal = 'B — режим стройки, поставь укрытие';
    } else if (p.ammo <= 10 && p.weapon && p.weapon.ammo <= 3) {
      goal = 'патроны на нуле — ищи жёлтые ящики или сундуки';
    } else if (p.hp < 45 && !p.inStorm && (p.items?.medkit || 0) > 0) {
      goal = 'мало здоровья: G — использовать аптечку';
    } else if (p.hp < 45 && !p.inStorm) {
      goal = 'мало здоровья: подними аптечку клавишей F, затем G';
    } else if (p.shield < 20 && (p.items?.shield || 0) > 0) {
      goal = 'мало щита: H — использовать щит';
    }
    if (!goal) return;
    ctx.save();
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    // подсказка живёт ПОД карточкой шторма, а не на фиксированной высоте —
    // иначе на телефоне она ложилась прямо на полосу опыта
    const hud = this._hudTop();
    ctx.font = `${hud.portrait ? 12 : 11}px system-ui, sans-serif`;

    if (hud.portrait) {
      // Портрет: раньше подсказка-цель вставала широкой полупрозрачной плашкой
      // ровно в середине экрана и закрывала бой. Теперь это одна строка
      // обычного текста у полосы здоровья — без панели и без центра.
      // минус отступ справа, чтобы «…» не упиралось в край экрана
      const maxW = hud.feedMaxW - 12;
      let text = goal;
      if (ctx.measureText(text).width > maxW) {
        while (text.length > 8 && ctx.measureText(`${text}…`).width > maxW) text = text.slice(0, -1);
        text = `${text}…`;
      }
      // Держимся вплотную под названием зоны и лентой боя: в середине
      // экрана строка мешала бою (оттуда её и просили убрать), а внизу —
      // стики, кнопки и полоса здоровья.
      const y = hud.feedTop + 3 * 24 + 6;
      // по левому краю, в одной колонке с лентой боя: строка читается как
      // подсказка HUD, а не как плашка по центру экрана (на неё и жаловались)
      ctx.textAlign = 'left';
      const textX = hud.feedLeft;
      // Никакой обводки: на мелком кегле жирный stroke сливался в тёмную
      // подложку — та самая «прозрачная плашка в центре». Вместо неё мягкая
      // тень: читается на траве и не превращается в прямоугольник.
      ctx.save();
      ctx.shadowColor = 'rgba(6,10,18,0.85)';
      ctx.shadowBlur = 6;
      ctx.fillStyle = 'rgba(255,217,138,0.97)';
      ctx.fillText(text, textX, y);
      ctx.restore();
      ctx.restore();
      return;
    }

    // ПК и тач-ландшафт: строка-подсказка под верхним блоком HUD — без плашки.
    // Раньше это была полупрозрачная панель по центру кадра; от неё отказались:
    // прямоугольник поверх боя мешал смотреть за персонажем.
    const y = hud.goalTop;
    const maxW = Math.min(560, this.vw - 24);
    const lines = [];
    let line = '';
    for (const word of goal.split(' ')) {
      const test = line ? `${line} ${word}` : word;
      if (ctx.measureText(test).width > maxW && line) { lines.push(line); line = word; }
      else line = test;
    }
    if (line) lines.push(line);
    const lineH = 14;
    ctx.save();
    ctx.shadowColor = 'rgba(6,10,18,0.85)';
    ctx.shadowBlur = 6;
    ctx.fillStyle = '#ffd98a';
    lines.forEach((l, i) => {
      ctx.fillText(l, cx, y - ((lines.length - 1) * lineH) / 2 + i * lineH);
    });
    ctx.restore();
    ctx.restore();
  }

  /**
   * Верхняя зона HUD. На телефоне она компактнее и центрирована иначе, чем на ПК:
   * маленький экран — единственное место, где плашки реально налезали друг на
   * друга (мини-карта, «живых/убийств», карточка шторма и лента боя).
   */
  _hudTop() {
    const touch = this.touchMode === undefined ? this.vw < 700 : !!this.touchMode;
    const pad = touch ? 10 : 14;
    // Портретный телефон — самый тесный случай. Раскладка, которая не
    // наезжает сама на себя: плашка на всю ширину сверху, под ней слева
    // миникарта, справа кнопки паузы/звука (их двигает CSS), ниже — лента.
    const portrait = touch && this.vh > this.vw;
    const contentW = this.vw - 2 * pad;
    const pillH = portrait ? 52 : (touch ? 50 : 56);
    const mini = portrait
      ? clamp(this.vw * 0.30, 90, 118)
      : Math.min(touch ? 120 : 190, this.vw * (touch ? 0.27 : 0.2));
    // портрет — во всю ширину; ландшафт и ПК — компактная плашка по центру,
    // иначе на 844×390 она растягивалась почти на весь экран
    // в ландшафте миникарта прижата к левому краю — плашку сужаем с двух
    // сторон, иначе на 640×360 она на пару пикселей наезжала на карту
    const pillW = portrait
      ? Math.max(240, contentW)
      : Math.max(240, Math.min(372, contentW - 2 * (mini + 16)));
    const miniTop = pad + pillH + 10;
    // В портрете под миникартой идут лента боя и объявления — в этом порядке
    // и без пересечений. В ландшафте лента уходит вправо от миникарты.
    // название зоны печатается под миникартой (+12 от её низа, высота ~9 px),
    // поэтому лента начинается только через 34 px — иначе строка ленты
    // накрывала название зоны
    const feedTop = portrait ? miniTop + mini + 34 : (touch ? pad + pillH + 54 : pad + pillH + 10);
    const announceTop = portrait ? feedTop + 3 * 24 + 10 : pad + pillH + 10;
    return {
      touch,
      portrait,
      pad,
      pillTop: pad,
      pillH,
      pillW,
      pillCX: portrait ? pad + pillW / 2 : this.vw / 2,
      miniSize: mini,
      // на тач-ландшафте кнопки паузы/звука стоят в правом верхнем углу —
      // миникарта уходит под них, чтобы не пересекаться
      minimapX: portrait ? pad : (touch ? pad : this.vw - mini - 14),
      minimapY: portrait ? miniTop : (touch ? pad : pad),
      feedTop,
      feedLeft: portrait ? 18 : (touch ? pad + mini + 14 : 18),
      feedMaxW: portrait ? Math.min(this.vw - 36, 420) : Math.min(this.vw - 170, 420),
      // ниже этой границы лента не рисуется — иначе наезжает на объявления
      feedLimit: portrait ? announceTop - 10 : this.vh * 0.62,
      announceTop,
      // подсказка-цель: в портрете она идёт ПОД блоком объявлений (иначе
      // «ТЫ В ШТОРМЕ» печаталось поверх «Лавина устранил Дизель»)
      goalTop: portrait ? announceTop - 4 : announceTop + 34,
      stormWarnTop: portrait ? announceTop + 40 : 0,
    };
  }

  /** Y, ниже которого DOM-объявления не залезают на HUD (см. UI.announce). */
  /** Y для DOM-предупреждения «ТЫ В ШТОРМЕ»; 0 — позицию задаёт CSS. */
  hudStormWarnTop() {
    return this._hudTop().stormWarnTop ?? 0;
  }

  hudAnnounceTop() {
    const hud = this._hudTop();
    return hud.announceTop;
  }

  _drawMinimap(ctx, game) {
    // На тач-экране карта уезжает в левый верх: правый верх занят кнопками
    // паузы и звука, и раньше они ложились ровно на карту.
    const hud = this._hudTop();
    const touch = hud.touch;
    const size = hud.miniSize;
    const x = hud.minimapX;
    const y = hud.minimapY;
    const scale = size / MAP_W;
    ctx.save();
    ctx.fillStyle = 'rgba(10,16,24,0.72)';
    roundRect(ctx, x - 6, y - 6, size + 12, size + 12, 12);
    ctx.fill();
    ctx.strokeStyle = 'rgba(255,255,255,0.16)';
    ctx.lineWidth = 1;
    ctx.stroke();

    // landmass
    ctx.save();
    roundRect(ctx, x, y, size, size, 8);
    ctx.clip();
    const winterMini = game.map.season === 'winter' || game.map.season === 'winter_night';
    const nightMini = game.map.season === 'winter_night';
    ctx.fillStyle = winterMini ? (nightMini ? '#8ea6c6' : '#dfe9f6') : '#4f8f5f';
    ctx.fillRect(x, y, size, size);
    for (const z of game.map.zones) {
      ctx.fillStyle = winterMini ? 'rgba(255,255,255,0.30)' : 'rgba(150,210,140,0.28)';
      ctx.beginPath();
      ctx.arc(x + z.x * scale, y + z.y * scale, z.r * scale, 0, TAU);
      ctx.fill();
    }
    for (const l of game.map.lakes) {
      ctx.fillStyle = winterMini ? (nightMini ? '#a8c4e0' : '#cfe6f5') : '#3a90bd';
      ctx.beginPath();
      ctx.arc(x + l.x * scale, y + l.y * scale, l.r * scale, 0, TAU);
      ctx.fill();
    }
    ctx.restore();

    for (const b of game.map.buildings) {
      ctx.fillStyle = 'rgba(235,225,205,0.7)';
      ctx.fillRect(x + b.x * scale, y + b.y * scale, Math.max(2, b.w * scale), Math.max(2, b.h * scale));
    }
    // storm: зона вне круга затенена, сами круги обведены и ОБРЕЗАНЫ по
    // миникарте — раньше большие радиусы выходили за неё и рисовали дугу
    // через весь экран (белая «орбита» вокруг карты)
    const s = this.renderStorm || game.storm;
    ctx.save();
    roundRect(ctx, x, y, size, size, 8);
    ctx.clip();
    ctx.fillStyle = 'rgba(140,90,230,0.32)';
    ctx.beginPath();
    ctx.rect(x, y, size, size);
    ctx.moveTo(x + s.x * scale + s.r * scale, y + s.y * scale);
    ctx.arc(x + s.x * scale, y + s.y * scale, s.r * scale, 0, TAU, true);
    ctx.fill('evenodd');
    ctx.strokeStyle = 'rgba(210,180,255,0.9)';
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    ctx.arc(x + s.x * scale, y + s.y * scale, s.r * scale, 0, TAU);
    ctx.stroke();
    ctx.setLineDash([3, 3]);
    ctx.strokeStyle = 'rgba(255,255,255,0.7)';
    ctx.beginPath();
    ctx.arc(x + s.tx * scale, y + s.ty * scale, s.tr * scale, 0, TAU);
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.restore();

    // chests
    ctx.fillStyle = '#ffd166';
    for (const c of game.chests) {
      if (c.opened) continue;
      ctx.fillRect(x + c.x * scale - 1.5, y + c.y * scale - 1.5, 3, 3);
    }

    // player arrow
    const p = game.player;
    const px = interpolateRenderValue(p, 'x', this.renderAlpha);
    const py = interpolateRenderValue(p, 'y', this.renderAlpha);
    const angle = interpolateRenderAngle(p, this.renderAlpha);
    if (p.alive) {
      ctx.save();
      ctx.translate(x + px * scale, y + py * scale);
      ctx.rotate(angle);
      ctx.fillStyle = '#ffffff';
      ctx.beginPath();
      ctx.moveTo(7, 0);
      ctx.lineTo(-4, 4.5);
      ctx.lineTo(-4, -4.5);
      ctx.closePath();
      ctx.fill();
      ctx.strokeStyle = '#1b2633';
      ctx.lineWidth = 1;
      ctx.stroke();
      ctx.restore();
    }
    ctx.restore();

    // zone name
    let nearest = null, nd = Infinity;
    for (const z of game.map.zones) {
      const d = Math.hypot(z.x - px, z.y - py);
      if (d < nd) { nd = d; nearest = z; }
    }
    if (nearest) {
      ctx.fillStyle = 'rgba(255,255,255,0.9)';
      let nameFont = touch ? 9 : 11;
      let label = nearest.name;
      const labelMax = size + (touch ? 40 : 70);
      ctx.font = `800 ${nameFont}px system-ui, sans-serif`;
      // длинное название зоны вылезало за миникарту — уменьшаем и обрезаем
      while (nameFont > 7 && ctx.measureText(label).width > labelMax) {
        nameFont -= 0.5;
        ctx.font = `800 ${nameFont}px system-ui, sans-serif`;
      }
      while (label.length > 4 && ctx.measureText(`${label}…`).width > labelMax) {
        label = label.slice(0, -1);
      }
      if (label !== nearest.name) label = `${label.replace(/\s+$/, '')}…`;
      ctx.textAlign = 'center';
      ctx.fillText(label, x + size / 2, y + size + (touch ? 12 : 16));
    }
    // compass letter
    ctx.fillStyle = 'rgba(255,255,255,0.65)';
    ctx.font = '900 10px system-ui';
    ctx.textAlign = 'center';
    ctx.fillText('С', x + size / 2, y + 10);
    ctx.restore();
  }

  _drawHotbar(ctx, game) {
    const p = game.player;
    if (!p) return;
    if (game.touchMode) return this._drawTouchBar(ctx, game, p);
    const slot = 64;
    const gap = 10;
    const total = 4 * slot + 3 * gap;
    const x0 = this.vw / 2 - total / 2;
    const y0 = this.vh - slot - 22 - 40;
    ctx.save();
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';

    const slots = [
      { key: '1', type: 'pickaxe' },
      { key: '2', type: 'weapon', weapon: p.weapons?.[0] ?? (p.slot === 0 ? p.weapon : null), idx: 0 },
      { key: '3', type: 'weapon', weapon: p.weapons?.[1] ?? (p.slot === 1 ? p.weapon : null), idx: 1 },
      { key: 'B', type: 'build' },
    ];

    for (let i = 0; i < slots.length; i++) {
      const s = slots[i];
      const x = x0 + i * (slot + gap);
      const active = s.type === 'build' ? p.buildMode
        : (s.type === 'weapon' ? (!p.buildMode && p.picking === 'weapon' && (p.slot ?? 0) === s.idx)
          : (!p.buildMode && p.picking === s.type));
      // Та же индиго-палитра, что и у пиксельной панели на ПК.
      pixelPanel(ctx, x, y0, slot, slot,
        active ? 'rgba(32,50,104,0.96)' : 'rgba(24,38,80,0.96)',
        active ? '#ffd166' : 'rgba(43,66,120,0.98)', active ? 3 : 2);
      if (active) {
        ctx.fillStyle = 'rgba(255,209,102,0.10)';
        ctx.fillRect(x + 3, y0 + 3, slot - 6, 9);
      }

      if (s.type === 'pickaxe') {
        ctx.strokeStyle = '#c9d2dc';
        ctx.lineWidth = 5;
        ctx.lineCap = 'round';
        ctx.beginPath();
        ctx.moveTo(x + 20, y0 + 46);
        ctx.lineTo(x + 42, y0 + 20);
        ctx.stroke();
        ctx.strokeStyle = '#8a5a33';
        ctx.lineWidth = 5;
        ctx.beginPath();
        ctx.moveTo(x + 18, y0 + 48);
        ctx.lineTo(x + 32, y0 + 33);
        ctx.stroke();
        ctx.strokeStyle = '#e2e8ee';
        ctx.beginPath();
        ctx.moveTo(x + 34, y0 + 16);
        ctx.lineTo(x + 50, y0 + 24);
        ctx.stroke();
      } else if (s.type === 'weapon') {
        const w = s.weapon;
        if (w) {
          const st = w.stats;
          ctx.save();
          ctx.translate(x + slot / 2 - 4, y0 + slot / 2 + 2);
          ctx.fillStyle = '#2b3240';
          roundRect(ctx, -16, -4, 34, 8, 3);
          ctx.fill();
          ctx.fillStyle = w.color;
          roundRect(ctx, -6, -2.5, 18, 5, 2);
          ctx.fill();
          ctx.restore();
          // ammo
          ctx.fillStyle = '#e6edf5';
          ctx.font = '900 12px system-ui, sans-serif';
          ctx.fillText(`${w.ammo}/${p.ammo ?? 0}`, x + slot / 2, y0 + slot - 12);
        } else {
          ctx.fillStyle = 'rgba(255,255,255,0.35)';
          ctx.font = '800 11px system-ui, sans-serif';
          ctx.fillText('пусто', x + slot / 2, y0 + slot / 2);
        }
      } else {
        // build icon
        ctx.fillStyle = 'rgba(224,164,88,0.9)';
        const piece = p.buildPiece;
        if (piece === 'wall') {
          roundRect(ctx, x + 18, y0 + 16, 28, 32, 3);
          ctx.fill();
          ctx.strokeStyle = 'rgba(90,60,30,0.8)';
          ctx.lineWidth = 1.5;
          ctx.beginPath();
          ctx.moveTo(x + 18, y0 + 27);
          ctx.lineTo(x + 46, y0 + 27);
          ctx.moveTo(x + 18, y0 + 38);
          ctx.lineTo(x + 46, y0 + 38);
          ctx.stroke();
        } else if (piece === 'floor') {
          roundRect(ctx, x + 14, y0 + 22, 36, 24, 3);
          ctx.fill();
        } else {
          ctx.beginPath();
          ctx.moveTo(x + 16, y0 + 46);
          ctx.lineTo(x + 48, y0 + 46);
          ctx.lineTo(x + 48, y0 + 28);
          ctx.closePath();
          ctx.fill();
        }
        ctx.fillStyle = 'rgba(255,255,255,0.85)';
        ctx.font = '800 9px system-ui, sans-serif';
        ctx.fillText(BUILD_PIECES[p.buildPiece].label.toUpperCase(), x + slot / 2, y0 + 56);
      }

      // квадратный пиксельный бейдж клавиши
      pixelPanel(ctx, x + slot - 20, y0 + 4, 16, 15,
        'rgba(7,12,24,0.96)', 'rgba(43,66,120,0.95)', 1);
      ctx.fillStyle = '#dfe7f0';
      ctx.font = '900 10px system-ui, sans-serif';
      ctx.fillText(s.key, x + slot - 12, y0 + 12);
    }

    // полоса материалов под слотами — как в настольной версии:
    // одна подложка на весь ряд, три равных сегмента
    const barH = 34;
    const barY = y0 + slot + 6;
    ctx.fillStyle = 'rgba(12,18,28,0.62)';
    roundRect(ctx, x0, barY, total, barH, 10);
    ctx.fill();
    ctx.strokeStyle = 'rgba(255,255,255,0.10)';
    ctx.lineWidth = 1;
    ctx.stroke();
    const segW = total / 3;
    ctx.textAlign = 'center';
    const pills = [
      [p.mats, 'МАТЕРИАЛЫ', '#ffd166'],
      [p.items ? (p.items.medkit || 0) : 0, 'АПТЕЧКИ · G', '#7ef0a4'],
      [p.items ? (p.items.shield || 0) : 0, 'ЩИТЫ · H', '#8ec6ff'],
    ];
    for (let i = 0; i < 3; i++) {
      const sx = x0 + segW * i + segW / 2;
      if (i > 0) {
        ctx.strokeStyle = 'rgba(255,255,255,0.10)';
        ctx.beginPath();
        ctx.moveTo(x0 + segW * i, barY + 6);
        ctx.lineTo(x0 + segW * i, barY + barH - 6);
        ctx.stroke();
      }
      ctx.fillStyle = pills[i][2];
      ctx.font = '900 15px system-ui, sans-serif';
      ctx.fillText(String(pills[i][0]), sx, barY + 13);
      ctx.fillStyle = 'rgba(255,255,255,0.55)';
      ctx.font = '800 8px system-ui, sans-serif';
      ctx.fillText(pills[i][1], sx, barY + 26);
    }

    // weapon name under hotbar
    ctx.textAlign = 'center';
    if (p.weapon && !p.buildMode && p.picking === 'weapon') {
      ctx.fillStyle = p.weapon.color;
      ctx.font = '800 12px system-ui, sans-serif';
      ctx.fillText(`${p.weapon.name} · ${p.weapon.rarityLabel}`, this.vw / 2, y0 - 12);
    }
    if (p.useT > 0 && p.useKind) {
      const spec = ITEMS[p.useKind] || {};
      const duration = spec.useDuration || 1.5;
      const k = 1 - p.useT / duration;
      ctx.fillStyle = 'rgba(255,255,255,0.9)';
      ctx.font = '800 11px system-ui, sans-serif';
      ctx.fillText(`ИСПОЛЬЗУЕТСЯ: ${(spec.name || p.useKind).toUpperCase()}`, this.vw / 2, y0 - 34);
      ctx.fillStyle = 'rgba(255,255,255,0.2)';
      roundRect(ctx, this.vw / 2 - 60, y0 - 26, 120, 4, 2);
      ctx.fill();
      ctx.fillStyle = spec.color || '#7ef0a4';
      roundRect(ctx, this.vw / 2 - 60, y0 - 26, 120 * clamp(k, 0, 1), 4, 2);
      ctx.fill();
    } else if (p.reloading) {
      ctx.fillStyle = 'rgba(255,255,255,0.85)';
      ctx.font = '800 11px system-ui, sans-serif';
      const k = 1 - p.reloadT / Math.max(0.001, p.weapon.reloadTime);
      ctx.fillText('ПЕРЕЗАРЯДКА', this.vw / 2, y0 - 34);
      ctx.fillStyle = 'rgba(255,255,255,0.2)';
      roundRect(ctx, this.vw / 2 - 60, y0 - 26, 120, 4, 2);
      ctx.fill();
      ctx.fillStyle = '#9ad0ff';
      roundRect(ctx, this.vw / 2 - 60, y0 - 26, 120 * clamp(k, 0, 1), 4, 2);
      ctx.fill();
    }
    ctx.restore();
  }

  _drawTouchBar(ctx, game, p) {
    ctx.save();
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    const label = p.weapon ? `${p.weapon.ammo} / ${p.ammo ?? 0}` : '—';
    ctx.fillStyle = 'rgba(12,18,28,0.62)';
    roundRect(ctx, this.vw / 2 - 96, this.vh - 54, 192, 38, 12);
    ctx.fill();
    ctx.strokeStyle = 'rgba(255,255,255,0.14)';
    ctx.lineWidth = 1;
    ctx.stroke();
    ctx.fillStyle = '#ffd166';
    ctx.font = '900 15px system-ui, sans-serif';
    ctx.fillText(`▤ ${p.mats}`, this.vw / 2 - 48, this.vh - 35);
    ctx.fillStyle = p.reloading ? '#9ad0ff' : '#eef4fb';
    ctx.fillText(p.reloading ? 'ПЕРЕЗАРЯДКА' : label, this.vw / 2 + 48, this.vh - 35);
    ctx.restore();
  }

  _drawFeed(ctx, game) {
    ctx.save();
    ctx.textAlign = 'left';
    ctx.textBaseline = 'middle';
    // лента всегда начинается под верхней плашкой / миникартой
    const hud = this._hudTop();
    let y = hud.feedTop;
    // в портрете лента живёт справа от миникарты, иначе — от левого края
    const left = hud.feedLeft ?? 18;
    const maxW = hud.feedMaxW ?? 420;
    const limit = hud.feedLimit ?? Infinity;
    for (const f of game.feed) {
      const age = game.time - f.t;
      if (age > 7) continue;
      if (y + 12 > limit) break;
      const a = clamp(1 - (age - 5) / 2, 0, 1);
      ctx.globalAlpha = a;
      ctx.font = '700 12px system-ui, sans-serif';
      // обрезаем по словам, если строка шире доступного места
      let text = f.text;
      if (ctx.measureText(text).width > maxW - 22) {
        while (text.length > 6 && ctx.measureText(`${text}…`).width > maxW - 22) text = text.slice(0, -1);
        text = `${text}…`;
      }
      const w = ctx.measureText(text).width + 22;
      ctx.fillStyle = 'rgba(10,16,26,0.6)';
      roundRect(ctx, left, y - 11, w, 22, 6);
      ctx.fill();
      ctx.fillStyle = f.color;
      ctx.fillText(text, left + 11, y);
      y += 27;
    }
    ctx.restore();
  }

  _worldToScreen(game, x, y) {
    const scale = game.scale || 1;
    return {
      x: (x - this.renderCamera.x) * scale + this.vw / 2,
      y: (y - this.renderCamera.y) * scale + this.vh / 2,
    };
  }

  _drawCrosshair(ctx, game) {
    const p = game.player;
    if (!p || !p.alive) return;
    if (this.crosshairEnabled === false) return;
    let mx = game.input?.mouse.x ?? this.vw / 2;
    let my = game.input?.mouse.y ?? this.vh / 2;
    if (game.touchAimAngle != null) {
      const x = interpolateRenderValue(p, 'x', this.renderAlpha);
      const y = interpolateRenderValue(p, 'y', this.renderAlpha);
      const s = this._worldToScreen(
        game,
        x + Math.cos(game.touchAimAngle) * 230,
        y + Math.sin(game.touchAimAngle) * 230,
      );
      mx = s.x;
      my = s.y;
    }
    const w = p.weapon;
    const spreadPx = (w ? w.spread : 0.03) * 280 + (p.moving ? 7 : 0);
    ctx.save();
    ctx.translate(mx, my);
    ctx.strokeStyle = p.buildMode ? 'rgba(255,200,110,0.9)' : 'rgba(255,255,255,0.92)';
    ctx.lineWidth = 2;
    ctx.lineCap = 'round';
    const gap = 4 + spreadPx;
    const len = 7;
    ctx.beginPath();
    ctx.moveTo(0, -gap); ctx.lineTo(0, -gap - len);
    ctx.moveTo(0, gap); ctx.lineTo(0, gap + len);
    ctx.moveTo(-gap, 0); ctx.lineTo(-gap - len, 0);
    ctx.moveTo(gap, 0); ctx.lineTo(gap + len, 0);
    ctx.stroke();
    ctx.fillStyle = 'rgba(255,255,255,0.9)';
    ctx.beginPath();
    ctx.arc(0, 0, 1.6, 0, TAU);
    ctx.fill();

    if (game.hitMarker > 0) {
      ctx.globalAlpha = clamp(game.hitMarker / 0.18, 0, 1);
      ctx.strokeStyle = '#ffe066';
      ctx.lineWidth = 2.5;
      const r1 = 7, r2 = 13;
      ctx.beginPath();
      for (const [sx, sy] of [[1, 1], [1, -1], [-1, 1], [-1, -1]]) {
        ctx.moveTo(sx * r1, sy * r1);
        ctx.lineTo(sx * r2, sy * r2);
      }
      ctx.stroke();
    }
    ctx.restore();
  }

  _drawDamageVignette(ctx, game) {
    const p = game.player;
    if (!p) return;
    let alpha = 0;
    if (p.hp < 40) alpha = (1 - p.hp / 40) * 0.35;
    if (game.hitFlash > 0) alpha = Math.max(alpha, game.hitFlash * 0.35);
    if (p.inStorm) alpha = Math.max(alpha, 0.18);
    if (alpha <= 0.001) return;
    const g = ctx.createRadialGradient(
      this.vw / 2, this.vh / 2, Math.min(this.vw, this.vh) * 0.3,
      this.vw / 2, this.vh / 2, Math.max(this.vw, this.vh) * 0.72,
    );
    const col = p.inStorm ? '120,70,220' : '200,30,40';
    g.addColorStop(0, `rgba(${col},0)`);
    g.addColorStop(1, `rgba(${col},${alpha})`);
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, this.vw, this.vh);
  }

  _drawPickupHint(ctx, game) {
    const p = game.player;
    if (!p || !p.alive) return;
    let hint = null;
    for (const c of game.chests) {
      if (c.opened) continue;
      if (Math.hypot(c.x - p.x, c.y - p.y) < 64) { hint = { text: 'F — открыть сундук', color: '#ffd166' }; break; }
    }
    if (!hint) {
      const item = game._nearestLoot(p, 62);
      if (item) {
        hint = {
          text: `F — подобрать ${item.type === 'weapon' ? item.weapon.name : item.name}`,
          color: item.type === 'weapon' ? item.weapon.color : item.color,
        };
      }
    }
    if (!hint) return;
    // На телефоне действие делает кнопка «ЛУТ» — текстовую подсказку с «F» не дублируем,
    // иначе она наезжает на верхнюю плашку и полосу шторма.
    if (game.touchMode) return;
    // Больше никакой широкой полупрозрачной плашки по центру кадра: подсказка
    // живёт компактной строкой внизу слева, над полосами здоровья — как
    // клавиша-подсказка HUD. Текст выровнен по левому краю, без подложки.
    const key = hint.text.slice(0, 1);
    const label = hint.text.replace(/^F\s*—\s*/, '');
    const x = 20;
    const y = this.vh - 98;
    ctx.save();
    ctx.textAlign = 'left';
    ctx.textBaseline = 'middle';
    // пиксельная клавиша «F» — как kbd в меню и в панели управления
    ctx.fillStyle = 'rgba(10,16,26,0.72)';
    roundRect(ctx, x, y - 10, 22, 20, 4);
    ctx.fill();
    ctx.strokeStyle = hint.color;
    ctx.lineWidth = 1.4;
    ctx.stroke();
    ctx.fillStyle = hint.color;
    ctx.font = '900 12px system-ui, sans-serif';
    ctx.textAlign = 'center';
    ctx.fillText(key, x + 11, y + 1);
    ctx.textAlign = 'left';
    ctx.font = '800 13px system-ui, sans-serif';
    // тень вместо подложки: читается на траве и не превращается в прямоугольник
    ctx.shadowColor = 'rgba(6,10,18,0.9)';
    ctx.shadowBlur = 5;
    ctx.fillStyle = hint.color;
    ctx.fillText(label, x + 30, y + 1);
    ctx.restore();
  }

  _drawBuildHint(ctx, game) {
    const p = game.player;
    if (!p || !p.alive || !p.buildMode || game.touchMode) return;
    ctx.save();
    ctx.textAlign = 'center';
    ctx.font = '700 12px system-ui, sans-serif';
    ctx.fillStyle = 'rgba(255,255,255,0.75)';
    const hint = game.touchMode
      ? 'СТЕНА / ПОЛ / РАМПА внизу · огонь правым стиком'
      : 'Q стена · E пол · C рампа · ЛКМ поставить · ПКМ сломать (на рампе — поворот)';
    ctx.fillText(hint, this.vw / 2, this.vh - (game.touchMode ? 300 : 148));
    ctx.restore();
  }

  _pill(x, y, w, h, fill) {
    const ctx = this.ctx;
    ctx.fillStyle = fill;
    roundRect(ctx, x, y, w, h, h / 2);
    ctx.fill();
    ctx.strokeStyle = 'rgba(255,255,255,0.14)';
    ctx.lineWidth = 1;
    ctx.stroke();
  }
}

export { roundRect };
