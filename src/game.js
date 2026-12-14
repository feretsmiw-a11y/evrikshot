// Core game: world state, player, bots, storm, loot, combat.

import {
  clamp, dist, dist2, angleTo, angleLerp, randRange, randInt, choice, chance,
  TAU, damp, lerp, formatTime,
} from './utils.js';
import { generateMap, rollLoot, rollChestLoot, MAP_W, MAP_H } from './mapgen.js';
import { makeWeapon, isBetter, rarityById, WEAPONS } from './weapons.js';
import { BuildGrid, BUILD_PIECES } from './build.js';
import { Bullets } from './bullets.js';
import { Particles } from './particles.js';
import { sfx } from './audio.js';
import { SKIN_PAIRS, DEFAULT_SKIN, skinPair } from './skins.js';
import {
  resolveCircleRect, circleHitsRect, rayRect, rayCircle, segmentHitsRect,
} from './physics.js';

// Раскраски берутся из shared/gamedata.json (блок skins) — те же цвета,
// что в лобби и на настольной версии.
const SKINS = SKIN_PAIRS.length ? SKIN_PAIRS : [['#ff6b6b', '#ffd93d']];

const SKIN_NAMES = [
  'Тень', 'Вихрь', 'Кобра', 'Пиксель', 'Молот', 'Комета', 'Шершень', 'Тайфун',
  'Феникс', 'Ворон', 'Титан', 'Зефир', 'Гроза', 'Спектр', 'Рысь', 'Клинок',
  'Дым', 'Лавина', 'Искра', 'Кит', 'Ниндзя', 'Барс', 'Шторм', 'Патриот',
  'Голубь', 'Койот', 'Метеор', 'Легион', 'Сакура', 'Дизель',
];

const STORM_PHASES = [
  { wait: 24, shrink: 20, radius: 1180, dmg: 1 },
  { wait: 16, shrink: 18, radius: 820, dmg: 2 },
  { wait: 14, shrink: 16, radius: 560, dmg: 4 },
  { wait: 13, shrink: 14, radius: 370, dmg: 6 },
  { wait: 11, shrink: 12, radius: 230, dmg: 8 },
  { wait: 10, shrink: 10, radius: 140, dmg: 11 },
  { wait: 9, shrink: 9, radius: 70, dmg: 15 },
  { wait: 8, shrink: 8, radius: 18, dmg: 20 },
];

const TOTAL_PLAYERS = 30;
const MAT_START = 120;
const BUILD_COOLDOWN = 0.075;

export class Game {
  constructor(audio) {
    this.audio = audio;
    this.state = 'menu';
    this.time = 0;
    this.events = [];
    this.rngSeed = Date.now() >>> 0;
    // Режим и сложность задаются настройками и переживают reset().
    this.settings = null;
    this.mode = 'classic';
    this.difficulty = 'normal';
    this.modePreset = null;
    this.difficultyPreset = null;
    this.mapPreset = null;      // карта и сезон из настроек (зелёный / снег / метель)
    this.season = 'summer';
    this.aimAssist = true;
    this.invertSticks = false;
    this.screenShake = true;
    this.skinId = DEFAULT_SKIN;   // раскраска игрока из лобби (settings.skin)
    this.reset();
  }

  reset() {
    this.state = 'menu';
    this.time = 0;
    this.map = generateMap((this.rngSeed = (Math.random() * 1e9) >>> 0), this.mapPreset || undefined);
    this.season = this.map.season || 'summer';
    this.builds = new BuildGrid(MAP_W, MAP_H);
    this.bullets = new Bullets();
    this.particles = new Particles(900);
    this.loot = [];
    this.feed = [];
    this.chests = this.map.chests.map((c) => {
      const r = 18;
      return { ...c, rect: { x: c.x - r, y: c.y - r, w: r * 2, h: r * 2 } };
    });
    this.props = this.map.props.map((p) => {
      const maxHp = p.kind === 'rock' ? 150 : p.kind === 'tree' ? 90 : 70;
      return { ...p, hp: maxHp, maxHp };
    });
    this.buildingWalls = [];
    for (const b of this.map.buildings) this._makeBuildingWalls(b);

    this.camera = { x: MAP_W / 2, y: MAP_H / 2, shake: 0, zoom: 1 };
    this.storm = null;
    this.players = [];
    this.player = null;
    this.aliveCount = 0;
    this.kills = 0;
    this.result = null;
    this.lastStormTick = 0;
    this.hitFlash = 0;
    this.hitMarker = 0;
    this.buildGhost = null;
    this.pendingShot = null;
    this.touchAimAngle = null;
    this.touchFire = false;
    this.spectateTimer = null;
    this.scale = 1;
    this.viewW = (typeof window !== 'undefined' && window.innerWidth) || 1280;
    this.viewH = (typeof window !== 'undefined' && window.innerHeight) || 720;
    this.spectateTarget = null;

    this._spawnLoot();
    this._spawnPlayers();
    this._initStorm();
  }

  // ---------------------------------------------------------------- setup
  _spawnLoot() {
    for (const spot of this.map.lootSpots) {
      if (!chance(0.86)) continue;
      const l = rollLoot();
      this.loot.push(this._makeGroundItem(spot.x, spot.y, l));
    }
  }

  _makeGroundItem(x, y, data) {
    if (data.type === 'weapon') {
      const w = makeWeapon(data.id, data.rarity);
      return { x, y, type: 'weapon', weapon: w, id: 'loot', bob: Math.random() * TAU };
    }
    return {
      x, y, type: 'item', itemId: data.id, name: data.name,
      color: data.color, amount: data.id === 'shield' ? 25 : 50, bob: Math.random() * TAU,
    };
  }

  _makeBuildingWalls(b) {
    const t = 14;
    const gap = 54;
    const sides = { top: [], bottom: [], left: [], right: [] };
    for (const d of b.doors) {
      const seg = d.side === 'top' || d.side === 'bottom'
        ? { start: b.x + b.w * d.pos, axis: 'x' }
        : { start: b.y + b.h * d.pos, axis: 'y' };
      sides[d.side].push(seg);
    }
    const addSide = (side, x1, y1, x2, y2, horizontal, doors) => {
      if (!b.hasWalls) return;
      let t0 = 0;
      let t1 = horizontal ? b.w : b.h;
      // Build spans between door gaps
      const gaps = doors
        .map((d) => {
          const center = horizontal ? d.start - b.x : d.start - b.y;
          return [center - gap / 2, center + gap / 2];
        })
        .sort((p, q) => p[0] - q[0]);
      const spans = [];
      let cursor = 0;
      for (const [ga, gb] of gaps) {
        if (ga > cursor) spans.push([cursor, Math.min(ga, t1)]);
        cursor = Math.max(cursor, gb);
      }
      if (cursor < t1) spans.push([cursor, t1]);
      for (const [a, c] of spans) {
        if (c - a < 6) continue;
        if (horizontal) {
          this.buildingWalls.push({
            x: x1 + a, y: y1, w: c - a, h: t, kind: 'wall', building: b,
          });
        } else {
          this.buildingWalls.push({
            x: x1, y: y1 + a, w: t, h: c - a, kind: 'wall', building: b,
          });
        }
      }
    };
    addSide('top', b.x, b.y, b.x + b.w, b.y, true, sides.top);
    addSide('bottom', b.x, b.y + b.h - t, b.x + b.w, b.y + b.h - t, true, sides.bottom);
    addSide('left', b.x, b.y, b.x, b.y + b.h, false, sides.left);
    addSide('right', b.x + b.w - t, b.y, b.x + b.w, b.y + b.h, false, sides.right);
  }

  _spawnPlayers() {
    const zones = this.map.zones;
    const spawn = (x, y, i, isBot) => {
      // игрок носит выбранную в лобби раскраску, боты — остальные по кругу
      const skin = isBot ? SKINS[i % SKINS.length] : skinPair(this.skinId);
      return {
        id: i,
        isBot,
        name: isBot ? SKIN_NAMES[i % SKIN_NAMES.length] : 'Ты',
        x, y, r: 17,
        vx: 0, vy: 0,
        angle: randRange(0, TAU),
        hp: 100, maxHp: 100,
        shield: 50, maxShield: 100,
        alive: true,
        mats: MAT_START,
        skin, skinDark: skin[0],
        weapon: null,
        weapons: [null, null],
        slot: 0,
        dashCd: 0,
        dashT: 0,
        dashAng: 0,
        buildMode: false,
        buildPiece: 'wall',
        rampRot: 0,
        fireCd: 0,
        reloadT: 0,
        reloading: false,
        swingT: 0,
        swingCd: 0,
        picking: 'weapon',
        kills: 0,
        damageDealt: 0,
        hurtT: 0,
        stepPhase: Math.random() * TAU,
        moving: false,
        sprinting: false,
        bobT: Math.random() * TAU,
        jumpZ: 0,
        airT: 0,
        buildCd: 0,
        shieldCd: 0,
        // AI
        ai: isBot ? {
          mode: 'roam',
          target: { x, y },
          timer: randRange(1, 4),
          enemy: null,
          seenT: 0,
          strafeDir: chance(0.5) ? 1 : -1,
          strafeT: randRange(0.6, 2),
          accuracy: randRange(0.55, 0.95),
          aggression: randRange(0.35, 1),
          reactT: randRange(0.45, 1.1),
          aimError: 0,
          buildMats: 100,
          healT: 0,
          wanderBias: { x: 0, y: 0 },
        } : null,
      };
    };

    const diff = this.difficultyPreset;
    const mode = this.modePreset;

    this.player = spawn(MAP_W / 2, MAP_H / 2, 0, false);
    this.player.name = 'Ты';
    this.player.weapon = makeWeapon('pistol', 'common');
    if (diff) {
      this.player.mats = Math.round((diff.startMats ?? MAT_START) * (mode?.mats || 1));
      this.player.shield = diff.startShield ?? 50;
    }
    if (mode?.mats) this.player.mats = Math.round(MAT_START * mode.mats);
    this.players = [this.player];
    // Player spawns at a random zone.
    const pz = choice(zones);
    this.player.x = pz.x + randRange(-40, 40);
    this.player.y = pz.y + randRange(-40, 40);
    this.camera.x = this.player.x;
    this.camera.y = this.player.y;

    const total = mode?.players || TOTAL_PLAYERS;
    for (let i = 1; i < total; i++) {
      const z = choice(zones);
      const scattered = chance(0.45);
      const spreadR = scattered ? z.r * 2.6 : z.r * 1.15;
      const x = clamp(z.x + randRange(-spreadR, spreadR), 120, MAP_W - 120);
      const y = clamp(z.y + randRange(-spreadR, spreadR), 120, MAP_H - 120);
      const b = spawn(x, y, i, true);
      b.weapon = makeWeapon(choice(['pistol', 'smg', 'rifle', 'shotgun', 'rifle']), choice(['common', 'uncommon', 'rare']));
      b.ai.target = { x: z.x + randRange(-z.r, z.r), y: z.y + randRange(-z.r, z.r) };
      b.ai.mode = 'roam';
      b.ai.meds = randInt(0, 2);
      // Сложность тянет меткость и агрессию к одному значению, не убирая разброс
      // между ботами: на «лёгкой» все мажут, на «сложной» все злые.
      if (diff) {
        const k = diff.botSkill ?? 0.68;
        b.ai.accuracy = clamp(lerp(b.ai.accuracy, k + randRange(-0.12, 0.12), 0.85), 0.2, 0.98);
        b.ai.aggression = clamp(lerp(b.ai.aggression, k + randRange(-0.2, 0.2), 0.8), 0.25, 1);
      }
      if (mode && mode.bots < 1) {
        b.ai.aggression *= mode.bots;
        b.ai.accuracy *= 0.85 + 0.15 * mode.bots;
      }
      this.players.push(b);
    }
    this.aliveCount = this.players.length;
    this._resolveSpawnOverlap();
  }

