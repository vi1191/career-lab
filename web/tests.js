// Career Lab — test runner. Depends on helpers from app.js.

(function () {
  const T = {
    bank: null,
    running: null,   // { key, answers, page, startedAt, timer }
  };

  const PAGE = 10;   // questions per screen for the long inventories

  const TESTS = [
    { key: "bigfive", title: "Big Five (IPIP-50)", desc: "50 утверждений о характере. Пять факторов: экстраверсия, доброжелательность, добросовестность, нейротизм, открытость." },
    { key: "riasec", title: "Интересы (RIASEC)", desc: "60 занятий. Шесть типов профессиональных интересов: реалист, исследователь, художник, помощник, организатор, систематизатор." },
    { key: "learning", title: "Обучаемость", desc: "12 задач на последовательности с замером времени. Это не самооценка, а измерение: считается точность и скорость." },
  ];

  // ------------------------------------------------------------ helpers

  function progressOf(key) {
    const t = (state.profile && state.profile.tests) || {};
    return t[key] ? 100 : 0;
  }

  function hasTests() {
    const t = (state.profile && state.profile.tests) || {};
    return Object.keys(t).length > 0;
  }

  // ------------------------------------------------------- test cards

  function renderCards() {
    const box = $("#testCards");
    if (!box) return;
    box.innerHTML = "";

    for (const def of TESTS) {
      const done = progressOf(def.key) === 100;
      const el = document.createElement("div");
      el.className = "testCard" + (done ? " done" : "");
      el.innerHTML =
        `<div class="t">${esc(def.title)}</div>
         <div class="d">${esc(def.desc)}</div>
         <div class="progress"><i style="width:${done ? 100 : 0}%"></i></div>
         <button class="${done ? "ghost" : "primary"}" data-k="${def.key}">
           ${done ? "Пройти заново" : "Начать"}
         </button>`;
      el.querySelector("button").onclick = () => start(def.key);
      box.appendChild(el);
    }

    const st = $("#testsStatus");
    if (st) {
      const n = TESTS.filter((t) => progressOf(t.key) === 100).length;
      st.textContent = `${n} из ${TESTS.length} пройдено`;
      st.className = "tag " + (n === TESTS.length ? "ok" : n ? "warn" : "");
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
    const total = spec.items.length;
    T.running = {
      key,
      answers: new Array(total).fill(key === "learning" ? -1 : 0),
      page: 0,
      startedAt: key === "learning" ? Date.now() : 0,
    };
    renderRunner();
  }

  // ------------------------------------------------------------ runner

  function renderRunner() {
    const box = $("#testRunner");
    const r = T.running;
    if (!r) { box.innerHTML = ""; return; }

    const spec = T.bank[r.key];
    const total = spec.items.length;
    const pages = r.key === "learning" ? 1 : Math.ceil(total / PAGE);
    const from = r.key === "learning" ? 0 : r.page * PAGE;
    const to = r.key === "learning" ? total : Math.min(total, from + PAGE);

    const answered = r.answers.slice(from, to).filter((a) => a > 0).length;

    let html = `<div class="card">
      <h3>${esc(spec.title)} <span class="tag">${from + 1}–${to} из ${total}</span></h3>
      <p class="note" style="margin:0 0 12px">${esc(spec.intro)}</p>
      <div class="progress" style="margin-bottom:14px">
        <i style="width:${Math.round((r.answers.filter((a) => a > 0).length / total) * 100)}%"></i>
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
    if (prev) prev.onclick = () => { r.page--; renderRunner(); window.scrollTo({ top: 0, behavior: "smooth" }); };

    const next = box.querySelector("#tNext");
    if (next) next.onclick = () => { r.page++; renderRunner(); window.scrollTo({ top: 0, behavior: "smooth" }); };

    const save = box.querySelector("#tSave");
    if (save) save.onclick = () => commit();
  }

  // ------------------------------------------------------------ commit

  async function commit() {
    const r = T.running;
    if (!r) return;
    const spec = T.bank[r.key];
    const total = spec.items.length;

    const missing = r.answers.findIndex((a) => a === 0 || a === -1);
    if (missing !== -1) {
      const go = confirm(`Без ответа осталось ${r.answers.filter((a) => a === 0 || a === -1).length} из ${total}. Сохранить как есть?`);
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
      T.running = null;
      renderRunner();
      renderCards();
      renderProfile(prof);
      $("#saved").textContent = "сохранено " + (prof.saved_at || "").replace("T", " ");
      alert("Результаты сохранены. Откройте «Портрет» и переключите на «С тестами».");
    } catch (e) {
      alert("Не сохранилось: " + e.message);
      if (btn) { btn.disabled = false; btn.textContent = "Сохранить результаты"; }
    }
  }

  // -------------------------------------------------------------- public

  window.Tests = {
    render() {
      renderCards();
      if (!T.running) $("#testRunner").innerHTML = "";
    },
  };

  // The bank is small; prefetch it once so "Начать" feels instant.
  if (document.readyState !== "loading") {
    api.get("/api/tests").then((b) => { T.bank = b; }).catch(() => {});
  } else {
    document.addEventListener("DOMContentLoaded", () => {
      api.get("/api/tests").then((b) => { T.bank = b; }).catch(() => {});
    });
  }
})();
