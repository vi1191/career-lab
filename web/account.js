// Аккаунт, тарифы и оплата: окно входа и регистрации, коды подтверждения
// почты и согласия родителя, экран блокировки, окно выбора тарифа, заказ и
// опрос его статуса, панель владельца. Вынесено из app.js, чтобы формы,
// расчёт и вёрстка профиля не тонули в оплате.
//
// Файл — обычный скрипт (не модуль) и подключается ПОСЛЕ app.js: берёт
// оттуда $, api, state, auth, notify, switchView, renderProfile и другие
// общие помощники. Заканчивается запуском приложения (initTooltips, boot) —
// он здесь, потому что boot() зовёт renderAccount и открывает окно тарифов.

// Кнопка «Данные верны — зарегистрироваться» ниже «Показать результат» в форме.
// Появляется после того, как гость увидел результат. При нажатии открывает
// форму регистрации без поля имени (имя уже в анкете).
function showGuestRegisterButton() {
  const form = $("#form");
  if (!form) return;
  // Удаляем старую кнопку, если она уже есть.
  const old = $("#guestRegisterInline");
  if (old) old.remove();
  const btn = document.createElement("button");
  btn.type = "button";
  btn.id = "guestRegisterInline";
  btn.className = "primary";
  btn.style.marginTop = "8px";
  btn.textContent = "Данные верны — зарегистрироваться";
  btn.onclick = () => {
    // Имя из анкеты подставляем в форму регистрации, чтобы не спрашивать дважды.
    const prof = state.guestProfile;
    const name = (prof && prof.birth && prof.birth.name) || "";
    $("#authName").value = name;
    setAuthMode("register", true);  // fromProfile=true — скрыть поле имени
    showAuth();
  };
  // Вставляем кнопку после основной кнопки формы.
  const submit = $("#profileSubmit");
  if (submit && submit.nextSibling) {
    form.insertBefore(btn, submit.nextSibling);
  } else {
    form.appendChild(btn);
  }
}

// ------------------------------------------------------------------ views

// Доступ закрыт: почта не подтверждена, тариф не выбран или истёк. Текст
// приходит с сервера: правило «вырос из школьного тарифа» и «закончился
// год» разные, и объяснять их должен тот, кто их и применяет.
//
// Это больше не отдельный экран поверх приложения: карточка встаёт на место
// профиля, а тарифы открываются тут же в левой колонке под анкетой. Так
// видно, что на сайте есть что читать, и оплата — в одном шаге.
function renderBlocked(state) {
  const screen = $("#blockedScreen");
  if (!screen) return;
  const reason = state.reason || "";
  const title = reason === "adult" ? "Школьный тариф закончился"
    : reason === "noplan" ? "Тариф не выбран"
    : reason === "nopay" ? "Тариф не оплачен"
    : reason === "email" ? "Подтвердите почту"
    : "Оплаченный год закончился";
  $("#blockedTitle").textContent = title;
  $("#blockedText").textContent = state.message ||
    "Выберите тариф, чтобы продолжить.";
  // Школьнику доступ возвращается бесплатно и сразу: держать его за
  // экраном «выберите тариф» незачем. Сервер сам говорит, положен ли
  // школьный тариф (school_ok), — по возрасту, а не по флагу в браузере.
  const schoolBtn = $("#blockedSchool");
  if (schoolBtn) {
    schoolBtn.hidden = !state.school_ok;
    schoolBtn.onclick = async () => {
      schoolBtn.disabled = true;
      const msg = $("#blockedMsg");
      try {
        const r = await api.post("/api/plan", { plan: "school" });
        if (r && r.ok) { location.reload(); return; }
        if (msg) { msg.textContent = (r && r.error) || "не получилось"; msg.hidden = false; }
      } catch (e) {
        if (msg) { msg.textContent = String(e.message || e); msg.hidden = false; }
      } finally { schoolBtn.disabled = false; }
    };
  }
  const msg = $("#blockedMsg");
  if (msg) { msg.hidden = true; msg.textContent = ""; }
  const out = $("#blockedLogout");
  if (out) out.onclick = async () => {
    try { await api.post("/api/auth/logout", {}); } catch (_) { /* уже вышли */ }
    localStorage.removeItem("careerlab.profile");
    localStorage.removeItem("careerlab.slim");
    location.reload();
  };
  // Вкладки прячем: пока доступ закрыт, каждая из них вернула бы 403.
  // Левая колонка остаётся: там анкета и тарифы.
  const tabs = $(".tabs");
  if (tabs) tabs.hidden = true;
  const layout = $(".layout");
  if (layout) layout.classList.remove("hide-sidebar", "cosmos-mode");
  // Ранняя раскладка (early.js) прячет левую колонку, а здесь она нужна:
  // при неподтверждённой почте код вводится как раз в ней, при закрытом
  // тарифе он открывается под анкетой. boot() выходит на этом экране раньше
  // загрузки анкет, поэтому paintSlim с загруженными данными не зовётся —
  // раннюю раскладку снимаем здесь, иначе блок кодов остаётся спрятанным
  // (регрессия после state.profiles = null: защита paintSlim его держала).
  dropEarlyLayout();
  $$(".view").forEach((v) => v.classList.add("hidden"));
  screen.hidden = false;
  // При неподтверждённой почте нужен код — он в блоке кодов слева.
  // В остальных случаях причина закрытия — тариф, и он открывается сразу.
  if (reason !== "email") openPlans();
}

// ------------------------------------------------------------- окно тарифов
//
// Выбор тарифа и оплата происходят в одном окне: карточки выбираются
// нажатием, кнопка внизу одна. Раньше человек шёл на /prices, возвращался,
// искал, где платить, и получал ещё один экран — лишние переходы.
let plansCache = null;
let plansChosen = "";

async function loadPlans() {
  if (plansCache) return plansCache;
  plansCache = await api.get("/api/plans");
  return plansCache;
}

function paintPlansPay() {
  const btn = $("#plansPay");
  const p = ((plansCache && plansCache.plans) || [])
    .find((x) => x.id === plansChosen);
  if (!btn || !p) return;
  btn.dataset.plan = p.id;
  // «Продлить» — только когда оплаченный год уже закончился. Тариф, который
  // ещё ни разу не оплачен (nopay), человек выбирает впервые: для него
  // «Продлить год» звучало бы странно.
  const renew = !!(auth.access && auth.access.reason === "expired");
  if (p.price <= 0) btn.textContent = "Открыть бесплатно";
  else btn.textContent = renew ? `Продлить год — ${p.price} ₽`
                               : `Оплатить ${p.price} ₽`;
}

function paintPlansPick() {
  $$("#planPick .planPickItem").forEach((el) => {
    el.classList.toggle("on", el.dataset.plan === plansChosen);
  });
  paintPlansPay();
}

async function openPlans(prefer) {
  const modal = $("#plansModal");
  if (!modal) return;
  try {
    await loadPlans();
  } catch (e) {
    notify("тарифы не загрузились — попробуйте ещё раз", true);
    return;
  }
  // Школьный тариф показываем всем: взрослому — карточкой с пометкой
  // «только до 18 лет» (выбрать её нельзя, сервер его не выдаст), школьнику —
  // обычной выбираемой. Так видно, что до 18 лет всё бесплатно.
  const age = ageFromDate((auth.user && auth.user.birth_date) || "");
  const kid = age !== null && age < 18;
  const list = (plansCache && plansCache.plans) || [];
  const selectable = list.filter((p) => p.id !== "school" || kid);
  // Текущий тариф предвыбран: у человека, который уже выбрал adult, но не
  // оплатил, не нужно вспоминать, что он выбирал.
  const mine = (auth.user && auth.user.plan) || "";
  const wanted = prefer && selectable.some((p) => p.id === prefer) ? prefer : "";
  plansChosen = wanted || (selectable.some((p) => p.id === mine) ? mine : "")
    || (selectable[1] && selectable[1].id)
    || (selectable[0] && selectable[0].id) || "";

  const pick = $("#planPick");
  if (pick) {
    pick.innerHTML = list.map((p) => {
      const off = p.id === "school" && !kid;
      return `
      <button type="button" class="planPickItem${p.id === plansChosen ? " on" : ""}${off ? " off" : ""}"
              data-plan="${esc(p.id)}"${off ? " disabled" : ""}>
        <span class="planPickName">${esc(p.name)}</span>
        <span class="planPickSum">${p.price} ₽ <small>за год</small></span>
        <span class="planPickNote">${esc(p.note || "")}</span>
        ${off ? `<span class="planPickNote planPickUp">только до 18 лет</span>` : ""}
        <span class="planPickPick">выбрано ✓</span>
      </button>`;
    }).join("");
    if (!pick.dataset.bound) {
      pick.dataset.bound = "1";
      pick.addEventListener("click", (ev) => {
        const card = ev.target.closest(".planPickItem");
        if (!card || card.disabled) return;
        plansChosen = card.dataset.plan;
        paintPlansPick();
      });
    }
  }
  const msg = $("#plansMsg");
  if (msg) { msg.hidden = true; msg.textContent = ""; }
  paintPlansPay();
  modal.hidden = false;
  modal.classList.remove("hidden");
  // Тарифы живут в сайдбаре — колонка снова нужна.
  paintSlim();
  // Блок тарифов живёт в левой колонке — она есть только на «Профиле».
  // Если открыта карточка «доступ закрыт», вкладку не переключаем: она
  // остаётся на месте, а тарифы встают рядом в колонке.
  const blocked = $("#blockedScreen");
  if (!blocked || blocked.hidden) switchView("profile");
  // На телефоне колонка уходит вверх — подкручиваем к тарифам, иначе
  // человек нажал «Тарифы» в шапке и ничего не произошло.
  if (modal.scrollIntoView) {
    try { modal.scrollIntoView({ block: "nearest", behavior: "smooth" }); }
    catch (_) { /* старый браузер — без плавности */ }
  }
}

function closePlans() {
  const modal = $("#plansModal");
  if (!modal) return;
  modal.hidden = true;
  modal.classList.add("hidden");
  paintSlim();
}

async function payChosenPlan() {
  const plan = ($("#plansPay") || {}).dataset ? $("#plansPay").dataset.plan : "";
  if (!plan) return;
  const btn = $("#plansPay");
  const msg = $("#plansMsg");
  if (plan === "school") {
    // Школьный тариф бесплатный и открывается нажатием, а не заказом.
    btn.disabled = true;
    try {
      const r = await api.post("/api/plan", { plan: "school" });
      if (r && r.ok) { location.reload(); return; }
      if (msg) {
        msg.textContent = (r && r.error) || "не получилось открыть тариф";
        msg.hidden = false;
      }
    } catch (e) {
      if (msg) { msg.textContent = String(e.message || e); msg.hidden = false; }
    } finally {
      btn.disabled = false;
    }
    return;
  }
  closePlans();
  await startCheckout(plan);
}

