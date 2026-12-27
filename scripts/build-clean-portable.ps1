<#
.SYNOPSIS
  Builds a clean, self-contained All-in-One Windows Portable package for Evidence RAG
  (Web + FastAPI + Python 3.11 + PostgreSQL 18.6 + pgvector + Ollama + local AI models
  + Tesseract OCR + zero-dependency IIS Reverse Proxy & DNS setup for tonghop.p11.bca).

.DESCRIPTION
  Zero installation required on target Windows Server / PC. Coexists cleanly alongside
  KPI v1.3 (kpi.p11.bca, port 8000, KPI_System_Server, KPI_System IIS Site) by using
  isolated ports (HTTPS 8800, PostgreSQL 127.0.0.1:55433, Ollama 127.0.0.1:21434),
  isolated IIS site/pool (EvidenceRAG_System / EvidenceRAG_Pool -> tonghop.p11.bca),
  isolated Scheduled Task (EvidenceRAG_Server), and dedicated Windows Firewall rules.
  Starts with a clean database: first run creates DB, applies all 31 migrations,
  seeds 31 Vietnamese categories, 4 accounts (random password in secrets\first-login.txt),
  local Ollama AI profiles/routes, report stage policy (120s / 8192 tokens), and active
  1024-dim HNSW embedding index.
