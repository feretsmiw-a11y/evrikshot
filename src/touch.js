// Touch controls: dual sticks + action buttons, rendered on the game canvas.
// Left stick moves, right stick aims and auto-fires (as in Fortnite mobile).

import { TAU } from './utils.js';
import { ITEMS } from './weapons.js';

const BTN = {
  build: { label: 'СТРОЙ', key: 'B' },
  pick: { label: 'КИРКА', key: '1' },
  gun: { label: 'ОРУЖИЕ', key: '2' },
  reload: { label: 'ПЕРЕЗ', key: 'R' },
  pickup: { label: 'ЛУТ', key: 'F' },
  wall: { label: 'СТЕНА', key: 'Q' },
  floor: { label: 'ПОЛ', key: 'E' },
  ramp: { label: 'РАМПА', key: 'C' },
};

export class TouchControls {
  constructor(input, canvas) {
    this.input = input;
    this.canvas = canvas;
    this.enabled = false;
    this.pointers = new Map(); // pointerId -> {role, sx, sy}
    this.move = { x: 0, y: 0, active: false };
    this.aim = { x: 0, y: 0, active: false, firing: false, angle: 0 };
    this.moveBase = { x: 130, y: 0 };
    this.aimBase = { x: 0, y: 0 };
    this.stickR = 62;
    this.sensitivity = 1;
    this.smoothAngle = 0;
    this.buttons = [];
    this.pressedButton = null;
    this.game = null;
    this.subButtons = [];
    this.layout();
  }

  get isTouchDevice() {
    if (typeof window === 'undefined') return false;
    const coarse = window.matchMedia?.('(pointer: coarse)')?.matches;
    const touch = 'ontouchstart' in window || (navigator.maxTouchPoints || 0) > 0;
    // Android/WebView часто отдаёт coarse=true и maxTouchPoints=5, но бывает и
    // только одно из двух — берём объединение, иначе стики не появятся.
    const ua = /Android|iPhone|iPad|iPod|Mobile/i.test(navigator.userAgent || '');
    return (coarse || touch) && (ua || !window.matchMedia?.('(pointer: fine)')?.matches || touch);
  }

  enable(on) {
    this.enabled = on;
    if (!on) {
      this.pointers.clear();
      this.move.active = false;
      this.aim.active = false;
      this.aim.firing = false;
      this.move.x = this.move.y = 0;
      this.input.clear();
    }
  }

  /** Отступы выреза/скруглений экрана (env(safe-area-inset-*)) в пикселях. */
  safeInsets() {
    const probe = typeof document !== 'undefined' && document.getElementById('safe-probe');
    if (!probe) return { top: 0, right: 0, bottom: 0, left: 0 };
    const cs = getComputedStyle(probe);
    const n = (v) => parseFloat(v) || 0;
    return {
      top: n(cs.paddingTop),
      right: n(cs.paddingRight),
      bottom: n(cs.paddingBottom),
      left: n(cs.paddingLeft),
    };
  }

