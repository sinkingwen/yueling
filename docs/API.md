# API 文档

本地启动后，可以在 `http://127.0.0.1:8000/docs`（Swagger UI）里直接试接口。业务接口都以 `/api` 开头。

## 1. 通用约定

- 请求/响应均为 `application/json`；
- 时间使用东八区 ISO 8601（带 `+08:00`）；
- 金额单位：元，浮点数，保留两位；
- 错误格式：

```json
{ "detail": "错误说明" }
```

- 当前是单用户演示。设置 `DEMO_PASSWORD` 后，除 `/api/health` 外需通过 HTTP Basic Auth。设置 `LINGXI_ADMIN_TOKEN` 后，演示管理接口还需 `X-Admin-Token`。两者不提供独立账号或用户数据隔离。

## 2. 健康与元信息

### GET `/api/health`

```json
{
  "ok": true,
  "app": "悦龄助手",
  "version": "2.0.0",
  "time": "2026-11-21T22:15:00+08:00",
  "llm": {
    "configured": false,
    "mode": "fallback",
    "model": "deepseek-chat",
    "base_url": "https://api.deepseek.com",
    "active": false,
    "capabilities": []
  },
  "web": true,
  "stats": { "contacts": 5, "addresses": 3, "reminders": 0, "orders": 0 },
  "city": "北京"
}
```

### GET `/api/intents`

返回 23 类意图及其工具、风险、示例，供调试面板/文档使用。

### GET `/api/tools`

```json
{
  "tools": [
    {
      "intent": "call",
      "tool": "device.call",
      "risk": "confirm",
      "risk_label": "执行前确认",
      "label": "打电话",
      "desc": "拨打指定联系人或号码，执行前复述对象并等待确认。"
    }
  ],
  "policy": {
    "auto": "只读或本地可逆动作，直接执行并支持撤销",
    "confirm": "对外发送、花钱或不可逆动作，必须先展示预览并由用户确认",
    "blocked": "转账、账户凭据、医疗诊断、侵犯隐私等请求一律拒绝"
  },
  "merchants": 7
}
```

### GET `/api/platforms`

返回美团/淘宝闪购/饿了么的深链能力与 API 接入所需材料。

```json
{
  "platforms": [
    {
      "id": "meituan",
      "name": "美团",
      "mode": "deeplink",
      "api_status": "requires_merchant_or_isv",
      "api_ready": false,
      "requirements": [
        "美团开放平台/外卖开放平台的企业开发者或服务商（ISV）资质",
        "app_id、app_secret、签约类目与权限",
        "可用的测试门店/品牌授权，门店 ID 与菜品数据",
        "公网 HTTPS 回调地址、签名与验签配置",
        "平台审核通过的下单、退款、订单状态接口权限"
      ]
    }
  ],
  "mode": "deeplink",
  "note": "当前只做深链打开平台搜索/点单入口，不代下单、不接触支付凭据。"
}
```

## 3. 会话

### POST `/api/session`

创建新会话并返回欢迎语。

```json
{
  "session_id": "s_2f8a...",
  "reply": "你好，我是悦龄。让手机更简单，让生活更从容。直接告诉我你想做什么。",
  "speech": "你好，我是悦龄。让手机更简单，让生活更从容。直接告诉我你想做什么。",
  "kind": "text",
  "cards": [],
  "card": null,
  "understanding": null,
  "pending": null,
  "suggestions": ["点一份牛肉面", "给妈妈打电话", "明天下午3点提醒我开会", "明天天气怎么样"]
}
```

### POST `/api/chat`

```json
{
  "session_id": "s_2f8a...",
  "text": "帮我点一份牛肉面，送到公司",
  "device": { "platform": "Android", "battery": 86 }
}
```

`session_id` 可省略（服务端自动新建）；`device` 可选，用于设备状态问答。

响应：

