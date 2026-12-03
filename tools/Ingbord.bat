@echo off
setlocal
set "RUN="
where pythonw >nul 2>&1 && set "RUN=pythonw"
if not defined RUN where py >nul 2>&1 && set "RUN=py -w"
if not defined RUN goto :nopy
start "" %RUN% "%~dp0ingbord-app.py"
exit /b 0

:nopy
echo [error] Python not found.
pause
exit /b 1