// Возврат со страницы оплаты: ?paid=<заказ>. Ждём подтверждения от сервера,
// а не от адреса страницы: адрес можно открыть руками, а доступ выдаёт
// только перепроверенный платёж. Если уведомление от ЮKassa не дошло,
// сервер переспросит платёжную систему сам — поэтому здесь достаточно
// несколько раз спросить статус заказа.
//
// Отменённый платёж не ждём: человек нажал «Отменить» на странице банка,
// подтверждения не будет никогда. Раньше опрос крутил минуту и говорил
// «проверьте через минуту» — человек ждал и уходил.
//
// Отдельного экрана «проверяем оплату» нет: вместо подмены профиля — короткий
// тост, а после подтверждения страница перезагружается в профиль с плашкой
// «Тариф активен». Тост «проверяем» появляется, только если платёж ещё не
// подтверждён с первого же вопроса, — при мгновенной отмене человек сразу
// видит причину, а не «проверяем» на долю секунды.
async function checkPaidOrder(orderId) {
  for (let i = 0; i < 12; i++) {
    try {
      const st = await api.get("/api/orders/" + encodeURIComponent(orderId));
      if (st && st.paid) {
        notify("Оплата получена — доступ открыт");
        // После оплаты человек должен оказаться в профиле с плашкой
        // «Тариф активен», а не на той вкладке, где нажал «Оплатить».
        // Сохранённую вкладку стираем, иначе restoreView вернул бы туда же.
        try { localStorage.removeItem("careerlab.view"); } catch (_) {}
        location.replace("/");
        return true;
      }
      // Платёж отменён или отклонён: ждать нечего, показываем сразу.
      const pay = String((st && st.payment_status) || "");
      if (pay === "canceled" || pay === "dead") {
        notify("Платёж не прошёл — попробуйте ещё раз", true);
        return false;
      }
      if (i === 0) {
        notify("Проверяем оплату — страница обновится сама.");
      }
    } catch (e) {
      // 404 — заказа нет или он чужой: ждать нечего.
      if (e && e.error && /не найден/.test(String(e.error))) break;
    }
    await new Promise((r) => setTimeout(r, 2500));
  }
  notify("Оплата пока не подтверждена — проверьте через минуту", true);
  return false;
}

async function startCheckout(plan) {
  // Гость: тариф запоминаем, но оформляем после регистрации — иначе
  // оплата придёт «в воздух», без аккаунта, куда её выдать.
  if (auth.guest) {
    localStorage.setItem("careerlab.pendingPlan", plan);
    notify("Сначала зарегистрируйтесь: тариф сохраним и оформим сразу после входа.");
    setAuthMode("register");
    showAuth();
    return;
  }
  let order;
  try {
    order = await api.post("/api/orders", { plan });
  } catch (e) {
    // Почта не подтверждена: доступ есть, оплата закрыта. Это не ошибка,
    // а правило — показываем, что делать, а не просим войти заново.
    if (e && e.need_email) {
      notify(e.message, true);
      renderAccount();
      switchView("profile");
      return;
    }
    // Младше 14 без подтверждения родителя: платный тариф не оформится,
    // но входить заново не нужно — объясняем, что сделать.
    if (e && e.parent) {
      notify(e.message, true);
      return;
    }
    showAuth("Чтобы оформить доступ, войдите или создайте аккаунт.");
    return;
  }
  // Никакого экрана заказа: сразу на страницу оплаты. Если платёжная
  // система не подключена (order.note), объясняем тостом — заказ всё равно
  // уже создан, и вторая кнопка «Проверить оплату» ничего не добавит.
  if (order.payment_url) location.href = order.payment_url;
  else if (order.note) notify(order.note, true);
}

// Доплата adult → family: год уже оплачен взрослым тарифом, поэтому
// платится только разница, а тариф меняется до конца оплаченного срока.
// Условия («взрослый тариф активен») перепроверяет сервер.
async function startUpgrade() {
  let order;
  try {
    order = await api.post("/api/orders", { plan: "family", upgrade: true });
  } catch (e) {
    // Сервер отказал (тариф истёк, почта не подтверждена и т.п.) —
    // показываем причину, никуда не переходим.
    notify((e && e.message) || "не получилось оформить доплату", true);
    return;
  }
  if (order.payment_url) location.href = order.payment_url;
  else if (order.note) notify(order.note, true);
}

// ------------------------------------------------------------ гость

// Гость видит только «Профиль» и «Космос»: результат расчёта по дате
// рождения. Остальные вкладки (Портрет, Профессии, Матрица) скрыты —
// они открываются после регистрации (школьникам бесплатно) или оплате
// (взрослым). Так гость не видит пустых экранов и не путается, а регистрация
// остаётся единственным способом открыть всё остальное.
// (Вкладки «Тесты» больше нет: прохождение переехало в «Портрет».)
function paintGuestTabs() {
  const guest = !!auth.guest;
  for (const name of ["portrait", "professions", "matrix"]) {
    const tab = $(`.tab[data-view="${name}"]`);
    if (tab) tab.hidden = guest;
  }
}

// Блок «Так это выглядит в приложении» — снимки настоящих экранов. Как в
// прототипе: две колонки на десктопе, одна на мобильном, лёгкий наклон.
function guestShowcaseHtml() {
  return `
    <div class="guestShowcase">
      <h2>Так это выглядит в приложении</h2>
      <p class="note">Не обещания, а снимки настоящих экранов. Пример показан на демо-профиле.</p>
      <div class="showcaseGrid">
        <div class="showcaseCard">
          <img src="/img/demo-portrait.jpg" alt="Пример портрета: сильные стороны, темп и сила" loading="lazy">
          <div class="cap">
            <h3>Портрет личности</h3>
            <p>Сильные стороны, как вы решаете задачи и учитесь, темп и сила —
               в наглядных карточках. Открывается после регистрации.</p>
          </div>
        </div>
        <div class="showcaseCard">
          <img src="/img/demo-professions.jpg" alt="Пример подбора профессий из 1134" loading="lazy">
          <div class="cap">
            <h3>Подбор из 1134 профессий</h3>
            <p>Профессии с процентом похожести на ваш профиль — из классификаторов
               ОКЗ / ISCO-08 и O*NET 29.1. У каждой — из чего сложился процент.</p>
          </div>
        </div>
      </div>
    </div>`;
}

// Блок «Что откроется после регистрации» — четыре карточки-замка. Ставится
// на первый экран гостя и под результатом предпросмотра: человек видит, за
// что регистрироваться, вместо снимков-тизеров, которые убрали.
function guestLocksHtml() {
  const cards = [
    ["👤", "Портрет", "Сильные стороны, темп и сила, как вы учитесь и решаете."],
    ["🎯", "Профессии", "1134 профессии с процентом похожести на ваш профиль."],
    ["🔮", "Матрица", "Матрица судьбы по дате рождения: арканы, линии, совместимость."],
    ["📝", "Тесты", "Big Five, RIASEC, обучаемость. Набор подбирается по возрасту."],
  ];
  const items = cards.map(([icon, title, text]) => `
    <div class="lockCard">
      <div class="icon">${icon}</div>
      <h3>${title}</h3>
      <p>${text}</p>
      <span class="lockBadge">🔒 После регистрации</span>
      <div class="preview"><span class="lockIcon">🔒</span>
        <span class="lockText">Войдите или зарегистрируйтесь, чтобы открыть</span></div>
    </div>`).join("");
  return `
    <div class="guestLocks">
      <h3>Что откроется после регистрации</h3>
      <p class="note">Для школьников до 18 лет — бесплатно. Для взрослых — после
        выбора тарифа. Наведите на карточку, чтобы увидеть её заблокированной.</p>
      <div class="lockGrid">${items}</div>
    </div>`;
}

// Солнечная система для первого экрана гостя: солнце в центре, 8 планет на
// орбитах, у Сатурна и Урана кольца, у Земли Луна. Из прототипа страницы
// регистрации — «вау»-оформление вместо статичного логотипа.
function guestSolarHtml() {
  const orbits = ["o1", "o2", "o3", "o4", "o5", "o6", "o7", "o8"]
    .map((o) => `<div class="orbit ${o}"><span class="planet"></span></div>`).join("");
  return `
    <div class="guestSolar" aria-hidden="true">
      <div class="sun"></div>
      ${orbits}
    </div>`;
}

