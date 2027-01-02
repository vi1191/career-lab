﻿﻿﻿﻿﻿﻿﻿﻿﻿﻿﻿﻿﻿﻿﻿﻿﻿﻿﻿﻿﻿﻿﻿﻿﻿﻿﻿﻿﻿﻿﻿﻿﻿﻿﻿﻿﻿﻿﻿﻿﻿﻿﻿// Career Lab — profile, portrait, people. Тесты живут во вкладке «Портрет».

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
// account.js подключается после app.js и видит тот же объект, а не свою
// копию флагов: иначе состояние входа расходилось бы между файлами.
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
  // null, а не []: paintSlim (account.js) решает по state.profiles,
  // загружены ли анкеты, и снимает раннюю раскладку early.js только
  // тогда. Пустой массив эту проверку проходил, и при F5 сайдбар
  // «Данные рождения» мелькал до ответа /api/profiles, а потом снова
  // прятался. null означает «ещё не загружено», [] — «загружено и пусто».
  profiles: null,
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

// ------------------------------------------------- звёздная карта рождения
//
// Вместо абстрактной солнечной системы герой «Профиля» показывает собственное
// небо человека: положения Солнца, Луны, ASC, MC и восьми планет в момент
// рождения (p.sky — та же натальная карта, что и в расчёте). Кольцо зодиака
// поделено на 12 знаков, планеты стоят по эклиптической долготе (знак +
// градус), линии аспектов соединяют точки карты (p.aspects — считает
// core.birth.aspects, второй таблицы углов у фронта нет), тонкая линия
// горизонта — ASC и точку «я восхожу». Разметки домов на кольце нет: карта
// должна читаться за секунду, смыслы домов даёт карточка планеты. Ниже карты
// — машина времени (ensureSkyFrames и wireTimeMachine): ползунок ведёт небо
// от рождения до сегодня. Звёздный фон детерминированный: сид — дата и место
// рождения, один человек всегда видит одно и то же небо.

// Геометрия карты (viewBox 380×380): центр, внешнее кольцо зодиака, внутреннее
// кольцо домов и радиус орбиты планет. Общая у birthWheelHtml (рисование) и
// applySkyPose (машина времени неба переставляет точки на той же геометрии).
const BW_C = 190, BW_R = 176, BW_RIN = 148, BW_RP = 108;

// Знаки зодиака: имя, glyph, цвет — декоративная таблица (смысл знаков живёт
// в core/symbols.py и глоссарии, здесь только рисование).
const ZODIAC_WHEEL = [
  ["Овен", "♈", "#ff8a5c"], ["Телец", "♉", "#7dd3a0"], ["Близнецы", "♊", "#7dd3fc"],
  ["Рак", "♋", "#60a5fa"], ["Лев", "♌", "#fb923c"], ["Дева", "♍", "#86efac"],
  ["Весы", "♎", "#a5b4fc"], ["Скорпион", "♏", "#818cf8"], ["Стрелец", "♐", "#fbbf24"],
  ["Козерог", "♑", "#94a3b8"], ["Водолей", "♒", "#67e8f9"], ["Рыбы", "♓", "#93c5fd"],
];

// Точки карты: подпись, glyph, цвет, радиус маркера. У ASC и MC маркер —
// ромб без glyph, подпись выносится наружу.
const SKY_POINTS = {
  sun: { ru: "Солнце", glyph: "☉", color: "#fbbf24", r: 12 },
  moon: { ru: "Луна", glyph: "☽", color: "#e2e8f0", r: 12 },
  asc: { ru: "Асцендент", glyph: "ASC", color: "#34d399", r: 0 },
  mc: { ru: "Середина неба", glyph: "MC", color: "#a78bfa", r: 0 },
  mercury: { ru: "Меркурий", glyph: "☿", color: "#cbd5e1", r: 8.5 },
  venus: { ru: "Венера", glyph: "♀", color: "#fde68a", r: 8.5 },
  mars: { ru: "Марс", glyph: "♂", color: "#f87171", r: 8.5 },
  jupiter: { ru: "Юпитер", glyph: "♃", color: "#fdba74", r: 9.5 },
  saturn: { ru: "Сатурн", glyph: "♄", color: "#fde047", r: 9.5 },
  uranus: { ru: "Уран", glyph: "♅", color: "#a78bfa", r: 8.5 },
  neptune: { ru: "Нептун", glyph: "♆", color: "#67e8f9", r: 8.5 },
  pluto: { ru: "Плутон", glyph: "♇", color: "#94a3b8", r: 8 },
};

// Символы планет шрифтом рисуются по-разному (☽ и ♄ в некоторых шрифтах
// выглядят как «кружок» и «стрелка»): в SVG каждый glyph заворачиваем в
// <text> с шрифтовым стеком, где glyph-символы гарантированы (Segoe UI
// Symbol на Windows, Noto Sans Symbols на Linux/Android).
const GLYPH_FONT = "'Segoe UI Symbol','Noto Sans Symbols','Noto Sans Symbols 2',sans-serif";

// Порядок рисования: сначала Солнце и Луна (они главные), потом ASC и MC,
// затем планеты — «сборка неба» идёт от главного к частному.
const SKY_ORDER = ["sun", "moon", "asc", "mc", "mercury", "venus", "mars",
  "jupiter", "saturn", "uranus", "neptune", "pluto"];

// Фаза Луны → glyph в центре карты. Имена приходят из core.birth.moon_phase_name,
// glyph — только украшение.
const PHASE_GLYPHS = {
  "Новолуние": "🌑", "Молодая растущая": "🌒", "Первая четверть": "🌓",
  "Растущая": "🌔", "Полнолуние": "🌕", "Убывающая": "🌖",
  "Последняя четверть": "🌗", "Старая убывающая": "🌘",
};

// Короткие подписи домов — украшение карты и карточки; веса и смысл домов
// для расчёта живут в core/work_conditions.py (HOUSE_WEIGHTS), здесь своего
// набора смыслов расчёта нет.
const HOUSE_LABELS = {
  1: "образ", 2: "деньги", 3: "общение", 4: "дом", 5: "творчество",
  6: "работа", 7: "партнёры", 8: "кризисы", 9: "обучение", 10: "карьера",
  11: "команды", 12: "уединение",
};

// Что значит дом, где стоит планета: одна строка для карточки. Формулировки
// те же, что у HOUSE_WEIGHTS в core/work_conditions.py (там это числа для
// расчёта, здесь — слова для чтения).
const HOUSE_MEANINGS = {
  1: "как тебя видят другие: образ и темп",
  2: "деньги и свои ресурсы: что ты умеешь зарабатывать",
  3: "общение и короткие поездки: слово и учёба",
  4: "дом и корни: тыл, семья, внутренняя опора",
  5: "творчество и игра: то, что делаешь ради удовольствия",
  6: "работа и режим: ежедневное дело и порядок",
  7: "партнёры и клиенты: договоры и отношения",
  8: "кризисы и чужие ресурсы: риск и большие перемены",
  9: "обучение и смысл: дальние страны, другие культуры и картина мира",
  10: "карьера и статус: позиция, которую видят другие",
  11: "команды и планы: сообщество, друзья, проекты",
  12: "уединение: закрытая работа и восстановление",
};

// Номер whole-sign дома точки карты: ((долгота − долгота ASC) // 30) + 1 —
// то же правило, что в core/work_conditions._house_of.
function houseOf(p, key) {
  const sky = p.sky || {};
  const s = sky[key], asc = sky.asc;
  if (!s || !asc) return null;
  const idx = {};
  ZODIAC_WHEEL.forEach(([n], i) => { idx[n] = i; });
  if (idx[s.sign] === undefined || idx[asc.sign] === undefined) return null;
  const lon = idx[s.sign] * 30 + (s.degree || 0);
  return Math.floor(((lon - idx[asc.sign] * 30) % 360) / 30) + 1;
}

// Паспорт смысла (планеты, фазы Луны) грузится один раз на страницу:
// источник один — core/symbols.py, endpoint /api/symbols.
async function ensureSymbols() {
  if (!state.symbols) {
    try { state.symbols = await api.get("/api/symbols"); }
    catch (e) { state.symbols = {}; }
  }
  return state.symbols;
}

// Карточка точки карты: что за планета, в каком знаке и доме, какие аспекты
// строит. Смыслы берутся из /api/symbols и глоссария — второго набора фраз
// у фронта нет.
async function showWheelCard(p, key, card) {
  if (!card) return;
  const sky = p.sky || {};
  const s = sky[key] || {};
  const meta = SKY_POINTS[key] || { ru: key, color: "#94a3b8" };
  const h = houseOf(p, key);
  const sym = await ensureSymbols();
  const pl = (sym.planets || {})[key];
  const gl = (state.glossary || {}).sky || {};
  const meaning = pl ? pl.meaning : gl[key];
  const asps = (p.aspects || [])
    .filter((a) => a.a === key || a.b === key)
    .map((a) => {
      const other = SKY_POINTS[a.a === key ? a.b : a.a] || { ru: a.b };
      const col = a.kind === "tension" ? "#f87171" : "#38bdf8";
      const word = a.kind === "tension" ? "напряжение" : "гармония";
      return `<span style="color:${col}">${esc(a.name)} ` +
        `${esc(other.ru)} · ${word}</span>`;
    }).join(", ");
  card.innerHTML =
    `<button type="button" class="bwClose" aria-label="Закрыть"` +
    ` title="Закрыть (или клик по той же планетой ещё раз)">×</button>` +
    `<h4 style="color:${meta.color}">${esc(meta.ru)}` +
    `${s.retro ? " · ретроградная" : ""} — ${esc(String(s.sign || ""))}` +
    ` ${s.degree || 0}°</h4>` +
    (h ? `<div class="muted">Дом ${h} · ${esc(HOUSE_MEANINGS[h] || "")}` +
      `${key === "asc" ? " · с этого дома начинается карта" : ""}</div>` : "") +
    (meaning ? `<div style="margin-top:4px">${esc(meaning)}</div>` : "") +
    (pl && pl.why
      ? `<div class="muted" style="margin-top:2px">Почему: ${esc(pl.why)}</div>`
      : "") +
    (asps ? `<div style="margin-top:6px">${asps}</div>` : "");
  card.hidden = false;
}

// Переход к небу героя из других блоков страницы («Небо» в слоях, клики по
// планетам в прогнозе): плавно прокрутить к герою и вспышкой показать, о чём
// речь. Флейш перезапускается принудительным reflow, иначе повторный клик
// во время анимации её не перезапустит.
function gotoWheel() {
  const hero = document.querySelector(".hero");
  if (hero) hero.scrollIntoView({ behavior: "smooth", block: "start" });
  const wheel = document.querySelector(".heroWheel .birthWheel");
  if (!wheel) return;
  wheel.classList.remove("flash");
  void wheel.getBoundingClientRect();
  wheel.classList.add("flash");
  setTimeout(() => wheel.classList.remove("flash"), 1800);
}

// Формы названий планет в тексте прогноза (именительный и творительный падеж
// — core/forecast.py вставляет их в шаблоны в обеих формах). Кликабельная
// ссылка ведёт к карте рождения: планета в прогнозе и планета на карте —
// одно и то же тело, человек должен мочь перейти от одного к другому.
// Границы слова прописаны явно: \b в JS работает только по ASCII, и для
// кириллицы он не сработал бы ни с пробелом, ни с дефисом.
const PLANET_FORMS = [
  ["sun", "солнц(?:е|а|у|ем)"],
  ["moon", "лун(?:а|ы|у|е|ой)"],
  ["mercury", "меркури(?:й|я|ю|ем)"],
  ["venus", "венер(?:а|ы|е|ой)"],
  ["mars", "марс(?:а|у|ом)?"],
  ["jupiter", "юпитер(?:а|у|ом)?"],
  ["saturn", "сатурн(?:а|у|ом)?"],
  ["uranus", "уран(?:а|у|ом)?"],
  ["neptune", "нептун(?:а|у|ом)?"],
  ["pluto", "плутон(?:а|у|ом)?"],
];

// Текст (уже экранированный) -> текст с кликабельными планетами. Ссылки
// не вкладываем внутрь уже размеченных span'ов: применяем один раз к
// каждому полю прогноза, поэтому пересечений разметки не возникает.
function planetLink(escaped) {
  let out = escaped;
  for (const [key, body] of PLANET_FORMS) {
    const re = new RegExp(
      "(^|[^А-Яа-яЁёA-Za-z])(" + body + ")(?=[^А-Яа-яЁёA-Za-z]|$)", "gi");
    out = out.replace(re, (_m, pre, word) =>
      pre + `<span class="fcPlanet" data-key="${key}"` +
      ` title="Показать на карте рождения">${word}</span>`);
  }
  return out;
}

