// Career Lab — profile, portrait, people. Tests live in tests.js.

const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];

const esc = (s) => String(s ?? "").replace(/[&<>"']/g,
  (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;",
            "'": "&#39;" }[c]));

// Кто смотрит страницу. На сервере анкеты лежат в одной базе, поэтому
// перед показом спрашиваем, кто вошёл. Локально сервер отвечает
// multiuser:false, и экран входа не появляется вовсе.
const auth = {
  multiuser: false,
  user: null,
  guest: false,
  owner: false,
  limits: null,
  usage: null,
  // Согласие родителя: {needed, email, confirmed}. Приходит с сервера —
  // возраст считается по дате рождения, а не по галочке в форме.
  parent: null,
  // Доступ: {ok, reason, message}. Сервер закрывает аккаунт, когда человек
  // вырос из школьного тарифа или закончился оплаченный год.
  access: null,
};
// tests.js — отдельный файл и должен видеть тот же объект, а не свою копию
// флагов: иначе «полный доступ» в одном месте включался бы, а в другом нет.
window.auth = auth;

// 401 означает «вход истёк или его нет». Молча показываем экран входа —
// иначе человек видит пустую страницу со словами «нужен вход».
function apiFail(r, j) {
  if (r.status === 401 && j && j.auth) showAuth("Время входа истекло — войдите снова");
  const err = new Error((j && j.error) || r.statusText);
  // Поля сервера (например need_email) переносим на ошибку: по одному
  // тексту непонятно, что это правило, а не сбой.
  if (j && typeof j === "object") {
    for (const k of Object.keys(j)) if (!(k in err)) err[k] = j[k];
  }
  return err;
}

const api = {
  async get(path) {
    const r = await fetch(path);
    const j = await r.json();
    if (!r.ok) throw apiFail(r, j);
    return j;
  },
  async post(path, body) {
    const r = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const j = await r.json();
    if (!r.ok) throw apiFail(r, j);
    return j;
  },
  async del(path) {
    const r = await fetch(path, { method: "DELETE" });
    const j = await r.json();
    if (!r.ok) throw apiFail(r, j);
    return j;
  },
};

// ---------------------------------------------------------------- диалоги
//
// Нативные confirm() и alert() блокируют страницу, не стилизуются и на
// телефоне выглядят чужеродно. Здесь свои: один и тот же вид на всех
// экранах, для удаления аккаунта — ввод слова целиком.

let askResolver = null;

function askConfirm(opts) {
  const o = opts || {};
  const modal = $("#askModal");
  if (!modal) return Promise.resolve(window.confirm(o.text || "Подтвердите?"));
  $("#askTitle").textContent = o.title || "Подтвердите действие";
  $("#askText").textContent = o.text || "";
  $("#askError").hidden = true;
  const wordRow = $("#askWordRow");
  const word = (o.word || "").toUpperCase();
  wordRow.hidden = !word;
  $("#askWord").textContent = word;
  $("#askWordInput").value = "";
  const ok = $("#askOk");
  ok.textContent = o.ok || "Подтвердить";
  ok.classList.toggle("danger", !!o.danger);
  ok.classList.toggle("primary", !o.danger);
  modal.classList.remove("hidden");
  setTimeout(() => (word ? $("#askWordInput") : ok).focus(), 50);

  return new Promise((resolve) => {
    askResolver = resolve;
  });
}

function askClose(result) {
  const modal = $("#askModal");
  if (modal) modal.classList.add("hidden");
  const done = askResolver;
  askResolver = null;
  if (done) done(result);
}

function askCheck() {
  const row = $("#askWordRow");
  if (!row.hidden) {
    const want = ($("#askWord").textContent || "").trim().toUpperCase();
    const got = ($("#askWordInput").value || "").trim().toUpperCase();
    if (got !== want) {
      $("#askError").textContent = "Напишите слово точно — так защита от случайного нажатия.";
      $("#askError").hidden = false;
      return false;
    }
  }
  askClose(true);
  return true;
}

let toastTimer = null;

function notify(text, bad) {
  const el = $("#toast");
  if (!el) return;
  el.textContent = text;
  el.classList.toggle("bad", !!bad);
  el.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.hidden = true; }, bad ? 6000 : 3500);
}

// Скачивание файла: ссылка с download, браузер сам сохраняет.
function download(url) {
  window.location.href = url;
}

// Аналитика: анонимный номер посетителя в cookie; IP и User-Agent
// сервер добавляет сам. Отправляем через sendBeacon: он переживает переход
// на другую страницу и не оставляет в журнале оборванных запросов. Если
// браузер старый — обычный fetch, тоже молча. props — дополнительные поля
// события (например, куда кликнули: el).
// Метка кампании из адреса страницы: utm_source/utm_medium/utm_campaign одной
// строкой и ref (кто поделился ссылкой). Нужна, чтобы события вкладок, тестов
// и кликов знали, из какой рекламы или от какого партнёра пришёл человек.
function campaignParams() {
  const out = {};
  try {
    const q = new URLSearchParams(location.search);
    const parts = [];
    for (const key of ["utm_source", "utm_medium", "utm_campaign"]) {
      const v = (q.get(key) || "").trim();
      if (v) parts.push(v.slice(0, 60));
    }
    if (parts.length) out.utm = parts.join("/").slice(0, 160);
    const ref = (q.get("ref") || "").trim();
    if (ref) out.ref = ref.slice(0, 80);
  } catch (_) { /* старый браузер */ }
  return out;
}

function track(ev, tab, props) {
  const body = Object.assign(
    { ev, tab, path: location.pathname }, campaignParams(), props || {});
  const payload = JSON.stringify(body);
  try {
    if (navigator.sendBeacon) {
      const blob = new Blob([payload], { type: "application/json" });
      if (navigator.sendBeacon("/api/track", blob)) return;
    }
  } catch (_) { /* игнорируем */ }
  try {
    fetch("/api/track", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: payload,
    }).catch(() => {});
  } catch (_) { /* старый браузер */ }
}

// Подпись клика для журнала: кнопка, ссылка, вкладка, чип. Текст обрезаем,
// чтобы журнал не раздувался, а у ссылки оставляем адрес.
const clickLabel = (target) => {
  if (!target || typeof target.closest !== "function") return "";
  const el = target.closest(
    "button, a, [role='button'], .tab, .chip, .dirRow, summary");
  if (!el) return "";
  const tag = el.tagName.toLowerCase();
  const id = el.id ? "#" + el.id : "";
  const text = String(el.innerText || el.getAttribute("aria-label")
    || el.getAttribute("title") || "").trim().replace(/\s+/g, " ").slice(0, 40);
  let href = "";
  if (tag === "a" && el.getAttribute("href")) {
    href = " → " + el.getAttribute("href").slice(0, 40);
  }
  return (tag + id + (text ? " «" + text + "»" : "") + href).slice(0, 80);
};

// Клики: сколько и куда нажимают посетители. Один слушатель на документ в
// фазе перехвата — не мешает обработчикам кнопок и не теряет клики.
function bindClickTracking() {
  if (window.__klClicksBound) return;
  window.__klClicksBound = true;
  document.addEventListener("click", (e) => {
    const label = clickLabel(e.target);
    if (!label) return;
    const hit = e.target.closest(
      "button, a, [role='button'], .tab, .chip, .dirRow, summary");
    const cur = document.querySelector(".tab.on");
    const tab = (hit && hit.dataset && hit.dataset.view)
      || (cur && cur.dataset && cur.dataset.view) || "";
    track("click", tab, { el: label, path: location.pathname.slice(0, 80) });
  }, true);
}
bindClickTracking();

const state = {
  profileId: localStorage.getItem("careerlab.profile") || null,
  profile: null,
  profiles: [],
  // Форма изменена относительно сохранённой анкеты: кнопка «Сохранить
  // профиль» появляется, когда есть что сохранять. Сбрасывается при
  // загрузке анкеты в форму и после успешного сохранения.
  formDirty: false,
  // Нажата «Новая анкета»: поля открыты, пока следующая анкета не сохранена.
  // Сохранённую анкету не редактируют (сервер тоже не даёт её перезаписать).
  newProfile: false,
  // Открыта анкета из семьи (просмотр): своя анкета не показывается,
  // кнопка сохранения скрыта, сверху плашка с возвратом.
  familyView: false,
  ownProfileId: null,
  // Как читать список профессий: true — «с учётом тестов» (по умолчанию),
  // false — «по дате рождения». Выбор сохраняется.
  profMode: localStorage.getItem("careerlab.profTests") !== "0",
  cities: {},
  citiesIndex: {},
  // Страны для поля «Страна» и текущий список городов выбранной страны.
  countries: [],
  countryIndex: {},   // название (нижний регистр) -> ISO-код
  countryCities: {},
  // null, а не {}: пустой объект «правдив», и проверка `if (!state.glossary)`
  // не грузила подсказки вовсе — все тексты из справочника молча пропадали.
  glossary: null,
  tests: {},
  testList: null,
  // Анкета гостя: то, что он заполнил до регистрации. Сохраняем исходные
  // поля, чтобы после регистрации записать их без повторного ввода.
  pendingBody: null,
  // Показывать ли владельцу все тесты или только свою возрастную группу.
  // Это вид карточек, а не право: право проверяет сервер.
  // По умолчанию — «по возрасту». «Все тесты» включается отдельно и
  // запоминается: человек должен сам выбрать, что ему видеть.
  showAllTests: localStorage.getItem("kl-alltests") === "1",
};

// ------------------------------------------------------------- tooltips

function tip(title, text) {
  if (!text) return "";
  return ` tabindex="0" data-tip-h="${esc(title || "")}" data-tip="${esc(text)}"`;
}

// Wrap any inline text into a hoverable span.
function tipSpan(text, title, body, cls) {
  return `<span class="has-tip${cls ? " " + cls : ""}"${tip(title, body)}>${esc(text)}</span>`;
}

function g(...path) {
  let cur = state.glossary;
  for (const p of path) {
    if (!cur) return null;
    cur = cur[p];
  }
  return cur;
}

function initTooltips() {
  const el = document.getElementById("tip");
  // Scripts may run before the tooltip node is parsed — wait for the DOM.
  if (!el) {
    document.addEventListener("DOMContentLoaded", initTooltips, { once: true });
    return;
  }
  if (el.dataset.bound === "1") return;
  el.dataset.bound = "1";
  let current = null;

  const show = (target) => {
    const body = target.dataset.tip;
    if (!body) return;
    const head = target.dataset.tipH || "";
    el.innerHTML = (head ? `<b>${esc(head)}</b>` : "") + esc(body);
    el.classList.add("on");

    const r = target.getBoundingClientRect();
    const tw = el.offsetWidth;
    const th = el.offsetHeight;
    let left = r.left + r.width / 2 - tw / 2;
    let top = r.top - th - 9;

    if (left < 8) left = 8;
    if (left + tw > window.innerWidth - 8) left = window.innerWidth - tw - 8;
    if (top < 8) top = r.bottom + 9;

    el.style.left = left + "px";
    el.style.top = top + "px";
  };

  document.addEventListener("mouseover", (e) => {
    const t = e.target.closest("[data-tip]");
    if (!t || t === current) return;
    current = t;
    show(t);
  });

  document.addEventListener("mouseout", (e) => {
    const t = e.target.closest("[data-tip]");
    if (!t) return;
    if (e.relatedTarget && t.contains(e.relatedTarget)) return;
    current = null;
    el.classList.remove("on");
  });

  document.addEventListener("click", (e) => {
    const t = e.target.closest("[data-tip]");
    if (!t) { el.classList.remove("on"); current = null; return; }
    if (current === t && el.classList.contains("on")) {
      el.classList.remove("on");
      current = null;
      return;
    }
    current = t;
    show(t);
  });

  window.addEventListener("scroll", () => {
    current = null;
    el.classList.remove("on");
  }, { passive: true });

  // Keyboard: tabbing through terms shows the same tooltip.
  document.addEventListener("focusin", (e) => {
    const t = e.target.closest("[data-tip]");
    if (t) { current = t; show(t); }
  });

  document.addEventListener("focusout", () => {
    current = null;
    el.classList.remove("on");
  });
}

// ------------------------------------------------------------- rendering

function card(title, tag) {
  const c = document.createElement("section");
  c.className = "card";
  if (title) {
    const h = document.createElement("h3");
    h.textContent = title;
    if (tag) {
      const t = document.createElement("span");
      t.className = "tag";
      t.textContent = tag;
      h.appendChild(t);
    }
    c.appendChild(h);
  }
  return c;
}

const LAYER_GROUP = {
  "матрица": "матрица", "небо": "небо", "китай": "китай",
  "имя": "имя", "аспекты": "аспекты", "час": "час рождения",
  "bigfive": "Big Five", "riasec": "RIASEC", "learning": "обучаемость",
};

function renderHero(p) {
  const el = card("", null);
  el.classList.add("hero");
  const b = p.birth;

  const left = document.createElement("div");
  left.className = "heroMain";
  // Время может быть пустым (человек не помнит) — тогда не показываем его,
  // вместо цифры честнее слова «время не указано».
  const timePart = b.time ? " · " + esc(b.time) : " · время не указано";
  left.innerHTML =
    `<div class="hero-name">${esc(b.name)}</div>
     <div class="hero-sub">${esc(b.date)}${timePart} · ${esc(b.place)} · UTC+${b.utc}</div>`;
  el.appendChild(left);

  const gauge = document.createElement("div");
  gauge.className = "gauge";
  gauge.innerHTML =
    `<div class="gauge-ring has-tip" style="--p:${p.confidence}"` +
    `${tip("Согласованность слоёв", g("misc", "consistency"))}>` +
    `<span>${p.confidence}</span></div>
     <div class="gauge-cap">согласованность<br>слоёв данных</div>`;
  el.appendChild(gauge);

  // Полоска «высокая согласованность — данные подтверждают друг друга»
  // убрана по решению владельца: кружок с числом говорит это же сам.
  // Чипы осей убраны раньше: сильные черты уже показаны блоком
  // «Что у тебя сильнее всего» ниже.

  // Солнечная система справа: анимация планет живёт только на двух местах —
  // страница регистрации (гость) и вкладка «Профиль» после регистрации.
  // Тот же блок, что в гостевом герое (guestSolarHtml в account.js).
  const solar = document.createElement("div");
  solar.className = "heroSolar";
  solar.setAttribute("aria-hidden", "true");
  solar.innerHTML = window.guestSolarHtml ? window.guestSolarHtml() : "";
  el.appendChild(solar);
  return el;
}

// Простые слова вместо цифр. Для каждой оси три уровня: слабее / умеренно / сильно.
// Человек должен прочитать фразу и понять про себя, а не разбирать шкалу.
const AXIS_PLAIN = {
  structure: ["рамки душат, работаю по-своему", "план нужен, но не клетка",
              "порядок и понятные правила очень помогают"],
  analysis: ["хватает общего вида", "копаю, когда интересно",
             "не успокоюсь, пока не пойму устройство"],
  creativity: ["готовое решение лучше нового", "и своё придумаю, и чужое возьму",
               "живу образами и обходными путями"],
  communication: ["общение расходует, нужна тишина", "люди нормальны, но не заряд",
                  "разговор заряжает"],
  leadership: ["мне комфортнее, когда не ядро", "веду, когда надо",
               "беру ответственность на себя"],
  empathy: ["свои чувства ближе чужих", "замечаю настроение, если заняюсь",
            "читаю людей на ходу"],
  risk: ["сначала разберусь, потом пойду", "решаюсь, когда взвешу",
         "решаюсь быстро, неопределённость не пугает"],
  detail: ["суть важнее мелочей", "ошибки ловлю, если проверю",
           "вижу нестыковки раньше других"],
  autonomy: ["легче в связке с другими", "сам, но с опорой",
             "микроменеджмент убивает"],
  learning: ["нужно время и повторение", "осваиваюсь в своём ритме",
             "схватываю на лету"],
  stability: ["работаю волнами", "ровность зависит от дня",
              "стабильно каждый день"],
  physical: ["голова важнее рук", "иногда нужен осязаемый результат",
             "нужно движение и вещественный итог"],
};

// Уровень черты — ранговый, а не абсолютный: у человека без тестов все оси
// лежат в узком диапазоне (68–76), и абсолютный порог дал бы «в меру» на
// каждой черте — такая шкала ничего не объясняет. Поэтому «сильно»/«слабее»
// означают место черты среди черт этого же человека.
const LEVEL_WORDS = ["слабее", "в меру", "сильно"];
const levelWord = (lvl) => LEVEL_WORDS[lvl];

function axesBase(axes) {
  if (!axes || !axes.length) return 50;
  return axes.reduce((s, a) => s + a.mean, 0) / axes.length;
}

function plainOf(a, lvl) {
  const list = AXIS_PLAIN[a.axis];
  return list ? list[lvl] : "";
}

// Строка одной черты: имя — слово — фраза. Цифры и слои только под стрелкой.
function traitRow(a, lvl, base) {
  const row = document.createElement("div");
  row.className = "trait";
  const head = document.createElement("div");
  head.className = "traitHead";
  head.innerHTML =
    `<b>${esc(a.label)}</b> <span class="traitWord">${levelWord(lvl)}</span>` +
    `<span class="traitPlain">${esc(plainOf(a, lvl))}</span>`;
  row.appendChild(head);

  const bar = document.createElement("div");
  bar.className = "bar" + (lvl === 0 ? " low" : "");
  bar.innerHTML = `<i style="width:${a.mean}%"></i>`;
  row.appendChild(bar);

  const det = document.createElement("details");
  det.className = "traitWhy";
  det.innerHTML =
    `<summary>откуда это</summary>` +
    `<div class="traitNum">${esc(a.label)} — <b>${a.mean}</b> из 100. Среднее по твоим чертам ${Math.round(base)}, ` +
    `то есть это ${lvl === 2 ? "выше" : lvl === 0 ? "ниже" : "на уровне"} твоей обычной меры. ` +
    `Слои данных согласуются на ${a.agreement}%. Число показывает, насколько качество выражено: ` +
    `чем выше, тем чаще оно работает.</div>` +
    `<div class="chips">${a.sources.map((s) => {
      const grp = LAYER_GROUP[s.layer] || s.layer;
      const off = Math.abs(s.value - a.mean) > 22;
      return `<span class="chip${off ? " dis" : ""}">${esc(grp)} <b>${s.value}</b></span>`;
    }).join("")}</div>` +
    `<div class="muted">${esc(g("axes", a.axis) || "")}</div>`;
  row.appendChild(det);
  return row;
}

function traitLine(a, lvl, base) {
  const line = document.createElement("div");
  line.className = "traitHead";
  line.style.padding = "5px 0";
  line.innerHTML = `<b>${esc(a.label)}</b> <span class="traitWord">${levelWord(lvl)}</span>` +
    `<span class="traitPlain">${esc(plainOf(a, lvl))} (${a.mean} из 100)</span>`;
  return line;
}

function renderTraits(axes, title) {
  const el = card(title, null);
  if (!axes.length) {
    el.innerHTML += '<div class="empty">Черты ещё не посчитаны.</div>';
    return el;
  }
  const base = axesBase(axes);
  const sorted = [...axes].sort((a, b) => b.mean - a.mean);
  const n = sorted.length;
  const strong = sorted.slice(0, Math.min(3, Math.ceil(n / 2)));
  const weak = n > 6 ? sorted.slice(-3).reverse() : [];
  const middle = sorted.slice(strong.length, n - weak.length);

  const lead = document.createElement("div");
  lead.className = "note";
  lead.style.margin = "0 0 10px";
  lead.textContent = "Сравнивается не с чужой нормой, а с тобой самим: "
    + "что у тебя выражено сильнее обычного, что слабее. Цифры — под стрелкой.";
  el.appendChild(lead);

  if (strong.length) {
    const cap1 = document.createElement("h4");
    cap1.className = "traitCap";
    cap1.textContent = "Что у тебя сильнее всего";
    el.appendChild(cap1);
    for (const a of strong) el.appendChild(traitRow(a, 2, base));
  }

  if (weak.length) {
    const cap2 = document.createElement("h4");
    cap2.className = "traitCap";
    cap2.textContent = "Что выражено слабее";
    el.appendChild(cap2);
    for (const a of weak) el.appendChild(traitRow(a, 0, base));
  }

  if (middle.length) {
    const det = document.createElement("details");
    det.className = "traitWhy";
    const s = document.createElement("summary");
    s.textContent = `Ещё ${middle.length} черт в обычной для тебя мере`;
    det.appendChild(s);
    for (const a of middle) det.appendChild(traitLine(a, 1, base));
    el.appendChild(det);
  }
  return el;
}

const MATRIX_KEYS = [
  ["day", "Визитка · день"], ["month", "Визитка · месяц"], ["year", "Род · год"],
  ["karma", "Карма"], ["center", "Центр"], ["comfort", "Комфорт"],
  ["career", "Занятость"], ["money", "Деньги"],
  ["father_male", "Род · отец (м)"], ["mother_male", "Род · мать (м)"],
  ["father_female", "Род · отец (ж)"], ["mother_female", "Род · мать (ж)"],
];

function mcell(label, a, pointKey) {
  const point = g("matrix", pointKey);
  const arc = g("arcana", String(a.value));
  return `<div class="mcell">
    <div class="k has-tip"${tip(label, point)}>${esc(label)}</div>
    <div class="v has-tip"${tip(`${a.value} ${a.name}`, arc)}>${a.value} <em>${esc(a.name)}</em></div>
    <div class="m">${esc(a.meaning)}</div>
  </div>`;
}

