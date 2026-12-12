@echo off
rem ============================================================
rem  SSH into the Career Lab server: double-click or run from a
rem  terminal.
rem
rem  Why this wrapper exists: the Windows profile path contains
rem  Cyrillic characters, which Git's ssh cannot handle - without
rem  HOME it looks for the key in a nonexistent folder and fails
rem  with "Permission denied". Here HOME is set to the short path
rem  (C:\Users\A07F~1), which ssh parses correctly.
rem
rem  Usage:
rem    ssh-careerlab.bat                 log in to the server
rem    ssh-careerlab.bat df -h           run a command instead
rem ============================================================
setlocal
set "SSH=C:\Program Files\Git\usr\bin\ssh.exe"
if not exist "%SSH%" set "SSH=ssh"
set "HOME=C:\Users\A07F~1"
"%SSH%" -F "%HOME%\.ssh\config" careerlab %*
