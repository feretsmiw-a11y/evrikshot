// Проверка паритета платформ: веб, телефон (APK), single-file HTML и настольная
// версия должны получить ОДНИ И ТЕ ЖЕ числа. Источник правды — shared/gamedata.json.
//
// Тест падает (код 1), если:
//   • веб-модуль оружия не совпадает с shared/gamedata.json;
//   • настольная версия (pygame) читает другие значения;
//   • у любого оружия нет параметров, нужных отрисовке;
//   • версия приложения расходится в 5 обязательных местах.
//
// Запуск: node tools/parity-test.mjs   (входит в npm test и в CI)
import { readFileSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const here = dirname(fileURLToPath(import.meta.url));
const root = join(here, '..');

let failures = 0;
const ok = (name) => console.log(`  ✓ ${name}`);
const bad = (name, detail) => {
  failures += 1;
  console.error(`  ✗ ${name}${detail ? ` — ${detail}` : ''}`);
};
const check = (cond, name, detail) => (cond ? ok(name) : bad(name, detail));

const readJSON = (rel) => JSON.parse(readFileSync(join(root, rel), 'utf8'));
const readText = (rel) => readFileSync(join(root, rel), 'utf8');

const data = readJSON('shared/gamedata.json');

// ---------------------------------------------------------------- 1. веб
console.log('паритет: веб ↔ shared/gamedata.json');
globalThis.window = globalThis.window || { devicePixelRatio: 1, innerWidth: 1280, innerHeight: 720, addEventListener: () => {} };
const { WEAPONS, RARITIES, GUN_IDS, ITEMS, LOOT_TABLE } = await import(join(root, 'src', 'weapons.js'));

check(Object.keys(WEAPONS).length === Object.keys(data.weapons).length,
  'одинаковый список оружия', `${Object.keys(WEAPONS)} vs ${Object.keys(data.weapons)}`);
for (const [id, w] of Object.entries(data.weapons)) {
  const web = WEAPONS[id];
  if (!web) { bad(`оружие ${id} есть в вебе`); continue; }
  const diffs = Object.entries(w)
    .filter(([k, v]) => typeof v === 'number' || typeof v === 'boolean' || typeof v === 'string')
    .filter(([k, v]) => web[k] !== v)
    .map(([k, v]) => `${k}: ${web[k]} ≠ ${v}`);
  check(diffs.length === 0, `${id}: все ТТХ совпадают`, diffs.join(', '));
  // отрисовка оружия в руках должна иметь размеры
  check(['sx', 'sy', 'len'].every((k) => typeof web[k] === 'number'), `${id}: размеры для отрисовки`);
}
check(GUN_IDS.length === Object.keys(data.weapons).length,
  `в игре ${Object.keys(data.weapons).length} стволов`, `сейчас ${GUN_IDS.length}`);
check(['marksman', 'crossbow'].every((id) => GUN_IDS.includes(id)),
  'новые карабин и арбалет зарегистрированы');
const webAudio = readText('src/audio.js');
const webGameSource = readText('src/game.js');
const webRenderSource = readText('src/render.js');
const desktopSource = readText('desktop/game.py');
check(webRenderSource.includes('const spriteH = p.r * 2.8')
  && desktopSource.includes('a.r * 2.8'),
  'боевой герой увеличен одинаково в вебе и на ПК');
const webActorRender = webRenderSource.slice(
  webRenderSource.indexOf('  _drawPlayers('), webRenderSource.indexOf('  _drawStorm('));
const desktopActorRender = desktopSource.slice(
  desktopSource.indexOf('    def draw_actor('), desktopSource.indexOf('    def draw_actors('));
check(webActorRender.includes('ctx.drawImage(hero.body')
  && !webActorRender.includes('ctx.rotate(angle + Math.PI / 2);')
  && webActorRender.includes('ctx.rotate(angle);')
  && webActorRender.includes('const angle = interpolateRenderAngle(p, alpha);')
  && !desktopSource.includes('pygame.transform.rotate(body, -q - 90)')
  && !desktopActorRender.includes('self._orient_hero_sprite(body, mask, ang)')
  && desktopActorRender.includes('self._hero_sprite_layout(body, (sx, sy))')
  && desktopActorRender.includes('self.screen.blit(body, body_rect)')
  && desktopActorRender.includes('ang = a.angle')
  && desktopActorRender.includes('draw_gun_model(self.screen, a.weapon, origin_x, origin_y, ang, model_len, a.skin[0])'),
  'персонаж остаётся вертикальным, оружие отдельно следует прицелу на обеих платформах');
check(webActorRender.includes('ctx.arc(0, 0, p.r + 5, 0, TAU);')
  && desktopActorRender.includes('tag = self.fonts.tiny.render("ТЫ"')
  && desktopActorRender.indexOf('self.screen.blit(body, body_rect)') < desktopActorRender.indexOf('if a is game.player:'),
  'кольцо и метка «ТЫ» рисуются отдельными UI-слоями, а не в пиксельном спрайте');
check(webGameSource.includes("input.hit('KeyG')") && webGameSource.includes("input.hit('KeyH')"),
  'веб: аптечка и щит используются клавишами G/H');
check(desktopSource.includes('pygame.K_g') && desktopSource.includes('pygame.K_h'),
  'десктоп: аптечка и щит используются клавишами G/H');
check(desktopSource.includes('get("useDuration", 1.5)'),
  'десктоп берёт длительность расходника из shared/gamedata.json');
for (const id of ['marksman', 'crossbow']) {
  check(webAudio.includes(`case '${id}':`), `веб: отдельный звук для ${id}`);
  check(desktopSource.includes(`self.sounds["${id}"]`), `десктоп: отдельный звук для ${id}`);
}
check(webAudio.includes('heal() {') && desktopSource.includes('self.sounds["heal"]'),
  'веб и десктоп имеют звук завершения лечения/восстановления щита');
const webItems = Object.fromEntries(Object.entries(ITEMS).map(([id, { id: _itemId, ...item }]) => [id, item]));
check(JSON.stringify(webItems) === JSON.stringify(data.items), 'веб: предметы совпадают с общими данными');
check(JSON.stringify(LOOT_TABLE) === JSON.stringify(data.loot), 'веб: таблица лута совпадает с общими данными');
const lootWeight = Object.values(LOOT_TABLE.weights || {}).reduce((sum, weight) => sum + weight, 0);
check(Math.abs(lootWeight - 1) < 1e-9, 'веса обычного лута суммируются в 1', String(lootWeight));
check(['medkit', 'shield', 'ammo', 'adrenaline'].every((id) => Object.hasOwn(ITEMS, id)),
  'все четыре предмета определены для веба');
{
  const { rollLoot, rollChestLoot } = await import(join(root, 'src', 'mapgen.js'));
  const originalRandom = Math.random;
  const withRandom = (values, fn) => {
    let i = 0;
    Math.random = () => values[Math.min(i++, values.length - 1)];
    try { return fn(); } finally { Math.random = originalRandom; }
  };
  const weapon = withRandom([0.1, 0.1, 0.1], () => rollLoot());
  const medkit = withRandom([0.7, 0.1], () => rollLoot());
  const ammo = withRandom([0.82], () => rollLoot());
  const adrenaline = withRandom([0.98], () => rollLoot());
  const chest = withRandom([0.95, 0.1, 0.1, 0.9], () => rollChestLoot());
  check(weapon.type === 'weapon' && GUN_IDS.includes(weapon.id), 'лут выбрасывает оружие из общего списка');
  check(medkit.type === 'item' && medkit.id === 'medkit', 'таблица лута выдаёт аптечку');
  check(ammo.type === 'ammo' && ammo.id === 'ammo', 'таблица лута выдаёт боезапас');
  check(adrenaline.type === 'item' && adrenaline.id === 'adrenaline', 'таблица лута выдаёт адреналин');
  check(chest.length === 2 && chest[0].type === 'weapon' && chest[1].id === 'adrenaline',
    'сундук гарантирует оружие и выбирает вторую награду по общей таблице');
}

const webRar = RARITIES.map((r) => [r.id, r.label, r.color, r.mult, r.weight]);
const dataRar = data.rarities.map((r) => [r.id, r.label, r.color, r.mult, r.weight]);
check(JSON.stringify(webRar) === JSON.stringify(dataRar), 'редкости: цвет, множитель и шанс совпадают');

// Скины, категории и герой: shared/gamedata.json — источник для веба и ПК.
const {
  SKIN_LIST, SKIN_CATEGORIES, SKIN_CATEGORY_BY_ID, SKIN_PAIRS, HERO, BATTLE_HERO,
  heroFramesForSkin, heroGridForSkin, heroPalette, skinById, skinsInCategory,
} = await import(join(root, 'src', 'skins.js'));
const dataSkins = data.skins.map((s) => [s.id, s.name, s.main, s.accent, s.category]);
const webSkins = SKIN_LIST.map((s) => [s.id, s.name, s.main, s.accent, s.category]);
check(data.skins.length === 16, 'в gamedata 12 базовых и 4 магазинных скина', String(data.skins.length));
check(JSON.stringify(webSkins) === JSON.stringify(dataSkins), 'скины: id, имя, цвета и категория совпадают');
check(JSON.stringify(SKIN_PAIRS) === JSON.stringify(data.skins.map((s) => [s.main, s.accent])),
  'скины: пары [основной, акцент] в том же порядке');
const expectedCategories = [
  ['classic', 'Classic', 'Standard characters with distinctive clothing and appearance.'],
  ['military', 'Military', 'Military looks, tactical clothing, and equipment.'],
  ['futuristic', 'Futuristic', 'Futuristic, cyberpunk, neon, and technology-inspired outfits.'],
  ['fantasy', 'Fantasy', 'Fantasy characters such as knights, mages, and unusual creatures.'],
  ['sport', 'Sport', 'Sportswear, street style, and modern looks.'],
  ['streetwear', 'Streetwear', 'Hoodies, jackets, masks, sneakers, and urban fashion.'],
  ['robot', 'Robot', 'Robots, cyborgs, and mechanical characters.'],
  ['animal', 'Animal', 'Animal characters and anthropomorphic creatures.'],
  ['elite', 'Elite', 'Rare, detailed, premium looks.'],
  ['original', 'Original', 'Fully original characters with unusual designs.'],
];
const actualCategories = SKIN_CATEGORIES.map(({ id, name, description }) => [id, name, description]);
check(JSON.stringify(actualCategories) === JSON.stringify(expectedCategories)
  && JSON.stringify(data.skinCategories.map(({ id, name, description }) => [id, name, description]))
    === JSON.stringify(expectedCategories), 'в gamedata есть десять категорий с описаниями стилей');
check(Object.keys(SKIN_CATEGORY_BY_ID).length === 10
  && SKIN_LIST.every((skin) => SKIN_CATEGORY_BY_ID[skin.category]),
  'каждый скин связан с известной категорией');
check(SKIN_CATEGORIES.every((category) => skinsInCategory(category.id).length > 0
  && skinsInCategory(category.id).every((skin) => skin.category === category.id))
  && skinsInCategory('all').length === SKIN_LIST.length,
  'каталог фильтрует персонажей по всем категориям и показывает полный список');
const webSkinFrames = Object.fromEntries(SKIN_LIST.map((skin) => [skin.id, heroFramesForSkin(skin)]));
const webSkinIdle = SKIN_LIST.map((skin) => heroGridForSkin(skin).join(''));
check(webSkinIdle.length === 16 && new Set(webSkinIdle).size === 16
  && SKIN_LIST.every((skin) => webSkinFrames[skin.id].length === 5
    && webSkinFrames[skin.id].every((frame) => frame.length === 34 && frame.every((row) => row.length === 24))),
  'в каталоге 16 разных персонажей с индивидуальными idle-образами и четырьмя кадрами шага');
check(webSkinFrames[SKIN_LIST[0].id]?.[0]?.every((row) => [...row].every((ch) =>
  ch === '.' || Object.hasOwn(HERO.palette, ch))), 'в пиксельном арте используется общая палитра');
check(HERO.cols === 24 && HERO.rows === 34 && HERO.grid.length === 34
  && HERO.grid.every((r) => r.length === 24), 'герой лобби: сетка 24×34');
check(HERO.grid.every((r) => [...r].every((ch) => ch === '.' || Object.hasOwn(HERO.palette, ch))),
  'герой лобби: все символы сетки есть в палитре');
const idleHasLegs = BATTLE_HERO.idle.slice(25).some((row) => /F.+F/.test(row))
  && BATTLE_HERO.idle.at(-1).split('').some((ch) => ch !== '.');
check(HERO.grid.every((row, i) => row === BATTLE_HERO.idle[i]) && idleHasLegs,
  'герой лобби: idle совпадает с боевым и показывает две ноги');
const battleFrames = [BATTLE_HERO.idle, ...(BATTLE_HERO.walk || [])];
check(BATTLE_HERO.cols === 24 && BATTLE_HERO.rows === 34
  && BATTLE_HERO.idle?.length === 34 && BATTLE_HERO.idle.every((r) => r.length === 24),
  'боевой герой: idle — сетка 24×34');
check(BATTLE_HERO.walk?.length === 4
  && BATTLE_HERO.walk.every((frame) => frame.length === 34 && frame.every((r) => r.length === 24)),
  'боевой герой: четыре кадра ходьбы 24×34');
check(JSON.stringify(BATTLE_HERO.pivot) === JSON.stringify(data.battleHero.pivot)
  && BATTLE_HERO.pivot.x === BATTLE_HERO.cols / 2
  && BATTLE_HERO.pivot.y === BATTLE_HERO.rows - 2,
  'fallback-герой: общая точка опоры ходовых ног');
check(idleHasLegs
  && BATTLE_HERO.walk.every((frame) => frame.slice(25).some((row) => row.includes('F'))),
  'fallback-герой: ноги видны в покое и шагают в ходовых кадрах');
check(new Set(BATTLE_HERO.walk?.map((frame) => frame.join('')) || []).size >= 3,
  'fallback-герой: кадры ходьбы содержат разные шаги');
check(battleFrames.every((frame) => frame.every((r) => [...r].every((ch) =>
  ch === '.' || Object.hasOwn(BATTLE_HERO.palette, ch)))),
  'боевой герой: все символы кадров есть в палитре');
{
  const sk = skinById('crimson');
  const pal = heroPalette(sk);
  check(pal.M === sk.main && pal.A === sk.accent, 'герой: палитра раскрывает @main и @accent');
  check(pal.K === HERO.palette.K && pal.V === HERO.palette.V
    && pal.T === HERO.palette.T && pal.t === HERO.palette.t && pal.F === HERO.palette.F,
  'fallback-герой: общая палитра задаёт контрастные цвета и ходовые ноги');
}

// --------------------------------------------------------- 2. настольная
console.log('паритет: настольная версия ↔ shared/gamedata.json');
let pyOut = null;
try {
  pyOut = execFileSync('python3', ['-c', `
import importlib.util, json, sys
from datetime import datetime, timezone
spec = importlib.util.spec_from_file_location("g", r"${join(root, 'desktop', 'game.py')}")
m = importlib.util.module_from_spec(spec)
sys.modules["g"] = m
spec.loader.exec_module(m)
print(json.dumps({
  "weapons": {k: {kk: vv for kk, vv in v.items() if kk != "length"} for k, v in m.WEAPONS.items()},
  "lengths": {k: v["length"] for k, v in m.WEAPONS.items()},
  "rarities": [[r[0], r[1], "#%02x%02x%02x" % r[2], r[3], r[4]] for r in m.RARITIES],
  "skins": [{"id": s["id"], "name": s["name"],
             "main": "#%02x%02x%02x" % s["main"], "accent": "#%02x%02x%02x" % s["accent"],
             "category": s["category"]}
            for s in m.SKIN_LIST],
  "skin_categories": m.SKIN_CATEGORIES,
  "skin_art": {s["id"]: m.hero_frames_for_skin(s) for s in m.SKIN_LIST},
  "hero_rows": len(m.HERO.get("grid") or []),
  "hero_cols": len((m.HERO.get("grid") or [""])[0]),
  "hero_idle_has_legs": any("F" in row for row in (m.HERO.get("grid") or [])[25:]),
  "battle_hero": {
    "cols": m.BATTLE_HERO.get("cols"),
    "rows": m.BATTLE_HERO.get("rows"),
    "pivot": m.BATTLE_HERO.get("pivot"),
    "idle_valid": len(m.BATTLE_HERO.get("idle") or []) == m.BATTLE_HERO.get("rows")
      and all(len(row) == m.BATTLE_HERO.get("cols") for row in (m.BATTLE_HERO.get("idle") or [])),
    "idle_has_legs": any("F" in row for row in (m.BATTLE_HERO.get("idle") or [])[25:]),
    "walk_count": len(m.BATTLE_HERO.get("walk") or []),
    "walk_valid": all(len(frame) == m.BATTLE_HERO.get("rows")
      and all(len(row) == m.BATTLE_HERO.get("cols") for row in frame)
      for frame in (m.BATTLE_HERO.get("walk") or [])),
  },
  "default_skin": m.DEFAULT_SKIN,
  "shop_daily_reward": m.SHOP_DAILY_REWARD,
  "shop_daily_offers": [item["id"] for item in m.shop_daily_offers(
    datetime(2026, 12, 11, 23, 59, tzinfo=timezone.utc))],
  "weapon_styles": sorted(m.WEAPONS_STYLE),
  "items": m.ITEMS,
  "loot": m.LOOT_TABLE,
}, ensure_ascii=False))
`], { cwd: root, encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'] });
} catch (err) {
  const msg = String(err.stderr || err);
  // На раннерах без pygame (Release, Android, Pages) сравнение с десктопным
  // движком пропускается — его отдельно проверяет workflow Desktop build.
  if (/pygame|ModuleNotFoundError|No module named/i.test(msg)) {
    console.log('  – десктопный движок не проверяется здесь (нет pygame) — это делает workflow Desktop build');
  } else {
    bad('десктопный движок читает shared/gamedata.json', msg.slice(0, 400));
  }
}
if (pyOut) {
  const py = JSON.parse(pyOut);
  const { cosmeticShop, DAILY_REWARD } = await import(join(root, 'src', 'shop.js'));
  const referenceOffers = cosmeticShop.dailyOffers(new Date('2026-12-11T23:59:00.000Z'))
    .map((item) => item.id);
  check(py.shop_daily_reward === DAILY_REWARD && DAILY_REWARD === data.cosmeticShop.dailyReward,
    'ежедневная награда совпадает между вебом, desktop и gamedata');
  check(JSON.stringify(py.shop_daily_offers) === JSON.stringify(referenceOffers),
    'ротация витрины по UTC совпадает между вебом и desktop',
    `${py.shop_daily_offers} ≠ ${referenceOffers}`);
  check(Object.keys(py.weapons).length === Object.keys(data.weapons).length,
    'десктоп: столько же стволов', `${Object.keys(py.weapons)}`);
  check(JSON.stringify(py.items) === JSON.stringify(data.items), 'десктоп: предметы совпадают с общими данными');
  check(JSON.stringify(py.loot) === JSON.stringify(data.loot), 'десктоп: таблица лута совпадает с общими данными');
  check(['marksman', 'crossbow'].every((id) => py.weapon_styles.includes(id)),
    'десктоп: новые стволы имеют отдельные силуэты');
  for (const [id, w] of Object.entries(data.weapons)) {
    const dw = py.weapons[id];
    if (!dw) { bad(`десктоп: оружие ${id}`); continue; }
    const diffs = Object.entries(w)
      .filter(([k]) => k !== 'len' && k !== 'sx' && k !== 'sy')
      .filter(([k, v]) => dw[k] !== v)
      .map(([k, v]) => `${k}: ${dw[k]} ≠ ${v}`);
    check(diffs.length === 0, `десктоп ${id}: ТТХ совпадают`, diffs.join(', '));
    check(py.lengths[id] === w.len, `десктоп ${id}: длина ствола ${w.len}`);
  }
  check(JSON.stringify(py.rarities) === JSON.stringify(dataRar), 'десктоп: редкости совпадают');
  const pySkins = py.skins.map((s) => [s.id, s.name, s.main, s.accent, s.category]);
  check(JSON.stringify(pySkins) === JSON.stringify(dataSkins), 'десктоп: скины и категории совпадают с gamedata');
  check(JSON.stringify(py.skin_art) === JSON.stringify(webSkinFrames),
    'десктоп: индивидуальные персонажи и кадры шага совпадают с вебом');
  check(JSON.stringify(py.skin_categories.map(({ id, name, description }) => [id, name, description]))
    === JSON.stringify(expectedCategories), 'десктоп: десять категорий и описания совпадают');
  check(py.hero_rows === 34 && py.hero_cols === 24 && py.hero_idle_has_legs,
    'десктоп: герой лобби 24×34 с ногами в покое', `${py.hero_cols}×${py.hero_rows}`);
  check(py.battle_hero.cols === 24 && py.battle_hero.rows === 34
    && py.battle_hero.idle_valid && py.battle_hero.idle_has_legs
    && py.battle_hero.walk_count === 4 && py.battle_hero.walk_valid,
  'десктоп: боевой idle и четыре кадра ходьбы корректно загружаются');
  check(JSON.stringify(py.battle_hero.pivot) === JSON.stringify(data.battleHero.pivot),
    'десктоп: pivot ступней совпадает с общими данными');
  check(py.default_skin === 'crimson', 'десктоп: скин по умолчанию совпадает', py.default_skin);
}

// ------------------------------------------------------------ 3. настройки
console.log('паритет: набор настроек');
{
  const pyText = readText('desktop/game.py');
  const defaultsBlock = (pyText.match(/DEFAULT_SETTINGS = dict\(([\s\S]*?)\)\n/) || [])[1] || '';
  const pyKeys = new Set([...defaultsBlock.matchAll(/(\w+)=/g)].map((m) => m[1]));
  const { DEFAULTS, QUALITY, FPS_LIMITS } = await import(join(root, 'src', 'settings.js'));
  const webToPy = { showFps: 'show_fps', aimAssist: 'aim_assist', screenShake: 'screen_shake',
    fpsLimit: 'fps_limit', postFX: 'post_fx', mute: 'muted' };
  // Ядро настроек обязано быть на всех платформах. Остальные — только там, где
  // имеют смысл (сенсорные стики, курсор мыши), и это зафиксировано списком.
  const CORE = ['volume', 'muted', 'sensitivity', 'aim_assist', 'screen_shake',
    'show_fps', 'quality', 'fps_limit', 'post_fx', 'detail'];
  const PLATFORM_ONLY = ['mode', 'difficulty', 'invertSticks', 'targetFps', 'showPing',
    'crosshair', 'damageNumbers', 'hitMarkers', 'autoQuality'];
  const missing = CORE.filter((k) => !pyKeys.has(k));
  check(missing.length === 0, 'ядро настроек есть на десктопе', missing.join(', '));
  const strayed = Object.keys(DEFAULTS).map((k) => webToPy[k] || k)
    .filter((k) => !pyKeys.has(k) && !PLATFORM_ONLY.includes(k));
  check(strayed.length === 0, 'нет забытых настроек вне списка платформенных', strayed.join(', '));
  check(FPS_LIMITS.length === 4, 'четыре варианта ограничителя кадра');
  // Набор и порядок совпадают с десктопом: раньше в вебе не было 120 fps,
  // а на десктопе — «без лимита» в другом месте, и выбор не совпадал.
  const pyFps = [...pyText.matchAll(/"fps:(\d+)"/g)].map((m) => m[1]);
  const webFps = FPS_LIMITS.map((f) => (f.fps === null ? '0' : String(f.fps)));
  check(JSON.stringify(pyFps) === JSON.stringify(webFps),
    'варианты ограничителя кадра совпадают с десктопом', `${webFps} != ${pyFps}`);
  check(webFps.includes('120'), 'есть вариант 120 fps');
  const offLimit = FPS_LIMITS.find((f) => f.fps === null);
  check(!!offLimit, 'есть режим «без ограничения»');
  check(offLimit?.label === 'Без лимита', 'в вебе режим подписан «Без лимита»', offLimit?.label);
  const gText = readText('desktop/game.py');
  check(/БЕЗ ЛИМИТА/.test(gText), 'на десктопе та же подпись «БЕЗ ЛИМИТА»');
  const fpsHint = 'В браузере видимые кадры ограничены герцовкой экрана';
  check(readText('index.html').includes(fpsHint),
    'веб объясняет ограничение видимых кадров герцовкой дисплея');
  check(readText('desktop/menu_pixel.py').includes('Видимая частота не выше герцовки дисплея'),
    'десктоп объясняет ограничение видимых кадров герцовкой дисплея');
  // «без лимита» = 0 кадров ограничения; раньше 0 молча превращался в 60
  check(/or 0\)/.test(gText) && !/fps_limit", 60\) or 60/.test(gText),
    'десктоп читает fps_limit=0 как «без лимита», а не как 60');
  for (const q of Object.values(QUALITY)) {
    check(typeof q.postFX === 'number' && typeof q.dpr === 'number', `пресет «${q.label}» полный`);
  }
  const qText = readText('desktop/game.py');
  check(/QUALITY_TIERS = /.test(qText), 'на десктопе те же три пресета качества');
}

// ------------------------------------------------------------- 4. версия
console.log('паритет: версия во всех местах сборки');
const pkg = readJSON('package.json');
const lock = readJSON('package-lock.json');
const main = readText('src/main.js');
const gradle = readText('android/app/build.gradle');
const buildPy = readText('desktop/build.py');
const version = pkg.version;
const named = [
  ['package.json', version],
  ['package-lock.json', lock.version],
  ['package-lock root', lock.packages?.['']?.version],
  ['src/main.js', (main.match(/registerServiceWorker\(['"]([\d.]+)['"]\)/) || [])[1]],
  ['android/build.gradle', (gradle.match(/versionName\s+"([^"]+)"/) || [])[1]],
  ['desktop/build.py', (buildPy.match(/VERSION\s*=\s*"([^"]+)"/) || [])[1]],
];
const wrong = named.filter(([, v]) => v !== version).map(([n, v]) => `${n}=${v}`);
check(wrong.length === 0, `версия ${version} во всех 6 местах`, wrong.join(', '));
const code = Number((gradle.match(/versionCode\s+(\d+)/) || [])[1]);
check(Number.isInteger(code) && code > 0, `versionCode = ${code}`);

// -------------------------------------------- 5. одинаковое движение и HUD
console.log('паритет: физика и параметры игрока');
const pyText = readText('desktop/game.py');
const gameText = readText('src/game.js');
check(pyText.includes('320 if sprint else 235'), 'десктоп: скорость 235 / бег 320');
check(/320 : 235/.test(gameText), 'веб: скорость 235 / бег 320');
check(gameText.includes('0.16') && pyText.includes('0.16'), 'рывок: длительность 0.16 с');
check(gameText.includes('1.6') && pyText.includes('1.6'), 'рывок: кулдаун 1.6 с');

// ---------------------------------------------- 6. логотип (2.6.0)
console.log('паритет: логотип-цветок');
const brand = data.brand;
check(!!brand && brand.petals >= 5, `блок brand описан: ${brand?.petals} лепестков`);
check(brand.petalOuter > brand.petalInner && brand.petalWidth > 0,
  'лепесток: внешний радиус больше внутреннего', `${brand.petalInner} < ${brand.petalOuter}`);

// веб-функция формы должна читать те же числа из gamedata
const brandModule = await import(join(root, 'src', 'brand.js'));
check(brandModule.BRAND.petals === brand.petals, 'веб берёт число лепестков из gamedata');
const petals = brandModule.flowerPetals();
check(petals.length === brand.petals && petals.every((p) => p.length > 8),
  'веб: у каждого лепестка есть контур');
// все точки в пределах сетки 64×64 — иначе знак обрежется в иконке
const flat = petals.flat();
check(flat.every(([x, y]) => x >= -0.5 && x <= 64.5 && y >= -0.5 && y <= 64.5),
  'веб: цветок целиком в сетке 64×64',
  `x ${Math.min(...flat.map((p) => p[0])).toFixed(1)}..${Math.max(...flat.map((p) => p[0])).toFixed(1)}, ` +
  `y ${Math.min(...flat.map((p) => p[1])).toFixed(1)}..${Math.max(...flat.map((p) => p[1])).toFixed(1)}`);

// настольная версия читает тот же блок и считает ту же геометрию
check(/BRAND = GAMEDATA\["brand"\]/.test(pyText), 'десктоп читает brand из shared/gamedata.json');
check(pyText.includes('def draw_brand_flower('), 'десктоп: функция рисования цветка');
check(!/pygame\.draw\.polygon\(scene, \(\*col, int\(235 \* mark_a\)\), pts, 3\)/.test(pyText),
  'десктоп: в заставке больше нет эмблемы-щита');

// иконки Android рисуют тот же цветок, а не старый щит
const iconTool = readText('tools/make-android-icons.mjs');
check(iconTool.includes('BRAND.petals') && iconTool.includes('inFlower'),
  'иконки Android строятся по brand.petals');
check(!iconTool.includes('шестиугольный щит') && !iconTool.includes('const ringPts = hex(44)'),
  'иконки Android: щит удалён');

// в разметке логотип и заставка используют общий контур data-flower
const htmlText = readText('index.html');
// В 2.7.0 меню стало пиксельным: цветок остаётся на заставке, а в шапке меню
// его заменили пиксельные буквы с короной. Проверяем то, что должно остаться.
check((htmlText.match(/data-flower/g) || []).length >= 1, 'index.html: цветок на заставке');
check(htmlText.includes('pm-crown'), 'index.html: корона над логотипом меню');
check(!htmlText.includes('M32 4 58 17v30L32 60 6 47V17Z'), 'index.html: SVG-щит удалён');
// Пиксельный шрифт с кириллицей должен лежать в репозитории (офлайн/APK)
const fontsCss = readText('fonts.css');
check(fontsCss.includes('pixelify-sans-cyrillic-400-normal.woff2'), 'шрифты: пиксельный шрифт в репозитории');
check(fontsCss.includes('handjet-cyrillic-700-normal.woff2'), 'шрифты: пиксельный заголовочный шрифт');

console.log('');
if (failures) {
  console.error(`ПАРИТЕТ НАРУШЕН: ${failures} расхождени(й). Все платформы обязаны совпадать.`);
  process.exit(1);
}
console.log('паритет платформ в порядке: ПК, сайт, APK и single-file HTML получают одни данные');
