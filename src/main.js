import { Game } from './game.js';
import { Renderer } from './render.js';
import { Input } from './input.js';
import { UI } from './ui.js';
import { sfx } from './audio.js';
import { TouchControls } from './touch.js';
import { buildFavicons, iconPNG } from './icons.js';
import { mountFlowerMarks } from './brand.js';
import { PixelScene } from './pixelbg.js';
import { registerServiceWorker, injectManifest, setupInstallPrompt, isIOS, isStandalone, isNativeApp } from './pwa.js';
import { settings } from './settings.js';
import { MenuUI } from './menu.js';
import { playIntro } from './intro.js';

const canvas = document.getElementById('game');
const renderer = new Renderer(canvas);
const input = new Input(canvas);
const game = new Game(sfx);
const ui = new UI(game);
ui.renderer = renderer;   // HUD-геометрия (например, куда ставить объявления)
const touch = new TouchControls(input, canvas);
game.touchMode = false;

// Настройки применяем до первого матча: режим/сложность влияют на спавн.
settings.apply(game, renderer);
game.particles.scale = renderer.particleScale ?? 1;

// Логотип: цветок в меню и в заставке — один контур на все платформы.
mountFlowerMarks();

// ------------------------------------------------------------------ PWA
buildFavicons();
injectManifest(iconPNG);
// В APK сервис-воркер не нужен и мешает обновлениям — см. isNativeApp().
registerServiceWorker('2.7.0');
const install = setupInstallPrompt();
document.addEventListener('app-installable', () => {
  document.getElementById('install-btn')?.classList.remove('hidden');
});
if (isIOS() && !isStandalone()) {
  document.getElementById('ios-hint')?.classList.remove('hidden');
}

document.getElementById('install-btn')?.addEventListener('click', async () => {
  const ok = await install.prompt();
  if (ok) document.getElementById('install-btn').classList.add('hidden');
});

game.attachInput(input);
input.onFirstInput = () => sfx.init();

function resize() {
  renderer.resize();
  touch.layout();
}
window.addEventListener('resize', resize);
window.addEventListener('orientationchange', () => setTimeout(resize, 120));
window.visualViewport?.addEventListener('resize', resize);
resize();

window.addEventListener('keydown', (e) => {
  // F4, потому что F1–F3 выбирают сложность в меню.
  if (e.code === 'F4') {
    e.preventDefault();
    settings.toggle('showFps');
  }
});

// ------------------------------------------------------------------ menu / flow
// Touch controls: enable on coarse pointers, and allow forcing them.
touch.enable(touch.isTouchDevice);
game.touchMode = touch.enabled;
document.body.classList.toggle('touch', touch.enabled);
input.touchMode = touch.enabled;
ui.setTouchUI(touch.enabled);

const touchBtn = document.getElementById('touch-btn');
if (touchBtn) {
  touchBtn.classList.toggle('hidden', !touch.enabled);
  touchBtn.addEventListener('click', () => {
    const on = !touch.enabled;
    touch.enable(on);
    game.touchMode = on;
    input.touchMode = on;
    document.body.classList.toggle('touch', on);
    ui.setTouchUI(on);
    touchBtn.textContent = on ? 'Сенсор' : 'Мышь';
    touchBtn.classList.toggle('on', on);
  });
  touchBtn.textContent = 'Сенсор';
  touchBtn.classList.toggle('on', touch.enabled);
}

// Pointer plumbing for the on-screen controls.
const onDown = (e) => {
  if (!touch.enabled) return;
  if (touch.handleDown(e.pointerId, e.clientX, e.clientY)) {
    e.preventDefault();
  }
};
canvas.addEventListener('pointerdown', onDown);
window.addEventListener('pointermove', (e) => {
  if (!touch.enabled) return;
  touch.handleMove(e.pointerId, e.clientX, e.clientY);
});
window.addEventListener('pointerup', (e) => touch.handleUp(e.pointerId));
window.addEventListener('pointercancel', (e) => touch.handleUp(e.pointerId));
document.addEventListener('touchmove', (e) => {
  if (touch.enabled) e.preventDefault();
}, { passive: false });

/** На телефоне просим полноэкранный режим и прячем адресную строку. */
function enterImmersive() {
  const el = document.documentElement;
  const want = el.requestFullscreen || el.webkitRequestFullscreen;
  if (!want || document.fullscreenElement) return;
  want.call(el).then(() => {
    screen.orientation?.lock?.('landscape').catch(() => {});
  }).catch(() => {});
}

