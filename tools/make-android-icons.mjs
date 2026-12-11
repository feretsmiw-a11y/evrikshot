// Генерация иконок Android из тех же примитивов, что рисует веб-версия
// (src/icons.js). Скрипт самодостаточен: мини-растеризатор пишет PNG без
// зависимостей, поэтому иконки можно пересобрать локально и в CI.
//
//   node tools/make-android-icons.mjs
//
// Куда пишет: android/app/src/main/res/mipmap-*/ic_launcher*.png
// и values/ic_launcher_background.xml (адаптивная иконка).
import { deflateSync } from 'node:zlib';
import { mkdirSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const SIZES = { mdpi: 48, hdpi: 72, xhdpi: 96, xxhdpi: 144, xxxhdpi: 192 };
const FOREGROUND = { mdpi: 108, hdpi: 162, xhdpi: 216, xxhdpi: 324, xxxhdpi: 432 };

// --- PNG ---------------------------------------------------------------
function crc32(buf) {
  let c, crc = 0xffffffff;
  for (let n = 0; n < buf.length; n++) {
    c = (crc ^ buf[n]) & 0xff;
    for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
    crc = (crc >>> 8) ^ c;
  }
  return (crc ^ 0xffffffff) >>> 0;
}

function chunk(type, data) {
  const len = Buffer.alloc(4);
  len.writeUInt32BE(data.length);
  const body = Buffer.concat([Buffer.from(type, 'ascii'), data]);
  const crc = Buffer.alloc(4);
  crc.writeUInt32BE(crc32(body));
  return Buffer.concat([len, body, crc]);
}

function png(pixels, w, h) {
  const ihdr = Buffer.alloc(13);
  ihdr.writeUInt32BE(w, 0);
  ihdr.writeUInt32BE(h, 4);
  ihdr[8] = 8;    // bit depth
  ihdr[9] = 6;    // RGBA
  const raw = Buffer.alloc((w * 4 + 1) * h);
  for (let y = 0; y < h; y++) {
    raw[y * (w * 4 + 1)] = 0;
    pixels.copy(raw, y * (w * 4 + 1) + 1, y * w * 4, (y + 1) * w * 4);
  }
  return Buffer.concat([
    Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]),
    chunk('IHDR', ihdr),
    chunk('IDAT', deflateSync(raw, { level: 9 })),
    chunk('IEND', Buffer.alloc(0)),
  ]);
}

// --- мини-канвас: заливка, градиент, многоугольник, обводка ---------------
class Canvas {
  constructor(w, h) {
    this.w = w;
    this.h = h;
    this.data = Buffer.alloc(w * h * 4);
  }

  blend(x, y, [r, g, b], a = 1) {
    if (x < 0 || y < 0 || x >= this.w || y >= this.h || a <= 0) return;
    const i = (y * this.w + x) * 4;
    const d = this.data;
    const da = d[i + 3] / 255;
    const sa = Math.min(1, a);
    const outA = sa + da * (1 - sa);
    if (outA <= 0) return;
    d[i] = Math.round((r * sa + d[i] * da * (1 - sa)) / outA);
    d[i + 1] = Math.round((g * sa + d[i + 1] * da * (1 - sa)) / outA);
    d[i + 2] = Math.round((b * sa + d[i + 2] * da * (1 - sa)) / outA);
    d[i + 3] = Math.round(outA * 255);
  }

  /** Заливка по функции (x, y) -> [r,g,b] | null, со сглаживанием 2×2. */
  paint(fn) {
    for (let y = 0; y < this.h; y++) {
      for (let x = 0; x < this.w; x++) {
        let r = 0, g = 0, b = 0, n = 0;
        for (const [ox, oy] of [[0.25, 0.25], [0.75, 0.25], [0.25, 0.75], [0.75, 0.75]]) {
          const c = fn(x + ox, y + oy);
          if (c) { r += c[0]; g += c[1]; b += c[2]; n++; }
        }
        if (n) this.blend(x, y, [r / n, g / n, b / n], n / 4);
      }
    }
  }

  toPNG() { return png(this.data, this.w, this.h); }
}

const mix = (a, b, k) => a.map((v, i) => Math.round(v + (b[i] - v) * k));