function renderMatrix(matrix, rd) {
  const el = card("Матрица судьбы", "12 чисел");

  // Сразу вывод: на какие точки смотреть и чем они нужны. Сетка чисел без
  // него читается как шифр. Предисловие «что это и зачем» убрано по решению
  // владельца — оно повторяло то же, только длиннее.
  const about = document.createElement("div");
  about.className = "blockAbout";
  about.innerHTML =
    "Смотри на <b>центр</b> (главный способ " +
    "действовать), <b>комфорт</b> (где тебе легче) и <b>занятость</b> (что " +
    "приносит дело); остальные точки — оттенки. Числа считаются только по " +
    "дате, поэтому у людей с одной датой они одинаковые: это не тест и не " +
    "диагноз.";
  el.appendChild(about);

  // Вывод приходит с сервера (core/readings.py) — тот же текст печатается
  // в выгрузке, поэтому здесь его не пересказываем своими словами.
  if (rd) {
    const read = document.createElement("div");
    read.className = "blockRead";
    read.innerHTML = "<b>Вывод.</b> " + esc(rd);
    el.appendChild(read);
  }

  const grid = document.createElement("div");
  grid.className = "matrix-grid";
  const L = matrix.labels;
  let html = "";
  for (const [k, label] of MATRIX_KEYS) {
    if (L[k]) html += mcell(label, L[k], k);
  }
  L.talents.forEach((t, i) => { html += mcell("Талант " + (i + 1), t, "talents"); });
  grid.innerHTML = html;
  el.appendChild(grid);

  // Способ счёта и честная оговорка — под стрелкой. На основном экране они
  // мешают, но убирать нельзя: без них метод выглядит научным.
  const det = document.createElement("details");
  det.className = "blockDetails";
  const sum = document.createElement("summary");
  sum.textContent = "Как считаются числа и насколько это серьёзно";
  det.appendChild(sum);
  const body = document.createElement("div");
  body.className = "blockDetailsBody";
  body.innerHTML =
    "<p>Числа считаются по дате рождения; имена арканов — только для чтения.</p>" +
    `<p><span class="has-tip"${tip("Метод не научен", g("misc", "matrix"))}>` +
    "Метод не научен</span>, но воспроизводим: та же дата даёт ту же матрицу.</p>";
  det.appendChild(body);
  el.appendChild(det);
  return el;
}

const SKY_KEYS = [["sun", "Солнце"], ["moon", "Луна"], ["asc", "Асцендент"], ["mc", "MC"]];

function renderSky(p) {
  const el = card("Небо", "счёт по формулам");
  const rd = p.readings && p.readings.sky;

  // Вывод сверху — до таблицы: человек сначала читает, что это значит для
  // него, и только потом смотрит градусы. Текст серверный (core/readings.py)
  // — тот же, что в выгрузке.
  if (rd) {
    const read = document.createElement("div");
    read.className = "blockRead";
    read.textContent = rd;
    el.appendChild(read);
  }

  const grid = document.createElement("div");
  grid.className = "sky-grid";
  grid.innerHTML = SKY_KEYS.map(([k, label]) => {
    const s = p.sky[k];
    const z = g("zodiac", s.sign);
    return `<div class="sky-cell">
      <div class="k has-tip"${tip(label, g("sky", k))}>${label}</div>
      <div class="sign has-tip"${tip(s.sign, z && z.full)}>${esc(s.sign)}</div>
      <div class="deg">${s.degree}°</div>
    </div>`;
  }).join("");
  el.appendChild(grid);

  // Время рождения не указано: небо посчитано на 14:00, и об этом надо
  // сказать прямо, иначе расчётный асцендент примут за настоящий.
  if (!p.birth.time) {
    const noTime = document.createElement("div");
    noTime.className = "note";
    noTime.style.marginTop = "10px";
    noTime.innerHTML =
      "<b>Время рождения не указано.</b> Небо посчитано на 14:00, поэтому " +
      "асцендент, MC и положение Луны приблизительные — смотрите таблицу " +
      "устойчивости ниже.";
    el.appendChild(noTime);
  }

  // Что это такое — под стрелкой: коротко и человеческим языком.
  const about = document.createElement("details");
  about.className = "blockDetails";
  const aboutSum = document.createElement("summary");
  aboutSum.textContent = "Что такое небо и зачем оно здесь";
  about.appendChild(aboutSum);
  const aboutBody = document.createElement("div");
  aboutBody.className = "blockDetailsBody";
  aboutBody.innerHTML =
    "<p>Небо — это положение Солнца, Луны и планет в тот момент, когда ты " +
    "родился: где каждое из них стояло на небе. Это не гороскоп на неделю, " +
    "а карта одного мгновения.</p>" +
    "<p><b>Солнце</b> отвечает за характер и то, к чему тянет, <b>Луна</b> — " +
    "за внутреннюю жизнь, <b>асцендент</b> — за первое впечатление, " +
    "<b>MC</b> (середина неба) — за внешнюю сторону и дело.</p>" +
    "<p>Положение считается по астрономическим формулам, поэтому у всех, " +
    "кто родился в тот же момент в том же городе, оно одинаковое.</p>";
  about.appendChild(aboutBody);
  el.appendChild(about);

  // Таблица устойчивости к времени рождения — тоже под стрелкой: она нужна
  // только когда человек сомневается в часе рождения.
  const sens = document.createElement("details");
  sens.className = "blockDetails";
  const sensSum = document.createElement("summary");
  sensSum.textContent = "Насколько это устойчиво к ошибке во времени рождения";
  sens.appendChild(sensSum);
  const sensBody = document.createElement("div");
  sensBody.className = "blockDetailsBody";
  const rows = Object.entries(p.sky_sensitivity).map(([k, v]) => {
    const z = g("zodiac", v.sign);
    return `<tr><td>${esc(k)}</td><td>` +
      `<span class="has-tip"${tip(v.sign, z && z.full)}>${v.degree}° ${esc(v.sign)}</span></td></tr>`;
  }).join("");
  const signs = new Set(Object.values(p.sky_sensitivity).map((v) => v.sign));
  const warn = signs.size > 1
    ? `<div class="note" style="margin-top:10px">` +
      `<span class="has-tip"${tip("Асцендент неустойчив", g("misc", "ascendant_sensitivity"))}>` +
      `<b>Асцендент неустойчив</b></span>: ошибка в час смещает его в другой знак. ` +
      `Выводы по асценденту читать как «или-или», а не как факт.</div>`
    : `<div class="note" style="margin-top:10px">Асцендент устойчив к ошибке ±1 час.</div>`;
  sensBody.innerHTML = `<div class="sens"><table>${rows}</table>${warn}</div>`;
  sens.appendChild(sensBody);
  el.appendChild(sens);
  return el;
}

function renderChinese(c) {
  const el = card("Китайский календарь", "дополнение");
  const box = document.createElement("div");
  box.className = "chinese";
  const an = g("animals", c.animal);
  const elm = g("elements", c.element);
  box.innerHTML =
    `<div class="pillar has-tip"${tip("Столп года", g("misc", "pillar"))}>${esc(c.pillar)}</div>
     <div class="chinese-info">
       <div class="big"><span class="has-tip"${tip(c.pillar_ru, g("misc", "stem"))}>${esc(c.pillar_ru)}</span>,
         <span class="has-tip"${tip(c.animal, an && an.full)}>${esc(c.animal)}</span></div>
       <div class="small">Год ${c.year} · Новый год по календарю ${esc(dayRu(c.new_year))}</div>
     </div>`;
  el.appendChild(box);

  // Краткое объяснение человеческим языком: что этот год вообще значит.
  const plain = document.createElement("div");
  plain.className = "chPlain";
  plain.innerHTML =
    `по китайскому календарю ты родился в год ` +
    `<b>${esc(c.animal)}</b>, стихия года — <b>${esc(c.element)}</b> ` +
    `(${esc(c.yin_yang)}-полярность). ` +
    (an && an.short ? `Животное года — это про поведение: <i>${esc(an.short)}</i> ` : "") +
    (elm && elm.short ? `А стихия — про стиль: <i>${esc(elm.short)}</i>` : "") +
    `<div class="muted" style="margin-top:6px">Это дополнительный слой: он не ` +
    `противоречит остальным данным, а добавляет оттенок. Совпадение с другими ` +
    `источниками — приятная деталь, а не доказательство.</div>`;
  el.appendChild(plain);

  // Технические подробности (иероглифы, ствол/ветвь) — под стрелку.
  const det = document.createElement("details");
  det.className = "chDetails";
  const ds = document.createElement("summary");
  ds.textContent = "Как это посчитано: ствол, ветвь, столп";
  det.appendChild(ds);
  const db = document.createElement("div");
  db.className = "chDetailsBody";
  db.innerHTML =
    `<p>Китайский календарь считает годы парами: <b>небесный ствол</b> ` +
    `(их 10, они дают стихию и полярность инь/ян) и <b>земная ветвь</b> ` +
    `(их 12, это те самые животные). Пара повторяется раз в 60 лет.</p>` +
    `<p>Твоя пара: ствол <b>${esc(c.stem)}</b> (${esc(c.pillar_ru)}) + ` +
    `ветвь <b>${esc(c.branch)}</b> (${esc(c.animal)}) = столп ` +
    `<b>${esc(c.pillar)}</b>.</p>` +
    `<p class="muted">Год по этому календарю начинается не 1 января, а в день ` +
    `первого новолуния между 21 января и 21 февраля — в ${c.year} году это ` +
    `${esc(c.new_year)}. Дата рождения позже этого дня, поэтому год взят ${c.year}.</p>`;
  det.appendChild(db);
  el.appendChild(det);
  return el;
}

function renderName(n, rd) {
  const el = card("Тайна имени", n.letter_count + " букв");
  const top = document.createElement("div");
  top.className = "name-top";

  const et = document.createElement("div");
  et.className = "name-etym";
  et.innerHTML = `<div class="orig">${esc(n.etymology.origin)}</div>
                  <div class="mean">${esc(n.etymology.meaning)}</div>`;

  const nums = document.createElement("div");
  nums.className = "nums";
  const nn = (k) => g("name_numbers", String(n.stats[k]));
  nums.innerHTML =
    `<div class="num has-tip"${tip("Число имени", nn("total_r"))}>
       <div class="k">Имя</div><div class="v">${n.stats.total_r}</div></div>
     <div class="num has-tip"${tip("Число души", nn("soul_r"))}>
       <div class="k">Душа</div><div class="v">${n.stats.soul_r}</div></div>
     <div class="num has-tip"${tip("Число личности", nn("personality_r"))}>
       <div class="k">Личность</div><div class="v">${n.stats.personality_r}</div></div>`;

  top.append(et, nums);
  el.appendChild(top);

  // Вывод по имени: что оно значит и что говорит его число. Тот же текст
  // печатается в выгрузке (core/readings.py), поэтому не пересказываем.
  if (rd) {
    const read = document.createElement("div");
    read.className = "blockRead";
    read.textContent = rd;
    el.appendChild(read);
  }

  const letters = document.createElement("div");
  letters.className = "letters";
  letters.innerHTML = n.meanings.map((l) =>
    `<div class="letter">
       <div class="ch">${esc(l.letter.toUpperCase())} <span class="val">= ${l.value}</span></div>
       <div class="mn">${esc(l.meaning)}</div>
     </div>`).join("");
  el.appendChild(letters);
  return el;
}

const PLANET_RU = {
  sun: "Солнце", moon: "Луна", mercury: "Меркурий", venus: "Венера",
  mars: "Марс", jupiter: "Юпитер", saturn: "Сатурн", uranus: "Уран",
  neptune: "Нептун", pluto: "Плутон",
};

