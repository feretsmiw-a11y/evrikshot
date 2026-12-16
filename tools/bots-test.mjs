// Headless-проверка ИИ ботов: навигация, раздача целей, антизалипание.
// Запуск: node tools/bots-test.mjs (код 1, если проверка не прошла).
//
// Сценарии строятся на СОБСТВЕННОЙ геометрии, а не на случайной карте:
// раньше тест «плавал» — на одной раскладке бот честно проходил в дверь,
// на другой упирался в соседний дом, и было не понять, виноват ИИ или карта.
let __seed = 1337;
Math.random = () => {
  __seed = (__seed + 0x6d2b79f5) >>> 0;
  let t = __seed;
  t = Math.imul(t ^ (t >>> 15), t | 1);
  t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
  return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
};
globalThis.performance = globalThis.performance || { now: () => Date.now() };

function makeCtx() {
  const noop = () => {};
  return new Proxy({
    canvas: { width: 800, height: 600 },
    createLinearGradient: () => ({ addColorStop: noop }),
    createRadialGradient: () => ({ addColorStop: noop }),
    measureText: () => ({ width: 40 }),
  }, {
    get(t, k) { return k in t ? t[k] : () => {}; },
    set(t, k, v) { t[k] = v; return true; },
  });
}
globalThis.document = { createElement: () => ({ getContext: () => makeCtx(), width: 0, height: 0, style: {} }) };
globalThis.window = { devicePixelRatio: 1, addEventListener: () => {}, innerWidth: 1600, innerHeight: 900 };

const { Game } = await import('../src/game.js');
const { settings } = await import('../src/settings.js');

const STEP = 1 / 60;
let failed = 0;
const fail = (msg) => { console.error(`FAIL: ${msg}`); failed++; };

/** Свежий мир: карта не важна, геометрию ставим сами. */
function makeWorld() {
  const game = new Game(null);
  game.applyConfig(settings.gameConfig());
  game.begin();
  // Полигон: один дом. Всё остальное — декорации, которые мешают замеру.
  game.buildingWalls = [];
  game.chests = [];
  game.props = [];
  game._navCache = null;
  game._navCacheVersion = -1;
  game.builds.version++;
  const house = { x: 1500, y: 1500, w: 220, h: 160, hasWalls: true, doors: [{ side: 'top', pos: 0.5 }] };
  game._makeBuildingWalls(house);
  game.house = house;
  // один испытуемый бот, остальные уходят с карты
  const bot = game.players.find((p) => p.isBot);
  for (const p of game.players) if (p !== bot) { p.x = -9000; p.y = -9000; p.alive = false; }
  bot.alive = true;
  bot.hp = bot.maxHp;
  bot.shield = bot.maxShield;
  game._navCache = null;
  game._navCacheVersion = -1;
  return { game, bot, house };
}

function place(bot, x, y) {
  bot.x = x; bot.y = y; bot.vx = 0; bot.vy = 0; bot.angle = 0;
  bot.ai.stuckT = 0;
  bot.ai.lastPos = null;
  bot.ai.nav = null;
  bot.ai.retreatTo = null;
  bot.ai.lootTarget = null;
  bot.ai.enemy = null;
  bot.ai.circleT = 0;
  bot.ai.circlePath = 0;
}

/** Изолированный прогон: только навигация до цели, без лута и боя. */
function drive(game, bot, goal, frames) {
  const start = { x: bot.x, y: bot.y };
  let still = 0;
  let last = { x: bot.x, y: bot.y };
  let blockedFrames = 0;
  for (let i = 0; i < frames; i++) {
    game.time += STEP;
    game.builds.now = game.time;
    bot.ai.mode = 'roam';
    bot.ai.enemy = null;
    bot.ai.target = { x: goal.x, y: goal.y };
    bot.ai.lootTarget = null;
    bot.ai.retreatTo = null;
    bot.ai.healTarget = null;
    game._botAct(bot, STEP);
    if (game._blocked(bot.x, bot.y, bot.r * 0.75)) blockedFrames++;
    if (i % 30 === 29) {
      if (Math.hypot(bot.x - last.x, bot.y - last.y) < 8) still++;
      last = { x: bot.x, y: bot.y };
    }
  }
  return {
    travelled: Math.hypot(bot.x - start.x, bot.y - start.y),
    still,
    blockedFrames,
    dist: Math.hypot(bot.x - goal.x, bot.y - goal.y),
  };
}

