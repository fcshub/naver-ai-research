@echo off
setlocal
cd /d "%~dp0"

REM Reuse an existing virtual environment when present.
if exist ".venv\Scripts\python.exe" goto :use_venv

REM Find Python 3.10+ using either the Python Launcher or PATH.
set "PYTHON_CMD="
where py >nul 2>nul
if not errorlevel 1 (
    py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)" >nul 2>nul
    if not errorlevel 1 set "PYTHON_CMD=py -3"
)

if not defined PYTHON_CMD (
    where python >nul 2>nul
    if not errorlevel 1 (
        python -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)" >nul 2>nul
        if not errorlevel 1 set "PYTHON_CMD=python"
    )
)

if not defined PYTHON_CMD goto :python_missing

%PYTHON_CMD% -m venv ".venv"
if errorlevel 1 goto :venv_error

goto :use_venv

:use_venv
set "PYTHON_EXE=.venv\Scripts\python.exe"

if not exist ".env" (
    copy /Y ".env.example" ".env" >nul
    if errorlevel 1 goto :setup_error
    start "" notepad.exe ".env"
    echo.
    echo A new .env file has been created. Add your API keys, save it, then run this file again.
    pause
    exit /b 0
)

"%PYTHON_EXE%" -m pip install --upgrade pip
if errorlevel 1 goto :install_error
"%PYTHON_EXE%" -m pip install --upgrade -r requirements.txt
if errorlevel 1 goto :install_error

"%PYTHON_EXE%" -m streamlit run app.py
if errorlevel 1 goto :app_error

goto :end

:python_missing
echo Python 3.10 or newer was not found.
echo Install Python 3.12 (64-bit) from the official page below.
echo During setup, check "Add python.exe to PATH".
start "" "https://www.python.org/downloads/windows/"
echo After installation, close this window and run run_windows.bat again.
pause
exit /b 1

:venv_error
echo Could not create the Python virtual environment.
echo Move this folder to Desktop or Documents and run the batch file again.
pause
exit /b 1

:setup_error
echo Could not create the .env file. Check folder permissions.
pause
exit /b 1

:install_error
echo Dependency installation failed. Check your internet connection and folder permissions.
pause
exit /b 1

:app_error
echo The app stopped with an error. Read the message above for details.
pause
exit /b 1

:end
endlocal