const localIso = (d = new Date()) =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}` +
  `-${String(d.getDate()).padStart(2, "0")}`;

const dayRu = (iso) => {
  const d = new Date(iso + "T12:00:00");
  if (isNaN(d)) return iso;
  return d.toLocaleDateString("ru-RU", { day: "numeric", month: "long", year: "numeric" });
};

// Daily forecast is computed on the server from real ephemerides, so it loads
// on its own after the rest of the profile is already on screen.
function renderForecast() {
  const el = card("", null);
  el.classList.add("fcCard");
  const h = document.createElement("h3");
  const title = document.createElement("span");
  title.id = "fcTitle";
  title.textContent = "Прогноз";
  h.appendChild(title);
  const tag = document.createElement("span");
  tag.className = "tag";
  tag.id = "fcDateTag";
  tag.textContent = "сегодня";
  h.appendChild(tag);
  el.appendChild(h);

  const bar = document.createElement("div");
  bar.className = "fcBar";
  bar.innerHTML =
    `<span class="note">дата</span><input type="date" id="fcDate">` +
    `<button id="fcToday" class="ghost">сегодня</button>` +
    `<span class="note" id="fcStatus"></span>`;
  el.appendChild(bar);

  const body = document.createElement("div");
  body.id = "fcBody";
  body.className = "fcBody";
  body.innerHTML = '<span class="note">считается…</span>';
  el.appendChild(body);

  el.querySelector("#fcToday").addEventListener("click", () => {
    el.querySelector("#fcDate").value = localIso();
    loadForecast();
  });
  el.querySelector("#fcDate").addEventListener("change", loadForecast);
  el.querySelector("#fcDate").value = localIso();
  return el;
}

async function loadForecast() {
  const box = document.getElementById("fcBody");
  const status = document.getElementById("fcStatus");
  if (!box || !state.profileId) return;
  const iso = (document.getElementById("fcDate") || {}).value || localIso();
  box.innerHTML = '<span class="note">считается…</span>';
  if (status) status.textContent = "";
  try {
    const f = await api.get(`/api/profiles/${state.profileId}/forecast?date=${iso}`);
    paintForecast(box, f);
  } catch (e) {
    box.innerHTML = "";
    const err = document.createElement("div");
    err.className = "note";
    err.textContent = "Прогноз не рассчитался: " + e.message;
    box.appendChild(err);
  }
}

function paintForecast(box, f) {
  const t = document.getElementById("fcTitle");
  if (t) t.textContent = f.person ? `Прогноз · ${f.person}` : "Прогноз";
  const tg = document.getElementById("fcDateTag");
  if (tg) tg.textContent = f.date === localIso() ? "сегодня" : dayRu(f.date);

  box.innerHTML = "";

  // --- простая версия: что делать сегодня, без астрологического жаргона ---
  if (f.simple) {
    const s = f.simple;
    const lead = document.createElement("p");
    lead.className = "fcHead";
    lead.textContent = s.lead;
    box.appendChild(lead);

    const lists = document.createElement("div");
    lists.className = "fcSimple";
    if (s.easy && s.easy.length) {
      lists.innerHTML += `<div class="fcDo"><b>Легко сегодня:</b> ` +
        s.easy.map((x) => esc(x)).join(", ") + `.</div>`;
    }
    if (s.avoid && s.avoid.length) {
      lists.innerHTML += `<div class="fcNo"><b>Лучше отложить:</b> ` +
        s.avoid.map((x) => esc(x)).join(", ") + `.</div>`;
    }
    if (s.phase) {
      lists.innerHTML += `<div class="muted">${esc(s.phase)}</div>`;
    }
    if (s.retro) {
      lists.innerHTML += `<div class="muted">${esc(s.retro)}</div>`;
    }
    box.appendChild(lists);
  }

  // --- персональное: то, что верно только для этого человека ---
  const pers = f.personal || [];
  if (pers.length) {
    const pb = document.createElement("div");
    pb.className = "fcPersonal";
    pb.innerHTML = `<div class="fcPersonalHead">Тебе лично</div>` +
      pers.map((x) => `<div class="fcPersonalLine">${esc(x)}</div>`).join("");
    box.appendChild(pb);
  }

  // --- подробности: понятная расшифровка, а не сырые транзиты ---
  const det = document.createElement("details");
  det.className = "fcDisc";
  const ds = document.createElement("summary");
  ds.textContent = "почему так: разбор дня";
  det.appendChild(ds);

  const body = document.createElement("div");
  body.style.marginTop = "8px";

  const blocks = f.explain || [];
  for (const bl of blocks) {
    const sec = document.createElement("div");
    sec.className = "fcExplBlock";
    sec.innerHTML = `<div class="fcExplTitle">${esc(bl.title)}</div>` +
      `<p>${esc(bl.text)}</p>`;
    body.appendChild(sec);
  }

  // Сырые транзиты — самым мелким шрифтом, для тех, кто хочет проверить расчёт.
  const tr = f.transits || [];
  if (tr.length) {
    const raw = document.createElement("details");
    raw.className = "fcRaw";
    const rs = document.createElement("summary");
    rs.textContent = "точные астрономические формулировки";
    raw.appendChild(rs);
    const ul = document.createElement("ul");
    ul.className = "fcTransits";
    for (const line of tr) {
      const li = document.createElement("li");
      li.textContent = line;
      ul.appendChild(li);
    }
    raw.appendChild(ul);
    body.appendChild(raw);
  }

  det.appendChild(body);
  box.appendChild(det);
}

function renderProfile(p, container, guest) {
  const c = container || $("#view-profile");
  c.innerHTML = "";
  const axes = (p.traits && p.traits.axes) || (p.traits_base && p.traits_base.axes) || [];
  // Порядок: сначала вывод и черты (простыми словами), потом все слои данных —
  // матрица, небо, прогноз, календарь, имя. Их не прячем: расшифровки
  // читаются нормально, а подробности по каждой цифре — под стрелкой.
  const parts = [
    renderHero(p),
    renderTraits(axes, p.tests && Object.keys(p.tests).length ? "Сводка черт · с тестами" : "Сводка черт · без тестов"),
    renderMatrix(p.matrix, p.readings && p.readings.matrix),
    renderSky(p),
    renderForecast(),
    renderChinese(p.chinese),
    renderName(p.name, p.readings && p.readings.name),
  ];
  // Приглашение в семью — самой первой карточкой: ребёнку не нужна
  // отдельная вкладка «Семья», он сразу видит приглашение в профиле
  // и принимает его одной кнопкой.
  const invBar = renderFamilyInviteBar();
  if (invBar) parts.unshift(invBar);
  // У гостя анкета ещё не сохранена: удалять нечего, а кнопки «удалить»
  // на предпросмотре только пугали бы.
  if (!guest) parts.push(renderDanger());
  c.append(...parts);
  loadForecast();
}

// ------------------------------------------------------------- удаление
//
// Раньше анкета удалялась только на вкладке «Люди», которую убрали. Блок
// живёт внизу «Профиля»: человек видит результат и здесь же может им
// распорядиться. Удаление анкеты и удаление аккаунта — разные действия,
// поэтому и кнопки разные, и подтверждение у аккаунта двойное.

function renderDanger() {
  const sec = document.createElement("section");
  sec.className = "card dangerZone";
  // Оставлены только выгрузка и удаление аккаунта: Excel и «перенос» были
  // служебными, а удаление анкеты дублировало удаление аккаунта и пугало.
  sec.innerHTML = `
    <h3>Данные и выгрузка</h3>
    <p class="note">Скачайте полный разбор — тот же текст, что на экране,
       только его можно распечатать или показать родителям. Откроется
       страницей, которая печатается через Ctrl+P. Удаление аккаунта
       убирает все анкеты сразу и гасит вход на всех устройствах.</p>
    <div class="exportBtns">
      <button type="button" class="ghost" id="expFull">Скачать полный разбор</button>
    </div>
    <div class="dangerBtns">
      <button type="button" class="danger" id="delAccountBtn">Удалить аккаунт</button>
    </div>`;

  const ed = sec.querySelector("#expFull");
  if (ed) {
    ed.onclick = () => {
      if (state.profileId) {
        download(`/api/profiles/${state.profileId}/export?fmt=full`);
      }
    };
  }

  const da = sec.querySelector("#delAccountBtn");
  if (da) {
    // В локальном режиме аккаунта нет — кнопка не нужна.
    if (!auth.multiuser || !auth.user) {
      da.hidden = true;
    } else {
      da.onclick = async () => {
        // Два окна подряд убираем: вместо них одно с вводом слова. Двойное
        // «да» человек ставит на автомате, набранное слово — нет.
        const ok = await askConfirm({
          title: "Удалить аккаунт?",
          text: "Аккаунт, все анкеты, тесты и расчёты будут стёрты. "
              + "Вход на всех устройствах закроется. Восстановить нельзя.",
          ok: "Удалить аккаунт",
          word: "УДАЛИТЬ",
          danger: true,
        });
        if (!ok) return;
        try {
          await api.del("/api/auth/account");
        } catch (e) {
          notify("Не вышло: " + e.message, true);
          return;
        }
        localStorage.removeItem("careerlab.profile");
        location.reload();
      };
    }
  }
  return sec;
}

// ------------------------------------------------------------- portrait

// Разделы портрета приходят с сервера по 11 штук на 7700 знаков — сплошным
// столбцом это читается как стена текста. Поэтому они группируются в четыре
// смысловых блока, а показывается только один. Ключ группы приходит с сервера
// (s.group): названия разделов меняются по полу и возрасту, ключ — нет.
const PT_GROUPS = [
  {
    id: "self", label: "Кто ты",
    hint: "Сильные стороны, как работаешь, решаешь и учишься",
  },
  {
    id: "energy", label: "Энергия и люди",
    hint: "Что заряжает, что выматывает, с кем легко работать",
  },
  {
    id: "career", label: "Тесты и направления",
    hint: "Что показали тесты, темп и сила, куда смотреть и где будет тяжело",
  },
];
// Группы — только про человека. Группа «Откуда данные» (method) убрана по
// решению владельца: это про метод, а не про человека. Что в ней было —
// подробности по слоям и разбор расхождений — перенесено в конец портрета,
// под стрелку «Откуда это» (см. renderPortrait и renderPortraitDetails).

// Контейнер «Темп и сила» создаётся в группе «Тесты и направления», а данные
// лежат здесь: перерисовка портрета не должна терять уже загруженную таблицу
// и не должна оставлять «Строю таблицу…» навсегда.
// Кэш портрета и типологии живёт на время сессии: переключение вкладок не
// показывает заново «Считаю…». Ключ включает saved_at анкеты — после
// сохранения тестов он меняется сам.
let portraitCache = { key: "", data: null };
let typologyCache = { key: "", data: null };
let typologyLoading = "";

// Тот же кэш в localStorage: при F5 вкладка рисуется мгновенно из последнего
// снимка, а свежий ответ сверяется в фоне. Ключ внутри значения включает
// saved_at — устаревший снимок просто не совпадёт с текущим ключом.
const PERSIST_KEYS = {
  portrait: "careerlab.portraitCache",
  typology: "careerlab.typologyCache",
};

function cacheLoad(store) {
  try {
    const raw = localStorage.getItem(PERSIST_KEYS[store]);
    if (!raw) return null;
    const v = JSON.parse(raw);
    return v && typeof v.key === "string" ? v : null;
  } catch (_) { return null; }
}

function cacheSave(store, key, data) {
  try {
    localStorage.setItem(PERSIST_KEYS[store], JSON.stringify({ key, data }));
  } catch (_) { /* переполнение квоты — кэш можно потерять без вреда */ }
}

// Сбросить кэш портрета/типологии (после сохранения тестов, смены анкеты).
function invalidatePortraitCache() {
  portraitCache = { key: "", data: null };
  typologyCache = { key: "", data: null };
  typologyLoading = "";
  // Снимки в localStorage тоже убираем: после сохранения тестов они
  // устарели, а место занимают.
  try {
    localStorage.removeItem(PERSIST_KEYS.portrait);
    localStorage.removeItem(PERSIST_KEYS.typology);
  } catch (_) {}
}

// Высота шапки: прилипающая навигация портрета должна вставать под неё,
// а не уезжать под шапку. На телефоне шапка переносится и выше, поэтому
// значение берётся из DOM, а не зашито в CSS числом.
function syncTopbarHeight() {
  const bar = document.querySelector(".topbar");
  if (!bar) return;
  document.documentElement.style.setProperty("--topbar-h", bar.offsetHeight + "px");
}

function renderPortrait(pt) {
  const c = $("#portraitBody");
  c.innerHTML = "";

  // --- hero: одна главная мысль + из чего сложен профиль ---
  const head = card("", null);
  head.classList.add("hero", "ptHero");
  const h = document.createElement("div");
  h.className = "portraitHead";
  h.textContent = pt.headline;
  head.appendChild(h);

  const meta = document.createElement("div");
  meta.className = "ptMeta";
  const conf = pt.confidence || 0;
  // Пороги те же, что в core: 70 — слои близки, 50 — заметный разброс.
  // Слово, а не число: правило проекта — сначала вывод словами, цифры по
  // запросу. Число согласованности осталось в «Как это посчитано».
  // Метки режима («без тестов / с тестами») здесь больше нет: текст
  // портрета всегда по дате рождения, а что добавили тесты — показывает
  // блок «Что сказали тесты» ниже.
  const confWord = conf >= 70 ? "согласны"
    : conf >= 50 ? "есть расхождения" : "спорят";
  meta.innerHTML =
    `<span class="ptMetaItem" title="Насколько разные источники дают близкие значения">` +
    `источники <b>${confWord}</b></span>`;
  head.appendChild(meta);

  // Короткая честная строка рядом с главным выводом: полный дисклеймер
  // живёт в самом конце портрета, но до него доходит не каждый, а про
  // природу слоёв человек должен знать с самого начала.
  const honest = document.createElement("div");
  honest.className = "ptHonest";
  honest.textContent =
    "Каждый источник описывает тебя по-своему: тесты — через твои ответы, " +
    "дата и имя — через то, что было до них. " +
    "Смотри на собственный отклик; как всё посчитано — в «Откуда это» в конце.";
  head.appendChild(honest);
  c.appendChild(head);

  // «Темп и сила» живёт только в «Тестах и направлениях»: тот же блок под
  // заголовком портрета был дублем и сбивал с толку — «зачем два раза?».
  // Группа строит свою карточку и сама зовёт loadTypology (ответ кэшируется).

  // --- сводка: 2 коротких абзаца, чтобы понять суть без прокрутки ---
  if (pt.summary && pt.summary.length) {
    const sum = document.createElement("section");
    sum.className = "card ptSummary";
    const sp = document.createElement("div");
    sp.className = "portraitSummary";
    sp.innerHTML = pt.summary.map((x) => `<p>${x}</p>`).join("");
    sum.appendChild(sp);
    c.appendChild(sum);
  }

  // --- сравнение «без тестов / с тестами»: обе стороны сразу ---
  // Заменило переключатель режима и блок «что изменили тесты»: человек
  // видит базовый профиль и профиль с тестами рядом, а не по очереди.
  if (pt.compare) {
    const cmp = renderPortraitCompare(pt.compare);
    if (cmp) c.appendChild(cmp);
  }

  // --- навигация по группам убрана по решению владельца ---
  // Кнопки «Кто ты / Энергия и люди / Тесты и направления» только занимали
  // место: поток и так идёт сверху вниз, а заголовки групп остаются внутри
  // него. Портрет — один поток на всех экранах, без якорей и подсветки.
  const byGroup = {};
  for (const s of pt.sections) {
    const gk = s.group || "self";
    (byGroup[gk] || (byGroup[gk] = [])).push(s);
  }

  // Ключ типологии: данные от прошлой анкеты не должны попасть в новую.
  const typKey = `${state.profileId}:${(state.profile && state.profile.saved_at) || ""}`;

  // Группа «Тесты и направления» (career) остаётся всегда: в ней живёт
  // «Темп и сила» (typologyBox), даже если разделов тестов ещё нет.
  const groups = PT_GROUPS.filter((g) =>
    g.id === "self" || g.id === "career" || (byGroup[g.id] || []).length);

  const stream = document.createElement("div");
  stream.className = "ptStream";

  groups.forEach((grp) => {
    const sec = document.createElement("section");
    sec.className = "ptGrp";
    sec.id = "ptGrp-" + grp.id;

    // Подпись группы: тонкий надзаголовок с линией.
    const cap = document.createElement("h4");
    cap.className = "ptGroupHead";
    cap.textContent = grp.label;
    sec.appendChild(cap);

    (byGroup[grp.id] || []).forEach((s) => sec.appendChild(renderPortraitSection(s)));

    // «Темп и сила» — карьерный блок, поэтому живёт в «Тестах и направлениях».
    if (grp.id === "career") {
      const box = document.createElement("section");
      box.className = "card ptSection";
      box.id = "typologyBox";
      sec.appendChild(box);
      if (typologyCache.key === typKey && typologyCache.data) {
        renderTypology(typologyCache.data);
      } else {
        box.innerHTML = '<div class="empty">Строю таблицу темпа и силы…</div>';
        loadTypology();
      }
    }

    // «Что попробовать» — в конце «Кто ты»: описание уже сказано выше.
    if (grp.id === "self" && pt.actions && pt.actions.length) {
      sec.appendChild(renderPortraitActions(pt.actions));
    }

    stream.appendChild(sec);
  });
  c.appendChild(stream);

  // --- «Откуда это» и дисклеймер: в самом конце ---
  // Группы «Откуда данные» больше нет: это про метод, а не про человека.
  // Что в ней было — подробности по слоям и разбор расхождений — лежит
  // здесь, под стрелкой. Дисклеймер стоит под ней и виден сразу.
  const method = document.createElement("section");
  method.className = "ptMethod";
  method.id = "ptGrp-method";
  const details = renderPortraitDetails(pt.details || [], byGroup["method"] || []);
  if (details) method.appendChild(details);
  if (pt.disclaimer) {
    const dis = document.createElement("div");
    dis.className = "disclaimer";
    dis.textContent = pt.disclaimer;
    method.appendChild(dis);
  }
  if (method.childNodes.length) c.appendChild(method);

  // --- выгрузка документа: кнопка внизу, там, где человек дочитал ---
  // Вкладка «Профиль» умеет то же самое, но там она спрятана в блоке
  // «Данные и выгрузка» вместе с удалением аккаунта. Тот, кто дочитал
  // портрет до конца, хочет забрать его с собой — и ищет кнопку здесь.
  if (state.profileId) {
    const exp = document.createElement("section");
    exp.className = "card ptExport";
    const note = document.createElement("p");
    note.className = "muted";
    note.textContent = "Портрет на одной странице — короткая версия: "
      + "сильные стороны, шкалы тестов и оси; откроется страницей, которая "
      + "печатается на одном листе A4 (Ctrl+P). Полный разбор — тот же "
      + "текст, что выше, с разбором каждого раздела, тоже страницей для "
      + "печати. Результаты тестов — отдельный файл с цифрами (оси и "
      + "шкалы), если они нужны специалисту.";
    exp.appendChild(note);
    // Короткий портрет идёт первым: его берут чаще, и он короче. Полный
    // разбор — рядом, но второй кнопкой, чтобы выбор был виден сразу.
    const brief = document.createElement("button");
    brief.type = "button";
    brief.className = "ghost";
    brief.id = "ptExpBrief";
    brief.textContent = "Скачать портрет (1 страница)";
    brief.onclick = () => download(
      `/api/profiles/${state.profileId}/export?fmt=brief`);
    exp.appendChild(brief);
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "ghost";
    btn.id = "ptExpFull";
    btn.textContent = "Скачать полный разбор";
    btn.onclick = () => download(
      `/api/profiles/${state.profileId}/export?fmt=full`);
    exp.appendChild(btn);
    // Цифры — отдельным файлом: короткий портрет и полный разбор — для
    // чтения, а оси и шкалы нужны тому, кто показывает разбор специалисту.
    const testsBtn = document.createElement("button");
    testsBtn.type = "button";
    testsBtn.className = "ghost";
    testsBtn.id = "ptExpTests";
    testsBtn.textContent = "Скачать результаты тестов";
    testsBtn.onclick = () => download(
      `/api/profiles/${state.profileId}/export?fmt=tests`);
    exp.appendChild(testsBtn);
    c.appendChild(exp);
  }
}

// «Что сказали тесты» — блок, заменивший таблицу «без тестов / с тестами».
// Владелец не понял таблицу с первого раза: 12 строк × 4 колонки, и числа
// приходилось сравнивать в голове. Новая раскладка (прототип согласован)
// отвечает на вопрос одной строкой: тесты подтвердили дату рождения или
// что-то сдвинули.
//
// Структура:
//   1. Заголовок — вывод: «Тесты подтвердили дату рождения» (все дельты
//      меньше порога) или «Тесты сдвинули N качеств». Порог COMPARE_MOVED
//      = 4 — тот же, что на сервере (core/portrait.py);
//   2. Три карточки «что добавили тесты» — тексты из строк смысла
//      compare.rows (directions, learning, tests_section); сервер не
//      трогаем, клиент уже получает эти строки в JSON;
//   3. Свёрнутый список качеств: топ-3 по силе, остальные по кнопке.
//      Строка: название + полоса (шкала 40–80 — реальный коридор оценок)
//      + слово («ярко» ≥ 65, «умеренно» 55–64, «слабо» < 55) + число.
//      У строк со сдвигом ≥ 4 — зелёная/оранжевая подсветка и метка
//      «54 → 63 · тесты подняли» вместо слова, плюс белая засечка на
//      полосе (значение по дате);
//   4. Подвал: какие тесты учтены + согласованность источников.
//
// Без тестов блок говорит об этом честно: заголовок «Тесты ещё не
// пройдены», а вместо списка — что добавит каждый тест.
function renderPortraitCompare(cmp) {
  const rows = (cmp && cmp.rows) || [];
  if (!rows.length) return null;
  const used = cmp.used || [];
  const missing = cmp.missing || [];
  const axes = rows.filter((r) => r.kind === "axis");
  const meaning = rows.filter((r) => r.kind !== "axis");
  const hasTests = used.length > 0;

  // Порог «тесты сдвинули»: тот же COMPARE_MOVED, что на сервере.
  const MOVED_AT = 4;

  // Полоса — не от 0, а от 40 до 80 (реальный коридор оценок): при 0–100
  // все 12 строк выглядели бы одинаково и ничего не сообщали. Значения
  // вне коридора показываются честно — полоса упирается в край.
  const SCALE_LO = 40;
  const SCALE_HI = 80;
  const pct = (v) => Math.max(0, Math.min(100,
    ((v - SCALE_LO) / (SCALE_HI - SCALE_LO)) * 100));

  // Слово вместо числа: «66» само по себе ничего не говорит, а слово
  // читается без шкалы. Пороги те же, что в согласованном прототипе.
  const wordOf = (v) => {
    if (v >= 65) return { w: "ярко", cls: "strong" };
    if (v >= 55) return { w: "умеренно", cls: "mid" };
    return { w: "слабо", cls: "low" };
  };

  // Множественное число «качество»: 1 качество, 2–4 качества, 5+ качеств.
  const qualWord = (n) => {
    const m10 = n % 10;
    const m100 = n % 100;
    if (m10 === 1 && m100 !== 11) return "качество";
    if (m10 >= 2 && m10 <= 4 && (m100 < 12 || m100 > 14)) return "качества";
    return "качеств";
  };

  const el = document.createElement("section");
  el.className = "card ptCompare";
  el.id = "ptCompare";

  const kicker = document.createElement("div");
  kicker.className = "ptCmpKicker";
  kicker.textContent = "Что сказали тесты";
  el.appendChild(kicker);

  const movedAxes = axes.filter((r) =>
    r.state !== "same" && r.state !== "no_test");

  const title = document.createElement("div");
  title.className = "ptCmpTitle";
  title.textContent = !hasTests
    ? "Тесты ещё не пройдены"
    : movedAxes.length
      ? `Тесты сдвинули ${movedAxes.length} ${qualWord(movedAxes.length)}`
      : "Тесты подтвердили дату рождения";
  el.appendChild(title);

  const sub = document.createElement("div");
  sub.className = "ptCmpSub";
  sub.textContent = !hasTests
    ? "Пройди тесты — и здесь появится, что они изменили в оценках и что " +
      "добавили сверх даты рождения."
    : movedAxes.length
      ? `Остальные ${axes.length - movedAxes.length} совпали с датой ` +
        "рождения — им можно верить."
      : "И добавили то, чего по дате не видно.";
  el.appendChild(sub);

  // --- карточки «что добавили тесты»
  // Тексты — из строк смысла compare.rows (сервер не трогаем):
  // directions → профессиональные интересы, learning → как ты учишься,
  // tests_section → что показали тесты. Строка согласованности ушла в
  // подвал: она про источники данных, а не про качество характера.
  const CARD_TITLES = {
    directions: "Профессиональные интересы",
    learning: "Как ты учишься",
    tests_section: "Что показали тесты",
  };
  const CARD_ICONS = {
    directions: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><circle cx="12" cy="12" r="6"/><circle cx="12" cy="12" r="2"/></svg>',
    learning: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M22 10v6M2 10l10-5 10 5-10 5z"/><path d="M6 12v5c3 3 9 3 12 0v-5"/></svg>',
    tests_section: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="5" r="3"/><line x1="12" y1="22" x2="12" y2="8"/><path d="M5 12H2a10 10 0 0 0 20 0h-3"/></svg>',
  };
  if (hasTests) {
    const cards = document.createElement("div");
    cards.className = "ptCmpCards";
    for (const key of ["directions", "learning", "tests_section"]) {
      const r = meaning.find((m) => m.key === key);
      if (!r || r.state !== "added") continue;
      const c = document.createElement("div");
      c.className = "ptCmpCard";
      c.innerHTML =
        `<div class="ptCmpCardIcon">${CARD_ICONS[key]}</div>` +
        `<div><div class="ptCmpCardTitle">${esc(CARD_TITLES[key])}</div>` +
        `<div class="ptCmpCardText">${esc(r.note || "")}</div></div>`;
      cards.appendChild(c);
    }
    if (cards.childNodes.length) el.appendChild(cards);
  } else if (missing.length) {
    // Без тестов сравнивать нечего: вместо списка — что добавит каждый
    // тест. Тот же список, что и ниже при частичных тестах.
    const miss = document.createElement("div");
    miss.className = "ptCompareMissing";
    miss.innerHTML = "<b>Что добавят тесты:</b><ul>" +
      missing.map((m) => `<li><b>${esc(m.title)}</b> — ${esc(m.gives)}</li>`).join("") +
      "</ul>";
    el.appendChild(miss);
    return el;
  }

  // --- список качеств: топ-3 по силе, остальные по кнопке
  // Список отвечает на вопрос «как ты выглядишь сейчас», поэтому сортировка
  // по силе оценки, а не по сдвигу: сдвиг подсвечен в самих строках.
  const sorted = axes.slice().sort((a, b) => (b.tests ?? 0) - (a.tests ?? 0));

  const divider = document.createElement("div");
  divider.className = "ptCmpDivider";
  divider.innerHTML = `<span>Твои ${axes.length} качеств</span>`;
  el.appendChild(divider);

  const list = document.createElement("div");
  list.className = "ptCmpList";
  const hiddenRows = [];
  sorted.forEach((r, i) => {
    const moved = r.state !== "same" && r.state !== "no_test";
    const up = (r.delta || 0) > 0;
    const w = wordOf(r.tests);
    // У сдвинутых строк слово заменяет метка сдвига: «54 → 63 · тесты
    // подняли» говорит и откуда, и куда, и кто виноват.
    const right = moved
      ? `<span class="ptCmpDelta ${up ? "up" : "down"}">${r.base} → ${r.tests}` +
        ` · тесты ${up ? "подняли" : "понизили"}</span>`
      : `<span class="ptCmpWord ${w.cls}">${w.w}</span>`;
    const row = document.createElement("div");
    row.className = "ptCmpRow" +
      (moved ? (up ? " up" : " down") : "") + (i >= 3 ? " ptCmpFold" : "");
    row.dataset.axis = r.key;
    row.innerHTML =
      `<span class="ptCmpName">${esc(r.label)}</span>` +
      `<span class="ptCmpBarWrap"><span class="ptCmpBar" ` +
      `title="По дате ${r.base} · с тестами ${r.tests} из 100">` +
      `<i class="ptCmpFill" style="width:${pct(r.tests).toFixed(1)}%"></i>` +
      // Белая засечка — значение по дате: видно, откуда тесты сдвинули.
      (moved ? `<i class="ptCmpTick" style="left:${pct(r.base).toFixed(1)}%"></i>` : "") +
      `</span></span>` + right +
      `<span class="ptCmpNum">${r.tests}</span>`;
    list.appendChild(row);
    if (i >= 3) hiddenRows.push(row);
  });
  el.appendChild(list);

  if (hiddenRows.length) {
    const more = document.createElement("button");
    more.type = "button";
    more.className = "ptCompareMore";
    more.textContent = `Показать все ${sorted.length} качеств`;
    more.onclick = () => {
      const open = more.dataset.open === "1";
      hiddenRows.forEach((row) => row.classList.toggle("ptCmpFold", open));
      more.dataset.open = open ? "" : "1";
      more.textContent = open
        ? `Показать все ${sorted.length} качеств` : "Свернуть";
    };
    el.appendChild(more);
  }

  // --- подвал: какие тесты учтены + согласованность источников
  const conf = meaning.find((m) => m.key === "confidence");
  const confVal = conf ? (conf.tests != null ? conf.tests : conf.base) : null;
  const foot = document.createElement("div");
  foot.className = "ptCmpFoot";
  let footText = `Из твоих тестов учтены: <b>${
    used.map((u) => esc(u.title)).join(", ")}</b>.`;
  if (confVal != null) {
    const confWord = confVal >= 70 ? "высокое согласие"
      : confVal >= 50 ? "в основном согласие" : "есть расхождения";
    footText += ` Согласованность источников: ${confVal} из 100 — ${confWord}.`;
  }
  foot.innerHTML = footText;
  el.appendChild(foot);

  // Часть тестов пройдена, часть нет — чего ещё не хватает.
  if (missing.length) {
    const miss = document.createElement("div");
    miss.className = "ptCompareMissing";
    miss.innerHTML = "<b>Чего ещё не хватает:</b><ul>" +
      missing.map((m) => `<li><b>${esc(m.title)}</b> — ${esc(m.gives)}</li>`).join("") +
      "</ul>";
    el.appendChild(miss);
  }

  return el;
}

// «Что попробовать»: 4–5 конкретных шагов по ведущим осям. Портрет
// описывает; блок действия превращает описание в маленький шаг.
// Слов про неделю в заголовке нет намеренно: список считается из анкеты,
// он не обновляется календарём — меняется вместе с анкетой и тестами.
function renderPortraitActions(actions) {
  const el = document.createElement("section");
  el.className = "card ptSection ptActions";
  const t = document.createElement("h4");
  t.className = "ptSectionTitle";
  t.textContent = "Что попробовать";
  el.appendChild(t);
  const lead = document.createElement("p");
  lead.className = "muted ptActionsLead";
  lead.textContent = "Шаги собраны из твоего профиля — по осям, которые сейчас " +
    "выделяются сильнее всего. Не обязательно всё сразу: выбери один пункт.";
  el.appendChild(lead);
  const ul = document.createElement("ul");
  actions.forEach((a) => {
    const li = document.createElement("li");
    li.textContent = a;
    ul.appendChild(li);
  });
  el.appendChild(ul);
  return el;
}

// Один раздел портрета: заголовок + абзацы/список. Подсветки «изменено
// тестами» здесь больше нет: сравнение живёт в таблице выше.
function renderPortraitSection(s) {
  const el = document.createElement("article");
  el.className = "ptSection";

  const t = document.createElement("h4");
  t.className = "ptSectionTitle";
  t.textContent = s.title;
  el.appendChild(t);

  const body = document.createElement("div");
  body.className = "psec";
  if (s.paragraphs && s.paragraphs.length) {
    // Сервер вставляет сюда <b> и <span class='ptScore'> намеренно,
    // поэтому текст берётся как есть: экранирование клиентски ломало
    // вёрстку. Пользовательские поля (имя, город) сервер экранирует сам.
    body.innerHTML += s.paragraphs.map((x) => `<p>${x}</p>`).join("");
  }
  if (s.bullets && s.bullets.length) {
    body.innerHTML += `<ul>${s.bullets.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>`;
  }
  el.appendChild(body);
  return el;
}

// Подробности «откуда это»: откуда взяты числа, знак, календарь и имя,
// где источники разошлись и как всё посчитано. Умышленно спойлер, а не
// раздел: это про метод, а не про человека, и нужно он не всем. Раньше это
// была отдельная группа «Откуда данные» — её убрали, содержимое перенесено
// сюда, в самый конец портрета.
// Один пункт «откуда это»: заголовок с кружком — тот же, что у разделов
// портрета, — и тело. Карточки здесь нет: блок и так спрятан под стрелку,
// а семь карточек подряд превращают его в ленту, и глаз за них не цепляется.
function ptDetailBlock(title, innerHtml) {
  const el = document.createElement("div");
  el.className = "ptDetail";
  const h = document.createElement("h5");
  h.className = "ptDetailTitle";
  h.textContent = title;
  el.appendChild(h);
  const b = document.createElement("div");
  b.className = "psec";
  b.innerHTML = innerHtml;
  el.appendChild(b);
  return el;
}

function renderPortraitDetails(details, sections) {
  if (!(details || []).length && !(sections || []).length) return null;
  const det = document.createElement("details");
  det.className = "portraitDetails";
  const sum = document.createElement("summary");
  sum.textContent = "Откуда это: дата рождения, знак, календарь и имя";
  det.appendChild(sum);
  // Пункты приходят парой «заголовок + текст» (core/portrait.py): заголовок
  // больше не спрятан первым <b> внутри строки.
  (details || []).forEach((d) => {
    det.appendChild(ptDetailBlock(d.title || "", d.text || ""));
  });
  // Разбор расхождений и способ счёта — те же разделы, что раньше были
  // группой «Откуда данные»: текст серверный, здесь его не пересказываем.
  (sections || []).forEach((s) => {
    const inner = (s.paragraphs || []).map((x) => `<p>${x}</p>`).join("") +
      ((s.bullets || []).length
        ? `<ul>${s.bullets.map((x) => `<li>${x}</li>`).join("")}</ul>` : "");
    det.appendChild(ptDetailBlock(s.title || "", inner));
  });
  return det;
}

async function loadPortrait() {
  if (!state.profileId) return;
  // Переключателя режима у портрета больше нет: один ответ несёт и текст
  // по дате рождения, и таблицу сравнения «без тестов / с тестами».
  const key = `${state.profileId}:${(state.profile && state.profile.saved_at) || ""}`;
  const body = $("#portraitBody");
  const memCached = portraitCache.key === key ? portraitCache.data : null;
  // Уже отрисованный портрет (in-memory кэш) не мигает «Считаю…» при
  // возврате на вкладку: свежий ответ сверяем в фоне и перерисовываем
  // только если он изменился (например, после тестов).
  if (memCached) {
    try {
      const pt = await api.get(`/api/profiles/${state.profileId}/portrait`);
      if (JSON.stringify(memCached) !== JSON.stringify(pt)) {
        portraitCache = { key, data: pt };
        cacheSave("portrait", key, pt);
        renderPortrait(pt);
      }
    } catch (_) { /* портрет уже на экране — ошибку не показываем */ }
    return;
  }
  // In-memory кэша нет (например, после F5): рисуем снимок из localStorage
  // мгновенно, чтобы вкладка не схлопывалась, а свежий ответ сверяем в фоне.
  const persisted = cacheLoad("portrait");
  const cached = persisted && persisted.key === key ? persisted.data : null;
  if (cached) renderPortrait(cached);
  else body.innerHTML = '<div class="empty">Считаю…</div>';
  try {
    const pt = await api.get(`/api/profiles/${state.profileId}/portrait`);
    const fresh = !cached || JSON.stringify(cached) !== JSON.stringify(pt);
    portraitCache = { key, data: pt };
    cacheSave("portrait", key, pt);
    if (fresh) renderPortrait(pt);
  } catch (e) {
    if (!cached) body.innerHTML = `<div class="empty">Ошибка: ${esc(e.message)}</div>`;
  }
}

async function loadTypology() {
  if (!state.profileId) return;
  const key = `${state.profileId}:${(state.profile && state.profile.saved_at) || ""}`;
  if (typologyCache.key === key && typologyCache.data) {
    renderTypology(typologyCache.data);
    return;
  }
  // In-memory кэша нет (например, после F5) — рисуем снимок из localStorage.
  const persisted = cacheLoad("typology");
  if (persisted && persisted.key === key && persisted.data) {
    typologyCache = { key, data: persisted.data };
    renderTypology(persisted.data);
    return;
  }
  if (typologyLoading === key) return;
  typologyLoading = key;
  try {
    const ty = await api.get(`/api/profiles/${state.profileId}/typology`);
    typologyCache = { key, data: ty };
    cacheSave("typology", key, ty);
    renderTypology(ty);
  } catch (e) {
    const box = $("#typologyBox");
    if (box) box.innerHTML = `<div class="empty">Таблицу не удалось построить: ${esc(e.message)}</div>`;
  } finally {
    if (typologyLoading === key) typologyLoading = "";
  }
}

function renderTypology(t) {
  const box = $("#typologyBox");
  if (!box) return;
  const kid = t.is_kid;
  const verdictCls = t.verdict.tone === "good" ? "g" : (t.verdict.tone === "warn" ? "w" : "i");

  // Топ-3 направления — крупно и без таблиц.
  const bar = (v, cls) => `<div class="bar"><i class="${cls}" style="width:${v}%"></i></div>`;
  const clsOf = (s) => (s >= 80 ? "s90" : s >= 70 ? "s80" : s >= 60 ? "s70" : "s60");
  const top3 = t.rows.slice(0, 3).map((r) =>
    `<div class="topType">
       <div class="topTypeName">${esc(r.name)} <span class="muted">${esc(r.tag)}</span></div>
       ${bar(r.score, clsOf(r.score))}
       <div class="muted">${esc(r.why)}</div>
       <div class="topTypeRoles">${esc(r.roles.slice(0, 3).join(" · "))}</div>
     </div>`).join("");

  // Остальные — под стрелку таблицей.
  const restRows = t.rows.slice(3).map((r) =>
    `<tr>
       <td><b>${esc(r.name)}</b> <span class="muted">${esc(r.tag)}</span></td>
       <td style="width:90px">${bar(r.score, clsOf(r.score))}</td>
       <td style="width:42px">${r.score}%</td>
       <td class="muted">${esc(r.roles.slice(0, 2).join(" · "))}</td>
     </tr>`).join("");

  // Пять признаков — под стрелку: они нужны тем, кто хочет разобраться.
  const sigRows = t.signals.map((s) =>
    `<tr>
       <td>${esc(s.label)}</td>
       <td style="width:120px">${bar(s.value, s.value >= 62 ? "s80" : s.value <= 38 ? "s60" : "s70")}</td>
       <td style="width:120px">${esc(s.word)}</td>
       <td class="muted" style="width:70px">${s.measured ? "тесты" : "оценка"}</td>
     </tr>`).join("");

  // Школьная версия: что делать прямо сейчас.
  let kidBlock = "";
  if (kid && t.kid_notes) {
    const n = t.kid_notes;
    kidBlock =
      `<div class="verdict i" style="margin-top:10px">${esc(n.now)}</div>
       <div class="muted" style="margin-top:6px">
         Предметы в помощь: ${esc(n.subjects.join(" · "))}
       </div>`;
  }

  box.innerHTML =
    `<h3>Темп и сила <span class="tag">${kid ? "школьная версия" : "взрослая версия"}</span></h3>
     <div class="verdict ${verdictCls}">${esc(t.verdict.text)}</div>
     <div class="topTypes">${top3}</div>
     ${kidBlock}
     <details class="traitWhy" style="margin-top:10px">
       <summary>Ещё ${t.rows.length - 3} направлений</summary>
       <table class="sens" style="margin-top:6px">${restRows}</table>
     </details>
     <details class="traitWhy">
       <summary>Из чего это: пять признаков и их источники</summary>
       <table class="sens" style="margin-top:6px">${sigRows}</table>
       <div class="muted" style="margin-top:8px">${esc(t.honest)}</div>
     </details>`;
}

// ---------------------------------------------------------------- people

// ------------------------------------------------------- семья: аккаунты
// Ребёнок может иметь свой аккаунт (например, на телефоне), а родитель с
// семейным тарифом хочет видеть его анкету и результаты тестов со своего
// компьютера. Связь появляется только после того, как ребёнок введёт код
// из письма: без подтверждения данные чужого аккаунта не открываются.
async function renderFamily() {
  const block = $("#familyBlock");
  if (!block) return;
  if (!auth.multiuser || !auth.user) { block.hidden = true; return; }
  let fam;
  try { fam = await api.get("/api/family"); } catch (_) { block.hidden = true; return; }
  const isFamily = auth.user.plan === "family" || auth.owner;
  const children = fam.children || [];
  const invited = fam.invited;
  const parent = fam.parent;
  const show = isFamily || children.length || invited || parent;
  block.hidden = !show;
  if (!show) return;

  const list = $("#familyList");
  const invite = $("#familyInvite");
  if (list) {
    const rows = [];
    if (parent) {
      rows.push(`<div class="familyRow">
        <span>Подключён аккаунт родителя: <b>${esc(parent.email)}</b></span>
      </div>`);
    }
    children.forEach((c) => {
      const confirmed = c.status === "confirmed";
      const prof = c.profile;
      // Список пройденных тестов приходит с сервера (core/tests.py: названия
      // наборов). Родителю видно не «есть тесты», а какие именно.
      const tests = (prof && prof.tests) || [];
      let what;
      if (!confirmed) {
        what = " · ждём, пока ребёнок примет приглашение";
      } else if (!prof) {
        what = " · анкета ещё не заполнена";
      } else if (tests.length) {
        what = " · тесты: " + tests.join(", ");
      } else {
        what = " · анкета видна, тестов нет";
      }
      rows.push(`<div class="familyRow">
        <span>${esc(c.name || c.email)} <small>${esc(c.email)}</small>${what}</span>
        <span class="familyBtns">
          ${confirmed && prof
            ? `<button type="button" class="ghost" data-open="${esc(prof.id)}">Открыть</button>`
            : ""}
          ${confirmed
            ? `<button type="button" class="ghost" data-unlink="${c.id}">Отключить</button>`
            : ""}
        </span>
      </div>`);
    });
    if (!rows.length) {
      rows.push('<p class="note">Пока никто не подключён. '
        + (isFamily
            ? "Впишите почту ребёнка — приглашение появится у него в профиле "
              + "плашкой, и он сам его примет."
            : "Подключить аккаунт ребёнка можно на семейном тарифе.")
        + "</p>");
    }
    list.innerHTML = rows.join("");
    list.querySelectorAll("[data-open]").forEach((b) => {
      b.onclick = () => openFamilyProfile(b.dataset.open);
    });
    list.querySelectorAll("[data-unlink]").forEach((b) => {
      b.onclick = async () => {
        try {
          await api.del(`/api/family/${b.dataset.unlink}`);
          notify("Аккаунт отключён");
          renderFamily();
        } catch (e) { notify(e.message, true); }
      };
    });
  }
  if (invite) invite.hidden = !isFamily;
  const inviteBtn = $("#familyInviteBtn");
  if (inviteBtn && !inviteBtn.dataset.bound) {
    inviteBtn.dataset.bound = "1";
    inviteBtn.onclick = async () => {
      const msg = $("#familyMsg");
      const email = ($("#familyEmail") || {}).value || "";
      if (!email.trim()) {
        if (msg) { msg.textContent = "Впишите почту ребёнка"; msg.hidden = false; }
        return;
      }
      inviteBtn.disabled = true;
      if (msg) { msg.hidden = true; msg.textContent = ""; }
      try {
        const r = await api.post("/api/family/invite", { email: email.trim() });
        // Ошибка приглашения видна и тостом, и в блоке: раньше сообщение
        // уходило в скрытый #familyMsg, и человек думал, что ничего не вышло.
        notify(r.note || "Приглашение отправлено");
        if (msg && r.note) { msg.textContent = r.note; msg.hidden = false; }
        if (msg && !r.note) msg.hidden = true;
      } catch (e) {
        notify(e.message || "не получилось пригласить", true);
        if (msg) { msg.textContent = e.message; msg.hidden = false; }
      } finally { inviteBtn.disabled = false; }
    };
  }
}

// Плашка приглашения в семью — сверху вкладки «Профиль». Ребёнку отдельная
// вкладка «Семья» не нужна: он сразу видит приглашение у себя в профиле,
// нажимает «Принять» — и всё, родитель начинает видеть его анкету.
// Возвращает готовый элемент или null, если приглашения нет.
function renderFamilyInviteBar() {
  if (!auth.multiuser || !auth.user) return null;
  if (!(auth.family && auth.family.invited)) return null;
  const by = auth.family.invited_by || {};
  const who = by.name ? `${by.name} (${by.email || ""})` : (by.email || "родитель");
  const sec = document.createElement("section");
  sec.className = "card familyInviteBar";
  sec.id = "familyInviteBar";
  sec.innerHTML = `
    <h3>Вас пригласили в семью</h3>
    <p class="note">Родитель <b>${esc(who)}</b> приглашает ваш аккаунт в семью.
      После принятия он увидит вашу анкету и результаты тестов. Отказаться
      можно сейчас или позже.</p>
    <div class="familyJoinBtns">
      <button type="button" class="primary" id="familyAcceptBtn">Принять</button>
      <button type="button" class="ghost" id="familyDeclineBtn">Отклонить</button>
    </div>`;
  const acc = sec.querySelector("#familyAcceptBtn");
  const dec = sec.querySelector("#familyDeclineBtn");
  const act = async (url, okText) => {
    acc.disabled = true;
    dec.disabled = true;
    try {
      const r = await api.post(url, {});
      auth.family = (r && r.family) || null;
      renderAccount();
      notify(okText);
      // Профиль перерисовываем — плашка исчезает. Если анкеты ещё нет,
      // убираем её вручную.
      if (state.profile) renderProfile(state.profile);
      else sec.remove();
    } catch (e) {
      notify(e.message || "не получилось", true);
      acc.disabled = false;
      dec.disabled = false;
    }
  };
  acc.onclick = () => act("/api/family/accept",
    "Готово. Анкета подключена к семье.");
  dec.onclick = () => act("/api/family/decline", "Приглашение отклонено.");
  return sec;
}

async function loadPeople() {
  state.profiles = await api.get("/api/profiles");
  const list = $("#peopleList");
  list.innerHTML = "";
  $("#peopleCount").textContent = state.profiles.length + " чел.";
  renderFamily();
  updateProfileSubmit();

  // Пусто — не белый экран: объясняем, что делать.
  if (!state.profiles.length) {
    list.innerHTML = `<div class="peopleEmpty">
      <b>Пока ни одной анкеты</b>
      <span>Заполните форму в разделе «Профиль» — человек появится здесь.</span>
    </div>`;
  }

  const months = ["января", "февраля", "марта", "апреля", "мая", "июня",
                  "июля", "августа", "сентября", "октября", "ноября", "декабря"];

  // Дата по-русски и возраст: «18 ноября 1989 · 37 лет». Возраст считается
  // от сегодняшнего дня, а не от года рождения — иначе человеку, которому
  // завтра день рождения, весь год было бы на год меньше.
  const human = (iso) => {
    const p = String(iso || "").split("-");
    if (p.length !== 3) return { date: iso || "—", age: null };
    const y = Number(p[0]), m = Number(p[1]), d = Number(p[2]);
    const now = new Date();
    let age = now.getFullYear() - y;
    if (now.getMonth() + 1 < m || (now.getMonth() + 1 === m && now.getDate() < d)) age--;
    return { date: `${d} ${months[m - 1]} ${y}`, age: age >= 0 ? age : null };
  };

  const initials = (name) => String(name || "?")
    .trim().split(/\s+/).slice(0, 2).map((w) => w[0] || "").join("").toUpperCase();

  state.profiles.forEach((e, i) => {
    const h = human(e.date);
    const row = document.createElement("div");
    row.className = "person" + (e.id === state.profileId ? " active" : "");
    row.dataset.i = String(i % 6);
    row.innerHTML =
      `<div class="pTop">
         <div class="pAvatar">${esc(initials(e.name))}</div>
         <div class="pHead">
           <div class="pname">${esc(e.name)}${e.id === state.profileId
             ? '<span class="pNow">сейчас</span>' : ""}</div>
           <div class="pmeta">${esc(h.date)}${h.age != null ? " · " + h.age + " лет" : ""}</div>
           <div class="pmeta">${esc(e.place || "—")}</div>
         </div>
       </div>
       <div class="pConf" title="Согласованность слоёв: насколько расчёт по дате, имени и тестам сходится между собой">
         <i style="width:${Math.max(0, Math.min(100, e.confidence || 0))}%"></i>
         <span>согласованность ${e.confidence ?? "—"}</span>
       </div>
       <div class="pTags">
         ${e.has_tests ? '<span class="pTag ok">тесты пройдены</span>'
                       : '<span class="pTag">без тестов</span>'}
       </div>
       <div class="pacts">
         <button class="ghost" data-act="open">Открыть</button>
         <button class="ghost" data-act="export">Скачать</button>
         <button class="danger" data-act="del">Удалить</button>
       </div>`;
    row.querySelector('[data-act="open"]').onclick = () => selectProfile(e.id);
    row.querySelector('[data-act="export"]').onclick = () => {
      // По умолчанию страница для печати: человек открывает её двойным
      // щелчком в браузере и печатает, а не выбирает, чем открыть файл.
      download(`/api/profiles/${e.id}/export?fmt=full`);
    };
    row.querySelector('[data-act="del"]').onclick = async () => {
      const ok = await askConfirm({
        title: "Удалить анкету?",
        text: `«${e.name}» и все расчёты по ней будут стёрты. Восстановить нельзя.`,
        ok: "Удалить анкету",
        danger: true,
      });
      if (!ok) return;
      await api.del(`/api/profiles/${e.id}`);
      if (state.profileId === e.id) {
        state.profileId = null;
        localStorage.removeItem("careerlab.profile");
      }
      await boot();
    };
    list.appendChild(row);
  });

  const sel = $("#who");
  sel.innerHTML = state.profiles
    .map((e) => `<option value="${esc(e.id)}">${esc(e.name)} · ${esc(e.date)}</option>`)
    .join("");
  if (state.profileId) sel.value = state.profileId;
  sel.onchange = () => selectProfile(sel.value);
  // Селект со стрелкой нужен только когда профилей больше одного: при одном
  // профиле и, тем более, без профилей вариантов нет — стрелка сбивала бы
  // с толку («куда она ведёт?»). Прячем и disable, чтобы не кликалась.
  const many = state.profiles.length > 1;
  sel.hidden = !many;
  sel.disabled = !many;
}

// ------------------------------------------------------------------ form

function fillForm(b) {
  const f = $("#form").elements;
  f.name.value = b.name;
  f.date.value = b.date;
  f.time.value = b.time;
  f.place.value = b.place || "Москва";
  f.lat.value = b.lat;
  f.lon.value = b.lon;
  f.utc.value = b.utc;
  f.gender.value = b.gender || "";
  // Страна: в поле — название, в data-code — ISO-код (он уходит в анкету).
  // Города подгружаем именно для выбранной страны. Пусто у старых профилей — ок.
  if (f.country) {
    f.country.dataset.code = b.country || "";
    f.country.dataset.loadedCode = b.country || "";
    f.country.value = countryNameByCode(b.country) || b.country || "";
    if (b.country) loadCitiesForCountry(b.country);
  }
  // Анкета загружена в форму — она больше не «изменена».
  state.formDirty = false;
  updateProfileSubmit();
}

// Сохранённая анкета не редактируется: поля закрыты, пока не выбрана
// «Новая анкета». Гость заполняет форму для предпросмотра, а просмотр
// чужой анкеты из семьи закрывает поля — там своя анкета не при чём.
function formLocked() {
  if (auth.guest) return false;
  if (state.familyView) return true;
  if (state.newProfile) return false;
  if (!state.profileId) return false;
  return (state.profiles || []).some((e) => e.id === state.profileId);
}

// Поля формы закрываются по одному правилу — formLocked(). Плашки «Анкета
// сохранена» и кнопки рядом с формой нет: сохранённая анкета не редактируется,
// а следующий человек добавляется кнопкой в разделе «Семья». Кнопка сохранения
// управляется отдельно, иначе disabled сбрасывался бы посреди «Считаю…».
function applyFormLock() {
  const form = $("#form");
  if (!form) return;
  const locked = formLocked();
  form.classList.toggle("locked", locked);
  for (const el of form.elements) {
    if (el.id === "profileSubmit") continue;
    el.disabled = locked;
  }
}

// «Добавить человека»: поля открываются для следующего человека и экран
// переключается на форму — кнопка живёт в разделе «Семья», и без перехода
// нажатие выглядело бы как «ничего не произошло».
function startNewProfile() {
  const form = $("#form");
  if (!form) return;
  form.reset();
  const f = form.elements;
  f.utc.value = "3";
  if (f.country) {
    f.country.dataset.code = "";
    f.country.dataset.loadedCode = "";
    f.country.value = "";
  }
  state.newProfile = true;
  state.formDirty = false;
  // Форма могла быть свёрнута в полоску (у зарегистрированного она скрыта
  // по умолчанию): «Добавить человека» раскрывает её — иначе нажатие
  // выглядело бы как «ничего не произошло». paintFormPane снимает класс и
  // обновляет подпись кнопки-полоски.
  if (typeof paintFormPane === "function") paintFormPane();
  switchView("profile");
  $("#saved").textContent = "новая анкета — заполните и сохраните";
  updateProfileSubmit();
  if (f.name) f.name.focus();
}

// Кнопка «Сохранить профиль» нужна не всегда. Гость заполняет анкету для
// предпросмотра, новая (ещё не сохранённая) анкета — для записи. У
// сохранённой анкеты кнопки нет: её не редактируют, а следующий человек
// считается новой анкетой.
function updateProfileSubmit() {
  const btn = $("#profileSubmit");
  if (!btn) return;
  applyFormLock();
  if (formLocked()) { btn.hidden = true; return; }
  btn.hidden = false;
}

async function loadCities() {
  state.cities = await api.get("/api/cities");
  // Индекс для поиска без учёта регистра и ё/е: города перебором на каждый
  // символ вводить дорого, а «олёкминск» и «Олекминск» — один город.
  state.citiesIndex = {};
  for (const key of Object.keys(state.cities)) {
    const norm = key.toLowerCase().replace(/ё/g, "е");
    if (!(norm in state.citiesIndex)) state.citiesIndex[norm] = key;
  }
  const dl = $("#cityList");
  dl.innerHTML = Object.keys(state.cities)
    .map((c) => `<option value="${esc(c)}">`).join("");
  // Страны грузим с ожиданием: fillForm восстанавливает выбранную страну по
  // названию, а без готового индекса он бы показал пустое поле.
  await loadCountries();
  bindCityEvents();
}

// Страны загружаем один раз при старте: их немного, они нужны всегда.
async function loadCountries() {
  if (state.countries.length) return;
  try {
    state.countries = await api.get("/api/countries");
  } catch (_) {
    state.countries = [];
  }
  // Индекс «название -> код»: человек пишет имя страны, а в анкету уходит
  // её ISO-код. Поиск по буквам опирается именно на этот индекс.
  state.countryIndex = {};
  for (const c of state.countries) {
    state.countryIndex[c.name.toLowerCase()] = c.code;
  }
  const dl = $("#countryList");
  if (dl) {
    dl.innerHTML = state.countries.map((c) =>
      `<option value="${esc(c.name)}">`).join("");
  }
}

// Код страны по введённому тексту: точное совпадение имени, иначе первое
// имя, начинающееся с введённого. Пусто — страна не выбрана.
function resolveCountryCode(text) {
  if (!text) return "";
  const t = String(text).trim().toLowerCase();
  if (!t) return "";
  if (state.countryIndex && state.countryIndex[t]) return state.countryIndex[t];
  for (const c of state.countries) {
    if (c.name.toLowerCase().startsWith(t)) return c.code;
  }
  return "";
}

// Название страны по коду — чтобы восстановить выбор в анкете.
function countryNameByCode(code) {
  if (!code) return "";
  const c = state.countries.find((x) => x.code === code);
  return c ? c.name : "";
}

// Перестроить список городов под выбранную страну. Россия — локальный
// справочник, прочие страны — их города из мирового датасета. Пусто —
// показываем весь мировой справочник (как раньше).
async function loadCitiesForCountry(code) {
  const dl = $("#cityList");
  if (!dl) return;
  if (!code) {
    dl.innerHTML = Object.keys(state.cities)
      .map((c) => `<option value="${esc(c)}">`).join("");
    return;
  }
  let cities = state.countryCities[code];
  if (!cities) {
    try {
      cities = await api.get("/api/cities?country=" + encodeURIComponent(code));
    } catch (_) {
      cities = {};
    }
    state.countryCities[code] = cities;
  }
  dl.innerHTML = Object.keys(cities)
    .map((c) => `<option value="${esc(c)}">`).join("");
}

// Слушатель вешается один раз за страницу. Раньше loadCities() добавляла
// его при каждом вызове, а boot() вызывается не только на загрузке (после
// удаления анкеты, после импорта) — слушатели накапливались, и на каждый
// ввод обработчик срабатывал по несколько раз.
let cityEventsBound = false;

function bindCityEvents() {
  if (cityEventsBound) return;
  cityEventsBound = true;
  const input = $("#city");
  if (!input) return;
  // Страна — текстовое поле с поиском по буквам. На каждый ввод обновляем
  // код страны и список городов; при выборе страны очищаем город и координаты.
  const country = $("#country");
  if (country) {
    const syncCode = () => {
      const code = resolveCountryCode(country.value) || "";
      country.dataset.code = code;
      return code;
    };
    country.addEventListener("input", () => {
      const code = syncCode();
      // Города подстраиваются под страну сразу, без ожидания выбора:
      // написал «рос» — и уже выбираешь город из России.
      if (code !== country.dataset.loadedCode) {
        country.dataset.loadedCode = code;
        loadCitiesForCountry(code);
      }
    });
    country.addEventListener("change", () => {
      syncCode();
      // Выбор страны очищает город и координаты: город из другой страны
      // не имеет смысла.
      input.value = "";
      const f = $("#form").elements;
      f.lat.value = "";
      f.lon.value = "";
      loadCitiesForCountry(country.dataset.code);
    });
  }
  // Choosing a known city fills coordinates; a free-form city keeps them
  // empty and the server geocodes it through Nominatim.
  input.addEventListener("input", () => {
    const val = input.value.trim();
    const c = findCity(val);
    const f = $("#form").elements;
    if (c) {
      f.lat.value = c.lat;
      f.lon.value = c.lon;
      f.utc.value = c.utc;
    } else {
      f.lat.value = "";
      f.lon.value = "";
    }
  });
}

// Поиск города без учёта регистра, ё/е и «Москва, Россия»: человек вводит
// имя так, как хочет, а точное совпадение по строке теряло бы координаты.
function findCity(val) {
  if (!val) return null;
  const direct = state.cities[val];
  if (direct) return direct;
  const norm = (s) => s.trim().toLowerCase().replace(/ё/g, "е");
  const head = val.split(",")[0];
  const key = (state.citiesIndex || {})[norm(val)]
    || (state.citiesIndex || {})[norm(head)];
  if (key) return state.cities[key];
  // Города выбранной страны: если страна задана, основной справочник —
  // её список, и координаты надо брать оттуда, а не искать по миру.
  const countryEl = $("#country");
  const code = countryEl ? (countryEl.dataset.code || "") : "";
  const local = code ? state.countryCities[code] : null;
  if (local) {
    if (local[val]) return local[val];
    for (const name of Object.keys(local)) {
      if (norm(name) === norm(val) || norm(name) === norm(head)) return local[name];
    }
  }
  return null;
}

async function submitForm(ev) {
  ev.preventDefault();
  const f = $("#form").elements;
  const auto = $("#utcAuto").checked;
  const place = f.place.value.trim() || "Москва";
  const body = {
    name: f.name.value.trim() || "Без имени",
    date: f.date.value,
    time: f.time.value,
    place: place,
    // В анкету уходит ISO-код страны (data-code), а не введённое название.
    country: (f.country && f.country.dataset.code) || null,
    lat: parseFloat(f.lat.value) || 0,
    lon: parseFloat(f.lon.value) || 0,
    utc: auto ? null : (parseInt(f.utc.value, 10) || 0),
    gender: f.gender.value || null,
  };
  const btn = $("#profileSubmit");
  btn.disabled = true;
  btn.textContent = "Считаю…";
  try {
    // Гость: считаем профиль без записи в базу. Он видит результат и решает,
    // стоит ли регистрироваться. В базу ничего не уходит до регистрации.
    if (auth.guest) {
      const r = await api.post("/api/preview", body);
      state.pendingBody = body;
      state.guestProfile = r.profile;
      renderGuestResult(r.profile);
      const note = r.profile.birth.utc_note ? " · " + r.profile.birth.utc_note : "";
      $("#saved").textContent = "предпросмотр" + note;
      if (window.Matrix) window.Matrix.onProfile();
      if (window.Cosmos) window.Cosmos.onProfile();
      switchView("profile");
      // Кнопка «Данные верны — зарегистрироваться» ниже «Показать результат».
      showGuestRegisterButton();
      return;
    }
    const prof = await api.post("/api/profiles", body);
    state.profileId = prof.id;
    state.profile = prof;
    state.familyView = false;
    state.newProfile = false;
    const bar = $("#familyViewBar");
    if (bar) bar.remove();
    state.formDirty = false;
    localStorage.setItem("careerlab.profile", prof.id);
    await loadPeople();
    renderProfile(prof);
    const note = prof.birth.utc_note ? " · " + prof.birth.utc_note : "";
    $("#saved").textContent = "сохранено" + note;
    if (window.Matrix) window.Matrix.onProfile();
    if (window.Cosmos) window.Cosmos.onProfile();
    switchView("profile");
    updateProfileSubmit();
  } catch (e) {
    notify("Не вышло: " + e.message, true);
  } finally {
    btn.disabled = false;
    btn.textContent = auth.guest ? "Показать результат" : "Сохранить профиль";
  }
}

// Аккаунт, коды подтверждения, тарифы и оплата живут в web/account.js:
// там же их кнопки и окно входа.


// three.js (654 КБ) и cosmos.js (153 КБ) подключены лениво: на «Профиле»
// они не нужны, а по мобильному интернету это почти мегабайт, который
// откладывает первую отрисовку. Загрузка одна на всю страницу — повторный
// вход на вкладку переиспользует её.
let cosmosLoad = null;

function ensureCosmos() {
  if (window.Cosmos) return Promise.resolve(window.Cosmos);
  if (cosmosLoad) return cosmosLoad;
  const load = (src) => new Promise((resolve, reject) => {
    const s = document.createElement("script");
    // Без ?v=: тогда nginx отдаёт no-cache, и браузер сверяет файл с
    // сервером, а не держит старую сцену после обновления.
    s.src = src;
    s.onload = resolve;
    s.onerror = () => reject(new Error("не удалось загрузить " + src));
    document.body.append(s);
  });
  cosmosLoad = load("vendor/three.min.js")
    .then(() => load("cosmos.js"))
    .then(() => {
      if (!window.Cosmos) throw new Error("сцена не инициализировалась");
      return window.Cosmos;
    })
    .catch((err) => { cosmosLoad = null; throw err; });
  return cosmosLoad;
}

// Переключить вкладки: класс .on у табов и .hidden у view. Ничего не грузит
// и не считает — только показывает то, что уже лежит на странице. Вызывается
// и до первого await в boot() (иначе человек на секунду видит «Профиль» и
// только потом перепрыгивает на свою вкладку), и из switchView.
function paintView(name) {
  if (!$$(".tab").some((t) => t.dataset.view === name)) return false;
  // Снимаем раннюю вкладку из early.js: дальше всё решают классы .on/.hidden.
  const earlyStyle = document.getElementById("earlyViewStyle");
  if (earlyStyle) earlyStyle.remove();
  const root = document.documentElement;
  for (const c of Array.from(root.classList)) {
    if (c.indexOf("early-") === 0) root.classList.remove(c);
  }
  $$(".tab").forEach((t) => t.classList.toggle("on", t.dataset.view === name));
  $$(".view").forEach((v) => v.classList.toggle("hidden", v.id !== "view-" + name));
  // Космос — полноэкранный экран: панель данных рождения там только мешает.
  // На остальных вкладках, кроме «Профиля», она тоже не нужна.
  const layout = $(".layout");
  if (layout) {
    layout.classList.toggle("cosmos-mode", name === "cosmos");
    layout.classList.toggle("hide-sidebar", name !== "profile");
  }
  // «Портрет» ведёт другой ИИ — его экран без звёздного фона; на остальных
  // вкладках фон-звёзды видны (разметка .appSky во всех страницах).
  document.body.classList.toggle("no-sky", name === "portrait");
  return true;
}

function switchView(name, opts) {
  // Старые ссылки и сохранённые закладки могут звать удалённую вкладку —
  // на неизвестное имя не реагируем, иначе страница останется пустой.
  if (!paintView(name)) return;
  opts = opts || {};
  // Вкладка запоминается: кнопка «обновить» в браузере возвращает человека
  // на ту же страницу, а не сбрасывает его на «Профиль» (boot читает её).
  try { localStorage.setItem("careerlab.view", name); } catch (_) {}
  if (!opts.silent) track("tab", name);
  // Каждая вкладка начинается с самого начала: страница не должна оставаться
  // прокрученной там, где человек остановился на предыдущей.
  window.scrollTo(0, 0);
  if (name === "portrait") { loadPortrait(); }
  if (name === "tests" && window.Tests) window.Tests.render();
  if (name === "professions") { initProfessions(); }
  if (name === "people") loadPeople();
  if (name === "plans" && window.Account) window.Account.paintPlansView();
  if (window.Matrix) {
    if (name === "matrix") window.Matrix.open();
    else window.Matrix.close();
  }
  if (name === "cosmos") {
    ensureCosmos()
      .then((C) => { if (C) { C.open(); C.onProfile(); } })
      .catch((err) => {
        const box = $("#view-cosmos");
        if (box) {
          box.innerHTML = '<div class="empty">Не удалось загрузить сцену: '
            + String(err.message || err) + ". Проверьте связь и обновите страницу.</div>";
        }
      });
  } else if (window.Cosmos) {
    window.Cosmos.close();
  }
  // Параметры ?show=/?spaceArc= относятся только к этой загрузке: убираем
  // их из адреса, иначе F5 после клика по другой вкладке вернёт на прежнюю.
  clearViewParams();
}

// ?show= и ?spaceArc — одноразовые: они показывают вкладку при загрузке,
// но в адресе остаются навсегда. Обновление страницы (F5) читает ?show=
// раньше сохранённой вкладки — и человек, ушедший с «Матрицы» на «Тесты»,
// при F5 возвращался на «Матрицу». Поэтому параметры стираются из адреса
// сразу после применения: текущая вкладка живёт в careerlab.view.
// Порядок важен: Matrix.open() читает ?spaceArc= синхронно, поэтому
// вызывается до стирания.
function clearViewParams() {
  const q = new URLSearchParams(location.search);
  if (!q.has("show") && !q.has("spaceArc")) return;
  q.delete("show");
  q.delete("spaceArc");
  const url = location.pathname
    + (q.toString() ? "?" + q.toString() : "") + location.hash;
  try { history.replaceState(null, "", url); } catch (_) {}
}

// Восстановить открытую вкладку при загрузке страницы: сначала параметр
// ?show= (его зовут headless-проверки и ссылки с SEO-страниц), потом
// сохранённая вкладка — чтобы кнопка «обновить» в браузере возвращала на ту
// же страницу, а не сбрасывала на «Профиль». Восстановление без track():
// обновление страницы — не новый переход. Скрытую вкладку (например,
// «Семья» без семейного тарифа) не восстанавливаем — renderAccount уводит
// на «Профиль» сам.
function restoreView() {
  const show = new URLSearchParams(location.search).get("show");
  if (show) { switchView(show); clearViewParams(); return; }
  let saved = "";
  try { saved = localStorage.getItem("careerlab.view") || ""; } catch (_) {}
  if (!saved || saved === "profile") return;
  // Два доллара — список вкладок; на одном элементе .find не работает.
  const tab = $$(".tab").find((t) => t.dataset.view === saved);
  if (tab && !tab.hidden) switchView(saved, { silent: true });
}

async function selectProfile(id) {
  if (!id) return;
  const prof = await api.get(`/api/profiles/${id}`);
  state.profileId = id;
  state.profile = prof;
  // Это своя анкета: режим просмотра семьи снят, плашка убрана.
  state.familyView = false;
  state.newProfile = false;
  const bar = $("#familyViewBar");
  if (bar) bar.remove();
  localStorage.setItem("careerlab.profile", id);
  fillForm(prof.birth);
  renderProfile(prof);
  // Плашка «Тариф активен» над профилем: после оплаты человек сразу видит,
  // что доступ открыт (account.js подключается после app.js).
  if (window.Account && window.Account.paintPlanBanner) {
    window.Account.paintPlanBanner();
  }
  $("#who").value = id;
  // Миллисекунды в saved_at нужны кэшу (анкета и тест могут сохраниться в
  // одну секунду), человеку — нет: показываем до секунд.
  $("#saved").textContent = "Профиль " + (prof.saved_at || "").slice(0, 19).replace("T", " ");
  if (window.Matrix) window.Matrix.onProfile();
  // Космос тоже привязан к человеку: без этого при смене профиля на сцене
  // оставалось небо предыдущего — со всеми его планетами и точкой рождения.
  if (window.Cosmos) window.Cosmos.onProfile();
  // Селект анкеты в шапке виден на всех вкладках, поэтому смена профиля
  // может застать «Профессии», «Портрет» или «Тесты». Их данные привязаны
  // к человеку — перечитываем активную вкладку, иначе на экране оставался
  // расчёт предыдущего профиля (выглядело как «у всех одно и то же»).
  // Фильтр направления — срез прошлого человека: при смене анкеты сбрасываем,
  // иначе список показывает чужой срез (остаток фильтра от другой анкеты).
  profDir = "";
  profFam = "";
  const shown = $$(".view").find((v) => !v.classList.contains("hidden"));
  const view = shown ? shown.id.replace(/^view-/, "") : "";
  if (view === "professions") { initProfessions(); }
  if (view === "portrait") { loadPortrait(); }
  if (view === "tests" && window.Tests) window.Tests.render();
  if (view === "people") loadPeople();
  updateProfileSubmit();
}

// Плашка «открыта анкета из семьи» — сверху профиля. Человек видит, чья
// это анкета, и одним нажатием возвращается к своей.
function paintFamilyViewBar(prof) {
  const box = $("#view-profile");
  if (!box) return;
  const old = $("#familyViewBar");
  if (old) old.remove();
  const el = document.createElement("div");
  el.id = "familyViewBar";
  el.className = "familyViewBar";
  const who = (prof.birth && prof.birth.name) || "";
  el.innerHTML = `<span>Сейчас открыта анкета из семьи: <b>${esc(who)}</b></span>`
    + `<button type="button" class="ghost" id="familyBackBtn">Вернуться к своей анкете</button>`;
  box.prepend(el);
  const back = el.querySelector("#familyBackBtn");
  if (back) {
    back.onclick = () => {
      const own = state.ownProfileId
        || (state.profiles[0] && state.profiles[0].id);
      if (own) selectProfile(own);
      else location.reload();
    };
  }
}

// Открыть анкету ребёнка из связанного аккаунта: только просмотр, форма
// в левой колонке не трогается — она про анкету самого родителя.
async function openFamilyProfile(id) {
  if (!id) return;
  let prof;
  try {
    prof = await api.get(`/api/profiles/${id}`);
  } catch (e) {
    notify(e.message || "не удалось открыть анкету", true);
    return;
  }
  // Своя анкета запоминается один раз: возврат к ней — по кнопке плашки.
  state.ownProfileId = state.ownProfileId || state.profileId;
  state.profileId = id;
  state.profile = prof;
  state.familyView = true;
  switchView("profile");
  renderProfile(prof);
  if (window.Account && window.Account.paintPlanBanner) {
    window.Account.paintPlanBanner();
  }
  paintFamilyViewBar(prof);
  if (window.Matrix) window.Matrix.onProfile();
  if (window.Cosmos) window.Cosmos.onProfile();
  $("#saved").textContent = "анкета из семьи: " + (prof.birth && prof.birth.name || id);
  updateProfileSubmit();
}

// «Поделиться приложением»: на телефоне — системное окно (navigator.share),
// на компьютере — копируем ссылку и говорим об этом. Ссылка ведёт на главную:
// личный профиль и параметры в адрес не попадают.
function shareApp() {
  // Ссылка с меткой: в консоли видно, сколько людей пришло по кнопке
  // «Поделиться». ref=share отличает её от других ссылок с utm_source=share.
  const url = location.origin + "/?utm_source=share&utm_medium=button&ref=share";
  const data = {
    title: "Профориентация онлайн — тесты и выбор профессии | Career Lab",
    text: "Профориентация онлайн: тесты, портрет по дате рождения, 1129 профессий с процентом совпадения и матрица судьбы. Бесплатно и без регистрации.",
    url,
  };
  const copy = () => {
    const fallback = () => {
      const ta = document.createElement("textarea");
      ta.value = url;
      ta.setAttribute("readonly", "");
      ta.style.position = "fixed";
      ta.style.left = "-9999px";
      document.body.appendChild(ta);
      ta.select();
      let ok = false;
      try { ok = document.execCommand("copy"); } catch (_) { ok = false; }
      ta.remove();
      notify(ok ? "Ссылка на приложение скопирована" : url);
    };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(url)
        .then(() => notify("Ссылка на приложение скопирована"))
        .catch(fallback);
    } else {
      fallback();
    }
  };
  // Системное окно — только на сенсорных устройствах: на компьютере Chrome
  // тоже объявляет navigator.share, но окно не открывается или отклоняется,
  // и кнопка выглядит сломанной. На компьютере ссылку копируем в буфер.
  const touch = (navigator.maxTouchPoints || 0) > 0
    || (window.matchMedia && matchMedia("(pointer: coarse)").matches);
  if (touch && navigator.share) {
    navigator.share(data).catch((err) => {
      if (!err || err.name !== "AbortError") copy();
    });
    return;
  }
  copy();
}

async function boot() {
  // До первого запроса на сервер: показать сохранённую вкладку сразу.
  // Иначе человек на секунду видит «Профиль» (он видим по разметке) и только
  // потом, после загрузки анкет, перепрыгивает на свою страницу.
  let earlyView = "";
  try {
    earlyView = new URLSearchParams(location.search).get("show")
      || localStorage.getItem("careerlab.view") || "";
  } catch (_) { earlyView = ""; }
  if (earlyView && earlyView !== "profile") {
    const tab = $$(".tab").find((t) => t.dataset.view === earlyView);
    // Скрытую вкладку (например, «Семья» без семейного тарифа) не показываем.
    if (tab && !tab.hidden) paintView(earlyView);
  }

  const shareBtn = $("#shareBtn");
  if (shareBtn) shareBtn.onclick = shareApp;
  // Переход со страницы тарифов: ?plan=adult. Запоминаем до экрана входа —
  // иначе после регистрации человек оказался бы в пустом приложении и должен
  // был бы искать тариф заново.
  const planParam = new URLSearchParams(location.search).get("plan");
  // Подтверждение почты из письма (ребёнок): показать тост.
  if (new URLSearchParams(location.search).get("confirmed") === "1") {
    notify("Почта подтверждена. Добро пожаловать!");
  }

  // Сначала — кто смотрит. Без этого на сервере чужие анкеты могли бы
  // мелькнуть на экране до ответа «нужен вход».
  const me = await api.get("/api/auth/me")
    .catch(() => ({ multiuser: false, user: null }));
  auth.multiuser = !!me.multiuser;
  auth.user = me.user || null;
  // Право «полного доступа» и лимиты приходят с сервера.
  auth.owner = !!me.owner;
  auth.limits = me.limits || null;
  auth.usage = me.usage || null;
  auth.parent = me.parent || null;
  auth.access = me.access || null;
  auth.email_confirm = me.email_confirm || null;
  // Доплата adult → family: {amount} или null. Условие («взрослый тариф
  // оплачен и действует») решает сервер — фронт только рисует кнопку.
  auth.upgrade = me.upgrade || null;
  // Связи аккаунтов: приглашён ли человек, есть ли родитель/дети.
  auth.family = me.family || null;
  // Ссылка из письма «?reset=токен» — открываем форму нового пароля,
  // не пуская человека к анкетам до смены пароля.
  const resetToken = new URLSearchParams(location.search).get("reset");
  if (resetToken && auth.multiuser) {
    showAuth();
    setAuthMode("reset");
    return;
  }
  if (auth.multiuser && !auth.user) {
    // Гость не видит экран входа первым. Он заполняет анкету, видит результат
    // и только потом регистрируется — «если данные введены верно, сохраните
    // их в аккаунте». Иначе человек не понимает, за что платит, и уходит.
    auth.guest = true;
    if (planParam) localStorage.setItem("careerlab.pendingPlan", planParam);
    renderAccount();
    renderGuest();
    paintGuestTabs();
    restoreView();
    if (!state.glossary) {
      try { state.glossary = await api.get("/api/glossary"); } catch (e) { state.glossary = {}; }
    }
    await loadCities();
    return;
  }
  renderAccount();

  // Кнопка «Сохранить профиль» появляется, когда форма изменена: у
  // заложенного человека анкета уже сохранена, и набирать её заново не
  // нужно. Слушатели вешаем один раз на всю страницу.
  const formEl = $("#form");
  if (formEl && formEl.dataset.bound !== "1") {
    formEl.dataset.bound = "1";
    const mark = () => { state.formDirty = true; updateProfileSubmit(); };
    formEl.addEventListener("input", mark);
    formEl.addEventListener("change", mark);
  }
  updateProfileSubmit();

  // Возврат со страницы оплаты: сначала проверяем заказ, потом решаем,
  // пускать ли в приложение. Экран блокировки в этот момент ещё висит,
  // и раньше человек видел «тариф не оплачен» уже после оплаты.
  const paidOrder = new URLSearchParams(location.search).get("paid");
  if (paidOrder) {
    const ok = await checkPaidOrder(paidOrder);
    if (ok) return;
  }

  // Аккаунт закрыт: вырос из школьного тарифа или закончился оплаченный год.
  // Данные на месте, но пользоваться сервисом нельзя, пока не выбран тариф.
  // Показываем экран сразу и не грузим анкеты: иначе человек получил бы
  // 403 на каждой вкладке вместо внятного объяснения.
  if (auth.access && !auth.access.ok) {
    renderBlocked(auth.access);
    return;
  }

  if (!state.glossary) {
    try { state.glossary = await api.get("/api/glossary"); } catch (e) { state.glossary = {}; }
  }
  await loadCities();
  state.profiles = await api.get("/api/profiles");

  // Ребёнок <14 ждёт коды: анкета уже лежит в localStorage, но после
  // перезагрузки форма оставалась пустой — выглядело так, будто введённые
  // данные пропали. Возвращаем их в поля, чтобы коды можно было вводить
  // спокойно, ничего не набирая заново. То же и для 14+: их анкета ждёт
  // кода на экране блокировки, и если сохранение не успело — поля
  // заполняются заново, а не остаются пустыми.
  let pending = null;
  try {
    const raw = localStorage.getItem("careerlab.pendingProfile");
    pending = raw ? JSON.parse(raw) : null;
  } catch (_) { pending = null; }
  const waitingParent = auth.parent && auth.parent.needed
      && !auth.parent.confirmed;
  if (pending && !waitingParent && !state.profiles.length) {
    // Анкета введена до регистрации и ждала, пока откроется доступ: код
    // почты, затем оплата. Раньше её возвращали в форму и ждали, что
    // человек сам нажмёт «Сохранить профиль» — он этого не делал и после
    // оплаты видел пустой список анкет. Сохраняем сами.
    try {
      const prof = await api.post("/api/profiles", pending);
      localStorage.setItem("careerlab.profile", prof.id);
      localStorage.removeItem("careerlab.pendingProfile");
      state.profiles = await api.get("/api/profiles");
    } catch (e) {
      // Не приняли (лимит анкет, чужая дата рождения) — данные вернутся
      // в форму ниже, ничего не потеряется.
      notify("Анкета не сохранилась: " + e.message, true);
    }
  }
  // То, что не сохранилось, возвращаем в поля: человек не наберёт заново.
  if (pending && !state.profiles.length) {
    fillForm(pending);
    $("#saved").textContent = waitingParent
      ? "данные сохранятся после ввода кодов"
      : "данные заполнены — нажмите «Сохранить профиль»";
  }

  // Анкеты загружены — можно решить, сворачивать ли форму в полоску.
  // renderAccount звался раньше (до загрузки анкет) и сворачивать ещё не мог.
  if (typeof paintFormPane === "function") paintFormPane();

  if (!state.profiles.length) {
    // Анкет нет: на других вкладках показывать нечего — возвращаем «Профиль»
    // с его сообщением и забываем сохранённую вкладку.
    try { localStorage.setItem("careerlab.view", "profile"); } catch (_) {}
    paintView("profile");
    $("#view-profile").innerHTML = '<div class="empty">Нет профилей. Заполните форму слева.</div>';
    await loadPeople();
    if (planParam) startCheckout(planParam);
    return;
  }

  const exists = state.profiles.some((e) => e.id === state.profileId);
  const id = exists ? state.profileId : state.profiles[0].id;
  await selectProfile(id);
  await loadPeople();

  // Временный параметр ?show=<view> для headless-проверок и сохранённая
  // вкладка: обновление страницы возвращает на ту же страницу, а не на «Профиль».
  restoreView();

  // Тариф выбран ещё до входа — оформляем заказ, когда аккаунт уже есть.
  const pendingPlan = localStorage.getItem("careerlab.pendingPlan");
  const wanted = planParam || pendingPlan;
  if (wanted) {
    localStorage.removeItem("careerlab.pendingPlan");
    startCheckout(wanted);
  }
}



$("#form").addEventListener("submit", submitForm);

// «Новая анкета» живёт вне формы: слушатель вешается один раз при загрузке.
(() => {
  const nb = $("#newProfileBtn");
  if (nb) nb.onclick = startNewProfile;
})();

// Дата рождения не может быть в будущем. Подсказка браузеру — чтобы календарь
// не давал выбрать завтрашний день; сервер проверяет это сам, потому что
// значение можно вписать руками.
(() => {
  const el = $("#birthDate");
  if (!el) return;
  const d = new Date();
  const pad = (n) => String(n).padStart(2, "0");
  el.max = `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
})();

