#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Браузерные UI-тесты kuzlesprom.ru (ООО «Леспромхоз „Кузнецкий“»).

Проверяет в настоящем браузере (Edge / Chrome / Chromium в headless-режиме):
  * мобильное меню «три бревна»: точка переключения 680/681 px, открытие, закрытие по клику
    вне панели (мышь и касание), крестиком, Esc, по ссылке, при расширении окна, фокус,
    ловушка Tab, блокировка прокрутки, мягкое свечение кнопки и prefers-reduced-motion;
  * круглую кнопку «Наверх»: плавное появление и исчезновение, положение справа внизу,
    плавная прокрутка к началу, клавиатура, светлая и тёмная темы, cookie-баннер, печать;
  * вёрстку без выхода элементов за рамки на 12 страницах при ширине от 320 px до 2560 px,
    многоточие в однострочных элементах, отсутствие ошибок JavaScript.

Только стандартная библиотека Python 3: браузер управляется по Chrome DevTools Protocol
через встроенный минимальный WebSocket-клиент.

Запуск:
  python -B tools/browser_ui_test.py                    # все тесты
  python -B tools/browser_ui_test.py --quick            # без полного аудита вёрстки
  python -B tools/browser_ui_test.py --shots DIR        # плюс скриншоты для обзора
  python -B tools/browser_ui_test.py -k drawer          # только тесты с «drawer» в имени
  python -B tools/browser_ui_test.py --require-browser  # без браузера — ошибка (для CI)
