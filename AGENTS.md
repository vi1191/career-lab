# AGENTS.md — карта проекта для ассистента

Career Lab: локальный веб-сервер (Python 3.10+, **только стандартная библиотека**),
порт 8010. Профили, тесты, матрица судьбы, космос, профессии.
Полная архитектура и правила UI — в `README.md`; здесь только быстрый ориентир.

**Перед началом работы:** прочитайте этот файл целиком — он короче любого из
больших файлов проекта и заменяет разведку. **После правки:** обновите карту,
если добавили или переименовали функцию, модуль, роут или проверку
(см. «Карта обновляется вместе с кодом»).

Как работает расчёт — какие данные собираются, что с ними происходит, куда
кладутся и как из них получается ответ — в `ALGORITHM.md`. Меняли формулу весов
слоёв, шкалу подбора или набор собираемых данных — правьте его же, иначе
документ начнёт расходиться с кодом.

Как устроена консоль владельца — вход и сессии, четыре вкладки, поток данных
«запрос → роут → core-модуль → источник», фоновые потоки, действия и журнал —
в `CONSOLE.md`. Правите консоль (`web/admin.js`, `/api/admin/*`, `core/`
консоли) — прочитайте его перед правкой и обновите после, если поменяли
экраны, роуты или источники данных.

## Запуск

```
python app.py            # сервер + браузер; --no-browser отключает браузер
run.bat                  # то же через pythonw (без окна консоли)
```

Переменные окружения: `KL_PORT` (порт), `KL_HOST=0.0.0.0` (для LAN),
`KL_DEMO=1` (демо-режим: один вымышленный профиль, ничего не менять),
`KL_MULTIUSER=1` (аккаунты, серверный режим), `KL_DATA_DIR` (отдельная папка
данных — её задают проверки, демо-режим и хостинг, чтобы не трогать рабочую базу),
`KL_BEGET_LOGIN` / `KL_BEGET_PASS` (кабинет провайдера сервера в консоли;
`KL_BEGET_API` подменяет адрес только в проверках).

## Размеры файлов — читать не целиком

Крупные файлы читают по `offset`/`limit` или ищут `grep_search`, а не
прочитывают с начала:

| Файл | Строк | Чем искать |
|---|---|---|
| `web/cosmos.js` | ~3340 | `grep_search` по имени функции |
| `web/app.js` | ~3350 | `grep_search` по id элемента или имени функции |
| `web/account.js` | ~1430 | `grep_search` по имени функции |
| `app.py` | ~2600 | `grep_search` по пути `/api/...` |
| `core/professions.py` | ~4400 | `grep_search` |
| `core/tests.py`, `core/portrait.py` | ~1200 | `grep_search` |
| `README.md` | ~1300 | раздел по заголовку `grep_search "^## "` |

Остальное (`core/*.py` кроме перечисленных, `web/matrix.js`, `web/index.html`)
читается целиком без вреда.

## Куда смотреть (якоря)

| Что меняем | Файлы |
|---|---|
| Как работает расчёт: какие данные собираются, что с ними происходит, куда кладутся | `ALGORITHM.md` (проверка — `tools/check_algorithm.py`) |
| Как устроена консоль владельца: вход, вкладки, поток данных, фоновые потоки, действия и журнал | `CONSOLE.md` (читать перед правкой консоли) |
| План работ по аудиту алгоритма: цель и ограничения, что отложено, чего не делать, краткая сводка закрытого (П1…П18) | `PLAN.md` (рабочий документ; читать целиком перед правкой расчёта) |
| План правок вкладок «Профиль» и «Портрет»: волны, решения владельца, что не делать | `PLAN_UI.md` (рабочий документ; читать перед правкой этих вкладок) |
| API-роуты, раздача статики | `app.py` (все `/api/*`, словарь `PAGES`, `_ref_parts` — адрес сайта-источника и признак «внутри сайта» для журнала аналитики) |
| Общий хром статических страниц (шапка и подвал на `/about`, `/prices` и остальных) | `app.py` (`_site_top`, `_site_foot`, `_inject_chrome`) |
| Профиль: сборка, валидация входа | `core/profile.py` (`build`, `validate`) |
| Матрица судьбы, астрономия, китайский календарь | `core/birth.py` (`matrix_of_destiny`, `matrix_steps`, `fold_chain`) |
| Колесо матрицы (canvas) | `web/matrix.js` |
| Эфемериды, горизонт, космос-расчёт | `core/space.py`, `core/cosmos.py`, `core/cosmos_data.py` |
| Сцена three.js, небо, карточки | `web/cosmos.js`, `web/cosmos.css` |
| Липкая панель поиска и направления во вкладке «Профессии» | `web/index.html` (`.profSticky`), стили — `web/style.css` |
| Визуальный слой вкладки «Профессии» (карточка-герой, эмодзи направлений, кольцо-шкала, анимация строк) | `web/app.js` (`profHeroHtml`, `profFillHeroDuty`, `scoreColor`, `ringSvg`, `tiltHero`, `profToast`, `dirEmoji`), стили — `web/style.css` (`.profHero`, `.profRing`, `.profToast`, `.profMatchEmoji`, `.profDirEmoji`) |
| Переключатель «как читать» профессии (по дате / с тестами) | `web/app.js` (`paintProfToggle`, `profTestsParam`, `profileHasTests`, `profileHasInterests` — подсказка про RIASEC), разметка — `web/index.html` (`#profModeToggle`), выбор — `localStorage` (`careerlab.profTests`) |
| Прогноз на дату | `core/forecast.py` |
| Портрет (секции с ключом `group`) | `core/portrait.py` |
| Сравнение «без тестов / с тестами» в портрете: обе стороны и таблица дельт | `core/portrait.py` (`_compare_pair`, `_compare_rows`, `COMPARE_MOVED`, `COMPARE_STRONG`); проверка — `tools/check_compare.py` |
| Вкладка «Портрет»: раскладка согласованного прототипа (первый экран — имя, три качества в рамках, кольцо согласованности, полоса тестов; блок тестов с проведением внутри вкладки; 12 качеств в рамке; разделы с «осью» слева; «Темп и сила»; три цветные кнопки выгрузки; звёздный фон виден) | `web/app.js` (`renderPortrait`, `ptDeck`, `ptTestsBlock`, `ptQualitySky`, `ptSections`, `ptWireTests`, раннер `ptTestStart`/`ptRenderRunner`/`ptCommit`/`ptDecodeHtml`), стили — `web/style.css` (блок «Вкладка «Портрет»: раскладка согласованного прототипа») |
| Портрет на одной странице (HTML-страница печати, утверждённый владельцем макет: две колонки — слева сильные стороны, разделы «как принимает решения»/«как учится», «что забирает силы» с опорой, «с кем легче работать»; справа шкалы Big Five и RIASEC, темп и сила, 12 осей; гладкие CSS-полосы; без даты в шапке) | `core/exporter.py` (`to_brief_html`, `_html_page`, `_scale_row`, `_html_text`); кнопка `#ptExpBrief` и `?fmt=brief` — `web/app.js`, роут — `app.py`; проверка — `tools/check_export.py` |
| Результаты тестов отдельным файлом (HTML-страница печати: только цифры — 12 осей + шкалы всех тестов, сгруппированные по тестам; матрицы и разбора нет) | `core/exporter.py` (`to_tests_html`, общий `_numbers_rows`); кнопка `#ptExpTests` и `?fmt=tests` — `web/app.js`, роут — `app.py`; проверка — `tools/check_export.py` |
| Страница «Как выбрать профессию» (SEO, адрес `/kuda`) | `web/faq.html`, стили — `web/style.css`, аккордеон — `web/faq.js`, карта сайта — `web/sitemap.xml` |
| Страница «Матрица судьбы и профессия» (SEO, адрес `/matrica-professii`) | `web/matrica-professii.html` — таблица 22 арканов — сильные стороны — направления — примеры профессий; стили — `web/style.css` (`.arcTable`), аккордеон — `web/faq.js`, карта сайта — `web/sitemap.xml` |
| Поисковые страницы под запросы: `/kuda-9-klass` (кем стать после 9 класса), `/kuda-11-klass` (после 11 класса), `/professii-dlya-introvertov`, `/smena-professii` | `web/kuda-9-klass.html`, `web/kuda-11-klass.html`, `web/professii-dlya-introvertov.html`, `web/smena-professii.html`; маршруты — `PAGES` в `app.py`, аккордеон — `web/faq.js`, карта сайта — `web/sitemap.xml`, ссылки — подвал главной и `/kuda` |
| Страница «О проекте» (доверие, адрес `/about`) | `web/about.html`, маршрут — `app.py`, карта сайта — `web/sitemap.xml` |
| Канонический адрес страницы и превью ссылки | `web/index.html`, `web/prices.html`, `web/about.html`, `web/contacts.html`, `web/faq.html`, `web/matrica-professii.html`, `web/kuda-9-klass.html`, `web/kuda-11-klass.html`, `web/professii-dlya-introvertov.html`, `web/smena-professii.html` — теги canonical и og, адрес подставляет app.py (__ORIGIN__) |
| Шапка и подвал статических страниц (общий хром) | `app.py` (`_site_top` — вкладки режутся гостю: `_SITE_GUEST_HIDDEN` = portrait/professions/matrix, тот же список, что `paintGuestTabs` скрывает в приложении; `_site_foot`, `_inject_chrome`, отпечатки `_CHROME_STAMP`/`_CHROME_STAMP_GUEST` в ETag — гость и вошедший видят разный хром, поэтому ETag различается); разметка — метки `__SITE_TOP__`/`__SITE_FOOT__` в статических страницах |
| Два окна кодов подтверждения (свой код + код родителя) | разметка — `web/index.html` (`#parentNote`: `.parentCodes` — два окна `.codeCard`, на компьютере в ряд, на телефоне столбиком); стили — `web/style.css` (`.parentCodes`, `.codeCard`); видимость — `web/account.js` (блок в renderAccount); проверка — `tools/check_code_ui.py` |
| Черты, Big Five, RIASEC, согласованность | `core/traits.py`, `core/typology.py` |
| Условия и мотивация работы (12 шкал: среда + мотиваторы) | `core/work_conditions.py` (`build_conditions`, `matched_scales`); разметка символов (84: 22 аркана + 12 знаков + 8 планет + 8 фаз Луны + 12 животных + 5 стихий + инь/ян + 4 сезона + 11 чисел имени) — `data/symbol_conditions.json`; генератор — `tools/add_symbol_conditions.py`; условия профессий — `data/profession_conditions_mapped.json` (O*NET); проверка — `tools/check_conditions.py`; блок вкладки профессии — см. раздел app.js, endpoint — `/api/professions/conditions` |
| Направления как объект расчёта (оценка по типовому вектору) | `core/professions.py` (`directions_match`, `DIRECTION_AXES`); блок «Твои направления» — `web/app.js`, разметка — `web/index.html` (`#profDirections`), стили — `web/style.css`; endpoint — `/api/professions/match`; проверка — `tools/check_directions.py` |
| Устойчивость рейтинга подбора (шатание теста ±1, «дата против тестов») | `tools/check_match_stability.py`; числа — `ALGORITHM.md` («Устойчивость рейтинга») |
| Группы дублей профессий (П6): список склеек | `core/_profession_groups.py` (`GROUPS`, `GROUP_OF`) — генерируется, править руками нельзя; 8 групп, 17 профессий, список утверждён владельцем |
| Группы дублей профессий: чтение и свёртка подбора | `core/professions.py` (`_role_key`, `group_of`, `group_matches`) — поле group в `match`; API `grouped=1` — `app.py`; свёртка в списке — `web/app.js` (groupProfMatches), стили — `web/style.css` |
| Группы дублей профессий: генератор и утверждённый список | `tools/make_profession_groups.py` (`FORCE_GROUPS`, `SPLIT`, `AXIS_COS`, `build`, `report`, `write_module`) — `--write` перезаписывает `core/_profession_groups.py`; пара про охрану труда отброшена стопором по осям (косинус 0.67) |
| С чего начать по возрасту (П7): школьнику — попробовать, взрослому — переложить опыт | `core/steps.py` (`build`, `PORTABLE`, `YEAR_NOTE`); раздел в портрете — `core/portrait.py`; шаги школьника — KID_STEPS в `core/typology.py`; проверка — `tools/check_steps.py` |
| Расхождение «дата против ответов» (П8) | `core/professions.py` (`directions_divergence`); endpoint — `/api/professions/match`; плашка — `web/app.js` (profDirSplit), стили — `web/style.css` (`.profDirSplit`) |
| Лёгкий список профессий (П11): в списке — строка, детали — по запросу на карточку | `core/professions.py` (`LIST_FIELDS`, `match` с `slim=True`); параметр `slim=1` у `/api/professions/match`; карточка — `web/app.js` (loadProfCard, clearProfCardCache); проверка — `tools/check_payload.py` |
| Согласованность слоёв в выдаче (П10): при расхождении слоёв список короче и с оговоркой | `core/professions.py` (`match_response`, `agreement_of`); endpoint — `/api/professions/match` (поля agreement, agreement_low); плашка — `web/app.js` (profAgreementLow), стили — `web/style.css` (`.profAgreement`); проверка — `tools/check_payload.py` |
| Подача списка (П3 + П9): метка вместо процента, первый экран за кнопкой | `web/app.js` (`scoreLabel`, `PROF_PAGE`, `profShowAll`, `scoreSource`), стили — `web/style.css` (`.profLabel`, `.profMore`, `.profSource`); основание — замер `tools/check_match_stability.py`; проверка — `tools/check_list_ui.py` |
| Парсинг O*NET Database 29.1 (Work Values, Context, Styles, Interests) | `tools/parse_onet.py`, `tools/map_onet_to_professions.py` |
| Соседние профессии и навыки из O*NET (Related Occupations, Skills/Abilities/Knowledge/Work Activities) | генератор — `tools/add_onet_extras.py` (пишет `data/onet_extras.json`); чтение — `core/professions.py`, функции onet_extras и tree_for; карточка — `web/app.js` (соседние и навыки в дереве роста). Уровень входа (Job Zone) в карточку не отдаём (П15) — чужая мера, к расчёту не относится |
| Перевод элементов O*NET в карточке (деятельность и навыки, 72 названия) | `core/professions.py` (`onet_ru_label`, `_load_onet_ru`) — подпись «рус (англ)», нет перевода отдаём как есть; словарь — `data/onet_ru.json` (ручной, генератора нет); заголовки блоков — `web/app.js`, «Из чего состоит работа» и «Что нужно уметь»; проверка — `tools/check_payload.py` |
| Профессии из O*NET сверх ручного каталога (549 шт., `name_en`, `onet_code`) | `core/_professions_onet.py` (генерируется `tools/add_onet_professions.py`); оси — ridge-регрессия по 83 признакам O*NET (227 кодов с ручными осями), RIASEC — напрямую из Interests (OI); в `data/profession_conditions_mapped.json` записи `matched: "direct"` |
| Паспорт смысла символов (смысл → оси → «почему»: 22 аркана, 12 знаков, 8 фаз Луны, 8 планет, 12 животных, 5 стихий, 2 полярности, 4 сезона, 11 чисел имени) | `core/symbols.py`; срез осей в `core/traits.py` (ARCANA_TRAITS, SIGN_TRAITS, MOON_PHASE_TRAITS, PLANET_TRAITS, ANIMAL_TRAITS, ELEMENT_TRAITS, YINYANG_TRAITS, SEASON_TRAITS, NAME_NUMBER_TRAITS), имя и подпись в `core/birth.py` (ARCANA), подводки портрета в `core/portrait.py` (ZODIAC_LEAD, ANIMAL_LEAD), тексты в `core/glossary.py`; проверка — `tools/check_symbols.py` |
| Бланки и скоринг тестов | `core/tests.py` (прохождение — в вкладке «Портрет»: `web/app.js`, раннер ptTestStart/ptRenderRunner/ptCommit) |
| Сброс результата теста (пересдача без старого снимка) | `app.py` (`POST /api/profiles/<id>/tests` с `null`), кнопка «Заново» — `web/app.js` (`ptTestStart`) |
| Профессии (1134, 21 направление, дерево) | `core/professions.py` (`match`, `match_by_name`, `conditions_detail`, `tree_for`), `core/_professions_gen.py`, `core/_professions_onet.py` |
| Города, координаты, часовой пояс | `core/place.py` (справочник `CITIES` важнее `data/cities.json`) |
| Имена, нумерология | `core/name.py` |
| Справочник подсказок (116 текстов) | `core/glossary.py` |
| Паспорт смысла для звёздной карты героя (планеты и фазы Луны: имя, смысл, «почему») | endpoint `/api/symbols` в `app.py`; источник — `core/symbols.py` (`PLANETS`, `MOON_PHASES`); карточка точки карты — `web/app.js`, функции showWheelCard и ensureSymbols |
| Короткие выводы по слоям анкеты (матрица, небо, имя) — один текст для вкладки «Профиль» и для выгрузки разбора | `core/readings.py` (`build`); поле readings в анкете — `core/profile.py`, досчёт при чтении — `app.py`, печать в выгрузке — `core/exporter.py`, на экране — `web/app.js` и его renderMatrix / renderSky / renderName, стили — `web/style.css` |
| База SQLite (WAL, соединение на поток) | `core/db.py`, обёртка — `core/storage.py` |
| Аккаунты, сессии, роли, согласия, связь семьи | `core/accounts.py` |
| Реестр писем с кодами подтверждения (пара аккаунт+адрес+назначение, IP заявки) | `core/accounts.py` (`remember_code`, `confirm_pair`, `email_registry`, `email_by_address`, `email_suspicious`); endpoint — `/api/admin/emails` |
| Блок «Почты подтверждений» в консоли владельца (вкладка «Люди», второй блок) | `web/admin.js` (`loadEmails`, `renderEmails`, `purposeLabel`), разметка — `web/admin.html` (`#mailTable`, `#mailSearch`) |
| Одноразовые почтовые домены (блок-лист, 75 доменов + поддомены) | `core/disposable.py` (`is_disposable`, `domain_of`, `DOMAINS`); вызывается из `check_email` и `set_parent_email` в `core/accounts.py` |
| Письма (коды, приглашения, напоминания) | `core/mailer.py` |
| Маршруты входа и регистрации (`/api/auth/*`) | `core/api_auth.py` |
| Консоль владельца: вход, журнал | `core/adminauth.py`, `core/audit.py` (журнал с кэшем на 5 с по mtime и размеру месячных файлов), `web/admin.js` |
| Журнал действий владельца (входы, копии, смена тарифа, комиссии) | `core/audit.py` (`recent` — чтение с кэшем на 5 с по mtime и размеру месячных файлов); журнал — `web/admin.js` |
| Ранняя вкладка консоли до первой отрисовки (без вспышки «Обзора» при F5) | `web/admin_early.js` — синхронно в `<head>`, стиль снимает showTab в `web/admin.js` |
| Полная таблица посетителей консоли (аккаунты, гости, боты, ИИ, сканеры, клики, оплаты) | `core/visitors.py` (`build`; по умолчанию только люди, входы владельца исключены; сканер — браузерный UA с названием сканера, нереалистично старая ОС, больше трёх разных UA с одной /24, либо ни клика, ни открытой вкладки; гость вовсе без User-Agent — «прочий»; у каждой строки поле `kind_reason` — почему выбран этот тип, его отдают `_kind_account` и `_kind_guest` тройкой `(тип, объяснение, короткая приписка)`, приписка для таблицы — `kind_note`, признак сканера — `_scan_sign`); интерфейс — `web/admin.js`; период `today`/`week`/`month`/`year` — `app.py` (`/api/admin/visitors`) |
| Журнал событий посещений (визиты, клики, источники, utm-метки, страницы) | `core/analytics.py` (`record`, `read_all`, `ua_kind`, `ua_sign` — найденное имя бота/ИИ в строке браузера для объяснения типа, `summary` — с `campaigns`, `sources` с `visits`, `source_hosts`, `direct_split`); поля refhost/refint для источников пишет `app.py` |
| Тревоги и первый экран консоли | `core/alerts.py` (`alerts`, `overview` — один ответ на весь обзор: тревоги, посещаемость за период, аудитория, снимки кабинетов Beget и ЮKassa без сети через `_external`, число копий, `expiring`, `abandoned`, `feed`; отдельные `/api/admin/alerts` и `/api/admin/audience` убраны) |
| Взрослые и дети: регистрации и оплаты по возрастам | `core/audience.py` (`summary`, `LOW_CONVERSION`) |
| Тарифы, заказы, ЮKassa, комиссия | `core/billing.py` (`fee_rate`, `fee_of`, `net_of`, `set_fee_rate`), `core/payments.py` — `list_payments`, `snapshot` |
| Знаки доверия на `/prices` и во вкладке «Тарифы» приложения | `web/prices.html` (`.trustRow`, `.trustCheck`), `web/index.html` (вкладка «Тарифы»), стили — `web/style.css` |
| Внешние кабинеты в консоли (кэш, фоновое обновление) | `core/ext.py` (`register`, `read`, `wake`, `refresh`, `start_scheduler`) |
| Кабинет провайдера сервера (Beget) в консоли | `core/beget.py` (`snapshot`, `account_info`, `configured`); сводка кабинета — блок «Кабинет Beget» в `renderOverview` (`web/admin.js`) |
| Кэш расчётов (портрет, типология) | `core/cache.py` |
| Экспорт (HTML-страницы печати и Excel) | `core/exporter.py`; три кнопки внизу портрета — «Скачать портрет (1 страница)», «Скачать полный разбор» и «Скачать результаты тестов» (все три — HTML-страницы печати) (`#ptExpBrief`, `#ptExpFull`, `#ptExpTests`) — `web/app.js`, кнопка «Скачать полный разбор» в блоке «Данные и выгрузка» — там же (`#expFull`); стили — `web/style.css`; проверка — `tools/check_export.py` |
| Резервные копии | `core/backup.py` |
| Логика вкладок, профили, экспорт/импорт | `web/app.js`, разметка — `web/index.html`; ранняя вкладка до первой отрисовки — `web/early.js` (в `<head>`, снимается в `paintView`); проверка обновления страницы — `tools/check_refresh.py` |
| Глобальный звёздный фон (все страницы и подвал; «Портрет» — исключение) | разметка `.appSky` + `.twinkle` — `web/index.html` и статические страницы (prices/about/contacts/faq/offer/privacy/matrica-professii/kuda-*/professii-dlya-introvertov/smena-professii/landing); стили — `web/style.css`; скрытие на «Портрете» — `web/app.js` (paintView, body.no-sky) |
| Аккаунт, тарифы, оплата (блок входа и тарифы в левой колонке) | `web/account.js` (`window.Account`) |
| CLI-расчёт без сервера | `calc.py` |
| Хостинг (служба, nginx, установщик) | `deploy/`, инструкция — `deploy/README.md` |
| Деплой с Windows одной командой | `deploy/deploy.ps1` |
| Знак и логотип сайта (PNG/ICO из исходника) | `tools/make_logo.py`, файлы — `web/img/` |
| Витринные снимки гостя и лендинга (пересъёмка после правок UI) | `tools/make_demo_shots.py`, кадры — `web/img/demo-portrait.jpg` и `web/img/demo-professions.jpg` |
| Перевод интерфейса, волна 7 | `web/i18n.js` — модуль, `web/locales/ru.json` — словари ru/en/zh, проверка покрытия — `tools/check_i18n.py` |
| Каркас наборов проверок | `tools/_harness.py` (порт, улики), запуск всех — `tools/check_all.py` |
| Перепись обязанностей: откуда наборы, сколько беспризорных | `tools/role_audit.py` (`--list` — имена по направлениям); поле источника — `duties_source` в `_merge_catalog` |
| Черновики новых ключей ролей и путей (обязанности, вход и рост) | `tools/make_role_drafts.py` — обязанности (волны 1–6 вставлены), `tools/make_path_drafts.py` — вход и рост (волны 1–6 вставлены, путь по роли закрывает все 1134); колонка регрессии обязательна, в каталог ничего не пишут |