function birthWheelHtml(p) {
  const sky = p.sky || {};
  const b = p.birth || {};
  const C = BW_C, R = BW_R, RIN = BW_RIN, RP = BW_RP;
  const signIdx = {};
  ZODIAC_WHEEL.forEach(([name], i) => { signIdx[name] = i; });
  // 0° Овна — сверху, долгота растёт по часовой стрелке.
  const pos = (lon, r) => {
    const a = (lon - 90) * Math.PI / 180;
    return [C + r * Math.cos(a), C + r * Math.sin(a)];
  };
  const lonOf = (k) => {
    const s = sky[k];
    if (!s) return null;
    const i = signIdx[s.sign];
    if (i === undefined) return null;
    return i * 30 + (s.degree || 0);
  };

  // Детерминированный звёздный фон: сид — дата и место рождения.
  let seed = 0;
  const seedStr = (b.date || "") + "|" + (b.place || "");
  for (let i = 0; i < seedStr.length; i++) {
    seed = (seed * 31 + seedStr.charCodeAt(i)) >>> 0;
  }
  const rnd = () => {
    seed = (seed * 1664525 + 1013904223) >>> 0;
    return seed / 4294967296;
  };
  let stars = "";
  for (let i = 0; i < 42; i++) {
    const ang = rnd() * Math.PI * 2;
    const rad = 24 + Math.sqrt(rnd()) * 118;
    const x = C + rad * Math.cos(ang), y = C + rad * Math.sin(ang);
    const tw = i % 4 === 0
      ? ` class="tw" style="animation-delay:${(rnd() * 4).toFixed(1)}s"` : "";
    stars += `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}"` +
      ` r="${(0.5 + rnd() * 1.1).toFixed(1)}" fill="#cbd5e1"` +
      ` opacity="${(0.12 + rnd() * 0.4).toFixed(2)}"${tw}/>`;
  }

  // Горизонт: одна линия через центр от ASC до противоположной точки —
  // плоскость «восходящего». Вместо двенадцати делений домов и номеров
  // карта тише и понятнее; смыслы домов, где стоят планеты, даёт карточка
  // планеты (HOUSE_MEANINGS), а не разметка на кольце.
  let horizon = "";
  const ascLon = lonOf("asc");
  if (ascLon !== null) {
    const [hx1, hy1] = pos(ascLon, RIN);
    const [hx2, hy2] = pos(ascLon + 180, RIN);
    horizon = `<line class="bw-horizon" x1="${hx1.toFixed(1)}" y1="${hy1.toFixed(1)}"` +
      ` x2="${hx2.toFixed(1)}" y2="${hy2.toFixed(1)}"` +
      ` stroke="rgba(148,163,184,.2)" stroke-width="1">` +
      `<title>Линия горизонта: ASC — точка «я восхожу»</title></line>`;
  }

  // Кольцо зодиака: деления на знаки, glyph каждого знака его цветом.
  // Поверх кольца — невидимый сектор на каждый знак (.bw-zodHit): наведение
  // подсвечивает glyph знака (проводка в renderHero), кольцо отзывается на
  // курсор, не требуя точного попадания в маленький glyph.
  let zod = "";
  ZODIAC_WHEEL.forEach(([name, sym, color], i) => {
    const a0 = (i * 30 - 90) * Math.PI / 180;
    zod += `<line x1="${(C + RIN * Math.cos(a0)).toFixed(1)}"` +
      ` y1="${(C + RIN * Math.sin(a0)).toFixed(1)}"` +
      ` x2="${(C + R * Math.cos(a0)).toFixed(1)}"` +
      ` y2="${(C + R * Math.sin(a0)).toFixed(1)}"` +
      ` stroke="rgba(148,163,184,.3)" stroke-width="1"/>`;
    const am = ((i * 30 + 15) - 90) * Math.PI / 180;
    const rm = (RIN + R) / 2;
    zod += `<text class="bw-zodSign" data-sign="${esc(name)}"` +
      ` x="${(C + rm * Math.cos(am)).toFixed(1)}"` +
      ` y="${(C + rm * Math.sin(am)).toFixed(1)}" text-anchor="middle"` +
      ` dominant-baseline="central" font-size="15" font-family="${GLYPH_FONT}"` +
      ` fill="${color}" style="--sign-color: ${color}">${sym}<title>${esc(name)}</title></text>`;
    const a1 = ((i + 1) * 30 - 90) * Math.PI / 180;
    zod += `<path class="bw-zodHit" data-sign="${esc(name)}" fill="transparent"` +
      ` pointer-events="all"` +
      ` d="M${(C + RIN * Math.cos(a0)).toFixed(1)},${(C + RIN * Math.sin(a0)).toFixed(1)}` +
      ` L${(C + R * Math.cos(a0)).toFixed(1)},${(C + R * Math.sin(a0)).toFixed(1)}` +
      ` A${R},${R} 0 0 1 ${(C + R * Math.cos(a1)).toFixed(1)},${(C + R * Math.sin(a1)).toFixed(1)}` +
      ` L${(C + RIN * Math.cos(a1)).toFixed(1)},${(C + RIN * Math.sin(a1)).toFixed(1)}` +
      ` A${RIN},${RIN} 0 0 0 ${(C + RIN * Math.cos(a0)).toFixed(1)},${(C + RIN * Math.sin(a0)).toFixed(1)} Z">` +
      `<title>${esc(name)}</title></path>`;
  });

  // Линии аспектов: напряжение — тёплым, гармония — холодным. Соединения
  // (blend) не рисуем: точки стоят в одном месте, линия была бы нулевой.
  const pts = {};
  SKY_ORDER.forEach((k) => { const lon = lonOf(k); if (lon !== null) pts[k] = lon; });
  let asp = "";
  (p.aspects || []).forEach((a, i) => {
    if (a.kind === "blend") return;
    const la = pts[a.a], lb = pts[a.b];
    if (la === undefined || lb === undefined) return;
    const [x1, y1] = pos(la, RP), [x2, y2] = pos(lb, RP);
    const col = a.kind === "tension" ? "rgba(248,113,113,.4)"
      : "rgba(56,189,248,.4)";
    const ma = SKY_POINTS[a.a], mb = SKY_POINTS[a.b];
    asp += `<line x1="${x1.toFixed(1)}" y1="${y1.toFixed(1)}"` +
      ` x2="${x2.toFixed(1)}" y2="${y2.toFixed(1)}" stroke="${col}"` +
      ` stroke-width="1" pathLength="1"` +
      ` data-a="${esc(a.a)}" data-b="${esc(a.b)}"` +
      ` style="animation-delay:${(0.5 + i * 0.06).toFixed(2)}s"` +
      `><title>${esc((ma && ma.ru) || a.a)} — ${esc((mb && mb.ru) || a.b)}:` +
      ` ${esc(a.name)}</title></line>`;
  });

  // Маркеры точек: Солнце и Луна — крупные кружки с подписью, ASC и MC —
  // ромбы с вынесенной подписью, планеты — кружки с glyph (подробности в
  // подсказке: знак, градус, ретроградность).
  //
  // Слияние: когда планеты стоят в одном знаке почти в одной долготе
  // (стеллиум), их маркеры накладываются и колесо выглядит пустым.
  // Соседние по долготе маркеры, ближе MIN_SEP° друг от друга, разводятся
  // по радиусу («стопка») — каждая планета видна отдельно. Долгота при
  // этом не меняется: радиус — только способ показать несколько точек.
  const MIN_SEP = 6;
  const sorted = SKY_ORDER
    .map((k, i) => ({ k, i, lon: lonOf(k) }))
    .filter((o) => o.lon !== null)
    .sort((a, b) => a.lon - b.lon);
  const radii = {};
  sorted.forEach((o, idx) => {
    const prev = idx > 0 ? sorted[idx - 1] : null;
    const sep = prev ? (o.lon - prev.lon + 360) % 360 : 360;
    radii[o.k] = (prev && sep < MIN_SEP) ? radii[prev.k] + 1 : 0;
  });
  // Есть ли у точки сосед в стопке (другая планета на том же секторе)?
  // Нужно, чтобы подпись крупной точки уходила вбок, когда рядом в стопке
  // стоят другие планеты (иначе подпись накрывает их).
  const hasStackNeighbor = (k) => {
    const idx = sorted.findIndex((o) => o.k === k);
    if (idx < 0) return false;
    const prev = idx > 0 ? sorted[idx - 1] : null;
    const next = idx < sorted.length - 1 ? sorted[idx + 1] : null;
    const sepPrev = prev ? (sorted[idx].lon - prev.lon + 360) % 360 : 360;
    const sepNext = next ? (next.lon - sorted[idx].lon + 360) % 360 : 360;
    return sepPrev < MIN_SEP || sepNext < MIN_SEP;
  };

  let marks = "";
  SKY_ORDER.forEach((k, i) => {
    const lon = lonOf(k);
    if (lon === null) return;
    const meta = SKY_POINTS[k];
    const s = sky[k] || {};
    const r = RP + radii[k] * 13;
    const [x, y] = pos(lon, r);
    const delay = (0.35 + i * 0.07).toFixed(2);
    const title = `${meta.ru} — ${esc(String(s.sign || ""))},` +
      ` ${s.degree || 0}°` + (s.retro ? " · ретроградная" : "");
    if (k === "asc" || k === "mc") {
      const [lx, ly] = pos(lon, r + 21);
      marks += `<g class="bw-pt" data-key="${k}" style="animation-delay:${delay}s">` +
        `<title>${title}</title>` +
        `<rect x="${(x - 6).toFixed(1)}" y="${(y - 6).toFixed(1)}"` +
        ` width="12" height="12" rx="2"` +
        ` transform="rotate(45 ${x.toFixed(1)} ${y.toFixed(1)})"` +
        ` fill="#0b1220" stroke="${meta.color}" stroke-width="1.5"/>` +
        `<text x="${lx.toFixed(1)}" y="${ly.toFixed(1)}" text-anchor="middle"` +
        ` dominant-baseline="central" font-size="10" font-weight="700"` +
        ` fill="${meta.color}">${meta.glyph}</text></g>`;
      return;
    }
    const big = meta.r >= 12;
    // Подпись крупной точки (Солнце, Луна): если точка в стопке (рядом
    // стоят другие планеты на радиусах RP+13, RP+26…), подпись уходит
    // вбок, а не наружу по радиусу — иначе она накрывает планеты стопки.
    const side = big && (radii[k] > 0 || hasStackNeighbor(k));
    const [lx, ly] = side ? [x + 26, y] : pos(lon, r + (big ? 24 : 0));
    marks += `<g class="bw-pt" data-key="${k}" style="animation-delay:${delay}s">` +
      `<title>${title}</title>` +
      (big
        ? `<circle class="bw-halo" cx="${x.toFixed(1)}" cy="${y.toFixed(1)}"` +
          ` r="${meta.r + 5}" fill="none" stroke="${meta.color}" stroke-width="1.5"/>`
        : "") +
      `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${meta.r}"` +
      ` fill="#0b1220" stroke="${meta.color}" stroke-width="1.5"/>` +
      `<text class="bw-glyph" x="${x.toFixed(1)}" y="${y.toFixed(1)}"` +
        ` text-anchor="middle"` +
        ` dominant-baseline="central" font-size="${meta.r + 1}"` +
        ` font-family="${GLYPH_FONT}" fill="${meta.color}">${meta.glyph}` +
        // ℞ есть у каждой планеты, но виден только у ретроградной:
        // машина времени неба перерисовывает положение, не пересоздавая разметку.
        `<tspan class="bw-retro" font-size="7" dy="-4"` +
        ` opacity="${s.retro ? 1 : 0}">℞</tspan></text>` +
      (big
        ? `<text x="${lx.toFixed(1)}" y="${ly.toFixed(1)}"` +
          ` text-anchor="${side ? "start" : "middle"}"` +
          ` dominant-baseline="central" font-size="10" font-weight="700"` +
          ` fill="${meta.color}">${meta.ru}</text>`
        : "") +
      `</g>`;
  });

  // Центр: свечение и фаза Луны — личная деталь неба, которую видно сразу.
  // Подпись «фаза Луны» нужна: без неё центр читается как ещё одна планета
  // и путается с точкой Луны на кольце.
  const phase = sky.phase || "";
  const pg = PHASE_GLYPHS[phase] || "🌙";
  const center =
    `<circle cx="${C}" cy="${C}" r="86" fill="url(#bwGlow)"/>` +
    `<g class="bw-center">` +
    `<text x="${C}" y="${C - 36}" text-anchor="middle"` +
    ` font-size="8" letter-spacing="1.5" fill="#64748b">ФАЗА ЛУНЫ</text>` +
    `<text class="bw-phase-glyph" x="${C}" y="${C - 8}" text-anchor="middle"` +
    ` dominant-baseline="central"` +
    ` font-size="30">${pg}<title>Фаза Луны: ${esc(phase)}</title></text>` +
    `<text class="bw-phase-name" x="${C}" y="${C + 20}" text-anchor="middle"` +
    ` font-size="9.5" fill="#94a3b8">${esc(phase)}</text>` +
    `</g>`;

  const cap = `Небо над ${esc(b.place || "местом рождения")}` +
    ` в момент рождения — знак и градус каждой точки`;
  // Метеоры: редкие вспышки по небу, позиции фиксированы (детерминизм).
  // Внешний g задаёт точку старта, внутренний — летит (CSS-анимация).
  const meteors =
    `<g transform="translate(74,54)"><g class="bw-meteor m1">` +
    `<line x1="0" y1="0" x2="-16" y2="-12"` +
    ` stroke="rgba(226,232,240,.6)" stroke-width="1"/>` +
    `<circle r="1.4" fill="#fff"/></g></g>` +
    `<g transform="translate(268,238)"><g class="bw-meteor m2">` +
    `<line x1="0" y1="0" x2="-14" y2="-11"` +
    ` stroke="rgba(226,232,240,.5)" stroke-width="1"/>` +
    `<circle r="1.2" fill="#fff"/></g></g>`;
  return `<svg class="birthWheel" viewBox="0 0 380 380">` +
    `<defs><radialGradient id="bwGlow">` +
    `<stop offset="0%" stop-color="rgba(56,189,248,.16)"/>` +
    `<stop offset="60%" stop-color="rgba(56,189,248,.05)"/>` +
    `<stop offset="100%" stop-color="rgba(56,189,248,0)"/>` +
    `</radialGradient></defs>` +
    `<circle cx="${C}" cy="${C}" r="${R}" fill="rgba(8,13,26,.55)"` +
    ` stroke="rgba(148,163,184,.28)" stroke-width="1"/>` +
    `<g class="bw-stars">${stars}</g>` +
    horizon +
    center +
    `<g class="bw-aspects">${asp}</g>` +
    `<g class="bw-zod">${zod}</g>` +
    `<g class="bw-marks">${marks}</g>` +
    `<g class="bw-meteors">${meteors}</g>` +
    `</svg><div class="bw-cap">${cap}</div>` +
    `<div class="bw-card" hidden></div>`;
}

