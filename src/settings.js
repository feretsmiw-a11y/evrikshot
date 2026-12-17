// Настройки игры: один объект в localStorage, общий для веба и Android-сборки.
//
// Хранится всё, что игрок может подкрутить в меню: звук, чувствительность,
// качество графики, режим и сложность. Профиль мёржится с дефолтами, поэтому
// новая настройка в коде не ломает сохранённый профиль старых версий.

import { sfx } from './audio.js';
import gamedata from '../shared/gamedata.json' with { type: 'json' };
import { DEFAULT_SKIN, SKIN_BY_ID } from './skins.js';
import { cosmeticShop } from './shop.js';

// Ключ localStorage; вынесен, чтобы тесты могли проверить миграцию профиля.


export const DIFFICULTIES = {
  easy: {
    id: 'easy',
    label: 'Лёгкая',
    short: 'ЛЁГКАЯ',
    desc: 'Боты мажут, урона меньше',
    icon: 'leaf',
    botSkill: 0.42,      // 0…1 — меткость и агрессия ботов
    botDamage: 0.72,     // множитель урона по игроку
    startMats: 160,
    startShield: 75,
    storm: 0.8,          // множитель урона шторма
  },
  normal: {
    id: 'normal',
    label: 'Обычная',
    short: 'ОБЫЧНАЯ',
    desc: 'Честный баланс',
    icon: 'shield',
    botSkill: 0.68,
    botDamage: 1,
    startMats: 120,
    startShield: 50,
    storm: 1,
  },
  hard: {
    id: 'hard',
    label: 'Сложная',
    short: 'СЛОЖНАЯ',
    desc: 'Меткие боты, быстрый шторм',
    icon: 'fire',
    botSkill: 0.92,
    botDamage: 1.3,
    startMats: 90,
    startShield: 25,
    storm: 1.25,
  },
};

// Карты и сезоны берутся из shared/gamedata.json: тот же список читает
// настольная версия, поэтому зима появляется везде одновременно.
export const MAPS = Object.fromEntries(
  (gamedata.maps || []).map((m) => [m.id, {
    id: m.id, label: m.label, short: m.short, desc: m.desc,
    season: m.season, icon: m.icon, weed: m.weed ?? 1,
  }]),
);

export const SEASONS = {
  summer: { id: 'summer', label: 'лето', ground: ['#7cc06a', '#74b862', '#6aac59'], night: false },
  winter: { id: 'winter', label: 'зима', ground: ['#e6eef8', '#dbe6f4', '#cfdcee'], night: false },
  winter_night: { id: 'winter_night', label: 'зимняя ночь', ground: ['#8fa6c8', '#7d95ba', '#6d84ac'], night: true },
};

export const MODES = {
  classic: {
    id: 'classic',
    label: 'Классика',
    short: 'КЛАССИКА',
    desc: '30 бойцов, шторм по расписанию',
    icon: 'island',
    players: 30,
    stormScale: 1,
    lootScale: 1,
    bots: 1,
  },
  blitz: {
    id: 'blitz',
    label: 'Блиц',
    short: 'БЛИЦ',
    desc: '24 бойца, шторм вдвое быстрее',
    icon: 'bolt',
    players: 24,
    stormScale: 0.55,
    lootScale: 1.15,
    bots: 1,
  },
  build: {
    id: 'build',
    label: 'Строитель',
    short: 'СТРОИТЕЛЬ',
    desc: 'Море материалов, стройка решает',
    icon: 'bricks',
    players: 26,
    stormScale: 1.15,
    lootScale: 1,
    bots: 1,
    mats: 2,
  },
  practice: {
    id: 'practice',
    label: 'Тренировка',
    short: 'ТРЕНИРОВКА',
    desc: '10 ботов, без шторма',
    icon: 'target',
    players: 10,
    stormScale: 0,       // шторм не начинается
    lootScale: 1.3,
    bots: 0.7,
  },
};

