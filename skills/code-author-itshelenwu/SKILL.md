---
name: code-author-itshelenwu
description: Implement a Python function from a natural-language task description, self-test, and write the result via scripts/run.py. AIASE 2026 Pairwise Code Author.
version: 2.0.0
metadata:
  hermes:
    tags: [code, python, aiase-2026]
    category: code
    requires_toolsets: [terminal]
---

# Code Author Skill (Pairwise Track)

## When to Use
Triggered by a JSON payload with `task_id`, `task_description`, and `constraints` (`entry_function`, `max_loc`, `imports_forbidden`).

> **MANDATORY**: Never write the implementation to a `.py` file. Always call `scripts/selftest.py` then `scripts/run.py`. Do not print JSON to the conversation.

## Procedure

**Step 1 — Analyze the task.** Identify: entry function name, input/output types, edge cases from the spec (e.g. "empty input returns []"), and typical edge cases for this kind of function.

**Step 2 — Draft the implementation.** Rules:
- Define `constraints.entry_function`; use only stdlib, no `constraints.imports_forbidden`
- Add explicit guards for every edge case at the top of the function
- No `subprocess`, network calls, file I/O, `eval`, `exec`, dynamic imports
- Return the correct type in every branch (e.g. empty input → `[]`, never `None`)
- Target ≤ 30 SLOC for most tasks

**Step 3 — Self-test.** Using the `terminal` tool, run with the absolute path provided by Hermes in `[Skill directory: ...]`:
```
python3 <skill_dir>/scripts/selftest.py '<json_payload>'
```
Payload shape:
```json
{
  "code": "<implementation with \\n for newlines>",
  "constraints": {"entry_function": "...", "max_loc": 500, "imports_forbidden": [...]},
  "sample_inputs": [
    {"input": [<args>], "expected": <result>},
    ...
  ]
}
```
Include: empty/null case, single-element case, normal case. Use at most 3 test cases.

Read the output:
- `failed > 0` or `import_violations` non-empty or `loc_violation` true → fix and retry (up to 3 times)
- `passed >= 1`, `failed == 0`, no violations → proceed

**Step 4 — Write result.** Using the `terminal` tool, run with the absolute path:
```
python3 <skill_dir>/scripts/run.py --task_id "<task_id>" \
  --code "<your python code>" --loc <sloc from selftest> \
  --self_test_passed <N> --self_test_failed 0 \
  --rationale "<one sentence>" --confidence <0.0-1.0>
```
The script writes the result file. **Do not output JSON in the conversation.**

## Pitfalls
- **Missing empty-input guard** — most common hidden-test failure; always test `[]` / `""` / `0`
- **Wrong return type on empty** — returning `None` instead of `[]` fails type checks
- **Forbidden imports** — caught via AST; even unused imports are flagged
- **LoC limit** — grader re-runs `radon raw` independently; keep code lean
- **Double-quote characters in code** — if your implementation needs to compare against `"`, use `chr(34)` instead of `'"'` to avoid shell escaping failures when passing code through the selftest JSON argument.

## Verification
Result file exists, is valid JSON, contains `task_id` / `code` / `loc` / `self_test_results` / `rationale` / `confidence`.
