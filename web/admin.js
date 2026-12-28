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
let state = { days: 30, stats: null, orders: null, backups: null, audit: [],
              visitors: { period: "all", from: "", to: "", who: "",
                          q: "", sort: "last_seen", dir: "desc",
                          open: new Set(), data: null },
              emails: null, emailsQuery: "" };

async function load() {
  const [stats, orders, backups, audit] = await Promise.all([
    api.get(`/api/admin/stats?days=${state.days}`),
    api.get(`/api/admin/orders?days=${state.days}`),
    api.get("/api/admin/backups").catch(() => ({ items: [], keep: 30, hours: 24 })),
    api.get("/api/admin/audit").catch(() => ({ items: [] })),
  ]);
  state.stats = stats;
  state.orders = orders;
  state.backups = backups;
  state.audit = audit.items || [];
  render();
  // Таблицу посетителей грузим сразу, а не только по клику: иначе вкладка
  // кажется пустой, пока её не переключишь, и выглядит сломанной.
  loadVisitors();
}

function render() {
  const s = state.stats, o = state.orders;
  const t = s.totals;
  $("#stamp").textContent = `за ${s.days} дн. · обновлено ${s.generated_at}`;

  cards($("#cardsNow"), [
    { k: "Заходов сегодня", v: fmt(t.visits_today),
      d: `${fmt(t.people_today)} человек` },
    { k: "Людей за период", v: fmt(t.people), d: `${fmt(t.visits)} заходов` },
    { k: "Вернулись", v: pct(t.returning_share), d: `${fmt(t.returning)} человек` },
    { k: "Оплатили", v: fmt(t.paid), d: `конверсия ${pct(t.conversion)}`, cls: "good" },
  ]);

  barRows($("#sources"), s.sources, (x) => SRC_NAMES[x.src] || x.src,
          (x) => x.people);
  barRows($("#devices"), s.devices, (x) => x.name, (x) => x.people);
  barRows($("#tabsList"), s.tabs, (x) => TAB_NAMES[x.tab] || x.tab,
          (x) => x.people, "ok");

  // ---------------------------------------------------------- деньги
  cards($("#cardsMoney"), [
    { k: "Выручка", v: rub(o.sum), d: `${o.paid_count} оплат`, cls: "money" },
    { k: "Комиссия", v: rub(o.fee), d: `ставка ${o.fee_rate}%`, cls: "warn" },
    { k: "На руки", v: rub(o.net), d: "после комиссии", cls: "good" },
    { k: "Средний чек", v: rub(o.avg), d: "по боевым оплатам" },
    { k: "Начали, не оплатили", v: fmt(o.unpaid_count), d: "брошенные заказы" },
    { k: "Конверсия в оплату", v: pct(t.conversion), d: "от всех зашедших", cls: "good" },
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

  // ---------------------------------------------------------- люди
  cards($("#cardsPeople"), [
    { k: "Всего людей", v: fmt(t.people), d: "за период" },
    { k: "Заходов", v: fmt(t.visits), d: `в среднем ${(t.visits / s.days).toFixed(1)}/день` },
    { k: "Вернулись", v: fmt(t.returning), d: pct(t.returning_share) },
    { k: "Прошли тест", v: fmt(s.funnel.find((f) => f.step === "test")?.people || 0),
      d: pct(s.funnel.find((f) => f.step === "test")?.share || 0), cls: "good" },
  ]);

  chart($("#chartPeople"), s.series, "visits", "#a78bfa", "заходов");
  barRows($("#sourcesBig"), s.sources, (x) => SRC_NAMES[x.src] || x.src,
          (x) => x.people);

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

  // ------------------------------------------------- резервные копии
  const b = state.backups;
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

  // ------------------------------------------------- журнал действий
  renderAudit();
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

function renderOverview(d, extra) {
  if (!d) return;
  const e = extra || {};
  const load = e.load, beget = e.beget, pays = e.pays, stats = e.stats;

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
  const loadV = load && load.verdict;
  const loadLevel = (loadV && loadV.level) || d.load.level || "ok";
  const loadTitle = (loadV && loadV.title) || d.load.title || "—";
  setDot($("#ovServerDot"), worstLevel([d.hosting.level || "ok", loadLevel]));
  $("#ovServer").innerHTML = [
    ovRow("Оплата сервера", d.hosting.days_left >= 0
      ? `осталось ${d.hosting.days_left} дн.`
      : `просрочен ${-d.hosting.days_left} дн.`, d.hosting.next_due_human),
    ovRow("Нагрузка", loadTitle),
  ].join("");

  // Кабинет Beget: подключён ли и что с балансом.
  let bgLevel = "ok", bgText = "нет данных", bgExtra = "";
  if (!beget) {
    bgLevel = "warn"; bgText = "не удалось загрузить";
  } else if (!beget.configured) {
    bgLevel = "warn"; bgText = "не подключён";
  } else if (!beget.ok) {
    bgLevel = "warn"; bgText = "не ответил";
  } else {
    bgText = "кабинет доступен";
    if (beget.data && beget.data.plan_name) bgExtra = beget.data.plan_name;
  }
  setDot($("#ovBegetDot"), bgLevel);
  const bgRows = [ovRow("Кабинет", bgText, bgExtra)];
  if (beget && beget.data) {
    const b = beget.data;
    if (b.balance !== null && b.balance !== undefined) {
      bgRows.push(ovRow("Баланс", rub(b.balance)));
    }
    if (b.days_to_block !== null && b.days_to_block !== undefined) {
      bgRows.push(ovRow("До блокировки", `${fmt(b.days_to_block)} дн.`));
    }
  }
  $("#ovBeget").innerHTML = bgRows.join("");

  // Деньги: выручка, комиссия и «на руки».
  setDot($("#ovMoneyDot"), "ok");
  $("#ovMoney").innerHTML = [
    ovRow("Сегодня", rub(d.money.today), `${fmt(d.money.today_count)} платежей`),
    ovRow(`За ${d.days} дн.`, rub(d.money.month), `${fmt(d.money.month_count)} платежей`),
    ovRow("На руки", rub(d.money.net), `комиссия ${rub(d.money.fee)}`),
    ovRow("Ставка комиссии", `${d.money.fee_rate}%`),
  ].join("");

  // Люди: аккаунты и посещения за период.
  setDot($("#ovPeopleDot"), "ok");
  const peopleRows = [
    ovRow("Аккаунтов всего", fmt(d.people.total),
      `новых за неделю +${fmt(d.people.new_week)}`),
    ovRow("С действующим тарифом", fmt(d.people.active_paid)),
  ];
  if (stats && stats.totals) {
    const t = stats.totals;
    peopleRows.push(ovRow("Заходов сегодня", fmt(t.visits_today),
      `${fmt(t.people_today)} человек`));
    peopleRows.push(ovRow(`Заходов за ${stats.days} дн.`, fmt(t.visits),
      `${fmt(t.people)} человек`));
    peopleRows.push(ovRow("Вернулись", fmt(t.returning), pct(t.returning_share)));
  }
  $("#ovPeople").innerHTML = peopleRows.join("");

  // Платежи в ЮKassa: настроена ли касса и что в последней выборке.
  let payLevel = "ok", payText = "нет данных";
  if (!pays) {
    payLevel = "warn"; payText = "не удалось загрузить";
  } else if (!pays.configured) {
    payLevel = "warn"; payText = "не настроена";
  } else if (!pays.ok) {
    payLevel = "warn"; payText = "кабинет не ответил";
  } else {
    payText = "кабинет доступен";
  }
  setDot($("#ovPayDot"), payLevel);
  const payRows = [ovRow("ЮKassa", payText)];
  const pdata = pays && pays.data;
  if (pdata && pdata.summary) {
    const sm = pdata.summary;
    payRows.push(ovRow("В выборке", `${fmt(sm.count)} платежей`,
      `${fmt(sm.succeeded)} прошло`));
    payRows.push(ovRow("Сумма", rub(sm.sum)));
    if (sm.refunded) payRows.push(ovRow("Возвраты", rub(sm.refunded)));
  }
  $("#ovPay").innerHTML = payRows.join("");

  // Резервные копии: когда последняя и сколько всего.
  const bk = d.backup;
  setDot($("#ovBackupDot"), bk ? "ok" : "warn");
  if (!bk) {
    $("#ovBackup").innerHTML = `<div class="empty">Копий ещё не было</div>`;
  } else {
    const bkRows = [ovRow("Последняя копия", bk.when || "—", bk.size_human || "")];
    const total = state.backups && state.backups.items
      ? state.backups.items.length : null;
    if (total !== null) bkRows.push(ovRow("Всего копий", fmt(total)));
    $("#ovBackup").innerHTML = bkRows.join("");
  }
}

async function loadOverview() {
  try {
    const [d, stats, load, beget, pays] = await Promise.all([
      api.get("/api/admin/overview"),
      api.get("/api/admin/stats?days=" + state.days).catch(() => null),
      api.get("/api/admin/load").catch(() => null),
      api.get("/api/admin/beget").catch(() => null),
      api.get("/api/admin/payments").catch(() => null),
    ]);
    renderOverview(d, { stats, load, beget, pays });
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
    alert("Ставка — число от 0 до 100");
    return;
  }
  btn.disabled = true;
  try {
    const r = await api.post("/api/admin/fee", { rate: value });
    $("#feeRate").value = r.rate;
    state.orders = await api.get("/api/admin/orders?days=" + (state.stats?.days || 30));
    render();
  } catch (err) {
    alert("Не получилось: " + err.message);
  } finally {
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

$("#bgBtn").addEventListener("click", async (e) => {
  const btn = e.currentTarget;
  btn.disabled = true;
  try {
    await api.post("/api/admin/beget/refresh", {});
  } catch (err) {
    /* ошибка покажется в следующем снимке */
  }
  setTimeout(async () => {
    btn.disabled = false;
    await loadBeget();
  }, 4000);
});

async function refreshAudit() {
  try {
    state.audit = (await api.get("/api/admin/audit")).items || [];
    renderAudit();
  } catch (_) { /* прошлый список остаётся на экране */ }
}

function renderAudit() {
  const el = $("#auditLog");
  if (!el) return;
  const items = state.audit || [];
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
  return [u.name, u.email, u.ip, u.cid, u.kind_label, u.plan_name,
    visitorSrc(u)]
    .some((x) => String(x || "").toLowerCase().includes(q));
}

function visSortValue(u, key) {
  if (key === "visitor") {
    return ((u.name || "") + " " + (u.email || "") + " " + (u.ip || ""))
      .toLowerCase();
  }
  if (key === "src") return visitorSrc(u).toLowerCase();
  if (key === "kind") return String(u.kind_label || u.kind || "").toLowerCase();
  if (key === "plan") return String(u.plan_name || u.plan || "").toLowerCase();
  const v = u[key];
  return v === undefined || v === null ? "" : v;
}

function sortVisitors(items) {
  const key = state.visitors.sort || "last_seen";
  const dir = state.visitors.dir === "asc" ? 1 : -1;
  return items.slice().sort((a, b) => {
    const av = visSortValue(a, key), bv = visSortValue(b, key);
    const an = typeof av === "number", bn = typeof bv === "number";
    if (an && bn) return (av - bv) * dir;
    if (an) return -1;
    if (bn) return 1;
    const as = String(av), bs = String(bv);
    if (as === bs) return 0;
    if (!as) return 1;
    if (!bs) return -1;
    return as.localeCompare(bs, "ru") * dir;
  });
}

function kindPill(u) {
  const cls = {
    child: "child", teen: "teen", adult: "adult",
    unknown_age: "human", human: "human",
    bot: "bot", ai: "ai", scanner: "bot",
  }[u.kind] || "unknown";
  const short = KIND_SHORT[u.kind] || u.kind_label || u.kind || "—";
  return `<span class="pill ${cls}" title="${esc(u.kind_label || u.kind)}">` +
    `${esc(short)}</span>`;
}

function visTh(c) {
  const on = state.visitors.sort === c.key;
  const arrow = on ? (state.visitors.dir === "asc" ? "▲" : "▼") : "";
  // Полное название столбца — в подсказке: «Был» в таблице короткий,
  // чтобы столбцы влезали на 1024 px без прокрутки.
  const full = { last_seen: "последний вход" }[c.key];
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

  box.innerHTML = `
    <div class="visRange">
      <input type="search" id="mailSearch" placeholder="Поиск по почте"
             value="${esc(state.emailsQuery || "")}">
    </div>
    ${shown.length ? `<table>${head}<tbody>${body}</tbody></table>`
      : `<div class="empty">Писем с кодами ещё не было</div>`}
    ${suspHtml}
    <p class="hint">Один ящик на нескольких детей — обычная ситуация семьи:
      адрес показывается с числом аккаунтов. ${fmt(rowsList.length)} писем
      в реестре, порог пометки — ${fmt(data.shared_accounts)} аккаунта на адресе
      или ${fmt(data.shared_ips)} адреса с одного IP.</p>`;

  const search = $("#mailSearch");
  if (search) {
    search.addEventListener("input", () => {
      state.emailsQuery = search.value;
      renderEmails();
    });
  }
}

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
  const body = sorted.map((u) => {
    const key = visitorKey(u);
    const open = state.visitors.open.has(key);
    return rowVisitor(u, open) + (open ? rowVisitorDetail(u) : "");
  }).join("");
  $("#visTable").innerHTML = `
    <table>
      <thead><tr>${head}</tr></thead>
      <tbody>${body}</tbody>
    </table>`;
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
      other: "прочие", guest: "гости",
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
    ? `<span title="${esc(fmtDate(u.created_at))}">${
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
  return `<tr class="visRow${open ? " open" : ""}" data-key="${key}">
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
    <td class="muted" title="первый вход: ${esc(fmtDate(u.first_visit))} ·
        был в сети: ${esc(fmtDate(u.last_seen))}">${
      esc(fmtShortDT(u.last_seen) || "—")}</td>
    <td class="num">${money} ${pill}</td>
    <td class="muted" title="оплачено: ${esc(fmtDate(u.last_payment_at))}">${u.last_payment_at
      ? esc(fmtShort(u.last_payment_at)) : "—"}</td>
    <td class="muted" title="${esc(until ? "до " + fmtDate(u.plan_until) : "")}">${plan}</td>
    <td>${del}</td>
  </tr>`;
}

function rowVisitorDetail(u) {
  const accRows = [
    kv("Тип", u.kind_label || u.kind || "—"),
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

// Делегирование: таблица перерисовывается целиком, поэтому слушатель — на
// контейнере, а не на кнопках. Здесь же сортировка по заголовку и открытие
// подробностей по клику на строку.
$("#visTable").addEventListener("click", async (e) => {
  const th = e.target.closest("th.sortable");
  if (th) {
    const key = th.dataset.sort;
    if (state.visitors.sort === key) {
      state.visitors.dir = state.visitors.dir === "asc" ? "desc" : "asc";
    } else {
      state.visitors.sort = key;
      // Числа и даты обычно смотрят сверху вниз: «кто больше» или
      // «кто свежее». Текст — по алфавиту.
      const num = ["visits_today", "visits", "days", "per_day", "clicks",
                   "paid_sum"];
      state.visitors.dir = num.includes(key) ? "desc" : "asc";
    }
    renderVisitors();
    return;
  }
  const btn = e.target.closest(".visDel");
  if (!btn) return;
  const email = btn.dataset.email;
  const name = btn.dataset.name || email;
  if (!confirm(`Удалить аккаунт «${name}» (${email}) со всеми анкетами? `
               + "Восстановить его будет нельзя.")) return;
  btn.disabled = true;
  try {
    const r = await api.post("/api/admin/delete", { email });
    alert(`Аккаунт ${r.email} удалён` +
          (r.profiles ? `, анкет: ${r.profiles}` : "") + ".");
    await loadVisitors();
    state.audit = (await api.get("/api/admin/audit")
      .catch(() => ({ items: [] }))).items || [];
    render();
  } catch (err) {
    btn.disabled = false;
    alert("Не получилось: " + err.message);
  }
});

// Клик по строке — подробности. Отдельный слушатель, потому что удаление
// выше обрабатывает свою кнопку и прерывает обработку.
$("#visTable").addEventListener("click", (e) => {
  if (e.target.closest(".visDel") || e.target.closest("th.sortable")) return;
  const row = e.target.closest("tr.visRow");
  if (!row) return;
  const key = row.dataset.key;
  if (state.visitors.open.has(key)) state.visitors.open.delete(key);
  else state.visitors.open.add(key);
  renderVisitors();
});

// Пресеты периода и свой диапазон дат.
document.querySelectorAll("#visChips .chip").forEach((b) => {
  b.addEventListener("click", () => {
    document.querySelectorAll("#visChips .chip").forEach((x) =>
      x.classList.toggle("on", x === b));
    state.visitors.period = b.dataset.period;
    state.visitors.from = "";
    state.visitors.to = "";
    $("#visFrom").value = "";
    $("#visTo").value = "";
    loadVisitors();
  });
});
// Тип посетителя: взрослые, дети, боты, ИИ, гости. Фильтр идёт на сервер,
// поэтому счётчики карточек пересчитываются вместе с таблицей.
$("#visWho").addEventListener("click", (e) => {
  const b = e.target.closest(".chip");
  if (!b) return;
  document.querySelectorAll("#visWho .chip").forEach((x) =>
    x.classList.toggle("on", x === b));
  state.visitors.who = b.dataset.who;
  loadVisitors();
});
// Поиск по уже загруженной таблице: почта, имя, IP, cid.
$("#visSearch").addEventListener("input", (e) => {
  state.visitors.q = e.target.value;
  renderVisitors();
});
$("#visApply").addEventListener("click", () => {
  state.visitors.from = $("#visFrom").value;
  state.visitors.to = $("#visTo").value;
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
  $("#visFrom").value = "";
  $("#visTo").value = "";
  $("#visSearch").value = "";
  document.querySelectorAll("#visChips .chip").forEach((x) =>
    x.classList.toggle("on", x.dataset.period === "all"));
  loadVisitors();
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
  if (!state.stats) return;               // консоль ещё не открыта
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
  await load();
  // Обновление страницы возвращает в ту же вкладку консоли и перечитывает
  // её данные: раньше консоль всегда открывалась на «Обзоре», и человек,
  // смотревший «Люди», терял место.
  let tab = "";
  try { tab = localStorage.getItem("careerlab.adminTab") || ""; } catch (_) {}
  showTab(tab);
  loadBeget();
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
  const pw = prompt("Новый пароль (не короче 8 символов):");
  if (!pw) return;
  try {
    await api.post("/api/admin/password", { password: pw });
    alert("Пароль изменён");
  } catch (err) {
    alert(err.message);
  }
});

$("#backupNow").addEventListener("click", async (e) => {
  const btn = e.currentTarget;
  btn.disabled = true;
  btn.textContent = "Делаю копию…";
  try {
    const r = await api.post("/api/admin/backup");
    state.backups = await api.get("/api/admin/backups");
    state.audit = (await api.get("/api/admin/audit").catch(() => ({ items: [] }))).items || [];
    render();
    alert(`Копия готова: ${r.item.file} (${r.item.size_human})`);
  } catch (err) {
    alert("Не получилось: " + err.message);
  } finally {
    btn.disabled = false;
    btn.textContent = "Сделать копию сейчас";
  }
});

// Кнопка «Обновить» на вкладке «Деньги»: ставит флаг фоновому потоку и
// через пару секунд перечитывает снимок. (Сам поток — в core/ext.py: в
// браузере и в обработчике запроса к чужому API не ходим.)
$("#paySyncBtn").addEventListener("click", async (e) => {
  const btn = e.currentTarget;
  btn.disabled = true;
  btn.textContent = "обновляю…";
  try {
    await api.post("/api/admin/payments/refresh", {});
    // Поток просыпается раз в 10 секунд; 3 секунды — обычно хватает.
    await new Promise((r) => setTimeout(r, 3000));
    await loadPayments();
  } catch (err) {
    alert("Не получилось: " + err.message);
  } finally {
    btn.disabled = false;
    btn.textContent = "Обновить";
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
  if (state.stats) setTimeout(render, 0);
  // Показания нагрузки и кабинет Beget нужны только на вкладке «Сейчас».
  if (key === "now") { refreshLoad(); loadBeget(); }
  // Кабинет ЮKassa живёт на вкладке «Деньги»: снимок перечитываем при открытии.
  if (key === "money") loadPayments();
  // Обзор обновляем при каждом открытии: тревоги и сводка зависят от того,
  // что успело измениться с прошлого захода в консоль.
  if (key === "overview") loadOverview();
  // Люди и посетители на одной вкладке: таблицу перечитываем при открытии,
  // чтобы свежие регистрации были видны сразу.
  if (key === "people") { loadVisitors(); loadEmails(); }
  // Журнал действий перечитываем при открытии: после выдачи тарифа или
  // копии запись должна появиться без перезагрузки страницы.
  if (key === "actions") refreshAudit();
}

document.querySelectorAll(".tabs button").forEach((b) => {
  b.addEventListener("click", () => showTab(b.dataset.tab));
});

window.addEventListener("resize", () => { if (state.stats) render(); });

trySession();