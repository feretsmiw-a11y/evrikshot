// Пиксельное ночное небо за меню (2.7.0).
//
// Всё рисуется в canvas 480×270, а на экран растягивается целыми пикселями
// (image-rendering: pixelated). Отсюда и «настоящая» пиксельность: каждая
// звезда — 1–2 квадрата, луна — несколько блоков, облака — ступенчатые
// прямоугольники, трава — столбики в 2–3 px. Ничего не сглаживается, поэтому
// картинка выглядит как 16-битный экран, а не как вектор с фильтром.
//
// Сцена собрана из слоёв и почти не перерисовывается:
//   • небо, звёзды, луна, горы, ели — в offscreen-буфер, перерисовка только
//     при смене размера или палитры (см. drawBackground);
//   • облака, мерцание звёзд, трава и флаг башни — в каждом кадре, но это
//     несколько десятков прямоугольников, а не тысячи.
//
// Запуск: см. src/menu.js — PixelScene.start() на время показа меню.

const W = 480;
const H = 270;
const GROUND = 214;      // линия земли в пикселях сцены

export const PALETTE = {
  skyTop: '#0a1024',
  skyMid: '#111a33',
  skyLow: '#1b2950',
  horizon: '#243a63',
  moon: '#ffefc0',
  moonCore: '#fff9e2',
  moonShade: '#e9d79b',
  star: '#dfe9ff',
  starWarm: '#ffe9b5',
  cloud: '#26375c',
  cloudLit: '#334a75',
  mountain: '#1b2744',
  mountainLit: '#27395e',
  tree: '#101c31',
  treeLit: '#1a2e4a',
  trunk: '#2a2418',
  ground: '#16203a',
  groundLit: '#1f2d4d',
  grass: '#2f5c4a',
  grassLit: '#3f7a5e',
  rock: '#26324e',
  rockLit: '#34425f',
  tower: '#3a2f4e',
  towerLit: '#55456e',
  towerDark: '#241c33',
  flag: '#ff6b9d',
  flagLight: '#ffa8c6',
  window: '#ffd166',
};

const rand = (seed) => {
  let s = seed >>> 0;
  return () => {
    s ^= s << 13; s >>>= 0;
    s ^= s >> 17;
    s ^= s << 5; s >>>= 0;
    return s / 4294967296;
  };
};

export class PixelScene {
  constructor(canvas) {
    this.canvas = canvas;
    this.ctx = canvas.getContext('2d');
    this.canvas.width = W;
    this.canvas.height = H;
    this.stars = this.#makeStars();
    this.clouds = this.#makeClouds();
    this.grass = this.#makeGrass();
    this.motes = this.#makeMotes();
    this.base = null;            // кэш статичных слоёв
    this.moon = null;            // луна отдельным слоем: свечение идёт под неё
    this.running = false;
    this.t = 0;
    this.raf = 0;
    this.last = 0;
  }

