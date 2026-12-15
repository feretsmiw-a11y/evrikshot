// DOM overlay: menu, pause, result screens + announcements.

import { RARITIES } from './weapons.js';

const $ = (id) => document.getElementById(id);

/** Синхронизирует обе статические SVG-иконки кнопки звука и её доступное имя. */
export function syncSoundButton(button, muted) {
  if (!button) return;
  const isMuted = !!muted;
  button.classList.toggle('is-muted', isMuted);
  button.setAttribute('aria-pressed', String(isMuted));
  const label = isMuted ? 'Включить звук' : 'Выключить звук';
  button.setAttribute('aria-label', label);
  button.title = label;
}

/** Сколько секунд после победы идёт взрыв и «ПОБЕДА!», прежде чем появится статистика. */
export const WIN_STATS_DELAY = 10;

export class UI {
  constructor(game) {
    this.game = game;
    this.els = {
      menu: $('menu'),
      hud: $('hud'),
      pause: $('pause'),
      result: $('result'),
      announce: $('announce'),
      health: $('health-fill'),
      shield: $('shield-fill'),
      healthNum: $('health-num'),
      shieldNum: $('shield-num'),
      resultTitle: $('result-title'),
      resultSub: $('result-sub'),
      resultStats: $('result-stats'),
      resultBody: $('result-body'),
      resultCount: $('result-count'),
      resultEpitaph: $('result-epitaph'),
      resultProgress: $('result-progress-fill'),
      resultProgressWrap: $('result-progress'),
      hpName: $('hp-name'),
      resultPanel: document.querySelector('#result .result-panel'),
      resultBtn: $('result-btn'),
      best: $('best-score'),
      pauseBtn: $('pause-btn'),
      soundBtn: $('sound-btn'),
      rarityList: $('rarity-list'),
      stormWarn: $('storm-warn'),
      spectate: $('spectate'),
    };
    this.announceTimer = 0;
    this.buildBestLabel();
    this.buildRarities();
  }

  setTouchUI(on) {
    document.body.classList.toggle('touch', on);
    // On touch devices the two icon buttons stay reachable above the controls.
    const tr = document.querySelector('.top-right');
    if (tr) tr.style.pointerEvents = 'auto';
  }

  buildRarities() {
    const host = this.els.rarityList;
    if (!host) return;
    host.innerHTML = '';
    for (const r of RARITIES) {
      const d = document.createElement('div');
      d.className = 'rarity';
      d.innerHTML = `<span class="dot" style="background:${r.color};box-shadow:0 0 10px ${r.color}"></span><span>${r.label}</span>`;
      host.appendChild(d);
    }
  }

  buildBestLabel() {
    const mode = this.game.mode || 'classic';
    const best = Number(localStorage.getItem(`evrik-best-${mode}`) || localStorage.getItem('evrik-best') || 0);
    if (this.els.best) {
      this.els.best.textContent = best > 0 ? `Рекорд: ${best} убийств` : 'Пока без рекорда';
    }
  }

  showState(state) {
    if (state !== 'won') this.cancelVictorySequence();
    this.els.menu.classList.toggle('hidden', state !== 'menu');
    // Пиксельное небо за меню анимируется только пока меню на экране.
    if (typeof this.onState === 'function') this.onState(state);
    this.els.pause.classList.toggle('hidden', state !== 'paused');
    this.els.result.classList.toggle('hidden', !(state === 'won' || state === 'dead'));
    this.els.hud.classList.toggle('hidden', state === 'menu');
  }

  cancelVictorySequence() {
    if (this._winTimer != null) clearInterval(this._winTimer);
    this._winTimer = null;
    this.els.resultProgressWrap?.classList.add('hidden');
  }

