"""意图与槽位的可复核评测。

评测只调用确定性的本地解析器，不执行工具、不写入业务数据，也不调用大模型。
"""
from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

from .config import ROOT_DIR, TZ
from .nlu import lexicon
from .nlu.parser import parse

MAX_CASES = 500
MAX_TEXT_LENGTH = 500
SEED_CORPUS = ROOT_DIR / "evaluation" / "corpus.jsonl"
DATASET_TYPES = {"independent", "development", "seed"}


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    cases: list[dict[str, Any]] = []
    for line_no, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        try:
            value = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"第 {line_no} 行 JSON 格式错误：{exc.msg}") from exc
        if not isinstance(value, dict):
            raise ValueError(f"第 {line_no} 行必须是一个 JSON 对象")
        cases.append(value)
    return validate_cases(cases)


def validate_cases(raw_cases: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_cases, list) or not raw_cases:
        raise ValueError("评测语料不能为空")
    if len(raw_cases) > MAX_CASES:
        raise ValueError(f"一次最多评测 {MAX_CASES} 条语料")

    cases: list[dict[str, Any]] = []
    ids: set[str] = set()
    for index, raw in enumerate(raw_cases, 1):
        if not isinstance(raw, dict):
            raise ValueError(f"第 {index} 条语料必须是对象")
        case = dict(raw)
        for field in ("id", "group", "text", "expected_intent"):
            value = str(case.get(field, "")).strip()
            if not value:
                raise ValueError(f"第 {index} 条缺少字段 {field}")
            case[field] = value
        if len(case["id"]) > 80:
            raise ValueError(f"第 {index} 条 id 过长")
        if case["id"] in ids:
            raise ValueError(f"语料 id 重复：{case['id']}")
        ids.add(case["id"])
        if len(case["group"]) > 50:
            raise ValueError(f"第 {index} 条分组名称过长")
        if len(case["text"]) > MAX_TEXT_LENGTH:
            raise ValueError(f"第 {index} 条文本超过 {MAX_TEXT_LENGTH} 字")
        if case["expected_intent"] not in lexicon.INTENTS:
            raise ValueError(f"第 {index} 条包含未知意图：{case['expected_intent']}")

        if "expected_risk" in case and case["expected_risk"] not in lexicon.RISK_LABELS:
            raise ValueError(f"第 {index} 条风险等级无效")
        if "expected_missing" in case:
            if not isinstance(case["expected_missing"], list) or not all(
                isinstance(item, str) for item in case["expected_missing"]
            ):
                raise ValueError(f"第 {index} 条 expected_missing 必须是字符串数组")
        for field in ("expected_slots", "slot_equals"):
            if field in case and not isinstance(case[field], dict):
                raise ValueError(f"第 {index} 条 {field} 必须是对象")
        if "slot_text_contains" in case and (
            not isinstance(case["slot_text_contains"], list)
            or not all(isinstance(item, (str, int, float, bool)) for item in case["slot_text_contains"])
        ):
            raise ValueError(f"第 {index} 条 slot_text_contains 必须是数组")
        if "base_time" in case:
            try:
                datetime.fromisoformat(str(case["base_time"]))
            except ValueError as exc:
                raise ValueError(f"第 {index} 条 base_time 不是 ISO 时间") from exc
        cases.append(case)
    return cases


def get_path(value: Any, path: str) -> Any:
    current = value
    for part in path.split("."):
        if isinstance(current, list):
            try:
                current = current[int(part)]
            except (ValueError, IndexError):
                return None
        elif isinstance(current, dict):
            current = current.get(part)
        else:
            return None
    return current


def _flatten_expected(value: Any, prefix: str = "") -> dict[str, Any]:
    """将嵌套标注展开为可核对的路径；带点的键保持原样。"""
    if not isinstance(value, dict):
        return {}
    out: dict[str, Any] = {}
    for key, item in value.items():
        path = f"{prefix}.{key}" if prefix else str(key)
        if isinstance(item, dict) and "." not in str(key):
            out.update(_flatten_expected(item, path))
        else:
            out[path] = item
    return out


def _ratio(numerator: int, denominator: int) -> float | None:
    return round(numerator / denominator, 4) if denominator else None


def _f1(precision: float | None, recall: float | None) -> float | None:
    if precision is None or recall is None:
        return None
    if precision + recall == 0:
        return 0.0
    return round(2 * precision * recall / (precision + recall), 4)


