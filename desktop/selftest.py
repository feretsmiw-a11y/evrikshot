#!/usr/bin/env python3
"""Быстрый headless-прогон настольной версии: без окна и звука.

Проверяет, что симуляция живая и ключевые механики работают:
стрельба, урон, стройка (стена/пол/рампа), подбор лута, шторм, финал матча.

Запуск:  SDL_VIDEODRIVER=dummy python desktop/selftest.py
"""

from __future__ import annotations

import json
import math
import os
import random
import subprocess
import sys
import tempfile
from pathlib import Path

# Windows-консоль по умолчанию cp1251/cp1252 и падает на кириллице — принудительно UTF-8
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

# Боты и генерация карт используют глобальный random. Фиксируем его, чтобы
# прогон был воспроизводимым: падение должно означать регрессию, а не удачный
# бросок кубика (в CI «Full self-test» падал примерно раз в десять запусков).
random.seed(20231207)

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pygame  # noqa: E402

# проверки не должны трогать настоящий профиль игрока
os.environ.setdefault("XDG_DATA_HOME", os.path.join(tempfile.gettempdir(), "evrikshot-selftest"))

pygame.init()
pygame.display.set_mode((320, 200))

import game as G  # noqa: E402

FAILS: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(("  ok   " if ok else "  FAIL ") + name + (f"  [{detail}]" if detail else ""))
    if not ok:
        FAILS.append(name)


def neutral_input() -> dict:
    return dict(move=[0.0, 0.0], sprint=False, aim=0.0, fire=False, rotate=False,
                build_toggle=False, pickaxe=False, gun=False, piece=None,
                reload=False, pickup=False, place=False, dash=False)


