// Генерация иконок Android из тех же примитивов, что рисует веб-версия
// (src/icons.js). Скрипт самодостаточен: мини-растеризатор пишет PNG без
// зависимостей, поэтому иконки можно пересобрать локально и в CI.
//
//   node tools/make-android-icons.mjs
//
// Куда пишет: android/app/src/main/res/mipmap-*/ic_launcher*.png
// и values/ic_launcher_background.xml (адаптивная иконка).
import { deflateSync } from 'node:zlib';
import { mkdirSync, writeFileSync, readFileSync } from 'node:fs';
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

// --- логотип: минималистичный цветок --------------------------------------
// Форма читается из shared/gamedata.json (блок brand) — ровно те же числа,
// что видит веб-версия (src/brand.js) и настольная (desktop/game.py).
const BRAND = JSON.parse(readFileSync(join(dirname(fileURLToPath(import.meta.url)), '..',
  'shared', 'gamedata.json'), 'utf8')).brand;

const hex2rgb = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16));
const PETAL = hex2rgb(BRAND.petalColor);
const PETAL_DEEP = hex2rgb(BRAND.petalColorDeep);
const CORE = hex2rgb(BRAND.coreColor);

/** Контур одного лепестка в координатах сетки 64×64 (эллипс, повёрнутый наружу). */
function petalPoints(index, steps = 26) {
  const { petals, petalInner, petalOuter, petalWidth } = BRAND;
  const a = (petalOuter - petalInner) / 2;
  const dc = (petalOuter + petalInner) / 2;
  const ang = (Math.PI * 2 * index) / petals - Math.PI / 2;
  const ca = Math.cos(ang), sa = Math.sin(ang);
  const px = 32 + ca * dc, py = 32 + sa * dc;
  const out = [];
  for (let i = 0; i < steps; i++) {
    const t = (Math.PI * 2 * i) / steps;
    const lx = Math.cos(t) * a, ly = Math.sin(t) * petalWidth;
    out.push([px + ca * lx - sa * ly, py + sa * lx + ca * ly]);
  }
  return out;
}

const FLOWER = Array.from({ length: BRAND.petals }, (_, i) => petalPoints(i));

function inPolygon(pts, x, y) {
  let hit = false;
  for (let i = 0, j = pts.length - 1; i < pts.length; j = i++) {
    const [xi, yi] = pts[i];
    const [xj, yj] = pts[j];
    if ((yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) hit = !hit;
  }
  return hit;
}

function inFlower(x, y) {
  for (const p of FLOWER) if (inPolygon(p, x, y)) return true;
  return false;
}

/**
 * Иконка приложения: тот же цветок, что в меню.
 * round — круглая маска лончера, maskable — адаптивная иконка (знак меньше и
 * целиком в безопасной зоне 66 %).
 */
function emblem(size, { round = false, maskable = false } = {}) {
  const c = new Canvas(size, size);
  const u = size / 128;              // 128 «единиц» на иконку
  const cx = 64, cy = 64;
  const scale = (maskable ? 0.70 : 0.82) * (128 / 64); // сетка 64 → единицы 128

  const inMask = (x, y) => {
    if (!round) return true;
    const dx = Math.max(26 - x, 0, x - (128 - 26));
    const dy = Math.max(26 - y, 0, y - (128 - 26));
    return Math.hypot(dx, dy) <= 26;
  };

  c.paint((px, py) => {
    const x = px / u, y = py / u;
    if (!inMask(x, y)) return null;
    // фон: тёмно-синий градиент + тёплое пятно сверху
    let col = mix([21, 34, 56], [10, 17, 28], Math.min(1, (x + y) / 256));
    if (maskable) col = mix([13, 23, 40], [8, 14, 24], Math.min(1, (x + y) / 256));
    const glow = Math.max(0, 1 - Math.hypot(x - 64, y - 58) / 76);
    col = mix(col, [70, 52, 22], glow * 0.55);

    // цветок: координаты сетки 64×64 → единицы иконки
    const fx = 32 + (x - cx) / scale;
    const fy = 32 + (y - cy) / scale;
    if (inFlower(fx, fy)) {
      // лёгкий вертикальный градиент: низ лепестка чуть темнее
      const k = Math.min(1, Math.max(0, (fy - 14) / 36));
      col = mix(PETAL, PETAL_DEEP, k * 0.55);
      // сердцевина — тёплый светлый круг
      if (Math.hypot(fx - 32, fy - 32) <= BRAND.core) {
        col = mix(col, CORE, 0.75);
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
    // Знак на сплэше — тот же цветок. Размер привязан к короткой стороне,
    // чтобы на планшете и на телефоне он занимал одинаковую долю экрана.
    const logo = Math.round(Math.min(w, h) * 0.26);
    const scale = logo / 64;                    // сетка цветка 64×64
    const ox = (w - logo) / 2;
    const oy = (h - logo) / 2;
    c.paint((px, py) => {
      // фон: тот же градиент, что у приложения
      const t = Math.min(1, (px / w + py / h) / 2);
      let col = mix([12, 21, 34], [8, 14, 24], t);
      // мягкое тёплое пятно за знаком — как свечение в меню
      const glow = Math.max(0, 1 - Math.hypot(px - w / 2, py - h / 2) / (logo * 1.5));
      col = mix(col, [46, 36, 16], glow * glow * 0.9);
      const fx = (px - ox) / scale;
      const fy = (py - oy) / scale;
      if (fx >= -8 && fy >= -8 && fx <= 72 && fy <= 72 && inFlower(fx, fy)) {
        const k = Math.min(1, Math.max(0, (fy - 14) / 36));
        col = mix(PETAL, PETAL_DEEP, k * 0.55);
        if (Math.hypot(fx - 32, fy - 32) <= BRAND.core) col = mix(col, CORE, 0.75);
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
