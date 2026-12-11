import { Game } from './game.js';
import { Renderer } from './render.js';
import { Input } from './input.js';
import { UI } from './ui.js';
import { sfx } from './audio.js';
import { TouchControls } from './touch.js';
import { buildFavicons, iconPNG } from './icons.js';
import { registerServiceWorker, injectManifest, setupInstallPrompt, isIOS, isStandalone, isNativeApp } from './pwa.js';
import { settings } from './settings.js';
import { MenuUI } from './menu.js';

const canvas = document.getElementById('game');
const renderer = new Renderer(canvas);
const input = new Input(canvas);
const game = new Game(sfx);
const ui = new UI(game);
const touch = new TouchControls(input, canvas);
game.touchMode = false;

// Настройки применяем до первого матча: режим/сложность влияют на спавн.
settings.apply(game, renderer);
game.particles.scale = renderer.particleScale ?? 1;

// ------------------------------------------------------------------ PWA
buildFavicons();
injectManifest(iconPNG);
// В APK сервис-воркер не нужен и мешает обновлениям — см. isNativeApp().
registerServiceWorker('2.0.1');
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

function startGame() {
  sfx.init();
  if (touch.enabled) enterImmersive();
  input.releaseAllVirtual();
  game.applyConfig(settings.gameConfig());
  game.begin();
  ui.showState('playing');
  input.clear();
}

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
document.getElementById('result-btn').addEventListener('click', () => {
  ui.showState('menu');
  game.reset();
  ui.buildBestLabel();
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

function frame(now) {
  let dt = (now - last) / 1000;
  last = now;
  if (dt > 0.25) dt = 0.25;
  if (dt < 0) dt = 0;
  fpsSmooth += (1 / Math.max(0.0001, dt) - fpsSmooth) * 0.05;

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
    ctx.fillStyle = 'rgba(0,0,0,0.6)';
    ctx.fillRect(8, renderer.vh - 34, 150, 26);
    ctx.fillStyle = '#7CFFA0';
    ctx.font = '12px monospace';
    ctx.fillText(`${fpsSmooth.toFixed(0)} fps · ${game.builds.list.length} builds`, 16, renderer.vh - 16);
  }

  input.clear();
  requestAnimationFrame(frame);
}

ui.showState('menu');
requestAnimationFrame(frame);

// Expose for debugging / tests
window.__game = game;
window.__renderer = renderer;
