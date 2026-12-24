# -*- coding: utf-8 -*-
"""
Единый источник данных сайта ООО «Леспромхоз „Кузнецкий“» (kuzlesprom.ru).

Реквизиты сверены с ЕГРЮЛ.
Историческая справка содержит только подтверждённые сведения.
После правки этого файла выполните: python -B tools/build_site.py
"""

from urllib.parse import quote

# ==============================================================================
# КОНТАКТЫ И ОСНОВНЫЕ НАСТРОЙКИ (меняются в одной строке)
# ==============================================================================
SITE_URL = "https://kuzlesprom.ru"
SALES_PHONE = "+7 (84157) 4-23-40"
SALES_PHONE_TEL = "+78415742340"
SALES_CONTACT = "Захаров Виктор Васильевич, директор"
# Почтовый ящик info@kuzlesprom.ru нужно создать после регистрации домена (см. README.md).
EMAIL = "info@kuzlesprom.ru"
# Режим работы отдела продаж. Пустая строка — блок на сайте не показывается.
WORK_HOURS = ""

DEFAULT_TAX_MODE = "vat5"
EXPORT_VAT_DIVISOR = 1.05  # экспортная цена = цена с НДС 5 % / 1,05

# Согласованные цены (с НДС 5 % для поставок по России).
# Для пеллет цена на экспорт (НДС 0 %) также 12 000 ₽/т (export_divisor = 1.0).
PINE_EDGED_PRICE = 18000
PINE_UNEDGED_PRICE_MIN = 7000
PINE_UNEDGED_PRICE_MAX = 10000
PINE_UNEDGED_PRICE_STEP = 500
PELLETS_PRICE_TON = 12000

PRICING = {
    "pine_edged": {
        "mode": "fixed",
        "base": PINE_EDGED_PRICE,
        "min": PINE_EDGED_PRICE,
        "max": PINE_EDGED_PRICE,
        "step": 0,
        "unit": "м³",
        "export_divisor": EXPORT_VAT_DIVISOR,
    },
    "pine_unedged": {
        "mode": "range",
        "base": PINE_UNEDGED_PRICE_MIN,
        "min": PINE_UNEDGED_PRICE_MIN,
        "max": PINE_UNEDGED_PRICE_MAX,
        "step": PINE_UNEDGED_PRICE_STEP,
        "unit": "м³",
        "export_divisor": EXPORT_VAT_DIVISOR,
    },
    "pellets": {
        "mode": "fixed",
        "base": PELLETS_PRICE_TON,
        "min": PELLETS_PRICE_TON,
        "max": PELLETS_PRICE_TON,
        "step": 0,
        "unit": "т",
        "export_divisor": 1.0,
    },
}

# ==============================================================================
# РЕКВИЗИТЫ (ЕГРЮЛ)
# ==============================================================================
COMPANY = {
    "brand": "Леспромхоз «Кузнецкий»",
    "legal_full_name": "Общество с ограниченной ответственностью «Леспромхоз „Кузнецкий“»",
    "legal_name": "ООО «Леспромхоз „Кузнецкий“»",
    "inn": "5819000034",
    "kpp": "580301001",
    "ogrn": "1025800547410",
    "okpo": "05042457",
    "okved_main": "16.10.2 — производство пиломатериалов, профилированных по кромке; производство древесного полотна, древесной муки, технологической щепы и стружки",
    "registered": "24.06.2000",
    "registered_iso": "2000-06-24",
    "legal_address": "442510, Пензенская обл., Кузнецкий р-н, с. Дворики, ул. Индустриальная, стр. 11",
    "postal_code": "442510",
    "region": "Пензенская область",
    "locality": "Кузнецкий район, с. Дворики",
    "street": "ул. Индустриальная, стр. 11",
    "director_title": "Директор",
    "director_name": "Захаров Виктор Васильевич",
    "staff": "более 40 сотрудников",
    "phone": SALES_PHONE,
    "phone_tel": SALES_PHONE_TEL,
    "phone_contact": SALES_CONTACT,
    "email": EMAIL,
    "work_hours": WORK_HOURS,
    "consent_version": "consent-v1.3-2026-12-5819000034",
}


def _ymaps_text(address: str) -> str:
    return "https://yandex.ru/maps/?text=" + quote(address, safe="")


PRODUCTION_SITES = [
    {
        "id": "kuznetsk",
        "label": "Основная площадка",
        "title": "г. Кузнецк",
        "address": "Пензенская обл., г. Кузнецк, ул. Республики, 15",
        "role": "Лесопиление, сушка и строгание, приёмка заказов и отгрузка автотранспортом.",
        "map_url": _ymaps_text("Пензенская область, Кузнецк, улица Республики, 15"),
    },
    {
        "id": "dvoriki",
        "label": "Производство и юридический адрес",
        "title": "с. Дворики",
        "address": "442510, Пензенская обл., Кузнецкий р-н, с. Дворики, ул. Индустриальная, стр. 11",
        "role": "Историческая площадка Двориковского леспромхоза в составе единого предприятия: распиловка круглого леса, обрезная доска, брус и тарная доска.",
        "map_url": _ymaps_text("Пензенская область, Кузнецкий район, село Дворики, улица Индустриальная, 11"),
    },
    {
        "id": "yasnaya",
        "label": "Пеллетный цех",
        "title": "с. Ясная Поляна",
        "address": "Пензенская обл., Кузнецкий р-н, с. Ясная Поляна, ул. Кирпичная, 1",
        "role": "Производство тёмных топливных пеллет Ø 8 мм из хвойных опилок и стружки собственного лесопиления, фасовка в мешки по 45 кг на паллетах или биг-бэги.",
        "map_url": "https://yandex.ru/maps/?pt=46.649305,53.037049&z=16&l=map",
    },
]

