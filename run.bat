@echo off
rem Career Lab launcher. Double-click to start the app without a visible console window.
cd /d "%~dp0"
if exist ".venv\Scripts\pythonw.exe" (
  ".venv\Scripts\pythonw.exe" app.py
) else (
  ".venv\Scripts\python.exe" app.py
)
if errorlevel 1 pause
