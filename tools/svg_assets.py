# -*- coding: utf-8 -*-
"""
Авторская векторная графика в духе советского индустриального конструктивизма и ЕСКД ГОСТ.
ВАЖНО: Во всех inline-SVG для HTML5 намеренно опущен атрибут xmlns="http://...",
чтобы в скомпилированных HTML-файлах не было ни одной строки http:// (проверка 152-ФЗ Zero External Leaks).
Исключение — автономный файл dist/favicon.svg, где xmlns обязателен по спецификации SVG.
"""


def _saw_teeth_path(cx: float, cy: float, r_inner: float, r_outer: float, teeth: int = 24) -> str:
    import math
    parts = []
    for i in range(teeth):
        a0 = (2 * math.pi * i) / teeth
        a1 = (2 * math.pi * (i + 0.45)) / teeth
        a2 = (2 * math.pi * (i + 0.85)) / teeth
        x0, y0 = cx + r_inner * math.cos(a0), cy + r_inner * math.sin(a0)
        x1, y1 = cx + r_outer * math.cos(a1), cy + r_outer * math.sin(a1)
        x2, y2 = cx + r_inner * math.cos(a2), cy + r_inner * math.sin(a2)
        cmd = "M" if i == 0 else "L"
        parts.append(f"{cmd}{x0:.1f},{y0:.1f} L{x1:.1f},{y1:.1f} L{x2:.1f},{y2:.1f}")
    parts.append("Z")
    return " ".join(parts)


def favicon_svg_standalone() -> str:
    """Автономный файл dist/favicon.svg в форме круглого медальона с золотистой обводкой (единственный SVG с xmlns)."""
    teeth_d = _saw_teeth_path(32, 32, 18.5, 22.5, 18)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
  <circle cx="32" cy="32" r="30" fill="#1A3A2A" stroke="#B68938" stroke-width="3"/>
  <circle cx="32" cy="32" r="26.5" fill="none" stroke="#E8D5AE" stroke-width="0.9" opacity="0.6"/>
  <path d="{teeth_d}" fill="#B68938"/>
  <circle cx="32" cy="32" r="15.5" fill="#1A3A2A" stroke="#F2EDE2" stroke-width="1.2"/>
  <polygon points="32,18 26.5,27 29.5,27 24.5,35 39.5,35 34.5,27 37.5,27" fill="#F2EDE2"/>
  <rect x="30.8" y="34.5" width="2.4" height="4" fill="#F2EDE2"/>
  <circle cx="26" cy="40.5" r="2.7" fill="#E8D5AE" stroke="#1A3A2A" stroke-width="0.9"/>
  <circle cx="32" cy="40.5" r="2.7" fill="#E8D5AE" stroke="#1A3A2A" stroke-width="0.9"/>
  <circle cx="38" cy="40.5" r="2.7" fill="#E8D5AE" stroke="#1A3A2A" stroke-width="0.9"/>
