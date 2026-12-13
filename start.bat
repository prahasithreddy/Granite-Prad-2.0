@echo off
REM Granite — start the app (double-click this file in File Explorer).
REM Windows equivalent of start.command. Starts the backend API + search
REM worker, builds the app if needed, and opens it in your browser.
setlocal enabledelayedexpansion
cd /d "%~dp0"
set "ROOT=%cd%"
set "BACKEND=%ROOT%\backend"
set "FRONTEND=%ROOT%\frontend"
set "RUNDIR=%ROOT%\.run"
set "PORT=8766"
set "URL=http://127.0.0.1:%PORT%"

if not exist "%RUNDIR%" mkdir "%RUNDIR%"
echo Granite - starting local services...

if not exist "%BACKEND%\.venv\Scripts\python.exe" (
    echo Setting up the backend for the first time - this can take a minute...
    py -3 -m venv "%BACKEND%\.venv" || python -m venv "%BACKEND%\.venv"
    if not exist "%BACKEND%\.venv\Scripts\python.exe" (
        echo Could not find Python 3. Install it from python.org and try again.
        pause
        exit /b 1
    )
    "%BACKEND%\.venv\Scripts\python.exe" -m pip install --upgrade pip --quiet
    "%BACKEND%\.venv\Scripts\pip.exe" install -e "%BACKEND%" --quiet
)

"%BACKEND%\.venv\Scripts\granite.exe" init
if errorlevel 1 (
    echo Could not prepare the database. See the message above.
    pause
    exit /b 1
)

REM Check if any user account exists; prompt for creation if empty
"%BACKEND%\.venv\Scripts\python.exe" -c "from app.core.config import Settings; from app.core.database import make_engine, make_sessions; from app.models import User; from sqlalchemy import select; engine = make_engine(Settings()); s = make_sessions(engine)(); count = len(s.scalars(select(User)).all()); s.close(); exit(0 if count > 0 else 1)" >nul 2>&1
if errorlevel 1 (
    echo.
    echo ====================================================================
    echo   First-Time Setup: No user accounts found.
    echo   Please create your initial administrator account.
    echo ====================================================================
    set /p ADMIN_EMAIL="Enter Admin Email address (e.g. admin@example.com): "
    "%BACKEND%\.venv\Scripts\granite.exe" create-user --email !ADMIN_EMAIL!
    if not errorlevel 1 (
        echo.
        set /p SEED_PROD="Would you like to seed draft granite product categories? (y/n) [y]: "
        if "!SEED_PROD!"=="" set "SEED_PROD=y"
        if /i "!SEED_PROD!"=="y" (
            "%BACKEND%\.venv\Scripts\granite.exe" seed-products
        )
    )
    echo.
)

if not exist "%FRONTEND%\dist" (
    where npm >nul 2>nul
    if errorlevel 1 (
        echo Node.js/npm is required for the first-time build. Install it from nodejs.org and try again.
        pause
        exit /b 1
    )
    echo Building the app for the first time - this can take a minute...
    pushd "%FRONTEND%"
    call npm ci --silent && call npm run build --silent
    popd
)

set "GRANITE_ALLOWED_HOSTS=["127.0.0.1","localhost","testserver","*.trycloudflare.com"]"
start "Granite backend" /min "%BACKEND%\.venv\Scripts\uvicorn.exe" app.main:app --app-dir "%BACKEND%" --host 127.0.0.1 --port %PORT%
start "Granite search worker" /min "%BACKEND%\.venv\Scripts\python.exe" -m app.worker

if not exist "%RUNDIR%\cloudflared.exe" (
    where cloudflared >nul 2>nul
    if not errorlevel 1 (
        for /f "delims=" %%C in ('where cloudflared') do copy /y "%%C" "%RUNDIR%\cloudflared.exe" >nul 2>&1
    )
    if not exist "%RUNDIR%\cloudflared.exe" (
        echo Downloading Cloudflare Tunnel...
        powershell -NoProfile -ExecutionPolicy Bypass -Command "Invoke-WebRequest -Uri 'https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe' -OutFile '%RUNDIR%\cloudflared.exe'"
    )
)

if exist "%RUNDIR%\cloudflared.exe" (
    if exist "%RUNDIR%\cloudflared.log" del /f /q "%RUNDIR%\cloudflared.log"
    echo Starting Cloudflare Quick Tunnel...
    start "Granite tunnel" /min "%RUNDIR%\cloudflared.exe" tunnel --url http://127.0.0.1:%PORT% --logfile "%RUNDIR%\cloudflared.log"
)

echo Waiting for the backend to become ready...
set /a tries=0
:waitloop
curl -fsS "%URL%/api/health" >nul 2>nul
if not errorlevel 1 goto ready
set /a tries+=1
if %tries% GEQ 20 goto ready
timeout /t 1 /nobreak >nul 2>&1 || ping -n 2 127.0.0.1 >nul
goto waitloop
:ready

set "TUNNEL_URL="
if not exist "%RUNDIR%\cloudflared.exe" goto notunnel

echo Establishing Cloudflare public tunnel...
set /a cf_tries=0
:tunnelloop
"%BACKEND%\.venv\Scripts\python.exe" "%BACKEND%\extract_tunnel_url.py" "%RUNDIR%\cloudflared.log" "%RUNDIR%\tunnel_url.txt" >nul 2>&1
if exist "%RUNDIR%\tunnel_url.txt" (
    set /p TUNNEL_URL=<"%RUNDIR%\tunnel_url.txt"
    if defined TUNNEL_URL goto tunnelready
)
set /a cf_tries+=1
if %cf_tries% GEQ 15 goto tunnelready
timeout /t 1 /nobreak >nul 2>&1 || ping -n 2 127.0.0.1 >nul
goto tunnelloop
:tunnelready
:notunnel

echo.
if defined TUNNEL_URL (
    echo !TUNNEL_URL!> "%RUNDIR%\tunnel_url.txt"
    echo ====================================================================
    echo   Granite is LIVE via Cloudflare Tunnel!
    echo   Public Tunnel URL : !TUNNEL_URL!
    echo   Local URL         : %URL%
    echo ====================================================================
    start "" "!TUNNEL_URL!"
) else (
    echo Granite is running at %URL%
    start "" "%URL%"
)

echo.
echo Minimized windows are running in the background (Backend, Worker, Tunnel).
echo Do not close them by clicking X; use stop.bat instead.
pause