// ------------------------------------------------------- окно подтверждения
// Кнопки живут вне формы, поэтому подключаются один раз при загрузке.
(() => {
  const ok = $("#askOk");
  const cancel = $("#askCancel");
  const input = $("#askWordInput");
  if (ok) ok.onclick = () => askCheck();
  if (cancel) cancel.onclick = () => askClose(false);
  if (input) {
    input.onkeydown = (ev) => {
      if (ev.key === "Enter") { ev.preventDefault(); askCheck(); }
      if (ev.key === "Escape") { ev.preventDefault(); askClose(false); }
    };
    input.oninput = () => { $("#askError").hidden = true; };
  }
  const modal = $("#askModal");
  if (modal) {
    modal.onclick = (ev) => { if (ev.target === modal) askClose(false); };
  }
  document.addEventListener("keydown", (ev) => {
    if (ev.key === "Escape" && modal && !modal.classList.contains("hidden")) {
      askClose(false);
    }
  });
})();

$$(".tab").forEach((t) => { t.onclick = () => switchView(t.dataset.view); });

// Переключателя режима портрета больше нет: обе стороны сравнения едут
// в одном ответе, а таблица «без тестов / с тестами» показывает их сразу.

// Кнопки «Импорт из файла» и «Экспорт всех» убраны из вкладки «Семья» по
// решению владельца: переносить анкеты между устройствами мешает импорт
// JSON, а отдельная анкета скачивается кнопкой «Скачать» в её карточке.
// Обработчиков больше нет — вместе с разметкой (#importFile, #exportAll).

