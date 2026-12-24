#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
QA Page Tester & Subfolder HTTP Server для kuzlesprom.ru (ООО «Леспромхоз „Кузнецкий“»).
Эмулирует как корневой хостинг (/), так и подпапку GitHub Pages (/kuzlesprom/).
Только стандартная библиотека Python 3.
"""

from __future__ import annotations

import argparse
import functools
import http.server
import mimetypes
import os
import re
import socketserver
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
SUBFOLDER_PREFIX = "/kuzlesprom"

PAGES = [
    "index.html", "doska-brus.html", "tara-pallety.html", "mebel-stolyarka.html",
    "kruglyak-fankryazh.html", "export-sng.html", "calculator.html",
    "o-predpriyatii.html", "kontakty.html", "privacy.html", "consent.html", "404.html",
]
EXTRA_FILES = [".nojekyll", "robots.txt", "sitemap.xml", "manifest.webmanifest", "sw.js", "favicon.svg"]


class SubfolderHTTPRequestHandler(http.server.SimpleHTTPRequestHandler):
    """Раздаёт dist/ одновременно по / и по /kuzlesprom/ (эмуляция GitHub Pages)."""

    def translate_path(self, path: str) -> str:
        clean_path = path.split("?", 1)[0].split("#", 1)[0]
        if clean_path == SUBFOLDER_PREFIX or clean_path == SUBFOLDER_PREFIX + "/":
            clean_path = "/index.html"
        elif clean_path.startswith(SUBFOLDER_PREFIX + "/"):
            clean_path = clean_path[len(SUBFOLDER_PREFIX):]
        elif clean_path == "/":
            clean_path = "/index.html"
        return super().translate_path(clean_path)

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, format: str, *args) -> None:
        if os.environ.get("QA_VERBOSE") == "1":
            super().log_message(format, *args)


class ThreadingTCPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def start_server(port: int) -> tuple[ThreadingTCPServer, int]:
    mimetypes.add_type("application/javascript", ".js")
    mimetypes.add_type("image/svg+xml", ".svg")
    mimetypes.add_type("image/webp", ".webp")
    mimetypes.add_type("application/manifest+json", ".webmanifest")
    handler = functools.partial(SubfolderHTTPRequestHandler, directory=str(DIST))
    server = ThreadingTCPServer(("127.0.0.1", port), handler)
    actual_port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, actual_port


def _check_url(url: str, checked: set[str], errors: list[str]) -> bytes | None:
    if url in checked:
        return None
    try:
        with urllib.request.urlopen(url, timeout=5) as resp:
            if resp.status != 200:
                errors.append(f"{url} -> HTTP {resp.status}")
                return None
            data = resp.read()
            checked.add(url)
            return data
    except urllib.error.HTTPError as exc:
        errors.append(f"{url} -> HTTP {exc.code}")
    except Exception as exc:  # noqa: BLE001
        errors.append(f"{url} -> {type(exc).__name__}: {exc}")
    return None


def run_http_check() -> int:
    if not DIST.is_dir():
        print("[FAIL] Нет папки dist/. Сначала запустите: python -B tools/build_site.py")
        return 1

    server, port = start_server(0)
    errors: list[str] = []
    checked: set[str] = set()
    ref_re = re.compile(r'(?:src|href)=["\'](\./[^"\'#]+)["\']')

    try:
        for prefix in ("", SUBFOLDER_PREFIX):
            base = f"http://127.0.0.1:{port}{prefix}"
            for extra in EXTRA_FILES:
                _check_url(f"{base}/{extra}", checked, errors)
            for page in PAGES:
                body_bytes = _check_url(f"{base}/{page}", checked, errors)
                if body_bytes is None:
                    continue
                body = body_bytes.decode("utf-8", errors="replace")
                # DOM contract spot checks
                if "klpx-brand-seal" not in body:
                    errors.append(f"[DOM] {prefix}/{page}: отсутствует .klpx-brand-seal")
                if "js-theme-toggle" not in body:
                    errors.append(f"[DOM] {prefix}/{page}: отсутствует .js-theme-toggle")
                if page == "calculator.html" and "calc-export-json-btn" in body:
                    errors.append(f"[DOM] {prefix}/{page}: найдена удалённая кнопка calc-export-json-btn")
                for marker, label in (
                    ("js-nav-toggle", "кнопка-бургер .js-nav-toggle"),
                    ('id="klpx-main-nav"', "меню #klpx-main-nav"),
                    ("klpx-nav-backdrop js-nav-close", "затемнение вне меню"),
                    ("klpx-nav-close js-nav-close", "крестик меню"),
                    ("js-to-top", "кнопка «Наверх» .js-to-top"),
                ):
                    if marker not in body:
                        errors.append(f"[DOM] {prefix}/{page}: отсутствует {label}")
                strip = body[body.find('class="klpx-topstrip"'):body.find('<header class="klpx-header"')].replace("\u00a0", " ")
                if "Ясная Поляна" in strip or "Дворики" in strip:
                    errors.append(f"[DOM] {prefix}/{page}: в верхней полосе осталась строка «Кузнецк, Дворики, Ясная Поляна»")
                if page == "404.html" and 'href="tel:+78415742340"' not in body:
                    errors.append(f"[DOM] {prefix}/{page}: отсутствует кнопка звонка tel:+78415742340")
                if "•" in body or "·" in body:
                    errors.append(f"[DOM] {prefix}/{page}: найден запрещённый символ буллита •/·")
                if page in ("o-predpriyatii.html", "kontakty.html") and 'class="eskd-code"' in body:
                    errors.append(f"[DOM] {prefix}/{page}: найдена лишняя зелёная плашка .eskd-code")
                if page == "calculator.html" and "Калькулятор загрузки</span>" in body:
                    errors.append(f"[DOM] {prefix}/{page}: не удалена плашка «Калькулятор загрузки»")

                for ref in sorted(set(ref_re.findall(body))):
                    asset_url = f"{base}/{ref[2:]}"
                    _check_url(asset_url, checked, errors)
    finally:
        server.shutdown()
        server.server_close()

    print(f"QA HTTP Check: проверено {len(checked)} уникальных URL под / и {SUBFOLDER_PREFIX}/")
    if errors:
        for err in errors:
            print(f"[FAIL] {err}")
        return 1
    print("[PASS] Все 12 HTML-страниц, ресурсы и контракты DOM вернули HTTP 200 (0×404).")
    return 0


BROWSER_AUDIT_JS = r"""
() => {
  const cw = document.documentElement.clientWidth;
  const sw = document.documentElement.scrollWidth;
  const issues = [];
  if (sw > cw + 1) {
    issues.push(`Horizontal overflow: scrollWidth=${sw} > clientWidth=${cw}`);
  }
  const seal = document.querySelector('.klpx-brand-seal');
  const sealImg = document.querySelector('.klpx-brand-seal img');
  if (!seal || !sealImg) {
    issues.push('Header circular seal missing');
  } else {
    const sr = seal.getBoundingClientRect();
    const br = getComputedStyle(seal).borderRadius;
    if (Math.abs(sr.width - sr.height) > 2) {
      issues.push(`Header seal not circular: ${sr.width.toFixed(1)}x${sr.height.toFixed(1)}`);
    }
    if (br !== '50%' && parseFloat(br) < sr.width / 2 - 2) {
      issues.push(`Header seal border-radius not round: ${br}`);
    }
    if (!sealImg.complete || sealImg.naturalWidth === 0) {
      issues.push('Header emblem image failed to load');
    }
  }
  const imgs = Array.from(document.querySelectorAll('img'));
  for (const img of imgs) {
    const r = img.getBoundingClientRect();
    if (r.width > 0 && r.height > 0 && (!img.complete || img.naturalWidth === 0)) {
      issues.push(`Broken image: ${img.getAttribute('src')}`);
    }
  }
  const theme = document.documentElement.getAttribute('data-theme');
  if (theme !== 'light' && theme !== 'dark') {
    issues.push(`Unexpected data-theme: ${theme}`);
  }
  if (!document.querySelector('.js-theme-toggle')) {
    issues.push('Theme toggle button missing');
  }
  if (document.getElementById('calc-export-json-btn')) {
    issues.push('Removed JSON export button still present');
  }
  if (/выручк|64[,.]5\s*млн|слабовидящ|[•·]/i.test(document.body.innerText || '')) {
    issues.push('Forbidden text (revenue, a11y, or bullet •/·) found in rendered body text');
  }
  const container = document.querySelector('main.container');
  let containerRatio = null;
  if (container && cw >= 1600) {
    containerRatio = Number((container.getBoundingClientRect().width / cw).toFixed(4));
    if (containerRatio < 0.62 || containerRatio > 0.76) {
      issues.push(`Unexpected desktop container scale ratio: ${containerRatio} (cw=${cw})`);
    }
  }
  const calcLeft = document.querySelector('.calc-inputs');
  const calcRight = document.querySelector('.calc-side');
  let calcButtonsMaxBottom = null;
  if (calcLeft && calcRight && cw > 1024) {
    const truck = document.querySelector('.calc-truck-panel');
    const actions = document.querySelector('.calc-actions-panel');
    if (!truck || !actions || !calcRight.contains(actions)) {
      issues.push('Calculator action buttons panel missing from .calc-side');
    } else if (actions.getBoundingClientRect().top < truck.getBoundingClientRect().bottom - 1) {
      issues.push('Calculator actions panel must sit below truck loading panel');
    }
    if (calcRight.getBoundingClientRect().height >= calcLeft.getBoundingClientRect().height) {
      issues.push('Right calculator column should remain more compact than left column');
    }
    const calcBtnIds = [
      'calc-add-sku-btn', 'calc-add-custom-btn',
      'calc-fill-rfq-btn', 'calc-print-btn', 'calc-export-txt-btn', 'calc-clear-btn'
    ];
    let maxBottom = 0;
    for (const id of calcBtnIds) {
      const btn = document.getElementById(id);
      if (!btn) {
        issues.push(`Missing calculator button #${id}`);
      } else {
        const b = btn.getBoundingClientRect().bottom;
        if (b > maxBottom) maxBottom = b;
        if (cw >= 1280 && window.innerHeight >= 1000 && window.scrollY === 0 && b > window.innerHeight) {
          issues.push(`Button #${id} below fold at scrollY=0: bottom=${b.toFixed(1)}px > innerHeight=${window.innerHeight}px`);
        }
      }
    }
    calcButtonsMaxBottom = Number(maxBottom.toFixed(2));
  }
  const telBtn = document.querySelector('a[href="tel:+78415742340"].btn-primary');
  return {
    path: location.pathname,
    clientWidth: cw,
    scrollWidth: sw,
    containerRatio,
    theme,
    calcButtonsMaxBottom,
    hasPrimaryTelButton: !!telBtn,
    issues
  };
}
"""


def main() -> int:
    parser = argparse.ArgumentParser(description="QA Page Tester & Subfolder HTTP Server (kuzlesprom)")
    parser.add_argument("--serve", action="store_true", help="Запустить HTTP-сервер для / и /kuzlesprom/")
    parser.add_argument("--port", type=int, default=8765, help="Порт сервера (по умолчанию 8765)")
    parser.add_argument("--http-check", action="store_true", help="Проверить HTTP 200 всех страниц и ресурсов")
    parser.add_argument("--dump-audit-js", action="store_true", help="Вывести JS-скрипт аудита DOM")
    args = parser.parse_args()

    if args.dump_audit_js:
        print(BROWSER_AUDIT_JS)
        return 0
    if args.http_check:
        return run_http_check()
    if args.serve:
        server, port = start_server(args.port)
        print(f"Serving kuzlesprom dist/ at http://127.0.0.1:{port}/ and http://127.0.0.1:{port}{SUBFOLDER_PREFIX}/index.html")
        try:
            threading.Event().wait()
        except KeyboardInterrupt:
            pass
        finally:
            server.shutdown()
            server.server_close()
        return 0
    return run_http_check()


if __name__ == "__main__":
    sys.exit(main())
