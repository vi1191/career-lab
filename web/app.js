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

// Аналитика: анонимный номер посетителя в cookie, ни имени, ни IP.
// Отправляем через sendBeacon: он переживает переход на другую страницу
// и не оставляет в журнале оборванных запросов. Если браузер старый —
// обычный fetch, тоже молча.
function track(ev, tab) {
  const payload = JSON.stringify({ ev, tab });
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

const state = {
  profileId: localStorage.getItem("careerlab.profile") || null,
  profile: null,
  profiles: [],
  portraitMode: localStorage.getItem("careerlab.portraitTests") === "1",
  cities: {},
  citiesIndex: {},
  // Страны для поля «Страна» и текущий список городов выбранной страны.
  countries: [],
  countryIndex: {},   // название (нижний регистр) -> ISO-код
  countryCities: {},
  glossary: {},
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
  "имя": "имя", "b-ac": "B-ac", "bigfive": "Big Five",
  "riasec": "RIASEC", "learning": "обучаемость",
};

function renderHero(p) {
  const el = card("", null);
  el.classList.add("hero");
  const b = p.birth;

  const left = document.createElement("div");
  // Время может быть пустым (человек не помнит) — тогда не показываем его,
  // вместо цифры честнее слова «время не указано».
  const timePart = b.time ? " · " + esc(b.time) : " · время не указано";
  left.innerHTML =
    `<div class="hero-name">${esc(b.name)}</div>
     <div class="hero-sub">${esc(b.date)}${timePart} · ${esc(b.place)} · UTC+${b.utc}</div>`;

  const gauge = document.createElement("div");
  gauge.className = "gauge";
  gauge.innerHTML =
    `<div class="gauge-ring has-tip" style="--p:${p.confidence}"` +
    `${tip("Согласованность", g("misc", "consistency"))}>` +
    `<span>${p.confidence}</span></div>
     <div class="gauge-cap">согласованность<br>слоёв данных</div>`;

  el.append(left, gauge);

  const v = document.createElement("div");
  v.className = "verdict";
  v.style.flexBasis = "100%";
  v.innerHTML = `<b>Вывод:</b> ${esc(p.verdict)}`;
  el.appendChild(v);

  if (p.top_axes && p.top_axes.length) {
    const chips = document.createElement("div");
    chips.className = "chips";
    chips.style.flexBasis = "100%";
    // top_axes — это и есть самые сильные черты человека, поэтому здесь без
    // цифр: три слова с пояснением во всплывающем окне по наведению.
    const all = (p.traits && p.traits.axes) || (p.traits_base && p.traits_base.axes) || [];
    const base = Math.round(axesBase(all));
    chips.innerHTML = p.top_axes.slice(0, 3)
      .map((a) => `<span class="chip has-tip"${
        tip(`${a.label} — сильно`,
            `${plainOf(a, 2)} Это ${a.value} из 100 у тебя, при среднем ${base}.`)}>${
          esc(a.label)} — сильно</span>`).join("");
    el.appendChild(chips);
  }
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

function renderMatrix(matrix) {
  const el = card("Матрица судьбы", "12 чисел");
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

  const note = document.createElement("div");
  note.className = "note";
  note.style.marginTop = "12px";
  note.innerHTML = "Числа считаются по дате рождения; имена арканов — только для чтения. " +
    `<span class="has-tip"${tip("Метод не научен", g("misc", "matrix"))}>` +
    "Метод не научен</span>, но воспроизводим: та же дата даёт ту же матрицу.";
  el.appendChild(note);
  return el;
}

const SKY_KEYS = [["sun", "Солнце"], ["moon", "Луна"], ["asc", "Асцендент"], ["mc", "MC"]];

function renderSky(p) {
  const el = card("Небо", "счёт по формулам");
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

  const sens = document.createElement("div");
  sens.className = "sens";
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
  sens.innerHTML = `<table>${rows}</table>${warn}`;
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
    `<b>Если коротко:</b> по китайскому календарю ты родился в год ` +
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

function renderName(n) {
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
    renderMatrix(p.matrix),
    renderSky(p),
    renderForecast(),
    renderChinese(p.chinese),
    renderName(p.name),
  ];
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
  const name = (state.profile && state.profile.birth && state.profile.birth.name)
    || "эту анкету";
  sec.innerHTML = `
    <h3>Данные и выгрузка</h3>
    <p class="note">Скачайте разбор в Word или Excel — тот же текст, что на
       экране, только его можно распечатать или показать родителям.
       Анкета удаляется сразу и без восстановления: вместе с ответами тестов
       и расчётами. Удаление аккаунта убирает все анкеты сразу и гасит вход
       на всех устройствах.</p>
    <div class="exportBtns">
      <button type="button" class="ghost" id="expDocx">Скачать Word</button>
      <button type="button" class="ghost" id="expXlsx">Скачать Excel</button>
      <button type="button" class="ghost" id="expJson">Скачать для переноса</button>
    </div>
    <div class="dangerBtns">
      <button type="button" class="danger" id="delProfileBtn">Удалить анкету</button>
      <button type="button" class="danger" id="delAccountBtn">Удалить аккаунт</button>
    </div>`;

  // Выгрузка: Word для чтения, Excel для таблиц, JSON только для переноса
  // анкеты на другое устройство. Обычному человеку JSON непонятен.
  const exp = (fmt) => {
    if (!state.profileId) return;
    download(`/api/profiles/${state.profileId}/export?fmt=${fmt}`);
  };
  const ed = sec.querySelector("#expDocx");
  if (ed) ed.onclick = () => exp("docx");
  const ex = sec.querySelector("#expXlsx");
  if (ex) ex.onclick = () => exp("xlsx");
  const ej = sec.querySelector("#expJson");
  if (ej) {
    ej.title = "Служебный формат: чтобы перенести анкету на другое устройство";
    ej.onclick = () => exp("json");
  }

  const dp = sec.querySelector("#delProfileBtn");
  if (dp) {
    dp.onclick = async () => {
      if (!state.profileId) return;
      const ok = await askConfirm({
        title: "Удалить анкету?",
        text: `«${name}» и все расчёты по ней будут стёрты. Восстановить нельзя.`,
        ok: "Удалить анкету",
        danger: true,
      });
      if (!ok) return;
      try {
        await api.del(`/api/profiles/${state.profileId}`);
      } catch (e) {
        notify("Не вышло: " + e.message, true);
        return;
      }
      state.profileId = null;
      localStorage.removeItem("careerlab.profile");
      notify("Анкета удалена");
      await boot();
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
    id: "career", label: "Учёба и профессия",
    hint: "Что показали тесты, какие роли и направления подходят",
  },
  {
    id: "method", label: "Откуда данные",
    hint: "Где источники расходятся и как всё посчитано",
  },
];

// Контейнер «Темп и сила» живёт отдельно: его наполняет loadTypology() по
// своему запросу. Держим элемент в переменной, чтобы переключение групп его
// не теряло.
let typologyBox = null;

function renderPortrait(pt) {
  const c = $("#portraitBody");
  c.innerHTML = "";
  const d = pt.diff || null;

  typologyBox = document.createElement("section");
  typologyBox.className = "card ptSection";
  typologyBox.id = "typologyBox";
  typologyBox.innerHTML = '<div class="empty">Строю таблицу темпа и силы…</div>';

  // --- hero: одна главная мысль + из чего сложен профиль ---
  const head = card("", null);
  head.classList.add("hero", "ptHero");
  const h = document.createElement("div");
  h.className = "portraitHead" + (d && d.headline_changed ? " pChanged" : "");
  h.textContent = pt.headline;
  head.appendChild(h);

  const meta = document.createElement("div");
  meta.className = "ptMeta";
  const conf = pt.confidence || 0;
  // Пороги те же, что в core: 70 — слои близки, 50 — заметный разброс.
  // Слово вместо голой цифры: взрослому и ребёнку понятна формулировка,
  // а не число «62 из 100».
  const confWord = conf >= 70 ? "источники согласны"
    : conf >= 50 ? "есть расхождения" : "источники спорят";
  meta.innerHTML =
    `<span class="ptMetaItem" title="Насколько разные источники дают близкие значения">` +
    `согласованность <b>${conf}</b> · ${confWord}</span>` +
    `<span class="ptMetaItem">${pt.mode === "full" ? "с тестами" : "без тестов"}</span>`;
  head.appendChild(meta);
  c.appendChild(head);

  // --- сводка: 2 коротких абзаца, чтобы понять суть без прокрутки ---
  if (pt.summary && pt.summary.length) {
    const sum = document.createElement("section");
    sum.className = "card ptSummary";
    const sp = document.createElement("div");
    sp.className = "portraitSummary";
    const sumMarks = (d && d.summary) || [];
    sp.innerHTML = pt.summary.map((x, i) =>
      `<p${sumMarks.includes(i) ? ' class="pChanged"' : ""}>${x}</p>`).join("");
    sum.appendChild(sp);
    c.appendChild(sum);
  }

  // --- что изменили тесты: только в режиме «с тестами» ---
  if (d) {
    c.appendChild(renderPortraitDiff(d));
  }

  // --- навигация по группам ---
  // Разложив разделы по ключу group, получаем четыре экрана вместо одного
  // длинного: человек видит оглавление и читает то, что нужно ему сейчас.
  const byGroup = {};
  for (const s of pt.sections) {
    const gk = s.group || "self";
    (byGroup[gk] || (byGroup[gk] = [])).push(s);
  }

  const nav = document.createElement("nav");
  nav.className = "ptNav";
  const panel = document.createElement("div");
  panel.className = "ptPanel";

  const buttons = [];
  PT_GROUPS.forEach((grp, idx) => {
    const items = byGroup[grp.id] || [];
    // Пустая группа не показывается: показывать «пусто» вместо контента —
    // это ещё один источник ощущения свалки.
    if (!items.length && grp.id !== "self") return;

    const b = document.createElement("button");
    b.type = "button";
    b.className = "ptTab";
    b.dataset.group = grp.id;
    b.innerHTML =
      `<span class="ptTabNum">${String(idx + 1).padStart(2, "0")}</span>` +
      `<span class="ptTabLabel">${esc(grp.label)}</span>` +
      `<span class="ptTabCount">${items.length}</span>`;
    b.title = grp.hint;
    b.onclick = () => selectGroup(grp.id);
    nav.appendChild(b);
    buttons.push(b);
  });
  c.appendChild(nav);
  c.appendChild(panel);

  const first = (PT_GROUPS.find((g) => (byGroup[g.id] || []).length) || PT_GROUPS[0]).id;

  function selectGroup(id) {
    const grp = PT_GROUPS.find((g) => g.id === id) || PT_GROUPS[0];
    panel.innerHTML = "";

    const cap = document.createElement("div");
    cap.className = "ptGroupCap";
    cap.innerHTML = `<b>${esc(grp.label)}</b><span>${esc(grp.hint)}</span>`;
    panel.appendChild(cap);

    (byGroup[id] || []).forEach((s) => panel.appendChild(renderPortraitSection(s)));

    // «Темп и сила» догружается отдельно (loadTypology) — держим его в
    // первой группе, чтобы контейнер всегда был в DOM.
    if (id === "self") panel.appendChild(typologyBox);

    // «Откуда это» — подробности по астрологии/календарю/имени.
    if (id === "method" && pt.details && pt.details.length) {
      panel.appendChild(renderPortraitDetails(pt.details));
    }

    // Дисклеймер — в самом конце последнего блока, а не отдельной карточкой
    // в начале: он про честность метода, а не про человека.
    if (id === "method" && pt.disclaimer) {
      const dis = document.createElement("div");
      dis.className = "disclaimer";
      dis.textContent = pt.disclaimer;
      panel.appendChild(dis);
    }

    buttons.forEach((b) => b.classList.toggle("on", b.dataset.group === id));
    panel.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  selectGroup(first);

  $("#portraitMode").textContent = pt.mode === "full" ? "с тестами" : "без тестов";
  $("#portraitMode").className = "tag " + (pt.mode === "full" ? "ok" : "");
}

// Панель «что изменили тесты» — вынесена из renderPortrait, чтобы сама
// функция осталась про структуру страницы, а не про разметку diffs.
function renderPortraitDiff(d) {
  const panel = document.createElement("div");
  panel.className = "diffPanel";
  const axes = d.axes || [];
  const chips = axes.map((a) =>
    `<span class="chip">${esc(a.label)}: ${a.base} → ${a.now}
      <b class="${a.up ? "up" : "down"}">${a.delta > 0 ? "+" : ""}${a.delta}</b></span>`
  ).join("");
  const moved = d.sections_moved || [];
  const added = d.sections_added || [];
  const parts = [];
  parts.push(axes.length
    ? `Тесты сдвинули ${axes.length} из 12 осей. Сильнее всего: <b>${esc(axes[0].label)}</b> (${axes[0].delta > 0 ? "+" : ""}${axes[0].delta}).`
    : "Оси не сдвинулись: тесты подтвердили базовый профиль.");
  if (moved.length) parts.push(`Переписаны разделы: ${moved.map(esc).join(", ")}.`);
  if (added.length) parts.push(`Добавлены разделы: ${added.map(esc).join(", ")}.`);
  parts.push("Совпадения с профессиями и подбор вакансий считаются по этим же осям, поэтому после тестов проценты меняются.");
  panel.innerHTML =
    `<h4>Что изменили тесты</h4>` +
    `<div>${parts.join(" ")}</div>` +
    (chips ? `<div class="diffAxes">${chips}</div>` : "") +
    `<div class="diffLegend">
       <span><i style="background:#38bdf8"></i>изменено тестами</span>
       <span><i style="background:#84cc16"></i>добавлено тестами</span>
     </div>`;
  return panel;
}

// Один раздел портрета: заголовок + абзацы/список + подсветка изменений.
function renderPortraitSection(s) {
  const el = document.createElement("article");
  el.className = "ptSection";
  if (s.added) el.classList.add("secAdded");
  else if (s.changed) el.classList.add("secMoved");

  const t = document.createElement("h4");
  t.className = "ptSectionTitle";
  t.textContent = s.title;
  el.appendChild(t);

  const pMarks = (s.changed && s.changed.paragraphs) || [];
  const bMarks = (s.changed && s.changed.bullets) || [];
  const pCls = (i) => s.added ? "pAdded" : (pMarks.includes(i) ? "pChanged" : "");
  const bCls = (i) => s.added ? "liAdded" : (bMarks.includes(i) ? "liChanged" : "");

  const body = document.createElement("div");
  body.className = "psec";
  if (s.paragraphs && s.paragraphs.length) {
    body.innerHTML += s.paragraphs.map((x, i) => {
      const cls = pCls(i);
      return `<p${cls ? ` class="${cls}"` : ""}>${x}</p>`;
    }).join("");
  }
  if (s.bullets && s.bullets.length) {
    body.innerHTML += `<ul>${s.bullets.map((x, i) => {
      const cls = bCls(i);
      return `<li${cls ? ` class="${cls}"` : ""}>${esc(x)}</li>`;
    }).join("")}</ul>`;
  }
  el.appendChild(body);
  return el;
}

// Подробности «откуда это»: астрология, знак, календарь, имя. Умышленно
// спойлер, а не раздел: это про метод, а не про человека, и нужно он не всем.
function renderPortraitDetails(details) {
  const det = document.createElement("details");
  det.className = "portraitDetails";
  const sum = document.createElement("summary");
  sum.textContent = "Откуда это: астрология, знак, китайский календарь, имя";
  det.appendChild(sum);
  const body = document.createElement("div");
  body.className = "psec";
  body.innerHTML = details.map((x) => `<p>${x}</p>`).join("");
  det.appendChild(body);
  return det;
}

async function loadPortrait() {
  if (!state.profileId) return;
  $("#portraitBody").innerHTML = '<div class="empty">Считаю…</div>';
  try {
    const pt = await api.get(`/api/profiles/${state.profileId}/portrait?tests=${state.portraitMode ? 1 : 0}`);
    renderPortrait(pt);
  } catch (e) {
    $("#portraitBody").innerHTML = `<div class="empty">Ошибка: ${esc(e.message)}</div>`;
  }
  await loadTypology();
}

async function loadTypology() {
  if (!state.profileId) return;
  try {
    const ty = await api.get(`/api/profiles/${state.profileId}/typology`);
    renderTypology(ty);
  } catch (e) {
    const box = $("#typologyBox");
    if (box) box.innerHTML = `<div class="empty">Таблицу не удалось построить: ${esc(e.message)}</div>`;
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
         Предметы в помощь: ${esc(n.subjects.join(" · "))}<br>
         Что сделать в этом году: ${esc(n.steps.join(" · "))}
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

async function loadPeople() {
  state.profiles = await api.get("/api/profiles");
  const list = $("#peopleList");
  list.innerHTML = "";
  $("#peopleCount").textContent = state.profiles.length + " чел.";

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
      // По умолчанию Word: человек открывает его двойным щелчком,
      // а не выбирает, чем открыть .json.
      download(`/api/profiles/${e.id}/export?fmt=docx`);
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
    localStorage.setItem("careerlab.profile", prof.id);
    await loadPeople();
    renderProfile(prof);
    const note = prof.birth.utc_note ? " · " + prof.birth.utc_note : "";
    $("#saved").textContent = "сохранено" + note;
    if (window.Matrix) window.Matrix.onProfile();
    if (window.Cosmos) window.Cosmos.onProfile();
    switchView("profile");
  } catch (e) {
    notify("Не вышло: " + e.message, true);
  } finally {
    btn.disabled = false;
    btn.textContent = auth.guest ? "Показать результат" : "Сохранить профиль";
  }
}

// Кнопка «Данные верны — зарегистрироваться» ниже «Показать результат» в форме.
// Появляется после того, как гость увидел результат. При нажатии открывает
// форму регистрации без поля имени (имя уже в анкете).
function showGuestRegisterButton() {
  const form = $("#form");
  if (!form) return;
  // Удаляем старую кнопку, если она уже есть.
  const old = $("#guestRegisterInline");
  if (old) old.remove();
  const btn = document.createElement("button");
  btn.type = "button";
  btn.id = "guestRegisterInline";
  btn.className = "primary";
  btn.style.marginTop = "8px";
  btn.textContent = "Данные верны — зарегистрироваться";
  btn.onclick = () => {
    // Имя из анкеты подставляем в форму регистрации, чтобы не спрашивать дважды.
    const prof = state.guestProfile;
    const name = (prof && prof.birth && prof.birth.name) || "";
    $("#authName").value = name;
    setAuthMode("register", true);  // fromProfile=true — скрыть поле имени
    showAuth();
  };
  // Вставляем кнопку после основной кнопки формы.
  const submit = $("#profileSubmit");
  if (submit && submit.nextSibling) {
    form.insertBefore(btn, submit.nextSibling);
  } else {
    form.appendChild(btn);
  }
}

// ------------------------------------------------------------------ views

// Экран закрытого аккаунта. Текст приходит с сервера: правило «вырос из
// школьного тарифа» и «закончился год» разные, и объяснять их должен тот,
// кто их и применяет.
function renderBlocked(state) {
  const screen = $("#blockedScreen");
  if (!screen) return;
  const reason = state.reason || "";
  const title = reason === "adult" ? "Школьный тариф закончился"
    : reason === "noplan" ? "Тариф не выбран"
    : reason === "nopay" ? "Тариф не оплачен"
    : reason === "email" ? "Подтвердите почту"
    : "Оплаченный год закончился";
  $("#blockedTitle").textContent = title;
  $("#blockedText").textContent = state.message ||
    "Выберите тариф, чтобы продолжить.";
  // Код ввода показываем только когда доступ закрыт неподтверждённой
  // почтой: это единственный шаг, который откроет доступ.
  const codeBox = $("#blockedCodeBox");
  const planBtn = $("#blockedPlan");
  const needCode = reason === "email";
  if (codeBox) codeBox.hidden = !needCode;
  if (planBtn) {
    planBtn.hidden = needCode;
    // Один путь к оплате: окно выбора тарифа. Раньше рядом стояли две
    // кнопки — «Оплатить тариф» и «Выбрать тариф» — и было непонятно,
    // что нажимать и чем они отличаются.
    planBtn.onclick = () => openPlans();
    planBtn.textContent = reason === "expired" ? "Продлить тариф"
                                               : "Выбрать тариф";
  }
  // Школьнику доступ возвращается бесплатно и сразу: держать его за
  // экраном «выберите тариф» незачем. Сервер сам говорит, положен ли
  // школьный тариф (school_ok), — по возрасту, а не по флагу в браузере.
  const schoolBtn = $("#blockedSchool");
  if (schoolBtn) {
    schoolBtn.hidden = !state.school_ok;
    schoolBtn.onclick = async () => {
      schoolBtn.disabled = true;
      const msg = $("#blockedMsg");
      try {
        const r = await api.post("/api/plan", { plan: "school" });
        if (r && r.ok) { location.reload(); return; }
        if (msg) { msg.textContent = (r && r.error) || "не получилось"; msg.hidden = false; }
      } catch (e) {
        if (msg) { msg.textContent = String(e.message || e); msg.hidden = false; }
      } finally { schoolBtn.disabled = false; }
    };
  }
  const msg = $("#blockedMsg");
  if (msg) { msg.hidden = true; msg.textContent = ""; }
  // Кнопки «Вернуться в профиль» на этом экране больше нет: пока доступ
  // закрыт, возвращаться некуда — приложение под экраном спрятано, а
  // вкладки показали бы 403 на каждом запросе. Экран уходит сам, как только
  // оплата подтверждена (проверка заказа в boot), и человек оказывается
  // в профиле, а не ищет кнопку.
  screen.hidden = false;
  // Приложение под экраном прячем: вкладки иначе остаются нажимаемыми и
  // вместо объяснения показывают ошибки.
  const layout = $(".layout");
  const tabs = $(".tabs");
  if (layout) layout.hidden = true;
  if (tabs) tabs.hidden = true;
  const out = $("#blockedLogout");
  if (out) out.onclick = async () => {
    try { await api.post("/api/auth/logout", {}); } catch (_) { /* уже вышли */ }
    localStorage.removeItem("careerlab.profile");
    location.reload();
  };
}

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

function switchView(name) {
  // Старые ссылки и сохранённые закладки могут звать удалённую вкладку —
  // на неизвестное имя не реагируем, иначе страница останется пустой.
  if (!$$(".tab").some((t) => t.dataset.view === name)) return;
  track("tab", name);
  $$(".tab").forEach((t) => t.classList.toggle("on", t.dataset.view === name));
  $$(".view").forEach((v) => v.classList.toggle("hidden", v.id !== "view-" + name));
  // Космос — полноэкранный экран: панель данных рождения там только мешает.
  // На остальных вкладках, кроме «Профиля», она тоже не нужна.
  const layout = $(".layout");
  if (layout) {
    layout.classList.toggle("cosmos-mode", name === "cosmos");
    layout.classList.toggle("hide-sidebar", name !== "profile");
  }
  if (name === "portrait") { loadPortrait(); paintTeasers(); }
  if (name === "tests" && window.Tests) window.Tests.render();
  if (name === "professions") { initProfessions(); paintTeasers(); }
  if (name === "people") loadPeople();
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

}

async function selectProfile(id) {
  if (!id) return;
  const prof = await api.get(`/api/profiles/${id}`);
  state.profileId = id;
  state.profile = prof;
  localStorage.setItem("careerlab.profile", id);
  fillForm(prof.birth);
  renderProfile(prof);
  $("#who").value = id;
  $("#saved").textContent = "профиль " + (prof.saved_at || "").replace("T", " ");
  if (window.Matrix) window.Matrix.onProfile();
  // Космос тоже привязан к человеку: без этого при смене профиля на сцене
  // оставалось небо предыдущего — со всеми его планетами и точкой рождения.
  if (window.Cosmos) window.Cosmos.onProfile();
}

async function boot() {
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
    paintTeasers();
    if (!state.glossary) {
      try { state.glossary = await api.get("/api/glossary"); } catch (e) { state.glossary = {}; }
    }
    await loadCities();
    return;
  }
  renderAccount();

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
  const pendingRaw = localStorage.getItem("careerlab.pendingProfile");
  const waitingParent = auth.parent && auth.parent.needed
      && !auth.parent.confirmed;
  if (pendingRaw && (waitingParent || !state.profiles.length)) {
    try {
      fillForm(JSON.parse(pendingRaw));
      $("#saved").textContent = "данные сохранены — осталось ввести коды";
    } catch (_) { /* битый JSON — просто не восстанавливаем */ }
  }

  if (!state.profiles.length) {
    $("#view-profile").innerHTML = '<div class="empty">Нет профилей. Заполните форму слева.</div>';
    await loadPeople();
    if (planParam) startCheckout(planParam);
    return;
  }

  const exists = state.profiles.some((e) => e.id === state.profileId);
  const id = exists ? state.profileId : state.profiles[0].id;
  await selectProfile(id);
  await loadPeople();

  // Временный параметр ?show=<view> для headless-проверок: открывает нужную
  // вкладку после того, как профиль уже выбран (иначе портрет считать не с чем).
  const show = new URLSearchParams(location.search).get("show");
  if (show) switchView(show);

  // Тариф выбран ещё до входа — оформляем заказ, когда аккаунт уже есть.
  const pendingPlan = localStorage.getItem("careerlab.pendingPlan");
  const wanted = planParam || pendingPlan;
  if (wanted) {
    localStorage.removeItem("careerlab.pendingPlan");
    startCheckout(wanted);
  }
}

// ------------------------------------------------------------- окно тарифов
//
// Выбор тарифа и оплата происходят в одном окне: карточки выбираются
// нажатием, кнопка внизу одна. Раньше человек шёл на /prices, возвращался,
// искал, где платить, и получал ещё один экран — лишние переходы.
let plansCache = null;
let plansChosen = "";

async function loadPlans() {
  if (plansCache) return plansCache;
  plansCache = await api.get("/api/plans");
  return plansCache;
}

function paintPlansPay() {
  const btn = $("#plansPay");
  const p = ((plansCache && plansCache.plans) || [])
    .find((x) => x.id === plansChosen);
  if (!btn || !p) return;
  btn.dataset.plan = p.id;
  const renew = !!(auth.access && (auth.access.reason === "expired"
                                   || auth.access.reason === "nopay"));
  if (p.price <= 0) btn.textContent = "Открыть бесплатно";
  else btn.textContent = renew ? `Продлить год — ${p.price} ₽`
                               : `Оплатить ${p.price} ₽`;
}

function paintPlansPick() {
  $$("#planPick .planPickItem").forEach((el) => {
    el.classList.toggle("on", el.dataset.plan === plansChosen);
  });
  paintPlansPay();
}

async function openPlans(prefer) {
  const modal = $("#plansModal");
  if (!modal) return;
  try {
    await loadPlans();
  } catch (e) {
    notify("тарифы не загрузились — попробуйте ещё раз", true);
    return;
  }
  // Школьный тариф показываем только школьникам: взрослому сервер его не
  // выдаст, и обещание «бесплатно» было бы обманом.
  const age = ageFromDate((auth.user && auth.user.birth_date) || "");
  const kid = age !== null && age < 18;
  const list = ((plansCache && plansCache.plans) || [])
    .filter((p) => p.id !== "school" || kid);
  // Текущий тариф предвыбран: у человека, который уже выбрал adult, но не
  // оплатил, не нужно вспоминать, что он выбирал.
  const mine = (auth.user && auth.user.plan) || "";
  plansChosen = prefer || (list.some((p) => p.id === mine) ? mine : "")
    || (list[1] && list[1].id) || (list[0] && list[0].id) || "";

  const pick = $("#planPick");
  if (pick) {
    pick.innerHTML = list.map((p) => `
      <button type="button" class="planPickItem${p.id === plansChosen ? " on" : ""}"
              data-plan="${esc(p.id)}">
        <span class="planPickName">${esc(p.name)}</span>
        <span class="planPickSum">${p.price} ₽ <small>за год</small></span>
        <span class="planPickNote">${esc(p.note || "")}</span>
        <span class="planPickPick">выбрано ✓</span>
      </button>`).join("");
    if (!pick.dataset.bound) {
      pick.dataset.bound = "1";
      pick.addEventListener("click", (ev) => {
        const card = ev.target.closest(".planPickItem");
        if (!card) return;
        plansChosen = card.dataset.plan;
        paintPlansPick();
      });
    }
  }
  const msg = $("#plansMsg");
  if (msg) { msg.hidden = true; msg.textContent = ""; }
  paintPlansPay();
  modal.hidden = false;
  modal.classList.remove("hidden");
  switchView("profile");
}

function closePlans() {
  const modal = $("#plansModal");
  if (!modal) return;
  modal.hidden = true;
  modal.classList.add("hidden");
}

async function payChosenPlan() {
  const plan = ($("#plansPay") || {}).dataset ? $("#plansPay").dataset.plan : "";
  if (!plan) return;
  const btn = $("#plansPay");
  const msg = $("#plansMsg");
  if (plan === "school") {
    // Школьный тариф бесплатный и открывается нажатием, а не заказом.
    btn.disabled = true;
    try {
      const r = await api.post("/api/plan", { plan: "school" });
      if (r && r.ok) { location.reload(); return; }
      if (msg) {
        msg.textContent = (r && r.error) || "не получилось открыть тариф";
        msg.hidden = false;
      }
    } catch (e) {
      if (msg) { msg.textContent = String(e.message || e); msg.hidden = false; }
    } finally {
      btn.disabled = false;
    }
    return;
  }
  closePlans();
  await startCheckout(plan);
}

// Возврат со страницы оплаты: ?paid=<заказ>. Ждём подтверждения от сервера,
// а не от адреса страницы: адрес можно открыть руками, а доступ выдаёт
// только перепроверенный платёж. Если уведомление от ЮKassa не дошло,
// сервер переспросит платёжную систему сам — поэтому здесь достаточно
// несколько раз спросить статус заказа.
async function checkPaidOrder(orderId) {
  const screen = $("#paidScreen");
  if (screen) screen.hidden = false;
  for (let i = 0; i < 20; i++) {
    try {
      const st = await api.get("/api/orders/" + encodeURIComponent(orderId));
      if (st && st.paid) {
        notify("Оплата получена — доступ открыт");
        location.replace("/");
        return true;
      }
    } catch (e) {
      // 404 — заказа нет или он чужой: ждать нечего.
      if (e && e.error && /не найден/.test(String(e.error))) break;
    }
    await new Promise((r) => setTimeout(r, 3000));
  }
  if (screen) screen.hidden = true;
  notify("Оплата пока не подтверждена — проверьте через минуту", true);
  return false;
}

async function startCheckout(plan) {
  // Гость: тариф запоминаем, но оформляем после регистрации — иначе
  // оплата придёт «в воздух», без аккаунта, куда её выдать.
  if (auth.guest) {
    localStorage.setItem("careerlab.pendingPlan", plan);
    notify("Сначала зарегистрируйтесь: тариф сохраним и оформим сразу после входа.");
    setAuthMode("register");
    showAuth();
    return;
  }
  const names = { adult: "Взрослый", family: "Семейный", school: "Школьный" };
  const name = names[plan] || plan;
  let order;
  try {
    order = await api.post("/api/orders", { plan });
  } catch (e) {
    // Почта не подтверждена: доступ есть, оплата закрыта. Это не ошибка,
    // а правило — показываем, что делать, а не просим войти заново.
    if (e && e.need_email) {
      notify(e.message, true);
      renderAccount();
      switchView("profile");
      return;
    }
    // Младше 14 без подтверждения родителя: платный тариф не оформится,
    // но входить заново не нужно — объясняем, что сделать.
    if (e && e.parent) {
      notify(e.message, true);
      return;
    }
    showAuth("Чтобы оформить доступ, войдите или создайте аккаунт.");
    return;
  }
  const years = order.period_days >= 365 ? "на год" : `на ${order.period_days} дней`;
  paintOrder(order, `Доступ «${name}» ${years}`);
  if (order.payment_url) location.href = order.payment_url;
  // Когда оплата не настроена или тариф бесплатный: карточка — единственное
  // объяснение, но на экране блокировки она спрятана за ним — причину
  // дублируем тостом.
  else if (order.note) notify(order.note, true);
}

// Экран заказа: общий для покупки тарифа и доплаты. Говорит честно:
// «доступ включится» случается после подтверждения оплаты сервером, а не
// в момент создания заказа.
function paintOrder(order, heading, note) {
  const box = $("#view-profile");
  if (!box) return;
  box.innerHTML = `<div class="card">
    <h3>${esc(heading)}</h3>
    <p class="note">Заказ ${esc(order.order)} на ${order.amount} ₽ создан.</p>
    <p class="note">${esc(note || order.note || "")}</p>
    ${order.payment_url
      ? `<p class="note">После оплаты страница вернётся сюда сама и
           проверит платёж — обновлять и искать ничего не нужно.</p>`
      : ""}
    <div class="blockedActions">
      <button type="button" class="primary" id="orderCheck">Проверить оплату</button>
      <button type="button" class="ghost" id="orderPlans">К тарифам</button>
    </div>
  </div>`;
  const check = $("#orderCheck");
  if (check) check.onclick = () => checkPaidOrder(order.order);
  const plans = $("#orderPlans");
  if (plans) plans.onclick = () => openPlans(order.plan);
}

// Доплата adult → family: год уже оплачен взрослым тарифом, поэтому
// платится только разница, а тариф меняется до конца оплаченного срока.
// Условия («взрослый тариф активен») перепроверяет сервер.
async function startUpgrade() {
  let order;
  try {
    order = await api.post("/api/orders", { plan: "family", upgrade: true });
  } catch (e) {
    // Сервер отказал (тариф истёк, почта не подтверждена и т.п.) —
    // показываем причину, никуда не переходим.
    notify((e && e.message) || "не получилось оформить доплату", true);
    return;
  }
  paintOrder(order, "Переход на «Семейный»",
    "Год уже оплачен тарифом «Взрослый» — вы платите только разницу. "
    + "Тариф сменится до конца оплаченного срока, анкеты и тесты на месте.");
  if (order.payment_url) location.href = order.payment_url;
}

// ------------------------------------------------------------ гость

// Что видит человек, который ещё не зарегистрирован. Он уже может заполнить
// форму и получить расчёт: регистрация нужна, чтобы сохранить анкету, пройти
// тесты и открыть платные разделы.
// Гость видит, что получит после регистрации: вместо пустого экрана —
// пример портрета и подбора профессий. Иначе вкладки выглядят сломанными,
// и человек уходит, так и не поняв, за что платит.
//
// Скрываются только после успешной регистрации: у зарегистрированного
// человека свои данные, и пример ему не нужен. До регистрации пример нужен
// даже после «Показать результат» — человек ещё смотрит, стоит ли
// регистрироваться, и сравнение своего расчёта с примером ему на пользу.
function paintTeasers() {
  const guest = !!auth.guest;
  for (const id of ["#portraitTeaser", "#profTeaser"]) {
    const el = $(id);
    if (el) el.hidden = !guest;
  }
}

function renderGuest() {
  // У гостя профилей нет — селект активного профиля со стрелкой прячем.
  const who = $("#who");
  if (who) { who.hidden = true; who.disabled = true; }
  const box = $("#view-profile");
  if (box) {
    box.innerHTML = `<div class="card guestCard">
      <h3>Сначала — ваши данные</h3>
      <p class="note" style="margin:0 0 14px">
        Заполните имя, дату, время и место рождения слева и нажмите
        «Показать результат». Это бесплатно и ни к чему не обязывает:
        вы увидите портрет, матрицу и подходящие направления.
      </p>
      <div class="guestSteps">
        <span class="on">1. Данные</span>
        <span>2. Результат</span>
        <span>3. Регистрация</span>
      </div>
      <div class="guestBtns">
        <button type="button" class="ghost" id="guestLogin">У меня есть аккаунт</button>
      </div>
    </div>`;
    const login = $("#guestLogin");
    if (login) login.onclick = () => { setAuthMode("login"); showAuth(); };
  }
  const submit = $("#profileSubmit");
  if (submit) {
    // У гостя кнопка не сохраняет, а показывает результат. Атрибут перевода
    // снимаем: i18n грузится асинхронно и иначе вернул бы «Сохранить
    // профиль» — подпись, которая обещает не то, что кнопка делает.
    submit.removeAttribute("data-i18n");
    submit.textContent = "Показать результат";
  }
}

// После предпросмотра: показать результат. Кнопка регистрации живёт под
// «Показать результат» в форме (showGuestRegisterButton) — центральное окно
//-дубль убрано по решению владельца.
function renderGuestResult(prof) {
  state.profile = prof;
  state.guestProfile = prof;
  const box = $("#view-profile");
  if (box) {
    box.innerHTML = "";
    const body = document.createElement("div");
    body.id = "guestResultBody";
    box.append(body);
    renderProfile(prof, body, true);
  }
}

// ------------------------------------------------------------ вход

// Регистрация и вход отличаются только адресом и лишним полем имени,
// поэтому форма одна, а режим хранится в этом флаге.
let authMode = "login";

function showAuth(reason) {
  const gate = $("#authGate");
  if (!gate) return;
  gate.classList.remove("hidden");
  if (reason) {
    $("#authError").textContent = reason;
    $("#authError").hidden = false;
  }
  setTimeout(() => $("#authEmail").focus(), 50);
}

function hideAuth() {
  const gate = $("#authGate");
  if (gate) gate.classList.add("hidden");
}

function setAuthMode(mode, fromProfile) {
  authMode = mode;
  const reg = mode === "register";
  const reset = mode === "reset";
  $("#authTitle").textContent = reset ? "Новый пароль"
    : reg ? "Создание аккаунта" : "Вход";
  $("#authHint").textContent = reset
    ? "Задайте новый пароль — он заменит старый."
    : reg
      ? "Анкеты будут видны только вам. Пароль — от 8 символов."
      : "Анкеты видны только вам.";
  // Поле имени скрыто, когда регистрация идёт после анкеты (имя уже введено).
  // При обычной регистрации имя нужно.
  $("#authNameRow").hidden = !reg || !!fromProfile;
  // При сбросе почта уже известна из ссылки — поле не нужно и не обязательно.
  const emailRow = $("#authEmailRow");
  if (emailRow) emailRow.hidden = reset;
  $("#authEmail").required = !reset;
  const rows = $("#consentRows");
  if (rows) rows.hidden = !reg;
  // При сбросе вместо текущего пароля показываем поле нового.
  const passRow = $("#authPassword").closest("label");
  if (passRow) passRow.hidden = reset;
  const newRow = $("#authNewRow");
  if (newRow) newRow.hidden = !reset;
  // Повтор пароля показываем только при создании аккаунта: при входе
  // и при сбросе второй поля нет — там человек либо входит, либо
  // задаёт новый пароль по ссылке из письма.
  const confirmRow = $("#authConfirmRow");
  if (confirmRow) confirmRow.hidden = !reg;
  const confirmInput = $("#authConfirm");
  if (confirmInput) confirmInput.value = "";
  // Пароль всегда снова скрыт при смене режима: показанный при регистрации
  // пароль не должен оставаться видимым на форме входа.
  for (const id of ["authPassword", "authNew", "authConfirm"]) {
    const inp = document.getElementById(id);
    if (!inp) continue;
    inp.type = "password";
    const eye = document.querySelector(`.pwToggle[data-pw="${id}"]`);
    if (eye) {
      eye.textContent = "👁";
      eye.title = "Показать пароль";
      eye.setAttribute("aria-label", "Показать пароль");
    }
  }
  const note = $("#authResetNote");
  if (note) note.hidden = !reset;
  const forgot = $("#authForgot");
  if (forgot) forgot.hidden = reset || reg;
  $("#authPassword").autocomplete = reg ? "new-password" : "current-password";
  $("#authSubmit").textContent = reset ? "Сохранить пароль"
    : reg ? "Создать аккаунт" : "Войти";
  $("#authSwitch").textContent = reg ? "У меня уже есть аккаунт" : "Создать аккаунт";
  $("#authSwitch").hidden = reset;
  $("#authError").hidden = true;
  $("#authError").classList.remove("ok");
  paintParentBlock();
}

// Полных лет по дате из анкеты. null — если дата пустая или кривая:
// тогда возраст неизвестен и «ребёнком» человек не считается.
function ageFromDate(value) {
  if (!value || value.length < 10) return null;
  const born = new Date(value + "T00:00:00");
  if (isNaN(born.getTime())) return null;
  const now = new Date();
  let years = now.getFullYear() - born.getFullYear();
  const m = now.getMonth() - born.getMonth();
  if (m < 0 || (m === 0 && now.getDate() < born.getDate())) years -= 1;
  return years >= 0 && years < 130 ? years : null;
}

function yearsWord(n) {
  const ten = n % 100;
  if (ten >= 11 && ten <= 14) return "лет";
  const one = n % 10;
  if (one === 1) return "год";
  if (one >= 2 && one <= 4) return "года";
  return "лет";
}

// Те же границы, что на сервере (accounts.check_birth_date). Браузер
// подсказывает до отправки, сервер решает окончательно: атрибут max у поля
// type=date — только подсказка, значение можно вписать руками.
const MIN_AGE = 6;
const MAX_AGE = 110;
// С 14 лет согласие на обработку данных человек даёт сам (ч. 6 ст. 9
// 152-ФЗ); подтверждение родителя нужно только младше 14. Та же граница —
// в PARENT_CONSENT_AGE на сервере.
const PARENT_CONSENT_AGE = 14;

function birthError(value) {
  const raw = (value || "").trim();
  if (!raw) return "нужна дата рождения";
  if (raw.length !== 10) return "дата рождения указана неправильно";
  const born = new Date(raw + "T00:00:00");
  if (isNaN(born.getTime())) return "дата рождения указана неправильно";
  const now = new Date();
  if (born > now) return "дата рождения не может быть в будущем";
  const age = ageFromDate(raw);
  if (age === null) return "проверьте год рождения";
  if (age < MIN_AGE) {
    return `сервис рассчитан на школьников от ${MIN_AGE} лет — по этой дате получается ${age}`;
  }
  if (age > MAX_AGE) return "проверьте год рождения — он выглядит ошибочным";
  return "";
}

// Показывать ли блок «подтверждение родителя». Решает дата рождения, а не
// галочка: раньше ребёнок сам ставил «мне нет 14», и это ничего не значило.
// Блок нужен только младше 14: с 14 лет согласие человек даёт сам
// (ч. 6 ст. 9 152-ФЗ), и спрашивать родителя не у кого и незачем.
function paintParentBlock() {
  const block = $("#parentBlock");
  if (!block) return;
  const reg = authMode === "register";
  const dateInput = $("#birthDate");
  const age = dateInput ? ageFromDate(dateInput.value) : null;
  const needsParent = reg && age !== null && age < PARENT_CONSENT_AGE;
  block.hidden = !needsParent;
  // Галочки «я родитель» больше нет: согласие подтверждает код с почты
  // родителя, а не отметка ребёнка, — сбрасывать нечего.
  if (!needsParent) return;
  const why = $("#parentWhy");
  if (why) why.textContent =
    `Вам ${age} ${yearsWord(age)} — до 14 лет согласие на обработку данных ` +
    "даёт родитель или законный представитель. На вашу почту и на почту " +
    "родителя придут по 4 цифры: введите оба кода в профиле — свой " +
    "подтверждает почту, код родителя подтверждает согласие; а школьный " +
    "тариф бесплатный и уже открыт — ждать кода, чтобы начать, не нужно.";
}

function renderAccount() {
  const box = $("#account");
  if (!box) return;
  const show = auth.multiuser && auth.user;
  box.hidden = !show;

  // «Полный доступ» снимает возрастное разделение тестов. Это инструмент
  // владельца, а не обычного посетителя: у остальных кнопки нет вовсе.
  // Право берётся с сервера (auth.owner), а не из localStorage: иначе
  // «доступ» включался бы одной строкой в консоли браузера.
  const owner = auth.owner || (show && (auth.user.role || "user") === "owner");
  const master = $("#masterToggle");
  if (master) {
    master.hidden = !(owner || !auth.multiuser);
    paintMasterToggle();
  }

  // Дата рождения аккаунта задаётся один раз. Для семейного тарифа у каждого
  // человека своя дата, поэтому там поле остаётся редактируемым.
  const birth = (auth.user && auth.user.birth_date) || "";
  const locked = !!(birth && auth.user && auth.user.plan !== "family");
  const dateInput = $("#birthDate");
  if (dateInput) {
    dateInput.readOnly = locked;
    dateInput.title = locked
      ? "Дата рождения аккаунта не меняется"
      : "";
    // Дата аккаунта показывается в форме, даже когда анкета ещё не
    // сохранена: поле только для чтения, а пустым оно быть не должно —
    // иначе сервер не получит дату и откажет в создании анкеты.
    if (locked && !dateInput.value && birth) dateInput.value = birth;
  }
  const lockedNote = $("#birthLocked");
  if (lockedNote) lockedNote.hidden = !locked;

  // Подтверждение двумя кодами (ребёнок <14): пока хотя бы один код не введён,
  // показываем блок ввода. Аккаунт при этом работает — школьный тариф
  // бесплатный, и ждать подтверждения, чтобы начать, незачем.
  const parentNote = $("#parentNote");
  if (parentNote) {
    const p = auth.parent || {};
    const e = auth.email_confirm || {};
    // Два случая, когда нужен ввод кода:
    //   * младше 14 — два кода (своя почта и согласие родителя);
    //   * 14 и старше — один код на свою почту, согласие родителя не нужно.
    const parentFlow = show && p.needed && !p.confirmed;
    // Коды могли истечь (24 часа): блок про родителя остаётся видимым, ведь
    // адрес всё ещё можно исправить и получить код заново, а поля ввода и
    // кнопка «Подтвердить» без живых кодов не нужны.
    const codeFlow = parentFlow && (p.child_pending || p.parent_pending);
    const emailCode = show && e.needed && !e.confirmed;
    parentNote.hidden = !(parentFlow || emailCode);
    const txt = $("#parentNoteText");
    if (txt) {
      txt.textContent = codeFlow
        ? "Введите два кода из писем — каждый подтверждает свою часть. "
          + "Коды приходят раздельно: вам и родителю."
        : parentFlow
          ? "Согласие родителя ещё не подтверждено. Если в адресе родителя "
            + "опечатка — исправьте его ниже, и код придёт заново."
          : "Введите код из письма на вашу почту — он подтверждает, что "
            + "почта ваша. Пока код не введён, оплата недоступна.";
    }
    // Поля показываем только для тех кодов, что ещё ждут ввода: уже
    // подтверждённую половину вводить не нужно.
    const childLabel = $("#childCode") && $("#childCode").closest("label");
    const parentLabel = $("#parentCode") && $("#parentCode").closest("label");
    // Код родителя показываем только в потоке младше 14: с 14 лет
    // родительского кода нет вовсе.
    if (childLabel) childLabel.hidden = !(p.child_pending || emailCode);
    if (parentLabel) parentLabel.hidden = !p.parent_pending;
    // Подтверждать нечего, если ни одного кода не ждёт ввода.
    const codeSubmit = $("#parentCodeSubmit");
    if (codeSubmit) codeSubmit.hidden = !(codeFlow || emailCode);
    // Смена почты родителя: только до подтверждения согласия. После него
    // адрес уже не важен, и менять его незачем.
    const emailBox = $("#parentEmailBox");
    if (emailBox) emailBox.hidden = !parentFlow;
  }


  // «Семья» — только семейный тариф. Владельцу и локальному режиму тоже
  // показываем: иначе нечем проверить, как это выглядит у покупателя.
  const familyTab = $('.tab[data-view="people"]');
  if (familyTab) {
    const family = show && auth.user.plan === "family";
    familyTab.hidden = !(family || owner || !auth.multiuser);
  }

  if (!show) return;
  const planName = (auth.limits && auth.limits.name) || auth.user.plan || "";
  $("#accountEmail").textContent = auth.user.email;
  $("#accountEmail").title = planName
    ? `Тариф: ${planName}` : "";
  const admin = $("#adminLink");
  if (admin) admin.hidden = !owner;
  const pulse = $("#liveBtn");
  if (pulse) pulse.hidden = !owner;
  if (owner) startLive();

  // Доплата adult → family: кнопка видна, только пока взрослый тариф
  // оплачен и действует (auth.upgrade приходит с сервера). Условия заказ
  // перепроверяет сервер — кнопка лишь зовёт.
  const upBtn = $("#upgradeBtn");
  if (upBtn) {
    const up = auth.upgrade;
    upBtn.hidden = !(show && up && up.amount > 0);
    if (up && up.amount > 0) {
      upBtn.textContent = `Семейный · ${up.amount} ₽`;
      upBtn.onclick = () => startUpgrade();
    }
  }
}

// ------------------------------------------------------- панель владельца
//
// Владельцу нужно одновременно смотреть, как выглядит сайт для человека,
// и видеть, что на нём происходит. Отдельная страница консоли для этого
// не годится: переключение туда-сюда сбивает. Поэтому панель живёт поверх
// любого экрана и опрашивает сервер, пока открыта. Закрытая — не опрашивает
// вовсе, чтобы не создавать нагрузку, которую сама консоль и показывает.

let liveTimer = null;

function startLive() {
  const btn = $("#liveBtn");
  if (!btn || btn.dataset.bound === "1") return;
  btn.dataset.bound = "1";
  btn.onclick = () => {
    const panel = $("#livePanel");
    if (panel.classList.contains("hidden")) {
      panel.classList.remove("hidden");
      refreshLive();
      liveTimer = setInterval(refreshLive, 10000);
    } else {
      panel.classList.add("hidden");
      clearInterval(liveTimer);
      liveTimer = null;
    }
  };
  const close = $("#liveClose");
  if (close) close.onclick = () => $("#liveBtn").click();
}

const liveCell = (label, value, cls) =>
  `<div class="liveCell${cls ? " " + cls : ""}"><b>${esc(value)}</b><span>${esc(label)}</span></div>`;

async function refreshLive() {
  let d;
  try { d = await api.get("/api/admin/live"); }
  catch (e) {
    const box = $("#liveBody");
    if (box) box.innerHTML = '<p class="liveVerdict">Нет доступа к цифрам: '
      + esc(e.message) + "</p>";
    return;
  }
  const t = d.today || {};
  $("#liveAt").textContent = "обновлено в " + (d.at || "");
  $("#liveToday").innerHTML = [
    liveCell("зашли сегодня", t.visits ?? 0),
    liveCell("человек", t.people ?? 0),
    liveCell("открыли вкладку", t.tabs ?? 0),
    liveCell("прошли тест", t.tests ?? 0),
    liveCell("регистраций", t.signups ?? 0),
    liveCell("аккаунтов всего", d.users ?? 0),
  ].join("");
  const mem = d.mem_used_pct;
  const disk = d.disk_used_pct;
  $("#liveServer").innerHTML = [
    liveCell("запросов/мин", d.rps ?? 0),
    liveCell("пик запросов/мин", d.rps_peak ?? 0),
    liveCell("память", mem == null ? "—" : mem + " %",
             mem > 88 ? "bad" : mem > 70 ? "warn" : ""),
    liveCell("диск занят", disk == null ? "—" : disk + " %",
             disk > 90 ? "bad" : disk > 75 ? "warn" : ""),
    liveCell("свободно на диске", d.disk_free_human || "—"),
    liveCell("загрузка 1 мин", d.load1 == null ? "—" : d.load1),
    liveCell("анкет", d.profiles ?? 0),
    liveCell("сессий", d.sessions ?? 0),
    liveCell("база", d.db_human || "—"),
    liveCell("работает без перезапуска", d.uptime_human || "—"),
    liveCell("тариф", d.plan || "—"),
    liveCell("оплата до", d.plan_until || "—",
             (d.days_left ?? 99) < 5 ? "warn" : ""),
    liveCell("осталось дней", d.days_left ?? "—",
             (d.days_left ?? 99) < 5 ? "warn" : ""),
  ].join("");
  const v = d.verdict || {};
  const level = v.level || "ok";
  const parts = [];
  if (v.title) parts.push(v.title);
  if ((v.reasons || []).length) parts.push(v.reasons.join(" · "));
  else if ((v.attn || []).length && level === "ok") parts.push(v.attn[0]);
  $("#liveVerdict").textContent = parts.join(" — ");
  $("#liveVerdict").className = "liveVerdict " + level;
}

if ($("#authForm")) {
  setAuthMode("login");
  $("#authSwitch").onclick = () => setAuthMode(authMode === "login" ? "register" : "login");

  // «Глазик»: показать/скрыть пароль. Кнопка[data-pw] переключает тип
  // связанного поля и саму иконку. Слушаем клик на форме — работает и для
  // полей, которые появляются/скрываются сменой режима.
  $("#authForm").addEventListener("click", (ev) => {
    const btn = ev.target.closest(".pwToggle");
    if (!btn) return;
    const input = document.getElementById(btn.dataset.pw);
    if (!input) return;
    const show = input.type === "password";
    input.type = show ? "text" : "password";
    btn.textContent = show ? "🙈" : "👁";
    btn.title = show ? "Скрыть пароль" : "Показать пароль";
    btn.setAttribute("aria-label", btn.title);
  });

  // Крестик и Escape закрывают окно: оно открывается поверх анкеты, и
  // человек должен иметь возможность вернуться к ней, ничего не заполняя.
  const closeBtn = $("#authClose");
  if (closeBtn) closeBtn.onclick = () => hideAuth();
  document.addEventListener("keydown", (e) => {
    const gate = $("#authGate");
    if (e.key === "Escape" && gate && !gate.classList.contains("hidden")) {
      hideAuth();
    }
  });

  // Дата рождения меняется — сразу видно, понадобится ли родитель.
  const birthEl = $("#birthDate");
  if (birthEl) {
    birthEl.addEventListener("change", () => {
      if (authMode === "register") paintParentBlock();
    });
  }

  // Кнопки на картинках-примерах: вернуть человека к анкете.
  for (const id of ["#teaserPortraitGo", "#teaserProfGo"]) {
    const b = $(id);
    if (b) b.onclick = () => {
      switchView("profile");
      const name = $('#form input[name="name"]');
      if (name) name.focus();
    };
  }

  $("#authForm").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const btn = $("#authSubmit");
    const err = $("#authError");
    err.hidden = true;
    err.classList.remove("ok");
    // Длину пароля проверяем сами, а не через minlength у поля: браузерная
    // подсказка выглядит чужеродно и не красным, а сообщение должно
    // вставать в ту же строку, куда встают все остальные ошибки формы.
    const pass = $("#authPassword").value;
    if (authMode !== "reset" && pass && pass.length < 8) {
      err.textContent = "пароль короче 8 символов";
      err.hidden = false;
      $("#authPassword").focus();
      return;
    }
    // При создании аккаунта сверяем пароль с повтором: опечатку видно
    // сразу, а не после первого неудачного входа. Серверу повтор не нужен —
    // это защита от ошибки человека, а не от подделки.
    if (authMode === "register" && $("#authConfirm").value !== pass) {
      err.textContent = "пароли не совпадают";
      err.hidden = false;
      $("#authConfirm").focus();
      return;
    }
    btn.disabled = true;
    try {
      // Сброс пароля по ссылке из письма: почта не нужна, нужен только
      // новый пароль и токен из адреса страницы.
      if (authMode === "reset") {
        const token = new URLSearchParams(location.search).get("reset") || "";
        await api.post("/api/auth/reset",
                       { token, password: $("#authNew").value });
        history.replaceState(null, "", location.pathname);
        setAuthMode("login");
        err.textContent = "Пароль изменён. Войдите с новым паролем.";
        err.classList.add("ok");
        err.hidden = false;
        return;
      }
      const body = {
        email: $("#authEmail").value.trim(),
        password: $("#authPassword").value,
      };
      if (authMode === "register") {
        body.name = $("#authName").value.trim();
        // Согласие на обработку данных — не формальность: без него сервер
        // не имеет права строить профиль. Рассылка необязательна, поэтому
        // проверяется отдельно и по умолчанию выключена.
        if (!$("#consentData").checked) {
          throw new Error("Поставьте галочку согласия на обработку данных — без неё сервис не может работать.");
        }
        // Согласие уходит на сервер: галочку в браузере подделать проще,
        // чем запрос, поэтому без него регистрация не создаётся.
        body.consent_data = 1;
        body.consent_news = $("#consentNews").checked ? 1 : 0;
        // Дата рождения берётся из анкеты, которую человек только что
        // заполнил. Она задаётся один раз и больше не меняется. Без неё
        // нельзя ни подобрать тесты, ни понять, школьник это или взрослый.
        const dateInput = $("#birthDate");
        const birth = dateInput ? dateInput.value : "";
        if (!birth) {
          throw new Error("Сначала заполните дату рождения в анкете слева: по ней подбираются тесты и определяется тариф.");
        }
        const badBirth = birthError(birth);
        if (badBirth) throw new Error(badBirth);
        body.birth_date = birth;
        // Младше 14 — согласие даёт законный представитель; 14 и старше
        // человек согласен сам (ч. 6 ст. 9 152-ФЗ). Возраст считает и
        // браузер (чтобы показать блок), и сервер (чтобы его нельзя было
        // обойти, убрав блок из разметки).
        const age = ageFromDate(birth);
        if (age !== null && age < PARENT_CONSENT_AGE) {
          const pEmail = ($("#parentEmail").value || "").trim();
          if (!pEmail) {
            throw new Error("Укажите почту родителя: без неё аккаунт ребёнка не создать.");
          }
          // Галочки «я родитель» больше нет: отметка ребёнка ничего не
          // доказывает. Согласие подтверждает сам родитель — на его почту
          // приходит 4-значный код, и ребёнок вводит его в своём аккаунте
          // (/api/auth/parent/code). Поэтому consent_parent не отправляем.
          body.parent_email = pEmail;
        }
      }
      const r = await api.post(`/api/auth/${authMode}`, body);
      // Гость уже заполнил анкету и подтвердил данные: сохраняем её в
      // созданный аккаунт, чтобы ничего не набирать заново.
      // Исключение — дети младше 14: до подтверждения родителем сервер
      // не сохраняет их данные, и это правильно, а не сбой.
      let waitingCodes = false;
      if (authMode === "register" && state.pendingBody) {
        if (r.parent && r.parent.needed && !r.parent.confirmed) {
          // Ребёнок младше 14: анкета сохранится после ввода обоих кодов.
          // Кладём её в localStorage, чтобы не потерять при перезагрузке,
          // и остаёмся на странице: перезагрузка стёрла бы заполненную
          // форму и результат, пока ребёнок ждёт коды.
          localStorage.setItem("careerlab.pendingProfile",
                               JSON.stringify(state.pendingBody));
          waitingCodes = true;
          notify("Аккаунт создан. На вашу почту и на почту родителя пришли "
                 + "коды — введите оба в профиле, чтобы сохранить анкету.", true);
        } else {
          // 14 и старше. Пробуем сохранить сразу: владельцу и тому, у кого
          // почта уже подтверждена, сервер анкету примет. Остальным он
          // отказывает до ввода кода — тогда анкета остаётся в localStorage
          // и сохранится сразу после кода на экране блокировки. Раньше она
          // просто терялась, и человек видел пустую форму.
          try {
            const prof = await api.post("/api/profiles", state.pendingBody);
            state.profileId = prof.id;
            localStorage.setItem("careerlab.profile", prof.id);
          } catch (e) {
            if (e.blocked || e.reason === "email") {
              localStorage.setItem("careerlab.pendingProfile",
                                   JSON.stringify(state.pendingBody));
            } else {
              // Аккаунт есть, анкета не сохранилась — скажем прямо,
              // а не делаем вид, что всё прошло гладко.
              notify("Аккаунт создан, но анкета не сохранилась: " + e.message, true);
            }
          }
        }
        state.pendingBody = null;
        localStorage.removeItem("careerlab.pendingPlan");
      }
      // Ребёнок ждёт коды: страницу не перезагружаем. Аккаунт уже создан,
      // форма и результат остаются на экране, а в профиле появляется блок
      // ввода кодов. Перезагрузка здесь и теряла введённые данные.
      if (waitingCodes) {
        auth.user = r.user;
        auth.parent = r.parent;
        auth.guest = false;
        hideAuth();
        const oldBtn = $("#guestRegisterInline");
        if (oldBtn) oldBtn.remove();
        const submitBtn = $("#profileSubmit");
        if (submitBtn) submitBtn.textContent = "Сохранить профиль";
        renderAccount();
        paintTeasers();
        $("#saved").textContent = "данные сохранятся после ввода кодов";
        return;
      }
      // После регистрации все остаются на главной и перезагружают её:
      // экран блокировки сам покажет, что нужно сделать. 14+ — ввести код
      // с почты, 18+ — после кода выбрать тариф. Отдельного редиректа на
      // /prices больше нет: на той странице поля кода нет, и взрослый
      // застрял бы без возможности подтвердить почту.
      location.reload();
    } catch (e) {
      err.textContent = e.message;
      err.hidden = false;
    } finally {
      btn.disabled = false;
    }
  });

  $("#logoutBtn").onclick = async () => {
    try { await api.post("/api/auth/logout", {}); } catch (_) { /* уже вышли */ }
    localStorage.removeItem("careerlab.profile");
    location.reload();
  };

  // Окно тарифов: открывается из шапки и с экрана блокировки, закрывается
  // крестиком, Escape и «Отмена». Escape обрабатывается локально, чтобы не
  // закрывать соседние окна по ошибке.
  const plansOpen = $("#plansOpen");
  if (plansOpen) plansOpen.onclick = () => openPlans();
  const plansClose = $("#plansClose");
  if (plansClose) plansClose.onclick = closePlans;
  const plansCancel = $("#plansCancel");
  if (plansCancel) plansCancel.onclick = closePlans;
  const plansPay = $("#plansPay");
  if (plansPay) plansPay.onclick = () => payChosenPlan();
  const plansModal = $("#plansModal");
  if (plansModal) {
    plansModal.addEventListener("click", (ev) => {
      if (ev.target === plansModal) closePlans();
    });
    document.addEventListener("keydown", (ev) => {
      if (ev.key === "Escape" && !plansModal.classList.contains("hidden")) {
        ev.stopPropagation();
        closePlans();
      }
    }, true);
  }

  // Письмо родителю могло не дойти или попасть в спам. Отправить заново
  // может только владелец аккаунта — кнопка есть в его профиле.
  const resend = $("#parentResend");
  if (resend) {
    resend.onclick = async () => {
      resend.disabled = true;
      try {
        const r = await api.post("/api/auth/parent/resend", {});
        notify(r.note || "готово", !r.sent);
      } catch (e) {
        notify(e.message, true);
      } finally {
        resend.disabled = false;
      }
    };
  }

  // Смена почты родителя: опечатку в адресе можно исправить, пока согласие
  // не подтверждено. Условия (младше 14, не подтверждено) проверяет сервер —
  // кнопка лишь зовёт; после успеха блок скрывается через renderAccount.
  const emailSave = $("#parentEmailSave");
  if (emailSave) {
    emailSave.onclick = async () => {
      const input = $("#parentEmailInput");
      const msg = $("#parentEmailMsg");
      const email = ((input && input.value) || "").trim();
      const say = (text, ok) => {
        if (!msg) return;
        msg.textContent = text;
        msg.hidden = false;
        msg.classList.toggle("ok", !!ok);
      };
      if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) {
        say("Введите почту родителя вида name@example.ru", false);
        return;
      }
      emailSave.disabled = true;
      try {
        const r = await api.post("/api/auth/parent/email", { parent_email: email });
        say(r.note || "готово", true);
        auth.parent = r.parent || auth.parent;
        if (input) input.value = "";
        renderAccount();
      } catch (e) {
        say(e.message, false);
      } finally {
        emailSave.disabled = false;
      }
    };
  }

  // Ввод двух кодов (ребёнок <14): свой код подтверждает почту, код родителя
  // — согласие на обработку данных. Оба отправляются одним запросом.
  const codeSubmit = $("#parentCodeSubmit");
  if (codeSubmit) {
    const codeMsg = $("#parentCodeMsg");
    const say = (text, ok) => {
      if (!codeMsg) return;
      codeMsg.textContent = text;
      codeMsg.hidden = false;
      codeMsg.classList.toggle("ok", !!ok);
    };
    codeSubmit.onclick = async () => {
      const childEl = $("#childCode");
      const parentEl = $("#parentCode");
      const child = ((childEl && childEl.value) || "").trim();
      const parent = ((parentEl && parentEl.value) || "").trim();
      const childOk = /^\d{4}$/.test(child);
      const parentOk = /^\d{4}$/.test(parent);
      // Родительского поля может не быть вовсе (14 и старше): тогда
      // просим один код, а не «оба».
      const twoCodes = parentEl && !parentEl.closest("label").hidden;
      if (!childOk && !parentOk) {
        say(twoCodes
            ? "Введите оба кода — по 4 цифры из каждого письма."
            : "Введите код из письма на вашу почту — 4 цифры.", false);
        return;
      }
      codeSubmit.disabled = true;
      try {
        const body = {};
        if (childOk) body.code_child = child;
        if (parentOk) body.code_parent = parent;
        const r = await api.post("/api/auth/parent/code", body);
        say(r.note || "Готово.", true);
        // Оба кода приняты: сохраняем отложенную анкету, если она была.
        const pending = localStorage.getItem("careerlab.pendingProfile");
        let prof = null;
        if (pending) {
          try {
            prof = await api.post("/api/profiles", JSON.parse(pending));
            state.profileId = prof.id;
            localStorage.setItem("careerlab.profile", prof.id);
            localStorage.removeItem("careerlab.pendingProfile");
          } catch (e) {
            notify("Коды приняты, но анкета не сохранилась: " + e.message, true);
          }
        }
        // Обновляем экран без перезагрузки: полная перезагрузка после кодов
        // показывала окно входа, если сессия в браузере не сохранилась.
        auth.parent = r.parent || auth.parent;
        auth.email_confirm = r.email_confirm || auth.email_confirm;
        hideAuth();
        renderAccount();
        if (prof) {
          await selectProfile(prof.id);
          await loadPeople();
          $("#saved").textContent = "сохранено";
        }
        codeSubmit.disabled = false;
      } catch (e) {
        say(e.message, false);
        codeSubmit.disabled = false;
      }
    };
  }

  // Ввод кода на экране блокировки (доступ закрыт неподтверждённой почтой,
  // 14+). Тот же маршрут, что и у блока в профиле, но после успеха — полная
  // перезагрузка: экран блокировки снят, приложение должно отрисоваться заново.
  const blockedSubmit = $("#blockedCodeSubmit");
  if (blockedSubmit) {
    const msg = $("#blockedCodeMsg");
    const say = (text, ok) => {
      if (!msg) return;
      msg.textContent = text;
      msg.hidden = false;
      msg.classList.toggle("ok", !!ok);
    };
    // Человек заполнил анкету до регистрации: скажем сразу, что она не
    // потерялась и сохранится вместе с открытием доступа.
    if (localStorage.getItem("careerlab.pendingProfile")) {
      say("Анкета, которую вы заполнили, сохранится сразу после кода.", true);
    }
    blockedSubmit.onclick = async () => {
      const el = $("#blockedCode");
      const code = ((el && el.value) || "").trim();
      if (!/^\d{4}$/.test(code)) {
        say("Введите код из письма — 4 цифры.", false);
        return;
      }
      blockedSubmit.disabled = true;
      try {
        await api.post("/api/auth/parent/code", { code_child: code });
        // Код принят — доступ открыт. Анкета, которую человек заполнил до
        // регистрации, ждала в localStorage: раньше сервер её не принял,
        // пока почта не подтверждена. Сохраняем сейчас, иначе после
        // перезагрузки человек увидел бы пустую форму вместо своих данных.
        const pending = localStorage.getItem("careerlab.pendingProfile");
        if (pending) {
          try {
            const prof = await api.post("/api/profiles", JSON.parse(pending));
            if (prof && prof.id) {
              localStorage.setItem("careerlab.profile", prof.id);
            }
            localStorage.removeItem("careerlab.pendingProfile");
          } catch (_) {
            // Не сохранилось — оставляем в localStorage: boot() вернёт
            // данные в форму, ничего не потеряется.
          }
        }
        // Перезагружаемся, чтобы boot() отрисовал приложение вместо
        // экрана блокировки.
        location.reload();
      } catch (e) {
        say(e.message, false);
        blockedSubmit.disabled = false;
      }
    };
    const blockedResend = $("#blockedResend");
    if (blockedResend) {
      blockedResend.onclick = async () => {
        blockedResend.disabled = true;
        try {
          const r = await api.post("/api/auth/parent/resend", {});
          say(r.note || "Код отправлен заново.", !r.sent);
        } catch (e) {
          say(e.message, false);
        } finally {
          blockedResend.disabled = false;
        }
      };
    }
  }

  // Письмо с кодом подтверждения почты могло не дойти или попасть в спам.
  // Кнопка «Отправить заново» общая (см. #parentResend): маршрут
  // /api/auth/parent/resend сам решает, слать код родителя или код почты.

  // «Забыли пароль?» — просим ссылку на указанную почту. Если почта не
  // зарегистрирована, сервер ответит всё равно «отправили»: иначе форму
  // можно использовать, чтобы узнать, кто есть в базе.
  const forgot = $("#authForgot");
  if (forgot) {
    forgot.onclick = async () => {
      const err = $("#authError");
      err.classList.remove("ok");
      const email = $("#authEmail").value.trim();
      if (!email) {
        err.textContent = "Введите почту и нажмите «Забыли пароль?» ещё раз.";
        err.hidden = false;
        $("#authEmail").focus();
        return;
      }
      const btn = $("#authSubmit");
      btn.disabled = true;
      try {
        const r = await api.post("/api/auth/forgot", { email });
        err.textContent = r.message || "Если такая почта есть, ссылка отправлена.";
        err.classList.add("ok");
        err.hidden = false;
      } catch (e) {
        err.textContent = e.message;
        err.hidden = false;
      } finally {
        btn.disabled = false;
      }
    };
  }
}


$("#form").addEventListener("submit", submitForm);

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

$$("#portraitToggle button").forEach((b) => {
  b.onclick = () => {
    $$("#portraitToggle button").forEach((x) => x.classList.remove("on"));
    b.classList.add("on");
    state.portraitMode = b.dataset.mode === "1";
    localStorage.setItem("careerlab.portraitTests", state.portraitMode ? "1" : "0");
    loadPortrait();
  };
});

$("#importFile").onchange = async (ev) => {
  const file = ev.target.files[0];
  if (!file) return;
  try {
    const text = await file.text();
    const blob = JSON.parse(text);
    const prof = await api.post("/api/import", blob);
    state.profileId = prof.id;
    localStorage.setItem("careerlab.profile", prof.id);
    await boot();
    notify(`Импортирован профиль: ${prof.birth.name}`);
  } catch (e) {
    notify("Не удалось импортировать: " + e.message, true);
  }
  ev.target.value = "";
};

$("#exportAll").onclick = () => {
  const blob = new Blob([JSON.stringify(state.profiles, null, 2)], { type: "application/json" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "careerlab-profiles-index.json";
  a.click();
  URL.revokeObjectURL(a.href);
};

// Restore the saved portrait toggle
$$("#portraitToggle button").forEach((b) => {
  b.classList.toggle("on", (b.dataset.mode === "1") === state.portraitMode);
});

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

// Фильтр по направлению: "" — все; profDirBest — лучший % в направлении.
let profDir = "";
let profDirBest = {};
let profDirList = [];


const AXIS_RU_SHORT = {
  structure: "Структура", analysis: "Анализ", creativity: "Творчество",
  communication: "Общение", leadership: "Лидерство", empathy: "Эмпатия",
  risk: "Скорость и риск", detail: "Точность", autonomy: "Самостоятельность",
  learning: "Обучаемость", stability: "Устойчивость", physical: "Движение",
};

function renderProfMatches(matches) {
  const box = $("#profTop");
  profShown = matches;
  if (!matches.length) {
    box.innerHTML = "<div class=\"empty\">Нет совпадений</div>";
    return;
  }
  box.innerHTML = matches.map((m, i) => {
    const color = PROF_COLORS[i % PROF_COLORS.length];
    // Полоса рисует честный процент. Раньше шкала начиналась с 50
    // ((score-50)/50), из-за чего все профессии до 50% выглядели нулевыми:
    // значение было в подписи, но не в полосе.
    const bar = Math.max(0, Math.min(100, m.score));
    const axes = Object.entries(m.axes_breakdown || {})
      .sort((a, b) => b[1] - a[1])
      .slice(0, 5)
      .map(([k, v]) => `<span class="chip">${AXIS_RU_SHORT[k] || k}: ${v}%</span>`)
      .join("");
    // Процент — «похожесть на требования профессии», а не «доля требуемого,
    // которую человек закрывает»: сравнение идёт с усреднённым профилем
    // каталога. Поэтому 20 % — обычное дело, а не ошибка.
    return `<div class="profMatch" data-idx="${i}" title="Похожесть профиля на требования профессии. Низкие числа нормальны: сравнивается со средней профессией каталога">
      <div class="profMatchHead">
        <span class="profScore" style="color:${color}">${m.score}%</span>
        <span class="profName">${esc(m.name)}</span>
        <span class="profScore" style="color:#888;font-size:12px">оси=${m.axes_score}% ри=${m.riasec_score}%</span>
      </div>
      <div class="profBar"><i style="width:${bar}%;background:${color}"></i></div>
      <div class="profChips">${axes}</div>
    </div>`;
  }).join("");
}

// ---------------------------------------------------------------- профессии:
// модалка с деталями и скрытым деревом роста.
// Дерево подгружается лениво: строится один раз на сервере и кэшируется.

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
  const chips = (list) => (list || [])
    .map((a) => `<button class="ptreeChip" data-prof="${esc(a.name)}">${esc(a.name)} <i>${a.score}%</i></button>`)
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
      : ""}`;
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

function showProfModal(m) {
  const modal = $("#profModal");
  const body = $("#profModalBody");
  if (!modal || !body) return;

  const dir = m.direction_name || m.direction || "";
  const duties = (m.duties || []).length
    ? `<div class="profModalSection"><h4>Что делаете каждый день</h4>
         <ul>${m.duties.map((d) => `<li>${esc(d)}</li>`).join("")}</ul></div>`
    : "";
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
    <h3 class="profModalTitle">${esc(m.name)}</h3>
    <div class="profModalMeta">
      <span class="chip" style="color:#38bdf8">совпадение ${m.score}%</span>
      ${dir ? `<span class="chip">${esc(dir)}</span>` : ""}
      <span class="chip">оси ${m.axes_score}% · interests ${m.riasec_score}%</span>
    </div>
    ${duties}
    <div class="profModalSection"><h4>Что здесь ценится</h4>
      <div class="profModalAxes">${axes}</div></div>
    ${riasec ? `<div class="profModalSection"><h4>Кому подходит по интересам</h4>
      <div class="profChips">${riasec}</div></div>` : ""}
    <details class="profTree">
      <summary>Как расти в профессии</summary>
      <div class="ptreeSlot" data-prof="${esc(m.name)}"></div>
    </details>`;

  modal.classList.remove("hidden");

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
      api.get(`/api/professions/compare?profile=${state.profileId}&name=${encodeURIComponent(name)}`)
        .then((m) => showProfModal(m))
        .catch((err) => { const s = $("#profModalBody .ptreeLoading"); if (s) s.textContent = err.message; });
    }
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") closeProfModal();
  });
}

