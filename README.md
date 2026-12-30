# my-skills

給 Claude Code 用的 Agent Skills 倉庫。

目前收錄八個技能：

- **[create-estimate](skills/create-estimate/)** — 把任何條列式的工作項目（會議記錄、Email、客戶需求、訊息）整理成 `create-agents` 讀得懂的標準工時估算表（markdown 或 xlsx），產出後自動用 `read_estimate.py` 讀回驗證。只做格式轉換，不新增項目、不自己編數量／工時／驗收。
- **[create-agents](skills/create-agents/)** — 把工時估算表轉成該專案專用的 `AGENTS.md` 與 `progress.md`，並補一份 `CLAUDE.md`（匯入 `AGENTS.md`）讓 Claude Code 也讀得到同一份邊界；再裝上 git 控管閘門（開始前檢查、原子提交、提交前驗證 hook、回溯），讓每個「已完成」都有 commit 當證據。
- **[read-excel](skills/read-excel/)** — 快速、唯讀讀取任意 .xlsx／.xlsm 檔案內容，`create-agents` 讀取非工時估算表結構的 Excel 檔案時會用到，安裝 `create-agents` 時會一併安裝。
- **[create-todo](skills/create-todo/)** — 盤點／健檢做完後，把盤點文件裡的建議、限制說明、待確認事項，以及 `progress.md` 上延後的項次，整理成沿用原工時估算表版式的待辦清單（原表 xlsx 就出 xlsx、markdown 就出 markdown），可直接當下一階段的報價草稿，也能再餵回 `create-agents`。
- **[freedom-reports](skills/freedom-reports/)** — 用自由系統的官方簡報模板產出 PPTX，帶公司配色/字型/頁尾頁碼，以及一整套可重複使用的 IT/網路圖示與兩張拓樸圖範例，用來畫架構圖；也能把 `create-agents` 流程的盤點成果（`doc/`、`progress.md`）做成健檢報告簡報。腳本與其他技能互不依賴，需要另外安裝。
- **[incident-closure](skills/incident-closure/)** — 依專案內現有檔案（`progress.md`、`doc/`、`context/`、git log）整理簡易結案紀錄，固定五段：問題與通報、系統現況盤查、故障隔離與診斷、修復行動、事後總結。不論案子是否處理完都照現有資訊寫，沒資訊的段落標「尚無紀錄」；可選擇輸出在對話中或存成 `doc/<案名>-結案紀錄.md`。純 SKILL.md、沒有腳本，需要另外安裝。
- **[issue-to-deploy](skills/issue-to-deploy/)** — 在 GitHub 與 Vercel 專案建立「issue → Claude 修復 → approve → 測試環境 → 上線 PR → 正式環境」的自動化部署流程。用取自實際專案的 GitHub Actions 範本加一支腳本產生，不從頭手寫；兩道人工關卡都由使用者自己按。只支援 npm 專案，需要另外安裝。
- **[video-voiceover](skills/video-voiceover/)** — 幫影片加中文旁白：產生台灣口音女聲或離線男聲，調整語速、停頓、語調，用語音辨識檢查英文字有沒有唸錯，再配上會自動降低音量的背景音樂。線上語音會把旁白稿傳到微軟，要先取得同意；需要另外安裝。

---

## 安裝

所有技能都**裝在專案範圍**：在專案根目錄執行，技能會裝進專案內的 `.agents/skills/`、`.claude/skills/`（npx 另外寫入 `skills-lock.json`），不會動到家目錄的 `~/.claude/skills/`。
技能跟著專案走——進版控後，換一台機器、換一個人或換一個代理人工具，拿到的都是同一批技能。

兩個固定原則：

- **不要加 `-g`／`--global`**——那會裝進家目錄，只有裝的人自己能用。
- **加上 `--copy`**——讓 `.claude/skills/` 底下是實體目錄而不是 symlink。symlink 進版控在 Windows 上會壞，`create-agents` 的 git 控管也會擋下它。

### 全部安裝

在專案根目錄執行，一次裝齊八個技能（彼此相依的會一起到位）：

```bash
npx skills add https://github.com/joshlee1127/my-skills.git -s create-estimate,create-agents,read-excel,create-todo,freedom-reports,incident-closure,issue-to-deploy,video-voiceover --copy
```

裝完把 `.agents/skills/`、`.claude/skills/`、`skills-lock.json` 提交進版控。接手的人 clone 下來就能直接用；要更新時在專案根目錄重跑同一行。用 GitHub CLI 全部安裝的寫法見方法 2。

### 方法 1：依需求挑選

一樣在專案根目錄執行。`create-agents` 讀取非估算表結構的 Excel 時會呼叫 `read-excel`，一定要一起裝：

```bash
npx skills add https://github.com/joshlee1127/my-skills.git -s create-agents,read-excel --copy
```

要用 `create-todo` 的話一起裝 `create-agents` 與 `read-excel`——它用 `read-excel` 看範本結構，最後再用 `create-agents` 的 `read_estimate.py` 確認產出能被讀回成估算表：

