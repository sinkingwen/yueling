"""外卖沙箱平台：商家、菜单、选品、算价、下单。

真实外卖平台需要商户授权与开放平台资质，本项目不伪造支付能力：
这里实现一个结构完整的沙箱平台，下单、配送状态、订单详情都是真的，
但商户、价格、骑手均为演示数据，支付明确标注为"模拟支付"。
接入真实平台时只需替换 `search_merchants` / `place_order` 两个适配函数。
"""
from __future__ import annotations

import re
from typing import Any

from ..nlu.timeparse import cn_number

MERCHANTS: list[dict[str, Any]] = [
    {
        "id": "m_jiangnan", "name": "江南面馆", "category": "面食",
        "rating": 4.8, "monthly_sales": 3200, "distance_km": 1.1,
        "delivery_min": 28, "delivery_fee": 3.0, "packaging_fee": 1.5,
        "notice": "现点现做，汤面分装", "tags": ["面食", "汤面", "江浙"],
        "menu": [
            {"id": "n1", "name": "招牌牛肉面", "price": 26.0, "aliases": ["牛肉面", "牛面"], "desc": "大块牛腱，慢炖六小时", "spicy": False},
            {"id": "n2", "name": "番茄鸡蛋面", "price": 18.0, "aliases": ["番茄鸡蛋面", "西红柿鸡蛋面"], "desc": "酸甜开胃", "spicy": False},
            {"id": "n3", "name": "鲜肉小馄饨", "price": 15.0, "aliases": ["馄饨", "小馄饨"], "desc": "手工现包", "spicy": False},
            {"id": "n4", "name": "卤蛋", "price": 3.0, "aliases": ["卤蛋", "鸡蛋"], "desc": "入味", "spicy": False},
            {"id": "n5", "name": "凉拌黄瓜", "price": 8.0, "aliases": ["凉拌黄瓜", "拍黄瓜"], "desc": "清爽解腻", "spicy": False},
            {"id": "n6", "name": "老北京炸酱面", "price": 20.0, "aliases": ["炸酱面", "老北京炸酱面"], "desc": "酱香浓郁，配时蔬菜码", "spicy": False},
            {"id": "n7", "name": "怡宝纯净水", "price": 3.0, "aliases": ["怡宝", "怡宝纯净水"], "desc": "555 毫升", "spicy": False},
            {"id": "n8", "name": "农夫山泉饮用水", "price": 3.0, "aliases": ["农夫山泉", "农夫山泉饮用水"], "desc": "550 毫升", "spicy": False},
        ],
    },
    {
        "id": "m_chuan", "name": "川味小馆", "category": "川菜",
        "rating": 4.7, "monthly_sales": 2800, "distance_km": 1.6,
        "delivery_min": 32, "delivery_fee": 3.5, "packaging_fee": 2.0,
        "notice": "默认中辣，可在备注调整", "tags": ["川菜", "下饭", "辣"],
        "menu": [
            {"id": "c1", "name": "麻婆豆腐", "price": 22.0, "aliases": ["麻婆豆腐"], "desc": "麻辣鲜香", "spicy": True},
            {"id": "c2", "name": "水煮牛肉", "price": 48.0, "aliases": ["水煮牛肉"], "desc": "嫩牛肉配豆芽", "spicy": True},
            {"id": "c3", "name": "宫保鸡丁", "price": 32.0, "aliases": ["宫保鸡丁", "宫爆鸡丁"], "desc": "酸甜微辣", "spicy": True},
            {"id": "c4", "name": "米饭", "price": 2.0, "aliases": ["米饭", "白饭"], "desc": "东北长粒香", "spicy": False},
        ],
    },
    {
        "id": "m_burger", "name": "麦香汉堡", "category": "汉堡炸鸡",
        "rating": 4.6, "monthly_sales": 4100, "distance_km": 0.9,
        "delivery_min": 25, "delivery_fee": 2.5, "packaging_fee": 1.5,
        "notice": "高峰期可能延迟 5 分钟", "tags": ["汉堡", "炸鸡", "快餐"],
        "menu": [
            {"id": "b1", "name": "香辣鸡腿堡", "price": 19.0, "aliases": ["香辣鸡腿堡", "鸡腿堡"], "desc": "整块鸡腿肉", "spicy": True},
            {"id": "b2", "name": "双层牛肉堡", "price": 26.0, "aliases": ["双层牛肉堡", "牛肉堡"], "desc": "双倍牛肉", "spicy": False},
            {"id": "b3", "name": "黄金薯条", "price": 12.0, "aliases": ["薯条"], "desc": "中份", "spicy": False},
            {"id": "b4", "name": "冰可乐", "price": 7.0, "aliases": ["可乐", "冰可乐"], "desc": "中杯", "spicy": False},
            {"id": "b5", "name": "炸鸡腿", "price": 15.0, "aliases": ["炸鸡", "炸鸡腿"], "desc": "现炸两只", "spicy": False},
        ],
    },
    {
        "id": "m_tea", "name": "茶山令", "category": "奶茶饮品",
        "rating": 4.9, "monthly_sales": 5600, "distance_km": 0.6,
        "delivery_min": 20, "delivery_fee": 2.0, "packaging_fee": 1.0,
        "notice": "默认五分糖、少冰", "tags": ["奶茶", "咖啡", "饮品"],
        "menu": [
            {"id": "t1", "name": "珍珠奶茶", "price": 16.0, "aliases": ["珍珠奶茶", "奶茶"], "desc": "手煮黑糖珍珠", "spicy": False},
            {"id": "t2", "name": "生椰拿铁", "price": 22.0, "aliases": ["生椰拿铁", "拿铁", "咖啡"], "desc": "椰乳与浓缩咖啡", "spicy": False},
            {"id": "t3", "name": "鸭屎香柠檬茶", "price": 14.0, "aliases": ["柠檬茶"], "desc": "清爽少糖", "spicy": False},
            {"id": "t4", "name": "无糖茉莉花茶", "price": 10.0, "aliases": ["茉莉花茶", "花茶"], "desc": "0 糖", "spicy": False},
        ],
    },
    {
        "id": "m_salad", "name": "轻食日记", "category": "沙拉轻食",
        "rating": 4.5, "monthly_sales": 1500, "distance_km": 2.2,
        "delivery_min": 35, "delivery_fee": 4.0, "packaging_fee": 2.0,
        "notice": "酱料单独包装", "tags": ["沙拉", "轻食", "健身"],
        "menu": [
            {"id": "s1", "name": "鸡胸沙拉", "price": 32.0, "aliases": ["鸡胸沙拉", "沙拉"], "desc": "高蛋白低脂", "spicy": False},
            {"id": "s2", "name": "牛油果虾仁沙拉", "price": 38.0, "aliases": ["牛油果沙拉", "牛油果虾仁沙拉"], "desc": "牛油果半颗", "spicy": False},
            {"id": "s3", "name": "无糖酸奶", "price": 12.0, "aliases": ["酸奶"], "desc": "原味", "spicy": False},
        ],
    },
    {
        "id": "m_dumpling", "name": "北方饺子馆", "category": "饺子",
        "rating": 4.7, "monthly_sales": 2100, "distance_km": 1.4,
        "delivery_min": 30, "delivery_fee": 3.0, "packaging_fee": 1.5,
        "notice": "醋和蒜泥默认附赠", "tags": ["饺子", "北方菜"],
        "menu": [
            {"id": "d1", "name": "猪肉白菜饺子", "price": 22.0, "aliases": ["猪肉白菜饺子", "饺子"], "desc": "20 只", "spicy": False},
            {"id": "d2", "name": "韭菜鸡蛋饺子", "price": 20.0, "aliases": ["韭菜鸡蛋饺子"], "desc": "20 只", "spicy": False},
            {"id": "d3", "name": "小米粥", "price": 6.0, "aliases": ["小米粥", "粥"], "desc": "养胃", "spicy": False},
        ],
    },
    {
        "id": "m_home", "name": "家常菜馆", "category": "家常菜",
        "rating": 4.4, "monthly_sales": 900, "distance_km": 2.8,
        "delivery_min": 38, "delivery_fee": 4.0, "packaging_fee": 2.0,
        "notice": "少油少盐可备注", "tags": ["家常菜", "炒菜"],
        "menu": [
            {"id": "h1", "name": "番茄炒蛋", "price": 20.0, "aliases": ["番茄炒蛋", "西红柿炒蛋"], "desc": "家常口味", "spicy": False},
            {"id": "h2", "name": "青椒肉丝", "price": 24.0, "aliases": ["青椒肉丝"], "desc": "微辣", "spicy": True},
            {"id": "h3", "name": "紫菜蛋花汤", "price": 10.0, "aliases": ["紫菜蛋花汤", "蛋花汤"], "desc": "清淡", "spicy": False},
        ],
    },
]

