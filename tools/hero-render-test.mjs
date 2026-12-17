// Check that the selected unique character keeps its legs visible at rest,
// animates them while walking, and aims its weapon independently of travel.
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
const { BATTLE_HERO, SKIN_LIST, heroFramesForSkin } = await import('../src/skins.js');
const defaultFrames = heroFramesForSkin('crimson');
assert.equal(defaultFrames.length, 5, 'selected character has idle and four walk poses');
assert.ok(defaultFrames[0].slice(0, 12).some((row) => row.includes('W')),
  'character face and head are in the upper part of the idle pose');
assert.ok(defaultFrames[0].slice(25).some((row) => /F.+F/.test(row))
  && defaultFrames[0].at(-1).split('').some((ch) => ch !== '.'),
'both standing legs reach the bottom of the idle pose');
assert.ok(defaultFrames.slice(1).every((frame) => frame.slice(25).some((row) => row.includes('F'))),
  'individual walking frames keep the legs visible below the body');
assert.equal(new Set(SKIN_LIST.map((skin) => heroFramesForSkin(skin)[0].join(''))).size, 16,
  'render data contains 16 visually unique characters');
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

  assert.equal(context.rotations.length, 0, `body stays upright at aim direction ${i}`);
  assert.deepEqual(context.translations[0], [player.x, player.y],
    `idle body remains centred on the collision in direction ${i}`);
  assert.deepEqual(context.translations[1], [3, 13], `shadow stays under the centered actor in direction ${i}`);

  const bodyDraw = context.images.find((args) => args.length === 9
    && createdCanvases.includes(args[0]) && args[3] === BATTLE_HERO.cols && args[4] === BATTLE_HERO.rows);
  assert.ok(bodyDraw, `upright battle character drawn at aim direction ${i}`);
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
assert.equal(context.rotations.length, 1, 'only the pistol uses an aim transform');
assert.ok(Math.abs(context.rotations[0] - backpedalAngle) < 1e-9,
  'pistol tracks the target while the character stays upright and retreats');
const walkingBody = context.images.find((args) => args.length === 9
  && createdCanvases.includes(args[0]) && args[3] === BATTLE_HERO.cols && args[4] === BATTLE_HERO.rows);
assert.ok(walkingBody && walkingBody[1] === BATTLE_HERO.cols,
  'walking selects a limb-motion frame while backpedalling');

console.log('✓ web characters: unique sprites, upright pose, walking legs, separate pistol aim, and backpedalling pass');
