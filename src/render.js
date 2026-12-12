// All world + HUD rendering. Pure canvas 2D, no assets.

import { clamp, TAU, rgba, shade, randRange, lerp, formatTime, roundRect } from './utils.js';
import { MAP_W, MAP_H } from './mapgen.js';
import { BUILD_PIECES } from './build.js';
import { STORM_PHASES } from './game.js';

const GROUND_SCALE = 0.5;

export class Renderer {
  constructor(canvas) {
    this.canvas = canvas;
    this.ctx = canvas.getContext('2d');
    this.qualityScale = 1;      // множитель из настроек (низкое/среднее/высокое)
    this.dpr = Math.min(2, window.devicePixelRatio || 1);
    this.ground = null;
    this.groundSeed = null;
    this.vw = 0;
    this.vh = 0;
    this.time = 0;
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
    if (this.ground && this.groundSeed === map.seed) return;
    const c = document.createElement('canvas');
    c.width = Math.floor(MAP_W * GROUND_SCALE);
    c.height = Math.floor(MAP_H * GROUND_SCALE);
    const g = c.getContext('2d');
    const s = GROUND_SCALE;

    // base gradient grass
    const bg = g.createLinearGradient(0, 0, c.width, c.height);
    bg.addColorStop(0, '#7cc06a');
    bg.addColorStop(0.5, '#74b862');
    bg.addColorStop(1, '#6aac59');
    g.fillStyle = bg;
    g.fillRect(0, 0, c.width, c.height);

    // zone tints
    for (const z of map.zones) {
      const grd = g.createRadialGradient(z.x * s, z.y * s, 0, z.x * s, z.y * s, z.r * s * 1.1);
      const hues = ['#8ecf78', '#a8cf6c', '#79c98c', '#9bd07a', '#87c76f', '#a3d17a'];
      grd.addColorStop(0, hues[z.name.length % hues.length]);
      grd.addColorStop(1, 'rgba(255,255,255,0)');
      g.fillStyle = grd;
      g.beginPath();
      g.arc(z.x * s, z.y * s, z.r * s * 1.1, 0, TAU);
      g.fill();
    }

    let seed = map.seed || 1;
    const rnd = () => {
      seed = (seed * 1664525 + 1013904223) >>> 0;
      return seed / 4294967296;
    };
    // мелкая текстура травы по всей карте: без неё крупные планы выглядят «пластиком»
    for (let i = 0; i < 42000; i++) {
      const x = rnd() * c.width;
      const y = rnd() * c.height;
      const dark = rnd() < 0.55;
      g.fillStyle = dark ? 'rgba(48,102,54,0.30)' : 'rgba(158,214,124,0.26)';
      const len = (1.4 + rnd() * 1.8) * s;
      g.fillRect(x, y, Math.max(1, 1.1 * s), len);
    }
    // крупные пятна биома: мягкие переливы зелёного, чтобы поле не было плоским
    for (let i = 0; i < 220; i++) {
      const x = rnd() * c.width;
      const y = rnd() * c.height;
      const r = (80 + rnd() * 220) * s;
      const tone = ['72,138,70', '104,174,96', '66,126,74', '118,180,92', '92,158,78'][(rnd() * 5) | 0];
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
    // пучки высокой травы: тёмное основание и светлый кончик (читаемее точек)
    for (let i = 0; i < 5200; i++) {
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
    // цветы и камешки
    for (let i = 0; i < 900; i++) {
      const x = rnd() * c.width;
      const y = rnd() * c.height;
      const k = rnd();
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

    // lakes
    for (const l of map.lakes) {
      // shore
      g.fillStyle = '#cbbd93';
      g.beginPath();
      g.arc(l.x * s, l.y * s, l.r * s + 5, 0, TAU);
      g.fill();
      const wg = g.createRadialGradient(l.x * s, l.y * s, 0, l.x * s, l.y * s, l.r * s);
      wg.addColorStop(0, '#2f7fae');
      wg.addColorStop(0.7, '#3a90bd');
      wg.addColorStop(1, '#63b3d6');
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
      g.strokeStyle = '#a98d63';
      g.lineWidth = (road.w + 14) * s;
      g.globalAlpha = 0.55;
      g.beginPath();
      road.pts.forEach((p, i) => (i ? g.lineTo(p.x * s, p.y * s) : g.moveTo(p.x * s, p.y * s)));
      g.stroke();
      g.globalAlpha = 1;
      g.strokeStyle = '#d8c9a8';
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
      // interior furniture blobs
      g.fillStyle = 'rgba(150,120,92,0.35)';
      const seedRand = ((b.x * 13 + b.y * 7) % 100) / 100;
      g.fillRect(b.w * s * 0.15, b.h * s * (0.55 + seedRand * 0.1), 30 * s, 18 * s);
      g.fillRect(b.w * s * 0.6, b.h * s * 0.18, 22 * s, 22 * s);
      g.restore();
    }

    this.ground = c;
    this.groundSeed = map.seed;
  }

  draw(game, dt, touch) {
    this.time = game.time;
    const ctx = this.ctx;
    ctx.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
    ctx.clearRect(0, 0, this.vw, this.vh);
    ctx.fillStyle = '#3f7a4d';
    ctx.fillRect(0, 0, this.vw, this.vh);

    const scale = clamp(Math.min(this.vw / 1500, this.vh / 900), 0.72, 1.4);
    game.scale = scale;
    game.viewW = this.vw;
    game.viewH = this.vh;

    const shakeX = (Math.random() - 0.5) * game.camera.shake;
    const shakeY = (Math.random() - 0.5) * game.camera.shake;
    const camX = game.camera.x + shakeX;
    const camY = game.camera.y + shakeY;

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

    // мелкая трава и камешки в полном разрешении — только в видимой части карты
    const detailOff = this.quality?.detail === 0.6 ? 0.55 : 1;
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

    // ground details: zone labels
    this._drawZoneLabels(ctx, game, view);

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
    this._drawProps(ctx, game, view, game.player.y);

    // bullets + particles
    game.bullets.draw(ctx, game.camera, { hitMarkers: this.hitMarkers });
    game.particles.draw(ctx);
    if (this.damageNumbers !== false) game.particles.drawTexts(ctx);

    // storm
    this._drawStorm(ctx, game, view);

    ctx.restore();

    // пост-обработка кадра — та же, что на компьютере: блум, тёплый свет, виньетка
    this._postProcess(ctx, game);

    if (touch?.enabled && (game.state === 'playing' || game.state === 'paused')) {
      touch.draw(ctx, game, this.vw, this.vh);
    }

    // HUD
    if (game.state === 'playing' || game.state === 'dead' || game.state === 'won') {
      this._drawStormBar(ctx, game);
      this._drawMinimap(ctx, game);
      this._drawTopBar(ctx, game);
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
    const st = game.storm;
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

  _drawZoneLabels(ctx, game, view) {
    ctx.save();
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    for (const z of game.map.zones) {
      if (z.x < view.x - 300 || z.x > view.x + view.w + 300) continue;
      if (z.y < view.y - 300 || z.y > view.y + view.h + 300) continue;
      ctx.font = '900 34px system-ui, sans-serif';
      ctx.fillStyle = 'rgba(38,74,50,0.30)';
      ctx.fillText(z.name.toUpperCase(), z.x, z.y - 10);
      ctx.font = '800 15px system-ui, sans-serif';
      ctx.fillStyle = 'rgba(38,74,50,0.22)';
      ctx.fillText('— ' + z.name.toUpperCase() + ' —', z.x, z.y + 20);
    }
    ctx.restore();
  }

  _drawLoot(ctx, game, view) {
    const t = this.time;
    for (const l of game.loot) {
      if (l.x < view.x || l.x > view.x + view.w || l.y < view.y || l.y > view.y + view.h) continue;
      const bob = Math.sin(t * 3 + l.bob) * 2.5;
      ctx.save();
      ctx.translate(l.x, l.y + bob);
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
        // weapon silhouette
        ctx.fillStyle = col;
        ctx.strokeStyle = 'rgba(20,20,30,0.55)';
        ctx.lineWidth = 1.4;
        const st = l.weapon.stats;
        const len = st.len * 0.7;
        roundRect(ctx, -len / 2, -3.2, len, 6.4, 2);
        ctx.fill();
        ctx.stroke();
        ctx.beginPath();
        ctx.arc(-len / 2 + 2, 0, 3, 0, TAU);
        ctx.fill();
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
      if (!c.opened) {
        const pulse = 0.6 + Math.sin(t * 3) * 0.2;
        const grd = ctx.createRadialGradient(0, 0, 0, 0, 0, 40);
        grd.addColorStop(0, `rgba(255,214,89,${0.35 * pulse})`);
        grd.addColorStop(1, 'rgba(255,214,89,0)');
        ctx.fillStyle = grd;
        ctx.beginPath();
        ctx.arc(0, 0, 40, 0, TAU);
        ctx.fill();
        ctx.fillStyle = 'rgba(0,0,0,0.25)';
        ctx.beginPath();
        ctx.ellipse(0, 14, 17, 6, 0, 0, TAU);
        ctx.fill();
        // chest body
        ctx.fillStyle = '#8b5a2b';
        roundRect(ctx, -17, -12, 34, 24, 4);
        ctx.fill();
        ctx.strokeStyle = '#5a3617';
        ctx.lineWidth = 2;
        ctx.stroke();
        ctx.fillStyle = '#f2c14e';
        ctx.fillRect(-17, -4, 34, 4);
        ctx.fillRect(-4, -12, 8, 24);
        ctx.fillStyle = '#ffe9a8';
        roundRect(ctx, -2.5, 2, 5, 6, 1.5);
        ctx.fill();
        ctx.fillStyle = 'rgba(255,255,255,0.85)';
        ctx.font = '900 10px system-ui';
        ctx.textAlign = 'center';
        ctx.fillText('F', 0, -22);
      } else {
        ctx.fillStyle = '#6b4722';
        roundRect(ctx, -17, -4, 34, 16, 4);
        ctx.fill();
        ctx.fillStyle = '#ffd166';
        ctx.font = '900 11px system-ui';
        ctx.textAlign = 'center';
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

  _drawProps(ctx, game, view, minY = null) {
    const t = this.time;
    for (const p of game.props) {
      if (p.hp <= 0) continue;
      if (minY != null && p.y <= minY) continue;
      if (p.x + p.r < view.x || p.x - p.r > view.x + view.w) continue;
      if (p.y + p.r < view.y || p.y - p.r > view.y + view.h) continue;
      ctx.save();
      ctx.translate(p.x, p.y);
      if (p.kind === 'tree') {
        const sway = Math.sin(t * 1.4 + (p.sway || 0)) * 0.05;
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
      } else if (p.kind === 'crate') {
        ctx.fillStyle = 'rgba(0,0,0,0.24)';
        ctx.fillRect(-p.r + 4, -p.r + 6, p.r * 2, p.r * 2);
        ctx.fillStyle = p.c;
        ctx.fillRect(-p.r, -p.r, p.r * 2, p.r * 2);
        ctx.strokeStyle = '#6d4b24';
        ctx.lineWidth = 2.5;
        ctx.strokeRect(-p.r, -p.r, p.r * 2, p.r * 2);
        ctx.beginPath();
        ctx.moveTo(-p.r, -p.r);
        ctx.lineTo(p.r, p.r);
        ctx.moveTo(p.r, -p.r);
        ctx.lineTo(-p.r, p.r);
        ctx.stroke();
        ctx.fillStyle = 'rgba(255,255,255,0.12)';
        ctx.fillRect(-p.r + 2, -p.r + 2, p.r * 2 - 4, 3);
      } else if (p.kind === 'barrel') {
        ctx.fillStyle = 'rgba(0,0,0,0.24)';
        ctx.beginPath();
        ctx.ellipse(4, 5, p.r * 1.05, p.r * 0.65, 0, 0, TAU);
        ctx.fill();
        const g = ctx.createRadialGradient(-3, -3, 1, 0, 0, p.r);
        g.addColorStop(0, shade(p.c, 0.3));
        g.addColorStop(1, shade(p.c, -0.25));
        ctx.fillStyle = g;
        ctx.beginPath();
        ctx.arc(0, 0, p.r, 0, TAU);
        ctx.fill();
        ctx.strokeStyle = 'rgba(30,36,44,0.7)';
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.arc(0, 0, p.r * 0.55, 0, TAU);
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
    ctx.globalAlpha = 0.5;
    if (ghost.piece === 'wall') {
      ctx.fillStyle = col;
      roundRect(ctx, r.x + 3, r.y + 3, r.w - 6, r.h - 6, 4);
      ctx.fill();
    } else if (ghost.piece === 'floor') {
      ctx.strokeStyle = col;
      ctx.lineWidth = 3;
      roundRect(ctx, r.x + 3, r.y + 3, r.w - 6, r.h - 6, 4);
      ctx.stroke();
      ctx.globalAlpha = 0.18;
      ctx.fillStyle = col;
      ctx.fill();
    } else {
      ctx.translate(r.x + r.w / 2, r.y + r.h / 2);
      ctx.rotate(((ghost.rot || 0) * Math.PI) / 2);
      ctx.fillStyle = col;
      roundRect(ctx, -r.w / 2 + 3, -r.h / 2 + 3, r.w - 6, r.h - 6, 4);
      ctx.fill();
    }
    ctx.globalAlpha = 0.9;
    ctx.strokeStyle = col;
    ctx.lineWidth = 1.5;
    ctx.setLineDash([5, 5]);
    ctx.strokeRect(r.x, r.y, r.w, r.h);
    ctx.setLineDash([]);
    ctx.restore();
  }

  _drawPlayers(ctx, game, view) {
    const list = game.players
      .filter((p) => p.alive && p.x + 40 > view.x && p.x - 40 < view.x + view.w && p.y + 40 > view.y && p.y - 40 < view.y + view.h)
      .sort((a, b) => a.y - b.y);

    for (const p of list) {
      const isYou = p === game.player;
      const bob = Math.sin(p.stepPhase * 2) * (p.moving ? 2.2 : 0);
      ctx.save();
      ctx.translate(p.x, p.y + bob);

      // мягкая тень: радиальный градиент вместо жёсткого эллипса
      ctx.save();
      ctx.translate(3, 13);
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

      ctx.save();
      ctx.rotate(p.angle);

      // weapon under arms
      const w = p.weapon;
      if (w) {
        const st = w.stats;
        const kick = Math.max(0, 1 - (p.fireCd / Math.max(0.001, w.fireDelay)) * 0.4);
        ctx.save();
        ctx.translate(st.sx - (p.reloading ? 4 : 0), st.sy - 1);
        ctx.fillStyle = '#2b3240';
        roundRect(ctx, -6, -3.2, st.len + 6, 6.4, 2);
        ctx.fill();
        ctx.fillStyle = w.color;
        roundRect(ctx, st.len * 0.2, -2.4, st.len * 0.55, 4.2, 1.5);
        ctx.fill();
        ctx.fillStyle = '#20262f';
        roundRect(ctx, -4, 0, 6, 7, 2);
        ctx.fill();
        ctx.restore();
      }

      // arms
      ctx.strokeStyle = shade(p.skin[0], -0.35);
      ctx.lineWidth = 6;
      ctx.lineCap = 'round';
      ctx.beginPath();
      ctx.moveTo(-2, -8);
      ctx.lineTo(w ? w.stats.sx - 4 : 16, -4);
      ctx.moveTo(-2, 8);
      ctx.lineTo(w ? w.stats.sx - 6 : 14, 4);
      ctx.stroke();

      // pickaxe in hands
      if (!p.buildMode && p.picking === 'pickaxe' && !p.isBot) {
        const swing = p.swingT > 0 ? Math.sin((1 - p.swingT) * Math.PI) * 0.7 : 0;
        ctx.save();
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

      ctx.restore();

      // тело: костюм с капюшоном, поясом и наплечниками — читается даже мелко
      const grd = ctx.createRadialGradient(-5, -6, 2, 0, 0, p.r + 3);
      grd.addColorStop(0, shade(p.skin[0], 0.38));
      grd.addColorStop(0.62, p.skin[0]);
      grd.addColorStop(1, shade(p.skin[0], -0.32));
      ctx.fillStyle = grd;
      ctx.beginPath();
      ctx.arc(0, 0, p.r, 0, TAU);
      ctx.fill();
      // наплечники: тёмные сегменты по бокам корпуса
      ctx.fillStyle = shade(p.skin[0], -0.42);
      ctx.beginPath();
      ctx.ellipse(0, -p.r * 0.72, p.r * 0.62, p.r * 0.26, 0, 0, TAU);
      ctx.fill();
      ctx.beginPath();
      ctx.ellipse(0, p.r * 0.72, p.r * 0.56, p.r * 0.22, 0, 0, TAU);
      ctx.fill();
      // пояс с пряжкой
      ctx.strokeStyle = shade(p.skin[1] || p.skin[0], -0.25);
      ctx.lineWidth = 3;
      ctx.beginPath();
      ctx.moveTo(-p.r * 0.9, p.r * 0.18);
      ctx.lineTo(p.r * 0.9, p.r * 0.18);
      ctx.stroke();
      ctx.fillStyle = isYou ? '#ffd166' : '#c8d0da';
      ctx.fillRect(-1.8, p.r * 0.05, 3.6, 5.6);
      // капюшон: тёмная дуга у затылка
      ctx.fillStyle = shade(p.skin[1] || p.skin[0], -0.15);
      ctx.beginPath();
      ctx.arc(-p.r * 0.42, 0, p.r * 0.6, Math.PI * 0.62, Math.PI * 1.38);
      ctx.fill();
      ctx.lineWidth = 2.4;
      ctx.strokeStyle = isYou ? '#ffffff' : shade(p.skin[0], -0.45);
      ctx.stroke();
      // объём: контровой свет сверху-слева и глянцевый блик
      ctx.save();
      ctx.lineWidth = 2;
      ctx.strokeStyle = 'rgba(255,255,255,0.42)';
      ctx.beginPath();
      ctx.arc(0, 0, p.r - 1.2, Math.PI * 1.02, Math.PI * 1.62);
      ctx.stroke();
      ctx.fillStyle = 'rgba(255,255,255,0.16)';
      ctx.beginPath();
      ctx.ellipse(-p.r * 0.34, -p.r * 0.42, p.r * 0.42, p.r * 0.26, -0.6, 0, TAU);
      ctx.fill();
      ctx.restore();

      // backpack
      ctx.save();
      ctx.rotate(p.angle);
      ctx.fillStyle = shade(p.skin[1] || p.skin[0], -0.1);
      roundRect(ctx, -p.r - 3, -7, 9, 14, 3);
      ctx.fill();
      // visor
      ctx.fillStyle = '#1c2430';
      ctx.beginPath();
      ctx.arc(p.r * 0.35, 0, p.r * 0.62, -0.85, 0.85);
      ctx.arc(p.r * 0.1, 0, p.r * 0.5, 0.85, -0.85, true);
      ctx.fill();
      ctx.fillStyle = isYou ? 'rgba(140,220,255,0.9)' : 'rgba(255,190,120,0.75)';
      ctx.beginPath();
      ctx.arc(p.r * 0.42, 0, p.r * 0.3, -0.6, 0.6);
      ctx.fill();
      // white flash while hurt
      if (p.hurtT > 0) {
        ctx.fillStyle = `rgba(255,255,255,${Math.max(0, p.hurtT) * 0.9})`;
        ctx.beginPath();
        ctx.arc(0, 0, p.r, 0, TAU);
        ctx.fill();
      }
      ctx.restore();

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
    const s = game.storm;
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
  _drawTopBar(ctx, game) {
    const cx = this.vw / 2;
    ctx.save();
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';

    // alive + kills pill
    const pillW = 210, pillH = 46;
    this._pill(cx - pillW / 2, 14, pillW, pillH, 'rgba(12,16,26,0.74)');
    ctx.strokeStyle = 'rgba(255,255,255,0.10)';
    ctx.beginPath();
    ctx.moveTo(cx, 26);
    ctx.lineTo(cx, 48);
    ctx.stroke();
    ctx.fillStyle = '#ffffff';
    ctx.font = '900 21px system-ui, sans-serif';
    ctx.fillText(`${game.aliveCount}`, cx - 52, 30);
    ctx.fillStyle = '#9aa7b8';
    ctx.font = '800 9px system-ui, sans-serif';
    ctx.fillText('ЖИВЫХ', cx - 52, 46);
    ctx.fillStyle = '#ffd166';
    ctx.font = '900 21px system-ui, sans-serif';
    ctx.fillText(`${game.kills}`, cx + 52, 30);
    ctx.fillStyle = '#9aa7b8';
    ctx.font = '800 9px system-ui, sans-serif';
    ctx.fillText('УБИЙСТВ', cx + 52, 46);
    // small people icon (alive) and crosshair icon (kills)
    ctx.fillStyle = 'rgba(255,255,255,0.45)';
    ctx.beginPath();
    ctx.arc(cx - 92, 29, 4.6, 0, TAU);
    ctx.fill();
    ctx.beginPath();
    ctx.moveTo(cx - 99, 46);
    ctx.quadraticCurveTo(cx - 92, 34, cx - 85, 46);
    ctx.closePath();
    ctx.fill();
    ctx.strokeStyle = 'rgba(255,209,102,0.65)';
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.arc(cx + 12, 36, 6, 0, TAU);
    ctx.stroke();
    ctx.beginPath();
    ctx.moveTo(cx + 12, 28); ctx.lineTo(cx + 12, 31);
    ctx.moveTo(cx + 12, 41); ctx.lineTo(cx + 12, 44);
    ctx.moveTo(cx + 4, 36); ctx.lineTo(cx + 7, 36);
    ctx.moveTo(cx + 17, 36); ctx.lineTo(cx + 20, 36);
    ctx.stroke();

    // storm timer
    const s = game.storm;
    const phase = STORM_PHASES[Math.min(s.phase, STORM_PHASES.length - 1)];
    const timerText = formatTime(Math.ceil(s.timer));
    const label = s.state === 'wait'
      ? `ШТОРМ ЧЕРЕЗ ${timerText}`
      : `СЖИМАЕТСЯ ${timerText}`;
    // подпись на тёмной плашке: фиолетовый текст на траве больше не «плавает»
    ctx.font = '900 12px system-ui, sans-serif';
    const tw = ctx.measureText(label).width;
    ctx.fillStyle = 'rgba(10,12,20,0.66)';
    roundRect(ctx, cx - tw / 2 - 10, 84, tw + 20, 21, 10);
    ctx.fill();
    ctx.fillStyle = s.state === 'wait' ? '#d3c4ff' : '#ffb3f0';
    ctx.textAlign = 'center';
    ctx.fillText(label, cx, 99);
    if (s.dmg > 0) {
      ctx.fillStyle = 'rgba(220,190,255,0.85)';
      ctx.font = '800 11px system-ui, sans-serif';
      ctx.fillText(`Урон шторма: ${s.dmg} в секунду`, cx, 116);
    }
    ctx.restore();
  }

  // -------------------------------------------------- уровень, рывок, цель (как на ПК)
  _drawLevelDash(ctx, game) {
    const p = game.player;
    if (!p) return;
    const cx = this.vw / 2;
    ctx.save();
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';

    // уровень и полоса опыта
    const need = 120 * Math.max(1, p.level || 1);
    const xp = p.xp || 0;
    const bw = 208, bx = cx - bw / 2, by = 120;
    this._pill(bx - 9, by, bw + 18, 24, 'rgba(10,14,24,0.62)');
    ctx.fillStyle = 'rgba(26,34,48,1)';
    roundRect(ctx, bx, by + 15, bw, 6, 3);
    ctx.fill();
    ctx.fillStyle = '#ffd166';
    roundRect(ctx, bx, by + 15, bw * clamp(xp / need, 0, 1), 6, 3);
    ctx.fill();
    ctx.fillStyle = '#ffd166';
    ctx.font = '900 10px system-ui, sans-serif';
    ctx.textAlign = 'left';
    ctx.fillText(`УР ${p.level || 1}`, bx, by + 9);
    ctx.fillStyle = 'rgba(150,168,190,1)';
    ctx.textAlign = 'right';
    ctx.fillText(`${Math.round(xp)} / ${Math.round(need)}`, bx + bw, by + 9);

    // рывок
    const dashW = 74, dx = cx - dashW / 2, dy = 150;
    this._pill(dx - 26, dy - 4, dashW + 52, 26, 'rgba(10,14,24,0.58)');
    const cd = p.dashCd || 0;
    const ready = 1 - clamp(cd / 1.6, 0, 1);
    ctx.fillStyle = 'rgba(26,34,48,1)';
    roundRect(ctx, dx + 2, dy + 2, dashW - 4, 4, 2);
    ctx.fill();
    ctx.fillStyle = ready >= 1 ? '#78d2ff' : '#5a82aa';
    roundRect(ctx, dx + 2, dy + 2, (dashW - 4) * ready, 4, 2);
    ctx.fill();
    ctx.textAlign = 'center';
    ctx.font = '800 9px system-ui, sans-serif';
    ctx.fillStyle = ready >= 1 ? '#96dcff' : '#96a6b6';
    ctx.fillText(ready >= 1 ? 'РЫВОК ГОТОВ' : `РЫВОК ${cd.toFixed(1)}`,
                 cx, dy + 12);

    // подсказка-цель, та же логика, что в настольной версии
    const st = game.stats || {};
    let goal = null;
    if (!p.buildMode && p.mats >= 10 && (st.built || 0) === 0 && game.time > 12) {
      goal = 'B — режим стройки, поставь укрытие';
    } else if (p.ammo <= 10 && p.weapon && p.weapon.ammo <= 3) {
      goal = 'патроны на нуле — ищи жёлтые ящики или сундуки';
    } else if (p.hp < 45 && !p.inStorm) {
      goal = 'мало здоровья: F у аптечки или сундука';
    } else if (p.inStorm && game.storm.state === 'shrink') {
      goal = 'ты в шторме — беги к центру';
    }
    if (goal) {
      ctx.font = '800 11px system-ui, sans-serif';
      const w = ctx.measureText(goal).width + 26;
      this._pill(cx - w / 2, 172, w, 24, 'rgba(12,16,26,0.66)');
      ctx.fillStyle = '#ffd98a';
      ctx.fillText(goal, cx, 184);
    }

    // материал и аптечки у тача — в нижней полосе, для мыши — в хотбаре
    ctx.restore();
  }

  _drawStormBar(ctx, game) {
    const s = game.storm;
    const w = 260, h = 6;
    const cx = this.vw / 2;
    // центр верхней панели: полоса шторма едет по нему, а не набивается на текст
    const x = cx - w / 2, y = 74;
    ctx.save();
    ctx.fillStyle = 'rgba(10,12,20,0.72)';
    roundRect(ctx, x - 2, y - 2, w + 4, h + 4, 5);
    ctx.fill();
    const k = s.state === 'wait'
      ? 1 - s.timer / Math.max(0.001, STORM_PHASES[Math.min(s.phase, STORM_PHASES.length - 1)].wait)
      : 1 - s.timer / Math.max(0.001, s.shrinkDur);
    ctx.fillStyle = s.state === 'wait' ? '#9f7cff' : '#ff7ce0';
    roundRect(ctx, x, y, w * clamp(k, 0, 1), h, 3);
    ctx.fill();
    ctx.restore();
  }

  _drawMinimap(ctx, game) {
    // На тач-экране карта уезжает в левый верх: правый верх занят кнопками
    // паузы и звука, и раньше они ложились ровно на карту.
    const touch = !!game.touchMode;
    const size = Math.min(touch ? 132 : 190, this.vw * (touch ? 0.17 : 0.2));
    const pad = touch ? 12 : 18;
    const x = touch ? pad : this.vw - size - pad;
    const y = touch ? pad : pad;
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
    ctx.fillStyle = '#4f8f5f';
    ctx.fillRect(x, y, size, size);
    for (const z of game.map.zones) {
      ctx.fillStyle = 'rgba(150,210,140,0.28)';
      ctx.beginPath();
      ctx.arc(x + z.x * scale, y + z.y * scale, z.r * scale, 0, TAU);
      ctx.fill();
    }
    for (const l of game.map.lakes) {
      ctx.fillStyle = '#3a90bd';
      ctx.beginPath();
      ctx.arc(x + l.x * scale, y + l.y * scale, l.r * scale, 0, TAU);
      ctx.fill();
    }
    ctx.restore();

    for (const b of game.map.buildings) {
      ctx.fillStyle = 'rgba(235,225,205,0.7)';
      ctx.fillRect(x + b.x * scale, y + b.y * scale, Math.max(2, b.w * scale), Math.max(2, b.h * scale));
    }
    // storm
    const s = game.storm;
    ctx.fillStyle = 'rgba(140,90,230,0.32)';
    ctx.beginPath();
    ctx.rect(x, y, size, size);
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

    // chests
    ctx.fillStyle = '#ffd166';
    for (const c of game.chests) {
      if (c.opened) continue;
      ctx.fillRect(x + c.x * scale - 1.5, y + c.y * scale - 1.5, 3, 3);
    }

    // player arrow
    const p = game.player;
    if (p.alive) {
      ctx.save();
      ctx.translate(x + p.x * scale, y + p.y * scale);
      ctx.rotate(p.angle);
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
      const d = Math.hypot(z.x - p.x, z.y - p.y);
      if (d < nd) { nd = d; nearest = z; }
    }
    if (nearest) {
      ctx.fillStyle = 'rgba(255,255,255,0.9)';
      ctx.font = `800 ${touch ? 9 : 11}px system-ui, sans-serif`;
      ctx.textAlign = 'center';
      ctx.fillText(nearest.name, x + size / 2, y + size + (touch ? 12 : 16));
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
      ctx.fillStyle = active ? 'rgba(255,210,120,0.28)' : 'rgba(12,18,28,0.62)';
      roundRect(ctx, x, y0, slot, slot, 12);
      ctx.fill();
      ctx.lineWidth = active ? 2.5 : 1.4;
      ctx.strokeStyle = active ? '#ffd166' : 'rgba(255,255,255,0.18)';
      ctx.stroke();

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
          ctx.fillText(`${w.ammo}/${w.magSize}`, x + slot / 2, y0 + slot - 12);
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

      // key badge
      ctx.fillStyle = 'rgba(255,255,255,0.14)';
      roundRect(ctx, x + slot - 20, y0 + 4, 16, 15, 4);
      ctx.fill();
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
      [p.items ? (p.items.medkit || 0) : 0, 'АПТЕЧКИ', '#7ef0a4'],
      [p.items ? (p.items.shield || 0) : 0, 'ЩИТЫ', '#8ec6ff'],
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
    if (p.reloading) {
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
    const w = p.weapon ? p.weapon.magSize : 0;
    const label = p.weapon ? `${p.weapon.ammo} / ${w}` : '—';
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
    // На телефоне карта стоит в левом верхнем углу — ленту сдвигаем под неё.
    let y = game.touchMode ? Math.min(190, this.vw * 0.17) + 30 : 100;
    for (const f of game.feed) {
      const age = game.time - f.t;
      if (age > 7) continue;
      const a = clamp(1 - (age - 5) / 2, 0, 1);
      ctx.globalAlpha = a;
      ctx.font = '700 12px system-ui, sans-serif';
      const w = ctx.measureText(f.text).width + 22;
      ctx.fillStyle = 'rgba(10,16,26,0.6)';
      roundRect(ctx, 18, y - 11, w, 22, 6);
      ctx.fill();
      ctx.fillStyle = f.color;
      ctx.fillText(f.text, 29, y);
      y += 27;
    }
    ctx.restore();
  }

  _drawCrosshair(ctx, game) {
    const p = game.player;
    if (!p || !p.alive) return;
    if (this.crosshairEnabled === false) return;
    let mx = game.input?.mouse.x ?? this.vw / 2;
    let my = game.input?.mouse.y ?? this.vh / 2;
    if (game.touchAimAngle != null) {
      const s = game.worldToScreen(
        p.x + Math.cos(game.touchAimAngle) * 230,
        p.y + Math.sin(game.touchAimAngle) * 230,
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
    ctx.save();
    ctx.textAlign = 'center';
    ctx.font = '800 13px system-ui, sans-serif';
    const w = ctx.measureText(hint.text).width + 28;
    const y = this.vh - (game.touchMode ? 330 : 170);
    ctx.fillStyle = 'rgba(10,16,26,0.72)';
    roundRect(ctx, this.vw / 2 - w / 2, y - 16, w, 32, 8);
    ctx.fill();
    ctx.strokeStyle = hint.color;
    ctx.lineWidth = 1.2;
    ctx.stroke();
    ctx.fillStyle = hint.color;
    ctx.fillText(hint.text, this.vw / 2, y + 1);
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
