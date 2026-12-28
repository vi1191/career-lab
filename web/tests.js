// Career Lab — test runner. Depends on helpers from app.js.
// Взрослые: bigfive, riasec, anchors, learning. Школьники: riasec_k0 (1–4 класс),
// riasec_k1 (5–8), riasec_k2 (9–11). Набор показывается по возрасту профиля;
// после сдачи выводится цветная расшифровка.

(function () {
  const T = {
    bank: null,
    bankFor: null,   // для какого аккаунта загружен банк (см. ensureBank)
    running: null,   // { key, answers, page, startedAt, timer }
    lastDecode: null, // { key, decode } — показывать после коммита
  };

  const PAGE = 10;   // questions per screen for the long inventories

  const ADULT = [
    { key: "bigfive", title: "Big Five (IPIP-50)", desc: "50 утверждений о характере. Пять факторов: экстраверсия, доброжелательность, добросовестность, нейротизм, открытость." },
    { key: "riasec", title: "Интересы (RIASEC)", desc: "60 занятий. Шесть типов профессиональных интересов: реалист, исследователь, художник, помощник, организатор, систематизатор." },
    { key: "anchors", title: "Карьерные якоря", desc: "24 утверждения. Восемь якорей Шейна: что вас удержит в работе, а что через год заставит уволиться — компетентность, менеджмент, вызов, автономия, предпринимательство, служение, образ жизни, безопасность." },
    { key: "learning", title: "Обучаемость", desc: "12 задач на последовательности с замером времени. Это не самооценка, а измерение: считается точность и скорость." },
    { key: "temperament", title: "Психотип · нервная система", desc: "24 вопроса про поведение в обычной жизни, а не про настроение. Четыре шкалы: сила, уравновешенность, подвижность, пластичность. Даёт психотип и к какой работе он располагает." },
  ];

  const KID = [
    { key: "riasec_k0", title: "Что мне нравится · 1–4 класс", desc: "24 коротких задания «нравится / не нравится» про игры и занятия. Заметишь, что тебе интересно: строить, рисовать, читать, играть с друзьями или наводить порядок." },
    { key: "riasec_k1", title: "Хочу пробовать · 5–8 класс", desc: "30 заданий про дела и занятия: техника, люди, идеи, творчество, порядок. Поймёшь, к чему у тебя лежит душа." },
    { key: "riasec_k2", title: "Кем быть · 9–11 класс", desc: "36 заданий про профессии и учёбу. Поможет выбрать, что тебе нравится, и кем ты хочешь быть после школы." },
  ];

  // ------------------------------------------------------------ helpers

  function profileAge() {
    const b = (state.profile && state.profile.birth) || {};
    // Отдельного поля «year» в анкете нет: год живёт внутри даты «ГГГГ-ММ-ДД».
    // Раньше здесь читали b.year, он всегда был undefined, и возраст не
    // определялся никогда — школьнику рисовали заголовок «Взрослый (18+ лет)».
    const y = +String(b.date || "").slice(0, 4);
    if (!y) return null;
    return new Date().getFullYear() - y;
  }

  // Разделение по году рождения: школьник — примерно 10–18 лет (5–11 класс).
  // Главное правило задаёт сервер: /api/tests отдаёт только положенные
  // наборы, и по ключам в ответе видно, школьные это или взрослые. Возраст
  // профиля — запасной вариант, пока банк не загружен или показаны оба набора.
  function isKid() {
    const keys = allowedKeys();
    if (keys) {
      const has = (list) => keys.some((k) => list.some((d) => d.key === k));
      const kid = has(KID);
      const adult = has(ADULT);
      if (kid && !adult) return true;
      if (adult && !kid) return false;
    }
    const age = profileAge();
    return age !== null && age >= 10 && age <= 18;
  }

  // Что доступно — решает сервер: /api/tests отдаёт только те наборы, которые
  // положены этому аккаунту по возрасту, а владельцу — все. Раньше «полный
  // доступ» жил в localStorage и включался одной строкой в консоли браузера.
  function allowedKeys() {
    const keys = T.bank ? Object.keys(T.bank) : [];
    return keys.length ? keys : null;
  }

  // Набор зависит от входа: гостю сервер отдаёт все тесты, школьнику — только
  // детские. Страница живёт без перезагрузки (регистрация и вход идут в
  // модалке), поэтому банк перезапрашивается, когда меняется аккаунт, —
  // иначе у вошедшего школьника оставался гостевой набор со взрослыми тестами.
  function authKey() {
    const a = window.auth || {};
    if (!a.multiuser) return "solo";
    return a.user ? "u" + a.user.id : "guest";
  }

  function ensureBank() {
    const key = authKey();
    if (T.bank && T.bankFor === key) return;
    T.bankFor = key;
    api.get("/api/tests").then((b) => { T.bank = b; renderCards(); }).catch(() => {});
  }

  // «Полный доступ» (бывший «режим хозяина»): снимает возрастное разделение.
  // Право даёт сервер (auth.owner), а флаг — только вид карточек у владельца.
  // Раньше это решал localStorage, и «доступ» включался одной строкой в
  // консоли браузера.
  function masterMode() {
    const a = window.auth || {};
    // На сервере право даёт роль в базе, а на одном компьютере аккаунтов
    // нет вовсе — там переключатель работает без условий.
    if (a.multiuser) return !!(a.owner && state.showAllTests);
    return !!state.showAllTests;
  }

  // Наборы, которые сервер вообще разрешил этому аккаунту.
  function available() {
    const allowed = allowedKeys();
    const all = ADULT.concat(KID);
    return allowed ? all.filter((d) => allowed.includes(d.key)) : all;
  }

  function activeSet() {
    const list = available();
    if (masterMode()) return list;
    const own = isKid() ? KID : ADULT;
    const ownList = list.filter((d) => own.includes(d));
    return ownList.length ? ownList : list;
  }

  function otherSet() {
    const active = activeSet();
    return available().filter((d) => !active.includes(d));
  }

  function progressOf(key) {
    const t = (state.profile && state.profile.tests) || {};
    return t[key] ? 100 : 0;
  }

  // Что считать ответом. В «обучаемости» варианты 0..3, и 0 — настоящий ответ
  // (первый вариант), а не «пропуск»: раньше он попадал в счётчик неотвеченных,
  // и человек, ответивший на все 12 задач, видел «отвечено 5 из 12» и окно
  // «без ответа осталось 7». В шкалах 1..5 пропуск — 0.
  function isAnswered(key, a) {
    return key === "learning" ? a >= 0 : a > 0;
  }

  function missingCount(r) {
    return r.answers.filter((a) => !isAnswered(r.key, a)).length;
  }

  function hasTests() {
    const t = (state.profile && state.profile.tests) || {};
    return Object.keys(t).length > 0;
  }

  // ------------------------------------------------------- test cards

  function renderCards() {
    const box = $("#testCards");
    if (!box) return;
    ensureBank();
    box.innerHTML = "";

    const set = activeSet();
    const kid = isKid();
    const master = masterMode();

    // Active group header
    const hdr = document.createElement("h4");
    hdr.className = "testGroupHdr";
    // Возраст берём из банка, который разрешил сервер: если он отдал только
    // младший набор, человек в 1–4 классе. Возраст профиля — запасной
    // вариант, пока банк не загружен.
    const age = profileAge();
    const junior = T.bank ? (!!T.bank.riasec_k0 && !T.bank.riasec_k1)
                          : (age !== null && age <= 9);
    hdr.textContent = master ? "Все тесты · взрослые и школьные"
      : kid ? (junior ? "Школьник (1–4 класс)" : "Школьник (10–18 лет)")
            : "Взрослый (18+ лет)";
    box.appendChild(hdr);

    for (const def of set) {
      const done = progressOf(def.key) === 100;
      const el = document.createElement("div");
      el.className = "testCard" + (done ? " done" : "");
      const spec = T.bank ? T.bank[def.key] : null;
      const mins = spec ? (spec.est_minutes || "?") : "?";
      el.innerHTML =
        `<div class="t">${esc(def.title)}</div>
         <div class="d">${esc(def.desc)}</div>
         <div class="tMeta">${spec ? spec.items.length + " вопросов · ~" + mins + " мин" : ""}</div>
         <div class="progress"><i style="width:${done ? 100 : 0}%"></i></div>
         <div class="tFoot">
           <button class="${done ? "ghost" : "primary"}" data-k="${def.key}">
             ${done ? "Пройти заново" : "Начать"}
           </button>
         </div>`;
      el.querySelector("button").onclick = () => start(def.key);
      // Сброс результата. «Пройти заново» заменяет ответ только после сдачи:
      // пока тест пройден, убрать его было нечем — карточка навсегда рисовала
      // «пройдено», и старый снимок оставался в расчёте.
      if (done) {
        const reset = document.createElement("button");
        reset.type = "button";
        reset.className = "ghost";
        reset.textContent = "Сбросить";
        reset.title = "Убрать результат: тест перестанет учитываться в портрете и подборе";
        reset.onclick = () => resetTest(def.key);
        el.querySelector(".tFoot").appendChild(reset);
      }
      box.appendChild(el);
    }

    // Other group (disabled). В полном доступе второй группы нет: оба набора
    // уже показаны выше, и повторять их серыми карточками — просто мусор.
    const other = master ? [] : otherSet();
    if (other.length) {
      const othr = document.createElement("h4");
      othr.className = "testGroupHdr muted";
      othr.textContent = kid ? "Взрослые тесты" : "Школьные тесты";
      box.appendChild(othr);
      for (const def of other) {
        const el = document.createElement("div");
        el.className = "testCard disabled";
        el.innerHTML =
          `<div class="t">${esc(def.title)}</div>
           <div class="d">${esc(def.desc)}</div>
           <button class="ghost" disabled>Недоступен</button>`;
        box.appendChild(el);
      }
    }

    const st = $("#testsStatus");
    if (st) {
      const n = set.filter((t) => progressOf(t.key) === 100).length;
      st.textContent = `${n} из ${set.length} пройдено`;
      st.className = "tag " + (n === set.length ? "ok" : n ? "warn" : "");
    }
  }

  // ------------------------------------------------------------- start

  async function start(key) {
    if (!state.profileId) {
      alert("Сначала сохраните профиль.");
      return;
    }
    if (!T.bank) T.bank = await api.get("/api/tests");

    const spec = T.bank[key];
    if (!spec) {
      alert("Тест ещё не загружен, попробуйте ещё раз.");
      return;
    }
    const total = spec.items.length;
    T.running = {
      key,
      answers: new Array(total).fill(key === "learning" ? -1 : 0),
      page: 0,
      startedAt: key === "learning" ? Date.now() : 0,
    };
    T.lastDecode = null;
    renderRunner();
    // Экран спускается к началу теста: раннер рисуется под карточками, и
    // без прокрутки человек оставался бы на списке, видя только верх его
    // заголовка. Отступ под прилипающей шапкой задаёт scroll-margin-top в CSS.
    const runner = $("#testRunner");
    if (runner && runner.scrollIntoView) {
      runner.scrollIntoView({ behavior: "smooth", block: "start" });
    } else {
      window.scrollTo(0, 0);
    }
  }

  // ------------------------------------------------------------ runner

  // После смены страницы экран встаёт на первый вопрос новой страницы:
  // window.scrollTo(0, 0) показывал бы шапку, и человек оставался бы там,
  // где остановился, — не видно, с какого вопроса продолжать. Отступ под
  // прилипающей шапкой задаёт scroll-margin-top у .q в CSS.
  function focusFirstQuestion() {
    const box = $("#testRunner");
    const first = box && box.querySelector(".qblock .q");
    const target = first || box;
    if (target && target.scrollIntoView) {
      target.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  }

  function renderRunner() {
    const box = $("#testRunner");
    const r = T.running;
    if (!r) {
      box.innerHTML = "";
      if (T.lastDecode) renderDecode(box, T.lastDecode);
      return;
    }

    const spec = T.bank[r.key];
    const total = spec.items.length;
    const pages = r.key === "learning" ? 1 : Math.ceil(total / PAGE);
    const from = r.key === "learning" ? 0 : r.page * PAGE;
    const to = r.key === "learning" ? total : Math.min(total, from + PAGE);

    const answered = r.answers.slice(from, to).filter((a) => isAnswered(r.key, a)).length;

    let html = `<div class="card">
      <h3>${esc(spec.title)} <span class="tag">${from + 1}–${to} из ${total}</span></h3>
      <p class="note" style="margin:0 0 12px">${esc(spec.intro)}</p>
      <div class="progress" style="margin-bottom:14px">
        <i style="width:${Math.round((r.answers.filter((a) => isAnswered(r.key, a)).length / total) * 100)}%"></i>
      </div>
      <div class="qblock">`;

    for (let i = from; i < to; i++) {
      const item = spec.items[i];
      const val = r.answers[i];
      html += `<div class="q"><div class="qt"><b>${i + 1}.</b>${esc(item.text)}</div><div class="opts">`;

      if (r.key === "learning") {
        item.options.forEach((opt, oi) => {
          html += `<button type="button" class="opt${val === oi ? " on" : ""}"
                    data-i="${i}" data-v="${oi}">${esc(opt)}</button>`;
        });
      } else {
        for (const s of spec.scale) {
          html += `<button type="button" class="opt${val === s.value ? " on" : ""}"
                    data-i="${i}" data-v="${s.value}">${esc(s.label)}</button>`;
        }
      }
      html += `</div></div>`;
    }

    html += `</div><div class="testNav">
      <button type="button" class="ghost" id="tCancel">Отмена</button>
      <div class="spacer"></div>
      <span class="testMeta">отвечено ${answered} из ${to - from}</span>`;

    if (r.page > 0) html += `<button type="button" class="ghost" id="tPrev">Назад</button>`;
    if (r.page < pages - 1) {
      html += `<button type="button" class="primary" id="tNext">Дальше</button>`;
    } else {
      html += `<button type="button" class="primary" id="tSave">Сохранить результаты</button>`;
    }
    html += `</div></div>`;

    box.innerHTML = html;

    box.querySelectorAll(".opt").forEach((b) => {
      b.onclick = () => {
        const i = +b.dataset.i;
        r.answers[i] = +b.dataset.v;
        renderRunner();
      };
    });

    const cancel = box.querySelector("#tCancel");
    if (cancel) cancel.onclick = () => {
      if (confirm("Выйти без сохранения?")) { T.running = null; renderRunner(); }
    };

    const prev = box.querySelector("#tPrev");
    if (prev) prev.onclick = () => { r.page--; renderRunner(); focusFirstQuestion(); };

    const next = box.querySelector("#tNext");
    if (next) next.onclick = () => { r.page++; renderRunner(); focusFirstQuestion(); };

    const save = box.querySelector("#tSave");
    if (save) save.onclick = () => commit();
  }

  // ------------------------------------------------------- decode render
  //
  // decode comes from the server: {title, verdict:{text,tone},
  // rows:[{name,score,band,text}], recs:[{text,tone}], fields:[str]}.
  // tone/band drive the colors: good=green, warn=amber, info=violet.

  function toneCls(tone) {
    return tone === "good" ? "g" : tone === "warn" ? "w" : "i";
  }

  function renderDecode(box, dc) {
    const d = dc.decode;
    if (!d) return;
    const spec = T.bank && T.bank[dc.key];
    const title = (spec && spec.title) || d.title || dc.key;

    const card = document.createElement("div");
    card.className = "card decCard";

    const h = document.createElement("h3");
    h.innerHTML = `Результат · ${esc(title)} <span class="tag ok">пройдено</span>`;
    card.appendChild(h);

    // Verdict — the one-sentence headline of the test.
    if (d.verdict) {
      const v = document.createElement("div");
      v.className = "decVerdict " + toneCls(d.verdict.tone);
      v.textContent = d.verdict.text;
      card.appendChild(v);
    }

    // Scale rows with colored bars.
    if (d.rows && d.rows.length) {
      const wrap = document.createElement("div");
      wrap.className = "decRows";
      for (const row of d.rows) {
        const cls = row.band === "high" ? "hi" : row.band === "low" ? "lo" : "md";
        const el = document.createElement("div");
        el.className = "decRow " + cls;
        el.innerHTML =
          `<div class="decHead"><span class="decName">${esc(row.name)}</span>` +
          `<span class="decScore">${row.score}%</span></div>` +
          `<div class="decBar"><i style="width:${row.score}%"></i></div>` +
          (row.text ? `<div class="decText">${esc(row.text)}</div>` : "");
        wrap.appendChild(el);
      }
      card.appendChild(wrap);
    }

    // Recommendations — colored, same tones as the forecast.
    if (d.recs && d.recs.length) {
      const cap = document.createElement("div");
      cap.className = "fcCap";
      cap.textContent = "Что с этим делать";
      card.appendChild(cap);
      const list = document.createElement("div");
      list.className = "fcAdvice";
      for (const rec of d.recs) {
        const line = document.createElement("div");
        line.className = "fcAdv " + toneCls(rec.tone);
        line.textContent = rec.text;
        list.appendChild(line);
      }
      card.appendChild(list);
    }

    // Directions.
    if (d.fields && d.fields.length) {
      const cap = document.createElement("div");
      cap.className = "fcCap";
      cap.textContent = "Подходящие направления";
      card.appendChild(cap);
      const chips = document.createElement("div");
      chips.className = "chips";
      chips.innerHTML = d.fields.map((f) => `<span class="chip">${esc(f)}</span>`).join("");
      card.appendChild(chips);
    }

    const nav = document.createElement("div");
    nav.className = "testNav";
    const close = document.createElement("button");
    close.className = "ghost";
    close.textContent = "Закрыть";
    close.onclick = () => { T.lastDecode = null; box.innerHTML = ""; };
    nav.appendChild(close);
    card.appendChild(nav);

    box.appendChild(card);
  }

  // Сброс результата на сервере: ключ уходит в null, анкета пересобирается без
  // него. Портрет, типология и подбор профессий считаются дальше по символам —
  // как будто тест не проходили. Тот же путь, что и после сдачи: save_profile
  // меняет отметку анкеты, поэтому кэш расчётов сбрасывается сам.
  async function resetTest(key) {
    if (!state.profileId) return;
    const ok = confirm("Убрать результат? Тест перестанет учитываться в портрете и подборе профессий. Пройти его заново можно в любой момент.");
    if (!ok) return;
    try {
      const body = {};
      body[key] = null;
      const prof = await api.post(`/api/profiles/${state.profileId}/tests`, body);
      state.profile = prof;
      if (typeof invalidatePortraitCache === "function") invalidatePortraitCache();
      T.lastDecode = null;
      renderRunner();
      $("#saved").textContent = "Сохранено " + (prof.saved_at || "").slice(0, 19).replace("T", " ");
    } catch (e) {
      alert("Не удалось сбросить: " + e.message);
      renderCards();
      renderProfile(prof);
      $("#saved").textContent = "Сохранено " + (prof.saved_at || "").slice(0, 19).replace("T", " ");
    }
  }

  // ------------------------------------------------------------ commit

  async function commit() {
    const r = T.running;
    if (!r) return;
    const spec = T.bank[r.key];
    const total = spec.items.length;

    const missing = r.answers.findIndex((a) => !isAnswered(r.key, a));
    if (missing !== -1) {
      const go = confirm(`Без ответа осталось ${missingCount(r)} из ${total}. Сохранить как есть?`);
      if (!go) {
        if (r.key !== "learning") {
          r.page = Math.floor(missing / PAGE);
          renderRunner();
        }
        return;
      }
    }

    const body = {};
    if (r.key === "learning") {
      const seconds = Math.max(1, Math.round((Date.now() - r.startedAt) / 1000));
      body.learning = { answers: r.answers.map((a) => (a < 0 ? -1 : a)), seconds };
    } else {
      body[r.key] = r.answers.map((a) => (a === 0 ? 3 : a));  // unanswered -> neutral
    }

    const btn = $("#testRunner #tSave");
    if (btn) { btn.disabled = true; btn.textContent = "Сохраняю…"; }

    try {
      const prof = await api.post(`/api/profiles/${state.profileId}/tests`, body);
      state.profile = prof;
      // Сохранённые тесты меняют портрет и типологию: старый кэш в памяти
      // страницы больше не актуален.
      if (typeof invalidatePortraitCache === "function") invalidatePortraitCache();
      T.running = null;
      if (window.track) window.track("test");

      // Server attached the interpretation to the stored result.
      const saved = (prof.tests || {})[r.key];
      if (saved && saved.decode) T.lastDecode = { key: r.key, decode: saved.decode };

      renderRunner();
      renderCards();
      renderProfile(prof);
      // saved_at хранит миллисекунды (нужны для ключа кэша), человеку
      // показываем только минуту — как и в двух других местах.
      $("#saved").textContent = "сохранено "
        + (prof.saved_at || "").slice(0, 19).replace("T", " ");
      window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (e) {
      alert("Не сохранилось: " + e.message);
      if (btn) { btn.disabled = false; btn.textContent = "Сохранить результаты"; }
    }
  }

  // -------------------------------------------------------------- public

  window.Tests = {
    render() {
      renderCards();
      const box = $("#testRunner");
      if (!T.running) {
        box.innerHTML = "";
        if (T.lastDecode) renderDecode(box, T.lastDecode);
      }
    },
  };

  // The bank is small; prefetch it once so "Начать" feels instant.
  // bankFor запоминаем: если к моменту отрисовки аккаунт окажется другим
  // (гость вошёл), ensureBank перезапросит набор.
  function prefetchBank() {
    api.get("/api/tests").then((b) => { T.bank = b; T.bankFor = authKey(); })
      .catch(() => {});
  }
  if (document.readyState !== "loading") {
    prefetchBank();
  } else {
    document.addEventListener("DOMContentLoaded", prefetchBank);
  }
})();
