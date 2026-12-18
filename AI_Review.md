# AIASE 2026 期末專案 — AI 評閱回饋

**GitHub ID:** `itshelenwu`

## 成績摘要

| 軌道 | 分數 |
|---|---|
| Basic Track(text2sql) | 29.0 / 30 |
| Pairwise Track(角色:Code Author) | 2.5 / 10 |
| Open Track(設計 40% + 執行 60%) | 77.0 / 100 |
| 基礎加分(nano 第二參考) | 29.0 / 30 |
| Pairwise 加分(nano CA) | 2.5 / 10 |
| **Project 總分** | **72.67** |

- 額外榮譽 / 加分:Open 對抗穩健(輸入重排答案不變)
- 評分重試次數:Basic **0 次**(一次到位);Pairwise 採統一重試政策(no-result 重試 1 次、flaky 受害者重評取最佳),未逐人記錄次數。

## Open Track 計分明細(透明拆解)

Open 總分 = **設計審查 × 40% + 實跑驗證(60 分制)** = **77.0 / 100**

**① 設計審查(占 40 分)= 32.0 分**(LLM 閱讀你的 skill 評分:80.0/100)

- **可驗證性:9/10** — 驗證流程完全確定性：`verify_annotations.py` 以 `mypy --strict` 的 exit code 及 AST walk 的 `Any` 偵測為判準，兩者皆為客觀二元結果，不依賴 LLM 判斷。Gold pass condition 明確寫於 OPEN_TRACK.md §4，且指令稿已實作 `_body_modified`、`_contains_any`、`_run_mypy` 三個獨立函式。
- **完整與清晰:8/10** — OPEN_TRACK.md 涵蓋 7 節完整，SKILL.md 涵蓋步驟流程、重試邏輯（最多 3 次）、路徑規則、pitfalls；`run.py` 與 `verify_annotations.py` 兩個腳本均已提供且有完整 CLI 介面。唯一缺口：沒有提供具體 gold 輸出檔案（如 `gold/` 目錄），評分腳本批次比對 5 個 scenario 的自動化入口點亦未見。
- **方法正確性:8/10** — `verify_annotations.py` 的 `_body_fingerprint` 設計正確，以 `StripAnnotations` 移除 annotation 節點後做字串比對，且排除 import 差異以避免誤判；`_run_mypy` 使用 `sys.executable -m mypy` 確保同環境執行，`tempfile` 自動清除。`run.py` 以原子性 `.tmp` → `os.replace` 寫出結果，設計正確。Scenario 5 walrus operator 的潛在問題已在 OPEN_TRACK.md §5「失敗 4」自我揭露並修正，顯示作者有實際測試過。
- **失敗模式/穩健:7/10** — mypy timeout 設為 30s，TimeoutExpired 有捕捉；SyntaxError 在 `_contains_any` 呼叫前有 try/except。但 `_body_fingerprint` 在 `SyntaxError` 時 fallback 回傳原始 source 字串，而後者可能因縮排差異造成誤判 body_modified；此外 `run.py` 沒有捕捉 `ann_file` 不存在或 `verify-out` JSON 格式錯誤的例外。
- **工程嚴謹度:8/10** — §4「為何不可 gameable」明確列舉四個防作弊理由（隱藏測試集、擾動變數名稱、Any ban、mypy 確定性），且 §5 提供四個失敗模式及對應 MAST 分類，顯示設計有系統性思考。Token Budget 表格亦有估算。稍嫌不足的是缺乏對 `confidence` 欄位計算邏輯的說明（目前由 LLM 自行回報，無客觀依據）。
- **難度與原創:7/10** — 以 mypy 作為外部確定性 oracle 來驗證 LLM 生成的類型標註，思路清晰且在 Open Track 設計中屬較成熟的應用；`Any` ban + body-modification AST 比對的組合設計具有一定巧思。題目本身（type annotation generation）是已有研究的成熟任務，新穎性屬中等。

**② 實跑驗證(占 60 分)= 45 分**
- 可實際執行、輸出合法:✓ +20(滿 20)
- **確定性**(同輸入跑兩次結果一致):✓ +25(滿 25)
- 對自宣告 gold 正確:✗ +0(滿 15)

**執行診斷:** **對 gold 未通過**:輸出與你在 scenario 宣告的預期 gold 不一致(可檢查輸出格式/欄位是否與宣告一致)。

> 為何採「設計 + 實跑」雙軌:對齊公告「open in design, strict in verification」——設計分肯定你的構想,實跑分檢驗它**真的可重現、可驗證**(確定性 / 對得上自己的 gold)。

## 評語

---

**Basic Track 表現優異**，29/30 題通過（gemini 與 gpt-5.4-nano 均達 29/30），僅 `task_nl2sql_h13` 有一筆缺少資料（missing=1），整體 SQL 生成能力紮實。

**Open Track 設計水準以上**（設計審查 80/100）。你以 `mypy --strict` exit code 加上 AST Any 偵測作為客觀 oracle，確定性高、防作弊邏輯完整（隱藏測試集、變數名擾動、Any ban、body fingerprint），對抗穩健測試也通過加分。自我揭露 walrus operator 邊界案例並修正，顯示你實際測試過系統，值得肯定。

**主要需改進的三點：**

1. **Pairwise 分數偏低（2.5/10）**：多題出現 `syntax_error: unexpected character after` 等語法錯誤，建議提交前在 sandbox 環境本機跑一遍完整 lint，並確認 `task_id` 格式符合規範。

2. **Open Track 缺批次評分入口**：缺少 gold 目錄與 batch runner，導致對自宣告 gold 未通過。下次建議補上可直接執行的批次腳本，讓驗證端到端可重現。

3. **`confidence` 欄位缺乏客觀依據**：目前缺乏計算邏輯，建議以具體指標（如 mypy 錯誤數量比例）量化，讓輸出更可解釋。

---
> 本評閱由 AIASE 2026 自動化評分系統產生,供學習回饋參考。
> 方法對齊課程公告精神「**open in design, strict in verification**」:
> Open Track 以 **LLM 設計審查(40%)+ 確定性實跑驗證(60%)** 評分;Basic 對齊權威 `run_dev.py`;Pairwise 以 sandbox 跑題與 bug 偵測 F1 計分。
> 各軌分數與權重以課程最終公告為準;加分項獨立計算。
