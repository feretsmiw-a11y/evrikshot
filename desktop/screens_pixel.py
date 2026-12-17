"""Пиксельные экраны настольной версии 2.7.0: пауза, победа, итоги, заставка.

Всё в одном 16-bit стиле с главным меню (`menu_pixel.py`): тёмно-синие панели
с прямыми углами и двойными пиксельными рамками, золото, голубой, розовый и
зелёный акценты, шрифт Handjet, объёмные тени, никаких скруглений и «стекла».
Геометрию экраны берут из game.py (pause_layout, result_buttons, hud_top_geometry),
поэтому клики и тесты работают на тех же прямоугольниках.
"""

from __future__ import annotations

import math
import random

import pygame

import menu_pixel as P

# короткие псевдонимы кистей и палитры из menu_pixel
INK, NIGHT, PANEL, PANEL_2 = P.INK, P.NIGHT, P.PANEL, P.PANEL_2
LINE, LINE_HI, SKY, BLUE = P.LINE, P.LINE_HI, P.SKY, P.BLUE
GOLD, GOLD_2, GOLD_DARK = P.GOLD, P.GOLD_2, P.GOLD_DARK
PINK, GREEN, GREEN_2, GREEN_HI = P.PINK, P.GREEN, P.GREEN_2, P.GREEN_HI
TEXT, MUTED, KBD_BG, KBD_BG_2, KBD_LINE, TAG_INK = P.TEXT, P.MUTED, P.KBD_BG, P.KBD_BG_2, P.KBD_LINE, P.TAG_INK
WHITE = (248, 251, 255)

_rect, _frame, _shadow = P._rect, P._frame, P._shadow
_blit_text, _text_size = P._blit_text, P._text_size
panel, h3, kbd, badge, tag, pixel_icon, _check = P.panel, P.h3, P.kbd, P.badge, P.tag, P.pixel_icon, P._check


# --------------------------------------------------------------------------
# Общие пиксельные детали
# --------------------------------------------------------------------------
def veil(surf, alpha: int = 196, scan: bool = True, tint=(4, 8, 15)):
    """Пиксельная пелена вместо размытия: затемнение и скан-линии."""
    w, h = surf.get_size()
    if alpha > 0:
        layer = pygame.Surface((int(w), int(h)), pygame.SRCALPHA)
        layer.fill((*tint, int(alpha)))
        surf.blit(layer, (0, 0))
    if scan:
        lines = pygame.Surface((int(w), int(h)), pygame.SRCALPHA)
        dark = (2, 4, 10, 46)
        for y in range(0, int(h), 2):
            lines.fill(dark, (0, y, int(w), 1))
        surf.blit(lines, (0, 0))


