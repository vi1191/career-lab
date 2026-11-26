@echo off
rem Career Lab launcher. Double-click to start the app in the default browser.
cd /d "%~dp0"
python app.py
if errorlevel 1 pause
