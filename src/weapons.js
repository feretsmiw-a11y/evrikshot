// Weapon + rarity data. Rarity works exactly like Fortnite: same gun, better stats.

export const RARITIES = [
  { id: 'common', label: 'Обычное', color: '#b9c2cc', mult: 1.0, weight: 38 },
  { id: 'uncommon', label: 'Необычное', color: '#5ee07a', mult: 1.09, weight: 27 },
  { id: 'rare', label: 'Редкое', color: '#41a6ff', mult: 1.18, weight: 20 },
  { id: 'epic', label: 'Эпическое', color: '#c37bff', mult: 1.3, weight: 11 },
  { id: 'legendary', label: 'Легендарное', color: '#ffb31f', mult: 1.46, weight: 4 },
];

export const rarityById = (id) => RARITIES.find((r) => r.id === id) || RARITIES[0];
const rarityIndex = (id) => RARITIES.findIndex((r) => r.id === id);

export const WEAPONS = {
  pistol: {
    id: 'pistol', name: 'Пистолет', short: 'ПИСТ', slot: 'gun',
    damage: 23, rpm: 300, mag: 12, reload: 1.15, spread: 0.015, pellets: 1,
    speed: 2000, auto: false, kick: 0.5, falloff: 0.55, range: 900, shake: 2.2,
    desc: 'Точный, лёгкий, всегда под рукой',
    sx: 30, sy: 3, len: 20,
  },
  smg: {
    id: 'smg', name: 'ПП «Оса»', short: 'ПП', slot: 'gun',
    damage: 13, rpm: 620, mag: 30, reload: 1.5, spread: 0.06, pellets: 1,
    speed: 1850, auto: true, kick: 0.35, falloff: 0.7, range: 700, shake: 1.4,
    desc: 'Шквал свинца вблизи',
    sx: 28, sy: 3, len: 16,
  },
  rifle: {
    id: 'rifle', name: 'Автомат «Буря»', short: 'АВТ', slot: 'gun',
    damage: 29, rpm: 330, mag: 25, reload: 1.9, spread: 0.028, pellets: 1,
    speed: 2400, auto: true, kick: 0.7, falloff: 0.8, range: 1150, shake: 2.6,
    desc: 'Универсальный выбор бойца',
    sx: 26, sy: 2, len: 30,
  },
  shotgun: {
    id: 'shotgun', name: 'Дробовик «Кабан»', short: 'ДРОБ', slot: 'gun',
    damage: 11, rpm: 75, mag: 6, reload: 2.1, spread: 0.15, pellets: 8,
    speed: 1700, auto: false, kick: 1.8, falloff: 1.5, range: 520, shake: 6,
    desc: 'В упор не оставляет шансов',
    sx: 28, sy: 4, len: 26,
  },
  sniper: {
    id: 'sniper', name: 'Снайперка «Гроза»', short: 'СНАЙП', slot: 'gun',
    damage: 96, rpm: 42, mag: 1, reload: 2.6, spread: 0.004, pellets: 1,
    speed: 3400, auto: false, kick: 2.6, falloff: 0.1, range: 2200, shake: 8,
    desc: 'Один выстрел — одна история',
    sx: 24, sy: 4, len: 46,
  },
};

export const GUN_IDS = Object.keys(WEAPONS);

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
