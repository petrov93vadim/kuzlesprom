(function (window, document) {
  "use strict";

  var NBSP = "\u00a0";

  function K() { return window.KLPX; }

  /* ---------- Фильтры прайс-листа ---------- */
  function initSkuTableFilters() {
    var table = document.getElementById("sku-catalog-table");
    if (!table) return;
    var searchEl = document.getElementById("filter-search");
    var gradeEl = document.getElementById("filter-grade");
    var moistEl = document.getElementById("filter-moisture");
    var countEl = document.getElementById("filter-count");

    function normalize(s) { return String(s || "").toLowerCase().replace(/[xх*]/g, "×").replace(/\s+/g, " "); }

    function apply() {
      var q = normalize(searchEl ? searchEl.value.trim() : "");
      var g = gradeEl ? gradeEl.value : "all";
      var m = moistEl ? moistEl.value : "all";
      var rows = table.querySelectorAll("tbody tr");
      var visible = 0;
      for (var i = 0; i < rows.length; i++) {
        var r = rows[i];
        var show = (!q || normalize(r.textContent).indexOf(q) !== -1) &&
          (g === "all" || r.getAttribute("data-grade-group") === g) &&
          (m === "all" || r.getAttribute("data-moisture") === m);
        r.hidden = !show;
        if (show) visible++;
      }
      if (countEl) countEl.textContent = "Позиций: " + visible + " из " + rows.length;
    }

    if (searchEl) searchEl.addEventListener("input", apply);
    if (gradeEl) gradeEl.addEventListener("change", apply);
    if (moistEl) moistEl.addEventListener("change", apply);
    apply();
  }

  /* ---------- Типовые заказы (вкладки) ---------- */
  function lotMetrics(lot) {
    var vol = 0, kg = 0, parts = [];
    for (var j = 0; j < lot.length; j++) {
      var sku = K().findSku(lot[j].sku_id);
      if (!sku) continue;
      var qty = lot[j].m3;
      var unit = sku.unit || "м³";
      vol += unit === "т" ? qty * (sku.vol_per_unit_m3 || 1.55) : qty;
      kg += unit === "т" ? qty * (sku.unit_weight_kg || 1000) : qty * K().getDensity(sku.species, sku.moisture);
      parts.push(sku.dims + " — " + K().formatNum(qty, 1) + NBSP + unit);
    }
    return { vol: vol, kg: kg, parts: parts };
  }

  function initBuyerProfiles() {
    var box = document.getElementById("buyer-profile-widget");
    if (!box || !window.KLPX_DATA || !K()) return;
    var profiles = window.KLPX_DATA.profiles || [];
    var tabs = box.querySelectorAll("[data-profile-id]");
    var titleEl = document.getElementById("profile-res-title");
    var descEl = document.getElementById("profile-res-desc");
    var lotEl = document.getElementById("profile-res-lot");
    var linkEl = document.getElementById("profile-res-link");
    var loadBtn = document.getElementById("profile-load-lot");
    var panel = document.getElementById("profile-panel");
    var active = profiles[0] || null;

    function render(p, focusTab) {
      if (!p) return;
      active = p;
      for (var i = 0; i < tabs.length; i++) {
        var sel = tabs[i].getAttribute("data-profile-id") === p.id;
        tabs[i].setAttribute("aria-selected", sel ? "true" : "false");
        tabs[i].tabIndex = sel ? 0 : -1;
        if (sel && focusTab) tabs[i].focus();
        if (sel && panel) panel.setAttribute("aria-labelledby", tabs[i].id);
      }
      if (titleEl) titleEl.textContent = p.title + " — " + p.badge;
      if (descEl) descEl.textContent = p.desc;
      if (linkEl) linkEl.setAttribute("href", p.target_href);
      if (lotEl) {
        var lm = lotMetrics(p.lot);
        lotEl.textContent = "Пример машины: " + lm.parts.join("; ") + ". Итого ≈" + K().formatNum(lm.vol, 1) + NBSP + "м³, " + K().formatNum(lm.kg / 1000, 1) + NBSP + "т.";
      }
    }

    function byId(id) {
      for (var k = 0; k < profiles.length; k++) if (profiles[k].id === id) return profiles[k];
      return null;
    }

    for (var i = 0; i < tabs.length; i++) {
      tabs[i].addEventListener("click", function () { render(byId(this.getAttribute("data-profile-id"))); });
      tabs[i].addEventListener("keydown", function (e) {
        if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
        e.preventDefault();
        var idx = profiles.indexOf(active);
        idx = (idx + (e.key === "ArrowRight" ? 1 : -1) + profiles.length) % profiles.length;
        render(profiles[idx], true);
      });
    }

    if (loadBtn) {
      loadBtn.addEventListener("click", function () {
        if (!active) return;
        K().clearSpec();
        for (var j = 0; j < active.lot.length; j++) K().addSkuToSpec(active.lot[j].sku_id, active.lot[j].m3);
        K().setVatMode(active.vat_mode);
        K().setRouteId(active.route_id);
        loadBtn.textContent = "Перенесено в калькулятор";
        setTimeout(function () { loadBtn.textContent = "Перенести в калькулятор"; }, 1800);
      });
    }
    render(active);
  }

  /* ---------- Маршруты ---------- */
  function initRouteExplorer() {
    var box = document.getElementById("m5-route-explorer");
    if (!box || !K()) return;
    var btns = box.querySelectorAll("[data-route-select]");
    var nodes = box.querySelectorAll(".map-node[data-route-id]");
    var titleEl = document.getElementById("route-detail-title");
    var metaEl = document.getElementById("route-detail-meta");
    var noteEl = document.getElementById("route-detail-note");

    function select(routeId, persist) {
      var r = K().findRoute(routeId);
      if (!r) return;
      if (persist) K().setRouteId(r.id);
      for (var i = 0; i < btns.length; i++) btns[i].classList.toggle("is-active", btns[i].getAttribute("data-route-select") === r.id);
      for (var j = 0; j < nodes.length; j++) nodes[j].classList.toggle("is-selected", nodes[j].getAttribute("data-route-id") === r.id);
      if (titleEl) titleEl.textContent = r.city;
      if (metaEl) metaEl.textContent = "≈" + r.distance_km + NBSP + "км от Кузнецка, " + r.corridor + ", в пути: " + r.eta_days;
      if (noteEl) noteEl.textContent = r.note;
    }

    for (var i = 0; i < btns.length; i++) {
      btns[i].addEventListener("click", function () { select(this.getAttribute("data-route-select"), true); });
    }
    for (var j = 0; j < nodes.length; j++) {
      nodes[j].addEventListener("click", function () { select(this.getAttribute("data-route-id"), true); });
      nodes[j].addEventListener("keydown", function (e) {
        if (e.key === "Enter" || e.key === " ") { e.preventDefault(); select(this.getAttribute("data-route-id"), true); }
      });
    }
    select(K().getRouteId(), false);
  }

  /* ---------- Выход поддонов ---------- */
  function initPalletYieldCalc() {
    var box = document.getElementById("pallet-yield-calc");
    if (!box || !K()) return;
    var typeEl = document.getElementById("pallet-std-select");
    var volEl = document.getElementById("pallet-truck-vol");
    var outEl = document.getElementById("pallet-yield-result");
    var addBtn = document.getElementById("pallet-add-kit-btn");
    var std = {
      eur: { name: "EUR (800×1200 мм)", deck: 0.032, block: 0.012, deckSku: "tp-22-100-1200", blockSku: "tp-75-100-1200" },
      fin: { name: "FIN (1000×1200 мм)", deck: 0.041, block: 0.015, deckSku: "tp-22-145-1200", blockSku: "tp-100-100-1200" }
    };

    function recalc() {
      var s = std[typeEl ? typeEl.value : "eur"] || std.eur;
      var vol = Math.max(10, Math.min(42, Number(volEl ? volEl.value : 28.2) || 28.2));
      var sets = Math.floor(vol / (s.deck + s.block));
      var deck = Number((sets * s.deck).toFixed(2));
      var block = Number((sets * s.block).toFixed(2));
      if (outEl) {
        outEl.innerHTML = "<strong>Из " + K().formatNum(vol, 1) + NBSP + "м³ заготовки выйдет около " + K().formatNum(sets, 0) +
          " поддонов " + K().escapeHtml(s.name) + "</strong><br><span class=\"mono\">Доска настила: " + K().formatNum(deck, 2) +
          NBSP + "м³, брусок для шашек: " + K().formatNum(block, 2) + NBSP + "м³</span>";
      }
      return { s: s, deck: deck, block: block };
    }

    if (typeEl) typeEl.addEventListener("change", recalc);
    if (volEl) volEl.addEventListener("input", recalc);
    if (addBtn) {
      addBtn.addEventListener("click", function () {
        var r = recalc();
        K().addSkuToSpec(r.s.deckSku, r.deck);
        K().addSkuToSpec(r.s.blockSku, r.block);
        addBtn.textContent = "Комплект добавлен";
        setTimeout(function () { addBtn.textContent = "Добавить комплект в расчёт"; }, 1600);
      });
    }
    recalc();
  }

  /* ---------- Калькулятор загрузки ---------- */
  function initMainCalculator() {
    var root = document.getElementById("main-truck-calculator");
    if (!root || !K() || !window.KLPX_DATA) return;
    var D = window.KLPX_DATA;
    var $ = function (id) { return document.getElementById(id); };

    var skuSelect = $("calc-sku-select");
    var skuQty = $("calc-sku-vol");
    var skuQtyLabel = $("calc-sku-qty-label");
    var skuPrice = $("calc-sku-price");
    var skuSummary = $("calc-sku-summary");
    var addSkuBtn = $("calc-add-sku-btn");
    var tEl = $("calc-custom-t"), wEl = $("calc-custom-w"), lEl = $("calc-custom-l");
    var modeEl = $("calc-custom-mode"), qtyEl = $("calc-custom-qty");
    var spEl = $("calc-custom-species"), moEl = $("calc-custom-moisture");
    var previewEl = $("calc-custom-preview");
    var routeSelect = $("calc-route-select");
    var tbody = $("calc-spec-tbody");

    function selectedSku() { return skuSelect ? K().findSku(skuSelect.value) : null; }

    function configurePriceInput(input, priceGroup, value) {
      if (!input) return;
      var p = K().pricingFor(priceGroup);
      if (p && p.mode === "fixed") {
        input.readOnly = true;
        input.min = p.base; input.max = p.base; input.step = 100;
        input.placeholder = "";
        input.value = p.base;
      } else if (p && p.mode === "range") {
        input.readOnly = false;
        input.min = p.min; input.max = p.max; input.step = p.step;
        input.placeholder = "";
        input.value = K().clampGroupPrice(priceGroup, value !== null && value !== undefined ? value : p.base);
      } else {
        input.readOnly = false;
        input.min = 0; input.removeAttribute("max"); input.step = 100;
        input.placeholder = "по запросу";
        input.value = value !== null && value !== undefined ? value : "";
      }
    }

    function updateSkuSummary() {
      var sku = selectedSku();
      if (!sku) return;
      var p = K().pricingFor(sku.price_group);
      if (skuQtyLabel) skuQtyLabel.textContent = "Количество, " + sku.unit;
      var text = sku.kind + " " + sku.dims + ", " + sku.grade + " — ";
      if (sku.domestic_only && K().isExport()) {
        text += "только по России";
      } else if (p) {
        var price = K().clampGroupPrice(sku.price_group, skuPrice && skuPrice.value ? skuPrice.value : p.base);
        var expPrice = price / K().exportDivisorFor(sku.price_group);
        if (K().isExport()) {
          text += K().formatRub(expPrice) + "/" + sku.unit + " без НДС (экспорт)";
        } else {
          text += K().formatRub(price) + "/" + sku.unit + " с НДС 5 %";
          if (sku.price_group === "pellets") text += " (на экспорт также " + K().formatRub(expPrice) + "/" + sku.unit + ")";
        }
      } else {
        var manual = skuPrice && skuPrice.value ? K().clampGroupPrice(sku.price_group, skuPrice.value) : null;
        text += manual !== null ? K().formatRub(manual) + "/" + sku.unit + " (ориентир вручную)" : "цена по запросу";
      }
      if (skuSummary) skuSummary.textContent = text;
    }

    function onSkuChange() {
      var sku = selectedSku();
      if (!sku) return;
      configurePriceInput(skuPrice, sku.price_group, K().defaultPriceFor(sku.price_group));
      if (skuQty) skuQty.value = sku.unit === "т" ? 20 : sku.pack_m3;
      updateSkuSummary();
    }

    function customCalc() {
      var t = Math.max(1, Number(tEl.value) || 0);
      var w = Math.max(1, Number(wEl.value) || 0);
      var l = Math.max(100, Number(lEl.value) || 0);
      var qty = Math.max(0.01, Number(qtyEl.value) || 0);
      var one = (t / 1000) * (w / 1000) * (l / 1000);
      var m3 = modeEl.value === "pcs" ? one * qty : qty;
      var pcs = one > 0 ? Math.round(m3 / one) : 0;
      var kg = m3 * K().getDensity(spEl.value, moEl.value);
      var pg = (spEl.value === "pine" && moEl.value === "ev") ? "pine_edged" : "on_request";
      var priceText = "цена по запросу";
      if (pg === "pine_edged") {
        var base = K().defaultPriceFor("pine_edged");
        priceText = K().isExport()
          ? K().formatRub(base / K().exportDivisorFor("pine_edged")) + "/м³ без НДС"
          : K().formatRub(base) + "/м³ с НДС 5 %";
      }
      if (previewEl) {
        previewEl.textContent = K().formatNum(m3, 3) + NBSP + "м³ (" + K().formatNum(pcs, 0) + NBSP + "шт.), масса ≈" + K().formatNum(kg / 1000, 2) + NBSP + "т — " + priceText;
      }
      return { t: t, w: w, l: l, m3: m3, priceGroup: pg };
    }

    function render() {
      var items = K().getSpec();
      var totals = K().getSpecTotals();
      var vat = K().getVatMode();
      var exp = K().isExport(vat);
      var limitKg = (window.KLPX_CONFIG || {}).TRUCK_WEIGHT_LIMIT_KG || 21500;
      var targetVol = (window.KLPX_CONFIG || {}).TRUCK_TARGET_VOL_M3 || 38;

      var r = K().findRoute(K().getRouteId());
      if (routeSelect && r) routeSelect.value = r.id;
      if ($("calc-route-info") && r) $("calc-route-info").textContent = "≈" + r.distance_km + NBSP + "км, " + r.corridor + ", в пути: " + r.eta_days;
      if ($("print-lot-meta") && r) {
        $("print-lot-meta").textContent = "Доставка: " + r.city + " (≈" + r.distance_km + NBSP + "км), " + K().vatLabel(vat) + ", " + new Date().toLocaleDateString("ru-RU");
      }

      var volPct = Math.min(100, totals.totalM3 / targetVol * 100);
      var wtPct = Math.min(100, totals.totalKg / limitKg * 100);
      $("gauge-vol-label").textContent = K().formatNum(totals.totalM3, 2) + " / " + K().formatNum(targetVol, 1) + NBSP + "м³";
      $("gauge-wt-label").textContent = K().formatNum(totals.totalTons, 2) + " / 21,50" + NBSP + "т";
      $("gauge-vol-fill").style.width = volPct.toFixed(1) + "%";
      $("gauge-vol-fill").className = "gauge-fill" + (totals.totalM3 > targetVol ? " is-warn" : "");
      $("gauge-wt-fill").style.width = wtPct.toFixed(1) + "%";
      $("gauge-wt-fill").className = "gauge-fill" + (totals.overweight ? " is-over" : (wtPct > 85 ? " is-warn" : ""));
      $("calc-weight-alert").hidden = !totals.overweight;
      $("calc-total-m3").textContent = K().formatNum(totals.totalM3, 2) + NBSP + "м³";
      $("calc-total-tons").textContent = K().formatNum(totals.totalTons, 2) + NBSP + "т";
      $("calc-total-rub").textContent = totals.count ? K().formatRub(totals.totalRub) : "0" + NBSP + "₽";
      $("calc-total-rub-caption").textContent = (exp ? "стоимость без НДС (экспорт)" : "стоимость с НДС 5 %") + (totals.hasUnpriced ? ", без позиций «по запросу»" : "");

      if (!tbody) return;
      if (!items.length) {
        tbody.innerHTML = "<tr><td colspan=\"7\">Пока пусто. Выберите позицию из каталога, добавьте нестандартное сечение или перенесите типовой заказ с главной страницы.</td></tr>";
        return;
      }
      var esc = K().escapeHtml;
      var html = [];
      for (var i = 0; i < items.length; i++) {
        var it = items[i];
        var m = K().computeItemMetrics(it, vat);
        var p = K().pricingFor(it.priceGroup);
        var priceAttrs;
        if (p && p.mode === "fixed") {
          priceAttrs = "min=\"" + p.base + "\" max=\"" + p.base + "\" step=\"100\" readonly";
        } else if (p && p.mode === "range") {
          priceAttrs = "min=\"" + p.min + "\" max=\"" + p.max + "\" step=\"" + p.step + "\"";
        } else {
          priceAttrs = "min=\"0\" step=\"100\" placeholder=\"по запросу\"";
        }
        var priceVal = m.basePrice !== null ? m.basePrice : "";
        var priceNote = "";
        if (it.domestic_only && exp) priceNote = "<small class=\"gauge-note\">только по России</small>";
        else if (exp && m.unitPrice !== null) priceNote = "<small class=\"gauge-note\">экспорт: " + K().formatRub(m.unitPrice) + "</small>";
        html.push(
          "<tr>" +
          "<td><strong>" + esc(it.title) + "</strong><br><span class=\"sku-note\">" + esc(it.gost) + "</span></td>" +
          "<td>" + esc(it.speciesLabel) + "<br><span class=\"sku-note\">" + esc(it.moistureLabel) + "</span></td>" +
          "<td><input type=\"number\" class=\"input calc-qty-input js-calc-qty\" data-uid=\"" + esc(it.uid) + "\" value=\"" + esc(it.m3) + "\" step=\"0.1\" min=\"0.1\" aria-label=\"Количество, " + esc(m.unit) + "\"><span class=\"cell-unit\">" + esc(m.unit) + "</span></td>" +
          "<td class=\"mono\">" + K().formatNum(m.weightKg / 1000, 2) + NBSP + "т</td>" +
          "<td><input type=\"number\" class=\"input calc-price-input js-calc-price\" data-uid=\"" + esc(it.uid) + "\" value=\"" + esc(priceVal) + "\" " + priceAttrs + " aria-label=\"Цена за " + esc(m.unit) + ", рублей\">" + priceNote + "</td>" +
          "<td class=\"price-cell\">" + (m.totalRub !== null ? K().formatRub(m.totalRub) : esc(m.priceWarning)) + "</td>" +
          "<td class=\"no-print\"><button type=\"button\" class=\"btn btn-sm js-calc-del\" data-uid=\"" + esc(it.uid) + "\">Удалить</button></td>" +
          "</tr>"
        );
      }
      tbody.innerHTML = html.join("");
    }

    if (skuSelect) skuSelect.addEventListener("change", onSkuChange);
    if (skuPrice) {
      skuPrice.addEventListener("input", updateSkuSummary);
      skuPrice.addEventListener("change", function () {
        var sku = selectedSku();
        if (sku) {
          var v = K().clampGroupPrice(sku.price_group, skuPrice.value);
          skuPrice.value = v !== null ? v : "";
        }
        updateSkuSummary();
      });
    }
    if (addSkuBtn) {
      addSkuBtn.addEventListener("click", function () {
        var sku = selectedSku();
        if (!sku) return;
        K().addSkuToSpec(sku.id, skuQty ? skuQty.value : null, skuPrice ? skuPrice.value : null);
        addSkuBtn.textContent = "Добавлено";
        setTimeout(function () { addSkuBtn.textContent = "Добавить в расчёт"; }, 1200);
      });
    }

    [tEl, wEl, lEl, modeEl, qtyEl, spEl, moEl].forEach(function (el) {
      if (!el) return;
      el.addEventListener("input", customCalc);
      el.addEventListener("change", customCalc);
    });
    customCalc();

    var addCustomBtn = $("calc-add-custom-btn");
    if (addCustomBtn) {
      addCustomBtn.addEventListener("click", function () {
        var c = customCalc();
        K().addCustomToSpec({
          title: "Нестандартное сечение " + c.t + "×" + c.w + "×" + c.l,
          species: spEl.value,
          speciesLabel: (D.species[spEl.value] || {}).name || "Сосна",
          moisture: moEl.value,
          moistureLabel: (D.moisture[moEl.value] || {}).label || "Естественная влажность",
          m3: c.m3
        });
      });
    }

    if (routeSelect) routeSelect.addEventListener("change", function () { K().setRouteId(routeSelect.value); });

    if (tbody) {
      tbody.addEventListener("change", function (e) {
        var t = e.target;
        if (!t || !t.getAttribute) return;
        var uid = t.getAttribute("data-uid");
        if (t.classList.contains("js-calc-qty")) K().updateSpecItem(uid, { m3: t.value });
        if (t.classList.contains("js-calc-price")) K().updateSpecItem(uid, { price: t.value });
      });
      tbody.addEventListener("click", function (e) {
        var del = e.target.closest ? e.target.closest(".js-calc-del") : null;
        if (del) K().removeSpecItem(del.getAttribute("data-uid"));
      });
    }

    var on = function (id, fn) { var el = $(id); if (el) el.addEventListener("click", fn); };
    on("calc-clear-btn", function () { K().clearSpec(); });
    on("calc-print-btn", function () { window.print(); });
    on("calc-export-txt-btn", function () {
      K().downloadText(K().buildRfqSummaryText(null, null), "raschet-" + new Date().toISOString().slice(0, 10) + ".txt", "text/plain;charset=utf-8");
    });
    on("calc-fill-rfq-btn", function () {
      var form = document.querySelector("form[data-rfq-form]");
      if (!form) return;
      var r = K().findRoute(K().getRouteId());
      var t = K().getSpecTotals();
      var reg = form.querySelector('input[name="delivery_region"]');
      var com = form.querySelector('textarea[name="spec_comment"]');
      if (reg && r && !reg.value) reg.value = r.city;
      if (com) com.value = "Прошу рассчитать партию из калькулятора: " + t.count + NBSP + "поз., " + K().formatNum(t.totalM3, 2) + NBSP + "м³, " + K().formatNum(t.totalTons, 2) + NBSP + "т.";
      if (form.scrollIntoView) form.scrollIntoView({ behavior: "smooth", block: "start" });
    });

    document.addEventListener("klpx:statechange", function () { render(); updateSkuSummary(); customCalc(); });
    onSkuChange();
    render();
  }

  function initPrivacyWipeButton() {
    var btn = document.getElementById("privacy-wipe-storage");
    var msg = document.getElementById("privacy-wipe-status");
    if (!btn || !K()) return;
    btn.addEventListener("click", function () {
      K().safeClearAll();
      if (K().applyTheme && K().getTheme) K().applyTheme(K().getTheme());
      if (msg) msg.textContent = "Данные на этом устройстве удалены, согласие отозвано.";
      var banner = document.getElementById("klpx-cookie-banner");
      if (banner) banner.hidden = false;
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    initSkuTableFilters();
    initBuyerProfiles();
    initRouteExplorer();
    initPalletYieldCalc();
    initMainCalculator();
    initPrivacyWipeButton();
  });
})(window, document);