function renderGuest() {
  // У гостя профилей нет — селект активного профиля со стрелкой прячем.
  const who = $("#who");
  if (who) { who.hidden = true; who.disabled = true; }
  // На телефоне гость первым видит окно с логотипом, а не форму: класс
  // гасит порядок колонок в CSS (.layout.guestMode, media ≤860px). У
  // зарегистрированного класса нет — там форма на своём месте.
  const layout = $(".layout");
  if (layout) layout.classList.add("guestMode");
  // Ранняя раскладка (early.js) отработала: .guestMode сам ставит одну
  // колонку и прячет сайдбар. Снимаем класс и стиль, иначе early-slim
  // держал бы раскладку и ломал состояния, где сайдбар нужен.
  dropEarlyLayout();
  const box = $("#view-profile");
  if (box) {
    // Первый экран повторяет прототип страницы регистрации: форма данных
    // рождения прямо в правом экране (не в левой колонке), справа солнечная
    // система; ниже — «что откроется после регистрации». После отправки формы
    // она скрывается, появляется карточка профиля и форма регистрации.
    box.innerHTML = `<div class="guestScreen">
      <div class="guestHero">
        <div class="guestHeroText">
          <span class="freePill">Школьникам до 18 лет — всё бесплатно</span>
          <h1 class="guestTitle">Профессия, которая <span class="grad">совпадает
            с вами</span> — а не с рынком труда</h1>
          <p class="guestLead">
            Матрица судьбы, карта неба и тесты складываются в ваш профиль —
            12 осей, которые описывают, как вы думаете, решаете и учитесь.
          </p>
          <p class="guestMore">
            Из 1134 профессий подбираем те, чья форма профиля похожа на вашу.
            Профиль и матрица видны сразу — бесплатно, без регистрации.
            Остальное откроется после регистрации.
          </p>

          <!-- ШАГ 1: данные рождения. Единственная форма до просмотра профиля. -->
          <form class="birthForm" id="guestBirthForm">
            <div class="formRow">
              <label>Имя
                <input id="guestName" type="text" placeholder="Как вас зовут" maxlength="60">
              </label>
              <label>Дата рождения
                <input id="guestDate" type="date">
              </label>
            </div>
            <div class="formRow">
              <label>Время рождения
                <input id="guestTime" type="time">
              </label>
              <label>Город рождения
                <!-- list="cityList": тот же справочник, что и у формы в
                     сайдбаре — loadCities() наполняет его городами России и
                     крупными городами мира (datalist_cities в core/place.py).
                     Свой список из девяти городов был и тонул рядом с
                     библиотекой: человек писал «Пар» и не видел Парижа. -->
                <input id="guestCity" type="text" placeholder="Начните вводить: Москва, Paris…" list="cityList">
              </label>
            </div>
            <button class="primary" id="guestShowProfileBtn" style="width:100%">
              Показать профиль бесплатно
            </button>
          </form>
          <p class="microNote" id="guestBirthNote">
            <b>Регистрация не нужна</b> для первого расчёта. Время рождения
            уточняет карту неба — чем точнее, тем интереснее результат.
          </p>
          <p class="guestLoginLine">
            Уже есть аккаунт? <a href="#" id="guestLoginLink">Войти</a>
          </p>

          <!-- Форма входа: появляется по ссылке «Войти», скрывает форму данных. -->
          <div id="guestLoginForm" class="panelCard regForm" hidden>
            <h2>Вход в аккаунт</h2>
            <label>Почта
              <input id="guestLoginEmail" type="email" placeholder="you@example.com">
            </label>
            <label style="margin-top:12px">Пароль
              <span class="pwWrap">
                <input id="guestLoginPass" type="password" placeholder="Ваш пароль">
                <button type="button" class="pwToggle" data-pw="guestLoginPass" title="Показать пароль" aria-label="Показать пароль">👁</button>
              </span>
            </label>
            <button class="primary" id="guestLoginBtn" style="width:100%; margin-top:12px">Войти</button>
            <p class="guestBackLine"><a href="#" id="guestLoginBack">← Назад к анкете</a></p>
          </div>

          <!-- ШАГ 2: профиль + регистрация. Появляются только после «Показать профиль». -->
          <div id="guestResultBlock" hidden>
            <div class="panelCard">
              <div class="cap">Профиль готов · фрагмент из 12 осей</div>
              <div class="axisRow"><span>Анализ и глубина</span><span class="val">86</span><span class="bar"><i data-w="86%"></i></span></div>
              <div class="axisRow"><span>Самостоятельность</span><span class="val">79</span><span class="bar"><i data-w="79%"></i></span></div>
              <div class="axisRow"><span>Творчество и образы</span><span class="val">74</span><span class="bar"><i data-w="74%"></i></span></div>
              <div class="axisRow"><span>Эмпатия и чувство</span><span class="val">71</span><span class="bar"><i data-w="71%"></i></span></div>
              <div class="axisRow"><span>Обучаемость</span><span class="val">81</span><span class="bar"><i data-w="81%"></i></span></div>
              <div class="demoFoot">
                Матрица, небо и имя посчитаны. Тесты уточнят формат и темп.
                <b>Полный портрет и подбор — после регистрации.</b>
              </div>
            </div>

            <div class="panelCard regForm">
              <h2>Сохраните профиль</h2>
              <span class="ctxLine"><span class="dot"></span><span id="guestCtxText">Данные рождения сохранены</span></span>
              <p class="why">
                Осталось почта и пароль — <b>код из письма придёт сразу</b>,
                ввод занимает 10 секунд. Имя и дата рождения уже подставлены.
              </p>
              <label>Почта
                <input id="guestRegEmail" type="email" placeholder="you@example.com">
              </label>
              <label style="margin-top:12px">Пароль
                <span class="pwWrap">
                  <input id="guestRegPass" type="password" placeholder="Не короче 8 символов">
                  <button type="button" class="pwToggle" data-pw="guestRegPass" title="Показать пароль" aria-label="Показать пароль">👁</button>
                </span>
              </label>
              <label class="check">
                <input type="checkbox" id="guestRegConsent">
                <span>Согласен(на) с <a href="/privacy" target="_blank">политикой конфиденциальности</a>
                  и обработкой персональных данных</span>
              </label>
              <!-- Младше 14 согласие даёт законный представитель: поле его почты
                   появляется, если дата рождения даёт возраст меньше 14. -->
              <label id="guestRegParentRow" style="margin-top:12px" hidden>Почта родителя
                <input id="guestRegParentEmail" type="email" placeholder="roditel@example.com">
              </label>
              <button class="primary" id="guestRegBtn" style="width:100%">Создать аккаунт и открыть всё</button>
              <div class="codeWarn">
                Младше 14 лет? Понадобится почта родителя — код согласия придёт ему.
                Школьный тариф бесплатный.
              </div>
              <div class="trust">
                <span>Школьникам до 18 — бесплатно</span>
                <span>Без автопродления</span>
                <span>Чек на почту</span>
              </div>
            </div>
          </div>

        </div>
        ${guestSolarHtml()}
      </div>
      ${guestShowcaseHtml()}
      ${guestLocksHtml()}
    </div>`;

    // Форма данных рождения не отправляется сама (кнопка считает профиль
    // через fetch): гасим submit, иначе CSP-запрет на inline-обработчики и
    // перезагрузка страницы.
    const birthForm = $("#guestBirthForm");
    if (birthForm) birthForm.addEventListener("submit", (e) => e.preventDefault());

    // Обработчик кнопки «Показать профиль бесплатно».
    const showBtn = $("#guestShowProfileBtn");
    if (showBtn) {
      showBtn.onclick = async () => {
        const name = $("#guestName").value.trim();
        const date = $("#guestDate").value;
        const time = $("#guestTime").value;
        const city = $("#guestCity").value.trim();
        if (!date) { notify("Укажите дату рождения", true); return; }
        showBtn.disabled = true;
        showBtn.textContent = "Считаю…";
        try {
          // Собираем строку-подтверждение из введённых данных.
          const parts = [name, date, time, city].filter(Boolean);
          $("#guestCtxText").textContent = parts.length
            ? parts.join(" · ")
            : "Данные рождения сохранены";
          // Пустой город: явно предупреждаем, что считаем по Москве.
          if (!city) {
            notify("Город не указан — считаю по Москве. Укажите город для точного расчёта.", true);
          }
          // Отправляем на сервер для расчёта профиля.
          const body = {
            name: name || "Без имени",
            date: date,
            time: time,
            place: city || "Москва",
            country: null,
            lat: 0,
            lon: 0,
            utc: null,
            gender: null,
          };
          const r = await api.post("/api/preview", body);
          state.pendingBody = body;
          state.guestProfile = r.profile;
          // Меняем состояние: форма данных уходит, профиль и регистрация приходят.
          $("#guestBirthForm").hidden = true;
          $("#guestBirthNote").hidden = true;
          const block = $("#guestResultBlock");
          block.hidden = false;
          animateGuestBars(block);
          // Младше 14 согласие даёт родитель: показываем поле его почты.
          const age = ageFromDate(date);
          const parentRow = $("#guestRegParentRow");
          if (parentRow) {
            parentRow.hidden = !(age !== null && age < PARENT_CONSENT_AGE);
          }
          block.scrollIntoView({ behavior: "smooth", block: "start" });
        } catch (e) {
          notify("Не вышло: " + e.message, true);
          showBtn.disabled = false;
          showBtn.textContent = "Показать профиль бесплатно";
        }
      };
    }

    // Обработчик кнопки регистрации. Та же логика, что и в форме #authForm:
    // гость уже заполнил анкету, поэтому после создания аккаунта сохраняем
    // её в созданный аккаунт — заново ничего набирать не нужно.
    const regBtn = $("#guestRegBtn");
    if (regBtn) {
      regBtn.onclick = async () => {
        const email = $("#guestRegEmail").value.trim();
        const pass = $("#guestRegPass").value;
        const consent = $("#guestRegConsent").checked;
        if (!email || !pass) { notify("Заполните почту и пароль", true); return; }
        if (pass.length < 8) { notify("Пароль короче 8 символов", true); return; }
        if (!consent) { notify("Поставьте галочку согласия", true); return; }
        regBtn.disabled = true;
        regBtn.textContent = "Создаю аккаунт…";
        try {
          const body = {
            email: email,
            password: pass,
            name: (state.guestProfile && state.guestProfile.birth.name) || "Без имени",
            birth_date: state.pendingBody.date,
            consent_data: 1,
            consent_news: 0,
          };
          // Младше 14 — согласие даёт законный представитель: нужна его почта,
          // на которую придёт код согласия. Возраст считает браузер, сервер
          // перепроверяет сам.
          const age = ageFromDate(state.pendingBody.date);
          if (age !== null && age < PARENT_CONSENT_AGE) {
            const pEl = $("#guestRegParentEmail");
            const pEmail = (pEl && pEl.value || "").trim();
            if (!pEmail) {
              notify("Укажите почту родителя: без неё аккаунт ребёнка не создать", true);
              regBtn.disabled = false;
              regBtn.textContent = "Создать аккаунт и открыть всё";
              return;
            }
            body.parent_email = pEmail;
          }
          const r = await api.post("/api/auth/register", body);
          if (!r || !r.ok) throw new Error((r && r.error) || "не удалось создать аккаунт");
          // Гость уже заполнил анкету и подтвердил данные: сохраняем её в
          // созданный аккаунт. Ребёнку младше 14 анкета откладывается до кодов
          // родителя (localStorage), остальным пробуем сохранить сразу — при
          // неподтверждённой почте анкета остаётся в localStorage и сохранится
          // после ввода кода на экране блокировки.
          if (state.pendingBody) {
            if (r.parent && r.parent.needed && !r.parent.confirmed) {
              localStorage.setItem("careerlab.pendingProfile",
                                   JSON.stringify(state.pendingBody));
              // Ребёнок ждёт коды: аккаунт создан, страницу не перезагружаем —
              // показываем блок ввода кодов в профиле, иначе данные стёрлись бы.
              auth.user = r.user;
              auth.parent = r.parent;
              auth.guest = false;
              state.pendingBody = null;
              renderAccount();
              return;
            }
            try {
              const prof = await api.post("/api/profiles", state.pendingBody);
              state.profileId = prof.id;
              localStorage.setItem("careerlab.profile", prof.id);
            } catch (e) {
              if (e.blocked || e.reason === "email") {
                localStorage.setItem("careerlab.pendingProfile",
                                     JSON.stringify(state.pendingBody));
              }
            }
            state.pendingBody = null;
          }
          notify("Аккаунт создан! Проверьте почту.", false);
          setTimeout(() => location.reload(), 1200);
        } catch (e) {
          notify(e.message, true);
          regBtn.disabled = false;
          regBtn.textContent = "Создать аккаунт и открыть всё";
        }
      };
    }
  }
  // «У меня есть аккаунт» — ссылка под формой данных рождения. При нажатии
  // форма данных рождения скрывается, появляется форма входа.
  const loginLink = $("#guestLoginLink");
  if (loginLink) {
    loginLink.onclick = () => {
      $("#guestBirthForm").hidden = true;
      $("#guestBirthNote").hidden = true;
      $("#guestLoginForm").hidden = false;
      $("#guestLoginForm").scrollIntoView({ behavior: "smooth", block: "start" });
    };
  }
  // Форма входа: почта + пароль + кнопка «Войти».
  const loginForm = $("#guestLoginForm");
  if (loginForm) {
    const loginBtn = $("#guestLoginBtn");
    if (loginBtn) {
      loginBtn.onclick = async () => {
        const email = $("#guestLoginEmail").value.trim();
        const pass = $("#guestLoginPass").value;
        if (!email || !pass) { notify("Заполните почту и пароль", true); return; }
        loginBtn.disabled = true;
        loginBtn.textContent = "Вхожу…";
        try {
          const r = await api.post("/api/auth/login", { email, password: pass });
          if (r && r.ok) {
            location.reload();
          } else {
            throw new Error(r.error || "не удалось войти");
          }
        } catch (e) {
          notify(e.message, true);
          loginBtn.disabled = false;
          loginBtn.textContent = "Войти";
        }
      };
    }
    // Ссылка «← Назад к анкете» возвращает форму данных рождения.
    const backLink = $("#guestLoginBack");
    if (backLink) {
      backLink.onclick = () => {
        $("#guestLoginForm").hidden = true;
        $("#guestBirthForm").hidden = false;
        $("#guestBirthNote").hidden = false;
      };
    }
  }
  // У гостя нет кнопки «Сохранить профиль» — она в скрытом сайдбаре.
  const submit = $("#profileSubmit");
  if (submit) submit.hidden = true;
}

