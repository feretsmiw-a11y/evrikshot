"""Desktop build of ЭВРИКШОТ (pygame-ce).

This is the native version of the game: a real window, real input, real audio,
no browser. The rules are the same as the web build — 30 fighters, a closing
storm, rarities, loot, chests and grid building — but this implementation is
self-contained so it can be packaged into an executable (PyInstaller).

Run:  python desktop/game.py
Freeze: python desktop/build.py  (see build.py)
"""

from __future__ import annotations

import json
import math
import os
import random
import sys
from dataclasses import dataclass, field

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame

# --------------------------------------------------------------------------
# Constants
# --------------------------------------------------------------------------
WIDTH, HEIGHT = 1280, 720
FPS = 60
MAP_W, MAP_H = 3400, 3400
CELL = 56
TOTAL_PLAYERS = 30

GOLD = (255, 209, 102)
INK = (11, 18, 32)
WHITE = (238, 244, 251)
MUTED = (147, 163, 184)
GREEN = (94, 224, 122)
BLUE = (89, 168, 255)
RED = (255, 95, 109)
VIOLET = (167, 139, 250)

RARITIES = [
    ("common", "Обычное", (185, 194, 204), 1.00, 38),
    ("uncommon", "Необычное", (94, 224, 122), 1.09, 27),
    ("rare", "Редкое", (65, 166, 255), 1.18, 20),
    ("epic", "Эпическое", (195, 123, 255), 1.30, 11),
    ("legendary", "Легендарное", (255, 179, 31), 1.46, 4),
]

WEAPONS = {
    "pistol": dict(name="Пистолет", short="ПИСТ", damage=23, rpm=300, mag=12, reload=1.15,
                   spread=0.015, pellets=1, speed=2000, auto=False, kick=0.5, falloff=0.55,
                   range=900, shake=2.2, length=20),
    "smg": dict(name="ПП «Оса»", short="ПП", damage=13, rpm=620, mag=30, reload=1.5,
                spread=0.06, pellets=1, speed=1850, auto=True, kick=0.35, falloff=0.7,
                range=700, shake=1.4, length=16),
    "rifle": dict(name="Автомат «Буря»", short="АВТ", damage=29, rpm=330, mag=25, reload=1.9,
                  spread=0.028, pellets=1, speed=2400, auto=True, kick=0.7, falloff=0.8,
                  range=1150, shake=2.6, length=30),
    "shotgun": dict(name="Дробовик «Кабан»", short="ДРОБ", damage=11, rpm=75, mag=6, reload=2.1,
                    spread=0.15, pellets=8, speed=1700, auto=False, kick=1.8, falloff=1.5,
                    range=520, shake=6, length=26),
    "sniper": dict(name="Снайперка «Гроза»", short="СНАЙП", damage=96, rpm=42, mag=1, reload=2.6,
                   spread=0.004, pellets=1, speed=3400, auto=False, kick=2.6, falloff=0.1,
                   range=2200, shake=8, length=46),
}

ZONE_NAMES = [
    "Жуткая Роща", "Пыльный Каньон", "Сладкие Поля", "Наклонные Башни",
    "Шумный Город", "Тихие Лагуны", "Холодный Пик", "Ржавая Свалка",
    "Забытый Форт", "Лавандовые Поля", "Пиксельный Двор", "Маячный Мыс",
]
SKIN_NAMES = [
    "Тень", "Вихрь", "Кобра", "Пиксель", "Молот", "Комета", "Шершень", "Тайфун",
    "Феникс", "Ворон", "Титан", "Зефир", "Гроза", "Спектр", "Рысь", "Клинок",
    "Дым", "Лавина", "Искра", "Кит", "Ниндзя", "Барс", "Шторм", "Патриот",
    "Голубь", "Койот", "Метеор", "Легион", "Сакура", "Дизель",
]
SKINS = [
    ((255, 107, 107), (255, 217, 61)), ((77, 171, 247), (255, 212, 59)),
    ((105, 219, 124), (192, 235, 117)), ((177, 151, 252), (255, 169, 77)),
    ((255, 168, 168), (77, 171, 247)), ((255, 212, 59), (240, 101, 149)),
    ((99, 230, 190), (255, 146, 43)), ((218, 119, 242), (116, 192, 252)),
    ((247, 131, 172), (255, 224, 102)), ((116, 192, 252), (177, 151, 252)),
    ((255, 192, 120), (105, 219, 124)), ((229, 153, 247), (153, 233, 242)),
]

STORM_PHASES = [
    dict(wait=24, shrink=20, radius=1180, dmg=1),
    dict(wait=16, shrink=18, radius=820, dmg=2),
    dict(wait=14, shrink=16, radius=560, dmg=4),
    dict(wait=13, shrink=14, radius=370, dmg=6),
    dict(wait=11, shrink=12, radius=230, dmg=8),
    dict(wait=10, shrink=10, radius=140, dmg=11),
    dict(wait=9, shrink=9, radius=70, dmg=15),
    dict(wait=8, shrink=8, radius=18, dmg=20),
]

BUILD = {
    "wall": dict(label="Стена", hp=150, cost=10),
    "floor": dict(label="Пол", hp=130, cost=10),
    "ramp": dict(label="Рампа", hp=150, cost=10),
}


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------
def clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


def lerp(a, b, t):
    return a + (b - a) * t


def damp(a, b, rate, dt):
    return lerp(a, b, 1 - math.exp(-rate * dt))


def angle_lerp(a, b, t):
    d = ((b - a + math.pi * 3) % (math.pi * 2)) - math.pi
    return a + d * t


def dist(ax, ay, bx, by):
    return math.hypot(bx - ax, by - ay)


def shade(color, amount):
    r, g, b = color[:3]
    f = (lambda c: int(clamp(c + (255 - c) * amount, 0, 255))) if amount > 0 else \
        (lambda c: int(clamp(c * (1 + amount), 0, 255)))
    return (f(r), f(g), f(b))


def rarity(name):
    for r in RARITIES:
        if r[0] == name:
            return r
    return RARITIES[0]


def roll_rarity(lucky=False):
    total = sum(r[4] for r in RARITIES)
    v = random.random() * total
    for i, r in enumerate(RARITIES):
        v -= r[4]
        if v <= 0:
            if lucky and random.random() < 0.5 and i + 1 < len(RARITIES):
                return RARITIES[i + 1][0]
            return r[0]
    return "common"


class Weapon:
    __slots__ = ("id", "rarity", "name", "short", "color", "damage", "mag", "ammo",
                 "reload", "fire_delay", "spread", "pellets", "speed", "auto",
                 "falloff", "range", "shake", "kick", "length")

    def __init__(self, wid, rarity_id="common"):
        base = WEAPONS[wid]
        r = rarity(rarity_id)
        self.id = wid
        self.rarity = r[0]
        self.name = base["name"]
        self.short = base["short"]
        self.color = r[2]
        self.damage = int(round(base["damage"] * r[3]))
        self.mag = base["mag"]
        self.ammo = base["mag"]
        self.reload = base["reload"]
        self.fire_delay = 60.0 / base["rpm"]
        self.spread = base["spread"]
        self.pellets = base["pellets"]
        self.speed = base["speed"]
        self.auto = base["auto"]
        self.falloff = base["falloff"]
        self.range = base["range"]
        self.shake = base["shake"]
        self.kick = base["kick"]
        self.length = base["length"]

    @property
    def rarity_label(self):
        return rarity(self.rarity)[1]

    def score(self):
        tier = {r[0]: i for i, r in enumerate(RARITIES)}[self.rarity]
        return self.damage * (1 + tier * 0.25)

    def copy(self):
        w = Weapon(self.id, self.rarity)
        w.ammo = self.ammo
        return w


@dataclass
class Prop:
    x: float
    y: float
    r: float
    kind: str
    color: tuple
    hp: float
    max_hp: float
    sway: float = 0.0


@dataclass
class Building:
    x: int
    y: int
    w: int
    h: int
    doors: list = field(default_factory=list)


@dataclass
class GroundItem:
    x: float
    y: float
    kind: str            # "weapon" | "shield" | "medkit"
    weapon: Weapon | None = None
    bob: float = 0.0
    taken: bool = False

    @property
    def color(self):
        if self.weapon:
            return self.weapon.color
        return BLUE if self.kind == "shield" else RED


@dataclass
class Chest:
    x: float
    y: float
    opened: bool = False


@dataclass
class Bullet:
    x: float
    y: float
    vx: float
    vy: float
    damage: float
    owner: int
    color: tuple
    travel: float = 0.0
    max_range: float = 1200
    falloff: float = 0.0
    big: bool = False
    dead: bool = False


@dataclass
class Particle:
    x: float
    y: float
    vx: float
    vy: float
    life: float
    max_life: float
    size: float
    color: tuple
    drag: float = 3.0
    grav: float = 0.0


@dataclass
class FloatText:
    x: float
    y: float
    text: str
    color: tuple
    life: float = 0.9


