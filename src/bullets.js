// Projectiles: stepped so they never tunnel through walls.

import { TAU } from './utils.js';
import { interpolateRenderValue } from './render-interpolation.js';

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
      renderPrevX: opts.x,
      renderPrevY: opts.y,
    });
  }

  addMark(x, y) {
    this.marks.push({ x, y, life: 0.5, max: 0.5, renderPrevLife: 0.5 });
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
    const alpha = opts.alpha ?? 1;
    // При близком расстоянии трассер строится из градиента (дорого), при
    // большом числе пуль — из трёх отрезков с падающей прозрачностью.
    const useGradient = this.list.length <= 14;
    for (const b of this.list) {
      const x = interpolateRenderValue(b, 'x', alpha);
      const y = interpolateRenderValue(b, 'y', alpha);
      const sp = Math.hypot(b.vx, b.vy) || 1;
      // длина хвоста привязана к скорости: быстрая пуля тянет длинный след
      const len = Math.min(46, Math.max(12, sp * 0.028));
      const tailX = x - (b.vx / sp) * len;
      const tailY = y - (b.vy / sp) * len;
      const w = b.big ? 4.2 : 2.6;

      // 1) широкое мягкое свечение
      ctx.shadowColor = b.color;
      ctx.shadowBlur = b.big ? 16 : 10;
      if (useGradient) {
        const g = ctx.createLinearGradient(tailX, tailY, x, y);
        g.addColorStop(0, 'rgba(255,255,255,0)');
        g.addColorStop(0.55, this._rgba(b.color, 0.35));
        g.addColorStop(1, this._rgba(b.color, 0.95));
        ctx.strokeStyle = g;
        ctx.globalAlpha = 0.85;
        ctx.lineWidth = w;
        ctx.beginPath();
        ctx.moveTo(tailX, tailY);
        ctx.lineTo(x, y);
        ctx.stroke();
      } else {
        ctx.strokeStyle = b.color;
        for (let i = 0; i < 3; i++) {
          const f0 = i / 3;
          const f1 = (i + 1) / 3;
          ctx.globalAlpha = 0.2 + f0 * 0.5;
          ctx.lineWidth = w;
          ctx.beginPath();
          ctx.moveTo(x - (x - tailX) * (1 - f0), y - (y - tailY) * (1 - f0));
          ctx.lineTo(x - (x - tailX) * (1 - f1), y - (y - tailY) * (1 - f1));
          ctx.stroke();
        }
      }

      // 2) яркое ядро — сама пуля
      ctx.globalAlpha = 1;
      ctx.shadowBlur = 0;
      ctx.strokeStyle = '#fffdf2';
      ctx.lineWidth = b.big ? 1.9 : 1.2;
      ctx.beginPath();
      ctx.moveTo(x - (b.vx / sp) * 6, y - (b.vy / sp) * 6);
      ctx.lineTo(x, y);
      ctx.stroke();

      // 3) светящаяся головка
      const r = b.big ? 4.4 : 2.8;
      const head = ctx.createRadialGradient(x, y, 0, x, y, r * 2.2);
      head.addColorStop(0, 'rgba(255,255,255,0.95)');
      head.addColorStop(0.35, this._rgba(b.color, 0.8));
      head.addColorStop(1, this._rgba(b.color, 0));
      ctx.fillStyle = head;
      ctx.beginPath();
      ctx.arc(x, y, r * 2.2, 0, TAU);
      ctx.fill();
    }
    if (opts.hitMarkers === false) { ctx.restore(); return; }
    // Попадание: кольцо расширяется и бледнеет, плюс короткий «плюс» из искр.
    for (const m of this.marks) {
      const life = interpolateRenderValue(m, 'life', alpha);
      const k = life / m.max;
      const e = 1 - k;
      ctx.globalAlpha = k * k * 0.95;
      ctx.strokeStyle = '#ffe9a8';
      ctx.lineWidth = 1.6 * k + 0.4;
      ctx.beginPath();
      ctx.arc(m.x, m.y, 3 + e * 12, 0, TAU);
      ctx.stroke();
      if (e < 0.45) {
        ctx.globalAlpha = (1 - e / 0.45) * 0.8;
        ctx.beginPath();
        const d = 4 + e * 10;
        ctx.moveTo(m.x - d, m.y); ctx.lineTo(m.x + d, m.y);
        ctx.moveTo(m.x, m.y - d); ctx.lineTo(m.x, m.y + d);
        ctx.stroke();
      }
    }
    ctx.restore();
  }

  /** Быстрый rgba из #rrggbb — без парсинга в каждом кадре. */
  _rgba(hex, a) {
    this._cache = this._cache || {};
    let rgb = this._cache[hex];
    if (!rgb) {
      const h = hex.replace('#', '');
      rgb = `${parseInt(h.slice(0, 2), 16)},${parseInt(h.slice(2, 4), 16)},${parseInt(h.slice(4, 6), 16)}`;
      this._cache[hex] = rgb;
    }
    return `rgba(${rgb},${a})`;
  }
}