GENERIC_FOOD = {
    "面": ["n1", "n2"], "面条": ["n1", "n2"], "饭": ["c4", "h1"],
    "汉堡": ["b1", "b2"], "炸鸡": ["b5"], "奶茶": ["t1"], "咖啡": ["t2"],
    "沙拉": ["s1", "s2"], "饺子": ["d1", "d2"], "粥": ["d3"],
    "矿泉水": ["n7", "n8"], "瓶水": ["n7", "n8"], "饮料": ["b4", "t1", "t3"],
    "早餐": ["d3", "n3"], "夜宵": ["b5", "c1"],
}
QTY_UNITS = r"(份|碗|杯|个|盒|只|根|串|张|瓶|罐)"
QTY_TOKEN = r"(\d{1,2}|[一二两三四五六七八九十]{1,2}|半)"
STOP_WORDS = {
    "外卖", "点餐", "帮我", "一份", "一碗", "一杯", "一个", "来一", "来个", "想吃",
    "我要", "送到", "谢谢", "一下", "今天", "明天", "中午", "晚上", "早上", "现在",
}


def all_items() -> dict[str, dict[str, Any]]:
    out = {}
    for m in MERCHANTS:
        for item in m["menu"]:
            out[item["id"]] = {**item, "merchant_id": m["id"], "merchant_name": m["name"]}
    return out


