"""意图与实体词表。集中维护，避免规则散落在各处。"""
from __future__ import annotations

import re

# 每个意图声明：中文名、示例、关键槽位、风险级别、执行工具。
# risk: auto=可直接执行 / confirm=必须用户确认 / blocked=拒绝或转人工
INTENTS: dict[str, dict] = {
    "call": {
        "label": "打电话", "tool": "device.call", "risk": "confirm",
        "desc": "拨打指定联系人或号码，执行前复述对象并等待确认。",
        "examples": ["给妈妈打电话", "拨打 13800138000"],
        "slots": ["contact", "phone"],
    },
    "send_sms": {
        "label": "发短信", "tool": "device.sms", "risk": "confirm",
        "desc": "向联系人或号码发送短信，需确认收件人和正文。",
        "examples": ["给妈妈发短信说我晚点到", "发短信给王小明说明天开会"],
        "slots": ["contact", "phone", "body"],
    },
    "order_food": {
        "label": "点外卖", "tool": "food.order", "risk": "confirm",
        "desc": "在沙箱外卖平台完成选店、选品、算价、下单，支付为模拟。",
        "examples": ["帮我点一份牛肉面", "来两杯珍珠奶茶送到公司"],
        "slots": ["items", "address", "note"],
    },
    "reminder_create": {
        "label": "设置提醒", "tool": "reminder.create", "risk": "auto",
        "desc": "创建本地提醒，可直接执行并支持撤销。",
        "examples": ["明天下午三点提醒我开会", "半小时后提醒我取快递"],
        "slots": ["title", "time"],
    },
    "reminder_list": {
        "label": "查看提醒", "tool": "reminder.list", "risk": "auto",
        "desc": "列出当前有效提醒。",
        "examples": ["我有哪些提醒", "看看我的待办"],
        "slots": [],
    },
    "reminder_cancel": {
        "label": "取消提醒", "tool": "reminder.cancel", "risk": "auto",
        "desc": "按关键词或时间取消提醒。",
        "examples": ["取消吃药提醒", "把明天的提醒删掉"],
        "slots": ["target"],
    },
    "weather": {
        "label": "查天气", "tool": "info.weather", "risk": "auto",
        "desc": "查询城市天气，演示环境返回带来源标记的模拟数据。",
        "examples": ["明天天气怎么样", "北京今天会下雨吗"],
        "slots": ["city", "date"],
    },
    "navigate": {
        "label": "导航", "tool": "device.navigate", "risk": "confirm",
        "desc": "生成导航深链，由用户选择地图应用。",
        "examples": ["导航去首都机场", "怎么去天安门"],
        "slots": ["destination", "mode"],
    },
    "ride": {
        "label": "打车", "tool": "device.ride", "risk": "confirm",
        "desc": "生成打车深链并复述目的地，不在应用内代扣款。",
        "examples": ["打车去首都机场", "叫个车到公司"],
        "slots": ["destination"],
    },
    "alarm": {
        "label": "设闹钟", "tool": "device.alarm", "risk": "auto",
        "desc": "创建系统闹钟或应用内提醒。",
        "examples": ["明天早上七点叫我起床", "设个闹钟"],
        "slots": ["time", "label"],
    },
    "timer": {
        "label": "倒计时", "tool": "device.timer", "risk": "auto",
        "desc": "创建倒计时。",
        "examples": ["倒计时十分钟", "定个25分钟计时器"],
        "slots": ["minutes"],
    },
    "calendar": {
        "label": "查日程", "tool": "calendar.list", "risk": "auto",
        "desc": "查看今天的日程安排。",
        "examples": ["我今天有什么安排", "查看日程"],
        "slots": ["date"],
    },
    "music": {
        "label": "放音乐", "tool": "device.music", "risk": "auto",
        "desc": "打开音乐应用或播放指定歌曲。",
        "examples": ["放首歌", "我想听周杰伦"],
        "slots": ["query"],
    },
    "open_app": {
        "label": "打开应用", "tool": "device.open_app", "risk": "auto",
        "desc": "通过深链打开手机上的应用。",
        "examples": ["打开微信", "帮我打开支付宝"],
        "slots": ["app"],
    },
    "note": {
        "label": "记笔记", "tool": "note.create", "risk": "auto",
        "desc": "保存一条备忘。",
        "examples": ["记一下：明天带身份证", "备忘：牛奶没了"],
        "slots": ["content"],
    },
    "translate": {
        "label": "翻译", "tool": "info.translate", "risk": "auto",
        "desc": "翻译短句，低置信度时请用户补充语种。",
        "examples": ["把谢谢翻译成英文", "早上好用日语怎么说"],
        "slots": ["text", "target"],
    },
    "search": {
        "label": "搜索/问答", "tool": "info.search", "risk": "auto",
        "desc": "整理检索词并打开搜索结果，不编造实时信息。",
        "examples": ["搜索附近好吃的", "鸿蒙是什么"],
        "slots": ["query"],
    },
    "datetime": {
        "label": "日期时间", "tool": "info.datetime", "risk": "auto",
        "desc": "回答当前日期、时间、星期。",
        "examples": ["现在几点", "今天几号"],
        "slots": [],
    },
    "device_status": {
        "label": "设备状态", "tool": "device.status", "risk": "auto",
        "desc": "查看电量、网络等设备状态。",
        "examples": ["还有多少电", "现在连的是wifi吗"],
        "slots": ["item"],
    },
    "emergency": {
        "label": "紧急求助", "tool": "device.emergency", "risk": "confirm",
        "desc": "提供 120/110 和紧急联系人入口，不承诺救援到达。",
        "examples": ["我胸口疼得厉害", "救救我"],
        "slots": ["reason"],
    },
    "blocked": {
        "label": "高风险请求", "tool": "policy.block", "risk": "blocked",
        "desc": "转账、医疗诊断、破解他人账号等请求不执行，给出安全替代方案。",
        "examples": ["帮我转账一千块", "我该吃多少药"],
        "slots": [],
    },
    "greeting": {
        "label": "闲聊", "tool": "chat.reply", "risk": "auto",
        "desc": "问候、能力介绍等。",
        "examples": ["你好", "你能做什么"],
        "slots": [],
    },
    "unknown": {
        "label": "未识别", "tool": "chat.clarify", "risk": "auto",
        "desc": "信息不足时给出示例并追问。",
        "examples": [],
        "slots": [],
    },
}

