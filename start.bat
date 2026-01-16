@echo off
REM Geelark Automation System - Windows Startup Script
REM This script validates and starts the system

echo.
echo ========================================================================
echo   GEELARK AUTOMATION SYSTEM - STARTUP
echo ========================================================================
echo.

REM Check if Python is installed
py --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python is not installed or not in PATH
    echo Please install Python 3.8 or higher from https://www.python.org
    pause
    exit /b 1
)

echo [OK] Python found
py --version

REM Check if requirements are installed
echo.
echo Checking dependencies...
py -c "import fastapi" >nul 2>&1
if errorlevel 1 (
    echo [WARNING] Dependencies not installed
    echo Installing required packages...
    py -m pip install -r requirements.txt
    if errorlevel 1 (
        echo [ERROR] Failed to install dependencies
        pause
        exit /b 1
    )
) else (
    echo [OK] Dependencies installed
)

REM Check if .env file exists
if not exist .env (
    echo.
    echo [WARNING] .env file not found
    echo Please copy .env.example to .env and configure it
    echo.
    echo Do you want to run the validation script? [Y/N]
    set /p VALIDATE=
    if /i "%VALIDATE%"=="Y" (
        py validate_setup.py
        pause
        exit /b 0
    )
)

REM Ask which mode to run
echo.
echo ========================================================================
echo Select mode to run:
echo   1. Production Mode (requires credentials)
echo   2. Demo Mode (no credentials needed)
echo   3. Validation Only (check setup)
echo   4. Exit
echo ========================================================================
set /p MODE=Enter choice [1-4]: 

if "%MODE%"=="1" goto production
if "%MODE%"=="2" goto demo
if "%MODE%"=="3" goto validate
if "%MODE%"=="4" goto end

echo Invalid choice
pause
exit /b 1

:production
echo.
echo ========================================================================
echo Starting PRODUCTION MODE
echo ========================================================================
echo.
py main.py
goto end

:demo
echo.
echo ========================================================================
echo Setting up DEMO MODE
echo ========================================================================
echo.
py setup_demo.py
if errorlevel 1 (
    echo [ERROR] Demo setup failed
    pause
    exit /b 1
)

echo.
echo Starting demo server...
py demo_main.py
goto end

:validate
echo.
echo ========================================================================
echo Running VALIDATION
echo ========================================================================
echo.
py validate_setup.py
pause
goto end

:end
echo.
echo ========================================================================
echo Shutdown complete
echo ========================================================================
pause