async function initProfessions() {
  if (!state.profileId) return;
  const st = $("#profStatus");
  st.textContent = "загрузка";
  st.className = "tag";
  try {
    // Загружаем весь каталог (сейчас 645 профессий по 20 направлениям)
    const d = await api.get(`/api/professions/match?profile=${state.profileId}&limit=700`);
    profMatchesAll = (d.matches || []);

    // Процент направления считается от уже загруженных совпадений — нового
    // запроса нет, а данные ровно те же, что показаны в списке ниже.
    profDirBest = {};
    profMatchesAll.forEach((m) => {
      const b = profDirBest[m.direction];
      if (b === undefined || m.score > b) profDirBest[m.direction] = m.score;
    });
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

function filterProfessions() {
  const query = ($("#profSearch").value || "").toLowerCase().trim();
  let filtered = profMatchesAll;
  if (profDir) filtered = filtered.filter(m => m.direction === profDir);
  if (query) filtered = filtered.filter(m => m.name.toLowerCase().includes(query));
  renderProfMatches(filtered);
}

$("#profSearch").addEventListener("input", filterProfessions);

// ------------------------------------------------- фильтр по направлению
//
// % направления = лучшее совпадение среди его профессий: направление стоит
// оценивать по его сильнейшей роли, а не по средней температуре.
// Сами переменные состояния объявлены выше, рядом с profMatchesAll.

// Цвет — по абсолютной шкале, а не «относительно худшего»: один и тот же
// процент обязан выглядеть одинаково у разных людей. Лучшее совпадение
// направления на живых профилях лежит в 42…90 %, поэтому шкала привязана к
// этому отрезку, иначе все 20 плашек были бы одного цвета.
function dirColor(pct) {
  const t = Math.max(0, Math.min(1, (pct - 40) / 50));
  return `hsl(${(4 + t * 140).toFixed(0)}, 78%, ${(54 + t * 6).toFixed(0)}%)`;
}

function renderDirMenu(directions) {
  profDirList = directions
    .map((d) => ({ id: d.id, name: d.name, count: d.count || 0,
                   best: profDirBest[d.id] || 0 }))
    .sort((a, b) => b.best - a.best);

  const menu = $("#profDirMenu");
  const rows = profDirList.map((d) => `
    <div class="dirRow${d.id === profDir ? " on" : ""}" role="option"
         tabindex="-1" data-dir="${esc(d.id)}"
         title="Лучшее совпадение в направлении — ${d.best}% из ${d.count} профессий">
      <span class="dirName">${esc(d.name)}</span>
      <span class="dirCount">${d.count}</span>
      <span class="dirPct" style="color:${dirColor(d.best)};border-color:${dirColor(d.best)}">${d.best}%</span>
    </div>`).join("");
  menu.innerHTML = `<div class="dirRow${profDir ? "" : " on"}" role="option"
        tabindex="-1" data-dir="">
      <span class="dirName">Все направления</span>
      <span class="dirCount">${profMatchesAll.length}</span>
      <span class="dirPct">список</span>
    </div>` + rows;
}

function applyDirFilter() {
  const btn = $("#profDirBtn");
  const lab = btn.querySelector(".dirBtnLab");
  const d = profDirList.find((x) => x.id === profDir);
  if (d) {
    lab.innerHTML = `${esc(d.name)} <b style="color:${dirColor(d.best)}">${d.best}%</b>`;
  } else {
    const top = profDirList[0];
    lab.textContent = "Все направления" + (top ? ` · топ ${top.best}%` : "");
  }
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
  renderDirMenu(profDirList.map((d) => ({ id: d.id, name: d.name, count: d.count })));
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

initTooltips();
boot();
