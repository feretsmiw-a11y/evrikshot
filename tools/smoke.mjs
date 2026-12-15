// Headless smoke test: stubs the DOM bits the game touches, then simulates a match.
// Детерминированный ПСЧ: smoke должен падать на настоящей регрессии, а не на
// случайной карте. Один и тот же seed — один и тот же прогон.
let __seed = 1337;
Math.random = () => {
  __seed = (__seed + 0x6d2b79f5) >>> 0;
  let t = __seed;
  t = Math.imul(t ^ (t >>> 15), t | 1);
  t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
  return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
};
globalThis.performance = globalThis.performance || { now: () => Date.now() };

// --- minimal canvas 2D stub -------------------------------------------------
function makeCtx() {
  const noop = () => {};
  const ctx = new Proxy({
    canvas: { width: 800, height: 600 },
    createLinearGradient: () => ({ addColorStop: noop }),
    createRadialGradient: () => ({ addColorStop: noop }),
    measureText: () => ({ width: 40 }),
    getImageData: () => ({ data: [] }),
    putImageData: noop,
    drawImage: noop,
    setLineDash: noop,
    save: noop,
    restore: noop,
    beginPath: noop,
    arc: noop,
    ellipse: noop,
    moveTo: noop,
    lineTo: noop,
    arcTo: noop,
    closePath: noop,
    fill: noop,
    stroke: noop,
    fillRect: noop,
    strokeRect: noop,
    clearRect: noop,
    rect: noop,
    translate: noop,
    rotate: noop,
    scale: noop,
    clip: noop,
    fillText: noop,
    strokeText: noop,
  }, {
    get(t, k) {
      if (k in t) return t[k];
      return () => {};
    },
    set(t, k, v) { t[k] = v; return true; },
  });
  return ctx;
}
const ctxStub = makeCtx();
globalThis.document = {
  createElement: () => ({
    getContext: () => ctxStub,
    width: 0, height: 0, style: {},
  }),
};
globalThis.window = { devicePixelRatio: 1, addEventListener: () => {}, innerWidth: 1600, innerHeight: 900 };

const { Game } = await import('../src/game.js');
const { Renderer } = await import('../src/render.js');

const { settings } = await import('../src/settings.js');

const game = new Game(null);
// Режим и сложность берём из тех же пресетов, что и настоящее меню.
game.applyConfig(settings.gameConfig());
game.begin();

// Fake input so the player does something.
const mouse = { x: 900, y: 450, down: false, right: false };
game.attachInput({
  mouse,
  down: (c) => c === 'KeyW' || c === 'KeyD',
  hit: () => false,
  up: () => false,
  clear: () => {},
});

const renderer = new Renderer({ getContext: () => ctxStub, style: {}, width: 0, height: 0, addEventListener() {} });
renderer.vw = 1600; renderer.vh = 900;

let errors = 0;
const STEP = 1 / 60;
const frames = 60 * 240; // 4 minutes of game time
const t0 = Date.now();
let lastLog = 0;
for (let i = 0; i < frames; i++) {
  try {
    if (game.state === 'playing') {
      mouse.down = i % 40 < 12;
      mouse.x = 800 + Math.cos(i * 0.02) * 300;
      mouse.y = 450 + Math.sin(i * 0.02) * 200;
      game.update(STEP);
    }
    if (i % 4 === 0) renderer.draw(game, STEP);
  } catch (e) {
    errors++;
    console.error('FRAME ERROR at', i, 'state', game.state, e.stack);
    if (errors > 3) break;
  }
  const sec = i / 60;
  if (sec - lastLog >= 15) {
    lastLog = sec;
    const p = game.player;
    console.log(
      `t=${sec.toFixed(0)}s alive=${game.aliveCount} state=${game.state} hp=${p.hp.toFixed(0)} sh=${p.shield.toFixed(0)} mats=${p.mats} wpn=${p.weapon ? p.weapon.id + '/' + p.weapon.rarity : '-'} ammo=${p.weapon ? p.weapon.ammo : '-'} kills=${p.kills} builds=${game.builds.list.length} loot=${game.loot.length} bullets=${game.bullets.list.length} particles=${game.particles.active.length} storm=${game.storm.phase}/${game.storm.state} r=${game.storm.r.toFixed(0)}`,
    );
  }
  if (game.state === 'won' || game.state === 'dead') {
    console.log('MATCH OVER:', game.state, JSON.stringify(game.result), 'after', (i / 60).toFixed(1), 's');
    break;
  }
}
console.log('Total wall-clock ms:', Date.now() - t0, 'errors:', errors);
if (errors) process.exit(1);

