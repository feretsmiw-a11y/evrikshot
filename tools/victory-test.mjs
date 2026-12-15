// Состояния победного экрана: таймер, ручной пропуск, отмена и повторный запуск.
// Запуск: node tools/victory-test.mjs
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import { readFile } from 'node:fs/promises';

globalThis.window = { devicePixelRatio: 1, innerWidth: 1280, innerHeight: 720, addEventListener() {} };
globalThis.document = { addEventListener() {}, getElementById: () => null };

const here = dirname(fileURLToPath(import.meta.url));
const root = join(here, '..');
const { UI, WIN_STATS_DELAY } = await import(join(root, 'src', 'ui.js'));

class FakeClassList {
  constructor(...initial) { this.values = new Set(initial); }
  add(...names) { names.forEach((name) => this.values.add(name)); }
  remove(...names) { names.forEach((name) => this.values.delete(name)); }
  contains(name) { return this.values.has(name); }
  toggle(name, force) {
    const on = force === undefined ? !this.values.has(name) : !!force;
    if (on) this.values.add(name); else this.values.delete(name);
    return on;
  }
}

class FakeElement {
  constructor(...classes) {
    this.classList = new FakeClassList(...classes);
    this.style = {};
    this.attributes = {};
    this.textContent = '';
    this.innerHTML = '';
    this.offsetReads = 0;
  }
  setAttribute(name, value) { this.attributes[name] = String(value); }
  get offsetWidth() { this.offsetReads++; return 320; }
}

function fixture(state = 'won') {
  const game = { state };
  const ui = Object.create(UI.prototype);
  ui.game = game;
  ui.els = {
    menu: new FakeElement(),
    pause: new FakeElement(),
    result: new FakeElement('hidden'),
    hud: new FakeElement(),
    resultPanel: new FakeElement(),
    resultBody: new FakeElement('shown'),
    resultCount: new FakeElement('hidden'),
    resultProgressWrap: new FakeElement('hidden'),
    resultProgress: new FakeElement(),
    resultBtn: new FakeElement(),
  };
  return ui;
}

let failures = 0;
const check = (condition, message) => {
  if (condition) console.log(`  ✓ ${message}`);
  else { failures++; console.error(`  ✗ ${message}`); }
};

const originalSetInterval = globalThis.setInterval;
const originalClearInterval = globalThis.clearInterval;
const originalPerformance = globalThis.performance;
const liveTimers = new Map();
let nextTimer = 1;
let now = 0;
globalThis.setInterval = (fn, delay) => {
  const id = nextTimer++;
  liveTimers.set(id, { fn, delay });
  return id;
};
globalThis.clearInterval = (id) => liveTimers.delete(id);
globalThis.performance = { now: () => now };

