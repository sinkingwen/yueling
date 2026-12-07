"""规则型中文意图理解引擎。

与"把整句话丢给大模型"不同，这里把理解过程拆成可解释的步骤：
归一化 → 意图判定 → 槽位抽取 → 联系人/地址解析 → 缺失槽位 → 置信度。
每一步都能在调试面板里看到，低置信度时由对话层追问，而不是猜着执行。

规则引擎永远可用（离线、零成本）；配置 LLM_API_KEY 后，LLM 只在低置信度时兜底。
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from ..config import TZ
from . import lexicon
from .timeparse import ParsedTime, parse_time, strip_time_expressions
from ..tools import food as food_platform
from ..tools import platforms as platform_tools

PHONE_RE = re.compile(r"(?:\+?86[-\s]?)?1[3-9]\d{9}(?!\d)")
LANDLINE_RE = re.compile(r"0\d{2,3}[-\s]?\d{7,8}(?!\d)")

LABELS = {k: v["label"] for k, v in lexicon.INTENTS.items()}


@dataclass
class Understanding:
    intent: str = "unknown"
    confidence: float = 0.3
    slots: dict[str, Any] = field(default_factory=dict)
    missing: list[str] = field(default_factory=list)
    risk: str = "auto"
    reason: str = ""
    question: str = ""
    options: list[dict[str, str]] = field(default_factory=list)
    alternatives: list[dict[str, Any]] = field(default_factory=list)
    trace: list[str] = field(default_factory=list)
    engine: str = "rule"

    @property
    def label(self) -> str:
        return LABELS.get(self.intent, self.intent)

    def to_dict(self) -> dict[str, Any]:
        meta = lexicon.INTENTS.get(self.intent, {})
        return {
            "intent": self.intent,
            "label": self.label,
            "confidence": round(self.confidence, 2),
            "slots": self.slots,
            "missing": self.missing,
            "risk": self.risk,
            "risk_label": lexicon.RISK_LABELS.get(self.risk, self.risk),
            "tool": meta.get("tool", ""),
            "reason": self.reason,
            "question": self.question,
            "options": self.options,
            "alternatives": self.alternatives,
            "trace": self.trace,
            "engine": self.engine,
        }


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text or "")
    text = text.replace("\u3000", " ")
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def extract_phone(text: str) -> str | None:
    m = PHONE_RE.search(text.replace(" ", ""))
    if m:
        digits = re.sub(r"\D", "", m.group(0))
        if digits.startswith("86") and len(digits) == 13:
            digits = digits[2:]
        return digits
    m = LANDLINE_RE.search(text)
    return re.sub(r"[-\s]", "", m.group(0)) if m else None


def _clean_name(name: str) -> str:
    name = name.strip()
    name = re.sub(r"^(?:帮我|请|麻烦|你|给|向|跟|和|联系|找)+", "", name)
    name = re.sub(r"(?:一下|一个|个|吧|呢|啊|呀|嘛|哦|的同学|先生|女士|师傅|老师|的电话|号码)+$", "", name)
    name = name.replace("的", "").strip()
    return name


def match_contact(who: str, contacts: list[dict[str, Any]]) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    who = _clean_name(who or "")
    if not who:
        return None, []
    digits = re.sub(r"\D", "", who)
    if len(digits) >= 7:
        for c in contacts:
            if re.sub(r"\D", "", c["phone"]).endswith(digits[-8:]):
                return c, [c]
    who = who.removeprefix("我的")
    scored: list[tuple[int, dict[str, Any]]] = []
    for c in contacts:
        names = [c["name"], *c.get("alias", [])]
        score = 0
        for n in names:
            if not n:
                continue
            if who == n:
                score = max(score, 100)
            elif who in n or n in who:
                if len(n) >= 2 or len(who) >= 2:
                    score = max(score, 70)
        if c.get("relation") and who == c["relation"]:
            score = max(score, 85)
        if score:
            scored.append((score, c))
    if not scored:
        return None, []
    scored.sort(key=lambda x: -x[0])
    best = scored[0][0]
    top = [c for s, c in scored if s == best]
    return (top[0] if len(top) == 1 else None), top


def match_address(text: str, addresses: list[dict[str, Any]]) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    for a in addresses:
        if a["label"] and a["label"] in text:
            return a, [a]
    hits = []
    for a in addresses:
        tokens = re.findall(r"[\u4e00-\u9fa5]{2,6}", a["detail"])
        if any(t in text for t in tokens if t not in ("北京市", "天津市", "号楼")):
            hits.append(a)
    if len(hits) == 1:
        return hits[0], hits
    return (None, hits) if not hits else (None, hits)


def _suggest_contacts(contacts: list[dict[str, Any]], limit: int = 4) -> list[dict[str, str]]:
    ordered = sorted(contacts, key=lambda c: (not c.get("favorite"), c["name"]))
    return [{"label": f"{c['name']} · {c['relation'] or c['phone']}", "value": c["name"]} for c in ordered[:limit]]


def _suggest_addresses(addresses: list[dict[str, Any]], limit: int = 4) -> list[dict[str, str]]:
    return [{"label": f"{a['label']} · {a['detail'][:16]}", "value": f"送到{a['label']}"} for a in addresses[:limit]]


def _suggest_times(now: datetime) -> list[dict[str, str]]:
    return [
        {"label": "半小时后", "value": "半小时后"},
        {"label": "1 小时后", "value": "1小时后"},
        {"label": "明天 09:00", "value": "明天 09:00"},
        {"label": "明天 15:00", "value": "明天 15:00"},
    ]


def _time_slot(pt: ParsedTime) -> dict[str, Any]:
    assert pt.dt is not None
    return {
        "iso": pt.dt.isoformat(timespec="minutes"),
        "human": pt.human,
        "has_time": pt.has_time,
        "has_date": pt.has_date,
        "precision": pt.precision,
        "matched": pt.matched,
    }


def _first(pattern: str, text: str) -> str:
    m = re.search(pattern, text)
    return m.group(0) if m else ""


def detect_intent(text: str) -> tuple[str, float, str]:
    """返回 (意图, 置信度, 命中依据)。顺序即优先级。"""
    # 1. 紧急情况优先于一切
    if re.search(r"救命|救救我|急救|报警|着火了|胸口疼|心梗|呼吸困难|喘不上气|晕倒|昏倒|"
                 r"摔倒|起不来|大出血|流血不止|自杀|轻生|不想活|救护车|紧急求助|帮我求助", text):
        return "emergency", 0.96, "检测到紧急/求助表达"
    if re.search(r"不舒服|难受|头晕|发烧", text):
        return "emergency", 0.72, "检测到身体不适"

    # 2. 明确的高风险请求
    for pattern, _ in lexicon.BLOCKED_PATTERNS:
        if re.search(pattern, text):
            return "blocked", 0.93, "命中高风险策略"

    # 3. 日期时间问答
    if re.search(r"(现在|目前|请问)?\s*(几点|什么时间|时间是多少|是什么时候)|"
                 r"(?:今天)?(?:是)?几月几号|今天(几号|星期几|周几|什么日子)|"
                 r"(今天|明天)(?:是)?(几号|星期几|周几)|现在(是)?(哪一天|日期)", text):
        return "datetime", 0.94, "日期时间问句"

    # 4. 明确带日期范围的“要办的事”属于日程，不是本地提醒列表
    if re.search(r"(?:这|本|下)?(?:周|星期|礼拜).{0,8}要办的事", text):
        return "calendar", 0.91, "按日期范围查询日程"

    # 5. 查看提醒
    if re.search(r"(我的|查看|看看|有哪|还有|列出|显示|查一下|查查).{0,8}(提醒|待办|任务|要办的事)|"
                 r"提醒(列表|清单)|有哪些.{0,6}(事情|事).{0,4}(记着|要做)", text):
        return "reminder_list", 0.93, "查看提醒"

    # 5. 取消提醒
    if re.search(r"(取消|删掉|删除|撤销|不要|不用).{0,10}(提醒|闹钟|待办)|"
                 r"(提醒|闹钟).{0,4}(取消|删掉|删除)", text):
        return "reminder_cancel", 0.9, "取消提醒"

    # 6. 倒计时 / 闹钟
    if re.search(r"倒计时|计时器|正计时|计时", text):
        return "timer", 0.93, "倒计时"
    if re.search(r"闹钟|闹铃|叫我起床|叫醒我|把我叫醒|喊我起床|叫我起来", text):
        return "alarm", 0.93, "闹钟"

    # 7. 提醒（优先于"取外卖/看天气"这类内容词，避免把提醒当成点餐）
    if re.search(r"提醒我|提醒一下|提示我|记得|别忘了|别忘|待办|加个提醒|设个提醒", text):
        return "reminder_create", 0.92, "提醒关键词"
    if re.search(r"(?:喊我|叫我|告诉我|提示我).{1,20}", text) and parse_time(text).dt is not None:
        return "reminder_create", 0.88, "定时提醒口语表达"
    if re.search(r"提醒", text) and not re.search(r"打电话|发短信|发消息", text):
        return "reminder_create", 0.86, "提醒关键词"

    # 8. 翻译（放在天气之前，避免"翻译今天天气…"被天气抢占）
    if re.search(r"翻译|英语怎么说|英文怎么说|日语怎么说|韩语怎么说|用英语|用日语|什么意思", text):
        return "translate", 0.9, "翻译"

    # 9. 天气
    if re.search(r"天气|气温|温度|下雨|下雪|大风|刮风|风大不大|风大吗|带伞|冷不冷|热不热|空气质量|雾霾|紫外线|风力", text) and not re.search(r"提醒", text):
        return "weather", 0.94, "天气查询"

    # 10. 笔记
    if re.search(r"记一下|记下|记笔记|备忘|帮我记|记录一下|存一下", text):
        return "note", 0.9, "记录备忘"

    # 11. 平台点单/深链（美团、淘宝闪购、饿了么）
    if re.search(r"美团|淘宝闪购|淘宝|闪购|饿了么", text) and re.search(r"点|买|找|搜|下单|外卖|来一|来两|要一", text):
        return "order_food", 0.93, "平台点单/深链"

    # 12. 出行、日程和音乐优先于泛化的“打开应用”表达
    if re.search(r"打车|打个车|叫(?:个|一辆|辆)?车|来辆车|约车|滴滴|出租车|网约车|快车|专车", text):
        return "ride", 0.93, "打车"
    if re.search(r"导航|怎么去|怎么走|路线|带我去|领我去|规划.*路|步行到", text) and not re.search(r"提醒", text):
        return "navigate", 0.91, "导航"
    if re.search(r"日程|安排|会议|日历|行程|几点有空|要办的事", text) and not re.search(r"提醒|闹钟|叫我", text):
        return "calendar", 0.87, "日程查询"
    if re.search(r"听歌|放歌|放一首|放点|来一首|播放|音乐|老歌|京剧|想听|单曲循环", text) \
            and not (re.search(r"打开|启动|进入|进一下", text)
                     and any(alias in text.lower() for alias in lexicon.APP_ALIASES)):
        return "music", 0.9, "音乐"

    # 13. 打开应用（避免抢占导航、日程、音乐和外卖）
    if (re.search(r"打开|启动|进入|进一下", text) or
            re.search(r"(?:我要|我想)(?:看|用)\s*(?:微信|支付宝|淘宝|京东|抖音|地图|美团|饿了么)", text)) \
            and not re.search(r"点一|点个|来一份|来一杯|外卖|下单", text):
        return "open_app", 0.92, "打开应用"

    # 13. 点外卖
    if lexicon.FOOD_HINTS.search(text.replace("饿了么", "")) and not re.search(r"取消|退单", text):
        return "order_food", 0.92, "外卖/点餐意图"

    # 16. 通讯
    if re.search(r"打电话|打个电话|拨电话|拨打|拨一下|呼叫|打给|拨个电话|"
                 r"给.{1,12}(?:打|去)(?:个|一个)?电话|给.{1,12}打过去|"
                 r"联系(?:一下)?[^，,。！!？?\s]{1,12}|找一下家里人", text):
        return "call", 0.93, "拨打电话"
    if re.search(r"发短信|发消息|发信息|发条消息|发一句|短信|"
                 r"告诉.{1,8}(?:说|一声)|告诉(?:妈妈|爸爸|儿子|女儿|孩子|老伴|闺女)", text):
        return "send_sms", 0.91, "发送短信"

    # 17. 设备状态
    if re.search(r"电量|电池|(?:还剩|还有)多少电|充电|wifi|无线网|网络信号|蓝牙|手电筒|静音|音量|内存|存储空间|网络状态", text):
        return "device_status", 0.9, "设备状态"

    # 17. 搜索 / 问答
    if re.search(r"搜索|搜一下|搜搜|查一下|查查|找一下|百度|谷歌|是什么|为什么|怎么办|怎么才能|谁是|多少钱|介绍|推荐|评价", text):
        return "search", 0.78, "搜索/问答"

    # 18. 闲聊
    if re.search(r"^(你好|您好|嗨|哈喽|hello|hi)|谢谢|再见|你是谁|你叫什么|你能做什么|你会什么|"
                 r"能帮我做些什么|教教我|在吗|早上好|晚上好", text.lower()):
        return "greeting", 0.9, "闲聊/问候"

    return "unknown", 0.28, "没有命中明确意图"


def _clean_reminder_title(text: str) -> str:
    s = strip_time_expressions(text)
    for _ in range(3):
        before = s
        s = re.sub(r"^\s*(?:帮我|帮忙|给我|请|麻烦|你|能不能|可以|我想|我要|然后|顺便|另外|再)\s*", "", s)
        s = re.sub(r"^\s*(?:到)?\s*(?:的时候)?\s*(?:告诉我|提示我|提醒我|叫我|喊我)\s*(?:该|要|去)?\s*", "", s)
        s = re.sub(r"^\s*(?:设置|设个|设一个|定个|定一个|添加|新增|创建|加)\s*(?:一个|一条|个)?\s*(?:提醒|闹钟|待办)?\s*", "", s)
        s = re.sub(r"^\s*(?:提醒我|提醒一下|提醒|叫我|喊我|记得|别忘了|别忘|要|去|该)\s*", "", s)
        if s == before:
            break
    s = re.sub(r"(?:提醒我|提醒一下|提醒|一下|吧|呢|呀|哦)$", "", s)
    s = re.sub(r"[，,。！!？?、；;：:]+", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _extract_time(text: str, now: datetime) -> ParsedTime:
    return parse_time(text, now)


def _extract_call(text: str, contacts: list[dict[str, Any]]) -> tuple[dict[str, Any], list[str]]:
    phone = extract_phone(text)
    slots: dict[str, Any] = {"contact": None, "contact_name": "", "phone": phone}
    who = ""
    patterns = [
        r"(?:拨一下|拨打|拨)\s*(?P<who>[^，,。！!？?\s]{1,12}?)\s*的(?:电话|号码)",
        r"给\s*(?P<who>[^，,。！!？?\s]{1,12}?)\s*(?:打|拨打|拨)(?:个|一个)?\s*电话",
        r"给\s*(?P<who>[^，,。！!？?\s]{1,12}?)\s*打过去",
        r"给\s*(?P<who>[^，,。！!？?\s]{1,12}?)\s*去(?:个|一个)?\s*电话",
        r"(?:联系|找)\s*(?:一下)?\s*(?P<who>[^，,。！!？?\s]{1,12})",
        r"(?:打电话|拨电话|拨打|呼叫|打给)\s*(?:给)?\s*(?P<who>[^，,。！!？?\s]{1,12})",
        r"(?P<who>[^，,。！!？?\s]{1,12})\s*的?\s*电话",
    ]
    for p in patterns:
        m = re.search(p, text)
        if m:
            who = _clean_name(m.group("who"))
            break
    if who and re.sub(r"\D", "", who) and len(re.sub(r"\D", "", who)) >= 7:
        slots["phone"] = re.sub(r"\D", "", who)
        who = ""
    if not slots["phone"]:
        m = re.search(r"(?<!\d)(110|119|120|122)(?!\d)", text)
        if m:
            slots["phone"] = m.group(1)
            who = ""
    if who and not phone:
        c, cands = match_contact(who, contacts)
        if c:
            slots["contact"] = c
            slots["phone"] = c["phone"]
        else:
            slots["contact_name"] = who
    elif phone:
        c, _ = match_contact(phone, contacts)
        if c:
            slots["contact"] = c
    missing = [] if slots["phone"] else ["contact"]
    return slots, missing


def _find_recipient_anchor(text: str, contacts: list[dict[str, Any]]) -> tuple[str, int, int] | None:
    """在句子中找联系人/号码，返回 (名称, 起点, 终点)。"""
    phone = extract_phone(text)
    if phone:
        return phone, text.find(phone), text.find(phone) + len(phone)
    best = None
    for c in contacts:
        for name in [c["name"], *c.get("alias", [])]:
            if not name:
                continue
            idx = text.find(name)
            if idx >= 0:
                # 优先取更长的别名，且必须在"给/向/跟/和/发/告诉"附近
                cand = (name, idx, idx + len(name))
                if best is None or len(name) > len(best[0]):
                    best = cand
    return best


def _clean_sms_body(body: str) -> str:
    body = body.strip()
    for _ in range(2):
        body = re.sub(r"^\s*(?:帮我|请)?\s*(?:发|发送)?\s*(?:一[条个]|条|个)?\s*(?:短信|消息|信息)?\s*", "", body)
        body = re.sub(r"^\s*(?:内容(?:是|为)?|说|告诉他|告诉她|告诉|一声|一下)?\s*[:：，,]?\s*", "", body)
    return body.strip(" ，,。；;：:")


def _extract_sms(text: str, contacts: list[dict[str, Any]]) -> tuple[dict[str, Any], list[str]]:
    phone = extract_phone(text)
    slots: dict[str, Any] = {"contact": None, "contact_name": "", "phone": phone, "body": ""}
    who = ""
    body = ""

    # 联系人锚点法：适合"给妈妈发短信说我晚点到""告诉妈妈我晚点到"
    anchor = _find_recipient_anchor(text, contacts)
    if anchor:
        name, start, end = anchor
        # 锚点前必须有"给/向/跟/和/发/告诉"等，且锚点不是正文里的词
        prefix = text[:start]
        if re.search(r"(给|向|跟|和|发|告诉|通知|联系)\s*$", prefix) or re.search(r"(发短信|发消息|发信息|短信|告诉|通知)", prefix):
            who = name
            body = _clean_sms_body(text[end:])
    if not who:
        patterns = [
            r"(?:给|向|跟|和)\s*(?P<who>[^，,。！!？?\s]{1,12}?)\s*(?:发|发送)?(?:一[条个]|个)?\s*(?:短信|消息|信息)\s*(?:说|告诉(?:他|她)?|内容(?:是|为)?|[:：，,])?\s*(?P<body>.+)",
            r"(?:发|发送)(?:一[条个]|个)?\s*(?:短信|消息|信息)\s*(?:给|向)\s*(?P<who>[^，,。！!？?\s]{1,12}?)\s*(?:说|内容(?:是|为)?|[:：，,])?\s*(?P<body>.+)",
            r"(?:告诉|通知)\s*(?P<who>[^，,。！!？?\s]{1,10}?)\s*(?:说|一声)\s*(?P<body>.+)",
            r"(?:短信\s*)?(?:告诉|通知)\s*(?P<who>老伴|爱人|妈妈|爸爸|母亲|父亲|儿子|女儿|闺女|孩子)\s*(?P<body>.+)",
            r"(?:给|向)\s*(?P<who>[^，,。！!？?\s]{1,10}?)\s*发一句\s*(?P<body>.+)",
        ]
        for p in patterns:
            m = re.search(p, text)
            if m:
                who = _clean_name(m.group("who"))
                body = _clean_sms_body(m.group("body"))
                break

    if not who and phone:
        who = phone
    if who:
        if re.sub(r"\D", "", who) and len(re.sub(r"\D", "", who)) >= 7:
            slots["phone"] = re.sub(r"\D", "", who)
        else:
            c, _ = match_contact(who, contacts)
            if c:
                slots["contact"] = c
                slots["phone"] = c["phone"]
            else:
                slots["contact_name"] = who
    if phone:
        c, _ = match_contact(phone, contacts)
        if c:
            slots["contact"] = c
            slots["phone"] = c["phone"] if not slots["phone"] else slots["phone"]
    slots["body"] = body
    missing = []
    if not slots["phone"]:
        missing.append("contact")
    if not body:
        missing.append("body")
    return slots, missing


def _clean_platform_query(text: str) -> str:
    q = re.sub(
        r"(?:在|用|打开|帮我|请|麻烦)?\s*(?:美团外卖|美团|淘宝闪购|淘宝|闪购|饿了么)\s*(?:外卖)?",
        " ", text,
    )
    q = re.sub(r"(?:送到|送去|送|地址(?:是|为)?)\s*[^，,。！!？?\s]{2,30}", " ", q)
    q = re.sub(r"(?:帮我|请|麻烦|点|买|下单|来|要|一份|一个|一杯|一碗|一瓶|一盒|一袋|外卖)", " ", q)
    q = re.sub(r"[，,。！!？?、；;：:]+", " ", q)
    return re.sub(r"\s+", " ", q).strip()


def _extract_food(text: str, addresses: list[dict[str, Any]]) -> tuple[dict[str, Any], list[str], list[dict[str, str]]]:
    # 指定平台时不做沙箱选品，只生成“带搜索词打开平台”的深链交接卡。
    platform = platform_tools.detect(text)
    if platform:
        query = _clean_platform_query(text)
        addr, _ = match_address(text, addresses)
        if not addr:
            addr = next((a for a in addresses if a.get("is_default")), addresses[0] if addresses else None)
        slots: dict[str, Any] = {
            "platform": {"id": platform["id"], "name": platform["name"]},
            "query": query,
            "address": addr,
            "handoff_only": True,
            "note": "",
        }
        missing = [] if query else ["query"]
        return slots, missing, []

    items, others = food_platform.match_dishes(text)
    note = food_platform.detect_note(text)
    # 已识别部分菜品时也不能静默丢掉“再加瓶水”这类泛化商品。
    unresolved_generic = bool(re.search(
        r"矿泉水|(?:再加|加|来|要|买)?\s*(?:一|两|二|三|四|五|六|七|八|九|十|\d+)?\s*瓶水",
        text,
    )) and not any(item.get("item_id") in {"n7", "n8"} for item in items + others)
    slots: dict[str, Any] = {
        "items": items, "merchant": None, "address": None,
        "address_hint": "", "note": note, "alternatives": others,
    }
    options: list[dict[str, str]] = []
    if items:
        mid = items[0].get("merchant_id")
        m = food_platform.merchant_by_id(mid) if mid else None
        if m:
            slots["merchant"] = food_platform.merchant_brief(m)

    # 一次订单只支持一家店：跨店时让用户选，不能悄悄丢掉其中一样
    multi = bool(others)
    if multi:
        all_items = items + others
        slots["items"] = all_items
        slots["_multi_items"] = all_items
        groups: dict[str, list[dict[str, Any]]] = {}
        for it in all_items:
            groups.setdefault(it.get("merchant_name", ""), []).append(it)
        for mname, group in groups.items():
            summary = "、".join(f"{g['name']}×{g['qty']}" for g in group)
            options.append({"label": f"{mname}：{summary}", "value": f"点{mname}的{group[0]['name']}"})

    hint = ""
    m = re.search(r"(?:送到|送去|送|地址(?:是|为)?)\s*([^，,。！!？?\s]{2,30})", text)
    if m:
        hint = m.group(1)
    addr, addr_hits = match_address(text, addresses)
    if not addr and hint:
        addr, addr_hits = match_address(hint, addresses)
    if addr:
        slots["address"] = addr
    else:
        default = next((a for a in addresses if a.get("is_default")), addresses[0] if addresses else None)
        if default:
            slots["address"] = default
            slots["address_hint"] = hint
            slots["address_assumed"] = True
        elif hint:
            slots["address_hint"] = hint

    missing: list[str] = []
    if multi:
        missing.append("merchant")
    if not items or unresolved_generic:
        missing.append("items")
        generic = food_platform.suggest_for(text)
        picks = generic or food_platform.suggest_items()
        options = [{"label": f"{s['label']} · ¥{s['price']:g}（{s.get('merchant', '')}）", "value": s["label"]}
                   for s in picks]
    if not slots["address"]:
        missing.append("address")
        options = options + _suggest_addresses(addresses)
    return slots, missing, options


def _extract_reminder(text: str, now: datetime) -> tuple[dict[str, Any], list[str]]:
    pt = _extract_time(text, now)
    title = _clean_reminder_title(text)
    slots: dict[str, Any] = {"title": title, "time": _time_slot(pt) if pt.dt else None}
    missing = []
    if not pt.dt or not pt.has_time:
        missing.append("time")
    elif pt.dt <= now:
        missing.append("time")
        slots["time_past"] = True
    if not title or title in ("提醒", "一下", "我"):
        missing.append("title")
        slots["title"] = ""
    return slots, missing


def _extract_weather(text: str, now: datetime, default_city: str) -> tuple[dict[str, Any], list[str]]:
    city = next((c for c in lexicon.CITIES if c in text), "")
    if not city:
        city = default_city or ""
    pt = parse_time(text, now)
    date_label = "今天"
    if pt.dt:
        delta = (pt.dt.date() - now.date()).days
        date_label = {0: "今天", 1: "明天", 2: "后天", 3: "大后天"}.get(delta, f"{pt.dt.month}月{pt.dt.day}日")
    slots = {"city": city, "date": date_label, "date_iso": (pt.dt or now).date().isoformat()}
    missing = [] if city else ["city"]
    return slots, missing


def _extract_alarm(text: str, now: datetime) -> tuple[dict[str, Any], list[str]]:
    pt = _extract_time(text, now)
    label = "闹钟"
    if re.search(r"起床|叫醒|喊我", text):
        label = "起床"
    slots = {"time": _time_slot(pt) if pt.dt else None, "label": label}
    missing = [] if (pt.dt and pt.has_time) else ["time"]
    return slots, missing


def _extract_timer(text: str) -> tuple[dict[str, Any], list[str]]:
    m = re.search(r"(\d{1,3}|半|[一二两三四五六七八九十]{1,2})\s*(?:个)?\s*(分钟|分|小时|钟头)", text)
    minutes = None
    if m:
        raw = m.group(1)
        if raw == "半":
            minutes = 30
        else:
            from .timeparse import cn_number
            minutes = cn_number(raw) or 0
            if m.group(2) in ("小时", "钟头"):
                minutes *= 60
    slots = {"minutes": minutes}
    missing = [] if minutes else ["minutes"]
    return slots, missing


def _extract_open_app(text: str) -> tuple[dict[str, Any], list[str]]:
    app = ""
    for alias in sorted(lexicon.APP_ALIASES, key=len, reverse=True):
        if alias in text.lower():
            app = lexicon.APP_ALIASES[alias]
            break
    if not app:
        m = re.search(r"(?:打开|启动|进入)\s*([^，,。！!？?\s]{1,10})", text)
        if m:
            app = m.group(1)
    slots = {"app": app, "info": lexicon.APPS.get(app)}
    missing = [] if app in lexicon.APPS else ["app"]
    return slots, missing


def _extract_note(text: str) -> tuple[dict[str, Any], list[str]]:
    content = re.sub(
        r"^\s*(?:帮我|请|麻烦|你)?\s*(?:记一下|记下|记笔记|备忘|帮我记|记录一下|存一下)\s*[:：，,]?\s*",
        "", text,
    ).strip()
    content = content.strip("。.！!？? ")
    if content in {"一件事", "一点事", "个事", "东西", "内容"}:
        content = ""
    return {"content": content}, ([] if content else ["content"])


def _extract_translate(text: str) -> tuple[dict[str, Any], list[str]]:
    lang_map = {"英文": "en", "英语": "en", "中文": "zh", "汉语": "zh", "日语": "ja", "日文": "ja",
                "韩语": "ko", "韩文": "ko", "法语": "fr", "德语": "de", "西班牙语": "es", "俄语": "ru"}
    target = ""
    body = ""
    m = re.search(r"(?:把\s*)?(.+?)\s*(?:翻译成|翻译为|翻译到)\s*(英语|英文|日语|日文|韩语|韩文|中文|汉语|法语|德语|西班牙语|俄语)\s*$", text)
    if m:
        body, target = m.group(1).strip(" “”\"'"), m.group(2).strip()
    else:
        m = re.search(r"(.+?)\s*(?:用|翻译成)\s*(英语|英文|日语|日文|韩语|中文|汉语|法语|德语|西班牙语|俄语)\s*(?:怎么说|怎么讲|如何说)", text)
        if m:
            body, target = m.group(1).strip(" “”\"'"), m.group(2)
        else:
            m = re.search(r"把\s*(.+?)\s*(?:这句话)?\s*翻译(?:一下)?\s*$", text)
            if m:
                body = m.group(1).strip(" “”“\"'")
            else:
                m = re.search(r"翻译\s*(?:一下)?\s*[:：]\s*(.+)", text)
            if m:
                body = body or m.group(1).strip()
    target_name = target
    code = lang_map.get(target, "")
    slots = {"text": body, "target": code, "target_name": target_name or "英文"}
    missing = []
    if not body:
        missing.append("text")
    if not code:
        missing.append("target")
    return slots, missing


def _extract_search(text: str) -> tuple[dict[str, Any], list[str]]:
    query = re.sub(r"^\s*(?:帮我|请|麻烦|替我)?\s*(?:搜索|搜一下|搜搜|搜|找一下|查一下|查查|查|百度一下|百度|谷歌一下|谷歌)\s*", "", text)
    query = re.sub(r"(?:吧|呢|一下)$", "", query).strip(" ，,。?？")
    return {"query": query}, ([] if query else ["query"])


def _extract_navigate(text: str) -> tuple[dict[str, Any], list[str]]:
    dest = ""
    m = re.search(r"(?:导航到|导航去|导航|带我去|领我去|怎么去|怎么走|去|到)\s*(.+)$", text)
    if m:
        dest = m.group(1)
        dest = re.sub(r"(?:吧|呢|怎么走|怎么去|导航|路线|一下)$", "", dest).strip(" ，,。?？")
    mode = "driving"
    for word, code in (("步行", "walking"), ("走路", "walking"), ("骑车", "bicycling"),
                       ("骑自行车", "bicycling"), ("开车", "driving"), ("自驾", "driving"),
                       ("公交", "transit"), ("地铁", "transit")):
        if word in text:
            mode = code
            break
    slots = {"destination": dest, "mode": mode}
    missing = [] if dest else ["destination"]
    return slots, missing


def _extract_ride(text: str) -> tuple[dict[str, Any], list[str]]:
    dest = ""
    m = re.search(r"(?:打车|打个车|叫(?:个|一辆|辆)?车|来辆车|约车)(?:送我)?\s*(?:去|到|回)\s*(.+)$", text)
    if m:
        dest = re.sub(r"(?:吧|呢|一下)$", "", m.group(1)).strip(" ，,。?？")
    return {"destination": dest, "car_type": "快车"}, ([] if dest else ["destination"])


def _extract_reminder_cancel(text: str) -> tuple[dict[str, Any], list[str]]:
    keyword = strip_time_expressions(text)
    keyword = re.sub(r"帮我|请|把|取消|删掉|删除|撤销|不用|不要|提醒|闹钟|待办|掉|了|吧|呢", " ", keyword)
    keyword = re.sub(r"\s+", "", keyword)
    return {"target": keyword}, []


def question_for(intent: str, slot: str, slots: dict[str, Any], contacts: list[dict[str, Any]],
                 addresses: list[dict[str, Any]], now: datetime) -> tuple[str, list[dict[str, str]]]:
    if intent == "call" and slot == "contact":
        return "要给谁打电话？可以说姓名或手机号。", _suggest_contacts(contacts)
    if intent == "send_sms" and slot == "contact":
        return "短信发给谁？可以说联系人姓名或手机号。", _suggest_contacts(contacts)
    if intent == "send_sms" and slot == "body":
        return "短信内容是什么？", []
    if intent == "order_food" and slot == "items":
        return "想吃什么？我可以在演示商家下单。", []
    if intent == "order_food" and slot == "query":
        platform = (slots.get("platform") or {}).get("name", "平台")
        return f"想在{platform}买/点什么？例如“牛肉面”。", []
    if intent == "order_food" and slot == "merchant":
        return "这两样属于不同商家，一次只能选一家。你想点哪家？", []
    if intent == "order_food" and slot == "address":
        return "送到哪个地址？", _suggest_addresses(addresses)
    if intent in ("reminder_create", "alarm") and slot == "time":
        if slots.get("time_past"):
            return "这个时间已经过去了，换一个时间吧。", _suggest_times(now)
        return "什么时候提醒你？", _suggest_times(now)
    if intent == "reminder_create" and slot == "title":
        return "要提醒你做什么？", []
    if intent == "timer" and slot == "minutes":
        return "计时多久？可以说“10分钟”。", [{"label": "5 分钟", "value": "倒计时5分钟"},
                                              {"label": "10 分钟", "value": "倒计时10分钟"},
                                              {"label": "25 分钟", "value": "倒计时25分钟"}]
    if intent == "weather" and slot == "city":
        return "查哪个城市的天气？", [{"label": c, "value": f"{c}天气"} for c in ("北京", "上海", "天津", "深圳")]
    if intent == "navigate" and slot == "destination":
        return "要去哪里？", [{"label": "公司", "value": "导航去公司"}, {"label": "家", "value": "导航回家"}]
    if intent == "ride" and slot == "destination":
        return "打车去哪里？", [{"label": "公司", "value": "打车去公司"}, {"label": "首都机场", "value": "打车去首都机场"}]
    if intent == "note" and slot == "content":
        return "要记什么？", []
    if intent == "translate" and slot == "text":
        return "要翻译哪句话？", []
    if intent == "translate" and slot == "target":
        return "翻译成什么语言？", [{"label": "英语", "value": "翻译成英语"}, {"label": "日语", "value": "翻译成日语"}]
    if intent == "open_app" and slot == "app":
        return "要打开哪个应用？", [{"label": a, "value": f"打开{a}"} for a in ("微信", "支付宝", "高德地图", "美团")]
    if intent == "search" and slot == "query":
        return "想搜什么？", []
    return "还缺一点信息，可以补充一下吗？", []


def parse(text: str, now: datetime | None = None, contacts: list[dict[str, Any]] | None = None,
          addresses: list[dict[str, Any]] | None = None, default_city: str = "北京") -> Understanding:
    now = now or datetime.now(TZ)
    contacts = contacts or []
    addresses = addresses or []
    raw = text
    text = normalize(text)
    intent, conf, reason = detect_intent(text)
    u = Understanding(intent=intent, confidence=conf, reason=reason)
    meta = lexicon.INTENTS.get(intent, {})
    u.risk = meta.get("risk", "auto")
    u.trace = [f"归一化：“{text}”", f"意图命中：{u.label}（{reason}）"]

    missing: list[str] = []
    options: list[dict[str, str]] = []

    if intent == "emergency":
        u.slots = {"reason": text, "emergency_contacts": [c for c in contacts if c.get("favorite")]}
        u.confidence = conf
        u.risk = "confirm"
        u.question = "需要我打开拨号盘吗？紧急情况请直接拨打 120 或 110。"
        u.options = [{"label": "拨打 120", "value": "拨打120"}, {"label": "拨打 110", "value": "拨打110"},
                     {"label": "联系家人", "value": "给妈妈打电话"}]
    elif intent == "blocked":
        u.slots = {"reason": text}
        u.risk = "blocked"
        u.question = ""
    elif intent == "call":
        u.slots, missing = _extract_call(text, contacts)
    elif intent == "send_sms":
        u.slots, missing = _extract_sms(text, contacts)
    elif intent == "order_food":
        u.slots, missing, options = _extract_food(text, addresses)
        if u.slots.get("handoff_only"):
            # 仅打开平台，不代下单，也不需要确认；真正的支付在平台内完成
            u.risk = "auto"
    elif intent in ("reminder_create", "alarm"):
        if intent == "alarm":
            u.slots, missing = _extract_alarm(text, now)
        else:
            u.slots, missing = _extract_reminder(text, now)
    elif intent == "reminder_cancel":
        u.slots, missing = _extract_reminder_cancel(text)
    elif intent == "reminder_list":
        u.slots = {}
    elif intent == "weather":
        u.slots, missing = _extract_weather(text, now, default_city)
    elif intent == "navigate":
        u.slots, missing = _extract_navigate(text)
    elif intent == "ride":
        u.slots, missing = _extract_ride(text)
    elif intent == "timer":
        u.slots, missing = _extract_timer(text)
    elif intent == "calendar":
        pt = parse_time(text, now)
        u.slots = {"date": (pt.dt or now).date().isoformat(), "date_label": pt.human if pt.dt else "今天"}
    elif intent == "music":
        q = re.sub(r"^\s*(?:帮我|请|我想|我要)?\s*(?:播放|放一首|放个|放|听一首|听|来一首|来首)\s*", "", text)
        q = re.sub(r"(?:的歌|歌曲|音乐|吧|呢)$", "", q).strip()
        u.slots = {"query": q}
    elif intent == "open_app":
        u.slots, missing = _extract_open_app(text)
    elif intent == "note":
        u.slots, missing = _extract_note(text)
    elif intent == "translate":
        u.slots, missing = _extract_translate(text)
    elif intent == "search":
        u.slots, missing = _extract_search(text)
    elif intent == "device_status":
        item = "battery"
        for word, code in (("wifi", "wifi"), ("网络", "network"), ("蓝牙", "bluetooth"),
                           ("手电筒", "flashlight"), ("音量", "volume"), ("内存", "storage"),
                           ("存储", "storage"), ("电量", "battery"), ("电池", "battery")):
            if word in text.lower():
                item = code
                break
        u.slots = {"item": item}
    elif intent == "datetime":
        u.slots = {}
    elif intent == "greeting":
        u.slots = {}
    else:
        u.slots = {}
        u.question = "我可以帮你点外卖、打电话、发短信、设提醒、查天气、打车、导航、记笔记。你想做什么？"
        u.options = [
            {"label": "点一份牛肉面", "value": "帮我点一份牛肉面"},
            {"label": "给妈妈打电话", "value": "给妈妈打电话"},
            {"label": "明天下午3点提醒我开会", "value": "明天下午3点提醒我开会"},
            {"label": "明天天气", "value": "明天天气怎么样"},
        ]

    if intent not in ("unknown", "greeting", "blocked", "datetime"):
        u.missing = missing
        if missing:
            slot = missing[0]
            q, opts = question_for(intent, slot, u.slots, contacts, addresses, now)
            u.question = q
            u.options = opts or options
            u.confidence = max(0.32, conf - 0.07 * len(missing))
        else:
            u.question = ""
            u.options = []
            if intent == "order_food" and u.slots.get("items"):
                merchant = u.slots.get("merchant") or {}
                u.confidence = min(0.97, conf + 0.03)
                u.reason += f"；已选商家 {merchant.get('name', '')}"
    else:
        u.missing = []
        if intent == "unknown":
            u.confidence = 0.28

    u.trace.append("槽位：" + ("、".join(f"{k}={_short(v)}" for k, v in u.slots.items() if v not in (None, "", [], {})) or "无"))
    if u.missing:
        u.trace.append("缺失槽位：" + "、".join(u.missing) + " → 先追问，不执行")
    else:
        u.trace.append(f"风险级别：{lexicon.RISK_LABELS.get(u.risk, u.risk)}")
    return u


def _short(value: Any) -> str:
    if isinstance(value, dict):
        for key in ("name", "label", "human", "title", "query", "destination", "body", "content", "city"):
            if value.get(key):
                return str(value[key])
        return "{…}"
    if isinstance(value, list):
        names = [str(i.get("name") or i.get("item_id") or i) for i in value if isinstance(i, dict)]
        return "、".join(names[:3]) or f"{len(value)} 项"
    return str(value)[:40]