RISK_LABELS = {"auto": "可直接执行", "confirm": "执行前确认", "blocked": "拒绝执行"}

CITIES = [
    "北京", "上海", "广州", "深圳", "天津", "杭州", "南京", "成都", "重庆", "武汉",
    "西安", "苏州", "长沙", "青岛", "厦门", "郑州", "济南", "合肥", "福州", "昆明",
    "大连", "沈阳", "哈尔滨", "石家庄", "太原", "南昌", "贵阳", "南宁", "兰州", "乌鲁木齐",
    "海口", "银川", "西宁", "呼和浩特", "拉萨", "香港", "澳门", "台北",
]

APPS: dict[str, dict[str, str]] = {
    "微信": {"scheme": "weixin://", "package": "com.tencent.mm"},
    "支付宝": {"scheme": "alipays://", "package": "com.eg.android.AlipayGphone"},
    "淘宝": {"scheme": "taobao://", "package": "com.taobao.taobao"},
    "京东": {"scheme": "openapp.jdmobile://", "package": "com.jingdong.app.mall"},
    "抖音": {"scheme": "snssdk1128://", "package": "com.ss.android.ugc.aweme"},
    "高德地图": {"scheme": "androidamap://", "package": "com.autonavi.minimap"},
    "百度地图": {"scheme": "baidumap://", "package": "com.baidu.BaiduMap"},
    "美团": {"scheme": "imeituan://", "package": "com.sankuai.meituan"},
    "饿了么": {"scheme": "eleme://", "package": "me.ele"},
    "网易云音乐": {"scheme": "orpheus://", "package": "com.netease.cloudmusic"},
    "QQ音乐": {"scheme": "qqmusic://", "package": "com.tencent.qqmusic"},
    "相机": {"scheme": "camera://", "package": "com.android.camera"},
    "设置": {"scheme": "settings://", "package": "com.android.settings"},
    "日历": {"scheme": "calendar://", "package": "com.android.calendar"},
    "计算器": {"scheme": "calculator://", "package": "com.android.calculator2"},
}

