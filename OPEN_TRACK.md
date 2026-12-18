<!--
   Open Track 宣告 — 七個 heading 請照抄,順序也別動。
   合規判定會自動解析這七節;少一節就 fail gate。
   詳細要求見規格書 §2.4 與 §4.3。
-->

## 1. Skill 簡介

Given a self-contained, untyped Python function, generate PEP 484 type annotations for all parameters and the return value, then verify correctness by running `mypy --strict` and confirming no `Any` annotations were used.

## 2. Skill 名稱與目錄

`skills/open-typegen-itshelenwu/`

## 3. 呼叫方式

**Slash command:**

```
/open-typegen-itshelenwu
```

**輸入 JSON 範例:**

```json
{
  "task_id": "open_typegen_001",
  "code": "def add(x, y):\n    return x + y"
}
```

The `code` field must contain a single self-contained Python function with no external imports. The function must have no existing type annotations (fully untyped input).

**輸出 JSON 範例(此即輸出 schema):**

```json
{
  "task_id": "open_typegen_001",
  "annotated_code": "def add(x: int, y: int) -> int:\n    return x + y",
  "mypy_passed": true,
  "any_used": false,
  "confidence": 0.95
}
```

Required output fields:
- `task_id`: string, must equal input `task_id`
- `annotated_code`: string, the full function source with PEP 484 annotations added
- `mypy_passed`: boolean, whether `mypy --strict` exited 0 on `annotated_code`
- `any_used`: boolean, whether `Any` appears anywhere in the annotations (must be `false` to pass)
- `confidence`: number, 0.0 to 1.0

## 4. 自定 Verifiable Scenario

**Scenarios:**

- Scenario 1: Annotate `def add(x, y): return x + y`
  - Expected: `(int, int) -> int` or `(float, float) -> float`
  - Pass condition: mypy --strict exits 0, no `Any` in output

- Scenario 2: Annotate `def first_word(s): return s.split()[0]`
  - Expected: `(str) -> str`
  - Pass condition: mypy --strict exits 0, no `Any` in output

- Scenario 3: Annotate `def clamp(val, lo, hi): return max(lo, min(hi, val))`
  - Expected: `(float, float, float) -> float`
  - Pass condition: mypy --strict exits 0, no `Any` in output

- Scenario 4: Annotate a multi-return function:
  `def split_sign(n): return (True, n) if n >= 0 else (False, -n)`
  - Expected: `(int) -> tuple[bool, int]`
  - Pass condition: mypy --strict exits 0, no `Any` in output

- Scenario 5: Annotate a list-processing function:
  `def zip_sum(a, b): return [x + y for x, y in zip(a, b)]`
  - Expected: `(list[int], list[int]) -> list[int]`
  - Pass condition: mypy --strict exits 0, no `Any` in output

**Metric:**

The evaluator runs `scripts/verify_annotations.py` on the `annotated_code` field, which performs two deterministic checks:

1. **mypy check:** writes `annotated_code` to a temp file, runs `mypy --strict --ignore-missing-imports <tempfile>`, checks exit code is 0.
2. **Any ban:** parses `annotated_code` with Python's `ast` module and walks the AST for any `ast.Name` node with `id == "Any"` or `ast.Attribute` node with `attr == "Any"`. Presence of `Any` = automatic fail.

Score per scenario = 1 if both checks pass, 0 otherwise. Final score = `passed_scenarios / total_scenarios`.

**為何不可 gameable:**

- The hidden set uses novel functions not in this document; hardcoded outputs fail immediately.
- Staff perturbation changes variable names, operands, and return structures while preserving the function's type contract — a skill relying on string matching rather than semantic annotation will fail.
- The `Any` ban closes the trivial cheat where the LLM annotates everything as `Any` (which passes mypy but is semantically meaningless).
- mypy is a deterministic third-party tool — its verdict cannot be influenced by the skill's prompt design, only by the correctness of the annotations.
- The input functions are self-contained (no imports), so there is no dependency on external stub availability.

## 5. 預期失敗模式

- **失敗 1 — LLM outputs `Any` as a shortcut (MAST: 驗證與品質控制):**
  Trigger: the LLM is uncertain about a type and falls back to `Any` rather than reasoning through the function body.
  Handling: `scripts/verify_annotations.py` detects `Any` via AST walk and returns a structured error message. `SKILL.md` instructs the agent to feed this error back to the LLM with an explicit prohibition on `Any` and retry up to 3 times.

- **失敗 2 — mypy rejects the generated annotation (MAST: 驗證與品質控制):**
  Trigger: LLM generates syntactically valid Python but semantically incorrect annotations (e.g., `-> list` instead of `-> list[int]` under `--strict`, or mismatched parameter count).
  Handling: `scripts/verify_annotations.py` captures mypy's stderr and returns it as a structured field. `SKILL.md` instructs the agent to include the full mypy error in the retry prompt so the LLM can self-correct.

- **失敗 3 — LLM modifies function body instead of only adding annotations (MAST: 規格與角色):**
  Trigger: the LLM rewrites the function logic while adding annotations, changing semantics.
  Handling: `scripts/verify_annotations.py` uses `ast` to verify that the function body (excluding the annotation nodes) is structurally identical to the original. If a diff is detected, the skill returns `mypy_passed: false` with reason `"body_modified"` and retries.

- **失敗 4 — Scenario with mypy-incompatible body (MAST: 規格與角色):**
  Trigger: The original Scenario 5 used a walrus operator inside a list comprehension for side effects ([result.append(total := total + x) for x in nums]), producing an unused list[None] that mypy --strict rejects regardless of annotations. No correct annotation exists that passes the harness. 
  Fix: replaced with zip_sum whose body is mypy-clean. 
  Lesson: scenario design must verify that the unannotated function body is itself mypy-compatible before adding it to the test set.

## 6. 互動對象

This skill is standalone — it takes a single untyped function as input and returns the annotated version. It does not interact with any other skill.

The skill uses Hermes's built-in `terminal` toolset to execute `scripts/verify_annotations.py` as a subprocess. No MCP server or external service is required. All verification logic is self-contained within `scripts/`.

## 7. Token Budget 估算

All scenarios use short, self-contained functions. Input tokens include the function source, the SKILL.md procedure context, and any retry error feedback. Output tokens are the annotated function plus structured JSON fields.

| Scenario | 預估 input tokens | 預估 output tokens | 預估 total |
|---|---:|---:|---:|
| Scenario 1 (add) | ~800 | ~200 | ~1,000 |
| Scenario 2 (first_word) | ~800 | ~200 | ~1,000 |
| Scenario 3 (clamp) | ~850 | ~250 | ~1,100 |
| Scenario 4 (split_sign) | ~900 | ~300 | ~1,200 |
| Scenario 5 (running_sum) | ~1,000 | ~350 | ~1,350 |

With up to 3 retries per scenario in the worst case, maximum total per scenario is approximately 4,000 tokens. Well under the 50k threshold.
