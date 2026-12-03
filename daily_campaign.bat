@echo off
rem Daily job-hunt run: fresh resume -> search -> letters -> up to 10 responses.
rem Scheduled by Task Scheduler; safe to run by hand too.
cd /d "%~dp0"
set PY=.venv\Scripts\python.exe
if not exist "%PY%" set PY=python.exe
if not exist "data\campaign" mkdir "data\campaign"
echo ===== %date% %time% ===== >> "data\campaign\daily.log"
"%PY%" campaign.py daily --sync --n 10 --show 5 >> "data\campaign\daily.log" 2>&1
"%PY%" campaign.py status --n 12 >> "data\campaign\daily.log" 2>&1
exit /b 0
