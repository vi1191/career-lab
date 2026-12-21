// Ранняя вкладка: показать сохранённую страницу до первой отрисовки.
//
// Файл подключается в <head> синхронно. К этому моменту body ещё не
// разобран, поэтому нужную вкладку показываем через <style> и класс на
// <html>: иначе браузер успевает нарисовать «Профиль» (он виден в разметке
// по умолчанию), и при обновлении страницы (F5) она мелькает, прежде чем
// приложение переключится на текущую.
//
// Стиль и класс снимает paintView() в app.js, когда приложение готово.
(function () {
  var root = document.documentElement;
  var view = "";
  try {
    view = new URLSearchParams(location.search).get("show")
      || localStorage.getItem("careerlab.view") || "";
  } catch (_) { return; }
  // «Семья» (people) может быть скрыта тарифом — её заранее не показываем.
  var allowed = ["tests", "portrait", "professions", "plans", "matrix", "cosmos"];
  if (allowed.indexOf(view) < 0) return;

  root.classList.add("early-" + view);
  var st = document.createElement("style");
  st.id = "earlyViewStyle";
  st.textContent =
    "#view-profile { display: none !important; }" +
    "#view-" + view + " { display: flex !important; }" +
    "html.early-" + view + " .tab[data-view='profile'] {" +
    " background: transparent; color: var(--muted); box-shadow: none; }" +
    "html.early-" + view + " .tab[data-view='" + view + "'] {" +
    " background: var(--accent); color: #04121f;" +
    " box-shadow: 0 2px 10px rgba(56, 189, 248, .3); }";
  document.head.appendChild(st);
})();