## Ключевые функции (точки входа)

Открывать файл и идти сразу к функции; если имя изменилось — `grep_search "def <имя>"`.

| Модуль | Функции |
|---|---|
| `core/birth.py` | `matrix_of_destiny`, `matrix_steps`, `fold_chain` (матрица); `celestial`, `ascendant_sensitivity` (небо: Солнце, Луна, ASC, MC, 8 планет в знаках, у каждой планеты признак ретро, и фаза Луны — ключ phase); `aspects`, `aspect_balance`, `planet_lon` (аспекты 12 точек карты — один расчёт на проект, его берут и оси, и условия); `hour_branch_of` (ветвь часа рождения — четвёртый столп); `moon_phase_name` (имя фазы по элонгации 0..360° — одно на весь проект); `chinese(d, hh, mm, utc)` (календарь; с временем и поясом дата переводится в пекинское время UTC+8, без них — по переданной дате; отдаёт ключ season), `SEASONS_BY_ANIMAL`, `season_of` (сезон по животному); `ARCANA` — имя и подпись аркана из паспорта смысла |
| `core/symbols.py` | `ARCANA`, `ZODIAC`, `MOON_PHASES`, `PLANETS`, `ANIMALS`, `ELEMENTS`, `YIN_YANG`, `SEASONS`, `NAME_NUMBERS` — паспорт смысла: у каждого символа смысл словами, 3–12 осей 0..100 с выраженными пиками и провалами (не «у всех по чуть-чуть») и объяснение «почему»; таблицы осей в `core/traits.py` — его срез, имена и подписи — в `core/birth.py`, тексты — в `core/glossary.py` |
| `core/work_conditions.py` | `build_conditions` (вектор 12 шкал условий: якоря Шейна + Big Five + матрица судьбы + **все 12 домов** (`HOUSE_WEIGHTS`, whole sign) + планета в своём доме + управители домов 1/2/6/7/10 (`HOUSE_RULERS`) + ретроградность + аспекты 12 точек карты (Солнце, Луна, ASC, MC + 8 планет) + фаза Луны + животное + стихия + инь/ян + сезон + свёрнутое число имени), `matched_scales` (сколько из 12 шкал совпало у человека и профессии — описание среды в карточке, в процент подбора условия не входят), `CONDITION_MATCH_DIFF` (порог 15 баллов), `_asc_unstable` (ASC у границы знака → вес личного слоя вдвое меньше) |
| `core/profile.py` | `build` (сборка профиля, включает аспекты карты — `aspects`, для звёздной карты неба рождения), `validate` (валидация входа), `ensure_sky` (небо старой анкеты без планет досчитывается на лету в двери `app.py` — иначе колесо неба остаётся без 8 планет), `recompute_traits` (пересчёт traits по текущим весам слоёв для миграции старых анкет; починенное небо записывает обратно в анкету — `out["sky"]`; вызывается из `storage.migrate_traits` при старте и из проверок) |
| `core/traits.py` | `build_traits` (12 осей; `agreement` — разброс с учётом весов слоёв; один тест интересов на человека — первый из riasec, riasec_k1, riasec_k2, riasec_k0), `TRAITS_VERSION` (метка формулы весов, согласованности и паспорта смысла — по ней миграция пересчитывает старые анкеты), `bigfive_to_axes`, `riasec_to_axes`, `layer_name` (метка слоя для текста: «riasec» → «интересы RIASEC»), `arcana_strengths` (топ-3 сильные стороны аркана — те же, что в таблице `/matrica-professii`), `arcana_directions`/`ARCANA_DIRECTIONS` и `arcana_professions`/`ARCANA_PROFESSIONS` (направления и примеры профессий аркана — те же колонки, что в таблице; карточка вкладки «Матрица» показывает их прямо в карточке, перехода на страницу нет; проверка `check_arcana_link.py` сверяет словари со строками таблицы); `ARCANA_TRAITS`, `SIGN_TRAITS`, `MOON_PHASE_TRAITS`, `PLANET_TRAITS`, `ANIMAL_TRAITS`, `ELEMENT_TRAITS`, `YINYANG_TRAITS`, `SEASON_TRAITS`, `NAME_NUMBER_TRAITS` — срез осей из паспорта смысла (`core/symbols.py`); `planet_sign_axes` (планета в знаке: 70% стиль знака + 30% тема планеты), `PLANET_WEIGHT` (вес слоя планет — 0.25, чтобы восемь планет не размывали форму профиля), `aspect_axes` (аспекты карты → оси, вес `ASPECT_WEIGHT` 0.15), `learning_to_axes` (обучаемость: точность → learning и detail, скорость → autonomy), `HOUR_BRANCH_WEIGHT` (вес слоя «час» — 0.10) |
| `core/portrait.py` | `build` (секции портрета; раздел «С чего начать» приходит из `core/steps.py`; в ответе всегда `pair` и `compare` — обе стороны сравнения «без тестов / с тестами» считаются одним вызовом, переключателя у портрета нет); `_weekly_actions` и `ACTION_TEXT` («что попробовать»: 4–5 шагов по отклонению осей от личного среднего, фраза ссылается на ось и на число); `_compare_pair` (`pair` + `compare`), `_compare_rows` (12 осей в порядке `core/traits.AXES` и строки смысла), `COMPARE_MOVED` (порог «ось сдвинулась», 4 балла), `COMPARE_STRONG` (порог «тест спорит с датой рождения»), `TEST_TITLES` / `TEST_GIVES` (названия тестов и что каждый даёт), `COMPARE_TESTS` (какие тесты обещаем в «чего не хватает») |
| `core/steps.py` | `build` («первый шаг» по возрасту: школьнику — попробовать, взрослому — переложить опыт; возраст — горизонт, а не фильтр, в расчёте не участвует), `PORTABLE` (что переносится из опыта — по осям), `YEAR_NOTE` (что решает год у школьника) |
| `core/readings.py` | `build` (короткие личные выводы по слоям: матрица — центр, комфорт, занятость; небо — Солнце и Луна; имя — этимология и число имени; смыслы берутся из паспорта `core/symbols.py`, второго набора фраз у проекта нет) |
| `core/forecast.py` | `build` (прогноз на дату) |
| `core/typology.py` | `signals`, `build` («темп и сила»); `KID_STEPS` (шаги школьнику — их же показывает «первый шаг»); `_mean` не отбрасывает ноль (0 — настоящее значение шкалы, а не пропуск) |
| `core/space.py` | `scene` (планеты и горизонт; имя фазы Луны — из `core.birth.moon_phase_name`) |
| `core/cosmos.py` | `cosmos` (payload вкладки «Космос»; у гостя без анкеты `birth.now` и `fire: None` — «небо сейчас» без метки «Вы родились здесь») |
| `core/professions.py` | `_role_key` (ключ роли по названию — тот же порядок «уточняющий, потом общий», что и в `_role_duties`); `group_of` (каноническое имя группы профессии), `group_matches` (список групп дублей), `group_matches` (свёртка подбора: группа = лучший член, число членов и разброс процента); `match` (подбор с процентом; в записи поле group; `with_tests=False` — чтение «по дате рождения», по символам, без тестов; условия работы в процент не входят; уровень входа (Job Zone) не отдаём — П15), `directions_match` (направления по типовому вектору `DIRECTION_AXES` — ответ первого уровня), `directions_divergence` (расхождение «дата против ответов»: None без тестов и при совпавших топ-3, иначе лидеры и тройки обоих чтений с текстом), `match_response` (сколько строк отдавать и с какой оговоркой: при `agreement` ниже `AGREEMENT_LOW` лёгкий список режется до `SHORT_LIMIT`), `agreement_of` (согласованность слоёв того же чтения), `LIST_FIELDS` (поля лёгкой строки списка; `match` с `slim=True` отдаёт только их — 1161 КБ → 269 КБ на весь каталог), `match_by_name`, `tree_for` (плюс соседние профессии, навыки и деятельность из O*NET), `onet_ru_label` (название элемента O*NET по-русски с оригиналом в скобках; словарь — `data/onet_ru.json`, нет перевода — отдаём как есть), `get_directions`; `_profile_axes` / `_profile_riasec` — откуда берутся оси и RIASEC (`_profile_riasec` — только тест интересов, без теста возвращает None, тогда `_match_scores` считает итог только по осям); `AXES_WEIGHT` (веса осей: шесть осей из `AXIS_TO_RIASEC` — 2, остальные — 1) и `RIASEC_WEIGHT` (доля теста интересов в итоговом проценте); `_fill_axes` — дополняет оси профессии недостающими из базового профиля направления (`DIRECTION_AXES`), точечные правки — `AXIS_OVERRIDES`; `_fill_riasec` — дополняет неполный RIASEC профессии из осей до шести шкал (единое правило для всего каталога); `_centered_cos` сравнивает форму по заполненным осям профессии (П14: стороны косинуса, не зависящие от человека — среднее профессии, центрированный вектор, норма и штраф — готовятся один раз на профессию в `_prep_profession`/`_prep_side`, среднее человека — `_weighted_mean` один раз на подбор; `_code_to_name` кэшируется в `_CODE_TO_NAME` — раньше перестраивался на каждую профессию со списком соседей, и это был главный тормоз полного подбора; порядок вычислений сохранён, проценты совпадают байт-в-байт); `count_phrase` — число каталога со склонением («1134 профессии») для подстановки в тексты страниц; `PROF_MERGES` — слияние дублей каталога в канонические имена; `ROLE_DUTIES` (808 ключей → 5 обязанностей) и `ROLE_PATHS` (817 ключей → вход и рост) — обязанности и карьерный путь по **роли** из названия, `_role_hit` ищет ключ по границе слова (ключ с «+» — и после дефиса), `ROLE_BROAD_KEYS` — общие ключи, которые срабатывают только без уточняющего, `_role_duties` / `_profession_path` — выбор роли, а `DUTIES_BY_DIRECTION` остаётся шаблоном только если роли нет |
| `core/tests.py` | `bank` (бланки, включая младший набор riasec_k0 для 1–4 класса), `score_bank`, `decode`, `rescore_learning` (пересчёт сохранённой обучаемости по новой формуле скорости для миграции) |
| `core/place.py` | `resolve` (город → координаты), `historical_utc` |
| `core/db.py` | `init`, `close_thread` (закрыть соединение этого потока), `save_profile`, `list_profiles`, `profile_version` (отметка изменения анкеты — часть ключа кэша; `now` даёт метку с миллисекундами: анкета и сохранённый тест попадают в одну секунду, и ключ был бы одинаковым), `slots_used` / `use_slot` / `reset_slots` (счётчик созданных анкет: удаление место не возвращает), `find_profile_id_by_prefix` (поиск id анкеты по префиксу — основание проверки «анкета уже сохранена») |
| `core/storage.py` | `migrate_legacy` (перенос старых анкет), `migrate_traits` (пересчёт traits анкет, сохранённых по старой формуле весов слоёв, и сохранённой обучаемости по новой формуле скорости; идемпотентна — сверяется с `traits.TRAITS_VERSION`; пересчёт запускается и при неполном небе — анкетах без 8 планет, иначе колесо неба оставалось пустым), `slug_base`/`slugify`/`find_profile_by_person` (id анкеты = транслит имени + дата + случайный суффикс; проверка «анкета уже сохранена» ищет анкету того же человека по префиксу имени и даты — точное совпадение id не работает из-за суффикса) |
| `core/accounts.py` | `register`, `authenticate`, `access_state`; тариф и согласие: `grant_plan` (сбрасывает счётчик анкет), `upgrade_plan` (доплата без продления срока), `slots_used`, `use_slot`, `set_birth_date` (дата рождения фиксируется один раз), `set_parent_email`, `renewal_due`, `mark_renewal_reminded`, `locked_out` / `note_attempt` / `hit` / `rate_hit` (порог и окно свои — для лимитов писем); коды подтверждения: `code_wait` / `note_code_attempt` (счётчик привязан к отпечатку кода, `CODE_MAX_TRIES` 5, кулдаун `CODE_COOLDOWN_SECONDS` час), `PARENT_CODE_MINUTES` (код живёт 15 минут), `remember_code` / `confirm_pair` (реестр пар аккаунт+адрес+назначение), `email_registry` / `email_by_address` / `email_suspicious` (консоль); связь аккаунтов: `family_invite` (только родитель; ребёнок, подключённый к семье, приглашать не может), `family_accept`, `family_decline`, `family_links_count` (предел `FAMILY_MAX_LINKS`), `family_state`, `family_can_view`, `family_unlink` |
| `core/disposable.py` | `is_disposable` (одноразовый ящик: домен из `DOMAINS` или его поддомен), `domain_of`, `DOMAINS` (75 доменов; список статический — сторонних сервисов в приложении нет) |
| `core/api_auth.py` | `handle` (все `/api/auth/*`), `send_email_code`, `send_parent_code` (пишут реестр и принимают IP), `_mail_wait` / `_mail_error` (лимиты писем: адрес не чаще раза в минуту, 3 в час на адрес, 30 в час на IP) |
| `core/billing.py` | `price`, `upgrade_price` (разница adult → family), `create` (`amount`, `upgrade`, пометка тестового заказа при `KL_TEST_PRICE`), `find_order`, `attach_payment` (номер платежа к заказу), `mark_paid`, `read_all` (все заказы за всё время), `latest_state` (последнее состояние каждого заказа); комиссия: `fee_rate` (ставка из файла `fees.json` в папке данных), `set_fee_rate`, `fee_of` (округление вверх до рубля), `net_of` («на руки») |
| `core/visitors.py` | `build` (сводная таблица посетителей: аккаунты + гости, клики, оплаты, тип человек/бот/ИИ/сканер; `kind_reason` — почему тип такой: аккаунт — возраст по дате рождения, гость — правило классификатора словами; `_scan_sign` — признак сканера по строке браузера; `_match_who` — фильтр типа, `who=all` отдаёт абсолютно все посещения), `KIND_LABELS` |
| `core/analytics.py` | `record` (событие visit/tab/test/click/buy_click/pay/signup/export с ip, ua, uid, utm, ref, refhost, refint), `read_all` (все события), `ua_kind` (бот/ИИ/человек), `ua_sign` (найденное имя бота/ИИ в строке браузера), `summary` (с `campaigns`; `sources` — люди и визиты по источникам, `source_hosts` — адреса «Других сайтов», `direct_split` — «Прямой заход» на «по адресу»/«внутри сайта») |
| `core/audience.py` | `summary` (взрослые и дети раздельно, регистрации по дням, взрослые без оплаты), `LOW_CONVERSION` (порог тревоги) |
| `core/alerts.py` | `expiring`, `abandoned`, `alerts` (включая тревогу «взрослые приходят, но не платят»), `feed`, `overview` (деньги с комиссией, `audience`, посещаемость за период, снимки кабинетов без сети через `_external`, число копий, цена тарифа) |
| `core/mailer.py` | `send_reset`, `send_email_code`, `send_child_code`, `send_parent_code`, `send_welcome`, `send_renewal`, `send_plan_upgraded`, `send_family_invite`, `send_family_unlink`; `_sign` (подпись «Карьерная лаборатория · сайт» в конце каждого письма: эмблема `web/img/logo-mark.png` встроенным вложением `LOGO_CID` — письмо становится `multipart/alternative`, текстовая часть прежняя, поэтому `get_content()` и `_log` не заметили изменений; нет файла логотипа — подпись остаётся текстовой); `_html_escape` |
| `core/cache.py` | `Cache` (LRU с замком), `PORTRAIT`, `TYPOLOGY`, `CACHE_VERSION` — ключ расчёта включает отметку изменения анкеты (сейчас 10: портрет отдаёт обе стороны сравнения «без тестов / с тестами», затем поменял тексты — слитый headline, пустой summary, шаги без чисел, раздел «С чего начать» и таблица сравнения словами; при правке текстов портрета версию поднимать обязательно, иначе ETag прежний и браузер показывает старое тело по 304) |
| `core/exporter.py` | `to_full_html` (полный разбор: HTML-страница печати на нескольких листах A4 — разделы из `portrait.build` по `_DOC_GROUPS`, «Что попробовать», «Темп и сила» с пятью признаками из `typology.signals`, подбор профессий, «Матрица, небо и имя», «Откуда данные» и приложение с цифрами; в шапке есть дата — это документ, а не превью; стили `_FULL_CSS`, листы режет браузер, поэтому числа страниц не зашиваются), `to_brief_html` (портрет на одну страницу — утверждённый владельцем макет: `_html_page` (шапка со знаком-SVG `_BADGE_SVG` и именем справа, подвал; `css`, `sub`, `pages` — разные обёртки для одностраничных и длинного документа), `_scale_row` (гладкая CSS-полоса; в Word-версии полосы были ступенчатыми █ — владелец попросил HTML), `_html_text` (HTML портрета → HTML страницы: `span.ptScore` → `.num`, `span.ptHelp` → `.help`, `span.muted` отбрасывается), `_tests_groups_html` (шкалы по тестам — один код для приложения полного разбора и файла результатов), `to_tests_html` (отдельный файл «Результаты тестов»: только цифры), `_numbers_rows` (один источник цифр для приложения полного разбора и файла результатов: оси, матрица, шкалы), `to_xlsx` (Excel: листы профиля и советы); `build` с `fmt=full|brief|tests|xlsx|json` (`full`, `brief`, `tests` — html; `docx` и `word` приняты как старые ссылки и отдают ту же страницу), `_zip_add` (фиксированная дата записи в zip — тот же профиль даёт тот же файл); проверка — `tools/check_export.py` |
| `core/backup.py` | `make`, `restore`, `list_backups` |
| `core/ext.py` | `register` (источник + период), `read` / `write` (снимок и запись: ошибка не стирает прошлые данные), `wake` (попросить обновление — из обработчика запроса в сеть не ходим), `due` (пора ли обновлять), `refresh`, `start_scheduler` (фоновый поток; его `loop` и есть обновление источников) |
| `core/beget.py` | `snapshot` (снимок кабинета для консоли: тариф, цена, баланс, диск, сервер), `account_info` (запрос getAccountInfo), `configured` (ключи на месте), `FIELDS` (что отдаём наружу) |
| `core/hosting.py` | `summary` (тариф, цена, дата платежа, уровень тревоги), `compare` (сверка цены с кабинетом Beget: расхождение и что поправить), `set_plan`, `mark_paid`, `next_due`, `days_left` |
| `core/payments.py` | `create_payment`, `fetch_payment`, `webhook_event`, `is_paid`; кабинет: `list_payments` (список платежей), `list_refunds` (возвраты), `snapshot` (список + сводка для консоли) |
| `app.py` | `Handler.do_GET` / `do_POST` / `do_DELETE` (все роуты), `PAGES` (статические страницы), `_site_top` / `_site_foot` / `_inject_chrome` (общий хром: шапка и подвал подставляются в статических страницах вместо их разметки, `_CHROME_STAMP` входит в ETag), `_profile` (дверь к чужому профилю: досчёт `readings` и `aspects` на лету), `_grant_order` (выдача доступа по перепроверенному платежу), `_order_status` (проверка заказа после оплаты); `multiuser` — режим с аккаунтами (для `core/api_auth.py`) |

## Индекс JS-файлов (область → функция)

`web/app.js` (~3350 строк, все функции верхнего уровня):

| Область | Функции |
|---|---|
| Форма и профиль | `fillForm`, `loadCities`, `loadCitiesForCountry`, `loadCountries`, `bindCityEvents`, `findCity`, `submitForm`, `resolveCountryCode`, `countryNameByCode`, `updateProfileSubmit`, `formLocked`, `applyFormLock`, `startNewProfile` |
| Рендер вкладки «Профиль» | `renderHero` (имя и согласованность слева, справа звёздная карта неба рождения — `birthWheelHtml`: кольцо зодиака, 12 точек карты по долготе (знак+градус из `p.sky`), линии аспектов из `p.aspects` (тёплые — напряжение, холодные — гармония), линия горизонта ASC–DSC (разметки домов на кольце нет: карта читается за секунду, смыслы домов даёт карточка планеты), фаза Луны в центре, детерминированный звёздный фон по дате и месту, гало Солнца/Луны и метеоры; сборка анимации ~2 с, наклон за курсором, IntersectionObserver на `.birthWheel` ставит `.paused`, когда герой вне вида; клик по планете — карточка смысла (`showWheelCard` + `ensureSymbols` → `/api/symbols`), наведение подсвечивает её аспекты; карточка закрывается крестиком или повторным кликом по той же планете; наведение на кольцо зодиака подсвечивает glyph знака (невидимые секторы `.bw-zodHit`, класс `.hot` у `.bw-zodSign`); кнопки перехода в 3D на карте нет — она уводила от главного; guestSolarHtml осталась только на регистрации; под кружком строка `.gauge-cap` — что значит само число; UTC+ ушёл из видимой строки в её `title`), машина времени неба (`timeMachineHtml` + `wireTimeMachine`: ползунок «от рождения до сегодня», прогон 100 с с переключателем скорости ×1/×2/×3 (×2 = 75 с, ×3 = 50 с; выбор в `careerlab.skySpeed`), возврат ↺; ключевые кадры — `ensureSkyFrames` (~25 кадров из `/api/profiles/<id>/space`, кадр 0 — натальная карта из `p.sky` без запроса, кэш на профиль), `skyPoseAt` (интерполяция между кадрами; дуга разбирается по скорости сервера `speed` (°/сут, со знаком): планета, сменившая направление за интервал, не бежит назад по длинной дуге; у Солнца и Луны средняя скорость `AVG_SPEED`, у ASC/MC — дуга вперёд), `applySkyPose` (переставляет точки, горизонт и знак ℞), `birthPose`/`scenePose` (карта/ответ → поза, `scenePose` кладёт `speed` планет), `phaseOf` (фаза Луны по секторам элонгации — границы те же, что `core.birth.moon_phase_name`), `isoAddDays`/`ruDate` (дата кадра и подпись); при движении аспекты гаснут (класс `.travel`), подпись показывает дату), `houseOf` (номер whole-sign дома точки — то же правило, что `core/work_conditions._house_of`), `ensureSymbols`, `showWheelCard`, `gotoWheel` (плавный скролл к герою и вспышка карты: зовётся из блока «Небо» и из планет-ссылок в прогнозе), `planetLink` (названия планет в тексте прогноза → ссылки на карту; границы слова прописаны явно, потому что \b в JS не работает по кириллице), `renderTraits` (топ-3 в рамках — `.traitTopGrid`; засечка «твоя обычная мера» на полосе), `renderMatrix` (центр/комфорт/занятость в рамке, остальные ячейки приглушены), `renderSky` (ссылка «Показать на карте» к герою), `renderChinese`, `renderName`, `renderForecast`, `paintForecast`, `loadForecast`, `renderProfile` (порядок: герой → черты → прогноз → карточка `.layersCard` «Слои данных» с матрицей, небом, календарём и именем — открыта всегда, без сворачивания), `renderFamilyInviteBar` (плашка приглашения в семью для ребёнка), `card`, `mcell` |
| Портрет и типология | `renderPortrait` (раскладка согласованного прототипа: `ptDeck` — имя, три качества в рамках, кольцо согласованности, полоса тестов; `ptTestsBlock` — строки тестов в рамке с кнопками «Пройти»/«Результат»/«Заново» и сноска «что уже добавили тесты»; `ptQualitySky` — 12 качеств в рамке, три колонки, засечка значения по дате и ▲▼ сдвига; `ptSections` — разделы с «осью» слева (цвет по группе: accent/violet/lime/gold), «Что попробовать», «Темп и сила» (`#typologyBox`), стрелка «Откуда это» и дисклеймер в конце, три цветные кнопки выгрузки `#ptExpBrief`/`#ptExpFull`/`#ptExpTests`), `ptWireTests` (обработчики кнопок тестов и выгрузки), раннер `ptTestStart`/`ptRenderRunner`/`ptCommit`/`ptDecodeHtml`/`ptShowDecode` (прохождение через сервер: `POST /api/profiles/<id>/tests`, расшифровка `decode` приходит в ответе; банк — `ensurePtBank`, `ptAvailable`, `ptDone`, `ptIsAnswered` (какие тесты есть у человека, пройден ли он, есть ли ответ у вопроса), `PT_TESTS_META` — названия и «что даёт»), `ptPct`/`ptWord`/`ptFirst` (шкала 40–80, слова «ярко/умеренно/слабо»), `renderPortraitDetails` (стрелка «Откуда это»: пункты одним списком подблоков — `ptDetailBlock`), `invalidatePortraitCache`, `cacheLoad`/`cacheSave` (снимок портрета и типологии в localStorage: при F5 вкладка рисуется мгновенно из последнего снимка, а свежий ответ сверяется в фоне; ключ включает метку времени анкеты), `loadPortrait`, `loadTypology`, `renderTypology` (вердикт, топ-3 типа в рамках, остальные и пять признаков под стрелками); `traitRow`, `traitLine`, `axesBase`, `plainOf` — больше не рисуются (старая раскладка удалена) |
| Вкладки и профили | `paintView` (переключает `.on`/`.hidden`; звёздный фон виден на всех вкладках, «Портрет» — не исключение), `switchView`, `restoreView`, `clearViewParams` (стереть `?show=`/`?spaceArc=` из адреса после применения), `boot` (снимок профиля рисуется до первых запросов; glossary и список анкет грузятся параллельно, города — в фоне), `paintProfileSnapshot` (снимок анкеты в localStorage `careerlab.profileCache`: при F5 вкладка «Профиль» рисуется мгновенно из последнего снимка, а свежий ответ сверяется в фоне — тот же приём, что у портрета; `snapshotRendered` — id нарисованной анкеты, `selectProfile` по нему решает, перерисовывать ли страницу: при совпавшем saved_at — нет, только форма и селект), `selectProfile`, `openFamilyProfile`, `paintFamilyViewBar`, `loadPeople` |
| Семья: связь аккаунтов | `renderFamily` |
| Данные и удаление анкеты | `renderDanger` |
| Профессии | `initProfessions`, `filterProfessions`, `renderProfDirections` (блок «Твои направления»: полоса оценки направления + 3 примера профессии; плашка расхождения чтений `profDirSplit`), `renderDirMenu`, `closeDirMenu`, `applyDirFilter`, `dirColor`, `showProfModal`, `closeProfModal`, `loadProfTree`, `profTreeHtml`, `profWorkHtml` (блоки «Из чего состоит работа» и «Что нужно уметь»: деятельность и навыки из O*NET, названия по-русски с оригиналом; заголовки разведены с обязанностями из каталога), `loadProfConditions` (блок «Условия работы» в карточке: «совпало N из 12 шкал»), `renderProfMatches` (строка списка: словесная метка `scoreLabel` вместо процента, `PROF_PAGE` — первый экран, `profShowAll` — полный каталог за кнопкой), `scoreLabel` (пороги меток по шкале похожести), `scoreSource` («из чего сложилось» в карточке: доли формы и интересов), `groupProfMatches` (сворачивает дубли по полю group: карточка с «N названий одной профессии»), `loadProfCard` (детали карточки из `/api/professions/compare`: список приходит лёгким, `slim=1`), `clearProfCardCache` (кэш деталей живёт до смены анкеты или режима чтения), `profTitle` (английское название при не-русском языке: `name_en`), `condRowHtml` (строка шкалы условий в карточке), `profFamilyOf` (семейство профессии по ключевому слову), `paintCatalog` (чипы семейств: появляются сразу после выбора направления), `paintMatrixCareerNote` (блок «аркан занятости»: ведёт в карточку аркана на вкладке «Матрица»), `profileHasTests`, `profileHasInterests` (RIASEC — для подсказки), `profTestsParam` (параметр `tests=0/1` для запросов профессий), `paintProfToggle` (переключатель «как читать»), `scrollToProfResults` (Enter в поиске опускает экран к первому результату), `profHeroHtml` (карточка-герой первого экрана: первое совпадение крупно — эмодзи направления, имя, кольцо-шкала `ringSvg`, первая обязанность; обязанности в лёгком списке нет, поэтому тянет их вместе с деталями карточки и вставляет `profFillHeroDuty`), `scoreColor` (цвет метки по шкале похожести — те же пороги, что у `scoreLabel`; уровень — `scoreLv`), `tiltHero` (лёгкий 3D-наклон карточки за курсором), `profToast` (всплывающие сообщения вкладки), `dirEmoji`/`DIR_EMOJI` (эмодзи 21 направления — в строках списка и в меню) |
| Окно подтверждения | `askConfirm`, `askCheck`, `askClose` |
| Космос (ленивая загрузка) | `ensureCosmos` |
| Язык интерфейса | `initLangSwitch`, `updateLangBtn` |
| Утилиты | `apiFail`, `notify`, `download`, `track`, `campaignParams` (utm/ref из адреса для событий), `bindClickTracking`, `tip`, `initTooltips`, `g`, `syncTopbarHeight`, `esc` (полное экранирование текста), `shareApp` (кнопка «Поделиться приложением») |

`web/account.js` (~1430 строк, подключается после `app.js`; наружу — `window.Account`, конец файла зовёт `initTooltips` и `boot`):

| Область | Функции |
|---|---|
| Вход и регистрация | `showAuth`, `hideAuth`, `setAuthMode`, `ageFromDate`, `yearsWord`, `birthError`, `birthValue`, `paintParentBlock`, `refreshAuth` |
| Клетки кода (4 цифры) | `bindCodeBoxes`, `codeValue` |
| Аккаунт и блокировка | `renderAccount`, `renderBlocked`, `paintSlim` (левая колонка «Данные рождения» убрана у зарегистрированного: контент — одна колонка как в прототипе; колонка возвращается для кода, тарифов и новой анкеты; до загрузки анкет раннюю раскладку не снимает — иначе при F5 окно «Данные рождения» мелькает и схлопывается; блок кодов `#parentNote` вынесен из сайдбара в контент — ожидание кода не возвращает сайдбар), `dropEarlyLayout`, `startLive`, `refreshLive`, `paintFormPane` (свёртки формы больше нет: её прячет `.slim`; коды живут в контенте, не в сайдбаре); плашки «Тариф активен» над профилем нет (paintPlanBanner удалён по решению владельца — статус тарифа и так виден в шапке, `#planBadge`) |
| Гость | `renderGuest` (первый экран: форма данных рождения прямо на экране без общей рамки — как в прототипе, звёздный фон общий на все страницы, солнечная система справа, ниже блок «так это выглядит в приложении» со скриншотами, ещё ниже «что откроется после регистрации»; после «Показать профиль» — карточка профиля с анимированными полосами и форма регистрации), `guestShowcaseHtml` (блок со скриншотами реальных экранов: две колонки с лёгким наклоном — как в прототипе `.shots`, на мобильном одна колонка), `guestSolarHtml` (солнце + 8 планет на орбитах; вызывается и из renderHero в app.js — система в герое «Профиля»), `guestLocksHtml` (4 карточки-замка Портрет/Профессии/Матрица/Тесты), `animateGuestBars` (анимация полос профиля: случайные значения → оседание на финальные), `renderGuestResult` (профиль + тот же блок-замков под ним), `showGuestRegisterButton`, `paintGuestTabs` (скрывает вкладки Портрет/Профессии/Матрица/Тесты у гостя), «глазик» показа пароля — один слушатель клика на всём документе (поля есть и в `#authForm`, и в двух гостевых формах, которые перерисовываются, поэтому слушатель не на форме), кнопка `.pwToggle[data-pw]` |
| Тарифы и оплата | `loadPlans`, `openPlans`, `closePlans`, `paintPlansPick`, `paintPlansPay`, `paintPlansView`, `payPlansView`, `payChosenPlan`, `startCheckout`, `checkPaidOrder`, `startUpgrade` |

`web/admin.js` — консоль владельца (данные с `/api/admin/*`):

| Область | Функции |
|---|---|
| Загрузка и вход | `trySession`, `loadStats`, `loadOrders`, `loadBackups`, `loadAudit`, `showTab` (вкладки: `ADMIN_TABS`, сохранение в `careerlab.adminTab`; снимает ранний стиль из `admin_early.js`; каждая вкладка грузит только своё — при входе 1–3 запроса), `notify`, `askModal` (свой тост и диалог вместо нативных alert/confirm/prompt: `#toast`, `#modal`) |
| Обзор (первый экран) | `loadOverview`, `renderOverview` (точки статуса из `alerts` через `alertLevel`; блок «Нагрузка сервера» переехал сюда с удалённой вкладки «Сейчас»; плашка тревог, карточки `#ovCards`, сводки денег и людей, блоки ЮKassa и копий и блок «Тариф сервера» убраны по решению владельца; обзор обновляется сам раз в минуту), `alertLevel`, `worstLevel`, `setDot`, `ovRow` |
| Рисунок по вкладкам | `renderStats`, `renderMoney`, `renderBackups` (вместо общего render), `renderSources` («Откуда пришли» с подробностями: заходы, адреса «Других сайтов» из source_hosts, распаковка «Прямого захода» из direct_split; рисует `#sourcesBig` на вкладке «Люди»), `chart`, `cards`, `rows`, `barRows` |
| Показания сервера | `refreshLoad`, `renderLoad`, `loadBar`, `loadBarLeft` (блок на вкладке «Обзор»); блок «Тариф сервера» с кнопками смен удалён по решению владельца — тариф виден строкой в сводке «Сервер» обзора, смена и отметка оплаты остаются в `GET/POST /api/admin/hosting` |
| Посетители и статистика (вкладка «Люди») | `loadVisitors`, `renderVisitors` (страница строк `VIS_PAGE` + кнопка «показать ещё»; поиск с задержкой 180 мс), `rowVisitor` (User-Agent в подсказке строки), `rowVisitorDetail`, `toggleVisitorRow` (точечная вставка/удаление строки подробностей без перерисовки таблицы), `visCsv` (экспорт видимых строк в CSV), `visitorKey`, `visitorMatches`, `visitorSrc` (источник перехода — самая частая метка из `u.sources`), `sortVisitors` (числа — числами, даты — хронологически, пустые вниз; при равенстве порядок задаёт «Был», затем ключ; `KIND_RANK` группирует «Тип» по смыслу, `VIS_DESC_FIRST` — первый клик по числу и дате сверху вниз), `visSortValue`, `saveVisSort` (выбор столбца и направления в `localStorage`, переживает перезагрузку), `visTh`, `kindPill` |
| Платежи из кабинета ЮKassa | `loadPayments`, `renderPayments`, `payMethod`, `payPill`, `pollFresh` (опрос GET раз в секунду до 15 с до смены отметки времени снимка — вместо таймера) |
| Журнал действий (вкладка «Действия») | `renderAudit`, `refreshAudit`, `fillAuditFilter` (фильтр по типу действия — `#auditFilter`) |
| Почты подтверждений (вкладка «Люди», второй блок) | `loadEmails`, `renderEmails`, `purposeLabel` (своя почта / согласие родителя); данные — `/api/admin/emails`; поле поиска `#mailSearch` статичное в `admin.html` — перерисовывается только `#mailTable` |

`web/cosmos.js` (~3340 строк, всё внутри IIFE; наружу — `window.Cosmos = {open, close, onProfile, state: S, debug}`). Состояние — объект `S` (строки ~46–80):

| Область | Функции |
|---|---|
| Построение сцены | `initScene`, `buildSystem`, `buildStarField`, `buildConstellations`, `buildGalacticFlow`, `buildBirthMarks`, `buildSpaceLabels`, `buildZodiacBand`, `buildSkyDome`, `buildFire` |
| Координаты | `eclToScene`, `radecToVec`, `altaz`, `azaltToScene`, `vecToRadec`, `constellationRadec` |
| Камера и движение | `focusBody`, `frameEarth` (стартовый вид: Земля, Луна, точка рождения), `snapCamera`, `saveView`, `applyView` (вид переживает смену даты), `resetView`, `flyStep`, `startGlide`, `glideStep`, `capturePositions`, `panBy`, `releaseFocus`, `animate`, `spin` |
| Ввод мыши/клавиш | `bindPointer`, `pick`, `pickStar`, `bindCardActions` |
| Подписи | `updateLabels`, `updateSpaceLabels`, `labelEl`, `labelSprite`, `textTexture` |
| Карточки | `openBody`, `openConstellation`, `openStar`, `focusStar`, `openSign`, `openFlowCard`, `openFire`, `showCard`, `hideCard` |
| Панели и расчёт | `renderConsole`, `renderBodiesPanel`, `renderZodiacPanel`, `renderBirthPanel`, `renderCalcPanel`, `renderLegend` |
| Режимы и дата | `setMode`, `setModeUI`, `goToDate`, `syncDateInputs`, `onProfile`, `open`, `close`, `teardown`, `boot` |
| Данные | `ensureData`, `apiGet`, `loadTexture` |

## Новый API-роут — порядок

1. `app.py`: ветка в `Handler.do_GET` / `do_POST` / `do_DELETE`
   (соседние роуты искать `grep_search "/api/"`).
2. Ответ: `self._json(obj)`; ошибка: `self._json({"error": "текст"}, 400)`
   (или 403/404/401 — по смыслу).
3. Логика — в `core/...`, не в `app.py`: сервер только маршрутизирует.
4. Статическая страница: добавить в словарь `PAGES`.
5. Проверка: расширить `tools/check.py` или новый `tools/check_*.py`
   (каждая проверка поднимает свой сервер в отдельной папке данных).
6. **Обновить эту карту в том же коммите** — см. «Карта обновляется вместе
   с кодом».

## Карта обновляется вместе с кодом

Правило автоматическое: ни о чём напоминать не нужно — оно записано здесь,
а `AGENTS.md` читается в начале каждой сессии.

| Что добавили | Куда вписать в эту карту |
|---|---|
| Функцию в `core/...` | строку модуля в «Ключевые функции» (если функция публичная и точка входа) |
| Функцию в `web/app.js` / `web/account.js` / `web/cosmos.js` | нужную строку области в «Индекс JS-файлов» |
| Новый модуль или файл | строку в «Куда смотреть (якоря)» + в таблицу размеров, если файл больше ~1000 строк |
| Новый API-роут | «Новый API-роут — порядок», шаг 6 |
| Новую проверку `tools/check_*.py` | раздел «Проверки» и README |

Почему это важно: карта экономит время только пока она полна. Пропустили
функцию — в следующий раз она ищется grep'ом, то есть работа начинается
заново. `tools/check_agents.py` проверяет обратное (заявленное существует),
но не полноту — поэтому полноту держит это правило, а не проверка.

## Конвенции

- **Никаких pip-зависимостей в приложении** — только stdlib. Зависимости есть
  лишь для проверок (`requirements-dev.txt`: playwright, pillow, numpy).
- **Комментарии в коде — на русском**, как в существующих файлах.
- **Ход работы в чат не выводить.** Только результат и чем проверен;
  пересказ прочитанных файлов и запущенных команд время не экономит, а тратит.
- Форматирование задаёт `.editorconfig` (Python — 4 пробела, JS/CSS/HTML — 2);
  не перенастраивать отступы под себя.
- Перед коммитом автоматически гоняется `tools/smoke.py` (`.git/hooks/pre-commit`);
  обход — только осознанный: `git commit --no-verify`.
- В `web/` не хранить личных данных; демо-профиль — вымышленная «Анна».
- `data/` в git не попадает (исключения: `sky_stars.json`, `sky_lines.json`,
  `cities.json`, `cities_world.json`). Секреты — `env_server.bat` (в git нет).
- Ошибки API — `{"error": "текст"}` с кодом 400/403/404, текст человеческий.
- Расчёт всегда локальный, без интернета; сеть только для геокодинга
  неизвестных городов (Nominatim, `core/place.py`).
- Вёрстка одна на компьютер и телефон; тяжёлое (`three.min.js`, `cosmos.js`)
  грузится лениво через `ensureCosmos()` в `web/app.js`.
- `web/account.js` подключается **после** `app.js` и сам зовёт
  `initTooltips(); boot();` — в начале app.js его запуска нет. Порядок в
  `index.html` менять нельзя, иначе приложение не стартует.

## Проверки

Порядок по скорости: сначала быстрые, браузерные — только если менялся UI.
Не запускать долгие наборы «на всякий случай».

**Быстрые, секунды (по умолчанию после любой правки):**

```
python tools\smoke.py     # синтаксис + карта AGENTS.md + паспорт смысла + расчёт calc.py со сверкой чисел
```

Отдельно, если нужно:

```
python tools\check_symbols.py   # паспорт смысла: смыслы, оси, имена и тексты символов не разошлись
python -m py_compile app.py calc.py launcher.py (Get-ChildItem core\*.py).FullName
python calc.py --name Алексей --date 1989-11-18 --place Москва
```

**Браузерные, ~минута (только после правок в `web/`):**

```
python tools\smoke.py --ui tabs                    # быстрые + все вкладки
.venv\Scripts\python.exe tools\check.py matrix     # колесо арканов
.venv\Scripts\python.exe tools\check.py interact   # панель, простои отрисовки
.venv\Scripts\python.exe tools\check.py children   # 10 детей: формула и сервер
.venv\Scripts\python.exe tools\check.py speed      # бюджет ответа API и 304
```

Каждая проверка поднимает свой сервер в отдельной папке данных и порту —
рабочую базу и запущенный рядом сервер не трогает. Порт берётся свободный
(`_harness.free_port()`), поэтому наборы можно запускать параллельно; при
провале папка данных остаётся (путь печатается) — с уликами. Полный список
наборов и запуск всех одной командой:

```
.venv\Scripts\python.exe tools\check_all.py            # все быстрые
.venv\Scripts\python.exe tools\check_all.py --ui       # + браузерные
.venv\Scripts\python.exe tools\check_all.py --only auth,limits
```

Описание наборов — в README, раздел «Проверки». В VS Code то же самое в
меню задач (Ctrl+Shift+B): «Быстрая проверка», «Быстрая проверка + вкладки»,
«Запуск сервера» — `.vscode/tasks.json`.

**Тарифы, согласие родителя, детские тесты:**

```
.venv\Scripts\python.exe tools\check_upgrade.py        # доплата adult → family, напоминание о продлении
.venv\Scripts\python.exe tools\check_parent_email.py   # смена почты родителя, лимит подбора кодов (5 попыток, час), лимит перевыпуска письма, реестр пар аккаунт+адрес, одноразовые домены
.venv\Scripts\python.exe tools\check_kid_tests.py      # наборы по возрасту, карточки 1–4 класса
.venv\Scripts\python.exe tools\check_pay_ui.py         # путь оплаты в браузере: профиль с плашкой, отмена без ожидания
.venv\Scripts\python.exe tools\check_family.py         # связь аккаунтов семьи, вкладка «Тарифы»
.venv\Scripts\python.exe tools\check_ux.py             # понятность: подсказка цифры, «зачем» на тестах, стрелка «ещё», страница /kuda
.venv\Scripts\python.exe tools\check_layout_jump.py    # скачок раскладки при F5: ширина .layout до и после JS (ранний стиль vs финальная раскладка)
.venv\Scripts\python.exe tools\check_refresh.py        # обновление страницы (F5): состояния × вкладки без вспышек и прыжков
.venv\Scripts\python.exe tools\check_arcana_link.py    # связка «Матрица ↔ Профессии»: словари направлений = таблица, карточка и блок видят аркан
.venv\Scripts\python.exe tools\check_algorithm.py      # ALGORITHM.md не разошёлся с кодом: числа, веса, версия черт, символы, тесты, пути
.venv\Scripts\python.exe tools\check_directions.py     # направление — по типовому вектору (не максимум по профессиям), условия вне процента
.venv\Scripts\python.exe tools\check_match_stability.py # рейтинг при шуме ответов теста (±1) и «дата против тестов»: набор держится, порядок плывёт
.venv\Scripts\python.exe tools\check_groups.py          # группы дублей профессий: состав, свёртка подбора, `grouped=1`
.venv\Scripts\python.exe tools\check_steps.py           # первый шаг по возрасту (школьнику — попробовать, взрослому — переложить опыт), «что попробовать» (4–5 шагов от осей) и расхождение «дата против ответов»
.venv\Scripts\python.exe tools\check_payload.py        # лёгкий список профессий (slim) и оговорка при расхождении слоёв
.venv\Scripts\python.exe tools\check_list_ui.py        # подача списка: метки вместо процентов, первый экран, «из чего сложилось»
.venv\Scripts\python.exe tools\check_compare.py        # сравнение «без тестов / с тестами» в портрете: обе стороны, дельты по осям, строки смысла
.venv\Scripts\python.exe tools\check_export.py         # выгрузка: страницы печати A4 (структура, данные из расчёта, детерминизм, полнота разделов) и пакет xlsx, кнопки внизу портрета
.venv\Scripts\python.exe tools\check_alerts.py         # первый экран консоли: тревоги, истекающие тарифы, заказы
.venv\Scripts\python.exe tools\check_payments.py       # разбор вебхука, комиссия и тестовые платежи, события воронки
.venv\Scripts\python.exe tools\check_beget.py          # кабинет Beget: тариф, цена, баланс, диск, сверка цены
.venv\Scripts\python.exe tools\check_admin.py          # консоль в браузере: обзор, комиссия, фильтр взрослых и детей
```

`smoke.py` сверяет карту с кодом (`tools/check_agents.py`): каждое имя функции
и каждый путь из этого файла обязаны существовать. Переименовали функцию и не
поправили карту — smoke упадёт и покажет, где расхождение. Поэтому карту
правят вместе с кодом, а не «потом».

**Перед коммитом** (то же проверяет `.git/hooks/pre-commit`):

1. `python tools\smoke.py` — зелёный;
2. менялся UI (`web/`) → `python tools\smoke.py --ui tabs`;
3. `AGENTS.md` и README отражают правку (новый роут, модуль, проверка).

**Деплой** — одной командой с Windows:

```
.\deploy\deploy.ps1            # push → pull на сервере → update.sh → smoke → проверка https
.\deploy\deploy.ps1 -DryRun    # показать шаги, ничего не менять
```

## Правила, о которых легко забыть

### Ловушки из аудита (AUDIT.md) — проверить перед правкой в этих местах

- **id профиля непредсказуем, но проверка «анкета уже сохранена» — вне
  транзакции.** `slugify` добавляет случайный суффикс (`secrets.token_hex(4)`,
  AUDIT Б1), поэтому проверка ищет анкету того же человека по префиксу имени
  и даты: `storage.find_profile_by_person` (POST `/api/profiles`, 403 `locked`).
  Проверка и запись по-прежнему не в одной транзакции: при правке
  `/api/profiles` не сломать атомарность — owner ставится через `DO NOTHING`
  (`core/db.py`). Полное описание — AUDIT.md, находки Б1/Д1.
- **Нет лимита длины** имени/места (`profile.validate` проверяет только
  непустоту): мегабайтная строка уходит в БД и в pid. У `users.name` обрезка
  `[:60]` есть, у профилей — нет. AUDIT.md Б2/Л3.
- **`/api/cosmos` без анкеты** (`app.py:1328`) парсит lat/lon/utc без проверки
  диапазонов и запускает дорогой расчёт на каждый ключ — прикладного лимита нет.
  AUDIT.md Б3.
- **Токен сброса пароля в URL** (`api_auth.py:475`) попадает в access-лог nginx
  (`deploy/nginx.conf:174`). AUDIT.md Б4.
- **Пустой город молча подставляется как «Москва»** (`web/app.js:2426`,
  `web/account.js:604`) — пользователь не знает о подмене. AUDIT.md Л1.
- **Число профессий захардкожено и разошлось**: `web/app.js:2715` («1129»)
  против «1134» в `account.js`. Сервер умеет подставлять (`count_phrase`,
  `__PROF_COUNT__`) — в JS-текстах это правило нарушено. AUDIT.md А2.
- **`/api/professions/match`, `/api/cities`, `/api/glossary`, `/api/countries`**
  отдают `no-store` без ETag — пересчёт/перекачка на каждый заход. У портрета
  и типологии кэш уже есть — брать за образец. AUDIT.md П1/П3/П8.
- **`_build_adjacency`** (`professions.py:7406`) строится в потоке первого
  запроса (~2 с) — первый клик «дерево роста» после старта висит. AUDIT.md П5.

### Базовые правила

- Колесо матрицы статично: за секунду покоя ни одной перерисовки (флаг `dirty`).
- В свёртке матрицы складываются **уже свёрнутые** числа; вычитания 22 нет.
- Обязанности и карьерный путь в карточке профессии берутся **по роли из
  названия**, а не по направлению: `ROLE_DUTIES` / `ROLE_PATHS` (808 и 817
  ключей) важнее `DUTIES_BY_DIRECTION`. Причина: один управленческий набор
  стоял у 85 разных профессий — «Event-менеджер» и «Начальник рудника»
  рассказывали одно и то же, а у «Телохранителя» и «Оператора аттракциона»
  был одинаковый рост (оба брали `CAREER_PATHS[direction]`). Ключ ищется по
  границе слова (`_role_hit`), чтобы «руководитель» не попадал в «водитель»,
  а «культурологии» — в «уролог»; ключ с «+» в начале ловится и после
  дефиса («врач-кардиолог»); ключ приводится к нижнему регистру, иначе
  «инженер КИПиА» молча не совпадал бы с названием.
  **Порядок в списке не решает**: общие ключи вынесены в `ROLE_BROAD_KEYS`
  («руководител», «врач», «учитель», «инженер», «оператор», «техник»,
  «+менеджер»…) и срабатывают только если уточняющий не подошёл — иначе
  «руководител» затирал бы «руководителя лаборатории» и все отделы, а
  «врач» — «врача-кардиолога». Уточняющий ключ пишите **фразой из названия**
  («геолог / горный инженер», а не «геолог»), иначе он перехватит смежную
  роль. Новая профессия с новой ролью — добавьте строку в `ROLE_DUTIES` /
  `ROLE_PATHS`, иначе сработает шаблон направления. Пять сценческих ролей
  (юморист, клоун, озвучание, фокусник, каскадёр) добавлены вручную: O*NET-кода
  у них нет, поэтому блока занятий в карточке нет — как у «Актёра» и «Художника»,
  а векторы осей написаны по смыслу роли, а не шаблоном направления.
  Сейчас на 1134 профессии 663 разных наборов обязанностей (было 67).
  **Запасной вариант остаётся**: профессия без ключа в `ROLE_DUTIES` берёт
  обязанности из записи направления (`DUTIES_BY_DIRECTION`), а профессия без
  ключа в `ROLE_PATHS` — рост по формуле названия («Младший X → Старший X →
  Руководитель направления»). Это принято как есть и описано в `ALGORITHM.md`;
  убирать запасной вариант без отдельного решения — значит оставить часть
  карточек пустыми. Сейчас шаблон направления не срабатывает ни на одной из
  1134, но `DUTIES_BY_DIRECTION` не удалять: он нужен для новых записей
  каталога. Сейчас путь по роли есть у всех 1134 профессии (817 ключей
  `ROLE_PATHS`); формула осталась в `_profession_path` как запасной путь, но
  на текущем каталоге не срабатывает ни на одной.
  **Набор пишется по O*NET-профилю, а не по русскому названию**: перед
  вставкой ключа сверяйте `name_en` и `onet_code` профессии. После переписи
  так нашлись четыре расхождения: «Копровщик» — это Pile-Driver Operators
  (забивка свай), а не сварка каркасов; «Лекальщик по металлу» и «по дереву» —
  Patternmakers (литейные модели), а не покраска лаком; «Ортоптист» —
  Orthoptists (бинокулярное зрение, косоглазие), а не подбор линз.
  **Откуда набор — видно из поля `duties_source`** (П16): `role` (роль),
  `catalog` (своя запись каталога), `direction` (шаблон направления).
  Карточка (`showProfModal` в `web/app.js`) подписывает блок по нему:
  «Что делаете каждый день» только у роли, иначе — «Что обычно делают в
  такой сфере». Шаблон направления выдавать за описание конкретной работы
  нельзя, поэтому подпись одна для `catalog` и `direction`. Перепись —
  `tools/role_audit.py` (сколько в каждой группе, список беспризорных по
  направлениям); сейчас `role` 1080, `catalog` 54 (у всех свои наборы),
  `direction` 0 — шаблон направления больше не срабатывает ни на одной из
  1134 (было 185; закрыты волны 1–6 — `tools/make_role_drafts.py --wave 1…6`).
  Поле отдаётся в полном формате (`match`, `match_by_name`) и проверяется в
  `tools/check_payload.py`.
- Условия работы (`core/work_conditions.py`) считаются по **всем 12 домам**, а
  не по трём: раньше участвовали только 10, 2 и 6, и человек с сильным 7 домом
  (клиенты, договоры) или 9 домом (обучение, смысл) получал такую же картину,
  как все. Вес дома — по его смыслу для работы (`HOUSE_WEIGHTS`), планета в
  доме даёт половину веса своего дома, управитель дома 1/2/6/7/10 — 0.4.
  **Символьные слои режутся вдвое при наличии якорей Шейна** (`symbol_scale`):
  иначе 12 домов и 8 планет перекрывали бы измеренные черты, а роли слоёв
  закреплены обратным образом (тесты — коррекция, символы — направление).
  Число имени берётся свёрнутым (`name.stats.total_r`), а не сырой суммой
  букв: по сырой сумме ключ `name_number_287` не находился и слой молча не
  работал. ASC ближе 3° к границе знака → `_asc_unstable`, вес личного слоя
  (ASC, 1 дом) делится надвое: `sky_sensitivity` как порог не годится, на шаге
  ±1 час ASC уходит на два знака почти у всех.
- **Условия работы в процент подбора не входят.** Раньше смешивались через
  `blend_with_base` (λ = 0.25 × confidence), и у 645 из 1194 профессий
  разметка по названию правила тем же числом, которое человек читает как
  измерение. Теперь `match` считает только оси + RIASEC, а условия — описание
  среды в карточке: «совпало N из 12 шкал» (`matched_scales`, порог
  `CONDITION_MATCH_DIFF` = 15) и полосы «профессия / вы».
- **Направление оценивается по типовому вектору** (`directions_match` по
  `DIRECTION_AXES`), а не максимумом по профессиям: максимум растёт с числом
  профессий в направлении (267 инженерных против 12 «красоты») и перекашивал
  меню. Оценка направления в интерфейсе — полоса без числа (`#profDirections`,
  `.dirBar`); `profDirBest` из `web/app.js` убран. Проверка —
  `tools/check_directions.py`.
- **id направления ≠ его название.** `hospitality` означает «услуги
  населению» (O*NET-группа 39) и с П17 называется «Туризм и сфера услуг»:
  в рубрике не только гостиницы, но и клининг, выгул, похоронное, досуг.
  id не переименовываем — он в `DIRECTION_AXES`, в `_professions_gen.py`,
  в `_professions_onet.py` и в сохранённом `profDir` интерфейса. Название
  живёт в трёх местах и обязано совпадать: `DIRECTIONS` (`core/professions.py`),
  `ARCANA_DIRECTIONS` (`core/traits.py`, аркан 21) и таблица
  `web/matrica-professii.html`; сверяет `tools/check_arcana_link.py`.
- Из O*NET берутся **только шкала IM** (важность элемента для профессии): в тех
  же файлах лежат LQ (уровень у работающих) и CR (нужно ли), и без отбора один
  элемент приходил в топ дважды — «Monitoring» и «Social Perceptiveness»
  повторялись. Оценки с `Recommend Suppress = Y` не берутся: база сама говорит,
  что оценка ненадёжна. Соседние профессии — только `Primary-Short`:
  `Supplemental` значит «иногда пересекаются», и в карточке они выглядели бы
  как синонимы. Соседи идут в дереве отдельным ключом `next`, а не в
  `lateral`: `lateral` — роли того же направления, и подмешать туда смежную
  профессию из другой сферы было бы подменой. В карточке показываются только
  деятельность и навыки; способности и знания не показываются — «Far Vision»
  человек читает как диагноз, а не как описание работы.
- Статус «оплачено» ставит сервер только после перепроверки платежа в ЮKassa.
  Если уведомление не дошло, заказ подтверждает `GET /api/orders/<id>`:
  статус переспрашивается у платёжной системы (`payments.fetch_payment`),
  поэтому доступ открывается и без вебхука — экран возврата не «зависает».
- Портрет и типология кэшируются (`core/cache.py`) по `updated_at` анкеты;
  повторный запрос отдаёт 304. Меняли формулу — поднять `CACHE_VERSION`.
- Анкета хранит готовые `traits`, поэтому смена весов слоёв на сохранённых
  анкетах сама по себе не действует. Метка `core/traits.TRAITS_VERSION` и поле
  `traits_v` в анкете: при запуске `storage.migrate_traits()` пересчитывает
  traits старых анкет через `profile.recompute_traits` (небо, матрицу и имя не
  трогает) и проставляет `traits_v`, поэтому миграция идемпотентна. Меняли
  веса или формулу согласованности — поднимите `TRAITS_VERSION`, иначе старые
  анкеты покажут прежнюю сводку. Пересчёт задевает `saved_at`, значит кэш
  расчётов сбросится сам. Согласованность (`agreement` осей и `confidence`)
  считается по разбросу **с учётом весов слоёв** (`(v − mean)·w`, тесты ×0.25):
  один тестовый выброс больше не обваливает ось, как при невзвешенном
  `max − min`; `min`/`max`/`spread` остаются фактическими значениями слоёв
  для текста «где данные расходятся».
- Версия 7 (`TRAITS_VERSION = 7`):
  * **Мёртвый слой B-ac убран.** Теста B-ac нет в банке (`core/tests.py`),
    фронт его не отправляет, а поле `bac` подставлялось только демо-анкетой
    (`_default_profile`) — то есть у демо-профиля был слой, которого у живого
    человека не бывает, и оси двух анкет сравнивать было нельзя. Убраны
    `TEST_BAC_TRAITS`, поле в анкете, тексты в `glossary.BAC`.
  * **Обучаемость разошлена.** В оси шло сводное `score` = точность·0,7 +
    скорость·0,3, и «быстро и точно» с «медленно и с ошибками» при равном
    score выглядели бы одинаково. Теперь `learning_to_axes`: точность даёт
    `learning` и `detail`, скорость — `autonomy`.
  * **Аспекты вошли в оси.** Раньше они считались только для условий
    работы, и профиль человека не знал про квадрат Солнце–Марс. Расчёт
    вынесен в `core.birth.aspects` / `aspect_balance` — один на проект,
    свой второй список углов в `work_conditions` означал бы, что одна и та
    же карта иногда «напряжённая», а иногда нет. Делители нормировки —
    реальный диапазон на 12 точках (66 пар): 12 напряжённых и 16
    гармоничных аспектов дают максимум; старый делитель на 5 (он был для
    восьми точек) упирал гармонию в 1.0 почти у всех.
  * **Ветвь часа рождения** (`birth.hour_branch_of`, ключ `chinese["hour_branch"]`)
    — четвёртый столп, который анкета считала и выбрасывала. Слой «час» весит
    0.10 (`HOUR_BRANCH_WEIGHT`): это тот же список из 12 животных, что и у
    года, но другой символ (год — склад, час — ритм суток), и без малого
    веса час рождения удваивал бы вклад животного года.
- Версия 5 (`TRAITS_VERSION = 5`) закрыла находки аудита алгоритмов:
  * **Слой «матрица» без двойного учёта.** `talents[0]` — это `day`, а
    `ancestral.father_female` — это `money`: обе точки уже были в основном
    списке, но добавлялись повторно (у части анкет 14 вхождений вместо 7
    уникальных). Теперь talents берётся со второго элемента, `father_female`
    пропускается.
  * **Китайский год по времени и поясу.** `birth.chinese(d, hh, mm, utc)`
    переводит дату рождения в Пекин (UTC+8); без времени и пояса (дата на
    небе) — по переданной дате. `recompute_traits` пересчитывает год всегда
    при наличии даты — иначе старые анкеты в начале года показывали бы
    прежнего животное/стихию.
  * **Скорость обучаемости.** В `score_learning` скорость раньше всегда была
    50: `_pct(per_item, 25, 4)` при `hi <= lo` возвращает 50, и ветка
    «быстро и точно» в портрете была недостижима. Теперь `_speed_pct`: 4 с на
    задачу — 100, 25 с и больше — 0. `storage.migrate_traits` пересчитывает
    сохранённый `learning` по `correct`/`total`/`seconds` через
    `tests.rescore_learning` (ответы в анкете не хранились и не нужны).
  * **Типология по честным нулям.** В `core/typology.py` убран фильтр `if v`
    в `_mean` и списках `*_measured`: RIASEC=0 — настоящий ответ («все
    ответы 1»), а не пропуск; раньше ноль выпадал и превращался в 50.
- Секции портрета с оценками («С кем легче работать», «Как ты учишься»)
  сравнивают ось с **личным средним** человека (`_personal_mean`), а не с
  абстрактной нормой: символические слои дают всем похожий уровень 60–80,
  и абсолютный порог проходили все — текст схлопывался у людей с разной
  датой рождения. Подбор профессий сравнивает **форму** профиля
  (`_centered_cos` в `core/professions.py`): из осей человека вычитается его
  личное среднее по всем 12, из требований профессии — её личное среднее
  только по **заполненным** осям; шкала линейная: `_SIM_SPAN` = 1,0,
  потолок `_SIM_MAX` = 97 (косинус −1…+1 → 0…97 %, 0 — нейтрально, один
  процент = одна разница похожести на всём диапазоне). Раньше вычиталось
  среднее по каталогу, но у людей все оси выше него — и у всех побеждали
  профессии «сильные по всем осям» (Архитектор ПО, Прораб): у миши, Ольги и
  Валерия топ совпадал. Незаполненные оси профессии больше не подставляются
  нейтральными 50: после центрирования они читались как «требования ниже
  среднего» (у Светланы наверх лезли «Бровист» и «Визажист»); теперь
  сравниваются только заданные оси, а к положительному косинусу применяется
  мягкий штраф 0,85 + 0,15·доля заполненных осей (с 6 осями из 12 — 0,925;
  отрицательный не штрафуется, иначе процент завышался). Жёсткий штраф
  (корень из доли) занижал профессии с 5–7 осями и поднимал «средние»
  шаблоны. Растяжка была ±0,8 — всё выше 0,8 показывалось как 100 %, и у
  человека набегало по 16 профессий «со 100 %»; теперь шкала честная, а
  100 % не показывается вовсе.
  **50 % — нейтрально, а не «половина»:** косинус 0 значит «профиль не
  похож на требования и не противоположен им». Рядом с числом словесной
  метки нет — её роль в списке выполняет `scoreLabel` (см. П3 ниже);
  смысл объясняют подсказка `title` у карточки и текст на странице
  «Профессии» («50 % — нейтрально, а не „половина подходит“», «100 % не
  бывает: максимум 97 %»). В модалке профессии слово — «похожесть», а не
  «совпадение».
  **Порядок внутри топ-20 — не рейтинг важности:** при шатании ответов теста
  на ±1 балл набор топ-20 держится (17–20 из 20, разброс процента ≤ 1 балл,
  лидер не меняется), а вот позиции плывут — на месте остаётся 2–7 из 20,
  между чтениями «по дате» и «с тестами» 1–2 из 20. Поэтому в списке
  показывается немного позиций и **полоса вместо процента** (П3, П9);
  числа и пороги — `ALGORITHM.md` («Устойчивость рейтинга»), проверка
  `tools/check_match_stability.py`.
  **Дубли в каталоге — это названия, а не оси (П6).** Одна и та же профессия
  записана разными словами («Frontend-разработчик» и «Программист-разработчик
  (Frontend)», «iOS-разработчик» + «Android-разработчик» + «Мобильный
  разработчик»), и человек читал её дважды. Ось как признак дубля не годится:
  `_fill_axes` дополняет оси из базового вектора направления, поэтому у 210 пар
  внутри одной роли косинус равен ровно 1,0. Список склеек — ручной и
  утверждённый владельцем (`FORCE_GROUPS` в `tools/make_profession_groups.py`,
  сейчас 8 групп и 17 профессий); оси работают только как отсекающий стопор
  (`AXIS_COS` 0.85 — пара про охрану труда им и отброшена). **Новую склейку не
  добавляют «по похожести»:** добавляется имя в `FORCE_GROUPS`, перегенерируется
  `core/_profession_groups.py` (`--write`) и проверяется `tools/check_groups.py`.
  Подбор отдаёт группе каноническое имя в поле `group`, а `/api/professions/
  match?grouped=1` — компактный список групп; в интерфейсе дубли сворачиваются
  в одну карточку с «N названий», процент — у лучшего члена.
  **С чего начать по возрасту (П7): возраст — горизонт, а не фильтр.** В скоринг
  он не входит и не должен (проверка `check_steps.py`: при одинаковых осях и
  разной дате рождения подбор совпадает). В портрете есть раздел «С чего начать»
  (`core/steps.py`, группа `career`): школьнику — «попробуй в этом году»
  (шаги из `typology.KID_STEPS` — тот же список, что в «Темп и сила», плюс
  `YEAR_NOTE` про год: 9 класс — 10 или колледж, 11 — экзамены), взрослому —
  «как переложить имеющийся опыт» (`PORTABLE` — что переносится по осям).
  Слова «поздно» в текстах нет и быть не должно. Дубль «что сделать в этом
  году» из `kid_notes` убран — блок один.
  **Расхождение «дата против ответов» (П8): показывать, а не прятать.**
  `directions_divergence` сравнивает топ-3 направлений в двух чтениях
  (`directions_match(prof, False)` и `True`) и возвращает None, если тестов
  нет или топ-3 совпали; иначе — лидеры и тройки обоих чтений с готовым
  текстом: «По дате рождения первым идёт X, а по твоим ответам — Y. Если Y
  ближе, верь ответам: они про тебя сейчас». Поле приходит в
  `/api/professions/match` (и в `grouped=1`), плашка `profDirSplit` рисуется
  в блоке «Твои направления». Проверка — `tools/check_steps.py`.
  **Список профессий лёгкий, детали — по запросу (П11).** `match(...,
  slim=True)` отдаёт строку только из `LIST_FIELDS` (`name`, `name_en`,
  `group`, `direction`, `direction_name`, `score`); `slim=1` — параметр
  `/api/professions/match`, по умолчанию формат прежний, поэтому выгрузка,
  проверки и `freeze_baseline.py` не сломались. Размер ответа на весь
  каталог: 1161 КБ → 269 КБ. Карточка берёт детали из
  `/api/professions/compare` (`loadProfCard`, 2,6 КБ на профессию) и
  запоминает их; кэш сбрасывается при смене анкеты и режима чтения
  (`clearProfCardCache`). Из списка убраны чипы топ-5 осей и подпись
  «оси=…% · ри=…%»: это требования профессии, им место в карточке.
  **Время подбора не изменилось** (445 → ~430 мс) — это косинусы по 1134
  профессиям, а не JSON; экономия в трафике и памяти вкладки. Ускорение
  было бы только от кэша подбора (`core/cache.py`) — отдельное решение.
  **Согласованность слоёв видна в выдаче (П10).** `match_response` — одно
  место, где решается «сколько строк и с какой оговоркой»: при `agreement`
  ниже `AGREEMENT_LOW` (70) лёгкий список режется до `SHORT_LIMIT` (10),
  полный — нет (выгрузке нужны все профессии). Порог — из реальных анкет:
  согласованность лежит в 60…91, медиана ~89; 70 значит средний взвешенный
  разброс осей 30 баллов, то есть случаи, где слои расходятся заметно
  сильнее большинства. В ответе поля `agreement` и `agreement_low`, в
  интерфейсе — плашка `.profAgreement`: список короткий, это гипотеза.
  Проверка — `tools/check_payload.py`.
  **В списке — метка и полоса, число живёт в карточке (П3).** Замер П12
  показал: набор топ-20 держится при шатании ответов теста (17–20 из 20),
  но разброс процента — до 1 балла, а между чтениями «по дате» и «с
  тестами» — до 7, и позиция 1 меняется местами с 17. Число такого
  разброса не выдерживает, поэтому `renderProfMatches` рисует
  `scoreLabel(m.score)` («очень близко / близко / нейтрально / скорее не
  про тебя») и полосу; точное число осталось в подсказке карточки и в
  модалке. Пороги меток — по шкале похожести (80 / 65 / 50 / 0), а не по
  рангу: 50 — нейтрально, потолок 97. В карточке — `scoreSource`: из чего
  сложился процент (доля формы и доля интересов). **Доли — в процентах
  подбора, не веса слоёв анкеты:** смешать шкалы значило бы сказать
  человеку, что тесты почти не важны (там символы 1.0, тесты 0.25).
  **Первый экран — начало списка (П9):** `PROF_PAGE = 10` карточек и
  кнопка «Показать все N». Раскрытие сбрасывается при смене анкеты,
  направления, поиска и режима чтения — «показать все» относилось к
  прежнему срезу. Проверка — `tools/check_list_ui.py`.
  **Каталог заполнен до 12 осей у всех 1134 профессии:** `_fill_axes`
  при сборке каталога дополняет недостающие оси базовым профилем направления
  (`DIRECTION_AXES` — у стройки physical 70, у бухгалтерии detail 85, у
  соцработы empathy 85), а `AXIS_OVERRIDES` точечно правит явные ошибки
  каталога (у «Прораба» physical было 35 — теперь 65). Явно заданные оси
  профессии не трогаются. До заполнения у 219 профессий было 6 осей, у 186 —
  7, и «Прораб» с physical 35 совпадал с человеком на 100 % по несуществующим
  требованиям. RIASEC-составляющая считается **по одному правилу для всех**:
  `_fill_riasec` при сборке каталога дополняет неполный RIASEC профессии
  из её осей (та же связь ось → шкала, `AXIS_TO_RIASEC`), где оси нет —
  нейтральные 50; явные шкалы не трогаются. Раньше у 176 профессий было
  2–3 шкалы, и они выпадали из RIASEC-составляющей — проценты были
  несравнимы. Проверка «≥4 шкалы» (`_RIASEC_MIN_FILLED`) оставлена как
  защита от пустого RIASEC (тогда итог только по осям, `riasec_score = None`).
  `RIASEC_TEST_KEYS` включает и `riasec_k0` (младший набор 1–4 класса).
- `/api/tests` отдаётся с `no-cache` и ETag: банк зависит от того, кто
  смотрит (гость — весь, школьнику — только его набор). `max-age` здесь
  показывал ребёнку гостевой банк из кэша браузера.
- Доплата adult → family меняет только тариф: срок не продлевается
  (`accounts.upgrade_plan`), и вебхук по заказу с `upgrade` не зовёт `grant_plan`.
- Цены и подписи кнопок оплаты берутся из `GET /api/plans` (одно место —
  `billing.PLANS`): окно тарифов в приложении и `/prices` не должны
  разойтись. Выбор тарифа в окне — `openPlans/prefer`, оплата — `payChosenPlan`.
  Школьный тариф виден всем: школьнику — выбираемой карточкой, взрослому —
  с пометкой «только до 18 лет» и без выбора (сервер его не выдаст);
  в профиле и плашке тарифа он подписан «бесплатно до 18 лет».
  Цена в статичном HTML пишется меткой `__PRICE_ADULT__` / `__PERMONTH_ADULT__`
  (заполняет `_inject_prices`), а не числом: на `/kuda` число разойтись с
  витриной, особенно при `KL_TEST_PRICE=1`.
- Число профессий в текстах страниц пишется меткой `__PROF_COUNT__`
  («1134 профессии»), `__PROF_COUNT_DAT__` («…профессиям»),
  `__PROF_COUNT_INS__` («…профессиями») — подставляет `app.py` из
  `professions.count_phrase()`, а не цифрой в вёрстке: каталог правят
  (слияние дублей, новые роли), и зашитое число расходилось с тем, что
  человек видит в подборе. Число каталога входит в ETag страницы, поэтому
  после правки каталога браузер получает страницу заново.
- **Шапка и подвал у статических страниц — общие, разметка живёт в `app.py`.**
  В файлах страниц вместо них стоят метки `__SITE_TOP__` и `__SITE_FOOT__`;
  собирает их `_site_top` / `_site_foot`, подставляет `_inject_chrome`. Раньше
  у `/about` и `/prices` была своя шапка — точка вместо эмблемы, три-пять
  ссылок вместо вкладок приложения и свой подвал, — и переход «О проекте»
  выглядел уходом на другой сайт. Правила:
  * вкладку добавляем в `_SITE_TABS` один раз, а не в двенадцать файлов;
    она ведёт в приложение (`/?show=<вкладка>`), потому что на статической
    странице нет приложения, которое обработало бы кнопку;
  * «Тарифы» ведут в `/?show=plans`, а не на `/prices`: человек, читающий
    `/about`, ждёт кнопку оплаты, а не ещё одной текстовой страницы. Сам
    `/prices` остаётся в подвале — это поисковая страница, ей нужен свой адрес;
  * активная вкладка — в `_SITE_ACTIVE` по **адресу без `.html`** (`/about`):
    в `do_GET` `path` к моменту подстановки уже заменён через `PAGES`, поэтому
    хром берёт `url_path`;
  * отпечаток хрома `_CHROME_STAMP` входит в ETag: шапку подставляет сервер,
    файл на диске не меняется, и без метки правка вкладок осталась бы невидимой
    (браузер получил бы 304 со старой шапкой);
  * `web/style.css` при этом не расширяем: у логотипа-ссылки единственное
    правило `a.brand`, остальное переиспользуется из классов приложения.
- На `/kuda` (файл `web/faq.html`), `/matrica-professii`
  (`web/matrica-professii.html`) и четырёх новых поисковых страницах
  (`/kuda-9-klass`, `/kuda-11-klass`, `/professii-dlya-introvertov`,
  `/smena-professii`) вопросы в разметке `FAQPage` обязаны совпадать по
  тексту и порядку с видимыми `<summary>`: поисковик строит сниппет из
  разметки, и расхождение с тем, что видит человек, — обман.
  Аккордеон — в `web/faq.js`, отдельным файлом: CSP не пропускает
  inline-скрипты, а новый файл обязан быть в `_ASSET_FILES` в `app.py`.
- Лендинг под рекламу `/landing` (`web/landing.html`, маршрут в `PAGES`) — короткий
  оффер для Директа: шаги, бейджи, цены, два скриншота результата (`web/img/
  demo-portrait.jpg`, `demo-professions.jpg`, блок `.lpShots`) и FAQ. Цены —
  метками `__PRICE_ADULT__` / `__PRICE_FAMILY__`, вопросы `FAQPage` совпадают с
  видимыми `<summary>`. Поисковые `/kuda` и `/matrica-professii` остаются
  отдельными: их тексты сюда не дублируем.
- Таблица 22 арканов на `/matrica-professii` собрана из тех же данных, что и
  расчёт: `core.symbols.ARCANA` (паспорт смысла: имя, подпись, смысл, оси),
  его срез `core.birth.ARCANA` (имя и подпись) и `core.traits.ARCANA_TRAITS`
  (сильные стороны) и `core.professions.match` с `_NEUTRAL` для незаполненных
  осей. Меняли оси или каталог — пересобирайте строки, иначе страница начнёт
  расходиться с приложением. Проценты в таблице не показываются: они считаются
  по всему профилю, а не по одному аркану.
- Смыслы и числа символов — в одном месте: `core/symbols.py` (смысл словами →
  оси → «почему»). `core/traits.py` держит только срез
  (`ARCANA_TRAITS`, `SIGN_TRAITS`, `MOON_PHASE_TRAITS`, `PLANET_TRAITS`,
  `ANIMAL_TRAITS`, `ELEMENT_TRAITS`, `YINYANG_TRAITS`, `SEASON_TRAITS`,
  `NAME_NUMBER_TRAITS` = `s["axes"]`), `core/birth.ARCANA` — имя и подпись,
  `core/portrait.ZODIAC_LEAD` / `ANIMAL_LEAD` — подводки портрета (собираются
  из `meaning` паспорта, второй раз текст знака или животного не пишут),
  `core/glossary.py` — тексты. Меняли смысл или оси — правьте паспорт;
  `tools/check_symbols.py` (запускается в `smoke.py`) сверяет, что таблицы,
  имена и тексты не разошлись, и что каждый слой покрыт (22 аркана, 12 знаков,
  8 фаз, 8 планет, 12 животных, 5 стихий, 2 полярности, 4 сезона, 11 чисел).
  Меняли числа осей — поднимите `TRAITS_VERSION`, иначе сохранённые анкеты
  останутся со старой сводкой.
- Углубление слоёв (TRAITS_VERSION 4): к небу добавилась фаза Луны
  (`moon_phase_name` по элонгации; у Луны и Солнца в `sky` — знак и градус),
  к китайскому календарю — полярность (`yin_yang`) и сезон (`SEASONS_BY_ANIMAL`
  / `season_of`, поле `chinese["season"]`), к имени — первая буква
  (`name["letters"][0]["value"]`). Планеты в знаках считаются отдельным слоем
  «планеты» с весом `PLANET_WEIGHT` 0.25: у Солнца, Луны, ASC и MC остаётся
  основа карты, планеты дают оттенок. Сезон в `chinese` зависит от животного
  (`Тигр/Кролик/Дракон` — весна и т.д.), поэтому старым анкетам
  `recompute_traits` добирает планеты и сезон по дате рождения, если их нет.
  Фазы Луны — одна таблица имён на проект (`birth.moon_phase_name`): её же
  берёт `space._phase` и `traits._moon_phase_of_sky`, чтобы названия не
  расходились.
- Один тест интересов на человека: в `build_traits` берётся первый найденный
  из `riasec`, `riasec_k1`, `riasec_k2`, `riasec_k0` (и дальше цикл
  прерывается), чтобы два RIASEC-набора не складывались в слой дважды.
  `riasec_k0` теперь есть в `weight_of` и `LAYER_NAMES`.
- RIASEC-составляющая — только тест интересов, доля итога `RIASEC_WEIGHT`
  (0.1): `_profile_riasec` без теста возвращает None, и `_match_scores`
  считает итог только по осям. Оси в RIASEC не проецируются — иначе шесть
  осей входили бы в итог дважды. Веса осей объявлены явно (`AXES_WEIGHT`:
  шесть осей из `AXIS_TO_RIASEC` — 2, остальные — 1) и одинаковы в обоих
  режимах: «по дате» и «с тестами» меняют данные, а не формулу.
  В интерфейсе `riasec_score == null` скрывает «ри=…%» и «interests …%».
- Векторы профессий «Красоты и стиля» (`beauty`) — свои: творчество, детали,
  эмпатия, физика, а не медицинский шаблон. При чистке каталога
  (`core/_professions_gen.py`) заодно разведены транспорт, рабочие, творческие
  и обслуживающие профессии — разные по смыслу роли больше не делят один
  вектор. Сейчас у каждой из 1134 профессии свой вектор осей (было 306
  уникальных на 645: 60 групп дублей держали 353 профессии на общих шаблонах).
- В текстах сайта не объяснять человеку **вес слоёв** («тесты весят больше,
  символические — меньше», «научно не доказаны»): это информация для
  разработчика, а читателю от неё становится, что половина расчёта — ерунда.
  Формулировка — «разные способы описания одного человека, они складываются
  в одну картину»; предостережение остаётся одно и оно про человека: смотреть
  на собственный отклик и верить себе. Формула при этом настоящая
  (`SYMBOLIC_WEIGHT` 1.0 против `MEASURED_WEIGHT` 0.25: символы задают
  направление, тесты — коррекцию формата и темпа, около 20–25% итогового
  процента в подборе) — меняется только текст на сайте, не расчёт. Ответы
  в `FAQPage` и в видимом `<div class="a">` держим синхронно: `check_ux.py`
  сверяет только вопросы.
- Роли слоёв закреплены: **символы** (матрица, небо, китайский календарь, имя)
  задают направление, **тесты** — коррекцию формата и темпа на сегодня.
  Тесты — снимок состояния, а не диагноз: отвечают про знакомое и удобное,
  зависят от настроения, и их можно пересдать. Поэтому в `core/traits.py`
  `MEASURED_WEIGHT` ниже `SYMBOLIC_WEIGHT`, а тестовый RIASEC в
  `core/professions.py` входит в итог малой долей (`RIASEC_WEIGHT` = 0.1)
  и не подменяет оси: он сравнивается с RIASEC профессии напрямую, а не
  через проекцию осей. Слово «способности» с витрины
  и из подписей о тестах убрано: тесты interests и темп, не способности.
- Вкладка «Профессии» читается двумя способами и переключателем
  `#profModeToggle` (`paintProfToggle` в `web/app.js`): «по дате рождения»
  (`traits_base`) и «с учётом тестов» (по умолчанию). Выбор живёт в
  `localStorage` (`careerlab.profTests`). Переключателя у портрета больше
  нет: его текст всегда по дате рождения, а что добавили тесты — показывает
  блок «Что сказали тесты» внутри портрета (`compare`
  в ответе, `ptTestsBlock` и `ptQualitySky`; `tests=0/1` сервер по-прежнему
  принимает). Параметр `tests=0/1` принимают
  `/api/professions/match` и `/api/professions/compare` (по умолчанию 1,
  решает `_wants_tests` в `app.py`); без теста интересов кнопка «с тестами»
  выключена с подсказкой — остальные тесты лишь слегка корректируют оси, и два
  режима давали бы один список, а показывать одно и то же под двумя
  названиями нельзя (`profileHasInterests`). Список один: блока-дубля под
  второй режим нет. При смене анкеты фильтр направления сбрасывается
  (`selectProfile`): он привязан к прошлому человеку и показывал чужой срез
  («Прораб» у Юлии — остаток фильтра «Строительство»). Проценты — похожесть
  формы (`_sim_percent`), потолок 97 %, 100 % не показывается.
- Кэш матрицы требований (П14) опирается на то, что каталог статичен:
  `_PROF_PREP` (заполненные оси, `mb`, `bc`, `nb2`, `factor` на профессию) и
  `_CODE_TO_NAME` (O*NET-код → имя) строятся один раз и живут в памяти.
  **Появится перезагрузка каталога — сбрасывайте оба кэша**, иначе подбор
  продолжит считать по старым требованиям. Порядок вычислений в
  `_centered_cos` намеренно сохранён прежним (`wk·x·y`, `wk·y·y`): переставите
  множители местами — процент изменится в последних разрядах и
  `check_match_stability`/сверки расйдутся. `_centered_cos` без `prep` —
  прежний путь для внешних проверок и направлений.
- Тесты: результат можно сбросить, а не только пересдать. `POST
  /api/profiles/<id>/tests` с `null` убирает ключ из анкеты и пересобирает
  черты: без этого старый снимок оставался в расчёте навсегда. Кнопки
  «Сбросить» на фронте больше нет — она жила в удалённой вкладке «Тесты»
  (её файл удалён вместе с вкладкой), сброс остаётся доступен серверным
  запросом. В
  «обучаемости» ответ `0` — настоящий вариант, а не пропуск: счётчик,
  прогресс-бар и проверка «без ответа осталось» считаются через
  `ptIsAnswered` (для шкал 1..5 пропуск — 0). После «Дальше» экран встаёт на
  первый вопрос новой страницы (`focusFirstQuestion`), а не наверх списка.
  Набор тестов по возрасту проверяется и в `POST .../tests`: школьник (не
  владелец) не может сохранить взрослый тест прямым POST — 403
  (`_kid_tests_for`, `ADULT_TESTS` в `app.py`). В Big Five по 5 обратных
  вопросов на фактор (раньше у C, N, O было 4/2/3, и «все 5» давало
  перекос); правильные ответы `LEARNING_ITEMS` разбросаны по позициям
  3×0, 3×1, 3×2, 3×3 — иначе угадывался почти всегда вариант B.
- Гость без регистрации видит профиль, черты, матрицу и небо; портрет и
  профессии с процентами — только после регистрации (`renderProfile` без
  `profileId` не зовёт `loadPortrait` и `initProfessions`). Тексты на `/kuda`,
  `/landing`, `/about`, `/prices` и в тизерах `web/index.html` обещают ровно
  это и ничего сверх. Формулировка «бесплатно и без регистрации» без оговорки
  запрещена: на первом экране гостя (`renderGuest`) и в форме регистрации
  (`setAuthMode`) всегда названы обе половины — что видно без регистрации
  бесплатно, что открывается после регистрации, школьникам до 18 лет —
  бесплатно, а регистрация нужна потому, что данные хранятся только с
  согласия на обработку (до 14 лет согласие даёт родитель).
- Лимит анкет считается по **созданным за период** (`profile_uses`,
  `accounts.use_slot`): удаление анкеты место не возвращает, иначе
  «создал, удалил, создал следующего» открывает любого за одну оплату.
  Счётчик обнуляется при выдаче/продлении тарифа (`grant_plan`).
- Сохранённая анкета не редактируется: `POST /api/profiles` с уже существующей
  анкетой того же человека (`storage.find_profile_by_person` — имя + дата; у
  `slugify` случайный суффикс, поэтому точное совпадение id не работает)
  отклоняется 403 (`locked`), а форма в интерфейсе
  закрывается (`formLocked`/`applyFormLock`) до кнопки «Новая анкета»
  (`startNewProfile`). Другого человека считают новой анкетой.
- Окна «Данные рождения» после регистрации нет: у зарегистрированного с
  сохранённой анкетой всю левую колонку прячет `.slim` (`paintSlim` в
  `web/account.js`), свёртки формы в полоску и кнопки «Скрыть» больше нет —
  они были способом спрятать форму до перехода на одну колонку. Форма нужна
  там, где в ней есть работа: гость, новая анкета («Добавить человека»),
  ожидание кодов родителя (тогда форму скрывает сам `paintFormPane` —
  `.codesOnly`, в колонке только коды).
- Вкладка запоминается в `localStorage` (`careerlab.view`) и восстанавливается
  при загрузке (`restoreView` в `web/app.js`): F5 оставляет человека на той
  же странице. Восстановление без `track()` — обновление не новый переход.
  Селект анкеты в шапке (`#who`) виден на всех вкладках, поэтому
  `selectProfile` перечитывает активную вкладку («Профессии», «Портрет»,
  «Тесты», «Семья»): иначе на экране оставался расчёт прежнего профиля —
  выглядело как «у всех людей один и тот же подбор». Там же сбрасываются
  `profDir` и `profFam` — фильтр направления был срезом прошлого человека и
  показывал чужие профессии (именно это выводило «Прораба» на первое место
  у Юлии, если до этого смотрели другую анкету в «Строительстве»).
  Раньше классов в `boot()` не хватало: браузер успевал нарисовать «Профиль»
  до загрузки скриптов. Поэтому в `<head>` синхронно подключается
  `web/early.js`: он читает `?show=`/`careerlab.view` и до первой отрисовки
  скрывает «Профиль» и показывает нужную вкладку через `<style>` и класс
  `early-<имя>` на `<html>`; `paintView` снимает этот стиль и классы.
  Там же ранняя раскладка без прыжка при F5: на вкладках кроме «Профиля»
  `paintView` скрывает сайдбар (`hide-sidebar`), но только после загрузки
  JS — без раннего стиля контент сначала рисовался в двух колонках и
  «схлопывался» в одну на всех вкладках; `early.js` скрывает сайдбар сразу
  (`early-<имя> .layout`). Для вкладки «Профиль» у зарегистрированного
  сайдбар скрывает `paintSlim` (`.slim`) — для F5 она пишет флаг
  `careerlab.slim`, а у гостя `renderAccount` пишет `careerlab.guest`;
  `early.js` применяет одноколоночную раскладку по любому из флагов
  `early-slim`) — без него при F5 мелькал сайдбар «Данные рождения» и
  раскладка схлопывалась в одну колонку. Флаги снимают выходы из аккаунта,
  `dropEarlyLayout` гасит класс и стиль, когда данные пришли; `paintSlim`
  до загрузки анкет (`state.profiles` ещё не массив) раскладку не трогает.
  **Скачок раскладки при F5 (исправлено):** `early.js` ставил `max-width:
  1120px`, но `.hide-sidebar` в CSS не имел `max-width` — при передаче
  управления от раннего стиля к `paintView` контент «дёргался» (−328…−123 px
  на вкладках, +566 px на «Космосе»). Исправлено: `.hide-sidebar` получил
  `max-width: 1120px`, «Космос» — отдельный ранний стиль `display: block;
  max-width: none` (полноэкранный режим). Проверка — `tools/check_layout_jump.py`.
  Тот же приём и для контента: снимок анкеты в localStorage
  (`careerlab.profileCache`, `paintProfileSnapshot` в `web/app.js`) рисуется
  в `boot()` до первых запросов — при F5 человек сразу видит профиль, а не
  пустое «Загрузка…» на ~1,5 с; `selectProfile` перерисовывает только при
  изменившемся `saved_at`, иначе форма и селект просто дополняются.
  Glossary и список анкет в `boot()` грузятся параллельно (`Promise.all`),
  города — в фоне (сайдбар при F5 скрыт, datalist форме не нужен сразу).
  Подвал на странице приложения липкий (`body:has(.layout)` — flex-колонка,
  `.layout` растягивается `flex: 1 0 auto`): при пустом контенте подвал не
  поднимается к шапке, а стоит у нижнего края. Селектор `:has()` ограничивает
  эффект страницей приложения — 12 статических страниц делят `style.css`, но
  `.layout` не имеют и не затрагиваются.
  **Список `allowed` в `web/early.js` обязан включать все вкладки, которые
  человек может оставить открытыми** — иначе при F5 он видит «Профиль» и
  только потом прыгает на свою вкладку. Так и было с «Семьёй» (`people`):
  её намеренно не показывали заранее «чтобы не утечь», но `careerlab.view`
  пишется только когда вкладка открыта, а открыта она лишь семейному тарифу
  и владельцу, — утечки не возникает. Вкладку, которая стала недоступна
  (тариф сменился), уводит на «Профиль» `renderAccount` в `web/account.js`;
  он проверяет и класс `early-people`, иначе у устаревшей закладки оставался
  бы ранний показ. Проверка — `tools/check_refresh.py`.
  После оплаты сохранённая вкладка стирается (`checkPaidOrder`):
  возврат — в профиль с плашкой «Тариф активен». При выходе (`#logoutBtn`)
  вкладка тоже стирается: гость возвращается на исходный экран «Профиль», а не
  остаётся на последней вкладке (на нетехнических вкладках сайдбар с формой
  и `#guestLogin` скрыт через `hide-sidebar`).