def evaluate_cases(
    raw_cases: list[dict[str, Any]],
    *,
    contacts: list[dict[str, Any]],
    addresses: list[dict[str, Any]],
    default_city: str = "北京",
    dataset_name: str = "未命名语料",
    dataset_type: str = "independent",
) -> dict[str, Any]:
    cases = validate_cases(raw_cases)
    if dataset_type not in DATASET_TYPES:
        raise ValueError("数据集类型必须是 independent、development 或 seed")

    rows: list[dict[str, Any]] = []
    slot_tp = slot_fp = slot_fn = 0
    for case in cases:
        base = datetime.fromisoformat(str(case.get("base_time", "2026-11-28T10:00:00+08:00")))
        if base.tzinfo is None:
            base = base.replace(tzinfo=TZ)
        understanding = parse(
            case["text"], base, contacts, addresses,
            default_city=str(case.get("default_city", default_city)),
        )

        checks: dict[str, bool] = {"intent": understanding.intent == case["expected_intent"]}
        if "expected_risk" in case:
            checks["risk"] = understanding.risk == case["expected_risk"]
        if "expected_missing" in case:
            checks["missing"] = sorted(understanding.missing) == sorted(case["expected_missing"])

        expected_slots = _flatten_expected(case.get("expected_slots", {}))
        expected_slots.update({str(k): v for k, v in case.get("slot_equals", {}).items()})
        actual_slot_values: dict[str, Any] = {}
        for path, expected in expected_slots.items():
            actual = get_path(understanding.slots, path)
            actual_slot_values[path] = actual
            correct = actual == expected
            checks[f"slot:{path}"] = correct
            if correct:
                slot_tp += 1
            else:
                slot_fp += 1
                slot_fn += 1

        slot_json = json.dumps(understanding.slots, ensure_ascii=False)
        for expected in case.get("slot_text_contains", []):
            checks[f"slot_contains:{expected}"] = str(expected) in slot_json

        rows.append({
            "id": case["id"],
            "group": case["group"],
            "text": case["text"],
            "expected_intent": case["expected_intent"],
            "actual_intent": understanding.intent,
            "expected_risk": case.get("expected_risk"),
            "actual_risk": understanding.risk,
            "expected_missing": case.get("expected_missing"),
            "actual_missing": understanding.missing,
            "expected_slots": expected_slots,
            "actual_slot_values": actual_slot_values,
            "actual_slots": understanding.slots,
            "checks": checks,
            "failed_checks": [name for name, ok in checks.items() if not ok],
            "passed": all(checks.values()),
            "reason": understanding.reason,
        })

    summary = _build_summary(rows, slot_tp, slot_fp, slot_fn)
    warnings = _build_warnings(cases, dataset_type, summary)
    generated_at = datetime.now(TZ).isoformat(timespec="seconds")
    payload = {
        "schema_version": 2,
        "generated_at": generated_at,
        "dataset": {
            "name": dataset_name.strip()[:120] or "未命名语料",
            "type": dataset_type,
            "cases": len(cases),
            "stored": False,
        },
        "summary": summary,
        "warnings": warnings,
        "cases": rows,
    }
    payload["report_markdown"] = build_markdown_report(payload)
    return payload


def _build_summary(rows: list[dict[str, Any]], slot_tp: int, slot_fp: int, slot_fn: int) -> dict[str, Any]:
    total = len(rows)
    intent_correct = sum(bool(row["checks"]["intent"]) for row in rows)
    fully_passed = sum(bool(row["passed"]) for row in rows)
    expected_counts = Counter(row["expected_intent"] for row in rows)
    actual_counts = Counter(row["actual_intent"] for row in rows)
    labels = sorted(set(expected_counts) | set(actual_counts))

    per_intent: dict[str, dict[str, Any]] = {}
    f1_values: list[float] = []
    for label in labels:
        tp = sum(row["expected_intent"] == label and row["actual_intent"] == label for row in rows)
        fp = sum(row["expected_intent"] != label and row["actual_intent"] == label for row in rows)
        fn = sum(row["expected_intent"] == label and row["actual_intent"] != label for row in rows)
        precision = _ratio(tp, tp + fp)
        recall = _ratio(tp, tp + fn)
        score = _f1(precision, recall)
        if expected_counts[label] and score is not None:
            f1_values.append(score)
        per_intent[label] = {
            "label": lexicon.INTENTS.get(label, {}).get("label", label),
            "support": expected_counts[label],
            "predicted": actual_counts[label],
            "precision": precision,
            "recall": recall,
            "f1": score,
        }

    groups: dict[str, dict[str, Any]] = {}
    by_group: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        by_group[row["group"]].append(row)
    for name, items in sorted(by_group.items()):
        groups[name] = {
            "cases": len(items),
            "intent_accuracy": _ratio(sum(bool(x["checks"]["intent"]) for x in items), len(items)),
            "case_pass_rate": _ratio(sum(bool(x["passed"]) for x in items), len(items)),
        }

    confusion_counts = Counter(
        (row["expected_intent"], row["actual_intent"])
        for row in rows if row["expected_intent"] != row["actual_intent"]
    )
    confusions = [
        {"expected": expected, "actual": actual, "count": count}
        for (expected, actual), count in sorted(
            confusion_counts.items(), key=lambda item: (-item[1], item[0][0], item[0][1])
        )
    ]
    slot_precision = _ratio(slot_tp, slot_tp + slot_fp)
    slot_recall = _ratio(slot_tp, slot_tp + slot_fn)
    return {
        "cases": total,
        "intent_correct": intent_correct,
        "intent_accuracy": _ratio(intent_correct, total),
        "macro_f1": round(sum(f1_values) / len(f1_values), 4) if f1_values else None,
        "fully_passed": fully_passed,
        "case_pass_rate": _ratio(fully_passed, total),
        "annotated_slot_fields": slot_tp + slot_fn,
        "slot_precision": slot_precision,
        "slot_recall": slot_recall,
        "slot_f1": _f1(slot_precision, slot_recall),
        "groups": groups,
        "per_intent": per_intent,
        "confusions": confusions,
    }