/**
 * Ошибка при старте матча не должна выглядеть как «выкинуло из игры»:
 * показываем внятное сообщение с кнопкой возврата и пишем детали в консоль.
 * Самая частая причина — старый кэш или несовместимая карта в настройках.
 */
function showCrashPanel(err) {
  try { console.error('ЭВРИКШОТ: сбой при запуске матча', err); } catch (e) { /* ignore */ }
  let panel = document.getElementById('crash');
  if (!panel) {
    panel = document.createElement('div');
    panel.id = 'crash';
    panel.className = 'crash';
    panel.innerHTML = `
      <div class="crash-card">
        <h2>Не удалось начать матч</h2>
        <p class="crash-msg"></p>
        <p class="crash-hint">Попробуй другую карту или перезапусти игру. Если не помогает — обнови приложение.</p>
        <div class="crash-actions">
          <button type="button" class="btn btn-primary" data-crash="retry">Попробовать снова</button>
          <button type="button" class="btn" data-crash="menu">В меню</button>
        </div>
      </div>`;
    document.body.appendChild(panel);
    panel.addEventListener('click', (e) => {
      const action = e.target?.dataset?.crash;
      if (!action) return;
      panel.classList.add('hidden');
      if (action === 'menu') {
        game.reset();
        ui.showState('menu');
      } else {
        startGame();
      }
    });
  }
  const msg = panel.querySelector('.crash-msg');
  if (msg) msg.textContent = err?.message ? String(err.message).slice(0, 240) : 'неизвестная ошибка';
  panel.classList.remove('hidden');
  ui.showState('menu');
}

function startGame() {
  try {
    sfx.init();
    if (touch.enabled) enterImmersive();
    input.releaseAllVirtual();
    game.applyConfig(settings.gameConfig());
    game.begin();
    document.getElementById('crash')?.classList.add('hidden');
    ui.showState('playing');
    input.clear();
  } catch (err) {
    // карта могла оказаться битой в localStorage — тогда откатываемся на дефолт
    const cfg = settings.gameConfig();
    if (cfg.map !== 'green') {
      settings.set('map', 'green');
      try { game.applyConfig(settings.gameConfig()); game.begin(); ui.showState('playing'); return; } catch (e2) { showCrashPanel(e2); return; }
    }
    showCrashPanel(err);
  }
}

// Любая необработанная ошибка тоже показывается человеку: молчаливый вылет
// («выкинуло из игры») невозможно ни понять, ни сообщить о нём.
window.addEventListener('error', (e) => {
  const msg = String(e?.message || '');
  // аудио/сеть/расширения браузера не ломают игру — их только пишем в консоль
  if (!msg || /AudioContext|play\(\)|net::|Failed to fetch|Script error/i.test(msg)) return;
  showCrashPanel(e?.error || new Error(msg));
});
window.addEventListener('unhandledrejection', (e) => {
  const msg = String(e?.reason?.message || e?.reason || '');
  if (!msg || /AudioContext|play\(\)|net::|Failed to fetch/i.test(msg)) return;
  showCrashPanel(e.reason instanceof Error ? e.reason : new Error(msg));
});

// Заставка идёт ПЕРЕД меню: меню уже собрано и стоит под оверлеем, поэтому
// переход получается бесшовным — заставка гаснет, меню на месте.
playIntro().then(() => ui.showState('menu'));
document.getElementById('menu').classList.add('hidden');

// Пиксельное небо за меню (2.7.0): сцена на canvas, анимация включается только
// когда меню на экране — в бою она не тратит ни одного кадра.
const menuBgCanvas = document.getElementById('menu-bg');
const menuScene = menuBgCanvas ? new PixelScene(menuBgCanvas) : null;
function syncMenuScene(state) {
  if (!menuScene) return;
  if (state === 'menu') menuScene.start();
  else menuScene.stop();
}
ui.onState = syncMenuScene;

const menu = new MenuUI({
  game, renderer, sfx, touch,
  onPlay: () => {},
  onBack: () => ui.showState('menu'),
});
document.getElementById('menu').addEventListener('pointerdown', () => sfx.init(), { once: true });

