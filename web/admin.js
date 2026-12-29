// Консоль владельца. Вынесена из admin.html: строгий CSP
// (script-src 'self') запрещает скрипты прямо в разметке.

const $ = (s, r = document) => r.querySelector(s);
const api = {
  async get(p) {
    const r = await fetch(p, { credentials: "same-origin" });
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(j.error || r.statusText);
    return j;
  },
  async post(p, body) {
    const r = await fetch(p, {
      method: "POST", credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body || {}),
    });
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(j.error || j.error || r.statusText);
    return j;
  },
};

const fmt = (n) => (n ?? 0).toLocaleString("ru-RU");
const rub = (n) => fmt(n) + " ₽";
const pct = (n) => (n ?? 0).toFixed(1).replace(".", ",") + "%";
// Экранирование текста из журнала: адрес и почта приходят снаружи, вставлять
// их в разметку «как есть» нельзя.
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => (
  { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const SRC_NAMES = { vk: "ВКонтакте", tg: "Telegram", yandex: "Яндекс",
  google: "Google", direct: "Прямой заход", other: "Другие сайты",
  school: "Школа", share: "Поделились" };
const TAB_NAMES = { profile: "Профиль", tests: "Тесты", portrait: "Портрет",
  professions: "Профессии", people: "Люди", matrix: "Матрица", cosmos: "Космос" };

// ------------------------------------------------------ диалог и тост
// Свой диалог вместо нативных alert/confirm/prompt: нативные окна
// блокируют вкладку, выглядят чужим окном браузера и на телефоне
// показывают URL сайта в заголовке. Разметка — в admin.html (#modal, #toast).
function notify(text, kind) {
  const box = $("#toast");
  if (!box) return;
  const t = document.createElement("div");
  t.className = "t " + (kind || "");
  t.textContent = text;
  box.appendChild(t);
  setTimeout(() => t.remove(), 5000);
}

// askModal({title, text, ok, danger, input, type}) → Promise:
//   без input — true / null (подтверждение),
//   с input  — строка / null (ввод).
function askModal(opts) {
  const m = $("#modal"), title = $("#modalTitle"), text = $("#modalText"),
        input = $("#modalInput"), ok = $("#modalOk"), cancel = $("#modalCancel");
  return new Promise((resolve) => {
    title.textContent = opts.title || "";
    text.textContent = opts.text || "";
    text.style.display = opts.text ? "" : "none";
    ok.textContent = opts.ok || "OK";
    ok.className = opts.danger ? "danger" : "primary";
    if (opts.input) {
      input.classList.remove("hide");
      input.type = opts.type || "text";
      input.value = "";
    } else {
      input.classList.add("hide");
    }
    m.classList.remove("hide");
    if (opts.input) setTimeout(() => input.focus(), 0);
    const done = (val) => {
      m.classList.add("hide");
      ok.removeEventListener("click", onOk);
      cancel.removeEventListener("click", onCancel);
      m.removeEventListener("keydown", onKey);
      resolve(val);
    };
    const onOk = () => done(opts.input ? input.value : true);
    const onCancel = () => done(null);
    const onKey = (e) => {
      if (e.key === "Escape") onCancel();
      else if (e.key === "Enter" && opts.input) onOk();
    };
    ok.addEventListener("click", onOk);
    cancel.addEventListener("click", onCancel);
    // Слушатель на контейнере: Enter и Escape в поле ввода всплывают сюда.
    m.addEventListener("keydown", onKey);
  });
}

// ---------------------------------------------------------------- график
// Рисуем сами, без библиотек: один SVG на десятки точек, грузится мгновенно.
function chart(el, series, valueKey, color, label) {
  const w = el.clientWidth || 700, h = 180;
  const vals = series.map((s) => s[valueKey] || 0);
  const max = Math.max(...vals);

  // Пустой график не должен притворяться данными: раньше при нулевой
  // выручке ось рисовала метку «1», и казалось, что продажа была.
  if (!max) {
    el.innerHTML = `<div class="empty">${label ? "Данных за период нет" : ""}</div>`;
    return;
  }
  const pad = { l: 34, r: 8, t: 10, b: 22 };
  const iw = w - pad.l - pad.r, ih = h - pad.t - pad.b;
  const n = Math.max(1, series.length - 1);
  const X = (i) => pad.l + (iw * i) / n;
  const Y = (v) => pad.t + ih - (ih * v) / max;

  const pts = series.map((s, i) => [X(i), Y(s[valueKey] || 0)]);
  const line = pts.map((p, i) => (i ? "L" : "M") + p[0].toFixed(1) + " " + p[1].toFixed(1)).join(" ");
  const area = line + ` L ${X(n)} ${pad.t + ih} L ${pad.l} ${pad.t + ih} Z`;

  // Подписи по оси Y: 0, половина и максимум — больше на такой высоте не читается.
  const ticks = max >= 2 ? [0, max / 2, max] : [0, max];
  const grid = ticks.map((v) => {
    const y = Y(v).toFixed(1);
    return `<line x1="${pad.l}" y1="${y}" x2="${w - pad.r}" y2="${y}"
              stroke="#1b2942" stroke-width="1"/>
            <text class="axis" x="${pad.l - 6}" y="${+y + 3}" text-anchor="end">${fmt(Math.round(v))}</text>`;
  }).join("");

  // Подписи дат: первая, середина и последняя.
  const dlabels = [0, Math.floor(n / 2), n].map((i) => {
    const d = series[i]?.date || "";
    const [, m, dd] = d.split("-");
    return `<text class="axis" x="${X(i).toFixed(1)}" y="${h - 5}"
              text-anchor="${i === 0 ? "start" : i === n ? "end" : "middle"}">${dd}.${m}</text>`;
  }).join("");

  const dots = pts.map((p, i) => {
    const s = series[i];
    return `<circle cx="${p[0].toFixed(1)}" cy="${p[1].toFixed(1)}" r="9"
              fill="transparent" data-i="${i}"/>`;
  }).join("");

  el.innerHTML = `
    <svg viewBox="0 0 ${w} ${h}" preserveAspectRatio="none">
      <defs><linearGradient id="g-${el.id}" x1="0" x2="0" y1="0" y2="1">
        <stop offset="0%" stop-color="${color}" stop-opacity=".28"/>
        <stop offset="100%" stop-color="${color}" stop-opacity="0"/>
      </linearGradient></defs>
      ${grid}
      <path d="${area}" fill="url(#g-${el.id})"/>
      <path d="${line}" fill="none" stroke="${color}" stroke-width="2"
            stroke-linejoin="round" stroke-linecap="round"/>
      ${dlabels}
      <g class="hits">${dots}</g>
    </svg>
    <div class="tip" id="tip-${el.id}"></div>`;

  const tip = $(`#tip-${el.id}`, el);
  el.querySelectorAll("circle").forEach((c) => {
    c.addEventListener("mouseenter", () => {
      const s = series[+c.dataset.i];
      const [y, m, d] = s.date.split("-");
      tip.textContent = `${d}.${m}.${y}: ${fmt(s[valueKey])} ${label}`;
      tip.style.left = c.getAttribute("cx") * (el.clientWidth / w) + "px";
      tip.style.top = c.getAttribute("cy") * (el.clientHeight / h) + "px";
      tip.style.opacity = 1;
    });
    c.addEventListener("mouseleave", () => { tip.style.opacity = 0; });
  });
}

// ---------------------------------------------------------------- блоки
function rows(el, items, render) {
  el.innerHTML = items.length
    ? items.map(render).join("")
    : `<div class="empty">Пока пусто</div>`;
}

function barRows(el, items, nameOf, valOf, cls) {
  const max = Math.max(1, ...items.map(valOf));
  rows(el, items, (it) => `
    <div class="row">
      <span class="name">${esc(nameOf(it))}</span>
      <span class="bar ${cls || ""}"><i style="width:${(valOf(it) / max * 100).toFixed(1)}%"></i></span>
      <span class="num">${fmt(valOf(it))}</span>
    </div>`);
}

function cards(el, list) {
  el.innerHTML = list.map((c) => `
    <div class="card ${c.cls || ""}">
      <div class="k">${esc(c.k)}</div>
      <div class="v">${esc(c.v)}</div>
      ${c.d ? `<div class="d">${esc(c.d)}</div>` : ""}
    </div>`).join("");
}

// ---------------------------------------------------------------- данные
// Сколько строк таблицы посетителей показывать сразу: при «всё время»
// строк сотни, и рисовать их все — это сотни узлов DOM на каждый клик.
const VIS_PAGE = 100;

let state = { days: 30, stats: null, orders: null, backups: null, audit: [],
              ready: false, begetAt: "", payAt: "",
              visitors: { period: "all", from: "", to: "", who: "",
                          q: "", sort: "last_seen", dir: "desc",
                          open: new Set(), data: null, limit: VIS_PAGE },
              emails: null, emailsQuery: "" };

// Загрузка по вкладкам: каждая вкладка тянет только своё. Раньше консоль
// при старте дёргала 11 запросов (stats и orders — два раза, visitors и
// beget — по два), и самый тяжёлый /api/admin/visitors грузился всегда,
// даже когда открыт «Обзор».
async function loadStats() {
  try {
    state.stats = await api.get(`/api/admin/stats?days=${state.days}`);
    renderStats(state.stats);
    if (state.orders) renderMoney(state.orders, state.stats);
  } catch (err) { /* прошлые данные остаются на экране */ }
}

async function loadOrders() {
  try {
    state.orders = await api.get(`/api/admin/orders?days=${state.days}`);
    renderMoney(state.orders, state.stats);
  } catch (err) { /* прошлые данные остаются на экране */ }
}

async function loadBackups() {
  try {
    state.backups = await api.get("/api/admin/backups");
  } catch (_) {
    state.backups = { items: [], keep: 30, hours: 24 };
  }
  renderBackups(state.backups);
}

async function loadAudit() {
  try {
    state.audit = (await api.get("/api/admin/audit")).items || [];
  } catch (_) { /* прошлый список остаётся на экране */ }
  renderAudit();
}

// Отрисовка по вкладкам: каждая рисует только свою разметку. Раньше один
// render() рисовал всё — и падал, если данных какой-то вкладки ещё нет.
// «Откуда пришли» с подробностями: у каждого источника — сколько человек и
// сколько заходов; «Другие сайты» раскрываются в адреса сайтов-источников
// (refhost в журнале аналитики), «Прямой заход» — на «по адресу» и
// «внутри сайта». Считается первый источник человека за период, поэтому
// сумма людей равна числу людей, а не числу заходов.
function renderSources(el, s) {
  const items = s.sources || [];
  if (!items.length) {
    el.innerHTML = `<div class="empty">Пока пусто</div>`;
    return;
  }
  const max = Math.max(1, ...items.map((x) => x.people));
  const hosts = (s.source_hosts || []).slice(0, 8);
  const split = s.direct_split || {};
  const subOf = (x) => {
    const parts = [];
    if (x.visits != null) parts.push(`заходов: ${fmt(x.visits)}`);
    if (x.src === "direct" && (split.no_ref || split.internal)) {
      parts.push(`по адресу: ${fmt(split.no_ref || 0)}`);
      parts.push(`внутри сайта: ${fmt(split.internal || 0)}`);
    }
    if (x.src === "other" && hosts.length) {
      parts.push(hosts.map((h) => `${h.host} — ${fmt(h.people)}`).join(" · "));
    }
    return parts.join(" · ");
  };
  el.innerHTML = items.map((x) => {
    const sub = subOf(x);
    return `<div class="srcRow">
      <div class="row">
        <span class="name">${esc(SRC_NAMES[x.src] || x.src)}</span>
        <span class="bar"><i style="width:${(x.people / max * 100).toFixed(1)}%"></i></span>
        <span class="num">${fmt(x.people)}</span>
      </div>
      ${sub ? `<div class="srcSub">${esc(sub)}</div>` : ""}
    </div>`;
  }).join("");
}

function renderStats(s) {
  if (!s) return;
  const t = s.totals;
  $("#stamp").textContent = `за ${s.days} дн. · обновлено ${s.generated_at}`;

  cards($("#cardsNow"), [
    { k: "Заходов сегодня", v: fmt(t.visits_today),
      d: `${fmt(t.people_today)} человек` },
    { k: "Людей за период", v: fmt(t.people), d: `${fmt(t.visits)} заходов` },
    { k: "Вернулись", v: pct(t.returning_share), d: `${fmt(t.returning)} человек` },
    { k: "Оплатили", v: fmt(t.paid), d: `конверсия ${pct(t.conversion)}`, cls: "good" },
  ]);

  renderSources($("#sources"), s);
  barRows($("#devices"), s.devices, (x) => x.name, (x) => x.people);
  barRows($("#tabsList"), s.tabs, (x) => TAB_NAMES[x.tab] || x.tab,
          (x) => x.people, "ok");

  // ---------------------------------------------------------- люди
  cards($("#cardsPeople"), [
    { k: "Всего людей", v: fmt(t.people), d: "за период" },
    { k: "Заходов", v: fmt(t.visits), d: `в среднем ${(t.visits / s.days).toFixed(1)}/день` },
    { k: "Вернулись", v: fmt(t.returning), d: pct(t.returning_share) },
    { k: "Прошли тест", v: fmt(s.funnel.find((f) => f.step === "test")?.people || 0),
      d: pct(s.funnel.find((f) => f.step === "test")?.share || 0), cls: "good" },
  ]);

  chart($("#chartPeople"), s.series, "visits", "#a78bfa", "заходов");
  renderSources($("#sourcesBig"), s);

  const back = t.returning, once = Math.max(0, t.people - back);
  rows($("#retention"), [
    { n: "Пришли один раз", v: once },
    { n: "Вернулись", v: back },
  ], (x) => `
    <div class="row">
      <span class="name">${x.n}</span>
      <span class="bar"><i style="width:${t.people ? (x.v / t.people * 100).toFixed(1) : 0}%"></i></span>
      <span class="num">${fmt(x.v)}</span>
    </div>`);
}

function renderMoney(o, s) {
  if (!o) return;
  const t = s && s.totals;
  // ---------------------------------------------------------- деньги
  cards($("#cardsMoney"), [
    { k: "Выручка", v: rub(o.sum), d: `${o.paid_count} оплат`, cls: "money" },
    { k: "Комиссия", v: rub(o.fee), d: `ставка ${o.fee_rate}%`, cls: "warn" },
    { k: "На руки", v: rub(o.net), d: "после комиссии", cls: "good" },
    { k: "Средний чек", v: rub(o.avg), d: "по боевым оплатам" },
    { k: "Начали, не оплатили", v: fmt(o.unpaid_count), d: "брошенные заказы" },
    { k: "Конверсия в оплату", v: t ? pct(t.conversion) : "—",
      d: t ? "от всех зашедших" : "от всех зашедших" },
  ]);

  // Ставка комиссии — поле ввода: значение приходит с сервера, не из формы.
  const fee = $("#feeRate");
  if (fee && document.activeElement !== fee) fee.value = o.fee_rate;
  const feeNote = $("#feeNote");
  if (feeNote) {
    feeNote.textContent = o.fee
      ? `за период удержано ${rub(o.fee)}`
      : "комиссия появится вместе с боевыми оплатами";
  }

  chart($("#chartMoney"), o.series, "sum", "#fbbf24", "₽");

  // Прайс — просто список цен, без полос: полоса намекала бы на продажи.
  rows($("#plansList"), o.plans, (p) => `
    <div class="row">
      <span class="name">${esc(p.name)}</span>
      <span class="num">${rub(p.price)}</span>
    </div>`);

  // Продажи по тарифам: здесь полоса уже означает деньги, это честно.
  if (o.by_plan.length) {
    barRows($("#planSums"), o.by_plan, (p) => `${p.name} (${fmt(p.count)})`,
            (p) => p.sum, "ok");
  } else {
    $("#planSums").innerHTML = `<div class="empty">Оплат ещё не было</div>`;
  }
}

// ------------------------------------------------- резервные копии
function renderBackups(b) {
  if (!b) return;
  if (!b.items.length) {
    $("#backups").innerHTML =
      `<div class="empty">Копий пока нет — первая появится сама в течение суток</div>`;
  } else {
    const last = b.items[0];
    $("#backups").innerHTML = `
      <div class="row">
        <span class="name">Последняя копия</span>
        <span class="num">${esc(last.when)}</span>
      </div>
      <div class="row">
        <span class="name">Её размер</span>
        <span class="num">${esc(last.size_human)}</span>
      </div>
      <div class="row">
        <span class="name">Всего копий (храним ${b.keep})</span>
        <span class="num">${b.items.length}</span>
      </div>
      <div class="rows" style="margin-top:10px">${b.items.slice(0, 5).map((it) => `
        <div class="row">
          <span class="name">${esc(it.when)}</span>
          <span class="num">${esc(it.size_human)}</span>
          <a class="ghost" href="/api/admin/backup_download?file=${encodeURIComponent(it.file)}"
             download>скачать</a>
        </div>`).join("")}</div>`;
  }
}

// Действия владельца по-русски: код события в журнале короткий, но читать
// его должен человек, а не программист.
const AUDIT_NAMES = {
  admin_login: "вход в консоль",
  admin_login_fail: "неверный пароль при входе",
  admin_logout: "выход из консоли",
  admin_password: "смена пароля консоли",
  backup: "создание резервной копии",
  hosting_plan: "смена тарифа",
  hosting_paid: "отметка об оплате",
  hosting_price: "изменение цены",
  hosting_note: "заметка к тарифу",
  role_grant: "выдана роль владельца",
  role_revoke: "роль владельца снята",
  pay_ok: "оплата подтверждена",
  pay_upgrade: "доплата за смену тарифа",
  pay_check: "перепроверка заказа из консоли",
  pay_refund: "возврат платежа",
  pay_sync: "обновление кабинета ЮKassa",
  beget_sync: "обновление кабинета Beget",
  account_delete: "удаление аккаунта",
  restore: "восстановление из копии",
};

// ------------------------------------------------------------------ обзор
// Первый экран: краткая сводка каждого раздела — сервер, кабинет
// Beget, деньги, люди, платежи и копии. Сводка собирается из тех же ответов,
// что и вкладки: открывают консоль, чтобы за минуту понять «всё ли в порядке»,
// а не обходить пять вкладок.

const LEVEL_RANK = { ok: 0, warn: 1, bad: 2 };

function worstLevel(levels) {
  return levels.reduce((acc, lv) => (
    (LEVEL_RANK[lv] ?? 0) > (LEVEL_RANK[acc] ?? 0) ? lv : acc), "ok");
}

function setDot(el, level) {
  if (el) el.className = "dot " + (level || "ok");
}

function ovRow(name, value, extra) {
  return `<div class="ovRow">
    <span class="name">${esc(name)}</span>
    <span class="num">${esc(value)}</span>
    ${extra ? `<span class="num">${esc(extra)}</span>` : ""}
  </div>`;
}

// Уровень точки раздела: по тревогам сервера, а не «всегда зелёная».
// Раньше ovMoneyDot и ovPeopleDot были захардкожены в "ok" — обзор
// показывал спокойствие, даже когда сервер насчитал тревоги.
function alertLevel(alerts, keys) {
  let lvl = "ok";
  for (const a of alerts || []) {
    if (!keys.includes(a.key)) continue;
    if ((LEVEL_RANK[a.level] ?? 0) > (LEVEL_RANK[lvl] ?? 0)) lvl = a.level;
  }
  return lvl;
}

// Плашка «требует внимания»: список тревог сверху обзора. Сервер их
// считает (core/alerts.py) — экран обязан их показать, иначе сборка
// overview'а шла бы впустую.
function renderAttention(alerts) {
  const box = $("#ovAttention");
  if (!box) return;
  const list = alerts || [];
  if (!list.length) {
    box.classList.add("hide");
    box.innerHTML = "";
    return;
  }
  box.classList.remove("hide");
  box.innerHTML = list.map((a) => `
    <div class="att ${esc(a.level || "info")}">
      <span class="dot ${esc(a.level || "info") === "info" ? "ok" : esc(a.level)}"></span>
      <div class="t">
        <b>${esc(a.title || "")}</b>
        <span>${esc(a.text || "")}</span>
      </div>
    </div>`).join("");
}

function renderOverview(d) {
  if (!d) return;
  $("#stamp").textContent = `обновлено ${d.at}`;
  renderAttention(d.alerts);

  cards($("#ovCards"), [
    { k: "Оплатили сегодня", v: rub(d.money.today),
      d: `${fmt(d.money.today_count)} платежей`, cls: "money" },
    { k: `За ${d.days} дн.`, v: rub(d.money.month),
      d: `${fmt(d.money.month_count)} платежей` },
    { k: "Новых за неделю", v: fmt(d.people.new_week),
      d: `сегодня ${fmt(d.people.new_today)}` },
    { k: "С действующим тарифом", v: fmt(d.people.active_paid),
      d: `всего аккаунтов ${fmt(d.people.total)}`, cls: "good" },
    { k: "Сервер", v: d.hosting.days_left >= 0
        ? `${d.hosting.days_left} дн.` : `просрочен ${-d.hosting.days_left} дн.`,
      d: d.hosting.next_due_human,
      cls: d.hosting.level === "bad" ? "money" : "" },
    { k: "Последняя копия", v: (d.backup && d.backup.when) || "нет",
      d: d.backup ? d.backup.size_human : "копий ещё не было" },
  ]);

  // Сервер: оплата хостинга и вердикт нагрузки.
  const loadLevel = d.load.level || "ok";
  const srvLevel = worstLevel([d.hosting.level || "ok", loadLevel,
                               alertLevel(d.alerts, ["hosting", "load"])]);
  setDot($("#ovServerDot"), srvLevel);
  $("#ovServer").innerHTML = [
    ovRow("Тариф", d.hosting.plan || "—",
      d.hosting.price_rub ? `${rub(d.hosting.price_rub)}/мес` : ""),
    ovRow("Оплата сервера", d.hosting.days_left >= 0
      ? `осталось ${d.hosting.days_left} дн.`
      : `просрочен ${-d.hosting.days_left} дн.`, d.hosting.next_due_human),
    ovRow("Нагрузка", d.load.title || "—"),
  ].join("");

  // Кабинет Beget: подключён ли и что с балансом. Снимок приходит в
  // overview — отдельный запрос /api/admin/beget на обзор не нужен.
  let bgLevel = "ok", bgText = "нет данных", bgExtra = "";
  const bg = d.beget || {};
  if (!bg.configured) {
    bgLevel = "warn"; bgText = "не подключён";
  } else if (!bg.ok) {
    bgLevel = "warn"; bgText = "не ответил";
  } else {
    bgText = "кабинет доступен";
    if (bg.data && bg.data.plan_name) bgExtra = bg.data.plan_name;
  }
  const bgAlert = alertLevel(d.alerts, ["payments"]);
  setDot($("#ovBegetDot"), worstLevel([bgLevel, bgAlert]));
  const bgRows = [ovRow("Кабинет", bgText, bgExtra)];
  if (bg.data) {
    const b = bg.data;
    if (b.balance !== null && b.balance !== undefined) {
      bgRows.push(ovRow("Баланс", rub(b.balance)));
    }
    if (b.days_to_block !== null && b.days_to_block !== undefined) {
      bgRows.push(ovRow("До блокировки", `${fmt(b.days_to_block)} дн.`));
    }
  }
  $("#ovBeget").innerHTML = bgRows.join("");

  // Деньги: выручка, комиссия и «на руки». Точка — по тревогам no_sales,
  // abandoned и expired; список незакрытых заказов с кнопкой перепроверки.
  setDot($("#ovMoneyDot"), alertLevel(d.alerts, ["no_sales", "abandoned", "expired"]));
  const moneyRows = [
    ovRow("Сегодня", rub(d.money.today), `${fmt(d.money.today_count)} платежей`),
    ovRow(`За ${d.days} дн.`, rub(d.money.month), `${fmt(d.money.month_count)} платежей`),
    ovRow("На руки", rub(d.money.net), `комиссия ${rub(d.money.fee)}`),
    ovRow("Ставка комиссии", `${d.money.fee_rate}%`),
  ];
  const lost = d.abandoned || [];
  if (lost.length) {
    const sum = lost.reduce((s, o) => s + (o.price || 0), 0);
    moneyRows.push(ovRow("Брошено заказов", fmt(lost.length), rub(sum)));
    moneyRows.push(`<div class="rows" style="margin-top:8px">${lost.slice(0, 5).map((o) => `
      <div class="ovRow">
        <span class="name">${esc(o.email || o.order)}</span>
        <span class="num">${esc(o.plan_name || o.plan || "—")} · ${rub(o.price)}</span>
        <button type="button" class="ghost ovCheck" data-order="${esc(o.order)}"
                title="Перепроверить платёж в ЮKassa">перепроверить</button>
      </div>`).join("")}</div>`);
    if (lost.length > 5) moneyRows.push(ovRow("…и ещё", fmt(lost.length - 5)));
  }
  $("#ovMoney").innerHTML = moneyRows.join("");

  // Люди: аккаунты, посещаемость (из overview), истекающие тарифы.
  setDot($("#ovPeopleDot"), alertLevel(d.alerts, ["expiring", "login_fail"]));
  const peopleRows = [
    ovRow("Аккаунтов всего", fmt(d.people.total),
      `новых за неделю +${fmt(d.people.new_week)}`),
    ovRow("С действующим тарифом", fmt(d.people.active_paid)),
  ];
  const tr = d.traffic || {};
  if (tr.visits_today !== undefined) {
    peopleRows.push(ovRow("Заходов сегодня", fmt(tr.visits_today),
      `${fmt(tr.people_today)} человек`));
    peopleRows.push(ovRow(`Заходов за ${d.days} дн.`, fmt(tr.visits),
      `${fmt(tr.people)} человек`));
    peopleRows.push(ovRow("Вернулись", fmt(tr.returning),
      pct(tr.returning_share)));
  }
  const expiring = d.expiring || [];
  for (const u of expiring.slice(0, 4)) {
    peopleRows.push(ovRow("Скоро тариф", u.email || u.cid,
      `${u.days_left} дн.`));
  }
  if (expiring.length > 4) {
    peopleRows.push(ovRow("…и ещё истекают", fmt(expiring.length - 4)));
  }
  const adults = (d.audience || {}).adults || {};
  if (adults.new_week) {
    peopleRows.push(ovRow("Взрослых за неделю", `+${fmt(adults.new_week)}`,
      `платят ${fmt(adults.paid)} · ${pct(adults.conversion)}`));
  }
  $("#ovPeople").innerHTML = peopleRows.join("");

  // Платежи в ЮKassa: настроена ли касса и что в последней выборке.
  let payLevel = "ok", payText = "нет данных";
  const pays = d.payments || {};
  if (!pays.configured) {
    payLevel = "warn"; payText = "не настроена";
  } else if (!pays.ok) {
    payLevel = "warn"; payText = "кабинет не ответил";
  } else {
    payText = "кабинет доступен";
  }
  setDot($("#ovPayDot"), worstLevel([payLevel,
    alertLevel(d.alerts, ["payments"])]));
  const payRows = [ovRow("ЮKassa", payText)];
  const pdata = pays.summary;
  if (pdata) {
    payRows.push(ovRow("В выборке", `${fmt(pdata.count)} платежей`,
      `${fmt(pdata.succeeded)} прошло`));
    payRows.push(ovRow("Сумма", rub(pdata.sum)));
    if (pdata.refunded) payRows.push(ovRow("Возвраты", rub(pdata.refunded)));
  }
  $("#ovPay").innerHTML = payRows.join("");

  // Резервные копии: когда последняя и сколько всего.
  const bk = d.backup;
  setDot($("#ovBackupDot"), worstLevel([bk ? "ok" : "warn",
    alertLevel(d.alerts, ["backup"])]));
  if (!bk) {
    $("#ovBackup").innerHTML = `<div class="empty">Копий ещё не было</div>`;
  } else {
    const bkRows = [ovRow("Последняя копия", bk.when || "—", bk.size_human || "")];
    if (bk.count !== undefined) bkRows.push(ovRow("Всего копий", fmt(bk.count)));
    $("#ovBackup").innerHTML = bkRows.join("");
  }
}

async function loadOverview() {
  try {
    renderOverview(await api.get("/api/admin/overview"));
  } catch (err) {
    $("#ovCards").innerHTML =
      `<div class="empty">Не удалось загрузить: ${esc(err.message)}</div>`;
  }
}

// Ставка комиссии: сохраняется отдельным запросом, после ответа деньги
// пересчитываются заново — «на руки» должно сойтись с введённым процентом.
$("#feeSave").addEventListener("click", async (e) => {
  const btn = e.currentTarget;
  const value = Number($("#feeRate").value);
  if (!Number.isFinite(value) || value < 0 || value > 100) {
    notify("Ставка — число от 0 до 100", "bad");
    return;
  }
  btn.disabled = true;
  try {
    const r = await api.post("/api/admin/fee", { rate: value });
    $("#feeRate").value = r.rate;
    state.orders = await api.get("/api/admin/orders?days=" + (state.stats?.days || 30));
    renderMoney(state.orders, state.stats);
  } catch (err) {
    notify("Не получилось: " + err.message, "bad");
  } finally {
    btn.disabled = false;
  }
});

// Кнопка «перепроверить» у брошенного заказа на обзоре: POST
// /api/admin/order_check — сервер переспрашивает ЮKassa и при успехе
// открывает доступ. Сеть в обработчике запроса не ходит, поэтому после
// ответа просто перечитываем обзор.
$("#ovMoney").addEventListener("click", async (e) => {
  const btn = e.target.closest(".ovCheck");
  if (!btn) return;
  btn.disabled = true;
  try {
    const r = await api.post("/api/admin/order_check", { order: btn.dataset.order });
    notify(r.paid
      ? `Оплата найдена — доступ выдан (${rub(r.amount)})`
      : `Заказ ${r.order}: ${r.note || r.status || "не оплачен"}`);
    loadOverview();
  } catch (err) {
    notify("Не получилось: " + err.message, "bad");
    btn.disabled = false;
  }
});

// ------------------------------------------------------- платежи ЮKassa
// Кабинет платёжной системы: список платежей, включая те, что не дошли до
// заказа на сайте, и возвраты. Данные снимает фоновый поток, поэтому здесь
// нет сети — только отрисовка. «Обновить» ставит флаг: сеть всё равно
// остаётся в потоке, иначе страница ждала бы чужой API.

async function loadPayments() {
  const box = $("#paySyncTable");
  try {
    const d = await api.get("/api/admin/payments");
    renderPayments(d);
  } catch (err) {
    if (box) box.innerHTML =
      `<div class="empty">Не удалось загрузить: ${esc(err.message)}</div>`;
  }
}

function renderPayments(d) {
  const dot = $("#paySyncDot"), title = $("#paySyncTitle"),
        at = $("#paySyncAt"), hint = $("#paySyncHint");
  const btn = $("#paySyncBtn");
  if (btn) btn.hidden = !d.configured;
  // Отметка времени снимка: по ней «Обновить» понимает, что поток снял
  // новые данные, вместо того чтобы угадывать задержку.
  state.payAt = d.fetched_at || "";

  if (!d.configured) {
    if (dot) dot.className = "dot";
    if (title) title.textContent = "ЮKassa не настроена";
    if (at) at.textContent = "";
    if (hint) hint.textContent = d.note || "";
    cards($("#paySyncCards"), []);
    $("#paySyncTable").innerHTML = "";
    return;
  }

  const data = d.data || null;
  const sum = (data && data.summary) || {};

  if (dot) dot.className = "dot " + (d.ok ? "ok" : "warn");
  if (title) {
    title.textContent = d.ok
      ? "Кабинет доступен"
      : "Кабинет не ответил — показаны прошлые данные";
  }
  if (at) {
    at.textContent = d.fetched_at
      ? `снято ${d.fetched_at.replace("T", " ")}`
      : "ещё не снимали";
  }
  if (hint) {
    hint.textContent = d.error
      ? `Ошибка: ${d.error}`
      : (d.stale ? "Данные давно не обновлялись — нажмите «Обновить»." : "");
  }

  cards($("#paySyncCards"), [
    { k: "В выборке", v: fmt(sum.count), d: "последних платежей" },
    { k: "Прошло", v: fmt(sum.succeeded), d: "со статусом succeeded", cls: "good" },
    { k: "Сумма", v: rub(sum.sum), d: "по этой выборке", cls: "money" },
    { k: "Возвраты", v: rub(sum.refunded), d: "вернули людям", cls: "warn" },
    { k: "Отменено", v: fmt(sum.failed), d: "человек не заплатил" },
    { k: "В обработке", v: fmt(sum.pending), d: "ждём подтверждения" },
  ]);

  const items = (data && data.items) || [];
  const refunds = (data && data.refunds) || [];
  if (!items.length) {
    $("#paySyncTable").innerHTML =
      `<div class="empty">Платежей пока нет или данные ещё не сняты</div>`;
    return;
  }
  $("#paySyncTable").innerHTML = `
    <table>
      <thead><tr><th>Дата</th><th>Номер</th><th>Сумма</th>
        <th>Способ</th><th>Заказ</th><th>Статус</th></tr></thead>
      <tbody>${items.map((p) => `
        <tr>
          <td>${esc((p.created_at || "").slice(0, 16).replace("T", " "))}</td>
          <td class="muted">${esc(p.id)}</td>
          <td class="money">${esc(p.amount)} ${esc(p.currency)}</td>
          <td>${esc(payMethod(p))}</td>
          <td class="muted">${esc(p.order || "—")}</td>
          <td>${payPill(p)}</td>
        </tr>`).join("")}</tbody>
    </table>
    ${refunds.length ? `
      <h3 style="margin-top:18px">Возвраты</h3>
      <table>
        <thead><tr><th>Дата</th><th>Номер</th><th>Сумма</th>
          <th>Платёж</th><th>Статус</th></tr></thead>
        <tbody>${refunds.map((r) => `
          <tr>
            <td>${esc((r.created_at || "").slice(0, 16).replace("T", " "))}</td>
            <td class="muted">${esc(r.id)}</td>
            <td class="money">${esc(r.amount)} ${esc(r.currency)}</td>
            <td class="muted">${esc(r.payment || "—")}</td>
            <td>${r.status === "succeeded"
              ? '<span class="pill expired">возвращено</span>'
              : `<span class="pill free">${esc(r.status || "—")}</span>`}</td>
          </tr>`).join("")}</tbody>
      </table>` : ""}`;
}

// Способ оплаты так, как его назвал бы человек: тип от ЮKassa — это
// «bank_card» и «sbp», а не то, что написано на кнопке в банке.
const PAY_METHODS = { bank_card: "карта", sbp: "СБП", yoo_money: "ЮMoney",
  sberbank: "Сбербанк", tinkoff_bank: "Т-Банк", cash: "наличные",
  mobile_balance: "с телефона", b2b_sberbank: "счёт" };

function payMethod(p) {
  const human = PAY_METHODS[p.method] || p.method || "—";
  return p.card ? `${human} ···${p.card}` : human;
}

function payPill(p) {
  if (p.status === "succeeded" && p.paid) {
    return p.refunded
      ? `<span class="pill expired">возврат ${esc(String(p.refunded))} ₽</span>`
      : `<span class="pill paid">оплачен</span>`;
  }
  if (p.status === "canceled") return `<span class="pill expired">отменён</span>`;
  if (p.status === "pending") return `<span class="pill free">в обработке</span>`;
  return `<span class="pill free">${esc(p.status || "—")}</span>`;
}

// ------------------------------------------------------- кабинет Beget
// Данные провайдера сервера: тариф, цена, баланс, диск, сервер и его
// нагрузка. Снимок делает фоновый поток (core/ext.py), поэтому здесь нет
// сети — только отрисовка. «Обновить» ставит флаг: сеть остаётся в потоке,
// иначе страница консоли ждала бы чужой API.

async function loadBeget() {
  try {
    renderBeget(await api.get("/api/admin/beget"));
  } catch (err) {
    const t = $("#bgTitle");
    if (t) t.textContent = "Не удалось получить данные кабинета";
  }
}

const bgNum = (v, unit) => (v === null || v === undefined || v === ""
  ? "—" : `${fmt(v)}${unit ? " " + unit : ""}`);

function renderBeget(d) {
  const dot = $("#bgDot"), title = $("#bgTitle"), at = $("#bgAt"),
        hint = $("#bgHint"), btn = $("#bgBtn");
  if (!dot) return;
  if (btn) btn.hidden = !d.configured;
  // Отметка времени снимка: по ней «Обновить» понимает, что поток снял
  // новые данные, вместо того чтобы угадывать задержку.
  state.begetAt = d.fetched_at || "";

  if (!d.configured) {
    dot.className = "dot";
    title.textContent = "Кабинет Beget не подключён";
    at.textContent = "";
    hint.textContent = d.note || "";
    cards($("#bgCards"), []);
    return;
  }

  const data = d.data || null;
  dot.className = "dot " + (d.ok ? "ok" : "warn");
  title.textContent = d.ok
    ? "Кабинет доступен"
    : "Кабинет не ответил — показаны прошлые данные";
  at.textContent = d.fetched_at
    ? `снято ${d.fetched_at.replace("T", " ")}`
    : "ещё не снимали";
  hint.textContent = d.error
    ? `Ошибка: ${d.error}`
    : (d.stale ? "Данные давно не обновлялись — нажмите «Обновить»." : "");

  if (!data) {
    cards($("#bgCards"), []);
    if (!hint.textContent) {
      hint.textContent = "Данные появятся через несколько секунд после запуска.";
    }
    return;
  }

  const disk = data.disk_total_mb
    ? `${bgNum(data.disk_used_mb, "МБ")} из ${bgNum(data.disk_total_mb, "МБ")}`
    : bgNum(data.disk_used_mb, "МБ");
  const mem = data.memory_mb
    ? `${bgNum(data.memory_used_mb, "МБ")} из ${bgNum(data.memory_mb, "МБ")}`
    : "—";

  cards($("#bgCards"), [
    { k: "Тариф", v: data.plan_name || "—", d: "как назван у провайдера" },
    { k: "Цена", v: bgNum(data.price_month, "₽/мес"),
      d: data.price_year ? `за год — ${bgNum(data.price_year, "₽")}` : "" },
    { k: "Баланс", v: bgNum(data.balance, "₽"),
      d: data.balance !== null && data.balance <= 0 ? "пополните счёт" : "" },
    { k: "До блокировки", v: bgNum(data.days_to_block, "дн."),
      d: "срок отключения у провайдера",
      cls: data.days_to_block !== null && data.days_to_block <= 3 ? "warn" : "" },
    { k: "Диск", v: disk, d: data.disk_percent !== null && data.disk_percent !== undefined
        ? `занято ${data.disk_percent} %` : "" },
    { k: "Сервер", v: data.server || "—",
      d: data.load !== null && data.load !== undefined ? `нагрузка ${data.load}` : "" },
    { k: "Память", v: mem, d: data.uptime ? `аптайм ${data.uptime}` : "" },
  ]);
}

// «Обновить» больше не угадывает время ответа чужого API: поток снимает
// данные сам, а консоль опрашивает GET, пока снимок не сменится.
// setTimeout(4000) угадывал: если поток успевал раньше — экран висел
// зря, если медленнее — показывались старые данные без объяснения.
async function pollFresh(url, prevAt, apply, btn, busyText) {
  btn.disabled = true;
  btn.textContent = busyText;
  try {
    for (let i = 0; i < 15; i++) {
      await new Promise((r) => setTimeout(r, 1000));
      const d = await api.get(url);
      apply(d);
      if (d.fetched_at && d.fetched_at !== prevAt) return true;
    }
    return false;
  } catch (_) {
    return false;
  } finally {
    btn.disabled = false;
    btn.textContent = "Обновить";
  }
}

$("#bgBtn").addEventListener("click", async (e) => {
  const btn = e.currentTarget;
  try {
    await api.post("/api/admin/beget/refresh", {});
  } catch (err) {
    /* ошибка покажется в следующем снимке */
  }
  const before = state.begetAt || "";
  const ok = await pollFresh("/api/admin/beget", before, renderBeget,
                             btn, "обновляю…");
  if (!ok) {
    notify("Кабинет не ответил за 15 секунд — показаны прошлые данные", "bad");
  }
});

// ------------------------------------------------- тариф сервера
// Деньги и календарь хостинга: GET /api/admin/hosting — hosting.summary,
// POST — смена тарифа и отметка оплаты. Роут был в API, но консоль его
// не звала: теперь тариф сервера виден и правится рядом с нагрузкой.
async function loadHosting() {
  try {
    renderHosting(await api.get("/api/admin/hosting"));
  } catch (err) {
    const rows = $("#hostingRows");
    if (rows) rows.innerHTML =
      `<div class="empty">Не удалось загрузить: ${esc(err.message)}</div>`;
  }
}

function renderHosting(d) {
  const rows = $("#hostingRows");
  if (!rows) return;
  const p = d.plan || {};
  rows.innerHTML = [
    ovRow("Тариф", p.title || "—", d.price_rub ? `${rub(d.price_rub)}/мес` : ""),
    ovRow("Оплачен до", d.next_due_human || "—",
      d.days_left >= 0 ? `осталось ${d.days_left} дн.`
                       : `просрочен ${-d.days_left} дн.`),
  ].join("");
  const sel = $("#hostingPlan");
  if (sel && d.plans && d.plans.length) {
    if (!sel.options.length) {
      sel.innerHTML = d.plans.map((x) =>
        `<option value="${esc(x.id)}">${esc(x.title)} · ${rub(x.price_rub)}/мес</option>`
      ).join("");
    }
    sel.value = p.id || "";
  }
  const hint = $("#hostingHint");
  if (hint) hint.textContent = d.hint || d.note || "";
}

$("#hostingPlanBtn").addEventListener("click", async () => {
  const sel = $("#hostingPlan");
  try {
    await api.post("/api/admin/hosting", { action: "plan", plan_id: sel.value });
    notify("Тариф сервера: " + sel.options[sel.selectedIndex].textContent);
    loadHosting();
    loadOverview();
  } catch (err) {
    notify("Не получилось: " + err.message, "bad");
  }
});

$("#hostingPaidBtn").addEventListener("click", async () => {
  try {
    await api.post("/api/admin/hosting", { action: "paid" });
    notify("Оплата отмечена");
    loadHosting();
    loadOverview();
  } catch (err) {
    notify("Не получилось: " + err.message, "bad");
  }
});

async function refreshAudit() {
  try {
    state.audit = (await api.get("/api/admin/audit")).items || [];
    renderAudit();
  } catch (_) { /* прошлый список остаётся на экране */ }
}

// Фильтр журнала по типу действия: список опций заполняется из тех же
// данных, что и таблица, — новый тип действия не требует правки разметки.
function fillAuditFilter() {
  const sel = $("#auditFilter");
  if (!sel) return;
  const acts = [...new Set((state.audit || []).map((r) => r.act))];
  const current = sel.value;
  sel.innerHTML = `<option value="">Все действия</option>` + acts.map((a) =>
    `<option value="${esc(a)}">${esc(AUDIT_NAMES[a] || a)}</option>`).join("");
  if (acts.includes(current)) sel.value = current;
}

function renderAudit() {
  const el = $("#auditLog");
  if (!el) return;
  fillAuditFilter();
  const sel = $("#auditFilter");
  const want = sel ? sel.value : "";
  const items = (state.audit || []).filter((r) => !want || r.act === want);
  if (!items.length) {
    el.innerHTML = `<div class="empty">Записей пока нет</div>`;
    return;
  }
  el.innerHTML = items.slice(0, 30).map((r) => {
    const when = (r.t || "").replace("T", " ").slice(5, 16);
    const what = AUDIT_NAMES[r.act] || r.act;
    const bits = [];
    if (r.who) bits.push(r.who);
    if (r.ip) bits.push(r.ip);
    if (r.plan) bits.push("тариф " + r.plan);
    if (r.day) bits.push("дата " + r.day);
    if (r.email) bits.push(r.email);
    if (r.size) bits.push(r.size);
    // Неудачный вход помечается: это то, на что смотрят в первую очередь.
    const bad = r.act === "admin_login_fail";
    return `<div class="row">
      <span class="name">${esc(when)} · ${esc(what)}${bad ? " ⚠" : ""}</span>
      <span class="num">${esc(bits.join(" · "))}</span>
    </div>`;
  }).join("");
}

// ------------------------------------------------------- посетители
// Полная таблица: аккаунты и гости, IP, почта, визиты по дням, клики,
// тип (человек/бот/ИИ), регистрация, оплата и тариф. Данные приходят
// с /api/admin/visitors (core/visitors.py). Сортировка — по клику на
// заголовок, подробности — по клику на строку.

const VIS_COLS = [
  { key: "kind", label: "Тип" },
  { key: "visitor", label: "Посетитель" },
  { key: "src", label: "Источник" },
  { key: "ip", label: "IP" },
  { key: "visits_today", label: "Сег.", num: true },
  { key: "visits", label: "Входов", num: true },
  { key: "days", label: "Дней", num: true },
  { key: "per_day", label: "В день", num: true },
  { key: "clicks", label: "Кликов", num: true },
  { key: "created_at", label: "Регистрация" },
  { key: "last_seen", label: "Был" },
  { key: "paid_sum", label: "Сумма", num: true },
  { key: "last_payment_at", label: "Оплачено" },
  { key: "plan", label: "Тариф" },
];

// Короткие подписи типов для таблицы: полные («человек (возраст не
// указан)») растягивают колонку на всю ширину, а столбцов много.
// Полная подпись остаётся в подробностях строки.
const KIND_SHORT = {
  child: "до 14", teen: "14–18", adult: "взрослый",
  unknown_age: "человек", human: "гость",
  bot: "бот", ai: "ИИ", scanner: "сканер", other: "?",
};

const fmtDate = (s) => {
  const d = String(s || "").slice(0, 10);
  if (!/^\d{4}-\d{2}-\d{2}$/.test(d)) return s || "";
  return d.split("-").reverse().join(".");
};

// Короткая дата для таблицы: в этом году — «17.12», иначе «17.12.25».
// Полная дата остаётся в подсказке. Столбцов много, и 1024 px влезают
// только за счёт таких мелочей, а год в каждой ячейке — шум.
const fmtShort = (s) => {
  const d = String(s || "").slice(0, 10);
  if (!/^\d{4}-\d{2}-\d{2}$/.test(d)) return s || "";
  const [y, m, day] = d.split("-");
  const thisYear = y === String(new Date().getFullYear());
  return thisYear ? `${day}.${m}` : `${day}.${m}.${y.slice(2)}`;
};

// Дата и время одним столбцом: «17.12 16:57». Раньше первый и последний
// вход были двумя столбцами — это занимало место, а человек смотрит на
// «когда был в последний раз» с точностью до минут.
const fmtShortDT = (s) => {
  const t = String(s || "");
  const m = t.match(/^(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2})/);
  if (!m) return t ? fmtShort(t) : "";
  return `${fmtShort(m[1])} ${m[2]}`;
};

// Полная отметка с секундами — для подсказки: в ячейке время обрезано до
// минут, а сортировка идёт по секундам, и две строки с одинаковым «16:57»
// могли стоять в порядке, который без секунд выглядит ошибкой.
const fmtFull = (s) => {
  const t = String(s || "");
  if (!t) return "—";
  return t.replace("T", " ").slice(0, 19);
};

const kv = (label, val) =>
  `<div class="kv"><span>${esc(label)}</span><span>${esc(val)}</span></div>`;

function visitorKey(u) {
  return u.key || (u.id != null ? "u" + u.id : "c" + (u.cid || u.email || ""));
}

// Источник, с которого пришёл человек: самая частая метка из журнала
// (analytics пишет src на каждом визите). Пустая строка — заход без метки
// (прямой заход или старый журнал, до меток).
function visitorSrc(u) {
  const s = (u.sources || [])[0];
  if (!s) return "";
  return SRC_NAMES[s.src] || s.src;
}

function visitorMatches(u, q) {
  return [u.name, u.email, u.ip, u.cid, u.kind_label, u.kind_reason, u.ua,
    u.plan_name, visitorSrc(u)]
    .some((x) => String(x || "").toLowerCase().includes(q));
}

// Ранг типа: люди первыми (дети → подростки → взрослые → гости), затем
// машины. Сортировка по «Типу» группирует строки по смыслу, а не по
// алфавиту подписей: «до 14» и «взрослый» в алфавитном порядке стояли бы
// вперемешку с «бот» и «сканер».
const KIND_RANK = {
  child: 0, teen: 1, adult: 2, unknown_age: 2, human: 3,
  bot: 4, ai: 5, scanner: 6, other: 7,
};

// Столбцы, где первый клик должен сортировать сверху вниз: числа («кто
// больше») и даты («кто свежее»). Текст — по алфавиту, снизу вверх.
const VIS_DESC_FIRST = ["visits_today", "visits", "days", "per_day",
                        "clicks", "paid_sum", "last_seen", "created_at",
                        "last_payment_at", "first_visit"];

function visSortValue(u, key) {
  if (key === "kind") {
    const r = KIND_RANK[u.kind];
    return r === undefined ? 99 : r;
  }
  // «Посетитель»: имя, а у гостя — почта или IP. Раньше сюда склеивались
  // имя+почта+IP в одну строку, и порядок не совпадал с тем, что видно
  // в ячейке: строка начиналась с имени, а сортировалась по склейке.
  if (key === "visitor") {
    return String(u.name || u.email || u.ip || "").toLowerCase();
  }
  if (key === "src") return visitorSrc(u).toLowerCase();
  if (key === "plan") return String(u.plan_name || u.plan || "").toLowerCase();
  const v = u[key];
  return v === undefined || v === null ? "" : v;
}

// Сортировка таблицы посетителей. Правила, чтобы порядок всегда совпадал
// с тем, что человек видит в ячейках:
//   - числа сравниваются числами, даты — как строки ISO (их формат
//     «ГГГГ-ММ-ДДTЧЧ:ММ:СС» и так сортируется хронологически);
//   - пустые значения всегда внизу, независимо от направления;
//   - при равных значениях порядок задаёт «Был» (свежие первыми), затем
//     ключ строки — сортировка детерминирована и не «прыгает» между
//     перерисовками (раньше равные значения оставались в порядке сервера,
//     и при смене столбца порядок плыл);
//   - направление учитывается во всех ветках, включая смешанные типы.
function sortVisitors(items) {
  const key = state.visitors.sort || "last_seen";
  const dir = state.visitors.dir === "asc" ? 1 : -1;
  const tie = (a, b) => {
    const at = String(a.last_seen || ""), bt = String(b.last_seen || "");
    if (at !== bt) return at < bt ? 1 : -1;  // свежие первыми
    const ak = visitorKey(a), bk = visitorKey(b);
    return ak < bk ? -1 : ak > bk ? 1 : 0;
  };
  return items.slice().sort((a, b) => {
    const av = visSortValue(a, key), bv = visSortValue(b, key);
    const aEmpty = av === "" || av === null || av === undefined;
    const bEmpty = bv === "" || bv === null || bv === undefined;
    if (aEmpty && bEmpty) return tie(a, b);
    if (aEmpty) return 1;
    if (bEmpty) return -1;
    const an = typeof av === "number", bn = typeof bv === "number";
    if (an && bn) {
      if (av !== bv) return (av - bv) * dir;
      return tie(a, b);
    }
    if (an !== bn) return an ? -1 : 1;  // числа первыми (редкий случай)
    const as = String(av), bs = String(bv);
    if (as !== bs) return as.localeCompare(bs, "ru") * dir;
    return tie(a, b);
  });
}

// Выбор столбца и направления живёт в localStorage: переключение вкладок
// и перезагрузка не сбрасывают сортировку, человек возвращается к тому
// срезу, который смотрел.
function saveVisSort() {
  try {
    localStorage.setItem("careerlab.visSort", JSON.stringify({
      sort: state.visitors.sort, dir: state.visitors.dir,
    }));
  } catch (_) { /* localStorage может быть недоступен */ }
}

(function restoreVisSort() {
  try {
    const s = JSON.parse(localStorage.getItem("careerlab.visSort") || "null");
    if (s && s.sort) {
      state.visitors.sort = s.sort;
      state.visitors.dir = s.dir === "asc" ? "asc" : "desc";
    }
  } catch (_) { /* битая запись — остаётся сортировка по умолчанию */ }
})();

function kindPill(u) {
  const cls = {
    child: "child", teen: "teen", adult: "adult",
    unknown_age: "human", human: "human",
    bot: "bot", ai: "ai", scanner: "bot",
  }[u.kind] || "unknown";
  const short = KIND_SHORT[u.kind] || u.kind_label || u.kind || "—";
  // Почему такой тип — в подсказке И короткой припиской под плашкой:
  // «GPTBot», «0 кликов», «34 л.». Подсказку не видно на скриншоте и её
  // надо ловить мышью, а владелец хочет видеть причину сразу.
  const why = u.kind_reason ? ` — ${u.kind_reason}` : "";
  const note = u.kind_note
    ? `<div class="kindNote">${esc(u.kind_note)}</div>` : "";
  return `<span class="pill ${cls}" title="${esc((u.kind_label || u.kind) + why)}">` +
    `${esc(short)}</span>${note}`;
}

function visTh(c) {
  const on = state.visitors.sort === c.key;
  const arrow = on ? (state.visitors.dir === "asc" ? "▲" : "▼") : "";
  // Полное название столбца — в подсказке: «Был» в таблице короткий,
  // чтобы столбцы влезали на 1024 px без прокрутки. «Тип» объясняет,
  // откуда он берётся: аккаунт — по дате рождения, гость — по строке
  // браузера и поведению; причина видна припиской под плашкой.
  const full = {
    last_seen: "последний вход",
    kind: "как определяется тип: аккаунт — по дате рождения; гость — по строке "
      + "браузера и поведению (клики и открытые вкладки — живой человек хоть "
      + "раз нажимает). Причина — припиской "
      + "под плашкой типа, в подсказке и в подробностях строки",
  }[c.key];
  return `<th class="sortable${on ? " on" : ""}${c.num ? " num" : ""}"
    data-sort="${c.key}"${full ? ` title="${full}"` : ""}>${esc(c.label)}${arrow
    ? `<span class="arr">${arrow}</span>` : ""}</th>`;
}

async function loadVisitors() {
  const q = new URLSearchParams();
  const f = state.visitors.from, t = state.visitors.to;
  if (f) q.set("from", f);
  if (t) q.set("to", t);
  if (!f && !t) q.set("period", state.visitors.period || "all");
  if (state.visitors.who) q.set("who", state.visitors.who);
  let data;
  try {
    data = await api.get("/api/admin/visitors?" + q.toString());
  } catch (err) {
    $("#visTable").innerHTML =
      `<div class="empty">Не удалось загрузить: ${esc(err.message)}</div>`;
    return;
  }
  state.visitors.data = data;
  renderVisitors();
}

// ------------------------------------------- почты: коды подтверждения
//
// Родитель может дать доступ нескольким детям с одного ящика — и это норма,
// поэтому адрес показывается с числом аккаунтов, а не как «дубль». Подозрительным
// он становится вместе с другими признаками (см. `email_suspicious` на сервере):
// здесь это пометка, а не блокировка.

async function loadEmails() {
  let data;
  try {
    data = await api.get("/api/admin/emails");
  } catch (err) {
    const box = $("#mailTable");
    if (box) box.innerHTML =
      `<div class="empty">Не удалось загрузить: ${esc(err.message)}</div>`;
    return;
  }
  state.emails = data;
  renderEmails();
}

function renderEmails() {
  const data = state.emails;
  const box = $("#mailTable");
  if (!data || !box) return;
  const byAddr = data.by_address || [];
  const rowsList = data.rows || [];
  const susp = data.suspicious || [];

  const q = (state.emailsQuery || "").trim().toLowerCase();
  const shown = q ? byAddr.filter((a) =>
    (a.email || "").toLowerCase().indexOf(q) >= 0) : byAddr;

  const head = `<thead><tr><th>Почта</th><th>Аккаунтов</th><th>Писем</th>` +
    `<th>Ждут кода</th><th>Назначение</th><th>Последнее</th></tr></thead>`;
  const body = shown.map((a) => `
    <tr>
      <td class="name">${esc(a.email)}</td>
      <td>${fmt(a.accounts)}</td>
      <td>${fmt(a.sends)}</td>
      <td>${a.pending ? `<span class="pill bot">${fmt(a.pending)}</span>` : "—"}</td>
      <td>${esc(purposeLabel(a.purposes))}</td>
      <td>${esc(fmtShortDT(a.last_at) || "—")}</td>
    </tr>`).join("");

  const suspHtml = susp.length
    ? `<p class="hint">Пометки (не блокировка): ` +
      susp.slice(0, 10).map((s) => `${esc(s.note)} — ${esc(s.value)}`).join("; ") +
      `</p>`
    : "";

  // Поле поиска живёт в статичной разметке (admin.html), а не здесь:
  // пересобирать innerHTML вместе с <input> на каждое нажатие клавиши —
  // значит терять фокус посередине слова. Здесь обновляется только таблица.
  box.innerHTML = `
    ${shown.length ? `<table>${head}<tbody>${body}</tbody></table>`
      : `<div class="empty">Писем с кодами ещё не было</div>`}
    ${suspHtml}
    <p class="hint">Один ящик на нескольких детей — обычная ситуация семьи:
      адрес показывается с числом аккаунтов. ${fmt(rowsList.length)} писем
      в реестре, порог пометки — ${fmt(data.shared_accounts)} аккаунта на адресе
      или ${fmt(data.shared_ips)} адреса с одного IP.</p>`;
}

// Поиск по почтам: слушатель один, поле статичное — фокус не теряется.
$("#mailSearch").addEventListener("input", (e) => {
  state.emailsQuery = e.target.value;
  renderEmails();
});

function purposeLabel(purposes) {
  const parts = String(purposes || "").split(",").filter(Boolean);
  const names = parts.map((p) => p === "parent" ? "согласие родителя" : "своя почта");
  return names.length ? names.join(" + ") : "—";
}

function renderVisitors() {
  const data = state.visitors.data;
  if (!data) return;
  const all = data.items || [];
  const query = (state.visitors.q || "").trim().toLowerCase();
  const items = query ? all.filter((u) => visitorMatches(u, query)) : all.slice();

  cards($("#visCards"), [
    { k: "Посетителей", v: fmt(data.total),
      d: `аккаунтов ${fmt(data.accounts || 0)} · гостей ${fmt(data.guests || 0)}` },
    { k: "Визитов", v: fmt(data.visits || 0),
      d: `сегодня ${fmt(data.visits_today || 0)} · кликов ${fmt(data.clicks || 0)}` },
    { k: "Оплатили", v: fmt(data.paid), d: rub(data.money || 0), cls: "good" },
    { k: "Боты и ИИ", v: fmt((data.bots || 0) + (data.ai || 0) +
        (data.scanners || 0)),
      d: `ботов ${fmt(data.bots || 0)} · ИИ ${fmt(data.ai || 0)} · ` +
         `сканеров ${fmt(data.scanners || 0)}` },
  ]);

  if (!all.length) {
    $("#visTable").innerHTML =
      `<div class="empty">За этот период посетителей нет</div>`;
    $("#visHint").textContent = "";
    return;
  }
  if (!items.length) {
    $("#visTable").innerHTML =
      `<div class="empty">По поиску «${esc(query)}» никого нет</div>`;
    $("#visHint").textContent =
      `Всего ${fmt(all.length)} посетителей, поиск ничего не нашёл.`;
    return;
  }

  const sorted = sortVisitors(items);
  const head = VIS_COLS.map(visTh).join("") + "<th></th>";
  // Показываем страницу строк, а не весь список: при «всё время» строк
  // сотни, и рисовать их все — это сотни узлов DOM на каждый клик.
  const limit = state.visitors.limit || VIS_PAGE;
  const shown = sorted.slice(0, limit);
  const body = shown.map((u) => {
    const key = visitorKey(u);
    const open = state.visitors.open.has(key);
    return rowVisitor(u, open) + (open ? rowVisitorDetail(u) : "");
  }).join("");
  const rest = sorted.length - shown.length;
  const more = rest > 0
    ? `<div class="visMore"><button type="button" class="ghost" id="visMoreBtn">` +
      `Показать ещё ${Math.min(VIS_PAGE, rest)} (осталось ${fmt(rest)})</button></div>`
    : "";
  $("#visTable").innerHTML = `
    <table>
      <thead><tr>${head}</tr></thead>
      <tbody>${body}</tbody>
    </table>${more}`;
  const who = state.visitors.who;
  $("#visHint").textContent =
    `Всего ${fmt(data.total)} (аккаунтов ${fmt(data.accounts || 0)}, ` +
    `гостей ${fmt(data.guests || 0)}) · оплатили ${fmt(data.paid)} на ` +
    `${rub(data.money || 0)} · ботов ${fmt(data.bots || 0)}, ИИ ` +
    `${fmt(data.ai || 0)}, сканеров ${fmt(data.scanners || 0)}.` +
    (query ? ` Поиск: показано ${fmt(items.length)}.` : "") +
    (who ? " Фильтр: " + ({
      adult: "взрослые", child: "дети (<18)", under14: "до 14 лет",
      teen: "14–18 лет", bot: "боты", ai: "ИИ", scanner: "сканеры",
      other: "прочие", guest: "гости", all: "все посещения",
    }[who] || who) + "." : "") +
    " Кликните по строке — подробная аналитика; по заголовку — сортировка.";
}

function rowVisitor(u, open) {
  const rawName = u.name || (u.registered ? "—" : "гость");
  const name = esc(rawName);
  const email = esc(u.email || "");
  const who = u.registered
    ? (email ? `<div class="muted">${email}</div>` : "")
    : `<div class="muted">без регистрации</div>`;
  const reg = u.created_at
    ? `<span title="регистрация: ${esc(fmtFull(u.created_at))}">${
        esc(fmtShort(u.created_at))}</span>`
    : `<span class="muted">—</span>`;
  const plan = u.registered ? esc(u.plan_name || u.plan || "—") : "—";
  let pill;
  if (u.paid && u.active) {
    pill = `<span class="pill paid">оплачен</span>`;
  } else if (u.paid && !u.active) {
    pill = `<span class="pill expired">истёк</span>`;
  } else if (u.registered) {
    pill = `<span class="pill free">бесплатно</span>`;
  } else {
    pill = "";
  }
  const until = u.plan_until ? ` · до ${esc(fmtDate(u.plan_until))}` : "";
  const ips = (u.ips && u.ips.length) ? u.ips : (u.ip ? [u.ip] : []);
  const ipCell = ips.length
    ? `${esc(u.ip || ips[0])}` +
      (ips.length > 1 ? ` <span class="muted">+${ips.length - 1}</span>` : "")
    : "—";
const top = (u.click_targets && u.click_targets[0])
    ? `<div class="muted" style="font-size:10.5px;max-width:88px;
        overflow:hidden;text-overflow:ellipsis;white-space:nowrap"
        title="${esc(u.click_targets.slice(0, 5)
          .map((t) => t.el + " ×" + t.n).join("\n"))}">${
        esc(u.click_targets[0].el)} ×${fmt(u.click_targets[0].n)}</div>`
    : "";
  const money = `<span class="${u.paid_sum ? "money" : "muted"}">${
    rub(u.paid_sum || 0)}</span>`;
  const key = esc(visitorKey(u));
  // User-Agent — прямо в строке: в подробностях он есть, но чтобы
  // отличить «человека» от «сканера с пустым UA» не надо раскрывать строку.
  const uaTitle = (u.kind_label || u.kind || "") + (u.ua ? "\n" + u.ua : "");
  // Источник перехода — прямо в строке: видно, откуда пришёл человек,
  // без раскрытия подробностей. Если меток несколько, первая — самая частая.
  const srcs = u.sources || [];
  const src = visitorSrc(u);
  const srcCell = src
    ? `${esc(src)}${srcs.length > 1 ? ` <span class="muted">+${srcs.length - 1}</span>` : ""}`
    : "—";
  const srcTitle = srcs.map((s) => `${SRC_NAMES[s.src] || s.src} ×${s.n}`).join("\n");
  // Удаление: человек просит стереть аккаунт, а сам войти уже не может.
  // Кнопка в строке — чтобы не искать почту в другом поле и не промахнуться.
  const del = u.email
    ? `<button class="ghost visDel" type="button"
        data-email="${email}" data-name="${name}">удалить</button>`
    : "";
  return `<tr class="visRow${open ? " open" : ""}" data-key="${key}"
    title="${esc(uaTitle)}">
    <td>${kindPill(u)}</td>
    <td class="name">${name}${who}</td>
    <td class="muted" title="${esc(srcTitle)}">${srcCell}</td>
    <td class="muted">${ipCell}</td>
    <td class="num">${fmt(u.visits_today)}</td>
    <td class="num">${fmt(u.visits)}</td>
    <td class="num">${fmt(u.days)}</td>
    <td class="num">${u.per_day ? String(u.per_day).replace(".", ",") : "0"}</td>
    <td class="num">${fmt(u.clicks)}${top}</td>
    <td class="muted">${reg}</td>
    <td class="muted" title="первый вход: ${esc(fmtFull(u.first_visit))} ·
        был в сети: ${esc(fmtFull(u.last_seen))}">${
      esc(fmtShortDT(u.last_seen) || "—")}</td>
    <td class="num">${money} ${pill}</td>
    <td class="muted" title="оплачено: ${esc(fmtFull(u.last_payment_at))}">${u.last_payment_at
      ? esc(fmtShort(u.last_payment_at)) : "—"}</td>
    <td class="muted" title="${esc(until ? "до " + fmtDate(u.plan_until) : "")}">${plan}</td>
    <td>${del}</td>
  </tr>`;
}

function rowVisitorDetail(u) {
  const accRows = [
    kv("Тип", u.kind_label || u.kind || "—"),
    kv("Почему такой тип", u.kind_reason || "—"),
    kv("Регистрация", u.registered ? "да" : "нет"),
  ];
  if (u.registered) {
    accRows.push(kv("Имя", u.name || "—"));
    accRows.push(kv("Почта", u.email || "—"));
    accRows.push(kv("Возраст", u.age != null ? `${u.age} лет` : "не указан"));
    accRows.push(kv("Почта подтверждена", u.email_confirmed ? "да" : "нет"));
    accRows.push(kv("Тариф", (u.plan_name || u.plan || "—") +
      (u.plan_until ? " до " + fmtDate(u.plan_until) : "")));
  }
  accRows.push(kv("cid", (u.cid || "—") +
    (u.cids > 1 ? ` (+${u.cids - 1})` : "")));
  const ips = (u.ips && u.ips.length) ? u.ips.join(", ") : (u.ip || "—");
  accRows.push(kv("IP", ips));

  const visitRows = [
    kv("Первый визит", u.first_visit ? fmtDate(u.first_visit) : "—"),
    kv("Последний визит", u.last_visit ? fmtDate(u.last_visit) : "—"),
    kv("Входов всего", fmt(u.visits)),
    kv("Входов сегодня", fmt(u.visits_today)),
    kv("Дней с визитами", fmt(u.days)),
    kv("В среднем в день", u.per_day
      ? String(u.per_day).replace(".", ",") : "0"),
  ];
  const daily = Object.entries(u.daily || {})
    .sort((a, b) => b[0].localeCompare(a[0])).slice(0, 30);
  const dailyHtml = daily.length
    ? `<div class="chips">${daily.map(([d, n]) =>
        `<span class="tag">${esc(fmtDate(d))} <b>${fmt(n)}</b></span>`
      ).join("")}</div>`
    : `<span class="muted">визитов не было</span>`;
  const evNames = {
    visit: "визит", tab: "вкладка", test: "тест",
    buy_click: "клик «купить»", pay: "оплата", signup: "регистрация",
    export: "экспорт", click: "клик",
  };
  const evs = Object.entries(u.events || {}).sort((a, b) => b[1] - a[1]);
  const evHtml = evs.length
    ? `<div class="chips">${evs.map(([k, n]) =>
        `<span class="tag">${esc(evNames[k] || k)} <b>${fmt(n)}</b></span>`
      ).join("")}</div>`
    : `<span class="muted">—</span>`;

  const clicks = u.click_targets || [];
  const clicksHtml = clicks.length
    ? `<ul>${clicks.slice(0, 15).map((t) =>
        `<li><b>${esc(t.el)}</b> ×${fmt(t.n)}${
          t.tab ? ` <span>· ${esc(TAB_NAMES[t.tab] || t.tab)}</span>` : ""
        }</li>`).join("")}</ul>`
    : `<span class="muted">кликов не было</span>`;
  const tabs = u.tabs || [];
  const tabsHtml = tabs.length
    ? `<ul>${tabs.map((t) =>
        `<li>${esc(TAB_NAMES[t.tab] || t.tab)} — <b>${fmt(t.n)}</b></li>`
      ).join("")}</ul>`
    : `<span class="muted">—</span>`;

  const srcHtml = (u.sources || []).length
    ? `<div class="chips">${u.sources.map((s) =>
        `<span class="tag">${esc(SRC_NAMES[s.src] || s.src)} <b>${
          fmt(s.n)}</b></span>`).join("")}</div>`
    : `<span class="muted">—</span>`;
  // Кампании (utm_source/utm_medium/utm_campaign) и ref: по ним видно, какая
  // реклама, пост или партнёрская ссылка привели человека.
  const camps = u.campaigns || [];
  const campHtml = camps.length
    ? `<div class="chips" style="margin-top:8px">${camps.map((c) =>
        `<span class="tag">${esc(c.utm)} <b>${fmt(c.n)}</b></span>`).join("")}</div>`
    : "";
  const refs = u.refs || [];
  const refHtml = refs.length
    ? `<div class="chips" style="margin-top:8px">${refs.map((r) =>
        `<span class="tag">ref: ${esc(r.ref)} <b>${fmt(r.n)}</b></span>`).join("")}</div>`
    : "";
  const vpages = u.visit_pages || [];
  const pagesHtml = vpages.length
    ? `<div class="chips" style="margin-top:8px">${vpages.map((p) =>
        `<span class="tag">${esc(p.path)} <b>${fmt(p.n)}</b></span>`).join("")}</div>`
    : `<span class="muted">—</span>`;
  const devNames = { phone: "телефон", tablet: "планшет", desktop: "компьютер" };
  const devHtml = (u.devices || []).length
    ? `<div class="chips">${u.devices.map((d) =>
        `<span class="tag">${esc(devNames[d.dev] || d.dev)} <b>${
          fmt(d.n)}</b></span>`).join("")}</div>`
    : `<span class="muted">—</span>`;

  const moneyRows = [
    kv("Оплачено", rub(u.paid_sum || 0) +
      (u.paid_count ? ` (${u.paid_count})` : "")),
    kv("Последняя оплата", u.last_payment_at
      ? fmtDate(u.last_payment_at) : "—"),
  ];
  if (u.test_sum) moneyRows.push(kv("Тестовые оплаты", rub(u.test_sum)));
  const orders = u.orders || [];
  const ordersHtml = orders.length
    ? `<ul>${orders.map((o) =>
        `<li><b>${esc(fmtDate(o.t))}</b> · ${esc(o.plan_name || o.plan || "—")}` +
        ` · <b>${rub(o.price)}</b> · ${esc(o.status)}` +
        `${o.test ? " (тест)" : ""}${o.upgrade ? " (доплата)" : ""}</li>`
      ).join("")}</ul>`
    : `<span class="muted">оплат не было</span>`;

  return `<tr class="visDetail"><td colspan="${VIS_COLS.length + 1}">
    <div class="visDet">
      <div>
        <h4>Аккаунт и клиент</h4>
        ${accRows.join("")}
        <div class="ua">${esc(u.ua || "User-Agent не записан")}</div>
      </div>
      <div>
        <h4>Визиты по дням</h4>
        ${visitRows.join("")}
        <div style="margin-top:8px">${dailyHtml}</div>
        <h4 style="margin-top:12px">Страницы</h4>
        ${pagesHtml}
        <h4 style="margin-top:12px">События</h4>
        ${evHtml}
      </div>
      <div>
        <h4>Клики (${fmt(u.clicks || 0)})</h4>
        ${clicksHtml}
        <h4 style="margin-top:12px">Вкладки</h4>
        ${tabsHtml}
      </div>
      <div>
        <h4>Источники и устройства</h4>
        ${srcHtml}
        ${campHtml}
        ${refHtml}
        <div style="margin-top:8px">${devHtml}</div>
        <h4 style="margin-top:12px">Оплаты</h4>
        ${moneyRows.join("")}
        ${ordersHtml}
      </div>
    </div>
  </td></tr>`;
}

// Делегирование: слушатель на контейнере, а не на кнопках. Здесь же
// сортировка по заголовку, раскрытие строки и удаление.
// Раскрытие больше не перерисовывает всю таблицу: вставляется или
// удаляется одна строка <tr class="visDetail"> — раньше каждый клик
// пересобирал сотни строк и сбрасывал скролл.
function toggleVisitorRow(row) {
  const key = row.dataset.key;
  const items = (state.visitors.data && state.visitors.data.items) || [];
  const u = items.find((x) => visitorKey(x) === key);
  if (!u) return;
  if (state.visitors.open.has(key)) {
    state.visitors.open.delete(key);
    row.classList.remove("open");
    const next = row.nextElementSibling;
    if (next && next.classList.contains("visDetail")) next.remove();
  } else {
    state.visitors.open.add(key);
    row.classList.add("open");
    row.insertAdjacentHTML("afterend", rowVisitorDetail(u));
  }
}

$("#visTable").addEventListener("click", async (e) => {
  const th = e.target.closest("th.sortable");
  if (th) {
    const key = th.dataset.sort;
    if (state.visitors.sort === key) {
      state.visitors.dir = state.visitors.dir === "asc" ? "desc" : "asc";
    } else {
      state.visitors.sort = key;
      // Числа и даты обычно смотрят сверху вниз: «кто больше» или
      // «кто свежее». Текст — по алфавиту. Столбец сбрасывает страницу
      // на первую: показывать «ещё» со старого среза под новый порядок
      // смысла нет.
      state.visitors.dir = VIS_DESC_FIRST.includes(key) ? "desc" : "asc";
      state.visitors.limit = VIS_PAGE;
    }
    saveVisSort();
    renderVisitors();
    return;
  }
  // «Показать ещё»: страница строк растёт на VIS_PAGE.
  if (e.target.closest("#visMoreBtn")) {
    state.visitors.limit = (state.visitors.limit || VIS_PAGE) + VIS_PAGE;
    renderVisitors();
    return;
  }
  const btn = e.target.closest(".visDel");
  if (!btn) return;
  const email = btn.dataset.email;
  const name = btn.dataset.name || email;
  // Свой диалог вместо confirm(): нативное окно блокирует вкладку и
  // выглядит чужеродно; текст и кнопки задаёт разметка admin.html.
  const yes = await askModal({
    title: "Удалить аккаунт?",
    text: `«${name}» (${email}) со всеми анкетами. Восстановить его будет нельзя.`,
    ok: "Удалить", danger: true,
  });
  if (!yes) return;
  btn.disabled = true;
  try {
    const r = await api.post("/api/admin/delete", { email });
    notify(`Аккаунт ${r.email} удалён` +
           (r.profiles ? `, анкет: ${r.profiles}` : "") + ".");
    await loadVisitors();
    await loadAudit();
  } catch (err) {
    btn.disabled = false;
    notify("Не получилось: " + err.message, "bad");
  }
});

// Клик по строке — подробности. Отдельный слушатель, потому что удаление
// выше обрабатывает свою кнопку и прерывает обработку.
$("#visTable").addEventListener("click", (e) => {
  if (e.target.closest(".visDel") || e.target.closest("th.sortable") ||
      e.target.closest("#visMoreBtn")) return;
  const row = e.target.closest("tr.visRow");
  if (!row) return;
  toggleVisitorRow(row);
});

// Пресеты периода и свой диапазон дат.
document.querySelectorAll("#visChips .chip").forEach((b) => {
  b.addEventListener("click", () => {
    document.querySelectorAll("#visChips .chip").forEach((x) =>
      x.classList.toggle("on", x === b));
    state.visitors.period = b.dataset.period;
    state.visitors.from = "";
    state.visitors.to = "";
    state.visitors.limit = VIS_PAGE;
    $("#visFrom").value = "";
    $("#visTo").value = "";
    loadVisitors();
  });
});
// Тип посетителя: люди (взрослые, дети), боты, ИИ, сканеры, прочие и
// «Все» — абсолютно все посещения. Фильтр идёт на сервер, поэтому счётчики
// карточек пересчитываются вместе с таблицей.
$("#visWho").addEventListener("click", (e) => {
  const b = e.target.closest(".chip");
  if (!b) return;
  document.querySelectorAll("#visWho .chip").forEach((x) =>
    x.classList.toggle("on", x === b));
  state.visitors.who = b.dataset.who;
  state.visitors.limit = VIS_PAGE;
  loadVisitors();
});
// Поиск по уже загруженной таблице: почта, имя, IP, cid. С задержкой:
// на каждое нажатие клавиши пересобирать таблицу незачем, а без задержки
// строки прыгают на глазах.
let visSearchTimer = null;
$("#visSearch").addEventListener("input", (e) => {
  clearTimeout(visSearchTimer);
  const v = e.target.value;
  visSearchTimer = setTimeout(() => {
    state.visitors.q = v;
    state.visitors.limit = VIS_PAGE;
    renderVisitors();
  }, 180);
});
$("#visApply").addEventListener("click", () => {
  state.visitors.from = $("#visFrom").value;
  state.visitors.to = $("#visTo").value;
  state.visitors.limit = VIS_PAGE;
  // Свой диапазон снимает выделение с пресетов: иначе непонятно, что
  // фильтрует — кнопка «Неделя» или введённые даты.
  document.querySelectorAll("#visChips .chip").forEach((x) => x.classList.remove("on"));
  loadVisitors();
});
$("#visReset").addEventListener("click", () => {
  state.visitors.period = "all";
  state.visitors.from = "";
  state.visitors.to = "";
  state.visitors.q = "";
  state.visitors.limit = VIS_PAGE;
  $("#visFrom").value = "";
  $("#visTo").value = "";
  $("#visSearch").value = "";
  document.querySelectorAll("#visChips .chip").forEach((x) =>
    x.classList.toggle("on", x.dataset.period === "all"));
  loadVisitors();
});

// ------------------------------------------- экспорт таблицы в CSV
// Таблица посетителей — источник цифр для отчётов; выгрузить её в Excel
// или Google Sheets должно быть одним нажатием. CSV с BOM и точкой с
// запятой как разделителем: Excel на русском Windows открывает его без
// импорта и не путает десятичную запятую.
function visCsv() {
  const data = state.visitors.data;
  const all = (data && data.items) || [];
  const query = (state.visitors.q || "").trim().toLowerCase();
  const items = query ? all.filter((u) => visitorMatches(u, query)) : all;
  const sorted = sortVisitors(items);
  const cols = [
    ["Тип", (u) => u.kind_label || u.kind || ""],
    ["Почему такой тип", (u) => u.kind_reason || ""],
    ["Имя", (u) => u.name || ""],
    ["Почта", (u) => u.email || ""],
    ["Источник", (u) => visitorSrc(u)],
    ["IP", (u) => ((u.ips && u.ips.length) ? u.ips.join(", ") : u.ip || "")],
    ["Визитов сегодня", (u) => u.visits_today],
    ["Входов", (u) => u.visits],
    ["Дней", (u) => u.days],
    ["В день", (u) => u.per_day],
    ["Кликов", (u) => u.clicks],
    ["Регистрация", (u) => u.created_at || ""],
    ["Был", (u) => u.last_seen || ""],
    ["Сумма", (u) => u.paid_sum || 0],
    ["Оплачено", (u) => u.last_payment_at || ""],
    ["Тариф", (u) => u.plan_name || u.plan || ""],
    ["cid", (u) => u.cid || ""],
    ["User-Agent", (u) => u.ua || ""],
  ];
  const cell = (v) => {
    const s = String(v ?? "").replace(/\r?\n/g, " ");
    return /[",;]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
  };
  const lines = [cols.map((c) => cell(c[0])).join(";")];
  for (const u of sorted) lines.push(cols.map((c) => cell(c[1](u))).join(";"));
  return "\ufeff" + lines.join("\r\n");
}

$("#visCsv").addEventListener("click", () => {
  const blob = new Blob([visCsv()], { type: "text/csv;charset=utf-8" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "posetiteli.csv";
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
});

// ---------------------------------------------------------------- нагрузка

// Предельные значения для полос берутся с сервера вместе с показаниями:
// порог считается из тарифа (ядра, память, диск), и держать здесь копию
// значило бы однажды нарисовать зелёную полосу там, где вердикт уже ругается.
// Значения по умолчанию — для первого кадра, пока ответ не пришёл.
const LIMITS_FALLBACK = {
  rps_bad: 12800, sessions_bad: 1080, threads_bad: 360,
  mem_bad_mb: 3400, disk_free_bad_gb: 3,
};

function loadBar(value, limit) {
  const pct = Math.max(0, Math.min(100, (value / Math.max(1, limit)) * 100));
  const cls = pct > 85 ? "warn" : "ok";
  return `<span class="bar ${cls}"><i style="width:${pct.toFixed(1)}%"></i></span>`;
}

// Полоса наоборот: для того, чего должно быть МНОГО (свободное место).
// Заполняется по мере того, как запас съедается: свободно больше
// предупреждающего порога — полоса пустая, свободно ноль — полная.
function loadBarLeft(free, warnAt) {
  if (free === null || free === undefined || !warnAt) return "";
  const pct = Math.max(0, Math.min(100, (1 - free / warnAt) * 100));
  const cls = pct > 0 ? "warn" : "ok";
  return `<span class="bar ${cls}"><i style="width:${pct.toFixed(1)}%"></i></span>`;
}

function renderLoad(data) {
  const s = data.load, v = data.verdict;
  const lim = s.limits || v.limits || LIMITS_FALLBACK;
  $("#loadDot").className = "dot " + v.level;
  $("#loadTitle").textContent = v.title;
  $("#loadAt").textContent = "обновлено " + s.at;
  $("#loadWhy").innerHTML = (v.reasons || []).map((r) => `<li>${esc(r)}</li>`).join("");
  $("#loadHint").textContent = (v.attn || []).join(" ");

  const loadTxt = s.load1 === null || s.load1 === undefined
    ? "нет данных" : `${s.load1} / ${s.cpus} ядер`;
  const memTxt = s.mem_mb === null ? "нет данных" : `${s.mem_mb} МБ`;
  const memD = s.mem_total_mb ? `из ${fmt(s.mem_total_mb)} МБ` : "";
  const sysD = s.mem_used_pct === null || s.mem_used_pct === undefined
    ? "" : `машина занята на ${s.mem_used_pct} %`;

  $("#loadCards").innerHTML = [
    { k: "Запросов в минуту", v: fmt(s.rps), bar: loadBar(s.rps, lim.rps_bad),
      d: `пик ${fmt(s.rps_peak)} · предел ${fmt(lim.rps_bad)}` },
    { k: "Одновременно вошли", v: fmt(s.sessions), bar: loadBar(s.sessions, lim.sessions_bad),
      d: `предел ${fmt(lim.sessions_bad)}` },
    { k: "Потоков", v: fmt(s.threads), bar: loadBar(s.threads, lim.threads_bad),
      d: `предел ${fmt(lim.threads_bad)}` },
    { k: "Память приложения", v: memTxt, d: memD || sysD,
      bar: s.mem_mb === null ? "" : loadBar(s.mem_mb, lim.mem_bad_mb) },
    { k: "Размер базы", v: s.db_human || "—",
      d: `${fmt(s.profiles)} анкет` },
    { k: "Свободно на диске", v: s.disk_free_human || "—",
      d: s.disk_used_pct === null ? "" : `занято ${s.disk_used_pct} %`,
      bar: loadBarLeft(s.disk_free === null || s.disk_free === undefined
        ? null : s.disk_free / 1024 ** 3, lim.disk_free_warn_gb) },
    { k: "Средняя загрузка", v: loadTxt,
      d: s.load1 === null ? "только на Linux" : "за 1 минуту" },
    { k: "Работает без перезапуска", v: s.uptime_human },
  ].map((c) => `
    <div class="card">
      <div class="k">${c.k}</div>
      <div class="v" style="font-size:20px">${c.v}</div>
      ${c.bar || ""}
      ${c.d ? `<div class="d">${c.d}</div>` : ""}
    </div>`).join("");
}

async function refreshLoad() {
  if (!state.ready) return;               // консоль ещё не открыта
  if (document.hidden) return;            // вкладка в фоне — не дёргаем сервер
  if ($("#tab-now").classList.contains("hide")) return;
  try {
    renderLoad(await api.get("/api/admin/load"));
  } catch (err) {
    $("#loadTitle").textContent = "Не удалось получить показания";
    $("#loadAt").textContent = "";
  }
}

setInterval(refreshLoad, 15000);

// Обзор обновляется сам раз в минуту, пока вкладка открыта и видна:
// тревоги — то, ради чего на него смотрят, и держать устаревший экран
// с красной точкой, уже снятой на сервере, нечестно.
setInterval(() => {
  if (!state.ready || document.hidden) return;
  if ($("#tab-overview").classList.contains("hide")) return;
  loadOverview();
}, 60000);

// ------------------------------------------------------- выдать тариф
// Пока оплата не подключена, или когда человек заплатил переводом,
// доступ включается отсюда. Действие владельца и попадает в журнал.
const PLANS = [
  { id: "school", title: "Школьный", days: 365 },
  { id: "adult", title: "Взрослый", days: 365 },
  { id: "family", title: "Семейный", days: 365 },
];

(() => {
  const sel = $("#grantPlan");
  const btn = $("#grantBtn");
  if (!sel || !btn) return;
  sel.innerHTML = PLANS.map((p) =>
    `<option value="${p.id}">${p.title}</option>`).join("");
  sel.value = "adult";

  const hint = $("#grantHint");
  btn.addEventListener("click", async () => {
    const email = ($("#grantEmail").value || "").trim().toLowerCase();
    const days = parseInt($("#grantDays").value, 10) || 365;
    if (!email) {
      hint.textContent = "Укажите почту аккаунта.";
      return;
    }
    btn.disabled = true;
    hint.textContent = "Выдаю…";
    try {
      const r = await api.post("/api/admin/grant",
                               { email, plan: sel.value, days });
      hint.textContent = `Выдано: ${r.email} — ${r.plan} на ${r.days} дн.`;
      $("#grantEmail").value = "";
      refreshAudit();
    } catch (err) {
      hint.textContent = "Не вышло: " + err.message;
    } finally {
      btn.disabled = false;
    }
  });
})();

// ---------------------------------------------------------------- вход
async function trySession() {
  let ok = false;
  try { ok = (await api.get("/api/admin/session")).ok; } catch (_) { ok = false; }
  if (!ok) return false;
  $("#gate").classList.add("hide");
  $("#app").classList.remove("hide");
  state.ready = true;
  // Обновление страницы возвращает в ту же вкладку консоли и читает
  // только её данные: showTab сам решает, что грузить. Раньше здесь
  // сначала грузились stats, orders, backups, audit и вся таблица
  // посетителей, а потом вкладка перечитывала то же самое ещё раз.
  let tab = "";
  try { tab = localStorage.getItem("careerlab.adminTab") || ""; } catch (_) {}
  showTab(tab);
  return true;
}

$("#loginForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  $("#gateErr").textContent = "";
  try {
    await api.post("/api/admin/login", { password: $("#pw").value });
    $("#pw").value = "";
    await trySession();
  } catch (err) {
    $("#gateErr").textContent = err.message;
  }
});

$("#outBtn").addEventListener("click", async () => {
  await api.post("/api/admin/logout");
  location.reload();
});

$("#pwBtn").addEventListener("click", async () => {
  const pw = await askModal({
    title: "Новый пароль",
    text: "Не короче 8 символов. Старые сессии консоли погасятся.",
    ok: "Сменить", input: true, type: "password",
  });
  if (!pw) return;
  try {
    await api.post("/api/admin/password", { password: pw });
    notify("Пароль изменён", "good");
  } catch (err) {
    notify(err.message, "bad");
  }
});

$("#backupNow").addEventListener("click", async (e) => {
  const btn = e.currentTarget;
  btn.disabled = true;
  btn.textContent = "Делаю копию…";
  try {
    const r = await api.post("/api/admin/backup");
    await loadBackups();
    await loadAudit();
    notify(`Копия готова: ${r.item.file} (${r.item.size_human})`, "good");
  } catch (err) {
    notify("Не получилось: " + err.message, "bad");
  } finally {
    btn.disabled = false;
    btn.textContent = "Сделать копию сейчас";
  }
});

// Кнопка «Обновить» на вкладке «Деньги»: ставит флаг фоновому потоку и
// ждёт, пока в снимке сменится fetched_at (опрос раз в секунду, до 15 с).
// (Сам поток — в core/ext.py: в браузере и в обработчике запроса к чужому
// API не ходим.) Раньше здесь стоял setTimeout(3000): если поток не успевал,
// на экране оставались старые данные без всякого объяснения.
$("#paySyncBtn").addEventListener("click", async (e) => {
  const btn = e.currentTarget;
  try {
    await api.post("/api/admin/payments/refresh", {});
  } catch (err) {
    notify("Не получилось: " + err.message, "bad");
    return;
  }
  const before = state.payAt || "";
  const ok = await pollFresh("/api/admin/payments", before, renderPayments,
                             btn, "обновляю…");
  if (!ok) {
    notify("Кабинет не ответил за 15 секунд — показаны прошлые данные", "bad");
  }
});

// ---------------------------------------------------------------- вкладки
const ADMIN_TABS = ["overview", "now", "money", "people", "actions"];

// Показать вкладку консоли и перечитать её данные. Вызывается и по клику,
// и при входе: обновление страницы возвращает человека в ту же вкладку,
// а не на «Обзор» — как это устроено в приложении (careerlab.view).
function showTab(key) {
  if (ADMIN_TABS.indexOf(key) < 0) key = "overview";
  // Снимаем раннюю вкладку из admin_early.js: дальше всё решают классы .on
  // и .hide. Без этого CSS из <head> продолжал бы скрывать «Обзор» даже
  // после клика по нему.
  const earlyStyle = document.getElementById("earlyAdminStyle");
  if (earlyStyle) earlyStyle.remove();
  for (const c of Array.from(document.documentElement.classList)) {
    if (c.indexOf("early-") === 0) document.documentElement.classList.remove(c);
  }
  document.querySelectorAll(".tabs button").forEach((x) =>
    x.classList.toggle("on", x.dataset.tab === key));
  ADMIN_TABS.forEach((k) =>
    $("#tab-" + k).classList.toggle("hide", k !== key));
  try { localStorage.setItem("careerlab.adminTab", key); } catch (_) {}
  // Графики пересчитываются после показа: у скрытого блока ширина 0.
  setTimeout(() => {
    if (state.stats) renderStats(state.stats);
    if (state.orders) renderMoney(state.orders, state.stats);
  }, 0);
  // Каждая вкладка тянет только своё — при входе это 1–3 запроса вместо 11.
  if (key === "overview") loadOverview();
  if (key === "now") { loadStats(); refreshLoad(); loadBeget(); loadHosting(); }
  if (key === "money") {
    if (!state.stats) loadStats();
    loadOrders();
    loadPayments();
  }
  if (key === "people") {
    if (!state.stats) loadStats();
    loadVisitors();
    loadEmails();
  }
  if (key === "actions") { loadBackups(); loadAudit(); }
}

$("#auditFilter").addEventListener("change", () => renderAudit());

document.querySelectorAll(".tabs button").forEach((b) => {
  b.addEventListener("click", () => showTab(b.dataset.tab));
});

window.addEventListener("resize", () => {
  if (state.stats) renderStats(state.stats);
  if (state.orders) renderMoney(state.orders, state.stats);
});

trySession();