// Раскладка HUD без браузера: проверяем, что верхние элементы не наезжают
// друг на друга и не вылезают за экран ни на ПК, ни на телефоне.
// Запуск: node tools/hud-test.mjs (падает с кодом 1 при наложении).
globalThis.window = { devicePixelRatio: 1, innerWidth: 1280, innerHeight: 720, addEventListener: () => {} };
globalThis.document = { addEventListener: () => {}, getElementById: () => null };

import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import { readFile } from 'node:fs/promises';

const here = dirname(fileURLToPath(import.meta.url));
const { Renderer } = await import(join(here, '..', 'src', 'render.js'));
const { drawWeaponSprite } = await import(join(here, '..', 'src', 'weapon-model.js'));
const { syncSoundButton } = await import(join(here, '..', 'src', 'ui.js'));

const canvas = { getContext: () => ({}), style: {}, width: 0, height: 0, addEventListener() {} };

// [ширина, высота, тач]  — реальные разрешения CSS-пикселей
const devices = [
  [320, 568, true], [360, 740, true], [390, 844, true], [412, 915, true],
  [640, 360, true], [844, 390, true], [915, 412, true], [1024, 600, true],
  [1280, 720, false], [1440, 900, false], [1920, 1080, false],
];

let fails = 0;
const fail = (msg) => { fails++; console.error('FAIL ' + msg); };

