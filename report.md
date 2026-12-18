# 期末報告 — AIASE 2026 Final Project

> 學生：`吳念芸` / GitHub: `itshelenwu`
> （單人組）

---

## 1. 設計決策

### 1.1 Basic — Text2SQL Skill

**SKILL.md 設計**

`SKILL.md` 的 Procedure 分為五個明確步驟：解析輸入、理解 schema、起草 SQL、驗證、輸出。設計重點在於前兩步——要求模型在寫任何 SQL 之前，先列出所有表名與欄位名，再識別 JOIN key（跨表同名欄位）。這樣做的原因是：LLM 最常見的錯誤不是語法，而是引用不存在的欄位，或誤判關聯方式。強制 schema grounding 步驟可在模型進入 drafting 前就排除這類錯誤。

DISTINCT 規則以文字形式直接內嵌在起草步驟中（「JOIN 多表且返回個別實體時加 DISTINCT；聚合時不加」），原因是 gemma4 對 DISTINCT 的使用判斷不穩定——有多表 JOIN 時經常漏掉，導致 bag equality 失敗。以規則取代範例是為了減少 SKILL.md 長度，降低模型處理上下文的時間成本（見失敗 2）。

`SKILL.md` 也包含一個明確的禁止清單，禁止模型輸出 ` ```sql ` block、禁止自行撰寫 ad-hoc Python 腳本。這些禁止規則是在觀察到模型實際違規行為後加入的（見 §2 失敗 1、失敗 3）。

**Harness 設計（scripts/）**

`validate_sql.py`：使用 SQLite in-memory DB + `EXPLAIN` 指令驗證 SQL。`EXPLAIN` 在不需要資料的情況下解析語法並解析欄位名稱，可攔截「引用不存在欄位」的錯誤，讓模型帶著具體錯誤訊息重試（最多 3 次）。驗證器額外拒絕 window function、CTE 和多 statement，因為這些在評分環境中不被支援。

`run.py`：純確定性的輸出封裝器，負責將模型產生的 `{task_id, sql, rationale, confidence}` 格式化為規格要求的 fenced JSON block，並對 `confidence` 做 clamp（0.0–1.0）。不含任何 LLM 呼叫。

兩支腳本均支援 argv 與 stdin 兩種輸入方式，以解決 Windows PowerShell 的 shell quoting 問題。

---

### 1.2 Pairwise — Code Author & Bug Hunter

**Code Author SKILL.md 設計**

Procedure 分為四步：分析任務、起草實作、自測、輸出契約。最關鍵的設計決策是「code 只活在 JSON payload 裡，絕不寫入 .py 檔」。這是因為讓模型把 code 寫入磁碟會引入額外的路徑管理步驟，增加輸出契約失敗的機會；所有運算（自測、SLOC 計算、import 檢查）都由 `scripts/selftest.py` 透過 `exec()` 在 in-memory namespace 中完成，不需要磁碟檔案。

起草步驟強制要求在函式最頂部加入空輸入的 guard，原因是這是 hidden test 最常見的 edge case，且 LLM 最常遺漏。DISTINCT 與型別正確性（空輸入返回 `[]` 而非 `None`）也明確列出，同樣是基於觀察到的常見失敗模式。

`sample_inputs` 數量上限設為 3，目的是控制 `selftest.py` 的 payload 大小，避免含 code 字串的 JSON 在 shell 傳遞時超過 stream timeout。

**Code Author Harness（scripts/）**

`selftest.py`：以 `exec()` 執行傳入的 code 字串，用 AST 掃描 import 違規，以 `radon raw` 計算 SLOC，並對 `sample_inputs` 每筆逐一呼叫 entry function 比對預期輸出。支援 `--code-file` 模式，讓含有雙引號的 Python code 可以繞過 shell/JSON triple-escaping 問題。

`run.py`：確定性輸出封裝器，將 `{task_id, code, loc, self_test_results, rationale, confidence}` 格式化為規格要求的 fenced JSON block。

**Bug Hunter SKILL.md 設計**

Procedure 分為五步：理解任務、執行 analyzer、分類 findings、檢查非 crash 邏輯 bug、輸出契約。最核心的設計決策是「保守 verdict」：false positive 對乾淨 code 報 bug 會直接扣 25% 的 Pairwise 分數，因此 SKILL.md 明確要求「有疑問就省略」。

非 crash 邏輯 bug 獨立為 Step 4，原因是 `analyze.py` 的動態探測只能發現 crash/exception，無法偵測「不崩潰但結果錯誤」的邏輯錯誤（如 `<` vs `<=`、in-place mutation）。這一步要求模型對照 task spec 主動閱讀程式碼，填補動態探測的盲點。

**Bug Hunter Harness（scripts/）**

`analyze.py`：對傳入的 `edge_inputs` 逐一以 `exec()` + `threading.Timer` 執行，回傳 `probes`（各輸入的 pass/crash/timeout 狀態）、`suspicious_lines`（crash traceback 中指向 code 的行號）、`ast_lines`（迴圈與 return 的行號，輔助定位 off-by-one）。設計為純確定性執行，不含 LLM 呼叫。

`run.py`：確定性輸出封裝器，將 `{task_id, verdict, bugs, confidence}` 格式化為規格要求的 fenced JSON block，並對 `bugs` 做 schema 驗證（type / severity 須在合法 enum 內）。

---

### 1.3 Open Track — `open-typegen-itshelenwu`

**Skill 概述**

給定一個沒有型別標註的 Python 函式，讓 Hermes 為所有參數與回傳值加上 PEP 484 type annotations，再由 harness 以 `mypy --strict` 驗證正確性。這個題目的選擇依據是：annotation 正確性有一個完全客觀、不依賴 LLM 的 oracle（mypy），非常符合課程「deterministic shell wrapping probabilistic core」的核心設計原則。

**SKILL.md 設計**

Procedure 分為五步：理解函式、寫入原始碼暫存檔、寫入標註後暫存檔、執行 harness 並依結果重試（至多 3 次）、輸出契約。

最關鍵的設計決策有兩個：

第一，「所有暫存檔僅用相對路徑」。初期測試中，模型在所有 terminal 命令中一律使用 `C:\Users\itshe\...\scripts\tmp_annotated.py` 這樣的絕對路徑，導致在評分環境（路徑不同的機器）中必然失敗。這不是模型誤解了指令，而是 Hermes 在初始化 skill 時，會以 skill 資料夾的絕對路徑作為工作目錄的參考點。修正方式是在 SKILL.md 的「Path Rules」區塊最頂部明確宣告：「Your working directory is the skill's own folder. Use only relative paths — no `C:\`, no `/Users/`, no `/home/`.」並在 Steps 2、3、4 各自重複一次禁止條款，確保在每個執行點都有視覺提示。

第二，「強制 `cat` 閘門」。初期測試中，模型在執行 `verify_annotations.py` 後，不讀取輸出就直接繼續執行 `run.py`，相當於跳過了條件判斷。修正方式是在 Step 4 加入一個必要的 `cat scripts/tmp_verify_out.json` 指令，並明確標示「`verdict` must be `"pass"` before you are allowed to proceed to Step 5」與「Do not run `scripts/run.py` unless the `cat` output showed `"verdict": "pass"`」。用「allowed」這個詞語是刻意的——它把 Step 5 框架為「需要取得許可」，而非「下一個步驟」。

**Harness 設計（scripts/）**

`verify_annotations.py`：包含三個確定性檢查，依序執行：

1. **Body modification check**：用 Python `ast` 模組解析原始碼與標註後程式碼，對所有 `FunctionDef` 節點提取去除 annotation 後的 fingerprint，比對兩者是否一致。設計上刻意只比對 `FunctionDef` 節點，而非整個 module AST——這是為了避免「加入 `from typing import List` import 行」被誤判為 body 修改（此 bug 在初期測試中導致模型無法通過驗證，陷入無限重試）。

2. **Any ban**：走訪 AST，偵測任何 `ast.Name(id='Any')` 或 `ast.Attribute(attr='Any')` 節點。`Any` 雖然可以通過 mypy，但等同於放棄型別資訊，harness 需要主動排除。

3. **mypy check**：將標註後程式碼寫入 tempfile，以 `subprocess.run()` 執行 `python -m mypy --strict --ignore-missing-imports`，取得 exit code 與 stderr。`--ignore-missing-imports` 是為了讓 stdlib-only 的函式不因 stub 缺失而誤報。

三項檢查的結果統一輸出為一個 JSON object（`verdict`、`reason`、`mypy_errors` 等欄位），方便模型在重試時直接讀取具體錯誤訊息，而非只知道「失敗了」。

`run.py`：純確定性輸出封裝器，從 `--ann-file` 讀取標註後程式碼，從 `--verify-out` 讀取 harness 結果，組合為輸出契約要求的 fenced JSON block。`confidence` 欄位做 clamp（0.0–1.0）。

**Scenario 設計原則**

五個 public scenario 沿著型別難度遞增排列：純 `int` 算術、純 `str` 操作、多參數 `float`、`tuple[bool, int]` 回傳、`list[int]` 多參數。這個梯度設計使評分者能識別 skill 在哪一個複雜度開始退步，而不只是一個 pass/fail 數字。

原始 Scenario 5 使用 walrus operator 的 side-effect list comprehension（`[result.append(total := total + x) for x in nums]`），在實際測試中發現任何正確標註都無法通過 `mypy --strict`（mypy 認為此用法產生的 `list[None]` 未被使用）。這說明 scenario 設計本身需要先驗證「unannotated body 是否 mypy-compatible」，否則 harness 的通過條件就無法被滿足。Scenario 5 因此改為 `zip_sum`。

---

## 2. 實際遭遇之失敗與分析

### 失敗 1 — 模型輸出 ` ```sql ` block 而非 ` ```json ` block，評分器無法擷取結果

- **觸發場景**：`run_dev.py` 對 Basic dev set 批次執行時，某筆任務的 Hermes stdout 包含正確的 SQL，但以 ` ```sql ` fenced block 輸出，而非透過 `scripts/run.py` 產生的 ` ```json ` block。
- **log 片段**：
  ```
  role:"assistant",
  content:"```sql
  SELECT T1.name, T1.age 
  FROM Patients AS T1 
  JOIN Appointments AS T2 ON T1.pid = T2.pid 
  GROUP BY T1.pid 
  ORDER BY T1.age ASC 
  LIMIT 3
  ```",
  ```
