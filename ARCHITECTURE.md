# ARCHITECTURE.md — карта модулей и поток данных

Короткая шпаргалка. Полная карта проекта — в `AGENTS.md`, алгоритм расчёта — в `ALGORITHM.md`,
консоль владельца — в `CONSOLE.md`. Здесь только схема: как запрос проходит от формы до результата.

## Стек в одном месте

- **Сервер:** Python (stdlib only), `http.server.ThreadingHTTPServer`. Порт 8010. Один файл `app.py` маршрутизирует всё.
- **База:** SQLite (`data/careerlab.db`), WAL, соединение на поток (`core/db.py`).
- **Фронт:** чистый JS + CSS, без сборки. `web/app.js` (логика), `web/account.js` (вход/оплата), `web/cosmos.js` (3D, лениво).
- **Данные:** JSON в `data/` (каталог профессий, города, звёзды). В память грузятся один раз.

## Слои и кто кого знает

```
браузер (web/*.js, web/*.html)
   │  fetch /api/*
   ▼
app.py  ── маршрутизация, авторизация, раздача статики
   │  вызывает core-модули
   ▼
core/*.py  ── вся логика: расчёт, аккаунты, оплата, статистика
   │
   ▼
core/db.py ── SQLite (профили, аккаунты, сессии)
```

Правило: **app.py знает core, core не знает app.py**. Циклов уровня модуля нет.
Логика живёт в `core/`, сервер только маршрутизирует (правило из AGENTS.md).

## Ключевые модули core

| Модуль | За что отвечает |
|---|---|
| `profile.py` | Сборка анкеты из ввода + валидация (`validate`, `build`) |
| `traits.py` | 12 осей из всех слоёв (`build_traits`), версия формулы `TRAITS_VERSION` |
| `birth.py` | Матрица судьбы, положение планет, китайский календарь |
| `portrait.py` | Готовый «Портрет» (секции, сравнение «без тестов / с тестами») |
| `professions.py` | Каталог 1134 профессии и подбор (`match`, `directions_match`) |
| `work_conditions.py` | 12 шкал условий работы (не входят в процент подбора) |
| `tests.py` | Банк тестов и обработка ответов |
| `db.py` / `storage.py` | SQLite и обёртка над ним, миграции |
| `accounts.py` | Аккаунты, тарифы, согласия, семья |
| `payments.py` / `billing.py` | ЮKassa, тарифы, комиссия |
| `cache.py` | LRU-кэш расчётов (ключ включает версию анкеты) |

## Поток данных: от формы до результата

### Сценарий 1. Гость смотрит профиль (без регистрации)

```
1. Первый экран гостя (account.js renderGuest):
   имя + дата + время + город → кнопка «Показать профиль бесплатно»
2. submit → POST /api/preview  (web/app.js submitForm, ветка auth.guest)
3. app.py → profile.build(data):
      - validate(data) — проверка ввода
      - place.resolve — город → координаты + исторический UTC
      - birth.matrix_of_destiny — матрица судьбы
      - birth.celestial — положение планет
      - traits.build_traits — 12 осей
      - readings.build — короткие выводы
4. Ответ: профиль в памяти, НЕ сохраняется в базу.
5. Фронт рисует профиль + блок «что откроется после регистрации».
```

### Сценарий 2. Зарегистрированный сохраняет анкету

```
1. POST /api/profiles  (web/app.js submitForm)
2. app.py:
   - validate(data)
   - pid = storage.slugify(name, date)   ← предсказуемый id (см. AUDIT Б1)
   - _writable(pid) — проверка владельца и лимита тарифа
   - проверка «уже сохранено» (не в той же транзакции — AUDIT Д1)
   - profile.build(data) → готовая анкета
   - db.save_profile(prof, owner_id) — транзакция BEGIN IMMEDIATE
   - accounts.use_slot(uid) — место в тарифе израсходовано
3. Ответ: сохранённый профиль.
```

### Сценарий 3. Подбор профессий

```
1. GET /api/professions/match?profile=<id>&tests=<0|1>&slim=1&limit=1300
2. app.py → professions.match(prof, with_tests, slim=True):
   - _profile_axes / _profile_riasec — оси и интересы человека
   - _centered_cos — сравнение формы профиля человека с формой каждой профессии
   - group_matches — свёртка дублей
   - match_response — сколько строк и с какой оговоркой
3. Ответ лёгкий (slim): ~269 КБ на весь каталог.
   Кэша/ETag у этого роута нет (AUDIT П3).
```

## Где что кэшируется

| Что | Кэш | Ключ |
|---|---|---|
| Портрет, типология | `core/cache.py` (LRU) | версия анкеты (`profile_version`) + `CACHE_VERSION` |
| Каталог профессий | в памяти (грузится 300 мс при старте) | — |
| `/api/cities`, `/api/glossary`, `/api/countries` | **нет** (no-store) — AUDIT П1/П8 | — |
| `/api/professions/match` | **нет** — AUDIT П3 | — |
| Снимок портрета на клиенте | localStorage (`cacheSave`) | метка времени анкеты |

## Что читать перед правкой

| Меняешь | Читай |
|---|---|
| Формулу весов слоёв, шкалу подбора | `ALGORITHM.md` (+ поднять `TRAITS_VERSION`) |
| Консоль владельца | `CONSOLE.md` |
| Вкладки «Профиль»/«Портрет» | `PLAN_UI.md` |
| План аудита алгоритма | `PLAN.md` |
| Любое | `AGENTS.md` (карта, проверки, ловушки) |