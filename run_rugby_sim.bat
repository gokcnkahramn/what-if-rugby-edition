@echo off
REM What If Rugby Edition - Windows launcher.
REM Uses the system Python directly (no venv) - simplest, most robust option
REM for a non-technical user: a venv adds a creation step that can itself
REM fail confusingly (disk space, execution policy, antivirus), and this is
REM a single-user local tool anyway (see webapp.py's own module docstring),
REM so there's no multi-project dependency conflict a venv would protect
REM against. Re-running `pip install` on every launch is a no-op (fast) once
REM requirements are already satisfied, so this stays safe to double-click
REM repeatedly.
setlocal

where python >nul 2>nul
if errorlevel 1 (
    echo.
    echo [What If Rugby Edition] Python was not found on this computer.
    echo Install Python 3.10 or newer from https://www.python.org/downloads/
    echo and make sure to check "Add python.exe to PATH" during setup.
    echo.
    pause
    exit /b 1
)

cd /d "%~dp0"

echo [What If Rugby Edition] Checking dependencies...
python -m pip install -r requirements.txt --quiet --disable-pip-version-check
if errorlevel 1 (
    echo.
    echo [What If Rugby Edition] Failed to install required packages - check
    echo your internet connection and the error above, then try again.
    echo.
    pause
    exit /b 1
)

echo [What If Rugby Edition] Starting the app - your browser will open automatically...
python -m rugby_sim.webapp

pause