# --------------------------------------------------------------------------
# World generation
# --------------------------------------------------------------------------
class World:
    def __init__(self, seed=None):
        self.seed = seed if seed is not None else random.randrange(1 << 30)
        rnd = random.Random(self.seed)
        self.rnd = rnd
        self.zones, self.lakes, self.buildings, self.props = [], [], [], []
        self.chests, self.loot = [], []

        names = ZONE_NAMES[:]
        rnd.shuffle(names)
        for i in range(9):
            for _ in range(200):
                r = rnd.randint(150, 330)
                x = rnd.randint(r + 80, MAP_W - r - 80)
                y = rnd.randint(r + 80, MAP_H - r - 80)
                if all(dist(x, y, z[0], z[1]) > z[2] + r + 60 for z in self.zones):
                    self.zones.append((x, y, r, names[i]))
                    break

        for _ in range(5):
            self.lakes.append((rnd.randint(400, MAP_W - 400), rnd.randint(400, MAP_H - 400),
                               rnd.randint(140, 290)))

        def in_lake(x, y, pad=0):
            return any(dist(x, y, lx, ly) < lr + pad for lx, ly, lr in self.lakes)

        placed = []
        for _ in range(15):
            bw, bh = rnd.randint(150, 260), rnd.randint(130, 230)
            for _ in range(40):
                bx = rnd.randint(220, MAP_W - bw - 220)
                by = rnd.randint(220, MAP_H - bh - 220)
                if in_lake(bx + bw / 2, by + bh / 2, max(bw, bh) * 0.6):
                    continue
                if any(bx < p[0] + p[2] + 26 and bx + bw > p[0] - 26 and
                       by < p[1] + p[3] + 26 and by + bh > p[1] - 26 for p in placed):
                    continue
                doors = [("top", rnd.uniform(0.25, 0.75)),
                         (rnd.choice(("bottom", "left", "right")), rnd.uniform(0.3, 0.7))]
                if rnd.random() < 0.5:
                    doors.append(("left", rnd.uniform(0.25, 0.75)))
                self.buildings.append(Building(bx, by, bw, bh, doors))
                placed.append((bx, by, bw + 60, bh + 60))
                self.chests.append(Chest(bx + rnd.uniform(30, bw - 30), by + rnd.uniform(30, bh - 30))) \
                    if rnd.random() < 0.55 else None
                break

        def near_building(x, y, pad):
            return any(b.x - pad <= x <= b.x + b.w + pad and b.y - pad <= y <= b.y + b.h + pad
                       for b in self.buildings)

        def add_prop(x, y):
            if x < 90 or y < 90 or x > MAP_W - 90 or y > MAP_H - 90:
                return
            if in_lake(x, y, 26) or near_building(x, y, 34):
                return
            if any(dist(x, y, p.x, p.y) < 34 for p in self.props):
                return
            if rnd.random() < 0.16:
                r = rnd.uniform(13, 22)
                self.props.append(Prop(x, y, r, "rock", (141, 148, 155), 150, 150))
            else:
                r = rnd.uniform(15, 24)
                color = rnd.choice(((47, 125, 74), (38, 107, 62), (58, 143, 87), (34, 96, 74)))
                self.props.append(Prop(x, y, r, "tree", color, 90, 90, rnd.uniform(0, 6.28)))

        for zx, zy, zr, _ in self.zones:
            for _ in range(rnd.randint(10, 20)):
                a, d = rnd.uniform(0, math.tau), rnd.uniform(0, zr * 0.92)
                add_prop(zx + math.cos(a) * d, zy + math.sin(a) * d)
        for _ in range(190):
            add_prop(rnd.randint(120, MAP_W - 120), rnd.randint(120, MAP_H - 120))

        for _ in range(40):
            x, y = rnd.randint(150, MAP_W - 150), rnd.randint(150, MAP_H - 150)
            if in_lake(x, y, 20) or near_building(x, y, 12):
                continue
            if rnd.random() < 0.5:
                self.props.append(Prop(x, y, 14, "crate", (169, 119, 63), 70, 70))
                if rnd.random() < 0.4:
                    self.chests.append(Chest(x + 26, y))
            else:
                self.props.append(Prop(x, y, 11, "barrel", (125, 135, 144), 70, 70))

        spots = []
        for zx, zy, zr, _ in self.zones:
            for _ in range(rnd.randint(6, 11)):
                a, d = rnd.uniform(0, math.tau), rnd.uniform(20, zr * 0.85)
                x, y = zx + math.cos(a) * d, zy + math.sin(a) * d
                if not in_lake(x, y, 10):
                    spots.append((x, y))
            self.chests.append(Chest(zx + rnd.uniform(-30, 30), zy + rnd.uniform(-30, 30)))
        for _ in range(55):
            x, y = rnd.randint(180, MAP_W - 180), rnd.randint(180, MAP_H - 180)
            if not in_lake(x, y, 15):
                spots.append((x, y))

        for x, y in spots:
            if rnd.random() > 0.86:
                continue
            if any(dist(x, y, p.x, p.y) < p.r + 6 and p.kind != "rock" for p in self.props):
                continue
            if rnd.random() < 0.09:
                kind = "shield" if rnd.random() < 0.5 else "medkit"
                self.loot.append(GroundItem(x, y, kind, None, rnd.uniform(0, 6.28)))
            else:
                wid = rnd.choice(list(WEAPONS))
                self.loot.append(GroundItem(x, y, "weapon", Weapon(wid, roll_rarity()), rnd.uniform(0, 6.28)))

        # building walls, precomputed for collisions and cover
        self.walls = []
        t, gap = 14, 54
        for b in self.buildings:
            sides = {}
            for side, pos in b.doors:
                sides.setdefault(side, []).append(pos)
            for side, horiz in (("top", True), ("bottom", True), ("left", False), ("right", False)):
                length = b.w if horiz else b.h
                c0 = b.x if horiz else b.y
                gaps = sorted((c0 + length * p - gap / 2, c0 + length * p + gap / 2)
                              for p in sides.get(side, []))
                spans, cursor = [], c0
                for g0, g1 in gaps:
                    if g0 > cursor:
                        spans.append((cursor, min(g0, c0 + length)))
                    cursor = max(cursor, g1)
                if cursor < c0 + length:
                    spans.append((cursor, c0 + length))
                for s0, s1 in spans:
                    if s1 - s0 < 6:
                        continue
                    if side == "top":
                        self.walls.append((s0, b.y, s1 - s0, t))
                    elif side == "bottom":
                        self.walls.append((s0, b.y + b.h - t, s1 - s0, t))
                    elif side == "left":
                        self.walls.append((b.x, s0, t, s1 - s0))
                    else:
                        self.walls.append((b.x + b.w - t, s0, t, s1 - s0))

        # static spatial index: walls and props bucketed by the build grid so that
        # line-of-sight / collision queries stay cheap with 30 actors
        self.wall_grid = {}
        for rect in self.walls:
            wx, wy, ww, wh = rect
            for gy in range(int(wy // CELL), int((wy + wh) // CELL) + 1):
                for gx in range(int(wx // CELL), int((wx + ww) // CELL) + 1):
                    self.wall_grid.setdefault((gx, gy), []).append(rect)
        self.prop_grid = {}
        for pr in self.props:
            self.prop_grid.setdefault((int(pr.x // CELL), int(pr.y // CELL)), []).append(pr)

    def _cells(self, x, y, radius):
        cx0 = int((x - radius) // CELL)
        cx1 = int((x + radius) // CELL)
        cy0 = int((y - radius) // CELL)
        cy1 = int((y + radius) // CELL)
        for cy in range(cy0, cy1 + 1):
            for cx in range(cx0, cx1 + 1):
                yield (cx, cy)

    def static_walls_near(self, x, y, radius):
        out = []
        for key in self._cells(x, y, radius):
            bucket = self.wall_grid.get(key)
            if bucket:
                out.extend(bucket)
        return out

    def props_near(self, x, y, radius):
        out = []
        for key in self._cells(x, y, radius):
            bucket = self.prop_grid.get(key)
            if bucket:
                out.extend(bucket)
        return out


# --------------------------------------------------------------------------
# Actors
# --------------------------------------------------------------------------
class Actor:
    def __init__(self, aid, x, y, is_bot, name, skin):
        self.id = aid
        self.x = x
        self.y = y
        self.r = 17.0
        self.vx = 0.0
        self.vy = 0.0
        self.angle = random.uniform(0, math.tau)
        self.hp = 100.0
        self.max_hp = 100.0
        self.shield = 50.0
        self.max_shield = 100.0
        self.alive = True
        self.mats = 120
        self.is_bot = is_bot
        self.name = name
        self.skin = skin
        self.weapon = None
        self.build_mode = False
        self.build_piece = "wall"
        self.ramp_rot = 0
        self.fire_cd = 0.0
        self.reload_t = 0.0
        self.reloading = False
        self.swing_cd = 0.0
        self.swing_t = 0.0
        self.picking = "weapon"
        self.kills = 0
        self.hurt_t = 0.0
        self.step_phase = random.uniform(0, 6.28)
        self.moving = False
        self.in_storm = False
        self.alert_t = 0.0
        self.stuck_t = 0.0
        # AI
        self.mode = "roam"
        self.target = (x, y)
        self.timer = random.uniform(1, 4)
        self.enemy = None
        self.seen_t = 0.0
        self.strafe_dir = random.choice((1, -1))
        self.strafe_t = random.uniform(0.6, 2)
        self.accuracy = random.uniform(0.55, 0.95)
        self.aggression = random.uniform(0.35, 1)
        self.react_t = random.uniform(0.45, 1.1)
        self.aim_error = 0.0
        self.aim_time = 0.0
        self.acquire_t = 0.0
        self.build_t = 0.0
        self.heal_t = 0.0
        self.loot_cd = 0.0
        self.loot_target = None
        self.last_pos = (x, y)

    @property
    def skin_main(self):
        return self.skin[0]


class BuildPiece:
    __slots__ = ("layer", "cx", "cy", "hp", "max_hp", "owner", "color", "born", "rot", "dead")

    def __init__(self, layer, cx, cy, owner, color, now):
        self.layer = layer
        self.cx = cx
        self.cy = cy
        self.hp = float(BUILD[layer]["hp"])
        self.max_hp = float(self.hp)
        self.owner = owner
        self.color = color
        self.born = now
        self.rot = 0
        self.dead = False


# --------------------------------------------------------------------------
# Game
# --------------------------------------------------------------------------
class Game:
    def __init__(self, seed=None):
        self.world = World(seed)
        self.state = "menu"
        self.time = 0.0
        self.players: list[Actor] = []
        self.player: Actor | None = None
        self.bullets: list[Bullet] = []
        self.particles: list[Particle] = []
        self.texts: list[FloatText] = []
        self.builds: dict[tuple[int, int, str], BuildPiece] = {}
        self.feed: list[list] = []
        self.alive_count = TOTAL_PLAYERS
        self.kills = 0
        self.result = None
        self.spectate_t = None
        self.shake = 0.0
        self.hit_marker = 0.0
        self.flash = 0.0
        self.storm = dict(x=MAP_W / 2, y=MAP_H / 2, r=2250.0, tx=MAP_W / 2, ty=MAP_H / 2,
                          tr=2250.0, sx=MAP_W / 2, sy=MAP_H / 2, sr=2250.0, phase=0,
                          state="wait", timer=STORM_PHASES[0]["wait"], duration=STORM_PHASES[0]["wait"],
                          dmg=0, shrink_t=0.0, shrink_dur=1.0)
        self.storm_tick = 0.0
        self.paused = False
        self.best = 0
        self.load_best()

    # ---------------------------------------------------------------- setup
    def load_best(self):
        try:
            with open(self.save_path(), "r", encoding="utf-8") as f:
                self.best = int(json.load(f).get("best_kills", 0))
        except Exception:
            self.best = 0

    def save_best(self):
        try:
            os.makedirs(os.path.dirname(self.save_path()), exist_ok=True)
            with open(self.save_path(), "w", encoding="utf-8") as f:
                json.dump({"best_kills": self.best}, f)
        except Exception:
            pass

    @staticmethod
    def save_path():
        base = os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local", "share")
        return os.path.join(base, "evrikshot", "save.json")

    def reset(self, seed=None):
        self.__init__(seed)

    def start(self):
        self.state = "playing"
        self.time = 0.0
        w = self.world
        zones = list(w.zones)
        pz = random.choice(zones)
        self.player = Actor(0, pz[0] + random.uniform(-40, 40), pz[1] + random.uniform(-40, 40),
                            False, "Ты", SKINS[0])
        self.player.weapon = Weapon("pistol", "common")
        self.players = [self.player]
        for i in range(1, TOTAL_PLAYERS):
            z = random.choice(zones)
            spread = z[2] * (2.6 if random.random() < 0.45 else 1.15)
            x = clamp(z[0] + random.uniform(-spread, spread), 120, MAP_W - 120)
            y = clamp(z[1] + random.uniform(-spread, spread), 120, MAP_H - 120)
            bot = Actor(i, x, y, True, SKIN_NAMES[i % len(SKIN_NAMES)], SKINS[i % len(SKINS)])
            bot.weapon = Weapon(random.choice(("pistol", "smg", "rifle", "shotgun", "rifle")),
                                random.choice(("common", "uncommon", "rare")))
            bot.target = (clamp(z[0] + random.uniform(-z[2], z[2]), 120, MAP_W - 120),
                          clamp(z[1] + random.uniform(-z[2], z[2]), 120, MAP_H - 120))
            self.players.append(bot)
        self.alive_count = len(self.players)
        self.push_feed("Битва начинается. Осталось 30 игроков", GOLD)

    def push_feed(self, text, color=WHITE):
        self.feed.insert(0, [text, color, self.time])
        del self.feed[5:]

    # ---------------------------------------------------------------- events
    def add_particles(self, x, y, count, color, speed=120, life=0.45, size=3.0,
                      angle=None, spread=0.6, drag=4.0, grav=0.0):
        for _ in range(count):
            a = (angle + random.uniform(-spread, spread)) if angle is not None else random.uniform(0, math.tau)
            sp = random.uniform(speed * 0.4, speed)
            lf = random.uniform(life * 0.5, life)
            self.particles.append(Particle(x, y, math.cos(a) * sp, math.sin(a) * sp,
                                           lf, lf, random.uniform(size * 0.6, size), color, drag, grav))
        if len(self.particles) > 900:
            del self.particles[:len(self.particles) - 900]

    def add_text(self, x, y, text, color=WHITE):
        self.texts.append(FloatText(x, y, text, color))

    # ---------------------------------------------------------------- combat
    def muzzle(self, a):
        w = a.weapon
        sx = 24 + (w.length if w else 20) * 0.55
        return a.x + math.cos(a.angle) * sx, a.y + math.sin(a.angle) * sx

    def shoot(self, a):
        w = a.weapon
        if not w or w.ammo <= 0:
            self.start_reload(a)
            return
        w.ammo -= 1
        a.fire_cd = w.fire_delay * (random.uniform(1.15, 1.7) if a.is_bot else 1.0)
        if w.auto and a.is_bot and random.random() < 0.22:
            a.fire_cd += random.uniform(0.35, 0.9)
        mx, my = self.muzzle(a)
        if a.is_bot:
            tgt = self._predict(a)
            d = dist(a.x, a.y, tgt[0], tgt[1]) if tgt else 300
            spread = w.spread * (2.1 - a.accuracy) * 1.5 * (0.6 + min(2.6, d / 300))
        else:
            spread = w.spread * 1.45 if a.moving else w.spread
        for _ in range(w.pellets):
            ang = a.angle + random.uniform(-spread, spread)
            dmg = w.damage * ((0.34 + a.accuracy * 0.22) if a.is_bot else 1.0)
            self.bullets.append(Bullet(mx, my, math.cos(ang) * w.speed, math.sin(ang) * w.speed,
                                       dmg, a.id, w.color, max_range=w.range,
                                       falloff=w.falloff, big=w.id == "sniper"))
        a.vx -= math.cos(a.angle) * w.kick * (18 if a.is_bot else 26)
        a.vy -= math.sin(a.angle) * w.kick * (18 if a.is_bot else 26)
        self.add_particles(mx, my, 3, (255, 240, 150), speed=150, life=0.12, size=2.5,
                           angle=a.angle, spread=0.4)
        self.shake = min(14, self.shake + (1.2 if a.is_bot else w.shake))
        if not a.is_bot:
            a.alert_t = 0.9
            for other in self.players:
                if other.alive and other.is_bot and other is not a:
                    if dist(a.x, a.y, other.x, other.y) < 520:
                        other.alert_t = 0.9
        if _sfx:
            _sfx.play(w.id, dist(a.x, a.y, self.player.x, self.player.y) if self.player else 0)

    def _predict(self, a):
        if not a.enemy or not a.enemy.alive:
            return None
        d = dist(a.x, a.y, a.enemy.x, a.enemy.y)
        w = a.weapon
        flight = d / w.speed if w else 0.2
        return a.enemy.x + a.enemy.vx * flight * 0.6, a.enemy.y + a.enemy.vy * flight * 0.6

    def start_reload(self, a):
        if not a.weapon or a.reloading or a.weapon.ammo >= a.weapon.mag:
            return
        a.reloading = True
        a.reload_t = a.weapon.reload

    def apply_damage(self, target, amount, from_id=None, kind="bullet", hx=None, hy=None):
        if not target.alive or amount <= 0:
            return
        dmg = amount
        if target.shield > 0:
            absorbed = min(target.shield, dmg)
            target.shield -= absorbed
            dmg -= absorbed
        if dmg > 0:
            target.hp -= dmg
        if kind in ("bullet", "storm", "melee"):
            target.hurt_t = 0.35
        if from_id == 0 and target is not self.player:
            self.hit_marker = 0.18
            self.add_text(hx or target.x, (hy or target.y) - 18, f"-{int(amount)}", GOLD)
        if target is self.player:
            self.flash = min(1.0, self.flash + (0.18 if kind == "storm" else 0.5))
            self.shake = min(16, self.shake + (1 if kind == "storm" else 4))
        if target.hp <= 0:
            self.eliminate(target, from_id)

    def eliminate(self, target, killer_id):
        if not target.alive:
            return
        target.alive = False
        target.hp = 0
        self.alive_count -= 1
        self.add_particles(target.x, target.y, 26, target.skin[0], speed=220, life=0.9, size=4, grav=120)
        self.add_particles(target.x, target.y, 14, GOLD, speed=160, life=0.7, size=3)
        if target.weapon:
            self.world.loot.append(GroundItem(target.x + random.uniform(-18, 18),
                                              target.y + random.uniform(-18, 18),
                                              "weapon", target.weapon.copy()))
        killer = next((p for p in self.players if p.id == killer_id), None)
        if killer and killer.id != target.id:
            killer.kills += 1
        if killer is self.player:
            self.kills += 1
            self.player.mats = min(999, self.player.mats + 120)
            self.add_text(target.x, target.y - 40, "УСТРАНЁН +120", GOLD)
            self.push_feed(f"Ты устранил {target.name}", GOLD)
        else:
            who = killer.name if killer else "Шторм"
            self.push_feed(f"{who} устранил {target.name}", VIOLET if not killer else (255, 141, 141))
        if target is self.player:
            self.spectate_t = 2.6

    # ---------------------------------------------------------------- build
    def cell_of(self, x, y):
        return clamp(int(x // CELL), 0, int(MAP_W // CELL) - 1), clamp(int(y // CELL), 0, int(MAP_H // CELL) - 1)

    def piece_at(self, cx, cy, layer):
        return self.builds.get((cx, cy, layer))

    def place(self, a, cx, cy, layer):
        if layer not in BUILD:
            return
        if self.piece_at(cx, cy, layer) or not (1 <= cx < MAP_W // CELL - 1 and 1 <= cy < MAP_H // CELL - 1):
            return
        if a.mats < BUILD[layer]["cost"]:
            return
        a.mats -= BUILD[layer]["cost"]
        color = (201, 138, 75) if a.is_bot else (224, 164, 88)
        piece = BuildPiece(layer, cx, cy, a.id, color, self.time)
        piece.rot = a.ramp_rot
        self.builds[(cx, cy, layer)] = piece
        self.add_particles(cx * CELL + CELL / 2, cy * CELL + CELL / 2, 8, (255, 208, 138),
                           speed=130, life=0.35, size=3, grav=120)
        if _sfx:
            _sfx.build()

    def damage_piece(self, piece, amount):
        piece.hp -= amount
        if piece.hp <= 0:
            piece.dead = True
            cx, cy, layer = piece.cx, piece.cy, piece.layer
            if self.builds.get((cx, cy, layer)) is piece:
                del self.builds[(cx, cy, layer)]
            return True
        return False

    def walls_near(self, x, y, radius):
        out = []
        min_cx = int((x - radius) // CELL)
        max_cx = int((x + radius) // CELL)
        min_cy = int((y - radius) // CELL)
        max_cy = int((y + radius) // CELL)
        for cy in range(min_cy, max_cy + 1):
            for cx in range(min_cx, max_cx + 1):
                p = self.builds.get((cx, cy, "wall"))
                if p and not p.dead:
                    out.append((cx * CELL, cy * CELL, CELL, CELL, p))
        return out

    # ---------------------------------------------------------------- physics
    def move_actor(self, a, dt, walls):
        px0, py0 = a.x, a.y
        a.x += a.vx * dt
        self.collide(a, walls)
        a.y += a.vy * dt
        self.collide(a, walls)
        a.x = clamp(a.x, 40, MAP_W - 40)
        a.y = clamp(a.y, 40, MAP_H - 40)

        cx, cy = self.cell_of(a.x, a.y)
        ramp = self.piece_at(cx, cy, "ramp")
        if ramp:
            dx, dy = ((1, 0), (0, 1), (-1, 0), (0, -1))[ramp.rot % 4]
            vlen = math.hypot(a.vx, a.vy) or 1
            if (a.vx * dx + a.vy * dy) / vlen > 0.2:
                a.x += a.vx * dt * 0.55
                a.y += a.vy * dt * 0.55

        speed = math.hypot(a.vx, a.vy)
        if speed > 30:
            moved = dist(a.x, a.y, px0, py0)
            if moved < speed * dt * 0.25:
                a.stuck_t += dt
                if a.stuck_t > 0.18:
                    side = 1 if a.id % 2 == 0 else -1
                    nx, ny = -a.vy / speed * side, a.vx / speed * side
                    a.x += nx * min(140, speed) * dt
                    a.y += ny * min(140, speed) * dt
                    self.collide(a, walls)
            else:
                a.stuck_t = 0
        else:
            a.stuck_t = 0
        a.step_phase += speed * dt * 0.06

    def collide(self, a, walls=None):
        for p in self.world.props_near(a.x, a.y, 70):
            if p.hp <= 0:
                continue
            d = dist(a.x, a.y, p.x, p.y)
            min_d = p.r * (0.55 if p.kind == "tree" else 0.9) + a.r * 0.7
            if d < min_d and d > 0.001:
                push = min_d - d
                a.x += (a.x - p.x) / d * push
                a.y += (a.y - p.y) / d * push
        for (wx, wy, ww, wh) in self.world.static_walls_near(a.x, a.y, a.r + 40):
            self._resolve_rect(a, wx, wy, ww, wh)
        for (wx, wy, ww, wh, _p) in self.walls_near(a.x, a.y, a.r + 8):
            self._resolve_rect(a, wx, wy, ww, wh)

    @staticmethod
    def _resolve_rect(a, rx, ry, rw, rh):
        nx = clamp(a.x, rx, rx + rw)
        ny = clamp(a.y, ry, ry + rh)
        dx, dy = a.x - nx, a.y - ny
        d2 = dx * dx + dy * dy
        if d2 >= a.r * a.r:
            return
        d = math.sqrt(d2)
        if d > 0.0001:
            push = a.r - d
            a.x += dx / d * push
            a.y += dy / d * push
        else:
            left, right = a.x - rx, rx + rw - a.x
            top, bottom = a.y - ry, ry + rh - a.y
            m = min(left, right, top, bottom)
            if m == left:
                a.x = rx - a.r
            elif m == right:
                a.x = rx + rw + a.r
            elif m == top:
                a.y = ry - a.r
            else:
                a.y = ry + rh + a.r

    def can_see(self, a, b):
        dx, dy = b.x - a.x, b.y - a.y
        length = math.hypot(dx, dy)
        if length < 1:
            return True
        nx, ny = dx / length, dy / length
        for (wx, wy, ww, wh) in self.world.static_walls_near(a.x, a.y, length + 30):
            if _ray_rect(a.x, a.y, nx, ny, wx, wy, ww, wh) < length:
                return False
        for (wx, wy, ww, wh, _p) in self.walls_near(a.x, a.y, length + 60):
            if _ray_rect(a.x, a.y, nx, ny, wx, wy, ww, wh) < length:
                return False
        for p in self.world.props_near(a.x, a.y, length + 40):
            if p.hp > 0 and p.r >= 15:
                if _ray_circle(a.x, a.y, nx, ny, p.x, p.y, p.r * 0.85) < length:
                    return False
        return True

    # ---------------------------------------------------------------- update
    def update(self, dt, inputs):
        if self.state != "playing":
            self.update_particles(dt)
            return
        self.time += dt
        self.flash = max(0.0, self.flash - dt * 3)
        self.hit_marker = max(0.0, self.hit_marker - dt)
        self.shake = max(0.0, self.shake - dt * 26)

        for a in self.players:
            if a.alert_t > 0:
                a.alert_t = max(0.0, a.alert_t - dt)

        self.update_storm(dt)
        self.update_player(dt, inputs)
        self.update_bots(dt)
        self.update_bullets(dt)
        self.update_particles(dt)
        self.update_loot(dt)
        self.check_end(dt)

    def update_storm(self, dt):
        s = self.storm
        cfg = STORM_PHASES[min(s["phase"], len(STORM_PHASES) - 1)]
        s["timer"] -= dt
        if s["state"] == "wait" and s["timer"] <= 0:
            s["tr"] = cfg["radius"]
            max_off = max(0.0, s["r"] - s["tr"]) * 0.62
            a = random.uniform(0, math.tau)
            d = random.random() * max_off
            s["tx"] = clamp(s["x"] + math.cos(a) * d, s["tr"] + 40, MAP_W - s["tr"] - 40)
            s["ty"] = clamp(s["y"] + math.sin(a) * d, s["tr"] + 40, MAP_H - s["tr"] - 40)
            s["sx"], s["sy"], s["sr"] = s["x"], s["y"], s["r"]
            s["state"] = "shrink"
            s["shrink_dur"] = cfg["shrink"]
            s["shrink_t"] = 0.0
            s["dmg"] = cfg["dmg"]
            self.push_feed("Шторм сжимается", VIOLET)
        elif s["state"] == "shrink":
            s["shrink_t"] += dt
            k = clamp(s["shrink_t"] / s["shrink_dur"], 0, 1)
            e = k * k * (3 - 2 * k)
            s["x"] = lerp(s["sx"], s["tx"], e)
            s["y"] = lerp(s["sy"], s["ty"], e)
            s["r"] = lerp(s["sr"], s["tr"], e)
            s["timer"] = max(0.0, s["shrink_dur"] - s["shrink_t"])
            if k >= 1:
                s["phase"] = min(s["phase"] + 1, len(STORM_PHASES) - 1)
                s["state"] = "wait"
                s["timer"] = STORM_PHASES[s["phase"]]["wait"]

        self.storm_tick += dt
        if self.storm_tick >= 0.5:
            self.storm_tick = 0.0
            for a in self.players:
                if not a.alive:
                    continue
                a.in_storm = dist(a.x, a.y, s["x"], s["y"]) > s["r"]
                if a.in_storm and s["dmg"] > 0:
                    self.apply_damage(a, s["dmg"] * 0.5, None, "storm")

    def update_player(self, dt, inp):
        p = self.player
        if not p or not p.alive:
            return
        dx, dy = inp["move"]
        length = math.hypot(dx, dy)
        if length > 0:
            dx, dy = dx / length, dy / length
        sprint = inp["sprint"]
        speed = (320 if sprint else 235) * (0.92 if p.build_mode else 1)
        accel = 16 if sprint else 12
        p.vx = damp(p.vx, dx * speed, accel, dt)
        p.vy = damp(p.vy, dy * speed, accel, dt)
        p.moving = length > 0
        p.angle = angle_lerp(p.angle, inp["aim"], 22 * dt)
        self.move_actor(p, dt, self.world.walls)

        p.fire_cd -= dt
        p.swing_cd -= dt
        p.swing_t = max(0.0, p.swing_t - dt * 3)
        if p.reloading:
            p.reload_t -= dt
            if p.reload_t <= 0:
                p.reloading = False
                p.weapon.ammo = p.weapon.mag

        if inp["build_toggle"]:
            p.build_mode = not p.build_mode
        if inp["pickaxe"]:
            p.build_mode = False
            p.picking = "pickaxe"
        if inp["gun"]:
            p.build_mode = False
            p.picking = "weapon"
        if inp["piece"]:
            p.build_piece = inp["piece"]
        if inp["reload"]:
            self.start_reload(p)
        if inp["pickup"]:
            self.try_pickup(p)

        if p.build_mode:
            ang = p.angle
            cx, cy = self.cell_of(p.x + math.cos(ang) * 110, p.y + math.sin(ang) * 110)
            self.ghost = (cx, cy)
            if inp["place"]:
                self.place(p, cx, cy, p.build_piece)
                inp["place"] = False
            if inp["rotate"] and p.build_piece == "ramp" and p.swing_cd <= 0:
                p.ramp_rot = (p.ramp_rot + 1) % 4
                p.swing_cd = 0.2
            inp["rotate"] = False
        else:
            self.ghost = None
            if p.picking == "weapon":
                if inp["fire"] and p.fire_cd <= 0 and not p.reloading:
                    self.shoot(p)
                if inp["fire"] and p.weapon.ammo <= 0:
                    self.start_reload(p)
            else:
                if inp["fire"] and p.swing_cd <= 0:
                    self.swing(p)
            if inp["rotate"] and p.swing_cd <= 0:
                self.swing(p)
                inp["rotate"] = False

    def swing(self, a):
        a.swing_cd = 0.42
        a.swing_t = 1.0
        reach = 86
        # enemies first
        victim, best = None, 1e9
        for other in self.players:
            if other is a or not other.alive:
                continue
            d = dist(a.x, a.y, other.x, other.y)
            if d < reach + 10 and d < best:
                victim, best = other, d
        if victim:
            self.apply_damage(victim, 24, a.id, "melee", victim.x, victim.y)
            self.add_particles(victim.x, victim.y, 8, (255, 217, 160), speed=140, life=0.3,
                               angle=a.angle, spread=0.9)
            self.shake = min(10, self.shake + 3)
            return
        # builds
        piece, best = None, 1e9
        for piece_ in list(self.builds.values()):
            if piece_.dead:
                continue
            cx, cy = piece_.cx * CELL + CELL / 2, piece_.cy * CELL + CELL / 2
            d = dist(a.x, a.y, cx, cy)
            if d < reach and d < best:
                piece, best = piece_, d
        if piece:
            broken = self.damage_piece(piece, 50)
            self.add_particles(piece.cx * CELL + CELL / 2, piece.cy * CELL + CELL / 2,
                               14 if broken else 6, piece.color, speed=180 if broken else 120,
                               life=0.6 if broken else 0.4, size=4 if broken else 3, grav=260)
            return
        # props
        for pr in self.world.props:
            if pr.hp <= 0:
                continue
            if dist(a.x, a.y, pr.x, pr.y) < pr.r + 46:
                pr.hp -= 34
                wood = random.randint(12, 22)
                a.mats = min(999, a.mats + wood)
                self.add_text(a.x, a.y - 30, f"+{wood}", GOLD)
                self.add_particles(pr.x, pr.y, 7, (122, 196, 127) if pr.kind == "tree" else (170, 178, 186),
                                   speed=150, life=0.45, size=3, grav=300)
                return

    def try_pickup(self, a):
        for c in self.world.chests:
            if not c.opened and dist(a.x, a.y, c.x, c.y) < 64:
                c.opened = True
                self.add_particles(c.x, c.y, 18, GOLD, speed=180, life=0.7, size=3, grav=-40)
                drops = [(c.x + math.cos(i * 1.7) * 34, c.y + math.sin(i * 1.7) * 34)
                         for i in range(2)]
                self.world.loot.append(GroundItem(drops[0][0], drops[0][1], "weapon",
                                                  Weapon(random.choice(list(WEAPONS)), roll_rarity(True))))
                self.world.loot.append(GroundItem(drops[1][0], drops[1][1],
                                                  "shield" if random.random() < 0.6 else "medkit"))
                self.add_text(c.x, c.y - 40, "Сундук открыт!", GOLD)
                return
        nearest, best = None, 62 * 62
        for item in self.world.loot:
            if item.taken:
                continue
            d2 = (item.x - a.x) ** 2 + (item.y - a.y) ** 2
            if d2 < best:
                nearest, best = item, d2
        if nearest:
            self.pickup(a, nearest)
        else:
            self.add_text(a.x, a.y - 44, "Нечего подобрать", MUTED)

    def pickup(self, a, item):
        if item.kind == "weapon":
            if a.is_bot and item.weapon.score() <= (a.weapon.score() if a.weapon else 0):
                return False
            old = a.weapon
            a.weapon = item.weapon
            item.taken = True
            a.reloading = False
            if old:
                self.world.loot.append(GroundItem(a.x + random.uniform(-20, 20),
                                                  a.y + random.uniform(-10, 24), "weapon", old))
            if not a.is_bot:
                self.add_text(a.x, a.y - 36, a.weapon.name, a.weapon.color)
            return True
        if item.kind == "shield":
            if a.shield >= a.max_shield:
                return False
            a.shield = min(a.max_shield, a.shield + 25)
        else:
            if a.hp >= a.max_hp:
                return False
            a.hp = min(a.max_hp, a.hp + 50)
        item.taken = True
        if not a.is_bot:
            self.add_text(a.x, a.y - 36, "+25 щит" if item.kind == "shield" else "+50 HP",
                          BLUE if item.kind == "shield" else GREEN)
        return True

    def update_loot(self, dt):
        self.world.loot = [l for l in self.world.loot if not l.taken]
        for l in self.world.loot:
            l.bob += dt * 2.2
        for b in self.players:
            if not b.is_bot or not b.alive:
                continue
            if b.loot_cd > 0:
                b.loot_cd -= dt
                continue
            for item in self.world.loot:
                if not item.taken and dist(b.x, b.y, item.x, item.y) < 46:
                    b.loot_cd = 1.4 if self.pickup(b, item) else 3.0
                    break

    def update_bullets(self, dt):
        survivors = []
        for b in self.bullets:
            steps = 2
            for _ in range(steps):
                if b.dead:
                    break
                x0, y0 = b.x, b.y
                b.x += b.vx * dt / steps
                b.y += b.vy * dt / steps
                b.travel += math.hypot(b.vx, b.vy) * dt / steps
                if b.travel > b.max_range:
                    b.dead = True
                    break
                if self.segment_hit(b, x0, y0):
                    b.dead = True
                    break
            if not b.dead:
                survivors.append(b)
        self.bullets = survivors

    def segment_hit(self, b, x0, y0):
        dx, dy = b.x - x0, b.y - y0
        length = math.hypot(dx, dy)
        if length < 1e-5:
            return False
        nx, ny = dx / length, dy / length
        closest, piece = 1e9, None
        for (wx, wy, ww, wh, p) in self.walls_near(x0, y0, length + 80):
            t = _ray_rect(x0, y0, nx, ny, wx, wy, ww, wh)
            if t <= length and t < closest:
                closest, piece = t, p
        for (wx, wy, ww, wh) in self.world.static_walls_near(x0, y0, length + 30):
            t = _ray_rect(x0, y0, nx, ny, wx, wy, ww, wh)
            if t <= length and t < closest:
                closest, piece = t, None
        prop = None
        for pr in self.world.props_near(x0, y0, length + 40):
            if pr.hp <= 0:
                continue
            t = _ray_circle(x0, y0, nx, ny, pr.x, pr.y, pr.r * (0.5 if pr.kind == "tree" else 1.0))
            if t <= length and t < closest:
                closest, piece, prop = t, None, pr
        hit_actor, hit_t = None, 1e9
        for a in self.players:
            if not a.alive or a.id == b.owner:
                continue
            t = _ray_circle(x0, y0, nx, ny, a.x, a.y, a.r)
            if t <= length and t < hit_t:
                hit_actor, hit_t = a, t
        if hit_actor and hit_t <= closest:
            hx, hy = x0 + nx * hit_t, y0 + ny * hit_t
            frac = clamp(b.travel / b.max_range, 0, 1)
            self.apply_damage(hit_actor, b.damage * (1 - b.falloff * frac * 0.75), b.owner, "bullet", hx, hy)
            self.add_particles(hx, hy, 6, (255, 138, 128), speed=150, life=0.3, size=2.4,
                               angle=math.atan2(-ny, -nx), spread=0.9)
            return True
        if closest < 1e9:
            hx, hy = x0 + nx * closest, y0 + ny * closest
            if piece:
                self.damage_piece(piece, b.damage * 0.85)
                color = piece.color
            elif prop:
                prop.hp -= b.damage
                color = (122, 196, 127) if prop.kind == "tree" else (170, 178, 186)
            else:
                color = (214, 203, 179)
            self.add_particles(hx, hy, 4, color, speed=90, life=0.3, size=2.4,
                               angle=math.atan2(-ny, -nx), spread=0.8)
            return True
        return False

    def update_bots(self, dt):
        s = self.storm
        for b in self.players:
            if not b.is_bot or not b.alive:
                continue
            enemy = None
            best = 620 * 620
            for other in self.players:
                if other is b or not other.alive:
                    continue
                d2 = (other.x - b.x) ** 2 + (other.y - b.y) ** 2
                if d2 >= best:
                    continue
                alerted = other.alert_t > 0 and d2 < (620 * 1.5) ** 2
                if not alerted and not self.can_see(b, other):
                    continue
                best, enemy = d2, other
            if enemy:
                if b.enemy is not enemy:
                    b.acquire_t = random.uniform(0.5, 1.6)
                b.acquire_t = max(0.0, b.acquire_t - dt)
                b.enemy = enemy
                b.seen_t = 0.0
                b.mode = "fight"
            else:
                b.seen_t += dt
                if b.seen_t > 1.4:
                    b.enemy = None
                    if b.mode == "fight":
                        b.mode = "roam"

            if self.alive_count <= 6 and b.mode != "fight":
                nearest, nd = None, 1e18
                for other in self.players:
                    if other is b or not other.alive:
                        continue
                    d2 = (other.x - b.x) ** 2 + (other.y - b.y) ** 2
                    if d2 < nd:
                        nd, nearest = d2, other
                if nearest:
                    b.mode = "hunt"
                    b.target = (nearest.x, nearest.y)

            d_to_storm = dist(b.x, b.y, s["x"], s["y"])
            if d_to_storm > s["r"] * 0.8:
                b.mode = "storm"
                b.target = (s["x"] + random.uniform(-s["r"] * 0.25, s["r"] * 0.25),
                            s["y"] + random.uniform(-s["r"] * 0.25, s["r"] * 0.25))
            elif b.mode == "storm" and d_to_storm < s["r"] * 0.5:
                b.mode = "roam"
            if s["r"] < 380:
                b.mode = "roam"
                b.target = (s["x"] + random.uniform(-s["r"] * 0.3, s["r"] * 0.3),
                            s["y"] + random.uniform(-s["r"] * 0.3, s["r"] * 0.3))

            mx = my = 0.0
            speed = 200.0
            if b.mode == "fight" and b.enemy and b.enemy.alive:
                e = b.enemy
                d = dist(b.x, b.y, e.x, e.y)
                ang = math.atan2(e.y - b.y, e.x - b.x)
                w = b.weapon
                ideal = 110 if (w and w.id == "shotgun") else 620 if (w and w.id == "sniper") \
                    else 150 if (w and w.id == "smg") else 330
                toward = 1 if d > ideal + 30 else -1 if d < ideal - 50 else 0
                b.strafe_t -= dt
                if b.strafe_t <= 0:
                    b.strafe_t = random.uniform(0.7, 1.9)
                    b.strafe_dir *= -1
                strafe = math.sin(self.time * 2 + b.id) * 0.9 * b.aggression
                move_ang = math.atan2(math.sin(ang) * toward + math.sin(ang + math.pi / 2) * strafe,
                                      math.cos(ang) * toward + math.cos(ang + math.pi / 2) * strafe)
                if toward:
                    move_ang = self.steer(move_ang, b, 70)
                mx, my = math.cos(move_ang), math.sin(move_ang)
                b.aim_error = damp(b.aim_error, random.uniform(-0.09, 0.09) * (1.4 - b.accuracy), 5, dt)
                tgt = self._predict(b)
                aim_at = math.atan2(tgt[1] - b.y, tgt[0] - b.x) if tgt else ang
                aim_off = (1 - b.accuracy) * 0.55 * math.sin(self.time * 2.3 + b.id * 1.7)
                b.angle = angle_lerp(b.angle, aim_at + b.aim_error + aim_off, (3 + b.accuracy * 6) * dt)
                sees = d < (w.range if w else 500) and self.can_see(b, e)
                b.aim_time = b.aim_time + dt if sees else 0.0
                if sees and b.aim_time > b.react_t and b.acquire_t <= 0:
                    b.fire_cd -= dt
                    if b.fire_cd <= 0 and not b.reloading:
                        if w and w.ammo > 0:
                            self.shoot(b)
                        else:
                            self.start_reload(b)
                    b.build_t -= dt
                    if b.hp < 62 and b.mats >= 10 and b.build_t <= 0 and random.random() < dt * 0.8 * b.aggression:
                        cx, cy = self.cell_of(b.x + math.cos(ang) * 40, b.y + math.sin(ang) * 40)
                        if not self.piece_at(cx, cy, "wall"):
                            self.place(b, cx, cy, "wall")
                            b.build_t = random.uniform(5, 9)
            else:
                if b.hp < 42 and self.time - b.heal_t > 8:
                    b.heal_t = self.time
                    b.hp = min(b.max_hp, b.hp + 22)
                    self.add_particles(b.x, b.y, 8, GREEN, speed=80, life=0.5, size=3)
                if b.loot_target is None or b.loot_target.taken:
                    b.loot_target = None
                    if b.weapon is None or b.weapon.id == "pistol" or b.weapon.rarity == "common":
                        best_item, bd = None, 520 ** 2
                        for item in self.world.loot:
                            if item.taken or item.kind != "weapon":
                                continue
                            d2 = (item.x - b.x) ** 2 + (item.y - b.y) ** 2
                            if d2 < bd and item.weapon.score() > (b.weapon.score() if b.weapon else 0) * 1.02:
                                bd, best_item = d2, item
                        b.loot_target = best_item
                t = b.loot_target or b.target
                d = dist(b.x, b.y, t.x if hasattr(t, "x") else t[0], t.y if hasattr(t, "y") else t[1])
                if d < 60 and b.loot_target:
                    b.loot_target = None
                elif d < 60:
                    b.timer -= dt
                    if b.timer <= 0:
                        b.timer = random.uniform(2, 6)
                        off = s["r"] * 0.6
                        b.target = (clamp(s["x"] + random.uniform(-off, off), 120, MAP_W - 120),
                                    clamp(s["y"] + random.uniform(-off, off), 120, MAP_H - 120))
                else:
                    tx, ty = (t.x, t.y) if hasattr(t, "x") else t
                    raw = math.atan2(ty - b.y, tx - b.x)
                    ang = self.steer(raw, b, 80)
                    mx, my = math.cos(ang), math.sin(ang)
                    b.angle = angle_lerp(b.angle, raw, 5 * dt)
                speed = 305 if b.mode == "storm" else 285 if b.mode == "hunt" else 190
                if b.weapon and b.weapon.ammo < b.weapon.mag * 0.2:
                    self.start_reload(b)
            if b.reloading:
                b.reload_t -= dt
                if b.reload_t <= 0:
                    b.reloading = False
                    if b.weapon:
                        b.weapon.ammo = b.weapon.mag

            for other in self.players:
                if other is b or not other.alive:
                    continue
                d = dist(b.x, b.y, other.x, other.y)
                if d < 44 and d > 0.01:
                    mx += (b.x - other.x) / d * 0.7
                    my += (b.y - other.y) / d * 0.7
            ml = math.hypot(mx, my)
            if ml > 1:
                mx, my = mx / ml, my / ml
            b.vx = damp(b.vx, mx * speed, 10, dt)
            b.vy = damp(b.vy, my * speed, 10, dt)
            b.moving = ml > 0.1
            self.move_actor(b, dt, self.world.walls)
            b.stuck_timer = getattr(b, "stuck_timer", 0.0) + dt
            if b.stuck_timer > 1.2:
                moved = dist(b.x, b.y, b.last_pos[0], b.last_pos[1])
                if ml > 0.2 and moved < 12 and b.mode != "fight":
                    b.target = (clamp(s["x"] + random.uniform(-1, 1) * s["r"] * 0.5, 120, MAP_W - 120),
                                clamp(s["y"] + random.uniform(-1, 1) * s["r"] * 0.5, 120, MAP_H - 120))
                    b.timer = random.uniform(1, 3)
                b.last_pos = (b.x, b.y)
                b.stuck_timer = 0.0

    def free_ahead(self, a, angle, length):
        dx, dy = math.cos(angle), math.sin(angle)
        ex, ey = a.x + dx * length, a.y + dy * length
        for (wx, wy, ww, wh) in self.world.static_walls_near(a.x, a.y, length + 30):
            if _seg_rect(a.x, a.y, ex, ey, wx, wy, ww, wh):
                return False
        steps = int(length // CELL) + 1
        for i in range(1, steps + 1):
            cx, cy = self.cell_of(a.x + dx * CELL * i, a.y + dy * CELL * i)
            if self.piece_at(cx, cy, "wall"):
                return False
        return True

    def steer(self, raw, a, length):
        if self.free_ahead(a, raw, length):
            return raw
        for off in (0.5, -0.5, 1.0, -1.0, 1.5, -1.5, 2.1, -2.1, 2.8, -2.8):
            if self.free_ahead(a, raw + off, length):
                return raw + off
        return raw + math.pi

    def update_particles(self, dt):
        alive = []
        for p in self.particles:
            p.life -= dt
            if p.life <= 0:
                continue
            f = math.exp(-p.drag * dt)
            p.vx *= f
            p.vy *= f
            p.vy += p.grav * dt
            p.x += p.vx * dt
            p.y += p.vy * dt
            alive.append(p)
        self.particles = alive
        for t in self.texts:
            t.life -= dt
            t.y -= 46 * dt
        self.texts = [t for t in self.texts if t.life > 0]

    def check_end(self, dt):
        if self.state != "playing":
            return
        if self.player.alive and self.alive_count == 1:
            self.state = "won"
            self.result = (1, self.kills, self.time)
            if self.kills > self.best:
                self.best = self.kills
                self.save_best()
            if _sfx:
                _sfx.win()
            return
        if not self.player.alive:
            if self.spectate_t is None:
                self.spectate_t = 2.6
            self.spectate_t -= dt
            if self.spectate_t <= 0:
                self.state = "dead"
                place = self.alive_count + 1
                self.result = (place, self.kills, self.time)
                if self.kills > self.best:
                    self.best = self.kills
                    self.save_best()
                if _sfx:
                    _sfx.lose()


def _ray_rect(ox, oy, dx, dy, rx, ry, rw, rh):
    tmin, tmax = 0.0, float("inf")
    if abs(dx) < 1e-8:
        if ox < rx or ox > rx + rw:
            return float("inf")
    else:
        t1, t2 = (rx - ox) / dx, (rx + rw - ox) / dx
        if t1 > t2:
            t1, t2 = t2, t1
        tmin, tmax = max(tmin, t1), min(tmax, t2)
        if tmin > tmax:
            return float("inf")
    if abs(dy) < 1e-8:
        if oy < ry or oy > ry + rh:
            return float("inf")
    else:
        t1, t2 = (ry - oy) / dy, (ry + rh - oy) / dy
        if t1 > t2:
            t1, t2 = t2, t1
        tmin, tmax = max(tmin, t1), min(tmax, t2)
        if tmin > tmax:
            return float("inf")
    return tmin


def _ray_circle(ox, oy, dx, dy, cx, cy, r):
    fx, fy = ox - cx, oy - cy
    b = fx * dx + fy * dy
    c = fx * fx + fy * fy - r * r
    if c > 0 and b > 0:
        return float("inf")
    disc = b * b - c
    if disc < 0:
        return float("inf")
    t = -b - math.sqrt(disc)
    return 0.0 if t < 0 else t


def _seg_rect(x1, y1, x2, y2, rx, ry, rw, rh):
    dx, dy = x2 - x1, y2 - y1
    length = math.hypot(dx, dy)
    if length < 0.001:
        return rx <= x1 <= rx + rw and ry <= y1 <= ry + rh
    t = _ray_rect(x1, y1, dx / length, dy / length, rx, ry, rw, rh)
    return t <= length


# --------------------------------------------------------------------------
# Audio
# --------------------------------------------------------------------------
class Sfx:
    """Tiny synthesised effects; silently no-ops when there is no audio device."""

    def __init__(self):
        self.enabled = False
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init(frequency=22050, size=-16, channels=1, buffer=512)
            self.enabled = pygame.mixer.get_init() is not None
        except Exception:
            self.enabled = False
        self.sounds = {}
        if self.enabled:
            for name, fn in (("pistol", self._shot), ("smg", self._shot), ("rifle", self._shot),
                             ("shotgun", self._shot), ("sniper", self._shot)):
                self.sounds[name] = fn(0.09 if name != "shotgun" else 0.22)
            self.sounds["build"] = self._tone(220, 150, 0.1)
            self.sounds["lose"] = self._tone(300, 90, 0.5)
            self.sounds["win"] = self._arp([523, 659, 784, 1046])

    def _tone(self, f0, f1, dur, volume=0.25):
        import array
        rate = 22050
        n = int(rate * dur)
        data = array.array("h")
        for i in range(n):
            t = i / rate
            k = t / dur
            f = f0 + (f1 - f0) * k
            env = max(0.0, 1.0 - k) ** 2
            data.append(int(32767 * volume * env * math.sin(2 * math.pi * f * t)))
        return pygame.mixer.Sound(buffer=data.tobytes())

    def build(self):
        self.play("build")

    def lose(self):
        self.play("lose")

    def win(self):
        self.play("win")

    def _shot(self, dur):
        import array
        rate = 22050
        n = int(rate * dur)
        data = array.array("h")
        for i in range(n):
            k = i / n
            env = max(0.0, 1.0 - k) ** 3
            noise = random.uniform(-1, 1)
            data.append(int(32767 * 0.28 * env * noise))
        return pygame.mixer.Sound(buffer=data.tobytes())

    def _arp(self, notes):
        import array
        rate = 22050
        dur = 0.18
        n = int(rate * dur)
        data = array.array("h")
        for f in notes:
            for i in range(n):
                t = i / rate
                env = max(0.0, 1.0 - i / n) ** 2
                data.append(int(32767 * 0.22 * env * math.sin(2 * math.pi * f * t)))
        return pygame.mixer.Sound(buffer=data.tobytes())

    def play(self, name, distance=0.0):
        if not self.enabled:
            return
        s = self.sounds.get(name)
        if not s:
            return
        vol = clamp(1.0 - distance / 1400.0, 0.0, 1.0)
        if vol <= 0.02:
            return
        s.set_volume(vol * 0.9)
        s.play()


_sfx: Sfx | None = None


# --------------------------------------------------------------------------
# Input & presentation
# --------------------------------------------------------------------------
class Input:
    def __init__(self):
        self.move = [0.0, 0.0]
        self.sprint = False
        self.aim = 0.0
        self.fire = False
        self.rotate = False
        self.build_toggle = False
        self.pickaxe = False
        self.gun = False
        self.piece = None
        self.reload = False
        self.pickup = False
        self.place = False

    def read(self, game, mouse_world):
        keys = pygame.key.get_pressed()
        mx = (keys[pygame.K_d] or keys[pygame.K_RIGHT]) - (keys[pygame.K_a] or keys[pygame.K_LEFT])
        my = (keys[pygame.K_s] or keys[pygame.K_DOWN]) - (keys[pygame.K_w] or keys[pygame.K_UP])
        self.move = [float(mx), float(my)]
        self.sprint = keys[pygame.K_LSHIFT] or keys[pygame.K_RSHIFT]
        p = game.player
        self.aim = math.atan2(mouse_world[1] - p.y, mouse_world[0] - p.x) if p else 0.0
        self.fire = pygame.mouse.get_pressed()[0]
        self.rotate = pygame.mouse.get_pressed()[2]

    def take_press(self, event):
        if event.type != pygame.KEYDOWN:
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                self.place = True
            return
        k = event.key
        if k == pygame.K_b:
            self.build_toggle = True
        elif k == pygame.K_1:
            self.pickaxe = True
        elif k == pygame.K_2:
            self.gun = True
        elif k == pygame.K_q:
            self.piece = "wall"
        elif k == pygame.K_e:
            self.piece = "floor"
        elif k == pygame.K_c:
            self.piece = "ramp"
        elif k == pygame.K_r:
            self.reload = True
        elif k == pygame.K_f:
            self.pickup = True

    def consume(self):
        self.build_toggle = self.pickaxe = self.gun = False
        self.reload = self.pickup = False
        self.piece = None
        self.place = False


class Camera:
    def __init__(self):
        self.x = MAP_W / 2
        self.y = MAP_H / 2

    def follow(self, target, dt, shake=0.0):
        ax = target.x + math.cos(target.angle) * 55
        ay = target.y + math.sin(target.angle) * 55
        self.x = damp(self.x, ax, 8, dt)
        self.y = damp(self.y, ay, 8, dt)
        if shake:
            self.x += random.uniform(-shake, shake)
            self.y += random.uniform(-shake, shake)

    def to_screen(self, wx, wy):
        return wx - self.x + WIDTH / 2, wy - self.y + HEIGHT / 2


class Fonts:
    def __init__(self):
        self.big = pygame.font.SysFont("dejavusans", 54, bold=True)
        self.title = pygame.font.SysFont("dejavusans", 34, bold=True)
        self.mid = pygame.font.SysFont("dejavusans", 20, bold=True)
        self.small = pygame.font.SysFont("dejavusans", 15, bold=True)
        self.tiny = pygame.font.SysFont("dejavusans", 12, bold=True)


class View:
    def __init__(self, screen):
        self.screen = screen
        self.fonts = Fonts()
        self._world = None
        self.ground = None
        self.clock = pygame.time.Clock()

    def _render_ground(self):
        """Pre-render the map background once (grass, lakes, roads, buildings)."""
        world = self.world_for
        surf = pygame.Surface((MAP_W, MAP_H))
        surf.fill((118, 186, 102))
        rnd = random.Random(world.seed)
        for _ in range(9000):
            x, y = rnd.randrange(MAP_W), rnd.randrange(MAP_H)
            c = (58, 104, 56) if rnd.random() < 0.5 else (168, 214, 138)
            pygame.draw.line(surf, c, (x, y), (x, y - rnd.randint(2, 5)))
        for zx, zy, zr, _ in world.zones:
            glow = pygame.Surface((zr * 2, zr * 2), pygame.SRCALPHA)
            pygame.draw.circle(glow, (150, 210, 140, 46), (zr, zr), zr)
            surf.blit(glow, (zx - zr, zy - zr))
        for lx, ly, lr in world.lakes:
            pygame.draw.circle(surf, (203, 189, 147), (lx, ly), lr + 6)
            pygame.draw.circle(surf, (58, 144, 189), (lx, ly), lr)
            pygame.draw.circle(surf, (99, 179, 214), (lx, ly), lr, 4)
        for b in world.buildings:
            pygame.draw.rect(surf, (215, 201, 177), (b.x, b.y, b.w, b.h))
            pygame.draw.rect(surf, (160, 140, 108), (b.x, b.y, b.w, b.h), 2)
        return surf

    @property
    def world_for(self):
        return self._world

    def bind(self, game):
        self._world = game.world
        self.ground = self._render_ground()

    # ---------------------------------------------------------------- draw
    def draw(self, game, cam, mouse_screen):
        screen = self.screen
        screen.fill((26, 52, 33))
        ox, oy = cam.to_screen(0, 0)
        screen.blit(self.ground, (ox, oy))
        self.draw_storm(game, cam)
        self.draw_loot(game, cam)
        self.draw_builds(game, cam, under=True)
        self.draw_props(game, cam, max_y=game.player.y if game.player else MAP_H)
        self.draw_buildings(game, cam)
        self.draw_builds(game, cam, under=False)
        if game.player and game.player.alive and game.player.build_mode:
            self.draw_ghost(game, cam)
        self.draw_actors(game, cam)
        self.draw_bullets(game, cam)
        self.draw_particles(game, cam)
        self.draw_texts(game, cam)
        self.draw_hud(game, mouse_screen)

    def draw_storm(self, game, cam):
        s = game.storm
        cx, cy = cam.to_screen(s["x"], s["y"])
        overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        overlay.fill((112, 70, 205, 78))
        pygame.draw.circle(overlay, (0, 0, 0, 0), (int(cx), int(cy)), int(s["r"]))
        self.screen.blit(overlay, (0, 0))
        pygame.draw.circle(self.screen, (170, 120, 255), (int(cx), int(cy)), int(s["r"]), 6)
        tx, ty = cam.to_screen(s["tx"], s["ty"])
        pygame.draw.circle(self.screen, (235, 225, 255), (int(tx), int(ty)), int(s["tr"]), 2)

    def draw_loot(self, game, cam):
        for item in game.world.loot:
            if item.taken:
                continue
            sx, sy = cam.to_screen(item.x, item.y + math.sin(item.bob) * 2.5)
            if not (-30 < sx < WIDTH + 30 and -30 < sy < HEIGHT + 30):
                continue
            if item.weapon:
                col = item.weapon.color
                pygame.draw.circle(self.screen, shade(col, -0.55), (int(sx), int(sy)), 14, 2)
                pygame.draw.rect(self.screen, col, (int(sx) - 12, int(sy) - 3, 24, 6), border_radius=3)
                self.fonts.tiny_badge(self.screen, item.weapon.short, int(sx), int(sy) + 20, col)
            else:
                col = item.color
                pygame.draw.circle(self.screen, col, (int(sx), int(sy)), 9)
                pygame.draw.circle(self.screen, WHITE, (int(sx), int(sy)), 9, 2)
        for c in game.world.chests:
            sx, sy = cam.to_screen(c.x, c.y)
            if not (-40 < sx < WIDTH + 40 and -40 < sy < HEIGHT + 40):
                continue
            col = (139, 90, 43) if not c.opened else (107, 71, 34)
            pygame.draw.rect(self.screen, col, (int(sx) - 17, int(sy) - 12, 34, 24), border_radius=4)
            pygame.draw.rect(self.screen, (242, 193, 78), (int(sx) - 17, int(sy) - 4, 34, 4))
            if not c.opened:
                self.fonts.tiny_badge(self.screen, "F", int(sx), int(sy) - 26, GOLD)

    def draw_builds(self, game, cam, under):
        layer = "floor" if under else "wall"
        for p in list(game.builds.values()):
            if p.dead or p.layer != layer:
                continue
            sx, sy = cam.to_screen(p.cx * CELL, p.cy * CELL)
            if not (-CELL < sx < WIDTH + CELL and -CELL < sy < HEIGHT + CELL):
                continue
            base = p.color
            if p.layer == "floor":
                pygame.draw.rect(self.screen, shade(base, -0.12), (sx + 2, sy + 2, CELL - 4, CELL - 4),
                                 border_radius=5)
                pygame.draw.rect(self.screen, shade(base, -0.35), (sx + 2, sy + 2, CELL - 4, CELL - 4), 2,
                                 border_radius=5)
            else:
                surf = pygame.Surface((CELL, CELL), pygame.SRCALPHA)
                surf.fill((0, 0, 0, 0))
                pygame.draw.rect(surf, shade(base, 0.12), (1, 1, CELL - 2, CELL - 6), border_radius=5)
                pygame.draw.rect(surf, shade(base, -0.42), (1, 1, CELL - 2, CELL - 6), 3, border_radius=5)
                for i in (1, 2):
                    y = int((CELL - 6) / 3 * i)
                    pygame.draw.line(surf, shade(base, -0.22), (5, y), (CELL - 5, y), 2)
                self.screen.blit(surf, (sx, sy))
                if p.hp < p.max_hp:
                    k = p.hp / p.max_hp
                    pygame.draw.rect(self.screen, (42, 33, 24), (sx + 6, sy + CELL - 14, CELL - 12, 5))
                    pygame.draw.rect(self.screen, (255, 120, 90), (sx + 6, sy + CELL - 14, (CELL - 12) * k, 5))
        for p in list(game.builds.values()):
            if p.dead or p.layer != "ramp":
                continue
            sx, sy = cam.to_screen(p.cx * CELL, p.cy * CELL)
            if not (-CELL < sx < WIDTH + CELL and -CELL < sy < HEIGHT + CELL):
                continue
            surf = pygame.Surface((CELL, CELL), pygame.SRCALPHA)
            pygame.draw.polygon(surf, shade(p.color, 0.05),
                                [(2, CELL - 2), (CELL - 2, 2), (CELL - 2, CELL - 2)])
            pygame.draw.polygon(surf, shade(p.color, -0.4),
                                [(2, CELL - 2), (CELL - 2, 2), (CELL - 2, CELL - 2)], 3)
            if p.rot:
                surf = pygame.transform.rotate(surf, -90 * p.rot)
            self.screen.blit(surf, (sx, sy))

    def draw_props(self, game, cam, max_y=None):
        for p in game.world.props:
            if p.hp <= 0:
                continue
            if max_y is not None and p.y <= max_y:
                continue
            sx, sy = cam.to_screen(p.x, p.y)
            if not (-60 < sx < WIDTH + 60 and -60 < sy < HEIGHT + 60):
                continue
            if p.kind == "tree":
                pygame.draw.ellipse(self.screen, (0, 0, 0, 60), (sx - p.r, sy + p.r * 0.3, p.r * 2, p.r))
                pygame.draw.rect(self.screen, (107, 74, 43), (sx - 4, sy, 8, p.r * 0.8))
                pygame.draw.circle(self.screen, shade(p.color, -0.22), (int(sx + 2), int(sy + 5)), int(p.r))
                pygame.draw.circle(self.screen, p.color, (int(sx - 2), int(sy - 4)), int(p.r * 0.92))
                pygame.draw.circle(self.screen, shade(p.color, 0.22), (int(sx - p.r * 0.3),
                                                                      int(sy - p.r * 0.42)),
                                   int(p.r * 0.42))
            elif p.kind == "rock":
                pts = [(sx - p.r, sy + p.r * 0.4), (sx - p.r * 0.6, sy - p.r * 0.7),
                       (sx + p.r * 0.2, sy - p.r), (sx + p.r, sy - p.r * 0.1),
                       (sx + p.r * 0.7, sy + p.r * 0.8), (sx - p.r * 0.4, sy + p.r * 0.9)]
                pygame.draw.polygon(self.screen, shade(p.color, -0.15), pts)
            elif p.kind == "crate":
                pygame.draw.rect(self.screen, p.color, (sx - p.r, sy - p.r, p.r * 2, p.r * 2))
                pygame.draw.rect(self.screen, (109, 75, 36), (sx - p.r, sy - p.r, p.r * 2, p.r * 2), 3)
                pygame.draw.line(self.screen, (109, 75, 36), (sx - p.r, sy - p.r), (sx + p.r, sy + p.r), 2)
            else:
                pygame.draw.circle(self.screen, p.color, (int(sx), int(sy)), int(p.r))
                pygame.draw.circle(self.screen, (40, 46, 54), (int(sx), int(sy)), int(p.r * 0.55), 2)

    def draw_buildings(self, game, cam):
        for b in game.world.buildings:
            if not (b.x + b.w > cam.x - WIDTH and b.x < cam.x + WIDTH and
                    b.y + b.h > cam.y - HEIGHT and b.y < cam.y + HEIGHT):
                continue
            for (wx, wy, ww, wh) in game.world.walls:
                if not (b.x - 8 <= wx <= b.x + b.w and b.y - 8 <= wy <= b.y + b.h):
                    continue
                sx, sy = cam.to_screen(wx, wy)
                pygame.draw.rect(self.screen, (196, 173, 139), (sx, sy, ww, wh))
                pygame.draw.rect(self.screen, (74, 62, 46), (sx, sy, ww, wh), 2)

    def draw_ghost(self, game, cam):
        if not hasattr(game, "ghost") or not game.ghost:
            return
        cx, cy = game.ghost
        sx, sy = cam.to_screen(cx * CELL, cy * CELL)
        ok = not game.piece_at(cx, cy, game.player.build_piece) and game.player.mats >= 10
        col = (124, 255, 160) if ok else (255, 107, 107)
        surf = pygame.Surface((CELL, CELL), pygame.SRCALPHA)
        pygame.draw.rect(surf, (*col, 120), (2, 2, CELL - 4, CELL - 4), border_radius=5)
        pygame.draw.rect(surf, (*col, 220), (0, 0, CELL, CELL), 2, border_radius=5)
        self.screen.blit(surf, (sx, sy))

    def draw_actors(self, game, cam):
        actors = [a for a in game.players if a.alive]
        actors.sort(key=lambda a: a.y)
        for a in actors:
            sx, sy = cam.to_screen(a.x, a.y)
            bob = math.sin(a.step_phase * 2) * (2.2 if a.moving else 0)
            sy += bob
            if not (-50 < sx < WIDTH + 50 and -50 < sy < HEIGHT + 50):
                continue
            pygame.draw.ellipse(self.screen, (0, 0, 0), (sx - 16, sy + 6, 32, 13))
            # weapon
            if a.weapon:
                wx = sx + math.cos(a.angle) * (24 + a.weapon.length * 0.4)
                wy = sy + math.sin(a.angle) * (24 + a.weapon.length * 0.4)
                pygame.draw.line(self.screen, (43, 50, 64), (sx, sy), (wx, wy), 9)
                pygame.draw.line(self.screen, a.weapon.color, (sx, sy), (wx, wy), 4)
            pygame.draw.circle(self.screen, shade(a.skin_main, -0.45), (int(sx), int(sy)), int(a.r) + 3)
            pygame.draw.circle(self.screen, a.skin_main, (int(sx), int(sy)), int(a.r))
            vx = sx + math.cos(a.angle) * a.r * 0.4
            vy = sy + math.sin(a.angle) * a.r * 0.4
            pygame.draw.circle(self.screen, (28, 36, 48), (int(vx), int(vy)), int(a.r * 0.55))
            pygame.draw.circle(self.screen, (150, 220, 255) if a is game.player else (255, 190, 120),
                               (int(vx), int(vy)), int(a.r * 0.26))
            if a is game.player:
                pygame.draw.circle(self.screen, (255, 255, 255), (int(sx), int(sy)), int(a.r) + 6, 2)
                tag = self.fonts.tiny.render("ТЫ", True, (232, 242, 255))
                self.screen.blit(tag, (sx - tag.get_width() / 2, sy + a.r + 10))
            if a.hurt_t > 0:
                over = pygame.Surface((60, 60), pygame.SRCALPHA)
                pygame.draw.circle(over, (255, 255, 255, int(min(1.0, a.hurt_t) * 200)), (30, 30), int(a.r))
                self.screen.blit(over, (sx - 30, sy - 30))
            if a is not game.player:
                bw = 44
                pygame.draw.rect(self.screen, (0, 0, 0), (sx - bw / 2, sy - a.r - 20, bw, 6), border_radius=3)
                pygame.draw.rect(self.screen, RED, (sx - bw / 2, sy - a.r - 20, bw * clamp(a.hp / a.max_hp, 0, 1), 6),
                                 border_radius=3)
                if a.shield > 0:
                    pygame.draw.rect(self.screen, BLUE, (sx - bw / 2, sy - a.r - 25,
                                                         bw * clamp(a.shield / a.max_shield, 0, 1), 3),
                                     border_radius=2)
                label = self.fonts.tiny.render(a.name, True, WHITE)
                self.screen.blit(label, (sx - label.get_width() / 2, sy - a.r - 38))

    def draw_bullets(self, game, cam):
        for b in game.bullets:
            sx, sy = cam.to_screen(b.x, b.y)
            pygame.draw.line(self.screen, b.color, (sx, sy),
                             (sx - b.vx * 0.008, sy - b.vy * 0.008), 3 if b.big else 2)

    def draw_particles(self, game, cam):
        for p in game.particles:
            sx, sy = cam.to_screen(p.x, p.y)
            if not (-20 < sx < WIDTH + 20 and -20 < sy < HEIGHT + 20):
                continue
            a = max(0.0, p.life / p.max_life)
            size = max(1.0, p.size * (0.4 + a * 0.6))
            surf = pygame.Surface((int(size * 2) + 2, int(size * 2) + 2), pygame.SRCALPHA)
            pygame.draw.circle(surf, (*p.color[:3], int(255 * a)), (int(size) + 1, int(size) + 1), int(size))
            self.screen.blit(surf, (sx - size, sy - size))

    def draw_texts(self, game, cam):
        for t in game.texts:
            sx, sy = cam.to_screen(t.x, t.y)
            alpha = int(255 * min(1.0, t.life * 1.6))
            surf = self.fonts.small.render(t.text, True, t.color)
            surf.set_alpha(alpha)
            shadow = self.fonts.small.render(t.text, True, (0, 0, 0))
            shadow.set_alpha(alpha // 2)
            self.screen.blit(shadow, (sx - surf.get_width() / 2 + 1, sy + 1))
            self.screen.blit(surf, (sx - surf.get_width() / 2, sy))

    # ---------------------------------------------------------------- HUD
    def panel(self, rect, radius=12, color=(12, 18, 28, 190)):
        surf = pygame.Surface((rect[2], rect[3]), pygame.SRCALPHA)
        pygame.draw.rect(surf, color, (0, 0, rect[2], rect[3]), border_radius=radius)
        pygame.draw.rect(surf, (255, 255, 255, 34), (0, 0, rect[2], rect[3]), 1, border_radius=radius)
        self.screen.blit(surf, (rect[0], rect[1]))

    def draw_hud(self, game, mouse_screen):
        f = self.fonts
        p = game.player
        if not p:
            return
        # top pill
        self.panel((WIDTH / 2 - 105, 12, 210, 46), 23)
        alive = f.mid.render(str(game.alive_count), True, WHITE)
        self.screen.blit(alive, (WIDTH / 2 - 70, 18))
        lbl = f.tiny.render("ЖИВЫХ", True, MUTED)
        self.screen.blit(lbl, (WIDTH / 2 - 70, 40))
        kills = f.mid.render(str(game.kills), True, GOLD)
        self.screen.blit(kills, (WIDTH / 2 + 40, 18))
        lbl2 = f.tiny.render("УБИЙСТВ", True, MUTED)
        self.screen.blit(lbl2, (WIDTH / 2 + 40, 40))
        # storm timer
        s = game.storm
        phase = STORM_PHASES[min(s["phase"], len(STORM_PHASES) - 1)]
        secs = max(0, int(math.ceil(s["timer"])))
        label = f"ШТОРМ ЧЕРЕЗ {secs // 60}:{secs % 60:02d}" if s["state"] == "wait" else f"СЖИМАЕТСЯ {secs // 60}:{secs % 60:02d}"
        text = f.small.render(label, True, (198, 179, 255) if s["state"] == "wait" else (255, 179, 240))
        self.screen.blit(text, (WIDTH / 2 - text.get_width() / 2, 78))
        bar_w = 260
        k = 1 - s["timer"] / phase["wait"] if s["state"] == "wait" else 1 - s["timer"] / max(0.01, s["shrink_dur"])
        pygame.draw.rect(self.screen, (10, 12, 20), (WIDTH / 2 - bar_w / 2, 66, bar_w, 6), border_radius=3)
        pygame.draw.rect(self.screen, (159, 124, 255) if s["state"] == "wait" else (255, 124, 224),
                         (WIDTH / 2 - bar_w / 2, 66, bar_w * clamp(k, 0, 1), 6), border_radius=3)

        # minimap
        size = 190
        mx, my = WIDTH - size - 20, 20
        self.panel((mx - 6, my - 6, size + 12, size + 12), 12, (10, 16, 24, 190))
        scale = size / MAP_W
        mini = pygame.Surface((size, size))
        mini.fill((79, 143, 95))
        for zx, zy, zr, _ in game.world.zones:
            pygame.draw.circle(mini, (110, 160, 110), (int(zx * scale), int(zy * scale)), int(zr * scale))
        for lx, ly, lr in game.world.lakes:
            pygame.draw.circle(mini, (58, 144, 189), (int(lx * scale), int(ly * scale)), int(lr * scale))
        for b in game.world.buildings:
            pygame.draw.rect(mini, (235, 225, 205), (b.x * scale, b.y * scale,
                                                     max(2, b.w * scale), max(2, b.h * scale)))
        pygame.draw.circle(mini, (210, 180, 255), (int(s["x"] * scale), int(s["y"] * scale)),
                           int(s["r"] * scale), 1)
        pygame.draw.circle(mini, (240, 230, 255), (int(s["tx"] * scale), int(s["ty"] * scale)),
                           int(s["tr"] * scale), 1)
        pygame.draw.circle(mini, WHITE, (int(p.x * scale), int(p.y * scale)), 4)
        self.screen.blit(mini, (mx, my))
        zone = min(game.world.zones, key=lambda z: dist(p.x, p.y, z[0], z[1]))[3] if game.world.zones else ""
        zt = f.small.render(zone, True, WHITE)
        self.screen.blit(zt, (mx + size / 2 - zt.get_width() / 2, my + size + 2))

        # feed
        y = 96
        for entry in game.feed:
            text, color, t0 = entry
            if game.time - t0 > 7:
                continue
            surf = f.small.render(text, True, color)
            self.panel((18, y - 4, surf.get_width() + 22, 24), 7, (10, 16, 26, 150))
            self.screen.blit(surf, (29, y))
            y += 28

        # hotbar
        slots = [("1", "pickaxe"), ("2", "weapon"), ("B", "build")]
        slot = 60
        gap = 10
        total = slot * 3 + gap * 2
        x0 = WIDTH / 2 - total / 2
        y0 = HEIGHT - slot - 22
        for i, (key, kind) in enumerate(slots):
            x = x0 + i * (slot + gap)
            active = (p.build_mode and kind == "build") or \
                     (not p.build_mode and kind == "pickaxe" and p.picking == "pickaxe") or \
                     (not p.build_mode and kind == "weapon" and p.picking == "weapon")
            fill = (74, 56, 24, 200) if active else (12, 18, 28, 160)
            self.panel((x, y0, slot, slot), 12, fill)
            if active:
                pygame.draw.rect(self.screen, GOLD, (x, y0, slot, slot), 3, border_radius=12)
            if kind == "pickaxe":
                pygame.draw.line(self.screen, (201, 210, 220), (x + 20, y0 + 46), (x + 42, y0 + 20), 5)
                pygame.draw.line(self.screen, (138, 90, 51), (x + 18, y0 + 48), (x + 32, y0 + 33), 5)
            elif kind == "weapon" and p.weapon:
                pygame.draw.rect(self.screen, (43, 50, 64), (x + 12, y0 + 26, 36, 8), border_radius=3)
                pygame.draw.rect(self.screen, p.weapon.color, (x + 28, y0 + 27, 18, 6), border_radius=2)
                ammo = f.small.render(f"{p.weapon.ammo}/{p.weapon.mag}", True, WHITE)
                self.screen.blit(ammo, (x + slot / 2 - ammo.get_width() / 2, y0 + slot - 16))
            else:
                pygame.draw.rect(self.screen, (224, 164, 88), (x + 18, y0 + 18, 24, 26), border_radius=3)
                lbl = f.tiny.render(BUILD[p.build_piece]["label"].upper(), True, WHITE)
                self.screen.blit(lbl, (x + slot / 2 - lbl.get_width() / 2, y0 + slot - 14))
            badge = f.tiny.render(key, True, (223, 231, 240))
            self.screen.blit(badge, (x + slot - 14, y0 + 4))

        # materials
        mat = f.mid.render(f"{p.mats}", True, GOLD)
        self.panel((x0 - 118, y0 + 6, 104, 54), 10)
        self.screen.blit(mat, (x0 - 104, y0 + 11))
        mlbl = f.tiny.render("МАТЕРИАЛЫ", True, MUTED)
        self.screen.blit(mlbl, (x0 - 104, y0 + 37))

        # health + shield
        self.panel((20, HEIGHT - 84, 250, 24), 8)
        pygame.draw.rect(self.screen, (71, 209, 104), (22, HEIGHT - 82, 246 * clamp(p.hp / p.max_hp, 0, 1), 20),
                         border_radius=6)
        hp_text = f.small.render(str(int(p.hp)), True, WHITE)
        self.screen.blit(hp_text, (238, HEIGHT - 80))
        self.panel((20, HEIGHT - 106, 250, 16), 6)
        pygame.draw.rect(self.screen, (47, 134, 246), (22, HEIGHT - 104,
                                                      246 * clamp(p.shield / p.max_shield, 0, 1), 12),
                         border_radius=4)

        # weapon name / reload
        if p.weapon and not p.build_mode:
            nm = f.small.render(f"{p.weapon.name} · {p.weapon.rarity_label}", True, p.weapon.color)
            self.screen.blit(nm, (WIDTH / 2 - nm.get_width() / 2, y0 - 40))
        if p.reloading:
            k = 1 - p.reload_t / max(0.01, p.weapon.reload)
            pygame.draw.rect(self.screen, (255, 255, 255), (WIDTH / 2 - 60, y0 - 10, 120, 5), border_radius=2)
            pygame.draw.rect(self.screen, (154, 208, 255), (WIDTH / 2 - 60, y0 - 10, 120 * clamp(k, 0, 1), 5),
                             border_radius=2)

        # crosshair
        cx, cy = mouse_screen
        gap = 4 + (p.weapon.spread * 280 if (p.weapon and not p.build_mode) else 6) + (7 if p.moving else 0)
        col = GOLD if p.build_mode else WHITE
        for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
            pygame.draw.line(self.screen, col, (cx + dx * gap, cy + dy * gap),
                             (cx + dx * (gap + 7), cy + dy * (gap + 7)), 2)
        if game.hit_marker > 0:
            for dx, dy in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
                pygame.draw.line(self.screen, GOLD, (cx + dx * 7, cy + dy * 7), (cx + dx * 13, cy + dy * 13), 2)

        # hints
        if p.build_mode:
            hint = f.small.render("Q стена · E пол · C рампа · ЛКМ поставить · ПКМ сломать", True, WHITE)
            hint.set_alpha(190)
            self.screen.blit(hint, (WIDTH / 2 - hint.get_width() / 2, HEIGHT - 150))
        else:
            near = next((c for c in game.world.chests if not c.opened and dist(p.x, p.y, c.x, c.y) < 64), None)
            if near is None:
                near_item = None
                bd = 62 * 62
                for item in game.world.loot:
                    if item.taken:
                        continue
                    d2 = (item.x - p.x) ** 2 + (item.y - p.y) ** 2
                    if d2 < bd:
                        bd, near_item = d2, item
                if near_item:
                    text = f"F — подобрать {near_item.weapon.name if near_item.weapon else ('Щит' if near_item.kind == 'shield' else 'Аптечка')}"
                    s2 = f.small.render(text, True, near_item.color)
                    self.panel((WIDTH / 2 - s2.get_width() / 2 - 14, HEIGHT - 186, s2.get_width() + 28, 30), 8)
                    self.screen.blit(s2, (WIDTH / 2 - s2.get_width() / 2, HEIGHT - 180))
            else:
                s2 = f.small.render("F — открыть сундук", True, GOLD)
                self.panel((WIDTH / 2 - s2.get_width() / 2 - 14, HEIGHT - 186, s2.get_width() + 28, 30), 8)
                self.screen.blit(s2, (WIDTH / 2 - s2.get_width() / 2, HEIGHT - 180))

        # vignette
        if game.flash > 0.01 or (p.alive and p.hp < 40) or p.in_storm:
            alpha = max(game.flash * 90, (1 - p.hp / 40) * 80 if p.hp < 40 else 0,
                        50 if p.in_storm else 0)
            col = (120, 70, 220) if p.in_storm else (200, 30, 40)
            edge = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
            for i in range(60):
                a = int(alpha * (i / 60) ** 2)
                pygame.draw.rect(edge, (*col, a), (i * 4, i * 3, WIDTH - i * 8, HEIGHT - i * 6),
                                 width=4, border_radius=4) if False else None
            for i in range(0, 90, 2):
                a = int(alpha * (1 - i / 90) ** 2)
                pygame.draw.rect(edge, (*col, a), (i * 3, i * 2, WIDTH - i * 6, HEIGHT - i * 4), width=3)
            self.screen.blit(edge, (0, 0))

        if not p.alive:
            msg = f.title.render("Ты устранён · наблюдаем…", True, (255, 179, 179))
            self.screen.blit(msg, (WIDTH / 2 - msg.get_width() / 2, HEIGHT / 2 + 120))


# --------------------------------------------------------------------------
# Screens
# --------------------------------------------------------------------------
def draw_menu(screen, fonts, best):
    screen.fill(INK)
    for i in range(0, HEIGHT, 4):
        k = i / HEIGHT
        pygame.draw.rect(screen, (int(10 + 12 * k), int(17 + 16 * k), int(29 + 20 * k)), (0, i, WIDTH, 4))
    title = fonts.big.render("ЭВРИКШОТ", True, WHITE)
    screen.blit(title, (WIDTH / 2 - title.get_width() / 2, 90))
    sub = fonts.mid.render("2D battle royale со строительством · 30 бойцов · шторм", True, MUTED)
    screen.blit(sub, (WIDTH / 2 - sub.get_width() / 2, 158))

    lines = [
        ("WASD", "движение"), ("Shift", "бег"), ("ЛКМ", "стрелять / ставить / бить киркой"),
        ("ПКМ", "поворот рампы"), ("B", "режим строительства"),
        ("Q / E / C", "стена / пол / рампа"), ("1 / 2", "кирка / оружие"),
        ("F", "подобрать лут / сундук"), ("R", "перезарядка"), ("Esc", "пауза"),
    ]
    y = 230
    for key, desc in lines:
        ks = fonts.small.render(key, True, GOLD)
        ds = fonts.small.render(desc, True, (205, 216, 230))
        screen.blit(ks, (WIDTH / 2 - 300, y))
        screen.blit(ds, (WIDTH / 2 - 180, y))
        y += 30
    if best:
        b = fonts.mid.render(f"Лучший результат: {best} убийств", True, GOLD)
        screen.blit(b, (WIDTH / 2 - b.get_width() / 2, HEIGHT - 140))
    hint = fonts.tiny.render("F11 — полный экран · Esc — выход", True, MUTED)
    screen.blit(hint, (WIDTH / 2 - hint.get_width() / 2, HEIGHT - 30))
    cta = fonts.title.render("ENTER — ИГРАТЬ", True, (36, 26, 3))
    surf = pygame.Surface((cta.get_width() + 70, 64), pygame.SRCALPHA)
    pygame.draw.rect(surf, GOLD, (0, 0, surf.get_width(), 64), border_radius=16)
    screen.blit(surf, (WIDTH / 2 - surf.get_width() / 2, HEIGHT - 100))
    screen.blit(cta, (WIDTH / 2 - cta.get_width() / 2, HEIGHT - 84))


def draw_result(screen, fonts, game):
    overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    overlay.fill((5, 9, 16, 165))
    screen.blit(overlay, (0, 0))
    won = game.state == "won"
    place, kills, secs = game.result or (1, 0, 0)
    title = fonts.big.render("ПОБЕДА!" if won else "Ты устранён", True, GOLD if won else (255, 143, 155))
    screen.blit(title, (WIDTH / 2 - title.get_width() / 2, 190))
    sub = fonts.mid.render("Ты последний выживший на острове." if won else f"Место {place} из {TOTAL_PLAYERS}",
                           True, (205, 216, 230))
    screen.blit(sub, (WIDTH / 2 - sub.get_width() / 2, 258))
    stats = [("#" + str(place), "МЕСТО"), (str(kills), "УБИЙСТВА"),
             (f"{int(secs // 60)}:{int(secs % 60):02d}", "ВРЕМЯ")]
    x = WIDTH / 2 - 240
    for value, label in stats:
        box = pygame.Surface((150, 80), pygame.SRCALPHA)
        pygame.draw.rect(box, (255, 255, 255, 20), (0, 0, 150, 80), border_radius=14)
        pygame.draw.rect(box, (255, 255, 255, 40), (0, 0, 150, 80), 1, border_radius=14)
        screen.blit(box, (x, 310))
        v = fonts.title.render(value, True, WHITE)
        screen.blit(v, (x + 75 - v.get_width() / 2, 324))
        lab = fonts.tiny.render(label, True, MUTED)
        screen.blit(lab, (x + 75 - lab.get_width() / 2, 366))
        x += 165
    cta = fonts.title.render("ENTER — ЕЩЁ ПОПЫТКА", True, (36, 26, 3))
    surf = pygame.Surface((cta.get_width() + 60, 60), pygame.SRCALPHA)
    pygame.draw.rect(surf, GOLD, (0, 0, surf.get_width(), 60), border_radius=15)
    screen.blit(surf, (WIDTH / 2 - surf.get_width() / 2, 440))
    screen.blit(cta, (WIDTH / 2 - cta.get_width() / 2, 455))


def draw_pause(screen, fonts):
    overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    overlay.fill((5, 9, 16, 150))
    screen.blit(overlay, (0, 0))
    title = fonts.big.render("ПАУЗА", True, WHITE)
    screen.blit(title, (WIDTH / 2 - title.get_width() / 2, HEIGHT / 2 - 90))
    hint = fonts.mid.render("Esc — продолжить · Backspace — в меню", True, MUTED)
    screen.blit(hint, (WIDTH / 2 - hint.get_width() / 2, HEIGHT / 2 - 20))


# Small helpers hung on Fonts for badge drawing
def _tiny_badge(self, surf, text, x, y, color):
    s = self.tiny.render(text, True, color)
    panel = pygame.Surface((s.get_width() + 12, s.get_height() + 4), pygame.SRCALPHA)
    pygame.draw.rect(panel, (10, 12, 20, 200), (0, 0, panel.get_width(), panel.get_height()), border_radius=4)
    pygame.draw.rect(panel, (*color, 120), (0, 0, panel.get_width(), panel.get_height()), 1, border_radius=4)
    surf.blit(panel, (x - panel.get_width() / 2, y - panel.get_height() / 2))
    surf.blit(s, (x - s.get_width() / 2, y - s.get_height() / 2))


Fonts.tiny_badge = _tiny_badge


def make_icon(size=64):
    """Простая иконка окна: золотой молот на тёмном фоне (без внешних файлов)."""
    icon = pygame.Surface((size, size), pygame.SRCALPHA)
    pygame.draw.rect(icon, (16, 24, 38), (0, 0, size, size), border_radius=int(size * 0.22))
    c = size / 2
    pygame.draw.line(icon, (224, 164, 88), (c - 14, size - 12), (c + 10, 18), 7)
    pygame.draw.rect(icon, (255, 209, 102), (c - 4, 10, 26, 12), border_radius=4)
    return icon


# --------------------------------------------------------------------------
# Main loop
# --------------------------------------------------------------------------
def run(max_frames=None, deterministic_mouse=None, screenshot=None, demo=False):
    global _sfx
    pygame.init()
    pygame.display.set_caption("ЭВРИКШОТ — 2D battle royale")
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    try:
        pygame.display.set_icon(make_icon())
    except Exception:
        pass
    try:
        _sfx = Sfx()
    except Exception:
        _sfx = None

    game = Game(seed=7) if demo else Game()
    view = View(screen)
    view.bind(game)
    fullscreen = False
    cam = Camera()
    inp = Input()
    clock = pygame.time.Clock()
    fps = 60.0
    show_fps = False
    frames = 0

    if demo:
        game.start()
        game.player.x -= 300
        cam.x, cam.y = game.player.x, game.player.y

    running = True
    while running:
        dt = min(clock.tick(FPS) / 1000.0, 0.25)
        if game.state == "playing" and not game.paused:
            if max_frames is not None:
                dt = 1 / FPS
        else:
            dt = 0.0
        frames += 1
        fps = damp(fps, 1 / max(0.0001, dt) if dt > 0 else fps, 3.0, 1 / FPS)
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_F11 and not demo:
                    fullscreen = not fullscreen
                    flags = pygame.SCALED | (pygame.FULLSCREEN if fullscreen else 0)
                    screen = pygame.display.set_mode((WIDTH, HEIGHT), flags)
                    view.screen = screen
                    continue
                if event.key == pygame.K_ESCAPE:
                    if game.state == "playing":
                        game.paused = not game.paused
                    else:
                        running = False
                elif event.key == pygame.K_BACKSPACE and game.paused:
                    game.paused = False
                    game.state = "menu"
                elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    if game.state in ("menu", "won", "dead"):
                        game.reset()
                        view.bind(game)
                        game.start()
                        cam.x, cam.y = game.player.x, game.player.y
                elif event.key == pygame.K_F3:
                    show_fps = not show_fps
                inp.take_press(event)
            elif event.type == pygame.MOUSEBUTTONDOWN:
                inp.take_press(event)

        if deterministic_mouse is not None:
            mouse_screen = deterministic_mouse
        else:
            mouse_screen = pygame.mouse.get_pos()
        mouse_world = (mouse_screen[0] - WIDTH / 2 + cam.x, mouse_screen[1] - HEIGHT / 2 + cam.y)

        if game.state == "playing" and not game.paused:
            inp.read(game, mouse_world)
            game.update(dt, inp.__dict__)
            inp.consume()
            if game.player:
                cam.follow(game.player, dt, game.shake)

        if game.state == "menu":
            draw_menu(screen, view.fonts, game.best)
        else:
            view.draw(game, cam, mouse_screen)
            if game.paused:
                draw_pause(screen, view.fonts)
            elif game.state in ("won", "dead"):
                draw_result(screen, view.fonts, game)
        if show_fps:
            t = view.fonts.small.render(f"{int(fps)} fps · builds {len(game.builds)}", True, GREEN)
            screen.blit(t, (10, HEIGHT - 24))

        pygame.display.flip()
        if screenshot and game.state == "playing" and frames > 30:
            pygame.image.save(screen, screenshot)
            screenshot = None
        if max_frames is not None and frames >= max_frames:
            running = False

    pygame.quit()
    return game


if __name__ == "__main__":
    if "--demo" in sys.argv:
        # headless-ish capture used by CI: no window, fixed aim, N frames, save a PNG
        os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
        os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
        pygame.init()
        pygame.display.set_mode((WIDTH, HEIGHT))
        shot = next((a for a in sys.argv[sys.argv.index("--demo") + 1:] if a.endswith(".png")), "demo.png")
        run(max_frames=900, deterministic_mouse=(760, 330), screenshot=shot, demo=True)
        print("demo frame saved to", shot)
    else:
        run()