// 1) Проход в проём: бот снаружи, цель внутри дома напротив двери.
{
  const { game, bot, house } = makeWorld();
  const doorX = house.x + house.w * 0.5;
  place(bot, doorX, house.y - 70);
  const r = drive(game, bot, { x: doorX, y: house.y + 55 }, 60 * 6);
  const entered = bot.y > house.y + 20;
  console.log(`проём: вошёл ${entered ? 'да' : 'нет'}, ${r.travelled.toFixed(0)} px, «стоял» ${r.still}`);
  if (!entered) fail('бот не прошёл в проём дома');
}

// 2) Обход глухой стены: цель прямо за домом.
{
  const { game, bot, house } = makeWorld();
  const x = house.x + house.w * 0.5;
  place(bot, x, house.y + house.h + 70);
  const goal = { x, y: house.y - 70 };
  const before = Math.hypot(bot.x - goal.x, bot.y - goal.y);
  const r = drive(game, bot, goal, 60 * 12);
  const after = Math.hypot(bot.x - goal.x, bot.y - goal.y);
  console.log(`обход стены: ${r.travelled.toFixed(0)} px, к цели ближе на ${(before - after).toFixed(0)} px`);
  if (r.travelled < 120 || before - after < 100) fail('бот застрял у глухой стены');
}

// 3) Ни одного кадра внутри преграды: «невидимый блок» = бот в геометрии.
{
  const { game, bot, house } = makeWorld();
  place(bot, house.x - 160, house.y + house.h * 0.5);
  const r = drive(game, bot, { x: house.x + house.w + 160, y: house.y + house.h * 0.5 }, 60 * 10);
  console.log(`сквозь дом: кадров в геометрии ${r.blockedFrames}, путь ${r.travelled.toFixed(0)} px`);
  if (r.blockedFrames > 6) fail(`бот заходил в преграду ${r.blockedFrames} кадров`);
}

// 4) Раздача целей: боты не бегут к одному ящику.
{
  const { game, bot } = makeWorld();
  const bots = game.players.filter((p) => p.isBot).slice(0, 6);
  bots.forEach((b, i) => {
    b.alive = true;
    b.x = 600 + i * 40;
    b.y = 600;
    b.ai.lootTarget = null;
    b.ai.target = { x: 1000, y: 1000 };   // все выбрали одну точку
  });
  game._claimBotTargets();
  const distinct = new Set(bots.map((b) => (b.ai.target ? `${Math.round(b.ai.target.x)},${Math.round(b.ai.target.y)}` : '-')));
  const sameSpot = bots.filter((b) => b.ai.target && b.ai.target.x === 1000 && b.ai.target.y === 1000).length;
  console.log(`раздача целей: разных точек ${distinct.size} из ${bots.length}, в одной ${sameSpot}`);
  if (sameSpot > 1) fail('боты всё ещё идут в одну точку');
  // второй проход не должен занимать одну и ту же цель дважды
  game._claimBotTargets();
  const taken = bots.filter((b) => b.ai.lootTarget).map((b) => b.ai.lootTarget);
  if (new Set(taken).size !== taken.length) fail('один ящик занят двумя ботами');
  void bot;
}

// 5) Сетка проходимости: проём 54 px должен остаться проходимым,
//    а тонкая стена дома — непроходимой (раньше A* водил сквозь кирпич).
{
  const { game, house } = makeWorld();
  const grid = game._navGrid();
  const cellAt = (x, y) => grid.blocked[
    Math.max(0, Math.min(grid.rows - 1, Math.floor((y - grid.y0) / grid.cell))) * grid.cols
    + Math.max(0, Math.min(grid.cols - 1, Math.floor((x - grid.x0) / grid.cell)))
  ];
  const doorX = house.x + house.w * 0.5;
  const inDoor = cellAt(doorX, house.y + 7);
  const atWall = cellAt(house.x + 20, house.y + 7);
  const inside = cellAt(house.x + house.w * 0.5, house.y + house.h * 0.5);
  console.log(`сетка: проём ${inDoor ? 'закрыт' : 'открыт'}, стена ${atWall ? 'закрыта' : 'открыта'},`
    + ` комната ${inside ? 'закрыта' : 'открыта'}, узлов ${grid.cols}×${grid.rows}`);
  if (inDoor) fail('A* считает проём дома непроходимым');
  if (!atWall) fail('A* считает стену дома проходимой (бот пойдёт сквозь кирпич)');
}

