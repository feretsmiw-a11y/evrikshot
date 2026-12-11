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
import tempfile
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
    check("патроны подбираются", p.ammo > 0, str(p.ammo))
    loot_before = len(g.world.loot)
    g.alive_count = 2
    victim = next(a for a in g.players if a is not p and a.alive)
    g.eliminate(victim, 0)
    kinds = {l.kind for l in g.world.loot}
    check("с трупа падает лут", len(g.world.loot) > loot_before and "ammo" in kinds, str(sorted(kinds)))

    # достопримечательности и законы мира
    check("достопримечательности есть", len(g.world.landmarks) >= 1, str(len(g.world.landmarks)))
    check("новые стволы в игре", "lmg" in G.WEAPONS and "deagle" in G.WEAPONS,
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

    # расходники
    p.hp = 30
    kit = G.GroundItem(p.x, p.y, "medkit", None)
    g.pickup(p, kit)
    check("аптечка идёт в рюкзак", p.items["medkit"] == 1, str(p.items))
    g.update(1 / 60, {**inp, "heal": True})
    check("лечение начинается", p.use_t > 0, f"{p.use_t:.2f}")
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
    check("блиц: меньше бойцов", blitz.alive_count == 20, str(blitz.alive_count))
    check("блиц: шторм быстрее", blitz.storm_scale < 1.0, f"{blitz.storm_scale}")

    build = G.Game(seed=62)
    build.mode = "build"
    build.start()
    check("строй-батл: много материалов", build.player.stock["wood"] >= 500,
          str(build.player.stock))
    check("строй-батл: 24 бойца", build.alive_count == 24, str(build.alive_count))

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
    check("кадр рисуется без ошибок", True)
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


TESTS = [
    ("мир", test_world),
    ("строительство", test_building),
    ("бой и шторм", test_combat_and_storm),
    ("финал матча", test_win_condition),
    ("лут", test_loot),
    ("новые механики", test_new_systems),
    ("инвентарь", test_inventory),
    ("режимы и профиль", test_modes_and_profile),
    ("обратная связь боя", test_feedback),
    ("баланс", test_balance),
    ("рендер", test_render),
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