document.getElementById('play-btn').addEventListener('click', startGame);
document.getElementById('result-menu-btn').addEventListener('click', () => {
  ui.showState('menu');
  game.reset();
  ui.buildBestLabel();
  menu.refresh();
});
// Клик по фону победы — статистика сразу, не дожидаясь десяти секунд.
document.getElementById('result').addEventListener('click', (e) => {
  if (game.state === 'won' && e.target.id !== 'result-btn' && e.target.id !== 'result-menu-btn') {
    ui.revealStats();
  }
});
document.getElementById('result-btn').addEventListener('click', () => {
  // Сначала «Ещё раз», если статистика уже показана, иначе — просто раскрыть её.
  if (game.state === 'won' && ui.els.resultBody?.classList.contains('waiting')) {
    ui.revealStats();
    return;
  }
  ui.showState('menu');
  game.reset();
  ui.buildBestLabel();
});

// ------------------------------------------------------------------ пауза
// Живые данные паузы: карточки статистики, режим и ползунок громкости.
const pauseVolume = document.getElementById('pause-volume');
const pauseVolumeOut = document.getElementById('pause-volume-out');
const pauseStats = document.getElementById('pause-stats');
const pauseMode = document.getElementById('pause-mode');

function fillPause() {
  if (!pauseStats) return;
  const p = game.player;
  const st = game.stats || {};
  const acc = Math.round((100 * (st.hits || 0)) / Math.max(1, st.shots || 0));
  const cells = [
    [game.kills, 'УБИЙСТВА', 'var(--gold)'],
    [`#${game.aliveCount}`, 'ЖИВЫХ', '#fff'],
    [`${acc}%`, 'ТОЧНОСТЬ', '#7CFFA0'],
    [Math.round(p?.hp || 0), 'ЗДОРОВЬЕ', '#ff9d9d'],
    [Math.round(st.damage || 0), 'УРОН', '#ffbe96'],
    [Math.round(game.time || 0) ? `${Math.floor(game.time / 60)}:${String(Math.floor(game.time % 60)).padStart(2, '0')}` : '0:00', 'ВРЕМЯ', '#96d2ff'],
  ];
  pauseStats.innerHTML = cells.map(([v, l, c]) =>
    `<div class="pause-stat"><b style="color:${c}">${v}</b><span>${l}</span></div>`).join('');
  const mode = game.modePreset;
  const diff = game.difficultyPreset;
  if (pauseMode) pauseMode.textContent = [mode?.short || mode?.label, diff?.label].filter(Boolean).join(' · ');
  const vol = Math.round((game.settings?.get('volume') ?? 0.6) * 100);
  if (pauseVolume && document.activeElement !== pauseVolume) pauseVolume.value = String(vol);
  if (pauseVolumeOut) pauseVolumeOut.textContent = `${vol}%`;
  for (const btn of document.querySelectorAll('#pause [data-toggle]')) {
    const on = !!game.settings?.get(btn.dataset.toggle);
    btn.classList.toggle('on', on);
    btn.setAttribute('aria-checked', on ? 'true' : 'false');
    const knob = btn.querySelector('.switch-knob');
    if (knob) knob.textContent = on ? 'ВКЛ' : 'ВЫКЛ';
  }
}

pauseVolume?.addEventListener('input', () => {
  const v = Number(pauseVolume.value) / 100;
  game.settings.set('volume', v);
  sfx.setVolume(v);
  if (v > 0) { game.settings.set('muted', false); sfx.setMuted(false); }
  if (pauseVolumeOut) pauseVolumeOut.textContent = `${Math.round(v * 100)}%`;
  fillPause();
});
for (const btn of document.querySelectorAll('#pause [data-toggle]')) {
  btn.addEventListener('click', () => {
    const key = btn.dataset.toggle;
    const on = game.settings.toggle(key);
    if (key === 'muted') sfx.setMuted(on);
    fillPause();
  });
}
// Громкость с клавиатуры работает и в бою, и на паузе.
window.addEventListener('keydown', (e) => {
  if (game.state !== 'playing' && game.state !== 'paused') return;
  if (e.code === 'KeyM') {
    const on = game.settings.toggle('muted');
    sfx.setMuted(on);
    fillPause();
  }
  if (e.code === 'BracketLeft' || e.code === 'BracketRight') {
    const v = Math.min(1, Math.max(0, (game.settings.get('volume') ?? 0.6) + (e.code === 'BracketRight' ? 0.1 : -0.1)));
    game.settings.set('volume', v);
    sfx.setVolume(v);
    sfx.setMuted(v <= 0);
    fillPause();
  }
});

