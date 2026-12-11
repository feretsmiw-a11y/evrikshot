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
import time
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
    "lmg": dict(name="Пулемёт «Шквал»", short="ПУЛЕМ", damage=17, rpm=760, mag=60, reload=3.1,
                spread=0.075, pellets=1, speed=2100, auto=True, kick=0.5, falloff=0.9,
                range=1250, shake=2.0, length=34),
    "deagle": dict(name="Револьвер «Кобра»", short="РЕВ", damage=52, rpm=150, mag=6, reload=1.9,
                   spread=0.02, pellets=1, speed=2500, auto=False, kick=1.6, falloff=0.45,
                   range=1100, shake=4.5, length=24),
}

# крупные достопримечательности — их видно на мини-карте, там жирный лут
LANDMARKS = ["Радиовышка «Маяк»", "Завод «Гудрон»", "Сгоревший цирк", "Стадион «Вихрь»"]

# множители урона по зонам попадания: голова / корпус / ноги
HITZONE_MULT = dict(head=1.85, body=1.0, legs=0.78)

MODES = {
    "solo": dict(name="СОЛО", desc="30 бойцов · один выживший"),
    "blitz": dict(name="БЛИЦ", desc="быстрый шторм · лута x2 · 20 бойцов"),
    "build": dict(name="СТРОЙ-БАТЛ", desc="900 материалов · 24 бойца"),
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
    dict(wait=22, shrink=18, radius=1180, dmg=1),
    dict(wait=14, shrink=16, radius=830, dmg=2),
    dict(wait=12, shrink=14, radius=560, dmg=4),
    dict(wait=10, shrink=11, radius=360, dmg=6),
    dict(wait=8, shrink=9, radius=220, dmg=8),
    dict(wait=6, shrink=7, radius=130, dmg=11),
    dict(wait=5, shrink=6, radius=66, dmg=15),
    dict(wait=4, shrink=5, radius=16, dmg=22),
]

BUILD = {
    "wall": dict(label="Стена", hp=150, cost=10),
    "floor": dict(label="Пол", hp=130, cost=10),
    "ramp": dict(label="Рампа", hp=150, cost=10),
    "cone": dict(label="Колпак", hp=170, cost=14),
}

# материалы трёх типов: у каждого своя прочность постройки
MATS = ("wood", "stone", "metal")
MAT_NAMES = dict(wood="Дерево", stone="Камень", metal="Металл")
MAT_COLORS = dict(wood=(224, 164, 88), stone=(166, 172, 184), metal=(122, 196, 240))
MAT_HP_BONUS = dict(wood=0.0, stone=0.45, metal=0.9)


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
        if self.kind == "ammo":
            return GOLD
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

        # сундуки-склады с патронами: их видно по жёлтой полосе
        for _ in range(26):
            x, y = rnd.randint(200, MAP_W - 200), rnd.randint(200, MAP_H - 200)
            if in_lake(x, y, 20):
                continue
            self.loot.append(GroundItem(x, y, "ammo", None, rnd.uniform(0, 6.28)))

        # достопримечательности: крупные открытые арены с щедрым лутом
        self.landmarks = []
        picks = rnd.sample(places_ok, min(len(LANDMARKS), len(places_ok))) if (places_ok := [
            (zx, zy, zr) for zx, zy, zr, _ in self.zones
            if not any(dist(zx, zy, lx, ly) < lr + 240 for lx, ly, lr in self.lakes)]) else []
        for i, (zx, zy, zr) in enumerate(picks):
            name = LANDMARKS[i % len(LANDMARKS)]
            self.zones = [(x, y, r, (name if (x, y) == (zx, zy) else nm)) for x, y, r, nm in self.zones]
            self.landmarks.append((zx, zy, name))
            for _ in range(7):
                a, d = rnd.uniform(0, math.tau), rnd.uniform(30, zr * 0.55)
                self.chests.append(Chest(zx + math.cos(a) * d, zy + math.sin(a) * d))
            for _ in range(5):
                a, d = rnd.uniform(0, math.tau), rnd.uniform(40, zr * 0.7)
                self.loot.append(GroundItem(zx + math.cos(a) * d, zy + math.sin(a) * d, "weapon",
                                            Weapon(rnd.choice(list(WEAPONS)), roll_rarity(True)),
                                            rnd.uniform(0, 6.28)))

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
        self.stock = dict(wood=60, stone=25, metal=8)
        self.mat_kind = "wood"
        self.is_bot = is_bot
        self.name = name
        self.skin = skin
        self.weapons = [None, None]   # слоты 1 и 3 (2 — свежий пикап)
        self.slot = 0
        self.build_mode = False
        self.build_piece = "wall"
        self.ramp_rot = 0
        self.fire_cd = 0.0
        self.reload_t = 0.0
        self.reloading = False
        self.swing_cd = 0.0
        self.swing_t = 0.0
        self.picking = "weapon"
        self.items = dict(medkit=0, shield=0)   # расходники в рюкзаке
        self.use_t = 0.0
        self.use_kind = None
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
        # расширенная боевка и прогрессия
        self.ammo = 0            # запас патронов (без перезарядки: только из лута)
        self.level = 1
        self.xp = 0.0
        self.dash_cd = 0.0
        self.dash_t = 0.0
        self.dash_ang = 0.0
        self.sprint_t = 0.0      # усталость/разгон для следа
        self.crit_t = 0.0
        self.headshot_cd = 0.0

    @property
    def weapon(self):
        return self.weapons[self.slot]

    @weapon.setter
    def weapon(self, value):
        self.weapons[self.slot] = value

    @property
    def other_weapon(self):
        return self.weapons[1 - self.slot]

    @property
    def skin_main(self):
        return self.skin[0]


class BuildPiece:
    __slots__ = ("layer", "cx", "cy", "hp", "max_hp", "owner", "color", "born", "rot", "dead", "mat")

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
        self.mat = "wood"


