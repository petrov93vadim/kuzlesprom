#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Загрузка шрифтов под открытой лицензией SIL OFL (Russo One, Golos Text, JetBrains Mono)
в src/assets/fonts/ и формирование манифеста src/assets/fonts/fonts_manifest.json.

Каждый шрифт берётся тремя наборами символов:
  * cyrillic  — русские буквы и знак №;
  * latin     — латиница, цифры, знаки препинания, «ёлочки», тире;
  * latin-ext — в том числе знак рубля ₽ (U+20BD).

Сборщик tools/build_site.py встраивает файлы из манифеста прямо в CSS (base64),
поэтому при переходах между страницами шрифт не «прыгает».
Используется только стандартная библиотека Python 3.
"""

from __future__ import annotations

import json
from pathlib import Path
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parent.parent
FONTS_DIR = ROOT / "src" / "assets" / "fonts"
MANIFEST = FONTS_DIR / "fonts_manifest.json"
CDN = "https://cdn.jsdelivr.net/npm/@fontsource"

UNICODE_RANGES = {
    "cyrillic": "U+0301, U+0400-045F, U+0490-0491, U+04B0-04B1, U+2116",
    "latin": (
        "U+0000-00FF, U+0131, U+0152-0153, U+02BB-02BC, U+02C6, U+02DA, U+02DC, U+0304, U+0308, "
        "U+0329, U+2000-206F, U+20AC, U+2122, U+2191, U+2193, U+2212, U+2215, U+FEFF, U+FFFD"
    ),
    "latin-ext": (
        "U+0100-02BA, U+02BD-02C5, U+02C7-02CC, U+02CE-02D7, U+02DD-02FF, U+0304, U+0308, U+0329, "
        "U+1D00-1DBF, U+1E00-1E9F, U+1EF2-1EFF, U+2020, U+20A0-20AB, U+20AD-20C0, U+2113, "
        "U+2C60-2C7F, U+A720-A7FF"
    ),
}

# (семейство, пакет fontsource, базовое имя файла, начертания)
FAMILIES = [
    ("Russo One", "russo-one", "RussoOne", {400: "Regular"}),
    ("Golos Text", "golos-text", "GolosText", {400: "Regular", 700: "Bold"}),
    ("JetBrains Mono", "jetbrains-mono", "JetBrainsMono", {400: "Regular", 700: "Bold"}),
]


def local_filename(base: str, style_name: str, subset: str) -> str:
    # Имена уже скачанных файлов сохраняем без изменений (кириллица — без суффикса).
    if subset == "cyrillic":
        return f"{base}-{style_name}.woff2"
    return f"{base}-{style_name}-{subset}.woff2"


def is_valid_woff2(path: Path) -> bool:
    if not path.is_file() or path.stat().st_size < 1500:
        return False
    with path.open("rb") as fh:
        return fh.read(4) == b"wOF2"


def download(url: str, target: Path) -> bool:
    if is_valid_woff2(target):
        return True
    req = urllib.request.Request(url, headers={"User-Agent": "KLPX-Static-Builder/2.0"})
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            data = resp.read()
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        print(f"[WARN] Не удалось скачать {target.name}: {exc}")
        return False
    if len(data) < 1500 or data[:4] != b"wOF2":
        print(f"[WARN] Получен некорректный WOFF2 для {target.name}")
        return False
    target.write_bytes(data)
    print(f"[OK] Скачан {target.name} ({len(data)} байт)")
    return True


def main() -> int:
    FONTS_DIR.mkdir(parents=True, exist_ok=True)
    entries = []
    missing = 0
    for family, pkg, base, weights in FAMILIES:
        for weight, style_name in weights.items():
            for subset, urange in UNICODE_RANGES.items():
                fname = local_filename(base, style_name, subset)
                url = f"{CDN}/{pkg}/files/{pkg}-{subset}-{weight}-normal.woff2"
                if download(url, FONTS_DIR / fname):
                    entries.append(
                        {
                            "family": family,
                            "weight": weight,
                            "subset": subset,
                            "unicode_range": urange,
                            "file": fname,
                        }
                    )
                else:
                    missing += 1
    MANIFEST.write_text(json.dumps(entries, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[OK] Манифест шрифтов: {len(entries)} начертаний, пропущено: {missing}")
    return 0 if missing == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