  layout() {
    const w = window.innerWidth;
    const h = window.innerHeight;
    const pad = (this.pad = this.safeInsets());
    const u = Math.max(0.62, Math.min(1.05, Math.min(w, h) / 900));
    this.u = u;
    this.stickR = Math.max(48, 66 * u);

    // Sticks hug the bottom corners.
    this.moveBase = { x: pad.left + 24 + this.stickR + 12, y: h - pad.bottom - this.stickR - 24 };
    this.aimBase = { x: w - pad.right - this.stickR - 24, y: h - pad.bottom - this.stickR - 24 };

    // Кнопки идут столбиком над правым стиком: ряд 0 гарантированно выше
    // зоны стика, иначе на маленьких экранах палец попадал в кнопку.
    const r = 33 * u;
    const colA = w - pad.right - 54 * u;   // right column
    const colB = w - pad.right - 132 * u;  // second column
    const gapRow = r * 2 + 10;
    const row0 = h - pad.bottom - this.stickR * 2 - 36 - r;
    const row1 = row0 - gapRow;
    const row2 = row1 - gapRow;

    this.buttons = [
      { id: 'pickup', ...BTN.pickup, x: colA, y: row0, r: r * 0.95 },
      { id: 'build', ...BTN.build, x: colA, y: row1, r: r * 0.95 },
      { id: 'reload', ...BTN.reload, x: colA, y: row2, r: r * 0.85 },
      { id: 'gun', ...BTN.gun, x: colB, y: row0, r: r * 0.85 },
      { id: 'pick', ...BTN.pick, x: colB, y: row1, r: r * 0.85 },
      // рывок — та же механика, что пробел на компьютере
      { id: 'dash', label: 'РЫВОК', x: colB, y: row2, r: r * 0.85 },
    ];
    // In build mode these replace the weapon buttons.
    this.subButtons = [
      { id: 'wall', ...BTN.wall, x: colB, y: row0, r: r * 0.85 },
      { id: 'floor', ...BTN.floor, x: colB, y: row1, r: r * 0.85 },
      { id: 'ramp', ...BTN.ramp, x: colB, y: row2, r: r * 0.85 },
    ];
    // Расходники доступны отдельными кнопками рядом с левым стиком и во всех режимах.
    const itemR = Math.max(17, 21 * u);
    const itemX = this.moveBase.x + this.stickR + itemR + 10;
    const itemGap = Math.max(10, itemR * 0.75);
    const medY = this.moveBase.y - this.stickR - itemR * 0.35;
    this.itemButtons = [
      { id: 'medkit', label: 'МЕД', key: 'G', x: itemX, y: medY, r: itemR, color: ITEMS.medkit.color },
      { id: 'shield', label: 'ЩИТ', key: 'H', x: itemX, y: medY - 2 * itemR - itemGap, r: itemR, color: ITEMS.shield.color },
    ];
  }

  _activeButtons() {
    const inBuild = !!this.game?.player?.buildMode;
    const actions = inBuild
      ? this.buttons.filter((b) => b.id === 'build' || b.id === 'pickup' || b.id === 'reload')
        .concat(this.subButtons)
      : this.buttons;
    return actions.concat(this.itemButtons);
  }

  // ---------------------------------------------------------------- input
  handleDown(id, x, y) {
    if (!this.enabled) return false;
    // buttons first
    for (const b of this._activeButtons()) {
      if (Math.hypot(x - b.x, y - b.y) < b.r * 1.3) {
        this.pressedButton = b;
        this.pointers.set(id, { role: 'button', btn: b });
        this.fireButton(b);
        return true;
      }
    }
    // sticks: left half = move, right half = aim; база встаёт под палец
    const role = x < window.innerWidth * 0.48 ? 'move' : 'aim';
    this.pointers.set(id, { role, sx: x, sy: y });
    if (role === 'move') {
      this.moveBase = { x, y };
    } else {
      this.aimBase = { x, y };
    }
    if (role === 'move') {
      this.move.active = true;
      this.move.x = 0;
      this.move.y = 0;
    } else {
      this.aim.active = true;
      this.aim.firing = true;
      this.smoothAngle = this.game?.player?.angle ?? 0;
      this.aim.angle = this.smoothAngle;
    }
    return true;
  }

  handleMove(id, x, y) {
    const p = this.pointers.get(id);
    if (!p || p.role === 'button') return;
    const base = p.role === 'move' ? this.moveBase : this.aimBase;
    const dx = x - base.x;
    const dy = y - base.y;
    const len = Math.hypot(dx, dy);
    const max = this.stickR;
    const k = Math.min(1, len / max);
    const nx = len > 0.001 ? (dx / len) * k : 0;
    const ny = len > 0.001 ? (dy / len) * k : 0;
    if (p.role === 'move') {
      this.move.x = nx;
      this.move.y = ny;
    } else {
      this.aim.x = nx;
      this.aim.y = ny;
      if (len > max * 0.3) {
        // Чувствительность задаёт скорость доворота: 0.3 — вязко, 2.5 — резко.
        const want = Math.atan2(ny, nx);
        let d = ((want - this.smoothAngle + Math.PI * 3) % TAU) - Math.PI;
        this.smoothAngle += d * Math.min(1, 0.35 * this.sensitivity);
        this.aim.angle = this.smoothAngle;
      }
    }
  }

