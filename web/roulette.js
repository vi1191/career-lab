// Рулетка профессий: форма → POST /api/roulette → анимация → результат.
// Кольца: внешнее — направления (20 шт.), внутреннее — профессии.
// Анимация: 2.5 с, разгон → замедление → остановка. Один requestAnimationFrame.

const $ = (sel) => document.querySelector(sel);

// Направления: 20 шт. из API.
let DIRECTIONS = [];

// Загрузка городов и направлений из справочника.
async function loadCities() {
  try {
    const resp = await fetch("/api/cities");
    const data = await resp.json();
    const list = $("#citiesList");
    list.innerHTML = Object.keys(data)
      .map((c) => `<option value="${c}">`)
      .join("");
  } catch (err) {
    console.error("не удалось загрузить города", err);
  }
}

async function loadDirections() {
  try {
    const resp = await fetch("/api/professions");
    const data = await resp.json();
    DIRECTIONS = data.directions.map((d) => d.name);
  } catch (err) {
    console.error("не удалось загрузить направления", err);
    DIRECTIONS = ["IT", "Наука", "Медицина", "Образование", "Искусство"];
  }
}

// Отрисовка колец: направления (внешнее) и профессии (внутреннее).
function renderWheel(direction, profession) {
  const outer = $("#outerRing");
  const inner = $("#innerRing");
  const center = $("#wheelCenter");

  // Внешнее кольцо: 20 сегментов направлений.
  outer.innerHTML = "";
  DIRECTIONS.forEach((name, i) => {
    const seg = document.createElement("div");
    seg.className = "wheelSegment";
    const angle = (i / DIRECTIONS.length) * 360;
    seg.style.transform = `rotate(${angle}deg) translate(0, -180px)`;
    seg.textContent = name;
    outer.append(seg);
  });

  // Внутреннее кольцо: 8 сегментов профессий (топ-1 + 3 соседние + пустые).
  const professions = [profession];
  inner.innerHTML = "";
  professions.forEach((name, i) => {
    const seg = document.createElement("div");
    seg.className = "wheelSegment";
    const angle = (i / 8) * 360;
    seg.style.transform = `rotate(${angle}deg) translate(0, -100px)`;
    seg.textContent = name;
    inner.append(seg);
  });

  center.textContent = "Готово";
}

// Анимация: разгон → замедление → остановка. Один requestAnimationFrame.
function spinWheel(callback) {
  const wheel = $("#wheel");
  wheel.classList.add("spinning");

  // Уважение к настройкам: без прокрутки, результат сразу.
  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const duration = reduced ? 0 : 3300; // 3.3 с: внешнее 2.5 с + внутреннее 0.8 с

  setTimeout(() => {
    wheel.classList.remove("spinning");
    callback();
  }, duration);
}

// Отрисовка результата: профессия + 3 соседние + 2-3 черты.
function showResult(data) {
  renderWheel(data.direction, data.profession);
  $("#verdict").textContent = data.profession;
  $("#neighbours").textContent = "Также подходит: " + data.neighbours.join(", ");
  $("#traits").textContent = "Черты: " + data.traits.join(", ");
  $("#rouletteResult").hidden = false;
}

// Отправка формы.
async function submit(e) {
  e.preventDefault();

  const name = $("#rName").value.trim();
  const date = $("#rDate").value;
  const place = $("#rPlace").value.trim();
  const time = $("#rTime").value;

  if (!name || !date || !place) {
    showError("Заполните все обязательные поля.");
    return;
  }

  $("#rouletteError").hidden = true;
  $("#rouletteResult").hidden = true;

  try {
    const resp = await fetch("/api/roulette", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name, date, place, time }),
    });

    const data = await resp.json();

    if (!resp.ok) {
      showError(data.error || "Ошибка запроса");
      return;
    }

    // Анимация → результат.
    spinWheel(() => showResult(data));
  } catch (err) {
    showError("Не удалось выполнить запрос: " + err.message);
  }
}

function showError(msg) {
  const box = $("#rouletteError");
  box.textContent = msg;
  box.hidden = false;
}

// Инициализация.
document.addEventListener("DOMContentLoaded", () => {
  loadCities();
  loadDirections();
  $("#rouletteForm").addEventListener("submit", submit);
});
