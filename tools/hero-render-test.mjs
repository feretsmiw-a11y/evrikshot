// Check that the battle atlas turns with aim, animates its walk frames, and
// keeps weapon aim independent of travel direction (including backpedalling).
import assert from 'node:assert/strict';

globalThis.window = globalThis.window || {
  devicePixelRatio: 1,
  innerWidth: 1280,
  innerHeight: 720,
  addEventListener() {},
};

const createdCanvases = [];
class FakeContext {
  constructor(record = false) {
    this.record = record;
    this.rotations = [];
    this.translations = [];
    this.scales = [];
    this.images = [];
  }
  createRadialGradient() { return { addColorStop() {} }; }
  beginPath() {}
  closePath() {}
  moveTo() {}
  lineTo() {}
  quadraticCurveTo() {}
  arc() {}
  arcTo() {}
  fillRect() {}
  fill() {}
  stroke() {}
  save() {}
  restore() {}
  scale(x, y) { if (this.record) this.scales.push([x, y]); }
  setLineDash() {}
  drawImage(...args) { if (this.record) this.images.push(args); }
  rotate(angle) { if (this.record) this.rotations.push(angle); }
  translate(x, y) { if (this.record) this.translations.push([x, y]); }
}
class FakeCanvas {
  constructor() {
    this.width = 0;
    this.height = 0;
    this.context = new FakeContext();
    createdCanvases.push(this);
  }
  getContext() { return this.context; }
}
globalThis.document = { createElement: (tag) => {
  assert.equal(tag, 'canvas');
  return new FakeCanvas();
} };

const { Game } = await import('../src/game.js');
const { Renderer } = await import('../src/render.js');
const { makeWeapon } = await import('../src/weapons.js');
const { BATTLE_HERO } = await import('../src/skins.js');
const game = new Game(null);
const player = game.player;
assert.ok(player, 'game has a player');
game.players = [player];
game.player = player;
Object.assign(player, {
  alive: true,
  angle: 0,
  weapon: null,
  walking: false,
  moving: false,
  dashT: 0,
  buildMode: false,
  picking: 'weapon',
  hurtT: 0,
  adrenalineT: 0,
  inStorm: false,
});
const context = new FakeContext(true);
const renderer = Object.create(Renderer.prototype);
renderer.renderAlpha = 1;
const view = { x: 0, y: 0, w: 4000, h: 4000 };

for (let i = 0; i < 8; i++) {
  const angle = i * Math.PI / 4;
  player.angle = angle;
  context.rotations.length = 0;
  context.translations.length = 0;
  context.images.length = 0;
  renderer._drawPlayers(context, game, view);

  assert.equal(context.rotations.length, 1, `body uses one aim rotation at direction ${i}`);
  assert.ok(Math.abs(context.rotations[0] - (angle + Math.PI / 2)) < 1e-9,
    `body faces the aim angle at direction ${i}`);
  assert.deepEqual(context.translations[0], [player.x, player.y],
    `idle body remains centred on the collision in direction ${i}`);
  assert.deepEqual(context.translations[1], [3, 13], `shadow stays under the centered actor in direction ${i}`);

  const bodyDraw = context.images.find((args) => args.length === 9
    && createdCanvases.includes(args[0]) && args[3] === BATTLE_HERO.cols && args[4] === BATTLE_HERO.rows);
  assert.ok(bodyDraw, `original battle sprite drawn in direction ${i}`);
  const expectedWidth = player.r * 2.8 * BATTLE_HERO.cols / BATTLE_HERO.rows;
  const expectedHeight = player.r * 2.8;
  assert.ok(Math.abs(bodyDraw[7] - expectedWidth) < 1e-9
    && Math.abs(bodyDraw[8] - expectedHeight) < 1e-9,
  `sprite keeps its original proportions in direction ${i}`);
  assert.equal(bodyDraw[1], 0, `idle pose selected in direction ${i}`);
}

const backpedalAngle = Math.PI;
Object.assign(player, {
  angle: backpedalAngle,
  walking: true,
  moving: true,
  stepPhase: 0.4,
  vx: -Math.cos(backpedalAngle) * 100,
  vy: -Math.sin(backpedalAngle) * 100,
  weapon: makeWeapon('pistol', 'common'),
});
context.rotations.length = 0;
context.translations.length = 0;
context.images.length = 0;
renderer._drawPlayers(context, game, view);
assert.ok(player.vx * Math.cos(backpedalAngle) + player.vy * Math.sin(backpedalAngle) < 0,
  'test actor is moving opposite to its aim');
assert.equal(context.rotations.length, 2, 'body and pistol each use their own aim transform');
assert.ok(Math.abs(context.rotations[0] - (backpedalAngle + Math.PI / 2)) < 1e-9,
  'body still faces the independent aim while backpedalling');
assert.ok(Math.abs(context.rotations[1] - backpedalAngle) < 1e-9,
  'pistol remains aimed at the target while the actor retreats');
const walkingBody = context.images.find((args) => args.length === 9
  && createdCanvases.includes(args[0]) && args[3] === BATTLE_HERO.cols && args[4] === BATTLE_HERO.rows);
assert.ok(walkingBody && walkingBody[1] === BATTLE_HERO.cols,
  'walking selects a limb-motion frame while backpedalling');

console.log('✓ web hero: aim-facing sprite, walk cycle, separate pistol aim, and backpedalling pass');