def _build_warnings(
    cases: list[dict[str, Any]], dataset_type: str, summary: dict[str, Any]
) -> list[str]:
    warnings: list[str] = []
    if dataset_type == "seed":
        warnings.append("这是开发阶段的固定种子语料，只能用于防回归，不能作为真实用户准确率。")
    elif dataset_type == "development":
        warnings.append("这是开发集；如果用它修改过规则，不应再把结果作为最终测试结论。")
    elif len(cases) < 100:
        warnings.append("独立语料少于100条，指标波动可能较大，报告时应注明样本量。")
    if not summary["annotated_slot_fields"]:
        warnings.append("语料没有 expected_slots 标注，因此无法计算已标注槽位F1。")
    elif summary["annotated_slot_fields"] < len(cases):
        warnings.append(
            f"只有 {summary['annotated_slot_fields']} 个槽位字段采用路径标注；槽位F1只反映这些字段。"
        )
    if any(re.search(r"(?<!\d)1[3-9]\d{9}(?!\d)", case["text"]) for case in cases):
        warnings.append("语料中检测到手机号格式；正式研究请使用虚构号码或去标识化数据。")
    return warnings


def _pct(value: float | None) -> str:
    return "—" if value is None else f"{value:.2%}"


def build_markdown_report(payload: dict[str, Any]) -> str:
    summary = payload["summary"]
    dataset = payload["dataset"]
    lines = [
        "# 悦龄意图与槽位评测报告",
        "",
        f"- 数据集：{dataset['name']}",
        f"- 数据集类型：{dataset['type']}",
        f"- 生成时间：{payload['generated_at']}",
        f"- 样本数：{summary['cases']}",
        f"- 意图准确率：{_pct(summary['intent_accuracy'])}",
        f"- 意图宏平均 F1：{_pct(summary['macro_f1'])}",
        f"- 已标注槽位 F1：{_pct(summary['slot_f1'])}",
        f"- 完整通过率：{_pct(summary['case_pass_rate'])}",
        "",
    ]
    if payload["warnings"]:
        lines.extend(["## 口径说明", ""] + [f"- {item}" for item in payload["warnings"]] + [""])
    lines.extend([
        "## 分组结果", "",
        "| 分组 | 样本 | 意图准确率 | 完整通过率 |",
        "|---|---:|---:|---:|",
    ])
    for group, item in summary["groups"].items():
        lines.append(
            f"| {group} | {item['cases']} | {_pct(item['intent_accuracy'])} | {_pct(item['case_pass_rate'])} |"
        )
    failures = [row for row in payload["cases"] if not row["passed"]]
    lines.extend(["", "## 未通过样本", ""])
    if not failures:
        lines.append("本次语料全部通过。")
    else:
        lines.extend(["| ID | 文本 | 期望/实际意图 | 未通过检查 |", "|---|---|---|---|"])
        for row in failures:
            safe_text = str(row["text"]).replace("|", "\\|").replace("\n", " ")
            failed = "、".join(row["failed_checks"])
            lines.append(
                f"| {row['id']} | {safe_text} | {row['expected_intent']} / {row['actual_intent']} | {failed} |"
            )
    lines.extend([
        "", "## 使用限制", "",
        "- 本报告只反映所导入语料上的结果，不代表所有老年用户或所有口语表达。",
        "- 应同时报告样本来源、标注者、分歧处理、失败案例和数据集是否参与过开发。",
        "- 系统内部置信度不是统计准确率。",
        "",
    ])
    return "\n".join(lines)
