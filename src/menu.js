// Меню и настройки: режимы, сложность, звук, чувствительность, качество.
//
// Вся разметка меню живёт в index.html; здесь — только состояние и поведение,
// чтобы стили и текст правились в одном месте.

import {
  settings, MODES, DIFFICULTIES, QUALITY, FPS_LIMITS, MAPS, SEASONS,
} from './settings.js';

const $ = (id) => document.getElementById(id);

// Инлайн-SVG иконки: эмодзи есть не на каждой системе (на Linux без Noto Color
// Emoji они превращаются в пустые квадраты), а SVG рисуется всегда одинаково.
const ICONS = {
  island: '<path d="M3 17c3-4 7-5 9-3s5 1 8-2"/><circle cx="17" cy="7" r="2.4"/><path d="M3 21h18"/>',
  bolt: '<path d="M13 2 4 14h6l-1 8 9-12h-6z"/>',
  bricks: '<rect x="3" y="4" width="8" height="6" rx="1"/><rect x="13" y="4" width="8" height="6" rx="1"/><rect x="3" y="14" width="8" height="6" rx="1"/><rect x="13" y="14" width="8" height="6" rx="1"/>',
  target: '<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="3.4"/><path d="M12 1v4M12 19v4M1 12h4M19 12h4"/>',
  leaf: '<path d="M20 4C10 4 4 9 4 16c0 2 1 4 1 4s2-8 15-11c-9 5-11 10-11 10"/>',
  swords: '<path d="M4 4h3l10 10-2 2L5 6z"/><path d="M20 4h-3L7 14l2 2L19 6z"/><path d="M4 20l3-3M20 20l-3-3"/>',
  fire: '<path d="M12 2c1 5 6 6 6 11a6 6 0 0 1-12 0c0-3 2-4 2-7 2 1 3 3 3 5 1-2 1-6 1-9z"/>',
};
const svg = (name) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">${ICONS[name] || ''}</svg>`;


function el(tag, cls, html) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (html != null) n.innerHTML = html;
  return n;
}

export class MenuUI {
  constructor({ game, renderer, sfx: audio, touch, onPlay, onBack }) {
    this.game = game;
    this.renderer = renderer;
    this.audio = audio;
    this.touch = touch;
    this.onPlay = onPlay;
    this.onBack = onBack;
    this.tab = 'play';

    this.buildModeCards();
    this.buildDifficultyCards();
    this.buildMapCards();
    this.buildQualityOptions();
    this.buildFpsOptions();
    this.applyFpsLabels();
    // поворот телефона меняет ширину кнопок — подпись пересчитываем
    window.addEventListener('resize', () => this.applyFpsLabels());
    this.buildBindings();
    this.refresh();
    settings.on(() => this.refresh());
  }

  // ------------------------------------------------------------- построение
  buildModeCards() {
    const host = $('mode-list');
    if (!host) return;
    host.innerHTML = '';
    [...Object.values(MODES)].forEach((m, i) => {
      const card = el('button', 'pick-card');
      // «лесенка» появления: каждая карточка въезжает чуть позже предыдущей
      card.style.setProperty('--i', String(i));
      card.dataset.mode = m.id;
      card.type = 'button';
      card.innerHTML = `
        <span class="pick-icon">${svg(m.icon)}</span>
        <span class="pick-body">
          <b>${m.label}</b>
          <small>${m.desc}</small>
        </span>
        <span class="pick-mark">✓</span>`;
      card.addEventListener('click', () => this.pick('mode', m.id));
      host.appendChild(card);
    });
  }

  buildDifficultyCards() {
    const host = $('difficulty-list');
    if (!host) return;
    host.innerHTML = '';
    [...Object.values(DIFFICULTIES)].forEach((d, i) => {
      const card = el('button', `pick-card diff-${d.id}`);
      card.style.setProperty('--i', String(i));
      card.dataset.difficulty = d.id;
      card.type = 'button';
      card.innerHTML = `
        <span class="pick-icon">${svg(d.icon)}</span>
        <span class="pick-body"><b>${d.label}</b><small>${d.desc}</small></span>
        <span class="pick-mark">✓</span>`;
      card.addEventListener('click', () => this.pick('difficulty', d.id));
      host.appendChild(card);
    });
  }

  /** Карты: зелёный остров, снежный остров и метель (зима — 2.3.0). */
  buildMapCards() {
    const host = $('map-list');
    if (!host) return;
    host.innerHTML = '';
    [...Object.values(MAPS)].forEach((m, i) => {
      const season = SEASONS[m.season] || SEASONS.summer;
      const card = el('button', `pick-card map-card-${m.season.replace('_', '-')}`);
      card.style.setProperty('--i', String(i));
      card.dataset.map = m.id;
      card.type = 'button';
      card.innerHTML = `
        <span class="pick-icon">${svg(m.icon)}</span>
        <span class="pick-body">
          <b>${m.label}<span class="map-season">${season.label}</span></b>
          <small>${m.desc}</small>
        </span>
        <span class="pick-mark">✓</span>`;
      card.addEventListener('click', () => this.pick('map', m.id));
      host.appendChild(card);
    });
  }

