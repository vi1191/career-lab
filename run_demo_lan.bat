@echo off
rem Показать приложение с другого ноутбука или телефона в той же Wi-Fi.
rem
rem Поднимается ДЕМОНСТРАЦИОННАЯ копия: один вымышленный профиль, ничего
rem нельзя ни сохранить, ни удалить, консоль недоступна. Ваши настоящие
rem профили в эту сеть не выходят.
rem
rem Окно с адресами держите открытым — закрыли окно, доступ пропал.
cd /d "%~dp0"

if not exist "data_demo" mkdir "data_demo"

set KL_PORT=8012
set KL_DEMO=1
set KL_HOST=0.0.0.0
set KL_DATA_DIR=%~dp0data_demo

set PY=.venv\Scripts\python.exe
if not exist "%PY%" set PY=python.exe

title Карьерная лаборатория — показ по сети
echo.
echo Запускаю демонстрацию для локальной сети...
echo.
"%PY%" app.py --no-browser
pause
