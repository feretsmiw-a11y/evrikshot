import assert from 'node:assert/strict';
import { captureRenderState, interpolateRenderAngle, interpolateRenderValue } from '../src/render-interpolation.js';

const player = { x: 10, y: 20, angle: 350 * Math.PI / 180, stepPhase: 1 };
const bullet = { x: 2, y: 4 };
const particle = { x: 6, y: 8, life: 0.8, rot: 0.2 };
const text = { x: 12, y: 14, life: 0.5 };
const wave = { life: 0.4 };
const mark = { life: 0.3 };
const game = {
  time: 3,
  camera: { x: 100, y: 200 },
  storm: { x: 300, y: 400, r: 500, timer: 10, shrinkT: 2 },
  players: [player],
  bullets: { list: [bullet], marks: [mark] },
  particles: { active: [particle], texts: [text], waves: [wave] },
};

captureRenderState(game);
player.x = 30;
player.y = 60;
player.angle = 10 * Math.PI / 180;
player.stepPhase = 3;
game.camera.x = 140;
game.storm.r = 460;
bullet.x = 10;
particle.y = 18;
particle.life = 0.4;
text.y = 20;
wave.life = 0.2;
mark.life = 0.1;

assert.equal(interpolateRenderValue(player, 'x', 0), 10, 'alpha zero is the previous simulation position');
assert.equal(interpolateRenderValue(player, 'x', 0.5), 20, 'mid-frame actor position is interpolated');
assert.equal(interpolateRenderValue(player, 'y', 1), 60, 'alpha one is the current simulation position');
assert.equal(interpolateRenderValue(game.camera, 'x', 0.5), 120, 'camera follows the same interpolation');
assert.equal(interpolateRenderValue(game.storm, 'r', 0.5), 480, 'storm radius is interpolated');
assert.equal(interpolateRenderValue(bullet, 'x', 0.5), 6, 'projectiles are interpolated');
assert.equal(interpolateRenderValue(particle, 'y', 0.5), 13, 'particles are interpolated');
assert.equal(interpolateRenderValue(text, 'y', 0.5), 17, 'floating text is interpolated');
assert.ok(Math.abs(interpolateRenderValue(wave, 'life', 0.5) - 0.3) < 1e-12,
  'wave animation is interpolated');
assert.ok(Math.abs(interpolateRenderValue(mark, 'life', 0.5) - 0.2) < 1e-12,
  'hit marker fade is interpolated');

const halfwayAngle = interpolateRenderAngle(player, 0.5);
assert.ok(Math.cos(halfwayAngle) > 0.999999 && Math.abs(Math.sin(halfwayAngle)) < 1e-6,
  'aim interpolation takes the short route through the 0/360 degree boundary');
assert.equal(interpolateRenderAngle(player, 1), player.angle, 'alpha one preserves the authoritative angle');
assert.equal(interpolateRenderValue({ x: 7 }, 'x', 0), 7, 'new entities without a snapshot render at their current position');
assert.equal(interpolateRenderValue(player, 'x', 2), player.x, 'alpha is clamped to the current state');

console.log('✓ render interpolation: actors, camera, projectiles and effects move smoothly between fixed ticks');