function renderHero(p) {
  const el = card("", null);
  el.classList.add("hero");
  const b = p.birth;

  const left = document.createElement("div");
  left.className = "heroMain";
  // Время может быть пустым (человек не помнит) — тогда не показываем его,
  // вместо цифры честнее слова «время не указано». Часовой пояс (UTC+3)
  // убран из видимой строки: он ничего не говорит человеку, но нужен
  // расчёту — прячем его в подсказку строки.
  const timePart = b.time ? " · " + esc(b.time) : " · время не указано";
  left.innerHTML =
    `<div class="hero-name">${esc(b.name)}</div>
     <div class="hero-sub" title="Часовой пояс места рождения: UTC+${b.utc}">${esc(b.date)}${timePart} · ${esc(b.place)}</div>`;
  el.appendChild(left);

  const gauge = document.createElement("div");
  gauge.className = "gauge";
  // Подпись под кружком: число само по себе читается только с подсказкой.
  // Фраза «данные подтверждают друг друга» убрана по решению владельца —
  // кружок с числом и подсказка при наведении говорят этого достаточно.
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

  // Справа — звёздная карта неба в момент рождения: не абстрактная
  // солнечная система, а собственное небо человека — положения Солнца, Луны,
  // ASC, MC и восьми планет (p.sky). Общая солнечная система осталась только
  // на странице регистрации (гость). Ниже карты — машина времени: ползунок
  // «от рождения до сегодня» (wireTimeMachine).
  const solar = document.createElement("div");
  solar.className = "heroWheel";
  solar.innerHTML = birthWheelHtml(p) + timeMachineHtml(p);
  el.appendChild(solar);

  // Анимация собирается и живёт, пока герой в виде: на длинной странице
  // (черты, слои, прогноз) он не виден, а кадры Continue идти. Наблюдатель
  // ставится один раз на блок; класс .paused гасит CSS-анимации.
  if ("IntersectionObserver" in window) {
    const io = new IntersectionObserver((entries) => {
      for (const e of entries) {
        solar.querySelector(".birthWheel")
          .classList.toggle("paused", !e.isIntersecting);
      }
    }, { threshold: 0 });
    io.observe(solar);
  }

  // Карта живая: наклон следует за курсором (глубина без 3D-движка),
  // наведение на планету подсвечивает её аспекты, клик открывает карточку
  // смысла. Кнопки перехода в 3D-сцену на карте нет: она уводила человека
  // от главного — собственное небо рождения — ко второму экрану.
  const wheel = solar.querySelector(".birthWheel");
  const reduce = window.matchMedia
    && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (!reduce) {
    solar.addEventListener("mousemove", (e) => {
      const r = solar.getBoundingClientRect();
      const dx = (e.clientX - r.left) / r.width - 0.5;
      const dy = (e.clientY - r.top) / r.height - 0.5;
      wheel.style.setProperty("--ry", (dx * 7).toFixed(2) + "deg");
      wheel.style.setProperty("--rx", (-dy * 7).toFixed(2) + "deg");
    });
    solar.addEventListener("mouseleave", () => {
      wheel.style.setProperty("--rx", "0deg");
      wheel.style.setProperty("--ry", "0deg");
    });
  }
  // Кольцо зодиака отзывается на курсор: сектор под курсором подсвечивает
  // свой glyph знака (класс .hot), точного попадания в маленький glyph не нужно.
  const zodHot = (sign, on) => {
    const t = solar.querySelector('.bw-zodSign[data-sign="' + sign + '"]');
    if (t) t.classList.toggle("hot", on);
  };
  solar.addEventListener("mouseover", (e) => {
    const g = e.target.closest && e.target.closest(".bw-pt");
    if (g) {
      wheel.classList.add("focus");
      solar.querySelectorAll(
        '.bw-aspects line[data-a="' + g.dataset.key + '"],' +
        '.bw-aspects line[data-b="' + g.dataset.key + '"]')
        .forEach((l) => l.classList.add("hot"));
      return;
    }
    const hit = e.target.closest && e.target.closest(".bw-zodHit");
    if (hit) zodHot(hit.dataset.sign, true);
  });
  solar.addEventListener("mouseout", (e) => {
    const g = e.target.closest && e.target.closest(".bw-pt");
    if (g) {
      wheel.classList.remove("focus");
      solar.querySelectorAll(".bw-aspects line.hot")
        .forEach((l) => l.classList.remove("hot"));
    }
    const hit = e.target.closest && e.target.closest(".bw-zodHit");
    if (hit) zodHot(hit.dataset.sign, false);
  });
  // Карточка смысла: клик по планете открывает её, повторный клик по той же
  // планете и крестик — закрывают. Карточка живёт внутри solar, поэтому
  // клики по .bwClose ловятся здесь же.
  const cardEl = solar.querySelector(".bw-card");
  solar.addEventListener("click", (e) => {
    if (e.target.closest && e.target.closest(".bwClose")) {
      cardEl.hidden = true;
      cardEl.dataset.key = "";
      return;
    }
    const g = e.target.closest && e.target.closest(".bw-pt");
    if (!g) return;
    const key = g.dataset.key;
    if (!cardEl.hidden && cardEl.dataset.key === key) {
      cardEl.hidden = true;
      cardEl.dataset.key = "";
      return;
    }
    showWheelCard(p, key, cardEl);
    cardEl.dataset.key = key;
  });
  wireTimeMachine(p, solar);
  return el;
}

// ------------------------------------------------- машина времени неба
//
// «Вау» без усложнения первого экрана: один ползунок под картой ведёт небо
// от рождения до сегодня. Кадры берутся из /api/profiles/<id>/space (те же
// настоящие эфемериды, что и у вкладки «Космос»), кадр 0 — натальное небо
// само (p.sky, запрос не нужен). Положения между кадрами интерполируются
// вдоль движения, фаза Луны в центре течёт плавно. Аспекты принадлежат
// карте рождения, поэтому при движении они гаснут.

// Названия фаз Луны по секторам элонгации (по 45°) — те же границы и имена,
// что в core.birth.moon_phase_name. Нужны, потому что при тащении ползунка
// фаза интерполируется, а имя берётся из сектора.
const PHASE_SECTORS = [
  "Новолуние", "Молодая растущая", "Первая четверть", "Растущая",
  "Полнолуние", "Убывающая", "Последняя четверть", "Старая убывающая",
];

const MONTHS_RU = [
  "января", "февраля", "марта", "апреля", "мая", "июня",
  "июля", "августа", "сентября", "октября", "ноября", "декабря",
];

const isoOfDate = (d) => d.getFullYear() + "-" +
  String(d.getMonth() + 1).padStart(2, "0") + "-" +
  String(d.getDate()).padStart(2, "0");

function isoAddDays(iso, days) {
  const d = new Date(iso + "T00:00:00");
  d.setDate(d.getDate() + days);
  return isoOfDate(d);
}

function ruDate(iso) {
  const d = new Date(iso + "T00:00:00");
  return d.getDate() + " " + MONTHS_RU[d.getMonth()] + " " + d.getFullYear();
}

// Натальное небо как поза: долготы всех 12 точек из p.sky (знак + градус).
function birthPose(p) {
  const signIdx = {};
  ZODIAC_WHEEL.forEach(([n], i) => { signIdx[n] = i; });
  const lons = {};
  SKY_ORDER.forEach((k) => {
    const s = (p.sky || {})[k];
    if (!s || signIdx[s.sign] === undefined) return;
    lons[k] = signIdx[s.sign] * 30 + (s.degree || 0);
  });
  return { lons, retro: {} };
}

// Ответ /api/profiles/<id>/space → поза: долготы планет и точек, признаки
// ретро и скорости (°/сут, со знаком — ретро отрицательная). Фазу Луны
// отсюда не берём: она считается из элонгации (Луна − Солнце), чтобы при
// тащении ползунка фаза менялась плавно, а не прыгала.
function scenePose(sc) {
  const lons = {};
  const retro = {};
  const speed = {};
  if (sc.sun && sc.sun.lon !== undefined) lons.sun = sc.sun.lon;
  if (sc.moon && sc.moon.lon !== undefined) lons.moon = sc.moon.lon;
  (sc.planets || []).forEach((pl) => {
    lons[pl.key] = pl.lon;
    retro[pl.key] = !!pl.retro;
    if (pl.speed !== undefined && pl.speed !== null) speed[pl.key] = pl.speed;
  });
  const ang = sc.angles || {};
  if (ang.asc) lons.asc = ang.asc.lon;
  if (ang.mc) lons.mc = ang.mc.lon;
  return { lons, retro, speed };
}

// Кэш ключевых кадров на профиль: кадр 0 — натальный (локальный), кадры
// 1..n−1 — /space на равномерно расставленные даты до сегодня (~25 кадров).
// Грузятся в фоне после отрисовки героя: ползунок готов сразу, положения
// интерполируются по тем кадрам, что успели прийти.
function ensureSkyFrames(p) {
  const id = p.id || state.profileId;
  if (!id) return Promise.resolve(null);
  state.skyFrames = state.skyFrames || {};
  let cache = state.skyFrames[id];
  if (cache) return cache.promise || Promise.resolve(cache);
  const b = p.birth || {};
  const span = b.date
    ? Math.round((Date.parse(isoOfDate(new Date())) - Date.parse(b.date)) / 86400000)
    : 0;
  cache = state.skyFrames[id] = {
    span: span >= 7 ? span : 0,   // меньше недели вести нечего
    dayOffsets: [0], poses: [birthPose(p)], ready: false,
  };
  if (!cache.span) return Promise.resolve(cache);
  const step = Math.max(3, Math.round(span / 24));
  const n = Math.min(25, Math.floor(span / step) + 1);
  const offs = [];
  for (let j = 1; j < n; j++) offs.push(Math.min(j * step, span));
  offs[offs.length - 1] = span;   // последний кадр — сегодня
  cache.promise = Promise.all(offs.map((off, j) => {
    const idx = cache.poses.length;
    cache.dayOffsets.push(off);
    cache.poses.push(null);
    return api.get("/api/profiles/" + id + "/space?date=" + isoAddDays(b.date, off))
      .then((sc) => { cache.poses[idx] = scenePose(sc); })
      .catch(() => {});   // кадр не пришёл — интерполяция его обойдёт
  })).then(() => { cache.ready = true; return cache; });
  return cache.promise;
}

// Средние скорости °/сут для тел, у которых сервер не отдаёт speed:
// Солнце и Луна движутся почти равномерно, константы точны на порядок
// лучше, чем нужно для плавной картинки. ASC и MC скорости не имеют —
// для них остаётся дуга вперёд (они не бывает ретроградными).
const AVG_SPEED = { sun: 0.9856, moon: 13.176 };