// Shared-оружие и предметы должны действительно работать в игровом цикле.
{
  const { GUN_IDS, ITEMS, makeWeapon } = await import('../src/weapons.js');
  const itemGame = new Game(null);
  itemGame.begin();
  const p = itemGame.player;
  let itemErrors = 0;
  const checkItem = (ok, label) => {
    if (!ok) { itemErrors++; console.error(`FAIL предметы: ${label}`); }
    else console.log(`ok предметы: ${label}`);
  };
  for (const id of ['marksman', 'crossbow']) {
    const weapon = makeWeapon(id, 'common');
    checkItem(GUN_IDS.includes(id) && weapon.id === id && weapon.magSize > 0,
      `${id}: создание оружия и магазин`);
  }
  p.hp = 10;
  const medkit = itemGame._makeGroundItem(p.x, p.y, { type: 'item', id: 'medkit' });
  checkItem(itemGame._pickupLoot(p, medkit) && p.hp === 10 && p.items.medkit === 1,
    'аптечка сохраняется в инвентаре, не лечит при подборе');
  p.items.medkit = ITEMS.medkit.maxStack;
  const extraMedkit = itemGame._makeGroundItem(p.x, p.y, { type: 'item', id: 'medkit' });
  checkItem(!itemGame._pickupLoot(p, extraMedkit) && !extraMedkit.taken,
    'стопка аптечек ограничена общими данными');
  p.items.medkit = 1;
  p.shield = 0;
  const shield = itemGame._makeGroundItem(p.x, p.y, { type: 'item', id: 'shield' });
  checkItem(itemGame._pickupLoot(p, shield) && p.shield === 0 && p.items.shield === 1,
    'щит сохраняется в инвентаре, не применяется при подборе');
  p.ammo = 0;
  const ammo = itemGame._makeGroundItem(p.x, p.y, { type: 'ammo', id: 'ammo' });
  checkItem(itemGame._pickupLoot(p, ammo) && p.ammo === ITEMS.ammo.amount,
    'патроны пополняют резерв на общее количество');
  p.adrenalineT = 0;
  const adrenaline = itemGame._makeGroundItem(p.x, p.y, { type: 'item', id: 'adrenaline' });
  checkItem(itemGame._pickupLoot(p, adrenaline) && p.adrenalineT === ITEMS.adrenaline.duration,
    'адреналин активирует ускорение');

  const pressedKeys = new Set();
  let movingRight = true;
  const input = {
    mouse: { x: 900, y: 450, down: false, right: false },
    down: (key) => movingRight && key === 'KeyD',
    hit: (key) => pressedKeys.delete(key), up: () => false, clear: () => {},
  };
  itemGame.attachInput(input);
  const start = { x: p.x, y: p.y };
  p.vx = p.vy = 0;
  p.adrenalineT = 0;
  itemGame._updatePlayer(STEP);
  const normalVx = p.vx;
  p.x = start.x; p.y = start.y; p.vx = p.vy = 0;
  p.adrenalineT = ITEMS.adrenaline.duration;
  itemGame._updatePlayer(STEP);
  checkItem(p.vx > normalVx, 'ускорение меняет фактическую скорость движения');
  p.adrenalineT = STEP / 2;
  itemGame.update(STEP);
  checkItem(p.adrenalineT === 0, 'эффект адреналина завершается по таймеру');

  movingRight = false;
  pressedKeys.add('KeyG');
  itemGame._updatePlayer(STEP);
  checkItem(p.useKind === 'medkit' && p.useT === ITEMS.medkit.useDuration && p.hp === 10,
    'G запускает аптечку с общей длительностью каста');
  input.mouse.down = true;
  itemGame._updatePlayer(STEP);
  input.mouse.down = false;
  checkItem(p.useT === 0 && p.items.medkit === 1 && p.hp === 10,
    'выстрел отменяет каст, не расходуя аптечку');
  pressedKeys.add('KeyG');
  itemGame._updatePlayer(STEP);
  for (let i = 0; i < Math.ceil(ITEMS.medkit.useDuration / STEP) + 1; i++) itemGame._updatePlayer(STEP);
  checkItem(p.hp === 10 + ITEMS.medkit.useAmount && p.items.medkit === 0,
    'аптечка лечит на общее значение после завершения каста');

  pressedKeys.add('KeyH');
  itemGame._updatePlayer(STEP);
  for (let i = 0; i < Math.ceil(ITEMS.shield.useDuration / STEP) + 1; i++) itemGame._updatePlayer(STEP);
  checkItem(p.shield === ITEMS.shield.useAmount && p.items.shield === 0,
    'щит расходуется по H после завершения каста');

  itemGame.loot.push(medkit, shield, ammo, adrenaline);
  try { renderer.draw(itemGame, STEP); }
  catch (err) { itemErrors++; console.error('FAIL предметы: отрисовка', err.stack); }
  if (itemErrors) process.exit(1);
}

