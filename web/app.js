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
    chips.innerHTML = p.top_axes
      .map((a) => `<span class="chip">${esc(a.label)} <b>${a.value}</b></span>`).join("");
    el.appendChild(chips);
  }
  return el;
}

function renderTraits(axes, title) {
  const el = card(title, axes.length + " осей");
  for (const a of axes) {
    const row = document.createElement("div");
    row.className = "axis";

    const desc = g("axes", a.axis);
    const name = document.createElement("div");
    name.className = "axis-name";
    name.innerHTML =
      `<span class="has-tip"${tip(a.label, desc)}>${esc(a.label)}</span>` +
      `<small>${a.sources.length} слоёв · разброс ${a.spread}</small>`;

    const bar = document.createElement("div");
    bar.className = "bar" + (a.mean < 45 ? " low" : "");
    bar.innerHTML = `<i style="width:${a.mean}%"></i>`;

    const chips = document.createElement("div");
    chips.className = "chips";
    chips.innerHTML = a.sources
      .map((s) => {
        const g = LAYER_GROUP[s.layer] || s.layer;
        const off = Math.abs(s.value - a.mean) > 22;
        return `<span class="chip${off ? " dis" : ""}">${esc(g)} <b>${s.value}</b></span>`;
      })
      .join("") + `<span class="chip${a.agreement < 60 ? " dis" : ""}">согласие <b>${a.agreement}</b></span>`;

    const wrap = document.createElement("div");
    wrap.append(bar, chips);

    const val = document.createElement("div");
    val.className = "axis-val";
    val.textContent = a.mean;

    row.append(name, wrap, val);
    el.appendChild(row);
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
       <div class="small">Год ${c.year} · Новый год по календарю ${esc(c.new_year)}</div>
       <div class="small">Ствол <span class="has-tip"${tip(c.stem, g("misc", "stem"))}>${esc(c.stem)}</span>
         · ветвь <span class="has-tip"${tip(c.branch, g("misc", "branch"))}>${esc(c.branch)}</span>
         · стихия <span class="has-tip"${tip(c.element, elm && elm.full)}>${esc(c.element)}</span></div>
     </div>`;
  el.appendChild(box);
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
  title.textContent = "Прогноз на сегодня";
  h.appendChild(title);
  const tag = document.createElement("span");
  tag.className = "tag";
  tag.textContent = "локальный расчёт";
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
  if (t) t.textContent = f.date === localIso() ? "Прогноз на сегодня" : `Прогноз на ${dayRu(f.date)}`;

  const m = f.moon || {};
  const chips = [
    `☽ ${esc(m.sign || "—")} · ${esc(m.phase || "")} · ${Math.round((m.illum || 0) * 100)}%`,
    `стихия дня: ${esc(f.dominant_element || "—")}`,
  ];
  const retro = f.retrograde || [];
  chips.push(retro.length
    ? "ретро: " + retro.map((k) => esc(PLANET_RU[k] || k)).join(", ")
    : "ретроградных планет нет");

  box.innerHTML = "";

  const cw = document.createElement("div");
  cw.className = "fcChips";
  cw.innerHTML = chips.map((c) => `<span class="fcChip">${c}</span>`).join("");
  box.appendChild(cw);

  const sum = document.createElement("p");
  sum.className = "fcSummary";
  sum.textContent = f.summary || "";
  box.appendChild(sum);

  const tr = f.transits || [];
  if (tr.length) {
    const cap = document.createElement("div");
    cap.className = "fcCap";
    cap.textContent = "Транзиты дня к натальной карте";
    box.appendChild(cap);
    const ul = document.createElement("ul");
    ul.className = "fcTransits";
    for (const line of tr) {
      const li = document.createElement("li");
      li.textContent = line;
      ul.appendChild(li);
    }
    box.appendChild(ul);
  } else {
    const p = document.createElement("p");
    p.className = "note";
    p.textContent = "Заметных аспектов к натальной карте сегодня нет — " +
      "обычный день без астрологических акцентов.";
    box.appendChild(p);
  }

  const det = document.createElement("details");
  det.className = "fcDisc";
  const s = document.createElement("summary");
  s.textContent = "как это считается и почему это не предсказание";
  const dp = document.createElement("p");
  dp.textContent = f.disclaimer || "";
  det.append(s, dp);
  box.appendChild(det);
}

function renderProfile(p) {
  const c = $("#view-profile");
  c.innerHTML = "";
  const axes = (p.traits && p.traits.axes) || (p.traits_base && p.traits_base.axes) || [];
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

// -------------------------------------------------------------- portrait

function renderPortrait(pt) {
  const c = $("#portraitBody");
  c.innerHTML = "";
  const d = pt.diff || null;

  const head = card("", null);
  head.classList.add("hero");
  const h = document.createElement("div");
  h.className = "portraitHead" + (d && d.headline_changed ? " pChanged" : "");
  h.textContent = pt.headline;
  head.appendChild(h);
  c.appendChild(head);

  const sum = card("Коротко о тебе", null);
  const sp = document.createElement("div");
  sp.className = "portraitSummary";
  const sumMarks = (d && d.summary) || [];
  sp.innerHTML = pt.summary.map((x, i) =>
    `<p${sumMarks.includes(i) ? ' class="pChanged"' : ""}>${x}</p>`).join("");
  sum.appendChild(sp);
  c.appendChild(sum);

  if (d) {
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
    c.appendChild(panel);
  }

  for (const s of pt.sections) {
    const el = card(s.title, null);
    if (s.added) el.classList.add("secAdded");
    else if (s.changed) el.classList.add("secMoved");
    const pMarks = (s.changed && s.changed.paragraphs) || [];
    const bMarks = (s.changed && s.changed.bullets) || [];
    const pCls = (i) => s.added ? "pAdded" : (pMarks.includes(i) ? "pChanged" : "");
    const bCls = (i) => s.added ? "liAdded" : (bMarks.includes(i) ? "liChanged" : "");
    if (s.paragraphs && s.paragraphs.length) {
      const d2 = document.createElement("div");
      d2.className = "psec";
      d2.style.marginTop = "0";
      d2.innerHTML = s.paragraphs.map((x, i) => {
        const cls = pCls(i);
        return `<p${cls ? ` class="${cls}"` : ""}>${x}</p>`;
      }).join("");
      el.appendChild(d2);
    }
    if (s.bullets && s.bullets.length) {
      const d2 = document.createElement("div");
      d2.className = "psec";
      d2.style.marginTop = "0";
      d2.innerHTML = `<ul>${s.bullets.map((x, i) => {
        const cls = bCls(i);
        return `<li${cls ? ` class="${cls}"` : ""}>${esc(x)}</li>`;
      }).join("")}</ul>`;
      el.appendChild(d2);
    }
    c.appendChild(el);
  }

  const dis = document.createElement("div");
  dis.className = "disclaimer";
  dis.textContent = pt.disclaimer;
  c.appendChild(dis);

  $("#portraitMode").textContent = pt.mode === "full" ? "с тестами" : "без тестов";
  $("#portraitMode").className = "tag " + (pt.mode === "full" ? "ok" : "");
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
}

// -------------------------------------------------------------------- jobs

const jobsState = {
  meta: null,
  map: null,
  layer: null,
  data: null,
  min: 60,
  busy: false,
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

function renderJobList(list) {
  const box = $("#jobsList");
  if (!list.length) {
    box.innerHTML = '<div class="empty">Нет вакансий в этом диапазоне. '
      + 'Снизьте порог или измените запрос.</div>';
    return;
  }
  box.innerHTML = list.map((v) => {
    const w = Math.max(0, Math.min(100, ((v.score - 60) / 40) * 100));
    const b = v.breakdown || {};
    const chips = [
      ["интерес", b.interest], ["обучаемость", b.learning],
      ["черты", b.traits], ["условия", b.conditions], ["архетип", b.archetype],
    ].map(([k, val]) => `<span class="chip">${k} ${val}</span>`).join("");
    const sal = v.salary ? `<span class="jobSal">${esc(v.salary)}</span>` : "";
    const addr = v.address ? `<span class="jobAddr">${esc(v.address)}</span>` : "";
    return `<article class="jobCard">
      <div class="jobTop">
        <div class="jobScore ${scoreClass(v.score)}">${v.score}%</div>
        <div class="jobMain">
          <a class="jobName" href="${esc(v.url)}" target="_blank" rel="noopener">${esc(v.name)}</a>
          <div class="jobMeta">${esc(v.employer || "")} ${sal} ${addr}</div>
          <div class="jobBar"><i style="width:${w}%;background:${scoreColor(v.score)}"></i></div>
          <div class="jobChips">${chips}</div>
          ${(v.notes || []).length ? `<ul class="jobNotes">${v.notes.map((n) => `<li>${esc(n)}</li>`).join("")}</ul>` : ""}
        </div>
      </div>
    </article>`;
  }).join("");
}

function renderJobs(data) {
  jobsState.data = data;
  const all = data.vacancies || [];
  const list = all.filter((v) => v.score >= jobsState.min);
  $("#jobsCount").textContent = `${list.length} из ${data.fetched} · ${data.area_name || ""}`;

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
    const salary = m.salary_from != null && m.salary_to != null
      ? `<span style="font-size:12px;color:#94a3b8">₽${(m.salary_from/1e3).toFixed(0)}к–${(m.salary_to/1e3).toFixed(0)}к</span>`
      : "";
    return `<div class="profMatch" data-idx="${i}" title="Нажмите, чтобы узнать подробнее"
        style="border-left:3px solid ${color}">
      <div class="profMatchHead">
        <span class="profScore" style="color:${color}">${m.score}%</span>
        <span class="profName">${esc(m.name)}</span>
        ${salary}
        <span class="profScore" style="color:#888;font-size:12px">оси=${m.axes_score}% ри=${m.riasec_score}%</span>
      </div>
      <div class="profBar"><i style="width:${bar}%;background:${color}"></i></div>
      <div class="profChips">${axes}</div>
    </div>`;
  }).join("");
}

function showProfModal(m) {
  const modal = $("#profModal");
  const body = $("#profModalBody");
  if (!modal || !body) return;

  const dir = m.direction_name || m.direction || "";
  const salary = (m.salary_from != null && m.salary_to != null)
    ? `<span class="chip">₽${Math.round(m.salary_from / 1e3)}к–${Math.round(m.salary_to / 1e3)}к</span>`
    : "";
  const area = m.area ? `<span class="chip">${esc(m.area)}</span>` : "";
  const duties = (m.duties || []).length
    ? `<div class="profModalSection"><h4>Примерные обязанности</h4>
         <ul>${m.duties.map(d => `<li>${esc(d)}</li>`).join("")}</ul></div>`
    : "";
  const description = m.description
    ? `<div class="profModalSection"><h4>Кратко о профессии</h4>
         <p>${esc(m.description)}</p></div>`
    : "";
  const axes = Object.entries(m.axes_breakdown || {})
    .sort((a, b) => b[1] - a[1])
    .slice(0, 6)
    .map(([k, v]) => `<span class="chip">${AXIS_RU_SHORT[k] || k}: <b>${v}%</b></span>`)
    .join("");

  body.innerHTML = `
    <h3 class="profModalTitle">${esc(m.name)}</h3>
    <div class="profModalMeta">
      <span class="chip" style="color:#38bdf8">совпадение ${m.score}%</span>
      ${dir ? `<span class="chip">${esc(dir)}</span>` : ""}
      ${salary}${area}
    </div>
    ${description}
    ${duties}
    <div class="profModalSection"><h4>Требования по чертам</h4>
      <div class="profModalAxes">${axes}</div></div>`;

  modal.classList.remove("hidden");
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
    // Загружаем все 524 совпадения
    const d = await api.get(`/api/professions/match?profile=${state.profileId}&limit=524`);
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