  handleUp(id) {
    const p = this.pointers.get(id);
    if (!p) return;
    if (p.role === 'move' || p.role === 'aim') this.layout();
    if (p.role === 'move') {
      this.move.active = false;
      this.move.x = this.move.y = 0;
    } else if (p.role === 'aim') {
      this.aim.active = false;
      this.aim.firing = false;
      this.aim.x = this.aim.y = 0;
    }
    this.pointers.delete(id);
  }

  fireButton(b) {
    const input = this.input;
    switch (b.id) {
      case 'build':
        input.pressOnce('KeyB');
        break;
      case 'pick':
        input.pressOnce('Digit1');
        break;
      case 'gun':
        input.pressOnce('Digit2');
        break;
      case 'reload':
        input.pressOnce('KeyR');
        break;
      case 'pickup':
        input.pressOnce('KeyF');
        break;
      case 'medkit':
        input.pressOnce('KeyG');
        break;
      case 'shield':
        input.pressOnce('KeyH');
        break;
      case 'dash':
        input.pressOnce('Space');
        break;
      case 'wall': input.pressOnce('KeyQ'); break;
      case 'floor': input.pressOnce('KeyE'); break;
      case 'ramp': input.pressOnce('KeyC'); break;
      default: break;
    }
  }

  // Translate sticks into the same state the keyboard path consumes.
  sync(game) {
    if (!this.enabled) return;
    const input = this.input;
    const p = game?.player;
    this.game = game;

    // movement axes -> virtual keys
    const ax = this.move.x;
    const ay = this.move.y;
    input.setVirtual('KeyA', ax < -0.28);
    input.setVirtual('KeyD', ax > 0.28);
    input.setVirtual('KeyW', ay < -0.28);
    input.setVirtual('KeyS', ay > 0.28);
    input.setVirtual('ShiftLeft', Math.hypot(ax, ay) > 0.92);

    // aiming: the right stick sets the angle and auto-fires while held;
    // an empty magazine reloads on its own, as on desktop.
    if (this.aim.active && p && p.alive) {
      game.touchAimAngle = this.aim.angle;
      game.touchFire = this.aim.firing && Math.hypot(this.aim.x, this.aim.y) > 0.25;
      // пустой магазин перезаряжается автоматически в game.js по touchFire
    } else {
      game.touchAimAngle = null;
      game.touchFire = false;
    }

    // In build mode the ghost sits in front of the player (or where the aim
    // stick points) and a held stick also confirms the placement.
    if (p && p.alive && p.buildMode) {
      const angle = this.aim.active ? this.aim.angle : p.angle;
      const s = game.worldToScreen(p.x + Math.cos(angle) * 110, p.y + Math.sin(angle) * 110);
      input.mouse.x = s.x;
      input.mouse.y = s.y;
      input.mouse.down = this.aim.active && this.aim.firing;
    }
  }

