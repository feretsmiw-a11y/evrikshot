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
ROAD_W = 46
ACTOR_R = 17.0
_CELL_PROBES = ((0.5, 0.5), (0.3, 0.5), (0.7, 0.5), (0.5, 0.3), (0.5, 0.7))
TRUNK_R = 0.26          # доля радиуса кроны, которую занимает ствол (по ней считается проходимость)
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

# --- общий источник правды для всех платформ (веб + настольная версия) -------
def _find_gamedata():
    """Ищет shared/gamedata.json: рядом с исходником, в сборке PyInstaller и в cwd."""
    here = os.path.dirname(os.path.abspath(__file__))
    bundle = getattr(sys, "_MEIPASS", None)
    roots = [os.path.join(here, ".."), here, os.path.join(here, "shared"),
             os.path.join(here, "_internal"), os.getcwd()]
    if bundle:
        roots += [os.path.join(bundle, "shared"), bundle]
    for root in roots:
        for name in ("gamedata.json", os.path.join("shared", "gamedata.json")):
            path = os.path.normpath(os.path.join(root, name))
            if os.path.isfile(path):
                return path
    raise FileNotFoundError("shared/gamedata.json не найден — общие данные платформ обязательны")


_GAMEDATA_PATH = _find_gamedata()


def _load_gamedata():
    """Читает shared/gamedata.json — те же числа видят веб и телефон."""
    with open(_GAMEDATA_PATH, encoding="utf-8") as fh:
        return json.load(fh)


GAMEDATA = _load_gamedata()
RARITIES = []
for _r in GAMEDATA["rarities"]:
    _c = _r["color"].lstrip("#")
    RARITIES.append((_r["id"], _r["label"], (int(_c[0:2], 16), int(_c[2:4], 16), int(_c[4:6], 16)),
                     _r["mult"], _r["weight"]))

WEAPONS = {wid: {**w, "length": w["len"]} for wid, w in GAMEDATA["weapons"].items()}

# крупные достопримечательности — их видно на мини-карте, там жирный лут
LANDMARKS = ["Радиовышка «Маяк»", "Завод «Гудрон»", "Сгоревший цирк", "Стадион «Вихрь»"]

# множители урона по зонам попадания: голова / корпус / ноги
HITZONE_MULT = dict(head=1.85, body=1.0, legs=0.78)

MODES = {
    "solo": dict(name="СОЛО", desc="30 бойцов · один выживший",
                 icon="trophy", tag="классика"),
    "blitz": dict(name="БЛИЦ", desc="быстрый шторм · лута x2 · 24 бойца",
                  icon="bolt", tag="быстро"),
    "build": dict(name="СТРОЙ-БАТЛ", desc="материалы x2 · 26 бойцов",
                  icon="block", tag="стройка"),
    "practice": dict(name="ТРЕНИРОВКА", desc="10 ботов · без шторма",
                     icon="target", tag="разминка"),
}
DEFAULT_SETTINGS = dict(volume=0.7, muted=False, sensitivity=1.0, aim_assist=True,
                       screen_shake=True, show_fps=False, quality="high",
                       fps_limit=60, post_fx=True, detail=True, map="green")

# Карты: ровно тот же список, что в shared/gamedata.json["maps"] — веб и ПК
# обязаны видеть один и тот же выбор (зима добавлена в 2.3.0).
MAP_SEASONS = {"green": "summer", "winter": "winter", "blizzard": "winter_night"}
MAP_LABELS = {"green": "Зелёный остров", "winter": "Снежный остров", "blizzard": "Метель"}
def _map_ids():
    try:
        return [m["id"] for m in GAMEDATA.get("maps", [])] or list(MAP_SEASONS)
    except Exception:
        return list(MAP_SEASONS)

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
MAT_SHORT = dict(wood="ДЕР", stone="КАМ", metal="МЕТ")
MAT_HP_BONUS = dict(wood=0.0, stone=0.45, metal=0.9)


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------
def clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


def lerp(a, b, t):
    return a + (b - a) * t


def _ease_out_back(t):
    """Пружинистое появление: чуть перелетает цель и возвращается."""
    t = clamp(t, 0.0, 1.0)
    c = 1.9
    return 1 + (c + 1) * (t - 1) ** 3 + c * (t - 1) ** 2


def damp(a, b, rate, dt):
    return lerp(a, b, 1 - math.exp(-rate * dt))


def angle_lerp(a, b, t):
    d = ((b - a + math.pi * 3) % (math.pi * 2)) - math.pi
    return a + d * t


def dist(ax, ay, bx, by):
    return math.hypot(bx - ax, by - ay)


def _bhash(a, b, c):
    """Детерминированный «случайный» сдвиг для декора построек."""
    return (int(a) * 73856093 ^ int(b) * 19349663 ^ int(c) * 83492791) & 0xFFFF


def shade(color, amount):
    r, g, b = color[:3]
    f = (lambda c: int(clamp(c + (255 - c) * amount, 0, 255))) if amount > 0 else \
        (lambda c: int(clamp(c * (1 + amount), 0, 255)))
    return (f(r), f(g), f(b))


