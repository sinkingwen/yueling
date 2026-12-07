"""会话生命周期、隐私脱敏和 HTTP 安全基线。"""
from __future__ import annotations

import json
from datetime import timedelta

from app import store
from app import main as main_module


def test_expired_session_is_deleted():
    store.save_session("expired-session", {"intent": "call"}, {"phone": "13800138001"})
    expired = store.iso(store.now() - timedelta(hours=100))
    with store.connect() as conn:
        conn.execute("UPDATE sessions SET updated_at=? WHERE id=?", (expired, "expired-session"))
    assert store.load_session("expired-session") is None
    with store.connect() as conn:
        assert conn.execute("SELECT 1 FROM sessions WHERE id=?", ("expired-session",)).fetchone() is None


def test_task_audit_redacts_nested_sensitive_values():
    store.log_task(
        "s1", "send_sms", "device.sms",
        {"phone": "13800138001", "body": "我晚点到", "contact": {"name": "妈妈", "phone": "13800138001"}},
        "confirm", "done", {"address": "北京市测试路 1 号", "content": "私密正文"},
    )
    task = store.list_tasks(1)[0]
    rendered = json.dumps(task, ensure_ascii=False)
    assert "我晚点到" not in rendered
    assert "北京市测试路" not in rendered
    assert "13800138001" not in rendered
    assert "***8001" in rendered
    assert '"contact": "[已脱敏]"' in rendered


def test_api_security_headers(client):
    response = client.get("/api/health")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert response.headers["cache-control"] == "no-store"


def test_accessibility_preferences_allowlist(client):
    values = {
        "care_mode": "true", "high_contrast": "true", "simple_mode": "true",
        "voice_rate": "0.82", "voice_volume": "0.8", "demo_mode": "true",
        "not_allowed": "secret",
    }
    response = client.patch("/api/preferences", json={"values": values})
    assert response.status_code == 200
    saved = response.json()
    for key in values.keys() - {"not_allowed"}:
        assert saved[key] == values[key]
    assert "not_allowed" not in saved


def test_optional_admin_token(client, monkeypatch):
    monkeypatch.setattr(main_module, "ADMIN_TOKEN", "test-admin-token")
    assert client.post("/api/demo/reset").status_code == 403
    assert client.post("/api/demo/reset", headers={"X-Admin-Token": "wrong"}).status_code == 403
    assert client.post("/api/demo/reset", headers={"X-Admin-Token": "test-admin-token"}).status_code == 200


def test_repeated_confirmation_does_not_duplicate_order(client):
    sid = client.post("/api/session").json()["session_id"]
    client.post("/api/chat", json={"session_id": sid, "text": "帮我点一份牛肉面"})
    first = client.post("/api/action", json={"session_id": sid, "action": "confirm"})
    second = client.post("/api/action", json={"session_id": sid, "action": "confirm"})
    assert first.status_code == second.status_code == 200
    assert len(store.list_orders()) == 1