```json
{
  "session_id": "s_2f8a...",
  "reply": "已在「江南面馆」选好餐品，送到公司。请核对价格后确认下单。",
  "speech": "已在「江南面馆」选好餐品，送到公司。请核对价格后确认下单。",
  "kind": "confirm",
  "cards": [
    {
      "kind": "order_preview",
      "title": "确认外卖订单",
      "merchant": {
        "id": "m_jiangnan", "name": "江南面馆", "rating": 4.8,
        "monthly_sales": 3200, "distance_km": 1.1, "delivery_min": 28,
        "tags": ["面食", "汤面", "江浙"], "notice": "现点现做，汤面分装",
        "delivery_fee": 3.0, "packaging_fee": 1.5
      },
      "items": [
        { "item_id": "n1", "name": "招牌牛肉面", "price": 26.0, "qty": 1, "subtotal": 26.0 }
      ],
      "pricing": {
        "items_total": 26.0, "delivery_fee": 3.0, "packaging_fee": 1.5,
        "discount": 0.0, "total": 30.5, "currency": "CNY"
      },
      "address": {
        "id": "a_office", "label": "公司",
        "detail": "北京市海淀区中关村软件园 8 号楼 A 座 501"
      },
      "note": "",
      "eta_minutes": 28,
      "payment": "模拟支付（不扣款）",
      "platform": "悦龄沙箱外卖"
    }
  ],
  "card": { "kind": "order_preview" },
  "understanding": {
    "intent": "order_food",
    "label": "点外卖",
    "confidence": 0.95,
    "slots": { "items": ["…"], "merchant": {}, "address": {} },
    "missing": [],
    "risk": "confirm",
    "risk_label": "执行前确认",
    "tool": "food.order",
    "reason": "外卖/点餐意图；已选商家 江南面馆",
    "question": "",
    "options": [],
    "alternatives": [],
    "trace": ["归一化：…", "意图命中：点外卖（外卖/点餐意图）", "槽位：…", "风险级别：执行前确认"],
    "engine": "rule"
  },
  "pending": {
    "intent": "order_food", "label": "点外卖",
    "stage": "confirm", "question": "", "missing": []
  },
  "suggestions": ["确认", "取消"],
  "options": [
    { "label": "确认下单", "value": "确认" },
    { "label": "换个地址", "value": "送到公司" },
    { "label": "取消", "value": "取消" }
  ]
}
```

`kind` 取值：`text` / `clarify` / `confirm` / `result`。

### POST `/api/action`

```json
{ "session_id": "s_2f8a...", "action": "confirm" }
```

`action`：`confirm` | `cancel`。只能作用于当前 `pending.stage == "confirm"` 的任务；否则返回提示。

确认后返回 `kind=result`，`cards` 为 `order` / `device_action` 等。

### POST `/api/companion/chat`

陪伴和生活助手各自处理对话。这里不接收 `session_id`，也不会拨号、发短信或设提醒。请求示例：

```json
{
  "role": "friend",
  "text": "我喜欢听评书",
  "cloud": false
}
```

`role` 为 `friend`（老友）、`storyteller`（故事员）或 `daily`（生活伙伴）。`text` 最多 500 个字符，不能全是空白。可选字段：`history` 最多六条 `{ "role": "user" | "assistant", "content": "…" }`，`topic` 为 `pingshu`、`opera`、`gardening` 或 `walking`，`story_step` 为 0–4，故事员用上次返回值续听。

```json
{
  "reply": "原来您喜欢评书。如果您愿意，我可以下次还和您聊这个。",
  "source": "local",
  "suggestions": [],
  "preference_offer": "pingshu",
  "story_step": 0,
  "handoff": false
}
```

返回 `preference_offer` 时，网页会问用户要不要记住；点同意后才保存在浏览器。返回 `handoff: true` 时，网页提示用户回生活助手，不会替用户提交任务。

老友和生活伙伴在 `cloud: true`、模型服务可用且内置规则没有处理这句话时，才会用模型。模型回复标为 `source: "model"`，最多两句、80 个字符。陪伴对话不写入数据库。

## 4. 卡片协议