// Положение неба на `days` дней от рождения: интерполяция между ближайшими
// загруженными кадрами. Кадры стоят редко (шаг ~300 дней), а Луна за такой
// шаг обегает небо 10 раз: без разбора «какую дугу прошли» планета либо
// рисовала бы короткую дугу (Луна прилипала бы к Солнцу), либо — если
// направление брать из флага ретро стартового кадра — перебегала бы
// длинную дугу назад, когда за интервал сменила направление (симптом
// «планета стоит, потом прыгает»). Дуга выбирается по скорости сервера:
// из кандидатов, сравнимых с (b−a) по модулю 360, берётся ближайшая к
// speed × интервал.
function skyPoseAt(p, days) {
  const base = birthPose(p);
  const cache = (state.skyFrames || {})[p.id || state.profileId];
  if (!cache || !cache.span || days <= 0) return base;
  const offs = cache.dayOffsets, poses = cache.poses;
  // Ищем два ближайших загруженных кадра вокруг `days` (не только «до» и
  // «после» по индексам: кадры приходят вразнобой, и если lo/hi не нашлись,
  // планета «зависала» на последнем загруженном кадре до прихода следующего).
  let lo = -1, hi = -1;
  for (let i = 0; i < poses.length; i++) {
    if (!poses[i]) continue;
    if (offs[i] <= days) lo = i;
    if (offs[i] >= days && hi < 0) hi = i;
  }
  const A = poses[lo] || base;
  if (hi < 0 || hi === lo) return A;
  const B = poses[hi];
  const span = Math.max(1, offs[hi] - offs[lo]);
  const t = (days - offs[lo]) / span;
  const lons = {};
  const keys = new Set(Object.keys(A.lons).concat(Object.keys(B.lons)));
  keys.forEach((k) => {
    const a = A.lons[k], b = B.lons[k];
    if (a === undefined || b === undefined) {
      lons[k] = a !== undefined ? a : b;
      return;
    }
    let d = (b - a + 360) % 360;   // дуга вперёд от a к b
    const sp = (A.speed && A.speed[k] !== undefined) ? A.speed[k]
      : (B.speed && B.speed[k] !== undefined) ? B.speed[k]
      : AVG_SPEED[k];
    if (sp !== undefined) {
      // разворот дуги на целое число оборотов в сторону настоящей скорости
      d += 360 * Math.round((sp * span - d) / 360);
    }
    lons[k] = (a + d * t + 720) % 360;
  });
  return { lons, retro: A.retro };
}

// Фаза Луны из позы: элонгация Луна − Солнце → сектор (имя + glyph).
function phaseOf(pose) {
  const e = (((pose.lons.moon - pose.lons.sun) % 360) + 360) % 360;
  const name = PHASE_SECTORS[Math.floor(((e + 22.5) % 360) / 45)];
  return { name, glyph: PHASE_GLYPHS[name] || "🌙" };
}

// Переставить все точки карты на новые долготы: кружки, ромбы ASC/MC,
// подписи, знак ретро, линию горизонта и фазу Луны в центре. Геометрия —
// та же, что у birthWheelHtml (BW_C / BW_RP / BW_RIN).
// Слияние пересчитывается по текущим долготе: если планеты снова разошлись,
// стопка схлопывается, если снова слиплись — разводится по радиусу.
function applySkyPose(solar, pose) {
  const wheel = solar.querySelector(".birthWheel");
  if (!wheel) return;
  const pos = (lon, r) => {
    const a = (lon - 90) * Math.PI / 180;
    return [BW_C + r * Math.cos(a), BW_C + r * Math.sin(a)];
  };
  // Стопка: соседние по долготе точки ближе MIN_SEP° разводятся по радиусу.
  const MIN_SEP = 6;
  const sorted = SKY_ORDER
    .map((k) => ({ k, lon: pose.lons[k] }))
    .filter((o) => o.lon !== undefined && o.lon !== null)
    .sort((a, b) => a.lon - b.lon);
  const radii = {};
  sorted.forEach((o, idx) => {
    const prev = idx > 0 ? sorted[idx - 1] : null;
    const sep = prev ? (o.lon - prev.lon + 360) % 360 : 360;
    radii[o.k] = (prev && sep < MIN_SEP) ? radii[prev.k] + 1 : 0;
  });
  // Сосед в стопке — та же логика, что в birthWheelHtml: подпись крупной
  // точки уходит вбок, когда рядом стоят другие планеты.
  const hasStackNeighbor = (k) => {
    const idx = sorted.findIndex((o) => o.k === k);
    if (idx < 0) return false;
    const prev = idx > 0 ? sorted[idx - 1] : null;
    const next = idx < sorted.length - 1 ? sorted[idx + 1] : null;
    const sepPrev = prev ? (sorted[idx].lon - prev.lon + 360) % 360 : 360;
    const sepNext = next ? (next.lon - sorted[idx].lon + 360) % 360 : 360;
    return sepPrev < MIN_SEP || sepNext < MIN_SEP;
  };
  SKY_ORDER.forEach((k) => {
    const lon = pose.lons[k];
    if (lon === undefined || lon === null) return;
    const g = wheel.querySelector('.bw-pt[data-key="' + k + '"]');
    if (!g) return;
    const meta = SKY_POINTS[k] || {};
    const r = BW_RP + (radii[k] || 0) * 13;
    const [x, y] = pos(lon, r);
    g.querySelectorAll("circle").forEach((c) => {
      c.setAttribute("cx", x.toFixed(1));
      c.setAttribute("cy", y.toFixed(1));
    });
    const rect = g.querySelector("rect");
    if (rect) {
      rect.setAttribute("x", (x - 6).toFixed(1));
      rect.setAttribute("y", (y - 6).toFixed(1));
      rect.setAttribute("transform",
        "rotate(45 " + x.toFixed(1) + " " + y.toFixed(1) + ")");
    }
    if (k === "asc" || k === "mc") {
      // ромб на точке, подпись вынесена наружу
      const [lx, ly] = pos(lon, r + 21);
      const t = g.querySelector("text");
      if (t) {
        t.setAttribute("x", lx.toFixed(1));
        t.setAttribute("y", ly.toFixed(1));
      }
      return;
    }
    const texts = g.querySelectorAll("text");
    if (texts[0]) {
      texts[0].setAttribute("x", x.toFixed(1));
      texts[0].setAttribute("y", y.toFixed(1));
    }
    const retro = g.querySelector(".bw-retro");
    if (retro) {
      retro.setAttribute("opacity", pose.retro && pose.retro[k] ? "1" : "0");
    }
    if (texts[1]) {
      // Подпись крупной точки в стопке — вбок (как в birthWheelHtml),
      // иначе она накрывает другие планеты стопки.
      const side = (meta.r >= 12) && ((radii[k] || 0) > 0 || hasStackNeighbor(k));
      const [lx, ly] = side ? [x + 26, y] : pos(lon, r + (meta.r >= 12 ? 24 : 0));
      texts[1].setAttribute("x", lx.toFixed(1));
      texts[1].setAttribute("y", ly.toFixed(1));
      texts[1].setAttribute("text-anchor", side ? "start" : "middle");
    }
  });
  const hz = wheel.querySelector(".bw-horizon");
  if (hz && pose.lons.asc !== undefined) {
    const [x1, y1] = pos(pose.lons.asc, BW_RIN);
    const [x2, y2] = pos(pose.lons.asc + 180, BW_RIN);
    hz.setAttribute("x1", x1.toFixed(1));
    hz.setAttribute("y1", y1.toFixed(1));
    hz.setAttribute("x2", x2.toFixed(1));
    hz.setAttribute("y2", y2.toFixed(1));
  }
  const ph = phaseOf(pose);
  const glyph = wheel.querySelector(".bw-phase-glyph");
  if (glyph && glyph.firstChild) glyph.firstChild.nodeValue = ph.glyph;
  const nameEl = wheel.querySelector(".bw-phase-name");
  if (nameEl) nameEl.textContent = ph.name;
}

// Разметка машины времени: проигрывание, ползунок, возврат к рождению,
// переключатель скорости. Дата показывается в подписи карты (.bw-cap) —
// её обновляет wireTimeMachine.
function timeMachineHtml(p) {
  return `<div class="bwTime" hidden>
    <div class="bwTimeRow">
      <button type="button" class="bwPlay" title="Проиграть небо от рождения до сегодня" aria-label="Проиграть">▶</button>
      <input type="range" class="bwSlider" min="0" max="100" value="0" step="1" aria-label="Дата неба">
      <button type="button" class="bwReset" title="Вернуться к моменту рождения" aria-label="К рождению" hidden>↺</button>
      <span class="bwSpeed" role="group" aria-label="Скорость прогона">
        <button type="button" class="bwSp" data-sp="1" title="Медленно">×1</button>
        <button type="button" class="bwSp" data-sp="2" title="Быстрее">×2</button>
        <button type="button" class="bwSp" data-sp="3" title="Самая быстрая">×3</button>
      </span>
    </div>
    <div class="bwHint">Ползунок — небо живёт. Планета — что она о тебе значит.</div>
  </div>`;
}