// ------------------------------------------------- полный доступ (ко всем тестам)

// Переключатель — только вид карточек у владельца: сервер и так отдаёт ему
// все тесты. Раньше он назывался «Полный доступ» и включал тесты через
// localStorage — это обходилось одной строкой в консоли браузера.
function paintMasterToggle() {
  const b = $("#masterToggle");
  if (!b) return;
  const on = !!state.showAllTests;
  b.textContent = on ? "🔓 Все тесты" : "🔒 По возрасту";
  b.classList.toggle("on", on);
  b.title = on
    ? "Показаны все тесты: и взрослые, и школьные"
    : "Показаны только тесты своей возрастной группы";
}

const masterBtn = $("#masterToggle");
if (masterBtn) {
  masterBtn.onclick = () => {
    state.showAllTests = !state.showAllTests;
    localStorage.setItem("kl-alltests", state.showAllTests ? "1" : "0");
    paintMasterToggle();
    if (window.Tests) window.Tests.render();
  };
  paintMasterToggle();
}

// ---------------------------------------------------------------- professions

const PROF_COLORS = ["#38bdf8", "#84cc16", "#eab308", "#f97316", "#ef4444",
                     "#a78bfa", "#06b6d4", "#ec4899", "#14b8a6", "#f43f5e"];