// --- режимы и сложность: спавн и шторм должны отличаться -------------------
const combos = [
  ['classic', 'normal', 30],
  ['blitz', 'hard', 24],
  ['build', 'easy', 26],
  ['practice', 'normal', 10],
];
let bad = 0;
for (const [mode, diff, expected] of combos) {
  game.applyConfig({ ...settings.gameConfig(), mode, difficulty: diff });
  game.modePreset = (await import('../src/settings.js')).MODES[mode];
  game.difficultyPreset = (await import('../src/settings.js')).DIFFICULTIES[diff];
  game.begin();
  const ok = game.players.length === expected && game.mode === mode && game.difficulty === diff;
  if (!ok) { bad++; console.error(`FAIL режим ${mode}/${diff}: игроков ${game.players.length}, ждали ${expected}`); }
  // 20 секунд матча без исключений
  for (let i = 0; i < 60 * 20; i++) game.update(STEP);
  if (mode === 'practice' && game.storm.state !== 'wait') {
    bad++; console.error('FAIL тренировка: шторм начал сжиматься');
  }
  console.log(`режим ${mode}/${diff}: ${game.players.length} бойцов, шторм ${game.storm.state}, живых ${game.aliveCount}`);
}
if (bad) process.exit(1);
console.log('режимы и сложности — в порядке');

// ---------------------------------------------------------------- карты 2.3.0
// Зима и метель должны реально менять сезон карты, а не только подпись в меню.
{
  const { MAPS, SEASONS, settings: st } = await import('../src/settings.js');
  const ids = Object.keys(MAPS);
  if (ids.length < 2) { console.error('FAIL: в gamedata.json нет карт'); process.exit(1); }
  if (!MAPS.winter || MAPS.winter.season !== 'winter') { console.error('FAIL: нет зимней карты'); process.exit(1); }
  if (!SEASONS[MAPS.winter.season]) { console.error('FAIL: у зимней карты нет сезона'); process.exit(1); }
  for (const id of ids) {
    st.values.map = id;
    game.applyConfig(st.gameConfig());
    game.begin();
    if (game.map.season !== MAPS[id].season) {
      console.error(`FAIL: карта ${id} — сезон ${game.map.season}, ждали ${MAPS[id].season}`);
      process.exit(1);
    }
    if (MAPS[id].season !== 'summer' && !game.map.ice) { console.error(`FAIL: ${id} — нет льда`); process.exit(1); }
    if (MAPS[id].season !== 'summer' && !game.props.some((p) => p.snow)) {
      console.error(`FAIL: ${id} — деревья без снега`); process.exit(1);
    }
    // 15 секунд матча на зимней карте: ошибок нет, боты двигаются
    const bots = game.players.filter((p) => p.isBot);
    const before = bots.map((b) => ({ x: b.x, y: b.y }));
    for (let i = 0; i < 60 * 15; i++) game.update(STEP);
    const moved = bots.filter((b, i) => Math.hypot(b.x - before[i].x, b.y - before[i].y) > 40).length;
    if (moved < Math.max(1, Math.floor(bots.length * 0.5))) {
      console.error(`FAIL: карта ${id} — двигались только ${moved} из ${bots.length} ботов`);
      process.exit(1);
    }
    console.log(`карта ${id}: сезон ${game.map.season}, двигались ${moved}/${bots.length} ботов`);
  }
  st.values.map = 'green';
}

