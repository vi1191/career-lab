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

function renderProfile(p) {
  const c = $("#view-profile");
  c.innerHTML = "";
  const axes = (p.traits && p.traits.axes) || (p.traits_base && p.traits_base.axes) || [];
  c.append(
    renderHero(p),
    renderTraits(axes, p.tests && Object.keys(p.tests).length ? "Сводка черт · с тестами" : "Сводка черт · без тестов"),
    renderMatrix(p.matrix),
    renderSky(p),
    renderChinese(p.chinese),
    renderName(p.name)
  );
}

// -------------------------------------------------------------- portrait

function renderPortrait(pt) {
  const c = $("#portraitBody");
  c.innerHTML = "";

  const head = card("", null);
  head.classList.add("hero");
  const h = document.createElement("div");
  h.className = "portraitHead";
  h.textContent = pt.headline;
  head.appendChild(h);
  c.appendChild(head);

  const sum = card("Коротко о тебе", null);
  const sp = document.createElement("div");
  sp.className = "portraitSummary";
  sp.innerHTML = pt.summary.map((x) => `<p>${x}</p>`).join("");
  sum.appendChild(sp);
  c.appendChild(sum);

  for (const s of pt.sections) {
    const el = card(s.title, null);
    if (s.paragraphs && s.paragraphs.length) {
      const d = document.createElement("div");
      d.className = "psec";
      d.style.marginTop = "0";
      d.innerHTML = s.paragraphs.map((x) => `<p>${x}</p>`).join("");
      el.appendChild(d);
    }
    if (s.bullets && s.bullets.length) {
      const d = document.createElement("div");
      d.className = "psec";
      d.style.marginTop = "0";
      d.innerHTML = `<ul>${s.bullets.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>`;
      el.appendChild(d);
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
  f.lat.value = b.lat;
  f.lon.value = b.lon;
  f.utc.value = b.utc;
  const sel = $("#city");
  sel.value = [...sel.options].some((o) => o.value === b.place) ? b.place : "";
}

async function loadCities() {
  state.cities = await api.get("/api/cities");
  const sel = $("#city");
  sel.innerHTML = '<option value="">— другая точка —</option>' +
    Object.keys(state.cities).map((c) => `<option value="${esc(c)}">${esc(c)}</option>`).join("");
  sel.onchange = () => {
    const c = state.cities[sel.value];
    if (!c) return;
    const f = $("#form").elements;
    f.lat.value = c.lat;
    f.lon.value = c.lon;
    f.utc.value = c.utc;
  };
}

async function submitForm(ev) {
  ev.preventDefault();
  const f = $("#form").elements;
  const body = {
    name: f.name.value.trim() || "Без имени",
    date: f.date.value,
    time: f.time.value,
    place: $("#city").value || "указано вручную",
    lat: parseFloat(f.lat.value) || 0,
    lon: parseFloat(f.lon.value) || 0,
    utc: parseInt(f.utc.value, 10) || 0,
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
    $("#saved").textContent = "сохранено " + (prof.saved_at || "").replace("T", " ");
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
  if (name === "people") loadPeople();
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

// ------------------------------------------------------------------- init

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

initTooltips();
boot();
