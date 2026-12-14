#!/usr/bin/env python3
"""Сборка настольного приложения «ЭВРИКШОТ» через PyInstaller.

Локально:   python desktop/build.py
В CI:       тот же вызов на ubuntu-latest / windows-latest / macos-latest
Результат:  desktop/dist/evrikshot/  (onedir, запускается без Python)
            desktop/dist/evrikshot-<os>.zip

Почему onedir, а не onefile: стартует в 3–5 раз быстрее и не распаковывается
во временный каталог при каждом запуске. Для «настоящего» приложения это
важнее, чем один файл.
"""

from __future__ import annotations

import os
import platform
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

# Windows-консоль иначе падает на русских строках при выводе
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

HERE = Path(__file__).resolve().parent
NAME = "evrikshot"
VERSION = "2.7.1"
ENTRY = HERE / "game.py"
SHARED = HERE.parent / "shared"          # общие данные платформ — кладём в сборку
FONTS = HERE.parent / "fonts"            # Handjet для пиксельного меню
FONT_FILES = ("handjet-500.ttf", "handjet-700.ttf")


def os_tag() -> str:
    system = platform.system().lower()
    if system == "windows":
        return "windows-x64"
    if system == "darwin":
        return "macos"
    return "linux-x64"


def main() -> int:
    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        print("Нужен PyInstaller: pip install -r desktop/requirements.txt", file=sys.stderr)
        return 1

    dist = HERE / "dist"
    build = HERE / "build"
    for path in (dist, build):
        if path.exists():
            shutil.rmtree(path)

    args = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--windowed",
        "--name",
        NAME,
        "--onedir",
        "--distpath",
        str(dist),
        "--workpath",
        str(build),
        "--specpath",
        str(build),
        # pygame-ce не тянет лишние подпакеты, но примеры/тесты ему не нужны
        "--exclude-module",
        "tkinter",
        "--exclude-module",
        "unittest",
        "--exclude-module",
        "pytest",
        "--exclude-module",
        "nuitka",
        "--add-data", f"{SHARED}{os.pathsep}shared",
    ]
    # В сборку кладём только два объединённых TTF Handjet (кириллица + латиница):
    # остальные веб-сабсеты в настольной версии не нужны
    fonts_dir = build / "fonts"
    fonts_dir.mkdir(parents=True, exist_ok=True)
    for name in FONT_FILES:
        src = FONTS / name
        if src.exists():
            shutil.copy2(src, fonts_dir / name)
    if any((fonts_dir / name).exists() for name in FONT_FILES):
        args[-1:-1] = ["--add-data", f"{fonts_dir}{os.pathsep}fonts"]
    args.append(str(ENTRY))
    icon = HERE / ("icon.ico" if platform.system() == "Windows" else "icon.png")
    if icon.exists():
        args[-1:-1] = ["--icon", str(icon)]

    print(" ".join(args))
    subprocess.run(args, check=True)

    app_dir = dist / NAME
    if not app_dir.exists():
        # macOS: --windowed кладёт dist/evrikshot.app
        app_dir = dist / f"{NAME}.app"
    if not app_dir.exists():
        print("PyInstaller ничего не собрал в", dist, file=sys.stderr)
        return 1

    # README и лицензия рядом с исполняемым файлом — чтобы архив был самодостаточным
    for extra in ("README.md",):
        src = HERE / extra
        if src.exists():
            shutil.copy2(src, app_dir / extra)

    # версия в имени архива + подсказка пользователю
    # латинское имя файла: на Windows с cp1251 кириллица в имени архива ломается
    (app_dir / "START-HERE.txt").write_text(
        "ЭВРИКШОТ — настольная версия %s\n\n"
        "Windows: evrikshot.exe\n"
        "Linux:   ./evrikshot\n"
        "macOS:   evrikshot.app (может понадобиться правый клик → «Открыть»)\n\n"
        "Управление: WASD — движение, Shift — бег, ЛКМ — огонь, ПКМ — поворот рампы,\n"
        "B — режим стройки, Q/E/C — стена/пол/рампа, 1/2 — кирка/оружие,\n"
        "F — подобрать/открыть сундук, R — перезарядка, Esc — пауза, F11 — полный экран.\n" % VERSION,
        encoding="utf-8",
    )

    archive = dist / f"{NAME}-v{VERSION}-{os_tag()}.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(app_dir.rglob("*")):
            if path.is_file():
                zf.write(path, Path(NAME) / path.relative_to(app_dir))
    size = archive.stat().st_size / 1024 / 1024
    print(f"\nготово: {archive} ({size:.1f} МБ)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