// Pause
function togglePause(force) {
  if (game.state !== 'playing' && game.state !== 'paused') return;
  const pause = force ?? game.state === 'playing';
  if (pause && game.state === 'playing') {
    game.state = 'paused';
    touch.handleUp(-1);
    touch.pointers.clear();
    input.releaseAllVirtual();
    ui.showState('paused');
    fillPause();
  } else if (game.state === 'paused') {
    game.state = 'playing';
    ui.showState('playing');
    input.releaseAllVirtual();
    last = performance.now();
  }
}
document.getElementById('resume-btn').addEventListener('click', () => togglePause(false));
document.getElementById('quit-btn').addEventListener('click', () => {
  game.reset();
  ui.showState('menu');
});
document.getElementById('pause-btn').addEventListener('click', () => togglePause(true));

const pauseSettings = document.getElementById('pause-settings');
const pausePanel = document.getElementById('pause');
document.getElementById('pause-settings-btn').addEventListener('click', () => {
  pauseSettings.classList.remove('hidden');
  pausePanel.classList.add('hidden');
  menu.refresh();
});
document.getElementById('pause-settings-done').addEventListener('click', () => {
  pauseSettings.classList.add('hidden');
  if (game.state === 'paused') pausePanel.classList.remove('hidden');
  menu.apply();
  menu.setTab('play');
});
document.getElementById('sound-btn').addEventListener('click', () => {
  const muted = settings.toggle('muted');
  sfx.setMuted(muted);
  document.getElementById('sound-btn').textContent = muted ? '🔇' : '🔊';
});

window.addEventListener('keydown', (e) => {
  if (e.code === 'Enter' || e.code === 'NumpadEnter') {
    if (game.state === 'won' && ui.els.resultBody?.classList.contains('waiting')) {
      ui.revealStats();       // сначала показать статистику, только потом — «ещё раз»
      return;
    }
    if (game.state === 'menu') startGame();
    else if (game.state === 'won' || game.state === 'dead') {
      ui.showState('menu');
      game.reset();
      ui.buildBestLabel();
    }
    return;
  }
  if (e.code === 'Escape' || e.code === 'KeyP') {
    if (game.state === 'paused') togglePause(false);
    else if (game.state === 'playing') togglePause(true);
  }
});

// Android-кнопка «Назад»: MainActivity спрашивает, что делать. Во время матча —
// пауза, в паузе — продолжить, после матча — в меню, в меню — выйти из приложения.
window.__evrikBack = () => {
  if (game.state === 'playing') { togglePause(true); return 'handled'; }
  if (game.state === 'paused') { togglePause(false); return 'handled'; }
  if (game.state === 'won' || game.state === 'dead') {
    ui.showState('menu');
    game.reset();
    ui.buildBestLabel();
    return 'handled';
  }
  return 'exit';
};

// ------------------------------------------------------------------ loop
let last = performance.now();
let acc = 0;
const STEP = 1 / 60;
let fpsSmooth = 60;
let nextFrameAt = 0;          // ограничитель кадра из настроек
let displayInterval = 1000 / 60;  // измеренная герцовка экрана (мс на кадр)

/** Оценка герцовки экрана: короткий зонд на rAF, без отрисовки. */
(function probeRefreshRate() {
  if (typeof requestAnimationFrame !== 'function') return;
  const samples = [];
  let prev = 0;
  const tick = (t) => {
    if (prev) samples.push(t - prev);
    prev = t;
    if (samples.length < 30) requestAnimationFrame(tick);
    else {
      const sorted = samples.slice(5).sort((a, b) => a - b);
      const median = sorted[Math.floor(sorted.length / 2)];
      if (median > 2 && median < 60) displayInterval = median;
    }
  };
  requestAnimationFrame(tick);
})();
let slowFrames = 0;           // счётчик просадок для авто-качества

/** Авто-качество: при длительной просадке fps сами снижаем детализацию. */
function autoQualityTick(dt) {
  if (!settings.get('autoQuality') || game.state !== 'playing') { slowFrames = 0; return; }
  const target = settings.get('targetFps') || 60;
  if (fpsSmooth < target * 0.78) slowFrames += dt;
  else slowFrames = Math.max(0, slowFrames - dt * 0.6);
  if (slowFrames < 3) return;
  slowFrames = 0;
  if (settings.get('quality') === 'high') settings.set('quality', 'medium');
  else if (settings.get('quality') === 'medium') settings.set('quality', 'low');
  else return;
  settings.apply(game, renderer);
  game.particles.scale = renderer.particleScale ?? 1;
  ui.announce?.({ text: `Детализация снижена: ${settings.get('quality') === 'low' ? 'низкая' : 'средняя'}`, color: '#ffd166' });
}

