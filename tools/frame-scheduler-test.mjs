// Проверяет FPS-планировщик на разных частотах дисплея с имитацией таймеров и RAF.
// Кадр обязан всегда проходить через RAF: таймер может подготовить его, но не
// рисовать напрямую, поэтому 120 FPS на экране 60 Гц не обещает 120 видимых кадров.
import { scheduleNextFrame } from '../src/frame-scheduler.js';

function simulate(displayHz, limit, seconds = 2) {
  const refreshInterval = 1000 / displayHz;
  const timerQueue = [];
  const rafQueue = [];
  let now = 0;
  let nextFrameAt = 0;
  let draws = 0;

  const requestFrame = (callback) => rafQueue.push(callback);
  const setTimer = (callback, delay) => timerQueue.push({ due: now + delay, callback });
  const frame = (timestamp) => {
    now = timestamp;
    draws++;
    nextFrameAt = scheduleNextFrame({
      frame,
      now,
      limit,
      nextFrameAt,
      requestFrame,
      setTimer,
    });
  };

  frame(0);
  const refreshes = Math.round(displayHz * seconds);
  for (let i = 1; i <= refreshes; i++) {
    now = i * refreshInterval;
    timerQueue.sort((a, b) => a.due - b.due);
    while (timerQueue.length && timerQueue[0].due <= now) {
      timerQueue.shift().callback();
    }
    const callbacks = rafQueue.splice(0);
    for (const callback of callbacks) callback(now);
  }
  // Отбрасываем первый кадр t=0, чтобы сравнить устойчивую частоту за интервал.
  return draws - 1;
}

const cases = [
  { displayHz: 60, limit: 120, expected: 120, label: '120 cap on 60 Hz display' },
  { displayHz: 120, limit: 120, expected: 240, label: '120 cap on 120 Hz display' },
  { displayHz: 120, limit: 60, expected: 120, label: '60 cap on 120 Hz display' },
  { displayHz: 120, limit: 30, expected: 60, label: '30 cap on 120 Hz display' },
  { displayHz: 60, limit: null, expected: 120, label: 'unlimited on 60 Hz display' },
  { displayHz: 120, limit: null, expected: 240, label: 'unlimited on 120 Hz display' },
  { displayHz: 30, limit: 120, expected: 60, label: '120 cap on 30 Hz display' },
];

let failures = 0;
for (const test of cases) {
  const actual = simulate(test.displayHz, test.limit);
  if (actual !== test.expected) {
    failures++;
    console.error(`FAIL ${test.label}: expected ${test.expected} draws / 2s, got ${actual}`);
  } else {
    console.log(`ok   ${test.label}: ${actual / 2} FPS`);
  }
}
if (failures) process.exit(1);