Путь к браузеру можно задать переменной окружения KLPX_BROWSER.
"""

from __future__ import annotations

import argparse
import base64
import collections
import json
import os
import platform
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
import traceback
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import qa_page_tester as QA  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
PAGES = list(QA.PAGES)
NAV_PAGES = [
    "index.html", "doska-brus.html", "tara-pallety.html", "mebel-stolyarka.html",
    "kruglyak-fankryazh.html", "export-sng.html", "calculator.html",
    "o-predpriyatii.html", "kontakty.html",
]
MOBILE_MAX = 680
MOBILE_WIDTHS = [320, 360, 375, 390, 412, 480, 600, 680]
TABLET_WIDTHS = [681, 768, 1024]
DESKTOP_SIZES = [(1280, 800), (1366, 768), (1920, 1080), (2560, 1440)]
CONSENT_VALUE = json.dumps({
    "version": "consent-v1.3-2026-12-5819000034", "technical": True, "analytics": False,
    "timestamp": "2026-12-24T00:00:00.000Z",
})


# ==============================================================================
# Минимальный WebSocket-клиент (RFC 6455, только то, что нужно для CDP)
# ==============================================================================
class WebSocket:
    def __init__(self, url: str, timeout: float = 30.0) -> None:
        u = urllib.parse.urlparse(url)
        self.sock = socket.create_connection((u.hostname, u.port), timeout=timeout)
        self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        key = base64.b64encode(os.urandom(16)).decode("ascii")
        request = (
            f"GET {u.path or '/'} HTTP/1.1\r\nHost: {u.hostname}:{u.port}\r\n"
            "Upgrade: websocket\r\nConnection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n"
        )
        self.sock.sendall(request.encode("ascii"))
        raw = b""
        while b"\r\n\r\n" not in raw:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise ConnectionError("WebSocket: соединение закрыто во время рукопожатия")
            raw += chunk
        head, _, rest = raw.partition(b"\r\n\r\n")
        status = head.split(b"\r\n", 1)[0]
        if b" 101 " not in status + b" ":
            raise ConnectionError(f"WebSocket: неожиданный ответ {status!r}")
        self.buf = bytearray(rest)
        self.fragments: list[bytes] = []

    def _send_frame(self, opcode: int, payload: bytes) -> None:
        header = bytearray([0x80 | opcode])
        n = len(payload)
        if n < 126:
            header.append(0x80 | n)
        elif n < 65536:
            header.append(0x80 | 126)
            header += struct.pack(">H", n)
        else:
            header.append(0x80 | 127)
            header += struct.pack(">Q", n)
        mask = os.urandom(4)
        header += mask
        if n:
            mask_rep = (mask * (n // 4 + 1))[:n]
            masked = (int.from_bytes(payload, "big") ^ int.from_bytes(mask_rep, "big")).to_bytes(n, "big")
        else:
            masked = b""
        self.sock.sendall(bytes(header) + masked)

    def send_text(self, text: str) -> None:
        self._send_frame(0x1, text.encode("utf-8"))

    def _parse_frame(self):
        buf = self.buf
        if len(buf) < 2:
            return None
        b1, b2 = buf[0], buf[1]
        n = b2 & 0x7F
        pos = 2
        if n == 126:
            if len(buf) < 4:
                return None
            n = struct.unpack_from(">H", buf, 2)[0]
            pos = 4
        elif n == 127:
            if len(buf) < 10:
                return None
            n = struct.unpack_from(">Q", buf, 2)[0]
            pos = 10
        mask = None
        if b2 & 0x80:
            if len(buf) < pos + 4:
                return None
            mask = bytes(buf[pos:pos + 4])
            pos += 4
        if len(buf) < pos + n:
            return None
        payload = bytes(buf[pos:pos + n])
        del buf[:pos + n]
        if mask:
            payload = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        return bool(b1 & 0x80), b1 & 0x0F, payload

    def recv_text(self, timeout: float) -> str:
        deadline = time.monotonic() + timeout
        while True:
            frame = self._parse_frame()
            if frame is None:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError("WebSocket: нет данных")
                self.sock.settimeout(remaining)
                try:
                    chunk = self.sock.recv(1 << 20)
                except socket.timeout as exc:
                    raise TimeoutError("WebSocket: нет данных") from exc
                if not chunk:
                    raise ConnectionError("WebSocket: соединение закрыто")
                self.buf += chunk
                continue
            fin, opcode, payload = frame
            if opcode == 0x9:
                self._send_frame(0xA, payload)
                continue
            if opcode == 0xA:
                continue
            if opcode == 0x8:
                raise ConnectionError("WebSocket: браузер закрыл соединение")
            self.fragments.append(payload)
            if fin:
                data = b"".join(self.fragments)
                self.fragments = []
                return data.decode("utf-8")

    def close(self) -> None:
        try:
            self._send_frame(0x8, b"")
        except OSError:
            pass
        try:
            self.sock.close()
        except OSError:
            pass


# ==============================================================================
# Chrome DevTools Protocol
# ==============================================================================
KEEP_EVENTS = {
    "Page.loadEventFired", "Runtime.exceptionThrown", "Runtime.consoleAPICalled", "Log.entryAdded",
}


class CDPError(RuntimeError):
    pass


class CDP:
    def __init__(self, ws: WebSocket) -> None:
        self.ws = ws
        self.next_id = 0
        self.events: collections.deque = collections.deque()

    def _store(self, msg: dict) -> None:
        if msg.get("method") in KEEP_EVENTS:
            self.events.append(msg)

    def call(self, method: str, params: dict | None = None, session: str | None = None, timeout: float = 30.0) -> dict:
        self.next_id += 1
        mid = self.next_id
        msg = {"id": mid, "method": method, "params": params or {}}
        if session:
            msg["sessionId"] = session
        self.ws.send_text(json.dumps(msg))
        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise CDPError(f"{method}: нет ответа за {timeout} с")
            data = json.loads(self.ws.recv_text(remaining))
            if data.get("id") == mid:
                if "error" in data:
                    raise CDPError(f"{method}: {data['error']}")
                return data.get("result", {})
            self._store(data)

    def pump(self, seconds: float) -> None:
        deadline = time.monotonic() + seconds
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return
            try:
                self._store(json.loads(self.ws.recv_text(remaining)))
            except TimeoutError:
                return

    def wait_event(self, method: str, session: str, timeout: float = 20.0) -> dict:
        deadline = time.monotonic() + timeout
        while True:
            for ev in list(self.events):
                if ev.get("method") == method and ev.get("sessionId") == session:
                    self.events.remove(ev)
                    return ev
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise CDPError(f"не дождались события {method}")
            try:
                self._store(json.loads(self.ws.recv_text(remaining)))
            except TimeoutError:
                pass

    def take_events(self, session: str) -> list[dict]:
        mine = [ev for ev in self.events if ev.get("sessionId") == session]
        for ev in mine:
            self.events.remove(ev)
        return mine


# ==============================================================================
# Запуск браузера
# ==============================================================================
def find_browser() -> str | None:
    env = os.environ.get("KLPX_BROWSER")
    if env:
        return env if Path(env).exists() or shutil.which(env) else None
    system = platform.system()
    candidates: list[str] = []
    if system == "Windows":
        pf = [os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
              os.environ.get("ProgramFiles", r"C:\Program Files"),
              os.environ.get("LOCALAPPDATA", "")]
        for base in pf:
            if not base:
                continue
            candidates += [
                str(Path(base) / "Microsoft" / "Edge" / "Application" / "msedge.exe"),
                str(Path(base) / "Google" / "Chrome" / "Application" / "chrome.exe"),
                str(Path(base) / "Chromium" / "Application" / "chrome.exe"),
            ]
    elif system == "Darwin":
        candidates += [
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
            "/Applications/Chromium.app/Contents/MacOS/Chromium",
        ]
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge", "msedge", "chrome"):
        found = shutil.which(name)
        if found:
            candidates.append(found)
    for c in candidates:
        if c and Path(c).exists():
            return c
    return None


class Browser:
    def __init__(self, exe: str, extra_args: list[str] | None = None) -> None:
        self.profile = tempfile.mkdtemp(prefix="klpx-ui-test-")
        args = [
            exe, "--headless=new", "--remote-debugging-port=0", f"--user-data-dir={self.profile}",
            "--no-first-run", "--no-default-browser-check", "--disable-gpu", "--hide-scrollbars",
            "--mute-audio", "--disable-extensions", "--disable-background-networking",
            "--disable-component-update", "--disable-sync", "--disable-default-apps",
            "--disable-features=Translate,MediaRouter,OptimizationHints",
            "--allow-file-access-from-files", "--force-color-profile=srgb",
        ]
        if extra_args:
            args.extend(extra_args)
        args.append("about:blank")
        if platform.system() == "Linux":
            args.insert(1, "--no-sandbox")
        self.proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        port_file = Path(self.profile) / "DevToolsActivePort"
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            if port_file.exists():
                lines = port_file.read_text(encoding="utf-8").split()
                if len(lines) >= 2:
                    break
            if self.proc.poll() is not None:
                raise RuntimeError(f"браузер завершился сразу после запуска (код {self.proc.returncode})")
            time.sleep(0.1)
        else:
            self.close()
            raise RuntimeError("браузер не открыл порт DevTools за 30 с")
        port, path = lines[0], lines[1]
        self.cdp = CDP(WebSocket(f"ws://127.0.0.1:{port}{path}"))
        self.version = self.cdp.call("Browser.getVersion").get("product", "?")

    def close(self) -> None:
        try:
            if hasattr(self, "cdp"):
                try:
                    self.cdp.call("Browser.close", timeout=5)
                except Exception:  # noqa: BLE001
                    pass
                self.cdp.ws.close()
        finally:
            try:
                self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=5)
            for _ in range(20):
                shutil.rmtree(self.profile, ignore_errors=True)
                if not Path(self.profile).exists():
                    break
                time.sleep(0.25)


# ==============================================================================
# Вкладка с эмуляцией устройства
# ==============================================================================
class JSError(AssertionError):
    pass


class Page:
    def __init__(self, browser: Browser, width: int, height: int, *, mobile: bool | None = None,
                 dsf: float = 1, theme: str = "light", reduced_motion: bool = False,
                 consent: bool = True) -> None:
        self.cdp = browser.cdp
        self.width, self.height = width, height
        self.mobile = width <= 1024 if mobile is None else mobile
        self.ctx = self.cdp.call("Target.createBrowserContext", {"disposeOnDetach": True})["browserContextId"]
        target = self.cdp.call("Target.createTarget", {"url": "about:blank", "browserContextId": self.ctx})["targetId"]
        self.target = target
        self.s = self.cdp.call("Target.attachToTarget", {"targetId": target, "flatten": True})["sessionId"]
        for domain in ("Page", "Runtime", "Log"):
            self.call(f"{domain}.enable")
        self.set_viewport(width, height, dsf=dsf)
        self.call("Emulation.setTouchEmulationEnabled", {"enabled": self.mobile, "maxTouchPoints": 5 if self.mobile else 1})
        self.set_media(theme=theme, reduced_motion=reduced_motion)
        init = [f"localStorage.setItem('klpx_theme', {json.dumps(theme)});"]
        if consent:
            init.append(f"localStorage.setItem('klpx_cookie_consent_v1', {json.dumps(CONSENT_VALUE)});")
        else:
            init.append("localStorage.removeItem('klpx_cookie_consent_v1');")
        src = "try{if(!sessionStorage.getItem('klpx_ui_init')){" + "".join(init) + "sessionStorage.setItem('klpx_ui_init','1');}}catch(e){}"
        self.call("Page.addScriptToEvaluateOnNewDocument", {"source": src})
        self.errors: list[str] = []

    # --- служебное ---
    def call(self, method: str, params: dict | None = None, timeout: float = 30.0) -> dict:
        return self.cdp.call(method, params, session=self.s, timeout=timeout)

    def set_viewport(self, width: int, height: int, dsf: float = 1) -> None:
        self.width, self.height = width, height
        self.call("Emulation.setDeviceMetricsOverride", {
            "width": width, "height": height, "deviceScaleFactor": dsf, "mobile": self.mobile,
            "screenWidth": width, "screenHeight": height,
        })

    def set_media(self, theme: str = "light", reduced_motion: bool = False, media: str = "") -> None:
        self.call("Emulation.setEmulatedMedia", {"media": media, "features": [
            {"name": "prefers-color-scheme", "value": theme},
            {"name": "prefers-reduced-motion", "value": "reduce" if reduced_motion else "no-preference"},
        ]})

    def _collect_errors(self) -> None:
        for ev in self.cdp.take_events(self.s):
            m, p = ev["method"], ev.get("params", {})
            if m == "Runtime.exceptionThrown":
                d = p.get("exceptionDetails", {})
                desc = (d.get("exception") or {}).get("description") or d.get("text", "")
                self.errors.append(f"JS exception: {desc[:300]}")
            elif m == "Runtime.consoleAPICalled" and p.get("type") == "error":
                args = " ".join(str(a.get("value", a.get("description", ""))) for a in p.get("args", []))
                self.errors.append(f"console.error: {args[:300]}")
            elif m == "Log.entryAdded":
                e = p.get("entry", {})
                if e.get("level") == "error":
                    self.errors.append(f"log error: {e.get('text', '')[:200]} {e.get('url', '')}")

    def assert_no_errors(self) -> None:
        self.cdp.pump(0.02)
        self._collect_errors()
        if self.errors:
            errs, self.errors = self.errors, []
            raise JSError("ошибки в консоли браузера:\n    " + "\n    ".join(errs))

    def close(self) -> None:
        try:
            self.cdp.call("Target.closeTarget", {"targetId": self.target}, timeout=10)
        except Exception:  # noqa: BLE001
            pass
        try:
            self.cdp.call("Target.disposeBrowserContext", {"browserContextId": self.ctx}, timeout=10)
        except Exception:  # noqa: BLE001
            pass
        self.cdp.take_events(self.s)

    # --- навигация и JS ---
    def goto(self, url: str, settle: float = 0.05) -> None:
        self._collect_errors()
        for ev in [e for e in self.cdp.events if e.get("sessionId") == self.s and e["method"] == "Page.loadEventFired"]:
            self.cdp.events.remove(ev)
        res = self.call("Page.navigate", {"url": url})
        if res.get("errorText"):
            raise AssertionError(f"не открылась страница {url}: {res['errorText']}")
        self.cdp.wait_event("Page.loadEventFired", self.s, timeout=30)
        self.eval("document.fonts ? document.fonts.ready.then(() => true) : true", await_promise=True)
        self.eval("new Promise(r => requestAnimationFrame(() => requestAnimationFrame(() => r(true))))", await_promise=True)
        if settle:
            self.sleep(settle)

    def eval(self, expr: str, await_promise: bool = False):
        r = self.call("Runtime.evaluate", {
            "expression": expr, "returnByValue": True, "awaitPromise": await_promise, "userGesture": True,
        })
        if "exceptionDetails" in r:
            d = r["exceptionDetails"]
            desc = (d.get("exception") or {}).get("description") or d.get("text")
            raise AssertionError(f"ошибка выполнения JS в тесте: {desc}\n    выражение: {expr[:200]}")
        return r.get("result", {}).get("value")

    def sleep(self, seconds: float) -> None:
        self.cdp.pump(seconds)

    def wait_for(self, expr: str, timeout: float = 3.0, message: str = "") -> object:
        deadline = time.monotonic() + timeout
        last = None
        while time.monotonic() < deadline:
            last = self.eval(expr)
            if last:
                return last
            self.sleep(0.04)
        raise AssertionError(f"{message or 'условие не выполнилось'} (за {timeout} с): {expr[:160]} -> {last!r}")

    # --- ввод ---
    def click(self, x: float, y: float) -> None:
        self.call("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x, "y": y, "button": "none"})
        self.call("Input.dispatchMouseEvent", {"type": "mousePressed", "x": x, "y": y, "button": "left", "clickCount": 1, "buttons": 1})
        self.call("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": x, "y": y, "button": "left", "clickCount": 1})

    def hover(self, x: float, y: float) -> None:
        self.call("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x, "y": y, "button": "none"})

    def tap(self, x: float, y: float) -> None:
        # Настоящая последовательность касания: браузер сам распознаёт tap и порождает click
        # (Input.synthesizeTapGesture в headless-режиме click не порождает).
        self.call("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": x, "y": y, "radiusX": 4, "radiusY": 4, "force": 1}]})
        self.call("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})

    def wheel(self, x: float, y: float, dy: float) -> None:
        self.call("Input.dispatchMouseEvent", {"type": "mouseWheel", "x": x, "y": y, "deltaX": 0, "deltaY": dy, "button": "none"})

    def swipe(self, x: float, y0: float, y1: float, steps: int = 12) -> None:
        """Свайп пальцем по вертикали (y0 -> y1); вверх прокручивает страницу вниз."""
        pt = lambda yy: [{"x": x, "y": yy, "radiusX": 4, "radiusY": 4, "force": 1, "id": 1}]  # noqa: E731
        self.call("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": pt(y0)})
        for i in range(1, steps + 1):
            self.call("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": pt(y0 + (y1 - y0) * i / steps)})
            self.sleep(0.016)
        self.call("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})

    def swipe_path(self, points: list[tuple[float, float]], duration_ms: int = 200) -> None:
        """Свайп пальцем по произвольной ломаной траектории с заданной общей длительностью."""
        if len(points) < 2:
            raise ValueError("swipe_path требует минимум 2 точки")
        pt = lambda xx, yy: [{"x": xx, "y": yy, "radiusX": 4, "radiusY": 4, "force": 1, "id": 1}]  # noqa: E731
        step_s = max(0.008, (duration_ms / 1000.0) / (len(points) - 1))
        self.call("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": pt(*points[0])})
        for xx, yy in points[1:]:
            self.sleep(step_s)
            self.call("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": pt(xx, yy)})
        self.call("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})

    def swipe_xy(self, x0: float, y0: float, x1: float, y1: float, steps: int = 12, duration_ms: int = 200) -> None:
        """Прямой свайп пальцем из (x0, y0) в (x1, y1)."""
        pts = [(x0 + (x1 - x0) * i / steps, y0 + (y1 - y0) * i / steps) for i in range(steps + 1)]
        self.swipe_path(pts, duration_ms=duration_ms)

    KEYS = {"Escape": ("Escape", 27, ""), "Tab": ("Tab", 9, ""), "Enter": ("Enter", 13, "\r"), "Space": (" ", 32, " ")}

    def key(self, name: str, shift: bool = False) -> None:
        key, vk, text = self.KEYS[name]
        code = "Space" if name == "Space" else name
        base = {"key": key, "code": code, "windowsVirtualKeyCode": vk, "nativeVirtualKeyCode": vk, "modifiers": 8 if shift else 0}
        down = dict(base, type="keyDown")
        if text:
            down["text"] = text
        self.call("Input.dispatchKeyEvent", down)
        self.call("Input.dispatchKeyEvent", dict(base, type="keyUp"))

    def center(self, selector: str) -> tuple[float, float]:
        r = self.rect(selector)
        if not r:
            raise AssertionError(f"нет элемента {selector}")
        return r["x"] + r["width"] / 2, r["y"] + r["height"] / 2

    def rect(self, selector: str) -> dict | None:
        return self.eval(
            f"(() => {{ const el = document.querySelector({json.dumps(selector)}); if (!el) return null;"
            " const r = el.getBoundingClientRect(); return {x: r.x, y: r.y, width: r.width, height: r.height,"
            " left: r.left, top: r.top, right: r.right, bottom: r.bottom}; })()"
        )

    def style(self, selector: str, prop: str):
        return self.eval(
            f"(() => {{ const el = document.querySelector({json.dumps(selector)}); return el ? getComputedStyle(el)"
            f".getPropertyValue({json.dumps(prop)}) : null; }})()"
        )

    def scroll_to(self, y: float) -> None:
        self.eval(f"(window.scrollTo({{top: {y}, left: 0, behavior: 'instant'}}), true)")
        self.eval("new Promise(r => requestAnimationFrame(() => requestAnimationFrame(() => r(true))))", await_promise=True)

    def screenshot(self, path: Path, full_page: bool = False, clip: dict | None = None) -> None:
        params: dict = {"format": "png", "captureBeyondViewport": full_page}
        if full_page:
            m = self.call("Page.getLayoutMetrics")
            size = m.get("cssContentSize") or m.get("contentSize")
            params["clip"] = {"x": 0, "y": 0, "width": self.width, "height": min(size["height"], 16000), "scale": 1}
        elif clip:
            params["clip"] = clip
        data = self.call("Page.captureScreenshot", params, timeout=60)["data"]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(base64.b64decode(data))


# ==============================================================================
# JS-аудиты
# ==============================================================================
DESCRIBE_JS = r"""
const describe = (el) => {
  let s = el.tagName.toLowerCase();
  if (el.id) s += '#' + el.id;
  if (el.classList && el.classList.length) s += '.' + Array.from(el.classList).slice(0, 3).join('.');
  const p = el.parentElement;
  if (p) {
    let ps = p.tagName.toLowerCase();
    if (p.id) ps += '#' + p.id;
    if (p.classList && p.classList.length) ps += '.' + Array.from(p.classList).slice(0, 2).join('.');
    s = ps + ' > ' + s;
  }
  const t = (el.innerText || el.value || '').trim().replace(/\s+/g, ' ').slice(0, 40);
  return t ? `${s} «${t}»` : s;
};
"""

# Элементы за рамкой экрана и содержимое, вылезающее из своего блока.
OVERFLOW_AUDIT_JS = "(() => {" + DESCRIBE_JS + r"""
  const de = document.documentElement;
  const cw = de.clientWidth;
  const out = [];
  const nav = document.getElementById('klpx-main-nav');
  const navOffCanvas = nav && getComputedStyle(nav).visibility === 'hidden';
  // Таблицы прокручиваются внутри .table-wrap — их ширину проверяет innerWidth/scrollWidth страницы
  const ignore = '.table-wrap > table, .table-wrap > table *, .hp-trap, .skip-link, .klpx-to-top, .klpx-nav-backdrop, [hidden]';
  for (const el of document.body.querySelectorAll('*')) {
    if (el.closest(ignore)) continue;
    if (navOffCanvas && nav.contains(el)) continue;
    const tag = el.tagName.toLowerCase();
    if (tag === 'script' || tag === 'style' || tag === 'br' || tag === 'option') continue;
    if (el.closest('svg') && tag !== 'svg') continue;
    const cs = getComputedStyle(el);
    if (cs.display === 'none' || cs.visibility === 'hidden' || cs.display === 'contents') continue;
    const r = el.getBoundingClientRect();
    if (r.width === 0 && r.height === 0) continue;
    if (r.right > cw + 0.5 || r.left < -0.5) {
      // Видимая часть обрезана предком с overflow: hidden/clip/auto, который сам помещается на экране
      let clipped = false;
      for (let a = el.parentElement; a && a !== document.body; a = a.parentElement) {
        const acs = getComputedStyle(a);
        if (acs.overflowX !== 'visible') {
          const ar = a.getBoundingClientRect();
          if (ar.right <= cw + 0.5 && ar.left >= -0.5) clipped = true;
          break;
        }
      }
      if (!clipped) out.push({kind: 'за краем экрана', el: describe(el), left: +r.left.toFixed(1), right: +r.right.toFixed(1), cw});
    }
    const ox = cs.overflowX;
    if ((ox === 'visible') && cs.display !== 'inline' && el.clientWidth > 0 &&
        el.scrollWidth > el.clientWidth + 1 && tag !== 'svg' && tag !== 'img') {
      out.push({kind: 'содержимое шире блока', el: describe(el), scrollWidth: el.scrollWidth, clientWidth: el.clientWidth});
    }
  }
  return {cw, sw: de.scrollWidth, bodySw: document.body.scrollWidth, offenders: out.slice(0, 25), total: out.length};
})()
"""

# Однострочные элементы, которые на телефоне должны сокращаться многоточием.
ELLIPSIS_SELECTORS = [
    "select", ".vat-btn", ".klpx-brand-title", ".klpx-brand-sub", ".header-phone-caption",
    ".truck-badge-text", ".truck-badge-title", ".klpx-topstrip-meta > a", ".klpx-topstrip-meta > span",
    ".breadcrumbs li:not(:first-child)", ".klpx-nav-link", ".klpx-nav-title",
]
ELLIPSIS_AUDIT_JS = "((sels) => {" + DESCRIBE_JS + r"""
  const issues = [];
  let checked = 0, truncated = [];
  for (const sel of sels) {
    for (const el of document.querySelectorAll(sel)) {
      if (el.closest('[hidden]')) continue;
      const cs = getComputedStyle(el);
      if (cs.display === 'none') continue;
      checked++;
      if (cs.textOverflow !== 'ellipsis') issues.push(`${describe(el)}: text-overflow=${cs.textOverflow}`);
      if (!['hidden', 'clip'].includes(cs.overflowX)) issues.push(`${describe(el)}: overflow-x=${cs.overflowX}`);
      if (!/nowrap|pre/.test(cs.whiteSpace) && !(cs.textWrapMode === 'nowrap')) issues.push(`${describe(el)}: white-space=${cs.whiteSpace}`);
      if (el.tagName !== 'SELECT' && el.scrollWidth > el.clientWidth + 1) truncated.push(describe(el));
    }
  }
  return {checked, issues, truncated};
})
"""


# ==============================================================================
# Мини-фреймворк тестов
# ==============================================================================
TESTS: list[tuple[str, object, bool]] = []


def test(name: str, slow: bool = False):
    def deco(fn):
        TESTS.append((name, fn, slow))
        return fn
    return deco


def check(cond, message: str) -> None:
    if not cond:
        raise AssertionError(message)


def approx(a: float, b: float, tol: float = 1.5) -> bool:
    return a is not None and b is not None and abs(float(a) - float(b)) <= tol


class Runner:
    def __init__(self, browser: Browser, base: str, sub_base: str, shots: Path | None) -> None:
        self.browser = browser
        self.base = base
        self.sub_base = sub_base
        self.shots = shots
        self.assertions = 0

    def url(self, page: str, sub: bool = False) -> str:
        return f"{self.sub_base if sub else self.base}/{page}"

    def page(self, width: int, height: int, **kw) -> Page:
        return Page(self.browser, width, height, **kw)

    def shot(self, page: Page, name: str, **kw) -> None:
        if self.shots:
            page.screenshot(self.shots / f"{name}.png", **kw)

    def ok(self, cond, message: str) -> None:
        self.assertions += 1
        check(cond, message)


# --- состояние меню и кнопки ---
NAV_STATE_JS = r"""
(() => {
  const nav = document.getElementById('klpx-main-nav');
  const burger = document.querySelector('.js-nav-toggle');
  const bd = document.querySelector('.klpx-nav-backdrop');
  const r = nav.getBoundingClientRect();
  const cs = getComputedStyle(nav);
  const a = document.activeElement;
  return {
    open: document.documentElement.classList.contains('is-nav-open'),
    expanded: burger.getAttribute('aria-expanded'),
    label: burger.getAttribute('aria-label'),
    navVisibility: cs.visibility, navPosition: cs.position, navLeft: r.left, navRight: r.right,
    navWidth: r.width, navTop: r.top, navHeight: r.height,
    backdropOpacity: bd ? +getComputedStyle(bd).opacity : null,
    backdropVisibility: bd ? getComputedStyle(bd).visibility : null,
    htmlOverflow: getComputedStyle(document.documentElement).overflowY,
    focusInNav: nav.contains(a), focusIsBurger: a === burger,
    activeText: a ? (a.textContent.trim() || a.getAttribute('aria-label') || a.tagName).replace(/\s+/g, ' ').trim() : null,
    cw: document.documentElement.clientWidth, ih: window.innerHeight, iw: window.innerWidth, scrollY: window.scrollY,
  };
})()
"""

TOTOP_STATE_JS = r"""
(() => {
  const b = document.querySelector('.js-to-top');
  const cs = getComputedStyle(b);
  const r = b.getBoundingClientRect();
  const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
  return {
    visibleClass: b.classList.contains('is-visible'), opacity: +cs.opacity, visibility: cs.visibility,
    pointer: cs.pointerEvents, ariaHidden: b.getAttribute('aria-hidden'), tabIndex: b.tabIndex,
    left: r.left, right: r.right, top: r.top, bottom: r.bottom, width: r.width, height: r.height,
    radius: cs.borderTopLeftRadius, bg: cs.backgroundColor, color: cs.color, zIndex: cs.zIndex,
    position: cs.position, hitIsButton: !!(hit && b.contains(hit)),
    cw: document.documentElement.clientWidth, ih: window.innerHeight, scrollY: window.scrollY,
    maxScroll: document.documentElement.scrollHeight - window.innerHeight,
  };
})()
"""


def open_menu(r: Runner, p: Page, how: str = "click") -> dict:
    if how == "js":
        p.eval("document.querySelector('.js-nav-toggle').click(), true")
    else:
        x, y = p.center(".js-nav-toggle")
        r.ok(0 < y < p.height, f"бургер вне экрана (y={y})")
        if how == "tap":
            p.tap(x, y)
        else:
            p.click(x, y)
    p.wait_for("document.documentElement.classList.contains('is-nav-open')", 2, "меню не открылось")
    p.sleep(0.4)
    return p.eval(NAV_STATE_JS)


def assert_closed(r: Runner, p: Page, why: str) -> dict:
    p.wait_for("!document.documentElement.classList.contains('is-nav-open')", 2, f"меню не закрылось ({why})")
    p.sleep(0.4)
    st = p.eval(NAV_STATE_JS)
    r.ok(st["expanded"] == "false", f"{why}: aria-expanded={st['expanded']}")
    r.ok(st["navVisibility"] == "hidden", f"{why}: панель после закрытия visibility={st['navVisibility']}")
    r.ok(st["navLeft"] >= st["cw"] - 1, f"{why}: панель не уехала за правый край (left={st['navLeft']})")
    r.ok(st["backdropVisibility"] == "hidden" and st["backdropOpacity"] == 0, f"{why}: подложка осталась видимой")
    r.ok(st["htmlOverflow"] != "hidden", f"{why}: прокрутка страницы осталась заблокированной")
    r.ok(st["label"] == "Открыть меню разделов", f"{why}: aria-label={st['label']}")
    return st


# ==============================================================================
# Тесты: разметка и точка переключения
# ==============================================================================
@test("breakpoint: бургер только до 680 px, на 681 px и шире — обычное меню")
def t_breakpoint(r: Runner) -> None:
    sizes = [(w, 800) for w in (320, 360, 390, 412, 600, 680, 681, 768, 1024)] + DESKTOP_SIZES
    p = r.page(390, 800)
    try:
        for w, h in sizes:
            p.mobile = w <= 1024
            p.set_viewport(w, h)
            p.goto(r.url("tara-pallety.html"))
            st = p.eval(r"""
              (() => {
                const b = document.querySelector('.js-nav-toggle'), nav = document.getElementById('klpx-main-nav');
                const layer = document.querySelector('.klpx-nav-layer');
                const head = document.querySelector('.klpx-nav-head'), bd = document.querySelector('.klpx-nav-backdrop');
                const br = b.getBoundingClientRect(), nr = nav.getBoundingClientRect();
                const links = Array.from(nav.querySelectorAll('.klpx-nav-link'));
                const visibleLinks = links.filter(a => { const r = a.getBoundingClientRect(); return r.width > 0 &&
                  r.right <= document.documentElement.clientWidth + 0.5 && getComputedStyle(a).visibility === 'visible'; });
                return {burger: getComputedStyle(b).display, bw: br.width, bh: br.height,
                  head: getComputedStyle(head).display, backdrop: getComputedStyle(bd).display,
                  navPos: getComputedStyle(nav).position, navVis: getComputedStyle(nav).visibility,
                  layerPos: getComputedStyle(layer).position, layerOverflow: getComputedStyle(layer).overflowX,
                  layerDisplay: getComputedStyle(layer).display, iw: innerWidth, cw: document.documentElement.clientWidth,
                  sw: document.documentElement.scrollWidth,
                  visibleLinks: visibleLinks.length, total: links.length, navTop: nr.top, navH: nr.height};
              })()""")
            r.ok(st["total"] == 9, f"{w}px: в меню {st['total']} ссылок вместо 9")
            # Регрессия: спрятанная за краем панель не должна расширять страницу (было 859 px при 390)
            r.ok(st["iw"] == st["cw"] == w and st["sw"] <= w, f"{w}px: страница шире экрана (innerWidth={st['iw']}, scrollWidth={st['sw']})")
            if w <= MOBILE_MAX:
                r.ok(st["burger"] != "none", f"{w}px: бургер скрыт")
                r.ok(approx(st["bw"], 44, 0.6) and approx(st["bh"], 44, 0.6), f"{w}px: бургер {st['bw']}×{st['bh']}, нужен 44×44")
                r.ok(st["navPos"] == "absolute" and st["navVis"] == "hidden", f"{w}px: меню не спрятано в панель ({st['navPos']}, {st['navVis']})")
                r.ok(st["layerPos"] == "fixed" and st["layerOverflow"] in ("hidden", "clip"), f"{w}px: слой меню не обрезает панель ({st['layerPos']}, {st['layerOverflow']})")
                r.ok(st["visibleLinks"] == 0, f"{w}px: в закрытом состоянии видно {st['visibleLinks']} ссылок меню")
                r.ok(st["head"] == "flex", f"{w}px: шапка панели display={st['head']}")
            else:
                r.ok(st["burger"] == "none", f"{w}px: бургер виден на широком экране")
                r.ok(st["head"] == "none" and st["backdrop"] == "none", f"{w}px: шапка панели или подложка видны")
                r.ok(st["navPos"] == "static" and st["navVis"] == "visible", f"{w}px: обычное меню сломано ({st['navPos']}, {st['navVis']})")
                r.ok(st["layerDisplay"] == "contents", f"{w}px: слой меню влияет на вёрстку ({st['layerDisplay']})")
                r.ok(st["visibleLinks"] == 9, f"{w}px: видно {st['visibleLinks']} из 9 ссылок меню")
            p.assert_no_errors()
    finally:
        p.close()


@test("header: логотип и бургер в одной строке, бургер у правого края, ничего не налезает")
def t_header_row(r: Runner) -> None:
    p = r.page(320, 800)
    try:
        for w in MOBILE_WIDTHS:
            p.set_viewport(w, 800)
            for page in ("index.html", "tara-pallety.html", "privacy.html"):
                p.goto(r.url(page))
                st = p.eval(r"""
                  (() => {
                    const b = document.querySelector('.js-nav-toggle').getBoundingClientRect();
                    const brand = document.querySelector('.klpx-brand-link').getBoundingClientRect();
                    const c = document.querySelector('.klpx-header-inner');
                    const pad = parseFloat(getComputedStyle(c).paddingRight);
                    const cr = c.getBoundingClientRect();
                    const phone = document.querySelector('.header-phone').getBoundingClientRect();
                    return {b: {l: b.left, r: b.right, t: b.top, bt: b.bottom}, brand: {l: brand.left, r: brand.right, t: brand.top, bt: brand.bottom},
                      innerRight: cr.right - pad, phoneTop: phone.top, cw: document.documentElement.clientWidth};
                  })()""")
                b, brand = st["b"], st["brand"]
                r.ok(approx(b["r"], st["innerRight"], 1), f"{w}px {page}: бургер не у правого края (right={b['r']:.1f}, край={st['innerRight']:.1f})")
                r.ok(brand["r"] <= b["l"] - 4, f"{w}px {page}: логотип налезает на бургер ({brand['r']:.1f} > {b['l']:.1f})")
                brand_mid = (brand["t"] + brand["bt"]) / 2
                r.ok(b["t"] <= brand_mid <= b["bt"] + 6, f"{w}px {page}: бургер не в одной строке с логотипом")
                r.ok(st["phoneTop"] >= max(b["bt"], brand["bt"]) - 1, f"{w}px {page}: телефон не перенесён под логотип")
                r.ok(brand["l"] >= 0, f"{w}px {page}: логотип за левым краем")
        p.assert_no_errors()
    finally:
        p.close()


@test("topstrip: строка «Кузнецк, Дворики, Ясная Поляна» убрана на всех страницах и ширинах")
def t_topstrip(r: Runner) -> None:
    p = r.page(390, 800)
    try:
        for w, h in [(390, 800), (1920, 1080)]:
            p.mobile = w <= 1024
            p.set_viewport(w, h)
            for page in PAGES:
                p.goto(r.url(page), settle=0)
                txt = p.eval("document.querySelector('.klpx-topstrip').innerText")
                r.ok("Ясная Поляна" not in txt and "Дворики" not in txt, f"{w}px {page}: в верхней полосе осталось «{txt}»")
                r.ok("Пензенская область" in txt, f"{w}px {page}: пропала строка региона")
                r.ok(p.eval("!!document.querySelector('.klpx-topstrip .js-theme-toggle')"), f"{page}: нет переключателя темы")
        p.assert_no_errors()
    finally:
        p.close()


# ==============================================================================
# Тесты: выезжающее меню
# ==============================================================================
@test("drawer: открывается бургером, панель справа, все 9 разделов, фокус на текущем")
def t_drawer_open(r: Runner) -> None:
    for w in (320, 390, 412, 680):
        p = r.page(w, 844, dsf=2)
        try:
            p.goto(r.url("tara-pallety.html"))
            st0 = p.eval(NAV_STATE_JS)
            r.ok(not st0["open"] and st0["expanded"] == "false", f"{w}px: меню открыто до нажатия")
            # На 390 px открываем касанием (как на телефоне), на остальных ширинах — мышью
            st = open_menu(r, p, how="tap" if w == 390 else "click")
            r.ok(st["expanded"] == "true", f"{w}px: aria-expanded={st['expanded']}")
            r.ok(st["label"] == "Закрыть меню разделов", f"{w}px: aria-label={st['label']}")
            r.ok(st["navVisibility"] == "visible", f"{w}px: панель visibility={st['navVisibility']}")
            r.ok(approx(st["navRight"], st["cw"], 1), f"{w}px: панель не прижата к правому краю ({st['navRight']})")
            r.ok(175 <= st["navWidth"] <= 225, f"{w}px: ширина панели {st['navWidth']:.1f}px не компактная (ожидалось 175–225)")
            fit = p.eval(r"""(() => {
              const nav = document.getElementById('klpx-main-nav');
              const bd = document.querySelector('.klpx-nav-backdrop');
              const title = nav.querySelector('.klpx-nav-title');
              const links = Array.from(nav.querySelectorAll('.klpx-nav-link'));
              const range = document.createRange();
              let maxTextRight = 0, longestLabel = '';
              for (const a of links) {
                range.selectNodeContents(a);
                const tr = range.getBoundingClientRect().right;
                if (tr > maxTextRight) { maxTextRight = tr; longestLabel = a.textContent.replace(/\s+/g, ' ').trim(); }
              }
              const cs = getComputedStyle(links[0]);
              const probe = document.createElement('span');
              probe.style.cssText = `position:absolute;visibility:hidden;white-space:nowrap;font:${cs.font};`;
              probe.textContent = '0';
              document.body.appendChild(probe);
              const chW = probe.getBoundingClientRect().width;
              document.body.removeChild(probe);
              const parseAlpha = (c) => {
                const m = c.match(/rgba?\(([^)]+)\)/);
                if (!m) return 1;
                const parts = m[1].split(',').map(x => parseFloat(x.trim()));
                return parts.length >= 4 ? parts[3] : 1;
              };
              return {
                rightGap: nav.getBoundingClientRect().right - maxTextRight,
                chW, longestLabel,
                titleFits: title.scrollWidth <= title.clientWidth + 1,
                navBg: getComputedStyle(nav).backgroundColor,
                navAlpha: parseAlpha(getComputedStyle(nav).backgroundColor),
                bdAlpha: parseAlpha(getComputedStyle(bd).backgroundColor),
              };
            })()""")
            r.ok(fit["longestLabel"] == "Мебельная заготовка", f"{w}px: самый длинный пункт «{fit['longestLabel']}»")
            r.ok(approx(fit["rightGap"], fit["chW"], 2.0),
                 f"{w}px: отступ справа от «{fit['longestLabel']}» = {fit['rightGap']:.1f}px, ожидался ~1ch ({fit['chW']:.1f}px)")
            r.ok(fit["titleFits"], f"{w}px: заголовок «РАЗДЕЛЫ САЙТА» обрезан")
            r.ok(0.75 < fit["navAlpha"] < 0.95, f"{w}px: панель меню должна быть слегка прозрачной ({fit['navBg']}, alpha={fit['navAlpha']})")
            r.ok(0.40 <= fit["bdAlpha"] <= 0.70, f"{w}px: прозрачность подложки {fit['bdAlpha']} вне диапазона 0.40–0.70")
            r.ok(approx(st["navTop"], 0, 0.5) and approx(st["navHeight"], st["ih"], 1), f"{w}px: панель не на всю высоту")
            r.ok(st["backdropOpacity"] == 1 and st["backdropVisibility"] == "visible", f"{w}px: нет затемнения")
            r.ok(st["htmlOverflow"] == "hidden", f"{w}px: прокрутка страницы под меню не заблокирована")
            r.ok(st["focusInNav"] and st["activeText"] == "Тара и пеллеты", f"{w}px: фокус на «{st['activeText']}», а не на текущем разделе")
            links = p.eval(r"""Array.from(document.querySelectorAll('#klpx-main-nav .klpx-nav-link')).map(a => {
              const r = a.getBoundingClientRect(); const cs = getComputedStyle(a);
              const hit = document.elementFromPoint(r.left + 10, r.top + r.height / 2);
              return {t: a.textContent.replace(/\s+/g, ' ').trim(), h: r.height, l: r.left, r: r.right, b: r.bottom, hit: a.contains(hit),
                fits: a.scrollWidth <= a.clientWidth + 1 || cs.textOverflow === 'ellipsis', active: a.classList.contains('is-active')}; })""")
            r.ok([x["t"] for x in links] == ["Главная", "Доска и брус", "Тара и пеллеты", "Мебельная заготовка", "Круглый лес",
                                            "Экспорт", "Калькулятор", "О предприятии", "Контакты"], f"{w}px: порядок разделов {links}")
            for x in links:
                r.ok(x["h"] >= 44, f"{w}px: пункт «{x['t']}» ниже 44 px ({x['h']:.1f})")
                r.ok(x["r"] <= st["cw"] + 0.5 and x["l"] >= st["navLeft"] - 0.5, f"{w}px: пункт «{x['t']}» за пределами панели")
                r.ok(x["fits"], f"{w}px: пункт «{x['t']}» не помещается и не сокращается")
                if x["b"] <= st["ih"]:
                    r.ok(x["hit"], f"{w}px: пункт «{x['t']}» перекрыт другим элементом")
            r.ok(sum(1 for x in links if x["active"]) == 1, f"{w}px: активных пунктов не один")
            close_btn = p.rect(".klpx-nav-close")
            r.ok(close_btn and close_btn["width"] >= 44 and close_btn["height"] >= 44, f"{w}px: крестик меньше 44 px")
            r.ok(close_btn["right"] <= st["cw"] + 0.5, f"{w}px: крестик за краем экрана")
            if w == 390:
                r.shot(p, "mobile-390-menu-open-light")
            p.assert_no_errors()
        finally:
            p.close()


@test("drawer: клик мышью вне панели закрывает меню и не нажимает то, что под затемнением")
def t_drawer_outside_click(r: Runner) -> None:
    p = r.page(390, 844)
    try:
        p.goto(r.url("tara-pallety.html"))
        open_menu(r, p)
        # Под затемнением в этой точке находится ссылка «Главная» в хлебных крошках
        hit = p.eval("(() => { const el = document.elementFromPoint(30, 330); return el ? el.className : null; })()")
        r.ok(hit and "klpx-nav-backdrop" in hit, f"клик слева попадает не в подложку, а в «{hit}»")
        url_before = p.eval("location.href")
        for (x, y) in [(20, 330), (20, 60), (40, 830)]:
            p.click(x, y)
            assert_closed(r, p, f"клик в ({x},{y})")
            r.ok(p.eval("location.href") == url_before, "клик по затемнению открыл другую страницу")
            open_menu(r, p)
        p.click(20, 400)
        st = assert_closed(r, p, "клик вне панели")
        r.ok(not st["focusInNav"], "после закрытия фокус остался в скрытой панели")
        p.assert_no_errors()
    finally:
        p.close()


@test("drawer: касание (touch) вне панели закрывает меню, касание бургера открывает")
def t_drawer_touch(r: Runner) -> None:
    for theme in ("light", "dark"):
        p = r.page(390, 844, dsf=2, theme=theme)
        try:
            p.goto(r.url("index.html"))
            open_menu(r, p, how="tap")
            if theme == "dark":
                r.shot(p, "mobile-390-menu-open-dark")
            p.tap(30, 500)
            assert_closed(r, p, f"касание вне панели ({theme})")
            p.assert_no_errors()
        finally:
            p.close()


@test("drawer: клик внутри панели (не по ссылке) меню не закрывает")
def t_drawer_inside_click(r: Runner) -> None:
    p = r.page(390, 844)
    try:
        p.goto(r.url("calculator.html"))
        st = open_menu(r, p)
        x, y = p.center(".klpx-nav-title")
        p.click(x, y)
        p.sleep(0.3)
        r.ok(p.eval(NAV_STATE_JS)["open"], "клик по заголовку панели закрыл меню")
        # пустое место под списком
        last = p.rect("#klpx-main-nav .klpx-nav-list li:last-child")
        if last["bottom"] + 40 < st["ih"]:
            p.click(st["navLeft"] + 60, last["bottom"] + 30)
            p.sleep(0.3)
            r.ok(p.eval(NAV_STATE_JS)["open"], "клик по пустому месту панели закрыл меню")
        p.assert_no_errors()
    finally:
        p.close()


@test("drawer: крестик и Esc закрывают меню, фокус возвращается на бургер")
def t_drawer_close_btn_esc(r: Runner) -> None:
    p = r.page(390, 844)
    try:
        p.goto(r.url("kontakty.html"))
        open_menu(r, p)
        x, y = p.center(".klpx-nav-close")
        p.click(x, y)
        st = assert_closed(r, p, "крестик")
        r.ok(st["focusIsBurger"], f"после крестика фокус на «{st['activeText']}», а не на бургере")
        open_menu(r, p)
        p.key("Escape")
        st = assert_closed(r, p, "Esc")
        r.ok(st["focusIsBurger"], f"после Esc фокус на «{st['activeText']}», а не на бургере")
        # Enter и пробел на бургере открывают меню с клавиатуры
        p.key("Enter")
        p.wait_for("document.documentElement.classList.contains('is-nav-open')", 2, "Enter на бургере не открыл меню")
        p.key("Escape")
        assert_closed(r, p, "Esc после Enter")
        p.key("Space")
        p.wait_for("document.documentElement.classList.contains('is-nav-open')", 2, "пробел на бургере не открыл меню")
        p.key("Escape")
        assert_closed(r, p, "Esc после пробела")
        p.assert_no_errors()
    finally:
        p.close()


@test("drawer: Tab и Shift+Tab не выпускают фокус из открытой панели")
def t_drawer_focus_trap(r: Runner) -> None:
    p = r.page(390, 844)
    try:
        p.goto(r.url("index.html"))
        open_menu(r, p)
        total = p.eval("document.querySelectorAll('#klpx-main-nav a[href], #klpx-main-nav button').length")
        r.ok(total == 10, f"в панели {total} фокусируемых элементов вместо 10")
        seen = set()
        for _ in range(total * 2 + 1):
            p.key("Tab")
            st = p.eval(NAV_STATE_JS)
            r.ok(st["focusInNav"], f"Tab вывел фокус из панели на «{st['activeText']}»")
            seen.add(st["activeText"])
        r.ok(len(seen) == total, f"Tab обошёл {len(seen)} из {total} элементов: {sorted(seen)}")
        for _ in range(total + 1):
            p.key("Tab", shift=True)
            st = p.eval(NAV_STATE_JS)
            r.ok(st["focusInNav"], f"Shift+Tab вывел фокус из панели на «{st['activeText']}»")
        p.key("Escape")
        assert_closed(r, p, "Esc после обхода")
        # В закрытом состоянии ссылки скрытой панели недоступны с клавиатуры
        for _ in range(4):
            p.key("Tab")
            st = p.eval(NAV_STATE_JS)
            r.ok(not st["focusInNav"], f"фокус попал в закрытую панель: «{st['activeText']}»")
        p.assert_no_errors()
    finally:
        p.close()


@test("drawer: переход по ссылке закрывает меню, на новой странице оно закрыто")
def t_drawer_link(r: Runner) -> None:
    p = r.page(390, 844)
    try:
        p.goto(r.url("index.html"))
        open_menu(r, p)
        target = p.eval("""(() => { const a = Array.from(document.querySelectorAll('#klpx-main-nav .klpx-nav-link'))
          .find(x => x.textContent.trim() === 'Контакты'); const r = a.getBoundingClientRect();
          return {x: r.left + r.width / 2, y: r.top + r.height / 2}; })()""")
        p.click(target["x"], target["y"])
        p.cdp.wait_event("Page.loadEventFired", p.s, timeout=20)
        p.sleep(0.2)
        r.ok(p.eval("location.pathname").endswith("/kontakty.html"), "ссылка «Контакты» не открыла страницу")
        st = p.eval(NAV_STATE_JS)
        r.ok(not st["open"] and st["navVisibility"] == "hidden", "на новой странице меню открыто")
        active = p.eval("document.querySelector('#klpx-main-nav .klpx-nav-link.is-active').textContent.replace(/\\s+/g, ' ').trim()")
        r.ok(active == "Контакты", f"активный пункт «{active}»")
        # Назад: страница из истории, меню закрыто
        p.eval("history.back(), true")
        p.wait_for("location.pathname.endsWith('/index.html')", 10, "«Назад» не вернул на главную")
        p.sleep(0.5)
        r.ok(not p.eval(NAV_STATE_JS)["open"], "после «Назад» меню открыто")
        p.assert_no_errors()
    finally:
        p.close()


@test("drawer: прокрутка страницы под открытым меню заблокирована, после закрытия работает")
def t_drawer_scroll_lock(r: Runner) -> None:
    p = r.page(390, 844)
    try:
        p.goto(r.url("tara-pallety.html"))
        # Контроль: свайп пальцем при закрытом меню прокручивает страницу
        p.swipe(200, 600, 300)
        p.wait_for("window.scrollY > 100", 3, "свайп не прокручивает страницу даже с закрытым меню")
        p.sleep(0.8)
        p.scroll_to(40)
        before = p.eval("window.scrollY")
        r.ok(before == 40, f"не удалось прокрутить страницу ({before})")
        open_menu(r, p)
        p.swipe(30, 700, 200)          # по затемнению
        p.sleep(0.6)
        r.ok(p.eval("window.scrollY") == before, f"страница прокрутилась под меню (свайп по затемнению): {p.eval('window.scrollY')}")
        r.ok(p.eval(NAV_STATE_JS)["open"], "свайп по затемнению закрыл меню (закрывать должен только tap)")
        p.swipe(300, 700, 200)         # внутри панели
        p.sleep(0.6)
        r.ok(p.eval("window.scrollY") == before, f"страница прокрутилась под меню (свайп по панели): {p.eval('window.scrollY')}")
        p.key("Escape")
        assert_closed(r, p, "Esc")
        r.ok(p.eval("window.scrollY") == before, "после закрытия меню позиция прокрутки сбилась")
        p.swipe(200, 600, 300)
        p.wait_for(f"window.scrollY > {before + 60}", 3, "после закрытия меню страница не прокручивается")
        p.assert_no_errors()
    finally:
        p.close()


@test("drawer: при расширении окна шире 680 px меню само закрывается")
def t_drawer_resize(r: Runner) -> None:
    p = r.page(390, 844)
    try:
        p.goto(r.url("doska-brus.html"))
        open_menu(r, p)
        p.mobile = False
        p.set_viewport(1024, 768)
        p.wait_for("!document.documentElement.classList.contains('is-nav-open')", 2, "меню не закрылось при расширении окна")
        st = p.eval(NAV_STATE_JS)
        r.ok(st["expanded"] == "false" and st["navVisibility"] == "visible" and st["navPosition"] == "static",
             f"после расширения меню в странном состоянии: {st}")
        r.ok(st["htmlOverflow"] != "hidden", "после расширения прокрутка заблокирована")
        # На широком экране программное нажатие на скрытый бургер ничего не делает
        p.eval("document.querySelector('.js-nav-toggle').click(), true")
        p.sleep(0.2)
        r.ok(not p.eval(NAV_STATE_JS)["open"], "на широком экране меню перешло в мобильный режим")
        # Обратно на телефон: меню закрыто, бургер работает
        p.mobile = True
        p.set_viewport(390, 844)
        p.sleep(0.2)
        r.ok(not p.eval(NAV_STATE_JS)["open"], "после сужения окна меню открыто")
        open_menu(r, p)
        p.key("Escape")
        assert_closed(r, p, "Esc после смены ширины")
        p.assert_no_errors()
    finally:
        p.close()


@test("drawer: средний горизонтальный свайп вправо закрывает меню")
def t_drawer_swipe_right_close(r: Runner) -> None:
    for theme, reduced in (("light", False), ("dark", False), ("light", True)):
        p = r.page(390, 844, dsf=2, theme=theme, reduced_motion=reduced)
        try:
            p.goto(r.url("tara-pallety.html"))
            st = open_menu(r, p, how="tap")
            x0 = st["navLeft"] + 24
            y0 = 360
            # Проверяем живой сдвиг панели за пальцем во время горизонтального ведения
            if not reduced:
                pt = lambda xx, yy: [{"x": xx, "y": yy, "radiusX": 4, "radiusY": 4, "force": 1, "id": 1}]  # noqa: E731
                p.call("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": pt(x0, y0)})
                for dx in (20, 40, 56):
                    p.sleep(0.02)
                    p.call("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": pt(x0 + dx, y0 + 2)})
                drag_tx = p.eval("document.getElementById('klpx-main-nav').style.transform")
                r.ok("translateX(" in (drag_tx or ""), f"{theme}: панель не сдвигается за пальцем ({drag_tx!r})")
                p.sleep(0.02)
                p.call("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": pt(x0 + 96, y0 + 4)})
                p.call("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
            else:
                p.swipe_xy(x0, y0, x0 + 96, y0 + 4, steps=10, duration_ms=180)
            st_closed = assert_closed(r, p, f"свайп вправо ({theme}, reduced={reduced})")
            r.ok(p.eval("document.getElementById('klpx-main-nav').style.transform") == "",
                 f"{theme}: после закрытия остался inline transform")
            r.ok(not st_closed["open"], f"{theme}: меню не закрылось свайпом")
            p.assert_no_errors()
        finally:
            p.close()


@test("drawer: короткие, левые, вертикальные, J-образные и косые свайпы НЕ закрывают меню")
def t_drawer_swipe_rejections(r: Runner) -> None:
    p = r.page(390, 844, dsf=2)
    try:
        p.goto(r.url("tara-pallety.html"))
        st = open_menu(r, p, how="tap")
        x0 = st["navLeft"] + 28
        y0 = 360
        cases = [
            ("короткий свайп вправо 38 px", [(x0 + 38 * i / 8, y0 + 2 * i / 8) for i in range(9)], 160),
            ("косой свайп вправо ~35°", [(x0 + 100 * i / 12, y0 + 70 * i / 12) for i in range(13)], 200),
            ("превышение вертикального коридора", [(x0 + 115 * i / 12, y0 - 52 * i / 12) for i in range(13)], 200),
            ("J-образный жест (вниз 28 px, затем вправо 110 px)",
             [(x0, y0 + 28 * i / 4) for i in range(5)] + [(x0 + 110 * i / 10, y0 + 28) for i in range(1, 11)], 240),
            ("свайп влево", [(st["cw"] - 24 - 95 * i / 10, y0) for i in range(11)], 190),
            ("косой свайп по затемнённой подложке", [(40 + 110 * i / 12, 400 + 85 * i / 12) for i in range(13)], 220),
        ]
        for label, pts, dur in cases:
            p.swipe_path(pts, duration_ms=dur)
            p.sleep(0.38)
            now = p.eval(NAV_STATE_JS)
            r.ok(now["open"], f"{label}: случайно закрыл меню!")
            r.ok(approx(now["navRight"], now["cw"], 1), f"{label}: панель не вернулась к правому краю ({now['navRight']:.1f})")
            r.ok(p.eval("document.getElementById('klpx-main-nav').style.transform") == "",
                 f"{label}: остался inline transform")
        # Контроль: после всех отклонённых жестов чистый горизонтальный свайп всё равно закрывает меню
        p.swipe_xy(x0, y0, x0 + 96, y0 + 3, steps=10, duration_ms=180)
        assert_closed(r, p, "контрольный свайп вправо после отклонённых")
        p.assert_no_errors()
    finally:
        p.close()


@test("drawer: панель бургер-меню слегка прозрачна, на десктопе строка меню непрозрачна")
def t_drawer_transparency(r: Runner) -> None:
    p = r.page(390, 844)
    try:
        p.goto(r.url("index.html"))
        open_menu(r, p)
        mob = p.eval("""(() => {
          const nav = getComputedStyle(document.getElementById('klpx-main-nav'));
          const bd = getComputedStyle(document.querySelector('.klpx-nav-backdrop'));
          return {bg: nav.backgroundColor, blur: nav.backdropFilter || nav.webkitBackdropFilter, bdBg: bd.backgroundColor};
        })()""")
        r.ok("rgba(" in mob["bg"] and "0.88)" in mob["bg"], f"мобильная панель не полупрозрачна: {mob['bg']}")
        r.ok("blur(" in (mob["blur"] or ""), f"у мобильной панели нет мягкого размытия: {mob['blur']}")
        r.ok("rgba(" in mob["bdBg"] and "0.52)" in mob["bdBg"], f"подложка не облегчена: {mob['bdBg']}")
        p.mobile = False
        p.set_viewport(1280, 800)
        p.sleep(0.15)
        desk_bg = p.style("#klpx-main-nav", "background-color")
        r.ok(desk_bg.startswith("rgb("), f"на десктопе строка меню стала прозрачной: {desk_bg}")
        p.assert_no_errors()
    finally:
        p.close()


@test("drawer: одна и та же разметка меню на десктопе (SEO), без дублей ссылок")
def t_nav_single_source(r: Runner) -> None:
    p = r.page(1920, 1080, mobile=False)
    try:
        for page in PAGES:
            p.goto(r.url(page), settle=0)
            st = p.eval(r"""(() => ({
              navs: document.querySelectorAll('nav#klpx-main-nav').length,
              links: Array.from(document.querySelectorAll('.klpx-nav-link')).map(a => a.getAttribute('href')),
              current: Array.from(document.querySelectorAll('.klpx-nav-link[aria-current="page"]')).length,
              burgerControls: document.querySelector('.js-nav-toggle').getAttribute('aria-controls')
            }))()""")
            r.ok(st["navs"] == 1, f"{page}: меню встречается {st['navs']} раз")
            r.ok(len(st["links"]) == 9 and len(set(st["links"])) == 9, f"{page}: ссылки меню {st['links']}")
            r.ok(st["burgerControls"] == "klpx-main-nav", f"{page}: aria-controls={st['burgerControls']}")
            expected_current = 1 if page in NAV_PAGES else 0
            r.ok(st["current"] == expected_current, f"{page}: aria-current у {st['current']} ссылок")
        p.assert_no_errors()
    finally:
        p.close()


# ==============================================================================
# Тесты: свечение бургера
# ==============================================================================
@test("glow: бургер медленно и мягко светится, иконка — штабель со сдвигом")
def t_glow(r: Runner) -> None:
    for theme in ("light", "dark"):
        p = r.page(390, 844, dsf=3, theme=theme)
        try:
            p.goto(r.url("index.html"))
            st = p.eval(r"""(() => {
              const b = document.querySelector('.js-nav-toggle'), svg = b.querySelector('svg.burger-logs');
              const cs = getComputedStyle(b), ss = getComputedStyle(svg);
              const cuts = Array.from(svg.querySelectorAll('.log-cut'));
              return {name: cs.animationName, dur: cs.animationDuration, iter: cs.animationIterationCount,
                timing: cs.animationTimingFunction, svgName: ss.animationName, svgDur: ss.animationDuration,
                logs: svg.querySelectorAll('.log-body').length, cuts: cuts.map(c => +c.getAttribute('cx')),
                cutFill: getComputedStyle(cuts[0]).fill, ring: getComputedStyle(svg.querySelector('.log-ring')).stroke,
                color: cs.color, bg: cs.backgroundColor};
            })()""")
            r.ok(st["name"] == "klpx-burger-glow", f"{theme}: анимация кнопки «{st['name']}»")
            r.ok(st["svgName"] == "klpx-logs-glow", f"{theme}: анимация иконки «{st['svgName']}»")
            r.ok(st["dur"] == "3.6s" and st["svgDur"] == "3.6s", f"{theme}: длительность {st['dur']}/{st['svgDur']}, нужно медленно (3.6s)")
            r.ok(st["iter"] == "infinite" and st["timing"] == "ease-in-out", f"{theme}: {st['iter']} {st['timing']}")
            r.ok(st["logs"] == 3, f"{theme}: брёвен {st['logs']}")
            r.ok(st["cuts"] == [24.5, 22, 24.5], f"{theme}: торцы {st['cuts']} — среднее бревно должно быть сдвинуто")
            gold = "rgb(182, 137, 56)" if theme == "light" else "rgb(200, 154, 68)"
            r.ok(st["cutFill"] == gold, f"{theme}: торцы окрашены {st['cutFill']}, нужен латунный {gold}")
            # Сравниваем кадры свечения: начало (тень без ореола) и середина цикла (ореол)
            frames = p.eval(r"""(() => {
              const b = document.querySelector('.js-nav-toggle'), svg = b.querySelector('svg');
              const anims = document.getAnimations().filter(a => a.animationName && (a.effect.target === b || a.effect.target === svg));
              const res = {count: anims.length};
              for (const [k, t] of [['start', 0], ['peak', 1800], ['end', 3600]]) {
                anims.forEach(a => { a.pause(); a.currentTime = t; });
                res[k] = {shadow: getComputedStyle(b).boxShadow, filter: getComputedStyle(svg).filter};
              }
              anims.forEach(a => a.play());
              return res;
            })()""")
            r.ok(frames["count"] == 2, f"{theme}: найдено {frames['count']} анимаций свечения вместо 2")
            r.ok(frames["start"]["shadow"] != frames["peak"]["shadow"], f"{theme}: свечение не меняется: {frames['start']['shadow']}")
            r.ok("0.5)" in frames["peak"]["shadow"] and "14px" in frames["peak"]["shadow"], f"{theme}: в пике нет мягкого ореола: {frames['peak']['shadow']}")
            r.ok(frames["start"]["shadow"] == frames["end"]["shadow"], f"{theme}: цикл не замкнут, будет рывок")
            r.ok("drop-shadow" in frames["peak"]["filter"], f"{theme}: иконка не подсвечивается: {frames['peak']['filter']}")
            if r.shots:
                br = p.rect(".js-nav-toggle")
                clip = {"x": br["x"] - 22, "y": br["y"] - 22, "width": br["width"] + 44, "height": br["height"] + 44, "scale": 3}
                for k, t in (("dim", 0), ("glow", 1800)):
                    p.eval(f"""document.getAnimations().forEach(a => {{ if (a.animationName) {{ a.pause(); a.currentTime = {t}; }} }}), true""")
                    p.sleep(0.05)
                    p.screenshot(r.shots / f"burger-{theme}-{k}.png", clip=clip)
                p.eval("document.getAnimations().forEach(a => a.play()), true")
            # Открытое меню — свечение выключено
            open_menu(r, p)
            r.ok(p.style(".js-nav-toggle", "animation-name") == "none", f"{theme}: при открытом меню кнопка продолжает светиться")
            p.key("Escape")
            assert_closed(r, p, "Esc")
            r.ok(p.style(".js-nav-toggle", "animation-name") == "klpx-burger-glow", f"{theme}: после закрытия свечение не вернулось")
            p.assert_no_errors()
        finally:
            p.close()


@test("glow: при prefers-reduced-motion анимации нет, остаётся статичный мягкий ореол")
def t_glow_reduced(r: Runner) -> None:
    p = r.page(390, 844, reduced_motion=True)
    try:
        p.goto(r.url("index.html"))
        r.ok(p.style(".js-nav-toggle", "animation-name") == "none", "анимация не отключена при reduced-motion")
        r.ok(p.style(".js-nav-toggle svg", "animation-name") == "none", "анимация иконки не отключена при reduced-motion")
        shadow = p.style(".js-nav-toggle", "box-shadow")
        r.ok("10px" in shadow and "0.35)" in shadow, f"нет статичного ореола: {shadow}")
        for sel in (".klpx-nav", ".klpx-nav-backdrop", ".klpx-to-top"):
            dur = p.style(sel, "transition-duration")
            r.ok(all(d.strip() in ("0s",) for d in dur.split(",")), f"{sel}: переходы не отключены ({dur})")
        r.ok(p.style("html", "scroll-behavior") == "auto", "плавная прокрутка не отключена при reduced-motion")
        open_menu(r, p)
        p.key("Escape")
        assert_closed(r, p, "Esc")
        p.assert_no_errors()
    finally:
        p.close()


# ==============================================================================
# Тесты: кнопка «Наверх»
# ==============================================================================
def to_top_scenario(r: Runner, p: Page, label: str, margin_right: float, margin_bottom: float,
                   min_diam: float = 44, shot: str | None = None) -> None:
    st = p.eval(TOTOP_STATE_JS)
    r.ok(st["maxScroll"] > 800, f"{label}: страница слишком короткая для проверки ({st['maxScroll']})")
    r.ok(st["position"] == "fixed", f"{label}: кнопка не fixed")
    r.ok(not st["visibleClass"] and st["opacity"] == 0 and st["visibility"] == "hidden" and st["pointer"] == "none",
         f"{label}: кнопка видна в начале страницы: {st}")
    r.ok(st["ariaHidden"] == "true" and st["tabIndex"] == -1, f"{label}: скрытая кнопка доступна с клавиатуры/диктору")
    r.ok(not st["hitIsButton"], f"{label}: невидимая кнопка перехватывает нажатия")
    threshold = max(160, round(st["ih"] * 0.2))
    p.scroll_to(threshold - 40)
    p.sleep(0.4)
    r.ok(not p.eval(TOTOP_STATE_JS)["visibleClass"], f"{label}: кнопка появилась раньше порога {threshold}px")
    # Появление — плавное: сразу после прокрутки идёт CSS-переход opacity/transform
    p.scroll_to(threshold + 500)
    trans = p.eval(r"""(() => { const b = document.querySelector('.js-to-top');
      return document.getAnimations().filter(a => a.effect && a.effect.target === b && a.transitionProperty)
        .map(a => a.transitionProperty); })()""")
    r.ok("opacity" in trans and "transform" in trans, f"{label}: появление без плавного перехода ({trans})")
    mid = p.eval("+getComputedStyle(document.querySelector('.js-to-top')).opacity")
    r.ok(0 <= mid < 1, f"{label}: кнопка появилась мгновенно (opacity={mid})")
    p.sleep(0.45)
    st = p.eval(TOTOP_STATE_JS)
    r.ok(st["visibleClass"] and st["opacity"] == 1 and st["visibility"] == "visible" and st["pointer"] == "auto",
         f"{label}: кнопка не появилась после прокрутки: {st}")
    r.ok(st["ariaHidden"] is None and st["tabIndex"] == 0, f"{label}: видимая кнопка недоступна с клавиатуры")
    r.ok(st["hitIsButton"], f"{label}: кнопку перекрывает другой элемент")
    r.ok(approx(st["width"], st["height"], 0.5) and st["width"] >= min_diam - 0.5, f"{label}: размер {st['width']}×{st['height']} (мин. {min_diam})")
    r.ok(st["radius"] == "50%" or float(st["radius"].rstrip("px") or 0) >= st["width"] / 2 - 0.5, f"{label}: кнопка не круглая ({st['radius']})")
    r.ok(approx(st["cw"] - st["right"], margin_right, 1.5), f"{label}: отступ справа {st['cw'] - st['right']:.1f}, нужно {margin_right}")
    r.ok(approx(st["ih"] - st["bottom"], margin_bottom, 1.5), f"{label}: отступ снизу {st['ih'] - st['bottom']:.1f}, нужно {margin_bottom}")
    r.ok(int(st["zIndex"]) < 900, f"{label}: z-index {st['zIndex']} выше cookie-баннера/модального окна")
    if shot:
        r.shot(p, shot)
    # Нажатие: плавная прокрутка к началу, кнопка плавно исчезает
    start = p.eval("window.scrollY")
    x, y = p.center(".js-to-top")
    p.click(x, y)
    p.sleep(0.12)
    mid_y = p.eval("window.scrollY")
    r.ok(0 < mid_y < start, f"{label}: прокрутка не плавная (через 120 мс scrollY={mid_y}, было {start})")
    p.wait_for("window.scrollY === 0", 4, f"{label}: кнопка не вернула к началу страницы")
    p.sleep(0.05)
    trans_out = p.eval(r"""(() => { const b = document.querySelector('.js-to-top');
      return {cls: b.classList.contains('is-visible'), opacity: +getComputedStyle(b).opacity}; })()""")
    r.ok(not trans_out["cls"], f"{label}: кнопка не скрылась наверху")
    p.sleep(0.4)
    st = p.eval(TOTOP_STATE_JS)
    r.ok(st["opacity"] == 0 and st["visibility"] == "hidden" and st["ariaHidden"] == "true", f"{label}: кнопка не исчезла: {st}")
    r.ok(p.eval("document.activeElement !== document.querySelector('.js-to-top')"), f"{label}: фокус остался на скрытой кнопке")


@test("to-top: телефон, светлая тема — полупрозрачная, 56 px, под большой палец")
def t_totop_mobile_light(r: Runner) -> None:
    p = r.page(390, 844, dsf=2)
    try:
        p.goto(r.url("tara-pallety.html"))
        to_top_scenario(r, p, "390 светлая", 20, 52, min_diam=56)
        p.scroll_to(2600)
        p.sleep(0.45)
        st = p.eval(TOTOP_STATE_JS)
        r.ok(approx(st["width"], 56, 0.6), f"диаметр на телефоне {st['width']}px, ожидался 56 px")
        r.ok(st["bg"] == "rgba(250, 247, 240, 0.66)" and st["color"] == "rgb(26, 58, 42)", f"цвета светлой темы {st['bg']} / {st['color']}")
        r.shot(p, "mobile-390-to-top-light")
        p.assert_no_errors()
    finally:
        p.close()


@test("to-top: телефон, тёмная тема — полупрозрачная, 56 px, под большой палец")
def t_totop_mobile_dark(r: Runner) -> None:
    p = r.page(390, 844, dsf=2, theme="dark")
    try:
        p.goto(r.url("doska-brus.html"))
        to_top_scenario(r, p, "390 тёмная", 20, 52, min_diam=56)
        p.scroll_to(2000)
        p.sleep(0.45)
        st = p.eval(TOTOP_STATE_JS)
        r.ok(approx(st["width"], 56, 0.6), f"диаметр на телефоне {st['width']}px, ожидался 56 px")
        r.ok(st["bg"] == "rgba(23, 36, 30, 0.66)" and st["color"] == "rgb(227, 185, 105)", f"цвета тёмной темы {st['bg']} / {st['color']}")
        r.shot(p, "mobile-390-to-top-dark")
        p.assert_no_errors()
    finally:
        p.close()


@test("to-top: мобильная эргономика (56 px, 20 px справа, 52 px снизу, полупрозрачность)")
def t_totop_mobile_ergonomics(r: Runner) -> None:
    p = r.page(320, 800)
    try:
        for w in (320, 360, 390, 412, 680):
            p.set_viewport(w, 800)
            p.goto(r.url("tara-pallety.html"), settle=0)
            p.scroll_to(1200)
            p.sleep(0.4)
            st = p.eval(TOTOP_STATE_JS)
            r.ok(approx(st["width"], 56, 0.6) and approx(st["height"], 56, 0.6), f"{w}px: размер {st['width']}×{st['height']}")
            r.ok(approx(st["cw"] - st["right"], 20, 1.5), f"{w}px: отступ справа {st['cw'] - st['right']:.1f}, нужно 20")
            r.ok(approx(st["ih"] - st["bottom"], 52, 1.5), f"{w}px: отступ снизу {st['ih'] - st['bottom']:.1f}, нужно 52")
            r.ok(st["bg"] == "rgba(250, 247, 240, 0.66)", f"{w}px: фон {st['bg']} не полупрозрачный")
            r.ok(st["right"] <= st["cw"] and st["bottom"] <= st["ih"], f"{w}px: кнопка выходит за экран")
        p.assert_no_errors()
    finally:
        p.close()


@test("to-top: десктоп 1920×1080 и 2560×1440 — крупная, полупрозрачная, наведение")
def t_totop_desktop(r: Runner) -> None:
    for (w, h), theme in (((1920, 1080), "light"), ((2560, 1440), "dark"), ((1280, 800), "light")):
        p = r.page(w, h, mobile=False, theme=theme)
        try:
            p.goto(r.url("index.html"))
            rem = p.eval("parseFloat(getComputedStyle(document.documentElement).fontSize)")
            expected_d = max(54, 3.75 * rem)
            to_top_scenario(r, p, f"{w}×{h} {theme}", 1.875 * rem, 2 * rem, min_diam=54,
                            shot=f"desktop-{w}-to-top-{theme}" if w == 1920 else None)
            p.scroll_to(3000)
            p.sleep(0.45)
            st = p.eval(TOTOP_STATE_JS)
            r.ok(approx(st["width"], expected_d, 0.8), f"{w}px: диаметр {st['width']}, ожидался {expected_d:.1f}")
            expected_idle = "rgba(250, 247, 240, 0.7)" if theme == "light" else "rgba(23, 36, 30, 0.7)"
            r.ok(st["bg"] == expected_idle, f"{w}px {theme}: полупрозрачный фон {st['bg']}, ожидался {expected_idle}")
            x, y = p.center(".js-to-top")
            p.hover(x, y)
            p.sleep(0.25)
            hov = p.eval(TOTOP_STATE_JS)
            expected_bg = "rgb(26, 58, 42)" if theme == "light" else "rgb(31, 67, 50)"
            r.ok(hov["bg"] == expected_bg, f"{w}px {theme}: цвет при наведении {hov['bg']}, ожидался {expected_bg}")
            p.assert_no_errors()
        finally:
            p.close()


@test("to-top: десктоп — гармоничный размер и появление на каждом разделе сайта")
def t_totop_desktop_all_pages(r: Runner) -> None:
    for w, h in ((1366, 768), (1920, 1080)):
        p = r.page(w, h, mobile=False)
        try:
            for page in PAGES:
                p.goto(r.url(page), settle=0)
                r.ok(p.eval("document.querySelectorAll('.js-to-top').length") == 1, f"{w}x{h} {page}: кнопок «Наверх» не одна")
                max_scroll = p.eval("document.documentElement.scrollHeight - innerHeight")
                if max_scroll > 80:
                    p.scroll_to(max_scroll)
                    p.sleep(0.4)
                    st = p.eval(TOTOP_STATE_JS)
                    r.ok(st["visibleClass"] and st["opacity"] == 1, f"{w}x{h} {page}: кнопка не появилась внизу (maxScroll={max_scroll})")
                    r.ok(st["width"] >= 53.5 and approx(st["width"], st["height"], 0.6),
                         f"{w}x{h} {page}: слишком мелкий диаметр {st['width']}px")
                    p.scroll_to(0)
                    p.sleep(0.4)
                    r.ok(p.eval(TOTOP_STATE_JS)["opacity"] == 0, f"{w}x{h} {page}: кнопка не исчезла наверху")
                else:
                    p.scroll_to(max_scroll)
                    p.sleep(0.2)
                    r.ok(p.eval(TOTOP_STATE_JS)["opacity"] == 0, f"{w}x{h} {page}: кнопка не должна появляться без скролла")
            p.assert_no_errors()
        finally:
            p.close()


@test("to-top: Linux headless без мыши (hover:none, pointer:none) сохраняет десктопный hover, а touch (pointer:coarse) не залипает")
def t_totop_hover_media_regression(r: Runner) -> None:
    exe = find_browser()
    r.ok(bool(exe), "не найден браузер для эмуляции Linux headless")
    sim = Browser(exe, extra_args=[
        "--blink-settings=primaryHoverType=1,availableHoverTypes=1,primaryPointerType=1,availablePointerTypes=1"
    ])
    try:
        for theme, expected_hover in (("light", "rgb(26, 58, 42)"), ("dark", "rgb(31, 67, 50)")):
            p = Page(sim, 1920, 1080, mobile=False, theme=theme)
            try:
                p.goto(r.url("index.html"))
                mq = p.eval("({hn: matchMedia('(hover: none)').matches, pn: matchMedia('(pointer: none)').matches})")
                r.ok(mq["hn"] and mq["pn"], f"эмуляция Linux headless не сработала: {mq}")
                p.scroll_to(3000)
                p.sleep(0.45)
                x, y = p.center(".js-to-top")
                p.hover(x, y)
                p.sleep(0.25)
                bg = p.style(".js-to-top", "background-color")
                r.ok(bg == expected_hover, f"Linux headless {theme}: hover={bg}, ожидался {expected_hover}")
                p.assert_no_errors()
            finally:
                p.close()
    finally:
        sim.close()

    # На сенсорном устройстве (hover: none и pointer: coarse) кнопка не должна залипать в плотном hover
    pm = r.page(390, 844, theme="light")
    try:
        pm.goto(r.url("tara-pallety.html"))
        mq = pm.eval("({hn: matchMedia('(hover: none)').matches, pc: matchMedia('(pointer: coarse)').matches})")
        r.ok(mq["hn"] and mq["pc"], f"эмуляция touch не сработала: {mq}")
        pm.scroll_to(1600)
        pm.sleep(0.45)
        x, y = pm.center(".js-to-top")
        pm.hover(x, y)
        pm.sleep(0.25)
        bg = pm.style(".js-to-top", "background-color")
        r.ok(bg == "rgba(250, 247, 240, 0.66)", f"touch hover залип: {bg}, ожидался rgba(250, 247, 240, 0.66)")
        pm.assert_no_errors()
    finally:
        pm.close()


@test("to-top: работает с клавиатуры (Tab до кнопки, Enter)")
def t_totop_keyboard(r: Runner) -> None:
    p = r.page(1366, 768, mobile=False)
    try:
        p.goto(r.url("calculator.html"))
        p.scroll_to(2500)
        p.sleep(0.45)
        p.eval("document.querySelector('.js-to-top').focus(), true")
        r.ok(p.eval("document.activeElement === document.querySelector('.js-to-top')"), "кнопка не получает фокус")
        p.key("Enter")
        p.wait_for("window.scrollY === 0", 4, "Enter на кнопке не вернул к началу")
        p.assert_no_errors()
    finally:
        p.close()


@test("to-top: при prefers-reduced-motion прокрутка мгновенная")
def t_totop_reduced(r: Runner) -> None:
    p = r.page(390, 844, reduced_motion=True)
    try:
        p.goto(r.url("tara-pallety.html"))
        p.scroll_to(2500)
        p.sleep(0.1)
        st = p.eval(TOTOP_STATE_JS)
        r.ok(st["visibleClass"] and st["opacity"] == 1, f"кнопка не появилась: {st}")
        x, y = p.center(".js-to-top")
        p.click(x, y)
        p.sleep(0.06)
        r.ok(p.eval("window.scrollY") == 0, f"прокрутка не мгновенная: scrollY={p.eval('window.scrollY')}")
        p.assert_no_errors()
    finally:
        p.close()


@test("to-top: не перекрывает cookie-баннер и открытое меню")
def t_totop_conflicts(r: Runner) -> None:
    p = r.page(390, 844, consent=False)
    try:
        p.goto(r.url("index.html"))
        r.ok(p.eval("!document.getElementById('klpx-cookie-banner').hidden"), "cookie-баннер не показан без согласия")
        p.scroll_to(2500)
        p.sleep(0.45)
        st = p.eval(TOTOP_STATE_JS)
        r.ok(st["visibleClass"], "кнопка не получила класс видимости")
        r.ok(st["opacity"] == 0 and st["pointer"] == "none" and not st["hitIsButton"], f"кнопка перекрывает cookie-баннер: {st}")
        x, y = p.center("#klpx-cookie-tech-only")
        p.click(x, y)
        p.wait_for("document.getElementById('klpx-cookie-banner').hidden", 2, "баннер не закрылся")
        p.sleep(0.45)
        st = p.eval(TOTOP_STATE_JS)
        r.ok(st["opacity"] == 1 and st["hitIsButton"], f"после закрытия баннера кнопка не появилась: {st}")
        open_menu(r, p, how="js")
        st = p.eval(TOTOP_STATE_JS)
        r.ok(st["opacity"] == 0 and st["pointer"] == "none", f"кнопка видна поверх открытого меню: {st}")
        p.key("Escape")
        assert_closed(r, p, "Esc")
        p.sleep(0.4)
        r.ok(p.eval(TOTOP_STATE_JS)["opacity"] == 1, "после закрытия меню кнопка не вернулась")
        p.assert_no_errors()
    finally:
        p.close()


@test("to-top: есть на всех 12 страницах и появляется после прокрутки")
def t_totop_all_pages(r: Runner) -> None:
    p = r.page(390, 700)
    try:
        for page in PAGES:
            p.goto(r.url(page), settle=0)
            r.ok(p.eval("document.querySelectorAll('.js-to-top').length") == 1, f"{page}: кнопок «Наверх» не одна")
            max_scroll = p.eval("document.documentElement.scrollHeight - innerHeight")
            if max_scroll > 80:
                p.scroll_to(max_scroll)
                p.sleep(0.4)
                r.ok(p.eval(TOTOP_STATE_JS)["opacity"] == 1, f"{page}: кнопка не появилась внизу страницы (maxScroll={max_scroll})")
                p.scroll_to(0)
                p.sleep(0.4)
                r.ok(p.eval(TOTOP_STATE_JS)["opacity"] == 0, f"{page}: кнопка не исчезла наверху")
        p.assert_no_errors()
    finally:
        p.close()


@test("print: бургер, панель, подложка и кнопка «Наверх» не печатаются")
def t_print(r: Runner) -> None:
    p = r.page(390, 844)
    try:
        p.goto(r.url("calculator.html"))
        p.set_media(media="print")
        for sel in (".js-nav-toggle", ".klpx-nav", ".klpx-nav-backdrop", ".js-to-top"):
            boxes = p.eval(f"document.querySelector({json.dumps(sel)}).getClientRects().length")
            r.ok(boxes == 0, f"{sel} попадает в печать")
        p.set_media()
        p.assert_no_errors()
    finally:
        p.close()


# ==============================================================================
# Тесты: вёрстка без вылезания за рамки
# ==============================================================================
def audit_layout(r: Runner, p: Page, label: str) -> None:
    res = p.eval(OVERFLOW_AUDIT_JS)
    iw = p.eval("innerWidth")
    r.ok(iw <= res["cw"] + 1, f"{label}: страница шире экрана, браузер её уменьшит (innerWidth={iw}, ширина={res['cw']})")
    r.ok(res["sw"] <= res["cw"] + 1 and res["bodySw"] <= res["cw"] + 1,
         f"{label}: горизонтальная прокрутка (scrollWidth={res['sw']}/{res['bodySw']}, ширина={res['cw']})")
    if res["offenders"]:
        lines = "\n    ".join(json.dumps(o, ensure_ascii=False) for o in res["offenders"])
        raise AssertionError(f"{label}: {res['total']} элементов выходят за рамки:\n    {lines}")
    r.assertions += 1
    # Картинки с loading="lazy" ниже экрана грузим явно: настоящая битая картинка останется с naturalWidth = 0
    p.eval("Promise.all(Array.from(document.images).map(i => { i.loading = 'eager'; "
           "return i.complete && i.naturalWidth ? true : i.decode().catch(() => false); }))", await_promise=True)
    audit = p.eval("(" + QA.BROWSER_AUDIT_JS.strip() + ")()")
    r.ok(not audit["issues"], f"{label}: QA-аудит: {audit['issues']}")


@test("layout: 12 страниц × телефоны 320–680 px — ничего не вылезает за рамки", slow=True)
def t_layout_mobile(r: Runner) -> None:
    p = r.page(320, 800)
    try:
        for w in MOBILE_WIDTHS:
            p.set_viewport(w, 800)
            for page in PAGES:
                p.goto(r.url(page), settle=0)
                audit_layout(r, p, f"{w}px {page}")
            p.assert_no_errors()
    finally:
        p.close()


@test("layout: тёмная тема 360 и 390 px — ничего не вылезает за рамки", slow=True)
def t_layout_mobile_dark(r: Runner) -> None:
    p = r.page(360, 800, theme="dark")
    try:
        for w in (360, 390):
            p.set_viewport(w, 800)
            for page in PAGES:
                p.goto(r.url(page), settle=0)
                audit_layout(r, p, f"{w}px dark {page}")
        p.assert_no_errors()
    finally:
        p.close()


@test("layout: планшеты 681–1024 px и десктопы до 2560 px — ничего не вылезает", slow=True)
def t_layout_wide(r: Runner) -> None:
    p = r.page(768, 1024)
    try:
        for w in TABLET_WIDTHS:
            p.mobile = True
            p.set_viewport(w, 1024)
            for page in PAGES:
                p.goto(r.url(page), settle=0)
                audit_layout(r, p, f"{w}px {page}")
        for w, h in DESKTOP_SIZES:
            p.mobile = False
            p.set_viewport(w, h)
            for page in PAGES:
                p.goto(r.url(page), settle=0)
                audit_layout(r, p, f"{w}×{h} {page}")
        p.assert_no_errors()
    finally:
        p.close()


@test("layout: открытое меню на всех страницах не вылезает за рамки")
def t_layout_menu_open(r: Runner) -> None:
    p = r.page(320, 640)
    try:
        for w, h in ((320, 640), (390, 844)):
            p.set_viewport(w, h)
            for page in PAGES:
                p.goto(r.url(page), settle=0)
                open_menu(r, p)
                res = p.eval(r"""(() => { const nav = document.getElementById('klpx-main-nav'); const cw = document.documentElement.clientWidth;
                  return Array.from(nav.querySelectorAll('*')).filter(el => { const r = el.getBoundingClientRect();
                    return r.width > 0 && (r.right > cw + 0.5 || r.left < nav.getBoundingClientRect().left - 0.5); })
                    .map(el => el.className || el.tagName); })()""")
                r.ok(not res, f"{w}px {page}: в открытом меню за рамкой {res}")
                p.key("Escape")
                assert_closed(r, p, f"{page} Esc")
        p.assert_no_errors()
    finally:
        p.close()


@test("ellipsis: однострочные элементы на телефоне сокращаются многоточием")
def t_ellipsis(r: Runner) -> None:
    p = r.page(320, 800)
    try:
        for w in (320, 360, 390):
            p.set_viewport(w, 800)
            for page in ("tara-pallety.html", "calculator.html", "doska-brus.html", "kontakty.html", "index.html"):
                p.goto(r.url(page), settle=0)
                open_menu(r, p)
                res = p.eval(ELLIPSIS_AUDIT_JS + f"({json.dumps(ELLIPSIS_SELECTORS)})")
                r.ok(res["checked"] >= 15, f"{w}px {page}: проверено мало элементов ({res['checked']})")
                r.ok(not res["issues"], f"{w}px {page}: без многоточия: {res['issues'][:6]}")
                p.key("Escape")
                assert_closed(r, p, "Esc")
        p.assert_no_errors()
    finally:
        p.close()


@test("ellipsis: «Тип поддона» и кнопка расчёта не выходят из рамки (баг со скриншота)")
def t_pallet_select(r: Runner) -> None:
    p = r.page(320, 800, dsf=2)
    try:
        for w in MOBILE_WIDTHS + [768, 1024]:
            p.mobile = True
            p.set_viewport(w, 800, dsf=2)
            p.goto(r.url("tara-pallety.html"), settle=0)
            st = p.eval(r"""(() => {
              const box = document.querySelector('#pallet-yield-calc .eskd-box').getBoundingClientRect();
              const bar = document.querySelector('#pallet-yield-calc .filter-bar');
              const br = bar.getBoundingClientRect();
              const padR = parseFloat(getComputedStyle(bar).paddingRight), bw = parseFloat(getComputedStyle(bar).borderRightWidth);
              const out = [];
              for (const el of bar.querySelectorAll('select, input, .btn, label')) {
                const r = el.getBoundingClientRect();
                if (r.right > br.right - bw + 0.5 || r.left < br.left - 0.5) out.push(`${el.tagName}#${el.id}: ${r.left.toFixed(1)}–${r.right.toFixed(1)} в ${br.left.toFixed(1)}–${br.right.toFixed(1)}`);
              }
              const sel = document.getElementById('pallet-std-select');
              return {out, boxOk: br.right <= box.right + 0.5, selW: sel.getBoundingClientRect().width,
                barInner: br.width - 2 * bw - padR - parseFloat(getComputedStyle(bar).paddingLeft),
                options: Array.from(sel.options).map(o => o.text)};
            })()""")
            r.ok(not st["out"], f"{w}px: элементы быстрого расчёта вылезают: {st['out']}")
            r.ok(st["boxOk"], f"{w}px: панель фильтра шире рамки раздела")
            if w <= MOBILE_MAX:
                r.ok(approx(st["selW"], st["barInner"], 1.5), f"{w}px: список «Тип поддона» не на всю ширину ({st['selW']:.1f} из {st['barInner']:.1f})")
            r.ok(all("древесины" not in o for o in st["options"]), f"подписи не сокращены: {st['options']}")
            if w == 360:
                p.eval("document.getElementById('pallet-yield-calc').scrollIntoView({block: 'start', behavior: 'instant'}), true")
                p.sleep(0.15)
                r.shot(p, "mobile-360-pallet-calc")
        p.assert_no_errors()
    finally:
        p.close()


@test("ellipsis: хлебные крошки в одну строку, длинное название сокращается")
def t_breadcrumbs(r: Runner) -> None:
    p = r.page(320, 800)
    try:
        for w in (320, 360, 390, 412):
            p.set_viewport(w, 800)
            for page in NAV_PAGES[1:] + ["privacy.html", "consent.html"]:
                p.goto(r.url(page), settle=0)
                st = p.eval(r"""(() => {
                  const ol = document.querySelector('.breadcrumbs ol'); const lis = Array.from(ol.children);
                  const tops = lis.map(li => Math.round(li.getBoundingClientRect().top));
                  const last = lis[lis.length - 1]; const lr = last.getBoundingClientRect();
                  return {tops, right: lr.right, olRight: ol.getBoundingClientRect().right,
                    truncated: last.scrollWidth > last.clientWidth + 1, to: getComputedStyle(last).textOverflow};
                })()""")
                r.ok(len(set(st["tops"])) == 1, f"{w}px {page}: крошки в несколько строк {st['tops']}")
                r.ok(st["right"] <= st["olRight"] + 0.5, f"{w}px {page}: последняя крошка вылезает")
                r.ok(st["to"] == "ellipsis", f"{w}px {page}: у крошки нет многоточия")
            if w == 320:
                p.goto(r.url("tara-pallety.html"), settle=0)
                r.ok(p.eval("(() => { const li = document.querySelector('.breadcrumbs li:last-child'); return li.scrollWidth > li.clientWidth + 1; })()"),
                     "320px: длинное название в крошках не сократилось (ожидалось многоточие)")
        p.assert_no_errors()
    finally:
        p.close()


@test("ellipsis: шапка на 320 px — НДС в одну строку, подписи сокращаются, номер телефона целиком")
def t_header_ellipsis(r: Runner) -> None:
    p = r.page(320, 800, dsf=2)
    try:
        for w in (320, 360, 390):
            p.set_viewport(w, 800, dsf=2)
            p.goto(r.url("tara-pallety.html"), settle=0)
            st = p.eval(r"""(() => {
              const vat = Array.from(document.querySelectorAll('.vat-btn')).map(b => Math.round(b.getBoundingClientRect().top));
              const num = document.querySelector('.header-phone-number');
              const cap = document.querySelector('.header-phone-caption');
              const contact = document.querySelector('.truck-badge-link').getBoundingClientRect();
              return {vat, numFull: num.scrollWidth <= num.clientWidth + 1 && num.getBoundingClientRect().right <= document.documentElement.clientWidth,
                capLines: Math.round(cap.getBoundingClientRect().height / parseFloat(getComputedStyle(cap).lineHeight)),
                badgeRight: contact.right, cw: document.documentElement.clientWidth};
            })()""")
            r.ok(len(set(st["vat"])) == 1, f"{w}px: кнопки НДС в разных строках {st['vat']}")
            r.ok(st["numFull"], f"{w}px: номер телефона обрезан")
            r.ok(st["capLines"] == 1, f"{w}px: подпись отдела продаж в {st['capLines']} строк(и)")
            r.ok(st["badgeRight"] <= st["cw"], f"{w}px: «Ваш расчёт» вылезает")
            if w == 320:
                r.shot(p, "mobile-320-header")
            if w == 390:
                r.shot(p, "mobile-390-header")
        # Длинная сводка расчёта сокращается многоточием, а не ломает шапку
        p.set_viewport(320, 800, dsf=2)
        p.eval("""localStorage.setItem('klpx_truck_spec', JSON.stringify([]))""")
        p.goto(r.url("tara-pallety.html"), settle=0)
        p.eval("document.querySelectorAll('.js-truck-summary').forEach(e => e.textContent = '12\u00a0поз., 1234,5\u00a0м³, 98765,4\u00a0т и ещё длинный текст'), true")
        st = p.eval("(() => { const e = document.querySelector('.truck-badge-text'); const r = e.getBoundingClientRect(); return {r: r.right, cw: document.documentElement.clientWidth, cut: e.scrollWidth > e.clientWidth}; })()")
        r.ok(st["r"] <= st["cw"] and st["cut"], f"длинная сводка расчёта не сократилась: {st}")
        p.assert_no_errors()
    finally:
        p.close()


# ==============================================================================
# Тесты: подпапка GitHub Pages и открытие с диска
# ==============================================================================
@test("subfolder: /kuzlesprom/ — меню и кнопка «Наверх» работают")
def t_subfolder(r: Runner) -> None:
    p = r.page(390, 844)
    try:
        p.goto(r.url("tara-pallety.html", sub=True))
        r.ok(p.eval("location.pathname").startswith("/kuzlesprom/"), "страница открылась не из подпапки")
        open_menu(r, p)
        p.click(20, 400)
        assert_closed(r, p, "подпапка: клик вне панели")
        p.scroll_to(2500)
        p.sleep(0.45)
        r.ok(p.eval(TOTOP_STATE_JS)["opacity"] == 1, "подпапка: кнопка «Наверх» не появилась")
        audit_layout(r, p, "подпапка 390px tara")
        p.assert_no_errors()
    finally:
        p.close()


@test("file://: при открытии с диска меню и кнопка «Наверх» работают")
def t_file_mode(r: Runner) -> None:
    p = r.page(390, 844)
    try:
        p.goto((DIST / "index.html").resolve().as_uri())
        open_menu(r, p)
        p.key("Escape")
        assert_closed(r, p, "file://: Esc")
        p.scroll_to(2500)
        p.sleep(0.45)
        r.ok(p.eval(TOTOP_STATE_JS)["opacity"] == 1, "file://: кнопка «Наверх» не появилась")
        p.assert_no_errors()
    finally:
        p.close()


# ==============================================================================
# Тесты: цены на 3 согласованные позиции, экспорт, калькулятор и миграция
# ==============================================================================
@test("pricing: каталог и главная в режимах НДС 5 % и Экспорт НДС 0 %")
def t_pricing_catalog_vat_modes(r: Runner) -> None:
    p = r.page(1280, 900, mobile=False)
    try:
        for page in ("index.html", "doska-brus.html", "tara-pallety.html",
                     "mebel-stolyarka.html", "kruglyak-fankryazh.html", "export-sng.html"):
            p.goto(r.url(page), settle=0)
            p.eval("window.KLPX.setVatMode('vat5'), true")
            vat_cells = p.eval(r"""(() => Array.from(document.querySelectorAll('[data-price-sku]')).map(el => ({
              id: el.getAttribute('data-price-sku'),
              text: el.textContent.replace(/\u00a0/g, ' ').trim()
            })))()""")
            p.eval("window.KLPX.setVatMode('export_vat0'), true")
            exp_cells = p.eval(r"""(() => Array.from(document.querySelectorAll('[data-price-sku]')).map(el => ({
              id: el.getAttribute('data-price-sku'),
              text: el.textContent.replace(/\u00a0/g, ' ').trim()
            })))()""")
            r.ok(len(vat_cells) > 0, f"{page}: нет ячеек [data-price-sku]")
            r.ok(not any(c["id"] == "tp-pellets-6mm-svetl" for c in vat_cells),
                 f"{page}: найден удалённый SKU tp-pellets-6mm-svetl")
            body_txt = p.eval("document.body.innerText.replace(/\\u00a0/g, ' ')")
            r.ok("15 000" not in body_txt and "25 000" not in body_txt,
                 f"{page}: найдены устаревшие цены 15 000 / 25 000")
            r.ok("светлые" not in body_txt.lower(), f"{page}: найдено упоминание светлых пеллет")
            exp_map = {c["id"]: c["text"] for c in exp_cells}
            for c in vat_cells:
                sid = c["id"]
                sku_info = p.eval(f"window.KLPX.findSku({json.dumps(sid)})")
                pg = sku_info["price_group"]
                if pg == "pine_edged":
                    r.ok(c["text"] == "18 000 ₽/м³", f"{page} {sid} vat5: «{c['text']}»")
                    r.ok(exp_map[sid] == "17 143 ₽/м³ без НДС", f"{page} {sid} export: «{exp_map[sid]}»")
                elif pg == "pine_unedged":
                    r.ok(c["text"] == "от 7 000 до 10 000 ₽/м³", f"{page} {sid} vat5: «{c['text']}»")
                    r.ok(exp_map[sid] == "от 6 667 до 9 524 ₽/м³ без НДС", f"{page} {sid} export: «{exp_map[sid]}»")
                elif pg == "pellets":
                    r.ok(c["text"] == "12 000 ₽/т", f"{page} {sid} vat5: «{c['text']}»")
                    r.ok(exp_map[sid] == "12 000 ₽/т без НДС", f"{page} {sid} export (без деления на 1.05): «{exp_map[sid]}»")
                elif pg == "roundwood":
                    r.ok(c["text"] == "по запросу", f"{page} {sid} vat5: «{c['text']}»")
                    r.ok(exp_map[sid] == "только по России", f"{page} {sid} export: «{exp_map[sid]}»")
                else:
                    r.ok(c["text"] == "по запросу" and exp_map[sid] == "по запросу",
                         f"{page} {sid} on_request: vat5=«{c['text']}», export=«{exp_map[sid]}»")
            p.eval("window.KLPX.setVatMode('vat5'), true")
        p.assert_no_errors()
    finally:
        p.close()


@test("pricing: тёмные хвойные пеллеты Ø 8 мм, фасовка и быстрый перенос 20 т (240 000 ₽ и в РФ, и на экспорт)")
def t_pricing_pellets_and_profiles(r: Runner) -> None:
    p = r.page(1280, 900, mobile=False)
    try:
        p.goto(r.url("tara-pallety.html"), settle=0)
        p.eval("window.KLPX.clearSpec(); window.KLPX.setVatMode('vat5'); true")
        txt = p.eval("document.getElementById('pellets').innerText.replace(/\\u00a0/g, ' ')")
        for needle in ("тёмные", "8 мм", "12 000", "45 кг", "биг-бэги", "240 000"):
            r.ok(needle in txt.lower() or needle in txt, f"блок #pellets: нет «{needle}»")
        r.ok("6 мм" not in txt and "светл" not in txt.lower(), "блок #pellets: остались старые пеллеты Ø 6 мм")
        btns = p.eval("Array.from(document.querySelectorAll('#pellets [data-add-sku]')).map(b => b.getAttribute('data-add-sku'))")
        r.ok(btns == ["tp-pellets-8mm-ind"], f"кнопки быстрого добавления пеллет: {btns}")
        p.eval("document.querySelector('#pellets [data-add-sku]').click(), true")
        tot_vat = p.eval("window.KLPX.getSpecTotals()")
        r.ok(round(tot_vat["totalRub"]) == 240000 and round(tot_vat["totalTons"]) == 20, f"vat5 20 т пеллет: {tot_vat}")
        p.eval("window.KLPX.setVatMode('export_vat0'), true")
        tot_exp = p.eval("window.KLPX.getSpecTotals()")
        r.ok(round(tot_exp["totalRub"]) == 240000, f"export 20 т пеллет должно быть 240 000 ₽: {tot_exp}")

        # Профиль «Котельные и теплицы» на главной переносит 20 т тёмных пеллет Ø 8 мм
        p.goto(r.url("index.html"), settle=0)
        p.eval("document.getElementById('tab-boiler').click(), true")
        p.sleep(0.1)
        desc = p.eval("document.getElementById('profile-res-desc').textContent.replace(/\\u00a0/g, ' ')")
        r.ok("тёмные" in desc.lower() and "45 кг" in desc and "биг-бэг" in desc, f"профиль boiler: «{desc}»")
        p.eval("document.getElementById('profile-load-lot').click(), true")
        spec = p.eval("window.KLPX.getSpec()")
        r.ok(len(spec) == 1 and spec[0]["skuId"] == "tp-pellets-8mm-ind" and spec[0]["price"] == 12000,
             f"профиль boiler перенёс: {spec}")
        p.assert_no_errors()
    finally:
        p.close()


@test("pricing: калькулятор — все группы цен, clamp необрезной сосны, нестандартное сечение и текст заявки")
def t_pricing_calculator_groups(r: Runner) -> None:
    p = r.page(1280, 1000, mobile=False)
    try:
        p.goto(r.url("calculator.html"), settle=0)
        p.eval("window.KLPX.clearSpec(); window.KLPX.setVatMode('vat5'); true")

        def select_sku(sid: str) -> dict:
            return p.eval(f"""(() => {{
              const s = document.getElementById('calc-sku-select');
              s.value = {json.dumps(sid)};
              s.dispatchEvent(new Event('change'));
              const pr = document.getElementById('calc-sku-price');
              return {{val: pr.value, ro: pr.readOnly, min: pr.min, max: pr.max,
                sum: document.getElementById('calc-sku-summary').textContent.replace(/\\u00a0/g, ' ')}};
            }})()""")

        st_ed = select_sku("db-50-150-6000")
        r.ok(st_ed["val"] == "18000" and st_ed["ro"] is True, f"pine_edged input: {st_ed}")
        p.eval("document.getElementById('calc-add-sku-btn').click(), true")

        st_un = select_sku("db-unedged-25-6000")
        r.ok(st_un["val"] == "7000" and st_un["ro"] is False and st_un["min"] == "7000" and st_un["max"] == "10000",
             f"pine_unedged input: {st_un}")
        # Проверка clamp для необрезной сосны: < 7000 -> 7000, 8400 -> 8500, > 10000 -> 10000
        for raw_in, expected in (("5000", "7000"), ("8400", "8500"), ("12500", "10000"), ("8500", "8500")):
            clamped = p.eval(f"""(() => {{
              const pr = document.getElementById('calc-sku-price');
              pr.value = {json.dumps(raw_in)};
              pr.dispatchEvent(new Event('change'));
              return pr.value;
            }})()""")
            r.ok(clamped == expected, f"clamp необрезной сосны {raw_in} -> {clamped} (ожидалось {expected})")
        p.eval("document.getElementById('calc-add-sku-btn').click(), true")

        st_pel = select_sku("tp-pellets-8mm-ind")
        r.ok(st_pel["val"] == "12000" and st_pel["ro"] is True, f"pellets input: {st_pel}")
        p.eval("document.getElementById('calc-add-sku-btn').click(), true")

        st_onr = select_sku("tp-22-100-1200")
        r.ok(st_onr["val"] == "" and st_onr["ro"] is False and "по запросу" in st_onr["sum"], f"on_request input: {st_onr}")
        p.eval("document.getElementById('calc-add-sku-btn').click(), true")

        st_rw = select_sku("kr-fankryazh-18")
        r.ok(st_rw["val"] == "" and st_rw["ro"] is False, f"roundwood input: {st_rw}")
        p.eval("document.getElementById('calc-add-sku-btn').click(), true")

        # Нестандартное сечение: сосна ЕВ -> 18 000, сосна сухая -> по запросу, берёза ЕВ -> по запросу
        for sp, mo, expect_pg, expect_price in (
            ("pine", "ev", "pine_edged", 18000),
            ("pine", "trans", "on_request", None),
            ("birch", "ev", "on_request", None),
        ):
            p.eval(f"""(() => {{
              document.getElementById('calc-custom-species').value = {json.dumps(sp)};
              document.getElementById('calc-custom-moisture').value = {json.dumps(mo)};
              document.getElementById('calc-custom-species').dispatchEvent(new Event('change'));
              document.getElementById('calc-add-custom-btn').click();
            }})()""")
            last = p.eval("window.KLPX.getSpec().slice(-1)[0]")
            r.ok(last["priceGroup"] == expect_pg and last["price"] == expect_price,
                 f"нестандарт ({sp}, {mo}): {last}")

        # Проверка переключения НДС 5 % <-> Экспорт 0 % и текста заявки
        rfq_vat = p.eval("window.KLPX.buildRfqSummaryText(null, null).replace(/\\u00a0/g, ' ')")
        r.ok("18 000 ₽/м³" in rfq_vat and "8 500 ₽/м³" in rfq_vat and "12 000 ₽/т" in rfq_vat
             and "по запросу" in rfq_vat, f"текст заявки vat5:\n{rfq_vat}")
        p.eval("window.KLPX.setVatMode('export_vat0'), true")
        rfq_exp = p.eval("window.KLPX.buildRfqSummaryText(null, null).replace(/\\u00a0/g, ' ')")
        r.ok("17 143 ₽/м³" in rfq_exp and "8 095 ₽/м³" in rfq_exp and "12 000 ₽/т" in rfq_exp
             and "только по России" in rfq_exp, f"текст заявки export:\n{rfq_exp}")
        p.assert_no_errors()
    finally:
        p.close()


@test("pricing: миграция устаревшего localStorage (lumber/15000 и удалённый tp-pellets-6mm-svetl)")
def t_pricing_localstorage_migration(r: Runner) -> None:
    p = r.page(1280, 900, mobile=False)
    try:
        legacy = [
            {"uid": "db-50-150-6000", "skuId": "db-50-150-6000", "priceGroup": "lumber", "price": 15000, "m3": 4.5},
            {"uid": "tp-22-100-1200", "skuId": "tp-22-100-1200", "priceGroup": "lumber", "price": 15000, "m3": 3.8},
            {"uid": "db-unedged-25-6000", "skuId": "db-unedged-25-6000", "priceGroup": "lumber", "price": 15000, "m3": 4.0},
            {"uid": "tp-pellets-6mm-svetl", "skuId": "tp-pellets-6mm-svetl", "priceGroup": "pellets", "price": 15000, "m3": 10.0},
            {"uid": "tp-pellets-8mm-ind", "skuId": "tp-pellets-8mm-ind", "priceGroup": "pellets", "price": None, "m3": 10.0},
            {"uid": "c-pine", "custom": True, "title": "Своя сосна", "species": "pine", "moisture": "ev", "priceGroup": "lumber", "price": 15000, "m3": 2.0},
            {"uid": "c-birch", "custom": True, "title": "Своя берёза", "species": "birch", "moisture": "ev", "priceGroup": "lumber", "price": 15000, "m3": 2.0},
        ]
        p.goto(r.url("calculator.html"), settle=0)
        p.eval(f"localStorage.setItem('klpx_truck_spec', {json.dumps(json.dumps(legacy, ensure_ascii=False))}), true")
        p.goto(r.url("calculator.html"), settle=0)
        migrated = p.eval("window.KLPX.getSpec()")
        by_uid = {it["uid"]: it for it in migrated}
        r.ok(len(migrated) == 6, f"дубликат пеллет должен схлопнуться в 6 позиций, получено {len(migrated)}: {migrated}")
        r.ok(by_uid["db-50-150-6000"]["priceGroup"] == "pine_edged" and by_uid["db-50-150-6000"]["price"] == 18000,
             f"db-50-150-6000: {by_uid['db-50-150-6000']}")
        r.ok(by_uid["tp-22-100-1200"]["priceGroup"] == "on_request" and by_uid["tp-22-100-1200"]["price"] is None,
             f"tp-22-100-1200: {by_uid['tp-22-100-1200']}")
        r.ok(by_uid["db-unedged-25-6000"]["priceGroup"] == "pine_unedged" and by_uid["db-unedged-25-6000"]["price"] == 7000,
             f"db-unedged-25-6000: {by_uid['db-unedged-25-6000']}")
        r.ok("tp-pellets-6mm-svetl" not in by_uid and by_uid["tp-pellets-8mm-ind"]["price"] == 12000
             and by_uid["tp-pellets-8mm-ind"]["m3"] == 20.0, f"pellets merge: {by_uid.get('tp-pellets-8mm-ind')}")
        r.ok(by_uid["c-pine"]["priceGroup"] == "pine_edged" and by_uid["c-pine"]["price"] == 18000, f"c-pine: {by_uid['c-pine']}")
        r.ok(by_uid["c-birch"]["priceGroup"] == "on_request" and by_uid["c-birch"]["price"] is None, f"c-birch: {by_uid['c-birch']}")
        p.assert_no_errors()
    finally:
        p.close()


@test("screens: обзорные скриншоты (только с --shots)")
def t_screens(r: Runner) -> None:
    if not r.shots:
        return
    for theme in ("light", "dark"):
        p = r.page(390, 844, dsf=2, theme=theme)
        try:
            p.goto(r.url("tara-pallety.html"))
            r.shot(p, f"mobile-390-top-{theme}")
            p.assert_no_errors()
        finally:
            p.close()
    pm = r.page(390, 844, dsf=2, theme="light")
    try:
        pm.goto(r.url("index.html"))
        pm.eval("document.querySelector('.cards-grid').scrollIntoView({block: 'start', behavior: 'instant'}), true")
        pm.sleep(0.15)
        r.shot(pm, "pricing-mobile-390-index-cards")
        pm.goto(r.url("tara-pallety.html"))
        pm.eval("document.getElementById('pellets').scrollIntoView({block: 'start', behavior: 'instant'}), true")
        pm.sleep(0.15)
        r.shot(pm, "pricing-mobile-390-pellets")
    finally:
        pm.close()
    p = r.page(1920, 1080, mobile=False)
    try:
        p.goto(r.url("tara-pallety.html"))
        r.shot(p, "desktop-1920-top-light")
        p.goto(r.url("doska-brus.html"))
        p.eval("document.getElementById('price-list').scrollIntoView({block: 'start', behavior: 'instant'}), true")
        p.sleep(0.15)
        r.shot(p, "pricing-desktop-1920-doska-table")
        p.goto(r.url("calculator.html"))
        r.shot(p, "pricing-desktop-1920-calculator")
    finally:
        p.close()


# ==============================================================================
# Запуск
# ==============================================================================
def main() -> int:
    ap = argparse.ArgumentParser(description="Браузерные UI-тесты kuzlesprom (меню, кнопка «Наверх», вёрстка)")
    ap.add_argument("--quick", action="store_true", help="пропустить полный аудит вёрстки (slow-тесты)")
    ap.add_argument("--shots", type=Path, default=None, help="папка для скриншотов")
    ap.add_argument("-k", dest="keyword", default="", help="запустить только тесты, в имени которых есть подстрока")
    ap.add_argument("--require-browser", action="store_true", help="считать ошибкой отсутствие браузера")
    args = ap.parse_args()

    if not (DIST / "index.html").is_file():
        print("[FAIL] Нет dist/. Сначала: python -B tools/build_site.py")
        return 1
    exe = find_browser()
    if not exe:
        msg = "не найден Edge/Chrome/Chromium (задайте путь в KLPX_BROWSER)"
        if args.require_browser:
            print(f"[FAIL] {msg}")
            return 1
        print(f"[SKIP] Браузерные тесты пропущены: {msg}")
        return 0

    server, port = QA.start_server(0)
    base = f"http://127.0.0.1:{port}"
    browser = None
    passed, failed = [], []
    t0 = time.monotonic()
    try:
        browser = Browser(exe)
        print(f"Браузер: {browser.version} ({exe})")
        runner = Runner(browser, base, base + QA.SUBFOLDER_PREFIX, args.shots)
        selected = [(n, f, s) for n, f, s in TESTS if args.keyword.lower() in n.lower() and not (args.quick and s)]
        for name, fn, _slow in selected:
            t = time.monotonic()
            before = runner.assertions
            try:
                fn(runner)
                passed.append(name)
                print(f"[PASS] {name}  ({runner.assertions - before} проверок, {time.monotonic() - t:.1f} с)")
            except Exception as exc:  # noqa: BLE001
                failed.append(name)
                detail = str(exc) if isinstance(exc, AssertionError) else traceback.format_exc()
                print(f"[FAIL] {name}  ({time.monotonic() - t:.1f} с)\n    {detail}")
        total_checks = runner.assertions
    finally:
        if browser:
            browser.close()
        server.shutdown()
        server.server_close()

    print()
    print(f"Тестов: {len(passed) + len(failed)}, пройдено: {len(passed)}, с ошибками: {len(failed)}; "
          f"проверок: {total_checks}; время: {time.monotonic() - t0:.0f} с")
    if failed:
        print("ИТОГ: есть ошибки")
        return 1
    print("ИТОГ: все браузерные UI-тесты пройдены")
    return 0


if __name__ == "__main__":
    sys.exit(main())