def button(surf, rect, text, kind="normal", size=22, hover=False, pressed=False):
    """Пиксельная кнопка: normal / green / gold / danger."""
    x, y, w, h = (int(round(v)) for v in rect)
    dy = 2 if pressed else (-1 if hover else 0)
    r = (x, y + dy, w, h)
    if kind == "green":
        _shadow(surf, r, 5 if not pressed else 2, 195)
        _rect(surf, GREEN_HI, r)
        _rect(surf, GREEN_2, (r[0], r[1] + 5, r[2], r[3] - 5))
        _rect(surf, GREEN if not hover else (110, 242, 155), (r[0] + 2, r[1] + 2, r[2] - 4, r[3] - 8))
        _rect(surf, (170, 250, 196), (r[0] + 2, r[1] + 2, r[2] - 4, 6 if h > 40 else 4))
        _blit_text(surf, text, size, (6, 36, 18), (r[0] + r[2] // 2, r[1] + r[3] // 2 - 1), 700, anchor="mc")
    elif kind == "gold":
        _shadow(surf, r, 5 if not pressed else 2, 195)
        _rect(surf, (255, 246, 214), r)
        _rect(surf, GOLD_2, (r[0], r[1] + 5, r[2], r[3] - 5))
        _rect(surf, GOLD if not hover else (255, 226, 140), (r[0] + 2, r[1] + 2, r[2] - 4, r[3] - 8))
        _rect(surf, (255, 246, 214), (r[0] + 2, r[1] + 2, r[2] - 4, 5))
        _blit_text(surf, text, size, (48, 30, 4), (r[0] + r[2] // 2, r[1] + r[3] // 2 - 1), 700, anchor="mc")
    elif kind == "danger":
        _shadow(surf, r, 4 if not pressed else 2, 175)
        _rect(surf, (40, 16, 22), r)
        _rect(surf, (64, 24, 32) if hover else (48, 20, 28), (r[0], r[1], r[2], r[3] // 2))
        _frame(surf, r, (255, 150, 150) if hover else (196, 96, 92), 2)
        _blit_text(surf, text, size, (255, 196, 190), (r[0] + r[2] // 2, r[1] + r[3] // 2 - 1), 700, anchor="mc")
    else:
        _shadow(surf, r, 4 if not pressed else 2, 175)
        _rect(surf, (33, 54, 102) if hover else PANEL_2, r)
        _rect(surf, (27, 43, 77), (r[0], r[1], r[2], r[3] // 2))
        _frame(surf, r, LINE_HI if hover else KBD_LINE, 2)
        _blit_text(surf, text, size, TEXT, (r[0] + r[2] // 2, r[1] + r[3] // 2 - 1), 700, anchor="mc")


def toggler(surf, rect, on: bool, hover: bool = False):
    """Пиксельный тумблер 52×26 с галочкой на ползунке."""
    x, y, w, h = (int(round(v)) for v in rect)
    _shadow(surf, (x, y, w, h), 3, 150)
    _rect(surf, (31, 107, 58) if on else (24, 34, 58), (x, y, w, h))
    if on:
        _rect(surf, (58, 168, 96), (x, y, w, h // 2))
    _frame(surf, (x, y, w, h), (110, 242, 155) if (on or hover) else KBD_LINE, 2)
    knob = 20
    kx = x + w - knob - 4 if on else x + 4
    _rect(surf, (110, 242, 155) if on else (47, 74, 125), (kx, y + 4, knob, h - 8))
    _check(surf, kx + 4, y + h // 2 - 3, (6, 36, 15) if on else (150, 176, 215), 2)


def slider_bar(surf, rect, value: float, dragging: bool = False, color=GOLD):
    x, y, w, h = (int(round(v)) for v in rect)
    cy = y + h // 2
    _rect(surf, (8, 14, 30), (x, cy - 5, w, 10))
    _frame(surf, (x, cy - 5, w, 10), KBD_LINE, 2)
    fw = max(8, int(w * max(0.0, min(1.0, value))))
    _rect(surf, GOLD_2, (x + 2, cy - 3, max(0, fw - 4), 6))
    _rect(surf, color, (x + 2, cy - 3, max(0, fw - 4), 3))
    kx = x + fw - 7
    kh = 22 if dragging else 18
    _shadow(surf, (kx, cy - kh // 2, 14, kh), 2, 170)
    _rect(surf, WHITE, (kx, cy - kh // 2, 14, kh))
    _frame(surf, (kx, cy - kh // 2, 14, kh), GOLD_2, 2)
    _rect(surf, GOLD, (kx + 4, cy - kh // 2 + 4, 6, kh - 8))


def stat_cell(surf, box, value, label, color, size=34, label_size=13):
    x, y, w, h = (int(round(v)) for v in box)
    panel(surf, (x, y, w, h), fill=(12, 20, 40), fill2=(10, 16, 32), stroke=LINE, shadow=3)
    _frame(surf, (x + 2, y + 2, w - 4, 2), color, 2)
    _blit_text(surf, str(value), size, color, (x + w // 2, y + h // 2 - 8), 700, anchor="mc")
    _blit_text(surf, label, label_size, MUTED, (x + w // 2, y + h - 15), 700, anchor="mc")


# --------------------------------------------------------------------------
# Пауза
# --------------------------------------------------------------------------
def draw_pause(screen, lay, game=None, volume=0.7, dragging=False, hover=None):
    """Пиксельная пауза: статистика слева, звук и клавиши справа, кнопки снизу."""
    veil(screen, 186, scan=True)
    if hover is None:
        hover = _pause_hover(pygame.mouse.get_pos())

    card = lay["card"]
    left, right = lay["left"], lay["right"]
    bg = screen
    # главная карточка
    panel(bg, card, fill=(12, 21, 44), fill2=(9, 16, 34), stroke=LINE_HI, shadow=8, alpha=246)
    _frame(bg, (card.x + 6, card.y + 6, card.w - 12, card.h - 12), (24, 38, 72), 2)
    # шапка: золотая пиксельная плашка-акцент и заголовок
    _rect(bg, GOLD, (card.x + 28, card.y + 24, 8, 46))
    _rect(bg, GOLD_2, (card.x + 28, card.y + 52, 8, 18))
    _blit_text(bg, "ПАУЗА", 46, (255, 240, 200), (card.x + 48, card.y + 20), 700, shadow=(96, 60, 6))
    _blit_text(bg, "матч остановлен · Enter — продолжить", 16, MUTED, (card.x + 50, card.y + 70), 500)

    if game is not None and getattr(game, "player", None) is not None:
        try:
            import game as _g  # noqa: PLC0415
            mode_name = _g.MODES.get(game.mode, _g.MODES["solo"])["name"]
            diff_name = _g.DIFF_META.get(game.difficulty, _g.DIFF_META["normal"])["label"]
        except Exception:
            mode_name, diff_name = str(game.mode).upper(), str(game.difficulty).upper()
        txt = f"{mode_name} · {diff_name}"
        tw, th = _text_size(txt, 18, 700)
        pill = (card.right - 28 - tw - 24, card.y + 24, tw + 24, th + 14)
        _rect(bg, (26, 44, 86), pill)
        _frame(bg, pill, GOLD_2, 2)
        _rect(bg, GOLD, (pill[0] + 7, pill[1] + pill[3] // 2 - 3, 6, 6))
        _blit_text(bg, txt, 18, GOLD, (pill[0] + 18, pill[1] + pill[3] // 2), 700, anchor="ml")
        tsec = int(game.time)
        _blit_text(bg, f"{tsec // 60}:{tsec % 60:02d} в матче", 15, MUTED,
                   (card.right - 32, card.y + 64), 500, anchor="tr")

    # ---------------------------------------------------------- этот матч
    panel(bg, left, fill=(10, 18, 36), fill2=(13, 23, 46), shadow=4, alpha=240)
    h3(bg, "ЭТОТ МАТЧ", left.x + 14, left.y + 12, 19)
    if game is not None and getattr(game, "player", None) is not None:
        p = game.player
        acc = 100.0 * game.stats.get("hits", 0) / max(1, game.stats.get("shots", 0))
        cells = (
            (str(game.kills), "УБИЙСТВА", GOLD),
            (f"#{game.alive_count}", "ЖИВЫХ", SKY),
            (f"{int(acc)}%", "ТОЧНОСТЬ", GREEN),
            (f"{int(p.hp)}", "ЗДОРОВЬЕ", PINK),
            (f"{int(game.xp_total)}", "ОПЫТ", BLUE),
            (f"{int(game.stats.get('damage', 0))}", "УРОН", (255, 170, 120)),
        )
        cw = (left.w - 36 - 20) // 3
        ch, gap = 74, 10
        for i, (value, label, col) in enumerate(cells):
            col_i, row = i % 3, i // 3
            box = (left.x + 18 + col_i * (cw + gap), left.y + 48 + row * (ch + 12), cw, ch)
            stat_cell(bg, box, value, label, col, 34, 13)
        # прогресс уровня
        lvl_y = left.bottom - 44
        try:
            import game as _g  # noqa: PLC0415
            need = _g.self_xp_need(game, p)
        except Exception:
            need = max(1.0, float(getattr(p, "level", 1)) * 100)
        k = max(0.0, min(1.0, p.xp / max(1.0, need)))
        _blit_text(bg, f"УРОВЕНЬ {p.level}", 14, BLUE, (left.x + 18, lvl_y + 4), 700)
        bx, by, bw, bh = left.x + 126, lvl_y + 6, left.w - 160, 12
        _rect(bg, (8, 14, 30), (bx, by, bw, bh))
        _frame(bg, (bx, by, bw, bh), KBD_LINE, 2)
        fw = max(6, int((bw - 4) * k))
        _rect(bg, (26, 120, 170), (bx + 2, by + 2, fw, bh - 4))
        _rect(bg, SKY, (bx + 2, by + 2, fw, 3))

    # ---------------------------------------------------------- звук и клавиши
    panel(bg, right, fill=(10, 18, 36), fill2=(13, 23, 46), shadow=4, alpha=240)
    h3(bg, "ЗВУК И УПРАВЛЕНИЕ", right.x + 14, right.y + 12, 19)
    muted = bool(game.setting("muted", False)) if game is not None and hasattr(game, "setting") else False
    vol = lay["volume"]
    _blit_text(bg, "Громкость", 16, TEXT, (right.x + 18, vol.centery), 500, anchor="ml")
    slider_bar(bg, vol, 0.0 if muted else volume, dragging=dragging,
               color=(255, 120, 130) if muted else GOLD)
    _blit_text(bg, "ТИХО" if muted else f"{int(round(volume * 100))}%", 16,
               (255, 150, 150) if muted else GOLD, (vol.right + 12, vol.centery), 700, anchor="ml")

    if game is not None and hasattr(game, "setting"):
        for key, label, hint in (("muted", "Без звука", "M"),
                                 ("show_fps", "Показывать fps", "F3"),
                                 ("screen_shake", "Тряска камеры", ""),
                                 ("aim_assist", "Помощь прицела", "")):
            rect = lay["toggles"][key]
            toggler(bg, rect, bool(game.setting(key, False)), hover == key)
            tx = rect.right + 10
            _blit_text(bg, label, 15, TEXT if game.setting(key, False) else MUTED,
                       (tx, rect.centery - 1), 500, anchor="ml")
            if hint:
                _blit_text(bg, hint, 12, (111, 134, 168), (tx, rect.centery + 12), 500, anchor="ml")

    ky = right.y + 214
    _blit_text(bg, "УПРАВЛЕНИЕ В БОЮ", 14, (111, 134, 168), (right.x + 18, ky), 700)
    key_rows = (("WASD", "движение"), ("ЛКМ / ПКМ", "огонь / постройка"),
                ("B", "режим стройки"), ("1–3", "кирка и оружие"),
                ("G / H", "аптечка / щит"), ("Shift", "бег"), ("Space", "рывок"))
    for i, (k, what) in enumerate(key_rows):
        cx = right.x + 18 + (i % 2) * (right.width // 2)
        cy = ky + 22 + (i // 2) * 24
        kw = kbd(bg, k, cx, cy, 14, wide=len(k) > 3)
        _blit_text(bg, what, 14, (200, 214, 234), (cx + kw + 8, cy + 11), 500, anchor="ml")
    if game is not None:
        st = game.storm
        p = game.player
        try:
            import game as _g  # noqa: PLC0415
            inzone = p is None or _g.dist(p.x, p.y, st["x"], st["y"]) <= st["r"]
        except Exception:
            inzone = True
        danger = (not inzone) and st.get("dmg", 0) > 0
        if st.get("dmg", 0) <= 0:
            status = "шторм ещё не начался"
        else:
            status = "в безопасной зоне" if inzone else "в шторме!"
        sline = f"Шторм: радиус {int(st['r'])} · {status}"
        sc = (255, 150, 146) if danger else (150, 255, 180)
        _blit_text(bg, sline, 14, sc, (right.x + 18, right.bottom - 24), 500)

    # ---------------------------------------------------------- кнопки
    buttons = lay["buttons"]
    button(bg, buttons["resume"], "ПРОДОЛЖИТЬ", "green", 24, hover=hover == "resume")
    button(bg, buttons["menu"], "В МЕНЮ", "normal", 22, hover=hover == "menu")
    button(bg, buttons["quit"], "ВЫЙТИ ИЗ ИГРЫ", "danger", 20, hover=hover == "quit")
    _blit_text(bg, "Esc / Enter — продолжить · M — без звука · [ ] — громкость", 14, MUTED,
               (card.x + 30, card.bottom + 14), 500)


def _pause_hover(pos):
    try:
        what = _pause_hit(pos)
    except Exception:
        return None
    return what


def _pause_hit(pos):
    import game as _g  # noqa: PLC0415
    return _g.pause_hit(pos)


# --------------------------------------------------------------------------
# Победа: первые 10 секунд после финала (салют, пьедестал, отсчёт)
# --------------------------------------------------------------------------
def draw_victory_banner(screen, game):
    age = max(0.0, float(getattr(game, "result_t", 0.0) or 0.0))
    cx = screen.get_width() // 2
    cy = 330
    veil(screen, int(120 + 100 * P_clamp(age / 0.9)), scan=True)

    # пиксельные лучи за медалью (ступенчатые, как в 16-bit заставках)
    if age < 1.4:
        k = age / 1.4
        n = 16
        for i in range(n):
            a = i / n * math.tau
            inner = 70 + 60 * k
            length = 180 + 150 * ((i * 5) % 7) / 6
            steps = 14
            for s in range(steps):
                q = s / steps
                rad = inner + length * q
                x = int(cx + math.cos(a) * rad)
                y = int(cy + math.sin(a) * rad)
                sz = 6 if s % 2 == 0 else 4
                col = (255, 224, 160) if i % 2 == 0 else (255, 170, 96)
                _rect(screen, col, (x, y, sz, sz), int(150 * (1 - k) * (1 - q)))

    # салют: пиксельные вспышки квадратами
    for i in range(10):
        rnd = random.Random(700 + i)
        burst_t = 0.6 + i * 0.66
        local = age - burst_t
        if local < 0 or local > 1.8:
            continue
        bx = int(rnd.uniform(screen.get_width() * 0.08, screen.get_width() * 0.92))
        by = int(rnd.uniform(screen.get_height() * 0.08, screen.get_height() * 0.50))
        cols = (GOLD, (255, 146, 64), PINK, (176, 138, 255), WHITE)
        col = cols[i % 5]
        q = 1 - local / 1.8
        for ring in range(12):
            a = ring / 12 * math.tau + i
            rad = 18 + (60 + 22 * ((ring * 3) % 4)) * min(1.0, local / 0.5)
            x = int(bx + math.cos(a) * rad)
            y = int(by + math.sin(a) * rad + 26 * local * local)
            _rect(screen, col, (x, y, 4, 4), int(220 * q * q))

    # пиксельное конфетти: падающие квадратики, без поворотов
    rnd = random.Random(77)
    pal = (GOLD, WHITE, (255, 146, 64), PINK, (176, 138, 255))
    for i in range(64):
        x0 = rnd.uniform(0, screen.get_width())
        delay = rnd.uniform(0.4, 3.2)
        life = rnd.uniform(3.0, 5.5)
        t = age - delay
        if t <= 0 or t > life:
            continue
        fall = 80 + 130 * rnd.random()
        y = int(-12 + fall * t)
        sway = math.sin(t * 1.7 + i) * 30
        sz = 6 if i % 3 else 8
        if (i + int(t * 6)) % 2:
            _rect(screen, pal[i % 5], (int(x0 + sway), y, sz, sz), 220)
        else:
            _rect(screen, pal[i % 5], (int(x0 + sway), y, sz, sz // 2), 220)

    # пьедестал: столб света ступенями, диск, медаль
    appear = P_clamp((age - 0.5) / 0.7)
    for i in range(12):
        q = i / 12
        half = int(26 + 120 * q)
        _rect(screen, (255, 224, 160), (cx - half, 60, half * 2, 300), int(30 * P_clamp(age / 1.2) * (1 - q * 0.5)))
    # диск-основание
    _rect(screen, (14, 12, 22), (cx - 190, cy + 96, 380, 14))
    _rect(screen, GOLD_2, (cx - 150, cy + 96, 300, 4))
    _rect(screen, GOLD, (cx - 110, cy + 96, 220, 2))
    # медаль: пиксельный квадрат с двойной рамкой
    mr = int(136 * (0.55 + 0.45 * appear)) // 2 * 2
    mc = mr // 2
    mrect = (cx - mc, cy - mc, mr, mr)
    _shadow(screen, mrect, 6, 190)
    _rect(screen, (10, 16, 32), mrect)
    _rect(screen, (26, 42, 78), (mrect[0] + 4, mrect[1] + 4, mr - 8, mr - 8))
    _frame(screen, mrect, GOLD, 4)
    _frame(screen, (mrect[0] + 8, mrect[1] + 8, mr - 16, mr - 16), GOLD_2, 2)
    # уголки медали
    for ox, oy in ((0, 0), (mr - 10, 0), (0, mr - 10), (mr - 10, mr - 10)):
        _rect(screen, GOLD, (mrect[0] + ox, mrect[1] + oy, 10, 10))
        _rect(screen, GOLD_DARK, (mrect[0] + ox + 3, mrect[1] + oy + 3, 4, 4))
    _blit_text(screen, "1", max(18, mr // 3), WHITE, (cx, cy - 12), 700, shadow=(40, 28, 6), anchor="mc")
    _blit_text(screen, "МЕСТО", 15, (255, 226, 170), (cx, cy + mr // 2 - 26), 700, anchor="mc")

    # шкала «1 из N выживших»
    total = max(1, len(getattr(game, "players", ())))
    bar_w = 320
    bx, by = cx - bar_w // 2, cy + 128
    _rect(screen, (10, 12, 20), (bx - 4, by - 4, bar_w + 8, 16))
    _frame(screen, (bx - 4, by - 4, bar_w + 8, 16), GOLD_2, 2)
    _rect(screen, GOLD, (bx, by, max(8, int(bar_w * appear)), 8))
    _rect(screen, (255, 240, 200), (bx, by, max(8, int(bar_w * appear)), 3))
    _blit_text(screen, f"1 из {total} выживших", 16, (214, 224, 240),
               (cx, by + 20), 500, anchor="tc")

    # заголовок «ПОБЕДА!» с пиксельной тенью (вместо плавного масштаба)
    pop = P_clamp((age - 0.10) / 0.62)
    if pop > 0:
        ease = 1 - (1 - pop) ** 3
        size = int(round(34 + 40 * ease + 4 * math.sin(pop * math.pi)))
        _blit_text(screen, "ПОБЕДА!", size, (255, 146, 64), (cx + 4, 44 + 4), 700, shadow=(70, 26, 10), anchor="tc")
        _blit_text(screen, "ПОБЕДА!", size, WHITE, (cx, 44), 700, shadow=(140, 64, 18), anchor="tc")

    # строки результата: сначала цифры матча, затем короткая фраза-память.
    if age > 1.7:
        k = P_clamp((age - 1.7) / 0.6)
        place, kills, secs = getattr(game, "result", None) or (1, 0, 0)
        line = (f"{kills} убийств  ·  {int(secs // 60)}:{int(secs % 60):02d}  ·  "
                f"1 из {len(getattr(game, 'players', ()))}")
        tw, th = _text_size(line, 20, 700)
        py = 498 + int((1 - k) * 12)
        prect = (cx - tw // 2 - 18, py, tw + 36, th + 16)
        _rect(screen, (8, 14, 30), prect, int(210 * k))
        _frame(screen, prect, GOLD_2, 2)
        _blit_text(screen, line, 20, (238, 244, 252), (cx, py + 8), 700)
        quote = "Шторм стих. Остров запомнит, что ты не отступил."
        quote_alpha = int(225 * P_clamp((age - 2.05) / 0.55))
        quote_w, _ = _text_size(quote, 14, 500)
        _blit_text_alpha(screen, quote, 14, (255, 229, 178), (cx - quote_w // 2, 539), None, quote_alpha)

    # таймер до статистики
    total_t = 10.0
    try:
        import game as _g  # noqa: PLC0415
        total_t = _g.VICTORY_BOOM_T
    except Exception:
        pass
    if age < total_t:
        left = max(0.0, total_t - age)
        k = P_clamp((age - 1.5) / 0.7)
        if k > 0:
            pw, ph = 440, 100
            px_, py_ = cx - pw // 2, screen.get_height() - 160
            panel(screen, (px_, py_, pw, ph), fill=(10, 16, 32), fill2=(8, 12, 26), stroke=GOLD_2,
                  shadow=4, alpha=int(238 * k))
            _blit_text(screen, "СТАТИСТИКА ЧЕРЕЗ", 14, (172, 184, 202), (cx, py_ + 12), 700, anchor="tc")
            _blit_text(screen, f"{left:0.1f} c", 34, WHITE, (cx, py_ + 34), 700, anchor="tc")
            barx, bary, barw, barh = px_ + 24, py_ + ph - 26, pw - 48, 10
            _rect(screen, (18, 26, 44), (barx, bary, barw, barh))
            _frame(screen, (barx, bary, barw, barh), KBD_LINE, 2)
            done = max(4, int((barw - 4) * (1 - left / total_t)))
            _rect(screen, GOLD, (barx + 2, bary + 2, done, barh - 4))
            _blit_text(screen, "Enter — итоги сразу  ·  Esc/Backspace — в меню", 14, MUTED,
                       (cx, screen.get_height() - 46), 500, anchor="tc")


# --------------------------------------------------------------------------
# Итоги матча (после победы/поражения)
# --------------------------------------------------------------------------
def draw_result(screen, buttons, game, hover=None):
    won = getattr(game, "state", "") == "won"
    if not won and getattr(game, "last_frame", None) is not None:
        veil(screen, 60, scan=False)
    t = max(0.0, float(getattr(game, "result_t", 0.0) or 0.0))
    try:
        import game as _g  # noqa: PLC0415
        boom_t = _g.VICTORY_BOOM_T
    except Exception:
        boom_t = 10.0
    appear = P_clamp((t - boom_t) / 0.45) if won else 1.0
    ease = 1 - (1 - appear) ** 3
    if won and appear <= 0:
        return
    dy = int((1 - ease) * 26)

    veil(screen, 200 if not won else 120, scan=True)
    accent = GOLD if won else (255, 143, 155)
    cx = screen.get_width() // 2
    place, kills, secs = getattr(game, "result", None) or (1, 0, 0)

    # ------------------------------------------------ шапка
    _blit_text(screen, "ПОБЕДА!" if won else "ТЫ УСТРАНЁН", 62 if won else 54, accent,
               (cx, 24 - dy), 700, shadow=(70, 34, 8) if won else (70, 22, 34), anchor="tc")
    sub_txt = ("Ты последний выживший. Шторм стих — остров запомнит, что ты не отступил." if won
               else f"Место {place} из {len(getattr(game, 'players', ()))}")
    _blit_text(screen, sub_txt, 20, (208, 218, 232), (cx, 104 - dy), 500, anchor="tc")

    # ------------------------------------------------ медаль места (пиксельный квадрат)
    ms = 128
    mx, my = cx - ms // 2, 140 - dy
    mrect = (mx, my, ms, ms)
    _shadow(screen, mrect, 6, 190)
    _rect(screen, (10, 16, 32), mrect)
    _rect(screen, (26, 42, 78), (mx + 4, my + 4, ms - 8, ms - 8))
    _frame(screen, mrect, accent, 4)
    _frame(screen, (mx + 8, my + 8, ms - 16, ms - 16), GOLD_2 if won else (150, 70, 86), 2)
    for ox, oy in ((0, 0), (ms - 10, 0), (0, ms - 10), (ms - 10, ms - 10)):
        _rect(screen, accent, (mx + ox, my + oy, 10, 10))
    _blit_text(screen, f"#{place}", 46, accent, (cx, my + 44), 700, shadow=(20, 12, 4), anchor="mc")
    _blit_text(screen, "МЕСТО", 14, MUTED, (cx, my + ms - 26), 700, anchor="mc")

    # ------------------------------------------------ карточки статистики
    acc = 100.0 * game.stats.get("hits", 0) / max(1, game.stats.get("shots", 0))
    stats = (
        (str(kills), "УБИЙСТВА", GOLD),
        (f"{int(secs // 60)}:{int(secs % 60):02d}", "ВРЕМЯ", WHITE),
        (str(int(game.xp_total)), "ОПЫТ", BLUE),
        (f"{int(acc)}%", "ТОЧНОСТЬ", GREEN),
        (str(int(game.stats.get("damage", 0))), "УРОН", (255, 170, 120)),
        (str(game.stats.get("built", 0)), "ПОСТРОЕК", (190, 200, 255)),
    )
    cw, ch, gap = 186, 78, 14
    total = cw * 3 + gap * 2
    x0 = cx - total // 2
    base_y = 290 - dy
    for i, (value, label, col) in enumerate(stats):
        col_i, row = i % 3, i // 3
        delay = P_clamp((appear - i * 0.05) / 0.6) if won else 1.0
        off = int((1 - delay) * 22)
        box = (x0 + col_i * (cw + gap), base_y + row * (ch + 12) + off, cw, ch)
        stat_cell(screen, box, value, label, col, 34, 14)

    # ------------------------------------------------ рекорд и профиль
    try:
        import game as _g  # noqa: PLC0415
        mode_name = _g.MODES.get(game.mode, _g.MODES["solo"])["name"]
    except Exception:
        mode_name = str(getattr(game, "mode", "solo")).upper()
    try:
        mode_best = game.best_for_mode()
    except Exception:
        mode_best = 0
    new_rec = kills > 0 and kills >= mode_best
    prof = getattr(game, "profile", {}) or {}
    best_line = (f"{mode_name} · рекорд {mode_best} убийств" + ("  ·  НОВЫЙ РЕКОРД!" if new_rec else ""))
    _blit_text(screen, best_line, 18, GOLD if new_rec else (200, 214, 232),
               (cx, base_y + 2 * (ch + 12) + 10), 700, anchor="tc")
    _blit_text(screen, f"матчей {prof.get('matches', 0)} · побед {prof.get('wins', 0)} · "
                       f"убийств {prof.get('kills', 0)}", 15, MUTED,
               (cx, base_y + 2 * (ch + 12) + 36), 500, anchor="tc")

    # ------------------------------------------------ кнопки
    for rect, label, kind, hov_name in ((buttons[0], "ENTER — ЕЩЁ РАЗ", "green", "play"),
                                         (buttons[1], "В МЕНЮ", "normal", "menu")):
        button(screen, rect, label, kind, 22, hover=hover == hov_name)
    _blit_text(screen, "Enter — ещё раз · Esc/Backspace — в меню · F11 — полный экран", 14, MUTED,
               (cx, buttons[0].bottom + 20), 500, anchor="tc")


# --------------------------------------------------------------------------
# Заставка «EVRIK COMPANY» (вход в приложение)
# --------------------------------------------------------------------------
def _intro_hero(screen, cx, cy, p, t, skin_id=None):
    """Герой лобби на заставке 2.7.2: выезжает снизу, вспыхивает пояс, уходит в свет.

    Рисуется ПОД названием (как фон сцены), поэтому логотип и буквы остаются
    читаемыми. Фигура — та же сетка 24×34 из shared/gamedata.json, что в меню,
    с видимыми ногами в стоячей позе.
    """
    if p < 0.05 or p > 0.9:
        return
    try:
        import game as _g  # noqa: PLC0415
        skin = _g.skin_by_id(skin_id or _g.DEFAULT_SKIN)
    except Exception:
        return
    # появление: 0..0.16 — подъём, 0.70..0.88 — растворение
    rise = P_clamp((p - 0.05) / 0.11)
    gone = P_clamp((p - 0.70) / 0.18)
    alpha = int(255 * P_clamp(rise * 1.4) * (1.0 - gone))
    if alpha <= 4:
        return
    w, h = screen.get_size()
    podium_y = int(h * 0.9)
    # лучи за фигурой
    rays = pygame.Surface((w, h), pygame.SRCALPHA)
    n = 18
    spin = t * 0.35
    for i in range(n):
        a0 = spin + math.pi * 2 * i / n
        a1 = a0 + math.pi / n * 0.5
        r = int(max(w, h) * 0.9)
        pts = [(cx, int(h * 0.62)),
               (cx + int(math.cos(a0) * r), int(h * 0.62 + math.sin(a0) * r)),
               (cx + int(math.cos(a1) * r), int(h * 0.62 + math.sin(a1) * r))]
        pygame.draw.polygon(rays, (127, 212, 255, int(16 * (alpha / 255))), pts)
    screen.blit(rays, (0, 0))
    # подиум: три ступени
    for k, sw, sh, col, line in ((1.0, int(w * 0.42), 10, (27, 43, 88), (53, 80, 140)),
                                 (0.8, int(w * 0.32), 9, (34, 55, 110), (74, 107, 168)),
                                 (0.58, int(w * 0.23), 9, (42, 65, 118), skin["main"])):
        _rect(screen, col, (cx - sw // 2, podium_y - sh, sw, sh), alpha)
        _rect(screen, line, (cx - sw // 2, podium_y - sh, sw, 2), alpha)
        podium_y -= sh
    # свечение вокруг героя
    cell = max(2, round(h * 0.0112 * 25 / 34))  # при 720p — 6 px → фигура 144×204
    spr = P._hero_sprite(skin["id"], cell)
    bob = int(round(math.sin(t * 2.4) * 2))
    sx = cx - spr.get_width() // 2
    sy = podium_y - spr.get_height() + 6 + int((1 - rise) * 26) + bob
    glow = P._halo_disc(int(spr.get_width() * 0.8), skin["main"], int(70 * (alpha / 255)))
    screen.blit(glow, (cx - glow.get_width() // 2, sy + spr.get_height() // 2 - glow.get_height() // 2))
    if alpha < 255:
        spr = spr.copy()
        spr.set_alpha(alpha)
    screen.blit(spr, (sx, sy))
    # вспышка-«скан» по поясу: одна светлая полоса пробегает сверху вниз
    scan = P_clamp((p - 0.22) / 0.2)
    if 0.0 < scan < 1.0:
        ly = sy + int(spr.get_height() * (0.18 + 0.62 * scan))
        bar = pygame.Surface((spr.get_width() + 28, 8), pygame.SRCALPHA)
        for i in range(8):
            a = int(170 * (1 - abs(i - 3.5) / 4.5))
            bar.fill((255, 255, 255, a), (0, i, bar.get_width(), 1))
        bar.set_alpha(int(alpha * (1 - abs(scan - 0.5) * 1.2)))
        screen.blit(bar, (sx - 14, ly))


def draw_intro(screen, t, total: float, skin_id=None):
    """Пиксельная заставка 2.7.2: звёздное небо, герой в раскраске, цветок,
    «EVRIK COMPANY», «ПРЕДСТАВЛЯЕТ» — и влёт камеры в буквы."""
    p = P_clamp(t / total)
    if p < 0.58:
        ease = (p / 0.58) ** 1.25
        zoom = 0.52 + 0.51 * ease
    else:
        k = (p - 0.58) / 0.42
        zoom = 1.03 + 3.6 * (k ** 2.1)
    flash = P_clamp((p - 0.845) / 0.075) * (1 - P_clamp((p - 0.93) / 0.07))
    fade = 1.0 - P_clamp((p - 0.9) / 0.1)

    w, h = screen.get_size()
    screen.fill((6, 10, 22))
    # пиксельное небо: полосы + звёзды (детерминированы)
    for band, col in ((0, (8, 13, 28)), (h // 4, (10, 16, 34)), (h // 2, (13, 21, 44)), (3 * h // 4, (16, 26, 52))):
        _rect(screen, col, (0, band, w, h // 4 + 2))
    rnd = random.Random(0x5EED)
    for _ in range(120):
        sx = rnd.randrange(0, w, 4)
        sy = rnd.randrange(0, h, 4)
        sz = 4 if rnd.random() < 0.2 else 2
        col = (223, 233, 255) if rnd.random() < 0.8 else (255, 233, 181)
        tw = 0.55 + 0.45 * math.sin(t * (1.2 + rnd.random()) + rnd.random() * 6)
        _rect(screen, col, (sx, sy, sz, sz), int(200 * tw))
    # сетка перспективы: шаг растёт с наездом камеры
    step = max(24, int(round(92 * (1.7 - 1.2 * P_clamp(p / 0.7)))))
    ga = int(70 * (1 - P_clamp((p - 0.62) / 0.32)))
    if ga > 0:
        for gx in range((w // 2) % step, w, step):
            _rect(screen, (74, 107, 168), (gx, 0, 2, h), ga)
        for gy in range((h // 2) % step, h, step):
            _rect(screen, (74, 107, 168), (0, gy, w, 2), ga)

    cx, cy = w // 2, h // 2
    # герой-боец за названием: та же фигура, что в лобби (2.7.2)
    _intro_hero(screen, cx, cy, p, t, skin_id)
    # затемняющая пелена между героем и текстом — буквы читаются чисто
    _rect(screen, (5, 8, 15), (0, 0, w, h), 92)
    # цветок из пиксельных лепестков-ромбов
    mark_a = P_clamp(p / 0.18) * (1 - P_clamp((p - 0.72) / 0.14))
    if mark_a > 0.01:
        grow = P._ease_out_back(P_clamp(p / 0.26)) if hasattr(P, "_ease_out_back") else P_clamp(p / 0.26)
        ms = int(round(156 * (0.35 + 0.65 * grow)))
        rot = -110 * (1 - grow)
        my = cy - 136 - int((1 - P_clamp(p / 0.22)) * 16)
        pixel_flower(screen, cx, my, ms, GOLD, int(255 * mark_a), rot)

    # «EVRIK COMPANY»: кегль растёт с зумом, пиксельная тень
    title_w = min(w * 0.78, 900) * zoom
    if title_w >= 8 and fade > 0:
        size = int(round(P_clamp(title_w * 0.105, 24, 150)))
        alpha = int(255 * P_clamp(p / 0.12) * fade)
        evrik = "EVRIK"
        comp = "COMPANY"
        gap = max(6, int(size * 0.28))
        w1, h1 = _text_size(evrik, size, 700)
        w2, h2 = _text_size(comp, size, 700)
        tot = w1 + gap + w2
        x0 = cx - tot // 2
        y0 = cy - max(h1, h2) // 2
        _blit_text_alpha(screen, evrik, size, (255, 214, 102), (x0 + 6, y0 + 6), (60, 34, 4), int(alpha * 0.7))
        _blit_text_alpha(screen, comp, size, (226, 236, 250), (x0 + w1 + gap + 6, y0 + 6), (18, 28, 50), int(alpha * 0.7))
        _blit_text_alpha(screen, evrik, size, (255, 232, 150), (x0, y0), (122, 78, 8), alpha)
        _blit_text_alpha(screen, comp, size, (238, 244, 255), (x0 + w1 + gap, y0), (42, 60, 100), alpha)
    # линия под названием
    rule_a = P_clamp((p - 0.16) / 0.12) * (1 - P_clamp((p - 0.74) / 0.16))
    if rule_a > 0.02:
        rw = int(min(w * 0.52, 460) * (0.15 + 0.85 * P_clamp((p - 0.16) / 0.16))
                 * (1 + 0.9 * P_clamp((p - 0.7) / 0.2)))
        ry = cy + 72
        _rect(screen, (255, 209, 102), (cx - rw // 2, ry, rw, 4), int(200 * rule_a))
        _rect(screen, (122, 78, 8), (cx - rw // 2 + 4, ry + 4, rw - 8, 2), int(160 * rule_a))

    # «ПРЕДСТАВЛЯЕТ» по буквам
    word = "ПРЕДСТАВЛЯЕТ"
    size = 20
    widths = [_text_size(ch, size, 500)[0] + 10 for ch in word]
    tot = sum(widths) - 10
    sx = cx - tot // 2
    for i, ch in enumerate(word):
        appear = P_clamp((t - 0.9 - i * 0.032) / 0.34)
        if appear > 0:
            a = int(220 * appear * (1 - P_clamp((p - 0.78) / 0.16)))
            if a > 0:
                _blit_text_alpha(screen, ch, size, (226, 234, 246), (sx, cy + 92 + int((1 - appear) * 8)),
                                 None, a)
        sx += widths[i]

    # финальные переходы: гаснем, вспышка, темнота под меню
    if p > 0.84:
        scene_fade = 1.0 - P_clamp((p - 0.84) / 0.08)
        if scene_fade < 1.0:
            _rect(screen, (5, 8, 15), (0, 0, w, h), int(235 * (1 - scene_fade)))
    if flash > 0:
        _rect(screen, (255, 244, 214), (0, 0, w, h), int(232 * flash))
    if p > 0.9:
        _rect(screen, (4, 7, 13), (0, 0, w, h), int(255 * P_clamp((p - 0.9) / 0.1)))
    if t > total * 0.72:
        a = int(150 + 70 * math.sin(t * 5))
        tw, th = _text_size("нажми любую клавишу", 20, 500)
        pill = (cx - tw // 2 - 16, h - 56, tw + 32, th + 16)
        _rect(screen, (8, 12, 26), pill, int(a * 0.8))
        _frame(screen, pill, LINE_HI, 2)
        _blit_text_alpha(screen, "нажми любую клавишу", 20, (250, 246, 232),
                         (cx, h - 56 + 8), None, min(255, a + 30))
    return t >= total


def _blit_text_alpha(surf, text, size, color, pos, shadow=None, alpha=255):
    """Как _blit_text, но с прозрачностью (для заставки)."""
    x, y = pos
    if alpha <= 0:
        return 0, 0
    f = P.font(size, 700)
    img = f.render(text, True, (*color[:3],))
    bb = img.get_bounding_rect()
    dx, dy = int(round(x - bb.x)), int(round(y - bb.y))
    if shadow is not None:
        sh = f.render(text, True, (*shadow[:3],))
        sh.set_alpha(alpha)
        surf.blit(sh, (dx + 4, dy + 4))
    if alpha < 255:
        img.set_alpha(alpha)
    surf.blit(img, (dx, dy))
    return bb.width, bb.height


def pixel_flower(surf, cx, cy, size, color, alpha=255, rot_deg=0.0):
    """Пиксельный цветок-логотип: та же форма, что brand в shared/gamedata.json.

    Сетка 64×64 из клеток: для каждой клетки проверяем, попадает ли её центр в
    лепесток-эллипс (petalInner 4 / petalOuter 26 / petalWidth 5.2, шесть
    лепестков) или в сердцевину. Получается честный 16-bit спрайт, совпадающий
    с веб-логотипом по силуэту.
    """
    if size < 12 or alpha <= 0:
        return
    cell = max(3, size // 14)
    n = max(6, size // cell)
    k = 64.0 / n
    inner, outer, width = 4.0, 26.0, 5.2
    a_axis = (outer - inner) / 2.0
    dc = (outer + inner) / 2.0
    petals = []
    for i in range(6):
        ang = math.radians(rot_deg + i * 60 - 90)
        petals.append((math.cos(ang), math.sin(ang)))
    x0 = int(round((cx - n * cell / 2.0) / cell)) * cell
    y0 = int(round((cy - n * cell / 2.0) / cell)) * cell
    core_r = 5.5
    light = (255, 240, 190)
    for gy in range(n):
        for gx in range(n):
            px = (gx + 0.5) * k - 32.0
            py = (gy + 0.5) * k - 32.0
            hit = False
            edge = False
            for ca, sa in petals:
                along = px * ca + py * sa
                perp = -px * sa + py * ca
                t = (along - dc) / a_axis
                q = perp / width
                if t * t + q * q <= 1.0:
                    hit = True
                    if t * t + q * q > 0.62:
                        edge = True
                    break
            if not hit and (px * px + py * py) <= core_r * core_r:
                hit = True
                edge = False
            if not hit:
                continue
            sx, sy = x0 + gx * cell, y0 + gy * cell
            _rect(surf, color, (sx, sy, cell, cell), alpha)
            # объём: ближняя к центру и «верхняя» грань светлее, дальний край темнее
            if edge:
                _rect(surf, GOLD_2, (sx, sy + cell - max(1, cell // 3), cell, max(1, cell // 3)), int(alpha * 0.8))
            elif (px + py) < -6 and not (px * px + py * py) <= core_r * core_r:
                _rect(surf, light, (sx, sy, max(1, cell // 2), max(1, cell // 2)), int(alpha * 0.55))
    cs = max(2, int(round(core_r * 2 / k)) - 1)
    ccx = x0 + n * cell // 2
    ccy = y0 + n * cell // 2
    _rect(surf, (255, 244, 210), (ccx - cs * cell // 2, ccy - cs * cell // 2, cs * cell, cs * cell), alpha)


def P_clamp(v, lo=0.0, hi=1.0):
    return lo if v < lo else (hi if v > hi else v)
