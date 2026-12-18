#!/usr/bin/env python3
"""
verify_annotations.py — deterministic harness for open-typegen-itshelenwu

Usage:
    python scripts/verify_annotations.py <original_code> <annotated_code>

Reads both arguments as raw Python source strings (pass via --orig-file / --ann-file
to avoid shell-escaping issues with multiline code).

Exit codes:
    0 — all checks passed
    1 — one or more checks failed (details in JSON stdout)

Always prints a single JSON object to stdout:
{
    "mypy_passed": bool,
    "any_used":    bool,
    "body_modified": bool,
    "mypy_errors": str,   // empty string if mypy_passed
    "verdict":    "pass" | "fail",
    "reason":     str     // human-readable summary for LLM retry prompt
}
"""

from __future__ import annotations

import ast
import json
import os
import subprocess
import sys
import tempfile
import textwrap


# ---------------------------------------------------------------------------
# 1. Any-annotation check
# ---------------------------------------------------------------------------

def _contains_any(tree: ast.AST) -> bool:
    """Return True if the AST contains Any used as a type annotation."""
    for node in ast.walk(tree):
        # bare `Any`
        if isinstance(node, ast.Name) and node.id == "Any":
            return True
        # `typing.Any`
        if isinstance(node, ast.Attribute) and node.attr == "Any":
            return True
    return False


# ---------------------------------------------------------------------------
# 2. Body-modification check
# ---------------------------------------------------------------------------

def _body_fingerprint(source: str) -> str:
    """
    Return a canonical fingerprint of all function definitions in source,
    stripping annotation nodes so we compare only logic.

    Crucially, only FunctionDef/AsyncFunctionDef nodes are compared — module-level
    import statements (e.g. `from typing import List`) are intentionally ignored.
    This prevents false positives when the annotated version adds typing imports
    that were not present in the original.
    """
    import copy

    class StripAnnotations(ast.NodeTransformer):
        def visit_arg(self, node: ast.arg) -> ast.arg:
            node = copy.copy(node)
            node.annotation = None
            return node

        def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.FunctionDef:
            node = copy.deepcopy(node)
            node.returns = None
            self.generic_visit(node)
            return node

        def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> ast.AsyncFunctionDef:
            node = copy.deepcopy(node)
            node.returns = None
            self.generic_visit(node)
            return node

    try:
        tree = ast.parse(source)
    except SyntaxError:
        return source  # unparseable; mypy check will catch the real error

    transformer = StripAnnotations()
    func_fingerprints = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            stripped = transformer.visit(copy.deepcopy(node))
            func_fingerprints.append(ast.unparse(stripped))

    # sort by function name so order of definition doesn't matter
    return "\n".join(sorted(func_fingerprints))


def _body_modified(original_src: str, annotated_src: str) -> bool:
    """Return True if any function body changed (ignoring annotation nodes and imports)."""
    return _body_fingerprint(original_src) != _body_fingerprint(annotated_src)


# ---------------------------------------------------------------------------
# 3. mypy check
# ---------------------------------------------------------------------------

def _run_mypy(source: str) -> tuple[bool, str]:
    """
    Write source to a temp file, run mypy --strict, return (passed, stderr_output).
    Uses --ignore-missing-imports so stdlib-only code doesn't fail on stub absence.
    """
    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".py", delete=False, encoding="utf-8"
    ) as f:
        f.write(source)
        tmp_path = f.name

    try:
        result = subprocess.run(
            [
                sys.executable, "-m", "mypy",
                "--strict",
                "--ignore-missing-imports",
                "--no-error-summary",
                tmp_path,
            ],
            capture_output=True,
            text=True,
            timeout=30,
        )
        passed = result.returncode == 0
        # strip the temp path from error messages so output is portable
        #errors = result.stdout.replace(tmp_path, "<code>").strip()
        errors =(result.stdout + "\n" + result.stderr).replace(tmp_path, "<code>").strip()
        return passed, errors
    except subprocess.TimeoutExpired:
        return False, "mypy timed out after 30s"
    finally:
        os.unlink(tmp_path)


# ---------------------------------------------------------------------------
# 4. Main
# ---------------------------------------------------------------------------

def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Verify type annotations harness")
    parser.add_argument("--orig-file", required=True,
                        help="Path to file containing original (unannotated) source")
    parser.add_argument("--ann-file",  required=True,
                        help="Path to file containing annotated source to verify")
    args = parser.parse_args()

    original_src  = open(args.orig_file,  encoding="utf-8").read().strip()
    annotated_src = open(args.ann_file,   encoding="utf-8").read().strip()

    result: dict = {
        "mypy_passed":   False,
        "any_used":      False,
        "body_modified": False,
        "mypy_errors":   "",
        "verdict":       "fail",
        "reason":        "",
    }

    reasons: list[str] = []

    # --- check 1: body modification ---
    if _body_modified(original_src, annotated_src):
        result["body_modified"] = True
        reasons.append(
            "The function body was modified. Only add type annotations; "
            "do not change any logic, variable names, or expressions."
        )

    # --- check 2: Any ban ---
    try:
        ann_tree = ast.parse(annotated_src)
        if _contains_any(ann_tree):
            result["any_used"] = True
            reasons.append(
                "The annotation contains 'Any'. Use concrete types only. "
                "Infer the correct type from the function body and name."
            )
    except SyntaxError as e:
        reasons.append(f"Annotated code has a syntax error: {e}")

    # --- check 3: mypy ---
    mypy_passed, mypy_errors = _run_mypy(annotated_src)
    result["mypy_passed"] = mypy_passed
    result["mypy_errors"] = mypy_errors
    if not mypy_passed:
        reasons.append(
            f"mypy --strict failed. Fix the following errors:\n{mypy_errors}"
        )

    # --- verdict ---
    if not reasons:
        result["verdict"] = "pass"
        result["reason"]  = "All checks passed."
    else:
        result["verdict"] = "fail"
        result["reason"]  = "\n\n".join(reasons)

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["verdict"] == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())