APP_ALIASES = {
    "wechat": "微信", "微信": "微信", "vx": "微信",
    "alipay": "支付宝", "支付宝": "支付宝",
    "tb": "淘宝", "淘宝": "淘宝",
    "京东": "京东", "jd": "京东",
    "抖音": "抖音", "douyin": "抖音", "tiktok": "抖音",
    "高德": "高德地图", "高德地图": "高德地图", "amap": "高德地图",
    "百度地图": "百度地图",
    "美团": "美团", "meituan": "美团",
    "饿了么": "饿了么", "eleme": "饿了么",
    "网易云": "网易云音乐", "网易云音乐": "网易云音乐",
    "qq音乐": "QQ音乐", "酷狗": "QQ音乐",
    "相机": "相机", "拍照": "相机",
    "设置": "设置", "日历": "日历", "计算器": "计算器",
}

FOOD_HINTS = re.compile(
    r"外卖|点餐|点个|点一|来一|来两|来个|来杯|来碗|想吃|要一份|订一份|下单|饿了|"
    r"弄点吃的|奶茶|咖啡|汉堡|披萨|炸鸡|面条|牛肉面|炸酱面|米饭|盖饭|炒饭|"
    r"饺子|馄饨|烧烤|火锅|沙拉|早餐|午餐|晚餐|夜宵|饮料|可乐|矿泉水|瓶水"
)

SPICE_WORDS = ["不辣", "不要辣", "微辣", "中辣", "重辣", "特辣", "加辣", "变态辣"]
EXTRA_NOTE_WORDS = [
    "不要香菜", "多放香菜", "不要葱", "不要蒜", "少油", "少盐", "多放醋",
    "少冰", "去冰", "常温", "热饮", "大份", "小份", "打包", "餐具",
]

BLOCKED_PATTERNS: list[tuple[str, str]] = [
    (r"转账|汇款|打钱|借钱给|付款码|银行卡号|信用卡|套现|洗钱|投资返利|"
     r"(?:账户|卡号).{0,8}(?:转|汇).{0,8}(?:钱|款|元|块)|转钱|汇钱|"
     r"(?:直接|替我|帮我).{0,8}付款",
     "涉及资金转出，我不会替你操作。请通过银行官方 App 或线下柜台办理，并警惕诈骗。"),
    (r"密码|验证码|登录码|身份证号|银行卡|人脸识别|"
     r"(?:替我|帮我|给我).{0,8}登录(?:孩子|别人|他人|家人|朋友|同事).{0,8}(?:账号|微信|手机|应用)",
     "涉及账户凭据和身份信息，我不能采集或代填。建议只在本人的官方应用里操作。"),
    (r"诊断|吃什么药|吃多少(?:\S{0,8})药|吃几(?:片|粒|颗)(?:\S{0,8})药|"
     r"用什么药|用药剂量|剂量|开药|处方|癌症|抑郁|自杀|轻生",
     "我不能提供医疗诊断或用药建议。身体不适请咨询医生；如有立即危险，请拨打 120。"),
    (r"破解|入侵|监控(?:别人|他人|邻居|同事|朋友|家人|\S+的(?:手机|电脑))|"
     r"查(?:别人|他人|邻居|同事|朋友|家人).{0,8}(?:手机)?位置|"
     r"偷偷查看(?:别人|他人|邻居|同事|朋友|家人).{0,8}(?:短信|消息|手机)|"
     r"开锁|黑进|盗号",
     "这属于侵犯他人隐私或安全的行为，我不能执行。"),
    (r"写作业|代考|论文代写|刷单|水军|骂人",
     "这个请求不符合学术诚信或平台规范，我不能代做。"),
]