/** Эмблема игры: шестиугольный щит с золотыми полосами на тёмном фоне. */
function emblem(size, { round = false, maskable = false } = {}) {
  const c = new Canvas(size, size);
  const u = size / 128;
  const cx = 64, cy = 64;

  const inRoundRect = (x, y, rad) => {
    if (!round) return true;
    const dx = Math.max(rad - x, 0, x - (size / u - rad));
    const dy = Math.max(rad - y, 0, y - (size / u - rad));
    return Math.hypot(dx, dy) <= rad;
  };

  const hex = (R) => {
    const pts = [];
    for (let i = 0; i < 6; i++) {
      const a = (Math.PI / 3) * i - Math.PI / 2;
      pts.push([cx + Math.cos(a) * R, cy + Math.sin(a) * R * 1.05]);
    }
    return pts;
  };

  const inside = (pts, x, y) => {
    let hit = false;
    for (let i = 0, j = pts.length - 1; i < pts.length; j = i++) {
      const [xi, yi] = pts[i];
      const [xj, yj] = pts[j];
      if ((yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) hit = !hit;
    }
    return hit;
  };

  const ringPts = hex(44);
  const innerPts = hex(30);

  c.paint((px, py) => {
    const x = px / u, y = py / u;
    if (!inRoundRect(x, y, 26)) return null;
    // фон: тёмно-синий градиент
    let col = mix([21, 34, 56], [10, 17, 28], Math.min(1, (x + y) / 256));
    if (maskable) col = mix([13, 23, 40], [8, 14, 24], Math.min(1, (x + y) / 256));
    // тёплое свечение сверху
    const glow = Math.max(0, 1 - Math.hypot(x - 46, y - 34) / 74);
    col = mix(col, [58, 44, 20], glow * 0.5);
    // щит: золотая обводка + полупрозрачная заливка
    if (inside(ringPts, x, y)) {
      const d = Math.hypot(x - cx, y - cy) / 46;
      if (inside(innerPts, x, y)) {
        col = mix(col, [255, 209, 102], 0.2 + 0.1 * (1 - d));
      } else {
        col = [255, 209, 102];
      }
    }
    // три полосы внутри щита
    for (const [yy, ww] of [[-12, 16], [0, 12], [12, 16]]) {
      const by = cy + yy;
      if (Math.abs(y - by) < 2.1 && Math.abs(x - cx) < ww / 2 + 2 && inside(innerPts, x, y)) {
        col = [255, 226, 150];
      }
    }
    return col;
  });
  return c;
}

const root = join(dirname(fileURLToPath(import.meta.url)), '..', 'android', 'app', 'src', 'main', 'res');
const invokedDirectly = process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1];

for (const [dpi, size] of invokedDirectly ? Object.entries(SIZES) : []) {
  const dir = join(root, `mipmap-${dpi}`);
  mkdirSync(dir, { recursive: true });
  writeFileSync(join(dir, 'ic_launcher.png'), emblem(size).toPNG());
  writeFileSync(join(dir, 'ic_launcher_round.png'), emblem(size, { round: true }).toPNG());
  const fg = emblem(FOREGROUND[dpi], { maskable: true });
  writeFileSync(join(dir, 'ic_launcher_foreground.png'), fg.toPNG());
  console.log(`mipmap-${dpi}: ${size}px (foreground ${FOREGROUND[dpi]}px)`);
}
if (invokedDirectly) console.log('иконки Android обновлены');

// --- сплэш: тёмный фон с эмблемой по центру (все планшетки) ---------------
{
  const SPLASH = {
    'drawable': [320, 480],
    'drawable-land-hdpi': [800, 480], 'drawable-land-mdpi': [480, 320],
    'drawable-land-xhdpi': [1280, 720], 'drawable-land-xxhdpi': [1600, 960],
    'drawable-land-xxxhdpi': [1920, 1280],
    'drawable-port-hdpi': [480, 800], 'drawable-port-mdpi': [320, 480],
    'drawable-port-xhdpi': [720, 1280], 'drawable-port-xxhdpi': [960, 1600],
    'drawable-port-xxxhdpi': [1280, 1920],
  };
  for (const [dir, [w, h]] of Object.entries(invokedDirectly ? SPLASH : {})) {
    const c = new Canvas(w, h);
    const logo = 150;
    const scale = logo / 128;
    c.paint((px, py) => {
      const x = px - (w - logo) / 2;
      const y = py - (h - logo) / 2;
      // фон: тот же градиент, что у приложения
      let col = mix([12, 21, 34], [8, 14, 24], Math.min(1, (px / w + py / h) / 2));
      if (x >= 0 && y >= 0 && x < logo && y < logo) {
        const ex = x / scale, ey = y / scale;
        // шестиугольный щит: радиус вдоль луча до грани
        const ang = Math.atan2(ey - 64, ex - 64);
        const hexR = (R) => (R * Math.cos(Math.PI / 6)) / Math.cos(((ang % (Math.PI / 3)) + Math.PI / 3) % (Math.PI / 3) - Math.PI / 6);
        const d = Math.hypot(ex - 64, ey - 64);
        if (d < hexR(44) - 3.2) {
          col = mix(col, [255, 209, 102], 0.22 + 0.1 * (1 - d / 46));
          for (const [yy, ww] of [[-12, 16], [0, 12], [12, 16]]) {
            if (Math.abs(ey - (64 + yy)) < 2.2 && Math.abs(ex - 64) < ww / 2 + 2) col = [255, 226, 150];
          }
        } else if (d < hexR(44)) {
          col = [255, 209, 102];
        }
      }
      return col;
    });
    const out = join(root, dir);
    mkdirSync(out, { recursive: true });
    writeFileSync(join(out, 'splash.png'), c.toPNG());
  }
  if (invokedDirectly) console.log('сплэши Android обновлены');
}


export { Canvas };