// ------------------------------------------------- боты не застревают у стены
// Раньше бот тыкался в кирпич и стоял. Проверяем два сценария — вход в проём
// и обход глухой стены. Геометрию строим сами: на случайной карте сценарий
// мог выродиться (дверь рядом со стартом, соседний дом вплотную) и тест
// «плавал» от запуска к запуску, хотя ИИ был в порядке.
{
  const house = {
    x: 1200, y: 1200, w: 220, h: 160, hasWalls: true,
    doors: [{ side: 'top', pos: 0.5 }, { side: 'left', pos: 0.5 }],
  };
  const saved = {
    walls: game.buildingWalls,
    chests: game.chests,
    props: game.props,
    navCache: game._navCache,
    navVersion: game._navCacheVersion,
  };
  // Полигон: только этот дом. Сундуки и деревья убираем — проверяем навигацию,
  // а не расстановку карты; декорации вернём в конце.
  const chests = game.chests;
  game.chests = [];
  game.props = [];
  game.buildingWalls = [];
  game._makeBuildingWalls(house);
  game._navCache = null;
  game._navCacheVersion = -1;

  const bot = game.players.find((p) => p.isBot);
  // остальные бойцы не должны толкать испытуемого
  const others = game.players.filter((p) => p !== bot);
  const savedPos = others.map((p) => ({ p, x: p.x, y: p.y, alive: p.alive }));
  for (const o of others) { o.x = -5000; o.y = -5000; o.alive = false; }
  bot.alive = true;
  bot.hp = bot.maxHp;

  const step = (goal, frames) => {
    const start = { x: bot.x, y: bot.y };
    let stuck = 0;
    let last = { x: bot.x, y: bot.y };
    for (let i = 0; i < frames; i++) {
      // изолируем навигацию: без полного game.update(), иначе бот успевает
      // передумать (лут, шторм, соседи) и проверка становится случайной
      game.time += STEP;
      game.builds.now = game.time;
      bot.ai.mode = 'roam';
      bot.ai.enemy = null;
      bot.ai.target = goal;
      // иначе бот уходит за лутом и наша цель игнорируется
      bot.ai.lootTarget = null;
      bot.ai.retreatTo = null;
      bot.ai.healTarget = null;
      game._botAct(bot, STEP);
      if (i % 30 === 29) {
        if (Math.hypot(bot.x - last.x, bot.y - last.y) < 8) stuck++;
        last = { x: bot.x, y: bot.y };
      }
    }
    return { stuck, travelled: Math.hypot(bot.x - start.x, bot.y - start.y) };
  };

  const doorX = house.x + house.w * 0.5;
  // 1) проём: бот снаружи, цель — внутри, напротив двери
  bot.x = doorX;
  bot.y = house.y - 70;
  bot.vx = bot.vy = 0;
  bot.ai.stuckT = 0;
  const inside = step({ x: doorX, y: house.y + 55 }, 60 * 6);
  const entered = bot.y > house.y + 20;
  console.log(`проём: вошёл ${entered ? 'да' : 'нет'}, сместился на ${inside.travelled.toFixed(0)} px,`
    + ` «стоял» ${inside.stuck} проверок`);
  if (!entered) { console.error('FAIL: бот не прошёл в проём дома'); process.exit(1); }

  // 2) обход: бот стоит у глухой нижней стены, цель — прямо за домом
  const startB = { x: house.x + house.w * 0.5, y: house.y + house.h + 70 };
  const goalB = { x: startB.x, y: house.y - 70 };
  bot.x = startB.x;
  bot.y = startB.y;
  bot.vx = bot.vy = 0;
  bot.ai.stuckT = 0;
  bot.ai.nav = null;
  const before = Math.hypot(bot.x - goalB.x, bot.y - goalB.y);
  const around = step(goalB, 60 * 12);
  const after = Math.hypot(bot.x - goalB.x, bot.y - goalB.y);
  console.log(`обход стены: сместился на ${around.travelled.toFixed(0)} px,`
    + ` к цели ближе на ${(before - after).toFixed(0)} px, «стоял» ${around.stuck} проверок`);
  if (around.travelled < 120 || before - after < 100) {
    console.error('FAIL: бот застрял у стены'); process.exit(1);
  }

  // возвращаем полигон карты
  for (const s of savedPos) { s.p.x = s.x; s.p.y = s.y; s.p.alive = s.alive; }
  game.buildingWalls = saved.walls;
  game.chests = saved.chests.length ? saved.chests : chests;
  game.props = saved.props;
  game._navCache = saved.navCache;
  game._navCacheVersion = saved.navVersion;
}
console.log('карты и навигация ботов — в порядке');
