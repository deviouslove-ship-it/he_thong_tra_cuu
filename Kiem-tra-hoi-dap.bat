@echo off
setlocal EnableExtensions DisableDelayedExpansion
pushd "%~dp0" || exit /b 1
set "PY="
if defined EVIDENCE_PROGRAMS_ROOT if exist "%EVIDENCE_PROGRAMS_ROOT%\EvidenceRAG\backend-venv\Scripts\python.exe" set "PY=%EVIDENCE_PROGRAMS_ROOT%\EvidenceRAG\backend-venv\Scripts\python.exe"
for %%P in ("..\evidence-dev" ".." "." "%~d0\Programs") do if not defined PY if exist "%%~fP\EvidenceRAG\backend-venv\Scripts\python.exe" set "PY=%%~fP\EvidenceRAG\backend-venv\Scripts\python.exe"
if not defined PY if exist "backend\.venv\Scripts\python.exe" set "PY=backend\.venv\Scripts\python.exe"
if not defined PY (
    echo Python environment not found. Check EVIDENCE_PROGRAMS_ROOT.
    popd
    pause
    exit /b 1
)
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
set "PYTHONPATH=backend"
set "DEV_ALLOW_IN_MEMORY_STORE=true"
set "AI_OPERATING_MODE=LOCAL"
set "EVIDENCE_TEST_DATABASE_URL="
set "DATABASE_URL="
if not exist "qa-local" mkdir "qa-local"
set "LOG=qa-local\checks-%RANDOM%-%RANDOM%.md"
if exist "%LOG%" exit /b 1
> "%LOG%" echo # Evidence RAG - Local QA %DATE% %TIME%
if errorlevel 1 exit /b 1
echo Local checks only. No live database, server restart or package changes.
echo Results in %LOG%
set "FAILED=0"
call :check -m pytest backend/tests/test_query_plan_regressions.py backend/tests/test_chat_answer.py backend/tests/test_phase2_focused_answer.py -q --tb=short
call :check -m ruff check backend/app backend/tests scripts
call :check -m mypy --config-file backend/pyproject.toml backend/app
call :check scripts/validate_architecture_invariants.py
call :check scripts/validate_migrations.py
call :check scripts/validate_no_literal_runtime_paths.py
call :check scripts/export_openapi.py --check
call :check -m pytest backend/tests -q --tb=short
echo Completed. Failed commands: %FAILED%. Log: %LOG%
>> "%LOG%" echo ## Completed - failed commands %FAILED%
popd
pause
exit /b %FAILED%

:check
echo Running %*
>> "%LOG%" echo ## %*
"%PY%" %* >> "%LOG%" 2>&1
set "RC=%ERRORLEVEL%"
>> "%LOG%" echo Exit code %RC%
if not "%RC%"=="0" set /a FAILED+=1 >nul
echo Exit code %RC%
exit /b 0
