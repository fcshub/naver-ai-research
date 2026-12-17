@echo off
REM Allow phones on the same home network to open the app (port 8501).
REM Run once. Asks for administrator permission.
setlocal

net session >nul 2>&1
if errorlevel 1 (
    echo Requesting administrator permission...
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b 0
)

netsh advfirewall firewall delete rule name="Naver AI Research (Streamlit 8501)" >nul 2>&1
netsh advfirewall firewall add rule name="Naver AI Research (Streamlit 8501)" dir=in action=allow protocol=TCP localport=8501 profile=private
if errorlevel 1 (
    echo Failed to add the firewall rule.
    pause
    exit /b 1
)
echo Firewall rule added for Private networks (port 8501).
echo.

set "PUBLIC_COUNT=0"
for /f %%c in ('powershell -NoProfile -Command "@(Get-NetConnectionProfile | Where-Object NetworkCategory -eq 'Public').Count"') do set "PUBLIC_COUNT=%%c"
if "%PUBLIC_COUNT%"=="0" goto :done

echo Your current network is set to "Public". Windows blocks phones on Public networks.
echo Change it to "Private" ONLY if this is your own home/office network you trust.
choice /C YN /M "Change the current network to Private"
if errorlevel 2 goto :skipped
powershell -NoProfile -Command "Get-NetConnectionProfile | Where-Object NetworkCategory -eq 'Public' | Set-NetConnectionProfile -NetworkCategory Private"
echo Network changed to Private.
goto :done

:skipped
echo Not changed. Phones will not be able to connect while the network is Public.

:done
echo.
echo Start the app with run_windows.bat, open the sidebar (top-left arrow),
echo open the phone/QR section and scan the QR code with your phone.
pause
endlocal