// Анимация полос профиля: полосы сначала прыгают на случайные значения (как
// будто профиль считается), затем оседают на финальные. 1.5 секунды.
function animateGuestBars(root) {
  const bars = Array.from(root.querySelectorAll(".bar i"));
  bars.forEach((el) => { el.style.transition = "none"; });
  // Фаза 1: случайные значения, 3 скачка по 250 мс.
  let tick = 0;
  const jump = setInterval(() => {
    bars.forEach((el) => {
      el.style.width = (35 + Math.random() * 60).toFixed(0) + "%";
    });
    tick += 1;
    if (tick >= 3) {
      clearInterval(jump);
      // Фаза 2: плавное оседание на финальные значения.
      bars.forEach((el, i) => {
        el.style.transition = "width .8s cubic-bezier(.2,.7,.2,1)";
        setTimeout(() => { el.style.width = el.dataset.w; }, 100 + i * 90);
      });
    }
  }, 250);
}

// После предпросмотра: показать результат. Кнопка регистрации живёт под
// «Показать результат» в форме (showGuestRegisterButton) — центральное окно
//-дубль убрано по решению владельца. Под результатом — тот же блок
// «что откроется после регистрации»: человек только что увидел профиль и
// теперь видит, ради чего регистрироваться.
function renderGuestResult(prof) {
  state.profile = prof;
  state.guestProfile = prof;
  const box = $("#view-profile");
  if (box) {
    box.innerHTML = "";
    const body = document.createElement("div");
    body.id = "guestResultBody";
    box.append(body);
    renderProfile(prof, body, true);
    const locks = document.createElement("div");
    locks.className = "card";
    locks.innerHTML = guestLocksHtml();
    box.append(locks);
  }
}

// ------------------------------------------------------------ вход

// Регистрация и вход отличаются только адресом и лишним полем имени,
// поэтому форма одна, а режим хранится в этом флаге.
let authMode = "login";

// Вход и регистрация открываются не окном поверх, а в той же левой колонке:
// форма анкеты прячется, карточка входа встаёт на её место. Закрывать
// нечего — «← к анкете» возвращает форму на место.
function showAuth(reason) {
  const gate = $("#authGate");
  if (!gate) return;
  gate.classList.remove("hidden");
  gate.hidden = false;
  const formPane = $("#formPane");
  if (formPane) formPane.hidden = true;
  if (reason) {
    $("#authError").textContent = reason;
    $("#authError").hidden = false;
  }
  setTimeout(() => $("#authEmail").focus(), 50);
}

function hideAuth() {
  const gate = $("#authGate");
  if (gate) { gate.classList.add("hidden"); gate.hidden = true; }
  const formPane = $("#formPane");
  if (formPane) formPane.hidden = false;
}

function setAuthMode(mode, fromProfile) {
  authMode = mode;
  const reg = mode === "register";
  const reset = mode === "reset";
  $("#authTitle").textContent = reset ? "Новый пароль"
    : reg ? "Создание аккаунта" : "Вход";
  $("#authHint").textContent = reset
    ? "Задайте новый пароль — он заменит старый."
    : reg
      ? "Анкеты видны только вам. Школьникам до 18 лет — бесплатно. " +
        "Данные хранятся с вашего согласия (до 14 лет — согласие родителя)."
      : "Анкеты видны только вам.";
  // Поле имени скрыто, когда регистрация идёт после анкеты (имя уже введено).
  // При обычной регистрации имя нужно.
  $("#authNameRow").hidden = !reg || !!fromProfile;
  // Дата рождения нужна только при создании аккаунта. Если её уже ввели в
  // анкете, подставляем — человек видит ту же дату, что зафиксируется.
  const birthRow = $("#authBirthRow");
  if (birthRow) birthRow.hidden = !reg;
  const authBirth = $("#authBirth");
  if (authBirth) {
    if (reg && !authBirth.value) {
      const fromForm = $("#birthDate");
      if (fromForm && fromForm.value) authBirth.value = fromForm.value;
      if (fromForm && fromForm.max) authBirth.max = fromForm.max;
    }
    if (!reg) authBirth.value = "";
  }
  // При сбросе почта уже известна из ссылки — поле не нужно и не обязательно.
  const emailRow = $("#authEmailRow");
  if (emailRow) emailRow.hidden = reset;
  $("#authEmail").required = !reset;
  const rows = $("#consentRows");
  if (rows) rows.hidden = !reg;
  // При сбросе вместо текущего пароля показываем поле нового.
  const passRow = $("#authPassword").closest("label");
  if (passRow) passRow.hidden = reset;
  const newRow = $("#authNewRow");
  if (newRow) newRow.hidden = !reset;
  // Повтор пароля показываем только при создании аккаунта: при входе
  // и при сбросе второй поля нет — там человек либо входит, либо
  // задаёт новый пароль по ссылке из письма.
  const confirmRow = $("#authConfirmRow");
  if (confirmRow) confirmRow.hidden = !reg;
  const confirmInput = $("#authConfirm");
  if (confirmInput) confirmInput.value = "";
  // Пароль всегда снова скрыт при смене режима: показанный при регистрации
  // пароль не должен оставаться видимым на форме входа.
  for (const id of ["authPassword", "authNew", "authConfirm"]) {
    const inp = document.getElementById(id);
    if (!inp) continue;
    inp.type = "password";
    const eye = document.querySelector(`.pwToggle[data-pw="${id}"]`);
    if (eye) {
      eye.textContent = "👁";
      eye.title = "Показать пароль";
      eye.setAttribute("aria-label", "Показать пароль");
    }
  }
  const note = $("#authResetNote");
  if (note) note.hidden = !reset;
  const forgot = $("#authForgot");
  if (forgot) forgot.hidden = reset || reg;
  $("#authPassword").autocomplete = reg ? "new-password" : "current-password";
  $("#authSubmit").textContent = reset ? "Сохранить пароль"
    : reg ? "Создать аккаунт" : "Войти";
  $("#authSwitch").textContent = reg ? "У меня уже есть аккаунт" : "Создать аккаунт";
  $("#authSwitch").hidden = reset;
  $("#authError").hidden = true;
  $("#authError").classList.remove("ok");
  paintParentBlock();
}

// Полных лет по дате из анкеты. null — если дата пустая или кривая:
// тогда возраст неизвестен и «ребёнком» человек не считается.
function ageFromDate(value) {
  if (!value || value.length < 10) return null;
  const born = new Date(value + "T00:00:00");
  if (isNaN(born.getTime())) return null;
  const now = new Date();
  let years = now.getFullYear() - born.getFullYear();
  const m = now.getMonth() - born.getMonth();
  if (m < 0 || (m === 0 && now.getDate() < born.getDate())) years -= 1;
  return years >= 0 && years < 130 ? years : null;
}

function yearsWord(n) {
  const ten = n % 100;
  if (ten >= 11 && ten <= 14) return "лет";
  const one = n % 10;
  if (one === 1) return "год";
  if (one >= 2 && one <= 4) return "года";
  return "лет";
}

// Те же границы, что на сервере (accounts.check_birth_date). Браузер
// подсказывает до отправки, сервер решает окончательно: атрибут max у поля
// type=date — только подсказка, значение можно вписать руками.
const MIN_AGE = 6;
const MAX_AGE = 110;
// С 14 лет согласие на обработку данных человек даёт сам (ч. 6 ст. 9
// 152-ФЗ); подтверждение родителя нужно только младше 14. Та же граница —
// в PARENT_CONSENT_AGE на сервере.
const PARENT_CONSENT_AGE = 14;

function birthError(value) {
  const raw = (value || "").trim();
  if (!raw) return "нужна дата рождения";
  if (raw.length !== 10) return "дата рождения указана неправильно";
  const born = new Date(raw + "T00:00:00");
  if (isNaN(born.getTime())) return "дата рождения указана неправильно";
  const now = new Date();
  if (born > now) return "дата рождения не может быть в будущем";
  const age = ageFromDate(raw);
  if (age === null) return "проверьте год рождения";
  if (age < MIN_AGE) {
    return `сервис рассчитан на школьников от ${MIN_AGE} лет — по этой дате получается ${age}`;
  }
  if (age > MAX_AGE) return "проверьте год рождения — он выглядит ошибочным";
  return "";
}

// Показывать ли блок «подтверждение родителя». Решает дата рождения, а не
// галочка: раньше ребёнок сам ставил «мне нет 14», и это ничего не значило.
// Блок нужен только младше 14: с 14 лет согласие человек даёт сам
// (ч. 6 ст. 9 152-ФЗ), и спрашивать родителя не у кого и незачем.
// Дата рождения, с которой сейчас работает регистрация: поле в карточке
// входа (если оно заполнено) или поле анкеты. Так один и тот же возраст
// считается и для блока родителя, и для запроса на сервер.
function birthValue() {
  const a = $("#authBirth");
  if (a && a.value) return a.value;
  const b = $("#birthDate");
  return (b && b.value) || "";
}

function paintParentBlock() {
  const block = $("#parentBlock");
  if (!block) return;
  const reg = authMode === "register";
  const age = ageFromDate(birthValue());
  const needsParent = reg && age !== null && age < PARENT_CONSENT_AGE;
  block.hidden = !needsParent;
  // Галочки «я родитель» больше нет: согласие подтверждает код с почты
  // родителя, а не отметка ребёнка, — сбрасывать нечего.
  if (!needsParent) return;
  const why = $("#parentWhy");
  if (why) why.textContent =
    `Вам ${age} ${yearsWord(age)} — до 14 лет согласие на обработку данных ` +
    "даёт родитель или законный представитель. На вашу почту и на почту " +
    "родителя придут по 4 цифры: введите оба кода в профиле — свой " +
    "подтверждает почту, код родителя подтверждает согласие; а школьный " +
    "тариф бесплатный и уже открыт — ждать кода, чтобы начать, не нужно.";
}

