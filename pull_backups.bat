@echo off
rem Скачать резервные копии с сервера на этот компьютер.
rem
rem Двойной клик — новые копии переедут в папку careerlab-backups
rem в вашей домашней папке. Уже скачанные не качаются заново.
rem
rem Если папка не подходит, перед запуском задайте другую:
rem   set KL_LOCAL_BACKUPS=D:\careerlab-backups
cd /d "%~dp0"
set PY=.venv\Scripts\python.exe
if not exist "%PY%" set PY=python.exe
"%PY%" tools\pull_backups.py
pause