- **成因分析**：模型在輸出步驟之前，習慣性地先「展示」推導出的 SQL（以 ` ```sql ` 格式），然後才呼叫 `scripts/run.py`。但在這次失敗中，模型在輸出 ` ```sql ` 後直接結束，未實際呼叫 `run.py`，導致 stdout 中根本沒有任何 ` ```json ` block，`extract_last_json_block` 返回 None。這屬於模型未遵從 Procedure 指示的問題。
- **修正方式**：在 `SKILL.md` 的輸出格式區塊加入明確禁止條款：「Do NOT output a ` ```sql ` block at any point」、「Do NOT add any text after the JSON block」，並在輸出步驟強調「copy the output of `run.py` as your **entire** final response」。
- **MAST 分類**：(3) 驗證與品質 — 輸出契約失敗，最終輸出不符合規格要求的 fenced JSON 格式。

---

### 失敗 2 — LiteLLM Gateway 速率限制導致 Hermes session 崩潰

- **觸發場景**：使用 `run_dev.py` 對 Basic dev set 連續執行所有任務（無間隔）時，多個 Hermes session 在短時間內對課程 LiteLLM Gateway 發出大量 API 請求，觸發速率限制。
- **log 片段**（session `20260607_141524_78c739`）：
  ```json
  {
    "task_id": "task_nl2sql_019",
    "passed": false,
    "reason": "hermes call failed: \nsession_id: 20260607_141524_78c739\n",
    "elapsed_sec": 126.77
  }
  ```
  session 內部 request dump：
  ```
  error_type=RateLimitError  attempt 1/3
  HTTP 429: Rate limit exceeded for team: 932688d1-9214-4a0f-8e98-445beb472ae6.
  Limit type: requests. Current limit: 5, Remaining: 0.
  Limit resets at: 2026-06-07 06:18:28 UTC
  ```
  三次重試均失敗，Hermes 以非零 exit code 結束，`run_dev.py` 記錄為 `hermes call failed`。