def _seg_near_rect(x1, y1, x2, y2, rx, ry, rw, rh,
                   steps=24):
    """Пересекает ли отрезок прямоугольник (сэмплированием, для генерации карты)."""
    for i in range(steps + 1):
        t = i / steps
        x = x1 + (x2 - x1) * t
        y = y1 + (y2 - y1) * t
        if rx <= x <= rx + rw and ry <= y <= ry + rh:
            return True
    return False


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
class Flash:
    """Короткая дульная вспышка: свет и свечение в bloom."""
    x: float
    y: float
    life: float = 5.0
    max_life: float = 5.0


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
    """Процедурный остров: сетка регионов 3x3, у каждого свой ландшафт,
    гарантированные дороги, поляны и свободные от растительности маршруты."""

    def __init__(self, seed=None, season="summer"):
        self.seed = seed if seed is not None else random.randrange(1 << 30)
        self.season = season or "summer"
        self.winter = self.season in ("winter", "winter_night")
        self.night = self.season == "winter_night"
        rnd = random.Random(self.seed)
        self.rnd = rnd
        self.zones, self.lakes, self.buildings, self.props = [], [], [], []
        self.chests, self.loot = [], []
        self.landmarks = []
        self.roads = []      # (x1, y1, x2, y2, width) — для отрисовки и для ИИ
        self.clearing = []   # (x, y, r) открытые поляны: там не растёт лес
        self.compounds = []  # (x, y, r) кварталы с дворами: лес внутрь не лезет
        self.pois = []       # (x, y, kind) достопримечательности

        # ---------- 0. вспомогательные проверки ------------------------------
        def in_lake(x, y, pad=0):
            return any(dist(x, y, lx, ly) < lr + pad for lx, ly, lr in self.lakes)

        def near_road(x, y, pad):
            for x1, y1, x2, y2, w in self.roads:
                dx, dy = x2 - x1, y2 - y1
                L2 = dx * dx + dy * dy
                t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / L2))
                if dist(x, y, x1 + dx * t, y1 + dy * t) < w / 2 + pad:
                    return True
            return False

        def road_clear(x, y, pad):
            return not near_road(x, y, pad)

        def far_from(points, x, y, gap):
            return all(dist(x, y, px, py) >= gap for px, py in points)

        # ---------- 1. регионы: 3×3 со смещением, имена по сторонам света -----
        names = ZONE_NAMES[:]
        rnd.shuffle(names)
        cell_w, cell_h = MAP_W / 3, MAP_H / 3
        for gy in range(3):
            for gx in range(3):
                cx = cell_w * (gx + 0.5) + rnd.uniform(-120, 120)
                cy = cell_h * (gy + 0.5) + rnd.uniform(-120, 120)
                r = rnd.randint(250, 340)
                self.zones.append((cx, cy, r, names[(gy * 3 + gx) % len(names)]))
                self.clearing.append((cx, cy, r * 0.95))

        # ---------- 2. дороги: сетка между регионами + диагонали + скругления -
        pts = [(z[0], z[1]) for z in self.zones]
        segs = []
        for row in range(3):
            for col in range(3):
                i = row * 3 + col
                if col < 2:
                    segs.append((i, i + 1))
                if row < 2:
                    segs.append((i, i + 3))
        # две диагонали «через весь остров» — карта перестаёт быть решёткой
        segs.append((0, 8))
        segs.append((2, 6))
        # добавляем случайный хорд, чтобы часть кварталов шла наискось
        extra = rnd.sample([(0, 5), (1, 6), (3, 8), (1, 8), (2, 3), (5, 7)], 2)
        segs.extend(extra)

        def seg_cross(a, b, c, d):
            """Пересекаются ли отрезки (без общих концов)."""
            def cr(o, p, q):
                return (p[0] - o[0]) * (q[1] - o[1]) - (p[1] - o[1]) * (q[0] - o[0])
            d1, d2 = cr(c, d, a), cr(c, d, b)
            d3, d4 = cr(a, b, c), cr(a, b, d)
            return (d1 * d2 < 0) and (d3 * d4 < 0)

        def seg_hits_rect(x1, y1, x2, y2, rect):
            rx, ry, rw, rh = rect
            # грубая, но достаточная проверка: сэмплы по отрезку
            steps = max(2, int(dist(x1, y1, x2, y2) // 40))
            for k in range(steps + 1):
                t = k / steps
                x, y = lerp(x1, x2, t), lerp(y1, y2, t)
                if rx - 10 <= x <= rx + rw + 10 and ry - 10 <= y <= ry + rh + 10:
                    return True
            return False

        def add_road(i, j, width=ROAD_W):
            x1, y1 = pts[i]
            x2, y2 = pts[j]
            # сглаживаем: ломаная из двух сегментов со сдвигом середины
            mx, my = (x1 + x2) / 2, (y1 + y2) / 2
            nx, ny = -(y2 - y1), (x2 - x1)
            L = max(1.0, math.hypot(nx, ny))
            bend = rnd.uniform(-0.16, 0.16)
            mx += nx / L * bend * dist(x1, y1, x2, y2)
            my += ny / L * bend * dist(x1, y1, x2, y2)
            mx = clamp(mx, 260, MAP_W - 260)
            my = clamp(my, 260, MAP_H - 260)
            self.roads.append((x1, y1, mx, my, width))
            self.roads.append((mx, my, x2, y2, width))

        def road_links():
            """Ломаные дороги — отдельные отрезки, чтобы скругление не ломало рельеф."""
            return [(r[0], r[1], r[2], r[3]) for r in self.roads]

        grid_edges = [(i, i + 1) for row in range(3) for i in range(row * 3, row * 3 + 2)]
        grid_edges += [(i, i + 3) for col in range(3) for i in range(col, col + 6, 3)]
        for i, j in grid_edges:
            add_road(i, j)
        # диагонали и хорды — только если не рубят уже проложенные улицы
        for i, j in segs:
            if (i, j) in grid_edges or (j, i) in grid_edges:
                continue
            if any(seg_cross(pts[i], pts[j], r[0:2], r[2:4]) for r in self.roads):
                continue
            add_road(i, j)

        # ---------- 2b. озёра: в кварталах, не на дорогах и не в центре региона
        def zone_dist(x, y):
            return min(dist(x, y, z[0], z[1]) - z[2] for z in self.zones)

        for _ in range(6):
            for _try in range(120):
                x = rnd.uniform(430, MAP_W - 430)
                y = rnd.uniform(430, MAP_H - 430)
                r = rnd.uniform(150, 240)
                if zone_dist(x, y) < r + 130:
                    continue
                if any(dist(x, y, lx, ly) < lr + r + 110 for lx, ly, lr in self.lakes):
                    continue
                if not road_clear(x, y, r + 80):
                    continue
                self.lakes.append((x, y, r))
                break

        # ---------- 3. дорожная сеть должна обходить воду ---------------------
        def cut_lakes_from_roads():
            keep = []
            for x1, y1, x2, y2, w in self.roads:
                steps = max(2, int(dist(x1, y1, x2, y2) // 60))
                wet = any(dist(lerp(x1, x2, k / steps), lerp(y1, y2, k / steps), lx, ly) < lr + 40
                          for k in range(steps + 1) for lx, ly, lr in self.lakes)
                if not wet:
                    keep.append((x1, y1, x2, y2, w))
            self.roads = keep

        cut_lakes_from_roads()

        # ---------- 4. кварталы: кластеры домов с дворами ---------------------
        chest_pts = []
        building_rects = []

        def overlap_rect(rect, pad):
            x, y, w, h = rect
            return any(not (x + w + pad < ox or ox + ow + pad < x or
                            y + h + pad < oy or oy + oh + pad < y)
                       for ox, oy, ow, oh in building_rects)

        def try_building(cx, cy, spread, big=False, allow_chest=True):
            for _try in range(70):
                bw = rnd.randint(210, 300) if big else rnd.randint(150, 240)
                bh = rnd.randint(170, 250) if big else rnd.randint(130, 210)
                bx = int(clamp(cx + rnd.uniform(-spread, spread), 260, MAP_W - bw - 260))
                by = int(clamp(cy + rnd.uniform(-spread, spread), 260, MAP_H - bh - 260))
                if in_lake(bx + bw / 2, by + bh / 2, max(bw, bh) * 0.55):
                    continue
                if overlap_rect((bx, by, bw, bh), 70):
                    continue
                # центр региона — открытая арена, дом её не перекрывает
                if any(dist(bx + bw / 2, by + bh / 2, z[0], z[1]) < z[2] * 0.5 for z in self.zones):
                    continue
                # дома не ставятся на дорогу, но стоят рядом с ней (вход с улицы)
                if too_close_to_road((bx, by, bw, bh), 34):
                    continue
                doors = [("top", rnd.uniform(0.25, 0.75)),
                         (rnd.choice(("bottom", "left", "right")), rnd.uniform(0.25, 0.75))]
                if rnd.random() < 0.5:
                    doors.append((rnd.choice(("left", "right", "bottom")), rnd.uniform(0.25, 0.75)))
                self.buildings.append(Building(bx, by, bw, bh, doors))
                building_rects.append((bx, by, bw, bh))
                if allow_chest and rnd.random() < 0.8:
                    chest_pts.append((bx + rnd.uniform(60, bw - 60), by + rnd.uniform(60, bh - 60)))
                return True
            return False

        def too_close_to_road(rect, pad=26):
            x, y, w, h = rect
            for x1, y1, x2, y2, _w in self.roads:
                if _seg_near_rect(x1, y1, x2, y2, x - pad, y - pad, w + pad * 2, h + pad * 2):
                    return True
            return False

        # кварталы вокруг каждого региона: 2–4 дома рядом, двор между ними
        for zx, zy, zr, _ in self.zones:
            count = rnd.randint(3, 5)
            placed = 0
            ox, oy = zx + rnd.uniform(-zr * 0.45, zr * 0.45), zy + rnd.uniform(-zr * 0.45, zr * 0.45)
            for k in range(count):
                a = rnd.uniform(0, math.tau)
                d = rnd.uniform(0, 170)
                bx = ox + math.cos(a) * d
                by = oy + math.sin(a) * d
                if try_building(bx, by, 60, big=(k == 0 and rnd.random() < 0.3)):
                    placed += 1
            if placed >= 2:
                self.compounds.append((ox, oy, 260))

        # пара одиночных домов в глуши + один хутор
        for _ in range(8):
            try_building(rnd.uniform(500, MAP_W - 500), rnd.uniform(500, MAP_H - 500), 240)

        def near_building(x, y, pad):
            return any(b.x - pad <= x <= b.x + b.w + pad and b.y - pad <= y <= b.y + b.h + pad
                       for b in self.buildings)

        def free_spot(x, y, pad=36):
            if x < 100 or y < 100 or x > MAP_W - 100 or y > MAP_H - 100:
                return False
            if in_lake(x, y, 26) or near_building(x, y, pad):
                return False
            if near_road(x, y, 10):
                return False
            if any(dist(x, y, p.x, p.y) < 46 for p in self.props):
                return False
            return True

        def add_prop(x, y, kind=None, gap=46):
            if any(dist(x, y, p.x, p.y) < gap for p in self.props):
                return False
            if not free_spot(x, y):
                return False
            kind = kind or ("rock" if rnd.random() < 0.16 else "tree")
            if kind == "rock":
                r = rnd.uniform(13, 23)
                self.props.append(Prop(x, y, r, "rock", (141, 148, 155), 150, 150))
            else:
                r = rnd.uniform(16, 26)
                # зимой — ёлки в снегу, те же коллайдеры
                color = rnd.choice(
                    ((31, 91, 70), (23, 74, 58), (40, 104, 79), (18, 60, 49)) if self.winter
                    else ((47, 125, 74), (38, 107, 62), (58, 143, 87), (34, 96, 74)))
                self.props.append(Prop(x, y, r, "tree", color, 90, 90, rnd.uniform(0, 6.28)))
            return True

        # ---------- 5. лес: плотные рощи, поляны у дорог и в кварталах --------
        def in_compound(x, y, pad=30):
            return any(dist(x, y, cx, cy) < cr + pad for cx, cy, cr in self.compounds)

        for zx, zy, zr, _ in self.zones:
            for _ in range(rnd.randint(30, 44)):
                a = rnd.uniform(0, math.tau)
                d = rnd.uniform(zr * 0.7, zr * 1.25)
                x, y = zx + math.cos(a) * d, zy + math.sin(a) * d
                if in_compound(x, y):
                    continue
                add_prop(x, y, gap=52)
            for _ in range(rnd.randint(2, 5)):      # акценты внутри поляны
                a = rnd.uniform(0, math.tau)
                d = rnd.uniform(80, zr * 0.55)
                add_prop(zx + math.cos(a) * d, zy + math.sin(a) * d, gap=150)

        # кусты по обочинам: ровные аллеи вдоль дорог
        for x1, y1, x2, y2, w in self.roads:
            steps = int(dist(x1, y1, x2, y2) // 70)
            for k in range(steps):
                t = (k + 0.5) / max(1, steps)
                px, py = lerp(x1, x2, t), lerp(y1, y2, t)
                if rnd.random() < 0.5:
                    side = rnd.choice((-1, 1))
                    a = math.atan2(y2 - y1, x2 - x1) + math.pi / 2 * side
                    off = w / 2 + rnd.uniform(14, 40)
                    add_prop(px + math.cos(a) * off, py + math.sin(a) * off, gap=44)

        # дикий лес в промежутках, но не в кварталах
        for _ in range(320):
            x, y = rnd.randint(130, MAP_W - 130), rnd.randint(130, MAP_H - 130)
            if in_compound(x, y):
                continue
            add_prop(x, y, gap=58)

        # ---------- 6. ящики, бочки и сундуки: свои точки, без «гроздей» ------
        def claim_chest(x, y, min_gap=130):
            """Сундуки не ставятся ближе min_gap друг к другу и к стенам."""
            if in_lake(x, y, 30) or near_building(x, y, -6):
                return False
            if not far_from(chest_pts, x, y, min_gap):
                return False
            chest_pts.append((x, y))
            return True

        for zx, zy, zr, _ in self.zones:
            # склад во дворе квартала: 2–3 контейнера рядом — это читаемый POI
            for _ in range(rnd.randint(2, 4)):
                a, d = rnd.uniform(0, math.tau), rnd.uniform(50, zr * 0.75)
                x, y = zx + math.cos(a) * d, zy + math.sin(a) * d
                if in_lake(x, y, 20) or near_building(x, y, 10):
                    continue
                if rnd.random() < 0.6:
                    self.props.append(Prop(x, y, 14, "crate", (169, 119, 63), 70, 70))
                    if rnd.random() < 0.45 and claim_chest(x + 34, y, 150):
                        pass
                else:
                    self.props.append(Prop(x, y, 11, "barrel", (125, 135, 144), 70, 70))
            for _ in range(rnd.randint(5, 7)):
                a, d = rnd.uniform(0, math.tau), rnd.uniform(40, zr * 0.8)
                claim_chest(zx + math.cos(a) * d, zy + math.sin(a) * d)

        # ---------- 6b. достопримечательности: по одной на угол острова ------
        corners = [self.zones[i] for i in (0, 2, 6, 8)]
        for i, (zx, zy, zr, _name) in enumerate(corners[:len(LANDMARKS)]):
            name = LANDMARKS[i]
            self.zones = [(x, y, r, name if (x, y) == (zx, zy) else nm) for x, y, r, nm in self.zones]
            self.landmarks.append((zx, zy, name))
            self.pois.append((zx, zy, "arena"))
            # открытая арена в центре POI
            self.props = [p for p in self.props if dist(p.x, p.y, zx, zy) > zr * 0.5]
            for _ in range(4):
                a, d = rnd.uniform(0, math.tau), rnd.uniform(90, zr * 0.45)
                claim_chest(zx + math.cos(a) * d, zy + math.sin(a) * d, 160)
            for _ in range(6):
                a, d = rnd.uniform(0, math.tau), rnd.uniform(80, zr * 0.5)
                self.loot.append(GroundItem(zx + math.cos(a) * d, zy + math.sin(a) * d, "weapon",
                                            Weapon(rnd.choice(list(WEAPONS)), roll_rarity(True)),
                                            rnd.uniform(0, 6.28)))

        # ---------- 7. лут: у дорог, в регионах, в домах ----------------------
        spots = []
        for zx, zy, zr, _ in self.zones:
            for _ in range(rnd.randint(9, 14)):
                a, d = rnd.uniform(0, math.tau), rnd.uniform(30, zr * 0.85)
                x, y = zx + math.cos(a) * d, zy + math.sin(a) * d
                if not in_lake(x, y, 10):
                    spots.append((x, y))
        for x1, y1, x2, y2, w in self.roads:
            steps = int(dist(x1, y1, x2, y2) // 120)
            for k in range(steps):
                t = (k + 0.5) / max(1, steps)
                if rnd.random() < 0.45:
                    spots.append((lerp(x1, x2, t) + rnd.uniform(-24, 24),
                                  lerp(y1, y2, t) + rnd.uniform(-24, 24)))
        for b in self.buildings:
            for _ in range(rnd.randint(1, 3)):
                spots.append((b.x + rnd.uniform(40, b.w - 40), b.y + rnd.uniform(40, b.h - 40)))

        def well_inside(x, y, margin=30):
            return any(b.x + margin < x < b.x + b.w - margin and b.y + margin < y < b.y + b.h - margin
                       for b in self.buildings)

        for x, y in spots:
            if rnd.random() > 0.92 or in_lake(x, y, 12):
                continue
            if near_building(x, y, 6) and not well_inside(x, y):
                continue
            if rnd.random() < 0.12:
                kind = "shield" if rnd.random() < 0.5 else "medkit"
                self.loot.append(GroundItem(x, y, kind, None, rnd.uniform(0, 6.28)))
            elif rnd.random() < 0.16:
                self.loot.append(GroundItem(x, y, "ammo", None, rnd.uniform(0, 6.28)))
            else:
                wid = rnd.choice(list(WEAPONS))
                self.loot.append(GroundItem(x, y, "weapon", Weapon(wid, roll_rarity()), rnd.uniform(0, 6.28)))

        # ---------- 8. стены зданий ------------------------------------------
        self.walls = []
        t, gap = 14, 54
        for b in self.buildings:
            # геометрия здания приходит из построителя как float, а дальше она
            # уходит в pygame (Surface / ширина линий) — там нужны целые,
            # иначе на Python 3.12+ игра падает при входе в матч
            b.x, b.y = int(b.x), int(b.y)
            b.w, b.h = max(60, int(b.w)), max(60, int(b.h))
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
        # проёмы считаются от float-длины, поэтому края стен тоже float —
        # приводим к целым: дальше эти числа идут прямо в pygame
        self.walls = [(int(wx), int(wy), max(1, int(ww)), max(1, int(wh)))
                      for (wx, wy, ww, wh) in self.walls]

        # ---------- 9. зачистка: ничего не торчит из стен и воды ---------------
        def inside_wall(x, y, pad=2):
            for (wx, wy, ww, wh) in self.walls:
                if wx - pad < x < wx + ww + pad and wy - pad < y < wy + wh + pad:
                    return True
            return False

        self.loot = [i for i in self.loot if not inside_wall(i.x, i.y, 6) or not self.loot]
        chest_pts = [(x, y) for x, y in chest_pts if not inside_wall(x, y, 10)]
        self.props = [p for p in self.props if not inside_wall(p.x, p.y, 2)]
        self.chests = [Chest(x, y) for x, y in chest_pts]

        # ---------- 10. индекс для коллизий и видимости -----------------------
        self.wall_grid = {}
        for rect in self.walls:
            wx, wy, ww, wh = rect
            for gy in range(int(wy // CELL), int((wy + wh) // CELL) + 1):
                for gx in range(int(wx // CELL), int((wx + ww) // CELL) + 1):
                    self.wall_grid.setdefault((gx, gy), []).append(rect)
        self.prop_grid = {}
        for pr in self.props:
            self.prop_grid.setdefault((int(pr.x // CELL), int(pr.y // CELL)), []).append(pr)

        # ---------- 10a. центры локаций — открытые площадки -------------------
        for zx, zy, zr, _n in self.zones:
            self.props = [p for p in self.props if dist(p.x, p.y, zx, zy) > 80]
        self.prop_grid = {}
        for pr in self.props:
            self.prop_grid.setdefault((int(pr.x // CELL), int(pr.y // CELL)), []).append(pr)

        # ---------- 10b. финальный раздвиг: сундуки и лут не в геометрии ------
        def relocate(obj, tries=30, gap=0.0, others=()):
            if not self.blocked(obj.x, obj.y, 8) and far_from(others, obj.x, obj.y, gap):
                return
            for k in range(tries):
                a = rnd.uniform(0, math.tau)
                d = 30 + k * 16
                nx = clamp(obj.x + math.cos(a) * d, 130, MAP_W - 130)
                ny = clamp(obj.y + math.sin(a) * d, 130, MAP_H - 130)
                if not self.blocked(nx, ny, 8) and far_from(others, nx, ny, gap):
                    obj.x, obj.y = nx, ny
                    return

        for item in self.loot:
            relocate(item)
        placed_chests = []
        for chest in self.chests:
            relocate(chest, gap=130, others=placed_chests)
            placed_chests.append((chest.x, chest.y))

        # ---------- 10c. сколько всего получилось (для баланса и тестов) ------
        self.chest_count = len(self.chests)

    # ---------------------------------------------------------------- запросы
    def near_road(self, x, y, pad=0.0):
        """Лежит ли точка в полосе дороги (с запасом pad)."""
        for x1, y1, x2, y2, w in self.roads:
            dx, dy = x2 - x1, y2 - y1
            L2 = dx * dx + dy * dy
            t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / L2))
            if dist(x, y, x1 + dx * t, y1 + dy * t) < w / 2 + pad:
                return True
        return False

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

    def blocked(self, x, y, radius=0):
        """Точка внутри препятствия или стены? Нужно для навигации ботов."""
        if x < 60 or y < 60 or x > MAP_W - 60 or y > MAP_H - 60:
            return True
        for pr in self.props_near(x, y, radius + 40):
            if pr.hp > 0 and dist(x, y, pr.x, pr.y) < pr.r * (0.55 if pr.kind == "tree" else 0.9) + radius:
                return True
        for rect in self.static_walls_near(x, y, radius + 20):
            wx, wy, ww, wh = rect
            if wx - radius < x < wx + ww + radius and wy - radius < y < wy + wh + radius:
                return True
        return False


# --------------------------------------------------------------------------
# Actors
# --------------------------------------------------------------------------
class Actor:
    def __init__(self, aid, x, y, is_bot, name, skin):
        self.id = aid
        self.x = x
        self.y = y
        self.r = ACTOR_R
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
        self.path = []          # список точек маршрута (навигация по сетке)
        self.path_i = 0
        self.path_goal = None
        self.path_t = 0.0
        self.unstick_t = 0.0
        self.unstick_ang = 0.0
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
    def __init__(self, seed=None, settings=None):
        self.seed = seed
        self.settings = dict(DEFAULT_SETTINGS)
        if settings:
            self.settings.update(settings)
        self.map_id = self.settings.get("map", "green")
        self.season = MAP_SEASONS.get(self.map_id, "summer")
        self.world = World(seed, self.season)
        self.state = "menu"
        self.time = 0.0
        self.players: list[Actor] = []
        self.player: Actor | None = None
        self.bullets: list[Bullet] = []
        self.particles: list[Particle] = []
        self.splats: list[dict] = []      # кровь/подпалины на земле
        self.casings: list[Particle] = []  # гильзы/пыль от шагов
        self.texts: list[FloatText] = []
        self.builds: dict[tuple[int, int, str], BuildPiece] = {}
        self._walk_cache: dict[tuple[int, int], bool] = {}   # проходимость клеток (кэш)
        self.feed: list[list] = []
        self.alive_count = TOTAL_PLAYERS
        self.kills = 0
        self.result = None
        self.spectate_t = None
        self.shake = 0.0
        self.hit_marker = 0.0
        self.aim_target = None      # враг под прицелом (для подсветки)
        self.flash = 0.0
        self.hurt_flash = 0.0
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
        self.result_t = None      # сколько секунд прошло с конца матча
        self.load_best()

    # ---------------------------------------------------------------- профиль
    def load_best(self):
        self.best = 0
        self.profile = dict(records={}, matches=0, wins=0, kills=0, mode="solo", difficulty="normal",
                            settings=dict(DEFAULT_SETTINGS))
        try:
            with open(self.save_path(), "r", encoding="utf-8") as f:
                data = json.load(f)
            self.best = int(data.get("best_kills", 0))
            self.profile.update({k: v for k, v in data.items()
                                 if k in ("records", "matches", "wins", "kills", "mode", "difficulty",
                                          "settings")})
            saved = data.get("settings")
            if isinstance(saved, dict):
                self.profile["settings"] = {**DEFAULT_SETTINGS, **saved}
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

    # настройки живут в профиле рядом с рекордами: один save.json
    def setting(self, key, default=None):
        return self.profile.setdefault("settings", dict(DEFAULT_SETTINGS)).get(
            key, DEFAULT_SETTINGS.get(key, default))

    def set_setting(self, key, value):
        self.profile.setdefault("settings", dict(DEFAULT_SETTINGS))[key] = value
        self.save_best()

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

    def set_map(self, map_id):
        """Смена карты из меню: пересобирает остров в новом сезоне."""
        if map_id not in MAP_SEASONS:
            map_id = "green"
        if map_id == self.map_id:
            return
        seed = self.world.seed if getattr(self, "world", None) else None
        settings = dict(getattr(self, "settings", DEFAULT_SETTINGS))
        settings["map"] = map_id
        self.__init__(seed, settings)

    def reset(self, seed=None):
        self.__init__(seed, getattr(self, "settings", None))

    def start(self):
        self.state = "playing"
        self.time = 0.0
        # матч воспроизводим по сиду: ИИ использует общий ГПСЧ
        random.seed(self.world.seed)
        self.storm_scale = 1.0
        self.practice = False
        self.loot_bonus = 1
        self.player_mats = 120
        if self.mode == "blitz":
            self.storm_scale = 0.62          # шторм сжимается быстрее
            self.loot_bonus = 2
        elif self.mode == "build":
            self.player_mats = 900
        elif self.mode == "practice":
            self.practice = True             # шторм стоит: см. update_storm()
            self.loot_bonus = 2
        w = self.world
        zones = list(w.zones)

        def free_spawn(cx, cy, spread, radius=22):
            for _ in range(60):
                a, d = random.uniform(0, math.tau), random.uniform(0, spread)
                x, y = clamp(cx + math.cos(a) * d, 120, MAP_W - 120), clamp(cy + math.sin(a) * d, 120, MAP_H - 120)
                if not w.blocked(x, y, radius):
                    return x, y
            return clamp(cx, 150, MAP_W - 150), clamp(cy, 150, MAP_H - 150)

        pz = random.choice(zones)
        px, py = free_spawn(pz[0], pz[1], pz[2] * 0.5)
        self.player = Actor(0, px, py, False, "Ты", SKINS[0])
        self.player.weapon = Weapon("pistol", "common")
        self.player.ammo = 60 if self.difficulty != "easy" else 90
        if self.mode == "build":
            self.player.stock = dict(wood=600, stone=200, metal=100)
        self.player.mats = sum(self.player.stock.values())
        count = TOTAL_PLAYERS
        if self.mode == "blitz":
            count = 24
        elif self.mode == "build":
            count = 26
        elif self.mode == "practice":
            count = 10
        self.players = [self.player]
        for i in range(1, count):
            z = random.choice(zones)
            x, y = free_spawn(z[0], z[1], z[2] * 1.25)
            bot = Actor(i, x, y, True, SKIN_NAMES[i % len(SKIN_NAMES)], SKINS[i % len(SKINS)])
            bot.weapon = Weapon(random.choice(("pistol", "smg", "rifle", "shotgun", "rifle", "deagle")),
                                random.choice(("common", "uncommon", "rare")))
            bot.ammo = random.randint(40, 110)
            bot.items["medkit"] = random.randint(0, 2)
            bot.items["shield"] = random.randint(0, 2)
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
        elif self.mode == "practice":
            self.push_feed("Тренировка: 10 ботов, шторм не движется", GOLD)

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

    def add_splat(self, x, y, r, color):
        """Пятно на земле (кровь, подпалина) — живёт ~14 секунд."""
        self.splats.append(dict(x=x, y=y, r=r, color=color, t=self.time))
        if len(self.splats) > 90:
            del self.splats[:len(self.splats) - 90]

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
        self.add_particles(mx, my, 4, (255, 240, 150), speed=170, life=0.13, size=2.6,
                           angle=a.angle, spread=0.4)
        if _view is not None and len(_view.flash_sprites) < 40:
            ang_life = 5 + random.randint(0, 2)
            _view.flash_sprites.append(Flash(mx, my, ang_life, ang_life))
        # гильза летит в сторону
        side = a.angle + math.pi / 2 + random.uniform(-0.4, 0.4)
        self.casings.append(Particle(mx, my, math.cos(side) * random.uniform(60, 130),
                                     math.sin(side) * random.uniform(60, 130), 0.7, 0.7,
                                     1.6, (226, 190, 96), 6.0, 40.0))
        if len(self.casings) > 120:
            del self.casings[:len(self.casings) - 120]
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
            self.add_splat(target.x + random.uniform(-10, 10), target.y + random.uniform(-6, 10),
                           random.uniform(7, 13), (132, 22, 30))
            self.add_particles(hx or target.x, (hy or target.y), 3, (196, 46, 52),
                               speed=140, life=0.32, size=2.4, angle=math.atan2(
                                   target.y - (hy or target.y), target.x - (hx or target.x)) if hx else None,
                               spread=0.8)
            if target is self.player:
                self.hurt_flash = min(1.0, getattr(self, "hurt_flash", 0.0) + min(0.6, amount / 70))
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
        if layer == "wall":
            self._walk_cache.pop((cx, cy), None)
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
                if layer == "wall":
                    self._walk_cache.pop((cx, cy), None)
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
            self.update_result_clock(dt)
            self.update_particles(dt)
            return
        self.time += dt
        self.flash = max(0.0, self.flash - dt * 3)
        self.hurt_flash = max(0.0, getattr(self, "hurt_flash", 0.0) - dt * 2.2)
        self.hit_marker = max(0.0, self.hit_marker - dt)
        self.shake = max(0.0, self.shake - dt * 26)
        if not self.setting("screen_shake", True):
            self.shake = 0.0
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
        if getattr(self, "practice", False):
            # тренировка: круг не движется и не наносит урона, таймер стоит
            s["state"] = "wait"
            s["phase"] = 0
            s["x"], s["y"], s["r"] = s["sx"], s["sy"], s["sr"]
            s["timer"] = STORM_PHASES[0]["wait"]
            s["duration"] = s["timer"]
            s["dmg"] = 0
            for a in self.players:
                a.in_storm = False
            return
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
        # чувствительность из настроек ускоряет/замедляет доворот прицела
        sens = clamp(float(self.setting("sensitivity", 1.0) or 1.0), 0.2, 3.0)
        arm = inp["aim"]
        if self.setting("aim_assist", True) and self.aim_target is not None and not p.is_bot:
            # помощь прицела: слегка подтягиваем угол к цели, но не «магнитим»
            tgt = math.atan2(self.aim_target.y - p.y, self.aim_target.x - p.x)
            arm = angle_lerp(arm, tgt, 0.22)
        p.angle = angle_lerp(p.angle, arm, clamp(22 * sens, 1.0, 60.0) * dt)
        # кого держим на мушке: ближайший живой в узком конусе и в зоне видимости
        self.aim_target = None
        best_d = 900.0
        for other in self.players:
            if other is p or not other.alive:
                continue
            d = dist(p.x, p.y, other.x, other.y)
            if d > best_d:
                continue
            ang = math.atan2(other.y - p.y, other.x - p.x)
            diff = abs((ang - inp["aim"] + math.pi) % math.tau - math.pi)
            if diff < math.atan2(other.r + 6, max(1.0, d)) and self.clear_line(p.x, p.y, other.x, other.y, 6):
                self.aim_target = other
                best_d = d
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
        want = inp.get("slot_select")
        if want is None and inp.get("switch"):
            want = 1 - p.slot        # колесо/старая кнопка — переключение
        if want is not None and want != p.slot:
            if p.weapons[want] is not None:
                p.slot = want
                p.reloading = False
                if _sfx:
                    _sfx.play("switch_gun")
            elif want == 1 and p.weapons[0] is not None:
                self.add_text(p.x, p.y - 40, "Второго оружия нет", MUTED)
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
        if inp["fire"] and p.picking == "weapon" and p.weapon and p.weapon.ammo <= 0 \
                and not p.reloading and p.ammo > 0:
            self.start_reload(p)      # пусто в магазине — сразу перезаряжаемся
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

    # ------------------------------------------------------------ «мозг» бота
    def bot_ang_diff(self, a, b):
        """Кратчайшая разница углов в диапазоне (-pi, pi]."""
        return (b - a + math.pi) % math.tau - math.pi

    def bot_weapon_ideal(self, w):
        """Комфортная дистанция боя под текущее оружие: дробовик — в упор, снайперка — издалека."""
        if not w:
            return 220.0
        return {"shotgun": 120.0, "smg": 175.0, "sniper": 620.0, "deagle": 300.0}.get(w.id, 330.0)

    def bot_damage_score(self, w):
        """Насколько оружие «злое» для бота: урон в секунду с поправкой на редкость."""
        if not w:
            return 0.0
        tier = next((i for i, r in enumerate(RARITIES) if r[0] == w.rarity), 0)
        dps = w.damage * w.pellets / max(0.08, w.fire_delay)
        return dps * (1 + 0.18 * tier)

    def bot_wants_heal(self, b):
        """Пора лечиться: hp низкий или щит пробит — и есть чем."""
        if b.items.get("medkit", 0) > 0 and b.hp < b.max_hp * 0.72:
            return "medkit"
        if b.items.get("shield", 0) > 0 and b.shield < b.max_shield * 0.6 and b.hp < b.max_hp * 0.95:
            return "shield"
        return None

    def bot_start_heal(self, b, kind):
        if b.use_t > 0 or b.items.get(kind, 0) <= 0:
            return False
        self.use_item(b, kind)
        return True

    def bot_pick_spot(self, b, radius=700, prefer=None):
        """Куда бежать, когда бой невыгоден: подальше от врага, но внутри круга шторма."""
        s = self.storm
        spot = None
        best = -1e18
        for _ in range(14):
            a = random.uniform(0, math.tau)
            d = random.uniform(120, radius)
            x = clamp(b.x + math.cos(a) * d, 140, MAP_W - 140)
            y = clamp(b.y + math.sin(a) * d, 140, MAP_H - 140)
            if dist(x, y, s["x"], s["y"]) > s["r"] * 0.82:
                continue
            if self.world.blocked(x, y, b.r + 6):
                continue
            score = 0.0
            if prefer is not None:
                score += dist(x, y, prefer[0], prefer[1]) / 100.0      # farther from enemy
            for mate in self.players:
                if mate is b or not mate.alive:
                    continue
                score += max(0.0, 520 - dist(x, y, mate.x, mate.y)) / 40.0
            if score > best:
                best, spot = score, (x, y)
        return spot or self.pick_roam_target(b, radius)

    def bot_cover_spot(self, b, enemy, radius=260):
        """Точка, откуда враг не виден: за домом/деревом, но близко к бою."""
        best, best_d = None, 1e18
        for _ in range(18):
            a = random.uniform(0, math.tau)
            d = random.uniform(60, radius)
            x = clamp(b.x + math.cos(a) * d, 140, MAP_W - 140)
            y = clamp(b.y + math.sin(a) * d, 140, MAP_H - 140)
            if self.world.blocked(x, y, b.r + 6):
                continue
            if self.can_see_point(enemy, x, y):
                continue
            dd = dist(b.x, b.y, x, y)
            # предпочитаем укрытие, из которого можно быстро выйти в бой
            dd += abs(dist(x, y, enemy.x, enemy.y) - 320) * 0.4
            if dd < best_d:
                best_d, best = dd, (x, y)
        return best

    def can_see_point(self, a, x, y):
        """Видит ли боец из (a.x, a.y) точку (x, y)? Те же преграды, что в can_see."""
        dx, dy = x - a.x, y - a.y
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
        return True

    def bot_loot_need(self, b):
        """Что боту сейчас нужнее всего — ищем цель в пределах видимости."""
        need_weapon = self.bot_damage_score(b.weapon) < 150
        if b.ammo < 30 or (b.weapon and b.weapon.ammo <= 2):
            pass
        best, best_d = None, 1e18
        for item in self.world.loot:
            if item.taken:
                continue
            d = dist(b.x, b.y, item.x, item.y)
            if d > 900:
                continue
            value = 0.0
            if item.kind == "weapon" and need_weapon:
                value = 380 + self.bot_damage_score(item.weapon) * 0.9
            elif item.kind == "ammo":
                value = 320 if b.ammo < 60 else 120
            elif item.kind in ("medkit", "shield"):
                value = 300 if (b.hp < 80 or b.shield < 60) else 90
            if value <= 0:
                continue
            score = d - value
            if score < best_d:
                best_d, best = score, item
        return best

    def bot_open_chest(self, b):
        """Иногда боты вскрывают сундуки — это делает их опаснее и живее."""
        if getattr(b, "chest_cd", 0.0) > 0:
            return False
        for c in self.world.chests:
            if c.opened:
                continue
            if dist(b.x, b.y, c.x, c.y) > 70:
                continue
            if not self.can_see_point(b, c.x, c.y):
                continue
            c.opened = True
            self.add_particles(c.x, c.y, 16, GOLD, speed=170, life=0.7, size=3, grav=-40)
            self.world.loot.append(GroundItem(c.x + 26, c.y + 12, "weapon",
                                              Weapon(random.choice(list(WEAPONS)), roll_rarity(True))))
            self.world.loot.append(GroundItem(c.x - 26, c.y + 12,
                                              "shield" if random.random() < 0.6 else "medkit"))
            b.chest_cd = 3.0
            return True
        return False

    def update_bots(self, dt):
        """ИИ ботов: восприятие → решение → движение → огонь.

        Отличия от «просто бегающих» ботов:
        * оружие определяет дистанцию боя, а не одна общая;
        * бот помнит цель, когда та ушла за стену, и обходит укрытие;
        * лечится аптечкой/щитом из рюкзака, а не «регенерацией из воздуха»;
        * отступает, когда бой невыгоден, и берёт укрытие, чтобы перезарядиться;
        * ищет оружие/патроны/расходники по ценности, а не только «рядом лежит»;
        * вскрывает сундуки и роняет лут как человек;
        * понимает, что игрок стреляет по нему, и реагирует на выстрелы.
        """
        s = self.storm
        for b in self.players:
            if not b.is_bot or not b.alive:
                continue
            b.think_t = getattr(b, "think_t", 0.0) - dt
            if b.think_t <= 0:
                # тяжёлые решения принимаем 5 раз в секунду, а не каждый кадр
                b.think_t = 0.2 + (b.id % 4) * 0.01
                self.bot_decide(b, dt)
            self.bot_act(b, dt)

    def bot_decide(self, b, dt):
        """Переоценка обстановки: кого видим, что делаем, куда бежим."""
        s = self.storm
        enemy = self.bot_find_target(b)
        if enemy:
            if b.enemy is not enemy:
                b.acquire_t = max(0.18, (1.25 - b.accuracy * 0.7) * random.uniform(0.7, 1.25))
            b.enemy = enemy
            b.seen_t = 0.0
            b.last_seen = (enemy.x, enemy.y)
            b.last_seen_t = 0.0
            # схватку бот выбирает по силам: с половиной здоровья или пустым
            # магазином сначала отходит, лечится и ищет патроны
            dd = dist(b.x, b.y, enemy.x, enemy.y)
            w = b.weapon
            armed = bool(w) and w.ammo > 0
            weak = (b.hp < b.max_hp * 0.45
                    or (b.items.get("medkit", 0) > 0 and b.hp < b.max_hp * 0.7)
                    or not armed)
            provoked = enemy.alert_t > 0 or b.hurt_t > 0.2
            if not weak and (dd < min((w.range if w else 480) * 1.15, 560) or provoked):
                b.mode = "fight"
        else:
            b.seen_t = getattr(b, "seen_t", 0.0) + 0.2
            if b.mode == "fight" and b.seen_t > 2.6:
                b.enemy = None
                b.mode = "roam"

        # память о последней позиции врага: идём проверять, а не забываем сразу
        if getattr(b, "last_seen", None) and b.mode != "fight":
            b.last_seen_t = getattr(b, "last_seen_t", 0.0) + 0.2
            if b.last_seen_t < 7.0 and b.mode not in ("storm", "heal"):
                b.mode = "hunt"
                b.target = b.last_seen
            elif b.last_seen_t >= 7.0:
                b.last_seen = None

        # лечиться выгоднее, чем драться, если есть чем и бой не «в упор»
        want = self.bot_wants_heal(b)
        pressed = bool(b.enemy and b.enemy.alive
                       and dist(b.x, b.y, b.enemy.x, b.enemy.y) < 260
                       and self.can_see_point(b, b.enemy.x, b.enemy.y))
        if want and (not pressed or b.hp < b.max_hp * 0.35):
            if self.bot_start_heal(b, want):
                b.mode = "heal"
                if b.enemy:
                    b.retreat_to = self.bot_cover_spot(b, b.enemy) or \
                        self.bot_pick_spot(b, 320, prefer=(b.enemy.x, b.enemy.y))
                else:
                    b.retreat_to = None

        # лут: идём к самому ценному в округе
        if b.mode != "fight" or (b.enemy and dist(b.x, b.y, b.enemy.x, b.enemy.y) > 520):
            if getattr(b, "loot_target", None) is None or b.loot_target.taken:
                b.loot_target = self.bot_loot_need(b)

        # конец игры: боты идут выдавливать последних, а не гуляют
        alive_foes = [p for p in self.players if p.alive and p is not b]
        if len(alive_foes) <= 6 and b.mode not in ("fight", "storm", "heal"):
            nearest = min(alive_foes, key=lambda p: (p.x - b.x) ** 2 + (p.y - b.y) ** 2) if alive_foes else None
            if nearest:
                b.mode = "hunt"
                b.target = (nearest.x, nearest.y)

        # шторм важнее всего: снаружи не воюем
        d_to_storm = dist(b.x, b.y, s["x"], s["y"])
        if d_to_storm > s["r"] * 0.78:
            b.mode = "storm"
            a = random.uniform(0, math.tau)
            b.target = (clamp(s["x"] + math.cos(a) * s["r"] * 0.45, 140, MAP_W - 140),
                        clamp(s["y"] + math.sin(a) * s["r"] * 0.45, 140, MAP_H - 140))
        elif b.mode == "storm" and d_to_storm < s["r"] * 0.55:
            b.mode = "roam"
            b.target = self.pick_roam_target(b)

        if b.mode in ("roam", "hunt") and (not b.target or dist(b.x, b.y, *b.target) < 70):
            b.target = self.pick_roam_target(b)

    def bot_find_target(self, b):
        """Кого бот считает угрозой: ближайший живой в радиусе обзора с линией видимости."""
        best = None
        best_score = 1e18
        reach = 700.0
        for other in self.players:
            if other is b or not other.alive:
                continue
            d = dist(b.x, b.y, other.x, other.y)
            if d > reach:
                continue
            # игрок, который только что стрелял, слышен даже за стеной
            heard = other is self.player and (other.alert_t > 0 or getattr(b, "heard_player", 0) > 0)
            visible = self.can_see(b, other)
            if not visible and not heard and other is not b.enemy:
                continue
            # ближе — важнее; тот, кто уже стреляет по нам, — приоритетнее
            score = d - (140 if other is b.enemy else 0) - (260 if heard else 0)
            if score < best_score:
                best_score, best = score, other
        return best

    def bot_act(self, b, dt):
        """Движение и огонь по текущему режиму."""
        s = self.storm
        w = b.weapon
        mx = my = 0.0
        speed = 200.0
        mode = b.mode

        if b.use_t > 0:
            b.use_t -= dt
            if b.use_t <= 0:
                self.finish_use(b)

        if mode == "fight" and b.enemy and b.enemy.alive:
            e = b.enemy
            d = dist(b.x, b.y, e.x, e.y)
            ang = math.atan2(e.y - b.y, e.x - b.x)
            ideal = self.bot_weapon_ideal(w)
            toward = 1 if d > ideal + 40 else -1 if d < ideal - 60 else 0

            # перезарядка за укрытием: если патронов нет — прячемся, а не стоим на виду
            empty = (w is None) or (w.ammo <= 0)
            hurt = b.hp < b.max_hp * 0.32 and b.shield <= 0
            if (empty or hurt) and getattr(b, "retreat_to", None) is None:
                b.retreat_to = self.bot_cover_spot(b, e)

            b.strafe_t -= dt
            if b.strafe_t <= 0:
                b.strafe_t = random.uniform(0.55, 1.5)
                b.strafe_dir *= -1

            if getattr(b, "retreat_to", None) or empty:
                goal = b.retreat_to or self.bot_pick_spot(b, 300, prefer=(e.x, e.y))
                if dist(b.x, b.y, goal[0], goal[1]) < 46:
                    b.retreat_to = None
                    goal = self.bot_pick_spot(b, 260, prefer=(e.x, e.y))
                ang_move = self.navigate(b, goal[0], goal[1], dt, force=True)
                mx, my = math.cos(ang_move), math.sin(ang_move)
                speed = 300
                if empty and not b.reloading:
                    self.start_reload(b)
            elif toward:
                strafe = 0.55 * (1 if b.strafe_dir > 0 else -1) * (0.6 + b.aggression * 0.8)
                dx = math.cos(ang) * toward + math.cos(ang + math.pi / 2) * strafe
                dy = math.sin(ang) * toward + math.sin(ang + math.pi / 2) * strafe
                move_ang = math.atan2(dy, dx)
                if not self.dir_clear(b, move_ang, 60):
                    turn = self.best_turn(b, move_ang, 60, options=(0.5, 1.0, 1.5, 2.1))
                    if turn is not None:
                        move_ang = turn
                        b.strafe_dir *= -1
                mx, my = math.cos(move_ang), math.sin(move_ang)
                speed = 236 if d > ideal + 200 else 200
            else:
                # держим дистанцию: кружим вокруг цели, скорость выше у злых ботов
                ox = math.cos(ang + math.pi / 2) * b.strafe_dir
                oy = math.sin(ang + math.pi / 2) * b.strafe_dir
                inward = 0.35 if d > ideal else -0.35
                move_ang = math.atan2(oy + math.sin(ang) * inward, ox + math.cos(ang) * inward)
                if not self.dir_clear(b, move_ang, 55):
                    b.strafe_dir *= -1
                    move_ang = math.atan2(-oy, -ox)
                mx, my = math.cos(move_ang), math.sin(move_ang)
                speed = 205

            # прицеливание: предсказание скорости цели + человеческий «завихрь»
            pred = self._predict_bot(b, e, w)
            aim_at = math.atan2(pred[1] - b.y, pred[0] - b.x) if pred else ang
            sway = (1 - b.accuracy) * 0.42 * math.sin(self.time * 2.1 + b.id * 1.7)
            b.angle = angle_lerp(b.angle, aim_at + b.aim_error + sway, (3.4 + b.accuracy * 6.5) * dt)
            sees = d < (w.range if w else 480) and self.can_see(b, e)
            b.aim_time = b.aim_time + dt if sees else 0.0
            if sees:
                b.last_seen = (e.x, e.y)
                b.last_seen_t = 0.0
            b.acquire_t = max(0.0, b.acquire_t - dt)
            b.blind_t = getattr(b, "blind_t", 0.0) + dt if not sees else 0.0
            if b.blind_t > 1.0:
                # враг спрятался: не ждём на месте, а обходим укрытие
                if b.blind_t > 3.4:
                    b.blind_t = 0.0
                    b.mode = "hunt"
                    b.target = b.last_seen or (e.x, e.y)
                else:
                    off = 1.15 if b.id % 2 else -1.15
                    ang_move = self.navigate(b, e.x + math.cos(ang + off) * 190,
                                             e.y + math.sin(ang + off) * 190, dt, force=True)
                    mx, my = math.cos(ang_move), math.sin(ang_move)
                    speed = 250

            if sees and b.aim_time > b.react_t and b.acquire_t <= 0 and b.use_t <= 0:
                b.fire_cd -= dt
                if b.fire_cd <= 0 and not b.reloading:
                    if w and w.ammo > 0:
                        if d < (w.range if w else 480) * 1.05:
                            self.shoot(b)
                    else:
                        self.start_reload(b)
                # в бою ставим стенку только когда совсем прижало — иначе это мешает
                b.build_t = getattr(b, "build_t", 0.0) - dt
                if (b.hp < 55 and b.mats >= 10 and b.build_t <= 0
                        and random.random() < dt * 2.2 * b.aggression):
                    wx_, wy_ = b.x + math.cos(ang) * 46, b.y + math.sin(ang) * 46
                    cx, cy = self.cell_of(wx_, wy_)
                    if not self.piece_at(cx, cy, "wall") and not self.world.blocked(wx_, wy_, 6):
                        self.place(b, cx, cy, "wall")
                        b.build_t = random.uniform(6, 11)
            if b.reloading:
                b.reload_t -= dt
                if b.reload_t <= 0:
                    self.finish_reload(b)
        else:
            # вне боя: лечение, лут, патруль
            if mode == "heal":
                goal = getattr(b, "retreat_to", None) or b.target
                if b.use_t <= 0 and goal:
                    if dist(b.x, b.y, goal[0], goal[1]) < 70:
                        b.mode = "roam"
                        b.retreat_to = None
                        b.target = self.pick_roam_target(b)
                if goal:
                    ang = self.navigate(b, goal[0], goal[1], dt)
                    mx, my = math.cos(ang), math.sin(ang)
                    speed = 290
            else:
                target_item = getattr(b, "loot_target", None)
                goal = (target_item.x, target_item.y) if target_item is not None and not target_item.taken \
                    else b.target
                if goal:
                    ang = self.navigate(b, goal[0], goal[1], dt)
                    mx, my = math.cos(ang), math.sin(ang)
                    speed = 306 if mode == "storm" else 288 if mode == "hunt" else 196
                    look = math.atan2(goal[1] - b.y, goal[0] - b.x)
                    b.angle = angle_lerp(b.angle, look, 6 * dt)
                # вскрыть сундук по пути
                self.bot_open_chest(b)
                if b.weapon and (b.weapon.ammo <= 0 or (b.weapon.ammo < b.weapon.mag * 0.3 and b.ammo > 0)):
                    self.start_reload(b)
                if b.reloading:
                    b.reload_t -= dt
                    if b.reload_t <= 0:
                        self.finish_reload(b)

        # расталкивание, антизалипание — общий для всех режимов
        for other in self.players:
            if other is b or not other.alive:
                continue
            d = dist(b.x, b.y, other.x, other.y)
            if d < 44 and d > 0.01:
                mx += (b.x - other.x) / d * 0.7
                my += (b.y - other.y) / d * 0.7
        if getattr(b, "unstick_t", 0) > 0:
            b.unstick_t -= dt
            mx, my = math.cos(b.unstick_ang), math.sin(b.unstick_ang)
        ml = math.hypot(mx, my)
        if ml > 1:
            mx, my = mx / ml, my / ml
        # последний фильтр «как человек»: не идём в преграду, выбираем ближайший
        # свободный угол, а если его нет — стоим (лучше постоять, чем упереться лбом)
        if math.hypot(mx, my) > 0.08:
            ang_wish = math.atan2(my, mx)
            if not self.dir_clear(b, ang_wish, 40, step=8):
                turn = self.best_turn(b, ang_wish, 40,
                                      options=(0.35, 0.7, 1.05, 1.4, 1.8, 2.3, 2.8))
                if turn is None:
                    # Все углы перекрыты: раньше бот просто стоял (это и было
                    # «застревание на невидимом блоке»). Теперь шагаем к
                    # ближайшей свободной точке — это всегда даёт выход.
                    spot = self.nearest_free(b.x, b.y, b.r + 2, rings=3)
                    if spot and dist(b.x, b.y, spot[0], spot[1]) > 4:
                        ang_spot = math.atan2(spot[1] - b.y, spot[0] - b.x)
                        mx, my = math.cos(ang_spot), math.sin(ang_spot)
                    else:
                        mx, my = math.cos(ang_wish), math.sin(ang_wish)
                else:
                    mx, my = math.cos(turn), math.sin(turn)
                    b.path = []
                    b.path_t = 0.0
        # не лезем за край карты
        margin = 90
        if b.x < margin and mx < 0:
            mx = 0.0
        elif b.x > MAP_W - margin and mx > 0:
            mx = 0.0
        if b.y < margin and my < 0:
            my = 0.0
        elif b.y > MAP_H - margin and my > 0:
            my = 0.0
        b.vx = damp(b.vx, mx * speed, 10, dt)
        b.vy = damp(b.vy, my * speed, 10, dt)
        b.moving = math.hypot(mx, my) > 0.1
        self.move_actor(b, dt, self.world.walls)
        b.stuck_timer = getattr(b, "stuck_timer", 0.0) + dt
        if b.stuck_timer > 0.35 and self.world.blocked(b.x, b.y, b.r * 0.9):
            spot = self.nearest_free(b.x, b.y, b.r + 3)
            if spot:
                b.x, b.y = spot
                b.path = []
                b.path_t = 0.0
                b.unstick_t = 0.0
                b.stuck_timer = 0.0
        if b.stuck_timer > 0.9:
            moved = dist(b.x, b.y, b.last_pos[0], b.last_pos[1])
            # ml < 0.15 значит, что бот не нашёл свободного направления:
            # его зажало на кромке преграды. Раньше в этом случае он просто
            # стоял — это и было «застревание на невидимом блоке».
            if moved < 16:
                b.path = []
                b.path_t = 0.0
                side = 1 if b.id % 2 == 0 else -1
                back = math.atan2(-b.vy, -b.vx) if (abs(b.vx) + abs(b.vy)) > 40 else None
                if back is not None and not self.step_blocked(b, back):
                    escape = back
                elif not self.step_blocked(b, b.angle + side * 1.6):
                    escape = b.angle + side * 1.6
                else:
                    escape = b.angle + side * random.uniform(1.2, 2.3)
                b.unstick_t = 0.55
                b.unstick_ang = escape
                if getattr(b, "hard_stuck", 0) > 1:
                    spot = self.nearest_free(b.x + math.cos(escape) * CELL,
                                             b.y + math.sin(escape) * CELL, b.r + 3, rings=7)
                    if spot:
                        b.x, b.y = spot
                    b.hard_stuck = 0
                b.hard_stuck = getattr(b, "hard_stuck", 0) + 1
            else:
                b.hard_stuck = 0
                if b.mode not in ("fight", "hunt"):
                    b.target = (clamp(s["x"] + random.uniform(-1, 1) * s["r"] * 0.5, 120, MAP_W - 120),
                                clamp(s["y"] + random.uniform(-1, 1) * s["r"] * 0.5, 120, MAP_H - 120))
            b.last_pos = (b.x, b.y)
            b.stuck_timer = 0.0

    def _predict_bot(self, a, e, w):
        """Упреждение с поправкой на меткость бота: слабые боты целятся «в лоб»."""
        if e is None or not e.alive:
            return None
        d = dist(a.x, a.y, e.x, e.y)
        flight = d / w.speed if w else 0.2
        lead = flight * (0.25 + a.accuracy * 0.65)
        return e.x + e.vx * lead, e.y + e.vy * lead

    # ---------------------------------------------------------------- навигация
    def body_blocked(self, x, y, r=None):
        """Та же коллизия, что в collide(): стволы с min_d = r*0.55 + a.r*0.7,
        стены статики и постройки. Нужна, чтобы ИИ не «давил» в преграду."""
        r = ACTOR_R if r is None else r
        for p in self.world.props_near(x, y, 70):
            if p.hp <= 0:
                continue
            min_d = p.r * (0.55 if p.kind == "tree" else 0.9) + r * 0.7
            if dist(x, y, p.x, p.y) < min_d:
                return True
        for (wx, wy, ww, wh) in self.world.static_walls_near(x, y, r + 40):
            nx, ny = clamp(x, wx, wx + ww), clamp(y, wy, wy + wh)
            if (x - nx) ** 2 + (y - ny) ** 2 < r * r:
                return True
        for (wx, wy, ww, wh, _p) in self.walls_near(x, y, r + 8):
            nx, ny = clamp(x, wx, wx + ww), clamp(y, wy, wy + wh)
            if (x - nx) ** 2 + (y - ny) ** 2 < r * r:
                return True
        return False

    def dir_clear(self, a, ang, length, r=None, side=0.0, step=12):
        """Свободен ли путь бойца по углу ang с учётом его габарита (body_blocked)."""
        r = (ACTOR_R if r is None else r) * 0.95
        dx, dy = math.cos(ang), math.sin(ang)
        px_, py_ = -dy, dx
        n = max(2, int(length / step))
        for i in range(1, n + 1):
            d = length * i / n
            if self.body_blocked(a.x + dx * d + px_ * side, a.y + dy * d + py_ * side, r):
                return False
        return True

    def best_turn(self, a, ang, length, options=(0.45, 0.9, 1.35, 1.8, 2.3, 2.8, 3.14)):
        """Ближайший свободный по физике угол относительно ang (сначала в сторону курса)."""
        side = 1 if a.id % 2 == 0 else -1
        for off in options:
            for sgn in (side, -side):
                if self.dir_clear(a, ang + sgn * off, length):
                    return ang + sgn * off
        return None

    def walkable(self, cx, cy):
        """Проходима ли клетка для бойца — по той же формуле, что и физика collide().

        Клетка 56×56 шире бойца, поэтому проверяем не одну точку: если хоть в одном
        из пяти смещений внутри клетки боец помещается — клетка проходима. Раньше
        проверялся только центр, и клетки у края стены или у ствола считались стеной,
        хотя боец через них проходит (это и выглядело как невидимая стена).
        """
        if cx < 1 or cy < 1 or cx >= int(MAP_W // CELL) - 1 or cy >= int(MAP_H // CELL) - 1:
            return False
        if self.piece_at(cx, cy, "wall"):
            return False
        key = (cx, cy)
        cached = self._walk_cache.get(key)
        if cached is not None:
            return cached
        r = ACTOR_R
        pad = r + 3
        trees = [(pr.x, pr.y, pr.r * TRUNK_R + r)
                 for pr in self.world.props_near(cx * CELL + CELL / 2, cy * CELL + CELL / 2, CELL + r + 40)
                 if pr.hp > 0 and pr.kind == "tree"]
        for fx, fy in _CELL_PROBES:
            x = cx * CELL + CELL * fx
            y = cy * CELL + CELL * fy
            free = True
            for (wx, wy, ww, wh) in self.world.static_walls_near(x, y, r + 8):
                if wx - r < x < wx + ww + r and wy - r < y < wy + wh + r:
                    free = False
                    break
            if free:
                for tx_, ty_, tr in trees:
                    if (tx_ - x) ** 2 + (ty_ - y) ** 2 < tr * tr:
                        free = False
                        break
            if free:
                self._walk_cache[key] = True
                return True
        self._walk_cache[key] = False
        return False

    def find_path(self, ax, ay, tx, ty, max_nodes=2600):
        """A* по сетке строительства: боты идут в обход стен и рощ, а не в лоб."""
        start = self.cell_of(ax, ay)
        goal = self.cell_of(tx, ty)
        if start == goal:
            return []
        if not self.walkable(*goal):
            # цель непроходима — берём ближайшую проходимую клетку рядом
            found = None
            for rad in (1, 2, 3, 4):
                for dy in range(-rad, rad + 1):
                    for dx in range(-rad, rad + 1):
                        c = (goal[0] + dx, goal[1] + dy)
                        if self.walkable(*c):
                            found = c
                            break
                    if found:
                        break
                if found:
                    break
            if not found:
                return []
            goal = found
        import heapq
        open_heap = [(0, start)]
        came = {start: None}
        cost = {start: 0}
        visited = 0
        while open_heap and visited < max_nodes:
            _, cur = heapq.heappop(open_heap)
            visited += 1
            if cur == goal:
                break
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
                nb = (cur[0] + dx, cur[1] + dy)
                if nb in cost or not self.valid_step(*nb):
                    continue
                # по диагонали — только если оба прямых прохода свободны (не срезаем угол здания)
                if dx and dy:
                    if not self.valid_step(cur[0] + dx, cur[1]) or not self.valid_step(cur[0], cur[1] + dy):
                        continue
                step = 1.41 if dx and dy else 1.0
                nc = cost[cur] + step
                h = abs(nb[0] - goal[0]) + abs(nb[1] - goal[1])
                cost[nb] = nc
                came[nb] = cur
                heapq.heappush(open_heap, (nc + h * 1.05, nb))
        if goal not in came:
            return []
        path = []
        node = goal
        while node is not None:
            path.append(self.free_point(*node))
            node = came[node]
        path.reverse()
        # сглаживаем: из каждой точки прыгаем по прямой в самую дальнюю видимую
        return self.smooth_path(path)

    def smooth_path(self, path, radius=12):
        """Маршрут без лишних поворотов: оставляем только точки разворота."""
        if len(path) <= 2:
            return list(path)
        out = [path[0]]
        i = 0
        while i < len(path) - 1:
            j = len(path) - 1
            while j > i + 1 and not self.clear_line(path[i][0], path[i][1], path[j][0], path[j][1],
                                                    radius, step=CELL * 0.5):
                j -= 1
            out.append(path[j])
            i = j
        return out

    def free_ahead_type(self, x, y):
        """Проходима ли точка для бойца (сетка + физика) — используется в тестах."""
        cx, cy = self.cell_of(x, y)
        return self.walkable(cx, cy) and not self.world.blocked(x, y, ACTOR_R + 1)

    def reachable_walkable(self, cx, cy):
        """Проходима ли клетка для бойца ЕГО радиусом (не «по сетке», а по физике)."""
        x, y = cx * CELL + CELL / 2, cy * CELL + CELL / 2
        return self.walkable(cx, cy) and not self.world.blocked(x, y, ACTOR_R + 1)

    def free_point(self, cx, cy):
        """Точка внутри клетки, где боец физически помещается (центр или ближняя проба)."""
        bx, by = cx * CELL + CELL / 2, cy * CELL + CELL / 2
        if not self.world.blocked(bx, by, ACTOR_R * 0.72):
            return (bx, by)
        for fx, fy in _CELL_PROBES:
            px = cx * CELL + CELL * fx
            py = cy * CELL + CELL * fy
            if not self.world.blocked(px, py, ACTOR_R * 0.72):
                return (px, py)
        return (bx, by)

    def valid_step(self, dx, dy):
        """Шаг сетки: проходимость по клетке (уже учитывает физику и кэшируется)."""
        return self.walkable(dx, dy)

    def step_blocked(self, a, angle, look=34):
        """Первый шаг в этом направлении упирается в препятствие?"""
        probe = lambda ang: self.world.blocked(a.x + math.cos(ang) * look,
                                               a.y + math.sin(ang) * look, a.r * 0.85)
        if not probe(angle):
            return False
        for off in (0.4, -0.4, 0.8, -0.8, 1.2, -1.2):
            if not probe(angle + off):
                return False        # есть куда сместиться — не считаем зажатым
        return True

    def nearest_free(self, x, y, radius, rings=5):
        """Ближайшая проходимая точка вокруг — для выхода из геометрии и зажатых углов."""
        if not self.world.blocked(x, y, radius):
            return (x, y)
        for ring in range(1, rings + 1):
            r = CELL * ring
            n = 8 * ring
            for i in range(n):
                ang = i * math.tau / n
                nx, ny = x + math.cos(ang) * r, y + math.sin(ang) * r
                if 60 < nx < MAP_W - 60 and 60 < ny < MAP_H - 60 \
                        and not self.world.blocked(nx, ny, radius):
                    return (nx, ny)
        return None

    def pick_roam_target(self, b, radius=760):
        """Точка патруля в свободном месте — не в стене, не в озере, не за краем карты."""
        for _ in range(24):
            a = random.uniform(0, math.tau)
            d = random.uniform(180, radius)
            x = clamp(b.x + math.cos(a) * d, 140, MAP_W - 140)
            y = clamp(b.y + math.sin(a) * d, 140, MAP_H - 140)
            if not self.world.blocked(x, y, b.r + 6):
                return (x, y)
        s = self.storm
        return (clamp(s["x"], 140, MAP_W - 140), clamp(s["y"], 140, MAP_H - 140))

    def clear_line(self, ax, ay, bx, by, radius=15, step=26):
        """Свободна ли прямая между точками (проверяем всю линию, а не одну точку)."""
        d = dist(ax, ay, bx, by)
        if d < 1:
            return True
        n = max(1, int(d // step))
        for i in range(1, n + 1):
            t = i / n
            if self.world.blocked(ax + (bx - ax) * t, ay + (by - ay) * t, radius):
                return False
        return True

    def navigate(self, a, tx, ty, dt, force=False):
        """Возвращает угол движения к цели с обходом препятствий.

        Проверки опираются на ту же коллизию, что и реальное движение
        (body_blocked): если по прямой боец физически не проходит — он не идёт
        в преграду лбом, а берёт маршрут или огибает её.
        """
        a.path_t -= dt
        near = dist(a.x, a.y, tx, ty)
        need = force or not a.path or a.path_t <= 0 or \
            (a.path_goal and dist(tx, ty, a.path_goal[0], a.path_goal[1]) > 140)
        straight = self.clear_line(a.x, a.y, tx, ty, radius=ACTOR_R * 0.9) if near < 520 \
            else self.clear_line(a.x, a.y, a.x + (tx - a.x) * 0.4, a.y + (ty - a.y) * 0.4,
                                 radius=ACTOR_R * 0.9)
        if need and (force or not straight or not a.path):
            a.path = self.find_path(a.x, a.y, tx, ty)
            a.path_i = 0
            a.path_goal = (tx, ty)
            a.path_t = 0.9 + (a.id % 5) * 0.08
        # цель близко и путь свободен — идём напрямую, но не в преграду
        raw = math.atan2(ty - a.y, tx - a.x)
        ang = raw
        if straight and near < 520 and self.dir_clear(a, raw, min(near, 60)):
            return raw
        # идём по точкам маршрута
        while a.path_i < len(a.path) and dist(a.x, a.y, *a.path[a.path_i]) < CELL * 0.9:
            a.path_i += 1
        if a.path_i < len(a.path):
            px, py = a.path[a.path_i]
            ang = math.atan2(py - a.y, px - a.x)
            if self.dir_clear(a, ang, 40):
                return ang
            # точка маршрута за преградой по габариту — ищем свободный проход рядом
            turn = self.best_turn(a, ang, 60)
            if turn is not None:
                return turn
        if not self.dir_clear(a, raw, 55):
            turn = self.best_turn(a, raw, 70, options=(0.6, 1.2, 1.8, 2.4, 3.0))
            if turn is not None:
                return turn
            # совсем зажало: разворот и новый маршрут
            a.path = []
            a.path_t = 0.0
            back = raw + math.pi
            return back if self.dir_clear(a, back, 70) else ang
        return raw

    def free_ahead(self, a, angle, length):
        """Свободен ли прямой путь на длину length по направлению angle.

        Проверяются ТЕ ЖЕ препятствия, что и в физике collide(): стены домов,
        постройки игрока и стволы/камни/ящики. Раньше деревья и ящики здесь не
        учитывались, и бот шёл «сквозь» них, упираясь в невидимую преграду.
        """
        dx, dy = math.cos(angle), math.sin(angle)
        ex, ey = a.x + dx * length, a.y + dy * length
        for (wx, wy, ww, wh) in self.world.static_walls_near(a.x, a.y, length + 30):
            if _seg_rect(a.x, a.y, ex, ey, wx, wy, ww, wh):
                return False
        for pr in self.world.props_near((a.x + ex) / 2, (a.y + ey) / 2, length * 0.5 + 70):
            if pr.hp <= 0:
                continue
            trunk = pr.r * (0.55 if pr.kind == "tree" else 0.9) + ACTOR_R * 0.7
            if Game._seg_circle(a.x, a.y, ex, ey, pr.x, pr.y, trunk):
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
        for off in (0.35, -0.35, 0.7, -0.7, 1.05, -1.05, 1.4, -1.4, 1.8, -1.8, 2.3, -2.3):
            if self.free_ahead(a, raw + off, length):
                return raw + off
        # Совсем зажало. Разворот на 180° пробовать нельзя: сзади обычно
        # открыто, и бот честно уходил от цели, а потом возвращался — это
        # выглядело как топтание на месте. Идём к ближайшей точке, где боец
        # помещается целиком: она почти всегда сбоку, то есть даёт обход.
        spot = self.nearest_free(a.x, a.y, a.r + 2, rings=3)
        if spot and dist(a.x, a.y, spot[0], spot[1]) > 2:
            return math.atan2(spot[1] - a.y, spot[0] - a.x)
        return raw

    @staticmethod
    def _seg_circle(ax, ay, bx, by, cx, cy, r):
        """Пересекает ли отрезок круг (для проверки стволов на пути)."""
        vx, vy = bx - ax, by - ay
        L2 = vx * vx + vy * vy
        t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((cx - ax) * vx + (cy - ay) * vy) / L2))
        dx, dy = cx - (ax + vx * t), cy - (ay + vy * t)
        return dx * dx + dy * dy < r * r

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
        cas = []
        for p in self.casings:
            p.life -= dt
            if p.life <= 0:
                continue
            f = math.exp(-p.drag * dt)
            p.vx *= f
            p.vy *= f
            p.vy += p.grav * dt
            p.x += p.vx * dt
            p.y += p.vy * dt
            cas.append(p)
        self.casings = cas
        for t in self.texts:
            t.life -= dt
            t.y -= 46 * dt
        self.texts = [t for t in self.texts if t.life > 0]

    def spawn_victory_fireworks(self):
        """Салют победы: несколько вспышек по экрану для частиц и звука взрыва."""
        p = self.player
        if p is None:
            return
        for i in range(5):
            a = i / 5 * math.tau
            x = p.x + math.cos(a) * random.uniform(80, 220)
            y = p.y + math.sin(a) * random.uniform(80, 220)
            self.add_particles(x, y, 26, (255, 214, 130) if i % 2 else (255, 168, 88),
                               speed=300, life=1.2, size=4.0)
            self.add_text(x, y, "ПОБЕДА!", GOLD)

    def update_result_clock(self, dt):
        if self.state in ("won", "dead"):
            self.result_t = min((self.result_t or 0.0) + max(0.0, dt), 120.0)

    def check_end(self, dt):
        if self.state != "playing":
            return
        if self.player.alive and self.alive_count == 1:
            self.state = "won"
            self.result_t = 0.0
            self.result = (1, self.kills, self.time)
            self.record_match()
            self.shake = 12.0
            if _sfx:
                _sfx.win()
                _sfx.play("boom")
            return
        if not self.player.alive:
            if self.spectate_t is None:
                self.spectate_t = 2.6
            self.spectate_t -= dt
            if self.spectate_t <= 0:
                self.state = "dead"
                self.result_t = 0.0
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
        self.muted = False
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
            self.sounds["click"] = self._tone(880, 660, 0.05, 0.12)
            self.sounds["back"] = self._tone(520, 380, 0.06, 0.12)
            self.sounds["toggle"] = self._tone(660, 990, 0.06, 0.14)
            self.sounds["boom"] = self._boom()
        # базовая громкость каждого сэмпла: мастер-громкость и mute применяются к ней
        self.base = {k: 0.9 for k in self.sounds}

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

    def gain(self):
        """Итоговая громкость: 0 при mute, иначе мастер-громкость."""
        if getattr(self, "muted", False):
            return 0.0
        return clamp(getattr(self, "volume", 0.7), 0.0, 1.0)

    def apply_gain(self):
        """Проставляет громкость всем сэмплам — в том числе уже играющим."""
        g = self.gain()
        for name, snd in self.sounds.items():
            if name.startswith("_"):
                continue
            try:
                snd.set_volume(g * self.base.get(name, 0.9))
            except Exception:
                pass
        try:
            ch = getattr(self, "_amb_channel", None)
            if ch:
                ch.set_volume(0.55 * g)
        except Exception:
            pass
        if g <= 0.0:
            try:
                pygame.mixer.stop()
            except Exception:
                pass

    def set_volume(self, volume):
        self.volume = clamp(volume, 0.0, 1.0)
        if self.volume > 0.0:
            self.muted = False
        self.apply_gain()

    def set_muted(self, muted):
        self.muted = bool(muted)
        self.apply_gain()

    def _boom(self):
        """Взрыв победы: низкий удар + шумовой хвост."""
        import array
        rate = 22050
        dur = 1.1
        n = int(rate * dur)
        data = array.array("h")
        prev = 0.0
        for i in range(n):
            t = i / rate
            k = i / n
            env = math.exp(-3.2 * k)
            noise = random.uniform(-1, 1)
            prev += 0.25 * (noise - prev)
            body = math.sin(2 * math.pi * (90 - 55 * k) * t) * (1 - k) ** 2
            data.append(int(32767 * clamp(0.55 * env * (prev * 0.7 + body), -1, 1)))
        return pygame.mixer.Sound(buffer=data.tobytes())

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
        ch.set_volume(0.55 * self.gain())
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
        g = self.gain()
        if g <= 0.0:
            return
        vol = clamp(1.0 - distance / 1400.0, 0.0, 1.0)
        if vol <= 0.02:
            return
        self.base[name] = clamp(vol * 0.9, 0.0, 1.0)
        s.set_volume(self.base[name] * g)
        s.play()


_sfx: Sfx | None = None
_view: "View | None" = None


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
        self.slot_select = None      # прямой выбор слота: 0 или 1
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
            self.slot_select = 0
        elif k == pygame.K_3:
            self.gun = True
            self.slot_select = 1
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
        self.slot_select = None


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


def bottom_bar_layout():
    """Строгая сетка нижней панели.

    Верхний ряд — шесть одинаковых ячеек 56×56 с одним шагом 64:
    кирка · оружие · оружие · постройка · аптечка · щит.
    Нижний ряд — полоса материалов шириной ровно в весь ряд (три равных сегмента).
    Все отступы кратны 6, ничего не выходит за подложку.
    """
    cell = 56
    step = 64
    gap = 6
    pad = 8
    n = 6
    inner_w = n * cell + (n - 1) * (step - cell)
    x0 = WIDTH / 2 - inner_w / 2
    mats_h = 34
    panel_h = cell + gap + mats_h + pad * 2
    panel_y = HEIGHT - panel_h - 6
    row1_y = panel_y + pad
    row2_y = row1_y + cell + gap
    keys = ("1", "2", "3", "B", "G", "H")
    slots = [dict(key=keys[i], x=x0 + i * step, y=row1_y, w=cell, h=cell) for i in range(n)]
    return dict(cell=cell, step=step, slot=cell, gap=gap, gap_y=gap, x0=x0, inner_w=inner_w,
                y=row1_y, slots=slots, items=slots[4:], mats=dict(x=x0, y=row2_y, w=inner_w,
                                                                  h=mats_h),
                panel=pygame.Rect(x0 - pad, panel_y, inner_w + pad * 2, panel_h))


def _fit_text(font, text, max_w, color, sizes=(12, 11, 10, 9)):
    """Текст, гарантированно влезающий в max_w: подбираем кегль, в крайнем случае режем."""
    surf = font.render(text, True, color)
    if surf.get_width() <= max_w:
        return surf
    for size in sizes:
        small = _bar_font(size).render(text, True, color)
        if small.get_width() <= max_w:
            return small
    txt = text
    while txt and _bar_font(sizes[-1]).render(txt + "…", True, color).get_width() > max_w:
        txt = txt[:-1]
    return _bar_font(sizes[-1]).render(txt + "…", True, color)


def _ammo_pair(mag, ammo, max_w, low=False):
    """Пара «магазин / запас», гарантированно влезающая в max_w."""
    res_col = GOLD if low else (152, 166, 184)
    for big, small in ((15, 10), (14, 10), (13, 9), (12, 9), (11, 8), (10, 8)):
        mag_s = _bar_font(big).render(str(mag), True, WHITE)
        res_s = _bar_font(small).render(f"/{ammo}", True, res_col)
        if mag_s.get_width() + res_s.get_width() <= max_w:
            return mag_s, res_s
    # крайний случай: при очень крупном системном шрифте режем запас
    mag_s = _bar_font(10).render(str(mag), True, WHITE)
    txt = f"/{ammo}"
    while txt and mag_s.get_width() + _bar_font(8).render(txt, True, res_col).get_width() > max_w:
        txt = txt[:-1]
    return mag_s, _bar_font(8).render(txt, True, res_col)


def _slot_label(screen, rect, text, color):
    """Подпись в нижней строке плитки: всегда по центру и в пределах ширины."""
    surf = _fit_text(_bar_font(10), text, rect.width - 10, color, sizes=(10, 9))
    screen.blit(surf, (rect.centerx - surf.get_width() / 2, rect.bottom - 15))


def p_build_label(p):
    """Короткая подпись постройки для плитки."""
    return {"wall": "СТЕНА", "floor": "ПОЛ", "ramp": "РАМПА", "cone": "КОЛПАК"}.get(
        p.build_piece, BUILD[p.build_piece]["label"].upper())


def draw_pickaxe_icon(screen, cx, cy, scale=1.0):
    """Кирка: рукоять, голова и блик — вписана в 36×36."""
    s = scale
    handle = [(cx - 13 * s, cy + 13 * s), (cx + 8 * s, cy - 10 * s)]
    pygame.draw.line(screen, (24, 18, 12), (handle[0][0], handle[0][1] + 1),
                     (handle[1][0] + 1, handle[1][1] + 1), int(7 * s))
    pygame.draw.line(screen, (138, 90, 51), handle[0], handle[1], int(5 * s))
    pygame.draw.line(screen, (176, 122, 72), (handle[0][0] + 1, handle[0][1]),
                     (handle[1][0] - 3 * s, handle[1][1] + 2 * s), 2)
    head = [(cx + 3 * s, cy - 15 * s), (cx + 15 * s, cy - 5 * s), (cx + 11 * s, cy + 1 * s),
            (cx + 1 * s, cy - 8 * s)]
    pygame.draw.polygon(screen, (30, 36, 46), [(x + 1, y + 1) for x, y in head])
    pygame.draw.polygon(screen, (170, 180, 196), head)
    pygame.draw.line(screen, (223, 231, 241), (cx + 4 * s, cy - 13 * s),
                     (cx + 13 * s, cy - 6 * s), 2)


def draw_item_icon(screen, kind, cx, cy, size, col, count):
    """Иконка расходника: аптечка — крест в корпусе, щит — щитовидная пластина."""
    if kind == "medkit":
        body = pygame.Rect(0, 0, int(size * 1.18), int(size * 0.86))
        body.center = (int(cx), int(cy) + 2)
        pygame.draw.rect(screen, shade(col, -0.62), body.inflate(2, 2), border_radius=6)
        pygame.draw.rect(screen, shade(col, -0.35), body, border_radius=6)
        pygame.draw.rect(screen, shade(col, -0.15), (body.x + 2, body.y + 2, body.width - 4,
                                                     body.height // 3), border_radius=5)
        arm_w = max(4, int(size * 0.19))
        arm_l = max(11, int(size * 0.52))
        pygame.draw.rect(screen, (250, 253, 255), (body.centerx - arm_w // 2,
                                                   body.centery - arm_l // 2, arm_w, arm_l),
                         border_radius=2)
        pygame.draw.rect(screen, (250, 253, 255), (body.centerx - arm_l // 2,
                                                   body.centery - arm_w // 2, arm_l, arm_w),
                         border_radius=2)
        pygame.draw.rect(screen, shade(col, -0.62), (body.centerx - 4, body.y - 5, 9, 5),
                         border_radius=2)
    else:
        pts = [(cx - size * 0.42, cy - size * 0.4), (cx + size * 0.42, cy - size * 0.4),
               (cx + size * 0.42, cy + size * 0.06), (cx, cy + size * 0.46),
               (cx - size * 0.42, cy + size * 0.06)]
        pygame.draw.polygon(screen, shade(col, -0.45), [(int(x), int(y)) for x, y in pts])
        inner = [(cx - size * 0.28, cy - size * 0.28), (cx + size * 0.28, cy - size * 0.28),
                 (cx + size * 0.28, cy + size * 0.02), (cx, cy + size * 0.3),
                 (cx - size * 0.28, cy + size * 0.02)]
        pygame.draw.polygon(screen, col, [(int(x), int(y)) for x, y in inner])
        pygame.draw.line(screen, (250, 253, 255), (int(cx), int(cy - size * 0.18)),
                         (int(cx), int(cy + size * 0.12)), 2)


# силуэты оружия: (длина, толщина корпуса, тип магазина, доп. детали)
WEAPONS_STYLE = {
    "pistol": (24, 5.0, "grip", ()),
    "deagle": (27, 6.2, "grip", ()),
    "smg": (32, 5.4, "stick", ("stock",)),
    "rifle": (40, 5.4, "curve", ("rail",)),
    "shotgun": (38, 5.8, "none", ("pump",)),
    "sniper": (44, 4.6, "none", ("scope", "bipod")),
    "lmg": (42, 6.0, "box", ("rail", "bipod")),
}


def draw_gun_icon(screen, wid, cx, cy, color, scale=1.0):
    """Силуэт оружия в слоте. Габарит вписан в 42×26 px при scale=1.0."""
    length, th, mag_style, extras = WEAPONS_STYLE.get(wid, (32, 5.4, "stick", ()))
    length *= scale
    th *= scale
    out = shade(color, -0.78)
    dark = shade(color, -0.4)
    mid = shade(color, -0.05)
    hi = shade(color, 0.42)

    left = cx - length / 2
    # приклад / затыльник
    if "stock" in extras or wid in ("rifle", "shotgun", "sniper", "lmg"):
        stock = [(left, cy - th * 0.2), (left + length * 0.1, cy - th * 0.55),
                 (left + length * 0.2, cy - th * 0.35), (left + length * 0.2, cy + th * 0.75),
                 (left + length * 0.06, cy + th * 0.95), (left, cy + th * 0.55)]
        pygame.draw.polygon(screen, out, [(x, y) for x, y in stock])
        pygame.draw.polygon(screen, dark, [(x, y - th * 0.15) for x, y in stock])
    body_x = left + (length * 0.18 if ("stock" in extras or wid in ("rifle", "shotgun", "sniper", "lmg")) else 0)
    body_w = length * (0.44 if mag_style != "grip" else 0.42)
    body = pygame.Rect(body_x, cy - th * 0.85, body_w, th * 1.7)
    barrel = pygame.Rect(body.right - 1, cy - th * 0.5, length - body.w - (body_x - left) + 1,
                         max(2, th * 0.5))
    # обводки
    pygame.draw.rect(screen, out, body.inflate(2, 2), border_radius=2)
    pygame.draw.rect(screen, out, barrel.inflate(2, 2), border_radius=1)
    # ствол
    pygame.draw.rect(screen, mid, barrel, border_radius=1)
    if wid == "shotgun":
        pygame.draw.rect(screen, hi, (barrel.x, barrel.y, barrel.width, max(1, barrel.height * 0.4)))
    elif wid == "sniper":
        pygame.draw.rect(screen, hi, (barrel.x, barrel.y, barrel.width, max(1, barrel.height * 0.3)))
    # корпус
    pygame.draw.rect(screen, dark, body, border_radius=2)
    pygame.draw.rect(screen, mid, (body.x + 1, body.y + 1, body.w - 2, max(2, body.h * 0.45)),
                     border_radius=2)
    pygame.draw.rect(screen, hi, (body.x + 2, body.y + 2, max(3, body.w * 0.45), max(1, th * 0.22)))
    # рукоять
    grip_w = max(3, th * 0.8)
    pygame.draw.polygon(screen, out, [
        (body.x + body.w * 0.36, body.bottom - 1), (body.x + body.w * 0.36 + grip_w, body.bottom - 1),
        (body.x + body.w * 0.4 + grip_w, body.bottom + th * 1.35),
        (body.x + body.w * 0.36, body.bottom + th * 1.45)])
    pygame.draw.polygon(screen, dark, [
        (body.x + body.w * 0.38, body.bottom + 1), (body.x + body.w * 0.36 + grip_w - 1, body.bottom + 1),
        (body.x + body.w * 0.4 + grip_w - 2, body.bottom + th * 1.2),
        (body.x + body.w * 0.38, body.bottom + th * 1.28)])
    # магазин
    if mag_style == "stick":
        mag = pygame.Rect(body.x + body.w * 0.6, body.bottom - 1, max(4, th * 0.85), th * 1.6)
        pygame.draw.rect(screen, out, mag.inflate(2, 2), border_radius=2)
        pygame.draw.rect(screen, mid, mag, border_radius=2)
    elif mag_style == "curve":
        pts = [(body.x + body.w * 0.58, body.bottom - 1), (body.x + body.w * 0.58 + th * 0.9, body.bottom - 1),
               (body.x + body.w * 0.58 + th * 1.15, body.bottom + th * 1.35),
               (body.x + body.w * 0.58 + th * 0.15, body.bottom + th * 1.15)]
        pygame.draw.polygon(screen, out, pts)
        pygame.draw.polygon(screen, mid, [(x, y) for x, y in pts])
    elif mag_style == "box":
        mag = pygame.Rect(body.x + body.w * 0.42, body.bottom - 1, max(7, body.w * 0.5), th * 1.6)
        pygame.draw.rect(screen, out, mag.inflate(2, 2), border_radius=2)
        pygame.draw.rect(screen, mid, mag, border_radius=2)
        pygame.draw.line(screen, hi, (mag.x + 2, mag.centery), (mag.right - 2, mag.centery), 1)
    # оптика, рельса, помпа, сошки
    if "scope" in extras:
        sc_r = pygame.Rect(body.x + body.w * 0.22, body.top - th * 1.35, body.w * 0.62,
                           max(3, th * 1.05))
        pygame.draw.rect(screen, out, sc_r.inflate(2, 2), border_radius=2)
        pygame.draw.rect(screen, hi, sc_r, border_radius=2)
        pygame.draw.rect(screen, dark, (sc_r.x + 2, sc_r.centery, 3, sc_r.h), border_radius=1)
    if "rail" in extras:
        pygame.draw.rect(screen, hi, (body.x + body.w * 0.2, body.top - th * 0.55,
                                      body.w * 0.55, max(2, th * 0.4)), border_radius=1)
    if "pump" in extras:
        pump = pygame.Rect(body.right + barrel.w * 0.18, barrel.centery + th * 0.25,
                           barrel.w * 0.5, max(3, th * 0.7))
        pygame.draw.rect(screen, out, pump.inflate(2, 2), border_radius=2)
        pygame.draw.rect(screen, dark, pump, border_radius=2)
    if "bipod" in extras:
        base = (body.right - body.w * 0.1, barrel.centery)
        pygame.draw.line(screen, out, base, (base[0] - th * 1.1, base[1] + th * 1.5), 2)
        pygame.draw.line(screen, out, base, (base[0] + th * 1.0, base[1] + th * 1.5), 2)





def draw_build_icon(screen, piece, cx, cy, col):
    """Иконка постройки: стена, пол, рампа или колпак — в изометрии."""
    dark = shade(col, -0.5)
    hi = shade(col, 0.35)
    w, h = 30, 16
    if piece == "wall":
        rect = pygame.Rect(cx - w / 2, cy - 13, w, 26)
        pygame.draw.rect(screen, dark, rect, border_radius=3)
        row_h = 8
        for i in range(3):
            y = rect.y + 2 + i * (row_h + 2)
            off = 0 if i % 2 == 0 else 8
            x = rect.x + 3 - off
            while x < rect.right - 3:
                pygame.draw.rect(screen, hi, (max(rect.x + 2, x), y, min(12, rect.right - 3 - x), row_h),
                                 border_radius=2)
                x += 14
        pygame.draw.rect(screen, shade(col, 0.15), rect, 1, border_radius=3)
    elif piece == "floor":
        pts = [(cx - w / 2, cy - 2), (cx, cy - 11), (cx + w / 2, cy - 2), (cx, cy + 8)]
        pygame.draw.polygon(screen, shade(col, -0.3), pts)
        pygame.draw.polygon(screen, hi, pts, 2)
    elif piece == "ramp":
        pts = [(cx - w / 2, cy + 10), (cx + w / 2 - 4, cy + 10), (cx + w / 2 - 4, cy - 10),
               (cx - w / 2, cy - 2)]
        pygame.draw.polygon(screen, shade(col, -0.3), pts)
        pygame.draw.polygon(screen, hi, pts, 2)
    else:
        pygame.draw.rect(screen, dark, (cx - w / 2, cy - 10, w, 8), border_radius=2)
        pygame.draw.circle(screen, shade(col, -0.2), (int(cx), int(cy + 2)), 8)
        pygame.draw.circle(screen, hi, (int(cx), int(cy + 2)), 8, 2)


def draw_slot_badge(screen, rect, label, color=(232, 240, 250), dim=False, left=False):
    """Бейдж клавиши в углу слота: тёмная плашка с тонкой обводкой."""
    f = _bar_font(11)
    txt = f.render(label, True, color if not dim else (128, 140, 158))
    w = max(14, txt.get_width() + 8)
    surf = pygame.Surface((w, 15), pygame.SRCALPHA)
    pygame.draw.rect(surf, (8, 12, 20, 200), (0, 0, w, 15), border_radius=4)
    pygame.draw.rect(surf, (255, 255, 255, 40), (0, 0, w, 15), 1, border_radius=4)
    bx = rect.left + 3 if left else rect.right - w - 3
    screen.blit(surf, (bx, rect.top + 3))
    screen.blit(txt, (bx + (w - txt.get_width()) / 2, rect.top + 4))


_BAR_FONTS = {}

_BAR_UNDERLAY = []


def _bar_underlay():
    """Кэш затемнения под нижней панелью (рисуется один раз)."""
    if not _BAR_UNDERLAY:
        surf = pygame.Surface((WIDTH, 190), pygame.SRCALPHA)
        steps = 96
        for i in range(steps):
            a = int(118 * (i / steps) ** 1.5)
            tall = 190 / steps + 1
            pygame.draw.rect(surf, (5, 9, 16, a), (0, i * (190 / steps), WIDTH, tall))
        _BAR_UNDERLAY.append(surf)
    return _BAR_UNDERLAY[0]





def _bar_font(size, bold=True):
    key = (size, bold)
    if key not in _BAR_FONTS:
        _BAR_FONTS[key] = pygame.font.SysFont("dejavusans", size, bold=bold)
    return _BAR_FONTS[key]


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
        self._bloom = pygame.Surface((WIDTH // 2, HEIGHT // 2), pygame.SRCALPHA)
        self._fg = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        self._wave = pygame.Surface((1024, 1024), pygame.SRCALPHA)
        self._atmos = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        self._bloom_big = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        self._cloud_tile = self._build_cloud_tile()
        self.last_cam = None
        self._vignette2 = self._build_vignette2()
        # атмосфера: дымка + тёплый солнечный блик одним слоем
        self._atmos.fill((120, 168, 210, 12))
        for i in range(10):
            a = 9 - i
            if a > 0:
                pygame.draw.circle(self._atmos, (255, 228, 170, a),
                                   (int(WIDTH * 0.82), int(HEIGHT * 0.12)), 430 - i * 38)
        # виньетка вклеена в тот же слой — HUD остаётся вне затемнения
        self._atmos.blit(self._vignette2, (0, 0))
        self._dust = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        self._hurt = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        self.quality = "high"      # low / medium / high — задаётся в меню настроек
        self.flash_sprites = []
        self.flash_bolts = []
        self._splat_surface = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        self._body_cache = {}
        self._tree_cache = {}
        self._rot_cache = {}
        self._decals = {}        # x,y -> (тип, слой) следы на земле (кровь, гильзы)
        self._splats = []        # ограниченный список для отрисовки
        self._leaf_t = 0.0
        self.widgets = []

    def _road_path(self, world, a, b):
        """Плавная кривая дороги между двумя точками (квадратичная с изгибом)."""
        mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        dx, dy = b[0] - a[0], b[1] - a[1]
        ln = math.hypot(dx, dy) or 1
        bend = math.sin(a[0] * 0.013 + b[1] * 0.011) * ln * 0.16
        cx, cy = mx - dy / ln * bend, my + dx / ln * bend
        pts = []
        steps = max(12, int(ln / 26))
        for i in range(steps + 1):
            t = i / steps
            u = 1 - t
            pts.append((u * u * a[0] + 2 * u * t * cx + t * t * b[0],
                        u * u * a[1] + 2 * u * t * cy + t * t * b[1]))
        return pts

    def _build_grass_tile(self, seed):
        """Плитка травы 512×512: пучки с тёмным основанием и светлыми кончиками,
        клевер, камешки и цветы. Повторяется по карте, поэтому деталь плотная."""
        size = 512
        tile = pygame.Surface((size, size), pygame.SRCALPHA)
        rnd = random.Random(seed)
        # тонкая пятнистость, чтобы плитка не была плоской
        # (крупную пятнистость даёт почва карты, в плитке она дала бы швы)
        # пучки травы: мягкие тёмные мазки со светлой верхушкой (без «палочек»)
        for _ in range(400):
            bx = rnd.randrange(size)
            by = rnd.randrange(size)
            dark = (46, 96, 52) if rnd.random() < 0.65 else (56, 110, 58)
            for b in range(rnd.randint(2, 3)):
                h = rnd.randint(2, 5)
                x2 = bx + rnd.randint(-3, 3)
                pygame.draw.line(tile, dark, (bx + rnd.randint(-1, 1), by), (x2, by - h), 2)
                pygame.draw.circle(tile, (96, 156, 84), (x2, by - h - 1), 1)
        # клевер и мелкие листики
        for _ in range(160):
            x, y = rnd.randrange(size), rnd.randrange(size)
            for k in range(3):
                a = k * 2.1 + rnd.uniform(0, 0.6)
                pygame.draw.circle(tile, (96, 168, 88), (int(x + math.cos(a) * 3), int(y + math.sin(a) * 3)), 2)
        # камешки и цветы
        scratch = pygame.Surface((16, 16), pygame.SRCALPHA)
        for _ in range(18):
            sx, sy = rnd.randrange(size), rnd.randrange(size)
            r = rnd.randint(1, 3)
            scratch.fill((0, 0, 0, 0))
            pygame.draw.circle(scratch, (156, 158, 146), (8, 8), r)
            pygame.draw.circle(scratch, (192, 194, 180), (7, 7), max(1, r - 1))
            self._wrap_blit(tile, scratch, sx - 8, sy - 8)
        for _ in range(14):
            sx, sy = rnd.randrange(size), rnd.randrange(size)
            petal = rnd.choice(((248, 232, 168), (246, 194, 208), (206, 214, 244), (252, 220, 150)))
            scratch.fill((0, 0, 0, 0))
            for k in range(4):
                a = k * math.pi / 2 + rnd.uniform(0, 0.4)
                pygame.draw.circle(scratch, petal, (int(8 + math.cos(a) * 2), int(8 + math.sin(a) * 2)), 2)
            pygame.draw.circle(scratch, (250, 236, 150), (8, 8), 1)
            self._wrap_blit(tile, scratch, sx - 8, sy - 8)
        return tile

    @staticmethod
    def _wrap_blit(tile, surf, x, y, size=512):
        """Рисуем спрайт с переносом через края плитки — швов при повторе нет."""
        for ox in (-size, 0, size):
            for oy in (-size, 0, size):
                tile.blit(surf, (x + ox, y + oy))

    @staticmethod
    def _offset_pt(a, b, off):
        dx, dy = b[0] - a[0], b[1] - a[1]
        ln = math.hypot(dx, dy) or 1
        return (b[0] - dy / ln * off, b[1] + dx / ln * off)

    def _render_ground(self):
        """Предрендер карты: биом, детали травы, дороги, поляны, озёра, здания, лендмарки."""
        world = self.world_for
        winter = getattr(world, "winter", False)
        night = getattr(world, "night", False)
        surf = pygame.Surface((MAP_W, MAP_H))
        surf.fill((150, 168, 196) if night else (222, 232, 244) if winter else (86, 152, 82))
        rnd = random.Random(world.seed)
        # --- крупный рельеф травы: сумма октав бесшумного «облачного» шума
        clouds = pygame.Surface((64, 64), pygame.SRCALPHA)
        if winter:
            octaves = ((28, 40, (255, 255, 255)), (13, 30, (176, 198, 226)),
                       (6, 18, (236, 244, 255)))
        else:
            octaves = ((28, 46, (150, 200, 120)), (13, 34, (46, 96, 50)),
                       (6, 20, (120, 176, 98)))
        for octave, (cell, alpha, tone) in enumerate(octaves):
            rr = random.Random(world.seed + octave * 91)
            clouds.fill((0, 0, 0, 0))
            for _ in range(cell):
                gx, gy = rr.randrange(64), rr.randrange(64)
                rad = rr.randint(3, 9)
                pygame.draw.circle(clouds, (*tone, alpha), (gx, gy), rad)
            soft = pygame.transform.smoothscale(clouds, (MAP_W // 2, MAP_H // 2))
            soft = pygame.transform.smoothscale(soft, (MAP_W, MAP_H))
            surf.blit(soft, (0, 0))
        # --- крупные пятна биома: смешиваем несколько тонов зелёного
        for _ in range(240):
            cx, cy = rnd.randrange(MAP_W), rnd.randrange(MAP_H)
            r = rnd.randint(140, 520)
            tone = rnd.choice((((120, 146, 186), (150, 172, 208), (104, 128, 168), (168, 188, 220), (132, 156, 194))
                               if night else
                               ((206, 222, 242), (255, 255, 255), (186, 206, 232), (240, 246, 255), (222, 234, 248)))
                              if winter else
                              ((80, 148, 78), (104, 174, 96), (72, 136, 80), (116, 174, 92), (94, 160, 76)))
            # мягкий край: маленький кружок растягиваем дважды
            s0 = max(6, r // 22)
            blob = pygame.Surface((s0 * 2, s0 * 2), pygame.SRCALPHA)
            pygame.draw.circle(blob, (*tone, 52), (s0, s0), s0)
            blob = pygame.transform.smoothscale(blob, (r * 2, r * 2))
            blob = pygame.transform.smoothscale(blob, (r * 2, r * 2))
            surf.blit(blob, (cx - r, cy - r))
        # --- рельеф: крупные мягкие тени и световые пятна (объём земли)
        for _ in range(120):
            cx, cy = rnd.randrange(MAP_W), rnd.randrange(MAP_H)
            rw, rh = rnd.randint(220, 640), rnd.randint(160, 420)
            if winter:
                tone = (110, 138, 180, 40) if rnd.random() < 0.55 else (255, 255, 255, 52)
            else:
                tone = (28, 62, 34, 46) if rnd.random() < 0.55 else (206, 232, 160, 42)
            # мягкое пятно: маленький кружок растягиваем дважды — резких кромок нет
            s0 = 4
            small = pygame.Surface((s0 * 2, s0 * 2), pygame.SRCALPHA)
            pygame.draw.circle(small, tone, (s0, s0), s0)
            small = pygame.transform.smoothscale(small, (rw * 2, rh * 2))
            surf.blit(small, (cx - rw, cy - rh))
        # --- плотная травяная текстура: 4 плитки 512×512, накрывают карту
        if not winter:
            tiles = [self._build_grass_tile(world.seed * 31 + i * 977) for i in range(4)]
            for ty in range(0, MAP_H, 512):
                for tx in range(0, MAP_W, 512):
                    tile = tiles[((tx // 512) * 3 + (ty // 512) * 7) % 4]
                    if rnd.random() < 0.5:
                        tile = pygame.transform.flip(tile, rnd.random() < 0.5, rnd.random() < 0.5)
                    surf.blit(tile, (tx, ty), special_flags=0)
        else:
            # снежная текстура: штрихи наста и голубые ложбинки
            for _ in range(7000):
                x, y = rnd.randrange(MAP_W), rnd.randrange(MAP_H)
                dark = rnd.random() < 0.45
                col = ((150, 172, 206) if night else (196, 212, 234)) if dark else (255, 255, 255)
                pygame.draw.line(surf, col, (x, y), (x + rnd.randint(-1, 2), y + rnd.randint(1, 3)), 1)
        # --- пучки высокой травы (тёмные/светлые гнёзда, читаемее, чем точки)
        for _ in range(0 if winter else 3400):
            cx0, cy0 = rnd.randrange(MAP_W), rnd.randrange(MAP_H)
            dark = rnd.random() < 0.55
            base = (52, 106, 56) if dark else (138, 194, 108)
            for k in range(rnd.randint(4, 9)):   # пучок, а не одиночная травинка
                bx = cx0 + rnd.randint(-22, 22)
                by = cy0 + rnd.randint(-16, 16)
                pygame.draw.line(surf, base, (bx, by), (bx + rnd.randint(-2, 2), by - rnd.randint(4, 9)), 1)
        # --- земляные проплешины
        for _ in range(0 if winter else 420):
            x, y = rnd.randrange(MAP_W), rnd.randrange(MAP_H)
            r = rnd.randint(10, 34)
            patch = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
            pygame.draw.ellipse(patch, (150, 128, 92, rnd.randint(26, 50)), (0, 0, r * 2, r * 2))
            surf.blit(patch, (x - r, y - r))
        # --- редкие цветы и камешки (зимой только камешки в снегу)
        for _ in range(300 if winter else 760):
            x, y = rnd.randrange(MAP_W), rnd.randrange(MAP_H)
            k = rnd.random()
            if k < 0.55:
                col = rnd.choice(((238, 226, 168), (240, 190, 202), (200, 210, 238), (246, 220, 146)))
                pygame.draw.circle(surf, col, (x, y), 2)
                pygame.draw.circle(surf, (252, 250, 236), (x, y), 1)
            elif k < 0.85:
                pygame.draw.circle(surf, (150, 152, 140), (x, y), rnd.randint(2, 4))
                pygame.draw.circle(surf, (176, 178, 164), (x - 1, y - 1), rnd.randint(1, 2))
            else:
                pygame.draw.circle(surf, (118, 126, 114), (x, y), rnd.randint(4, 10), 1)
        # --- светлые поляны у точек интереса
        for zx, zy, zr, _ in world.zones:
            glow = pygame.Surface((zr * 2, zr * 2), pygame.SRCALPHA)
            for k in range(5):
                gy = (255, 255, 255, 26) if winter else (168, 214, 138, 22)
                pygame.draw.circle(glow, gy, (zr, zr), int(zr * (1 - k * 0.18)))
            surf.blit(glow, (zx - zr, zy - zr))
        # --- озёра: песчаный берег, градиент воды, блики
        # Радиус озера — float (rnd.uniform в генераторе мира), а pygame и
        # random.randint требуют целых. В Python 3.12+ randint с float — это
        # TypeError, поэтому всё округляем здесь, один раз на озеро.
        for lx_f, ly_f, lr_f in world.lakes:
            lr = int(round(lr_f))
            lx, ly = int(lx_f), int(ly_f)
            if winter:
                # замёрзшее озеро: снежный берег и матовый лёд
                pygame.draw.circle(surf, (238, 246, 255) if not night else (176, 192, 218),
                                   (lx, ly), lr + int(lr * 0.16) + 6)
                pygame.draw.circle(surf, (206, 222, 240) if not night else (160, 178, 208),
                                   (lx, ly), lr + int(lr * 0.16), 5)
                pygame.draw.circle(surf, (176, 208, 232) if not night else (128, 156, 192),
                                   (lx, ly), lr)
                pygame.draw.circle(surf, (196, 224, 242) if not night else (146, 172, 206),
                                   (lx, ly), int(lr * 0.74))
                # трещины на льду
                crack = max(1, lr // 3)
                for _ in range(9):
                    a = rnd.uniform(0, math.tau)
                    d = rnd.uniform(0.2, 0.8) * lr
                    wx, wy = lx + math.cos(a) * d, ly + math.sin(a) * d
                    pygame.draw.line(surf, (150, 184, 212) if not night else (108, 138, 176),
                                     (int(wx), int(wy)), (int(wx) + rnd.randint(-crack, crack),
                                                          int(wy) + rnd.randint(-crack, crack)), 2)
                continue
            pygame.draw.circle(surf, (214, 199, 156), (lx, ly), lr + int(lr * 0.16) + 6)
            pygame.draw.circle(surf, (196, 178, 134), (lx, ly), lr + int(lr * 0.16), 5)
            pygame.draw.circle(surf, (44, 122, 168), (lx, ly), lr)
            pygame.draw.circle(surf, (58, 146, 196), (lx, ly), int(lr * 0.82))
            pygame.draw.circle(surf, (86, 176, 214), (lx, ly), int(lr * 0.55))
            for _ in range(14):
                a = rnd.uniform(0, math.tau)
                d = rnd.uniform(0.15, 0.88) * lr
                ln = rnd.randint(10, max(11, int(lr * 0.4)))
                wx, wy = lx + math.cos(a) * d, ly + math.sin(a) * d
                pygame.draw.line(surf, (168, 224, 244), (int(wx), int(wy)),
                                 (int(wx) + ln, int(wy) + rnd.randint(-2, 2)), 2)
        # --- дороги: широкая подложка + утоптанная середина + камешки по краям
        roads = getattr(world, "roads", [])
        if roads:
            for (x1, y1, x2, y2, _w) in roads:
                pts = self._road_path(world, (x1, y1), (x2, y2))
                if len(pts) < 2:
                    continue
                if winter:
                    pygame.draw.lines(surf, (176, 192, 214) if not night else (128, 148, 182), False, pts, ROAD_W + 12)
                    pygame.draw.lines(surf, (206, 218, 236) if not night else (150, 170, 200), False, pts, ROAD_W)
                    pygame.draw.lines(surf, (224, 234, 248) if not night else (168, 186, 214), False, pts, int(ROAD_W * 0.62))
                    pygame.draw.lines(surf, (240, 248, 255) if not night else (182, 198, 224), False, pts, 3)
                else:
                    pygame.draw.lines(surf, (128, 132, 104), False, pts, ROAD_W + 12)
                    pygame.draw.lines(surf, (176, 158, 120), False, pts, ROAD_W)
                    pygame.draw.lines(surf, (194, 176, 137), False, pts, int(ROAD_W * 0.62))
                    pygame.draw.lines(surf, (208, 192, 154), False, pts, 3)
                # две колеи: дорога выглядит наезженной
                for side in (-1, 1):
                    off = [self._offset_pt(a, b, side * 9) for a, b in zip(pts, pts[1:])]
                    ruts = [pts[0]] + off
                    pygame.draw.lines(surf, (166, 148, 112), False, ruts, 3)
                    pygame.draw.lines(surf, (184, 166, 128), False, [(x, y - 1) for x, y in ruts], 1)
                for i in range(0, len(pts), 3):
                    x, y = pts[i]
                    for _ in range(2):
                        ox, oy = rnd.uniform(-ROAD_W / 2, ROAD_W / 2), rnd.uniform(-ROAD_W / 2, ROAD_W / 2)
                        if rnd.random() < 0.5:
                            pygame.draw.circle(surf, (162, 150, 122), (int(x + ox), int(y + oy)), rnd.randint(1, 3))
                        else:
                            pygame.draw.line(surf, (150, 158, 118), (x + ox, y + oy),
                                             (x + ox + rnd.randint(-2, 2), y + oy - rnd.randint(2, 5)))
            # перекрёстки — утоптанные круги в центрах зон
            for zx, zy, zr, _ in world.zones:
                pygame.draw.circle(surf, (172, 154, 118), (zx, zy), int(ROAD_W * 1.25))
                pygame.draw.circle(surf, (192, 174, 136), (zx, zy), int(ROAD_W * 0.8))
        # --- площадки зданий: бетон с трещинами
        for b in world.buildings:
            pygame.draw.rect(surf, (96, 100, 92), (b.x - 10, b.y - 10, b.w + 20, b.h + 20), border_radius=6)
            pygame.draw.rect(surf, (146, 142, 128), (b.x - 4, b.y - 4, b.w + 8, b.h + 8), border_radius=4)
            pygame.draw.rect(surf, (168, 162, 144), (b.x, b.y, b.w, b.h))
            for tx in range(int(b.x) + 6, int(b.x + b.w) - 6, 24):
                pygame.draw.line(surf, (154, 148, 132), (tx, b.y + 4), (tx, b.y + b.h - 4), 1)
            for ty in range(int(b.y) + 6, int(b.y + b.h) - 6, 24):
                pygame.draw.line(surf, (154, 148, 132), (b.x + 4, ty), (b.x + b.w - 4, ty), 1)
            for _ in range(10):
                x0 = rnd.randint(int(b.x), int(b.x + b.w) - 1)
                y0 = rnd.randint(int(b.y), int(b.y + b.h) - 1)
                pygame.draw.line(surf, (128, 122, 108), (x0, y0),
                                 (x0 + rnd.randint(-16, 16), y0 + rnd.randint(-16, 16)), 1)
        for lx, ly, name in getattr(world, "landmarks", []):
            ring = pygame.Surface((400, 400), pygame.SRCALPHA)
            for k, rad in enumerate((168, 132, 92)):
                pygame.draw.circle(ring, (232, 214, 172, 52 - k * 8), (200, 200), rad, 5)
                pygame.draw.circle(ring, (250, 240, 210, 30), (200, 200), rad - 6, 2)
            surf.blit(ring, (lx - 200, ly - 200))
            pygame.draw.circle(surf, (206, 188, 148), (lx, ly), 44)
            pygame.draw.circle(surf, (226, 208, 168), (lx, ly), 30)
        return surf

    @property
    def world_for(self):
        return self._world

    def bind(self, game):
        self._world = game.world
        season = getattr(game.world, "season", "summer")
        if getattr(self, "_ground_season", None) != season or self.ground is None:
            self._ground_season = season
            self._ground_cache.pop(season, None) if hasattr(self, "_ground_cache") else None
            self.ground = self._render_ground()

    # ---------------------------------------------------------------- draw
    def draw(self, game, cam, mouse_screen):
        screen = self.screen
        self.last_cam = cam
        # виджеты живут поверх всего кадра (урон, киллфид, попапы, метки урона)
        self.widgets = []
        screen.fill((26, 52, 33))
        ox, oy = cam.to_screen(0, 0)
        screen.blit(self.ground, (ox, oy))
        self.draw_storm(game, cam)
        self.draw_water(game, cam)
        self.draw_splats(game, cam)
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
        self.draw_casings(game, cam)
        self.draw_particles(game, cam)
        self.draw_texts(game, cam)
        quality = getattr(self, "quality", "high")
        if quality != "low":
            self.draw_lighting(game, cam)
            if getattr(self, "detail", True):
                self.draw_canopy(game, cam)
        if quality == "high":
            self.draw_post(game)
            self.draw_bloom(game)
        self.draw_foreground(game, cam)
        if getattr(game.world, "winter", False):
            self.draw_snowfall(game)
        self.draw_vignette()
        if not getattr(self, "hide_hud", False):
            self.draw_hud(game, mouse_screen)
            self.draw_widgets(game, cam)

    def draw_snowfall(self, game):
        """Снегопад в экранных координатах — дешёвый и одинаковый на всех ПК."""
        night = getattr(game.world, "night", False)
        count = 130 if night else 80
        t = game.time
        h = HEIGHT
        for i in range(count):
            seed = i * 12.9898
            drift = (t * (26 + (i % 5) * 9) + seed * 40) % (h + 120)
            x = ((math.sin(seed) * 0.5 + 0.5) * WIDTH + math.sin(t * 0.5 + i) * 22 + drift * 0.24) % WIDTH
            y = drift - 60
            size = 1 + (i % 3) * 0.7
            alpha = (0.5 if night else 0.75) * (0.5 + (i % 4) / 4)
            dot = pygame.Surface((6, 6), pygame.SRCALPHA)
            pygame.draw.circle(dot, (255, 255, 255, int(alpha * 255)), (3, 3), int(size) + 1)
            self.screen.blit(dot, (x - 3, y - 3))

    def draw_splats(self, game, cam):
        """Кровь и подпалины остаются на земле — следы боя."""
        surf = self._splat_surface
        surf.fill((0, 0, 0, 0))
        any_ = False
        for sp in game.splats:
            age = game.time - sp["t"]
            if age > 14:
                continue
            sx, sy = cam.to_screen(sp["x"], sp["y"])
            if not (-60 < sx < WIDTH + 60 and -60 < sy < HEIGHT + 60):
                continue
            fade = max(0.0, 1.0 - age / 14)
            r = sp["r"]
            col = sp["color"]
            pygame.draw.ellipse(surf, (*col, int(90 * fade)), (sx - r, sy - r * 0.6, r * 2, r * 1.2))
            pygame.draw.ellipse(surf, (*col, int(60 * fade)), (sx - r * 1.6, sy - r * 0.3, r, r * 0.7))
            pygame.draw.circle(surf, (*col, int(70 * fade)), (int(sx + r * 0.9), int(sy)),
                               max(1, int(r) // 3))
            any_ = True
        if any_:
            self.screen.blit(surf, (0, 0))

    def draw_water(self, game, cam):
        """Анимированная вода: бегущие блики и рябь от ветра."""
        if getattr(game.world, "winter", False):
            return      # на зимних картах озёра замёрзли — вода не нужна
        t = game.time
        for lx, ly, lr in game.world.lakes:
            sx, sy = cam.to_screen(lx, ly)
            if sx + lr < -40 or sx - lr > WIDTH + 40 or sy + lr < -40 or sy - lr > HEIGHT + 40:
                continue
            rr = int(lr)
            clip = pygame.Rect(int(sx - rr), int(sy - rr), rr * 2, rr * 2)
            if clip.width <= 0 or clip.height <= 0:
                continue
            wave = self._wave
            wave.fill((0, 0, 0, 0))
            for k in range(5):
                phase = t * 0.55 + k * 1.3 + lx * 0.01
                yoff = (math.sin(phase) * 0.5) * rr * 0.7
                wdt = int(rr * (0.35 + 0.28 * math.sin(phase * 0.7 + k)))
                xx = rr + math.cos(phase) * rr * 0.3
                yy = rr + yoff
                pygame.draw.ellipse(wave, (200, 240, 255, 46), (xx - wdt, yy - 3, wdt * 2, 5), 2)
            for k in range(9):
                phase = t * 1.4 + k * 2.7 + lx
                gx = rr + math.cos(phase * 0.6 + k) * rr * 0.72
                gy = rr + math.sin(phase * 0.9 + k * 1.7) * rr * 0.72
                a = int(120 + 110 * math.sin(t * 4 + k * 2))
                if a > 0:
                    pygame.draw.line(wave, (235, 250, 255, min(180, a)),
                                     (gx, gy), (gx + 10 - k, gy), 2)
            circle_mask = pygame.Surface((rr * 2, rr * 2), pygame.SRCALPHA)
            pygame.draw.circle(circle_mask, (255, 255, 255, 255), (rr, rr), rr)
            wave.blit(circle_mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
            self.screen.blit(wave, (clip.x, clip.y), (0, 0, clip.width, clip.height))

    def draw_bloom(self, game):
        """Свечение только от источников света: пули, вспышки, лут, взрывы."""
        self._bloom_parity = 1 - getattr(self, "_bloom_parity", 0)
        if self._bloom_parity and getattr(self, "_bloom_ready", False):
            self.screen.blit(self._bloom_big, (0, 0), special_flags=pygame.BLEND_RGBA_ADD)
            return
        mini = self._bloom
        mini.fill((0, 0, 0, 0))
        drew = False
        for b in game.bullets[-40:]:
            sx, sy = self.last_cam.to_screen(b.x, b.y) if self.last_cam else (0, 0)
            if -40 < sx < WIDTH + 40 and -40 < sy < HEIGHT + 40:
                pygame.draw.circle(mini, (*b.color[:3], 80), (int(sx / 2), int(sy / 2)),
                                   6 if b.big else 4)
                drew = True
        for f in self.flash_sprites:
            sx, sy = self.last_cam.to_screen(f.x, f.y) if self.last_cam else (0, 0)
            k = max(0.0, f.life / max(1.0, f.max_life))
            pygame.draw.circle(mini, (255, 240, 200, int(120 * k)), (int(sx / 2), int(sy / 2)),
                               int(9 + 6 * k))
            drew = True
        for item in game.world.loot:
            if item.taken:
                continue
            sx, sy = self.last_cam.to_screen(item.x, item.y) if self.last_cam else (0, 0)
            if -30 < sx < WIDTH + 30 and -30 < sy < HEIGHT + 30:
                col = item.weapon.color if item.weapon else item.color
                pygame.draw.circle(mini, (*col[:3], 30), (int(sx / 2), int(sy / 2)), 3)
                drew = True
        for p in game.particles[-120:]:
            if p.life / max(0.001, p.max_life) < 0.3:
                continue
            sx, sy = self.last_cam.to_screen(p.x, p.y) if self.last_cam else (0, 0)
            if -20 < sx < WIDTH + 20 and -20 < sy < HEIGHT + 20:
                pygame.draw.circle(mini, (*p.color[:3], 60), (int(sx / 2), int(sy / 2)),
                                   max(2, int(p.size * 0.7)))
                drew = True
        if not drew:
            return
        big = self._bloom_big
        pygame.transform.smoothscale(mini, (WIDTH, HEIGHT), big)
        big.set_alpha(80)
        self._bloom_ready = True
        self.screen.blit(big, (0, 0), special_flags=pygame.BLEND_RGBA_ADD)

    def _build_cloud_tile(self):
        """Мягкая плитка облачных теней (один раз, потом только сдвиг)."""
        size = 1024
        tile = pygame.Surface((size, size), pygame.SRCALPHA)
        rnd = random.Random(1337)
        for _ in range(26):
            cx, cy = rnd.randrange(size), rnd.randrange(size)
            rx, ry = rnd.randint(90, 240), rnd.randint(60, 150)
            for k in range(5):
                a = 12 - k * 2
                pygame.draw.ellipse(tile, (16, 34, 28, max(2, a)),
                                    (cx - rx + k * 8, cy - ry + k * 5, rx * 2 - k * 16, ry * 2 - k * 10))
        return tile

    def draw_canopy(self, game, cam):
        """Облачные тени плывут по земле с параллаксом — карта кажется огромной."""
        tile = self._cloud_tile
        size = tile.get_width()
        speed = game.time * 14
        ox = (-cam.x * 0.12 + speed) % size
        oy = (-cam.y * 0.12 + speed * 0.4) % size
        x0 = int(ox) - size
        y0 = int(oy) - size
        # 4 блита максимум покрывают экран
        for tx in (x0, x0 + size):
            for ty in (y0, y0 + size):
                self.screen.blit(tile, (tx, ty))

    def draw_foreground(self, game, cam):
        """Передний план: редкие травинки у нижней кромки, для глубины кадра."""
        ox, oy = cam.x - WIDTH / 2, cam.y - HEIGHT / 2
        rnd = random.Random(int(ox) // 41 + int(oy) // 41 * 7919 + 4)
        fg = self._fg
        fg.fill((0, 0, 0, 0))
        if getattr(game.world, "winter", False):
            return      # снег: травинки на переднем плане не растут
        for i in range(22):
            x = rnd.randint(-20, WIDTH + 20)
            h = rnd.randint(18, 46)
            lean = rnd.randint(-14, 14)
            sway = math.sin(game.time * 1.4 + i * 1.1) * 4
            col = rnd.choice(((46, 104, 56, 150), (58, 124, 64, 130), (38, 92, 48, 160)))
            pygame.draw.lines(fg, col, False, [(x, HEIGHT + 6),
                                               (x + lean * 0.4 + sway * 0.5, HEIGHT - h * 0.55),
                                               (x + lean + sway, HEIGHT - h)], rnd.choice((3, 4)))
            if rnd.random() < 0.22:
                pygame.draw.circle(fg, (250, 238, 186, 170), (int(x + lean + sway), int(HEIGHT - h)), 3)
        self.screen.blit(fg, (0, 0))

    def draw_vignette(self):
        """Виньетка уже вклеена в слой атмосферы (один блит вместо двух)."""
        pass

    def draw_post(self, game):
        """Пост-обработка: воздушная дымка, тёплый блик, виньетка и вспышка урона."""
        # лёгкая дымка и тёплый блик одним готовым слоем
        self.screen.blit(self._atmos, (0, 0))
        # пылинки в воздухе
        t = game.time
        dust = self._dust
        dust.fill((0, 0, 0, 0))
        for i in range(20):
            dx = (math.sin(t * 0.3 + i * 1.7) * 0.5 + 0.5) * WIDTH
            dy = (math.cos(t * 0.22 + i * 2.3) * 0.5 + 0.5) * HEIGHT
            a = 26 + int(20 * math.sin(t * 1.6 + i))
            pygame.draw.circle(dust, (255, 250, 226, max(0, a)), (int(dx), int(dy)), 2)
        self.screen.blit(dust, (0, 0))
        if game.hurt_flash > 0:
            v = min(0.55, game.hurt_flash)
            self._hurt.fill((190, 30, 30, int(v * 110)))
            pygame.draw.rect(self._hurt, (120, 0, 0, int(v * 120)), (0, 0, WIDTH, HEIGHT), 46)
            self.screen.blit(self._hurt, (0, 0))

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
        """Динамический свет: тёплые источники, дульные вспышки и холодный шторм."""
        lights = self._lights
        lights.fill((0, 0, 0, 0))
        drew = False
        # дульные вспышки выстрелов — самые яркие
        for f in self.flash_sprites:
            fx, fy = cam.to_screen(f.x, f.y)
            k = max(0.0, f.life / max(1.0, f.max_life))
            pygame.draw.circle(lights, (255, 228, 150, int(120 * k)), (int(fx), int(fy)), int(46 + 26 * k))
            pygame.draw.circle(lights, (255, 252, 225, int(150 * k)), (int(fx), int(fy)), int(16 + 8 * k))
            drew = True
        # светящиеся пули
        for b in game.bullets[-45:]:
            sx, sy = cam.to_screen(b.x, b.y)
            if -50 < sx < WIDTH + 50 and -50 < sy < HEIGHT + 50:
                pygame.draw.circle(lights, (*b.color, 60), (int(sx), int(sy)), 30)
                pygame.draw.circle(lights, (*b.color, 40), (int(sx), int(sy)), 12)
                drew = True
        # сундуки пульсируют золотом
        for c in game.world.chests:
            if c.opened:
                continue
            sx, sy = cam.to_screen(c.x, c.y)
            if -90 < sx < WIDTH + 90 and -90 < sy < HEIGHT + 90:
                pulse = 0.6 + 0.4 * math.sin(game.time * 2.2 + c.x)
                pygame.draw.circle(lights, (255, 196, 96, int(26 * pulse)), (int(sx), int(sy)), 62)
                pygame.draw.circle(lights, (255, 232, 168, int(34 * pulse)), (int(sx), int(sy)), 26)
                drew = True
        # лут-маячки и конусы света от построек-колпаков
        for item in game.world.loot:
            if item.taken:
                continue
            sx, sy = cam.to_screen(item.x, item.y)
            if -50 < sx < WIDTH + 50 and -50 < sy < HEIGHT + 50:
                col = item.weapon.color if item.weapon else item.color
                pygame.draw.circle(lights, (*col[:3], 30), (int(sx), int(sy)), 22)
                drew = True
        # игрок — тёплый круг, боты — слабый
        for a in game.players:
            if not a.alive:
                continue
            sx, sy = cam.to_screen(a.x, a.y)
            if -80 < sx < WIDTH + 80 and -80 < sy < HEIGHT + 80:
                if a is game.player:
                    pygame.draw.circle(lights, (255, 244, 210, 30), (int(sx), int(sy)), 96)
                    pygame.draw.circle(lights, (255, 250, 230, 22), (int(sx), int(sy)), 52)
                else:
                    pygame.draw.circle(lights, (220, 236, 255, 12), (int(sx), int(sy)), 54)
                drew = True
        if drew:
            self.screen.blit(lights, (0, 0))
        # вспышки выстрелов живут несколько кадров и плавно гаснут
        for p in self.flash_sprites:
            p.life -= 1
        self.flash_sprites = [p for p in self.flash_sprites if p.life > 0]

    def _build_vignette2(self):
        """Мягкая кинематографичная виньетка (радиальная, а не рамка)."""
        surf = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        rings = 26
        for i in range(rings):
            k = i / rings
            alpha = int(6 + 74 * k ** 2.4)
            # pygame требует целые координаты и толщину линии (Python 3.12+ —
            # без поблажек), поэтому собираем прямоугольник через int
            pygame.draw.ellipse(surf, (6, 12, 22, alpha),
                                (int(WIDTH / 2 - WIDTH * 0.5 + i * 6),
                                 int(HEIGHT / 2 - HEIGHT * 0.5 + i * 4),
                                 int(WIDTH - i * 12), int(HEIGHT - i * 8)), 14)
        return surf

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
                pygame.draw.circle(glow, (*col, 46), (22, 22), 21)
                self.screen.blit(glow, (sx - 22, sy - 22))
                self.draw_loot_gun(item.weapon, int(sx), int(sy), col)
                if game.player and dist(item.x, item.y, game.player.x, game.player.y) < 300 \
                        and not self._hud_blocked(sx, sy):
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
            self.draw_chest(c, sx, sy)
            if not c.opened and not self._hud_blocked(sx, sy - 26):
                self.fonts.tiny_badge(self.screen, "F", int(sx), int(sy) - 26, GOLD)

    def draw_loot_gun(self, weapon, sx, sy, col):
        """Лежащее оружие на земле: подставка-плашка, силуэт ствола и блик."""
        plate = pygame.Rect(sx - 16, sy - 9, 32, 18)
        sh = pygame.Surface((plate.width, plate.height), pygame.SRCALPHA)
        pygame.draw.rect(sh, (8, 12, 20, 130), (0, 0, plate.width, plate.height), border_radius=6)
        pygame.draw.rect(sh, (*col, 200), (0, 0, plate.width, plate.height), 1, border_radius=6)
        pygame.draw.rect(sh, (*shade(col, -0.5), 90), (0, 0, plate.width, plate.height // 2),
                         border_radius=6)
        self.screen.blit(sh, plate.topleft)
        draw_gun_icon(self.screen, weapon.id, sx, sy, col, scale=0.62)
        pygame.draw.line(self.screen, shade(col, 0.5), (sx - 11, sy - 7), (sx + 5, sy - 7), 1)

    def draw_chest(self, c, sx, sy):
        """Сундук: объёмный корпус, крышка дугой, металлические полосы и замок."""
        w, h = 36, 26
        x, y = sx - w / 2, sy - h / 2
        wood = (150, 100, 48) if not c.opened else (104, 74, 42)
        dark = shade(wood, -0.45)
        light = shade(wood, 0.28)
        self.draw_shadow(sx + 3, sy + h / 2 - 1, 20, 7, 90)
        if c.opened:
            # открытая крышка откинута назад
            pygame.draw.rect(self.screen, dark, (x, y - 9, w, 9), border_radius=4)
            pygame.draw.rect(self.screen, (30, 24, 20), (x + 3, y + 1, w - 6, 6), border_radius=3)
            pygame.draw.rect(self.screen, wood, (x, y + 5, w, h - 5), border_radius=4)
        else:
            pygame.draw.rect(self.screen, dark, (x, y + 4, w, h - 4), border_radius=4)
            pygame.draw.rect(self.screen, wood, (x + 1, y + 5, w - 2, h - 7), border_radius=3)
            # крышка: полукруг сверху
            pygame.draw.ellipse(self.screen, dark, (x, y - 3, w, 16))
            pygame.draw.ellipse(self.screen, shade(wood, 0.1), (x + 1, y - 2, w - 2, 13))
            pygame.draw.rect(self.screen, light, (x + 3, y, w - 6, 2), border_radius=1)
        # металлические полосы
        for ox in (5, w - 9):
            pygame.draw.rect(self.screen, (198, 158, 74), (x + ox, y + 1, 4, h - 6), border_radius=1)
            pygame.draw.rect(self.screen, (246, 214, 130), (x + ox, y + 1, 4, 1))
        pygame.draw.rect(self.screen, (176, 138, 62), (x + 1, y + h - 10, w - 2, 3))
        # замок
        pygame.draw.rect(self.screen, (52, 44, 34), (sx - 4, sy - 4, 8, 9), border_radius=2)
        pygame.draw.rect(self.screen, (232, 196, 96), (sx - 3, sy - 3, 6, 7), border_radius=1)
        pygame.draw.circle(self.screen, (48, 38, 24), (int(sx), int(sy + 1)), 1)
        pygame.draw.rect(self.screen, (24, 20, 16), (x, y, w, h), 1, border_radius=4)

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
        # только видимые объекты (по пространственной сетке), сортировка по Y
        vis = [o for o in game.world.props_near(cam.x, cam.y, 900) if o.hp > 0]
        vis.sort(key=lambda o: o.y)
        for p in vis:
            if p.hp <= 0:
                continue
            if max_y is not None and p.y <= max_y:
                continue
            sx, sy = cam.to_screen(p.x, p.y)
            if not (-60 < sx < WIDTH + 60 and -60 < sy < HEIGHT + 60):
                continue
            if p.kind == "tree":
                self.draw_tree(game, p, sx, sy)
            elif p.kind == "rock":
                self.draw_rock(p, sx, sy)
            elif p.kind == "crate":
                self.draw_crate(p, sx, sy)
            elif p.kind == "barrel":
                self.draw_barrel(p, sx, sy)
            else:
                self.draw_bush(p, sx, sy)
            if p.hp < p.max_hp:
                pygame.draw.rect(self.screen, (30, 40, 28), (sx - p.r * 0.5, sy - p.r * 1.5, p.r, 4))
                pygame.draw.rect(self.screen, (150, 220, 130),
                                 (sx - p.r * 0.5, sy - p.r * 1.5, p.r * (p.hp / p.max_hp), 4))

    # ------------------------------------------------------------- детали
    def _tree_sprite(self, color, r):
        """Предрендеренная крона: рваный контур из «комков» листвы, глубина и блики."""
        key = (color, int(r))
        cached = self._tree_cache.get(key)
        if cached is not None:
            return cached
        rr = int(r * 2.3)
        surf = pygame.Surface((rr * 2, rr * 2), pygame.SRCALPHA)
        c = rr
        rnd = random.Random(int(color[0] * 131 + color[1] * 17 + color[2] * 7 + r))
        # тёмная подложка с неровным краем
        pygame.draw.circle(surf, shade(color, -0.56), (c, c), int(r * 0.96))
        for _ in range(16):
            a = rnd.uniform(0, math.tau)
            d = rnd.uniform(r * 0.58, r * 0.84)
            pygame.draw.circle(surf, shade(color, -0.56),
                               (int(c + math.cos(a) * d), int(c + math.sin(a) * d)),
                               rnd.randint(int(r * 0.16), int(r * 0.26)))
        # освещённая масса со смещением к свету (верх-лево)
        pygame.draw.circle(surf, shade(color, -0.2), (c - int(r * 0.06), c - int(r * 0.1)), int(r * 0.86))
        for _ in range(20):
            a = rnd.uniform(0, math.tau)
            d = rnd.uniform(0, r * 0.6)
            pygame.draw.circle(surf, shade(color, rnd.choice((-0.24, -0.12, 0.06))),
                               (int(c - r * 0.06 + math.cos(a) * d), int(c - r * 0.1 + math.sin(a) * d)),
                               rnd.randint(int(r * 0.16), int(r * 0.3)))
        # листовая фактура: мягкие пятна малого контраста (без «пузырей»)
        for _ in range(int(30 + r * 1.2)):
            a = rnd.uniform(0, math.tau)
            d = rnd.uniform(0, r * 0.78)
            bx = c - r * 0.08 + math.cos(a) * d
            by = c - r * 0.12 + math.sin(a) * d
            rad = rnd.randint(2, max(2, int(r * 0.09)))
            pygame.draw.circle(surf, shade(color, rnd.choice((0.1, 0.16, -0.12, -0.18))),
                               (int(bx), int(by)), rad)
        # редкие яркие блики на освещённой стороне
        for _ in range(int(4 + r * 0.25)):
            a = rnd.uniform(0, math.tau)
            d = rnd.uniform(0, r * 0.5)
            pygame.draw.circle(surf, shade(color, 0.34),
                               (int(c - r * 0.24 + math.cos(a) * d), int(c - r * 0.32 + math.sin(a) * d)), 2)
        self._tree_cache[key] = surf
        return surf

    def draw_tree(self, game, p, sx, sy):
        """Дерево: ствол с корнями, несколько слоёв кроны и блики."""
        r = p.r
        sway = math.sin(game.time * 1.1 + p.sway) * (1.6 + r * 0.05)
        top = sy - r * 0.35
        self.draw_shadow(sx + r * 0.62, sy + r * 0.96, int(r * 1.42), int(r * 0.5), 104)
        # корни и ствол
        pygame.draw.polygon(self.screen, (78, 54, 32), [(sx - r * 0.2, sy + r * 0.95), (sx + r * 0.2, sy + r * 0.95),
                                                       (sx + r * 0.13, top + r * 0.3), (sx - r * 0.13, top + r * 0.3)])
        pygame.draw.polygon(self.screen, (128, 92, 54), [(sx - r * 0.16, sy + r * 0.9), (sx + r * 0.02, sy + r * 0.9),
                                                        (sx + r * 0.02, top + r * 0.3), (sx - r * 0.1, top + r * 0.3)])
        for k in range(3):
            a = -0.9 + k * 0.9
            pygame.draw.line(self.screen, (96, 66, 38), (sx, sy + r * 0.62),
                             (sx + math.cos(a) * r * 0.34, sy + r * 0.95 + math.sin(a) * r * 0.1), 3)
        # крона одним предрендеренным спрайтом + покачивание от ветра
        canopy = self._tree_sprite(p.color, r)
        size = canopy.get_width()
        self.screen.blit(canopy, (int(sx - size / 2 + sway * 0.8), int(top - size / 2 - r * 0.12)))
        # зима: снежные шапки на кроне — карта сразу читается как новогодняя
        if getattr(game.world, "winter", False):
            snow = self._snow_cap(int(r))
            self.screen.blit(snow, (int(sx - size / 2 + sway * 0.8), int(top - size / 2 - r * 0.12)))

    def _snow_cap(self, r):
        """Шапки снега на ёлке (кэшируется по радиусу)."""
        key = ("snow", int(r))
        cached = self._tree_cache.get(key)
        if cached is not None:
            return cached
        rr = int(r * 2.3)
        surf = pygame.Surface((rr * 2, rr * 2), pygame.SRCALPHA)
        c = rr
        for i in range(5):
            a = -2.5 + i * 0.62
            d = r * (0.56 + (i % 2) * 0.16)
            x = int(c + math.cos(a) * d)
            y = int(c + math.sin(a) * d - r * 0.12)
            pygame.draw.ellipse(surf, (244, 249, 255),
                                (x - int(r * 0.3), y - int(r * 0.16), int(r * 0.6), int(r * 0.32)))
        pygame.draw.ellipse(surf, (248, 252, 255),
                            (int(c - r * 0.44), int(c - r * 0.72 - r * 0.2), int(r * 0.88), int(r * 0.4)))
        self._tree_cache[key] = surf
        return surf

    def draw_rock(self, p, sx, sy):
        """Валун: гранёный камень с освещёнными плоскостями, мхом и трещинами."""
        r = p.r
        key = ("rock", p.color, int(r))
        sprite = self._tree_cache.get(key)
        if sprite is None:
            size = int(r * 2.5)
            sprite = pygame.Surface((size, size), pygame.SRCALPHA)
            c = size // 2
            rnd = random.Random(int(p.color[0] * 31 + p.color[2] * 7 + r))
            base = p.color
            # нижняя тёмная плоскость (основание)
            pygame.draw.polygon(sprite, shade(base, -0.62),
                                [(c - r, c + r * 0.5), (c - r * 0.55, c + r * 0.92),
                                 (c + r * 0.6, c + r * 0.9), (c + r * 1.0, c + r * 0.35)])
            # основной силуэт
            body = [(c - r * 1.0, c + r * 0.34), (c - r * 0.74, c - r * 0.5),
                    (c - r * 0.12, c - r * 0.95), (c + r * 0.58, c - r * 0.62),
                    (c + r * 1.0, c + r * 0.12), (c + r * 0.58, c + r * 0.78),
                    (c - r * 0.42, c + r * 0.84)]
            pygame.draw.polygon(sprite, base, body)
            # левая освещённая грань
            pygame.draw.polygon(sprite, shade(base, 0.3),
                                [(c - r * 0.74, c - r * 0.5), (c - r * 0.12, c - r * 0.95),
                                 (c - r * 0.02, c - r * 0.1), (c - r * 0.52, c + r * 0.1)])
            # правая теневая грань
            pygame.draw.polygon(sprite, shade(base, -0.28),
                                [(c - r * 0.02, c - r * 0.1), (c + r * 0.58, c - r * 0.62),
                                 (c + r * 1.0, c + r * 0.12), (c + r * 0.58, c + r * 0.78),
                                 (c - r * 0.42, c + r * 0.84)])
            # верхняя площадка
            pygame.draw.polygon(sprite, shade(base, 0.44),
                                [(c - r * 0.74, c - r * 0.5), (c - r * 0.12, c - r * 0.95),
                                 (c + r * 0.44, c - r * 0.66), (c - r * 0.06, c - r * 0.3),
                                 (c - r * 0.52, c - r * 0.16)])
            # трещины
            for _ in range(3):
                x0 = c + rnd.uniform(-r * 0.5, r * 0.5)
                y0 = c + rnd.uniform(-r * 0.5, r * 0.2)
                pts = [(x0, y0)]
                for _s in range(3):
                    pts.append((pts[-1][0] + rnd.uniform(-r * 0.2, r * 0.2),
                                pts[-1][1] + rnd.uniform(r * 0.1, r * 0.28)))
                pygame.draw.lines(sprite, shade(base, -0.55), False, pts, 1)
            # мох и лишайник у основания
            for _ in range(6):
                mx = c + rnd.uniform(-r * 0.8, r * 0.75)
                my = c + rnd.uniform(r * 0.25, r * 0.7)
                pygame.draw.circle(sprite, (86, 138, 72), (int(mx), int(my)), rnd.randint(2, max(2, int(r * 0.14))))
            for _ in range(5):
                mx = c + rnd.uniform(-r * 0.7, r * 0.7)
                my = c + rnd.uniform(-r * 0.6, r * 0.4)
                pygame.draw.circle(sprite, (176, 186, 150), (int(mx), int(my)), 1)
            pygame.draw.lines(sprite, shade(base, -0.68), True, body, 2)
            self._tree_cache[key] = sprite
        self.draw_shadow(sx + r * 0.5, sy + r * 0.82, int(r * 1.16), int(r * 0.4), 96)
        self.screen.blit(sprite, (sx - sprite.get_width() / 2, sy - sprite.get_height() / 2))

    def draw_crate(self, p, sx, sy):
        """Деревянный ящик: доски, шляпки гвоздей, металлические уголки."""
        r = p.r
        key = ("crate", p.color, int(r))
        sprite = self._tree_cache.get(key)
        if sprite is None:
            size = int(r * 2.4)
            sprite = pygame.Surface((size, size), pygame.SRCALPHA)
            c = size // 2
            w = int(r * 1.9)
            box = pygame.Rect(c - w // 2, c - w // 2, w, w)
            pygame.draw.rect(sprite, shade(p.color, -0.42), box, border_radius=3)
            pygame.draw.rect(sprite, p.color, box.inflate(-3, -3), border_radius=3)
            # доски
            for i in range(3):
                yy = box.y + 4 + i * (box.height - 8) / 3
                pygame.draw.rect(sprite, shade(p.color, 0.12 if i % 2 else -0.06),
                                 (box.x + 3, yy, box.width - 6, (box.height - 8) / 3 - 1))
            # диагональная перекладина
            pygame.draw.line(sprite, shade(p.color, -0.28), (box.x + 4, box.bottom - 5),
                             (box.right - 5, box.y + 4), 4)
            pygame.draw.line(sprite, shade(p.color, 0.2), (box.x + 4, box.bottom - 7),
                             (box.right - 7, box.y + 4), 2)
            # металлические уголки
            for (cx_, cy_, dx, dy) in ((box.x, box.y, 1, 1), (box.right, box.y, -1, 1),
                                       (box.x, box.bottom, 1, -1), (box.right, box.bottom, -1, -1)):
                pygame.draw.line(sprite, (128, 136, 148), (cx_, cy_), (cx_ + dx * 8, cy_), 3)
                pygame.draw.line(sprite, (128, 136, 148), (cx_, cy_), (cx_, cy_ + dy * 8), 3)
                pygame.draw.circle(sprite, (206, 214, 224), (int(cx_ + dx * 3), int(cy_ + dy * 3)), 1)
            pygame.draw.rect(sprite, shade(p.color, -0.55), box, 2, border_radius=3)
            pygame.draw.line(sprite, shade(p.color, 0.34), (box.x + 2, box.y + 2),
                             (box.right - 3, box.y + 2), 2)
            self._tree_cache[key] = sprite
        self.draw_shadow(sx + r * 0.22, sy + r * 0.86, int(r * 1.06), int(r * 0.38), 76)
        self.screen.blit(sprite, (sx - sprite.get_width() / 2, sy - sprite.get_height() / 2))

    def draw_barrel(self, p, sx, sy):
        """Бочка: цилиндрический корпус, обручи, предупреждающая полоса, ржавчина."""
        r = p.r
        key = ("barrel", p.color, int(r))
        sprite = self._tree_cache.get(key)
        if sprite is None:
            wdt, hgt = int(r * 1.86), int(r * 2.3)
            sprite = pygame.Surface((wdt + 6, hgt + 6), pygame.SRCALPHA)
            body = pygame.Rect(3, 3, wdt, hgt)
            # затенённый цилиндр через горизонтальные полосы
            for i in range(wdt):
                k = i / max(1, wdt - 1)
                tone = shade(p.color, 0.34 * math.sin(k * math.pi) - 0.34 * abs(k - 0.42))
                pygame.draw.line(sprite, tone, (body.x + i, body.y + 2), (body.x + i, body.bottom - 2))
            pygame.draw.ellipse(sprite, shade(p.color, 0.3), (body.x, body.y - 2, wdt, 8))
            pygame.draw.ellipse(sprite, shade(p.color, 0.5), (body.x + 2, body.y, wdt - 4, 5))
            pygame.draw.ellipse(sprite, shade(p.color, -0.5), (body.x, body.bottom - 6, wdt, 8))
            # обручи
            for k in (0.22, 0.56, 0.86):
                yy = int(body.y + hgt * k)
                pygame.draw.rect(sprite, (74, 82, 94), (body.x - 1, yy, wdt + 2, 4))
                pygame.draw.line(sprite, (168, 178, 192), (body.x - 1, yy), (body.x + wdt, yy), 1)
            # предупреждающая полоса
            band = pygame.Rect(body.x + 2, int(body.y + hgt * 0.68), wdt - 4, 7)
            pygame.draw.rect(sprite, (238, 200, 84), band)
            for xx in range(band.x, band.right, 8):
                pygame.draw.polygon(sprite, (40, 34, 26), [(xx, band.bottom), (xx + 4, band.bottom), (xx + 4, band.y)])
            # ржавые потёки
            pygame.draw.line(sprite, (140, 92, 56), (body.x + wdt - 5, body.y + 8), (body.x + wdt - 6, body.bottom - 8), 2)
            pygame.draw.circle(sprite, (150, 100, 62), (body.x + 5, body.bottom - 10), 3)
            pygame.draw.rect(sprite, (34, 38, 46), body, 2, border_radius=3)
            pygame.draw.line(sprite, (255, 255, 255), (body.x + 3, body.y + 5), (body.x + 3, body.bottom - 8), 1)
            self._tree_cache[key] = sprite
        self.draw_shadow(sx + r * 0.5, sy + r * 0.92, int(r * 1.0), int(r * 0.34), 86)
        self.screen.blit(sprite, (sx - sprite.get_width() / 2 + 1, sy - sprite.get_height() / 2 - r * 0.2))

    def draw_bush(self, p, sx, sy):
        """Куст: комковатая листва, веточки и ягоды."""
        r = p.r
        base = (52, 118, 64) if p.color[1] > 120 else p.color
        key = ("bush", base, int(r))
        sprite = self._tree_cache.get(key)
        if sprite is None:
            size = int(r * 2.4)
            sprite = pygame.Surface((size, size), pygame.SRCALPHA)
            c = size // 2
            rnd = random.Random(int(base[0] * 13 + base[1] * 7 + r))
            pygame.draw.ellipse(sprite, shade(base, -0.58), (c - r * 1.12, c - r * 0.62, r * 2.24, r * 1.62))
            for (ox, oy, rr, amt) in ((-0.5, 0.16, 0.58, -0.32), (0.48, 0.18, 0.54, -0.24),
                                      (0.02, -0.36, 0.66, 0.02), (-0.16, 0.04, 0.62, 0.18),
                                      (0.2, -0.18, 0.4, 0.34), (-0.32, -0.24, 0.32, 0.26),
                                      (0.34, 0.04, 0.3, 0.12), (-0.04, -0.06, 0.44, 0.08)):
                pygame.draw.circle(sprite, shade(base, amt), (int(c + ox * r), int(c + oy * r)), int(r * rr))
            # мелкие листья
            for _ in range(22):
                a = rnd.uniform(0, math.tau)
                d = rnd.uniform(0, r * 0.7)
                pygame.draw.circle(sprite, shade(base, rnd.choice((0.2, 0.32, -0.2))),
                                   (int(c + math.cos(a) * d), int(c + math.sin(a) * d - r * 0.06)),
                                   rnd.randint(1, 2))
            # веточки
            for i in range(5):
                a = -2.4 + i * 0.75
                x0, y0 = c + math.cos(a) * r * 0.2, c + math.sin(a) * r * 0.2
                pygame.draw.line(sprite, (78, 60, 36), (x0, y0),
                                 (x0 + math.cos(a) * r * 0.5, y0 + math.sin(a) * r * 0.35), 2)
            # ягоды
            for i in range(4):
                a = i * 1.6 + 0.5
                pygame.draw.circle(sprite, (196, 58, 74),
                                   (int(c + math.cos(a) * r * 0.52), int(c + math.sin(a) * r * 0.4)), 2)
                pygame.draw.circle(sprite, (238, 136, 148),
                                   (int(c + math.cos(a) * r * 0.52 - 1), int(c + math.sin(a) * r * 0.4 - 1)), 1)
            self._tree_cache[key] = sprite
        self.draw_shadow(sx + r * 0.22, sy + r * 0.72, int(r * 1.06), int(r * 0.32), 62)
        self.screen.blit(sprite, (sx - sprite.get_width() / 2, sy - sprite.get_height() / 2))

    def _building_sprite(self, game, b):
        """Предрендер дома: пол из досок + стены с кладкой и окнами (кэш на постройку)."""
        key = (b.x, b.y, b.w, b.h)
        cached = self._tree_cache.get(("bld",) + key)
        if cached is not None:
            return cached
        pad = 26
        w, h = int(b.w) + pad * 2, int(b.h) + pad * 2
        surf = pygame.Surface((w, h), pygame.SRCALPHA)
        # тень вокруг постройки
        sh = pygame.Surface((w, h), pygame.SRCALPHA)
        pygame.draw.rect(sh, (10, 16, 12, 70), (pad - 8, pad - 6, b.w + 16, b.h + 16), border_radius=10)
        surf.blit(sh, (0, 0))
        # пол
        base_floor = (172, 146, 110)
        plank = 24
        pygame.draw.rect(surf, base_floor, (pad, pad, b.w, b.h))
        for i, yy in enumerate(range(0, b.h, plank)):
            tone = shade(base_floor, 0.07 if i % 2 else -0.06)
            pygame.draw.rect(surf, tone, (pad, pad + yy, b.w, min(plank - 1, b.h - yy)))
            pygame.draw.line(surf, (128, 104, 74), (pad, pad + yy + plank - 1),
                             (pad + b.w, pad + yy + plank - 1), 1)
            pygame.draw.line(surf, (206, 180, 138), (pad, pad + yy), (pad + b.w, pad + yy), 1)
            seed = _bhash(b.x, b.y, yy)
            for xx in range(seed % 70, b.w, 110):
                pygame.draw.line(surf, (140, 116, 84), (pad + xx, pad + yy + 1),
                                 (pad + xx, pad + min(yy + plank - 2, b.h - 1)), 1)
            for g in range(2):
                gx0 = _bhash(b.y, b.x, yy * 3 + g) % max(1, b.w - 40)
                gy = yy + 6 + g * 9
                if gy < b.h - 1:
                    pygame.draw.line(surf, shade(base_floor, -0.12), (pad + gx0, pad + gy),
                                     (pad + gx0 + 24 + _bhash(g, yy, gx0) % 30, pad + gy), 1)
        # внутренняя тень по периметру
        for k in range(7):
            alpha = int(62 * (1 - k / 7) ** 1.4)
            if alpha > 0:
                pygame.draw.rect(surf, (40, 30, 22, alpha), (pad + k, pad + k, b.w - k * 2, b.h - k * 2), 1)
        # мусор/следы на полу
        for i in range(5):
            hx, hy = _bhash(b.x, b.y, i * 7), _bhash(b.y, b.x, i * 13)
            px_ = pad + 14 + hx % max(1, b.w - 28)
            py_ = pad + 14 + hy % max(1, b.h - 28)
            pygame.draw.line(surf, (120, 104, 82), (px_, py_), (px_ + 6, py_ + 3), 2)
        # стены
        for (wx, wy, ww, wh) in game.world.walls:
            if not (b.x - 8 <= wx <= b.x + b.w and b.y - 8 <= wy <= b.y + b.h):
                continue
            sx, sy = int(wx - b.x + pad), int(wy - b.y + pad)
            ww, wh = int(ww), int(wh)
            shadow = pygame.Surface((int(ww + 18), int(wh + 24)), pygame.SRCALPHA)
            pygame.draw.rect(shadow, (12, 16, 12, 96), (4, 12, ww + 8, wh + 8), border_radius=6)
            surf.blit(shadow, (sx - 6, sy - 8))
            pygame.draw.rect(surf, (198, 176, 142), (sx, sy, ww, wh), border_radius=3)
            for row, yy in enumerate(range(int(sy + 5), int(sy + wh - 4), 9)):
                off = 0 if row % 2 else 9
                xx = sx + 4 + off
                while xx < sx + ww - 8:
                    pygame.draw.line(surf, (182, 160, 128), (xx, yy), (xx + 13, yy), 1)
                    xx += 21
            for xx in range(int(sx + 10), int(sx + ww - 8), 23):
                pygame.draw.line(surf, (180, 158, 126), (xx, sy + 5), (xx, sy + wh - 4), 1)
            pygame.draw.rect(surf, (236, 220, 192), (sx, sy, ww, max(3, int(wh * 0.2))),
                             border_top_left_radius=3, border_top_right_radius=3)
            pygame.draw.rect(surf, (146, 124, 96), (sx, sy + wh - 4, ww, 4))
            pygame.draw.line(surf, (255, 246, 226), (sx + 1, sy + 1), (sx + ww - 2, sy + 1), 1)
            if wh > 22:
                for wx2 in range(int(sx + 11), int(sx + ww - 18), 32):
                    win = pygame.Rect(wx2, int(sy + wh * 0.46), 15, 12)
                    pygame.draw.rect(surf, (44, 58, 74), win, border_radius=2)
                    pygame.draw.rect(surf, (108, 166, 202), (win.x, win.y, win.w, 6),
                                     border_top_left_radius=2, border_top_right_radius=2)
                    pygame.draw.line(surf, (222, 240, 250), (win.x + 2, win.y + 1), (win.x + 6, win.y + 1), 1)
                    pygame.draw.line(surf, (44, 58, 74), (win.centerx, win.y), (win.centerx, win.bottom), 1)
                    pygame.draw.rect(surf, (32, 40, 52), win, 1, border_radius=2)
                    pygame.draw.line(surf, (228, 210, 178), (win.x - 1, win.bottom + 1),
                                     (win.right + 1, win.bottom + 1), 2)
            pygame.draw.rect(surf, (74, 60, 44), (sx, sy, ww, wh), 2, border_radius=3)
        self._tree_cache[("bld",) + key] = (surf, pad)
        return self._tree_cache[("bld",) + key]

    def draw_buildings(self, game, cam):
        for b in game.world.buildings:
            if not (b.x + b.w > cam.x - WIDTH and b.x < cam.x + WIDTH and
                    b.y + b.h > cam.y - HEIGHT and b.y < cam.y + HEIGHT):
                continue
            sprite, pad = self._building_sprite(game, b)
            lx, ly = cam.to_screen(b.x, b.y)
            self.screen.blit(sprite, (lx - pad, ly - pad))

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

    def _shoulder_sprite(self, skin, r):
        """Предрендеренные плечи с наплечниками (один спрайт на цвет и размер)."""
        key = (skin, int(r * 4))
        cached = self._body_cache.get(("sh",) + key)
        if cached is not None:
            return cached
        wid, hei = r * 2.05, r * 1.42
        surf = pygame.Surface((int(wid + 6), int(hei + 6)), pygame.SRCALPHA)
        pygame.draw.ellipse(surf, (16, 20, 28), (0, 0, wid + 6, hei + 6))
        pygame.draw.ellipse(surf, shade(skin, -0.34), (3, 3, wid, hei))
        pygame.draw.ellipse(surf, shade(skin, -0.12), (6, 5, wid - 6, hei * 0.6))
        for side in (-1, 1):
            cx_ = (wid + 6) / 2 + side * wid * 0.34
            cy_ = (hei + 6) / 2
            pygame.draw.circle(surf, shade(skin, -0.2), (int(cx_), int(cy_)), int(r * 0.4))
            pygame.draw.circle(surf, shade(skin, 0.18), (int(cx_), int(cy_ - r * 0.1)), int(r * 0.24))
            pygame.draw.circle(surf, shade(skin, 0.36), (int(cx_ - r * 0.06), int(cy_ - r * 0.18)),
                               max(1, int(r * 0.1)))
        self._body_cache[("sh",) + key] = surf
        return surf

    def _actor_body(self, a):
        """Предрендеренный корпус бойца: градиент, затенение, блик и ободок."""
        key = (a.skin_main, int(a.r))
        cached = self._body_cache.get(key)
        if cached is not None:
            return cached
        r = int(a.r)
        size = int(r * 2.6)
        surf = pygame.Surface((size, size), pygame.SRCALPHA)
        c = size // 2
        # база с вертикальным градиентом (снизу темнее)
        for i in range(r, 0, -1):
            k = i / r
            py_ = c + int((1 - k) * r * 0.55)
            tone = shade(a.skin_main, -0.30 + 0.34 * (1 - k))
            pygame.draw.circle(surf, tone, (c, py_), i)
        pygame.draw.circle(surf, shade(a.skin_main, -0.62), (c, c), r, 2)
        # блик сверху-слева
        pygame.draw.circle(surf, shade(a.skin_main, 0.42), (c - int(r * 0.32), c - int(r * 0.36)),
                           max(2, int(r * 0.34)))
        pygame.draw.circle(surf, shade(a.skin_main, 0.6), (c - int(r * 0.4), c - int(r * 0.44)),
                           max(1, int(r * 0.16)))
        # складки ткани
        for dy in (-0.1, 0.2):
            pygame.draw.arc(surf, shade(a.skin_main, -0.3),
                            (c - r * 0.7, c + dy * r, r * 1.4, r * 0.7), 0.4, 2.6, 2)
        self._body_cache[key] = surf
        return surf

    @staticmethod
    def _hud_blocked(x, y, margin=18):
        """Точка попадает под элементы HUD? Мировые подписи там не рисуем."""
        if y > HEIGHT - 152:                      # горячая панель, HP, подсказки
            return True
        if y < 160 and abs(x - WIDTH / 2) < 250:  # верхняя плашка, шторм, опыт
            return True
        if x > WIDTH - 230 and y < 300:            # мини-карта и киллфид
            return True
        if x < 320 and HEIGHT - 220 < y < HEIGHT - 90:  # лента событий
            return True
        return False

    @staticmethod
    def _fit(fonts, text, max_w, color):
        """Рендер текста, который гарантированно влезает в max_w:
        сначала уменьшаем кегль, в крайнем случае обрезаем с многоточием."""
        surf = fonts.small.render(text, True, color)
        if surf.get_width() <= max_w:
            return surf
        for size in (14, 13, 12, 11, 10):
            small = pygame.font.SysFont("dejavusans", size, bold=True)
            surf = small.render(text, True, color)
            if surf.get_width() <= max_w:
                return surf
        # обрезаем по символам и добавляем «…»
        tiny = pygame.font.SysFont("dejavusans", 10, bold=True)
        for cut in range(len(text) - 1, 0, -1):
            surf = tiny.render(text[:cut].rstrip() + "…", True, color)
            if surf.get_width() <= max_w:
                return surf
        return tiny.render("…", True, color)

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

        self.draw_shadow(sx + r * 0.45, cam.to_screen(a.x, a.y)[1] + r * 0.92,
                         int(r * 1.28), int(r * 0.44), 96)

        # ноги (под корпусом): шагающая пара + ботинки, при беге — шире и сзади шлейф
        legs = 1.5 if a.moving else 0.35
        for side in (-1, 1):
            swing = step * side * 6.5 * legs
            hip_x = sx + px * side * r * 0.42
            hip_y = sy + py * side * r * 0.42 + r * 0.28
            foot_x = hip_x + fx * swing
            foot_y = hip_y + r * 0.62 + fy * swing * 0.35
            pygame.draw.line(self.screen, (28, 34, 44), (hip_x, hip_y + 1), (foot_x, foot_y + 1), 7)
            pygame.draw.line(self.screen, shade(a.skin_main, -0.62), (hip_x, hip_y), (foot_x, foot_y), 5)
            pygame.draw.ellipse(self.screen, (34, 40, 52),
                                (foot_x - 4, foot_y - 2, 9, 5))

        # --- фигура сверху: плечи с наплечниками, корпус, руки, компактный шлем
        skin = a.skin_main
        # рюкзак за спиной
        pygame.draw.circle(self.screen, shade(skin, -0.6),
                           (int(sx - fx * r * 0.62), int(sy - fy * r * 0.62)), int(r * 0.42))
        pygame.draw.circle(self.screen, shade(skin, -0.4),
                           (int(sx - fx * r * 0.7), int(sy - fy * r * 0.7)), int(r * 0.26))

        # руки-плечи: широкий эллипс поперёк курса (спрайт и повороты кэшируются)
        shoulder = self._shoulder_sprite(skin, r)
        q = int(round(math.degrees(ang) / 6.0)) * 6
        rot = self._rot_cache.get((id(shoulder), q))
        if rot is None:
            rot = pygame.transform.rotate(shoulder, -q - 90)
            if len(self._rot_cache) > 600:
                self._rot_cache.clear()
            self._rot_cache[(id(shoulder), q)] = rot
        self.screen.blit(rot, rot.get_rect(center=(int(sx), int(sy + r * 0.1))))

        # корпус: бронежилет с бликом, поясом и ремнём — как в веб-версии
        pygame.draw.ellipse(self.screen, shade(skin, -0.55), (sx - r * 0.72, sy - r * 0.62, r * 1.44, r * 1.34))
        pygame.draw.ellipse(self.screen, shade(skin, -0.05), (sx - r * 0.62, sy - r * 0.54, r * 1.24, r * 1.16))
        pygame.draw.ellipse(self.screen, shade(skin, 0.26), (sx - r * 0.46, sy - r * 0.4, r * 0.72, r * 0.62))
        # наплечники по бокам корпуса
        for side in (-1, 1):
            ox, oy = px * side * r * 0.66, py * side * r * 0.66
            pygame.draw.circle(self.screen, shade(skin, -0.48),
                               (int(sx + ox), int(sy + oy + r * 0.06)), max(3, int(r * 0.3)))
            pygame.draw.circle(self.screen, shade(skin, -0.12),
                               (int(sx + ox), int(sy + oy + r * 0.02)), max(2, int(r * 0.2)))
        # ремень и пряжка
        bx1, by1 = sx - px * r * 0.6, sy - py * r * 0.6 + r * 0.28
        bx2, by2 = sx + px * r * 0.6, sy + py * r * 0.6 + r * 0.28
        pygame.draw.line(self.screen, (38, 32, 28), (bx1, by1), (bx2, by2), 4)
        pygame.draw.rect(self.screen, (214, 178, 96),
                         (sx - 2, sy + r * 0.2, 5, 7), border_radius=1)
        # стропы бронежилета
        pygame.draw.line(self.screen, shade(skin, -0.42), (sx - r * 0.26, sy - r * 0.5),
                         (sx - r * 0.1, sy + r * 0.2), 2)
        pygame.draw.line(self.screen, shade(skin, -0.42), (sx + r * 0.26, sy - r * 0.5),
                         (sx + r * 0.1, sy + r * 0.2), 2)
        # капюшон у затылка
        pygame.draw.circle(self.screen, shade(skin, -0.3),
                           (int(sx - fx * r * 0.5), int(sy - fy * r * 0.5)), max(3, int(r * 0.34)))

        # руки: ближняя к камере держит цевьё
        hand_x, hand_y = sx + fx * (r * 0.86) + px * r * 0.42, sy + fy * (r * 0.86) + py * r * 0.42
        if a.weapon:
            reach = 20 + a.weapon.length * 0.6
            wx, wy = sx + fx * reach, sy + fy * reach
            pygame.draw.line(self.screen, (16, 22, 30), (hand_x + 2, hand_y + 4), (wx + 2, wy + 4), 5)
            pygame.draw.line(self.screen, (34, 40, 52), (hand_x, hand_y), (wx, wy), 8)
            pygame.draw.line(self.screen, (78, 86, 102), (hand_x, hand_y), (wx, wy), 5)
            pygame.draw.line(self.screen, shade(a.weapon.color, 0.25),
                             (hand_x + fx * 7, hand_y + fy * 7), (wx - fx * 3, wy - fy * 3), 2)
            pygame.draw.circle(self.screen, (22, 26, 34), (int(wx), int(wy)), 3)
            mx_, my_ = hand_x + fx * 9 + px * 3, hand_y + fy * 9 + py * 3
            pygame.draw.line(self.screen, (48, 54, 66), (mx_, my_), (mx_ - px * 6, my_ - py * 6), 4)
            pygame.draw.circle(self.screen, shade(skin, -0.12),
                               (int(hand_x), int(hand_y)), max(3, int(r * 0.24)))
        else:
            pygame.draw.circle(self.screen, shade(skin, -0.18), (int(hand_x), int(hand_y)), int(r * 0.26))

        # шлем: небольшой купол с визором по курсу
        hr = r * 0.42
        hx, hy = sx + fx * r * 0.24, sy + fy * r * 0.24 - 1
        pygame.draw.circle(self.screen, (14, 18, 26), (int(hx), int(hy)), int(hr + 2))
        pygame.draw.circle(self.screen, shade(a.skin[1], -0.34), (int(hx), int(hy)), int(hr))
        pygame.draw.circle(self.screen, a.skin[1], (int(hx - r * 0.04), int(hy - r * 0.05)), int(hr * 0.84))
        pygame.draw.circle(self.screen, shade(a.skin[1], 0.4),
                           (int(hx - r * 0.13), int(hy - r * 0.16)), max(2, int(hr * 0.34)))
        vcol = (168, 232, 255) if a is game.player else (255, 204, 132)
        vx, vy = hx + fx * hr * 0.5, hy + fy * hr * 0.5
        pygame.draw.ellipse(self.screen, shade(vcol, -0.55),
                            (vx - hr * 0.5, vy - hr * 0.3, hr, hr * 0.6))
        pygame.draw.ellipse(self.screen, vcol, (vx - hr * 0.42, vy - hr * 0.24, hr * 0.84, hr * 0.48))
        pygame.draw.circle(self.screen, (255, 255, 255), (int(vx - hr * 0.16), int(vy - hr * 0.06)),
                           max(1, int(hr * 0.12)))

        # индикатор перезарядки — тонкая дуга у ног, видно и у ботов
        if getattr(a, "reloading", False) and a.weapon:
            k = clamp(1 - a.reload_t / max(0.01, a.weapon.reload), 0, 1)
            rr = int(r * 1.25)
            pygame.draw.circle(self.screen, (12, 18, 28), (int(sx), int(sy + r * 0.9)), rr, 3)
            pygame.draw.arc(self.screen, (150, 220, 255) if a is game.player else (255, 214, 140),
                            (sx - rr, sy + r * 0.9 - rr, rr * 2, rr * 2), -math.pi / 2, -math.pi / 2 + math.tau * k, 3)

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
            # попадание: короткая тёплая вспышка по силуэту + расходящееся кольцо
            k = min(1.0, a.hurt_t / 0.35)
            over = pygame.Surface((int(r * 4), int(r * 4)), pygame.SRCALPHA)
            pygame.draw.circle(over, (255, 214, 196, int(k * 120)), (int(r * 2), int(r * 2)), int(r * 1.02))
            pygame.draw.circle(over, (255, 255, 255, int(k * 90)), (int(r * 2 - r * 0.3), int(r * 2 - r * 0.34)),
                               int(r * 0.6))
            ring_r = int(r * (1.15 + (1 - k) * 0.9))
            pygame.draw.circle(over, (255, 168, 140, int(k * 170)), (int(r * 2), int(r * 2)), ring_r, 2)
            self.screen.blit(over, (sx - r * 2, sy - r * 2))

        # брызги и рябь, если боец стоит в воде
        in_water = any(dist(a.x, a.y, lx, ly) < lr for lx, ly, lr in game.world.lakes)
        if in_water:
            t = game.time * 3 + a.id
            for k in range(2):
                rr = int(8 + 7 * ((math.sin(t + k * 1.7) * 0.5 + 0.5)))
                ring = pygame.Surface((rr * 2 + 4, rr * 2 + 4), pygame.SRCALPHA)
                pygame.draw.ellipse(ring, (222, 244, 255, 90 - k * 30), (0, 0, rr * 2 + 4, rr * 2),
                                    2)
                self.screen.blit(ring, (sx - rr - 2, sy + r * 0.4 - rr * 0.6))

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
            show_name = not self._hud_blocked(sx, by_ - 32)
            label = self.fonts.tiny.render(a.name if show_name else "", True, (222, 232, 244))
            shadow_lbl = self.fonts.tiny.render(a.name, True, (0, 0, 0))
            self.screen.blit(shadow_lbl, (sx - label.get_width() / 2 + 1, by_ - 31))
            self.screen.blit(label, (sx - label.get_width() / 2, by_ - 32))

    def draw_actors(self, game, cam):
        actors = [a for a in game.players if a.alive]
        actors.sort(key=lambda a: a.y)
        for a in actors:
            self.draw_actor(game, cam, a)
        # подсветка врага под прицелом: пунктирный уголёк вокруг силуэта
        tgt = getattr(game, "aim_target", None)
        if tgt is not None and tgt.alive:
            sx, sy = cam.to_screen(tgt.x, tgt.y)
            if -60 < sx < WIDTH + 60 and -60 < sy < HEIGHT + 60:
                pulse = 0.6 + 0.4 * math.sin(game.time * 9)
                ring = pygame.Surface((72, 72), pygame.SRCALPHA)
                col = (255, 120, 120, int(120 + 90 * pulse))
                for i in range(4):
                    a0 = i * math.pi / 2 + math.pi / 4 + game.time * 1.4
                    pygame.draw.arc(ring, col, (6, 6, 60, 60), a0, a0 + 0.5, 3)
                self.screen.blit(ring, (sx - 36, sy - 30))

    def draw_bullets(self, game, cam):
        # 2.6.0: длинный трассер с затуханием и светящаяся головка — то же,
        # что в веб-версии (src/bullets.js). Хвост привязан к скорости пули.
        for b in game.bullets:
            sx, sy = cam.to_screen(b.x, b.y)
            if not (-80 < sx < WIDTH + 80 and -80 < sy < HEIGHT + 80):
                continue
            sp = math.hypot(b.vx, b.vy) or 1.0
            length = min(46.0, max(12.0, sp * 0.028))
            dx, dy = b.vx / sp, b.vy / sp
            tail = (sx - dx * length, sy - dy * length)
            halo = pygame.Surface((30, 30), pygame.SRCALPHA)
            pygame.draw.circle(halo, (*b.color, 70), (15, 15), 13 if b.big else 9)
            self.screen.blit(halo, (sx - 15, sy - 15))
            # три отрезка с падающей прозрачностью вместо одного
            for i in range(3):
                f0, f1 = i / 3, (i + 1) / 3
                p0 = (tail[0] + (sx - tail[0]) * f0, tail[1] + (sy - tail[1]) * f0)
                p1 = (tail[0] + (sx - tail[0]) * f1, tail[1] + (sy - tail[1]) * f1)
                col = shade(b.color, 0.35 + 0.22 * i)
                pygame.draw.line(self.screen, col, p0, p1, 5 if b.big else 3)
            pygame.draw.line(self.screen, WHITE, (sx - dx * 6, sy - dy * 6), (sx, sy),
                             2 if b.big else 1)
            if b.big:
                pygame.draw.circle(self.screen, WHITE, (int(sx), int(sy)), 2)

    def draw_particles(self, game, cam):
        parts = game.particles
        if getattr(self, "quality", "high") == "low":
            parts = parts[::2]          # слабые машины: половина частиц
        for p in parts:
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

    def draw_casings(self, game, cam):
        for p in game.casings:
            sx, sy = cam.to_screen(p.x, p.y)
            if -12 < sx < WIDTH + 12 and -12 < sy < HEIGHT + 12:
                a = max(0.15, p.life / p.max_life)
                pygame.draw.line(self.screen, shade(p.color, -0.25 * (1 - a)), (sx, sy),
                                 (sx + 3, sy - 2), 2)
                pygame.draw.circle(self.screen, (255, 246, 214), (int(sx), int(sy)), 1)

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

    def draw_hotbar(self, game, p):
        """Нижняя панель: шесть равных ячеек в ряд + полоса материалов."""
        lay = bottom_bar_layout()
        cell, x0, y0 = lay["cell"], lay["x0"], lay["y"]
        u = _bar_underlay()
        self.screen.blit(u, (0, HEIGHT - 190))

        pr = lay["panel"]
        pad = pygame.Surface((pr.width, pr.height), pygame.SRCALPHA)
        pygame.draw.rect(pad, (10, 15, 24, 176), (0, 0, pr.width, pr.height), border_radius=16)
        pygame.draw.rect(pad, (255, 255, 255, 26), (0, 0, pr.width, pr.height), 1, border_radius=16)
        self.screen.blit(pad, pr.topleft)

        kinds = [("pickaxe", None), ("weapon", p.weapons[0]), ("weapon", p.weapons[1]),
                 ("build", None), ("medkit", None), ("shield", None)]
        actives = [p.picking == "pickaxe" and not p.build_mode,
                   p.picking == "weapon" and p.slot == 0 and not p.build_mode,
                   p.picking == "weapon" and p.slot == 1 and not p.build_mode,
                   p.build_mode, False, False]
        for i, (kind, gun) in enumerate(kinds):
            r = pygame.Rect(lay["slots"][i]["x"], y0, cell, cell)
            active = actives[i]
            accent = GOLD if active else (255, 255, 255, 34)
            if kind == "medkit":
                accent = (*GREEN, 210) if p.items.get("medkit", 0) else (255, 255, 255, 26)
            elif kind == "shield":
                accent = (*BLUE, 210) if p.items.get("shield", 0) else (255, 255, 255, 26)
            face = pygame.Surface((cell, cell), pygame.SRCALPHA)
            pygame.draw.rect(face, (16, 22, 33, 246), (0, 0, cell, cell), border_radius=11)
            if gun:
                tint = pygame.Surface((cell, cell), pygame.SRCALPHA)
                pygame.draw.rect(tint, (*shade(gun.color, -0.35), 92), (0, 0, cell, cell),
                                 border_radius=11)
                face.blit(tint, (0, 0))
            thick = 2 if (active or kind in ("medkit", "shield")) else 1
            pygame.draw.rect(face, accent, (0, 0, cell, cell), thick, border_radius=11)
            self.screen.blit(face, r.topleft)
            if active:
                gl = pygame.Surface((cell, cell // 2), pygame.SRCALPHA)
                pygame.draw.rect(gl, (*GOLD, 44), (0, 0, cell, cell // 2), border_radius=11)
                self.screen.blit(gl, r.topleft)

            icon_cy = r.top + 3 + 20
            if kind == "pickaxe":
                draw_pickaxe_icon(self.screen, r.centerx, icon_cy, 0.95)
                _slot_label(self.screen, r, "КИРКА", (196, 208, 226))
            elif kind == "weapon":
                if gun:
                    natural = WEAPONS_STYLE.get(gun.id, (32, 5.4, "stick", ()))[0]
                    icon_scale = min(1.02, 40 / max(1, natural))
                    draw_gun_icon(self.screen, gun.id, r.centerx, icon_cy, gun.color,
                                  scale=icon_scale)
                    strip = pygame.Rect(r.x + 5, r.bottom - 22, cell - 10, 17)
                    sp = pygame.Surface((strip.width, strip.height), pygame.SRCALPHA)
                    pygame.draw.rect(sp, (6, 9, 15, 205), (0, 0, strip.width, strip.height),
                                     border_radius=5)
                    self.screen.blit(sp, strip.topleft)
                    mag_s, res_s = _ammo_pair(gun.mag, p.ammo, strip.width - 10,
                                              low=p.ammo <= 15)
                    self.screen.blit(mag_s, (strip.x + 4, strip.y - 1))
                    self.screen.blit(res_s, (strip.right - res_s.get_width() - 4, strip.y + 3))
                    if p.reloading and p.weapon is gun:
                        k = clamp(1 - p.reload_t / max(0.01, gun.reload), 0, 1)
                        pygame.draw.rect(self.screen, (28, 38, 54),
                                         (r.x + 7, r.bottom - 5, cell - 14, 3), border_radius=2)
                        pygame.draw.rect(self.screen, (154, 208, 255),
                                         (r.x + 7, r.bottom - 5, (cell - 14) * k, 3), border_radius=2)
                else:
                    empty = _bar_font(9).render("ПУСТО", True, (94, 106, 124))
                    self.screen.blit(empty, (r.centerx - empty.get_width() / 2, icon_cy - 5))
            elif kind == "build":
                draw_build_icon(self.screen, p.build_piece, r.centerx, icon_cy - 2,
                                GOLD if active else (224, 194, 140))
                _slot_label(self.screen, r, p_build_label(p), WHITE if active else (196, 208, 226))
            else:
                col = GREEN if kind == "medkit" else BLUE
                count = p.items.get(kind, 0)
                ready = count > 0
                draw_item_icon(self.screen, kind, r.centerx, icon_cy + 1, 19,
                               col if ready else (96, 108, 126), count)
                num = _bar_font(12).render(str(count), True, col if ready else (110, 122, 140))
                self.screen.blit(num, (r.right - num.get_width() - 6, r.top + 3))
                _slot_label(self.screen, r, "АПТЕЧКА" if kind == "medkit" else "ЩИТ",
                            (206, 218, 232) if ready else (120, 132, 150))
                using = (kind == "medkit" and p.use_kind == "medkit") or \
                        (kind == "shield" and p.use_kind == "shield")
                if using and p.use_t > 0:
                    k = clamp(1 - p.use_t / 1.5, 0, 1)
                    pygame.draw.rect(self.screen, (28, 38, 54),
                                     (r.x + 7, r.bottom - 5, cell - 14, 3), border_radius=2)
                    pygame.draw.rect(self.screen, col, (r.x + 7, r.bottom - 5, (cell - 14) * k, 3),
                                     border_radius=2)

            draw_slot_badge(self.screen, r, lay["slots"][i]["key"],
                            accent if kind in ("medkit", "shield") else
                            (GOLD if active else (232, 240, 250)))
            mx, my = pygame.mouse.get_pos()
            if not active and r.collidepoint(mx, my):
                hover = pygame.Surface((cell, cell), pygame.SRCALPHA)
                pygame.draw.rect(hover, (255, 255, 255, 26), (0, 0, cell, cell), border_radius=11)
                pygame.draw.rect(hover, (255, 255, 255, 90), (0, 0, cell, cell), 1, border_radius=11)
                self.screen.blit(hover, r.topleft)

        # материалы: полоса ровно под рядом ячеек
        self.draw_mats_block(p, lay["mats"])

    @staticmethod
    def hotbar_hit(pos):
        """Что выбрали кликом по нижней панели: (kind, индекс) или None."""
        lay = bottom_bar_layout()
        for i, s in enumerate(lay["slots"]):
            if pygame.Rect(s["x"], s["y"], s["w"], s["h"]).collidepoint(pos):
                return (s["key"], i)
        return None

    def draw_mats_block(self, p, m):
        """Полоса материалов: три равных сегмента с иконкой, числом и запасом."""
        box = pygame.Rect(m["x"], m["y"], m["w"], m["h"])
        bg = pygame.Surface((box.width, box.height), pygame.SRCALPHA)
        pygame.draw.rect(bg, (8, 12, 20, 140), (0, 0, box.width, box.height), border_radius=10)
        pygame.draw.rect(bg, (255, 255, 255, 22), (0, 0, box.width, box.height), 1, border_radius=10)
        self.screen.blit(bg, box.topleft)

        tot_w = 64
        seg_w = (box.width - tot_w) / 3
        for i, kind in enumerate(MATS):
            col = MAT_COLORS[kind]
            active = p.mat_kind == kind
            stock = int(p.stock.get(kind, 0))
            k = clamp(stock / 300, 0, 1)
            seg = pygame.Rect(round(box.x + i * seg_w), box.y, round(seg_w), box.height)
            if active:
                hi = pygame.Surface((seg.width - 8, seg.height - 4), pygame.SRCALPHA)
                pygame.draw.rect(hi, (*col, 26), (0, 0, seg.width - 8, seg.height - 4),
                                 border_radius=8)
                pygame.draw.rect(hi, (*col, 150), (0, 0, seg.width - 8, seg.height - 4), 1,
                                 border_radius=8)
                self.screen.blit(hi, (seg.x + 4, seg.y + 2))
            if i:
                pygame.draw.line(self.screen, (255, 255, 255, 20), (seg.x, seg.y + 7),
                                 (seg.x, seg.bottom - 7), 1)

            num = _bar_font(13).render(str(stock), True, WHITE if active else (208, 218, 232))
            lab = _bar_font(9).render(MAT_SHORT[kind], True, col if active else (134, 148, 166))
            tw = max(num.get_width(), lab.get_width())
            group_w = 14 + 4 + tw
            gx = seg.centerx - group_w / 2
            icon_cx, icon_cy = gx + 6, seg.y + 12
            if kind == "wood":
                pygame.draw.rect(self.screen, shade(col, -0.45), (icon_cx - 6, icon_cy - 3, 12, 7),
                                 border_radius=3)
                pygame.draw.rect(self.screen, shade(col, 0.15), (icon_cx - 6, icon_cy - 3, 12, 3),
                                 border_radius=2)
                pygame.draw.circle(self.screen, shade(col, -0.1), (icon_cx + 5, icon_cy), 4)
                pygame.draw.circle(self.screen, shade(col, -0.45), (icon_cx + 5, icon_cy), 2)
            elif kind == "stone":
                pygame.draw.polygon(self.screen, shade(col, -0.2),
                                    [(icon_cx - 6, icon_cy + 5), (icon_cx - 4, icon_cy - 4),
                                     (icon_cx + 3, icon_cy - 5), (icon_cx + 6, icon_cy + 1),
                                     (icon_cx + 3, icon_cy + 5)])
                pygame.draw.line(self.screen, shade(col, 0.42), (icon_cx - 2, icon_cy - 3),
                                 (icon_cx + 1, icon_cy + 2), 1)
            else:
                pygame.draw.polygon(self.screen, shade(col, -0.15),
                                    [(icon_cx - 5, icon_cy - 4), (icon_cx + 5, icon_cy - 4),
                                     (icon_cx + 6, icon_cy + 4), (icon_cx - 4, icon_cy + 4)])
                pygame.draw.polygon(self.screen, shade(col, 0.32),
                                    [(icon_cx - 5, icon_cy - 4), (icon_cx + 5, icon_cy - 4),
                                     (icon_cx + 4, icon_cy - 1), (icon_cx - 4, icon_cy - 1)])
            self.screen.blit(num, (gx + 18, seg.y + 2))
            self.screen.blit(lab, (gx + 18, seg.y + 15))
            bar = pygame.Rect(round(gx), seg.bottom - 6, round(group_w), 3)
            pygame.draw.rect(self.screen, (26, 33, 45), bar, border_radius=2)
            if k > 0:
                pygame.draw.rect(self.screen, col, (bar.x, bar.y, max(2, bar.width * k), bar.height),
                                 border_radius=2)

        # итог справа: своей ячейкой, по центру
        tot = _bar_font(14).render(str(p.mats), True, GOLD)
        cell = pygame.Rect(box.right - tot_w, box.y, tot_w, box.height)
        pygame.draw.line(self.screen, (255, 255, 255, 20), (cell.x, box.y + 7),
                         (cell.x, box.bottom - 7), 1)
        self.screen.blit(tot, (cell.centerx - tot.get_width() / 2, cell.centery - 8))


    def draw_vitals(self, p):
        """Полосы здоровья и щита слева внизу: иконка, заливка, число."""
        f = self.fonts
        bw, bh = 236, 20
        bx, by = 18, HEIGHT - 2 * bh - 18
        box = pygame.Rect(bx, by, bw, bh * 2 + 12)
        pl = pygame.Surface((box.width, box.height), pygame.SRCALPHA)
        pygame.draw.rect(pl, (10, 15, 24, 172), (0, 0, box.width, box.height), border_radius=12)
        pygame.draw.rect(pl, (255, 255, 255, 26), (0, 0, box.width, box.height), 1, border_radius=12)
        self.screen.blit(pl, box.topleft)
        rows = (("hp", p.hp, p.max_hp, (71, 209, 104), (94, 224, 122)),
                ("shield", p.shield, p.max_shield, (47, 134, 246), (110, 186, 255)))
        for i, (kind, val, mx, col, hi) in enumerate(rows):
            ry = by + 7 + i * (bh + 5)
            label = "ХП" if kind == "hp" else "ЩИТ"
            lb = _bar_font(9).render(label, True, shade(hi, 0.3))
            self.screen.blit(lb, (bx + 8, ry + 5))
            tx0 = bx + 8 + lb.get_width() + 6
            track_w = bx + bw - tx0 - 44
            pygame.draw.rect(self.screen, (24, 32, 44), (tx0, ry + 5, track_w, 10), border_radius=5)
            k = clamp(val / max(1, mx), 0, 1)
            if k > 0:
                fill = pygame.Surface((track_w, 10), pygame.SRCALPHA)
                pygame.draw.rect(fill, col, (0, 0, track_w, 10), border_radius=5)
                glow = pygame.Surface((track_w, 10), pygame.SRCALPHA)
                pygame.draw.rect(glow, (*hi, 120), (0, 0, track_w, 4), border_radius=5)
                fill.blit(glow, (0, 0))
                sub = fill.subsurface(pygame.Rect(0, 0, max(3, int(track_w * k)), 10)).copy()
                self.screen.blit(sub, (tx0, ry + 5))
            num = _bar_font(13).render(str(int(val)), True, WHITE if k > 0 else (140, 152, 170))
            self.screen.blit(num, (bx + bw - num.get_width() - 9, ry + 2))

    def draw_active_weapon_info(self, p, lay):
        """Название и редкость активного оружия над нижней панелью."""
        f = self.fonts
        if p.weapon and not p.build_mode:
            nm = self._fit(f, f"{p.weapon.name} · {p.weapon.rarity_label}", 300,
                           shade(p.weapon.color, 0.45))
            w = nm.get_width()
            ty = lay["panel"].top - 26
            self.panel((WIDTH / 2 - w / 2 - 10, ty, w + 20, 21), 7, (10, 16, 26, 190))
            self.screen.blit(nm, (WIDTH / 2 - w / 2, ty + 4))
        elif p.build_mode:
            lb = self._fit(f, "РЕЖИМ СТРОЙКИ · B — выйти", 360, GOLD)
            w = lb.get_width()
            ty = lay["panel"].top - 26
            self.panel((WIDTH / 2 - w / 2 - 10, ty, w + 20, 21), 7, (10, 16, 26, 190))
            self.screen.blit(lb, (WIDTH / 2 - w / 2, ty + 4))

    def draw_hud(self, game, mouse_screen):
        f = self.fonts
        p = game.player
        if not p:
            return
        # Одна компактная плашка сверху: режим, живые/убийства, шторм, опыт,
        # рывок. Раньше это были четыре панели, поставленные столбиком по
        # центру (режим, шторм, опыт, рывок) — они закрывали обзор и лезли друг
        # на друга. Та же раскладка, что в веб-версии.
        mode_name = MODES.get(getattr(game, "mode", "solo"), MODES["solo"])["name"].upper()
        mtag = f.tiny.render(mode_name, True, GOLD)
        self.screen.blit(mtag, (WIDTH / 2 - mtag.get_width() / 2, 6))

        top = hud_top_geometry()
        pill_w, pill_h, pill_y = top["pill"].width, top["pill"].height, top["pill"].top
        pill_x = top["pill"].left
        self.panel((pill_x, pill_y, pill_w, pill_h), 16, (10, 15, 25, 190))
        col_w = 76
        col_l = pill_x + col_w * 0.5
        col_r = pill_x + col_w * 1.5
        alive = f.mid.render(str(game.alive_count), True, WHITE)
        self.screen.blit(alive, (col_l - alive.get_width() / 2, pill_y + 7))
        lbl = f.tiny.render("ЖИВЫХ", True, MUTED)
        self.screen.blit(lbl, (col_l - lbl.get_width() / 2, pill_y + 36))
        kills = f.mid.render(str(game.kills), True, GOLD)
        self.screen.blit(kills, (col_r - kills.get_width() / 2, pill_y + 7))
        lbl2 = f.tiny.render("УБИЙСТВ", True, MUTED)
        self.screen.blit(lbl2, (col_r - lbl2.get_width() / 2, pill_y + 36))
        for sx in (pill_x + col_w, pill_x + col_w * 2):
            pygame.draw.line(self.screen, (60, 74, 92), (sx, pill_y + 9), (sx, pill_y + pill_h - 9), 1)

        # правая часть: шторм + опыт + рывок
        rx0 = pill_x + col_w * 2 + 12
        rx1 = pill_x + pill_w - 14
        rw = rx1 - rx0
        s = game.storm
        phase = STORM_PHASES[min(s["phase"], len(STORM_PHASES) - 1)]
        secs = max(0, int(math.ceil(s["timer"])))
        clock_txt = f"{secs // 60}:{secs % 60:02d}"
        storm_label = f"ШТОРМ {clock_txt}" if s["state"] == "wait" else f"СЖИМАЕТСЯ {clock_txt}"
        st_col = (198, 179, 255) if s["state"] == "wait" else (255, 179, 240)
        st_txt = f.tiny.render(storm_label, True, st_col)
        self.screen.blit(st_txt, (rx0, pill_y + 6))
        lvl_txt = f.tiny.render(f"УР {p.level}", True, GOLD)
        self.screen.blit(lvl_txt, (rx1 - lvl_txt.get_width(), pill_y + 6))
        k = (1 - s["timer"] / phase["wait"] if s["state"] == "wait"
             else 1 - s["timer"] / max(0.01, s["shrink_dur"]))
        pygame.draw.rect(self.screen, (26, 24, 40), (rx0, pill_y + 20, rw, 4), border_radius=2)
        pygame.draw.rect(self.screen, (159, 124, 255) if s["state"] == "wait" else (255, 124, 224),
                         (rx0, pill_y + 20, rw * clamp(k, 0, 1), 4), border_radius=2)
        need = self.xp_need(game, p)
        pygame.draw.rect(self.screen, (26, 34, 48), (rx0, pill_y + 28, rw, 4), border_radius=2)
        pygame.draw.rect(self.screen, (255, 209, 102),
                         (rx0, pill_y + 28, rw * clamp(p.xp / max(1.0, need), 0, 1), 4),
                         border_radius=2)
        xp_txt = _bar_font(9).render(f"{int(p.xp)} / {int(need)}", True, (150, 168, 190))
        self.screen.blit(xp_txt, (rx0, pill_y + 38))
        ready = 1 - clamp(p.dash_cd / 1.6, 0, 1)
        dash_lbl = "РЫВОК ГОТОВ" if ready >= 1 else f"РЫВОК {p.dash_cd:.1f}"
        dt_txt = _bar_font(9).render(dash_lbl, True, (150, 220, 255) if ready >= 1 else (140, 156, 176))
        self.screen.blit(dt_txt, (rx1 - dt_txt.get_width(), pill_y + 38))
        below = top["below"]             # всё остальное начинается ниже плашки

        if game.level_up_t > 0:
            glow = f.mid.render("НОВЫЙ УРОВЕНЬ", True, GOLD)
            glow.set_alpha(int(255 * min(1.0, game.level_up_t)))
            self.screen.blit(glow, (WIDTH / 2 - glow.get_width() / 2, below))
            below += 26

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
        # серия убийств — первой строкой под плашкой
        if game.streak >= 2:
            st = f.mid.render(f"СЕРИЯ ×{game.streak}", True, GOLD)
            st.set_alpha(210)
            self.screen.blit(st, (WIDTH / 2 - st.get_width() / 2, below))
            below += 26
        if goal:
            # подсказка по центру, но не шире середины окна — иначе наезжала
            # на ленту боя слева
            gs = self._fit(f, goal, WIDTH * 0.46, (250, 235, 190))
            self.panel((WIDTH / 2 - gs.get_width() / 2 - 14, below, gs.get_width() + 28, 26), 8,
                       (10, 16, 26, 170))
            self.screen.blit(gs, (WIDTH / 2 - gs.get_width() / 2, below + 6))

        # minimap
        size = top["minimap"].width
        mx, my = top["minimap"].left, top["minimap"].top
        self.panel((mx - 6, my - 6, size + 12, size + 12), 12, (10, 16, 24, 190))
        scale = size / MAP_W
        w_winter = getattr(game.world, "winter", False)
        w_night = getattr(game.world, "night", False)
        mini = pygame.Surface((size, size))
        mini.fill((142, 166, 198) if w_night else (223, 233, 246) if w_winter else (79, 143, 95))
        for zx, zy, zr, _ in game.world.zones:
            zc = (255, 255, 255) if w_winter else (110, 160, 110)
            pygame.draw.circle(mini, zc, (int(zx * scale), int(zy * scale)), int(zr * scale))
        for lx, ly, lr in game.world.lakes:
            lc = (168, 196, 224) if w_night else (207, 230, 247) if w_winter else (58, 144, 189)
            pygame.draw.circle(mini, lc, (int(lx * scale), int(ly * scale)), max(2, int(lr * scale)))
        road_c = (238, 246, 255) if w_winter else (206, 190, 152)
        tree_c = (96, 128, 112) if w_winter else (62, 116, 66)
        for (x1, y1, x2, y2, _w) in getattr(game.world, "roads", []):
            pygame.draw.line(mini, road_c, (int(x1 * scale), int(y1 * scale)),
                             (int(x2 * scale), int(y2 * scale)), 2)
        for p_ in game.world.props:
            if p_.hp > 0 and p_.kind == "tree" and not w_winter:
                # на снегу точки деревьев превращают карту в «рябь» — не рисуем
                pygame.draw.circle(mini, tree_c, (int(p_.x * scale), int(p_.y * scale)), 1)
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

        # feed — колонка слева, начинается под плашкой и не пересекает подсказку
        y = top["feed"].top
        for entry in game.feed:
            text, color, t0 = entry
            if game.time - t0 > 7:
                continue
            surf = self._fit(f, text, min(300, WIDTH * 0.42), color)
            self.panel((18, y - 4, surf.get_width() + 22, 24), 7, (10, 16, 26, 150))
            self.screen.blit(surf, (29, y))
            y += 28

        self.draw_hotbar(game, p)

        lay = bottom_bar_layout()

        # здоровье и щит — в одном блоке, с подписями и числами
        self.draw_vitals(p)

        # название оружия и перезарядка — над активным слотом
        self.draw_active_weapon_info(p, lay)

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
            hint_text = "Q стена · E пол · C рампа · Z колпак · ЛКМ поставить · X материал"
            hint = self._fit(f, hint_text, 520, (222, 231, 242))
            hint.set_alpha(205)
            hw, hy = hint.get_width(), lay["panel"].top - 54
            self.panel((WIDTH / 2 - hw / 2 - 10, hy - 4, hw + 20, 20), 6, (10, 16, 26, 165))
            self.screen.blit(hint, (WIDTH / 2 - hw / 2, hy))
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


MENU_MODE_KEYS = ("solo", "blitz", "build", "practice")
MENU_DIFF_KEYS = ("easy", "normal", "hard")


# --------------------------------------------------------------- логотип
# Форма цветка описана в shared/gamedata.json (блок brand) — те же числа
# использует веб-версия (src/brand.js), поэтому знак на экране один и тот же.
BRAND = GAMEDATA["brand"]


def brand_petals(size, cx=0.0, cy=0.0, rot=0.0):
    """Полигоны лепестков цветка в пикселях; size — диаметр знака.

    Лепесток — эллипс, повёрнутый наружу: (petalOuter - petalInner) / 2 — его
    длинная полуось, petalWidth — короткая. Рисуется тем же кодом, что и в
    браузере, поэтому силуэт совпадает до пикселя при любом масштабе.
    """
    view = 64.0
    k = size / view
    inner, outer, width = BRAND["petalInner"], BRAND["petalOuter"], BRAND["petalWidth"]
    a = (outer - inner) / 2.0
    dc = (outer + inner) / 2.0
    out = []
    for i in range(BRAND["petals"]):
        ang = math.pi * 2 * i / BRAND["petals"] - math.pi / 2 + rot
        ca, sa = math.cos(ang), math.sin(ang)
        px, py = view / 2 + ca * dc, view / 2 + sa * dc
        pts = []
        for j in range(20):
            t = math.pi * 2 * j / 20
            lx, ly = math.cos(t) * a, math.sin(t) * width
            pts.append((cx + (px + ca * lx - sa * ly) * k,
                        cy + (py + sa * lx + ca * ly) * k))
        out.append(pts)
    return out


def draw_brand_flower(screen, cx, cy, size, color, alpha=255, rot=0.0, core=True,
                      core_color=(13, 23, 40)):
    """Нарисовать логотип-цветок. Возвращает поверхность (для свечения и масок)."""
    size = max(6, int(size))
    pad = int(size * 0.35)
    surf = pygame.Surface((size + pad * 2, size + pad * 2), pygame.SRCALPHA)
    a = int(clamp(alpha, 0, 255))
    if a <= 0:
        return surf
    col = (*color, a)
    for pts in brand_petals(size, pad, pad, rot):
        pygame.draw.polygon(surf, col, pts)
        pygame.draw.polygon(surf, col, pts, 1)  # сглаживает «лесенку» краёв
    if core:
        c = max(2, int(size * BRAND["core"] / 64.0 * 1.0))
        pygame.draw.circle(surf, (*core_color, int(a * 0.55)), (pad, pad), c)
    return surf


def blit_brand_flower(screen, cx, cy, size, color, alpha=255, rot=0.0, glow=0,
                      core=True, core_color=(13, 23, 40)):
    """Цветок со свечением — один вызов для меню и заставки."""
    if glow > 0:
        halo = draw_brand_flower(screen, 0, 0, size * 1.45, color,
                                 alpha=alpha * 0.16, rot=rot, core=False)
        screen.blit(halo, (int(cx - halo.get_width() / 2), int(cy - halo.get_height() / 2)))
    surf = draw_brand_flower(screen, 0, 0, size, color, alpha=alpha, rot=rot,
                             core=core, core_color=core_color)
    screen.blit(surf, (int(cx - surf.get_width() / 2), int(cy - surf.get_height() / 2)))


def menu_layout():
    """Геометрия меню 2.0: шапка, вкладки, сетка режимов 2×2, сложность, кнопка Играть.

    Всё считается от WIDTH/HEIGHT, поэтому меню остаётся на месте при любом
    размере окна и в полноэкранном режиме (pygame.SCALED масштабирует кадр).
    """
    left, right = 60, WIDTH - 60
    tab_w, tab_h = 138, 40
    tabs = {
        "play": pygame.Rect(right - tab_w * 2 - 10, 30, tab_w, tab_h),
        "settings": pygame.Rect(right - tab_w, 30, tab_w, tab_h),
    }
    top = 184
    col_w, col_h, gap = 320, 92, 14
    modes = {}
    for i, key in enumerate(MENU_MODE_KEYS):
        col, row = i % 2, i // 2
        modes[key] = pygame.Rect(left + col * (col_w + 20), top + row * (col_h + gap), col_w, col_h)
    diff_x = 760
    diff_w = right - diff_x
    diffs = {}
    for i, key in enumerate(MENU_DIFF_KEYS):
        diffs[key] = pygame.Rect(diff_x, top + 24 + i * 78, diff_w, 66)
    play = pygame.Rect(diff_x, top + 24 + 3 * 78 + 8, diff_w, 96)
    # карты (2.3.0): третья строка под режимами, ровно как в веб-версии
    maps = {}
    map_top = top + 2 * (col_h + gap) + 26
    map_w = (col_w * 2 + 20 - 2 * gap) // 3
    for i, key in enumerate(MAP_SEASONS):
        maps[key] = pygame.Rect(left + i * (map_w + gap), map_top, map_w, 86)
    tips = pygame.Rect(left, map_top + 100, col_w * 2 + 20, HEIGHT - 96 - (map_top + 100) - 8)
    done = pygame.Rect(right - 190, HEIGHT - 96, 190, 54)
    return dict(tabs=tabs, modes=modes, diffs=diffs, play=play, tips=tips, maps=maps, done=done,
                settings=pygame.Rect(left, top - 10, WIDTH - left * 2, HEIGHT - top - 90))


# --- настройки: строки и переключатели ---------------------------------------
SETTINGS_LAUNCHER_OWNED = {}

DIFF_META = {
    "easy": dict(label="ЛЁГКАЯ", desc="боты мажут, урона меньше", col=(110, 214, 140)),
    "normal": dict(label="ОБЫЧНАЯ", desc="честный баланс", col=(255, 209, 102)),
    "hard": dict(label="СЛОЖНАЯ", desc="меткие боты, быстрый шторм", col=(255, 120, 118)),
}
QUALITY_TIERS = (("low", "НИЗКОЕ", 0.35), ("medium", "СРЕДНЕЕ", 0.7), ("high", "ВЫСОКОЕ", 1.0))


def hud_top_geometry():
    """Геометрия верхней зоны HUD: одна плашка, миникарта, лента боя.

    Раньше всё это было зашито в draw_hud числами, и проверить, что элементы
    не наезжают друг на друга, было нельзя. Теперь прямоугольники считаются
    здесь: и отрисовка, и headless-проверки берут одно и то же.
    """
    pill_w, pill_h, pill_y = 560, 58, 24
    pill = pygame.Rect(int(WIDTH / 2 - pill_w / 2), pill_y, pill_w, pill_h)
    size = 190
    minimap = pygame.Rect(WIDTH - size - 20, 20, size, size)
    # миникарта в правом верхнем углу, поэтому лента боя живёт слева и ниже плашки
    feed_x = 18
    feed_y = pill.bottom + 10
    feed = pygame.Rect(feed_x, feed_y, int(min(300, WIDTH * 0.42)), 24 * 5)
    return {"pill": pill, "minimap": minimap, "feed": feed, "below": pill.bottom + 8}


def settings_rows():
    """Интерактивные элементы вкладки «Настройки»: (id, rect, вид).

    Координаты — единственный источник истины: и отрисовка (_draw_menu_settings),
    и попадание мышью, и перетаскивание ползунков берут прямоугольники отсюда.
    """
    area = menu_layout()["settings"]
    x0, y0 = area.x + 24, area.y + 20
    return [
        ("volume", pygame.Rect(x0 + 150, y0 + 34, 240, 18), "slider"),
        ("muted", pygame.Rect(x0 + 150, y0 + 74, 64, 30), "switch"),
        ("show_fps", pygame.Rect(x0 + 150, y0 + 118, 64, 30), "switch"),
        ("sensitivity", pygame.Rect(x0 + 520 + 180, y0 + 34, 200, 18), "slider"),
        ("aim_assist", pygame.Rect(x0 + 520 + 180, y0 + 74, 64, 30), "switch"),
        ("screen_shake", pygame.Rect(x0 + 520 + 180, y0 + 118, 64, 30), "switch"),
        ("quality:low", pygame.Rect(x0 + 110, y0 + 172, 88, 34), "seg"),
        ("quality:medium", pygame.Rect(x0 + 110 + 96, y0 + 172, 88, 34), "seg"),
        ("quality:high", pygame.Rect(x0 + 110 + 192, y0 + 172, 88, 34), "seg"),
        ("post_fx", pygame.Rect(x0 + 110, y0 + 208, 64, 30), "switch"),
        ("detail", pygame.Rect(x0 + 336, y0 + 208, 64, 30), "switch"),
        # порядок и ширина совпадают с циклом отрисовки в _draw_menu_settings
        ("fps:0", pygame.Rect(x0 + 110, y0 + 250, 88, 30), "seg"),
        ("fps:30", pygame.Rect(x0 + 110 + 92, y0 + 250, 78, 30), "seg"),
        ("fps:60", pygame.Rect(x0 + 110 + 170, y0 + 250, 78, 30), "seg"),
        ("fps:120", pygame.Rect(x0 + 110 + 248, y0 + 250, 78, 30), "seg"),
        ("reset", pygame.Rect(x0, y0 + 350, 214, 34), "button"),
        ("done", pygame.Rect(area.right - 214, area.bottom - 58, 190, 40), "button"),
    ]


def settings_hit(x, y):
    for ident, rect, _kind in settings_rows():
        if rect.collidepoint(x, y):
            return ident
    return None


def _slider_value(name, mouse_x):
    """Позиция ползунка 0..1 по координате мыши (та же геометрия, что в отрисовке)."""
    for ident, rect, _kind in settings_rows():
        if ident == name:
            return clamp((mouse_x - rect.x) / max(1, rect.width), 0.0, 1.0)
    return 0.0


def menu_hit(x, y, tab="play"):
    """Что нажали в меню: ("tab", имя), ("mode", ключ), ("diff", ключ), ("play", None)...

    Вкладка настроек отдаёт свой набор: см. settings_hit().
    """
    rects = menu_layout()
    for name, rect in rects["tabs"].items():
        if rect.collidepoint(x, y):
            return ("tab", name)
    if tab != "play":
        if rects["done"].collidepoint(x, y):
            return ("tab", "play")
        hit = settings_hit(x, y)
        if hit:
            kind, _, key = hit.partition(":")
            return (kind, key or None)
        return None
    for key, rect in rects["modes"].items():
        if rect.collidepoint(x, y):
            return ("mode", key)
    for key, rect in rects["diffs"].items():
        if rect.collidepoint(x, y):
            return ("diff", key)
    for key, rect in rects.get("maps", {}).items():
        if rect.collidepoint(x, y):
            return ("map", key)
    if rects["play"].collidepoint(x, y):
        return ("play", None)
    return None


def _apply_hotbar_click(game, hit):
    """Клик по нижней панели: прямое переключение слота/режима/материала."""
    key, idx = hit
    p = game.player
    if p is None:
        return
    if key == "1":
        p.build_mode = False
        p.picking = "pickaxe"
    elif key == "2":
        if p.weapons[0]:
            p.build_mode = False
            p.picking = "weapon"
            p.slot = 0
            p.reloading = False
    elif key == "3":
        if p.weapons[1]:
            p.build_mode = False
            p.picking = "weapon"
            p.slot = 1
            p.reloading = False
        else:
            game.add_text(p.x, p.y - 40, "Второго оружия нет", MUTED)
    elif key == "B":
        p.build_mode = not p.build_mode
    elif key == "G":
        game.use_item(p, "medkit")
    elif key == "H":
        game.use_item(p, "shield")


# --------------------------------------------------------------------------
# Вступление: камера летит сквозь карту к сундуку, он открывается
# --------------------------------------------------------------------------
def _intro_cache():
    """Фон вступления: ночная поляна, дорога в стороне, лес по краям.

    Всё рисуется один раз и живёт в _MENU_CACHE — кадр вступления стоит
    столько же, сколько обычный спрайт-блит.
    """
    cache = _MENU_CACHE.get("intro")
    if cache is not None:
        return cache
    w, h = 1280, 960
    far = pygame.Surface((w, h))
    small = pygame.Surface((16, 12), pygame.SRCALPHA)
    for y in range(12):
        for x in range(16):
            k = 1 - (abs(x - 7.5) / 11 + abs(y - 5.5) / 9) * 0.7
            small.set_at((x, y), (int(20 + 34 * k), int(40 + 46 * k), int(44 + 34 * k)))
    far.blit(pygame.transform.smoothscale(small, (w, h)), (0, 0))
    rnd = random.Random(4242)
    # трава: короткие штрихи, к центру поляны светлее
    for _ in range(11000):
        x, y = rnd.randrange(w), rnd.randrange(h)
        k = 1 - (abs(x - w / 2) / (w / 2) + abs(y - h / 2) / (h / 2)) * 0.5
        col = (int(22 + 30 * k), int(46 + 44 * k), int(46 + 30 * k))
        pygame.draw.line(far, col, (x, y), (x + rnd.randint(-2, 2), y - rnd.randint(2, 6)), 1)
    # дорога уходит влево-вверх, поляна остаётся чистой
    pts = [(w * 0.26 + math.sin(i * 0.7) * 70, h + 40 - i * 120) for i in range(0, 12)]
    road = pygame.Surface((w, h), pygame.SRCALPHA)
    pygame.draw.lines(road, (86, 78, 62, 225), False, pts, 150)
    pygame.draw.lines(road, (118, 106, 82, 245), False, pts, 104)
    pygame.draw.lines(road, (142, 128, 98, 255), False, pts, 44)
    far.blit(road, (0, 0))
    # лес по краям: слои крон, уходящие в темноту
    for depth in range(3):
        k = 0.5 + depth * 0.3
        for _ in range(40):
            side = rnd.choice((-1, 1))
            px = w / 2 + side * rnd.uniform(500, 860)
            py = rnd.uniform(-90, h + 90)
            rr = rnd.randint(90, 190)
            col = (int(10 * k), int(26 * k), int(26 * k))
            for g in range(4):
                pygame.draw.circle(far, col, (int(px + g * 6), int(py + g * 4)), int(rr * (1 - g * 0.2)))
    # у основания крон — тени на траве
    for _ in range(26):
        a0 = rnd.uniform(0, math.tau)
        d0 = rnd.uniform(420, 660)
        cx_ = w / 2 + math.cos(a0) * d0
        cy_ = h / 2 + math.sin(a0) * d0 * 0.8
        pygame.draw.ellipse(far, (14, 30, 28), (cx_ - 90, cy_ - 26, 180, 52))
    # дымка сверху и снизу
    for top in (True, False):
        fog = pygame.Surface((w, 300), pygame.SRCALPHA)
        for y in range(300):
            al = int(180 * (1 - y / 300) ** 2)
            pygame.draw.line(fog, (8, 16, 22, al), (0, y), (w, y))
        if not top:
            fog = pygame.transform.flip(fog, False, True)
        far.blit(fog, (0, 0 if top else h - 300))
    # мягкая радиальная виньетка
    vig = pygame.Surface((64, 40), pygame.SRCALPHA)
    for y in range(40):
        for x in range(64):
            d = min(1.0, math.hypot((x - 31.5) / 31.5, (y - 19.5) / 19.5) / 1.2)
            vig.set_at((x, y), (4, 8, 14, int(210 * d ** 2.6)))
    far.blit(pygame.transform.smoothscale(vig, (w, h)), (0, 0))
    _MENU_CACHE["intro"] = {"far": far}
    return _MENU_CACHE["intro"]


def _draw_intro_title(screen, fonts, cx, cy, width, alpha):
    """«EVRIK COMPANY»: золотое EVRIK + серебряное COMPANY с мягким свечением.

    Рисуем напрямую в кадр (а не готовым спрайтом): под наезд камеры спрайт
    пришлось бы тянуть smoothscale-ом до 5×, и буквы превращались бы в кашу.
    """
    if width < 8 or alpha <= 0:
        return
    size = int(clamp(width * 0.125, 22, 150))
    font = _bar_font(size)
    gold = font.render("EVRIK", True, (255, 236, 178))
    silver = font.render("COMPANY", True, (226, 236, 250))
    gap = int(size * 0.34)
    total = gold.get_width() + gap + silver.get_width()
    x0 = int(cx - total / 2)
    y0 = int(cy - max(gold.get_height(), silver.get_height()) / 2)
    # лёгкое свечение по буквам (четыре смещённые копии, без «блина» под текстом)
    if alpha > 40:
        ghost_alpha = int(alpha * 0.16)
        for word, dx in ((gold, 0), (silver, gold.get_width() + gap)):
            for ox, oy in ((-2, 0), (2, 0), (0, -2), (0, 2)):
                ghost = word.copy()
                ghost.set_alpha(ghost_alpha)
                screen.blit(ghost, (x0 + dx + ox, y0 + oy))
    gold.set_alpha(alpha)
    silver.set_alpha(alpha)
    screen.blit(gold, (x0, y0))
    screen.blit(silver, (x0 + gold.get_width() + gap, y0))


def draw_intro(screen, fonts, t):
    """Вход в приложение: камера наезжает на «EVRIK COMPANY» и влетает в буквы.

    Сцена та же, что в веб-версии: студийный свет, сетка перспективы, эмблема,
    название и «представляет» по буквам. К финалу — вспышка и меню на месте.
    Кадр детерминирован: одинаково в игре, тестах и на скриншотах.
    """
    p = clamp(t / INTRO_TOTAL, 0, 1)
    # камера: медленный наезд до 58 %, затем разгон «сквозь» текст
    if p < 0.58:
        ease = (p / 0.58) ** 1.25
        zoom = 0.52 + 0.51 * ease
    else:
        k = (p - 0.58) / 0.42
        zoom = 1.03 + 3.6 * (k ** 2.1)
    flash = clamp((p - 0.845) / 0.075, 0, 1) * (1 - clamp((p - 0.93) / 0.07, 0, 1))
    fade = 1.0 - clamp((p - 0.9) / 0.1, 0, 1)

    # ---------- фон: студийный свет и сетка перспективы ---------------------
    screen.fill((5, 8, 15))
    # наезд камеры на свет: пятно растёт и уходит за кадр вместе с текстом
    for i in range(14):
        k = i / 13
        rad = int(min(WIDTH, HEIGHT) * (0.16 + k * 0.34) * (0.85 + zoom * 0.35))
        a = int(7 * (1 - k) ** 1.3 * (1 - clamp((p - 0.55) / 0.45, 0, 1)))
        if a > 0 and rad > 2:
            ring = pygame.Surface((rad * 2, rad * 2), pygame.SRCALPHA)
            pygame.draw.circle(ring, (96, 136, 200, a), (rad, rad), rad)
            pygame.draw.circle(ring, (255, 200, 110, a // 2), (rad, rad), int(rad * 0.5))
            screen.blit(ring, (int(WIDTH / 2 - rad), int(HEIGHT * 0.46 - rad)))

    # сетка: масштаб = ощущение движения камеры
    step = max(20, int(88 * (1.65 - 1.1 * clamp(p / 0.7, 0, 1))))
    ga = int(20 * (1 - clamp((p - 0.62) / 0.32, 0, 1)))
    if ga > 0:
        grid = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        xx = WIDTH / 2 % step
        while xx < WIDTH:
            pygame.draw.line(grid, (255, 255, 255, ga), (int(xx), 0), (int(xx), HEIGHT))
            xx += step
        yy = HEIGHT / 2 % step
        while yy < HEIGHT:
            pygame.draw.line(grid, (255, 255, 255, ga), (0, int(yy)), (WIDTH, int(yy)))
            yy += step
        # мягкая маска: сетка тает к краям, центр остаётся чистым
        mask = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        mask.fill((255, 255, 255, 255))
        for i in range(22):
            a = int(255 * (i / 22) ** 0.75)
            pygame.draw.ellipse(mask, (255, 255, 255, 255 - a),
                                pygame.Rect(-i * 46, -i * 30, WIDTH + i * 92, HEIGHT + i * 60))
        grid.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        screen.blit(grid, (0, 0))

    # ---------- сцена: эмблема, название, линия, «представляет» -------------
    scene = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    cx, cy = WIDTH / 2, HEIGHT / 2
    # логотип-цветок: распускается из поворота, как и в веб-заставке
    mark_a = clamp(p / 0.18, 0, 1) * (1 - clamp((p - 0.72) / 0.14, 0, 1))
    if mark_a > 0.01:
        grow = _ease_out_back(clamp(p / 0.26, 0, 1))
        ms = int(96 * (0.35 + 0.65 * grow))
        rot = math.radians(-110 * (1 - grow))
        mx = cx
        my = cy - 78 - (1 - clamp(p / 0.22, 0, 1)) * 16
        blit_brand_flower(scene, mx, my, ms, (255, 209, 102),
                          alpha=255 * mark_a, rot=rot, glow=1.0)

    # название: ширина = наезд камеры, кегль пересчитывается, а не тянется
    base_w = min(WIDTH * 0.78, 900)
    _draw_intro_title(screen, fonts, cx, cy, base_w * zoom,
                      int(255 * clamp(p / 0.12, 0, 1) * fade) if p < 0.99 else 0)

    # линия под названием: разъезжается в стороны
    rule_a = clamp((p - 0.16) / 0.12, 0, 1) * (1 - clamp((p - 0.74) / 0.16, 0, 1))
    if rule_a > 0.02:
        rw = int(min(WIDTH * 0.52, 420) * (0.15 + 0.85 * clamp((p - 0.16) / 0.16, 0, 1)) * (1 + 0.9 * clamp((p - 0.7) / 0.2, 0, 1)))
        ry = int(cy + 58)
        for i in range(3):
            a = int(90 * rule_a / (i + 1))
            pygame.draw.line(scene, (255, 209, 102, a), (int(cx - rw / 2), ry + i), (int(cx + rw / 2), ry + i), 1)

    # «представляет» печатается по буквам
    word = "ПРЕДСТАВЛЯЕТ"
    letter_font = fonts.mid
    widths = [letter_font.size(ch)[0] for ch in word]
    spacing = 10
    total_w = sum(widths) + spacing * (len(word) - 1)
    start_x = cx - total_w / 2
    for i, ch in enumerate(word):
        appear = clamp((t - 0.9 - i * 0.032) / 0.34, 0, 1)
        if appear <= 0:
            start_x += widths[i] + spacing
            continue
        srf = letter_font.render(ch, True, (226, 234, 246))
        srf.set_alpha(int(200 * appear * (1 - clamp((p - 0.78) / 0.16, 0, 1))))
        scene.blit(srf, (int(start_x), int(cy + 78 + (1 - appear) * 8)))
        start_x += widths[i] + spacing

    screen.blit(scene, (0, 0))

    # сцена гаснет ДО вспышки: буквы уходят «за камеру», кадр не рвётся
    scene_fade = 1.0 - clamp((p - 0.84) / 0.08, 0, 1)
    if scene_fade < 1.0:
        veil = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        veil.fill((5, 8, 15, int(235 * (1 - scene_fade))))
        screen.blit(veil, (0, 0))

    # ---------- финал: вспышка и растворение в меню -------------------------
    if flash > 0:
        fl = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        fl.fill((255, 244, 214, int(232 * flash)))
        screen.blit(fl, (0, 0))
    if p > 0.9:
        veil = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        veil.fill((4, 7, 13, int(255 * clamp((p - 0.9) / 0.1, 0, 1))))
        screen.blit(veil, (0, 0))
    if t > INTRO_TOTAL * 0.72:
        a = int(150 + 70 * math.sin(t * 5))
        hint = fonts.mid.render("нажми любую клавишу", True, (250, 246, 232))
        hint.set_alpha(a)
        screen.blit(hint, (WIDTH / 2 - hint.get_width() / 2, HEIGHT - 42))
    return t >= INTRO_TOTAL


def _menu_backdrop():
    """Фон меню: ночной лес, месяц, горы и дорога — один предрендеренный слой."""
    far = _MENU_CACHE.get("far")
    if far is not None:
        return far
    far = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    rnd = random.Random(11)
    # небо: ночь с тёплым горизонтом
    for y in range(HEIGHT):
        k = y / HEIGHT
        col = (int(10 + 40 * k ** 1.7), int(18 + 40 * k ** 1.6), int(36 + 26 * k))
        pygame.draw.line(far, col, (0, y), (WIDTH, y))
    # звёзды
    for _ in range(220):
        x, y = rnd.randrange(WIDTH), rnd.randrange(int(HEIGHT * 0.6))
        b = rnd.randint(60, 190)
        pygame.draw.circle(far, (b, b, int(b * 0.9)), (x, y), 1)
    # месяц и ореол
    mx_, my_ = WIDTH - 250, 150
    halo = pygame.Surface((560, 560), pygame.SRCALPHA)
    for i in range(34, 0, -1):
        k = i / 34
        halo.fill((0, 0, 0, 0))
        pygame.draw.circle(halo, (255, 226, 168, int(5 + 30 * (1 - k) ** 2)), (280, 280), int(60 + 150 * k))
        far.blit(halo, (mx_ - 280, my_ - 280))
    pygame.draw.circle(far, (255, 238, 200), (mx_, my_), 52)
    pygame.draw.circle(far, (255, 248, 226), (mx_ - 8, my_ - 8), 40)
    for (dx, dy, rr) in ((-14, 10, 9), (12, -6, 7), (16, 18, 5), (-4, -18, 4)):
        pygame.draw.circle(far, (238, 224, 190), (mx_ + dx, my_ + dy), rr)
    # горы — три слоя
    for col, base, amp in (((30, 44, 70), 320, 130), ((24, 36, 60), 260, 100), ((16, 26, 46), 210, 76)):
        pts = [(0, HEIGHT)]
        step = 240
        hs = [HEIGHT - base + rnd.randint(-amp // 2, amp // 2) for _ in range(WIDTH // step + 3)]
        for i, h in enumerate(hs):
            x = -60 + i * step
            pts.append((x, h))
            pts.append((x + step / 2, h + rnd.randint(-26, 12)))
        pts.append((WIDTH + 60, HEIGHT))
        pygame.draw.polygon(far, col, pts)
    # дымка у горизонта
    fog = pygame.Surface((WIDTH, 150), pygame.SRCALPHA)
    for y in range(150):
        al = int(54 * (1 - y / 150) ** 1.8)
        pygame.draw.line(fog, (148, 168, 206, al), (0, y), (WIDTH, y))
    far.blit(fog, (0, HEIGHT - 320))
    # лес: ели с подсвеченной правой кромкой
    trees = pygame.Surface((WIDTH, 240), pygame.SRCALPHA)
    for x in range(-26, WIDTH + 34, 26):
        h = rnd.randint(60, 160)
        w = rnd.randint(16, 30)
        y0 = 240
        layer_col = (9, 24, 28) if h > 116 else (12, 30, 34)
        pygame.draw.line(trees, (7, 18, 22), (x + w / 2, y0 - h * 0.45), (x + w / 2, y0), 3)
        for k, frac in enumerate((1.0, 0.72, 0.46)):
            yy = y0 - h * (1 - frac) * 0.86
            ww = w * (1 - k * 0.22)
            pygame.draw.polygon(trees, layer_col,
                                [(x - ww / 2 + 2, yy), (x + ww / 2 - 2, yy), (x + w / 2, yy - h * 0.34)])
            pygame.draw.polygon(trees, (22, 50, 54),
                                [(x + ww / 2 - 2, yy), (x + ww / 2 - 6, yy), (x + w / 2, yy - h * 0.3)])
    far.blit(trees, (0, HEIGHT - 236))
    # тёмная подложка под текстом (слева) и тёплый отсвет дороги
    grad = pygame.Surface((900, HEIGHT), pygame.SRCALPHA)
    for x in range(900):
        al = int(150 * (1 - x / 900) ** 1.4)
        pygame.draw.line(grad, (6, 12, 20, al), (x, 0), (x, HEIGHT))
    far.blit(grad, (0, 0))
    _MENU_CACHE["far"] = far
    return far


def _panel(surf, rect, fill=(16, 24, 38), alpha=210, stroke=None, radius=14, width=2):
    """Полупрозрачная панель со скруглением — базовый элемент нового меню."""
    panel = pygame.Surface((rect.width, rect.height), pygame.SRCALPHA)
    pygame.draw.rect(panel, (*fill, alpha), panel.get_rect(), border_radius=radius)
    if stroke:
        pygame.draw.rect(panel, (*stroke[:3], stroke[3] if len(stroke) > 3 else 160),
                         panel.get_rect(), width, border_radius=radius)
    surf.blit(panel, rect.topleft)


def _switch(surf, rect, on, label_on="ВКЛ", label_off="ВЫКЛ", font=None):
    """Тумблер как в веб-версии: золотой, с ползунком и подписью."""
    col = GOLD if on else (96, 112, 132)
    pygame.draw.rect(surf, (18, 26, 38) if not on else (60, 46, 16), rect, border_radius=rect.height // 2)
    pygame.draw.rect(surf, col, rect, 2, border_radius=rect.height // 2)
    knob_w = 30
    kx = rect.right - knob_w - 4 if on else rect.left + 4
    pygame.draw.rect(surf, col, (kx, rect.y + 4, knob_w, rect.height - 8), border_radius=(rect.height - 8) // 2)
    if font is not None:
        txt = label_on if on else label_off
        srf = font.render(txt, True, (18, 14, 6) if on else (12, 18, 26))
        surf.blit(srf, (kx + knob_w / 2 - srf.get_width() / 2, rect.centery - srf.get_height() / 2))


def _slider(surf, rect, value, font=None, label=None):
    """Ползунок 0..1 в стиле веб-версии, с подписью процента справа."""
    pygame.draw.rect(surf, (24, 32, 46), (rect.x, rect.centery - 4, rect.width, 8), border_radius=4)
    fill_w = max(6, rect.width * clamp(value, 0, 1))
    pygame.draw.rect(surf, GOLD, (rect.x, rect.centery - 4, fill_w, 8), border_radius=4)
    kx = rect.x + fill_w
    pygame.draw.circle(surf, WHITE, (int(kx), rect.centery), 9)
    pygame.draw.circle(surf, (240, 169, 46), (int(kx), rect.centery), 9, 2)
    if font is not None and label:
        txt = font.small.render(label, True, GOLD)
        surf.blit(txt, (rect.right + 14, rect.centery - txt.get_height() / 2))


def _sel_glow(screen, r, t, color=GOLD):
    """Мягкое пульсирующее свечение вокруг выбранной карточки (2.6.0).

    Свечение строится из 7 тонких рамок с падающей прозрачностью — получается
    градиент без размытия поверхности (оно стоило бы кадров на каждом кадре).
    """
    k = 0.5 + 0.5 * math.sin(t * 2.1)
    reach = 3 + int(4 * k)
    pad = reach + 4
    halo = pygame.Surface((r.w + pad * 2, r.h + pad * 2), pygame.SRCALPHA)
    base = int(10 + 16 * k)
    for i in range(7):
        f = 1.0 - i / 7.0            # 1 у карточки → 0 на краю свечения
        a = int(base * f * f)
        if a <= 0:
            continue
        grow = i
        pygame.draw.rect(halo, (*color, a), (pad - grow, pad - grow, r.w + grow * 2, r.h + grow * 2),
                         2, border_radius=16 + grow)
    screen.blit(halo, (r.x - pad, r.y - pad), special_flags=pygame.BLEND_RGBA_ADD)


def draw_menu(screen, fonts, best, t=0.0, difficulty="normal", mode="solo", settings=None, tab="play"):
    """Меню 2.0: ночной лес, вкладки «Играть / Настройки», карточки и золотая кнопка.

    Композиция повторяет веб-версию: заголовок слева сверху, вкладки справа,
    сетка режимов 2×2, сложность и кнопка «Играть» в правой колонке.
    """
    screen.blit(_menu_backdrop(), (0, 0))

    # бегущие бойцы на горизонте — живой параллакс
    for i in range(4):
        x = (t * (34 + i * 12) + i * 420) % (WIDTH + 320) - 160
        y = HEIGHT - 70 - (i % 2) * 8
        r = 17 + (i % 2) * 3
        run = math.sin(t * 8 + i * 1.3) * r * 0.3
        pygame.draw.ellipse(screen, (6, 12, 20), (x - r * 1.2, y + r * 1.1, r * 2.4, r * 0.7))
        for side in (-1, 1):
            pygame.draw.line(screen, (10, 18, 28), (x + side * r * 0.4, y + r * 0.5),
                             (x + side * r * 0.5 + run, y + r * 1.5), 5)
        pygame.draw.circle(screen, (12, 22, 34), (int(x), int(y)), r)
        pygame.draw.circle(screen, (20, 34, 50), (int(x - r * 0.3), int(y - r * 0.35)), int(r * 0.45))
        pygame.draw.line(screen, (12, 22, 34), (x + r * 0.7, y - r * 0.05), (x + r * 2.0, y - r * 0.45), 4)
    rnd = random.Random(7)
    for i in range(26):
        sx = (rnd.randrange(WIDTH) + t * (12 + i % 7)) % WIDTH
        sy = (rnd.randrange(HEIGHT) - t * (18 + i % 11)) % HEIGHT
        pygame.draw.circle(screen, (255, 226, 170), (int(sx), int(sy)), 1 + (i % 2))

    rects = menu_layout()

    # ------------------------------------------------------------------ шапка
    title = fonts.big.render("ЭВРИКШОТ", True, (255, 246, 220))
    glow = fonts.big.render("ЭВРИКШОТ", True, (255, 188, 92))
    # логотип в шапке: слева от названия, как в веб-версии; медленно «дышит»
    bloom = 0.5 + 0.5 * math.sin(t * 0.9)
    blit_brand_flower(screen, 86, 50, 52, (255, 209, 102),
                      alpha=255, rot=math.radians(3 * math.sin(t * 0.5)),
                      glow=0.3 + 0.3 * bloom)
    tx, ty = 124, 22
    for off in ((4, 4), (-4, 4), (4, -4), (-4, -4)):
        sh = glow.copy()
        sh.set_alpha(70)
        screen.blit(sh, (tx + off[0], ty + off[1]))
    screen.blit(title, (tx, ty))
    sub = fonts.small.render("2D battle royale · шторм · стройка", True, (176, 192, 212))
    screen.blit(sub, (tx + 4, ty + 64))
    if best:
        b = fonts.tiny.render(f"лучший результат: {best} убийств", True, GOLD)
        screen.blit(b, (tx + 4, ty + 88))

    # вкладки
    for name, label_text in (("play", "ИГРАТЬ"), ("settings", "НАСТРОЙКИ")):
        r = rects["tabs"][name]
        active = tab == name
        _panel(screen, r, (255, 226, 166) if active else (16, 24, 38),
               alpha=255 if active else 190,
               stroke=GOLD if active else (86, 102, 122), radius=12, width=2)
        txt = fonts.small.render(label_text, True, (36, 26, 3) if active else (150, 166, 184))
        screen.blit(txt, (r.centerx - txt.get_width() / 2, r.centery - txt.get_height() / 2))

    if tab == "play":
        # живая подсветка выбранных карточек: тонкое «дыхание» рамки, одинаковое
        # с веб-версией (там это CSS-анимация sel-glow)
        for key, r in rects["modes"].items():
            if key == mode:
                _sel_glow(screen, r, t)
        for key, r in rects["diffs"].items():
            if key == difficulty:
                _sel_glow(screen, r, t)
        _draw_menu_play(screen, fonts, rects, difficulty, mode, t, (settings or {}).get("map", "green"))
    else:
        _draw_menu_settings(screen, fonts, rects, settings or {})

    hint = fonts.tiny.render("Tab — вкладка · Esc — выход · F11 — полный экран", True, (140, 156, 176))
    screen.blit(hint, (WIDTH - 60 - hint.get_width(), HEIGHT - 24))


MODE_COLORS = {"solo": (255, 209, 102), "blitz": (255, 142, 96), "build": (120, 210, 255),
               "practice": (168, 214, 255)}


def _mode_icon(screen, key, cx, cy, col, active):
    """Иконки режимов: кубок, молния, блок, мишень."""
    col = col if active else (120, 136, 154)
    pygame.draw.circle(screen, (24, 34, 48), (cx, cy), 22)
    pygame.draw.circle(screen, col, (cx, cy), 17, 2)
    if key == "solo":
        pygame.draw.rect(screen, col, (cx - 7, cy - 9, 14, 10), border_radius=3)
        pygame.draw.line(screen, col, (cx, cy + 1), (cx, cy + 6), 2)
        pygame.draw.line(screen, col, (cx - 6, cy + 8), (cx + 6, cy + 8), 2)
    elif key == "blitz":
        pygame.draw.polygon(screen, col, [(cx + 3, cy - 11), (cx - 6, cy + 2), (cx - 1, cy + 2),
                                          (cx - 3, cy + 11), (cx + 7, cy - 3), (cx + 2, cy - 3)])
    elif key == "build":
        pygame.draw.rect(screen, col, (cx - 9, cy - 5, 18, 12), 2, border_radius=2)
        pygame.draw.line(screen, col, (cx - 9, cy - 5), (cx - 3, cy - 11), 2)
        pygame.draw.line(screen, col, (cx + 9, cy - 5), (cx + 3, cy - 11), 2)
        pygame.draw.line(screen, col, (cx - 3, cy - 11), (cx + 3, cy - 11), 2)
    else:
        pygame.draw.circle(screen, col, (cx, cy), 11, 2)
        pygame.draw.circle(screen, col, (cx, cy), 5, 2)
        pygame.draw.circle(screen, col, (cx, cy), 2)


def _draw_menu_play(screen, fonts, rects, difficulty, mode, t, map_id="green"):
    """Сетка режимов 2×2 слева, сложность и кнопка «Играть» справа."""
    first = rects["modes"]["solo"]
    head = fonts.small.render("РЕЖИМ", True, GOLD)
    screen.blit(head, (first.x, first.y - 30))
    keyhint = fonts.tiny.render("1 – 4", True, (140, 156, 176))
    screen.blit(keyhint, (first.x + head.get_width() + 14, first.y - 28))

    for key, meta in MODES.items():
        r = rects["modes"][key]
        col = MODE_COLORS[key]
        active = mode == key
        _panel(screen, r, (18, 27, 40), alpha=240 if active else 200,
               stroke=col if active else (86, 102, 122), radius=16, width=3 if active else 2)
        _mode_icon(screen, key, r.x + 40, r.centery, col, active)
        nametxt = fonts.mid.render(meta["name"], True, col if active else (206, 218, 234))
        screen.blit(nametxt, (r.x + 74, r.y + 20))
        desc = fonts.tiny.render(meta["desc"], True, (206, 218, 232) if active else (132, 148, 166))
        screen.blit(desc, (r.x + 74, r.y + 48))
        tag = fonts.tiny.render(meta["tag"], True, col if active else (96, 112, 130))
        tag_s = tag.get_width() + 16
        tag_r = pygame.Rect(r.right - tag_s - 12, r.y + 12, tag_s, 20)
        pygame.draw.rect(screen, (10, 16, 26), tag_r, border_radius=10)
        pygame.draw.rect(screen, col if active else (70, 84, 102), tag_r, 1, border_radius=10)
        screen.blit(tag, (tag_r.centerx - tag.get_width() / 2, tag_r.centery - tag.get_height() / 2))
        if active:
            pygame.draw.circle(screen, col, (r.right - 14, r.bottom - 14), 6)

    # подсказки под сеткой режимов
    tips = rects["tips"]
    _panel(screen, tips, (12, 19, 30), alpha=170, stroke=(64, 80, 100), radius=14, width=1)
    lines = (
        ("WASD", "движение"),
        ("ЛКМ / ПКМ", "стрельба / постройка"),
        ("B", "режим стройки"),
        ("1 – 3", "кирка · оружие · второе"),
        ("G / H", "аптечка · щит"),
        ("Shift", "бег"),
    )
    for i, (k, what) in enumerate(lines):
        cx = tips.x + 18 + (i % 2) * (tips.width // 2)
        cy = tips.y + 16 + (i // 2) * 32
        kt = fonts.tiny.render(k, True, GOLD)
        screen.blit(kt, (cx, cy))
        screen.blit(fonts.tiny.render(what, True, (170, 186, 204)), (cx + 92, cy))

    # ------------------------------------------------------------- сложность
    dhead = fonts.small.render("СЛОЖНОСТЬ", True, GOLD)
    dx = rects["diffs"]["easy"].x
    screen.blit(dhead, (dx, rects["diffs"]["easy"].y - 30))
    kh = fonts.tiny.render("F1 / F2 / F3", True, (140, 156, 176))
    screen.blit(kh, (dx + dhead.get_width() + 14, rects["diffs"]["easy"].y - 28))
    for key in MENU_DIFF_KEYS:
        r = rects["diffs"][key]
        meta = DIFF_META[key]
        active = difficulty == key
        col = meta["col"]
        _panel(screen, r, (18, 27, 40), alpha=240 if active else 200,
               stroke=col if active else (86, 102, 122), radius=14, width=3 if active else 2)
        label = fonts.mid.render(meta["label"], True, col if active else (200, 212, 228))
        desc = fonts.tiny.render(meta["desc"], True, (160, 176, 194))
        screen.blit(label, (r.x + 18, r.y + 12))
        screen.blit(desc, (r.x + 18, r.y + 40))
        if active:
            pygame.draw.circle(screen, col, (r.right - 20, r.centery), 7)

    # --------------------------------------------------------------- карты
    maps = rects.get("maps") or {}
    if maps:
        mhead = fonts.small.render("КАРТА", True, GOLD)
        first_map = maps[next(iter(maps))]
        screen.blit(mhead, (first_map.x, first_map.y - 28))
        season_hint = fonts.tiny.render("зима", True, (140, 176, 216))
        screen.blit(season_hint, (first_map.x + mhead.get_width() + 14, first_map.y - 26))
        for key, r in maps.items():
            season = MAP_SEASONS[key]
            active = map_id == key
            accent = (196, 226, 255) if season != "summer" else (150, 214, 156)
            _panel(screen, r, (18, 27, 40), alpha=240 if active else 200,
                   stroke=accent if active else (86, 102, 122), radius=14, width=3 if active else 2)
            _map_icon(screen, season, r.x + 34, r.centery, accent, active)
            name = fonts.mid.render(MAP_LABELS.get(key, key), True, accent if active else (206, 218, 234))
            screen.blit(name, (r.x + 62, r.y + 16))
            tag = {"summer": "ЛЕТО", "winter": "ЗИМА", "winter_night": "ЗИМНЯЯ НОЧЬ"}[season]
            tt = fonts.tiny.render(tag, True, accent if active else (132, 148, 166))
            screen.blit(tt, (r.x + 62, r.y + 48))
            if active:
                pygame.draw.circle(screen, accent, (r.right - 16, r.centery), 7)

    _draw_play_button(screen, fonts, rects["play"], mode, difficulty, t)


def _map_icon(screen, season, cx, cy, col, active):
    """Иконка карты: остров с травой или снежинка для зимних карт."""
    col = col if active else (120, 136, 154)
    pygame.draw.circle(screen, (24, 34, 48), (cx, cy), 20)
    pygame.draw.circle(screen, col, (cx, cy), 15, 2)
    if season == "summer":
        pygame.draw.arc(screen, col, (cx - 11, cy - 6, 22, 16), 0.2, 2.9, 2)
        pygame.draw.line(screen, col, (cx - 1, cy + 2), (cx - 1, cy + 10), 2)
    else:
        for i in range(3):
            a = i * math.pi / 3
            dx, dy = math.cos(a) * 11, math.sin(a) * 11
            pygame.draw.line(screen, col, (cx - dx, cy - dy), (cx + dx, cy + dy), 2)


def _draw_play_button(screen, fonts, play, mode, difficulty, t):
    """Золотая кнопка старта с мягким свечением и подписью выбранного набора."""
    pulse = 0.5 + 0.5 * math.sin(t * 3.2)
    glow_s = pygame.Surface((play.width + 60, play.height + 50), pygame.SRCALPHA)
    for i in range(12):
        a = int((26 + 26 * pulse) * (1 - i / 12))
        pygame.draw.rect(glow_s, (255, 209, 102, a), glow_s.get_rect().inflate(-i * 4, -i * 4),
                         border_radius=26)
    screen.blit(glow_s, (play.centerx - glow_s.get_width() / 2, play.centery - glow_s.get_height() / 2))
    btn = pygame.Surface((play.width, play.height), pygame.SRCALPHA)
    pygame.draw.rect(btn, (255, 209, 102), btn.get_rect(), border_radius=20)
    pygame.draw.rect(btn, (255, 234, 180), (0, 0, play.width, play.height * 0.52),
                     border_top_left_radius=20, border_top_right_radius=20)
    pygame.draw.rect(btn, (188, 132, 44), btn.get_rect(), 3, border_radius=20)
    screen.blit(btn, play.topleft)
    cta = fonts.title.render("ИГРАТЬ", True, (44, 30, 4))
    screen.blit(cta, (play.x + 26, play.y + 22))
    mode_name = MODES.get(mode, MODES["solo"])["name"]
    diff_name = DIFF_META.get(difficulty, DIFF_META["normal"])["label"]
    tag = fonts.tiny.render(f"{mode_name} · {diff_name}", True, (92, 66, 16))
    screen.blit(tag, (play.x + 28, play.y + 66))
    ent = fonts.small.render("ENTER", True, (60, 42, 8))
    eb = pygame.Rect(play.right - 104, play.y + 26, 78, 30)
    pygame.draw.rect(screen, (60, 42, 8), eb, 2, border_radius=8)
    screen.blit(ent, (eb.centerx - ent.get_width() / 2, eb.centery - ent.get_height() / 2))


def _draw_menu_settings(screen, fonts, rects, settings):
    """Вкладка настроек: звук, управление, графика — как в веб-версии."""
    area = rects["settings"]
    _panel(screen, area, (14, 21, 33), alpha=205, stroke=(70, 88, 110), radius=20, width=2)
    x0, y0 = area.x + 24, area.y + 20

    def section(title, x, y):
        srf = fonts.small.render(title, True, GOLD)
        screen.blit(srf, (x, y))

    def label(text, x, y):
        srf = fonts.small.render(text, True, (216, 226, 240))
        screen.blit(srf, (x, y))

    def note(text, x, y):
        srf = fonts.tiny.render(text, True, (140, 156, 176))
        screen.blit(srf, (x, y))

    vol = clamp(settings.get("volume", 0.7), 0, 1)
    muted = bool(settings.get("muted", False))
    sens = clamp(settings.get("sensitivity", 1.0), 0.2, 3.0)

    # ---- звук -------------------------------------------------------------
    section("ЗВУК", x0, y0)
    label("Громкость", x0, y0 + 30)
    _slider(screen, pygame.Rect(x0 + 150, y0 + 34, 240, 18), vol, fonts, f"{int(vol * 100)}%")
    _switch(screen, pygame.Rect(x0 + 150, y0 + 74, 64, 30), not muted, "ЗВУК", "ТИХО", fonts.tiny)
    label("Без звука" if not muted else "Звук включён", x0 + 226, y0 + 80)
    _switch(screen, pygame.Rect(x0 + 150, y0 + 118, 64, 30), bool(settings.get("show_fps", False)),
            font=fonts.tiny)
    label("Показывать fps", x0 + 226, y0 + 124)

    # ---- управление -------------------------------------------------------
    section("УПРАВЛЕНИЕ", x0 + 520, y0)
    label("Чувствительность", x0 + 520, y0 + 30)
    _slider(screen, pygame.Rect(x0 + 520 + 180, y0 + 34, 200, 18), (sens - 0.2) / 2.8,
            fonts, f"{int(sens * 100)}%")
    _switch(screen, pygame.Rect(x0 + 520 + 180, y0 + 74, 64, 30),
            bool(settings.get("aim_assist", True)), font=fonts.tiny)
    label("Помощь прицела", x0 + 520 + 258, y0 + 80)
    _switch(screen, pygame.Rect(x0 + 520 + 180, y0 + 118, 64, 30),
            bool(settings.get("screen_shake", True)), font=fonts.tiny)
    label("Тряска камеры", x0 + 520 + 258, y0 + 124)

    # ---- графика ----------------------------------------------------------
    section("ГРАФИКА", x0, y0 + 156)
    cur = settings.get("quality", "high")
    for i, (key, lbl, _f) in enumerate(QUALITY_TIERS):
        r = pygame.Rect(x0 + 110 + i * 96, y0 + 172, 88, 34)
        active = cur == key
        _panel(screen, r, (255, 226, 166) if active else (22, 30, 44), alpha=255 if active else 210,
               stroke=GOLD if active else (86, 102, 122), radius=10, width=2)
        txt = fonts.tiny.render(lbl, True, (36, 26, 3) if active else (190, 204, 222))
        screen.blit(txt, (r.centerx - txt.get_width() / 2, r.centery - txt.get_height() / 2))
    # подпись-пояснение держим слева, а переключатели — в правой половине блока
    _switch(screen, pygame.Rect(x0 + 110, y0 + 208, 64, 30),
            bool(settings.get("post_fx", True)), font=fonts.tiny)
    label("Свет и виньетка", x0 + 186, y0 + 214)
    _switch(screen, pygame.Rect(x0 + 336, y0 + 208, 64, 30),
            bool(settings.get("detail", True)), font=fonts.tiny)
    label("Плотная трава", x0 + 410, y0 + 214)

    # ограничитель кадра — те же варианты, что в веб-версии
    label("Кадров в секунду", x0, y0 + 258)
    cur_cap = int(settings.get("fps_limit", 60) or 0)
    # тот же набор и тот же порядок, что в веб-версии (FPS_LIMITS);
    # прямоугольники берём из settings_rows — это единственный источник истины,
    # иначе «БЕЗ ЛИМИТА» (шире цифр) наезжало на соседний сегмент «30».
    fps_rows = {ident.split(":")[1]: rect for ident, rect, kind in settings_rows() if kind == "seg" and ident.startswith("fps:")}
    for cap, lbl in ((0, "БЕЗ ЛИМИТА"), (30, "30"), (60, "60"), (120, "120")):
        r = fps_rows[str(cap)]
        active = cur_cap == cap
        _panel(screen, r, (255, 226, 166) if active else (22, 30, 44), alpha=255 if active else 210,
               stroke=GOLD if active else (86, 102, 122), radius=9, width=2)
        txt = fonts.tiny.render(lbl, True, (36, 26, 3) if active else (190, 204, 222))
        screen.blit(txt, (r.centerx - txt.get_width() / 2, r.centery - txt.get_height() / 2))

    # ---- матч и статистика ------------------------------------------------
    section("МАТЧ", x0, y0 + 296)
    game = settings.get("game")
    if game is not None:
        info = (f"{MODES.get(game.mode, MODES['solo'])['name']} · "
                f"{DIFF_META.get(game.difficulty, DIFF_META['normal'])['label']}")
        label("Сейчас: " + info, x0, y0 + 322)
        prof = game.profile
        stat = (f"матчей {prof.get('matches', 0)} · побед {prof.get('wins', 0)} · "
                f"убийств {prof.get('kills', 0)} · рекорд {game.best_for_mode()}")
        note(stat, x0 + 300, y0 + 322)
    reset = next(rect for ident, rect, _k in settings_rows() if ident == "reset")
    _panel(screen, reset, (26, 34, 48), alpha=235, stroke=(196, 96, 92), radius=10, width=2)
    lbl = fonts.tiny.render("СБРОСИТЬ СТАТИСТИКУ", True, (240, 150, 146))
    screen.blit(lbl, (reset.centerx - lbl.get_width() / 2, reset.centery - lbl.get_height() / 2))
    if settings.get("flash"):
        fl = fonts.tiny.render(settings["flash"], True, (130, 220, 150))
        screen.blit(fl, (reset.right + 14, reset.centery - fl.get_height() / 2))

    # ---- клавиши в бою ----------------------------------------------------
    section("КЛАВИШИ В БОЮ", x0 + 520, y0 + 248)
    keys = (("Esc", "пауза"), ("F11", "полный экран"), ("Tab", "вкладка меню"),
            ("Backspace", "выйти в меню"), ("[ ]", "громкость"))
    for i, (k, what) in enumerate(keys):
        ky = y0 + 276 + i * 20
        note(k, x0 + 520, ky)
        note(what, x0 + 620, ky)

    note("Все настройки сохраняются в профиль и действуют в бою", area.x + 300,
         area.bottom - 30)

    # кнопка «Назад к игре»
    done = next(rect for ident, rect, _k in settings_rows() if ident == "done")
    _panel(screen, done, (255, 226, 166), alpha=255, stroke=GOLD, radius=12, width=2)
    txt = fonts.small.render("НАЗАД К ИГРЕ", True, (36, 26, 3))
    screen.blit(txt, (done.centerx - txt.get_width() / 2, done.centery - txt.get_height() / 2))


VICTORY_BOOM_T = 10.0      # через сколько секунд после победы проявляется статистика
INTRO_TOTAL = 5.2          # вход в приложение: наезд камеры на «EVRIK COMPANY»
MENU_FADE_S = 0.85         # сколько секунд меню проявляется после заставки


def _victory_progress(game):
    """Сколько секунд прошло с момента победы и в какой мы фазе."""
    if game.result_t is None:
        # кадр сразу после победы: считаем от нуля
        return 0.0
    return max(0.0, game.result_t)


# Палитра победы: тёплое золото, белое ядро, оранжевая плазма.
VIC_GOLD = (255, 208, 106)
VIC_WHITE = (255, 250, 236)
VIC_ORANGE = (255, 146, 64)
VIC_ROSE = (255, 110, 120)
VIC_VIOLET = (176, 138, 255)


_GLOW_CACHE: dict = {}


def _glow_sprite(color, power, sharpness, halo=0.0):
    """Радиальный градиент: ярко в центре, ровно ноль на краю.

    Круги рисуются от края к центру: каждый следующий меньше и ярче, поэтому
    на границе диска яркость нулевая и никакого «обода» не видно.
    """
    key = (tuple(color), round(power, 3), round(sharpness, 2))
    surf = _GLOW_CACHE.get(key)
    if surf is not None:
        return surf
    base = 160
    surf = pygame.Surface((base, base))
    surf.fill((0, 0, 0))
    c = base / 2
    steps = 80
    for i in range(steps):
        frac = i / steps                    # 0 — самая внешняя окружность
        r = int(c * (1 - frac))
        if r <= 0:
            break
        # яркость растёт к центру; у края строго 0
        k = power * (frac ** 2.2) * math.exp(-1.6 * sharpness * (1 - frac))
        col = (min(255, int(color[0] * k)), min(255, int(color[1] * k)),
               min(255, int(color[2] * k)))
        pygame.draw.circle(surf, col, (base // 2, base // 2), r)
    if len(_GLOW_CACHE) > 80:
        _GLOW_CACHE.clear()
    _GLOW_CACHE[key] = surf
    return surf


def _flare(screen, cx, cy, radius, color, power, sharpness=1.0):
    """Добавить свечение. BLEND_RGB_ADD не учитывает альфу — цвет уже умножен."""
    if radius < 2 or power <= 0.004:
        return
    sprite = _glow_sprite(tuple(color), power, sharpness)
    size = max(2, int(radius * 2))
    scaled = pygame.transform.smoothscale(sprite, (size, size))
    screen.blit(scaled, (cx - size / 2, cy - size / 2), special_flags=pygame.BLEND_RGB_ADD)


def _ring(screen, cx, cy, radius, width, color, alpha):
    """Кольцо с мягкой кромкой (две окружности) — читается без «зубцов»."""
    if alpha <= 2 or radius < 3:
        return
    r = int(radius)
    surf = pygame.Surface((r * 2 + 12, r * 2 + 12), pygame.SRCALPHA)
    w = max(1, int(width))
    pygame.draw.circle(surf, (*color, min(255, alpha)), (r + 6, r + 6), r, w)
    pygame.draw.circle(surf, (*VIC_WHITE, min(255, alpha // 3)), (r + 6, r + 6),
                       max(1, r - w), max(1, w // 3))
    screen.blit(surf, (cx - r - 6, cy - r - 6))


def _sparks(screen, cx, cy, age, seed, color, count=26, speed=(120, 380), life=1.5, gravity=180.0):
    """Разлёт искр из точки: короткие штрихи, гаснут к концу жизни."""
    for i in range(count):
        rr = random.Random(seed * 53 + i)
        a = rr.uniform(0, math.tau)
        v = rr.uniform(*speed)
        lt = rr.uniform(life * 0.6, life)
        if age > lt:
            continue
        t = age
        fade = (1 - t / lt) ** 1.4
        x = cx + math.cos(a) * v * t
        y = cy + math.sin(a) * v * t + 0.5 * gravity * t * t
        if not (-40 < x < WIDTH + 40 and -40 < y < HEIGHT + 40):
            continue
        tail = 10 + 22 * fade
        pygame.draw.line(screen, tuple(int(c * 0.5 * fade) for c in color),
                         (x, y), (x - math.cos(a) * tail, y - math.sin(a) * tail), 2)
        pygame.draw.circle(screen, color, (int(x), int(y)), max(1, int(3 * fade) + 1))


def _confetti(screen, age, seed=77, count=54):
    """Медленно падающие лепестки конфетти; начинаются после первого взрыва."""
    rnd = random.Random(seed)
    for i in range(count):
        x0 = rnd.uniform(0, WIDTH)
        delay = rnd.uniform(0.4, 3.2)
        life = rnd.uniform(3.0, 5.5)
        t = age - delay
        if t <= 0 or t > life:
            continue
        fall = 70 + 120 * rnd.random()
        y = -20 + fall * t
        sway = math.sin(t * 1.7 + i) * 30
        fade = clamp((life - t) / 1.4, 0, 1)
        col = (VIC_GOLD, VIC_WHITE, VIC_ORANGE, VIC_ROSE, VIC_VIOLET)[i % 5]
        w = max(2, int(5 * fade)) + 1
        h = max(3, int(9 * fade)) + 1
        tile = pygame.Surface((w, h), pygame.SRCALPHA)
        tile.fill((*col, int(215 * fade)))
        tile = pygame.transform.rotate(tile, (t * 110 + i * 47) % 360)
        screen.blit(tile, (x0 + sway, y))


def _victory_podium(screen, fonts, game, appear):
    """Пьедестал: столб света, диск, медаль места и шкала «выжил из N»."""
    cx, cy = WIDTH / 2, 352
    medal_r = int(80 * (0.55 + 0.45 * appear))

    # столб света сверху — мягкая колонна (рисуем по строкам, без резких краёв)
    beam = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    for i in range(30):
        q = i / 30
        half = int(20 + 130 * q)
        a = int(58 * (1 - q) ** 1.5 * appear)
        if a <= 0:
            continue
        pygame.draw.rect(beam, (255, 212, 138, a), (cx - half, 0, half * 2, cy + 40))
    screen.blit(beam, (0, 0))

    # диск пьедестала
    disk = pygame.Surface((420, 104), pygame.SRCALPHA)
    rect = disk.get_rect().inflate(-80, -42)
    for i in range(8):
        pygame.draw.ellipse(disk, (255, 205, 130, int(16 * (1 - i / 8) * appear)),
                            rect.inflate(-i * 10, -i * 5))
    pygame.draw.ellipse(disk, (20, 16, 10, int(200 * appear)), rect)
    pygame.draw.ellipse(disk, (*VIC_GOLD, int(150 * appear)), rect, 2)
    screen.blit(disk, (cx - 210, cy + 70))

    # медаль
    badge = pygame.Surface((medal_r * 2 + 24, medal_r * 2 + 24), pygame.SRCALPHA)
    c = medal_r + 12
    pygame.draw.circle(badge, (10, 14, 22, int(242 * appear)), (c, c), medal_r)
    pygame.draw.circle(badge, (*VIC_GOLD, int(235 * appear)), (c, c), medal_r, 3)
    pygame.draw.circle(badge, (*VIC_GOLD, int(70 * appear)), (c, c), medal_r - 9, 1)
    num = fonts.big.render("1", True, VIC_WHITE)
    scale = medal_r / 56.0
    num = pygame.transform.smoothscale(
        num, (max(1, int(num.get_width() * scale)), max(1, int(num.get_height() * scale))))
    badge.blit(num, (c - num.get_width() / 2, c - num.get_height() / 2 - 10))
    lab = fonts.tiny.render("МЕСТО", True, (255, 226, 170))
    badge.blit(lab, (c - lab.get_width() / 2, c + int(medal_r * 0.42)))
    badge.set_alpha(int(255 * appear))
    screen.blit(badge, (cx - c, cy - c))

    # шкала «выжил из N»
    total = max(1, len(game.players))
    bar_w = 280
    bx, by = cx - bar_w / 2, cy + 116
    pygame.draw.rect(screen, (24, 20, 13), (bx, by, bar_w, 9), border_radius=4)
    pygame.draw.rect(screen, VIC_GOLD, (bx, by, max(4.0, bar_w * appear), 9), border_radius=4)
    cap = fonts.tiny.render(f"1 из {total} выживших", True, (206, 216, 232))
    cap.set_alpha(int(255 * appear))
    screen.blit(cap, (cx - cap.get_width() / 2, by + 14))


def draw_victory_banner(screen, fonts, game):
    """Первые 10 секунд после победы: салют, пьедестал, «ПОБЕДА!» и счёт до статистики.

    Всё считается от game.result_t, поэтому кадр детерминирован: одинаково в игре,
    тестах и на скриншотах. Длинные фазы:
      0.0–1.0  — вспышка и ударные кольца;
      0.1–8.0  — заголовок, пьедестал, салют, конфетти;
      2.0–10.0 — строки результата и таймер до итогов.
    """
    age = _victory_progress(game)
    cx, cy = WIDTH / 2, HEIGHT * 0.44
    deepen = clamp(age / 0.9, 0, 1)

    # ---------------------------------------------------------------- фон
    shade = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    shade.fill((5, 8, 15, int(120 + 100 * deepen)))
    screen.blit(shade, (0, 0))
    # мягкое тёплое свечение за пьедесталом — с плавным краем
    _flare(screen, cx, 352, 460, (255, 168, 90), 0.55 * clamp(age / 1.6, 0, 1), sharpness=2.0)
    _flare(screen, cx, 352, 190, (255, 226, 170), 0.5 * clamp(age / 1.2, 0, 1), sharpness=3.0)

    # ---------------------------------------------------------------- взрыв
    if age < 1.1:
        k = min(1.0, age / 1.1)
        _flare(screen, cx, 352, 90 + 460 * k, (255, 238, 198), (1 - k) ** 2 * 0.75, sharpness=0.7)
    for delay, width, col, mult in ((0.00, 18, VIC_WHITE, 1.0), (0.10, 14, VIC_GOLD, 0.9),
                                    (0.24, 10, VIC_ORANGE, 0.8), (0.42, 7, VIC_ROSE, 0.7)):
        k = (age - delay) / 1.7
        if 0 <= k <= 1:
            _ring(screen, cx, 352, 52 + 420 * (k ** 0.55), width * (1 - k) + 1,
                  col, int(170 * (1 - k) ** 1.5 * mult))
    if age < 1.2:
        k = age / 1.2
        strength = 0.5 * (1 - k) ** 1.2
        rays = pygame.Surface((WIDTH, HEIGHT))
        rays.fill((0, 0, 0))
        n = 24
        for i in range(n):
            a = i / n * math.tau + random.Random(101 + i).uniform(-0.06, 0.06)
            inner = 40 + 40 * k
            length = 150 + 480 * (((i * 5) % 9) / 8) * (0.5 + k)
            w = max(1, int(9 * (1 - k) + 1))
            col = (int(190 * strength), int(150 * strength), int(86 * strength))
            pygame.draw.line(rays, col, (cx + math.cos(a) * inner, 352 + math.sin(a) * inner),
                             (cx + math.cos(a) * (inner + length),
                              352 + math.sin(a) * (inner + length)), w)
        screen.blit(rays, (0, 0), special_flags=pygame.BLEND_RGB_ADD)
    _sparks(screen, cx, 352, age, 11, VIC_WHITE, count=44, speed=(240, 820), life=2.2)

    # ---------------------------------------------------------------- салют
    for i in range(10):
        rnd = random.Random(700 + i)
        burst_t = 0.6 + i * 0.66
        local = age - burst_t
        if local < 0 or local > 1.8:
            continue
        bx = rnd.uniform(WIDTH * 0.08, WIDTH * 0.92)
        by = rnd.uniform(HEIGHT * 0.08, HEIGHT * 0.50)
        col = (VIC_GOLD, VIC_ORANGE, VIC_ROSE, VIC_VIOLET, VIC_WHITE)[i % 5]
        _flare(screen, bx, by, 26 + 54 * min(1, local / 0.3), col,
               (1 - local / 1.8) ** 2 * 0.42, sharpness=2.4)
        _sparks(screen, bx, by, local, 300 + i, col, count=18, speed=(90, 250),
                life=1.4, gravity=110.0)
    _confetti(screen, age)

    # ---------------------------------------------------------------- заголовок
    title_y = 54
    pop = clamp((age - 0.10) / 0.62, 0, 1)
    if pop > 0:
        ease = 1 - (1 - pop) ** 3
        scale = 0.34 + 0.66 * ease + 0.07 * math.sin(pop * math.pi)
        title = fonts.big.render("ПОБЕДА!", True, VIC_WHITE)
        warm = fonts.big.render("ПОБЕДА!", True, VIC_ORANGE)
        tw = max(1, int(title.get_width() * scale))
        th = max(1, int(title.get_height() * scale))
        title = pygame.transform.smoothscale(title, (tw, th))
        warm = pygame.transform.smoothscale(warm, (tw, th))
        # ореол по контуру букв
        halo = pygame.Surface((tw + 6, th + 6), pygame.SRCALPHA)
        halo.blit(warm, (3, 3))
        for _ in range(3):
            halo = pygame.transform.smoothscale(
                halo, (int(halo.get_width() * 1.07), int(halo.get_height() * 1.07)))
        halo.set_alpha(int(60 * ease))
        screen.blit(halo, (cx - halo.get_width() / 2, title_y + th / 2 - halo.get_height() / 2))
        screen.blit(warm, (cx - tw / 2 + 3, title_y + 4))
        screen.blit(title, (cx - tw / 2, title_y))

    # ---------------------------------------------------------------- пьедестал
    _victory_podium(screen, fonts, game, clamp((age - 0.5) / 0.7, 0, 1))

    # ---------------------------------------------------------------- строки результата
    place, kills, secs = game.result or (1, 0, 0)
    if age > 1.7:
        k = clamp((age - 1.7) / 0.6, 0, 1)
        line = f"{kills} убийств  ·  {int(secs // 60)}:{int(secs % 60):02d}  ·  1 из {len(game.players)}"
        sur = fonts.mid.render(line, True, (238, 244, 252))
        pad = 22
        pill = pygame.Surface((sur.get_width() + pad * 2, 44), pygame.SRCALPHA)
        pygame.draw.rect(pill, (10, 13, 22, int(190 * k)), (0, 0, pill.get_width(), 44),
                         border_radius=22)
        pygame.draw.rect(pill, (*VIC_GOLD, int(90 * k)), (0, 0, pill.get_width(), 44), 1,
                         border_radius=22)
        px_ = cx - pill.get_width() / 2
        py_ = 500 + int((1 - k) * 12)
        screen.blit(pill, (px_, py_))
        sur.set_alpha(int(255 * k))
        screen.blit(sur, (cx - sur.get_width() / 2, py_ + 10))

    # ---------------------------------------------------------------- таймер до статистики
    if age < VICTORY_BOOM_T:
        left = max(0.0, VICTORY_BOOM_T - age)
        k = clamp((age - 1.5) / 0.7, 0, 1)
        if k > 0:
            pw, ph = 420, 96
            panel = pygame.Surface((pw, ph), pygame.SRCALPHA)
            pygame.draw.rect(panel, (10, 13, 22, 210), (0, 0, pw, ph), border_radius=18)
            pygame.draw.rect(panel, (*VIC_GOLD, 90), (0, 0, pw, ph), 1, border_radius=18)
            label = fonts.tiny.render("СТАТИСТИКА ЧЕРЕЗ", True, (172, 184, 202))
            panel.blit(label, (pw / 2 - label.get_width() / 2, 12))
            num = fonts.title.render(f"{left:0.1f} c", True, VIC_WHITE)
            panel.blit(num, (pw / 2 - num.get_width() / 2, 28))
            bar = pygame.Rect(24, ph - 26, pw - 48, 7)
            pygame.draw.rect(panel, (26, 32, 44), bar, border_radius=4)
            done = bar.width * (1 - left / VICTORY_BOOM_T)
            pygame.draw.rect(panel, VIC_GOLD, (bar.x, bar.y, done, bar.height), border_radius=4)
            panel.set_alpha(int(255 * k))
            screen.blit(panel, (cx - pw / 2, HEIGHT - 156))
            hint = fonts.tiny.render("Enter — статистика сразу  ·  Esc — в меню", True, MUTED)
            hint.set_alpha(int(255 * k))
            screen.blit(hint, (cx - hint.get_width() / 2, HEIGHT - 46))


def draw_result(screen, fonts, game):
    """Экран итогов: пьедестал с местом, карточки статистики, рекорд и кнопки."""
    won = game.state == "won"
    if not won and getattr(game, "last_frame", None) is not None:
        ghost = game.last_frame.copy()
        ghost.set_alpha(60)
        screen.blit(ghost, (0, 0))
    overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    overlay.fill((5, 9, 16, 226))
    screen.blit(overlay, (0, 0))

    t = _victory_progress(game) if won else 0.0
    appear = clamp((t - VICTORY_BOOM_T) / 0.45, 0, 1) if won else 1.0
    ease = 1 - (1 - appear) ** 3
    dy = int((1 - ease) * 26)
    alpha = int(255 * ease)
    shown = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)

    place, kills, secs = game.result or (1, 0, 0)
    accent = GOLD if won else (255, 143, 155)

    # ---------------------------------------------------------- шапка
    head = fonts.big.render("ПОБЕДА!" if won else "Ты устранён", True, accent)
    head_y = 34 - dy
    shown.blit(head, (WIDTH / 2 - head.get_width() / 2, head_y))
    sub_txt = ("Ты последний выживший на острове." if won
               else f"Место {place} из {len(game.players)}")
    sub = fonts.mid.render(sub_txt, True, (208, 218, 232))
    shown.blit(sub, (WIDTH / 2 - sub.get_width() / 2, head_y + 66))

    # крупный бейдж места
    badge = pygame.Surface((150, 150), pygame.SRCALPHA)
    pygame.draw.circle(badge, (14, 20, 32, 235), (75, 75), 72)
    pygame.draw.circle(badge, (*accent, 210), (75, 75), 72, 3)
    pygame.draw.circle(badge, (*accent, 40), (75, 75), 62)
    num = fonts.title.render("#" + str(place), True, accent)
    big = pygame.transform.smoothscale(num, (int(num.get_width() * 1.3), int(num.get_height() * 1.3)))
    badge.blit(big, (75 - big.get_width() / 2, 52))
    lab = fonts.tiny.render("МЕСТО", True, MUTED)
    badge.blit(lab, (75 - lab.get_width() / 2, 96))
    shown.blit(badge, (WIDTH / 2 - 75, head_y + 100))

    # ---------------------------------------------------------- карточки
    acc = 100.0 * game.stats["hits"] / max(1, game.stats["shots"])
    stats = [
        (str(kills), "УБИЙСТВА", GOLD),
        (f"{int(secs // 60)}:{int(secs % 60):02d}", "ВРЕМЯ", WHITE),
        (str(int(game.xp_total)), "ОПЫТ", (150, 220, 255)),
        (f"{int(acc)}%", "ТОЧНОСТЬ", (150, 255, 180)),
        (str(int(game.stats["damage"])), "УРОН", (255, 170, 150)),
        (str(game.stats.get("built", 0)), "ПОСТРОЕК", (190, 200, 255)),
    ]
    cw, ch, gap = 168, 76, 14
    total = cw * 3 + gap * 2
    x0 = WIDTH / 2 - total / 2
    base_y = head_y + 266
    for i, (value, label, col) in enumerate(stats):
        col_i, row = i % 3, i // 3
        delay = clamp((appear - i * 0.05) / 0.6, 0, 1)
        off = int((1 - delay) * 22)
        x = x0 + col_i * (cw + gap)
        y = base_y + row * (ch + 10) + off
        box = pygame.Surface((cw, ch), pygame.SRCALPHA)
        pygame.draw.rect(box, (13, 19, 31, 220), (0, 0, cw, ch), border_radius=14)
        pygame.draw.rect(box, (*col, 24), (0, 0, cw, ch // 2), border_radius=14)
        pygame.draw.rect(box, (*col, 120), (0, 0, cw, ch), 2, border_radius=14)
        pygame.draw.line(box, (*col, 190), (14, 1), (cw - 14, 1), 2)
        shown.blit(box, (x, y))
        v = fonts.title.render(value, True, col)
        while v.get_width() > cw - 26 and v.get_height() > 16:
            v = pygame.transform.smoothscale(v, (int(v.get_width() * 0.9), int(v.get_height() * 0.9)))
        shown.blit(v, (x + cw / 2 - v.get_width() / 2, y + 9))
        lab = fonts.tiny.render(label, True, MUTED)
        shown.blit(lab, (x + cw / 2 - lab.get_width() / 2, y + ch - 22))
        shown.set_alpha(255)

    # ---------------------------------------------------------- рекорд
    mode_name = MODES.get(game.mode, MODES["solo"])["name"]
    mode_best = game.best_for_mode()
    new_rec = kills > 0 and kills >= mode_best
    prof = game.profile
    best_txt = (f"{mode_name} · рекорд {mode_best} убийств"
                + ("  ·  НОВЫЙ РЕКОРД!" if new_rec else ""))
    b = View._fit(fonts, best_txt, WIDTH - 200, GOLD if new_rec else (200, 214, 232))
    shown.blit(b, (WIDTH / 2 - b.get_width() / 2, base_y + 2 * (ch + 10) + 6))
    sub2 = fonts.tiny.render(
        f"матчей {prof.get('matches', 0)} · побед {prof.get('wins', 0)} · "
        f"убийств {prof.get('kills', 0)}", True, MUTED)
    shown.blit(sub2, (WIDTH / 2 - sub2.get_width() / 2, base_y + 2 * (ch + 10) + 30))

    # ---------------------------------------------------------- кнопки
    for rect, label, hot, col in ((result_buttons()[0], "ENTER — ЕЩЁ РАЗ", True, GOLD),
                                  (result_buttons()[1], "В МЕНЮ", False, (210, 220, 234))):
        txt = fonts.mid.render(label, True, (36, 26, 3) if hot else WHITE)
        card = pygame.Surface((rect.width, rect.height), pygame.SRCALPHA)
        if hot:
            pulse = 0.5 + 0.5 * math.sin((game.result_t or 0) * 3.0)
            pygame.draw.rect(card, (*[int(c * (0.86 + 0.14 * pulse)) for c in GOLD], 255),
                             (0, 0, rect.width, rect.height), border_radius=14)
            pygame.draw.rect(card, (255, 244, 214, 140), (2, 2, rect.width - 4, rect.height // 2),
                             border_radius=12)
        else:
            pygame.draw.rect(card, (18, 24, 36, 235), (0, 0, rect.width, rect.height), border_radius=14)
            pygame.draw.rect(card, (200, 214, 232, 130), (0, 0, rect.width, rect.height), 2,
                             border_radius=14)
        shown.blit(card, rect.topleft)
        shown.blit(txt, (rect.centerx - txt.get_width() / 2, rect.centery - txt.get_height() / 2))
    hint = fonts.tiny.render("Enter — ещё раз · Backspace — в меню · F11 — полный экран", True, MUTED)
    shown.blit(hint, (WIDTH / 2 - hint.get_width() / 2, result_buttons()[0].bottom + 18))

    if alpha < 255:
        shown.set_alpha(alpha)
    elif won and appear <= 0:
        return
    screen.blit(shown, (0, 0))


def result_buttons():
    """Две кнопки на экране результата: «ещё раз» и «в меню»."""
    h = 54
    play = pygame.Rect(WIDTH / 2 - 260, 528, 244, h)
    menu = pygame.Rect(WIDTH / 2 + 16, 528, 244, h)
    return (play, menu)


def result_hit(pos):
    """Что нажали на экране результата: "play", "menu" или None."""
    play, menu = result_buttons()
    if play.collidepoint(pos):
        return "play"
    if menu.collidepoint(pos):
        return "menu"
    return None


def self_xp_need(game, player):
    """Сколько опыта нужно до следующего уровня (та же формула, что в game.add_xp)."""
    return getattr(game, "XP_PER_LEVEL", 100) * max(1, player.level)


def pause_layout():
    """Геометрия паузы: статистика слева, звук и настройки справа, кнопки снизу."""
    card = pygame.Rect(90, 84, WIDTH - 180, HEIGHT - 168)
    left = pygame.Rect(card.x + 28, card.y + 92, 470, card.height - 190)
    right = pygame.Rect(left.right + 28, card.y + 92, card.right - left.right - 56, left.height)
    volume = pygame.Rect(right.x + 118, right.y + 54, right.width - 190, 16)
    buttons = {
        "resume": pygame.Rect(card.x + 28, card.bottom - 82, 236, 54),
        "menu": pygame.Rect(card.x + 28 + 252, card.bottom - 82, 200, 54),
        "quit": pygame.Rect(card.right - 28 - 200, card.bottom - 82, 200, 54),
    }
    toggles = {}
    labels = ("muted", "show_fps", "screen_shake", "aim_assist")
    for i, key in enumerate(labels):
        toggles[key] = pygame.Rect(right.x + 16 + (i % 2) * (right.width // 2),
                                   right.y + 100 + (i // 2) * 52, 52, 26)
    return dict(card=card, left=left, right=right, volume=volume, buttons=buttons, toggles=toggles)


def pause_hit(pos):
    """Что нажали на паузе: resume / menu / quit / volume / ключ настройки."""
    lay = pause_layout()
    for name, rect in lay["buttons"].items():
        if rect.collidepoint(pos):
            return name
    if lay["volume"].inflate(10, 22).collidepoint(pos):
        return "volume"
    for name, rect in lay["toggles"].items():
        if rect.inflate(140, 18).collidepoint(pos):
            return name
    return None


def pause_volume_at(x):
    lay = pause_layout()
    return clamp((x - lay["volume"].x) / max(1, lay["volume"].width), 0.0, 1.0)


def _pause_toggle(screen, rect, on, fonts, label, hint=""):
    col = GOLD if on else (104, 118, 138)
    pygame.draw.rect(screen, (18, 26, 38) if not on else (58, 45, 17), rect, border_radius=rect.height // 2)
    pygame.draw.rect(screen, col, rect, 2, border_radius=rect.height // 2)
    knob = 20
    kx = rect.right - knob - 3 if on else rect.left + 3
    pygame.draw.rect(screen, col, (kx, rect.y + 3, knob, rect.height - 6), border_radius=knob // 2)
    txt = fonts.small.render(label, True, (222, 232, 244) if on else (150, 164, 182))
    screen.blit(txt, (rect.right + 12, rect.centery - txt.get_height() / 2))
    if hint:
        h = fonts.tiny.render(hint, True, MUTED)
        screen.blit(h, (rect.right + 12, rect.centery + 8))


def draw_pause(screen, fonts, game=None, volume=0.7, dragging=False):
    """Пауза 2.0: стеклянная карточка, живая статистика, звук и настройки без выхода в меню."""
    # размытие заднего плана: уменьшение и мягкое растяжение = дешёвое стекло
    small = pygame.transform.smoothscale(screen, (WIDTH // 10, HEIGHT // 10))
    blurred = pygame.transform.smoothscale(small, (WIDTH, HEIGHT))
    screen.blit(blurred, (0, 0))
    overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    overlay.fill((4, 8, 15, 186))
    screen.blit(overlay, (0, 0))

    lay = pause_layout()
    card = lay["card"]
    _panel(screen, card, (12, 19, 30), alpha=232, stroke=(96, 116, 142), radius=24, width=2)
    # золотая линия-акцент сверху карточки
    accent = pygame.Surface((card.width - 60, 3), pygame.SRCALPHA)
    for i in range(accent.get_width()):
        a = int(200 * (1 - abs(i / accent.get_width() - 0.5) * 2) ** 1.5)
        pygame.draw.line(accent, (*GOLD, a), (i, 0), (i, 3))
    screen.blit(accent, (card.x + 30, card.y + 2))

    title = fonts.big.render("ПАУЗА", True, (255, 248, 228))
    screen.blit(title, (card.x + 30, card.y + 20))
    sub = fonts.small.render("матч остановлен · Enter — продолжить", True, (150, 166, 186))
    screen.blit(sub, (card.x + 34, card.y + 74))
    if game is not None and getattr(game, "player", None) is not None:
        team = fonts.small.render(
            f"{MODES.get(game.mode, MODES['solo'])['name']} · "
            f"{DIFF_META.get(game.difficulty, DIFF_META['normal'])['label']}",
            True, GOLD)
        screen.blit(team, (card.right - 30 - team.get_width(), card.y + 28))
        tsec = int(game.time)
        tm = fonts.tiny.render(f"{tsec // 60}:{tsec % 60:02d} в матче", True, (150, 166, 186))
        screen.blit(tm, (card.right - 30 - tm.get_width(), card.y + 56))

    # ---------------------------------------------------------- статистика
    left = lay["left"]
    _panel(screen, left, (16, 24, 38), alpha=170, stroke=(66, 84, 106), radius=18, width=1)
    head = fonts.small.render("ЭТОТ МАТЧ", True, GOLD)
    screen.blit(head, (left.x + 18, left.y + 14))
    if game is not None:
        p = game.player
        acc = 100.0 * game.stats["hits"] / max(1, game.stats["shots"])
        cells = [
            (str(game.kills), "УБИЙСТВА", GOLD),
            (f"#{game.alive_count}", "ЖИВЫХ", WHITE),
            (f"{int(acc)}%", "ТОЧНОСТЬ", (150, 255, 180)),
            (f"{int(p.hp) if p else 0}", "ЗДОРОВЬЕ", (255, 150, 150)),
            (f"{int(game.xp_total)}", "ОПЫТ", (150, 220, 255)),
            (f"{int(game.stats['damage'])}", "УРОН", (255, 190, 150)),
        ]
        cw, ch, gap = (left.width - 36 - 20) // 3, 74, 10
        for i, (value, label, col) in enumerate(cells):
            col_i, row = i % 3, i // 3
            x = left.x + 18 + col_i * (cw + gap)
            y = left.y + 48 + row * (ch + 12)
            box = pygame.Surface((cw, ch), pygame.SRCALPHA)
            pygame.draw.rect(box, (12, 18, 29, 210), (0, 0, cw, ch), border_radius=12)
            pygame.draw.rect(box, (*col, 28), (0, 0, cw, ch // 2), border_radius=12)
            pygame.draw.rect(box, (*col, 110), (0, 0, cw, ch), 1, border_radius=12)
            screen.blit(box, (x, y))
            v = fonts.title.render(value, True, col)
            while v.get_width() > cw - 16 and v.get_width() > 24:
                v = pygame.transform.smoothscale(v, (int(v.get_width() * 0.9), int(v.get_height() * 0.9)))
            screen.blit(v, (x + cw / 2 - v.get_width() / 2, y + 12))
            lab = fonts.tiny.render(label, True, MUTED)
            screen.blit(lab, (x + cw / 2 - lab.get_width() / 2, y + 52))
        # прогресс уровня
        lvl_y = left.bottom - 44
        if p:
            k = clamp(p.xp / max(1.0, self_xp_need(game, p)), 0, 1)
            screen.blit(fonts.tiny.render(f"УРОВЕНЬ {p.level}", True, (150, 220, 255)),
                        (left.x + 18, lvl_y - 4))
            bar = pygame.Rect(left.x + 118, lvl_y + 2, left.width - 150, 10)
            pygame.draw.rect(screen, (20, 28, 42), bar, border_radius=5)
            pygame.draw.rect(screen, (150, 220, 255), (bar.x, bar.y, bar.width * k, bar.height),
                             border_radius=5)

    # -------------------------------------------------------------- звук
    right = lay["right"]
    _panel(screen, right, (16, 24, 38), alpha=170, stroke=(66, 84, 106), radius=18, width=1)
    screen.blit(fonts.small.render("ЗВУК И УПРАВЛЕНИЕ", True, GOLD), (right.x + 18, right.y + 14))
    muted = bool(game.setting("muted")) if game is not None and hasattr(game, "setting") else False
    vol = lay["volume"]
    lab = fonts.small.render("Громкость", True, (216, 226, 240))
    screen.blit(lab, (right.x + 18, vol.centery - lab.get_height() / 2))
    pygame.draw.rect(screen, (20, 28, 42), (vol.x, vol.centery - 5, vol.width, 10), border_radius=5)
    filled = vol.width * (0.0 if muted else clamp(volume, 0, 1))
    pygame.draw.rect(screen, (255, 150, 146) if muted else GOLD,
                     (vol.x, vol.centery - 5, max(4, filled), 10), border_radius=5)
    if not muted:
        pygame.draw.circle(screen, WHITE, (int(vol.x + filled), vol.centery), 8 if not dragging else 10)
    pct = fonts.tiny.render("ТИХО" if muted else f"{int(volume * 100)}%", True,
                            (240, 150, 146) if muted else GOLD)
    screen.blit(pct, (vol.right + 10, vol.centery - pct.get_height() / 2))

    if game is not None and hasattr(game, "setting"):
        for key, label, hint in (("muted", "Без звука", "M"),
                                 ("show_fps", "Показывать fps", "F3"),
                                 ("screen_shake", "Тряска камеры", ""),
                                 ("aim_assist", "Помощь прицела", "")):
            rect = lay["toggles"][key]
            _pause_toggle(screen, rect, bool(game.setting(key, False)), fonts, label, hint)

    # ------------------------------------------------------- клавиши и статус
    ky = right.y + 214
    screen.blit(fonts.tiny.render("УПРАВЛЕНИЕ В БОЮ", True, (150, 166, 186)), (right.x + 18, ky))
    key_rows = (("WASD", "движение"), ("ЛКМ / ПКМ", "огонь / постройка"),
                ("B", "режим стройки"), ("1–3", "кирка и оружие"),
                ("G / H", "аптечка / щит"), ("Shift", "бег"), ("Space", "рывок"))
    for i, (k, what) in enumerate(key_rows):
        cx = right.x + 18 + (i % 2) * (right.width // 2)
        cy = ky + 22 + (i // 2) * 20
        screen.blit(fonts.tiny.render(k, True, GOLD), (cx, cy))
        screen.blit(fonts.tiny.render(what, True, (186, 200, 218)), (cx + 74, cy))
    if game is not None:
        st = game.storm
        p = game.player
        inzone = p is None or dist(p.x, p.y, st["x"], st["y"]) <= st["r"]
        danger = not inzone and st["dmg"] > 0
        if game.storm["dmg"] <= 0:
            status = "шторм ещё не начался"
        else:
            status = "в безопасной зоне" if inzone else "в шторме!"
        sline = f"Шторм: радиус {int(st['r'])} · {status}"
        sc = (255, 150, 146) if danger else (150, 255, 180)
        screen.blit(fonts.tiny.render(sline, True, sc),
                    (right.x + 18, right.bottom - 28))

    # ------------------------------------------------------------ кнопки
    def button(rect, text, hot=False, danger=False):
        if hot:
            _panel(screen, rect, (255, 209, 102), alpha=255, stroke=GOLD, radius=14, width=2)
            col = (40, 28, 4)
        elif danger:
            _panel(screen, rect, (34, 20, 24), alpha=235, stroke=(196, 96, 92), radius=14, width=2)
            col = (240, 160, 156)
        else:
            _panel(screen, rect, (22, 30, 44), alpha=235, stroke=(110, 130, 154), radius=14, width=2)
            col = (222, 232, 244)
        txt = fonts.mid.render(text, True, col)
        screen.blit(txt, (rect.centerx - txt.get_width() / 2, rect.centery - txt.get_height() / 2))

    button(lay["buttons"]["resume"], "ПРОДОЛЖИТЬ", hot=True)
    button(lay["buttons"]["menu"], "В МЕНЮ")
    button(lay["buttons"]["quit"], "ВЫЙТИ ИЗ ИГРЫ", danger=True)
    hint = fonts.tiny.render("Esc / Enter — продолжить · M — без звука · ← → — громкость", True, MUTED)
    screen.blit(hint, (card.x + 28, card.bottom - 112))


# Small helpers hung on Fonts for badge drawing
def _tiny_badge(self, surf, text, x, y, color):
    s = self.tiny.render(text, True, color)
    panel = pygame.Surface((s.get_width() + 12, s.get_height() + 4), pygame.SRCALPHA)
    pygame.draw.rect(panel, (10, 12, 20, 150), (0, 0, panel.get_width(), panel.get_height()), border_radius=4)
    pygame.draw.rect(panel, (*color, 90), (0, 0, panel.get_width(), panel.get_height()), 1, border_radius=4)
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

# --------------------------------------------------------------------------
# Графика следующего уровня: пост-обработка кадра
# Одинаково включается на всех платформах (настройка «качество» = низкое отключает),
# поэтому картинка на ПК, сайте и телефоне выглядит одинаково.
# --------------------------------------------------------------------------
_EDGE_MASK: dict = {}


def _edge_mask(size):
    """Маска краёв экрана: мягкая виньетка. Кэшируется по размеру кадра."""
    surf = _EDGE_MASK.get(size)
    if surf is not None:
        return surf
    w, h = size
    surf = pygame.Surface((w, h), pygame.SRCALPHA)
    steps = 46
    for i in range(steps):
        q = i / steps
        a = int(58 * (q ** 1.8))
        inset = int(i * min(w, h) * 0.008)
        pygame.draw.rect(surf, (4, 8, 14, a), (inset, inset, w - inset * 2, h - inset * 2),
                         max(2, int(min(w, h) * 0.011)))
    _EDGE_MASK[size] = surf
    return surf


def _grade_surface(size):
    """Цветокоррекция: тёплые света и холодные тени. Кэш по размеру кадра."""
    key = ("grade", size)
    surf = _EDGE_MASK.get(key)
    if surf is not None:
        return surf
    w, h = size
    surf = pygame.Surface((w, h), pygame.SRCALPHA)
    surf.fill((34, 20, 6, 7))           # едва заметная тёплая подмешка
    top = pygame.Surface((w, h // 3), pygame.SRCALPHA)
    for i in range(h // 3):
        a = int(12 * (1 - i / (h / 3)))
        pygame.draw.line(top, (86, 132, 210, a), (0, i), (w, i))
    surf.blit(top, (0, 0))
    bottom = pygame.Surface((w, h // 4), pygame.SRCALPHA)
    for i in range(h // 4):
        a = int(30 * (i / (h / 4)))
        pygame.draw.line(bottom, (10, 26, 18, a), (0, i), (w, i))
    surf.blit(bottom, (0, h - h // 4))
    _EDGE_MASK[key] = surf
    return surf


def _post_process(screen, game, strength=1.0):
    """Финальный проход кадра: свет сверху, прохладный низ и виньетка.

    Никакого «блума» по всему кадру: раньше он поднимал яркость земли и картинка
    выгорала. Свечение остаётся только у вспышек выстрелов и взрывов, их рисуют
    сами эффекты. strength = 0 полностью отключает слой (низкое качество).
    """
    if strength <= 0.02:
        return
    try:
        k = clamp(strength, 0.0, 1.0)
        overlay = _grade_surface(screen.get_size())
        overlay.set_alpha(int(255 * k))
        screen.blit(overlay, (0, 0))
        vig = _edge_mask(screen.get_size())
        vig.set_alpha(int(255 * k))
        screen.blit(vig, (0, 0))
        # шторм: фиолетовая дымка по краям
        s = getattr(game, "storm", None)
        if s and s.get("state") == "shrink":
            veil = pygame.Surface(screen.get_size(), pygame.SRCALPHA)
            veil.fill((116, 84, 210, int(18 * k)))
            screen.blit(veil, (0, 0))
    except Exception:
        pass

def _open_window(flags=0):
    """Окно без вертикальной синхронизации.

    Раньше окно открывалось с vsync (его включает pygame.SCALED), и какой бы
    лимит ни стоял в настройках — 60, 120 или «без лимита» — картинка всё
    равно выходила 60 кадров в секунду. Теперь частоту задаёт только
    ограничитель из настроек (clock.tick в run()).
    """
    try:
        return pygame.display.set_mode((WIDTH, HEIGHT), flags, vsync=0)
    except (TypeError, pygame.error):
        return pygame.display.set_mode((WIDTH, HEIGHT), flags)


def run(max_frames=None, deterministic_mouse=None, screenshot=None, demo=False):
    global _sfx, _view
    pygame.init()
    pygame.display.set_caption("ЭВРИКШОТ — 2D battle royale")
    screen = _open_window()
    try:
        pygame.display.set_icon(make_icon())
    except Exception:
        pass
    try:
        _sfx = Sfx()
    except Exception:
        _sfx = None

    game = Game(seed=7) if demo else Game()
    if not demo:
        # карта из профиля — та же, что выбрана в веб-версии
        game.set_map(game.setting("map", "green"))
    view = View(screen)
    view.bind(game)
    _view = view
    fullscreen = False
    cam = Camera()
    inp = Input()
    clock = pygame.time.Clock()
    fps = 60.0
    menu_tab = "play"          # вкладка меню: play / settings
    menu_drag = None           # какой ползунок в настройках тянем мышью
    pause_drag = None          # тянем ползунок громкости на паузе
    menu_flash, menu_flash_t = "", 0.0   # короткое подтверждение в настройках
    show_fps = bool(game.setting("show_fps", False))
    quality = game.setting("quality", "high")
    view.quality = quality
    view.detail = bool(game.setting("detail", True))
    volume = float(game.setting("volume", 0.7) or 0.7)
    muted = bool(game.setting("muted", False))
    if _sfx:
        _sfx.set_volume(volume)
        _sfx.set_muted(muted)
    frames = 0

    if demo:
        game.start()
        game.player.x -= 300
        cam.x, cam.y = game.player.x, game.player.y

    # вступление при запуске приложения: камера летит к сундуку
    intro_t = 0.0
    intro_active = not demo
    menu_fade = 1.0            # плавный переход заставки в меню
    running = True
    while running:
        # 0 = «без лимита». Раньше 0 превращался в 60 (или, из-за max(24, ...),
        # молча упирался в нижнюю границу), и вариант «БЕЗ ЛИМИТА» не работал.
        fps_cap = int(game.setting("fps_limit", 60) or 0)
        tick = 0 if fps_cap <= 0 else max(24, min(240, fps_cap))
        dt = min(clock.tick(tick) / 1000.0, 0.25)
        raw_dt = dt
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
            elif intro_active and event.type in (pygame.KEYDOWN, pygame.MOUSEBUTTONDOWN):
                # любая клавиша/клик листает заставку вперёд: это то же самое,
                # что «Пропустить» в веб-версии (в меню в итоге придём так же)
                start_now = event.type == pygame.KEYDOWN and event.key in (pygame.K_RETURN, pygame.K_KP_ENTER)
                intro_active = False
                if start_now and game.state == "menu":
                    game.reset()
                    view.bind(game)
                    game.start()
                    cam.x, cam.y = game.player.x, game.player.y
                    if _sfx:
                        _sfx.start_ambient()
                continue
            elif intro_active:
                continue
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_F11 and not demo:
                    fullscreen = not fullscreen
                    flags = pygame.SCALED | (pygame.FULLSCREEN if fullscreen else 0)
                    screen = _open_window(flags)
                    view.screen = screen
                    continue
                if event.key == pygame.K_ESCAPE:
                    if game.state == "playing":
                        game.paused = not game.paused
                    elif game.state == "menu" and menu_tab != "play":
                        menu_tab = "play"          # Esc из настроек — назад к режимам
                    else:
                        running = False
                elif event.key in (pygame.K_LEFTBRACKET, pygame.K_RIGHTBRACKET) and game.state != "menu":
                    volume = clamp(volume + (0.1 if event.key == pygame.K_RIGHTBRACKET else -0.1), 0.0, 1.0)
                    game.set_setting("volume", round(volume, 2))
                    muted = volume <= 0.001
                    game.set_setting("muted", muted)
                    if _sfx:
                        _sfx.set_volume(volume)
                        _sfx.set_muted(muted)
                elif event.key == pygame.K_BACKSPACE and (game.paused or game.state in ("won", "dead")):
                    game.paused = False
                    game.state = "menu"
                    menu_tab = "play"
                elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    if game.paused and game.state == "playing":
                        game.paused = False
                    elif game.state == "won" and (game.result_t or 0.0) < VICTORY_BOOM_T:
                        game.result_t = VICTORY_BOOM_T      # статистика сразу
                    elif game.state in ("menu", "won", "dead"):
                        game.reset()
                        view.bind(game)
                        game.start()
                        cam.x, cam.y = game.player.x, game.player.y
                        if _sfx:
                            _sfx.start_ambient()
                elif event.key == pygame.K_F3 and game.state != "menu":
                    show_fps = not show_fps
                    game.set_setting("show_fps", show_fps)
                elif event.key == pygame.K_m:
                    muted = not muted
                    game.set_setting("muted", muted)
                    if _sfx:
                        _sfx.set_muted(muted)
                        _sfx.set_volume(volume)
                elif game.state == "menu" and event.key == pygame.K_TAB:
                    menu_tab = "settings" if menu_tab == "play" else "play"
                    if _sfx:
                        _sfx.play("switch_gun")
                    continue
                elif game.state == "menu":
                    if menu_tab == "play" and event.key in (pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_4):
                        game.mode = MENU_MODE_KEYS[event.key - pygame.K_1]
                        game.save_best()
                    elif menu_tab == "play" and event.key in (pygame.K_F1, pygame.K_F2, pygame.K_F3):
                        game.difficulty = MENU_DIFF_KEYS[event.key - pygame.K_F1]
                        game.save_best()
                    elif menu_tab == "play" and event.key in (pygame.K_UP, pygame.K_DOWN):
                        step = 1 if event.key == pygame.K_DOWN else -1
                        idx = (MENU_MODE_KEYS.index(game.mode) + step) % len(MENU_MODE_KEYS)
                        game.mode = MENU_MODE_KEYS[idx]
                        game.save_best()
                    elif menu_tab == "play" and event.key in (pygame.K_LEFT, pygame.K_RIGHT):
                        step = 1 if event.key == pygame.K_RIGHT else -1
                        idx = (MENU_DIFF_KEYS.index(game.difficulty) + step) % len(MENU_DIFF_KEYS)
                        game.difficulty = MENU_DIFF_KEYS[idx]
                        game.save_best()
                    elif menu_tab == "settings" and event.key in (pygame.K_LEFT, pygame.K_RIGHT,
                                                                  pygame.K_MINUS, pygame.K_EQUALS,
                                                                  pygame.K_LEFTBRACKET, pygame.K_RIGHTBRACKET):
                        step = 1 if event.key in (pygame.K_RIGHT, pygame.K_EQUALS, pygame.K_RIGHTBRACKET) else -1
                        volume = clamp(volume + 0.05 * step, 0.0, 1.0)
                        game.set_setting("volume", round(volume, 2))
                        muted = volume <= 0.001
                        game.set_setting("muted", muted)
                        if _sfx:
                            _sfx.set_volume(volume)
                            _sfx.set_muted(muted)
                    if _sfx:
                        _sfx.play("click")
                    continue
                inp.take_press(event)
            elif event.type == pygame.MOUSEBUTTONDOWN:
                if game.state == "menu" and event.button == 1:
                    kind, key = menu_hit(*event.pos, tab=menu_tab) or (None, None)
                    if kind in ("mode", "diff", "map"):
                        if kind == "mode":
                            game.mode = key
                        elif kind == "diff":
                            game.difficulty = key
                        else:
                            game.set_map(key)
                            game.set_setting("map", key)
                        game.save_best()
                        if _sfx:
                            _sfx.play("switch_gun")
                        continue
                    if kind == "tab":
                        menu_tab = key
                        if _sfx:
                            _sfx.play("switch_gun")
                        continue
                    if kind in ("volume", "sensitivity"):
                        menu_drag = kind       # ползунок тянется движением мыши
                        if kind == "volume":
                            volume = clamp(_slider_value(kind, event.pos[0]), 0.0, 1.0)
                            game.set_setting("volume", round(volume, 2))
                            muted = volume <= 0.001
                            game.set_setting("muted", muted)
                            if _sfx:
                                _sfx.set_volume(volume)
                                _sfx.set_muted(muted)
                        else:
                            game.set_setting("sensitivity", round(_slider_value(kind, event.pos[0]), 2))
                        continue
                    if kind in ("muted", "aim_assist", "screen_shake", "show_fps",
                                "post_fx", "detail"):
                        val = not bool(game.setting(kind, DEFAULT_SETTINGS[kind]))
                        game.set_setting(kind, val)
                        if kind == "muted" and _sfx:
                            _sfx.set_muted(val)
                            _sfx.set_volume(volume)
                        if kind == "show_fps":
                            show_fps = val
                        if _sfx:
                            _sfx.play("switch_gun")
                        continue
                    if kind == "reset":
                        game.best = 0
                        game.profile.update(records={}, matches=0, wins=0, kills=0)
                        game.save_best()
                        menu_flash = "рекорды сброшены"
                        menu_flash_t = 2.5
                        if _sfx:
                            _sfx.play("break")
                        continue
                    if kind == "done":
                        menu_tab = "play"
                        continue
                    if kind == "quality":
                        game.set_setting("quality", key)
                        quality = key
                        if _sfx:
                            _sfx.play("switch_gun")
                        continue
                    if kind == "fps":
                        cap = int(key)
                        game.set_setting("fps_limit", cap)
                        if _sfx:
                            _sfx.play("switch_gun")
                        continue
                    if kind == "play":
                        game.reset()
                        view.bind(game)
                        game.start()
                        cam.x, cam.y = game.player.x, game.player.y
                        if _sfx:
                            _sfx.start_ambient()
                        continue
                elif game.state == "playing" and game.paused and event.button == 1:
                    what = pause_hit(event.pos)
                    if what == "resume":
                        game.paused = False
                        if _sfx:
                            _sfx.play("click")
                    elif what == "menu":
                        game.paused = False
                        game.state = "menu"
                        menu_tab = "play"
                        if _sfx:
                            _sfx.play("back")
                    elif what == "quit":
                        running = False
                    elif what == "volume":
                        pause_drag = "volume"
                        volume = pause_volume_at(event.pos[0])
                        game.set_setting("volume", round(volume, 2))
                        muted = volume <= 0.001
                        game.set_setting("muted", muted)
                        if _sfx:
                            _sfx.set_volume(volume)
                            _sfx.set_muted(muted)
                    elif what in ("muted", "show_fps", "screen_shake", "aim_assist"):
                        val = not bool(game.setting(what, DEFAULT_SETTINGS[what]))
                        game.set_setting(what, val)
                        if what == "muted" and _sfx:
                            _sfx.set_muted(val)
                        if what == "show_fps":
                            show_fps = val
                        if _sfx:
                            _sfx.play("toggle")
                    continue
                elif game.state in ("won", "dead") and event.button == 1:
                    if game.state == "won" and (game.result_t or 0.0) < VICTORY_BOOM_T:
                        game.result_t = VICTORY_BOOM_T
                        continue
                    what = result_hit(event.pos)
                    if what:
                        if what == "menu":
                            game.paused = False
                            game.state = "menu"
                        else:
                            game.reset()
                            view.bind(game)
                            game.start()
                            cam.x, cam.y = game.player.x, game.player.y
                            if _sfx:
                                _sfx.start_ambient()
                        continue
                elif game.state == "playing" and not game.paused and event.button == 1:
                    hit = View.hotbar_hit(event.pos)
                    if hit:
                        _apply_hotbar_click(game, hit)
                        if _sfx:
                            _sfx.play("switch_gun")
                        continue
                inp.take_press(event)
            elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
                menu_drag = None
                pause_drag = None
            elif event.type == pygame.MOUSEMOTION and pause_drag and game.paused:
                volume = clamp(pause_volume_at(event.pos[0]), 0.0, 1.0)
                game.set_setting("volume", round(volume, 2))
                muted = volume <= 0.001
                game.set_setting("muted", muted)
                if _sfx:
                    _sfx.set_volume(volume)
                    _sfx.set_muted(muted)
                continue
            elif event.type == pygame.MOUSEMOTION and menu_drag and game.state == "menu":
                if menu_drag == "volume":
                    volume = clamp(_slider_value("volume", event.pos[0]), 0.0, 1.0)
                    game.set_setting("volume", round(volume, 2))
                    muted = volume <= 0.001
                    game.set_setting("muted", muted)
                    if _sfx:
                        _sfx.set_volume(volume)
                        _sfx.set_muted(muted)
                else:
                    game.set_setting("sensitivity", round(_slider_value("sensitivity", event.pos[0]), 2))
                continue
            elif event.type == pygame.MOUSEWHEEL:
                if game.state == "playing" and not game.paused and game.player:
                    p = game.player
                    idx = 0 if p.picking == "weapon" and p.slot == 0 else 1
                    if event.y > 0:
                        idx = (idx - 1) % 2
                    elif event.y < 0:
                        idx = (idx + 1) % 2
                    if p.weapons[idx] is not None:
                        p.picking = "weapon"
                        p.build_mode = False
                        p.slot = idx
                        p.reloading = False
                        if _sfx:
                            _sfx.play("switch_gun")

        if deterministic_mouse is not None:
            mouse_screen = deterministic_mouse
        else:
            mouse_screen = pygame.mouse.get_pos()
        mouse_world = (mouse_screen[0] - WIDTH / 2 + cam.x, mouse_screen[1] - HEIGHT / 2 + cam.y)

        if game.state in ("won", "dead"):
            # экран победы/итогов анимируется реальным временем кадра:
            # игровой dt здесь обнулён, поэтому таймеру нужен raw_dt
            game.update_result_clock(raw_dt)
            game.update_particles(raw_dt)     # взрыв и гильзы догорают, а не застывают
        if game.state == "playing" and not game.paused:
            inp.read(game, mouse_world)
            state = inp.__dict__
            state["cursor_world"] = mouse_world
            game.update(dt, state)
            inp.consume()
            if game.player:
                cam.follow(game.player, dt, game.shake)

        if intro_active:
            intro_t += raw_dt
            if draw_intro(screen, view.fonts, intro_t):
                # после вспышки картинка уже тёмная — меню проявляется из темноты,
                # поэтому финальный кадр заставки плавно «протравливается» в меню
                menu_fade = 1.0
                intro_active = False
        elif game.state == "menu":
            draw_menu(screen, view.fonts, game.best, time.time() * 0.5, game.difficulty, game.mode,
                      settings={**game.profile.get("settings", {}), "map": game.map_id, "game": game,
                                "flash": menu_flash if menu_flash_t > 0 else ""}, tab=menu_tab)
            menu_flash_t = max(0.0, menu_flash_t - raw_dt)
            if menu_fade > 0:
                menu_fade = max(0.0, menu_fade - raw_dt / MENU_FADE_S)
                if menu_fade > 0:
                    veil = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
                    veil.fill((5, 8, 15, int(255 * menu_fade)))
                    screen.blit(veil, (0, 0))
        else:
            view.quality = game.setting("quality", "high")
            view.hide_hud = game.state in ("won", "dead")
            view.draw(game, cam, mouse_screen)
            if game.paused:
                draw_pause(screen, view.fonts, game, volume, dragging=pause_drag == "volume")
            elif game.state == "won":
                if (game.result_t or 0.0) < VICTORY_BOOM_T:
                    draw_victory_banner(screen, view.fonts, game)
                else:
                    draw_result(screen, view.fonts, game)
            elif game.state == "dead":
                draw_result(screen, view.fonts, game)
            # пост-обработка: одинаковая картинка на всех платформах
            if game.state == "playing" and not game.paused:
                if game.setting("post_fx", True):
                    _post_process(screen, game, {"low": 0.0, "medium": 0.55}.get(view.quality, 1.0))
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
        game.set_setting("volume", round(volume, 2))
        game.save_best()
    except Exception:
        pass
    pygame.quit()
    return game


def _report_crash(exc: BaseException) -> None:
    """Показывает человеку текст ошибки вместо молчаливого закрытия игры.

    Регресс 2.3.1: на зимних картах падал рендер земли, игра просто исчезала,
    а текст ошибки был виден только в консоли у тех, кто её запускал.
    """
    import traceback
    text = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
    try:
        print(text, file=sys.stderr)
    except Exception:
        pass
    # журнал рядом с сохранением: игрок сможет прислать этот файл
    try:
        os.makedirs(os.path.dirname(Game.save_path()), exist_ok=True)
        with open(os.path.join(os.path.dirname(Game.save_path()), "crash.txt"), "w", encoding="utf-8") as f:
            f.write(text)
    except Exception:
        pass
    try:
        screen = pygame.display.get_surface() or pygame.display.set_mode((WIDTH, HEIGHT))
        fonts = Fonts()
        screen.fill((12, 18, 28))
        title = "ЧТО-ТО СЛОМАЛОСЬ — ИГРА ОСТАНОВЛЕНА"
        msg = [ln.strip() for ln in text.strip().splitlines() if ln.strip()]
        lines = ["Игра остановилась из-за ошибки. Текст ниже можно прислать разработчику.",
                 "", *msg[-6:], "", "Журнал сохранён рядом с сохранением игры: crash.txt",
                 "", "Нажмите любую клавишу или Esc, чтобы выйти."]
        y = 70
        screen.blit(fonts.title.render(title, True, (255, 176, 176)), (60, y))
        y += 62
        for ln in lines:
            for chunk in [ln[i:i + 74] for i in range(0, max(1, len(ln)), 74)] or [""]:
                screen.blit(fonts.mid.render(chunk, True, (214, 226, 240)), (60, y))
                y += 30
        pygame.display.flip()
        pygame.event.clear()
        waited = 0
        while waited < 30000:
            waited += pygame.time.wait(120)
            for event in pygame.event.get():
                if event.type in (pygame.KEYDOWN, pygame.MOUSEBUTTONDOWN, pygame.QUIT):
                    waited = 30000
    except Exception:
        pass


if __name__ == "__main__":
    try:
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
    except Exception as exc:      # noqa: BLE001 — любая ошибка должна быть видна игроку
        _report_crash(exc)
        raise


