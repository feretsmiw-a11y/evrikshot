// Tiny WebAudio synth — every sound is generated, no asset files needed.

class Sfx {
  constructor() {
    this.ctx = null;
    this.master = null;
    this.noiseBuf = null;
    this.muted = false;
    this.volume = 0.6;
  }

  init() {
    if (this.ctx) {
      if (this.ctx.state === 'suspended') this.ctx.resume();
      return;
    }
    const AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) return;
    try {
      this.ctx = new AC();
      this.master = this.ctx.createGain();
      this.master.gain.value = this.muted ? 0 : this._gain();
      this.master.connect(this.ctx.destination);
      this.noiseBuf = this._makeNoise();
    } catch (e) {
      this.ctx = null;
    }
  }

  _gain() {
    // 0…1 из настроек -> тихая кривая, чтобы 100 % не резало слух
    return Math.pow(Math.max(0, Math.min(1, this.volume)), 1.35) * 0.85 + 0.0001;
  }

  setMuted(m) {
    this.muted = !!m;
    if (this.master) this.master.gain.value = this.muted ? 0 : this._gain();
  }

  /** Короткий щелчок интерфейса — им же проверяем громкость в настройках. */
  blip() {
    this.tone({ freq: 880, to: 1180, type: 'triangle', dur: 0.07, gain: 0.12 });
  }

  setVolume(v) {
    this.volume = Math.max(0, Math.min(1, Number(v) || 0));
    if (this.master && !this.muted) this.master.gain.value = this._gain();
  }

  _makeNoise() {
    const len = this.ctx.sampleRate * 1.2;
    const buf = this.ctx.createBuffer(1, len, this.ctx.sampleRate);
    const d = buf.getChannelData(0);
    for (let i = 0; i < len; i++) d[i] = Math.random() * 2 - 1;
    return buf;
  }

  _now() {
    return this.ctx.currentTime;
  }

  tone({ freq = 440, to = null, type = 'sine', dur = 0.15, gain = 0.2, delay = 0, attack = 0.005 }) {
    if (!this.ctx || this.muted) return;
    const t = this._now() + delay;
    const osc = this.ctx.createOscillator();
    const g = this.ctx.createGain();
    osc.type = type;
    osc.frequency.setValueAtTime(freq, t);
    if (to != null) osc.frequency.exponentialRampToValueAtTime(Math.max(20, to), t + dur);
    g.gain.setValueAtTime(0.0001, t);
    g.gain.exponentialRampToValueAtTime(Math.max(0.0001, gain), t + attack);
    g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
    osc.connect(g);
    g.connect(this.master);
    osc.start(t);
    osc.stop(t + dur + 0.03);
  }

  noise({ dur = 0.15, gain = 0.2, type = 'bandpass', freq = 1200, q = 1, delay = 0, sweepTo = null }) {
    if (!this.ctx || this.muted) return;
    const t = this._now() + delay;
    const src = this.ctx.createBufferSource();
    src.buffer = this.noiseBuf;
    const filter = this.ctx.createBiquadFilter();
    filter.type = type;
    filter.frequency.setValueAtTime(freq, t);
    if (sweepTo != null) filter.frequency.exponentialRampToValueAtTime(Math.max(60, sweepTo), t + dur);
    filter.Q.value = q;
    const g = this.ctx.createGain();
    g.gain.setValueAtTime(gain, t);
    g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
    src.connect(filter);
    filter.connect(g);
    g.connect(this.master);
    src.start(t, Math.random() * 0.4);
    src.stop(t + dur + 0.02);
  }

  shoot(kind) {
    switch (kind) {
      case 'shotgun':
        this.noise({ dur: 0.3, gain: 0.5, freq: 900, sweepTo: 160, q: 0.7 });
        this.tone({ freq: 130, to: 45, type: 'square', dur: 0.22, gain: 0.22 });
        break;
      case 'sniper':
        this.noise({ dur: 0.35, gain: 0.45, freq: 2600, sweepTo: 220, q: 0.6 });
        this.tone({ freq: 180, to: 40, type: 'sawtooth', dur: 0.3, gain: 0.2 });
        break;
      case 'smg':
        this.noise({ dur: 0.08, gain: 0.22, freq: 2200, sweepTo: 800, q: 1.2 });
        this.tone({ freq: 320, to: 140, type: 'square', dur: 0.06, gain: 0.09 });
        break;
      case 'rifle':
        this.noise({ dur: 0.12, gain: 0.3, freq: 1800, sweepTo: 500, q: 0.9 });
        this.tone({ freq: 240, to: 80, type: 'square', dur: 0.1, gain: 0.12 });
        break;
      case 'marksman':
        this.noise({ dur: 0.2, gain: 0.36, freq: 2500, sweepTo: 520, q: 0.75 });
        this.tone({ freq: 370, to: 78, type: 'sawtooth', dur: 0.17, gain: 0.14 });
        break;
      case 'crossbow':
        this.noise({ dur: 0.11, gain: 0.2, freq: 1450, sweepTo: 470, q: 1.6 });
        this.tone({ freq: 560, to: 290, type: 'triangle', dur: 0.16, gain: 0.12 });
        break;
      default: // pistol
        this.noise({ dur: 0.11, gain: 0.3, freq: 1600, sweepTo: 500, q: 1 });
        this.tone({ freq: 260, to: 90, type: 'triangle', dur: 0.09, gain: 0.1 });
    }
  }

  hit() {
    this.tone({ freq: 1200, to: 800, type: 'square', dur: 0.05, gain: 0.07 });
  }
  headshot() {
    this.tone({ freq: 1800, to: 1400, type: 'square', dur: 0.07, gain: 0.1 });
  }
  hurt() {
    this.noise({ dur: 0.16, gain: 0.2, freq: 500, q: 0.8 });
    this.tone({ freq: 160, to: 100, type: 'sawtooth', dur: 0.16, gain: 0.1 });
  }
  build() {
    this.tone({ freq: 210, to: 150, type: 'triangle', dur: 0.1, gain: 0.18 });
    this.noise({ dur: 0.12, gain: 0.18, freq: 700, q: 0.8 });
  }
  breakBuild() {
    this.noise({ dur: 0.25, gain: 0.3, freq: 420, sweepTo: 120, q: 0.7 });
  }
  swing() {
    this.noise({ dur: 0.13, gain: 0.14, freq: 900, sweepTo: 300, q: 2 });
  }
  harvest() {
    this.tone({ freq: 420, to: 250, type: 'triangle', dur: 0.09, gain: 0.15 });
    this.noise({ dur: 0.1, gain: 0.16, freq: 1500, q: 1.5 });
  }
  jump() {
    this.tone({ freq: 300, to: 520, type: 'sine', dur: 0.1, gain: 0.08 });
  }
  land() {
    this.noise({ dur: 0.09, gain: 0.1, freq: 300, q: 1 });
  }
  dash() {
    this.noise({ dur: 0.18, gain: 0.12, freq: 900, q: 0.8, sweepTo: 260 });
  }
  reload() {
    this.tone({ freq: 180, type: 'square', dur: 0.06, gain: 0.1 });
    this.tone({ freq: 260, type: 'square', dur: 0.06, gain: 0.1, delay: 0.14 });
    this.tone({ freq: 380, type: 'square', dur: 0.08, gain: 0.1, delay: 0.32 });
  }
  chest() {
    this.tone({ freq: 520, type: 'triangle', dur: 0.12, gain: 0.12 });
    this.tone({ freq: 660, type: 'triangle', dur: 0.12, gain: 0.12, delay: 0.09 });
    this.tone({ freq: 880, type: 'triangle', dur: 0.2, gain: 0.12, delay: 0.18 });
  }
  pickup() {
    this.tone({ freq: 700, to: 1100, type: 'sine', dur: 0.12, gain: 0.12 });
  }
  heal() {
    this.tone({ freq: 392, to: 523, type: 'triangle', dur: 0.12, gain: 0.15 });
    this.tone({ freq: 523, to: 659, type: 'triangle', dur: 0.12, gain: 0.15, delay: 0.1 });
  }
  eliminate() {
    this.tone({ freq: 880, type: 'triangle', dur: 0.1, gain: 0.12 });
    this.tone({ freq: 1170, type: 'triangle', dur: 0.16, gain: 0.12, delay: 0.09 });
  }
  storm() {
    this.noise({ dur: 1.6, gain: 0.09, freq: 240, q: 0.5 });
  }
  win() {
    const notes = [523, 659, 784, 1046];
    notes.forEach((f, i) => this.tone({ freq: f, type: 'triangle', dur: 0.5, gain: 0.16, delay: i * 0.14 }));
    this.tone({ freq: 1046, type: 'sine', dur: 1.2, gain: 0.1, delay: 0.7 });
  }
  lose() {
    const notes = [392, 330, 262, 196];
    notes.forEach((f, i) => this.tone({ freq: f, type: 'triangle', dur: 0.4, gain: 0.14, delay: i * 0.16 }));
  }
}

export const sfx = new Sfx();
