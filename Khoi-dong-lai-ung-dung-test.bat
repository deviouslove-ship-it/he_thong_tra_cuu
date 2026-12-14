@echo off
rem Nap lai Web/API. Luu ket qua tam truoc khi chay.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0ung-dung-test.ps1" -Action restart -AllowLegacyPrompt %*
set "EVIDENCE_EXIT=%ERRORLEVEL%"
if not "%EVIDENCE_NO_PAUSE%"=="1" pause
exit /b %EVIDENCE_EXIT%