  /** Победа: сначала кинематографичный момент, затем итоги и быстрый реванш. */
  playVictorySequence(game) {
    this.cancelVictorySequence();
    const win = game.state === 'won';
    const result = this.els.result;
    const panel = this.els.resultPanel;
    const body = this.els.resultBody;
    const count = this.els.resultCount;

    // Разрываем старую сцену ДО повторного включения win: иначе CSS FX могли
    // остаться в конечном кадре с прошлой победы и не проиграться заново.
    panel?.classList.remove('win', 'stats-shown');
    result?.classList.remove('win', 'stats-shown');
    if (result) void result.offsetWidth;

    if (!win) {
      body?.classList.remove('waiting');
      body?.classList.add('shown');
      count?.classList.add('hidden');
      if (this.els.resultBtn) this.els.resultBtn.textContent = 'Ещё попытка';
      return;
    }

    result?.classList.add('win');
    panel?.classList.add('win');
    if (panel) void panel.offsetWidth;
    body?.classList.remove('shown');
    body?.classList.add('waiting');
    count?.classList.remove('hidden');
    this.els.resultProgressWrap?.classList.remove('hidden');
    if (this.els.resultProgress) this.els.resultProgress.style.transform = 'scaleX(0)';
    this.els.resultProgressWrap?.setAttribute('aria-valuenow', '0');
    if (this.els.resultBtn) this.els.resultBtn.textContent = 'Показать итоги';

    const started = performance.now();
    const total = WIN_STATS_DELAY;
    const tick = () => {
      if (game.state !== 'won') {
        this.cancelVictorySequence();
        return;
      }
      const left = Math.max(0, total - (performance.now() - started) / 1000);
      const progress = 1 - left / total;
      if (count) count.innerHTML = `ИТОГИ ЧЕРЕЗ <b>${left.toFixed(1)} с</b> · нажми, чтобы открыть`;
      if (this.els.resultProgress) this.els.resultProgress.style.transform = `scaleX(${progress})`;
      this.els.resultProgressWrap?.setAttribute('aria-valuenow', String(Math.round(progress * 100)));
      if (left <= 0) this.revealStats();
    };
    tick();
    this._winTimer = setInterval(tick, 100);
  }

  /** Показать статистику сразу (по клику/Enter), не оставляя старый таймер. */
  revealStats() {
    this.cancelVictorySequence();
    const body = this.els.resultBody;
    if (!body || (!body.classList.contains('waiting') && body.classList.contains('shown'))) return;
    body.classList.remove('waiting');
    body.classList.add('shown');
    this.els.result?.classList.add('stats-shown');
    this.els.resultPanel?.classList.add('stats-shown');
    this.els.resultCount?.classList.add('hidden');
    if (this.game.state === 'won' && this.els.resultBtn) {
      this.els.resultBtn.textContent = 'Играть снова';
    }
  }

