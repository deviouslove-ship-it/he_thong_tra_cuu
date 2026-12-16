param(
    [Parameter(Mandatory = $true)]
    [string]$AppDir
)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$AppDir = $AppDir.TrimEnd('\')
$PortableScript = Join-Path $AppDir "tools\portable.ps1"
$IisSitePath = Join-Path $AppDir "iis_site"
$WebConfigPath = Join-Path $IisSitePath "web.config"
$ProxyDll = Join-Path $IisSitePath "bin\EvidenceReverseProxy.dll"
$EnvFile = Join-Path $AppDir "config\evidence.env"

function Write-Step([string]$Msg) {
    Write-Host ""
    Write-Host ">>> $Msg" -ForegroundColor Cyan
}

function Write-Ok([string]$Msg) {
    Write-Host "  [OK] $Msg" -ForegroundColor Green
}

function Write-Warn([string]$Msg) {
    Write-Host "  [CANH BAO] $Msg" -ForegroundColor Yellow
}

function Get-DefaultLanIp {
    try {
        $ips = Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
            Where-Object {
                $_.IPAddress -notlike "127.*" -and
                $_.IPAddress -notlike "169.254.*" -and
                $_.InterfaceAlias -notlike "*Loopback*" -and
                $_.InterfaceAlias -notlike "*vEthernet*"
            } |
            Sort-Object -Property InterfaceMetric
        if ($ips) {
            return @($ips | Select-Object -ExpandProperty IPAddress -Unique)
        }
    } catch {}
    return @()
}

function Get-HttpsPortFromEnv {
    $port = 8800
    if (Test-Path -LiteralPath $EnvFile) {
        foreach ($line in Get-Content -LiteralPath $EnvFile -Encoding UTF8) {
            $t = $line.Trim()
            if ($t -match '^EVIDENCE_HTTPS_PORT\s*=\s*(\d+)$') {
                $port = [int]$Matches[1]
            }
        }
    }
    return $port
}

if (-not (Test-Path -LiteralPath $PortableScript)) {
    throw "Khong tim thay file: $PortableScript"
}
if (-not (Test-Path -LiteralPath $ProxyDll)) {
    throw "Khong tim thay file: $ProxyDll"
}

$HttpsPort = Get-HttpsPortFromEnv

Write-Host "========================================================================" -ForegroundColor Green
Write-Host "  TU DONG CAU HINH HE THONG TRA CUU TREN WINDOWS SERVER (IIS + DNS)" -ForegroundColor Green
Write-Host "  (Chay song song an toan voi KPI System - khong de Site/Task/Port KPI)" -ForegroundColor Green
Write-Host "========================================================================" -ForegroundColor Green
Write-Host "  Thu muc cai dat : $AppDir"
Write-Host "  Cong nen HTTPS  : $HttpsPort (PostgreSQL 55433, Ollama 21434 - doc lap)"
Write-Host ""

$detectedIps = Get-DefaultLanIp
$defaultIp = if ($detectedIps.Count -gt 0) { $detectedIps[0] } else { "127.0.0.1" }
if ($detectedIps.Count -gt 0) {
    Write-Host ("  IP LAN phat hien: " + ($detectedIps -join ", "))
}

$domainInput = Read-Host "1. Nhap ten mien noi bo [mac dinh: tonghop.p11.bca]"
$Domain = if ([string]::IsNullOrWhiteSpace($domainInput)) { "tonghop.p11.bca" } else { $domainInput.Trim().ToLower() }
$Domain = $Domain -replace '^https?://', '' -replace '/.*$', ''

$ServerIp = ""
while (-not $ServerIp) {
    $ipInput = Read-Host "2. Nhap IP tinh cua may chu nay [mac dinh: $defaultIp]"
    $candidateIp = if ([string]::IsNullOrWhiteSpace($ipInput)) { $defaultIp } else { $ipInput.Trim() }
    $parsedIp = $null
    if ($candidateIp -match '^\d{1,3}(\.\d{1,3}){3}$' -and [Net.IPAddress]::TryParse($candidateIp, [ref]$parsedIp) -and $parsedIp.AddressFamily -eq [Net.Sockets.AddressFamily]::InterNetwork) {
        $ServerIp = $candidateIp
    } else {
        Write-Warn "'$candidateIp' khong phai dia chi IPv4 hop le (vd: $defaultIp). Hay bam Enter de dung mac dinh hoac nhap du 4 nhom so."
    }
}

$dnsInput = Read-Host "3. Tu dong cau hinh DNS Server tren may chu nay? (Y/N) [mac dinh: Y]"
$ConfigureDns = ([string]::IsNullOrWhiteSpace($dnsInput) -or $dnsInput.Trim().ToUpper() -eq "Y")

Write-Host ""
Write-Host "  Ten mien HTTPS : https://$Domain  (http://$Domain tu dong chuyen sang HTTPS)" -ForegroundColor White
Write-Host "  Truc tiep LAN  : https://${ServerIp}:${HttpsPort}/" -ForegroundColor White
Write-Host "  IP server      : $ServerIp" -ForegroundColor White
Write-Host ("  Cau hinh DNS   : " + $(if ($ConfigureDns) { "Co (giu nguyen zone/ban ghi KPI cu)" } else { "Khong (chi cau hinh IIS + hosts)" })) -ForegroundColor White
Write-Host ""

# ------------------------------------------------------------------
# 1. Bat Roles/Features can thiet (Windows Server offline)
# ------------------------------------------------------------------
Write-Step "[1/7] Kiem tra va bat tinh nang IIS / ASP.NET 4.x / DNS..."
$isWinServer = [bool](Get-Command Get-WindowsFeature -ErrorAction SilentlyContinue)
if ($isWinServer) {
    $features = @("Web-Server", "Web-Asp-Net45", "Web-Mgmt-Console", "Web-Scripting-Tools")
    if ($ConfigureDns) {
        $features += @("DNS", "RSAT-DNS-Server")
    }
    $missing = @()
    foreach ($feat in $features) {
        $f = Get-WindowsFeature -Name $feat -ErrorAction SilentlyContinue
        if ($f -and -not $f.Installed) {
            $missing += $feat
        }
    }
    if ($missing.Count -gt 0) {
        Write-Host ("  Dang bat tinh nang (offline): " + ($missing -join ", ") + "...")
        $res = Install-WindowsFeature -Name $missing -IncludeManagementTools:$false
        if ($res.Success) {
            Write-Ok ("Da bat: " + ($missing -join ", "))
        } else {
            Write-Warn "Mot so tinh nang chua tu bat duoc. Hay kiem tra Server Manager."
        }
    } else {
        Write-Ok "Tat ca tinh nang IIS/ASP.NET/DNS da san sang."
    }
} else {
    Write-Warn "May nay khong phai Windows Server - bo qua Install-WindowsFeature."
}

# ------------------------------------------------------------------
# 2. Cap quyen thu muc & dong bo cong backend vao iis_site\web.config
# ------------------------------------------------------------------
Write-Step "[2/7] Cap quyen thu muc, go block DLL va dong bo web.config..."
Get-ChildItem -LiteralPath $IisSitePath -Recurse -File -ErrorAction SilentlyContinue | Unblock-File -ErrorAction SilentlyContinue
& icacls $AppDir /grant "IIS_IUSRS:(RX)" "IUSR:(RX)" "Users:(RX)" /Q | Out-Null
foreach ($sub in "data", "logs", "run", "secrets", "backups") {
    $dir = Join-Path $AppDir $sub
    if (-not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
    & icacls $dir /grant "SYSTEM:(OI)(CI)F" /T /Q | Out-Null
}
& icacls $IisSitePath /grant "IIS_IUSRS:(OI)(CI)RX" "IUSR:(OI)(CI)R" "Users:(OI)(CI)RX" /T /Q | Out-Null

if (Test-Path -LiteralPath $WebConfigPath) {
    $wcText = [IO.File]::ReadAllText($WebConfigPath, [Text.Encoding]::UTF8)
    $wcUpdated = $wcText -replace '(<add\s+key="EvidenceBackendUrl"\s+value=")[^"]+(")', ("`$1https://127.0.0.1:${HttpsPort}`$2")
    if ($wcUpdated -notmatch 'key="ForceHttpsRedirect"') {
        $wcUpdated = $wcUpdated -replace '(</appSettings>)', ("    <add key=`"ForceHttpsRedirect`" value=`"true`" />`r`n  `$1")
    } else {
        $wcUpdated = $wcUpdated -replace '(<add\s+key="ForceHttpsRedirect"\s+value=")[^"]+(")', "`$1true`$2"
    }
    [IO.File]::WriteAllText($WebConfigPath, $wcUpdated, (New-Object Text.UTF8Encoding($false)))
    Write-Ok "Da dong bo EvidenceBackendUrl = https://127.0.0.1:${HttpsPort} & ForceHttpsRedirect=true trong iis_site\web.config."
}

# ------------------------------------------------------------------
# 3. Dang ky & khoi chay dich vu nen EvidenceRAG_Server (Scheduled Task)
# ------------------------------------------------------------------
Write-Step "[3/7] Dang ky va khoi chay dich vu nen EvidenceRAG_Server (doc lap KPI_System_Server)..."
& powershell.exe -NoProfile -ExecutionPolicy Bypass -File $PortableScript -Action install-service
if ($LASTEXITCODE -ne 0) {
    throw "Dang ky dich vu nen EvidenceRAG_Server that bai."
}

# Kiem tra backend HTTPS 127.0.0.1:<HttpsPort>/health
$pyExe = Join-Path $AppDir "runtime\python\python.exe"
$sitePkgs = Join-Path $AppDir "runtime\site-packages"
$backendDir = Join-Path $AppDir "app\backend"
$caFile = Join-Path $AppDir "secrets\tls\evidence-local-ca.crt"
$backendReady = $false
for ($i = 0; $i -lt 120; $i++) {
    if (Test-Path -LiteralPath $caFile) {
        $prevPyPath = $env:PYTHONPATH
        $env:PYTHONPATH = "$sitePkgs;$backendDir"
        try {
            $probeOut = & $pyExe -s -m app.tls probe --url "https://127.0.0.1:${HttpsPort}/health" --cafile $caFile --timeout 3 2>$null
            if ($LASTEXITCODE -eq 0 -and $probeOut -match '"status"\s*:\s*200') {
                $backendReady = $true
                break
            }
        } catch {} finally {
            $env:PYTHONPATH = $prevPyPath
        }
    }
    Start-Sleep -Seconds 2
}
if ($backendReady) {
    Write-Ok "He thong tra cuu nen dang chay on dinh tai https://127.0.0.1:${HttpsPort}"
    $firstLogin = Join-Path $AppDir "secrets\first-login.txt"
    if (Test-Path -LiteralPath $firstLogin) {
        Write-Host ""
        Write-Host "  [LUU Y] Thong tin dang nhap khoi tao lan dau luu tai: $firstLogin" -ForegroundColor Yellow
    }
} else {
    Write-Warn "Chua thay phan hoi sau 4 phut (lan dau khoi tao DB + AI co the lau hon). Kiem tra $AppDir\logs\launcher.log"
}

# ------------------------------------------------------------------
# 4. Tu dong cau hinh IIS HTTPS (443 SNI + HTTP 80 chuyen huong HTTPS) cho tonghop.p11.bca
# ------------------------------------------------------------------
Write-Step "[4/7] Cap chung chi HTTPS noi bo & cau hinh IIS Site HTTPS cho $Domain..."
Import-Module WebAdministration -ErrorAction Stop

$tlsDir = Join-Path $AppDir "secrets\tls"
if (-not (Test-Path -LiteralPath $tlsDir)) { New-Item -ItemType Directory -Path $tlsDir -Force | Out-Null }
$iisCaFile = Join-Path $tlsDir "evidence-iis-ca.crt"

# 4a. Tao hoac tai su dung Root CA noi bo cho IIS (RSA 2048 SHA-256, 10 nam)
$caSubject = "CN=Evidence RAG IIS Local CA"
$caCert = Get-ChildItem -Path Cert:\LocalMachine\My -ErrorAction SilentlyContinue |
    Where-Object { $_.Subject -eq $caSubject -and $_.HasPrivateKey -and $_.NotAfter -gt (Get-Date).AddDays(90) } |
    Sort-Object NotAfter -Descending |
    Select-Object -First 1

if (-not $caCert) {
    $caCert = New-SelfSignedCertificate `
        -Subject $caSubject `
        -FriendlyName "Evidence RAG IIS Local CA" `
        -CertStoreLocation "Cert:\LocalMachine\My" `
        -KeyAlgorithm RSA `
        -KeyLength 2048 `
        -HashAlgorithm SHA256 `
        -KeyUsage CertSign, CRLSign, DigitalSignature `
        -TextExtension @("2.5.29.19={critical}{text}CA=true&pathlength=1") `
        -NotAfter (Get-Date).AddYears(10) `
        -KeyExportPolicy Exportable
    Write-Ok "Da tao chung chi Root CA noi bo cho IIS: $caSubject"
} else {
    Write-Ok "Tai su dung Root CA noi bo cho IIS: $($caCert.Thumbprint)"
}

# Xuat chung chi cong khai CA (khong chua private key) ra secrets\tls\evidence-iis-ca.crt & cai vao Trusted Root may chu
Export-Certificate -Cert $caCert -FilePath $iisCaFile -Type CERT -Force | Out-Null
$certutilExe = Join-Path $env:SystemRoot "System32\certutil.exe"
& $certutilExe -addstore -f Root $iisCaFile | Out-Null
Write-Ok "Da xuat CA cong khai tai $iisCaFile va tin cay tren may chu."

# 4b. Tao chung chi may chu cho ten mien + IP (SAN day du, ky boi Root CA noi bo, 5 nam)
$sanList = @("dns=$Domain", "dns=localhost", "ipaddress=$ServerIp", "ipaddress=127.0.0.1")
if ($env:COMPUTERNAME -and $env:COMPUTERNAME -ne $Domain) {
    $sanList += "dns=$($env:COMPUTERNAME.ToLowerInvariant())"
}
$sanExt = "2.5.29.17={text}" + ($sanList -join "&")
$leafFriendly = "EvidenceRAG IIS ($Domain)"

# Go chung chi leaf cu cung FriendlyName de tranh trung lap
Get-ChildItem -Path Cert:\LocalMachine\My -ErrorAction SilentlyContinue |
    Where-Object { $_.FriendlyName -eq $leafFriendly } |
    Remove-Item -Force -ErrorAction SilentlyContinue

$leafCert = New-SelfSignedCertificate `
    -Subject "CN=$Domain" `
    -FriendlyName $leafFriendly `
    -Signer $caCert `
    -CertStoreLocation "Cert:\LocalMachine\My" `
    -KeyAlgorithm RSA `
    -KeyLength 2048 `
    -HashAlgorithm SHA256 `
    -KeyUsage DigitalSignature, KeyEncipherment `
    -TextExtension @("2.5.29.37={text}1.3.6.1.5.5.7.3.1", $sanExt) `
    -NotAfter (Get-Date).AddYears(5) `
    -KeyExportPolicy Exportable
Write-Ok "Da cap chung chi HTTPS cho $Domain + $ServerIp (Thumbprint: $($leafCert.Thumbprint))"

$poolName = "EvidenceRAG_Pool"
$siteName = "EvidenceRAG_System"

if (-not (Test-Path "IIS:\AppPools\$poolName")) {
    New-WebAppPool -Name $poolName | Out-Null
}
Set-ItemProperty "IIS:\AppPools\$poolName" -Name "managedRuntimeVersion" -Value "v4.0"
Set-ItemProperty "IIS:\AppPools\$poolName" -Name "managedPipelineMode" -Value 0  # Integrated
try {
    Set-ItemProperty "IIS:\AppPools\$poolName" -Name "startMode" -Value "AlwaysRunning"
    Set-ItemProperty "IIS:\AppPools\$poolName" -Name "processModel.idleTimeout" -Value ([TimeSpan]::FromMinutes(0))
} catch {}

& icacls $AppDir /grant "IIS AppPool\$($poolName):(RX)" /Q | Out-Null
& icacls $IisSitePath /grant "IIS AppPool\$($poolName):(OI)(CI)RX" /T /Q | Out-Null

# Chi thay the site cung ten EvidenceRAG_System hoac giu dung binding :80:<Domain> / :443:<Domain>
# TUYET DOI KHONG dung cham toi KPI_System hay ten mien kpi.p11.bca!
$existingSites = Get-Website
foreach ($s in $existingSites) {
    $hasSameBinding = $false
    foreach ($b in $s.Bindings.Collection) {
        if (($b.protocol -eq "http" -and $b.bindingInformation -match ":80:$([regex]::Escape($Domain))$") -or
            ($b.protocol -eq "https" -and $b.bindingInformation -match ":443:$([regex]::Escape($Domain))$")) {
            $hasSameBinding = $true
        }
    }
    if ($s.Name -eq $siteName -or $hasSameBinding) {
        Write-Host "  Dang thay the site IIS cu '$($s.Name)'..."
        Stop-Website -Name $s.Name -ErrorAction SilentlyContinue
        Remove-Website -Name $s.Name -ErrorAction SilentlyContinue
    }
}

# Tao site IIS voi binding HTTP 80 (de chuyen huong 301 -> HTTPS) va them binding HTTPS 443 SNI (SslFlags=1)
New-Website -Name $siteName `
    -PhysicalPath $IisSitePath `
    -ApplicationPool $poolName `
    -Port 80 `
    -HostHeader $Domain | Out-Null

New-WebBinding -Name $siteName -Protocol "https" -Port 443 -HostHeader $Domain -SslFlags 1 | Out-Null
$httpsBinding = Get-WebBinding -Name $siteName -Protocol "https" -Port 443 -HostHeader $Domain
$httpsBinding.AddSslCertificate($leafCert.Thumbprint, "my")

Start-WebAppPool -Name $poolName -ErrorAction SilentlyContinue
Start-Website -Name $siteName
Write-Ok "Da tao IIS Site '$siteName' -> https://$Domain (443 SNI) + http://$Domain (301 -> HTTPS), khong anh huong KPI_System"

# ------------------------------------------------------------------
# 5. Tu dong cau hinh DNS Server (giu nguyen zone & ban ghi KPI) + file hosts
# ------------------------------------------------------------------
Write-Step "[5/7] Cau hinh DNS cho ten mien $Domain -> $ServerIp..."
if ($ConfigureDns -and (Get-Command Get-DnsServerZone -ErrorAction SilentlyContinue)) {
    $dnsSvc = Get-Service -Name "DNS" -ErrorAction SilentlyContinue
    if ($dnsSvc -and $dnsSvc.Status -ne "Running") {
        Start-Service -Name "DNS"
    }

    $parts = $Domain.Split('.')
    if ($parts.Length -ge 3) {
        $hostPart = $parts[0]
        $zoneName = ($parts[1..($parts.Length - 1)] -join '.')
    } else {
        $hostPart = "."
        $zoneName = $Domain
    }

    $zone = Get-DnsServerZone -Name $zoneName -ErrorAction SilentlyContinue
    if (-not $zone) {
        Add-DnsServerPrimaryZone -Name $zoneName -ZoneFile "$zoneName.dns" -DynamicUpdate NonsecureAndSecure
        Write-Ok "Da tao DNS Primary Zone '$zoneName'."
    } else {
        Write-Ok "DNS Zone '$zoneName' da ton tai (giu nguyen toan bo ban ghi cu nhu kpi.$zoneName)."
    }

    $recordLookupName = if ($hostPart -eq ".") { "@" } else { $hostPart }
    $oldRecords = Get-DnsServerResourceRecord -ZoneName $zoneName -Name $recordLookupName -RRType A -ErrorAction SilentlyContinue
    if ($oldRecords) {
        foreach ($oldRec in $oldRecords) {
            Remove-DnsServerResourceRecord -ZoneName $zoneName -InputObject $oldRec -Force -ErrorAction SilentlyContinue
        }
    }

    Add-DnsServerResourceRecordA -ZoneName $zoneName -Name $hostPart -IPv4Address $ServerIp
    Write-Ok "Da tao DNS A Record: $Domain -> $ServerIp"
} elseif ($ConfigureDns) {
    Write-Warn "Khong tim thay module DnsServer. Bo qua cau hinh DNS Server."
}

$hostsFile = Join-Path $env:SystemRoot "System32\drivers\etc\hosts"
try {
    $lines = Get-Content -Path $hostsFile -ErrorAction SilentlyContinue
    $escapedDomain = [regex]::Escape($Domain)
    $filtered = @($lines | Where-Object { $_ -notmatch "^\s*\S+\s+$escapedDomain(\s|$)" })
    $filtered += "$ServerIp`t$Domain"
    Set-Content -Path $hostsFile -Value $filtered -Encoding Ascii
    & ipconfig /flushdns | Out-Null
    Write-Ok "Da cap nhat file hosts cuc bo ($ServerIp -> $Domain) va flush DNS."
} catch {
    Write-Warn "Khong ghi duoc file hosts: $($_.Exception.Message)"
}

# ------------------------------------------------------------------
# 6. Mo cong Firewall (rule rieng cua Evidence RAG, khong dong vao rule KPI)
# ------------------------------------------------------------------
Write-Step "[6/7] Mo cong Windows Firewall (rule rieng Evidence RAG)..."
& netsh advfirewall firewall delete rule name="Evidence RAG IIS HTTP (80)" | Out-Null
& netsh advfirewall firewall add rule name="Evidence RAG IIS HTTP (80)" dir=in action=allow protocol=TCP localport=80 | Out-Null
& netsh advfirewall firewall delete rule name="Evidence RAG IIS HTTPS (443)" | Out-Null
& netsh advfirewall firewall add rule name="Evidence RAG IIS HTTPS (443)" dir=in action=allow protocol=TCP localport=443 | Out-Null
& netsh advfirewall firewall delete rule name="Evidence RAG LAN (TCP $HttpsPort)" | Out-Null
& netsh advfirewall firewall add rule name="Evidence RAG LAN (TCP $HttpsPort)" dir=in action=allow protocol=TCP localport=$HttpsPort | Out-Null
if ($ConfigureDns) {
    & netsh advfirewall firewall delete rule name="Evidence RAG DNS (53 UDP)" | Out-Null
    & netsh advfirewall firewall add rule name="Evidence RAG DNS (53 UDP)" dir=in action=allow protocol=UDP localport=53 | Out-Null
    & netsh advfirewall firewall delete rule name="Evidence RAG DNS (53 TCP)" | Out-Null
    & netsh advfirewall firewall add rule name="Evidence RAG DNS (53 TCP)" dir=in action=allow protocol=TCP localport=53 | Out-Null
}
$fwPorts = if ($ConfigureDns) { "80, 443, $HttpsPort, 53" } else { "80, 443, $HttpsPort" }
Write-Ok "Da mo cong Firewall ($fwPorts)."

# ------------------------------------------------------------------
# 7. Kiem tra ket noi HTTPS qua IIS bang ten mien (bo qua proxy + luu log)
# ------------------------------------------------------------------
Write-Step "[7/7] Kiem tra truy cap HTTPS qua IIS (https://$Domain/health & 301 HTTP->HTTPS)..."
$iisLogFile = Join-Path $AppDir "logs\iis-setup.log"
$iisOk = $false
$iisErr = ""
$iisBody = ""
$redirectOk = $false
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

for ($i = 0; $i -lt 15; $i++) {
    try {
        $req = [Net.HttpWebRequest][Net.WebRequest]::Create("https://$Domain/health")
        $req.Method = "GET"
        $req.Proxy = $null
        $req.Timeout = 5000
        $req.ReadWriteTimeout = 5000
        $resp = $req.GetResponse()
        try {
            $sr = New-Object IO.StreamReader($resp.GetResponseStream(), [Text.Encoding]::UTF8)
            $iisBody = $sr.ReadToEnd()
            if ([int]$resp.StatusCode -eq 200) {
                $iisOk = $true
                break
            }
        } finally {
            $resp.Close()
        }
    } catch [Net.WebException] {
        $iisErr = $_.Exception.Message
        if ($_.Exception.Response) {
            try {
                $errResp = $_.Exception.Response
                $sr = New-Object IO.StreamReader($errResp.GetResponseStream(), [Text.Encoding]::UTF8)
                $iisBody = $sr.ReadToEnd()
                $errResp.Close()
            } catch {}
        }
    } catch {
        $iisErr = $_.Exception.Message
    }
    Start-Sleep -Seconds 1
}

try {
    $rReq = [Net.HttpWebRequest][Net.WebRequest]::Create("http://$Domain/health")
    $rReq.Method = "GET"
    $rReq.Proxy = $null
    $rReq.AllowAutoRedirect = $false
    $rReq.Timeout = 5000
    $rResp = $rReq.GetResponse()
    if ([int]$rResp.StatusCode -eq 301 -and $rResp.Headers["Location"] -like "https://$Domain*") {
        $redirectOk = $true
    }
    $rResp.Close()
} catch [Net.WebException] {
    if ($_.Exception.Response -and [int]$_.Exception.Response.StatusCode -eq 301) {
        $redirectOk = $true
    }
} catch {}

try {
    $diag = @(
        "Timestamp   : $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')"
        "Domain      : $Domain"
        "ServerIp    : $ServerIp"
        "HttpsPort   : $HttpsPort"
        "IIS_HTTPS   : $iisOk"
        "HTTP_301    : $redirectOk"
        "IIS_CA_File : $iisCaFile"
        "IIS_Error   : $iisErr"
        "IIS_Body    : $iisBody"
    )
    [IO.File]::WriteAllText($iisLogFile, ($diag -join "`r`n") + "`r`n", (New-Object Text.UTF8Encoding($false)))
} catch {}

Write-Host ""
Write-Host "========================================================================" -ForegroundColor Green
if ($iisOk) {
    Write-Host "  THANH CONG! HE THONG TRA CUU DA CHAY HTTPS CHUAN QUA TEN MIEN NOI BO:" -ForegroundColor Green
    Write-Host "  --> https://$Domain" -ForegroundColor Yellow
    if ($redirectOk) {
        Write-Host "  (Go http://$Domain se tu dong chuyen huong sang https://$Domain)" -ForegroundColor Cyan
    }
    Write-Host "  (Truc tiep cong nen HTTPS: https://${ServerIp}:${HttpsPort}/)" -ForegroundColor Cyan
} else {
    Write-Host "  DA HOAN TAT CAU HINH, NHUNG KIEM TRA HTTPS QUA IIS CHUA THANH CONG:" -ForegroundColor Yellow
    Write-Host "  Chi tiet: $iisErr" -ForegroundColor Red
    if ($iisBody) {
        $snippet = ($iisBody -replace '<[^>]+>', ' ' -replace '\s+', ' ').Trim()
        if ($snippet.Length -gt 300) { $snippet = $snippet.Substring(0, 300) + '...' }
        Write-Host "  Phan hoi IIS: $snippet" -ForegroundColor Yellow
    }
    Write-Host "  Da ghi chi tiet tai: $iisLogFile" -ForegroundColor Cyan
    Write-Host "  Hay kiem tra logs\iis-setup.log, logs\launcher.log hoac mo https://$Domain tren trinh duyet."
}
Write-Host "------------------------------------------------------------------------"
Write-Host "  DE CAC MAY TRAM TRONG LAN VAO https://$Domain KHONG BI CANH BAO:"
if ($ConfigureDns) {
    Write-Host "  1. Dat DNS Server cua may tram (hoac tren Router/DHCP) tro ve: $ServerIp"
    Write-Host "     (Hoac them vao file hosts may tram:  $ServerIp  $Domain)"
} else {
    Write-Host "  1. Tren DNS Server noi bo, tao ban ghi A Record:  $Domain  -->  $ServerIp"
}
Write-Host "  2. Cai chung chi CA noi bo 1 lan tren may tram (hoac day qua GPO):"
Write-Host "       $iisCaFile"
Write-Host "     (Hoac chep thu muc secrets\tls + Cai_Chung_Chi_HTTPS_May_Tram.bat chay 1 lan)"
Write-Host "  - KPI System (http://kpi.p11.bca, cong 8000) van hoat dong song song binh thuong."
Write-Host "========================================================================" -ForegroundColor Green