- Консоль владельца держит вкладку так же (`careerlab.adminTab`, `showTab` в
  `web/admin.js`): F5 возвращает в ту же вкладку и перечитывает её данные.
  Раньше классов в `showTab` не хватало: до ответа `/api/admin/session`
  браузер успевал показать «Обзор» (он активен в разметке) и только потом
  перепрыгивал на сохранённую вкладку. Поэтому в `<head>` `web/admin.html`
  синхронно подключается `web/admin_early.js`: он читает
  `careerlab.adminTab` и до первой отрисовки скрывает `#tab-overview` и
  показывает нужную секцию через `<style>` и класс `early-<имя>` на `<html>`;
  `showTab` снимает этот стиль и классы.
- Первый экран гостя — карточка с логотипом и честным объяснением, зачем
  приложение и зачем данные (`renderGuest`); кнопка «Ввести данные рождения»
  спускает к форме. На телефоне (`.layout.guestMode`) карточка стоит выше
  формы. Надписей «1. Данные / 2. Результат / 3. Регистрация» больше нет.
- Вкладка «Матрица» у гостя без анкеты не показывает голое «нет профиля»:
  вместо этого карточка с кнопкой «Ввести дату рождения», которая ведёт на
  вкладку «Профиль» и к форме (`renderNoProfile` в `web/matrix.js`). Колесо
  строится из сохранённой анкеты, поэтому кнопка «Рассчитать матрицу» на
  `/matrica-professii` ведёт на `/?show=profile` — сразу к форме ввода даты.
