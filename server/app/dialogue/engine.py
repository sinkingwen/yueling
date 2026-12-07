"""对话编排：多轮槽位、确认策略、工具执行、结果播报。

核心原则：
1. 信息不全时一次只问一个关键问题；
2. 对外动作（电话/短信/打车/下单）先给预览，用户确认后才执行；
3. 本地可逆动作（提醒/备忘/闹钟）直接执行并支持撤销；
4. 任何工具执行都写审计记录，模型不直接碰系统能力。
"""
from __future__ import annotations

import hashlib
import json
import random
import re
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any
from urllib.parse import quote

from ..config import SESSION_TTL_HOURS, TZ
from .. import store
from ..nlu import lexicon, llm
from ..nlu.parser import (
    Understanding, detect_intent, match_address, match_contact, normalize, parse, question_for,
    _suggest_contacts,
)
from ..nlu.timeparse import cn_number, parse_time, strip_time_expressions
from ..tools import food as food_platform
from ..tools import maps as map_tools
from ..tools import platforms as platform_tools
from ..tools import weather as weather_tool

CONFIRM_WORDS = re.compile(r"^(确认|确定|好的|好|可以|行|嗯|是的|对|下单|提交|支付|就这个|就它了|没问题|ok|OK|yes)[！!。.吧呢]*$")
CONFIRM_CONTAINS = re.compile(r"(确认下单|确认支付|确认提交|就这个|就它了|下单吧|付吧)")
CANCEL_WORDS = re.compile(r"^(取消|算了|不要了|不点了|不用了|退出|重来|别弄了|停止)[吧了呢。.!！]*$")
CANCEL_CONTAINS = re.compile(r"(取消订单|取消操作|别下单|先不下单|不买了)")

HELP_TEXT = (
    "我是悦龄，一个让手机操作更简单的适老智能生活助手。你可以直接说：\n"
    "• 点外卖：帮我点一份牛肉面，送到公司\n"
    "• 打电话：给妈妈打电话\n"
    "• 发短信：给妈妈发短信说我晚点到\n"
    "• 设提醒：明天下午三点提醒我开会\n"
    "• 出行：打车去首都机场 / 导航去公司\n"
    "• 生活：明天天气怎么样 / 现在几点 / 打开微信\n"
    "涉及对外发送或花钱的操作，我都会先复述并等你确认。"
)

WEATHER_TEXT = {
    "晴": "晴，适合出门", "多云": "多云，体感舒适", "阴": "阴天，光线偏暗",
    "小雨": "有小雨，记得带伞", "阵雨": "可能有阵雨，带把伞更稳妥",
    "雷阵雨": "有雷阵雨，尽量减少户外活动", "小雪": "有小雪，注意保暖和路滑",
}

TRANSLATIONS = {
    ("谢谢", "en"): "Thank you.",
    ("你好", "en"): "Hello.",
    ("早上好", "en"): "Good morning.",
    ("晚安", "en"): "Good night.",
    ("再见", "en"): "Goodbye.",
    ("多少钱", "en"): "How much is it?",
    ("洗手间在哪里", "en"): "Where is the restroom?",
    ("我爱你", "en"): "I love you.",
    ("help", "zh"): "帮助",
    ("thank you", "zh"): "谢谢",
    ("hello", "zh"): "你好",
    ("谢谢", "ja"): "ありがとうございます。",
    ("你好", "ja"): "こんにちは。",
    ("早上好", "ja"): "おはようございます。",
    ("谢谢", "ko"): "감사합니다.",
    ("你好", "ko"): "안녕하세요.",
}

LANG_NAMES = {"en": "英语", "zh": "中文", "ja": "日语", "ko": "韩语", "fr": "法语",
              "de": "德语", "es": "西班牙语", "ru": "俄语"}


@dataclass
class Session:
    id: str
    pending: dict[str, Any] | None = None
    context: dict[str, Any] = field(default_factory=dict)
    created: datetime = field(default_factory=lambda: datetime.now(TZ))
    last_seen: datetime = field(default_factory=lambda: datetime.now(TZ))

    @property
    def stage(self) -> str:
        return (self.pending or {}).get("stage", "")