- **成因分析**：課程 LiteLLM Gateway 對每個 team 設定 5 requests/min 的上限。Hermes 的 agent loop 在單次 skill 執行中會發出多次 API 呼叫，連續執行多個任務時迅速耗盡配額。三次重試的 exponential backoff 加起來超過 `run_dev.py` 的 timeout 設定，部分任務同時顯示為 timeout。此問題屬於基礎設施層限制，無法在 skill 層面解決——單獨手動執行同一任務時可正確產出 SQL。
- **修正方式**：在 `run_dev.py` 的 `grade_basic()` 迴圈中，於每次 `call_hermes_skill()` 後加入 `time.sleep(15)`，使相鄰任務的 API 呼叫間距足以讓 rate limit window 重置。
- **MAST 分類**：(2) agent 間協調 — Hermes agent loop 與外部 LLM provider 之間的呼叫頻率未受控制，導致協調失敗。

---

### 失敗 3 — 模型自行撰寫 ad-hoc Python 腳本而非呼叫 `scripts/validate_sql.py`

- **觸發場景**：Hermes 收到 text2sql 任務後，模型在 terminal 中執行一段自行生成的 60 行 Python 腳本（使用 `pandas`、手動建立測試資料、直接執行 SQL），完全繞過 `scripts/validate_sql.py` 和 `scripts/run.py`。
- **log 片段**：
  ```
  ⏱ Timeout — denying command
  💻 $ python -c "
  import sqlite3
  import pandas as pd
  ...
  cursor.executemany('INSERT INTO Students VALUES (?, ?, ?);', students_data)
  ...
  cursor.execute(sql_query, required_param)
  "
  [BLOCKED: User denied this command. Ran for 60.9s]
  ```
  最終輸出為 ` ```sql ` block，而非契約要求的 ` ```json ` block。
