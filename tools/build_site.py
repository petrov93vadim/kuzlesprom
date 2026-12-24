#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Статический сборщик сайта ООО «Леспромхоз „Кузнецкий“» (kuzlesprom.ru).
Только стандартная библиотека Python 3. Результат — папка dist/:
11 HTML-страниц, единый CSS со встроенными шрифтами, скрипты, изображения,
sw.js, manifest.webmanifest, robots.txt и sitemap.xml.
"""

from __future__ import annotations

import base64
import hashlib
import html
import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src" / "assets"
DIST = ROOT / "dist"

sys.path.insert(0, str(Path(__file__).resolve().parent))
import site_data as SD  # noqa: E402
import svg_assets as SVG  # noqa: E402

NBSP = "\u00a0"
BUILD_HASH = "dev"  # вычисляется в main() по содержимому ресурсов


# ------------------------------------------------------------------------------
# Вспомогательные функции
# ------------------------------------------------------------------------------
def e(text: object) -> str:
    return html.escape(str(text), quote=True)


def num_fmt(val: int | float) -> str:
    return f"{int(round(val)):,}".replace(",", NBSP)


def rub(val: int | float) -> str:
    return num_fmt(val) + NBSP + "₽"


def price_label(sku: dict) -> str:
    pg = sku["price_group"]
    if pg == "pine_edged":
        return f"{rub(SD.PINE_EDGED_PRICE)}/м³"
    if pg == "pine_unedged":
        return f"от {num_fmt(SD.PINE_UNEDGED_PRICE_MIN)} до {rub(SD.PINE_UNEDGED_PRICE_MAX)}/м³"
    if pg == "pellets":
        return f"{rub(SD.PELLETS_PRICE_TON)}/т"
    return "по запросу"


def sku_by_id(sku_id: str) -> dict:
    for s in SD.SKUS:
        if s["id"] == sku_id:
            return s
    raise KeyError(sku_id)


def skus_for(cluster: str) -> list[dict]:
    return [s for s in SD.SKUS if s["cluster"] == cluster]


def asset(path: str) -> str:
    return f"{path}?v={BUILD_HASH}"


def page_url(filename: str) -> str:
    return f"{SD.SITE_URL}/" if filename == "index.html" else f"{SD.SITE_URL}/{filename}"


# ------------------------------------------------------------------------------
# Типограф: неразрывные пробелы в текстовых узлах (не трогает теги и скрипты)
# ------------------------------------------------------------------------------
_SPLIT_RE = re.compile(r"(<script\b.*?</script>|<style\b.*?</style>|<[^>]+>)", re.S | re.I)
_UNIT_RE = re.compile(r"(?<=\d) (?=(?:м³|м²|мм|см|км|кг|т|₽|%|шт|м|ч)(?![А-Яа-яЁё\w]))")
_THOUSANDS_RE = re.compile(r"(?<=\d) (?=\d{3}(?!\d))")
_SHORT_RE = re.compile(
    r"(?<![\w-])(в|во|с|со|к|ко|о|об|у|и|а|на|по|до|от|из|за|не|но|для|при|без|под|над|или|№|ГОСТ|ТН|ВЭД)( )",
    re.I,
)
_DASH_RE = re.compile(r" — ")


def typograph_text(chunk: str) -> str:
    chunk = _THOUSANDS_RE.sub(NBSP, chunk)
    chunk = _UNIT_RE.sub(NBSP, chunk)
    chunk = _SHORT_RE.sub(lambda m: m.group(1) + NBSP, chunk)
    chunk = _DASH_RE.sub(NBSP + "— ", chunk)
    return chunk


def typograph_html(doc: str) -> str:
    parts = _SPLIT_RE.split(doc)
    out = []
    for part in parts:
        if not part:
            continue
        if part.startswith("<"):
            out.append(part)
        else:
            out.append(typograph_text(part))
    return "".join(out)


# ------------------------------------------------------------------------------
# Общие блоки
# ------------------------------------------------------------------------------
def render_heritage_section(full: bool = True, show_badge: bool = True) -> str:
    c = SD.COMPANY
    cards = "".join(
        f"""<article class="heritage-card">
  <span class="heritage-period">{e(b['period'])}</span>
  <div class="heritage-tag">{e(b['tag'])}</div>
  <h3>{e(b['title'])}</h3>
  <p>{e(b['text'])}</p>
</article>"""
        for b in SD.HERITAGE_BLOCKS
    )
    more = "" if full else '<p style="margin:14px 0 0;"><a class="btn btn-sm" href="./o-predpriyatii.html">Подробнее о предприятии</a></p>'
    code_badge = '<span class="eskd-code">История предприятия</span>\n        ' if show_badge else ""
    return f"""<section class="section" id="heritage">
  <div class="eskd-box">
    <div class="eskd-header">
      <div>
        {code_badge}<h2>Кузнецкий и Двориковский леспромхозы: история с 1930-х годов</h2>
      </div>
      {SVG.otc_stamp_svg("heritage")}
    </div>
    <p class="section-lead">{e(c['legal_name'])} объединяет исторические традиции и производственную базу Кузнецкого и Двориковского леспромхозов Кузнецкого района Пензенской области. Сегодня единое предприятие работает на трёх площадках: в г. Кузнецке, с. Дворики и с. Ясная Поляна.</p>
    <div class="heritage-grid">{cards}</div>
    {more}
  </div>
</section>"""


def render_sites_grid() -> str:
    cards = "".join(
        f"""<article class="site-card">
  <div class="heritage-tag">{e(s['label'])}</div>
  <h3>{e(s['title'])}</h3>
  <p class="site-address">{e(s['address'])}</p>
  <p>{e(s['role'])}</p>
  <a class="btn btn-sm" href="{e(s['map_url'])}" target="_blank" rel="noopener noreferrer">Открыть в Яндекс Картах</a>
</article>"""
        for s in SD.PRODUCTION_SITES
    )
    return f'<div class="sites-grid">{cards}</div>'


def render_rfq_form(form_id: str, heading: str, default_region: str = "", show_badge: bool = True) -> str:
    c = SD.COMPANY
    badge = SD.VAT_MODES[SD.DEFAULT_TAX_MODE]["badge"]
    code_badge = '<span class="eskd-code">Заявка на расчёт</span>\n        ' if show_badge else ""
    return f"""<section class="section" id="{e(form_id)}">
  <div class="eskd-box">
    <div class="eskd-header">
      <div>
        {code_badge}<h2>{e(heading)}</h2>
      </div>
      <span class="vat-status-pill js-vat-pill">{e(badge)}</span>
    </div>
    <p>Подготовим коммерческое предложение с ценой и сроками отгрузки. Позиции из калькулятора прикладываются к заявке автоматически. Если удобнее голосом — звоните: <a href="tel:{e(c['phone_tel'])}">{e(c['phone'])}</a>.</p>
    <form data-rfq-form="true" novalidate>
      <div class="hp-trap" aria-hidden="true">
        <label>Сайт организации <input type="text" name="website_hp" tabindex="-1" autocomplete="off" value=""></label>
      </div>
      <div class="rfq-grid">
        <label class="rfq-field">
          <span>Имя и должность *</span>
          <input class="input" type="text" name="contact_name" required autocomplete="name" placeholder="Например: Алексей Петрович, снабженец">
        </label>
        <label class="rfq-field">
          <span>Телефон или рабочий e-mail *</span>
          <input class="input" type="text" name="contact_channel" required autocomplete="tel" placeholder="+7 900 000-00-00 или name@company.ru">
        </label>
        <label class="rfq-field">
          <span>Компания или ИНН</span>
          <input class="input" type="text" name="company_inn" autocomplete="organization" placeholder="Необязательно">
        </label>
        <label class="rfq-field">
          <span>Город доставки</span>
          <input class="input" type="text" name="delivery_region" value="{e(default_region)}" placeholder="Например: Самара или самовывоз">
        </label>
        <label class="rfq-field rfq-field-full">
          <span>Что нужно</span>
          <textarea class="input" name="spec_comment" rows="3" placeholder="Сечения, порода, сорт, влажность, объём и желаемые сроки"></textarea>
        </label>
      </div>

      <div class="consent-stack">
        <label class="consent-item">
          <input type="checkbox" name="consent_pdn" required>
          <span>Даю согласие {e(c['legal_name'])} (ИНН {e(c['inn'])}, ОГРН {e(c['ogrn'])}) на обработку моих персональных данных на условиях <a href="./consent.html">Согласия на обработку персональных данных</a> для расчёта стоимости и подготовки коммерческого предложения. С <a href="./privacy.html">Политикой обработки персональных данных</a> ознакомлен(а).</span>
        </label>
        <label class="consent-item">
          <input type="checkbox" name="consent_ads">
          <span>Согласен(на) получать сообщения об актуальных ценах и наличии продукции.</span>
        </label>
      </div>

      <div class="alert-box is-danger rfq-form-error" data-rfq-error hidden role="alert"></div>

      <div class="form-actions">
        <button type="submit" class="btn btn-primary" disabled>Отправить заявку</button>
        <a href="./calculator.html" class="btn">Открыть калькулятор</a>
      </div>
    </form>
  </div>
</section>"""


def render_sku_table(skus: list[dict], title: str) -> str:
    badge = SD.VAT_MODES[SD.DEFAULT_TAX_MODE]["badge"]
    rows = []
    for s in skus:
        unit = s["unit"]
        if unit == "т":
            pcs, pack, truck = "—", "45 кг / биг-бэг", f"до {s['truck_max_m3']:.0f} т"
        else:
            pcs = f"{s['pcs_m3']:.1f}".replace(".", ",")
            pack = f"{s['pack_m3']:.2f} м³".replace(".", ",")
            truck = f"до {s['truck_max_m3']:.1f} м³".replace(".", ",")
        rows.append(
            f"""<tr data-grade-group="{e(s['grade_group'])}" data-moisture="{e(s['moisture'])}">
  <td><strong>{e(s['kind'])}</strong><br><span class="mono sku-dims">{e(s['dims'])}</span><br><span class="sku-note">{e(s['note'])}</span></td>
  <td>{e(s['species_label'])}<br><span class="badge">{e(s['gost'])}</span> <span class="badge badge-gold">{e(s['grade'])}</span></td>
  <td>{e(s['moisture_label'])}</td>
  <td class="mono">{e(pcs)}</td>
  <td class="mono">{e(pack)}</td>
  <td class="mono">{e(truck)}</td>
  <td class="price-cell" data-price-sku="{e(s['id'])}">{e(price_label(s))}</td>
  <td class="no-print"><button type="button" class="btn btn-sm btn-pine" data-add-sku="{e(s['id'])}" data-add-m3="{s['pack_m3']}">В расчёт</button></td>
