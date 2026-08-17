# md2webmail

把 Markdown 轉成可直接貼進 Gmail、寄出後仍保留排版的富文字內容，並寫入 macOS 剪貼簿。支援標題、清單、表格、程式碼、引言、連結，以及預先渲染成高解析 PNG 的 Mermaid 圖表。

轉換完成後，只要在 Gmail 富文字撰寫視窗按 `Cmd+V`。

## 為什麼需要它

直接把 `.md` 內容貼進 Gmail，通常會失去標題、表格、程式碼與清單格式。一般網頁轉換器也常依賴 `<style>`、CSS class、JavaScript 或 `data:` 背景圖；這些內容可能在 Gmail 撰寫或寄送時被清理掉。

md2webmail 的處理方式是：

- 把 Markdown 轉成所有樣式都寫在元素 `style` 屬性內的 HTML。
- 把 Mermaid 在本機預先渲染成 Retina PNG，不在信件裡執行 JavaScript。
- 用 macOS `NSPasteboard` 同時寫入 `public.html` 與純文字備援。
- 讓 Gmail 把貼上的 Mermaid `<img>` 納入自己的圖片流程，寄出時包成 inline PNG／CID，而不是使用寄出後會失效的 CSS 背景圖。

## 功能

- 標題、粗體、斜體、連結與引言
- 有序、無序與巢狀清單
- 有邊框與內距的表格
- 可換行、不撐破信件寬度的程式碼區塊
- Mermaid fenced block，包括 `flowchart`
- Mermaid 預設最大顯示寬度 `600px`、軟性最大高度 `720px`
- 最低 2 倍點陣解析度，縮小顯示時仍適合 Retina 螢幕
- 不修改來源 Markdown，也不在來源目錄留下中間檔

## 系統需求

- macOS
- 支援 Agent Skills 的程式設計代理（Claude Code、pi、OpenAI Codex 等）
- Python 3
- [Pandoc](https://pandoc.org/)
- Node.js／npm 與 [Mermaid CLI](https://github.com/mermaid-js/mermaid-cli)

安裝外部依賴：

```bash
brew install pandoc
npm install -g @mermaid-js/mermaid-cli@11.16.0
```

## 安裝技能

md2webmail 符合 [Agent Skills](https://agentskills.io/specification) 標準，可安裝到任何支援技能目錄的程式設計代理。以下依你使用的代理擇一安裝：

### Claude Code

```bash
git clone https://github.com/moregatest/md2webmail.git ~/.claude/skills/md2webmail
```

### pi（pi-coding-agent）

```bash
git clone https://github.com/moregatest/md2webmail.git ~/.pi/agent/skills/md2webmail
```

### OpenAI Codex

```bash
git clone https://github.com/moregatest/md2webmail.git ~/.codex/skills/md2webmail
```

如果已經安裝過，更新到最新版（路徑依你安裝的目標代理調整）：

```bash
git -C ~/.claude/skills/md2webmail pull --ff-only    # Claude Code
git -C ~/.pi/agent/skills/md2webmail pull --ff-only  # pi
git -C ~/.codex/skills/md2webmail pull --ff-only     # OpenAI Codex
```

重新啟動代理程式，或開啟新的工作階段，讓它載入技能。

## 使用方式

在 Claude Code、pi 或 OpenAI Codex 中說：

```text
用 md2webmail 轉換 /絕對路徑/announcement.md
```

如果代理把技能顯示成 slash command，也可以直接呼叫：

```text
/md2webmail /絕對路徑/announcement.md
```

也可以直接執行轉換器（`<技能目錄>` 請依你的安裝位置調整）：

```bash
python3 <技能目錄>/scripts/convert.py \
  "/絕對路徑/announcement.md"
```

成功訊息會明確顯示已寫入 `public.html`。接著：

1. 開啟 Gmail 撰寫視窗，確認「純文字模式」未啟用。
2. 按 `Cmd+V`。
3. 若有 Mermaid，等圖片完整顯示、Gmail 完成處理後再寄出。

## Mermaid 尺寸控制

一般情況不需要額外參數。預設值兼顧信件寬度、長流程圖與 Retina 清晰度：

```bash
python3 <技能目錄>/scripts/convert.py \
  "/絕對路徑/announcement.md" \
  --max-width 600 \
  --max-height 720 \
  --retina-scale 2
```

| 參數 | 預設 | 說明 |
| --- | ---: | --- |
| `--max-width` | `600` | 圖片顯示最大寬度，單位為 px |
| `--max-height` | `720` | 圖片顯示軟性最大高度；設為 `0` 可停用 |
| `--retina-scale` | `2` | PNG 點陣倍率，最低為 2 |
| `--mmdc` | PATH 搜尋 | 指定 `mmdc` 執行檔路徑 |

高度限制是軟性的。極端狹長圖若嚴格壓到 `720px` 會讓文字小到難以閱讀，md2webmail 會優先保留至少 `260px` 的顯示寬度，容許高度略超出上限。若仍太長，建議改用橫向流程、分組或拆成多張圖，而不是繼續縮小文字。

所有 Mermaid 圖片都會帶有 HTML `width`／`height` 屬性及 `max-width:100%`，避免撐破 Gmail 與較窄的收件畫面。

## 測試

單元測試不會寄信：

```bash
python3 scripts/test_convert.py
```

正式驗收不能只看「程式沒有報錯」，也不能只停在 Gmail 撰寫視窗。完整驗收應包含：

1. 轉換含 Mermaid、表格、程式碼與引言的 Markdown。
2. 貼進 Gmail 並等圖片完成載入。
3. 寄到自己的測試帳號。
4. 在收件端確認圖片仍在、表格未塌、程式碼未亂。
5. 用 Gmail「顯示原始郵件」確認郵件為 `multipart/related`，且 Mermaid 是具有 `Content-ID` 的獨立 `image/png` MIME part。

目前實作已用 Gmail 網頁版完成上述自寄驗收。Outlook 桌面版、Apple Mail 與手機 Gmail App 仍建議在實際公司環境抽測；它們對 CSS 的支援不同，但 inline/CID 圖片比依賴公開遠端圖片或 CSS `background-image` 更適合跨郵件客戶端。

## 已知限制

- 剪貼簿整合使用 macOS `NSPasteboard`，目前不支援 Windows 或 Linux。
- Gmail 必須使用富文字模式。
- 一般 Markdown 圖片不會替你上傳本機檔案；請使用收件者能存取的絕對 HTTPS URL。Mermaid 圖片不受此限制。
- 圖表很多或 PNG 很大時，剪貼簿資料會變大，貼上與 Gmail 處理圖片可能需要較久時間。
- Outlook 桌面版使用較受限的 Word 渲染引擎；重要群發信仍應用實際版本做收件抽測。
- 請勿把 Mermaid 改成 CSS `background-image:data:`。它可能在撰寫視窗可見，但不會被 Gmail 打包成圖片附件，寄出後可能消失。

## 專案結構

```text
md2webmail/
├── README.md
├── SKILL.md
└── scripts/
    ├── clipboard.swift
    ├── convert.py
    └── test_convert.py
```

`SKILL.md` 是代理程式技能說明（符合 Agent Skills 標準）；`convert.py` 負責轉換、inline CSS 與 Mermaid 渲染；`clipboard.swift` 把 HTML flavor 寫入 macOS 剪貼簿。

## 安全與隱私

Markdown、Pandoc 與 Mermaid 渲染都在本機處理。md2webmail 本身不會上傳來源文件；當你把內容貼進 Gmail 並寄信時，內容才會依 Gmail 的一般流程傳送。
