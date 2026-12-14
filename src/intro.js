// Интро-заставка «EVRIK COMPANY» (2.3.0).
//
// Обычный DOM-оверлей, анимации — в CSS (style.css, блок «интро-заставка»).
// Игровую камеру не трогаем: наезд — это transform над слоем текста, поэтому
// веб, Android-приложение и десктоп-версия показывают одну и ту же сцену.
//
// Правила:
//   • показывается один раз за сессию (в меню возвращает только «Пропустить»);
//   • длительность задаётся здесь, а сама анимация — в style.css;
//   • уважает prefers-reduced-motion — тогда просто мягкое появление;
//   • запускается и на телефоне, и на компьютере: длительность зависит от
//     размера экрана, чтобы заставка не «съедала» время на медленной загрузке.

import { heroSVG, skinById } from './skins.js';
import { settings } from './settings.js';

const KEY = 'evrik-intro-seen-2.3';

const FULL_MS = 5200;      // полный пролёт камеры (наезд → влёт в текст)
const TAP_MS = 1500;       // после тапа/клика — быстрое завершение

function prefersReduced() {
  return typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;
}

/**
 * Показать заставку и вернуть промис, который резолвится, когда меню можно
 * показывать. `skip` — если игрок уже видел заставку в этой сессии.
 */
export function playIntro() {
  const root = document.getElementById('intro');
  if (!root) return Promise.resolve();
  if (sessionStorage.getItem(KEY) === '1') {
    root.remove();
    return Promise.resolve();
  }
  sessionStorage.setItem(KEY, '1');

  // 2.7.2: на заставке — тот же пиксельный герой, что в лобби, в выбранной
  // раскраске (settings.skin). Если DOM-слота нет (старая разметка) — тихо пропускаем.
  const heroSlot = root.querySelector('#intro-hero-slot');
  if (heroSlot) {
    let skinId = 'crimson';
    try {
      skinId = settings.get('skin') || skinId;
    } catch (e) { /* настройки ещё не поднялись — скин по умолчанию */ }
    const skin = skinById(skinId);
    heroSlot.innerHTML = heroSVG(skin.id);
    heroSlot.style.filter = `drop-shadow(0 0 26px ${skin.main})`;
  }

  const reduced = prefersReduced();
  // на телефоне тот же сценарий, но короче: в дороге не хочется ждать 5 секунд
  const compact = typeof matchMedia === 'function' && matchMedia('(max-width: 560px)').matches;
  const total = reduced ? 1400 : compact ? 4200 : FULL_MS;
  root.classList.remove('done');
  root.style.setProperty('--intro-ms', `${total}ms`);

  // Поле «представляет» печатается по буквам, как в трейлере: буквы
  // раскрываются волной, но текст остаётся доступным для скринридера.
  const sub = root.querySelector('.intro-sub');
  if (sub && !reduced) {
    const text = (sub.textContent || '').trim();
    sub.setAttribute('aria-label', text);
    sub.textContent = '';
    for (const [i, ch] of [...text].entries()) {
      const span = document.createElement('span');
      span.textContent = ch === ' ' ? '\u00a0' : ch;
      span.setAttribute('aria-hidden', 'true');
      span.style.setProperty('--i', String(i));
      sub.appendChild(span);
    }
  }

  return new Promise((resolve) => {
    let done = false;
    const finish = () => {
      if (done) return;
      done = true;
      root.classList.add('done');
      // Даём CSS-анимации затухания доехать и убираем слой из DOM:
      // он больше не должен ловить тапы по меню.
      setTimeout(() => root.remove(), 760);
      resolve();
    };

    const timer = setTimeout(finish, total);
    const skip = (e) => {
      if (e) e.stopPropagation();
      clearTimeout(timer);
      root.style.transitionDuration = '0.35s';
      finish();
    };
    root.addEventListener('pointerdown', skip, { once: true });
    document.getElementById('intro-skip')?.addEventListener('click', skip, { once: true });
    // Клавиатура: Enter/Space/Esc — тоже «пропустить».
    const onKey = (e) => {
      if (e.code === 'Enter' || e.code === 'Space' || e.code === 'Escape' || e.code === 'NumpadEnter') {
        window.removeEventListener('keydown', onKey);
        skip();
      }
    };
    window.addEventListener('keydown', onKey);
  });
}

/** Сбросить отметку «видел» — используется тестами и кнопкой «Заставка» в настройках. */
export function resetIntro() {
  try {
    sessionStorage.removeItem(KEY);
  } catch (e) {
    /* приватный режим */
  }
}

export const INTRO_TOTAL_MS = FULL_MS;
export const INTRO_TAP_MS = TAP_MS;