  // ---------------------------------------------------------------- draw
  draw(ctx, game, w, h) {
    if (!this.enabled) return;
    const p = game?.player;
    ctx.save();
    ctx.lineWidth = 2;
    // sticks
    for (const [role, base] of [['move', this.moveBase], ['aim', this.aimBase]]) {
      const active = role === 'move' ? this.move.active : this.aim.active;
      const v = role === 'move' ? this.move : this.aim;
      ctx.globalAlpha = active ? 0.95 : 0.45;
      ctx.beginPath();
      ctx.arc(base.x, base.y, this.stickR, 0, TAU);
      ctx.fillStyle = 'rgba(10,16,26,0.30)';
      ctx.fill();
      ctx.strokeStyle = 'rgba(255,255,255,0.35)';
      ctx.stroke();
      const kx = base.x + v.x * this.stickR * 0.72;
      const ky = base.y + v.y * this.stickR * 0.72;
      ctx.beginPath();
      ctx.arc(kx, ky, this.stickR * 0.42, 0, TAU);
      ctx.fillStyle = active ? 'rgba(255,209,102,0.85)' : 'rgba(255,255,255,0.55)';
      ctx.fill();
      ctx.globalAlpha = 0.75;
      ctx.fillStyle = 'rgba(255,255,255,0.7)';
      ctx.font = '800 10px system-ui, sans-serif';
      ctx.textAlign = 'center';
      // подпись над стиком: под ним её срезал бы нижний край экрана
      ctx.fillText(role === 'move' ? 'ДВИЖЕНИЕ' : 'ПРИЦЕЛ / ОГОНЬ', base.x, base.y - this.stickR - 8);
    }
    ctx.globalAlpha = 1;

    const drawBtn = (b) => {
      const isBuildMode = !!p?.buildMode;
      const itemButton = b.id === 'medkit' || b.id === 'shield';
      const count = itemButton ? (p?.items?.[b.id] || 0) : 0;
      const using = itemButton && p?.useKind === b.id && p.useT > 0;
      const ready = count > 0;
      const highlight = using ||
        (b.id === 'build' && isBuildMode) ||
        (b.id === 'pick' && p && !isBuildMode && p.picking === 'pickaxe') ||
        (b.id === 'gun' && p && !isBuildMode && p.picking === 'weapon') ||
        (b.id === 'wall' && p && p.buildMode && p.buildPiece === 'wall') ||
        (b.id === 'floor' && p && p.buildMode && p.buildPiece === 'floor') ||
        (b.id === 'ramp' && p && p.buildMode && p.buildPiece === 'ramp');
      ctx.globalAlpha = itemButton && !ready && !using ? 0.68 : 1;
      ctx.beginPath();
      ctx.arc(b.x, b.y, b.r, 0, TAU);
      ctx.fillStyle = highlight ? 'rgba(255,209,102,0.88)' : 'rgba(12,18,28,0.72)';
      ctx.fill();
      ctx.strokeStyle = highlight ? '#fff3cf' : itemButton ? b.color : 'rgba(255,255,255,0.3)';
      ctx.lineWidth = 2;
      ctx.stroke();
      ctx.fillStyle = highlight ? '#241a03' : (itemButton && ready ? b.color : '#eef4fb');
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      if (itemButton) {
        ctx.font = `900 ${Math.max(7, Math.round(b.r * 0.42))}px system-ui, sans-serif`;
        ctx.fillText(b.label, b.x, b.y - b.r * 0.18);
        ctx.font = `900 ${Math.max(8, Math.round(b.r * 0.48))}px system-ui, sans-serif`;
        ctx.fillText(String(count), b.x, b.y + b.r * 0.42);
        if (using) {
          const duration = ITEMS[b.id].useDuration || 1.5;
          const progress = Math.max(0, Math.min(1, 1 - p.useT / duration));
          ctx.strokeStyle = b.color;
          ctx.lineWidth = 3;
          ctx.beginPath();
          ctx.arc(b.x, b.y, b.r - 3, -Math.PI / 2, -Math.PI / 2 + TAU * progress);
          ctx.stroke();
        }
      } else {
        // подпись не должна вылезать за круг: у длинных слов («ОРУЖИЕ») кегль меньше
        let size = Math.round(b.r * 0.44);
        ctx.font = `900 ${size}px system-ui, sans-serif`;
        const maxW = b.r * 1.62;
        while (size > 6 && ctx.measureText(b.label).width > maxW) {
          size -= 1;
          ctx.font = `900 ${size}px system-ui, sans-serif`;
        }
        ctx.fillText(b.label, b.x, b.y + 1);
      }
      ctx.globalAlpha = 1;
    };
    for (const b of this._activeButtons()) drawBtn(b);
    ctx.restore();
  }
}
