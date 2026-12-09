<#
  Evidence RAG - mo ung dung web de test giao dien (du lieu thu nghiem 100 van ban).
  File nay ASCII de chay dung tren Windows PowerShell 5.1. Khong ghi mat khau o day.

  start  : bat PostgreSQL, Ollama, may chu web+API, roi mo trinh duyet.
  stop   : tat may chu web+API, Ollama va PostgreSQL (du lieu giu nguyen).
  status : xem dang chay hay khong.

  Duong dan lay tu vi tri file nay (khong hardcode o dia/duong dan tuyet doi).
  Thu muc cai dat chua EvidenceRAG\ duoc xac dinh theo thu tu:
    1) Tham so -ProgramsRoot hoac bien moi truong EVIDENCE_PROGRAMS_ROOT
    2) Thu muc tuong doi ke ben repo: ..\evidence-dev, ..\, .\
    3) Thu muc Programs cung o dia voi repo
#>
param(
    [ValidateSet('start', 'stop', 'status')][string]$Action = 'start',
    [int]$Port = 8000,
    [string]$Database = '',
    [string]$ProgramsRoot = $env:EVIDENCE_PROGRAMS_ROOT,
    [string]$DocumentStore = $env:EVIDENCE_DOCUMENT_STORE_ROOT,
    [switch]$NoBrowser
)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

$repo = $PSScriptRoot
$repoParent = Split-Path -Parent $repo

