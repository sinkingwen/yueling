# 评测与研究记录

该目录把“功能测试通过”与“准确率评测”分开。`corpus.jsonl` 是用于验证流程的种子语料，正式结题时应增加独立收集、未参与规则开发的真实表达。

在 Web 的“设置 → 答辩与评测”中开启功能后，可进入“评测”页面导入 CSV、JSON 或 JSONL。页面会计算意图准确率、宏平均 F1、已标注槽位 F1、分组结果和混淆项，并可导出逐条结果与 Markdown 报告。上传语料只在请求内存中计算，不写入项目数据库。

`usability-template.csv` 是空白用户测试记录模板。Web 的“评测 → 用户测试汇总”同时提供六项固定任务的现场计时记录器，也可导入填写后的 CSV 或 JSON；系统计算独立完成率、含提示完成率、中位耗时、错误/提示次数、语音首次成功率、参数复述、未授权动作、易用度以及分任务、分输入方式结果。该流程强制使用匿名编号和知情同意标记，不内置虚构样本，也不保存上传记录。

## 运行

```bash
./.venv/bin/python evaluation/evaluate.py
```

可在 CI 中设置最低意图准确率：

```bash
./.venv/bin/python evaluation/evaluate.py --fail-under 0.85
```

脚本生成：

- `results.json`：逐条机器可读结果；
- `report.md`：总体、分组与失败样本报告。

CSV 模板见 `template.csv`。最少需要 `id`、`group`、`text`、`expected_intent` 四列；推荐同时填写 `expected_risk`、`expected_missing` 和 `expected_slots`。`expected_missing` 用 `|` 分隔，`expected_slots` 使用 JSON 对象：

```csv
id,group,text,expected_intent,expected_risk,expected_missing,expected_slots
ind_001,通讯,给妈妈打个电话,call,confirm,,"{""contact.name"":""妈妈""}"
```

## 正式语料要求

- 建议100—200条，使用匿名编号；
- 至少两名标注者，记录分歧处理；
- 覆盖标准表达、口语省略、模糊请求、缺失信息和高风险请求；
- 开发集与最终测试集分开，最终测试集不能用于修改规则；
- 不收集姓名、手机号、住址、病史等无关个人信息。
- 最终报告应同时给出失败案例，不能只报告总体百分比。

语料字段示例：

```json
{
  "id": "case_001",
  "group": "口语表达",
  "text": "明儿下午帮我提醒一下去医院",
  "expected_intent": "reminder_create",
  "expected_risk": "auto",
  "expected_missing": [],
  "slot_text_contains": ["去医院"]
}
```