// Плашки «Тариф активен» над профилем нет по решению владельца: она
// дублировала то, что и так видно — статус тарифа живёт в шапке
// (#planBadge, renderAccount), а после оплаты об этом говорит уведомление.
// Полоска над профилем занимала место и повторяла очевидное.

// Форма данных рождения у зарегистрированного с сохранённой анкетой не
// нужна: данные уже под именем в профиле, а всю левую колонку прячет
// .slim (paintSlim). Блок кодов вынесен из сайдбара в контент — раньше
// здесь был класс .codesOnly, который скрывал форму, когда в колонке
// оставались только коды. Теперь коды не в сайдбаре, и форма скрывается
// вместе со всей колонкой через .slim. Функция оставлена для совместимости
// (вызывается из renderAccount), но коды больше не влияет на её решение.
function paintFormPane() {
  paintSlim();
}

// Нужна ли левая колонка? «Данные рождения», ввод кода, выбор тарифа и
// новая анкета живут в сайдбаре. Зарегистрированному с сохранённой
// анкетой она не нужна: данные уже под именем в профиле, а колонка
// занимает ширину и ломает вертикаль прототипа. Колонка возвращается,
// когда в ней есть что показывать: анкета ещё не создана (форму видно
// и без неё не где создать), ждут кода, выбирают тариф или добавляют
// человека.
// Ранняя раскладка из early.js больше не нужна: данные пришли, .slim
// (или его отсутствие) решает paintSlim ниже. Снимаем класс и стиль,
// иначе early-slim вечно держал бы одноколоночную раскладку и ломал
// состояния, где сайдбар нужен (новая анкета, код родителя, тарифы).
function dropEarlyLayout() {
  const root = document.documentElement;
  if (!root.classList.contains("early-slim")) return;
  root.classList.remove("early-slim");
  const st = document.getElementById("earlySlimStyle");
  if (st) st.remove();
}

function paintSlim() {
  const layout = $(".layout");
  if (!layout) return;
  // Анкеты ещё не загружены (renderAccount зовётся до первого запроса):
  // решать про колонку нечем — hasProfile пока пуст, и сайдбар показывался
  // бы, а после ответа сервера снова прятался. Это и есть схлопывание при
  // F5: окно «Данные рождения» мелькает и исчезает. До загрузки анкет
  // ранняя раскладка держится как есть.
  if (!Array.isArray(state.profiles)) return;
  dropEarlyLayout();
  const plans = $("#plansModal");
  // Блок кодов (#parentNote) вынесен из сайдбара в контент — раньше он здесь
  // учитывался, и когда ждали код, сайдбар с формой «Данные рождения»
  // возвращался на экран. Теперь колонка скрывается всегда, когда есть
  // анкета; коды живут в контенте и видны независимо от сайдбара.
  const busy = !!(state.newProfile)
    || !!(plans && !plans.classList.contains("hidden"));
  const hasProfile = !!(state.profiles && state.profiles.length);
  // Колонка убирается, как только есть сохранённая анкета: после регистрации
  // форма «Данные рождения» уже не нужна (решение владельца). Гость публичного
  // сайта сохранённых анкет не имеет — форма ему остаётся. Кнопка «Новая
  // анкета» (state.newProfile) возвращает колонку через busy.
  const slim = hasProfile && !busy;
  layout.classList.toggle("slim", slim);
  // Флаг для ранней раскладки (early.js): «в прошлый раз человек открыл
  // страницу в slim-раскладке». По нему F5 применяет одну колонку до
  // ответа сервера — без прыжка «две колонки → одна». Гость сохранённых
  // анкет не имеет — slim у него false, флаг его не касается.
  try {
    if (slim) localStorage.setItem("careerlab.slim", "1");
    else localStorage.removeItem("careerlab.slim");
  } catch (_) {}
}

// Кнопка «Скрыть» убрана вместе со свёрткой: у зарегистрированного с
// анкетой форму прячет вся левая колонка (.slim), а там, где колонка
// нужна (новая анкета, коды), прятать форму нечего.

function renderAccount() {
  const box = $("#account");
  if (!box) return;
  const show = auth.multiuser && auth.user;
  box.hidden = !show;
  // Право владельца нужно ниже: вкладка «Семья» и кнопки консоли («Пульс»,
  // ссылка на консоль) показываются только ему. Право берётся с сервера
  // (auth.owner), а не из localStorage: иначе «доступ» включился бы одной
  // строкой в консоли браузера.
  const owner = auth.owner || (show && (auth.user.role || "user") === "owner");

  // Ранняя раскладка для F5: гость живёт в одну колонку без сайдбара.
  // Флаг говорит early.js применить это до ответа сервера — иначе при
  // обновлении страницы мелькает сайдбар «Данные рождения» и вся раскладка
  // схлопывается в одну колонку. Зарегистрированному флаг не нужен: его
  // раскладку решает paintSlim (careerlab.slim).
  try {
    if (auth.guest) localStorage.setItem("careerlab.guest", "1");
    else localStorage.removeItem("careerlab.guest");
  } catch (_) {}

  // «У меня есть аккаунт» нужна только гостю: зарегистрированному она
  // не нужна и не должна висеть под формой.
  const guestLogin = $("#guestLogin");
  if (guestLogin && !auth.guest) guestLogin.hidden = true;

  // Класс гостевого порядка колонок снимает только гость (renderGuest его
  // ставит). Зарегистрированному он не нужен: форма возвращается на своё
  // место — на телефоне она сверху, под ней результат.
  const layout = $(".layout");
  if (layout && !auth.guest) layout.classList.remove("guestMode");

  // Форма с данными рождения у зарегистрированного свёрнута в полоску:
  // данные уже введены и сохранены, форма нужна лишь чтобы добавить ещё
  // одного человека или исправить ошибку. paintFormPane решает, сворачивать
  // ли; вызывается и здесь, и из boot() — после загрузки анкет.
  paintFormPane();

  // Переключателя «Полный доступ» больше нет: набор тестов подбирает
  // сервер по возрасту, а прохождение живёт во вкладке «Портрет».

  // Дата рождения аккаунта задаётся один раз. Для семейного тарифа у каждого
  // человека своя дата, поэтому там поле остаётся редактируемым.
  const birth = (auth.user && auth.user.birth_date) || "";
  const locked = !!(birth && auth.user && auth.user.plan !== "family");
  const dateInput = $("#birthDate");
  if (dateInput) {
    dateInput.readOnly = locked;
    dateInput.title = locked
      ? "Дата рождения аккаунта не меняется"
      : "";
    // Дата аккаунта показывается в форме, даже когда анкета ещё не
    // сохранена: поле только для чтения, а пустым оно быть не должно —
    // иначе сервер не получит дату и откажет в создании анкеты.
    if (locked && !dateInput.value && birth) dateInput.value = birth;
  }
  const lockedNote = $("#birthLocked");
  if (lockedNote) lockedNote.hidden = !locked;

  // Подтверждение двумя кодами (ребёнок <14): пока хотя бы один код не введён,
  // показываем блок ввода. Аккаунт при этом работает — школьный тариф
  // бесплатный, и ждать подтверждения, чтобы начать, незачем.
  const parentNote = $("#parentNote");
  if (parentNote) {
    const p = auth.parent || {};
    const e = auth.email_confirm || {};
    // Два случая, когда нужен ввод кода:
    //   * младше 14 — два кода (своя почта и согласие родителя);
    //   * 14 и старше — один код на свою почту, согласие родителя не нужно.
    const parentFlow = show && p.needed && !p.confirmed;
    // Коды могли истечь (24 часа): блок про родителя остаётся видимым, ведь
    // адрес всё ещё можно исправить и получить код заново, а поля ввода и
    // кнопка «Подтвердить» без живых кодов не нужны.
    const codeFlow = parentFlow && (p.child_pending || p.parent_pending);
    const emailCode = show && e.needed && !e.confirmed;
    parentNote.hidden = !(parentFlow || emailCode);
    const txt = $("#parentNoteText");
    if (txt) {
      txt.textContent = codeFlow
        ? "Введите два кода из писем — каждый подтверждает свою часть. "
          + "Коды приходят раздельно: вам и родителю."
        : parentFlow
          ? "Согласие родителя ещё не подтверждено. Если в адресе родителя "
            + "опечатка — исправьте его ниже, и код придёт заново."
          : "Введите код из письма на вашу почту — он подтверждает, что "
            + "почта ваша. Пока код не введён, оплата недоступна.";
    }
    // Поля показываем только для тех кодов, что ещё ждут ввода: уже
    // подтверждённую половину вводить не нужно.
    const childLabel = $("#childCodeLabel");
    const parentLabel = $("#parentCodeLabel");
    // Код родителя показываем только в потоке младше 14: с 14 лет
    // родительского кода нет вовсе.
    if (childLabel) childLabel.hidden = !(p.child_pending || emailCode);
    if (parentLabel) parentLabel.hidden = !p.parent_pending;
    // Подтверждать нечего, если ни одного кода не ждёт ввода.
    const codeSubmit = $("#parentCodeSubmit");
    if (codeSubmit) codeSubmit.hidden = !(codeFlow || emailCode);
    // Смена почты родителя: только до подтверждения согласия. После него
    // адрес уже не важен, и менять его незачем.
    const emailBox = $("#parentEmailBox");
    if (emailBox) emailBox.hidden = !parentFlow;
  }
  // Видимость кода известна — колонка может стать нужной или пустой.
  // paintFormPane вызывается после paintSlim: на момент его первого вызова
  // (строка выше) #parentNote ещё скрыт, и codesOnly не ставился — форма
  // «Данные рождения» мелькала рядом с блоком кодов. Сейчас порядок обратный.
  paintSlim();
  paintFormPane();


  // «Семья» — только семейный тариф. Владельцу и локальному режиму тоже
  // показываем: иначе нечем проверить, как это выглядит у покупателя.
  // Ребёнку вкладка не нужна: приглашение он видит плашкой у себя в
  // профиле и принимает одной кнопкой (web/app.js: renderFamilyInviteBar).
  const familyTab = $('.tab[data-view="people"]');
  if (familyTab) {
    const family = show && auth.user.plan === "family";
    familyTab.hidden = !(family || owner || !auth.multiuser);
    // Если вкладка открыта по старой закладке у того, кому она не положена,
    // уводим на «Профиль», а не оставляем пустой экран. Снимаем и ранний
    // показ: early.js ставит класс early-people до ответа сервера, поэтому
    // проверяем его — иначе у устаревшей закладки «Семья» осталась бы пустой.
    const peopleShown = familyTab.classList.contains("on")
      || document.documentElement.classList.contains("early-people");
    if (familyTab.hidden && peopleShown && typeof switchView === "function") {
      switchView("profile");
    }
  }

  // Плашка тарифа в шапке: видно на любой вкладке, какой тариф и до какой
  // даты. Раньше статус был спрятан в подсказке у почты — человек после
  // оплаты не находил подтверждения, что доступ открыт.
  const badge = $("#planBadge");
  if (badge) {
    const plan = (show && auth.user && auth.user.plan) || "";
    const ok = !!(auth.access && auth.access.ok);
    const until = ((auth.user && auth.user.plan_until) || "").slice(0, 10);
    const pname = (auth.limits && auth.limits.name) || plan;
    if (plan && ok) {
      badge.hidden = false;
      badge.classList.toggle("ok", plan !== "school");
      badge.textContent = pname + (plan === "school"
        ? " · бесплатно до 18 лет"
        : until ? " · до " + until.split("-").reverse().join(".")
                : " · бесплатно");
      badge.title = "Тариф «" + pname + "»"
        + (plan === "school" ? ", бесплатно до 18 лет"
          : until ? ", оплачен до " + until : "");
    } else {
      badge.hidden = true;
      badge.textContent = "";
    }
  }

  // Вкладки открываются после регистрации (школьникам бесплатно) или оплаты
  // (взрослым). Гость видит только «Профиль» и «Космос» — остальные скрыты
  // paintGuestTabs. Здесь снимаем скрытие, если доступ открыт.
  if (show && auth.access && auth.access.ok) {
    for (const name of ["portrait", "professions", "matrix"]) {
      const tab = $(`.tab[data-view="${name}"]`);
      if (tab) tab.hidden = false;
    }
  }

  if (!show) return;
  const planName = (auth.limits && auth.limits.name) || auth.user.plan || "";
  $("#accountEmail").textContent = auth.user.email;
  $("#accountEmail").title = planName
    ? `Тариф: ${planName}` : "";
  const admin = $("#adminLink");
  if (admin) admin.hidden = !owner;
  const pulse = $("#liveBtn");
  if (pulse) pulse.hidden = !owner;
  if (owner) startLive();

  // Доплата adult → family показывается на вкладке «Тарифы» (paintPlansView):
  // у семейного тарифа видно сумму доплаты и кнопку «Доплатить N ₽».
}