</tr>"""
        )
    return f"""<div class="eskd-box" id="price-list">
  <div class="eskd-header">
    <div>
      <span class="eskd-code">Прайс-лист</span>
      <h2>{e(title)}</h2>
    </div>
    <span class="vat-status-pill js-vat-pill">{e(badge)}</span>
  </div>
  <div class="filter-bar no-print">
    <label>
      <span>Поиск по размеру, ГОСТ или назначению</span>
      <input type="search" id="filter-search" class="input" placeholder="Например: 50×150">
    </label>
    <label>
      <span>Сорт</span>
      <select id="filter-grade" class="input">
        <option value="all">Все сорта</option>
        <option value="0-1">Отборный (0–1-й, АВ)</option>
        <option value="1">1-й сорт</option>
        <option value="2-3">2–3-й сорт</option>
        <option value="other">Прочее</option>
      </select>
    </label>
    <label>
      <span>Влажность</span>
      <select id="filter-moisture" class="input">
        <option value="all">Любая</option>
        <option value="ev">Естественная</option>
        <option value="trans">Транспортная сушка</option>
        <option value="dry">Камерная сушка</option>
      </select>
    </label>
    <div id="filter-count" class="mono filter-count"></div>
  </div>
  <div class="table-wrap">
    <table class="spec-table" id="sku-catalog-table">
      <thead>
        <tr>
          <th>Наименование и размер</th>
          <th>Порода, ГОСТ, сорт</th>
          <th>Влажность</th>
          <th>Штук в 1 м³</th>
          <th>Пакет</th>
          <th>В одну машину</th>
          <th>Цена</th>
          <th class="no-print"><span class="sr-only">Действие</span></th>
        </tr>
      </thead>
      <tbody>{"".join(rows)}</tbody>
    </table>
  </div>
  <p class="table-note">Согласованные цены при отгрузке с площадки (с НДС 5 %): пиломатериал сосна обрезной любого сечения (естественной влажности) — {rub(SD.PINE_EDGED_PRICE)}/м³, сосна необрезной — от {num_fmt(SD.PINE_UNEDGED_PRICE_MIN)} до {rub(SD.PINE_UNEDGED_PRICE_MAX)}/м³, топливные гранулы (пеллеты) тёмные Ø 8 мм из хвои — {rub(SD.PELLETS_PRICE_TON)}/т (на экспорт — также {rub(SD.PELLETS_PRICE_TON)}/т). Тарная доска, сушка и остальные позиции — по запросу. Информация на сайте не является публичной офертой (ст. 437 ГК РФ).</p>
</div>"""


def render_route_explorer(show_badge: bool = True) -> str:
    btns = "".join(
        f"""<button type="button" class="route-btn" data-route-select="{e(r['id'])}">
  <strong>{e(r['city'])}</strong><br>
  <span class="mono route-meta">≈{r['distance_km']} км, {e(r['eta_days'])}</span>
</button>"""
        for r in SD.M5_ROUTES
    )
    code_badge = '<span class="eskd-code">Доставка</span>\n      ' if show_badge else ""
    return f"""<div class="eskd-box" id="m5-route-explorer">
  <div class="eskd-header">
    <div>
      {code_badge}<h2>Куда мы возим продукцию</h2>
    </div>
    <a href="./kontakty.html" class="btn btn-sm">Адреса площадок</a>
  </div>
  <div class="m5-grid">
    <div>
      {SVG.m5_corridor_map_svg()}
      <p class="table-note">Расстояния указаны от Кузнецка по автодорогам, приблизительно. Стоимость доставки рассчитываем под конкретный маршрут и объём.</p>
    </div>
    <div>
      <div class="route-list">{btns}</div>
      <div class="route-detail-card" aria-live="polite">
        <strong id="route-detail-title">Кузнецк, Пенза и область</strong>
        <p id="route-detail-meta" class="mono route-meta"></p>
        <p id="route-detail-note"></p>
      </div>
    </div>
  </div>
</div>"""


# ------------------------------------------------------------------------------
# Каркас страницы
# ------------------------------------------------------------------------------
def render_page(filename: str, page_id: str, title: str, description: str,
                breadcrumbs: list[tuple[str, str]], body_html: str, json_ld: list[dict],
                extra_head: str = "") -> str:
    c = SD.COMPANY
    nav = "".join(
        f'<li><a class="klpx-nav-link{" is-active" if it["id"] == page_id else ""}" href="{e(it["href"])}"'
        f'{" aria-current=\"page\"" if it["id"] == page_id else ""}>{e(it["label"])}</a></li>'
        for it in SD.NAV_ITEMS
    )
    bc_items = ['<li><a href="./index.html">Главная</a></li>']
    bc_ld = [{"@type": "ListItem", "position": 1, "name": "Главная", "item": page_url("index.html")}]
    for idx, (label, href) in enumerate(breadcrumbs, start=2):
        bc_items.append(f'<li><a href="{e(href)}">{e(label)}</a></li>')
        bc_ld.append({"@type": "ListItem", "position": idx, "name": label, "item": page_url(href.lstrip("./"))})
    all_ld = [{"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": bc_ld}] + json_ld
    ld_html = "\n".join(
        f'<script type="application/ld+json">{json.dumps(o, ensure_ascii=False)}</script>' for o in all_ld
    )
    canonical = page_url(filename)
    vat_buttons = "".join(
        f'<button type="button" class="vat-btn" data-vat-btn="{e(k)}" aria-pressed="{"true" if k == SD.DEFAULT_TAX_MODE else "false"}">{e(v["label"])}</button>'
        for k, v in SD.VAT_MODES.items()
    )
    hours = f"<span>{e(c['work_hours'])}</span>" if c["work_hours"] else ""
    sites_footer = "".join(f"<li>{e(s['title'])}: {e(s['address'])}</li>" for s in SD.PRODUCTION_SITES)

    doc = f"""<!DOCTYPE html>
<html lang="ru">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{e(title)}</title>
  <meta name="description" content="{e(description)}">
  <meta name="theme-color" content="#1A3A2A">{extra_head}
  <link rel="canonical" href="{e(canonical)}">
  <meta property="og:type" content="website">
  <meta property="og:locale" content="ru_RU">
  <meta property="og:site_name" content="{e(c['brand'])}">
  <meta property="og:title" content="{e(title)}">
  <meta property="og:description" content="{e(description)}">
  <meta property="og:url" content="{e(canonical)}">
  <meta property="og:image" content="{e(SD.SITE_URL)}/assets/img/hero-sawmill-truck.webp">
  <link rel="icon" type="image/svg+xml" href="./favicon.svg">
  <link rel="manifest" href="./manifest.webmanifest">
  <script src="{asset('./assets/js/boot.js')}"></script>
  <link rel="stylesheet" href="{asset('./assets/css/site.css')}">
  {ld_html}
  <script defer src="{asset('./assets/js/config.js')}"></script>
  <script defer src="{asset('./assets/js/klpx-data.js')}"></script>
  <script defer src="{asset('./assets/js/app.js')}"></script>
  <script defer src="{asset('./assets/js/calculator.js')}"></script>
