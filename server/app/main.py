"""FastAPI 入口：对话、订单、提醒、联系人、偏好、审计与静态站点。"""
from __future__ import annotations

import base64
import os
import secrets
import threading
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Any

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .config import (
    ADMIN_TOKEN, APP_NAME, APP_VERSION, CORS_ORIGINS, DEMO_PASSWORD, DEMO_USER,
    RATE_LIMIT_PER_MINUTE, TZ, WEB_DIST,
)
from .dialogue.engine import ChatEngine
from .evaluation import SEED_CORPUS, evaluate_cases, load_jsonl
from .usability import analyze_usability_records
from .nlu import llm, lexicon
from .nlu.parser import parse
from . import companion, store
from .tools import food as food_platform
from .tools import platforms as platform_tools

engine = ChatEngine()


@asynccontextmanager
async def lifespan(_: FastAPI):
    store.init_db()
    store.cleanup_expired_sessions()
    yield


app = FastAPI(title=f"{APP_NAME} API", version=APP_VERSION, lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Admin-Token"],
)

_rate_buckets: dict[str, deque[float]] = defaultdict(deque)
_rate_lock = threading.Lock()


@app.middleware("http")
async def security_baseline(request: Request, call_next):
    """为公网演示提供轻量限流与基础安全响应头。"""
    if RATE_LIMIT_PER_MINUTE and request.url.path.startswith("/api/") and request.method != "GET":
        client = request.client.host if request.client else "unknown"
        now_ts = time.monotonic()
        with _rate_lock:
            bucket = _rate_buckets[client]
            while bucket and bucket[0] <= now_ts - 60:
                bucket.popleft()
            if len(bucket) >= RATE_LIMIT_PER_MINUTE:
                return JSONResponse(
                    {"detail": "请求过于频繁，请稍后再试"},
                    status_code=429,
                    headers={"Retry-After": "60"},
                )
            bucket.append(now_ts)

    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("Permissions-Policy", "camera=(), geolocation=()")
    if request.url.path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")
    return response


def require_admin(request: Request) -> None:
    """设置 LINGXI_ADMIN_TOKEN 后，演示控制接口必须携带管理令牌。"""
    if not ADMIN_TOKEN:
        return
    supplied = request.headers.get("X-Admin-Token", "")
    if not supplied or not secrets.compare_digest(supplied, ADMIN_TOKEN):
        raise HTTPException(403, "需要管理员令牌")


@app.middleware("http")
async def demo_basic_auth(request: Request, call_next):
    """公网演示密码：设置 DEMO_PASSWORD 后，除健康检查外都需要 Basic Auth。

    密码通过 HTTPS 传输；Cloudflare Tunnel / Caddy 会自动提供 HTTPS。
    留空时不启用，方便本机开发。
    """
    if not DEMO_PASSWORD:
        return await call_next(request)
    if request.url.path == "/api/health":
        return await call_next(request)

    auth = request.headers.get("Authorization", "")
    if auth.lower().startswith("basic "):
        try:
            decoded = base64.b64decode(auth.split(" ", 1)[1]).decode("utf-8")
            user, _, password = decoded.partition(":")
            if secrets.compare_digest(user, DEMO_USER) and secrets.compare_digest(password, DEMO_PASSWORD):
                return await call_next(request)
        except Exception:
            pass

    return Response(
        "需要访问密码",
        status_code=401,
        media_type="text/plain; charset=utf-8",
        headers={
            "WWW-Authenticate": 'Basic realm="Yueling Demo", charset="UTF-8"',
            "X-Robots-Tag": "noindex, nofollow",
        },
    )


# ---------------------------------------------------------------------------
# 基础
# ---------------------------------------------------------------------------
@app.get("/api/health")
def health() -> dict[str, Any]:
    prefs = store.get_preferences()
    return {
        "ok": True,
        "app": APP_NAME,
        "version": APP_VERSION,
        "time": datetime.now(TZ).isoformat(timespec="seconds"),
        "llm": llm.status(),
        "web": WEB_DIST.exists(),
        "stats": {
            "contacts": len(store.list_contacts()),
            "addresses": len(store.list_addresses()),
            "reminders": len(store.list_reminders()),
            "orders": len(store.list_orders()),
        },
        "city": prefs.get("city", "北京"),
    }


@app.get("/api/intents")
def intents() -> list[dict[str, Any]]:
    return [
        {"intent": key, **meta, "risk_label": lexicon.RISK_LABELS.get(meta["risk"], meta["risk"])}
        for key, meta in lexicon.INTENTS.items()
    ]


