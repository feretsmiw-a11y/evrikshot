// Differential broad-phase test for the static obstacle grid used by bot AI.
// A spatial query may return extra candidates, but it must never omit an
// obstacle whose bounds overlap the queried segment/swept-circle AABB.
let randomSeed = 20261211;
Math.random = () => {
  randomSeed = (randomSeed + 0x6d2b79f5) >>> 0;
  let t = randomSeed;
  t = Math.imul(t ^ (t >>> 15), t | 1);
  t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
  return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
};

globalThis.window = globalThis.window || {
  devicePixelRatio: 1,
  innerWidth: 1280,
  innerHeight: 720,
  addEventListener() {},
};

const { Game } = await import('../src/game.js');
const { MAP_W, MAP_H } = await import('../src/mapgen.js');
const game = new Game(null);
game.begin();

const sources = {
  walls: game.buildingWalls,
  props: game.props,
  chests: game.chests,
};
const bounds = (kind, item) => {
  if (kind === 'walls') return [item.x, item.y, item.x + item.w, item.y + item.h];
  if (kind === 'props') return [item.x - item.r, item.y - item.r, item.x + item.r, item.y + item.r];
  const rect = item.rect || { x: item.x - 18, y: item.y - 18, w: 36, h: 36 };
  return [rect.x, rect.y, rect.x + rect.w, rect.y + rect.h];
};

function checkQuery(kind, minX, minY, maxX, maxY) {
  const source = sources[kind];
  const ids = [...game._staticObstacleCandidates(kind, minX, minY, maxX, maxY)];
  const found = new Set(ids);
  if (found.size !== ids.length) throw new Error(`${kind}: query returned duplicate source indices`);
  for (let i = 0; i < source.length; i++) {
    const [left, top, right, bottom] = bounds(kind, source[i]);
    const overlaps = right >= minX && left <= maxX && bottom >= minY && top <= maxY;
    if (overlaps && !found.has(i)) {
      throw new Error(`${kind}: broad phase missed obstacle ${i} for ${minX},${minY}..${maxX},${maxY}`);
    }
  }
}

// Include local, diagonal, long, edge-of-map, and partly off-map queries.
const queries = [
  [1600, 1600, 1680, 1680],
  [-40, -40, 180, 180],
  [MAP_W - 180, MAP_H - 180, MAP_W + 40, MAP_H + 40],
  [700, 1200, 2700, 2200],
];
for (let i = 0; i < 600; i++) {
  const x1 = Math.random() * (MAP_W + 400) - 200;
  const y1 = Math.random() * (MAP_H + 400) - 200;
  const x2 = Math.random() * (MAP_W + 400) - 200;
  const y2 = Math.random() * (MAP_H + 400) - 200;
  const pad = [0, 2, 18, 36, 64][i % 5];
  queries.push([
    Math.min(x1, x2) - pad,
    Math.min(y1, y2) - pad,
    Math.max(x1, x2) + pad,
    Math.max(y1, y2) + pad,
  ]);
}

for (const [minX, minY, maxX, maxY] of queries) {
  for (const kind of Object.keys(sources)) checkQuery(kind, minX, minY, maxX, maxY);
}

// Replacing or appending static sources must rebuild the index, and generated
// chest records are not required to carry a precomputed rect in tests/tools.
game.buildingWalls.push({ x: 80, y: 80, w: 14, h: 70 });
if (!game._staticObstacleCandidates('walls', 70, 70, 100, 100).includes(game.buildingWalls.length - 1)) {
  throw new Error('wall append did not invalidate the spatial index');
}
game.chests = [{ x: 48, y: 52, opened: false }];
if (!game._staticObstacleCandidates('chests', 20, 20, 80, 80).includes(0)) {
  throw new Error('chest list replacement/fallback bounds were not indexed');
}

console.log(`static obstacle broad phase: ${queries.length} AABBs × 3 classes, no missed candidates`);