let profMatchesAll = [];  // all matches for filtering
let profShown = [];       // currently rendered subset (for modal lookup)

// Фильтр по направлению: "" — все.
// profDirScore — оценка направления по типовому профилю (directions_match),
// а не максимум по профессиям: максимум растёт с числом профессий в
// направлении (267 инженерных против 12 «красоты») и перекашивал меню.
let profDir = "";
let profDirScore = {};
let profDirList = [];
let profDirTop = [];  // топ направлений для блока «Твои направления»
// Расхождение «дата против ответов» (П8): приходит с сервера, null — если
// тестов нет или топ-3 направлений в двух чтениях совпали.
let profDirSplit = null;
// Слои расходятся (П10): сервер отдаёт agreement_low, список при этом
// короче — длинный список из несогласованных слоёв читается как точность.
let profAgreementLow = false;
// Полный каталог за кнопкой (П9): по умолчанию — начало списка.
let profShowAll = false;

// Семейства профессий внутри направления: кнопки показываются сразу после
// выбора направления (отдельного режима «Каталог» больше нет). В данных
// каталога поля семейства пока нет, поэтому профессия попадает в семейство
// по первому совпадению ключевого слова в названии (сверху вниз).
let profFam = "";
const PROF_FAMILIES = {
  it: [
    { name: "Безопасность", words: ["кибербезопасн", "информационной безопасности", "информационной безопасн"] },
    { name: "Тестирование", words: ["тестировщик", "qa", "тестирован"] },
    { name: "Данные и аналитика", words: ["data", "аналитик", "analyst", "ml", "машинн", "dwh", "bi-", "prompt"] },
    { name: "Инфраструктура и сети", words: ["devops", "sre", "системный администратор", "сетевой", "администратор баз данных", "системный инженер", "технической поддержки", "сопровождению crm", "консультант sap", "оператор пк", "it-инфраструктуры"] },
    { name: "Управление и продукт", words: ["архитектор", "tech lead", "руководитель", "директор", "гейм-дизайнер", "нарративный дизайнер", "технический писатель"] },
    { name: "Разработка", words: ["разработчик", "программист", "sql-", "unity", "unreal"] },
  ],
  science: [
    { name: "Точные науки", words: ["физик", "астроном", "математик", "статистик", "химик"] },
    { name: "Науки о жизни", words: ["биолог", "биохимик", "биоинформат", "эколог"] },
    { name: "Исследования и лаборатория", words: ["научный сотрудник", "исследователь", "лаборант", "аспирант", "научный журналист", "research"] },
  ],
  engineering: [
    { name: "Охрана труда и качество", words: ["охране труда", "охраны труда", "отк", "контроля качества", "по качеству", "метролог", "сертификации", "эколог"] },
    { name: "Транспорт и автосервис", words: ["авто", "авиатехник", "сервисн", "бытовой техники", "компьютерный мастер", "приёмщик", "приемщик", "кузовн", "монтер пути"] },
    { name: "Строительство и проектирование", words: ["строител", "прораб", "проектировщик", "архитектор", "геодезист", "кадастров", "сметчик", "пто", "строительного контроля", "строительного проекта", "строительного участка", "овк", "эксплуатации зданий", "ландшафтн", "градостроител", "отделочник", "штукатур", "маляр", "каменщик", "бетонщик", "арматурщик", "монтажник", "сантехник", "столяр", "промышленный альпинист", "дорожный рабочий", "машинист крана", "стропальщик", "картограф"] },
    { name: "Энергетика и электроника", words: ["энергетик", "электрик", "электронщик", "кипиа", "слаботочн", "котельной", "кочегар"] },
    { name: "Добыча и геология", words: ["геолог", "горн", "буров", "бурильщик", "шахт", "взрывник", "рудник", "дробильщик"] },
    { name: "Производство и механика", words: ["конструктор", "механик", "технолог", "наладчик", "оператор станков", "токарь", "фрезеровщик", "слесарь", "сварщик", "газорезчик", "термист", "формовщик", "штамповщик", "шлифовщик", "сверловщик", "печатник", "оператор производственной линии", "цеха", "производственного отдела", "планированию производства", "планирования производства", "технологического отдела", "конструкторского отдела", "швея", "портной", "транспортировщик", "инженер-химик"] },
    { name: "Управление производством", words: ["главный инженер", "директор", "начальник", "руководитель"] },
  ],
  medicine: [
    { name: "Стоматология", words: ["стоматолог"] },
    { name: "Психология и психическое здоровье", words: ["психолог", "психотерапевт", "психиатр"] },
    { name: "Фармация", words: ["фармацевт", "провизор", "фармаколог", "аптек"] },
    { name: "Питание и реабилитация", words: ["диетолог", "нутрициолог", "реабилитолог", "физиотерапевт", "лфк"] },
    { name: "Сестринское дело и уход", words: ["медсестра", "медицинская сестра", "медицинский брат", "фельдшер", "санитар", "рентген-лаборант", "ассистент врача", "лаборант"] },
    { name: "Ветеринария", words: ["ветеринар"] },
    { name: "Управление и организация", words: ["главный врач", "директор медицинского", "заведующий отделением", "врач-методист", "статистик"] },
    { name: "Врачи", words: ["врач", "хирург", "терапевт"] },
  ],
  management: [
    { name: "Клиенты и продажи", words: ["продаж", "клиент", "account"] },
    { name: "Проекты и продукт", words: ["проект", "продукт", "scrum", "методолог"] },
    { name: "Руководство компанией", words: ["директор", "предприниматель", "консультант по стратегии"] },
    { name: "Персонал", words: ["hr", "рекрутер"] },
    { name: "Офис и администрирование", words: ["офис", "секретарь", "делопроизводител", "архивар", "административно-хозяйственного", "помощник", "ассистент"] },
    { name: "Безопасность", words: ["безопасност"] },
  ],
  finance: [
    { name: "Бухгалтерия", words: ["бухгалтер"] },
    { name: "Налоги и аудит", words: ["аудитор", "налог"] },
    { name: "Инвестиции и рынки", words: ["инвест", "трейдер", "брокер", "биржев", "риск"] },
    { name: "Банки и кредит", words: ["кредит", "андеррайтер", "кассир-операционист", "взыскани"] },
    { name: "Страхование", words: ["страхован"] },
    { name: "Аналитика и экономика", words: ["аналитик", "экономист", "экономического", "оценщик", "ценообразован", "финансовый контролер"] },
    { name: "Управление финансами", words: ["финансовый директор", "казначей", "финансовый менеджер", "начальник финансового"] },
  ],
  law: [
    { name: "Адвокатура", words: ["адвокат"] },
    { name: "Суд и нотариат", words: ["судь", "нотариус", "судебн"] },
    { name: "Правоохранительные органы", words: ["правоохранительн"] },
    { name: "Юристы и консультанты", words: ["юрист", "юридического", "юрисконсульт"] },
  ],
  education: [
    { name: "Дошкольное и воспитание", words: ["воспитател", "логопед", "дефектолог", "педагог-психолог", "дополнительного образования", "куратор", "тьютор", "тренер", "няня"] },
    { name: "Методика и управление", words: ["методист", "директор учебн", "руководитель лаборатории"] },
    { name: "Языки и репетиторство", words: ["язык", "репетитор"] },
    { name: "Школа и вуз", words: ["учител", "преподавател", "профессор", "библиотек"] },
    { name: "Наука и биология", words: ["биолог", "биотехнолог", "микробиолог"] },
  ],
  arts: [
    { name: "Продюсирование", words: ["продюсер"] },
    { name: "Слово и медиа", words: ["писател", "сценарист", "журналист", "корреспондент", "редактор", "корректор", "переводчик"] },
    { name: "Сцена и музыка", words: ["музыкант", "композитор", "актер", "актёр", "актриса", "режисс", "хореограф", "танцор", "диктор", "ведущий", "артист", "аниматор"] },
    { name: "Визуальное искусство и медиа", words: ["художник", "иллюстратор", "фотограф", "видеограф", "видеомонтаж", "видеооператор", "ретушер", "звуко"] },
    { name: "Музеи и мода", words: ["модель", "костюмер", "музейный", "искусствовед"] },
  ],
  design: [
    { name: "Медиа и коммуникации", words: ["журналист", "корреспондент", "копирайтер", "контент-менеджер", "pr-менеджер", "связи с общественностью", "фотожурналист"] },
    { name: "Интерьеры и предметы", words: ["интерьер", "декоратор", "мебели", "промышленный дизайнер", "ландшафт"] },
    { name: "Мода", words: ["одежд"] },
    { name: "Цифровой дизайн", words: ["ux", "ui", "веб-дизайнер", "моушн", "презентаций", "коммуникационный", "3d-", "визуальным эффектам", "аниматор", "2d-"] },
    { name: "Графика и полиграфия", words: ["графическ", "иллюстратор", "полиграфическ", "верстальщик", "арт-директор"] },
  ],
  marketing: [
    { name: "Digital и реклама", words: ["smm", "таргетолог", "контекстолог", "интернет-маркетолог", "digital", "seo", "email", "веб-аналитик", "трафик", "рекламн", "по рекламе", "промо", "сторис", "event", "медиапланирован"] },
    { name: "PR и коммуникации", words: ["pr", "gr-", "коммуникац", "пресс-служб", "комьюнити"] },
    { name: "Контент", words: ["контент", "копирайтер"] },
    { name: "Аналитика", words: ["аналитик"] },
    { name: "Стратегия и бренд", words: ["маркетолог", "бренд", "директор", "руководитель", "трейд"] },
  ],
  sales: [
    { name: "Клиентский сервис", words: ["call-центр", "поддержк", "пункта выдачи"] },
    { name: "Закупки и маркетплейсы", words: ["закуп", "категорийн", "товаровед", "маркетплейс", "приемщик", "приёмщик"] },
    { name: "Недвижимость и туризм", words: ["недвижимост", "туризм"] },
    { name: "Розница", words: ["розничн", "магазин", "продавец", "консультант в розничной", "мерчандайзер", "супервайзер"] },
    { name: "Опт и B2B", words: ["продаж", "ключев", "партнер", "клиент", "региональн", "торговый представител", "медицинский представитель"] },
  ],
  logistics: [
    { name: "Склад", words: ["склад", "кладовщик", "комплектовщик", "грузчик", "упаковщик", "фасовщик", "маркировщик"] },
    { name: "Транспорт и доставка", words: ["водител", "курьер", "экспедитор", "пилот", "бортинженер", "бортпроводник", "машинист", "капитан", "матрос", "кондуктор", "железнодорожн", "путей", "поезд", "станции", "почт"] },
    { name: "Управление логистикой", words: ["логист", "диспетчер", "таможен", "вэд", "закуп", "транспортн", "тендер", "руководитель", "директор"] },
  ],
  construction: [
    { name: "Проектирование и сметы", words: ["архитектор", "проектировщик", "сметчик"] },
    { name: "Строительство", words: ["прораб", "строител", "отделочник", "эксплуатации зданий"] },
    { name: "Недвижимость", words: ["риелтор", "недвижимост"] },
  ],
  agriculture: [
    { name: "Растениеводство и агрономия", words: ["агроном", "агрохим", "садовник", "мелиоратор", "эколог"] },
    { name: "Животноводство и ветеринария", words: ["зоотехник", "ветеринар", "кинолог"] },
    { name: "Лес и охота", words: ["лесник", "охотовед", "егерь", "лесного хозяйства"] },
    { name: "Техника и управление", words: ["механизатор", "тракторист", "руководитель"] },
  ],
  security: [
    { name: "Полиция и следствие", words: ["полицейск", "мвд", "участков", "дпс", "дознавател", "следовател", "оперативн", "миграционн", "фсин", "пристав"] },
    { name: "Спасатели и пожарные", words: ["спасател", "пожарн", "мчс", "чс"] },
    { name: "Охрана", words: ["охранник", "телохранитель", "начальник охраны"] },
    { name: "Розыск и безопасность", words: ["детектив", "криминалист", "разведданных", "безопасн"] },
    { name: "Военная служба", words: ["военн"] },
    { name: "Госслужба", words: ["фнс"] },
  ],
  hospitality: [
    { name: "Кулинария", words: ["повар", "кондитер", "пекарь", "сомелье", "бариста"] },
    { name: "Туризм и развлечения", words: ["тур-менеджер", "туроператор", "гид", "экскурсовод", "аттракцион", "билетер", "билетёр"] },
    { name: "Гостиницы", words: ["отель", "гостиниц", "горничн", "дворецк", "кастелян", "консьерж", "гардеробщик", "администратор"] },
    { name: "Обслуживание и сервис", words: ["официант", "бармен", "няня", "выгульщик", "флорист", "тайный покупатель", "уборщик", "дворник", "разнорабочий", "химчистк", "почтовой", "почтальон", "библиотекарь", "заправщик"] },
  ],
  social: [
    { name: "Обучение и развитие", words: ["обучени", "l&d", "бизнес-тренер", "тренер"] },
    { name: "Психология", words: ["психолог"] },
    { name: "Социальная работа", words: ["социальный работник"] },
    { name: "HR и подбор", words: ["hr", "персонал", "подбор", "рекрутер", "кадров", "компенсац", "табельщик"] },
    { name: "Ассистенты", words: ["помощник", "ассистент", "секретарь", "ресечер"] },
  ],
  sports: [
    { name: "Здоровье и восстановление", words: ["спортивный врач", "адаптивной", "реабилитолог", "лфк", "массажист"] },
    { name: "Тренерство", words: ["тренер", "фитнес"] },
    { name: "Спорт и судейство", words: ["спортсмен", "судья", "арбитр", "спортивный менеджер"] },
  ],
  culinary: [
    { name: "Кондитерская и пекарня", words: ["кондитер", "пекарь", "сметанодел", "технолог пищевой"] },
    { name: "Напитки", words: ["бариста", "бармен", "сомелье"] },
    { name: "Ресторан и сервис", words: ["директор ресторана", "менеджер ресторана", "официант", "хостес", "ресторана быстрого питания"] },
    { name: "Кухня", words: ["повар", "су-шеф", "шеф-повар", "пиццамейкер", "кальян", "мойщик посуды", "обвальщик", "мясник"] },
  ],
  beauty: [
    { name: "Волосы и макияж", words: ["парикмахер", "визажист", "стилист", "бровист", "лешмейкер"] },
    { name: "Ногти и косметология", words: ["ногтев", "косметолог", "лазерн"] },
    { name: "Тату и боди-арт", words: ["тату"] },
  ],
};
function profFamilyOf(name, dir) {
  const low = name.toLowerCase();
  const fams = PROF_FAMILIES[dir] || [];
  for (const f of fams) {
    if (f.words.some((w) => low.includes(w))) return f.name;
  }
  return "Другие";
}