```bash
npx skills add https://github.com/joshlee1127/my-skills.git -s create-agents,read-excel,create-todo --copy
```

手上只有零散的工作清單、還沒有估算表時，加裝 `create-estimate`——它產出估算表後會用 `create-agents` 的 `read_estimate.py` 讀回驗證：

```bash
npx skills add https://github.com/joshlee1127/my-skills.git -s create-estimate,create-agents,read-excel --copy
```

只想單獨試 `read-excel`（跟工時估算表無關的場合也能用）：

```bash
npx skills add https://github.com/joshlee1127/my-skills.git -s read-excel --copy
```

`freedom-reports` 跟其他技能無關，需要另外裝：

```bash
npx skills add https://github.com/joshlee1127/my-skills.git -s freedom-reports --copy
```

`incident-closure` 也跟其他技能無關，需要另外裝：

```bash
npx skills add https://github.com/joshlee1127/my-skills.git -s incident-closure --copy
```

`issue-to-deploy` 也跟其他技能無關，需要另外裝：

```bash
npx skills add https://github.com/joshlee1127/my-skills.git -s issue-to-deploy --copy
```

`video-voiceover` 也跟其他技能無關，需要另外裝：

```bash
npx skills add https://github.com/joshlee1127/my-skills.git -s video-voiceover --copy
```

### 方法 2：gh（GitHub CLI）

已經在用 GitHub CLI 的話，可以用 `gh skill install`。它預設就是專案範圍，檔案是複製而不是 symlink，裝好就能進版控。
限制有三個：**要在專案的 git repo 裡執行**、**一次裝一個技能**、`gh skill` 目前是預覽功能（以 gh 2.92.0 實測）。

在專案根目錄執行，全部安裝：

```bash
for s in create-estimate create-agents read-excel create-todo freedom-reports incident-closure issue-to-deploy video-voiceover; do
  gh skill install joshlee1127/my-skills "$s" --agent claude-code
done
```

```powershell
foreach ($s in 'create-estimate', 'create-agents', 'read-excel', 'create-todo', 'freedom-reports', 'incident-closure', 'issue-to-deploy', 'video-voiceover') {
  gh skill install joshlee1127/my-skills $s --agent claude-code
}
```

只裝部分技能時，照方法 1 的相依關係挑，例如：

```bash
gh skill install joshlee1127/my-skills create-agents --agent claude-code
gh skill install joshlee1127/my-skills read-excel --agent claude-code
```

- `--agent claude-code` 會裝進 `.claude/skills/`。省略的話，非互動模式預設裝給 GitHub Copilot，位置是 `.agents/skills/`。
- **不要加 `--scope user`**，那會裝進家目錄。
- gh 不產生 `skills-lock.json`，來源與版本寫在每個技能 `SKILL.md` 的 frontmatter（`metadata.github-repo` 等）。更新用 `gh skill update --all`。
- 要固定版本用 `--pin <tag 或 commit SHA>`。

### 方法 3：直接複製

不用 npx 的話，把資料夾複製進專案的 `.claude/skills/`（在本 repo 根目錄執行，`<專案>` 換成你的專案路徑）：

```bash
mkdir -p <專案>/.claude/skills
cp -r skills/create-estimate skills/create-agents skills/read-excel skills/create-todo skills/freedom-reports skills/incident-closure skills/issue-to-deploy skills/video-voiceover <專案>/.claude/skills/
```

Windows PowerShell：

```powershell
New-Item -ItemType Directory -Force "<專案>\.claude\skills" | Out-Null
Copy-Item -Recurse skills\create-estimate, skills\create-agents, skills\read-excel, skills\create-todo, skills\freedom-reports, skills\incident-closure, skills\issue-to-deploy, skills\video-voiceover "<專案>\.claude\skills\"
```

手動複製不會記錄來源，要更新時得重新複製；能用 npx 或 gh 就用方法 1、2。

### 開發這些技能時

要邊改技能邊在某個專案試用，可以把專案的 `.claude/skills/<技能>` 做成指向本 repo 的 symlink，改完立即生效。
**這種 symlink 只能留在本機**：把它加進該專案的 `.gitignore`，不要提交——`create-agents` 的 git 控管會擋下 symlink。

```bash
# macOS / Linux（在本 repo 根目錄執行）
ln -s "$(pwd)/skills/create-agents" <專案>/.claude/skills/create-agents
```

```powershell
# Windows（需開發人員模式或系統管理員權限）
New-Item -ItemType SymbolicLink -Path "<專案>\.claude\skills\create-agents" -Target "<本 repo 路徑>\skills\create-agents"
```

### 需求

- **Claude Code**（技能本體）
- **git**（`create-agents` 的 git 控管用；沒有也能跑，會降級只用 progress.md）
- **Python 3.8+** 與 **openpyxl**（讀寫 xlsx 用，`create-agents`／`read-excel`／`create-todo` 需要）：

```bash
pip install openpyxl
```