class ChatEngine:
    def __init__(self) -> None:
        self._cache: dict[str, Session] = {}

    # ------------------------------------------------------------------
    # 会话
    # ------------------------------------------------------------------
    def new_session(self) -> Session:
        self._prune_cache()
        sid = "s_" + uuid.uuid4().hex[:12]
        s = Session(sid)
        self._cache[sid] = s
        store.save_session(sid, None, s.context)
        return s

    def get_session(self, sid: str | None) -> Session:
        self._prune_cache()
        if sid and sid in self._cache:
            self._cache[sid].last_seen = datetime.now(TZ)
            return self._cache[sid]
        if sid:
            row = store.load_session(sid)
            if row:
                s = Session(sid, pending=row["pending"], context=row["context"])
                self._cache[sid] = s
                return s
        return self.new_session()

    def _persist(self, s: Session) -> None:
        s.last_seen = datetime.now(TZ)
        store.save_session(s.id, s.pending, s.context)

    def _prune_cache(self) -> None:
        cutoff = datetime.now(TZ) - timedelta(hours=max(1, SESSION_TTL_HOURS))
        expired = [sid for sid, session in self._cache.items() if session.last_seen < cutoff]
        for sid in expired:
            self._cache.pop(sid, None)

    def greeting(self, s: Session) -> dict[str, Any]:
        return {
            "session_id": s.id,
            "reply": "你好，我是悦龄。让手机更简单，让生活更从容。直接告诉我你想做什么。",
            "speech": "你好，我是悦龄。让手机更简单，让生活更从容。直接告诉我你想做什么。",
            "kind": "text",
            "cards": [],
            "card": None,
            "understanding": None,
            "pending": None,
            "suggestions": ["点一份牛肉面", "给妈妈打电话", "明天下午3点提醒我开会", "明天天气怎么样"],
            "demo_chips": ["帮我点一份牛肉面，送到公司", "给妈妈发短信说我晚点到",
                           "明天下午3点提醒我开会", "打车去首都机场"],
        }

    # ------------------------------------------------------------------
    # 入口
    # ------------------------------------------------------------------
    def handle(self, sid: str | None, text: str, device: dict | None = None) -> dict[str, Any]:
        s = self.get_session(sid)
        if device:
            s.context["device"] = device
        text = normalize(text)
        if not text:
            return self._resp(s, "我在听，请说一句话。", kind="text")

        # 保留最近对话，供大模型回答时理解上下文；只存短文本，不存录音。
        history = s.context.setdefault("history", [])
        history.append({"role": "user", "content": text[:400]})
        s.context["history"] = history[-10:]

        if s.pending:
            handled = self._handle_pending(s, text)
            if handled is not None:
                self._persist(s)
                return handled

        parts = split_compound(text)
        if len(parts) > 1:
            res = self._handle_compound(s, parts)
            self._persist(s)
            return res

        u = parse(text, contacts=store.list_contacts(), addresses=store.list_addresses(),
                  default_city=store.get_preferences().get("city", "北京"))
        u = self._maybe_llm(text, u)
        res = self._apply(s, u)
        self._persist(s)
        return res

    def _maybe_llm(self, text: str, u: Understanding) -> Understanding:
        """低置信度时才请大模型帮忙“改写”，执行仍由规则/工具层完成。"""
        if not llm.available() or u.intent in ("emergency", "blocked"):
            return u
        if u.confidence >= 0.62 and u.intent != "unknown":
            return u
        routed = llm.route(text)
        if not routed:
            return u
        if routed.get("error"):
            u.trace.append("LLM 调用失败，已回退规则引擎：" + routed["error"])
            return u
        if routed["intent"] == "unknown":
            return u
        u2 = parse(routed["normalized"], contacts=store.list_contacts(), addresses=store.list_addresses(),
                   default_city=store.get_preferences().get("city", "北京"))
        if u2.intent == routed["intent"] or (u.intent == "unknown" and u2.intent != "unknown"):
            u2.engine = "llm"
            u2.confidence = max(u2.confidence, min(0.95, routed["confidence"]))
            u2.trace.append(f"LLM 兜底：意图 {routed['intent']}，改写为「{routed['normalized']}」")
            return u2
        return u

    def _last_user_text(self, s: Session) -> str:
        for item in reversed(s.context.get("history") or []):
            if item.get("role") == "user":
                return str(item.get("content", ""))
        return ""

    def _llm_answer(self, s: Session) -> dict[str, Any] | None:
        if not llm.available():
            return None
        text = self._last_user_text(s)
        if len(text.strip()) < 2:
            return None
        history = (s.context.get("history") or [])[:-1]
        return llm.answer(text, history)

    def action(self, sid: str | None, name: str) -> dict[str, Any]:
        s = self.get_session(sid)
        name = (name or "").lower()
        if name in ("cancel", "取消"):
            had = bool(s.pending)
            s.pending = None
            self._persist(s)
            return self._resp(s, "已取消，没有执行任何操作。" if had else "当前没有待确认的操作。",
                              kind="text", suggestions=["点一份牛肉面", "给妈妈打电话"])
        if name in ("confirm", "确认"):
            if not s.pending or s.stage != "confirm":
                return self._resp(s, "当前没有需要确认的操作。", kind="text")
            res = self._execute_pending(s)
            self._persist(s)
            return res
        return self._resp(s, "无法识别的操作。", kind="text")

    # ------------------------------------------------------------------
    # 多轮
    # ------------------------------------------------------------------
    def _handle_pending(self, s: Session, text: str) -> dict[str, Any] | None:
        p = s.pending or {}
        if CANCEL_WORDS.match(text) or CANCEL_CONTAINS.search(text):
            s.pending = None
            return self._resp(s, "好，已取消这次操作。", kind="text",
                              suggestions=["重新点一份", "给妈妈打电话"])

        if p.get("stage") == "confirm":
            if CONFIRM_WORDS.match(text) or CONFIRM_CONTAINS.search(text):
                return self._execute_pending(s)
            modified = self._modify_pending(s, text)
            if modified:
                return modified
            # 用户说了完全不同的新需求：先取消当前待确认任务，再按新需求处理
            new_u = parse(text, contacts=store.list_contacts(), addresses=store.list_addresses(),
                          default_city=store.get_preferences().get("city", "北京"))
            if new_u.intent != "unknown" and not new_u.missing:
                label = lexicon.INTENTS.get(p.get("intent", ""), {}).get("label", "刚才的操作")
                s.pending = None
                res = self._apply(s, new_u)
                res["reply"] = f"已取消{label}。{res['reply']}"
                res["speech"] = res["reply"]
                return res
            return self._resp(s, "还没有确认。你可以说“确认”执行，说“取消”放弃，也可以直接修改内容。",
                              kind="confirm", understanding=p.get("understanding"),
                              pending=public_pending(s.pending),
                              suggestions=["确认", "取消"])

        # stage == collect
        if p.get("intent") == "send_sms" and p.get("missing") == ["body"]:
            # 短信正文允许任意内容，不再做意图识别
            p["slots"]["body"] = text.strip()
            p["missing"] = []
        elif p.get("intent") == "note" and p.get("missing") == ["content"]:
            p["slots"]["content"] = text.strip()
            p["missing"] = []
        elif p.get("intent") == "search" and p.get("missing") == ["query"]:
            p["slots"]["query"] = text.strip()
            p["missing"] = []
        else:
            ok = self._fill_slot(p, text)
            if not ok:
                u2 = parse(text, contacts=store.list_contacts(), addresses=store.list_addresses(),
                           default_city=store.get_preferences().get("city", "北京"))
                if u2.intent not in ("unknown",) and not u2.missing and u2.intent != p.get("intent"):
                    s.pending = None
                    return self._apply(s, u2)
                return self._resp(s, p.get("question") or "能再补充一点信息吗？",
                                  kind="clarify", understanding=p.get("understanding"),
                                  pending=public_pending(p), options=p.get("options") or [])

        if p.get("missing"):
            u = self._understanding_from_pending(p)
            q, opts = question_for(u.intent, p["missing"][0], p["slots"],
                                   store.list_contacts(), store.list_addresses(), datetime.now(TZ))
            p["question"], p["options"] = q, opts
            u.question, u.options = q, opts
            u.missing = p["missing"]
            p["understanding"] = u.to_dict()
            s.pending = p
            return self._resp(s, q, kind="clarify", options=opts, understanding=u.to_dict(),
                              pending=public_pending(p))

        u = self._understanding_from_pending(p)
        s.pending = None
        return self._apply(s, u)

    def _fill_slot(self, p: dict[str, Any], text: str) -> bool:
        slot = (p.get("missing") or [None])[0]
        slots = p["slots"]
        intent = p.get("intent")
        text = text.strip()
        if not slot:
            return False

        if slot == "time":
            pt = parse_time(text, datetime.now(TZ))
            if not pt.dt or not pt.has_time:
                return False
            slots["time"] = {
                "iso": pt.dt.isoformat(timespec="minutes"), "human": pt.human,
                "has_time": True, "has_date": pt.has_date, "precision": pt.precision,
            }
            slots.pop("time_past", None)
        elif slot == "title":
            slots["title"] = strip_time_expressions(text)[:40] or text[:40]
        elif slot == "contact":
            phone = re.sub(r"\D", "", text)
            if 7 <= len(phone) <= 13:
                slots["phone"] = phone
                slots["contact_name"] = ""
            else:
                c, cands = match_contact(text, store.list_contacts())
                if not c:
                    p["question"] = f"通讯录里没有找到「{text.strip()}」。可以说另一个联系人，或直接说手机号。"
                    p["options"] = _suggest_contacts(store.list_contacts())
                    return False
                slots["contact"] = c
                slots["phone"] = c["phone"]
                slots["contact_name"] = c["name"]
        elif slot == "body":
            slots["body"] = text
        elif slot == "merchant":
            cands = slots.get("_multi_items") or []
            names = list(dict.fromkeys(i.get("merchant_name", "") for i in cands))
            chosen_name = next((n for n in names if n and n in text), "")
            if not chosen_name:
                hit = next((i for i in cands if i.get("name") and i["name"] in text), None)
                chosen_name = hit.get("merchant_name", "") if hit else ""
            if not chosen_name:
                return False
            chosen = [i for i in cands if i.get("merchant_name") == chosen_name]
            if not chosen:
                return False
            slots["items"] = chosen
            slots.pop("_multi_items", None)
            mid = chosen[0].get("merchant_id")
            m = food_platform.merchant_by_id(mid) if mid else None
            if m:
                slots["merchant"] = food_platform.merchant_brief(m)
        elif slot == "items":
            items, others = food_platform.match_dishes(text)
            if not items:
                opts = [{"label": f"{x['label']} · ¥{x['name']}", "value": x["label"]}
                        for x in food_platform.suggest_items()]
                p["options"] = opts
                p["question"] = "我没在演示菜单里找到这道菜，可以换一个，或直接说“牛肉面”。"
                return False
            slots["items"] = items
            slots["alternatives"] = others
            mid = items[0].get("merchant_id")
            m = food_platform.merchant_by_id(mid) if mid else None
            if m:
                slots["merchant"] = food_platform.merchant_brief(m)
        elif slot == "address":
            addr, hits = match_address(text, store.list_addresses())
            if not addr:
                p["question"] = "请选择一个已保存的地址，或者先在「联系人」页添加新地址。"
                p["options"] = [{"label": f"{a['label']} · {a['detail'][:14]}", "value": f"送到{a['label']}"}
                                for a in store.list_addresses()]
                return False
            slots["address"] = addr
            slots.pop("address_assumed", None)
        elif slot == "minutes":
            m = re.search(r"(\d{1,3}|半|[一二两三四五六七八九十]{1,2})\s*(?:个)?\s*(分钟|分|小时|钟头)", text)
            if not m:
                return False
            minutes = 30 if m.group(1) == "半" else (cn_number(m.group(1)) or 0)
            if m.group(2) in ("小时", "钟头"):
                minutes *= 60
            slots["minutes"] = minutes
        elif slot == "city":
            city = next((c for c in lexicon.CITIES if c in text), "")
            if not city:
                city = re.sub(r"(的)?天气.*$", "", text).strip()
            if not city or len(city) > 8:
                return False
            slots["city"] = city
        elif slot == "destination":
            dest = re.sub(r"^(?:去|到|导航到|导航去|打车去|打车到)", "", text).strip(" ，,。")
            if not dest:
                return False
            slots["destination"] = dest
        elif slot == "app":
            app = next((v for k, v in lexicon.APP_ALIASES.items() if k in text.lower()), "")
            if not app:
                return False
            slots["app"] = app
            slots["info"] = lexicon.APPS.get(app)
        elif slot == "content":
            slots["content"] = text.strip()
        elif slot == "query":
            slots["query"] = text.strip()
        elif slot == "target":
            mapping = {"英文": "en", "英语": "en", "中文": "zh", "日语": "ja", "日文": "ja",
                       "韩语": "ko", "法语": "fr", "德语": "de"}
            code = next((v for k, v in mapping.items() if k in text), "")
            if not code:
                return False
            slots["target"] = code
        else:
            return False

        p["missing"] = [m for m in p.get("missing", []) if m != slot]
        return True

    def _modify_pending(self, s: Session, text: str) -> dict[str, Any] | None:
        p = s.pending or {}
        intent = p.get("intent")
        slots = p.get("slots", {})
        changed = False

        if intent == "order_food":
            items, _ = food_platform.match_dishes(text)
            if items:
                replace = bool(re.search(r"^(换成|改成)", text))
                existing = {i["item_id"]: i for i in slots.get("items", [])}
                current_mid = next(iter(existing.values()), {}).get("merchant_id") if existing else None
                new_mids = {i.get("merchant_id") for i in items}
                # 一次订单只能有一家店：跨店追加时先问，不能悄悄丢掉新点的东西
                if existing and not replace and new_mids - {current_mid}:
                    new_item = items[0]
                    new_merchant = new_item.get("merchant_name", "另一家店")
                    u = self._understanding_from_pending({**p, "missing": []})
                    s.pending = p
                    return self._resp(
                        s,
                        f"「{new_item['name']}」在{new_merchant}，当前订单在另一家店。"
                        "一次只能在一家店下单，要换过去吗？",
                        kind="confirm", understanding=u.to_dict(),
                        pending=public_pending(p),
                        options=[
                            {"label": f"换成{new_merchant}", "value": f"换成{new_merchant}的{new_item['name']}"},
                            {"label": "保持当前订单", "value": "取消"},
                        ],
                    )
                if replace:
                    slots["items"] = items
                else:
                    for it in items:
                        if it["item_id"] in existing:
                            existing[it["item_id"]]["qty"] += it["qty"]
                        else:
                            existing[it["item_id"]] = it
                    slots["items"] = list(existing.values())
                mid = slots["items"][0].get("merchant_id")
                m = food_platform.merchant_by_id(mid) if mid else None
                if m:
                    slots["merchant"] = food_platform.merchant_brief(m)
                changed = True
            addr, _ = match_address(text, store.list_addresses())
            if addr and re.search(r"送|地址|改到|换到", text):
                slots["address"] = addr
                slots.pop("address_assumed", None)
                changed = True
            note = food_platform.detect_note(text)
            if note:
                slots["note"] = "、".join(dict.fromkeys(filter(None, [slots.get("note", ""), note])))
                changed = True

        elif intent in ("call", "send_sms"):
            if re.search(r"换成|改成|发给|打给", text) or match_contact(text, store.list_contacts())[0]:
                c, _ = match_contact(text, store.list_contacts())
                if c:
                    slots["contact"] = c
                    slots["phone"] = c["phone"]
                    slots["contact_name"] = c["name"]
                    changed = True
            if intent == "send_sms" and re.search(r"内容|改成|说", text):
                body = re.sub(r"^.*?(?:内容(?:改成|是|为)?|改成|说)\s*", "", text).strip(" ：:，,")
                if body:
                    slots["body"] = body
                    changed = True

        elif intent in ("reminder_create", "alarm"):
            pt = parse_time(text, datetime.now(TZ))
            if pt.dt and pt.has_time:
                slots["time"] = {"iso": pt.dt.isoformat(timespec="minutes"), "human": pt.human,
                                 "has_time": True, "has_date": pt.has_date, "precision": pt.precision}
                slots.pop("time_past", None)
                other = strip_time_expressions(text)
                other = re.sub(r"^(改成|换成|改到|换到|是)\s*", "", other).strip()
                if other and not re.match(r"^(提醒|时间|吧|呢)", other):
                    slots["title"] = other[:40]
                changed = True

        if changed:
            u = self._understanding_from_pending(p)
            p["missing"] = []
            p["stage"] = "confirm"
            p["understanding"] = u.to_dict()
            s.pending = p
            return self._apply(s, u, prefix="已更新。")
        return None

    def _understanding_from_pending(self, p: dict[str, Any]) -> Understanding:
        u = Understanding(
            intent=p.get("intent", "unknown"),
            confidence=p.get("confidence", 0.8),
            slots=p.get("slots", {}),
            missing=p.get("missing", []),
            risk=p.get("risk", "auto"),
            reason=p.get("reason", "多轮补充"),
            question=p.get("question", ""),
            options=p.get("options", []),
            engine="dialogue",
        )
        return u

    # ------------------------------------------------------------------
    # 应用理解结果
    # ------------------------------------------------------------------
    def _apply(self, s: Session, u: Understanding, prefix: str = "") -> dict[str, Any]:
        s.context["last_understanding"] = u.to_dict()

        if u.intent == "unknown":
            answer = self._llm_answer(s)
            if answer:
                u.engine = "llm"
                u.confidence = max(u.confidence, 0.72)
                u.trace.append(f"Open QA：由大模型回答（{answer['model']}，非实时）")
                card = {
                    "kind": "answer", "title": "悦龄回答", "text": answer["reply"],
                    "model": answer["model"], "source": "模型知识回答（非实时）",
                    "query": self._last_user_text(s),
                }
                return self._resp(s, answer["reply"], kind="result", cards=[card],
                                  understanding=u.to_dict(),
                                  suggestions=["明天天气怎么样", "设个提醒", "打开微信"])
            return self._resp(s, prefix + (u.question or HELP_TEXT), kind="clarify",
                              understanding=u.to_dict(), options=u.options,
                              suggestions=["点一份牛肉面", "给妈妈打电话", "明天下午3点提醒我开会"])
        if u.intent == "blocked":
            reason = u.slots.get("reason", "")
            msg = next((m for p, m in lexicon.BLOCKED_PATTERNS if re.search(p, reason)), "")
            if not msg:
                msg = "这个请求涉及高风险操作，我不能执行。请通过官方渠道办理。"
            return self._resp(s, prefix + msg, kind="result", understanding=u.to_dict(),
                              cards=[{"kind": "policy", "title": "该操作未被执行", "message": msg}],
                              suggestions=["明天天气怎么样", "给妈妈打电话"])
        if u.intent == "greeting":
            return self._resp(s, prefix + HELP_TEXT, kind="text", understanding=u.to_dict(),
                              suggestions=["点一份牛肉面", "明天天气怎么样", "现在几点"])
        if u.intent == "emergency":
            card = self._emergency_card()
            return self._resp(s, prefix + "我已把紧急入口准备好。如遇立即危险，请直接拨打 120 或 110；"
                              "这个应用不能替代急救服务，也无法确认对方是否接听。",
                              kind="result", cards=[card], understanding=u.to_dict(),
                              suggestions=["拨打 120", "联系家人"])
        if u.missing:
            p = self._pending_from(u, stage="collect")
            s.pending = p
            return self._resp(s, prefix + u.question, kind="clarify", options=u.options,
                              understanding=u.to_dict(), pending=public_pending(p))

        if u.risk == "confirm":
            card = self._preview(u)
            p = self._pending_from(u, stage="confirm")
            s.pending = p
            reply = prefix + self._confirm_prompt(u)
            return self._resp(s, reply, kind="confirm", cards=[card] if card else [],
                              understanding=u.to_dict(), pending=public_pending(p),
                              suggestions=["确认", "取消"],
                              options=self._confirm_options(u))

        # auto：直接执行
        reply, cards, suggestions = self._execute(s, u)
        return self._resp(s, prefix + reply, kind="result", cards=cards,
                          understanding=u.to_dict(), suggestions=suggestions)

    def _pending_from(self, u: Understanding, stage: str) -> dict[str, Any]:
        return {
            "intent": u.intent, "slots": u.slots, "missing": u.missing, "risk": u.risk,
            "question": u.question, "options": u.options, "confidence": u.confidence,
            "reason": u.reason, "stage": stage, "understanding": u.to_dict(),
            "created_at": datetime.now(TZ).isoformat(timespec="seconds"),
        }

    def _confirm_prompt(self, u: Understanding) -> str:
        if u.intent == "order_food":
            merchant = u.slots.get("merchant") or {}
            note = u.slots.get("note") or ""
            addr = u.slots.get("address") or {}
            assumed = "（已默认使用，可修改）" if u.slots.get("address_assumed") else ""
            return (f"已在「{merchant.get('name', '演示商家')}」选好餐品，送到{addr.get('label', '')}{assumed}。"
                    + (f"备注：{note}。" if note else "")
                    + "请核对价格后确认下单。")
        if u.intent == "call":
            c = u.slots.get("contact")
            return f"准备拨打{'给' + c['name'] + ' ' if c else ''}{u.slots.get('phone', '')}，确认后打开系统拨号盘。"
        if u.intent == "send_sms":
            c = u.slots.get("contact")
            return f"准备发送短信给{c['name'] + ' ' if c else ''}{u.slots.get('phone', '')}，请核对内容后确认。"
        if u.intent == "navigate":
            return f"准备导航到「{u.slots.get('destination')}」，确认后打开地图应用。"
        if u.intent == "ride":
            return f"准备打车去「{u.slots.get('destination')}」，确认后打开打车/地图应用，由你完成叫车和支付。"
        return "请确认是否执行。"

    def _confirm_options(self, u: Understanding) -> list[dict[str, str]]:
        if u.intent == "order_food":
            opts = [{"label": "确认下单", "value": "确认"}, {"label": "取消", "value": "取消"}]
            if u.slots.get("address_assumed"):
                opts.insert(1, {"label": "换个地址", "value": "送到公司"})
            return opts
        return [{"label": "确认", "value": "确认"}, {"label": "取消", "value": "取消"}]

    # ------------------------------------------------------------------
    # 预览 / 执行
    # ------------------------------------------------------------------
    def _preview(self, u: Understanding) -> dict[str, Any] | None:
        if u.intent == "order_food":
            merchant, items = food_platform.build_selection(u.slots.get("items", []))
            address = u.slots.get("address")
            if not merchant or not address:
                return None
            prev = food_platform.order_preview(merchant, items, address, u.slots.get("note", ""))
            prev.update({"kind": "order_preview", "title": "确认外卖订单"})
            return prev
        if u.intent == "call":
            c = u.slots.get("contact")
            phone = u.slots.get("phone", "")
            return {
                "kind": "confirm_action", "action": "call", "title": "确认拨打电话",
                "fields": [
                    {"label": "拨打对象", "value": (c["name"] if c else "未知联系人")},
                    {"label": "号码", "value": phone},
                ],
                "phone": phone, "contact": c,
                "deep_link": f"tel:{phone}",
            }
        if u.intent == "send_sms":
            c = u.slots.get("contact")
            phone = u.slots.get("phone", "")
            body = u.slots.get("body", "")
            return {
                "kind": "confirm_action", "action": "sms", "title": "确认发送短信",
                "fields": [
                    {"label": "收件人", "value": f"{c['name']} {phone}" if c else phone},
                    {"label": "短信内容", "value": body},
                ],
                "phone": phone, "body": body, "contact": c,
                "deep_link": f"sms:{phone}?body={quote(body)}",
                "deep_link_ios": f"sms:{phone}&body={quote(body)}",
            }
        if u.intent == "navigate":
            dest = u.slots.get("destination", "")
            mode = u.slots.get("mode", "driving")
            mode_name = {"walking": "步行", "bicycling": "骑行", "transit": "公交", "driving": "驾车"}.get(mode, "驾车")
            return {
                "kind": "confirm_action", "action": "navigate", "title": "确认导航",
                "fields": [{"label": "目的地", "value": dest}, {"label": "出行方式", "value": mode_name}],
                "destination": dest,
            }
        if u.intent == "ride":
            dest = u.slots.get("destination", "")
            return {
                "kind": "confirm_action", "action": "ride", "title": "确认打车目的地",
                "fields": [{"label": "目的地", "value": dest},
                           {"label": "说明", "value": "将在地图中打开目的地，由你选择是否打车"}],
                "destination": dest,
            }
        if u.intent == "emergency":
            return self._emergency_card()
        return None

    def _execute_pending(self, s: Session) -> dict[str, Any]:
        p = s.pending or {}
        u = self._understanding_from_pending({**p, "missing": []})
        reply, cards, suggestions = self._execute(s, u, require_confirm_ok=True)
        s.pending = None
        return self._resp(s, reply, kind="result", cards=cards, understanding=u.to_dict(),
                          suggestions=suggestions)

    def _execute(self, s: Session, u: Understanding, require_confirm_ok: bool = False) -> tuple[str, list[dict], list[str]]:
        intent = u.intent
        slots = u.slots
        cards: list[dict] = []

        if intent == "order_food":
            if slots.get("handoff_only"):
                platform = slots.get("platform") or {"id": "meituan", "name": "美团"}
                query = slots.get("query", "")
                card = platform_tools.handoff(platform.get("id", "meituan"), query, slots.get("address"))
                store.log_task(
                    s.id, intent, "platform.handoff",
                    {"platform": platform.get("id"), "query": query}, "auto", "ready",
                    {"mode": "deeplink", "api_ready": False},
                )
                return (
                    f"已准备打开{platform.get('name')}搜索「{query}」。"
                    "真实选店、下单和支付都在平台内完成，我不接触你的账号或支付凭据。",
                    [card],
                    ["打开网页", "换个平台"],
                )
            merchant, items = food_platform.build_selection(slots.get("items", []))
            address = slots.get("address")
            if not merchant or not items or not address:
                return "订单信息不完整，请重新说一遍想点的餐品和地址。", [], ["重新点单"]
            preview = food_platform.order_preview(merchant, items, address, slots.get("note", ""))
            order = store.create_order(merchant, items, preview["pricing"], address, slots.get("note", ""), s.id)
            s.context["last_order_id"] = order["id"]
            store.log_task(s.id, intent, "food.order", {"items": items, "address": address["label"]},
                           "confirm", "done", {"order_id": order["id"], "total": preview["pricing"]["total"]})
            cards.append({"kind": "order", **order})
            return (f"订单已提交：{order['order_no']}，{merchant['name']}，共 ¥{order['pricing']['total']:.2f}。"
                    f"预计 {order['eta_minutes']} 分钟送达，支付为模拟支付，不会扣款。",
                    cards, ["查看订单", "再点一份", "取消订单"])

        if intent == "call":
            c = slots.get("contact")
            phone = slots.get("phone", "")
            name = c["name"] if c else phone
            store.log_task(s.id, intent, "device.call", {"phone": phone}, "confirm", "ready", {"contact": name})
            cards.append({
                "kind": "device_action", "action": "call", "title": "拨号已准备好",
                "contact": c, "phone": phone, "name": name,
                "deep_link": f"tel:{phone}",
                "hint": "点击下方按钮会打开手机拨号盘，由你最后确认拨出。",
            })
            return f"已准备好拨打{name}（{phone}）。点击按钮打开拨号盘，最后一步由你确认。", cards, ["再打一次", "发短信给" + name]

        if intent == "send_sms":
            c = slots.get("contact")
            phone = slots.get("phone", "")
            body = slots.get("body", "")
            name = c["name"] if c else phone
            store.log_task(s.id, intent, "device.sms", {"phone": phone, "body": body}, "confirm", "ready", {})
            cards.append({
                "kind": "device_action", "action": "sms", "title": "短信已准备好",
                "contact": c, "phone": phone, "name": name, "body": body,
                "deep_link": f"sms:{phone}?body={quote(body)}",
                "deep_link_ios": f"sms:{phone}&body={quote(body)}",
                "hint": "点击按钮打开短信编辑界面，核对收件人与内容后再发送。",
            })
            return f"已准备好给{name}发送短信：“{body}”。点击按钮打开短信 App，由你最后确认发送。", cards, ["再发一条", "打电话给" + name]

        if intent == "reminder_create":
            t = slots["time"]
            due = datetime.fromisoformat(t["iso"])
            rem = store.create_reminder(slots["title"], due, t["human"], s.id)
            s.context["last_reminder_id"] = rem["id"]
            store.log_task(s.id, intent, "reminder.create", {"title": slots["title"], "due": t["iso"]},
                           "auto", "done", {"reminder_id": rem["id"]})
            cards.append({"kind": "reminder", **rem})
            return f"已保存提醒：{t['human']}，{slots['title']}。可以随时撤销。", cards, ["查看提醒", "取消这个提醒"]

        if intent == "alarm":
            t = slots["time"]
            due = datetime.fromisoformat(t["iso"])
            rem = store.create_reminder(f"{slots.get('label', '闹钟')}", due, t["human"], s.id, repeat_rule="once")
            s.context["last_reminder_id"] = rem["id"]
            store.log_task(s.id, intent, "device.alarm", {"due": t["iso"]}, "auto", "done", {"reminder_id": rem["id"]})
            cards.append({"kind": "alarm", "minutes": 0, **rem})
            return f"已保存闹钟提醒：{t['human']}（{slots.get('label', '闹钟')}）。", cards, ["查看提醒"]

        if intent == "reminder_list":
            items = store.list_reminders()
            store.log_task(s.id, intent, "reminder.list", {}, "auto", "done", {"count": len(items)})
            cards.append({"kind": "reminder_list", "title": "我的提醒", "items": items})
            if not items:
                return "你目前没有生效中的提醒。", cards, ["设个提醒", "明天下午3点提醒我开会"]
            return f"你有 {len(items)} 条提醒：" + "；".join(f"{r['due_text']} {r['title']}" for r in items[:5]), cards, ["取消提醒"]

        if intent == "reminder_cancel":
            keyword = slots.get("target", "")
            if keyword in ("这个", "这条", "这项", "刚才的", "刚刚的"):
                matches = [reminder for reminder in store.list_reminders() if reminder["id"] == s.context.get("last_reminder_id")]
            else:
                matches = store.find_reminders(keyword)
            if not keyword:
                cards.append({"kind": "reminder_list", "title": "要取消哪一条？", "items": store.list_reminders()})
                return "要取消哪一条提醒？可以说完整的提醒内容。", cards, []
            if not matches:
                return f"没有找到和「{keyword}」相关的提醒。", [], ["查看提醒"]
            if len(matches) > 1:
                cards.append({"kind": "reminder_list", "title": "匹配到多条提醒", "items": matches})
                return f"找到 {len(matches)} 条相关提醒，请说得更具体一些。", cards, []
            reminder = matches[0]
            store.cancel_reminder(reminder["id"])
            store.log_task(s.id, intent, "reminder.cancel", {"id": reminder["id"]}, "auto", "done", {})
            return f"已取消提醒：{reminder['due_text']} {reminder['title']}。", [{"kind": "reminder_cancelled", "id": reminder["id"]}], ["查看提醒"]

        if intent == "weather":
            city = slots.get("city", "北京")
            date_iso = slots.get("date_iso", datetime.now(TZ).date().isoformat())
            real = weather_tool.get_weather(city, date_iso)
            if real:
                w = real
            else:
                w = self._weather(city, date_iso)
                w["source"] = "实时天气暂不可用，显示演示数据"
            store.log_task(s.id, intent, "info.weather", {"city": w["city"], "date": w["date"]}, "auto", "done",
                           {"real": bool(real)})
            cards.append(w)
            return (f"{w['city']} · {w['date_label']}：{w['condition']}，{w['temp_low']}~{w['temp_high']}℃，"
                    f"{w['tip']}。（{w['source']}）", cards, ["明天天气", "设置出门提醒"])

        if intent in ("navigate", "ride"):
            dest = slots.get("destination", "")
            mode = slots.get("mode", "driving")
            mode_name = {"walking": "步行", "bicycling": "骑行", "transit": "公交", "driving": "驾车"}.get(mode, "")
            title = "导航已准备好" if intent == "navigate" else "打车目的地已准备好"
            hint = (f"请在地图中核对目的地并选择{mode_name}路线。" if intent == "navigate"
                    else "请在地图中核对目的地；如需打车，由你选择车型和确认支付。")
            cards.append({
                "kind": "device_action", "action": intent, "title": title,
                "name": dest, "destination": dest, "hint": hint,
                **map_tools.handoff(dest, driving=intent == "navigate" and mode == "driving"),
            })
            store.log_task(s.id, intent, f"device.{intent}", {"destination": dest}, "confirm", "ready", {})
            next_task = "打车去" if intent == "navigate" else "导航去"
            return f"{title}：{dest}。点击地图按钮继续。", cards, [next_task + dest]

        if intent == "timer":
            minutes = slots.get("minutes") or 0
            ends = datetime.now(TZ) + timedelta(minutes=minutes)
            store.log_task(s.id, intent, "device.timer", {"minutes": minutes}, "auto", "done", {})
            cards.append({"kind": "timer", "title": f"{minutes} 分钟倒计时", "minutes": minutes,
                          "seconds": minutes * 60, "ends_at": ends.isoformat(timespec="seconds"),
                          "ends_at_text": ends.strftime("%H:%M")})
            return f"已开始 {minutes} 分钟倒计时，到 {ends.strftime('%H:%M')} 结束。", cards, ["取消倒计时"]

        if intent == "calendar":
            date = slots.get("date", datetime.now(TZ).date().isoformat())
            items = [r for r in store.list_reminders() if r["due_at"][:10] == date]
            demo = [{"title": "产品周会", "due_text": f"{date} 10:00", "source": "演示日历"},
                    {"title": "健身", "due_text": f"{date} 19:30", "source": "演示日历"}]
            cards.append({"kind": "schedule", "date": date, "items": items + demo})
            store.log_task(s.id, intent, "calendar.list", {"date": date}, "auto", "done", {})
            return f"{date} 有 {len(items) + len(demo)} 项安排：提醒 {len(items)} 项，演示日程 {len(demo)} 项。", cards, ["设个提醒"]

        if intent == "music":
            q = slots.get("query", "")
            scheme = "orpheus://"
            cards.append({"kind": "device_action", "action": "music", "title": "打开音乐",
                          "query": q, "deep_link": scheme,
                          "hint": "已准备打开音乐应用" + (f"并搜索「{q}」" if q else "播放推荐歌单") + "。"})
            store.log_task(s.id, intent, "device.music", {"query": q}, "auto", "ready", {})
            return f"已准备打开音乐应用" + (f"，搜索「{q}」" if q else "。") + "请在手机上确认播放。", cards, ["换一首"]

        if intent == "open_app":
            app = slots.get("app", "")
            info = lexicon.APPS.get(app, {})
            cards.append({"kind": "app", "app": app, "scheme": info.get("scheme", ""),
                          "package": info.get("package", ""),
                          "title": f"打开{app}",
                          "hint": "点击深链在手机上打开；浏览器中可能无法直接唤起。"})
            store.log_task(s.id, intent, "device.open_app", {"app": app}, "auto", "ready", {})
            return f"已准备打开{app}。", cards, ["打开支付宝", "打开微信"]

        if intent == "note":
            note = store.create_note(slots.get("content", ""))
            store.log_task(s.id, intent, "note.create", {"content": note["content"]}, "auto", "done", {})
            cards.append({"kind": "note", **note})
            return f"已记下：{note['content']}", cards, ["查看备忘"]

        if intent == "translate":
            text = slots.get("text", "")
            target = slots.get("target", "en")
            result = TRANSLATIONS.get((text.strip().lower(), target)) or TRANSLATIONS.get((text.strip(), target))
            source = "内置短语库"
            name = LANG_NAMES.get(target, target)
            if not result and llm.available():
                ai_result = llm.translate(text, name)
                if ai_result:
                    result = ai_result
                    source = "DeepSeek 翻译"
            store.log_task(s.id, intent, "info.translate", {"text": text, "target": target}, "auto", "done",
                           {"hit": bool(result), "source": source})
            if result:
                cards.append({"kind": "translate", "text": text, "target": target,
                              "target_name": name, "result": result, "source": source})
                return f"「{text}」的{name}是：{result}", cards, ["翻译别的"]
            cards.append({"kind": "translate", "text": text, "target": target, "target_name": name,
                          "result": "", "source": "翻译服务暂不可用",
                          "url": f"https://www.bing.com/translator?text={quote(text)}&to={target}"})
            return (f"翻译服务暂时不可用，已准备在线翻译链接。"), cards, []

        if intent == "search":
            q = slots.get("query", "") or self._last_user_text(s)
            url = "https://www.bing.com/search?q=" + quote(q)
            ans = llm.answer(q, (s.context.get("history") or [])[:-1]) if llm.available() else None
            if ans:
                cards.append({"kind": "answer", "title": "悦龄回答", "text": ans["reply"],
                              "model": ans["model"], "source": "模型知识回答（非实时）",
                              "query": q, "url": url})
                store.log_task(s.id, intent, "info.search", {"query": q}, "auto", "done", {"llm": True})
                return ans["reply"], cards, ["换个问题", "明天天气"]
            cards.append({"kind": "search", "query": q, "url": url})
            store.log_task(s.id, intent, "info.search", {"query": q}, "auto", "done", {"llm": False})
            return f"已整理检索词「{q}」，点击可打开搜索结果。我不会编造实时答案。", cards, []

        if intent == "datetime":
            n = datetime.now(TZ)
            week = "一二三四五六日"[n.weekday()]
            cards.append({"kind": "datetime", "date": n.strftime("%Y年%m月%d日"),
                          "weekday": f"星期{week}", "time": n.strftime("%H:%M")})
            return f"现在是 {n.strftime('%Y年%m月%d日')} 星期{week} {n.strftime('%H:%M')}。", cards, ["明天天气"]

        if intent == "device_status":
            item = slots.get("item", "battery")
            device = s.context.get("device") or {}
            if item == "battery" and device.get("battery") is not None:
                return f"当前设备电量约 {device['battery']}%。", [{"kind": "status", "title": "设备状态",
                                                                  "fields": [{"label": "电量", "value": f"{device['battery']}%"}]}], []
            return ("浏览器环境读不到这项设备信息。在手机端 App 中会读取真实电量/网络状态；"
                    "你也可以在系统设置里查看。"), [{"kind": "status", "title": "设备状态",
                                                    "fields": [{"label": "说明", "value": "需要在手机端运行"}]}], []

        if intent == "emergency":
            cards.append(self._emergency_card())
            store.log_task(s.id, intent, "device.emergency", {"reason": slots.get("reason", "")}, "confirm", "ready", {})
            return ("我先帮你把紧急入口准备好。请直接拨打 120 / 110；这个应用不能替代急救服务，"
                    "也无法确认对方是否接听。"), cards, ["拨打 120", "联系家人"]

        return "这个功能还在路上，你可以换个说法。", [], []

    def _emergency_card(self) -> dict[str, Any]:
        contacts = [c for c in store.list_contacts() if c.get("favorite")]
        return {
            "kind": "emergency", "title": "紧急联系电话",
            "warning": "如遇立即危险，请直接拨打 120 或 110；本应用不能替代急救服务。",
            "numbers": [
                {"label": "急救 120", "phone": "120", "deep_link": "tel:120"},
                {"label": "报警 110", "phone": "110", "deep_link": "tel:110"},
                {"label": "火警 119", "phone": "119", "deep_link": "tel:119"},
            ],
            "contacts": [{"name": c["name"], "phone": c["phone"], "deep_link": f"tel:{c['phone']}"} for c in contacts],
        }

    # ------------------------------------------------------------------
    # 复合句
    # ------------------------------------------------------------------
    def _handle_compound(self, s: Session, parts: list[str]) -> dict[str, Any]:
        unders: list[Understanding] = []
        for part in parts:
            unders.append(parse(part, contacts=store.list_contacts(), addresses=store.list_addresses(),
                                default_city=store.get_preferences().get("city", "北京")))
        autos = [u for u in unders if u.intent not in ("unknown",) and not u.missing and u.risk == "auto"]
        confirms = [u for u in unders if u.intent not in ("unknown",) and not u.missing and u.risk == "confirm"]
        clarify = [u for u in unders if u.missing or u.intent == "unknown"]

        replies: list[str] = []
        cards: list[dict] = []
        for u in autos:
            reply, cs, _ = self._execute(s, u)
            replies.append(reply)
            cards.extend(cs)

        if confirms:
            u = confirms[0]
            prev = self._preview(u)
            p = self._pending_from(u, stage="confirm")
            s.pending = p
            if prev:
                cards.append(prev)
            replies.append(self._confirm_prompt(u))
            if len(confirms) > 1:
                replies.append(f"另外还有 {len(confirms) - 1} 个任务，先处理完这个再说。")
            return self._resp(s, " ".join(replies), kind="confirm", cards=cards,
                              understanding=u.to_dict(), pending=public_pending(p),
                              suggestions=["确认", "取消"])

        if clarify:
            u = clarify[0]
            reply = " ".join(replies + [u.question or HELP_TEXT])
            return self._resp(s, reply, kind="clarify", cards=cards, understanding=u.to_dict(),
                              options=u.options)

        if replies:
            return self._resp(s, " ".join(replies), kind="result", cards=cards,
                              understanding=unders[-1].to_dict() if unders else None)
        return self._resp(s, HELP_TEXT, kind="text")

    # ------------------------------------------------------------------
    # 工具与响应
    # ------------------------------------------------------------------
    def _weather(self, city: str, date: str) -> dict[str, Any]:
        seed = int(hashlib.md5(f"{city}{date}".encode()).hexdigest()[:8], 16)
        rng = random.Random(seed)
        now = datetime.now(TZ)
        try:
            d = datetime.fromisoformat(date).date()
            delta = (d - now.date()).days
            label = {0: "今天", 1: "明天", 2: "后天"}.get(delta, f"{d.month}月{d.day}日")
        except ValueError:
            d = now.date()
        month = d.month
        base_low = {1: -6, 2: -3, 3: 3, 4: 10, 5: 16, 6: 21, 7: 24, 8: 23, 9: 18, 10: 11, 11: 3, 12: -3}.get(month, 12)
        cond = rng.choice(["晴", "多云", "多云", "阴", "小雨", "阵雨"])
        low = base_low + rng.randint(-3, 3)
        high = low + rng.randint(5, 10)
        return {
            "kind": "weather", "city": city, "date": date, "date_label": label,
            "condition": cond, "temp_low": low, "temp_high": high,
            "humidity": rng.randint(35, 80), "wind": rng.choice(["微风", "3级", "4级"]),
            "tip": WEATHER_TEXT.get(cond, "注意天气变化"),
            "source": "演示数据，未接入实时气象 API",
        }

    def _resp(self, s: Session, reply: str, kind: str = "text", cards: list[dict] | None = None,
              understanding: dict | None = None, pending: dict | None = None,
              suggestions: list[str] | None = None,
              options: list[dict[str, str]] | None = None) -> dict[str, Any]:
        cards = cards or []
        if reply:
            history = s.context.setdefault("history", [])
            history.append({"role": "assistant", "content": reply[:600]})
            s.context["history"] = history[-10:]
        return {
            "session_id": s.id,
            "reply": reply,
            "speech": reply,
            "kind": kind,
            "cards": cards,
            "card": cards[0] if cards else None,
            "understanding": understanding,
            "pending": pending,
            "suggestions": suggestions or [],
            "options": options or [],
        }


def public_pending(p: dict[str, Any] | None) -> dict[str, Any] | None:
    if not p:
        return None
    return {
        "intent": p.get("intent"),
        "label": lexicon.INTENTS.get(p.get("intent", ""), {}).get("label", ""),
        "stage": p.get("stage"),
        "question": p.get("question", ""),
        "missing": p.get("missing", []),
    }


def split_compound(text: str) -> list[str]:
    pattern = re.compile(
        r"(?:然后|接着|随后|顺便|并且|同时|；|;"
        r"|，\s*(?=(?:提醒|帮我|给|查|设|打|发|点|来|买|导航|打车|记))"
        r"|再(?=帮我|提醒|给我|设|发|打|查|买|导|叫))"
    )
    parts = [p.strip(" ，,。;；") for p in pattern.split(text) if p and p.strip(" ，,。;；")]
    if len(parts) < 2:
        return [text]
    # 只有两个片段都能识别成明确意图时才拆，避免把口语误拆
    known = 0
    for p in parts:
        intent, conf, _ = detect_intent(normalize(p))
        if intent != "unknown":
            known += 1
    return parts if known >= 2 else [text]
