import assert from 'node:assert/strict';
import { generateMap } from '../src/mapgen.js';

const canvases = [];
class FakeContext {
  constructor() {
    this.calls = { draw: 0, clear: 0 };
  }
  fillRect() { this.calls.draw++; }
  strokeRect() { this.calls.draw++; }
  clearRect() { this.calls.clear++; }
  createLinearGradient() { return { addColorStop() {} }; }
  createRadialGradient() { return { addColorStop() {} }; }
  beginPath() {}
  arc() { this.calls.draw++; }
  ellipse() { this.calls.draw++; }
  fill() { this.calls.draw++; }
  stroke() { this.calls.draw++; }
  moveTo() {}
  lineTo() {}
  save() {}
  restore() {}
  translate() {}
  scale() {}
  setTransform() {}
  setLineDash() {}
}
class FakeCanvas {
  constructor() {
    this.width = 0;
    this.height = 0;
    this.context = new FakeContext();
    canvases.push(this);
  }
  getContext() { return this.context; }
}

globalThis.document = { createElement: (tag) => {
  assert.equal(tag, 'canvas');
  return new FakeCanvas();
} };

const { Renderer } = await import('../src/render.js');
const renderer = Object.create(Renderer.prototype);
Object.assign(renderer, { ground: null, groundSeed: null, groundFeatures: null, groundFeaturesSeed: null });

renderer._buildGround(generateMap(101));
const base = renderer.ground;
const features = renderer.groundFeatures;
const baseDraws = base.context.calls.draw;
const firstFeatureDraws = features.context.calls.draw;
assert.ok(baseDraws > 0 && firstFeatureDraws > 0, 'both ground layers were rendered');

renderer._buildGround(generateMap(202));
assert.equal(renderer.ground, base, 'same-season match reuses the expensive terrain canvas');
assert.equal(renderer.groundFeatures, features, 'map overlay canvas is reused instead of reallocated');
assert.equal(base.context.calls.draw, baseDraws, 'same-season match does not redraw terrain texture');
assert.ok(features.context.calls.clear > 0, 'new map clears and redraws only its transparent feature layer');
assert.notEqual(renderer.groundFeaturesSeed, '101:summer');

renderer._buildGround(generateMap(303, { season: 'winter' }));
assert.equal(renderer.ground, base, 'season changes reuse the allocated base canvas');
assert.equal(renderer.groundFeatures, features, 'season changes reuse the allocated overlay canvas');
assert.ok(base.context.calls.draw > baseDraws, 'new season redraws terrain with its matching palette');
assert.equal(canvases.length, 2, 'ground cache keeps one base and one map-feature canvas');

console.log('✓ ground cache: match seed changes redraw only the light map overlay');