- Приглашение в семью даёт только родитель: аккаунт, подключённый к семье
  как ребёнок, приглашать не может (даже с семейным тарифом). Ребёнку
  вкладка «Семья» не показывается — приглашение ждёт его плашкой в профиле
  (`renderFamilyInviteBar`), кнопка «Принять» одна.
- Обновление на сервере: запускать `deploy/install.sh` из клона репозитория,
  не из `/opt/careerlab` (иначе старый код копируется сам в себя).
- Все выгрузки о человеке собираются из `portrait.build` / `typology.build`,
  а не из полей анкеты: свой набор текстов в `exporter.py` держать нельзя,
  иначе выгрузка начнёт расходиться с сайтом (так и было до переписывания).
  Расчёт детерминированный: тот же профиль — тот же файл. Новый раздел
  портрета попадает в разбор сам, по ключу `group`.
- Внизу портрета **три** выгрузки (`#ptExpBrief`, `#ptExpFull` и
  `#ptExpTests`): портрет на одной странице (`exporter.to_brief_html`,
  `?fmt=brief`), полный разбор (`to_full_html`, `?fmt=full`) и результаты
  тестов отдельным файлом (`to_tests_html`, `?fmt=tests`). **Все три —
  HTML-страницы печати**, не Word: утверждённый владельцем макет (гладкие
  цветные полосы, две колонки) в Word воспроизводится только таблицами с
  залитыми ячейками, а полосы из символов █ рендерились ступенчатыми
  блоками — владелец увидел это на скриншоте и попросил HTML; сначала так
  перевели компактные выгрузки, затем и полный разбор («кнопки скачать
  полный портрет и скачать ворд — тоже в html и в таком же стиле»).
  Страница самодостаточна (стили и знак-SVG внутри файла),
  `print-color-adjust: exact` печатает цветные полосы без галочки
  «фоновые изображения». Одностраничные держат `@page { margin: 0 }` и
  фиксированный лист, полный разбор течёт потоком с обычными полями
  (`_FULL_CSS`), поэтому числа страниц в нём не зашиты — их считает
  браузер. Параметр `fmt=docx`/`word` сервер по-прежнему принимает и
  отдаёт ту же страницу: на них могли остаться старые закладки.