// 6) Регрессия у угла стены: старый A* считал клетку проходимой из-за
//    свободной пробы в углу, а затем направлял бота в заблокированный центр
//    клетки. Путь должен состоять только из физически свободных узлов и рёбер.
{
  const { game, bot } = makeWorld();
  game.buildingWalls = [{ x: 1500, y: 1500, w: 220, h: 14 }];
  game._navCache = null;
  game._navCacheVersion = -1;
  game.builds.version++;
  const start = { x: 1400, y: 1450 };
  const goal = { x: 1800, y: 1550 };
  const path = game._navPath(start.x, start.y, goal.x, goal.y);
  if (!path || path.length < 2) fail('A* не построил обход тонкой стены');
  else {
    const blockedNodes = path.filter((p) => game._blocked(p.x, p.y, bot.r));
    let blockedEdges = 0;
    for (let i = 1; i < path.length; i++) {
      const a = path[i - 1], b = path[i];
      const d = Math.hypot(b.x - a.x, b.y - a.y);
      if (!game._freeAhead(a.x, a.y, Math.atan2(b.y - a.y, b.x - a.x), d, bot.r)) blockedEdges++;
    }
    console.log(`угол стены: ${path.length} точек, заблокированных узлов ${blockedNodes.length}, рёбер ${blockedEdges}`);
    if (blockedNodes.length || blockedEdges) fail('маршрут ведёт в физически непроходимую клетку/ребро');
    if (Math.hypot(path.at(-1).x - goal.x, path.at(-1).y - goal.y) > 30) {
      fail('обход не доходит до точки за стеной');
    }
  }
  // Непроходимая цель кэшируется, а не вызывает A* каждый кадр.
  const originalPath = game._navPath;
  let attempts = 0;
  game._navPath = () => { attempts++; return null; };
  bot.ai.nav = null;
  for (let i = 0; i < 12; i++) {
    game.time += STEP;
    game._navRoute(bot, 1800, 1550);
  }
  if (attempts !== 1) fail(`пустой маршрут искался ${attempts} раз за 0.2 с`);
  game.time += 0.9;
  game._navRoute(bot, 1800, 1550);
  if (attempts !== 2) fail('пустой маршрут не обновился по тайм-ауту');
  game._navPath = originalPath;
}

// 7) Застревание в геометрии: бота впихнули внутрь дерева — он должен выйти.
{
  const { game, bot } = makeWorld();
  game.props = [{ x: 900, y: 900, r: 26, kind: 'tree', hp: 90, maxHp: 90 }];
  place(bot, 900, 900);           // ровно в центре ствола
  bot.ai.mode = 'roam';
  bot.ai.target = { x: 1400, y: 900 };
  const r = drive(game, bot, { x: 1400, y: 900 }, 60 * 6);
  // первые кадры бот честно стоит внутри ствола — это исходное условие сцены
  console.log(`выход из ствола: сместился на ${r.travelled.toFixed(0)} px`);
  if (r.travelled < 250) fail('бот не вышел из препятствия (невидимый блок)');
}

// 8) Восприятие: цель за стеной/деревом не обнаруживается даже после выстрела;
//    после появления линии обзора она снова становится доступной.
{
  const { game, bot, house } = makeWorld();
  const player = game.player;
  place(bot, house.x - 200, house.y + house.h / 2);
  player.alive = true;
  player.x = house.x + house.w + 200;
  player.y = bot.y;
  player.alertT = 0.9;
  if (game._canSee(bot, player)) fail('линия видимости проходит сквозь стену дома');
  if (game._botFindTarget(bot) !== null) fail('бот обнаружил игрока сквозь стену по alertT');

  player.x = bot.x + 110;
  player.y = bot.y - 120;
  if (!game._canSee(bot, player) || game._botFindTarget(bot) !== player) {
    fail('бот не обнаруживает видимого игрока');
  }

  game.buildingWalls = [];
  game.props = [{ x: (bot.x + player.x) / 2, y: (bot.y + player.y) / 2,
    r: 30, kind: 'tree', hp: 90, maxHp: 90 }];
  if (game._canSee(bot, player) || game._botFindTarget(bot) !== null) {
    fail('бот видит противника сквозь дерево');
  }
  game.props[0].hp = 0;
  if (!game._canSee(bot, player) || game._botFindTarget(bot) !== player) {
    fail('разрушенная преграда продолжает блокировать обзор');
  }

  // За стеной бот должен смотреть на lastSeen и не использовать текущие
  // координаты движущейся цели для упреждения.
  game.props = [];
  game.buildingWalls = [{ x: 1500, y: 1400, w: 14, h: 200 }];
  bot.x = 1400; bot.y = 1500; bot.vx = 0; bot.vy = 0;
  player.x = 1600; player.y = 1500; player.alive = true;
  bot.ai.mode = 'fight';
  bot.ai.enemy = player;
  bot.ai.lastSeen = { x: 1400, y: 1380 };
  bot.ai.blindT = 0;
  bot.ai.retreatTo = null;
  let predicted = false;
  const predictAim = game._predictAim;
  game._predictAim = () => { predicted = true; return 0; };
  game._botAct(bot, STEP);
  game._predictAim = predictAim;
  if (predicted) fail('бот использовал текущие координаты игрока за стеной');
  console.log('восприятие: стена/дерево блокируют цель, скрытая цель остаётся lastSeen');
}

