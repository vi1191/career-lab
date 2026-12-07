@echo off
rem Запуск сервера с аккаунтами — так он будет работать на хостинге.
rem
rem Открывается на http://127.0.0.1:8010/
rem Каждый посетитель регистрируется сам и видит только свои анкеты.
rem Данные лежат отдельно (папка data_server), чтобы не смешивать их
rem с локальными анкетами этого компьютера.
rem
rem Закрыть: закройте чёрное окно, которое откроется вместе с браузером.
cd /d "%~dp0"

if not exist "data_server" mkdir "data_server"

set KL_PORT=8010
set KL_MULTIUSER=1
set KL_DATA_DIR=%~dp0data_server

set PY=.venv\Scripts\python.exe
if not exist "%PY%" set PY=python.exe
start "Карьерная лаборатория — сервер" "%PY%" app.py --no-browser
exit /b 0