  // ------------------------------------------------------------- данные сцены
  #makeStars() {
    const rnd = rand(0x9e3779b9);
    const out = [];
    for (let i = 0; i < 150; i++) {
      const x = Math.floor(rnd() * W);
      const y = Math.floor(rnd() * (GROUND - 96));
      // ближе к горизонту звёзд меньше: небо там светлее
      if (y > 110 && rnd() < 0.55) continue;
      out.push({
        x, y,
        size: rnd() < 0.16 ? 2 : 1,
        warm: rnd() < 0.2,
        phase: rnd() * Math.PI * 2,
        speed: 0.8 + rnd() * 1.8,
      });
    }
    return out;
  }

  #makeClouds() {
    const rnd = rand(0x2545f491);
    const out = [];
    for (let i = 0; i < 7; i++) {
      const blocks = [];
      const n = 3 + Math.floor(rnd() * 4);
      const width = 18 + Math.floor(rnd() * 30);
      // облако — ступенчатая башня прямоугольников: снизу шире, сверху уже
      for (let b = 0; b < n; b++) {
        const w = Math.max(8, Math.round(width * (1 - b * 0.14)));
        blocks.push({
          x: b % 2 ? 5 : 0,
          y: -b * 7,
          w,
          h: b === 0 ? 7 : 6,
        });
      }
      out.push({
        x: rnd() * W,
        y: 26 + Math.floor(rnd() * 84),
        speed: 1.6 + rnd() * 4.2,
        blocks,
        lit: rnd() < 0.4,
      });
    }
    return out;
  }

  #makeGrass() {
    const rnd = rand(0xc2b2ae35);
    const out = [];
    for (let i = 0; i < 130; i++) {
      const front = rnd() < 0.45;
      out.push({
        x: Math.floor(rnd() * W),
        base: front ? H - 2 - Math.floor(rnd() * 10) : GROUND + 6 + Math.floor(rnd() * 34),
        h: front ? 6 + Math.floor(rnd() * 8) : 3 + Math.floor(rnd() * 5),
        lean: rnd() < 0.5 ? -1 : 1,
        phase: rnd() * Math.PI * 2,
        speed: 0.6 + rnd() * 0.9,
        front,
      });
    }
    return out;
  }

  /** Луна в собственный буфер: свечение кладётся под неё, а не поверх. */
  buildMoon() {
    const R = 30;
    const size = R * 2 + 4;
    const buf = document.createElement('canvas');
    buf.width = size;
    buf.height = size;
    const g = buf.getContext('2d');
    const c = PALETTE;
    const cx = size / 2;
    const cy = size / 2;
    const px = (color, x, y, w = 1, h = 1) => {
      g.fillStyle = color;
      g.fillRect(Math.round(x), Math.round(y), w, h);
    };
    for (let dy = -R; dy <= R; dy++) {
      const half = Math.floor(Math.sqrt(R * R - dy * dy));
      px(c.moon, cx - half, cy + dy, half * 2, 1);
    }
    // блик сверху-слева
    for (let dy = -R; dy < 0; dy++) {
      const half = Math.floor(Math.sqrt(R * R - dy * dy));
      px(c.moonCore, cx - half + 3, cy + dy, Math.max(0, half - 3), 1);
    }
    // тень по нижнему правому краю
    for (let dy = 4; dy <= R; dy++) {
      const half = Math.floor(Math.sqrt(R * R - dy * dy));
      px(c.moonShade, cx + Math.floor(half * 0.3), cy + dy, Math.floor(half * 0.7), 1);
    }
    // кратеры
    for (const [ox, oy, r] of [[-11, -9, 3], [9, 4, 4], [-4, 14, 2]]) {
      px(c.moonShade, cx + ox, cy + oy, r, r);
    }
    this.moon = { buf, x: 372 - cx, y: 74 - cy };
  }

  /** Пиксельные частицы: медленно всплывающие огоньки над землёй. */
  #makeMotes() {
    const rnd = rand(0x27d4eb2f);
    const out = [];
    for (let i = 0; i < 26; i++) {
      out.push({
        x: Math.floor(rnd() * W),
        y: GROUND - Math.floor(rnd() * 120),
        vy: 2 + rnd() * 6,
        drift: 0.4 + rnd() * 0.9,
        phase: rnd() * Math.PI * 2,
        warm: rnd() < 0.5,
        size: rnd() < 0.25 ? 2 : 1,
      });
    }
    return out;
  }

  // --------------------------------------------------------- статичные слои
  /** Перерисовать небо, звёзды, луну, горы, лес и землю в буфер. */
  buildBase() {
    const buf = document.createElement('canvas');
    buf.width = W;
    buf.height = H;
    const g = buf.getContext('2d');
    const c = PALETTE;
    const px = (color, x, y, w = 1, h = 1) => {
      g.fillStyle = color;
      g.fillRect(Math.round(x), Math.round(y), w, h);
    };

    // --- небо полосами: чем ниже, тем светлее (никаких градиентов)
    const bands = [
      [0, 44, c.skyTop], [44, 96, c.skyMid], [96, 150, c.skyLow], [150, GROUND, c.horizon],
    ];
    for (const [y, y2, col] of bands) {
      g.fillStyle = col;
      g.fillRect(0, y, W, y2 - y);
    }
    // тонкие штрихи между полосами — «дизеринг» как на 16-битных экранах
    for (let y = 0; y < GROUND; y += 2) {
      const k = y / GROUND;
      const band = Math.floor(k * 4);
      if ((y + band) % 6 === 0) {
        g.fillStyle = 'rgba(255,255,255,0.018)';
        g.fillRect(0, y, W, 1);
      }
    }

    // --- звёзды (базовая яркость; мерцание рисуется поверх в каждом кадре)
    for (const s of this.stars) {
      px(s.warm ? c.starWarm : c.star, s.x, s.y, s.size, s.size);
    }

    // --- дальние горы: ступенчатые треугольники
    const ridges = [
      { base: 168, peaks: [[30, 70], [110, 44], [190, 78], [268, 52], [350, 86], [430, 58], [480, 74]], col: c.mountain },
      { base: 190, peaks: [[0, 60], [70, 40], [150, 66], [230, 44], [310, 70], [390, 48], [480, 66]], col: c.mountainLit },
    ];
    for (const ridge of ridges) {
      const peaks = ridge.peaks;
      for (let i = 0; i < peaks.length - 1; i++) {
        const [x0, y0] = peaks[i];
        const [x1, y1] = peaks[i + 1];
        const steps = Math.max(1, x1 - x0);
        for (let s = 0; s < steps; s++) {
          const t = s / steps;
          const yTop = Math.round(y0 + (y1 - y0) * t);
          g.fillStyle = ridge.col;
          g.fillRect(x0 + s, yTop, 1, ridge.base - yTop);
        }
        // подсвеченный снег на вершине
        if (i % 2 === 0) {
          g.fillStyle = 'rgba(220,235,255,0.28)';
          g.fillRect(x0 + 2, Math.min(y0, y1) + 1, 3, 4);
        }
      }
    }

    // --- лес: ёлки сбоку и на горизонте
    const treeRnd = rand(0x1b873593);
    for (let i = 0; i < 46; i++) {
      const x = Math.floor(treeRnd() * W);
      const tall = 16 + Math.floor(treeRnd() * 22);
      this.#drawTree(g, x, GROUND - 4 - Math.floor(treeRnd() * 8), tall, treeRnd() < 0.4);
    }

    // --- земля и ближний склон
    g.fillStyle = c.ground;
    g.fillRect(0, GROUND, W, H - GROUND);
    g.fillStyle = c.groundLit;
    for (let x = 0; x < W; x += 2) {
      const h = 2 + Math.round(Math.sin(x * 0.09) * 1.6 + Math.sin(x * 0.031) * 1.2);
      g.fillRect(x, GROUND, 2, Math.max(1, h));
    }

    // --- сторожевая башня с флагом (флаг анимируется отдельно)
    this.#drawTower(g, 92, GROUND + 2);

    // --- камни на переднем плане
    const rockRnd = rand(0x85ebca6b);
    for (let i = 0; i < 16; i++) {
      const x = Math.floor(rockRnd() * W);
      const y = GROUND + 8 + Math.floor(rockRnd() * (H - GROUND - 12));
      const w = 6 + Math.floor(rockRnd() * 12);
      const h = 3 + Math.floor(rockRnd() * 5);
      px(c.rock, x, y, w, h);
      px(c.rockLit, x, y, w, 1);
      px(c.rockLit, x + 1, y + 1, Math.max(1, Math.floor(w / 2)), 1);
    }

    // --- виньетка: тёмные рамки по краям, чтобы интерфейс читался
    for (let i = 0; i < 26; i++) {
      g.fillStyle = `rgba(4,7,15,${0.5 - i * 0.018})`;
      g.fillRect(0, i, W, 1);                       // сверху
      g.fillRect(0, H - 1 - i, W, 1);               // снизу
      g.fillRect(i, 0, 1, H);                       // слева
      g.fillRect(W - 1 - i, 0, 1, H);               // справа
    }

    this.base = buf;
    if (!this.moon) this.buildMoon();
  }

  #drawTree(g, x, baseY, height, lit) {
    const c = PALETTE;
    // ствол
    g.fillStyle = c.trunk;
    g.fillRect(x, baseY - 2, 2, 3);
    // Ёлка: ступенчатый треугольник. Ряды по 2 px — на 480-пиксельной сцене
    // это даёт крупные «пиксели» и сразу читается как ель, а не как куст.
    const rows = Math.max(4, Math.round(height / 3));
    for (let r = 0; r < rows; r++) {
      const t = r / rows;                     // 0 — низ, 1 — верх
      const w = Math.max(1, Math.round((1 - t) * height * 0.42));
      const y = baseY - 2 - r * 3;
      g.fillStyle = c.tree;
      g.fillRect(x + 1 - w, y - 3, w * 2, 3);
      // подсветка левой кромки — как будто светит луна
      if (lit) {
        g.fillStyle = c.treeLit;
        g.fillRect(x + 1 - w, y - 3, Math.max(1, Math.round(w * 0.5)), 1);
      }
    }
    // макушка
    g.fillStyle = lit ? c.treeLit : c.tree;
    g.fillRect(x + 1, baseY - 5 - rows * 3, 1, 3);
  }

  #drawTower(g, x, baseY) {
    const c = PALETTE;
    const h = 44;
    const w = 18;
    // опоры
    g.fillStyle = c.towerDark;
    g.fillRect(x - 1, baseY - h, 3, h);
    g.fillRect(x + w - 2, baseY - h, 3, h);
    // поперечины
    g.fillStyle = c.tower;
    for (let y = baseY - h + 6; y < baseY; y += 9) {
      g.fillRect(x, y, w, 2);
    }
    // площадка
    g.fillStyle = c.towerLit;
    g.fillRect(x - 3, baseY - h - 4, w + 6, 5);
    g.fillStyle = c.towerDark;
    g.fillRect(x - 3, baseY - h - 1, w + 6, 2);
    // окошко: тёплый свет
    g.fillStyle = c.window;
    g.fillRect(x + w / 2 - 1, baseY - h + 14, 3, 3);
    // флагшток (сам флаг рисуется в кадре — он колышется)
    g.fillStyle = c.towerDark;
    g.fillRect(x + w / 2, baseY - h - 16, 1, 13);
    this.flag = { x: x + w / 2 + 1, y: baseY - h - 16, baseY: baseY - h - 16 };
  }

  // ------------------------------------------------------------- анимация
  start() {
    if (this.running) return;
    if (!this.base) this.buildBase();
    // prefers-reduced-motion: сцена показывается, но не двигается
    if (typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches) {
      this.draw(0);
      return;
    }
    this.running = true;
    this.last = 0;
    const loop = (ts) => {
      if (!this.running) return;
      if (!this.last) this.last = ts;
      const dt = Math.min(0.05, (ts - this.last) / 1000);
      this.last = ts;
      this.t += dt;
      this.draw(dt);
      this.raf = requestAnimationFrame(loop);
    };
    this.raf = requestAnimationFrame(loop);
  }

  stop() {
    this.running = false;
    if (this.raf) cancelAnimationFrame(this.raf);
    this.raf = 0;
  }

  draw(dt = 0) {
    const g = this.ctx;
    const c = PALETTE;
    if (!this.base) this.buildBase();
    g.drawImage(this.base, 0, 0);

    // --- мерцание звёзд: 1px крестик на самых ярких
    for (const s of this.stars) {
      const k = 0.5 + 0.5 * Math.sin(this.t * s.speed + s.phase);
      if (k < 0.45) continue;
      g.fillStyle = s.warm ? c.starWarm : c.star;
      g.globalAlpha = (k - 0.45) * 1.5;
      g.fillRect(s.x, s.y, s.size, s.size);
      if (k > 0.92 && s.size === 1) {
        // «плюсик» у самых ярких
        g.fillRect(s.x - 1, s.y, 1, 1);
        g.fillRect(s.x + 1, s.y, 1, 1);
        g.fillRect(s.x, s.y - 1, 1, 1);
        g.fillRect(s.x, s.y + 1, 1, 1);
      }
    }
    g.globalAlpha = 1;

    // --- свечение луны: ступенчатые кольца ПОД ней, очень мягкие
    if (!this.moon) this.buildMoon();
    const glow = 0.5 + 0.5 * Math.sin(this.t * 0.6);
    for (let i = 5; i >= 1; i--) {
      g.fillStyle = `rgba(255,239,192,${0.022 * (0.7 + glow * 0.6)})`;
      const r = 30 + i * 7;
      for (let dy = -r; dy <= r; dy += 1) {
        const half = Math.floor(Math.sqrt(Math.max(0, r * r - dy * dy)));
        g.fillRect(372 - half, 74 + dy, half * 2, 1);
      }
    }
    // сама луна поверх свечения — край остаётся чётким
    g.drawImage(this.moon.buf, this.moon.x, this.moon.y);

    // --- облака плывут справа налево
    for (const cl of this.clouds) {
      cl.x -= cl.speed * dt;
      if (cl.x < -80) cl.x = W + 20;
      for (const b of cl.blocks) {
        g.fillStyle = cl.lit ? c.cloudLit : c.cloud;
        g.fillRect(Math.round(cl.x + b.x), Math.round(cl.y + b.y), b.w, b.h);
        // светлая кромка сверху
        g.fillStyle = 'rgba(190,215,255,0.10)';
        g.fillRect(Math.round(cl.x + b.x), Math.round(cl.y + b.y), b.w, 1);
      }
    }

    // --- падающая звезда (2.7.2): раз в ~9 c прошивает небо по диагонали.
    // Позиция считается от времени сцены, поэтому кадр детерминирован.
    {
      const period = 9;
      const cyc = Math.floor(this.t / period);
      const phase = this.t - cyc * period;
      if (phase < 0.85) {
        const k = phase / 0.85;
        const rnd = rand(0x51ed270b + cyc * 7919);
        const x0 = 40 + Math.floor(rnd() * (W - 160));
        const y0 = 10 + Math.floor(rnd() * 90);
        const len = 26;
        for (let i = 0; i < len; i++) {
          const f = i / len;
          const px = Math.round(x0 + k * 90 - i * 0.8);
          const py = Math.round(y0 + k * 46 - i * 0.42);
          g.fillStyle = i < 3 ? 'rgba(255,250,230,0.95)'
            : `rgba(223,233,255,${(1 - f) * 0.55 * (1 - k * 0.4)})`;
          g.fillRect(px, py, 2, 2);
        }
      }
    }

    // --- флаг башни: волна из прямоугольников
    if (this.flag) {
      const { x, y } = this.flag;
      for (let i = 0; i < 10; i++) {
        const off = Math.round(Math.sin(this.t * 3.4 - i * 0.55) * 2);
        g.fillStyle = i % 3 === 0 ? c.flagLight : c.flag;
        g.fillRect(x + i, y + 1 + off, 1, 6);
      }
    }

    // --- трава: столбики качаются от ветра
    for (const gr of this.grass) {
      const sway = Math.sin(this.t * gr.speed + gr.phase) * (gr.front ? 2 : 1.2);
      g.fillStyle = gr.front ? c.grassLit : c.grass;
      const topX = Math.round(gr.x + sway);
      // столбик «растёт» вверх и наклоняется одной точкой
      for (let i = 0; i < gr.h; i++) {
        const k = i / gr.h;
        g.fillRect(Math.round(gr.x + sway * k), gr.base - i, 1, 1);
      }
      if (gr.front) g.fillRect(topX, gr.base - gr.h - 1, 1, 1);
    }

    // --- пиксельные частицы: поднимаются и растворяются
    for (const m of this.motes) {
      m.y -= m.vy * dt;
      const x = m.x + Math.sin(this.t * m.drift + m.phase) * 6;
      if (m.y < GROUND - 132) {
        m.y = GROUND - 4;
        m.x = Math.floor(Math.random() * W);
      }
      // мерцание: частица видна не каждый кадр — как светлячок
      const tw = Math.sin(this.t * 2.2 + m.phase);
      if (tw < -0.2) continue;
      g.fillStyle = m.warm ? 'rgba(255,231,166,0.9)' : 'rgba(150,220,255,0.9)';
      g.fillRect(Math.round(x), Math.round(m.y), m.size, m.size);
    }
  }
}
