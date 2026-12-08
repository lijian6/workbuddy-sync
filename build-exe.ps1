# =====================================================================
#  把 workbuddy-sync 打包成单文件 exe
#
#     powershell -ExecutionPolicy Bypass -File build-exe.ps1
#     powershell -ExecutionPolicy Bypass -File build-exe.ps1 -Python "C:\Python313\python.exe"
#
#  产物：dist\WorkBuddySync.exe
#        自带 Python 运行时，目标机不需要装 Python 或任何依赖。
# =====================================================================
[CmdletBinding()]
param(
    [string]$Python,
    [switch]$SkipTests
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

function Say($m) { Write-Host $m }

Say ''
Say '=================================================='
Say ' WorkBuddy Sync - build single-file exe'
Say '=================================================='

# ---------- 1) 选解释器 ----------
if (-not $Python) {
    $sel = & (Join-Path $root 'wb-python.ps1')
    if ($LASTEXITCODE -eq 0 -and $sel) { $Python = $sel }
}
if (-not $Python -or -not (Test-Path -LiteralPath $Python -PathType Leaf)) {
    Say '[ERROR] 找不到 Python 3.11+。'
    Say '        装一个 3.15.2，或先打开一次 WorkBuddy 使用它自带的运行时。'
    exit 1
}
Say " Python : $Python"
& $Python --version

# ---------- 2) 构建虚拟环境 ----------
$venv = Join-Path $root '.build\venv'
$venvPy = Join-Path $venv 'Scripts\python.exe'
if (-not (Test-Path -LiteralPath $venvPy)) {
    Say " 创建构建环境 : $venv"
    & $Python -m venv $venv
    if ($LASTEXITCODE -ne 0) { Say '[ERROR] 创建 venv 失败'; exit 1 }
}

Say ' 安装构建依赖...'
& $venvPy -m pip install --disable-pip-version-check -q -r (Join-Path $root 'requirements-exe.txt')
if ($LASTEXITCODE -ne 0) { Say '[ERROR] 安装 pyinstaller 失败'; exit 1 }

# ---------- 3) 打包前自测 ----------
if (-not $SkipTests) {
    Say ' 打包前自测...'
    & $venvPy (Join-Path $root 'tools\selftest.py') | Select-Object -Last 3
    if ($LASTEXITCODE -ne 0) { Say '[ERROR] 自测未通过，已中止打包'; exit 1 }
}

# ---------- 4) 打包 ----------
Say ' 打包中（单文件）...'
$env:PYTHONUTF8 = '1'
& $venvPy -m PyInstaller --clean --noconfirm (Join-Path $root 'workbuddy_sync.spec')
if ($LASTEXITCODE -ne 0) { Say '[ERROR] PyInstaller 执行失败'; exit 1 }

$exe = Join-Path $root 'dist\WorkBuddySync.exe'
if (-not (Test-Path -LiteralPath $exe)) { Say '[ERROR] 未生成 dist\WorkBuddySync.exe'; exit 1 }

$sizeMb = [math]::Round((Get-Item -LiteralPath $exe).Length / 1MB, 2)
$hash = (Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash.ToLower()

Say ''
Say '=================================================='
Say ' Done.'
Say ''
Say " 产物 : $exe"
Say " 大小 : $sizeMb MB"
Say " SHA256 : $hash"
Say ''
Say ' 目标机直接双击运行即可，不需要装 Python。'
Say '=================================================='
Say ''
