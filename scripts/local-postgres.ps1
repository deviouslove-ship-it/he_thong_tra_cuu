# Shared by the Windows launchers. Keep ASCII for Windows PowerShell 5.1.
function Get-LocalPostgresReadiness([string]$BinDirectory, [int]$ServerPort) {
    $PSNativeCommandUseErrorActionPreference = $false
    & (Join-Path $BinDirectory 'pg_isready.exe') -q -h 127.0.0.1 -p $ServerPort -U evidence_dev_admin -d postgres -t 2
    return $LASTEXITCODE
}

function Get-LocalPostgresStatus([string]$BinDirectory, [string]$DataDirectory) {
    $PSNativeCommandUseErrorActionPreference = $false
    & (Join-Path $BinDirectory 'pg_ctl.exe') status -D $DataDirectory | Out-Null
    return $LASTEXITCODE
}

# Return true only for a server started by this invocation.
function Start-LocalPostgres(
    [string]$BinDirectory, [string]$DataDirectory, [int]$ServerPort, [string]$LogFile,
    [ValidateRange(1,3600)][int]$TimeoutSeconds = 120
) {
    $timer = [Diagnostics.Stopwatch]::StartNew()
    $ready = Get-LocalPostgresReadiness $BinDirectory $ServerPort
    if ($ready -eq 0) { return $false }
    $controller = $null
    # 1 = rejecting connections (e.g. recovery). 2 = no response, possibly
    # before the existing postmaster has bound its socket. Never start twice.
    if ($ready -eq 2) {
        $status = Get-LocalPostgresStatus $BinDirectory $DataDirectory
        if ($status -eq 3) {
            $arguments = 'start -D "{0}" -o "-h 127.0.0.1 -p {1}" -l "{2}" -w -t {3}' -f $DataDirectory, $ServerPort, $LogFile, $TimeoutSeconds
            $controller = Start-Process -FilePath (Join-Path $BinDirectory 'pg_ctl.exe') -ArgumentList $arguments -WindowStyle Hidden -PassThru
        } elseif ($status -ne 0) {
            throw "Khong kiem tra duoc PostgreSQL (pg_ctl status: $status). Xem $DataDirectory"
        }
    }
    $nextUpdate = 0
    while ($ready -in 1,2) {
        $elapsed = [int][Math]::Floor($timer.Elapsed.TotalSeconds)
        if ($elapsed -ge $TimeoutSeconds) {
            throw "PostgreSQL cong $ServerPort chua san sang sau $TimeoutSeconds giay (pg_isready: $ready). Xem $LogFile"
        }
        if ($elapsed -ge $nextUpdate) {
            Write-Host "Dang cho PostgreSQL nhan ket noi ($elapsed/$TimeoutSeconds giay)..."
            $nextUpdate = $elapsed + 10
        }
        # Wait for pg_ctl only, never for the long-lived postgres child.
        if ($controller -and -not $controller.HasExited) {
            if (-not $controller.WaitForExit(500)) { continue }
        } else {
            Start-Sleep -Milliseconds 500
        }
        if ($controller -and $controller.ExitCode -ne 0) {
            throw "Khong khoi dong duoc PostgreSQL (pg_ctl: $($controller.ExitCode)). Xem $LogFile"
        }
        $ready = Get-LocalPostgresReadiness $BinDirectory $ServerPort
    }
    if ($ready -ne 0) { throw "Loi kiem tra PostgreSQL (pg_isready: $ready). Xem $LogFile" }
    return ($null -ne $controller)
}

function Get-LocalDatabaseNames([string]$BinDirectory, [int]$ServerPort, [string]$PasswordFile) {
    $psqlExe = Join-Path $BinDirectory 'psql.exe'
    $password = (Get-Content -LiteralPath $PasswordFile -Raw).Trim()
    $previousPassword = $env:PGPASSWORD
    $previousTimeout = $env:PGCONNECT_TIMEOUT
    $previousPreference = $ErrorActionPreference
    $PSNativeCommandUseErrorActionPreference = $false
    try {
        $env:PGPASSWORD = $password
        $env:PGCONNECT_TIMEOUT = '5'
        # Windows PowerShell 5.1 treats redirected native stderr as errors.
        $ErrorActionPreference = 'Continue'
        $rows = & $psqlExe -X -w -h 127.0.0.1 -p $ServerPort -U evidence_dev_admin -d postgres -v ON_ERROR_STOP=1 -tAc 'SELECT datname FROM pg_database WHERE NOT datistemplate ORDER BY datname;' 2>$null
        $code = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $previousPreference
        $env:PGPASSWORD = $previousPassword
        $env:PGCONNECT_TIMEOUT = $previousTimeout
    }
    $names = @($rows | Where-Object { $_ } | ForEach-Object { $_.Trim() } | Where-Object { $_ })
    if ($code -ne 0 -or $names.Count -eq 0) {
        throw "Khong doc duoc danh sach database tren cong $ServerPort (psql: $code). Kiem tra ket noi va tai khoan PostgreSQL."
    }
    return $names
}