function Resolve-ProgramsRoot([string]$Explicit) {
    if (-not [string]::IsNullOrWhiteSpace($Explicit)) {
        return [IO.Path]::GetFullPath($Explicit).TrimEnd('\', '/')
    }
    $candidates = @(
        (Join-Path $repoParent 'evidence-dev'),
        $repoParent,
        $repo,
        (Join-Path (Split-Path -Qualifier $repo) 'Programs')
    )
    foreach ($cand in $candidates) {
        if ([string]::IsNullOrWhiteSpace($cand)) { continue }
        $eragCand = Join-Path $cand 'EvidenceRAG'
        if ((Test-Path -LiteralPath (Join-Path $eragCand 'postgresql') -PathType Container) -or
            (Test-Path -LiteralPath (Join-Path $eragCand 'secrets\postgres-dev.password') -PathType Leaf)) {
            return [IO.Path]::GetFullPath($cand).TrimEnd('\', '/')
        }
    }
    foreach ($cand in $candidates) {
        if ([string]::IsNullOrWhiteSpace($cand)) { continue }
        if (Test-Path -LiteralPath (Join-Path $cand 'EvidenceRAG') -PathType Container) {
            return [IO.Path]::GetFullPath($cand).TrimEnd('\', '/')
        }
    }
    return [IO.Path]::GetFullPath((Join-Path (Split-Path -Qualifier $repo) 'Programs')).TrimEnd('\', '/')
}

$programs = Resolve-ProgramsRoot $ProgramsRoot
$erag = Join-Path $programs 'EvidenceRAG'
$pgCtlFound = Get-ChildItem -Path (Join-Path $erag 'postgresql') -Filter 'pg_ctl.exe' -Recurse -Depth 2 -ErrorAction SilentlyContinue |
    Sort-Object FullName -Descending | Select-Object -First 1 -ExpandProperty FullName
$pgBin = if ($pgCtlFound) { Split-Path -Parent $pgCtlFound } else { Join-Path $erag 'postgresql\18.6\bin' }
$pgData = Join-Path $erag 'data\postgres-dev'
$pgPasswordFile = Join-Path $erag 'secrets\postgres-dev.password'
$pythonCandidates = @(
    (Join-Path $erag 'backend-venv\Scripts\python.exe'),
    (Join-Path $repo 'backend\.venv\Scripts\python.exe'),
    (Join-Path $repo '.venv\Scripts\python.exe')
)
$python = ($pythonCandidates | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | Select-Object -First 1)
if (-not $python) { $python = $pythonCandidates[0] }

$ollamaCandidates = @(
    $env:EVIDENCE_OLLAMA_EXE,
    (Join-Path $erag 'tools\ollama\ollama.exe'),
    (Join-Path $erag 'runtime\ollama\ollama.exe'),
    (Get-Command 'ollama' -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source)
) | Where-Object { -not [string]::IsNullOrWhiteSpace($_) }
$ollama = ($ollamaCandidates | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | Select-Object -First 1)

$ollamaModelCandidates = @(
    $env:OLLAMA_MODELS,
    (Join-Path $repo 'models\ollama'),
    (Join-Path $erag 'models\ollama'),
    (Join-Path $repoParent 'ollama-models')
) | Where-Object { -not [string]::IsNullOrWhiteSpace($_) }
$ollamaModels = ($ollamaModelCandidates | Where-Object { Test-Path -LiteralPath $_ -PathType Container } | Select-Object -First 1)
if (-not $ollamaModels) { $ollamaModels = Join-Path $erag 'models\ollama' }

$webRoot = Join-Path $repo 'frontend\dist'
$logDir = Join-Path $erag 'audit'
$repoHash = [Security.Cryptography.SHA256]::Create()
try {
    $ownerKey = ([BitConverter]::ToString($repoHash.ComputeHash([Text.Encoding]::UTF8.GetBytes($repo.ToLowerInvariant())))).Replace('-', '').Substring(0, 12)
} finally { $repoHash.Dispose() }
$ownerPrefix = Join-Path $logDir ("test-app-$ownerKey-$Port")
# OCR (optional): newest Tesseract under <Programs>\EvidenceRAG\tools\tesseract\<version>.
$ocrExe = Get-ChildItem -Path (Join-Path $erag 'tools\tesseract') -Filter 'tesseract.exe' -Recurse -Depth 1 -ErrorAction SilentlyContinue |
    Sort-Object FullName -Descending | Select-Object -First 1 -ExpandProperty FullName
$pgPort = 55432
$ollamaPort = 11434
$url = "http://127.0.0.1:$Port/"

function Test-Port([int]$p) {
    $c = New-Object Net.Sockets.TcpClient
    try { $c.Connect('127.0.0.1', $p); return $true } catch { return $false } finally { $c.Close() }
}
function Wait-Port([int]$p, [int]$seconds) {
    for ($i = 0; $i -lt $seconds -and -not (Test-Port $p); $i++) { Start-Sleep -Seconds 1 }
    return (Test-Port $p)
}
function Get-Health {
    try { return Invoke-RestMethod -Uri "${url}health" -TimeoutSec 3 } catch { return $null }
}
function Save-OwnedProcess([string]$Name, $Process) {
    if ($Process.HasExited) { return }
    $fresh = Get-Process -Id $Process.Id -ErrorAction SilentlyContinue
    if (-not $fresh -or $fresh.HasExited) { return }
    $exe = $fresh.Path
    if ($exe -and $exe -like '*\ntdll.dll') { $exe = $null }
    $state = @{
        repo = $repo
        pid = $fresh.Id
        name = $fresh.ProcessName
        executable = $exe
        started = $fresh.StartTime.ToUniversalTime().ToString('o')
    }
    [IO.File]::WriteAllText("$ownerPrefix-$Name.json", ($state | ConvertTo-Json -Compress), (New-Object Text.UTF8Encoding($false)))
}
function Get-OwnedProcess([string]$Name) {
    try {
        $state = Get-Content -LiteralPath "$ownerPrefix-$Name.json" -Raw -ErrorAction Stop | ConvertFrom-Json
        if ($state.repo -ne $repo) { return $null }
        $process = Get-Process -Id ([int]$state.pid) -ErrorAction Stop
        if ($process.StartTime.ToUniversalTime().ToString('o') -ne $state.started) { return $null }
        if ($state.name -and $process.ProcessName -ne $state.name) { return $null }
        if ($state.executable -and $state.executable -notlike '*\ntdll.dll' -and $process.Path -and ($process.Path -ine $state.executable)) { return $null }
        return $process
    } catch { return $null }
}
function Stop-OwnedProcess([string]$Name) {
    $process = Get-OwnedProcess $Name
    if (-not $process) { return 0 }
    # Only this launcher's recorded process tree; never select by a port or by name.
    & (Join-Path $env:SystemRoot 'System32\taskkill.exe') /PID $process.Id /T /F 2>$null | Out-Null
    if ($LASTEXITCODE -ne 0) { return 0 }
    Remove-Item -LiteralPath "$ownerPrefix-$Name.json" -ErrorAction SilentlyContinue
    return 1
}
function Stop-Backend([int]$p) {
    $count = Stop-OwnedProcess 'backend'
    for ($i = 0; $i -lt 10 -and (Test-Port $p); $i++) { Start-Sleep -Milliseconds 500 }
    return $count
}

if ($Action -eq 'status') {
    Write-Host ("PostgreSQL ({0}): {1}" -f $pgPort, $(if (Test-Port $pgPort) { 'dang chay' } else { 'dung' }))
    Write-Host ("Ollama ({0}):     {1}" -f $ollamaPort, $(if (Test-Port $ollamaPort) { 'dang chay' } else { 'dung' }))
    $h = Get-Health
    Write-Host ("Ung dung ({0}):   {1}" -f $Port, $(if ($h -and $h.status -eq 'ok') { "dang chay - $url" } else { 'dung' }))
    return
}

if ($Action -eq 'stop') {
    $stopped = Stop-Backend $Port
    Write-Host ("Da tat may chu ung dung ({0} tien trinh)." -f $stopped)
    $ollamaStopped = Stop-OwnedProcess 'ollama'
    Write-Host ("Da tat {0} Ollama do lan chay nay so huu; giu nguyen dich vu khac." -f $ollamaStopped)
    if ((Get-OwnedProcess 'postgres') -and (Test-Port $pgPort)) {
        & (Join-Path $pgBin 'pg_ctl.exe') stop -D $pgData -m fast -w -t 60 | Out-Null
        if ($LASTEXITCODE -ne 0) { throw 'Khong dung duoc PostgreSQL cua lan chay nay.' }
        Remove-Item -LiteralPath "$ownerPrefix-postgres.json" -ErrorAction SilentlyContinue
        Write-Host "Da tat PostgreSQL (du lieu duoc giu nguyen)."
    }
    return
}

# ---- start ----
if (-not (Test-Path -LiteralPath $erag -PathType Container)) {
    throw "Khong tim thay thu muc runtime EvidenceRAG tai: $erag. Dat bien moi truong EVIDENCE_PROGRAMS_ROOT hoac truyen -ProgramsRoot <thu_muc_chua_EvidenceRAG>."
}
foreach ($needed in @($python, (Join-Path $pgBin 'pg_ctl.exe'), $pgPasswordFile, (Join-Path $webRoot 'index.html'))) {
    if (-not (Test-Path -LiteralPath $needed)) {
        throw "Thieu: $needed (ProgramsRoot=$programs; co the dat EVIDENCE_PROGRAMS_ROOT hoac truyen -ProgramsRoot)"
    }
}
New-Item -ItemType Directory -Force -Path $logDir | Out-Null

Write-Host "[1/4] PostgreSQL..."
if (-not (Test-Port $pgPort)) {
    $pgArgs = "start -D `"$pgData`" -o `"-h 127.0.0.1 -p $pgPort`" -l `"$(Join-Path $logDir 'postgres-test-app.log')`" -t 60"
    Start-Process -FilePath (Join-Path $pgBin 'pg_ctl.exe') -ArgumentList $pgArgs -WindowStyle Hidden
    if (-not (Wait-Port $pgPort 60)) { throw "PostgreSQL khong khoi dong duoc. Xem $(Join-Path $logDir 'postgres-test-app.log')" }
    Start-Sleep -Seconds 2
    $postgresId = [int](Get-Content -LiteralPath (Join-Path $pgData 'postmaster.pid') -TotalCount 1)
    Save-OwnedProcess 'postgres' (Get-Process -Id $postgresId)
}

$pgPassword = (Get-Content -LiteralPath $pgPasswordFile -Raw).Trim()
$psqlExe = Join-Path $pgBin 'psql.exe'
$availableDbs = @()
if (Test-Path -LiteralPath $psqlExe -PathType Leaf) {
    $prevPgPassword = $env:PGPASSWORD
    try {
        $env:PGPASSWORD = $pgPassword
        $rawDbs = & $psqlExe -h 127.0.0.1 -p $pgPort -U evidence_dev_admin -d postgres -tAc "SELECT datname FROM pg_database WHERE NOT datistemplate ORDER BY datname;" 2>$null
        if ($LASTEXITCODE -eq 0 -and $rawDbs) {
            $availableDbs = @($rawDbs | ForEach-Object { $_.Trim() } | Where-Object { $_ })
        }
    } finally {
        if ($null -eq $prevPgPassword) { Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue } else { $env:PGPASSWORD = $prevPgPassword }
    }
}

if ([string]::IsNullOrWhiteSpace($Database)) {
    if ($availableDbs -contains 'evidence_rerank_eval') {
        $Database = 'evidence_rerank_eval'
    } elseif ($availableDbs -contains 'evidence_audit_700') {
        $Database = 'evidence_audit_700'
    } elseif ($availableDbs | Where-Object { $_ -like 'evidence_*' } | Select-Object -First 1) {
        $Database = ($availableDbs | Where-Object { $_ -like 'evidence_*' } | Select-Object -First 1)
    } else {
        $Database = 'postgres'
    }
} elseif ($availableDbs.Count -gt 0 -and -not ($availableDbs -contains $Database)) {
    throw ("Database '{0}' khong ton tai trong PostgreSQL. Cac database hien co: {1}" -f $Database, ($availableDbs -join ', '))
}

if (-not [string]::IsNullOrWhiteSpace($DocumentStore)) {
    $docStore = [IO.Path]::GetFullPath($DocumentStore)
} else {
    $docStoreCandidates = @()
    if ($Database -eq 'evidence_rerank_eval') {
        $docStoreCandidates += (Join-Path $erag 'data\rerank-eval\document-store')
    } elseif ($Database -eq 'evidence_audit_700') {
        $docStoreCandidates += (Join-Path $programs 'tmp\audit-doc-store-700')
    }
    $docStoreCandidates += (Join-Path $erag 'data\document-store')
    $docStore = ($docStoreCandidates | Where-Object { Test-Path -LiteralPath $_ -PathType Container } | Select-Object -First 1)
    if (-not $docStore) {
        $docStore = Join-Path $erag 'data\document-store'
        New-Item -ItemType Directory -Force -Path $docStore | Out-Null
    }
}

Write-Host "[2/4] Ollama (embedding va mo rong tu khoa)..."
if ($ollama -and (Test-Path -LiteralPath $ollama)) {
    if (-not (Test-Port $ollamaPort)) {
        $env:OLLAMA_MODELS = $ollamaModels
        $env:OLLAMA_HOST = "127.0.0.1:$ollamaPort"
        $ollamaProcess = Start-Process -FilePath $ollama -ArgumentList 'serve' -WindowStyle Hidden -PassThru `
            -RedirectStandardOutput (Join-Path $logDir 'ollama-test-app.out.log') `
            -RedirectStandardError (Join-Path $logDir 'ollama-test-app.err.log')
        Save-OwnedProcess 'ollama' $ollamaProcess
        if (-not (Wait-Port $ollamaPort 30)) { Write-Host "  Canh bao: Ollama khong len. Tim kiem theo nghia se khong chay." }
    }
    if (Test-Port $ollamaPort) {
        # load the embedding model now so the first search is not slow
        try {
            $body = @{ model = 'qwen3-embedding:0.6b'; prompt = 'khoi dong' } | ConvertTo-Json -Compress
            Invoke-RestMethod -Uri "http://127.0.0.1:$ollamaPort/api/embeddings" -Method Post -Body $body `
                -ContentType 'application/json' -TimeoutSec 90 | Out-Null
        } catch { Write-Host "  Canh bao: chua nap duoc model embedding." }
    }
} else {
    Write-Host "  Canh bao: khong thay Ollama; tim kiem theo nghia se khong chay."
}

Write-Host "[3/4] May chu web va API (cong $Port)..."
$health = Get-Health
if (-not ($health -and $health.status -eq 'ok')) {
    if (Test-Port $Port) { throw "Cong $Port dang bi chuong trinh khac dung. Doi cong: ung-dung-test.ps1 -Port 8100" }
    $pgPassword = (Get-Content -LiteralPath $pgPasswordFile -Raw).Trim()
    $env:DATABASE_URL = "postgresql://evidence_dev_admin:$([uri]::EscapeDataString($pgPassword))@127.0.0.1:$pgPort/$Database"
    $env:EVIDENCE_PROGRAMS_ROOT = $programs
    $env:EVIDENCE_DOCUMENT_STORE_ROOT = $docStore
    $env:EVIDENCE_WEB_ROOT = $webRoot
    $env:AI_OPERATING_MODE = 'LOCAL'
    $env:DEV_ALLOW_IN_MEMORY_STORE = 'false'
    $env:PYTHONPATH = Join-Path $repo 'backend'
    $env:PYTHONIOENCODING = 'utf-8'
    if ($ocrExe) { $env:EVIDENCE_OCR_EXECUTABLE = $ocrExe } else { Remove-Item Env:EVIDENCE_OCR_EXECUTABLE -ErrorAction SilentlyContinue }
    foreach ($name in 'EVIDENCE_RERANK_BACKEND', 'EVIDENCE_CROSS_ENCODER_URL', 'EVIDENCE_RERANK_DEFAULT',
        'EVIDENCE_SEMANTIC_RELATIVE_THRESHOLD', 'EVIDENCE_BOOTSTRAP_PASSWORD') {
        Remove-Item -LiteralPath "Env:$name" -ErrorAction SilentlyContinue
    }
    $backendProcess = Start-Process -FilePath $python -PassThru `
        -ArgumentList @('-m', 'uvicorn', 'app.main:create_app', '--factory', '--host', '127.0.0.1', '--port', "$Port") `
        -WorkingDirectory (Join-Path $repo 'backend') -WindowStyle Hidden `
        -RedirectStandardOutput (Join-Path $logDir 'test-app-backend.out.log') `
        -RedirectStandardError (Join-Path $logDir 'test-app-backend.err.log')
    for ($i = 0; $i -lt 90; $i++) {
        Start-Sleep -Seconds 1
        if ($backendProcess.HasExited) { break }
        $health = Get-Health
        if ($health -and $health.status -eq 'ok') { break }
    }
    if (-not ($health -and $health.status -eq 'ok')) {
        throw "May chu khong len. Xem $(Join-Path $logDir 'test-app-backend.err.log')"
    }
    Save-OwnedProcess 'backend' $backendProcess
}

Write-Host "[4/4] Mo trinh duyet..."
if (-not $NoBrowser) { Start-Process $url }

Write-Host ""
Write-Host "UNG DUNG DANG CHAY: $url"
Write-Host "Database: $Database | ProgramsRoot: $programs | DocumentStore: $docStore"
Write-Host "Tai khoan: chuyenvien (hoi dap/tim kiem), admin (quan tri), curator (nap van ban), reviewer (duyet)."
Write-Host "Cua so nay co the dong; ung dung van chay. De tat: bam Dung-ung-dung-test.bat"