</svg>
"""


def theme_toggle_icons_svg() -> str:
    """Компактные inline-иконки переключения темы (луна и солнце) без xmlns."""
    return (
        '<svg class="theme-icon theme-icon-moon" width="15" height="15" viewBox="0 0 20 20" aria-hidden="true">'
        '<path d="M16.6 12.7A7 7 0 0 1 7.3 3.4a7 7 0 1 0 9.3 9.3Z" fill="currentColor"/>'
        '</svg>'
        '<svg class="theme-icon theme-icon-sun" width="15" height="15" viewBox="0 0 20 20" aria-hidden="true">'
        '<circle cx="10" cy="10" r="3.6" fill="currentColor"/>'
        '<g stroke="currentColor" stroke-width="1.8" stroke-linecap="round">'
        '<line x1="10" y1="1.8" x2="10" y2="4.1"/>'
        '<line x1="10" y1="15.9" x2="10" y2="18.2"/>'
        '<line x1="1.8" y1="10" x2="4.1" y2="10"/>'
        '<line x1="15.9" y1="10" x2="18.2" y2="10"/>'
        '<line x1="4.2" y1="4.2" x2="5.8" y2="5.8"/>'
        '<line x1="14.2" y1="14.2" x2="15.8" y2="15.8"/>'
        '<line x1="15.8" y1="4.2" x2="14.2" y2="5.8"/>'
        '<line x1="5.8" y1="14.2" x2="4.2" y2="15.8"/>'
        '</g></svg>'
    )


def _burger_log(dx: float, cy: float) -> str:
    """Одно бревно бургер-иконки: ствол с корой и торец с годовым кольцом справа."""
    x0 = 3.5 + dx
    cut = 24.5 + dx
    return (
        f'<rect class="log-body" x="{x0:g}" y="{cy - 2.1:g}" width="21" height="4.2" rx="2.1"/>'
        f'<path class="log-bark" d="M{x0 + 4.5:g} {cy + 0.2:g}h7"/>'
        f'<circle class="log-cut" cx="{cut:g}" cy="{cy:g}" r="2.55"/>'
        f'<circle class="log-ring" cx="{cut:g}" cy="{cy:g}" r="0.9"/>'
    )


def burger_logs_svg() -> str:
    """Иконка меню «три бревна» (штабель со сдвигом среднего бревна) без xmlns.

    Цвета задаются через CSS: ствол и кора — currentColor, торец — латунь, кольцо — хвоя.
    """
    logs = _burger_log(0, 4.5) + _burger_log(-2.5, 12) + _burger_log(0, 19.5)
    return (
        '<svg class="burger-logs" width="28" height="24" viewBox="0 0 28 24" '
        'aria-hidden="true" focusable="false">'
        f'{logs}</svg>'
    )


def close_icon_svg() -> str:
    """Крестик закрытия панели меню без xmlns."""
    return (
        '<svg class="close-icon" width="20" height="20" viewBox="0 0 20 20" aria-hidden="true" focusable="false">'
        '<path d="M5 5l10 10M15 5L5 15" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/>'
        '</svg>'
    )


def chevron_up_svg() -> str:
    """Шеврон «вверх» для круглой кнопки возврата к началу страницы без xmlns."""
    return (
        '<svg class="to-top-icon" width="24" height="24" viewBox="0 0 24 24" aria-hidden="true" focusable="false">'
        '<path d="M6.5 14.5L12 9l5.5 5.5" fill="none" stroke="currentColor" stroke-width="2.4" '
        'stroke-linecap="round" stroke-linejoin="round"/>'
        '</svg>'
    )


def otc_stamp_svg(stamp_key: str) -> str:
    """Векторные штампы ОТК в стиле заводского контроля (адаптивны к светлой и тёмной темам)."""
    stamps = {
        "gost": ("ГОСТ 8486-86", "КОНТРОЛЬ СОРТА", "otc-stamp--red"),
        "lease": ("ЛЕСОЗАГОТОВКА", "И ПЕРЕРАБОТКА", "otc-stamp--pine"),
        "fgis": ("ЭСД ФГИС ЛК", "НА КАЖДУЮ ПАРТИЮ", "otc-stamp--pine"),
        "export": ("ЭКСПОРТ В СНГ", "ТН ВЭД 4407", "otc-stamp--red"),
        "heritage": ("РАБОТАЕМ", "С 1930-Х ГОДОВ", "otc-stamp--pine"),
    }
    top, bottom, variant = stamps[stamp_key]
    return f"""<svg class="otc-stamp {variant}" viewBox="0 0 184 64" width="184" height="64" role="img" aria-label="{top} {bottom}">
  <rect x="2" y="2" width="180" height="60" rx="3" fill="none" stroke="currentColor" stroke-width="2.5"/>
  <rect x="6" y="6" width="172" height="52" rx="1" fill="none" stroke="currentColor" stroke-width="1" stroke-dasharray="4 2"/>
  <line x1="10" y1="32" x2="174" y2="32" stroke="currentColor" stroke-width="1.2"/>
  <polygon points="18,19 21,14 24,19" fill="currentColor"/>
  <polygon points="160,19 163,14 166,19" fill="currentColor"/>
  <text x="92" y="24" text-anchor="middle" fill="currentColor" font-family="'Russo One', 'Bahnschrift', sans-serif" font-size="12.5" letter-spacing="0.6">{top}</text>
  <text x="92" y="49" text-anchor="middle" fill="currentColor" font-family="'JetBrains Mono', monospace" font-size="12" font-weight="700" letter-spacing="0.5">{bottom}</text>