// ------------------------------------------------------- панель владельца
//
// Владельцу нужно одновременно смотреть, как выглядит сайт для человека,
// и видеть, что на нём происходит. Отдельная страница консоли для этого
// не годится: переключение туда-сюда сбивает. Поэтому панель живёт поверх
// любого экрана и опрашивает сервер, пока открыта. Закрытая — не опрашивает
// вовсе, чтобы не создавать нагрузку, которую сама консоль и показывает.

let liveTimer = null;

function startLive() {
  const btn = $("#liveBtn");
  if (!btn || btn.dataset.bound === "1") return;
  btn.dataset.bound = "1";
  btn.onclick = () => {
    const panel = $("#livePanel");
    if (panel.classList.contains("hidden")) {
      panel.classList.remove("hidden");
      refreshLive();
      liveTimer = setInterval(refreshLive, 10000);
    } else {
      panel.classList.add("hidden");
      clearInterval(liveTimer);
      liveTimer = null;
    }
  };
  const close = $("#liveClose");
  if (close) close.onclick = () => $("#liveBtn").click();
}

const liveCell = (label, value, cls) =>
  `<div class="liveCell${cls ? " " + cls : ""}"><b>${esc(value)}</b><span>${esc(label)}</span></div>`;

async function refreshLive() {
  let d;
  try { d = await api.get("/api/admin/live"); }
  catch (e) {
    const box = $("#liveBody");
    if (box) box.innerHTML = '<p class="liveVerdict">Нет доступа к цифрам: '
      + esc(e.message) + "</p>";
    return;
  }
  const t = d.today || {};
  $("#liveAt").textContent = "обновлено в " + (d.at || "");
  $("#liveToday").innerHTML = [
    liveCell("зашли сегодня", t.visits ?? 0),
    liveCell("человек", t.people ?? 0),
    liveCell("открыли вкладку", t.tabs ?? 0),
    liveCell("прошли тест", t.tests ?? 0),
    liveCell("регистраций", t.signups ?? 0),
    liveCell("аккаунтов всего", d.users ?? 0),
  ].join("");
  const mem = d.mem_used_pct;
  const disk = d.disk_used_pct;
  $("#liveServer").innerHTML = [
    liveCell("запросов/мин", d.rps ?? 0),
    liveCell("пик запросов/мин", d.rps_peak ?? 0),
    liveCell("память", mem == null ? "—" : mem + " %",
             mem > 88 ? "bad" : mem > 70 ? "warn" : ""),
    liveCell("диск занят", disk == null ? "—" : disk + " %",
             disk > 90 ? "bad" : disk > 75 ? "warn" : ""),
    liveCell("свободно на диске", d.disk_free_human || "—"),
    liveCell("загрузка 1 мин", d.load1 == null ? "—" : d.load1),
    liveCell("анкет", d.profiles ?? 0),
    liveCell("сессий", d.sessions ?? 0),
    liveCell("база", d.db_human || "—"),
    liveCell("работает без перезапуска", d.uptime_human || "—"),
    liveCell("тариф", d.plan || "—"),
    liveCell("оплата до", d.plan_until || "—",
             (d.days_left ?? 99) < 5 ? "warn" : ""),
    liveCell("осталось дней", d.days_left ?? "—",
             (d.days_left ?? 99) < 5 ? "warn" : ""),
  ].join("");
  const v = d.verdict || {};
  const level = v.level || "ok";
  const parts = [];
  if (v.title) parts.push(v.title);
  if ((v.reasons || []).length) parts.push(v.reasons.join(" · "));
  else if ((v.attn || []).length && level === "ok") parts.push(v.attn[0]);
  $("#liveVerdict").textContent = parts.join(" — ");
  $("#liveVerdict").className = "liveVerdict " + level;
}

// Переспросить сервер о состоянии аккаунта: код подтверждения меняет
// подтверждение почты, а с ним — доступ и тариф. Экран блокировки по этому
// ответу решает, показывать ли его дальше.
async function refreshAuth() {
  try {
    const me = await api.get("/api/auth/me");
    auth.user = me.user || auth.user;
    auth.access = me.access || auth.access;
    auth.email_confirm = me.email_confirm || auth.email_confirm;
    auth.parent = me.parent || auth.parent;
    auth.limits = me.limits || auth.limits;
    auth.family = me.family || auth.family;
    auth.owner = !!me.owner;
  } catch (_) { /* не критично: обновим экран по старому состоянию */ }
}

// ------------------------------------------------------- клетки кода
// Четыре отдельные клетки вместо одного поля на 4 символа: цифра вводится
// в свою клетку, фокус сам идёт дальше, Backspace возвращает назад,
// вставка «1234» целиком раскладывает все четыре.
function bindCodeBoxes(box) {
  if (!box || box.dataset.bound === "1") return;
  box.dataset.bound = "1";
  const cells = Array.from(box.querySelectorAll(".codeDigit"));
  const put = (from, digits) => {
    for (let k = 0; k < digits.length && from + k < cells.length; k++) {
      cells[from + k].value = digits[k];
    }
    const next = Math.min(from + digits.length, cells.length - 1);
    if (cells[next]) cells[next].focus();
  };
  cells.forEach((cell, i) => {
    cell.addEventListener("input", () => {
      // Только цифры: букву или знак клетка не принимает. Несколько цифр
      // разом (вставка из буфера) раскладываем по соседним клеткам.
      const digits = cell.value.replace(/\D/g, "");
      if (digits.length > 1) { put(i, digits); return; }
      cell.value = digits;
      if (digits && i < cells.length - 1) cells[i + 1].focus();
    });
    cell.addEventListener("keydown", (ev) => {
      if (ev.key === "Backspace" && !cell.value && i > 0) {
        cells[i - 1].value = "";
        cells[i - 1].focus();
        ev.preventDefault();
      } else if (ev.key === "ArrowLeft" && i > 0) {
        cells[i - 1].focus();
        ev.preventDefault();
      } else if (ev.key === "ArrowRight" && i < cells.length - 1) {
        cells[i + 1].focus();
        ev.preventDefault();
      } else if (ev.key === "Enter") {
        const sub = $("#parentCodeSubmit");
        if (sub) sub.click();
      }
    });
    cell.addEventListener("focus", () => cell.select());
    cell.addEventListener("paste", (ev) => {
      const text = (ev.clipboardData || window.clipboardData).getData("text") || "";
      const digits = text.replace(/\D/g, "").slice(0, cells.length - i);
      if (!digits) return;
      ev.preventDefault();
      put(i, digits);
    });
  });
}

// Собранное значение из клеток: «1234» или пустая строка.
function codeValue(boxId) {
  const box = $(boxId);
  if (!box) return "";
  return Array.from(box.querySelectorAll(".codeDigit"))
    .map((c) => c.value).join("");
}

