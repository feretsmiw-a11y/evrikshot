// Превью мобильной раскладки: рисует стики и кнопки в тех же координатах,
// что и src/touch.js, чтобы глазами проверить, что ничего не наезжает.
// Запуск: node tools/android-preview.mjs [width height] → docs/android-layout.png

import { writeFileSync, mkdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { Canvas } from './make-android-icons.mjs';

const here = dirname(fileURLToPath(import.meta.url));
const W = Number(process.argv[2] || 844);
const H = Number(process.argv[3] || 390);

globalThis.window = {
  innerWidth: W,
  innerHeight: H,
  matchMedia: () => ({ matches: true }),
  addEventListener: () => {},
};
Object.defineProperty(globalThis, 'navigator', {
  value: { userAgent: 'Android', maxTouchPoints: 5 },
  configurable: true,
});
globalThis.document = { addEventListener: () => {}, getElementById: () => null };
globalThis.getComputedStyle = () => ({ paddingTop: '0px', paddingRight: '0px', paddingBottom: '0px', paddingLeft: '0px' });

const { TouchControls } = await import(join(here, '..', 'src', 'touch.js'));
const input = { setVirtual() {}, pressOnce() {}, clear() {}, releaseAllVirtual() {}, mouse: { x: 0, y: 0, down: false } };
const t = new TouchControls(input, null);
t.enable(true);
t.layout();

const c = new Canvas(W, H);
const disc = (cx, cy, r, color, alpha = 1, ring = null) => {
  c.paint((x, y) => {
    const d = Math.hypot(x - cx, y - cy);
    if (d > r) return null;
    if (ring && d > r - 2.4) return ring;
    return color;
  });
};

// фон как в игре
c.paint((x, y) => {
  const k = (x / W + y / H) / 2;
  return [Math.round(28 + 14 * k), Math.round(52 + 22 * k), Math.round(38 + 20 * k)];
});
// рамка безопасных зон
c.paint((x, y) => (x < 1 || y < 1 || x > W - 2 || y > H - 2 ? [255, 90, 90] : null));

// HUD: здоровье внизу по центру
disc(W / 2 - 66, H - 60, 0, null);
const barW = Math.min(260, W * 0.42);
for (let x = 0; x < barW; x++) {
  for (let y = 0; y < 18; y++) {
    const px = W / 2 - barW / 2 + x;
    const py = H - 104 + y + 6;
    c.blend(Math.round(px), Math.round(py), x < barW * 0.72 ? [94, 224, 122] : [30, 40, 55], 0.95);
  }
}

for (const [role, base] of [['move', t.moveBase], ['aim', t.aimBase]]) {
  disc(base.x, base.y, t.stickR, [16, 24, 36], 0.55, [210, 220, 235]);
  disc(base.x, base.y, t.stickR * 0.42, role === 'move' ? [255, 209, 102] : [220, 226, 235]);
}
for (const b of t.buttons.concat(t.subButtons)) {
  disc(b.x, b.y, b.r, [22, 30, 44], 0.9, [200, 210, 225]);
}

mkdirSync(join(here, '..', 'docs'), { recursive: true });
const out = join(here, '..', 'docs', 'android-layout.png');
writeFileSync(out, c.toPNG());
console.log(`${out} — ${W}x${H}, стики r=${t.stickR.toFixed(0)}, кнопок ${t.buttons.length + t.subButtons.length}`);