  buildQualityOptions() {
    const host = $('quality-list');
    if (!host) return;
    host.innerHTML = '';
    for (const q of Object.values(QUALITY)) {
      const b = el('button', 'seg', q.label);
      b.type = 'button';
      b.dataset.quality = q.id;
      b.addEventListener('click', () => this.pick('quality', q.id));
      host.appendChild(b);
    }
  }

  buildFpsOptions() {
    const host = $('fps-list');
    if (!host) return;
    host.innerHTML = '';
    for (const f of FPS_LIMITS) {
      const b = el('button', 'seg', f.label);
      b.type = 'button';
      b.dataset.fps = f.id;
      // на узком экране подпись короткая (∞), но с тем же смыслом
      if (f.short) {
        b.dataset.short = f.short;
        b.dataset.full = f.label;
        b.title = f.label;
        b.setAttribute('aria-label', f.label);
      }
      b.addEventListener('click', () => this.pick('fpsLimit', f.id));
      host.appendChild(b);
    }
  }

  /**
   * «Без лимита» длиннее цифр: на очень узком телефоне (≤359 px) слово не
   * влезает в кнопку даже мелким кеглем. Там показываем «∞», смысл сохраняем
   * в title/aria-label. Пересчитывается при повороте экрана.
   */
  applyFpsLabels() {
    const narrow = window.innerWidth < 360;
    for (const b of document.querySelectorAll('#fps-list .seg[data-short]')) {
      const target = narrow ? b.dataset.short : b.dataset.full;
      if (b.textContent !== target) b.textContent = target;
    }
  }

  buildBindings() {
    const vol = $('volume-range');
    if (vol) {
      vol.addEventListener('input', () => {
        settings.set('volume', Number(vol.value) / 100);
        this.audio?.setVolume(settings.get('volume'));
        this.audio?.blip?.();
        this.refresh();
      });
    }
    const sens = $('sens-range');
    if (sens) {
      sens.addEventListener('input', () => {
        settings.set('sensitivity', Number(sens.value) / 100);
        this.applySensitivity();
        this.refresh();
      });
    }
    const target = $('target-range');
    if (target) {
      target.addEventListener('input', () => {
        settings.set('targetFps', Number(target.value));
        this.refresh();
      });
    }
    // Тумблеры меню и панели «Все настройки» с паузы. Панель самой паузы
    // (#pause) обрабатывает main.js — иначе клик срабатывает дважды и значение
    // возвращается назад: «выбираю одно, а получается другое».
    for (const btn of document.querySelectorAll('#tab-settings [data-toggle], #pause-settings [data-toggle]')) {
      btn.addEventListener('click', () => {
        const key = btn.dataset.toggle;
        const on = settings.toggle(key);
        if (key === 'muted') this.audio?.setMuted(on);
        this.apply();
        this.refresh();
      });
    }
    for (const tab of document.querySelectorAll('[data-tab]')) {
      if (tab.tagName !== 'BUTTON') continue;
      tab.addEventListener('click', () => this.setTab(tab.dataset.tab));
    }
    // Клавиши-цифры выбирают режим, F1/F2 — сложность (мышь тоже работает).
    window.addEventListener('keydown', (e) => {
      if (this.game.state !== 'menu' || e.repeat) return;
      const modes = Object.keys(MODES);
      const diffs = Object.keys(DIFFICULTIES);
      if (e.code === 'Tab') {
        e.preventDefault();
        this.setTab(this.tab === 'settings' ? 'play' : 'settings');
      } else if (/^(Digit|Numpad)[1-4]$/.test(e.code)) {
        const i = Number(e.code.slice(-1)) - 1;
        if (this.tab === 'play') this.pick('mode', modes[i]);
      } else if (e.code === 'F1' || e.code === 'F2' || e.code === 'F3') {
        // Код функции в браузере — 'F1', а не 'KeyF1'.
        e.preventDefault();
        this.pick('difficulty', diffs[Number(e.code.slice(1)) - 1]);
      }
    });
    const vol2 = $('volume-range-2');
    if (vol2) {
      vol2.addEventListener('input', () => {
        settings.set('volume', Number(vol2.value) / 100);
        this.audio?.setVolume(settings.get('volume'));
        this.refresh();
      });
    }
    const q2 = $('quality-list-2');
    if (q2) {
      for (const q of Object.values(QUALITY)) {
        const b = el('button', 'seg', q.label);
        b.type = 'button';
        b.dataset.quality = q.id;
        b.addEventListener('click', () => this.pick('quality', q.id));
        q2.appendChild(b);
      }
    }
    for (const b of document.querySelectorAll('[data-diff-step]')) {
      b.addEventListener('click', () => {
        const diffs = Object.keys(DIFFICULTIES);
        const cur = diffs.indexOf(settings.get('difficulty'));
        const next = (cur + (b.dataset.diffStep === '1' ? 1 : -1) + diffs.length) % diffs.length;
        this.pick('difficulty', diffs[next]);
      });
    }
  }

