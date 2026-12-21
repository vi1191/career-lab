// Career Lab — Космос tab.
//
// Two views of the same real sky, built on three.js from one server payload:
//
//   «Система»   — heliocentric: Sun, eight planets, Pluto, the Moon, real
//                 textures, orbits sampled from the same JPL elements the
//                 rest of the app uses, plus 820 catalogue stars and the
//                 constellation figures wrapped on a sky sphere.
//   «Моё небо»  — the actual sky over the birth place at the birth moment:
//                 horizon ring, altitude circles, every star and planet at
//                 its true altitude/azimuth, with what shone at birth lit up.
//
// Clicking any body flies the camera to it and opens a card that a child and
// an adult can both read. No libraries beyond three.js; no network beyond the
// local API.
(function () {
  "use strict";

  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const esc = (s) => String(s ?? "").replace(/[&<>"]/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

  const TAU = Math.PI * 2;
  const D2R = Math.PI / 180;
  // Mean obliquity of the ecliptic (J2000). The whole scene is equatorial, so
  // the planetary system is tilted by this angle inside it.
  const OBLIQUITY = 23.4393;
  // Distances in the scene are linear (see core/cosmos_data.SCENE_SCALE), so
  // Neptune sits ~10 000 units out and Pluto ~13 500. The star sphere has to
  // clear all of that, otherwise the outer planets render outside the sky.
  const R_SKY = 40000;          // radius of the star sphere, scene units
  const AU = 1;                // positions arrive in AU, scaled by the server

  // Two framing presets. A linear scale spans 65x from Mercury to Neptune, so
  // one fixed camera cannot show both; the user switches between the two views
  // instead of the scene lying about its proportions.
  const VIEW_INNER = 1300;      // Mercury..Mars fill the frame
  const VIEW_FULL = 24000;      // out to Neptune
  const DIST_MIN = 12;
  const DIST_MAX = 70000;

  const MONTHS = ["января", "февраля", "марта", "апреля", "мая", "июня",
    "июля", "августа", "сентября", "октября", "ноября", "декабря"];

  const S = {
    profileId: null,
    // Анкета гостя (предпросмотр, state.guestProfile): её дата и место
    // рождения нужны небу до регистрации. null — гость без анкеты.
    guestBirth: null,
    data: null,          // /api/cosmos payload
    sky: null,           // /api/sky payload (stars + figures), cached
    mode: "system",      // "system" | "sky"
    open: false,
    ready: false,
    // Номер последнего запроса «построй небо». Растёт на каждом open/goToDate;
    // ответ сервера применяется, только если номер не изменился.
    _seq: 0,
    // Какой день показывать. null — момент рождения.
    viewDate: null,
    viewTime: null,
    glide: null,         // анимация переезда планет на новую дату
    focus: null,         // body key the camera is locked to
    fitDist: false,      // auto-framing on a focus; the wheel clears it
    showOrbits: true,
    showFlow: false,
    showLabels: true,
    // На телефоне подписи звёзд и фигуры созвездий идут выключенными: на
    // узком экране они наезжают друг на друга и на названия планет, и
    // вместо неба получается стена текста. Включить можно теми же кнопками.
    showConst: window.innerWidth >= 700,
    showStarNames: window.innerWidth >= 700,
    sel: null,           // key of the open card
    // three.js
    renderer: null, scene: null, camera: null, raf: 0,
    cam: { theta: 0.9, phi: 1.05, dist: VIEW_INNER, target: null },
    frame: "inner",        // "inner" (Mercury..Mars) | "full" (to Neptune)
    drag: null,
    pickables: [],
    objs: {},            // key -> {group, mesh, halo, label, ...}
    labelLayer: null,
    clock: 0,
  };

  // ---------------------------------------------------------------- utils

  function fmtDate(iso) {
    const p = String(iso || "").split("-");
    if (p.length !== 3) return iso || "";
    return `${Number(p[2])} ${MONTHS[Number(p[1]) - 1]} ${p[0]}`;
  }

  function num(v, digits = 0) {
    if (v === null || v === undefined || Number.isNaN(v)) return "—";
    return Number(v).toLocaleString("ru-RU", {
      minimumFractionDigits: digits, maximumFractionDigits: digits });
  }

  // Ecliptic (AU) -> three.js scene position. The ecliptic plane becomes the
  // XZ plane so "up" is ecliptic north, which is what the camera expects.
  function eclToScene(x, y, z, k) {
    return { x: x * k, y: (z || 0) * k, z: -y * k };
  }

  // RA/Dec (degrees) -> unit vector on the star sphere, same convention.
  // Every component must carry the radius: when Z was left un-scaled the whole
  // celestial sphere collapsed into the XY plane, which is exactly what made
  // the sky read as a flat disc of stars.
  function radecToVec(ra, dec, r) {
    const a = ra * D2R, d = dec * D2R;
    const cd = Math.cos(d);
    return new THREE.Vector3(cd * Math.cos(a) * r, Math.sin(d) * r, -cd * Math.sin(a) * r);
  }

  // RA/Dec + LST + latitude -> altitude/azimuth, degrees. Mirrors the server's
  // _altaz_from_ra so the dome and the payload agree to the last decimal.
  function altaz(ra, dec, lst, lat) {
    const H = (lst - ra) * D2R;
    const d = dec * D2R, phi = lat * D2R;
    const alt = Math.asin(Math.sin(d) * Math.sin(phi)
      + Math.cos(d) * Math.cos(phi) * Math.cos(H));
    const az = Math.atan2(Math.sin(H),
      Math.cos(H) * Math.sin(phi) - Math.tan(d) * Math.cos(phi));
    return { alt: alt / D2R, az: ((az / D2R) + 180 + 360) % 360 };
  }

  // Alt/Az -> a point on the observation dome (used only in the sky view).
  function azaltToScene(alt, az, r) {
    const a = (az - 90) * D2R;      // 0° = north at -Z, 90° = east at +X
    const h = Math.sin(alt * D2R) * r;
    const flat = Math.cos(alt * D2R) * r;
    return new THREE.Vector3(Math.cos(a) * flat, h, Math.sin(a) * flat);
  }

  function bodyByKey(key) {
    return (S.data && S.data.bodies || []).find((b) => b.key === key) || null;
  }

  function loadTexture(url) {
    if (!url) return null;
    if (!S._tex) S._tex = {};
    if (S._tex[url] !== undefined) return S._tex[url];
    const tex = new THREE.TextureLoader().load(url, (t) => {
      t.colorSpace = THREE.SRGBColorSpace;
      t.anisotropy = 4;
      S.dirty = true;
    }, undefined, () => { S._tex[url] = null; S.dirty = true; });
    S._tex[url] = tex;
    return tex;
  }

  async function apiGet(url) {
    const r = await fetch(url);
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || r.statusText);
    return r.json();
  }

  async function ensureData() {
    const q = [];
    const gb = S.guestBirth;
    // Какой день показывать: null — момент рождения (или «сейчас», если
    // анкеты нет).
    let d = S.viewDate, t = S.viewTime;
    if (S.profileId) {
      q.push(`profile=${encodeURIComponent(S.profileId)}`);
      if (d) q.push(`date=${encodeURIComponent(d)}`);
      if (t) q.push(`time=${encodeURIComponent(t)}`);
    } else if (gb) {
      // Гость с анкетой (предпросмотр): это его день и место рождения,
      // просто ещё не сохранённые. Сервер строит небо рождения по этим
      // данным — метка «Вы родились здесь» стоит на его городе.
      q.push("birth=1");
      q.push(`name=${encodeURIComponent(gb.name || "")}`);
      q.push(`date=${encodeURIComponent(d || gb.date || "")}`);
      q.push(`time=${encodeURIComponent(t || gb.time || "12:00")}`);
      q.push(`place=${encodeURIComponent(gb.place || "")}`);
      q.push(`lat=${gb.lat}`);
      q.push(`lon=${gb.lon}`);
      q.push(`utc=${gb.utc}`);
    } else {
      // Гость без анкеты: «Космос» открыт всем и сразу, но это небо на
      // сейчас — без метки рождения и фраз про «ваше место рождения».
      const now = new Date();
      const pad = (n) => String(n).padStart(2, "0");
      const today = `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
      q.push(`date=${encodeURIComponent(d || today)}`);
      q.push(`time=${encodeURIComponent(t || `${pad(now.getHours())}:${pad(now.getMinutes())}`)}`);
    }
    const [cosmos, sky] = await Promise.all([
      apiGet(`/api/cosmos?${q.join("&")}`),
      S.sky ? Promise.resolve(S.sky) : apiGet("/api/sky"),
    ]);
    S.data = cosmos;
    S.sky = sky;
  }

  // ------------------------------------------------------------- scene init

  function initScene() {
    if (S.renderer) return;

    const canvas = $("#cosmosCanvas");
    const stage = $("#cosmosStage");

    // A linear scene spans from 12 units (close on a planet) to 70 000 (the
    // whole system). A plain depth buffer cannot resolve both, so the depth is
    // logarithmic; without it the orbit lines flicker over each other.
    const renderer = new THREE.WebGLRenderer({
      canvas, antialias: true, alpha: false, powerPreference: "high-performance",
      logarithmicDepthBuffer: true,
    });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(stage.clientWidth, stage.clientHeight, false);
    renderer.setClearColor(0x03050c, 1);
    S.renderer = renderer;

    const scene = new THREE.Scene();
    S.scene = scene;

    const camera = new THREE.PerspectiveCamera(
      48, stage.clientWidth / Math.max(1, stage.clientHeight), 0.05, 200000);
    camera.position.set(0, 120, 240);
    S.camera = camera;
    cam.target = new THREE.Vector3(0, 0, 0);

    // The Sun is the only real light. Ambient is deliberately low: with a high
    // fill the night side of a planet comes back grey and every body reads as
    // a flat sticker. A dark night side is what makes them look like spheres.
    scene.add(new THREE.AmbientLight(0x2a3a58, 0.45));
    scene.add(new THREE.HemisphereLight(0x33507f, 0x11141c, 0.22));
    const sunLight = new THREE.PointLight(0xfff2d0, 3.4, 0, 0);
    sunLight.position.set(0, 0, 0);
    scene.add(sunLight);

    // The star sphere itself is drawn as points, but a very faint skybox
    // texture gives the background depth instead of flat black.
    const milky = loadTexture("textures/2k_stars_milky_way.jpg");
    if (milky) {
      const bg = new THREE.Mesh(
        new THREE.SphereGeometry(R_SKY * 1.6, 32, 24),
        new THREE.MeshBasicMaterial({
          map: milky, side: THREE.BackSide, color: 0x93a3c8,
          depthWrite: false, transparent: true, opacity: 0.85,
        }));
      scene.add(bg);
      S.bg = bg;
    }

    S.labelLayer = $("#cosmosStage");

    // Привязки ввода и наблюдатель размера живут на элементе сцены, а он не
    // пересоздаётся. При повторном входе (смена даты, другого профиля)
    // привязывать заново нельзя: слушателей становилось по два-три, и колесо
    // приближало вдвое быстрее, а клавиши срабатывали дважды.
    if (!S._bound) {
      S._bound = true;
      const ro = new ResizeObserver(() => resize());
      ro.observe(stage);
      bindPointer();
      // Цикл отрисовки тоже один: каждый повторный вход (teardown → initScene
      // при смене даты) запускал ещё одну цепочку requestAnimationFrame, и
      // кадр отрисовывался дважды, втрое…
      animate();
    }
  }

  function resize() {
    const stage = $("#cosmosStage");
    if (!S.renderer || !stage) return;
    const w = Math.max(1, stage.clientWidth), h = Math.max(1, stage.clientHeight);
    S.renderer.setSize(w, h, false);
    S.camera.aspect = w / h;
    S.camera.updateProjectionMatrix();
  }

  // ------------------------------------------------------------- system view

  function buildSystem() {
    const root = new THREE.Group();
    root.name = "system";
    S.scene.add(root);
    S.systemRoot = root;
    // Place the system in the equatorial frame so the star sphere (which is
    // already equatorial) and the planetary system share one coordinate system.
    root.rotation.x = OBLIQUITY * D2R;

    const bodies = S.data.bodies || [];
    const scale = S.data.scale || { sun_radius: 7 };

    for (const b of bodies) {
      const g = new THREE.Group();
      g.name = "body-" + b.key;

      const sc = b.scene || {};
      const radius = Math.max(0.12, sc.radius || 0.5);
      let mesh;

      if (b.key === "sun") {
        const tex = loadTexture(sc.texture);
        mesh = new THREE.Mesh(
          new THREE.SphereGeometry(radius, 64, 48),
          new THREE.MeshBasicMaterial({ map: tex, color: 0xffffff }));
        // A second, larger transparent shell makes the corona.
        const corona = new THREE.Mesh(
          new THREE.SphereGeometry(radius * 1.35, 48, 32),
          new THREE.MeshBasicMaterial({
            color: 0xffcf6a, transparent: true, opacity: 0.18,
            side: THREE.BackSide, depthWrite: false, blending: THREE.AdditiveBlending,
          }));
        g.add(corona);
        const glowSprite = makeGlow(radius * 9, 0xffb347, 0.55);
        g.add(glowSprite);
      } else if (sc.texture) {
        const tex = loadTexture(sc.texture);
        const mat = new THREE.MeshStandardMaterial({
          map: tex, roughness: 0.92, metalness: 0.0,
        });
        mesh = new THREE.Mesh(new THREE.SphereGeometry(radius, 64, 48), mat);
        // Axial tilt, applied to the spinning ball only so the rings and the
        // clouds stay in the planet's equatorial frame.
        mesh.rotation.z = (sc.tilt || 0) * D2R;
      } else {
        // Pluto and any texture-less body: a shaded grey sphere, still real.
        mesh = new THREE.Mesh(
          new THREE.SphereGeometry(radius, 40, 28),
          new THREE.MeshStandardMaterial({ color: 0x9a8fb0, roughness: 1 }));
      }
      mesh.name = "ball-" + b.key;
      g.add(mesh);

      // A beacon keeps the body findable at any zoom. At a true linear scale
      // Mercury is a third of a pixel wide from the overview camera, so
      // without this the scene is a set of empty orbit rings. The sprite is
      // sized in animate() to a constant screen diameter, and never grows
      // past a fraction of its orbit so it cannot swallow its neighbours.
      const beacon = makeGlow(radius * 2.4, new THREE.Color(b.color || "#ffffff"), 0.95);
      beacon.name = "beacon-" + b.key;
      g.add(beacon);

      // Облака намеренно НЕ рисуем. Слой двигался, и метка места рождения
      // оказывалась то под облаком, то под просветом — человек искал свой
      // город и видел, что отметка мигает. Плюс сфера облаков чуть больше
      // шара, то есть буквально закрывала метку. Земля остаётся с текстурой
      // материков и океанов: этого достаточно, чтобы узнать планету.
      // Ночные огни городов тоже не рисуем — по той же причине: жёлтое
      // свечение покрывало Евразию, и голубая точка в нём тонула.

      // Atmosphere rim: a slightly larger additive shell reads as air.
      if (sc.atmosphere) {
        const col = sc.atmosphere === "earth" ? 0x4a9eff
          : sc.atmosphere === "venus" ? 0xffd27a : 0x88aaff;
        const atmo = new THREE.Mesh(
          new THREE.SphereGeometry(radius * 1.045, 48, 32),
          new THREE.MeshBasicMaterial({
            color: col, transparent: true, opacity: 0.16,
            side: THREE.BackSide, depthWrite: false, blending: THREE.AdditiveBlending,
          }));
        g.add(atmo);
      }

      // Rings (Saturn, Uranus).
      if (sc.ring) {
        const inner = radius * (sc.ring.inner || 1.3);
        const outer = radius * (sc.ring.outer || 2.2);
        const ringGeo = new THREE.RingGeometry(inner, outer, 128, 1);
        // Remap UVs so a 1-D ring texture wraps radially instead of around.
        const pos = ringGeo.attributes.position;
        const uv = ringGeo.attributes.uv;
        const v3 = new THREE.Vector3();
        for (let i = 0; i < pos.count; i++) {
          v3.fromBufferAttribute(pos, i);
          const r = v3.length();
          const t = (r - inner) / (outer - inner);
          uv.setXY(i, t, 0.5);
        }
        const ringTex = sc.ring.texture ? loadTexture(sc.ring.texture) : null;
        const ringMat = ringTex
          ? new THREE.MeshBasicMaterial({
              map: ringTex, side: THREE.DoubleSide, transparent: true,
              opacity: 0.95, depthWrite: false })
          : new THREE.MeshBasicMaterial({
              color: 0xbfd6ff, side: THREE.DoubleSide, transparent: true,
              opacity: 0.25, depthWrite: false });
        const ring = new THREE.Mesh(ringGeo, ringMat);
        ring.rotation.x = Math.PI / 2;
        ring.rotation.z = (sc.tilt || 0) * D2R;
        g.add(ring);
      }

      // Orbit line: sampled from the server's true elements, then squashed by
      // the same non-linear orbit compression as the body itself.
      if (b.key !== "sun" && Array.isArray(b.orbit_points) && b.orbit_points.length) {
        const pts = [];
        for (const p of b.orbit_points) {
          const au = Math.sqrt(p[0] * p[0] + p[1] * p[1] + p[2] * p[2]);
          const k = orbitScaleFor(au);
          pts.push(eclToScene(p[0], p[1], p[2], k));
        }
        const geo = new THREE.BufferGeometry().setFromPoints(
          pts.map((p) => new THREE.Vector3(p.x, p.y, p.z)));
        const line = new THREE.Line(geo, new THREE.LineBasicMaterial({
          color: 0x2c4a78, transparent: true, opacity: 0.55 }));
        line.name = "orbit-" + b.key;
        root.add(line);
        S.objs[b.key] = S.objs[b.key] || {};
        S.objs[b.key].orbit = line;
      }

      // Position: Earth is the origin of the "you are here" marker, the Moon
      // rides with the Earth, everything else sits at its true heliocentric
      // place compressed by orbitScaleFor().
      g.userData.key = b.key;
      g.userData.radius = radius;
      g.userData.body = b;
      root.add(g);
      S.objs[b.key] = Object.assign(S.objs[b.key] || {}, {
        group: g, mesh, radius, body: b, beacon,
      });
      S.pickables.push(mesh);
      mesh.userData.key = b.key;

      if (b.key !== "sun") {
        const au = Math.sqrt(b.pos[0] ** 2 + b.pos[1] ** 2 + b.pos[2] ** 2);
        // The Moon's `pos` is geocentric (in AU), so place it relative to
        // the Earth's scene position, scaled to the drawn orbit ring.
        if (b.key === "moon" && S.objs.earth) {
          const ep = S.objs.earth.group.position;
          const geoLen = Math.sqrt(b.pos[0] ** 2 + b.pos[1] ** 2 + b.pos[2] ** 2);
          const scale = geoLen > 1e-10 ? 2.4 / geoLen : 2.4;
          g.position.set(
            ep.x + b.pos[0] * scale,
            ep.y + b.pos[2] * scale,
            ep.z - b.pos[1] * scale);
        } else {
          const r = eclToScene(b.pos[0], b.pos[1], b.pos[2], 1);
          const k = orbitScaleFor(au);
          g.position.set(r.x * k, r.y * k, r.z * k);
        }
        // Distance from the Sun, kept for the beacon cap below.
        S.objs[b.key].orbitR = g.position.length();
      }
    }

    // The Moon's own orbit around the Earth, drawn as a small circle.
    const moon = S.objs.moon;
    if (moon && S.objs.earth) {
      const earthPos = S.objs.earth.group.position.clone();
      const ring = new THREE.Line(
        new THREE.BufferGeometry().setFromPoints(
          Array.from({ length: 65 }, (_, i) => {
            const a = TAU * i / 64;
            return new THREE.Vector3(Math.cos(a) * 2.4, 0, Math.sin(a) * 2.4)
              .add(earthPos);
          })),
        new THREE.LineBasicMaterial({ color: 0x3b5b8a, transparent: true, opacity: 0.45 }));
      S.systemRoot.add(ring);
      S.objs.moon.orbit = ring;
      S.moonOrbit = ring;
    }

    buildStarField();
    buildConstellations();
    buildFire();
    buildZodiacBand();
    buildSpaceLabels();
    buildGalacticFlow();
    buildBirthMarks();
  }

  // AU -> scene units, matching core/cosmos_data.orbit_scene. The law is
  // linear, which is what keeps every drawn direction equal to the RA/Dec the
  // console prints.
  function orbitScaleFor(au) {
    const s = S.data.scale || { orbit_k: 34, orbit_pow: 0.45 };
    const k = s.orbit_k * Math.pow(Math.max(au, 1e-4), s.orbit_pow);
    return k / Math.max(au, 1e-4);   // multiplier for a vector of length au
  }

  // --------------------------------------------------------- beacon sizing
  //
  // Distances are linear, so from the overview camera Mercury is a third of a
  // pixel across. Each body therefore carries a glow sprite whose world size
  // is recomputed every frame to hold a constant screen diameter: the planet
  // stays exactly where the sky says it is, but it stays findable. The sprite
  // is capped against the body's own orbit so a marker cannot outgrow the ring
  // it marks.
  const BEACON_PX = 11;
  const _bev = new THREE.Vector3();

  function updateBeacons() {
    const stage = $("#cosmosStage");
    const h = stage && stage.clientHeight;
    if (!h) return;
    const tanHalf = Math.tan(S.camera.fov * D2R / 2);
    for (const key of Object.keys(S.objs)) {
      const o = S.objs[key];
      if (!o.beacon || !o.group) continue;
      o.group.getWorldPosition(_bev);
      const d = _bev.distanceTo(S.camera.position);
      const want = 2 * d * Math.tan((BEACON_PX / h) * tanHalf);
      const cap = key === "sun" ? 300
        : Math.max(o.radius * 3, (o.orbitR || 300) * 0.3);
      const s = Math.max(o.radius * 2.4, Math.min(want, cap));
      o.beacon.scale.set(s, s, 1);
    }
  }

  // Star sprites follow the same rule as the planet beacons: a world size
  // recomputed every frame so the sprite holds a constant screen diameter.
  // Without it a named star was a third of a pixel wide from the overview
  // camera, which is why «в системе не все звёзды видны».
  function updateStarSprites() {
    if (!S.starSprites || !S.camera) return;
    const stage = $("#cosmosStage");
    const h = stage && stage.clientHeight;
    if (!h) return;
    const tanHalf = Math.tan(S.camera.fov * D2R / 2);
    for (const sp of S.starSprites) {
      const d = sp.position.distanceTo(S.camera.position);
      const px = sp.userData.px || 10;
      const s = 2 * d * Math.tan((px / h) * tanHalf);
      sp.scale.set(s, s, 1);
    }
  }

  // ------------------------------------------------------- переезд планет
  //
  // Смена даты пересобирает сцену, и без анимации планеты просто оказываются
  // в других местах — глаз не успевает заметить, что вообще что-то произошло.
  // Поэтому после пересборки каждая планета стартует там, где стояла, и за
  // полторы секунды переезжает на новое место по дуге. Орбиты при этом стоят:
  // за месяцы и годы эллипс почти не меняется, и именно неподвижная орбита
  // делает движение планеты по ней читаемым.
  const GLIDE_SEC = 1.6;
  const glideEase = (u) => (u < 0.5 ? 4 * u * u * u
    : 1 - Math.pow(-2 * u + 2, 3) / 2);

  function capturePositions() {
    const out = {};
    for (const key of Object.keys(S.objs)) {
      const o = S.objs[key];
      if (o && o.group) out[key] = o.group.position.clone();
    }
    return out;
  }

  function startGlide(from) {
    const items = [];
    for (const key of Object.keys(S.objs)) {
      const o = S.objs[key];
      if (!o || !o.group || !from[key]) continue;
      const to = o.group.position.clone();
      if (to.distanceToSquared(from[key]) < 1e-8) continue;
      items.push({ g: o.group, from: from[key], to });
      o.group.position.copy(from[key]);
    }
    if (!items.length) return;
    S.glide = { t0: S.clock, items };
  }

  function glideStep() {
    const gl = S.glide;
    if (!gl) return;
    const u = Math.min(1, (S.clock - gl.t0) / GLIDE_SEC);
    const e = glideEase(u);
    for (const it of gl.items) it.g.position.lerpVectors(it.from, it.to, e);
    if (u >= 1) S.glide = null;
  }

  // ---------------------------------------------------- birth marker sizing
  //
  // Метка места рождения — знак, а не объект: настоящий город из космоса не
  // виден вовсе. Поэтому размер задаётся в пикселях экрана (как у маяков
  // планет), но с жёстким потолком: метка никогда не бывает крупнее половины
  // видимого диаметра Земли. Раньше масштаб был задан в единицах сцены
  // (0.34 при радиусе Земли 1.0), и на общем виде горелое пятно закрывало
  // четверть планеты — look-alike «огромного огонька» из отзыва.
  const FIRE_PX = 18;
  const _fp = new THREE.Vector3();
  const _ep = new THREE.Vector3();

  function updateFire() {
    if (!S.fire || !S.objs.earth) return;
    const stage = $("#cosmosStage");
    const h = stage && stage.clientHeight;
    if (!h) return;
    const tanHalf = Math.tan(S.camera.fov * D2R / 2);
    S.fire.getWorldPosition(_fp);
    S.objs.earth.group.getWorldPosition(_ep);
    const d = _fp.distanceTo(S.camera.position);
    // Сколько пикселей занимает сама Земля — дальше всего метка расти не должна.
    const earthPx = S.objs.earth.radius * h
      / (Math.max(1e-6, _ep.distanceTo(S.camera.position)) * tanHalf);
    // Метка — не больше 35 % видимого диаметра Земли. Нижнего порога нет
    // намеренно: когда Земля сама занимает полтора пикселя, «видимая метка»
    // была бы больше планеты, и на общем виде опять горело бы пятно. Кто хочет
    // увидеть место рождения — приближается к Земле, и там метка читается.
    const px = Math.min(FIRE_PX, earthPx * 0.35);
    const s = 2 * d * Math.tan((px / h) * tanHalf);
    S.fire.scale.set(s, s, 1);
  }

  // ------------------------------------------------------- label occlusion
  //
  // Названия звёзд и планет — обычные HTML-элементы поверх canvas, буфер глубины
  // их не видит. Поэтому название звезды дорисовывалось прямо поверх Юпитера:
  // для глаз это выглядело так, будто планета просвечивает. Для каждой планеты
  // считаем её диск на экране и прячем метки, которые в него попали. Шар
  // выпуклый, поэтому на экране он всегда круг — этого достаточно.
  const _od = new THREE.Vector3();

  function planetDiscs() {
    if (!S.systemRoot || !S.systemRoot.visible || !S.camera) return [];
    const stage = $("#cosmosStage");
    const h = stage && stage.clientHeight;
    if (!h) return [];
    const w = stage.clientWidth;
    const tanHalf = Math.tan(S.camera.fov * D2R / 2);
    const out = [];
    for (const key of Object.keys(S.objs)) {
      const o = S.objs[key];
      if (!o || !o.group || !o.radius) continue;
      o.group.getWorldPosition(_od);
      const d = _od.distanceTo(S.camera.position);
      if (d < 1e-6) continue;
      const v = _od.clone().project(S.camera);
      if (v.z > 1) continue;
      const rpx = o.radius * 1.1 * h / (2 * d * tanHalf);
      if (rpx < 4) continue;        // меньше пикселя — перекрывать нечего
      out.push({ key, x: (v.x * 0.5 + 0.5) * w, y: (-v.y * 0.5 + 0.5) * h,
                 r: rpx });
    }
    return out;
  }

  // Попал ли прямоугольник метки под диск хотя бы одной планеты. Своя планета
  // исключается: её собственная подпись стоит над ней и прятать её нельзя.
  function covered(box, discs, selfKey) {
    for (const p of discs) {
      if (p.key === selfKey) continue;
      const cx = Math.max(box.x0, Math.min(p.x, box.x1));
      const cy = Math.max(box.y0, Math.min(p.y, box.y1));
      if ((cx - p.x) ** 2 + (cy - p.y) ** 2 < p.r * p.r) return true;
    }
    return false;
  }

  function makeGlow(size, color, opacity) {
    const c = document.createElement("canvas");
    c.width = c.height = 128;
    const ctx = c.getContext("2d");
    const g = ctx.createRadialGradient(64, 64, 0, 64, 64, 64);
      g.addColorStop(0, "rgba(255,255,255,1)");
      g.addColorStop(0.15, "rgba(255,255,255,0.9)");
      g.addColorStop(0.4, "rgba(255,240,200,0.6)");
      g.addColorStop(1, "rgba(255,180,80,0)");
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, 128, 128);
    const tex = new THREE.CanvasTexture(c);
    const sprite = new THREE.Sprite(new THREE.SpriteMaterial({
      map: tex, color, transparent: true, opacity,
      blending: THREE.AdditiveBlending, depthWrite: false,
    }));
    sprite.scale.set(size, size, 1);
    return sprite;
  }

  // ------------------------------------------------------------ star sphere

  function buildStarField() {
    if (S.starPoints) return;
    const stars = (S.sky && S.sky.stars) || [];
    const n = stars.length;
    if (!n) return;

    const pos = new Float32Array(n * 3);
    const col = new Float32Array(n * 3);
    const size = new Float32Array(n);
    const c = new THREE.Color();

    stars.forEach((s, i) => {
      const v = radecToVec(s.ra, s.dec, R_SKY);
      pos[i * 3] = v.x; pos[i * 3 + 1] = v.y; pos[i * 3 + 2] = v.z;
      c.set(s.color || "#cfe4ff");
      // Slightly desaturate so the field reads as sky, not as a Christmas tree.
      col[i * 3] = c.r * 0.95 + 0.05;
      col[i * 3 + 1] = c.g * 0.95 + 0.05;
      col[i * 3 + 2] = c.b * 0.95 + 0.05;
      // Brightness follows magnitude: Sirius ≈ 9 px, mag 4.6 ≈ 1.6 px.
      size[i] = Math.max(1.4, 9.2 - (s.mag + 1.5) * 1.55);
      s._sceneIndex = i;
    });

    const geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.BufferAttribute(pos, 3));
    geo.setAttribute("color", new THREE.BufferAttribute(col, 3));
    geo.setAttribute("aSize", new THREE.BufferAttribute(size, 1));

    const mat = new THREE.ShaderMaterial({
      uniforms: { uPixel: { value: Math.min(window.devicePixelRatio || 1, 2) } },
      vertexShader: `
        uniform float uPixel;
        attribute float aSize;
        varying vec3 vColor;
        void main() {
          vColor = color;
          vec4 mv = modelViewMatrix * vec4(position, 1.0);
          // Stars are on a sphere at infinity: constant screen size so they
          // don't shrink when you zoom in on a planet.  The floor is 2 px,
          // not 1.2: a one-pixel additive dot is simply not there for the eye,
          // and the catalogue stopped looking like a sky.
          gl_PointSize = clamp(aSize * uPixel * 1.35, 2.0, 16.0);
          gl_Position = projectionMatrix * mv;
        }`,
      fragmentShader: `
        varying vec3 vColor;
        void main() {
          vec2 d = gl_PointCoord - vec2(0.5);
          float r = length(d);
          if (r > 0.5) discard;
          float a = smoothstep(0.5, 0.05, r);
          gl_FragColor = vec4(vColor, a);
        }`,
      transparent: true, depthWrite: false, vertexColors: true,
      blending: THREE.AdditiveBlending,
    });

    const points = new THREE.Points(geo, mat);
    points.name = "stars";
    points.frustumCulled = false;
    S.scene.add(points);
    S.starPoints = points;

    // The whole catalogue is pickable through this cloud, not only the
    // handful of stars that got a sprite: pickStar() maps a ray hit back to
    // the star index, so «нажми на любую звезду» is literally true.
    S.starCloud = points;

    // Named bright stars get a real clickable sprite so «нажми на звезду»
    // works: a Points cloud alone cannot be picked reliably at this size.
    const named = stars.filter((s) => s.mag <= 2.6).slice(0, 90);
    S.starSprites = [];
    for (const s of named) {
      const v = radecToVec(s.ra, s.dec, R_SKY * 0.985);
      const sprite = new THREE.Sprite(new THREE.SpriteMaterial({
        map: starSpriteTexture(), color: new THREE.Color(s.color || "#dfeaff"),
        transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
        opacity: Math.min(1, 0.55 + (3.2 - s.mag) * 0.22),
      }));
      const k = Math.max(9, 26 - s.mag * 6);
      sprite.scale.set(k, k, 1);
      sprite.position.copy(v);
      // Desired screen diameter in pixels; updateStarSprites() turns this into
      // a world scale every frame, so a named star stays findable at any zoom.
      sprite.userData.px = Math.max(9, 22 - s.mag * 4);
      sprite.userData.key = "star:" + s.id;
      sprite.userData.star = s;
      S.scene.add(sprite);
      S.starSprites.push(sprite);
      S.pickables.push(sprite);
    }
  }

  let _starTex = null;
  function starSpriteTexture() {
    if (_starTex) return _starTex;
    const c = document.createElement("canvas");
    c.width = c.height = 64;
    const ctx = c.getContext("2d");
    const g = ctx.createRadialGradient(32, 32, 0, 32, 32, 32);
    g.addColorStop(0, "rgba(255,255,255,1)");
    g.addColorStop(0.18, "rgba(255,255,255,0.92)");
    g.addColorStop(0.42, "rgba(190,215,255,0.28)");
    g.addColorStop(1, "rgba(120,160,255,0)");
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, 64, 64);
    _starTex = new THREE.CanvasTexture(c);
    return _starTex;
  }

  // -------------------------------------------------------- constellations

  // A thick line mesh: WebGL clamps linewidth to 1 px, so a "constellation
  // figure" drawn with THREE.LineSegments is invisible on a bright sky.
  // Each segment becomes a thin quad facing the camera. The width is in
  // world units, so it stays constant relative to the dome.
  const _segDir = new THREE.Vector3();
  const _segSide = new THREE.Vector3();
  const _segUp = new THREE.Vector3();
  function thickLineMesh(points, color, opacity, width) {
    const pos = [], col = [], idx = [];
    const c = new THREE.Color(color);
    for (let i = 0; i < points.length - 1; i += 2) {
      const a = points[i], b = points[i + 1];
      _segDir.subVectors(b, a);
      // Perpendicular to the segment AND to the local sphere normal, so the
      // strip lies in the tangent plane and is seen face-on from the dome's
      // centre — which is exactly where the camera sits.
      _segUp.addVectors(a, b).normalize();
      _segSide.crossVectors(_segDir, _segUp);
      if (_segSide.lengthSq() < 1e-8) _segSide.set(1, 0, 0);
      _segSide.normalize().multiplyScalar(width * 0.5);
      const n = pos.length / 3;
      pos.push(
        a.x - _segSide.x, a.y - _segSide.y, a.z - _segSide.z,
        a.x + _segSide.x, a.y + _segSide.y, a.z + _segSide.z,
        b.x - _segSide.x, b.y - _segSide.y, b.z - _segSide.z,
        b.x + _segSide.x, b.y + _segSide.y, b.z + _segSide.z);
      for (let k = 0; k < 4; k++) col.push(c.r, c.g, c.b);
      idx.push(n, n + 1, n + 2, n + 1, n + 3, n + 2);
    }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
    geo.setAttribute("color", new THREE.Float32BufferAttribute(col, 3));
    geo.setIndex(idx);
    return new THREE.Mesh(geo, new THREE.MeshBasicMaterial({
      color, transparent: true, opacity, depthWrite: false,
      side: THREE.DoubleSide,
    }));  }

  function buildConstellations() {
    if (S.constGroup) return;
    const group = new THREE.Group();
    group.name = "constellations";
    S.scene.add(group);
    S.constGroup = group;

    const stars = (S.sky && S.sky.stars) || [];
    const byId = {};
    for (const s of stars) byId[s.id] = s;

    const posOf = (ra, dec) => radecToVec(ra, dec, R_SKY * 0.98);
    // Every figure vertex gets a dot. The star catalogue stops at magnitude
    // 4.6, so a line whose corners were fainter than that had no visible star
    // at its ends: the figure read as a wireframe floating in nothing. The
    // dots come straight from the figure data, so a constellation always has
    // its stars marked, catalogue or not.
    const seen = new Set();
    const vpos = [];
    const addVertex = (ra, dec) => {
      const k = ra.toFixed(2) + ":" + dec.toFixed(2);
      if (seen.has(k)) return;
      seen.add(k);
      const v = posOf(ra, dec);
      vpos.push(v.x, v.y, v.z);
    };
    // The figure data carries coordinates directly, so a line is drawn even
    // where the exact star is not in our magnitude-limited subset.
    for (const con of (S.sky && S.sky.constellations) || []) {
      const pts = [];
      for (const seg of con.lines) {
        for (let i = 0; i < seg.length - 1; i++) {
          addVertex(seg[i][0], seg[i][1]);
          const a = posOf(seg[i][0], seg[i][1]);
          const b = posOf(seg[i + 1][0], seg[i + 1][1]);
          pts.push(a, b);
        }
        addVertex(seg[seg.length - 1][0], seg[seg.length - 1][1]);
      }
      if (!pts.length) continue;
      const col = con.zodiac ? 0xffb84d : 0x5f86c8;
      const line = thickLineMesh(pts, col, con.zodiac ? 0.5 : 0.38, R_SKY * 0.0009);
      line.renderOrder = 1;
      line.userData.con = con;
      line.userData.key = "con:" + con.key;
      group.add(line);
      S.pickables.push(line);
    }

    if (vpos.length) {
      const vgeo = new THREE.BufferGeometry();
      vgeo.setAttribute("position", new THREE.BufferAttribute(new Float32Array(vpos), 3));
      // sizeAttenuation off: a vertex star is a mark, not a light source, so
      // it keeps the same 2.6 px whether the camera is at Mercury or Neptune.
      const vmat = new THREE.PointsMaterial({
        color: 0xdfeaff, size: 2.6, sizeAttenuation: false,
        transparent: true, opacity: 0.95, depthWrite: false,
        blending: THREE.AdditiveBlending,
      });
      const vpts = new THREE.Points(vgeo, vmat);
      vpts.renderOrder = 1;
      vpts.frustumCulled = false;
      group.add(vpts);
    }
    group.visible = S.showConst;
  }

  // ------------------------------------------------- galactic motion
  //
  // Солнце не стоит на месте: оно летит к апексу в Геркулесе относительно
  // ближайших звёзд. Планеты летят вместе с ним, поэтому их орбиты в
  // пространстве — не замкнутые круги, а пружинки. Слой скрыт по умолчанию,
  // включается кнопкой «☉ Движение системы».
  //
  // Про 220 км/с вокруг центра Галактики здесь НЕ рисуется стрелка: это
  // скорость по касательной к галактической орбите, а не направление на
  // центр. Стрелка «к Стрельцу · 220 км/с» была бы прямой ложью, поэтому
  // число осталось только текстом в карточке.
  //
  // Гелиосферу и «гелиохвост» тоже не рисуем: у них нет видимой границы, и
  // любой нарисованный радиус посетитель прочитал бы как реальный круг.

  const APEX = { ra: 270, dec: 30 };   // солнечный апекс, граница Геркулеса и Лиры
  const SUN_SPEED_KMS = 19.7;
  const AU_KM = 149597870.7;
  const YEAR_S = 3.1557e7;
  // Сколько а.е. Солнце проходит за год: 19,7 · 3,156·10⁷ / 1,496·10⁸ ≈ 4,15.
  const DRIFT_AU_PER_YEAR = SUN_SPEED_KMS * YEAR_S / AU_KM;

  // За какой срок назад рисуем след. Срок ОДИН для всех планет — иначе каждая
  // жила бы в своём времени. За 18 лет Меркурий наматывает 75 витков, Земля
  // 18, а Нептун проходит 11 % орбиты: разница пружинек не приём рисовки, а
  // настоящий закон Кеплера, видимый глазом. Окно росло по просьбе владельца
  // (было 4 года, потом 12): чем длиннее след, тем яснее видно, что спираль
  // не украшение, а настоящая траектория.
  const FLOW_WINDOW_YEARS = 18;
  // Числа в карточке «Движение» считаются из окна, а не вписаны руками: при
  // смене окна текст не должен разъезжаться с картинкой.
  const FLOW_MERCURY_TURNS = Math.round(FLOW_WINDOW_YEARS * 365.2422 / 87.969);
  const FLOW_EARTH_TURNS = FLOW_WINDOW_YEARS;
  const FLOW_NEPTUNE_PCT = Math.round(FLOW_WINDOW_YEARS / 164.79 * 100);
  const FLOW_TOTAL_AU = (DRIFT_AU_PER_YEAR * FLOW_WINDOW_YEARS)
    .toFixed(1).replace(".", ",");
  // «12 лет», а не «12 года»: подписи собираются из константы, и при смене
  // окна согласование должно остаться верным без правки текста.
  const flowYearsRu = (n) => {
    const m10 = n % 10, m100 = n % 100;
    if (m10 === 1 && m100 !== 11) return `${n} год`;
    if (m10 >= 2 && m10 <= 4 && (m100 < 12 || m100 > 14)) return `${n} года`;
    return `${n} лет`;
  };
  // Длина стрелки. Казалось бы, чем длиннее — тем понятнее, но апекс лежит на
  // 53° выше плоскости орбит, то есть почти в ту же сторону, куда смотрит
  // камера сверху. Стрелка в 25 а.е. (8500 единиц сцены) уходила ЗА камеру
  // (тогда она стояла на 7000) и не рисовалась вовсе. Слой «Движение» теперь
  // отодвигает камеру на 12 000, поэтому 12 а.е. (4080 единиц) — заметная
  // стрелка, и по-прежнему целиком в кадре с любого ракурса.
  const FLOW_ARROW_AU = 12;

  // Экваториальные координаты -> единичный вектор в плоскости эклиптики.
  // Апекс лежит на 53° выше эклиптики, поэтому стрелка уходит из плоскости
  // орбит вверх — так и должно быть.
  function apexEcliptic() {
    const eps = OBLIQUITY * D2R;
    const a = APEX.ra * D2R, d = APEX.dec * D2R;
    const x = Math.cos(d) * Math.cos(a);
    const y = Math.cos(d) * Math.sin(a) * Math.cos(eps) + Math.sin(d) * Math.sin(eps);
    const z = -Math.cos(d) * Math.sin(a) * Math.sin(eps) + Math.sin(d) * Math.cos(eps);
    const l = Math.hypot(x, y, z) || 1;
    return { x: x / l, y: y / l, z: z / l };
  }

  function buildGalacticFlow() {
    // Слой живёт внутри наклонённой группы системы, а не в сцене: только так
    // его плоскость совпадает с нарисованными орбитальными кольцами.
    const group = new THREE.Group();
    group.name = "galacticFlow";
    (S.systemRoot || S.scene).add(group);
    S.flowGroup = group;
    group.visible = false;

    const Ve = apexEcliptic();
    const toScene = (x, y, z) => {
      const k = orbitScaleFor(Math.hypot(x, y, z));
      const s = eclToScene(x, y, z, k);
      return new THREE.Vector3(s.x, s.y, s.z);
    };

    // Стрелка полёта: стержень + остриё. Без острия линия читается как «луч»,
    // а не как «куда-то летит». Остриё — четверть длины стрелки: при большей
    // голове конус закрывал соседние планеты и читался как отдельное тело.
    const tip = toScene(Ve.x * FLOW_ARROW_AU, Ve.y * FLOW_ARROW_AU, Ve.z * FLOW_ARROW_AU);
    const tipLen = tip.length();
    group.add(new THREE.Line(
      new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(0, 0, 0), tip]),
      new THREE.LineBasicMaterial({ color: 0x67e8f9, transparent: true,
        opacity: 0.6, depthWrite: false })));
    const head = new THREE.Mesh(
      new THREE.ConeGeometry(tipLen * 0.035, tipLen * 0.12, 18),
      new THREE.MeshBasicMaterial({ color: 0x67e8f9, transparent: true,
        opacity: 0.75, depthWrite: false }));
    head.position.copy(tip);
    head.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), tip.clone().normalize());
    group.add(head);
    S.flowTip = tip;

    // Следы планет. Форма берётся из настоящих орбитальных точек (это
    // эллипс, а не окружность), и каждая точка сдвигается назад на то
    // расстояние, которое Солнце успело пролететь.
    for (const key of Object.keys(S.objs)) {
      const o = S.objs[key];
      if (!o || key === "sun" || key === "moon") continue;
      const b = o.body;
      const pts = b && b.orbit_points;
      const period = b && b.phys && b.phys.year_days;
      if (!pts || pts.length < 8 || !period) continue;
      const n = pts.length - 1;

      // orbit_points начинаются от перигелия, а не от текущего места планеты,
      // поэтому отсчёт «назад» ведём от ближайшей к сегодняшнему положению
      // точки — иначе след начался бы не от планеты.
      let best = 0, bestD = Infinity;
      for (let i = 0; i < n; i++) {
        const dx = pts[i][0] - b.pos[0], dy = pts[i][1] - b.pos[1];
        const dz = pts[i][2] - b.pos[2];
        const d = dx * dx + dy * dy + dz * dz;
        if (d < bestD) { bestD = d; best = i; }
      }

      const turns = (FLOW_WINDOW_YEARS * 365.2422) / period;
      // Точек берём из числа витков: у Меркурия их 50, и на 1400 точках
      // получилось бы по 28 точек на виток — глаз видел бы многоугольник.
      const N = Math.max(160, Math.min(3000, Math.round(turns * 90)));
      const line = [];
      for (let i = 0; i <= N; i++) {
        const back = (i / N) * FLOW_WINDOW_YEARS;       // лет назад
        const frac = (back * 365.2422) / period;        // доля оборота назад
        const idx = (((best - frac * n) % n) + n) % n;
        const i0 = Math.floor(idx), i1 = (i0 + 1) % n, u = idx - i0;
        const ax = pts[i0][0] + (pts[i1][0] - pts[i0][0]) * u;
        const ay = pts[i0][1] + (pts[i1][1] - pts[i0][1]) * u;
        const az = pts[i0][2] + (pts[i1][2] - pts[i0][2]) * u;
        const drift = DRIFT_AU_PER_YEAR * back;
        line.push(toScene(ax - Ve.x * drift, ay - Ve.y * drift, az - Ve.z * drift));
      }

      const isEarth = key === "earth";
      const col = new THREE.Color((b && b.color) || "#7dd3fc");
      // Все планеты, включая Землю, рисуются одинаковой тонкой линией: широкая
      // «труба» у Земли перетягивала на себя взгляд с остальных спиралей и
      // читалась как отдельный объект, а не как след.
      //
      // Яркость следа не должна зависеть от того, что за ним: обычное
      // альфа-смешивание поверх звёздного неба давало то бледную, то яркую
      // линию при повороте камеры (менялся фон под ней). Аддитивное смешение
      // складывает свет линии с фоном, поэтому яркость постоянная; depthTest
      // выключен, чтобы линия не мерцала от пересечения с кольцами орбит,
      // которые лежат почти в той же плоскости.
      const trail = new THREE.Line(
        new THREE.BufferGeometry().setFromPoints(line),
        new THREE.LineBasicMaterial({ color: col, transparent: true,
          opacity: 0.55, blending: THREE.AdditiveBlending,
          depthWrite: false, depthTest: false }));
      trail.renderOrder = 15;   // после звёзд и созвездий, до огня-метки
      group.add(trail);
      if (isEarth) S.flowEarthPts = line;

      // Засечки раз в год на следе Земли: по ним сразу видно, в какую сторону
      // идёт время, и не нужно объяснять словами «линия ведёт в прошлое».
      if (isEarth) {
        for (let yr = 1; yr <= FLOW_WINDOW_YEARS; yr++) {
          const at = Math.round((yr / FLOW_WINDOW_YEARS) * N);
          const dot = makeGlow(150, 0xbfeaff, 0.85);
          dot.position.copy(line[Math.min(N, at)]);
          group.add(dot);
        }
      }
    }

    const el = document.createElement("div");
    el.className = "czLabel czFlowLabel";
    el.textContent = `Солнце летит сюда · ${SUN_SPEED_KMS} км/с`;
    $("#cosmosStage").appendChild(el);
    S._flowLabel = el;
  }

  const _fv = new THREE.Vector3();

  function updateFlow() {
    // Подпись на дальнем конце следа Земли.
    if (S._flowEnd && S._flowEndPos) {
      const stage = $("#cosmosStage");
      const h = stage && stage.clientHeight;
      if (!h || !S.flowGroup || !S.flowGroup.visible) {
        S._flowEnd.style.display = "none";
      } else {
        const v = _fv.copy(S._flowEndPos).project(S.camera);
        const ok = v.z < 1 && Math.abs(v.x) < 1.05 && Math.abs(v.y) < 1.05;
        S._flowEnd.style.display = ok ? "block" : "none";
        if (ok) S._flowEnd.style.transform =
          `translate(-50%,-50%) translate(${(v.x * 0.5 + 0.5) * stage.clientWidth}px, ${(-v.y * 0.5 + 0.5) * h}px)`;
      }
    }
  }

  // --------------------------------------------------- birth relations
  //
  // A plain gold halo on every body that stood above the horizon at the
  // moment of birth, plus a thin line from the Earth to it: «this is what was
  // looking at you when you were born».

  function buildBirthMarks() {
    const b = S.data && S.data.birth;
    if (!b) return;
    const group = new THREE.Group();
    group.name = "birthMarks";
    // The halo positions come from each body's position inside the system
    // group, so the lines must live in that same tilted frame.
    S.systemRoot.add(group);
    S.birthGroup = group;

    const earth = S.objs.earth;
    for (const item of (b.above || [])) {
      const o = S.objs[item.key];
      if (!o || !o.group) continue;
      const halo = makeGlow(o.radius * 6.5, 0xffc861, 0.3);
      o.group.add(halo);
      S.birthHalos = S.birthHalos || [];
      S.birthHalos.push(halo);
      if (earth && item.key !== "earth") {
        const line = new THREE.Line(
          new THREE.BufferGeometry().setFromPoints(
            [o.group.position.clone(), earth.group.position.clone()]),
          new THREE.LineBasicMaterial({
            color: 0xd9a441, transparent: true, opacity: 0.16, depthWrite: false }));
        group.add(line);
      }
    }
  }

  // ---------------------------------------------------------- space labels
  //
  // DOM labels for the brightest stars and for every constellation.  They are
  // projected from the same RA/Dec as the points themselves, so a name always
  // sits exactly on its star — in the system view on the sky sphere, in the
  // «Моё небо» view on the dome over the birth place.

  // Inverse of radecToVec: a unit scene vector back to RA/Dec in degrees.
  function vecToRadec(v) {
    return {
      ra: ((Math.atan2(-v.z, v.x) / D2R) + 360) % 360,
      dec: Math.asin(Math.max(-1, Math.min(1, v.y))) / D2R,
    };
  }

  function constellationRadec(con) {
    const acc = new THREE.Vector3();
    let n = 0;
    for (const seg of con.lines) {
      for (const pt of seg) {
        acc.add(radecToVec(pt[0], pt[1], 1));
        n++;
      }
    }
    if (!n) return null;
    return vecToRadec(acc.divideScalar(n).normalize());
  }

  function buildSpaceLabels() {
    const stage = $("#cosmosStage");
    if (!stage || S._spaceLabels) return;
    S._spaceLabels = [];

    const add = (kind, ru, ra, dec, color, mag, con) => {
      const el = document.createElement("div");
      el.className = "czLabel czSpaceLabel " + (kind === "const" ? "czConstLabel" : "czStarLabel");
      el.textContent = ru;
      // A constellation name takes its colour from CSS so the two classes stay
      // visually distinct; a star name carries its true spectral colour.
      if (color) el.style.color = color;
      if (con) {
        // A constellation name is a door to its description: click it and the
        // card explains what the figure is and what is worth knowing.
        el.dataset.con = con.key;
        el.title = "Нажмите, чтобы прочитать о созвездии";
        el.addEventListener("click", (ev) => {
          ev.stopPropagation();
          openConstellation(con);
        });
      }
      stage.appendChild(el);
      S._spaceLabels.push({ el, kind, ra, dec, mag,
                            zodiac: con ? con.zodiac : false });
    };

    // Every star that carries a Russian name, not just the brightest few:
    // the user asked to be able to read the names inside a constellation,
    // and a figure whose stars are anonymous is just a line.
    for (const s of (S.sky && S.sky.stars) || []) {
      if (!s.ru) continue;
      add("star", s.ru, s.ra, s.dec, s.color || "#cfe4ff", s.mag);
    }
    for (const con of (S.sky && S.sky.constellations) || []) {
      const c = constellationRadec(con);
      if (!c) continue;
      add("const", con.ru, c.ra, c.dec, null, null, con);
    }
  }

  function updateSpaceLabels() {
    const list = S._spaceLabels;
    if (!list || !S.data) return;
    const stage = $("#cosmosStage");
    const w = stage.clientWidth, h = stage.clientHeight;

    // Two independent switches. Constellation names belong to «Созвездия»,
    // star names to «Имена звёзд» — a person who wants the figures without a
    // wall of text can have exactly that.
    const showCon = S.showLabels && S.showConst;
    const showStars = S.showLabels && S.showStarNames;

    // Star names follow the camera: pulled back to the whole system, a
    // magnitude cut keeps only the stars a person could point at.
    const magCut = S.mode === "sky" ? 99
      : cam.dist < 2500 ? 99 : cam.dist < 9000 ? 2.1 : 1.55;

    const lst = (S.data.view && S.data.view.lst) || 0;
    const lat = (S.data.profile && S.data.profile.lat) || 0;
    const v = new THREE.Vector3();

    // Names are laid out like a map: the most important first, and anything
    // that would land on a name already drawn is dropped. Constellation names
    // win over star names, because a figure is what orients a person.
    const cand = [];
    for (const it of list) {
      if (it.kind === "const" ? !showCon : !showStars) {
        it.el.style.display = "none";
        continue;
      }
      if (it.kind === "star" && it.mag > magCut) { it.el.style.display = "none"; continue; }
      if (S.mode === "sky") {
        const aa = altaz(it.ra, it.dec, lst, lat);
        if (aa.alt < -1) { it.el.style.display = "none"; continue; }
        v.copy(azaltToScene(aa.alt, aa.az, 900 * 0.985));
      } else {
        v.copy(radecToVec(it.ra, it.dec, R_SKY * 0.985));
      }
      v.project(S.camera);
      if (v.z > 1 || Math.abs(v.x) > 1.02 || Math.abs(v.y) > 1.02) {
        it.el.style.display = "none"; continue;
      }
      cand.push({
        it,
        x: (v.x * 0.5 + 0.5) * w,
        y: (-v.y * 0.5 + 0.5) * h,
        rank: it.kind === "const" ? 1000 - (it.zodiac ? 0 : 1)
          : 900 - (it.mag === null ? 9 : it.mag) * 10,
        // Constellation names are uppercase with wide tracking, so they need
        // more room per glyph than the mixed-case star names.
        half: (it.el.textContent.length * (it.kind === "const" ? 9.2 : 6.7) + 8) / 2,
      });
    }

    cand.sort((a, b) => b.rank - a.rank);

    // Interface chrome is off-limits: a name drawn under the scene title or
    // under the toolbar reads as a rendering bug, not as a label. Recomputed
    // twice a second rather than every frame — a layout read in the render
    // loop is the sort of thing that quietly costs a third of the framerate.
    if (!S._uiBlock || S.clock - (S._uiBlockAt || 0) > 0.5) {
      S._uiBlockAt = S.clock;
      const sr = stage.getBoundingClientRect();
      const blocked = [];
      for (const sel of [".cosmosTitle", ".cosmosHint", ".cosmosToolbar"]) {
        const el = $(sel);
        if (!el) continue;
        const b = el.getBoundingClientRect();
        if (b.width < 2) continue;
        blocked.push({ x0: b.left - sr.left - 6, x1: b.right - sr.left + 6,
                       y0: b.top - sr.top - 6, y1: b.bottom - sr.top + 6 });
      }
      S._uiBlock = blocked;
    }
    const blocked = S._uiBlock;

    const placed = [];
    // Диски планет в кадре. Считать их каждый кадр дёшево (десяток проекций),
    // а кэш по S.clock врал: при низком fps внутренние часы сцены отстают от
    // реальных, и после подлёта камеры к Земле маска ещё полсекунды оставалась
    // от прежнего масштаба — подпись звезды успевала лечь на диск.
    const discs = planetDiscs();
    for (const c of cand) {
      const box = { x0: c.x - c.half, x1: c.x + c.half, y0: c.y - 8, y1: c.y + 8 };
      const clash = placed.some((p) =>
        box.x0 < p.x1 && box.x1 > p.x0 && box.y0 < p.y1 + 2 && box.y1 > p.y0 - 2)
        || blocked.some((p) =>
          box.x0 < p.x1 && box.x1 > p.x0 && box.y0 < p.y1 && box.y1 > p.y0)
        || covered(box, discs);
      if (clash) { c.it.el.style.display = "none"; continue; }
      placed.push(box);
      c.it.el.style.display = "block";
      c.it.el.style.transform = `translate(-50%,-50%) translate(${c.x}px, ${c.y}px)`;
    }
  }

  // The zodiac band: a faint torus on the ecliptic, with the 12 signs marked.
  function buildZodiacBand() {
    const group = new THREE.Group();
    group.name = "zodiacBand";
    S.scene.add(group);
    S.zodiacGroup = group;

    // No torus here: a giant ring in the ecliptic plane is what made the sky
    // read as a flat disc.  Only the 12 glyphs sit on the celestial sphere,
    // so they are clearly spread across the sky, not laid on a plate.
    const R = R_SKY * 0.9;
    for (const z of (S.data && S.data.zodiac) || []) {
      const mid = (z.start + z.end) / 2;
      // Ecliptic longitude -> RA/Dec on the celestial sphere.
      const eps = 23.4392911 * D2R;
      const l = mid * D2R;
      const ra = Math.atan2(Math.sin(l) * Math.cos(eps), Math.cos(l)) / D2R;
      const dec = Math.asin(Math.sin(eps) * Math.sin(l)) / D2R;
      const v = radecToVec(ra, dec, R);
      const sprite = new THREE.Sprite(new THREE.SpriteMaterial({
        map: glyphTexture(z.symbol, z.color), transparent: true,
        depthWrite: false, opacity: z.natal_here ? 0.95 : 0.5,
      }));
      const k = z.natal_here ? 78 : 60;
      sprite.scale.set(k, k, 1);
      sprite.position.copy(v);
      sprite.userData.key = "sign:" + z.sign;
      sprite.userData.sign = z;
      group.add(sprite);
      S.pickables.push(sprite);
    }
  }

  let _glyphCache = {};
  function glyphTexture(sym, color) {
    const key = sym + color;
    if (_glyphCache[key]) return _glyphCache[key];
    const c = document.createElement("canvas");
    c.width = c.height = 128;
    const ctx = c.getContext("2d");
    ctx.font = "92px 'Segoe UI Symbol', 'Noto Sans Symbols', serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.shadowColor = color;
    ctx.shadowBlur = 22;
    ctx.fillStyle = color;
    ctx.fillText(sym, 64, 70);
    const tex = new THREE.CanvasTexture(c);
    _glyphCache[key] = tex;
    return tex;
  }

  // --------------------------------------------------------- birth fire
  // A tiny pale dot, not a blazing marker — just a distant star that says
  // "you started here".  No ring, no pulsing, no orange glow.

  // ------------------------------------------------------- Earth orientation
  //
  // The Earth used to spin from an arbitrary starting angle, so the day/night
  // line and the birth marker had nothing to do with the birth hour: born at
  // noon or at midnight, the picture was the same. This sets the real one.
  //
  // The scene is equatorial (see buildSystem), so the celestial pole is +Y and
  // a sky direction is radecToVec(ra, dec). The surface point at longitude L
  // faces the sky at RA = GMST + L, therefore:
  //     local +X (lon 0°, lat 0°)  ->  radecToVec(GMST, 0)
  //     local +Y (north pole)      ->  +Y
  // That single quaternion puts every meridian, the terminator and the birth
  // point where the ephemeris says they were.
  const _eulerX = new THREE.Euler();

  function calibrateEarth() {
    const earth = S.objs.earth;
    if (!earth || !earth.mesh || !S.data) return;
    const jd = (S.data.view && S.data.view.jd) || 2451545.0;
    const gmst = ((280.46061837 + 360.98564736629 * (jd - 2451545.0)) % 360 + 360) % 360;

    const xw = radecToVec(gmst, 0, 1);
    const yw = new THREE.Vector3(0, 1, 0);
    const zw = new THREE.Vector3().crossVectors(xw, yw);
    const qWorld = new THREE.Quaternion().setFromRotationMatrix(
      new THREE.Matrix4().makeBasis(xw, yw, zw));

    // The mesh lives inside the system group, which is itself tilted by the
    // obliquity; undo that so the composed world orientation is qWorld.
    const parent = new THREE.Quaternion().setFromEuler(
      _eulerX.set(OBLIQUITY * D2R, 0, 0));
    const q = parent.clone().invert().multiply(qWorld);

    earth.mesh.quaternion.copy(q);
    earth.spinBase = q.clone();
    earth.calibratedAt = S.clock;   // от этого момента считаем собственное вращение
    earth.gmst = gmst;
  }

  function buildFire() {
    const earth = S.objs.earth;
    // Метка «Вы родились здесь» — только для настоящего дня рождения.
    // Гостю без анкеты сервер отдаёт «небо сейчас» (fire = null): рисовать
    // точку в Москве по умолчанию — ложь.
    if (!earth || !S.data || !S.data.birth || S.data.birth.now
        || !S.data.birth.fire) return;
    const b = S.data.birth;
    const lat = (b.fire && b.fire.lat) || b.lat || 0;
    const lon = (b.fire && b.fire.lon) || b.lon || 0;

    const r = earth.radius * 1.02;
    const phi = (90 - lat) * D2R;
    const theta = (lon + 180) * D2R;
    const p = new THREE.Vector3(
      -r * Math.sin(phi) * Math.cos(theta),
      r * Math.cos(phi),
      r * Math.sin(phi) * Math.sin(theta));

    // Точка с кольцом: кольцо даёт ей форму знака, а не облака света. Размер
    // назначается не здесь, а в updateFire() — метка должна оставаться
    // маленькой относительно шара, но не исчезать, когда Земля в кадре
    // несколько пикселей.
    // Обычное смешивание, а не аддитивное: на дневной стороне Земли белое
    // ядро складывалось с белым облаком и пропадало. Тёмное кольцо вокруг
    // яркой метки читается и на свету, и в тени.
    const fire = new THREE.Sprite(new THREE.SpriteMaterial({
      map: _birthDotTexture(), transparent: true, depthWrite: false,
      blending: THREE.NormalBlending, opacity: 1,
    }));
    fire.scale.set(0.06, 0.06, 1);
    fire.position.copy(p);
    fire.name = "birthFire";
    fire.userData.key = "fire";
    fire.renderOrder = 20;   // поверх атмосферы, иначе её край частично гасит метку
    // Child of the ball, not of the group: the birth point is a place on the
    // surface, so it has to turn with the calibrated orientation of the Earth.
    earth.mesh.add(fire);
    S.fire = fire;
    S.pickables.push(fire);

    // DOM label for the birth point, offset from the dot with a leader line.
    const el = document.createElement("div");
    el.className = "czLabel czBirthLabel";
    el.id = "birthLabel";
    el.textContent = "Вы родились здесь";
    el.style.fontSize = "10px";
    el.style.color = "#d7f7ff";
    el.style.letterSpacing = "0.06em";
    $("#cosmosStage").appendChild(el);
    S._birthLabel = el;

    // Thin leader line from the dot to the label.
    const leader = document.createElement("div");
    leader.id = "birthLeader";
    leader.style.cssText = "position:absolute;left:0;top:0;height:1px;width:0;" +
      "transform-origin:0 0;pointer-events:none;z-index:3;" +
      "background:linear-gradient(90deg,rgba(140,235,255,.8),rgba(140,235,255,.3));";
    $("#cosmosStage").appendChild(leader);
    S._birthLeader = leader;
  }

  let _birthDotTex = null;
  function _birthDotTexture() {
    if (_birthDotTex) return _birthDotTex;
    const c = document.createElement("canvas");
    c.width = c.height = 128;
    const ctx = c.getContext("2d");
    const R = 64;
    // Знак, а не пятно: белое ядро, тёмный зазор и яркое кольцо. Тёмный зазор
    // — главное, что изменилось. Раньше метка светилась аддитивно, и на
    // дневной стороне Земли белое на белом пропадало: человек приближался к
    // своей стране и не видел отметки. Тёмное кольцо между ядром и кольцом
    // держит контраст на любом фоне — и на голубом океане, и на белом облаке,
    // и на чёрной ночной стороне.
    // Тёмная подложка (кольцо 26..40 px): читается как обводка.
    ctx.beginPath();
    ctx.arc(R, R, 40, 0, Math.PI * 2);
    ctx.arc(R, R, 26, 0, Math.PI * 2, true);
    ctx.fillStyle = "rgba(2,8,18,0.72)";
    ctx.fill();
    // Ядро: белый центр с голубым краем.
    const g = ctx.createRadialGradient(R, R, 0, R, R, 26);
    g.addColorStop(0, "rgba(255,255,255,1)");
    g.addColorStop(0.42, "rgba(236,254,255,1)");
    g.addColorStop(0.72, "rgba(140,238,255,0.92)");
    g.addColorStop(1, "rgba(90,210,255,0)");
    ctx.fillStyle = g;
    ctx.beginPath();
    ctx.arc(R, R, 26, 0, Math.PI * 2);
    ctx.fill();
    // Кольцо поверх зазора: тонкое, но плотное, чтобы не размывалось.
    ctx.strokeStyle = "rgba(190,250,255,1)";
    ctx.lineWidth = 4;
    ctx.beginPath();
    ctx.arc(R, R, 31, 0, Math.PI * 2);
    ctx.stroke();
    _birthDotTex = new THREE.CanvasTexture(c);
    return _birthDotTex;
  }

  let _fireTex = null;
  function fireTexture() {
    if (_fireTex) return _fireTex;
    const c = document.createElement("canvas");
    c.width = c.height = 128;
    const ctx = c.getContext("2d");
    const g = ctx.createRadialGradient(64, 64, 0, 64, 64, 64);
    g.addColorStop(0, "rgba(255,255,255,1)");
    g.addColorStop(0.15, "rgba(255,235,160,0.95)");
    g.addColorStop(0.4, "rgba(255,150,40,0.55)");
    g.addColorStop(1, "rgba(255,80,0,0)");
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, 128, 128);
    _fireTex = new THREE.CanvasTexture(c);
    return _fireTex;
  }

  // ------------------------------------------------------- camera & input
  //
  // Free camera.  Left drag orbits around the current look-at point, right
  // drag (or Shift+drag) pans it sideways, WASD/arrows/QE fly it through the
  // scene, and the wheel dollies.  Clicking a body takes the look-at point
  // away from free flight and locks it onto that body.

  const cam = S.cam;
  const skyView = { yaw: Math.PI / 2, pitch: 0.42, fov: 68 };
  const keys = new Set();

  function focusPoint(out) {
    // The point the camera looks at: a locked body, or the free target.
    if (S.focus && S.objs[S.focus]) S.objs[S.focus].group.getWorldPosition(out);
    else out.copy(cam.target);
    return out;
  }

  function releaseFocus() {
    if (!S.focus) return;
    const o = S.objs[S.focus];
    if (o) o.group.getWorldPosition(cam.target);
    S.focus = null;
    S.fitDist = false;
  }

  function panBy(dx, dy) {
    if (!S.camera) return;
    releaseFocus();
    const right = new THREE.Vector3(), up = new THREE.Vector3(), fwd = new THREE.Vector3();
    S.camera.matrixWorld.extractBasis(right, up, fwd);
    const k = cam.dist * 0.0016;
    cam.target.addScaledVector(right, -dx * k).addScaledVector(up, dy * k);
  }

  // Keyboard flight, evaluated every frame so holding a key keeps moving.
  function flyStep() {
    if (!keys.size || !S.camera) return;
    if (S.mode === "sky") return;
    releaseFocus();
    const right = new THREE.Vector3(), up = new THREE.Vector3(), back = new THREE.Vector3();
    S.camera.matrixWorld.extractBasis(right, up, back);
    const step = cam.dist * 0.03;
    const d = new THREE.Vector3();
    if (keys.has("w") || keys.has("arrowup")) d.add(back);
    if (keys.has("s") || keys.has("arrowdown")) d.sub(back);
    if (keys.has("d") || keys.has("arrowright")) d.add(right);
    if (keys.has("a") || keys.has("arrowleft")) d.sub(right);
    if (keys.has("e")) d.add(up);
    if (keys.has("q")) d.sub(up);
    if (d.lengthSq() === 0) return;
    cam.target.add(d.normalize().multiplyScalar(step));
  }

  function bindPointer() {
    const el = $("#cosmosStage");
    if (!el) return;

    let downX = 0, downY = 0;

    // Right button pans, so the browser menu must not open over the scene.
    el.addEventListener("contextmenu", (ev) => ev.preventDefault());

    el.addEventListener("pointerdown", (ev) => {
      // Only the canvas starts a drag. Buttons, the card and the console must
      // keep their own click behaviour: pointer capture on the stage would
      // steal pointerup from a button, and then no click event ever reaches it.
      if (ev.target.tagName !== "CANVAS") return;
      const panning = ev.button === 2 || ev.button === 1 || ev.shiftKey;
      S.drag = { x: ev.clientX, y: ev.clientY, panning };
      downX = ev.clientX; downY = ev.clientY;
      el.setPointerCapture(ev.pointerId);
    });

    el.addEventListener("pointermove", (ev) => {
      if (!S.drag) return;
      const dx = ev.clientX - S.drag.x;
      const dy = ev.clientY - S.drag.y;
      S.drag.x = ev.clientX; S.drag.y = ev.clientY;

      if (S.mode === "sky") {
        skyView.yaw -= dx * 0.0042;
        skyView.pitch = Math.max(-1.15, Math.min(1.25, skyView.pitch + dy * 0.0038));
      } else if (S.drag.panning) {
        panBy(dx, dy);
      } else {
        cam.theta -= dx * 0.005;
        cam.phi = Math.max(0.05, Math.min(Math.PI - 0.05, cam.phi - dy * 0.004));
        // Keep S.focus: dragging must orbit the chosen body, not throw the
        // camera back to the system overview on the first mouse move.
      }
    });

    const end = (ev) => {
      if (!S.drag) return;
      const panning = S.drag.panning;
      S.drag = null;
      // A click is a press with almost no travel, and only the left button
      // picks.  Time is deliberately NOT a criterion: a slow, careful press
      // is still a click.
      if (panning) return;
      if (Math.hypot(ev.clientX - downX, ev.clientY - downY) <= 7) {
        pick(ev.clientX, ev.clientY);
      }
    };
    el.addEventListener("pointerup", end);
    el.addEventListener("pointercancel", () => { S.drag = null; });

    el.addEventListener("wheel", (ev) => {
      ev.preventDefault();
      if (S.mode === "sky") {
        skyView.fov = Math.max(18, Math.min(100, skyView.fov + ev.deltaY * 0.03));
      } else {
        // The wheel always wins: if the camera was still flying to a body's
        // auto-framed distance, stop that fit. Otherwise every scroll was
        // overwritten on the next frame and zoom looked broken on a planet.
        S.fitDist = false;
        // Multiplicative, not additive: the scene spans 12..70000 units, so a
        // fixed step would take hundreds of clicks to cross it.
        const near = S.focus && S.objs[S.focus]
          ? Math.max(0.55, S.objs[S.focus].radius * 1.7) : DIST_MIN;
        cam.dist = Math.max(near, Math.min(DIST_MAX,
          cam.dist * (1 + ev.deltaY * 0.0019)));
      }
    }, { passive: false });

    // Double click on empty space: back to the overview.
    el.addEventListener("dblclick", (ev) => {
      if (ev.target.closest("button")) return;
      // A double click on a constellation name is a click on the card, not a
      // request to reset the camera.
      if (ev.target.closest(".czConstLabel")) return;
      // Don't reset immediately after a single-click hit — the user likely
      // clicked the body they just zoomed to.
      if (performance.now() - (S._hitTime || 0) < 500) return;
      resetView(S.frame);
    });

    // Keyboard flight.  Ignored while the user is typing in a field.
    window.addEventListener("keydown", (ev) => {
      if (!S.open) return;
      const t = ev.target;
      if (t && (t.tagName === "INPUT" || t.tagName === "SELECT" || t.tagName === "TEXTAREA")) return;
      const k = ev.key.toLowerCase();
      if ("wasdqe".includes(k) || k.startsWith("arrow")) {
        keys.add(k);
        if (k.startsWith("arrow")) ev.preventDefault();
      } else if (k === "escape") {
        resetView();
      } else if (k === "f" && S.sel) {
        focusBody(S.sel);
      }
    });
    window.addEventListener("keyup", (ev) => keys.delete(ev.key.toLowerCase()));
    window.addEventListener("blur", () => keys.clear());
  }

  const raycaster = new THREE.Raycaster();
  const ndc = new THREE.Vector2();

  // Stars are points, not meshes: a 10-pixel tolerance on the cloud turns
  // any of the 820 catalogued stars into a clickable object. Returns the
  // star record or null.
  function pickStar() {
    const clouds = [];
    if (S.mode === "system" && S.starCloud) {
      clouds.push([S.starCloud, (S.sky && S.sky.stars) || []]);
    } else if (S.mode === "sky" && S.skyStars) {
      const pts = S.skyStars.children.find((c) => c.isPoints);
      if (pts) clouds.push([pts, (S.sky && S.sky.stars) || []]);
    }
    const stage = $("#cosmosStage");
    const h = stage ? stage.clientHeight : 900;
    for (const [cloud, stars] of clouds) {
      const pos = cloud.geometry.getAttribute("position");
      if (!pos || !pos.count) continue;
      // The cloud sits at the origin, so its own position says nothing about
      // the sphere's radius: take the radius from the first vertex.
      const r = Math.hypot(pos.getX(0), pos.getY(0), pos.getZ(0)) || 1;
      // World-space tolerance for ~10 screen pixels at the cloud's radius.
      const tanHalf = Math.tan(S.camera.fov * D2R / 2);
      raycaster.params.Points = { threshold: r * (10 / h) * tanHalf * 2 };
      const hits = raycaster.intersectObject(cloud, false);
      if (!hits.length) continue;
      const i = hits[0].index;
      if (i !== undefined && stars[i]) return stars[i];
    }
    return null;
  }

  function pick(clientX, clientY) {
    const stage = $("#cosmosStage");
    const r = stage.getBoundingClientRect();
    ndc.x = ((clientX - r.left) / r.width) * 2 - 1;
    ndc.y = -((clientY - r.top) / r.height) * 2 + 1;
    raycaster.setFromCamera(ndc, S.camera);
    raycaster.params.Points = { threshold: 6 };

    // The raycaster ignores `visible`, so the hidden mode's objects must be
    // filtered out by hand: otherwise a click in the sky view hits an
    // invisible planet of the system group and teleports the camera.
    const list = S.pickables.filter((p) => {
      if (S.mode === "sky" && p.userData.key === "fire") return false;
      for (let o = p; o; o = o.parent) if (!o.visible) return false;
      return true;
    });

    let obj = null;
    const hits = raycaster.intersectObjects(list, false);
    if (hits.length) {
      // A constellation figure is a 1-pixel line on a sphere at infinity, so it
      // must never beat a star or a planet that lies on the same ray: the line
      // is only the answer when nothing solid was hit at all.
      const solid = hits.find((h) => {
        const k = h.object.userData.key || "";
        return !k.startsWith("con:");
      });
      obj = (solid || hits[0]).object;
    } else {
      // No mesh was hit: before falling back to the nearest planet, give the
      // star catalogue its own chance. Otherwise a deliberate click on a star
      // silently opens whatever planet happens to be 20 pixels away.
      const star = pickStar();
      if (star) { S._hitTime = performance.now(); return openStar(star); }

      // Planets are only a few pixels across at system scale: fall back to the
      // nearest body on screen, or most clicks would land on empty space.
      // Constellation lines are skipped: their mesh sits at the origin of the
      // scene, so «nearest to the cursor» would point at the Sun.
      let best = S.mode === "sky" ? 34 : 26;
      const px = clientX - r.left, py = clientY - r.top;
      const v = new THREE.Vector3();
      for (const p of list) {
        if (!p.userData.key || p.userData.key.startsWith("con:")) continue;
        p.getWorldPosition(v);
        v.project(S.camera);
        if (v.z > 1) continue;
        const d = Math.hypot((v.x * 0.5 + 0.5) * r.width - px,
                             (-v.y * 0.5 + 0.5) * r.height - py);
        if (d < best) { best = d; obj = p; }
      }
    }
    if (!obj) {
      // A deliberate click on empty space closes the card. Drags never reach
      // here, so rotating the scene keeps the card open.
      if (S.sel) { S.sel = null; hideCard(); }
      return;
    }

    const key = obj.userData.key;
    if (!key) return;
    S._hitTime = performance.now();

    if (key.startsWith("star:")) return openStar(obj.userData.star);
    if (key.startsWith("sign:")) return openSign(obj.userData.sign);
    if (key.startsWith("con:")) return openConstellation(obj.userData.con);
    if (key === "fire") return openFire();
    focusBody(key);
  }

  function focusBody(key) {
    const o = S.objs[key];
    if (!o) return;
    // In the sky dome there is nothing to fly to — the camera sits at the
    // centre of the celestial sphere. Just show the card and keep the mode.
    if (S.mode !== "sky") {
      if (key === "earth" && S.fire) {
        // Fly to the birth place, not to the day side: «Земля» in this app
        // means «the place where you were born», and it is on one particular
        // meridian. The camera sits three quarters of the way between that
        // meridian and the Sun, so the marker is clearly on the disc and the
        // real day/night line is visible instead of a generic studio shot.
        const ep = new THREE.Vector3();
        const fp = new THREE.Vector3();
        o.group.getWorldPosition(ep);
        S.fire.getWorldPosition(fp);
        const n = fp.sub(ep).normalize();
        const toSun = ep.clone().negate().normalize();
        const d = n.clone().addScaledVector(toSun, 0.6).normalize();
        cam.theta = Math.atan2(d.z, d.x);
        cam.phi = Math.max(0.12, Math.min(Math.PI - 0.12, Math.acos(d.y)));
      } else if (key !== "sun") {
        // Aim the orbit from the Sun side so the planet is lit, not a black disc.
        const p = new THREE.Vector3();
        o.group.getWorldPosition(p);
        if (p.lengthSq() > 1e-6) {
          const toSun = p.clone().negate().normalize();
          cam.theta = Math.atan2(toSun.z, toSun.x);
          cam.phi = Math.PI / 2 - 0.22;
        }
      }
      S.focus = key;
      // Re-arm the automatic framing: the next frames fly the camera to a
      // comfortable distance. The wheel disarms it, so zoom stays manual.
      S.fitDist = true;
    }
    openBody(key);
  }

  // Two framings of the same honest geometry. "inner" shows Mercury..Mars,
  // "full" reaches Neptune; the scale itself never changes, so a planet is
  // never in a different direction than the console says it is.
  function resetView(which) {
    S.focus = null;
    S.fitDist = false;
    if (cam.target) cam.target.set(0, 0, 0);
    cam.theta = 0.9; cam.phi = 0.95;
    // No argument or "inner" → close-in view; "full" → out to Neptune.
    if (which === "full") { cam.dist = VIEW_FULL; S.frame = "full"; }
    else { cam.dist = VIEW_INNER; S.frame = "inner"; }
    S.sel = null;
    hideCard();
    setModeUI();
  }

  // Поставить камеру в сферические координаты вокруг cam.target сразу, без
  // полёта: при открытии вкладки и при пересборке сцены человек должен сразу
  // увидеть нужное, а не смотреть, как камера три секунды догоняет цель.
  function snapCamera() {
    if (!S.camera || !cam.target) return;
    const sp = Math.sin(cam.phi);
    S.camera.position.set(
      cam.target.x + cam.dist * sp * Math.cos(cam.theta),
      cam.target.y + cam.dist * Math.cos(cam.phi),
      cam.target.z + cam.dist * sp * Math.sin(cam.theta));
    S.camera.lookAt(cam.target);
  }

  // Стартовый вид вкладки «Космос»: Земля, Луна и точка рождения. В общем
  // виде системы Земля — точка в тысячи пикселей от камеры, ни Луны, ни
  // метки места рождения в нём не видно, а открывают космос именно за ними.
  // «Сброс» по-прежнему возвращает общий вид системы.
  function frameEarth() {
    const earth = S.objs && S.objs.earth;
    if (!earth || !earth.group || !S.camera || S.mode === "sky") return;
    const ep = new THREE.Vector3();
    earth.group.getWorldPosition(ep);
    cam.target.copy(ep);
    // Смотреть с стороны меридиана рождения: метка на диске и настоящая линия
    // дня и ночи видны сразу. Без данных рождения — со стороны Солнца.
    const d = ep.clone().negate().normalize();
    if (S.fire) {
      const fp = new THREE.Vector3();
      S.fire.getWorldPosition(fp);
      d.copy(fp).sub(ep).normalize().addScaledVector(d, 0.6).normalize();
    }
    cam.theta = Math.atan2(d.z, d.x);
    cam.phi = Math.max(0.12, Math.min(Math.PI - 0.12, Math.acos(d.y)));
    // Луна на орбите 2.4: при девяти единицах её виток и метка рождения
    // помещаются в кадр с запасом. fitDist не ставим — он сблизил бы камеру
    // до трёх радиусов Земли, и Луна ушла бы за край.
    cam.dist = 9;
    S.focus = "earth";
    S.fitDist = false;
    S.frame = "inner";
    snapCamera();
  }

  // Вид камеры переживает пересборку сцены (смена даты): тела встают на
  // новые места, поэтому центр привязки перевешивается на новое положение
  // того же тела. Без этого камера оставалась в пустом центре системы —
  // внутри Солнца, — и все подписи звёзд прятались за его диском.
  function saveView() {
    return { theta: cam.theta, phi: cam.phi, dist: cam.dist,
             focus: S.focus, target: cam.target.clone() };
  }

  function applyView(v) {
    if (!v || !cam.target) return;
    cam.theta = v.theta; cam.phi = v.phi; cam.dist = v.dist;
    S.focus = v.focus;
    S.fitDist = false;
    const o = v.focus && S.objs[v.focus];
    if (o && o.group) {
      const p = new THREE.Vector3();
      // Во время переезда (startGlide) тело ещё стоит на старом месте, а
      // камера должна смотреть туда, куда оно приедет, — иначе после смены
      // даты Земля уезжает из кадра.
      const gl = S.glide && S.glide.items.find((it) => it.g === o.group);
      if (gl) p.copy(gl.to); else o.group.getWorldPosition(p);
      cam.target.copy(p);
    } else {
      S.focus = null;
      cam.target.copy(v.target);
    }
    snapCamera();
  }

  // ------------------------------------------------------------- animation

  function animate() {
    S.raf = requestAnimationFrame(animate);
    if (!S.open || !S.renderer) return;
    S.clock += 1 / 60;

    if (S.mode === "sky") {
      const cy = Math.cos(skyView.pitch);
      const dir = new THREE.Vector3(
        Math.cos(skyView.yaw) * cy, Math.sin(skyView.pitch),
        Math.sin(skyView.yaw) * cy);
      S.camera.position.set(0, 0, 0);
      S.camera.lookAt(dir);
      if (Math.abs(S.camera.fov - skyView.fov) > 0.01) {
        S.camera.fov = skyView.fov;
        S.camera.updateProjectionMatrix();
      }
    } else {
      flyStep();
      if (S.focus && S.objs[S.focus] && S.fitDist) {
        const want = new THREE.Vector3();
        S.objs[S.focus].group.getWorldPosition(want);
        cam.target.lerp(want, 0.3);
        if (cam.target.distanceToSquared(want) < 1e-6) cam.target.copy(want);
        // Frame the body with room to breathe. At 1.7 radii the disc filled
        // the whole frame and the planet read as a flat wall of texture; 3.4
        // was still too close (the Sun filled the screen), so planets sit at
        // 5 radii and the Sun at 6.5 — visible with space around.
        const k = S.focus === "sun" ? 6.5 : 5.0;
        const wantDist = Math.max(2.0, S.objs[S.focus].radius * k);
        cam.dist += (wantDist - cam.dist) * 0.08;
        if (Math.abs(wantDist - cam.dist) < 0.005) cam.dist = wantDist;
      }
      const center = cam.target;
      // Plain spherical orbit around the current look-at point.
      const sp = Math.sin(cam.phi);
      const p = new THREE.Vector3(
        center.x + cam.dist * sp * Math.cos(cam.theta),
        center.y + cam.dist * Math.cos(cam.phi),
        center.z + cam.dist * sp * Math.sin(cam.theta));
      // Snap once close. An endless 16 % lerp never settles, and a scene that
      // creeps forever reads as "everything slides away" to the user.
      if (S.camera.position.distanceToSquared(p) < 0.0001) S.camera.position.copy(p);
      else S.camera.position.lerp(p, 0.22);
      S.camera.lookAt(center);
      if (S.camera.fov !== 48) {
        S.camera.fov = 48;
        S.camera.updateProjectionMatrix();
      }
    }

    spin();
    glideStep();
    updateBeacons();
    updateFire();
    updateFlow();
    updateStarSprites();
    updateLabels();
    updateSpaceLabels();
    S.renderer.render(S.scene, S.camera);
  }

  // Self-rotation at true relative periods, slowed down by a single common
  // factor.  Earth turns once every 40 s; Jupiter, with its 10-hour day,
  // turns ~2.4 times faster; Venus, with a 243-day retrograde day, almost
  // stands still.  This is why the planets spin at all — they really do.
  const SPIN_SLOWDOWN = 40 * 24;   // 1 Earth day -> 40 s
  const _spinQ = new THREE.Quaternion();
  const _spinAxis = new THREE.Vector3(0, 1, 0);

  function spin() {
    const dt = 1 / 60;
    for (const key of Object.keys(S.objs)) {
      const o = S.objs[key];
      if (!o || !o.mesh || key === "sun") continue;
      const hours = (o.body.scene && o.body.scene.spin_days) * 24 || 24;
      // hours < 0 means retrograde rotation (Venus, Uranus).
      const dir = hours < 0 ? -1 : 1;
      const turnsPerSec = 1 / (Math.abs(hours) * SPIN_SLOWDOWN / 24);
      if (o.spinBase) {
        // Земля откалибрована по эфемеридам: её поворот уже содержит нужный
        // момент. Раньше сверху накладывалось декоративное ускорение (сутки
        // за 40 секунд), и за минуту просмотра терминатор уезжал на недели
        // вперёд — человек видел ночь там, где у него день. Теперь вращение
        // настоящее: один оборот за 86164 с. Отсчёт от момента калибровки,
        // иначе время, проведённое на других вкладках, тоже сдвигало бы шар.
        const since = S.clock - (o.calibratedAt || 0);
        const angle = since * (TAU / 86164) * dir;
        o.mesh.quaternion.copy(o.spinBase).multiply(
          _spinQ.setFromAxisAngle(_spinAxis, angle));
      } else {
        o.mesh.rotation.y += dir * dt * turnsPerSec * TAU;
      }
    }
    if (S.bg) S.bg.rotation.y += dt * 0.0022;
  }

  // --------------------------------------------------------------- labels

  function labelEl(key) {
    if (!S._labels) S._labels = {};
    if (S._labels[key]) return S._labels[key];
    const el = document.createElement("div");
    el.className = "czLabel";
    $("#cosmosStage").appendChild(el);
    S._labels[key] = el;
    return el;
  }

  // Names are placed the way a map places them: rank by importance, then drop
  // any name that would land on a name already drawn. Zoomed in, every planet
  // has room for its own word. In the overview the inner planets crowd inside
  // the Sun's glare, so they yield their pixel to it and the picture stays
  // readable instead of turning into stacked text.
  const LABEL_RANK = {
    sun: 100, earth: 92, jupiter: 90, saturn: 86, mars: 82, venus: 78,
    mercury: 74, neptune: 70, uranus: 68, pluto: 50, moon: 40,
  };
  const LABEL_LH = 15;    // name height, matches .czLabel
  const LABEL_RISE = 10;  // name sits above its dot, not on top of it
  const LABEL_GAP = 6;
  const LABEL_CH = 6.7;   // average glyph width at 11px

  function updateLabels() {
    const show = S.showLabels && S.mode === "system";
    const stage = $("#cosmosStage");
    const w = stage.clientWidth, h = stage.clientHeight;
    const v = new THREE.Vector3();

    if (!show) {
      if (S._labels) for (const el of Object.values(S._labels)) el.style.display = "none";
      return;
    }

    const cand = [];
    for (const key of Object.keys(S.objs)) {
      const o = S.objs[key];
      if (!o || !o.group) continue;
      o.group.getWorldPosition(v);
      v.project(S.camera);
      const el = labelEl(key);
      if (v.z > 1 || Math.abs(v.x) > 1.05 || Math.abs(v.y) > 1.05) {
        el.style.display = "none";
        continue;
      }
      const text = o.body.ru;
      cand.push({
        key, el, o, text,
        x: (v.x * 0.5 + 0.5) * w,
        y: (-v.y * 0.5 + 0.5) * h,
        rank: (S.focus === key ? 1000 : 0) + (LABEL_RANK[key] || 60),
        half: (text.length * LABEL_CH + LABEL_GAP) / 2,
      });
    }

    cand.sort((a, b) => b.rank - a.rank);
    const placed = [];
    // Диск планеты может закрыть чужую подпись — проверяем.
    const discs = planetDiscs();
    for (const c of cand) {
      const box = {
        x0: c.x - c.half, x1: c.x + c.half,
        y0: c.y - LABEL_RISE - LABEL_LH, y1: c.y - LABEL_RISE,
      };
      const clash = placed.some((p) =>
        box.x0 < p.x1 + LABEL_GAP && box.x1 > p.x0 - LABEL_GAP &&
        box.y0 < p.y1 + LABEL_GAP && box.y1 > p.y0 - LABEL_GAP)
        || covered(box, discs, c.key);
      if (clash) { c.el.style.display = "none"; continue; }
      placed.push(box);
      c.el.style.display = "block";
      c.el.textContent = c.text;
      c.el.style.color = c.o.body.color;
      c.el.style.transform =
        `translate(-50%,-100%) translate(${c.x}px, ${c.y - LABEL_RISE}px)`;
      c.el.style.opacity = S.focus === c.key ? "1" : "0.78";
      c.el.classList.toggle("czLabelOn", S.focus === c.key);
    }

    // Birth point label. It marks a place on the surface, so it may only be
    // drawn while that place faces the camera: a label floating over the far
    // side of the Earth is a lie about where you were born. When the point is
    // on the night side (an evening birth, say) it is simply not visible —
    // which is exactly what an observer in space would see.
    // The label is placed outside the planet with a thin leader line so it
    // does not collide with the birth marker itself.
    if (S._birthLabel) {
      const earth = S.objs.earth;
      if (!earth || !S.fire) { S._birthLabel.style.display = "none"; return; }
      const ep = new THREE.Vector3();
      const fp = new THREE.Vector3();
      earth.group.getWorldPosition(ep);
      S.fire.getWorldPosition(fp);
      const normal = fp.clone().sub(ep).normalize();
      const toCam = S.camera.position.clone().sub(ep).normalize();
      const facing = normal.dot(toCam);          // >0: this side faces us
      const earthDist = S.camera.position.distanceTo(ep);
      const v2 = fp.clone().project(S.camera);
      const ok = facing > 0.12 && v2.z < 1
        && Math.abs(v2.x) < 1.1 && Math.abs(v2.y) < 1.1 && earthDist < 60;
      S._birthLabel.style.display = ok ? "block" : "none";
      if (S._birthLeader) S._birthLeader.style.display = ok ? "block" : "none";
      if (ok) {
        const dx = (v2.x * 0.5 + 0.5) * w;
        const dy = (-v2.y * 0.5 + 0.5) * h;
        // Earth centre on screen
        const ec = ep.clone().project(S.camera);
        const ecx = (ec.x * 0.5 + 0.5) * w, ecy = (-ec.y * 0.5 + 0.5) * h;
        // Push the label outward from Earth centre (not inside the globe)
        let ux = dx - ecx, uy = dy - ecy;
        const ul = Math.hypot(ux, uy) || 1;
        ux /= ul; uy /= ul;
        const off = 74;
        const lx = dx + ux * off, ly = dy + uy * off;
        S._birthLabel.style.transform =
          `translate(${lx}px, ${ly}px) translate(-50%,-50%)`;
        // Leader line from the dot to the label
        const len = Math.hypot(lx - dx, ly - dy);
        const ang = Math.atan2(ly - dy, lx - dx);
        S._birthLeader.style.width = len + "px";
        S._birthLeader.style.transform =
          `translate(${dx}px, ${dy}px) rotate(${ang}rad)`;
      }
    }

    // Caption at the tip of the galactic-motion arrow. It belongs to the flow
    // layer, so it must disappear with it and not float over an empty scene.
    if (S._flowLabel) {
      const showFlow = S.showFlow && S.showLabels && S.mode === "system" && S.flowTip;
      if (!showFlow) { S._flowLabel.style.display = "none"; }
      else {
        const v3 = S.flowTip.clone().project(S.camera);
        const ok = v3.z < 1 && Math.abs(v3.x) < 1.05 && Math.abs(v3.y) < 1.05;
        S._flowLabel.style.display = ok ? "block" : "none";
        if (ok) {
          S._flowLabel.style.transform =
            `translate(-50%,-50%) translate(${(v3.x * 0.5 + 0.5) * w}px, ${(-v3.y * 0.5 + 0.5) * h}px)`;
        }
      }
    }
  }

  // ------------------------------------------------------------- sky dome

  function buildSkyDome() {
    if (S.skyRoot) return;
    const root = new THREE.Group();
    root.name = "skydome";
    root.visible = false;
    S.scene.add(root);
    S.skyRoot = root;

    const R = 1000;

    // Horizon ring + compass points.
    const ringPts = [];
    for (let i = 0; i <= 128; i++) {
      const a = TAU * i / 128;
      ringPts.push(new THREE.Vector3(Math.cos(a) * R, 0, Math.sin(a) * R));
    }
    root.add(new THREE.Line(
      new THREE.BufferGeometry().setFromPoints(ringPts),
      new THREE.LineBasicMaterial({ color: 0x3f6a9e, transparent: true, opacity: 0.7 })));

    const grid = new THREE.Group();
    for (const alt of [30, 60]) {
      const pts = [];
      const r = Math.cos(alt * D2R) * R;
      const y = Math.sin(alt * D2R) * R;
      for (let i = 0; i <= 96; i++) {
        const a = TAU * i / 96;
        pts.push(new THREE.Vector3(Math.cos(a) * r, y, Math.sin(a) * r));
      }
      grid.add(new THREE.Line(
        new THREE.BufferGeometry().setFromPoints(pts),
        new THREE.LineBasicMaterial({ color: 0x24405f, transparent: true, opacity: 0.45 })));
    }
    // Meridian and prime vertical: the skeleton of a star globe.
    for (const [dx, dz] of [[1, 0], [0, 1]]) {
      const pts = [];
      for (let i = 0; i <= 96; i++) {
        const a = Math.PI * i / 96;
        pts.push(new THREE.Vector3(Math.cos(a) * R * dx, Math.sin(a) * R, Math.cos(a) * R * dz));
      }
      grid.add(new THREE.Line(
        new THREE.BufferGeometry().setFromPoints(pts),
        new THREE.LineBasicMaterial({ color: 0x1e3550, transparent: true, opacity: 0.4 })));
    }
    root.add(grid);

    const compass = [["С", 0], ["В", 90], ["Ю", 180], ["З", 270]];
    for (const [label, az] of compass) {
      const sprite = labelSprite(label, "#8fc4ff", 38);
      sprite.position.copy(azaltToScene(0, az, R * 0.985));
      root.add(sprite);
    }

    // Ground disc, so "below the horizon" is visibly below.
    const ground = new THREE.Mesh(
      new THREE.CircleGeometry(R * 0.999, 96),
      new THREE.MeshBasicMaterial({
        color: 0x060b14, transparent: true, opacity: 0.92,
        side: THREE.DoubleSide, depthWrite: false,
      }));
    ground.rotation.x = -Math.PI / 2;
    ground.position.y = -0.5;
    root.add(ground);
    S.skyGround = ground;

    S.skyStars = [];
    S.skyConst = new THREE.Group();
    root.add(S.skyConst);
    S.skyBodies = [];
    S.skyHighlights = new THREE.Group();
    root.add(S.skyHighlights);
  }

  let _textCache = {};
  // A wide canvas with the font fitted to the word: a square 128 px canvas
  // clipped «Близнецы» and made every label read as a blur.
  function textTexture(text, color) {
    const key = text + "|" + color;
    if (_textCache[key]) return _textCache[key];
    const w = 512, h = 128;
    const c = document.createElement("canvas");
    c.width = w; c.height = h;
    const ctx = c.getContext("2d");
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    let size = 78;
    while (size > 22) {
      ctx.font = `600 ${size}px 'Segoe UI', system-ui, sans-serif`;
      if (ctx.measureText(text).width <= w - 28) break;
      size -= 4;
    }
    ctx.shadowColor = color;
    ctx.shadowBlur = 14;
    ctx.fillStyle = color;
    ctx.fillText(text, w / 2, h / 2);
    const tex = new THREE.CanvasTexture(c);
    _textCache[key] = tex;
    return tex;
  }

  // A text sprite keeps the 4:1 aspect of the canvas, so letters are never
  // stretched sideways.
  function labelSprite(text, color, height) {
    const s = new THREE.Sprite(new THREE.SpriteMaterial({
      map: textTexture(text, color), transparent: true, depthWrite: false,
    }));
    s.scale.set(height * 4, height, 1);
    return s;
  }

  // Fills the dome for the current payload: every star and body at its true
  // alt/az for the viewed moment, with the birth-moment ones highlighted.
  function populateSky() {
    if (!S.skyRoot || !S.data) return;
    const root = S.skyRoot;
    const lst = (S.data.view && S.data.view.lst) || 0;
    const lat = (S.data.profile && S.data.profile.lat) || 0;
    const birthIds = new Set((S.data.birth && S.data.birth.stars_above) || []);
    const R = 900;

    // Clear previous run.
    S.pickables = S.pickables.filter((p) => !p.userData.sky);
    for (const g of [S.skyStars, S.skyConst, S.skyBodies, S.skyHighlights]) {
      if (g && g.children) {
        while (g.children.length) {
          const c = g.children[g.children.length - 1];
          g.remove(c);
          if (c.geometry) c.geometry.dispose();
          if (c.material && c.material.map && c.material.map.__own) c.material.map.dispose();
        }
      }
    }
    S.skyConst = new THREE.Group();
    root.add(S.skyConst);
    S.skyStars = new THREE.Group();
    root.add(S.skyStars);
    S.skyBodies = new THREE.Group();
    root.add(S.skyBodies);
    S.skyHighlights = new THREE.Group();
    root.add(S.skyHighlights);

    const stars = (S.sky && S.sky.stars) || [];
    const n = stars.length;
    const pos = new Float32Array(n * 3);
    const col = new Float32Array(n * 3);
    const size = new Float32Array(n);
    const c = new THREE.Color();

    stars.forEach((s, i) => {
      const { alt, az } = altaz(s.ra, s.dec, lst, lat);
      const v = azaltToScene(alt, az, R);
      pos[i * 3] = v.x; pos[i * 3 + 1] = v.y; pos[i * 3 + 2] = v.z;
      c.set(s.color || "#cfe4ff");
      const born = birthIds.has(s.id);
      col[i * 3] = c.r; col[i * 3 + 1] = c.g; col[i * 3 + 2] = c.b;
      // Stars that stood above the horizon at birth are drawn brighter: the
      // «what shone for you» layer, straight from the server's answer.
      size[i] = Math.max(1.5, 9.0 - (s.mag + 1.5) * 1.5) * (born ? 1.35 : 1);
    });

    const geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.BufferAttribute(pos, 3));
    geo.setAttribute("color", new THREE.BufferAttribute(col, 3));
    geo.setAttribute("aSize", new THREE.BufferAttribute(size, 1));
    const mat = new THREE.ShaderMaterial({
      uniforms: { uPixel: { value: Math.min(window.devicePixelRatio || 1, 2) } },
      vertexShader: `
        uniform float uPixel;
        attribute float aSize;
        varying vec3 vColor;
        void main() {
          vColor = color;
          vec4 mv = modelViewMatrix * vec4(position, 1.0);
          gl_PointSize = aSize * uPixel * (820.0 / -mv.z);
          gl_Position = projectionMatrix * mv;
        }`,
      fragmentShader: `
        varying vec3 vColor;
        void main() {
          vec2 d = gl_PointCoord - vec2(0.5);
          float r = length(d);
          if (r > 0.5) discard;
          float a = smoothstep(0.5, 0.05, r);
          gl_FragColor = vec4(vColor, a);
        }`,
      transparent: true, depthWrite: false, vertexColors: true,
      blending: THREE.AdditiveBlending,
    });
    const pts = new THREE.Points(geo, mat);
    pts.frustumCulled = false;
    S.skyStars.add(pts);

    // Constellation figures, transformed to the dome.
    const seenV = new Set();
    const vpos = [];
    for (const con of (S.sky && S.sky.constellations) || []) {
      const segs = [];
      for (const seg of con.lines) {
        for (let i = 0; i < seg.length - 1; i++) {
          const a = altaz(seg[i][0], seg[i][1], lst, lat);
          const b = altaz(seg[i + 1][0], seg[i + 1][1], lst, lat);
          // Skip a segment that dips below the ground: a line through the
          // floor reads as a mistake, not as the far side of the sky.
          if (a.alt < -2 || b.alt < -2) continue;
          segs.push(azaltToScene(a.alt, a.az, R * 0.995),
                    azaltToScene(b.alt, b.az, R * 0.995));
        }
        // Vertex dots, same as in the system view: the catalogue stops at
        // magnitude 4.6, so without these a figure has corners with no star.
        for (const pt of seg) {
          const aa = altaz(pt[0], pt[1], lst, lat);
          if (aa.alt < -2) continue;
          const k = pt[0].toFixed(2) + ":" + pt[1].toFixed(2);
          if (seenV.has(k)) continue;
          seenV.add(k);
          const v = azaltToScene(aa.alt, aa.az, R * 0.995);
          vpos.push(v.x, v.y, v.z);
        }
      }
      if (!segs.length) continue;
      const line = thickLineMesh(segs, con.zodiac ? 0xffb84d : 0x6f9be0,
        con.zodiac ? 0.78 : 0.7, R * 0.0026);
      line.renderOrder = 2;
      line.userData.con = con;
      line.userData.key = "con:" + con.key;
      line.userData.sky = true;
      S.skyConst.add(line);
      S.pickables.push(line);
    }
    if (vpos.length) {
      const vgeo = new THREE.BufferGeometry();
      vgeo.setAttribute("position", new THREE.BufferAttribute(new Float32Array(vpos), 3));
      const vpts = new THREE.Points(vgeo, new THREE.PointsMaterial({
        color: 0xdfeaff, size: 2.6, sizeAttenuation: false,
        transparent: true, opacity: 0.95, depthWrite: false,
        blending: THREE.AdditiveBlending,
      }));
      vpts.renderOrder = 2;
      vpts.frustumCulled = false;
      S.skyConst.add(vpts);
    }
    S.skyConst.visible = S.showConst;

    // Bodies on the dome.
    const showBodies = (S.data.bodies || []).filter((b) => b.key !== "earth");
    for (const b of showBodies) {
      const { alt, az } = altaz(b.ra, b.dec, lst, lat);
      const up = alt > -3;
      const v = azaltToScene(alt, az, R * 0.97);
      const sprite = new THREE.Sprite(new THREE.SpriteMaterial({
        map: glowTexture(b.color), color: new THREE.Color(b.color),
        transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
        opacity: up ? 0.95 : 0.18,
      }));
      const k = b.key === "sun" || b.key === "moon" ? 74 : 48;
      sprite.scale.set(k, k, 1);
      sprite.position.copy(v);
      sprite.userData.key = b.key;
      sprite.userData.body = b;
      sprite.userData.sky = true;
      S.skyBodies.add(sprite);
      S.pickables.push(sprite);

      const label = labelSprite(b.ru, b.color, 22);
      label.position.copy(azaltToScene(alt, az, R * 0.94));
      label.material.opacity = up ? 0.88 : 0.15;
      S.skyBodies.add(label);
    }
  }

  let _glowCache = {};
  function glowTexture(color) {
    if (_glowCache[color]) return _glowCache[color];
    const c = document.createElement("canvas");
    c.width = c.height = 64;
    const ctx = c.getContext("2d");
    const g = ctx.createRadialGradient(32, 32, 0, 32, 32, 32);
    g.addColorStop(0, "rgba(255,255,255,1)");
    g.addColorStop(0.35, "rgba(255,255,255,0.55)");
    g.addColorStop(1, "rgba(255,255,255,0)");
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, 64, 64);
    const tex = new THREE.CanvasTexture(c);
    _glowCache[color] = tex;
    return tex;
  }

  // --------------------------------------------------------------- console

  function renderConsole() {
    const d = S.data;
    if (!d) return;
    const p = d.profile || {};

    const guest = !S.profileId;
    // Гость с анкетой — это его день рождения (предпросмотр): подписи как у
    // зарегистрированного. Гостю без анкеты — честное «небо сейчас».
    const hasBirth = !!S.profileId || !!S.guestBirth;
    $("#cosmosPerson").textContent = (!hasBirth)
      ? "Небо сейчас · заполните анкету — и планеты встанут на ваш день рождения"
      : `${p.name || "—"} · ${fmtDate(p.date)}${p.time_known === false ? " · время не указано" : ", " + p.time} · ${p.place || ""}`;
    $("#cosmosWhen").textContent =
      (d.view && d.view.is_birth && hasBirth ? "Небо в момент рождения · " : "") +
      `${fmtDate(d.view.date)}, ${d.view.time}`;
    const back = $("#czDateBirth");
    if (back) back.hidden = !hasBirth;

    renderBodiesPanel();
    renderZodiacPanel();
    renderBirthPanel();
    renderCalcPanel();
    renderLegend();
  }

  function renderBodiesPanel() {
    const d = S.data;
    const rows = (d.bodies || []).map((b) => {
      const retro = b.retro ? '<span class="czBadge czRetro" title="Ретроград">R</span>' : "";
      const above = b.alt > 0 ? '<span class="czBadge czUp" title="Над горизонтом">↑</span>' : "";
      const phase = b.phase ? `<span class="czMini">${esc(b.phase)} · ${Math.round((b.illum || 0) * 100)}%</span>` : "";
      return `<button type="button" class="czRow" data-body="${b.key}">
        <span class="czDot" style="background:${b.color};box-shadow:0 0 10px ${b.color}"></span>
        <span class="czRowMain">
          <b>${esc(b.ru)}</b> <i>${esc(b.sym)}</i>
          <span class="czMini">${esc(b.sign)} ${num(b.degree, 1)}°${phase ? " · " + phase : ""}</span>
        </span>
        <span class="czRowSide">${above}${retro}</span>
      </button>`;
    }).join("");

    const retro = (d.sky && d.sky.retrograde) || [];
    const el = (d.sky && d.sky.elements) || {};
    const elMax = Math.max(1, ...Object.values(el));

    $("#czPanel-bodies").innerHTML = `
      <div class="czSection">
        <div class="czSectionHead">Небо сейчас <span class="czTag">${retro.length ? "ретро: " + retro.length : "все прямые"}</span></div>
        <div class="czElements">
          ${Object.entries(el).map(([k, v]) => `
            <div class="czEl">
              <span class="czElName">${esc(k)}</span>
              <span class="czElBar"><i style="width:${Math.round(v / elMax * 100)}%;background:${elColor(k)}"></i></span>
              <span class="czElVal">${v}</span>
            </div>`).join("")}
        </div>
      </div>
      <div class="czSection">
        <div class="czSectionHead">Светила <span class="czTag">${(d.bodies || []).length}</span></div>
        <div class="czList">${rows}</div>
      </div>
      <p class="czFoot">Клик по строке — приблизить светило. Буква R — ретроградное движение (оптический эффект), ↑ — было над горизонтом в этот момент.</p>`;
  }

  function elColor(k) {
    return { "огонь": "#ff8a5c", "земля": "#7dd3a0",
      "воздух": "#7dd3fc", "вода": "#60a5fa" }[k] || "#8ba0c0";
  }

  function renderZodiacPanel() {
    const z = (S.data && S.data.zodiac) || [];
    const bodies = (S.data && S.data.bodies) || [];
    const sunSign = z.find((x) => x.natal_here);

    // Which of this person's planets sit in each sign, at the birth moment.
    const occupants = {};
    for (const b of bodies) {
      if (!b.sign) continue;
      (occupants[b.sign] = occupants[b.sign] || []).push(b);
    }
    const sunBody = bodies.find((b) => b.key === "sun");

    $("#czPanel-zodiac").innerHTML = `
      <div class="czSection">
        <div class="czSectionHead">Зачем эта вкладка</div>
        <p class="czFoot">Зодиак — это пояс на небе, по которому за год ходит Солнце.
        Его делят на 12 секторов по 30° и называют знаками. Вкладка отвечает на один
        вопрос: <b>в каком секторе неба была каждая планета в минуту вашего
        рождения</b>. Кликните знак — увидите его характер и какие светила в нём
        стоят именно у вас.</p>
      </div>
      <div class="czSection">
        <div class="czSectionHead">Ваш знак Солнца <span class="czTag">${sunSign ? esc(sunSign.sign) + " " + esc(sunSign.symbol) : "—"}</span></div>
        ${sunSign ? `<p class="czFoot">${esc(sunSign.adult)}
        ${sunBody ? `Солнце стояло в ${num(sunBody.degree, 1)}° этого знака.` : ""}
        Управляет знаком <b>${esc(sunSign.ruler)}</b>.</p>` : ""}
      </div>
      <div class="czSection">
        <div class="czSectionHead">12 знаков и ваши планеты в них <span class="czTag">${bodies.length} светил</span></div>
        <div class="czZodiac">
          ${z.map((s) => {
            const occ = occupants[s.sign] || [];
            return `
            <button type="button" class="czSign ${s.natal_here ? "on" : ""}"
                    data-sign="${esc(s.sign)}" style="--zc:${s.color}">
              <span class="czSignSym">${esc(s.symbol)}</span>
              <span class="czSignName">${esc(s.sign)}</span>
              <span class="czSignEl">${esc(s.element)} · ${esc(s.dates || "")}</span>
              <span class="czSignOcc">${occ.length
                ? occ.map((b) => `<i style="color:${b.color}">${esc(b.sym)}</i>`).join("")
                : '<i class="czSignEmpty">пусто</i>'}</span>
            </button>`;
          }).join("")}
        </div>
        <p class="czFoot">Значки внутри плитки — планеты, которые стояли в этом знаке
        в вашу минуту. Пустая плитка — знак без светил. Красная рамка — ваш знак
        Солнца.</p>
      </div>
      <div class="czSection">
        <div class="czSectionHead">Что это значит</div>
        <p class="czFoot">Знак — это сектор эклиптики, а не созвездие: из-за прецессии
        Солнце сегодня проходит на 24° позже, поэтому знак и реальное созвездие
        расходятся. Вкладка «Рождение» показывает оба. Границы знаков тропического
        зодиака жёсткие: 0° Овна привязан к дню весеннего равноденствия.</p>
      </div>`;
  }

  function renderBirthPanel() {
    const b = (S.data && S.data.birth) || {};
    const rows = (list) => list.map((x) => `
      <span class="czChip" style="--cc:${x.color}">
        <i>${esc(x.sym)}</i>${esc(x.ru)}
        <em>${x.alt > 0 ? "+" : ""}${num(x.alt, 0)}°</em>
      </span>`).join("");

    const infl = (b.influences || []).map((x) => `
      <div class="czInfluence">
        <span class="czDot" style="background:${x.color}"></span>
        <div><b>${esc(x.ru)}</b> ${esc(x.sym)} в ${esc(x.sign)}
          <p>${esc(x.why)}</p></div>
      </div>`).join("");

    const now = !!(b && b.now);
    $("#czPanel-birth").innerHTML = `
      <div class="czSection">
        <div class="czSectionHead">${now ? "Небо на сейчас" : "Ваша точка рождения"} <span class="czTag">${esc(b.local_str || "")}</span></div>
        ${b.time_known === false && !now
          ? `<p class="czFoot"><b>Время рождения не указано</b> — небо посчитано
             на 14:00, поэтому асцендент, MC и Луна приблизительны.</p>`
          : ""}
        ${now
          ? `<p class="czFoot">Это небо прямо сейчас — планеты и звёзды в эту
             минуту. Чтобы увидеть небо своего дня рождения и точку рождения,
             заполните анкету.</p>`
          : `<p class="czFoot">Эта вкладка показывает, что было над вашим горизонтом в
             минуту и место рождения. Всё считается так: берём координаты города, дату и
             время — и по формулам астрономии получаем, где на небе находились Солнце,
             Луна и планеты, а также, какие звёзды «горели» в вашу минуту.</p>`}
      </div>

      <div class="czSection">
        <div class="czSectionHead">Словарь терминов</div>
        <div class="czGlossary">
          <div class="czGlossaryItem">
            <b>Над горизонтом</b> — светило сейчас выше линии, где небо встречается
            с Землёй. Его видно, если нет зданий и деревьев. Угловая высота: чем
            больше число, тем выше.
          </div>
          <div class="czGlossaryItem">
            <b>Под горизонтом</b> — светило скрыто за горизонтом. Оно на небе, но
            не видно: Земля закрыла. В астрологии это «неактивная» позиция.
          </div>
          <div class="czGlossaryItem">
            <b>Асцендент (восходящий знак)</b> — знак зодиака, который поднимался
            над восточным горизонтом в вашу минуту. Рассчитывается по точным координатам
            места рождения: Земля вращается, и каждые ~4 минуты над горизонтом
            появляется новый градус зодиака.
          </div>
          <div class="czGlossaryItem">
            <b>MC (Medium Coeli)</b> — высшая точка небесного свода, зенит эклиптики.
            Показывает знак, который был на юге в вашу минуту. MC — это «карьера»,
            «внешняя роль» человека.
          </div>
          <div class="czGlossaryItem">
            <b>Звезда на восходе</b> — яркая звезда, которая стояла низко над
            восточным горизонтом в минуту рождения. Считается как «невидимый
            помощник»: она не видна из-за тумана и облаков, но «работает» на фоне
            неба.
          </div>
          ${now ? "" : `
          <div class="czGlossaryItem">
            <b>Огонь рождения</b> — маленькая точка на карте мира, отмеченная
            оранжевым. Это город рождения, где вы появились на свет. Кликните по
            ней, чтобы увидеть карточку.
          </div>`}
          <div class="czGlossaryItem">
            <b>«Что влияло»</b> — планеты, которые находились в ключевых углах
            неба (над горизонтом, на Асценденте, на MC). Считаются по углу
            между светилом и этими точками: чем ближе к 0°, тем сильнее связь.
          </div>
        </div>
      </div>

      <div class="czSection">
        <div class="czSectionHead">Ключевые точки</div>
        <div class="czBirthGrid">
          <div><span>Асцендент</span><b>${esc((b.ascendant || {}).sign || "—")} ${esc((b.ascendant || {}).symbol || "")}</b></div>
          <div><span>MC</span><b>${esc((b.mc || {}).sign || "—")} ${esc((b.mc || {}).symbol || "")}</b></div>
          <div><span>Солнце в знаке</span><b>${esc(sunSignOf())}</b></div>
          <div><span>Созвездие Солнца</span><b>${esc(b.sun_constellation || "—")}</b></div>
          <div><span>Китайский год</span><b>${esc((b.chinese || {}).animal || "—")}</b></div>
          <div><span>Стихия неба</span><b>${esc(b.dominant_element || "—")}</b></div>
        </div>
      </div>
      ${now ? "" : `
      <div class="czSection">
        <div class="czSectionHead">Ваш огонь рождения</div>
        <p class="czFoot">Точка на Земле: ${num(b.lat, 3)}°, ${num(b.lon, 3)}° —
        там, где вы появились на свет. Нажмите на огонёк на планете, чтобы
        открыть карточку.</p>
      </div>`}
      <div class="czSection">
        <div class="czSectionHead">Над горизонтом</div>
        <div class="czChips">${rows(b.above || []) || '<span class="czMini">—</span>'}</div>
      </div>
      <div class="czSection">
        <div class="czSectionHead">Под горизонтом</div>
        <div class="czChips">${rows(b.below || []) || '<span class="czMini">—</span>'}</div>
      </div>
      ${b.rising_star ? `<div class="czSection">
        <div class="czSectionHead">Звезда на восходе</div>
        <p class="czFoot"><b style="color:#ffd88a">${esc(b.rising_star.ru)}</b>
        — в момент рождения стояла низко над восточным горизонтом
        (${num(b.rising_star.alt, 1)}°).</p></div>` : ""}
      ${infl ? `<div class="czSection">
        <div class="czSectionHead">Что влияло</div>${infl}</div>` : ""}
      <div class="czSection">
        <div class="czSectionHead">Коротко</div>
        <ul class="czSummary">${(b.summary || []).map((s) => `<li>${esc(s)}</li>`).join("")}</ul>
        <div class="czKidBox">
          <span>Для ребёнка</span>
          <ul>${(b.summary_kid || []).map((s) => `<li>${esc(s)}</li>`).join("")}</ul>
        </div>
      </div>`;
  }

  function sunSignOf() {
    const z = (S.data && S.data.zodiac) || [];
    const hit = z.find((x) => x.natal_here);
    return hit ? hit.sign : "—";
  }

  function renderCalcPanel() {
    const d = S.data;
    const aspects = (d.aspects || []).map((a) => `
      <div class="czAspect ${a.natal ? "natal" : ""}">
        <span class="czAspectPair">
          <i style="color:${a.a_color}">${esc(a.a_sym)}</i>
          <span class="czAspectName">${esc(a.name)}</span>
          <i style="color:${a.b_color}">${esc(a.b_sym)}</i>
        </span>
        <span class="czAspectMeta">${esc(a.a_ru)} — ${esc(a.b_ru)}</span>
        <span class="czAspectSep">${num(a.sep, 1)}°</span>
      </div>`).join("");

    const scale = d.scale || {};
    const jd = d.view.jd;
    const lst = d.view.lst;
    const lon = d.profile.lon || 0;
    const lat = d.profile.lat || 0;
    const utc = d.profile.utc || 0;

    // The Julian day, recomputed here from the viewed date so the panel can
    // show every term of the formula, not just the answer.  We use d.view
    // (the date the user is looking at), not d.profile (the birth date).
    const vdate = d.view.date || d.profile.date || "2000-01-01";
    const vtime = d.view.time || d.profile.time || "12:00";
    const [Y, M, D] = String(vdate).split("-").map(Number);
    const [hh, mi] = String(vtime).split(":").map(Number);
    const UT = hh + mi / 60 - utc;
    const Yy = M <= 2 ? Y - 1 : Y;
    const Mm = M <= 2 ? M + 12 : M;
    const A = Math.floor(Yy / 100);
    const B = 2 - A + Math.floor(A / 4);
    const jd0 = Math.floor(365.25 * (Yy + 4716)) + Math.floor(30.6001 * (Mm + 1))
      + D + B - 1524.5;

    const gmst = ((280.46061837 + 360.98564736629 * (jd - 2451545.0)) % 360 + 360) % 360;
    const hms = (deg) => {
      const t = ((deg / 15) % 24 + 24) % 24;
      const H = Math.floor(t), Mi = Math.floor((t - H) * 60);
      const S = Math.round(((t - H) * 60 - Mi) * 60);
      return `${String(H).padStart(2, "0")}:${String(Mi).padStart(2, "0")}:${String(S).padStart(2, "0")}`;
    };

    const sun = d.sun || {};
    const H = ((lst - sun.ra) % 360 + 360) % 360;
    const Hr = H > 180 ? H - 360 : H;

    // All bodies: what the console's numbers are made of.
    const bodyRows = (d.bodies || []).filter((b) => b.key !== "earth").map((b) => `
      <tr>
        <td style="color:${b.color}">${esc(b.sym)}&thinsp;${esc(b.ru)}</td>
        <td>${num(b.lon, 2)}°</td>
        <td>${num(b.ra / 15, 3)} ч</td>
        <td>${num(b.dec, 2)}°</td>
        <td>${num(b.alt, 1)}°</td>
      </tr>`).join("");

    // Aspect arithmetic with the real pair, so the row in the list above has
    // a number behind it.
    const asp = (d.aspects || [])[0];
    const aspLine = asp
      ? `<div class="czCalcLine">${esc(asp.a_sym)} λ = ${num(asp.a_lon, 2)}°, `
        + `${esc(asp.b_sym)} λ = ${num(asp.b_lon, 2)}° → Δ = ${num(asp.angle + asp.sep, 2)}°, `
        + `от ${esc(asp.name)} (${num(asp.angle, 0)}°) — <b>${num(asp.sep, 2)}°</b></div>`
      : '<div class="czCalcLine">Точных аспектов нет.</div>';

    $("#czPanel-calc").innerHTML = `
      <div class="czSection">
        <div class="czSectionHead">Аспекты <span class="czTag">${(d.aspects || []).length}</span></div>
        <p class="czFoot">Аспект — угол между двумя светилами. Когда он близок к
        0°, 60°, 90°, 120° или 180°, планеты «разговаривают» друг с другом:
        помогают или спорят.</p>
        <div class="czAspects">${aspects || '<p class="czFoot">Точных аспектов нет.</p>'}</div>
        <p class="czFoot">${(d.aspects || []).some((a) => a.natal)
          ? "Светлые строки — аспекты момента рождения." : ""}</p>
      </div>

      <div class="czSection">
        <div class="czSectionHead">Как считается · ваши числа</div>
        <p class="czFoot">Шесть шагов от даты рождения до картинки. Всё посчитано
        по вашим данным, без интернета и без таблиц.</p>

        <p class="czCalcLabel">1 · Дата и время → юлианская дата</p>
        <div class="czCalcLine">UT = ${num(hh, 0)}:${String(mi).padStart(2, "0")} − ${num(utc, 0)} ч (UTC) = <b>${num(UT, 2)}</b></div>
        <div class="czCalcLine">JD = ⌊365,25·(Y+4716)⌋ + ⌊30,6001·(M+1)⌋ + D + B − 1524,5</div>
        <div class="czCalcLine">&nbsp;&nbsp;&nbsp;= ${Math.floor(365.25 * (Yy + 4716))} + ${Math.floor(30.6001 * (Mm + 1))} + ${D} + (${B}) − 1524,5 = <b>${num(jd0, 4)}</b> + ${num(UT / 24, 4)}</div>
        <div class="czCalcLine">JD = <b>${num(jd, 5)}</b></div>

        <p class="czCalcLabel">2 · Юлианская дата → звёздное время</p>
        <div class="czCalcLine">GMST = 280,4606 + 360,9856·(JD − 2451545) mod 360 = <b>${num(gmst, 4)}°</b> · ${hms(gmst)}</div>
        <div class="czCalcLine">LST = GMST + λ<sub>долг</sub> = ${num(gmst, 3)}° + ${num(lon, 4)}° = <b>${num(lst, 4)}°</b> · ${hms(lst)}</div>

        <p class="czCalcLabel">3 · Эклиптика → экватор (наклон ε = ${num(OBLIQUITY, 4)}°)</p>
        <div class="czCalcLine">sin δ = sin ε · sin λ,&nbsp; tan α = cos ε · tan λ</div>
        <div class="czCalcLine">Солнце: λ = ${num(sun.lon, 3)}° → α = <b>${num(sun.ra / 15, 3)} ч</b>, δ = <b>${num(sun.dec, 2)}°</b></div>

        <p class="czCalcLabel">4 · Экватор → горизонт (φ = ${num(lat, 4)}°)</p>
        <div class="czCalcLine">H = LST − α = ${num(lst, 2)}° − ${num(sun.ra, 2)}° = <b>${num(Hr, 2)}°</b></div>
        <div class="czCalcLine">sin h = sin φ·sin δ + cos φ·cos δ·cos H → h = <b>${num(sun.alt, 2)}°</b></div>

        <p class="czCalcLabel">5 · Долгота → знак зодиака</p>
        <div class="czCalcLine">${num(sun.lon, 2)}° ÷ 30° = ${num(sun.lon / 30, 3)} → сектор ${num(sun.sign_index, 0)}, остаток <b>${num(sun.degree, 2)}°</b> → ${esc(sun.sign)}</div>

        <p class="czCalcLabel">6 · Аспект</p>
        ${aspLine}

        <p class="czCalcLabel">Все светила</p>
        <table class="czCalcTable">
          <tr><th></th><th>λ экл.</th><th>α восх.</th><th>δ скл.</th><th>h выс.</th></tr>
          ${bodyRows}
        </table>
      </div>

      <div class="czSection">
        <div class="czSectionHead">Масштаб сцены</div>
        <p class="czFoot">${esc(scale.note || "")}</p>
        <div class="czScaleRow">
          <span>Сжатие орбит</span><b>k = ${num(scale.orbit_k, 1)} · r^${num(scale.orbit_pow, 2)}</b>
        </div>
      </div>`;
  }

  function renderLegend() {
    const l = (S.data && S.data.legend) || [];
    $("#cosmosLegend").innerHTML = l.map((x) => `
      <span class="czLegendItem"><i style="background:${x.color}"></i>${esc(x.label)}</span>`).join("");
  }

  // ------------------------------------------------------------------ card

  function hideCard() {
    const el = $("#cosmosCard");
    if (el) el.hidden = true;
    // На телефоне панель кнопок внизу уезжает, пока открыта карточка:
    // иначе они делят между собой и без того короткий экран.
    const stage = $("#cosmosStage");
    if (stage) stage.classList.remove("cardOpen");
  }

  function showCard(html) {
    const el = $("#cosmosCard");
    $("#cosmosCardBody").innerHTML = html;
    el.hidden = false;
    el.classList.remove("czIn");
    void el.offsetWidth;
    el.classList.add("czIn");
    const stage = $("#cosmosStage");
    if (stage) stage.classList.add("cardOpen");
    // Тело карточки всегда начинается сверху: иначе после долгой карточки
    // следующая открывалась бы прокрученной в середину.
    const body = $("#cosmosCardBody");
    if (body) body.scrollTop = 0;
  }

  function openBody(key) {
    const b = bodyByKey(key);
    if (!b) return;
    S.sel = key;
    const t = b.text || {};
    const ph = b.phys || {};
    const ring = b.scene && b.scene.ring
      ? `<div><span>Кольца</span><b>${num((b.scene.ring.inner || 0) * 100, 0)}–${num((b.scene.ring.outer || 0) * 100, 0)} % радиуса</b></div>` : "";

    showCard(`
      <div class="czCardTop" style="--bc:${b.color}">
        <span class="czCardSym">${esc(b.sym)}</span>
        <div>
          <h3>${esc(b.ru)}</h3>
          <p>${esc(b.sign)} ${num(b.degree, 1)}° · ${b.alt > 0 ? "над горизонтом" : "под горизонтом"}
          ${b.retro ? ' · <b class="czRetroText">ретроград</b>' : ""}</p>
        </div>
        <span class="czCardAlt">${num(b.alt, 0)}°</span>
      </div>

      ${b.phase ? `<div class="czCardPhase">${esc(b.phase)} · освещено ${Math.round((b.illum || 0) * 100)}%</div>` : ""}

      <div class="czCardText">
        <div class="czKid"><span>Ребёнку</span><p>${esc(t.kid || "")}</p></div>
        <p class="czAdult">${esc(t.adult || "")}</p>
        <p class="czFact"><b>Факт.</b> ${esc(t.fact || "")}</p>
      </div>

      <div class="czCardGrid">
        <div><span>Диаметр</span><b>${num(ph.diameter_km)} км</b></div>
        <div><span>Масса</span><b>${ph.mass_earth === 1 ? "= Земля" : num(ph.mass_earth, ph.mass_earth < 1 ? 4 : 2) + " Земли"}</b></div>
        <div><span>Гравитация</span><b>${num(ph.gravity, 2)} м/с²</b></div>
        <div><span>Сутки</span><b>${ph.day_hours === null ? "—" : num(ph.day_hours, 1) + " ч"}</b></div>
        <div><span>Год</span><b>${ph.year_days === null ? "—" : num(ph.year_days) + " сут"}</b></div>
        <div><span>Луны</span><b>${ph.moons}</b></div>
        <div><span>Температура</span><b>${num(ph.temp_c)} °C</b></div>
        <div><span>Расстояние</span><b>${num(ph.distance_au, 3)} а.е.</b></div>
        ${ring}
      </div>

      <div class="czCardTags">${(b.tags || []).map((x) => `<span>${esc(x)}</span>`).join("")}</div>
      <p class="czCardInfl">${esc(b.influence || "")}</p>

      <div class="czCardNow">
        <span>Сейчас</span>
        <b>${esc(b.now.sign)} ${num(b.now.degree, 1)}°</b>
        ${b.now.retro ? '<em class="czRetroText">R</em>' : ""}
      </div>
      <div class="czCardActions">
        <button type="button" class="czBtn" data-act="fly">Приблизиться</button>
        <button type="button" class="czBtn" data-act="sky">На моём небе</button>
      </div>
    `);

    bindCardActions();
  }

  function openConstellation(con) {
    if (!con) return;
    S.sel = "con:" + con.key;
    // A constellation is a drawing, not a thing: the card says so, then gives
    // the one fact worth remembering about this particular figure.
    const stars = (S.sky && S.sky.stars) || [];
    const inside = stars.filter((s) => s.const === con.key);
    const bright = inside.length
      ? inside.reduce((a, b) => (a.mag <= b.mag ? a : b)) : null;
    const lines = (con.lines || []).reduce((n, seg) => n + seg.length - 1, 0);

    // The stars of this figure, brightest first. Each row is a button: the
    // list is the way from «a line on the sky» to «that particular sun», so
    // it has to be walkable, not just counted.
    const rows = inside.slice().sort((a, b) => a.mag - b.mag).map((s) => `
      <button type="button" class="czConStar" data-star="${esc(s.id)}">
        <i style="background:${esc(s.color || "#cfe4ff")}"></i>
        <span class="nm">${esc(s.ru)}</span>
        <span class="mg">${num(s.mag, 2)}ᵐ</span>
      </button>`).join("");

    showCard(`
      <div class="czCardTop" style="--bc:${con.zodiac ? "#ffb84d" : "#7ea6e8"}">
        <span class="czCardSym">✦</span>
        <div>
          <h3>${esc(con.ru)}</h3>
          <p>${esc(con.en || "")} · ${con.zodiac ? "зодиакальное" : "созвездие"}</p>
        </div>
        <span class="czCardAlt">${lines}</span>
      </div>
      <div class="czCardText">
        <p class="czAdult">${esc(con.note || "Созвездие — участок неба, который люди договорились считать фигурой.")}</p>
      </div>
      <div class="czCardGrid">
        <div><span>Фигура</span><b>${lines} линий</b></div>
        <div><span>Блеск ярчайшей</span><b>${bright ? num(bright.mag, 2) + "ᵐ" : "—"}</b></div>
      </div>
      <details class="czConStars" ${S._conStarsOpen ? "open" : ""}>
        <summary>Звёзды созвездия · ${inside.length}
          <small>нажмите на звезду — подлечу к ней</small></summary>
        <div class="czConStarList">${rows || '<p class="note">В этом созвездии нет звёзд ярче 4.6ᵐ.</p>'}</div>
      </details>
      <p class="czCardInfl">Линии — не физические связи: звёзды фигуры обычно
      далеки друг от друга и лишь случайно оказались на одном луче зрения.
      Созвездие — это рамка на небе, а не объект в пространстве.</p>
    `);

    const d = $("#cosmosCard .czConStars");
    if (d) d.addEventListener("toggle", () => { S._conStarsOpen = d.open; });
    $$("#cosmosCard .czConStar").forEach((b) => {
      b.onclick = () => focusStar(inside.find((s) => s.id === b.dataset.star));
    });
    bindCardActions();
  }

  // Fly to a star. In the system view the star is a point on the sphere at
  // infinity, so the camera is moved out to it and aimed back along the
  // radius: the star ends up in the middle of the frame with the rest of the
  // sky behind it. Under the dome the observer cannot travel, so the view is
  // turned toward the star and narrowed instead — which is exactly what a
  // person does standing on the ground.
  function focusStar(s) {
    if (!s) return;
    S.sel = "star:" + s.id;
    if (S.mode === "sky") {
      const lst = (S.data.view && S.data.view.lst) || 0;
      const lat = (S.data.profile && S.data.profile.lat) || 0;
      const aa = altaz(s.ra, s.dec, lst, lat);
      if (aa.alt > -4) {
        // azaltToScene maps az to the scene yaw as (az - 90); the sky camera
        // looks along that same yaw, so the two agree without an offset.
        skyView.yaw = (aa.az - 90) * D2R;
        skyView.pitch = Math.max(-1.15, Math.min(1.25, aa.alt * D2R));
        skyView.fov = 30;
      }
    } else {
      const p = radecToVec(s.ra, s.dec, R_SKY * 0.985);
      const dir = p.clone().negate().normalize();     // look from inside out
      cam.target.copy(p);
      cam.dist = 900;
      cam.theta = Math.atan2(dir.z, dir.x);
      cam.phi = Math.acos(Math.max(-1, Math.min(1, dir.y)));
      S.focus = null;
      S.fitDist = false;
    }
    S._hitTime = performance.now();
    openStar(s);
  }

  function openStar(s) {
    if (!s) return;
    S.sel = "star:" + s.id;
    showCard(`
      <div class="czCardTop" style="--bc:${s.color}">
        <span class="czCardSym">✦</span>
        <div>
          <h3>${esc(s.ru)}</h3>
          <p>${esc(s.en || "")} ${s.bayer ? "· " + esc(s.bayer) : ""} · ${esc(s.const_ru || "")}</p>
        </div>
        <span class="czCardAlt">${num(s.mag, 2)}ᵐ</span>
      </div>
      <div class="czCardText">
        <p class="czAdult"><b>${esc(s.ru)}</b> — ${esc(s.hue || "белая")} звезда
        ${s.rank ? `, ${s.rank}-я по яркости на всём небе` : ""}.
        ${s.const_ru ? `Находится в созвездии «${esc(s.const_ru)}».` : ""}
        ${s.mag <= 1.5 ? "Это одна из ярчайших звёзд: её видно даже из города." : "Видна невооружённым глазом вдали от городских огней."}</p>
        <div class="czCardGrid">
          <div><span>Прямое восх.</span><b>${num(s.ra / 15, 2)} ч</b></div>
          <div><span>Склонение</span><b>${num(s.dec, 1)}°</b></div>
          <div><span>Звёздная вел.</span><b>${num(s.mag, 2)}</b></div>
          <div><span>Цвет</span><b>${esc(s.hue || "—")}</b></div>
        </div>
      </div>
      <p class="czCardInfl">Звёзды — далёкие солнца. Свет от этой звезды шёл до Земли
      годы, а иногда — тысячи лет: вы видите её такой, какой она была в прошлом.</p>
    `);
    bindCardActions();
  }

  function openSign(z) {
    if (!z) return;
    S.sel = "sign:" + z.sign;
    showCard(`
      <div class="czCardTop" style="--bc:${z.color}">
        <span class="czCardSym">${esc(z.symbol)}</span>
        <div>
          <h3>${esc(z.sign)}</h3>
          <p>${esc(z.dates)} · ${esc(z.element)} · ${esc(z.quality)}</p>
        </div>
        <span class="czCardAlt">${num(z.start, 0)}°</span>
      </div>
      <div class="czCardText">
        <div class="czKid"><span>Ребёнку</span><p>${esc(z.kid || "")}</p></div>
        <p class="czAdult">${esc(z.adult || "")}</p>
      </div>
      <div class="czCardGrid">
        <div><span>Управитель</span><b>${esc(z.ruler)}</b></div>
        <div><span>Аркан</span><b>${num(z.arcana)}</b></div>
        <div><span>Созвездие</span><b>${esc(z.constellation)}</b></div>
        <div><span>Ваш знак</span><b>${z.natal_here ? "да" : "нет"}</b></div>
      </div>
    `);
    bindCardActions();
  }

  // «Движение» is the one layer whose name explains nothing on its own, so
  // switching it on also opens a short card: what the arrow is, and why the
  // orbits become spirals.
  function openFlowCard() {
    S.sel = "flow";
    showCard(`
      <div class="czCardTop" style="--bc:#67e8f9">
        <span class="czCardSym">➤</span>
        <div>
          <h3>Движение Солнца</h3>
          <p>к апексу в созвездии Геркулеса</p>
        </div>
        <span class="czCardAlt">19,7</span>
      </div>
      <div class="czCardText">
        <div class="czKid"><span>Ребёнку</span><p>Солнце тоже едет. Оно везёт
        все планеты с собой — как поезд, а планеты ходят по вагонам. Поэтому
        их круги в пространстве вытягиваются в пружинки.</p></div>
        <p class="czAdult">Солнце движется относительно соседних звёзд со
        скоростью <b>19,7 км/с</b> в сторону солнечного апекса — точки в
        созвездии Геркулеса. За год оно проходит <b>4,15 а.е.</b> — больше
        расстояния от Земли до Солнца. Стрелка показывает это направление;
        она уходит вверх от плоскости орбит, потому что апекс лежит на 53°
        выше эклиптики.</p>
        <p class="czAdult"><b>Что за пружинки.</b> Планета обходит Солнце по
        замкнутому эллипсу только в системе отсчёта самого Солнца. В
        пространстве Солнце за это время уезжает вперёд, и каждый виток
        начинается не там, где предыдущий. Здесь показаны последние
        <b>${flowYearsRu(FLOW_WINDOW_YEARS)}</b> для всех планет сразу — линии ведут
        назад, в прошлое, а «сейчас» — их общий конец у планет.</p>
        <p class="czAdult"><b>Почему у всех разная пружинка.</b> Смещение за
        один оборот — это скорость Солнца умноженная на период обращения.
        По третьему закону Кеплера период растёт как a<sup>3/2</sup>, поэтому
        у Меркурия смещение около 1 а.е., а у Нептуна — 685 а.е.: чем дальше
        планета, тем меньше она похожа на пружинку и больше — на прямую. За
        ${flowYearsRu(FLOW_WINDOW_YEARS)} Меркурий наматывает ${FLOW_MERCURY_TURNS} витков,
        Земля — ${FLOW_EARTH_TURNS}, а Нептун проходит всего ${FLOW_NEPTUNE_PCT} % своей орбиты.</p>
      </div>
      <div class="czCardGrid">
        <div><span>Скорость</span><b>19,7 км/с</b></div>
        <div><span>За год</span><b>4,15 а.е.</b></div>
        <div><span>За ${flowYearsRu(FLOW_WINDOW_YEARS)}</span><b>${FLOW_TOTAL_AU} а.е.</b></div>
        <div><span>Направление</span><b>Геркулес</b></div>
        <div><span>Апекс</span><b>RA 270°, Dec +30°</b></div>
        <div><span>Над эклиптикой</span><b>+53°</b></div>
        <div><span>Меркурий / оборот</span><b>1,0 а.е.</b></div>
        <div><span>Земля / оборот</span><b>4,2 а.е.</b></div>
        <div><span>Юпитер / оборот</span><b>49 а.е.</b></div>
        <div><span>Нептун / оборот</span><b>685 а.е.</b></div>
      </div>
      <p class="czCardInfl">Вокруг центра Галактики Солнце движется примерно
      с 220 км/с — но это скорость <em>по касательной</em> к галактической
      орбите, а не направление на центр Галактики, поэтому отдельной стрелки
      «к Стрельцу» здесь нет: она была бы неверной. Гелиосферу и «гелиохвост»
      тоже не рисуем намеренно — у них нет видимой границы, и любой
      нарисованный радиус оказался бы выдумкой.</p>
    `);
    bindCardActions();
  }

  function openFire() {    const b = (S.data && S.data.birth) || {};
    S.sel = "fire";
    showCard(`
      <div class="czCardTop" style="--bc:#ffc861">
        <span class="czCardSym">✹</span>
        <div>
          <h3>Огонь рождения</h3>
          <p>${esc(b.local_str || "")}</p>
        </div>
        <span class="czCardAlt">${num(b.lat, 1)}°</span>
      </div>
      <div class="czCardText">
        <div class="czKid"><span>Ребёнку</span><p>Эта маленькая искорка — место,
        где вы родились. Она горит на Земле и не гаснет.</p></div>
        <p class="czAdult">Точка с координатами ${num(b.lat, 4)}°, ${num(b.lon, 4)}° —
        место рождения. В этот момент Земля стояла именно здесь, и над горизонтом
        было именно то небо, которое показано в режиме «Моё небо».</p>
      </div>
      <div class="czCardGrid">
        <div><span>Широта</span><b>${num(b.lat, 4)}°</b></div>
        <div><span>Долгота</span><b>${num(b.lon, 4)}°</b></div>
        <div><span>Асцендент</span><b>${esc((b.ascendant || {}).sign || "—")}</b></div>
        <div><span>Созвездие Солнца</span><b>${esc(b.sun_constellation || "—")}</b></div>
      </div>
      <div class="czCardActions">
        <button type="button" class="czBtn" data-act="sky">Показать моё небо</button>
      </div>
    `);
    bindCardActions();
  }

  function bindCardActions() {
    const card = $("#cosmosCard");
    $$("[data-act]", card).forEach((b) => {
      b.onclick = () => {
        const act = b.dataset.act;
        if (act === "fly" && S.sel && !S.sel.startsWith("star") && !S.sel.startsWith("sign")) {
          focusBody(S.sel);
        } else if (act === "sky") {
          setMode("sky");
        }
      };
    });
  }

  // ------------------------------------------------------------------ modes

  function setMode(mode) {
    S.mode = mode;
    if (S.systemRoot) S.systemRoot.visible = mode === "system";
    if (S.starPoints) S.starPoints.visible = mode === "system";
    if (S.starSprites) for (const s of S.starSprites) s.visible = mode === "system";
    if (S.constGroup) S.constGroup.visible = mode === "system" && S.showConst;
    if (S.zodiacGroup) S.zodiacGroup.visible = mode === "system";
    if (S.flowGroup) S.flowGroup.visible = mode === "system" && S.showFlow;
    if (S.birthGroup) S.birthGroup.visible = mode === "system";
    if (S.bg) S.bg.visible = true;
    if (S.skyRoot) S.skyRoot.visible = mode === "sky";
    if (mode === "sky") { populateSky(); if (S.skyConst) S.skyConst.visible = S.showConst; }
    setModeUI();
    S.focus = null;
  }

  function setModeUI() {
    $$("#cosmosStage .czModeBtn").forEach((b) => {
      if (b.dataset.mode === S.mode) b.classList.add("on");
      else if ("mode" in b.dataset) b.classList.remove("on");
      if (b.dataset.frame === S.frame) b.classList.add("on");
      else if ("frame" in b.dataset) b.classList.remove("on");
    });
    const hint = $("#cosmosHint");
    if (hint) {
      hint.textContent = S.mode === "sky"
        ? "Небо над местом рождения в этот момент. Тяните мышью — повернуться, колесо — прищур, WASD — взгляд, клик по светилу — карточка."
        : "Тяните — облёт, ПКМ/Shift — панорама, WASD — полёт, колесо — зум, клик — фокус, F — навести, Esc — общий вид.";
    }
    const title = $("#cosmosTitle");
    if (title) title.textContent = S.mode === "sky" ? "Моё небо" : "Солнечная система";
    const orbits = $("#czOrbits");
    if (orbits) orbits.disabled = S.mode === "sky";
    // In the sky view the observer stands still and only turns the head:
    // there is no distance to reset and no framing to choose. Leaving those
    // two buttons live made them look like broken controls.
    const frGroup = $("#czFrame");
    if (frGroup) for (const b of $$("[data-frame]", frGroup)) b.disabled = S.mode === "sky";
    const reset = $("#czReset");
    if (reset) reset.disabled = S.mode === "sky";
  }

  // ------------------------------------------------------------------ help

  function openHelp() {
    const blocks = (S.data && S.data.explainer) || [];
    $("#cosmosHelpBody").innerHTML = `
      <h3 style="margin-top:0">Как читать космос</h3>
      <p class="note">Ниже — короткое объяснение того, что вы видите.
      Всё, что показано, посчитано локально по реальным астрономическим
      таблицам: это настоящее небо, а не картинка.</p>
      ${blocks.map((x) => `
        <details class="czDetails" ${x === blocks[0] ? "open" : ""}>
          <summary>${esc(x.title)}</summary><p>${esc(x.text)}</p>
        </details>`).join("")}`;
    $("#cosmosHelp").classList.remove("hidden");
  }

  // ------------------------------------------------------------- public API

  async function open() {
    S.open = true;
    const seq = ++S._seq;
    S.profileId = (window.state && window.state.profileId) || null;
    if (!S.profileId) {
      const sel = $("#who");
      S.profileId = sel && sel.value;
    }
    // Гость с анкетой: небо строится на её день рождения (предпросмотр),
    // а не на «сейчас». state — глобальная переменная app.js, window.state
    // не существует (const), поэтому читаем саму переменную.
    S.guestBirth = null;
    const gp = (typeof state !== "undefined" && state && state.guestProfile) || null;
    if (!S.profileId && gp && gp.birth && gp.birth.date) S.guestBirth = gp.birth;
    try {
      await ensureData();
    } catch (e) {
      if (seq !== S._seq) return;
      $("#cosmosLoading").innerHTML =
        `<p>Не удалось построить небо</p><small>${esc(e.message)}</small>`;
      return;
    }
    if (seq !== S._seq) return;

    initScene();
    if (!S.ready) {
      buildSystem();
      buildSkyDome();
      S.ready = true;
    }
    calibrateEarth();
    populateSky();
    renderConsole();
    $("#cosmosLoading").style.display = "none";
    setMode(S.mode);
    // После setMode: он снимает S.focus, а стартовый вид должен остаться.
    frameEarth();
    resize();
    syncDateInputs();
    fadeHint();
  }

  // Подсказка «клик по светилу» нужна один раз. Дальше она только мешает:
  // висит поверх сцены с размытием, и планета, оказавшаяся под ней (в общем
  // виде это Нептун), пропадает с экрана целиком.
  function fadeHint() {
    const el = $("#cosmosHint");
    if (!el) return;
    el.classList.remove("gone");
    clearTimeout(S._hintTimer);
    S._hintTimer = setTimeout(() => el.classList.add("gone"), 9000);
  }

  function close() {
    S.open = false;
  }

  // Полная разборка сцены. Нужна и при смене профиля, и при смене даты:
  // тела, орбиты, метки рождения и следы движения считаются из данных и
  // пережить пересчёт не могут — иначе на сцене останется смесь двух небес.
  function teardown() {
    S.data = null;
    S.sky = null;
    if (S.scene) {
      while (S.scene.children.length) S.scene.remove(S.scene.children[0]);
      S.renderer = null; S.scene = null; S.objs = {}; S.pickables = [];
      S.starPoints = null; S.starSprites = null; S.constGroup = null;
      S.skyRoot = null; S.systemRoot = null; S.zodiacGroup = null;
      S.fire = null; S.bg = null; S.ready = false;
      S.flowGroup = null; S.flowTip = null;
      S._flowEnd = null; S._flowEndPos = null; S.flowEarthPts = null;
      S.birthGroup = null; S.glide = null;
      if (S._labels) { for (const el of Object.values(S._labels)) el.remove(); S._labels = {}; }
      // Имена звёзд и созвездий обнуляем, а не оставляем пустой массив:
      // buildSpaceLabels строит их только когда массива нет. Пустой массив —
      // правда, поэтому после смены даты подписи не пересоздавались и
      // пропадали навсегда.
      if (S._spaceLabels) { for (const it of S._spaceLabels) it.el.remove(); S._spaceLabels = null; }
      // Метка рождения и подпись следа — тоже DOM поверх сцены. Без удаления
      // при пересборке рядом с новой появлялись их дубликаты.
      if (S._birthLabel) { S._birthLabel.remove(); S._birthLabel = null; }
      if (S._birthLeader) { S._birthLeader.remove(); S._birthLeader = null; }
      if (S._flowLabel) { S._flowLabel.remove(); S._flowLabel = null; }
      S._uiBlock = null; S._uiBlockAt = 0;
    }
  }

  // Переключение «какой день показывать». null/null — вернуться к рождению.
  async function goToDate(iso, hhmm) {
    if (!S.open) return;
    const seq = ++S._seq;
    S.viewDate = iso || null;
    S.viewTime = hhmm || null;
    hideCard(); S.sel = null;
    // Где тела стоят прямо сейчас — отсюда начнётся переезд.
    const before = capturePositions();
    // И куда смотрит камера — вид переживает пересборку сцены.
    const view = saveView();
    const loading = $("#cosmosLoading");
    if (loading) {
      loading.style.display = "";
      loading.innerHTML = "<p>Считаю небо…</p><small>планеты встают на место</small>";
    }
    teardown();
    try {
      await ensureData();
    } catch (e) {
      if (seq !== S._seq) return;
      if (loading) loading.innerHTML =
        `<p>Не удалось посчитать этот день</p><small>${esc(e.message)}</small>`;
      return;
    }
    // Пока сервер считал, человек мог выбрать другой день или другого
    // человека. Строим только последний запрос, иначе на сцене окажется
    // небо, которое уже никто не просил.
    if (seq !== S._seq) return;
    initScene();
    buildSystem();
    buildSkyDome();
    S.ready = true;
    calibrateEarth();
    startGlide(before);
    populateSky();
    renderConsole();
    if (loading) loading.style.display = "none";
    setMode(S.mode);
    // После setMode: он снимает S.focus, а вид человека должен остаться.
    if (S.mode === "system") applyView(view);
    resize();
    syncDateInputs();
  }

  function syncDateInputs() {
    const v = (S.data && S.data.view) || {};
    const dEl = $("#czDate"), tEl = $("#czTime");
    if (dEl && v.date) dEl.value = v.date;
    if (tEl && v.time) tEl.value = v.time;
    const back = $("#czDateBirth");
    if (back) back.disabled = !!(v.is_birth);
  }

  async function onProfile() {
    // Другой человек — другое небо: дату просмотра возвращаем к рождению,
    // иначе новый профиль открылся бы на чужом дне.
    S.viewDate = null;
    S.viewTime = null;
    teardown();
    if (S.open) open();
  }

  function boot() {
    $("#cosmosCardClose").onclick = () => { hideCard(); S.sel = null; };
    $("#cosmosHelpClose").onclick = () => $("#cosmosHelp").classList.add("hidden");
    $("#cosmosHelpDone").onclick = () => $("#cosmosHelp").classList.add("hidden");
    $("#czReset").onclick = () => resetView(S.frame);
    $("#czHelp").onclick = openHelp;

    if ($("#czDateGo")) {
      $("#czDateGo").onclick = () => {
        const d = $("#czDate").value, t = $("#czTime").value || "12:00";
        if (!d) return;
        goToDate(d, t);
      };
      // Enter в поле даты — то же, что кнопка «Показать».
      for (const id of ["#czDate", "#czTime"]) {
        const el = $(id);
        if (el) el.onkeydown = (e) => { if (e.key === "Enter") $("#czDateGo").click(); };
      }
      $("#czDateBirth").onclick = () => goToDate(null, null);
    }

    $("#czOrbits").onclick = () => {
      S.showOrbits = !S.showOrbits;
      for (const key of Object.keys(S.objs)) {
        const o = S.objs[key];
        if (o && o.orbit) o.orbit.visible = S.showOrbits;
      }
      $("#czOrbits").classList.toggle("on", S.showOrbits);
    };
    if ($("#czFlow")) {
      $("#czFlow").onclick = () => {
        S.showFlow = !S.showFlow;
        if (S.flowGroup) S.flowGroup.visible = S.showFlow && S.mode === "system";
        $("#czFlow").classList.toggle("on", S.showFlow);
        if (S.showFlow) {
          // След за 18 лет уходит назад на 74,7 а.е. — это 25 400 единиц сцены
          // (1 а.е. = 340 единиц). Вписать его целиком можно только отодвинув
          // камеру за 25 000, но тогда планеты превращаются в пылинки, а сама
          // спираль — в тонкую нить (проверено скриншотом). Поэтому камера
          // отходит умеренно: ближняя часть спирали читается крупно, дальняя
          // уходит за кадр — так и должно быть, линия ведёт в прошлое.
          // 16 000, а не 12 000: при удлинении следа на половину старая
          // дистанция показала бы ровно ту же картинку, только с обрезанным
          // хвостом.
          if (S.mode === "system" && !S.focus && cam.dist < 16000) {
            cam.target.set(0, 0, 0);
            cam.dist = 16000;
            S.fitDist = false;
          }
          openFlowCard();
        } else if (S.sel === "flow") { S.sel = null; hideCard(); }
      };
    }
    $("#czLabels").onclick = () => {
      S.showLabels = !S.showLabels;
      $("#czLabels").classList.toggle("on", S.showLabels);
    };
    $("#czStars").onclick = () => {
      S.showConst = !S.showConst;
      if (S.constGroup) S.constGroup.visible = S.showConst && S.mode === "system";
      if (S.skyConst) S.skyConst.visible = S.showConst;
      $("#czStars").classList.toggle("on", S.showConst);
    };
    if ($("#czStarNames")) {
      $("#czStarNames").onclick = () => {
        S.showStarNames = !S.showStarNames;
        $("#czStarNames").classList.toggle("on", S.showStarNames);
      };
    }

    $$("#czTabs .czTab").forEach((t) => {
      t.onclick = () => {
        $$("#czTabs .czTab").forEach((x) => x.classList.toggle("on", x === t));
        $$(".czPanel").forEach((p) => p.classList.toggle("on", p.id === "czPanel-" + t.dataset.panel));
      };
    });

    $("#cosmosConsole").addEventListener("click", (ev) => {
      const row = ev.target.closest("[data-body]");
      if (row) { focusBody(row.dataset.body); return; }
      const sign = ev.target.closest("[data-sign]");
      if (sign) {
        const z = (S.data.zodiac || []).find((x) => x.sign === sign.dataset.sign);
        if (z) openSign(z);
      }
    });

    $("#czOrbits").classList.add("on");
    $("#czLabels").classList.add("on");
    $("#czStars").classList.toggle("on", S.showConst);
    $("#czStarNames").classList.toggle("on", S.showStarNames);
    // Mode switch injected above the toolbar: Система / Моё небо.
    const bar = $(".cosmosToolbar");
    if (bar && !$("#czMode")) {
      const seg = document.createElement("div");
      seg.id = "czMode";
      seg.className = "czMode";
      seg.innerHTML = `<button type="button" class="czModeBtn on" data-mode="system">Система</button>
                       <button type="button" class="czModeBtn" data-mode="sky">Моё небо</button>`;
      bar.prepend(seg);
      $$(".czModeBtn", seg).forEach((b) => {
        b.onclick = () => setMode(b.dataset.mode);
      });
    }

    // Framing switch. Distances are true, so the inner planets and Neptune
    // cannot share one frame; this lets the user pick which one to look at
    // without the scene changing its proportions to fake it.
    if (bar && !$("#czFrame")) {
      const fr = document.createElement("div");
      fr.id = "czFrame";
      fr.className = "czMode";
      fr.innerHTML = `<button type="button" class="czModeBtn on" data-frame="inner"
                          title="Меркурий — Марс крупно. Настоящий масштаб: на этом расстоянии внешние планеты не помещаются в кадр">Внутренняя</button>
                      <button type="button" class="czModeBtn" data-frame="full"
                          title="До Нептуна, все орбиты. Настоящий масштаб: внутренние планеты сливаются в точку у Солнца">Весь обзор</button>`;
      bar.insertBefore(fr, bar.children[1] || null);
      $$("[data-frame]", fr).forEach((b) => {
        b.onclick = () => resetView(b.dataset.frame);
      });
    }
  }

  window.Cosmos = { open, close, onProfile, state: S, debug: () => ({
    ready: S.ready, mode: S.mode, focus: S.focus,
    bodies: (S.data && S.data.bodies || []).length,
    stars: (S.sky && S.sky.stars || []).length,
    constellations: (S.sky && S.sky.constellations || []).length,
    pickables: S.pickables.length,
    sel: S.sel,
  }) };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();
