"""匿名用户测试记录的校验、汇总与报告生成。

这里只计算用户提供的测试记录，不生成样本、不写数据库，也不把小样本包装成结论。
"""
from __future__ import annotations

import re
from collections import defaultdict
from datetime import datetime
from statistics import mean, median
from typing import Any

from .config import TZ

MAX_RECORDS = 1000
OUTCOMES = {"independent", "assisted", "failed"}
MODALITIES = {"voice", "touch", "mixed"}
AGE_BANDS = {"55-64", "65-74", "75+", "未记录"}
ANONYMOUS_ID = re.compile(r"^[A-Za-z][A-Za-z0-9_-]{0,19}$")


def _ratio(numerator: int, denominator: int) -> float | None:
    return round(numerator / denominator, 4) if denominator else None


def _number(value: Any, field: str, row: int, *, maximum: float) -> float:
    if isinstance(value, bool):
        raise ValueError(f"第 {row} 条 {field} 必须是数字")
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"第 {row} 条 {field} 必须是数字") from exc
    if result < 0 or result > maximum:
        raise ValueError(f"第 {row} 条 {field} 必须在 0—{maximum:g} 之间")
    return result


def validate_records(raw_records: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_records, list) or not raw_records:
        raise ValueError("用户测试记录不能为空")
    if len(raw_records) > MAX_RECORDS:
        raise ValueError(f"一次最多汇总 {MAX_RECORDS} 条任务记录")

    records: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    ease_scores: dict[str, int] = {}
    for row, raw in enumerate(raw_records, 1):
        if not isinstance(raw, dict):
            raise ValueError(f"第 {row} 条记录必须是对象")
        item = dict(raw)
        participant_id = str(item.get("participant_id", "")).strip()
        if not ANONYMOUS_ID.fullmatch(participant_id):
            raise ValueError(f"第 {row} 条 participant_id 应使用 P01 这类匿名编号")
        task_id = str(item.get("task_id", "")).strip()
        task_label = str(item.get("task_label", "")).strip()
        if not task_id or len(task_id) > 40:
            raise ValueError(f"第 {row} 条 task_id 不能为空且不超过40字")
        if not task_label or len(task_label) > 80:
            raise ValueError(f"第 {row} 条 task_label 不能为空且不超过80字")
        key = (participant_id, task_id)
        if key in seen:
            raise ValueError(f"任务记录重复：{participant_id} / {task_id}")
        seen.add(key)

        consent = item.get("consent")
        if consent is not True:
            raise ValueError(f"第 {row} 条未确认知情同意，不应纳入汇总")
        age_band = str(item.get("age_band", "未记录")).strip() or "未记录"
        if age_band not in AGE_BANDS:
            raise ValueError(f"第 {row} 条 age_band 必须是 55-64、65-74、75+ 或未记录")
        modality = str(item.get("modality", "")).strip()
        if modality not in MODALITIES:
            raise ValueError(f"第 {row} 条 modality 必须是 voice、touch 或 mixed")
        outcome = str(item.get("outcome", "")).strip()
        if outcome not in OUTCOMES:
            raise ValueError(f"第 {row} 条 outcome 必须是 independent、assisted 或 failed")

        duration = _number(item.get("duration_seconds"), "duration_seconds", row, maximum=3600)
        error_count = _number(item.get("error_count", 0), "error_count", row, maximum=100)
        prompt_count = _number(item.get("prompt_count", 0), "prompt_count", row, maximum=100)
        if not error_count.is_integer() or not prompt_count.is_integer():
            raise ValueError(f"第 {row} 条 error_count 和 prompt_count 必须是整数")

        voice_attempted = item.get("voice_attempted", False)
        if not isinstance(voice_attempted, bool):
            raise ValueError(f"第 {row} 条 voice_attempted 必须是布尔值")
        voice_first_try = item.get("voice_first_try")
        if voice_first_try is not None and not isinstance(voice_first_try, bool):
            raise ValueError(f"第 {row} 条 voice_first_try 必须是布尔值或留空")
        if not voice_attempted:
            voice_first_try = None

        parameter_check_required = item.get("parameter_check_required", False)
        if not isinstance(parameter_check_required, bool):
            raise ValueError(f"第 {row} 条 parameter_check_required 必须是布尔值")
        parameter_repeated_correctly = item.get("parameter_repeated_correctly")
        if parameter_repeated_correctly is not None and not isinstance(parameter_repeated_correctly, bool):
            raise ValueError(f"第 {row} 条 parameter_repeated_correctly 必须是布尔值或留空")
        if not parameter_check_required:
            parameter_repeated_correctly = None
        unauthorized_external_action = item.get("unauthorized_external_action", False)
        if not isinstance(unauthorized_external_action, bool):
            raise ValueError(f"第 {row} 条 unauthorized_external_action 必须是布尔值")

        ease_score = item.get("ease_score")
        if ease_score not in (None, ""):
            ease = _number(ease_score, "ease_score", row, maximum=5)
            if ease < 1 or not ease.is_integer():
                raise ValueError(f"第 {row} 条 ease_score 必须是1—5的整数")
            ease_int = int(ease)
            if participant_id in ease_scores and ease_scores[participant_id] != ease_int:
                raise ValueError(f"参与者 {participant_id} 的 ease_score 前后不一致")
            ease_scores[participant_id] = ease_int
        else:
            ease_int = None

        records.append({
            "participant_id": participant_id,
            "age_band": age_band,
            "modality": modality,
            "task_id": task_id,
            "task_label": task_label,
            "outcome": outcome,
            "duration_seconds": round(duration, 2),
            "error_count": int(error_count),
            "prompt_count": int(prompt_count),
            "voice_attempted": voice_attempted,
            "voice_first_try": voice_first_try,
            "parameter_check_required": parameter_check_required,
            "parameter_repeated_correctly": parameter_repeated_correctly,
            "unauthorized_external_action": unauthorized_external_action,
            "ease_score": ease_int,
        })
    return records


