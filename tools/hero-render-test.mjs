// Verify the original hero stays upright, pivots at the feet, and only mirrors for left-facing aim.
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
  fillRect() {}
  arc() {}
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
const expectedPivotX = BATTLE_HERO.pivot.x * (player.r * 2.8 / BATTLE_HERO.rows);
const expectedPivotY = BATTLE_HERO.pivot.y * (player.r * 2.8 / BATTLE_HERO.rows);

for (let i = 0; i < 8; i++) {
  const angle = i * Math.PI / 4;
  player.angle = angle;
  context.rotations.length = 0;
  context.translations.length = 0;
  context.scales.length = 0;
  context.images.length = 0;
  renderer._drawPlayers(context, game, view);

  const facingLeft = Math.cos(angle) < -1e-6;
  assert.equal(context.rotations.length, 0, `body remains upright at direction ${i}`);
  assert.equal(context.scales.some(([sx, sy]) => sx === -1 && sy === 1), facingLeft,
    `body mirrors left/right without rolling onto its side in direction ${i}`);
  assert.deepEqual(context.translations[0], [player.x, player.y], `body stays centred on the collision in direction ${i}`);

  const bodyDraw = context.images.find(([image]) => createdCanvases.includes(image));
  assert.ok(bodyDraw, `original battle sprite drawn in direction ${i}`);
  const [, , , , , x, y, width, height] = bodyDraw;
  const expectedWidth = player.r * 2.8 * BATTLE_HERO.cols / BATTLE_HERO.rows;
  const expectedHeight = player.r * 2.8;
  assert.ok(Math.abs(width - expectedWidth) < 1e-9 && Math.abs(height - expectedHeight) < 1e-9,
    `sprite keeps its original proportions in direction ${i}`);
  const footLocalX = (expectedPivotX - expectedWidth / 2) * (facingLeft ? -1 : 1);
  const footLocalY = expectedPivotY - expectedHeight / 2;
  const shadowTranslate = context.translations[1];
  assert.ok(Math.abs(shadowTranslate[0] - footLocalX) < 1e-9, `shadow follows foot pivot horizontally in direction ${i}`);
  assert.ok(Math.abs(shadowTranslate[1] - footLocalY) < 1e-9, `shadow stays below the actor under its feet in direction ${i}`);
  assert.ok(Math.abs(x + width / 2) < 1e-9 && Math.abs(y + height / 2) < 1e-9,
    `body stays centred on the collision in direction ${i}`);
}

const backpedalAngle = Math.PI;
Object.assign(player, {
  angle: backpedalAngle,
  walking: true,
  moving: true,
  stepPhase: 0.4,
  vx: -Math.cos(backpedalAngle) * 100,
  vy: -Math.sin(backpedalAngle) * 100,
});
context.rotations.length = 0;
context.translations.length = 0;
context.scales.length = 0;
context.images.length = 0;
renderer._drawPlayers(context, game, view);
assert.equal(context.rotations.length, 0, 'body stays upright while moving backwards');
assert.ok(context.scales.some(([sx, sy]) => sx === -1 && sy === 1),
  'body faces left by mirroring, not by rotating sideways');
assert.ok(player.vx * Math.cos(backpedalAngle) + player.vy * Math.sin(backpedalAngle) < 0,
  'test actor is moving opposite to its aim');
const backpedalBody = context.images.find(([image]) => createdCanvases.includes(image));
assert.ok(backpedalBody && backpedalBody[1] === BATTLE_HERO.cols,
  'walking selects an original limb-motion frame while backpedalling');

console.log('✓ web hero: upright original sprite, foot pivot, idle/walk and backpedal aim pass');
