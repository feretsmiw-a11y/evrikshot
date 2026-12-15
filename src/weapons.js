// Weapon + rarity data. Rarity works exactly like Fortnite: same gun, better stats.

import gamedata from '../shared/gamedata.json' with { type: 'json' };

const WEAPON_DESC = {
  pistol: 'Точный, лёгкий, всегда под рукой',
  smg: 'Шквал свинца вблизи',
  rifle: 'Универсальный выбор бойца',
  shotgun: 'В упор не оставляет шансов',
  sniper: 'Один выстрел — одна история',
  lmg: 'Лента патронов и много шума',
  deagle: 'Шесть патронов, каждый решает',
  marksman: 'Точный карабин для средней и дальней дистанции',
  crossbow: 'Тихий арбалет с тяжёлым болтом',
};



// Данные оружия и редкостей приходят из shared/gamedata.json — того же файла,
// который читает настольная версия. Правка в одном месте меняет ПК, сайт и APK.
export const RARITIES = gamedata.rarities.map((r) => ({
  id: r.id, label: r.label, color: r.color, mult: r.mult, weight: r.weight,
}));

export const rarityById = (id) => RARITIES.find((r) => r.id === id) || RARITIES[0];
const rarityIndex = (id) => RARITIES.findIndex((r) => r.id === id);

export const WEAPONS = Object.fromEntries(
  Object.entries(gamedata.weapons).map(([id, w]) => [id, {
    ...w, id, slot: 'gun', desc: WEAPON_DESC[id] || '',
    sx: w.sx, sy: w.sy, len: w.len,
  }]),
);

export const GUN_IDS = Object.keys(WEAPONS);
export const ITEMS = Object.fromEntries(
  Object.entries(gamedata.items || {}).map(([id, item]) => [id, { ...item, id }]),
);
export const LOOT_TABLE = gamedata.loot || {};

function rollRarity() {
  let total = 0;
  for (const r of RARITIES) total += r.weight;
  let v = Math.random() * total;
  for (const r of RARITIES) {
    v -= r.weight;
    if (v <= 0) return r;
  }
  return RARITIES[0];
}

export function rollWeapon(forceRarity = null) {
  const rarity = forceRarity ? rarityById(forceRarity) : rollRarity();
  const id = GUN_IDS[(Math.random() * GUN_IDS.length) | 0];
  return makeWeapon(id, rarity.id);
}

export function makeWeapon(id, rarityId) {
  const base = WEAPONS[id];
  const rarity = rarityById(rarityId);
  const dmg = Math.round(base.damage * rarity.mult);
  return {
    id,
    rarity: rarity.id,
    name: base.name,
    short: base.short,
    desc: base.desc,
    color: rarity.color,
    rarityLabel: rarity.label,
    stats: base,
    damage: dmg,
    magSize: base.mag,
    ammo: base.mag,
    reloadTime: base.reload,
    fireDelay: 60 / base.rpm,
    spread: base.spread,
    pellets: base.pellets,
    speed: base.speed,
    auto: base.auto,
    falloff: base.falloff,
    range: base.range,
    shake: base.shake,
    kick: base.kick,
  };
}

export function isBetter(a, b) {
  if (!a) return false;
  if (!b) return true;
  return rarityIndex(a.rarity) > rarityIndex(b.rarity);
}