  _resolveSpawnOverlap() {
    // Nudge players apart so nobody starts inside another one.
    for (let i = 0; i < this.players.length; i++) {
      for (let j = i + 1; j < this.players.length; j++) {
        const a = this.players[i], b = this.players[j];
        const d = dist(a.x, a.y, b.x, b.y);
        if (d < 44 && d > 0.001) {
          const push = (44 - d) / 2;
          const nx = (b.x - a.x) / d, ny = (b.y - a.y) / d;
          a.x -= nx * push; a.y -= ny * push;
          b.x += nx * push; b.y += ny * push;
        }
      }
    }
  }

  _initStorm() {
    this.storm = {
      x: MAP_W / 2, y: MAP_H / 2,
      r: 2250,
      tx: MAP_W / 2, ty: MAP_H / 2, tr: 2250,
      sx: MAP_W / 2, sy: MAP_H / 2, sr: 2250,
      phase: 0,
      state: 'wait',
      timer: STORM_PHASES[0].wait,
      duration: STORM_PHASES[0].wait,
      dmg: 0,
      shrinkT: 0,
      shrinkDur: 1,
    };
  }

  /** Применяет настройки режима/сложности (объект gameConfig из settings.js). */
  applyConfig(cfg) {
    if (!cfg) return;
    if (cfg.mode) this.mode = cfg.mode;
    if (cfg.difficulty) this.difficulty = cfg.difficulty;
    this.mapPreset = cfg.mapPreset || null;
    if (cfg.map) this.mapId = cfg.map;
    this.modePreset = cfg.modePreset || null;
    this.difficultyPreset = cfg.difficultyPreset || null;
    if (cfg.aimAssist != null) this.aimAssist = !!cfg.aimAssist;
    if (cfg.invertSticks != null) this.invertSticks = !!cfg.invertSticks;
    if (cfg.screenShake != null) this.screenShake = !!cfg.screenShake;
    if (cfg.skin) this.skinId = cfg.skin;
  }

  begin() {
    this.reset();
    this.state = 'playing';
    this.audio?.init();
    this.time = 0;
    this._pushFeed(`Битва начинается. Осталось ${this.aliveCount} игроков`, '#ffd166');
  }

  // ---------------------------------------------------------------- attack
  _pushFeed(text, color = '#fff') {
    this.feed.unshift({ text, color, t: this.time });
    if (this.feed.length > 5) this.feed.length = 5;
  }

  _announce(text, color = '#fff', sub = '') {
    this.events.push({ type: 'announce', text, color, sub });
  }

  // ---------------------------------------------------------------- update
  update(dt) {
    if (this.state !== 'playing') {
      this.particles.update(dt);
      return;
    }
    this.time += dt;
    this.builds.now = this.time;
    this.hitFlash = Math.max(0, this.hitFlash - dt * 3);
    this.hitMarker = Math.max(0, this.hitMarker - dt);
    this.camera.shake = Math.max(0, this.camera.shake - dt * 26);

    for (const p of this.players) if (p.alertT > 0) p.alertT = Math.max(0, p.alertT - dt);
    this._updateStorm(dt);
    this._updatePlayer(dt);
    this._updateBots(dt);
    this.bullets.update(dt, this, this.particles);
    this.particles.update(dt);
    this._updateLoot(dt);
    this._updateCamera(dt);
    this._checkEnd(dt);
  }

  _updateStorm(dt) {
    const s = this.storm;
    const modeScale = this.modePreset?.stormScale ?? 1;
    // Тренировка: шторм не начинается вовсе, круг стоит на месте.
    if (modeScale === 0) {
      s.timer = s.duration;
      return;
    }
    // Блиц: таймеры короче в 1/scale раз, урон выше вместе со сложностью.
    const speed = modeScale > 0 ? 1 / modeScale : 1;
    dt *= speed;
    const cfg = STORM_PHASES[Math.min(s.phase, STORM_PHASES.length - 1)];
    s.timer -= dt;
    if (s.state === 'wait' && s.timer <= 0) {
      // choose new circle inside the current one
      s.tr = cfg.radius;
      const maxOff = Math.max(0, s.r - s.tr) * 0.62;
      const a = randRange(0, TAU);
      const d = Math.random() * maxOff;
      s.tx = clamp(s.x + Math.cos(a) * d, s.tr + 40, MAP_W - s.tr - 40);
      s.ty = clamp(s.y + Math.sin(a) * d, s.tr + 40, MAP_H - s.tr - 40);
      s.sx = s.x; s.sy = s.y; s.sr = s.r;
      s.state = 'shrink';
      s.shrinkDur = cfg.shrink;
      s.shrinkT = 0;
      s.dmg = cfg.dmg;
      this._announce('Шторм сжимается', '#a78bfa', `Урон ${s.dmg} в секунду`);
      this.audio?.storm();
    } else if (s.state === 'shrink') {
      s.shrinkT += dt;
      const k = clamp(s.shrinkT / s.shrinkDur, 0, 1);
      const e = k * k * (3 - 2 * k);
      s.x = lerp(s.sx, s.tx, e);
      s.y = lerp(s.sy, s.ty, e);
      s.r = lerp(s.sr, s.tr, e);
      s.timer = Math.max(0, s.shrinkDur - s.shrinkT);
      if (k >= 1) {
        s.phase = Math.min(s.phase + 1, STORM_PHASES.length - 1);
        s.state = 'wait';
        const next = STORM_PHASES[Math.min(s.phase, STORM_PHASES.length - 1)];
        s.timer = next.wait;
        s.duration = next.wait;
      }
    } else {
      s.timer = Math.max(0, s.timer);
    }
    if (s.state === 'wait') s.duration = Math.max(0.001, cfg.wait);

    // storm damage
    if (s.dmg <= 0 && s.state === 'shrink') s.dmg = cfg.dmg;
    this.lastStormTick += dt;
    if (this.lastStormTick >= 0.5) {
      this.lastStormTick = 0;
      for (const p of this.players) {
        if (!p.alive) continue;
        const outside = dist(p.x, p.y, s.x, s.y) > s.r;
        p.inStorm = outside;
        if (outside && s.dmg > 0) {
          const dmg = s.dmg * 0.5 * (this.difficultyPreset?.storm ?? 1);
          this._applyDamage(p, dmg, null, 'storm');
        }
      }
    }
    for (const p of this.players) {
      if (p.alive) p.inStorm = dist(p.x, p.y, s.x, s.y) > s.r;
    }
  }

  _updateCamera(dt) {
    const p = this.player;
    const target = p.alive ? p : this.spectateTarget || p;
    const aimX = target.x + Math.cos(target.angle) * 55;
    const aimY = target.y + Math.sin(target.angle) * 55;
    this.camera.x = damp(this.camera.x, aimX, 8, dt);
    this.camera.y = damp(this.camera.y, aimY, 8, dt);
  }

  // ---------------------------------------------------------------- player
  _updatePlayer(dt) {
    const p = this.player;
    if (!p.alive) return;
    const input = this.input;
    if (!input) return;
    const m = input.mouse;

    let dx = 0, dy = 0;
    if (input.down('KeyA') || input.down('ArrowLeft')) dx -= 1;
    if (input.down('KeyD') || input.down('ArrowRight')) dx += 1;
    if (input.down('KeyW') || input.down('ArrowUp')) dy -= 1;
    if (input.down('KeyS') || input.down('ArrowDown')) dy += 1;
    const len = Math.hypot(dx, dy);
    if (len > 0) { dx /= len; dy /= len; }

    p.sprinting = input.down('ShiftLeft') || input.down('ShiftRight');
    const speed = (p.sprinting ? 320 : 235) * (p.buildMode ? 0.92 : 1);
    const accel = p.sprinting ? 16 : 12;
    // рывок (пробел/Shift+направление): короткий импульс с перезарядкой 1.6 с
    p.dashCd = Math.max(0, (p.dashCd || 0) - dt);
    if (p.dashT > 0) {
      p.dashT -= dt;
      p.vx = damp(p.vx, Math.cos(p.dashAng) * 900, 14, dt);
      p.vy = damp(p.vy, Math.sin(p.dashAng) * 900, 14, dt);
    } else {
      p.vx = damp(p.vx, dx * speed, accel, dt);
      p.vy = damp(p.vy, dy * speed, accel, dt);
    }
    p.moving = len > 0;
    p.angle = angleLerp(p.angle, this._aimAngle(p), 22 * dt);

    this._moveEntity(p, dt);

    // step dust
    if (p.moving && Math.random() < dt * 12) {
      this.particles.spawn(p.x, p.y + 12, {
        vx: -p.vx * 0.05 + randRange(-10, 10), vy: -p.vy * 0.05 + randRange(-10, 10),
        life: 0.4, size: randRange(2, 4), color: 'rgba(220,200,160,0.5)', drag: 4, shape: 'circle',
      });
    }

    // weapon handling
    if (p.reloading) {
      p.reloadT -= dt;
      if (p.reloadT <= 0) {
        p.reloading = false;
        p.weapon.ammo = p.weapon.magSize;
        sfx.reload();
      }
    }
    p.fireCd -= dt;
    p.buildCd -= dt;
    p.swingCd -= dt;

    // build mode toggle
    if (input.hit('KeyB')) {
      p.buildMode = !p.buildMode;
      this._announce(p.buildMode ? 'Режим строительства' : 'Оружие в руках', p.buildMode ? '#ffb347' : '#9ad0ff', p.buildMode ? 'ЛКМ — поставить, ПКМ — сломать' : '');
    }
    if (input.hit('Digit1')) { p.buildMode = false; p.picking = 'pickaxe'; }
    if (input.hit('Digit2')) { p.buildMode = false; p.picking = 'weapon'; p.slot = 0; this._equip(p, 0); }
    if (input.hit('Digit3')) { p.buildMode = false; p.picking = 'weapon'; p.slot = 1; this._equip(p, 1); }
    if (input.hit('KeyQ') && p.buildMode) p.buildPiece = 'wall';
    if (input.hit('KeyE') && p.buildMode) p.buildPiece = 'floor';
    if (input.hit('KeyC') && p.buildMode) p.buildPiece = 'ramp';
    if (input.hit('KeyR') && !p.buildMode) this._startReload(p);
    if (input.hit('Space')) this._dash(p);

    // pickup / chest
    if (input.hit('KeyF')) this._tryPickup(p);

    // build ghost
    this.buildGhost = null;
    if (p.buildMode) {
      const w = this.screenToWorld(m.x, m.y);
      const c = this.builds.cellOf(w.x, w.y);
      const def = BUILD_PIECES[p.buildPiece];
      const ok = this.builds.canPlace(c.cx, c.cy, p.buildPiece) && p.mats >= def.cost;
      this.buildGhost = {
        cx: c.cx, cy: c.cy, piece: p.buildPiece,
        ok, rect: this.builds.rectOf(c.cx, c.cy), rot: p.rampRot,
      };
      if (input.mouse.down && p.buildCd <= 0 && ok) {
        this._placeBuild(p, c.cx, c.cy, p.buildPiece);
      }
      if (p.buildPiece === 'ramp' && input.mouse.right && p.swingCd <= 0) {
        p.rampRot = (p.rampRot + 1) % 4;
        p.swingCd = 0.2;
      }
    }

    // attacks
    if (!p.buildMode) {
      if (p.picking === 'weapon') {
        const trigger = this.touchFire || (p.weapon && p.weapon.auto ? m.down : input.mousePressed);
        if (trigger && p.fireCd <= 0 && !p.reloading) this._playerShoot(p);
        if (m.down && p.weapon && p.weapon.ammo <= 0 && !p.reloading) this._startReload(p);
        if (input.mousePressed && p.weapon && p.weapon.ammo <= 0 && !p.reloading) this._startReload(p);
      } else {
        if ((m.down || this.touchFire) && p.swingCd <= 0) this._swingPickaxe(p, m);
      }
    }
    // destroy build with right click in any mode
    if (m.right && p.swingCd <= 0 && !(p.buildMode && p.buildPiece === 'ramp')) {
      this._swingPickaxe(p, m, true);
    }

    // storm / heal particles
    if (p.inStorm && Math.random() < dt * 20) {
      this.particles.spawn(p.x + randRange(-16, 16), p.y + randRange(-16, 16), {
        vx: randRange(-20, 20), vy: randRange(-40, -10), life: 0.5, size: 3, color: '#b388ff', glow: true, shape: 'circle',
      });
    }
  }

