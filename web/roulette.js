// Рулетка профессий: форма → POST /api/roulette → анимация → результат.
// Кольца: CSS-анимация, ноль кадров в секунду.

const $ = (sel) => document.querySelector(sel);

// Загрузка городов из справочника (только из CITIES, не ходим в Nominatim).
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

// Анимация: разгон → замедление → остановка. Один requestAnimationFrame.
function spinWheel(callback) {
  const wheel = $("#wheel");
  wheel.classList.add("spinning");

  // Уважение к настройкам: без прокрутки, результат сразу.
  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const duration = reduced ? 0 : 2500;

  setTimeout(() => {
    wheel.classList.remove("spinning");
    callback();
  }, duration);
}

// Отрисовка результата: профессия + 3 соседние + 2-3 черты.
function showResult(data) {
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
  $("#rouletteForm").addEventListener("submit", submit);
});
