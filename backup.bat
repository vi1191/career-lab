@echo off
rem Резервная копия базы: делает снимок и сохраняет в data/backups/
rem
rem Двойной клик — копия готова. Открытое окно не закрывайте, пока
rem не увидите «Копия готова».
cd /d "%~dp0"
set PY=.venv\Scripts\python.exe
if not exist "%PY%" set PY=python.exe
"%PY%" -m core.backup
pause