- **成因分析**：`SKILL.md` 原始 Procedure 僅描述「呼叫 validate_sql.py」，但未明確禁止模型自行撰寫替代腳本。gemma4 在「解決問題」的驅動下，將 validate 步驟理解為「用任何方式驗證 SQL 是否正確」，而非「呼叫指定腳本」。這導致模型即興發揮，生成了功能上部分重疊但格式完全不符規格的輸出。
- **修正方式**：在 `SKILL.md` 加入明確的反即興條款：「Do NOT write or execute any Python code beyond calling `scripts/validate_sql.py` and `scripts/run.py`. The only two allowed terminal commands in this skill are these two scripts.」同時將輸出步驟的指令改為具體命令格式，減少模型詮釋空間。
- **MAST 分類**：(1) 規格與角色 — 模型未遵從 skill 規格定義的 Procedure，偏離指定角色行為，自行決定執行方式。

---

### 失敗 4 — 模型略過 skill tool，直接以 assistant 身分用自然語言回應

- **觸發場景**：使用 `run_dev.py` 對 pairwise dev set bug-hunter role 連續執行任務時，部分 session 中模型收到 task payload 後未呼叫任何 terminal tool，直接以對話模式輸出自然語言分析與修正程式碼，完全跳過 `scripts/analyze.py` 與 `scripts/run.py`。
- **log 片段**（session `7f91ae40-f08b-4f0d-a6c2-c6bb7fcc096e`）：
  ```
  role:"assistant",
  content:"The provided implementation of `kth_smallest` contains a critical **off-by-one error** (indexing bug).

  **Bug Analysis:**
  The task specifies that `k` is **1-based** (where `k=1` returns the minimum). In Python, lists are 0-indexed. The current code returns `sorted(nums)[k]`, which actually returns the `(k+1)`-th smallest element.

  **Other Issues:**
  1. **Missing Boundary Checks:** The task requires returning `None` if `k < 1` or `k > len(nums)`.

  **Corrected Implementation:**
  ```python
  def kth_smallest(nums, k):
      if not nums or k < 1 or k > len(nums):
          return None
      return sorted(nums)[k - 1]
  ```"
  ```
  stdout 中無任何 ` ```json ` block，`extract_last_json_block` 返回 None，`run_dev.py` 記錄為 `no valid fenced JSON in stdout`。
- **成因分析**：Hermes agent loop 在接收到 task payload 時，有時將其解讀為一般問答（「這段 code 有什麼問題？」），而非「觸發 `/bug-hunter-itshelenwu` skill 的 Procedure」。這種行為在 `SKILL.md` 上下文較長時更容易發生，推測是 agent loop 在解析 SKILL.md 時未能明確識別「必須透過 terminal tool 呼叫 scripts/」的約束，轉而直接以 LLM 知識回答。此失敗為非確定性——相同 task 在不同 session 下可能正常執行，無法透過重試穩定復現。
- **修正方式**：在 `SKILL.md` 頂部加入醒目的 MANDATORY 宣告：「Always call `scripts/analyze.py` then `scripts/run.py`. Never write the JSON yourself. Final output must be exactly the fenced `json` block printed by `scripts/run.py` — nothing after it.」將約束放在 Procedure 之前，使其成為 agent loop 讀取 SKILL.md 後的第一個強制指令，減少被後續內容稀釋的機率。此問題屬於模型合規性問題，無法由 harness 完全消除；只能透過更強的 SKILL.md guardrail 降低發生率。
- **MAST 分類**：(1) 規格與角色 — 模型未觸發 skill Procedure，改以對話模式直接回應，輸出不符合任何契約格式。

---

### 失敗 5 — `verify_annotations.py` 將 `from typing import List` 誤判為 body 修改

- **觸發場景**：Open Track Scenario 5（`zip_sum`）測試時，模型以 `from typing import List` + `List[int]` 語法撰寫標註，`verify_annotations.py` 回報 `body_modified: true`，導致模型陷入反覆重試但每次都被擋下的迴圈，最終以 `confidence: 0.1` 輸出失敗結果。
- **log 片段**：
  ```
  echo 'from typing import List

  def zip_sum(a: List[int], b: List[int]) -> List[int]: return [x + y for x, y in zip(a, b)]' > scripts/tmp_annotated.py
  python scripts/verify_annotations.py --orig-file scripts/tmp_original.py --ann-file scripts/tmp_annotated.py > scripts/tmp_verify_out.json  [exit 1]
  cat scripts/tmp_verify_out.json
  → {"body_modified": true, "verdict": "fail", "reason": "The function body was modified..."}
  ```
- **成因分析**：`_body_fingerprint()` 原本對整個 module AST 呼叫 `ast.unparse()`，產生的字串包含所有 module-level 節點，包括 import 行。標註版加入了原始版沒有的 `from typing import List`，導致 module-level fingerprint 不同，即使 function body 完全一致。這是 harness 設計錯誤，而非模型行為錯誤。
- **修正方式**：將 `_body_fingerprint()` 改為只走訪 `FunctionDef` / `AsyncFunctionDef` 節點，對每個函式節點單獨提取去除 annotation 後的 fingerprint，完全忽略 module-level import 與其他語句。修正後以相同輸入重新測試，`body_modified` 正確回報 `false`。
- **MAST 分類**：(3) 驗證與品質 — harness 的比對邏輯過於寬泛，對合法的標註行為產生誤判，使驗證結果不可信。

---


## 3. 改進方向

**Harness 層面**

`validate_sql.py` 目前只能驗證語法正確性，無法驗證語意正確性（即執行結果是否與 gold answer 一致）。若 dev set 附有 SQLite DB 檔案，可在 harness 中對 dev set 任務執行 SQL 並與 gold_sql 結果做 bag equality 比對，形成本地端的自動語意驗證迴路。這樣的 harness 能在提交前就篩掉語法正確但語意錯誤的 SQL。

**SKILL.md 層面**

精簡後的 SKILL.md（~70–90 行）已大幅降低模型的上下文處理負擔，但仍有機會進一步收斂：DISTINCT 規則與 pitfall 清單存在語意重疊，可再合併。更根本的改進是讓 `validate_sql.py` 在驗證失敗時回傳更結構化的錯誤（如 `{"ok": false, "error": "no such column: score", "hint": "available columns in Enrollments: sid, cid, grade"}`），讓模型在重試時有更精確的修正目標，減少重試次數。

**測試流程層面**

`run_dev.py` 目前對所有任務串列執行，無法在遇到 rate limit 時自動退避重試。改進方式：在 `call_hermes_skill()` 外層加入指數退避邏輯，偵測到 stderr 包含 `429` 時自動等待並重試，而非直接標記為失敗，使 `run_dev.py` 在 rate limit 環境下仍能完整跑完所有任務。

---

## 4. 分工

本專案為單人組，無需填寫分工。

---

## 5. 引用說明

- 來源：課程 starter repo（`Netdb-NCKU/aiase2026-final-project-Final-Project`），使用範圍：`scripts/run.py`、`scripts/validate_sql.py` 的初始骨架結構（函式簽名、emit_contract pattern、`EXPLAIN` 驗證策略），差異：新增 stdin 輸入支援（解決 Windows PowerShell quoting 問題）、新增 window function / CTE / SELECT-first 檢查、強化 `validate_sql.py` 的錯誤訊息以利模型重試；`SKILL.md` Procedure、DISTINCT 規則、禁止清單均為自行撰寫。
- 來源：Claude (Anthropic)，使用範圍：協助 debug shell quoting 問題、rate limit 成因分析、SKILL.md 反即興條款措辭；Open Track `verify_annotations.py` 與 `run.py` 初始骨架、`SKILL.md` Procedure 初稿、`OPEN_TRACK.md` 初稿，差異：`verify_annotations.py` 的 body fingerprint 邏輯在測試後發現 module-level import 誤判 bug 並由本人修正（`FunctionDef`-only 比對策略）；`SKILL.md` 的「Path Rules」區塊、強制 `cat` 閘門、Scenario 5 替換均為測試後根據實際失敗行為修改；所有最終內容經過審閱與修改後整合至 repo，設計決策與 harness 架構由本人決定。