// Проводка машины времени: ползунок — положение неба, ▶ — полный прогон от
// рождения до сегодня (×1 ~100 с, ×2 ~75 с, ×3 ~50 с), ↺ — возврат. Аспекты
// при движении гаснут (они про карту рождения), подпись показывает дату.
function wireTimeMachine(p, solar) {
  const box = solar.querySelector(".bwTime");
  if (!box) return;
  const slider = box.querySelector(".bwSlider");
  const playBtn = box.querySelector(".bwPlay");
  const resetBtn = box.querySelector(".bwReset");
  const capEl = solar.querySelector(".bw-cap");
  const wheel = solar.querySelector(".birthWheel");
  const b = p.birth || {};
  const capBirth = capEl ? capEl.textContent : "";
  const place = b.place || "местом рождения";
  let raf = 0, playing = false, lastT = 0;
  // Скорость: ×1 — полный прогон 100 с, ×2 — 75 с, ×3 — 50 с. Значения
  // явные (не деление базы): владелец задал именно эти три длительности.
  // Выбор хранится в localStorage — человек один раз выбрал, дальше как привык.
  const SPEED_MS = [100000, 75000, 50000];
  let speed = 1;
  try { speed = Math.min(3, Math.max(1, +localStorage.getItem("careerlab.skySpeed") || 1)); } catch (_) {}
  let playMs = SPEED_MS[speed - 1];
  const spBtns = [...box.querySelectorAll(".bwSp")];
  const paintSpeed = () => spBtns.forEach((btn) =>
    btn.classList.toggle("on", +btn.dataset.sp === speed));
  paintSpeed();
  spBtns.forEach((btn) => btn.addEventListener("click", () => {
    speed = +btn.dataset.sp;
    playMs = SPEED_MS[speed - 1];
    try { localStorage.setItem("careerlab.skySpeed", String(speed)); } catch (_) {}
    paintSpeed();
    lastT = 0;   // tempo смены не ломает: следующий кадр пересчитает dt
  }));

  function update(days) {
    applySkyPose(solar, skyPoseAt(p, days));
    // Аспекты гаснут только во время движения; на паузе и в конце прогона
    // они возвращаются — это история карты рождения, её нельзя терять.
    if (wheel) wheel.classList.toggle("travel", days > 0 && playing);
    if (capEl) {
      capEl.textContent = days > 0
        ? "Небо над " + place + " · " + ruDate(isoAddDays(b.date || "", days))
        : capBirth;
    }
    if (resetBtn) resetBtn.hidden = days <= 0;
  }
  ensureSkyFrames(p).then((cache) => {
    if (!cache || !cache.span) return;   // вести некуда — блок остаётся скрыт
    box.hidden = false;
    slider.max = cache.span;
    // пока кадры грузились, человек мог уже сдвинуть ползунок
    if (+slider.value > 0) update(+slider.value);
  });

  function stopPlay() {
    playing = false;
    playBtn.textContent = "▶";
    playBtn.title = "Проиграть небо от рождения до сегодня";
    if (raf) cancelAnimationFrame(raf);
    raf = 0;
    // на паузе и в конце прогона аспекты возвращаются: класс .travel
    // снимается, update перерисовывает карту (аспекты — история рождения)
    update(+slider.value);
  }
  function tick(t) {
    if (!playing) return;
    const cache = (state.skyFrames || {})[p.id || state.profileId];
    if (!cache || !cache.span) { stopPlay(); return; }
    if (!lastT) lastT = t;
    const dt = t - lastT;
    lastT = t;
    const days = +slider.value + cache.span * dt / playMs;
    if (days >= cache.span) {
      slider.value = cache.span;
      update(cache.span);
      stopPlay();
      return;
    }
    slider.value = days;
    update(days);
    raf = requestAnimationFrame(tick);
  }
  playBtn.addEventListener("click", () => {
    if (playing) { stopPlay(); return; }
    const cache = (state.skyFrames || {})[p.id || state.profileId];
    if (!cache || !cache.span) return;
    // с конца прогона — начать заново с рождения
    if (+slider.value >= cache.span) { slider.value = 0; update(0); }
    // Кадры ещё грузятся — планета «замирает» на последнем загруженном,
    // пока следующий не придёт. Ждём готовности перед проигрыванием:
    // прогон идёт по полным кадрам, без рывков.
    const start = () => {
      playing = true;
      lastT = 0;
      playBtn.textContent = "❚❚";
      playBtn.title = "Пауза";
      update(+slider.value);   // включает гашение аспектов (.travel) на время движения
      raf = requestAnimationFrame(tick);
    };
    if (cache.ready) { start(); return; }
    // Кадры ещё не все: подождём готовности, но не дольше 3 с — если сеть
    // медленная, прогон начнётся по тем кадрам, что успели прийти.
    playBtn.textContent = "…";
    playBtn.title = "Загрузка неба";
    const t0 = Date.now();
    const waitReady = () => {
      if (cache.ready || Date.now() - t0 > 3000) {
        playBtn.textContent = "▶";
        playBtn.title = "Проиграть небо от рождения до сегодня";
        start();
        return;
      }
      setTimeout(waitReady, 120);
    };
    cache.promise.then(waitReady).catch(waitReady);
  });
  slider.addEventListener("input", () => {
    if (playing) stopPlay();
    update(+slider.value);
    // во время ручного движения ползунка аспекты гаснут (история карты
    // рождения), но это временно: на паузе и в конце прогона они возвращаются
    if (wheel) wheel.classList.toggle("travel", +slider.value > 0);
  });
  resetBtn.addEventListener("click", () => {
    stopPlay();
    slider.value = 0;
    update(0);
  });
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
  // Засечка — твоя обычная мера (среднее по чертам): видно, выше или ниже
  // своей нормы черта, не читая числа. Число и расшифровка — под стрелкой.
  bar.innerHTML = `<i style="width:${a.mean}%"></i>` +
    `<u class="barTick" style="left:${Math.round(base)}%"` +
    ` title="твоя обычная мера: ${Math.round(base)}"></u>`;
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
    // Топ-3 — те же строки списка, что и остальные черты (полоса + «откуда
    // это»), только с ярким словом «сильно»: единый список читается легче,
    // чем три рамки, за которыми идут обычные линии.
    strong.forEach((a) => {
      const row = traitRow(a, 2, base);
      row.classList.add("traitTop");
      el.appendChild(row);
    });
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

function mcell(label, a, pointKey, main) {
  const point = g("matrix", pointKey);
  const arc = g("arcana", String(a.value));
  return `<div class="mcell${main ? " main" : ""}">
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
    read.textContent = rd;
    el.appendChild(read);
  }

  // Примечание о связи с героем — без кнопки: переход к карте и так виден,
  // а кнопка «Показать на карте» утяжеляла блок (решение владельца).
  const link = document.createElement("div");
  link.className = "skyLink";
  link.innerHTML =
    `<span class="note">то же небо, что в герое вверху страницы, — ` +
    `с ползунком времени</span>`;
  el.appendChild(link);

  const grid = document.createElement("div");
  grid.className = "matrix-grid";
  const L = matrix.labels;
  // Три ключевые позиции в рамке — те, на которые указывает предисловие
  // (центр, комфорт, занятость); остальные ячейки спокойнее, чтобы сетка
  // читалась как иерархия, а не как шифр из равных чисел.
  const MAIN_KEYS = { center: 1, comfort: 1, career: 1 };
  let html = "";
  for (const [k, label] of MATRIX_KEYS) {
    if (L[k]) html += mcell(label, L[k], k, !!MAIN_KEYS[k]);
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

  // Акцентная карточка: имя крупно, значение и число — тем же крупным шрифтом.
  // Имя — самая личная часть анкеты, оно должно читаться как «твоя история»,
  // а не как строка таблицы. Число берётся из stats (total_r) и подписано
  // так же, как в расшифровке ниже.
  const hero = document.createElement("div");
  hero.className = "nameHero";
  const heroLetters = (n.meanings || []).map((l) =>
    `<span class="nameHeroL">${esc(l.letter.toUpperCase())}</span>`).join("");
  hero.innerHTML =
    `<div class="nameHeroLetters">${heroLetters}</div>` +
    `<div class="nameHeroMean">${esc(n.etymology.meaning)}</div>` +
    `<div class="nameHeroNum"><b>${n.stats.total_r}</b><span>число имени</span></div>`;
  el.appendChild(hero);

  const top = document.createElement("div");
  top.className = "name-top";

  // Этимология уже показана в акцентной карточке выше (.nameHeroMean) —
  // здесь остаются только три числа имени.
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

  top.append(nums);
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
  // Планета в тексте прогноза — ссылка на карту рождения: клик прокручивает
  // к герою и открывает карточку этой планеты (та же, что по клику на карте).
  el.addEventListener("click", (e) => {
    const pl = e.target.closest && e.target.closest(".fcPlanet");
    if (!pl) return;
    gotoWheel();
    const cardEl = document.querySelector(".heroWheel .bw-card");
    if (cardEl && state.profile) {
      showWheelCard(state.profile, pl.dataset.key, cardEl);
      cardEl.dataset.key = pl.dataset.key;
    }
  });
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

  // Яркая полоса «небо сейчас»: фаза Луны и стихия дня крупно — день
  // показывается как событие, а не как строчка отчёта.
  const sky = document.createElement("div");
  sky.className = "fcSky";
  const pg = PHASE_GLYPHS[f.moon && f.moon.phase] || "🌙";
  sky.innerHTML =
    `<span class="fcSkyMoon">${pg}</span>` +
    `<span class="fcSkyMain"><b>${esc(String((f.moon && f.moon.phase) || "Луна"))}` +
    ` в ${esc(String((f.moon && f.moon.sign) || ""))}</b>` +
    `<small>стихия дня — ${esc(String(f.dominant_element || ""))}</small></span>`;
  box.appendChild(sky);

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
      lists.innerHTML += `<div class="muted">${planetLink(esc(s.retro))}</div>`;
    }
    box.appendChild(lists);
  }

  // --- персональное: то, что верно только для этого человека ---
  const pers = f.personal || [];
  if (pers.length) {
    const pb = document.createElement("div");
    pb.className = "fcPersonal";
    pb.innerHTML = `<div class="fcPersonalHead">Тебе лично</div>` +
      pers.map((x) => `<div class="fcPersonalLine">${planetLink(esc(x))}</div>`).join("");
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
    sec.innerHTML = `<div class="fcExplTitle">${planetLink(esc(bl.title))}</div>` +
      `<p>${planetLink(esc(bl.text))}</p>`;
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
  // Порядок: сначала вывод и черты (простыми словами), потом прогноз —
  // он про сегодня, — и в конце один сворачиваемый блок «Слои данных».
  // Раньше матрица, небо, календарь и имя шли четырьмя отдельными
  // карточками подряд: стена из одинаковых блоков, и человек не видел,
  // где главное. Слои — то, что было с вами до ваших ответов: их можно
  // раскрыть, чтобы прочитать, но они не спорят с выводом выше.
  const parts = [
    renderHero(p),
    renderTraits(axes, p.tests && Object.keys(p.tests).length ? "Сводка черт · с тестами" : "Сводка черт · без тестов"),
    renderForecast(),
  ];
  // Слои данных — обычная карточка, а не сворачиваемый спойлер: по решению
  // владельца они должны быть видны сразу, без клика «Слои данных».
  const layers = document.createElement("div");
  layers.className = "card layersCard";
  const head = document.createElement("div");
  head.className = "layersHead";
  head.innerHTML =
    "<b>Слои данных</b> <span class=\"note\">матрица, небо, календарь и имя — " +
    "что было с вами до ваших ответов</span>";
  layers.appendChild(head);
  const wrap = document.createElement("div");
  wrap.className = "layersBody";
  // Каждая группа (матрица, небо, календарь, имя) получает свой цвет
  // заголовка и цветную точку — группы видны сразу, без рамок.
  [
    renderMatrix(p.matrix, p.readings && p.readings.matrix),
    renderSky(p),
    renderChinese(p.chinese),
    renderName(p.name, p.readings && p.readings.name),
  ].forEach((el, i) => {
    el.classList.add("layer-" + i);
    wrap.appendChild(el);
  });
  layers.appendChild(wrap);
  parts.push(layers);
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
      <button type="button" class="primary exportFull" id="expFull">Скачать полный разбор</button>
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
  // Снимок анкеты: при F5 вкладка «Профиль» рисуется из него мгновенно,
  // а свежий ответ сверяется в фоне (тот же приём, что у портрета).
  profile: "careerlab.profileCache",
};

// Какой анкета уже нарисована из снимка (id) — selectProfile по нему
// решает, не перерисовывать ли страницу, если данные не изменились.
let snapshotRendered = "";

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

// Мгновенная отрисовка анкеты из снимка прошлого визита (localStorage).
// Вызывается в boot() до первых запросов: при F5 человек сразу видит
// профиль, а не пустое «Загрузка…» на полторы секунды. Свежие данные
// доезжают ниже (selectProfile) и перерисовывают, если они изменились.
function paintProfileSnapshot() {
  if (!state.profileId) return;
  const snap = cacheLoad("profile");
  if (!snap || snap.key !== state.profileId || !snap.data) return;
  try {
    state.profile = snap.data;
    renderProfile(snap.data);
    snapshotRendered = state.profileId;
    const saved = $("#saved");
    if (saved && snap.data.saved_at) {
      saved.textContent = "Профиль "
        + String(snap.data.saved_at).slice(0, 19).replace("T", " ");
    }
  } catch (_) {
    // Снимок битый (старая версия данных) — молча остаёмся на «Загрузка…».
    snapshotRendered = "";
  }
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

// Портрет v2 — раскладка согласованного прототипа
// (data/_tmp/portrait-prototype.html), данные — те же серверные:
// /portrait, /typology, /tests. Первый экран: имя и три качества (каждое
// в своей рамке), кольцо согласованности, полоса тестов. Ниже — блок тестов
// с рабочими кнопками, 12 качеств в рамке, разделы с «осью» слева,
// «Темп и сила» и цветные кнопки выгрузки. Тесты идут через сервер как
// раньше: POST /api/profiles/<id>/tests, расшифровка приходит с сервера.

const PT_LO = 40, PT_HI = 80;   // шкала полос: реальный коридор оценок
const ptPct = (v) => Math.max(0, Math.min(100, ((v - PT_LO) / (PT_HI - PT_LO)) * 100));
const ptWord = (v) => (v >= 65 ? "ярко" : v >= 55 ? "умеренно" : "слабо");
const ptFirst = (h) => {
  const s = String(h || "");
  const i = s.indexOf(". ");
  return i > 0 ? s.slice(0, i + 1) : s;
};

// Названия тестов и «что даёт» — формулировки согласованного прототипа;
// число вопросов и минуты берутся из серверного банка.
const PT_TESTS_META = {
  bigfive: ["Big Five", "пять базовых черт: как ты общаешься, решаешь, успокаиваешься"],
  riasec: ["Интересы", "три ведущих интереса и сферы, где они ценятся"],
  learning: ["Обучаемость", "как ты учишься: точность и скорость"],
  anchors: ["Карьерные якоря", "что удерживает тебя в работе и что заставит уйти"],
  temperament: ["Психотип", "темп и сила: как ты переносишь нагрузку"],
  riasec_k0: ["Что мне нравится · 1–4 класс", "24 коротких задания про игры и занятия"],
  riasec_k1: ["Хочу пробовать · 5–8 класс", "30 заданий про дела и занятия"],
  riasec_k2: ["Кем быть · 9–11 класс", "36 заданий про профессии и учёбу"],
};

// Банк загружается один раз на аккаунт: какие наборы положены, решает
// сервер (/api/tests отдаёт только Age-подходящие).
let ptBank = null;
let ptBankFor = "";
function ensurePtBank() {
  const a = window.auth || {};
  const key = !a.multiuser ? "solo" : (a.user ? "u" + a.user.id : "guest");
  if (ptBank && ptBankFor === key) return Promise.resolve(ptBank);
  return api.get("/api/tests")
    .then((b) => { ptBank = b; ptBankFor = key; return b; })
    .catch(() => ptBank);
}
function ptAvailable() {
  const all = Object.keys(PT_TESTS_META);
  if (!ptBank) return all;
  return all.filter((k) => Object.keys(ptBank).includes(k));
}
function ptDone(key) {
  return !!(((state.profile || {}).tests) || {})[key];
}

function renderPortrait(pt) {
  const c = $("#portraitBody");
  if (!c) return;
  // Банк тестов грузится один раз на аккаунт: без него в строках тестов стоит
  // «? вопросов · ~? мин» — человек видит прочерки вместо чисел. Перерисовка
  // после прихода банка безопасна: тест ещё не начат, состояние раннера
  // пустое (сбросить его может только нажатие «Пройти»).
  if (!ptBank) {
    // Перерисовываем только пока тест не начат и результат не открыт: иначе
    // приход банка стёр бы открытую рамку теста под человеком.
    ensurePtBank().then(() => {
      if (state.profile && !ptRunner && !ptDecode) renderPortrait(pt);
    });
  }
  c.innerHTML = ptDeck(pt) + ptTestsBlock(pt) + ptQualitySky(pt) + ptSections(pt);

  // Полосы и кольцо: два кадра подряд, иначе стартовое состояние не
  // фиксируется и переход не проигрывается.
  const fill = () => {
    c.querySelectorAll(".ptBar > i[data-w]").forEach((el) => {
      el.style.width = el.dataset.w + "%";
    });
    c.querySelectorAll(".ptRingArc").forEach((el) => {
      el.style.strokeDashoffset = el.dataset.target;
    });
  };
  requestAnimationFrame(() => requestAnimationFrame(fill));

  ptWireTests();

  // «Темп и сила» грузится отдельно и кэшируется: контейнер уже в разметке,
  // заполняем из кэша или зовём загрузку.
  const typKey = `${state.profileId}:${(state.profile && state.profile.saved_at) || ""}`;
  const box = $("#typologyBox");
  if (box) {
    if (typologyCache.key === typKey && typologyCache.data) {
      renderTypology(typologyCache.data);
    } else {
      box.innerHTML = '<div class="empty">Строю таблицу темпа и силы…</div>';
      loadTypology();
    }
  }

  // Появление разделов при прокрутке, со страховкой: контент не должен
  // остаться невидимым, если наблюдатель не сработал.
  const secs = c.querySelectorAll(".ptSec");
  const reveal = () => secs.forEach((el) => el.classList.add("in"));
  if (!("IntersectionObserver" in window) ||
      window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    reveal();
  } else {
    const io = new IntersectionObserver((entries) => {
      entries.forEach((e) => {
        if (e.isIntersecting) { e.target.classList.add("in"); io.unobserve(e.target); }
      });
    }, { rootMargin: "0px 0px -6% 0px" });
    secs.forEach((el) => io.observe(el));
    setTimeout(reveal, 1500);
  }
}

// Первый экран: имя, три качества, кольцо, полоса тестов.
function ptDeck(pt) {
  const b = (state.profile && state.profile.birth) || {};
  const rows = (((pt.compare || {}).rows) || []).filter((r) => r.kind === "axis");
  const top = rows.slice().sort((a, x) => (x.tests ?? x.base) - (a.tests ?? a.base)).slice(0, 3);
  const conf = (pt.pair && pt.pair.tests && pt.pair.tests.confidence != null)
    ? pt.pair.tests.confidence : (pt.confidence || 0);
  const avail = ptAvailable();
  const doneN = avail.filter(ptDone).length;
  const R = 64, C = 2 * Math.PI * R;
  // stroke-dashoffset — это длина НЕзаполненной дуги, поэтому из полного
  // круга вычитается доля значения: раньше туда шло само значение, и кольцо
  // при 83 показывало 17 % (то есть ровно наоборот).
  const on = C - C * Math.min(1, Math.max(0, conf / 100));
  return `<section class="ptDeck">
    <div class="ptDeckTop">
      <div class="ptDeckMain">
        <div class="ptKicker"><i></i> портрет · ${esc(b.date || "")} · ${esc(b.place || "")}</div>
        <h1 class="ptDeckName">${esc(b.name || "Без имени")},<br><span>${esc(((top[0] || {}).label || "").toLowerCase())}</span></h1>
        <p class="ptDeckSub">${esc(ptFirst(pt.headline))}</p>
        <div class="ptDeckAxes">${top.map((r) => `
          <div class="ptDeckAxis">
            <span class="ptNum">${r.tests ?? r.base}</span>
            <b>${esc(r.label)}</b>
            <span class="ptWord">${ptWord(r.tests ?? r.base)}</span>
            <div class="ptBar"><i class="glow" data-w="${ptPct(r.tests ?? r.base).toFixed(1)}"></i></div>
          </div>`).join("")}</div>
        <div class="ptDeckMeter">
          <div class="ptDeckMeterHead"><b>${doneN} из ${avail.length} тестов</b>
            <span>${doneN === avail.length
              ? "профиль собран по всем источникам"
              : "нажми на тест — он откроется прямо здесь"}</span></div>
          <div class="ptDeckMeterBar">${avail.map((k) => `<i class="${ptDone(k) ? "on" : ""}" data-open="${k}" title="${esc((PT_TESTS_META[k] || [k])[0])} — ${ptDone(k) ? "пройден" : "не пройден"}"></i>`).join("")}</div>
        </div>
      </div>
      <div class="ptDeckRing">
        <div class="ptRing">
          <svg width="150" height="150" viewBox="0 0 150 150">
            <circle cx="75" cy="75" r="${R}" fill="none" stroke="rgba(148,163,184,.14)" stroke-width="9"/>
            <circle class="ptRingArc" cx="75" cy="75" r="${R}" fill="none" stroke="url(#ptGrad)"
              stroke-width="9" stroke-linecap="round"
              stroke-dasharray="${C.toFixed(1)}" stroke-dashoffset="${C.toFixed(1)}"
              data-target="${on.toFixed(1)}"/>
            <defs><linearGradient id="ptGrad" x1="0" y1="0" x2="1" y2="1">
              <stop offset="0%" stop-color="#38bdf8"/><stop offset="60%" stop-color="#a78bfa"/>
              <stop offset="100%" stop-color="#ffd479"/>
            </linearGradient></defs>
          </svg>
          <div class="ptRingVal"><b>${conf}</b><span>ИСТОЧНИКИ СОГЛАСНЫ</span></div>
        </div>
      </div>
    </div>
  </section>`;
}

// Блок тестов: строки в рамке (статус, название, что даёт, кнопки) + сноска
// «что уже добавили тесты / чего не хватает». Раннер рисуется под рамкой.
function ptTestsBlock(pt) {
  const avail = ptAvailable();
  const rows = avail.map((key) => {
    const meta = PT_TESTS_META[key] || [key, ""];
    const spec = ptBank ? ptBank[key] : null;
    const done = ptDone(key);
    const n = spec && spec.items ? spec.items.length : "?";
    return `<div class="ptTestRow ${done ? "done" : "todo"}">
      <span class="ptTestDot">${done ? "✓" : "·"}</span>
      <div>
        <div class="ptTestName">${esc(meta[0])}</div>
        <div class="ptTestGive">${esc(meta[1])}
          <span class="ptTestMeta">· ${n} вопросов · ~${(spec && spec.est_minutes) || "?"} мин</span></div>
      </div>
      <span class="ptTestBtns">
        <button type="button" class="ptTestBtn ${done ? "ghost" : "primary"}" data-open="${key}">
          ${done ? "Результат" : "Пройти"}</button>
        ${done ? `<button type="button" class="ptTestBtn" data-retest="${key}">Заново</button>` : ""}
      </span>
    </div>`;
  }).join("");
  const cmp = pt.compare || {};
  const added = (cmp.rows || []).filter((r) => r.kind !== "axis" && r.state === "added");
  const foot = (cmp.used || []).length
    ? `<b>Что уже добавили тесты:</b> ${added.map((r) => esc(r.note)).join("; ")}.`
      + ((cmp.missing || []).length ? `<br><b>Чего не хватает:</b> ${cmp.missing
          .map((m) => esc(m.title) + " — " + esc(m.gives)).join("; ")}.` : "")
    : `<b>Тестов пока нет</b> — профиль собран только по дате рождения и имени.`;
  return `<div class="ptBlockHead">Тесты <em>пройди или открой результат</em></div>
    <div class="ptFrame">
      ${rows}
      <div class="ptSkyNote" style="margin:16px 0 0">${foot}</div>
    </div>
    <div id="ptRunner"></div>`;
}

// 12 качеств в одной рамке: три колонки полос, засечка — значение по дате,
// ▲▼ — на столько тесты сдвинули оценку.
function ptQualitySky(pt) {
  const rows = (((pt.compare || {}).rows) || []).filter((r) => r.kind === "axis");
  if (!rows.length) return "";
  const cols = [[], [], []];
  rows.forEach((r, i) => cols[i % 3].push(r));
  const colHtml = cols.map((col) => `<div class="ptQCol">${col.map((r) => {
    const moved = r.state !== "same" && r.state !== "no_test";
    const up = (r.delta || 0) > 0;
    const val = r.tests ?? r.base;
    return `<div class="ptQAxis ${moved ? (up ? "up" : "down") : ""}">
      <span class="ptQName">${esc(r.label)}</span>
      <span class="ptQNum">${val}${moved
        ? ` <span class="ptQDelta">${up ? "▲" : "▼"}${Math.abs(r.delta)}</span>`
        : ` <span class="ptQWord">${ptWord(val)}</span>`}</span>
      <div class="ptQBar ptBar"><i class="${moved ? "" : "glow"}" data-w="${ptPct(val).toFixed(1)}"></i></div>
      ${moved ? `<span class="ptQTick" title="по дате рождения — ${r.base}"
        style="left:${ptPct(r.base).toFixed(1)}%"></span>` : ""}
    </div>`;
  }).join("")}</div>`).join("");
  const movedCount = rows.filter((r) => r.state !== "same" && r.state !== "no_test").length;
  return `<div class="ptBlockHead">12 качеств</div>
    <p class="ptSkyNote">${movedCount
      ? `<b style="color:var(--text)">Тесты сдвинули ${movedCount} качеств.</b> Белая засечка — что говорили слои по дате рождения, цвет числа — куда тесты это сдвинули.`
      : `<b style="color:var(--text)">Тесты подтвердили дату рождения:</b> ни одно качество не ушло дальше 4 баллов — оценок по дате рождения можно верить.`}</p>
    <div class="ptFrame">
      <div class="ptSkyGrid">${colHtml}</div>
    </div>
    <div class="ptLegend">
      <span><i></i> насколько качество выражено (шкала 40–80)</span>
      <span><span class="tick"></span> значение по дате рождения</span>
      <span>▲▼ — на столько тесты сдвинули оценку</span>
    </div>`;
}

// Иконки заголовков разделов — те же, что в согласованном прототипе.
const PT_ICONS = {
  strengths: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 2l2.9 6.3 6.9.8-5.1 4.7 1.4 6.8L12 17.3 5.9 20.6l1.4-6.8L2.2 9.1l6.9-.8z"/></svg>',
  work: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="2" y="7" width="20" height="14" rx="2"/><path d="M8 7V5a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/></svg>',
  decide: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/></svg>',
  learn: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M22 10 12 5 2 10l10 5 10-5z"/><path d="M6 12v5c3 3 9 3 12 0v-5"/></svg>',
  energy: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M13 2 3 14h7l-1 8 10-12h-7z"/></svg>',
  people: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 0 0-3-3.9"/></svg>',
  steps: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M5 12h14M13 6l6 6-6 6"/></svg>',
};
const PT_ICON_FOR = {
  strengths: "strengths",
  "Как ты работаешь": "work",
  "Как ты принимаешь решения": "decide",
  "Как ты учишься": "learn",
  "Что забирает силы — и что помогает": "energy",
  "С кем тебе легче работать": "people",
  "С чего начать": "steps",
};

// Разделы портрета: без рамок, с «осью» слева (цвет по группе) и иконкой.
// Текст серверный (внутри <b> и <span class='ptScore'>) — вставляется как
// есть, как и раньше.
function ptSections(pt) {
  const groups = [["self", "Кто ты"], ["energy", "Энергия и люди"], ["career", "Тесты и направления"]];
  const byGroup = {};
  for (const s of (pt.sections || [])) {
    const gk = s.group || "self";
    (byGroup[gk] || (byGroup[gk] = [])).push(s);
  }
  let html = "";
  for (const [gid, label] of groups) {
    const list = byGroup[gid] || [];
    if (!list.length && gid !== "career") continue;
    html += `<div class="ptBlockHead">${esc(label)}</div>`;
    for (const s of list) {
      const cls = gid === "energy" ? " energy" : gid === "career" ? " career" : "";
      html += `<article class="ptSec${cls}">
        <h4 class="ptSecTitle"><span class="ptSecIcon">${PT_ICONS[PT_ICON_FOR[s.title] || "strengths"]}</span>${esc(s.title)}</h4>
        ${(s.paragraphs || []).map((p) => `<p>${p}</p>`).join("")}
        ${(s.bullets || []).length ? `<ul>${s.bullets.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}
      </article>`;
    }
  }
  if ((pt.actions || []).length) {
    html += `<div class="ptBlockHead">Что попробовать</div>
      <article class="ptSec actions">
        <p class="ptSecLead">Шаги собраны из твоего профиля — по осям, которые сейчас выделяются сильнее всего. Не обязательно всё сразу: выбери один пункт.</p>
        <ul>${pt.actions.map((a) => `<li>${esc(a)}</li>`).join("")}</ul>
      </article>`;
  }
  // «Темп и сила»: контейнер заполняет renderTypology (из кэша или сети).
  html += `<div class="ptBlockHead">Темп и сила</div>
    <article class="ptSec"><div id="typologyBox"></div></article>`;
  // «Откуда это» и дисклеймер — в самом конце.
  const details = renderPortraitDetails(pt.details || [], byGroup["method"] || []);
  if (details) {
    const wrap = document.createElement("div");
    wrap.appendChild(details);
    html += wrap.innerHTML;
  }
  if (pt.disclaimer) html += `<div class="ptDisclaimer">${esc(pt.disclaimer)}</div>`;
  // Выгрузка: три цветные кнопки (согласованный прототип), id прежние.
  if (state.profileId) {
    html += `<div class="ptExport">
      <p>Портрет на одной странице — короткая версия для печати (Ctrl+P). Полный разбор — тот же текст с разбором каждого раздела. Результаты тестов — отдельный файл с цифрами.</p>
      <button type="button" class="ptDl dlA" id="ptExpBrief">Скачать портрет (1 страница)</button>
      <button type="button" class="ptDl dlB" id="ptExpFull">Скачать полный разбор</button>
      <button type="button" class="ptDl dlC" id="ptExpTests">Скачать результаты тестов</button>
    </div>`;
  }
  return html;
}

