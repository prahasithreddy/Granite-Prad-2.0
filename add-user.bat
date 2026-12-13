@echo off
REM Granite - Add a new team member
setlocal
cd /d "%~dp0"
set "BACKEND=%~dp0backend"

if not exist "%BACKEND%\.venv\Scripts\granite.exe" (
    echo Granite environment not found. Please run start.bat first to set up the system.
    pause
    exit /b 1
)

echo.
echo ====================================================================
echo   Granite Buyer Intelligence - Add Team Member
echo ====================================================================
set /p USER_EMAIL="Enter new user's email: "
if "%USER_EMAIL%"=="" (
    echo Email cannot be empty.
    pause
    exit /b 1
)

set /p USER_ROLE="Enter role (admin / analyst / sales / viewer) [analyst]: "
if "%USER_ROLE%"=="" set "USER_ROLE=analyst"

"%BACKEND%\.venv\Scripts\granite.exe" create-user --email "%USER_EMAIL%" --role "%USER_ROLE%"
echo.
pause