const AXIS_RU_SHORT = {
  structure: "Структура", analysis: "Анализ", creativity: "Творчество",
  communication: "Общение", leadership: "Лидерство", empathy: "Эмпатия",
  risk: "Скорость и риск", detail: "Точность", autonomy: "Самостоятельность",
  learning: "Обучаемость", stability: "Устойчивость", physical: "Движение",
};

// Название профессии для показа. Для не-русского языка берём английское
// название из O*NET (name_en), если оно есть; ключ профессии всегда m.name.
function profTitle(m) {
  const lang = window.i18n ? window.i18n.lang : "ru";
  return (lang !== "ru" && m && m.name_en) ? m.name_en : (m ? m.name : "");
}

// Дубли профессий (П6): одно и то же, записанное в каталоге разными словами
// («Frontend-разработчик» и «Программист-разработчик (Frontend)»). Сервер
// отдаёт группе её каноническое имя в поле `group`; здесь список сворачивается
// в одну карточку, чтобы человек не читал одну и ту же профессию дважды.
// Лучший член — заголовок карточки, остальные прячутся за «N названий».
function groupProfMatches(rows) {
  const byGroup = new Map();
  rows.forEach((m) => {
    const g = m.group || m.name;
    const cur = byGroup.get(g);
    if (!cur) byGroup.set(g, { best: m, members: [m] });
    else cur.members.push(m);
  });
  return [...byGroup.values()].map((g) => {
    const scores = g.members.map((m) => m.score);
    const best = g.members.reduce((a, b) => (b.score > a.score ? b : a), g.best);
    return { ...best,
      members: g.members.map((m) => m.name),
      count: g.members.length,
      low: Math.min(...scores),
      high: Math.max(...scores) };
  });
}

// Процент — это похожесть формы профиля на форму требований, а не «доля
// требуемого»: 50 % значит «нейтрально» (профиль не похож на требования и
// не противоположен им), а не «половина подходит». Это объясняют подсказка
// (title) у карточки и текст на странице «Профессии».

// П3: в списке — словесная метка и полоса, само число живёт в карточке.
// Основание — замер П12 (`tools/check_match_stability.py`): при шатании
// ответов теста на ±1 балл набор топ-20 держится (17–20 из 20), но разброс
// процента — до 1 балла, а между чтениями «по дате» и «с тестами» — до 7;
// позиция 1 и позиция 17 меняются местами. Число такой разброс не
// выдерживает, порядок внутри верхушки тем более.
//
// Пороги меток — по шкале похожести, а не по рангу: 50 — нейтрально,
// потолок 97. Верхушка каталога лежит в 80…92, медиана — 55.
const PROF_PAGE = 10;
const SCORE_LABELS = [[80, "очень близко"], [65, "близко"], [50, "нейтрально"],
                      [0, "скорее не про тебя"]];

function scoreLabel(score) {
  for (const [min, text] of SCORE_LABELS) {
    if (score >= min) return text;
  }
  return "нейтрально";
}

// П3: «из чего сложилось» — вклад двух источников процента. Процент подбора
// складывается из похожести формы по осям и похожести по интересам
// (`RIASEC_WEIGHT` в `core/professions.py`); без теста интересов итог идёт
// только по осям, и тогда второго слагаемого нет вовсе.
//
// Это доли **в процентах**, а не веса слоёв анкеты: там символы весят 1.0,
// тесты 0.25 (`core/traits.py`). Смешивать эти две шкалы в одной строке было
// бы обманом — человек прочитал бы «20 %» как «тесты почти не важны».
function scoreSource(m) {
  if (m.riasec_score == null) {
    return "Считано по дате рождения, имени и матрице: тестов интересов ещё нет.";
  }
  const total = (m.axes_score == null ? 0 : m.axes_score) + m.riasec_score;
  if (!total) return "";
  const axesPct = Math.round(((m.axes_score || 0) / total) * 100);
  return `Из чего сложилось: похожесть формы профиля ~${axesPct} %, `
    + `тест интересов ~${100 - axesPct} %. `
    + `Тесты — состояние на сегодня, их можно пересдать.`;
}

function renderProfMatches(matches) {
  const box = $("#profTop");
  profShown = groupProfMatches(matches);
  // П9: первый экран — начало списка, полный каталог за кнопкой. 1129
  // карточек подряд не читаются: человек уходит в поиск или в направление.
  // Слайс сохраняет индексы, поэтому `data-idx` остаётся индексом в
  // `profShown` и клик по карточке не съезжает.
  const rows = profShowAll ? profShown : profShown.slice(0, PROF_PAGE);
  if (!profShown.length) {
    box.innerHTML = "<div class=\"empty\">Нет совпадений</div>";
    return;
  }
  // Слои расходятся (П10): список короткий и это гипотеза, а не вывод.
  const caution = profAgreementLow
    ? `<div class="profAgreement">Слои описывают тебя по-разному, поэтому список короткий. Считай его гипотезой: сверяйся с тем, откликается ли само.</div>`
    : "";
  const more = !profShowAll && profShown.length > PROF_PAGE
    ? `<button type="button" class="profMore" id="profMoreBtn">Показать все ${profShown.length}</button>`
    : "";
  box.innerHTML = caution + rows.map((m, i) => {
    const color = PROF_COLORS[i % PROF_COLORS.length];
    // Полоса рисует честный процент. Раньше шкала начиналась с 50
    // ((score-50)/50), из-за чего все профессии до 50% выглядели нулевыми:
    // значение было в подписи, но не в полосе.
    const bar = Math.max(0, Math.min(100, m.score));
    // Дубли: одно и то же под разными названиями. Процент — у лучшего члена,
    // остальные лежат за «N названий»: карточка одна, а список честный.
    const variants = m.count > 1
      ? `<details class="profVariants">
           <summary class="profVarCap">${m.count} названия одной профессии · ${m.low}–${m.high}%</summary>
           <div class="profChips">${m.members.map((n) =>
             `<button type="button" class="chip profVarBtn" data-prof="${esc(n)}">${esc(n)}</button>`).join("")}</div>
         </details>`
      : "";
    return `<div class="profMatch" data-idx="${i}" title="Похожесть формы профиля на форму требований профессии: ${m.score} %. Отклонения от личного среднего. 100 % — полное совпадение, 50 % — нейтрально (не похоже и не противоположно), 0 % — противоположность. Это не доля требований, которую человек закрывает. Точное число — в карточке профессии.">
      <div class="profMatchHead">
        <span class="profLabel" style="color:${color}">${scoreLabel(m.score)}</span>
        <span class="profName">${esc(profTitle(m))}</span>
      </div>
      <div class="profBar"><i style="width:${bar}%;background:${color}"></i></div>
      ${variants}
    </div>`;
  }).join("") + more;
}

// ---------------------------------------------------------------- профессии:
// модалка с деталями и скрытым деревом роста.
// Дерево подгружается лениво: строится один раз на сервере и кэшируется.

// ---------- каталог «направление → семейство» ----------
// Семейства рисуются сразу после выбора направления: выбрал направление —
// под фильтром появились его кнопки. Карточки профессий остаются прежними
// (модалка, дерево роста).
function paintCatalog() {
  const fam = $("#profFamPick");
  if (!fam) return;
  if (!profDir) { fam.hidden = true; fam.innerHTML = ""; return; }
  const fams = PROF_FAMILIES[profDir] || [];
  if (!fams.length) { fam.hidden = true; fam.innerHTML = ""; return; }
  // Считаем по уже загруженным совпадениям: счётчики показывают, сколько
  // профессий направления попадёт в каждое семейство. Считаем по группам
  // (каноническим именам): дубли одного названия не должны считаться дважды.
  const seen = new Set();
  const names = [];
  profMatchesAll.filter((m) => m.direction === profDir)
    .forEach((m) => {
      const g = m.group || m.name;
      if (seen.has(g)) return;
      seen.add(g);
      names.push(g);
    });
  const counts = {};
  names.forEach((n) => { const f = profFamilyOf(n, profDir); counts[f] = (counts[f] || 0) + 1; });
  const chip = (label, famId, count) =>
    `<button type="button" class="chip${profFam === famId ? " on" : ""}" data-fam="${esc(famId)}">${esc(label)} <b>${count}</b></button>`;
  fam.innerHTML = [chip("Все", "", names.length)]
    .concat(fams.map((f) => chip(f.name, f.name, counts[f.name] || 0)))
    .join("");
  fam.hidden = false;
}

$("#profFamPick").addEventListener("click", (e) => {
  const chip = e.target.closest(".chip");
  if (!chip) return;
  profFam = chip.dataset.fam;
  paintCatalog();
  filterProfessions();
});

const RIASEC_SHORT = {
  R: "Реалист", I: "Исследователь", A: "Художник",
  S: "Помощник", E: "Организатор", C: "Систематизатор",
};

function profTreeHtml(t) {
  if (!t) return "";
  const row = (key, val, extra) => `
    <div class="ptreeRow${extra ? " isNow" : ""}">
      <span class="ptreeKey">${key}</span><span class="ptreeVal">${val}</span>
    </div>`;
  // Процент есть только у ролей из соседства по каталогу: у смежных
  // профессий O*NET процента не считает, и «—» там честнее пустого 0.
  const chips = (list) => (list || [])
    .map((a) => `<button class="ptreeChip" data-prof="${esc(a.name)}">${esc(a.name)}${
      a.score == null ? "" : ` <i>${a.score}%</i>`}</button>`)
    .join("");

  return `
    <div class="ptree">
      ${row("старт", (t.start || []).map(esc).join(" · ") || "—")}
      ${row("вы здесь", esc(t.now), true)}
      ${row("рост", (t.up || []).map(esc).join(" · ") || "—")}
    </div>
    ${(t.lateral || []).length
      ? `<div class="ptreeGroup"><span class="ptreeCap">Рядом в этом направлении</span><div>${chips(t.lateral)}</div></div>`
      : ""}
    ${(t.similar || []).length
      ? `<div class="ptreeGroup"><span class="ptreeCap">Похожий склад в других сферах</span><div>${chips(t.similar)}</div></div>`
      : ""}
    ${(t.next || []).length
      ? `<div class="ptreeGroup"><span class="ptreeCap" title="Соседние профессии из базы Минтруда (O*NET Related Occupations): те, куда переходят чаще всего.">Соседние профессии</span><div>${chips(t.next)}</div></div>`
      : ""}
    ${profWorkHtml(t)}`;
}

// Чем заняты в профессии по данным O*NET. Показываем деятельность и
// навыки; способности и знания не показываем: «Far Vision» или
// «Oral Comprehension» человек читает как диагноз, а не как описание работы.
// Заголовки разведены с блоком обязанностей выше: «что делаете каждый день»
// — это обязанности из каталога, а здесь — данные базы Минтруда США
// (O*NET) о том, из чего работа состоит и что нужно уметь. Два блока с
// одинаковым вопросом человек читает как одно и то же, сказанное дважды.
const PROF_WORK_TITLES = [
  ["activities", "Из чего состоит работа"],
  ["skills", "Что нужно уметь"],
];

// Названия элементов приходят с сервера уже по-русски и с оригиналом в
// скобках (`onet_ru_label` в core/professions.py): по-русски человек читает,
// по английскому находит курс или вакансию.
function profWorkHtml(t) {
  return PROF_WORK_TITLES
    .filter(([key]) => (t[key] || []).length)
    .map(([key, title]) => `
      <div class="ptreeGroup"><span class="ptreeCap">${title}</span>
        <div class="profChips">${t[key].map((x) => `<span class="chip">${esc(x)}</span>`).join("")}</div>
      </div>`)
    .join("");
}

async function loadProfTree(name, slot) {
  if (!slot || slot.dataset.loaded) return;
  slot.innerHTML = '<div class="ptreeLoading">строю дерево…</div>';
  try {
    const t = await api.get(`/api/professions/tree?name=${encodeURIComponent(name)}`);
    slot.innerHTML = profTreeHtml(t);
    slot.dataset.loaded = "1";
  } catch (e) {
    slot.innerHTML = `<div class="ptreeLoading">не получилось: ${esc(e.message)}</div>`;
  }
}

// Условия работы: полоса — профессия, метка — человек.
const COND_ORDER = ["team_solo", "freedom_regulation", "risk_stability", "publicity", "structure_pref",
  "motive_service", "motive_status", "motive_knowledge", "motive_money",
  "motive_creation", "motive_challenge", "motive_lifestyle"];

function condRowHtml(key, profVal, youVal, meta) {
  const pv = Math.max(0, Math.min(100, profVal));
  const yv = Math.max(0, Math.min(100, youVal));
  const tip = meta && meta.low ? `${meta.low} ↔ ${meta.high}` : "";
  return `<div class="condRow" title="${esc(tip)}">
    <span class="condName">${esc((meta && meta.name) || key)}</span>
    <span class="condTrack"><i class="condFill" style="width:${pv}%"></i><b class="condYou" style="left:${yv}%"></b></span>
    <span class="condVal">${Math.round(pv)} / ${Math.round(yv)}</span>
  </div>`;
}

async function loadProfConditions(name, slot) {
  if (!slot || slot.dataset.loaded) return;
  slot.innerHTML = '<div class="ptreeLoading">считаю условия…</div>';
  try {
    const d = await api.get(`/api/professions/conditions?profile=${state.profileId}&name=${encodeURIComponent(name)}`);
    if (!d.available) {
      slot.innerHTML = '<div class="ptreeLoading">Недостаточно данных: нужны якоря Шейна, Big Five или матрица судьбы.</div>';
      return;
    }
    const rows = COND_ORDER
      .filter((k) => d.person && d.person[k] != null && d.prof && d.prof[k] != null)
      .map((k) => condRowHtml(k, d.prof[k], d.person[k], (d.axes || {})[k]))
      .join("");
    // Условия — описание среды, а не процент подбора: показываем, сколько
    // шкал совпало, и полосы «профессия / вы». Сводного процента нет —
    // раньше он смешивался с подбором и у 645 из 1194 профессий опирался
    // на догадку по названию.
    const conf = d.confidence < 0.99 ? ` · разметка по названию, уверенность ${Math.round(d.confidence * 100)}%` : "";
    slot.innerHTML = `
      <div class="condHead">Совпало шкал: <b>${d.matched} из ${d.total}</b>${conf}</div>
      <div class="condLegend"><span><i></i> профессия</span><span><b></b> вы</span></div>
      <div class="condList">${rows}</div>`;
    slot.dataset.loaded = "1";
  } catch (e) {
    slot.innerHTML = `<div class="ptreeLoading">не получилось: ${esc(e.message)}</div>`;
  }
}

// Карточка профессии: список приходит лёгким (`slim=1`, П11 — 1129
// профессий без duties и разбивок это 200 КБ вместо 1.16 МБ), а детали
// грузятся по одному запросу на открытую карточку и запоминаются.
const profCardCache = {};

function loadProfCard(name) {
  if (profCardCache[name]) return Promise.resolve(profCardCache[name]);
  return api.get(`/api/professions/compare?profile=${state.profileId}&name=${encodeURIComponent(name)}`
    + `&tests=${profTestsParam()}`)
    .then((m) => { profCardCache[name] = m; return m; });
}

// Кэш живёт до конца сессии, но смена режима «по дате / с тестами» меняет
// проценты — при переключении он очищается.
function clearProfCardCache() {
  for (const k of Object.keys(profCardCache)) delete profCardCache[k];
}

