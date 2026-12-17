// Меню и настройки: режимы, сложность, звук, чувствительность, качество.
//
// Вся разметка меню живёт в index.html; здесь — только состояние и поведение,
// чтобы стили и текст правились в одном месте.

import {
  settings, MODES, DIFFICULTIES, QUALITY, FPS_LIMITS, MAPS, SEASONS,
} from './settings.js';
import {
  SKIN_LIST, SKIN_CATEGORIES, SKIN_CATEGORY_BY_ID, skinsInCategory, skinById, heroSVG,
} from './skins.js';
import { drawPickaxeModel } from './pickaxe-model.js';
import { cosmeticShop, SHOP_ITEMS, DAILY_REWARD, nextDailyResetMs, shopItemMeta } from './shop.js';
import { syncSoundButton } from './ui.js';

const $ = (id) => document.getElementById(id);

// Заголовки карточек режимов. В данных режим называется «Классика», но на
// большой карточке читается как в задании — крупным словом «СОЛО».
const MODE_TITLES = { classic: 'СОЛО', blitz: 'БЛИЦ', build: 'СТРОЙ-БАТЛ', practice: 'ТРЕНИРОВКА' };
// Короткое описание сложности: карточка узкая, длинная строка переносится
// некрасиво, а смысл укладывается в одну.
const DIFF_LINES = {
  easy: 'боты мажут, урона меньше',
  normal: 'честный баланс',
  hard: 'меткие боты, быстрый шторм',
};

// Пиксельные иконки 12×12: каждая — карта из символов, где «#» — заливка,
// «.» — пусто, «+» — светлый блик. Так иконка остаётся честно пиксельной
// (рисуется квадратами через shape-rendering: crispEdges) и не зависит ни от
// эмодзи, ни от системных шрифтов — на Linux без Noto они превращались в
// пустые квадраты. Карта масштабируется на любой размер без размытия.
const PIXEL_ICONS = {
  // СОЛО — боец: шлем, плечи, корпус
  player: [
    '....##....',
    '...####...',
    '...####...',
    '..######..',
    '.########.',
    '.#.####.#.',
    '...####...',
    '..######..',
    '..##..##..',
    '..##..##..',
    '..##..##..',
    '.####..##.',
  ],
  // БЛИЦ — молния
  bolt: [
    '.....###..',
    '....###...',
    '...###....',
    '..###.....',
    '.#######..',
    '...###....',
    '..###.....',
    '.###......',
    '###.......',
    '##........',
    '#.........',
    '..........',
  ],
  // СТРОЙ-БАТЛ — куб
  cube: [
    '....####....',
    '...######...',
    '..########..',
    '.##########.',
    '############',
    '###..###..##',
    '###..###..##',
    '############',
    '###..###..##',
    '###..###..##',
    '############',
    '.##########.',
  ],
  // ТРЕНИРОВКА — мишень
  target: [
    '...####...',
    '..#....#..',
    '.#..##..#.',
    '#...##...#',
    '#..####..#',
    '#..####..#',
    '#...##...#',
    '.#..##..#.',
    '..#....#..',
    '...####...',
  ],
  // ЛЁГКАЯ — лист (новичок)
  leaf: [
    '.......##.',
    '.....####.',
    '...#####..',
    '..#####...',
    '.####.....',
    '.###..##..',
    '###...##..',
    '##...##...',
    '#...##....',
    '...##.....',
    '..#.......',
    '..........',
  ],
  // ОБЫЧНАЯ — скрещённые мечи
  shield: [
    '.########.',
    '.#......#.',
    '.#.####.#.',
    '.#.#..#.#.',
    '.#.#..#.#.',
    '.#.####.#.',
    '.#......#.',
    '..#....#..',
    '..#....#..',
    '...####...',
    '....##....',
    '..........',
  ],
  // СЛОЖНАЯ — огонь
  fire: [
    '....##....',
    '...####...',
    '...####...',
    '..######..',
    '..##..##..',
    '.###..###.',
    '.########.',
    '.########.',
    '..######..',
    '...####...',
    '..........',
    '..........',
  ],
  // карты: солнце, снежинка, месяц
  sun: [
    '....##....',
    '.#..##..#.',
    '..######..',
    '..######..',
    '###.##.###',
    '..........',
    '###.##.###',
    '..######..',
    '..######..',
    '.#..##..#.',
    '....##....',
    '..........',
  ],
  snow: [
    '....##....',
    '.#..##..#.',
    '..#.##.#..',
    '...####...',
    '##########',
    '...####...',
    '..#.##.#..',
    '.#..##..#.',
    '....##....',
    '..........',
    '..........',
    '..........',
  ],
  moon: [
    '...####...',
    '..###.....',
    '.###......',
    '###.......',
    '###.......',
    '###.......',
    '###.......',
    '.###......',
    '..###.....',
    '...####...',
    '..........',
    '..........',
  ],
};