- Слово «Word» в интерфейсе и на витрине убрано: обещание Word-файла,
  которого больше нет, было бы обманом. Кнопки — «Скачать полный разбор»
  (`#ptExpFull` в портрете, `#expFull` в блоке «Данные и выгрузка» на
  вкладке «Профиль» и «Скачать» в карточке анкеты), на `/landing` и
  `/prices` — «выгрузка разбора для печати и в Excel». Портрет на одной странице — утверждённый владельцем
  макет для печати и «одной карточки на человека»: две колонки; слева
  топ-2 сильные стороны с описанием, «как принимает решения» и «как
  учится» первым абзацем, «что забирает силы» с опорой из REST_TEXT,
  «с кем легче работать»; справа шкалы Big Five и RIASEC (гладкие
  CSS-полосы `_scale_row`), темп и сила (три типа) и 12 осей; в шапке нет
  даты. Метода, разбора расхождений и приложения с числами там нет.
  Файл результатов — обратный случай: только цифры (12 осей и шкалы всех
  тестов через общий `_numbers_rows`, сгруппированные по тестам); матрицы
  и разбора нет; без подписи со временем, поэтому детерминированный.
  Данные во всех трёх — те же, что в полном портрете (`portrait.build`,
  `typology.build`), — свой набор фраз держать нельзя. Длину держит
  `tools/check_export.py`: видимый текст портрета на одной странице обязан
  быть короче половины полного портрета (сейчас ~2 200 знаков против
  ~32 000), иначе одна страница перестанет быть одной. Фон белый — это
  лист; «в стиле приложения» здесь палитра (фиолетовый акцент, зелёный —
  сильные стороны, оранжевый — минусы), а не тёмная тема.
