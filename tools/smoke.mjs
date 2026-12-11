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
