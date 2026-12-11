import { Game } from './game.js';
import { Renderer } from './render.js';
import { Input } from './input.js';
import { UI } from './ui.js';
import { sfx } from './audio.js';

const canvas = document.getElementById('game');
const renderer = new Renderer(canvas);
const input = new Input(canvas);
const game = new Game(sfx);
const ui = new UI(game);

game.attachInput(input);
input.onFirstInput = () => sfx.init();

function resize() {
  renderer.resize();
}
window.addEventListener('resize', resize);
resize();

let showFps = false;
window.addEventListener('keydown', (e) => {
  if (e.code === 'F3') {
    e.preventDefault();
    showFps = !showFps;
  }
});

// ------------------------------------------------------------------ menu / flow
function startGame() {
  sfx.init();
  game.begin();
  ui.showState('playing');
  input.clear();
}

document.getElementById('play-btn').addEventListener('click', startGame);
document.getElementById('result-btn').addEventListener('click', () => {
  ui.showState('menu');
  game.reset();
  ui.buildBestLabel();
});

// Pause
function togglePause(force) {
  if (game.state !== 'playing') return;
  const pause = force ?? true;
  if (pause) {
    game.state = 'paused';
    ui.showState('paused');
  } else {
    game.state = 'playing';
    ui.showState('playing');
  }
}
document.getElementById('resume-btn').addEventListener('click', () => togglePause(false));
document.getElementById('quit-btn').addEventListener('click', () => {
  game.reset();
  ui.showState('menu');
});
document.getElementById('pause-btn').addEventListener('click', () => togglePause(true));
document.getElementById('sound-btn').addEventListener('click', (e) => {
  const muted = !sfx.muted;
  sfx.setMuted(muted);
  e.currentTarget.textContent = muted ? '🔇' : '🔊';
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

  renderer.draw(game, dt);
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

  if (showFps) {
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
