// Grid-based building system: walls, floors and ramps. Each cell may hold one
// piece per layer; new pieces overwrite old ones like in Fortnite.

import { clamp } from './utils.js';

export const BUILD_PIECES = {
  wall: { id: 'wall', label: 'Стена', key: 'Q', hp: 150, cost: 10 },
  floor: { id: 'floor', label: 'Пол', key: 'E', hp: 130, cost: 10 },
  ramp: { id: 'ramp', label: 'Рампа', key: 'C', hp: 150, cost: 10 },
};

export class BuildGrid {
  constructor(w, h) {
    this.cell = 56;
    this.cols = Math.ceil(w / this.cell);
    this.rows = Math.ceil(h / this.cell);
    this.grid = new Map(); // key -> {wall,floor,ramp}
    this.list = []; // all pieces for rendering
    this.version = 0;
    this.now = 0; // game clock, set by the game every tick
  }

  key(cx, cy) {
    return cx + ',' + cy;
  }

  cellOf(x, y) {
    return {
      cx: clamp(Math.floor(x / this.cell), 0, this.cols - 1),
      cy: clamp(Math.floor(y / this.cell), 0, this.rows - 1),
    };
  }

  get(cx, cy, layer) {
    const c = this.grid.get(this.key(cx, cy));
    return c ? c[layer] : null;
  }

  rectOf(cx, cy) {
    return { x: cx * this.cell, y: cy * this.cell, w: this.cell, h: this.cell };
  }

  // Player collision against walls (floors and ramps are walkable).
  blocksAt(x, y, r) {
    const out = [];
    const minCx = clamp(Math.floor((x - r) / this.cell), 0, this.cols - 1);
    const maxCx = clamp(Math.floor((x + r) / this.cell), 0, this.cols - 1);
    const minCy = clamp(Math.floor((y - r) / this.cell), 0, this.rows - 1);
    const maxCy = clamp(Math.floor((y + r) / this.cell), 0, this.rows - 1);
    for (let cy = minCy; cy <= maxCy; cy++) {
      for (let cx = minCx; cx <= maxCx; cx++) {
        const c = this.grid.get(this.key(cx, cy));
        if (!c) continue;
        if (c.wall) out.push({ rect: this.rectOf(cx, cy), piece: c.wall });
      }
    }
    return out;
  }

  nearbyWalls(x, y, radius) {
    const out = [];
    const cs = this.cell;
    const minCx = Math.floor((x - radius) / cs), maxCx = Math.floor((x + radius) / cs);
    const minCy = Math.floor((y - radius) / cs), maxCy = Math.floor((y + radius) / cs);
    for (let cy = minCy; cy <= maxCy; cy++) {
      for (let cx = minCx; cx <= maxCx; cx++) {
        const c = this.grid.get(this.key(cx, cy));
        if (!c) continue;
        if (c.wall) out.push({ rect: this.rectOf(cx, cy), piece: c.wall });
      }
    }
    return out;
  }

  canPlace(cx, cy, layer) {
    if (cx < 1 || cy < 1 || cx >= this.cols - 1 || cy >= this.rows - 1) return false;
    return !this.get(cx, cy, layer);
  }

  place(cx, cy, layer, opts = {}) {
    if (!this.canPlace(cx, cy, layer)) return null;
    const def = BUILD_PIECES[layer];
    if (!def) return null;
    const piece = {
      layer,
      cx, cy,
      hp: def.hp,
      maxHp: def.hp,
      owner: opts.owner ?? null,
      color: opts.color || '#d8a25a',
      born: this.now,
      cell: this.cell,
    };
    const k = this.key(cx, cy);
    let cell = this.grid.get(k);
    if (!cell) {
      cell = {};
      this.grid.set(k, cell);
    }
    cell[layer] = piece;
    this.list.push(piece);
    this.version++;
    if (this.list.length > 800) this.list = this.list.filter((p) => !p.dead);
    return piece;
  }

  damage(piece, amount) {
    piece.hp -= amount;
    if (piece.hp <= 0) {
      this.remove(piece);
      return true;
    }
    return false;
  }

  remove(piece) {
    const cell = this.grid.get(this.key(piece.cx, piece.cy));
    if (cell && cell[piece.layer] === piece) delete cell[piece.layer];
    piece.dead = true;
    piece.deadAt = this.now;
    this.version++;
  }
}
