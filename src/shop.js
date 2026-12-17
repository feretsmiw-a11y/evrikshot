// Локальный магазин косметики. Каталог и цены общие с desktop-версией:
// shared/gamedata.json → cosmeticShop.
import gamedata from '../shared/gamedata.json' with { type: 'json' };

export const SHOP_CONFIG = gamedata.cosmeticShop || {};
export const SHOP_ITEMS = Array.isArray(SHOP_CONFIG.items) ? SHOP_CONFIG.items : [];
export const SHOP_ITEM_BY_ID = Object.fromEntries(SHOP_ITEMS.map((item) => [item.id, item]));
export const DAILY_REWARD = Math.max(0, Number(SHOP_CONFIG.dailyReward) || 100);
export const DEFAULT_PICKAXE = 'pickaxe_starter';
export const SHOP_STORAGE_KEY = 'evrik-cosmetics-v1';

const VALID_RARITIES = new Set(['common', 'uncommon', 'rare', 'epic', 'legendary']);
const DAY_MS = 24 * 60 * 60 * 1000;

function toDate(value) {
  const date = value instanceof Date ? new Date(value.getTime()) : new Date(value ?? Date.now());
  if (!Number.isFinite(date.getTime())) throw new TypeError('Invalid shop date');
  return date;
}

/** UTC calendar day makes the daily reward consistent across browser and desktop. */
export function utcDayKey(value = Date.now()) {
  return toDate(value).toISOString().slice(0, 10);
}

export function utcDayOrdinal(value = Date.now()) {
  const date = toDate(value);
  return Math.floor(Date.UTC(date.getUTCFullYear(), date.getUTCMonth(), date.getUTCDate()) / DAY_MS);
}

export function nextDailyResetMs(value = Date.now()) {
  const date = toDate(value);
  const next = Date.UTC(date.getUTCFullYear(), date.getUTCMonth(), date.getUTCDate() + 1);
  return Math.max(0, next - date.getTime());
}

export function rarityColor(rarity) {
  return ({
    common: '#b9c2cc',
    uncommon: '#5ee07a',
    rare: '#41a6ff',
    epic: '#c37bff',
    legendary: '#ffb31f',
  })[rarity] || '#b9c2cc';
}

function cleanState(raw) {
  const known = new Set(SHOP_ITEMS.map((item) => item.id));
  const owned = Array.isArray(raw?.owned)
    ? [...new Set(raw.owned.filter((id) => known.has(id)))]
    : [];
  // Existing players always keep the starter tool; legacy skins remain free.
  if (known.has(DEFAULT_PICKAXE) && !owned.includes(DEFAULT_PICKAXE)) owned.unshift(DEFAULT_PICKAXE);
  const selected = SHOP_ITEM_BY_ID[raw?.pickaxe];
  const pickaxe = selected?.type === 'pickaxe' && owned.includes(selected.id) ? selected.id : DEFAULT_PICKAXE;
  const lastDailyClaim = typeof raw?.lastDailyClaim === 'string'
    && /^\d{4}-\d{2}-\d{2}$/.test(raw.lastDailyClaim) ? raw.lastDailyClaim : null;
  const coins = Number(raw?.coins);
  return {
    version: 1,
    coins: Number.isFinite(coins) ? Math.max(0, Math.min(1_000_000_000, Math.trunc(coins))) : 0,
    owned,
    pickaxe,
    lastDailyClaim,
  };
}

export class CosmeticShop {
  constructor(storage) {
    this.storage = storage ?? (typeof localStorage !== 'undefined' ? localStorage : null);
    this.listeners = new Set();
    this.state = cleanState(null);
    this.load();
  }

  load() {
    try {
      const raw = this.storage?.getItem(SHOP_STORAGE_KEY);
      this.state = cleanState(raw ? JSON.parse(raw) : null);
    } catch {
      this.state = cleanState(null);
    }
    return this.state;
  }

  save() {
    try { this.storage?.setItem(SHOP_STORAGE_KEY, JSON.stringify(this.state)); } catch { /* private mode / quota */ }
    for (const listener of this.listeners) listener(this.state);
    return this.state;
  }

  on(listener) {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  }

  get coins() { return this.state.coins; }
  get owned() { return this.state.owned; }
  get selectedPickaxe() { return this.state.pickaxe; }
  isOwned(itemId) { return this.state.owned.includes(itemId); }

  /** All original 12 skins stay unlocked; new shop skins unlock on purchase. */
  isSkinOwned(skinId) {
    const shopItem = SHOP_ITEMS.find((item) => item.type === 'skin' && item.skinId === skinId);
    return !shopItem || this.isOwned(shopItem.id);
  }

  canClaimDaily(value = Date.now()) {
    return this.state.lastDailyClaim !== utcDayKey(value);
  }

  claimDaily(value = Date.now()) {
    if (!this.canClaimDaily(value)) return { ok: false, reason: 'already-claimed', coins: this.coins };
    this.state.coins = Math.min(1_000_000_000, this.coins + DAILY_REWARD);
    this.state.lastDailyClaim = utcDayKey(value);
    this.save();
    return { ok: true, coins: this.coins, reward: DAILY_REWARD };
  }

  purchase(itemId) {
    const item = SHOP_ITEM_BY_ID[itemId];
    if (!item) return { ok: false, reason: 'unknown-item' };
    if (this.isOwned(itemId)) return { ok: false, reason: 'owned', item };
    const price = Math.max(0, Math.trunc(Number(item.price) || 0));
    if (this.coins < price) return { ok: false, reason: 'insufficient-coins', item, coins: this.coins };
    this.state.coins -= price;
    this.state.owned.push(itemId);
    this.save();
    return { ok: true, item, coins: this.coins };
  }

  equipPickaxe(itemId) {
    const item = SHOP_ITEM_BY_ID[itemId];
    if (!item || item.type !== 'pickaxe' || !this.isOwned(itemId)) return false;
    if (this.state.pickaxe === itemId) return true;
    this.state.pickaxe = itemId;
    this.save();
    return true;
  }

  /** Four daily highlights rotate deterministically; the full catalogue stays available. */
  dailyOffers(value = Date.now()) {
    const count = Math.max(1, Math.trunc(Number(SHOP_CONFIG.dailyOfferCount) || 4));
    const skins = SHOP_ITEMS.filter((item) => item.type === 'skin');
    const pickaxes = SHOP_ITEMS.filter((item) => item.type === 'pickaxe' && item.id !== DEFAULT_PICKAXE);
    const rotate = (items, offset, take) => {
      if (!items.length) return [];
      const start = offset % items.length;
      return Array.from({ length: Math.min(take, items.length) }, (_, i) => items[(start + i) % items.length]);
    };
    const day = utcDayOrdinal(value);
    const skinCount = Math.ceil(count / 2);
    const pickCount = count - skinCount;
    return [
      ...rotate(skins, day, skinCount),
      ...rotate(pickaxes, day + 1, pickCount),
    ];
  }
}

export const cosmeticShop = new CosmeticShop();

// Keep malformed data from making the menu show an unknown color or price tier.
export function shopItemMeta(item) {
  if (!item) return { rarity: 'common', rarityColor: rarityColor('common'), price: 0 };
  const rarity = VALID_RARITIES.has(item.rarity) ? item.rarity : 'common';
  const price = Math.max(0, Math.trunc(Number(item.price) || 0));
  return { ...item, rarity, rarityColor: rarityColor(rarity), price };
}