# Историческая справка — только подтверждённые сведения (38-ФЗ, ст. 5).
HERITAGE_BLOCKS = [
    {
        "period": "1930-е годы",
        "tag": "Начало",
        "title": "Кузнецкий леспромхоз в системе треста «Средлес»",
        "text": "В годы первых пятилеток Кузнецкий леспромхоз вёл заготовку и вывозку древесины в восточной части нынешней Пензенской области и входил в систему Средне-Волжского лесного треста «Средлес», образованного в 1929 году. Документы предприятия хранятся в Государственном архиве Пензенской области (фонд Р-430).",
    },
    {
        "period": "1940–1980-е",
        "tag": "Две лесные школы",
        "title": "Кузнецкий и Двориковский леспромхозы",
        "text": "В советские десятилетия наряду с Кузнецким леспромхозом (объединения «Пензолес» и «Волгостройлес», фонды ГАПО Р-430 и Р-1744) в лесном массиве на берегах реки Каслей-Кадада работал Двориковский леспромхоз. Для села Дворики и Двориковского лесничества он стал базовым лесозаготовительным и лесопильным хозяйством, где сложились трудовые династии вальщиков, рамщиков и станочников.",
    },
    {
        "period": "С 2000 года",
        "tag": "Объединение",
        "title": "Единое предприятие — ООО «Леспромхоз „Кузнецкий“»",
        "text": "Кузнецкий и Двориковский леспромхозы объединились в одно предприятие. Общество зарегистрировано 24 июня 2000 года с юридическим адресом на исторической промышленной площадке в с. Дворики (ул. Индустриальная, стр. 11), основной вид деятельности — производство пиломатериалов (ОКВЭД 16.10.2). Руководит объединённым производством директор Виктор Васильевич Захаров.",
    },
    {
        "period": "3 площадки",
        "tag": "Производство",
        "title": "Кузнецк, Дворики, Ясная Поляна",
        "text": "Сегодня объединённая база работает в едином технологическом цикле: лесопиление, камерная сушка и строгание ведутся на площадках в г. Кузнецке и с. Дворики, а опилки и стружка перерабатываются в топливные пеллеты в цехе в с. Ясная Поляна. На предприятии трудится более 40 сотрудников.",
    },
]

TRUCK_LIMITS = {
    "weight_limit_kg": 21500,   # допустимая масса груза автопоезда с тентованным полуприцепом
    "target_volume_m3": 38.0,   # ориентир по объёму пакетированного пиломатериала длиной 6 м
}

VAT_MODES = {
    "vat5": {
        "id": "vat5",
        "label": "Россия, НДС 5 %",
        "short": "НДС 5 %",
        "badge": "Цены с НДС 5 %",
        "note": "Поставки по России: цены указаны с НДС 5 %, выставляем УПД.",
    },
    "export_vat0": {
        "id": "export_vat0",
        "label": "Экспорт, НДС 0 %",
        "short": "Экспорт",
        "badge": "Экспорт, без НДС",
        "note": "Экспорт пиломатериалов в Казахстан и Узбекистан по ставке НДС 0 %.",
    },
}

WOOD_SPECIES = {
    "pine": {"id": "pine", "name": "Сосна", "densities": {"ev": 760, "trans": 540, "dry": 480}},
    "spruce": {"id": "spruce", "name": "Ель", "densities": {"ev": 720, "trans": 500, "dry": 450}},
    "birch": {"id": "birch", "name": "Берёза", "densities": {"ev": 880, "trans": 680, "dry": 630}},
    "oak": {"id": "oak", "name": "Дуб", "densities": {"ev": 980, "trans": 760, "dry": 700}},
    "aspen": {"id": "aspen", "name": "Осина", "densities": {"ev": 740, "trans": 520, "dry": 470}},
}

MOISTURE_MODES = {
    "ev": {"id": "ev", "label": "Естественная влажность", "short": "естественной влажности"},
    "trans": {"id": "trans", "label": "Транспортная сушка 18–22 %", "short": "транспортной сушки"},
    "dry": {"id": "dry", "label": "Камерная сушка 8–12 %", "short": "камерной сушки"},
}

NAV_ITEMS = [
    {"id": "index", "href": "./index.html", "label": "Главная"},
    {"id": "doska-brus", "href": "./doska-brus.html", "label": "Доска и брус"},
    {"id": "tara-pallety", "href": "./tara-pallety.html", "label": "Тара и пеллеты"},
    {"id": "mebel-stolyarka", "href": "./mebel-stolyarka.html", "label": "Мебельная заготовка"},
    {"id": "kruglyak-fankryazh", "href": "./kruglyak-fankryazh.html", "label": "Круглый лес"},
    {"id": "export-sng", "href": "./export-sng.html", "label": "Экспорт"},
    {"id": "calculator", "href": "./calculator.html", "label": "Калькулятор"},
    {"id": "o-predpriyatii", "href": "./o-predpriyatii.html", "label": "О предприятии"},
    {"id": "kontakty", "href": "./kontakty.html", "label": "Контакты"},
]

# Товарные направления (на сайте — раздел «Продукция»)
CLUSTERS = [
    {
        "id": "doska-brus",
        "title": "Обрезная доска и брус",
        "subtitle": "ГОСТ 8486-86, сухая строганая доска, стеновой брус",
        "href": "./doska-brus.html",
        "img": "./assets/img/cluster-doska-brus.webp",
        "img_alt": "Торцы сосновой обрезной доски и бруса первого сорта в пакете на прокладках",
        "summary": "Обрезная сосновая доска и брус любого сечения (18 000 ₽/м³), необрезная сосновая доска (от 7 000 до 10 000 ₽/м³), сухая строганая доска и стеновой брус.",
        "featured_skus": ["db-50-150-6000", "db-25-150-6000", "db-unedged-25-6000"],
    },
    {
        "id": "tara-pallety",
        "title": "Тарная доска, заготовка для поддонов и пеллеты",
        "subtitle": "ГОСТ 33757-2016, ГОСТ 33103.2-2017, мешки 45 кг и биг-бэги",
        "href": "./tara-pallety.html",
        "img": "./assets/img/cluster-tara-pallet.webp",
        "img_alt": "Склад заготовки для поддонов 22×100 мм и бруска на проветриваемых прокладках",
        "summary": "Доска 22×100×1200 и 22×145×1200 мм, брусок 75×100 мм, доска 2–3-го сорта и тёмные хвойные пеллеты Ø 8 мм (12 000 ₽/т).",
        "featured_skus": ["tp-22-100-1200", "tp-22-145-1200", "tp-pellets-8mm-ind"],
    },
    {
        "id": "mebel-stolyarka",
        "title": "Мебельный брусок и столярная доска",
        "subtitle": "Берёза, дуб, сосна, осина, камерная сушка 8–12 %",
        "href": "./mebel-stolyarka.html",
        "img": "./assets/img/cluster-mebel-birch.webp",
        "img_alt": "Сухая калиброванная берёзовая и дубовая доска на тележке у сушильной камеры",
        "summary": "Каркасный брусок, столярная и строганая доска для мебельных фабрик Кузнецка, Пензы и Поволжья — поставки по графику.",
        "featured_skus": ["ms-40-50-3000-birch", "ms-50-150-3000-birch", "ms-profiled-20-140-3000"],
    },
    {
        "id": "kruglyak-fankryazh",
        "title": "Круглый лес",
        "subtitle": "ГОСТ 9462-2025, ГОСТ 9463-2025, только по России",
        "href": "./kruglyak-fankryazh.html",
        "img": "./assets/img/cluster-kruglyak-timber.webp",
        "img_alt": "Лесовоз с гидроманипулятором, гружённый берёзовым фанкряжем и сосновым пиловочником",
        "summary": "Берёзовый фанкряж от 18 см, пиловочник от 16 см, балансы и техсырьё, рудничная стойка. Отгрузка лесовозами.",
        "featured_skus": ["kr-fankryazh-18", "kr-pilo-pine-16", "kr-balance-dsp"],
    },
    {
        "id": "export-sng",
        "title": "Экспорт пиломатериалов",
        "subtitle": "Казахстан, Узбекистан, ТН ВЭД 4407, НДС 0 %",
        "href": "./export-sng.html",
        "img": "./assets/img/cluster-export-cis.webp",
        "img_alt": "Тентованный автопоезд с экспортными пакетами пиломатериала и фитосанитарными бирками",
        "summary": "Пиломатериалы транспортной сушки с антисептированием, фитосанитарным сертификатом и полным пакетом документов.",
        "featured_skus": ["ex-50-150-6000", "ex-50-200-6000", "ex-150-150-6000"],
    },
    {
        "id": "calculator",
        "title": "Калькулятор загрузки",
        "subtitle": "Объём, масса, загрузка машины, бланк запроса",
        "href": "./calculator.html",
        "img": "./assets/img/hero-sawmill-truck.webp",
        "img_alt": "Погрузка пакетов шестиметровой обрезной доски погрузчиком в тентованный полуприцеп",
        "summary": "Соберите партию из нескольких позиций, проверьте массу и объём груза и отправьте запрос коммерческого предложения.",
        "featured_skus": ["db-50-150-6000", "db-unedged-25-6000", "tp-pellets-8mm-ind"],
    },
]