# --------------------------------------------------------------------------
# Game
# --------------------------------------------------------------------------
class Game:
    def __init__(self, seed=None):
        self.seed = seed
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
        self.streak = 0
        self.xp_total = 0.0
        self.stats = dict(shots=0, hits=0, damage=0.0, headshots=0, built=0)
        self.damage_numbers = []   # цифры урона
        self.hit_marks = []        # откуда прилетело
        self.kill_feed = []        # лента устранений
        self.popups = []           # центральные сообщения
        self.shake_hint = 0.0
        self.difficulty = "normal"
        self.mode = "solo"
        self.supply = None      # аэродроп: ящик с легендаркой
        self.supply_next = 2    # на какой фазе шторма упадёт следующий
        self.level_up_t = 0.0
        self.hitstop = 0.0
        self.last_frame = None
        self.killcam = None
        self.best = 0
        self.load_best()

    # ---------------------------------------------------------------- профиль
    def load_best(self):
        self.best = 0
        self.profile = dict(records={}, matches=0, wins=0, kills=0, mode="solo", difficulty="normal")
        try:
            with open(self.save_path(), "r", encoding="utf-8") as f:
                data = json.load(f)
            self.best = int(data.get("best_kills", 0))
            self.profile.update({k: v for k, v in data.items()
                                 if k in ("records", "matches", "wins", "kills", "mode", "difficulty")})
            self.mode = self.profile.get("mode", "solo")
            self.difficulty = self.profile.get("difficulty", "normal")
        except Exception:
            pass

    def save_best(self):
        try:
            os.makedirs(os.path.dirname(self.save_path()), exist_ok=True)
            self.profile["mode"] = self.mode
            self.profile["difficulty"] = self.difficulty
            payload = {"best_kills": self.best}
            payload.update(self.profile)
            with open(self.save_path(), "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False)
        except Exception:
            pass

    def best_for_mode(self, mode=None):
        return int(self.profile.get("records", {}).get(mode or self.mode, 0))

    def record_match(self):
        """Итоги матча в профиль: рекорд по режиму, счётчики."""
        if not self.result:
            return
        place, kills, _ = self.result
        self.profile["matches"] = self.profile.get("matches", 0) + 1
        self.profile["kills"] = self.profile.get("kills", 0) + kills
        if place == 1:
            self.profile["wins"] = self.profile.get("wins", 0) + 1
        records = self.profile.setdefault("records", {})
        records[self.mode] = max(records.get(self.mode, 0), kills)
        self.best = max(self.best, kills)
        self.save_best()

    @staticmethod
    def save_path():
        base = os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local", "share")
        return os.path.join(base, "evrikshot", "save.json")

    def reset(self, seed=None):
        self.__init__(seed)

    def start(self):
        self.state = "playing"
        self.time = 0.0
        # матч воспроизводим по сиду: ИИ использует общий ГПСЧ
        random.seed(self.world.seed)
        self.storm_scale = 1.0
        self.loot_bonus = 1
        self.player_mats = 120
        if self.mode == "blitz":
            self.storm_scale = 0.62          # шторм сжимается быстрее
            self.loot_bonus = 2
        elif self.mode == "build":
            self.player_mats = 900
        w = self.world
        zones = list(w.zones)
        pz = random.choice(zones)
        self.player = Actor(0, pz[0] + random.uniform(-40, 40), pz[1] + random.uniform(-40, 40),
                            False, "Ты", SKINS[0])
        self.player.weapon = Weapon("pistol", "common")
        self.player.ammo = 60 if self.difficulty != "easy" else 90
        if self.mode == "build":
            self.player.stock = dict(wood=600, stone=200, metal=100)
        self.player.mats = sum(self.player.stock.values())
        count = TOTAL_PLAYERS
        if self.mode == "blitz":
            count = 20
        elif self.mode == "build":
            count = 24
        self.players = [self.player]
        for i in range(1, count):
            z = random.choice(zones)
            spread = z[2] * (2.6 if random.random() < 0.45 else 1.15)
            x = clamp(z[0] + random.uniform(-spread, spread), 120, MAP_W - 120)
            y = clamp(z[1] + random.uniform(-spread, spread), 120, MAP_H - 120)
            bot = Actor(i, x, y, True, SKIN_NAMES[i % len(SKIN_NAMES)], SKINS[i % len(SKINS)])
            bot.weapon = Weapon(random.choice(("pistol", "smg", "rifle", "shotgun", "rifle", "deagle")),
                                random.choice(("common", "uncommon", "rare")))
            bot.ammo = random.randint(40, 110)
            if self.difficulty == "easy":
                bot.accuracy *= 0.72
                bot.aggression *= 0.75
                bot.react_t *= 1.5
            elif self.difficulty == "hard":
                bot.accuracy = min(1.0, bot.accuracy * 1.12 + 0.08)
                bot.aggression = min(1.0, bot.aggression * 1.2)
                bot.react_t *= 0.7
                bot.weapon = Weapon(bot.weapon.id, random.choice(("uncommon", "rare", "epic")))
                bot.ammo += 40
            bot.target = (clamp(z[0] + random.uniform(-z[2], z[2]), 120, MAP_W - 120),
                          clamp(z[1] + random.uniform(-z[2], z[2]), 120, MAP_H - 120))
            self.players.append(bot)
        self.alive_count = len(self.players)
        self.push_feed(f"Битва начинается. Осталось {self.alive_count} игроков", GOLD)
        if self.mode == "build":
            self.push_feed("Строй-батл: материалов хватит на целую крепость", GOLD)
        elif self.mode == "blitz":
            self.push_feed("Блиц: шторм быстрее, лута вдвое больше", GOLD)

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

    def popup(self, text, color=GOLD, life=1.6):
        self.popups.append(dict(text=text, color=color, t=self.time, life=life))
        del self.popups[:-4]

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
        a.fire_cd = w.fire_delay * (random.uniform(1.15, 1.7) if a.is_bot else 1.0) * (1 - 0.012 * (a.level - 1))
        if w.auto and a.is_bot and random.random() < 0.22:
            a.fire_cd += random.uniform(0.35, 0.9)
        mx, my = self.muzzle(a)
        if a.is_bot:
            tgt = self._predict(a)
            d = dist(a.x, a.y, tgt[0], tgt[1]) if tgt else 300
            spread = w.spread * (2.1 - a.accuracy) * 1.5 * (0.6 + min(2.6, d / 300))
        else:
            spread = w.spread * 1.45 if a.moving else w.spread
        if a is self.player:
            self.stats["shots"] += 1
        lvl = 1 + 0.05 * (a.level - 1)
        for _ in range(w.pellets):
            ang = a.angle + random.uniform(-spread, spread)
            dmg = w.damage * ((0.34 + a.accuracy * 0.22) if a.is_bot else 1.0) * lvl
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
        if a.ammo <= 0:
            if not a.is_bot:
                self.add_text(a.x, a.y - 40, "Нет патронов!", RED)
            return
        a.reloading = True
        a.reload_t = a.weapon.reload * (1 - 0.03 * (a.level - 1))

    def finish_reload(self, a):
        a.reloading = False
        if not a.weapon:
            return
        need = a.weapon.mag - a.weapon.ammo
        take = min(need, a.ammo)
        a.weapon.ammo += take
        a.ammo -= take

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
        if kind != "storm":
            self.damage_numbers.append(dict(x=target.x + random.uniform(-8, 8), y=target.y - 26,
                                            amount=amount, crit=amount >= 40, t=self.time))
            del self.damage_numbers[:-40]
        if from_id == 0 and target is not self.player:
            self.hit_marker = 0.18
            self.add_text(hx or target.x, (hy or target.y) - 18, f"-{int(amount)}", GOLD)
        if target is self.player:
            if from_id is not None and kind != "storm":
                shooter = next((p for p in self.players if p.id == from_id), None)
                if shooter:
                    self.hit_marks.append(dict(x=shooter.x, y=shooter.y, t=self.time))
            self.hitstop = max(self.hitstop, 0.035)
            self.flash = min(1.0, self.flash + (0.18 if kind == "storm" else 0.5))
            self.shake = min(16, self.shake + (1 if kind == "storm" else 4))
        if kind == "bullet" and from_id == 0:
            self.stats["hits"] += 1
            self.stats["damage"] += amount
        if kind == "bullet" and amount >= 12:
            self.add_xp(target, amount * 0.05)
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
        # выпадает запас патронов, чтобы бой не упирался в пустой магазин
        self.world.loot.append(GroundItem(target.x + random.uniform(-14, 14),
                                          target.y + random.uniform(-14, 14),
                                          "ammo", None, random.uniform(0, 6.28)))
        if random.random() < 0.45:
            self.world.loot.append(GroundItem(target.x + random.uniform(-20, 20),
                                              target.y + random.uniform(-20, 20),
                                              "shield" if random.random() < 0.5 else "medkit"))
        killer = next((p for p in self.players if p.id == killer_id), None)
        if killer and killer.id != target.id:
            killer.kills += 1
        if killer is self.player:
            self.kills += 1
            self.streak = (self.streak + 1) if target is not self.player else 0
            self.player.stock["wood"] = min(400, self.player.stock["wood"] + 90)
            self.player.stock["stone"] = min(400, self.player.stock["stone"] + 30)
            self.player.mats = sum(self.player.stock.values())
            self.player.ammo = min(400, self.player.ammo + 30)
            self.player.shield = min(self.player.max_shield, self.player.shield + 15)
            self.add_xp(self.player, 60)
            self.hitstop = max(self.hitstop, 0.07)
            self.add_text(target.x, target.y - 40, "УСТРАНЁН +120", GOLD)
            if _sfx:
                _sfx.play("kill")
            if self.streak >= 2:
                self.popup(f"СЕРИЯ ×{self.streak}", GOLD, 1.4)
            self.push_feed(f"Ты устранил {target.name}", GOLD)
        else:
            who = killer.name if killer else "Шторм"
            self.push_feed(f"{who} устранил {target.name}", VIOLET if not killer else (255, 141, 141))
        if killer is self.player:
            self.kill_feed.append(dict(text=f"Ты → {target.name}", color=GOLD, t=self.time))
        elif target is self.player:
            who = killer.name if killer else "Шторм"
            self.kill_feed.append(dict(text=f"{who} → Ты", color=RED, t=self.time))
        else:
            self.kill_feed.append(dict(text=f"{killer.name if killer else 'Шторм'} → {target.name}",
                                       color=(230, 190, 190), t=self.time))
        del self.kill_feed[:-5]
        if target is self.player:
            self.spectate_t = 2.6

    # ---------------------------------------------------------------- аэродроп
    def spawn_supply(self):
        s = self.storm
        a = random.uniform(0, math.tau)
        d = random.uniform(0, max(30.0, s["r"] * 0.65))
        x = clamp(s["x"] + math.cos(a) * d, 200, MAP_W - 200)
        y = clamp(s["y"] + math.sin(a) * d, 200, MAP_H - 200)
        self.supply = dict(x=x, y=y, drop=1.0, opened=False, bob=0.0)
        self.push_feed("Аэродроп с легендарным оружием!", GOLD)
        if _sfx:
            _sfx.play("chest")

    def open_supply(self, a):
        sp = self.supply
        if not sp or sp["opened"] or sp["drop"] > 0.05:
            return False
        sp["opened"] = True
        w = Weapon(random.choice(list(WEAPONS)), "legendary")
        a.weapon = w
        a.weapon.ammo = w.mag
        a.ammo = min(400, a.ammo + 90)
        a.shield = min(a.max_shield, a.shield + 50)
        self.add_particles(sp["x"], sp["y"], 30, GOLD, speed=240, life=0.9, size=4, grav=-40)
        self.add_text(sp["x"], sp["y"] - 46, "ЛЕГЕНДАРКА!", GOLD)
        self.push_feed(f"{a.name} забрал аэродроп: {w.name}", GOLD)
        if a is self.player:
            self.add_xp(a, 80)
            if _sfx:
                _sfx.play("level")
        return True

    # ---------------------------------------------------------------- прогрессия
    XP_PER_LEVEL = 120.0

    def add_xp(self, a, amount):
        """Опыт за урон и устранения: уровни дают урон, скорость перезарядки и щит."""
        if a is self.player:
            self.xp_total += amount
        a.xp += amount
        while a.xp >= self.XP_PER_LEVEL * a.level and a.level < 12:
            a.xp -= self.XP_PER_LEVEL * a.level
            a.level += 1
            a.max_hp = 100.0
            a.max_shield += 10
            if a is self.player:
                self.level_up_t = 1.6
                self.add_text(a.x, a.y - 54, f"УРОВЕНЬ {a.level}!", GOLD)
                self.popup(f"УРОВЕНЬ {a.level}", (150, 220, 255), 1.6)
                self.add_particles(a.x, a.y, 26, GOLD, speed=240, life=0.8, size=3.5)
                if _sfx:
                    _sfx.play("level")

    def dash(self, a, ang):
        """Рывок: короткая неуязвимость-ускорение, кд 1.6 c."""
        if a.dash_cd > 0:
            return
        a.dash_cd = 1.6
        a.dash_t = 0.16
        if _sfx and a is self.player:
            _sfx.play("dash")
        a.dash_ang = ang
        a.vx += math.cos(ang) * 900
        a.vy += math.sin(ang) * 900
        self.add_particles(a.x, a.y, 10, (150, 220, 255), speed=150, life=0.35, size=3,
                           angle=ang + math.pi, spread=0.8)
        if a is self.player:
            self.shake = min(8, self.shake + 2.5)

    # ---------------------------------------------------------------- build
    def cell_of(self, x, y):
        return clamp(int(x // CELL), 0, int(MAP_W // CELL) - 1), clamp(int(y // CELL), 0, int(MAP_H // CELL) - 1)

    def piece_at(self, cx, cy, layer):
        return self.builds.get((cx, cy, layer))

    def place(self, a, cx, cy, layer, mat_kind=None):
        if layer not in BUILD:
            return
        if self.piece_at(cx, cy, layer) or not (1 <= cx < MAP_W // CELL - 1 and 1 <= cy < MAP_H // CELL - 1):
            return
        kind = mat_kind if mat_kind in MATS else getattr(a, "mat_kind", "wood")
        cost = BUILD[layer]["cost"]
        if a.stock.get(kind, 0) < cost:
            kind = "wood" if a.stock.get("wood", 0) >= cost else kind
            if a.stock.get(kind, 0) < cost:
                return
        a.stock[kind] -= cost
        a.mats = sum(a.stock.values())
        color = shade(MAT_COLORS[kind], -0.14) if a.is_bot else MAT_COLORS[kind]
        piece = BuildPiece(layer, cx, cy, a.id, color, self.time)
        piece.mat = kind
        piece.hp = piece.max_hp = BUILD[layer]["hp"] * (1 + MAT_HP_BONUS[kind])
        piece.rot = a.ramp_rot
        self.builds[(cx, cy, layer)] = piece
        if a is self.player:
            self.stats["built"] += 1
        self.add_particles(cx * CELL + CELL / 2, cy * CELL + CELL / 2, 8, (255, 208, 138),
                           speed=130, life=0.35, size=3, grav=120)
        if _sfx:
            _sfx.build()

    def damage_piece(self, piece, amount):
        piece.hp -= amount
        if piece.hp <= 0:
            piece.dead = True
            if _sfx and self.player and dist(piece.cx * CELL, piece.cy * CELL, self.player.x,
                                             self.player.y) < 900:
                _sfx.play("break")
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
        self.level_up_t = max(0.0, self.level_up_t - dt)
        self.hitstop = max(0.0, self.hitstop - dt)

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
        s["timer"] -= dt * getattr(self, "storm_scale", 1.0)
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
            if _sfx:
                _sfx.play("storm")
        elif s["state"] == "shrink":
            s["shrink_t"] += dt * getattr(self, "storm_scale", 1.0)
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
                if s["phase"] >= self.supply_next and self.supply is None:
                    self.supply_next = s["phase"] + 2
                    self.spawn_supply()

        self.storm_tick += dt
        tick = self.storm_tick >= 0.5
        if tick:
            self.storm_tick = 0.0
        for a in self.players:
            if not a.alive:
                continue
            a.in_storm = dist(a.x, a.y, s["x"], s["y"]) > s["r"]
            if tick and a.in_storm and s["dmg"] > 0:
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
        if p.moving and _sfx and p.hp > 0:
            p.step_cd = getattr(p, "step_cd", 0.0) - dt
            if p.step_cd <= 0:
                p.step_cd = 0.27 if sprint else 0.38
                _sfx.play("step")

        p.fire_cd -= dt
        p.dash_cd = max(0.0, p.dash_cd - dt)
        if p.dash_t > 0:
            p.dash_t -= dt
            p.vx = damp(p.vx, math.cos(p.dash_ang) * 900, 14, dt)
            p.vy = damp(p.vy, math.sin(p.dash_ang) * 900, 14, dt)
        p.swing_cd -= dt
        p.swing_t = max(0.0, p.swing_t - dt * 3)
        if p.reloading:
            p.reload_t -= dt
            if p.reload_t <= 0:
                self.finish_reload(p)

        # смена слота оружия и каст расходников
        if p.use_t > 0:
            if inp["fire"]:
                p.use_t = 0.0
                p.use_kind = None
                self.add_text(p.x, p.y - 40, "Прервано", MUTED)
            else:
                p.use_t -= dt
                if p.use_t <= 0:
                    self.finish_use(p)
        if inp.get("switch"):
            other = 1 - p.slot
            if p.weapons[other] is not None:
                p.slot = other
                p.reloading = False
                if _sfx:
                    _sfx.play("switch_gun")
        if inp.get("heal"):
            self.use_item(p, "medkit")
        if inp.get("shieldkit"):
            self.use_item(p, "shield")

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
        if inp.get("mat"):
            i = MATS.index(p.mat_kind)
            p.mat_kind = MATS[(i + 1) % len(MATS)]
            self.add_text(p.x, p.y - 46, MAT_NAMES[p.mat_kind], MAT_COLORS[p.mat_kind])
        if inp.get("dash"):
            self.dash(p, inp["aim"] if not inp["move"] or inp["move"] == [0.0, 0.0]
                      else math.atan2(inp["move"][1], inp["move"][0]))
        if inp["reload"]:
            self.start_reload(p)
        if inp["pickup"]:
            self.try_pickup(p)

        if p.build_mode:
            if inp.get("cursor_world"):
                wx, wy = inp["cursor_world"]
                d = dist(p.x, p.y, wx, wy)
                if d > 230:  # ограничение дальности постройки
                    k = 230 / max(1.0, d)
                    wx, wy = p.x + (wx - p.x) * k, p.y + (wy - p.y) * k
                cx, cy = self.cell_of(wx, wy)
            else:
                cx, cy = self.cell_of(p.x + math.cos(p.angle) * 110, p.y + math.sin(p.angle) * 110)
            self.ghost = (cx, cy)
            if inp["place"]:
                self.place(p, cx, cy, p.build_piece, p.mat_kind)
                inp["place"] = False
            if inp["rotate"] and p.build_piece == "ramp" and p.swing_cd <= 0:
                p.ramp_rot = (p.ramp_rot + 1) % 4
                p.swing_cd = 0.2
            inp["rotate"] = False
        else:
            self.ghost = None
            if p.picking == "weapon":
                if inp["fire"] and p.fire_cd <= 0 and not p.reloading and p.use_t <= 0:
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
                kind = {"tree": "wood", "rock": "stone", "crate": "wood", "barrel": "metal"}.get(pr.kind, "wood")
                got = random.randint(12, 22) if kind == "wood" else random.randint(7, 13)
                a.stock[kind] = min(400, a.stock.get(kind, 0) + got)
                a.mats = sum(a.stock.values())
                self.add_text(a.x, a.y - 30, f"+{got} {MAT_NAMES[kind].lower()}", MAT_COLORS[kind])
                self.add_particles(pr.x, pr.y, 7, (122, 196, 127) if pr.kind == "tree" else (170, 178, 186),
                                   speed=150, life=0.45, size=3, grav=300)
                return

    def try_pickup(self, a):
        sp = self.supply
        if sp and not sp["opened"] and sp["drop"] <= 0.05 and dist(a.x, a.y, sp["x"], sp["y"]) < 74:
            self.open_supply(a)
            return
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
                if _sfx:
                    _sfx.play("chest")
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
            return self.take_weapon(a, item)
        if item.kind == "ammo":
            if a.ammo >= 400:
                return False
            gain = 24 if a.is_bot else 36
            a.ammo = min(400, a.ammo + gain)
            item.taken = True
            if not a.is_bot:
                self.add_text(a.x, a.y - 36, f"+{gain} патронов", GOLD)
                if _sfx:
                    _sfx.play("pickup")
            return True
        kind = "shield" if item.kind == "shield" else "medkit"
        if a.is_bot:
            # боты лечатся сразу, чтобы ИИ не копил бесполезные аптечки
            if kind == "shield":
                if a.shield >= a.max_shield:
                    return False
                a.shield = min(a.max_shield, a.shield + 25)
            else:
                if a.hp >= a.max_hp:
                    return False
                a.hp = min(a.max_hp, a.hp + 50)
            item.taken = True
            return True
        if a.items.get(kind, 0) >= 3:
            return False
        a.items[kind] = a.items.get(kind, 0) + 1
        item.taken = True
        name = "щит" if kind == "shield" else "аптечка"
        self.add_text(a.x, a.y - 36, f"+1 {name} ({a.items[kind]})", BLUE if kind == "shield" else GREEN)
        if _sfx:
            _sfx.play("pickup")
        return True

    def take_weapon(self, a, item):
        """Второй слот, если свободен; иначе заменяем худший ствол."""
        new_w = item.weapon
        if a.is_bot and new_w.score() <= max((w.score() if w else 0) for w in a.weapons):
            return False
        free = next((i for i, w in enumerate(a.weapons) if w is None), None)
        drop = None
        if free is not None:
            a.weapons[free] = new_w
            a.slot = free
        else:
            worst = min(range(2), key=lambda i: a.weapons[i].score())
            if not a.is_bot and new_w.score() < a.weapons[worst].score():
                worst = a.slot  # игрок сам решает, что выбросить
            drop = a.weapons[worst]
            a.weapons[worst] = new_w
            if worst == a.slot:
                drop = None
        item.taken = True
        a.reloading = False
        if drop:
            self.world.loot.append(GroundItem(a.x + random.uniform(-20, 20),
                                              a.y + random.uniform(-10, 24), "weapon", drop))
        if not a.is_bot:
            self.add_text(a.x, a.y - 36, new_w.name, new_w.color)
            if _sfx:
                _sfx.play("pickup")
        return True

    def use_item(self, a, kind=None):
        """Использовать аптечку/щит: 1.5 c каста, прерывается выстрелом."""
        if a.use_t > 0:
            return False
        kind = kind or ("medkit" if a.items.get("medkit", 0) > 0 and a.hp < a.max_hp else "shield")
        if a.items.get(kind, 0) <= 0:
            if not a.is_bot:
                self.add_text(a.x, a.y - 40, "Нет " + ("аптечки" if kind == "medkit" else "щита"), MUTED)
            return False
        if kind == "medkit" and a.hp >= a.max_hp:
            return False
        if kind == "shield" and a.shield >= a.max_shield:
            return False
        a.use_kind = kind
        a.use_t = 1.5
        a.reloading = False
        if not a.is_bot:
            self.add_text(a.x, a.y - 44, "Лечение…", GREEN if kind == "medkit" else BLUE)
        return True

    def finish_use(self, a):
        kind = a.use_kind or "medkit"
        a.use_t = 0.0
        a.use_kind = None
        if a.items.get(kind, 0) <= 0:
            return
        a.items[kind] -= 1
        if kind == "shield":
            a.shield = min(a.max_shield, a.shield + 50)
        else:
            a.hp = min(a.max_hp, a.hp + 65)
        self.add_particles(a.x, a.y, 14, BLUE if kind == "shield" else GREEN,
                           speed=110, life=0.6, size=3, grav=-90)
        if a is self.player:
            self.add_text(a.x, a.y - 40, "+50 щита" if kind == "shield" else "+65 HP",
                          BLUE if kind == "shield" else GREEN)
            if _sfx:
                _sfx.play("pickup")

    def update_loot(self, dt):
        if self.supply:
            sp = self.supply
            if sp["drop"] > 0:
                sp["drop"] = max(0.0, sp["drop"] - dt * 0.5)
            sp["bob"] += dt * 2.4
            if not sp["opened"]:
                for b in self.players:
                    if b.alive and not b.is_bot and dist(b.x, b.y, sp["x"], sp["y"]) < 70                             and sp["drop"] <= 0.05:
                        self.open_supply(b)
                        break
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
            dmg = b.damage * (1 - b.falloff * frac * 0.75)
            crit = random.random() < (0.22 if b.owner == 0 else 0.14)
            if crit:
                dmg *= HITZONE_MULT["head"]
                if b.owner == 0:
                    self.stats["headshots"] += 1
                    self.add_text(hx, hy - 26, "КРИТ!", GOLD)
                    if _sfx:
                        _sfx.play("hit")
            self.apply_damage(hit_actor, dmg, b.owner, "bullet", hx, hy)
            self.add_particles(hx, hy, 6, (255, 138, 128), speed=150, life=0.3, size=2.4,
                               angle=math.atan2(-ny, -nx), spread=0.9)
            if _sfx and hit_actor is self.player:
                _sfx.play("hit")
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
            scan = getattr(b, "scan_t", 0.0) - dt
            b.scan_t = scan
            refresh = scan <= 0
            if refresh:
                b.scan_t = 0.18 + (b.id % 5) * 0.02  # разносим проверки по кадрам
            for other in self.players:
                if other is b or not other.alive:
                    continue
                d2 = (other.x - b.x) ** 2 + (other.y - b.y) ** 2
                if d2 >= best:
                    continue
                if other is b.enemy and d2 < (620 * 1.7) ** 2:
                    best, enemy = d2, other  # уже видели — не перепроверяем линию видимости
                    continue
                if not refresh:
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

            if self.alive_count <= 9 and b.mode != "fight":
                nearest, nd = None, 1e18
                for other in self.players:
                    if other is b or not other.alive:
                        continue
                    d2 = (other.x - b.x) ** 2 + (other.y - b.y) ** 2
                    if d2 < nd:
                        nd, nearest = d2, other
                b.hunt_t = getattr(b, "hunt_t", 0.0) - dt
                if nearest and b.hunt_t <= 0:
                    b.mode = "hunt"
                    b.target = (nearest.x, nearest.y)
                    b.hunt_t = 2.5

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
                    if b.ammo < 12 and not b.loot_target:
                        for item in self.world.loot:
                            if item.taken or item.kind != "ammo":
                                continue
                            d2 = (item.x - b.x) ** 2 + (item.y - b.y) ** 2
                            if d2 < 560 ** 2:
                                b.loot_target = item
                                break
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
                if b.weapon and (b.weapon.ammo <= 0 or (b.weapon.ammo < b.weapon.mag * 0.25 and b.ammo > 0)):
                    self.start_reload(b)
            if b.reloading:
                b.reload_t -= dt
                if b.reload_t <= 0:
                    self.finish_reload(b)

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
            self.record_match()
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
                self.record_match()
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
        self.volume = 0.7
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init(frequency=22050, size=-16, channels=1, buffer=512)
            self.enabled = pygame.mixer.get_init() is not None
        except Exception:
            self.enabled = False
        self.sounds = {}
        if self.enabled:
            self.sounds["pistol"] = self._gun(0.09, 0.10, 1400)
            self.sounds["deagle"] = self._gun(0.16, 0.06, 900)
            self.sounds["smg"] = self._gun(0.06, 0.16, 2200)
            self.sounds["rifle"] = self._gun(0.10, 0.11, 1700)
            self.sounds["shotgun"] = self._gun(0.24, 0.05, 700)
            self.sounds["sniper"] = self._gun(0.38, 0.03, 520)
            self.sounds["lmg"] = self._gun(0.08, 0.14, 1900)
            self.sounds["build"] = self._thunk()
            self.sounds["break"] = self._noise(0.22, 0.22, 300)
            self.sounds["pickup"] = self._arp([784, 1046], 0.09, 0.16)
            self.sounds["chest"] = self._arp([523, 659, 784, 1046], 0.1, 0.2)
            self.sounds["hit"] = self._tone(1200, 500, 0.05, 0.18)
            self.sounds["kill"] = self._arp([659, 880, 1174], 0.08, 0.22)
            self.sounds["level"] = self._arp([523, 659, 784, 1046, 1318], 0.1, 0.22)
            self.sounds["dash"] = self._noise(0.16, 0.3, 900)
            self.sounds["storm"] = self._tone(180, 90, 0.6, 0.16)
            self.sounds["step"] = self._noise(0.06, 0.10, 420)
            self.sounds["switch_gun"] = self._noise(0.09, 0.18, 1200)
            self.sounds["heal"] = self._arp([392, 523], 0.12, 0.15)
            self.sounds["lose"] = self._tone(300, 90, 0.5)
            self.sounds["win"] = self._arp([523, 659, 784, 1046], 0.18, 0.22)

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

    def set_volume(self, volume):
        self.volume = clamp(volume, 0.0, 1.0)
        try:
            ch = getattr(self, "_amb_channel", None)
            if ch:
                ch.set_volume(0.55 * self.volume)
        except Exception:
            pass

    def start_ambient(self):
        """Тихий ветер фоном: держит тишину «живой», без внешних файлов."""
        if not self.enabled or "_amb" in self.sounds:
            return
        import array
        rate = 22050
        dur = 6.0
        n = int(rate * dur)
        data = array.array("h")
        prev = 0.0
        k = 1 - math.exp(-2 * math.pi * 260 / rate)
        for i in range(n):
            t = i / n
            fade = min(1.0, t * 6) * min(1.0, (1 - t) * 6)
            wob = 0.6 + 0.4 * math.sin(2 * math.pi * 0.17 * i / rate)
            prev += k * (random.uniform(-1, 1) - prev)
            data.append(int(32767 * 0.055 * fade * wob * prev))
        snd = pygame.mixer.Sound(buffer=data.tobytes())
        self.sounds["_amb"] = snd
        ch = snd.play(loops=-1)
        ch.set_volume(0.55 * getattr(self, "volume", 0.7))
        self._amb_channel = ch

    def stop_ambient(self):
        ch = getattr(self, "_amb_channel", None)
        if ch:
            ch.fadeout(400)

    def _gun(self, dur, brightness, cutoff):
        """Выстрел: шум + низкий удар + затухание по экспоненте (низкочастотный фильтр)."""
        import array
        rate = 22050
        n = int(rate * dur)
        data = array.array("h")
        prev = 0.0
        k = 1 - math.exp(-2 * math.pi * cutoff / rate)
        for i in range(n):
            t = i / n
            env = math.exp(-4.2 * t) * max(0.0, 1 - t) ** 0.4
            noise = random.uniform(-1, 1)
            prev += k * (noise - prev)
            body = math.sin(2 * math.pi * (120 - 60 * t) * (i / rate)) * 0.5
            data.append(int(32767 * clamp(brightness * env * (prev + body), -1, 1)))
        return pygame.mixer.Sound(buffer=data.tobytes())

    def _noise(self, dur, vol, cutoff):
        import array
        rate = 22050
        n = int(rate * dur)
        data = array.array("h")
        prev = 0.0
        k = 1 - math.exp(-2 * math.pi * cutoff / rate)
        for i in range(n):
            env = max(0.0, 1 - i / n) ** 1.6
            prev += k * (random.uniform(-1, 1) - prev)
            data.append(int(32767 * vol * env * prev))
        return pygame.mixer.Sound(buffer=data.tobytes())

    def _thunk(self):
        import array
        rate = 22050
        dur = 0.14
        n = int(rate * dur)
        data = array.array("h")
        for i in range(n):
            t = i / rate
            env = max(0.0, 1 - i / n) ** 2.4
            s = math.sin(2 * math.pi * 210 * t) * 0.6 + math.sin(2 * math.pi * 132 * t) * 0.4
            data.append(int(32767 * 0.24 * env * s))
        return pygame.mixer.Sound(buffer=data.tobytes())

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

    def _arp(self, notes, dur=0.18, volume=0.22):
        import array
        rate = 22050
        n = int(rate * dur)
        data = array.array("h")
        for f in notes:
            for i in range(n):
                t = i / rate
                env = max(0.0, 1.0 - i / n) ** 2
                data.append(int(32767 * volume * env * math.sin(2 * math.pi * f * t)))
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
        s.set_volume(vol * 0.9 * getattr(self, "volume", 0.7))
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
        self.dash = False
        self.mat = False
        self.switch = False
        self.heal = False
        self.shieldkit = False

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
        elif k == pygame.K_3:
            self.switch = True
        elif k == pygame.K_g:
            self.heal = True
        elif k == pygame.K_h:
            self.shieldkit = True
        elif k == pygame.K_q:
            self.piece = "wall"
        elif k == pygame.K_e:
            self.piece = "floor"
        elif k == pygame.K_c:
            self.piece = "ramp"
        elif k == pygame.K_z:
            self.piece = "cone"
        elif k == pygame.K_r:
            self.reload = True
        elif k == pygame.K_f:
            self.pickup = True
        elif k in (pygame.K_SPACE, pygame.K_LCTRL, pygame.K_RCTRL):
            self.dash = True
        elif k == pygame.K_x:
            self.mat = True

    def consume(self):
        self.build_toggle = self.pickaxe = self.gun = False
        self.reload = self.pickup = False
        self.piece = None
        self.place = False
        self.dash = False
        self.mat = False
        self.switch = self.heal = self.shieldkit = False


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
        self._vignette = None
        self._storm_overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        self._lights = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        self.flash_sprites = []
        self.flash_bolts = []
        self.widgets = []

    def _render_ground(self):
        """Pre-render the map background once (grass, lakes, roads, buildings)."""
        world = self.world_for
        surf = pygame.Surface((MAP_W, MAP_H))
        surf.fill((96, 166, 88))
        rnd = random.Random(world.seed)
        # крупные пятна биома
        for _ in range(140):
            cx, cy = rnd.randrange(MAP_W), rnd.randrange(MAP_H)
            r = rnd.randint(120, 420)
            tone = rnd.choice(((88, 158, 80), (110, 180, 98), (82, 146, 84), (120, 178, 92)))
            blob = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
            pygame.draw.circle(blob, (*tone, 70), (r, r), r)
            surf.blit(blob, (cx - r, cy - r))
        # сетка травы
        for gx in range(0, MAP_W, 34):
            for gy in range(0, MAP_H, 34):
                if rnd.random() < 0.55:
                    x = gx + rnd.randint(-8, 8)
                    y = gy + rnd.randint(-8, 8)
                    c = (rnd.choice(((70, 132, 70), (150, 202, 120), (86, 150, 84))))
                    pygame.draw.line(surf, c, (x, y), (x + rnd.randint(-2, 2), y - rnd.randint(3, 7)))
        # редкие цветы и камешки
        for _ in range(520):
            x, y = rnd.randrange(MAP_W), rnd.randrange(MAP_H)
            if rnd.random() < 0.55:
                col = rnd.choice(((232, 226, 170), (236, 186, 200), (200, 212, 240)))
                pygame.draw.circle(surf, col, (x, y), 2)
            else:
                pygame.draw.circle(surf, (146, 150, 138), (x, y), rnd.randint(2, 4))
        for zx, zy, zr, _ in world.zones:
            glow = pygame.Surface((zr * 2, zr * 2), pygame.SRCALPHA)
            for k in range(3):
                pygame.draw.circle(glow, (150, 210, 140, 14), (zr, zr), int(zr * (1 - k * 0.22)))
            surf.blit(glow, (zx - zr, zy - zr))
        for lx, ly, lr in world.lakes:
            pygame.draw.circle(surf, (203, 189, 147), (lx, ly), lr + 6)
            pygame.draw.circle(surf, (58, 144, 189), (lx, ly), lr)
            pygame.draw.circle(surf, (99, 179, 214), (lx, ly), lr, 4)
        # тропинки-дороги: связываем локации в маршрутную сеть
        road = pygame.Surface((MAP_W, MAP_H), pygame.SRCALPHA)
        pts = [(z[0], z[1]) for z in world.zones]
        for i in range(len(pts)):
            for j in range(i + 1, len(pts)):
                if dist(*pts[i], *pts[j]) < 900:
                    pygame.draw.line(road, (214, 200, 164, 130), pts[i], pts[j], 22)
        surf.blit(road, (0, 0))
        for b in world.buildings:
            pygame.draw.rect(surf, (215, 201, 177), (b.x, b.y, b.w, b.h))
            pygame.draw.rect(surf, (160, 140, 108), (b.x, b.y, b.w, b.h), 3)
            # черепица/доски внутри здания
            for tx in range(b.x + 8, b.x + b.w - 8, 26):
                pygame.draw.line(surf, (196, 182, 158), (tx, b.y + 6), (tx, b.y + b.h - 6), 1)
        for lx, ly, name in getattr(world, "landmarks", []):
            ring = pygame.Surface((360, 360), pygame.SRCALPHA)
            pygame.draw.circle(ring, (222, 204, 164, 60), (180, 180), 150, 4)
            pygame.draw.circle(ring, (222, 204, 164, 44), (180, 180), 112, 3)
            surf.blit(ring, (lx - 180, ly - 180))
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
        # виджеты живут поверх всего кадра (урон, киллфид, попапы, метки урона)
        self.widgets = []
        screen.fill((26, 52, 33))
        ox, oy = cam.to_screen(0, 0)
        screen.blit(self.ground, (ox, oy))
        self.draw_storm(game, cam)
        self.draw_loot(game, cam)
        self.draw_builds(game, cam, under=True)
        self.draw_props(game, cam, max_y=game.player.y if game.player else MAP_H)
        self.draw_buildings(game, cam)
        self.draw_builds(game, cam, under=False)
        if game.player and game.player.alive:
            psx, psy = cam.to_screen(game.player.x, game.player.y)
            spot = pygame.Surface((120, 120), pygame.SRCALPHA)
            pygame.draw.circle(spot, (255, 255, 255, 16), (60, 60), 56)
            self.screen.blit(spot, (psx - 60, psy - 60))
        if game.player and game.player.alive and game.player.build_mode:
            self.draw_ghost(game, cam)
        self.draw_actors(game, cam)
        self.draw_bullets(game, cam)
        self.draw_particles(game, cam)
        self.draw_texts(game, cam)
        self.draw_lighting(game, cam)
        self.draw_hud(game, mouse_screen)
        self.draw_widgets(game, cam)

    def draw_storm(self, game, cam):
        s = game.storm
        cx, cy = cam.to_screen(s["x"], s["y"])
        overlay = self._storm_overlay
        overlay.fill((104, 58, 196, 92))
        pygame.draw.circle(overlay, (0, 0, 0, 0), (int(cx), int(cy)), int(s["r"]))
        for i, (wdt, alpha) in enumerate(((14, 26), (8, 44), (3, 90))):
            pygame.draw.circle(overlay, (196, 156, 255, alpha), (int(cx), int(cy)), int(s["r"] + i * 2), wdt)
        self.screen.blit(overlay, (0, 0))
        pygame.draw.circle(self.screen, (206, 176, 255), (int(cx), int(cy)), int(s["r"]), 3)
        tx, ty = cam.to_screen(s["tx"], s["ty"])
        # пунктир будущего круга
        steps = max(36, int(s["tr"] / 26))
        for i in range(steps):
            if i % 2:
                continue
            a0 = i / steps * math.tau
            a1 = (i + 1) / steps * math.tau
            pygame.draw.line(self.screen, (240, 232, 255),
                             (tx + math.cos(a0) * s["tr"], ty + math.sin(a0) * s["tr"]),
                             (tx + math.cos(a1) * s["tr"], ty + math.sin(a1) * s["tr"]), 2)
        # молнии в штормовой зоне
        if s["state"] == "shrink" and random.random() < 0.14:
            a = random.uniform(0, math.tau)
            d = random.uniform(s["r"] * 0.9, s["r"] * 1.9)
            lx, ly = cx + math.cos(a) * d, cy + math.sin(a) * d
            pts = [(lx, ly)]
            for k in range(5):
                pts.append((pts[-1][0] + random.uniform(-26, 26), pts[-1][1] + random.uniform(18, 40)))
            pygame.draw.lines(self.screen, (236, 226, 255), False, pts, 3)
            self.flash_bolts.append(pts)

    def draw_lighting(self, game, cam):
        """Мягкий свет: тёмная виньетка + свет от выстрелов, сундуков и рамп."""
        dark = self._vignette if self._vignette else self._build_vignette()
        self.screen.blit(dark, (0, 0))
        lights = self._lights
        lights.fill((0, 0, 0, 0))
        drew = False
        for b in game.bullets[-40:]:
            sx, sy = cam.to_screen(b.x, b.y)
            if -40 < sx < WIDTH + 40 and -40 < sy < HEIGHT + 40:
                pygame.draw.circle(lights, (*b.color, 46), (int(sx), int(sy)), 26)
                drew = True
        for c in game.world.chests:
            if c.opened:
                continue
            sx, sy = cam.to_screen(c.x, c.y)
            if -60 < sx < WIDTH + 60 and -60 < sy < HEIGHT + 60:
                pulse = 0.6 + 0.4 * math.sin(game.time * 2.2 + c.x)
                pygame.draw.circle(lights, (255, 208, 120, int(28 * pulse)), (int(sx), int(sy)), 52)
                drew = True
        for a in game.players:
            if not a.alive:
                continue
            sx, sy = cam.to_screen(a.x, a.y)
            if -60 < sx < WIDTH + 60 and -60 < sy < HEIGHT + 60:
                pygame.draw.circle(lights, (255, 255, 255, 10), (int(sx), int(sy)), 60)
                drew = True
        if drew:
            self.screen.blit(lights, (0, 0))
        # вспышки выстрелов
        for p in self.flash_sprites:
            p.life -= 1
        self.flash_sprites = [p for p in self.flash_sprites if p.life > 0]

    def _build_vignette(self):
        surf = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        for i in range(22):
            a = int(58 * (1 - i / 22) ** 2.2)
            pygame.draw.rect(surf, (4, 8, 16, a), (i * 6, i * 4, WIDTH - i * 12, HEIGHT - i * 8), width=7)
        self._vignette = surf
        return surf

    def draw_loot(self, game, cam):
        for item in game.world.loot:
            if item.taken:
                continue
            sx, sy = cam.to_screen(item.x, item.y + math.sin(item.bob) * 2.5)
            if not (-30 < sx < WIDTH + 30 and -30 < sy < HEIGHT + 30):
                continue
            if item.weapon:
                col = item.weapon.color
                glow = pygame.Surface((44, 44), pygame.SRCALPHA)
                pygame.draw.circle(glow, (*col, 40), (22, 22), 21)
                self.screen.blit(glow, (sx - 22, sy - 22))
                pygame.draw.circle(self.screen, shade(col, -0.55), (int(sx), int(sy)), 14, 2)
                pygame.draw.rect(self.screen, col, (int(sx) - 12, int(sy) - 3, 24, 6), border_radius=3)
                pygame.draw.circle(self.screen, WHITE, (int(sx), int(sy)), 2)
                tag = item.weapon.short
                if rarity(item.weapon.rarity)[0] in ("epic", "legendary"):
                    tag = "★ " + tag
                self.fonts.tiny_badge(self.screen, tag, int(sx), int(sy) + 20, col)
            elif item.kind == "ammo":
                pygame.draw.rect(self.screen, (60, 46, 20), (int(sx) - 11, int(sy) - 8, 22, 16), border_radius=3)
                pygame.draw.rect(self.screen, GOLD, (int(sx) - 9, int(sy) - 6, 18, 12), border_radius=2)
                pygame.draw.line(self.screen, (120, 90, 20), (int(sx) - 5, int(sy) - 6),
                                 (int(sx) - 5, int(sy) + 6), 2)
                pygame.draw.line(self.screen, (120, 90, 20), (int(sx) + 1, int(sy) - 6),
                                 (int(sx) + 1, int(sy) + 6), 2)
            else:
                col = item.color
                pygame.draw.circle(self.screen, col, (int(sx), int(sy)), 9)
                pygame.draw.circle(self.screen, WHITE, (int(sx), int(sy)), 9, 2)
        sp = game.supply
        if sp and not sp["opened"]:
            sx, sy = cam.to_screen(sp["x"], sp["y"])
            drop = sp["drop"]
            sy -= drop * 620
            if -200 < sx < WIDTH + 200 and -700 < sy < HEIGHT + 200:
                shadow = sp["drop"]
                self.draw_shadow(sx, cam.to_screen(sp["x"], sp["y"])[1] + 12, int(30 * (1 - drop * 0.5)),
                                 int(12 * (1 - drop * 0.5)), int(90 * (1 - shadow)))
                if drop > 0:  # парашют
                    pygame.draw.arc(self.screen, (240, 240, 250), (sx - 46, sy - 96, 92, 78), 0, math.pi, 4)
                    pygame.draw.polygon(self.screen, (222, 226, 238), [(sx - 46, sy - 58),
                                                                      (sx - 20, sy - 44),
                                                                      (sx, sy - 58),
                                                                      (sx + 20, sy - 44),
                                                                      (sx + 46, sy - 58)])
                    pygame.draw.line(self.screen, (180, 186, 200), (sx - 30, sy - 20), (sx - 22, sy), 2)
                    pygame.draw.line(self.screen, (180, 186, 200), (sx + 30, sy - 20), (sx + 22, sy), 2)
                pulse = 0.5 + 0.5 * math.sin(game.time * 4 + sp["bob"])
                glow = pygame.Surface((150, 150), pygame.SRCALPHA)
                pygame.draw.circle(glow, (255, 209, 102, int(60 + 40 * pulse)), (75, 75), 60)
                self.screen.blit(glow, (sx - 75, sy - 75))
                pygame.draw.rect(self.screen, (74, 58, 28), (int(sx) - 32, int(sy) - 24, 64, 48), border_radius=8)
                pygame.draw.rect(self.screen, (255, 196, 66), (int(sx) - 28, int(sy) - 20, 56, 40), border_radius=6)
                pygame.draw.rect(self.screen, (255, 236, 180), (int(sx) - 28, int(sy) - 20, 56, 8), border_radius=4)
                self.fonts.tiny_badge(self.screen, "АЭРОДРОП", int(sx), int(sy) - 44, GOLD)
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
                if p.mat == "metal":
                    pygame.draw.line(surf, (235, 248, 255), (6, 6), (CELL - 10, 6), 2)
                elif p.mat == "stone":
                    pygame.draw.circle(surf, shade(base, 0.18), (int(CELL * 0.3), int(CELL * 0.45)), 5)
                    pygame.draw.circle(surf, shade(base, 0.18), (int(CELL * 0.66), int(CELL * 0.28)), 4)
                self.screen.blit(surf, (sx, sy))
                if p.hp < p.max_hp:
                    k = p.hp / p.max_hp
                    pygame.draw.rect(self.screen, (42, 33, 24), (sx + 6, sy + CELL - 14, CELL - 12, 5))
                    pygame.draw.rect(self.screen, (255, 120, 90), (sx + 6, sy + CELL - 14, (CELL - 12) * k, 5))
        for p in list(game.builds.values()):
            if p.dead or p.layer != "cone":
                continue
            sx, sy = cam.to_screen(p.cx * CELL, p.cy * CELL)
            if not (-CELL < sx < WIDTH + CELL and -CELL < sy < HEIGHT + CELL):
                continue
            dome = pygame.Surface((CELL + 8, CELL + 8), pygame.SRCALPHA)
            pygame.draw.circle(dome, shade(p.color, 0.22), (int(CELL / 2) + 4, int(CELL / 2) + 4),
                               int(CELL * 0.56))
            pygame.draw.circle(dome, shade(p.color, -0.45), (int(CELL / 2) + 4, int(CELL / 2) + 4),
                               int(CELL * 0.56), 3)
            pygame.draw.circle(dome, (255, 255, 255, 60), (int(CELL * 0.36), int(CELL * 0.34)),
                               int(CELL * 0.18))
            self.screen.blit(dome, (sx - 4, sy - 4))
            if p.hp < p.max_hp:
                k = p.hp / p.max_hp
                pygame.draw.rect(self.screen, (30, 34, 42), (sx + 6, sy + CELL - 12, CELL - 12, 5))
                pygame.draw.rect(self.screen, (255, 120, 90), (sx + 6, sy + CELL - 12, (CELL - 12) * k, 5))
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
                sway = math.sin(game.time * 1.4 + p.sway) * 2.6
                self.draw_shadow(sx + 4, sy + p.r * 0.9, int(p.r * 1.1), int(p.r * 0.42), 66)
                pygame.draw.rect(self.screen, (96, 66, 38), (sx - 4, sy + p.r * 0.2, 8, p.r * 0.75))
                pygame.draw.rect(self.screen, (124, 88, 52), (sx - 4, sy + p.r * 0.2, 3, p.r * 0.75))
                for k, (dx, dy, rr, amt) in enumerate(((0.12, 0.1, 1.0, -0.28), (-0.06, -0.02, 0.94, 0.0),
                                                       (-0.3, -0.34, 0.55, 0.26))):
                    pygame.draw.circle(self.screen, shade(p.color, amt),
                                       (int(sx + dx * p.r + sway * (0.4 + k * 0.3)),
                                        int(sy + dy * p.r - p.r * 0.25)), int(p.r * rr))
                if p.hp < p.max_hp:
                    pygame.draw.rect(self.screen, (30, 40, 28), (sx - p.r * 0.5, sy - p.r * 1.3, p.r, 4))
                    pygame.draw.rect(self.screen, (150, 220, 130),
                                     (sx - p.r * 0.5, sy - p.r * 1.3, p.r * (p.hp / p.max_hp), 4))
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
                shadow = pygame.Surface((ww + 10, wh + 16), pygame.SRCALPHA)
                pygame.draw.rect(shadow, (20, 26, 16, 60), (0, 6, ww + 8, wh + 8))
                self.screen.blit(shadow, (sx - 2, sy - 4))
                pygame.draw.rect(self.screen, (198, 176, 142), (sx, sy, ww, wh))
                pygame.draw.rect(self.screen, (222, 203, 172), (sx, sy, ww, max(3, wh * 0.35)))
                pygame.draw.rect(self.screen, (86, 70, 50), (sx, sy, ww, wh), 2)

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

    def draw_shadow(self, sx, sy, rx, ry, alpha=70):
        surf = pygame.Surface((rx * 2, ry * 2), pygame.SRCALPHA)
        pygame.draw.ellipse(surf, (6, 14, 10, alpha), (0, 0, rx * 2, ry * 2))
        self.screen.blit(surf, (sx - rx, sy - ry))

    def draw_actor(self, game, cam, a):
        sx, sy = cam.to_screen(a.x, a.y)
        if not (-90 < sx < WIDTH + 90 and -90 < sy < HEIGHT + 90):
            return
        r = a.r
        step = math.sin(a.step_phase * 2)
        bob = step * (2.4 if a.moving else 0.4)
        bob -= 3 if a.dash_t > 0 else 0
        sy += bob
        # направление взгляда
        ang = a.angle
        fx, fy = math.cos(ang), math.sin(ang)
        px, py = -fy, fx  # перпендикуляр

        self.draw_shadow(sx, cam.to_screen(a.x, a.y)[1] + r * 0.75, int(r * 1.15), int(r * 0.5), 76)

        # ноги
        if a.moving:
            for side in (-1, 1):
                k = step * side * 5
                lx = sx + px * side * r * 0.4 + fx * k
                ly = sy + py * side * r * 0.4 + r * 0.85 + fy * k * 0.4
                pygame.draw.line(self.screen, shade(a.skin_main, -0.65), (sx + px * side * r * 0.35, sy + r * 0.35),
                                 (lx, ly), 6)
                pygame.draw.circle(self.screen, (38, 44, 58), (int(lx), int(ly)), 4)

        # рюкзак
        bx, by = sx - fx * r * 0.75, sy - fy * r * 0.75 + 2
        pygame.draw.circle(self.screen, shade(a.skin_main, -0.5), (int(bx), int(by)), int(r * 0.52))

        # корпус
        pygame.draw.circle(self.screen, shade(a.skin_main, -0.55), (int(sx), int(sy)), int(r) + 3)
        pygame.draw.circle(self.screen, a.skin_main, (int(sx), int(sy)), int(r))
        # блик сверху-слева
        pygame.draw.circle(self.screen, shade(a.skin_main, 0.28),
                           (int(sx - r * 0.3), int(sy - r * 0.34)), int(r * 0.45))
        # ремень/жилет
        pygame.draw.line(self.screen, shade(a.skin_main, -0.3),
                         (sx + px * r * 0.7, sy + py * r * 0.7), (sx - px * r * 0.7, sy - py * r * 0.7), 3)

        # руки с оружием
        hand_x, hand_y = sx + fx * (r * 0.95) + px * r * 0.5, sy + fy * (r * 0.95) + py * r * 0.5
        if a.weapon:
            reach = 24 + a.weapon.length * 0.55
            wx, wy = sx + fx * reach, sy + fy * reach
            pygame.draw.line(self.screen, shade(a.skin_main, -0.35), (hand_x, hand_y), (wx, wy), 8)
            pygame.draw.line(self.screen, (34, 40, 52), (hand_x, hand_y), (wx, wy), 5)
            pygame.draw.line(self.screen, a.weapon.color, (hand_x + fx * 6, hand_y + fy * 6),
                             (wx, wy), 2)
        else:
            pygame.draw.circle(self.screen, shade(a.skin_main, -0.2), (int(hand_x), int(hand_y)), 5)

        # голова/шлем
        hx, hy = sx + fx * r * 0.35, sy + fy * r * 0.35 - 2
        pygame.draw.circle(self.screen, shade(a.skin_main, -0.62), (int(hx), int(hy)), int(r * 0.62))
        pygame.draw.arc(self.screen, a.skin[1], (hx - r * 0.62, hy - r * 0.62, r * 1.24, r * 1.24),
                        ang - 1.1, ang + 1.1, 4)
        # визор
        vx, vy = hx + fx * r * 0.34, hy + fy * r * 0.34
        pygame.draw.circle(self.screen, (150, 220, 255) if a is game.player else (255, 205, 130),
                           (int(vx), int(vy)), int(r * 0.2))

        if a is game.player:
            pulse = 0.5 + 0.5 * math.sin(game.time * 3.4)
            ring = pygame.Surface((int(r * 4), int(r * 4)), pygame.SRCALPHA)
            col = (140, 230, 255, int(120 + 80 * pulse))
            pygame.draw.circle(ring, col, (int(r * 2), int(r * 2)), int(r * 1.55 + pulse * 2), 3)
            self.screen.blit(ring, (sx - r * 2, sy - r * 2))
            tag = self.fonts.tiny.render("ТЫ", True, (12, 20, 32))
            badge = pygame.Surface((tag.get_width() + 10, 15), pygame.SRCALPHA)
            pygame.draw.rect(badge, (150, 226, 255, 235), (0, 0, badge.get_width(), 15), border_radius=7)
            badge.blit(tag, (5, 1))
            self.screen.blit(badge, (sx - badge.get_width() / 2, sy + r + 8))

        if a.hurt_t > 0:
            over = pygame.Surface((int(r * 4), int(r * 4)), pygame.SRCALPHA)
            pygame.draw.circle(over, (255, 255, 255, int(min(1.0, a.hurt_t) * 210)),
                               (int(r * 2), int(r * 2)), int(r))
            self.screen.blit(over, (sx - r * 2, sy - r * 2))

        if a is not game.player:
            bw = 46
            by_ = sy - r - 26
            self.draw_shadow(sx, by_ + 4, bw // 2 + 2, 5, 60)
            pygame.draw.rect(self.screen, (10, 14, 22), (sx - bw / 2 - 1, by_ - 1, bw + 2, 8), border_radius=4)
            pygame.draw.rect(self.screen, RED, (sx - bw / 2, by_, bw * clamp(a.hp / a.max_hp, 0, 1), 6),
                             border_radius=3)
            if a.shield > 0:
                pygame.draw.rect(self.screen, BLUE, (sx - bw / 2, by_ - 5,
                                                     bw * clamp(a.shield / a.max_shield, 0, 1), 3),
                                 border_radius=2)
            label = self.fonts.tiny.render(a.name, True, (222, 232, 244))
            shadow_lbl = self.fonts.tiny.render(a.name, True, (0, 0, 0))
            self.screen.blit(shadow_lbl, (sx - label.get_width() / 2 + 1, by_ - 31))
            self.screen.blit(label, (sx - label.get_width() / 2, by_ - 32))

    def draw_actors(self, game, cam):
        actors = [a for a in game.players if a.alive]
        actors.sort(key=lambda a: a.y)
        for a in actors:
            self.draw_actor(game, cam, a)

    def draw_bullets(self, game, cam):
        for b in game.bullets:
            sx, sy = cam.to_screen(b.x, b.y)
            if not (-60 < sx < WIDTH + 60 and -60 < sy < HEIGHT + 60):
                continue
            tx, ty = sx - b.vx * 0.012, sy - b.vy * 0.012
            halo = pygame.Surface((26, 26), pygame.SRCALPHA)
            pygame.draw.circle(halo, (*b.color, 60), (13, 13), 11 if b.big else 8)
            self.screen.blit(halo, (sx - 13, sy - 13))
            pygame.draw.line(self.screen, shade(b.color, 0.55), (tx, ty), (sx, sy),
                             5 if b.big else 3)
            pygame.draw.line(self.screen, WHITE, ((tx + sx) / 2, (ty + sy) / 2), (sx, sy),
                             2 if b.big else 1)

    def draw_particles(self, game, cam):
        for p in game.particles:
            sx, sy = cam.to_screen(p.x, p.y)
            if not (-20 < sx < WIDTH + 20 and -20 < sy < HEIGHT + 20):
                continue
            a = max(0.0, p.life / p.max_life)
            size = max(1.0, p.size * (0.4 + a * 0.6))
            if size < 2.5:
                pygame.draw.circle(self.screen, shade(p.color, -0.3 * (1 - a)), (int(sx), int(sy)), int(size))
            else:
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
    @staticmethod
    def xp_need(game, p):
        return game.XP_PER_LEVEL * p.level

    # ---------------------------------------------------------------- виджеты
    def add_widget(self, kind, life, draw_fn):
        self.widgets.append((kind, life, draw_fn))

    def draw_widgets(self, game, cam):
        dt = 1 / FPS
        alive = []
        for kind, life, fn in self.widgets:
            if kind == "time":
                life -= dt
                if life > 0:
                    fn(life)
                    alive.append((kind, life, fn))
            else:
                fn(life)
                alive.append((kind, life, fn))
        self.widgets = alive

        # цифры урона над головами
        now = game.time
        for dmg in game.damage_numbers:
            age = now - dmg["t"]
            k = clamp(1 - age / 0.85, 0, 1)
            if k <= 0:
                continue
            ax, ay = cam.to_screen(dmg["x"], dmg["y"])
            ay -= 14 + (1 - k) * 34
            col = GOLD if dmg["crit"] else (255, 236, 226)
            text = str(int(dmg["amount"]))
            font = self.fonts.mid if dmg["crit"] else self.fonts.small
            surf = font.render(text, True, col)
            surf.set_alpha(int(255 * k))
            shadow = font.render(text, True, (30, 10, 10))
            shadow.set_alpha(int(160 * k))
            size = 1 + (1.5 if dmg["crit"] else 0)
            x = ax - surf.get_width() / 2
            self.screen.blit(shadow, (x + int(size), ay + int(size)))
            self.screen.blit(surf, (x, ay))
        game.damage_numbers = [d for d in game.damage_numbers if now - d["t"] < 0.9]

        # метки урона у краёв: откуда прилетает
        for mark in list(game.hit_marks):
            age = now - mark["t"]
            k = clamp(1 - age / 0.7, 0, 1)
            if k <= 0:
                continue
            if game.player:
                px, py = game.player.x, game.player.y
                ang = math.atan2(mark["y"] - py, mark["x"] - px)
                cx = WIDTH / 2 + math.cos(ang) * (HEIGHT * 0.36)
                cy = HEIGHT / 2 + math.sin(ang) * (HEIGHT * 0.36)
                alpha = int(200 * k)
                arc = pygame.Surface((160, 160), pygame.SRCALPHA)
                pygame.draw.arc(arc, (255, 120, 110, alpha), (0, 0, 160, 160), ang - 0.35, ang + 0.35, 9)
                self.screen.blit(arc, (cx - 80, cy - 80))
        game.hit_marks = [m for m in game.hit_marks if now - m["t"] < 0.75]

        # киллфид справа под мини-картой
        y = 20 + 190 + 52
        for entry in game.kill_feed:
            age = now - entry["t"]
            k = clamp(1 - age / 3.2, 0, 1)
            if k <= 0:
                continue
            text = entry["text"]
            surf = self.fonts.small.render(text, True, entry["color"])
            surf.set_alpha(int(255 * min(1.0, k * 2)))
            panel = pygame.Surface((surf.get_width() + 22, 26), pygame.SRCALPHA)
            pygame.draw.rect(panel, (10, 16, 26, int(165 * min(1.0, k * 2))),
                             (0, 0, panel.get_width(), 26), border_radius=7)
            pygame.draw.rect(panel, (*entry["color"], int(90 * k)), (0, 0, panel.get_width(), 26), 1,
                             border_radius=7)
            panel.blit(surf, (11, 5))
            self.screen.blit(panel, (WIDTH - panel.get_width() - 20, y))
            y += 30
        game.kill_feed = [e for e in game.kill_feed if now - e["t"] < 3.4]

        # центральные попапы (серии, уровни, аэродроп)
        y2 = 240
        for pop in game.popups:
            age = now - pop["t"]
            k = clamp(1 - age / pop["life"], 0, 1)
            if k <= 0:
                continue
            col = pop["color"]
            alpha = int(255 * min(1.0, k * 2.2))
            title = pop.get("big", self.fonts.title)
            surf = title.render(pop["text"], True, col)
            shadow = title.render(pop["text"], True, (10, 8, 16))
            surf.set_alpha(alpha)
            shadow.set_alpha(int(alpha * 0.6))
            scale_in = 1.0 + (1 - min(1.0, age * 6)) * 0.16
            if scale_in > 1.001:
                surf = pygame.transform.smoothscale(
                    surf, (int(surf.get_width() * scale_in), int(surf.get_height() * scale_in)))
            x = WIDTH / 2 - surf.get_width() / 2
            self.screen.blit(shadow, (x + 2, y2 + 2))
            self.screen.blit(surf, (x, y2))
            y2 += surf.get_height() + 6
        game.popups = [p for p in game.popups if now - p["t"] < p["life"]]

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
        mtag = f.tiny.render(MODES.get(getattr(game, "mode", "solo"), MODES["solo"])["name"], True, GOLD)
        self.screen.blit(mtag, (WIDTH / 2 - 100, 40))
        self.screen.blit(lbl2, (WIDTH / 2 + 40, 40))
        # уровень и опыт
        need = self.xp_need(game, p)
        lvl = f.small.render(f"УР {p.level}", True, GOLD)
        self.panel((WIDTH / 2 - 96, 96, 192, 18), 9, (10, 14, 24, 150))
        pygame.draw.rect(self.screen, (255, 209, 102),
                         (WIDTH / 2 - 93, 99, 186 * clamp(p.xp / max(1.0, need), 0, 1), 12), border_radius=6)
        self.screen.blit(lvl, (WIDTH / 2 - 92, 112))
        if game.level_up_t > 0:
            glow = f.mid.render("НОВЫЙ УРОВЕНЬ", True, GOLD)
            glow.set_alpha(int(255 * min(1.0, game.level_up_t)))
            self.screen.blit(glow, (WIDTH / 2 - glow.get_width() / 2, 130))

        # рывок
        dash_w = 62
        dash_x, dash_y = WIDTH / 2 - dash_w / 2, 148
        self.panel((dash_x, dash_y, dash_w, 8), 4, (10, 14, 24, 160))
        ready = 1 - clamp(p.dash_cd / 1.6, 0, 1)
        pygame.draw.rect(self.screen, (120, 210, 255) if ready >= 1 else (90, 130, 170),
                         (dash_x + 2, dash_y + 2, (dash_w - 4) * ready, 4), border_radius=2)
        if ready < 1:
            dt_txt = f.tiny.render(f"ПРОБЕЛ · {p.dash_cd:.1f}", True, MUTED)
            self.screen.blit(dt_txt, (WIDTH / 2 - dt_txt.get_width() / 2, dash_y + 10))
        else:
            dt_txt = f.tiny.render("ПРОБЕЛ — РЫВОК", True, (150, 220, 255))
            self.screen.blit(dt_txt, (WIDTH / 2 - dt_txt.get_width() / 2, dash_y + 10))

        # подсказки-цели по ходу матча
        goal = None
        if not p.build_mode and p.mats >= 10 and game.stats["built"] == 0 and game.time > 12:
            goal = "B — режим стройки, поставь укрытие"
        elif p.ammo <= 10 and p.weapon and p.weapon.ammo <= 3:
            goal = "патроны на нуле — ищи жёлтые ящики или сундуки"
        elif p.hp < 45 and not p.in_storm:
            goal = "мало здоровья: F у аптечки или сундука"
        elif p.in_storm and game.storm["state"] == "shrink":
            goal = "ТЫ В ШТОРМЕ — беги к центру белого круга"
        elif game.supply and not game.supply["opened"] and game.supply["drop"] <= 0.05:
            goal = "аэродроп на карте — легендарка внутри"
        elif p.level < 3 and game.time > 45:
            goal = "опыт за урон и устранения: уровни дают щит и урон"
        if goal:
            gs = f.small.render(goal, True, (250, 235, 190))
            self.panel((WIDTH / 2 - gs.get_width() / 2 - 14, 196, gs.get_width() + 28, 26), 8,
                       (10, 16, 26, 170))
            self.screen.blit(gs, (WIDTH / 2 - gs.get_width() / 2, 202))

        # серия убийств
        if game.streak >= 2:
            st = f.title.render(f"СЕРИЯ ×{game.streak}", True, GOLD)
            st.set_alpha(200)
            self.screen.blit(st, (WIDTH / 2 - st.get_width() / 2, 178))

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
        if game.supply and not game.supply["opened"]:
            spx, spy = int(game.supply["x"] * scale), int(game.supply["y"] * scale)
            pulse = 1 + 0.6 * math.sin(game.time * 5)
            pygame.draw.circle(mini, (255, 209, 102), (spx, spy), int(6 * pulse), 2)
            pygame.draw.circle(mini, (255, 255, 255), (spx, spy), 2)
        for lx, ly, _n in getattr(game.world, "landmarks", []):
            pygame.draw.circle(mini, (255, 214, 120), (int(lx * scale), int(ly * scale)), 4)
            pygame.draw.circle(mini, (60, 44, 16), (int(lx * scale), int(ly * scale)), 4, 1)
        pygame.draw.circle(mini, (210, 180, 255), (int(s["x"] * scale), int(s["y"] * scale)),
                           int(s["r"] * scale), 1)
        pygame.draw.circle(mini, (240, 230, 255), (int(s["tx"] * scale), int(s["ty"] * scale)),
                           int(s["tr"] * scale), 1)
        # затемнение всего, что вне шторма
        mask = pygame.Surface((size, size), pygame.SRCALPHA)
        mask.fill((90, 50, 170, 70))
        pygame.draw.circle(mask, (0, 0, 0, 0), (int(s["x"] * scale), int(s["y"] * scale)), int(s["r"] * scale))
        mini.blit(mask, (0, 0))
        mx_, my_ = int(p.x * scale), int(p.y * scale)
        pygame.draw.polygon(mini, WHITE, [(mx_ + math.cos(p.angle) * 7, my_ + math.sin(p.angle) * 7),
                                          (mx_ + math.cos(p.angle + 2.4) * 5, my_ + math.sin(p.angle + 2.4) * 5),
                                          (mx_ + math.cos(p.angle - 2.4) * 5, my_ + math.sin(p.angle - 2.4) * 5)])
        self.screen.blit(mini, (mx, my))
        zone = min(game.world.zones, key=lambda z: dist(p.x, p.y, z[0], z[1]))[3] if game.world.zones else ""
        zt = f.small.render(zone, True, WHITE)
        self.screen.blit(zt, (mx + size / 2 - zt.get_width() / 2, my + size + 2))

        # feed
        y = 196
        for entry in game.feed:
            text, color, t0 = entry
            if game.time - t0 > 7:
                continue
            surf = f.small.render(text, True, color)
            self.panel((18, y - 4, surf.get_width() + 22, 24), 7, (10, 16, 26, 150))
            self.screen.blit(surf, (29, y))
            y += 28

        # hotbar
        slots = [("1", "pickaxe"), ("2", "weapon"), ("3", "weapon2"), ("B", "build")]
        slot = 60
        gap = 10
        total = slot * 3 + gap * 2
        x0 = WIDTH / 2 - total / 2
        y0 = HEIGHT - slot - 22
        for i, (key, kind) in enumerate(slots):
            x = x0 + i * (slot + gap)
            active = (p.build_mode and kind == "build") or \
                     (not p.build_mode and kind == "pickaxe" and p.picking == "pickaxe") or \
                     (not p.build_mode and kind == "weapon" and p.picking == "weapon" and p.slot == 0) or \
                     (not p.build_mode and kind == "weapon2" and p.picking == "weapon" and p.slot == 1)
            fill = (74, 56, 24, 200) if active else (12, 18, 28, 160)
            self.panel((x, y0, slot, slot), 12, fill)
            if active:
                pygame.draw.rect(self.screen, GOLD, (x, y0, slot, slot), 3, border_radius=12)
            if kind == "pickaxe":
                pygame.draw.line(self.screen, (201, 210, 220), (x + 20, y0 + 46), (x + 42, y0 + 20), 5)
                pygame.draw.line(self.screen, (138, 90, 51), (x + 18, y0 + 48), (x + 32, y0 + 33), 5)
            elif kind in ("weapon", "weapon2"):
                gun = p.weapons[0 if kind == "weapon" else 1]
                if gun:
                    pygame.draw.rect(self.screen, (43, 50, 64), (x + 12, y0 + 26, 36, 8), border_radius=3)
                    pygame.draw.rect(self.screen, gun.color, (x + 28, y0 + 27, 18, 6), border_radius=2)
                    ammo = f.small.render(f"{gun.ammo}", True, WHITE)
                    self.screen.blit(ammo, (x + slot / 2 - ammo.get_width() / 2, y0 + slot - 18))
                    res = f.tiny.render(f"/ {p.ammo}", True, GOLD if p.ammo <= 15 else MUTED)
                    self.screen.blit(res, (x + slot - res.get_width() - 5, y0 + slot - 15))
                else:
                    empty = f.tiny.render("ПУСТО", True, (90, 104, 120))
                    self.screen.blit(empty, (x + slot / 2 - empty.get_width() / 2, y0 + 24))
            else:
                pygame.draw.rect(self.screen, (224, 164, 88), (x + 18, y0 + 18, 24, 26), border_radius=3)
                lbl = f.tiny.render(BUILD[p.build_piece]["label"].upper(), True, WHITE)
                self.screen.blit(lbl, (x + slot / 2 - lbl.get_width() / 2, y0 + slot - 14))
            badge = f.tiny.render(key, True, (223, 231, 240))
            self.screen.blit(badge, (x + slot - 14, y0 + 4))

        # материалы: три типа + активный
        self.panel((x0 - 152, y0 + 2, 140, 58), 10)
        total = f.mid.render(f"{p.mats}", True, GOLD)
        self.screen.blit(total, (x0 - 142, y0 + 4))
        for i, kind in enumerate(MATS):
            col = MAT_COLORS[kind]
            bx = x0 - 142 + i * 44
            by = y0 + 30
            if p.mat_kind == kind:
                pygame.draw.rect(self.screen, col, (bx - 2, by - 2, 40, 22), border_radius=5, width=2)
            pygame.draw.rect(self.screen, shade(col, -0.55), (bx, by, 36, 18), border_radius=4)
            k = clamp(p.stock.get(kind, 0) / 60, 0, 1)
            if k > 0:
                pygame.draw.rect(self.screen, col, (bx + 3, by + (16 - 16 * k), 30, 16 * k), border_radius=3)
            num = f.tiny.render(str(p.stock.get(kind, 0)), True, (10, 14, 22) if k > 0.45 else (210, 220, 232))
            self.screen.blit(num, (bx + 18 - num.get_width() / 2, by + 3))
        if p.build_mode:
            hint_m = f.tiny.render(f"X — материал: {MAT_NAMES[p.mat_kind]}", True, MAT_COLORS[p.mat_kind])
            self.screen.blit(hint_m, (x0 - 152, y0 + 62))

        # расходники: аптечка (G) и щит (H)
        for i, (key, kind, col, label) in enumerate((("G", "medkit", GREEN, "АПТ"),
                                                     ("H", "shield", BLUE, "ЩИТ"))):
            bx = x0 + slot * 4 + gap * 3 + 8 + i * 58
            by = y0 + 10
            count = p.items.get(kind, 0)
            self.panel((bx, by, 52, 46), 10, (12, 18, 28, 170) if count else (12, 18, 28, 90))
            pygame.draw.rect(self.screen, shade(col, -0.5), (bx + 8, by + 12, 18, 18), border_radius=4)
            pygame.draw.line(self.screen, (240, 248, 255), (bx + 17, by + 15), (bx + 17, by + 27), 3)
            pygame.draw.line(self.screen, (240, 248, 255), (bx + 11, by + 21), (bx + 23, by + 21), 3)
            cnt = f.small.render(str(count), True, col if count else (80, 92, 108))
            self.screen.blit(cnt, (bx + 32, by + 6))
            kd = f.tiny.render(key, True, (200, 212, 226))
            self.screen.blit(kd, (bx + 32, by + 26))

        # полоса каста лечения
        if p.use_t > 0:
            total = 1.5
            k = 1 - p.use_t / total
            col = GREEN if p.use_kind == "medkit" else BLUE
            self.panel((WIDTH / 2 - 100, y0 - 60, 200, 14), 7)
            pygame.draw.rect(self.screen, col, (WIDTH / 2 - 97, y0 - 57, 194 * clamp(k, 0, 1), 8),
                             border_radius=4)
            lbl = f.tiny.render("ЛЕЧЕНИЕ" if p.use_kind == "medkit" else "ЩИТ", True, WHITE)
            self.screen.blit(lbl, (WIDTH / 2 - lbl.get_width() / 2, y0 - 58))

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
            self.screen.blit(nm, (WIDTH / 2 - nm.get_width() / 2, y0 - 22))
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
            hint = f.small.render("Q стена · E пол · C рампа · Z колпак · ЛКМ поставить · X материал", True, WHITE)
            hint.set_alpha(190)
            self.screen.blit(hint, (WIDTH / 2 - hint.get_width() / 2, HEIGHT - 150))
        else:
            sp_near = game.supply and not game.supply["opened"] and game.supply["drop"] <= 0.05 \
                and dist(p.x, p.y, game.supply["x"], game.supply["y"]) < 74
            near = next((c for c in game.world.chests if not c.opened and dist(p.x, p.y, c.x, c.y) < 64), None)
            if sp_near:
                s2 = f.small.render("F — забрать аэродроп (легендарка)", True, GOLD)
                self.panel((WIDTH / 2 - s2.get_width() / 2 - 14, HEIGHT - 186, s2.get_width() + 28, 30), 8)
                self.screen.blit(s2, (WIDTH / 2 - s2.get_width() / 2, HEIGHT - 180))
            elif near is None:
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
_MENU_CACHE = {}


def draw_menu(screen, fonts, best, t=0.0, difficulty="normal", mode="solo"):
    """Меню: параллакс-фон с бегущими бойцами, режимы, сложность, управление."""
    screen.fill((8, 14, 26))
    for i in range(0, HEIGHT, 3):
        k = i / HEIGHT
        pygame.draw.rect(screen, (int(9 + 14 * k), int(16 + 20 * k), int(28 + 26 * k)), (0, i, WIDTH, 3))

    far = _MENU_CACHE.get("far")
    if far is None:
        far = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        rnd = random.Random(11)
        for layer, col in ((0, (16, 30, 46)), (1, (20, 38, 56))):
            pts = [(0, HEIGHT)]
            for x in range(0, WIDTH + 80, 80):
                pts.append((x, HEIGHT - 150 - layer * 60 + rnd.randint(-40, 40)))
            pts.append((WIDTH, HEIGHT))
            pygame.draw.polygon(far, col, pts)
        glow = pygame.Surface((700, 700), pygame.SRCALPHA)
        pygame.draw.circle(glow, (120, 80, 220, 46), (350, 350), 340)
        far.blit(glow, (WIDTH - 620, -160))
        _MENU_CACHE["far"] = far
    screen.blit(far, (0, 0))

    for i in range(7):
        x = (t * (26 + i * 11) + i * 205) % (WIDTH + 260) - 130
        y = HEIGHT - 136 - (i % 3) * 20
        r = 20 + (i % 4) * 5
        run = math.sin(t * 7 + i) * r * 0.18
        pygame.draw.ellipse(screen, (8, 14, 22), (x - r, y + r * 0.9, r * 2, r * 0.6))
        body = (18 + i * 2, 30 + i * 3, 46 + i * 4)
        for side in (-1, 1):
            pygame.draw.line(screen, body, (x + side * r * 0.32, y + r * 0.5),
                             (x + side * r * 0.42 + run, y + r * 1.35), 7)
        pygame.draw.circle(screen, body, (int(x), int(y)), r)
        pygame.draw.circle(screen, tuple(min(255, c + 18) for c in body),
                           (int(x - r * 0.32), int(y - r * 0.36)), int(r * 0.46))
        pygame.draw.line(screen, (18, 26, 38), (x + r * 0.6, y - r * 0.1), (x + r * 1.7, y - r * 0.35), 5)

    # заголовок
    title = fonts.big.render("ЭВРИКШОТ", True, WHITE)
    shadow = fonts.big.render("ЭВРИКШОТ", True, (255, 209, 102))
    tx = WIDTH / 2 - title.get_width() / 2
    screen.blit(shadow, (tx + 3, 63))
    screen.blit(title, (tx, 60))
    line = pygame.Surface((300, 3), pygame.SRCALPHA)
    for x in range(300):
        a = int(220 * (1 - abs(x - 150) / 150))
        pygame.draw.line(line, (255, 209, 102, a), (x, 0), (x, 3))
    screen.blit(line, (WIDTH / 2 - 150, 130))
    sub = fonts.mid.render("2D battle royale со строительством · шторм · лут", True, MUTED)
    screen.blit(sub, (WIDTH / 2 - sub.get_width() / 2, 142))

    # режимы
    cols = {"solo": GOLD, "blitz": (255, 140, 90), "build": (120, 210, 255)}
    mw, mgap = 214, 14
    mx0 = WIDTH / 2 - (mw * 3 + mgap * 2) / 2
    for i, (key, meta) in enumerate(MODES.items()):
        x = mx0 + i * (mw + mgap)
        y = 196
        col = cols[key]
        active = mode == key
        panel = pygame.Surface((mw, 56), pygame.SRCALPHA)
        pygame.draw.rect(panel, (*col, 44) if active else (255, 255, 255, 10), (0, 0, mw, 56), border_radius=12)
        pygame.draw.rect(panel, (*col, 235) if active else (255, 255, 255, 34), (0, 0, mw, 56),
                         2 if active else 1, border_radius=12)
        screen.blit(panel, (x, y))
        name = fonts.small.render(meta["name"], True, col if active else MUTED)
        screen.blit(name, (x + 14, y + 9))
        desc = fonts.tiny.render(meta["desc"], True, (176, 190, 208) if active else (112, 126, 144))
        screen.blit(desc, (x + 14, y + 32))
    mhint = fonts.tiny.render("режим: Q / W / E", True, MUTED)
    screen.blit(mhint, (WIDTH / 2 - mhint.get_width() / 2, 258))

    # сложность
    labels = {"easy": "ЛЕГКО", "normal": "НОРМА", "hard": "СЛОЖНО"}
    dw, gap2 = 132, 12
    dx0 = WIDTH / 2 - (dw * 3 + gap2 * 2) / 2
    for i, key in enumerate(("easy", "normal", "hard")):
        x = dx0 + i * (dw + gap2)
        y = 286
        active = difficulty == key
        col = GREEN if key == "easy" else GOLD if key == "normal" else RED
        panel = pygame.Surface((dw, 34), pygame.SRCALPHA)
        pygame.draw.rect(panel, (*col, 60) if active else (255, 255, 255, 12), (0, 0, dw, 34), border_radius=9)
        pygame.draw.rect(panel, (*col, 230) if active else (255, 255, 255, 36), (0, 0, dw, 34),
                         2 if active else 1, border_radius=9)
        screen.blit(panel, (x, y))
        t2 = fonts.small.render(labels[key], True, WHITE if active else MUTED)
        screen.blit(t2, (x + dw / 2 - t2.get_width() / 2, y + 9))
    dhint = fonts.tiny.render("сложность: 1 / 2 / 3", True, MUTED)
    screen.blit(dhint, (WIDTH / 2 - dhint.get_width() / 2, 326))

    # управление в три колонки
    columns = [
        [("WASD", "движение"), ("Shift", "бег"), ("Пробел", "рывок"), ("ЛКМ", "огонь / ставить")],
        [("2 / 3", "слоты оружия"), ("G / H", "аптечка / щит"),
         ("Q / E / C / Z", "стена · пол · рампа · колпак"), ("X", "материал постройки")],
        [("B", "режим стройки"), ("F", "лут / сундук"), ("R", "перезарядка"), ("Esc", "пауза · F11 экран")],
    ]
    for col_i, rows in enumerate(columns):
        x = WIDTH / 2 - 470 + col_i * 320
        y = 366
        for key, desc in rows:
            ks = fonts.small.render(key, True, GOLD)
            ds = fonts.tiny.render(desc, True, (196, 208, 224))
            screen.blit(ks, (x, y))
            screen.blit(ds, (x, y + 17))
            y += 42

    if best:
        b = fonts.small.render(f"Лучший результат: {best} убийств", True, GOLD)
        screen.blit(b, (WIDTH / 2 - b.get_width() / 2, HEIGHT - 126))

    pulse = 0.5 + 0.5 * math.sin(t * 3.2)
    cta = fonts.title.render("ENTER — ИГРАТЬ", True, (36, 26, 3))
    surf = pygame.Surface((cta.get_width() + 80, 62), pygame.SRCALPHA)
    pygame.draw.rect(surf, GOLD, (0, 0, surf.get_width(), 62), border_radius=18)
    glow = pygame.Surface((surf.get_width() + 26, 62 + 26), pygame.SRCALPHA)
    pygame.draw.rect(glow, (255, 209, 102, int(38 + 40 * pulse)), (0, 0, glow.get_width(), glow.get_height()),
                     border_radius=24)
    screen.blit(glow, (WIDTH / 2 - glow.get_width() / 2, HEIGHT - 112))
    screen.blit(surf, (WIDTH / 2 - surf.get_width() / 2, HEIGHT - 99))
    screen.blit(cta, (WIDTH / 2 - cta.get_width() / 2, HEIGHT - 85))

    hint = fonts.tiny.render("F11 — полный экран · Esc — выход", True, MUTED)
    screen.blit(hint, (WIDTH / 2 - hint.get_width() / 2, HEIGHT - 24))


def draw_result(screen, fonts, game):
    overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    overlay.fill((5, 9, 16, 195))
    screen.blit(overlay, (0, 0))
    won = game.state == "won"
    place, kills, secs = game.result or (1, 0, 0)
    if getattr(game, "last_frame", None) is not None:
        ghost = game.last_frame.copy()
        ghost.set_alpha(80)
        screen.blit(ghost, (0, 0))
    title = fonts.big.render("ПОБЕДА!" if won else "Ты устранён", True, GOLD if won else (255, 143, 155))
    screen.blit(title, (WIDTH / 2 - title.get_width() / 2, 58))
    crown = pygame.Surface((title.get_width() + 60, 100), pygame.SRCALPHA)
    pygame.draw.rect(crown, (255, 209, 102, 26) if won else (255, 95, 109, 18), (0, 0, crown.get_width(), 100),
                     border_radius=20)
    screen.blit(crown, (WIDTH / 2 - crown.get_width() / 2, 50))
    screen.blit(title, (WIDTH / 2 - title.get_width() / 2, 58))
    sub = fonts.mid.render("Ты последний выживший на острове." if won else f"Место {place} из {TOTAL_PLAYERS}",
                           True, (205, 216, 230))
    screen.blit(sub, (WIDTH / 2 - sub.get_width() / 2, 148))

    acc = 100.0 * game.stats["hits"] / max(1, game.stats["shots"])
    stats = [
        ("#" + str(place), "МЕСТО", WHITE),
        (str(kills), "УБИЙСТВА", GOLD),
        (f"{int(secs // 60)}:{int(secs % 60):02d}", "ВРЕМЯ", WHITE),
        (str(int(game.xp_total)), "ОПЫТ", (150, 220, 255)),
        (f"{int(acc)}%", "ТОЧНОСТЬ", (150, 255, 180)),
        (str(int(game.stats["damage"])), "УРОН", (255, 170, 150)),
    ]
    cw, ch, gap = 150, 84, 14
    total = cw * 3 + gap * 2
    x0 = WIDTH / 2 - total / 2
    for i, (value, label, col) in enumerate(stats):
        col_i, row = i % 3, i // 3
        x = x0 + col_i * (cw + gap)
        y = 196 + row * (ch + 12)
        box = pygame.Surface((cw, ch), pygame.SRCALPHA)
        pygame.draw.rect(box, (255, 255, 255, 18), (0, 0, cw, ch), border_radius=14)
        pygame.draw.rect(box, (*col, 70), (0, 0, cw, ch), 1, border_radius=14)
        screen.blit(box, (x, y))
        v = fonts.title.render(value, True, col)
        screen.blit(v, (x + cw / 2 - v.get_width() / 2, y + 14))
        lab = fonts.tiny.render(label, True, MUTED)
        screen.blit(lab, (x + cw / 2 - lab.get_width() / 2, y + 58))

    mode_name = MODES.get(game.mode, MODES["solo"])["name"]
    mode_best = game.best_for_mode()
    new_rec = kills > 0 and kills >= mode_best
    best_txt = (f"Рекорд режима {mode_name}: {mode_best} убийств"
                + ("  ·  НОВЫЙ РЕКОРД!" if new_rec else "")
                + f"   ·   побед: {game.profile.get('wins', 0)} из {game.profile.get('matches', 0)}")
    b = fonts.small.render(best_txt, True, GOLD)
    screen.blit(b, (WIDTH / 2 - b.get_width() / 2, 396))

    cta = fonts.title.render("ENTER — ЕЩЁ ПОПЫТКА", True, (36, 26, 3))
    surf = pygame.Surface((cta.get_width() + 60, 62), pygame.SRCALPHA)
    pygame.draw.rect(surf, GOLD, (0, 0, surf.get_width(), 62), border_radius=16)
    screen.blit(surf, (WIDTH / 2 - surf.get_width() / 2, 440))
    screen.blit(cta, (WIDTH / 2 - cta.get_width() / 2, 456))
    hint = fonts.tiny.render("Backspace — в меню · F11 — полный экран", True, MUTED)
    screen.blit(hint, (WIDTH / 2 - hint.get_width() / 2, 520))


def draw_pause(screen, fonts, game=None, volume=0.7):
    overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    overlay.fill((5, 9, 16, 205))
    screen.blit(overlay, (0, 0))
    title = fonts.big.render("ПАУЗА", True, WHITE)
    screen.blit(title, (WIDTH / 2 - title.get_width() / 2, 96))
    sub = fonts.small.render("матч остановлен · прогресс сохранён", True, MUTED)
    screen.blit(sub, (WIDTH / 2 - sub.get_width() / 2, 158))

    # текущая статистика матча
    if game:
        acc = 100.0 * game.stats["hits"] / max(1, game.stats["shots"])
        rows = [(str(game.kills), "УБИЙСТВА", GOLD), (str(game.alive_count), "ЖИВЫХ", WHITE),
                (f"{int(acc)}%", "ТОЧНОСТЬ", (150, 255, 180)),
                (f"{game.player.level if game.player else 1}", "УРОВЕНЬ", (150, 220, 255))]
        cw, gap = 150, 14
        x0 = WIDTH / 2 - (cw * 4 + gap * 3) / 2
        for i, (value, label, col) in enumerate(rows):
            x = x0 + i * (cw + gap)
            box = pygame.Surface((cw, 74), pygame.SRCALPHA)
            pygame.draw.rect(box, (255, 255, 255, 16), (0, 0, cw, 74), border_radius=12)
            pygame.draw.rect(box, (*col, 70), (0, 0, cw, 74), 1, border_radius=12)
            screen.blit(box, (x, 196))
            v = fonts.title.render(value, True, col)
            screen.blit(v, (x + cw / 2 - v.get_width() / 2, 208))
            lab = fonts.tiny.render(label, True, MUTED)
            screen.blit(lab, (x + cw / 2 - lab.get_width() / 2, 248))

    # громкость
    bar_x, bar_y, bar_w = WIDTH / 2 - 120, 318, 240
    lbl = fonts.small.render("ЗВУК", True, GOLD)
    screen.blit(lbl, (bar_x - 70, bar_y - 6))
    pygame.draw.rect(screen, (22, 30, 44), (bar_x, bar_y, bar_w, 12), border_radius=6)
    pygame.draw.rect(screen, (150, 220, 255), (bar_x, bar_y, bar_w * clamp(volume, 0, 1), 12), border_radius=6)
    knob = bar_x + bar_w * clamp(volume, 0, 1)
    pygame.draw.circle(screen, WHITE, (int(knob), bar_y + 6), 8)
    vhint = fonts.tiny.render("[ и ] — тише / громче", True, MUTED)
    screen.blit(vhint, (bar_x + bar_w + 16, bar_y - 2))

    rows = [("Esc", "продолжить"), ("Backspace", "выйти в меню"), ("F11", "полный экран")]
    y = 372
    for key, desc in rows:
        ks = fonts.small.render(key, True, GOLD)
        ds = fonts.small.render(desc, True, (205, 216, 230))
        screen.blit(ks, (WIDTH / 2 - 150, y))
        screen.blit(ds, (WIDTH / 2 - 20, y))
        y += 30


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
    volume = float(game.profile.get("volume", 0.7) or 0.7)
    if _sfx:
        _sfx.set_volume(volume)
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
        if game.hitstop > 0:
            dt *= 0.25  # микро-стоп времени на попаданиях: вес удара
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
                elif event.key in (pygame.K_LEFTBRACKET, pygame.K_RIGHTBRACKET):
                    volume = clamp(volume + (0.1 if event.key == pygame.K_RIGHTBRACKET else -0.1), 0.0, 1.0)
                    if _sfx:
                        _sfx.set_volume(volume)
                elif event.key == pygame.K_BACKSPACE and (game.paused or game.state in ("won", "dead")):
                    game.paused = False
                    game.state = "menu"
                elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    if game.state in ("menu", "won", "dead"):
                        game.reset()
                        view.bind(game)
                        game.start()
                        cam.x, cam.y = game.player.x, game.player.y
                        if _sfx:
                            _sfx.start_ambient()
                elif event.key == pygame.K_F3:
                    show_fps = not show_fps
                elif event.key in (pygame.K_1, pygame.K_2, pygame.K_3) and game.state == "menu":
                    game.difficulty = {pygame.K_1: "easy", pygame.K_2: "normal", pygame.K_3: "hard"}[event.key]
                    game.save_best()
                elif event.key in (pygame.K_q, pygame.K_w, pygame.K_e) and game.state == "menu":
                    game.mode = {pygame.K_q: "solo", pygame.K_w: "blitz", pygame.K_e: "build"}[event.key]
                    game.save_best()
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
            state = inp.__dict__
            state["cursor_world"] = mouse_world
            game.update(dt, state)
            inp.consume()
            if game.player:
                cam.follow(game.player, dt, game.shake)

        if game.state == "menu":
            draw_menu(screen, view.fonts, game.best, time.time() * 0.5, game.difficulty, game.mode)
        else:
            view.draw(game, cam, mouse_screen)
            if game.paused:
                draw_pause(screen, view.fonts, game, volume)
            elif game.state in ("won", "dead"):
                draw_result(screen, view.fonts, game)
        if show_fps:
            t = view.fonts.small.render(f"{int(fps)} fps · builds {len(game.builds)}", True, GREEN)
            screen.blit(t, (10, HEIGHT - 24))

        if game.state in ("won", "dead"):
            try:
                game.last_frame = screen.copy()
            except Exception:
                pass
        pygame.display.flip()
        if screenshot and game.state == "playing" and frames > 30:
            pygame.image.save(screen, screenshot)
            screenshot = None
        if max_frames is not None and frames >= max_frames:
            running = False

    try:
        game.profile["volume"] = round(volume, 2)
        game.save_best()
    except Exception:
        pass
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