// Пресеты качества. postFX — сила светового слоя (0 = выключен),
// spacing — минимальный шаг между частицами (больше шаг = меньше нагрузки).
export const QUALITY = {
  low: { id: 'low', label: 'Низкое', dpr: 1, particles: 0.45, shadows: false, detail: 0.6, postFX: 0, spacing: 1.4 },
  medium: { id: 'medium', label: 'Среднее', dpr: 1.35, particles: 0.85, shadows: true, detail: 1, postFX: 0.55, spacing: 1.15 },
  high: { id: 'high', label: 'Высокое', dpr: 2, particles: 1.25, shadows: true, detail: 1.25, postFX: 1, spacing: 1 },
};

// Ограничитель кадра: `null` — без ограничения (по герцовке экрана).
// Список одинаков на всех платформах (веб, десктоп) — иначе выбранные в одном
// месте 120 fps просто негде было выбрать в другом.
export const FPS_LIMITS = [
  // «Без лимита» подписано словами: символ ∞ на телефоне легко принять за
  // неактивную кнопку — из-за этого казалось, что вариант не выбирается.
  { id: 'off', label: 'Без лимита', short: '∞', fps: null },
  { id: '30', label: '30', fps: 30 },
  { id: '60', label: '60', fps: 60 },
  { id: '120', label: '120', fps: 120 },
];

const KEY = 'evrik-settings-v1';

export const DEFAULTS = {
  volume: 0.6,          // 0…1, мастер-громкость
  muted: false,
  sensitivity: 1,       // множитель чувствительности мыши и правого стика
  quality: 'high',
  mode: 'classic',
  map: 'green',          // карта из MAPS: зелёный остров / снежный / метель
  difficulty: 'normal',
  showFps: false,
  aimAssist: true,      // мягкая доводка прицела на тач-экране
  invertSticks: false,
  screenShake: true,
  fpsLimit: '60',       // ограничитель кадра из FPS_LIMITS (как на десктопе)
  targetFps: 60,        // к чему стремится авто-качество (сглаживание динамикой)
  postFX: true,         // свет сверху, тень снизу и виньетка
  showPing: false,      // счётчик кадра и число частиц рядом с fps
  crosshair: true,      // свой прицел вместо курсора мыши
  damageNumbers: true,  // всплывающие цифры урона
  hitMarkers: true,     // отметки попаданий
  autoQuality: false,   // авто-снижение детализации при просадке fps
  skin: DEFAULT_SKIN,   // раскраска игрока из лобби (блок skins в gamedata)
};

function clampNum(v, lo, hi, fallback) {
  const n = Number(v);
  if (!Number.isFinite(n)) return fallback;
  return Math.min(hi, Math.max(lo, n));
}

export class Settings {
  constructor(storage) {
    this.storage = storage ?? (typeof localStorage !== 'undefined' ? localStorage : null);
    this.values = { ...DEFAULTS };
    this.values = this.load();
    this.listeners = new Set();
    this.load();
  }

  load() {
    try {
      const raw = this.storage?.getItem(KEY);
      if (raw) {
        const saved = JSON.parse(raw);
        for (const [k, def] of Object.entries(DEFAULTS)) {
          if (saved[k] === undefined) continue;
          if (typeof def === 'number') this.values[k] = clampNum(saved[k], 0, 2, def);
          else if (typeof def === 'boolean') this.values[k] = !!saved[k];
          else if (typeof def === 'string') this.values[k] = String(saved[k]);
        }
      }
    } catch (e) {
      // Битый профиль не должен ломать запуск — просто берём дефолты.
      this.values = { ...DEFAULTS };
    }
    this.values.volume = clampNum(this.values.volume, 0, 1, DEFAULTS.volume);
    this.values.sensitivity = clampNum(this.values.sensitivity, 0.3, 2.5, 1);
    if (!QUALITY[this.values.quality]) this.values.quality = DEFAULTS.quality;
    if (!MODES[this.values.mode]) this.values.mode = DEFAULTS.mode;
    if (!MAPS[this.values.map]) this.values.map = DEFAULTS.map;
    if (!DIFFICULTIES[this.values.difficulty]) this.values.difficulty = DEFAULTS.difficulty;
    if (!FPS_LIMITS.some((f) => f.id === this.values.fpsLimit)) this.values.fpsLimit = DEFAULTS.fpsLimit;
    if (!SKIN_BY_ID[this.values.skin] || !cosmeticShop.isSkinOwned(this.values.skin)) this.values.skin = DEFAULT_SKIN;
    this.values.targetFps = clampNum(this.values.targetFps, 30, 144, DEFAULTS.targetFps);
    return this.values;
  }