def _sku(**kw):
    kw.setdefault("unit", "м³")
    kw.setdefault("domestic_only", False)
    return kw


EV = ("ev", "Естественная влажность")
TR = ("trans", "Транспортная сушка 18–22 %")
KD = ("dry", "Камерная сушка 8–12 %")

# Номенклатура: price_group = pine_edged (18 000 ₽/м³), pine_unedged (от 7 000 до 10 000 ₽/м³),
# pellets (12 000 ₽/т и в РФ, и на экспорт), on_request и roundwood (по запросу).
SKUS = [
    # --- Обрезная доска и брус ---
    _sku(id="db-25-100-6000", cluster="doska-brus", kind="Доска обрезная", dims="25×100×6000", t=25, w=100, l=6000,
         species="pine", species_label="Сосна, ель", grade="1-й сорт", grade_group="1", gost="ГОСТ 8486-86",
         moisture=EV[0], moisture_label=EV[1], pcs_m3=66.67, pack_m3=4.50, truck_max_m3=28.2,
         price_group="pine_edged", note="Обрешётка, настил, подшивка"),
    _sku(id="db-25-150-6000", cluster="doska-brus", kind="Доска обрезная", dims="25×150×6000", t=25, w=150, l=6000,
         species="pine", species_label="Сосна, ель", grade="1-й сорт", grade_group="1", gost="ГОСТ 8486-86",
         moisture=EV[0], moisture_label=EV[1], pcs_m3=44.44, pack_m3=4.50, truck_max_m3=28.2,
         price_group="pine_edged", note="Кровельная обрешётка, забор"),
    _sku(id="db-25-200-6000", cluster="doska-brus", kind="Доска обрезная", dims="25×200×6000", t=25, w=200, l=6000,
         species="pine", species_label="Сосна, ель", grade="1-й сорт", grade_group="1", gost="ГОСТ 8486-86",
         moisture=EV[0], moisture_label=EV[1], pcs_m3=33.33, pack_m3=4.50, truck_max_m3=28.2,
         price_group="pine_edged", note="Широкая доска толщиной 25 мм"),
    _sku(id="db-32-150-6000", cluster="doska-brus", kind="Доска обрезная", dims="32×150×6000", t=32, w=150, l=6000,
         species="pine", species_label="Сосна", grade="1-й сорт", grade_group="1", gost="ГОСТ 8486-86",
         moisture=EV[0], moisture_label=EV[1], pcs_m3=34.72, pack_m3=4.32, truck_max_m3=28.2,
         price_group="pine_edged", note="Черновой пол, кровля"),
    _sku(id="db-40-150-6000", cluster="doska-brus", kind="Доска обрезная", dims="40×150×6000", t=40, w=150, l=6000,
         species="pine", species_label="Сосна, ель", grade="1-й сорт", grade_group="1", gost="ГОСТ 8486-86",
         moisture=EV[0], moisture_label=EV[1], pcs_m3=27.78, pack_m3=4.32, truck_max_m3=28.2,
         price_group="pine_edged", note="Строительные леса, настилы"),
    _sku(id="db-40-200-6000", cluster="doska-brus", kind="Доска обрезная", dims="40×200×6000", t=40, w=200, l=6000,
         species="pine", species_label="Сосна", grade="1-й сорт", grade_group="1", gost="ГОСТ 8486-86",
         moisture=EV[0], moisture_label=EV[1], pcs_m3=20.83, pack_m3=4.32, truck_max_m3=28.2,
         price_group="pine_edged", note="Черновой пол, стропила"),
    _sku(id="db-50-100-6000", cluster="doska-brus", kind="Доска обрезная", dims="50×100×6000", t=50, w=100, l=6000,
         species="pine", species_label="Сосна, ель", grade="1-й сорт", grade_group="1", gost="ГОСТ 8486-86",
         moisture=EV[0], moisture_label=EV[1], pcs_m3=33.33, pack_m3=4.50, truck_max_m3=28.2,
         price_group="pine_edged", note="Каркасное домостроение, стойки"),
    _sku(id="db-50-150-6000", cluster="doska-brus", kind="Доска обрезная", dims="50×150×6000", t=50, w=150, l=6000,
         species="pine", species_label="Сосна", grade="1-й сорт", grade_group="1", gost="ГОСТ 8486-86",
         moisture=EV[0], moisture_label=EV[1], pcs_m3=22.22, pack_m3=4.50, truck_max_m3=28.2,
         price_group="pine_edged", note="Самый ходовой размер: лаги, стропила, каркас"),
    _sku(id="db-50-200-6000", cluster="doska-brus", kind="Доска обрезная", dims="50×200×6000", t=50, w=200, l=6000,
         species="pine", species_label="Сосна", grade="1-й сорт", grade_group="1", gost="ГОСТ 8486-86",
         moisture=EV[0], moisture_label=EV[1], pcs_m3=16.67, pack_m3=4.50, truck_max_m3=28.2,
         price_group="pine_edged", note="Перекрытия, несущие стропила"),
    _sku(id="db-100-100-6000", cluster="doska-brus", kind="Брус", dims="100×100×6000", t=100, w=100, l=6000,
         species="pine", species_label="Сосна", grade="1-й сорт", grade_group="1", gost="ГОСТ 8486-86",
         moisture=EV[0], moisture_label=EV[1], pcs_m3=16.67, pack_m3=4.80, truck_max_m3=28.2,
         price_group="pine_edged", note="Стойки, мауэрлат, балки"),
    _sku(id="db-100-150-6000", cluster="doska-brus", kind="Брус", dims="100×150×6000", t=100, w=150, l=6000,
         species="pine", species_label="Сосна", grade="1-й сорт", grade_group="1", gost="ГОСТ 8486-86",
         moisture=EV[0], moisture_label=EV[1], pcs_m3=11.11, pack_m3=4.50, truck_max_m3=28.2,
         price_group="pine_edged", note="Обвязка, перекрытия"),
    _sku(id="db-150-150-6000", cluster="doska-brus", kind="Брус", dims="150×150×6000", t=150, w=150, l=6000,
         species="pine", species_label="Сосна", grade="1-й сорт", grade_group="1", gost="ГОСТ 8486-86",
         moisture=EV[0], moisture_label=EV[1], pcs_m3=7.41, pack_m3=4.05, truck_max_m3=28.2,
         price_group="pine_edged", note="Стены, прогоны, опоры"),
    _sku(id="db-150-200-6000", cluster="doska-brus", kind="Брус", dims="150×200×6000", t=150, w=200, l=6000,
         species="pine", species_label="Сосна", grade="1-й сорт", grade_group="1", gost="ГОСТ 8486-86",
         moisture=EV[0], moisture_label=EV[1], pcs_m3=5.56, pack_m3=4.32, truck_max_m3=28.2,
         price_group="pine_edged", note="Несущие балки и перекрытия"),
    _sku(id="db-200-200-6000", cluster="doska-brus", kind="Брус", dims="200×200×6000", t=200, w=200, l=6000,
         species="pine", species_label="Сосна", grade="1-й сорт", grade_group="1", gost="ГОСТ 8486-86",
         moisture=EV[0], moisture_label=EV[1], pcs_m3=4.17, pack_m3=4.80, truck_max_m3=28.2,
         price_group="pine_edged", note="Балки больших пролётов, колонны"),
    _sku(id="db-40-50-6000", cluster="doska-brus", kind="Брусок", dims="40×50×6000", t=40, w=50, l=6000,
         species="pine", species_label="Сосна, ель", grade="1-й сорт", grade_group="1", gost="ГОСТ 8486-86",
         moisture=TR[0], moisture_label=TR[1], pcs_m3=83.33, pack_m3=3.60, truck_max_m3=38.0,
         price_group="on_request", note="Контробрешётка, вентилируемый фасад"),
    _sku(id="db-50-50-6000", cluster="doska-brus", kind="Брусок", dims="50×50×6000", t=50, w=50, l=6000,
         species="pine", species_label="Сосна, ель", grade="1-й сорт", grade_group="1", gost="ГОСТ 8486-86",
         moisture=TR[0], moisture_label=TR[1], pcs_m3=66.67, pack_m3=4.50, truck_max_m3=38.0,
         price_group="on_request", note="Лаги, обрешётка, каркас кровли"),
    _sku(id="db-50-150-6000-g2", cluster="doska-brus", kind="Доска обрезная", dims="50×150×6000", t=50, w=150, l=6000,
         species="pine", species_label="Сосна, ель", grade="2-й сорт", grade_group="2-3", gost="ГОСТ 8486-86",
         moisture=EV[0], moisture_label=EV[1], pcs_m3=22.22, pack_m3=4.50, truck_max_m3=28.2,
         price_group="on_request", note="Опалубка, черновые настилы"),
    _sku(id="db-unedged-25-6000", cluster="doska-brus", kind="Доска необрезная", dims="25×100–250×6000",
         index_label="Доска необрезная 25×6000", t=25, w=175, l=6000,
         species="pine", species_label="Сосна", grade="1–2-й сорт", grade_group="2-3", gost="ГОСТ 8486-86",
         moisture=EV[0], moisture_label=EV[1], pcs_m3=38.10, pack_m3=4.00, truck_max_m3=28.2,
         price_group="pine_unedged", note="Обшивка, черновые полы, опалубка, хозяйственные постройки"),
    _sku(id="db-unedged-50-6000", cluster="doska-brus", kind="Доска необрезная", dims="40–50×120–300×6000",
         index_label="Доска необрезная 40–50×6000", t=50, w=200, l=6000,
         species="pine", species_label="Сосна", grade="1–2-й сорт", grade_group="2-3", gost="ГОСТ 8486-86",
         moisture=EV[0], moisture_label=EV[1], pcs_m3=16.67, pack_m3=4.00, truck_max_m3=28.2,
         price_group="pine_unedged", note="Стропильные заготовки, настилы, столярный раскрой"),
    _sku(id="db-25-150-6000-birch", cluster="doska-brus", kind="Доска обрезная лиственная", dims="25×150×6000", t=25, w=150, l=6000,
         species="birch", species_label="Берёза, осина", grade="1–2-й сорт", grade_group="1", gost="ГОСТ 2695-83",
         moisture=EV[0], moisture_label=EV[1], pcs_m3=44.44, pack_m3=4.50, truck_max_m3=24.4,
         price_group="on_request", note="Тара, прокладки, вспомогательные настилы"),
    _sku(id="db-planed-45-145-6000", cluster="doska-brus", kind="Доска сухая строганая", dims="45×145×6000", t=45, w=145, l=6000,
         species="pine", species_label="Сосна", grade="Сорт АВ", grade_group="0-1", gost="ГОСТ 8242-88",
         moisture="dry", moisture_label="Камерная сушка 10–14 %", pcs_m3=25.54, pack_m3=3.52, truck_max_m3=38.0,
         price_group="on_request", note="Калиброванная, с фаской — для каркасных домов"),
    _sku(id="db-shpunt-36-135-6000", cluster="doska-brus", kind="Доска пола шпунтованная", dims="36×135×6000", t=36, w=135, l=6000,
         species="pine", species_label="Сосна, ель", grade="Сорт АВ", grade_group="0-1", gost="ГОСТ 8242-88",
         moisture="dry", moisture_label="Камерная сушка 10–12 %", pcs_m3=34.29, pack_m3=3.20, truck_max_m3=38.0,
         price_group="on_request", note="Шпунт-паз, четырёхстороннее строгание"),
    _sku(id="db-house-145-145-6000", cluster="doska-brus", kind="Брус стеновой профилированный", dims="145×145×6000", t=145, w=145, l=6000,
         species="pine", species_label="Сосна", grade="1-й сорт", grade_group="1", gost="ГОСТ 8242-88",
         moisture="trans", moisture_label="Транспортная сушка 16–18 %", pcs_m3=7.93, pack_m3=4.03, truck_max_m3=38.0,
         price_group="on_request", note="Для домов и бань"),
    _sku(id="db-house-190-145-6000", cluster="doska-brus", kind="Брус стеновой", dims="190×145×6000", t=190, w=145, l=6000,
         species="pine", species_label="Сосна", grade="1-й сорт", grade_group="1", gost="ГОСТ 8486-86",
         moisture="trans", moisture_label="Транспортная сушка 16–18 %", pcs_m3=6.05, pack_m3=4.13, truck_max_m3=38.0,
         price_group="on_request", note="Несущие стены, срубы"),

    # --- Тарная доска, заготовка для поддонов, пеллеты ---
    _sku(id="tp-22-100-1200", cluster="tara-pallety", kind="Доска для поддонов", dims="22×100×1200", t=22, w=100, l=1200,
         species="pine", species_label="Сосна, берёза, осина", grade="1–2-й сорт", grade_group="1", gost="ГОСТ 33757-2016",
         moisture=EV[0], moisture_label=EV[1], pcs_m3=378.79, pack_m3=3.80, truck_max_m3=28.2,
         price_group="on_request", note="Настил поддонов EUR и FIN"),
    _sku(id="tp-22-145-1200", cluster="tara-pallety", kind="Доска для поддонов", dims="22×145×1200", t=22, w=145, l=1200,
         species="pine", species_label="Сосна, берёза, осина", grade="1–2-й сорт", grade_group="1", gost="ГОСТ 33757-2016",
         moisture=EV[0], moisture_label=EV[1], pcs_m3=261.23, pack_m3=3.83, truck_max_m3=28.2,
         price_group="on_request", note="Широкая доска европоддона"),
    _sku(id="tp-22-98-1200", cluster="tara-pallety", kind="Доска для поддонов", dims="22×98×1200", t=22, w=98, l=1200,
         species="birch", species_label="Берёза, осина", grade="1–2-й сорт", grade_group="1", gost="ГОСТ 33757-2016",
         moisture=EV[0], moisture_label=EV[1], pcs_m3=386.52, pack_m3=3.75, truck_max_m3=24.4,
         price_group="on_request", note="Для автоматических линий сборки"),
    _sku(id="tp-20-100-2400", cluster="tara-pallety", kind="Тарная доска", dims="20×100×2400", t=20, w=100, l=2400,
         species="pine", species_label="Сосна, ель", grade="2-й сорт", grade_group="2-3", gost="ГОСТ 33757-2016",
         moisture=EV[0], moisture_label=EV[1], pcs_m3=208.33, pack_m3=4.00, truck_max_m3=28.2,
         price_group="on_request", note="Ящики, обрешётка грузов"),
    _sku(id="tp-75-100-1200", cluster="tara-pallety", kind="Брусок для шашек", dims="75×100×1200", t=75, w=100, l=1200,
         species="birch", species_label="Берёза, сосна", grade="1–2-й сорт", grade_group="1", gost="ГОСТ 33757-2016",
         moisture=EV[0], moisture_label=EV[1], pcs_m3=111.11, pack_m3=3.60, truck_max_m3=24.4,
         price_group="on_request", note="Нарезка шашек для поддонов"),
    _sku(id="tp-100-100-1200", cluster="tara-pallety", kind="Брусок для шашек", dims="100×100×1200", t=100, w=100, l=1200,
         species="pine", species_label="Сосна, берёза", grade="1–2-й сорт", grade_group="1", gost="ГОСТ 33757-2016",
         moisture=EV[0], moisture_label=EV[1], pcs_m3=83.33, pack_m3=3.84, truck_max_m3=28.2,
         price_group="on_request", note="Шашки для поддонов FIN"),
    _sku(id="tp-25-150-6000-g3", cluster="tara-pallety", kind="Доска обрезная 2–3-го сорта", dims="25×150×6000", t=25, w=150, l=6000,
         species="pine", species_label="Сосна, ель, лиственные", grade="2–3-й сорт", grade_group="2-3", gost="ГОСТ 8486-86",
         moisture=EV[0], moisture_label=EV[1], pcs_m3=44.44, pack_m3=4.50, truck_max_m3=28.2,
         price_group="on_request", note="Поддоны для кирпича и ЖБИ, опалубка"),
    _sku(id="tp-40-150-6000-g3", cluster="tara-pallety", kind="Доска обрезная 2–3-го сорта", dims="40×150×6000", t=40, w=150, l=6000,
         species="pine", species_label="Сосна, ель", grade="2–3-й сорт", grade_group="2-3", gost="ГОСТ 8486-86",
         moisture=EV[0], moisture_label=EV[1], pcs_m3=27.78, pack_m3=4.32, truck_max_m3=28.2,
         price_group="on_request", note="Кабельные барабаны, тяжёлая тара"),
    _sku(id="tp-pellets-8mm-ind", cluster="tara-pallety", kind="Топливные гранулы (пеллеты)", dims="Ø 8 мм, мешки по 45 кг / биг-бэги",
         index_label="Пеллеты тёмные Ø 8 мм", t=8, w=8, l=35,
         species="pine", species_label="Хвойные породы (сосна, ель)", grade="Тёмные", grade_group="other",
         gost="ГОСТ 33103.2-2017", moisture="dry", moisture_label="Сухие, по ГОСТ 33103.2-2017", pcs_m3=1.0, pack_m3=1.0,
         truck_max_m3=21.0, unit="т", unit_weight_kg=1000, vol_per_unit_m3=1.55, price_group="pellets",
         note="Тёмные гранулы из хвои, фасовка в мешки по 45 кг на паллетах или биг-бэги, цех в с. Ясная Поляна"),

    # --- Мебельная заготовка ---
    _sku(id="ms-40-50-3000-birch", cluster="mebel-stolyarka", kind="Брусок каркасный", dims="40×50×3000", t=40, w=50, l=3000,
         species="birch", species_label="Берёза", grade="1-й сорт", grade_group="1", gost="ГОСТ 2695-83",
         moisture=KD[0], moisture_label=KD[1], pcs_m3=166.67, pack_m3=2.40, truck_max_m3=34.1,
         price_group="on_request", note="Каркасы диванов и мягкой мебели"),
    _sku(id="ms-50-50-3000-pine", cluster="mebel-stolyarka", kind="Брусок каркасный", dims="50×50×3000", t=50, w=50, l=3000,
         species="pine", species_label="Сосна", grade="1-й сорт", grade_group="1", gost="ГОСТ 8486-86",
         moisture=KD[0], moisture_label=KD[1], pcs_m3=133.33, pack_m3=2.70, truck_max_m3=38.0,
         price_group="on_request", note="Для мебельных цехов Кузнецка и Пензы"),
    _sku(id="ms-30-50-3000-birch", cluster="mebel-stolyarka", kind="Брусок каркасный", dims="30×50×3000", t=30, w=50, l=3000,
         species="birch", species_label="Берёза", grade="1-й сорт", grade_group="1", gost="ГОСТ 2695-83",
         moisture=EV[0], moisture_label="Естественная влажность (под досушку)", pcs_m3=222.22, pack_m3=2.70, truck_max_m3=24.4,
         price_group="on_request", note="Для цехов с собственной сушкой"),
    _sku(id="ms-50-150-3000-birch", cluster="mebel-stolyarka", kind="Доска столярная обрезная", dims="50×150×3000", t=50, w=150, l=3000,
         species="birch", species_label="Берёза", grade="0–1-й сорт", grade_group="0-1", gost="ГОСТ 2695-83",
         moisture=KD[0], moisture_label=KD[1], pcs_m3=44.44, pack_m3=3.00, truck_max_m3=34.1,
         price_group="on_request", note="Мебельный щит, ножки, фасады"),
    _sku(id="ms-50-200-3000-oak", cluster="mebel-stolyarka", kind="Доска столярная необрезная", dims="50×200×3000", t=50, w=200, l=3000,
         species="oak", species_label="Дуб", grade="0–1-й сорт", grade_group="0-1", gost="ГОСТ 2695-83",
         moisture=KD[0], moisture_label=KD[1], pcs_m3=33.33, pack_m3=2.40, truck_max_m3=30.7,
         price_group="on_request", note="Массив для мебели, лестниц, столешниц"),
    _sku(id="ms-30-150-3000-pine", cluster="mebel-stolyarka", kind="Доска столярная обрезная", dims="30×150×3000", t=30, w=150, l=3000,
         species="pine", species_label="Сосна (без сучков)", grade="0–1-й сорт", grade_group="0-1", gost="ГОСТ 8486-86",
         moisture=KD[0], moisture_label=KD[1], pcs_m3=74.07, pack_m3=3.00, truck_max_m3=38.0,
         price_group="on_request", note="Двери, филёнки, погонаж"),
    _sku(id="ms-25-120-3000-aspen", cluster="mebel-stolyarka", kind="Доска столярная", dims="25×120×3000", t=25, w=120, l=3000,
         species="aspen", species_label="Осина", grade="1-й сорт", grade_group="1", gost="ГОСТ 2695-83",
         moisture=KD[0], moisture_label=KD[1], pcs_m3=111.11, pack_m3=3.00, truck_max_m3=38.0,
         price_group="on_request", note="Полки для бань, внутренняя отделка"),
    _sku(id="ms-profiled-20-140-3000", cluster="mebel-stolyarka", kind="Доска строганая профилированная", dims="20×140×3000", t=20, w=140, l=3000,
         species="pine", species_label="Сосна, берёза", grade="0–1-й сорт", grade_group="0-1", gost="ГОСТ 8242-88",
         moisture=KD[0], moisture_label=KD[1], pcs_m3=119.05, pack_m3=2.80, truck_max_m3=38.0,
         price_group="on_request", note="Планкен, мебельная рейка"),

    # --- Круглый лес (только по России) ---
    _sku(id="kr-fankryazh-18", cluster="kruglyak-fankryazh", kind="Фанкряж берёзовый, Ø 18–24 см", dims="Ø 18–24 см × 5,2 м", t=210, w=210, l=5200,
         species="birch", species_label="Берёза", grade="1–2-й сорт", grade_group="1", gost="ГОСТ 9462-2025",
         moisture=EV[0], moisture_label="Свежезаготовленный", pcs_m3=4.90, pack_m3=30.0, truck_max_m3=28.0,
         price_group="roundwood", domestic_only=True, note="Для фанерных комбинатов"),
    _sku(id="kr-fankryazh-26", cluster="kruglyak-fankryazh", kind="Фанкряж берёзовый, Ø от 26 см", dims="Ø от 26 см × 5,2 м", t=280, w=280, l=5200,
         species="birch", species_label="Берёза", grade="1-й сорт", grade_group="1", gost="ГОСТ 9462-2025",
         moisture=EV[0], moisture_label="Свежезаготовленный", pcs_m3=2.90, pack_m3=30.0, truck_max_m3=28.0,
         price_group="roundwood", domestic_only=True, note="Высокий выход шпона"),
    _sku(id="kr-pilo-pine-16", cluster="kruglyak-fankryazh", kind="Пиловочник хвойный, Ø 16–24 см", dims="Ø 16–24 см × 6 м", t=200, w=200, l=6000,
         species="pine", species_label="Сосна, ель", grade="1–2-й сорт", grade_group="1", gost="ГОСТ 9463-2025",
         moisture=EV[0], moisture_label="Свежезаготовленный", pcs_m3=4.40, pack_m3=32.0, truck_max_m3=32.0,
         price_group="roundwood", domestic_only=True, note="Для лесопильных производств"),
    _sku(id="kr-pilo-pine-26", cluster="kruglyak-fankryazh", kind="Пиловочник хвойный, Ø от 26 см", dims="Ø от 26 см × 6 м", t=280, w=280, l=6000,
         species="pine", species_label="Сосна", grade="1-й сорт", grade_group="1", gost="ГОСТ 9463-2025",
         moisture=EV[0], moisture_label="Свежезаготовленный", pcs_m3=2.40, pack_m3=32.0, truck_max_m3=32.0,
         price_group="roundwood", domestic_only=True, note="Крупный лес под широкий брус"),
    _sku(id="kr-pilo-leaf-18", cluster="kruglyak-fankryazh", kind="Пиловочник лиственный, Ø от 18 см", dims="Ø от 18 см × 4 м", t=200, w=200, l=4000,
         species="birch", species_label="Берёза, осина", grade="2-й сорт", grade_group="2-3", gost="ГОСТ 9462-2025",
         moisture=EV[0], moisture_label="Свежезаготовленный", pcs_m3=6.20, pack_m3=30.0, truck_max_m3=28.0,
         price_group="roundwood", domestic_only=True, note="Для тарных производств"),
    _sku(id="kr-balance-dsp", cluster="kruglyak-fankryazh", kind="Балансы и техсырьё", dims="Ø 8–16 см × 4 м", t=120, w=120, l=4000,
         species="aspen", species_label="Берёза, осина, хвойные", grade="Техсырьё", grade_group="other", gost="ГОСТ 9462-2025 / 9463-2025",
         moisture=EV[0], moisture_label="Свежезаготовленный", pcs_m3=18.50, pack_m3=34.0, truck_max_m3=32.0,
         price_group="roundwood", domestic_only=True, note="Для ДСП, МДФ, OSB и целлюлозы"),
    _sku(id="kr-rudstoyka", cluster="kruglyak-fankryazh", kind="Рудничная стойка", dims="Ø 12–18 см × 4 м", t=150, w=150, l=4000,
         species="pine", species_label="Сосна", grade="ГОСТ 616-83", grade_group="other", gost="ГОСТ 9463-2025",
         moisture=EV[0], moisture_label="Свежезаготовленная", pcs_m3=11.40, pack_m3=32.0, truck_max_m3=32.0,
         price_group="roundwood", domestic_only=True, note="Крепь для шахт и рудников"),

    # --- Экспорт (ТН ВЭД 4407) ---
    _sku(id="ex-50-150-6000", cluster="export-sng", kind="Доска обрезная экспортная", dims="50×150×6000", t=50, w=150, l=6000,
         species="pine", species_label="Сосна", grade="1-й сорт", grade_group="1", gost="ГОСТ 8486-86",
         moisture="trans", moisture_label="Транспортная сушка 18–20 %", pcs_m3=22.22, pack_m3=4.50, truck_max_m3=38.0,
         price_group="on_request", note="Торцовка, антисептик, фитосанитарный сертификат"),
    _sku(id="ex-50-200-6000", cluster="export-sng", kind="Доска обрезная экспортная", dims="50×200×6000", t=50, w=200, l=6000,
         species="pine", species_label="Сосна", grade="1-й сорт", grade_group="1", gost="ГОСТ 8486-86",
         moisture="trans", moisture_label="Транспортная сушка 18–20 %", pcs_m3=16.67, pack_m3=4.50, truck_max_m3=38.0,
         price_group="on_request", note="Пакеты в защитной упаковке"),
    _sku(id="ex-25-150-6000", cluster="export-sng", kind="Доска обрезная экспортная", dims="25×150×6000", t=25, w=150, l=6000,
         species="pine", species_label="Сосна", grade="1-й сорт", grade_group="1", gost="ГОСТ 8486-86",
         moisture="trans", moisture_label="Транспортная сушка 18–20 %", pcs_m3=44.44, pack_m3=4.50, truck_max_m3=38.0,
         price_group="on_request", note="Полный пакет экспортных документов"),
    _sku(id="ex-150-150-6000", cluster="export-sng", kind="Брус экспортный", dims="150×150×6000", t=150, w=150, l=6000,
         species="pine", species_label="Сосна", grade="1-й сорт", grade_group="1", gost="ГОСТ 8486-86",
         moisture="trans", moisture_label="Транспортная сушка 18–20 %", pcs_m3=7.41, pack_m3=4.05, truck_max_m3=36.4,
         price_group="on_request", note="Антисептированный брус"),
    _sku(id="ex-22-100-1200-ht", cluster="export-sng", kind="Доска для поддонов с термообработкой", dims="22×100×1200", t=22, w=100, l=1200,
         species="pine", species_label="Сосна, берёза", grade="1–2-й сорт", grade_group="1", gost="ГОСТ 33757-2016",
         moisture="trans", moisture_label="Термообработка, влажность до 18 %", pcs_m3=378.79, pack_m3=3.80, truck_max_m3=38.0,
         price_group="on_request", note="Обработка по стандарту ISPM 15"),
]