- **LibreOffice**（選用，`create-todo` 的檢查腳本用來重算公式；沒裝會略過這項檢查）
- **python-pptx**（`freedom-reports` 需要，讀寫模板 pptx 用）：

```bash
pip install python-pptx
```

安裝完在專案目錄開 Claude Code，執行 `/create-agents` 確認技能有被認出來，或跑「使用 › 直接跑腳本」一節的指令。

---

## create-estimate

### 解決什麼問題

`create-agents` 要的是一份估算表，但實務上拿到的常常是一段會議記錄、一封信、一串訊息。`create-estimate` 把這些條列式的工作項目整理成標準估算表，接上整條流程：

```
零散工作清單 ──create-estimate──▶ context/<proj>-task.md／.xlsx ──create-agents──▶ AGENTS.md / progress.md ──▶ …
```

它是**格式轉換，不是需求擴寫**：一條來源就是一個作業項目、保留原本用詞；數量、工時、驗收項目來源沒寫就留空——估算表上的每一條都會變成代理人被授權做的事，多寫一條就是多授權一件事。驗收項目可以依字面擬「候選」，但只有使用者確認過的才會寫進檔案。

### 直接跑腳本

```bash
# 規格格式見 skills/create-estimate/references/spec-format.md；輸出格式依副檔名決定
python skills/create-estimate/scripts/build_estimate.py --spec spec.json --out context/<proj>-task.md
python skills/create-estimate/scripts/build_estimate.py --spec spec.json --out context/<proj>-task.xlsx
```

產出後腳本會自動用 `create-agents` 的 `read_estimate.py` 讀回，核對項次一致並印出警告（例如哪些項目還沒有驗收項目）。

---

## create-agents

### 解決什麼問題

工時估算表是專案的**範圍合約**：客戶付的是表上那幾條作業項目的錢。把 AI 代理人放進這種專案時，最大的風險不是它做不好，而是它**熱心地做了表上沒有的事**——多裝一個工具、多掃一個網段、順手改一個設定。這些都沒報價。

這個技能把估算表翻譯成代理人的執行邊界：每一條規則都要能指回估算表的某一列，指不回去就不寫。

估算表可以是 **xlsx** 或 **markdown**（`## 分類`／`### 項次 作業項目`／`- 欄名：值` 條列，範例見 `skills/create-agents/references/estimate-input.md`），腳本依副檔名自動判斷。

### 產出的檔案

**`AGENTS.md`** — 13 節的專案代理人指引，各節內容從估算表的欄位推導：

| 估算表欄位 | 產出到                                                                                          |
| ---------- | ----------------------------------------------------------------------------------------------- |
| 項目分類   | §1 作業項目、§3 技能對應、§5 架構分層、§11 檢查項目                                         |
| 作業項目   | §1 每條 bullet 的內容，保留原文用詞                                                            |
| 項次       | §4 提示檔的「涵蓋項次」、`progress.md` 的對照鍵                                              |
| 項目備註   | §6 技術堆疊（備註裡的`Azure Portal → Subscriptions`、`Get-MgSubscribedSku` 就是工具清單） |
| 驗收項目   | §4 驗收標準、§8 文件驗證、§11 交付前 checklist                                               |
| L1/L2 工時 | **不寫進去**——工時是報價資訊，不是執行邊界                                              |

技能也會依作業項目的動詞提出專案性質的建議（**唯讀健檢**／**日常維運**／**變更型導入**／**混合**），並一律請使用者確認。這決定 §10 安全性的基調與 §13 的分支策略——寫錯會讓代理人在客戶生產環境上做錯事。

**`progress.md`** — 由估算表整張展開的計畫表兼進度表。所有作業項目一開始就在裡面，狀態預設「未開始」，檔頭帶覆蓋率統計。

這是刻意的設計：邊做邊長的進度檔只回答得了「做過什麼」，回答不了「還剩多少沒做」，而後者才是專案中期會被問到的問題。

**`.githooks/`（git 控管）** — progress.md 管計畫與覆蓋率，git 管證據、驗證與回溯，兩者固定並用。`git_gate.py` 被複製進專案並掛成 commit-msg hook：

| 環節       | 做什麼                                                                                                                   |
| ---------- | ------------------------------------------------------------------------------------------------------------------------ |
| 開始前檢查 | `preflight`：工作區乾淨、`data/` 已排除、沒有殘留的「進行中」、「已完成」都有對應 commit；印出基準 commit 寫進提示檔 |
| 原子提交   | `commit`：一個項次一個「完成」commit，交付物＋提示檔＋progress.md 狀態一起進退；只 add 明確路徑                        |
| 提交前驗證 | hook：路徑白名單（擋 `data/`、金鑰檔）、機敏掃描、progress.md 不得新增列且只改宣告的項次、commit 訊息格式              |
| 回溯       | `revert`（不改寫歷史）、`log --item`、里程碑／交付標記；變更型案子一項次一分支，`--no-ff` 合回                     |