</head>
<body>
  <a class="skip-link" href="#main-content">Перейти к содержанию</a>

  <div class="klpx-topstrip">
    <div class="container klpx-topstrip-inner">
      <div class="klpx-topstrip-meta">
        <span>Пензенская область, Кузнецкий район</span>
        {hours}
      </div>
      <div class="klpx-topstrip-meta">
        <a href="mailto:{e(c['email'])}">{e(c['email'])}</a>
        <button type="button" class="klpx-theme-btn js-theme-toggle" aria-pressed="false" aria-label="Переключить тему оформления">
          {SVG.theme_toggle_icons_svg()}
          <span class="js-theme-label">Тёмная тема</span>
        </button>
      </div>
    </div>
  </div>

  <header class="klpx-header">
    <div class="container klpx-header-inner">
      <a class="klpx-brand-link" href="./index.html" aria-label="Леспромхоз «Кузнецкий» — на главную">
        <span class="klpx-brand-seal" aria-hidden="true">
          <img class="klpx-brand-seal-img" src="./assets/img/emblem-256.webp" alt="" width="80" height="80" decoding="async">
        </span>
        <span class="klpx-brand-plate">
          <span class="klpx-brand-ribbon">
            <span class="klpx-brand-title">КУЗНЕЦКИЙ</span>
            <span class="klpx-brand-title">ЛЕСПРОМХОЗ</span>
          </span>
          <span class="klpx-brand-sub">ПЕНЗЕНСКАЯ ОБЛ., ТРАССА М-5 «УРАЛ»</span>
        </span>
      </a>
      <button type="button" class="klpx-burger js-nav-toggle" aria-controls="klpx-main-nav" aria-expanded="false" aria-label="Открыть меню разделов">
        {SVG.burger_logs_svg()}
      </button>
      <div class="header-phone">
        <a class="header-phone-number" href="tel:{e(c['phone_tel'])}">{e(c['phone'])}</a>
        <span class="header-phone-caption">Отдел продаж: {e(c['phone_contact'])}</span>
      </div>
      <div class="klpx-header-controls">
        <div class="vat-switcher" role="group" aria-label="Налоговый режим цен">{vat_buttons}</div>
        <a href="./calculator.html" class="truck-badge-link" title="Открыть расчёт заказа">
          <span class="truck-badge-dot" aria-hidden="true"></span>
          <span>
            <strong class="truck-badge-title">Ваш расчёт</strong>
            <span class="mono js-truck-summary truck-badge-text">Позиции не выбраны</span>
          </span>
        </a>
      </div>
    </div>
  </header>

  <div class="klpx-nav-layer">
    <div class="klpx-nav-backdrop js-nav-close" aria-hidden="true"></div>
    <nav id="klpx-main-nav" class="klpx-nav" aria-label="Основное меню">
      <div class="klpx-nav-head">
        <span class="klpx-nav-title">Разделы сайта</span>
        <button type="button" class="klpx-nav-close js-nav-close" aria-label="Закрыть меню">{SVG.close_icon_svg()}</button>
      </div>
      <div class="container"><ul class="klpx-nav-list">{nav}</ul></div>
    </nav>
  </div>

  <div class="container breadcrumbs"><ol>{"".join(bc_items)}</ol></div>

  <main id="main-content" class="container">
    {body_html}
  </main>

  <footer class="klpx-footer">
    <div class="container">
      <div class="footer-grid">
        <div class="footer-requisites">
          <h3>Реквизиты</h3>
          <p>
            <strong>{e(c['legal_full_name'])}</strong><br>
            ИНН {e(c['inn'])}, КПП {e(c['kpp'])}, ОГРН {e(c['ogrn'])}, ОКПО {e(c['okpo'])}<br>
            Юридический адрес: {e(c['legal_address'])}<br>
            {e(c['director_title'])}: {e(c['director_name'])}<br>
            Телефон: <a href="tel:{e(c['phone_tel'])}">{e(c['phone'])}</a>, e-mail: <a href="mailto:{e(c['email'])}">{e(c['email'])}</a>
          </p>
          <ul class="footer-sites">{sites_footer}</ul>
        </div>
        <div>
          <h3>Продукция</h3>
          <ul class="footer-links">
            <li><a href="./doska-brus.html">Обрезная доска и брус</a></li>
            <li><a href="./tara-pallety.html">Тарная доска и пеллеты</a></li>
            <li><a href="./mebel-stolyarka.html">Мебельная заготовка</a></li>
            <li><a href="./kruglyak-fankryazh.html">Круглый лес</a></li>
            <li><a href="./export-sng.html">Экспорт в Казахстан и Узбекистан</a></li>
            <li><a href="./calculator.html">Калькулятор загрузки</a></li>
          </ul>
        </div>
        <div>
          <h3>Информация</h3>
          <ul class="footer-links">
            <li><a href="./o-predpriyatii.html">О предприятии</a></li>
            <li><a href="./kontakty.html">Контакты</a></li>
            <li><a href="./privacy.html">Политика обработки персональных данных</a></li>
            <li><a href="./consent.html">Согласие на обработку персональных данных</a></li>
          </ul>
          <button type="button" id="klpx-cookie-manage-btn" class="btn btn-sm js-open-cookie-settings">Управление cookie и отзыв согласия (очистить данные)</button>
        </div>
      </div>
      <div class="footer-disclaimer">
        Цены на сайте справочные и не являются публичной офертой (ст. 437 ГК РФ). Сайт не использует внешние шрифты, счётчики и сервисы — данные посетителей не передаются за рубеж.
      </div>
    </div>
  </footer>

  <aside id="klpx-cookie-banner" class="cookie-banner" role="dialog" aria-label="Настройки cookie и локального хранилища" hidden>
    <strong>Мы храним настройки в вашем браузере</strong>
    <p>Сайт запоминает выбранные позиции расчёта, налоговый режим и тему оформления (технические данные). Аналитические данные не собираются, пока вы не разрешите. Внешних счётчиков на сайте нет.</p>
    <div id="klpx-cookie-settings" class="cookie-settings" hidden>
      <label class="cookie-option"><input type="checkbox" checked disabled><span>Технические — нужны для работы калькулятора и настроек</span></label>
      <label class="cookie-option"><input type="checkbox" id="klpx-cookie-analytics"><span>Аналитические — по умолчанию выключены</span></label>
      <div class="cookie-actions">
        <button type="button" id="klpx-cookie-save-custom" class="btn btn-sm btn-pine">Сохранить выбор</button>
        <button type="button" id="klpx-cookie-revoke-all" class="btn btn-sm">Отозвать согласие и очистить данные</button>
      </div>
    </div>
    <div class="cookie-actions">
      <button type="button" id="klpx-cookie-accept-all" class="btn btn-sm btn-primary">Принять все</button>
      <button type="button" id="klpx-cookie-tech-only" class="btn btn-sm btn-pine">Только технические</button>
      <button type="button" id="klpx-cookie-customize" class="btn btn-sm">Настроить</button>
    </div>
  </aside>

  <div id="klpx-rfq-modal" class="klpx-modal" role="dialog" aria-modal="true" aria-labelledby="klpx-modal-title" hidden>
    <div class="klpx-modal-dialog">
      <div class="modal-head">
        <h3 id="klpx-modal-title">Заявка сформирована</h3>
        <button type="button" id="klpx-modal-close" class="btn btn-sm">Закрыть</button>
      </div>
      <div id="klpx-modal-uid-banner" class="lead-uid-banner" hidden></div>
      <p id="klpx-modal-status"></p>
      <pre id="klpx-modal-text" class="rfq-preview-pre"></pre>
      <div class="modal-actions">
        <button type="button" id="klpx-modal-copy" class="btn btn-pine">Скопировать текст заявки</button>
        <button type="button" id="klpx-modal-download" class="btn">Скачать заявку (.txt)</button>
        <a id="klpx-modal-mailto" href="mailto:{e(c['email'])}" class="btn">Отправить на почту</a>
        <a href="tel:{e(c['phone_tel'])}" class="btn btn-primary">Позвонить {e(c['phone'])}</a>
      </div>
    </div>
  </div>

  <button type="button" class="klpx-to-top js-to-top" aria-label="Наверх страницы" title="Наверх" tabindex="-1" aria-hidden="true">{SVG.chevron_up_svg()}</button>
</body>
</html>
"""
    return typograph_html(doc)


# ------------------------------------------------------------------------------
# Страницы
# ------------------------------------------------------------------------------
def org_ld() -> dict:
    c = SD.COMPANY
    return {
        "@context": "https://schema.org",
        "@type": "Organization",
        "name": c["brand"],
        "legalName": c["legal_full_name"],
        "url": SD.SITE_URL + "/",
        "logo": SD.SITE_URL + "/assets/img/emblem-512.png",
        "foundingDate": c["registered_iso"],
        "taxID": c["inn"],
        "telephone": c["phone"],
        "email": c["email"],
        "address": {
            "@type": "PostalAddress",
            "postalCode": c["postal_code"],
            "addressCountry": "RU",
            "addressRegion": c["region"],
            "addressLocality": c["locality"],
            "streetAddress": c["street"],
        },
    }


def build_index() -> str:
    c = SD.COMPANY
    badge = SD.VAT_MODES[SD.DEFAULT_TAX_MODE]["badge"]
    tabs = "".join(
        f'<button type="button" class="profile-tab" role="tab" id="tab-{e(p["id"])}" data-profile-id="{e(p["id"])}" aria-selected="false" aria-controls="profile-panel">{e(p["title"])}</button>'
        for p in SD.BUYER_PROFILES
    )
    cards = []
    for cl in SD.CLUSTERS:
        rows = "".join(
            f"""<li>
  <span><strong>{e(s.get('index_label') or s['dims'])}</strong> — <span class="mono" data-price-sku="{e(s['id'])}">{e(price_label(s))}</span></span>
  <button type="button" class="btn btn-sm" data-add-sku="{e(s['id'])}" data-add-m3="{s['pack_m3']}">В расчёт</button>
</li>"""
            for s in (sku_by_id(x) for x in cl["featured_skus"])
        )
        cards.append(f"""<article class="cluster-card">
  <div class="cluster-card-media"><img src="{e(cl['img'])}" alt="{e(cl['img_alt'])}" width="600" height="450" loading="lazy" decoding="async"></div>
  <div class="cluster-card-body">
    <span class="cluster-card-sub">{e(cl['subtitle'])}</span>
    <h3>{e(cl['title'])}</h3>
    <p>{e(cl['summary'])}</p>
    <ul class="cluster-mini-list">{rows}</ul>
    <a href="{e(cl['href'])}" class="btn btn-pine">Подробнее</a>
  </div>
</article>""")
    faq = "".join(
        f'<details class="faq-item"><summary>{e(f["q"])}</summary><p>{e(f["a"])}</p></details>' for f in SD.INDEX_FAQ
    )
    faq_ld = {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "mainEntity": [
            {"@type": "Question", "name": f["q"], "acceptedAnswer": {"@type": "Answer", "text": f["a"]}}
            for f in SD.INDEX_FAQ
        ],
    }
    body = f"""<section class="section">
  <div class="eskd-box">
    <div class="hero-grid">
      <div>
        <span class="eskd-code">Производитель, Пензенская область</span>
        <h1>Пиломатериалы, пеллеты и круглый лес оптом от производителя</h1>
        <p class="hero-lead">{e(c['legal_name'])} — лесозаготовка и деревопереработка в Кузнецком районе. Пиломатериалы выпускаем в г. Кузнецке и с. Дворики, топливные пеллеты — в с. Ясная Поляна. Отгружаем от одной машины, каждую партию сопровождает электронный документ ФГИС ЛК.</p>
        <div class="hero-kpi-strip">
          <div class="kpi-cell"><strong>с 1930-х</strong><span>история Кузнецкого леспромхоза</span></div>
          <div class="kpi-cell"><strong>3 площадки</strong><span>Кузнецк, Дворики, Ясная Поляна</span></div>
          <div class="kpi-cell"><strong>{rub(SD.PINE_EDGED_PRICE)}/м³</strong><span>сосна обрезная с НДС 5 %, пеллеты — {rub(SD.PELLETS_PRICE_TON)}/т</span></div>
        </div>
        <div class="stamps-row">
          {SVG.otc_stamp_svg("heritage")}
          {SVG.otc_stamp_svg("gost")}
          {SVG.otc_stamp_svg("fgis")}
          {SVG.otc_stamp_svg("export")}
        </div>
        <div class="hero-actions">
          <a href="tel:{e(c['phone_tel'])}" class="btn btn-primary">Позвонить: {e(c['phone'])}</a>
          <a href="./calculator.html" class="btn">Рассчитать заказ</a>
        </div>
      </div>
      <div class="hero-media-card">
        <img class="hero-media-img" src="./assets/img/hero-sawmill-truck.webp" alt="Погрузка пакетов шестиметровой обрезной доски в тентованный полуприцеп на складе готовой продукции" width="800" height="450" fetchpriority="high" decoding="async">
        <div class="hero-emblem-seal"><img src="./assets/img/emblem-256.webp" alt="Эмблема Леспромхоза «Кузнецкий»" width="128" height="128" decoding="async"></div>
        <div class="hero-media-caption">Отгрузка с площадок в Кузнецке и Двориках, ЭСД ФГИС ЛК на каждую партию</div>
      </div>
    </div>
  </div>