M5_ROUTES = [
    {"id": "penza-kuznetsk", "city": "Кузнецк, Пенза и область", "region": "Пензенская обл.", "distance_km": 120,
     "eta_days": "в день отгрузки", "corridor": "трасса М-5 «Урал»",
     "note": "Доставка по Пензенской области, в том числе на мебельные фабрики Кузнецка и Пензы."},
    {"id": "samara", "city": "Самара, Тольятти", "region": "Самарская обл.", "distance_km": 270,
     "eta_days": "1 день", "corridor": "М-5 через Сызрань", "note": "Регулярные рейсы по М-5."},
    {"id": "saratov", "city": "Саратов, Энгельс", "region": "Саратовская обл.", "distance_km": 230,
     "eta_days": "1 день", "corridor": "Р-228", "note": "Строительные базы, котельные и тарные производства."},
    {"id": "volgograd", "city": "Волгоград, Волжский", "region": "Волгоградская обл.", "distance_km": 600,
     "eta_days": "1–2 дня", "corridor": "Р-228", "note": "Хвойный пиломатериал и опалубка для Нижнего Поволжья."},
    {"id": "rostov", "city": "Ростов-на-Дону", "region": "Ростовская обл.", "distance_km": 1080,
     "eta_days": "2 дня", "corridor": "Р-228 и М-4 «Дон»", "note": "Партии от одной машины для строительных баз."},
    {"id": "krasnodar", "city": "Краснодар", "region": "Краснодарский край", "distance_km": 1340,
     "eta_days": "2–3 дня", "corridor": "М-4 «Дон»", "note": "Доска 1-го сорта и сухой строганый пиломатериал."},
    {"id": "stavropol", "city": "Ставрополь, Пятигорск", "region": "Ставропольский край", "distance_km": 1250,
     "eta_days": "2–3 дня", "corridor": "через Волгоград и Элисту", "note": "Тентованный транспорт, пакеты увязаны лентой."},
    {"id": "uralsk", "city": "Уральск (Казахстан)", "region": "Западно-Казахстанская обл.", "distance_km": 570,
     "eta_days": "1–2 дня", "corridor": "через Саратов и Озинки", "note": "Ближайший экспортный пункт. Поставка конечному покупателю в Казахстане."},
    {"id": "aktobe", "city": "Актобе (Казахстан)", "region": "Актюбинская обл.", "distance_km": 950,
     "eta_days": "2–3 дня", "corridor": "через Самару и Оренбург", "note": "С фитосанитарным сертификатом и статистической формой."},
    {"id": "tashkent", "city": "Ташкент (Узбекистан)", "region": "Республика Узбекистан", "distance_km": 2610,
     "eta_days": "4–5 дней", "corridor": "транзитом через Казахстан", "note": "Прямой внешнеторговый контракт с покупателем в Узбекистане."},
]

