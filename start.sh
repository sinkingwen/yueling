#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"

# 开发/局域网入口：复用 run.sh 的 Python 选择、虚拟环境和依赖检查。
export HOST="${HOST:-0.0.0.0}"
exec "$ROOT/run.sh"