</section>

<section class="section">
  <div class="eskd-header">
    <div>
      <span class="eskd-code">Продукция</span>
      <h2>Что мы производим</h2>
    </div>
  </div>
  <div class="cards-grid">{"".join(cards)}</div>
</section>

<section class="section" id="buyer-profile-widget">
  <div class="eskd-box">
    <div class="eskd-header">
      <div>
        <span class="eskd-code">Типовые заказы</span>
        <h2>Кому мы поставляем</h2>
      </div>
      <span class="vat-status-pill js-vat-pill">{e(badge)}</span>
    </div>
    <div class="profile-tabs" role="tablist" aria-label="Типовые заказы">{tabs}</div>
    <div class="profile-result" id="profile-panel" role="tabpanel">
      <div class="profile-text">
        <h3 id="profile-res-title"></h3>
        <p id="profile-res-desc"></p>
        <p id="profile-res-lot" class="mono profile-lot"></p>
      </div>
      <div class="profile-actions">
        <button type="button" id="profile-load-lot" class="btn btn-primary">Перенести в калькулятор</button>
        <a id="profile-res-link" href="./doska-brus.html" class="btn">Перейти в раздел</a>
      </div>
    </div>
  </div>
</section>

{render_heritage_section(full=False)}

<section class="section">{render_route_explorer()}</section>

<section class="section">
  <div class="eskd-box">
    <div class="eskd-header"><div><span class="eskd-code">Вопросы и ответы</span><h2>Частые вопросы покупателей</h2></div></div>
    {faq}
  </div>
</section>

{render_rfq_form("index-rfq", "Запросить коммерческое предложение")}"""
    return render_page(
        "index.html", "index",
        "Леспромхоз «Кузнецкий» — пиломатериалы, пеллеты и круглый лес оптом от производителя",
        "Сосна обрезная 18 000 ₽/м³, сосна необрезная от 7 000 до 10 000 ₽/м³, тёмные хвойные пеллеты Ø 8 мм — 12 000 ₽/т (в РФ и на экспорт). Отгрузка от одной машины из Кузнецкого района Пензенской области.",
        [], body, [org_ld(), faq_ld],
    )


def build_cluster_page(filename: str, page_id: str, eyebrow: str, title: str, description: str,
                       bc_label: str, h1: str, lead: str, img: str, img_alt: str,
                       top_html: str, bottom_html: str, region: str) -> str:
    skus = skus_for(page_id)
    priced = [s for s in skus if s["price_group"] in SD.PRICING]
    offers = []
    for s in priced[:6]:
        pinfo = SD.PRICING[s["price_group"]]
        if pinfo["mode"] == "range":
            offer_obj = {
                "@type": "AggregateOffer",
                "priceCurrency": "RUB",
                "lowPrice": str(pinfo["min"]),
                "highPrice": str(pinfo["max"]),
                "availability": "https://schema.org/InStock",
                "url": page_url(filename),
            }
        else:
            offer_obj = {
                "@type": "Offer",
                "priceCurrency": "RUB",
                "price": str(pinfo["base"]),
                "availability": "https://schema.org/InStock",
                "url": page_url(filename),
            }
        offers.append({
            "@context": "https://schema.org",
            "@type": "Product",
            "name": f"{s['kind']} {s['dims']}",
            "description": f"{s['note']}. {s['gost']}, {s['grade']}.",
            "brand": {"@type": "Brand", "name": SD.COMPANY["brand"]},
            "offers": offer_obj,
        })
    body = f"""<section class="section">
  <div class="eskd-box">
    <div class="hero-grid">
      <div>
        <span class="eskd-code">{e(eyebrow)}</span>
        <h1>{e(h1)}</h1>
        <p class="hero-lead">{e(lead)}</p>
        {top_html}
        <div class="hero-actions">
          <a href="#price-list" class="btn btn-primary">Смотреть цены и размеры</a>
          <a href="./calculator.html" class="btn">Рассчитать загрузку</a>
        </div>
      </div>
      <div class="hero-media-card">
        <img class="hero-media-img" src="{e(img)}" alt="{e(img_alt)}" width="800" height="600" fetchpriority="high" decoding="async">
        <div class="hero-media-caption">Отгрузка от одной машины, ЭСД ФГИС ЛК на каждую партию</div>
      </div>
    </div>
  </div>
</section>

<section class="section">{render_sku_table(skus, bc_label)}</section>

{bottom_html}

{render_rfq_form(f"{page_id}-rfq", f"{bc_label} — запрос цены", region)}"""
    return render_page(filename, page_id, title, description, [(bc_label, f"./{filename}")], body, offers)


def build_doska() -> str:
    top = """<div class="alert-box">Пиломатериал сосна обрезной любого сечения (естественной влажности) — 18 000 ₽/м³, сосна необрезной — от 7 000 до 10 000 ₽/м³ с НДС 5 %. Сушка, строгание, профилирование и прочие позиции — по запросу.</div>"""
    bottom = """<section class="section">
  <div class="two-col">
    <div class="eskd-panel">
      <h3>Строгание, профилирование и стеновой брус</h3>
      <p>Помимо распиловки, на производстве работают четырёхсторонние строгальные станки. Выпускаем калиброванную доску 45×145 мм с фаской, шпунтованную доску пола 36×135 мм и стеновой брус 145×145 и 190×145 мм для домов и бань.</p>
    </div>
    <div class="eskd-panel">
      <h3>Сколько помещается в одну машину</h3>
      <p>Доска естественной влажности тяжелее: кубометр сосны весит около 760 кг, поэтому в автопоезд с допустимой массой груза 21,5 т входит около 28 м³. Сухой пиломатериал легче — 480–540 кг/м³, и в ту же машину помещается до 38 м³. Доставка кубометра сухой доски получается дешевле.</p>
    </div>
  </div>
</section>"""
    return build_cluster_page(
        "doska-brus.html", "doska-brus", "ГОСТ 8486-86",
        "Обрезная доска и брус оптом от производителя — Леспромхоз «Кузнецкий»",
        "Обрезная сосна естественной влажности 18 000 ₽/м³, необрезная сосна от 7 000 до 10 000 ₽/м³ с НДС 5 %. ГОСТ 8486-86, сухая строганая доска и стеновой брус — по запросу.",
        "Обрезная доска и брус", "Обрезная доска, брус и сухая строганая доска",
        "Хвойные и лиственные пиломатериалы длиной 6 м со склада и под заказ. Отгрузка с площадок в г. Кузнецке и с. Дворики.",
        "./assets/img/cluster-doska-brus.webp", "Свежераспиленная сосновая обрезная доска и брус первого сорта в пакете",
        top, bottom, "Например: Краснодар, Ростов-на-Дону, Самара",
    )


def build_tara() -> str:
    top = """<div class="alert-box">Тёмные топливные пеллеты Ø 8 мм из хвои — 12 000 ₽/т (в России с НДС 5 % и на экспорт без НДС), фасовка в мешки по 45 кг на паллетах или биг-бэги. Тарная доска и заготовка для поддонов по ГОСТ 33757-2016 — по запросу.</div>"""
    bottom = """<section class="section" id="pallet-yield-calc">
  <div class="eskd-box">
    <div class="eskd-header">
      <div><span class="eskd-code">Быстрый расчёт</span><h2>Сколько поддонов выйдет из одной машины заготовки</h2></div>
    </div>
    <div class="filter-bar">
      <label>
        <span>Тип поддона</span>
        <select id="pallet-std-select" class="input">
          <option value="eur">EUR, 800×1200 мм, ≈0,044 м³</option>
          <option value="fin">FIN, 1000×1200 мм, ≈0,056 м³</option>
        </select>
      </label>
      <label>
        <span>Объём заготовки в машине, м³</span>
        <input type="number" id="pallet-truck-vol" class="input" value="28.2" step="0.5" min="15" max="40">
      </label>
      <button type="button" id="pallet-add-kit-btn" class="btn btn-primary">Добавить комплект в расчёт</button>
    </div>
    <div id="pallet-yield-result" class="eskd-panel" aria-live="polite"></div>
  </div>
</section>

<section class="section" id="pellets">
  <div class="two-col">
    <div class="eskd-panel">
      <h3>Топливные пеллеты из с. Ясная Поляна</h3>
      <p>Пеллетный цех работает на опилках и стружке собственного лесопиления. Выпускаем только тёмные топливные гранулы (пеллеты) диаметром 8 мм из хвои по ГОСТ 33103.2-2017. Цена — 12 000 ₽/т при поставке по России (с НДС 5 %) и на экспорт (НДС 0 %). Фасовка — мешки по 45 кг на паллетах или биг-бэги.</p>
    </div>
    <div class="eskd-panel">
      <h3>Машина пеллет — 20 т</h3>
      <p>Насыпная плотность пеллет — около 650 кг/м³: 20 т гранул занимают около 31 м³ кузова и стоят 240 000 ₽. Добавьте машину в расчёт одним нажатием:</p>
      <div class="form-actions">
        <button type="button" class="btn btn-sm btn-pine" data-add-sku="tp-pellets-8mm-ind" data-add-m3="20">20 т пеллет Ø 8 мм — в расчёт</button>
      </div>
    </div>
  </div>
