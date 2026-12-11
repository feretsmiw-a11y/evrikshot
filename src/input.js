// Keyboard + mouse state. Uses code-based keys so layouts (RU/EN) don't matter.

const BLOCK = new Set([
  'Space', 'ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown', 'Tab',
  'KeyW', 'KeyA', 'KeyS', 'KeyD',
]);

export class Input {
  constructor(canvas) {
    this.canvas = canvas;
    this.keys = new Set();
    this.pressed = new Set();
    this.released = new Set();
    this.mouse = { x: 0, y: 0, down: false, right: false };
    this.mousePressed = false;
    this.mouseReleased = false;
    this.wheel = 0;
    this.anyInput = false;
    this.onFirstInput = null;
    this.virtual = new Set();   // held keys injected by touch controls
    this.virtualHit = new Set(); // one-shot taps injected by touch controls
    this.touchMode = false;
    this.sensitivity = 1;

    window.addEventListener('keydown', (e) => {
      if (e.repeat) {
        if (BLOCK.has(e.code)) e.preventDefault();
        return;
      }
      if (BLOCK.has(e.code)) e.preventDefault();
      this.keys.add(e.code);
      this.pressed.add(e.code);
      this._first();
    });
    window.addEventListener('keyup', (e) => {
      this.keys.delete(e.code);
      this.released.add(e.code);
    });
    window.addEventListener('blur', () => {
      this.keys.clear();
      this.mouse.down = false;
      this.mouse.right = false;
    });

    const updateMouse = (e) => {
      const rect = canvas.getBoundingClientRect();
      this.mouse.x = e.clientX - rect.left;
      this.mouse.y = e.clientY - rect.top;
    };
    window.addEventListener('mousemove', updateMouse);
    canvas.addEventListener('mousedown', (e) => {
      updateMouse(e);
      if (e.button === 0) {
        this.mouse.down = true;
        this.mousePressed = true;
      }
      if (e.button === 2) this.mouse.right = true;
      this._first();
    });
    window.addEventListener('mouseup', (e) => {
      if (e.button === 0) {
        this.mouse.down = false;
        this.mouseReleased = true;
      }
      if (e.button === 2) this.mouse.right = false;
    });
    canvas.addEventListener('contextmenu', (e) => e.preventDefault());
    canvas.addEventListener('wheel', (e) => {
      e.preventDefault();
      this.wheel += Math.sign(e.deltaY);
    }, { passive: false });
  }

  setSensitivity(k) {
    this.sensitivity = Math.max(0.3, Math.min(2.5, Number(k) || 1));
  }

  _first() {
    if (!this.anyInput) {
      this.anyInput = true;
      this.onFirstInput?.();
    }
  }

  down(code) {
    if (this.virtual.has(code)) return true;
    return this.keys.has(code);
  }
  hit(code) {
    if (this.virtualHit.has(code)) {
      this.virtualHit.delete(code);
      return true;
    }
    return this.pressed.has(code);
  }

  // --- hooks used by the on-screen controls -----------------------------
  setVirtual(code, on) {
    if (on) this.virtual.add(code);
    else this.virtual.delete(code);
  }
  pressOnce(code) {
    this.virtualHit.add(code);
    this.anyInput = true;
  }
  releaseAllVirtual() {
    this.virtual.clear();
    this.virtualHit.clear();
  }
  up(code) {
    return this.released.has(code);
  }
  clear() {
    this.pressed.clear();
    this.released.clear();
    this.virtualHit.clear();
    this.mousePressed = false;
    this.mouseReleased = false;
    this.wheel = 0;
  }
}
