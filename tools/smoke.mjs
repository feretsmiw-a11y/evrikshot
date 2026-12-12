// Headless smoke test: stubs the DOM bits the game touches, then simulates a match.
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
// Игрок за стеной дома, бот снаружи: раньше он тыкался в кирпич и стоял.
{
  const wall = game.buildingWalls[0];
  if (wall) {
    const bot = game.players.find((p) => p.isBot);
    bot.x = wall.x + wall.w / 2;
    bot.y = wall.y - 120;                   // снаружи, над стеной
    bot.ai.mode = 'roam';
    bot.ai.enemy = null;
    bot.ai.target = null;
    const start = { x: bot.x, y: bot.y };
    // цель — по другую сторону стены
    const goal = { x: wall.x + wall.w / 2, y: wall.y + wall.h + 90 };
    let stuckFrames = 0;
    let lastPos = { x: bot.x, y: bot.y };
    for (let i = 0; i < 60 * 12; i++) {
      bot.ai.target = goal;
      game._botAct(bot, STEP);
      game.update(STEP);
      if (i % 30 === 29) {
        if (Math.hypot(bot.x - lastPos.x, bot.y - lastPos.y) < 8) stuckFrames++;
        lastPos = { x: bot.x, y: bot.y };
      }
    }
    const reached = bot.y > wall.y + wall.h - 10;
    const travelled = Math.hypot(bot.x - start.x, bot.y - start.y);
    console.log(`обход стены: сместился на ${travelled.toFixed(0)} px, за стеной ${reached ? 'да' : 'нет'},`
      + ` «стоял» ${stuckFrames} проверок`);
    if (travelled < 60 && stuckFrames > 6) { console.error('FAIL: бот застрял у стены'); process.exit(1); }
  }
}
console.log('карты и навигация ботов — в порядке');