- После изменений UI прогонять соответствующий `tools\check_*.py`, а не
  полагаться на DOM-дамп: canvas в HTML не виден.
- Портрет рисуется одним потоком на всех экранах: группы (`#ptGrp-<id>`) с
  заголовком внутри потока (`.ptGroupHead`). **Кнопок оглавления нет** —
  `.ptNav`, `.ptTab`, `#ptTab-<id>` и наблюдатель `ptNavObserver` убраны по
  решению владельца: они только занимали место. Раньше на телефоне те же
  кнопки переключали контент, и одинаковая на вид навигация вела
  по-разному — это было главной жалобой; сначала якоря стали прокруткой,
  теперь навигации нет вовсе, портрет листается прокруткой. Селектор
  `#typologyBox` остался — на нём держатся `tools/check_ux.py` и
  `tools/check.py`; проверка `tools/check_ux.py` сверяет, что кнопок
  оглавления нет и группы подписаны заголовками.
  Группы «Откуда данные» (`method`) в потоке нет:
  её содержимое (подробности по слоям и разбор расхождений) перенесено в
  самый конец портрета под стрелку «Откуда это»
  (`renderPortraitDetails`), а `disclaimer` печатается под ней точной
  цитатой. Дублировать «Темп и сила» тизером под заголовком
  портрета нельзя (убран по решению владельца): блок один — в группе
  «Тесты и направления». Группа «Тесты и направления» (`career`) не
  отфильтровывается как пустая: в ней всегда живёт `#typologyBox`
  («Темп и сила»), даже если разделов тестов ещё нет (после удаления блока
  «Какие профессии тебе подходят» она иначе исчезала у анкет без тестов).
  Окна «Что из этого про тебя?» (самопроверки) в
  портрете нет: его убрали по решению владельца.