@app.get("/api/tools")
def tools() -> dict[str, Any]:
    return {
        "tools": [
            {"intent": key, "tool": meta["tool"], "risk": meta["risk"],
             "risk_label": lexicon.RISK_LABELS.get(meta["risk"], meta["risk"]),
             "label": meta["label"], "desc": meta["desc"]}
            for key, meta in lexicon.INTENTS.items()
        ],
        "policy": {
            "auto": "只读或本地可逆动作，直接执行并支持撤销",
            "confirm": "对外发送、花钱或不可逆动作，必须先展示预览并由用户确认",
            "blocked": "转账、账户凭据、医疗诊断、侵犯隐私等请求一律拒绝",
        },
        "merchants": len(food_platform.MERCHANTS),
    }


@app.get("/api/platforms")
def platforms() -> dict[str, Any]:
    return {
        "platforms": platform_tools.list_platforms(),
        "mode": "deeplink",
        "note": "当前只做深链打开平台搜索/点单入口，不代下单、不接触支付凭据；"
                "API 下单需要平台商户/ISV 授权，详见 docs/平台接入说明.md。",
    }


class ChatIn(BaseModel):
    session_id: str | None = None
    text: str = Field(min_length=1, max_length=500)
    device: dict[str, Any] | None = None


class ActionIn(BaseModel):
    session_id: str | None = None
    action: str


@app.post("/api/session")
def create_session() -> dict[str, Any]:
    s = engine.new_session()
    return engine.greeting(s)


@app.post("/api/chat")
def chat(body: ChatIn) -> dict[str, Any]:
    return engine.handle(body.session_id, body.text, body.device)


@app.post("/api/action")
def action(body: ActionIn) -> dict[str, Any]:
    return engine.action(body.session_id, body.action)


@app.post("/api/companion/chat")
def companion_chat(body: companion.CompanionIn) -> companion.CompanionOut:
    if not body.text.strip():
        raise HTTPException(422, "请先说点什么")
    return companion.reply(body)


# ---------------------------------------------------------------------------
# 提醒
# ---------------------------------------------------------------------------
class ReminderIn(BaseModel):
    title: str
    due_at: str
    repeat_rule: str = "none"


@app.get("/api/reminders")
def reminders() -> list[dict[str, Any]]:
    return store.list_reminders(active_only=False)


@app.post("/api/reminders")
def add_reminder(body: ReminderIn) -> dict[str, Any]:
    title = body.title.strip()
    if not title:
        raise HTTPException(400, "请填写提醒事项")
    try:
        due = datetime.fromisoformat(body.due_at)
    except ValueError as exc:
        raise HTTPException(400, "due_at 必须是 ISO 时间") from exc
    if due.tzinfo is None:
        due = due.replace(tzinfo=TZ)
    due = due.astimezone(TZ)
    if due <= datetime.now(TZ):
        raise HTTPException(400, "提醒时间必须晚于现在")
    return store.create_reminder(title, due, due.strftime("%m月%d日 %H:%M"), repeat_rule=body.repeat_rule)


@app.delete("/api/reminders/{rid}")
def delete_reminder(rid: str) -> dict[str, Any]:
    if not store.cancel_reminder(rid):
        raise HTTPException(404, "提醒不存在或已取消")
    return {"ok": True, "id": rid}


# ---------------------------------------------------------------------------
# 订单
# ---------------------------------------------------------------------------
@app.get("/api/orders")
def orders() -> list[dict[str, Any]]:
    return store.list_orders()


@app.get("/api/orders/{oid}")
def order_detail(oid: str) -> dict[str, Any]:
    order = store.get_order(oid)
    if not order:
        raise HTTPException(404, "订单不存在")
    return order


@app.post("/api/orders/{oid}/advance")
def order_advance(oid: str, request: Request) -> dict[str, Any]:
    require_admin(request)
    order = store.advance_order(oid)
    if not order:
        raise HTTPException(404, "订单不存在")
    return order


@app.post("/api/orders/{oid}/cancel")
def order_cancel(oid: str, request: Request) -> dict[str, Any]:
    require_admin(request)
    order = store.cancel_order(oid)
    if not order:
        raise HTTPException(400, "商家已接单，无法取消（演示）")
    return order


# ---------------------------------------------------------------------------
# 联系人 / 地址 / 备忘
# ---------------------------------------------------------------------------
class ContactIn(BaseModel):
    name: str
    phone: str
    alias: list[str] = Field(default_factory=list)
    relation: str = ""


@app.get("/api/contacts")
def contacts() -> list[dict[str, Any]]:
    return store.list_contacts()


@app.post("/api/contacts")
def add_contact(body: ContactIn) -> dict[str, Any]:
    name = body.name.strip()
    phone = "".join(ch for ch in body.phone if ch.isdigit() or ch == "+")
    if not name or len(phone) < 5:
        raise HTTPException(400, "姓名或号码不合法")
    return store.add_contact(name, phone, body.alias, body.relation)