  _aimAngle(p) {
    if (p.isBot) return p.angle;
    if (this.touchAimAngle != null) return this.touchAimAngle;
    const w = this.screenToWorld(this.input.mouse.x, this.input.mouse.y);
    return angleTo(p.x, p.y, w.x, w.y);
  }

  screenToWorld(sx, sy) {
    const scale = this.scale || 1;
    return {
      x: (sx - (this.viewW || 0) / 2) / scale + this.camera.x,
      y: (sy - (this.viewH || 0) / 2) / scale + this.camera.y,
    };
  }
  worldToScreen(wx, wy) {
    const scale = this.scale || 1;
    return {
      x: (wx - this.camera.x) * scale + (this.viewW || 0) / 2,
      y: (wy - this.camera.y) * scale + (this.viewH || 0) / 2,
    };
  }
  _halfW() { return (this.viewW || 0) / (2 * (this.scale || 1)); }
  _halfH() { return (this.viewH || 0) / (2 * (this.scale || 1)); }

  _dash(p) {
    if (p.dashCd > 0 || p.buildMode) return false;
    const ang = p.moving ? angleTo(0, 0, p.vx, p.vy) : p.angle;
    p.dashCd = 1.6;
    p.dashT = 0.16;
    p.dashAng = ang;
    sfx.dash();
    this.particles.burst(p.x, p.y, 8, { color: '#9ad0ff', life: 0.35, size: 3, glow: true, speed: 90 });
    return true;
  }

  // Переключение оружейного слота: пустой слот запоминаем, оружие не теряем.
  _equip(p, slot) {
    if (slot !== 0 && slot !== 1) return;
    p.weapons = p.weapons || [p.weapon, null];
    p.weapons[p.slot] = p.weapon;
    const next = p.weapons[slot] || null;
    if (next) {
      p.weapon = next;
      p.reloading = false;
      p.slot = slot;
    } else {
      p.weapons[slot] = p.weapon;   // пусто — остаёмся с текущим
    }
  }

  _startReload(p) {
    if (!p.weapon || p.reloading || p.weapon.ammo === p.weapon.magSize) return;
    p.reloading = true;
    p.reloadT = p.weapon.reloadTime;
    sfx.reload();
  }

  _playerShoot(p) {
    const w = p.weapon;
    if (!w) return;
    if (w.ammo <= 0) { this._startReload(p); return; }
    w.ammo--;
    p.fireCd = w.fireDelay;
    const muzzle = this._muzzlePos(p, w);
    const spread = w.spread * (p.sprinting ? 1.45 : 1);
    for (let i = 0; i < w.pellets; i++) {
      const a = p.angle + randRange(-spread, spread) * (w.pellets > 1 ? 1.6 : 1);
      this.bullets.add({
        x: muzzle.x, y: muzzle.y, angle: a, speed: w.speed, damage: w.damage,
        ownerId: p.id, team: p.id, color: w.color, range: w.range,
        falloff: w.falloff, big: w.id === 'sniper',
      });
    }
    this._muzzleFx(muzzle.x, muzzle.y, p.angle, w);
    p.alertT = 0.9;
    for (const other of this.players) {
      if (!other.alive || other === p || !other.isBot) continue;
      if (dist2(p.x, p.y, other.x, other.y) < 520 * 520) other.alertT = Math.max(other.alertT || 0, 0.9);
    }
    p.vx -= Math.cos(p.angle) * w.kick * 26;
    p.vy -= Math.sin(p.angle) * w.kick * 26;
    this.camera.shake = Math.min(14, this.camera.shake + w.shake);
    sfx.shoot(w.id);
    this.particles.burst(muzzle.x, muzzle.y, 2, {
      angle: p.angle, spread: 0.35, speed: randRange(80, 160),
      color: '#fff3b0', life: 0.12, size: 2, glow: true, shape: 'circle',
    });
  }

  _muzzlePos(p, w) {
    const sx = (w.stats?.sx ?? 26) + (w.stats?.len ?? 24) * 0.55;
    return {
      x: p.x + Math.cos(p.angle) * sx - Math.sin(p.angle) * 2,
      y: p.y + Math.sin(p.angle) * sx + Math.cos(p.angle) * 2,
    };
  }

  _muzzleFx(x, y, angle, w) {
    // Вспышка у ствола: большое пятно + кольцо. У дробовика кольцо шире и
    // живёт дольше — по нему сразу видно, что стреляли в упор.
    const big = w.id === 'shotgun' || w.id === 'lmg';
    this.particles.spawn(x, y, {
      vx: Math.cos(angle) * 40, vy: Math.sin(angle) * 40, life: 0.07,
      size: big ? 14 : 8, color: '#ffe066', glow: true, drag: 10, shape: 'circle',
    });
    this.particles.wave(x, y, {
      color: '#ffe066', r0: 3, r1: big ? 30 : 16, life: big ? 0.26 : 0.18, width: big ? 2.6 : 1.6,
    });
  }

  _swingPickaxe(p, mouse, destroyBuild = false) {
    p.swingCd = destroyBuild ? 0.28 : 0.42;
    p.swingT = 1;
    sfx.swing();
    const reach = 86;
    const angle = this._aimAngle(p);
    const hx = p.x + Math.cos(angle) * 34;
    const hy = p.y + Math.sin(angle) * 34;
    this.particles.burst(hx, hy, 3, {
      angle, spread: 0.7, speed: randRange(60, 140), color: '#ffe9b0', life: 0.2, size: 2, shape: 'line',
    });

    // Build pieces first
    let best = null;
    let bestD = Infinity;
    for (const piece of this.builds.list) {
      if (piece.dead) continue;
      const r = this.builds.rectOf(piece.cx, piece.cy);
      const cx = r.x + r.w / 2, cy = r.y + r.h / 2;
      const d = dist(p.x, p.y, cx, cy);
      if (d < reach && d < bestD) { best = { piece, rect: r }; bestD = d; }
    }
    if (best) {
      const isRamp = best.piece.layer === 'ramp';
      const dmg = isRamp ? 44 : 50;
      const broken = this.builds.damage(best.piece, dmg);
      this.particles.burst(best.rect.x + best.rect.w / 2, best.rect.y + best.rect.h / 2, 6, {
        color: best.piece.color, life: 0.4, size: 3, grav: 200, speed: 120,
      });
      if (broken) {
        sfx.breakBuild();
        this.particles.burst(best.rect.x + best.rect.w / 2, best.rect.y + best.rect.h / 2, 14, {
          color: best.piece.color, life: 0.6, size: 4, grav: 260, speed: 180,
        });
      } else {
        sfx.build();
      }
      return;
    }

    // Players in melee range
    let victim = null, vd = Infinity;
    for (const other of this.players) {
      if (other === p || !other.alive) continue;
      const d = dist(p.x, p.y, other.x, other.y);
      if (d < reach + 10 && d < vd) { vd = d; victim = other; }
    }
    if (victim) {
      const dmg = 24;
      this._applyDamage(victim, dmg, p.id, 'melee', victim.x, victim.y);
      this.particles.burst(victim.x, victim.y, 8, {
        angle, spread: 0.9, speed: 140, color: '#ffd9a0', life: 0.3, size: 2.6, shape: 'line',
      });
      this.camera.shake = Math.min(10, this.camera.shake + 3);
      return;
    }

    // Props (trees / rocks)
    let prop = null;
    for (const pr of this.props) {
      if (pr.hp <= 0) continue;
      if (dist(p.x, p.y, pr.x, pr.y) < pr.r + 46) { prop = pr; break; }
    }
    if (prop) {
      const dmg = 34;
      prop.hp -= dmg;
      sfx.harvest();
      const wood = randInt(12, 22);
      p.mats = Math.min(999, p.mats + wood);
      this.particles.text(p.x, p.y - 30, `+${wood}`, '#ffd166', 13);
      this.particles.burst(prop.x, prop.y, 7, {
        color: prop.kind === 'rock' ? '#aab2ba' : '#7ac47f', life: 0.45, size: 3, grav: 300, speed: 150,
      });
      if (prop.hp <= 0) {
        this.particles.burst(prop.x, prop.y, 16, {
          color: prop.kind === 'rock' ? '#939aa1' : '#4f9e63', life: 0.7, size: 4, grav: 320, speed: 220,
        });
      }
      return;
    }

    // Nothing in range
    if (!destroyBuild) {
      this.particles.spawn(hx, hy, { life: 0.15, size: 2, color: '#ddd', vx: 0, vy: 0, shape: 'circle' });
    }
  }

  _placeBuild(p, cx, cy, layer) {
    const def = BUILD_PIECES[layer];
    if (p.mats < def.cost) {
      this.particles.text(p.x, p.y - 40, 'Нужны материалы!', '#ff9b9b', 13);
      return;
    }
    const piece = this.builds.place(cx, cy, layer, { owner: p.id, color: p.isBot ? '#c98a4b' : '#e0a458' });
    if (!piece) return;
    p.mats -= def.cost;
    p.buildCd = BUILD_COOLDOWN;
    if (layer === 'ramp') piece.rot = p.rampRot;
    const r = this.builds.rectOf(cx, cy);
    this.particles.burst(r.x + r.w / 2, r.y + r.h / 2, 8, {
      color: '#ffd08a', life: 0.35, size: 3, speed: 130, grav: 120,
    });
    sfx.build();
  }

  _tryPickup(p) {
    // Chest?
    for (const c of this.chests) {
      if (c.opened) continue;
      if (dist(p.x, p.y, c.x, c.y) < 64) {
        c.opened = true;
        sfx.chest();
        const drops = rollChestLoot();
        drops.forEach((d, i) => {
          const a = (i / drops.length) * TAU;
          this.loot.push(this._makeGroundItem(
            c.x + Math.cos(a) * 34, c.y + Math.sin(a) * 34 + 10, d,
          ));
        });
        this.particles.burst(c.x, c.y, 18, { color: '#ffe066', life: 0.7, size: 3, glow: true, speed: 180, grav: -40 });
        this.particles.text(c.x, c.y - 40, 'Сундук открыт!', '#ffe066', 15);
        return;
      }
    }
    // Weapon/item
    const item = this._nearestLoot(p, 62);
    if (!item) {
      this.particles.text(p.x, p.y - 44, 'Нечего подобрать', '#cfd8e3', 12);
      return;
    }
    this._pickupLoot(p, item);
  }

  _nearestLoot(p, range) {
    let best = null, bd = range * range;
    for (const l of this.loot) {
      if (l.taken) continue;
      const d = dist2(p.x, p.y, l.x, l.y);
      if (d < bd) { bd = d; best = l; }
    }
    return best;
  }