// ------------------------------------------------------------------
// Тесты внутри портрета: прохождение и результат — через сервер.
// Раннер и расшифровка перенесены из удалённой вкладки «Тесты»
// (web/tests.js): те же наборы, тот же POST /api/profiles/<id>/tests,
// та же расшифровка decode с сервера.
// ------------------------------------------------------------------

const PT_PAGE = 10;   // вопросов на экран — как в старом раннере
let ptRunner = null;  // { key, answers, page, startedAt }
let ptDecode = null;  // { key, decode } — открытый результат

function ptWireTests() {
  const root = $("#portraitBody");
  if (!root) return;
  root.querySelectorAll("[data-open]").forEach((el) => {
    el.onclick = () => {
      const key = el.dataset.open;
      if (ptDone(key)) ptShowDecode(key); else ptTestStart(key);
    };
  });
  root.querySelectorAll("[data-retest]").forEach((el) => {
    el.onclick = (e) => { e.stopPropagation(); ptTestStart(el.dataset.retest); };
  });
  const brief = $("#ptExpBrief");
  if (brief) brief.onclick = () => download(`/api/profiles/${state.profileId}/export?fmt=brief`);
  const full = $("#ptExpFull");
  if (full) full.onclick = () => download(`/api/profiles/${state.profileId}/export?fmt=full`);
  const tests = $("#ptExpTests");
  if (tests) tests.onclick = () => download(`/api/profiles/${state.profileId}/export?fmt=tests`);
  ptRenderRunner();
}