BUYER_PROFILES = [
    {
        "id": "stroybaza",
        "title": "Строительные базы",
        "badge": "Доска и брус",
        "vat_mode": "vat5",
        "route_id": "krasnodar",
        "desc": "Машина 28–38 м³ ходовой шестиметровой доски и бруса, в том числе профилированного.",
        "lot": [
            {"sku_id": "db-50-150-6000", "m3": 13.5},
            {"sku_id": "db-25-150-6000", "m3": 9.0},
            {"sku_id": "db-house-145-145-6000", "m3": 4.03},
        ],
        "target_href": "./doska-brus.html",
    },
    {
        "id": "pallet",
        "title": "Производители поддонов и тары",
        "badge": "Заготовка по ГОСТ 33757-2016",
        "vat_mode": "vat5",
        "route_id": "samara",
        "desc": "Регулярные поставки доски 22×100×1200 и 22×145×1200 мм и бруска для шашек под линию сборки.",
        "lot": [
            {"sku_id": "tp-22-100-1200", "m3": 15.2},
            {"sku_id": "tp-22-145-1200", "m3": 7.6},
            {"sku_id": "tp-75-100-1200", "m3": 5.0},
        ],
        "target_href": "./tara-pallety.html",
    },
    {
        "id": "boiler",
        "title": "Котельные и теплицы",
        "badge": "Топливные пеллеты",
        "vat_mode": "vat5",
        "route_id": "saratov",
        "desc": "Тёмные топливные пеллеты Ø 8 мм из хвои в мешках по 45 кг на паллетах или в биг-бэгах, машина 20 т.",
        "lot": [
            {"sku_id": "tp-pellets-8mm-ind", "m3": 20.0},
        ],
        "target_href": "./tara-pallety.html",
    },
    {
        "id": "mebel",
        "title": "Мебельные фабрики",
        "badge": "Камерная сушка 8–12 %",
        "vat_mode": "vat5",
        "route_id": "penza-kuznetsk",
        "desc": "Калиброванный каркасный брусок и сухая строганая доска по согласованному графику.",
        "lot": [
            {"sku_id": "ms-40-50-3000-birch", "m3": 14.4},
            {"sku_id": "ms-50-50-3000-pine", "m3": 10.8},
            {"sku_id": "ms-profiled-20-140-3000", "m3": 5.6},
        ],
        "target_href": "./mebel-stolyarka.html",
    },
    {
        "id": "fanera",
        "title": "Фанерные и плитные комбинаты",
        "badge": "Круглый лес",
        "vat_mode": "vat5",
        "route_id": "penza-kuznetsk",
        "desc": "Берёзовый фанкряж от 18 см и балансы лесовозами, с электронным сопроводительным документом.",
        "lot": [
            {"sku_id": "kr-fankryazh-18", "m3": 18.0},
            {"sku_id": "kr-fankryazh-26", "m3": 10.0},
        ],
        "target_href": "./kruglyak-fankryazh.html",
    },
    {
        "id": "export",
        "title": "Покупатели из Казахстана и Узбекистана",
        "badge": "Экспорт, НДС 0 %",
        "vat_mode": "export_vat0",
        "route_id": "uralsk",
        "desc": "Пиломатериалы транспортной сушки с фитосанитарным сертификатом и экспортными документами.",
        "lot": [
            {"sku_id": "ex-50-150-6000", "m3": 18.0},
            {"sku_id": "ex-25-150-6000", "m3": 13.5},
            {"sku_id": "ex-150-150-6000", "m3": 4.05},
        ],
        "target_href": "./export-sng.html",
    },
]

