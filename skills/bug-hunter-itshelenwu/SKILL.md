---
name: bug-hunter-itshelenwu
description: Audit a Python function for bugs against its task description, emit a structured bug report. AIASE 2026 Pairwise Bug Hunter.
version: 2.0.0
metadata:
  hermes:
    tags: [code, audit, aiase-2026]
    category: code
    requires_toolsets: [terminal]
---

# Bug Hunter Skill (Pairwise Track)

## When to Use
Triggered by a JSON payload with `task_id`, `code` (Python source), and `task_description`.

> **MANDATORY**: Always call `scripts/analyze.py` then `scripts/run.py`. Never write the JSON yourself. Do not print JSON to the conversation.

## Procedure

**Step 1 — Understand the task.** Find the `def` line to identify the entry function. Read `task_description` for expected inputs/outputs and explicit guarantees (e.g. "empty input returns []").

**Step 2 — Run the analyzer.** Using the `terminal` tool, run with the absolute path provided by Hermes in `[Skill directory: ...]`:
```
python3 <skill_dir>/scripts/analyze.py '<json_payload>'
```
Payload shape:
```json
{
  "code": "<code field from input>",
  "entry_function": "<name from Step 1>",
  "edge_inputs": [
    {"input": [<args>], "label": "<description>"},
    ...
  ]
}
```
Always include: empty/null case, single-element case, normal case. Use at most 3 inputs if timeouts occur.

Read the output: `probes` (crashes/passes), `suspicious_lines`, `ast_lines`.

**Step 3 — Classify findings.** For each crash or suspicious signal:

- **Real bug?** Crash on input the spec guarantees → bug. Crash on input spec never mentions → ignore. Wrong result (no crash) → bug.
- **Type:** `off_by_one` · `null_deref` · `type_error` · `logic_error` · `edge_case` · `api_misuse` · `inefficient` · `unhandled_input`
- **Severity:** `critical` = fails on any normal input · `high` = fails on common inputs · `medium` = fails only on edge inputs · `low` = correct but style/efficiency issue
- **When in doubt, omit.** False positives on clean code cost 25% of your grade.

**Step 4 — Check non-crash logic bugs.** Even if no probes crashed, scan for:
- Wrong comparison (`<` vs `<=`) causing incorrect results on boundary inputs
- Missing spec-guaranteed return (e.g. "empty returns []")
- In-place mutation when spec implies returning a new structure
- `set()` or dedup logic when spec requires duplicates to count

**Step 5 — Write result.** Using the `terminal` tool, run with the absolute path:
```
python3 <skill_dir>/scripts/run.py --task_id "<task_id>" \
  --verdict "buggy" --confidence 0.75 \
  --bugs '[{"line_start":4,"line_end":4,"severity":"high","type":"edge_case","description":"...","suggested_fix":"..."}]'
```
Use `--verdict "clean" --bugs '[]'` when no real bugs found. The script writes the result file. **Do not output JSON in the conversation.**

## Pitfalls
- **Over-reporting** — false positives cost 25% of grade; if unsure, verdict is `"clean"`
- **Under-reporting** — always reporting clean gives 0% recall
- **Wrong severity** — crash only on empty input is `medium`, not `critical`
- **Wrong function** — if code implements a completely different function than described, that's a `critical` `logic_error` spanning the whole body

## Verification
Result file exists, is valid JSON, contains `task_id` / `verdict` / `bugs` (array) / `confidence`.