範圍來源與技能跟著專案走：估算表（`install-hooks --allow`）、`.agents/skills/`、`skills-lock.json`、`.claude/skills/` 的實體目錄都會進版控，換機器、換代理人看到的是同一份範圍與同一批技能；`.claude/skills/` 底下的 symlink 會被擋下（建議用 `npx skills add ... --copy` 安裝成實體目錄）。

不會 push、不會 reset --hard。專案不是 git repo 且使用者不同意 `git init` 時，降級只用 progress.md，AGENTS.md 會註明沒有提交驗證與回溯能力。

### 產出後，代理人怎麼逐項工作

AGENTS.md §2 規定代理人**一次只處理一個項次**，每個項次都走同一個循環：

```
讀 progress.md 挑一個項次 ─▶ preflight（工作區乾淨？基準 commit）─▶ 寫 prompts/<項次>.md、狀態改「進行中」
   ─▶ 使用者核准 ─▶ [項次] 提示 commit ─▶ 依提示執行 ─▶ §11 檢查
   ─▶ 狀態改「已完成」＋交付物 ─▶ [項次] 完成 commit（hook 驗證）─▶ 回到第一步
```

提示檔要等到即將動手才寫，一次一份，使用者才能逐項把關，不會變成只能整批核准。
提交前驗證沒過就不提交，項次維持「進行中」，代理人回報原因後停下來。

---

## read-excel

### 解決什麼問題

直接把 .xlsx（其實是 zip + XML）當文字讀，拿不到人看得懂的內容；用完整的試算表編輯工具處理「只是想看資料」的需求又太重、太慢，尤其是活頁簿很大、工作表很多，或合併儲存格讓資料看起來像缺漏的時候。

`read-excel` 是一支唯讀、只管把格線資料忠實搬出來的小工具：不猜欄位語意、不假設任何表格結構，也不修改檔案。`create-agents` 讀取工時估算表以外的 Excel（客戶確認表、資產清單⋯）時就是靠它。

```bash
# 先看活頁簿有幾個工作表、各自多大
python skills/read-excel/scripts/read_excel.py <file.xlsx> --list-sheets

# 傾印指定工作表（預設 Markdown、展開合併儲存格、最多 500 列）
python skills/read-excel/scripts/read_excel.py <file.xlsx> --sheet <name>

# 結構化輸出，供程式接續處理
python skills/read-excel/scripts/read_excel.py <file.xlsx> --format json --out out.json
```

細節與參數說明見 [skills/read-excel/SKILL.md](skills/read-excel/SKILL.md)。

---

## create-todo

### 解決什麼問題

唯讀盤點做完，客戶真正要問的是「那接下來要做什麼、要花多少時間」。盤點文件裡的建議散落在各項次，直接丟給客戶看不出工作量，也沒辦法拿去報價。

`create-todo` 把這些建議轉成一份**跟原工時估算表同一個版式**的 xlsx：同樣的欄位、字型、框線、合併分類、黃底小計列與 `SUM` 公式、總計列。客戶和業務本來就看得懂這個版式，`create-agents` 的 `read_estimate.py` 也讀得懂——客戶同意後，這份待辦清單就能直接當下一個專案的估算表：

```
工時估算表 ──create-agents──▶ AGENTS.md / progress.md ──盤點──▶ doc/ 盤點文件 ──create-todo──▶ 待辦清單 xlsx（下一階段估算表）
                                                                       └──freedom-reports──▶ 健檢報告簡報 pptx
```

原估算表是 **markdown** 時，待辦清單也產出成同一套 markdown 估算表格式（`doc/<proj>-todo.md`），一樣能直接餵回 `create-agents`；Notes 工作表的內容改放在檔尾的「## 附註」。

兩個原則：

- **每一列都要能指回盤點文件的某一段**，沒有出處的事不加。
- **這是建議，不是已執行的事**——Notes 工作表會明寫盤點期間未做任何變更、是否執行由客戶決定。

### 產出內容

- **分類**：每個產生建議的盤點項次一類（如「2. Blob Versioning 啟用（承盤點 1.4）」），類內依高／中／低優先拆項；另有「待客戶確認事項」與「原估算延後項目」兩類，`progress.md` 上沒做完的項次不會被漏掉。
- **作業數量**＝涉及的帳戶／主機／share 數，由程式從盤點文件抽出並驗證筆數，不手打。
- **工時**（使用者要求時才填）：以資深工程師估、單位分鐘、填在 L2，`L2 = 作業數量 × 單位工時` 用公式，數量改了工時跟著變；估算依據另列在 Notes。
- **Notes 工作表**：來源、聲明、工時假設與「工時估算依據」表。

### 直接跑腳本