INDEX_FAQ = [
    {
        "q": "Откуда отгружается продукция и какой минимальный заказ?",
        "a": "Пиломатериалы отгружаем с площадок в г. Кузнецке (ул. Республики, 15) и с. Дворики, пеллеты — из цеха в с. Ясная Поляна. Минимальный заказ — одна машина: 25–30 м³ доски естественной влажности, 36–40 м³ сухой доски или 20 т пеллет. В одну машину можно собрать несколько позиций.",
    },
    {
        "q": "Сколько стоят пиломатериалы и пеллеты?",
        "a": "Пиломатериал сосна обрезной любого сечения (естественной влажности) — 18 000 ₽ за 1 м³, сосна необрезной — от 7 000 до 10 000 ₽ за 1 м³, топливные гранулы (пеллеты) тёмные Ø 8 мм из хвои — 12 000 ₽ за 1 т (фасовка: мешки по 45 кг на паллетах или биг-бэги). Цены по России указаны с НДС 5 %; на пеллеты при экспорте (НДС 0 %) цена также 12 000 ₽ за 1 т. Тарная доска, сушка и остальные позиции — по запросу. Цены на сайте не являются публичной офертой.",
    },
    {
        "q": "Как оформляется НДС?",
        "a": "При поставках по России цены указаны с НДС 5 %, выставляем УПД. Экспорт пиломатериалов в Казахстан и Узбекистан оформляется по ставке НДС 0 %.",
    },
    {
        "q": "Как подтверждается законность древесины?",
        "a": "Каждая партия сопровождается электронным сопроводительным документом (ЭСД), оформленным в ФГИС ЛК, — так покупатель защищён от претензий при проверках.",
    },
    {
        "q": "Можно ли купить круглый лес на экспорт?",
        "a": "Нет. Круглый лес (фанкряж, пиловочник, балансы, рудничную стойку) продаём только покупателям в России. На экспорт поставляем пиломатериалы.",
    },
]
