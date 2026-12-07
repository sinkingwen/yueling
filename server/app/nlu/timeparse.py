"""中文时间表达式解析。

覆盖口语里最常见、也是演示中最容易翻车的表达：
今天/明天/后天/大后天、今晚/明早、周X/下周一、3月5号、
下午三点半、晚上7点、19:30、半小时后、二十分钟之后、三天后……

设计原则：宁可标记为"没听懂具体时刻"并追问，也不猜一个时间就执行。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from ..config import TZ

CN_NUM = {"零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4,
          "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
NUM_RE = r"(?:\d{1,2}|[零〇一二两三四五六七八九十]{1,3})"
PERIOD_RE = r"(凌晨|早上|早晨|上午|中午|下午|傍晚|晚上|晚间|夜里)"

PERIOD_DEFAULT = {
    "凌晨": (1, 0), "早上": (7, 30), "早晨": (7, 30), "上午": (9, 0),
    "中午": (12, 0), "下午": (15, 0), "傍晚": (18, 0),
    "晚上": (20, 0), "晚间": (20, 0), "夜里": (22, 0),
}

REL_RE = re.compile(
    r"(?:过\s*)?(?:(?P<half>半)\s*个?\s*小时|(?P<hour>%s)\s*个?\s*(?:半\s*)?(?:小时|钟头)"
    r"|(?P<minute>%s)\s*(?:分钟|分)|一刻钟)\s*(?:(?:之后|以后|后)|(?=叫我|喊我|提醒我|告诉我))" % (NUM_RE, NUM_RE)
)


def cn_number(text: str | None) -> int | None:
    if not text:
        return None
    text = text.strip()
    if text.isdigit():
        return int(text)
    if "十" in text:
        left, _, right = text.partition("十")
        tens = cn_number(left) if left else 1
        ones = cn_number(right) if right else 0
        if tens is None or ones is None:
            return None
        return tens * 10 + ones
    value = 0
    for ch in text:
        if ch not in CN_NUM:
            return None
        value = value * 10 + CN_NUM[ch]
    return value


def _clock_match(text: str) -> re.Match | None:
    """找第一个真正的时刻（必须带 点/时/冒号，避免把数量当成时间）。"""
    pattern = re.compile(
        r"(?:(?P<period>%s)\s*)?(?P<hour>%s)\s*(?:点|时|[:：])\s*"
        r"(?P<minute>半|一刻|三刻|整|\d{1,2}\s*分?|[零〇一二两三四五六七八九十]{1,3}\s*分?)?" % (PERIOD_RE, NUM_RE)
    )
    for m in pattern.finditer(text):
        # "一份" 之类不会走到这里；排除 "3号楼/3号" 已被 点|时|: 限定。
        if m.group("hour"):
            return m
    return None


def _minute_value(raw: str | None) -> int:
    if not raw:
        return 0
    raw = raw.replace("分", "").strip()
    if raw in ("半",):
        return 30
    if raw == "一刻":
        return 15
    if raw == "三刻":
        return 45
    if raw in ("整", ""):
        return 0
    return cn_number(raw) or 0


def _day_offset(text: str, base: datetime) -> tuple[int | None, str, bool]:
    """返回 (相对天数, 命中文本, 是否带晚上的语义)。"""
    for word, offset in (("大后天", 3), ("后天", 2), ("明天", 1), ("明日", 1),
                         ("明早", 1), ("明晚", 1), ("明儿", 1), ("今天", 0),
                         ("今日", 0), ("今晚", 0), ("今早", 0), ("今儿", 0), ("现在", 0)):
        if word in text:
            return offset, word, word in ("今晚", "明晚")
    return None, "", False


def _weekday(text: str, base: datetime) -> tuple[datetime.date | None, str]:
    m = re.search(r"(?P<pre>下下|下|这|本)?(?:周|星期|礼拜)(?P<wd>[一二三四五六日天1-7])", text)
    if not m:
        return None, ""
    idx = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "日": 7, "天": 7,
           "1": 1, "2": 2, "3": 3, "4": 4, "5": 5, "6": 6, "7": 7}[m.group("wd")] - 1
    monday = base.date() - timedelta(days=base.weekday())
    pre = m.group("pre") or ""
    if pre == "下下":
        monday += timedelta(days=14)
    elif pre == "下":
        monday += timedelta(days=7)
    target = monday + timedelta(days=idx)
    if not pre and target < base.date():
        target += timedelta(days=7)
    return target, m.group(0)


def _explicit_date(text: str, base: datetime) -> tuple[datetime.date | None, str]:
    m = re.search(r"(?:(?P<year>\d{4})\s*年\s*)?(?P<month>\d{1,2})\s*月\s*(?P<day>\d{1,2})\s*[日号]", text)
    if m:
        year = int(m.group("year")) if m.group("year") else base.year
        try:
            d = datetime(year, int(m.group("month")), int(m.group("day")), tzinfo=TZ).date()
        except ValueError:
            return None, ""
        if not m.group("year") and d < base.date() - timedelta(days=1):
            try:
                d = d.replace(year=year + 1)
            except ValueError:
                pass
        return d, m.group(0)
    m = re.search(r"(?<![\d月])(?P<day>\d{1,2})\s*[日号](?!楼|线|院|房)", text)
    if m:
        day = int(m.group("day"))
        try:
            d = base.date().replace(day=day)
        except ValueError:
            return None, ""
        if d < base.date() - timedelta(days=1):
            month = base.month + 1
            year = base.year + (1 if month > 12 else 0)
            month = 1 if month > 12 else month
            try:
                d = datetime(year, month, day, tzinfo=TZ).date()
            except ValueError:
                return None, ""
        return d, m.group(0)
    return None, ""


@dataclass
class ParsedTime:
    dt: datetime | None = None
    has_date: bool = False
    has_time: bool = False
    matched: str = ""
    human: str = ""
    precision: str = "none"          # none | period | day | minute
    spans: list[tuple[int, int]] = field(default_factory=list)


def parse_time(text: str, base: datetime | None = None) -> ParsedTime:
    base = base or datetime.now(TZ)
    text = (text or "").strip()
    spans: list[tuple[int, int]] = []
    matched_parts: list[str] = []

    # 1) 相对天数："三天后"、"一周后"
    m = re.search(r"(%s)\s*(天|日|周|星期)\s*(?:之后|以后|后)" % NUM_RE, text)
    if m:
        n = cn_number(m.group(1)) or 0
        dt = base + timedelta(days=n * 7 if m.group(2) in ("周", "星期") else n)
        return ParsedTime(dt, True, True, m.group(0), _human(dt, base), "day", [m.span()])

    # 2) 相对时长："半小时后"、"25分钟之后"、"一个半小时后"
    m = REL_RE.search(text)
    if m:
        if m.group("half"):
            delta = timedelta(minutes=30)
        elif m.group("hour"):
            hours = cn_number(m.group("hour")) or 0
            delta = timedelta(hours=hours + (0.5 if "半" in m.group(0) else 0))
        elif "一刻钟" in m.group(0):
            delta = timedelta(minutes=15)
        else:
            delta = timedelta(minutes=cn_number(m.group("minute")) or 0)
        spans.append(m.span())
        matched_parts.append(m.group(0))
        dt = base + delta
        return ParsedTime(dt, True, True, "".join(matched_parts), _human(dt, base), "minute", spans)

    # 2) 时钟
    clock = _clock_match(text)
    hour = minute = None
    period = ""
    if clock:
        spans.append(clock.span())
        matched_parts.append(clock.group(0))
        period = clock.group("period") or ""
        hour = cn_number(clock.group("hour"))
        minute = _minute_value(clock.group("minute"))
        if hour is None or hour > 24 or minute > 59:
            hour = minute = None

    # 3) 日期
    day_offset, day_word, evening_hint = _day_offset(text, base)
    if day_word:
        spans.append((text.find(day_word), text.find(day_word) + len(day_word)))
        matched_parts.append(day_word)
    wd_date, wd_word = _weekday(text, base)
    if wd_word:
        idx = text.find(wd_word)
        spans.append((idx, idx + len(wd_word)))
        matched_parts.append(wd_word)
    date_date, date_word = _explicit_date(text, base)
    if date_word:
        idx = text.find(date_word)
        spans.append((idx, idx + len(date_word)))
        matched_parts.append(date_word)

    # 只说了"晚上"（没有点数）也认为用户给了时段
    if hour is None and not period:
        pm = re.search(PERIOD_RE, text)
        if pm:
            period = pm.group(1)
            spans.append(pm.span())
            matched_parts.append(pm.group(0))

    if hour is None and not day_word and not wd_word and not date_word and not period:
        return ParsedTime()

    tz = base.tzinfo or TZ
    if wd_date:
        day = datetime(wd_date.year, wd_date.month, wd_date.day, tzinfo=tz)
    elif date_date:
        day = datetime(date_date.year, date_date.month, date_date.day, tzinfo=tz)
    elif day_offset is not None:
        day = (base + timedelta(days=day_offset)).replace(hour=0, minute=0, second=0, microsecond=0)
    else:
        day = base.replace(hour=0, minute=0, second=0, microsecond=0)

    has_time = hour is not None
    if not has_time:
        if period:
            hour, minute = PERIOD_DEFAULT.get(period, (9, 0))
        else:
            hour, minute = 9, 0
    assert hour is not None and minute is not None

    if period in ("下午", "傍晚", "晚上", "晚间", "夜里") and hour < 12:
        hour += 12
    elif period == "中午" and hour < 11:
        hour += 12
    elif period == "凌晨" and hour == 12:
        hour = 0
    elif period in ("早上", "早晨", "上午") and hour == 12:
        hour = 0
    elif not period and evening_hint and hour < 12:
        hour += 12

    dt = day.replace(hour=hour, minute=minute)

    # 没有明确日期时：说"7点"而此刻已过 7 点，顺延到明天（"今晚"除外）
    explicit_day = bool(day_word or wd_word or date_word)
    if not explicit_day and dt <= base:
        dt += timedelta(days=1)
    if wd_word and not clock and dt <= base:
        dt += timedelta(days=7)

    precision = "minute" if has_time else ("period" if period else "day")
    matched = "".join(matched_parts)
    return ParsedTime(dt, explicit_day or bool(wd_word or date_word), has_time, matched,
                      _human(dt, base, has_time), precision, spans)


def _human(dt: datetime, base: datetime, with_time: bool = True) -> str:
    delta = (dt.date() - base.date()).days
    prefix = {0: "今天", 1: "明天", 2: "后天", 3: "大后天"}.get(delta)
    if prefix is None:
        prefix = f"{dt.month}月{dt.day}日"
        if 0 <= delta <= 6:
            prefix += " " + "一二三四五六日"[dt.weekday()]
    if not with_time:
        return prefix
    return f"{prefix} {dt.hour:02d}:{dt.minute:02d}"


TIME_CLEAN_RE = re.compile(
    r"(?:(?:大后天|后天|明天|明日|明早|明晚|明儿|今天|今日|今晚|今早|今儿|现在)\s*)?"
    r"(?:(?:凌晨|早上|早晨|上午|中午|下午|傍晚|晚上|晚间|夜里)\s*)?"
    r"(?:\d{1,2}|[零〇一二两三四五六七八九十]{1,3})\s*(?:点|时|[:：])\s*"
    r"(?:半|一刻|三刻|整|\d{1,2}\s*分?|[零〇一二两三四五六七八九十]{1,3}\s*分?)?"
    r"|(?:大后天|后天|明天|明日|明早|明晚|明儿|今天|今日|今晚|今早|今儿)"
    r"|(?:(?:下下|下|这|本)?(?:周|星期|礼拜)[一二三四五六日天1-7])"
    r"|(?:(?:\d{4}\s*年\s*)?\d{1,2}\s*月\s*\d{1,2}\s*[日号])"
    r"|(?:过\s*)?(?:(?:半|(?:\d{1,2}|[零〇一二两三四五六七八九十]{1,3}))\s*个?\s*"
    r"(?:小时|钟头|分钟|分|刻钟)\s*(?:(?:之后|以后|后)|(?=叫我|喊我|提醒我|告诉我)))"
    r"|(?:凌晨|早上|早晨|上午|中午|下午|傍晚|晚上|晚间|夜里)"
)


def strip_time_expressions(text: str) -> str:
    """删掉句子里的时间成分，用于提取提醒事项标题。"""
    cleaned = TIME_CLEAN_RE.sub(" ", text)
    cleaned = re.sub(r"[，,。.!！?？、；;]+", " ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def parse_duration_minutes(text: str) -> int | None:
    """给"提前/晚到 X 分钟"之类场景预留。"""
    m = re.search(r"(%s)\s*个?\s*(小时|钟头|分钟|分)" % NUM_RE, text)
    if not m:
        return None
    value = cn_number(m.group(1)) or 0
    return value * 60 if m.group(2) in ("小时", "钟头") else value
