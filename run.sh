#!/usr/bin/env bash
# 悦龄助手 —— macOS/Linux 一键启动
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
VENV_DIR="$ROOT/.venv"
VENV_PYTHON="$VENV_DIR/bin/python"
REQUIREMENTS="$ROOT/server/requirements.txt"
REQUIREMENTS_MARKER="$VENV_DIR/.lingxi-requirements.sha256"

cd "$ROOT"

echo ""
echo "  悦龄助手 · 一键启动"
echo ""

python_is_supported() {
  "$1" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)' \
    >/dev/null 2>&1
}

find_python() {
  local candidate=""

  if [ -n "${LINGXI_PYTHON:-}" ]; then
    if [ -x "$LINGXI_PYTHON" ] && python_is_supported "$LINGXI_PYTHON"; then
      printf '%s\n' "$LINGXI_PYTHON"
      return 0
    fi
    echo "LINGXI_PYTHON 不是可用的 Python 3.10+：$LINGXI_PYTHON" >&2
    return 1
  fi

  for candidate in python3.13 python3.12 python3.11 python3.10 python3; do
    if command -v "$candidate" >/dev/null 2>&1; then
      candidate="$(command -v "$candidate")"
      if python_is_supported "$candidate"; then
        printf '%s\n' "$candidate"
        return 0
      fi
    fi
  done

  # uv 可以找到由它管理、但没有加入 PATH 的 Python（本机即属于这种情况）。
  if command -v uv >/dev/null 2>&1; then
    candidate="$(uv python find 3.12 2>/dev/null || true)"
    if [ -n "$candidate" ] && python_is_supported "$candidate"; then
      printf '%s\n' "$candidate"
      return 0
    fi
  fi

  return 1
}

if [ -x "$VENV_PYTHON" ] && python_is_supported "$VENV_PYTHON"; then
  BOOTSTRAP_PYTHON="$VENV_PYTHON"
else
  if ! BOOTSTRAP_PYTHON="$(find_python)"; then
    echo "没有找到 Python 3.10+。"
    echo "macOS 可执行：brew install python@3.13"
    echo "或安装 uv 后执行：uv python install 3.12"
    exit 1
  fi

  echo "正在创建项目虚拟环境（$($BOOTSTRAP_PYTHON --version 2>&1)）..."
  if command -v uv >/dev/null 2>&1; then
    uv venv --python "$BOOTSTRAP_PYTHON" "$VENV_DIR"
  else
    "$BOOTSTRAP_PYTHON" -m venv "$VENV_DIR"
  fi
fi

REQUIREMENTS_HASH="$("$VENV_PYTHON" -c \
  'import hashlib, pathlib, sys; print(hashlib.sha256(pathlib.Path(sys.argv[1]).read_bytes()).hexdigest())' \
  "$REQUIREMENTS")"
INSTALLED_HASH=""
if [ -f "$REQUIREMENTS_MARKER" ]; then
  IFS= read -r INSTALLED_HASH < "$REQUIREMENTS_MARKER" || true
fi

if [ "$REQUIREMENTS_HASH" != "$INSTALLED_HASH" ] || \
   ! "$VENV_PYTHON" -c "import fastapi, uvicorn, httpx" >/dev/null 2>&1; then
  echo "正在安装后端依赖（首次运行需要联网）..."
  if command -v uv >/dev/null 2>&1; then
    uv pip install --python "$VENV_PYTHON" -r "$REQUIREMENTS"
  else
    "$VENV_PYTHON" -m pip install -r "$REQUIREMENTS"
  fi
  printf '%s\n' "$REQUIREMENTS_HASH" > "$REQUIREMENTS_MARKER"
fi

if [ ! -f "$ROOT/server/.env" ]; then
  cp "$ROOT/server/.env.example" "$ROOT/server/.env"
  echo "已生成 server/.env（默认无 Key、无访问密码）"
fi

if [ ! -f "$ROOT/web/dist/index.html" ]; then
  echo "缺少 web/dist。请安装 Node.js 20+ 后执行：cd web && corepack pnpm install && corepack pnpm build"
  exit 1
fi

HOST="${HOST:-127.0.0.1}"
PORT="${PORT:-8000}"
export PYTHONIOENCODING=utf-8
export PYTHONPATH="$ROOT/server${PYTHONPATH:+:$PYTHONPATH}"

echo ""
echo "Python：$($VENV_PYTHON --version 2>&1)"
echo "本机访问：http://127.0.0.1:$PORT"
if [ "$HOST" = "0.0.0.0" ]; then
  LOCAL_IP="$(ipconfig getifaddr en0 2>/dev/null || ipconfig getifaddr en1 2>/dev/null || true)"
  if [ -n "$LOCAL_IP" ]; then
    echo "手机访问：http://${LOCAL_IP}:${PORT}（需同一 Wi-Fi）"
  else
    echo "手机访问：http://<这台电脑的局域网IP>:${PORT}（需同一 Wi-Fi）"
  fi
else
  echo "如需手机访问，请运行：HOST=0.0.0.0 ./run.sh"
fi
echo "提示：AI 问答/翻译需要在 server/.env 中填写 DeepSeek Key；不填也能使用规则功能。"
echo "按 Ctrl+C 停止。"
echo ""

exec "$VENV_PYTHON" -m uvicorn app.main:app \
  --app-dir "$ROOT/server" --host "$HOST" --port "$PORT"
