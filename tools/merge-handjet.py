#!/usr/bin/env python3
"""Собирает полный Handjet (кириллица + латиница) в один .ttf для настольной версии.

Веб-версия грузит в браузер отдельные сабсеты woff2 (браузер сам выбирает
нужный). У настольной версии (pygame / SDL_ttf) один шрифт и один кегль,
поэтому кириллический и латинский сабсеты сливаются в один TTF:
fonts/handjet-500.ttf и fonts/handjet-700.ttf.

Нужен fontTools (pip install fonttools):
    python3 tools/merge-handjet.py
"""

from pathlib import Path
from fontTools.merge import Merger

ROOT = Path(__file__).resolve().parent.parent
FONTS = ROOT / "fonts"

for weight in ("500", "700"):
    parts = [FONTS / f"handjet-cyrillic-{weight}-normal.woff2",
             FONTS / f"handjet-latin-{weight}-normal.woff2"]
    missing = [p for p in parts if not p.exists()]
    if missing:
        raise SystemExit("нет исходников: " + ", ".join(str(p) for p in missing))
    merged = Merger().merge([str(p) for p in parts])
    out = FONTS / f"handjet-{weight}.ttf"
    merged.save(str(out))
    print(f"{out.name}: {out.stat().st_size} Б")
