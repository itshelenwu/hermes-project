#!/usr/bin/env python3
"""
run.py — output formatter for open-typegen-itshelenwu (file-based output contract)

Usage:
    python scripts/run.py \
        --task-id    <task_id> \
        --ann-file   <path to annotated source file> \
        --verify-out <path to verify_annotations.py JSON output file> \
        --confidence <float 0.0-1.0>

Writes result to AIASE_RESULT_PATH (fallback: ./aiase_result.json).
"""

from __future__ import annotations

import argparse
import json
import os
import sys


def resolve_result_path() -> str:
    return os.environ.get("AIASE_RESULT_PATH") or os.path.join(os.getcwd(), "aiase_result.json")


def main() -> int:
    parser = argparse.ArgumentParser(description="Format final typegen output")
    parser.add_argument("--task-id",    required=True)
    parser.add_argument("--ann-file",   required=True)
    parser.add_argument("--verify-out", required=True)
    parser.add_argument("--confidence", type=float, default=0.5)
    args = parser.parse_args()

    annotated_code = open(args.ann_file,  encoding="utf-8").read().strip()
    verify_result  = json.loads(open(args.verify_out, encoding="utf-8").read())

    result = {
        "task_id":        args.task_id,
        "annotated_code": annotated_code,
        "mypy_passed":    verify_result.get("mypy_passed", False),
        "any_used":       verify_result.get("any_used",    False),
        "confidence":     max(0.0, min(1.0, args.confidence)),
    }

    path = resolve_result_path()
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False)
    os.replace(tmp, path)
    print(f"written ok -> {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())