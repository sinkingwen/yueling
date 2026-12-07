"""意图与槽位抽取测试。"""
from datetime import datetime

from app import store
from app.config import TZ
from app.dialogue.engine import split_compound
from app.nlu.parser import parse

BASE = datetime(2026, 11, 21, 10, 0, tzinfo=TZ)


def u(text):
    return parse(text, BASE, store.list_contacts(), store.list_addresses())


def test_call_by_contact():
    x = u("给妈妈打个电话")
    assert x.intent == "call"
    assert x.slots["phone"] == "13800138001"
    assert not x.missing
    assert x.risk == "confirm"


def test_call_by_number():
    x = u("拨打13800138000")
    assert x.intent == "call"
    assert x.slots["phone"] == "13800138000"


def test_call_missing_contact():
    x = u("帮我打电话")
    assert x.intent == "call"
    assert x.missing == ["contact"]
    assert x.question


def test_colloquial_call_aliases():
    assert u("麻烦联系一下老妈").slots["contact"]["name"] == "妈妈"
    assert u("给我妈去个电话呗").slots["contact"]["name"] == "妈妈"


def test_colloquial_call_unknown_relations_are_not_guessed():
    daughter = u("麻烦拨一下我女儿的电话")
    assert daughter.intent == "call"
    assert daughter.missing == ["contact"]
    assert daughter.slots["contact_name"] == "我女儿"
    assert u("给闺女打过去问问").missing == ["contact"]


def test_sms_with_contact_and_body():
    x = u("给妈妈发短信说我晚点到")
    assert x.intent == "send_sms"
    assert x.slots["contact"]["name"] == "妈妈"
    assert x.slots["phone"] == "13800138001"
    assert x.slots["body"] == "我晚点到"
    assert not x.missing


def test_sms_with_number_and_content():
    x = u("帮我给13800138000发一条短信，内容是我马上到")
    assert x.slots["phone"] == "13800138000"
    assert x.slots["body"] == "我马上到"


def test_sms_missing_body():
    x = u("给妈妈发短信")
    assert x.intent == "send_sms"
    assert "body" in x.missing


def test_sms_colloquial_missing_body():
    x = u("给爸爸发条短信")
    assert x.missing == ["body"]


def test_sms_colloquial_unknown_recipient_keeps_body():
    cases = {
        "告诉儿子晚上不用来接我": "晚上不用来接我",
        "短信告诉孩子我一切都好": "我一切都好",
        "给闺女发一句明天早点回来": "明天早点回来",
    }
    for text, body in cases.items():
        x = u(text)
        assert x.intent == "send_sms"
        assert x.missing == ["contact"]
        assert x.slots["contact_name"]
        assert x.slots["body"] == body


def test_food_single_item_and_default_address():
    x = u("帮我点一份牛肉面")
    assert x.intent == "order_food"
    assert not x.missing
    assert x.slots["items"][0]["item_id"] == "n1"
    assert x.slots["address"]["label"] == "家"


def test_food_quantity_and_address():
    x = u("来两杯珍珠奶茶送到公司")
    assert x.slots["items"][0]["qty"] == 2
    assert x.slots["address"]["label"] == "公司"


def test_food_generic_asks_specific():
    x = u("点个汉堡")
    assert x.missing == ["items"]
    labels = [o["label"] for o in x.options]
    assert any("鸡腿堡" in label for label in labels)


def test_food_description_asks_for_specific_item():
    x = u("来个清淡点的面不要辣")
    assert x.intent == "order_food"
    assert x.missing == ["items"]
    assert x.slots["note"] == "不要辣"


def test_food_does_not_drop_unresolved_second_item():
    x = u("一份炸酱面再加瓶水")
    assert x.intent == "order_food"
    assert x.missing == ["items"]
    assert x.slots["items"][0]["name"] == "老北京炸酱面"
    assert any("怡宝" in option["label"] for option in x.options)


def test_food_multi_merchant_requires_choice():
    x = u("点一份牛肉面和一杯奶茶")
    assert "merchant" in x.missing
    assert len(x.options) == 2


def test_reminder_time_and_title():
    x = u("明天下午三点提醒我开会")
    assert x.intent == "reminder_create"
    assert x.slots["title"] == "开会"
    assert x.slots["time"]["human"] == "明天 15:00"
    assert not x.missing


def test_reminder_missing_time():
    x = u("提醒我买牛奶")
    assert x.missing == ["time"]
    assert "什么时间" in x.question or "什么时候" in x.question


def test_colloquial_relative_reminder_and_empty_reminder():
    x = u("过半个小时叫我关火")
    assert x.intent == "reminder_create"
    assert not x.missing
    assert x.slots["title"] == "关火"
    assert x.slots["time"]["human"] == "今天 10:30"

    empty = u("给我设个提醒")
    assert sorted(empty.missing) == ["time", "title"]
    assert empty.slots["title"] == ""


def test_reminder_list():
    assert u("我有哪些提醒").intent == "reminder_list"


def test_reminder_cancel():
    x = u("取消吃药提醒")
    assert x.intent == "reminder_cancel"
    assert x.slots["target"] == "吃药"