if ($("#authForm")) {
  bindCodeBoxes($("#childCode"));
  bindCodeBoxes($("#parentCode"));
  setAuthMode("login");
  $("#authSwitch").onclick = () => setAuthMode(authMode === "login" ? "register" : "login");

  // Крестик и Escape закрывают окно: оно открывается поверх анкеты, и
  // человек должен иметь возможность вернуться к ней, ничего не заполняя.
  const closeBtn = $("#authClose");
  if (closeBtn) closeBtn.onclick = () => hideAuth();
  document.addEventListener("keydown", (e) => {
    const gate = $("#authGate");
    if (e.key === "Escape" && gate && !gate.classList.contains("hidden")) {
      hideAuth();
    }
  });

  // Дата рождения меняется — сразу видно, понадобится ли родитель.
  // Слушаем оба поля: анкету и поле в карточке регистрации.
  for (const id of ["#birthDate", "#authBirth"]) {
    const birthEl = $(id);
    if (!birthEl) continue;
    birthEl.addEventListener("change", () => {
      if (authMode === "register") paintParentBlock();
    });
  }

  // Кнопки на картинках-примерах: вернуть человека к анкете.
  for (const id of ["#teaserPortraitGo", "#teaserProfGo"]) {
    const b = $(id);
    if (b) b.onclick = () => {
      switchView("profile");
      const name = $('#form input[name="name"]');
      if (name) name.focus();
    };
  }

  $("#authForm").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const btn = $("#authSubmit");
    const err = $("#authError");
    err.hidden = true;
    err.classList.remove("ok");
    // Длину пароля проверяем сами, а не через minlength у поля: браузерная
    // подсказка выглядит чужеродно и не красным, а сообщение должно
    // вставать в ту же строку, куда встают все остальные ошибки формы.
    const pass = $("#authPassword").value;
    if (authMode !== "reset" && pass && pass.length < 8) {
      err.textContent = "пароль короче 8 символов";
      err.hidden = false;
      $("#authPassword").focus();
      return;
    }
    // При создании аккаунта сверяем пароль с повтором: опечатку видно
    // сразу, а не после первого неудачного входа. Серверу повтор не нужен —
    // это защита от ошибки человека, а не от подделки.
    if (authMode === "register" && $("#authConfirm").value !== pass) {
      err.textContent = "пароли не совпадают";
      err.hidden = false;
      $("#authConfirm").focus();
      return;
    }
    btn.disabled = true;
    try {
      // Сброс пароля по ссылке из письма: почта не нужна, нужен только
      // новый пароль и токен из адреса страницы.
      if (authMode === "reset") {
        const token = new URLSearchParams(location.search).get("reset") || "";
        await api.post("/api/auth/reset",
                       { token, password: $("#authNew").value });
        history.replaceState(null, "", location.pathname);
        setAuthMode("login");
        err.textContent = "Пароль изменён. Войдите с новым паролем.";
        err.classList.add("ok");
        err.hidden = false;
        return;
      }
      const body = {
        email: $("#authEmail").value.trim(),
        password: $("#authPassword").value,
      };
      if (authMode === "register") {
        body.name = $("#authName").value.trim();
        // Согласие на обработку данных — не формальность: без него сервер
        // не имеет права строить профиль. Рассылка необязательна, поэтому
        // проверяется отдельно и по умолчанию выключена.
        if (!$("#consentData").checked) {
          throw new Error("Поставьте галочку согласия на обработку данных — без неё сервис не может работать.");
        }
        // Согласие уходит на сервер: галочку в браузере подделать проще,
        // чем запрос, поэтому без него регистрация не создаётся.
        body.consent_data = 1;
        body.consent_news = $("#consentNews").checked ? 1 : 0;
        // Дата рождения берётся из поля карточки регистрации (оно уже
        // заполнено из анкеты, если её вводили). Она задаётся один раз и
        // больше не меняется. Без неё нельзя ни подобрать тесты, ни понять,
        // школьник это или взрослый.
        const birth = birthValue();
        if (!birth) {
          throw new Error("Укажите дату рождения: по ней подбираются тесты и определяется тариф.");
        }
        const badBirth = birthError(birth);
        if (badBirth) throw new Error(badBirth);
        // Ту же дату показываем в анкете: после регистрации форма остаётся
        // на экране и поле даты в ней должно быть заполнено.
        const dateInput = $("#birthDate");
        if (dateInput) dateInput.value = birth;
        body.birth_date = birth;
        // Младше 14 — согласие даёт законный представитель; 14 и старше
        // человек согласен сам (ч. 6 ст. 9 152-ФЗ). Возраст считает и
        // браузер (чтобы показать блок), и сервер (чтобы его нельзя было
        // обойти, убрав блок из разметки).
        const age = ageFromDate(birth);
        if (age !== null && age < PARENT_CONSENT_AGE) {
          const pEmail = ($("#parentEmail").value || "").trim();
          if (!pEmail) {
            throw new Error("Укажите почту родителя: без неё аккаунт ребёнка не создать.");
          }
          // Галочки «я родитель» больше нет: отметка ребёнка ничего не
          // доказывает. Согласие подтверждает сам родитель — на его почту
          // приходит 4-значный код, и ребёнок вводит его в своём аккаунте
          // (/api/auth/parent/code). Поэтому consent_parent не отправляем.
          body.parent_email = pEmail;
        }
      }
      const r = await api.post(`/api/auth/${authMode}`, body);
      // Гость уже заполнил анкету и подтвердил данные: сохраняем её в
      // созданный аккаунт, чтобы ничего не набирать заново.
      // Исключение — дети младше 14: до подтверждения родителем сервер
      // не сохраняет их данные, и это правильно, а не сбой.
      let waitingCodes = false;
      if (authMode === "register" && state.pendingBody) {
        if (r.parent && r.parent.needed && !r.parent.confirmed) {
          // Ребёнок младше 14: анкета сохранится после ввода обоих кодов.
          // Кладём её в localStorage, чтобы не потерять при перезагрузке,
          // и остаёмся на странице: перезагрузка стёрла бы заполненную
          // форму и результат, пока ребёнок ждёт коды.
          localStorage.setItem("careerlab.pendingProfile",
                               JSON.stringify(state.pendingBody));
          waitingCodes = true;
          notify("Аккаунт создан. На вашу почту и на почту родителя пришли "
                 + "коды — введите оба в профиле, чтобы сохранить анкету.", true);
        } else {
          // 14 и старше. Пробуем сохранить сразу: владельцу и тому, у кого
          // почта уже подтверждена, сервер анкету примет. Остальным он
          // отказывает до ввода кода — тогда анкета остаётся в localStorage
          // и сохранится сразу после кода на экране блокировки. Раньше она
          // просто терялась, и человек видел пустую форму.
          try {
            const prof = await api.post("/api/profiles", state.pendingBody);
            state.profileId = prof.id;
            localStorage.setItem("careerlab.profile", prof.id);
          } catch (e) {
            if (e.blocked || e.reason === "email") {
              localStorage.setItem("careerlab.pendingProfile",
                                   JSON.stringify(state.pendingBody));
            } else {
              // Аккаунт есть, анкета не сохранилась — скажем прямо,
              // а не делаем вид, что всё прошло гладко.
              notify("Аккаунт создан, но анкета не сохранилась: " + e.message, true);
            }
          }
        }
        state.pendingBody = null;
        localStorage.removeItem("careerlab.pendingPlan");
      }
      // Ребёнок ждёт коды: страницу не перезагружаем. Аккаунт уже создан,
      // форма и результат остаются на экране, а в профиле появляется блок
      // ввода кодов. Перезагрузка здесь и теряла введённые данные.
      if (waitingCodes) {
        auth.user = r.user;
        auth.parent = r.parent;
        auth.guest = false;
        hideAuth();
        const oldBtn = $("#guestRegisterInline");
        if (oldBtn) oldBtn.remove();
        // Кнопка «Сохранить профиль» не нужна: анкета сохранится сама,
        // как только ребёнок введёт коды (сервер берёт её из localStorage).
        // Кнопку прячем насовсем — она нужна только до регистрации или
        // когда человек меняет форму (см. updateProfileSubmit в app.js).
        const submitBtn = $("#profileSubmit");
        if (submitBtn) submitBtn.hidden = true;
        renderAccount();
        paintGuestTabs();
        $("#saved").textContent = "данные сохранятся после ввода кодов";
        return;
      }
      // После регистрации все остаются на главной и перезагружают её:
      // экран блокировки сам покажет, что нужно сделать. 14+ — ввести код
      // с почты, 18+ — после кода выбрать тариф. Отдельного редиректа на
      // /prices больше нет: на той странице поля кода нет, и взрослый
      // застрял бы без возможности подтвердить почту.
      location.reload();
    } catch (e) {
      err.textContent = e.message;
      err.hidden = false;
    } finally {
      btn.disabled = false;
    }
  });

  $("#logoutBtn").onclick = async () => {
    try { await api.post("/api/auth/logout", {}); } catch (_) { /* уже вышли */ }
    localStorage.removeItem("careerlab.profile");
    // Флаг ранней раскладки тоже снимаем: после выхода человек — гость,
    // сайдбар ему нужен, и early-slim спрятал бы его до ответа сервера.
    localStorage.removeItem("careerlab.slim");
    // Забытая вкладка не нужна: после выхода человек — гость и должен
    // вернуться на исходный экран («Профиль» с окном логотипа), а не
    // остаться на последней вкладке. Иначе restoreView открыл бы, например,
    // «Тесты», где сайдбар с формой скрыт и кнопка входа недоступна.
    localStorage.removeItem("careerlab.view");
    location.reload();
  };

  // Тарифы: блок под анкетой в левой колонке. Открывается сам, когда
  // доступ закрыт; сворачивается кнопкой «Свернуть», «Отмена» и
  // Escape. Escape обрабатывается локально, чтобы не закрывать соседние
  // окна по ошибке. Кнопку «Тарифы» в шапке убрали — тарифы на вкладке.
  const plansClose = $("#plansClose");
  if (plansClose) plansClose.onclick = closePlans;
  const plansCancel = $("#plansCancel");
  if (plansCancel) plansCancel.onclick = closePlans;
  const plansPay = $("#plansPay");
  if (plansPay) plansPay.onclick = () => payChosenPlan();
  // Вкладка «Тарифы»: описание тарифов и оплата оттуда же.
  const plansViewPay = $("#plansViewPay");
  if (plansViewPay) plansViewPay.onclick = () => payPlansView();
  const plansModal = $("#plansModal");
  if (plansModal) {
    document.addEventListener("keydown", (ev) => {
      if (ev.key === "Escape" && !plansModal.classList.contains("hidden")) {
        ev.stopPropagation();
        closePlans();
      }
    }, true);
  }

  // Письмо родителю могло не дойти или попасть в спам. Отправить заново
  // может только владелец аккаунта — кнопка есть в его профиле.
  const resend = $("#parentResend");
  if (resend) {
    resend.onclick = async () => {
      resend.disabled = true;
      try {
        const r = await api.post("/api/auth/parent/resend", {});
        notify(r.note || "готово", !r.sent);
      } catch (e) {
        notify(e.message, true);
      } finally {
        resend.disabled = false;
      }
    };
  }

  // Смена почты родителя: опечатку в адресе можно исправить, пока согласие
  // не подтверждено. Условия (младше 14, не подтверждено) проверяет сервер —
  // кнопка лишь зовёт; после успеха блок скрывается через renderAccount.
  const emailSave = $("#parentEmailSave");
  if (emailSave) {
    emailSave.onclick = async () => {
      const input = $("#parentEmailInput");
      const msg = $("#parentEmailMsg");
      const email = ((input && input.value) || "").trim();
      const say = (text, ok) => {
        if (!msg) return;
        msg.textContent = text;
        msg.hidden = false;
        msg.classList.toggle("ok", !!ok);
      };
      if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) {
        say("Введите почту родителя вида name@example.ru", false);
        return;
      }
      emailSave.disabled = true;
      try {
        const r = await api.post("/api/auth/parent/email", { parent_email: email });
        say(r.note || "готово", true);
        auth.parent = r.parent || auth.parent;
        if (input) input.value = "";
        renderAccount();
      } catch (e) {
        say(e.message, false);
      } finally {
        emailSave.disabled = false;
      }
    };
  }

  // Ввод двух кодов (ребёнок <14): свой код подтверждает почту, код родителя
  // — согласие на обработку данных. Оба отправляются одним запросом.
  const codeSubmit = $("#parentCodeSubmit");
  if (codeSubmit) {
    const codeMsg = $("#parentCodeMsg");
    const say = (text, ok) => {
      if (!codeMsg) return;
      codeMsg.textContent = text;
      codeMsg.hidden = false;
      codeMsg.classList.toggle("ok", !!ok);
    };
    codeSubmit.onclick = async () => {
      const child = codeValue("#childCode").trim();
      const parent = codeValue("#parentCode").trim();
      const childOk = /^\d{4}$/.test(child);
      const parentOk = /^\d{4}$/.test(parent);
      // Родительского поля может не быть вовсе (14 и старше): тогда
      // просим один код, а не «оба».
      const parentLabel = $("#parentCodeLabel");
      const twoCodes = parentLabel && !parentLabel.hidden;
      if (!childOk && !parentOk) {
        say(twoCodes
            ? "Введите оба кода — по 4 цифры из каждого письма."
            : "Введите код из письма на вашу почту — 4 цифры.", false);
        return;
      }
      codeSubmit.disabled = true;
      try {
        const body = {};
        if (childOk) body.code_child = child;
        if (parentOk) body.code_parent = parent;
        const r = await api.post("/api/auth/parent/code", body);
        say(r.note || "Готово.", true);
        // Оба кода приняты: сохраняем отложенную анкету, если она была.
        const pending = localStorage.getItem("careerlab.pendingProfile");
        let prof = null;
        if (pending) {
          try {
            prof = await api.post("/api/profiles", JSON.parse(pending));
            state.profileId = prof.id;
            localStorage.setItem("careerlab.profile", prof.id);
            localStorage.removeItem("careerlab.pendingProfile");
          } catch (e) {
            notify("Коды приняты, но анкета не сохранилась: " + e.message, true);
          }
        }
        // Код меняет подтверждение почты, а вместе с ним — доступ и тариф.
        // Спрашиваем сервер заново: если карточка «доступ закрыт» ещё висит,
        // перезагружаемся, иначе человек остался бы за ней.
        await refreshAuth();
        const blockedNow = $("#blockedScreen") && !$("#blockedScreen").hidden;
        if ((auth.access && !auth.access.ok) || blockedNow) {
          // Карточка «доступ закрыт» висела (14+ вводил код почты) или
          // доступ ещё закрыт тарифом — перезагружаемся: boot() сам
          // отрисует приложение и сохранит отложенную анкету.
          location.reload();
          return;
        }
        auth.parent = r.parent || auth.parent;
        auth.email_confirm = r.email_confirm || auth.email_confirm;
        hideAuth();
        renderAccount();
        if (prof) {
          await selectProfile(prof.id);
          await loadPeople();
          $("#saved").textContent = "сохранено";
        }
        codeSubmit.disabled = false;
      } catch (e) {
        say(e.message, false);
        codeSubmit.disabled = false;
      }
    };
  }

  // Письмо с кодом подтверждения почты могло не дойти или попасть в спам.
  // Кнопка «Отправить заново» общая (см. #parentResend): маршрут
  // /api/auth/parent/resend сам решает, слать код родителя или код почты.

  // «Забыли пароль?» — просим ссылку на указанную почту. Если почта не
  // зарегистрирована, сервер ответит всё равно «отправили»: иначе форму
  // можно использовать, чтобы узнать, кто есть в базе.
  const forgot = $("#authForgot");
  if (forgot) {
    forgot.onclick = async () => {
      const err = $("#authError");
      err.classList.remove("ok");
      const email = $("#authEmail").value.trim();
      if (!email) {
        err.textContent = "Введите почту и нажмите «Забыли пароль?» ещё раз.";
        err.hidden = false;
        $("#authEmail").focus();
        return;
      }
      const btn = $("#authSubmit");
      btn.disabled = true;
      try {
        const r = await api.post("/api/auth/forgot", { email });
        err.textContent = r.message || "Если такая почта есть, ссылка отправлена.";
        err.classList.add("ok");
        err.hidden = false;
      } catch (e) {
        err.textContent = e.message;
        err.hidden = false;
      } finally {
        btn.disabled = false;
      }
    };
  }
}

