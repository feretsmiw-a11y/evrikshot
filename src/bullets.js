// Projectiles: stepped so they never tunnel through walls.

import { TAU } from './utils.js';

export class Bullets {
  constructor() {
    this.list = [];
    this.marks = [];
  }

  add(opts) {
    this.list.push({
      x: opts.x,
      y: opts.y,
      vx: Math.cos(opts.angle) * opts.speed,
      vy: Math.sin(opts.angle) * opts.speed,
      damage: opts.damage,
      ownerId: opts.ownerId,
      team: opts.team ?? 0,
      color: opts.color || '#ffe066',
      range: opts.range ?? 1200,
      travel: 0,
      falloff: opts.falloff ?? 0,
      speed: opts.speed,
      big: opts.big ?? false,
      dead: false,
      lastX: opts.x,
      lastY: opts.y,
    });
  }

  addMark(x, y) {
    this.marks.push({ x, y, life: 0.5, max: 0.5 });
    if (this.marks.length > 60) this.marks.shift();
  }

  update(dt, world, particles) {
    const steps = 2;
    const h = dt / steps;
    for (const b of this.list) {
      if (b.dead) continue;
      for (let s = 0; s < steps && !b.dead; s++) {
        b.lastX = b.x;
        b.lastY = b.y;
        b.x += b.vx * h;
        b.y += b.vy * h;
        b.travel += Math.hypot(b.vx, b.vy) * h;
        if (b.travel > b.range) {
          b.dead = true;
          break;
        }
        world.bulletHit(b, particles);
      }
    }
    this.list = this.list.filter((b) => !b.dead);

    for (let i = this.marks.length - 1; i >= 0; i--) {
      const m = this.marks[i];
      m.life -= dt;
      if (m.life <= 0) this.marks.splice(i, 1);
    }
  }

  clear() {
    this.list.length = 0;
    this.marks.length = 0;
  }

  draw(ctx, camera, opts = {}) {
    ctx.save();
    ctx.lineCap = 'round';
    for (const b of this.list) {
      const tx = b.x - b.vx * 0.016;
      const ty = b.y - b.vy * 0.016;
      ctx.strokeStyle = b.color;
      ctx.shadowColor = b.color;
      ctx.shadowBlur = 10;
      ctx.lineWidth = b.big ? 4 : 2.4;
      ctx.globalAlpha = 0.35;
      ctx.beginPath();
      ctx.moveTo(tx, ty);
      ctx.lineTo(b.x, b.y);
      ctx.stroke();
      ctx.globalAlpha = 1;
      ctx.lineWidth = b.big ? 2.6 : 1.6;
      ctx.beginPath();
      ctx.moveTo(b.x - b.vx * 0.007, b.y - b.vy * 0.007);
      ctx.lineTo(b.x, b.y);
      ctx.stroke();
      ctx.shadowBlur = 0;
      ctx.fillStyle = '#fff';
      ctx.beginPath();
      ctx.arc(b.x, b.y, b.big ? 2.4 : 1.5, 0, TAU);
      ctx.fill();
    }
    if (opts.hitMarkers === false) { ctx.restore(); return; }
    for (const m of this.marks) {
      const k = m.life / m.max;
      ctx.globalAlpha = k * 0.8;
      ctx.strokeStyle = '#ffe9a8';
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.arc(m.x, m.y, 3 + (1 - k) * 9, 0, TAU);
      ctx.stroke();
    }
    ctx.restore();
  }
}