</svg>"""


def m5_corridor_map_svg() -> str:
    """Локальная векторная схема логистических коридоров от Кузнецка (адаптивна к светлой и тёмной темам)."""
    return """<svg class="m5-map-svg" viewBox="0 0 760 400" width="760" height="400" role="img" aria-label="Схема маршрутов доставки из Кузнецка по России, в Казахстан и Узбекистан">
  <rect class="m5-map-bg" x="0" y="0" width="760" height="400" stroke-width="1.5"/>
  <!-- Сетка ЕСКД -->
  <g class="m5-map-grid" stroke-width="0.6">
    <line x1="0" y1="80" x2="760" y2="80"/>
    <line x1="0" y1="160" x2="760" y2="160"/>
    <line x1="0" y1="240" x2="760" y2="240"/>
    <line x1="0" y1="320" x2="760" y2="320"/>
    <line x1="152" y1="0" x2="152" y2="400"/>
    <line x1="304" y1="0" x2="304" y2="400"/>
    <line x1="456" y1="0" x2="456" y2="400"/>
    <line x1="608" y1="0" x2="608" y2="400"/>
  </g>
  <!-- Основные магистрали от Кузнецка -->
  <g fill="none" stroke-linecap="round">
    <!-- Трасса М-5 Пенза - Кузнецк - Самара -->
    <path class="m5-route-m5" d="M 190,115 L 285,120 L 420,108" stroke-width="4.5"/>
    <!-- Коридор Поволжье - Юг (Саратов - Волгоград - Ростов - Краснодар / Ставрополь) -->
    <path class="m5-route-ru" d="M 285,120 L 245,195 L 210,275 L 125,315 L 85,365" stroke-width="4"/>
    <path class="m5-route-ru" d="M 210,275 L 215,365" stroke-width="3" stroke-dasharray="6 4"/>
    <!-- Экспортный коридор РК / РУз -->
    <path class="m5-route-ex" d="M 420,108 L 510,185 L 615,220 L 705,335" stroke-width="4" stroke-dasharray="8 4"/>
  </g>
  <!-- Узлы городов (связаны с data-route-id для подсветки из JS) -->
  <g class="map-node" data-route-id="penza-kuznetsk" tabindex="0">
    <circle class="m5-node-hub" cx="285" cy="120" r="12" stroke-width="2.5"/>
    <circle class="m5-node-penza" cx="190" cy="115" r="6"/>
    <rect class="m5-hub-tag" x="225" y="76" width="170" height="26" stroke-width="1.5"/>
    <text class="m5-hub-tag-text" x="310" y="93" text-anchor="middle" font-family="'JetBrains Mono', monospace" font-size="10.5" font-weight="700">КУЗНЕЦК, ДВОРИКИ</text>
    <text class="m5-city-label" x="155" y="106" text-anchor="middle" font-family="'Golos Text', sans-serif" font-size="11" font-weight="700">Пенза (≈120 км)</text>
  </g>
  <g class="map-node" data-route-id="samara" tabindex="0">
    <circle class="m5-node-ru" cx="420" cy="108" r="7.5" stroke-width="2"/>
    <text class="m5-city-label" x="425" y="94" font-family="'Golos Text', sans-serif" font-size="11.5" font-weight="700">Самара (≈270 км)</text>
  </g>
  <g class="map-node" data-route-id="saratov" tabindex="0">
    <circle class="m5-node-ru" cx="245" cy="195" r="7" stroke-width="2"/>
    <text class="m5-city-label" x="260" y="200" font-family="'Golos Text', sans-serif" font-size="11.5" font-weight="700">Саратов (≈230 км)</text>
  </g>
  <g class="map-node" data-route-id="volgograd" tabindex="0">
    <circle class="m5-node-ru" cx="210" cy="275" r="7" stroke-width="2"/>
    <text class="m5-city-label" x="225" y="279" font-family="'Golos Text', sans-serif" font-size="11.5" font-weight="700">Волгоград (≈600 км)</text>
  </g>
  <g class="map-node" data-route-id="rostov" tabindex="0">
    <circle class="m5-node-ru" cx="125" cy="315" r="7" stroke-width="2"/>
    <text class="m5-city-label" x="112" y="308" text-anchor="end" font-family="'Golos Text', sans-serif" font-size="11" font-weight="700">Ростов-на-Дону</text>
    <text class="m5-city-label" x="112" y="321" text-anchor="end" font-family="'Golos Text', sans-serif" font-size="10.2" font-weight="700">(≈1080 км)</text>
  </g>
  <g class="map-node" data-route-id="krasnodar" tabindex="0">
    <circle class="m5-node-ru" cx="85" cy="365" r="7" stroke-width="2"/>
    <text class="m5-city-label" x="20" y="388" font-family="'Golos Text', sans-serif" font-size="11" font-weight="700">Краснодар (≈1340 км)</text>
  </g>
  <g class="map-node" data-route-id="stavropol" tabindex="0">
    <circle class="m5-node-ru" cx="215" cy="365" r="7" stroke-width="2"/>
    <text class="m5-city-label" x="228" y="370" font-family="'Golos Text', sans-serif" font-size="11" font-weight="700">Ставрополь (≈1250 км)</text>
  </g>
  <g class="map-node" data-route-id="uralsk" tabindex="0">
    <circle class="m5-node-ex" cx="510" cy="185" r="7.5" stroke-width="1.5"/>
    <text class="m5-city-label" x="524" y="182" font-family="'Golos Text', sans-serif" font-size="11.5" font-weight="700">Уральск (≈570 км)</text>
  </g>
  <g class="map-node" data-route-id="aktobe" tabindex="0">
    <circle class="m5-node-ex" cx="615" cy="220" r="7.5" stroke-width="1.5"/>
    <text class="m5-city-label" x="628" y="218" text-anchor="start" font-family="'Golos Text', sans-serif" font-size="11.5" font-weight="700">Актобе (≈950 км)</text>
  </g>
  <g class="map-node" data-route-id="tashkent" tabindex="0">
    <circle class="m5-node-ex-end" cx="705" cy="335" r="8" stroke-width="1.5"/>
    <text class="m5-city-label" x="685" y="362" text-anchor="end" font-family="'Golos Text', sans-serif" font-size="11.5" font-weight="700">Ташкент (≈2610 км)</text>
  </g>
  <!-- Рамка легенды ЕСКД -->
  <rect class="m5-legend-box" x="14" y="14" width="230" height="58" stroke-width="1.2"/>
  <text class="m5-legend-title" x="24" y="32" font-family="'JetBrains Mono', monospace" font-size="10.5" font-weight="700">СХЕМА МАРШРУТОВ ДОСТАВКИ</text>
  <line class="m5-route-ru" x1="24" y1="43" x2="54" y2="43" stroke-width="3.5"/>
  <text class="m5-legend-text" x="62" y="47" font-family="'Golos Text', sans-serif" font-size="10">Россия: Поволжье и Юг</text>
  <line class="m5-route-ex" x1="24" y1="59" x2="54" y2="59" stroke-width="3.5" stroke-dasharray="6 3"/>
  <text class="m5-legend-text" x="62" y="63" font-family="'Golos Text', sans-serif" font-size="10">Экспорт: Казахстан, Узбекистан</text>
</svg>"""
