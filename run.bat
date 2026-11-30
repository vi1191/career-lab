@echo off
cd /d "%~dp0"
rem Thin wrapper: all logic (already-running check, stale-instance cleanup,
rem detached spawn, browser open, error messagebox) lives in launcher.py.
set PY=.venv\Scripts\pythonw.exe
if not exist "%PY%" set PY=pythonw.exe
start "" "%PY%" launcher.py
exit /b 0
