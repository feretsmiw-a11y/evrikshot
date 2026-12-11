#!/usr/bin/env python3
"""Быстрый headless-прогон настольной версии: без окна и звука.

Проверяет, что симуляция живая и ключевые механики работают:
стрельба, урон, стройка (стена/пол/рампа), подбор лута, шторм, финал матча.

Запуск:  SDL_VIDEODRIVER=dummy python desktop/selftest.py
"""

from __future__ import annotations

import math
import os
import sys
from pathlib import Path

# Windows-консоль по умолчанию cp1251/cp1252 и падает на кириллице — принудительно UTF-8
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pygame  # noqa: E402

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
                reload=False, pickup=False, place=False)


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


def test_building() -> None:
    print("строительство:")
    g = G.Game(seed=9)
    g.start()
    p = g.player
    mats = p.mats
    cx, cy = g.cell_of(p.x + 120, p.y)
    for layer, cost in (("wall", 10), ("floor", 10), ("ramp", 10)):
        g.place(p, g.cell_of(p.x + 120, p.y + 0)[0], g.cell_of(p.x, p.y + 120)[0], layer) if False else None
        g.place(p, cx + (0 if layer == "wall" else 1), cy + (0 if layer != "ramp" else 1), layer)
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


def test_combat_and_storm() -> None:
    print("бой и шторм:")
    g = G.Game(seed=3)
    g.start()
    p = g.player
    p.hp = 1e9  # бессмертный тестировщик, чтобы досмотреть матч
    p.max_hp = 1e9
    inp = neutral_input()
    shots = 0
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
            inp["fire"] = best < 700 ** 2
            if inp["fire"]:
                shots += 1
        g.update(1 / 60, inp)
        if g.state != "playing":
            ended = True
            break
    check("оружие стреляет", shots > 0, f"{shots} кадров огня")
    check("убийства засчитаны", g.kills > 0, f"{g.kills}")
    check("бойцы выбывают", g.alive_count < G.TOTAL_PLAYERS, f"{g.alive_count} из {G.TOTAL_PLAYERS}")
    check("шторм сжимался", g.storm["phase"] >= 2 and g.storm["r"] < G.STORM_PHASES[0]["radius"],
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
    check("кадр рисуется без ошибок", True)
    check("режим стройки переключается", p.build_mode)

    surf = pygame.Surface((G.WIDTH, G.HEIGHT), pygame.SRCALPHA)
    G.draw_menu(surf, view.fonts, 7)
    G.draw_pause(surf, view.fonts)
    G.draw_result(surf, view.fonts, g)
    check("экраны меню/паузы/результата рисуются", True)


def main() -> int:
    print(f"pygame-ce {pygame.version.ver} · SDL {'.'.join(map(str, pygame.get_sdl_version()))}")
    test_world()
    test_building()
    test_combat_and_storm()
    test_win_condition()
    test_loot()
    test_render()
    print()
    if FAILS:
        print(f"ПРОВАЛЕНО: {len(FAILS)} — " + ", ".join(FAILS))
        return 1
    print("все проверки пройдены")
    return 0


if __name__ == "__main__":
    sys.exit(main())
