// Ранняя вкладка консоли: показать сохранённую страницу до первой отрисовки.
//
// Файл подключается в <head> синхронно. К этому моменту body ещё не разобран,
// поэтому нужная вкладка показывается через <style> и класс на <html>: иначе
// браузер успевает нарисовать «Обзор» (он виден в разметке по умолчанию), и
// при обновлении страницы (F5) консоль мелькает — «Обзор», затем сохранённая
// вкладка, — пока trySession() не ответит с сервера и не вызовет showTab().
//
// Стиль и класс снимает showTab() в admin.js, когда вкладка стала настоящей.
(function () {
  var root = document.documentElement;
  var tab = "";
  try {
    tab = localStorage.getItem("careerlab.adminTab") || "";
  } catch (_) { return; }
  // «Обзор» — вкладка по умолчанию: её показывать не нужно, она и так видна.
  if (!tab || tab === "overview") return;
  var allowed = ["now", "money", "people", "actions"];
  if (allowed.indexOf(tab) < 0) return;

  root.classList.add("early-" + tab);
  var st = document.createElement("style");
  st.id = "earlyAdminStyle";
  st.textContent =
    "#tab-overview { display: none !important; }" +
    "#tab-" + tab + " { display: block !important; }" +
    "html.early-" + tab + " .tabs button[data-tab='overview'] {" +
    " background: none; border-color: transparent; color: var(--muted); }" +
    "html.early-" + tab + " .tabs button[data-tab='" + tab + "'] {" +
    " background: var(--panel); border-color: var(--line); color: var(--text); }";
  document.head.appendChild(st);
})();