前端按 `card.kind` 渲染。所有卡片都是普通 JSON 对象。

| kind | 场景 | 关键字段 |
|---|---|---|
| `order_preview` | 外卖确认 | merchant, items, pricing, address, note, eta_minutes, payment |
| `order` | 订单结果/详情 | id, order_no, merchant_name, items, pricing, address, status, status_label, timeline, eta_text |
| `confirm_action` | 电话/短信/导航/打车确认 | action, title, fields[], phone?, body?, destination?, deep_link? |
| `device_action` | 确认后的系统应用交接 | action, title, name, phone?, body?, deep_link, hint；出行包含 destination、app_links（android/ios）、web_url |
| `reminder` | 提醒已创建 | id, title, due_at, due_text, status |
| `alarm` | 闹钟 | id, title, due_at, due_text |
| `reminder_list` | 提醒列表 | title, items[] |
| `reminder_cancelled` | 对话中已取消提醒；客户端用该 ID 取消本机通知 | id |
| `weather` | 天气 | city, date, date_label, condition, temp_low, temp_high, humidity, wind, precip_prob, tip, source, is_real |
| `emergency` | 紧急入口 | title, warning, numbers[], contacts[] |
| `policy` | 策略拦截 | title, message |
| `note` | 备忘 | id, content, created_at |
| `translate` | 翻译 | text, target, target_name, result, source, url? |
| `answer` | 大模型问答 | title, text, model, source, query, url? |
| `platform_handoff` | 美团/淘宝/饿了么深链 | platform, platform_name, query, address, deep_link, web_url, mode, api_ready, note |
| `search` | 搜索 | query, url |
| `timer` | 倒计时 | minutes, seconds, ends_at, ends_at_text |
| `schedule` | 日程 | date, items[] |
| `app` | 打开应用 | app, scheme, package, title, hint |
| `status` | 设备状态 | title, fields[] |
| `datetime` | 日期时间 | date, weekday, time |

## 5. 订单

### GET `/api/orders`

按创建时间倒序返回订单（已序列化，含 `timeline`）。

### GET `/api/orders/{id}`

单条订单。

### POST `/api/orders/{id}/advance`

演示用：把配送时间线推进一格。返回更新后的订单。

```json
{
  "id": "o_abc",
  "order_no": "LX1121A0E2",
  "status": "delivering",
  "status_label": "骑手配送中",
  "progress": 3,
  "timeline": [
    { "status": "created", "label": "订单已提交", "done": true, "active": false },
    { "status": "accepted", "label": "商家已接单", "done": true, "active": false },
    { "status": "preparing", "label": "餐品制作中", "done": true, "active": false },
    { "status": "delivering", "label": "骑手配送中", "done": true, "active": true },
    { "status": "delivered", "label": "已送达", "done": false, "active": false }
  ]
}
```

### POST `/api/orders/{id}/cancel`

仅 `created` 状态可取消（模拟“商家接单前”），否则 400。

## 6. 提醒

### GET `/api/reminders`

返回全部提醒（含已取消），按 `due_at` 排序。`active` 表示未取消，不代表还没到时间。到期状态由客户端结合 `due_at` 显示，不标记为已送达。

### POST `/api/reminders`

```json
{ "title": "给妈妈回电话", "due_at": "2026-11-22T15:00:00+08:00", "repeat_rule": "none" }
```

`due_at` 必须为 ISO 时间；无时区时按东八区处理。

### DELETE `/api/reminders/{id}`

取消提醒（软删除，status → cancelled）。已取消/不存在返回 404。

## 7. 联系人

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/contacts` | 联系人列表（含 alias、relation、favorite） |
| POST | `/api/contacts` | `{name, phone, alias?, relation?}` |
| DELETE | `/api/contacts/{id}` | 删除 |

```json
{
  "name": "妈妈",
  "phone": "13800138001",
  "alias": ["妈", "母亲", "老妈"],
  "relation": "家人"
}
```

## 8. 地址

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/addresses` | 地址列表 |
| POST | `/api/addresses` | `{label, detail, contact_name?, phone?, is_default?}` |
| DELETE | `/api/addresses/{id}` | 删除 |