// Кнопка звука должна сохранять векторные иконки: emoji без установленного
// emoji-шрифта превращался в пустой прямоугольник в правом верхнем HUD.
{
  const classes = new Set();
  const attrs = {};
  const button = {
    classList: { toggle(name, on) { on ? classes.add(name) : classes.delete(name); } },
    setAttribute(name, value) { attrs[name] = value; },
    title: '',
  };
  syncSoundButton(button, false);
  if (classes.has('is-muted') || attrs['aria-pressed'] !== 'false'
    || attrs['aria-label'] !== 'Выключить звук' || button.title !== 'Выключить звук') {
    fail('кнопка звука не показывает состояние «включён»');
  }
  syncSoundButton(button, true);
  if (!classes.has('is-muted') || attrs['aria-pressed'] !== 'true'
    || attrs['aria-label'] !== 'Включить звук' || button.title !== 'Включить звук') {
    fail('кнопка звука не показывает состояние «выключен»');
  }
  const [html, css, menuSource, mainSource] = await Promise.all([
    readFile(join(here, '..', 'index.html'), 'utf8'),
    readFile(join(here, '..', 'style.css'), 'utf8'),
    readFile(join(here, '..', 'src', 'menu.js'), 'utf8'),
    readFile(join(here, '..', 'src', 'main.js'), 'utf8'),
  ]);
  const soundStart = html.indexOf('<button id="sound-btn"');
  const soundMarkup = soundStart >= 0 ? html.slice(soundStart, html.indexOf('</button>', soundStart)) : '';
  if (!soundMarkup.includes('class="sound-icon sound-on"')
    || !soundMarkup.includes('class="sound-icon sound-off"')
    || !css.includes('.icon-btn.is-muted .sound-off { display: block; }')) {
    fail('в кнопке звука нет переключаемых SVG-иконок');
  }
  if (/\$\(['"]sound-btn['"]\)\.textContent\s*=/.test(menuSource)
    || /getElementById\(['"]sound-btn['"]\)\.textContent\s*=/.test(mainSource)) {
    fail('настройки заменяют SVG кнопки звука текстовым emoji');
  }
  console.log('ok   кнопка звука сохраняет SVG и показывает mute/unmute');
}

// Деревья/камни/ящики/бочки статичны большую часть матча: кэш должен
// переиспользовать их готовый canvas, не сбрасывая после получения урона.
{
  const previousDocument = globalThis.document;
  const canvases = [];
  const drawn = [];
  const gradient = { addColorStop() {} };
  const makeCtx = () => new Proxy({
    createRadialGradient: () => gradient,
    createLinearGradient: () => gradient,
    drawImage(image, ...args) { drawn.push([image, ...args]); },
  }, {
    get(target, key) { return key in target ? target[key] : () => {}; },
    set(target, key, value) { target[key] = value; return true; },
  });
  globalThis.document = {
    ...previousDocument,
    createElement() {
      const ctx = makeCtx();
      const node = { width: 0, height: 0, getContext: () => ctx };
      canvases.push(node);
      return node;
    },
  };
  try {
    const ctx = makeCtx();
    const r = new Renderer({ getContext: () => ctx });
    const map = { season: 'summer' };
    const game = { map, props: [] };
    const tree = { x: 100, y: 100, r: 24, kind: 'tree', c: '#39723b', snow: false,
      sway: 0.3, hp: 90, maxHp: 90 };
    const first = r._getPropSprite(tree, game);
    const beforeReuse = canvases.length;
    const afterDamage = r._getPropSprite({ ...tree, hp: 45 }, game);
    if (!first || first !== afterDamage || canvases.length !== beforeReuse) {
      fail('кэш дерева перестраивается при каждом кадре/получении урона');
    }
    r._drawProps(ctx, { map, props: [tree] }, { x: 0, y: 0, w: 300, h: 300 });
    if (!drawn.some(([image]) => image === first?.canvas)) {
      fail('отрисовка объекта не использует закэшированный спрайт');
    }
    const rock = { x: 140, y: 140, r: 16, kind: 'rock', c: '#777d88', hp: 50, maxHp: 50 };
    const summerRock = r._getPropSprite(rock, game);
    const winterRock = r._getPropSprite(rock, { map: { season: 'winter' } });
    if (!summerRock || !winterRock || summerRock === winterRock) {
      fail('кэш камня не разделяет летний и зимний вид');
    }
    const weapon = { id: 'crossbow', color: '#c37bff', stats: { len: 39 } };
    const beforeWeapon = canvases.length;
    drawWeaponSprite(ctx, weapon, -20, 0, 40);
    const weaponCanvas = drawn.at(-1)?.[0];
    const afterFirstDraw = canvases.length;
    drawWeaponSprite(ctx, weapon, -20, 0, 40);
    if (afterFirstDraw !== beforeWeapon + 1 || canvases.length !== afterFirstDraw
      || !canvases.includes(weaponCanvas) || drawn.at(-1)?.[0] !== weaponCanvas) {
      fail('модель оружия повторно строится вместо использования кэша canvas');
    }
    const { WEAPONS } = await import(join(here, '..', 'src', 'weapons.js'));
    for (const [id, stats] of Object.entries(WEAPONS)) {
      const model = { id, color: '#b9c2cc', stats };
      const length = Math.max(20, stats.len * 0.78);
      drawWeaponSprite(ctx, model, -length / 2, 0, length);
    }
    console.log('ok   статичные объекты и все модели оружия используют кэш canvas');
  } finally {
    globalThis.document = previousDocument;
  }
}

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

// Подсказка лута не должна возвращаться в центр кадра с широкой плашкой.
{
  let path = [];
  const filledPaths = [];
  const textCalls = [];
  const ctx = {
    save() {}, restore() {}, beginPath() { path = []; }, closePath() {},
    moveTo(x, y) { path.push([x, y]); },
    arcTo(x1, y1, x2, y2) { path.push([x1, y1], [x2, y2]); },
    fill() {
      if (!path.length) return;
      const xs = path.map(([x]) => x), ys = path.map(([, y]) => y);
      filledPaths.push({ x: Math.min(...xs), y: Math.min(...ys),
        w: Math.max(...xs) - Math.min(...xs), h: Math.max(...ys) - Math.min(...ys) });
    },
    stroke() {}, fillRect() {},
    fillText(text, x, y) { textCalls.push({ text, x, y }); },
    measureText(text) { return { width: String(text).length * 7 }; },
  };
  const r = new Renderer({ getContext: () => ctx });
  r.vw = 1280;
  r.vh = 720;
  r._drawPickupHint(ctx, {
    player: { alive: true, x: 0, y: 0 }, chests: [], touchMode: false,
    _nearestLoot: () => ({ type: 'weapon', weapon: { name: 'РЫСЬ', color: '#7ef0a4' } }),
  });
  if (!textCalls.length || textCalls.some((call) => call.x > r.vw * 0.25)) {
    fail('подсказка подбора снова появилась в центре');
  }
  if (filledPaths.some((rect) => rect.w > 100 || rect.x > r.vw * 0.4)) {
    fail('подсказка подбора рисует широкую плашку');
  }
  console.log('ok   подсказка подбора не перекрывает центр экрана');
}

// Название зоны показано под миникартой; крупный полупрозрачный текст мира
// раньше попадал ровно в центр кадра и мешал бою.
if (typeof Renderer.prototype._drawZoneLabels === 'function') {
  fail('поверх игрового поля снова рисуются крупные названия зон');
}

// Подсказка-цель и строительный ghost не должны возвращать широкую заливку.
{
  let fills = 0;
  const ctx = {
    save() {}, restore() {}, beginPath() {}, moveTo() {}, lineTo() {}, stroke() {},
    fill() { fills++; }, fillRect() { fills++; },
    fillText() {}, measureText(text) { return { width: String(text).length * 7 }; },
  };
  const r = new Renderer({ getContext: () => ctx });
  r.vw = 1280;
  r.vh = 720;
  r.touchMode = false;
  r._drawLevelDash(ctx, {
    player: { buildMode: false, mats: 120, ammo: 120, weapon: { ammo: 12 },
      hp: 100, inStorm: false, items: { medkit: 0, shield: 0 }, shield: 100 },
    stats: { built: 0 }, time: 20,
  });
  r._drawGhost(ctx, { rect: { x: 100, y: 100, w: 56, h: 56 }, ok: true, piece: 'wall' });
  if (fills) fail('подсказка-цель или ghost снова рисует залитый прямоугольник');
  console.log('ok   подсказка-цель и ghost не закрывают поле залитыми прямоугольниками');
}

// Нижняя панель сохраняет индиго-палитру выбранного оружия.
{
  const fills = [];
  const texts = [];
  const ctx = new Proxy({
    fillRect(_x, _y, _w, _h) { fills.push(this.fillStyle); },
    fillText(text) { texts.push(String(text)); },
  }, { get(target, key) { return key in target ? target[key] : () => {}; },
    set(target, key, value) { target[key] = value; return true; } });
  const r = new Renderer({ getContext: () => ctx });
  r.vw = 1280;
  r.vh = 720;
  r._drawHotbar(ctx, { touchMode: false, player: {
    weapons: [null, null], slot: 0, picking: 'weapon', buildMode: false,
    buildPiece: 'wall', weapon: null, mats: 120, items: { medkit: 2, shield: 1 },
    useT: 0.75, useKind: 'medkit', reloading: false,
  } });
  if (!fills.includes('rgba(32,50,104,0.96)') || !fills.includes('rgba(24,38,80,0.96)')) {
    fail('нижняя панель потеряла индиго-цвет выбранного/пустого слота');
  }
  if (!texts.includes('АПТЕЧКИ · G') || !texts.includes('ЩИТЫ · H')) {
    fail('в панели не показаны клавиши ручного использования расходников');
  }
  if (!texts.some((text) => text.startsWith('ИСПОЛЬЗУЕТСЯ: АПТЕЧКА'))) {
    fail('не показан статус каста аптечки');
  }
  console.log('ok   нижняя панель показывает слоты, клавиши G/H и прогресс применения расходника');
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
