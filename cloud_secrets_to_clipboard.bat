@echo off
REM Copies the Streamlit Cloud Secrets text (built from .env) to the clipboard.
cd /d "%~dp0"
".venv\Scripts\python.exe" -I "%~dp0cloud_secrets.py"
pause
