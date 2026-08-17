---
name: md2webmail
description: Use when 使用者要把 Markdown、.md 文件、Mermaid 或 flowchart 轉成可直接貼進 Gmail 撰寫視窗且不跑版的 macOS 富文字剪貼簿內容。
---

# md2webmail

把指定 Markdown 轉成 Gmail 相容的 inline-style HTML，並直接寫入 macOS 剪貼簿的 `public.html`。完成後使用者只要在 Gmail 撰寫視窗按 `Cmd+V`。

## 執行

1. 將 `$ARGUMENTS` 的第一個值視為 `.md` 或 `.markdown` 路徑；若沒有路徑，才向使用者索取。其餘值只接受下方列出的尺寸參數。
2. 先確認必要工具：

   ```bash
   command -v pandoc
   command -v mmdc
   ```

3. 缺少工具時，清楚告知並使用下列安裝方式：

   ```bash
   brew install pandoc
   npm install -g @mermaid-js/mermaid-cli@11.16.0
   ```

4. 執行轉換；路徑必須保留引號。`convert.py` 位於本 SKILL.md 同層的 `scripts/` 目錄，以 `SKILL_DIR`（本 SKILL.md 所在目錄）執行：

   ```bash
   python3 "${SKILL_DIR}/scripts/convert.py" "$0"
   ```

   `SKILL_DIR` 是本 SKILL.md 的絕對路徑。Claude Code 會自動提供 `${CLAUDE_SKILL_DIR}`；其他代理（pi、OpenAI Codex 等）代入載入技能時回報的路徑。若環境變數未設定，可先定位：

   ```bash
   SKILL_DIR="${CLAUDE_SKILL_DIR:-}"
   [ -n "$SKILL_DIR" ] || SKILL_DIR="$(dirname "$(find "$HOME"/.claude/skills "$HOME"/.pi/agent/skills "$HOME"/.agents/skills "$HOME"/.codex/skills -maxdepth 2 -path '*/md2webmail/SKILL.md' 2>/dev/null | head -1)")"
   ```

   預設不必指定尺寸。使用者明確要求時，可加上：

   ```bash
   python3 "${SKILL_DIR}/scripts/convert.py" "<Markdown 路徑>" \
     --max-width 600 --max-height 720 --retina-scale 2
   ```

   - `--max-width`：顯示最大寬度，預設 `600px`。
   - `--max-height`：顯示軟性最大高度，預設 `720px`；設為 `0` 可停用。
   - `--retina-scale`：PNG 點陣倍率，預設且最低為 `2`。

5. 指令必須回報含有 `public.html` 才算成功。告訴使用者剪貼簿已就緒，請在 Gmail 富文字撰寫模式按 `Cmd+V`。不要把 HTML 原始碼輸出給使用者自行複製。

## 轉換契約

- 標題、粗體、斜體、連結、引言、巢狀清單、表格與程式碼區塊全部使用元素內的 `style`；不依賴 `<style>`、class 或 JavaScript。
- 表格使用完整儲存格邊框與 padding；程式碼區塊使用 `white-space:pre-wrap` 與斷行規則，避免撐破 Gmail 寬度。
- 每個 `mermaid` fenced block 都必須先由 `mmdc` 轉成 PNG，包括 `flowchart`。轉換失敗就停止並回報，不可退回原始 Mermaid 程式碼。
- Mermaid 的 PNG 點陣預設是顯示尺寸的 2 倍；計算 CSS 尺寸時必須除掉 Retina 倍率，不可把點陣像素直接當成顯示像素。
- Mermaid 預設限制在 `600×720px` 內並等比縮放，且一律保留 `max-width:100%`。高度是軟上限：若縮到 `720px` 高會讓圖寬小於 `260px`，就保留 `260px` 可讀寬度並允許高度略超過上限，不用難以閱讀的小字換取更短版面。
- Mermaid 使用 `<img src="data:image/png;base64,...">` 放進 `public.html`。Gmail 貼上後會先顯示暫存圖片，再上傳並改成自己的 `blob:` 圖片；寄出時會包成 `multipart/related` 的 inline PNG 與 `Content-ID`。看到圖表完成載入後再寄送。
- 不可改用 CSS `background-image:data:`。這種寫法在撰寫視窗看得到，但寄出後不會成為圖片 MIME part，收件端會把 URL 清空。
- 剪貼簿同時提供 `public.html` 與純文字備援；只用 `pbcopy` 或只放純文字不算完成。
- 不修改來源 Markdown，不在來源目錄留下 HTML、PNG 或其他產物。

## 驗證與限制

- Gmail 的「純文字模式」必須關閉，否則任何富文字都會被降級。
- 相對路徑與本機圖片不會上傳；一般圖片應使用收件者可存取的絕對 HTTPS URL。Mermaid 不受此限制，因為 PNG 內容在剪貼簿 HTML 內。
- 技能實作或修改後的完成定義固定為：寄出測試信 → 在收件端開信 → 確認 Mermaid 圖片仍在、表格未塌、程式碼區塊未亂 → 查看原始郵件確認圖片已成為獨立 `image/png` MIME part。只驗到 Gmail 撰寫視窗不算完成。
- 寄信屬於外部動作。只能在使用者明確授權收件者與測試內容後執行；未獲授權時必須把端到端狀態標成「尚未驗收」，不可宣稱完成。
- Gmail 產生的 `multipart/related` inline 圖片比公開 HTTPS 圖片更適合公司群發：不依賴外部主機，也不受收件端封鎖遠端圖片影響。Outlook、Apple Mail 與手機郵件程式仍應用實際公司環境抽測；不可只憑 Gmail 網頁版推論全部相容。
- 圖表很多或 PNG 很大時，剪貼簿資料會變大，貼上速度可能變慢。
- 極端狹長的流程圖可能超過 `720px` 高；這是為了維持至少 `260px` 顯示寬度。若仍太長，優先調整 Mermaid 版面方向或拆圖，不要繼續縮到文字看不清楚。

## 常見錯誤

| 症狀 | 處理方式 |
| --- | --- |
| `找不到 pandoc` | 執行 `brew install pandoc` |
| `找不到 mmdc` | 執行上方固定版本的 npm 安裝命令 |
| Mermaid 轉換失敗 | 先用同一份 `.mmd` 執行 `mmdc -i input.mmd -o output.png -b white` 取得明確錯誤 |
| 貼上後只有純文字 | 關閉 Gmail 純文字模式，並確認指令輸出包含 `public.html` |
| 圖片短暫顯示灰色圖示 | 等待 Gmail 把 data URI 轉成 `blob:` 圖片；圖表完整出現後再寄送 |
| 撰寫時有圖、收件後消失 | 檢查輸出是否誤用 `background-image:data:`，並查看原始郵件有沒有獨立 `image/png` 與 `Content-ID` |
