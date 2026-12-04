// Career Lab — Space tab.
// Real star catalogue (d3-celestial / HYG, MIT), JPL Keplerian planets,
// Meeus moon, birth chart and the matrix of destiny. Everything is drawn
// on a 2D canvas with a small hand-written 3D projection: no libraries.
(function () {
  "use strict";

  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const esc = (s) => String(s ?? "").replace(/[&<>"]/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

  const D2R = Math.PI / 180;
  const R2D = 180 / Math.PI;
  const TAU = Math.PI * 2;

  const MONTHS = ["января", "февраля", "марта", "апреля", "мая", "июня",
    "июля", "августа", "сентября", "октября", "ноября", "декабря"];

  const STAR_COLORS = ["#a9c7ff", "#d6e6ff", "#fff7e8", "#ffe3b8", "#ffb98a"];

  // Полный словарь румбов: подпись на горизонте и текст подсказки должны
  // называть направление одинаково.
  const AZ_RU = {
    0: "Север", 45: "Северо-Восток", 90: "Восток", 135: "Юго-Восток",
    180: "Юг", 225: "Юго-Запад", 270: "Запад", 315: "Северо-Запад",
  };

  const MODE_NOTE = {
    scene: "Единая сцена: звёзды, эклиптика, планеты на своих местах, Земля и " +
      "Солнечная система. Колёсико мыши — масштаб: от неба над местом рождения " +
      "до орбит всей Солнечной системы. Панель вверху — переключайте слои.",
    matrix: "Матрица судьбы: 22 аркана по кругу. Подсвечены арканы вашего " +
      "профиля, линии связывают день, месяц, год, карму и центр. " +
      "Нажмите на сектор — покажу значение аркана.",
  };

  function clamp01(v) { return Math.max(0, Math.min(1, v)); }
  function clamp(v, lo, hi) { return Math.max(lo, Math.min(hi, v)); }
  // Hermite interpolation: the transition has zero slope at both ends, which is
  // why it is used for coastlines, ice caps and cloud edges instead of <.
  function smoothstep(a, b, v) {
    const t = clamp01((v - a) / (b - a || 1e-6));
    return t * t * (3 - 2 * t);
  }

  const S = {
    mode: "scene",
    profileId: null,
    scene: null,
    sky: null,
    land: null,
    meta: null,
    loading: null,
    canvas: null,
    ctx: null,
    w: 0,
    h: 0,
    dpr: 1,
    cam: { b: null, fov: 92, dist: 0.13 },   // dist = ZOOM_HOME
    show: { constellations: true, labels: true, starNames: false, mw: true,
      zodiac: true, horizon: true, directions: true, influence: true,
      geoRing: true, globe: true, orbits: false, planets: false,
      belt: false, apex: false },
    selected: null,
    matrixSel: null,
    mcOpen: {},   // раскрытые детали в панели матрицы (сохраняются между кликами)
    dirty: true,
    raf: 0,
    open: false,
    nowMode: false,
    drag: null,
    picks: [],      // screen-space hit targets rebuilt on every frame
    infl: null,     // who shone at birth, recomputed when the scene reloads
    sprites: null, // cached glow canvases
    tex: {},       // cached planet surface canvases, keyed by body+size+phase
    glow: null,    // cached Milky Way band layer, rebuilt when the camera turns
    grain: null,   // cached sensor-noise overlay, rebuilt on resize
  };

  // ------------------------------------------------------------- utils

  function dot(a, b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; }

  function cross(a, b) {
    return [
      a[1] * b[2] - a[2] * b[1],
      a[2] * b[0] - a[0] * b[2],
      a[0] * b[1] - a[1] * b[0],
    ];
  }

  function norm(v) {
    const l = Math.hypot(v[0], v[1], v[2]) || 1;
    return [v[0] / l, v[1] / l, v[2] / l];
  }

  // Rodrigues rotation: rotate vector v around a unit axis by angle a
  function rotAxis(v, axis, a) {
    const c = Math.cos(a);
    const s = Math.sin(a);
    const k = dot(axis, v);
    const cx = cross(axis, v);
    return [
      v[0] * c + cx[0] * s + axis[0] * k * (1 - c),
      v[1] * c + cx[1] * s + axis[1] * k * (1 - c),
      v[2] * c + cx[2] * s + axis[2] * k * (1 - c),
    ];
  }

  // A trackball camera basis: three orthonormal vectors, rotated by dragging.
  // Unlike yaw/pitch it has no poles, so rotation never jumps or sticks.
  function basisToCam(b, dist, tgt) {
    const t = tgt || [0, 0, 0];
    return {
      eye: [t[0] + b.fwd[0] * dist, t[1] + b.fwd[1] * dist,
        t[2] + b.fwd[2] * dist],
      fwd: [-b.fwd[0], -b.fwd[1], -b.fwd[2]],
      right: b.right,
      up: b.up,
      dist,
    };
  }

  function orbitCam(b, dx, dy, k) {
    // Rotate the whole basis around its own up/right axes: no poles, so the
    // scene keeps following the cursor however far the user drags.
    const ay = -dx * k;
    const ap = -dy * k;
    const ax = b.up;
    const az = b.right;
    b.fwd = rotAxis(rotAxis(b.fwd, ax, ay), az, ap);
    b.right = rotAxis(rotAxis(b.right, ax, ay), az, ap);
    b.up = rotAxis(rotAxis(b.up, ax, ay), az, ap);
    // remove the accumulated numerical drift
    b.fwd = norm(b.fwd);
    b.right = norm(cross(b.up, b.fwd));
    b.up = cross(b.fwd, b.right);
  }

  function eqPoint(ra, dec) {
    const a = ra * D2R;
    const d = dec * D2R;
    const cd = Math.cos(d);
    return [cd * Math.cos(a), Math.sin(d), cd * Math.sin(a)];
  }

  function eclToEq(lon, lat) {
    const e = 23.4392911 * D2R;
    const l = lon * D2R;
    const b = (lat || 0) * D2R;
    const ra = Math.atan2(Math.sin(l) * Math.cos(e) - Math.tan(b) * Math.sin(e),
      Math.cos(l));
    const dec = Math.asin(Math.sin(b) * Math.cos(e)
      + Math.cos(b) * Math.sin(e) * Math.sin(l));
    return [((ra * R2D) % 360 + 360) % 360, dec * R2D];
  }

  function llPoint(lon, lat) {
    const a = lon * D2R;
    const b = lat * D2R;
    const cb = Math.cos(b);
    return [cb * Math.cos(a), Math.sin(b), cb * Math.sin(a)];
  }

  function fmtDate(iso) {
    const p = String(iso).split("-");
    if (p.length !== 3) return iso;
    return `${Number(p[2])} ${MONTHS[Number(p[1]) - 1]} ${p[0]}`;
  }

  function fmtLst(deg) {
    const total = ((deg % 360) + 360) % 360;
    const hh = Math.floor(total / 15);
    const mm = Math.floor((total / 15 - hh) * 60);
    return `${String(hh).padStart(2, "0")}:${String(mm).padStart(2, "0")}`;
  }

  function status(text, kind) {
    const el = $("#spaceStatus");
    if (!el) return;
    el.textContent = text;
    el.className = "tag" + (kind ? " " + kind : "");
  }

  // --------------------------------------------------------- projection

  function basisFor(yaw, pitch) {
    const cp = Math.cos(pitch);
    const sp = Math.sin(pitch);
    const fwd = [cp * Math.cos(yaw), sp, cp * Math.sin(yaw)];
    const right = norm(cross([0, 1, 0], fwd));
    const up = cross(fwd, right);
    return { fwd, right, up };
  }

  function projSphere(p, b, f, w, h) {
    const cz = dot(p, b.fwd);
    if (cz <= 0.06) return null;
    const cx = dot(p, b.right);
    const cy = dot(p, b.up);
    return [w / 2 + cx * f / cz, h / 2 - cy * f / cz, cz];
  }

  function proj3(p, cam, f, w, h) {
    const px = p[0] - cam.eye[0];
    const py = p[1] - cam.eye[1];
    const pz = p[2] - cam.eye[2];
    const cz = px * cam.fwd[0] + py * cam.fwd[1] + pz * cam.fwd[2];
    if (cz <= 0.02) return null;
    const cx = px * cam.right[0] + py * cam.right[1] + pz * cam.right[2];
    const cy = px * cam.up[0] + py * cam.up[1] + pz * cam.up[2];
    return [w / 2 + cx * f / cz, h / 2 - cy * f / cz, cz];
  }

  // ------------------------------------------------- unified scene space
  //
  // One physically consistent frame: the real star dome is the background of
  // the solar system, and Earth sits inside it. Camera orbits a target, so
  // the three old tabs became three viewpoints of the same space.
  //
  //   world unit = star dome radius (R_DOME)
  //   AU are compressed non-linearly so Mercury and Neptune fit on screen

  const R_DOME = 1.6;
  const AU_K = 0.182;      // Neptune (30 AU) -> ~0.75
  const R_EARTH = 0.03;
  const R_RING = 0.075;    // zodiac ring drawn around Earth

  function au2w(au) { return Math.pow(Math.max(au, 0.02), 0.42) * AU_K; }

  // Звёзды, эклиптика и горизонт — направления, а не точки. Настоящее небо
  // бесконечно далеко, поэтому оно не должно «плыть», когда камера летит
  // от Земли к Сатурну. proj3 для них дал бы параллакс в десятки градусов.
  function projSky(cam, dir, f, w, h) {
    const cz = dir[0] * cam.fwd[0] + dir[1] * cam.fwd[1] + dir[2] * cam.fwd[2];
    if (cz <= 0.04) return null;
    const cx = dir[0] * cam.right[0] + dir[1] * cam.right[1] + dir[2] * cam.right[2];
    const cy = dir[0] * cam.up[0] + dir[1] * cam.up[1] + dir[2] * cam.up[2];
    return [w / 2 + cx * f / cz, h / 2 - cy * f / cz];
  }

  // Направление на источник света в экранных координатах: все диски планет
  // должны быть освещены со стороны Солнца, а не из воображаемого угла.
  function lightDir(scr, x, y) {
    if (!scr) return null;
    return [scr[0] - x, scr[1] - y];
  }

  // Local horizon frame of the birthplace, in the same equatorial basis the
  // scene draws in. Verified against the server's alt/az to 0.01° for all
  // eleven bodies: north = pole projected on the horizon, east = zen × north.
  function horizonFrame(sc, efr) {
    const zen = efr(llPoint(sc.profile.lon, sc.profile.lat));
    const k = zen[1];                       // zen · [0,1,0]
    const n = norm([0 - zen[0] * k, 1 - zen[1] * k, 0 - zen[2] * k]);
    return { zen, n, e: cross(zen, n) };
  }

  // Text collision guard. Every label on screen reserves its box in a coarse
  // grid; a label that does not fit is dropped. Without this, wide zooms put
  // twenty constellation names on top of each other.
  const LGRID = 24;
  let lcells = new Set();

  function labelFits(x, y, w, h) {
    const x0 = Math.floor((x - w / 2) / LGRID), x1 = Math.floor((x + w / 2) / LGRID);
    const y0 = Math.floor((y - h / 2) / LGRID), y1 = Math.floor((y + h / 2) / LGRID);
    for (let i = x0; i <= x1; i++) {
      for (let j = y0; j <= y1; j++) {
        if (lcells.has(i + "," + j)) return false;
      }
    }
    for (let i = x0; i <= x1; i++) {
      for (let j = y0; j <= y1; j++) lcells.add(i + "," + j);
    }
    return true;
  }

  function claimLabel(x, y, w, h) {
    const x0 = Math.floor((x - w / 2) / LGRID), x1 = Math.floor((x + w / 2) / LGRID);
    const y0 = Math.floor((y - h / 2) / LGRID), y1 = Math.floor((y + h / 2) / LGRID);
    for (let i = x0; i <= x1; i++) {
      for (let j = y0; j <= y1; j++) lcells.add(i + "," + j);
    }
  }

  // The backend gives heliocentric positions in the ecliptic frame
  // (x to the vernal equinox, z to the ecliptic pole), while the star dome and
  // the globe live in the equatorial frame (y to the celestial north pole).
  // Tilt by the obliquity so the ecliptic, the zodiac and the orbits agree.
  function e2w(sc, p) {
    const e = (sc.obliquity || 23.4393) * D2R;
    const c = Math.cos(e);
    const s = Math.sin(e);
    return [p[0], p[1] * s + p[2] * c, p[1] * c - p[2] * s];
  }

  function earthPos(sc) {
    const e = sc.earth;
    const r = Math.hypot(e.x, e.y, e.z) || 1;
    const v = e2w(sc, [e.x / r, e.y / r, e.z / r]);
    const k = au2w(r);
    return [v[0] * k, v[1] * k, v[2] * k];
  }

  // ------------------------------------------------------- one unified scene
  //
  // Небо, Земля и Солнечная система были тремя вкладками — три картинки
  // одного и того же пространства, из-за чего человек не понимал, где он
  // находится. Теперь сцена одна, а «небо / Земля / система» — это три
  // уровня зума: расстояние камеры. Всё остальное включают галочки.
  //
  //   world unit = star dome radius (R_DOME); AU are compressed non-linearly
  //   so Mercury and Neptune fit on screen.

  const ZOOM_MIN = 0.055;   // у поверхности Земли
  const ZOOM_MAX = 2.4;     // вся Солнечная система в кадре
  const ZOOM_HOME = 0.13;   // купол неба над местом рождения

  // Именованные уровни зума — кнопки на панели инструментов.
  // Каждый уровень включает свой набор слоёв, чтобы пользователь не видел
  // пустой кадр при отдалении камеры.
  const ZOOM_LEVELS = [
    ["sky", "🌌 Небо", ZOOM_HOME,
      "звёзды и планеты над местом рождения",
      { constellations: true, labels: true, starNames: false, mw: true,
        zodiac: true, horizon: true, directions: true,
        geoRing: true, influence: true, globe: true,
        orbits: false, planets: false, belt: false, apex: false }],
    ["earth", "🌍 Земля", 0.062,
      "глобус: день, ночь, место рождения",
      // Из космоса звёзды никуда не деваются: без Млечного пути и звёздного
      // поля кадр на этом уровне был почти пустой чёрный экран с шариком.
      { constellations: false, labels: false, starNames: false,
        mw: true, zodiac: false, horizon: false, directions: false,
        geoRing: false, influence: false, globe: true,
        orbits: false, planets: false, belt: false, apex: false }],
    ["system", "☀️ Система", 1.55,
      "Солнечная система сверху, орбиты планет",
      { constellations: false, labels: false, starNames: false,
        mw: true, zodiac: true, horizon: false, directions: false,
        geoRing: false, influence: false, globe: true,
        orbits: true, planets: true, belt: true, apex: true }],
  ];

  // Угол обзора следует за зумом, как у реальной камеры: у Земли широко,
  // в системе — телеобъектив. Отдельной настройки fov нет намеренно:
  // две ручки «приближения» путают.
  function fovFor(dist) {
    const t = Math.log(Math.max(1e-6, dist) / ZOOM_MIN)
      / Math.log(ZOOM_MAX / ZOOM_MIN);
    return 92 - 34 * clamp01(t);
  }

  // Слои одной сцены. key — что рисуем, label — как подписано в панели,
  // group — секция панели, tip — что появится в подсказке наведения.
  const LAYERS = [
    ["constellations", "созвездия", "sky", "линии фигур между яркими звёздами"],
    ["labels", "имена созвездий", "sky", "русские названия фигур"],
    ["starNames", "имена звёзд", "sky", "Сирин, Алиот и другие"],
    ["mw", "Млечный путь", "sky", "наша галактика: полосы звёзд"],
    ["zodiac", "эклиптика и зодиак", "sky", "путь Солнца и 12 знаков"],
    ["horizon", "горизонт", "sky", "что было видно из вашего города"],
    ["directions", "стороны света", "sky", "С, В, Ю, З на горизонте"],
    ["geoRing", "натальная карта", "chart", "тела на жёлтом кольце вокруг Земли"],
    ["influence", "кто был над горизонтом", "chart", "подсветка тел и знаков"],
    ["globe", "Земля", "chart", "глобус с днём, ночью и местом рождения"],
    ["orbits", "орбиты планет", "system", "настоящие эллипсы Кеплера"],
    ["planets", "планеты и Солнце", "system", "где планеты были на самом деле"],
    ["belt", "пояс астероидов", "system", "2.1–3.3 а.е. между Марсом и Юпитером"],
    ["apex", "апекс", "system", "куда весь Солнечный путь летит"],
  ];

  const GROUP_CAP = { sky: "Небо", chart: "Карта рождения", system: "Солнечная система" };

  // Наборы галочек: одно нажатие перестраивает всю сцену.
  const PRESETS = [
    ["Обзор", { constellations: true, labels: true, starNames: false, mw: true,
      zodiac: true, horizon: true, directions: true, geoRing: true,
      influence: true, globe: true, orbits: false, planets: false,
      belt: false, apex: false }],
    ["Только звёзды", { constellations: true, labels: true, starNames: false,
      mw: true, zodiac: false, horizon: true, directions: true, geoRing: false,
      influence: false, globe: true, orbits: false, planets: false,
      belt: false, apex: false }],
    ["Карта рождения", { constellations: false, labels: false, starNames: false,
      mw: true, zodiac: true, horizon: true, directions: true, geoRing: true,
      influence: true, globe: true, orbits: false, planets: false,
      belt: false, apex: false }],
    ["Солнечная система", { constellations: false, labels: false, starNames: false,
      mw: true, zodiac: true, horizon: false, directions: false, geoRing: false,
      influence: false, globe: true, orbits: true, planets: true,
      belt: true, apex: true }],
    ["Всё", { constellations: true, labels: true, starNames: true, mw: true,
      zodiac: true, horizon: true, directions: true, geoRing: true,
      influence: true, globe: true, orbits: true, planets: true,
      belt: true, apex: true }],
  ];

  function layer(name) {
    return !!S.show[name];
  }

  // rotation that puts the birthplace zenith where it really is
  function earthFrame(sc) {
    const th = (sc.profile.lon - sc.lst) * D2R;
    const c = Math.cos(th);
    const s = Math.sin(th);
    return (p) => [p[0] * c + p[2] * s, p[1], -p[0] * s + p[2] * c];
  }

  // ------------------------------------------------------------- data

  async function ensureSky() {
    if (S.sky) return S.sky;
    if (!S.loading) {
      S.loading = fetch("data/sky.json").then((r) => r.json());
    }
    S.sky = await S.loading;
    return S.sky;
  }

  async function ensureLand() {
    if (S.land) return S.land;
    const r = await fetch("data/land.json");
    S.land = await r.json();
    return S.land;
  }

  async function ensureMeta() {
    if (S.meta) return S.meta;
    const r = await fetch("data/sky_meta.json");
    S.meta = await r.json();
    return S.meta;
  }

  async function fetchScene() {
    let url = `/api/profiles/${encodeURIComponent(S.profileId)}/space`;
    if (S.nowMode) {
      const d = new Date();
      const iso = d.toISOString();
      url += `?date=${iso.slice(0, 10)}&time=${iso.slice(11, 16)}&utc=0`;
    }
    const r = await fetch(url);
    const j = await r.json();
    if (!r.ok) throw new Error(j.error || r.statusText);
    return j;
  }

  async function load() {
    status("загрузка…", "warn");
    try {
      const [sky, land, meta, scene] = await Promise.all([
        ensureSky(), ensureLand(), ensureMeta(), fetchScene(),
      ]);
      S.sky = sky;
      S.land = land;
      S.meta = meta;
      S.scene = scene;
      S.sprites = {};
      S.selected = null;
      S.matrixSel = null;
      resetCam();
      renderInfo();
      status(S.nowMode ? "сейчас" : "готово", "ok");
    } catch (e) {
      status("ошибка", "bad");
      console.error(e);
      const info = $("#spaceInfo");
      if (info) info.innerHTML =
        `<div class="spaceInfoCard"><h4>Ошибка</h4><div class="spSub">${esc(e.message)}</div></div>`;
    }
  }

  function resetCam() {
    const sc = S.scene;
    if (!sc) return;
    if (S.mode === "scene") {
      // start looking at the zenith of the birthplace: RA = LST, Dec = lat
      S.cam.b = basisFor(sc.lst * D2R, sc.profile.lat * D2R);
      S.cam.dist = ZOOM_HOME;
      S.cam.fov = fovFor(S.cam.dist);
    }
    S.dirty = true;
  }

  // Zoom is the only navigation: the same space seen closer or further.
  function setZoom(dist, animate) {
    const to = Math.max(ZOOM_MIN, Math.min(ZOOM_MAX, dist));
    if (!animate) {
      S.cam.dist = to;
      S.cam.fov = fovFor(to);
      S.dirty = true;
      syncZoomUI();
      return;
    }
    // ease the camera instead of jumping: a jump hides the fact that
    // the sky, the Earth and the system are one and the same place
    const from = S.cam.dist;
    const t0 = performance.now();
    const dur = 620;
    const step = () => {
      const k = clamp01((performance.now() - t0) / dur);
      const e = k < 0.5 ? 2 * k * k : 1 - ((-2 * k + 2) ** 2) / 2;
      S.cam.dist = from * (to / from) ** e;
      S.cam.fov = fovFor(S.cam.dist);
      S.dirty = true;
      syncZoomUI();
      if (k < 1) requestAnimationFrame(step);
    };
    step();
  }

  // Кнопки уровня зума включают и слои своего уровня: иначе при отдалении
  // камеры в кадр попадает только звёздный купол, и пользователь думает,
  // что «Система» сломалась.
  function applyZoomLevel(key, animate) {
    const z = ZOOM_LEVELS.find((l) => l[0] === key);
    if (!z) return;
    if (z[4]) {
      for (const [k] of LAYERS) S.show[k] = !!z[4][k];
      renderLegend();
    }
    setZoom(z[2], animate === undefined ? true : animate);
    renderTools();
  }

  // Which named level the camera is closest to — used for the HUD chip and to
  // highlight the right button. Distances are compared on a log scale because
  // the zoom range spans 40×; linear comparison would always answer «system».
  function nearestZoom(dist) {
    const ld = Math.log(dist);
    let best = ZOOM_LEVELS[0];
    let bd = Infinity;
    for (const z of ZOOM_LEVELS) {
      const d = Math.abs(ld - Math.log(z[2]));
      if (d < bd) { bd = d; best = z; }
    }
    return best;
  }

  // The slider is linear while the zoom is exponential, so the two are mapped
  // through log. Otherwise the whole interesting range would live in the first
  // millimetre of the track.
  function zoomToSlider(dist) {
    const t = Math.log(Math.max(1e-6, dist) / ZOOM_MIN) / Math.log(ZOOM_MAX / ZOOM_MIN);
    return Math.round(clamp01(t) * 1000);
  }

  function sliderToZoom(v) {
    const t = clamp01(v / 1000);
    return ZOOM_MIN * (ZOOM_MAX / ZOOM_MIN) ** t;
  }

  // Keeps the toolbar in step with the camera. Called by every code path that
  // moves the camera, including the wheel, so the slider is never out of date.
  function syncZoomUI() {
    const root = $("#spaceTools");
    const range = $("#spaceZoom", root || document);
    if (range) {
      const v = String(zoomToSlider(S.cam.dist));
      if (range.value !== v) range.value = v;
    }
  }

  // -------------------------------------------------------------- legend
  // A small readable legend at the bottom-right of the canvas.
  // It must list what is actually on screen right now, so it is rebuilt
  // from the layer checkboxes, not from a fixed table.

  const LEGEND_STYLE = {
    constellations: "rgba(116,156,216,0.5)",
    labels: "rgba(150,180,222,0.6)",
    starNames: "#d2e4ff",
    mw: "rgba(146,170,225,0.5)",
    zodiac: "rgba(251,191,36,0.55)",
    horizon: "rgba(52,211,153,0.7)",
    directions: "#34d399",
    geoRing: "#fbbf24",
    influence: "rgba(253,224,71,0.45)",
    globe: "#60a5fa",
    orbits: "rgba(148,163,184,0.5)",
    planets: "#cbd5e1",
    belt: "rgba(148,163,184,0.4)",
    apex: "rgba(251,191,36,0.5)",
  };

  const LEGEND_TEXT = {
    constellations: "Созвездия", labels: "Имена созвездий", starNames: "Имена звёзд",
    mw: "Млечный путь", zodiac: "Эклиптика и зодиак", horizon: "Горизонт",
    directions: "Стороны света", geoRing: "Натальная карта",
    influence: "Кто был над горизонтом", globe: "Земля", orbits: "Орбиты",
    planets: "Планеты и Солнце", belt: "Пояс астероидов", apex: "Апекс",
  };

  function renderLegend() {
    let el = $("#spaceLegend");
    if (!el) {
      el = document.createElement("div");
      el.id = "spaceLegend";
      el.className = "spaceLegend";
      S.canvas.parentElement.appendChild(el);
    }
    // Легенда описывает слои сцены. В режиме матрицы своих слоёв нет,
    // и показ «Созвездия / Млечный путь» над колесом был просто неправдой.
    const items = S.mode === "matrix"
      ? []
      : LAYERS.filter(([k]) => layer(k)).map(([k]) => ({
        label: LEGEND_TEXT[k], color: LEGEND_STYLE[k],
      }));
    el.style.display = items.length ? "" : "none";
    el.innerHTML = items.map((i) =>
      `<span class="spLeg"><span class="spLegDot" style="background:${i.color}"></span>${i.label}</span>`
    ).join("");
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

  // ------------------------------------------------------- the one scene

  // Sensor grain. A long exposure is never perfectly smooth, and a
  // mathematically exact gradient is precisely what makes a frame look empty
  // rather than dark. Built once per canvas size.
  function skyGrain(w, h) {
    if (S.grain && S.grain.w === w && S.grain.h === h) return S.grain.cv;
    const gw = Math.round(w), gh = Math.round(h);
    const cv = document.createElement("canvas");
    cv.width = gw; cv.height = gh;
    const cx = cv.getContext("2d");
    const img = cx.createImageData(gw, gh);
    const px = img.data;
    for (let y = 0; y < gh; y++) {
      for (let x = 0; x < gw; x++) {
        const o = (y * gw + x) * 4;
        const n = hash2(x, y, 7) * 0.6 + hash2(x >> 1, y >> 1, 31) * 0.4;
        const v = Math.round(96 + n * 120);
        px[o] = v; px[o + 1] = v; px[o + 2] = v; px[o + 3] = 255;
      }
    }
    cx.putImageData(img, 0, 0);
    S.grain = { w, h, cv };
    return cv;
  }

  // The Milky Way as a real band of unresolved stars, not a scatter of dots.
  // Drawn into its own layer and cached: the blur that makes it soft costs
  // a lot, and the camera only changes in discrete steps while dragging.
  const GC_RA = 266.405, GC_DEC = -28.936;
  const GP_RA = 192.8595, GP_DEC = 27.1284;

  function skyGlow(cam, f, w, h) {
    const q = (v) => Math.round(v * 40) / 40;
    const key = w + "x" + h + "|" + f.toFixed(1) + "|" +
      q(cam.fwd[0]) + q(cam.fwd[1]) + q(cam.fwd[2]) + "|" +
      q(cam.up[0]) + q(cam.up[1]) + q(cam.up[2]);
    if (S.glow && S.glow.key === key) return S.glow.cv;

    // Half-resolution render: the band is very soft, so doubling the pixel
    // size costs nothing visually and cuts the blur cost by 4.
    const hw = Math.round(w / 2), hh = Math.round(h / 2);
    const hf = f / 2;
    const cv = (S.glow && S.glow.cv.width === hw && S.glow.cv.height === hh)
      ? S.glow.cv : document.createElement("canvas");
    cv.width = hw; cv.height = hh;
    const cx = cv.getContext("2d");
    cx.clearRect(0, 0, hw, hh);
    cx.lineCap = "round";
    cx.lineJoin = "round";

    // Galactic plane: great circle through the galactic centre.
    const gc = eqPoint(GC_RA, GC_DEC);
    const gp = eqPoint(GP_RA, GP_DEC);
    const gv = norm(cross(gp, gc));

    // Build a polyline: rotate gc about the pole by angle t, then lift by
    // galactic latitude bDeg toward the pole.
    const planePts = (bDeg, step) => {
      const b = bDeg * D2R;
      const pts = [];
      for (let i = 0; i <= 180; i++) {
        const t = (i / 180) * TAU;
        const p = rotAxis(gc, gp, t);
        const uu = norm([gp[0] - p[0] * dot(gp, p),
          gp[1] - p[1] * dot(gp, p),
          gp[2] - p[2] * dot(gp, p)]);
        const d = norm([p[0] * Math.cos(b) + uu[0] * Math.sin(b),
          p[1] * Math.cos(b) + uu[1] * Math.sin(b),
          p[2] * Math.cos(b) + uu[2] * Math.sin(b)]);
        const q = projSky(cam, d, hf, hw, hh);
        if (q && q[0] > -40 && q[0] < hw + 40 && q[1] > -40 && q[1] < hh + 40) pts.push(q);
      }
      return pts;
    };

    // Passes: wide halo → mid → core → warm bulge near the galactic centre.
    const passes = [
      { b: 0, step: 4, lw: hf * 0.34, color: "rgba(64,86,140,0.38)", blur: 30 },
      { b: 0, step: 2, lw: hf * 0.15, color: "rgba(118,140,198,0.40)", blur: 16 },
      { b: 0, step: 1, lw: hf * 0.055, color: "rgba(194,204,234,0.30)", blur: 8 },
    ];
    for (const p of passes) {
      const pts = planePts(p.b, p.step);
      if (pts.length < 2) continue;
      cx.save();
      cx.filter = "blur(" + p.blur + "px)";
      cx.strokeStyle = p.color;
      cx.lineWidth = p.lw;
      cx.beginPath();
      cx.moveTo(pts[0][0], pts[0][1]);
      for (let i = 1; i < pts.length; i++) cx.lineTo(pts[i][0], pts[i][1]);
      cx.stroke();
      cx.restore();
    }

    // Warm bulge near the galactic centre (Sagittarius) — the region where the
    // stellar density is highest and the colour is golden.
    {
      const pts = planePts(0, 1);
      const gcProj = projSky(cam, gc, hf, hw, hh);
      if (gcProj) {
        cx.save();
        cx.filter = "blur(12px)";
        cx.strokeStyle = "rgba(255,188,108,0.22)";
        cx.lineWidth = hf * 0.10;
        cx.beginPath();
        let started = false;
        for (const pt of pts) {
          const dx = pt[0] - gcProj[0], dy = pt[1] - gcProj[1];
          if (dx * dx + dy * dy < (hf * 0.5) * (hf * 0.5)) {
            if (!started) { cx.moveTo(pt[0], pt[1]); started = true; }
            else cx.lineTo(pt[0], pt[1]);
          } else { cx.stroke(); cx.beginPath(); started = false; }
        }
        if (started) cx.stroke();
        cx.restore();
      }
    }

    // The Great Rift: a dark dust lane offset toward the south galactic
    // hemisphere, carved out of the band.
    {
      const pts = planePts(-4, 1.5);
      if (pts.length > 2) {
        cx.save();
        cx.filter = "blur(6px)";
        cx.globalCompositeOperation = "destination-out";
        cx.strokeStyle = "rgba(0,0,0,0.65)";
        cx.lineWidth = hf * 0.045;
        cx.beginPath();
        cx.moveTo(pts[0][0], pts[0][1]);
        for (let i = 1; i < pts.length; i++) cx.lineTo(pts[i][0], pts[i][1]);
        cx.stroke();
        cx.restore();
      }
    }

    S.glow = { key, cv };
    return cv;
  }

  // ------------------------------------------------------- the one scene

  function drawScene() {
    const sc = S.scene;
    const ctx = S.ctx;
    const w = S.w;
    const h = S.h;
    const f = (h / 2) / Math.tan(S.cam.fov * D2R / 2);
    S.picks = [];
    lcells = new Set();

    const ep = earthPos(sc);
    const efr = earthFrame(sc);
    // Одна камера и одно пространство: вблизи смотрим на Землю, при
    // отдалении точка взгляда переезжает к Солнцу, чтобы система влезла
    // в кадр. Никаких переключений «режима» — только расстояние.
    const k = clamp01((S.cam.dist - 0.30) / 0.55);
    const ks = k * k * (3 - 2 * k);
    const tgt = [ep[0] * (1 - ks), ep[1] * (1 - ks), ep[2] * (1 - ks)];
    const cam = basisToCam(S.cam.b, S.cam.dist, tgt);
    const sunScr = proj3([0, 0, 0], cam, f, w, h);
    const infl = S.infl || (S.infl = computeInfluence(sc));
    const hf = horizonFrame(sc, efr);

    // background: deep space is not black. Away from any light source the sky
    // still carries the unresolved glow of the galaxy, and a pure #000 frame
    // reads as "nothing was drawn" rather than as night.
    const bg = ctx.createRadialGradient(w / 2, h * 0.42, 0, w / 2, h * 0.42,
      Math.max(w, h) * 0.85);
    bg.addColorStop(0, "#0a1226");
    bg.addColorStop(0.5, "#050a18");
    bg.addColorStop(1, "#02040c");
    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, w, h);
    // Multiply the gradient by grain: the sky becomes textured the way a real
    // exposure is, instead of a flat vector fill.
    ctx.save();
    ctx.globalCompositeOperation = "overlay";
    ctx.globalAlpha = 0.55;
    ctx.drawImage(skyGrain(w, h), 0, 0, w, h);
    ctx.restore();

    // ---- 1. real star field: directions at infinity, no parallax
    if (layer("mw")) {
      // The Milky Way as a real band of light. Cached per camera orientation;
      // the soft blur that makes it look like a band (not dots) is expensive.
      const glow = skyGlow(cam, f, w, h);
      ctx.save();
      ctx.globalCompositeOperation = "lighter";
      ctx.drawImage(glow, 0, 0, w, h);
      ctx.restore();
      // Core glow: the region around Sgr A* is brighter and warmer.
      const gc = projSky(cam, eqPoint(GC_RA, GC_DEC), f, w, h);
      if (gc) {
        const rg = ctx.createRadialGradient(gc[0], gc[1], 0, gc[0], gc[1], f * 0.18);
        rg.addColorStop(0, "rgba(255,196,128,0.08)");
        rg.addColorStop(0.6, "rgba(255,180,110,0.03)");
        rg.addColorStop(1, "rgba(255,160,90,0)");
        ctx.fillStyle = rg;
        ctx.beginPath();
        ctx.arc(gc[0], gc[1], f * 0.18, 0, TAU);
        ctx.fill();
      }
    }

    // stars: bright ones get diffraction spikes, faint ones are dots
    const st = S.sky.stars;
    const n = st.length / 4;
    const bright = [];
    ctx.fillStyle = "#d6e6ff";
    ctx.beginPath();
    for (let i = 0; i < n; i++) {
      const mag = st[i * 4 + 2];
      const q = projSky(cam, eqPoint(st[i * 4], st[i * 4 + 1]), f, w, h);
      if (!q || q[0] < -14 || q[0] > w + 14 || q[1] < -14 || q[1] > h + 14) continue;
      const r = Math.max(0.6, (6.6 - mag) * 0.62) * (70 / S.cam.fov) ** 0.35;
      if (mag < 3.2) { bright.push([q[0], q[1], mag, st[i * 4 + 3]]); continue; }
      if (r > 1.7) { ctx.moveTo(q[0] + r, q[1]); ctx.arc(q[0], q[1], r, 0, TAU); }
      else ctx.rect(q[0] - r / 2, q[1] - r / 2, r, r);
    }
    ctx.globalAlpha = 0.85;
    ctx.fill();
    ctx.globalAlpha = 1;
    for (const [x, y, mag, bv] of bright) {
      const col = STAR_COLORS[starColorIdx(bv)];
      drawStarBloom(ctx, x, y, mag, col);
    }

    if (layer("constellations")) {
      ctx.strokeStyle = "rgba(116,156,216,0.26)";
      ctx.lineWidth = 1;
      ctx.beginPath();
      for (const c of S.sky.constellations) {
        for (const line of c.lines) {
          let prev = null;
          for (const pt of line) {
            const q = projSky(cam, eqPoint(pt[0], pt[1]), f, w, h);
            if (q && prev) { ctx.moveTo(prev[0], prev[1]); ctx.lineTo(q[0], q[1]); }
            prev = q;
          }
        }
      }
      ctx.stroke();
    }

    if (layer("labels")) {
      ctx.font = "10px Inter, Segoe UI, system-ui, sans-serif";
      ctx.textAlign = "left";
      ctx.textBaseline = "middle";
      for (const c of S.sky.constellations) {
        // at wide angle a hundred names would be a solid grey sheet: minor
        // figures are drawn only once the view is narrowed onto them
        if (c.rank > 2 && S.cam.dist < 1.0) continue;
        const q = projSky(cam, eqPoint(c.label[0], c.label[1]), f, w, h);
        if (!q || q[0] < 0 || q[0] > w || q[1] < 0 || q[1] > h) continue;
        // a figure that hosted a body at birth is named in gold
        const hot = layer("influence") && infl.consts.has(c.id);
        if (!labelFits(q[0] + 26, q[1] - 3, 56, 11)) continue;
        ctx.fillStyle = hot ? "rgba(253,224,71,0.95)" : "rgba(150,180,222,0.6)";
        ctx.font = (hot ? "bold " : "") + "10px Inter, Segoe UI, system-ui, sans-serif";
        ctx.fillText(c.ru, q[0] + 4, q[1] - 3);
        S.picks.push({ x: q[0] + 4, y: q[1] - 3, r: 26, kind: "constellation", c });
      }
    }

    // named bright stars are clickable even without labels
    if (S.meta) {
      for (const sm of S.meta.stars) {
        const q = projSky(cam, eqPoint(sm.ra, sm.dec), f, w, h);
        if (!q) continue;
        S.picks.push({ x: q[0], y: q[1], r: 10, kind: "star", star: sm });
      }
    }

    // star names are a separate layer from the constellation figures
    if (layer("starNames") && S.meta) {
      ctx.font = "10px Inter, Segoe UI, system-ui, sans-serif";
      ctx.textAlign = "left";
      ctx.textBaseline = "bottom";
      for (const sm of S.meta.stars) {
        const q = projSky(cam, eqPoint(sm.ra, sm.dec), f, w, h);
        if (!q) continue;
        const hot = layer("influence") && infl.stars && infl.stars.has(sm.name);
        if (!labelFits(q[0] + 22, q[1] - 8, 48, 11)) continue;
        ctx.fillStyle = hot ? "rgba(253,224,71,0.96)" : "rgba(210,228,255,0.85)";
        ctx.fillText(sm.name, q[0] + 5, q[1] - 4);
        if (hot) {
          ctx.strokeStyle = "rgba(253,224,71,0.55)";
          ctx.lineWidth = 0.8;
          ctx.beginPath();
          ctx.arc(q[0], q[1], 5.5, 0, TAU);
          ctx.stroke();
        }
      }
    }

    // ---- 2. zodiac band: the signs are real sectors of the sky
    if (layer("zodiac")) {
      ctx.strokeStyle = "rgba(251,191,36,0.26)";
      ctx.lineWidth = 1;
      ctx.beginPath();
      let prev = null;
      for (let lon = 0; lon <= 360; lon += 2) {
        const eq = eclToEq(lon, 0);
        const q = projSky(cam, eqPoint(eq[0], eq[1]), f, w, h);
        if (q && prev) { ctx.moveTo(prev[0], prev[1]); ctx.lineTo(q[0], q[1]); }
        prev = q;
      }
      ctx.stroke();
      // clicking anywhere on the ecliptic line explains what that line is
      for (let lon = 0; lon < 360; lon += 30) {
        const eq = eclToEq(lon, 0);
        const q = projSky(cam, eqPoint(eq[0], eq[1]), f, w, h);
        if (q) S.picks.push({ x: q[0], y: q[1], r: 9, kind: "ecliptic" });
      }
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      for (const z of sc.zodiac) {
        const eq = eclToEq(z.start + 15, 0);
        const q = projSky(cam, eqPoint(eq[0], eq[1]), f, w, h);
        if (!q || q[0] < 12 || q[0] > w - 12 || q[1] < 12 || q[1] > h - 12) continue;
        // a sign that held a body at birth is drawn larger and in full colour
        const hot = layer("influence") && infl.signs.has(z.sign);
        ctx.font = (hot ? "bold " : "") + (hot ? "15px " : "12px ")
          + "Inter, Segoe UI, system-ui, sans-serif";
        ctx.fillStyle = hot ? z.color : hexA(z.color, 0.7);
        ctx.fillText(z.symbol, q[0], q[1]);
        claimLabel(q[0], q[1], 14, 14);
        S.picks.push({ x: q[0], y: q[1], r: 11, kind: "sign", sign: z });
      }
    }

    // ---- 2b. the local horizon of the birthplace. Everything above this
    // circle was really above the town at birth.
    if (layer("horizon")) {
      ctx.save();
      ctx.setLineDash([5, 4]);
      ctx.strokeStyle = "rgba(52,211,153,0.55)";
      ctx.lineWidth = 1.3;
      ctx.beginPath();
      let ph = null;
      for (let a = 0; a <= 360; a += 2) {
        const t = a * D2R;
        const q = projSky(cam, [
          hf.n[0] * Math.cos(t) + hf.e[0] * Math.sin(t),
          hf.n[1] * Math.cos(t) + hf.e[1] * Math.sin(t),
          hf.n[2] * Math.cos(t) + hf.e[2] * Math.sin(t),
        ], f, w, h);
        if (q && ph) { ctx.moveTo(ph[0], ph[1]); ctx.lineTo(q[0], q[1]); }
        ph = q;
      }
      ctx.stroke();
      ctx.restore();
      // clickable hits along the dashed circle
      for (let a = 0; a < 360; a += 20) {
        const t = a * D2R;
        const q = projSky(cam, [
          hf.n[0] * Math.cos(t) + hf.e[0] * Math.sin(t),
          hf.n[1] * Math.cos(t) + hf.e[1] * Math.sin(t),
          hf.n[2] * Math.cos(t) + hf.e[2] * Math.sin(t),
        ], f, w, h);
        if (q) S.picks.push({ x: q[0], y: q[1], r: 10, kind: "horizon" });
      }
      const qz = projSky(cam, hf.zen, f, w, h);
      if (qz) {
        ctx.font = "10px Inter, Segoe UI, system-ui, sans-serif";
        ctx.fillStyle = "rgba(110,231,183,0.9)";
        ctx.textAlign = "center";
        ctx.textBaseline = "alphabetic";
        ctx.fillText("зенит", qz[0], qz[1] - 7);
        S.picks.push({ x: qz[0], y: qz[1] - 12, r: 12, kind: "zenith" });
      }
    }

    // ---- 2c. the four cardinal points on that horizon. Without them the
    // circle is decoration; with them «Юго-Запад» becomes a place on screen.
    if (layer("directions")) {
      const CARD = [[0, "С"], [90, "В"], [180, "Ю"], [270, "З"]];
      const OBLI = [[45, "СВ"], [135, "ЮВ"], [225, "ЮЗ"], [315, "СЗ"]];
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      for (const [az, lab] of CARD) {
        const t = az * D2R;
        const d = [
          hf.n[0] * Math.cos(t) + hf.e[0] * Math.sin(t),
          hf.n[1] * Math.cos(t) + hf.e[1] * Math.sin(t),
          hf.n[2] * Math.cos(t) + hf.e[2] * Math.sin(t),
        ];
        const q = projSky(cam, d, f, w, h);
        if (!q || q[0] < 10 || q[0] > w - 10 || q[1] < 10 || q[1] > h - 10) continue;
        ctx.font = "bold 12px Inter, Segoe UI, system-ui, sans-serif";
        ctx.fillStyle = "rgba(110,231,183,0.95)";
        ctx.fillText(lab, q[0], q[1]);
        claimLabel(q[0], q[1], 14, 14);
        S.picks.push({ x: q[0], y: q[1], r: 12, kind: "direction", az, ru: AZ_RU[az] });
      }
      for (const [az, lab] of OBLI) {
        const t = az * D2R;
        const d = [
          hf.n[0] * Math.cos(t) + hf.e[0] * Math.sin(t),
          hf.n[1] * Math.cos(t) + hf.e[1] * Math.sin(t),
          hf.n[2] * Math.cos(t) + hf.e[2] * Math.sin(t),
        ];
        const q = projSky(cam, d, f, w, h);
        if (!q || q[0] < 10 || q[0] > w - 10 || q[1] < 10 || q[1] > h - 10) continue;
        ctx.font = "9px Inter, Segoe UI, system-ui, sans-serif";
        ctx.fillStyle = "rgba(52,211,153,0.5)";
        ctx.fillText(lab, q[0], q[1]);
        S.picks.push({ x: q[0], y: q[1], r: 10, kind: "direction", az, ru: AZ_RU[az] });
      }
    }

    // ---- 3. the Sun: where the whole system actually is
    if (layer("planets") && sunScr) {
      const sq = sunScr;
      // Corona scales with how close the camera is; a fixed sprite became a
      // yellow fog that swallowed the inner planets at mid zoom.
      const cs = S.cam.dist < 1.0 ? 40 : 64;
      const hcs = cs / 2;
      ctx.drawImage(getSprite("#fbbf24", cs), sq[0] - hcs, sq[1] - hcs);
      ctx.fillStyle = "#fff7d6";
      ctx.beginPath();
      ctx.arc(sq[0], sq[1], Math.min(4.5, cs / 10), 0, TAU);
      ctx.fill();
      ctx.font = "bold 11px Inter, Segoe UI, system-ui, sans-serif";
      ctx.fillStyle = "#fde68a";
      ctx.textAlign = "left";
      ctx.fillText("Солнце", sq[0] + 9, sq[1] - 4);
      S.picks.push({ x: sq[0], y: sq[1], r: 12, kind: "sun" });

      // The whole system drifts: the Sun moves at ~20 km/s relative to
      // nearby stars toward the apex in Sagittarius (RA 18h04m, Dec -29d48m).
      // The arrow is drawn to the real point on the dome, not decoratively.
      if (layer("apex")) {
        const aq = projSky(cam, eqPoint(271.1, -29.8), f, w, h);
        if (aq) {
          ctx.save();
          ctx.setLineDash([2, 3]);
          ctx.strokeStyle = "rgba(251,191,36,0.45)";
          ctx.lineWidth = 1.1;
          ctx.beginPath();
          ctx.moveTo(sq[0], sq[1]);
          ctx.lineTo(aq[0], aq[1]);
          ctx.stroke();
          ctx.restore();
          ctx.strokeStyle = "#fbbf24";
          ctx.lineWidth = 1.4;
          ctx.beginPath();
          ctx.arc(aq[0], aq[1], 6, 0, TAU);
          ctx.stroke();
          ctx.beginPath();
          ctx.moveTo(aq[0] - 6, aq[1]);
          ctx.lineTo(aq[0] + 6, aq[1]);
          ctx.moveTo(aq[0], aq[1] - 6);
          ctx.lineTo(aq[0], aq[1] + 6);
          ctx.stroke();
          ctx.font = "10px Inter, Segoe UI, system-ui, sans-serif";
          ctx.fillStyle = "#fde68a";
          ctx.textAlign = "center";
          ctx.fillText("апекс ⤴", aq[0], aq[1] - 10);
          S.picks.push({ x: aq[0], y: aq[1], r: 13, kind: "apex" });
        }
      }
    }

    // ---- 4. true Keplerian orbits (one scale factor per orbit = real ellipses)
    if (layer("orbits")) {
      for (const body of sc.solar) {
        const sf = au2w(body.a) / body.a;
        ctx.strokeStyle = hexA(body.color, 0.34);
        ctx.lineWidth = 1;
        ctx.beginPath();
        let pv = null;
        for (const pt of body.orbit) {
          const ev2 = e2w(sc, pt);
          const q = proj3([ev2[0] * sf, ev2[1] * sf, ev2[2] * sf], cam, f, w, h);
          if (q && pv) { ctx.moveTo(pv[0], pv[1]); ctx.lineTo(q[0], q[1]); }
          pv = q;
        }
        ctx.stroke();
      }
    }

    // asteroid belt — ecliptic plane, ~2.1–3.3 AU
    if (layer("belt")) {
      const abRng = [2.1, 3.3];
      ctx.fillStyle = "rgba(148,163,184,0.32)";
      for (let i = 0; i < 420; i++) {
        const rr = abRng[0] + ((i * 37) % 100) / 100 * (abRng[1] - abRng[0]);
        const aa = (i * 2.399963) % TAU;
        const bt = ((i % 7) - 3) * 0.35 * D2R; // ±1 deg spread
        const v = e2w(sc, [Math.cos(bt) * Math.cos(aa),
          Math.cos(bt) * Math.sin(aa), Math.sin(bt)]);
        const k = au2w(rr);
        const q = proj3([v[0] * k, v[1] * k, v[2] * k], cam, f, w, h);
        if (q) ctx.fillRect(q[0], q[1], 1.2, 1.2);
      }
      // one representative hit so clicking on the belt explains it
      const v = e2w(sc, [Math.cos(0.3), Math.sin(0.3), 0]);
      const k = au2w(2.7);
      const q = proj3([v[0] * k, v[1] * k, v[2] * k], cam, f, w, h);
      if (q) S.picks.push({ x: q[0], y: q[1], r: 18, kind: "belt" });
    }

    // ---- 5. planets where they really were, lit by the Sun
    if (layer("planets")) {
      const bodies = sc.solar.concat([sc.earth]);
      for (const body of bodies) {
        const rr = Math.hypot(body.x, body.y, body.z) || 1;
        const dir = e2w(sc, [body.x / rr, body.y / rr, body.z / rr]);
        const k = au2w(rr);
        const q = proj3([dir[0] * k, dir[1] * k, dir[2] * k], cam, f, w, h);
        if (!q) continue;
        const isSel = S.selected === body.key;
        // Apparent size grows as the camera closes in. A fixed pixel radius
        // kept Jupiter a five-pixel dot at every zoom level, so no surface
        // detail was ever visible however far you leaned in.
        const mag = 1 + 2.6 * clamp01((1.2 - S.cam.dist) / 0.8);
        const r = Math.min(26, (2.2 + body.size * 1.15) * mag);
        const hot = layer("influence") && infl.keys.has(body.key);
        if (hot) drawInfluenceRing(ctx, q[0], q[1], r);
        // A body inside Earth's orbit is a crescent, one outside is nearly
        // full: the phase follows from the real Sun-Earth-body geometry.
        drawPlanetBody(ctx, q[0], q[1], r, body.color, body.symbol || "",
          lightDir(sunScr, q[0], q[1]), helioPhase([body.x, body.y, body.z], ep),
          bodyRot(sc, body.symbol));
        if (isSel) {
          ctx.strokeStyle = "rgba(255,255,255,0.85)";
          ctx.lineWidth = 1.2;
          ctx.beginPath();
          ctx.arc(q[0], q[1], r + 7, 0, TAU);
          ctx.stroke();
        }
        ctx.font = isSel
          ? "bold 11.5px Inter, Segoe UI, system-ui, sans-serif"
          : "10.5px Inter, Segoe UI, system-ui, sans-serif";
        ctx.fillStyle = isSel ? "#fff" : "rgba(220,232,250,0.88)";
        ctx.textAlign = "left";
        ctx.textBaseline = "middle";
        ctx.fillText(body.ru, q[0] + r + 7, q[1]);
        S.picks.push({ x: q[0], y: q[1], r: r + 9, kind: "heli", body });
      }
    }

    // ---- 6. Earth: globe, land, day/night, birthplace. When the camera pulls
    // far away the planet is a dot, so the layer switch hides the detail work.
    if (layer("globe")) {
      drawGlobe(ctx, cam, f, w, h, ep, efr, sc, sunScr);
    }

    // ---- 7. birth chart: the ecliptic ring around Earth + who shone at birth
    if (layer("geoRing")) {
      drawGeocentric(ctx, cam, f, w, h, ep, sc);
    }
  }

  function drawGlobe(ctx, cam, f, w, h, ep, efr, sc, sunScr) {
    const c0 = proj3(ep, cam, f, w, h);
    if (!c0) return;
    const dx = cam.eye[0] - ep[0], dy = cam.eye[1] - ep[1], dz = cam.eye[2] - ep[2];
    const view = norm([dx, dy, dz]);
    const rScr = f * R_EARTH / Math.max(0.001, Math.hypot(dx, dy, dz));
    S.picks.push({ x: c0[0], y: c0[1], r: Math.max(8, rScr), kind: "earth" });

    // Which way the Sun is from here, on screen. The atmosphere and the ocean
    // both brighten toward it, so the planet reads as a lit sphere and not as
    // a flat sticker.
    let glx = -0.55, gly = -0.55;
    if (sunScr) {
      const lv = lightDir(sunScr, c0[0], c0[1]);
      const l = Math.hypot(lv[0], lv[1]);
      if (l > 0.001) { glx = lv[0] / l; gly = lv[1] / l; }
    }

    // soft atmosphere
    const ga = ctx.createRadialGradient(c0[0] + glx * rScr * 0.5,
      c0[1] + gly * rScr * 0.5, rScr * 0.7, c0[0], c0[1], rScr * 1.6);
    ga.addColorStop(0, "rgba(125,211,252,0.34)");
    ga.addColorStop(1, "rgba(96,165,250,0)");
    ctx.fillStyle = ga;
    ctx.beginPath();
    ctx.arc(c0[0], c0[1], rScr * 1.6, 0, TAU);
    ctx.fill();

    // ---- the planet, everything clipped to its disc ------------------------
    ctx.save();
    ctx.beginPath();
    ctx.arc(c0[0], c0[1], rScr, 0, TAU);
    ctx.clip();

    // Ocean, brightening toward the Sun. Water is the one surface that keeps
    // the sun's reflection visible, so the lit side is not uniformly blue.
    const oc = ctx.createRadialGradient(c0[0] + glx * rScr * 0.55,
      c0[1] + gly * rScr * 0.55, rScr * 0.04, c0[0], c0[1], rScr * 1.05);
    oc.addColorStop(0, "#2f80c6");
    oc.addColorStop(0.45, "#175a95");
    oc.addColorStop(0.8, "#0a2f5c");
    oc.addColorStop(1, "#04122b");
    ctx.fillStyle = oc;
    ctx.fillRect(c0[0] - rScr, c0[1] - rScr, rScr * 2, rScr * 2);

    const sunDir = eqPoint(sc.sun.ra, sc.sun.dec);
    const cs = dot(view, sunDir);

    if (cs > 0.1) {
      const sx = c0[0] + glx * rScr * 0.6, sy = c0[1] + gly * rScr * 0.6;
      const sg = ctx.createRadialGradient(sx, sy, 0, sx, sy, rScr * 0.6);
      sg.addColorStop(0, "rgba(214,238,255," + (0.1 + 0.24 * clamp01(cs)).toFixed(3) + ")");
      sg.addColorStop(1, "rgba(214,238,255,0)");
      ctx.fillStyle = sg;
      ctx.fillRect(c0[0] - rScr, c0[1] - rScr, rScr * 2, rScr * 2);
    }

    // Real coastlines: filled where there is land, stroked where the coast is.
    // Land colour runs from ice at the poles to desert in the tropics, which is
    // the actual banding seen from orbit.
    const day = new Path2D();
    const night = new Path2D();
    const land = new Path2D();
    const cities = [];
    for (const poly of S.land.polys) {
      let prevQ = null, prevL = null, prevVis = false;
      let run = [];
      let n = 0;
      const flush = () => {
        if (run.length > 2) {
          land.moveTo(run[0][0], run[0][1]);
          for (let i = 1; i < run.length; i++) land.lineTo(run[i][0], run[i][1]);
          land.closePath();
        }
        run = [];
      };
      for (const pt of poly) {
        const lp = efr(llPoint(pt[0], pt[1]));
        const vis = dot(lp, view) > 0.02;
        const wp = [ep[0] + lp[0] * R_EARTH, ep[1] + lp[1] * R_EARTH,
          ep[2] + lp[2] * R_EARTH];
        const q = vis ? proj3(wp, cam, f, w, h) : null;
        if (q) run.push(q); else if (prevVis) flush();
        // Cities go on land, on the night side only — that is what the Earth
        // actually looks like after dark from orbit.
        if (q && (n++ & 3) === 0 && dot(lp, sunDir) < -0.05) cities.push(q);
        if (q && prevQ && prevVis && prevL) {
          const mid = [(lp[0] + prevL[0]) / 2, (lp[1] + prevL[1]) / 2,
            (lp[2] + prevL[2]) / 2];
          const p = dot(mid, sunDir) > 0 ? day : night;
          p.moveTo(prevQ[0], prevQ[1]);
          p.lineTo(q[0], q[1]);
        }
        prevQ = q; prevL = lp; prevVis = vis;
      }
      flush();
    }
    if (rScr > 2) {
      const lg = ctx.createLinearGradient(c0[0], c0[1] - rScr, c0[0], c0[1] + rScr);
      lg.addColorStop(0, "#dfe9ef");
      lg.addColorStop(0.14, "#93a07a");
      lg.addColorStop(0.33, "#b09a63");
      lg.addColorStop(0.5, "#4e7040");
      lg.addColorStop(0.67, "#b09a63");
      lg.addColorStop(0.86, "#93a07a");
      lg.addColorStop(1, "#dfe9ef");
      ctx.fillStyle = lg;
      ctx.fill(land);
    }
    ctx.lineWidth = 1.1;
    ctx.strokeStyle = "rgba(148,199,246,0.6)";
    ctx.stroke(day);
    ctx.strokeStyle = "rgba(59,130,246,0.16)";
    ctx.stroke(night);

    // Clouds: a second, slower layer above the surface, generated from noise.
    if (rScr > 3) {
      ctx.save();
      ctx.globalAlpha = 0.82;
      ctx.drawImage(cloudTexture(bodyRot(sc, "♁") * 0.9),
        c0[0] - rScr * 1.004, c0[1] - rScr * 1.004, rScr * 2.008, rScr * 2.008);
      ctx.restore();
    }

    // The night side of the planet, from the same real geometry: the boundary
    // between day and night on the visible disc is a half-ellipse, exactly like
    // the phase of the Moon. Without it Earth always looks fully lit.
    const kEarth = clamp01((1 + cs) / 2);
    if (kEarth < 0.985 && rScr > 3) {
      const ax = dot(sunDir, cam.right);
      const ay = -dot(sunDir, cam.up);
      const ang = Math.hypot(ax, ay) > 1e-4 ? Math.atan2(ay, ax) : Math.atan2(gly, glx);
      const t = 1 - 2 * kEarth;
      ctx.save();
      ctx.translate(c0[0], c0[1]);
      ctx.rotate(ang);
      ctx.beginPath();
      ctx.arc(0, 0, rScr, 0, TAU);
      ctx.arc(0, 0, rScr, -Math.PI / 2, Math.PI / 2, false);
      ctx.ellipse(0, 0, Math.abs(t) * rScr, rScr, 0, Math.PI / 2, -Math.PI / 2, t > 0);
      ctx.closePath();
      ctx.restore();
      ctx.fillStyle = "rgba(2,5,14,0.72)";
      ctx.fill("evenodd");
      // Twilight band: the sky stays lit for a while after the Sun is gone.
      ctx.save();
      ctx.translate(c0[0], c0[1]);
      ctx.rotate(ang);
      ctx.beginPath();
      ctx.arc(0, 0, rScr, -Math.PI / 2, Math.PI / 2, false);
      ctx.ellipse(0, 0, Math.abs(t) * rScr, rScr, 0, Math.PI / 2, -Math.PI / 2, t > 0);
      ctx.closePath();
      ctx.beginPath();
      const t2 = t + (t > 0 ? 0.12 : -0.12);
      ctx.arc(0, 0, rScr, -Math.PI / 2, Math.PI / 2, false);
      ctx.ellipse(0, 0, Math.abs(t2) * rScr, rScr, 0, Math.PI / 2, -Math.PI / 2, t2 > 0);
      ctx.closePath();
      ctx.fillStyle = "rgba(56,86,150,0.22)";
      ctx.fill("evenodd");
      ctx.restore();
    }

    // City lights, drawn over the shadow so the night side glows.
    if (rScr > 4 && cities.length) {
      ctx.save();
      ctx.globalCompositeOperation = "lighter";
      const s = 99991;
      for (let i = 0; i < cities.length; i++) {
        const q = cities[i];
        // deterministic jitter so a cluster looks like a metro area, not a dot
        const w1 = Math.sin(i * 12.9898 + s) * 43758.5453;
        const w2 = Math.sin(i * 78.233 + s) * 12543.853;
        const jx = (w1 - Math.floor(w1) - 0.5) * rScr * 0.05;
        const jy = (w2 - Math.floor(w2) - 0.5) * rScr * 0.05;
        const rr = Math.max(1.1, rScr * (0.012 + 0.02 * Math.abs(Math.sin(i * 3.7))));
        const gg = ctx.createRadialGradient(q[0] + jx, q[1] + jy, 0, q[0] + jx, q[1] + jy, rr);
        gg.addColorStop(0, "rgba(255,226,158,0.75)");
        gg.addColorStop(0.4, "rgba(255,186,92,0.28)");
        gg.addColorStop(1, "rgba(255,150,50,0)");
        ctx.fillStyle = gg;
        ctx.beginPath();
        ctx.arc(q[0] + jx, q[1] + jy, rr, 0, TAU);
        ctx.fill();
      }
      ctx.restore();
    }

    // Limb darkening: the edge of a sphere is seen through more air and water.
    const limb = ctx.createRadialGradient(c0[0] + glx * rScr * 0.25,
      c0[1] + gly * rScr * 0.25, rScr * 0.5, c0[0], c0[1], rScr);
    limb.addColorStop(0, "rgba(0,0,0,0)");
    limb.addColorStop(0.72, "rgba(0,0,0,0.05)");
    limb.addColorStop(1, "rgba(4,12,30,0.5)");
    ctx.fillStyle = limb;
    ctx.fillRect(c0[0] - rScr, c0[1] - rScr, rScr * 2, rScr * 2);

    ctx.restore();

    // Atmosphere rim: the thin blue line at the edge, brightest where the air
    // is lit. This is what separates the planet from the black behind it.
    ctx.save();
    ctx.beginPath();
    ctx.arc(c0[0], c0[1], rScr + 1.5, 0, TAU);
    ctx.arc(c0[0], c0[1], Math.max(0, rScr - 2.5), 0, TAU);
    ctx.clip("evenodd");
    const rim = ctx.createLinearGradient(c0[0] - glx * rScr, c0[1] - gly * rScr,
      c0[0] + glx * rScr, c0[1] + gly * rScr);
    rim.addColorStop(0, "rgba(125,211,252,0.1)");
    rim.addColorStop(0.55, "rgba(147,197,253,0.45)");
    rim.addColorStop(1, "rgba(191,227,255,0.9)");
    ctx.fillStyle = rim;
    ctx.fillRect(c0[0] - rScr - 3, c0[1] - rScr - 3, rScr * 2 + 6, rScr * 2 + 6);
    ctx.restore();

    // birthplace glow
    const bp = efr(llPoint(sc.profile.lon, sc.profile.lat));
    if (dot(bp, view) > 0.02) {
      const q = proj3([ep[0] + bp[0] * R_EARTH, ep[1] + bp[1] * R_EARTH,
        ep[2] + bp[2] * R_EARTH], cam, f, w, h);
      if (q) {
        const t = (performance.now() % 2400) / 2400;
        const pulse = 0.72 + 0.28 * Math.sin(t * TAU);
        const rr = (11 + 5 * pulse) * Math.min(2.4, Math.max(0.5, rScr / 28));
        const gg = ctx.createRadialGradient(q[0], q[1], 0, q[0], q[1], rr);
        gg.addColorStop(0, "rgba(255,255,255,0.98)");
        gg.addColorStop(0.18, "rgba(253,230,138,0.92)");
        gg.addColorStop(0.55, "rgba(251,191,36,0.34)");
        gg.addColorStop(1, "rgba(251,191,36,0)");
        ctx.fillStyle = gg;
        ctx.beginPath();
        ctx.arc(q[0], q[1], rr, 0, TAU);
        ctx.fill();
        S.picks.push({ x: q[0], y: q[1], r: rr + 4, kind: "birthplace" });
        if (rScr > 12) {
          ctx.font = "bold 11px Inter, Segoe UI, system-ui, sans-serif";
          ctx.fillStyle = "#fef3c7";
          ctx.textAlign = "left";
          ctx.fillText("место рождения", q[0] + 11, q[1] + 4);
        }
      }
    }
  }

  function drawGeocentric(ctx, cam, f, w, h, ep, sc) {
    // zodiac ring centred on Earth: this is what the birth chart measures
    ctx.strokeStyle = "rgba(251,191,36,0.4)";
    ctx.lineWidth = 1;
    ctx.beginPath();
    let prev = null;
    for (let lon = 0; lon <= 360; lon += 3) {
      const eq = eclToEq(lon, 0);
      const p = eqPoint(eq[0], eq[1]);
      const q = proj3([ep[0] + p[0] * R_RING, ep[1] + p[1] * R_RING,
        ep[2] + p[2] * R_RING], cam, f, w, h);
      if (q && prev) { ctx.moveTo(prev[0], prev[1]); ctx.lineTo(q[0], q[1]); }
      prev = q;
    }
    ctx.stroke();

    const marks = [
      { body: sc.sun, key: "sun", ru: "Солнце", sym: "☉", color: "#fde68a", r: 5.0 },
      { body: sc.moon, key: "moon", ru: "Луна", sym: "☾", color: "#e2e8f0", r: 4.0 },
    ];
    for (const p of sc.planets) marks.push({ body: p, sym: p.symbol, color: p.color, r: 3.2 });

    // Earth's screen position: body names are pushed radially away from it so
    // they never sit on top of the globe
    const ec = proj3(ep, cam, f, w, h);
    const sunScr = proj3([0, 0, 0], cam, f, w, h);
    for (const m of marks) {
      const p = eqPoint(m.body.ra, m.body.dec);
      const q = proj3([ep[0] + p[0] * R_RING, ep[1] + p[1] * R_RING,
        ep[2] + p[2] * R_RING], cam, f, w, h);
      if (!q) continue;
      const hot = layer("influence") && S.infl && S.infl.keys.has(m.body.key);
      if (hot) drawInfluenceGlow(ctx, q[0], q[1], m.r + 2);
      // every mark on this ring is a body in our system, not a background star,
      // so it gets the planet treatment: solid disc, locator ring, symbol.
      // The backend already knows the true illuminated fraction of each body
      // for this date, and the Sun is on screen, so the phase is drawn the way
      // it really was in the sky: the Moon shows a half disc, Venus a crescent.
      const isSun = m.key === "sun";
      drawPlanetBody(ctx, q[0], q[1], m.r, m.color, m.sym,
        isSun ? null : lightDir(sunScr, q[0], q[1]),
        isSun ? undefined : m.body.illum, bodyRot(sc, m.sym));
      // a readable name: planets are the only labelled things in this view,
      // which is what tells them apart from the unnamed star field
      if (layer("labels") && ec) {
        let ox = q[0] - ec[0], oy = q[1] - ec[1];
        const l = Math.hypot(ox, oy) || 1;
        ox /= l; oy /= l;
        ctx.font = "10px Inter, Segoe UI, system-ui, sans-serif";
        ctx.fillStyle = hexA(m.color, 0.92);
        ctx.textAlign = ox >= 0 ? "left" : "right";
        ctx.textBaseline = "middle";
        ctx.fillText(m.ru || m.body.ru, q[0] + ox * (m.r + 7), q[1] + oy * (m.r + 7));
      }
      S.picks.push({
        x: q[0], y: q[1], r: m.r + 8, kind: "body",
        body: m.body, key: m.key || m.body.key, ru: m.ru || m.body.ru,
      });
    }

    // ASC / MC of the birth chart sit on the same ecliptic ring
    const ang = sc.angles || {};
    const corners = [
      ["ASC", ang.asc ? ang.asc.lon : null, "#34d399"],
      ["MC", ang.mc ? ang.mc.lon : null, "#a78bfa"],
    ];
    ctx.font = "bold 9.5px Inter, Segoe UI, system-ui, sans-serif";
    for (const [label, lon, color] of corners) {
      if (lon === undefined || lon === null) continue;
      const eq = eclToEq(lon, 0);
      const p = eqPoint(eq[0], eq[1]);
      const q = proj3([ep[0] + p[0] * R_RING * 1.06, ep[1] + p[1] * R_RING * 1.06,
        ep[2] + p[2] * R_RING * 1.06], cam, f, w, h);
      if (!q) continue;
      ctx.strokeStyle = color;
      ctx.lineWidth = 1.4;
      ctx.beginPath();
      ctx.moveTo(q[0] - 4, q[1]);
      ctx.lineTo(q[0] + 4, q[1]);
      ctx.moveTo(q[0], q[1] - 4);
      ctx.lineTo(q[0], q[1] + 4);
      ctx.stroke();
      ctx.fillStyle = color;
      ctx.textAlign = "center";
      ctx.fillText(label, q[0], q[1] + 14);
      S.picks.push({ x: q[0], y: q[1] + 14, r: 9, kind: "angle", label, lon, color });
    }

    // rays: who was above the horizon at the moment of birth
    const above = [];
    if (sc.sun.alt > 0) above.push({ body: sc.sun, color: "#fbbf24" });
    if (sc.moon.alt > 0) above.push({ body: sc.moon, color: "#cbd5e1" });
    for (const p of sc.planets) if (p.alt > 0) above.push({ body: p, color: p.color });
    if (!above.length) return;

    const c0 = proj3(ep, cam, f, w, h);
    if (!c0) return;
    ctx.save();
    ctx.setLineDash([3, 4]);
    ctx.lineWidth = 1;
    for (const a of above) {
      const p = eqPoint(a.body.ra, a.body.dec);
      const q = proj3([ep[0] + p[0] * R_RING * 1.9, ep[1] + p[1] * R_RING * 1.9,
        ep[2] + p[2] * R_RING * 1.9], cam, f, w, h);
      if (!q) continue;
      ctx.strokeStyle = hexA(a.color, 0.34);
      ctx.beginPath();
      ctx.moveTo(c0[0], c0[1]);
      ctx.lineTo(q[0], q[1]);
      ctx.stroke();
    }
    ctx.restore();
  }

  function starColorIdx(bv) {
    if (bv < -0.05) return 0;
    if (bv < 0.35) return 1;
    if (bv < 0.85) return 2;
    if (bv < 1.35) return 3;
    return 4;
  }

  function hexA(hex, a) {
    const m = /^#?([0-9a-f]{6})$/i.exec(hex || "");
    if (!m) return `rgba(148,163,184,${a})`;
    const n = parseInt(m[1], 16);
    return `rgba(${(n >> 16) & 255},${(n >> 8) & 255},${n & 255},${a})`;
  }

  // ----------------------------------------------------------- glow sprites

  function getSprite(color, size) {
    size = size || 48;
    const key = color + "_" + size;
    if (S.sprites[key]) return S.sprites[key];
    const c = document.createElement("canvas");
    c.width = c.height = size;
    const cx = c.getContext("2d");
    const g = cx.createRadialGradient(size / 2, size / 2, 0,
      size / 2, size / 2, size / 2);
    const col = color.replace(")", ", 0.5)").replace("rgb", "rgba");
    g.addColorStop(0, color);
    g.addColorStop(0.2, color);
    g.addColorStop(0.45, col);
    g.addColorStop(1, "rgba(0,0,0,0)");
    cx.fillStyle = g;
    cx.fillRect(0, 0, size, size);
    S.sprites[key] = c;
    return c;
  }

  // Дифракционные лучи для ярких звёзд: крест из четырёх лучей, как на
  // настоящих фотографиях через телескоп. Это не «красивость» — звёзды
  // так выглядят из-за дифракции на вторичном зеркале и щелевидной диафрагме.
  function drawStarBloom(ctx, x, y, mag, color) {
    const L = Math.max(0, 3.2 - mag);   // brightness: 0 for mag 3.2, ~3 for mag 0
    const len = 8 + L * 12;             // length of the spikes in px
    const alpha = Math.min(0.85, 0.25 + L * 0.2);
    ctx.save();
    ctx.globalCompositeOperation = "lighter";
    ctx.strokeStyle = color;
    ctx.lineWidth = 0.8;
    ctx.globalAlpha = alpha;
    // four spikes, slightly rotated so they are not perfectly axis-aligned
    for (let k = 0; k < 4; k++) {
      const ang = (k * Math.PI / 2) + 0.12;
      const dx = Math.cos(ang) * len, dy = Math.sin(ang) * len;
      ctx.beginPath();
      ctx.moveTo(x - dx, y - dy);
      ctx.lineTo(x + dx, y + dy);
      ctx.stroke();
    }
    // central glow dot
    ctx.globalAlpha = Math.min(1, alpha + 0.2);
    ctx.fillStyle = color;
    ctx.beginPath();
    ctx.arc(x, y, 1.2 + L * 0.3, 0, TAU);
    ctx.fill();
    ctx.restore();
  }

  // ------------------------------------------------- planet vs star marks
  //
  // A star is a point source at infinity: on screen it can only ever be a soft
  // round bloom. A planet is a solid body with a disc, so it gets a crisp edge,
  // a lit limb, a symbol and a locator ring. That way the two can never be
  // confused, no matter how bright the star is.
  //
  // light = screen direction to the Sun, illum = fraction of the disc that is
  // lit (0…1). Both come from the real geometry, so Jupiter seen inside the
  // orbit of Earth is a crescent, exactly as it really is.

  // How much of the disc an observer standing on Earth actually sees lit.
  // It is not a texture: it follows from the angle at Earth between the
  // direction to the Sun and the direction to the body (the elongation),
  // illum = (1 + cos elongation) / 2. Venus, which stays near the Sun,
  // therefore comes out a crescent; Mars, opposite the Sun, a full disc.
  function helioPhase(bp, ep) {
    const vx = bp[0] - ep[0], vy = bp[1] - ep[1], vz = bp[2] - ep[2];
    const lv = Math.hypot(vx, vy, vz);
    const le = Math.hypot(ep[0], ep[1], ep[2]);
    if (lv < 1e-6 || le < 1e-6) return undefined;
    const cos = (-ep[0] * vx - ep[1] * vy - ep[2] * vz) / (le * lv);
    return clamp01((1 + cos) / 2);
  }

  // ------------------------------------------------- procedural textures
  //
  // Real planet photographs would mean shipping image files or going online,
  // and this app is built to run from one folder with no network. So the
  // surfaces are generated instead: banded gas giants, cratered rock, rust and
  // ice. Everything is hash-based, never Math.random, so a body looks the same
  // on every frame and on every reload.
  //
  // The map is projected per pixel rather than pasted flat: for every point of
  // the disc we recover its longitude and latitude on a sphere. That is what
  // makes the features squeeze together near the rim, which is the single
  // strongest cue that this is a ball and not a sticker.
  function hash2(x, y, seed) {
    let h = (x * 374761393 + y * 668265263 + seed * 1274126177) >>> 0;
    h = (h ^ (h >>> 13)) >>> 0;
    h = (h * 1103515245 + 12345) >>> 0;
    return ((h ^ (h >>> 16)) >>> 0) / 4294967295;
  }

  function vnoise(u, v, seed) {
    const x0 = Math.floor(u), y0 = Math.floor(v);
    const fx = u - x0, fy = v - y0;
    const sx = fx * fx * (3 - 2 * fx), sy = fy * fy * (3 - 2 * fy);
    const a = hash2(x0, y0, seed), b = hash2(x0 + 1, y0, seed);
    const c = hash2(x0, y0 + 1, seed), d = hash2(x0 + 1, y0 + 1, seed);
    return a + (b - a) * sx + (c - a) * sy + (a - b - c + d) * sx * sy;
  }

  function fbm(u, v, seed, oct) {
    let s = 0, amp = 0.5, fr = 1;
    for (let i = 0; i < (oct || 4); i++) {
      s += amp * vnoise(u * fr, v * fr, seed + i * 131);
      amp *= 0.5; fr *= 2.03;
    }
    return s;
  }

  // Sidereal rotation in days; negative means the body spins the other way.
  const SPIN = {
    "☿": 58.65, "♀": -243.0, "♁": 1.0, "🜨": 1.0, "♂": 1.026, "♃": 0.414,
    "♄": 0.444, "♅": -0.718, "♆": 0.671, "🌑": 27.32, "♇": 6.39,
  };

  // The same body is drawn with different glyphs in the geocentric and the
  // heliocentric layer; textures are keyed by one canonical symbol.
  const SYM_ALIAS = { "⊕": "♁", "🜨": "♁", "☾": "🌑", "☽": "🌑" };
  const texSym = (s) => SYM_ALIAS[s] || s;

  // How far the body has turned by the scene date. Only the fraction of a
  // rotation matters, so the value stays inside one turn.
  function bodyRot(sc, sym) {
    const p = SPIN[texSym(sym)];
    if (!p) return 0;
    const days = (sc && sc.jd ? sc.jd : 2451545.0) - 2451545.0;
    let f = (days / p) % 1;
    if (f < 0) f += 1;
    return f * TAU;
  }

  function mixc(a, b, t) {
    t = clamp01(t);
    return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t,
      a[2] + (b[2] - a[2]) * t];
  }

  // Palettes per body: [base, dark, light] in 0..255.
  const SURFACE = {
    "☿": [[128, 124, 118], [78, 76, 72], [172, 168, 160]],
    "♀": [[232, 214, 168], [196, 172, 120], [250, 242, 214]],
    "♁": [[26, 74, 132], [22, 96, 66], [232, 236, 240]],
    "🜨": [[26, 74, 132], [22, 96, 66], [232, 236, 240]],
    "♂": [[176, 92, 54], [112, 56, 34], [214, 142, 96]],
    "♃": [[206, 176, 138], [150, 108, 74], [236, 216, 186]],
    "♄": [[222, 198, 148], [176, 148, 104], [244, 230, 196]],
    "♅": [[148, 206, 214], [110, 172, 184], [196, 232, 236]],
    "♆": [[74, 118, 208], [52, 86, 168], [126, 166, 232]],
    "🌑": [[176, 176, 178], [96, 98, 104], [214, 214, 216]],
    "♇": [[172, 152, 140], [108, 94, 88], [214, 202, 192]],
  };

  // Crater fields are placed from a hash so they stay put between frames.
  function craterDark(lon, lat, seed, n) {
    let d = 0;
    for (let i = 0; i < n; i++) {
      const cl = hash2(i * 7 + 1, seed, 11) * TAU - Math.PI;
      const ca = Math.asin(hash2(i * 13 + 3, seed, 29) * 2 - 1);
      const rr = 0.09 + hash2(i * 5 + 9, seed, 41) * 0.2;
      const dl = Math.abs(((lon - cl + Math.PI) % TAU) - Math.PI);
      const ang = Math.hypot(dl * Math.cos(lat), lat - ca);
      if (ang < rr) d = Math.max(d, 0.55 - (ang / rr) * 0.5);
      else if (ang < rr * 1.25) d = Math.max(d, 0.28 - (ang / rr - 1) * 0.8);
    }
    return d;
  }

  // Colour of the surface at one point of the sphere.
  function surfaceColor(sym, lon, lat) {
    sym = texSym(sym);
    const pal = SURFACE[sym] || SURFACE["☿"];
    const sy = Math.abs(lat);                       // 0 at equator, 1 at pole
    switch (sym) {
      case "♃":
      case "♄": {
        // Zonal bands: strong for Jupiter, softer for Saturn. The turbulence
        // term is what makes them look like weather instead of a barcode.
        const turb = (fbm(lon * 1.4, lat * 6, 7, 4) - 0.5) * 0.55;
        const freq = sym === "♃" ? 11.5 : 8.0;
        const band = Math.sin(lat * freq + turb * 2.4);
        let c = mixc(pal[1], pal[2], 0.5 + band * 0.5);
        if (sym === "♃") {
          // The Great Red Spot: a storm that has run for centuries, drawn at
          // its real latitude of about 22° south.
          const dl = Math.abs(((lon - 0.9 + Math.PI) % TAU) - Math.PI);
          const g = Math.exp(-(dl * dl) / 0.16) * Math.exp(-((lat + 0.38) * (lat + 0.38)) / 0.012);
          c = mixc(c, [196, 92, 62], g * 0.85);
          c = mixc(c, pal[0], Math.max(0, turb) * 0.35);
        }
        // poles go grey-brown on both giants
        return mixc(c, pal[0], sy * 0.45);
      }
      case "♀": {
        // Thick sulphuric cloud deck: almost no surface detail, but the clouds
        // do streak along the direction of rotation.
        const v = fbm(lon * 2.2, lat * 5, 23, 4);
        const band = Math.sin(lat * 5.5 + (v - 0.5) * 1.6);
        return mixc(pal[1], pal[2], 0.55 + band * 0.35);
      }
      case "♂": {
        // Rust with darker ancient regions and permanent ice caps at the poles.
        const v = fbm(lon * 2.6, lat * 3.4, 37, 5);
        let c = mixc(pal[1], pal[2], 0.35 + v * 0.7);
        c = mixc(c, [150, 74, 44], Math.max(0, v - 0.55) * 1.6);
        const cap = smoothstep(0.78, 0.95, sy);
        return mixc(c, [238, 240, 244], cap);
      }
      case "♁":
      case "🜨": {
        // Ocean by default, continents from low-frequency noise, ice at the
        // poles, and a cloud layer on top that nearly hides the surface.
        const land = fbm(lon * 1.5, lat * 2.2, 53, 5);
        let c = mixc([18, 58, 110], [30, 108, 74], smoothstep(0.52, 0.62, land));
        c = mixc(c, [150, 132, 92], smoothstep(0.66, 0.8, land) * 0.7);
        c = mixc(c, [236, 240, 246], smoothstep(0.8, 0.95, sy));
        const cloud = fbm(lon * 2.4 + 1.3, lat * 3.1, 71, 5);
        return mixc(c, [246, 248, 252], smoothstep(0.5, 0.72, cloud) * 0.85);
      }
      case "🌑": {
        // Maria are the dark low-albedo plains; the highlands are bright and
        // heavily cratered. Both are visible to the naked eye from Earth.
        const mare = fbm(lon * 1.2, lat * 1.6, 89, 4);
        let c = mixc(pal[2], pal[1], smoothstep(0.42, 0.56, mare) * 0.95);
        c = mixc(c, [70, 72, 80], craterDark(lon, lat, 3, 14) * 0.9);
        return c;
      }
      default: {
        // Mercury and the ice giants: cratered grey, or smooth cold blue.
        if (sym === "♅" || sym === "♆") {
          const band = Math.sin(lat * 6 + (fbm(lon, lat * 4, 97, 3) - 0.5) * 1.2);
          return mixc(pal[1], pal[2], 0.5 + band * 0.3);
        }
        let c = mixc(pal[1], pal[2], 0.35 + fbm(lon * 2.2, lat * 2.8, 101, 5) * 0.6);
        return mixc(c, pal[0], craterDark(lon, lat, 5, 12) * 0.8);
      }
    }
  }

  // Render the visible hemisphere of a body into a cached canvas.
  // rot is quantised so a spinning planet does not rebuild every frame.
  function discTexture(sym, r, rot) {
    const s = texSym(sym);
    if (!SURFACE[s]) return null;
    // Sizes are bucketed, not exact: during a zoom the radius changes every
    // frame and an exact size would rebuild the texture on every one of them.
    const d = r < 6 ? 16 : r < 14 ? 40 : r < 32 ? 80 : r < 70 ? 140 : 200;
    let f = ((rot || 0) / TAU) % 1;
    if (f < 0) f += 1;
    const step = Math.round(f * 48) % 48;      // 7.5° of rotation is plenty
    const key = s + "_" + d + "_" + step;
    if (S.tex[key]) return S.tex[key];
    const cv = document.createElement("canvas");
    cv.width = cv.height = d;
    const cx = cv.getContext("2d");
    const img = cx.createImageData(d, d);
    const px = img.data;
    const R = d / 2;
    const rotReal = (step / 48) * TAU;
    for (let y = 0; y < d; y++) {
      for (let x = 0; x < d; x++) {
        const nx = (x + 0.5 - R) / R, ny = (y + 0.5 - R) / R;
        const q = nx * nx + ny * ny;
        const o = (y * d + x) * 4;
        if (q > 1) { px[o + 3] = 0; continue; }
        const nz = Math.sqrt(1 - q);
        const lon = Math.atan2(nx, nz) + rotReal;
        const lat = Math.asin(clamp(ny, -1, 1));
        const c = surfaceColor(sym, lon, lat);
        px[o] = c[0]; px[o + 1] = c[1]; px[o + 2] = c[2]; px[o + 3] = 255;
      }
    }
    cx.putImageData(img, 0, 0);
    if (Object.keys(S.tex).length > 220) S.tex = {};
    S.tex[key] = cv;
    return cv;
  }

  // Cloud cover, drawn from noise rather than from a photograph: bands of
  // convection near the equator, swirls in the mid latitudes, thin air at the
  // poles. Fixed resolution — it is a soft layer, so scaling costs nothing.
  function cloudTexture(rot) {
    let f = ((rot || 0) / TAU) % 1;
    if (f < 0) f += 1;
    const step = Math.round(f * 32) % 32;
    const key = "clouds_" + step;
    if (S.tex[key]) return S.tex[key];
    const d = 132;
    const cv = document.createElement("canvas");
    cv.width = cv.height = d;
    const cx = cv.getContext("2d");
    const img = cx.createImageData(d, d);
    const px = img.data;
    const R = d / 2;
    const rotReal = (step / 32) * TAU;
    for (let y = 0; y < d; y++) {
      for (let x = 0; x < d; x++) {
        const nx = (x + 0.5 - R) / R, ny = (y + 0.5 - R) / R;
        const q = nx * nx + ny * ny;
        const o = (y * d + x) * 4;
        if (q > 1) { px[o + 3] = 0; continue; }
        const nz = Math.sqrt(1 - q);
        const lon = Math.atan2(nx, nz) + rotReal;
        const lat = Math.asin(clamp(ny, -1, 1));
        // Three overlapping fields: broad weather systems, fronts, and the
        // intertropical belt. Their sum is what the eye reads as cloud.
        const wide = fbm(lon * 1.5, lat * 2.1, 211, 4);
        const fine = fbm(lon * 4.2 + 1.7, lat * 5.6, 307, 3);
        const belt = Math.exp(-(lat * lat) / 0.12) * 0.5 +
          Math.exp(-((lat - 0.95) * (lat - 0.95)) / 0.1) * 0.3 +
          Math.exp(-((lat + 0.95) * (lat + 0.95)) / 0.1) * 0.3;
        let a = smoothstep(0.5, 0.82, wide * 0.62 + fine * 0.28 + belt * 0.34);
        a *= 1 - smoothstep(0.55, 1, Math.abs(lat) * 1.05) * 0.55;
        a *= 0.35 + 0.65 * smoothstep(0.15, 0.9, fine);
        // The limb is seen through a thicker slice of cloud, so it thickens.
        a *= 0.55 + 0.45 * smoothstep(0.2, 1, nz);
        px[o] = 250; px[o + 1] = 252; px[o + 2] = 255;
        px[o + 3] = Math.round(clamp01(a) * 235);
      }
    }
    cx.putImageData(img, 0, 0);
    S.tex[key] = cv;
    return cv;
  }

  // ------------------------------------------------- planets and the Moon

  function bodyLabel(ctx, sym, x, y, r, color) {
    if (!sym) return;
    ctx.font = "11px Inter, Segoe UI, system-ui, sans-serif";
    ctx.fillStyle = hexA(color, 0.95);
    ctx.textAlign = "center";
    ctx.textBaseline = "alphabetic";
    ctx.fillText(sym, x, y - r - 7);
  }

  // One body, drawn the way it actually looks: surface texture, a day/night
  // terminator, limb darkening, and city lights where there are cities.
  function drawPlanetBody(ctx, x, y, r, color, sym, light, illum, rot) {
    // Saturn is the one body whose outline is its ring, not its disc.
    if (sym === "♄" && r > 2.2) {
      ctx.save();
      ctx.translate(x, y);
      ctx.rotate(-0.35);
      // Ring: multiple strokes with decreasing alpha = a ring system, not a hoop.
      const lw = Math.max(0.8, r * 0.22);
      for (let k = 0; k < 3; k++) {
        ctx.strokeStyle = hexA(color, 0.9 - k * 0.28);
        ctx.lineWidth = lw * (1 - k * 0.3);
        ctx.beginPath();
        ctx.ellipse(0, 0, r * (2.05 - k * 0.18), r * (0.62 - k * 0.06), 0, 0, TAU);
        ctx.stroke();
      }
      ctx.restore();
    }

    // The Sun is the light source of the scene; shading it with a terminator
    // would be wrong, so it gets a corona and a white-hot core instead. The
    // corona is sized to the disc: a fixed sprite at every zoom level turned
    // the inner system into one yellow blob.
    if (sym === "☉") {
      const cs = Math.max(32, Math.min(192, Math.ceil(r * 7 / 16) * 16));
      ctx.drawImage(getSprite("#fde68a", cs), x - cs / 2, y - cs / 2);
      const g = ctx.createRadialGradient(x, y, 0, x, y, r);
      g.addColorStop(0, "#fffdf2");
      g.addColorStop(0.6, "#ffe9ac");
      g.addColorStop(1, "#ffb857");
      ctx.fillStyle = g;
      ctx.beginPath();
      ctx.arc(x, y, r, 0, TAU);
      ctx.fill();
      bodyLabel(ctx, sym, x, y, r, color);
      return;
    }

    // Locator ring: a faint circle so the eye can lock onto the body.
    ctx.strokeStyle = hexA(color, 0.5);
    ctx.lineWidth = 0.8;
    ctx.beginPath();
    ctx.arc(x, y, r + 5, 0, TAU);
    ctx.stroke();

    // Where the light comes from: the real Sun on screen, otherwise the
    // upper-left, which is what a drawing without any light source should use.
    let lx = -0.7, ly = -0.7;
    if (light) {
      const l = Math.hypot(light[0], light[1]);
      if (l > 0.001) { lx = light[0] / l; ly = light[1] / l; }
    }
    const k = illum === undefined ? 1 : clamp01(illum);

    // Atmosphere glow: a soft halo just outside the disc. Jupiter, Venus and
    // Earth have one; Mercury, Mars and the Moon do not.
    const hasAtmo = sym === "♃" || sym === "♀" || texSym(sym) === "♁";
    if (hasAtmo && r > 2) {
      const ag = ctx.createRadialGradient(x + lx * r * 0.3, y + ly * r * 0.3,
        r * 0.8, x, y, r * 1.6);
      ag.addColorStop(0, hexA(color, 0.35));
      ag.addColorStop(1, hexA(color, 0));
      ctx.fillStyle = ag;
      ctx.beginPath();
      ctx.arc(x, y, r * 1.6, 0, TAU);
      ctx.fill();
    }

    // The disc itself. Surface detail comes from a procedural texture that
    // rotates with the body; the phase only decides how much of it is lit.
    ctx.save();
    ctx.beginPath();
    ctx.arc(x, y, r, 0, TAU);
    ctx.clip();

    const tex = discTexture(sym, r, rot);
    if (tex) {
      ctx.drawImage(tex, x - r, y - r, r * 2, r * 2);
    } else {
      const g = ctx.createRadialGradient(x + lx * r * 0.4, y + ly * r * 0.4, r * 0.1, x, y, r);
      g.addColorStop(0, "#ffffff");
      g.addColorStop(0.34, color);
      g.addColorStop(1, hexA(color, 0.5));
      ctx.fillStyle = g;
      ctx.fillRect(x - r, y - r, r * 2, r * 2);
    }

    // Limb darkening: a sphere is dimmer at its edge, which is what stops a
    // textured disc from looking like a flat sticker.
    const limb = ctx.createRadialGradient(x + lx * r * 0.25, y + ly * r * 0.25, r * 0.45, x, y, r);
    limb.addColorStop(0, "rgba(0,0,0,0)");
    limb.addColorStop(0.7, "rgba(0,0,0,0.04)");
    limb.addColorStop(1, "rgba(2,5,14,0.45)");
    ctx.fillStyle = limb;
    ctx.fillRect(x - r, y - r, r * 2, r * 2);

    // Day / night boundary. The lit part of the disc is a lune bounded by the
    // limb on the Sun side and by a half-ellipse of width (1-2·illum)·r.
    if (k < 0.985) {
      const t = 1 - 2 * k;
      const lune = (tt) => {
        ctx.save();
        ctx.translate(x, y);
        ctx.rotate(Math.atan2(ly, lx));      // +x now points at the Sun
        ctx.beginPath();
        ctx.arc(0, 0, r, -Math.PI / 2, Math.PI / 2, false);
        ctx.ellipse(0, 0, Math.abs(tt) * r, r, 0, Math.PI / 2, -Math.PI / 2, tt > 0);
        ctx.closePath();
        ctx.restore();
      };
      // Everything outside the lune is in shadow.
      ctx.beginPath();
      ctx.arc(x, y, r, 0, TAU);
      lune(t);
      ctx.fillStyle = "rgba(4,8,18,0.94)";
      ctx.fill("evenodd");
      // A soft band just inside the terminator instead of a knife edge.
      ctx.beginPath();
      lune(t);
      lune(t + (t > 0 ? 0.1 : -0.1));
      ctx.fillStyle = "rgba(4,8,18,0.32)";
      ctx.fill("evenodd");
    }

    // City lights: they only appear on the half turned away from the Sun, so
    // the night side of the Earth is never a flat black disc.
    if (texSym(sym) === "♁" && r > 5) {
      const Lz = -0.4;
      const ll = Math.hypot(lx, ly, Lz) || 1;
      const Lx = lx / ll, Ly = ly / ll, Lzz = Lz / ll;
      let s = 20261204;
      const rnd = () => (s = (s * 16807) % 2147483647) / 2147483647;
      ctx.save();
      ctx.globalCompositeOperation = "lighter";
      for (let i = 0; i < 110; i++) {
        const dx = rnd() * 2 - 1;
        const dy = rnd() * 2 - 1;
        const d2 = dx * dx + dy * dy;
        if (d2 > 0.92) continue;
        const facing = dx * Lx + dy * Ly + Math.sqrt(1 - d2) * Lzz;
        if (facing > -0.04 || rnd() > 0.62) continue;
        const a = clamp(-0.04 - facing, 0, 1);
        const px = x + dx * r, py = y + dy * r;
        const rr = Math.max(1, r * (0.035 + rnd() * 0.06));
        const g = ctx.createRadialGradient(px, py, 0, px, py, rr);
        g.addColorStop(0, "rgba(255,226,150," + (0.3 + 0.55 * a).toFixed(3) + ")");
        g.addColorStop(0.45, "rgba(255,188,92," + (0.12 + 0.3 * a).toFixed(3) + ")");
        g.addColorStop(1, "rgba(255,160,60,0)");
        ctx.fillStyle = g;
        ctx.beginPath();
        ctx.arc(px, py, rr, 0, TAU);
        ctx.fill();
      }
      ctx.restore();
    }

    // Sunward rim light — the thin bright edge that makes a sphere read as one.
    const rim = ctx.createLinearGradient(x - lx * r, y - ly * r, x + lx * r, y + ly * r);
    rim.addColorStop(0, "rgba(255,255,255,0)");
    rim.addColorStop(0.82, "rgba(255,255,255,0)");
    rim.addColorStop(1, "rgba(255,255,255,0.22)");
    ctx.fillStyle = rim;
    ctx.fillRect(x - r, y - r, r * 2, r * 2);

    ctx.restore();

    ctx.strokeStyle = "rgba(255,255,255,0.5)";
    ctx.lineWidth = 0.7;
    ctx.beginPath();
    ctx.arc(x, y, r, 0, TAU);
    ctx.stroke();

    bodyLabel(ctx, sym, x, y, r, color);
  }

  // golden halo: this body was above the birthplace when the person was born,
  // i.e. it really shone on them. A soft glow, not a ring — rings stack up and
  // turn the sky into dotted circles.
  function drawInfluenceGlow(ctx, x, y, r) {
    const rr = Math.max(9, r * 3.4);
    const g = ctx.createRadialGradient(x, y, r * 0.5, x, y, rr);
    g.addColorStop(0, "rgba(253,224,71,0.18)");
    g.addColorStop(0.55, "rgba(253,224,71,0.07)");
    g.addColorStop(1, "rgba(253,224,71,0)");
    ctx.fillStyle = g;
    ctx.beginPath();
    ctx.arc(x, y, rr, 0, TAU);
    ctx.fill();
  }

  // one thin solid ring, used only in the heliocentric view where bodies are
  // large and few, so a ring reads cleanly instead of cluttering
  function drawInfluenceRing(ctx, x, y, r) {
    ctx.strokeStyle = "rgba(253,224,71,0.55)";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.arc(x, y, r, 0, TAU);
    ctx.stroke();
  }

  // who was above the horizon, which signs and which constellation figures
  // actually hosted a body at the shown moment, and which named stars a body
  // stood next to (a real close conjunction on the sky)
  function computeInfluence(sc) {
    const keys = new Set();
    const signs = new Set();
    const consts = new Set();
    const stars = new Set();
    const list = [["sun", sc.sun], ["moon", sc.moon]]
      .concat(sc.planets.map((p) => [p.key, p]));
    for (const pair of list) {
      const b = pair[1];
      if (b.alt > 0) keys.add(pair[0]);
      if (b.sign) signs.add(b.sign);
      const c = nearestConst(b.ra, b.dec);
      if (c) consts.add(c);
      if (S.meta) {
        for (const sm of S.meta.stars) {
          if (angularSep(b.ra, b.dec, sm.ra, sm.dec) < 7) {
            stars.add(sm.name);
            break;
          }
        }
      }
    }
    return { keys, signs, consts, stars };
  }

  // great-circle distance in degrees between two equatorial points
  function angularSep(ra1, dec1, ra2, dec2) {
    const d = dot(eqPoint(ra1, dec1), eqPoint(ra2, dec2));
    return Math.acos(Math.max(-1, Math.min(1, d))) * R2D;
  }

  // nearest constellation figure by its drawn vertices: the catalogue has no
  // IAU boundary polygons, so this is an honest "which figure is it in"
  function nearestConst(ra, dec) {
    if (!S.sky) return null;
    const p = eqPoint(ra, dec);
    let best = null;
    let bestD = Math.cos(9 * D2R);
    for (const c of S.sky.constellations) {
      for (const line of c.lines) {
        for (const pt of line) {
          const d = dot(p, eqPoint(pt[0], pt[1]));
          if (d > bestD) { bestD = d; best = c.id; }
        }
      }
    }
    return best;
  }

  // ----------------------------------------------------------- popups

  function showPopup(x, y, title, text, color) {
    const el = $("#spacePop");
    if (!el) return;
    el.className = "spacePop";
    el.style.left = Math.min(x + 12, S.w - 270) + "px";
    el.style.top = Math.max(6, y - 50) + "px";
    el.style.borderLeftColor = color || "#38bdf8";
    el.innerHTML = `<div class="spacePopTitle">${esc(title)}</div>` +
      (text ? `<div class="spacePopText">${esc(text)}</div>` : "");
  }

  function hidePopup() {
    const el = $("#spacePop");
    if (el) el.className = "spacePop hidden";
  }

  function showHelp() {
    const el = $("#spaceHelp");
    if (!el) return;
    el.classList.remove("hidden");
    const body = $("#spaceHelpBody");
    body.innerHTML = `
      <h3 style="margin:0 44px 14px 0;font-size:17px;">💫 Справочник по космосу</h3>
      <div class="helpGroup">
        <h4>🌌 Небесные сферы</h4>
        <div class="helpItem"><span class="helpTerm">Горизонт</span><span class="helpText">Линия, делящая небо и землю. Всё, что выше горизонта — видно, ниже — скрыто. В астрологии определяет «работающие» планеты.</span></div>
        <div class="helpItem"><span class="helpTerm">Эклиптика</span><span class="helpText">Видимый годовой путь Солнца по небу. По эклиптике расположены 12 знаков зодиака. Все планеты движутся вблизи этой линии.</span></div>
        <div class="helpItem"><span class="helpTerm">Зодиак</span><span class="helpText">12 секторов по 30° вдоль эклиптики. Знак, в котором Солнце в день рождения — ваш «солнечный знак».</span></div>
        <div class="helpItem"><span class="helpTerm">Асцендент (ASC)</span><span class="helpText">Знак зодиака, Rising на восточном горизонте в момент рождения. Определяет, как вас видят окружающие.</span></div>
        <div class="helpItem"><span class="helpTerm">MC (Midheaven)</span><span class="helpText">Точка на эклиптике в зените. Карьера, общественное признание, жизненные цели.</span></div>
        <div class="helpItem"><span class="helpTerm">LST</span><span class="helpText">Звёздное местное время — угол, показывающий, какие звёзды сейчас над вашим меридианом.</span></div>
      </div>
      <div class="helpGroup">
        <h4>🪐 Планеты и их влияние</h4>
        ${Object.entries(S.meta.planets || {}).map(([k, v]) =>
          `<div class="helpItem"><span class="helpTerm">${v.name}</span><span class="helpText">${v.text}</span></div>`
        ).join("")}
      </div>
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
        <h4>🔭 Как это работает</h4>
        <div class="helpItem"><span class="helpTerm">Одно пространство</span><span class="helpText">Небо, Земля и Солнечная система — не три экрана, а один мир. Вы смотрите на небо над местом рождения, а «Небо», «Земля» и «Система» — это только дальность камеры. Ничего переключать не нужно: крутите колёсико и летите от глобуса к орбитам планет.</span></div>
        <div class="helpItem"><span class="helpTerm">Мышь</span><span class="helpText">Зажать левую кнопку и вести — повернуть взгляд. Колёсико — ближе/дальше. Клик по объекту — карточка: что это и где оно было в момент рождения.</span></div>
        <div class="helpItem"><span class="helpTerm">Панель вверху окна</span><span class="helpText">«Дальность» — бегунок и три готовых уровня (🌍 Земля, 🌌 Небо, ☀️ Система). «Наборы» — включают целые группы слоёв одним нажатием. Галочки в трёх секциях (Небо / Карта рождения / Солнечная система) добавляют или убирают отдельный слой. «Сброс» возвращает вид и слои к начальным.</span></div>
        <div class="helpItem"><span class="helpTerm">Апекс ⤴</span><span class="helpText">Солнце действительно движется: со скоростью ~20 км/с оно летит к созвездию Стрельца (точка апекса, RA 18h04m, Dec −30°). Но планеты не «летят за Солнцем» — они вращаются вокруг него, и вся система несётся вперёд, как вода вокруг плывущей рыбы. В космосе нет направления «вперёд»: орбиты замкнуты, а не вытянуты в спираль.</span></div>
        <div class="helpItem"><span class="helpTerm">Планета ≠ звезда</span><span class="helpText">Планеты — твёрдые тела: на экране это тёмный кружок с ободком и символом. Звёзды — бесконечно далёкие точки: мягкий светящийся ореол, который не имеет чёткого края. Так их не перепутать.</span></div>
        <div class="helpItem"><span class="helpTerm">Звёзды не «плывут»</span><span class="helpText">Купол нарисован как настоящие направления, а не как сфера вокруг Земли: во время полёта к Сатурну созвездия остаются там же, где были. Двигаются только Земля, планеты и Солнце.</span></div>
        <div class="helpItem"><span class="helpTerm">Свет и фазы</span><span class="helpText">Каждый диск освещён со стороны реального Солнца на экране. Луна показывает ту фазу, которая была в вашу дату, Венера — серп, Сатурн — с кольцом. Так планета выглядит телом, а не нарисованным кружком.</span></div>
        <div class="helpItem"><span class="helpTerm">Стороны света</span><span class="helpText">Буквы С, В, Ю, З стоят на горизонте там, где они действительно были над вашим городом: азимуты взяты из того же расчёта, что и таблица «кто над горизонтом».</span></div>
        <div class="helpItem"><span class="helpTerm">Орбиты</span><span class="helpText">Эллипсы Кеплера в экваториальной системе координат (наклон эклиптики ≈ 23,4°). Планеты лежат точно на своих орбитах; расстояния сжаты нелинейно, чтобы Меркурий и Нептун влезли в кадр.</span></div>
        <div class="helpItem"><span class="helpTerm">Место рождения</span><span class="helpText">Золотая пульсирующая точка на глобусе. Отсюда все небесные координаты.</span></div>
        <div class="helpItem"><span class="helpTerm">Свечение</span><span class="helpText">Яркие звёзды (до 3,5 mag), планеты, Луна и место рождения подсвечены — видно, кто светил при рождении.</span></div>
        <div class="helpItem"><span class="helpTerm">Честно о методе</span><span class="helpText">Точность эфемерид: планеты — кеплеровы элементы JPL (~0,1°), Луна — ряд Мюсса (~5′). Астрологические тексты — традиционные описания и культурное наследие, не научные факты. Для профессиональных расчётов используйте NASA JPL Horizons.</span></div>
      </div>

      <div class="helpGroup">
        <h4>🧒 Если тебе до 14 лет</h4>
        <div class="helpStep"><b>1.</b> Это твой личный снимок неба: таким, каким оно было над твоим городом в минуту твоего рождения.</div>
        <div class="helpStep"><b>2.</b> Крути колёсико мыши или тяни ползунок «Дальность». Сначала видно звёзды над головой, потом Землю целиком, потом все планеты вокруг Солнца.</div>
        <div class="helpStep"><b>3.</b> Зажми левую кнопку мыши и веди в сторону — как будто поворачиваешь голову.</div>
        <div class="helpStep"><b>4.</b> Кликни по планете, звезде или букве С/В/Ю/З — появится карточка с объяснением.</div>
        <div class="helpStep"><b>5.</b> Зелёный пунктир — горизонт. Всё, что внутри него, было видно с земли. Жёлтым подсвечено то, что светило именно в этот момент.</div>
        <div class="helpStep"><b>6.</b> Кнопки «Наборы» меняют всю картину сразу: «Только звёзды» — чистое небо, «Солнечная система» — все орбиты, «Обзор» — как было сначала.</div>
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
    const dateStr = `${fmtDate(p.date)}, ${p.time}`;
    const place = `${p.place} · ${Math.abs(p.lat).toFixed(2)}°${p.lat >= 0 ? "N" : "S"} `
      + `${Math.abs(p.lon).toFixed(2)}°${p.lon >= 0 ? "E" : "W"}`;

    let top = `<span class="spaceChip">${esc(p.name)}</span>`
      + `<span class="spaceChip">${dateStr}</span>`
      + `<span class="spaceChip">${esc(place)}</span>`;

    if (S.mode === "scene") {
      top += `<span class="spaceChip">LST <b>${fmtLst(sc.lst)}</b></span>`;
      top += `<span class="spaceChip">${sc.night ? "🌙 ночь" : "☀️ день"}</span>`;
      top += `<span class="spaceChip">${S.nowMode ? "сейчас" : "момент рождения"}</span>`;
    } else if (S.mode === "matrix") {
      top += `<span class="spaceChip">22 аркана</span>`;
    }

    // Bottom row of the scene HUD: where the camera is and what to do next.
    // One hint line, not three chips — the eye has to read it in a second.
    let hint = "";
    if (S.mode === "scene") {
      const zl = nearestZoom(S.cam.dist);
      hint = `${zl[1]} · ${zl[3]} · мышь — вращать, колесо — дальность, клик — подробнее`;
    }

    if (S.mode === "matrix") {
      // Колесо статичное — подсказки про вращение тут не нужны,
      // вместо них легенда линий: что соединено и каким цветом.
      // Цвета берутся из PCOLOR — того же объекта, которым красятся лучи.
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
      return;
    }

    el.innerHTML = `<div class="spaceHudTop">${top}</div>
      <div class="spaceHudBottom">
        <span class="spaceHint">${esc(hint || "мышь — вращать · колесо — приблизить · клик — подробнее")}</span>
      </div>`;
  }

  // ------------------------------------------------------------ info

  function planetRow(p, sel) {
    return `<div class="spRow${sel ? " sel" : ""}" data-planet="${p.key}">
      <span class="spSym" style="color:${p.color}">${p.symbol}</span>
      <span class="spName">${esc(p.ru)}${p.retro ? " <span class=\"spMuted\">R</span>" : ""}</span>
      <span class="spVal">${p.symbol ? "" : ""}${esc(p.sign)} ${p.degree.toFixed(1)}°</span>
      <span class="spMuted">${p.dist.toFixed(2)} а.е.</span>
    </div>`;
  }

  function renderInfo() {
    const box = $("#spaceInfo");
    if (!box || !S.scene) return;
    const sc = S.scene;

    if (S.mode === "scene") {
      const sun = sc.sun;
      const moon = sc.moon;
      const bodies = sc.solar.concat([sc.earth]);
      const sel = S.selected ? bodies.find((b) => b.key === S.selected) : null;
      const rows = sc.planets.map((p) => planetRow(p, S.selected === p.key)).join("");
      const detail = sel ? `
        <div class="spaceInfoCard">
          <h4><span class="dotc" style="background:${sel.color}"></span>${esc(sel.ru)}</h4>
          <div class="spBig">${sel.dist.toFixed(2)} а.е.</div>
          <div class="spSub">от Солнца · период ${sel.period.toFixed(2)} лет ·
            большая полуось ${sel.a.toFixed(2)} а.е. · эксцентриситет ${sel.e.toFixed(3)}
            ${sel.i ? ` · наклон ${sel.i.toFixed(1)}°` : ""}</div>
         </div>` : "";

    box.className = "spaceInfoGrid";
    box.innerHTML = `
        <div class="spaceInfoCard">
          <h4><span class="dotc" style="background:#fbbf24"></span>Солнце и Луна</h4>
          <div class="spRow">
            <span class="spSym" style="color:#fbbf24">☉</span>
            <span class="spName">Солнце</span>
            <span class="spVal">${sun.symbol} ${esc(sun.sign)} ${sun.degree.toFixed(1)}°</span>
          </div>
          <div class="spRow">
            <span class="spSym" style="color:#e2e8f0">☾</span>
            <span class="spName">Луна</span>
            <span class="spVal">${moon.symbol} ${esc(moon.sign)} ${moon.degree.toFixed(1)}°</span>
          </div>
          <div class="spSub">${esc(moon.phase)} · освещено ${(moon.illum * 100).toFixed(0)}%
            · ${moon.dist.toFixed(0)} км · ${moon.alt >= 0 ? "над горизонтом" : "под горизонтом"}</div>
        </div>
        <div class="spaceInfoCard">
          <h4><span class="dotc" style="background:#38bdf8"></span>Углы карты</h4>
          <div class="spRow">
            <span class="spSym">↗</span><span class="spName">Асцендент</span>
            <span class="spVal">${sc.angles.asc.symbol} ${esc(sc.angles.asc.sign)} ${sc.angles.asc.degree.toFixed(1)}°</span>
          </div>
          <div class="spRow">
            <span class="spSym">↑</span><span class="spName">MC (зенит)</span>
            <span class="spVal">${sc.angles.mc.symbol} ${esc(sc.angles.mc.sign)} ${sc.angles.mc.degree.toFixed(1)}°</span>
          </div>
          <div class="spSub">Асцендент — знак, восходивший на востоке в момент рождения.
            Сдвиг времени на час может его сменить.</div>
        </div>
        <div class="spaceInfoCard">
          <h4><span class="dotc" style="background:#a78bfa"></span>Планеты</h4>
          ${rows}
          <div class="spSub" style="margin-top:8px">Клик по планете — подробнее.</div>
        </div>
        ${detail}
        <div class="spaceInfoCard">
          <h4><span class="dotc" style="background:#34d399"></span>Что на сцене</h4>
          <div class="spSub">
            Звёзды — настоящий каталог (5 044 звезды до 6-й величины).
            Линии — 88 созвездий. Светлая полоса — Млечный путь.
            Золотое кольцо — эклиптика с 12 знаками зодиака.
            Орбиты планет — эллипсы Кеплера, расстояния сжаты нелинейно.
            Земля — голубая точка, золотое сияние — место рождения.
            ${sc.night ? "В момент рождения была ночь." : "В момент рождения был день."}
          </div>
        </div>`;
      return;
    }

    if (S.mode === "system") {
      // redirect to scene
      return renderInfo();
    }

    if (S.mode === "earth") {
      // redirect to scene
      return renderInfo();
    }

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
          ? `<div class="arcAt">стоит в точках: ${selPoints.map((p) => esc(p[1])).join(" · ")}</div>` : "")}` : `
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

      <div class="spaceInfoCard">
        <details class="mcDetails" data-k="arcs"${S.mcOpen.arcs ? " open" : ""}>
          <summary>Все 22 аркана · значения</summary>
          <div class="spSub" style="margin-top:6px">Полный список. Клик по карточке
            подсветит этот аркан на колесе и покажет его точки в матрице.</div>
          <div class="arcGrid">${allArcana}</div>
        </details>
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
  // Одна панель над сценой: дальность, наборы слоёв, отдельные галочки, время
  // и сброс. Раньше здесь были три кнопки «видов», и человек тратил время на
  // понимание того, что «Небо», «Земля» и «Система» — это один и тот же мир.
  // Теперь видов нет вовсе: есть зум и слои.

  function renderTools() {
    const el = $("#spaceTools");
    if (!el) return;
    if (S.mode === "scene") {
      // Один слайдер вместо трёх кнопок: пользователь двигает ползунок и видит
      // всю систему от Земли до орбит. Кнопки были лишними — зум один.
      const presets = PRESETS.map(([name, set], i) =>
        `<button type="button" class="tpChip" data-preset="${i}" title="${esc(presetTip(set))}">${name}</button>`
      ).join("");

      const groups = ["sky", "chart", "system"].map((g) => {
        const items = LAYERS.filter((l) => l[2] === g).map(([key, label, , tip]) =>
          `<label class="chk" title="${esc(tip)}">` +
          `<input type="checkbox" data-show="${key}" ${S.show[key] ? "checked" : ""}>${label}</label>`
        ).join("");
        return `<div class="tpGroup tpLayers"><span class="tpCap">${GROUP_CAP[g]}</span>${items}</div>`;
      }).join("");

      el.innerHTML = `
        <div class="tpGroup tpZoomGroup">
          <span class="tpCap">Дальность</span>
          <input type="range" id="spaceZoom" class="tpRange" min="0" max="1000" step="1"
            aria-label="Расстояние камеры">
        </div>
        <div class="tpGroup tpSets"><span class="tpCap">Наборы</span>${presets}</div>
        ${groups}
        <div class="tpGroup tpActions">
          <button type="button" class="ghost" id="spaceNow">${S.nowMode ? "момент рождения" : "сейчас"}</button>
          <button type="button" class="ghost" id="spaceReset">сброс</button>
          <button type="button" class="ghost" id="spaceHelpBtn">💫 Справка</button>`;
    } else {
      el.innerHTML = `<div class="tpGroup tpActions">
        <button type="button" class="ghost" id="spaceReset">сброс выбора</button>
        <button type="button" class="ghost" id="spaceHelpBtn">💫 Как это читать</button></div>`;
    }

    $$("[data-show]", el).forEach((cb) => {
      cb.onchange = () => {
        S.show[cb.dataset.show] = cb.checked;
        renderLegend();
        S.dirty = true;
      };
    });
    $$("[data-preset]", el).forEach((b) => {
      b.onclick = () => {
        const p = PRESETS[+b.dataset.preset];
        if (!p) return;
        applyPreset(p[1]);
      };
    });
    const range = $("#spaceZoom", el);
    if (range) {
      range.oninput = () => setZoom(sliderToZoom(+range.value), false);
    }
    const now = $("#spaceNow");
    if (now) {
      now.onclick = () => {
        S.nowMode = !S.nowMode;
        renderTools();
        load();
      };
    }
    const reset = $("#spaceReset");
    if (reset) {
      reset.onclick = () => {
        if (S.mode === "matrix") {
          S.matrixSel = null;
          renderInfo();
        } else {
          applyPreset(PRESETS[0][1]);
          resetCam();
        }
        S.dirty = true;
      };
    }
    const helpBtn = $("#spaceHelpBtn");
    if (helpBtn) helpBtn.onclick = showHelp;

    if (S.mode === "scene") syncZoomUI();
  }

  // Presets change several layers at once, so the checkboxes have to be rebuilt
  // and the legend has to follow — otherwise the panel lies about the picture.
  function applyPreset(set) {
    for (const [key] of LAYERS) S.show[key] = !!set[key];
    renderTools();
    renderLegend();
    S.dirty = true;
  }

  function presetTip(set) {
    const on = LAYERS.filter((l) => set[l[0]]).map((l) => l[1]);
    return on.length ? "включено: " + on.join(", ") : "пустая сцена";
  }

  function setMode(mode) {
    S.mode = mode;
    S.selected = null;
    S.matrixSel = null;
    $$("#spaceModes button").forEach((b) => {
      b.classList.toggle("on", b.dataset.mode === mode);
    });
    const note = $("#spaceNote");
    if (note) note.textContent = MODE_NOTE[mode] || "";
    resetCam();
    renderTools();
    renderHud();
    renderLegend();
    renderInfo();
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
    const dx = ev.clientX - S.drag.x;
    const dy = ev.clientY - S.drag.y;
    if (Math.abs(dx) + Math.abs(dy) > 2) S.drag.moved = true;
    S.drag.x = ev.clientX;
    S.drag.y = ev.clientY;

    if (S.mode === "matrix") return;
    if (S.mode === "scene") {
      orbitCam(S.cam.b, dx, dy, 0.0042);
    }
    S.dirty = true;
  }

  function onUp(ev) {
    if (!S.drag) return;
    const wasClick = !S.drag.moved;
    S.drag = null;
    if (!wasClick) return;
    const [x, y] = canvasPoint(ev);
    if (S.mode === "scene") {
      pickScene(x, y);
    } else if (S.mode === "matrix") {
      pickArcana(x, y);
    }
  }

  // Screen-space hit targets are collected while drawing, so clicking always
  // matches what the user actually sees.
  function pickScene(mx, my) {
    const sc = S.scene;
    let best = null;
    let bestScore = 1e9;
    const w = S.w, h = S.h;
    // Bodies and points the user aims at beat background lines and zones that
    // happen to be drawn over them, otherwise clicking a star reports the sign.
    const PRI = {
      sun: 0.55, earth: 0.55, heli: 0.6, body: 0.6, moon: 0.6,
      birthplace: 0.6, star: 0.7, zenith: 0.75, apex: 0.8, angle: 0.85,
      direction: 0.9, constellation: 1.15, sign: 1.3, ring: 1.4, horizon: 1.5,
      ecliptic: 1.5, belt: 1.6,
    };
    for (const p of S.picks) {
      if (!isFinite(p.x) || !isFinite(p.y) || p.x < -50 || p.x > w + 50
          || p.y < -50 || p.y > h + 50) continue;
      const d = Math.hypot(p.x - mx, p.y - my);
      if (d > p.r) continue;
      const score = d * (PRI[p.kind] || 1);
      if (score < bestScore) { bestScore = score; best = p; }
    }

    if (!best) { hidePopup(); S.selected = null; renderInfo(); S.dirty = true; return; }

    if (best.kind === "sun") {
      showPopup(mx, my, "Солнце · ☉", S.meta.planets.sun.text, "#fbbf24");
      S.selected = "sun";
    } else if (best.kind === "moon") {
      showPopup(mx, my, `Луна · ☾ ${sc.moon.phase}`, S.meta.planets.moon.text, "#e2e8f0");
      S.selected = "moon";
    } else if (best.kind === "body") {
      const p = best.body;
      if (best.key === "moon") {
        showPopup(mx, my, `Луна · ☾ ${p.phase || ""}`, S.meta.planets.moon.text, "#e2e8f0");
        S.selected = "moon";
      } else if (best.key === "sun") {
        showPopup(mx, my, "Солнце · ☉", S.meta.planets.sun.text, "#fbbf24");
        S.selected = "sun";
      } else {
        planetPopup(mx, my, p);
        S.selected = best.key;
      }
    } else if (best.kind === "heli") {
      const b = best.body;
      const au = Math.hypot(b.x, b.y, b.z);
      if (b.key === "earth") {
        showPopup(mx, my, "Земля", "Точка отсчёта. Всё небо в этой вкладке — вид "
          + "отсюда, из места вашего рождения. Вокруг Земли нарисовано кольцо "
          + "зодиака: те же знаки, что и в натальной карте, только в реальном "
          + "небе. Расстояние до Солнца: " + au.toFixed(3) + " а.е.", "#60a5fa");
      } else {
        const sign = bodySign(sc, b);
        const meta = S.meta && S.meta.planets[b.key];
        planetPopup(mx, my, Object.assign({}, b, {
          ru: b.ru, color: b.color, degree: sign[1], sign: sign[0],
          dist: au, retro: false,
        }), meta ? meta.text + `\nГелиоцентрическое расстояние: ${au.toFixed(3)} а.е.` : "");
      }
      S.selected = b.key;
    } else if (best.kind === "birthplace") {
      const p = sc.profile;
      showPopup(mx, my, "Место рождения",
        `${p.city || "город не указан"} · ${p.lat.toFixed(3)}°, ${p.lon.toFixed(3)}°.\n`
        + "Точка, с которой считается всё: горизонт, восходящий знак (ASC) и "
        + "средний небесный экватор (MC) зависят от неё. Жёлтый пульс — вы там.",
        "#fbbf24");
    } else if (best.kind === "earth") {
      showPopup(mx, my, "Земля",
        "Планета, с которой вы смотрите на небо. Синим — ночная сторона на "
        + "момент рождения, белым — дневная. Золотая метка — место рождения.",
        "#60a5fa");
    } else if (best.kind === "star") {
      showPopup(mx, my, best.star.name, best.star.text, "#bae6fd");
    } else if (best.kind === "constellation") {
      const cm = S.meta ? S.meta.constellations[best.c.id] : null;
      showPopup(mx, my, best.c.ru, cm ? cm.text : "", "#a5b4fc");
    } else if (best.kind === "sign") {
      const z = best.sign;
      const cm = S.meta ? S.meta.signs[z.sign] : null;
      const here = (S.infl && S.infl.signs.has(z.sign)) ? scLine(sc, z) : "";
      showPopup(mx, my, `${z.symbol} ${z.sign}`,
        `${z.start.toFixed(0)}°–${((z.start + 30) % 360).toFixed(0)}° эклиптики`
        + ` (знак зодиака, а не созвездие).\n`
        + (cm ? cm + "\n" : "") + here, z.color);
    } else if (best.kind === "belt") {
      showPopup(mx, my, "Пояс астероидов",
        "Область между Марсом и Юпитером (примерно 2.1–3.3 а.е.), где обращаются тысячи малых тел. "
        + "В сцене показан как разреженное кольцо точек — каждый из них отдельный астероид.", "#94a3b8");
    } else if (best.kind === "horizon") {
      popupTerm(mx, my, "horizon");
    } else if (best.kind === "ecliptic") {
      popupTerm(mx, my, "ecliptic");
    } else if (best.kind === "zenith") {
      popupTerm(mx, my, "birth");
    } else if (best.kind === "angle") {
      const label = best.label === "ASC" ? "Асцендент (ASC)" : "Середина неба (MC)";
      const text = best.label === "ASC"
        ? `Точка восхода эклиптики в момент рождения: ${best.lon.toFixed(2)}°. Определяет восходящий знак и I дом.`
        : `Кульминация эклиптики над местом рождения: ${best.lon.toFixed(2)}°. Связана с X домом, вершиной карты и внешней реализацией.`;
      showPopup(mx, my, label, text, best.color);
    } else if (best.kind === "ring") {
      popupTerm(mx, my, "zodiac");
    } else if (best.kind === "apex") {
      popupTerm(mx, my, "apex");
    } else if (best.kind === "direction") {
      // Нажатие на букву горизонта: показываем, что стояло в этом направлении
      // в момент рождения.
      const who = bodiesInAz(sc, best.az, 22);
      showPopup(mx, my, `${best.ru} · ${best.az}°`,
        "Азимут считается от севера по часовой стрелке, по настоящему горизонту"
        + " места рождения.\n" + (who ? "В этом направлении были: " + who + "."
          : "В этом секторе неба не было ни одного тела из вашей карты."),
        "#34d399");
    }
    renderInfo();
    S.dirty = true;
  }

  // which body sat in this sign at the shown moment
  function scLine(sc, z) {
    const list = [["Солнце", sc.sun], ["Луна", sc.moon]]
      .concat(sc.planets.map((p) => [p.ru, p]));
    const who = list.filter((x) => x[1].sign === z.sign).map((x) => x[0]);
    if (!who.length) return "Ни одно тело не было в этом знаке.";
    return "Здесь были: " + who.join(", ") + ".";
  }

  // Bodies whose azimuth falls inside a sector of the horizon. Azimuths come
  // from the backend, so this agrees with the letters drawn on the horizon.
  // The sector is centred on the compass point and may wrap through north.
  function bodiesInAz(sc, az, half) {
    const inSector = (b) => {
      if (b.alt === undefined || b.alt < 0) return false;
      let d = ((b.az - az) % 360 + 360) % 360;
      if (d > 180) d -= 360;
      return Math.abs(d) <= half;
    };
    const list = [["Солнце", sc.sun], ["Луна", sc.moon]]
      .concat(sc.planets.map((p) => [p.ru, p]));
    return list.filter((x) => inSector(x[1]))
      .map((x) => `${x[0]} (${x[1].alt.toFixed(0)}° над горизонтом)`)
      .join(", ");
  }

  function popupTerm(mx, my, key) {
    const t = S.meta && S.meta.terms[key];
    if (!t) return;
    showPopup(mx, my, t.title, t.text, key === "horizon" ? "#34d399"
      : key === "apex" ? "#fbbf24" : "#facc15");
  }

  function planetPopup(mx, my, p, text) {
    const meta = S.meta && S.meta.planets[p.key];
    const sign = `${p.degree.toFixed(1)}° ${p.sign}${p.retro ? " (ретро)" : ""}`;
    const dist = p.dist ? ` · ${p.dist.toFixed(2)} а.е. от Земли` : "";
    showPopup(mx, my, `${p.ru} · ${p.symbol}`,
      (text || (meta ? meta.text : "")) + `\nЗнак и градус: ${sign}${dist}`,
      p.color);
  }

  function bodySign(sc, b) {
    // heliocentric position -> ecliptic longitude -> sign
    const lon = ((Math.atan2(b.y, b.x) * R2D) % 360 + 360) % 360;
    for (const z of sc.zodiac) {
      const end = (z.start + 30) % 360;
      const inside = end > z.start
        ? lon >= z.start && lon < end
        : lon >= z.start || lon < end;
      if (inside) return [z.sign, (end > z.start ? lon - z.start : (lon + 360) - z.start)];
    }
    return ["Овен", lon];
  }

  function onWheel(ev) {
    if (!S.scene) return;
    ev.preventDefault();
    const k = Math.exp(ev.deltaY * 0.0012);
    if (S.mode === "scene") {
      // Колесо меняет расстояние камеры, а не «режим»: fov подстраивается сам.
      setZoom(S.cam.dist * k, false);
    }
    S.dirty = true;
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

  function frame() {
    S.raf = requestAnimationFrame(frame);
    if (!S.open || !S.scene) return;
    if (S.mode === "matrix" || S.mode === "scene") S.dirty = true;
    if (!S.dirty) return;
    S.dirty = false;
    if (S.mode === "scene") drawScene();
    else drawMatrix();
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

  async function open() {
    const pid = localStorage.getItem("careerlab.profile");
    if (!pid) {
      status("нет профиля", "warn");
      return;
    }
    S.canvas = $("#spaceCanvas");
    if (!S.canvas) return;
    S.ctx = S.canvas.getContext("2d");
    S.open = true;

    // deeplink: ?show=space&spaceMode=matrix&spaceArc=13&spaceZoom=system
    const q = new URLSearchParams(location.search);
    const qMode = q.get("spaceMode");
    if (qMode === "matrix" || qMode === "scene") S.mode = qMode;
    const qArc = Number(q.get("spaceArc"));
    const qZoom = q.get("spaceZoom");
    $$("#spaceModes button").forEach((b) => {
      b.classList.toggle("on", b.dataset.mode === S.mode);
    });

    const note = $("#spaceNote");
    if (note) note.textContent = MODE_NOTE[S.mode] || "";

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
    renderLegend();
    startLoop();
    S.dirty = true;

    // Дальность по deeplink — после renderTools, чтобы панель синхронизировалась
    if (qZoom) {
      applyZoomLevel(qZoom, false);
      renderHud();   // подсказка внизу говорит про текущую дальность
    }

    // show a one-time intro the first time the user opens the cosmos
    // (spaceZoom задаётся только проверками — скриншоты не должны быть закрыты плашкой)
    if (!localStorage.getItem("careerlab.spaceIntro") && !qZoom) {
      showIntro();
    }
  }

  // Первый запуск. Экран закрывается сам по кнопке и запоминается в
  // localStorage; полный справочник доступен потом по кнопке в панели.
  function showIntro() {
    const stage = S.canvas && S.canvas.parentElement;
    if (!stage || $("#spaceIntro")) return;
    const div = document.createElement("div");
    div.id = "spaceIntro";
    div.className = "spaceIntro";
    div.innerHTML = `<div class="spaceIntroCard">
      <h3>🌌 Это небо над вашим городом</h3>
      <p class="spIntroLead">Точная картина неба в минуту рождения: звёзды, планеты,
        горизонт и Земля — в одном пространстве. Три ступени, переключать их не нужно.</p>
      <div class="spIntroSteps">
        <div class="spIntroStep"><span class="spIntroNum">1</span>
          <div><b>Колёсико мыши</b> — лететь к Земле или от неё. Ближе: глобус и
            место рождения. Дальше: все орбиты Солнечной системы.</div></div>
        <div class="spIntroStep"><span class="spIntroNum">2</span>
          <div><b>Зажать мышь и вести</b> — повернуть голову в другую часть неба.</div></div>
        <div class="spIntroStep"><span class="spIntroNum">3</span>
          <div><b>Кликнуть</b> по планете, звезде или знаку — откроется карточка,
            что это было за объект.</div></div>
        <div class="spIntroStep"><span class="spIntroNum">4</span>
          <div><b>Панель вверху</b> — галочки слоёв и готовые наборы. Ничего лишнего
            можно не показывать.</div></div>
      </div>
      <p class="spIntroKid">🧒 Коротко: зелёный круг — горизонт. Внутри него всё было
        видно с земли. Жёлтое — то, что светило именно тогда.</p>
      <button id="spaceIntroBtn">Полетели</button>
    </div>`;
    stage.appendChild(div);
    const btn = $("#spaceIntroBtn");
    if (btn) {
      btn.onclick = () => {
        div.remove();
        localStorage.setItem("careerlab.spaceIntro", "1");
      };
    }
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
    const modes = $("#spaceModes");
    if (modes) {
      modes.addEventListener("click", (e) => {
        const b = e.target.closest("button[data-mode]");
        if (!b) return;
        setMode(b.dataset.mode);
      });
    }
    const c = $("#spaceCanvas");
    if (c) {
      c.addEventListener("pointerdown", onDown);
      c.addEventListener("pointermove", onMove);
      c.addEventListener("pointerup", onUp);
      c.addEventListener("pointercancel", () => { S.drag = null; });
      c.addEventListener("wheel", onWheel, { passive: false });
    }
    const info = $("#spaceInfo");
    if (info) {
      info.addEventListener("click", (e) => {
        const row = e.target.closest("[data-planet]");
        if (row) {
          S.selected = row.dataset.planet;
          renderInfo();
          S.dirty = true;
          return;
        }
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
        hidePopup();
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

  window.Space = {
    open, close, onProfile,
    // exposed for the automated checks and for debugging
    state: S,
    project: (ra, dec) => {
      const f = (S.h / 2) / Math.tan(S.cam.fov * D2R / 2);
      const b = S.cam.b || basisFor(0, 0);
      return projSphere(eqPoint(ra, dec), b, f, S.w, S.h);
    },
    // A compact snapshot for tools/check.py: what the harness cannot read from
    // the DOM because it all lives inside one canvas.
    debug: () => ({
      mode: S.mode,
      dist: Math.round(S.cam.dist * 10000) / 10000,
      fov: Math.round(S.cam.fov * 100) / 100,
      basis: S.cam.b
        ? [S.cam.b.fwd, S.cam.b.right, S.cam.b.up].map((v) =>
          v.map((n) => Math.round(n * 1000) / 1000))
        : null,
      nowMode: S.nowMode,
      layersOn: LAYERS.filter(([k]) => S.show[k]).map(([k]) => k),
      picks: S.picks.length,
      // clickable targets in screen space, so a test can aim the mouse
      pickables: S.picks
        .filter((p) => p.kind !== "horizon" && p.kind !== "ecliptic")
        .slice(0, 40)
        .map((p) => ({ x: p.x, y: p.y, r: p.r, kind: p.kind, key: p.key || "" })),
      ready: !!S.scene,
    }),
  };
})();