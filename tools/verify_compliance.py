#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Автоматическая проверка сборки dist/ (только стандартная библиотека Python 3):
 1. Отсутствие внешних запросов (ч. 5 ст. 18 152-ФЗ).
 2. Работа с диска (file://), целостность ресурсов, встроенные шрифты.
 3. Формы заявок, cookie и реквизиты по 152-ФЗ / 38-ФЗ / ст. 14.5 КоАП.
 4. Подлинные реквизиты, адреса площадок, телефон.
 5. Тексты: заглушки, жаргон, неподтверждённые сведения, слово «фура».
"""

from __future__ import annotations

from html.parser import HTMLParser
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
OWN_DOMAIN = "https://kuzlesprom.ru"

REQUIRED_PAGES = [
    "index.html", "doska-brus.html", "tara-pallety.html", "mebel-stolyarka.html",
    "kruglyak-fankryazh.html", "export-sng.html", "calculator.html",
    "o-predpriyatii.html", "kontakty.html", "privacy.html", "consent.html", "404.html",
]
FORM_PAGES = [
    "index.html", "doska-brus.html", "tara-pallety.html", "mebel-stolyarka.html",
    "kruglyak-fankryazh.html", "export-sng.html", "calculator.html",
    "o-predpriyatii.html", "kontakty.html",
]
CATALOG_PAGES = ["doska-brus.html", "tara-pallety.html", "mebel-stolyarka.html", "export-sng.html"]
REQUIRED_IMAGES = [
    "hero-sawmill-truck.webp", "emblem-256.webp", "emblem-512.png", "cluster-doska-brus.webp",
    "cluster-tara-pallet.webp", "cluster-mebel-birch.webp", "cluster-kruglyak-timber.webp", "cluster-export-cis.webp",
]

URL_RE = re.compile(r"https?://[^\s\"'<>`)\\]+", re.IGNORECASE)


def norm(text: str) -> str:
    return text.replace("\u00a0", " ").replace("\u202f", " ")


class PageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.forms: list[dict] = []
        self._form: dict | None = None
        self.refs: list[str] = []
        self.ext_attr_urls: list[tuple[str, dict, str]] = []
        self.text_chunks: list[str] = []
        self.json_ld: list[str] = []
        self._ld: list[str] | None = None
        self._skip = 0
        self.module_script = False
        self.cookie_btn = False
        self.head_order: list[str] = []
        self._in_head = False

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        if tag == "head":
            self._in_head = True
        if self._in_head:
            if tag == "script" and a.get("src"):
                self.head_order.append("script:" + a["src"] + (":defer" if "defer" in a else ""))
            if tag == "link" and a.get("rel") == "stylesheet":
                self.head_order.append("css:" + a.get("href", ""))
        for key in ("href", "src", "action", "content"):
            val = a.get(key)
            if not val:
                continue
            if re.match(r"https?://", val, re.I):
                self.ext_attr_urls.append((tag, a, val))
            elif key != "content":
                self.refs.append(val)
        if tag == "script":
            t = a.get("type", "").lower()
            if t == "module":
                self.module_script = True
            if t == "application/ld+json":
                self._ld = []
            else:
                self._skip += 1
        if tag == "style":
            self._skip += 1
        if tag == "button" and a.get("id") == "klpx-cookie-manage-btn":
            self.cookie_btn = True
        if tag == "form":
            self._form = {"checkboxes": [], "submits": [], "links": [], "text_inputs": []}
        elif self._form is not None:
            if tag == "input":
                typ = a.get("type", "text").lower()
                if typ == "checkbox":
                    self._form["checkboxes"].append({"name": a.get("name", ""), "checked": "checked" in a})
                else:
                    self._form["text_inputs"].append({"name": a.get("name", ""), "type": typ})
            elif tag == "button" and a.get("type", "submit").lower() == "submit":
                self._form["submits"].append("disabled" in a)
            elif tag == "a" and a.get("href"):
                self._form["links"].append(a["href"])

    def handle_endtag(self, tag):
        if tag == "head":
            self._in_head = False
        if tag == "form" and self._form is not None:
            self.forms.append(self._form)
            self._form = None
        if tag == "script":
            if self._ld is not None:
                self.json_ld.append("".join(self._ld))
                self._ld = None
            elif self._skip:
                self._skip -= 1
        if tag == "style" and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if self._ld is not None:
            self._ld.append(data)
        elif not self._skip:
            self.text_chunks.append(data)


def parse(page: str) -> tuple[str, PageParser]:
    raw = (DIST / page).read_text(encoding="utf-8")
    p = PageParser()
    p.feed(raw)
    return raw, p


# ------------------------------------------------------------------------------
def test_zero_external_leaks() -> list[str]:
    errors = []
    for page in REQUIRED_PAGES:
        if not (DIST / page).is_file():
            continue
        _, p = parse(page)
        for tag, attrs, url in p.ext_attr_urls:
            rel = attrs.get("rel", "")
            prop = attrs.get("property", "")
            ok = (
                (tag == "link" and rel == "canonical" and url.startswith(OWN_DOMAIN + "/"))
                or (tag == "meta" and prop in ("og:url", "og:image") and url.startswith(OWN_DOMAIN + "/"))
                or (tag == "a" and url.startswith("https://yandex.ru/maps/") and "noopener" in rel)
            )
            if not ok:
                errors.append(f"[LEAK] {page}: <{tag}> -> {url}")
        for chunk in p.text_chunks:
            for m in URL_RE.finditer(chunk):
                errors.append(f"[LEAK] {page}: URL в тексте {m.group(0)}")
        for block in p.json_ld:
            for m in URL_RE.finditer(block):
                u = m.group(0)
                if not (u.startswith("https://schema.org") or u.startswith(OWN_DOMAIN + "/")):
                    errors.append(f"[LEAK] {page}: JSON-LD -> {u}")

    for path in sorted(DIST.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in {".css", ".js", ".svg", ".webmanifest"}:
            continue
        rel = path.relative_to(DIST).as_posix()
        text = path.read_text(encoding="utf-8", errors="replace")
        if path.suffix == ".css":
            text = re.sub(r"url\(data:[^)]+\)", "url(data:)", text)
        for m in URL_RE.finditer(text):
            u = m.group(0)
            if rel == "favicon.svg" and u == "http://www.w3.org/2000/svg":
                continue
            errors.append(f"[LEAK] {rel}: {u}")
        for m in re.finditer(r"(?:src|href|url)\s*[=(]\s*[\"']?//[^\s\"'<>)]+", text, re.I):
            errors.append(f"[LEAK] {rel}: protocol-relative {m.group(0)}")
    return errors


def test_offline_and_assets() -> list[str]:
    errors = []
    for page in REQUIRED_PAGES:
        if not (DIST / page).is_file():
            errors.append(f"[MISSING PAGE] {page}")
    for img in REQUIRED_IMAGES:
        f = DIST / "assets" / "img" / img
        if not f.is_file() or f.stat().st_size == 0:
            errors.append(f"[MISSING IMG] {img}")
    for extra in ("robots.txt", "sitemap.xml", "sw.js", "manifest.webmanifest", "favicon.svg"):
        if not (DIST / extra).is_file():
            errors.append(f"[MISSING] {extra}")

    for js in sorted((DIST / "assets" / "js").glob("*.js")):
        if "fetch(" in js.read_text(encoding="utf-8"):
            errors.append(f"[OFFLINE] {js.name}: содержит fetch(")

    css_path = DIST / "assets" / "css" / "site.css"
    css = css_path.read_text(encoding="utf-8") if css_path.is_file() else ""
    if not css:
        errors.append("[CSS] нет dist/assets/css/site.css")
    faces = re.findall(r"@font-face\{[^}]*\}", css)
    if len(faces) < 15:
        errors.append(f"[FONTS] ожидалось 15 встроенных начертаний, найдено {len(faces)}")
    if any("data:font/woff2;base64," not in f for f in faces):
        errors.append("[FONTS] не все шрифты встроены в CSS")
    if "font-display:swap" in css.replace(" ", ""):
        errors.append("[FONTS] font-display: swap вызывает подмену шрифта")
    if "U+20AD-20C0" not in css:
        errors.append("[FONTS] нет набора latin-ext (знак ₽)")
    for m in re.finditer(r"url\(([\"']?)([^\"')]+)\1\)", css):
        target = m.group(2)
        if target.startswith("data:"):
            continue
        if target.startswith("/"):
            errors.append(f"[ROOT PATH] site.css: {target}")
        elif not (css_path.parent / target.split("?")[0]).resolve().is_file():
            errors.append(f"[BROKEN CSS ASSET] {target}")

    for page in REQUIRED_PAGES:
        if not (DIST / page).is_file():
            continue
        raw, p = parse(page)
        if "fetch(" in raw:
            errors.append(f"[OFFLINE] {page}: содержит fetch(")
        if p.module_script:
            errors.append(f"[OFFLINE] {page}: <script type=module>")
        for ref in p.refs:
            if ref.startswith(("mailto:", "tel:", "#")):
                continue
            if ref.startswith("/"):
                errors.append(f"[ROOT PATH] {page}: {ref}")
            elif ref.startswith("./"):
                target = DIST / ref[2:].split("#")[0].split("?")[0]
                if not target.is_file() or target.stat().st_size == 0:
                    errors.append(f"[BROKEN REF] {page}: {ref}")
        order = p.head_order
        boot_idx = next((i for i, x in enumerate(order) if "boot.js" in x), -1)
        css_idx = next((i for i, x in enumerate(order) if x.startswith("css:")), -1)
        if boot_idx == -1 or ":defer" in order[boot_idx] or css_idx == -1 or boot_idx > css_idx:
            errors.append(f"[BOOT] {page}: boot.js должен подключаться в <head> без defer до стилей")
        for i, block in enumerate(p.json_ld):
            try:
                json.loads(block)
            except json.JSONDecodeError as exc:
                errors.append(f"[JSON-LD] {page} #{i}: {exc}")
    return errors


def test_152fz() -> list[str]:
    errors = []
    total = 0
    for page in REQUIRED_PAGES:
        if not (DIST / page).is_file():
            continue
        raw, p = parse(page)
        if "продолжая пользоваться" in raw.lower():
            errors.append(f"[COOKIE] {page}: недопустимая формулировка «продолжая пользоваться»")
        if not p.cookie_btn:
            errors.append(f"[COOKIE] {page}: нет кнопки управления cookie в подвале")
        if page in FORM_PAGES and not p.forms:
            errors.append(f"[FORM] {page}: нет формы заявки")
        for i, f in enumerate(p.forms):
            total += 1
            names = [c["name"] for c in f["checkboxes"]]
            if sorted(names) != ["consent_ads", "consent_pdn"]:
                errors.append(f"[FORM] {page}#{i}: нужны ровно 2 чекбокса consent_pdn и consent_ads, есть {names}")
            if any(c["checked"] for c in f["checkboxes"]):
                errors.append(f"[FORM] {page}#{i}: чекбокс отмечен заранее")
            if "./consent.html" not in f["links"] or "./privacy.html" not in f["links"]:
                errors.append(f"[FORM] {page}#{i}: нет ссылок на согласие и политику")
            if not f["submits"] or not all(f["submits"]):
                errors.append(f"[FORM] {page}#{i}: кнопка отправки должна быть изначально неактивна")
            hp = [t for t in f["text_inputs"] if t["name"] == "website_hp"]
            if not hp or hp[0]["type"] != "text":
                errors.append(f"[FORM] {page}#{i}: скрытое поле website_hp должно быть type=text")
    if total < len(FORM_PAGES):
        errors.append(f"[FORM] ожидалось не меньше {len(FORM_PAGES)} форм, найдено {total}")
    css = (DIST / "assets" / "css" / "site.css").read_text(encoding="utf-8")
    m = re.search(r"\.footer-requisites\s*\{[^}]*font-size:\s*(\d+(?:\.\d+)?)px", css)
    if not m or float(m.group(1)) < 12:
        errors.append("[КоАП] шрифт реквизитов в подвале меньше 12 px")
    return errors


def test_requisites() -> list[str]:
    errors = []
    must = [
        "5819000034", "1025800547410", "05042457", "+7 (84157) 4-23-40", "Захаров Виктор Васильевич",
        "с. Дворики, ул. Индустриальная, стр. 11", "г. Кузнецк, ул. Республики, 15",
        "с. Ясная Поляна, ул. Кирпичная, 1", "info@kuzlesprom.ru", 'data-vat-btn="vat5"', 'data-vat-btn="export_vat0"',
    ]
    for page in REQUIRED_PAGES:
        if not (DIST / page).is_file():
            continue
        raw = norm((DIST / page).read_text(encoding="utf-8"))
        for needle in must:
            if needle not in raw:
                errors.append(f"[REQUISITES] {page}: нет «{needle}»")
        if f'<link rel="canonical" href="{OWN_DOMAIN}/' not in raw:
            errors.append(f"[SEO] {page}: нет canonical на {OWN_DOMAIN}")
    for page in ("index.html", "doska-brus.html"):
        raw_norm = norm((DIST / page).read_text(encoding="utf-8"))
        if "18 000" not in raw_norm:
            errors.append(f"[PRICE] {page}: нет цены сосны обрезной «18 000»")
        if "от 7 000 до 10 000" not in raw_norm:
            errors.append(f"[PRICE] {page}: нет цены сосны необрезной «от 7 000 до 10 000»")
    for page in ("index.html", "tara-pallety.html"):
        raw_norm = norm((DIST / page).read_text(encoding="utf-8"))
        for needle in ("12 000", "45 кг", "биг-бэг", "tp-pellets-8mm-ind"):
            if needle not in raw_norm:
                errors.append(f"[PRICE] {page}: нет обязательного текста пеллет «{needle}»")

    # Запрет устаревших цен и удалённой позиции светлых пеллет 6 мм во всех HTML и в klpx-data.js
    stale_patterns = [
        (r"(?<!\d)15\s*000(?!\d)", "устаревшая цена 15 000"),
        (r"(?<!\d)25\s*000(?!\d)", "устаревшая цена 25 000"),
        (r"tp-pellets-6mm-svetl", "удалённый SKU tp-pellets-6mm-svetl"),
        (r"светл(?:ые|ых|ым|ыми)", "упоминание светлых пеллет"),
        (r"(?<!\d)6\s*мм(?![а-яё])", "упоминание пеллет Ø 6 мм"),
    ]
    for page in REQUIRED_PAGES:
        if not (DIST / page).is_file():
            continue
        raw_norm = norm((DIST / page).read_text(encoding="utf-8"))
        for pat, desc in stale_patterns:
            if re.search(pat, raw_norm, re.I):
                errors.append(f"[PRICE-STALE] {page}: найдена {desc}")

    # Проверка структуры klpx-data.js (53 SKU, группы цен, export_divisor = 1.0 для пеллет)
    data_js_path = DIST / "assets" / "js" / "klpx-data.js"
    data_raw = data_js_path.read_text(encoding="utf-8")
    data_norm = norm(data_raw)
    for pat, desc in stale_patterns:
        if re.search(pat, data_norm, re.I):
            errors.append(f"[PRICE-STALE] klpx-data.js: найдена {desc}")
    m_json = re.search(r"window\.KLPX_DATA\s*=\s*(\{.*\})\s*;", data_raw, re.S)
    if not m_json:
        errors.append("[DATA] klpx-data.js: не удалось разобрать window.KLPX_DATA")
    else:
        data = json.loads(m_json.group(1))
        skus = data.get("skus", [])
        if len(skus) != 53:
            errors.append(f"[DATA] ожидалось 53 SKU, найдено {len(skus)}")
        counts: dict[str, int] = {}
        for s in skus:
            counts[s["price_group"]] = counts.get(s["price_group"], 0) + 1
        expected_counts = {"pine_edged": 14, "pine_unedged": 2, "pellets": 1, "on_request": 29, "roundwood": 7}
        if counts != expected_counts:
            errors.append(f"[DATA] распределение price_group={counts}, ожидалось {expected_counts}")
        by_id = {s["id"]: s for s in skus}
        for must_id in ("db-unedged-25-6000", "db-unedged-50-6000", "tp-pellets-8mm-ind"):
            if must_id not in by_id:
                errors.append(f"[DATA] отсутствует SKU {must_id}")
        if "tp-pellets-6mm-svetl" in by_id:
            errors.append("[DATA] удалённый SKU tp-pellets-6mm-svetl всё ещё в klpx-data.js")
        pel = by_id.get("tp-pellets-8mm-ind")
        if pel and (pel.get("grade") != "Тёмные" or pel.get("price_group") != "pellets" or "45 кг" not in pel.get("dims", "")):
            errors.append(f"[DATA] некорректная карточка пеллет: {pel}")
        pricing = data.get("pricing", {})
        if (pricing.get("pellets") or {}).get("export_divisor") != 1.0:
            errors.append(f"[DATA] для пеллет на экспорт нужен export_divisor=1.0, есть {pricing.get('pellets')}")

    # Проверка JSON-LD Product offers на страницах разделов
    for page in CATALOG_PAGES:
        _, p = parse(page)
        for i, block in enumerate(p.json_ld):
            obj = json.loads(block)
            if obj.get("@type") != "Product":
                continue
            off = obj.get("offers") or {}
            if off.get("@type") == "Offer":
                if off.get("price") not in ("18000", "12000"):
                    errors.append(f"[JSON-LD] {page} #{i}: неожиданная цена Offer {off.get('price')}")
            elif off.get("@type") == "AggregateOffer":
                if off.get("lowPrice") != "7000" or off.get("highPrice") != "10000":
                    errors.append(f"[JSON-LD] {page} #{i}: неожиданный диапазон AggregateOffer {off}")
            else:
                errors.append(f"[JSON-LD] {page} #{i}: некорректный тип offers {off.get('@type')}")
        if page in ("mebel-stolyarka.html", "export-sng.html", "kruglyak-fankryazh.html"):
            if any(json.loads(b).get("@type") == "Product" for b in p.json_ld):
                errors.append(f"[JSON-LD] {page}: не должно быть ценовых Product Offer для раздела «по запросу»")

    tara = (DIST / "tara-pallety.html").read_text(encoding="utf-8")
    if "tp-pellets-8mm-ind" not in tara:
        errors.append("[CATALOG] tara-pallety.html: нет пеллет tp-pellets-8mm-ind")
    doska = (DIST / "doska-brus.html").read_text(encoding="utf-8")
    if "db-house-145-145-6000" not in doska or "db-planed-45-145-6000" not in doska:
        errors.append("[CATALOG] doska-brus.html: нет строганой доски или стенового бруса")
    if "db-unedged-25-6000" not in doska or "db-unedged-50-6000" not in doska:
        errors.append("[CATALOG] doska-brus.html: нет необрезной сосновой доски")
    contacts = (DIST / "kontakty.html").read_text(encoding="utf-8")
    if contacts.count("https://yandex.ru/maps/") < 3:
        errors.append("[CONTACTS] kontakty.html: нужны ссылки на карты для трёх площадок")
    return errors


FORBIDDEN = [
    (r"(?<![а-яё])(?:евро)?фур(?:а|ы|е|у|ой|ам|ами|ах)?(?![а-яё])", "слово «фура»"),
    (r"кластер", "жаргон «кластер»"),
    (r"(?<![а-яё])хаб(?![а-яё])", "жаргон «хаб»"),
    (r"\bjit\b", "жаргон JIT"),
    (r"шлюз", "жаргон «шлюз»"),
    (r"сборщик", "жаргон «сборщик»"),
    (r"заглушк", "заглушка"),
    (r"xxxx", "заглушка XXXX"),
    (r"\[заполнить", "маркер [ЗАПОЛНИТЬ"),
    (r"lorem", "lorem ipsum"),
    (r"\b(?:todo|fixme)\b", "TODO/FIXME"),
    (r"1006657314", "номер СФР выдан за советский госучёт"),
    (r"27\.06\.1991|27 июня 1991", "неподтверждённая дата 1991"),
    (r"(?<!\d)1928(?!\d)", "неподтверждённый год 1928"),
    (r"94,5", "неподтверждённая доля капитала"),
    (r"14,2\s*млн", "неподтверждённый складской запас"),
    (r"45\s*штатных", "неточная численность"),
    (r"5-41-00|375-58-19", "выдуманный телефон"),
    (r"lespromkhoz-kuznetsky", "выдуманный домен"),
    (r"vat22|no_vat|ндс 22", "режим НДС 22 % недопустим при УСН с 5 %"),
    (r"глонасс 100", "неподтверждённое «ГЛОНАСС 100%»"),
    (r"(?<![\d–-])[0-3] сорт", "сорт без окончания («1-й сорт»)"),
    (r"свеж\. лесозаг|трансп\.|нестандарт\.", "сокращения в тексте"),
    (r"выручк", "упоминание выручки"),
    (r"64[,.]5\s*млн", "упоминание выручки 64,5 млн"),
    (r"revenue_2025", "поле revenue_2025"),
    (r"бухгалтерск[а-яё]+\s+отч[её]тност", "упоминание бухотчётности"),
    (r"слабовидящ", "устаревшая версия для слабовидящих"),
    (r"klpx_a11y_mode|data-a11y", "устаревший ключ/атрибут a11y"),
    (r"calc-export-json-btn|скачать\s+\.json", "удалённая кнопка JSON"),
    (r"(?<![а-яё])(?:купили|выкупили|покупк[аиеуой]|приобрели|поглощени[еяю])(?![а-яё])", "упоминание покупки/поглощения"),
    (r"[•·]", "символ буллита • или ·"),
]


def test_design_and_requirements() -> list[str]:
    errors = []
    css_path = DIST / "assets" / "css" / "site.css"
    css = css_path.read_text(encoding="utf-8") if css_path.is_file() else ""
    if 'html[data-theme="dark"]' not in css:
        errors.append("[THEME] нет стилей тёмной темы html[data-theme=\"dark\"] в site.css")
    if ".klpx-brand-seal" not in css:
        errors.append("[LOGO] нет стилей круглого значка .klpx-brand-seal в site.css")

    for page in REQUIRED_PAGES:
        if not (DIST / page).is_file():
            continue
        raw = (DIST / page).read_text(encoding="utf-8")
        if "klpx-brand-seal" not in raw or "emblem-256.webp" not in raw:
            errors.append(f"[LOGO] {page}: отсутствует круглый логотип-значок emblem-256.webp")
        if "js-theme-toggle" not in raw:
            errors.append(f"[THEME] {page}: отсутствует кнопка переключателя темы .js-theme-toggle")

    for hist_page in ("index.html", "o-predpriyatii.html"):
        raw = norm((DIST / hist_page).read_text(encoding="utf-8"))
        if "Двориковский леспромхоз" not in raw:
            errors.append(f"[HISTORY] {hist_page}: нет упоминания Двориковского леспромхоза")

    calc_raw = (DIST / "calculator.html").read_text(encoding="utf-8")
    if "calc-actions-panel" not in calc_raw or "calc-side" not in calc_raw:
        errors.append("[CALC] calculator.html: кнопки действий не перенесены в правую колонку (.calc-side / .calc-actions-panel)")
    if '<span class="eskd-code">Калькулятор' in calc_raw:
        errors.append("[BADGE] calculator.html: зелёная плашка «Калькулятор загрузки» должна быть удалена")

    for clean_page in ("o-predpriyatii.html", "kontakty.html"):
        c_raw = (DIST / clean_page).read_text(encoding="utf-8")
        if 'class="eskd-code"' in c_raw:
            errors.append(f"[BADGE] {clean_page}: не должно оставаться зелёных плашек .eskd-code")

    doska_raw = norm((DIST / "doska-brus.html").read_text(encoding="utf-8"))
    if '<span class="eskd-code">ГОСТ 8486-86</span>' not in doska_raw:
        errors.append("[BADGE] doska-brus.html: плашка должна содержать только «ГОСТ 8486-86»")

    p404 = (DIST / "404.html").read_text(encoding="utf-8")
    if 'href="tel:+78415742340"' not in p404 or "noindex" not in p404:
        errors.append("[404] 404.html: нужна кнопка звонка tel:+78415742340 и meta noindex")

    sitemap = (DIST / "sitemap.xml").read_text(encoding="utf-8")
    if "404.html" in sitemap:
        errors.append("[SEO] sitemap.xml не должен содержать 404.html")

    if not (DIST / ".nojekyll").is_file():
        errors.append("[PAGES] отсутствует файл dist/.nojekyll для GitHub Pages")

    errors += _check_mobile_menu_and_to_top(css)
    return errors


def _check_mobile_menu_and_to_top(css: str) -> list[str]:
    """Мобильное меню «три бревна», кнопка «Наверх» и защита от выхода вёрстки за рамки."""
    errors = []
    js_path = DIST / "assets" / "js" / "app.js"
    js = js_path.read_text(encoding="utf-8") if js_path.is_file() else ""

    css_required = {
        ".klpx-burger": "кнопка-бургер",
        "@keyframes klpx-burger-glow": "медленное свечение бургера",
        "@keyframes klpx-logs-glow": "свечение брёвен",
        "animation: klpx-burger-glow 3.6s ease-in-out infinite": "медленный цикл свечения 3.6 с",
        ".klpx-nav-layer": "слой выезжающей панели",
        "html.is-nav-open .klpx-nav": "открытое состояние панели",
        ".klpx-nav-backdrop": "затемнение вне панели",
        ".klpx-to-top.is-visible": "видимое состояние кнопки «Наверх»",
        "width: 3.75rem": "гармонично крупный диаметр кнопки «Наверх» на десктопе",
        "min-width: 54px": "минимальный диаметр кнопки «Наверх» на ноутбуках",
        "rgba(250, 247, 240, 0.70)": "полупрозрачность кнопки «Наверх» на десктопе",
        "rgba(250, 247, 240, 0.66)": "полупрозрачность кнопки «Наверх» на мобильных",
        "width: 56px": "увеличенный диаметр кнопки «Наверх» на мобильных",
        "right: calc(20px": "отступ кнопки «Наверх» от правого края на мобильных",
        "bottom: calc(52px": "подъём кнопки «Наверх» под большой палец на мобильных",
        "width: fit-content": "динамическая ширина мобильного меню по длине текста",
        "rgba(26, 58, 42, 0.88)": "лёгкая прозрачность выезжающего меню",
        "touch-action: pan-y": "защита жестов прокрутки внутри меню",
        "calc(1ch +": "сейф-марджин текста справа в 1 символ от самой длинной строки",
        "@media (hover: none) and (pointer: coarse)": "защита от залипания hover только для сенсорных экранов",
        ".cookie-banner:not([hidden]) ~ .klpx-to-top.is-visible": "кнопка «Наверх» не перекрывает cookie-баннер",
        "prefers-reduced-motion: reduce": "уважение к prefers-reduced-motion",
        "@media (max-width: 680px)": "мобильная точка 680 px",
        "text-overflow: ellipsis": "многоточие для однострочных элементов",
        "grid-template-columns: minmax(0, 1fr)": "колонки, не растягиваемые содержимым",
    }
    for needle, label in css_required.items():
        if needle not in css:
            errors.append(f"[MENU] site.css: нет «{needle}» ({label})")
    if re.search(r"@media\s*\(\s*hover\s*:\s*none\s*\)\s*\{", css):
        errors.append("[TOTOP] site.css: голый @media (hover: none) ломает :hover на Linux без аппаратной мыши — используйте and (pointer: coarse)")
    # Таблицы: .sr-only внутри .table-wrap не должны расширять страницу на телефоне
    m = re.search(r"\.table-wrap\s*\{([^}]*)\}", css)
    if not m or "position: relative" not in m.group(1):
        errors.append("[LAYOUT] site.css: .table-wrap без position: relative — скрытые подписи расширяют страницу")
    # Мобильная панель не должна быть просто fixed + translate без обрезающего слоя
    mobile = css[css.find("@media (max-width: 680px)"):]
    layer = re.search(r"\.klpx-nav-layer\s*\{([^}]*)\}", mobile)
    if not layer or "overflow: hidden" not in layer.group(1) or "position: fixed" not in layer.group(1):
        errors.append("[MENU] site.css: слой .klpx-nav-layer на телефоне должен быть fixed + overflow: hidden")

    for needle, label in {
        "function initMobileNav()": "логика мобильного меню",
        "function initScrollTop()": "логика кнопки «Наверх»",
        'var MOBILE_NAV_QUERY = "(max-width: 680px)"': "та же точка 680 px, что в CSS",
        "initMobileNav();": "вызов initMobileNav",
        "initScrollTop();": "вызов initScrollTop",
        '"Escape"': "закрытие меню по Esc",
        "behavior: reduce ? \"instant\" : \"smooth\"": "плавная прокрутка наверх с учётом reduced-motion",
        '"touchstart"': "начало свайпа закрытия меню",
        '"touchmove"': "отслеживание свайпа закрытия меню",
        '"touchend"': "завершение свайпа закрытия меню",
        '"touchcancel"': "отмена свайпа закрытия меню",
        "MAX_SLOPE": "отсечение косых касаний при свайпе меню",
        "klpx:statechange": "пересчёт порога кнопки «Наверх» при изменении контента",
    }.items():
        if needle not in js:
            errors.append(f"[MENU] app.js: нет «{needle}» ({label})")

    for page in REQUIRED_PAGES:
        if not (DIST / page).is_file():
            continue
        raw = (DIST / page).read_text(encoding="utf-8")
        if raw.count('class="klpx-burger js-nav-toggle"') != 1:
            errors.append(f"[MENU] {page}: должна быть ровно одна кнопка-бургер")
        if 'aria-controls="klpx-main-nav"' not in raw or 'aria-expanded="false"' not in raw:
            errors.append(f"[MENU] {page}: у бургера нет aria-controls/aria-expanded")
        if raw.count('id="klpx-main-nav"') != 1 or raw.count("<nav") != 1:
            errors.append(f"[MENU] {page}: меню должно быть одно (одна <nav id=\"klpx-main-nav\">)")
        if raw.count('class="log-cut"') != 3:
            errors.append(f"[MENU] {page}: в иконке бургера должно быть три бревна")
        if 'cx="22" cy="12"' not in raw:
            errors.append(f"[MENU] {page}: среднее бревно иконки должно быть сдвинуто (штабель)")
        if 'class="klpx-nav-close js-nav-close"' not in raw or 'class="klpx-nav-backdrop js-nav-close"' not in raw:
            errors.append(f"[MENU] {page}: нет крестика или затемнения для закрытия меню")
        if raw.count('class="klpx-to-top js-to-top"') != 1:
            errors.append(f"[TOTOP] {page}: должна быть ровно одна кнопка «Наверх»")
        banner_pos = raw.find('id="klpx-cookie-banner"')
        top_pos = raw.find('class="klpx-to-top js-to-top"')
        if banner_pos == -1 or top_pos < banner_pos:
            errors.append(f"[TOTOP] {page}: кнопка «Наверх» должна идти после cookie-баннера (CSS-селектор ~)")
        strip = raw[raw.find('class="klpx-topstrip"'):raw.find('<header class="klpx-header"')]
        if "Ясная Поляна" in norm(strip) or "Дворики" in norm(strip):
            errors.append(f"[TOPSTRIP] {page}: в верхней полосе осталась строка «Кузнецк, Дворики, Ясная Поляна»")
    tara = norm((DIST / "tara-pallety.html").read_text(encoding="utf-8"))
    if "древесины)</option>" in tara:
        errors.append("[LAYOUT] tara-pallety.html: подписи «Тип поддона» не сокращены")
    return errors


def test_texts() -> list[str]:
    errors = []
    targets = [DIST / p for p in REQUIRED_PAGES] + [
        DIST / "assets" / "js" / n for n in ("klpx-data.js", "app.js", "calculator.js", "config.js")
    ]
    for path in targets:
        if not path.is_file():
            continue
        text = norm(path.read_text(encoding="utf-8")).lower()
        for pattern, label in FORBIDDEN:
            m = re.search(pattern, text)
            if m:
                ctx = text[max(0, m.start() - 30): m.end() + 30].replace("\n", " ")
                errors.append(f"[TEXT] {path.name}: {label} … «{ctx}»")
    return errors


def main() -> int:
    if not DIST.is_dir():
        print("[FAIL] нет dist/. Запустите python -B tools/build_site.py")
        return 1
    suites = [
        ("1. Нет внешних запросов (152-ФЗ, ч. 5 ст. 18)", test_zero_external_leaks),
        ("2. Работа с диска, ресурсы и встроенные шрифты", test_offline_and_assets),
        ("3. Формы, cookie и реквизиты по 152-ФЗ / 38-ФЗ / КоАП", test_152fz),
        ("4. Подлинные реквизиты, адреса и телефон", test_requisites),
        ("5. Тексты без заглушек, жаргона и неподтверждённых сведений", test_texts),
        ("6. Логотип-значок, тёмная тема, калькулятор, история и 404", test_design_and_requirements),
    ]
    all_errors = []
    for title, fn in suites:
        errs = fn()
        if errs:
            print(f"[FAIL] {title} ({len(errs)})")
            for err in errs:
                print("   ", err)
        else:
            print(f"[PASS] {title}")
        all_errors.extend(errs)
    if all_errors:
        print(f"\nИТОГ: ошибок — {len(all_errors)}")
        return 1
    print("\nИТОГ: все проверки пройдены (0 замечаний)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
