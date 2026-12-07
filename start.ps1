$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$server = Join-Path $root "server"
$dist = Join-Path $root "web\dist\index.html"

if (-not (Test-Path $dist)) {
    Write-Host "前端尚未构建，请先运行：.\scripts\setup.ps1" -ForegroundColor Yellow
    exit 1
}

# 本仓库在开发机上有本地依赖目录 .deps；普通环境使用已安装的 Python 包
if (Test-Path (Join-Path $server ".deps")) {
    $env:PYTHONPATH = "$server\.deps;$server"
} else {
    $env:PYTHONPATH = $server
}
$env:PYTHONIOENCODING = "utf-8"
$port = if ($env:PORT) { $env:PORT } else { "8000" }

$hasDemoPassword = [bool]$env:DEMO_PASSWORD
$envFile = Join-Path $server ".env"
if (-not $hasDemoPassword -and (Test-Path $envFile)) {
    $hasDemoPassword = [bool](Select-String -Path $envFile -Pattern '^DEMO_PASSWORD=.+' -Quiet)
}

Write-Host ""
Write-Host "  悦龄助手 v2.0" -ForegroundColor Cyan
Write-Host "  本机访问：http://127.0.0.1:$port" -ForegroundColor Green
Write-Host "  手机访问：http://<电脑局域网IP>:$port（需同一 Wi-Fi）" -ForegroundColor Green
Write-Host "  按 Ctrl+C 停止" -ForegroundColor DarkGray
if (-not $hasDemoPassword) {
    Write-Host "  提示：未设置 DEMO_PASSWORD；本机/内网可用，公网暴露前请先在 server\.env 设置强密码。" -ForegroundColor Yellow
}
Write-Host ""

Set-Location $server
python -m uvicorn app.main:app --host 0.0.0.0 --port $port
