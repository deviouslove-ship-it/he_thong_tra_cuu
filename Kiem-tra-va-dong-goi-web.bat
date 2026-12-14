@echo off
setlocal EnableExtensions DisableDelayedExpansion
pushd "%~dp0frontend" || exit /b 1
set "NODE="
if defined EVIDENCE_PROGRAMS_ROOT if exist "%EVIDENCE_PROGRAMS_ROOT%\EvidenceRAG\runtimes\node\node.exe" set "NODE=%EVIDENCE_PROGRAMS_ROOT%\EvidenceRAG\runtimes\node\node.exe"
for %%P in ("..\..\evidence-dev" "..\.." ".." "%~d0\Programs") do if not defined NODE if exist "%%~fP\EvidenceRAG\runtimes\node\node.exe" set "NODE=%%~fP\EvidenceRAG\runtimes\node\node.exe"
if not defined NODE set "NODE=node.exe"
if not exist "..\qa-local" mkdir "..\qa-local"
set "RUN=web-%RANDOM%-%RANDOM%"
set "LOG=..\qa-local\%RUN%.md"
set "STAGE=..\qa-local\%RUN%"
if exist "%LOG%" exit /b 1
if exist "%STAGE%" exit /b 1
if exist "dist\%RUN%.tmp" exit /b 1
mkdir "%STAGE%" || exit /b 1
> "%LOG%" echo # Frontend QA %DATE% %TIME%
echo Results in qa-local\%RUN%.md
echo [1/5] TypeScript
"%NODE%" node_modules\typescript\bin\tsc --noEmit >> "%LOG%" 2>&1
if errorlevel 1 goto failed
>> "%LOG%" echo TypeScript OK
echo [2/5] ESLint
"%NODE%" node_modules\eslint\bin\eslint.js src --max-warnings=0 >> "%LOG%" 2>&1
if errorlevel 1 goto failed
>> "%LOG%" echo ESLint OK
echo [3/5] Vitest
set "NO_COLOR=1"
"%NODE%" node_modules\vitest\vitest.mjs run >> "%LOG%" 2>&1
if errorlevel 1 goto failed
>> "%LOG%" echo Vitest OK
echo [4/5] Build in staging folder
"%NODE%" node_modules\vite\bin\vite.js build --outDir "%STAGE%\new" >> "%LOG%" 2>&1
if errorlevel 1 goto failed
if not exist "%STAGE%\new\index.html" goto failed
if not exist "%STAGE%\new\assets\*.js" goto failed
if not exist "%STAGE%\new\assets\*.css" goto failed
echo [5/5] Keep existing assets and switch index last
if not exist "dist\index.html" goto failed
copy /b "dist\index.html" "%STAGE%\previous-index.html" >> "%LOG%" || goto failed
xcopy "%STAGE%\new\assets\*" "dist\assets" /E /I /Y /Q >> "%LOG%" 2>&1
if errorlevel 1 goto failed
copy /b "%STAGE%\new\index.html" "dist\%RUN%.tmp" >> "%LOG%" || goto failed
move /Y "dist\%RUN%.tmp" "dist\index.html" >> "%LOG%" || goto failed
>> "%LOG%" echo Web build published - previous index in %RUN%\previous-index.html
echo Passed. Reload the web app. No backend restart needed.
popd
pause
exit /b 0

:failed
>> "%LOG%" echo Frontend checks or staging failed - no index switch.
echo Failed. See qa-local\%RUN%.md
popd
pause
exit /b 1
