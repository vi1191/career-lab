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
  var slim = "";
  try {
    view = new URLSearchParams(location.search).get("show")
      || localStorage.getItem("careerlab.view") || "";
    slim = localStorage.getItem("careerlab.slim") || "";
  } catch (_) { return; }

  // Ранняя раскладка: у зарегистрированного с сохранённой анкетой сайдбар
  // скрыт (paintSlim ставит .slim), но это происходит уже после ответа
  // сервера — и при F5 страница сначала рисуется с сайдбаром (две колонки),
  // потом перестраивается в одну: контент «схлопывается и разворачивается»
  // на всех вкладках сразу. Флаг careerlab.slim ставит paintSlim() в
  // account.js; здесь он применяет одноколоночную раскладку сразу, до
  // загрузки JS. Снимает класс paintSlim(), когда данные пришли.
  if (slim) {
    root.classList.add("early-slim");
    var stSlim = document.createElement("style");
    stSlim.id = "earlySlimStyle";
    stSlim.textContent =
      "html.early-slim .layout {" +
      " grid-template-columns: minmax(0, 1fr); max-width: 1120px; }" +
      "html.early-slim .layout .sidebar { display: none; }";
    document.head.appendChild(stSlim);
  }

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
    " box-shadow: 0 2px 10px rgba(56, 189, 248, .3); }" +
    // На всех вкладках кроме «Профиля» paintView скрывает сайдбар
    // (hide-sidebar) — но это происходит уже после загрузки JS, и при F5
    // контент сначала рисуется в двух колонках, потом перестраивается в
    // одну. Раннее состояние скрывает сайдбар сразу: прыжка нет.
    "html.early-" + view + " .layout {" +
    " grid-template-columns: minmax(0, 1fr); }" +
    "html.early-" + view + " .layout .sidebar { display: none; }";
  document.head.appendChild(st);
})();