</section>"""
    return build_cluster_page(
        "tara-pallety.html", "tara-pallety", "Тара, поддоны и пеллеты",
        "Заготовка для поддонов, тарная доска и топливные пеллеты — Леспромхоз «Кузнецкий»",
        "Тёмные хвойные пеллеты Ø 8 мм — 12 000 ₽/т (в РФ и на экспорт), фасовка в мешки по 45 кг на паллетах или биг-бэги. Заготовка для поддонов и тарная доска — по запросу.",
        "Тарная доска, заготовка для поддонов и пеллеты", "Заготовка для поддонов, тарная доска и топливные пеллеты",
        "Стабильная геометрия для автоматических линий сборки поддонов и пеллеты из опилок собственного производства — без отходов и посредников.",
        "./assets/img/cluster-tara-pallet.webp", "Склад заготовки для поддонов и бруска на проветриваемых прокладках",
        top, bottom, "Например: Самара, Саратов, Волгоград",
    )


def build_mebel() -> str:
    top = """<div class="alert-box">Каркасный брусок из берёзы и сосны, столярная доска из берёзы, дуба, сосны и осины, строганая профилированная доска. Влажность после камерной сушки — 8–12 %.</div>"""
    bottom = """<section class="section">
  <div class="eskd-box">
    <div class="eskd-header">
      <div><span class="eskd-code">Поставки по графику</span><h2>Для мебельных фабрик Кузнецка, Пензы и Поволжья</h2></div>
    </div>
    <div class="two-col">
      <div class="eskd-panel">
        <h3>Без лишних запасов на вашем складе</h3>
        <p>Фабрикам не нужно держать месячный запас бруска: согласуем недельный график и привезём сухую заготовку партиями к началу смены. Площадки в Кузнецке и Двориках находятся рядом с мебельными производствами района.</p>
      </div>
      <div class="eskd-panel">
        <h3>Контроль влажности</h3>
        <p>Каждую партию камерной сушки проверяем влагомером по сердцевине и поверхности, допуск — 8–12 %. Документы: УПД с НДС 5 %, электронный сопроводительный документ ФГИС ЛК.</p>
      </div>
    </div>
  </div>
</section>"""
    return build_cluster_page(
        "mebel-stolyarka.html", "mebel-stolyarka", "Мебельная заготовка, камерная сушка",
        "Мебельный брусок и столярная доска камерной сушки — Леспромхоз «Кузнецкий»",
        "Каркасный брусок из берёзы и сосны, сухая столярная и строганая доска влажностью 8–12 % для мебельных фабрик Кузнецка, Пензы и Поволжья.",
        "Мебельный брусок и столярная доска", "Мебельный брусок, столярная и строганая доска",
        "Собственные сушильные камеры и сортировка под каркасы мягкой мебели, мебельный щит и погонаж. Доставляем своим транспортом прямо в цех.",
        "./assets/img/cluster-mebel-birch.webp", "Сухая калиброванная берёзовая и дубовая доска на тележке у сушильной камеры",
        top, bottom, "Например: Кузнецк, Пенза",
    )


def build_kruglyak() -> str:
    top = """<div class="alert-box is-danger">Круглый лес — фанкряж, пиловочник, балансы и рудничную стойку — продаём только покупателям в России. Каждая машина сопровождается электронным документом ФГИС ЛК.</div>"""
    bottom = """<section class="section">
  <div class="eskd-box">
    <div class="eskd-header"><div><span class="eskd-code">Стандарты</span><h2>ГОСТ 9462-2025 и ГОСТ 9463-2025</h2></div></div>
    <div class="two-col">
      <div class="eskd-panel">
        <h3>Лиственные породы — ГОСТ 9462-2025</h3>
        <p>Новый стандарт на берёзовый фанкряж, лиственный пиловочник и техсырьё заменил ГОСТ 9462-2016. По просьбе покупателя указываем в документах соответствие привычным параметрам прежней редакции: сорт, кривизна, ложное ядро берёзы.</p>
      </div>
      <div class="eskd-panel">
        <h3>Хвойные породы — ГОСТ 9463-2025</h3>
        <p>Действует для соснового и елового пиловочника, балансов и рудничной стойки вместо ГОСТ 9463-2016. Отгрузка лесовозами с гидроманипулятором, 28–34 м³ за рейс.</p>
      </div>
    </div>
  </div>
</section>"""
    return build_cluster_page(
        "kruglyak-fankryazh.html", "kruglyak-fankryazh", "Круглый лес, только по России",
        "Круглый лес: берёзовый фанкряж, пиловочник, балансы — Леспромхоз «Кузнецкий»",
        "Берёзовый фанкряж от 18 см, хвойный и лиственный пиловочник, балансы для ДСП, МДФ и OSB, рудничная стойка по ГОСТ 9462-2025 и 9463-2025. Отгрузка лесовозами по России.",
        "Круглый лес", "Круглый лес: фанкряж, пиловочник, балансы",
        "Лесозаготовка в Пензенской области и отгрузка лесовозами на фанерные, плитные и лесопильные предприятия России.",
        "./assets/img/cluster-kruglyak-timber.webp", "Лесовоз с гидроманипулятором, гружённый берёзовым фанкряжем и пиловочником",
        top, bottom, "Например: Пензенская или Самарская область",
    )


def build_export() -> str:
    top = """<div class="alert-box">Экспорт пиломатериалов (ТН ВЭД 4407) по ставке НДС 0 %. Ближайшие направления от Кузнецка — Уральск (≈570 км) и Актобе (≈950 км). Сосна обрезная естественной влажности — 17 143 ₽/м³ без НДС, тёмные пеллеты Ø 8 мм — 12 000 ₽/т, позиции транспортной сушки и термообработки — по запросу.</div>"""
    bottom = """<section class="section">
  <div class="eskd-box">
    <div class="eskd-header"><div><span class="eskd-code">Как проходит сделка</span><h2>Экспорт в Казахстан и Узбекистан</h2></div></div>
    <div class="two-col">
      <div class="eskd-panel">
        <h3>Четыре шага</h3>
        <ol class="steps-list">
          <li><strong>Контракт.</strong> Согласуем спецификацию, валюту расчётов и условия поставки, ставка НДС — 0 %.</li>
          <li><strong>ЭСД и маркировка.</strong> Оформляем электронный сопроводительный документ в ФГИС ЛК и маркируем пакеты.</li>
          <li><strong>Фитосанитарный сертификат.</strong> Получаем его в Россельхознадзоре на каждую машину.</li>
          <li><strong>Таможенные документы.</strong> Для Казахстана — статистическая форма учёта товаров в ЕАЭС, для Узбекистана — экспортная декларация.</li>
        </ol>
      </div>
      <div class="eskd-panel">
        <h3>Что важно знать покупателю</h3>
        <p>Поставки в Казахстан оформляем на конечного покупателя — резидента Казахстана.</p>
        <p>Поставки в Узбекистан идут по прямому контракту с покупателем в Узбекистане, машина следует транзитом через Казахстан.</p>
        <p>Круглый лес на экспорт не продаём — только пиломатериалы.</p>
      </div>
    </div>
  </div>
</section>"""
    return build_cluster_page(
        "export-sng.html", "export-sng", "Экспорт, ТН ВЭД 4407, НДС 0 %",
        "Экспорт пиломатериалов в Казахстан и Узбекистан — Леспромхоз «Кузнецкий»",
        "Пиломатериалы транспортной сушки на экспорт в Казахстан и Узбекистан по ставке НДС 0 %: фитосанитарный сертификат, ЭСД ФГИС ЛК, таможенные документы.",
        "Экспорт в Казахстан и Узбекистан", "Экспорт пиломатериалов в Казахстан и Узбекистан",
        "Пиломатериалы транспортной сушки с торцовкой и антисептированием, фитосанитарным сертификатом Россельхознадзора и полным пакетом документов.",
        "./assets/img/cluster-export-cis.webp", "Тентованный автопоезд с экспортными пакетами пиломатериала на рассвете",
        top, bottom, "Например: Уральск, Актобе, Ташкент",
    )


def build_calculator() -> str:
    c = SD.COMPANY
    badge = SD.VAT_MODES[SD.DEFAULT_TAX_MODE]["badge"]
    groups = []
    for cl in SD.CLUSTERS:
        cl_skus = skus_for(cl["id"])
        if not cl_skus:
            continue
        opts = "".join(
            f'<option value="{e(s["id"])}">{e(s["kind"])} {e(s["dims"])}, {e(s["grade"])} — {e(price_label(s))}</option>'
            for s in cl_skus
        )
        groups.append(f'<optgroup label="{e(cl["title"])}">{opts}</optgroup>')
    opts = groups
    routes = "".join(
        f'<option value="{e(r["id"])}">{e(r["city"])} (≈{r["distance_km"]} км)</option>' for r in SD.M5_ROUTES
    )
    body = f"""<div class="print-only-header">
  <strong>Запрос коммерческого предложения — расчёт партии</strong>
  <table class="eskd-stamp-table">
    <tr><td><strong>Поставщик:</strong> {e(c['legal_full_name'])}</td><td><strong>ИНН / КПП:</strong> {e(c['inn'])} / {e(c['kpp'])}</td><td><strong>ОГРН:</strong> {e(c['ogrn'])}</td></tr>
    <tr><td><strong>Юридический адрес:</strong> {e(c['legal_address'])}</td><td><strong>Телефон:</strong> {e(c['phone'])}</td><td><strong>{e(c['director_title'])}:</strong> {e(c['director_name'])}</td></tr>
    <tr><td colspan="3"><span id="print-lot-meta" class="mono"></span></td></tr>
  </table>
</div>