  _pickupLoot(p, item) {
    if (item.type === 'weapon') {
      const w = item.weapon;
      const old = p.weapon;
      if (p.isBot && this._gearScore({ weapon: w }) <= this._gearScore(p)) {
        return false;
      }
      p.weapons = p.weapons || [p.weapon, null];
      p.weapons[p.slot] = p.weapon;
      // если в руках уже есть оружие, новое кладётся во второй слот (как на ПК)
      const target = (p.weapon && p.slot === 0 && !p.weapons[1]) ? 1 : p.slot;
      if (target !== p.slot) {
        p.weapons[target] = w;
        p.weapon = w;
        p.slot = target;
      } else {
        p.weapons[p.slot] = w;
        p.weapon = w;
      }
      p.reloading = false;
      p.fireCd = 0.2;
      item.taken = true;
      if (old && (!p.weapons[0] || !p.weapons[1] || p.weapons.includes(old))) {
        this.loot.push(this._makeGroundItem(p.x + randRange(-20, 20), p.y + randRange(-10, 24),
          { type: 'weapon', id: old.id, rarity: old.rarity }));
      }
      if (!p.isBot) {
        sfx.pickup();
        this.particles.text(p.x, p.y - 36, w.name, w.color, 13);
        this._announce(`Подобрано: ${w.name}`, w.color, w.rarityLabel);
      }
      return true;
    }
    // consumables
    if (item.itemId === 'shield') {
      if (p.shield >= p.maxShield) {
        if (!p.isBot) this.particles.text(p.x, p.y - 40, 'Щит уже полон', '#9ad0ff', 12);
        return false;
      }
      p.shield = Math.min(p.maxShield, p.shield + item.amount);
      item.taken = true;
      if (!p.isBot) {
        sfx.pickup();
        this.particles.text(p.x, p.y - 36, `+${item.amount} щит`, '#59a8ff', 14);
      }
      this.particles.burst(p.x, p.y, 10, { color: '#66b3ff', life: 0.5, size: 3, glow: true, speed: 100 });
      this.particles.wave(p.x, p.y, { color: '#66b3ff', r0: 8, r1: 44, life: 0.42, width: 2.2 });
      return true;
    }
    if (item.itemId === 'medkit') {
      if (p.hp >= p.maxHp) {
        if (!p.isBot) this.particles.text(p.x, p.y - 40, 'Здоровье полное', '#ff9b9b', 12);
        return false;
      }
      p.hp = Math.min(p.maxHp, p.hp + item.amount);
      if (p.isBot && p.ai) p.ai.meds = (p.ai.meds || 0) + 1;
      item.taken = true;
      if (!p.isBot) {
        sfx.pickup();
        this.particles.text(p.x, p.y - 36, `+${item.amount} HP`, '#5ee07a', 14);
      }
      this.particles.burst(p.x, p.y, 10, { color: '#6ee7a0', life: 0.5, size: 3, glow: true, speed: 100 });
      this.particles.wave(p.x, p.y, { color: '#6ee7a0', r0: 8, r1: 44, life: 0.42, width: 2.2 });
      return true;
    }
    return false;
  }

  _updateLoot(dt) {
    this.loot = this.loot.filter((l) => !l.taken);
    for (const l of this.loot) l.bob += dt * 2.2;
    // Bots pick up nearby loot now and then
    for (const b of this.players) {
      if (!b.isBot || !b.alive) continue;
      if (b.ai.lootCd > 0) { b.ai.lootCd -= dt; continue; }
      const l = this._nearestLoot(b, 46);
      if (!l) continue;
      if (this._pickupLoot(b, l)) b.ai.lootCd = 1.4;
      else b.ai.lootCd = 3;
    }
  }

  // ------------------------------------------------------------------ боты
  // «Мозг» бота: восприятие → решение → движение → огонь. Отличия от прежней
  // версии: оружие задаёт дистанцию боя, есть память о последней позиции врага,
  // лечение, отступление за укрытие, вскрытие сундуков и оценка лута по пользе.
  _updateBots(dt) {
    // раз в 0.35 с пересобираем «кто на какую цель идёт», чтобы боты не
    // сбегались в одну точку и не толкались там
    this._claimT = (this._claimT || 0) - dt;
    if (this._claimT <= 0) {
      this._claimT = 0.35;
      this._claimBotTargets();
    }
    for (const b of this.players) {
      if (!b.isBot || !b.alive) continue;
      const ai = b.ai;
      ai.thinkT = (ai.thinkT || 0) - dt;
      if (ai.thinkT <= 0) {
        // тяжёлые решения — 5 раз в секунду, а не каждый кадр
        ai.thinkT = 0.2 + (b.id % 4) * 0.01;
        this._botDecide(b, dt);
      }
      this._botAct(b, dt);
    }
  }

  _botIdealRange(w) {
    if (!w) return 220;
    return { shotgun: 120, smg: 175, sniper: 620, deagle: 300 }[w.id] || 330;
  }

  _botDps(w) {
    if (!w) return 0;
    const tier = { common: 0, uncommon: 1, rare: 2, epic: 3, legendary: 4 }[w.rarity] || 0;
    return (w.damage * (w.pellets || 1)) / Math.max(0.08, w.fireDelay) * (1 + tier * 0.18);
  }

  _botFindTarget(b) {
    const ai = b.ai;
    let best = null;
    let bestScore = Infinity;
    for (const other of this.players) {
      if (other === b || !other.alive) continue;
      const d = dist(b.x, b.y, other.x, other.y);
      if (d > 700) continue;
      // игрок, который только что стрелял, слышен даже за стеной
      const heard = other === this.player && (other.alertT || 0) > 0;
      const visible = this._canSee(b, other);
      if (!visible && !heard && other !== ai.enemy) continue;
      let score = d - (other === ai.enemy ? 140 : 0) - (heard ? 260 : 0);
      if (score < bestScore) { bestScore = score; best = other; }
    }
    return best;
  }

  _botCover(b, enemy, radius = 260) {
    let best = null;
    let bestD = Infinity;
    for (let i = 0; i < 16; i++) {
      const a = randRange(0, TAU);
      const d = randRange(60, radius);
      const x = clamp(b.x + Math.cos(a) * d, 140, MAP_W - 140);
      const y = clamp(b.y + Math.sin(a) * d, 140, MAP_H - 140);
      if (this._blocked(x, y, b.r + 6)) continue;
      if (this._canSeePoint(enemy, x, y)) continue;
      let dd = dist(b.x, b.y, x, y) + Math.abs(dist(x, y, enemy.x, enemy.y) - 320) * 0.4;
      if (dd < bestD) { bestD = dd; best = { x, y }; }
    }
    return best;
  }

  // Видит ли боец из позиции a точку (x, y)? Те же преграды, что в _canSee.
  _canSeePoint(a, x, y) {
    const len = dist(a.x, a.y, x, y);
    if (len < 1) return true;
    const nx = (x - a.x) / len;
    const ny = (y - a.y) / len;
    for (const w of this.buildingWalls) {
      if (segmentHitsRect(a.x, a.y, a.x + nx * len, a.y + ny * len, w)) return false;
    }
    const step = this.builds.cell;
    const steps = Math.ceil(len / step);
    for (let i = 1; i <= steps; i++) {
      const c = this.builds.cellOf(a.x + nx * step * i, a.y + ny * step * i);
      if (this.builds.get(c.cx, c.cy, 'wall')) return false;
    }
    return true;
  }

  _botEscapeSpot(b, radius = 700, awayFrom = null) {
    const s = this.storm;
    let best = null;
    let bestScore = -Infinity;
    for (let i = 0; i < 12; i++) {
      const a = randRange(0, TAU);
      const d = randRange(120, radius);
      const x = clamp(b.x + Math.cos(a) * d, 140, MAP_W - 140);
      const y = clamp(b.y + Math.sin(a) * d, 140, MAP_H - 140);
      if (dist(x, y, s.x, s.y) > s.r * 0.82) continue;
      if (this._blocked(x, y, b.r + 6)) continue;
      let score = 0;
      if (awayFrom) score += dist(x, y, awayFrom.x, awayFrom.y) / 100;
      for (const m of this.players) {
        if (m === b || !m.alive) continue;
        score += Math.max(0, 520 - dist(x, y, m.x, m.y)) / 40;
      }
      if (score > bestScore) { bestScore = score; best = { x, y }; }
    }
    return best || { x: s.x + randRange(-s.r * 0.3, s.r * 0.3), y: s.y + randRange(-s.r * 0.3, s.r * 0.3) };
  }

  _botWantsLoot(b) {
    const item = b.ai.lootTarget;
    return item && !item.taken ? item : null;
  }

  _botChooseLoot(b) {
    const needWeapon = this._botDps(b.weapon) < 150;
    let best = null;
    let bestScore = Infinity;
    for (const l of this.loot) {
      if (l.taken) continue;
      const d = dist(b.x, b.y, l.x, l.y);
      if (d > 900) continue;
      let value = 0;
      if (l.type === 'weapon' && needWeapon) {
        value = 380 + this._botDps(l.weapon) * 0.9;
      } else if (l.type === 'item') {
        if (l.itemId === 'medkit' && b.hp < 82) value = 320;
        else if (l.itemId === 'shield' && b.shield < 62) value = 300;
      } else if (l.type === 'ammo') {
        value = b.weapon && b.weapon.ammo <= 3 ? 340 : 120;
      }
      if (value <= 0) continue;
      // ящик, к которому уже бежит другой бот, дешевеет — стая не сбивается
      // в одну кучу; если свободных целей нет, всё равно возьмём (лучше
      // подойти к занятому, чем стоять на месте)
      if (l._claimedBy != null && l._claimedBy !== b.id) value *= 0.45;
      const score = d - value;
      if (score < bestScore) { bestScore = score; best = l; }
    }
    if (best) best._claimedBy = b.id;
    return best;
  }

  _botOpenChest(b) {
    const ai = b.ai;
    if ((ai.chestCd || 0) > 0) return false;
    for (const c of this.chests) {
      if (c.opened) continue;
      if (dist(b.x, b.y, c.x, c.y) > 70) continue;
      if (!this._canSeePoint(b, c.x, c.y)) continue;
      c.opened = true;
      sfx.chest();
      const drops = rollChestLoot();
      drops.forEach((d, i) => {
        const a = (i / drops.length) * TAU;
        this.loot.push(this._makeGroundItem(c.x + Math.cos(a) * 34, c.y + Math.sin(a) * 34 + 10, d));
      });
      this.particles.burst(c.x, c.y, 18, { color: '#ffe066', life: 0.7, size: 3, glow: true, speed: 180, grav: -40 });
      ai.chestCd = 3;
      return true;
    }
    return false;
  }

