"""SQLite 持久层：会话、联系人、地址、提醒、订单、审计。

选择 sqlite3 标准库而不是 ORM，是为了让评委/同学 clone 下来就能跑，
同时所有 SQL 都能直接审计。生产环境替换为 PostgreSQL 时保持同样的函数签名即可。
"""
from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timedelta
from typing import Any, Iterable

from .config import DB_PATH, ORDER_STEP_SECONDS, SESSION_TTL_HOURS, TZ

# 订单状态机（演示用沙箱配送）
ORDER_FLOW = [
    ("created", "订单已提交", "等待商家接单"),
    ("accepted", "商家已接单", "正在准备餐品"),
    ("preparing", "餐品制作中", "预计 20 分钟内出餐"),
    ("delivering", "骑手配送中", "骑手正在赶往收货地址"),
    ("delivered", "已送达", "请确认收到餐品"),
]


def now() -> datetime:
    return datetime.now(TZ)


def iso(dt: datetime | None = None) -> str:
    return (dt or now()).isoformat(timespec="seconds")


def connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


SCHEMA = """
CREATE TABLE IF NOT EXISTS contacts(
  id TEXT PRIMARY KEY, name TEXT NOT NULL, phone TEXT NOT NULL,
  alias_json TEXT NOT NULL DEFAULT '[]', relation TEXT DEFAULT '',
  color TEXT DEFAULT '#0f766e', favorite INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS addresses(
  id TEXT PRIMARY KEY, label TEXT NOT NULL, detail TEXT NOT NULL,
  contact_name TEXT DEFAULT '', phone TEXT DEFAULT '',
  is_default INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS reminders(
  id TEXT PRIMARY KEY, title TEXT NOT NULL, due_at TEXT NOT NULL,
  due_text TEXT NOT NULL, repeat_rule TEXT DEFAULT 'none',
  status TEXT NOT NULL DEFAULT 'active', source TEXT DEFAULT 'voice',
  session_id TEXT DEFAULT '', created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS orders(
  id TEXT PRIMARY KEY, order_no TEXT NOT NULL, merchant_id TEXT NOT NULL,
  merchant_name TEXT NOT NULL, items_json TEXT NOT NULL, pricing_json TEXT NOT NULL,
  address TEXT NOT NULL, phone TEXT DEFAULT '', note TEXT DEFAULT '',
  status TEXT NOT NULL DEFAULT 'created', eta_minutes INTEGER NOT NULL DEFAULT 30,
  session_id TEXT DEFAULT '', created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS order_events(
  id INTEGER PRIMARY KEY AUTOINCREMENT, order_id TEXT NOT NULL,
  status TEXT NOT NULL, label TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS notes(
  id TEXT PRIMARY KEY, content TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions(
  id TEXT PRIMARY KEY, pending_json TEXT NOT NULL DEFAULT 'null',
  context_json TEXT NOT NULL DEFAULT '{}', created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS tasks(
  id TEXT PRIMARY KEY, session_id TEXT DEFAULT '', intent TEXT NOT NULL,
  tool TEXT NOT NULL, args_json TEXT NOT NULL, risk TEXT NOT NULL,
  status TEXT NOT NULL, result_json TEXT NOT NULL DEFAULT '{}',
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS preferences(key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""


def init_db(reset: bool = False) -> None:
    if reset:
        for suffix in ("", "-wal", "-shm"):
            p = DB_PATH.with_name(DB_PATH.name + suffix) if suffix else DB_PATH
            if p.exists():
                p.unlink()
    with connect() as conn:
        conn.executescript(SCHEMA)
        _seed(conn)
    cleanup_expired_sessions()


def _seed(conn: sqlite3.Connection) -> None:
    if conn.execute("SELECT COUNT(*) AS n FROM contacts").fetchone()["n"] == 0:
        contacts = [
            ("c_mom", "妈妈", "13800138001", ["妈", "母亲", "老妈", "娘"], "家人", "#e11d48", 1),
            ("c_dad", "爸爸", "13800138002", ["爸", "父亲", "老爸"], "家人", "#0284c7", 1),
            ("c_zhang", "张阿姨", "13900139003", ["张姐", "张姨", "阿姨"], "邻居", "#a16207", 0),
            ("c_li", "李医生", "13700137004", ["医生", "李主任"], "医生", "#0f766e", 0),
            ("c_wang", "王小明", "13600136005", ["小明", "同事", "小王"], "同事", "#7c3aed", 0),
        ]
        for cid, name, phone, alias, relation, color, fav in contacts:
            conn.execute(
                "INSERT INTO contacts VALUES(?,?,?,?,?,?,?,?)",
                (cid, name, phone, json.dumps(alias, ensure_ascii=False), relation, color, fav, iso()),
            )
    if conn.execute("SELECT COUNT(*) AS n FROM addresses").fetchone()["n"] == 0:
        addresses = [
            ("a_home", "家", "北京市朝阳区望京西园三区 12 号楼 1802 室", "李然", "13800138001", 1),
            ("a_office", "公司", "北京市海淀区中关村软件园 8 号楼 A 座 501", "李然", "13800138000", 0),
            ("a_school", "学校", "天津市津南区南开大学津南校区 学生公寓 5 号楼", "李然", "13800138000", 0),
        ]
        for aid, label, detail, contact, phone, default in addresses:
            conn.execute(
                "INSERT INTO addresses VALUES(?,?,?,?,?,?,?)",
                (aid, label, detail, contact, phone, default, iso()),
            )
    defaults = {
        "nickname": "李然",
        "city": "北京",
        "font_scale": "1",
        "voice_reply": "true",
        "llm_mode": "auto",
        "big_font": "false",
        "demo_mode": "false",
    }
    for key, value in defaults.items():
        conn.execute("INSERT OR IGNORE INTO preferences VALUES(?,?)", (key, value))


# --------------------------------------------------------------------------
# 联系人 / 地址
# --------------------------------------------------------------------------
def row_to_contact(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    d["alias"] = json.loads(d.pop("alias_json") or "[]")
    d["favorite"] = bool(d["favorite"])
    return d


def list_contacts() -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM contacts ORDER BY favorite DESC, created_at").fetchall()
    return [row_to_contact(r) for r in rows]


def add_contact(name: str, phone: str, alias: Iterable[str] = (), relation: str = "") -> dict[str, Any]:
    cid = "c_" + uuid.uuid4().hex[:8]
    color = ["#0f766e", "#e11d48", "#0284c7", "#a16207", "#7c3aed"][hash(name) % 5]
    with connect() as conn:
        conn.execute(
            "INSERT INTO contacts VALUES(?,?,?,?,?,?,?,?)",
            (cid, name, phone, json.dumps(list(alias), ensure_ascii=False), relation, color, 0, iso()),
        )
    return get_contact(cid)


def get_contact(cid: str) -> dict[str, Any]:
    with connect() as conn:
        row = conn.execute("SELECT * FROM contacts WHERE id=?", (cid,)).fetchone()
    if not row:
        raise KeyError(cid)
    return row_to_contact(row)


def delete_contact(cid: str) -> bool:
    with connect() as conn:
        return conn.execute("DELETE FROM contacts WHERE id=?", (cid,)).rowcount > 0


def list_addresses() -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM addresses ORDER BY is_default DESC, created_at").fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["is_default"] = bool(d["is_default"])
        out.append(d)
    return out


def add_address(label: str, detail: str, contact_name: str = "", phone: str = "", is_default: bool = False) -> dict[str, Any]:
    aid = "a_" + uuid.uuid4().hex[:8]
    with connect() as conn:
        if is_default:
            conn.execute("UPDATE addresses SET is_default=0")
        conn.execute(
            "INSERT INTO addresses VALUES(?,?,?,?,?,?,?)",
            (aid, label, detail, contact_name, phone, 1 if is_default else 0, iso()),
        )
        row = conn.execute("SELECT * FROM addresses WHERE id=?", (aid,)).fetchone()
    d = dict(row)
    d["is_default"] = bool(d["is_default"])
    return d


def delete_address(aid: str) -> bool:
    with connect() as conn:
        return conn.execute("DELETE FROM addresses WHERE id=?", (aid,)).rowcount > 0


# --------------------------------------------------------------------------
# 提醒
# --------------------------------------------------------------------------
def create_reminder(title: str, due_at: datetime, due_text: str, session_id: str = "", repeat_rule: str = "none") -> dict[str, Any]:
    rid = "r_" + uuid.uuid4().hex[:8]
    with connect() as conn:
        conn.execute(
            "INSERT INTO reminders VALUES(?,?,?,?,?,?,?,?,?)",
            (rid, title, iso(due_at), due_text, repeat_rule, "active", "voice", session_id, iso()),
        )
        row = conn.execute("SELECT * FROM reminders WHERE id=?", (rid,)).fetchone()
    return dict(row)


def list_reminders(active_only: bool = True) -> list[dict[str, Any]]:
    q = "SELECT * FROM reminders"
    if active_only:
        q += " WHERE status='active'"
    q += " ORDER BY due_at"
    with connect() as conn:
        return [dict(r) for r in conn.execute(q).fetchall()]


def find_reminders(keyword: str) -> list[dict[str, Any]]:
    rows = list_reminders()
    if not keyword:
        return rows
    return [r for r in rows if keyword in r["title"] or keyword in r["due_text"]]


def cancel_reminder(rid: str) -> bool:
    with connect() as conn:
        return conn.execute("UPDATE reminders SET status='cancelled' WHERE id=? AND status='active'", (rid,)).rowcount > 0


def delete_reminder(rid: str) -> bool:
    with connect() as conn:
        return conn.execute("DELETE FROM reminders WHERE id=?", (rid,)).rowcount > 0


# --------------------------------------------------------------------------
# 订单
# --------------------------------------------------------------------------
def _order_progress(order: dict[str, Any]) -> int:
    try:
        created = datetime.fromisoformat(order["created_at"])
    except Exception:
        return 0
    elapsed = (now() - created).total_seconds()
    return max(0, min(len(ORDER_FLOW) - 1, int(elapsed // max(1, ORDER_STEP_SECONDS))))


def serialize_order(order: dict[str, Any]) -> dict[str, Any]:
    out = dict(order)
    out["items"] = json.loads(out.pop("items_json") or "[]")
    out["pricing"] = json.loads(out.pop("pricing_json") or "{}")
    progress = _order_progress(out)
    if out["status"] != "cancelled":
        out["status"] = ORDER_FLOW[progress][0]
    out["status_label"] = dict((s, label) for s, label, _ in ORDER_FLOW).get(out["status"], out["status"])
    out["progress"] = progress
    out["timeline"] = [
        {
            "status": s,
            "label": label,
            "detail": detail,
            "done": i <= progress and out["status"] != "cancelled",
            "active": i == progress,
        }
        for i, (s, label, detail) in enumerate(ORDER_FLOW)
    ]
    out["eta_text"] = "预计 " + str(out["eta_minutes"]) + " 分钟送达" if out["status"] != "delivered" else "已送达"
    return out


def create_order(
    merchant: dict[str, Any], items: list[dict[str, Any]], pricing: dict[str, Any],
    address: dict[str, Any], note: str = "", session_id: str = "",
) -> dict[str, Any]:
    oid = "o_" + uuid.uuid4().hex[:10]
    order_no = "LX" + now().strftime("%m%d") + uuid.uuid4().hex[:4].upper()
    with connect() as conn:
        conn.execute(
            "INSERT INTO orders VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                oid, order_no, merchant["id"], merchant["name"],
                json.dumps(items, ensure_ascii=False), json.dumps(pricing, ensure_ascii=False),
                address["detail"], address.get("phone", ""), note, "created",
                merchant["delivery_min"], session_id, iso(),
            ),
        )
        conn.execute(
            "INSERT INTO order_events(order_id,status,label,created_at) VALUES(?,?,?,?)",
            (oid, "created", "订单已提交", iso()),
        )
        row = conn.execute("SELECT * FROM orders WHERE id=?", (oid,)).fetchone()
    return serialize_order(dict(row))


def get_order(oid: str) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM orders WHERE id=?", (oid,)).fetchone()
    return serialize_order(dict(row)) if row else None


def list_orders(limit: int = 20) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM orders ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
    return [serialize_order(dict(r)) for r in rows]


def advance_order(oid: str) -> dict[str, Any] | None:
    """演示按钮：把订单时间线向前推进一步。"""
    order = get_order(oid)
    if not order:
        return None
    progress = order["progress"]
    if progress >= len(ORDER_FLOW) - 1:
        return order
    target_created = now() - timedelta(seconds=ORDER_STEP_SECONDS * (progress + 1) + 0.5)
    with connect() as conn:
        conn.execute("UPDATE orders SET created_at=? WHERE id=?", (iso(target_created), oid))
        conn.execute(
            "INSERT INTO order_events(order_id,status,label,created_at) VALUES(?,?,?,?)",
            (oid, ORDER_FLOW[progress + 1][0], ORDER_FLOW[progress + 1][1], iso()),
        )
    return get_order(oid)


def cancel_order(oid: str) -> dict[str, Any] | None:
    order = get_order(oid)
    if not order:
        return None
    if order["status"] not in ("created",):
        return None
    with connect() as conn:
        conn.execute("UPDATE orders SET status='cancelled' WHERE id=?", (oid,))
    return get_order(oid)


# --------------------------------------------------------------------------
# 会话 / 审计 / 偏好
# --------------------------------------------------------------------------
def load_session(sid: str) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM sessions WHERE id=?", (sid,)).fetchone()
    if not row:
        return None
    d = dict(row)
    try:
        updated = datetime.fromisoformat(d["updated_at"])
    except (TypeError, ValueError):
        updated = now() - timedelta(hours=SESSION_TTL_HOURS + 1)
    if updated < now() - timedelta(hours=max(1, SESSION_TTL_HOURS)):
        with connect() as conn:
            conn.execute("DELETE FROM sessions WHERE id=?", (sid,))
        return None
    d["pending"] = json.loads(d.pop("pending_json") or "null")
    d["context"] = json.loads(d.pop("context_json") or "{}")
    return d


def save_session(sid: str, pending: dict | None, context: dict) -> None:
    with connect() as conn:
        conn.execute(
            "INSERT INTO sessions VALUES(?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET "
            "pending_json=excluded.pending_json, context_json=excluded.context_json, updated_at=excluded.updated_at",
            (sid, json.dumps(pending, ensure_ascii=False), json.dumps(context, ensure_ascii=False), iso(), iso()),
        )


def cleanup_expired_sessions(ttl_hours: int = SESSION_TTL_HOURS) -> int:
    """清理过期会话，避免长期演示时数据库无限增长。"""
    cutoff = iso(now() - timedelta(hours=max(1, ttl_hours)))
    with connect() as conn:
        return conn.execute("DELETE FROM sessions WHERE updated_at < ?", (cutoff,)).rowcount


_SENSITIVE_AUDIT_KEYS = {"phone", "address", "body", "content", "contact", "contact_name"}


def _redact_audit(value: Any, key: str = "") -> Any:
    """审计记录保留动作证据，但不落手机号、地址和消息正文。"""
    if key in _SENSITIVE_AUDIT_KEYS:
        if key == "phone" and isinstance(value, str) and len(value) >= 4:
            return "***" + value[-4:]
        return "[已脱敏]"
    if isinstance(value, dict):
        return {k: _redact_audit(v, k) for k, v in value.items()}
    if isinstance(value, list):
        return [_redact_audit(item, key) for item in value]
    return value


def log_task(session_id: str, intent: str, tool: str, args: dict, risk: str, status: str, result: dict) -> str:
    tid = "t_" + uuid.uuid4().hex[:8]
    safe_args = _redact_audit(args)
    safe_result = _redact_audit(result)
    with connect() as conn:
        conn.execute(
            "INSERT INTO tasks VALUES(?,?,?,?,?,?,?,?,?)",
            (tid, session_id, intent, tool, json.dumps(safe_args, ensure_ascii=False), risk, status,
             json.dumps(safe_result, ensure_ascii=False), iso()),
        )
    return tid


def list_tasks(limit: int = 30) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM tasks ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["args"] = json.loads(d.pop("args_json") or "{}")
        d["result"] = json.loads(d.pop("result_json") or "{}")
        out.append(d)
    return out


def create_note(content: str) -> dict[str, Any]:
    nid = "n_" + uuid.uuid4().hex[:8]
    with connect() as conn:
        conn.execute("INSERT INTO notes VALUES(?,?,?)", (nid, content, iso()))
    return {"id": nid, "content": content, "created_at": iso()}


def list_notes() -> list[dict[str, Any]]:
    with connect() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM notes ORDER BY created_at DESC").fetchall()]


def get_preferences() -> dict[str, str]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM preferences").fetchall()
    return {r["key"]: r["value"] for r in rows}


def set_preference(key: str, value: str) -> None:
    with connect() as conn:
        conn.execute("INSERT OR REPLACE INTO preferences VALUES(?,?)", (key, value))


def reset_demo() -> None:
    with connect() as conn:
        for table in ("orders", "order_events", "reminders", "notes", "tasks", "sessions"):
            conn.execute(f"DELETE FROM {table}")
