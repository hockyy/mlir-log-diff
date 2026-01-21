@echo off
setlocal

REM IR Dump Diff Viewer - Startup Script

cd /d "%~dp0"

set VENV_DIR=venv

REM Check if venv exists, if not create it
if not exist "%VENV_DIR%" (
    echo Creating virtual environment...
    python -m venv %VENV_DIR%
    if errorlevel 1 (
        echo Failed to create virtual environment. Make sure Python is installed and in PATH.
        pause
        exit /b 1
    )
)

REM Activate virtual environment
call %VENV_DIR%\Scripts\activate.bat

REM Install/update requirements
echo Installing dependencies...
pip install -q -r requirements.txt

REM Run the application
echo.
echo Starting IR Dump Diff Viewer...
echo Open http://127.0.0.1:5000 in your browser
echo.
python app.py

pause