// ------------------------------------------------------------------ запуск

// Вкладка «Тарифы»: описание тарифов и переход к оплате. Блок в левой
// колонке (#plansModal) остаётся для быстрого выбора и экрана блокировки,
// а здесь человек читает, что входит в тариф, прежде чем платить.
let plansViewChosen = "";

async function paintPlansView() {
  const pick = $("#plansViewPick");
  const pay = $("#plansViewPay");
  const msg = $("#plansViewMsg");
  const tag = $("#plansViewStatus");
  if (!pick) return;
  let plans = [];
  try {
    const cache = await loadPlans();
    plans = (cache && cache.plans) || [];
  } catch (e) {
    pick.innerHTML = '<p class="note">Тарифы не загрузились — '
      + "обновите страницу или напишите на info@kariernayalab.ru.</p>";
    if (pay) pay.hidden = true;
    return;
  }
  // Школьный тариф показываем всем: взрослому — карточкой с пометкой
  // «только до 18 лет» (выбрать её нельзя, сервер его не выдаст), школьнику —
  // обычной выбираемой. Так видно, что до 18 лет всё бесплатно.
  const age = ageFromDate((auth.user && auth.user.birth_date) || "");
  const kid = age !== null && age < 18;
  const list = plans;
  const selectable = list.filter((p) => p.id !== "school" || kid);
  const mine = (auth.user && auth.user.plan) || "";
  // Доплата adult → family: сумма приходит с сервера (auth.upgrade.amount)
  // и видна на карточке семейного тарифа — человеку понятно, что год уже
  // оплачен взрослым и платится только разница.
  const up = auth.upgrade || null;
  const canUpgrade = !!(up && up.amount > 0 && mine === "adult");
  if (!plansViewChosen
      || !selectable.some((p) => p.id === plansViewChosen)) {
    plansViewChosen = selectable.some((p) => p.id === mine) ? mine
      : (selectable[1] && selectable[1].id)
        || (selectable[0] && selectable[0].id) || "";
  }
  if (tag) {
    const cur = list.find((p) => p.id === mine);
    tag.textContent = cur ? `ваш тариф: ${cur.name}` : "";
    tag.hidden = !cur;
  }
  pick.innerHTML = list.map((p) => {
    const off = p.id === "school" && !kid;
    return `
    <button type="button" class="planPickItem${p.id === plansViewChosen ? " on" : ""}${off ? " off" : ""}"
            data-plan="${esc(p.id)}"${off ? " disabled" : ""}>
      <span class="planPickName">${esc(p.name)}</span>
      <span class="planPickSum">${p.price} ₽ <small>за год ·
        ${p.per_month || 0} ₽ в месяц</small></span>
      <span class="planPickNote">${esc(p.note || "")}</span>
      ${off ? `<span class="planPickNote planPickUp">только до 18 лет</span>` : ""}
      ${p.id === "family" && canUpgrade
        ? `<span class="planPickNote planPickUp">год уже оплачен взрослым —
             доплата ${up.amount} ₽</span>`
        : ""}
      <span class="planPickPick">${p.id === mine ? "ваш тариф ✓" : "выбрано ✓"}</span>
    </button>`;
  }).join("");
  if (!pick.dataset.bound) {
    pick.dataset.bound = "1";
    pick.addEventListener("click", (ev) => {
      const card = ev.target.closest(".planPickItem");
      if (!card || card.disabled) return;
      plansViewChosen = card.dataset.plan;
      paintPlansView();
    });
  }
  if (pay) {
    const p = selectable.find((x) => x.id === plansViewChosen);
    pay.dataset.plan = plansViewChosen;
    pay.hidden = !p;
    if (p) {
      pay.textContent = p.price <= 0 ? "Открыть бесплатно"
        : (p.id === "family" && canUpgrade)
          ? `Доплатить ${up.amount} ₽`
          : (p.id === mine ? `Продлить год · ${p.price} ₽`
                           : `Оплатить ${p.price} ₽`);
    }
  }
  if (msg) { msg.hidden = true; msg.textContent = ""; }
}

async function payPlansView() {
  const pay = $("#plansViewPay");
  const msg = $("#plansViewMsg");
  const plan = (pay && pay.dataset) ? pay.dataset.plan : "";
  if (!plan) return;
  if (plan === "school") {
    pay.disabled = true;
    try {
      const r = await api.post("/api/plan", { plan: "school" });
      if (r && r.ok) { location.reload(); return; }
      if (msg) {
        msg.textContent = (r && r.error) || "не получилось открыть тариф";
        msg.hidden = false;
      }
    } catch (e) {
      if (msg) { msg.textContent = String(e.message || e); msg.hidden = false; }
    } finally { pay.disabled = false; }
    return;
  }
  // Платный тариф: school — заказ не нужен, тариф открывается нажатием.
  // family для взрослого с оплаченным взрослым тарифом — доплата разницы
  // (startUpgrade), остальные — обычный заказ (startCheckout).
  pay.disabled = true;
  try {
    if (plan === "family" && auth.upgrade && auth.upgrade.amount > 0) {
      await startUpgrade();
    } else {
      await startCheckout(plan);
    }
  } finally { pay.disabled = false; }
}

// «Глазик» показа пароля — один слушатель на весь документ. Полей пароля
// несколько и они в разных местах: окно входа (#authForm), форма гостя
// (#guestLoginForm и карточка регистрации, которые перерисовываются),
// поэтому обработчик висит на документе и переживает любую перерисовку.
// Кнопка[data-pw] указывает id связанного поля.
document.addEventListener("click", (ev) => {
  const btn = ev.target.closest(".pwToggle");
  if (!btn) return;
  const input = document.getElementById(btn.dataset.pw);
  if (!input) return;
  const show = input.type === "password";
  input.type = show ? "text" : "password";
  btn.textContent = show ? "🙈" : "👁";
  btn.title = show ? "Скрыть пароль" : "Показать пароль";
  btn.setAttribute("aria-label", btn.title);
});

// Запуск всего приложения — после того как объявлены и профиль, и аккаунт:
// boot() спрашивает сервер, кто вошёл, и рисует либо анкету, либо экран
// блокировки.
window.Account = {
  renderAccount, renderBlocked, renderGuest, renderGuestResult,
  paintGuestTabs, paintParentBlock, paintPlansPick, paintPlansPay,
  paintPlansView, payPlansView,
  openPlans, closePlans, showAuth, hideAuth, setAuthMode,
  startCheckout, startUpgrade, checkPaidOrder, startLive, refreshLive,
  showGuestRegisterButton,
};

// Свёртки формы данных рождения больше нет: у зарегистрированного с
// анкетой её прячет левая колонка (.slim), а там, где колонка нужна,
// форму не прячут (paintFormPane). Обработчиков кнопки «Скрыть» и
// клика по полоске нет — вместе с самой свёрткой.

initTooltips();
boot();