```bash
# 依規格檔套用範本版式產出待辦清單（規格格式見 references/spec-format.md）
python skills/create-todo/scripts/build_todo.py --template context/<proj>-task.xlsx --spec spec.json --out doc/<proj>-todo.xlsx

# 檢查：註解、工作表名、機敏字與 GUID、數量與清單筆數、小計／總計驗算（有 LibreOffice 時另做公式重算），
# 最後自動找 create-agents 的 read_estimate.py 讀回，確認能當下一期估算表（找不到只會 WARN）
python skills/create-todo/scripts/check_todo.py doc/<proj>-todo.xlsx --list-label 帳戶

# 原估算表是 markdown：--out 用 .md，不需要 --template；檢查指令相同
python skills/create-todo/scripts/build_todo.py --spec spec.json --out doc/<proj>-todo.md
python skills/create-todo/scripts/check_todo.py doc/<proj>-todo.md --list-label 帳戶
```

細節與分類規則見 [skills/create-todo/SKILL.md](skills/create-todo/SKILL.md)。

---

## freedom-reports

### 解決什麼問題

python-pptx 沒辦法合併兩個 `.pptx` 檔案，也沒辦法把一份簡報的佈景主題／版面配置複製到另一份空白簡報裡。要讓輸出的簡報帶有自由系統的配色、字型、頁尾頁碼，唯一的辦法是**從模板檔案本身的副本開始改**，而不是造一份空白簡報再想辦法把主題套進去。

`freedom-reports` 就是圍繞這個限制設計的：它把 `assets/自由系統簡報模板_2021.pptx`（公司真實的模板檔）當作起點，附上一批小工具去複製版型、複製投影片、複製單一圖案（像圖示庫裡的伺服器／防火牆圖示），而不是要求每次手刻文字框或重畫圖示。

模板本身有兩層可用資源：

- 完整的 Office 佈景主題，兩組 master、共約 39 個 layout（標題投影片、標題及內容、章節標題、比較、兩個內容⋯），已經套好配色/字型/頁尾/頁碼，新增內容頁就從這裡挑。
- 檔案裡既有的 6 頁「成品頁」：封面、標題及內容示範頁、公司介紹頁、一整頁的 IT/網路圖示庫（含中文標籤）、以及兩張完整的網路拓樸範例圖，用複製/挪用的方式取用。

```bash
# 檢視模板有哪些 layout / 既有投影片與圖案 shape_id（在自己的腳本裡 import 使用）
python -c "
from deck_utils import list_layouts, list_slides
list_layouts('自由系統簡報模板_2021.pptx')
list_slides('自由系統簡報模板_2021.pptx')
"
```

細節與工作流程見 [skills/freedom-reports/SKILL.md](skills/freedom-reports/SKILL.md)，各頁投影片/layout 對照表與模板更新方式見 [skills/freedom-reports/references/template_map.md](skills/freedom-reports/references/template_map.md)，從盤點文件做健檢報告簡報見 [skills/freedom-reports/references/from-inventory-docs.md](skills/freedom-reports/references/from-inventory-docs.md)。

安裝：

```bash
npx skills add https://github.com/joshlee1127/my-skills.git -s freedom-reports --copy
```

---

## incident-closure

### 解決什麼問題

故障或事件處理完（或處理到一半要交接、要先回報）時，主管、客戶、接手的人要的是一頁就看懂的經過。`incident-closure` 從專案內現有檔案整理出固定五段的簡易結案紀錄：

| 段落 | 主要來源 |
| --- | --- |
| 問題與通報 | `context/` 的通報信、工單、需求文件；`AGENTS.md` §1 的處理範圍 |
| 系統現況盤查 | `doc/` 盤點文件、架構圖 |
| 故障隔離與診斷 | `doc/`、`prompts/`、git log |
| 修復行動 | `progress.md` 已完成項次、`doc/` 的修復與驗證紀錄、git log |
| 事後總結 | `progress.md` 未完成／延後項次、`doc/` 提出的建議 |

幾個原則：每一句都標出處、指得回某個檔案；案子沒做完也照現有資訊寫，沒資訊的段落標「尚無紀錄」而不是腦補；「推測」「待確認」保留原字樣；`prompts/` 的計畫沒有 commit／doc／progress 佐證就不算做過；`data/` 原始輸出只用來確認事實，不貼內容。整理時發現的專案問題（例如 `data/` 有明碼帳密）只在回覆裡提醒，不寫進會被轉寄的紀錄。

開始時會先問要**輸出在對話中**還是**存成 `doc/<案名>-結案紀錄.md`**；已經講明的話就不問。不會自動 commit。

細節見 [skills/incident-closure/SKILL.md](skills/incident-closure/SKILL.md)。

安裝：

```bash
npx skills add https://github.com/joshlee1127/my-skills.git -s incident-closure --copy
```

---

## issue-to-deploy

### 解決什麼問題

「開 issue → Claude 修 → 我 approve → 自動上線」講起來一句話，實際接起來有很多看不出來的坑：`GITHUB_TOKEN` 合併後不會觸發部署、機器人開的 PR 不會跑 CI、用自己的身分開 PR 就不能 approve。每次讓 AI 重寫一遍，就會再踩一遍。

`issue-to-deploy` 把實際專案用的 workflow 做成範本，用腳本代入專案設定（還沒實際跑過的部分列在 SKILL.md）：