function showProfModal(m) {
  const modal = $("#profModal");
  const body = $("#profModalBody");
  if (!modal || !body) return;

  // Деталей в лёгкой строке нет — открываем карточку и грузим их.
  if (!m.axes_breakdown) {
    modal.classList.remove("hidden");
    body.innerHTML = `<h3 class="profModalTitle">${esc(profTitle(m))}</h3>
      <div class="profModalMeta">
        <span class="chip" style="color:#38bdf8">похожесть ${m.score}%</span>
        ${m.direction_name ? `<span class="chip">${esc(m.direction_name)}</span>` : ""}
      </div>
      <div class="ptreeLoading">загружаю детали…</div>`;
    loadProfCard(m.name)
      .then((full) => { if (m.name === full.name) showProfModal(full); })
      .catch((err) => {
        const s = body.querySelector(".ptreeLoading");
        if (s) s.textContent = "не получилось: " + err.message;
      });
    return;
  }

  const dir = m.direction_name || m.direction || "";
  // П16: обязанности от роли — «что делаете каждый день», а шаблон
  // направления — честно «что обычно делают в такой сфере»: выдавать
  // шаблон за описание конкретной работы нельзя.
  const dutiesTitle = m.duties_source === "role"
    ? "Что делаете каждый день" : "Что обычно делают в такой сфере";
  const duties = (m.duties || []).length
    ? `<div class="profModalSection"><h4>${dutiesTitle}</h4>
         <ul>${m.duties.map((d) => `<li>${esc(d)}</li>`).join("")}</ul></div>`
    : "";
  // Уровень входа (Job Zone) в карточке не показываем (П15): это чужая мера
  // O*NET, к нашему расчёту она не относится.
  // Требования рисуются полосами: так видно форму профессии, а не список цифр.
  const axes = Object.entries(m.axes_breakdown || {})
    .sort((a, b) => b[1] - a[1])
    .slice(0, 6)
    .map(([k, v]) => `<div class="profAxisRow">
        <span class="profAxisName">${AXIS_RU_SHORT[k] || k}</span>
        <span class="profAxisBar"><i style="width:${Math.max(0, Math.min(100, v))}%"></i></span>
        <span class="profAxisVal">${v}%</span></div>`)
    .join("");
  const riasec = Object.entries(m.riasec_breakdown || {})
    .sort((a, b) => b[1] - a[1])
    .slice(0, 3)
    .map(([k, v]) => `<span class="chip">${RIASEC_SHORT[k] || k}: <b>${v}%</b></span>`)
    .join("");

  body.innerHTML = `
    <h3 class="profModalTitle">${esc(profTitle(m))}</h3>
    <div class="profModalMeta">
      <span class="chip" style="color:#38bdf8" title="Похожесть формы профиля на форму требований. 50 % — нейтрально, а не половина. 100 % не бывает: потолок 97 %.">похожесть ${m.score}%</span>
      ${dir ? `<span class="chip">${esc(dir)}</span>` : ""}
      <span class="chip">оси ${m.axes_score}%${m.riasec_score == null ? "" : ` · interests ${m.riasec_score}%`}</span>
    </div>
    ${scoreSource(m) ? `<div class="profSource">${esc(scoreSource(m))}</div>` : ""}
    ${duties}
    <div class="profModalSection"><h4>Что здесь ценится</h4>
      <div class="profModalAxes">${axes}</div></div>
    ${riasec ? `<div class="profModalSection"><h4>Кому подходит по интересам</h4>
      <div class="profChips">${riasec}</div></div>` : ""}
    <div class="profModalSection">
      <h4>Условия работы</h4>
      <div class="condSlot" data-prof="${esc(m.name)}"></div>
    </div>
    <details class="profTree">
      <summary>Как расти в профессии</summary>
      <div class="ptreeSlot" data-prof="${esc(m.name)}"></div>
    </details>`;

  modal.classList.remove("hidden");
  const condSlot = body.querySelector(".condSlot");
  if (condSlot) loadProfConditions(m.name, condSlot);

  // Дерево грузим только когда его реально развернули.
  const det = body.querySelector(".profTree");
  const slot = body.querySelector(".ptreeSlot");
  if (det && slot) {
    det.addEventListener("toggle", () => {
      if (det.open) loadProfTree(m.name, slot);
    }, { once: false });
  }
}

function closeProfModal() {
  const modal = $("#profModal");
  if (modal) modal.classList.add("hidden");
}

if ($("#profTop")) {
  $("#profTop").addEventListener("click", (e) => {
    // Клик по названию-дублю открывает карточку этого названия, а не группы:
    // у человека может быть своё мнение про конкретное название.
    const varBtn = e.target.closest(".profVarBtn");
    if (varBtn) {
      const row = profMatchesAll.find((x) => x.name === varBtn.dataset.prof);
      if (row) showProfModal(row);
      return;
    }
    // Разворот «N названий» — это не открытие карточки.
    if (e.target.closest(".profVariants")) return;
    // «Показать все» (П9) — раскрыть каталог, а не открыть карточку.
    if (e.target.closest("#profMoreBtn")) {
      profShowAll = true;
      filterProfessions();
      return;
    }
    const cardEl = e.target.closest(".profMatch");
    if (!cardEl) return;
    const m = profShown[Number(cardEl.dataset.idx)];
    if (m) showProfModal(m);
  });
}

if ($("#profModal")) {
  $("#profModalClose").addEventListener("click", closeProfModal);
  $("#profModal").addEventListener("click", (e) => {
    if (e.target === $("#profModal")) closeProfModal();
  });
  // Клик по роли в дереве открывает её же карточку — по дереву можно ходить.
  $("#profModalBody").addEventListener("click", (e) => {
    const chip = e.target.closest(".ptreeChip");
    if (!chip) return;
    const name = chip.dataset.prof;
    const known = profMatchesAll.find((x) => x.name === name)
      || profShown.find((x) => x.name === name);
    if (known) {
      showProfModal(known);
    } else {
      // Профессия вне текущего среза: берём совпадение по одному имени.
      // Читается так же, как список: тот же режим «по дате / с тестами».
      api.get(`/api/professions/compare?profile=${state.profileId}&name=${encodeURIComponent(name)}`
        + `&tests=${profTestsParam()}`)
        .then((m) => showProfModal(m))
        .catch((err) => { const s = $("#profModalBody .ptreeLoading"); if (s) s.textContent = err.message; });
    }
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") closeProfModal();
  });
}

// Блок «аркан занятости» во вкладке «Профессии»: число из матрицы профиля
// (matrix.labels.career). Сильные стороны, направления и примеры профессий
// показаны в карточке аркана на вкладке «Матрица» — туда и ведём, без
// перехода на отдельную страницу таблицы.
function paintMatrixCareerNote() {
  const el = $("#profMatrixNote");
  if (!el) return;
  const lab = state.profile && state.profile.matrix && state.profile.matrix.labels
    ? state.profile.matrix.labels.career : null;
  if (!lab || !lab.value) { el.hidden = true; el.innerHTML = ""; return; }
  el.innerHTML = `А по матрице судьбы твой аркан занятости —
    <b>${lab.value} · ${esc(lab.name)}</b>. Сильные стороны, направления и
    примеры профессий — <a href="/?show=matrix&spaceArc=${lab.value}">в карточке
    аркана на вкладке «Матрица»</a>`;
  el.hidden = false;
}

// ---------------------------------------------- как читать список профессий
//
// Два чтения одного и того же каталога:
//   * «по дате рождения» — только символические слои (матрица, небо, китайский
//     календарь, имя): они задают направление;
//   * «с учётом тестов» — то же направление плюс коррекция формата
//     и темпа ответами. Тесты — состояние на сегодня, а не диагноз: они
//     отвечают про знакомое и удобное и зависят от настроения.
// Выбор человека сохраняется (careerlab.profTests), как режим портрета.

// Тест интересов (RIASEC) — единственный тест, который заметно меняет
// подбор: остальные (Биг Файв, темперамент, якоря) лишь слегка корректируют
// оси. Без теста интересов два режима дают почти один список — показывать
// одно и то же под двумя названиями нельзя, поэтому «с тестами» выключен.
const RIASEC_KEYS = ["riasec", "riasec_k1", "riasec_k2", "riasec_k0"];

function profileHasInterests() {
  const t = (state.profile && state.profile.tests) || {};
  return RIASEC_KEYS.some((k) => t[k]);
}

function profileHasTests() {
  const t = (state.profile && state.profile.tests) || {};
  return Object.keys(t).length > 0;
}

// Параметр запроса: 1 — считать с тестами, 0 — по дате рождения. Без пройденных
// тестов «с тестами» ничего не меняет, поэтому режим сам падает в «по дате».
function profTestsParam() {
  return (state.profMode && profileHasTests()) ? 1 : 0;
}

// Кнопка «с тестами» без пройденных тестов выключена с подсказкой — так же,
// как у портрета: молчаливо показывать одно и то же под двумя названиями
// нельзя. Подсветка соответствует тому, что реально пришло с сервера.
function paintProfToggle(full) {
  const has = profileHasTests();
  const hasRi = profileHasInterests();
  $$("#profModeToggle button").forEach((b) => {
    const wantTests = b.dataset.mode === "1";
    if (wantTests) {
      b.disabled = !has;
      b.classList.toggle("off", !has);
      b.title = !has
        ? "Сначала пройдите тесты — вкладка «Тесты»"
        : hasRi
          ? "Направление задают символы, тесты дают небольшую поправку: формат и темп"
          : "Без теста интересов поправка небольшая — пройдите тест интересов во вкладке «Тесты»";
    }
    b.classList.toggle("on", wantTests === !!full);
  });
}

$$("#profModeToggle button").forEach((b) => {
  b.onclick = () => {
    state.profMode = b.dataset.mode === "1";
    try { localStorage.setItem("careerlab.profTests", state.profMode ? "1" : "0"); } catch (_) {}
    paintProfToggle(state.profMode);
    initProfessions();
  };
});

async function initProfessions() {
  if (!state.profileId) return;
  paintMatrixCareerNote();
  paintProfToggle(state.profMode);
  const st = $("#profStatus");
  st.textContent = "загрузка";
  st.className = "tag";
  // Пока идёт запрос, старый список (от прежнего профиля или прежнего
  // чтения) не показываем: иначе человек успевает прочитать чужие проценты.
  profMatchesAll = [];
  profDirScore = {};
  profDirTop = [];
  profDirSplit = null;
  profAgreementLow = false;
  profShowAll = false;
  clearProfCardCache();
  const top = $("#profTop");
  if (top) top.innerHTML = '<div class="empty">Считаю…</div>';
  renderProfDirections();
  try {
    // Загружаем весь каталог (все направления и все профессии).
    // `slim=1` — строки без деталей карточки (П11): 200 КБ вместо 1.16 МБ,
    // duties и разбивки по осям приходят по одному запросу на карточку.
    const d = await api.get(`/api/professions/match?profile=${state.profileId}`
      + `&limit=1300&slim=1&tests=${profTestsParam()}`);
    profMatchesAll = (d.matches || []);
    profAgreementLow = Number(d.agreement_low || 0) === 1;

    // Оценка направлений приходит с сервера: похожесть формы профиля на
    // типовой профиль направления (DIRECTION_AXES), а не максимум по его
    // профессиям — тот зависел от размера направления.
    profDirScore = {};
    (d.directions_match || []).forEach((x) => { profDirScore[x.id] = x; });
    profDirTop = (d.directions_match || []).slice(0, 5);
    profDirSplit = d.directions_divergence || null;
    renderProfDirections();
    renderDirMenu(d.directions || []);
    applyDirFilter();

    st.textContent = profMatchesAll.length + " из " + (d.total || profMatchesAll.length);
    st.className = "tag ok";
  } catch (e) {
    $("#profTop").innerHTML = "<div class=\"empty\">Ошибка: " + esc(e.message) + "</div>";
    st.textContent = "ошибка";
    st.className = "tag bad";
  }
}

// Блок «Твои направления»: ответ первого уровня — склад ума → направление,
// а ветвление (профессию) человек выбирает сам. Полоса — оценка направления
// по типовому профилю, без числа: процент направления — не измерение, а
// порядок. Рядом 2–3 профессии-примера из верхушки направления.
function renderProfDirections() {
  const box = $("#profDirections");
  if (!box) return;
  if (!profDirTop.length) {
    box.hidden = true;
    box.innerHTML = "";
    return;
  }
  const wordProf = (n) => {
    const m100 = n % 100, m10 = n % 10;
    if (m100 >= 11 && m100 <= 14) return n + " профессий";
    if (m10 === 1) return n + " профессия";
    if (m10 >= 2 && m10 <= 4) return n + " профессии";
    return n + " профессий";
  };
  const cards = profDirTop.map((d) => {
    const w = Math.max(0, Math.min(100, d.score || 0));
    const ex = profMatchesAll
      .filter((m) => m.direction === d.id)
      .slice(0, 3)
      .map((m) => `<button type="button" class="profDirExBtn" data-prof="${esc(m.name)}">${esc(profTitle(m))}</button>`)
      .join("");
    return `<div class="profDirCard" data-dir="${esc(d.id)}" title="Оценка направления по типовому профилю — не зависит от числа профессий в нём">
      <div class="profDirHead">
        <span class="profDirName">${esc(d.name)}</span>
        <span class="profDirCount">${wordProf(d.count || 0)}</span>
      </div>
      <div class="profDirBar"><i style="width:${w}%;background:${dirColor(w)}"></i></div>
      ${ex ? `<div class="profDirEx">${ex}</div>` : ""}
    </div>`;
  }).join("");
  // Расхождение «дата против ответов» (П8): показываем только когда чтения
  // действительно разошлись — иначе это шум про то, чего нет.
  const split = profDirSplit
    ? `<div class="profDirSplit">${esc(profDirSplit.text)}</div>`
    : "";
  box.innerHTML = `<div class="profDirsCap">Твои направления <span class="profDirsHint">— куда тянет склад ума; профессию внутри выбираете сами</span></div>
    ${split}
    <div class="profDirsGrid">${cards}</div>`;
  box.hidden = false;
}

if ($("#profDirections")) {
  $("#profDirections").addEventListener("click", (e) => {
    const ex = e.target.closest(".profDirExBtn");
    if (ex) {
      const m = profMatchesAll.find((x) => x.name === ex.dataset.prof);
      if (m) showProfModal(m);
      return;
    }
    const card = e.target.closest(".profDirCard");
    if (!card) return;
    profDir = card.dataset.dir || "";
    renderDirMenu(profDirList);
    closeDirMenu();
    applyDirFilter();
  });
}

function filterProfessions() {
  const query = ($("#profSearch").value || "").toLowerCase().trim();
  let filtered = profMatchesAll;
  if (profDir) filtered = filtered.filter(m => m.direction === profDir);
  // Выбранное семейство сужает список. Поля семейства в данных каталога
  // нет, поэтому профессия относится к семейству по ключевому слову
  // в названии (см. PROF_FAMILIES и profFamilyOf). Считаем по группе
  // (каноническому имени): иначе дубли одного названия попадали бы в два
  // разных семейства и счётчики чипов завышались.
  if (profDir && profFam) {
    filtered = filtered.filter(m => profFamilyOf(m.group || m.name, profDir) === profFam);
  }
  if (query) {
    // Поиск по любому члену группы: нашлось одно название — показываем всю
    // группу, иначе человек ищет «iOS-разработчик» и не видит, что это одна
    // и та же профессия, что и «Мобильный разработчик (iOS/Android)».
    const hit = new Set(filtered
      .filter(m => (m.name + " " + (m.name_en || "")).toLowerCase().includes(query))
      .map(m => m.group || m.name));
    if (hit.size) filtered = filtered.filter(m => hit.has(m.group || m.name));
  }
  renderProfMatches(filtered);
}



$("#profSearch").addEventListener("input", () => {
  // Новый запрос — снова с начала списка: «показать все» относилось к
  // прежнему срезу, иначе человек теряет ориентиры в чужом списке.
  profShowAll = false;
  filterProfessions();
});

// Прокрутить к первому результату поиска: на телефоне клавиатура занимает
// пол-экрана, и после ввода слова список остаётся ниже — человек не видит,
// что поиск сработал. Отступ — шапка плюс липкая панель фильтров.
function scrollToProfResults() {
  const box = $("#profTop");
  const first = box && box.querySelector(".profMatch");
  if (!first) return;
  const topbar = parseFloat(getComputedStyle(document.documentElement)
    .getPropertyValue("--topbar-h")) || 0;
  const sticky = $(".profSticky");
  const stickyH = sticky ? sticky.getBoundingClientRect().height : 0;
  const y = first.getBoundingClientRect().top + window.scrollY
    - topbar - stickyH - 12;
  window.scrollTo({ top: Math.max(0, y), behavior: "smooth" });
}

// Enter (на телефоне — «Готово»/«Поиск» на клавиатуре) в поле поиска:
// формы у поля нет, поэтому браузер сам ничего не отправлял и экран не
// опускался к результату. Снимаем фокус — клавиатура уходит.
$("#profSearch").addEventListener("keydown", (e) => {
  if (e.key !== "Enter") return;
  e.preventDefault();
  $("#profSearch").blur();
  profShowAll = false;
  filterProfessions();
  scrollToProfResults();
});

// ------------------------------------------------- фильтр по направлению
//
// Направление оценивается по типовому профилю (directions_match), а не
// максимумом по его профессиям: максимум — статистика, растущая с размером
// выборки, и у 267 инженерных направлений он почти всегда выше, чем у 12
// «красоты», при одном и том же человеке. Оценка направления от размера не
// зависит, поэтому в меню — полоса без числа.
// Сами переменные состояния объявлены выше, рядом с profMatchesAll.

// Цвет — по абсолютной шкале, а не «относительно худшего»: одна и та же
// оценка обязана выглядеть одинаково у разных людей. Оценки направлений на
// живых профилях лежат примерно в 10…80 %, поэтому шкала привязана к этому
// отрезку, иначе все 21 полоса были бы одного цвета.
function dirColor(pct) {
  const t = Math.max(0, Math.min(1, (pct - 10) / 70));
  return `hsl(${(4 + t * 140).toFixed(0)}, 78%, ${(54 + t * 6).toFixed(0)}%)`;
}

function renderDirMenu(directions) {
  profDirList = directions
    .map((d) => {
      const dm = profDirScore[d.id] || {};
      return { id: d.id, name: d.name, count: d.count || 0, score: dm.score || 0 };
    })
    .sort((a, b) => b.score - a.score);

  const menu = $("#profDirMenu");
  const rows = profDirList.map((d) => {
    const w = Math.max(0, Math.min(100, d.score));
    return `
    <div class="dirRow${d.id === profDir ? " on" : ""}" role="option"
         tabindex="-1" data-dir="${esc(d.id)}"
         title="Оценка направления по типовому профилю — от числа профессий в нём не зависит (${d.count})">
      <span class="dirName">${esc(d.name)}</span>
      <span class="dirCount">${d.count}</span>
      <span class="dirBar"><i style="width:${w}%;background:${dirColor(w)}"></i></span>
    </div>`;
  }).join("");
  menu.innerHTML = `<div class="dirRow${profDir ? "" : " on"}" role="option"
        tabindex="-1" data-dir="">
      <span class="dirName">Все направления</span>
      <span class="dirCount">${profMatchesAll.length}</span>
      <span class="dirBar dirBarAll">список</span>
    </div>` + rows;
}

function applyDirFilter() {
  const btn = $("#profDirBtn");
  const lab = btn.querySelector(".dirBtnLab");
  const d = profDirList.find((x) => x.id === profDir);
  lab.textContent = d ? d.name : "Все направления";
  // Смена направления сбрасывает семейство: у каждого своё.
  profFam = "";
  // И полный список: «показать все» относилось к прежнему направлению.
  profShowAll = false;
  paintCatalog();
  filterProfessions();
}

function closeDirMenu() {
  $("#profDirMenu").hidden = true;
  $("#profDirBtn").setAttribute("aria-expanded", "false");
}

$("#profDirBtn").addEventListener("click", (e) => {
  e.stopPropagation();
  const menu = $("#profDirMenu");
  menu.hidden = !menu.hidden;
  $("#profDirBtn").setAttribute("aria-expanded", menu.hidden ? "false" : "true");
});

$("#profDirMenu").addEventListener("click", (e) => {
  const row = e.target.closest(".dirRow");
  if (!row) return;
  profDir = row.dataset.dir || "";
  renderDirMenu(profDirList);
  closeDirMenu();
  applyDirFilter();
});

document.addEventListener("click", (e) => {
  if (!e.target.closest("#profDirPick")) closeDirMenu();
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") closeDirMenu();
});

// ------------------------------------------------- i18n language switch
//
// Кнопка 🌐 в шапке переключает язык: RU → EN → ZH → RU.
// После смены языка перезагружаем страницу, чтобы все тексты обновились.

const LANG_LABELS = { ru: 'RU', en: 'EN', zh: '中文' };
const LANG_NEXT = { ru: 'en', en: 'zh', zh: 'ru' };

function updateLangBtn() {
  const btn = $('#langSwitch');
  if (!btn) return;
  const cur = window.i18n ? window.i18n.lang : 'ru';
  btn.textContent = '🌐 ' + (LANG_LABELS[cur] || 'RU');
}

function initLangSwitch() {
  const btn = $('#langSwitch');
  if (!btn) return;
  
  updateLangBtn();
  
  // i18n.init() асинхронный: к моменту первого вызова язык ещё может быть
  // дефолтным 'ru'. Обновляем кнопку, когда словари реально загрузятся.
  window.addEventListener('langchange', updateLangBtn);
  
  btn.addEventListener('click', async () => {
    const cur = window.i18n ? window.i18n.lang : 'ru';
    const next = LANG_NEXT[cur] || 'en';
    
    if (window.i18n) {
      await window.i18n.switchTo(next);
      // Перезагрузить страницу, чтобы применить переводы везде
      location.reload();
    }
  });
}

// Инициализировать переключатель после загрузки i18n
if (window.i18n) {
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initLangSwitch);
  } else {
    initLangSwitch();
  }
}

// Высота шапки для прилипающей навигации портрета: пересчитываем при
// загрузке, изменении размера окна и переносе строк шапки.
syncTopbarHeight();
window.addEventListener("resize", syncTopbarHeight);
if (window.ResizeObserver) {
  const topbarEl = document.querySelector(".topbar");
  if (topbarEl) new ResizeObserver(syncTopbarHeight).observe(topbarEl);
}