try {
  const win = fixture('won');
  win.playVictorySequence(win.game);
  const firstTimerId = win._winTimer;
  check(WIN_STATS_DELAY === 10, 'победная сцена сохраняет десятисекундный ритм');
  check(win.els.result.classList.contains('win') && win.els.resultPanel.classList.contains('win'),
    'класс победы стоит на корневом оверлее и панели');
  check(win.els.resultBody.classList.contains('waiting')
    && !win.els.resultBody.classList.contains('shown'), 'итоги ждут завершения кульминации');
  check(!win.els.resultProgressWrap.classList.contains('hidden')
    && win.els.resultProgressWrap.attributes['aria-valuenow'] === '0', 'виден доступный прогресс раскрытия');
  check(win.els.resultBtn.textContent === 'Показать итоги' && liveTimers.size === 1,
    'кнопка предлагает пропустить ожидание, запущен один таймер');

  now = WIN_STATS_DELAY * 500;
  liveTimers.get(firstTimerId)?.fn();
  check(win.els.resultProgressWrap.attributes['aria-valuenow'] === '50'
    && win.els.resultCount.innerHTML.includes('5.0 с'), 'отсчёт и прогресс синхронизированы с реальным временем');

  win.revealStats();
  check(win.els.resultBody.classList.contains('shown')
    && !win.els.resultBody.classList.contains('waiting'), 'клик/Enter раскрывает итоговые карточки');
  check(win.els.result.classList.contains('stats-shown')
    && win.els.resultPanel.classList.contains('stats-shown'), 'после раскрытия затухают FX и уступает место пьедестал');
  check(win.els.resultProgressWrap.classList.contains('hidden')
    && win.els.resultCount.classList.contains('hidden') && liveTimers.size === 0,
  'ручное раскрытие скрывает отсчёт и гасит таймер');
  check(win.els.resultBtn.textContent === 'Играть снова', 'после итогов кнопка становится повторной игрой');

  // Повторная победа не должна наследовать «итоги уже показаны» от прошлого матча.
  win.playVictorySequence(win.game);
  check(!win.els.result.classList.contains('stats-shown')
    && win.els.resultBody.classList.contains('waiting')
    && win.els.result.offsetReads >= 2, 'повторный запуск сбрасывает сцену и принудительно обновляет CSS');
  const replayTimer = win._winTimer;
  win.showState('menu');
  check(!liveTimers.has(replayTimer) && win.els.resultProgressWrap.classList.contains('hidden'),
    'уход в меню отменяет таймер и скрывает прогресс');

  const loss = fixture('dead');
  loss.playVictorySequence(loss.game);
  check(loss.els.resultBody.classList.contains('shown')
    && !loss.els.resultBody.classList.contains('waiting'), 'поражение сразу показывает статистику');
  check(loss.els.resultCount.classList.contains('hidden') && liveTimers.size === 0,
    'для поражения не запускается таймер победы');
  check(loss.els.resultBtn.textContent === 'Ещё попытка', 'поражение предлагает честный быстрый реванш');

  const [html, css, main, desktop, desktopScreens] = await Promise.all([
    readFile(join(root, 'index.html'), 'utf8'),
    readFile(join(root, 'style.css'), 'utf8'),
    readFile(join(root, 'src', 'main.js'), 'utf8'),
    readFile(join(root, 'desktop', 'game.py'), 'utf8'),
    readFile(join(root, 'desktop', 'screens_pixel.py'), 'utf8'),
  ]);
  const fxMarkup = html.slice(html.indexOf('<div id="result"'), html.indexOf('<!-- ======================= SETTINGS'));
  check(fxMarkup.includes('id="result-epitaph"') && fxMarkup.includes('id="result-progress"'),
    'в разметке есть эмоциональная подпись и прогресс');
  check(css.includes('#result.win .result-fx { display: block; }')
    && !css.includes('.result-panel.win ~ .result-fx'), 'FX включаются селектором, соответствующим порядку DOM');
  check(css.includes('.fx-rings i {') && css.includes('.fx-rings i:nth-child(2)'),
    'ударные кольца привязаны к реальным элементам разметки');
  check(css.includes('@media (prefers-reduced-motion: reduce)'), 'есть режим без резких анимаций');
  const resultActionStart = main.indexOf("document.getElementById('result-btn')");
  const resultActionEnd = main.indexOf('// ------------------------------------------------------------------ пауза', resultActionStart);
  const resultAction = main.slice(resultActionStart, resultActionEnd);
  check(resultAction.includes('startGame();') && !resultAction.includes("ui.showState('menu')"),
    'кнопка повторной игры действительно сразу начинает матч');
  check(main.includes('function returnToMenuFromResult()')
    && main.includes("document.getElementById('result-menu-btn').addEventListener('click', returnToMenuFromResult)"),
  'отдельная кнопка меню очищает победный экран и обновляет меню');
  check(main.includes("else if (e.code === 'Escape' && (game.state === 'won' || game.state === 'dead'))"),
    'Escape надёжно возвращает из результата в меню');
  check(desktop.includes('elif game.state in ("won", "dead"):\n                        # На экране результата Esc возвращает в меню'),
    'на десктопе Escape тоже возвращает в меню вместо закрытия игры');
  check(desktopScreens.includes('Шторм стих. Остров запомнит, что ты не отступил.'),
    'десктопная победа разделяет эмоциональную подпись с веб-версией');
} finally {
  globalThis.setInterval = originalSetInterval;
  globalThis.clearInterval = originalClearInterval;
  globalThis.performance = originalPerformance;
}

if (failures) {
  console.error(`\n${failures} проверок победного экрана не прошли.`);
  process.exitCode = 1;
} else {
  console.log('\nВсе проверки победного экрана пройдены.');
}