function frame(now) {
  let dt = (now - last) / 1000;
  last = now;
  if (dt > 0.25) dt = 0.25;
  if (dt < 0) dt = 0;
  fpsSmooth += (1 / Math.max(0.0001, dt) - fpsSmooth) * 0.05;
  autoQualityTick(dt);

  if (game.state === 'playing') {
    acc += dt;
    let iterations = 0;
    while (acc >= STEP && iterations < 5) {
      game.update(STEP);
      acc -= STEP;
      iterations++;
    }
    if (iterations >= 5) acc = 0;
  } else {
    acc = 0;
    if (game.state !== 'menu') game.particles.update(dt * 0.2);
  }

  // Flush announcements
  if (game.events.length) {
    for (const ev of game.events) {
      if (ev.type === 'announce') ui.announce(ev);
    }
    game.events.length = 0;
  }

  touch.sync(game);
  renderer.draw(game, dt, touch);
  if (game.state === 'playing') ui.update(game);

  if (game.state === 'won' || game.state === 'dead') {
    if (!ui._resultShown) {
      ui._resultShown = true;
      ui.showResult(game);
      ui.showState(game.state);
    }
  } else {
    ui._resultShown = false;
  }

  if (settings.get('showFps')) {
    const ctx = renderer.ctx;
    ctx.setTransform(renderer.dpr, 0, 0, renderer.dpr, 0, 0);
    const extra = settings.get('showPing')
      ? ` · ${game.particles.active.length} част. · ${Math.round((renderer.dpr || 1) * 100)}% dpi`
      : '';
    const text = `${fpsSmooth.toFixed(0)} fps · ${settings.get('quality')}${extra}`;
    ctx.font = '600 12px ui-monospace, monospace';
    const w = ctx.measureText(text).width + 16;
    ctx.fillStyle = 'rgba(4,10,16,0.66)';
    ctx.fillRect(8, renderer.vh - 34, w, 26);
    ctx.fillStyle = fpsSmooth >= 50 ? '#7CFFA0' : fpsSmooth >= 30 ? '#ffd166' : '#ff8f9b';
    ctx.fillText(text, 16, renderer.vh - 16);
  }

  input.clear();
  scheduleNextFrame(now);
}

/**
 * Планирование следующего кадра под выбранный лимит.
 *
 * Прошлая версия звала requestAnimationFrame и «ждала» до нужного момента —
 * но rAF идёт с частотой экрана (обычно 60), поэтому лимит 120 физически не
 * мог дать больше 60 кадров, а выбор «120» выглядел сломанным. Теперь:
 *  • ограничения нет        → сразу requestAnimationFrame (по герцовке);
 *  • лимит выше герцовки    → requestAnimationFrame, ограничивать нечего;
 *  • лимит 60 и ниже        → setTimeout на точный интервал + rAF после него,
 *                             чтобы кадр совпал с вертикальной синхронизацией.
 */
function scheduleNextFrame(now) {
  const limit = settings.fpsLimitValue;
  if (!limit) {
    nextFrameAt = 0;
    requestAnimationFrame(frame);
    return;
  }
  const interval = 1000 / limit;
  const target = Math.max(now + 0.1, nextFrameAt || now + interval);
  nextFrameAt = target + interval;
  const wait = target - now;
  // rAF сам идёт не чаще герцовки экрана. Если лимит выше неё (120 на 60 Гц),
  // ждать rAF бессмысленно — кадры выходили ровно 60, и выбор «120» выглядел
  // сломанным. В этом случае шагаем таймером: реально 120 кадров в секунду.
  const aboveRefresh = interval < displayInterval * 0.92;
  const run = aboveRefresh
    ? () => frame(performance.now())
    : () => requestAnimationFrame(frame);
  // запас 2 мс: дорога до кадра (таймер + rAF) сама стоит времени
  if (wait > 1) setTimeout(run, wait - 1);
  else if (aboveRefresh) setTimeout(run, 0);
  else requestAnimationFrame(frame);
}

// Меню покажет заставка (playIntro → ui.showState('menu')); игру запускаем сразу,
// чтобы первый кадр и шрифты были готовы к моменту перехода.
requestAnimationFrame(frame);

// Expose for debugging / tests
window.__game = game;
window.__TEST_TOUCH = touch;   // для браузерных проверок раскладки кнопок
window.__renderer = renderer;
window.__settings = settings;
window.__ui = ui;           // для браузерных проверок объявлений и оверлеев
