import assert from 'node:assert/strict';
import {
  CosmeticShop,
  DAILY_REWARD,
  DEFAULT_PICKAXE,
  SHOP_CONFIG,
  SHOP_ITEMS,
  SHOP_STORAGE_KEY,
  utcDayKey,
  utcDayOrdinal,
} from '../src/shop.js';

class MemoryStorage {
  #data = new Map();
  getItem(key) { return this.#data.get(key) ?? null; }
  setItem(key, value) { this.#data.set(key, String(value)); }
}

const dayA = new Date('2026-12-11T23:59:59.000Z');
const dayB = new Date('2026-12-12T00:00:00.000Z');
assert.equal(DAILY_REWARD, 100, 'daily reward uses the shared 100-coin config');
assert.equal(utcDayKey(dayA), '2026-12-11');
assert.equal(utcDayKey(dayB), '2026-12-12');
assert.equal(utcDayOrdinal(dayB) - utcDayOrdinal(dayA), 1, 'UTC day ordinal advances at midnight');

const storage = new MemoryStorage();
const shop = new CosmeticShop(storage);
assert.equal(shop.coins, 0);
assert.deepEqual(shop.owned, [DEFAULT_PICKAXE], 'new players get the starter pickaxe');
assert.equal(shop.selectedPickaxe, DEFAULT_PICKAXE);
assert.equal(shop.isSkinOwned('crimson'), true, 'legacy/base skins remain free');
assert.equal(shop.isSkinOwned('forge'), false, 'shop skins are locked until purchased');
assert.equal(shop.canClaimDaily(dayA), true);
assert.deepEqual(shop.claimDaily(dayA), { ok: true, coins: 100, reward: 100 });
assert.deepEqual(shop.claimDaily(dayA), { ok: false, reason: 'already-claimed', coins: 100 });
assert.equal(shop.canClaimDaily(dayB), true, 'the next UTC day unlocks another reward');
assert.equal(shop.claimDaily(dayB).coins, 200);
assert.equal(new CosmeticShop(storage).coins, 200, 'daily reward persists in storage');

const offersA = shop.dailyOffers(dayA);
const offersB = shop.dailyOffers(dayB);
assert.equal(offersA.length, SHOP_CONFIG.dailyOfferCount);
assert.equal(new Set(offersA.map((item) => item.id)).size, offersA.length);
assert.equal(offersA.filter((item) => item.type === 'skin').length, 2);
assert.equal(offersA.filter((item) => item.type === 'pickaxe').length, 2);
assert.notDeepEqual(offersA.map((item) => item.id), offersB.map((item) => item.id),
  'featured offers rotate at UTC midnight');

const skins = SHOP_ITEMS.filter((item) => item.type === 'skin');
const pickaxes = SHOP_ITEMS.filter((item) => item.type === 'pickaxe' && item.id !== DEFAULT_PICKAXE);
assert.ok(skins.every((item) => item.price >= 250 && item.price <= 1000));
assert.ok(pickaxes.every((item) => item.price >= 400 && item.price <= 1200));
assert.equal(shop.purchase('skin_forge').reason, 'insufficient-coins');
assert.equal(shop.purchase('not-a-cosmetic').reason, 'unknown-item');

const fundedStorage = new MemoryStorage();
fundedStorage.setItem(SHOP_STORAGE_KEY, JSON.stringify({
  version: 1,
  coins: 1500,
  owned: [DEFAULT_PICKAXE],
  pickaxe: DEFAULT_PICKAXE,
  lastDailyClaim: null,
}));
const funded = new CosmeticShop(fundedStorage);
assert.equal(funded.purchase('skin_forge').ok, true);
assert.equal(funded.coins, 850);
assert.equal(funded.isSkinOwned('forge'), true);
assert.equal(funded.purchase('skin_forge').reason, 'owned', 'duplicate skin purchase is rejected');
assert.equal(funded.purchase('pickaxe_cinder').ok, true);
assert.equal(funded.coins, 400);
assert.equal(funded.equipPickaxe('pickaxe_cinder'), true);
assert.equal(funded.selectedPickaxe, 'pickaxe_cinder');
assert.equal(funded.equipPickaxe('pickaxe_rift'), false, 'unowned pickaxe cannot be equipped');
const restored = new CosmeticShop(fundedStorage);
assert.equal(restored.coins, 400);
assert.equal(restored.isOwned('skin_forge'), true);
assert.equal(restored.selectedPickaxe, 'pickaxe_cinder');

console.log('✓ cosmetic shop: UTC reward, rotating offers, prices, purchase, equip and persistence');
