// Career Lab — Matrix tab.
// The wheel of destiny: 22 arcana, the profile's own points and the lines
// between them, drawn on a 2D canvas from the calculation the server does.
// No libraries, and the only request is to the local API.
(function () {
  "use strict";

  const $ = (s, r = document) => r.querySelector(s);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;",
              "'": "&#39;" }[c]));

  const TAU = Math.PI * 2;

  const MONTHS = ["января", "февраля", "марта", "апреля", "мая", "июня",
    "июля", "августа", "сентября", "октября", "ноября", "декабря"];

  const NOTE = "Матрица судьбы: 22 аркана по кругу. Подсвечены арканы вашего " +
    "профиля, линии связывают день, месяц, год, карму и центр. " +
    "Нажмите на сектор — покажу значение аркана.";

  const S = {
    profileId: null,
    scene: null,      // what /api/profiles/<id>/space returns: arcana + points
    canvas: null,
    ctx: null,
    w: 0,
    h: 0,
    dpr: 1,
    matrixSel: null,
    mcOpen: {},   // раскрытые детали в панели матрицы (сохраняются между кликами)
    dirty: true,
    raf: 0,
    open: false,
    drag: null,
    mgeo: null,   // wheel geometry, rebuilt on resize and on HUD change
  };


  // ------------------------------------------------------------- utils

  function fmtDate(iso) {
    const p = String(iso).split("-");
    if (p.length !== 3) return iso;
    return `${Number(p[2])} ${MONTHS[Number(p[1]) - 1]} ${p[0]}`;
  }

  function status(text, kind) {
    const el = $("#spaceStatus");
    if (!el) return;
    el.textContent = text;
    el.className = "tag" + (kind ? " " + kind : "");
  }

  async function fetchScene() {
    const r = await fetch(`/api/profiles/${encodeURIComponent(S.profileId)}/space`);
    const j = await r.json();
    if (!r.ok) throw new Error(j.error || r.statusText);
    return j;
  }

  // Аркан, выбранный при открытии вкладки: «Занятость» (работа). Вкладка про
  // профессию, поэтому человек сразу видит свой аркан занятости, а не пустой
  // выбор. Deeplink ?spaceArc= перекрывает этот выбор в open().
  function defaultArcana() {
    const career = matrixPositions().find((p) => p[0] === "career");
    return career ? career[2] : null;
  }

  async function load() {
    status("загрузка…", "warn");
    try {
      S.scene = await fetchScene();
      S.matrixSel = defaultArcana();
      renderInfo();
      status("готово", "ok");
    } catch (e) {
      status("ошибка", "bad");
      console.error(e);
      const info = $("#spaceInfo");
      if (info) info.innerHTML =
        `<div class="spaceInfoCard"><h4>Ошибка</h4><div class="spSub">${esc(e.message)}</div></div>`;
    }
  }

  // ------------------------------------------------------------ resize

  function resize() {
    const c = S.canvas;
    if (!c) return;
    const rect = c.getBoundingClientRect();
    S.dpr = Math.min(2, window.devicePixelRatio || 1);
    S.w = Math.max(1, rect.width);
    S.h = Math.max(1, rect.height);
    c.width = Math.round(S.w * S.dpr);
    c.height = Math.round(S.h * S.dpr);
    S.ctx.setTransform(S.dpr, 0, 0, S.dpr, 0, 0);
    S.mgeo = null;   // размер canvas изменился — геометрию матрицы пересчитать
    S.dirty = true;
  }

  function hexA(hex, a) {
    const m = /^#?([0-9a-f]{6})$/i.exec(hex || "");
    if (!m) return `rgba(148,163,184,${a})`;
    const n = parseInt(m[1], 16);
    return `rgba(${(n >> 16) & 255},${(n >> 8) & 255},${n & 255},${a})`;
  }

  function showHelp() {
    const el = $("#spaceHelp");
    if (!el) return;
    el.classList.remove("hidden");
    const body = $("#spaceHelpBody");
    body.innerHTML = `
      <h3 style="margin:0 44px 14px 0;font-size:17px;">💫 Как читать матрицу</h3>
      <div class="helpGroup">
        <h4>🔢 Матрица и Арканы</h4>
        <div class="helpItem"><span class="helpTerm">Матрица судьбы</span><span class="helpText">Поле чисел, рассчитанное по дате рождения. Каждое число соответствует аркану — архетипу энергии.</span></div>
        <div class="helpItem"><span class="helpTerm">Арканы</span><span class="helpText">22 старших аркана Таро — от Шута (0) до Мира (21). Каждый описывает тип энергии в вашей карте.</span></div>
        <div class="helpItem"><span class="helpTerm">Свёртка числа</span><span class="helpText">Число сворачивают до 1–22 суммой цифр: 1989 → 1+9+8+9 = 27 → 2+7 = 9. Так любое число даты попадает в один из 22 арканов.</span></div>
        <div class="helpItem"><span class="helpTerm">Точки матрицы</span><span class="helpText">День, Месяц, Год — база. Карма — задача, Центр — ядро личности. Комфорт, Занятость, Деньги — сферы жизни. Таланты и четыре точки Рода — то, что дано от рождения и передано семьёй.</span></div>
      </div>
      <div class="helpGroup">
        <h4>🃏 Все 22 аркана</h4>
        <div class="helpArcana">${(S.scene && S.scene.arcana || []).map((a) =>
          `<div class="helpArc"><span class="helpArcNum">${a.value}</span>`
          + `<span class="helpArcName">${esc(a.name)}</span>`
          + `<span class="helpArcText">${esc(a.full || a.meaning)}</span></div>`
        ).join("")}</div>
      </div>
      <div class="helpGroup">
        <h4>🔭 Как это устроено</h4>
        <div class="helpItem"><span class="helpTerm">Колесо</span><span class="helpText">22 сектора — по числу арканов. Сектор подсвечен, если этот аркан стоит в вашей карте хотя бы в одной точке; чем больше точек сошлось на одном числе, тем ярче сектор.</span></div>
        <div class="helpItem"><span class="helpTerm">Линии</span><span class="helpText">Жёлтая цепочка ведёт база → карма → центр: день и месяц складываются в год, год с кармой дают центр. Цветные лучи расходятся от центра к сферам жизни и к четырём линиям рода. Цвет луча и подпись внизу — всегда про одну и ту же точку.</span></div>
        <div class="helpItem"><span class="helpTerm">Клик</span><span class="helpText">По сектору колеса или по строке в списке справа — сверху появляется карточка аркана, а в ней все точки, где это число стоит, и объяснение каждой.</span></div>
        <div class="helpItem"><span class="helpTerm">Откуда числа</span><span class="helpText">Всё считается на сервере по дате рождения из профиля, а не берётся из готового списка. Кнопка «Как считается» под карточкой показывает каждый шаг на ваших числах.</span></div>
        <div class="helpItem"><span class="helpTerm">Честно о методе</span><span class="helpText">Матрица — авторская нумерологическая схема на 22 арканах Таро. Это культурное наследие и способ подумать о себе, а не научный факт и не приговор. Совпадения с тестами и портретом тоже считаются подсказкой, а не доказательством.</span></div>
      </div>

      <div class="helpGroup">
        <h4>🧒 Если тебе до 14 лет</h4>
        <div class="helpStep"><b>1.</b> Это колесо из 22 секторов — как часы, только вместо часов твои сильные стороны.</div>
        <div class="helpStep"><b>2.</b> Каждое число твоей даты рождения превращается в аркан — картинку-подсказку. Например, 1989 → 1+9+8+9 = 27 → 2+7 = 9.</div>
        <div class="helpStep"><b>3.</b> Нажми на любой сектор — сверху появится карточка: что значит это число и где оно у тебя стоит.</div>
        <div class="helpStep"><b>4.</b> Жёлтая линия — главная цепочка: из дня и месяца собирается год, из года и кармы — центр. Это про тебя главное.</div>
        <div class="helpStep"><b>5.</b> Цветные лучи — про то, что тебе приятно (комфорт), чем заниматься (дело), как зарабатывать (деньги), что умеешь (таланты) и что пришло от семьи (род).</div>
        <div class="helpStep"><b>6.</b> Это не диагноз и не предсказание. Это способ заметить, что тебе уже сейчас интересно, — и выбрать профессию, где это пригодится.</div>
      </div>`;
  }

  // ------------------------------------------------------------- data

  // Описание аркана без повтора его имени (имя уже показано отдельно).
  function stripName(a) {
    const full = a.full || a.meaning || "";
    return full.startsWith(a.name + " — ") ? full.slice(a.name.length + 3) : full;
  }

  // Плоский список всех точек матрицы: [ключ, подпись, число].
  // Число уже свёрнуто сервером в 1..22; фильтр отбрасывает отсутствующее.
  function matrixPositions() {
    const raw = (S.scene && S.scene.matrix && S.scene.matrix.raw) || {};
    const list = [
      ["day", "День", raw.day],
      ["month", "Месяц", raw.month],
      ["year", "Год", raw.year],
      ["karma", "Карма", raw.karma],
      ["center", "Центр", raw.center],
      ["comfort", "Комфорт", raw.comfort],
      ["career", "Занятость", raw.career],
      ["money", "Деньги", raw.money],
    ];
    if (Array.isArray(raw.talents)) {
      raw.talents.forEach((v, i) => list.push(["talent" + i, "Талант " + (i + 1), v]));
    }
    if (raw.ancestral) {
      const names = {
        father_male: "Род по отцу", mother_male: "Род по матери",
        father_female: "Род по отцу (жен.)", mother_female: "Род по матери (жен.)",
      };
      for (const k of Object.keys(raw.ancestral)) {
        list.push([k, names[k] || k, raw.ancestral[k]]);
      }
    }
    return list.filter((x) => x[2] >= 1 && x[2] <= 22);
  }

  // Короткая подпись точки для кольца: в секторе мало места.
  const POINT_SHORT = {
    "Занятость": "Дело",
    "Род по отцу": "Род отец",
    "Род по матери": "Род мать",
    "Род по отцу (жен.)": "Род отец·ж",
    "Род по матери (жен.)": "Род мать·ж",
  };
  function shortPoint(name) {
    const s = POINT_SHORT[name] || name;
    return s.length > 10 ? s.slice(0, 9) + "…" : s;
  }

  // Геометрия колеса: центр и радиус. Считается по фактической высоте
  // строк HUD, потому что HUD лежит поверх canvas (position:absolute) —
  // без этого легенда и чипы ложились на нижние сектора колеса.
  //
  // Значение кэшируется: размеры HUD читаются из DOM, и пересчитывать их
  // каждый кадр означало бы форсировать layout 60 раз в секунду.
  // Кэш сбрасывается в renderHud() и resize().
  function matrixGeom(w, h) {
    const cached = S.mgeo;
    if (cached && cached.w === w && cached.h === h) return cached;

    let topPad = 44;
    let botPad = 76;
    const hud = $("#spaceHud");
    if (hud) {
      const t = hud.querySelector(".spaceHudTop");
      const b = hud.querySelector(".spaceHudBottom");
      if (t && t.offsetHeight) topPad = t.offsetTop + t.offsetHeight + 10;
      if (b && b.offsetHeight) botPad = (h - b.offsetTop) + 10;
    }
    const avail = Math.max(150, h - topPad - botPad);
    // 0.40 от ширины — оставляет полосу по краям, чтобы подписи секторов
    const R = Math.max(70, Math.min(w * 0.40, avail / 2));
    S.mgeo = {
      w: w, h: h,
      cx: w / 2,
      cy: topPad + (h - topPad - botPad) / 2,
      R: R,
    };
    return S.mgeo;
  }

  // Цвет точки по её группе. Тот же набор стоит в легенде под колесом
  // (renderHud) — менять нужно в обоих местах, иначе легенда соврёт.
  const PCOLOR = {
    day: "#fbbf24", month: "#fbbf24", year: "#fbbf24",
    karma: "#fbbf24", center: "#fbbf24",
    comfort: "#34d399", career: "#38bdf8", money: "#f472b6",
    talent0: "#a78bfa", talent1: "#a78bfa",
    father_male: "#f87171", father_female: "#f87171",
    mother_male: "#fb923c", mother_female: "#fb923c",
  };

  // Порядок обхода при рисовании лучей. Нужен, потому что часть точек
  // матрицы совпадает по числу («Деньги» и «Род по отцу (жен.)» всегда
  // равны): в одну точку ведёт один луч, а не два разных цвета.
  const PRAY_ORDER = ["comfort", "career", "money", "father_male",
    "mother_male", "talent0", "talent1", "father_female", "mother_female"];

  function drawMatrix() {
    const ctx = S.ctx;
    const w = S.w;
    const h = S.h;
    ctx.fillStyle = "#04070f";
    ctx.fillRect(0, 0, w, h);

    const g = matrixGeom(w, h);
    const cx = g.cx;
    const cy = g.cy;
    const R = g.R;

    const RIN = R * 0.58;   // внутренняя граница кольца
    const RN = R * 0.72;    // радиус, на котором стоит номер аркана
    const RL = R * 0.87;    // радиус подписи точек

    const positions = matrixPositions();
    const used = new Set(positions.map((p) => p[2]));

    // Точки матрицы: «Центр» рисуем в середине, остальные — в секторах.
    const centre = positions.find((p) => p[0] === "center");
    const ringPts = positions.filter((p) => p[0] !== "center");
    const byNum = {};
    for (const p of ringPts) (byNum[p[2]] = byNum[p[2]] || []).push(p);

    const angOf = (n) => -Math.PI / 2 + (n - 0.5) * TAU / 22;
    const posOf = (n) => [cx + Math.cos(angOf(n)) * RN, cy + Math.sin(angOf(n)) * RN];

    // Шрифты зависят от радиуса: на низком окне 22 сектора и подписи
    // фиксированного размера превращались в кашу.
    const FONT = "Inter, Segoe UI, system-ui, sans-serif";
    const fNum = Math.max(9, Math.min(13, R * 0.060));
    const fLab = Math.max(7, Math.min(9.5, R * 0.042));
    // Ширина сектора на радиусе RL — больше этого текста в сектор не лезет.
    const slot = 2 * RL * Math.sin(TAU / 44) * 0.92;

    // soft centre glow
    const glow = ctx.createRadialGradient(cx, cy, 0, cx, cy, R * 1.06);
    glow.addColorStop(0, "rgba(56,189,248,0.10)");
    glow.addColorStop(1, "rgba(56,189,248,0)");
    ctx.fillStyle = glow;
    ctx.fillRect(0, 0, w, h);

    // sectors
    for (let i = 0; i < 22; i++) {
      const a0 = -Math.PI / 2 + i * TAU / 22;
      const a1 = a0 + TAU / 22;
      const n = i + 1;
      const active = used.has(n);
      const sel = S.matrixSel === n;
      ctx.beginPath();
      ctx.arc(cx, cy, RIN, a0, a1);
      ctx.arc(cx, cy, R, a1, a0, true);
      ctx.closePath();
      ctx.fillStyle = sel ? "rgba(56,189,248,0.30)"
        : active ? "rgba(56,189,248,0.14)" : "rgba(148,163,184,0.04)";
      ctx.fill();
      if (sel) {
        ctx.strokeStyle = "rgba(186,230,253,0.85)";
        ctx.lineWidth = 1.4;
        ctx.stroke();
      } else if (active) {
        ctx.strokeStyle = "rgba(56,189,248,0.30)";
        ctx.lineWidth = 1;
        ctx.stroke();
      }

      const am = (a0 + a1) / 2;
      const items = byNum[n];
      // Единичный вектор сектора: умножаем НА радиус, а не прибавляем к центру.
      const ux = Math.cos(am);
      const uy = Math.sin(am);
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";

      // номер аркана: число внутри, подпись точки — радиусом наружу
      ctx.font = `${active ? "bold " : ""}${fNum.toFixed(1)}px ${FONT}`;
      ctx.fillStyle = sel ? "#e0f2fe" : active ? "#bae6fd" : "rgba(148,163,184,0.42)";
      ctx.fillText(String(n), cx + ux * RN, cy + uy * RN);

      // подпись точек: одна строка, и только если влезает в сектор.
      // Всё, что не влезло, показывается выноской у выбранного сектора.
      if (items) {
        ctx.font = `${fLab.toFixed(1)}px ${FONT}`;
        ctx.fillStyle = sel ? "#e0f2fe" : "rgba(186,230,253,0.62)";
        const one = items.length === 1 ? shortPoint(items[0][1]) : "";
        const text = one && ctx.measureText(one).width <= slot
          ? one
          : (items.length > 1 ? "·" + items.length : "");
        if (text) ctx.fillText(text, cx + ux * RL, cy + uy * RL);
      }
    }

    // контуры кольца
    ctx.strokeStyle = "rgba(56,189,248,0.22)";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.arc(cx, cy, R, 0, TAU);
    ctx.stroke();
    ctx.beginPath();
    ctx.arc(cx, cy, RIN, 0, TAU);
    ctx.stroke();

    // chain: день → месяц → год → карма → центр
    const chain = ["day", "month", "year", "karma"];
    const pts = chain.map((k) => {
      const item = positions.find((p) => p[0] === k);
      return item ? posOf(item[2]) : null;
    }).filter(Boolean);
    if (pts.length) {
      ctx.strokeStyle = hexA(PCOLOR.day, 0.5);
      ctx.lineWidth = 1.4;
      ctx.lineJoin = "round";
      ctx.beginPath();
      ctx.moveTo(pts[0][0], pts[0][1]);
      for (let i = 1; i < pts.length; i++) ctx.lineTo(pts[i][0], pts[i][1]);
      if (centre) ctx.lineTo(cx, cy);          // цепочка замыкается на центре
      ctx.stroke();
      ctx.lineJoin = "miter";
    }

    // лучи от центра к остальным точкам — по одному на цифру
    if (centre) {
      const drawn = {};
      for (const key of PRAY_ORDER) {
        const p = ringPts.find((x) => x[0] === key);
        if (!p || drawn[p[2]]) continue;
        drawn[p[2]] = 1;
        const q = posOf(p[2]);
        ctx.strokeStyle = hexA(PCOLOR[p[0]] || "#94a3b8", 0.32);
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(cx, cy);
        ctx.lineTo(q[0], q[1]);
        ctx.stroke();
      }
    }

    // диск в центре — точка «Центр»
    const discR = R * 0.30;
    ctx.beginPath();
    ctx.arc(cx, cy, discR, 0, TAU);
    ctx.fillStyle = "rgba(8,16,30,0.94)";
    ctx.fill();
    ctx.strokeStyle = "rgba(56,189,248,0.5)";
    ctx.lineWidth = 1.2;
    ctx.stroke();
    if (centre) {
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.font = `${fLab.toFixed(1)}px ${FONT}`;
      ctx.fillStyle = "rgba(148,163,184,0.85)";
      ctx.fillText("ЦЕНТР", cx, cy - discR * 0.62);
      ctx.font = `bold ${(discR * 0.92).toFixed(1)}px ${FONT}`;
      ctx.fillStyle = "#e0f2fe";
      ctx.fillText(String(centre[2]), cx, cy + discR * 0.02);
      const arc = (S.scene.arcana || [])[centre[2] - 1];
      ctx.font = `${fLab.toFixed(1)}px ${FONT}`;
      ctx.fillStyle = "rgba(186,230,253,0.9)";
      ctx.fillText(arc ? arc.name : "", cx, cy + discR * 0.66);
    }

    // Выбранного аркана на колесе нет: список его точек показываем в
    // строке HUD (она одной высоты при любом выборе) и целиком — в
    // карточке справа. Подпись на canvas неизбежно лезла либо в чипы
    // профиля, либо в легенду, либо за край.
  }

  // ------------------------------------------------------------- hud

  function renderHud() {
    const el = $("#spaceHud");
    if (!el || !S.scene) return;
    S.mgeo = null;   // размер строк HUD мог измениться — пересчитать колесо
    const sc = S.scene;
    const p = sc.profile;
    const dateStr = p.time ? `${fmtDate(p.date)}, ${p.time}` : fmtDate(p.date);
    const place = `${p.place} · ${Math.abs(p.lat).toFixed(2)}°${p.lat >= 0 ? "N" : "S"} `
      + `${Math.abs(p.lon).toFixed(2)}°${p.lon >= 0 ? "E" : "W"}`;

    const top = `<span class="spaceChip">${esc(p.name)}</span>`
      + `<span class="spaceChip">${dateStr}</span>`
      + `<span class="spaceChip">${esc(place)}</span>`
      + `<span class="spaceChip">22 аркана</span>`;

    // Колесо статичное — подсказок про вращение тут нет, вместо них легенда
    // линий: что соединено и каким цветом. Цвета берутся из PCOLOR — того же
    // объекта, которым красятся лучи, поэтому легенда не может разойтись с
    // картинкой.
    const leg = [
      ["day", "цепочка: база → карма → центр"],
      ["comfort", "комфорт"],
      ["career", "занятость"],
      ["money", "деньги"],
      ["talent0", "таланты"],
      ["father_male", "род по отцу"],
      ["mother_male", "род по матери"],
    ].map(([k, label]) =>
      `<span><i style="background:${PCOLOR[k]}"></i>${label}</span>`
    ).join("");
    // Строка выбора держится одной линией (nowrap + ellipsis в CSS),
    // чтобы высота HUD не менялась от клика и колесо не «прыгало».
    const sel = S.matrixSel && (sc.arcana || [])[S.matrixSel - 1];
    const selPts = sel
      ? matrixPositions().filter((p) => p[2] === S.matrixSel).map((p) => p[1])
      : [];
    const selText = sel
      ? `${sel.value} · ${sel.name}${selPts.length ? " — " + selPts.join(" · ") : ""}`
      : "клик по сектору или строке — значение аркана";
    el.innerHTML = `<div class="spaceHudTop">${top}</div>
      <div class="spaceHudBottom">
        <span class="spaceHint spSelHint${sel ? " on" : ""}">${esc(selText)}</span>
        <span class="spLegend">${leg}</span>
      </div>`;
  }


  // ------------------------------------------------------------ info

  function renderInfo() {
    const box = $("#spaceInfo");
    if (!box || !S.scene) return;
    const sc = S.scene;

    // ------------------------------ матрица судьбы
    const positions = matrixPositions();
    const steps = sc.matrix_steps || [];
    const points = sc.matrix_points || {};
    const selArc = S.matrixSel && (sc.arcana || [])[S.matrixSel - 1];

    // Список позиций: сгруппирован, у каждой — аркан и короткое значение.
    const GROUPS = [
      ["База", ["day", "month", "year"]],
      ["Ядро", ["center", "karma"]],
      ["Сферы", ["comfort", "career", "money"]],
      ["Таланты", ["talent0", "talent1"]],
      ["Род", ["father_male", "father_female", "mother_male", "mother_female"]],
    ];
    const byKey = {};
    positions.forEach((p) => { byKey[p[0]] = p; });

    const listHtml = GROUPS.map(([cap, keys]) => {
      const rows = keys.map((k) => byKey[k]).filter(Boolean).map((p) => {
        const arc = (sc.arcana || [])[p[2] - 1] || { name: "" };
        return `<div class="spMatrixRow${S.matrixSel === p[2] ? " on" : ""}" data-arc="${p[2]}"
                    title="${esc(arc.name)} — ${esc(arc.meaning)}">
          <span class="n">${p[2]}</span>
          <span class="lab">${esc(p[1])}</span>
          <span class="nm">${esc(arc.name)}</span>
        </div>`;
      }).join("");
      return rows ? `<div class="spMatrixGroup"><span class="spMatrixCap">${cap}</span>${rows}</div>` : "";
    }).join("");

    // Пошаговый расчёт: те же числа, что считает сервер.
    const stepsHtml = steps.map((s) => `
      <div class="mcRow">
        <div class="mcTop">
          <span class="mcLabel">${esc(s.label)}</span>
          <span class="mcNum">${s.value}</span>
          <span class="mcArc">${esc(s.arcana.name)}</span>
        </div>
        <div class="mcExpr">${esc(s.expression)}</div>
        ${s.fold && s.fold.indexOf("→") >= 0
          ? `<div class="mcFold">свёртка: ${esc(s.fold)}</div>` : ""}
      </div>`).join("");

    // Полный справочник арканов — под спойлером.
    const allArcana = (sc.arcana || []).map((a) => `
      <div class="arcCard${S.matrixSel === a.value ? " on" : ""}" data-arc="${a.value}">
        <span class="arcNum">${a.value}</span>
        <span class="arcName">${esc(a.name)}</span>
        <span class="arcText">${esc(stripName(a))}</span>
      </div>`).join("");

    // Одна цифра может стоять в нескольких точках — показываем их все
    // и объяснение каждой точки матрицы.
    const selNum = S.matrixSel;
    const selPoints = selNum ? positions.filter((p) => p[2] === selNum) : [];
    const whereHtml = selPoints.map((p) => {
      const k = p[0];
      const group = k.indexOf("talent") === 0 ? "talents"
        : (k.indexOf("father") >= 0 || k.indexOf("mother") >= 0) ? "ancestral" : k;
      const note = points[k] || points[group] || "";
      const cut = note.indexOf(" — ");
      // Если названия точки в тексте нет — показываем описание целиком.
      let body = note;
      if (cut > 0) {
        const head = note.slice(0, cut);
        const norm = (x) => String(x).toLowerCase().replace(/[^a-zа-яё]/g, "").slice(0, 4);
        body = norm(head) === norm(p[1])
          ? note.slice(cut + 3)
          : `<b>${esc(head)}</b> — ${esc(note.slice(cut + 3))}`;
      }
      return note ? `<div class="arcWhere"><span>${esc(p[1])}</span>${body}</div>` : "";
    }).join("");

    // «Про работу» — данные той же таблицы 22 арканов, но прямо в карточке:
    // сильные стороны, направления и примеры профессий. Для всех арканов
    // одинаково, ссылки на другую страницу нет: человек не уходит из
    // приложения. Источник — core.traits (ARCANA_DIRECTIONS/PROFESSIONS),
    // проверку сверяет tools/check_arcana_link.py.
    const careerPt = positions.find((p) => p[0] === "career");
    const careerNum = careerPt ? careerPt[2] : null;
    const workRow = (cap, val, strong) => (val && val.length
      ? `<div class="arcWorkRow"><span>${cap}</span>`
        + `${strong ? `<b>${val.map(esc).join(", ")}</b>` : val.map(esc).join(" · ")}`
        + `</div>`
      : "");
    const workHtml = (selArc && (selArc.strengths || []).length)
      ? `<div class="arcWork">
           <div class="arcWorkH">Про работу</div>
           ${workRow("Сильные стороны", selArc.strengths, true)}
           ${workRow("Направления", selArc.directions, false)}
           ${workRow("Примеры профессий", selArc.professions, false)}
           ${careerNum === selArc.value
             ? `<div class="arcWorkNote">Это твой аркан занятости — точка «Занятость» в списке слева.</div>`
             : ""}
         </div>`
      : "";

    box.className = "spaceInfoGrid spaceInfoMatrix";
    box.innerHTML = `
      <div class="spaceInfoCard">
        <h4><span class="dotc" style="background:#38bdf8"></span>Точки матрицы</h4>
        <div class="spMatrixList">${listHtml}</div>
        <div class="spSub" style="margin-top:8px">Нажми на строку или сектор — покажу аркан.</div>
      </div>

      <div class="spaceInfoCard" id="spaceArcCard">
        ${selArc ? `
        <div class="arcHead">
          <span class="arcBig">${selArc.value}</span>
          <div>
            <div class="arcBigName">${esc(selArc.name)}</div>
            <div class="arcKeys">${esc(selArc.meaning)}</div>
          </div>
        </div>
        <div class="arcFull">${esc(stripName(selArc))}</div>
        ${whereHtml || (selPoints.length
          ? `<div class="arcAt">стоит в точках: ${selPoints.map((p) => esc(p[1])).join(" · ")}</div>` : "")}
        ${workHtml}` : `
        <h4><span class="dotc" style="background:#a78bfa"></span>Выберите аркан</h4>
        <div class="spSub">Кликни по сектору колеса или по строке слева — здесь появится
          значение аркана и что он значит именно в этой точке матрицы.</div>`}
      </div>

      <div class="spaceInfoCard">
        <h4><span class="dotc" style="background:#34d399"></span>Как считается</h4>
        <div class="mcIntro">Два правила — и вся матрица считается сама:</div>
        <ol class="mcRules">
          <li>Каждое число даты <b>сворачиваем до 1–22</b>: если больше 22 — складываем
            его цифры, и так до конца. Например, 1989 → 1+9+8+9 = 27 → 2+7 = <b>9</b>.</li>
          <li>Каждая следующая точка — <b>сумма уже готовых</b> предыдущих,
            тоже со свёрткой. Карма = день + месяц + год, Центр = всё вместе + карма, и т.д.</li>
        </ol>
        <details class="mcDetails" data-k="steps"${S.mcOpen.steps ? " open" : ""}>
          <summary>Пошагово на твоих числах</summary>
          <div class="mcList">${stepsHtml}</div>
        </details>
        <div class="mcRule">Почему ровно 22: в матрице судьбы 22 старших аркана. Число
          вроде 23 сворачивается цифрами (23 → 2+3 = 5), а не «вычитанием 22» — иначе у
          рождённых 23-го, 24-го и дальше не было бы своей карты.</div>
      </div>

      <div class="spaceInfoCard spArcanaCol">
        <h4><span class="dotc" style="background:#a78bfa"></span>Все 22 аркана</h4>
        <div class="spSub">Справочник стоит отдельной колонкой справа — рядом с
          картой, чтобы значение аркана было под глазами, пока вы водите глазами
          по колесу. Клик по карточке подсветит этот аркан и покажет его точки.</div>
        <div class="arcGrid">${allArcana}</div>
      </div>`;

    // Панель перерисовывается целиком при каждом клике по сектору, поэтому
    // состояние спойлеров держим в S.mcOpen: без этого «Пошагово» раскрывалось
    // бы само собой каждый раз, когда пользователь просто выбрал точку.
    box.querySelectorAll("details.mcDetails").forEach((d) => {
      d.addEventListener("toggle", () => {
        S.mcOpen[d.dataset.k] = d.open;
      });
    });
  }

  // ----------------------------------------------------------- tools
  //
  // Панель над колесом. Слоёв и зума здесь больше нет: колесо одно, оно
  // статичное, и показывать переключатели того, чего на экране нет, — значит
  // врать про картинку. Осталось сбросить выбор и открыть справку.

  function renderTools() {
    const el = $("#spaceTools");
    if (!el) return;
    el.innerHTML = `<div class="tpGroup tpActions">
        <button type="button" class="ghost" id="spaceReset">сброс выбора</button>
        <button type="button" class="ghost" id="spaceHelpBtn">💫 Как это читать</button></div>`;

    const reset = $("#spaceReset");
    if (reset) {
      reset.onclick = () => {
        S.matrixSel = null;
        renderInfo();
        S.dirty = true;
      };
    }
    const helpBtn = $("#spaceHelpBtn");
    if (helpBtn) helpBtn.onclick = showHelp;
  }

  // ---------------------------------------------------------- events

  function canvasPoint(ev) {
    const r = S.canvas.getBoundingClientRect();
    return [ev.clientX - r.left, ev.clientY - r.top];
  }

  function onDown(ev) {
    if (!S.scene) return;
    S.drag = { x: ev.clientX, y: ev.clientY, moved: false };
    S.canvas.setPointerCapture?.(ev.pointerId);
  }

  function onMove(ev) {
    if (!S.drag || !S.scene) return;
    // Колесо не вращается: движение нужно только чтобы отличить клик от
    // промаха — человек мог зажать кнопку и съехать с сектора.
    if (Math.abs(ev.clientX - S.drag.x) + Math.abs(ev.clientY - S.drag.y) > 2) {
      S.drag.moved = true;
    }
    S.drag.x = ev.clientX;
    S.drag.y = ev.clientY;
  }

  function onUp(ev) {
    if (!S.drag) return;
    const wasClick = !S.drag.moved;
    S.drag = null;
    if (!wasClick) return;
    const [x, y] = canvasPoint(ev);
    pickArcana(x, y);
  }


  function pickArcana(mx, my) {
    // Те же координаты, что и при отрисовке, иначе клик «мажет» по сектору.
    const g = matrixGeom(S.w, S.h);
    const dx = mx - g.cx;
    const dy = my - g.cy;
    const r = Math.hypot(dx, dy);
    const R = g.R;
    if (r > R) {
      S.matrixSel = null;
    } else if (r < R * 0.58) {
      // Клик по середине — это точка «Центр» (самая важная).
      const centre = matrixPositions().find((p) => p[0] === "center");
      S.matrixSel = centre ? centre[2] : null;
    } else {
      let a = Math.atan2(dy, dx) + Math.PI / 2;
      if (a < 0) a += TAU;
      const idx = Math.floor(a / (TAU / 22)) % 22;
      S.matrixSel = idx + 1;
    }
    renderInfo();
    S.dirty = true;
  }

  // ------------------------------------------------------------ loop

  // The wheel is static: nothing in it ticks, pulses or orbits. So the loop
  // redraws only when something really changed — a selection, a resize, a new
  // profile. Redrawing a still picture sixty times a second just warms the
  // laptop, and the old code did exactly that.
  function frame() {
    S.raf = requestAnimationFrame(frame);
    if (!S.open || !S.scene || !S.dirty) return;
    S.dirty = false;
    S.draws = (S.draws || 0) + 1;   // the harness asserts this stays put
    drawMatrix();
  }


  function startLoop() {
    if (S.raf) return;
    S.raf = requestAnimationFrame(frame);
  }

  function stopLoop() {
    if (S.raf) cancelAnimationFrame(S.raf);
    S.raf = 0;
  }

  // ------------------------------------------------------------- api

  // Гость без анкеты: вместо голого «нет профиля» объясняем, что нужно,
  // и ведём к форме — иначе вкладка выглядит сломанной.
  function renderNoProfile() {
    const hud = $("#spaceHud");
    if (hud) hud.innerHTML = "";
    const stage = $("#spaceStage");
    if (stage) stage.style.display = "none";
    const box = $("#spaceInfo");
    if (!box) return;
    box.className = "spaceInfoGrid";
    box.innerHTML = `
      <div class="spaceInfoCard">
        <h4><span class="dotc" style="background:#a78bfa"></span>Матрица по дате рождения</h4>
        <div class="spSub">Колесо из 22 арканов строится по дате, времени и месту
          рождения. Введите их — и здесь появится ваша матрица.</div>
        <button type="button" class="primary" id="matrixAskBtn"
                style="margin-top:12px">Ввести дату рождения</button>
      </div>`;
    const btn = $("#matrixAskBtn");
    if (btn) btn.onclick = () => {
      const tab = document.querySelector('.tab[data-view="profile"]');
      if (tab) tab.click();
      const pane = document.getElementById("formPane");
      if (pane) setTimeout(() => pane.scrollIntoView({ behavior: "smooth", block: "start" }), 80);
    };
  }

  async function open() {
    const pid = localStorage.getItem("careerlab.profile");
    if (!pid) {
      // Гость без анкеты: колесо строить не из чего. Вместо голого «нет
      // профиля» объясняем, что нужно, и ведём к форме — иначе вкладка
      // выглядит сломанной и человек уходит ни с чем.
      status("нужна дата рождения", "warn");
      renderNoProfile();
      return;
    }
    const stage = $("#spaceStage");
    if (stage) stage.style.display = "";
    S.canvas = $("#spaceCanvas");
    if (!S.canvas) return;
    S.ctx = S.canvas.getContext("2d");
    S.open = true;

    const note = $("#spaceNote");
    if (note) note.textContent = NOTE;

    // deeplink: ?show=matrix&spaceArc=13 — портрет и проверки открывают колесо
    // сразу с выбранным арканом.
    const qArc = Number(new URLSearchParams(location.search).get("spaceArc"));

    if (S.profileId !== pid || !S.scene) {
      S.profileId = pid;
      await load();
    } else {
      renderInfo();
      renderHud();
    }
    if (qArc >= 1 && qArc <= 22) {
      S.matrixSel = qArc;
      renderInfo();
    }
    resize();
    renderTools();
    renderHud();
    startLoop();
    S.dirty = true;
  }


  function close() {
    S.open = false;
    stopLoop();
  }

  function onProfile() {
    S.profileId = null;
    S.scene = null;
    if (S.open) open();
  }

  function bind() {
    const c = $("#spaceCanvas");
    if (c) {
      c.addEventListener("pointerdown", onDown);
      c.addEventListener("pointermove", onMove);
      c.addEventListener("pointerup", onUp);
      c.addEventListener("pointercancel", () => { S.drag = null; });
    }
    const info = $("#spaceInfo");
    if (info) {
      info.addEventListener("click", (e) => {
        const arc = e.target.closest("[data-arc]");
        if (arc) {
          const fromGrid = !!arc.closest(".arcGrid");
          S.matrixSel = Number(arc.dataset.arc);
          renderInfo();
          S.dirty = true;
          // Выбор из списка внизу — карточка аркана сверху, покажем её.
          if (fromGrid) {
            const card = $("#spaceArcCard");
            if (card) card.scrollIntoView({ behavior: "smooth", block: "center" });
          }
        }
      });
    }

    window.addEventListener("resize", () => {
      if (S.open) resize();
    });
    const helpBtn = $("#spaceHelpBtn");
    if (helpBtn) helpBtn.addEventListener("click", showHelp);
    const helpClose = $("#spaceHelpClose");
    if (helpClose) helpClose.addEventListener("click", () => {
      const el = $("#spaceHelp");
      if (el) el.classList.add("hidden");
    });
    const helpDone = $("#spaceHelpDone");
    if (helpDone) helpDone.addEventListener("click", () => {
      const el = $("#spaceHelp");
      if (el) el.classList.add("hidden");
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") {
        const el = $("#spaceHelp");
        if (el) el.classList.add("hidden");
      }
    });
    // Клик по затемнению вне карточки тоже закрывает справку.
    const helpEl = $("#spaceHelp");
    if (helpEl) {
      helpEl.addEventListener("click", (e) => {
        if (e.target === helpEl) helpEl.classList.add("hidden");
      });
    }
  }

  bind();

  window.Matrix = {

    open, close, onProfile,
    // exposed for the automated checks and for debugging
    state: S,
    draw: () => { if (S.scene && S.ctx) drawMatrix(); },

    // A compact snapshot for tools/check.py: the wheel lives inside one
    // canvas, so the harness cannot read any of it from the DOM.
    debug: () => {
      const sc = S.scene;
      const raw = (sc && sc.matrix && sc.matrix.raw) || {};
      const g = matrixGeom(S.w, S.h);
      // Centres of the 22 sectors in screen coordinates, on the radius where
      // the arcana number is drawn, so a test can aim the mouse at a sector.
      const sectors = [];
      for (let n = 1; n <= 22; n++) {
        const a = -Math.PI / 2 + (n - 0.5) * TAU / 22;
        sectors.push({
          arc: n,
          x: Math.round((g.cx + Math.cos(a) * g.R * 0.72) * 10) / 10,
          y: Math.round((g.cy + Math.sin(a) * g.R * 0.72) * 10) / 10,
        });
      }
      // Which arcana the wheel actually lights up, read from the same
      // positions() the drawing uses — so a test can compare it against the
      // numbers the server computed.
      const active = [...new Set(matrixPositions().map((p) => p[2]))]
        .filter((n) => Number.isInteger(n) && n >= 1 && n <= 22)
        .sort((a, b) => a - b);
      return {
        ready: !!sc,
        arcana: sc ? (sc.arcana || []).length : 0,
        points: Object.keys(raw).length,
        selected: S.matrixSel,
        steps: sc ? (sc.matrix_steps || []).length : 0,
        draws: S.draws || 0,
        active,
        sectors,
      };
    },
  };
})();
