# One-time migration for a legacy Windows venv launcher. Never start services
# or read database credentials in this process. Recheck identity after UAC.
param(
    [Parameter(Mandatory)][int]$LauncherId,
    [Parameter(Mandatory)][long]$StartedTicks,
    [Parameter(Mandatory)][ValidateRange(1,65535)][int]$ServicePort,
    [Parameter(Mandatory)][string]$PythonPath
)
$ErrorActionPreference = 'Stop'
$launcher = Get-Process -Id $LauncherId -ErrorAction SilentlyContinue
if (-not $launcher) { exit 0 }
if ($launcher.ProcessName -ne 'python' -or $launcher.Path -ine $PythonPath -or
    $launcher.StartTime.ToUniversalTime().Ticks -ne $StartedTicks) { exit 10 }
$info = Get-CimInstance Win32_Process -Filter "ProcessId = $LauncherId" -OperationTimeoutSec 5
$command = '\s-m\s+uvicorn\s+app\.main:create_app\s+--factory\s+--host\s+127\.0\.0\.1\s+--port\s+' + $ServicePort + '\s*$'
if ($info.ExecutablePath -ine $PythonPath -or $info.CommandLine -notmatch $command) { exit 11 }
if ($launcher.HasExited) { exit 0 }
& (Join-Path $env:SystemRoot 'System32\taskkill.exe') /PID $LauncherId /T /F
exit $LASTEXITCODE