  _botDecide(b, dt) {
    const ai = b.ai;
    const s = this.storm;

    const enemy = this._botFindTarget(b);
    if (enemy) {
      if (ai.enemy !== enemy) ai.acquireT = Math.max(0.15, (1.2 - ai.accuracy * 0.7) * randRange(0.7, 1.25));
      ai.enemy = enemy;
      ai.seenT = 0;
      ai.lastSeen = { x: enemy.x, y: enemy.y };
      ai.lastSeenT = 0;
      // В бой идём, только если враг в пределах рабочей дистанции оружия или
      // он сам в нас стреляет. Иначе дальний «случайно увиденный» силуэт не
      // повод бросать лут: бот запоминает позицию и идёт собирать снаряжение.
      const dd = dist(b.x, b.y, enemy.x, enemy.y);
      const range = (b.weapon ? b.weapon.range : 480) * 1.15;
      const provoked = (enemy.alertT || 0) > 0 || (b.hurtT || 0) > 0.2;
      const armed = !!b.weapon && b.weapon.ammo > 0;
      // схватку выбираем по силам: с пустым магазином и половиной здоровья
      // бот сначала отходит и лечится, а не бросается в мясорубку
      const weak = b.hp < b.maxHp * 0.45 || (ai.meds || 0) > 0 && b.hp < b.maxHp * 0.7 || !armed;
      if (!weak && (dd < Math.min(range, 560) || provoked)) ai.mode = 'fight';
    } else {
      ai.seenT = (ai.seenT || 0) + 0.2;
      if (ai.mode === 'fight' && ai.seenT > 2.6) { ai.enemy = null; ai.mode = 'roam'; }
    }

    // память: идём проверять, где врага видели последний раз
    if (ai.lastSeen && ai.mode !== 'fight') {
      ai.lastSeenT = (ai.lastSeenT || 0) + 0.2;
      if (ai.lastSeenT < 7 && ai.mode !== 'storm') {
        ai.mode = 'hunt';
        ai.target = { x: ai.lastSeen.x, y: ai.lastSeen.y };
      } else if (ai.lastSeenT >= 7) {
        ai.lastSeen = null;
      }
    }

    // лечимся, если бой не в упор
    const pressed = ai.enemy && ai.enemy.alive && dist(b.x, b.y, ai.enemy.x, ai.enemy.y) < 260
      && this._canSeePoint(b, ai.enemy.x, ai.enemy.y);
    if ((b.hp < b.maxHp * 0.6 || (b.shield <= 0 && b.hp < b.maxHp * 0.85)) && (!pressed || b.hp < b.maxHp * 0.35)) {
      ai.wantHeal = true;
      if (ai.mode !== 'heal') {
        ai.mode = 'heal';
        ai.healTarget = ai.enemy ? (this._botCover(b, ai.enemy) || this._botEscapeSpot(b, 340, ai.enemy))
          : this._botEscapeSpot(b, 260);
      }
    }

    // лут — только когда не в бою вплотную
    if (!ai.enemy || dist(b.x, b.y, ai.enemy.x, ai.enemy.y) > 520) {
      if (!this._botWantsLoot(b)) ai.lootTarget = this._botChooseLoot(b);
    }

    const aliveFoes = this.players.filter((p) => p.alive && p !== b);
    if (aliveFoes.length <= 6 && ai.mode !== 'fight' && ai.mode !== 'storm') {
      const near = aliveFoes.reduce((acc, p) => (acc && dist2(b.x, b.y, acc.x, acc.y) < dist2(b.x, b.y, p.x, p.y) ? acc : p), null);
      if (near) { ai.mode = 'hunt'; ai.target = { x: near.x, y: near.y }; }
    }

    // шторм важнее всего
    const dToStorm = dist(b.x, b.y, s.x, s.y);
    if (dToStorm > s.r * 0.78) {
      ai.mode = 'storm';
      // Точка у шторма не должна оказаться внутри дома или в роще: бот
      // упирался в преграду, «веера» углов не хватало, и он стоял до конца
      // катки (в отчетах это выглядело как застревание на невидимом блоке).
      if (!ai.target || dist(b.x, b.y, ai.target.x, ai.target.y) < 60
        || this._blocked(ai.target.x, ai.target.y, b.r + 6)) {
        let spot = null;
        for (let i = 0; i < 14; i++) {
          const a = randRange(0, TAU);
          const rr = s.r * randRange(0.2, 0.5);
          const x = clamp(s.x + Math.cos(a) * rr, 140, MAP_W - 140);
          const y = clamp(s.y + Math.sin(a) * rr, 140, MAP_H - 140);
          if (!this._blocked(x, y, b.r + 6)) { spot = { x, y }; break; }
        }
        ai.target = spot || { x: s.x, y: s.y };
      }
    } else if (ai.mode === 'storm' && dToStorm < s.r * 0.55) {
      ai.mode = 'roam';
      ai.target = this._botRoamTarget(b);
    }

    if ((ai.mode === 'roam' || ai.mode === 'hunt')
      && (!ai.target || dist(b.x, b.y, ai.target.x, ai.target.y) < 70)) {
      ai.target = this._botRoamTarget(b);
    }
  }

  _botRoamTarget(b) {
    const s = this.storm;
    for (let i = 0; i < 12; i++) {
      const a = randRange(0, TAU);
      const d = randRange(180, 760);
      const x = clamp(b.x + Math.cos(a) * d, 140, MAP_W - 140);
      const y = clamp(b.y + Math.sin(a) * d, 140, MAP_H - 140);
      if (!this._blocked(x, y, b.r + 6) && dist(x, y, s.x, s.y) < s.r * 0.9) return { x, y };
    }
    return { x: s.x, y: s.y };
  }

  _botAct(b, dt) {
    const ai = b.ai;
    const s = this.storm;
    const w = b.weapon;
    let moveX = 0;
    let moveY = 0;
    let desiredSpeed = 200;

    if (ai.mode === 'fight' && ai.enemy && ai.enemy.alive) {
      const e = ai.enemy;
      const d = dist(b.x, b.y, e.x, e.y);
      const ang = angleTo(b.x, b.y, e.x, e.y);
      const ideal = this._botIdealRange(w);
      const toward = d > ideal + 40 ? 1 : d < ideal - 60 ? -1 : 0;
      const empty = !w || w.ammo <= 0;
      const hurt = b.hp < b.maxHp * 0.32 && b.shield <= 0;
      if ((empty || hurt) && !ai.retreatTo) ai.retreatTo = this._botCover(b, e);

      ai.strafeT -= dt;
      if (ai.strafeT <= 0) { ai.strafeT = randRange(0.55, 1.5); ai.strafeDir *= -1; }

      let moveAng;
      if (ai.retreatTo || empty) {
        const goal = ai.retreatTo || this._botEscapeSpot(b, 300, e);
        if (dist(b.x, b.y, goal.x, goal.y) < 46) {
          ai.retreatTo = null;
          const g2 = this._botEscapeSpot(b, 260, e);
          moveAng = this._steer(angleTo(b.x, b.y, g2.x, g2.y), b.x, b.y, 80, g2.x, g2.y, b);
        } else {
          moveAng = this._steer(angleTo(b.x, b.y, goal.x, goal.y), b.x, b.y, 80, goal.x, goal.y, b);
        }
        desiredSpeed = 300;
        if (empty) this._startReload(b);
      } else if (toward) {
        const strafe = 0.55 * ai.strafeDir * (0.6 + ai.aggression * 0.8);
        const dx = Math.cos(ang) * toward + Math.cos(ang + Math.PI / 2) * strafe;
        const dy = Math.sin(ang) * toward + Math.sin(ang + Math.PI / 2) * strafe;
        moveAng = this._steer(Math.atan2(dy, dx), b.x, b.y, 60, e.x, e.y, b);
        desiredSpeed = d > ideal + 200 ? 236 : 200;
      } else {
        // кружим вокруг цели, чуть сближаясь или отходя до комфортной дистанции
        const ox = Math.cos(ang + Math.PI / 2) * ai.strafeDir;
        const oy = Math.sin(ang + Math.PI / 2) * ai.strafeDir;
        const inward = d > ideal ? 0.35 : -0.35;
        moveAng = Math.atan2(oy + Math.sin(ang) * inward, ox + Math.cos(ang) * inward);
        if (!this._freeAhead(b.x, b.y, moveAng, 55)) {
          ai.strafeDir *= -1;
          moveAng = Math.atan2(-oy, -ox);
        }
        desiredSpeed = 205;
      }
      moveX = Math.cos(moveAng);
      moveY = Math.sin(moveAng);

      // прицел: предсказание + человеческий «завихрь»
      ai.aimError = damp(ai.aimError, randRange(-0.09, 0.09) * (1.4 - ai.accuracy), 5, dt);
      const aimAt = this._predictAim(b, e, w);
      const sway = (1 - ai.accuracy) * 0.42 * Math.sin(this.time * 2.1 + b.id * 1.7);
      b.angle = angleLerp(b.angle, aimAt + ai.aimError + sway, (3.4 + ai.accuracy * 6.5) * dt);

      const sees = d < (w ? w.range : 480) && this._canSee(b, e);
      ai.aimTime = sees ? (ai.aimTime || 0) + dt : 0;
      if (sees) { ai.lastSeen = { x: e.x, y: e.y }; ai.lastSeenT = 0; }
      ai.acquireT = Math.max(0, (ai.acquireT || 0) - dt);
      ai.blindT = (ai.blindT || 0) + (sees ? 0 : dt);
      if (!sees && ai.blindT > 1.0) {
        // враг спрятался — обходим укрытие, а не ждём на месте
        if (ai.blindT > 3.4) {
          ai.blindT = 0;
          ai.mode = 'hunt';
          ai.target = ai.lastSeen || { x: e.x, y: e.y };
        } else {
          const off = b.id % 2 ? 1.15 : -1.15;
          const px = e.x + Math.cos(ang + off) * 190;
          const py = e.y + Math.sin(ang + off) * 190;
          const ma = this._steer(angleTo(b.x, b.y, px, py), b.x, b.y, 80, px, py, b);
          moveX = Math.cos(ma);
          moveY = Math.sin(ma);
          desiredSpeed = 250;
        }
      }

      if (sees && ai.aimTime > ai.reactT && ai.acquireT <= 0) {
        b.fireCd -= dt;
        if (b.fireCd <= 0 && !b.reloading) {
          if (w && w.ammo > 0) this._botShoot(b, ai);
          else this._startReload(b);
        }
        // стенка — только когда совсем прижало
        ai.buildT = (ai.buildT || 0) - dt;
        if (b.hp < 55 && b.mats >= 10 && ai.buildT <= 0 && chance(dt * 2.2 * ai.aggression)) {
          const wx = b.x + Math.cos(ang) * 46;
          const wy = b.y + Math.sin(ang) * 46;
          const c = this.builds.cellOf(wx, wy);
          if (this.builds.canPlace(c.cx, c.cy, 'wall') && !this._blocked(wx, wy, 6)) {
            this._placeBuild(b, c.cx, c.cy, 'wall');
            ai.buildT = randRange(6, 11);
          }
        }
      }
      if (b.reloading) {
        b.reloadT -= dt;
        if (b.reloadT <= 0) {
          b.reloading = false;
          if (b.weapon) b.weapon.ammo = b.weapon.magSize;
        }
      }
    } else {
      // вне боя: лечение, лут, патруль
      let goal = null;
      if (ai.mode === 'heal') {
        // прямое использование аптечки/щита, как у игрока
        if (ai.useT === undefined) ai.useT = 0;
        if (ai.useT > 0) {
          ai.useT -= dt;
          if (ai.useT <= 0) {
            if ((ai.meds || 0) > 0) {
              ai.meds -= 1;
              if (b.hp < b.maxHp * 0.75) b.hp = Math.min(b.maxHp, b.hp + 65);
              else b.shield = Math.min(b.maxShield, b.shield + 50);
              this.particles.burst(b.x, b.y, 12, { color: '#6ee7a0', life: 0.6, size: 3, glow: true, speed: 110 });
            }
            ai.mode = 'roam';
            ai.healTarget = null;
          }
        } else if ((ai.meds || 0) > 0) {
          ai.useT = 1.5;
        } else {
          // лечиться нечем — идём искать аптечку, а не «регенерируем из воздуха»
          ai.mode = 'roam';
        }
        goal = ai.healTarget;
        if (!goal) { ai.mode = 'roam'; }
      } else if (ai.retreatTo) {
        // аварийный шаг после залипания. Раньше он учитывался только в бою:
        // в патруле и в шторме бот ставил его и... продолжал стоять.
        goal = ai.retreatTo;
        if (dist(b.x, b.y, goal.x, goal.y) < 40) ai.retreatTo = null;
      } else {
        const item = this._botWantsLoot(b);
        goal = item ? { x: item.x, y: item.y } : ai.target;
        if (item && dist(b.x, b.y, item.x, item.y) < 70) ai.lootTarget = null;
        this._botOpenChest(b);
        if (b.weapon && (b.weapon.ammo <= 0 || (b.weapon.ammo < b.weapon.magSize * 0.3 && b.ammo > 0))) {
          this._startReload(b);
        }
        if (b.reloading) {
          b.reloadT -= dt;
          if (b.reloadT <= 0) {
            b.reloading = false;
            if (b.weapon) b.weapon.ammo = b.weapon.magSize;
          }
        }
      }
      if (goal) {
        const rawAng = angleTo(b.x, b.y, goal.x, goal.y);
        const ang = this._steer(rawAng, b.x, b.y, 80, goal.x, goal.y, b);
        moveX = Math.cos(ang);
        moveY = Math.sin(ang);
        b.angle = angleLerp(b.angle, rawAng, 6 * dt);
      }
      desiredSpeed = ai.mode === 'storm' ? 306 : ai.mode === 'hunt' ? 288 : 196;
      if (ai.mode === 'heal') desiredSpeed = 290;
    }

    // расталкивание
    for (const other of this.players) {
      if (other === b || !other.alive) continue;
      const d = dist(b.x, b.y, other.x, other.y);
      if (d < 44 && d > 0.01) {
        moveX += ((b.x - other.x) / d) * 0.7;
        moveY += ((b.y - other.y) / d) * 0.7;
      }
    }
    const ml = Math.hypot(moveX, moveY);
    if (ml > 1) { moveX /= ml; moveY /= ml; }

    // последний фильтр «как человек»: в преграду не идём, ищем свободный угол
    if (Math.hypot(moveX, moveY) > 0.08) {
      const wish = Math.atan2(moveY, moveX);
      if (!this._freeAhead(b.x, b.y, wish, 40)) {
        const offsets = [0.35, -0.35, 0.7, -0.7, 1.05, -1.05, 1.4, -1.4, 1.8, -1.8, 2.3, -2.3];
        let found = null;
        // В узком проёме проба на 40 px не проходит ни под каким углом, и бот
        // замирал на месте (vx = vy = 0). Пробуем всё более короткий шаг:
        // лучше проехать 15 px, чем стоять.
        for (const len of [40, 26, 16]) {
          for (const o of offsets) {
            if (this._freeAhead(b.x, b.y, wish + o, len)) { found = wish + o; break; }
          }
          if (found !== null) break;
        }
        if (found === null) {
          // Все углы перекрыты: бот стоял на месте (это и есть «застрял на
          // невидимом блоке»). Выход — шаг к ближайшей свободной точке, а если
          // и её нет, идём «в лоб»: физика сама вытолкнет по касательной.
          const spot = this._nearestFree(b.x, b.y, b.r + 2, 3);
          const ang = spot && dist(b.x, b.y, spot.x, spot.y) > 4
            ? Math.atan2(spot.y - b.y, spot.x - b.x)
            : wish;
          moveX = Math.cos(ang);
          moveY = Math.sin(ang);
        } else { moveX = Math.cos(found); moveY = Math.sin(found); }
      }
    }
    const margin = 90;
    if (b.x < margin && moveX < 0) moveX = 0;
    else if (b.x > MAP_W - margin && moveX > 0) moveX = 0;
    if (b.y < margin && moveY < 0) moveY = 0;
    else if (b.y > MAP_H - margin && moveY > 0) moveY = 0;

    b.vx = damp(b.vx, moveX * desiredSpeed, 10, dt);
    b.vy = damp(b.vy, moveY * desiredSpeed, 10, dt);
    b.sprinting = desiredSpeed > 250;
    b.moving = Math.hypot(moveX, moveY) > 0.1;
    this._moveEntity(b, dt);
    // ------------------------------------------------ антизалипание
    // 0. Боец оказался внутри преграды (его втолкнули туда деревья, стена или
    //    чужая постройка). В роще физика толкает его из ствола в ствол, и он
    //    «застревает в невидимом блоке». Вытаскиваем сразу — но только если
    //    это длится 0.3 с, чтобы не дёргать бойца в обычном проёме.
    ai.inBlockT = this._blocked(b.x, b.y, b.r * 0.75) ? (ai.inBlockT || 0) + dt : 0;
    ai.pushT = Math.max(0, (ai.pushT || 0) - dt);
    if (ai.inBlockT > 0.3 && ai.pushT <= 0) {
      const spot = this._nearestFree(b.x, b.y, b.r + 3, 6);
      if (spot) {
        b.x = spot.x;
        b.y = spot.y;
        b.vx = b.vy = 0;
        ai.nav = null;
        ai.retreatTo = null;
        ai.pushT = 0.6;
      }
      ai.inBlockT = 0;
    }
    // 1. Ходит, но не сдвигается — разворот и новая цель.
    if (!ai.lastPos) ai.lastPos = { x: b.x, y: b.y };
    ai.stuckT = (ai.stuckT || 0) + dt;
    // 3. «Хожу по кругу»: за 4 секунды прошёл путь, но ушёл от точки старта
    //    меньше чем на 40 px — это не залипание, а топтание вокруг преграды.
    ai.circlePath = (ai.circlePath || 0) + Math.hypot(b.vx, b.vy) * dt;
    ai.circleT = (ai.circleT || 0) + dt;
    if (ai.circleT > 4) {
      // у двери «круги» — это нормальный вход: цель рядом, не сбрасываем её
      if (ai.circlePath > 240 && !this._closeToGoal(b, ai.target)
        && (!ai.circleFrom || dist(b.x, b.y, ai.circleFrom.x, ai.circleFrom.y) < 40)) {
        ai.nav = null;
        ai.target = this._botRoamTarget(b);
        ai.retreatTo = null;
        ai.lootTarget = null;
      }
      ai.circleT = 0;
      ai.circlePath = 0;
      ai.circleFrom = { x: b.x, y: b.y };
    }
    if (ai.stuckT > 1.2) {
      const moved = dist(b.x, b.y, ai.lastPos.x, ai.lastPos.y);
      // ml < 0.2 значит, что бот вообще не нашёл свободного направления:
      // его зажало на самой границе преграды («невидимый блок»). Раньше
      // выход требовал ml > 0.2 — и зажатый бот так и стоял до конца катки.
      if (moved < 12) {
        // Выход из геометрии: ищем ближайшую точку, где боец помещается
        // ЦЕЛИКОМ (по своему радиусу, а не по урезанному). Порог 0.75r
        // оставлял его на самой кромке, где свободного шага всё равно нет.
        if (ml < 0.2 || this._blocked(b.x, b.y, b.r * 0.75)) {
          const spot = this._nearestFree(b.x, b.y, b.r + 3, 3);
          if (spot) {
            b.x = spot.x;
            b.y = spot.y;
            b.vx = b.vy = 0;
            ai.nav = null;
          }
        }
        const escape = randRange(0, TAU);
        ai.retreatTo = { x: clamp(b.x + Math.cos(escape) * 180, 120, MAP_W - 120), y: clamp(b.y + Math.sin(escape) * 180, 120, MAP_H - 120) };
        ai.target = this._botRoamTarget(b);
        ai.timer = randRange(1, 3);
      }
      ai.lastPos = { x: b.x, y: b.y };
      ai.stuckT = 0;
    }
  }