/** SVG одной пиксельной иконки: символ → квадрат по сетке. */
function pixelIcon(name, cls = '') {
  const map = PIXEL_ICONS[name] || PIXEL_ICONS.player;
  const rows = map.length;
  const cols = Math.max(...map.map((r) => r.length));
  let cells = '';
  map.forEach((row, y) => {
    for (let x = 0; x < row.length; x++) {
      const ch = row[x];
      if (ch === '.' || ch === ' ') continue;
      cells += `<rect x="${x}" y="${y}" width="1" height="1"/>`;
    }
  });
  return `<svg class="px-icon ${cls}" viewBox="0 0 ${cols} ${rows}" shape-rendering="crispEdges" aria-hidden="true">`
    + `<g fill="currentColor">${cells}</g></svg>`;
}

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
    this.shopFilter = 'all';
    this.skinCategoryFilter = 'all';
    this.shopCards = new Map();
    this.shopToday = '';
    this.shopMessageTimer = null;

    this.buildModeCards();
    this.buildDifficultyCards();
    this.buildMapCards();
    this.buildSkinCards();
    this.buildShopCards();
    this.buildQualityOptions();
    this.buildFpsOptions();
    this.applyFpsLabels();
    // поворот телефона меняет ширину кнопок — подпись пересчитываем
    window.addEventListener('resize', () => this.applyFpsLabels());
    this.buildBindings();
    this.refresh();
    settings.on(() => this.refresh());
    cosmeticShop.on(() => this.refreshShop());
    window.setInterval(() => {
      const day = new Date().toISOString().slice(0, 10);
      if (day !== this.shopToday) this.refreshShop();
      this.updateShopClock();
    }, 1000);
  }

  // ------------------------------------------------------------- построение
  buildModeCards() {
    const host = $('mode-list');
    if (!host) return;
    host.innerHTML = '';
    // Числа в подписях берутся из пресетов режима — правка баланса в
    // settings.js не оставит в меню старые цифры.
    const extras = {
      classic: ['30 бойцов', 'один выживший'],
      blitz: ['быстрый шторм', 'лута ×2', '24 бойца'],
      build: ['материалы ×2', '26 бойцов'],
      practice: ['10 ботов', 'без шторма'],
    };
    // метка в углу карточки — из того же пресета, что и игра
    const tags = {
      classic: 'КЛАССИКА', blitz: 'БЫСТРО', build: 'СТРОЙКА', practice: 'РАЗМИНКА',
    };
    [...Object.values(MODES)].forEach((m, i) => {
      const card = el('button', 'pm-card pm-mode-card');
      card.style.setProperty('--i', String(i));
      card.dataset.mode = m.id;
      card.type = 'button';
      card.setAttribute('aria-pressed', 'false');
      const lines = (extras[m.id] || []).map((t) => `<li>${t}</li>`).join('');
      const iconName = { classic: 'player', blitz: 'bolt', build: 'cube', practice: 'target' }[m.id] || 'player';
      card.innerHTML = `
        <span class="pm-card-tag">${tags[m.id] || m.short}</span>
        <span class="pm-card-icon pm-icon-${m.id}">${pixelIcon(iconName)}</span>
        <span class="pm-card-body">
          <b class="pm-card-title">${MODE_TITLES[m.id] || m.label}</b>
          <ul class="pm-card-lines">${lines}</ul>
        </span>
        <span class="pm-card-check" aria-hidden="true">✓</span>`;
      card.addEventListener('click', () => this.pick('mode', m.id));
      host.appendChild(card);
    });
  }

  buildDifficultyCards() {
    const host = $('difficulty-list');
    if (!host) return;
    host.innerHTML = '';
    [...Object.values(DIFFICULTIES)].forEach((d, i) => {
      const card = el('button', `pm-card pm-diff-card diff-${d.id}`);
      card.style.setProperty('--i', String(i));
      card.dataset.difficulty = d.id;
      card.type = 'button';
      card.setAttribute('aria-pressed', 'false');
      card.innerHTML = `
        <span class="pm-card-icon">${pixelIcon(d.icon)}</span>
        <span class="pm-card-body">
          <b class="pm-card-title">${d.short}</b>
          <small>${DIFF_LINES[d.id] || d.desc}</small>
        </span>`;
      card.addEventListener('click', () => this.pick('difficulty', d.id));
      host.appendChild(card);
    });
  }

  /**
   * Карты: зелёный остров, снежный остров и метель.
   * Список приходит из shared/gamedata.json, поэтому новая карта появляется
   * здесь сама — без правок вёрстки. Иконку подбираем по сезону.
   */
  buildMapCards() {
    const host = $('map-list');
    if (!host) return;
    host.innerHTML = '';
    const iconic = { summer: 'sun', winter: 'snow', winter_night: 'moon' };
    [...Object.values(MAPS)].forEach((m, i) => {
      const season = SEASONS[m.season] || SEASONS.summer;
      const card = el('button', `pm-card pm-map-card map-card-${m.season.replace('_', '-')}`);
      card.style.setProperty('--i', String(i));
      card.dataset.map = m.id;
      card.type = 'button';
      card.setAttribute('aria-pressed', 'false');
      card.innerHTML = `
        <span class="pm-card-icon">${pixelIcon(iconic[m.season] || m.icon || 'sun')}</span>
        <span class="pm-card-body">
          <b class="pm-card-title">${m.label}</b>
          <small class="pm-card-season">${season.label}</small>
        </span>
        <span class="pm-card-check" aria-hidden="true">✓</span>`;
      card.addEventListener('click', () => this.pick('map', m.id));
      host.appendChild(card);
    });
  }

  /**
   * Лобби: каталог уникальных персонажей и десять стилевых категорий из gamedata.
   * Закрытые образы остаются видимыми и ведут в магазин, а доступные можно
   * сразу надеть; выбор категории влияет только на каталог, не на экипировку.
   */
  buildSkinCards() {
    const host = $('skin-list');
    if (!host) return;
    const categorySelect = $('skin-category');
    if (categorySelect && categorySelect.dataset.initialized !== 'true') {
      categorySelect.innerHTML = '';
      const all = document.createElement('option');
      all.value = 'all';
      all.textContent = 'Все стили';
      categorySelect.appendChild(all);
      for (const category of SKIN_CATEGORIES) {
        const option = document.createElement('option');
        option.value = category.id;
        option.textContent = category.name;
        option.title = category.description;
        categorySelect.appendChild(option);
      }
      categorySelect.addEventListener('change', () => {
        this.skinCategoryFilter = categorySelect.value;
        this.refreshSkinCards();
      });
      categorySelect.dataset.initialized = 'true';
    }
    if (categorySelect) categorySelect.value = this.skinCategoryFilter;

    host.innerHTML = '';
    SKIN_LIST.forEach((s, i) => {
      const owned = cosmeticShop.isSkinOwned(s.id);
      const category = SKIN_CATEGORY_BY_ID[s.category];
      const card = el('button', `pm-skin-card${owned ? '' : ' is-locked'}`);
      card.style.setProperty('--i', String(i));
      card.dataset.skin = s.id;
      card.dataset.category = s.category || 'classic';
      card.type = 'button';
      card.setAttribute('role', 'radio');
      card.setAttribute('aria-checked', 'false');
      card.setAttribute('aria-disabled', owned ? 'false' : 'true');
      card.setAttribute('aria-label', `Скин ${s.name}${category ? `. ${category.name}: ${category.description}` : ''}${owned ? '' : '. Доступен в магазине.'}`);
      card.title = category ? `${s.name} — ${category.name}: ${category.description}` : s.name;
      card.innerHTML = `
        <span class="pm-skin-hero" aria-hidden="true">${heroSVG(s.id)}</span>
        <span class="pm-skin-name">${s.name}</span>
        <span class="pm-skin-bar" aria-hidden="true" style="background:${s.accent}"></span>
        ${owned ? '' : '<span class="pm-skin-lock" aria-hidden="true">В МАГАЗИНЕ</span>'}`;
      card.addEventListener('click', () => {
        if (!cosmeticShop.isSkinOwned(s.id)) {
          this.shopFilter = 'skin';
          this.setTab('shop');
          this.showShopMessage(`${s.name} можно открыть в магазине.`);
          return;
        }
        this.pick('skin', s.id);
      });
      host.appendChild(card);
    });
    this.refreshSkinCards();
  }

  refreshSkinCards() {
    const host = $('skin-list');
    if (!host) return;
    const visible = new Set(skinsInCategory(this.skinCategoryFilter).map((skin) => skin.id));
    for (const card of host.querySelectorAll('[data-skin]')) {
      card.hidden = !visible.has(card.dataset.skin);
    }
  }

  buildShopCards() {
    const host = $('shop-grid');
    if (!host) return;
    host.innerHTML = '';
    this.shopCards.clear();
    const rarityLabels = { common: 'ОБЫЧНОЕ', uncommon: 'НЕОБЫЧНОЕ', rare: 'РЕДКОЕ', epic: 'ЭПИЧЕСКОЕ', legendary: 'ЛЕГЕНДАРНОЕ' };
    SHOP_ITEMS.forEach((raw) => {
      const item = shopItemMeta(raw);
      const skin = item.type === 'skin' ? skinById(item.skinId) : null;
      const skinCategory = skin ? SKIN_CATEGORY_BY_ID[skin.category] : null;
      const article = el('article', 'pm-shop-card');
      article.dataset.shopCard = item.id;
      article.dataset.shopType = item.type;
      if (skinCategory) article.dataset.skinCategory = skinCategory.id;
      article.style.setProperty('--rarity', item.rarityColor);
      const art = item.type === 'skin'
        ? `<span class="pm-shop-skin-art" aria-hidden="true">${heroSVG(item.skinId)}</span>`
        : `<canvas class="pm-shop-pickaxe-art" data-pickaxe-preview="${item.id}" width="368" height="200" role="img" aria-label="Кирка ${item.name}"></canvas>`;
      article.innerHTML = `
        <div class="pm-shop-card-art">
          ${art}
          <span class="pm-shop-rarity">${rarityLabels[item.rarity] || rarityLabels.common}</span>
        </div>
        <div class="pm-shop-card-body">
          <div class="pm-shop-card-title-row">
            <h3>${item.name}</h3><span class="pm-shop-type">${item.type === 'skin' ? `БОЕЦ · ${skinCategory?.name || 'CLASSIC'}` : 'КИРКА'}</span>
          </div>
          <p>${item.description || ''}</p>
          <div class="pm-shop-card-foot">
            <span class="pm-shop-price ${item.price === 0 ? 'is-free' : ''}">
              ${item.price === 0 ? 'БЕСПЛАТНО' : `<i aria-hidden="true">◈</i><span>${item.price}</span>`}
            </span>
            <button class="pm-shop-action" type="button" data-shop-action="${item.id}"></button>
          </div>
        </div>`;
      host.appendChild(article);
      this.shopCards.set(item.id, article);
    });
    for (const canvas of host.querySelectorAll('[data-pickaxe-preview]')) {
      const ctx = canvas.getContext('2d');
      if (!ctx) continue;
      ctx.setTransform(2, 0, 0, 2, 0, 0);
      ctx.clearRect(0, 0, 184, 100);
      drawPickaxeModel(ctx, canvas.dataset.pickaxePreview, 51, 51, 82);
    }
    host.addEventListener('click', (event) => {
      const button = event.target.closest('[data-shop-action]');
      if (button) this.handleShopAction(button.dataset.shopAction);
    });
    const claim = $('shop-claim');
    claim?.addEventListener('click', () => {
      const result = cosmeticShop.claimDaily();
      if (result.ok) this.showShopMessage(`Получено +${result.reward} монет. Следующая награда — после сброса дня.`);
      else this.showShopMessage('Ежедневный подарок за сегодня уже забран.', true);
      this.refreshShop();
    });
    for (const button of document.querySelectorAll('[data-shop-filter]')) {
      button.addEventListener('click', () => {
        this.shopFilter = button.dataset.shopFilter;
        this.refreshShop();
      });
    }
    this.refreshShop();
  }

  showShopMessage(message, isError = false) {
    const host = $('shop-feedback');
    if (!host) return;
    host.textContent = message;
    host.classList.toggle('is-error', isError);
    window.clearTimeout(this.shopMessageTimer);
    this.shopMessageTimer = window.setTimeout(() => { host.textContent = ''; }, 4200);
  }

  updateShopClock() {
    const node = $('shop-countdown');
    if (!node) return;
    const seconds = Math.ceil(nextDailyResetMs() / 1000);
    const hh = String(Math.floor(seconds / 3600)).padStart(2, '0');
    const mm = String(Math.floor((seconds % 3600) / 60)).padStart(2, '0');
    const ss = String(seconds % 60).padStart(2, '0');
    node.textContent = `СБРОС ВИТРИНЫ · ${hh}:${mm}:${ss} UTC`;
  }

  refreshShop() {
    const coins = $('shop-coins');
    if (coins) coins.textContent = String(cosmeticShop.coins);
    const reward = $('shop-reward-value');
    if (reward) reward.textContent = `+${DAILY_REWARD}`;
    const claim = $('shop-claim');
    const claimLabel = $('shop-claim-label');
    const canClaim = cosmeticShop.canClaimDaily();
    if (claim) {
      claim.disabled = !canClaim;
      claim.setAttribute('aria-label', canClaim ? `Забрать ${DAILY_REWARD} ежедневных монет` : 'Ежедневная награда уже получена');
    }
    if (claimLabel) claimLabel.textContent = canClaim ? 'ЗАБРАТЬ' : 'ПОЛУЧЕНО';
    const today = new Date().toISOString().slice(0, 10);
    const featured = new Set(cosmeticShop.dailyOffers().map((item) => item.id));
    if (this.shopToday !== today) this.shopToday = today;
    for (const [id, card] of this.shopCards) {
      const item = SHOP_ITEMS.find((entry) => entry.id === id);
      if (!item) continue;
      const owned = cosmeticShop.isOwned(id);
      const equipped = item.type === 'skin'
        ? settings.get('skin') === item.skinId
        : cosmeticShop.selectedPickaxe === id;
      const action = card.querySelector('[data-shop-action]');
      card.classList.toggle('is-owned', owned);
      card.classList.toggle('today', featured.has(id));
      card.hidden = this.shopFilter !== 'all' && this.shopFilter !== item.type;
      if (action) {
        if (owned) {
          action.textContent = equipped ? (item.type === 'skin' ? 'НАДЕТО' : 'ВЫБРАНО') : (item.type === 'skin' ? 'НАДЕТЬ' : 'ЭКИПИРОВАТЬ');
          action.classList.toggle('is-equip', !equipped);
          action.classList.toggle('is-equipped', equipped);
          action.disabled = equipped;
        } else {
          action.textContent = cosmeticShop.coins >= item.price ? 'КУПИТЬ' : 'МАЛО МОНЕТ';
          action.classList.remove('is-equip', 'is-equipped');
          action.disabled = cosmeticShop.coins < item.price;
        }
      }
    }
    for (const button of document.querySelectorAll('[data-shop-filter]')) {
      const active = button.dataset.shopFilter === this.shopFilter;
      button.classList.toggle('active', active);
      button.setAttribute('aria-pressed', active ? 'true' : 'false');
    }
    this.updateShopClock();
  }

  handleShopAction(itemId) {
    const item = SHOP_ITEMS.find((entry) => entry.id === itemId);
    if (!item) return;
    if (cosmeticShop.isOwned(itemId)) {
      if (item.type === 'skin') settings.set('skin', item.skinId);
      else cosmeticShop.equipPickaxe(itemId);
      this.showShopMessage(item.type === 'skin' ? `${item.name} надет.` : `${item.name} экипирована.`);
      this.refreshShop();
      return;
    }
    const result = cosmeticShop.purchase(itemId);
    if (!result.ok) {
      const msg = result.reason === 'insufficient-coins'
        ? `Не хватает монет. Забери ежедневный подарок: +${DAILY_REWARD}.`
        : 'Не удалось купить предмет.';
      this.showShopMessage(msg, true);
      return;
    }
    if (item.type === 'skin') {
      this.buildSkinCards();
      settings.set('skin', item.skinId);
    } else {
      cosmeticShop.equipPickaxe(item.id);
    }
    this.showShopMessage(`${item.name} добавлен в коллекцию.`);
    this.refreshShop();
  }

  /** Обновить витрину лобби: герой на подиуме, имя и подпись выбранного скина. */
  refreshLobby(skinId) {
    const skin = skinById(skinId);
    const hero = $('lobby-hero');
    if (hero) {
      hero.innerHTML = heroSVG(skin.id, hero.dataset.born === skin.id ? 'px-hero-idle' : 'px-hero-in');
      hero.dataset.born = skin.id;
      hero.style.setProperty('--skin-main', skin.main);
      hero.style.setProperty('--skin-accent', skin.accent);
    }
    const name = $('lobby-skin-name');
    if (name) name.textContent = skin.name;
    const tag = $('lobby-skin-tag');
    if (tag) tag.textContent = skin.name;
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
      } else if (e.code === 'BracketLeft' || e.code === 'BracketRight') {
        // [ и ] листают скины в лобби, как и клик по плитке
        if (this.tab !== 'play') return;
        const ids = SKIN_LIST.map((sk) => sk.id);
        const cur = ids.indexOf(settings.get('skin'));
        const next = (cur + (e.code === 'BracketRight' ? 1 : -1) + ids.length) % ids.length;
        this.pick('skin', ids[next]);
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
    if (!['play', 'shop', 'settings'].includes(tab)) tab = 'play';
    this.tab = tab;
    const panels = { play: $('tab-play'), shop: $('tab-shop'), settings: $('tab-settings') };
    for (const [name, panel] of Object.entries(panels)) {
      if (panel) panel.classList.toggle('hidden', name !== tab);
    }
    for (const t of document.querySelectorAll('[data-tab]')) {
      if (t.classList.contains('pm-tab')) continue;
      t.classList.toggle('active', t.dataset.tab === tab);
    }
    // Кнопки вкладок: подсветка активной (role=tab + aria-selected).
    for (const t of document.querySelectorAll('.pm-tab[data-tab]')) {
      const on = t.dataset.tab === tab;
      t.classList.toggle('active', on);
      t.setAttribute('aria-selected', on ? 'true' : 'false');
    }
    // Кнопка «Играть» видна только на вкладке игры.
    $('play-btn')?.classList.toggle('hidden', tab !== 'play');
    const panel = panels[tab];
    if (panel) {
      // перезапуск анимации появления панели при смене раздела
      panel.classList.remove('pm-enter');
      void panel.offsetWidth;
      panel.classList.add('pm-enter');
      if (tab === 'shop') this.refreshShop();
    }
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
        const mark = el.querySelector('.pm-card-check');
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
      const on = c.dataset.mode === v.mode;
      markSel(c, on);
      c.setAttribute('aria-pressed', on ? 'true' : 'false');
    }
    for (const c of document.querySelectorAll('[data-difficulty]')) {
      const on = c.dataset.difficulty === v.difficulty;
      markSel(c, on);
      c.setAttribute('aria-pressed', on ? 'true' : 'false');
    }
    for (const c of document.querySelectorAll('[data-map]')) {
      const on = c.dataset.map === v.map;
      markSel(c, on);
      c.setAttribute('aria-pressed', on ? 'true' : 'false');
    }
    for (const b of document.querySelectorAll('[data-quality]')) {
      b.classList.toggle('active', b.dataset.quality === v.quality);
    }
    // лобби: выбранная раскраска подсвечивается, герой на подиуме меняет цвет
    for (const c of document.querySelectorAll('[data-skin]')) {
      const on = c.dataset.skin === v.skin;
      markSel(c, on);
      c.setAttribute('aria-checked', on ? 'true' : 'false');
    }
    this.refreshLobby(v.skin);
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
    if (playLabel) playLabel.textContent = `${MODE_TITLES[mode.id] || mode.short} · ${diff.short}`;
    // Бейджи под кнопкой: сразу видно, что именно запустится.
    const map = MAPS[v.map] || MAPS.green || { label: 'Зелёный остров', season: 'summer' };
    const season = SEASONS[map.season] || SEASONS.summer;
    const setBadge = (id, text) => { const n = $(id); if (n) n.textContent = text; };
    setBadge('badge-mode', MODE_TITLES[mode.id] || mode.short);
    setBadge('badge-diff', diff.short);
    setBadge('badge-map', (map.label || '').toUpperCase());
    const seasonTag = $('map-season');
    if (seasonTag) seasonTag.textContent = season.label;
    this.refreshShop();
    syncSoundButton($('sound-btn'), v.muted || v.volume === 0);
  }
}