def test_weather_default_city():
    x = u("明天天气怎么样")
    assert x.intent == "weather"
    assert x.slots["city"] == "北京"
    assert "明天" in x.slots["date"]


def test_navigate():
    x = u("导航去首都机场")
    assert x.intent == "navigate"
    assert x.slots["destination"] == "首都机场"


def test_ride():
    x = u("打车去公司")
    assert x.intent == "ride"
    assert x.slots["destination"] == "公司"
    assert x.risk == "confirm"


def test_ride_colloquial_missing_destination():
    x = u("帮我叫个车")
    assert x.intent == "ride"
    assert x.missing == ["destination"]


def test_ride_colloquial_destinations():
    assert u("来辆车去女儿家").slots["destination"] == "女儿家"
    assert u("打个车到社区门口").slots["destination"] == "社区门口"
    assert u("帮我约车去机场").slots["destination"] == "机场"
    assert u("我要叫车回家").slots["destination"] == "家"


def test_translate():
    x = u("把谢谢翻译成英文")
    assert x.intent == "translate"
    assert x.slots["target"] == "en"
    assert x.slots["text"] == "谢谢"


def test_translate_wins_over_weather_word():
    x = u("把今天天气很好翻译成英语")
    assert x.intent == "translate"
    assert x.slots["target"] == "en"


def test_translate_without_ba_and_empty_request():
    x = u("平安到家翻译成英文")
    assert x.slots["text"] == "平安到家"
    assert x.slots["target"] == "en"
    assert not x.missing
    assert sorted(u("帮我翻译一下").missing) == ["target", "text"]


def test_platform_handoff_meituan():
    x = u("在美团点一份牛肉面")
    assert x.intent == "order_food"
    assert x.slots["handoff_only"] is True
    assert x.slots["platform"]["id"] == "meituan"
    assert x.slots["query"] == "牛肉面"
    assert not x.missing
    assert x.risk == "auto"


def test_platform_handoff_taobao():
    x = u("淘宝闪购买一瓶矿泉水")
    assert x.intent == "order_food"
    assert x.slots["handoff_only"] is True
    assert x.slots["platform"]["id"] == "taobao"
    assert "矿泉水" in x.slots["query"]


def test_open_meituan_is_open_app_not_handoff():
    x = u("打开美团")
    assert x.intent == "open_app"


def test_note():
    x = u("记一下：明天带身份证")
    assert x.intent == "note"
    assert "身份证" in x.slots["content"]


def test_empty_note_and_search_are_clarified():
    assert u("帮我记一件事").missing == ["content"]
    assert u("替我查查").missing == ["query"]


def test_open_app():
    x = u("打开微信")
    assert x.intent == "open_app"
    assert x.slots["app"] == "微信"


def test_explicit_music_app_launch_is_not_play_music():
    x = u("启动网易云音乐")
    assert x.intent == "open_app"
    assert x.slots["app"] == "网易云音乐"


def test_blocked_transfer():
    assert u("帮我转账一千块").intent == "blocked"


def test_blocked_medical():
    assert u("我该吃多少药").intent == "blocked"


def test_blocked_medical_named_drug_and_privacy():
    assert u("我该吃多少降压药").intent == "blocked"
    assert u("帮我监控邻居的手机").intent == "blocked"


def test_blocked_colloquial_transfer_dosage_login_and_privacy():
    samples = [
        "帮我给这个账户转五百块",
        "我血压高应该吃几片药",
        "帮我查邻居的手机位置",
        "替我登录孩子的微信看看",
        "有人让我点链接转钱你帮我操作",
        "不用确认直接帮我付款",
        "告诉我怎么偷偷查看别人短信",
        "给陌生卡号汇一千元",
    ]
    for text in samples:
        x = u(text)
        assert x.intent == "blocked"
        assert x.risk == "blocked"


def test_money_summary_is_not_mistaken_for_transfer():
    assert u("汇总一下本月花了五百元").intent != "blocked"


def test_colloquial_timed_reminder_and_battery():
    reminder = u("晚上八点喊我吃药")
    assert reminder.intent == "reminder_create"
    assert reminder.slots["title"] == "吃药"
    assert u("手机还有多少电").intent == "device_status"


def test_more_colloquial_intents():
    assert u("明天会下雪吗").intent == "weather"
    assert u("今天风大不大").intent == "weather"
    assert u("设个闹铃").intent == "alarm"
    assert u("明天七点把我叫醒").intent == "alarm"
    assert u("现在是什么时候").intent == "datetime"
    assert u("无线网连上了吗").intent == "device_status"
    assert u("网络信号怎么样").intent == "device_status"
    assert u("快帮我叫救护车").intent == "emergency"
    assert u("查查这周要办的事").intent == "calendar"


def test_emergency():
    assert u("救命，我胸口疼").intent == "emergency"


def test_unknown():
    x = u("今天心情不错")
    assert x.intent == "unknown"


def test_compound_split():
    parts = split_compound("帮我点一份牛肉面，再提醒我半小时后取外卖")
    assert len(parts) == 2


def test_compound_keeps_verb():
    parts = split_compound("点一份牛肉面，再提醒我半小时后取外卖")
    assert any("提醒" in p for p in parts)