  /**
   * Раздача целей: боты не должны бежать в одну и ту же точку.
   * Раньше каждый бот независимо выбирал ближайший лут — в итоге вся стая
   * шла к одному ящику, толкалась и стояла. Теперь «занятые» цели
   * помечаются: другой бот ищет что-то своё.
   */
  _claimBotTargets() {
    const claimed = new Set();
    const claimedPoints = [];
    for (const b of this.players) {
      if (!b.isBot || !b.alive) continue;
      const ai = b.ai;
      if (ai.lootTarget && !ai.lootTarget.taken) {
        if (claimed.has(ai.lootTarget)) ai.lootTarget = null;
        else claimed.add(ai.lootTarget);
      }
      if (ai.target && (ai.mode === 'roam' || ai.mode === 'hunt')) {
        for (const p of claimedPoints) {
          if (dist(p.x, p.y, ai.target.x, ai.target.y) < 130) {
            ai.target = null;    // точку уже занял другой — выберем новую
            break;
          }
        }
        if (ai.target) claimedPoints.push(ai.target);
      }
    }
  }

  /**
   * Сетка проходимости для A*: та же коллизия, что и в движении.
   * Кэш живёт до изменения построек/сундуков — тогда его сбрасывает
   * `this._navDirty` (см. placeBuild / ломание стен).
   */
  _navGrid() {
    if (this._navCache && this._navCacheVersion === this.builds.version) return this._navCache;
    // Шаг сетки — половина габарита бойца. Клетки 56 px было грубо: тонкая
    // стена (14 px) легко «проваливалась» между проверками, и A* вёл бота
    // сквозь кирпич, хотя войти в настоящий проём он не умел.
    const cell = 28;
    const r = 15;
    const R = r + 2;
    const margin = 90;
    const x0 = Math.floor(margin / cell) * cell;
    const y0 = Math.floor(margin / cell) * cell;
    const cols = Math.ceil((MAP_W - x0) / cell);
    const rows = Math.ceil((MAP_H - y0) / cell);
    const blocked = new Uint8Array(cols * rows);
    const cellOf = (x, y) => [
      clamp(Math.floor((x - x0) / cell), 0, cols - 1),
      clamp(Math.floor((y - y0) / cell), 0, rows - 1),
    ];
    // Заполняем только окрестности преград: карта большая, мешает мало что.
    // Прямоугольники: стены домов, сундуки, постройки игрока.
    const rects = [];
    for (const w of this.buildingWalls) rects.push({ x: w.x, y: w.y, w: w.w, h: w.h, pad: R });
    for (const c of this.chests) rects.push({ x: c.rect.x, y: c.rect.y, w: c.rect.w, h: c.rect.h, pad: R });
    for (const piece of this.builds.list) {
      if (piece.layer !== 'wall') continue;
      const q = this.builds.rectOf(piece.cx, piece.cy);
      rects.push({ x: q.x, y: q.y, w: q.w, h: q.h, pad: r });
    }
    for (const q of rects) {
      const [ax, ay] = cellOf(q.x - q.pad, q.y - q.pad);
      const [bx, by] = cellOf(q.x + q.w + q.pad, q.y + q.h + q.pad);
      for (let cy = ay; cy <= by; cy++) {
        for (let cx = ax; cx <= bx; cx++) {
          if (blocked[cy * cols + cx]) continue;
          // клетка блокируется, только если в ней нет ни одного места,
          // где боец помещается целиком: узкий проём остаётся проходимым
          const px = x0 + cx * cell, py = y0 + cy * cell;
          let free = false;
          for (const [fx, fy] of [[0.5, 0.5], [0.15, 0.15], [0.85, 0.15], [0.15, 0.85], [0.85, 0.85]]) {
            const sx = px + cell * fx, sy = py + cell * fy;
            const nx = clamp(sx, q.x, q.x + q.w);
            const ny = clamp(sy, q.y, q.y + q.h);
            const dx = sx - nx, dy = sy - ny;
            if (dx * dx + dy * dy >= q.pad * q.pad) { free = true; break; }
          }
          if (!free) blocked[cy * cols + cx] = 1;
        }
      }
    }
    // деревья/камни/бочки — круги
    for (const pr of this.props) {
      if (pr.hp <= 0) continue;
      const rad = pr.r * (pr.kind === 'tree' ? 0.55 : 0.9) + r * 0.7;
      const pad = rad + R;
      const [ax, ay] = cellOf(pr.x - pad, pr.y - pad);
      const [bx, by] = cellOf(pr.x + pad, pr.y + pad);
      for (let cy = ay; cy <= by; cy++) {
        for (let cx = ax; cx <= bx; cx++) {
          if (blocked[cy * cols + cx]) continue;
          const px = x0 + cx * cell, py = y0 + cy * cell;
          let free = false;
          for (const [fx, fy] of [[0.5, 0.5], [0.15, 0.15], [0.85, 0.15], [0.15, 0.85], [0.85, 0.85]]) {
            const sx = px + cell * fx, sy = py + cell * fy;
            const dx = sx - pr.x, dy = sy - pr.y;
            if (dx * dx + dy * dy >= pad * pad) { free = true; break; }
          }
          if (!free) blocked[cy * cols + cx] = 1;
        }
      }
    }
    this._navCache = { cell, cols, rows, x0, y0, blocked };
    this._navCacheVersion = this.builds.version;
    return this._navCache;
  }

