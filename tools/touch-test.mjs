// Headless-проверка мобильного управления: стики, автогонь, кнопки.
// Запуск: node tools/touch-test.mjs (падает с кодом 1, если что-то не так).
globalThis.window = {
  innerWidth: 1280, innerHeight: 720,
  matchMedia: (q) => ({ matches: q.includes('coarse') }),
  addEventListener: () => {},
};
Object.defineProperty(globalThis, 'navigator', { value: { userAgent: 'Android 14', maxTouchPoints: 5 }, configurable: true });
globalThis.document = { addEventListener: () => {}, getElementById: () => null };
globalThis.getComputedStyle = () => ({ paddingTop: '0px', paddingRight: '0px', paddingBottom: '0px', paddingLeft: '0px' });
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
const here = dirname(fileURLToPath(import.meta.url));
const { TouchControls } = await import(join(here, '..', 'src', 'touch.js'));
const pressed = [];
const input = {
  setVirtual: (k, v) => { if (v) pressed.push(k); },
  pressOnce: (k) => pressed.push('once:' + k),
  clear: () => {},
  releaseAllVirtual: () => {},
  mouse: { x: 0, y: 0, down: false },
};
const t = new TouchControls(input, { addEventListener: () => {} });
console.log('isTouchDevice =', t.isTouchDevice);
t.enable(true);
// палец слева: динамическая база под пальцем, движение вправо
t.handleDown(1, 200, 600);
t.handleMove(1, 260, 600);
console.log('move axis', t.move.x.toFixed(2), 'base', t.moveBase.x, t.moveBase.y);
const movePeak = Math.abs(t.move.x);
// палец справа: прицел + огонь
t.handleDown(2, 1000, 600);
t.handleMove(2, 1060, 600);
console.log('aim angle', t.aim.angle.toFixed(2), 'firing', t.aim.firing);
const game = { player: { alive: true, x: 100, y: 100, angle: 0, buildMode: false, weapon: { ammo: 3 } },
  worldToScreen: (x, y) => ({ x, y }) };
t.sync(game);
console.log('virtual keys', [...new Set(pressed)]);
t.handleUp(1); t.handleUp(2);
console.log('after up move', t.move.x, 'aim active', t.aim.active);
// кнопки: стену в режиме стройки
const b = t.buttons.find((x) => x.id === 'build');
t.handleDown(3, b.x, b.y);
const okBuild = pressed.includes('once:KeyB');
console.log('build pressed', okBuild);
if (!okBuild) { console.error('FAIL: кнопка стройки не сработала'); process.exit(1); }
if (Math.abs(movePeak) < 0.9) { console.error('FAIL: левый стик не двигает'); process.exit(1); }
if (!pressed.includes('KeyD')) { console.error('FAIL: нет виртуальных клавиш движения'); process.exit(1); }
// Кнопка рывка — та же механика, что пробел на компьютере.
const dashBtn = t.buttons.find((x) => x.id === 'dash');
if (!dashBtn) { console.error('FAIL: нет кнопки рывка на телефоне'); process.exit(1); }
t.handleDown(4, dashBtn.x, dashBtn.y);
if (!pressed.includes('once:Space')) { console.error('FAIL: кнопка рывка не нажимает Space'); process.exit(1); }
t.handleUp(4);
for (const [id, key] of [['medkit', 'KeyG'], ['shield', 'KeyH']]) {
  const button = t.itemButtons.find((b) => b.id === id);
  if (!button) { console.error(`FAIL: нет тач-кнопки ${id}`); process.exit(1); }
  t.handleDown(10 + (id === 'shield' ? 1 : 0), button.x, button.y);
  if (!pressed.includes('once:' + key)) {
    console.error(`FAIL: кнопка ${id} не запускает ${key}`);
    process.exit(1);
  }
  t.handleUp(10 + (id === 'shield' ? 1 : 0));
}
game.player.items = { medkit: 2, shield: 1 };
const touchTexts = [];
const drawCtx = new Proxy({
  fillText(text) { touchTexts.push(String(text)); },
  measureText(text) { return { width: String(text).length * 4 }; },
}, { get(target, key) { return key in target ? target[key] : () => {}; },
  set(target, key, value) { target[key] = value; return true; } });
t.draw(drawCtx, game, window.innerWidth, window.innerHeight);
if (!touchTexts.includes('МЕД') || !touchTexts.includes('ЩИТ')
  || !touchTexts.includes('2') || !touchTexts.includes('1')) {
  console.error('FAIL: тач-кнопки не показывают названия и количество расходников');
  process.exit(1);
}
console.log('тач-управление в порядке (рывок и расходники на месте)');

// ---- Раскладка на реальных телефонах: кнопки не наезжают на стики и в экран ----
const sizes = [
  [640, 360], [720, 360], [780, 360], [844, 390], [915, 412], [1024, 600], [1280, 720],
];
for (const [w, h] of sizes) {
  window.innerWidth = w;
  window.innerHeight = h;
  t.layout();
  const sticks = [t.moveBase, t.aimBase];
  const all = [...t.buttons, ...t.subButtons, ...t.itemButtons];
  for (const b of all) {
    if (b.x + b.r > w + 0.5 || b.x - b.r < -0.5 || b.y + b.r > h + 0.5 || b.y - b.r < -0.5) {
      console.error(`FAIL ${w}x${h}: кнопка ${b.id} вылезает за экран`);
      process.exit(1);
    }
    for (const s of sticks) {
      if (Math.hypot(b.x - s.x, b.y - s.y) < t.stickR + b.r * 1.12) {
        console.error(`FAIL ${w}x${h}: кнопка ${b.id} налезает на стик`);
        process.exit(1);
      }
    }
  }
  // Сравниваем только те кнопки, что видны одновременно: набор «оружие»
  // и набор «стройка» занимают одни и те же места, накладываться не должны.
  const sets = [
    [...t.buttons, ...t.itemButtons],
    [...t.subButtons, ...t.itemButtons],
    t.buttons.filter((b) => b.id === 'build' || b.id === 'pickup' || b.id === 'reload')
      .concat(t.subButtons, t.itemButtons),
  ];
  for (const set of sets) {
    for (let i = 0; i < set.length; i++) {
      for (let j = i + 1; j < set.length; j++) {
        const b = set[i];
        const c = set[j];
        if (Math.hypot(b.x - c.x, b.y - c.y) < b.r + c.r) {
          console.error(`FAIL ${w}x${h}: кнопки ${b.id} и ${c.id} пересекаются`);
          process.exit(1);
        }
      }
    }
  }
}
console.log('раскладка кнопок на 7 размерах экрана — в порядке');
