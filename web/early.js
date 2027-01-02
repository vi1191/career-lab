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
  var guest = "";
  try {
    view = new URLSearchParams(location.search).get("show")
      || localStorage.getItem("careerlab.view") || "";
    slim = localStorage.getItem("careerlab.slim") || "";
    guest = localStorage.getItem("careerlab.guest") || "";
  } catch (_) { return; }

  // Ранняя раскладка: сайдбар «Данные рождения» скрыт и у зарегистрированного
  // с сохранённой анкетой (paintSlim ставит .slim), и у гостя (renderGuest
  // ставит .guestMode) — но обе раскладки включаются уже после ответа сервера,
  // и при F5 страница сначала рисуется в две колонки с сайдбаром и «Загрузка…»,
  // а потом перестраивается в одну: контент «схлопывается», окна мелькают.
  // Флаги careerlab.slim (paintSlim в account.js) и careerlab.guest
  // (renderAccount в account.js) ставят прошлый визит; здесь они применяют
  // одноколоночную раскладку сразу, до загрузки JS. Снимает класс paintSlim()
  // и renderGuest(), когда данные пришли.
  if (slim || guest) {
    root.classList.add("early-slim");
    var stSlim = document.createElement("style");
    stSlim.id = "earlySlimStyle";
    stSlim.textContent =
      "html.early-slim .layout {" +
      " grid-template-columns: minmax(0, 1fr); max-width: 1120px; }" +
      "html.early-slim .layout .sidebar { display: none; }";
    document.head.appendChild(stSlim);
  }

  // «Семья» (people) показываем заранее, как и остальные: иначе при F5
  // человек с семейной вкладки мелькает «Профиль», а потом прыгает на «Семью».
  // Ранний показ — не утечка: careerlab.view="people" сохраняется, только
  // когда вкладка была открыта, а она видна лишь семейному тарифу и владельцу.
  // Если закладка устарела (тариф сменился), renderAccount (account.js) уводит
  // на «Профиль» и снимает этот ранний показ.
  // (Вкладки «Тесты» больше нет: прохождение переехало в «Портрет».)
  var allowed = ["portrait", "professions", "plans", "matrix", "cosmos", "people"];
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
    // max-width должен совпадать с .hide-sidebar в style.css — иначе
    // при передаче управления от early.js к paintView контент «дёргается».
    "html.early-" + view + " .layout {" +
    " grid-template-columns: minmax(0, 1fr); max-width: 1120px; }" +
    "html.early-" + view + " .layout .sidebar { display: none; }";
  document.head.appendChild(st);
  // «Космос» — полноэкранный режим (cosmos-mode в cosmos.css): display:block,
  // max-width:none, padding:0. Без этого раннего стиля при F5 на «Космосе»
  // сначала рисуется обычная раскладка с сайдбаром, потом перестройка —
  // скачок +566 px. Отдельный <style> с !important: специфичность та же,
  // но порядок добавления не гарантирует переопределение при += к textContent.
  if (view === "cosmos") {
    var stCosmos = document.createElement("style");
    stCosmos.id = "earlyCosmosStyle";
    stCosmos.textContent =
      "html.early-cosmos .layout {" +
      " display: block !important; max-width: none !important;" +
      " padding: 0 !important; gap: 0 !important; }";
    document.head.appendChild(stCosmos);
  }
})();