#>
param(
    [string]$ProgramsRoot = $env:EVIDENCE_PROGRAMS_ROOT,
    [Parameter(Mandatory = $true)][string]$OutputRoot,
    [string]$PackageName = 'EvidenceRAG_Portable',
    [string]$PythonVenv = '',
    [string]$TesseractDir = '',
    [string]$OllamaDir = '',
    [string]$OllamaModelsDir = '',
    [switch]$SkipWebBuild,
    [switch]$Force,
    [switch]$Zip,
    [string]$ScanOcrRoot = ''
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$repo = Split-Path -Parent $PSScriptRoot
$templates = Join-Path $repo 'deploy\lan-portable'
. (Join-Path $templates 'tools\portable-lib.ps1')

if ([string]::IsNullOrWhiteSpace($ProgramsRoot)) { throw 'Set EVIDENCE_PROGRAMS_ROOT or pass -ProgramsRoot.' }
$erag = Join-Path ([IO.Path]::GetFullPath($ProgramsRoot).TrimEnd('\', '/')) 'EvidenceRAG'
$outputRoot = [IO.Path]::GetFullPath($OutputRoot).TrimEnd('\', '/')
$package = Join-Path $outputRoot $PackageName
$work = Join-Path $outputRoot '.build-work-evidence-portable'
$markerName = '.evidence-rag-portable-build'
$startedAt = Get-Date

function Say([string]$Text) { Write-Host ("[{0:HH:mm:ss}] {1}" -f (Get-Date), $Text) }

if ($package.StartsWith($repo, [StringComparison]::OrdinalIgnoreCase) -or $repo.StartsWith($package, [StringComparison]::OrdinalIgnoreCase)) {
    throw 'Choose an output folder outside the source repository.'
}

# ---- locate toolchain pieces (all parameterized, zero hard-coded paths) ----
if (-not $PythonVenv) {
    $repoVenv = Join-Path $repo 'backend\.venv'
    $PythonVenv = if (Test-Path -LiteralPath (Join-Path $repoVenv 'pyvenv.cfg')) { $repoVenv } else { Join-Path $erag 'backend-venv' }
}
$sitePackages = Join-Path $PythonVenv 'Lib\site-packages'
$homeLine = Select-String -LiteralPath (Join-Path $PythonVenv 'pyvenv.cfg') -Pattern '^\s*home\s*=' | Select-Object -First 1
if (-not $homeLine) { throw "pyvenv.cfg has no home entry: $PythonVenv" }
$pythonHome = ($homeLine.Line -replace '^\s*home\s*=\s*', '').Trim()

$pgRoots = @(Get-ChildItem -LiteralPath (Join-Path $erag 'postgresql') -Directory | Where-Object { Test-Path -LiteralPath (Join-Path $_.FullName 'bin\pg_ctl.exe') })
if ($pgRoots.Count -ne 1) { throw "Expected exactly one PostgreSQL under $(Join-Path $erag 'postgresql'), found $($pgRoots.Count)." }
$pgHome = $pgRoots[0].FullName

if (-not $OllamaDir) { $OllamaDir = Join-Path $erag 'tools\ollama' }
if (-not $TesseractDir) {
    $tessParent = Join-Path $erag 'tools\tesseract'
    if (Test-Path -LiteralPath $tessParent) {
        $tessRoots = @(Get-ChildItem -LiteralPath $tessParent -Directory | Where-Object { Test-Path -LiteralPath (Join-Path $_.FullName 'tesseract.exe') })
        if ($tessRoots.Count -ge 1) { $TesseractDir = $tessRoots[0].FullName }
    }
}
if (-not $OllamaModelsDir) {
    $repoModels = Join-Path $repo 'models\ollama'
    $OllamaModelsDir = if (Test-Path -LiteralPath $repoModels) { $repoModels } else { Join-Path $erag 'models\ollama' }
}

$frontendDir = Join-Path $repo 'frontend'
$distDir = Join-Path $frontendDir 'dist'

foreach ($required in $pythonHome, $sitePackages, $OllamaDir, $TesseractDir, $OllamaModelsDir,
    (Join-Path $pgHome 'lib\vector.dll'), (Join-Path $pgHome 'share\extension\vector.control'),
    (Join-Path $OllamaDir 'ollama.exe'), (Join-Path $TesseractDir 'tesseract.exe')) {
    if (-not $required -or -not (Test-Path -LiteralPath $required)) { throw "Missing required asset: $required" }
}

# ---- output folder ----
New-Item -ItemType Directory -Force $outputRoot, $work | Out-Null
if (Test-Path -LiteralPath $package) {
    if (-not $Force) { throw "Package folder exists: ${package} (use -Force to replace)." }
    if (-not (Test-Path -LiteralPath (Join-Path $package $markerName))) { throw "Refusing to delete ${package}: not built by this script." }
    if (Test-Path -LiteralPath (Join-Path $package 'data\postgres')) { throw "${package} holds live data\postgres; move or stop it first." }
    Remove-Item -LiteralPath $package -Recurse -Force
}
New-Item -ItemType Directory -Force $package | Out-Null
Write-Utf8File (Join-Path $package $markerName) 'incomplete build'

function Copy-Tree([string]$Source, [string]$Target, [string[]]$ExcludeDirs = @(), [string[]]$ExcludeFiles = @()) {
    $opts = @('/E', '/NFL', '/NDL', '/NJH', '/NJS', '/NP', '/R:2', '/W:2', '/COPY:DAT', '/DCOPY:DAT')
    if ($ExcludeDirs.Count -gt 0) { $opts += '/XD'; $opts += $ExcludeDirs }
    if ($ExcludeFiles.Count -gt 0) { $opts += '/XF'; $opts += $ExcludeFiles }
    & robocopy.exe $Source $Target @opts | Out-Null
    if ($LASTEXITCODE -ge 8) { throw "robocopy failed ($LASTEXITCODE): $Source" }
    $global:LASTEXITCODE = 0
}

function Write-TextAsset([string]$Source, [string]$Target, [bool]$Bom) {
    $text = [IO.File]::ReadAllText($Source, [Text.Encoding]::UTF8)
    $text = ($text -replace "`r`n", "`n") -replace "`n", "`r`n"
    New-Item -ItemType Directory -Force (Split-Path -Parent $Target) | Out-Null
    [IO.File]::WriteAllText($Target, $text, (New-Object Text.UTF8Encoding($Bom)))
}

function Write-LiteralText([string]$Target, [string]$Content, [bool]$Bom) {
    $text = ($Content -replace "`r`n", "`n") -replace "`n", "`r`n"
    New-Item -ItemType Directory -Force (Split-Path -Parent $Target) | Out-Null
    [IO.File]::WriteAllText($Target, $text, (New-Object Text.UTF8Encoding($Bom)))
}

# ---- 1. web app ----
if (-not $SkipWebBuild) {
    Say 'Building web frontend (npm run build)...'
    Push-Location $frontendDir
    try {
        & npm.cmd run build | Out-Null
        if ($LASTEXITCODE -ne 0) { throw 'Frontend build failed.' }
    } finally { Pop-Location }
}
if (-not (Test-Path -LiteralPath (Join-Path $distDir 'index.html'))) { throw "No built web app at $distDir." }
Say 'Copying web app...'
Copy-Tree $distDir (Join-Path $package 'app\web') @() @('*.map', 'config.example.json')

# ---- 2. backend & clean bootstrap scripts ----
Say 'Copying backend & scripts...'
Copy-Tree (Join-Path $repo 'backend\app') (Join-Path $package 'app\backend\app') @('__pycache__')
if ($ScanOcrRoot) {
    $scanTarget = Join-Path $package 'app\backend\scan-ocr'
    Copy-Tree $ScanOcrRoot $scanTarget
    & (Join-Path $PythonVenv 'Scripts\python.exe') -B (Join-Path $PSScriptRoot 'prepare_scan_ocr.py') $scanTarget --verify
    if ($LASTEXITCODE -ne 0) { throw 'Scan OCR module verification failed.' }
}
New-Item -ItemType Directory -Force (Join-Path $package 'app\scripts') | Out-Null
foreach ($script in 'bootstrap_clean_portable.py', 'seed_local_runtime.py', 'sync_vietnam_categories.py', 'import_official_corpus.py', 'rebuild_node_tree.py') {
    Copy-Item -LiteralPath (Join-Path $repo "scripts\$script") -Destination (Join-Path $package 'app\scripts') -Force
}

# ---- 3. runtimes ----
Say 'Copying Python 3.11...'
Copy-Tree $pythonHome (Join-Path $package 'runtime\python') `
    @('__pycache__', 'include', 'libs', 'tcl', 'Scripts', 'test', 'idlelib', 'turtledemo', 'tkinter', 'site-packages', 'ensurepip') `
    @('*.pyc', '_tkinter.pyd', 'tcl*.dll', 'tk*.dll', 'pythonw.exe')

Say 'Copying Python packages (runtime dependencies only)...'
Copy-Tree $sitePackages (Join-Path $package 'runtime\site-packages') `
    @('__pycache__', 'mypy', 'mypyc', 'mypy-*.dist-info', 'mypy_extensions*', '_pytest', 'pytest', 'pytest-*.dist-info',
      'pytest_asyncio*', 'pluggy*', 'iniconfig*', 'ruff', 'ruff-*.dist-info', 'pip', 'pip-*.dist-info', 'setuptools*', 'wheel*',
      'pkg_resources', '_distutils_hack', 'vietnamese_evidence_agent*') `
    @('*.pyc', '_virtualenv.pth', '_virtualenv.py', 'distutils-precedence.pth', 'direct_url.json', 'ruff.exe', '*.pth')

Say 'Copying PostgreSQL 18.6 + pgvector + VC++ DLLs...'
Copy-Tree $pgHome (Join-Path $package 'runtime\postgresql') @('include', 'doc', 'symbols', 'pgAdmin 4', 'installer') @('*.pdb', 'wx*.dll', 'stackbuilder.exe')
foreach ($dll in 'vcruntime140.dll', 'vcruntime140_1.dll') {
    $from = Join-Path $pythonHome $dll
    if (-not (Test-Path -LiteralPath $from)) { $from = Join-Path $env:SystemRoot "System32\$dll" }
    if (-not (Test-Path -LiteralPath $from)) { throw "Missing $dll" }
    Copy-Item -LiteralPath $from -Destination (Join-Path $package 'runtime\postgresql\bin') -Force
}
$msvcp = Join-Path $env:SystemRoot 'System32\msvcp140.dll'
if (-not (Test-Path -LiteralPath $msvcp)) { throw 'msvcp140.dll not found in System32.' }
Copy-Item -LiteralPath $msvcp -Destination (Join-Path $package 'runtime\postgresql\bin') -Force

Say 'Copying Ollama runtime...'
Copy-Tree $OllamaDir (Join-Path $package 'runtime\ollama')

Say 'Copying Tesseract OCR (vie, eng, osd)...'
Copy-Tree $TesseractDir (Join-Path $package 'runtime\tesseract') @('doc', 'script') `
    @('ambiguous_words.exe', 'classifier_tester.exe', 'cntraining.exe', 'combine_lang_model.exe', 'combine_tessdata.exe', 'dawg2wordlist.exe',
      'lstmeval.exe', 'lstmtraining.exe', 'merge_unicharsets.exe', 'mftraining.exe', 'set_unicharset_properties.exe', 'shapeclustering.exe',
      'tesseract-uninstall.exe', 'text2image.exe', 'unicharset_extractor.exe', 'winpath.exe', 'wordlist2dawg.exe', '*.html', '*.jar',
      'enm.traineddata', 'equ.traineddata', 'lat.traineddata')

Say 'Copying local AI models (Ollama store)...'
Copy-Tree $OllamaModelsDir (Join-Path $package 'models\ollama')

# ---- 4. IIS Reverse Proxy (zero-dependency ASP.NET 4.x, like KPI v1.3) ----
Say 'Compiling IIS Reverse Proxy (EvidenceReverseProxy.dll)...'
$iisSiteTarget = Join-Path $package 'iis_site'
New-Item -ItemType Directory -Force (Join-Path $iisSiteTarget 'bin') | Out-Null
Write-TextAsset (Join-Path $templates 'iis_site\web.config') (Join-Path $iisSiteTarget 'web.config') $false
$cscExe = Join-Path $env:SystemRoot 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
if (-not (Test-Path -LiteralPath $cscExe)) { $cscExe = Join-Path $env:SystemRoot 'Microsoft.NET\Framework\v4.0.30319\csc.exe' }
if (-not (Test-Path -LiteralPath $cscExe)) { throw 'Missing .NET 4.x csc.exe to compile EvidenceReverseProxy.dll.' }
$proxyCs = Join-Path $templates 'iis_site\EvidenceReverseProxy.cs'
$proxyDllOut = Join-Path $iisSiteTarget 'bin\EvidenceReverseProxy.dll'
$rc = Invoke-Tool -Exe $cscExe -Arguments @(
    '/nologo', '/target:library', '/optimize+', '/platform:anycpu',
    '/r:System.dll', '/r:System.Web.dll', '/r:System.Configuration.dll',
    "/out:$proxyDllOut", $proxyCs
) -OutFile (Join-Path $work 'csc.out.txt') -ErrFile (Join-Path $work 'csc.err.txt') -TimeoutSeconds 60
if ($rc -ne 0 -or -not (Test-Path -LiteralPath $proxyDllOut)) {
    throw "Failed to compile EvidenceReverseProxy.dll: $(Read-TextOrEmpty (Join-Path $work 'csc.out.txt')) $(Read-TextOrEmpty (Join-Path $work 'csc.err.txt'))"
}

# ---- 5. launchers, config, Vietnamese 1-click BAT files (KPI v1.3 UX) ----
Say 'Writing launchers, config, and 1-click BAT files...'
foreach ($file in 'portable.ps1', 'portable-lib.ps1', 'setup_iis_dns.ps1') {
    Write-TextAsset (Join-Path $templates "tools\$file") (Join-Path $package "tools\$file") $true
}
foreach ($file in 'Allow-LAN-Firewall.bat', 'Trust-LAN-CA.bat', 'Verify-Package.bat', 'Status.bat') {
    Write-TextAsset (Join-Path $templates "tools\$file") (Join-Path $package "tools\$file") $false
}
# Clean portable default config: AI timeout 120s so Report Synthesis (<=120s) works smoothly out of the box
$envContent = [IO.File]::ReadAllText((Join-Path $templates 'config\evidence.env'), [Text.Encoding]::UTF8)
$envContent = $envContent -replace '(?m)^#?EVIDENCE_AI_TIMEOUT_SECONDS=.*$', 'EVIDENCE_AI_TIMEOUT_SECONDS=120'
Write-LiteralText (Join-Path $package 'config\evidence.env') $envContent $true
Copy-Item -LiteralPath (Join-Path $templates 'config\ocr-probe.png') -Destination (Join-Path $package 'config\ocr-probe.png') -Force

# 1-click Vietnamese root BAT files (consistent with KPI_Portable)
Write-LiteralText (Join-Path $package 'Chay_He_Thong.bat') @'
@echo off
setlocal EnableExtensions
title He thong tra cuu (Evidence RAG) - Khoi dong
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\portable.ps1" -Action start -OpenBrowser
echo.
pause
'@ $false

Write-LiteralText (Join-Path $package 'Dung_He_Thong.bat') @'
@echo off
setlocal EnableExtensions
title He thong tra cuu (Evidence RAG) - Dung may chu
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\portable.ps1" -Action stop
echo.
pause
'@ $false

Write-LiteralText (Join-Path $package 'Trang_Thai_He_Thong.bat') @'
@echo off
setlocal EnableExtensions
title He thong tra cuu (Evidence RAG) - Trang thai
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\portable.ps1" -Action status
echo.
pause
'@ $false

Write-LiteralText (Join-Path $package 'Mo_Cong_Firewall_LAN.bat') @'
@echo off
setlocal EnableExtensions
title Mo cong Firewall LAN cho He thong tra cuu (TCP 8800)
net session >nul 2>&1
if errorlevel 1 (
    echo [LOI] Vui long nhap chuot phai vao file nay va chon "Run as administrator"!
    pause
    exit /b 1
)
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\portable.ps1" -Action firewall -Path add
echo.
pause
'@ $false

Write-LiteralText (Join-Path $package 'Cai_Chung_Chi_HTTPS_May_Tram.bat') @'
@echo off
setlocal EnableExtensions
title Cai chung chi CA noi bo cho He thong tra cuu
net session >nul 2>&1
if errorlevel 1 (
    echo [LOI] Vui long nhap chuot phai vao file nay va chon "Run as administrator"!
    pause
    exit /b 1
)
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\portable.ps1" -Action trust-ca -Path add
echo.
pause
'@ $false

Write-LiteralText (Join-Path $package 'Cai_Dat_Chay_Nen_Windows.bat') @'
@echo off
chcp 65001 >nul
setlocal EnableExtensions
title Cai dat chay nen Windows cho He thong tra cuu
net session >nul 2>&1
if errorlevel 1 (
    echo [LOI] Vui long nhap chuot phai vao file nay va chon "Run as administrator"!
    pause
    exit /b 1
)
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\portable.ps1" -Action install-service
echo.
pause
'@ $false

Write-LiteralText (Join-Path $package 'Go_Cai_Dat_Chay_Nen_Windows.bat') @'
@echo off
chcp 65001 >nul
setlocal EnableExtensions
title Go cai dat chay nen Windows cho He thong tra cuu
net session >nul 2>&1
if errorlevel 1 (
    echo [LOI] Vui long nhap chuot phai vao file nay va chon "Run as administrator"!
    pause
    exit /b 1
)
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\portable.ps1" -Action uninstall-service
echo.
echo [HOAN TAT] Ban co the nang cap hoac di chuyen thu muc EvidenceRAG_Portable.
echo (KPI_System_Server va cac ung dung khac khong bi anh huong.)
pause
'@ $false

Write-LiteralText (Join-Path $package 'Tu_Dong_Cau_Hinh_IIS_DNS.bat') @'
@echo off
chcp 65001 >nul
setlocal EnableExtensions
title Tu dong cau hinh IIS + DNS cho He thong tra cuu (tonghop.p11.bca)

set "EVR_APP_DIR=%~dp0"
if "%EVR_APP_DIR:~-1%"=="\" set "EVR_APP_DIR=%EVR_APP_DIR:~0,-1%"

net session >nul 2>&1
if errorlevel 1 (
    echo ============================================================
    echo [LOI] Vui long nhap chuot phai vao file nay va chon:
    echo       "Run as administrator"
    echo ============================================================
    echo.
    pause
    exit /b 1
)

if not exist "%EVR_APP_DIR%\tools\setup_iis_dns.ps1" (
    echo [LOI] Khong tim thay file tools\setup_iis_dns.ps1!
    pause
    exit /b 1
)

"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%EVR_APP_DIR%\tools\setup_iis_dns.ps1" -AppDir "%EVR_APP_DIR%"
echo.
pause
'@ $false

Write-LiteralText (Join-Path $package 'Sao_Luu_Du_Lieu.bat') @'
@echo off
setlocal EnableExtensions
title He thong tra cuu - Sao luu du lieu
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\portable.ps1" -Action backup -Path "%~1"
echo.
pause
'@ $false

Write-LiteralText (Join-Path $package 'Khoi_Phuc_Du_Lieu.bat') @'
@echo off
setlocal EnableExtensions
title He thong tra cuu - Khoi phuc du lieu
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\portable.ps1" -Action restore -Path "%~1"
echo.
pause
'@ $false

Write-LiteralText (Join-Path $package 'HUONG_DAN_SU_DUNG.txt') @'
========================================================================
  HỆ THỐNG TRA CỨU, TỔNG HỢP VÀ PHÂN TÍCH VĂN BẢN - BẢN PORTABLE OFFLINE
  (Dữ liệu sạch · All-in-One · Chạy song song an toàn với KPI v1.3)
========================================================================

1. KHÔNG CẦN CÀI ĐẶT BẤT KỲ PHẦN MỀM NÀO:
   - Chép TOÀN BỘ thư mục "EvidenceRAG_Portable" lên máy chủ (đặt ở gốc ổ đĩa, đường dẫn ngắn không dấu)
     — KHÔNG cần cài Python, PostgreSQL, Ollama, Tesseract, Node.js, NSSM,
     ARR, URL Rewrite hay kết nối Internet.
   - Đã tích hợp sẵn: Python 3.11 + thư viện, PostgreSQL 18.6 + pgvector,
     Tesseract OCR (vie+eng+osd), Ollama + 3 model AI cục bộ (qwen3.5:4b,
     qwen3-embedding:0.6b, qwen3-reranker:0.6b) và Reverse Proxy IIS.

2. CHẠY NHANH 1-CLICK (KHÔNG DÙNG IIS):
   - Nhấp đúp:  Chay_He_Thong.bat
   - Lần chạy đầu tiên (mất ~1–2 phút) hệ thống tự động:
       * Khởi tạo PostgreSQL 18.6 + pgvector riêng tại data\postgres\
       * Áp dụng đủ 31 migration, tạo sẵn 31 danh mục chuẩn Việt Nam
       * Tạo 4 tài khoản (admin, curator, reviewer, chuyenvien) với mật khẩu
         ngẫu nhiên in ra màn hình và lưu tại: secrets\first-login.txt
         (bắt buộc đổi mật khẩu ở lần đăng nhập đầu)
       * Tự cấu hình sẵn model AI cục bộ (qwen3.5:4b + qwen3-embedding:0.6b)
       * Tự tạo chứng chỉ HTTPS nội bộ tại secrets\tls\
   - Mở trực tiếp trên trình duyệt: https://<IP_máy_chủ>:8800/
   - Mở tường lửa LAN 1 lần (chuột phải Run as administrator):
       Mo_Cong_Firewall_LAN.bat
   - Dừng hệ thống an toàn (không ảnh hưởng KPI hay phần mềm khác):
       Dung_He_Thong.bat

3. TRIỂN KHAI TRÊN WINDOWS SERVER + IIS + DNS (TÊN MIỀN tonghop.p11.bca):
   - Chạy song song 100% an toàn với KPI System (kpi.p11.bca, cổng 8000):
       * Bước 1: Chép nguyên thư mục EvidenceRAG_Portable lên máy chủ.
       * Bước 2: Nhấp chuột phải vào "Tu_Dong_Cau_Hinh_IIS_DNS.bat"
                 → chọn "Run as administrator".
       * Bước 3: Bấm Enter nhận mặc định tên miền "tonghop.p11.bca"
                 và IP máy chủ đã tự dò.
   - Script tự động:
       * Bật IIS / ASP.NET 4.x / DNS (offline, bỏ qua nếu KPI đã bật sẵn)
       * Đăng ký dịch vụ nền tự khởi động cùng Windows: EvidenceRAG_Server
         (cổng nội bộ HTTPS 8800, PostgreSQL 55433, Ollama 21434 — tách biệt
         hoàn toàn với KPI_System_Server cổng 8000)
       * Tạo IIS Site "EvidenceRAG_System" & AppPool "EvidenceRAG_Pool" cho
         tên miền tonghop.p11.bca (giữ nguyên KPI_System / kpi.p11.bca)
       * Thêm bản ghi DNS A Record "tonghop.p11.bca" vào zone "p11.bca"
         (giữ nguyên bản ghi "kpi.p11.bca")
       * Mở Firewall quy tắc riêng của Evidence RAG và tự kiểm tra /health.
   - Sau khi xong, các máy trạm trong LAN chỉ cần gõ:
       http://tonghop.p11.bca
     (hoặc https://<IP_máy_chủ>:8800/)
   - Khi cần dừng/nâng cấp/di chuyển thư mục trên server:
       Chạy "Go_Cai_Dat_Chay_Nen_Windows.bat" (Run as administrator).

4. CHỐNG XUNG ĐỘT VỚI KPI v1.3:
   - KPI v1.3        : cổng 8000, Site KPI_System, Task KPI_System_Server, kpi.p11.bca
   - Hệ thống tra cứu: cổng HTTPS 8800, PG 127.0.0.1:55433, Ollama 127.0.0.1:21434,
                       Site EvidenceRAG_System, Task EvidenceRAG_Server, tonghop.p11.bca
   - Muốn đổi cổng: sửa config\evidence.env rồi chạy lại Dung_He_Thong.bat & Chay_He_Thong.bat.

5. SAO LƯU & KHÔI PHỤC:
   - Sao lưu nhất quán DB + kho văn bản gốc (có SHA-256): Sao_Luu_Du_Lieu.bat
   - Khôi phục từ bản sao lưu                           : Khoi_Phuc_Du_Lieu.bat
   - Xem trạng thái & địa chỉ truy cập                  : Trang_Thai_He_Thong.bat
========================================================================
'@ $true

foreach ($dir in 'logs', 'run', 'backups', 'secrets', 'data\documents\originals', 'data\documents\sources') {
    New-Item -ItemType Directory -Force (Join-Path $package $dir) | Out-Null
}
foreach ($dir in 'logs', 'run', 'backups', 'secrets') { Write-Utf8File (Join-Path $package "$dir\.keep") '' }

# ---- 6. verify staged package ----
Say 'Verifying staged Python, PostgreSQL, Ollama, Tesseract, and IIS DLL...'
$python = Join-Path $package 'runtime\python\python.exe'
$cleanEnv = @{
    PYTHONPATH          = ((Join-Path $package 'runtime\site-packages') + ';' + (Join-Path $package 'app\backend'))
    PYTHONNOUSERSITE    = '1'
    PYTHONPYCACHEPREFIX = (Join-Path $work 'pycache-check')
    DATABASE_URL        = ''
}
$rc = Invoke-Tool -Exe $python -Arguments @('-s', '-c', 'import app.main, app.tls, asyncpg, fastapi, uvicorn, pypdfium2, pypdf, httpx, yaml, pydantic, PIL, fpdf, olefile, defusedxml, multipart, httptools, websockets, sys; print("imports ok", sys.version.split()[0])') `
    -OutFile (Join-Path $work 'py-check.out.txt') -ErrFile (Join-Path $work 'py-check.err.txt') -Environment $cleanEnv -TimeoutSeconds 120
if ($rc -ne 0 -or (Read-TextOrEmpty (Join-Path $work 'py-check.out.txt')) -notmatch 'imports ok') {
    throw "Packaged Python cannot load app: $(Read-TextOrEmpty (Join-Path $work 'py-check.err.txt'))"
}
$pythonVersion = ((Read-TextOrEmpty (Join-Path $work 'py-check.out.txt')).Trim() -split '\s+')[-1]

function Get-ToolText([string]$Exe, [string[]]$Arguments, [string]$Name) {
    $null = Invoke-Tool -Exe $Exe -Arguments $Arguments -OutFile (Join-Path $work "$Name.out.txt") -ErrFile (Join-Path $work "$Name.err.txt") -TimeoutSeconds 60
    return ((Read-TextOrEmpty (Join-Path $work "$Name.out.txt")) + (Read-TextOrEmpty (Join-Path $work "$Name.err.txt"))).Trim()
}
$pgText = Get-ToolText (Join-Path $package 'runtime\postgresql\bin\postgres.exe') @('--version') 'pgver'
if ($pgText -notmatch 'PostgreSQL\)?\s+(\d+)\.(\d+)') { throw "Cannot run packaged PostgreSQL: $pgText" }
$pgVersion = "$($Matches[1]).$($Matches[2])"; $pgMajor = $Matches[1]
$ollamaText = Get-ToolText (Join-Path $package 'runtime\ollama\ollama.exe') @('--version') 'ollamaver'
if ($ollamaText -notmatch '(?:ollama|client) version is ([\d\.]+)') { throw "Cannot run packaged Ollama: $ollamaText" }
$ollamaVersion = $Matches[1]
$tessText = Get-ToolText (Join-Path $package 'runtime\tesseract\tesseract.exe') @('--version') 'tessver'
if ($tessText -notmatch 'tesseract v?([\d\.]+)') { throw "Cannot run packaged Tesseract: $tessText" }
$tessVersion = $Matches[1]
$langText = Get-ToolText (Join-Path $package 'runtime\tesseract\tesseract.exe') @('--tessdata-dir', (Join-Path $package 'runtime\tesseract\tessdata'), '--list-langs') 'tesslangs'
foreach ($lang in 'vie', 'eng', 'osd') { if ($langText -notmatch "(?m)^$lang\s*$") { throw "Tesseract data '$lang' missing: $langText" } }
Say "Verified: Python $pythonVersion, PostgreSQL $pgVersion, Ollama $ollamaVersion, Tesseract $tessVersion (vie+eng+osd), EvidenceReverseProxy.dll"

# Discover models inside packaged models\ollama (supports both manifests and manifests-v2)
$modelsDir = Join-Path $package 'models\ollama'
$manifestEntries = New-Object System.Collections.Generic.List[object]
$seenModels = @{}
foreach ($rootSpec in @(
    @{ Sub = 'manifests-v2\ollama.com\library'; Prefix = 'manifests-v2/ollama.com/library' },
    @{ Sub = 'manifests\registry.ollama.ai\library'; Prefix = 'manifests/registry.ollama.ai/library' }
)) {
    $base = Join-Path $modelsDir $rootSpec.Sub
    if (-not (Test-Path -LiteralPath $base)) { continue }
    foreach ($file in Get-ChildItem -LiteralPath $base -Recurse -File) {
        $relParts = $file.FullName.Substring($base.Length + 1) -split '\\'
        if ($relParts.Count -lt 2) { continue }
        $mName = "$($relParts[0]):$($relParts[1])"
        if ($seenModels.ContainsKey($mName)) { continue }
        $seenModels[$mName] = $true
        $role = if ($mName -match 'embed') { 'embedding' } elseif ($mName -match 'rerank') { 'rerank' } else { 'generation' }
        $entry = [ordered]@{
            name     = $mName
            role     = $role
            manifest = ($rootSpec.Prefix + '/' + ($relParts -join '/'))
        }
        if ($role -eq 'embedding') { $entry['dimensions'] = 1024 }
        if ($role -eq 'generation') { $entry['ocr_capable'] = $true }
        $manifestEntries.Add([pscustomobject]$entry)
    }
}
if ($manifestEntries.Count -eq 0) { throw "No Ollama model manifests found in $modelsDir" }
Say ("Bundled local AI models: " + (($manifestEntries | ForEach-Object { $_.name }) -join ', '))

# Zero build-machine path leaks
$needles = @($erag, $repo, $pythonHome, $pgHome, $PythonVenv, $TesseractDir, $OllamaDir, $OllamaModelsDir, $ProgramsRoot.TrimEnd('\', '/')) | Where-Object { $_ } | Sort-Object -Unique
$textExt = '.ps1', '.bat', '.cmd', '.txt', '.env', '.py', '.json', '.cfg', '.toml', '.conf', '.html', '.js', '.css', '.sql', '.yaml', '.yml', '.md', '.sample', '.ini', '.config'
$leaks = @()
foreach ($file in Get-ChildItem -LiteralPath $package -Recurse -File | Where-Object { ($textExt -contains $_.Extension.ToLowerInvariant()) -and $_.Length -lt 5MB -and $_.FullName -notlike '*\models\*' -and $_.FullName -notlike '*\data\documents\*' }) {
    $content = [IO.File]::ReadAllText($file.FullName)
    foreach ($needle in $needles) {
        if ($content.IndexOf($needle, [StringComparison]::OrdinalIgnoreCase) -ge 0) { $leaks += "$($file.FullName.Substring($package.Length + 1)) (contains $needle)" }
    }
}
if ($leaks.Count -gt 0) { $leaks | Select-Object -First 15 | ForEach-Object { Write-Host "  $_" }; throw 'Package contains build-machine paths.' }

$secretLike = @(Get-ChildItem -LiteralPath $package -Recurse -File | Where-Object {
    $_.Name -match '(?i)(\.password|\.pem|\.key|id_ed25519|first-login|\.local)$' -and $_.FullName -notlike '*\site-packages\certifi\*' -and
        $_.FullName -ne (Join-Path $package 'app\backend\scan-ocr\packages\certifi\cacert.pem')
})
if ($secretLike.Count -gt 0) { throw ("Secret-looking files in package: " + (($secretLike | ForEach-Object { $_.FullName }) -join ', ')) }

# ---- 7. manifest & checksums ----
$builtAt = (Get-Date).ToUniversalTime().ToString('o')
$gitRev = ''
try { $gitRev = (& git -C $repo rev-parse --short HEAD 2>$null).Trim() } catch { }
$appVersion = '1.8.5'

Say 'Computing SHA-256 checksums...'
$sums = New-Object System.Collections.Generic.List[string]
$files = Get-ChildItem -LiteralPath $package -Recurse -File | Sort-Object FullName
$totalBytes = [int64]0
foreach ($file in $files) {
    $totalBytes += $file.Length
    $rel = $file.FullName.Substring($package.Length + 1)
    if ($rel -eq $markerName -or ($rel -like 'config\*' -and $rel -ne 'config\ocr-probe.png') -or $rel -like 'logs\*' -or $rel -like 'run\*' -or $rel -like 'backups\*' -or $rel -like 'secrets\*' -or $rel -eq 'MANIFEST.json' -or $rel -eq 'checksums.sha256') { continue }
    $hash = Get-FileSha256 $file.FullName
    $sums.Add("$hash  $rel")
}
Write-Utf8File (Join-Path $package 'checksums.sha256') (($sums -join "`n") + "`n")

$manifestObj = [ordered]@{
    format    = 2
    seed_mode = 'clean'
    package   = [ordered]@{
        name         = $PackageName
        version      = $appVersion
        git_commit   = $gitRev
        built_at_utc = $builtAt
        size_mb      = [math]::Round($totalBytes / 1MB, 1)
        files        = $files.Count
        coexistence  = 'Ports HTTPS 8800, PG 127.0.0.1:55433, Ollama 127.0.0.1:21434; IIS Site EvidenceRAG_System (tonghop.p11.bca); Task EvidenceRAG_Server'
    }
    components = [ordered]@{
        python     = [ordered]@{ version = $pythonVersion }
        postgresql = [ordered]@{ version = $pgVersion; major = $pgMajor }
        ollama     = [ordered]@{ version = $ollamaVersion }
        tesseract  = [ordered]@{ version = $tessVersion; languages = @('vie', 'eng', 'osd') }
        iis_proxy  = [ordered]@{ dll = 'iis_site\bin\EvidenceReverseProxy.dll'; default_domain = 'tonghop.p11.bca' }
    }
    models = $manifestEntries.ToArray()
}
Write-Utf8File (Join-Path $package 'MANIFEST.json') ($manifestObj | ConvertTo-Json -Depth 10)
Write-Utf8File (Join-Path $package $markerName) "built $builtAt ($gitRev)"

if ($Zip) {
    Say 'Creating ZIP archive...'
    $zipPath = "$package.zip"
    if (Test-Path -LiteralPath $zipPath) { Remove-Item -LiteralPath $zipPath -Force }
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    [IO.Compression.ZipFile]::CreateFromDirectory($package, $zipPath, [IO.Compression.CompressionLevel]::Fastest, $true)
    $zipHash = Get-FileSha256 $zipPath
    Write-Utf8File "$zipPath.sha256" "$zipHash  $(Split-Path -Leaf $zipPath)`n"
    Say ("ZIP ready: {0} ({1:N1} MB)" -f $zipPath, ((Get-Item -LiteralPath $zipPath).Length / 1MB))
}

Remove-Item -LiteralPath $work -Recurse -Force -ErrorAction SilentlyContinue
$elapsed = ((Get-Date) - $startedAt).TotalSeconds
Say ("DONE in {0:N1}s: {1} ({2} files, {3:N1} MB)" -f $elapsed, $package, $files.Count, ($totalBytes / 1MB))