  showResult(game) {
    const r = game.result || { place: 1, kills: 0, time: 0 };
    const modeKey = `evrik-best-${game.mode || 'classic'}`;
    const best = Number(localStorage.getItem(modeKey) || 0);
    if (r.kills > best) {
      localStorage.setItem(modeKey, String(r.kills));
      localStorage.setItem('evrik-best', String(Math.max(r.kills, Number(localStorage.getItem('evrik-best') || 0))));
      this.buildBestLabel();
    }
    const win = game.state === 'won';
    this.els.resultTitle.textContent = win ? 'ПОБЕДА!' : 'Ты устранён';
    this.els.resultTitle.className = win ? 'win' : 'lose';
    const mode = this.game.modePreset;
    const diff = this.game.difficultyPreset;
    const tag = [mode?.label, diff?.label].filter(Boolean).join(' · ');
    this.els.resultSub.textContent = win
      ? `Ты последний выживший${tag ? ` · ${tag}` : ''}.`
      : `Место ${r.place} из ${this.game.players.length}${tag ? ` · ${tag}` : ''}.`;
    if (this.els.resultEpitaph) {
      this.els.resultEpitaph.textContent = win
        ? 'Шторм стих. Остров запомнит, что ты не отступил.'
        : '';
    }
    const m = Math.floor(r.time / 60);
    const s = Math.floor(r.time % 60).toString().padStart(2, '0');
    const total = Math.max(1, this.game.players.length);
    const survived = win ? total : Math.max(1, r.place);
    const placeEl = document.getElementById('result-place');
    if (placeEl) placeEl.textContent = String(r.place);
    const capEl = document.getElementById('result-survived');
    if (capEl) capEl.textContent = win ? `1 из ${total} выживших` : `место ${r.place} из ${total}`;
    const barEl = document.getElementById('result-survived-bar');
    if (barEl) barEl.style.width = win ? '100%' : `${Math.round(100 / survived)}%`;
    const st = game.stats || {};
    const acc = Math.round((100 * (st.hits || 0)) / Math.max(1, st.shots || 0));
    this.els.resultStats.innerHTML = `
      <div class="stat"><div class="stat-num">#${r.place}</div><div class="stat-label">МЕСТО</div></div>
      <div class="stat"><div class="stat-num">${r.kills}</div><div class="stat-label">УБИЙСТВА</div></div>
      <div class="stat"><div class="stat-num">${m}:${s}</div><div class="stat-label">ВРЕМЯ</div></div>
      <div class="stat"><div class="stat-num">${acc}%</div><div class="stat-label">ТОЧНОСТЬ</div></div>
      <div class="stat"><div class="stat-num">${Math.round(st.damage || 0)}</div><div class="stat-label">УРОН</div></div>
      <div class="stat"><div class="stat-num">${Math.round(st.built || 0)}</div><div class="stat-label">ПОСТРОЕК</div></div>
    `;
    this.els.resultBtn.textContent = win ? 'Играть снова' : 'Ещё попытка';
    this.playVictorySequence(game);
  }

  update(game) {
    const p = game.player;
    if (!p) return;
    const hp = Math.max(0, Math.round(p.hp));
    const sh = Math.max(0, Math.round(p.shield));
    this.els.health.style.width = `${(hp / p.maxHp) * 100}%`;
    this.els.shield.style.width = `${(sh / p.maxShield) * 100}%`;
    this.els.healthNum.textContent = hp;
    this.els.shieldNum.textContent = sh;
    if (this.els.hpName && this.els.hpName.textContent !== (p.name || 'Ты')) {
      this.els.hpName.textContent = p.name || 'Ты';
    }
    this.els.hud.classList.toggle('low', hp < 30);

    // storm warning
    const s = game.storm;
    if (p.inStorm && p.alive) {
      this.els.stormWarn.classList.remove('hidden');
      this.els.stormWarn.textContent = 'ТЫ В ШТОРМЕ — БЕГИ К ЦЕНТРУ!';
    } else {
      this.els.stormWarn.classList.add('hidden');
    }
    // В портрете предупреждение ставим под объявлениями: по центру оно
    // ложилось на миникарту, а внизу — на кнопки управления.
    const warnTop = this.renderer?.hudStormWarnTop?.() || 0;
    this.els.stormWarn.style.top = warnTop ? `${Math.round(warnTop)}px` : '';
    this.els.spectate.classList.toggle('hidden', p.alive);
  }

  announce(ev) {
    const el = this.els.announce;
    // Объявление держим ПОД карточкой шторма: на телефоне оно ложилось
    // на цифры и полосы HUD. Позицию считает рендерер (_hudTop).
    const top = this.renderer?.hudAnnounceTop?.();
    if (top) el.style.top = `${Math.round(top)}px`;
    el.innerHTML = `<div class="announce-title" style="color:${ev.color}">${ev.text}</div>${ev.sub ? `<div class="announce-sub">${ev.sub}</div>` : ''}`;
    el.classList.remove('show');
    // reflow for restart animation
    void el.offsetWidth;
    el.classList.add('show');
    clearTimeout(this._annTimer);
    this._annTimer = setTimeout(() => el.classList.remove('show'), 2400);
  }
}
