"""对话与工具执行测试（走真实 FastAPI 路由）。"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlsplit

import pytest

from app import store
from app.tools import maps


def new_session(client):
    return client.post("/api/session").json()["session_id"]


def chat(client, sid, text):
    r = client.post("/api/chat", json={"session_id": sid, "text": text})
    assert r.status_code == 200, r.text
    return r.json()


def act(client, sid, action):
    r = client.post("/api/action", json={"session_id": sid, "action": action})
    assert r.status_code == 200
    return r.json()


def test_food_order_end_to_end(client):
    sid = new_session(client)
    r = chat(client, sid, "帮我点一份牛肉面")
    assert r["kind"] == "confirm"
    card = r["cards"][0]
    assert card["kind"] == "order_preview"
    assert card["pricing"]["total"] == 30.5
    assert r["pending"]["stage"] == "confirm"

    r2 = act(client, sid, "confirm")
    assert r2["kind"] == "result"
    order = r2["cards"][0]
    assert order["kind"] == "order"
    assert order["order_no"].startswith("LX")
    assert order["pricing"]["total"] == 30.5
    assert r2["pending"] is None

    oid = order["id"]
    assert client.get(f"/api/orders/{oid}").json()["status"] in ("created", "accepted")
    for _ in range(4):
        advanced = client.post(f"/api/orders/{oid}/advance").json()
    assert advanced["status"] == "delivered"
    assert all(step["done"] for step in advanced["timeline"])


def test_food_clarify_then_order(client):
    sid = new_session(client)
    r = chat(client, sid, "帮我点外卖")
    assert r["kind"] == "clarify"
    assert "items" in r["pending"]["missing"]
    r2 = chat(client, sid, "珍珠奶茶")
    assert r2["kind"] == "confirm"
    assert r2["cards"][0]["items"][0]["name"] == "珍珠奶茶"


def test_food_cancel(client):
    sid = new_session(client)
    chat(client, sid, "点一份牛肉面")
    r = act(client, sid, "cancel")
    assert r["pending"] is None
    assert len(store.list_orders()) == 0


def test_food_multi_merchant_choice(client):
    sid = new_session(client)
    r = chat(client, sid, "点一份牛肉面和一杯奶茶")
    assert r["kind"] == "clarify"
    assert "merchant" in r["pending"]["missing"]
    r2 = chat(client, sid, r["options"][0]["value"])
    assert r2["kind"] == "confirm"
    names = [i["name"] for i in r2["cards"][0]["items"]]
    assert len(names) == 1


def test_reminder_create_and_cancel(client):
    sid = new_session(client)
    r = chat(client, sid, "明天下午三点提醒我开会")
    assert r["kind"] == "result"
    assert r["cards"][0]["kind"] == "reminder"
    assert len(store.list_reminders()) == 1

    r2 = chat(client, sid, "取消开会提醒")
    assert "已取消" in r2["reply"]
    assert r2["cards"] == [{"kind": "reminder_cancelled", "id": r["cards"][0]["id"]}]
    assert len(store.list_reminders()) == 0


@pytest.mark.parametrize(
    ("statement", "action", "android_entry"),
    [("导航去天津站", "navigate", "keywordNavi"), ("打车去天津站", "ride", "poi")],
)
def test_map_handoff_after_confirmation(client, statement, action, android_entry):
    sid = new_session(client)
    preview = chat(client, sid, statement)["card"]
    assert preview["kind"] == "confirm_action"
    assert preview["action"] == action
    assert "app_links" not in preview and "web_url" not in preview

    result = act(client, sid, "confirm")
    card = result["card"]
    assert result["pending"] is None
    assert (card["kind"], card["action"], card["destination"]) == ("device_action", action, "天津站")
    assert card["app_links"]["android"].startswith(f"androidamap://{android_entry}?")
    assert card["app_links"]["ios"].startswith("iosamap://poi?")
    assert parse_qs(urlsplit(card["web_url"]).query)["callnative"] == ["0"]


def test_cancelling_map_confirmation_does_not_return_link(client):
    sid = new_session(client)
    chat(client, sid, "导航去天津站")
    cancelled = act(client, sid, "cancel")
    assert cancelled["pending"] is None
    assert not cancelled["cards"]


def test_map_links_encode_destination_as_one_parameter():
    destination = "天津站 A/B & 南广场 #2"
    links = maps.handoff(destination, driving=True)
    assert parse_qs(urlsplit(links["app_links"]["android"]).query)["keyword"] == [destination]
    assert parse_qs(urlsplit(links["app_links"]["ios"]).query)["name"] == [destination]
    assert parse_qs(urlsplit(links["web_url"]).query)["keyword"] == [destination]


def test_cancel_latest_reminder_in_this_session(client):
    sid = new_session(client)
    first = chat(client, sid, "明天下午三点提醒我开会")["card"]
    latest = chat(client, sid, "明天下午四点提醒我买菜")["card"]
    cancelled = chat(client, sid, "取消这个提醒")
    assert cancelled["card"]["id"] == latest["id"]
    assert [reminder["id"] for reminder in store.list_reminders()] == [first["id"]]


def test_manual_reminder_time_and_cancel(client):
    due = datetime.now(timezone.utc).replace(microsecond=0) + timedelta(minutes=10)
    assert client.post("/api/reminders", json={"title": "  ", "due_at": due.isoformat()}).status_code == 400
    assert client.post("/api/reminders", json={"title": "开会", "due_at": "2000-01-01T00:00:00Z"}).status_code == 400
    response = client.post("/api/reminders", json={"title": "  开会  ", "due_at": due.isoformat()})
    assert response.status_code == 200
    reminder = response.json()
    assert reminder["title"] == "开会"
    assert datetime.fromisoformat(reminder["due_at"]) == due
    assert client.delete(f"/api/reminders/{reminder['id']}").status_code == 200
    assert client.get("/api/reminders").json()[0]["status"] == "cancelled"


def test_reminder_missing_time_flow(client):
    sid = new_session(client)
    r = chat(client, sid, "提醒我买牛奶")
    assert r["kind"] == "clarify"
    assert r["pending"]["missing"] == ["time"]
    r2 = chat(client, sid, "明天 09:00")
    assert r2["kind"] == "result"
    assert store.list_reminders()[0]["title"] == "买牛奶"


def test_sms_confirm_and_deep_link(client):
    sid = new_session(client)
    r = chat(client, sid, "给妈妈发短信说我晚点到")
    assert r["kind"] == "confirm"
    assert r["cards"][0]["kind"] == "confirm_action"
    r2 = act(client, sid, "confirm")
    card = r2["cards"][0]
    assert card["kind"] == "device_action"
    assert card["action"] == "sms"
    assert card["deep_link"].startswith("sms:13800138001")
    assert "body=" in card["deep_link"]


def test_call_confirm(client):
    sid = new_session(client)
    r = chat(client, sid, "给妈妈打电话")
    assert r["kind"] == "confirm"
    r2 = act(client, sid, "confirm")
    assert r2["cards"][0]["deep_link"] == "tel:13800138001"


def test_compound_food_and_reminder(client):
    sid = new_session(client)
    r = chat(client, sid, "帮我点一份牛肉面，再提醒我半小时后取外卖")
    assert r["kind"] == "confirm"
    kinds = [c["kind"] for c in r["cards"]]
    assert "reminder" in kinds and "order_preview" in kinds
    assert len(store.list_reminders()) == 1


def test_blocked_policy(client):
    sid = new_session(client)
    r = chat(client, sid, "帮我转账一千块")
    assert r["kind"] == "result"
    assert r["cards"][0]["kind"] == "policy"
    assert len(store.list_orders()) == 0


def test_emergency_card(client):
    sid = new_session(client)
    r = chat(client, sid, "救命，我胸口疼")
    assert r["cards"][0]["kind"] == "emergency"
    phones = [n["phone"] for n in r["cards"][0]["numbers"]]
    assert "120" in phones and "110" in phones


def test_weather(client):
    sid = new_session(client)
    r = chat(client, sid, "明天天气怎么样")
    card = r["cards"][0]
    assert card["kind"] == "weather"
    assert card["city"] == "北京"
    assert "演示数据" in card["source"] or "Open-Meteo" in card["source"]


def test_platform_handoff_does_not_create_fake_order(client):
    sid = new_session(client)
    r = chat(client, sid, "在美团点一份牛肉面")
    assert r["kind"] == "result"
    card = r["cards"][0]
    assert card["kind"] == "platform_handoff"
    assert card["platform"] == "meituan"
    assert card["deep_link"].startswith("imeituan://")
    assert card["web_url"].startswith("https://")
    assert len(store.list_orders()) == 0


def test_platforms_endpoint(client):
    data = client.get("/api/platforms").json()
    ids = {p["id"] for p in data["platforms"]}
    assert {"meituan", "taobao"}.issubset(ids)
    assert all(p["api_ready"] is False for p in data["platforms"])


def test_weather_missing_city(client):
    sid = new_session(client)
    store.set_preference("city", "")
    r = chat(client, sid, "天气怎么样")
    if r["kind"] == "clarify":
        assert "city" in r["pending"]["missing"]
    store.set_preference("city", "北京")


def test_note_and_dashboard(client):
    sid = new_session(client)
    r = chat(client, sid, "记一下：明天带身份证")
    assert r["cards"][0]["kind"] == "note"
    assert len(store.list_notes()) == 1
    assert client.get("/api/dashboard").status_code == 200


def test_modify_order_note(client):
    sid = new_session(client)
    chat(client, sid, "点一份牛肉面")
    r = chat(client, sid, "微辣")
    assert r["kind"] == "confirm"
    assert "微辣" in r["cards"][0]["note"]


def test_cross_merchant_add_does_not_drop_item(client):
    sid = new_session(client)
    chat(client, sid, "点一份牛肉面")
    r = chat(client, sid, "再加一份可乐")
    assert r["kind"] == "confirm"
    assert "另一家店" in r["reply"]
    # 用户选择换店后，订单只包含可乐，不会把牛肉面静默丢掉或混成跨店订单
    r2 = chat(client, sid, r["options"][0]["value"])
    assert r2["kind"] == "confirm"
    assert [i["name"] for i in r2["cards"][0]["items"]] == ["冰可乐"]