ITEMS = all_items()


def merchant_by_id(mid: str) -> dict[str, Any] | None:
    return next((m for m in MERCHANTS if m["id"] == mid), None)


def item_by_id(iid: str) -> dict[str, Any] | None:
    return ITEMS.get(iid)


def merchant_brief(m: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": m["id"], "name": m["name"], "rating": m["rating"],
        "monthly_sales": m["monthly_sales"], "distance_km": m["distance_km"],
        "delivery_min": m["delivery_min"], "tags": m["tags"], "notice": m["notice"],
        "delivery_fee": m["delivery_fee"], "packaging_fee": m["packaging_fee"],
    }


def _quantity_before(text: str, start: int) -> float:
    window = text[max(0, start - 10):start]
    m = re.search(QTY_TOKEN + r"\s*" + QTY_UNITS + r"?\s*$", window)
    if not m:
        return 1
    raw = m.group(1)
    qty = 0.5 if raw == "半" else (cn_number(raw) or 1)
    return qty if qty and qty > 0 else 1


def match_dishes(text: str, merchant_hint: str = "") -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """返回 (选中的餐品, 其他候选)。

    同一道菜可能出现在多家店：默认选评分×销量最高的一家，并把其他候选返回，
    让对话层可以主动说明"也可以换成另一家"。
    """
    hint_merchants = [m for m in MERCHANTS if m["name"] in text or m["category"] in text]
    if merchant_hint:
        hint_merchants = [m for m in MERCHANTS if merchant_hint in m["name"] or m["name"] in merchant_hint] or hint_merchants
    pool = hint_merchants or MERCHANTS

    # 收集所有别名匹配，长别名优先，避免"牛肉面"抢占"招牌牛肉面"
    entries: list[tuple[str, dict, dict, int]] = []
    for m in MERCHANTS:
        if m not in pool:
            continue
        for item in m["menu"]:
            for alias in [item["name"], *item["aliases"]]:
                if alias and alias in text:
                    entries.append((alias, m, item, text.find(alias)))
    entries.sort(key=lambda e: (-len(e[0]), e[3]))

    selected: list[dict[str, Any]] = []
    used_spans: list[tuple[int, int]] = []
    seen_items: set[str] = set()
    for alias, m, item, idx in entries:
        span = (idx, idx + len(alias))
        if any(not (span[1] <= s or span[0] >= e) for s, e in used_spans):
            continue
        if item["id"] in seen_items:
            continue
        seen_items.add(item["id"])
        used_spans.append(span)
        selected.append({
            "item_id": item["id"], "name": item["name"], "price": item["price"],
            "qty": _quantity_before(text, idx), "merchant_id": m["id"],
            "merchant_name": m["name"], "rating": m["rating"],
        })

    if not selected:
        # 泛化词不直接替用户选品，交给对话层出选项
        return [], []

    # 按商家归组：一次订单只支持一家店，选综合分最高的店
    if selected:
        best_mid = max(
            {s["merchant_id"] for s in selected},
            key=lambda mid: (merchant_by_id(mid)["rating"] * 1000 + merchant_by_id(mid)["monthly_sales"]),
        )
        chosen = [s for s in selected if s["merchant_id"] == best_mid]
        others = [s for s in selected if s["merchant_id"] != best_mid]
        for s in chosen:
            if float(s["qty"]).is_integer():
                s["qty"] = int(s["qty"])
            s["subtotal"] = round(s["price"] * s["qty"], 2)
        for s in others:
            if float(s["qty"]).is_integer():
                s["qty"] = int(s["qty"])
            s["subtotal"] = round(s["price"] * s["qty"], 2)
        return chosen, others
    return [], []