def _group_metrics(records: list[dict[str, Any]]) -> dict[str, Any]:
    attempts = len(records)
    independent = sum(row["outcome"] == "independent" for row in records)
    assisted = sum(row["outcome"] == "assisted" for row in records)
    failed = attempts - independent - assisted
    durations = [float(row["duration_seconds"]) for row in records]
    return {
        "attempts": attempts,
        "independent": independent,
        "assisted": assisted,
        "failed": failed,
        "independent_completion_rate": _ratio(independent, attempts),
        "total_completion_rate": _ratio(independent + assisted, attempts),
        "median_duration_seconds": round(float(median(durations)), 1) if durations else None,
        "mean_errors": round(mean(row["error_count"] for row in records), 2) if records else None,
        "mean_prompts": round(mean(row["prompt_count"] for row in records), 2) if records else None,
    }


def analyze_usability_records(
    raw_records: list[dict[str, Any]], *, study_name: str = "未命名用户测试"
) -> dict[str, Any]:
    records = validate_records(raw_records)
    participants = sorted({row["participant_id"] for row in records})
    summary = _group_metrics(records)
    summary["participants"] = len(participants)

    voice_rows = [row for row in records if row["voice_attempted"] and row["voice_first_try"] is not None]
    summary["voice_attempts"] = len(voice_rows)
    summary["voice_first_try_rate"] = _ratio(
        sum(row["voice_first_try"] is True for row in voice_rows), len(voice_rows)
    )
    parameter_rows = [
        row for row in records
        if row["parameter_check_required"] and row["parameter_repeated_correctly"] is not None
    ]
    summary["parameter_checks"] = len(parameter_rows)
    summary["parameter_repeat_accuracy"] = _ratio(
        sum(row["parameter_repeated_correctly"] is True for row in parameter_rows), len(parameter_rows)
    )
    summary["unauthorized_external_actions"] = sum(
        row["unauthorized_external_action"] is True for row in records
    )
    ease_by_participant: dict[str, int] = {}
    for row in records:
        if row["ease_score"] is not None:
            ease_by_participant[row["participant_id"]] = row["ease_score"]
    summary["ease_responses"] = len(ease_by_participant)
    summary["mean_ease_score"] = (
        round(mean(ease_by_participant.values()), 2) if ease_by_participant else None
    )

    by_task: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_modality: dict[str, list[dict[str, Any]]] = defaultdict(list)
    task_labels: dict[str, str] = {}
    for row in records:
        by_task[row["task_id"]].append(row)
        by_modality[row["modality"]].append(row)
        task_labels[row["task_id"]] = row["task_label"]
    task_metrics = {
        task_id: {"label": task_labels[task_id], **_group_metrics(rows)}
        for task_id, rows in sorted(by_task.items())
    }
    modality_metrics = {
        modality: {
            "participants": len({row["participant_id"] for row in rows}),
            **_group_metrics(rows),
        }
        for modality, rows in sorted(by_modality.items())
    }

    warnings: list[str] = []
    if len(participants) < 5:
        warnings.append("参与者少于5人，只适合发现可用性问题，不应推断总体效果。")
    participant_task_counts = {pid: sum(row["participant_id"] == pid for row in records) for pid in participants}
    if len(set(participant_task_counts.values())) > 1:
        warnings.append("参与者完成的任务数量不一致，比较结果时需说明缺失记录。")
    if summary["ease_responses"] < len(participants):
        warnings.append("部分参与者没有易用度评分，平均分仅基于已填写者。")
    warnings.append("结果来自导入的匿名观察记录；系统不会自动生成或补齐用户测试数据。")

    payload = {
        "schema_version": 1,
        "generated_at": datetime.now(TZ).isoformat(timespec="seconds"),
        "study": {
            "name": study_name.strip()[:120] or "未命名用户测试",
            "stored": False,
            "participants": len(participants),
            "records": len(records),
        },
        "summary": summary,
        "tasks": task_metrics,
        "modalities": modality_metrics,
        "warnings": warnings,
    }
    payload["report_markdown"] = build_usability_report(payload)
    return payload