```
issue 加 claude 標籤 ─▶ Claude 修復、開 PR ─▶【你 approve】─▶ develop ─▶ 測試環境
   ─▶ 自動開上線 PR ─▶【你 approve 或 merge】─▶ main ─▶ 正式環境
```

產出六個 GitHub Actions workflow 與 `deploy.md`（流程、還原、疑難排解）。

預設不碰 `vercel.json`，原本的 Vercel Git 自動部署照常運作：**現有專案**先驗證新流程再切換，步驟見 SKILL.md 的「導入現有專案」。**新專案**加上 `--disable-git-deploy` 直接關閉，避免重複部署。

```bash
# 在專案根目錄執行；先用 --dry-run 看會寫哪些檔案
python skills/issue-to-deploy/scripts/init_pipeline.py --approver <GitHub 帳號> \
  --vercel-project <專案> --preview-alias <專案>-develop-<team>.vercel.app --dry-run   # 新專案再加 --disable-git-deploy
```

腳本只寫本機檔案，不 commit、不 push。安裝 Claude GitHub App、產生兩個 token、按 approve 都要自己來，技能不會代勞，也不會要你把 token 貼進對話。

需要 Python 3.8+、Node.js 與 npm、已登入的 [GitHub CLI](https://cli.github.com/) 和 Vercel CLI。

細節見 [skills/issue-to-deploy/SKILL.md](skills/issue-to-deploy/SKILL.md)。

## video-voiceover

### 解決什麼問題

合成語音直接套上影片，常見的抱怨是太像機器人、一頓一頓、英文字唸錯，或被音樂蓋住。這個技能把實際調整過的做法寫下來，並附上腳本，不用每次重試。

```
逐字稿 ─▶ voiceover.json ─▶ speak.py 錄音 ─▶ check.py 聽寫檢查 ─▶ mix.mjs 加停頓、配樂、輸出 mp4
```

```bash
bash skills/video-voiceover/scripts/setup.sh         # 語音工具和辨識模型，約 400 MB
bash skills/video-voiceover/scripts/setup.sh qwen    # 要離線男聲才加，另外約 6 GB
```

- 台灣口音的聲音用 `edge-tts`（非官方工具），旁白稿會傳到微軟；離線的 Qwen3-TTS 不會，但不是台灣口音。
- 語音辨識只能確認字有沒有唸對，自不自然還是要人聽。

需要 ffmpeg、Node.js 與 [uv](https://docs.astral.sh/uv/)。

細節見 [skills/video-voiceover/SKILL.md](skills/video-voiceover/SKILL.md)。

---

## 使用

### 在 Claude Code 裡

把估算表放進專案，然後說：

```
依照 context/工時估算表.xlsx 產生 AGENTS.md
```

技能會解析估算表 → 確認專案性質 → 盤點已安裝的技能做對應 → 對缺口跑 `npx skills find` 搜 skills.sh 並過濾 → 展開 `progress.md` → 設定 git 控管（安裝 hook）→ 寫出 `AGENTS.md`、`CLAUDE.md` → 以 `[init]` commit 提交。過程中需要補的資訊（客戶名稱、交付路徑約定、要不要 `git init` 與安裝 hook 等）會一次問完。

搜到的技能只會進 §3 的「建議安裝」區並附安裝指令與使用限制，**不會自行安裝，也不會被當成可用技能**。搜尋結果會先過濾掉攻擊性技能——實測搜 `active directory`，前五名有四個是紅隊攻擊技能，把那種東西掛進客戶唯讀健檢是事故等級的錯誤。

### 直接跑腳本

不想走完整流程，只想看估算表被解析成什麼：

```bash
# 人看的大綱
python skills/create-agents/scripts/read_estimate.py <估算表.xlsx> --format md

# 結構化 JSON，供程式接續處理
python skills/create-agents/scripts/read_estimate.py <估算表.xlsx> --out out.json

# 展開成計畫表 / 進度表
python skills/create-agents/scripts/init_progress.py <估算表.xlsx> --out progress.md

# markdown 估算表用法相同（依副檔名自動判斷）
python skills/create-agents/scripts/read_estimate.py <估算表.md> --format md
```

> **Windows 提醒**：腳本一律以 UTF-8 位元組輸出。用管線接給另一支程式時對方可能以 cp950 解碼而讀成亂碼，需要接續處理請用 `--out` 直接寫檔。

`init_progress.py` **重跑是安全的**：以作業項目為鍵保留既有狀態，只補新增項目；估算表改版後被刪掉的項目會移到檔尾「估算表已無此項」等人工確認，不會靜靜消失。所以估算表變更時直接重跑，不要手工同步，重跑後以 `[sync]` commit 提交。

git 控管在專案根目錄執行（安裝後腳本在 `.githooks/git_gate.py`）：

```bash
python skills/create-agents/scripts/git_gate.py install-hooks --allow context/<估算表>   # 複製到 .githooks/、設定 core.hooksPath、估算表放行
python .githooks/git_gate.py preflight --item 2.3                      # 開始前檢查，印出基準 commit
python .githooks/git_gate.py commit --item 2.3 --kind 完成 --summary "AD 帳號盤點報告" \
    --files doc/2.3-ad.md --prompt prompts/ad.md --base <基準 commit> --verified "連結檢查通過"
python .githooks/git_gate.py verify                                    # 手動試跑提交前驗證
python .githooks/git_gate.py log --item 2.3                            # 某項次的所有 commit
python .githooks/git_gate.py revert <sha>                              # 回溯（交付物與狀態一起退回）
python .githooks/git_gate.py branch --item 2.3 --slug fw-rules         # 變更型：開項次分支
python .githooks/git_gate.py merge --item 2.3 --summary "防火牆規則調整"  # 以 --no-ff 合回主線
python .githooks/git_gate.py tag --milestone "2. AD 盤點"               # 分類完成時打里程碑；交付用 --delivery v1
```

commit 訊息第一行固定為 `[項次] 動作：摘要`，動作只有 提示／完成／延後／不適用／修正（不得改狀態）／合併；不屬於項次的只有 `[init]`、`[sync]`（估算表改版）、`[skills]`（安裝核准的技能，不得改狀態）。
機敏掃描誤判時，經使用者同意可在該行加註 `gitgate:allow`，或把路徑加進 `.githooks/gate.json` 的 `allow`。
`core.hooksPath` 不會跟著 repo 走，換一台電腦 clone 後要再跑一次 `install-hooks`。

---

## 估算表格式要求

只要有這幾個欄位就能解析，順序不拘、多餘欄位無妨：

| 欄位               | 必要           | 說明                                                        |
| ------------------ | -------------- | ----------------------------------------------------------- |
| 項目分類           | 建議           | 沒有的話全部歸到「(未分類)」                                |
| 項次               | 建議           | 覆蓋率對帳的依據                                            |
| **作業項目** | **必要** | 沒有這欄無法解析                                            |
| 項目備註           | 建議           | §6 技術堆疊的主要來源                                      |
| 驗收項目           | 建議           | §4／§8／§11 的來源                                       |
| L1/L2 工時         | 選用           | 欄名含`L1`、`L2`、`工時`、`人時`、`人天` 皆可辨識 |

解析器已處理手工維護的估算表常見的幾種狀況：

- 標題列不在第 1 列（往下掃 15 列找）
- 「項目分類」用合併儲存格，只寫在區塊第一列
- 每個區塊尾端的「小計／合計／總計」列（歸為分類工時，不當作業項目）
- **資料打錯欄**——真實案例是標題「驗收項目」在 K 欄、內容打在 L 欄。這些內容會被收進 `extra` 並示警，而不是靜靜丟掉，因為那通常正是驗收標準

csv 或格式古怪到解不動的表，技能會改用人工整理，但仍會保住「分類／項目／備註／驗收」四類資訊。

---

## 目錄結構

```
my-skills/
├── skills/create-estimate/
│   ├── SKILL.md                      # 條列工作項目 → 標準估算表：對應規則、確認輪、不擴寫原則
│   ├── scripts/
│   │   └── build_estimate.py         # spec.json → 估算表 md／xlsx（11 欄版式），並用 read_estimate.py 讀回驗證
│   └── references/
│       └── spec-format.md            # spec.json 格式與輸出對照
├── skills/create-agents/
│   ├── SKILL.md                      # 主流程（9 步）+ 欄位→節次對照 + 交付前檢查
│   ├── scripts/
│   │   ├── read_estimate.py          # 估算表（xlsx／md）→ JSON / 大綱（工時估算表專用，懂欄位語意）
│   │   ├── init_progress.py          # 估算表 → progress.md（可安全重跑）
│   │   └── git_gate.py               # git 控管：preflight／commit／verify hook／revert／分支與標記
│   ├── references/
│   │   ├── estimate-input.md         # 估算表輸入格式（xlsx／md）、warnings 處理、非標準來源
│   │   ├── clarifying-questions.md   # 追問協議：事實自己查、只問決策、一輪問完
│   │   ├── agents-md-sections.md     # 13 節逐節撰寫指引，含好／壞對照
│   │   └── skill-mapping.md          # §3 技能對應原則
│   └── assets/
│       └── AGENTS.template.md        # 13 節骨架範本
├── skills/read-excel/
│   ├── SKILL.md                      # 唯讀讀取任意 .xlsx／.xlsm，不假設表格結構
│   └── scripts/
│       └── read_excel.py             # 列工作表 / 傾印內容（md／json）/ 展開合併儲存格
├── skills/create-todo/
│   ├── SKILL.md                      # 盤點建議 → 待辦清單（估算表版式，xlsx 或 markdown）的流程與分類規則
│   ├── scripts/
│   │   ├── build_todo.py             # spec.json + 範本估算表 → 待辦清單 xlsx（樣式、合併、小計公式、Notes）
│   │   └── check_todo.py             # 交付前檢查（機敏字、數量、小計／總計驗算、LibreOffice 重算）
│   └── references/
│       └── spec-format.md            # spec.json 格式與從盤點文件抽取成員清單的範例
├── skills/freedom-reports/
│   ├── SKILL.md                      # 從模板副本產出 PPTX 的工作流程
│   ├── scripts/
│   │   └── deck_utils.py             # list_layouts / list_slides / find_layout / duplicate_slide / copy_shape 等
│   ├── references/
│   │   ├── template_map.md           # 模板 6 頁既有投影片 + 常用 layout 名稱 + 版本與更新方式
│   │   └── from-inventory-docs.md    # 盤點文件（doc/、progress.md）→ 健檢報告簡報
│   └── assets/
│       └── 自由系統簡報模板_2021.pptx  # 公司官方模板（只複製，不直接編輯）
├── skills/incident-closure/
│   └── SKILL.md                      # 專案檔案 → 五段式簡易結案紀錄（對話或 doc/<案名>-結案紀錄.md）
├── skills/issue-to-deploy/
│   ├── SKILL.md                      # issue → 修復 → 測試 → 上線的建置步驟、驗證方式與設計理由
│   ├── scripts/
│   │   └── init_pipeline.py          # 範本 + 專案設定 → workflow、deploy.md（不覆寫既有檔案，預設不關自動部署）
│   └── assets/
│       ├── deploy.template.md        # 部署說明文件範本
│       └── workflows/                # 六個 GitHub Actions workflow 範本
├── skills/video-voiceover/
│   ├── SKILL.md                      # 旁白配音流程：選聲音、讓它像人講話、修唸錯的字、混音標準
│   └── scripts/
│       ├── setup.sh                  # 安裝語音工具與模型（~/.cache/video-voiceover）
│       ├── speak.py                  # voiceover.json → 逐句錄音（線上 edge／離線 qwen）
│       ├── check.py                  # 逐句聽寫，列出長度、停頓、語調起伏
│       └── mix.mjs                   # 加減停頓、壓低配樂、輸出影片並檢查長度與音量
├── examples/
│   ├── AWS健檢工時估算(範例假資料).xlsx  # 可直接試跑的假資料估算表（xlsx）
│   └── Azure儲存體健檢工時估算(範例假資料).md  # 同上（markdown 格式）
├── tests/
│   └── test_skills.py                # 技能腳本的冒煙測試（只用 examples/ 假資料）
├── output/                           # 本機產出（不進版控）
└── context/                          # 專案來源資料（不進版控）
```

想先試跑不必準備真實估算表，直接用 `examples/` 下的假資料（xlsx 與 markdown 各一份）：

```bash
python skills/create-agents/scripts/read_estimate.py "examples/AWS健檢工時估算(範例假資料).xlsx" --format md
python skills/create-agents/scripts/read_estimate.py "examples/Azure儲存體健檢工時估算(範例假資料).md" --format md
```

## 測試

改完任何一支腳本，在 repo 根目錄跑一次：

```bash
python -m unittest discover -s tests -v
```

只用標準函式庫，以 CLI 呼叫各腳本（測的就是代理人實際會下的指令），約 20 秒。涵蓋：

- `read_estimate.py`：xlsx／md 範例解析、md 欄名寫錯或沒寫欄名時收進 `extra` 並示警、總計列不蓋掉小計
- `init_progress.py`：展開列數、重跑保留狀態、估算表刪掉的項目移到「估算表已無此項」
- `git_gate.py`：在暫存目錄建 repo 走一輪——非 repo 時降級、原子提交只含宣告的檔案、revert 後交付物與狀態一起退回、`data/` 與帳密被擋且暫存區不殘留、hook 擋下 progress.md 新增列與不合格式的 commit 訊息、「修正」與 `[skills]` commit 不得改狀態、估算表與專案內技能可進版控而 `context/` 其他檔案與本機設定被擋、技能 symlink／junction 被擋（沒裝 git 時自動略過）
- `build_todo.py`／`check_todo.py`：md 與 xlsx 產出後能通過檢查並被讀回成估算表、數字被改壞時檢查會 FAIL、格式不符／數量與清單不一致／項次重複時拒絕產出
- `build_estimate.py`：md 與 xlsx 產出後能被讀回成估算表、沒寫的數量不會被補、重複項次／非數字數量／帳密值會被擋下
- `read_excel.py`：列工作表、傾印 JSON
- `deck_utils.py`：在模板副本上複製、新增、刪除投影片後存檔重開（沒裝 python-pptx 時自動略過）
- `init_pipeline.py`：產出沒有殘留欄位、預設不碰 `vercel.json`、關閉自動部署時保留其他設定、檔案已存在或參數格式不對時什麼都不寫

需要 openpyxl；`check_todo.py` 找得到 LibreOffice 時會順便跑公式重算，找不到只會是 WARN、不影響測試結果。
測試只讀 `examples/` 的假資料，不讀 `context/`——那是客戶資料、不進版控，CI 或別人 clone 下來也跑得動。