  // ---------------------------------------------------------------- действия
  pick(key, id) {
    settings.set(key, id);
    // повторный выбор той же карточки не должен перезапускать «дыхание» —
    // перезапускаем анимацию появления только когда выбор реально сменился
    const changed = this._lastPick !== `${key}:${id}`;
    this._lastPick = `${key}:${id}`;
    this.apply();
    this.refresh({ replay: changed });
  }

  setTab(tab) {
    this.tab = tab;
    const play = $('tab-play');
    const opts = $('tab-settings');
    if (play) play.classList.toggle('hidden', tab !== 'play');
    if (opts) opts.classList.toggle('hidden', tab !== 'settings');
    for (const t of document.querySelectorAll('[data-tab]')) {
      t.classList.toggle('active', t.dataset.tab === tab);
    }
    // Кнопка «Играть» видна только на вкладке игры.
    $('play-btn')?.classList.toggle('hidden', tab !== 'play');
  }

  applySensitivity() {
    this.touch.sensitivity = settings.get('sensitivity');
    this.game.input?.setSensitivity?.(settings.get('sensitivity'));
  }

  apply() {
    settings.apply(this.game, this.renderer);
    this.applySensitivity();
  }

  // ------------------------------------------------------------ отрисовка
  /**
   * Обновить выделение карточек и подписи.
   * replay=true перезапускает анимацию «галочки» у вновь выбранной карточки —
   * без этого CSS-анимация не играет повторно, если карточка уже была выбрана.
   */
  refresh({ replay = false } = {}) {
    const v = settings.values || {};
    const markSel = (el, on) => {
      const was = el.classList.contains('sel');
      el.classList.toggle('sel', on);
      if (on && replay && el !== this._lastSel) {
        const mark = el.querySelector('.pick-mark');
        if (mark) {
          mark.style.animation = 'none';
          void mark.offsetWidth; // сброс кадра — иначе анимация не перезапустится
          mark.style.animation = '';
        }
      }
      if (on) this._lastSel = el;
      return was;
    };
    for (const c of document.querySelectorAll('[data-mode]')) {
      markSel(c, c.dataset.mode === v.mode);
    }
    for (const c of document.querySelectorAll('[data-difficulty]')) {
      markSel(c, c.dataset.difficulty === v.difficulty);
    }
    for (const c of document.querySelectorAll('[data-map]')) {
      markSel(c, c.dataset.map === v.map);
    }
    for (const b of document.querySelectorAll('[data-quality]')) {
      b.classList.toggle('active', b.dataset.quality === v.quality);
    }
    const vol = $('volume-range');
    if (vol && document.activeElement !== vol) vol.value = String(Math.round(v.volume * 100));
    for (const id of ['volume-out', 'volume-out-2']) {
      const out = $(id);
      if (out) out.textContent = `${Math.round(v.volume * 100)}%`;
    }
    const vol2 = $('volume-range-2');
    if (vol2 && document.activeElement !== vol2) vol2.value = String(Math.round(v.volume * 100));
    const sens = $('sens-range');
    if (sens && document.activeElement !== sens) sens.value = String(Math.round(v.sensitivity * 100));
    const sensOut = $('sens-out');
    if (sensOut) sensOut.textContent = `${Math.round(v.sensitivity * 100)}%`;

    for (const b of document.querySelectorAll('[data-fps]')) {
      b.classList.toggle('active', b.dataset.fps === v.fpsLimit);
    }
    const target = $('target-range');
    if (target && document.activeElement !== target) target.value = String(Math.round(v.targetFps));
    const targetOut = $('target-out');
    if (targetOut) targetOut.textContent = String(Math.round(v.targetFps));

    for (const btn of document.querySelectorAll('[data-toggle]')) {
      const on = !!v[btn.dataset.toggle];
      btn.classList.toggle('on', on);
      btn.setAttribute('aria-checked', on ? 'true' : 'false');
      const knob = btn.querySelector('.switch-knob');
      if (knob) knob.textContent = on ? 'ВКЛ' : 'ВЫКЛ';
    }

    const mode = MODES[v.mode] || MODES.classic;
    const diff = DIFFICULTIES[v.difficulty] || DIFFICULTIES.normal;
    const summary = $('mode-summary');
    if (summary) summary.innerHTML = `<b>${mode.label}</b> · ${diff.label}`;
    const playLabel = $('play-mode');
    if (playLabel) playLabel.textContent = `${mode.short} · ${diff.short}`;
    if ($('sound-btn')) $('sound-btn').textContent = v.muted || v.volume === 0 ? '🔇' : '🔊';
  }
}