def suggest_for(text: str) -> list[dict[str, Any]]:
    """泛化词（面/汉堡/奶茶）对应的候选，只用于出选项，不直接下单。"""
    # 长词优先，避免“炸酱面再加瓶水”先被泛化的“面”截走候选。
    for word in sorted(GENERIC_FOOD, key=len, reverse=True):
        if word in text:
            ids = GENERIC_FOOD[word]
            out = []
            for iid in ids[:4]:
                it = ITEMS[iid]
                out.append({"label": it["name"], "value": it["name"],
                            "price": it["price"], "merchant": it["merchant_name"]})
            return out
    return []


def suggest_items(limit: int = 4) -> list[dict[str, Any]]:
    picks = [("n1", "招牌牛肉面"), ("t1", "珍珠奶茶"), ("b1", "香辣鸡腿堡"), ("d1", "猪肉白菜饺子"), ("s1", "鸡胸沙拉")]
    out = []
    for iid, label in picks[:limit]:
        it = ITEMS[iid]
        out.append({"label": label, "value": it["name"], "price": it["price"], "merchant": it["merchant_name"]})
    return out


def detect_note(text: str) -> str:
    notes = [w for w in ["不辣", "不要辣", "微辣", "中辣", "重辣", "特辣", "加辣",
                         "不要香菜", "多放香菜", "不要葱", "少油", "少盐", "多放醋",
                         "少冰", "去冰", "常温", "热饮", "大份", "小份", "不要餐具"] if w in text]
    # "不辣" 与 "不要辣" 去重
    if "不要辣" in notes and "不辣" in notes:
        notes.remove("不辣")
    # 数量会误伤 "大份/小份"，只保留明确口味
    return "、".join(dict.fromkeys(notes))


def price_order(merchant: dict[str, Any], items: list[dict[str, Any]]) -> dict[str, Any]:
    items_total = round(sum(i["price"] * i["qty"] for i in items), 2)
    delivery = merchant["delivery_fee"]
    packaging = merchant["packaging_fee"]
    discount = 3.0 if items_total >= 40 else 0.0
    total = round(items_total + delivery + packaging - discount, 2)
    return {
        "items_total": items_total,
        "delivery_fee": delivery,
        "packaging_fee": packaging,
        "discount": discount,
        "total": total,
        "currency": "CNY",
        "items": [
            {"name": i["name"], "qty": i["qty"], "price": i["price"], "subtotal": round(i["price"] * i["qty"], 2)}
            for i in items
        ],
    }


def build_selection(items: list[dict[str, Any]]) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    """把 parser 抽到的餐品（含 merchant_id）转换成订单项与商家。"""
    if not items:
        return None, []
    mid = items[0].get("merchant_id")
    merchant = merchant_by_id(mid) if mid else None
    if merchant is None:
        # 通过 item_id 反查
        first = item_by_id(items[0].get("item_id", ""))
        merchant = merchant_by_id(first["merchant_id"]) if first else None
    if merchant is None:
        return None, []
    normalized = []
    for it in items:
        base = item_by_id(it.get("item_id", ""))
        if not base or base["merchant_id"] != merchant["id"]:
            continue
        qty = float(it.get("qty", 1))
        normalized.append({
            "item_id": base["id"], "name": base["name"], "price": base["price"],
            "qty": qty, "subtotal": round(base["price"] * qty, 2),
        })
    return merchant, normalized


def order_preview(merchant: dict[str, Any], items: list[dict[str, Any]], address: dict[str, Any], note: str) -> dict[str, Any]:
    items = [dict(i) for i in items]
    for i in items:
        i["subtotal"] = round(i["price"] * i["qty"], 2)
    pricing = price_order(merchant, items)
    return {
        "merchant": merchant_brief(merchant),
        "items": items,
        "pricing": pricing,
        "address": address,
        "note": note,
        "eta_minutes": merchant["delivery_min"],
        "payment": "模拟支付（不扣款）",
        "platform": "悦龄沙箱外卖",
    }
