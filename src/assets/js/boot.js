/* Ранняя настройка страницы до первой отрисовки: тема оформления и налоговый режим.
   Подключается в <head> без defer, поэтому страница не мерцает после загрузки. */
(function () {
  var theme = "light";
  try {
    var saved = window.localStorage.getItem("klpx_theme");
    if (saved === "dark" || saved === "light") {
      theme = saved;
    } else if (window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches) {
      theme = "dark";
    }
  } catch (e) {
    try {
      if (window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches) {
        theme = "dark";
      }
    } catch (e2) {
      theme = "light";
    }
  }
  document.documentElement.setAttribute("data-theme", theme);

  try {
    var vat = window.localStorage.getItem("klpx_vat_mode");
    if (vat === "export_vat0" || vat === "export0") {
      document.documentElement.setAttribute("data-vat", "export_vat0");
    }
  } catch (e3) {
    /* Хранилище недоступно — используем значения по умолчанию. */
  }
})();
