@echo off
setlocal EnableExtensions
title Evidence RAG - Cai chung chi HTTPS noi bo (Local LAN CA)
rem Cai (hoac go) chung chi CA noi bo secrets\tls\evidence-local-ca.crt vao Windows Trusted Root
rem de trinh duyet Edge/Chrome tin cay HTTPS khong bao canh bao. Dung: Trust-LAN-CA.bat [remove]
set "EVR_MODE=add"
if /I "%~1"=="remove" set "EVR_MODE=remove"
fltmc >nul 2>&1
if errorlevel 1 (
    echo Can quyen Administrator de cai/go chung chi trong Trusted Root Certification Authorities.
    choice /C YN /M "Mo hop thoai xin quyen Administrator ngay bay gio"
    if errorlevel 2 exit /b 1
    "%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -Command "Start-Process -FilePath '%~f0' -ArgumentList '%EVR_MODE%' -Verb RunAs"
    exit /b 0
)
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0portable.ps1" -Action trust-ca -Path "%EVR_MODE%"
echo.
pause