<section class="section" id="main-truck-calculator">
  <div class="eskd-box">
    <div class="eskd-header">
      <h1>Расчёт объёма, массы и стоимости партии</h1>
      <span class="vat-status-pill js-vat-pill">{e(badge)}</span>
    </div>

    <div class="calc-layout">
      <div class="no-print calc-inputs">
        <div class="eskd-panel">
          <h3>1. Позиция из каталога</h3>
          <label class="rfq-field">
            <span>Позиция</span>
            <select id="calc-sku-select" class="input">{"".join(opts)}</select>
          </label>
          <p id="calc-sku-summary" class="calc-sku-summary mono" aria-live="polite"></p>
          <div class="calc-row">
            <label class="rfq-field">
              <span id="calc-sku-qty-label">Количество, м³</span>
              <input id="calc-sku-vol" class="input" type="number" step="0.5" min="0.5" value="9">
            </label>
            <label class="rfq-field">
              <span>Цена за единицу, ₽</span>
              <input id="calc-sku-price" class="input" type="number" step="100" min="{SD.PINE_EDGED_PRICE}" max="{SD.PINE_EDGED_PRICE}" value="{SD.PINE_EDGED_PRICE}">
            </label>
          </div>
          <button type="button" id="calc-add-sku-btn" class="btn btn-primary">Добавить в расчёт</button>
          <p class="table-note">Сосна обрезная — {rub(SD.PINE_EDGED_PRICE)}/м³, необрезная — от {num_fmt(SD.PINE_UNEDGED_PRICE_MIN)} до {rub(SD.PINE_UNEDGED_PRICE_MAX)}/м³, пеллеты Ø 8 мм — {rub(SD.PELLETS_PRICE_TON)}/т (на экспорт также {rub(SD.PELLETS_PRICE_TON)}/т). Тарная доска, сушка и прочее — по запросу.</p>
        </div>

        <div class="eskd-panel">
          <h3>2. Нестандартное сечение</h3>
          <div class="rfq-grid calc-custom-grid">
            <label class="rfq-field"><span>Толщина, мм</span><input id="calc-custom-t" class="input" type="number" value="50" min="10" max="300"></label>
            <label class="rfq-field"><span>Ширина, мм</span><input id="calc-custom-w" class="input" type="number" value="150" min="20" max="400"></label>
            <label class="rfq-field"><span>Длина, мм</span><input id="calc-custom-l" class="input" type="number" value="6000" min="300" max="7000"></label>
            <label class="rfq-field">
              <span>Ввод</span>
              <select id="calc-custom-mode" class="input">
                <option value="pcs">в штуках</option>
                <option value="m3">в кубометрах</option>
              </select>
            </label>
            <label class="rfq-field"><span>Количество</span><input id="calc-custom-qty" class="input" type="number" step="1" min="0.1" value="100"></label>
            <label class="rfq-field">
              <span>Порода</span>
              <select id="calc-custom-species" class="input">
                <option value="pine">Сосна</option>
                <option value="spruce">Ель</option>
                <option value="birch">Берёза</option>
                <option value="oak">Дуб</option>
                <option value="aspen">Осина</option>
              </select>
            </label>
            <label class="rfq-field rfq-field-full">
              <span>Влажность (влияет на массу)</span>
              <select id="calc-custom-moisture" class="input">
                <option value="ev">Естественная влажность</option>
                <option value="trans">Транспортная сушка 18–22 %</option>
                <option value="dry">Камерная сушка 8–12 %</option>
              </select>
            </label>
          </div>
          <p id="calc-custom-preview" class="mono calc-sku-summary"></p>
          <button type="button" id="calc-add-custom-btn" class="btn btn-pine">Добавить сечение в расчёт</button>
        </div>
      </div>

      <div class="calc-side">
        <div class="eskd-panel calc-truck-panel">
          <div class="calc-truck-body">
            <h3>Загрузка машины</h3>
            <div class="gauge-block">
              <div class="gauge-head"><span>Объём груза</span><span id="gauge-vol-label">0,00 / 38,0 м³</span></div>
              <div class="gauge-track"><div id="gauge-vol-fill" class="gauge-fill" style="width:0%;"></div></div>
              <small class="gauge-note">Ориентир для пакетов длиной 6 м в тентованном полуприцепе</small>
            </div>
            <div class="gauge-block">
              <div class="gauge-head"><span>Масса груза</span><span id="gauge-wt-label">0,00 / 21,50 т</span></div>
              <div class="gauge-track"><div id="gauge-wt-fill" class="gauge-fill" style="width:0%;"></div></div>
              <small class="gauge-note">Допустимая масса груза автопоезда — до 21,5 т</small>
            </div>
            <div id="calc-weight-alert" class="alert-box is-danger" hidden>Масса груза больше 21,5 т — столько в одну машину не поместится. Уменьшите объём, выберите сухой пиломатериал или разделите заказ на две машины.</div>
          </div>
          <div class="calc-truck-footer">
            <div class="calc-totals">
              <div class="kpi-cell"><strong id="calc-total-m3">0,00 м³</strong><span class="sr-only">объём</span></div>
              <div class="kpi-cell"><strong id="calc-total-tons">0,00 т</strong><span class="sr-only">масса</span></div>
              <div class="kpi-cell"><strong id="calc-total-rub">0 ₽</strong><span id="calc-total-rub-caption" class="sr-only">стоимость с НДС 5 %</span></div>
            </div>
            <label class="rfq-field no-print">
              <span>Город доставки</span>
              <select id="calc-route-select" class="input">{routes}</select>
            </label>
            <p id="calc-route-info" class="mono route-meta no-print"></p>
            <p class="calc-load-norm no-print">Норма загрузки одной машины: 25–30 м³ доски естественной влажности, 36–40 м³ сухой доски или 20 т пеллет.</p>
          </div>
        </div>

        <div class="eskd-panel calc-actions-panel no-print">
          <span class="calc-actions-title mono">Управление расчётом</span>
          <div class="calc-actions-grid">
            <button type="button" id="calc-fill-rfq-btn" class="btn btn-sm btn-primary">Перенести в заявку</button>
            <button type="button" id="calc-print-btn" class="btn btn-sm btn-pine">Печать или PDF</button>
            <button type="button" id="calc-export-txt-btn" class="btn btn-sm">Скачать .txt</button>
            <button type="button" id="calc-clear-btn" class="btn btn-sm">Очистить расчёт</button>
          </div>
        </div>
      </div>
    </div>

    <div class="calc-table-block">
      <div class="calc-table-head">
        <h3>Состав партии</h3>
      </div>
      <div class="table-wrap">
        <table class="spec-table">
          <thead>
            <tr>
              <th>Позиция</th>
              <th>Порода и влажность</th>
              <th>Количество</th>
              <th>Масса</th>
              <th>Цена за единицу, ₽</th>
              <th>Сумма</th>
              <th class="no-print"><span class="sr-only">Действие</span></th>
            </tr>
          </thead>
          <tbody id="calc-spec-tbody"></tbody>
        </table>
      </div>
    </div>
  </div>
</section>

{render_rfq_form("calc-rfq", "Отправить расчёт и получить коммерческое предложение")}"""
    return render_page(
        "calculator.html", "calculator",
        "Калькулятор загрузки машины пиломатериалом — Леспромхоз «Кузнецкий»",
        "Расчёт объёма, массы и стоимости партии пиломатериалов и пеллет с учётом допустимой массы груза 21,5 т. Печать бланка запроса коммерческого предложения.",
        [("Калькулятор загрузки", "./calculator.html")], body, [],
    )


def build_about() -> str:
    c = SD.COMPANY
    body = f"""<section class="section">
  <div class="eskd-box">
    <div class="hero-grid">
      <div>
        <h1>Леспромхоз «Кузнецкий»: лес, пиломатериалы и пеллеты</h1>
        <p class="hero-lead">{e(c['legal_full_name'])} объединяет производственные площадки и историю Кузнецкого и Двориковского леспромхозов. Предприятие полного цикла в Кузнецком районе Пензенской области: от заготовки леса до сухой строганой доски и топливных пеллет (ОКВЭД 16.10.2).</p>
        <div class="stamps-row">
          {SVG.otc_stamp_svg("heritage")}
          {SVG.otc_stamp_svg("lease")}
          {SVG.otc_stamp_svg("fgis")}
        </div>
      </div>
      <div class="hero-media-card">
        <img class="hero-media-img" src="./assets/img/hero-sawmill-truck.webp" alt="Склад готовой продукции и погрузка пиломатериалов в автопоезд" width="800" height="450" fetchpriority="high" decoding="async">
        <div class="hero-media-caption">Кузнецк, Дворики, Ясная Поляна</div>
      </div>
    </div>
  </div>
</section>

{render_heritage_section(full=True, show_badge=False)}

<section class="section" id="sites">
  <div class="eskd-box">
    <div class="eskd-header"><h2>Три площадки в Кузнецком районе</h2></div>
    {render_sites_grid()}
  </div>
</section>

<section class="section">
  <div class="eskd-box">
    <div class="eskd-header"><h2>От лесосеки до вашего склада</h2></div>
    <ol class="process-steps">
      <li><strong>Лесозаготовка.</strong> Заготавливаем лес в Пензенской области и сдаём отчёты об использовании лесов.</li>
      <li><strong>Сортировка и распиловка.</strong> Разделяем пиловочник и фанкряж, пилим доску и брус по ГОСТ 8486-86 и ГОСТ 33757-2016.</li>
      <li><strong>Сушка и строгание.</strong> Сушим до 8–12 % или до транспортной влажности, строгаем и профилируем кромку.</li>
      <li><strong>Пеллеты.</strong> Опилки и стружку перерабатываем в топливные гранулы в цехе в с. Ясная Поляна.</li>
      <li><strong>Документы и отгрузка.</strong> Оформляем ЭСД в ФГИС ЛК и отправляем машину покупателю или ждём на самовывоз.</li>
    </ol>
  </div>
</section>

<section class="section">
  <div class="two-col">
    <div class="eskd-panel">
      <h3>Законность древесины</h3>
      <p>Каждая машина выходит с площадки с электронным сопроводительным документом, оформленным в ФГИС ЛК. ЭСД гасится на складе покупателя — это защищает вас от претензий при проверках.</p>
    </div>
    <div class="eskd-panel">
      <h3>Реквизиты для проверки</h3>
      <p>ИНН {e(c['inn'])}, ОГРН {e(c['ogrn'])}, ОКПО {e(c['okpo'])}. Общество зарегистрировано {e(c['registered'])}. Директор — {e(c['director_name'])}.</p>
    </div>
  </div>
</section>

<section class="section">{render_route_explorer(show_badge=False)}</section>

