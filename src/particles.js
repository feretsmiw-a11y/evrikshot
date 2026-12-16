// Simple pooled particle system: sparks, debris, blood-less impact puffs, dust.

import { randRange, TAU, randInt } from './utils.js';
import { interpolateRenderValue } from './render-interpolation.js';

export class Particles {
  constructor(max = 900) {
    this.max = max;
    this.pool = [];
    this.active = [];
    for (let i = 0; i < max; i++) this.pool.push({});
    this.texts = [];
    // волны (кольца) — отдельный список: их немного, рисовать их полотном дорого
    this.waves = [];
  }

  spawn(x, y, opts = {}) {
    if (this.pool.length === 0) return;
    const p = this.pool.pop();
    p.x = x;
    p.y = y;
    p.vx = opts.vx ?? randRange(-60, 60);
    p.vy = opts.vy ?? randRange(-60, 60);
    p.life = opts.life ?? randRange(0.25, 0.6);
    p.max = p.life;
    p.size = opts.size ?? randRange(1.5, 3.5);
    p.color = opts.color ?? '#ffd27a';
    p.drag = opts.drag ?? 3;
    p.grav = opts.grav ?? 0;
    p.shape = opts.shape ?? 'square';
    p.rot = opts.rot ?? 0;
    p.spin = opts.spin ?? 0;
    p.glow = opts.glow ?? false;
    p.renderPrevX = x;
    p.renderPrevY = y;
    p.renderPrevLife = p.life;
    p.renderPrevRot = p.rot;
    this.active.push(p);
    if (this.active.length > this.max) {
      // recycle oldest
      const old = this.active.shift();
      this.pool.push(old);
    }
  }

  burst(x, y, count, opts = {}) {
    // Настройка графики «низкое» режет количество искр — fps важнее блёсток.
    const scaled = Math.max(1, Math.round(count * (this.scale ?? 1)));
    for (let i = 0; i < scaled; i++) {
      const a = opts.angle != null
        ? opts.angle + randRange(-(opts.spread ?? 0.6), opts.spread ?? 0.6)
        : randRange(0, TAU);
      const sp = opts.speed ?? randRange(40, 160);
      this.spawn(x, y, {
        vx: Math.cos(a) * sp,
        vy: Math.sin(a) * sp,
        life: opts.life ?? randRange(0.2, 0.5),
        size: opts.size ?? randRange(1.5, 3.5),
        color: opts.color ?? '#ffd27a',
        drag: opts.drag ?? 4,
        grav: opts.grav ?? 0,
        spin: randRange(-8, 8),
        glow: opts.glow ?? false,
        shape: opts.shape,
      });
    }
  }

  /**
   * Расходящееся кольцо. Нужно там, где раньше хватало одной яркой точки:
   * подбор лута, выстрел из дробовика, «поймал» щит. Одна волна — один
   * дешёвый arc, поэтому в кадре их можно держать несколько.
   */
  wave(x, y, opts = {}) {
    const life = opts.life ?? 0.38;
    this.waves.push({
      x, y, life, max: life, renderPrevLife: life,
      r0: opts.r0 ?? 4,
      r1: opts.r1 ?? 34,
      width: opts.width ?? 2.4,
      color: opts.color ?? '#ffd166',
    });
    if (this.waves.length > 24) this.waves.shift();
  }

  text(x, y, str, color = '#fff', size = 14) {
    this.texts.push({
      x, y, str, color, size, life: 0.9, max: 0.9, vy: -46,
      renderPrevX: x, renderPrevY: y, renderPrevLife: 0.9,
    });
  }

  update(dt) {
    const a = this.active;
    for (let i = a.length - 1; i >= 0; i--) {
      const p = a[i];
      p.life -= dt;
      if (p.life <= 0) {
        a.splice(i, 1);
        this.pool.push(p);
        continue;
      }
      const d = Math.exp(-p.drag * dt);
      p.vx *= d;
      p.vy *= d;
      p.vy += p.grav * dt;
      p.x += p.vx * dt;
      p.y += p.vy * dt;
      p.rot += p.spin * dt;
    }
    for (let i = this.waves.length - 1; i >= 0; i--) {
      const w = this.waves[i];
      w.life -= dt;
      if (w.life <= 0) this.waves.splice(i, 1);
    }
    for (let i = this.texts.length - 1; i >= 0; i--) {
      const t = this.texts[i];
      t.life -= dt;
      t.y += t.vy * dt;
      t.vy *= Math.exp(-3 * dt);
      if (t.life <= 0) this.texts.splice(i, 1);
    }
  }

  /** Кольца рисуются до искр: искры летят поверх вспышки. */
  drawWaves(ctx, alpha = 1) {
    if (!this.waves.length) return;
    ctx.save();
    for (const w of this.waves) {
      const life = interpolateRenderValue(w, 'life', alpha);
      const k = 1 - life / w.max;            // 0 → 1
      const r = w.r0 + (w.r1 - w.r0) * (1 - (1 - k) ** 2); // быстро назад, мягко к концу
      ctx.globalAlpha = (1 - k) ** 1.4;
      ctx.strokeStyle = w.color;
      ctx.lineWidth = Math.max(0.6, w.width * (1 - k));
      ctx.beginPath();
      ctx.arc(w.x, w.y, r, 0, TAU);
      ctx.stroke();
    }
    ctx.restore();
  }

  draw(ctx, alpha = 1) {
    ctx.save();
    for (const p of this.active) {
      const x = interpolateRenderValue(p, 'x', alpha);
      const y = interpolateRenderValue(p, 'y', alpha);
      const life = interpolateRenderValue(p, 'life', alpha);
      const rot = interpolateRenderValue(p, 'rot', alpha);
      const k = Math.max(0, life / p.max);
      ctx.globalAlpha = k;
      ctx.fillStyle = p.color;
      if (p.glow) {
        ctx.shadowColor = p.color;
        ctx.shadowBlur = 8;
      } else ctx.shadowBlur = 0;
      const s = p.size * (0.5 + k * 0.5);
      if (p.shape === 'circle') {
        ctx.beginPath();
        ctx.arc(x, y, s, 0, TAU);
        ctx.fill();
      } else if (p.shape === 'line') {
        ctx.save();
        ctx.translate(x, y);
        ctx.rotate(rot);
        ctx.fillRect(-s * 1.6, -s * 0.4, s * 3.2, s * 0.8);
        ctx.restore();
      } else {
        ctx.save();
        ctx.translate(x, y);
        ctx.rotate(rot);
        ctx.fillRect(-s / 2, -s / 2, s, s);
        ctx.restore();
      }
    }
    ctx.restore();
  }

  drawTexts(ctx, alpha = 1) {
    ctx.save();
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    for (const t of this.texts) {
      const x = interpolateRenderValue(t, 'x', alpha);
      const y = interpolateRenderValue(t, 'y', alpha);
      const life = interpolateRenderValue(t, 'life', alpha);
      const k = life / t.max;
      ctx.globalAlpha = Math.min(1, k * 1.6);
      ctx.font = `900 ${t.size}px system-ui, sans-serif`;
      ctx.lineWidth = 3;
      ctx.strokeStyle = 'rgba(0,0,0,0.55)';
      ctx.strokeText(t.str, x, y);
      ctx.fillStyle = t.color;
      ctx.fillText(t.str, x, y);
    }
    ctx.restore();
  }

  clear() {
    while (this.active.length) this.pool.push(this.active.pop());
    this.texts.length = 0;
    this.waves.length = 0;
  }
}
