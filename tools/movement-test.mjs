// Headless physics regression test: cardinal wall sliding and degenerate prop overlap.
globalThis.window = globalThis.window || {
  devicePixelRatio: 1,
  innerWidth: 1280,
  innerHeight: 720,
  addEventListener() {},
};

const { Game } = await import('../src/game.js');
const game = new Game(null);
const player = game.player;
if (!player) throw new Error('Game did not create a player');

game.players = [player];
game.aliveCount = 1;
game.props = [];
game.chests = [];
game.buildingWalls = [];
game.builds.grid.clear();
game.builds.list.length = 0;

const baseX = 1700;
const baseY = 1700;
const cases = [
  ['east', 1, 0, { x: baseX + 80, y: baseY - 200, w: 14, h: 400 },
    () => player.x <= baseX + 80 - player.r + 0.01],
  ['west', -1, 0, { x: baseX - 94, y: baseY - 200, w: 14, h: 400 },
    () => player.x >= baseX - 94 + 14 + player.r - 0.01],
  ['south', 0, 1, { x: baseX - 200, y: baseY + 80, w: 400, h: 14 },
    () => player.y <= baseY + 80 - player.r + 0.01],
  ['north', 0, -1, { x: baseX - 200, y: baseY - 94, w: 400, h: 14 },
    () => player.y >= baseY - 94 + 14 + player.r - 0.01],
];

for (const [label, dx, dy, wall, remainsOutside] of cases) {
  game.buildingWalls = [wall];
  player.x = baseX;
  player.y = baseY;
  player.vx = dx * 320;
  player.vy = dy * 320;
  player.stuckT = 0;
  for (let i = 0; i < 60; i++) game._moveEntity(player, 1 / 60);
  if (!remainsOutside()) {
    throw new Error(`${label}: actor crossed static wall at (${player.x.toFixed(2)}, ${player.y.toFixed(2)})`);
  }
  console.log(`✓ ${label}: movement remains blocked by the wall`);
}

game.buildingWalls = [];
const tree = { x: baseX, y: baseY, r: 30, kind: 'tree', hp: 90 };
game.props = [tree];
player.x = baseX;
player.y = baseY;
game._collideEntity(player);
const minimumDistance = tree.r * 0.55 + player.r * 0.7;
const distance = Math.hypot(player.x - tree.x, player.y - tree.y);
if (distance < minimumDistance) {
  throw new Error(`coincident prop collision left actor embedded (${distance} < ${minimumDistance})`);
}
console.log('✓ exact prop overlap resolves deterministically instead of trapping the actor');
