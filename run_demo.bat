@echo off
rem Демонстрация для показа другому человеку.
rem
rem Открывается на http://127.0.0.1:8012 — рядом с рабочим приложением.
rem Показывает один витринный профиль и НЕ ДАЁТ ничего менять: ни создать,
rem ни удалить, ни заглянуть в консоль. Настоящие профили остаются
rem в отдельной папке и наружу не выходят.
rem
rem Закрыть: закройте чёрное окно, которое откроется вместе с браузером.
cd /d "%~dp0"

if not exist "data_demo" mkdir "data_demo"

set KL_PORT=8012
set KL_DEMO=1
set KL_DATA_DIR=%~dp0data_demo

set PY=.venv\Scripts\python.exe
if not exist "%PY%" set PY=python.exe

start "Карьерная лаборатория — демонстрация" "%PY%" app.py
exit /b 0