- Космос пересобирается при смене даты (`goToDate`) и профиля (`onProfile`):
  `teardown()` снимает сцену и DOM-подписи. Ловушки, уже стоившие бага:
  `S._spaceLabels` обнуляется в `null`, а не в `[]` — пустой массив правдив,
  и `buildSpaceLabels` решал, что подписи уже есть, после смены даты имена
  звёзд пропадали навсегда; `bindPointer` и цикл `animate` ставятся один раз
  (`S._bound`, `S.raf`), иначе после каждой смены даты слушателей и кадров
  отрисовки становилось по две-три. Вид камеры переживает пересборку сцены
  (`saveView`/`applyView` в `goToDate`): без этого камера оставалась в
  пустом центре системы — внутри Солнца, — и все подписи звёзд прятались за
  его диском. При открытии `frameEarth` + `snapCamera` сразу ставят камеру
  на Землю с Луной и точкой рождения, без полёта из центра. При клике на
  тело камера встаёт на 5 его радиусов (на Солнце — на 6,5): на 3,4 планета
  и особенно Солнце занимали весь экран. У гостя без анкеты космос — «небо
  сейчас»: метки «Вы родились здесь» нет (сервер отдаёт `birth.now` и
  `fire: None`, иначе точка стояла бы в Москве по умолчанию — ложь), панель
  «О рождении» подписана «Небо на сейчас». Гость, введший анкету без
  регистрации (предпросмотр, `state.guestProfile`), видит своё небо
  рождения: `cosmos.js` кладёт её в `S.guestBirth` и просит
  `/api/cosmos?birth=1` с датой, временем, городом и координатами; метка и
  «К рождению» у него появляются.
