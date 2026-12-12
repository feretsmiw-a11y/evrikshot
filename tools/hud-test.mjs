// Раскладка HUD без браузера: проверяем, что верхние элементы не наезжают
// друг на друга и не вылезают за экран ни на ПК, ни на телефоне.
// Запуск: node tools/hud-test.mjs (падает с кодом 1 при наложении).
globalThis.window = { devicePixelRatio: 1, innerWidth: 1280, innerHeight: 720, addEventListener: () => {} };
globalThis.document = { addEventListener: () => {}, getElementById: () => null };

import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const here = dirname(fileURLToPath(import.meta.url));
const { Renderer } = await import(join(here, '..', 'src', 'render.js'));

const canvas = { getContext: () => ({}), style: {}, width: 0, height: 0, addEventListener() {} };

// [ширина, высота, тач]  — реальные разрешения CSS-пикселей
const devices = [
  [320, 568, true], [360, 740, true], [390, 844, true], [412, 915, true],
  [640, 360, true], [844, 390, true], [915, 412, true], [1024, 600, true],
  [1280, 720, false], [1440, 900, false], [1920, 1080, false],
];

let fails = 0;
const fail = (msg) => { fails++; console.error('FAIL ' + msg); };

for (const [w, h, touch] of devices) {
  const r = new Renderer(canvas);
  r.vw = w;
  r.vh = h;
  r.touchMode = touch;
  const hud = r._hudTop();
  const tag = `${w}x${h}${touch ? ' touch' : ''}`;

  // 1) плашка целиком в экране
  const px0 = hud.pillCX - hud.pillW / 2;
  const px1 = hud.pillCX + hud.pillW / 2;
  if (px0 < 0 || px1 > w) fail(`${tag}: плашка вылезает за экран (${px0.toFixed(0)}…${px1.toFixed(0)})`);
  if (hud.pillTop + hud.pillH > h) fail(`${tag}: плашка выше экрана`);

  // 2) миникарта не пересекается с плашкой
  const m = { x: hud.minimapX - 6, y: hud.minimapY - 6, w: hud.miniSize + 12, h: hud.miniSize + 12 };
  const p = { x: px0, y: hud.pillTop, w: hud.pillW, h: hud.pillH };
  const cross = (a, b) => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;
  if (cross(m, p)) fail(`${tag}: миникарта пересекается с плашкой`);
  if (m.x < -2 || m.x + m.w > w + 2) fail(`${tag}: миникарта вылезает за экран`);

  // 3) лента боя: ниже и/или в стороне от миникарты и ниже плашки
  const feed = { x: hud.feedLeft, y: hud.feedTop, w: hud.feedMaxW, h: 22 * 5 };
  const miniBox = { x: m.x, y: m.y, w: m.w, h: m.h + 18 };  // + подпись зоны
  if (cross(feed, miniBox)) fail(`${tag}: лента боя пересекается с миникартой`);
  if (hud.feedTop < p.y + p.h) fail(`${tag}: лента боя накрывает плашку`);
  if (hud.feedTop > h * 0.55) fail(`${tag}: лента боя съехала к центру экрана (${hud.feedTop.toFixed(0)})`);

  // 4) объявления и предупреждение о шторме — ниже плашки; в портрете ещё и ниже ленты
  if (hud.announceTop < p.y + p.h) fail(`${tag}: объявления накрывают плашку`);
  if (hud.portrait && hud.announceTop < hud.feedTop) fail(`${tag}: объявления накрывают ленту боя`);
  if ((hud.stormWarnTop || 0) && hud.stormWarnTop < hud.announceTop) fail(`${tag}: предупреждение о шторме накрывает объявления`);
  if ((hud.goalTop || 0) > h * (hud.portrait ? 0.7 : 0.6)) fail(`${tag}: подсказка-цель съехала к центру экрана`);
  if ((hud.goalTop || 0) < p.y + p.h) fail(`${tag}: подсказка-цель накрывает плашку`);

  // 5) лента не уходит вправо за экран
  if (hud.feedLeft < 0 || hud.feedLeft + hud.feedMaxW > w + 1) fail(`${tag}: лента боя шире экрана`);

  console.log(`ok   ${tag}: плашка ${hud.pillW}x${hud.pillH}, миникарта ${hud.miniSize}, лента с ${hud.feedTop.toFixed(0)}`);
}

// Порядок вариантов ограничителя кадра одинаков на всех платформах, и в нём
// есть 120 fps — из-за этого и чинился выбор частоты.
const { FPS_LIMITS } = await import(join(here, '..', 'src', 'settings.js'));
const ids = FPS_LIMITS.map((f) => (f.fps === null ? 'off' : String(f.fps))).join(',');
if (ids !== 'off,30,60,120') fail(`порядок fps: ${ids}`);
if (!FPS_LIMITS.some((f) => f.fps === 120)) fail('нет варианта 120 fps');
if (!FPS_LIMITS.some((f) => f.fps === null)) fail('нет варианта «без лимита»');

if (fails) {
  console.error(`\nHUD: ${fails} проблем(ы)`);
  process.exit(1);
}
console.log('HUD: раскладка на 11 размерах экрана и варианты fps в порядке');
