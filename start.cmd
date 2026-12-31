@echo off
rem Double-click to start the data server and the dashboard, then open it.
setlocal
title Product Intelligence
set "ROOT=%~dp0"
set "API=http://localhost:8000/health"
set "SITE=http://localhost:3000"

if not exist "%ROOT%backend\.venv\Scripts\python.exe" goto :not_installed
if not exist "%ROOT%backend\.env" goto :not_installed
if not exist "%ROOT%frontend\node_modules" goto :not_installed

echo Starting Product Intelligence. This can take a minute.

call :check "%API%" "Product Intelligence"
if errorlevel 2 set "PORT=8000" & goto :port_taken
if errorlevel 1 start "Data server - keep open" /min /d "%ROOT%backend" cmd /k .venv\Scripts\python.exe -m uvicorn app.main:app --port 8000

call :check "%SITE%" "Product Intelligence"
if errorlevel 2 set "PORT=3000" & goto :port_taken
if errorlevel 1 start "Dashboard - keep open" /min /d "%ROOT%frontend" cmd /k npm run dev

call :wait "%API%"
if errorlevel 1 set "PART=Data server" & goto :failed
curl -s -m 10 "%API%" | findstr /c:"disconnected" >nul
if not errorlevel 1 goto :no_database
call :wait "%SITE%"
if errorlevel 1 set "PART=Dashboard" & goto :failed

start "" "%SITE%"
echo.
echo Ready: %SITE%
echo Two minimised windows keep it running. Close them to stop it.
ping -n 6 127.0.0.1 >nul
exit /b 0

rem 0: our program answers. 1: nothing answers. 2: another program answers.
:check
curl -s -o nul --connect-timeout 3 -m 60 %1
if errorlevel 1 exit /b 1
curl -s -m 60 %1 | findstr /c:%2 >nul
if errorlevel 1 exit /b 2
exit /b 0

rem Wait up to about two minutes for an answer.
:wait
for /l %%i in (1,1,40) do (
  curl -s -o nul --connect-timeout 3 -m 60 %1 && exit /b 0
  ping -n 2 127.0.0.1 >nul
)
exit /b 1

:not_installed
echo The app isn't installed yet. Follow "First-time install" in README.md.
goto :stop

:port_taken
echo Another program is using port %PORT%. Close it, then try again.
goto :stop

:no_database
echo The data server can't reach the database. Check that the MariaDB service
echo is running (Windows key, then type "Services"), then try again.
goto :stop

:failed
echo %PART% isn't answering yet. If the computer is busy, give it a few
echo minutes, then open %SITE%. Otherwise, its minimised window shows why.

:stop
echo.
pause
exit /b 1
