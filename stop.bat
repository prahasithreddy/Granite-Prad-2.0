@echo off
REM Granite — stop the app (double-click this file in File Explorer).
REM Windows equivalent of stop.command. Closes the backend API and search
REM worker windows started by start.bat.
setlocal
echo Stopping Granite...
taskkill /FI "WINDOWTITLE eq Granite backend*" /T /F >nul 2>nul
taskkill /FI "WINDOWTITLE eq Granite search worker*" /T /F >nul 2>nul
taskkill /FI "WINDOWTITLE eq Granite tunnel*" /T /F >nul 2>nul
taskkill /IM cloudflared.exe /F >nul 2>nul
if exist "%~dp0.run\tunnel_url.txt" del /f /q "%~dp0.run\tunnel_url.txt"
echo Granite stopped. You can close this window.
pause
