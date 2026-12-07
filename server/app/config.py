"""全局配置。

所有可变项都走环境变量，方便从演示环境切换到真实服务。
"""
from __future__ import annotations

import os
from datetime import timedelta, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent          # server/
ROOT_DIR = BASE_DIR.parent                                 # 仓库根目录


def _load_env_file(path: Path) -> None:
    """极简 .env 读取：只补齐未设置的变量，不覆盖外部环境变量。"""
    if not path.exists():
        return
    try:
        for raw in path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and value and not os.environ.get(key):
                os.environ[key] = value
    except OSError:
        pass


_load_env_file(BASE_DIR / ".env")

DATA_DIR = Path(os.getenv("LINGXI_DATA_DIR", BASE_DIR / "data"))
DB_PATH = Path(os.getenv("LINGXI_DB", DATA_DIR / "lingxi.db"))
WEB_DIST = Path(os.getenv("LINGXI_WEB_DIST", ROOT_DIR / "web" / "dist"))

APP_NAME = "悦龄助手"
APP_VERSION = "2.0.0"
API_PREFIX = "/api"

# 演示统一使用东八区，避免 Windows 缺少 IANA 时区库。
TZ = timezone(timedelta(hours=8))

# ---- 可选大模型意图适配层 -------------------------------------------------
# 不配置 Key 时完全由本地规则引擎工作；配置后作为低置信度时的兜底/增强。
LLM_API_KEY = os.getenv("LLM_API_KEY", "").strip()
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://api.deepseek.com").rstrip("/")
LLM_MODEL = os.getenv("LLM_MODEL", "deepseek-chat")
LLM_MODE = os.getenv("LLM_MODE", "fallback").lower()        # off | fallback | always
LLM_TIMEOUT = float(os.getenv("LLM_TIMEOUT", "8"))

# 演示订单的配送状态推进速度（秒），可按需调整。
ORDER_STEP_SECONDS = int(os.getenv("LINGXI_ORDER_STEP_SECONDS", "8"))

# ---- 公网演示访问密码 -----------------------------------------------------
# 留空 = 不启用鉴权（仅限本机）；公网部署必须设置强密码。
DEMO_USER = os.getenv("DEMO_USER", "lingxi").strip() or "lingxi"
DEMO_PASSWORD = os.getenv("DEMO_PASSWORD", "").strip()
ADMIN_TOKEN = os.getenv("LINGXI_ADMIN_TOKEN", "").strip()

# 同源部署不需要 CORS；下面的默认值只覆盖本地 Vite/静态站点调试。
_cors_raw = os.getenv(
    "LINGXI_CORS_ORIGINS",
    "http://127.0.0.1:8000,http://localhost:8000,http://127.0.0.1:5173,http://localhost:5173",
)
CORS_ORIGINS = [origin.strip() for origin in _cors_raw.split(",") if origin.strip()]

# 0 表示本机演示不限制；公网环境建议设置为 60—180。
RATE_LIMIT_PER_MINUTE = max(0, int(os.getenv("LINGXI_RATE_LIMIT_PER_MINUTE", "0")))

SESSION_TTL_HOURS = int(os.getenv("LINGXI_SESSION_TTL_HOURS", "72"))