async function ptTestStart(key) {
  if (!state.profileId) return;
  const bank = ptBank || (await ensurePtBank());
  const spec = bank && bank[key];
  if (!spec) return;
  ptRunner = {
    key,
    answers: new Array(spec.items.length).fill(key === "learning" ? -1 : 0),
    page: 0,
    startedAt: key === "learning" ? Date.now() : 0,
  };
  ptDecode = null;
  ptRenderRunner();
  const box = $("#ptRunner");
  if (box && box.scrollIntoView) box.scrollIntoView({ behavior: "smooth", block: "start" });
}

function ptIsAnswered(key, a) {
  return key === "learning" ? a >= 0 : a > 0;
}

function ptRenderRunner() {
  const box = $("#ptRunner");
  if (!box) return;
  // Обработчик «Закрыть результат» включается в обеих ветках: раньше он стоял
  // в конце функции, а показ результата выходил из неё раньше — кнопка была
  // на экране, но нажатия не ловила.
  const closeDec = () => {
    const btn = box.querySelector("#ptCloseDec");
    if (btn) btn.onclick = () => { ptDecode = null; ptRenderRunner(); };
  };
  if (!ptRunner) {
    box.innerHTML = ptDecode ? ptDecodeHtml(ptDecode) : "";
    closeDec();
    return;
  }

  const spec = ptBank[ptRunner.key];
  const total = spec.items.length;
  const pages = ptRunner.key === "learning" ? 1 : Math.ceil(total / PT_PAGE);
  const from = ptRunner.key === "learning" ? 0 : ptRunner.page * PT_PAGE;
  const to = ptRunner.key === "learning" ? total : Math.min(total, from + PT_PAGE);

  let html = `<div class="ptRunner">
    <div class="ptRunnerHead"><h3>${esc(spec.title)}</h3>
      <span class="ptTestMeta">${from + 1}–${to} из ${total}</span></div>
    <p class="ptRunnerIntro">${esc(spec.intro || "")}</p>
    <div class="ptRunnerBar"><i style="width:${Math.round(
      ptRunner.answers.filter((a) => ptIsAnswered(ptRunner.key, a)).length / total * 100)}%"></i></div>`;

  for (let i = from; i < to; i++) {
    const item = spec.items[i];
    const val = ptRunner.answers[i];
    html += `<div class="ptQ"><div class="ptQt"><b>${i + 1}.</b>${esc(item.text)}</div><div class="ptOpts">`;
    if (ptRunner.key === "learning") {
      item.options.forEach((opt, oi) => {
        html += `<button type="button" class="ptOpt${val === oi ? " on" : ""}"
                 data-i="${i}" data-v="${oi}">${esc(opt)}</button>`;
      });
    } else {
      (spec.scale || []).forEach((s) => {
        html += `<button type="button" class="ptOpt${val === s.value ? " on" : ""}"
                 data-i="${i}" data-v="${s.value}">${esc(s.label)}</button>`;
      });
    }
    html += `</div></div>`;
  }

  html += `<div class="ptNav">
    <button type="button" class="ptGhost" id="ptCancel">Отмена</button>
    <span class="ptNavSpacer"></span>
    <span class="ptTestMeta">отвечено ${
      ptRunner.answers.filter((a) => ptIsAnswered(ptRunner.key, a)).length} из ${total}</span>`;
  if (ptRunner.page > 0) html += `<button type="button" class="ptGhost" id="ptPrev">Назад</button>`;
  if (ptRunner.page < pages - 1) html += `<button type="button" class="ptPrimary" id="ptNext">Дальше</button>`;
  else html += `<button type="button" class="ptPrimary" data-finish>Показать результат</button>`;
  html += `</div></div>`;
  box.innerHTML = html;

  box.querySelectorAll(".ptOpt").forEach((b) => {
    b.onclick = () => { ptRunner.answers[+b.dataset.i] = +b.dataset.v; ptRenderRunner(); };
  });
  const cancel = box.querySelector("#ptCancel");
  if (cancel) cancel.onclick = () => {
    if (confirm("Выйти без сохранения?")) { ptRunner = null; ptRenderRunner(); }
  };
  const prev = box.querySelector("#ptPrev");
  if (prev) prev.onclick = () => { ptRunner.page--; ptRenderRunner(); };
  const next = box.querySelector("#ptNext");
  if (next) next.onclick = () => { ptRunner.page++; ptRenderRunner(); };
  const fin = box.querySelector("[data-finish]");
  if (fin) fin.onclick = () => ptCommit();
  closeDec();
}

function ptShowDecode(key) {
  const saved = (((state.profile || {}).tests) || {})[key];
  ptRunner = null;
  ptDecode = saved && saved.decode ? { key, decode: saved.decode } : null;
  ptRenderRunner();
  const box = $("#ptRunner");
  if (box && box.scrollIntoView) box.scrollIntoView({ behavior: "smooth", block: "start" });
}

// Ответы уходят на сервер как раньше; сервер считает и сохраняет тест,
// расшифровка (decode) приходит в ответе — она и показывается.
async function ptCommit() {
  const r = ptRunner;
  if (!r) return;
  const spec = ptBank[r.key];
  const total = spec.items.length;
  const missing = r.answers.filter((a) => !ptIsAnswered(r.key, a)).length;
  if (missing && !confirm(`Без ответа осталось ${missing} из ${total}. Показать результат как есть?`)) {
    if (r.key !== "learning") r.page = Math.floor((total - missing) / PT_PAGE);
    ptRenderRunner();
    return;
  }
  const body = {};
  if (r.key === "learning") {
    const seconds = Math.max(1, Math.round((Date.now() - r.startedAt) / 1000));
    body.learning = { answers: r.answers.map((a) => (a < 0 ? -1 : a)), seconds };
  } else {
    body[r.key] = r.answers.map((a) => (a === 0 ? 3 : a));  // пропуск — нейтральный
  }
  const btn = document.querySelector("#ptRunner [data-finish]");
  if (btn) { btn.disabled = true; btn.textContent = "Сохраняю…"; }
  try {
    const prof = await api.post(`/api/profiles/${state.profileId}/tests`, body);
    state.profile = prof;
    invalidatePortraitCache();
    if (window.track) window.track("test");
    const saved = (prof.tests || {})[r.key];
    ptRunner = null;
    ptDecode = saved && saved.decode ? { key: r.key, decode: saved.decode } : null;
    const savedEl = $("#saved");
    if (savedEl) savedEl.textContent = "сохранено "
      + (prof.saved_at || "").slice(0, 19).replace("T", " ");
    // Портрет перерисовываем на свежих данных, затем открываем результат.
    const key = `${state.profileId}:${prof.saved_at || ""}`;
    const pt = await api.get(`/api/profiles/${state.profileId}/portrait`);
    portraitCache = { key, data: pt };
    cacheSave("portrait", key, pt);
    renderPortrait(pt);
    ptRenderRunner();
    const box = $("#ptRunner");
    if (box && box.scrollIntoView) box.scrollIntoView({ behavior: "smooth", block: "start" });
  } catch (e) {
    if (btn) { btn.disabled = false; btn.textContent = "Показать результат"; }
    notify("Не сохранилось: " + e.message);
  }
}

// Результат теста в рамке: вердикт, шкалы с полосами, советы, направления.
function ptDecodeHtml(dc) {
  const d = dc.decode || {};
  const spec = ptBank && ptBank[dc.key];
  const title = (spec && spec.title) || d.title || dc.key;
  const tone = (t) => (t === "good" ? "g" : t === "warn" ? "w" : "i");
  const rows = (d.rows || []).map((r) => {
    const cls = r.band === "high" ? "hi" : r.band === "low" ? "lo" : "md";
    return `<div class="ptDecRow ${cls}">
      <div class="ptDecHead"><span class="ptDecName">${esc(r.name)}</span>
        <span class="ptDecScore">${r.score}%</span></div>
      <div class="ptBar"><i style="width:${r.score}%"></i></div>
      ${r.text ? `<div class="ptDecText">${esc(r.text)}</div>` : ""}
    </div>`;
  }).join("");
  // Кнопка живёт внутри рамки теста, в её правом нижнем углу: раньше она
  // стояла под рамкой в строке навигации, и «Закрыть результат» читалось как
  // кнопка всей вкладки, а не этого теста.
  return `<div class="ptRunner">
    <div class="ptBlockHead" style="margin-top:0">Результат · ${esc(title)}</div>
    <div class="ptFrame ptFrameDec">
      ${d.verdict ? `<div class="ptDecVerdict ${tone(d.verdict.tone)}">${esc(d.verdict.text)}</div>` : ""}
      <div class="ptDecGrid">${rows}</div>
      ${(d.recs || []).length ? `<div class="ptCap">Что с этим делать</div>`
        + d.recs.map((r) => `<div class="ptAdv ${tone(r.tone)}">${esc(r.text)}</div>`).join("") : ""}
      ${(d.fields || []).length ? `<div class="ptCap">Подходящие направления</div>
        <div class="ptChips">${d.fields.map((f) => `<span class="chip">${esc(f)}</span>`).join("")}</div>` : ""}
      <div class="ptDecFoot">
        <button type="button" class="ptGhost" id="ptCloseDec">Закрыть результат</button>
      </div>
    </div>
  </div>`;
}

