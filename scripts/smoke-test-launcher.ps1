# Run in a separate Windows PowerShell process. No PostgreSQL, Ollama or UAC.
param([Parameter(Mandatory)][string]$PythonExe)
$ErrorActionPreference = 'Stop'
$launcher = Join-Path (Split-Path -Parent $PSScriptRoot) 'ung-dung-test.ps1'
$stage = Join-Path $env:TEMP ("Evidence launcher " + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path "$stage\EvidenceRAG\audit" -Force | Out-Null
$reservation = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback, 0)
$reservation.Start()
$testPort = $reservation.LocalEndpoint.Port
$reservation.Stop()
. $launcher -ProgramsRoot $stage -Action status -Port $testPort
# Simulate recovery without touching the host's PostgreSQL installation.
& {
    function Get-LocalPostgresReadiness {
        if ($checks.Count -gt 1) { return $checks.Dequeue() }
        return $checks.Peek()
    }
    function Get-LocalPostgresStatus { return 0 }
    function Start-Process { throw 'Must not start a second PostgreSQL instance' }
    foreach ($sequence in @(@(0), @(1,1,0), @(1,2,0), @(2,0))) {
        $checks = [Collections.Queue]::new([int[]]$sequence)
        $owned = Start-LocalPostgres $stage $stage $testPort 'test.log' 5
        if ($owned -or $checks.Peek() -ne 0) { throw 'Incorrect PostgreSQL readiness or ownership' }
    }
    $checks = [Collections.Queue]::new([int[]]@(1))
    try {
        [void](Start-LocalPostgres $stage $stage $testPort 'test.log' 1)
        throw 'Expected PostgreSQL readiness timeout'
    } catch {
        if ($_.Exception.Message -notlike '*chua san sang*test.log*') { throw }
    }
    Write-Host 'PASS PostgreSQL ready, recovering, transient disconnect, pre-bind and timeout'
}
$python = (Resolve-Path -LiteralPath $PythonExe).Path
$env:PYTHONPATH = Join-Path $repo 'backend'
$env:DEV_ALLOW_IN_MEMORY_STORE = 'true'
$env:AI_OPERATING_MODE = 'LOCAL'
$env:EVIDENCE_PROGRAMS_ROOT = $stage
$env:EVIDENCE_DOCUMENT_STORE_ROOT = $stage
$env:DATABASE_URL = $null
$env:EVIDENCE_STATE_STORE_URL = $null
# Simulate the legacy access-denied branch. No OS command is launched here.
& {
    $AllowLegacyPrompt = $true
    $env:EVIDENCE_NO_PAUSE = '0'
    $fixture = [pscustomobject]@{
        Id=31415; StartTime=[datetime]::UtcNow; ProcessName='python'; HasExited=$false
    }
    function Get-OwnedProcess { return $fixture }
    function Test-ServiceListener { return (-not $fixture.HasExited) }
    function Invoke-TreeStop { return [pscustomobject]@{Code=128; Detail='Access is denied.'} }
    function Start-Process {
        param($FilePath, $Verb, $ArgumentList, $WindowStyle, [switch]$PassThru, $ErrorAction)
        if ($Verb -ne 'RunAs' -or $ArgumentList[4] -notlike '*\scripts\stop-legacy-backend.ps1"' -or
            $ArgumentList[6] -ne $fixture.Id -or $ArgumentList[8] -ne $fixture.StartTime.Ticks -or
            $ArgumentList[10] -ne $Port -or $ArgumentList.Count -ne 13) { throw 'Unexpected helper arguments' }
        if ($cancel) { throw 'simulated cancellation' }
        $fixture.HasExited=$true
        $mock=[pscustomobject]@{ExitCode=0}
        $mock | Add-Member ScriptMethod WaitForExit { return $true }
        return $mock
    }
    $marker = "$ownerPrefix-backend.json"
    @{pid=$fixture.Id; executable=$python; started=$fixture.StartTime.ToString('o')} |
        ConvertTo-Json | Set-Content -LiteralPath $marker -Encoding UTF8
    $cancel=$true
    try {
        [void](Stop-OwnedProcess 'backend' $Port)
        throw 'Canceled restart must stop'
    } catch {
        if ($_.Exception.Message -notlike '*simulated cancellation*') { throw }
    }
    if ($fixture.HasExited -or -not (Test-Path -LiteralPath $marker)) { throw 'State lost on cancel' }
    $cancel=$false
    if ((Stop-OwnedProcess 'backend' $Port) -ne 1 -or (Test-Path -LiteralPath $marker)) {
        throw 'Legacy retry failed'
    }
    Write-Host 'PASS simulated access denied, cancellation and consent'
}
function Invoke-TreeStop { throw 'unexpected forced termination' }
function Request-LegacyStop { throw 'unexpected elevation' }
foreach ($iteration in 1,2) {
    if (Test-ServiceListener $Port) { throw 'Test port busy' }
    $child = Start-TestBackend
    $record = Get-Content -LiteralPath "$ownerPrefix-backend.json" -Raw | ConvertFrom-Json
    try {
        if (-not $record.runId -or $record.runId -eq $previous) { throw 'Missing unique run ID' }
        $previous = $record.runId
        $ready = $false
        for ($attempt=0; $attempt -lt 20; $attempt++) {
            Start-Sleep -Milliseconds 500
            if ($child.HasExited) { break }
            if ((Get-Health).service -eq 'evidence-rag') { $ready=$true; break }
        }
        if (-not $ready) {
            Get-Content -LiteralPath "$logDir\test-app-backend.err.log" -Tail 12
            throw 'Test backend did not start'
        }
        if ((Stop-OwnedProcess 'backend' $Port) -ne 1 -or -not $child.HasExited -or
            (Test-ServiceListener $Port) -or (Test-Path -LiteralPath "$ownerPrefix-backend.json")) {
            throw 'Incomplete shutdown'
        }
        if (-not (Select-String -LiteralPath "$logDir\test-app-backend.err.log" -SimpleMatch 'Application shutdown complete.')) {
            throw 'Missing application shutdown'
        }
        Write-Host "PASS $iteration PID $($child.Id) port $Port health and graceful shutdown"
    } finally {
        if (-not $child.HasExited -and $record.runId) {
            New-Item -ItemType File -Path "$ownerPrefix-backend-$($record.runId).stop" -Force | Out-Null
        }
    }
}