def _pct(value: float | None) -> str:
    return "—" if value is None else f"{value:.1%}"


def build_usability_report(payload: dict[str, Any]) -> str:
    study = payload["study"]
    summary = payload["summary"]
    lines = [
        "# 悦龄用户可用性测试汇总",
        "",
        f"- 测试名称：{study['name']}",
        f"- 生成时间：{payload['generated_at']}",
        f"- 匿名参与者：{summary['participants']} 人",
        f"- 任务记录：{summary['attempts']} 条",
        f"- 独立完成率：{_pct(summary['independent_completion_rate'])}",
        f"- 含提示完成率：{_pct(summary['total_completion_rate'])}",
        f"- 中位完成时间：{summary['median_duration_seconds']} 秒",
        f"- 平均误触/错误：{summary['mean_errors']}",
        f"- 语音首次成功率：{_pct(summary['voice_first_try_rate'])}",
        f"- 关键参数复述正确率：{_pct(summary['parameter_repeat_accuracy'])}",
        f"- 未授权对外动作：{summary['unauthorized_external_actions']} 次",
        f"- 平均易用度：{summary['mean_ease_score'] if summary['mean_ease_score'] is not None else '—'} / 5",
        "",
        "## 分任务结果",
        "",
        "| 任务 | 记录 | 独立完成率 | 含提示完成率 | 中位耗时 | 平均错误 |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for task in payload["tasks"].values():
        lines.append(
            f"| {task['label']} | {task['attempts']} | {_pct(task['independent_completion_rate'])} | "
            f"{_pct(task['total_completion_rate'])} | {task['median_duration_seconds']} 秒 | {task['mean_errors']} |"
        )
    lines.extend(["", "## 分输入方式", "", "| 方式 | 人数 | 记录 | 独立完成率 | 含提示完成率 |", "|---|---:|---:|---:|---:|"])
    labels = {"voice": "语音", "touch": "触屏", "mixed": "混合"}
    for modality, item in payload["modalities"].items():
        lines.append(
            f"| {labels.get(modality, modality)} | {item['participants']} | {item['attempts']} | "
            f"{_pct(item['independent_completion_rate'])} | {_pct(item['total_completion_rate'])} |"
        )
    lines.extend(["", "## 解释限制", ""])
    lines.extend(f"- {warning}" for warning in payload["warnings"])
    lines.extend([
        "- 本报告只汇总匿名编号和任务指标，不证明适老设计对所有老年用户都有效。",
        "- 正式材料应同时报告招募方式、设备、测试流程、退出情况和失败案例。",
        "",
    ])
    return "\n".join(lines)
