# 悦龄助手 —— 老师/同学一键启动（Windows）
# 只需要 Python 3.10+；前端已随仓库提供构建产物，不需要 Node/pnpm。
$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

$serverPath = Join-Path $root "server"
$depsPath = Join-Path $serverPath ".deps"
if (Test-Path $depsPath) {
    $env:PYTHONPATH = "$depsPath;$serverPath"
} else {
    $env:PYTHONPATH = $serverPath
}

Write-Host ""
Write-Host "  悦龄助手 · 一键启动" -ForegroundColor Cyan
Write-Host ""

# 1. 检查 Python
$python = Get-Command python -ErrorAction SilentlyContinue
if (-not $python) {
    Write-Host "没有找到 Python。请先安装 Python 3.10+：" -ForegroundColor Yellow
    Write-Host "https://www.python.org/downloads/" -ForegroundColor Yellow
    Write-Host "安装时勾选 Add Python to PATH，然后重新运行本脚本。" -ForegroundColor Yellow
    Read-Host "按回车退出"
    exit 1
}

# 2. 首次运行生成 server/.env（不含任何真实 Key）
$envFile = Join-Path $root "server\.env"
if (-not (Test-Path $envFile)) {
    Copy-Item (Join-Path $root "server\.env.example") $envFile
    Write-Host "已生成 server\.env（默认无 Key、无访问密码）" -ForegroundColor DarkGray
}

# 3. 检查依赖，缺失则安装
& python -c "import fastapi, uvicorn" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "首次运行，正在安装后端依赖（需要联网，约 1—2 分钟）..." -ForegroundColor Cyan
    & python -m pip install -r (Join-Path $root "server\requirements.txt")
    if ($LASTEXITCODE -ne 0) {
        Write-Host "依赖安装失败。请确认网络可用，或手动执行：" -ForegroundColor Red
        Write-Host "python -m pip install -r server\requirements.txt"
        Read-Host "按回车退出"
        exit 1
    }
}

# 4. 检查前端产物
if (-not (Test-Path (Join-Path $root "web\dist\index.html"))) {
    Write-Host "缺少 web\dist。请让项目负责人重新上传构建产物，或安装 Node 后执行：" -ForegroundColor Red
    Write-Host "cd web; pnpm install; pnpm build"
    Read-Host "按回车退出"
    exit 1
}

$port = if ($env:PORT) { $env:PORT } else { "8000" }
$env:PYTHONIOENCODING = "utf-8"

Write-Host ""
Write-Host "启动成功后，用浏览器打开：" -ForegroundColor Green
Write-Host "  http://127.0.0.1:$port" -ForegroundColor Green
Write-Host ""
Write-Host "提示：AI 问答/翻译需要在 server\.env 里填写 DeepSeek Key；" -ForegroundColor DarkGray
Write-Host "      不填也能用提醒、天气、外卖、电话、短信、导航等规则功能。" -ForegroundColor DarkGray
Write-Host "关闭这个窗口即可停止服务。" -ForegroundColor DarkGray
Write-Host ""

Set-Location (Join-Path $root "server")
& python -m uvicorn app.main:app --host 127.0.0.1 --port $port
