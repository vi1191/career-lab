@echo off
rem ============================================================
rem  Переменные окружения сервера — ШАБЛОН.
rem
rem  Скопируйте этот файл в env_server.bat и впишите свои значения.
rem  env_server.bat перечислен в .gitignore: секреты не попадают
rem  в репозиторий. run_server.bat подхватывает файл автоматически.
rem
rem  Ключи ЮKassa: магазин → Настройки → ключи API.
rem  Секрет вида test_... — тестовый, live_... — боевой.
rem  Боевой ключ видят все, у кого есть доступ к этому файлу.
rem ============================================================

rem Магазин ЮKassa (номер магазина, не секрет)
set KL_YOOKASSA_SHOP_ID=ВашНомерМагазина

rem Секретный ключ ЮKassa (СЕКРЕТ: в git не копировать, перевыпустить,
rem если ключ где-то засветился)
set KL_YOOKASSA_SECRET=

rem Адрес сайта: по нему ЮKassa строит ссылки на оплату и возврат.
set KL_SITE=https://kariernayalab.ru

rem Почта владельца: этот аккаунт получает роль owner и доступ к консоли
rem независимо от того, кто зарегистрировался первым на сервере.
set KL_OWNER_EMAIL=owner@example.com

rem Кабинет провайдера сервера (Beget): блок «Кабинет Beget» на вкладке
rem «Сейчас» в консоли — тариф, цена, баланс, диск, сервер. Логин и пароль
rem от аккаунта Beget (СЕКРЕТ: в git не копировать).
rem KL_BEGET_LOGIN=
rem KL_BEGET_PASS=

rem Почта для чеков и писем (необязательно, но лучше задать):
rem KL_SMTP_HOST=smtp.example.ru
rem KL_SMTP_PORT=465
rem KL_SMTP_USER=info@kariernayalab.ru
rem KL_SMTP_PASS=пароль-приложения
rem KL_SMTP_FROM=info@kariernayalab.ru