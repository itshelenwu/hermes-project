---
name: text2sql-itshelenwu
description: Convert a natural-language question + SQLite schema into a verified read-only SQL query. AIASE 2026 Basic Track.
version: 2.0.0
metadata:
  hermes:
    tags: [sql, text2sql, data, aiase-2026]
    category: data
    requires_toolsets: [terminal]
---

# Text2SQL Skill

## When to Use
Triggered by a JSON payload with `task_id`, `question`, `db_schema`, `dialect`.

> **MANDATORY**: Never respond with SQL directly. Always call `scripts/validate_sql.py` first, then `scripts/run.py`. Do not print JSON to the conversation.

## Procedure

**Step 1 — Parse input.** Extract `task_id`, `question`, `db_schema`, `dialect` from the payload.

**Step 2 — Understand the schema.** List every table and column from the DDL. Identify join keys (columns with matching names across tables). Only reference columns that exist.

**Step 3 — Draft SQL.** Rules:
- `SELECT` only — no `INSERT`, `UPDATE`, `DELETE`, `CREATE`, `DROP`, `ALTER`.
- Single statement — no `;`-separated multiples.
- No window functions (`OVER`), no `WITH`/CTE, no recursive queries.
- Use `DISTINCT` when joining tables and returning individual entities ("list X who..."). Skip `DISTINCT` for aggregates (`COUNT`, `SUM`, etc.).
- String literals use single quotes (`'Wang'`), not double quotes.

**Step 4 — Validate.** Using the `terminal` tool, run with the absolute path provided by Hermes in `[Skill directory: ...]`:
```
python3 <skill_dir>/scripts/validate_sql.py "{\"schema_ddl\":\"<db_schema>\",\"sql\":\"<draft sql>\"}"
```
Returns `{"ok": true}` or `{"ok": false, "error": "..."}`. On failure, fix and retry up to 3 times. After 3 failures, proceed with best draft and set `confidence` to 0.1.

Common fixes:
- `"no such column"` → recheck schema, use correct column name
- `"multiple statements"` → remove extra semicolons
- `"DDL/DML not allowed"` → rewrite as SELECT

**Step 5 — Write result.** Using the `terminal` tool, run with the absolute path:
```
python3 <skill_dir>/scripts/run.py --task_id "<task_id>" --sql "<validated sql>" --rationale "<brief>" --confidence <0.0-1.0>
```
The script writes the result file. **Do not output JSON in the conversation.**

Confidence scale: `0.85–1.0` clean pass · `0.6–0.84` complex/ambiguous · `0.3–0.59` needed retries · `0.0–0.29` still failing after 3 retries.

## Pitfalls
- **Missing DISTINCT on a JOIN** → duplicate rows → bag equality fail
- **Invented column name** → caught by `validate_sql.py`; re-read the schema
- **Window function or CTE** → not supported; rewrite without `OVER()` or `WITH`
- **Wrong `task_id`** → pass the exact input `task_id` to `scripts/run.py`

## Verification
Result file exists, is valid JSON, `task_id` matches input, `sql` is non-empty, `confidence` in 0..1.