  /** A* по сетке проходимости: бот обходит дом или рощу, а не тычется в стену. */
  _navPath(ax, ay, tx, ty, maxNodes = 2200) {
    const g = this._navGrid();
    const { cell, cols, rows, blocked, x0, y0 } = g;
    const idx = (cx, cy) => cy * cols + cx;
    const cellOf = (x, y) => [clamp(Math.floor((x - x0) / cell), 0, cols - 1), clamp(Math.floor((y - y0) / cell), 0, rows - 1)];
    let [sx, sy] = cellOf(ax, ay);
    let [gx, gy] = cellOf(tx, ty);
    if (blocked[idx(sx, sy)]) {
      // стартовая клетка «занята» — ищем ближайшую свободную
      let best = null, bd = Infinity;
      for (let dy = -2; dy <= 2; dy++) for (let dx = -2; dx <= 2; dx++) {
        const cx = sx + dx, cy = sy + dy;
        if (cx < 0 || cy < 0 || cx >= cols || cy >= rows || blocked[idx(cx, cy)]) continue;
        const d = dx * dx + dy * dy;
        if (d < bd) { bd = d; best = [cx, cy]; }
      }
      if (!best) return null;
      [sx, sy] = best;
    }
    if (blocked[idx(gx, gy)]) {
      let best = null, bd = Infinity;
      for (let dy = -3; dy <= 3; dy++) for (let dx = -3; dx <= 3; dx++) {
        const cx = gx + dx, cy = gy + dy;
        if (cx < 0 || cy < 0 || cx >= cols || cy >= rows || blocked[idx(cx, cy)]) continue;
        const d = dx * dx + dy * dy;
        if (d < bd) { bd = d; best = [cx, cy]; }
      }
      if (!best) return null;
      [gx, gy] = best;
    }
    if (sx === gx && sy === gy) return [];
    const open = [idx(sx, sy)];
    const came = new Map();
    const gScore = new Map([[idx(sx, sy), 0]]);
    const h = (cx, cy) => Math.hypot(cx - gx, cy - gy);
    const fScore = new Map([[idx(sx, sy), h(sx, sy)]]);
    const closed = new Set();
    let expanded = 0;
    while (open.length && expanded < maxNodes) {
      open.sort((a, b) => (fScore.get(a) ?? Infinity) - (fScore.get(b) ?? Infinity));
      const cur = open.shift();
      if (cur === idx(gx, gy)) {
        const out = [];
        let k = cur;
        while (came.has(k)) { k = came.get(k); out.push({ x: x0 + (k % cols) * cell + cell / 2, y: y0 + Math.floor(k / cols) * cell + cell / 2 }); }
        out.reverse();
        return out;
      }
      if (closed.has(cur)) continue;
      closed.add(cur);
      expanded++;
      const cx = cur % cols, cy = Math.floor(cur / cols);
      for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) {
        if (!dx && !dy) continue;
        const nx = cx + dx, ny = cy + dy;
        if (nx < 0 || ny < 0 || nx >= cols || ny >= rows) continue;
        const ni = idx(nx, ny);
        if (blocked[ni] || closed.has(ni)) continue;
        // по диагонали — только если оба прямых прохода свободны,
        // иначе маршрут «срезает» угол дома и упирается в кирпич
        if (dx && dy && (blocked[idx(cx + dx, cy)] || blocked[idx(cx, cy + dy)])) continue;
        const step = dx && dy ? 1.42 : 1;
        const ng = (gScore.get(cur) ?? Infinity) + step;
        if (ng < (gScore.get(ni) ?? Infinity)) {
          gScore.set(ni, ng);
          fScore.set(ni, ng + h(nx, ny));
          came.set(ni, cur);
          if (!open.includes(ni)) open.push(ni);
        }
      }
    }
    return null;
  }

  // Is the straight path from (x,y) along `angle` for `len` clear of walls?
  //
  // Раньше здесь были только стены домов и постройки игрока, а сундуки,
  // деревья и ящики — нет. Бот считал путь свободным, упирался в сундук
  // (он маленький и «невидимый» для ИИ) и застревал. Теперь проверяем те же
  // препятствия, что и реальная коллизия.
  _freeAhead(x, y, angle, len, radius = 16) {
    const dx = Math.cos(angle), dy = Math.sin(angle);
    const ex = x + dx * len, ey = y + dy * len;
    for (const w of this.buildingWalls) {
      if (segmentHitsRect(x, y, ex, ey, { x: w.x - radius, y: w.y - radius, w: w.w + radius * 2, h: w.h + radius * 2 })) return false;
    }
    // coarse check for player builds
    const step = this.builds.cell;
    const steps = Math.ceil(len / step);
    for (let i = 1; i <= steps; i++) {
      const px = x + dx * step * i, py = y + dy * step * i;
      const c = this.builds.cellOf(px, py);
      if (this.builds.get(c.cx, c.cy, 'wall')) return false;
    }
    // сундуки и крупные препятствия: они тоже физически не пропускают бойца
    const rr = radius + 14;
    for (const c of this.chests) {
      if (segmentHitsRect(x, y, ex, ey, { x: c.rect.x - rr, y: c.rect.y - rr, w: c.rect.w + rr * 2, h: c.rect.h + rr * 2 })) return false;
    }
    for (const pr of this.props) {
      if (pr.hp <= 0) continue;
      const min = pr.r * (pr.kind === 'tree' ? 0.55 : 0.9) + radius + 6;
      // расстояние от центра до отрезка
      const vx = ex - x, vy = ey - y;
      const L2 = vx * vx + vy * vy || 1;
      const t = clamp(((pr.x - x) * vx + (pr.y - y) * vy) / L2, 0, 1);
      const ddx = pr.x - (x + vx * t), ddy = pr.y - (y + vy * t);
      if (ddx * ddx + ddy * ddy < min * min) return false;
    }
    return true;
  }



  // Pick a direction that is not blocked, preferring `angle`.
  /**
   * Направление движения. Если прямой путь свободен — идём прямо.
   * Если нет: сначала пробуем маршрут A* до цели (обход дома/рощи по проёмам),
   * и только потом — «веер» углов. Раньше здесь был только веер, и боец
   * упирался в стенку ровно у цели: свободных углов рядом нет, он уходил вбок
   * на полшага и снова возвращался в ту же стену.
   */
  _steer(rawAngle, x, y, len = 90, tx = null, ty = null, agent = null) {
    if (this._freeAhead(x, y, rawAngle, len)) return rawAngle;
    if (tx != null && ty != null) {
      const route = this._navRoute(agent || { id: 0, x, y, r: 16 }, tx, ty);
      if (route != null && Number.isFinite(route)) return route;
    }
    const offsets = [0.35, -0.35, 0.7, -0.7, 1.05, -1.05, 1.4, -1.4, 1.8, -1.8, 2.3, -2.3];
    for (const o of offsets) {
      const a = rawAngle + o;
      if (this._freeAhead(x, y, a, len)) return a;
    }
    // Совсем зажало. Разворот на 180° пробовать нельзя: он «свободен»
    // (сзади открыто) и бот честно уходил от цели, а потом возвращался —
    // это и было топтание на месте. Идём к ближайшей точке, где он
    // помещается целиком; она почти всегда сбоку, то есть даёт обход.
    const spot = this._nearestFree(x, y, 15 + 2, 3);
    if (spot && dist(x, y, spot.x, spot.y) > 2) return Math.atan2(spot.y - y, spot.x - x);
    return rawAngle;
  }

  /** Угол к следующей точке A*-маршрута (кэш 0.9 с на бойца). */
  _navRoute(a, tx, ty) {
    const now = this.time;
    a.nav = a.nav || { path: null, i: 0, t: -99, goal: null };
    const nav = a.nav;
    const stale = !nav.path || now - nav.t > 1.1
      || (nav.goal && dist(tx, ty, nav.goal.x, nav.goal.y) > 150);
    if (stale) {
      nav.path = this._navPath(a.x, a.y, tx, ty);
      nav.i = 0;
      nav.t = now;
      nav.goal = { x: tx, y: ty };
    }
    if (!nav.path || !nav.path.length) return null;
    while (nav.i < nav.path.length && dist(a.x, a.y, nav.path[nav.i].x, nav.path[nav.i].y) < 44) nav.i++;
    if (nav.i >= nav.path.length) return null;
    const p = nav.path[nav.i];
    const ang = Math.atan2(p.y - a.y, p.x - a.x);
    // точка маршрута за преградой по габариту — берём свободный угол рядом
    if (this._freeAhead(a.x, a.y, ang, 26)) return ang;
    for (const o of [0.45, -0.45, 0.9, -0.9, 1.4, -1.4]) {
      if (this._freeAhead(a.x, a.y, ang + o, 26)) return ang + o;
    }
    return null;
  }

  /**
   * Ближайшая проходимая точка вокруг — выход из геометрии.
   * На десктопе такая функция была, а в вебе бот, зажатый между стеной и
   * деревом, просто стоял: любой угол упирался в преграду.
   */
  /** Бот почти у цели (в пределах пары шагов) — его «топтание» нормально. */
  _closeToGoal(b, goal) {
    if (!goal) return false;
    const d = dist(b.x, b.y, goal.x, goal.y);
    if (d > 120) return false;
    // и цель за преградой уже «рядом»: остался проход через дверь
    return !this._canSeePoint(b, goal.x, goal.y) || d < 70;
  }

  _nearestFree(x, y, r = 15, rings = 5) {
    if (!this._blocked(x, y, r)) return { x, y };
    for (let ring = 1; ring <= rings; ring++) {
      const rr = 26 * ring;
      const n = 8 * ring;
      for (let i = 0; i < n; i++) {
        const a = (i / n) * TAU;
        const nx = clamp(x + Math.cos(a) * rr, 80, MAP_W - 80);
        const ny = clamp(y + Math.sin(a) * rr, 80, MAP_H - 80);
        if (!this._blocked(nx, ny, r)) return { x: nx, y: ny };
      }
    }
    return null;
  }

  _gearScore(p) {
    if (!p.weapon) return 0;
    const tier = { common: 0, uncommon: 1, rare: 2, epic: 3, legendary: 4 }[p.weapon.rarity] || 0;
    return p.weapon.damage * (1 + tier * 0.25);
  }

  _predictAim(b, e, w) {
    const d = dist(b.x, b.y, e.x, e.y);
    const flight = w ? d / w.speed : 0.2;
    const px = e.x + e.vx * flight * 0.6;
    const py = e.y + e.vy * flight * 0.6;
    return angleTo(b.x, b.y, px, py);
  }

  _botShoot(b, ai) {
    const w = b.weapon;
    if (!w) return;
    if (w.ammo <= 0) { this._startReload(b); return; }
    w.ammo--;
    b.fireCd = w.fireDelay * randRange(1.15, 1.7);
    if (w.auto && Math.random() < 0.22) b.fireCd += randRange(0.35, 0.9);
    const muzzle = this._muzzlePos(b, w);
    const target = ai.enemy;
    const distToTarget = target ? dist(b.x, b.y, target.x, target.y) : 300;
    // Accuracy falls off with range: bots are deadly up close, sloppy at distance.
    const rangeFactor = 0.6 + Math.min(2.6, distToTarget / 300);
    const spread = w.spread * (2.1 - ai.accuracy) * 1.5 * rangeFactor;
    for (let i = 0; i < w.pellets; i++) {
      const a = b.angle + randRange(-spread, spread);
      this.bullets.add({
        x: muzzle.x, y: muzzle.y, angle: a, speed: w.speed,
        damage: w.damage * (0.34 + ai.accuracy * 0.22),
        ownerId: b.id, team: b.id, color: w.color, range: w.range,
        falloff: w.falloff, big: w.id === 'sniper',
      });
    }
    this._muzzleFx(muzzle.x, muzzle.y, b.angle, w);
    b.vx -= Math.cos(b.angle) * w.kick * 18;
    b.vy -= Math.sin(b.angle) * w.kick * 18;
    b.swingT = 0;
    // Only audible when reasonably close to the player.
    const dp = dist(b.x, b.y, this.player.x, this.player.y);
    if (dp < 1200) sfx.shoot(w.id);
  }

  _findEnemy(b, range, dt = 0) {
    let best = null, bd = range * range;
    for (const p of this.players) {
      if (!p.alive || p.id === b.id) continue;
      const d = dist2(b.x, b.y, p.x, p.y);
      if (d >= bd) continue;
      const alerted = p.alertT > 0 && d < (range * 1.5) * (range * 1.5);
      if (!alerted && !this._canSee(b, p)) continue;
      bd = d;
      best = p;
    }
    return best;
  }

  _canSee(a, b) {
    const dx = b.x - a.x, dy = b.y - a.y;
    const len = Math.hypot(dx, dy);
    if (len < 1) return true;
    const nx = dx / len, ny = dy / len;
    // Building walls
    for (const w of this.buildingWalls) {
      const t = rayRect(a.x, a.y, nx, ny, w);
      if (t < len) return false;
    }
    // Player builds
    const walls = this.builds.nearbyWalls(a.x, a.y, len + 60);
    for (const w of walls) {
      const t = rayRect(a.x, a.y, nx, ny, w.rect);
      if (t < len) return false;
    }
  
    // Props (only chunky ones block sight)
    for (const p of this.props) {
      if (p.hp <= 0 || p.r < 15) continue;
      const t = rayCircle(a.x, a.y, nx, ny, p.x, p.y, p.r * 0.85);
      if (t < len) return false;
    }
    return true;
  }

  // ---------------------------------------------------------------- physics
  _moveEntity(p, dt) {
    const px0 = p.x, py0 = p.y;
    const nx = p.x + p.vx * dt;
    p.x = nx;
    this._collideEntity(p);
    const ny = p.y + p.vy * dt;
    p.y = ny;
    this._collideEntity(p);
    p.x = clamp(p.x, 40, MAP_W - 40);
    p.y = clamp(p.y, 40, MAP_H - 40);

    // ramps give a speed boost along their direction
    const c = this.builds.cellOf(p.x, p.y);
    const ramp = this.builds.get(c.cx, c.cy, 'ramp');
    if (ramp) {
      const rot = ramp.rot ?? 0;
      const dirs = [[1, 0], [0, 1], [-1, 0], [0, -1]];
      const [dx, dy] = dirs[rot % 4];
      const dot = (p.vx * dx + p.vy * dy) / (Math.hypot(p.vx, p.vy) || 1);
      if (dot > 0.2) {
        p.x += p.vx * dt * 0.55;
        p.y += p.vy * dt * 0.55;
      }
    }

    // Stuck assist: if we wanted to move but the wall ate all of it, slide.
    const wanted = Math.hypot(p.vx, p.vy);
    if (wanted > 30) {
      const movedX = p.x - px0, movedY = p.y - py0;
      const moved = Math.hypot(movedX, movedY);
      if (moved < wanted * dt * 0.25) {
        p.stuckT = (p.stuckT || 0) + dt;
        if (p.stuckT > 0.18) {
          const side = (p.id % 2 === 0 ? 1 : -1);
          const nx = -p.vy / wanted * side, ny = p.vx / wanted * side;
          p.x += nx * Math.min(140, wanted) * dt;
          p.y += ny * Math.min(140, wanted) * dt;
          this._collideEntity(p);
        }
      } else {
        p.stuckT = 0;
      }
    } else {
      p.stuckT = 0;
    }

    p.stepPhase += Math.hypot(p.vx, p.vy) * dt * 0.06;
  }

  // Занято ли место: та же геометрия, что в _collideEntity (деревья, стены, сундуки).
  _blocked(x, y, r) {
    for (const pr of this.props) {
      if (pr.hp <= 0) continue;
      const min = pr.r * (pr.kind === 'tree' ? 0.55 : 0.9) + r * 0.7;
      if (dist(x, y, pr.x, pr.y) < min) return true;
    }
    for (const w of this.buildingWalls) {
      if (circleHitsRect(x, y, r, w)) return true;
    }
    for (const c of this.chests) {
      if (circleHitsRect(x, y, r, c.rect)) return true;
    }
    for (const bl of this.builds.blocksAt(x, y, r)) {
      if (circleHitsRect(x, y, r, bl.rect)) return true;
    }
    return false;
  }

  _collideEntity(p) {
    // props
    for (const pr of this.props) {
      if (pr.hp <= 0) continue;
      const d = dist(p.x, p.y, pr.x, pr.y);
      const min = pr.r * (pr.kind === 'tree' ? 0.55 : 0.9) + p.r * 0.7;
      if (d < min && d > 0.001) {
        const push = min - d;
        p.x += ((p.x - pr.x) / d) * push;
        p.y += ((p.y - pr.y) / d) * push;
      }
    }
    // buildings
    for (const w of this.buildingWalls) {
      resolveCircleRect(p, w);
    }
    // chests
    for (const c of this.chests) {
      resolveCircleRect(p, c.rect);
    }
    // player builds
    for (const b of this.builds.blocksAt(p.x, p.y, p.r)) {
      resolveCircleRect(p, b.rect);
    }
  }

  // Called by bullets each step.
  bulletHit(b, particles) {
    const x1 = b.lastX ?? b.x, y1 = b.lastY ?? b.y;
    const dx = b.x - x1, dy = b.y - y1;
    const len = Math.hypot(dx, dy);
    if (len < 0.0001) return;
    const nx = dx / len, ny = dy / len;

    // Player builds (walls & ramps)
    let closestT = Infinity;
    let closestPiece = null;
    const walls = this.builds.nearbyWalls(x1, y1, len + 80);
    for (const w of walls) {
      const t = rayRect(x1, y1, nx, ny, w.rect);
      if (t <= len && t < closestT) { closestT = t; closestPiece = w.piece; }
    }
    // building walls
    for (const w of this.buildingWalls) {
      const t = rayRect(x1, y1, nx, ny, w);
      if (t <= len && t < closestT) { closestT = t; closestPiece = null; }
    }
    // props
    let propHit = null;
    for (const pr of this.props) {
      if (pr.hp <= 0) continue;
      const rr = pr.kind === 'tree' ? pr.r * 0.5 : pr.r;
      const t = rayCircle(x1, y1, nx, ny, pr.x, pr.y, rr);
      if (t <= len && t < closestT) { closestT = t; closestPiece = null; propHit = pr; }
    }

    // players
    let hitPlayer = null;
    let hitT = Infinity;
    for (const p of this.players) {
      if (!p.alive || p.id === b.ownerId) continue;
      const t = rayCircle(x1, y1, nx, ny, p.x, p.y, p.r);
      if (t <= len && t < hitT) { hitT = t; hitPlayer = p; }
    }

    if (hitPlayer && hitT <= closestT) {
      const hx = x1 + nx * hitT, hy = y1 + ny * hitT;
      const frac = clamp(b.travel / b.range, 0, 1);
      const dmg = b.damage * (1 - b.falloff * frac * 0.75);
      b.dead = true;
      this._applyDamage(hitPlayer, dmg, b.ownerId, 'bullet', hx, hy);
      particles.burst(hx, hy, 6, {
        angle: Math.atan2(-ny, -nx), spread: 0.9, speed: randRange(70, 170),
        color: '#ff8a80', life: 0.3, size: 2.4, shape: 'line',
      });
      particles.spawn(hx, hy, { life: 0.1, size: 9, color: '#fff', shape: 'circle', glow: true });
      return;
    }

    if (closestT <= len && closestT !== Infinity) {
      const hx = x1 + nx * closestT, hy = y1 + ny * closestT;
      b.dead = true;
      this.bullets.addMark(hx, hy);
      if (closestPiece) {
        const broken = this.builds.damage(closestPiece, b.damage * 0.85);
        if (broken) sfx.breakBuild();
        particles.burst(hx, hy, 4, {
          angle: Math.atan2(-ny, -nx), spread: 0.8, speed: 90,
          color: closestPiece.color, life: 0.3, size: 2.4,
        });
      } else if (propHit) {
        propHit.hp -= b.damage;
        particles.burst(hx, hy, 4, {
          angle: Math.atan2(-ny, -nx), spread: 0.8, speed: 90,
          color: propHit.kind === 'rock' ? '#aab2ba' : '#7ac47f', life: 0.3, size: 2.4,
        });
      } else {
        particles.burst(hx, hy, 4, {
          angle: Math.atan2(-ny, -nx), spread: 0.8, speed: 90,
          color: '#d6cbb3', life: 0.3, size: 2,
        });
      }
    }
  }

  // ---------------------------------------------------------------- damage
  _applyDamage(target, amount, fromId, kind = 'bullet', hx, hy) {
    if (!target.alive) return;
    let dmg = amount;
    if (target.shield > 0) {
      const absorbed = Math.min(target.shield, dmg);
      target.shield -= absorbed;
      dmg -= absorbed;
      if (fromId != null) this._hitFeedback(fromId, target, absorbed, kind, true);
    }
    if (dmg > 0) {
      target.hp -= dmg;
      if (fromId != null) this._hitFeedback(fromId, target, dmg, kind, false);
    }
    if (kind === 'bullet' || kind === 'storm' || kind === 'melee') {
      target.hurtT = 0.35;
      if (fromId != null && fromId === this.player.id) {
        this.hitMarker = 0.18;
        sfx.hit();
        this.particles.text(hx ?? target.x, (hy ?? target.y) - 18, `-${Math.round(amount)}`, '#ffe066', 15);
      }
    }
    if (target === this.player) {
      this.hitFlash = Math.min(1, this.hitFlash + (kind === 'storm' ? 0.18 : 0.5));
      if (!this.settings || this.settings.get('screenShake')) {
        this.camera.shake = Math.min(16, this.camera.shake + (kind === 'storm' ? 1 : 4));
      }
      if (kind === 'bullet') sfx.hurt();
    }
    if (target.hp <= 0) this._eliminate(target, fromId);
  }

  _hitFeedback(fromId, target, dmg, kind, shield) {
    if (fromId === this.player.id) {
      this.particles.spawn(target.x, target.y, {
        life: 0.25, size: 16, color: shield ? '#7cc4ff' : '#ff6b6b', shape: 'circle', glow: true, vx: 0, vy: 0, drag: 10,
      });
    }
  }

  _eliminate(target, killerId) {
    if (!target.alive) return;
    target.alive = false;
    target.hp = 0;
    this.aliveCount--;
    sfx.eliminate();
    this.particles.burst(target.x, target.y, 26, {
      color: target.skin[0], life: 0.9, size: 4, speed: 220, grav: 120, glow: true,
    });
    this.particles.burst(target.x, target.y, 14, {
      color: '#ffe066', life: 0.7, size: 3, speed: 160, glow: true,
    });
    // drop weapon
    if (target.weapon) {
      this.loot.push(this._makeGroundItem(target.x + randRange(-18, 18), target.y + randRange(-18, 18),
        { type: 'weapon', id: target.weapon.id, rarity: target.weapon.rarity }));
    }
    const killer = this.players.find((p) => p && p.id === killerId);
    if (killer && killer.id !== target.id) killer.kills++;
    if (killer && killer.id === this.player.id) {
      this.kills++;
      this.player.mats = Math.min(999, this.player.mats + 120);
      this.particles.text(target.x, target.y - 40, 'УСТРАНЁН +120', '#ffd166', 16);
      this._announce(`Устранён: ${target.name}`, '#ffd166', `Осталось ${this.aliveCount}`);
    } else {
      this._pushFeed(`${killer ? killer.name : 'Шторм'} устранил ${target.name}`, killer ? '#ff8d8d' : '#b388ff');
    }
    if (target === this.player) {
      this.spectateTarget = this.players.find((p) => p.alive && p.isBot) || null;
    }
  }

  _checkEnd(dt = 1 / 60) {
    if (this.state !== 'playing') return;
    if (this.player.alive && this.aliveCount === 1) {
      this.state = 'won';
      this.result = { place: 1, kills: this.kills, time: this.time };
      sfx.win();
      return;
    }
    if (!this.player.alive && this.spectateTimer == null) {
      this.spectateTimer = 2.6;
    }
    if (this.spectateTimer != null) {
      this.spectateTimer -= dt;
      if (this.spectateTimer <= 0) {
        this.state = 'dead';
        this.result = { place: this.aliveCount + 1, kills: this.kills, time: this.time };
        sfx.lose();
      }
    }
  }

  attachInput(input) {
    this.input = input;
  }
}

export { STORM_PHASES, formatTime };