@app.delete("/api/contacts/{cid}")
def delete_contact(cid: str) -> dict[str, Any]:
    if not store.delete_contact(cid):
        raise HTTPException(404, "联系人不存在")
    return {"ok": True, "id": cid}


class AddressIn(BaseModel):
    label: str
    detail: str
    contact_name: str = ""
    phone: str = ""
    is_default: bool = False


@app.get("/api/addresses")
def addresses() -> list[dict[str, Any]]:
    return store.list_addresses()


@app.post("/api/addresses")
def add_address(body: AddressIn) -> dict[str, Any]:
    if not body.label.strip() or not body.detail.strip():
        raise HTTPException(400, "地址名称和详情不能为空")
    return store.add_address(body.label.strip(), body.detail.strip(), body.contact_name, body.phone, body.is_default)


@app.delete("/api/addresses/{aid}")
def delete_address(aid: str) -> dict[str, Any]:
    if not store.delete_address(aid):
        raise HTTPException(404, "地址不存在")
    return {"ok": True, "id": aid}


class NoteIn(BaseModel):
    content: str


@app.get("/api/notes")
def notes() -> list[dict[str, Any]]:
    return store.list_notes()


@app.post("/api/notes")
def add_note(body: NoteIn) -> dict[str, Any]:
    return store.create_note(body.content)


# ---------------------------------------------------------------------------
# 偏好 / 审计 / 演示
# ---------------------------------------------------------------------------
class PrefIn(BaseModel):
    values: dict[str, str]


class EvaluationIn(BaseModel):
    name: str = Field(default="未命名语料", max_length=120)
    dataset_type: str = Field(default="independent", pattern="^(independent|development|seed)$")
    cases: list[dict[str, Any]] = Field(min_length=1, max_length=500)


class UsabilityIn(BaseModel):
    name: str = Field(default="未命名用户测试", max_length=120)
    records: list[dict[str, Any]] = Field(min_length=1, max_length=1000)


@app.get("/api/preferences")
def preferences() -> dict[str, str]:
    return store.get_preferences()


@app.patch("/api/preferences")
def update_preferences(body: PrefIn) -> dict[str, str]:
    allowed = {
        "nickname", "city", "font_scale", "voice_reply", "llm_mode", "big_font",
        "care_mode", "high_contrast", "simple_mode", "voice_rate", "voice_volume", "demo_mode",
    }
    for key, value in body.values.items():
        if key in allowed:
            store.set_preference(key, str(value))
    return store.get_preferences()


@app.get("/api/evaluation/seed")
def evaluation_seed() -> dict[str, Any]:
    """提供固定回归语料，便于确认评测流程；不能作为独立测试集。"""
    cases = load_jsonl(SEED_CORPUS)
    return {"name": "固定种子语料", "dataset_type": "seed", "cases": cases}


@app.post("/api/evaluation/run")
def evaluation_run(body: EvaluationIn) -> dict[str, Any]:
    """在内存中评测，不执行工具、不调用大模型、不保存上传语料。"""
    try:
        prefs = store.get_preferences()
        return evaluate_cases(
            body.cases,
            contacts=store.list_contacts(),
            addresses=store.list_addresses(),
            default_city=prefs.get("city", "北京"),
            dataset_name=body.name,
            dataset_type=body.dataset_type,
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.post("/api/usability/analyze")
def usability_analyze(body: UsabilityIn) -> dict[str, Any]:
    """汇总匿名用户测试记录；不保存原始记录，也不生成测试结果。"""
    try:
        return analyze_usability_records(body.records, study_name=body.name)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/api/tasks")
def tasks(request: Request) -> list[dict[str, Any]]:
    require_admin(request)
    return store.list_tasks()


@app.get("/api/dashboard")
def dashboard(request: Request) -> dict[str, Any]:
    require_admin(request)
    orders = store.list_orders(limit=5)
    return {
        "reminders": store.list_reminders(),
        "orders": orders,
        "contacts": store.list_contacts(),
        "addresses": store.list_addresses(),
        "tasks": store.list_tasks(limit=10),
        "notes": store.list_notes(),
    }


@app.post("/api/demo/reset")
def reset_demo(request: Request) -> dict[str, Any]:
    require_admin(request)
    store.reset_demo()
    engine._cache.clear()
    return {"ok": True, "message": "演示数据已清空（联系人与地址保留）"}


# ---------------------------------------------------------------------------
# 静态站点（PWA）
# ---------------------------------------------------------------------------
if WEB_DIST.exists():
    app.mount("/", StaticFiles(directory=str(WEB_DIST), html=True), name="web")
else:
    @app.get("/")
    def root() -> dict[str, str]:
        return {"app": APP_NAME, "message": "前端尚未构建，请运行 pnpm build", "docs": "/docs"}