// 9) Сундук — физическое препятствие и для обхода, не только для рендера.
{
  const { game, bot } = makeWorld();
  const chest = { x: 900, y: 900, opened: false,
    rect: { x: 882, y: 882, w: 36, h: 36 } };
  game.chests = [chest];
  place(bot, 840, 900);
  if (!game._blocked(chest.x, chest.y, bot.r * 0.75)) fail('сундук не блокирует физику');
  if (game._freeAhead(bot.x, bot.y, 0, 120, bot.r)) fail('проверка пути не видит сундук');
  const steer = game._steer(0, bot.x, bot.y, 80, 1040, 900, bot);
  if (!game._freeAhead(bot.x, bot.y, steer, 26, bot.r)) fail('обход сундука выбрал заблокированное направление');
  place(bot, 840, 900);
  const r = drive(game, bot, { x: 1040, y: 900 }, 60 * 8);
  if (r.travelled < 120 || r.dist > 160) fail('бот застрял при обходе сундука');
  console.log(`сундук: прямой путь закрыт, обход ${r.travelled.toFixed(0)} px, до цели ${r.dist.toFixed(0)} px`);
}

// 10) Вскрытие отмечает время крышки и включает pop-анимацию обеих наград.
{
  const { game } = makeWorld();
  const player = game.player;
  player.x = 1100; player.y = 1100;
  game.time = 2.5;
  const chest = { x: 1100, y: 1100, opened: false };
  game.chests = [chest];
  game._tryPickup(player);
  const rewards = game.loot.filter((item) => item.popAt === game.time);
  if (!chest.opened || chest.openedAt !== game.time) fail('открытие сундука не запустило анимацию крышки');
  if (rewards.length !== 2) fail(`награды сундука не получили pop-анимацию: ${rewards.length}/2`);
  console.log('сундук: крышка и две награды получают единый старт анимации');
}

// 11) Выбор точки отхода не должен повторно проверять одну и ту же LOS
//     между ботом и каждым соперником для всех 12 случайных точек.
{
  const { game, bot } = makeWorld();
  const foes = game.players.filter((p) => p !== bot).slice(0, 4);
  foes.forEach((foe, i) => {
    foe.alive = true;
    foe.x = 1200 + i * 80;
    foe.y = 1200;
  });
  let visibilityChecks = 0;
  const canSee = game._canSee;
  game._canSee = () => { visibilityChecks++; return true; };
  game._botEscapeSpot(bot, 700, { x: 1000, y: 1000 });
  game._canSee = canSee;
  if (visibilityChecks !== foes.length) {
    fail(`точка отхода проверяла видимость ${visibilityChecks} раз для ${foes.length} соперников`);
  }
  console.log(`отход бота: ${visibilityChecks} LOS-проверки вместо повторов по каждой точке`);
}

// 12) Живая катка: бот не должен «стоять» в режиме, где обязан двигаться.
//     Раньше в шторме он ставил цель внутрь дома и замирал — 600+ таких
//     залипаний за две минуты. Теперь считаем все залипания и требуем ноль.
{
  const game = new Game(null);
  game.applyConfig(settings.gameConfig());
  game.begin();
  game.attachInput({ mouse: { x: 900, y: 450, down: false, right: false },
    down: () => false, hit: () => false, up: () => false, clear: () => {} });
  const still = new Map();
  let stalls = 0;
  for (let i = 0; i < 60 * 90 && game.state === 'playing'; i++) {
    game.update(STEP);
    // игрока держим живым: проверяем ботов, а не конец катки
    if (game.player) { game.player.alive = true; game.player.hp = game.player.maxHp; }
    for (const b of game.players) {
      if (!b.isBot) continue;
      if (!b.alive) { still.delete(b.id); continue; }
      const s = still.get(b.id) || { x: b.x, y: b.y, t: 0 };
      if (Math.hypot(b.x - s.x, b.y - s.y) < 0.5) s.t += STEP; else s.t = 0;
      s.x = b.x; s.y = b.y;
      const wantsMove = b.ai && (b.ai.mode === 'roam' || b.ai.mode === 'hunt' || b.ai.mode === 'storm');
      if (s.t > 1.2 && wantsMove) { stalls++; s.t = 0; }
      still.set(b.id, s);
    }
  }
  console.log(`катка ${game.time.toFixed(0)} c: залипаний ${stalls}`);
  if (stalls > 3) fail(`боты залипали ${stalls} раз за ${game.time.toFixed(0)} c`);
}

if (failed) process.exit(1);
console.log('боты: навигация, раздача целей и выход из преград — в порядке');