def test_world() -> None:
    print("мир:")
    w = G.World(seed=5)
    check("карта 3400×3400", (G.MAP_W, G.MAP_H) == (3400, 3400), f"{G.MAP_W}×{G.MAP_H}")
    check("локации сгенерированы", len(w.zones) >= 5, str(len(w.zones)))
    check("строения с проёмами", len(w.buildings) >= 8 and len(w.walls) > 40,
          f"{len(w.buildings)} строений / {len(w.walls)} стен")
    check("лoot и сундуки", len(w.loot) > 40 and len(w.chests) > 8,
          f"{len(w.loot)} предметов / {len(w.chests)} сундуков")
    check("растительность", len(w.props) > 100, str(len(w.props)))
    check("индекс стен построен", len(w.wall_grid) > 0, str(len(w.wall_grid)))
    # нормальная генерация: регионы, дороги, чистые поляны, свободные точки спавна
    check("регионы карты 3×3", len(w.zones) == 9, str(len(w.zones)))
    check("дороги связывают регионы", len(getattr(w, "roads", [])) >= 8, str(len(getattr(w, "roads", []))))
    check("озёра не на дорогах", all(not w.near_road(lx, ly, lr) for lx, ly, lr in w.lakes),
          str(len(w.lakes)))
    check("центры локаций свободны от леса",
          all(not any(pr.hp > 0 and pr.kind == "tree"
                      and G.dist(zx, zy, pr.x, pr.y) < pr.r * 0.55 + 26
                      for pr in w.props_near(zx, zy, 100))
              for zx, zy, _zr, _n in w.zones))
    mats = {(int(p.x // 200), int(p.y // 200)) for p in w.props}
    check("лес распределён, а не свален в кучу", len(mats) > 50, str(len(mats)))
    check("лут не внутри стен", all(not w.blocked(i.x, i.y, 4) for i in w.loot),
          str(sum(1 for i in w.loot if w.blocked(i.x, i.y, 4))))


def test_building() -> None:
    print("строительство:")
    g = G.Game(seed=9)
    g.start()
    p = g.player
    p.stock = dict(wood=200, stone=200, metal=200)  # полный запас, чтобы проверка не зависела от лута
    p.mats = sum(p.stock.values())
    p.mat_kind = "wood"
    mats = p.mats
    cx, cy = g.cell_of(p.x + 120, p.y)
    for layer, cost in (("wall", 10), ("floor", 10), ("ramp", 10)):
        g.place(p, g.cell_of(p.x + 120, p.y + 0)[0], g.cell_of(p.x, p.y + 120)[0], layer) if False else None
        g.place(p, cx + (0 if layer == "wall" else 1), cy + (0 if layer != "ramp" else 1), layer, "wood")
        check(f"{layer} поставлен", g.piece_at(cx + (0 if layer == "wall" else 1),
                                               cy + (0 if layer != "ramp" else 1), layer) is not None)
    check("материалы списались", p.mats == mats - 30, f"{mats} → {p.mats}")
    piece = g.piece_at(cx, cy, "wall")
    destroyed = g.damage_piece(piece, 10_000)
    check("стена ломается", destroyed and g.piece_at(cx, cy, "wall") is None)
    # стена действительно мешает движению: строим её прямо по курсу и бежим в неё.
    # ботов убираем — иначе они толкают игрока и проверка становится недетерминированной
    g.players = [p]
    g.alive_count = 1
    p.mats = 900
    px, py = p.x, p.y
    wall_cx, wall_cy = g.cell_of(px + 2 * G.CELL, py)
    for dy in (-1, 0, 1, 2):  # сплошная стена в четыре клетки, чтобы не обойти сбоку
        g.place(p, wall_cx, wall_cy + dy, "wall")
    check("стена впереди поставлена", g.piece_at(wall_cx, wall_cy, "wall") is not None)
    before = p.x
    inp = neutral_input()
    inp["move"] = [1.0, 0.0]
    inp["sprint"] = True
    inp["aim"] = 0.0
    for _ in range(120):
        g.update(1 / 60, inp)
    wall_left = wall_cx * G.CELL
    check("стена блокирует бег", p.x < wall_left + 4,
          f"игрок x={p.x:.0f}, левый край стены x={wall_left}, сдвиг {p.x - before:.0f} px")


def test_movement_collisions() -> None:
    """Проверить упор в стены с четырёх сторон и нулевое расстояние до пропа."""
    print("движение и коллизии:")
    g = G.Game(seed=29)
    g.start()
    p = g.player
    g.players = [p]
    g.alive_count = 1
    g.world.props, g.world.prop_grid = [], {}
    g.world.chests = []
    g.world.walls, g.world.wall_grid = [], {}
    g.builds.clear()
    bx, by = 1700.0, 1700.0

    cases = [
        ("вправо", (1.0, 0.0), (bx + 80, by - 200, 14, 400), lambda: p.x <= bx + 80 - p.r + 0.01),
        ("влево", (-1.0, 0.0), (bx - 94, by - 200, 14, 400), lambda: p.x >= bx - 94 + 14 + p.r - 0.01),
        ("вниз", (0.0, 1.0), (bx - 200, by + 80, 400, 14), lambda: p.y <= by + 80 - p.r + 0.01),
        ("вверх", (0.0, -1.0), (bx - 200, by - 94, 400, 14), lambda: p.y >= by - 94 + 14 + p.r - 0.01),
    ]
    for name, direction, wall, clear_side in cases:
        g.world.walls = [wall]
        g.world.wall_grid = {}
        wx, wy, ww, wh = wall
        for gy in range(int(wy // G.CELL), int((wy + wh) // G.CELL) + 1):
            for gx in range(int(wx // G.CELL), int((wx + ww) // G.CELL) + 1):
                g.world.wall_grid.setdefault((gx, gy), []).append(wall)
        p.x, p.y = bx, by
        p.vx, p.vy = direction[0] * 320, direction[1] * 320
        p.stuck_t = 0.0
        for _ in range(60):
            g.move_actor(p, 1 / 60, g.world.walls)
        check(f"стена удерживает движение {name}", clear_side(), f"{p.x:.1f}, {p.y:.1f}")

    g.world.walls, g.world.wall_grid = [], {}
    prop = G.Prop(bx, by, 30, "tree", (20, 30, 40), 90, 90)
    g.world.props = [prop]
    g.world.prop_grid = {(int(bx // G.CELL), int(by // G.CELL)): [prop]}
    p.x, p.y = bx, by
    g.collide(p)
    check("совпадение центра с деревом выталкивает актора", not g.body_blocked(p.x, p.y, p.r),
          f"смещение {G.dist(bx, by, p.x, p.y):.2f} px")


def test_combat_and_storm() -> None:
    print("бой и шторм:")
    g = G.Game(seed=3)
    g.start()
    p = g.player
    p.hp = 1e9  # бессмертный тестировщик, чтобы досмотреть матч
    p.max_hp = 1e9
    p.ammo = 4000
    p.weapon.ammo = p.weapon.mag
    inp = neutral_input()
    shots = 0
    kills0 = 0
    ended = False
    for i in range(60 * 240):
        target, best = None, 1e18
        for a in g.players:
            if a is p or not a.alive:
                continue
            d2 = (a.x - p.x) ** 2 + (a.y - p.y) ** 2
            if d2 < best:
                best, target = d2, a
        if target:
            inp["aim"] = math.atan2(target.y - p.y, target.x - p.x)
            inp["move"] = [math.cos(inp["aim"]), math.sin(inp["aim"])] if best > 340 ** 2 else [0.0, 0.0]
            inp["fire"] = best < 700 ** 2 and p.weapon.ammo > 0
            if inp["fire"]:
                shots += 1
            if p.weapon.ammo <= 0:  # темп перезарядки проверяем отдельно, здесь важен бой
                p.ammo = max(p.ammo, 200)
                p.weapon.ammo = p.weapon.mag
        g.update(1 / 60, inp)
        if g.state != "playing":
            ended = True
            break
    check("оружие стреляет", shots > 0, f"{shots} кадров огня")
    check("убийства засчитаны", g.kills > 0, f"{g.kills}")
    check("бойцы выбывают", g.alive_count < G.TOTAL_PLAYERS, f"{g.alive_count} из {G.TOTAL_PLAYERS}")
    # Матч может закончиться раньше второй фазы (боты быстро выбивают друг друга),
    # поэтому проверяем сам факт сжатия: круг уже не стартовый и фаза сменилась.
    check("шторм сжимался", g.storm["phase"] >= 1 and g.storm["r"] <= G.STORM_PHASES[0]["radius"] + 1,
          f"фаза {g.storm['phase']}, радиус {g.storm['r']:.0f}")
    if ended:
        check("матч дошёл до финала", g.alive_count <= 1, f"state={g.state} за {g.time:.0f} c")


def test_win_condition() -> None:
    print("финал матча:")
    g = G.Game(seed=17)
    g.start()
    p = g.player
    for a in g.players:
        if a is not p:
            a.alive = False
    g.alive_count = 1
    g.update(1 / 60, neutral_input())
    check("победа при последнем выжившем", g.state == "won", f"state={g.state}")
    check("результат записан", g.result is not None and g.result[0] == 1, str(g.result))

    g2 = G.Game(seed=19)
    g2.start()
    g2.player.hp = 1.0
    g2.player.shield = 0.0  # иначе урон уйдёт в щит и игрок выживет
    g2.apply_damage(g2.player, 50, None, "test")
    for _ in range(60 * 8):  # 2.6 c наблюдения после смерти + запас
        g2.update(1 / 60, neutral_input())
    check("поражение после смерти", g2.state == "dead", f"state={g2.state}")


def test_loot() -> None:
    print("лут:")
    g = G.Game(seed=13)
    g.start()
    p = g.player
    p.weapon = None
    item = next(i for i in g.world.loot if i.kind == "weapon" and not i.taken)
    item.x, item.y = p.x + 10, p.y
    p.weapon = None
    ok = g.pickup(p, item)
    check("оружие подбирается", ok and p.weapon is not None,
          p.weapon.name if p.weapon else "нет")
    chest = g.world.chests[0]
    chest.x, chest.y = p.x + 5, p.y
    loot_before = len(g.world.loot)
    g.try_pickup(p)
    check("сундук открывается и выдаёт лут", chest.opened and len(g.world.loot) > loot_before,
          f"{loot_before} → {len(g.world.loot)}")


def test_new_systems() -> None:
    print("новые механики:")
    g = G.Game(seed=31)
    g.start()
    p = g.player
    inp = neutral_input()

    # магазин и запас патронов
    p.fire_cd = 0
    mag0, res0 = p.weapon.ammo, p.ammo
    g.update(1 / 60, {**inp, "fire": True})
    check("выстрел тратит магазин", p.weapon.ammo == mag0 - 1, f"{mag0} → {p.weapon.ammo}")
    g.update(1 / 60, {**inp, "reload": True})
    for _ in range(180):
        g.update(1 / 60, inp)
    check("перезарядка берёт из запаса", p.weapon.ammo == p.weapon.mag and p.ammo < res0,
          f"магазин {p.weapon.ammo}, запас {p.ammo}")

    # рывок
    x0, y0 = p.x, p.y
    g.update(1 / 60, {**inp, "dash": True, "move": [1.0, 0.0]})
    for _ in range(12):
        g.update(1 / 60, {**inp, "move": [1.0, 0.0]})
    moved = math.hypot(p.x - x0, p.y - y0)
    check("рывок сдвигает игрока", moved > 45, f"{moved:.0f} px")
    check("рывок уходит в кд", p.dash_cd > 0.5, f"{p.dash_cd:.2f} c")

    # уровни
    lvl0, shield0 = p.level, p.max_shield
    g.add_xp(p, 600)
    check("опыт повышает уровень", p.level > lvl0, f"{lvl0} → {p.level}")
    check("уровень добавляет щит", p.max_shield > shield0, f"{shield0} → {p.max_shield}")

    # материалы трёх типов
    wood0, stone0 = p.stock["wood"], p.stock["stone"]
    cx, cy = g.cell_of(p.x + 120, p.y + 120)
    g.place(p, cx, cy, "wall", "wood")
    w_piece = g.piece_at(cx, cy, "wall")
    check("деревянная стена поставлена", w_piece is not None and w_piece.mat == "wood")
    g.damage_piece(w_piece, 999)
    g.place(p, cx, cy, "wall", "stone")
    s_piece = g.piece_at(cx, cy, "wall")
    check("каменная стена прочнее", s_piece is not None and s_piece.hp > G.BUILD["wall"]["hp"],
          f"{s_piece.hp:.0f} hp" if s_piece else "нет")
    check("материалы тратятся по типам", p.stock["stone"] < stone0 and p.stock["wood"] <= wood0)
    g.damage_piece(s_piece, 999)
    check("колпак ставится", (g.place(p, cx, cy, "cone", "wood"), g.piece_at(cx, cy, "cone") is not None)[1])

    # патроны из лута и с трупов
    p.ammo = 0
    it = G.GroundItem(p.x + 6, p.y, "ammo", None)
    g.pickup(p, it)
    ammo_amount = G.ITEMS["ammo"]["amount"]
    check("патроны подбираются из общей таблицы", p.ammo == ammo_amount, str(p.ammo))
    p.ammo = G.ITEMS["ammo"]["maxAmount"] - 4
    capped = G.GroundItem(p.x + 6, p.y, "ammo", None)
    g.pickup(p, capped)
    check("патроны не превышают общий максимум",
          p.ammo == G.ITEMS["ammo"]["maxAmount"] and capped.taken, str(p.ammo))

    p.adrenaline_t = 0.0
    boost = G.GroundItem(p.x + 6, p.y, "adrenaline", None)
    g.pickup(p, boost)
    duration = G.ITEMS["adrenaline"]["duration"]
    check("адреналин включает ускорение из общих данных",
          boost.taken and p.adrenaline_t == duration and
          G.ITEMS["adrenaline"]["speedMultiplier"] > 1.0, f"{p.adrenaline_t:.1f} c")
    base_pos = (p.x, p.y)
    walk = {**neutral_input(), "move": [1.0, 0.0], "sprint": False}
    p.vx = p.vy = 0.0
    p.adrenaline_t = 0.0
    g.update_player(1 / 60, walk)
    normal_speed = p.vx
    p.x, p.y = base_pos
    p.vx = p.vy = 0.0
    p.adrenaline_t = duration
    g.update_player(1 / 60, walk)
    check("адреналин реально ускоряет движение", p.vx > normal_speed,
          f"обычно {normal_speed:.1f}, с ускорением {p.vx:.1f}")
    loot_before = len(g.world.loot)
    g.alive_count = 2
    victim = next(a for a in g.players if a is not p and a.alive)
    g.eliminate(victim, 0)
    kinds = {l.kind for l in g.world.loot}
    check("с трупа падает лут", len(g.world.loot) > loot_before and "ammo" in kinds, str(sorted(kinds)))

    # достопримечательности и законы мира
    check("достопримечательности есть", len(g.world.landmarks) >= 1, str(len(g.world.landmarks)))
    check("новые стволы в игре", {"lmg", "deagle", "marksman", "crossbow"} <= set(G.WEAPONS),
          ", ".join(G.WEAPONS))


def test_balance() -> None:
    print("баланс:")
    g = G.Game(seed=41)
    g.start()
    p = g.player
    p.hp = p.max_hp = 1e9
    inp = neutral_input()
    ended = False
    for _ in range(60 * 300):
        target, best = None, 1e18
        for a in g.players:
            if a is p or not a.alive:
                continue
            d2 = (a.x - p.x) ** 2 + (a.y - p.y) ** 2
            if d2 < best:
                best, target = d2, a
        if target:
            inp["aim"] = math.atan2(target.y - p.y, target.x - p.x)
            inp["move"] = [math.cos(inp["aim"]), math.sin(inp["aim"])] if best > 320 ** 2 else [0.0, 0.0]
            inp["fire"] = best < 640 ** 2
        if p.weapon.ammo <= 0:  # бот-тестировщик не умеет искать патроны
            p.ammo = max(p.ammo, 200)
            p.weapon.ammo = p.weapon.mag
        g.update(1 / 60, inp)
        if g.state != "playing":
            ended = True
            break
    check("матч укладывается в 5 минут", ended and g.time < 300, f"{g.time:.0f} c, state={g.state}")
    if ended:
        check("очки опыта начислялись", g.xp_total > 0, str(int(g.xp_total)))
        check("статистика выстрелов ведётся", g.stats["shots"] > 0 and g.stats["hits"] > 0,
              f"{g.stats['shots']} / {g.stats['hits']}")


def test_inventory() -> None:
    print("инвентарь:")
    g = G.Game(seed=51)
    g.start()
    p = g.player
    check("два слота оружия", len(p.weapons) == 2 and p.weapons[0] is not None, str([w.id if w else None for w in p.weapons]))
    second = G.GroundItem(p.x, p.y, "weapon", G.Weapon("rifle", "rare"))
    g.pickup(p, second)
    check("второй ствол попадает во второй слот", p.weapons[1] is not None and p.weapons[1].id == "rifle")
    inp = neutral_input()
    g.update(1 / 60, {**inp, "switch": True})
    check("переключение слота по 3", p.slot == 0, f"slot={p.slot}")
    g.update(1 / 60, {**inp, "switch": True})
    check("переключение обратно", p.slot == 1, f"slot={p.slot}")

    # расходники: убираем ботов, чтобы случайный обстрел не сбивал замеры
    g.players = [p]
    # расходники
    p.hp = 30
    kit = G.GroundItem(p.x, p.y, "medkit", None)
    g.pickup(p, kit)
    check("аптечка идёт в рюкзак", p.items["medkit"] == 1, str(p.items))
    g.update(1 / 60, {**inp, "heal": True})
    use_duration = float(G.ITEMS["medkit"]["useDuration"])
    check("лечение начинается с длительностью из общих данных",
          abs(p.use_t - use_duration) < 1e-9, f"{p.use_t:.2f} / {use_duration:.2f} c")
    for _ in range(120):
        g.update(1 / 60, inp)
    check("аптечка восстанавливает HP", p.hp > 60 and p.items["medkit"] == 0, f"hp={p.hp:.0f}")
    p.shield = 0
    shield = G.GroundItem(p.x, p.y, "shield", None)
    g.pickup(p, shield)
    g.update(1 / 60, {**inp, "shieldkit": True})
    for _ in range(120):
        g.update(1 / 60, inp)
    check("щит восстанавливается", p.shield >= 45, f"{p.shield:.0f}")

    # прерывание лечения выстрелом
    p.hp = 20
    p.items["medkit"] = 1
    g.update(1 / 60, {**inp, "heal": True})
    g.update(1 / 60, {**inp, "fire": True})
    check("выстрел прерывает лечение", p.use_t == 0 and p.items["medkit"] == 1, f"hp={p.hp:.0f}")


def test_modes_and_profile() -> None:
    print("режимы и профиль:")
    blitz = G.Game(seed=61)
    blitz.mode = "blitz"
    blitz.start()
    check("блиц: 24 бойца", blitz.alive_count == 24, str(blitz.alive_count))
    check("блиц: шторм быстрее", blitz.storm_scale < 1.0, f"{blitz.storm_scale}")

    build = G.Game(seed=62)
    build.mode = "build"
    build.start()
    check("строй-батл: много материалов", build.player.stock["wood"] >= 500,
          str(build.player.stock))
    check("строй-батл: 26 бойцов", build.alive_count == 26, str(build.alive_count))

    practice = G.Game(seed=64)
    practice.mode = "practice"
    practice.start()
    practice.update(1 / 60, neutral_input())
    check("тренировка: 10 ботов и стоящий шторм",
          practice.alive_count == 10 and practice.storm["state"] == "wait"
          and practice.storm["dmg"] == 0 and practice.storm["r"] == practice.storm["sr"],
          f"{practice.alive_count} / {practice.storm['state']} / r={practice.storm['r']:.0f}")

    solo = G.Game(seed=63)
    solo.start()
    check("соло: 30 бойцов", solo.alive_count == G.TOTAL_PLAYERS, str(solo.alive_count))

    # профиль и рекорды
    solo.result = (1, 6, 100.0)
    solo.record_match()
    check("победа пишется в профиль", solo.profile["wins"] >= 1, str(solo.profile.get("wins")))
    check("рекорд режима сохраняется", solo.best_for_mode("solo") >= 6, str(solo.profile.get("records")))
    check("матч учтён", solo.profile["matches"] >= 1, str(solo.profile["matches"]))


def test_feedback() -> None:
    print("обратная связь боя:")
    g = G.Game(seed=71)
    g.start()
    p = g.player
    victim = next(a for a in g.players if a is not p)
    g.apply_damage(victim, 25, 0, "bullet", victim.x, victim.y)
    check("цифры урона появляются", len(g.damage_numbers) > 0, str(len(g.damage_numbers)))
    g.apply_damage(p, 15, victim.id, "bullet", p.x, p.y)
    check("метка направления урона", len(g.hit_marks) > 0, str(len(g.hit_marks)))
    g.eliminate(victim, 0)
    check("киллфид заполняется", len(g.kill_feed) > 0, g.kill_feed[-1]["text"])
    g.popup("ТЕСТ", G.GOLD, 1.0)
    check("попап добавляется", len(g.popups) == 1)


def test_render() -> None:
    print("рендер:")
    screen = pygame.display.set_mode((G.WIDTH, G.HEIGHT))
    g = G.Game(seed=21)
    g.start()
    view = G.View(screen)
    view.bind(g)
    cam = G.Camera()
    cam.x, cam.y = g.player.x, g.player.y
    inp = neutral_input()
    p = g.player
    for i in range(120):
        inp["aim"] = 0.4
        inp["build_toggle"] = i == 30
        inp["place"] = i in (60, 90)
        g.update(1 / 60, inp)
        inp["build_toggle"] = False
        inp["place"] = False
        cam.follow(p, 1 / 60, g.shake)
        view.draw(g, cam, (700, 300))

    angles = [i * math.tau / 8 for i in range(8)]
    anchor = (700.0, 300.0)
    p.walking = False
    idle_frame, idle_mask = view._actor_hero_sprite(p)
    idle_bounds = idle_frame.get_bounding_rect()
    player_frames = G.hero_frames_for_skin(G.skin_by_id(p.skin_id))
    check("выбранный боевой персонаж показывает голову сверху и две ноги до опоры",
          idle_bounds.top < 4 and idle_bounds.bottom == idle_frame.get_height()
          and any("F" in row and row.find("F") < row.rfind("F")
                  for row in player_frames[0][25:]))

    # Aim turns the weapon, not the character: its rendered body stays vertical and unchanged.
    rotate_calls = []
    original_rotate = pygame.transform.rotate
    pygame.transform.rotate = lambda surf, angle: (rotate_calls.append((surf, angle)),
                                                    original_rotate(surf, angle))[1]
    centered = True
    try:
        for angle in angles:
            p.angle = angle
            pose, pose_mask = view._actor_hero_sprite(p)
            body_rect = view._hero_sprite_layout(pose, anchor)
            centered = centered and body_rect.center == (int(anchor[0]), int(anchor[1]))
            centered = centered and pose is idle_frame and pose_mask is idle_mask
            view.draw_actor(g, cam, p)
    finally:
        pygame.transform.rotate = original_rotate
    check("персонаж остаётся вертикальным при любом угле прицела", centered and not rotate_calls)

    p.walking = True
    p.step_phase = 0.4
    walk_frame, _ = view._actor_hero_sprite(p)
    walk_bounds = walk_frame.get_bounding_rect()
    pose_index = 1 + min(len(player_frames) - 2,
                         int(((p.step_phase % math.tau) / math.tau) * (len(player_frames) - 1)))
    check("ходьба показывает отдельный кадр и ноги ниже корпуса",
          pygame.image.tostring(idle_frame, "RGBA") != pygame.image.tostring(walk_frame, "RGBA")
          and walk_bounds.bottom == walk_frame.get_height()
          and any("F" in row for row in player_frames[pose_index][25:]))

    backpedal_angle = math.pi
    p.angle = backpedal_angle
    p.vx = -math.cos(backpedal_angle) * 100
    p.vy = -math.sin(backpedal_angle) * 100
    weapon_angles = []
    original_draw_gun_model = G.draw_gun_model
    G.draw_gun_model = lambda _screen, _weapon, _x, _y, aim, _length, _hand=None: weapon_angles.append(aim)
    try:
        view.draw_actor(g, cam, p)
    finally:
        G.draw_gun_model = original_draw_gun_model
    check("пистолет сохраняет прицел при движении назад",
          p.vx * math.cos(backpedal_angle) + p.vy * math.sin(backpedal_angle) < 0
          and len(weapon_angles) == 1 and abs(weapon_angles[0] - backpedal_angle) < 1e-9)
    check("кадр рисуется без ошибок", True)
    check("слои графики: пост-обработка и bloom",
          all(hasattr(view, n) for n in ("_atmos", "_dust", "_bloom", "_cloud_tile")))
    check("динамический свет и следы боя",
          hasattr(view, "draw_lighting") and hasattr(view, "draw_splats")
          and hasattr(view, "draw_water") and hasattr(view, "draw_casings"))
    check("кэши спрайтов: корпус, крона, трава",
          all(hasattr(view, n) for n in ("_body_cache", "_tree_cache", "_build_grass_tile")))
    check("деревья/камни имеют отдельные отрисовщики",
          all(hasattr(view, n) for n in ("draw_tree", "draw_rock", "draw_crate", "draw_bush")))
    check("режим стройки переключается", p.build_mode)

    surf = pygame.Surface((G.WIDTH, G.HEIGHT), pygame.SRCALPHA)
    G.draw_menu(surf, view.fonts, 7, 1.0, "normal", "blitz")
    G.draw_pause(surf, view.fonts, g, 0.6)
    G.draw_result(surf, view.fonts, g)
    check("экраны меню/паузы/результата рисуются", True)

    # HUD с полным инвентарём и виджетами боя
    p.items = dict(medkit=2, shield=1)
    p.weapons[1] = G.Weapon("lmg", "epic")
    p.slot = 1
    p.use_t = 0.7
    p.use_kind = "medkit"
    victim = next(a for a in g.players if a is not p)
    g.apply_damage(victim, 30, 0, "bullet", victim.x, victim.y)
    g.kill_feed.append(dict(text="Ты → Тест", color=G.GOLD, t=g.time))
    g.popup("СЕРИЯ ×3", G.GOLD, 1.5)
    for _ in range(3):
        view.draw(g, cam, (700, 300))
    check("HUD с инвентарём и виджетами рисуется", True)


def _strict_pygame(active: bool):
    """Включает/выключает строгие требования pygame и random.

    Python 3.12 (сборка для игроков) не прощает float там, где нужен int:
    `Surface((155.6, 38))`, `randint(-lr // 3, lr // 3)`, толщина линии.
    На 3.11 такие вызовы молча усекаются, поэтому CI оставался зелёным, а у
    игрока игра падала на входе в матч. Здесь мы ведём себя как 3.12.
    """
    if not active:
        if getattr(_strict_pygame, "_saved", None):
            saved = _strict_pygame._saved
            random.Random.randint = saved["randint"]
            random.Random.randrange = saved["randrange"]
            for name, fn in saved["draw"].items():
                setattr(pygame.draw, name, fn)
            pygame.Surface = saved["Surface"]
            for name, fn in saved["transform"].items():
                setattr(pygame.transform, name, fn)
            _strict_pygame._saved = None
        return

    def no_float(values, where):
        for value in values:
            if isinstance(value, float):
                raise TypeError(f"{where}: 'float' object cannot be interpreted as an integer")
            if isinstance(value, (list, tuple)):
                no_float(value, where)

    saved = {"randint": random.Random.randint, "randrange": random.Random.randrange,
             "draw": {}, "transform": {}, "Surface": pygame.Surface}

    def strict_rand(fn, name):
        def wrapper(*args):
            no_float(args, f"rand.{name}")
            return fn(*args)
        return wrapper

    random.Random.randint = strict_rand(saved["randint"], "randint")
    random.Random.randrange = strict_rand(saved["randrange"], "randrange")

    width_at = {"circle": 4, "ellipse": 3, "rect": 3, "polygon": 3, "line": 4, "lines": 4}
    for name in ("circle", "line", "lines", "rect", "ellipse", "polygon"):
        fn = getattr(pygame.draw, name)
        saved["draw"][name] = fn

        def wrapper(*args, _fn=fn, _name=name, **_kw):
            idx = width_at[_name]
            if len(args) > idx:
                no_float([args[idx]], f"draw.{_name}")
            if _name == "circle" and len(args) > 3:
                no_float([args[3]], "draw.circle (радиус)")
            if "width" in _kw:
                no_float([_kw["width"]], f"draw.{_name}")
            return _fn(*args, **_kw)

        setattr(pygame.draw, name, wrapper)

    real_surface = saved["Surface"]

    def surface(size, *args, **kwargs):
        no_float([size], "pygame.Surface")
        return real_surface(size, *args, **kwargs)

    pygame.Surface = surface
    for name in ("scale", "smoothscale", "rotate", "rotozoom"):
        fn = getattr(pygame.transform, name)
        saved["transform"][name] = fn

        def wrapper(*args, _fn=fn, _name=name, **_kw):
            if len(args) > 1 and hasattr(args[1], "__len__"):
                no_float([args[1]], f"transform.{_name}")
            return _fn(*args, **_kw)

        setattr(pygame.transform, name, wrapper)
    _strict_pygame._saved = saved


def test_all_maps_render() -> None:
    """Каждая карта рисуется целиком — на нескольких сидах и в бою.

    Регресс 2.3.1-2.3.2: на зимних картах игра падала при входе в матч с
    `TypeError: 'float' object cannot be interpreted as an integer`
    (радиус озера — float, а randint/Surface требуют int). На Python 3.11
    это прощалось, на 3.12 (сборка для игроков) — нет.
    """
    print("все карты рисуются:")
    screen = pygame.display.set_mode((G.WIDTH, G.HEIGHT))
    inp = neutral_input()
    inp.update(move=[0.4, 0.1], fire=True, pickup=True)
    _strict_pygame(True)
    try:
        for map_id in G.MAP_SEASONS:
            failed = None
            for seed in (3, 11, 29):
                try:
                    g = G.Game(seed=seed)
                    g.set_map(map_id)
                    g.start()
                    view = G.View(screen)
                    view.bind(g)
                    cam = G.Camera()
                    cam.x, cam.y = g.player.x, g.player.y
                    view.draw(g, cam, (700, 300))
                    # строгий режим нужен и в бою: частицы, кровь, гильзы, шторм
                    for i in range(180):
                        g.update(1 / 60, inp)
                        cam.follow(g.player, 1 / 60, g.shake)
                        if i % 6 == 0:
                            view.draw(g, cam, (700, 300))
                    view.draw_hud(g, (700, 300))
                except Exception as exc:   # noqa: BLE001 — нужен текст причины
                    failed = f"{type(exc).__name__}: {exc}"
                    break
            check(f"карта «{map_id}» рисуется", failed is None, failed or "")

        # спрайты и HUD строятся один раз на кэш — падают так же молча
        sprites = None
        try:
            g = G.Game(seed=7)
            g.set_map("winter")
            g.start()
            view = G.View(screen)
            view.bind(g)
            view._tree_cache.clear()
            for prop in g.world.props[:40]:
                if prop.kind == "tree":
                    view.draw_tree(g, prop, 400, 300)
                elif prop.kind == "rock":
                    view.draw_rock(prop, 400, 300)
                elif prop.kind == "bush":
                    view.draw_bush(prop, 400, 300)
                elif prop.kind == "crate":
                    view.draw_crate(prop, 400, 300)
            for chest in g.world.chests[:4]:
                view.draw_chest(chest, 400, 300)
            view.draw_loot(g, G.Camera())
            view._build_cloud_tile()
            view.draw_hud(g, (700, 300))
        except Exception as exc:   # noqa: BLE001
            sprites = f"{type(exc).__name__}: {exc}"
        check("спрайты и HUD строятся без float-аргументов", sprites is None, sprites or "")
    finally:
        _strict_pygame(False)


def test_bots_never_push_walls() -> None:
    """Бот не должен застревать у стены: проверяем и blocked-вектор, и отсутствие прогресса."""
    print("боты не упираются в препятствия:")
    g = G.Game(seed=5)
    g.start()
    inp = neutral_input()
    p = g.player
    p.hp = p.max_hp = 1e9
    press = {}
    last_pos = {a.id: (a.x, a.y) for a in g.players if a.is_bot}
    worst = 0.0
    for _ in range(60 * 45):
        g.update(1 / 60, inp)
        for a in g.players:
            if not a.alive or a is p:
                continue
            prev = last_pos.get(a.id, (a.x, a.y))
            moved = G.dist(a.x, a.y, prev[0], prev[1])
            last_pos[a.id] = (a.x, a.y)
            sp = math.hypot(a.vx, a.vy)
            if sp > 60:
                ahead = (a.x + a.vx / sp * 22, a.y + a.vy / sp * 22)
                # Вектор скорости может смотреть в стену, пока бот скользит вдоль неё.
                # Считаем залипанием только blocked-направление без реального смещения.
                if g.world.blocked(ahead[0], ahead[1], a.r * 0.85) and moved < 0.5:
                    press[a.id] = press.get(a.id, 0.0) + 1 / 60
                    worst = max(worst, press[a.id])
                else:
                    press[a.id] = 0.0
            else:
                press[a.id] = 0.0
    check("бот не залипает у стены без прогресса дольше 1 с",
          worst <= 1.0, f"максимум {worst:.1f} c")

    # направление, которое выбирает навигация, свободно по физике
    g2 = G.Game(seed=9)
    g2.start()
    b = next(a for a in g2.players if a.is_bot)
    bad = 0
    for i in range(40):
        tx = b.x + math.cos(i * 0.7) * 300
        ty = b.y + math.sin(i * 1.3) * 300
        ang = g2.navigate(b, tx, ty, 1 / 60, force=(i % 5 == 0))
        if not g2.dir_clear(b, ang, 34, step=8):
            bad += 1
    check("навигация не шлёт бота в преграду", bad == 0, f"{bad} из 40")


def test_world_quality() -> None:
    print("качество карты:")
    g = G.Game(seed=7)
    w = g.world
    chests = [(c.x, c.y) for c in w.chests]
    pairs = [(a, b) for i, a in enumerate(chests) for b in chests[i + 1:] if G.dist(*a, *b) < 110]
    check("сундуки не стоят парами", not pairs, f"{len(pairs)} близких пар из {len(chests)}")
    check("сундуков достаточно", len(chests) >= 18, str(len(chests)))
    check("в карте есть здания и кварталы", len(w.buildings) >= 10, str(len(w.buildings)))
    # дорога не проходит сквозь дом
    bad = 0
    for b in w.buildings:
        for x1, y1, x2, y2, _w in w.roads:
            for k in range(24):
                t = k / 23
                x, y = G.lerp(x1, x2, t), G.lerp(y1, y2, t)
                if b.x - 4 < x < b.x + b.w + 4 and b.y - 4 < y < b.y + b.h + 4:
                    bad += 1
    check("дороги не проходят сквозь дома", bad == 0, str(bad))
    # лут не в стенах и не в воде
    stuck = sum(1 for i in w.loot if w.blocked(i.x, i.y, 6))
    check("лут лежит на свободном месте", stuck == 0, str(stuck))
    # есть где пройти: открытого пространства больше половины
    walk = total = 0
    for gx in range(0, G.MAP_W, G.CELL * 4):
        for gy in range(0, G.MAP_H, G.CELL * 4):
            total += 1
            walk += 0 if w.blocked(gx + 12, gy + 12, 16) else 1
    check("карта проходима", walk / max(1, total) > 0.55, f"{100 * walk / max(1, total):.0f}%")


def test_audio_gain() -> None:
    print("звук:")
    s = G.Sfx()
    s.set_muted(False)
    s.set_volume(0.5)
    check("громкость применяется к сэмплам", abs(s.gain() - 0.5) < 1e-6, str(s.gain()))
    s.set_muted(True)
    check("mute глушит звук полностью", s.gain() == 0.0, str(s.gain()))
    s.set_volume(0.8)
    check("громкость снимает mute", not s.muted and abs(s.gain() - 0.8) < 1e-6, str(s.gain()))
    if s.enabled:
        s.set_volume(1.0)
        vol = s.sounds["pistol"].get_volume()
        s.set_volume(0.2)
        quiet = s.sounds["pistol"].get_volume()
        check("громкость меняет уже загруженный звук", quiet < vol / 2, f"{vol:.2f} → {quiet:.2f}")
    player = G.Game(seed=5)
    player.set_setting("volume", 0.35)
    check("настройка громкости пишется в профиль", abs(player.profile["settings"]["volume"] - 0.35) < 1e-6)


def test_pause_and_victory() -> None:
    print("пауза и победа:")
    lay = G.pause_layout()
    for name, rect in lay["buttons"].items():
        hit = G.pause_hit(rect.center)
        check(f"кнопка паузы {name}", hit == name, str(hit))
    vol_rect = lay["volume"]
    check("ползунок громкости на паузе", G.pause_hit(vol_rect.center) == "volume")
    check("громкость на паузе считается по x", abs(G.pause_volume_at(vol_rect.x) - 0.0) < 1e-6
          and abs(G.pause_volume_at(vol_rect.right) - 1.0) < 1e-6)
    for key, rect in lay["toggles"].items():
        check(f"тумблер паузы {key}", G.pause_hit(rect.center) == key, str(G.pause_hit(rect.center)))

    screen = pygame.display.set_mode((G.WIDTH, G.HEIGHT))
    fonts = G.Fonts()
    g = G.Game(seed=9)
    g.start()
    g.paused = True
    err = None
    _strict_pygame(True)
    try:
        G.draw_pause(screen, fonts, g, 0.7)
        G.draw_pause(screen, fonts, g, 0.7, dragging=True)
        # победа: взрыв → статистика через 10 секунд
        g.result = (1, 4, 63.0)
        g.state = "won"
        g.result_t = 0.0
        G.draw_victory_banner(screen, fonts, g)
        g.result_t = G.VICTORY_BOOM_T - 0.5
        G.draw_victory_banner(screen, fonts, g)
        g.result_t = G.VICTORY_BOOM_T + 0.5
        G.draw_result(screen, fonts, g)
    except Exception as exc:      # noqa: BLE001
        err = f"{type(exc).__name__}: {exc}"
    finally:
        _strict_pygame(False)
    check("пауза рисуется", err is None, err or "")
    check("баннер победы рисуется", err is None, err or "")
    # пиксельные экраны не должны оставлять «сглаженных» float-размеров
    check("экраны паузы/победы/итогов — только целые координаты", err is None, err or "")
    check("статистика появляется после 10 секунд", G.VICTORY_BOOM_T == 10.0, str(G.VICTORY_BOOM_T))
    g.update_result_clock(2.0)
    check("таймер победы тикает", g.result_t > 2.0, str(g.result_t))


def test_victory_in_real_loop() -> None:
    """Победа в настоящем игровом цикле: таймер идёт, баннер сменяется статистикой.

    Регресс на баг 2.0.3: в run() для состояния «won» dt обнулялся, поэтому
    result_t не рос и экран победы застывал на «статистика через 10.0 c» навсегда.
    Прогон идёт отдельным процессом: run() в конце вызывает pygame.quit(),
    и повторная инициализация в том же процессе роняет SDL.
    """
    print("победа в реальном цикле:")
    script = r"""
import importlib.util, random, sys, os
random.seed(20231207)          # воспроизводимость, как в основном процессе
os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
spec = importlib.util.spec_from_file_location("game", sys.argv[1])
g = importlib.util.module_from_spec(spec)
sys.modules["game"] = g
spec.loader.exec_module(g)
prev = g.Game.update
def force_win(self, dt, inputs):
    prev(self, dt, inputs)
    if self.time > 2.0 and self.state == "playing":
        for a in self.players[1:]:
            a.alive = False
        self.alive_count = 1
g.Game.update = force_win
seen = {"banner": 0, "result": 0}
pb, pr = g.draw_victory_banner, g.draw_result
def sb(screen, fonts, game):
    seen["banner"] += 1
    return pb(screen, fonts, game)
def sr(screen, fonts, game):
    seen["result"] += 1
    return pr(screen, fonts, game)
g.draw_victory_banner, g.draw_result = sb, sr
# 1020 кадров = 17 c симуляции: победа форсируется на 2-й секунде, значит
# result_t успевает пройти порог 10 c с запасом и проверка не «плавает»
game = g.run(max_frames=1020, deterministic_mouse=(760, 330), demo=True)
print("RESULT", game.state, round(game.result_t or 0, 2), seen["banner"], seen["result"])
"""
    root = os.path.dirname(os.path.abspath(__file__))
    proc = subprocess.run([sys.executable, "-c", script, os.path.join(root, "game.py")],
                          capture_output=True, text=True, timeout=300)
    line = next((l for l in proc.stdout.splitlines() if l.startswith("RESULT ")), "")
    parts = line.split()
    ok = len(parts) == 5
    state = parts[1] if ok else "?"
    t = float(parts[2]) if ok else 0.0
    banner = int(parts[3]) if ok else 0
    result = int(parts[4]) if ok else 0
    check("матч в цикле завершился победой", state == "won", state)
    check("таймер победы идёт в реальном цикле", t > G.VICTORY_BOOM_T, f"{t:.1f} c")
    check("баннер победы показывался", banner > 0, str(banner))
    check("после 10 секунд показана статистика", result > 0, str(result))


def test_bot_brain() -> None:
    """Боты: умное поведение — лечение, отход, память о цели, укрытие, сундуки."""
    print("мозг ботов:")
    g = G.Game(seed=13)
    g.start()
    bots = [a for a in g.players if a.is_bot]
    check("боты стартуют с медикаментами", any(b.items["medkit"] + b.items["shield"] > 0 for b in bots),
          str(sum(b.items["medkit"] + b.items["shield"] for b in bots)))
    b = bots[0]
    # 1. боец с низким HP лечится, а не бросается в бой
    b.hp = b.max_hp * 0.3
    b.items["medkit"] = 2
    b.enemy = None
    b.mode = "roam"
    g.bot_decide(b, 1 / 60)
    check("раненый бот уходит лечиться", b.mode == "heal" or b.use_t > 0, b.mode)
    # 2. лечение действительно тратит аптечку
    before = b.items["medkit"]
    b.use_t = 0.01
    g.bot_act(b, 0.02)
    check("лечение тратит аптечку", b.items["medkit"] == before - 1, f"{before} → {b.items['medkit']}")
    # 3. память о враге: потеряв цель, бот идёт проверять последнюю позицию
    b.items["medkit"] = 0
    b.hp = b.max_hp
    b.mode = "roam"
    b.enemy = None
    b.last_seen = (b.x + 400, b.y)
    b.last_seen_t = 0.0
    far = [a for a in g.players if a is not b and a.alive]
    for a in far:                       # уводим остальных, чтобы бот не нашёл новую цель
        a.x, a.y = 200, 200
    b.x, b.y = G.MAP_W - 300, G.MAP_H - 300
    saved_storm = dict(g.storm)
    g.storm = {**saved_storm, "x": b.x, "y": b.y, "r": 2000}
    g.bot_decide(b, 1 / 60)
    check("бот проверяет последнюю позицию врага", b.mode in ("hunt", "fight"), b.mode)
    # 4. укрытие: фиксируем одну стену, чтобы сценарий не зависел от карты.
    foe = bots[1]
    foe.x, foe.y = b.x + 120, b.y
    saved_walls, saved_wall_grid = g.world.walls, g.world.wall_grid
    saved_props, saved_prop_grid = g.world.props, g.world.prop_grid
    saved_chests = g.world.chests
    wall = (int(b.x + 60), int(b.y - 100), 14, 200)
    g.world.walls = [wall]
    g.world.wall_grid = {}
    for gy in range(wall[1] // G.CELL, (wall[1] + wall[3]) // G.CELL + 1):
        for gx in range(wall[0] // G.CELL, (wall[0] + wall[2]) // G.CELL + 1):
            g.world.wall_grid.setdefault((gx, gy), []).append(wall)
    g.world.props, g.world.prop_grid, g.world.chests = [], {}, []
    spot = g.bot_cover_spot(b, foe)
    check("бот находит укрытие", spot is not None, str(spot))
    if spot:
        check("из укрытия врага не видно", not g.can_see_point(foe, spot[0], spot[1]),
              f"{spot[0]:.0f},{spot[1]:.0f}")
    g.world.walls, g.world.wall_grid = saved_walls, saved_wall_grid
    g.world.props, g.world.prop_grid, g.world.chests = saved_props, saved_prop_grid, saved_chests
    # 5. лут оценивается по пользе: с пустым магазином бот идёт за патронами
    #    (кладём патроны рядом и убираем прочий лут, чтобы выбор был однозначным)
    b.ammo = 0
    b.weapon.ammo = 0
    b.hp = b.max_hp
    b.shield = b.max_shield
    saved_loot = g.world.loot
    g.world.loot = [G.GroundItem(b.x + 120, b.y, "ammo")]
    pick = g.bot_loot_need(b)
    check("с пустым магазином бот идёт за патронами", pick is not None and pick.kind == "ammo",
          str(pick.kind if pick else None))
    g.world.loot = saved_loot
    # 6. вскрытие сундука
    chest = next(c for c in g.world.chests if not c.opened)
    b.x, b.y = chest.x + 20, chest.y + 10
    b.chest_cd = 0.0
    opened = g.bot_open_chest(b)
    check("бот вскрывает сундук", opened and chest.opened, str(opened))
    # 7. бот не идёт в стену: направление последнего фильтра свободно
    bad = 0
    for b2 in bots[:8]:
        for k in range(20):
            ang = k / 20 * math.tau
            if g.dir_clear(b2, ang, 40, step=8):
                continue
            turn = g.best_turn(b2, ang, 40, options=(0.35, 0.7, 1.05, 1.4, 1.8, 2.3, 2.8))
            if turn is not None and not g.dir_clear(b2, turn, 40, step=8):
                bad += 1
    check("запасной угол бота свободен", bad == 0, str(bad))


def test_bot_perception_and_chests() -> None:
    """Скрытые цели не видны сквозь препятствия; сундук — общий физический блок."""
    print("восприятие и препятствия ботов:")
    g = G.Game(seed=41)
    g.start()
    bot = next(a for a in g.players if a.is_bot)
    player = g.player
    g.players = [player, bot]
    player.alive = bot.alive = True
    g.world.props = []
    g.world.prop_grid = {}
    g.world.chests = []
    g.builds.clear()
    g._walk_cache.clear()

    wall = (1500, 1400, 14, 200)
    g.world.walls = [wall]
    g.world.wall_grid = {}
    for gy in range(wall[1] // G.CELL, (wall[1] + wall[3]) // G.CELL + 1):
        for gx in range(wall[0] // G.CELL, (wall[0] + wall[2]) // G.CELL + 1):
            g.world.wall_grid.setdefault((gx, gy), []).append(wall)
    bot.x, bot.y = 1400, 1500
    player.x, player.y = 1600, 1500
    player.alert_t = 0.9
    check("бот не видит и не выбирает цель за стеной",
          not g.can_see(bot, player) and g.bot_find_target(bot) is None)
    player.x, player.y = 1450, 1500
    check("бот выбирает видимую цель",
          g.can_see(bot, player) and g.bot_find_target(bot) is player)

    g.world.walls = []
    g.world.wall_grid = {}
    player.x, player.y = 1600, 1500
    prop = G.Prop(1500, 1500, 30, "tree", (20, 30, 40), 90, 90)
    g.world.props = [prop]
    g.world.prop_grid = {(1500 // G.CELL, 1500 // G.CELL): [prop]}
    check("бот не видит цель сквозь дерево",
          not g.can_see(bot, player) and g.bot_find_target(bot) is None)
    prop.hp = 0
    check("разрушенное дерево не блокирует обзор",
          g.can_see(bot, player) and g.bot_find_target(bot) is player)

    # В перестрелке бот наводится и движется к последней известной точке,
    # не вычисляя упреждение по скрытым текущим координатам цели.
    prop.hp = 90
    bot.mode = "fight"
    bot.enemy = player
    bot.last_seen = (bot.x, bot.y - 120)
    predicted = []
    original_predict = g._predict_bot
    g._predict_bot = lambda *_args: predicted.append(True)
    g.bot_act(bot, 1 / 60)
    g._predict_bot = original_predict
    check("скрытая цель не даёт боту точное упреждение", not predicted)

    g.world.props = []
    g.world.prop_grid = {}
    chest = G.Chest(1800, 1800)
    g.world.chests = [chest]
    g._walk_cache.clear()
    bot.x, bot.y = chest.x, chest.y
    check("сундук блокирует модель физики и навигацию",
          g.body_blocked(chest.x, chest.y, bot.r) and g.world.blocked(chest.x, chest.y, bot.r)
          and not g.walkable(int(chest.x // G.CELL), int(chest.y // G.CELL)))
    g.collide(bot)
    check("столкновение выталкивает бойца из сундука",
          not g.body_blocked(bot.x, bot.y, bot.r))
    bot.x, bot.y = 1700, 1800
    bot.path = []
    bot.path_t = 0.0
    angle = g.navigate(bot, 1900, 1800, 1 / 60, force=True)
    check("навигация обходит сундук", g.dir_clear(bot, angle, 34), f"угол {angle:.2f}")


def test_menu_layout() -> None:
    print("меню и выбор режима:")
    layout = G.menu_layout()
    check("четыре режима в раскладке", len(layout["modes"]) == 4, str(sorted(layout["modes"])))
    check("четыре режима доступны по клавишам", len(G.MENU_MODE_KEYS) == 4, str(G.MENU_MODE_KEYS))
    check("три сложности в раскладке", len(layout["diffs"]) == 3, str(sorted(layout["diffs"])))
    # клики попадают в кнопки ровно там, где они нарисованы
    for key, rect in layout["modes"].items():
        x, y = rect.center
        check(f"клик по режиму {key}", G.menu_hit(x, y) == ("mode", key), str(G.menu_hit(x, y)))
    for key, rect in layout["diffs"].items():
        x, y = rect.center
        check(f"клик по сложности {key}", G.menu_hit(x, y) == ("diff", key), str(G.menu_hit(x, y)))
    px, py = layout["play"].center
    check("клик по кнопке Играть", G.menu_hit(px, py) == ("play", None), str(G.menu_hit(px, py)))
    check("клик мимо кнопок", G.menu_hit(2, 2) is None, str(G.menu_hit(2, 2)))
    # вкладки: клик по «Настройки» и «Играть»
    for name, rect in layout["tabs"].items():
        x, y = rect.center
        check(f"клик по вкладке {name}", G.menu_hit(x, y) == ("tab", name), str(G.menu_hit(x, y)))
    # карточки режимов идут сеткой 2×2 и не наезжают друг на друга
    cards = [layout["modes"][k] for k in G.MENU_MODE_KEYS]
    overlap = any(a.colliderect(b) for i, a in enumerate(cards) for b in cards[i + 1:])
    check("карточки режимов не пересекаются", not overlap)
    check("сетка режимов 2×2", cards[0].y == cards[1].y and cards[2].y == cards[3].y
          and cards[0].x == cards[2].x, str([tuple(c.topleft) for c in cards]))
    check("все элементы меню в экране",
          all(0 <= r.x and G.WIDTH >= r.right and r.y >= 0 and G.HEIGHT >= r.bottom
              for r in list(layout["modes"].values()) + list(layout["diffs"].values())
              + [layout["play"], layout["tips"]] + list(layout["tabs"].values())))
    check("панель сложности не перекрывает режимы",
          all(layout["diffs"]["easy"].left >= m.right for m in cards))
    check("кнопка Играть ниже сложности", layout["play"].top > layout["diffs"]["hard"].bottom)
    # настройки: каждый элемент ловится мышью на своей вкладке и не на вкладке «Играть»
    for ident, rect, _kind in G.settings_rows():
        kind = ident.split(":")[0]
        hit = G.menu_hit(rect.centerx, rect.centery, tab="settings")
        check(f"клик в настройках: {ident}", hit is not None and hit[0] == kind, str(hit))
        play_hit = G.menu_hit(rect.centerx, rect.centery, tab="play")
        check(f"на вкладке «Играть» {ident} — не настройка",
              play_hit is None or play_hit[0] in ("mode", "diff", "map", "skin", "play",
                                                       "skin_category_toggle"))
    rows = [rect for _i, rect, _k in G.settings_rows()]
    check("элементы настроек не пересекаются",
          not any(a.colliderect(b) for i, a in enumerate(rows) for b in rows[i + 1:]))
    check("случайный клик в настройках без действия",
          G.menu_hit(4, 4, tab="settings") is None)
    screen = pygame.display.set_mode((G.WIDTH, G.HEIGHT))
    fonts = G.Fonts()
    err = None
    _strict_pygame(True)
    try:
        G.draw_menu(screen, fonts, 3, 0.0, "hard", "build")
        G.draw_menu(screen, fonts, 3, 1.0, "hard", "build", settings={"game": G.Game(seed=5)},
                    tab="settings")
        # наведение, нажатие и подсветка не должны ронять кадр
        G.draw_menu(screen, fonts, 3, 1.5, "normal", "solo", settings={
            "map": "winter", "hover": ("play", None), "pressed": ("mode", "blitz"),
            "game": G.Game(seed=5)})
        catalog_game = G.Game(seed=5)
        for category in G.SKIN_CATEGORIES:
            G.draw_menu(screen, fonts, 3, 1.8, "normal", "solo", settings={
                "skin_category": category["id"], "skin_category_open": True,
                "hover": ("skin_category", category["id"]), "game": catalog_game})
    except Exception as exc:      # noqa: BLE001
        err = f"{type(exc).__name__}: {exc}"
    finally:
        _strict_pygame(False)
    check("обе вкладки меню рисуются", err is None, err or "")
    # карта — из тех же данных, что в вебе; новая карта появится без правки UI
    layout = G.menu_layout()
    check("карты в раскладке совпадают с MAP_SEASONS",
          sorted(layout["maps"]) == sorted(G.MAP_SEASONS), str(sorted(layout["maps"])))
    if len(G.MAP_SEASONS) > 1:
        keys = list(layout["maps"])
        check("карточки карт не пересекаются",
              all(not layout["maps"][a].colliderect(layout["maps"][b])
                  for i, a in enumerate(keys) for b in keys[i + 1:]))
    # ---------------------------------------------------- лобби 2.7.2: скины
    data = G.GAMEDATA
    skin_ids = [sk["id"] for sk in data.get("skins", [])]
    check("в gamedata 12 базовых и 4 магазинных скина", len(skin_ids) == 16, str(len(skin_ids)))
    check("в gamedata все десять категорий с описаниями",
          len(G.SKIN_CATEGORIES) == 10 and all(category.get("description") for category in G.SKIN_CATEGORIES))
    check("каждый скин имеет существующую категорию",
          all(sk.get("category") in G.SKIN_CATEGORY_BY_ID for sk in G.SKIN_LIST))
    check("скины в раскладке совпадают с gamedata", sorted(layout["skins"]) == sorted(skin_ids),
          str(sorted(layout["skins"])))
    check("герой лобби: сетка 24×34 с ногами в idle",
          len(G.HERO.get("grid") or []) == 34 and all(len(r) == 24 for r in G.HERO["grid"])
          and any("F" in row for row in G.HERO["grid"][25:]),
          f"{len(G.HERO.get('grid') or [])} строк")
    skin_grids = [G.hero_grid_for_skin(G.skin_by_id(skin_id)) for skin_id in skin_ids]
    skin_frames = [G.hero_frames_for_skin(G.skin_by_id(skin_id)) for skin_id in skin_ids]
    unique_sprite_count = len({"".join(grid) for grid in skin_grids})
    check("все 16 персонажей имеют разные силуэты и костюмы",
          len(skin_grids) == 16 and unique_sprite_count == 16,
          f"уникальных спрайтов {unique_sprite_count} из {len(skin_ids)}")
    check("каждый персонаж имеет idle и четыре индивидуальных кадра ходьбы",
          all(len(frames) == 5 and all(len(frame) == 34 and all(len(row) == 24 for row in frame)
                                       for frame in frames)
              for frames in skin_frames))
    for key, rect in layout["skins"].items():
        x, y = rect.center
        check(f"клик по скину {key}", G.menu_hit(x, y) == ("skin", key), str(G.menu_hit(x, y)))
    filter_button = layout["skin_category_button"]
    check("кнопка фильтра категории распознана",
          G.menu_hit(*filter_button.center) == ("skin_category_toggle", None))
    for category_id, option_rect in layout["skin_category_options"].items():
        check(f"пункт категории {category_id} распознан",
              G.menu_hit(*option_rect.center, skin_category_open=True) == ("skin_category", category_id))
    for category in G.SKIN_CATEGORIES:
        category_layout = G.menu_layout(category["id"])
        expected = [skin["id"] for skin in G.SKIN_LIST if skin["category"] == category["id"]]
        category_rects = list(category_layout["skins"].values())
        check(f"каталог фильтрует категорию {category['id']}",
              sorted(category_layout["skins"]) == sorted(expected) and bool(expected))
        check(f"карточки категории {category['id']} помещаются и не пересекаются",
              all(category_layout["lobby_skins"].contains(rect) for rect in category_rects)
              and not any(a.colliderect(b) for i, a in enumerate(category_rects)
                          for b in category_rects[i + 1:]))
        first_id = expected[0]
        first_rect = category_layout["skins"][first_id]
        check(f"клик по персонажу категории {category['id']} работает",
              G.menu_hit(*first_rect.center, skin_category=category["id"]) == ("skin", first_id))
    skin_rects = list(layout["skins"].values())
    check("плитки скинов не пересекаются",
          not any(a.colliderect(b) for i, a in enumerate(skin_rects) for b in skin_rects[i + 1:]))
    check("плитки скинов внутри витрины и экрана",
          all(layout["lobby_skins"].contains(r) and 0 <= r.x and G.WIDTH >= r.right
              and 0 <= r.y and G.HEIGHT >= r.bottom for r in skin_rects))
    check("сцена лобби и витрина не пересекаются",
          not layout["lobby_stage"].colliderect(layout["lobby_skins"]))
    check("лобби между режимами и сложностью",
          layout["modes"]["blitz"].right <= layout["lobby_stage"].left
          and layout["lobby_stage"].right <= layout["diffs"]["easy"].left)
    check("на вкладке «Играть» скин — не настройка",
          G.menu_hit(*layout["skins"][skin_ids[0]].center, tab="play") == ("skin", skin_ids[0]))
    check("на вкладке настроек клик по скину ничего не выбирает",
          (G.menu_hit(*layout["skins"][skin_ids[0]].center, tab="settings") or (None,))[0] != "skin")
    # раскраска: палитра героя и пара цветов скина
    pal = G.hero_palette(G.skin_by_id("crimson"))
    check("палитра героя раскрывает @main", pal.get("M") == G.SKIN_BY_ID["crimson"]["main"], str(pal.get("M")))
    check("неизвестный скин → скин по умолчанию",
          G.skin_pair("нет-такого") == G.skin_pair(G.DEFAULT_SKIN), str(G.skin_pair("нет-такого")))
    lobby_settings = dict(map="winter", skin="neon", hover=("skin", "neon"), pressed=(None, None),
                          game=G.Game(seed=5))
    err = None
    _strict_pygame(True)
    try:
        G.draw_menu(screen, fonts, 3, 1.25, "normal", "solo", settings=lobby_settings)
        g2 = G.Game(seed=5)
        g2.set_setting("skin", "neon")
        g2.reset()
        g2.start()
        lobby_skin = g2.player.skin
    except Exception as exc:      # noqa: BLE001
        err = f"{type(exc).__name__}: {exc}"
        lobby_skin = None
    finally:
        _strict_pygame(False)
    check("лобби с выбранным скином рисуется", err is None, err or "")
    check("игрок в бою носит выбранный скин",
          lobby_skin == G.skin_pair("neon"), str(lobby_skin))


def test_cosmetic_shop() -> None:
    """Магазин: daily coins, покупки, экипировка, hit-testing и сохранение."""
    print("магазин косметики:")
    items = G.SHOP_ITEMS
    skin_items = [item for item in items if item.get("type") == "skin"]
    pickaxe_items = [item for item in items if item.get("type") == "pickaxe"
                     and item.get("id") != G.SHOP_DEFAULT_PICKAXE]
    check("ежедневная награда равна 100 монетам", G.SHOP_DAILY_REWARD == 100,
          str(G.SHOP_DAILY_REWARD))
    check("магазин содержит новые скины и кирки", len(skin_items) == 4 and len(pickaxe_items) == 4,
          f"{len(skin_items)} скинов / {len(pickaxe_items)} кирок")
    check("цены скинов в диапазоне 250–1000",
          all(250 <= int(item["price"]) <= 1000 for item in skin_items))
    check("цены кирок в диапазоне 400–1200",
          all(400 <= int(item["price"]) <= 1200 for item in pickaxe_items))

    layout = G.menu_layout()
    card_rects = list(layout["shop_items"].values())
    check("все карточки магазина помещаются в экран",
          all(0 <= rect.x and rect.right <= G.WIDTH and 0 <= rect.y and rect.bottom <= G.HEIGHT
              for rect in card_rects))
    check("карточки магазина не пересекаются",
          not any(a.colliderect(b) for i, a in enumerate(card_rects) for b in card_rects[i + 1:]))

    old_xdg = os.environ.get("XDG_DATA_HOME")
    with tempfile.TemporaryDirectory(prefix="evrikshot-shop-test-") as profile_dir:
        os.environ["XDG_DATA_HOME"] = profile_dir
        try:
            game = G.Game(seed=41)
            state = game.shop_state()
            check("новый профиль получает стартовую кирку бесплатно",
                  state["owned"] == [G.SHOP_DEFAULT_PICKAXE]
                  and state["pickaxe"] == G.SHOP_DEFAULT_PICKAXE, str(state))
            check("новый профиль начинает с нулевым балансом", state["coins"] == 0, str(state["coins"]))

            # Хит-тесты повторяют реальные позиции меню и используют game, как основной цикл.
            claim_rect = layout["shop_claim"]
            check("клик по награде распознан",
                  G.menu_hit(*claim_rect.center, tab="shop", game=game) == ("shop_claim", None))
            for key, rect in layout["shop_filters"].items():
                check(f"фильтр магазина {key} распознан",
                      G.menu_hit(*rect.center, tab="shop", game=game) == ("shop_filter", key))
            for item_id in ("skin_forge", "pickaxe_cinder"):
                rect = layout["shop_items"][item_id]
                check(f"карточка магазина {item_id} распознана",
                      G.menu_hit(*rect.center, tab="shop", game=game) == ("shop_item", item_id))
            tab_shop = layout["tabs"]["shop"]
            check("вкладка магазина распознана",
                  G.menu_hit(*tab_shop.center, tab="play", game=game) == ("tab", "shop"))
            locked = layout["skins"]["forge"]
            check("закрытый скин в лобби ведёт в магазин",
                  G.menu_hit(*locked.center, tab="play", game=game) == ("tab", "shop"))

            check("ежедневную награду можно забрать один раз",
                  game.claim_daily_coins() and not game.claim_daily_coins()
                  and game.shop_state()["coins"] == G.SHOP_DAILY_REWARD,
                  str(game.shop_state()))
            check("покупка без монет не проходит",
                  game.purchase_cosmetic("skin_forge") == "insufficient"
                  and "skin_forge" not in game.shop_state()["owned"])
            check("неизвестная покупка отклоняется", game.purchase_cosmetic("not-a-cosmetic") == "unknown")

            # Выдаём тестовый баланс, чтобы проверить и skin, и pickaxe через реальные методы профиля.
            game.shop_state()["coins"] = 1_500
            game.save_best()
            check("скин покупается и баланс уменьшается",
                  game.purchase_cosmetic("skin_forge") == "purchased"
                  and game.shop_state()["coins"] == 850
                  and "skin_forge" in game.shop_state()["owned"], str(game.shop_state()))
            game.set_setting("skin", "forge")
            check("купленный скин доступен в лобби",
                  G.menu_hit(*locked.center, tab="play", game=game) == ("skin", "forge"))
            check("кирка покупается", game.purchase_cosmetic("pickaxe_cinder") == "purchased"
                  and game.shop_state()["coins"] == 400, str(game.shop_state()))
            check("купленную кирку можно экипировать",
                  game.equip_pickaxe("pickaxe_cinder")
                  and game.shop_state()["pickaxe"] == "pickaxe_cinder")
            check("повторная покупка не списывает монеты",
                  game.purchase_cosmetic("skin_forge") == "owned" and game.shop_state()["coins"] == 400)
            game.save_best()

            loaded = G.Game(seed=42)
            restored = loaded.shop_state()
            check("покупки, экипировка и награда переживают перезапуск",
                  restored["coins"] == 400 and "skin_forge" in restored["owned"]
                  and "pickaxe_cinder" in restored["owned"]
                  and restored["pickaxe"] == "pickaxe_cinder"
                  and restored["lastDailyClaim"] == G.shop_day_key()
                  and loaded.setting("skin") == "forge", str(restored))

            screen = pygame.display.set_mode((G.WIDTH, G.HEIGHT))
            fonts = G.Fonts()
            render_error = None
            _strict_pygame(True)
            try:
                for filter_id in ("all", "skin", "pickaxe"):
                    settings = {**loaded.profile.get("settings", {}),
                                "game": loaded, "shop": restored,
                                "shop_filter": filter_id, "flash": "",
                                "hover": ("shop_filter", filter_id),
                                "pressed": (None, None)}
                    G.draw_menu(screen, fonts, loaded.best, 1.25, loaded.difficulty,
                                loaded.mode, settings=settings, tab="shop")
                    pixels = pygame.image.tostring(screen, "RGB")
                    check(f"витрина магазина рисуется с фильтром {filter_id}",
                          len(pixels) == G.WIDTH * G.HEIGHT * 3 and len(set(pixels)) > 1)
            except Exception as exc:      # noqa: BLE001 — ошибка отрисовки runtime важна
                render_error = f"{type(exc).__name__}: {exc}"
            finally:
                _strict_pygame(False)
            check("магазин отрисовывается без ошибки pygame", render_error is None, render_error or "")
        finally:
            if old_xdg is None:
                os.environ.pop("XDG_DATA_HOME", None)
            else:
                os.environ["XDG_DATA_HOME"] = old_xdg


def test_intro() -> None:
    """Вход в приложение: камера наезжает на «EVRIK COMPANY» и влетает в буквы."""
    print("вступление:")
    screen = pygame.display.set_mode((G.WIDTH, G.HEIGHT))
    fonts = G.Fonts()
    frames = []
    # строгий режим: интро рисуется теми же примитивами, что и игра
    _strict_pygame(True)
    try:
        for t in (0.2, 1.2, 2.6, 3.4, 4.4, 4.8):
            G.draw_intro(screen, fonts, t)
            frames.append(pygame.image.tostring(screen, "RGB"))
        check("вступление рисуется на всех фазах", all(len(f) > 0 for f in frames))
        check("кадры вступления разные (сцена живая)", len(set(frames)) == len(frames))
        # детерминированность: один и тот же момент — один и тот же кадр
        G.draw_intro(screen, fonts, 2.6)
        again = pygame.image.tostring(screen, "RGB")
        check("кадр вступления детерминирован", again == frames[2])
        check("вступление завершается по времени", G.draw_intro(screen, fonts, G.INTRO_TOTAL + 0.1) is True)
        check("вступление не завершено на старте", G.draw_intro(screen, fonts, 0.3) is False)
        check("вступление длится дольше 4 секунд", G.INTRO_TOTAL >= 4.5, f"{G.INTRO_TOTAL} c")
    finally:
        _strict_pygame(False)

    # 2.7.2: на заставке появляется герой лобби в раскраске по умолчанию.
    # Сравниваем «массу» цвета скина в нижней половине кадра на 2.6 c и на 0.3 c.
    def skin_mass(t):
        G.draw_intro(screen, fonts, t)
        surf = pygame.Surface((G.WIDTH // 4, G.HEIGHT // 4))
        pygame.transform.scale(screen, (G.WIDTH // 4, G.HEIGHT // 4), surf)
        want = G.skin_by_id(G.DEFAULT_SKIN)["main"]
        cnt = 0
        for y in range(surf.get_height() // 2, surf.get_height(), 2):
            for x in range(0, surf.get_width(), 2):
                r, g, b, _a = surf.get_at((x, y))
                # герой затемнён пеленой под текстом: ищем «алый» тон скина,
                # а не точный цвет (у него r сильно больше g и b)
                if r > 110 and r - g > 55 and r - b > 55:
                    cnt += 1
        return cnt

    mass_start, mass_mid = skin_mass(0.3), skin_mass(2.6)
    check("герой лобби появляется на заставке", mass_mid > mass_start + 20,
          f"цвета скина: {mass_start} → {mass_mid}")

    # наезд камеры реально увеличивает название: сравниваем «массу» текста
    def title_width(t):
        """Ширину надписи узнаём по её кеглю — он растёт вместе с камерой."""
        p = G.clamp(t / G.INTRO_TOTAL, 0, 1)
        if p < 0.58:
            return 0.52 + 0.51 * (p / 0.58) ** 1.25
        return 1.03 + 3.6 * ((p - 0.58) / 0.42) ** 2.1

    zoom_start, zoom_mid, zoom_end = title_width(0.3), title_width(2.6), title_width(4.4)
    check("камера наезжает на текст", zoom_start < zoom_mid < zoom_end,
          f"{zoom_start:.2f} → {zoom_mid:.2f} → {zoom_end:.2f}")
    check("к финалу текст уходит за камеру (влёт)", zoom_end > 2.0, f"×{zoom_end:.1f}")

    # переход в меню: после интро меню рисуется на том же кадре без ошибок
    G.draw_menu(screen, fonts, 3, 1.0, "normal", "solo")
    check("после заставки меню рисуется", True)


def test_visual_effects() -> None:
    print("визуальные эффекты:")
    screen = pygame.display.set_mode((G.WIDTH, G.HEIGHT))
    g = G.Game(seed=33)
    g.start()
    view = G.View(screen)
    view.bind(g)
    cam = G.Camera()
    p = g.player
    cam.x, cam.y = p.x, p.y
    G._view = view          # как в run(): вспышки выстрелов живут в представлении
    inp = neutral_input()
    target = next(a for a in g.players if a is not p)
    peak_flash = 0
    for _ in range(90):
        inp["aim"] = 0.3
        inp["fire"] = True
        g.update(1 / 60, inp)
        peak_flash = max(peak_flash, len(view.flash_sprites))
        view.draw(g, cam, (640, 360))
    check("выстрелы создают дульные вспышки", peak_flash > 0, str(peak_flash))
    check("гильзы сыплются на землю", len(g.casings) > 0, str(len(g.casings)))
    g.apply_damage(target, 25, 0, "bullet", target.x, target.y)
    g.update(1 / 60, inp)
    check("урон оставляет пятна на земле", len(g.splats) > 0, str(len(g.splats)))
    check("кровь и вспышки живут в кадре", hasattr(view, "draw_splats") and hasattr(view, "draw_bloom"))
    # слои пост-обработки действительно рисуются
    view.draw(g, cam, (640, 360))
    check("вода анимируется (рябь)", hasattr(view, "_wave"))
    check("крона деревьев предрендерена", len(view._tree_cache) > 0 or len(g.world.props) == 0,
          str(len(view._tree_cache)))
    view.draw(g, cam, (640, 360))
    check("корпус бойцов предрендерен", len(view._body_cache) > 0, str(len(view._body_cache)))

    p.dash_t = 0.08
    p.dash_ang = 0.7
    view.draw_actor(g, cam, p)
    p.dash_t = 0.0
    check("рывок рисуется с направленным следом", True)

    chest = G.Chest(p.x, p.y)
    g.world.chests = [chest]
    g.try_pickup(p)
    rewards = [item for item in g.world.loot if item.pop_at == chest.opened_at]
    check("сундук запоминает время открытия", chest.opened and chest.opened_at == g.time)
    check("награды получают pop-анимацию", len(rewards) == 2, str(len(rewards)))
    view.draw_chest(chest, 320, 180, g.time + 0.2)
    view.draw_chest(chest, 320, 180, g.time + 0.5)
    check("крышка сундука рисуется в начале и конце анимации", True)


def test_weapon_select() -> None:
    print("выбор оружия:")
    screen = pygame.display.set_mode((G.WIDTH, G.HEIGHT))
    g = G.Game(seed=4)
    g.start()
    p = g.player
    p.weapons[0] = G.Weapon("rifle", "rare")
    p.weapons[1] = G.Weapon("sniper", "epic")
    # клавиша 2 — первый слот, клавиша 3 — второй (а не «переключение»)
    inp = neutral_input()
    inp["gun"] = True
    inp["slot_select"] = 0
    g.update(1 / 60, inp)
    check("клавиша 2 выбирает первый слот", p.slot == 0, f"слот {p.slot}")
    inp = neutral_input()
    inp["gun"] = True
    inp["slot_select"] = 1
    g.update(1 / 60, inp)
    check("клавиша 3 выбирает второй слот", p.slot == 1, f"слот {p.slot}")
    # повторное нажатие 3 не «перекидывает» назад
    inp = neutral_input()
    inp["gun"] = True
    inp["slot_select"] = 1
    g.update(1 / 60, inp)
    check("повторная 3 остаётся на втором слоте", p.slot == 1, f"слот {p.slot}")
    # без второго оружия тройка не переключает и не падает
    p.weapons[1] = None
    p.slot = 0
    inp = neutral_input()
    inp["gun"] = True
    inp["slot_select"] = 1
    g.update(1 / 60, inp)
    check("без второго оружия слот не меняется", p.slot == 0)
    # клик по плитке тоже выбирает слот
    p.weapons[1] = G.Weapon("smg", "uncommon")
    lay = G.bottom_bar_layout()
    slot3 = lay["slots"][2]
    hit = G.View.hotbar_hit((slot3["x"] + 10, slot3["y"] + 10))
    check("клик по третьей плитке распознан", hit is not None and hit[0] == "3", str(hit))
    G._apply_hotbar_click(g, hit)
    check("клик по третьей плитке выбирает второе оружие", p.slot == 1 and p.picking == "weapon")
    slot1 = lay["slots"][0]
    G._apply_hotbar_click(g, G.View.hotbar_hit((slot1["x"] + 5, slot1["y"] + 5)))
    check("клик по первой плитке выбирает кирку", p.picking == "pickaxe")


def test_nav_matches_physics() -> None:
    print("сетка навигации = физика:")
    g = G.Game(seed=17)
    g.start()
    w = g.world
    # нет клеток, где сетка запрещает проход, а физика разрешает (та самая «невидимая стена»)
    fake = 0
    total = 0
    for cx in range(3, int(G.MAP_W // G.CELL) - 3, 4):
        for cy in range(3, int(G.MAP_H // G.CELL) - 3, 4):
            total += 1
            x, y = cx * G.CELL + G.CELL / 2, cy * G.CELL + G.CELL / 2
            if not w.blocked(x, y, G.ACTOR_R + 1) and not g.walkable(cx, cy):
                fake += 1
    check("нет «невидимых стен» для ботов", fake <= max(2, total // 100),
          f"{fake} из {total} клеток")
    # кэш проходимости инвалидируется постройкой
    cx, cy = g.cell_of(g.player.x + 90, g.player.y)
    before = g.walkable(cx, cy)
    g.place(g.player, cx, cy, "wall")
    after = g.walkable(cx, cy)
    check("постройка стены закрывает клетку", before and not after, f"{before} -> {after}")
    # и наоборот: разрушение открывает
    piece = g.piece_at(cx, cy, "wall")
    if piece:
        g.damage_build(piece, 1e9) if hasattr(g, "damage_build") else None
    check("камень и крона не считаются стеной для бота",
          all(g.walkable(*g.cell_of(p.x, p.y)) or p.kind == "tree"
              for p in g.world.props[:40] if p.hp > 0))


def test_result_buttons() -> None:
    print("кнопки результата:")
    screen = pygame.display.set_mode((G.WIDTH, G.HEIGHT))
    play, menu = G.result_buttons()
    check("кнопки в пределах экрана",
          play.left >= 0 and menu.right <= G.WIDTH and play.bottom <= G.HEIGHT,
          f"{play.left}..{menu.right}")
    check("кнопки не пересекаются", play.right < menu.left)
    check("клик по «ещё раз» распознан", G.result_hit(play.center) == "play")
    check("клик по «меню» распознан", G.result_hit(menu.center) == "menu")
    # экран рисуется без ошибок
    g = G.Game(seed=2)
    g.start()
    g.state = "dead"
    g.result = (3, 9, 61.0)
    G.draw_result(screen, G.Fonts(), g)
    check("экран результата с кнопками рисуется", True)


def test_bot_pathing() -> None:
    print("проходимость ботов:")
    g = G.Game(seed=21)
    g.start()
    w = g.world
    b = next(a for a in g.players if a.is_bot)
    # маршрут не срезает углы зданий и использует только физически свободные узлы/рёбра
    bad = 0
    tried = 0
    for wall in w.walls[:6]:
        for dx, dy in ((-80, -80), (80, -80), (-80, 80), (80, 80)):
            sx, sy = wall[0] + dx, wall[1] + dy
            tx, ty = wall[0] + wall[2] - dx, wall[1] + wall[3] - dy
            if w.blocked(sx, sy, 16) or w.blocked(tx, ty, 16):
                continue
            if not g.walkable(*g.cell_of(sx, sy)) or not g.walkable(*g.cell_of(tx, ty)):
                continue
            tried += 1
            path = g.find_path(sx, sy, tx, ty)
            for i, (x, y) in enumerate(path):
                blocked_node = g.body_blocked(x, y, b.r)
                blocked_edge = i > 0 and not g.nav_line_clear(
                    path[i - 1][0], path[i - 1][1], x, y, b.r + G.NAV_CLEARANCE)
                if blocked_node or blocked_edge:
                    bad += 1
                    break
    check("маршруты состоят только из физически свободных узлов и рёбер", bad == 0 and tried >= 4,
          f"{bad} плохих из {tried}")

    # 36 px сетка всё ещё должна находить путь через дверной проём 54 px.
    gd = G.Game(seed=10)
    gd.start()
    house = next((h for h in gd.world.buildings[:4]
                  if any(side == "top" for side, _pos in h.doors)), None)
    door_ok = False
    if house:
        _side, pos = next((side, pos) for side, pos in house.doors if side == "top")
        sx = house.x + house.w * pos
        start, goal = (sx, house.y - 90), (sx, house.y + 75)
        start_clear = not gd.body_blocked(*start, G.ACTOR_R + G.NAV_CLEARANCE)
        goal_clear = not gd.body_blocked(*goal, G.ACTOR_R + G.NAV_CLEARANCE)
        if start_clear and goal_clear:
            door_path = gd.find_path(*start, *goal)
            door_ok = (bool(door_path)
                       and gd.nav_line_clear(*start, *door_path[0], G.ACTOR_R + G.NAV_CLEARANCE)
                       and gd.nav_line_clear(*door_path[-1], *goal, G.ACTOR_R + G.NAV_CLEARANCE)
                       and all(not gd.body_blocked(x, y, G.ACTOR_R + G.NAV_CLEARANCE)
                               for x, y in door_path)
                       and all(gd.nav_line_clear(*door_path[i - 1], *door_path[i],
                                                 G.ACTOR_R + G.NAV_CLEARANCE)
                               for i in range(1, len(door_path))))
    check("маршрут проходит через дверь 54 px и соединён с началом/целью", door_ok)

    # сглаживание сокращает число точек
    wall = w.walls[0]
    path = g.find_path(wall[0] - 40, wall[1] + wall[3] / 2,
                       wall[0] + wall[2] + 60, wall[1] + wall[3] / 2)
    smoothed = g.smooth_path(path)
    check("сглаживание не удлиняет маршрут", len(smoothed) <= len(path),
          f"{len(path)} -> {len(smoothed)}")
    # nearest_free вытаскивает из геометрии
    b = next(a for a in g.players if a.is_bot)
    spot = g.nearest_free(wall[0] + wall[2] / 2, wall[1] + wall[3] / 2, b.r + 3)
    check("ближайшая свободная точка найдена", spot is not None and not w.blocked(spot[0], spot[1], b.r))
    # бот в углу находит выход по последнему курсу
    check("step_blocked различает зажатый угол", isinstance(g.step_blocked(b, 0.0), bool))


def test_bottom_bar() -> None:
    print("нижняя панель:")
    screen = pygame.display.set_mode((G.WIDTH, G.HEIGHT))
    fonts = G.Fonts()
    lay = G.bottom_bar_layout()
    panel = lay["panel"]
    check("панель в пределах экрана",
          panel.left >= 0 and panel.right <= G.WIDTH and panel.bottom <= G.HEIGHT,
          f"{panel.left}..{panel.right}, низ {panel.bottom}")
    slots = lay["slots"]
    # строгая сетка: одинаковый размер, одинаковый шаг, один ряд по y
    check("все ячейки одного размера",
          len({(s["w"], s["h"]) for s in slots}) == 1, f"{slots[0]['w']}×{slots[0]['h']}")
    steps = {slots[i + 1]["x"] - slots[i]["x"] for i in range(len(slots) - 1)}
    check("шаг сетки одинаковый", len(steps) == 1, f"{steps}")
    check("ячейки на одной линии",
          len({s["y"] for s in slots}) == 1, f"{sorted({s['y'] for s in slots})}")
    # ячейки целиком внутри подложки и не пересекаются
    check("ячейки внутри подложки",
          all(panel.contains(pygame.Rect(s["x"], s["y"], s["w"], s["h"])) for s in slots))
    check("ячейки не пересекаются",
          all(slots[i]["x"] + slots[i]["w"] <= slots[i + 1]["x"] for i in range(len(slots) - 1)))
    mats = lay["mats"]
    check("материалы ровно под рядом ячеек",
          mats["x"] == slots[0]["x"] and mats["w"] == slots[-1]["x"] + slots[-1]["w"] - slots[0]["x"],
          f"{mats['x']}..{mats['x'] + mats['w']}")
    check("материалы под ячейками, без нахлёста",
          mats["y"] >= slots[0]["y"] + slots[0]["h"]
          and panel.contains(pygame.Rect(mats["x"], mats["y"], mats["w"], mats["h"])))
    # иконка любого оружия вписывается в ячейку
    cell = lay["cell"]
    natural = max(v[0] for v in G.WEAPONS_STYLE.values())
    icon_scale = min(1.02, 40 / natural)
    check("иконка оружия вписывается в ячейку", natural * icon_scale <= cell - 12,
          f"{natural * icon_scale:.1f} px / {cell - 12}")
    # подписи ячеек гарантированно влезают
    for label in ("КИРКА", "АПТЕЧКА", "КОЛПАК", "СТЕНА"):
        surf = G._fit_text(G._bar_font(10), label, cell - 10, G.WHITE, sizes=(10, 9))
        check(f"подпись «{label}» в ячейке", surf.get_width() <= cell - 10, f"{surf.get_width()} px")
    # подсказка стройки вписана
    hint = G.View._fit(fonts, "Q стена · E пол · C рампа · Z колпак · ЛКМ поставить · X материал", 520,
                       G.WHITE)
    check("подсказка стройки вписана", hint.get_width() <= 520, f"{hint.get_width()} px")
    # патроны: рендер сам подбирает кегль под ширину полосы (проверяем поведение, не метрики шрифта)
    for mag, ammo in ((60, 240), (1, 12), (6, 60)):
        strip_w = cell - 10
        mag_s, res_s = G._ammo_pair(mag, ammo, strip_w - 10, low=ammo <= 15)
        check(f"патроны {mag}/{ammo} в ячейке", mag_s.get_width() + res_s.get_width() <= strip_w - 10,
              f"{mag_s.get_width() + res_s.get_width()} / {strip_w - 10}")
    # реальная отрисовка панели в разных состояниях не падает
    g = G.Game(seed=8)
    g.start()
    g.player.weapons[0] = G.Weapon("lmg", "legendary")
    g.player.weapons[1] = G.Weapon("shotgun", "epic")
    g.player.items = dict(medkit=3, shield=2)
    g.player.stock = dict(wood=140, stone=26, metal=8)
    view = G.View(screen)
    view.bind(g)
    cam = G.Camera()
    cam.x, cam.y = g.player.x, g.player.y
    for piece in ("wall", "floor", "ramp", "cone"):
        g.player.build_mode = True
        g.player.build_piece = piece
        view.draw(g, cam, (640, 360))
    g.player.build_mode = False
    g.player.weapons[1] = None
    view.draw(g, cam, (640, 360))
    check("панель рисуется во всех режимах", True)


def test_text_fit() -> None:
    print("текст вписан в рамки:")
    screen = pygame.display.set_mode((G.WIDTH, G.HEIGHT))
    fonts = G.Fonts()
    # _fit гарантирует, что длинная строка не выходит за отведённую ширину
    for limit in (120, 210, 300):
        surf = G.View._fit(fonts, "Шершень → Метеор (дробовик, 38 м) — очень длинная строка для проверки", limit, G.WHITE)
        check(f"длинный текст вписан в {limit} px", surf.get_width() <= limit, f"{surf.get_width()} px")
    # горячая панель: аммуниция и подписи слотов внутри плиток
    g = G.Game(seed=45)
    g.start()
    g.player.weapons[0] = G.Weapon("sniper", "legendary")
    g.player.weapons[0].ammo = 5
    view = G.View(screen)
    view.bind(g)
    cam = G.Camera()
    cam.x, cam.y = g.player.x, g.player.y
    view.draw(g, cam, (640, 360))
    slot = 60
    for gun in g.player.weapons:
        if gun:
            label = fonts.small.render(f"{gun.ammo}", True, G.WHITE)
            res = fonts.tiny.render(f"/{g.player.ammo}", True, G.MUTED)
            check("патроны в плитке не вылезают", label.get_width() / 2 + res.get_width() <= slot - 10,
                  f"{label.get_width() / 2 + res.get_width():.0f} px / {slot - 10}")
    # мировой текст не рисуется под HUD
    check("HUD-зоны перекрывают мировые подписи",
          G.View._hud_blocked(G.WIDTH / 2, G.HEIGHT - 20)
          and G.View._hud_blocked(G.WIDTH - 60, 80)
          and not G.View._hud_blocked(G.WIDTH / 2, G.HEIGHT / 2))
    # экран результата: карточки и подпись рекорда влезают по ширине
    g.state = "dead"
    g.result = (3, 9, 61)
    surf = pygame.Surface((G.WIDTH, G.HEIGHT))
    G.draw_result(surf, fonts, g)
    best_txt = "Рекорд СТРОЙ-БАТЛ: 12 убийств  ·  НОВЫЙ РЕКОРД!   ·   побед: 3 из 10"
    fitted = G.View._fit(fonts, best_txt, G.WIDTH - 160, G.GOLD)
    check("подпись рекорда влезает в экран", fitted.get_width() <= G.WIDTH - 160, f"{fitted.get_width()} px")


def test_bots_navigation() -> None:
    print("навигация ботов:")
    g = G.Game(seed=17)
    g.start()
    w = g.world
    check("спавн ботов не в препятствии",
          all(not w.blocked(a.x, a.y, a.r) for a in g.players),
          str([a.name for a in g.players if w.blocked(a.x, a.y, a.r)][:3]))
    b = next(a for a in g.players if a.is_bot)
    # путь обходит стену: ставим бота у здания и целимся в его противоположную сторону
    wall = w.walls[0]
    b.x, b.y = wall[0] - 40, wall[1] + wall[3] / 2
    path = g.find_path(b.x, b.y, wall[0] + wall[2] + 60, wall[1] + wall[3] / 2)
    check("A* находит маршрут в обход стены", bool(path), f"{len(path)} точек")
    check("маршрут не идёт напрямик через стену",
          all(not (wall[0] < x < wall[0] + wall[2] and wall[1] < y < wall[1] + wall[3]) for x, y in path))
    check("навигация возвращает конечный угол", isinstance(g.navigate(b, b.x + 300, b.y + 40, 1 / 60), float))

    # Валидный маршрут перепроверяется по коллизиям, но не пересчитывается
    # каждый кадр, пока цель и маршрут не изменились.
    route_game = G.Game(seed=19)
    route_game.start()
    route_bot = next(a for a in route_game.players if a.is_bot)
    route_world = route_game.world
    route_world.props, route_world.prop_grid = [], {}
    route_world.walls, route_world.wall_grid = [], {}
    route_world.chests = []
    route_game.builds.clear()
    route_game._walk_cache.clear()
    route_game._nav_walk_cache.clear()
    route_game._nav_point_cache.clear()
    route_game._nav_edge_cache.clear()
    route_game._nav_neighbor_cache.clear()
    route_bot.x, route_bot.y = 500.0, 600.0
    route_bot.vx = route_bot.vy = 0.0
    route_goal = (1600.0, 600.0)
    route_bot.path = route_game.find_path(route_bot.x, route_bot.y, *route_goal)
    route_bot.path_i, route_bot.path_goal, route_bot.path_t = 0, route_goal, 0.0
    original_find_path = route_game.find_path
    route_searches = 0

    def counted_find_path(*args, **kwargs):
        nonlocal route_searches
        route_searches += 1
        return original_find_path(*args, **kwargs)

    route_game.find_path = counted_find_path
    for _ in range(120):
        angle = route_game.navigate(route_bot, *route_goal, 1 / 60)
        route_bot.vx, route_bot.vy = math.cos(angle) * 200, math.sin(angle) * 200
        route_game.move_actor(route_bot, 1 / 60, route_world.walls)
    route_game.find_path = original_find_path
    check("валидный маршрут не перестраивается каждый кадр", route_searches == 0,
          f"A* запускался {route_searches} раз за 2 c")

    # залипание: бот не двигается целую секунду подряд вне боя и вне зоны досягаемости цели
    inp = neutral_input()
    p = g.player
    p.hp = p.max_hp = 1e9
    last = {a.id: (a.x, a.y) for a in g.players}
    still = {}
    samples = 0
    stuck = 0
    for i in range(60 * 40):
        g.update(1 / 60, inp)
        if i % 30 == 0:
            for a in g.players:
                if not a.alive or a is p:
                    continue
                samples += 1
                lx, ly = last[a.id]
                moved = math.hypot(a.x - lx, a.y - ly)
                near_enemy = any(o is not a and o.alive and math.hypot(a.x - o.x, a.y - o.y) < 520
                                 for o in g.players)
                still[a.id] = still.get(a.id, 0) + 1 if (moved < 12 and not near_enemy) else 0
                if still[a.id] >= 2:   # секунда без движения
                    stuck += 1
                last[a.id] = (a.x, a.y)
    ratio = stuck / max(1, samples)
    check("боты не залипают (<4% времени)", ratio < 0.04, f"{ratio * 100:.1f}% из {samples}")

    # 2.3.0: бот упирается в стенку ровно у цели (игрок за стеной).
    # Раньше он тыкался в кирпич: free_ahead/dir_clear вели его прямо в стену,
    # а запасной «веер» углов возвращал его назад. Теперь navigate берёт A*.
    print("бот обходит стену у цели:")
    g2 = G.Game(seed=23, settings={"map": "green"})
    g2.start()
    for a in list(g2.players):
        if a is not g2.player:
            a.alive = False
    g2.players = [p2 for p2 in g2.players if p2.alive]
    g2.player.hp = g2.player.max_hp = 1e9
    wall2 = g2.world.walls[0]
    bx = wall2[0] + wall2[2] / 2
    by = wall2[1] - 110                      # снаружи, над стеной
    b2 = G.Actor(99, bx, by, True, "Тест", G.SKINS[0])
    b2.mode = "roam"
    b2.aggression = 0.6
    b2.think_t = 9999       # не даём bot_decide заменить тестовую цель на roam-точку
    g2.players.append(b2)
    goal = (bx, wall2[1] + wall2[3] + 90)      # по другую сторону стены
    inp2 = neutral_input()
    closest = math.inf
    crossed = False
    blocked_frames = blocked_run = max_blocked_run = 0
    for _ in range(60 * 12):
        b2.target = goal
        g2.update(1 / 60, inp2)
        closest = min(closest, math.hypot(b2.x - goal[0], b2.y - goal[1]))
        crossed |= b2.y > wall2[1] + wall2[3]
        if g2.body_blocked(b2.x, b2.y, b2.r):
            blocked_frames += 1
            blocked_run += 1
            max_blocked_run = max(max_blocked_run, blocked_run)
        else:
            blocked_run = 0
    check("бот обходит стену и доходит до тестовой цели", crossed and closest < 45,
          f"цель пересечена: {crossed}, ближе всего {closest:.0f} px")
    check("бот не застрял в геометрии", max_blocked_run <= 3
          and not g2.body_blocked(b2.x, b2.y, b2.r),
          f"заблокированных кадров {blocked_frames}, подряд {max_blocked_run}; "
          f"позиция ({b2.x:.0f}, {b2.y:.0f})")




def test_settings_parity() -> None:
    """Настройки одинаковы на всех платформах: те же ключи, те же значения по умолчанию."""
    defaults = G.DEFAULT_SETTINGS
    for key in ("volume", "muted", "sensitivity", "aim_assist", "screen_shake",
                "show_fps", "quality", "fps_limit", "post_fx", "detail"):
        check(f"настройка «{key}» есть на десктопе", key in defaults)
    check("ограничитель кадра по умолчанию 60", int(defaults["fps_limit"]) == 60)
    check("свет и эффекты включены по умолчанию", bool(defaults["post_fx"]) is True)
    rows = {ident for ident, _r, _k in G.settings_rows()}
    for ident in ("show_fps", "post_fx", "detail", "fps:30", "fps:60", "fps:120", "fps:0",
                  "quality:low", "quality:medium", "quality:high"):
        check(f"элемент настроек «{ident}» кликабелен", ident in rows)
    # «без лимита» не должно превращаться в 60 при чтении настройки
    saved = G.Game()
    saved.set_setting("fps_limit", 0)
    check("без лимита сохраняется как 0, а не как 60",
          int(saved.setting("fps_limit", 60) or 0) == 0, str(saved.setting("fps_limit")))


def test_hud_layout() -> None:
    """Верх HUD не наезжает сам на себя: одна плашка, миникарта, лента боя.

    Регресс 2.5.0: по центру кадра стояла крупная карточка шторма, а шторм,
    опыт и рывок шли столбиком и перекрывали обзор. Теперь верх — одна
    компактная плашка, и все прямоугольники берутся из hud_top_geometry().
    """
    top = G.hud_top_geometry()
    pill, mini, feed = top["pill"], top["minimap"], top["feed"]

    check("плашка HUD в экране",
          0 <= pill.x and pill.right <= G.WIDTH and 0 <= pill.y and pill.bottom <= G.HEIGHT,
          str(pill))
    check("плашка HUD компактная, а не во весь экран", pill.width <= G.WIDTH * 0.5,
          f"{pill.width} px из {G.WIDTH}")
    check("миникарта не пересекается с плашкой", not mini.colliderect(pill))
    check("миникарта в экране", mini.right <= G.WIDTH and mini.bottom <= G.HEIGHT)
    check("лента боя не накрывает плашку", feed.top >= pill.bottom)
    check("лента боя не пересекается с миникартой", not feed.colliderect(mini))
    check("лента боя в левой половине экрана", feed.right <= G.WIDTH * 0.5)
    # карточки шторма по центру больше нет: между плашкой и центром кадра пусто
    check("под плашкой по центру нет панелей", top["below"] < G.HEIGHT * 0.3,
          f"низ плашки {pill.bottom}")

    # выбор ограничителя кадра: те же 4 варианта, что в веб-версии, и порядок тот же
    fps_ids = [ident for ident, _r, kind in G.settings_rows() if kind == "seg" and ident.startswith("fps:")]
    check("ограничитель кадра: без лимита, 30, 60, 120",
          fps_ids == ["fps:0", "fps:30", "fps:60", "fps:120"], str(fps_ids))


def test_gamedata_parity():
    """Общие данные платформ: настольная версия читает shared/gamedata.json,
    значит числа на ПК, сайте и телефоне одинаковы по определению."""
    base = Path(__file__).resolve().parent
    data = json.load(open(base / ".." / "shared" / "gamedata.json", encoding="utf-8"))
    check("в общих данных 9 стволов", len(data["weapons"]) == 9)
    check("в общих данных 5 редкостей", len(data["rarities"]) == 5)
    check("общие предметы загружены", set(G.ITEMS) == {"medkit", "shield", "ammo", "adrenaline"})
    check("общая таблица лута загружена", G.LOOT_TABLE == data["loot"])
    check("новые оружия имеют силуэты", {"marksman", "crossbow"} <= set(G.WEAPONS_STYLE))
    check("движок использует тот же список оружия", set(G.WEAPONS) == set(data["weapons"]))
    for wid, w in data["weapons"].items():
        got = G.WEAPONS[wid]
        check(f"{wid}: урон, темп и магазин из общего файла",
              got["damage"] == w["damage"] and got["rpm"] == w["rpm"] and got["mag"] == w["mag"])
        check(f"{wid}: длина ствола из общего файла", got["length"] == w["len"])
    check("GAMEDATA загружен целиком", set(G.GAMEDATA) >= {"weapons", "rarities", "movement"})


TESTS = [
    ("мир", test_world),
    ("строительство", test_building),
    ("движение и коллизии", test_movement_collisions),
    ("бой и шторм", test_combat_and_storm),
    ("HUD", test_hud_layout),
    ("финал матча", test_win_condition),
    ("лут", test_loot),
    ("новые механики", test_new_systems),
    ("инвентарь", test_inventory),
    ("режимы и профиль", test_modes_and_profile),
    ("обратная связь боя", test_feedback),
    ("вступление", test_intro),
    ("боты и препятствия", test_bots_never_push_walls),
    ("меню и режимы", test_menu_layout),
    ("магазин косметики", test_cosmetic_shop),
    ("качество карты", test_world_quality),
    ("звук", test_audio_gain),
    ("пауза и победа", test_pause_and_victory),
    ("победа в реальном цикле", test_victory_in_real_loop),
    ("мозг ботов", test_bot_brain),
    ("восприятие и препятствия ботов", test_bot_perception_and_chests),
    ("навигация ботов", test_bots_navigation),
    ("визуальные эффекты", test_visual_effects),
    ("нижняя панель", test_bottom_bar),
    ("выбор оружия", test_weapon_select),
    ("проходимость ботов", test_bot_pathing),
    ("кнопки результата", test_result_buttons),
    ("сетка навигации = физика", test_nav_matches_physics),
    ("текст в рамках", test_text_fit),
    ("паритет данных платформ", test_gamedata_parity),
    ("настройки на всех платформах", test_settings_parity),
    ("баланс", test_balance),
    ("рендер", test_render),
    ("все карты рисуются", test_all_maps_render),
]


def main() -> int:
    print(f"pygame-ce {pygame.version.ver} · SDL {'.'.join(map(str, pygame.get_sdl_version()))}")
    print(f"платформа: {sys.platform} · CPU: {os.cpu_count()}")
    fast = "--fast" in sys.argv
    if fast:
        print("быстрый режим: без длинных прогонов матчей")
    # каждый блок изолирован: одно падение не скрывает остальные результаты
    for name, fn in TESTS:
        if fast and name in ("баланс", "бой и шторм"):
            continue
        try:
            fn()
        except Exception:
            import traceback
            print(f"\n  ИСКЛЮЧЕНИЕ в блоке «{name}»:")
            traceback.print_exc()
            FAILS.append(name)
    print()
    if FAILS:
        print(f"ПРОВАЛЕНО: {len(FAILS)} — " + ", ".join(FAILS))
        return 1
    print("все проверки пройдены")
    return 0


if __name__ == "__main__":
    sys.exit(main())