{render_rfq_form("about-rfq", "Запросить коммерческое предложение", show_badge=False)}"""
    return render_page(
        "o-predpriyatii.html", "o-predpriyatii",
        "О предприятии — Леспромхоз «Кузнецкий», Пензенская область",
        "История объединения Кузнецкого и Двориковского леспромхозов, три производственные площадки в Кузнецке, Двориках и Ясной Поляне, законность древесины и доставка.",
        [("О предприятии", "./o-predpriyatii.html")], body, [org_ld()],
    )


def build_contacts() -> str:
    c = SD.COMPANY
    hours = f"<p><strong>Режим работы:</strong> {e(c['work_hours'])}</p>" if c["work_hours"] else ""
    body = f"""<section class="section">
  <div class="eskd-box">
    <div class="eskd-header"><h1>Как с нами связаться</h1></div>
    <div class="contact-grid">
      <div class="contact-card contact-card-main">
        <h3>Отдел продаж</h3>
        <a class="contact-phone" href="tel:{e(c['phone_tel'])}">{e(c['phone'])}</a>
        <p>{e(c['phone_contact'])}</p>
        <p><strong>E-mail:</strong> <a href="mailto:{e(c['email'])}">{e(c['email'])}</a></p>
        {hours}
        <a class="btn btn-primary" href="tel:{e(c['phone_tel'])}">Позвонить</a>
      </div>
      <div class="contact-card">
        <h3>Доставка и оплата</h3>
        <p><strong>Доставка</strong> — автотранспортом до склада покупателя по России, в Казахстан и Узбекистан. Стоимость рассчитываем под маршрут и объём. Возможен самовывоз с площадок в Кузнецке и Двориках.</p>
        <p><strong>Оплата</strong> — по договору поставки, условия указываем в коммерческом предложении. Документы: УПД с НДС 5 %, ЭСД ФГИС ЛК; на экспорт — фитосанитарный сертификат и таможенные документы.</p>
      </div>
    </div>
  </div>
</section>

<section class="section" id="sites">
  <div class="eskd-box">
    <div class="eskd-header"><h2>Производственные площадки</h2></div>
    {render_sites_grid()}
  </div>
</section>

<section class="section">
  <div class="eskd-box">
    <div class="eskd-header"><h2>Карточка предприятия</h2></div>
    <div class="table-wrap">
      <table class="spec-table requisites-table">
        <tbody>
          <tr><th scope="row">Полное наименование</th><td>{e(c['legal_full_name'])}</td></tr>
          <tr><th scope="row">ИНН / КПП</th><td>{e(c['inn'])} / {e(c['kpp'])}</td></tr>
          <tr><th scope="row">ОГРН</th><td>{e(c['ogrn'])}</td></tr>
          <tr><th scope="row">ОКПО</th><td>{e(c['okpo'])}</td></tr>
          <tr><th scope="row">Основной вид деятельности</th><td>ОКВЭД {e(c['okved_main'])}</td></tr>
          <tr><th scope="row">Дата регистрации</th><td>{e(c['registered'])}</td></tr>
          <tr><th scope="row">Юридический адрес</th><td>{e(c['legal_address'])}</td></tr>
          <tr><th scope="row">{e(c['director_title'])}</th><td>{e(c['director_name'])}</td></tr>
        </tbody>
      </table>
    </div>
  </div>
</section>

{render_rfq_form("contacts-rfq", "Написать в отдел продаж", show_badge=False)}"""
    contact_ld = org_ld()
    contact_ld["contactPoint"] = {
        "@type": "ContactPoint",
        "telephone": c["phone"],
        "contactType": "sales",
        "areaServed": ["RU", "KZ", "UZ"],
        "availableLanguage": "Russian",
    }
    return render_page(
        "kontakty.html", "kontakty",
        "Контакты — Леспромхоз «Кузнецкий»: телефон, адреса площадок, реквизиты",
        "Отдел продаж: +7 (84157) 4-23-40. Площадки: г. Кузнецк, ул. Республики, 15; с. Дворики, ул. Индустриальная, стр. 11; пеллетный цех в с. Ясная Поляна, ул. Кирпичная, 1.",
        [("Контакты", "./kontakty.html")], body, [contact_ld],
    )


def build_privacy() -> str:
    c = SD.COMPANY
    body = f"""<section class="section">
  <div class="eskd-box legal-text">
    <div class="eskd-header">
      <div><span class="eskd-code">Документ</span><h1>Политика обработки персональных данных и файлов cookie</h1></div>
      <span class="mono">Редакция {e(c['consent_version'])}</span>
    </div>

    <h2>1. Оператор</h2>
    <p>Оператор персональных данных — {e(c['legal_full_name'])} (ИНН {e(c['inn'])}, КПП {e(c['kpp'])}, ОГРН {e(c['ogrn'])}), юридический адрес: {e(c['legal_address'])}. Директор — {e(c['director_name'])}. Обращения по вопросам персональных данных принимаются по телефону <a href="tel:{e(c['phone_tel'])}">{e(c['phone'])}</a>, по электронной почте <a href="mailto:{e(c['email'])}">{e(c['email'])}</a> или письмом на юридический адрес.</p>

    <h2>2. Какие данные и зачем мы обрабатываем</h2>
    <div class="table-wrap">
      <table class="spec-table">
        <thead><tr><th>Цель</th><th>Данные</th><th>Основание</th><th>Срок хранения</th></tr></thead>
        <tbody>
          <tr><td>Расчёт стоимости и подготовка коммерческого предложения или договора поставки</td><td>Имя и должность, телефон или рабочий e-mail, компания или ИНН (по желанию), город доставки, состав заказа</td><td>Согласие (ч. 1 ст. 9 Федерального закона № 152-ФЗ)</td><td>До выполнения запроса или отзыва согласия, но не дольше 3 лет</td></tr>
          <tr><td>Сообщения о ценах и наличии продукции (только при отдельной отметке)</td><td>Имя, телефон или e-mail</td><td>Отдельное согласие (ст. 18 Федерального закона № 38-ФЗ «О рекламе»)</td><td>До отзыва согласия</td></tr>
          <tr><td>Работа калькулятора и настроек сайта</td><td>Технические записи в хранилище браузера (localStorage)</td><td>Техническая необходимость</td><td>До очистки пользователем</td></tr>
        </tbody>
      </table>
    </div>

    <h2>3. Где хранятся данные</h2>
    <p>Заявки с сайта записываются в базу данных на сервере, расположенном в Российской Федерации. Полные контактные данные из заявки получает только отдел продаж по электронной почте через защищённое соединение. В рабочие чаты сотрудников заявка передаётся без персональных данных — только номер заявки и состав заказа. Сайт не подключает внешние шрифты, счётчики, карты и другие сервисы, поэтому данные посетителей не передаются за рубеж (ч. 5 ст. 18 Федерального закона № 152-ФЗ).</p>

    <h2>4. Cookie и хранилище браузера</h2>
    <p>Сайт использует только технические записи в localStorage: <code>klpx_vat_mode</code>, <code>klpx_truck_spec</code>, <code>klpx_delivery_route</code>, <code>klpx_theme</code>, <code>klpx_cookie_consent_v1</code>, <code>klpx_rfq_drafts</code>. Они не передаются третьим лицам.</p>

    <h2>5. Права субъекта персональных данных</h2>
    <p>Вы можете запросить сведения об обработке ваших данных, потребовать их уточнения или удаления и отозвать согласие, обратившись к оператору любым способом из раздела 1.</p>

    <div class="eskd-panel">
      <h3>Отзыв согласия и очистка данных в браузере</h3>
      <p>Удалите все сохранённые на этом устройстве настройки и черновики заявок:</p>
      <button type="button" id="privacy-wipe-storage" class="btn btn-primary">Отозвать согласие и очистить данные</button>
      <p id="privacy-wipe-status" class="mono" aria-live="polite"></p>
    </div>
  </div>
</section>"""
    return render_page(
        "privacy.html", "privacy",
        "Политика обработки персональных данных — Леспромхоз «Кузнецкий»",
        "Политика обработки персональных данных и файлов cookie ООО «Леспромхоз „Кузнецкий“» в соответствии с Федеральным законом № 152-ФЗ.",
        [("Политика обработки персональных данных", "./privacy.html")], body, [],
    )


def build_consent() -> str:
    c = SD.COMPANY
    body = f"""<section class="section">
  <div class="eskd-box legal-text">
    <div class="eskd-header">
      <div><span class="eskd-code">Документ</span><h1>Согласие на обработку персональных данных</h1></div>
      <span class="mono">Версия {e(c['consent_version'])}</span>
    </div>
    <p>Настоящее согласие оформляется отдельно от других документов отметкой в форме заявки на сайте (ч. 1 ст. 9 Федерального закона № 152-ФЗ).</p>
    <div class="eskd-panel">
      <strong>Оператор:</strong> {e(c['legal_full_name'])}<br>
      ИНН {e(c['inn'])}, КПП {e(c['kpp'])}, ОГРН {e(c['ogrn'])}<br>
      Адрес: {e(c['legal_address'])}<br>
      Телефон: <a href="tel:{e(c['phone_tel'])}">{e(c['phone'])}</a>, e-mail: <a href="mailto:{e(c['email'])}">{e(c['email'])}</a>
    </div>
    <h2>Условия согласия</h2>
    <ol>
      <li>Я свободно, своей волей и в своём интересе даю согласие на обработку следующих данных: имя и должность, телефон или рабочий e-mail, наименование организации или ИНН (если указаны), город доставки, состав заказа.</li>
      <li><strong>Цель:</strong> расчёт стоимости пиломатериалов, пеллет или круглого леса, расчёт доставки, подготовка коммерческого предложения и договора поставки.</li>
      <li><strong>Действия с данными:</strong> сбор, запись, систематизация, накопление, хранение на сервере в Российской Федерации, уточнение, использование для ответа на запрос, удаление и уничтожение. Передача третьим лицам и за рубеж не производится.</li>
      <li><strong>Сообщения о ценах и наличии</strong> отправляются только при отдельной отметке в форме (ст. 18 Федерального закона № 38-ФЗ). Это согласие не обязательно для получения коммерческого предложения.</li>
      <li><strong>Срок и отзыв:</strong> согласие действует до достижения цели обработки или до отзыва. Отозвать его можно по телефону, электронной почте или письмом на адрес оператора, а данные в браузере — очистить на странице <a href="./privacy.html">Политики обработки персональных данных</a>.</li>
    </ol>
  </div>