// Блок «Что сказали тесты» (renderPortraitCompare) и карточные разделы
// (renderPortraitSection / renderPortraitActions) убраны вместе с волной
// раскладки прототипа: их место — «12 качеств» (ptQualitySky), разделы с
// «осью» (ptSections) и строки тестов (ptTestsBlock). Тексты серверные,
// раскладка — прототипа.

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
  if (!t || !t.rows || !t.rows.length) {
    box.innerHTML = `<p class="ptSecLead">Этот раздел появится после прохождения тестов.</p>`;
    return;
  }
  const kid = t.is_kid;
  const verdictCls = t.verdict.tone === "good" ? "g" : (t.verdict.tone === "warn" ? "w" : "i");

  // Топ-3 направления — рамки прототипа: имя, почему, полоса, роли.
  const top3 = t.rows.slice(0, 3).map((r) =>
    `<div class="ptTypeCard">
       <div class="ptTypeName">${esc(r.name)} <em>${esc(r.tag)}</em></div>
       <div class="ptTypeWhy">${esc(r.why)}</div>
       <div class="ptBar"><i style="width:${r.score}%"></i></div>
       <div class="ptTypeRoles">${esc(r.roles.slice(0, 3).join(" · "))}</div>
     </div>`).join("");

  // Остальные — под стрелку таблицей.
  const restRows = t.rows.slice(3).map((r) =>
    `<tr>
       <td><b>${esc(r.name)}</b> <span class="muted">${esc(r.tag)}</span></td>
       <td style="width:90px"><div class="ptBar"><i style="width:${r.score}%"></i></div></td>
       <td style="width:42px">${r.score}%</td>
       <td class="muted">${esc(r.roles.slice(0, 2).join(" · "))}</td>
     </tr>`).join("");

  // Пять признаков — под стрелку: они нужны тем, кто хочет разобраться.
  const sigRows = t.signals.map((s) =>
    `<tr>
       <td>${esc(s.label)}</td>
       <td style="width:120px"><div class="ptBar"><i style="width:${s.value}%"></i></div></td>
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
    `<div class="verdict ${verdictCls}">${esc(t.verdict.text)}</div>
     ${kidBlock}
     <div class="ptTypesGrid">${top3}</div>
     ${t.rows.length > 3 ? `<details class="ptTypMore">
       <summary>Ещё ${t.rows.length - 3} направлений</summary>
       <table class="sens" style="margin-top:6px">${restRows}</table>
     </details>` : ""}
     <details class="ptTypMore">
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
        // Снимок удалённой анкеты больше не рисуем при следующем F5.
        try { localStorage.removeItem(PERSIST_KEYS.profile); } catch (_) {}
        snapshotRendered = "";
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
  // Колонка с формой прячется у зарегистрированного (.slim): нажатие
  // выглядело бы как «ничего не произошло». paintFormPane пересчитывает
  // раскладку — newProfile входит в busy, поэтому колонка возвращается.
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
  const placeInput = f.place.value.trim();
  // Пустой город: явно предупреждаем, что считаем по Москве, вместо молчаливой подмены.
  const place = placeInput || "Москва";
  if (!placeInput) {
    notify("Город не указан — считаю по Москве. Укажите город для точного расчёта.", true);
  }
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
    cacheSave("profile", prof.id, prof);
    snapshotRendered = "";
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
  // Загрузить CSS (находка П11 аудита: cosmos.css убран из index.html,
  // грузится лениво вместе с cosmos.js — на мобильном 3000 строк CSS без
  // вкладки «Космос» — лишние 50 КБ).
  const loadCss = (href) => new Promise((resolve) => {
    const link = document.createElement("link");
    link.rel = "stylesheet";
    link.href = href;
    link.onload = resolve;
    link.onerror = resolve; // не блокируем, если CSS не загрузился
    document.head.append(link);
  });
  cosmosLoad = load("vendor/three.min.js")
    .then(() => loadCss("cosmos.css?v=" + (window.__ASSET_V__ || Date.now())))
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
  // Звёздный фон виден на всех вкладках, «Портрет» — не исключение
  // (прямая просьба владельца: фон внедрить и здесь).
  document.body.classList.remove("no-sky");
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
  // Вкладки «Тесты» больше нет: прохождение переехало в «Портрет».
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
  // Снимок уже нарисован (paintProfileSnapshot) и данные не изменились
  // (saved_at тот же) — страницу не перерисовываем: двойная отрисовка
  // при F5 и есть та вспышка, от которой уходим.
  if (snapshotRendered === id && state.profile && state.profile.saved_at === prof.saved_at) {
    // Страницу не перерисовываем, но форму и селект заполняем: они нужны
    // там, где сайдбар виден (тарифы, коды родителя, «новый человек»).
    fillForm(prof.birth);
    $("#who").value = id;
    updateProfileSubmit();
    if (window.Matrix) window.Matrix.onProfile();
    if (window.Cosmos) window.Cosmos.onProfile();
    return;
  }
  state.profile = prof;
  snapshotRendered = "";
  // Это своя анкета: режим просмотра семьи снят, плашка убрана.
  state.familyView = false;
  state.newProfile = false;
  const bar = $("#familyViewBar");
  if (bar) bar.remove();
  localStorage.setItem("careerlab.profile", id);
  fillForm(prof.birth);
  renderProfile(prof);
  cacheSave("profile", id, prof);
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
  // Вкладки «Тесты» больше нет: прохождение переехало в «Портрет».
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
  // На экране чужая анкета: снимок своей больше не «текущий» — при возврате
  // selectProfile нарисует её заново, а не сочтёт уже отрисованной.
  snapshotRendered = "";
  state.familyView = true;
  switchView("profile");
  renderProfile(prof);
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
    text: "Профориентация онлайн: тесты, портрет по дате рождения, 1134 профессии с процентом совпадения и матрица судьбы. Бесплатно и без регистрации.",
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
  // ?plan= — одноразовый параметр: стираем из адреса сразу, иначе каждый F5
  // на /?plan=adult заново зовёт startCheckout и плодит новый заказ (и
  // перекидывает на страницу оплаты). Намерение гостя сохраняется в
  // careerlab.pendingPlan ниже, зарегистрированному хватает переменной
  // planParam — поэтому стирать можно сразу, ничего не потеряв.
  if (planParam) {
    const pq = new URLSearchParams(location.search);
    pq.delete("plan");
    try {
      history.replaceState(null, "", location.pathname
        + (pq.toString() ? "?" + pq.toString() : "") + location.hash);
    } catch (_) { /* история недоступна — параметр просто останется в URL */ }
  }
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

  // Мгновенная отрисовка: снимок анкеты из прошлого визита рисуется до
  // ответа сервера — человек не видит пустое «Загрузка…» при F5. Свежие
  // данные доезжают в selectProfile и перерисовывают, если изменились.
  paintProfileSnapshot();

  // Параллельно: glossary и список анкет — два независимых запроса,
  // которые раньше шли последовательно (итог ~0.5–1 с ожидания).
  // loadCities (города + страны) не ждём: он наполняет datalist формы
  // в сайдбаре, а при F5 сайдбар скрыт (slim/guest) — данные догоняют.
  const [glossaryRes, profilesRes] = await Promise.all([
    (!state.glossary ? api.get("/api/glossary").catch(() => ({})) : Promise.resolve(state.glossary)),
    api.get("/api/profiles").catch(() => []),
  ]);
  if (!state.glossary) state.glossary = glossaryRes || {};
  state.profiles = profilesRes || [];
  loadCities(); // не ждём: данные для формы догоняют в фоне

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
    // с его сообщением и забываем сохранённую вкладку. Зовём switchView, а не
    // paintView: paintView только рисует вкладку и оставляет .hide-sidebar от
    // прошлой вкладки, из-за чего сайдбар оставался скрытым — человек видел
    // «Заполните форму слева», а формы на экране не было вовсе.
    try { localStorage.setItem("careerlab.view", "profile"); } catch (_) {}
    switchView("profile", { silent: true });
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

// Переключателя «все тесты» больше нет: набор подбирает сервер по возрасту
// (GET /api/tests отдаёт допустимые ключи), а прохождение живёт во вкладке
// «Портрет». state.showAllTests остался в состоянии для совместимости,
// но интерфейс его не показывает.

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

// ---------------------------------------------------------- визуальный слой
// Эмодзи направлений и порог цвета метки. Картинка понятнее слова и
// школьнику, и взрослому: карточка профессии узнаётся за долю секунды,
// ещё до чтения названия. Пороги меток — те же, что в SCORE_LABELS.
const DIR_EMOJI = {
  it: "💻", science: "🔬", engineering: "⚙️", medicine: "🩺", beauty: "💇",
  management: "💼", finance: "💰", law: "⚖️", education: "🎓", arts: "🎭",
  design: "🎨", marketing: "📣", sales: "🤝", logistics: "🚚",
  construction: "🏗️", agriculture: "🌾", security: "🛡️", hospitality: "🧳",
  social: "🫶", sports: "⚽", culinary: "🍳",
};
const dirEmoji = (id) => DIR_EMOJI[id] || "🧭";
const scoreLv = (score) => (score >= 80 ? 4 : score >= 65 ? 3 : score >= 50 ? 2 : 1);

// Цвет метки по шкале похожести: тот же порог, что у метки, — цвет и слово
// не должны спорить друг с другом.
function scoreColor(score) {
  const lv = scoreLv(score);
  return lv === 4 ? "#38bdf8" : lv === 3 ? "#a78bfa" : lv === 2 ? "#8ba0c0" : "#55627a";
}

// Кольцо-шкала «насколько близко» (путь дуги для процента 0…97).
function ringSvg(score, color) {
  const t = Math.max(0, Math.min(1, score / 97));
  const a = Math.PI * (1 - t);            // от левого края к правому
  const x = (60 + 52 * Math.cos(a)).toFixed(1);
  const y = (60 - 52 * Math.sin(a)).toFixed(1);
  const large = t > 0.5 ? 1 : 0;
  return `<svg class="profRing" viewBox="0 0 120 68" aria-hidden="true">
    <path d="M 8 60 A 52 52 0 0 1 112 60" fill="none" stroke="rgba(148,163,184,.16)" stroke-width="9" stroke-linecap="round"/>
    <path d="M 8 60 A 52 52 0 0 1 ${x} ${y}" fill="none" stroke="${color}" stroke-width="9" stroke-linecap="round"/>
    <circle cx="${x}" cy="${y}" r="6.5" fill="${color}"/>
  </svg>`;
}

// Лёгкий 3D-наклон карточки героя за курсором. Слушатель один на блок,
// карточка перерисовывается — вешаем на контейнер, а не на неё саму.
function tiltHero(el) {
  if (!el || el.dataset.tilt) return;
  el.dataset.tilt = "1";
  const fine = matchMedia("(pointer: fine)").matches;
  const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (!fine || calm) return;
  el.addEventListener("mousemove", (e) => {
    const b = el.getBoundingClientRect();
    const rx = ((e.clientY - b.top) / b.height - .5) * -6;
    const ry = ((e.clientX - b.left) / b.width - .5) * 8;
    el.style.transform = `rotateX(${rx.toFixed(2)}deg) rotateY(${ry.toFixed(2)}deg)`;
  });
  el.addEventListener("mouseleave", () => { el.style.transform = ""; });
}

// Короткий тост: «добавлено в избранное» и тому подобное. Один тост за раз.
function profToast(text) {
  let t = $("#profToast");
  if (!t) {
    t = document.createElement("div");
    t.id = "profToast";
    t.className = "profToast";
    document.body.appendChild(t);
  }
  t.textContent = text;
  t.classList.add("show");
  clearTimeout(t._timer);
  t._timer = setTimeout(() => t.classList.remove("show"), 1800);
}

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
  // Герой — только на первом экране общего списка: когда человек искал или
  // фильтровал направление, лидер — это уже не «первое совпадение», а строка.
  const heroOn = !profDir && !($("#profSearch").value || "").trim() && !profShowAll;
  box.innerHTML = caution
    + (heroOn ? profHeroHtml(profShown[0]) : "")
    + `<div class="profList">${rows.map((m, i) => {
        const color = scoreColor(m.score);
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
          <span class="profMatchEmoji" aria-hidden="true">${dirEmoji(m.direction)}</span>
          <span class="profMatchText">
            <span class="profMatchHead">
              <span class="profName">${esc(profTitle(m))}</span>
              <span class="profLabel" style="color:${color}">${scoreLabel(m.score)}</span>
            </span>
            <span class="profBar"><i style="width:${bar}%;background:${color}"></i></span>
          </span>
          ${variants}
        </div>`;
      }).join("")}</div>` + more;
  tiltHero(box.querySelector(".profHeroCard"));
  // Клик по карточке героя — та же карточка профессии.
  const hero = box.querySelector(".profHeroCard");
  if (hero) hero.addEventListener("click", () => showProfModal(profShown[0]));
  // Анимация строк — лёгкой волной, не все сразу.
  box.querySelectorAll(".profMatch").forEach((el, i) => {
    el.style.animationDelay = Math.min(i * 30, 300) + "ms";
  });
}

// Карточка героя: первое совпадение крупно — эмодзи направления, название,
// кольцо-шкала и первая обязанность из каталога. Обязанности в лёгком
// списке нет, поэтому тянем её одним запросом карточки и вставляем,
// когда придёт; название и шкала рисуются сразу из данных списка.
function profHeroHtml(m) {
  if (!m) return "";
  const color = scoreColor(m.score);
  return `<div class="profHero" style="--c:${color}">
    <div class="profHeroCap">Первое совпадение — самое близкое из ${profShown.length}</div>
    <div class="profHeroCard" data-prof="${esc(m.name)}">
      <span class="profHeroEmoji" aria-hidden="true">${dirEmoji(m.direction)}</span>
      <div class="profHeroBody">
        <div class="profHeroName">${esc(profTitle(m))}</div>
        <div class="profHeroDir">${esc(m.direction_name || "")}</div>
        <div class="profHeroGauge">
          ${ringSvg(m.score, color)}
          <div class="profHeroVerdict">
            <b style="color:${color}">${scoreLabel(m.score)}</b>
            <span>насколько профессия похожа на тебя</span>
          </div>
        </div>
        <div class="profHeroDuty" data-duty>Загружаю, чем заняты в этой профессии…</div>
        <div class="profHeroOpen">Открыть карточку →</div>
      </div>
    </div>
  </div>`;
}

// Подставить первую обязанность в карточку героя, когда карточка грузится.
// Профиль мог смениться, пока летел запрос, — сверяем имя.
function profFillHeroDuty(name) {
  const slot = document.querySelector(".profHeroDuty[data-duty]");
  const card = document.querySelector(".profHeroCard");
  if (!slot || !card || card.dataset.prof !== name) return;
  loadProfCard(name).then((full) => {
    const d = full && (full.duties || [])[0];
    if (d) slot.textContent = d;
  }).catch(() => { slot.remove(); });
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
    <div class="profModalHero" style="--c:${scoreColor(m.score)}">
      <span class="profModalEmoji" aria-hidden="true">${dirEmoji(m.direction)}</span>
      <div class="profModalHeroBody">
        <h3 class="profModalTitle">${esc(profTitle(m))}</h3>
        <div class="profModalGauge">
          ${ringSvg(m.score, scoreColor(m.score))}
          <div class="profHeroVerdict">
            <b style="color:${scoreColor(m.score)}">${scoreLabel(m.score)}</b>
            <span>насколько профессия похожа на тебя</span>
          </div>
        </div>
      </div>
    </div>
    <div class="profModalMeta">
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
    // Обязанность героя подставим из карточки, когда запрос доедет.
    profFillHeroDuty((profShown[0] || {}).name);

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
        <span class="profDirEmoji" aria-hidden="true">${dirEmoji(d.id)}</span>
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
      <span class="dirName">${dirEmoji(d.id)} ${esc(d.name)}</span>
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
  lab.textContent = d ? dirEmoji(d.id) + " " + d.name : "Все направления";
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
