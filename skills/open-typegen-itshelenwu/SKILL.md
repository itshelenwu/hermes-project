---
name: open-typegen-itshelenwu
description: Given a self-contained untyped Python function, add PEP 484 type annotations to all parameters and the return value, verify with mypy --strict, and write the result via scripts/run.py.
version: 2.0.0
metadata:
  hermes:
    tags: [python, types, annotations, mypy, static-analysis]
    category: code
    requires_toolsets: [terminal]
---

# Python Type Annotation Generator

## When to Use

Trigger when the input JSON contains:
- `task_id`: a string identifier
- `code`: a single self-contained Python function with no existing type annotations

## Path Rules (read before anything else)

Hermes provides the skill's absolute directory in `[Skill directory: ...]` at the start of each session. Use that value as `<skill_dir>` throughout this procedure.

- All script invocations use `python3 <skill_dir>/scripts/<script>.py`
- All temp files use `<skill_dir>/scripts/tmp_*.py`
- **Never use a relative path** — Hermes runs from repo root, so `scripts/foo.py` will not resolve correctly.

## Procedure

### Step 1 — Understand the function

Read the `code` field carefully. Identify:
- The name and purpose of the function
- What type each parameter must be for the function body to execute correctly
- What type the return value is based on the return statement(s)

Do not modify the function body. Only add annotations.

### Step 2 — Write the original to a temp file

Write the original `code` exactly as received (no changes) to `<skill_dir>/scripts/tmp_original.py` using the `terminal` tool.

### Step 3 — Write the annotated version

Produce an annotated version of the function. Rules:
- Add a PEP 484 type annotation to every parameter: `param: Type`
- Add a return type annotation: `-> Type`
- Use only concrete types. **Do not use `Any` under any circumstances.**
- Allowed types: `int`, `float`, `str`, `bool`, `bytes`, `list[T]`, `tuple[T, ...]`,
  `dict[K, V]`, `set[T]`, `frozenset[T]`, `None`, `Optional[T]`, `Union[T, U]`
- For `Optional`, `Union`: import from `typing` if needed, or use lowercase built-in forms for Python 3.9+
- Do not change the function name, parameter names, body logic, or any expressions
- Do not add docstrings, comments, or any other content beyond the annotations

Write the annotated function to `<skill_dir>/scripts/tmp_annotated.py` using the `terminal` tool.

### Step 4 — Run the verification harness

Using the `terminal` tool:
```
python3 <skill_dir>/scripts/verify_annotations.py \
    --orig-file <skill_dir>/scripts/tmp_original.py \
    --ann-file  <skill_dir>/scripts/tmp_annotated.py > <skill_dir>/scripts/tmp_verify_out.json
```

Then read the output:
```
cat <skill_dir>/scripts/tmp_verify_out.json
```

**If `verdict` is `"fail"`:**
- `any_used` is true → replace all `Any` with concrete inferred types
- `mypy_passed` is false → read `mypy_errors` and correct annotations accordingly
- `body_modified` is true → re-write `<skill_dir>/scripts/tmp_original.py` exactly as received, then re-write `<skill_dir>/scripts/tmp_annotated.py` with only annotation changes
- Overwrite `<skill_dir>/scripts/tmp_annotated.py` with the corrected version and re-run from the top of this step
- Retry at most **3 times** total. If still failing, proceed to Step 5 with confidence 0.1

**`verdict` must be `"pass"` before proceeding to Step 5. Do not run `scripts/run.py` unless `cat` showed `"verdict": "pass"`.**

### Step 5 — Write result

Using the `terminal` tool:
```
python3 <skill_dir>/scripts/run.py \
    --task-id    <task_id from input> \
    --ann-file   <skill_dir>/scripts/tmp_annotated.py \
    --verify-out <skill_dir>/scripts/tmp_verify_out.json \
    --confidence <0.0-1.0>
```

The script writes the result file. **Do not output JSON in the conversation.**

## Pitfalls

- **Always use absolute paths** via `<skill_dir>` — relative paths fail when Hermes runs from repo root
- **Do not assume the verification verdict** — always run `verify_annotations.py` and read its output
- **Do not use `Any`** — it passes mypy but fails the Any-ban check in the harness
- **Do not modify the function body** — the harness compares AST structure

## Verification

Result file exists, is valid JSON, contains `task_id` / `annotated_code` / `mypy_passed` / `any_used` / `confidence`.
The skill is considered successful if `mypy_passed` is true and `any_used` is false.