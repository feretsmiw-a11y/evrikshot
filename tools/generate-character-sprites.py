#!/usr/bin/env python3
"""Generate distinct 24x34 pixel character sprites in shared/gamedata.json.

This is a one-off authoring helper for the catalogue art. The resulting sprite
rows are stored in gamedata and consumed identically by web, Android, and desktop.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "shared" / "gamedata.json"
W, H = 24, 34

# Distinct silhouettes/accessories, faces, and chest marks for all 16 catalogue
# characters. These are visual recipes, not palette-only variants.
LOOKS = {
    "crimson": ("hood", "masked", "cape", "cross", "scarf"),
    "zenith": ("pilot", "visor", "pack", "star", "shoulder"),
    "jungle": ("fox", "animal", "tail", "leaf", "leaf-collar"),
    "amethyst": ("wizard", "arcane", "robe", "rune", "cloak-clasp"),
    "dawn": ("halo", "open", "wings", "cross", "medic-belt"),
    "sun": ("mane", "animal", "cape", "sun", "shoulder"),
    "turbo": ("racer", "visor", "speed", "chevron", "racing-stripe"),
    "neon": ("cyber", "visor", "jetpack", "circuit", "circuit-cuffs"),
    "rose": ("beanie", "masked", "sling", "rose", "scarf"),
    "ice": ("crystal", "visor", "cape", "snowflake", "crystal-shoulder"),
    "dunes": ("turban", "goggles", "pack", "compass", "desert-scarf"),
    "lavender": ("moth", "open", "wings", "diamond", "wing-mark"),
    "forge": ("forge", "visor", "toolpack", "anvil", "apron"),
    "aurora": ("orbit", "glow", "jetpack", "star", "orbit-mark"),
    "eclipse": ("robot", "robot", "tank", "gear", "robot-panels"),
    "riptide": ("shark", "animal", "fin", "wave", "gills"),
}


class PixelSprite:
    def __init__(self):
        self.p = [["."] * W for _ in range(H)]

    def put(self, x, y, c):
        if 0 <= x < W and 0 <= y < H:
            self.p[y][x] = c

    def rect(self, x0, y0, x1, y1, c):
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                self.put(x, y, c)

    def line(self, x0, y0, x1, y1, c):
        dx, dy = abs(x1 - x0), -abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx + dy
        while True:
            self.put(x0, y0, c)
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x0 += sx
            if e2 <= dx:
                err += dx
                y0 += sy

    def polygon(self, points, fill, outline="K"):
        # Integer scanline fill; the line outline makes the pixel silhouette crisp.
        ys = [p[1] for p in points]
        for y in range(min(ys), max(ys) + 1):
            xs = []
            for i, (x1, y1) in enumerate(points):
                x2, y2 = points[(i + 1) % len(points)]
                if y1 == y2 or y < min(y1, y2) or y >= max(y1, y2):
                    continue
                xs.append(round(x1 + (y - y1) * (x2 - x1) / (y2 - y1)))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                for x in range(xs[i], xs[i + 1] + 1):
                    self.put(x, y, fill)
        for i, (x1, y1) in enumerate(points):
            self.line(x1, y1, *points[(i + 1) % len(points)], outline)

    def ellipse(self, x0, y0, x1, y1, fill, outline="K"):
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        rx, ry = max(0.5, (x1 - x0 + 1) / 2), max(0.5, (y1 - y0 + 1) / 2)
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                d = ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2
                if d <= 1.0:
                    self.put(x, y, fill if d < 0.66 else outline)

    def rows(self):
        return ["".join(row) for row in self.p]


def outlined_box(s, x0, y0, x1, y1, fill, outline="K"):
    s.rect(x0, y0, x1, y1, outline)
    if x1 - x0 > 1 and y1 - y0 > 1:
        s.rect(x0 + 1, y0 + 1, x1 - 1, y1 - 1, fill)


def draw_back_gear(s, gear):
    if gear == "cape":
        s.polygon([(6, 13), (17, 13), (20, 24), (17, 29), (12, 26), (6, 29), (3, 23)], "B")
        s.line(7, 14, 7, 24, "A")
        s.line(16, 14, 18, 24, "A")
    elif gear == "pack":
        outlined_box(s, 18, 14, 22, 22, "D")
        s.rect(19, 16, 21, 17, "A")
        s.line(19, 19, 21, 19, "L")
    elif gear == "tail":
        s.polygon([(17, 20), (20, 21), (22, 24), (21, 27), (23, 29), (20, 30), (18, 27), (19, 24)], "M")
        s.line(20, 25, 22, 28, "L")
    elif gear == "robe":
        s.polygon([(7, 17), (17, 17), (19, 26), (21, 30), (12, 28), (3, 30), (5, 25)], "M")
        s.line(6, 22, 5, 28, "A")
        s.line(17, 22, 19, 28, "A")
    elif gear == "wings":
        s.polygon([(6, 14), (2, 12), (0, 16), (1, 21), (5, 24), (8, 21)], "L")
        s.polygon([(17, 14), (21, 12), (23, 16), (22, 21), (18, 24), (15, 21)], "A")
        s.line(2, 16, 6, 20, "W")
        s.line(21, 16, 17, 20, "W")
    elif gear == "speed":
        s.line(0, 15, 4, 15, "A")
        s.line(1, 18, 4, 18, "L")
        s.line(19, 16, 23, 16, "A")
        s.line(20, 19, 23, 19, "L")
    elif gear == "jetpack":
        outlined_box(s, 1, 15, 4, 23, "D")
        outlined_box(s, 19, 15, 22, 23, "D")
        s.rect(2, 21, 3, 22, "A")
        s.rect(20, 21, 21, 22, "A")
        s.line(2, 23, 3, 24, "L")
        s.line(20, 23, 21, 24, "L")
    elif gear == "sling":
        # strap is drawn after the body in draw_foreground_gear
        pass
    elif gear == "toolpack":
        outlined_box(s, 18, 14, 22, 22, "D")
        s.rect(19, 16, 21, 18, "A")
        s.line(20, 19, 20, 22, "L")
    elif gear == "tank":
        outlined_box(s, 18, 13, 23, 23, "S")
        s.rect(19, 15, 22, 17, "A")
        s.line(19, 20, 22, 20, "L")
    elif gear == "fin":
        s.polygon([(17, 21), (20, 19), (23, 21), (21, 23), (23, 26), (20, 28), (18, 25)], "A")
        s.line(19, 23, 22, 21, "L")


def draw_legs(s, phase):
    offsets = [
        ((0, 0), (0, 0)),       # idle
        ((-1, 0), (1, -1)),
        ((-1, -1), (1, 0)),
        ((1, 0), (-1, -1)),
        ((1, -1), (-1, 0)),
    ]
    (lx, ly), (rx, ry) = offsets[phase]
    for x, yoff, seam in ((7 + lx, ly, "A"), (13 + rx, ry, "B")):
        # knee and shin; leg silhouettes move independently in the walk cycle.
        outlined_box(s, x, 22 + yoff, x + 3, 30 + yoff, "F")
        s.rect(x + 1, 25 + yoff, x + 2, 27 + yoff, seam)
        foot_y = 31 + yoff
        outlined_box(s, x - 1, foot_y, x + 4, min(33, foot_y + 2), "D")
        s.rect(x, min(33, foot_y + 1), x + 2, min(33, foot_y + 1), "A" if x < 12 else "B")


def draw_torso(s, trim):
    s.polygon([(7, 12), (16, 12), (18, 14), (19, 19), (18, 23), (16, 24),
               (7, 24), (5, 23), (4, 19), (5, 14)], "M")
    # broad shoulders and sleeves
    s.polygon([(6, 13), (3, 14), (2, 17), (3, 21), (6, 22), (8, 20)], "M")
    s.polygon([(17, 13), (20, 14), (21, 17), (20, 21), (17, 22), (15, 20)], "M")
    s.line(5, 15, 6, 20, "L")
    s.line(18, 15, 19, 20, "D")
    # sleeves/cuffs are a stable design detail, accent color can be changed per skin.
    s.rect(3, 20, 5, 21, "A")
    s.rect(18, 20, 20, 21, "B")
    # side seams and layered chest plate
    s.line(7, 14, 7, 22, "D")
    s.line(16, 14, 16, 22, "L")
    s.line(8, 22, 15, 22, "B")
    if trim == "shoulder":
        s.polygon([(5, 13), (8, 12), (9, 15), (6, 16)], "A")
        s.polygon([(16, 12), (19, 13), (18, 16), (15, 15)], "B")
    elif trim == "leaf-collar":
        s.polygon([(6, 13), (8, 12), (10, 15), (7, 16)], "L")
        s.polygon([(17, 13), (15, 12), (13, 15), (16, 16)], "A")
    elif trim == "racing-stripe":
        s.line(8, 13, 10, 23, "A")
        s.line(10, 13, 12, 23, "W")
        s.line(12, 13, 14, 23, "B")
    elif trim == "circuit-cuffs":
        s.rect(3, 20, 5, 21, "V")
        s.rect(18, 20, 20, 21, "V")
        s.put(5, 19, "A")
        s.put(18, 19, "A")
    elif trim == "scarf":
        s.polygon([(8, 12), (15, 12), (17, 14), (15, 16), (10, 15), (6, 16)], "A")
        s.line(15, 14, 18, 18, "B")
    elif trim == "cloak-clasp":
        s.put(12, 13, "W"); s.put(12, 14, "A")
    elif trim == "medic-belt":
        s.line(7, 21, 16, 21, "W")
        s.put(7, 21, "A"); s.put(16, 21, "A")
    elif trim == "crystal-shoulder":
        s.polygon([(4, 14), (5, 11), (7, 13), (8, 16)], "V")
        s.polygon([(19, 14), (18, 11), (16, 13), (15, 16)], "A")
    elif trim == "desert-scarf":
        s.polygon([(7, 12), (16, 12), (18, 15), (16, 17), (10, 15), (5, 16)], "A")
        s.line(7, 15, 4, 20, "B")
    elif trim == "wing-mark":
        s.line(8, 15, 11, 18, "W"); s.line(15, 15, 12, 18, "W")
        s.line(11, 18, 8, 21, "A"); s.line(12, 18, 15, 21, "A")
    elif trim == "apron":
        s.polygon([(8, 18), (15, 18), (16, 25), (7, 25)], "D")
        s.line(9, 20, 9, 23, "A"); s.put(14, 21, "L")
    elif trim == "orbit-mark":
        s.ellipse(9, 14, 14, 19, "A", "V")
        s.line(8, 17, 15, 17, "W")
    elif trim == "robot-panels":
        s.rect(7, 15, 9, 17, "S"); s.rect(14, 15, 16, 17, "S")
        s.rect(8, 19, 15, 20, "A")
        s.put(7, 14, "V"); s.put(16, 14, "V")
    elif trim == "gills":
        s.line(4, 17, 6, 18, "V"); s.line(4, 19, 6, 20, "V")
        s.line(18, 17, 20, 18, "V"); s.line(18, 19, 20, 20, "V")


def draw_head(s, head_type, face_type):
    if head_type == "robot":
        outlined_box(s, 6, 4, 17, 13, "M")
        s.rect(8, 5, 15, 6, "L")
    elif head_type == "animal":
        s.ellipse(6, 4, 17, 13, "M")
        s.polygon([(8, 10), (12, 11), (15, 10), (14, 13), (10, 13)], "L")
        s.put(12, 11, "K")
    elif head_type == "visor":
        s.ellipse(6, 4, 17, 13, "M")
    else:
        s.ellipse(6, 4, 17, 13, "M")

    if face_type == "visor":
        s.rect(7, 7, 16, 9, "D")
        s.line(8, 8, 15, 8, "V")
        s.put(8, 7, "A"); s.put(15, 9, "A")
    elif face_type == "masked":
        s.put(9, 7, "W"); s.put(14, 7, "W")
        s.put(9, 8, "K"); s.put(14, 8, "K")
        s.polygon([(8, 9), (16, 9), (15, 12), (9, 12)], "A")
        s.line(9, 10, 15, 10, "B")
    elif face_type == "animal":
        s.put(9, 7, "W"); s.put(14, 7, "W")
        s.put(9, 8, "K"); s.put(14, 8, "K")
        s.polygon([(10, 10), (12, 9), (14, 10), (12, 12)], "D")
        s.put(12, 10, "K")
    elif face_type == "goggles":
        s.ellipse(8, 7, 11, 9, "V")
        s.ellipse(13, 7, 16, 9, "V")
        s.line(11, 8, 13, 8, "K")
        s.line(8, 7, 7, 6, "K"); s.line(16, 7, 17, 6, "K")
    elif face_type == "robot":
        s.rect(8, 7, 15, 9, "K")
        s.put(9, 8, "A"); s.put(14, 8, "V")
        s.line(9, 11, 14, 11, "D")
    elif face_type == "arcane":
        s.put(9, 7, "A"); s.put(14, 7, "A")
        s.put(9, 8, "W"); s.put(14, 8, "W")
        s.line(10, 10, 13, 10, "B")
        s.put(12, 11, "V")
    elif face_type == "glow":
        s.put(9, 7, "V"); s.put(12, 6, "W"); s.put(14, 7, "V")
        s.put(9, 8, "A"); s.put(14, 8, "A")
        s.line(10, 10, 14, 10, "W")
    else:  # open face
        s.put(9, 7, "W"); s.put(14, 7, "W")
        s.put(9, 8, "K"); s.put(14, 8, "K")
        s.line(10, 11, 13, 11, "D")


def draw_hat(s, hat):
    if hat == "hood":
        s.polygon([(8, 5), (7, 2), (9, 0), (14, 0), (17, 3), (16, 8), (18, 12), (16, 14), (14, 11), (15, 5)], "M")
        s.line(8, 4, 10, 2, "A"); s.line(16, 4, 14, 2, "B")
    elif hat == "pilot":
        s.ellipse(6, 1, 17, 7, "D")
        s.rect(8, 2, 15, 3, "A")
        s.rect(5, 5, 7, 9, "A"); s.rect(16, 5, 18, 9, "A")
        s.line(11, 1, 13, 1, "W")
    elif hat == "fox":
        s.polygon([(6, 6), (5, 0), (10, 4), (12, 5)], "M")
        s.polygon([(12, 5), (14, 4), (19, 0), (18, 7)], "M")
        s.line(7, 2, 9, 4, "A"); s.line(17, 2, 15, 4, "A")
    elif hat == "wizard":
        s.polygon([(5, 6), (8, 4), (10, 2), (11, 0), (13, 0), (14, 3), (17, 5), (19, 7)], "A")
        s.line(11, 1, 13, 1, "W")
        s.line(7, 6, 17, 6, "B")
    elif hat == "halo":
        s.ellipse(8, 0, 15, 3, "A", "W")
        s.line(7, 4, 9, 4, "L"); s.line(15, 4, 17, 4, "L")
        s.rect(7, 4, 16, 5, "L")
    elif hat == "mane":
        s.ellipse(4, 2, 19, 15, "A")
        s.ellipse(7, 4, 16, 13, "M")
        s.polygon([(5, 4), (7, 1), (9, 4)], "B")
        s.polygon([(15, 4), (17, 1), (19, 4)], "B")
        s.put(6, 6, "W"); s.put(17, 6, "W")
    elif hat == "racer":
        s.ellipse(5, 1, 18, 9, "M")
        s.rect(7, 3, 16, 4, "A")
        s.rect(7, 6, 16, 7, "D")
        s.rect(4, 6, 6, 9, "K"); s.rect(17, 6, 19, 9, "K")
        s.line(9, 2, 14, 2, "W")
    elif hat == "cyber":
        s.polygon([(6, 6), (5, 2), (8, 4), (10, 1), (12, 4), (15, 1), (18, 4), (18, 7)], "D")
        s.line(6, 4, 8, 4, "V"); s.line(16, 4, 18, 4, "A")
        s.rect(4, 7, 5, 10, "V"); s.rect(18, 7, 19, 10, "A")
    elif hat == "beanie":
        s.ellipse(6, 1, 17, 7, "A")
        s.rect(6, 5, 17, 7, "A")
        s.line(7, 6, 16, 6, "B")
        s.put(12, 1, "W")
    elif hat == "crystal":
        s.polygon([(6, 6), (7, 2), (9, 4), (11, 0), (13, 4), (16, 1), (18, 7)], "V")
        s.line(7, 5, 9, 3, "W"); s.line(12, 1, 12, 4, "A")
        s.rect(7, 6, 17, 7, "A")
    elif hat == "turban":
        s.ellipse(6, 1, 17, 8, "A")
        s.rect(6, 5, 17, 7, "A")
        s.line(7, 3, 16, 3, "B"); s.line(8, 5, 15, 5, "W")
        s.put(16, 3, "G")
    elif hat == "moth":
        s.line(9, 5, 7, 1, "K"); s.line(7, 1, 5, 0, "A")
        s.line(14, 5, 16, 1, "K"); s.line(16, 1, 18, 0, "A")
        s.ellipse(5, 0, 7, 2, "A", "W"); s.ellipse(16, 0, 18, 2, "A", "W")
        s.polygon([(6, 5), (8, 3), (10, 5), (9, 7)], "L")
        s.polygon([(14, 5), (16, 3), (18, 5), (17, 7)], "V")
    elif hat == "forge":
        outlined_box(s, 6, 1, 17, 7, "D")
        s.rect(8, 2, 15, 3, "A")
        s.rect(7, 5, 16, 6, "S")
        s.put(7, 2, "W"); s.put(16, 2, "W")
    elif hat == "orbit":
        s.line(12, 5, 12, 1, "A"); s.ellipse(10, 0, 14, 2, "V", "W")
        s.ellipse(4, 2, 19, 8, "D", "A")
        s.rect(6, 6, 17, 7, "A")
        s.put(4, 4, "W"); s.put(19, 4, "W")
    elif hat == "robot":
        s.line(12, 4, 12, 0, "K"); s.put(12, 0, "A")
        outlined_box(s, 5, 3, 18, 13, "M")
        s.rect(7, 4, 16, 5, "L")
        s.rect(4, 7, 5, 10, "S"); s.rect(18, 7, 19, 10, "S")
    elif hat == "shark":
        s.polygon([(7, 6), (9, 4), (11, 0), (13, 4), (17, 6)], "V")
        s.line(10, 4, 11, 1, "W")
        s.line(7, 5, 17, 5, "A")


def draw_motif(s, motif):
    x, y = 12, 17
    if motif == "cross":
        s.rect(x - 1, y - 3, x + 1, y + 3, "W")
        s.rect(x - 3, y - 1, x + 3, y + 1, "A")
    elif motif == "star":
        for px, py in [(0, -3), (-1, -1), (1, -1), (-3, 0), (-1, 0), (0, 0), (1, 0), (3, 0), (-1, 1), (1, 1), (0, 3)]:
            s.put(x + px, y + py, "A")
        s.put(x, y, "W")
    elif motif == "leaf":
        s.line(x, y - 3, x, y + 3, "A")
        s.line(x, y - 2, x - 3, y - 3, "L"); s.line(x, y - 1, x + 3, y - 2, "L")
        s.line(x, y + 1, x - 3, y, "A"); s.line(x, y + 2, x + 2, y + 1, "A")
    elif motif == "rune":
        s.polygon([(x, y - 4), (x + 3, y), (x, y + 4), (x - 3, y)], "A", "W")
        s.line(x - 1, y, x + 1, y, "D")
    elif motif == "sun":
        s.ellipse(x - 2, y - 2, x + 2, y + 2, "A", "W")
        for px, py, qx, qy in [(0,-4,0,-3),(0,3,0,4),(-4,0,-3,0),(3,0,4,0),(-3,-3,-2,-2),(3,-3,2,-2),(-3,3,-2,2),(3,3,2,2)]:
            s.line(x + px, y + py, x + qx, y + qy, "A")
    elif motif == "chevron":
        s.line(x - 3, y - 2, x, y + 1, "W"); s.line(x, y + 1, x + 3, y - 2, "A")
        s.line(x - 2, y, x, y + 3, "A"); s.line(x, y + 3, x + 2, y, "W")
    elif motif == "circuit":
        s.line(x - 3, y - 2, x - 1, y - 2, "V"); s.line(x - 1, y - 2, x - 1, y + 2, "A")
        s.line(x - 1, y + 2, x + 3, y + 2, "V"); s.line(x + 2, y - 3, x + 2, y, "A")
        for px, py in [(-3,-2),(-1,2),(2,-3),(3,2)]: s.put(x + px, y + py, "W")
    elif motif == "rose":
        s.ellipse(x - 2, y - 2, x, y, "A", "W"); s.ellipse(x + 1, y - 2, x + 3, y, "A", "W")
        s.ellipse(x - 1, y + 1, x + 1, y + 3, "W", "A")
        s.line(x, y + 2, x, y + 4, "L")
    elif motif == "snowflake":
        s.line(x, y - 4, x, y + 4, "W"); s.line(x - 4, y, x + 4, y, "A")
        s.line(x - 3, y - 3, x + 3, y + 3, "V"); s.line(x - 3, y + 3, x + 3, y - 3, "V")
    elif motif == "compass":
        s.polygon([(x, y - 4), (x + 3, y), (x, y + 4), (x - 3, y)], "V", "A")
        s.line(x, y - 2, x, y + 2, "W")
    elif motif == "diamond":
        s.polygon([(x, y - 4), (x + 4, y), (x, y + 4), (x - 4, y)], "A", "W")
        s.line(x - 2, y, x + 2, y, "V")
    elif motif == "anvil":
        s.rect(x - 3, y - 3, x + 3, y - 1, "S")
        s.rect(x - 1, y - 1, x + 2, y + 2, "A")
        s.rect(x - 4, y + 2, x + 4, y + 3, "W")
    elif motif == "gear":
        s.rect(x - 2, y - 3, x + 2, y + 3, "A")
        s.rect(x - 3, y - 2, x + 3, y + 2, "A")
        s.rect(x - 1, y - 1, x + 1, y + 1, "D")
        s.put(x, y, "W")
    elif motif == "wave":
        s.line(x - 4, y - 2, x - 2, y - 3, "W"); s.line(x - 2, y - 3, x, y - 2, "W")
        s.line(x, y - 2, x + 2, y - 3, "A"); s.line(x + 2, y - 3, x + 4, y - 2, "A")
        s.line(x - 4, y + 1, x - 2, y, "V"); s.line(x - 2, y, x, y + 1, "V")
        s.line(x, y + 1, x + 2, y, "W"); s.line(x + 2, y, x + 4, y + 1, "W")


def draw_foreground_gear(s, gear):
    if gear == "sling":
        s.line(7, 14, 15, 22, "A"); s.line(8, 14, 16, 22, "K")
        outlined_box(s, 13, 18, 17, 22, "D")
        s.put(15, 19, "W")
    elif gear == "cloak-clasp":
        s.put(12, 13, "W"); s.put(12, 14, "A")
    elif gear == "medic-belt":
        s.line(7, 21, 16, 21, "W"); s.put(7, 21, "A"); s.put(16, 21, "A")
    elif gear == "racing-stripe":
        s.line(8, 13, 10, 23, "A"); s.line(10, 13, 12, 23, "W")
    elif gear == "desert-scarf":
        s.line(7, 14, 16, 15, "A"); s.line(7, 15, 16, 16, "B")
    elif gear == "gills":
        s.line(4, 17, 6, 18, "V"); s.line(4, 19, 6, 20, "V")
        s.line(18, 17, 20, 18, "V"); s.line(18, 19, 20, 20, "V")


def create_character(skin, pose=0):
    s = PixelSprite()
    hat, face, back, motif, trim = LOOKS[skin["id"]]

    # Back silhouette/accessory first so it sits behind the body.
    draw_back_gear(s, back)
    draw_legs(s, pose)
    draw_torso(s, trim)
    draw_head(s, "robot" if hat == "robot" else "animal" if hat in ("fox", "mane", "shark") else "oval", face)
    draw_hat(s, hat)
    draw_motif(s, motif)
    draw_foreground_gear(s, trim)
    return s.rows()


def write_preview(skins):
    try:
        import pygame
    except ImportError:
        print("pygame unavailable; skipping preview")
        return
    pygame.init()
    scale, pad, label_h, cols = 5, 12, 22, 4
    rows = (len(skins) + cols - 1) // cols
    cell_w, cell_h = W * scale, H * scale + label_h
    out = pygame.Surface((pad + cols * (cell_w + pad), pad + rows * (cell_h + pad)), pygame.SRCALPHA)
    out.fill((14, 19, 31))
    font = pygame.font.Font(None, 17)
    colors = {
        "K": (13,20,36), "M": (230,90,100), "L": (255,170,170), "D": (135,48,64),
        "A": (255,211,61), "B": (160,115,30), "W": (255,255,255), "V": (140,220,255),
        "F": (34,53,72), "S": (65,75,95), "T": (67,214,193), "t": (32,126,136),
        "G": (255,209,102), "v": (28,36,48),
    }
    for i, skin in enumerate(skins):
        x0 = pad + (i % cols) * (cell_w + pad)
        y0 = pad + (i // cols) * (cell_h + pad)
        grid = skin["sprite"]["idle"]
        pal = dict(colors)
        pal["M"] = tuple(int(skin["main"][j:j+2], 16) for j in (1,3,5))
        pal["A"] = tuple(int(skin["accent"][j:j+2], 16) for j in (1,3,5))
        for y, line in enumerate(grid):
            for x, ch in enumerate(line):
                if ch != ".":
                    pygame.draw.rect(out, pal.get(ch, (255,0,255)), (x0 + x * scale, y0 + y * scale, scale, scale))
        label = font.render(skin["name"], True, (230,238,250))
        out.blit(label, (x0, y0 + H * scale + 3))
    preview = ROOT / "scratch" / "skin-characters.png"
    preview.parent.mkdir(parents=True, exist_ok=True)
    pygame.image.save(out, str(preview))
    pygame.quit()
    print(f"preview: {preview}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preview", action="store_true", help="also write scratch/skin-characters.png")
    args = parser.parse_args()
    data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    for skin in data["skins"]:
        if skin["id"] not in LOOKS:
            raise SystemExit(f"No art recipe for {skin['id']}")
        skin["sprite"] = {
            "idle": create_character(skin, 0),
            "walk": [create_character(skin, i) for i in range(1, 5)],
        }
    DATA_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if args.preview:
        write_preview(data["skins"])


if __name__ == "__main__":
    main()