## 9. 备忘、偏好、审计

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/notes` | 备忘列表 |
| POST | `/api/notes` | `{content}` |
| GET | `/api/preferences` | key/value 偏好 |
| PATCH | `/api/preferences` | `{values: {nickname, city, font_scale, voice_reply, big_font}}` |
| GET | `/api/tasks` | 最近 30 条工具审计 |
| GET | `/api/dashboard` | 订单/提醒/联系人/地址/审计/备忘聚合 |
| POST | `/api/demo/reset` | 清空演示数据（保留联系人与地址） |

## 10. 语料评测

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/evaluation/seed` | 读取48条固定种子语料，仅用于防回归 |
| POST | `/api/evaluation/run` | 在内存中计算意图、槽位、分组与混淆指标，不保存上传语料 |

请求示例：

```json
{
  "name": "第一轮独立测试",
  "dataset_type": "independent",
  "cases": [
    {
      "id": "ind_001",
      "group": "通讯",
      "text": "给妈妈打个电话",
      "expected_intent": "call",
      "expected_risk": "confirm",
      "expected_missing": [],
      "expected_slots": {"contact.name": "妈妈"}
    }
  ]
}
```

`dataset_type` 可选 `independent`、`development`、`seed`。单次最多500条；响应包含意图准确率、宏平均F1、已标注槽位F1、分组指标、混淆项、逐条检查以及Markdown报告。

## 11. 用户测试汇总

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/usability/analyze` | 在内存中校验并汇总匿名任务记录，不保存原始记录 |

请求按“每名参与者 × 每项任务”记录一行。`participant_id` 只接受 `P01` 这类匿名编号；`outcome` 为 `independent`、`assisted` 或 `failed`；`modality` 为 `voice`、`touch` 或 `mixed`；未确认 `consent=true` 的记录会被拒绝。

```json
{
  "name": "第一轮形成性测试",
  "records": [{
    "participant_id": "P01",
    "age_band": "65-74",
    "modality": "voice",
    "task_id": "reminder",
    "task_label": "创建吃药提醒",
    "outcome": "independent",
    "duration_seconds": 52,
    "error_count": 0,
    "prompt_count": 0,
    "voice_attempted": true,
    "voice_first_try": true,
    "parameter_check_required": true,
    "parameter_repeated_correctly": true,
    "unauthorized_external_action": false,
    "ease_score": 4,
    "consent": true
  }]
}
```

响应包含参与人数、独立/含提示完成率、中位耗时、平均错误与提示次数、语音首次成功率、关键参数复述正确率、未授权对外动作次数、易用度、分任务和分输入方式指标，以及 Markdown 报告。少于5人的结果会附带小样本警告。

## 12. 调用示例

PowerShell：

```powershell
$s = Invoke-RestMethod -Method POST http://127.0.0.1:8000/api/session
$body = @{ session_id = $s.session_id; text = "给妈妈打电话" } | ConvertTo-Json
$r = Invoke-RestMethod -Method POST http://127.0.0.1:8000/api/chat `
      -ContentType "application/json; charset=utf-8" -Body ([Text.Encoding]::UTF8.GetBytes($body))
$r.reply
```

curl：

```bash
SID=$(curl -s -X POST http://127.0.0.1:8000/api/session | jq -r .session_id)
curl -s -X POST http://127.0.0.1:8000/api/chat \
  -H "Content-Type: application/json" \
  -d "{\"session_id\":\"$SID\",\"text\":\"明天天气怎么样\"}" | jq
```

Python：

```python
import httpx
c = httpx.Client(base_url="http://127.0.0.1:8000")
sid = c.post("/api/session").json()["session_id"]
r = c.post("/api/chat", json={"session_id": sid, "text": "帮我点一份牛肉面"}).json()
print(r["cards"][0]["pricing"]["total"])
```