  save() {
    try {
      this.storage?.setItem(KEY, JSON.stringify(this.values));
    } catch (e) {
      /* приватный режим — играем без сохранения */
    }
    for (const fn of this.listeners) fn(this.values);
  }

  on(fn) {
    this.listeners.add(fn);
    return () => this.listeners.delete(fn);
  }

  get(key) {
    return this.values[key];
  }

  set(key, value) {
    if (!(key in DEFAULTS)) return;
    const def = DEFAULTS[key];
    if (key === 'targetFps') this.values[key] = clampNum(value, 30, 144, def);
    else if (typeof def === 'number') this.values[key] = clampNum(value, key === 'volume' ? 0 : 0.3, key === 'volume' ? 1 : 2.5, def);
    else if (typeof def === 'boolean') this.values[key] = !!value;
    else this.values[key] = value;
    this.save();
  }

  toggle(key) {
    this.set(key, !this.values[key]);
    return this.values[key];
  }

  get qualityPreset() {
    const preset = QUALITY[this.values.quality] || QUALITY.high;
    // «Свет и эффекты» выключены — настройки графики сообщают об этом рендереру.
    return this.values.postFX ? preset : { ...preset, postFX: 0 };
  }

  get fpsLimitValue() {
    return (FPS_LIMITS.find((f) => f.id === this.values.fpsLimit) || FPS_LIMITS[0]).fps;
  }

  get mapPreset() {
    return MAPS[this.values.map] || MAPS[DEFAULTS.map] || { id: 'green', season: 'summer', weed: 1 };
  }

  get seasonPreset() {
    return SEASONS[this.mapPreset.season] || SEASONS.summer;
  }

  get modePreset() {
    return MODES[this.values.mode] || MODES.classic;
  }

  get difficultyPreset() {
    return DIFFICULTIES[this.values.difficulty] || DIFFICULTIES.normal;
  }

  /**
   * Пресеты для ядра игры. Ядро принимает обычный объект, поэтому headless-тесты
   * могут гонять режимы без localStorage и DOM.
   */
  gameConfig() {
    return {
      mode: this.values.mode,
      difficulty: this.values.difficulty,
      map: this.values.map,
      mapPreset: { ...this.mapPreset },
      modePreset: { ...this.modePreset },
      difficultyPreset: { ...this.difficultyPreset },
      aimAssist: this.values.aimAssist,
      invertSticks: this.values.invertSticks,
      screenShake: this.values.screenShake,
      skin: this.values.skin,
    };
  }

  /** Применяет звук/графику ко всем системам игры. */
  apply(game, renderer) {
    sfx.setVolume(this.values.volume);
    sfx.setMuted(this.values.muted);
    if (renderer) {
      renderer.setQuality?.(this.qualityPreset);
      renderer.screenShake = this.values.screenShake;
      renderer.crosshairEnabled = this.values.crosshair;
      renderer.damageNumbers = this.values.damageNumbers;
      renderer.hitMarkers = this.values.hitMarkers;
    }
    if (game) {
      game.settings = this;
      game.mode = this.values.mode;
      game.difficulty = this.values.difficulty;
      game.modePreset = this.modePreset;
      game.difficultyPreset = this.difficultyPreset;
      game.mapPreset = this.mapPreset;
      game.season = this.mapPreset.season;
      game.aimAssist = this.values.aimAssist;
      game.invertSticks = this.values.invertSticks;
      game.skinId = this.values.skin;
    }
    return this.values;
  }

  reset() {
    this.values = { ...DEFAULTS };
    this.save();
    return this.values;
  }
}

export const settings = new Settings();