</section>"""
    return render_page(
        "consent.html", "consent",
        "Согласие на обработку персональных данных — Леспромхоз «Кузнецкий»",
        "Текст согласия на обработку персональных данных для ООО «Леспромхоз „Кузнецкий“» по ч. 1 ст. 9 Федерального закона № 152-ФЗ.",
        [("Согласие на обработку персональных данных", "./consent.html")], body, [],
    )


def build_404() -> str:
    c = SD.COMPANY
    body = f"""<section class="section">
  <div class="eskd-box notfound-box">
    <span class="eskd-code">Ошибка 404</span>
    <h1>Страница не найдена</h1>
    <p class="hero-lead">Возможно, адрес введён с опечаткой или страница была перемещена. Вернитесь на главную, откройте калькулятор загрузки или позвоните нам напрямую в отдел продаж.</p>
    <div class="hero-actions">
      <a href="tel:{e(c['phone_tel'])}" class="btn btn-primary">Позвонить: {e(c['phone'])}</a>
      <a href="./index.html" class="btn btn-pine">На главную страницу</a>
      <a href="./calculator.html" class="btn">Калькулятор загрузки</a>
    </div>
  </div>
</section>"""
    return render_page(
        "404.html", "404",
        "Страница не найдена — Леспромхоз «Кузнецкий»",
        "Запрошенная страница не найдена. Отдел продаж ООО «Леспромхоз „Кузнецкий“»: +7 (84157) 4-23-40.",
        [("Страница не найдена", "./404.html")], body, [],
        extra_head='\n  <meta name="robots" content="noindex, follow">',
    )


# ------------------------------------------------------------------------------
# Ресурсы
# ------------------------------------------------------------------------------
def build_site_css() -> str:
    manifest = json.loads((SRC / "fonts" / "fonts_manifest.json").read_text(encoding="utf-8"))
    faces = ["/* Шрифты SIL OFL встроены в CSS: страница отрисовывается сразу нужным шрифтом */"]
    for f in manifest:
        data = base64.b64encode((SRC / "fonts" / f["file"]).read_bytes()).decode("ascii")
        faces.append(
            "@font-face{"
            f"font-family:'{f['family']}';font-style:normal;font-weight:{f['weight']};font-display:block;"
            f"src:url(data:font/woff2;base64,{data}) format('woff2');unicode-range:{f['unicode_range']};"
            "}"
        )
    faces.append(
        ":root{--font-display:'Russo One','Bahnschrift','Arial Narrow',sans-serif;"
        "--font-sans:'Golos Text','Segoe UI',Arial,sans-serif;"
        "--font-mono:'JetBrains Mono',Consolas,'Courier New',monospace;}"
    )
    styles = (SRC / "css" / "styles.css").read_text(encoding="utf-8")
    return "\n".join(faces) + "\n\n" + styles


def write_data_js(dest: Path) -> None:
    payload = {
        "company": SD.COMPANY,
        "defaultTaxMode": SD.DEFAULT_TAX_MODE,
        "exportVatDivisor": SD.EXPORT_VAT_DIVISOR,
        "pricing": SD.PRICING,
        "truck": SD.TRUCK_LIMITS,
        "vatModes": SD.VAT_MODES,
        "species": SD.WOOD_SPECIES,
        "moisture": SD.MOISTURE_MODES,
        "skus": SD.SKUS,
        "routes": SD.M5_ROUTES,
        "profiles": SD.BUYER_PROFILES,
    }
    dest.write_text(
        "/* Сгенерировано tools/build_site.py из tools/site_data.py */\nwindow.KLPX_DATA = "
        + json.dumps(payload, ensure_ascii=False, indent=1)
        + ";\n",
        encoding="utf-8",
    )


def write_pwa(pages: list[str]) -> None:
    (DIST / "favicon.svg").write_text(SVG.favicon_svg_standalone(), encoding="utf-8")
    manifest = {
        "name": "Леспромхоз «Кузнецкий» — пиломатериалы и пеллеты",
        "short_name": "Леспромхоз",
        "description": "Пиломатериалы, пеллеты и круглый лес от производителя из Кузнецкого района Пензенской области",
        "start_url": "./index.html",
        "scope": "./",
        "display": "standalone",
        "lang": "ru",
        "background_color": "#F2EDE2",
        "theme_color": "#1A3A2A",
        "icons": [
            {"src": "./favicon.svg", "sizes": "any", "type": "image/svg+xml"},
            {"src": "./assets/img/emblem-512.png", "sizes": "512x512", "type": "image/png"},
        ],
    }
    (DIST / "manifest.webmanifest").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    v = BUILD_HASH
    precache = ["./"] + [f"./{p}" for p in pages] + [
        "./favicon.svg", "./manifest.webmanifest",
        f"./assets/css/site.css?v={v}", f"./assets/js/boot.js?v={v}", f"./assets/js/config.js?v={v}",
        f"./assets/js/klpx-data.js?v={v}", f"./assets/js/app.js?v={v}", f"./assets/js/calculator.js?v={v}",
        "./assets/img/hero-sawmill-truck.webp", "./assets/img/emblem-256.webp",
        "./assets/img/cluster-doska-brus.webp", "./assets/img/cluster-tara-pallet.webp",
        "./assets/img/cluster-mebel-birch.webp", "./assets/img/cluster-kruglyak-timber.webp",
        "./assets/img/cluster-export-cis.webp",
    ]
    sw = f"""/* Service Worker: сначала сеть для страниц, кэш для ресурсов с версией. Запросы к /api/ не перехватываются. */
var CACHE_NAME = "klpx-{v}";
var PRECACHE_URLS = {json.dumps(precache, ensure_ascii=False)};

self.addEventListener("install", function (event) {{
  event.waitUntil(caches.open(CACHE_NAME).then(function (cache) {{ return cache.addAll(PRECACHE_URLS); }}));
  self.skipWaiting();
}});

self.addEventListener("activate", function (event) {{
  event.waitUntil(
    caches.keys().then(function (keys) {{
      return Promise.all(keys.filter(function (k) {{ return k !== CACHE_NAME; }}).map(function (k) {{ return caches.delete(k); }}));
    }}).then(function () {{ return self.clients.claim(); }})
  );
}});

self.addEventListener("fetch", function (event) {{
  var req = event.request;
  if (req.method !== "GET") return;
  var url = new URL(req.url);
  if (url.origin !== self.location.origin) return;
  if (url.pathname.indexOf("/api/") !== -1) return;

  var isPage = req.mode === "navigate" || (req.headers.get("accept") || "").indexOf("text/html") !== -1;
  if (isPage) {{
    event.respondWith(
      self.fetch(req).then(function (resp) {{
        var copy = resp.clone();
        caches.open(CACHE_NAME).then(function (cache) {{ cache.put(req, copy); }});
        return resp;
      }}).catch(function () {{
        return caches.match(req).then(function (hit) {{ return hit || caches.match("./index.html"); }});
      }})
    );
    return;
  }}

  event.respondWith(
    caches.match(req).then(function (hit) {{
      return hit || self.fetch(req).then(function (resp) {{
        if (resp && resp.ok) {{
          var copy = resp.clone();
          caches.open(CACHE_NAME).then(function (cache) {{ cache.put(req, copy); }});
        }}
        return resp;
      }});
    }})
  );
}});
"""
    (DIST / "sw.js").write_text(sw, encoding="utf-8")


def write_seo(pages: list[str]) -> None:
    (DIST / "robots.txt").write_text(
        f"User-agent: *\nAllow: /\nDisallow: /api/\n\nSitemap: {SD.SITE_URL}/sitemap.xml\n", encoding="utf-8"
    )
    urls = "".join(f"  <url><loc>{page_url(p)}</loc></url>\n" for p in pages if p != "404.html")
    (DIST / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + urls + "</urlset>\n",
        encoding="utf-8",
    )


def main() -> int:
    global BUILD_HASH
    if DIST.exists():
        shutil.rmtree(DIST)
    (DIST / "assets" / "css").mkdir(parents=True)
    (DIST / "assets" / "js").mkdir(parents=True)
    # Исходная эмблема 1024 px (1,2 МБ) остаётся в src/, на сайт идут уменьшенные копии.
    shutil.copytree(SRC / "img", DIST / "assets" / "img", ignore=shutil.ignore_patterns("emblem-soviet-enamel.png"))

    site_css = build_site_css()
    (DIST / "assets" / "css" / "site.css").write_text(site_css, encoding="utf-8")
    for name in ("boot.js", "config.js", "app.js", "calculator.js"):
        shutil.copy2(SRC / "js" / name, DIST / "assets" / "js" / name)
    write_data_js(DIST / "assets" / "js" / "klpx-data.js")

    h = hashlib.sha256()
    for p in sorted((DIST / "assets").rglob("*")):
        if p.is_file() and p.suffix in (".css", ".js"):
            h.update(p.read_bytes())
    BUILD_HASH = h.hexdigest()[:10]

    pages = {
        "index.html": build_index,
        "doska-brus.html": build_doska,
        "tara-pallety.html": build_tara,
        "mebel-stolyarka.html": build_mebel,
        "kruglyak-fankryazh.html": build_kruglyak,
        "export-sng.html": build_export,
        "calculator.html": build_calculator,
        "o-predpriyatii.html": build_about,
        "kontakty.html": build_contacts,
        "privacy.html": build_privacy,
        "consent.html": build_consent,
        "404.html": build_404,
    }
    for fname, fn in pages.items():
        (DIST / fname).write_text(fn(), encoding="utf-8")
    (DIST / ".nojekyll").write_text("", encoding="utf-8")
    write_pwa([p for p in pages if p != "404.html"])
    write_seo(list(pages))
    print(f"[OK] Собрано {len(pages)} страниц, версия ресурсов {BUILD_HASH}, dist: {DIST}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
