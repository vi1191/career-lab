// Страница /kuda: по клику на вопрос остальные сворачиваются — страница
// читается как диалог, а не как длинный список. Скрипт вынесен в отдельный
// файл: строгий CSP (script-src 'self') не пропускает inline-скрипты.
(function () {
  "use strict";

  var items = document.querySelectorAll(".faq details");
  if (!items.length) return;

  items.forEach(function (d) {
    d.addEventListener("toggle", function () {
      if (!d.open) return;
      items.forEach(function (o) {
        if (o !== d && o.open) o.open = false;
      });
    });
  });
})();
