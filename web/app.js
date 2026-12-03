// Career Lab — profile, portrait, people. Tests live in tests.js.

const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];

const esc = (s) => String(s ?? "").replace(/[&<>"]/g,
  (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

const api = {
  async get(path) {
    const r = await fetch(path);
    const j = await r.json();
    if (!r.ok) throw new Error(j.error || r.statusText);
    return j;
  },
  async post(path, body) {
    const r = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const j = await r.json();
    if (!r.ok) throw new Error(j.error || r.statusText);
    return j;
  },
  async del(path) {
    const r = await fetch(path, { method: "DELETE" });
    const j = await r.json();
    if (!r.ok) throw new Error(j.error || r.statusText);
    return j;
  },
};

const state = {
  profileId: localStorage.getItem("careerlab.profile") || null,
  profile: null,
  profiles: [],
  portraitMode: localStorage.getItem("careerlab.portraitTests") === "1",
  cities: {},
  glossary: null,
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
  left.innerHTML =
    `<div class="hero-name">${esc(b.name)}</div>
     <div class="hero-sub">${esc(b.date)} · ${esc(b.time)} · ${esc(b.place)} · UTC+${b.utc}</div>`;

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

function renderProfile(p) {
  const c = $("#view-profile");
  c.innerHTML = "";
  const axes = (p.traits && p.traits.axes) || (p.traits_base && p.traits_base.axes) || [];
  // Порядок: сначала вывод и черты (простыми словами), потом все слои данных —
  // матрица, небо, прогноз, календарь, имя. Их не прячем: расшифровки
  // читаются нормально, а подробности по каждой цифре — под стрелкой.
  c.append(
    renderHero(p),
    renderTraits(axes, p.tests && Object.keys(p.tests).length ? "Сводка черт · с тестами" : "Сводка черт · без тестов"),
    renderMatrix(p.matrix),
    renderSky(p),
    renderForecast(),
    renderChinese(p.chinese),
    renderName(p.name)
  );
  loadForecast();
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

  for (const e of state.profiles) {
    const row = document.createElement("div");
    row.className = "person" + (e.id === state.profileId ? " active" : "");
    row.innerHTML =
      `<div>
         <div class="pname">${esc(e.name)}</div>
         <div class="pmeta">${esc(e.date)} · ${esc(e.place)} · согласованность ${e.confidence}
           ${e.has_tests ? " · тесты пройдены" : " · без тестов"}</div>
       </div>
       <div class="pacts">
         <button class="ghost" data-act="open">Открыть</button>
         <button class="ghost" data-act="export">Скачать</button>
         <button class="danger" data-act="del">Удалить</button>
       </div>`;
    row.querySelector('[data-act="open"]').onclick = () => selectProfile(e.id);
    row.querySelector('[data-act="export"]').onclick = () => {
      window.location.href = `/api/profiles/${e.id}/export`;
    };
    row.querySelector('[data-act="del"]').onclick = async () => {
      if (!confirm(`Удалить профиль «${e.name}»? Файл будет стёрт.`)) return;
      await api.del(`/api/profiles/${e.id}`);
      if (state.profileId === e.id) {
        state.profileId = null;
        localStorage.removeItem("careerlab.profile");
      }
      await boot();
    };
    list.appendChild(row);
  }

  const sel = $("#who");
  sel.innerHTML = state.profiles
    .map((e) => `<option value="${esc(e.id)}">${esc(e.name)} · ${esc(e.date)}</option>`)
    .join("");
  if (state.profileId) sel.value = state.profileId;
  sel.onchange = () => selectProfile(sel.value);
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
}

async function loadCities() {
  state.cities = await api.get("/api/cities");
  const dl = $("#cityList");
  dl.innerHTML = Object.keys(state.cities)
    .map((c) => `<option value="${esc(c)}">`).join("");

  // Choosing a known city fills coordinates; a free-form city keeps them
  // empty and the server geocodes it through Nominatim.
  $("#city").addEventListener("input", () => {
    const val = $("#city").value.trim();
    const c = state.cities[val];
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
    lat: parseFloat(f.lat.value) || 0,
    lon: parseFloat(f.lon.value) || 0,
    utc: auto ? null : (parseInt(f.utc.value, 10) || 0),
    gender: f.gender.value || null,
  };
  const btn = $("#form button.primary");
  btn.disabled = true;
  btn.textContent = "Считаю…";
  try {
    const prof = await api.post("/api/profiles", body);
    state.profileId = prof.id;
    state.profile = prof;
    localStorage.setItem("careerlab.profile", prof.id);
    await loadPeople();
    renderProfile(prof);
    const note = prof.birth.utc_note ? " · " + prof.birth.utc_note : "";
    $("#saved").textContent = "сохранено" + note;
    if (window.Space) window.Space.onProfile();
    switchView("profile");
  } catch (e) {
    alert("Не вышло: " + e.message);
  } finally {
    btn.disabled = false;
    btn.textContent = "Сохранить профиль";
  }
}

// ------------------------------------------------------------------ views

function switchView(name) {
  $$(".tab").forEach((t) => t.classList.toggle("on", t.dataset.view === name));
  $$(".view").forEach((v) => v.classList.toggle("hidden", v.id !== "view-" + name));
  if (name === "portrait") loadPortrait();
  if (name === "tests" && window.Tests) window.Tests.render();
  if (name === "jobs") initJobs();
  if (name === "professions") initProfessions();
  if (name === "people") loadPeople();
  if (window.Space) {
    if (name === "space") window.Space.open();
    else window.Space.close();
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
  if (window.Space) window.Space.onProfile();
}

async function boot() {
  if (!state.glossary) {
    try { state.glossary = await api.get("/api/glossary"); } catch (e) { state.glossary = {}; }
  }
  await loadCities();
  state.profiles = await api.get("/api/profiles");

  if (!state.profiles.length) {
    $("#view-profile").innerHTML = '<div class="empty">Нет профилей. Заполните форму слева.</div>';
    await loadPeople();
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
}

// -------------------------------------------------------------------- jobs

const jobsState = {
  meta: null,
  map: null,
  layer: null,
  data: null,
  min: 60,
  busy: false,
  fam: "",        // активный фильтр по направлению ("" = все)
};

const scoreColor = (s) => s >= 90 ? "#22c55e" : s >= 80 ? "#84cc16"
  : s >= 70 ? "#eab308" : "#f97316";

const scoreClass = (s) => s >= 90 ? "s90" : s >= 80 ? "s80" : s >= 70 ? "s70" : "s60";

function jobsPrefs() {
  return {
    query: $("#jobsQuery").value.trim(),
    area: $("#jobsArea").value || "1",
    pages: $("#jobsPages").value || "2",
    min_salary: $("#jobsSalary").value || "0",
    work_format: $("#jobsFormat").value || "any",
  };
}

function saveJobsPrefs() {
  try { localStorage.setItem("careerlab.jobs.v2", JSON.stringify(jobsPrefs())); } catch (e) {}
}

function restoreJobsPrefs() {
  try {
    const p = JSON.parse(localStorage.getItem("careerlab.jobs.v2") || "{}");
    if (p.query) $("#jobsQuery").value = p.query;
    if (p.pages) $("#jobsPages").value = p.pages;
    if (p.min_salary) $("#jobsSalary").value = p.min_salary;
    if (p.work_format) $("#jobsFormat").value = p.work_format;
    if (p.area) $("#jobsArea").value = p.area;
  } catch (e) {}
}

async function loadJobsMeta() {
  try {
    const qs = state.profileId ? "?profile=" + encodeURIComponent(state.profileId) : "";
    jobsState.meta = await api.get("/api/vacancies/meta" + qs);
  } catch (e) {
    jobsState.meta = { areas: [], weights: {}, playwright: false, suggestions: [] };
  }

  const sel = $("#jobsArea");
  const areas = jobsState.meta.areas || [];
  sel.innerHTML = areas.map((a) => `<option value="${a.id}">${esc(a.name)}</option>`).join("");
  if (!areas.length) sel.innerHTML = '<option value="1">Москва</option>';

  const wt = $("#jobsWeightsTip");
  if (wt && jobsState.meta.weights) {
    const body = Object.values(jobsState.meta.weights).join(" ");
    wt.setAttribute("data-tip-h", "Из чего складывается процент");
    wt.setAttribute("data-tip", body);
    wt.setAttribute("tabindex", "0");
  }

  renderJobsChips(jobsState.meta.suggestions || []);

  const st = $("#jobsStatus");
  if (!jobsState.meta.playwright) {
    st.textContent = "нет Playwright";
    st.className = "tag bad";
  } else {
    st.textContent = "готово";
    st.className = "tag ok";
  }
  restoreJobsPrefs();
}

function renderJobsChips(list) {
  const box = $("#jobsChips");
  if (!box) return;
  if (!list.length) {
    box.innerHTML = "";
    return;
  }
  box.innerHTML = '<span class="jobsChipsLabel">По профилю:</span>'
    + list.map((q) => `<button class="jobChip" data-q="${esc(q)}">${esc(q)}</button>`).join("");
  $$(".jobChip", box).forEach((b) => {
    b.onclick = () => {
      $("#jobsQuery").value = b.dataset.q;
      runJobs(false);
    };
  });
}

function initJobsMap(lat = 55.7558, lon = 37.6173) {
  if (jobsState.map) return;
  if (typeof L === "undefined") return;
  const el = $("#jobsMap");
  if (!el) return;
  jobsState.map = L.map(el, { scrollWheelZoom: true }).setView([lat, lon], 11);
  L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
  }).addTo(jobsState.map);
  jobsState.layer = L.layerGroup().addTo(jobsState.map);
}

// Vacancies in the same city share one coordinate — spread them in a small ring
// so that every pin stays clickable.
function spreadMarkers(list) {
  const groups = new Map();
  for (const v of list) {
    const g = v.geo || {};
    if (g.lat == null || g.lon == null) continue;
    const key = `${g.lat.toFixed(3)},${g.lon.toFixed(3)}`;
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(v);
  }
  const out = [];
  for (const arr of groups.values()) {
    arr.forEach((v, i) => {
      const g = { ...v.geo };
      if (arr.length > 1) {
        const a = (2 * Math.PI * i) / arr.length;
        const r = 0.0035 + 0.0012 * Math.floor(i / 12);
        g.lat += r * Math.sin(a);
        g.lon += r * Math.cos(a) / Math.cos((g.lat * Math.PI) / 180);
      }
      out.push({ v, lat: g.lat, lon: g.lon });
    });
  }
  return out;
}

function jobPopup(v) {
  const sal = v.salary ? `<div class="popSal">${esc(v.salary)}</div>` : "";
  const addr = v.address ? `<div class="popAddr">${esc(v.address)}</div>` : "";
  const notes = (v.notes || []).length
    ? `<ul class="popNotes">${v.notes.map((n) => `<li>${esc(n)}</li>`).join("")}</ul>` : "";
  return `<div class="jobPop">
    <div class="popScore" style="color:${scoreColor(v.score)}">${v.score}%</div>
    <b>${esc(v.name)}</b>
    <div class="popEmp">${esc(v.employer || "")}</div>
    ${sal}${addr}${notes}
    <a href="${esc(v.url)}" target="_blank" rel="noopener">Открыть на hh.ru →</a>
  </div>`;
}

function drawJobMarkers(list) {
  if (!jobsState.map || !jobsState.layer) return;
  jobsState.layer.clearLayers();
  const pts = spreadMarkers(list);
  for (const { v, lat, lon } of pts) {
    const mk = L.circleMarker([lat, lon], {
      radius: 6 + Math.round((v.score - 60) / 7),
      color: scoreColor(v.score),
      weight: 2,
      fillColor: scoreColor(v.score),
      fillOpacity: 0.5,
    });
    mk.bindPopup(jobPopup(v), { maxWidth: 300 });
    mk.addTo(jobsState.layer);
  }
  if (pts.length) {
    const bounds = L.latLngBounds(pts.map((p) => [p.lat, p.lon]));
    jobsState.map.fitBounds(bounds, { padding: [40, 40], maxZoom: 13 });
  }
}

// Направление (family) — стабильный цвет, чтобы чип и бейдж совпадали.
const FAMILY_HUE = {
  creative: "#a78bfa", tech: "#38bdf8", people: "#34d399", mgmt: "#fbbf24",
  office: "#60a5fa", transport: "#f97316", science: "#22d3ee",
  production: "#f472b6", other: "#94a3b8",
};

function jobCardHtml(v) {
  const w = Math.max(0, Math.min(100, ((v.score - 60) / 40) * 100));
  const b = v.breakdown || {};
  const chips = [
    ["интерес", b.interest], ["обучаемость", b.learning],
    ["черты", b.traits], ["условия", b.conditions], ["архетип", b.archetype],
  ].map(([k, val]) => `<span class="chip">${k} ${val}</span>`).join("");
  const sal = v.salary ? `<span class="jobSal">${esc(v.salary)}</span>` : "";
  const addr = v.address ? `<span class="jobAddr">${esc(v.address)}</span>` : "";
  const hue = FAMILY_HUE[v.family] || FAMILY_HUE.other;
  const fam = v.family_label
    ? `<span class="famBadge" style="--fh:${hue}">${esc(v.family_label)}</span>` : "";
  return `<article class="jobCard${v.demoted ? " demoted" : ""}" data-jid="${esc(v.id || "")}">
      <div class="jobTop">
        <div class="jobScore ${scoreClass(v.score)}">${v.score}%</div>
        <div class="jobMain">
          <a class="jobName" href="${esc(v.url)}" target="_blank" rel="noopener">${esc(v.name)}</a> ${fam}
          <div class="jobMeta">${esc(v.employer || "")} ${sal} ${addr}</div>
          <div class="jobBar"><i style="width:${w}%;background:${scoreColor(v.score)}"></i></div>
          <div class="jobChips">${chips}</div>
          ${(v.notes || []).length ? `<ul class="jobNotes">${v.notes.map((n) => `<li>${esc(n)}</li>`).join("")}</ul>` : ""}
          <div class="jobActions">
            <button type="button" class="coverBtn" data-jid="${esc(v.id || "")}">✉ Письмо</button>
          </div>
        </div>
      </div>
    </article>`;
}

function renderFamilyChips(summary) {
  const box = $("#jobsFamilies");
  if (!box) return;
  if (!summary || !summary.length) { box.innerHTML = ""; return; }

  const guide = (jobsState.data && jobsState.data.family_guide) || {};
  box.innerHTML = '<span class="jobsChipsLabel">Направления:</span>' + summary.map((f) => {
    const hue = FAMILY_HUE[f.family] || FAMILY_HUE.other;
    const on = jobsState.fam === f.family ? " on" : "";
    const hid = f.demoted ? ` <b class="famHidden">+${f.demoted}</b>` : "";
    const tip = (guide[f.family] && guide[f.family].description) || f.label;
    return `<button class="famChip${on}" data-f="${esc(f.family)}" style="--fh:${hue}"
              data-tip-h="${esc(f.label)}" data-tip="${esc(tip)}" tabindex="0">
              ${esc(f.label)} <b>${f.in_view}</b>${hid}</button>`;
  }).join("");

  $$(".famChip", box).forEach((b) => {
    b.onclick = () => {
      jobsState.fam = jobsState.fam === b.dataset.f ? "" : b.dataset.f;
      renderJobs(jobsState.data);
    };
  });
}

function renderJobList(list) {
  const box = $("#jobsList");
  if (!list.length) {
    box.innerHTML = '<div class="empty">Нет вакансий в этом диапазоне. '
      + 'Снизьте порог или измените запрос.</div>';
    return;
  }

  const shown = list.filter((v) => !v.demoted);
  const hidden = list.filter((v) => v.demoted);
  let html = shown.map(jobCardHtml).join("");

  // Cap-демпфированные вакансии не теряются — они под спойлером.
  if (hidden.length) {
    html += `<details class="jobsMore">
      <summary>Ещё ${hidden.length} из тех же направлений — ниже порога разнообразия</summary>
      ${hidden.map(jobCardHtml).join("")}
    </details>`;
  }
  box.innerHTML = html;
}

function renderJobs(data) {
  jobsState.data = data;
  const all = data.vacancies || [];

  renderFamilyChips(data.family_summary || []);

  const byFam = jobsState.fam
    ? all.filter((v) => (v.family || "other") === jobsState.fam) : all;
  const list = byFam.filter((v) => v.score >= jobsState.min);

  const famNote = jobsState.fam
    ? ` · фильтр: ${(data.family_guide || {})[jobsState.fam]?.label || jobsState.fam}` : "";
  const dem = (data.family_summary || []).reduce((a, f) => a + f.demoted, 0);
  $("#jobsCount").textContent = `${list.length} из ${data.fetched} · ${data.area_name || ""}${famNote}`
    + (dem && !jobsState.fam ? ` · ${dem} скрыто лимитом направления` : "");

  const used = data.queries_used || [];
  const qu = $("#jobsQueriesUsed");
  if (qu) {
    qu.textContent = used.length
      ? (data.query ? `Запрос: ${used[0]}` : `Искали по профилю: ${used.join(", ")}`)
      : "";
  }

  renderJobList(list);
  drawJobMarkers(list);
}

async function runJobs(refresh = false) {
  if (jobsState.busy) return;
  jobsState.busy = true;
  const btn = $("#jobsGo");
  const old = btn.textContent;
  btn.disabled = true;
  btn.textContent = "Ищу…";
  $("#jobsStatus").textContent = "поиск";
  $("#jobsStatus").className = "tag";
  $("#jobsList").innerHTML = '<div class="empty">Собираю вакансии с hh.ru — '
    + 'первый запрос занимает 20–60 секунд…</div>';

  const p = jobsPrefs();
  saveJobsPrefs();
  jobsState.fam = "";   // новый поиск — сбрасываем фильтр направления
  const qs = new URLSearchParams({
    query: p.query, area: p.area, pages: p.pages,
    min_salary: p.min_salary, work_format: p.work_format,
    min_score: "0", refresh: refresh ? "1" : "0",
  });
  if (state.profileId) qs.set("profile", state.profileId);

  try {
    const data = await api.get("/api/vacancies?" + qs.toString());
    renderJobs(data);
    $("#jobsStatus").textContent = "готово";
    $("#jobsStatus").className = "tag ok";
  } catch (e) {
    $("#jobsList").innerHTML = `<div class="empty">Ошибка: ${esc(e.message)}</div>`;
    $("#jobsStatus").textContent = "ошибка";
    $("#jobsStatus").className = "tag bad";
  } finally {
    jobsState.busy = false;
    btn.disabled = false;
    btn.textContent = old;
  }
}

function initJobs() {
  const key = state.profileId || "";
  if (!jobsState.meta || jobsState.profileKey !== key) {
    jobsState.profileKey = key;
    loadJobsMeta().then(() => initJobsMap());
  } else {
    initJobsMap();
  }
  if (jobsState.map) setTimeout(() => jobsState.map.invalidateSize(), 60);
}

$("#jobsGo").onclick = () => runJobs(false);
$("#jobsClear").onclick = async () => {
  try { await api.post("/api/vacancies/clear_cache", {}); } catch (e) {}
  runJobs(true);
};
$("#jobsMin").oninput = (e) => {
  jobsState.min = +e.target.value;
  $("#jobsMinLabel").textContent = jobsState.min + "%";
  if (jobsState.data) renderJobs(jobsState.data);
};
$("#jobsQuery").addEventListener("keydown", (e) => {
  if (e.key === "Enter") runJobs(false);
});



$("#form").addEventListener("submit", submitForm);

$("#newPerson").onclick = () => {
  const f = $("#form").elements;
  f.name.value = "";
  f.date.value = "";
  f.time.value = "";
  $("#city").value = "";
  f.name.focus();
  switchView("profile");
};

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
    alert(`Импортирован профиль: ${prof.birth.name}`);
  } catch (e) {
    alert("Не удалось импортировать: " + e.message);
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

// ------------------------------------------------- режим хозяина (доступ ко всему)

function paintMasterToggle() {
  const b = $("#masterToggle");
  if (!b) return;
  const on = localStorage.getItem("kl-master") === "1";
  b.textContent = on ? "🔓 Полный доступ" : "🔒 Обычный";
  b.classList.toggle("on", on);
  b.title = on
    ? "Режим хозяина включён: все тесты и разделы доступны для любого возраста"
    : "Включить режим хозяина: все тесты и разделы для любого возраста";
}

const masterBtn = $("#masterToggle");
if (masterBtn) {
  masterBtn.onclick = () => {
    const on = localStorage.getItem("kl-master") === "1";
    localStorage.setItem("kl-master", on ? "0" : "1");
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
    const bar = Math.max(0, Math.min(100, ((m.score - 50) / 50) * 100));
    const axes = Object.entries(m.axes_breakdown || {})
      .sort((a, b) => b[1] - a[1])
      .slice(0, 5)
      .map(([k, v]) => `<span class="chip">${AXIS_RU_SHORT[k] || k}: ${v}%</span>`)
      .join("");
    return `<div class="profMatch" data-idx="${i}" title="Нажмите, чтобы узнать подробнее"
        style="border-left:3px solid ${color}">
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

// ------------------------------------------------------- cover letters

const coverState = { vacancy: null, variant: 0, last: null };

function findVacancy(id) {
  const all = (jobsState.data && jobsState.data.vacancies) || [];
  return all.find((v) => String(v.id) === String(id)) || null;
}

function openCoverModal(id) {
  const v = findVacancy(id);
  if (!v) return;
  coverState.vacancy = v;
  coverState.variant = 0;
  coverState.last = null;

  $("#coverFor").textContent = `«${v.name}»${v.employer ? " · " + v.employer : ""} · совпадение ${v.score}%`;
  $("#coverText").hidden = true;
  $("#coverCopy").disabled = true;
  $("#coverVariant").disabled = true;
  $("#coverStatus").textContent = "цифры усиливают письмо — впишите 1–2 достижения";
  $("#coverBasis").textContent = "";
  $("#coverAch").value = localStorage.getItem("careerlab.coverAch") || "";
  $("#coverModal").classList.remove("hidden");
  genCover();
}

function closeCoverModal() {
  $("#coverModal").classList.add("hidden");
}

async function genCover() {
  if (!coverState.vacancy) return;
  const ach = ($("#coverAch").value || "").trim();
  localStorage.setItem("careerlab.coverAch", ach);
  const status = $("#coverStatus");
  status.textContent = "пишу…";
  try {
    const out = await api.post("/api/cover", {
      profile: state.profileId,
      vacancy: coverState.vacancy,
      achievements: ach ? ach.split("\n").filter(Boolean) : [],
      salary: parseInt($("#jobsSalary").value || "0", 10) || null,
      variant: coverState.variant,
    });
    coverState.last = out;
    const pre = $("#coverText");
    pre.textContent = out.text;
    pre.hidden = false;
    $("#coverCopy").disabled = false;
    $("#coverVariant").disabled = false;
    status.textContent = "";
    // Служебная строка: из чего собрано. Пользователю видно, работодателю — нет.
    const basis = (out.axes_used || []).map((a) => AXIS_RU_SHORT[a] || a).join(", ");
    const facts = out.facts_used ? ` + ${out.facts_used} ваших цифр` : "";
    $("#coverBasis").textContent = "основано на: " + basis + facts
      + ` · ${out.words} слов, ${out.chars} знаков`;
  } catch (e) {
    status.textContent = "не вышло: " + e.message;
  }
}

if ($("#coverModal")) {
  $("#coverModalClose").addEventListener("click", closeCoverModal);
  $("#coverModal").addEventListener("click", (e) => {
    if (e.target === $("#coverModal")) closeCoverModal();
  });
  $("#coverGen").addEventListener("click", () => { coverState.variant = 0; genCover(); });
  $("#coverVariant").addEventListener("click", () => { coverState.variant += 1; genCover(); });
  $("#coverCopy").addEventListener("click", async () => {
    if (!coverState.last) return;
    const full = (coverState.last.subject ? coverState.last.subject + "\n\n" : "")
      + coverState.last.text;
    try {
      await navigator.clipboard.writeText(full);
      $("#coverStatus").textContent = "скопировано";
    } catch (e) {
      // Fallback для file:// и старых браузеров
      const ta = document.createElement("textarea");
      ta.value = full;
      document.body.appendChild(ta);
      ta.select();
      document.execCommand("copy");
      ta.remove();
      $("#coverStatus").textContent = "скопировано";
    }
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !$("#coverModal").classList.contains("hidden")) closeCoverModal();
  });
  // Делегирование: кнопки появляются при каждой перерисовке списка.
  document.addEventListener("click", (e) => {
    const b = e.target.closest(".coverBtn");
    if (b) openCoverModal(b.dataset.jid);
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

    // Populate direction filter
    const sel = $("#profDirection");
    sel.innerHTML = '<option value="">Все направления</option>' +
      (d.directions || []).map(dd =>
        `<option value="${dd.id}">${dd.name} (${dd.count})</option>`
      ).join("");

    renderProfMatches(profMatchesAll);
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
  const dir = $("#profDirection").value;
  let filtered = profMatchesAll;
  if (dir) filtered = filtered.filter(m => m.direction === dir);
  if (query) filtered = filtered.filter(m => m.name.toLowerCase().includes(query));
  renderProfMatches(filtered);
}

$("#profSearch").addEventListener("input", filterProfessions);
$("#profDirection").addEventListener("change", filterProfessions);

initTooltips();
boot();
