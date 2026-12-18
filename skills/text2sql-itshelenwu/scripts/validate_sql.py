#!/usr/bin/env python3
"""
Deterministic SQL validator for text2sql skill.

Usage (argv):
    python validate_sql.py '{"schema_ddl":"CREATE TABLE ...", "sql":"SELECT ..."}'

Usage (stdin — avoids shell quoting issues):
    echo '{"schema_ddl":"CREATE TABLE ...", "sql":"SELECT ..."}' | python validate_sql.py

Prints a single fenced JSON block:
    {"ok": true|false, "error": "<sqlite error or rule violation>"}

Strategy:
1. Reject multiple statements / DDL / DML up front (cheap, no DB needed).
2. Build the schema in an in-memory SQLite DB (no data rows).
3. Run EXPLAIN <sql> — parses & resolves column names without needing data.
4. On sqlite3.Error, return its message so the LLM can fix the draft.
"""

from __future__ import annotations

import json
import re
import sqlite3
import sys
#print("ARGV:", repr(sys.argv))

# Forbidden statement types (DDL, DML, admin).
FORBIDDEN = re.compile(
    r"\b(INSERT|UPDATE|DELETE|CREATE|DROP|ALTER|ATTACH|DETACH|REPLACE|TRUNCATE|VACUUM|PRAGMA)\b",
    re.IGNORECASE,
)

# Patterns that indicate unsupported SQLite features in grading env.
UNSUPPORTED = re.compile(
    r"\b(OVER\s*\(|WITH\s+\w+\s+AS\s*\()",
    re.IGNORECASE,
)


def _emit(ok: bool, error: str = "") -> int:
    out = {"ok": bool(ok), "error": error}
    sys.stdout.write("```json\n")
    sys.stdout.write(json.dumps(out, ensure_ascii=False))
    sys.stdout.write("\n```\n")
    return 0 if ok else 1


def validate(schema_ddl: str, sql: str) -> tuple[bool, str]:
    sql_stripped = sql.strip()
    sql_no_semi = sql_stripped.rstrip(";").strip()

    if not sql_no_semi:
        return False, "empty SQL"

    # Any semicolon remaining after stripping the trailing one = multiple statements.
    if ";" in sql_no_semi:
        return False, "multiple SQL statements not allowed; use exactly one SELECT"

    if FORBIDDEN.search(sql_no_semi):
        return False, "DDL/DML/PRAGMA not allowed; use SELECT only"

    if UNSUPPORTED.search(sql_no_semi):
        return False, "window functions (OVER) and CTEs (WITH ... AS) are not allowed; rewrite without them"

    first_token = re.match(r"^\s*(\w+)", sql_no_semi)
    if not first_token or first_token.group(1).upper() != "SELECT":
        return False, f"query must begin with SELECT; got '{first_token.group(1) if first_token else '?'}'"

    con = sqlite3.connect(":memory:")
    try:
        if schema_ddl and schema_ddl.strip():
            try:
                con.executescript(schema_ddl)
            except sqlite3.Error as e:
                return False, f"schema DDL did not parse: {e}"
        try:
            con.execute(f"EXPLAIN {sql_no_semi}")
        except sqlite3.Error as e:
            return False, f"SQL did not compile: {e}"
        return True, ""
    finally:
        con.close()


def _read_payload(argv: list[str]) -> tuple[dict | None, str]:
    """Read JSON from argv[1] or stdin. Returns (payload_dict, error_str)."""
    if len(argv) >= 2:
        raw = argv[1]
    elif not sys.stdin.isatty():
        raw = sys.stdin.read().strip()
    else:
        return None, "no input: pass JSON as argv[1] or pipe via stdin"
    try:
        payload = json.loads(raw)
        if not isinstance(payload, dict):
            return None, "payload must be a JSON object"
        return payload, ""
    except json.JSONDecodeError as e:
        return None, f"JSON parse error: {e}"


def main(argv: list[str]) -> int:
    payload, err = _read_payload(argv)
    if payload is None:
        return _emit(False, err)
    ok, err = validate(
        str(payload.get("schema_ddl", "")),
        str(payload.get("sql", "")),
    )
    return _emit(ok, err)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
