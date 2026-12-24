(function (window, document) {
  "use strict";

  var PAGE_LOADED_AT = Date.now();
  var CFG = window.KLPX_CONFIG || {};
  var DATA = window.KLPX_DATA || {};
  var COMPANY = DATA.company || {};
  var EXPORT_DIVISOR = DATA.exportVatDivisor || 1.05;
  var PRICING = DATA.pricing || {
    pine_edged: { mode: "fixed", base: 18000, min: 18000, max: 18000, step: 0, unit: "м³", export_divisor: EXPORT_DIVISOR },
    pine_unedged: { mode: "range", base: 7000, min: 7000, max: 10000, step: 500, unit: "м³", export_divisor: EXPORT_DIVISOR },
    pellets: { mode: "fixed", base: 12000, min: 12000, max: 12000, step: 0, unit: "т", export_divisor: 1.0 }
  };
  var DEFAULT_VAT = DATA.defaultTaxMode || CFG.DEFAULT_TAX_MODE || "vat5";
  var KEYS = CFG.STORAGE_KEYS || {
    CONSENT: "klpx_cookie_consent_v1",
    VAT: "klpx_vat_mode",
    SPEC: "klpx_truck_spec",
    ROUTE: "klpx_delivery_route",
    THEME: "klpx_theme",
    DRAFTS: "klpx_rfq_drafts"
  };
  var NBSP = "\u00a0";

  /* ---------- Хранилище с запасным вариантом в памяти (для строгих режимов file://) ---------- */
  var memoryStore = {};

  function safeGet(key) {
    try {
      if (window.localStorage) return window.localStorage.getItem(key);
    } catch (e) {}
    return Object.prototype.hasOwnProperty.call(memoryStore, key) ? memoryStore[key] : null;
  }

  function safeSet(key, val) {
    memoryStore[key] = String(val);
    try {
      if (window.localStorage) window.localStorage.setItem(key, String(val));
    } catch (e) {}
  }

  function safeClearAll() {
    memoryStore = {};
    try {
      if (window.localStorage) {
        Object.keys(KEYS).forEach(function (k) { window.localStorage.removeItem(KEYS[k]); });
        window.localStorage.removeItem("klpx_" + "a11y_mode");
      }
    } catch (e) {}
  }

  function safeJsonParse(str, fallback) {
    if (!str) return fallback;
    try { return JSON.parse(str); } catch (e) { return fallback; }
  }

  /* ---------- Форматирование ---------- */
  function escapeHtml(value) {
    return String(value === null || value === undefined ? "" : value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function groupThousands(intStr) {
    return intStr.replace(/\B(?=(\d{3})+(?!\d))/g, NBSP);
  }

  function formatRub(num) {
    if (num === null || num === undefined || isNaN(num)) return "по запросу";
    return groupThousands(String(Math.round(num))) + NBSP + "₽";
  }

  function formatNum(num, decimals) {
    var d = typeof decimals === "number" ? decimals : 2;
    var parts = Number(num || 0).toFixed(d).split(".");
    return groupThousands(parts[0]) + (parts[1] ? "," + parts[1] : "");
  }

  /* ---------- Справочники ---------- */
  function findSku(skuId) {
    var list = DATA.skus || [];
    for (var i = 0; i < list.length; i++) {
      if (list[i].id === skuId) return list[i];
    }
    return null;
  }

  function findRoute(routeId) {
    var list = DATA.routes || [];
    for (var i = 0; i < list.length; i++) {
      if (list[i].id === routeId) return list[i];
    }
    return list[0] || null;
  }

  function getDensity(speciesId, moistureId) {
    var sp = (DATA.species || {})[speciesId] || (DATA.species || {}).pine;
    if (!sp || !sp.densities) return 760;
    return sp.densities[moistureId] || sp.densities.ev || 760;
  }

  function pricingFor(priceGroup) {
    return (priceGroup && Object.prototype.hasOwnProperty.call(PRICING, priceGroup)) ? PRICING[priceGroup] : null;
  }

  function exportDivisorFor(priceGroup) {
    var p = pricingFor(priceGroup);
    return (p && p.export_divisor) ? Number(p.export_divisor) : EXPORT_DIVISOR;
  }

  function defaultPriceFor(priceGroup) {
    var p = pricingFor(priceGroup);
    return p ? Number(p.base) : null;
  }

  function clampGroupPrice(priceGroup, value) {
    var p = pricingFor(priceGroup);
    if (p) {
      if (p.mode === "fixed") return Number(p.base);
      var v = Number(value);
      if (!isFinite(v) || v <= 0) v = Number(p.base);
      var step = Number(p.step) || 500;
      v = Math.round(v / step) * step;
      return Math.min(Number(p.max), Math.max(Number(p.min), v));
    }
    if (value === "" || value === null || value === undefined) return null;
    var n = Number(value);
    return (isFinite(n) && n > 0) ? Math.round(n) : null;
  }

  /* ---------- Налоговый режим ---------- */
  function normalizeVatMode(raw) {
    // Значения из прежних версий сайта: «export0» → экспорт, любые другие устаревшие → режим по умолчанию.
    if (raw === "export0") return "export_vat0";
    if (raw && DATA.vatModes && DATA.vatModes[raw]) return raw;
    return DEFAULT_VAT;
  }

  function getVatMode() { return normalizeVatMode(safeGet(KEYS.VAT)); }

  function isExport(mode) { return (mode || getVatMode()) === "export_vat0"; }

  function setVatMode(mode) {
    var norm = normalizeVatMode(mode);
    safeSet(KEYS.VAT, norm);
    if (norm === "export_vat0") {
      document.documentElement.setAttribute("data-vat", "export_vat0");
    } else {
      document.documentElement.removeAttribute("data-vat");
    }
    renderVatUI();
    renderTruckSummary();
    emitChange();
  }

  /* ---------- Маршрут ---------- */
  function getRouteId() { return safeGet(KEYS.ROUTE) || "penza-kuznetsk"; }
  function setRouteId(routeId) { safeSet(KEYS.ROUTE, routeId); emitChange(); }

  /* ---------- Состав расчёта ---------- */
  function migrateItem(it) {
    if (!it || typeof it !== "object") return null;
    // Удалённая позиция светлых пеллет Ø 6 мм переносится на тёмные хвойные пеллеты Ø 8 мм.
    if (it.skuId === "tp-pellets-6mm-svetl") {
      it.skuId = "tp-pellets-8mm-ind";
      if (!it.custom) it.uid = "tp-pellets-8mm-ind";
    }
    var sku = it.skuId ? findSku(it.skuId) : null;
    var wasLegacyLumber = it.priceGroup === "lumber";
    if (sku) {
      it.priceGroup = sku.price_group;
      it.unit = sku.unit || "м³";
      it.unit_weight_kg = sku.unit_weight_kg || null;
      it.vol_per_unit_m3 = sku.vol_per_unit_m3 || null;
      it.domestic_only = !!sku.domestic_only;
      it.title = sku.kind + " " + sku.dims;
      it.species = sku.species;
      it.speciesLabel = sku.species_label;
      it.moisture = sku.moisture;
      it.moistureLabel = sku.moisture_label;
      it.gost = sku.gost;
    } else if (it.custom) {
      if (!it.unit) it.unit = "м³";
      if (!it.priceGroup || wasLegacyLumber) {
        it.priceGroup = ((it.species || "pine") === "pine" && (it.moisture || "ev") === "ev") ? "pine_edged" : "on_request";
      }
    } else if (!it.priceGroup || wasLegacyLumber) {
      it.priceGroup = "on_request";
    }
    var p = pricingFor(it.priceGroup);
    if (p) {
      if (p.mode === "range") {
        if (wasLegacyLumber || it.price === undefined || it.price === null || it.price === "") {
          it.price = Number(p.base);
        } else {
          it.price = clampGroupPrice(it.priceGroup, it.price);
        }
      } else {
        it.price = Number(p.base);
      }
    } else {
      if (wasLegacyLumber || it.price === undefined) it.price = null;
      else it.price = clampGroupPrice(it.priceGroup, it.price);
    }
    delete it.prices;
    return it;
  }

  function getSpec() {
    var parsed = safeJsonParse(safeGet(KEYS.SPEC), []);
    if (!Array.isArray(parsed)) return [];
    var out = [];
    var byUid = {};
    for (var i = 0; i < parsed.length; i++) {
      var m = migrateItem(parsed[i]);
      if (!m) continue;
      if (m.uid && Object.prototype.hasOwnProperty.call(byUid, m.uid)) {
        byUid[m.uid].m3 = Number((Number(byUid[m.uid].m3 || 0) + Number(m.m3 || 0)).toFixed(2));
      } else {
        if (m.uid) byUid[m.uid] = m;
        out.push(m);
      }
    }
    return out;
  }

  function saveSpec(items) {
    safeSet(KEYS.SPEC, JSON.stringify(items || []));
    renderTruckSummary();
    emitChange();
  }

  function computeItemMetrics(item, vatMode) {
    var mode = vatMode || getVatMode();
    var qty = Math.max(0.01, Number(item.m3) || 0);
    var unit = item.unit || "м³";
    var density = getDensity(item.species, item.moisture);
    var weightKg, volumeM3;
    if (unit === "т") {
      weightKg = qty * (Number(item.unit_weight_kg) || 1000);
      volumeM3 = qty * (Number(item.vol_per_unit_m3) || 1.55);
    } else {
      volumeM3 = qty;
      weightKg = qty * density;
    }
    var basePrice = (item.price === null || item.price === undefined || item.price === "") ? null : Number(item.price);
    var unitPrice = basePrice;
    var priceWarning = "";
    if (item.domestic_only && isExport(mode)) {
      unitPrice = null;
      priceWarning = "только по России";
    } else if (unitPrice !== null && isExport(mode)) {
      unitPrice = unitPrice / exportDivisorFor(item.priceGroup);
    }
    if (unitPrice === null && !priceWarning) priceWarning = "по запросу";
    return {
      qty: qty,
      unit: unit,
      m3: volumeM3,
      density: density,
      weightKg: weightKg,
      basePrice: basePrice,
      unitPrice: unitPrice,
      totalRub: unitPrice !== null ? unitPrice * qty : null,
      priceWarning: priceWarning
    };
  }

  function getSpecTotals() {
    var items = getSpec();
    var vat = getVatMode();
    var t = { count: items.length, totalM3: 0, totalKg: 0, totalRub: 0, hasUnpriced: false, vatMode: vat };
    for (var i = 0; i < items.length; i++) {
      var m = computeItemMetrics(items[i], vat);
      t.totalM3 += m.m3;
      t.totalKg += m.weightKg;
      if (m.totalRub !== null) t.totalRub += m.totalRub; else t.hasUnpriced = true;
    }
    t.totalTons = t.totalKg / 1000;
    t.overweight = t.totalKg > (CFG.TRUCK_WEIGHT_LIMIT_KG || 21500);
    return t;
  }

  function addSkuToSpec(skuId, qtyAmount, priceOverride) {
    var sku = findSku(skuId);
    if (!sku) return false;
    var addQty = Number(qtyAmount) || Number(sku.pack_m3) || 1;
    var price = defaultPriceFor(sku.price_group);
    if (priceOverride !== undefined && priceOverride !== null && priceOverride !== "") {
      price = clampGroupPrice(sku.price_group, priceOverride);
    }
    var items = getSpec();
    var found = null;
    for (var i = 0; i < items.length; i++) {
      if (items[i].skuId === sku.id && !items[i].custom) { found = items[i]; break; }
    }
    if (found) {
      found.m3 = Number((Number(found.m3) + addQty).toFixed(2));
      if (priceOverride !== undefined && priceOverride !== null && priceOverride !== "") found.price = price;
    } else {
      items.push({
        uid: sku.id,
        skuId: sku.id,
        custom: false,
        title: sku.kind + " " + sku.dims,
        gost: sku.gost,
        species: sku.species,
        speciesLabel: sku.species_label,
        moisture: sku.moisture,
        moistureLabel: sku.moisture_label,
        unit: sku.unit || "м³",
        unit_weight_kg: sku.unit_weight_kg || null,
        vol_per_unit_m3: sku.vol_per_unit_m3 || null,
        priceGroup: sku.price_group,
        price: price,
        m3: Number(addQty.toFixed(2)),
        domestic_only: !!sku.domestic_only
      });
    }
    saveSpec(items);
    return true;
  }

  function addCustomToSpec(payload) {
    var items = getSpec();
    var uid = "custom-" + Date.now() + "-" + Math.floor(Math.random() * 1000);
    var sp = payload.species || "pine";
    var mo = payload.moisture || "ev";
    var pg = (sp === "pine" && mo === "ev") ? "pine_edged" : "on_request";
    items.push({
      uid: uid,
      skuId: null,
      custom: true,
      title: payload.title,
      gost: "Распил под заказ",
      species: sp,
      speciesLabel: payload.speciesLabel || "Сосна",
      moisture: mo,
      moistureLabel: payload.moistureLabel || "Естественная влажность",
      unit: "м³",
      priceGroup: pg,
      price: clampGroupPrice(pg, payload.price !== undefined ? payload.price : defaultPriceFor(pg)),
      m3: Number(Number(payload.m3).toFixed(3)),
      domestic_only: false
    });
    saveSpec(items);
    return uid;
  }

  function updateSpecItem(uid, changes) {
    var items = getSpec();
    for (var i = 0; i < items.length; i++) {
      if (items[i].uid !== uid) continue;
      if (changes.m3 !== undefined) {
        var q = Number(changes.m3);
        if (isFinite(q) && q > 0) items[i].m3 = Number(q.toFixed(2));
      }
      if (changes.price !== undefined) {
        items[i].price = clampGroupPrice(items[i].priceGroup, changes.price);
      }
      break;
    }
    saveSpec(items);
  }

  function updateSpecQty(uid, newQty) { updateSpecItem(uid, { m3: newQty }); }

  function removeSpecItem(uid) {
    saveSpec(getSpec().filter(function (it) { return it.uid !== uid; }));
  }

  function clearSpec() { saveSpec([]); }

  function emitChange() {
    try { document.dispatchEvent(new CustomEvent("klpx:statechange")); } catch (e) {}
  }

  /* ---------- Цены в каталоге ---------- */
  function catalogPriceText(sku, mode) {
    if (sku.domestic_only && isExport(mode)) return "только по России";
    var p = pricingFor(sku.price_group);
    if (!p) return "по запросу";
    var exp = isExport(mode);
    var div = exp ? exportDivisorFor(sku.price_group) : 1;
    var suffix = "/" + (p.unit || sku.unit || "м³") + (exp ? " без НДС" : "");
    if (p.mode === "range") {
      return "от " + groupThousands(String(Math.round(p.min / div))) + " до " + formatRub(p.max / div) + suffix;
    }
    return formatRub(p.base / div) + suffix;
  }

  function renderVatUI() {
    var mode = getVatMode();
    var meta = (DATA.vatModes || {})[mode] || { badge: "Цены с НДС 5 %" };
    var btns = document.querySelectorAll("[data-vat-btn]");
    for (var i = 0; i < btns.length; i++) {
      btns[i].setAttribute("aria-pressed", btns[i].getAttribute("data-vat-btn") === mode ? "true" : "false");
    }
    var pills = document.querySelectorAll(".js-vat-pill");
    for (var j = 0; j < pills.length; j++) pills[j].textContent = meta.badge;
    var priceEls = document.querySelectorAll("[data-price-sku]");
    for (var k = 0; k < priceEls.length; k++) {
      var sku = findSku(priceEls[k].getAttribute("data-price-sku"));
      if (sku) priceEls[k].textContent = catalogPriceText(sku, mode);
    }
  }

  function renderTruckSummary() {
    var t = getSpecTotals();
    var text = t.count > 0
      ? t.count + NBSP + "поз., " + formatNum(t.totalM3, 1) + NBSP + "м³, " + formatNum(t.totalTons, 1) + NBSP + "т"
      : "Позиции не выбраны";
    var els = document.querySelectorAll(".js-truck-summary");
    for (var i = 0; i < els.length; i++) els[i].textContent = text;
    var dots = document.querySelectorAll(".truck-badge-dot");
    for (var j = 0; j < dots.length; j++) {
      dots[j].style.backgroundColor = t.overweight ? "#A82C1E" : (t.count > 0 ? "#B68938" : "");
    }
  }

  /* ---------- Тема оформления (автоопределение с устройства + сохранение выбора) ---------- */
  function detectSystemTheme() {
    try {
      if (window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches) {
        return "dark";
      }
    } catch (e) {}
    return "light";
  }

  function getSavedTheme() {
    var raw = safeGet(KEYS.THEME);
    if (raw === "dark" || raw === "light") return raw;
    return null;
  }

  function getTheme() {
    return getSavedTheme() || detectSystemTheme();
  }

  function applyTheme(mode) {
    var theme = mode === "dark" ? "dark" : "light";
    var isDark = theme === "dark";
    document.documentElement.setAttribute("data-theme", theme);
    var metaTheme = document.querySelector('meta[name="theme-color"]');
    if (metaTheme) metaTheme.setAttribute("content", isDark ? "#101714" : "#1A3A2A");
    var btns = document.querySelectorAll(".js-theme-toggle");
    for (var i = 0; i < btns.length; i++) {
      btns[i].setAttribute("aria-pressed", isDark ? "true" : "false");
      var label = btns[i].querySelector(".js-theme-label");
      if (label) label.textContent = isDark ? "Светлая тема" : "Тёмная тема";
    }
  }

  function setTheme(mode, persist) {
    var theme = mode === "dark" ? "dark" : "light";
    if (persist !== false) safeSet(KEYS.THEME, theme);
    applyTheme(theme);
  }

  function toggleTheme() {
    setTheme(getTheme() === "dark" ? "light" : "dark", true);
  }

  function initSystemThemeListener() {
    try {
      if (!window.matchMedia) return;
      var mq = window.matchMedia("(prefers-color-scheme: dark)");
      var handler = function (ev) {
        if (!getSavedTheme()) applyTheme(ev.matches ? "dark" : "light");
      };
      if (mq.addEventListener) mq.addEventListener("change", handler);
      else if (mq.addListener) mq.addListener(handler);
    } catch (e) {}
  }

  /* ---------- Cookie (152-ФЗ) ---------- */
  function initCookieBanner() {
    var banner = document.getElementById("klpx-cookie-banner");
    if (!banner) return;
    var settingsBox = document.getElementById("klpx-cookie-settings");
    var analyticsCb = document.getElementById("klpx-cookie-analytics");

    var existing = safeJsonParse(safeGet(KEYS.CONSENT), null);
    banner.hidden = !!existing;
    if (existing && analyticsCb) analyticsCb.checked = !!existing.analytics;

    function saveConsent(analyticsAllowed) {
      safeSet(KEYS.CONSENT, JSON.stringify({
        version: CFG.CONSENT_VERSION,
        technical: true,
        analytics: !!analyticsAllowed,
        timestamp: new Date().toISOString()
      }));
      banner.hidden = true;
      if (settingsBox) settingsBox.hidden = true;
    }

    function on(id, fn) {
      var el = document.getElementById(id);
      if (el) el.addEventListener("click", fn);
    }

    on("klpx-cookie-accept-all", function () { saveConsent(true); });
    on("klpx-cookie-tech-only", function () { saveConsent(false); });
    on("klpx-cookie-customize", function () { if (settingsBox) settingsBox.hidden = !settingsBox.hidden; });
    on("klpx-cookie-save-custom", function () { saveConsent(analyticsCb ? analyticsCb.checked : false); });
    on("klpx-cookie-revoke-all", function () {
      safeClearAll();
      document.documentElement.removeAttribute("data-vat");
      applyTheme(getTheme());
      renderVatUI();
      renderTruckSummary();
      emitChange();
      if (analyticsCb) analyticsCb.checked = false;
      banner.hidden = false;
      if (settingsBox) settingsBox.hidden = false;
    });

    var manageBtns = document.querySelectorAll(".js-open-cookie-settings");
    for (var i = 0; i < manageBtns.length; i++) {
      manageBtns[i].addEventListener("click", function () {
        banner.hidden = false;
        if (settingsBox) settingsBox.hidden = false;
        var first = document.getElementById("klpx-cookie-save-custom");
        if (first && first.focus) first.focus();
      });
    }
  }

  /* ---------- Заявка ---------- */
  function extractFormFields(formEl) {
    var fd = {};
    var inputs = formEl.querySelectorAll("input, select, textarea");
    for (var i = 0; i < inputs.length; i++) {
      var el = inputs[i];
      if (!el.name) continue;
      fd[el.name] = el.type === "checkbox" ? !!el.checked : (el.value || "").trim();
    }
    return fd;
  }

  function isValidContact(value) {
    var v = String(value || "").trim();
    if (/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(v)) return true;
    var digits = v.replace(/\D/g, "");
    return digits.length >= 10 && digits.length <= 15;
  }

  function vatLabel(mode) {
    return ((DATA.vatModes || {})[mode] || {}).label || mode;
  }

  function buildRfqSummaryText(formEl, leadInfo) {
    var vat = getVatMode();
    var route = findRoute(getRouteId());
    var items = getSpec();
    var totals = getSpecTotals();
    var fd = formEl ? extractFormFields(formEl) : {};
    var lines = [
      "ЗАЯВКА НА ПОСТАВКУ / ЗАПРОС КОММЕРЧЕСКОГО ПРЕДЛОЖЕНИЯ",
      "Поставщик: " + (COMPANY.legal_name || "ООО «Леспромхоз „Кузнецкий“»") + ", ИНН " + (COMPANY.inn || "") + ", тел. " + (COMPANY.phone || "")
    ];
    if (leadInfo && leadInfo.lead_uid) {
      lines.push("Номер заявки: " + leadInfo.lead_uid);
      lines.push("Принята (МСК): " + (leadInfo.accepted_at_msk || ""));
    } else {
      lines.push("Дата: " + new Date().toLocaleString("ru-RU"));
    }
    lines.push("");
    lines.push("Покупатель");
    lines.push("Контактное лицо: " + (fd.contact_name || "—"));
    lines.push("Телефон или e-mail: " + (fd.contact_channel || "—"));
    lines.push("Компания или ИНН: " + (fd.company_inn || "не указано"));
    lines.push("Город доставки: " + (fd.delivery_region || (route ? route.city : "самовывоз")));
    lines.push("Налоговый режим: " + vatLabel(vat));
    lines.push("Согласие на сообщения о ценах: " + (fd.consent_ads ? "да" : "нет"));
    lines.push("");
    if (items.length) {
      lines.push("Состав партии (" + items.length + " поз.)");
      for (var j = 0; j < items.length; j++) {
        var it = items[j];
        var m = computeItemMetrics(it, vat);
        lines.push(
          (j + 1) + ". " + it.title + " — " + formatNum(m.qty, 2) + " " + m.unit +
          " (" + formatNum(m.m3, 2) + " м³, " + formatNum(m.weightKg / 1000, 2) + " т), цена: " +
          (m.unitPrice !== null ? formatRub(m.unitPrice) + "/" + m.unit : m.priceWarning) +
          (m.totalRub !== null ? ", сумма: " + formatRub(m.totalRub) : "")
        );
      }
      lines.push("Итого: " + formatNum(totals.totalM3, 2) + " м³, " + formatNum(totals.totalTons, 2) + " т" + (totals.overweight ? " (больше допустимых 21,5 т на одну машину)" : ""));
      lines.push("Ориентировочная стоимость: " + formatRub(totals.totalRub) + (isExport(vat) ? " без НДС" : " с НДС 5 %") + (totals.hasUnpriced ? " + позиции по запросу" : ""));
      lines.push("");
    }
    if (fd.spec_comment) {
      lines.push("Комментарий: " + fd.spec_comment);
      lines.push("");
    }
    lines.push("Цены ориентировочные и не являются публичной офертой (ст. 437 ГК РФ).");
    return lines.join("\n");
  }

  function openRfqModal(text, statusMsg, leadUid) {
    var modal = document.getElementById("klpx-rfq-modal");
    if (!modal) return;
    var title = document.getElementById("klpx-modal-title");
    var pre = document.getElementById("klpx-modal-text");
    var status = document.getElementById("klpx-modal-status");
    var banner = document.getElementById("klpx-modal-uid-banner");
    var mailto = document.getElementById("klpx-modal-mailto");
    if (title) title.textContent = leadUid ? "Заявка принята" : "Заявка сформирована";
    if (banner) {
      banner.hidden = !leadUid;
      banner.textContent = leadUid ? "Номер заявки: " + leadUid : "";
    }
    if (pre) pre.textContent = text;
    if (status) {
      status.textContent = statusMsg || "Заявка сохранена на этом устройстве. Отправьте её удобным способом — скопируйте текст, скачайте файл или позвоните нам.";
    }
    if (mailto) {
      var subj = encodeURIComponent((leadUid ? leadUid + " — " : "") + "Запрос коммерческого предложения");
      mailto.setAttribute("href", "mailto:" + (COMPANY.email || "") + "?subject=" + subj + "&body=" + encodeURIComponent(text.slice(0, 1500)));
    }
    modal.hidden = false;
    var closeBtn = document.getElementById("klpx-modal-close");
    if (closeBtn && closeBtn.focus) closeBtn.focus();
  }

  function extractErrorDetail(rawText, statusCode) {
    var parsed = safeJsonParse(rawText, null);
    if (parsed && parsed.detail) {
      if (typeof parsed.detail === "string") return parsed.detail;
      if (Array.isArray(parsed.detail) && parsed.detail.length) {
        var msg = String(parsed.detail[0].msg || "").replace(/^Value error,\s*/i, "");
        return msg || "Проверьте заполнение полей формы.";
      }
    }
    return "Сервер не принял заявку (код " + statusCode + "). Проверьте поля формы или позвоните нам.";
  }

  function buildApiPayload(fd) {
    var vat = getVatMode();
    var items = getSpec();
    var totals = getSpecTotals();
    var route = findRoute(getRouteId());
    var apiItems = [];
    for (var j = 0; j < items.length && j < 100; j++) {
      var it = items[j];
      var m = computeItemMetrics(it, vat);
      apiItems.push({
        sku_id: it.skuId || null,
        title: String(it.title || "").slice(0, 200),
        gost: String(it.gost || "").slice(0, 80),
        species: String(it.speciesLabel || "").slice(0, 80),
        moisture: String(it.moistureLabel || "").slice(0, 80),
        unit: m.unit,
        quantity: Number(m.qty.toFixed(2)),
        volume_m3: Number(m.m3.toFixed(2)),
        weight_tons: Number((m.weightKg / 1000).toFixed(2)),
        unit_price_rub: m.unitPrice !== null ? Math.round(m.unitPrice) : null,
        subtotal_rub: m.totalRub !== null ? Math.round(m.totalRub) : null
      });
    }
    return {
      contact_name: fd.contact_name,
      contact_channel: fd.contact_channel,
      company_inn: fd.company_inn || "",
      delivery_region: fd.delivery_region || (route ? route.city : ""),
      spec_comment: fd.spec_comment || "",
      tax_mode: vat,
      route_id: getRouteId(),
      items: apiItems,
      total_volume_m3: Number(totals.totalM3.toFixed(2)),
      total_weight_tons: Number(totals.totalTons.toFixed(2)),
      estimated_total_rub: Math.round(totals.totalRub),
      consent_pdn: true,
      consent_marketing: !!fd.consent_ads,
      consent_version: CFG.CONSENT_VERSION,
      page_source: (window.location.pathname || "/").slice(-160),
      website_hp: fd.website_hp || "",
      form_fill_ms: Math.max(0, Date.now() - PAGE_LOADED_AT)
    };
  }

  function isStaticDemoHost() {
    if (!/^https?:$/.test(window.location.protocol)) return true;
    var host = (window.location.hostname || "").toLowerCase();
    return /\.github\.io$/.test(host);
  }

  function initRfqForms() {
    var forms = document.querySelectorAll("form[data-rfq-form]");
    for (var i = 0; i < forms.length; i++) {
      (function (formEl) {
        var pdnCb = formEl.querySelector('input[name="consent_pdn"]');
        var submitBtn = formEl.querySelector('button[type="submit"]');
        var errBox = formEl.querySelector("[data-rfq-error]");
        var origText = submitBtn ? submitBtn.textContent : "Отправить заявку";

        function syncBtn() { if (submitBtn) submitBtn.disabled = !(pdnCb && pdnCb.checked); }
        if (pdnCb) pdnCb.addEventListener("change", syncBtn);
        syncBtn();

        function setError(msg) {
          if (!errBox) return;
          errBox.textContent = msg || "";
          errBox.hidden = !msg;
        }

        formEl.addEventListener("submit", function (ev) {
          ev.preventDefault();
          setError("");
          if (!pdnCb || !pdnCb.checked) { syncBtn(); return; }
          var fd = extractFormFields(formEl);
          if (!fd.contact_name || fd.contact_name.length < 2) {
            setError("Укажите, пожалуйста, имя и должность.");
            return;
          }
          if (!isValidContact(fd.contact_channel)) {
            setError("Укажите телефон (не менее 10 цифр) или рабочий e-mail.");
            return;
          }

          var text = buildRfqSummaryText(formEl, null);
          var drafts = safeJsonParse(safeGet(KEYS.DRAFTS), []);
          if (!Array.isArray(drafts)) drafts = [];
          drafts.unshift({ timestamp: new Date().toISOString(), consentVersion: CFG.CONSENT_VERSION, text: text });
          safeSet(KEYS.DRAFTS, JSON.stringify(drafts.slice(0, 10)));

          if (!CFG.API_ENDPOINT || isStaticDemoHost()) {
            var isFile = !/^https?:$/.test(window.location.protocol);
            var demoMsg = isFile
              ? null
              : "Демо-режим: заявка сформирована в браузере без подключения к серверу. Скопируйте текст расчёта, скачайте файл .txt, отправьте на почту или позвоните нам.";
            openRfqModal(text, demoMsg, null);
            return;
          }

          if (submitBtn) { submitBtn.disabled = true; submitBtn.textContent = "Отправляем…"; }
          var done = false;
          function restore() { if (submitBtn) submitBtn.textContent = origText; syncBtn(); }
          function fallback(msg) {
            if (done) return;
            done = true;
            restore();
            openRfqModal(text, msg, null);
          }

          var xhr = new XMLHttpRequest();
          xhr.open("POST", CFG.API_ENDPOINT, true);
          xhr.timeout = CFG.API_TIMEOUT_MS || 10000;
          xhr.setRequestHeader("Content-Type", "application/json;charset=UTF-8");
          xhr.onreadystatechange = function () {
            if (xhr.readyState !== 4 || done) return;
            if (xhr.status === 200) {
              done = true;
              restore();
              var resp = safeJsonParse(xhr.responseText, {}) || {};
              openRfqModal(buildRfqSummaryText(formEl, resp), resp.message || "Заявка принята, мы свяжемся с вами.", resp.lead_uid || null);
            } else if (xhr.status === 400 || xhr.status === 413 || xhr.status === 422 || xhr.status === 429) {
              done = true;
              restore();
              setError(extractErrorDetail(xhr.responseText, xhr.status));
            } else if (xhr.status !== 0) {
              fallback("Сервер временно недоступен. Заявка сохранена на этом устройстве — отправьте её удобным способом или позвоните нам.");
            }
          };
          xhr.ontimeout = function () { fallback("Сервер не ответил вовремя. Заявка сохранена на этом устройстве — отправьте её удобным способом или позвоните нам."); };
          xhr.onerror = function () { fallback("Нет связи с сервером. Заявка сохранена на этом устройстве — отправьте её удобным способом или позвоните нам."); };
          try {
            xhr.send(JSON.stringify(buildApiPayload(fd)));
          } catch (sendErr) {
            fallback("Не удалось отправить заявку. Она сохранена на этом устройстве.");
          }
        });
      })(forms[i]);
    }

    var modal = document.getElementById("klpx-rfq-modal");
    var closeBtn = document.getElementById("klpx-modal-close");
    var copyBtn = document.getElementById("klpx-modal-copy");
    var dlBtn = document.getElementById("klpx-modal-download");

    function closeModal() { if (modal) modal.hidden = true; }
    if (closeBtn) closeBtn.addEventListener("click", closeModal);
    if (modal) {
      modal.addEventListener("click", function (e) { if (e.target === modal) closeModal(); });
      document.addEventListener("keydown", function (e) { if (e.key === "Escape" && !modal.hidden) closeModal(); });
    }
    if (copyBtn) {
      copyBtn.addEventListener("click", function () {
        var pre = document.getElementById("klpx-modal-text");
        var txt = pre ? pre.textContent : "";
        function ok() {
          copyBtn.textContent = "Скопировано";
          setTimeout(function () { copyBtn.textContent = "Скопировать текст заявки"; }, 2000);
        }
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(txt).then(ok).catch(function () {});
        } else {
          var ta = document.createElement("textarea");
          ta.value = txt;
          document.body.appendChild(ta);
          ta.select();
          try { document.execCommand("copy"); ok(); } catch (e) {}
          document.body.removeChild(ta);
        }
      });
    }
    if (dlBtn) {
      dlBtn.addEventListener("click", function () {
        var pre = document.getElementById("klpx-modal-text");
        downloadText(pre ? pre.textContent : "", "zayavka-" + new Date().toISOString().slice(0, 10) + ".txt", "text/plain;charset=utf-8");
      });
    }
  }

  function downloadText(content, filename, mime) {
    var blob = new Blob([content], { type: mime });
    var url = URL.createObjectURL(blob);
    var a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
  }

  function initGlobalEvents() {
    document.addEventListener("click", function (e) {
      if (!e.target.closest) return;
      var vatBtn = e.target.closest("[data-vat-btn]");
      if (vatBtn) { setVatMode(vatBtn.getAttribute("data-vat-btn")); return; }

      var addBtn = e.target.closest("[data-add-sku]");
      if (addBtn) {
        if (addSkuToSpec(addBtn.getAttribute("data-add-sku"), addBtn.getAttribute("data-add-m3"))) {
          var orig = addBtn.getAttribute("data-orig-text") || addBtn.textContent;
          addBtn.setAttribute("data-orig-text", orig);
          addBtn.textContent = "Добавлено";
          setTimeout(function () { addBtn.textContent = orig; }, 1400);
        }
        return;
      }

      if (e.target.closest(".js-theme-toggle")) toggleTheme();
    });
  }

  function registerServiceWorker() {
    if (/^https?:$/.test(window.location.protocol) && "serviceWorker" in navigator) {
      navigator.serviceWorker.register("./sw.js").catch(function () {});
    }
  }

  /* ---------- Мобильное меню «три бревна»: выезжающая панель, закрытие по клику вне неё ---------- */
  var MOBILE_NAV_QUERY = "(max-width: 680px)";

  function initMobileNav() {
    var nav = document.getElementById("klpx-main-nav");
    var burger = document.querySelector(".js-nav-toggle");
    if (!nav || !burger) return;
    var layer = document.querySelector(".klpx-nav-layer") || nav;
    var root = document.documentElement;
    var mq = window.matchMedia ? window.matchMedia(MOBILE_NAV_QUERY) : null;
    var suppressClickUntil = 0;

    /* Параметры среднего свайпа вправо (отсекаем случайные, короткие, вертикальные и косые касания) */
    var LOCK_DIST = 14;
    var MAX_SLOPE = 0.42;    /* |dy| <= 0.42 * dx -> угол <= 22.8° от горизонтали */
    var TRACK_SLOPE = 0.45;
    var MAX_ABS_DY = 44;

    var tracking = false;
    var startX = 0;
    var startY = 0;
    var lastX = 0;
    var lastY = 0;
    var startTime = 0;
    var maxMove = 0;
    var locked = null;
    var aborted = false;

    function isOpen() { return root.classList.contains("is-nav-open"); }
    function isMobile() { return mq ? mq.matches : false; }
    function focusSilently(el) {
      if (!el || !el.focus) return;
      try { el.focus({ preventScroll: true }); } catch (e) { el.focus(); }
    }
    function resetDrag() {
      nav.style.transition = "";
      nav.style.transform = "";
    }
    function minSwipeDist(navW) {
      return Math.min(88, Math.max(60, Math.round(navW * 0.34)));
    }

    function setOpen(open, restoreFocus) {
      resetDrag();
      tracking = false;
      open = !!open && isMobile();
      if (open === isOpen()) return;
      root.classList.toggle("is-nav-open", open);
      burger.setAttribute("aria-expanded", open ? "true" : "false");
      burger.setAttribute("aria-label", open ? "Закрыть меню разделов" : "Открыть меню разделов");
      if (open) {
        focusSilently(nav.querySelector(".klpx-nav-link.is-active") || nav.querySelector(".klpx-nav-link"));
      } else if (restoreFocus !== false && nav.contains(document.activeElement)) {
        focusSilently(burger);
      }
    }

    burger.addEventListener("click", function () { setOpen(!isOpen()); });

    /* Клик по подложке, по крестику или в любом месте вне панели и бургера закрывает меню */
    document.addEventListener("click", function (e) {
      if (!isOpen()) return;
      var t = e.target;
      if (!t || !t.closest) return;
      if (Date.now() < suppressClickUntil && !t.closest(".klpx-nav-close") && !(nav.contains(t) && t.closest("a[href]"))) {
        return;
      }
      if (t.closest(".js-nav-close")) { setOpen(false); return; }
      if (!nav.contains(t) && !burger.contains(t)) setOpen(false);
    });

    /* Средний горизонтальный свайп вправо закрывает панель; косые, короткие и J-образные жесты игнорируются */
    layer.addEventListener("touchstart", function (e) {
      if (!isOpen() || !isMobile()) { tracking = false; return; }
      if (!e.touches || e.touches.length !== 1) {
        tracking = false;
        aborted = true;
        resetDrag();
        return;
      }
      var touch = e.touches[0];
      startX = touch.clientX;
      startY = touch.clientY;
      lastX = startX;
      lastY = startY;
      startTime = Date.now();
      maxMove = 0;
      locked = null;
      aborted = false;
      tracking = true;
    }, { passive: true });

    layer.addEventListener("touchmove", function (e) {
      if (!tracking || !isOpen()) return;
      if (!e.touches || e.touches.length !== 1) {
        aborted = true;
        resetDrag();
        return;
      }
      var touch = e.touches[0];
      var dx = touch.clientX - startX;
      var dy = touch.clientY - startY;
      var absDy = Math.abs(dy);
      var dist = Math.sqrt(dx * dx + dy * dy);
      if (dist > maxMove) maxMove = dist;
      lastX = touch.clientX;
      lastY = touch.clientY;
      if (aborted) return;

      if (!locked) {
        if (dist < LOCK_DIST) return;
        if (dx > 0 && absDy <= dx * MAX_SLOPE) {
          locked = "x";
        } else {
          locked = "y";
          aborted = true;
          resetDrag();
          return;
        }
      }

      if (locked === "x") {
        if (dx <= 0 || absDy > dx * TRACK_SLOPE || absDy > MAX_ABS_DY) {
          aborted = true;
          resetDrag();
          return;
        }
        if (e.cancelable) e.preventDefault();
        nav.style.transition = "none";
        nav.style.transform = "translateX(" + Math.max(0, dx - LOCK_DIST).toFixed(1) + "px)";
      }
    }, { passive: false });

    function finishTouch(e, cancelled) {
      if (!tracking) return;
      tracking = false;
      var hadMove = maxMove > LOCK_DIST;
      if (hadMove) suppressClickUntil = Date.now() + 320;
      resetDrag();
      if (cancelled || !isOpen() || aborted || locked !== "x") return;

      var touch = (e.changedTouches && e.changedTouches[0]) ? e.changedTouches[0] : null;
      var endX = touch ? touch.clientX : lastX;
      var endY = touch ? touch.clientY : lastY;
      var dx = endX - startX;
      var absDy = Math.abs(endY - startY);
      var dt = Math.max(1, Date.now() - startTime);
      var navW = nav.getBoundingClientRect().width || 192;
      var minDist = minSwipeDist(navW);

      if (
        dx >= minDist &&
        absDy <= dx * MAX_SLOPE &&
        absDy <= MAX_ABS_DY &&
        ((dt >= 35 && dt <= 700 && (dx / dt) >= 0.14) || dx >= Math.round(navW * 0.52))
      ) {
        setOpen(false, false);
      }
    }

    layer.addEventListener("touchend", function (e) { finishTouch(e, false); }, { passive: true });
    layer.addEventListener("touchcancel", function (e) { finishTouch(e, true); }, { passive: true });

    /* Переход по ссылке меню закрывает панель (важно для якорей и возврата «Назад») */
    nav.addEventListener("click", function (e) {
      if (e.target && e.target.closest && e.target.closest("a[href]")) setOpen(false, false);
    });

    document.addEventListener("keydown", function (e) {
      if (!isOpen()) return;
      if (e.key === "Escape" || e.key === "Esc") { e.preventDefault(); setOpen(false); return; }
      /* Фокус не уходит за пределы открытой панели */
      if (e.key === "Tab") {
        var items = nav.querySelectorAll("a[href], button:not([disabled])");
        if (!items.length) return;
        var first = items[0];
        var last = items[items.length - 1];
        if (e.shiftKey && (document.activeElement === first || !nav.contains(document.activeElement))) {
          e.preventDefault(); focusSilently(last);
        } else if (!e.shiftKey && (document.activeElement === last || !nav.contains(document.activeElement))) {
          e.preventDefault(); focusSilently(first);
        }
      }
    });

    var onMq = function () { if (!isMobile() && isOpen()) setOpen(false, false); };
    if (mq) {
      if (mq.addEventListener) mq.addEventListener("change", onMq);
      else if (mq.addListener) mq.addListener(onMq);
    }
    window.addEventListener("resize", onMq);
    /* Возврат кнопкой «Назад» из кэша страницы — меню всегда закрыто */
    window.addEventListener("pageshow", function () { setOpen(false, false); });
  }

  /* ---------- Круглая кнопка «Наверх»: плавно появляется после прокрутки ---------- */
  function scrollTopThreshold() {
    var ih = window.innerHeight || 800;
    var doc = document.documentElement;
    var maxScroll = Math.max(0, (doc ? doc.scrollHeight : 0) - ih);
    var base = Math.max(160, Math.round(ih * 0.2));
    if (maxScroll > 80 && maxScroll <= base + 40) {
      return Math.max(60, Math.round(maxScroll * 0.35));
    }
    return base;
  }

  function initScrollTop() {
    var btn = document.querySelector(".js-to-top");
    if (!btn) return;
    var ticking = false;
    var shown = null;

    function currentScroll() {
      return window.pageYOffset || document.documentElement.scrollTop || document.body.scrollTop || 0;
    }
    function update() {
      ticking = false;
      var show = currentScroll() > scrollTopThreshold();
      if (show === shown) return;
      shown = show;
      btn.classList.toggle("is-visible", show);
      btn.tabIndex = show ? 0 : -1;
      if (show) btn.removeAttribute("aria-hidden");
      else {
        btn.setAttribute("aria-hidden", "true");
        if (document.activeElement === btn) btn.blur();
      }
    }
    function requestUpdate() {
      if (ticking) return;
      ticking = true;
      (window.requestAnimationFrame || function (fn) { return setTimeout(fn, 16); })(update);
    }

    window.addEventListener("scroll", requestUpdate, { passive: true });
    window.addEventListener("resize", requestUpdate);
    window.addEventListener("pageshow", requestUpdate);
    document.addEventListener("klpx:statechange", requestUpdate);
    btn.addEventListener("click", function () {
      var reduce = false;
      try { reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches; } catch (e) {}
      try {
        window.scrollTo({ top: 0, left: 0, behavior: reduce ? "instant" : "smooth" });
      } catch (e2) {
        window.scrollTo(0, 0);
      }
      btn.blur();
    });
    update();
  }

  document.addEventListener("DOMContentLoaded", function () {
    applyTheme(getTheme());
    initSystemThemeListener();
    renderVatUI();
    renderTruckSummary();
    initCookieBanner();
    initRfqForms();
    initGlobalEvents();
    initMobileNav();
    initScrollTop();
    registerServiceWorker();
  });

  window.KLPX = {
    escapeHtml: escapeHtml,
    formatRub: formatRub,
    formatNum: formatNum,
    findSku: findSku,
    findRoute: findRoute,
    getDensity: getDensity,
    pricing: PRICING,
    pricingFor: pricingFor,
    exportDivisorFor: exportDivisorFor,
    defaultPriceFor: defaultPriceFor,
    clampGroupPrice: clampGroupPrice,
    catalogPriceText: catalogPriceText,
    exportDivisor: EXPORT_DIVISOR,
    getVatMode: getVatMode,
    isExport: isExport,
    setVatMode: setVatMode,
    vatLabel: vatLabel,
    getTheme: getTheme,
    setTheme: setTheme,
    toggleTheme: toggleTheme,
    applyTheme: applyTheme,
    getRouteId: getRouteId,
    setRouteId: setRouteId,
    getSpec: getSpec,
    saveSpec: saveSpec,
    addSkuToSpec: addSkuToSpec,
    addCustomToSpec: addCustomToSpec,
    updateSpecItem: updateSpecItem,
    updateSpecQty: updateSpecQty,
    removeSpecItem: removeSpecItem,
    clearSpec: clearSpec,
    computeItemMetrics: computeItemMetrics,
    getSpecTotals: getSpecTotals,
    buildRfqSummaryText: buildRfqSummaryText,
    downloadText: downloadText,
    safeClearAll: safeClearAll
  };
})(window, document);