- «Поделиться приложением» — кнопка `#shareBtn` в шапке (`shareApp` в
  `web/app.js`): на телефоне системное окно `navigator.share`, на компьютере
  ссылка копируется в буфер. Ведёт на главную, без личных данных. В ссылке
  метка `?utm_source=share&utm_medium=button&ref=share`: в консоли видно,
  сколько людей пришло по «Поделиться» (`analytics.SOURCES` содержит `share`).
- «У меня есть аккаунт» (`#guestLogin`) живёт в форме под «Показать
  результат», а не в карточке справа; показывается только гостю.
- Статистика считает только людей: боты, ИИ, сканеры и скрипты (проверки
  деплоя, мониторинг) отсеиваются по User-Agent (`analytics.ua_kind`), входы
  владельца не учитываются нигде (при записи — `accounts.is_owner`, в
  таблице — `core/visitors.py`), старые записи без UA в список «Люди»
  не входят (фильтр «Прочие»). Сводка (`analytics.summary`) ботов не
  считает, но события без UA оставляет: серверные шаги (pay из вебхука)
  браузера не имеют.
- Сканер — это не только UA со словом «bot»: Censys и мониторинг Beget
  присылают браузерную строку, а один сканер ходит с одного адреса под разными
  User-Agent. Поэтому в `visitors.py` сканером считается ещё и браузерный
  UA с нереалистично старой ОС (iOS/Android, которых в 2026 не бывает), битая
  строка («Mozilla/5.0 (compatible)», «Windows NT 7_1_2»), больше одного
  браузера с одного IP и — главное — заходы без единого взаимодействия: ни
  клика, ни открытой вкладки. Клик и переключение вкладки приходят из
  браузера живого человека, а мониторинг, скрипт и чужой парсер открывают
  страницу и уходят, сколько бы заходов ни делали и с какого адреса ни
  ходили; поэтому список облачных сетей (`_RE_CLOUD`) удалён — правило
  «нет взаимодействия» покрывает весь этот шум. Живой человек за VPN хотя
  бы раз нажмёт кнопку или переключит вкладку — он остаётся человеком. Гости
  группируются по IP (один IP — один посетитель): сканер не хранит cookie, и
  каждый заход — новый cid с тем же адресом, по cid такие строки
  дублировались. Проверка — `tools/check_admin.py` (фильтр «Сканеры», в
  списке людей их нет; гость с открытой вкладкой — человек).
- Откуда пришёл человек, видно по трём меткам в журнале (`analytics`):
  `src` (vk/tg/yandex/google/direct/other/school/share), `utm`
  (`utm_source/utm_medium/utm_campaign` из адреса одной строкой) и `ref`
  (кто поделился ссылкой). Сервер их пишет сам: `_utm_of`/`_ref_of` в
  `app.py` при визите, `campaignParams` в `web/app.js` — при событиях
  вкладок, тестов и кликов. Визиты считаются на всех публичных HTML-страницах
  (`_VISIT_PAGES`: главная и `PAGES`), а не только на `/`, — иначе заходы на
  `/landing`, `/kuda` и `/matrica-professii` терялись. В консоли: столбец
  «Источник» прямо в таблице посетителей (первая по частоте метка, остальные —
  «+N» и в подсказке; `visitorSrc`), блок «Источники и устройства» в
  детализации строки и «Страницы» в «Визитах по дням»; `analytics.summary`
  отдаёт `campaigns`.

## Внешняя модель для сложных задач (субагент advisor)

У ассистента есть доступ к внешней модели через субагента `advisor`
(роль `~/.koda/agents/advisor.md`, модель `claude-opus-5.6`, усилия
`xhigh`). Она читает весь диалог и даёт направление, но инструменты не
выполняет. Звать точечно, когда: зашли в тупик или ходим по кругу;
подход не сработал 2+ раза; сложная архитектура или ревью трудного кода
(матрица, эфемериды, three.js) — уже после своей разведки.

Способы запуска:

1. Внутри Koda: тумблер «Разрешить модели запускать субагентов»
   (Настройки → Агент), затем метка `@agent:advisor` в начале сообщения
   или инструмент `run_subagent`.
2. Через CLI, если инструмент субагента в сессии недоступен:
   `ELECTRON_RUN_AS_NODE=1 "<путь к Koda Desktop.exe>" tools/advisor_cli.mjs
   -m claude-opus-5.6 --output-format text -p "задача"`. Обёртка
   `tools/advisor_cli.mjs` выставляет `process.defaultApp = true`, иначе
   commander в koda.js принимает путь к скрипту за аргумент и падает
   (при ELECTRON_RUN_AS_NODE `defaultApp` не определён).

Модель меняют в поле `model` роли; самая сильная из внешних —
`claude-fable-5.2` (дороже, ставится той же строкой). Пул внешних моделей
тратится по RC, поэтому не делать её основной моделью сессии.
