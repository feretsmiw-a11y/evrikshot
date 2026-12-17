"""Пиксельное главное меню 2.7.0 для настольной (pygame) версии.

Это перенос веб-меню из `src/pixelbg.js` + `src/menu.js` + блока «ПИКСЕЛЬНОЕ
МЕНЮ» в `style.css` один-в-один: та же ночная сцена (луна, звёзды, облака,
горы, ели, трава, камни, сторожевая башня с флагом), те же карточки режимов,
сложности и карт, те же бейджи, панель клавиш и большая зелёная кнопка
«ИГРАТЬ». Никаких скруглённых «стеклянных» панелей: прямые углы, двойные
рамки, объёмные тени, шрифт Handjet.

Модуль самодостаточен: берёт геометрию из game.menu_layout() и
game.settings_rows(), а свои кисти, шрифты и сцену держит здесь.
"""

from __future__ import annotations

import math
import os
import sys
import time

import pygame

# --------------------------------------------------------------------------
# Палитра 2.7.0 — те же hex-цвета, что --px-* в style.css
# --------------------------------------------------------------------------
INK = (7, 12, 24)
NIGHT = (13, 21, 48)
NIGHT_2 = (19, 31, 61)
PANEL = (22, 34, 74)
PANEL_2 = (27, 43, 88)
LINE = (43, 66, 120)
LINE_HI = (74, 107, 168)
SKY = (127, 212, 255)
BLUE = (56, 189, 248)
GOLD = (255, 209, 102)
GOLD_2 = (240, 169, 46)
GOLD_DARK = (122, 78, 8)
PINK = (255, 107, 157)
GREEN = (74, 222, 128)
GREEN_2 = (34, 162, 78)
GREEN_HI = (185, 255, 210)
TEXT = (232, 241, 255)
MUTED = (147, 168, 201)
KBD_BG = (42, 63, 107)
KBD_BG_2 = (27, 43, 77)
KBD_LINE = (68, 96, 143)
TAG_INK = (6, 17, 31)

# Палитра сцены — как PALETTE в src/pixelbg.js
SC = dict(
    skyTop=(10, 16, 36), skyMid=(17, 26, 51), skyLow=(27, 41, 80), horizon=(36, 58, 99),
    moon=(255, 239, 192), moonCore=(255, 249, 226), moonShade=(233, 215, 155),
    star=(223, 233, 255), starWarm=(255, 233, 181),
    cloud=(38, 55, 92), cloudLit=(51, 74, 117),
    mountain=(27, 39, 68), mountainLit=(39, 57, 94),
    tree=(16, 28, 49), treeLit=(26, 46, 74), trunk=(42, 36, 24),
    ground=(22, 32, 58), groundLit=(31, 45, 77),
    grass=(47, 92, 74), grassLit=(63, 122, 94),
    rock=(38, 50, 78), rockLit=(52, 66, 95),
    tower=(58, 47, 78), towerLit=(85, 69, 110), towerDark=(36, 28, 51),
    flag=(255, 107, 157), flagLight=(255, 168, 198), window=(255, 209, 102),
)

# Сцена 480×270 — та же, что в вебе
SCENE_W, SCENE_H = 480, 270
GROUND = 214


# --------------------------------------------------------------------------
# Пиксельные иконки (PIXEL_ICONS из src/menu.js)
# --------------------------------------------------------------------------
ICONS = {
    "player": [
        "....##....", "...####...", "...####...", "..######..", ".########.",
        ".#.####.#.", "...####...", "..######..", "..##..##..", "..##..##..",
        "..##..##..", ".####..##.",
    ],
    "bolt": [
        ".....###..", "....###...", "...###....", "..###.....", ".#######..",
        "...###....", "..###.....", ".###......", "###.......", "##........",
        "#.........", "..........",
    ],
    "cube": [
        "....####....", "...######...", "..########..", ".##########.", "############",
        "###..###..##", "###..###..##", "############", "###..###..##", "###..###..##",
        "############", ".##########.",
    ],
    "target": [
        "...####...", "..#....#..", ".#..##..#.", "#...##...#", "#..####..#",
        "#..####..#", "#...##...#", ".#..##..#.", "..#....#..", "...####...",
    ],
    "leaf": [
        ".......##.", ".....####.", "...#####..", "..#####...", ".####.....",
        ".###..##..", "###...##..", "##...##...", "#...##....", "...##.....",
        "..#.......", "..........",
    ],
    "shield": [
        ".########.", ".#......#.", ".#.####.#.", ".#.#..#.#.", ".#.#..#.#.",
        ".#.####.#.", ".#......#.", "..#....#..", "..#....#..", "...####...",
        "....##....", "..........",
    ],
    "fire": [
        "....##....", "...####...", "...####...", "..######..", "..##..##..",
        ".###..###.", ".########.", ".########.", "..######..", "...####...",
        "..........", "..........",
    ],
    "sun": [
        "....##....", ".#..##..#.", "..######..", "..######..", "###.##.###",
        "..........", "###.##.###", "..######..", "..######..", ".#..##..#.",
        "....##....", "..........",
    ],
    "snow": [
        "....##....", ".#..##..#.", "..#.##.#..", "...####...", "##########",
        "...####...", "..#.##.#..", ".#..##..#.", "....##....", "..........",
        "..........", "..........",
    ],
    "moon": [
        "...####...", "..###.....", ".###......", "###.......", "###.......",
        "###.......", "###.......", ".###......", "..###.....", "...####...",
        "..........", "..........",
    ],
}

# Прямоугольники иконок рисуются один раз и кэшируются по (имя, цвет, размер)
_ICON_CACHE: dict = {}


