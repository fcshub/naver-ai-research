@echo off
REM One-time GitHub login for this PC (lets Claude update the GitHub repository).
"C:\Program Files\GitHub CLI\gh.exe" auth login --hostname github.com --git-protocol https --web
echo.
"C:\Program Files\GitHub CLI\gh.exe" auth status
echo.
echo If you see "Logged in to github.com", you can close this window.
pause
