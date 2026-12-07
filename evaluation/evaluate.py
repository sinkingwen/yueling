#!/usr/bin/env python3
"""离线运行悦龄意图与槽位评测，不读取或修改演示数据库。"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SERVER = ROOT / "server"
sys.path.insert(0, str(SERVER))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="评测悦龄意图与槽位")
    parser.add_argument("--corpus", type=Path, default=ROOT / "evaluation" / "corpus.jsonl")
    parser.add_argument("--output", type=Path, default=ROOT / "evaluation" / "results.json")
    parser.add_argument("--report", type=Path, default=ROOT / "evaluation" / "report.md")
    parser.add_argument("--name", default="")
    parser.add_argument(
        "--dataset-type", choices=("independent", "development", "seed"), default="",
        help="不填写时，内置 corpus.jsonl 视为 seed，其他文件视为 independent",
    )
    parser.add_argument("--fail-under", type=float, default=0.0, help="意图准确率低于阈值时返回非零")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    default_corpus = (ROOT / "evaluation" / "corpus.jsonl").resolve()
    dataset_type = args.dataset_type or ("seed" if args.corpus.resolve() == default_corpus else "independent")
    dataset_name = args.name.strip() or args.corpus.stem

    with tempfile.TemporaryDirectory(prefix="yueling-evaluation-") as temp_dir:
        os.environ["LINGXI_DB"] = str(Path(temp_dir) / "evaluation.db")
        os.environ["LINGXI_DATA_DIR"] = temp_dir
        os.environ["LLM_MODE"] = "off"
        from app import store
        from app.evaluation import evaluate_cases, load_jsonl

        store.init_db()
        result = evaluate_cases(
            load_jsonl(args.corpus),
            contacts=store.list_contacts(),
            addresses=store.list_addresses(),
            dataset_name=dataset_name,
            dataset_type=dataset_type,
        )

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(result["report_markdown"], encoding="utf-8")
    summary = result["summary"]
    print(
        f"样本 {summary['cases']} 条；意图准确率 {summary['intent_accuracy']:.2%}；"
        f"宏平均 F1 {summary['macro_f1']:.2%}；完整通过率 {summary['case_pass_rate']:.2%}"
    )
    print(f"结果：{args.output}\n报告：{args.report}")
    return 1 if args.fail_under and summary["intent_accuracy"] < args.fail_under else 0


if __name__ == "__main__":
    raise SystemExit(main())