def pixel_icon(name: str, color, size: int) -> pygame.Surface:
    """SVG-иконка из веба как поверхность: квадрат на клетку сетки."""
    key = (name, tuple(color), int(size))
    surf = _ICON_CACHE.get(key)
    if surf is not None:
        return surf
    rows = ICONS.get(name) or ICONS["player"]
    cols = max(len(r) for r in rows)
    cell = max(1, int(size // max(cols, len(rows))))
    w, h = cols * cell, len(rows) * cell
    surf = pygame.Surface((w, h), pygame.SRCALPHA)
    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            if ch != "." and ch != " ":
                surf.fill((*color, 255), (x * cell, y * cell, cell, cell))
    _ICON_CACHE[key] = surf
    return surf


# --------------------------------------------------------------------------
# Шрифты: Handjet (кириллица + латиница), fallback на системный
# --------------------------------------------------------------------------
_FONT_FILES = {}
_FONT_CACHE: dict = {}


def _find_fonts_dir() -> str | None:
    here = os.path.dirname(os.path.abspath(__file__))
    bundle = getattr(sys, "_MEIPASS", None)
    roots = [os.path.join(here, ".."), here, os.getcwd()]
    if bundle:
        roots += [bundle, os.path.join(bundle, "fonts")]
    for root in roots:
        for name in ("fonts", "."):
            path = os.path.normpath(os.path.join(root, name, "handjet-700.ttf"))
            if os.path.isfile(path):
                return os.path.dirname(path)
    return None


def _load_font(weight: int, size: int) -> pygame.font.Font:
    key = (weight, size)
    f = _FONT_CACHE.get(key)
    if f is not None:
        return f
    if not _FONT_FILES:
        d = _find_fonts_dir()
        if d:
            for w in (500, 700):
                p = os.path.join(d, f"handjet-{w}.ttf")
                if os.path.isfile(p):
                    _FONT_FILES[w] = p
    path = _FONT_FILES.get(weight) or _FONT_FILES.get(700) or _FONT_FILES.get(500)
    try:
        f = pygame.font.Font(path, size) if path else pygame.font.SysFont("dejavusans", size, bold=weight >= 700)
    except Exception:
        f = pygame.font.SysFont("dejavusans", size, bold=weight >= 700)
    _FONT_CACHE[key] = f
    return f


def font(size: int, weight: int = 700) -> pygame.font.Font:
    return _load_font(weight, max(8, int(round(size))))


# --------------------------------------------------------------------------
# Примитивы: прямоугольник без скругления, пиксельная рамка, тень
# --------------------------------------------------------------------------
def _rect(surf, color, rect, alpha: int = 255):
    x, y, w, h = (int(round(v)) for v in rect)
    if w <= 0 or h <= 0:
        return
    if alpha >= 255:
        surf.fill((*color[:3], 255), (x, y, w, h))
    else:
        box = pygame.Surface((w, h), pygame.SRCALPHA)
        box.fill((*color[:3], int(alpha)))
        surf.blit(box, (x, y))


def _frame(surf, rect, color, width: int = 2):
    x, y, w, h = (int(round(v)) for v in rect)
    if w <= 0 or h <= 0:
        return
    col = (*color[:3], 255)
    surf.fill(col, (x, y, w, width))
    surf.fill(col, (x, y + h - width, w, width))
    surf.fill(col, (x, y, width, h))
    surf.fill(col, (x + w - width, y, width, h))


def _shadow(surf, rect, offset: int = 4, alpha: int = 170):
    x, y, w, h = (int(round(v)) for v in rect)
    _rect(surf, (4, 8, 18), (x + offset, y + offset, w, h), alpha)


def _blit_text(surf, text: str, size: int, color, pos, weight: int = 700, shadow=None, anchor="tl"):
    """Текст с пиксельной тенью; pos — точка привязки (anchor), выравнивание по
    видимым глифам, а не по строке шрифта: так надписи не «плывут» в панелях."""
    f = font(size, weight)
    img = f.render(text, True, (*color[:3],))
    bb = img.get_bounding_rect()
    x, y = pos
    if anchor == "tr":
        x -= bb.width
    elif anchor == "tc":
        x -= bb.width // 2
    elif anchor in ("ml", "mc", "mr"):
        y -= bb.height // 2
        if anchor == "mc":
            x -= bb.width // 2
        elif anchor == "mr":
            x -= bb.width
    if anchor == "br":
        x -= bb.width
        y -= bb.height
    elif anchor == "bc":
        x -= bb.width // 2
        y -= bb.height
    dx, dy = int(round(x - bb.x)), int(round(y - bb.y))
    if shadow is not None:
        sh = f.render(text, True, (*shadow[:3],))
        surf.blit(sh, (dx + 2, dy + 2))
    surf.blit(img, (dx, dy))
    return bb.width, bb.height


def _text_size(text: str, size: int, weight: int = 700):
    """Ширина и высота видимой части текста (по bbox глифов, без «воздуха»)."""
    img = font(size, weight).render(text, True, (255, 255, 255))
    bb = img.get_bounding_rect()
    return bb.width, bb.height


def _wrap_lines(text: str, max_w: int, size: int, weight: int = 500) -> list[str]:
    words = text.split()
    lines, cur = [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if _text_size(trial, size, weight)[0] <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


# --------------------------------------------------------------------------
# Сцена: ночная локация 480×270 (порт src/pixelbg.js)
# --------------------------------------------------------------------------
def _rng(seed: int):
    """Тот же xorshift32, что rand() в pixelbg.js — сцена совпадает посимвольно."""
    state = seed & 0xFFFFFFFF

    def nxt():
        nonlocal state
        state ^= (state << 13) & 0xFFFFFFFF
        state ^= state >> 17
        state ^= (state << 5) & 0xFFFFFFFF
        state &= 0xFFFFFFFF
        return state / 4294967296.0

    return nxt


class PixelScene:
    """Ночная пиксельная сцена за меню. Анимация — только прямоугольники."""

    def __init__(self):
        self._base = None
        self._moon = None
        self.stars = self._make_stars()
        self.clouds = self._make_clouds()
        self.grass = self._make_grass()
        self.motes = self._make_motes()
        self.t = 0.0
        self.flag = None
        self._scaled = None
        self._scaled_t = -999.0

    # --- данные сцены ---
    @staticmethod
    def _make_stars():
        rnd = _rng(0x9E3779B9)
        out = []
        for _ in range(150):
            x = int(rnd() * SCENE_W)
            y = int(rnd() * (GROUND - 96))
            if y > 110 and rnd() < 0.55:
                continue
            out.append(dict(x=x, y=y, size=2 if rnd() < 0.16 else 1, warm=rnd() < 0.2,
                            phase=rnd() * math.pi * 2, speed=0.8 + rnd() * 1.8))
        return out

    @staticmethod
    def _make_clouds():
        rnd = _rng(0x2545F491)
        out = []
        for _ in range(7):
            blocks = []
            n = 3 + int(rnd() * 4)
            width = 18 + int(rnd() * 30)
            for b in range(n):
                w = max(8, round(width * (1 - b * 0.14)))
                blocks.append((5 if b % 2 else 0, -b * 7, w, 7 if b == 0 else 6))
            out.append(dict(x=rnd() * SCENE_W, y=26 + int(rnd() * 84),
                            speed=1.6 + rnd() * 4.2, blocks=blocks, lit=rnd() < 0.4))
        return out

    @staticmethod
    def _make_grass():
        rnd = _rng(0xC2B2AE35)
        out = []
        for _ in range(130):
            front = rnd() < 0.45
            out.append(dict(
                x=int(rnd() * SCENE_W),
                base=SCENE_H - 2 - int(rnd() * 10) if front else GROUND + 6 + int(rnd() * 34),
                h=6 + int(rnd() * 8) if front else 3 + int(rnd() * 5),
                phase=rnd() * math.pi * 2, speed=0.6 + rnd() * 0.9, front=front))
        return out

    @staticmethod
    def _make_motes():
        rnd = _rng(0x27D4EB2F)
        out = []
        for _ in range(26):
            out.append(dict(x=int(rnd() * SCENE_W), y=GROUND - int(rnd() * 120),
                            vy=2 + rnd() * 6, drift=0.4 + rnd() * 0.9,
                            phase=rnd() * math.pi * 2, warm=rnd() < 0.5,
                            size=2 if rnd() < 0.25 else 1))
        return out

    def _halo(self, alpha: int):
        """Ступенчатое свечение луны: кэшируется по альфе (их десяток на цикл)."""
        if not hasattr(self, "_halo_cache"):
            self._halo_cache = {}
        img = self._halo_cache.get(alpha)
        if img is not None:
            return img
        R = 30 + 5 * 7
        img = pygame.Surface((R * 2, R * 2), pygame.SRCALPHA)
        for i in range(5, 0, -1):
            r = 30 + i * 7
            box = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
            box.fill((255, 239, 192, alpha))
            mask = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
            for dy in range(-r, r + 1):
                half = int(math.sqrt(max(0, r * r - dy * dy)))
                mask.fill((255, 255, 255, 255), (r - half, dy + r, half * 2, 1))
            box.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
            img.blit(box, (R - r, R - r))
        self._halo_cache[alpha] = img
        return img

    # --- статичные слои ---
    def _build_moon(self):
        R = 30
        size = R * 2 + 4
        buf = pygame.Surface((size, size), pygame.SRCALPHA)
        cx = cy = size // 2

        def px(color, x, y, w=1, h=1):
            buf.fill((*color, 255), (int(x), int(y), int(w), int(h)))

        for dy in range(-R, R + 1):
            half = int(math.sqrt(R * R - dy * dy))
            px(SC["moon"], cx - half, cy + dy, half * 2, 1)
        for dy in range(-R, 0):
            half = int(math.sqrt(R * R - dy * dy))
            px(SC["moonCore"], cx - half + 3, cy + dy, max(0, half - 3), 1)
        for dy in range(4, R + 1):
            half = int(math.sqrt(R * R - dy * dy))
            px(SC["moonShade"], cx + int(half * 0.3), cy + dy, int(half * 0.7), 1)
        for ox, oy, r in ((-11, -9, 3), (9, 4, 4), (-4, 14, 2)):
            px(SC["moonShade"], cx + ox, cy + oy, r, r)
        self._moon = (buf, 372 - cx, 74 - cy)

    def _draw_tree(self, surf, x, base_y, height, lit):
        surf.fill((*SC["trunk"], 255), (x, base_y - 2, 2, 3))
        rows = max(4, round(height / 3))
        for r in range(rows):
            t = r / rows
            w = max(1, round((1 - t) * height * 0.42))
            y = base_y - 2 - r * 3
            surf.fill((*SC["tree"], 255), (x + 1 - w, y - 3, w * 2, 3))
            if lit:
                surf.fill((*SC["treeLit"], 255), (x + 1 - w, y - 3, max(1, round(w * 0.5)), 1))
        surf.fill((*(SC["treeLit"] if lit else SC["tree"]), 255), (x + 1, base_y - 5 - rows * 3, 1, 3))

    def _draw_tower(self, surf, x, base_y):
        h, w = 44, 18
        surf.fill((*SC["towerDark"], 255), (x - 1, base_y - h, 3, h))
        surf.fill((*SC["towerDark"], 255), (x + w - 2, base_y - h, 3, h))
        for y in range(base_y - h + 6, base_y, 9):
            surf.fill((*SC["tower"], 255), (x, y, w, 2))
        surf.fill((*SC["towerLit"], 255), (x - 3, base_y - h - 4, w + 6, 5))
        surf.fill((*SC["towerDark"], 255), (x - 3, base_y - h - 1, w + 6, 2))
        surf.fill((*SC["window"], 255), (x + w // 2 - 1, base_y - h + 14, 3, 3))
        surf.fill((*SC["towerDark"], 255), (x + w // 2, base_y - h - 16, 1, 13))
        self.flag = (x + w // 2 + 1, base_y - h - 16)

    def build_base(self):
        buf = pygame.Surface((SCENE_W, SCENE_H))
        bands = [(0, 44, SC["skyTop"]), (44, 96, SC["skyMid"]), (96, 150, SC["skyLow"]),
                 (150, GROUND, SC["horizon"])]
        for y, y2, col in bands:
            buf.fill((*col, 255), (0, y, SCENE_W, y2 - y))
        # дизеринг
        for y in range(0, GROUND, 2):
            band = int((y / GROUND) * 4)
            if (y + band) % 6 == 0:
                _rect(buf, (255, 255, 255), (0, y, SCENE_W, 1), 6)
        # звёзды
        for s in self.stars:
            col = SC["starWarm"] if s["warm"] else SC["star"]
            buf.fill((*col, 255), (s["x"], s["y"], s["size"], s["size"]))
        # горы: ступенчатые треугольники
        ridges = [
            (168, [(30, 70), (110, 44), (190, 78), (268, 52), (350, 86), (430, 58), (480, 74)], SC["mountain"]),
            (190, [(0, 60), (70, 40), (150, 66), (230, 44), (310, 70), (390, 48), (480, 66)], SC["mountainLit"]),
        ]
        for base, peaks, col in ridges:
            for i in range(len(peaks) - 1):
                x0, y0 = peaks[i]
                x1, y1 = peaks[i + 1]
                steps = max(1, x1 - x0)
                for s in range(steps):
                    t = s / steps
                    yt = round(y0 + (y1 - y0) * t)
                    buf.fill((*col, 255), (x0 + s, yt, 1, base - yt))
                if i % 2 == 0:
                    _rect(buf, (220, 235, 255), (x0 + 2, min(y0, y1) + 1, 3, 4), 72)
        # лес
        rnd = _rng(0x1B873593)
        for _ in range(46):
            x = int(rnd() * SCENE_W)
            tall = 16 + int(rnd() * 22)
            self._draw_tree(buf, x, GROUND - 4 - int(rnd() * 8), tall, rnd() < 0.4)
        # земля и ближний склон
        buf.fill((*SC["ground"], 255), (0, GROUND, SCENE_W, SCENE_H - GROUND))
        for x in range(0, SCENE_W, 2):
            h = 2 + round(math.sin(x * 0.09) * 1.6 + math.sin(x * 0.031) * 1.2)
            buf.fill((*SC["groundLit"], 255), (x, GROUND, 2, max(1, h)))
        self._draw_tower(buf, 92, GROUND + 2)
        # камни
        rnd = _rng(0x85EBCA6B)
        for _ in range(16):
            x = int(rnd() * SCENE_W)
            y = GROUND + 8 + int(rnd() * (SCENE_H - GROUND - 12))
            w = 6 + int(rnd() * 12)
            h = 3 + int(rnd() * 5)
            buf.fill((*SC["rock"], 255), (x, y, w, h))
            buf.fill((*SC["rockLit"], 255), (x, y, w, 1))
            buf.fill((*SC["rockLit"], 255), (x + 1, y + 1, max(1, w // 2), 1))
        # виньетка: 26 ступеней по краям, каждая ступень — один прямоугольник
        for i in range(26):
            a = int(255 * (0.5 - i * 0.018))
            _rect(buf, (4, 7, 15), (0, i, SCENE_W, 1), a)
            _rect(buf, (4, 7, 15), (0, SCENE_H - 1 - i, SCENE_W, 1), a)
        for i in range(26):
            a = int(255 * (0.5 - i * 0.018))
            _rect(buf, (4, 7, 15), (i, 0, 1, SCENE_H), a)
            _rect(buf, (4, 7, 15), (SCENE_W - 1 - i, 0, 1, SCENE_H), a)
        self._base = buf
        if self._moon is None:
            self._build_moon()

    # --- кадр ---
    def draw(self, target: pygame.Surface, t: float):
        """Рисует сцену в target (размер экрана), анимированной к t секунд."""
        prev_t = self.t
        self.t = t
        if self._base is None:
            self.build_base()
        surf = pygame.Surface((SCENE_W, SCENE_H))
        surf.blit(self._base, (0, 0))

        # мерцание звёзд
        for s in self.stars:
            k = 0.5 + 0.5 * math.sin(t * s["speed"] + s["phase"])
            if k < 0.45:
                continue
            a = int(255 * min(1.0, (k - 0.45) * 1.5))
            col = SC["starWarm"] if s["warm"] else SC["star"]
            _rect(surf, col, (s["x"], s["y"], s["size"], s["size"]), a)
            if k > 0.92 and s["size"] == 1:
                _rect(surf, col, (s["x"] - 1, s["y"], 1, 1), a)
                _rect(surf, col, (s["x"] + 1, s["y"], 1, 1), a)
                _rect(surf, col, (s["x"], s["y"] - 1, 1, 1), a)
                _rect(surf, col, (s["x"], s["y"] + 1, 1, 1), a)

        # свечение луны: ступенчатые кольца ПОД ней
        if self._moon is None:
            self._build_moon()
        glow = 0.5 + 0.5 * math.sin(t * 0.6)
        a = int(255 * 0.022 * (0.7 + glow * 0.6))
        halo = self._halo(a)
        surf.blit(halo, (372 - halo.get_width() // 2, 74 - halo.get_height() // 2))
        moon_img, mx, my = self._moon
        surf.blit(moon_img, (mx, my))

        # облака плывут справа налево (детерминировано от t)
        for idx, cl in enumerate(self.clouds):
            cx = (cl["x"] - t * cl["speed"]) % (SCENE_W + 100) - 50
            col = SC["cloudLit"] if cl["lit"] else SC["cloud"]
            for bx, by, bw, bh in cl["blocks"]:
                surf.fill((*col, 255), (int(cx + bx), int(cl["y"] + by), bw, bh))
                _rect(surf, (190, 215, 255), (int(cx + bx), int(cl["y"] + by), bw, 1), 26)

        # падающая звезда (2.7.2): раз в ~9 c прошивает небо по диагонали —
        # та же формула, что в веб-сцене (src/pixelbg.js), кадр детерминирован
        period = 9.0
        cyc = int(t // period)
        phase = t - cyc * period
        if phase < 0.85:
            kk = phase / 0.85
            rnd = _rng(0x51ED270B + cyc * 7919)
            x0 = 40 + int(rnd() * (SCENE_W - 160))
            y0 = 10 + int(rnd() * 90)
            for i in range(26):
                f = i / 26
                px = round(x0 + kk * 90 - i * 0.8)
                py = round(y0 + kk * 46 - i * 0.42)
                if i < 3:
                    _rect(surf, (255, 250, 230), (px, py, 2, 2), 242)
                else:
                    _rect(surf, SC["star"], (px, py, 2, 2), int(255 * (1 - f) * 0.55 * (1 - kk * 0.4)))

        # флаг башни
        if self.flag:
            fx, fy = self.flag
            for i in range(11):
                off = round(math.sin(t * 3.2 - i * 0.5) * 1.4)
                col = SC["flagLight"] if i % 4 == 0 else SC["flag"]
                col = col if i > 0 else SC["flagLight"]
                surf.fill((*col, 255), (fx - 11 + i, fy + 1 + off, 1, 6))
            surf.fill((*SC["flagLight"], 255), (fx - 11, fy + 1, 1, 6))

        # трава качается
        for gr in self.grass:
            sway = math.sin(t * gr["speed"] + gr["phase"]) * (2 if gr["front"] else 1.2)
            col = SC["grassLit"] if gr["front"] else SC["grass"]
            for i in range(gr["h"]):
                k = i / gr["h"]
                surf.fill((*col, 255), (int(gr["x"] + sway * k), gr["base"] - i, 1, 1))
            if gr["front"]:
                surf.fill((*col, 255), (int(gr["x"] + sway), gr["base"] - gr["h"] - 1, 1, 1))

        # пиксельные частицы-светлячки
        for m in self.motes:
            cyc = (m["y"] - (t * m["vy"]) % 132 + GROUND) % 132
            my_ = GROUND - 132 + cyc
            x = m["x"] + math.sin(t * m["drift"] + m["phase"]) * 6
            # сброс по горизонтали при «перерождении», как в вебе
            if cyc < 4:
                x = (m["x"] * 7 + 31) % SCENE_W
            tw = math.sin(t * 2.2 + m["phase"])
            if tw < -0.2:
                continue
            col = (255, 231, 166) if m["warm"] else (150, 220, 255)
            _rect(surf, col, (int(x), int(my_), m["size"], m["size"]), 230)

        # растягиваем на экран ближайшим соседом (пиксели остаются пикселями)
        scaled = pygame.transform.scale(surf, target.get_size())
        target.blit(scaled, (0, 0))
        self._scaled = scaled
        self._scaled_t = t
        return prev_t


# --------------------------------------------------------------------------
# Кисти меню
# --------------------------------------------------------------------------
def panel(surf, rect, fill=PANEL, fill2=PANEL_2, stroke=LINE, shadow=4, alpha=255,
          glow=None, glow_k=0.0, selected=False):
    """Пиксельная панель: вертикальный «градиент» из двух цветов, рамка, тень."""
    x, y, w, h = (int(round(v)) for v in rect)
    if w <= 0 or h <= 0:
        return
    if shadow:
        _shadow(surf, rect, shadow, 175)
    if glow is not None and selected:
        _glow_frame(surf, rect, glow, glow_k)
    _rect(surf, fill, (x, y, w, h), alpha)
    # нижняя половина чуть темнее — как linear-gradient(180deg, panel-2, panel)
    _rect(surf, fill2, (x, y, w, max(1, h // 3)), alpha)
    _rect(surf, (255, 255, 255), (x + 2, y + 2, w - 4, 2), 18)
    _rect(surf, (4, 8, 18), (x + 2, y + h - 5, w - 4, 3), 90)
    _frame(surf, rect, glow if (selected and glow is not None) else stroke, 2)


def _glow_frame(surf, rect, color, k: float):
    """Пиксельное свечение вокруг выбранной карточки: тонкие рамки со спадом."""
    x, y, w, h = (int(round(v)) for v in rect)
    for i in range(4):
        grow = i + 1
        a = int(110 * (1 - i / 4) ** 2 * (0.75 + 0.25 * k))
        if a <= 0:
            continue
        box = pygame.Surface((w + grow * 2, h + grow * 2), pygame.SRCALPHA)
        pygame.draw.rect(box, (*color, a), box.get_rect(), 2)
        surf.blit(box, (x - grow, y - grow))


def tag(surf, text: str, right_x: int, y: int, color=SKY, size: int = 15):
    """Метка в углу карточки («КЛАССИКА», «БЫСТРО»...)."""
    img = font(size, 700).render(text, True, TAG_INK)
    bb = img.get_bounding_rect()
    tw = bb.width
    w = tw + 16
    h = bb.height + 8
    rect = (right_x - w, y - h // 2, w, h)
    _shadow(surf, rect, 2, 180)
    _rect(surf, color, rect, 255)
    surf.blit(img, (int(rect[0] + 8 - bb.x), int(rect[1] + 4 - bb.y)))
    return w


def kbd(surf, text: str, x: int, y: int, size: int = 18, wide: bool = False):
    """Маленькая пиксельная клавиша. Возвращает ширину."""
    img = font(size, 700).render(text, True, (223, 234, 255))
    bb = img.get_bounding_rect()
    w = max(40 if wide else 26, bb.width + 14)
    h = max(24, bb.height + 10)
    _shadow(surf, (x, y, w, h), 2, 160)
    _rect(surf, KBD_BG_2, (x, y, w, h))
    _rect(surf, KBD_BG, (x, y, w, max(1, h // 2)))
    _frame(surf, (x, y, w, h), KBD_LINE, 2)
    _rect(surf, (4, 8, 18), (x + 2, y + h - 5, w - 4, 2), 130)
    surf.blit(img, (int(x + (w - bb.width) // 2 - bb.x), int(y + (h - bb.height) // 2 - bb.y)))
    return w


def h3(surf, text: str, x: int, y: int, size: int = 19, keys: str | None = None):
    """Заголовок секции с голубой пиксельной плашкой слева и подсказкой клавиш."""
    _rect(surf, SKY, (x, y + 2, 5, size - 4))
    w, _h = _blit_text(surf, text, size, SKY, (x + 11, y - 2), 700, shadow=(4, 8, 18))
    if keys:
        _blit_text(surf, keys, max(12, size - 4), (111, 134, 168), (x + 11 + w + 10, y + 1), 500)
    return y + _text_size("А", size, 700)[1]


def badge(surf, text: str, x: int, y: int, color=SKY, size: int = 15) -> int:
    img = font(size, 700).render(text, True, TAG_INK)
    bb = img.get_bounding_rect()
    w = bb.width + 16
    h = bb.height + 8
    _shadow(surf, (x, y, w, h), 2, 180)
    _rect(surf, color, (x, y, w, h))
    surf.blit(img, (int(x + 8 - bb.x), int(y + 4 - bb.y)))
    return w + 6


# --------------------------------------------------------------------------
# Логотип: золотые буквы с пиксельной тенью и корона
# --------------------------------------------------------------------------
_CROWN = [
    "..#...#...#..",
    "###..###..###",
    "##.#.###.#.##",
    "############",
    "############",
]


def _draw_logo(surf, x: int, y: int, size: int, t: float):
    """«ЭВРИКШОТ» золотом с объёмной пиксельной тенью и качающейся короной."""
    f = font(size + 8, 700)
    title = "ЭВРИКШОТ"
    tw, th = f.size(title)
    # тени: 2px тёмно-золотая и 4px глубокая, 6px почти чёрная — как text-shadow в CSS
    layers = [
        (6, (4, 8, 18)),
        (4, (74, 47, 4)),
        (2, GOLD_DARK),
    ]
    for off, col in layers:
        img = f.render(title, True, col)
        surf.blit(img, (x + off, y + off))
    gold = f.render(title, True, GOLD)
    surf.blit(gold, (x, y))

    # корона: пиксельный спрайт, качается steps(6) ±3 px
    bob = round(math.sin(t * 1.2) * 2)
    cell = max(2, size // 14)
    cw = len(_CROWN[0]) * cell
    cx = x + max(4, int(tw * 0.04))
    cy = y - 5 * cell + bob
    for row_i, row in enumerate(_CROWN):
        for col_i, ch in enumerate(row):
            if ch == "#":
                surf.fill((*GOLD, 255), (cx + col_i * cell, cy + row_i * cell, cell, cell))
    # нижняя грань короны — тёмно-золотая
    surf.fill((*GOLD_DARK, 255), (cx, cy + len(_CROWN) * cell, cw, max(1, cell // 2)))
    return tw, th


# --------------------------------------------------------------------------
# Рисование вкладки «Играть»
# --------------------------------------------------------------------------
def _draw_bind_row(surf, x: int, y: int, keys: list[str], label: str, size=16, kbd_size=18):
    cx = x
    for k in keys:
        cx += kbd(surf, k, cx, y, kbd_size, wide=len(k) > 2) + 4
    if label:
        kbh = max(24, _text_size("А", kbd_size, 700)[1] + 10)
        _blit_text(surf, label, size, TEXT, (cx + 4, y + kbh // 2), 500, anchor="ml")


def _flow_items(surf, items, x: int, y: int, max_x: int, size: int, color, bullet) -> int:
    """Строки карточки режима одной лентой с переносом: «■ 30 бойцов  ■ один выживший»."""
    cx, cy = x, y
    for item in items:
        tw, th = _text_size(item, size, 500)
        need = 10 + tw + 12
        if cx > x and cx + need > max_x:
            cx, cy = x, cy + th + 4
        _rect(surf, bullet, (cx, cy + th // 2 - 2, 4, 4))
        _blit_text(surf, item, size, color, (cx + 10, cy), 500)
        cx += need
    return cy


def _check(surf, x: int, y: int, color, k: int = 2):
    """Пиксельная галочка — без Unicode-символов, которых нет в Handjet."""
    pts = ((0, 2), (1, 3), (2, 4), (3, 3), (4, 2), (5, 1), (6, 0))
    for px, py in pts:
        _rect(surf, color, (x + px * k, y + py * k, k, k))


# --------------------------------------------------------------------------
# Лобби 2.7.2: герой на подиуме и витрина скинов (порт веб-лобби)
# --------------------------------------------------------------------------
_HERO_CACHE: dict = {}
_LOBBY_BG_CACHE: dict = {}


def _hero_sprite(skin_id: str, cell: int):
    """Пиксельный герой из shared/gamedata.json (hero.grid) как Surface.

    Кэшируется по (id скина, размер клетки): перерисовка каждый кадр не нужна.
    """
    key = (skin_id, int(cell))
    img = _HERO_CACHE.get(key)
    if img is not None:
        return img
    try:
        import game as _g  # noqa: PLC0415
        skin = _g.skin_by_id(skin_id)
        pal = _g.hero_palette(skin)
        grid = _g.hero_grid_for_skin(skin)
    except Exception:
        pal, grid = {}, []
    cols = max(1, len(grid[0]) if grid else 1)
    rows = max(1, len(grid))
    cell = max(1, int(cell))
    img = pygame.Surface((cols * cell, rows * cell), pygame.SRCALPHA)
    for y, row in enumerate(grid):
        x = 0
        while x < len(row):
            ch = row[x]
            col = pal.get(ch)
            if not col or ch == ".":
                x += 1
                continue
            run = 1
            while x + run < len(row) and row[x + run] == ch:
                run += 1
            img.fill((*col[:3], 255), (x * cell, y * cell, run * cell, cell))
            x += run
    _HERO_CACHE[key] = img
    return img


def _lobby_backdrop(size, accent):
    """Статичная подложка сцены лобби: лучи, пол и подиум. Кэш по размеру и цвету."""
    key = (int(size[0]), int(size[1]), tuple(accent[:3]))
    img = _LOBBY_BG_CACHE.get(key)
    if img is not None:
        return img
    w, h = key[0], key[1]
    img = pygame.Surface((w, h), pygame.SRCALPHA)
    cx = w // 2
    # расходящиеся лучи из-за героя: 14 треугольников с малой альфой
    ray = pygame.Surface((w, h), pygame.SRCALPHA)
    n = 14
    cyr = int(h * 0.46)
    for i in range(n):
        a0 = math.pi * 2 * i / n
        a1 = a0 + math.pi / n * 0.55
        pts = [(cx, cyr),
               (cx + int(math.cos(a0) * w), cyr + int(math.sin(a0) * w)),
               (cx + int(math.cos(a1) * w), cyr + int(math.sin(a1) * w))]
        pygame.draw.polygon(ray, (127, 212, 255, 22), pts)
    img.blit(ray, (0, 0))
    # пол: горизонтальные плиты в нижней трети
    floor_y = int(h * 0.64)
    for y in range(floor_y, h, 16):
        img.fill((127, 212, 255, 14), (0, y, w, 1))
    for x in range(0, w, 34):
        img.fill((127, 212, 255, 12), (x, floor_y, 1, h - floor_y))
    img.fill((8, 14, 34, 150), (0, int(h * 0.8), w, h - int(h * 0.8)))
    # подиум из трёх ступеней
    base_y = int(h * 0.84)
    steps = ((0.74, 16, (27, 43, 88), (53, 80, 140)),
             (0.58, 14, (34, 55, 110), (74, 107, 168)),
             (0.44, 14, (42, 65, 118), accent))
    sy = base_y
    for k, sh, col, line in steps:
        sw = int(w * k)
        sx = cx - sw // 2
        sy -= sh
        img.fill((*col, 255), (sx, sy, sw, sh))
        img.fill((*line, 255), (sx, sy, sw, 2))
    _LOBBY_BG_CACHE[key] = img
    return img


def draw_lobby(surf, layout, layout_skins, state: dict, t: float):
    """Средняя колонка: сцена с героем на подиуме и витрина скинов."""
    stage = layout.get("lobby_stage")
    skins_rect = layout.get("lobby_skins")
    if stage is None or skins_rect is None:
        return
    try:
        import game as _g  # noqa: PLC0415
        skin_list = _g.SKIN_LIST
        skin = _g.skin_by_id(state.get("skin"))
        owned_shop_items = set((state.get("shop") or {}).get("owned", []))
    except Exception:
        return
    pulse = 0.5 + 0.5 * math.sin(t * 2.4)

    h3(surf, "ЛОББИ", stage.x, stage.y - 30, 19, skin["name"])
    sx, sy, sw, sh = stage.x, stage.y, stage.w, stage.h
    _shadow(surf, (sx, sy, sw, sh), 5, 180)
    _rect(surf, (12, 20, 48), (sx, sy, sw, sh))
    _rect(surf, (16, 28, 62), (sx, sy, sw, sh // 2))
    base = _lobby_backdrop((sw, sh), skin["main"])
    surf.blit(base, (sx, sy))
    _frame(surf, (sx, sy, sw, sh), LINE, 2)

    # прожектор сверху: светлый конус, покачивается шагами, как beam в вебе
    sway = round(math.sin(t * 1.1) * 0.12 * sw)
    cone = pygame.Surface((sw, sh), pygame.SRCALPHA)
    pygame.draw.polygon(cone, (190, 230, 255, 22),
                        [(sx + sw // 2 - 18 + sway, sy), (sx + sw // 2 + 18 + sway, sy),
                         (sx + sw - 8, sy + sh), (sx + 8, sy + sh)])
    surf.blit(cone, (0, 0))

    # свечение за героем цветом скина
    glow_r = int(sh * 0.30)
    gcx, gcy = sx + sw // 2, sy + int(sh * 0.44)
    halo = _halo_disc(glow_r, skin["main"], int(60 + 30 * pulse))
    surf.blit(halo, (gcx - halo.get_width() // 2, gcy - halo.get_height() // 2))

    # Высота героя подстраивается по общей сетке: теперь ноги видны и в idle.
    hero_rows = max(1, int(_g.HERO.get("rows", 34)))
    cell = max(2, min(4, int((sh * 0.42) // hero_rows)))
    spr = _hero_sprite(skin["id"], cell)
    bob = round(math.sin(t * 2.4) * 2)
    hx = gcx - spr.get_width() // 2
    hy = int(sy + sh * 0.84) - spr.get_height() - 24 + bob
    # тень на подиуме
    _rect(surf, (4, 8, 18), (gcx - spr.get_width() // 2 + 4, hy + spr.get_height() - 2,
                             spr.get_width() - 8, 6), 110)
    surf.blit(spr, (hx, hy))

    # искры вокруг подиума (мерцают шагами)
    for i, (px, py, col) in enumerate(((0.16, 0.62, GOLD), (0.84, 0.56, SKY),
                                      (0.26, 0.36, PINK), (0.72, 0.72, GOLD),
                                      (0.2, 0.8, SKY), (0.8, 0.34, PINK))):
        on = (int(t * 3) + i) % 3 != 0
        if on:
            _rect(surf, col, (sx + int(sw * px), sy + int(sh * py), 3, 3), 220)

    # бирка с именем скина сверху
    nm = skin["name"]
    tw, th = _text_size(nm, 16, 700)
    bw = max(96, tw + 34)
    bx, by = gcx - bw // 2, sy + 8
    _rect(surf, (8, 14, 30), (bx, by, bw, 34), 235)
    _frame(surf, (bx, by, bw, 34), LINE, 2)
    _rect(surf, skin["main"], (bx + 6, by + 8, 5, 18))
    _blit_text(surf, nm, 16, (255, 236, 190), (bx + 16, by + 6), 700, shadow=(4, 8, 18))
    _blit_text(surf, "ТВОЙ БОЕЦ", 11, MUTED, (bx + 16, by + 21), 500)

    # ------------------------------------------------ витрина скинов
    rx, ry, rw, rh = skins_rect.x, skins_rect.y, skins_rect.w, skins_rect.h
    panel(surf, (rx, ry, rw, rh), fill=(10, 18, 36), fill2=(14, 25, 50), shadow=4, alpha=238)
    category_id = state.get("skin_category", "all")
    category = _g.SKIN_CATEGORY_BY_ID.get(category_id)
    category_label = "ВСЕ СТИЛИ" if category_id == "all" else \
        (category["name"].upper() if category else "ВСЕ СТИЛИ")
    filter_rect = layout["skin_category_button"]
    hover = state.get("hover") or (None, None)
    pressed = state.get("pressed") or (None, None)
    filter_hover = hover == ("skin_category_toggle", None)
    filter_down = pressed == ("skin_category_toggle", None)
    filter_fill = (31, 60, 103) if filter_hover or filter_down else (13, 25, 49)
    _rect(surf, filter_fill, filter_rect)
    _frame(surf, filter_rect, SKY if filter_hover else (57, 82, 133), 1)
    _blit_text(surf, f"СТИЛЬ · {category_label}", 11, TEXT if filter_hover else SKY,
               (filter_rect.x + 8, filter_rect.centery), 700, anchor="ml")
    _blit_text(surf, "^" if state.get("skin_category_open") else "v", 12, SKY,
               (filter_rect.right - 10, filter_rect.centery), 700, anchor="mc")
    aw = 0
    for label in ("]", "["):
        aw += kbd(surf, label, rx + rw - 10 - aw - 24, ry + 5, 14) + 4

    for key, r in (layout_skins or {}).items():
        info = _g.skin_by_id(key)
        shop_item = _g.SHOP_SKIN_ITEMS.get(key)
        locked = bool(shop_item and shop_item["id"] not in owned_shop_items)
        active = info["id"] == skin["id"] and not locked
        hov = hover == ("skin", key)
        down = pressed == ("skin", key)
        dy = 2 if down else (-2 if hov else 0)
        rr = (r.x, r.y + dy, r.w, r.h)
        if active:
            panel(surf, rr, fill=(29, 63, 107), fill2=(20, 41, 74), glow=SKY, glow_k=pulse,
                  selected=True, shadow=4)
        else:
            panel(surf, rr, fill=PANEL if not hov else (33, 54, 102), fill2=PANEL_2, shadow=3)
        # Мини-герой масштабируется по доступной высоте, чтобы ноги и подпись
        # помещались даже в трёхстрочной сетке всех скинов.
        mini = _hero_sprite(key, 1)
        max_w, max_h = max(1, rr[2] - 8), max(1, rr[3] - 29)
        scale = min(max_w / mini.get_width(), max_h / mini.get_height(), 1.0)
        if scale < 1.0:
            mini = pygame.transform.scale(mini, (max(1, int(mini.get_width() * scale)),
                                                 max(1, int(mini.get_height() * scale))))
        mx = rr[0] + (rr[2] - mini.get_width()) // 2
        my = rr[1] + 3 + max(0, (rr[3] - 24 - mini.get_height()) // 2)
        surf.blit(mini, (mx, my))
        # имя и полоска акцента под ним (полоска не наезжает на буквы)
        name = info["name"]
        size = 11
        while _text_size(name, size, 700)[0] > rr[2] - 8 and size > 7:
            size -= 1
        _blit_text(surf, name, size, (255, 255, 255) if active else MUTED,
                   (rr[0] + rr[2] // 2, rr[1] + rr[3] - 21), 700, anchor="tc")
        bar_w = max(8, rr[2] - 14)
        bx2 = rr[0] + (rr[2] - bar_w) // 2
        _rect(surf, info["accent"], (bx2, rr[1] + rr[3] - 7, bar_w, 3))
        if active:
            cw = 14
            _rect(surf, SKY, (rr[0] + rr[2] - cw - 4, rr[1] + 4, cw, cw))
            _check(surf, rr[0] + rr[2] - cw - 1, rr[1] + 8, TAG_INK, 2)
        if locked:
            shade_layer = pygame.Surface((rr[2], rr[3]), pygame.SRCALPHA)
            shade_layer.fill((5, 10, 22, 164))
            surf.blit(shade_layer, (rr[0], rr[1]))
            _rect(surf, (9, 17, 36), (rr[0] + 5, rr[1] + 4, rr[2] - 10, 15), 235)
            _blit_text(surf, "В МАГАЗИНЕ", 8, (215, 226, 246),
                       (rr[0] + rr[2] // 2, rr[1] + 6), 700, anchor="tc")
            price = int(shop_item.get("price", 0))
            _rect(surf, GOLD, (rr[0] + rr[2] // 2 - 2, rr[1] + rr[3] - 16, 5, 5))
            _blit_text(surf, str(price), 9, (255, 233, 173),
                       (rr[0] + rr[2] // 2 + 5, rr[1] + rr[3] - 18), 700)

    if state.get("skin_category_open"):
        options_panel = (rx + 4, ry + 27, rw - 8, rh - 31)
        _rect(surf, (7, 14, 30), options_panel, 248)
        _frame(surf, options_panel, (57, 82, 133), 1)
        for key, option_rect in layout["skin_category_options"].items():
            option = _g.SKIN_CATEGORY_BY_ID.get(key)
            label = "ВСЕ СТИЛИ" if key == "all" else (option["name"].upper() if option else key.upper())
            active = key == category_id
            option_hover = hover == ("skin_category", key)
            option_down = pressed == ("skin_category", key)
            fill = SKY if active else (34, 57, 96) if option_hover or option_down else (11, 21, 43)
            text = TAG_INK if active else TEXT if option_hover else MUTED
            _rect(surf, fill, option_rect)
            _frame(surf, option_rect, (216, 245, 255) if active else (65, 92, 145), 1)
            _blit_text(surf, label, 10, text,
                       (option_rect.x + 7, option_rect.centery), 700, anchor="ml")


def _halo_disc(radius: int, color, alpha: int):
    """Круглое свечение: 6 вложенных кругов с убывающей альфой (кэш по ключу)."""
    radius = max(4, int(radius))
    alpha = max(0, min(255, int(alpha)))
    key = ("halo", radius, tuple(color[:3]), alpha)
    img = _LOBBY_BG_CACHE.get(key)
    if img is not None:
        return img
    img = pygame.Surface((radius * 2, radius * 2), pygame.SRCALPHA)
    for i in range(6):
        k = 1 - i / 6
        rr = int(radius * k)
        a = int(alpha * (0.16 + 0.14 * i))
        pygame.draw.circle(img, (*color[:3], a), (radius, radius), max(1, rr))
    _LOBBY_BG_CACHE[key] = img
    return img


def draw_play(surf, layout, state: dict, t: float):
    """Сетка режимов, сложность, карты, управление и кнопка «ИГРАТЬ»."""
    mode = state["mode"]
    difficulty = state["difficulty"]
    map_id = state["map"]
    hover = state.get("hover") or (None, None)
    pressed = state.get("pressed") or (None, None)
    pulse = 0.5 + 0.5 * math.sin(t * 2.4)

    mode_meta = {
        "solo": dict(title="СОЛО", icon="player", tag="КЛАССИКА", items=("30 бойцов", "один выживший")),
        "blitz": dict(title="БЛИЦ", icon="bolt", tag="БЫСТРО", items=("быстрый шторм", "лута ×2", "24 бойца")),
        "build": dict(title="СТРОЙ-БАТЛ", icon="cube", tag="СТРОЙКА", items=("материалы ×2", "26 бойцов")),
        "practice": dict(title="ТРЕНИРОВКА", icon="target", tag="РАЗМИНКА", items=("10 ботов", "без шторма")),
    }

    order = [k for k in ("solo", "blitz", "build", "practice") if k in layout["modes"]]
    for k in layout["modes"]:
        if k not in order:
            order.append(k)
    first_mode = layout["modes"][order[0]]
    h3(surf, "РЕЖИМ", first_mode.x, first_mode.y - 30, 19, "1–4")

    # ------------------------------------------------ карточки режимов
    for key in order:
        r = layout["modes"][key]
        meta = mode_meta.get(key) or dict(title=key.upper(), icon="player", tag="", items=())
        active = key == mode
        hov = hover == ("mode", key)
        down = pressed == ("mode", key)
        dy = 2 if down else (-2 if hov else 0)
        rr = (r.x, r.y + dy, r.w, r.h)
        if active:
            panel(surf, rr, fill=(29, 63, 107), fill2=(20, 41, 74), glow=SKY, glow_k=pulse,
                  selected=True, shadow=5)
        else:
            panel(surf, rr, fill=PANEL if not hov else (33, 54, 102), fill2=PANEL_2, shadow=4)
        ic_size = 44
        icx, icy = rr[0] + 12, rr[1] + (rr[3] - ic_size) // 2
        _rect(surf, (6, 17, 31), (icx - 2, icy - 2, ic_size + 4, ic_size + 4))
        _frame(surf, (icx - 2, icy - 2, ic_size + 4, ic_size + 4), LINE, 2)
        _rect(surf, SKY if active else (12, 23, 48), (icx, icy, ic_size, ic_size))
        if active:
            _frame(surf, (icx, icy, ic_size, ic_size), (191, 234, 255), 2)
        icon = pixel_icon(meta["icon"], TAG_INK if active else SKY, 26)
        surf.blit(icon, (icx + (ic_size - icon.get_width()) // 2, icy + (ic_size - icon.get_height()) // 2))
        tx = rr[0] + 68
        # содержимое карточки центрируется по высоте: в высокой плитке 166 px
        # заголовок и строки стоят по середине, а не жмутся к верху
        t_h = _text_size(meta["title"], 26, 700)[1]
        n_lines = 1
        probe_x = tx
        for item in meta["items"]:
            tw_i, th_i = _text_size(item, 16, 500)
            need = 10 + tw_i + 12
            if probe_x > tx and probe_x + need > rr[0] + rr[2] - 14:
                n_lines += 1
                probe_x = tx
            probe_x += need
        lines_h = n_lines * 18
        block_top = rr[1] + max(8, (rr[3] - (t_h + 4 + lines_h)) // 2)
        _blit_text(surf, meta["title"], 26, (216, 244, 255) if active else TEXT,
                   (tx, block_top), 700, shadow=(4, 8, 18))
        _flow_items(surf, meta["items"], tx, block_top + t_h + 5, rr[0] + rr[2] - 14, 16,
                    (232, 241, 255) if active else MUTED, GOLD if active else (74, 107, 168))
        if meta["tag"]:
            tag(surf, meta["tag"], rr[0] + rr[2] - 8, rr[1] - 1, SKY, 15)
        if active:
            _rect(surf, SKY, (rr[0] + rr[2] - 30, rr[1] + rr[3] // 2 - 9, 18, 18))
            _frame(surf, (rr[0] + rr[2] - 30, rr[1] + rr[3] // 2 - 9, 18, 18), (191, 234, 255), 2)
            _check(surf, rr[0] + rr[2] - 27, rr[1] + rr[3] // 2 - 3, TAG_INK, 2)

    # ------------------------------------------------ ЛОББИ (2.7.2)
    draw_lobby(surf, layout, layout.get("skins"), state, t)

    # ------------------------------------------------ СЛОЖНОСТЬ
    diff_order = [k for k in ("easy", "normal", "hard") if k in layout["diffs"]]
    for k in layout["diffs"]:
        if k not in diff_order:
            diff_order.append(k)
    first_diff = layout["diffs"][diff_order[0]]
    dx = first_diff.x
    h3(surf, "СЛОЖНОСТЬ", dx, first_diff.y - 30, 19, "F1–F3")
    diff_meta = {
        "easy": ("ЛЁГКАЯ", "leaf", "боты мажут, урона меньше"),
        "normal": ("ОБЫЧНАЯ", "shield", "честный баланс"),
        "hard": ("СЛОЖНАЯ", "fire", "меткие боты, быстрый шторм"),
    }
    for key in diff_order:
        r = layout["diffs"][key]
        label, icon_name, note = diff_meta.get(key, (key.upper(), "shield", ""))
        active = difficulty == key
        hov = hover == ("diff", key)
        down = pressed == ("diff", key)
        dy = 2 if down else (-2 if hov else 0)
        rr = (r.x, r.y + dy, r.w, r.h)
        if active:
            panel(surf, rr, fill=(74, 33, 64), fill2=(45, 20, 48), glow=PINK, glow_k=pulse,
                  selected=True, shadow=5)
        else:
            panel(surf, rr, fill=PANEL if not hov else (33, 54, 102), fill2=PANEL_2, shadow=4)
        icx, icy = rr[0] + 10, rr[1] + (rr[3] - 40) // 2
        _rect(surf, (6, 17, 31), (icx - 2, icy - 2, 44, 44))
        _frame(surf, (icx - 2, icy - 2, 44, 44), LINE, 2)
        _rect(surf, PINK if active else (12, 23, 48), (icx, icy, 40, 40))
        if active:
            _frame(surf, (icx, icy, 40, 40), (255, 194, 214), 2)
        icon = pixel_icon(icon_name, (45, 10, 26) if active else PINK, 24)
        surf.blit(icon, (icx + (40 - icon.get_width()) // 2, icy + (40 - icon.get_height()) // 2))
        tx = rr[0] + 64
        _blit_text(surf, label, 20, (255, 214, 230) if active else TEXT, (tx, rr[1] + 12), 700,
                   shadow=(4, 8, 18))
        _blit_text(surf, note, 16, (214, 196, 214) if active else MUTED, (tx, rr[1] + 36), 500)

    # ------------------------------------------------ КАРТА
    maps = layout.get("maps") or {}
    meta_by_id = {}
    try:
        import game as _g  # noqa: PLC0415
        for mid in _g._map_ids():
            season = _g.MAP_SEASONS.get(mid, "summer")
            meta_by_id[mid] = (_g.MAP_LABELS.get(mid, mid), season)
    except Exception:
        for mid, season in (("green", "summer"), ("winter", "winter"), ("blizzard", "winter_night")):
            meta_by_id[mid] = ({"green": "Зелёный остров", "winter": "Снежный остров",
                                "blizzard": "Метель"}.get(mid, mid), season)
    season_label = {"summer": "лето", "winter": "зима", "winter_night": "зимняя ночь"}
    season_icon = {"summer": "sun", "winter": "snow", "winter_night": "moon"}
    season_col = {"summer": SKY, "winter": (200, 230, 255), "winter_night": (150, 180, 235)}
    if maps:
        first_map = next(iter(maps.values()))
        h3(surf, "КАРТА", first_map.x, first_map.y - 30, 19, f"{len(maps)}")
        for key, r in maps.items():
            name, season = meta_by_id.get(key, (key, "summer"))
            active = map_id == key
            hov = hover == ("map", key)
            down = pressed == ("map", key)
            dy = 2 if down else (-2 if hov else 0)
            rr = (r.x, r.y + dy, r.w, r.h)
            if active:
                panel(surf, rr, fill=(26, 58, 99), fill2=(18, 38, 71), glow=BLUE, glow_k=pulse,
                      selected=True, shadow=4)
            else:
                panel(surf, rr, fill=PANEL if not hov else (33, 54, 102), fill2=PANEL_2, shadow=4)
            col = season_col.get(season, SKY)
            icon = pixel_icon(season_icon.get(season, "sun"), col if active else MUTED, 24)
            icon_x = rr[0] + 10 if active else rr[0] + (rr[2] - icon.get_width()) // 2
            surf.blit(icon, (icon_x, rr[1] + 10))
            if active:
                cw = 16
                _rect(surf, BLUE, (rr[0] + rr[2] - cw - 6, rr[1] + 6, cw, cw))
                _check(surf, rr[0] + rr[2] - cw, rr[1] + 11, TAG_INK, 2)
            nm = name.upper()
            size = 15
            while _text_size(nm, size, 700)[0] > rr[2] - 12 and size > 11:
                size -= 1
            _blit_text(surf, nm, size, (216, 244, 255) if active else TEXT,
                       (rr[0] + rr[2] // 2, rr[1] + rr[3] - 42), 700, anchor="tc")
            _blit_text(surf, season_label.get(season, season), 13, MUTED,
                       (rr[0] + rr[2] // 2, rr[1] + rr[3] - 22), 500, anchor="tc")

    # ------------------------------------------------ УПРАВЛЕНИЕ
    ctrl = layout["controls"]
    panel(surf, ctrl, fill=(10, 18, 36), fill2=(14, 25, 50), shadow=4, alpha=238)
    h3(surf, "УПРАВЛЕНИЕ", ctrl.x + 12, ctrl.y + 8, 18)
    col_w = (ctrl.w - 24) // 2
    rows = (
        (("W", "A", "S", "D"), "движение", ("B",), "режим стройки"),
        (("G", "H"), "аптечка / щит", ("ЛКМ", "ПКМ"), "стрельба/стройка"),
        (("1", "2", "3"), "выбор предмета", ("Shift",), "бег"),
    )
    ry = ctrl.y + 36
    for left_keys, left_lbl, right_keys, right_lbl in rows:
        _draw_bind_row(surf, ctrl.x + 12, ry, list(left_keys), left_lbl, 16, 18)
        _draw_bind_row(surf, ctrl.x + 12 + col_w, ry, list(right_keys), right_lbl, 16, 18)
        ry += 24

    # ------------------------------------------------ ЗАПУСК: бейджи + кнопка
    launch = layout["launch"]
    play_rect = layout["play"]
    badges = (
        (mode_meta.get(mode, mode_meta["solo"])["tag"], SKY),
        (diff_meta.get(difficulty, diff_meta["normal"])[0], GOLD),
        (meta_by_id.get(map_id, (map_id, "summer"))[0].upper(), (159, 212, 255)),
    )
    bx = launch.x
    by = play_rect.y - 28
    for text, col in badges:
        if text:
            bx += badge(surf, text, bx, by, col, 15)

    hov = hover == ("play", None)
    down = pressed == ("play", None)
    dy = 3 if down else (-2 if hov else 0)
    pr = (play_rect.x, play_rect.y + dy, play_rect.w, play_rect.h)
    glow_k = 0.5 + 0.5 * math.sin(t * 3.2)
    for i in range(5):
        grow = i + 1
        a = int((70 if hov else 34) * (1 - i / 5) ** 1.6 * (0.8 + 0.4 * glow_k))
        if a <= 0:
            continue
        box = pygame.Surface((pr[2] + grow * 2, pr[3] + grow * 2), pygame.SRCALPHA)
        box.fill((*GREEN, a), (0, 0, box.get_width(), 2))
        box.fill((*GREEN, a), (0, box.get_height() - 2, box.get_width(), 2))
        box.fill((*GREEN, a), (0, 0, 2, box.get_height()))
        box.fill((*GREEN, a), (box.get_width() - 2, 0, 2, box.get_height()))
        surf.blit(box, (pr[0] - grow, pr[1] - grow))
    _shadow(surf, pr, 6 if not down else 2, 200)
    _rect(surf, GREEN_HI, (pr[0], pr[1], pr[2], pr[3]))
    _rect(surf, GREEN_2, (pr[0], pr[1] + 6, pr[2], pr[3] - 6))
    _rect(surf, GREEN, (pr[0] + 2, pr[1] + 2, pr[2] - 4, pr[3] - 10))
    _rect(surf, (110, 242, 155), (pr[0] + 2, pr[1] + 2, pr[2] - 4, max(1, (pr[3] - 10) // 4)))
    _rect(surf, (6, 40, 20), (pr[0] + 2, pr[1] + pr[3] - 6, pr[2] - 4, 3), 120)
    sheen_t = (t * 0.55) % 1.0
    if 0.6 <= sheen_t <= 0.95:
        k = (sheen_t - 0.6) / 0.35
        sx = int(pr[0] + 4 + (pr[2] - 32) * k)
        _rect(surf, (255, 255, 255), (sx, pr[1] + 4, 16, pr[3] - 16), 46)
    arrow_x = pr[0] + 16 + (round(math.sin(t * 5.2) * 2) if not down else 0)
    ac = (6, 36, 18)
    ay = pr[1] + pr[3] // 2 - 2
    for i in range(9):
        surf.fill((*ac, 255), (arrow_x, ay - i, 9 - i, 1))
        surf.fill((*ac, 255), (arrow_x, ay + i, 9 - i, 1))
    tx = pr[0] + 44
    _blit_text(surf, "ИГРАТЬ", 30, ac, (tx, pr[1] + 11), 700)
    _blit_text(surf, f"{mode_meta.get(mode, mode_meta['solo'])['title']} · "
                    f"{diff_meta.get(difficulty, diff_meta['normal'])[0]}", 15, (10, 54, 27),
               (tx + 2, pr[1] + 45), 500)
    ew, eh = 60, 24
    ex, ey = pr[0] + pr[2] - ew - 14, pr[1] + (pr[3] - eh) // 2
    _frame(surf, (ex, ey, ew, eh), (10, 54, 27), 2)
    _blit_text(surf, "ENTER", 14, (10, 54, 27), (ex + ew // 2, ey + eh // 2), 700, anchor="mc")


def draw_shop(surf, layout, state: dict, t: float):
    """Локальный магазин: ежедневные монеты, ротация витрины и косметика."""
    try:
        import game as _g  # noqa: PLC0415
        from datetime import datetime, timezone
    except Exception:
        return
    shop = state.get("shop") or {}
    coins = int(shop.get("coins", 0))
    owned = set(shop.get("owned", []))
    selected_pickaxe = shop.get("pickaxe", _g.SHOP_DEFAULT_PICKAXE)
    selected_skin = state.get("skin", "crimson")
    hover = state.get("hover") or (None, None)
    pressed = state.get("pressed") or (None, None)
    filter_id = state.get("shop_filter", "all")
    today = set(item["id"] for item in _g.shop_daily_offers())
    rarity_colors = {
        "common": (185, 194, 204), "uncommon": (94, 224, 122), "rare": (65, 166, 255),
        "epic": (195, 123, 255), "legendary": (255, 179, 31),
    }
    rarity_labels = {"common": "ОБЫЧНОЕ", "uncommon": "НЕОБЫЧНОЕ", "rare": "РЕДКОЕ",
                     "epic": "ЭПИЧЕСКОЕ", "legendary": "ЛЕГЕНДАРНОЕ"}

    title = layout["shop_title"]
    _blit_text(surf, "МАГАЗИН ПРЕДМЕТОВ", 32, (255, 240, 200), (title.x + 8, title.y + 1), 700,
               shadow=(4, 8, 18))
    _blit_text(surf, "НОВЫЙ ОБРАЗ · ТВОИ ПРАВИЛА · БЕЗ БОЕВЫХ БУСТОВ", 13, SKY,
               (title.x + 10, title.y + 36), 500)

    wallet = layout["shop_wallet"]
    panel(surf, wallet, fill=(12, 21, 43), fill2=(7, 14, 31), stroke=(98, 120, 182), shadow=3)
    _blit_text(surf, "МОИ МОНЕТЫ", 12, MUTED, (wallet.x + 12, wallet.y + 8), 700)
    _rect(surf, GOLD, (wallet.x + 13, wallet.y + 31, 12, 12))
    _rect(surf, (255, 244, 208), (wallet.x + 17, wallet.y + 35, 4, 4))
    _blit_text(surf, f"{coins:,}".replace(",", " "), 26, (255, 231, 166),
               (wallet.x + 34, wallet.y + 19), 700, shadow=(4, 8, 18))
    _blit_text(surf, "ЭВРИК-МОНЕТЫ", 10, (117, 139, 177),
               (wallet.right - 12, wallet.y + 41), 500, anchor="tr")

    daily = layout["shop_daily"]
    panel(surf, daily, fill=(39, 36, 78), fill2=(20, 28, 56), stroke=(108, 101, 173), shadow=3)
    pulse = 0.5 + 0.5 * math.sin(t * 2.4)
    _rect(surf, (125, 106, 214), (daily.x + 12, daily.y + 13, 42, 42))
    _frame(surf, (daily.x + 12, daily.y + 13, 42, 42), (210, 198, 255), 2)
    _blit_text(surf, "✦", 25, (255, 242, 184), (daily.x + 33, daily.y + 19), 700, anchor="tc")
    _blit_text(surf, "ЕЖЕДНЕВНЫЙ ПОДАРОК", 18, (239, 234, 255),
               (daily.x + 66, daily.y + 13), 700)
    _blit_text(surf, f"{_g.SHOP_DAILY_REWARD} монет · один раз в сутки · обновление по UTC",
               13, (185, 196, 229), (daily.x + 66, daily.y + 38), 500)
    claim_rect = layout["shop_claim"]
    can_claim = shop.get("lastDailyClaim") != _g.shop_day_key()
    is_hover = hover == ("shop_claim", None)
    if can_claim:
        fill = (255, 224, 142) if is_hover else (255, 209, 102)
        _shadow(surf, claim_rect, 3, 180)
        _rect(surf, fill, claim_rect)
        _frame(surf, claim_rect, (255, 245, 205), 2)
        _rect(surf, (197, 128, 32), (claim_rect.x + 2, claim_rect.bottom - 5, claim_rect.w - 4, 3))
        _blit_text(surf, f"ЗАБРАТЬ +{_g.SHOP_DAILY_REWARD}", 17, TAG_INK,
                   (claim_rect.centerx, claim_rect.centery - 1), 700, anchor="mc")
    else:
        _rect(surf, (49, 61, 83), claim_rect)
        _frame(surf, claim_rect, (100, 117, 148), 2)
        _blit_text(surf, "ПОЛУЧЕНО СЕГОДНЯ", 13, (185, 196, 215),
                   (claim_rect.centerx, claim_rect.centery), 700, anchor="mc")
    now = datetime.now(timezone.utc)
    seconds = 86400 - (int(now.timestamp()) % 86400)
    countdown = f"{seconds // 3600:02d}:{(seconds % 3600) // 60:02d}:{seconds % 60:02d}"
    _blit_text(surf, f"СБРОС ВИТРИНЫ ЧЕРЕЗ {countdown}", 10, (160, 174, 202),
               (daily.right - 10, daily.bottom - 8), 500, anchor="br")

    filters = layout["shop_filters"]
    for key, label_text in (("all", "ВСЁ"), ("skin", "СКИНЫ"), ("pickaxe", "КИРКИ")):
        rect = filters[key]
        active = filter_id == key
        hov = hover == ("shop_filter", key)
        if active:
            _rect(surf, SKY, rect)
            _frame(surf, rect, (216, 245, 255), 2)
            _blit_text(surf, label_text, 15, TAG_INK, (rect.centerx, rect.centery), 700, anchor="mc")
        else:
            _rect(surf, (27, 42, 75) if hov else (11, 20, 42), rect)
            _frame(surf, rect, (61, 86, 135) if hov else (43, 66, 120), 2)
            _blit_text(surf, label_text, 15, TEXT if hov else MUTED,
                       (rect.centerx, rect.centery), 700, anchor="mc")
    _blit_text(surf, "ПОДБОРКА ДНЯ", 11, GOLD,
               (layout["shop_filters"]["pickaxe"].right + 15, 287), 700)

    for key, rect in layout["shop_items"].items():
        item = _g.SHOP_ITEM_BY_ID.get(key)
        if not item or filter_id not in ("all", item.get("type")):
            continue
        hov = hover == ("shop_item", key)
        down = pressed == ("shop_item", key)
        dy = 2 if down else (-2 if hov else 0)
        rr = pygame.Rect(rect.x, rect.y + dy, rect.w, rect.h)
        rarity = item.get("rarity", "common")
        rarity_color = rarity_colors.get(rarity, rarity_colors["common"])
        is_owned = key in owned
        equipped = (selected_skin == item.get("skinId")) if item.get("type") == "skin" \
            else selected_pickaxe == key
        panel(surf, rr, fill=(24, 36, 69) if not is_owned else (22, 54, 48),
              fill2=(13, 24, 49) if not is_owned else (12, 35, 30),
              stroke=(74, 155, 117) if is_owned else rarity_color,
              shadow=4, glow=(104, 226, 167) if is_owned else rarity_color,
              glow_k=pulse, selected=bool(hov or equipped))
        art = pygame.Rect(rr.x + 9, rr.y + 8, 70, rr.h - 16)
        _rect(surf, (7, 15, 32), art)
        _frame(surf, art, (57, 78, 122), 1)
        if item.get("type") == "skin":
            mini = _hero_sprite(item.get("skinId", "crimson"), 2)
            if not is_owned:
                mini = mini.copy()
                mini.fill((75, 88, 112, 255), special_flags=pygame.BLEND_RGBA_MULT)
            surf.blit(mini, (art.centerx - mini.get_width() // 2, art.centery - mini.get_height() // 2))
        else:
            _g.draw_pickaxe_icon(surf, art.centerx, art.centery - 1, 1.25,
                                 style=item.get("style", "starter"))
        tx = rr.x + 91
        if item.get("type") == "skin":
            skin_info = _g.skin_by_id(item.get("skinId", "crimson"))
            category_info = _g.SKIN_CATEGORY_BY_ID.get(skin_info.get("category"), {})
            tag_text = f"БОЕЦ · {category_info.get('name', 'CLASSIC').upper()}"
        else:
            tag_text = "КИРКА"
        _blit_text(surf, tag_text, 9, (155, 176, 211), (tx, rr.y + 8), 700)
        _blit_text(surf, rarity_labels.get(rarity, "ОБЫЧНОЕ"), 9, rarity_color,
                   (rr.right - 10, rr.y + 8), 700, anchor="tr")
        name = item.get("name", key)
        name_size = 16
        while _text_size(name, name_size, 700)[0] > rr.right - tx - 12 and name_size > 11:
            name_size -= 1
        _blit_text(surf, name, name_size, (255, 244, 214) if is_owned else TEXT,
                   (tx, rr.y + 23), 700)
        desc = item.get("description", "")
        desc_size = 11
        while _text_size(desc, desc_size, 500)[0] > rr.right - tx - 12 and desc_size > 8:
            desc_size -= 1
        _blit_text(surf, desc, desc_size, (166, 186, 213), (tx, rr.y + 47), 500)
        price = int(item.get("price", 0))
        price_text = "БЕСПЛАТНО" if price == 0 else str(price)
        _rect(surf, GOLD, (tx, rr.y + 73, 6, 6))
        _blit_text(surf, price_text, 11, (255, 225, 156), (tx + 10, rr.y + 68), 700)
        action = ("ВЫБРАНО" if equipped else "ЭКИПИРОВАТЬ") if is_owned \
            else ("КУПИТЬ" if coins >= price else "НУЖНЫ МОНЕТЫ")
        button_rect = pygame.Rect(rr.right - 123, rr.bottom - 30, 112, 22)
        button_color = (111, 211, 148) if is_owned and equipped else \
            (100, 197, 140) if is_owned else (255, 209, 102) if coins >= price else (78, 91, 115)
        _rect(surf, button_color, button_rect)
        _frame(surf, button_rect, (230, 247, 255) if hov else (41, 60, 92), 1)
        _blit_text(surf, action, 11, TAG_INK if coins >= price or is_owned else (205, 213, 226),
                   (button_rect.centerx, button_rect.centery), 700, anchor="mc")
        if key in today:
            tag(surf, "СЕГОДНЯ", rr.right - 12, rr.y + 2, GOLD, 10)

    flash = state.get("flash", "")
    if flash:
        _blit_text(surf, flash, 12, (169, 240, 193),
                   (layout["shop_title"].x + 10, layout["shop_title"].y + 56), 700)


def draw_settings(surf, layout, settings: dict, rows, t: float):
    """Вкладка настроек: две колонки пиксельных панелей, те же элемены, что settings_rows()."""
    rect_by_id = {ident: rect for ident, rect, _k in rows}
    kind_by_id = {ident: kind for ident, _rect_, kind in rows}
    hover = settings.get("hover") or (None, None)

    def hov(ident):
        if ident == "done":
            return hover == ("tab", "play")
        kind, _, key = ident.partition(":")
        return hover == (kind, key or None)

    def section(title, x, y, size=18):
        _rect(surf, SKY, (x, y + 5, 5, size - 7))
        _blit_text(surf, title, size, SKY, (x + 12, y), 700, shadow=(4, 8, 18))

    def label(text, x, y, size=16, color=TEXT):
        _blit_text(surf, text, size, color, (x, y), 500)

    def note(text, x, y, size=14, color=MUTED):
        _blit_text(surf, text, size, color, (x, y), 500)

    def card(x, y, w, h):
        panel(surf, (x, y, w, h), fill=(10, 18, 36), fill2=(14, 25, 50), alpha=236, shadow=4)

    def switch(ident, x, y, text):
        on = bool(settings.get(ident, False))
        r = rect_by_id[ident]
        rr = (r.x, r.y - (1 if hov(ident) else 0), r.w, r.h)
        _shadow(surf, rr, 3, 150)
        _rect(surf, (31, 107, 58) if on else (24, 34, 58), rr)
        if on:
            _rect(surf, (58, 168, 96), (rr[0], rr[1], rr[2], rr[3] // 2))
        _frame(surf, rr, (110, 242, 155) if (on or hov(ident)) else KBD_LINE, 2)
        knob_w = 28
        kx = rr[0] + rr[2] - knob_w - 4 if on else rr[0] + 4
        _rect(surf, (110, 242, 155) if on else (47, 74, 125), (kx, rr[1] + 4, knob_w, rr[3] - 8))
        _check(surf, kx + 9, rr[1] + rr[3] // 2 - 4, (6, 36, 15) if on else (150, 176, 215), 2)
        label(text, rr[0] + rr[2] + 14, rr[1] + rr[3] // 2, 16, TEXT if on else MUTED)

    def slider(ident, x, y, text, value, value_text):
        label(text, x - 14, y, 16, MUTED)
        r = rect_by_id[ident]
        rx, ry, rw, rh = r.x, r.y - 1, r.w, r.h
        cy = ry + rh // 2
        _rect(surf, (8, 14, 30), (rx, cy - 6, rw, 12))
        _frame(surf, (rx, cy - 6, rw, 12), KBD_LINE, 2)
        fw = max(10, int(rw * max(0.0, min(1.0, value))))
        _rect(surf, GOLD_2, (rx + 2, cy - 4, max(0, fw - 4), 8))
        _rect(surf, GOLD, (rx + 2, cy - 4, max(0, fw - 4), 4))
        kx = rx + fw - 7
        _shadow(surf, (kx, cy - 11, 14, 22), 2, 170)
        _rect(surf, (238, 244, 251), (kx, cy - 11, 14, 22))
        _frame(surf, (kx, cy - 11, 14, 22), GOLD_2, 2)
        _rect(surf, GOLD, (kx + 4, cy - 7, 6, 14))
        note(value_text, rx + rw + 14, cy, 16, GOLD)

    def seg(ident, text, active, size=15):
        r = rect_by_id[ident]
        rr = (r.x, r.y - (1 if hov(ident) else 0), r.w, r.h)
        if active:
            _rect(surf, SKY, rr)
            _rect(surf, (191, 234, 255), (rr[0], rr[1], rr[2], rr[3] // 2))
            _frame(surf, rr, (225, 246, 255), 2)
            _blit_text(surf, text, size, TAG_INK, (rr[0] + rr[2] // 2, rr[1] + rr[3] // 2), 700, anchor="mc")
        else:
            _shadow(surf, rr, 3, 150)
            _rect(surf, (39, 61, 104) if hov(ident) else (27, 43, 77), rr)
            _frame(surf, rr, (127, 170, 232) if hov(ident) else KBD_LINE, 2)
            _blit_text(surf, text, size, (207, 224, 255), (rr[0] + rr[2] // 2, rr[1] + rr[3] // 2), 700,
                       anchor="mc")

    # ---- карточки: слева звук, справа управление
    card(58, 112, 578, 136)
    card(658, 112, 572, 136)
    # ---- слева графика, справа плавность
    card(58, 262, 578, 190)
    card(658, 262, 572, 126)
    # ---- справа матч
    card(658, 396, 572, 240)

    # ================= ЗВУК
    section("ЗВУК", 78, 122)
    vol = max(0.0, min(1.0, float(settings.get("volume", 0.7))))
    muted = bool(settings.get("muted", False))
    slider("volume", 78, 152, "Громкость", vol, f"{int(round(vol * 100))}%")
    switch("muted", 0, 0, "Звук выключен")
    switch("show_fps", 0, 0, "Показывать fps")

    # ================= УПРАВЛЕНИЕ
    section("УПРАВЛЕНИЕ", 678, 122)
    sens = max(0.2, min(3.0, float(settings.get("sensitivity", 1.0))))
    slider("sensitivity", 678, 152, "Чувствительность", (sens - 0.2) / 2.8, f"{int(round(sens * 100))}%")
    switch("aim_assist", 0, 0, "Помощь прицела")
    switch("screen_shake", 0, 0, "Тряска камеры")

    # ================= ГРАФИКА
    section("ГРАФИКА", 78, 272)
    label("Качество", 64, 298, 16, MUTED)
    cur_q = settings.get("quality", "high")
    for key, lbl in (("low", "НИЗКОЕ"), ("medium", "СРЕДНЕЕ"), ("high", "ВЫСОКОЕ")):
        seg("quality:" + key, lbl, cur_q == key)
    switch("post_fx", 0, 0, "Свет и тени")
    switch("detail", 0, 0, "Плотная трава")
    label("Кадров в секунду", 64, 426, 16, MUTED)
    cur_cap = int(settings.get("fps_limit", 60) or 0)
    for cap, lbl in ((0, "БЕЗ ЛИМИТА"), (30, "30"), (60, "60"), (120, "120")):
        seg("fps:" + str(cap), lbl, cur_cap == cap)

    # ================= ПЛАВНОСТЬ
    section("ПЛАВНОСТЬ", 678, 272)
    note("Лимит зависит от скорости устройства", 678, 300, 15)
    note("Видимая частота не выше герцовки дисплея", 678, 324, 14)

    # ================= МАТЧ
    section("МАТЧ", 678, 406)
    gm = settings.get("game")
    if gm is not None:
        info = f"{getattr(gm, 'mode', 'solo')} · {getattr(gm, 'difficulty', 'normal')}"
        try:
            import game as _g  # noqa: PLC0415
            info = (f"{_g.MODES.get(gm.mode, _g.MODES['solo'])['name']} · "
                    f"{_g.DIFF_META.get(gm.difficulty, _g.DIFF_META['normal'])['label']}")
        except Exception:
            pass
        label("Сейчас: " + info, 678, 436, 17, TEXT)
        prof = getattr(gm, "profile", {}) or {}
        note(f"матчей {prof.get('matches', 0)} · побед {prof.get('wins', 0)} · убийств {prof.get('kills', 0)}",
             678, 462, 15)
    # клавиши в бою
    note("КЛАВИШИ В БОЮ", 678, 494, 15, SKY)
    keys = (("Esc", "пауза"), ("F11", "полный экран"), ("Tab", "вкладка меню"),
            ("Backspace", "выйти в меню"), ("[ ]", "громкость"))
    kx = 678
    for i, (k, what) in enumerate(keys):
        w = kbd(surf, k, 678 + (i % 2) * 280, 518 + (i // 2) * 30, 15 if len(k) > 2 else 16, wide=len(k) > 3)
        note(what, 678 + (i % 2) * 280 + w + 10, 518 + (i // 2) * 30 + 12, 15, TEXT)

    # кнопка сброса
    reset = rect_by_id["reset"]
    rr = (reset.x, reset.y - (1 if hov("reset") else 0), reset.w, reset.h)
    _shadow(surf, rr, 4, 180)
    _rect(surf, (58, 24, 34), rr)
    _rect(surf, (40, 16, 26), (rr[0], rr[1] + rr[3] // 2, rr[2], rr[3] // 2))
    _frame(surf, rr, (255, 150, 150) if hov("reset") else (196, 96, 92), 2)
    _blit_text(surf, "СБРОСИТЬ СТАТИСТИКУ", 16, (255, 196, 190),
               (rr[0] + rr[2] // 2, rr[1] + rr[3] // 2), 700, anchor="mc")
    flash = settings.get("flash")
    if flash:
        note(str(flash), reset.x + reset.w + 14, reset.y + reset.h // 2 - 8, 15, (130, 220, 150))
    note("Сброс обнуляет рекорд, победы, матчи и убийства", 678, 612, 14)

    # ================= общая подпись и кнопка «Назад к игре»
    note("Все настройки сохраняются в профиль и действуют сразу", 64, 632, 14)
    done = rect_by_id["done"]
    dd = (done.x, done.y - (1 if hov("done") else 0), done.w, done.h)
    _shadow(surf, dd, 5, 195)
    _rect(surf, GREEN_HI, dd)
    _rect(surf, GREEN_2, (dd[0], dd[1] + 5, dd[2], dd[3] - 5))
    _rect(surf, GREEN, (dd[0] + 2, dd[1] + 2, dd[2] - 4, dd[3] - 8))
    _rect(surf, (110, 242, 155), (dd[0] + 2, dd[1] + 2, dd[2] - 4, 7))
    _blit_text(surf, "НАЗАД К ИГРЕ", 22, TAG_INK,
               (dd[0] + dd[2] // 2, dd[1] + dd[3] // 2 - 2), 700, anchor="mc")


# --------------------------------------------------------------------------
# Точка входа — вызывается из game.draw_menu
# --------------------------------------------------------------------------
_SCENE = None
_TAB_STATE: dict = {"cur": None, "tab": None, "t0": -99.0}


def _scene() -> PixelScene:
    global _SCENE
    if _SCENE is None:
        _SCENE = PixelScene()
    return _SCENE


def draw(surf, layout, best, t, difficulty, mode, settings, tab, fonts=None):
    """Пиксельное меню 2.7.0: сцена + каркас + вкладка."""
    settings = settings or {}
    map_id = settings.get("map", "green")
    _scene().draw(surf, t)

    # ------------------------------------------------ шапка: логотип, подпись, рекорд
    lx, ly = 52, 20
    _draw_logo(surf, lx, ly, 38, t)
    _blit_text(surf, "2D BATTLE ROYALE • ШТОРМ • СТРОЙКА", 14, SKY, (lx + 2, ly + 40), 500,
               shadow=(4, 8, 18))
    best_text = f"Рекорд: {best} убийств" if best else "Пока без рекорда"
    _shadow(surf, (lx, ly + 61, 145, 26), 3, 170)
    _rect(surf, (10, 18, 36), (lx, ly + 61, 145, 26), 220)
    _frame(surf, (lx, ly + 61, 145, 26), LINE, 2)
    _rect(surf, GOLD, (lx + 8, ly + 71, 8, 8))
    surf.fill((*GOLD_2, 255), (lx + 10, ly + 73, 4, 4))
    _blit_text(surf, best_text, 17, (255, 230, 166), (lx + 22, ly + 65), 500)

    # ------------------------------------------------ вкладки справа сверху
    tabs = layout["tabs"]
    _shadow(surf, (tabs["play"].x - 6, tabs["play"].y - 6, 300, tabs["play"].h + 12), 3, 170)
    _rect(surf, (8, 14, 30), (tabs["play"].x - 6, tabs["play"].y - 6, 300, tabs["play"].h + 12), 230)
    _frame(surf, (tabs["play"].x - 6, tabs["play"].y - 6, 300, tabs["play"].h + 12), (36, 54, 95), 2)
    hover = settings.get("hover") or (None, None)
    pressed = settings.get("pressed") or (None, None)
    for name, label_text in (("play", "ИГРАТЬ"), ("shop", "МАГАЗИН"), ("settings", "НАСТРОЙКИ")):
        r = tabs[name]
        active = tab == name
        hov = hover == ("tab", name)
        down = pressed == ("tab", name)
        rr = (r.x, r.y + (1 if down else 0), r.w, r.h)
        if active:
            _rect(surf, GOLD, rr)
            _rect(surf, (255, 231, 166), (rr[0], rr[1], rr[2], rr[3] // 2))
            _frame(surf, rr, (255, 246, 214), 2)
            _blit_text(surf, label_text, 19, TAG_INK, (rr[0] + rr[2] // 2, rr[1] + rr[3] // 2), 700, anchor="mc")
        else:
            if hov:
                _rect(surf, (33, 54, 102), rr)
                _frame(surf, rr, LINE_HI, 2)
            _blit_text(surf, label_text, 19, TEXT if hov else MUTED,
                       (rr[0] + rr[2] // 2, rr[1] + rr[3] // 2), 700, anchor="mc")

    # ------------------------------------------------ вкладка (плавный переход)
    _TAB_STATE["tab"] = tab
    if _TAB_STATE.get("cur") is None:
        _TAB_STATE["cur"] = tab
        _TAB_STATE["t0"] = t - 1.0          # первый показ: без пелены, есть menu_fade
    elif _TAB_STATE.get("cur") != tab:
        _TAB_STATE["cur"] = tab
        _TAB_STATE["t0"] = t
    rows = []
    if tab == "play":
        state = dict(mode=mode, difficulty=difficulty, map=map_id,
                     skin=settings.get("skin", "crimson"), shop=settings.get("shop", {}),
                     hover=hover, pressed=pressed)
        draw_play(surf, layout, state, t)
    elif tab == "shop":
        draw_shop(surf, layout, settings, t)
    else:
        try:
            import game as _g  # noqa: PLC0415
            rows = _g.settings_rows()
        except Exception:
            rows = []
        draw_settings(surf, layout, settings, rows, t)

    # плавное проявление вкладки: короткая пелена, гаснущая за 0.25 c
    since = t - _TAB_STATE.get("t0", t - 1.0)
    if 0.0 <= since < 0.25:
        k = 1.0 - since / 0.25
        veil = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
        veil.fill((*INK, int(230 * k * k)))
        surf.blit(veil, (0, 0))

    # ------------------------------------------------ подвал
    foot = layout["foot"]
    foot_label = "ЭВРИКШОТ · ПОКУПКИ СОХРАНЯЮТСЯ В ЛОКАЛЬНОМ ПРОФИЛЕ" if tab == "shop" \
        else "ЭВРИКШОТ · ПРОТОТИП   ·   ПИКСЕЛЬНОЕ МЕНЮ 2.7.0"
    _blit_text(surf, foot_label, 14, (111, 134, 168),
               (foot.x, foot.y + 2), 500)
    _blit_text(surf, "Tab — вкладка · 1–4 режим · F1–F3 сложность · Enter — играть · F11 — полный экран",
               14, (111, 134, 168), (foot.x + foot.w, foot.y + 2), 500, anchor="tr")
