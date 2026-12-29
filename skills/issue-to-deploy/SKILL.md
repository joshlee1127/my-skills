---
name: issue-to-deploy
description: 在 GitHub 與 Vercel 專案建立「issue → Claude 修復 → approve → 測試環境 → 上線 PR → approve → 正式環境」的自動化部署流程，用取自實際專案的 GitHub Actions 範本產生，不從頭手寫。使用者說「建立自動部署流程」「issue 自動修復」「讓 Claude 修 issue 發 PR」「approve 後部署到 Vercel」「develop 測試、main 上線」「照上次那套 CI/CD 再做一個」時使用；既有流程出問題（approve 沒反應、上線 PR 沒出現、main 被刪、Claude 沒開 PR）也用這份排查。只適用 npm 專案部署到 Vercel。
---

# 從 issue 到上線

## 產出的流程

```
issue 加 claude 標籤 ─▶ Claude 修復、開 PR 到 develop ─▶【人 approve】─▶ 合併進 develop
   ─▶ 部署測試環境 ─▶ 自動開 develop → main 的上線 PR ─▶【人 approve 或 merge】─▶ 部署正式環境
```

兩道人工關卡是這套流程的重點：修復是 AI 寫的，approve 是上線前唯一的人工檢查。
**不要代替使用者 approve 或合併上線 PR**，也不要為了省事把關卡拿掉；使用者明確要求改流程時才改。

## 流程

以下以新專案為準。專案已經在線上、或已有部署流程時，**先讀「導入現有專案」**，步驟順序不同。

### 1. 查現況

```bash
git status -sb; git remote -v; git branch -a
gh auth status; vercel whoami; vercel teams ls
gh repo view --json nameWithOwner,visibility,defaultBranchRef
npm run lint && npm run build
```

lint 或 build 沒過就先停下來，流程的 CI 跑的是同樣的指令。
`gh` 登入多個帳號時，確認作用中的是 repo 擁有者。

### 2. 只問需要使用者決定的事

一次問完，查得到的不要問：

- **公開或私有**（還沒有 repo 時）。公開代表程式碼、issue、Actions 紀錄所有人都看得到。
  私有 repo 在 GitHub 免費方案不能設分支保護。Vercel Hobby 對私有 repo 的 commit 作者有限制，
  實際會不會擋要以第一次 bot 合併後的部署為準。
- **誰能 approve**。必須是個人帳號；repo 屬於組織時不能填組織名稱。
- **正式與測試網域**。沒有就用 `*.vercel.app`。
- **Claude 的登入方式**。範本用訂閱的 `CLAUDE_CODE_OAUTH_TOKEN`；要用 API key 就把
  `claude-fix.yml` 的 `claude_code_oauth_token` 換成 `anthropic_api_key`。

### 3. 核對版本

範本寫下時可用，之後可能過期。用官方文件確認，不要憑記憶：
`actions/checkout`、`actions/setup-node`、`anthropics/claude-code-action` 的主版號，
Vercel CLI 主版號、Vercel 支援的 Node.js 版本、模型 ID。

### 4. 產生檔案

```bash
python <技能路徑>/scripts/init_pipeline.py --approver <帳號> --vercel-project <專案> \
  --preview-alias <專案>-develop-<team>.vercel.app \
  --preview-url https://<測試網域> --prod-url https://<正式網域> --disable-git-deploy --dry-run
```

看過 `--dry-run` 的結果再拿掉它執行。檔案已存在時腳本會拒絕，先看過既有內容、
問過使用者才用 `--force`。

`--disable-git-deploy` 會在 `vercel.json` 關閉 Vercel 的 Git 自動部署，其他設定保留。
**只有新專案在這一步就加**；沒加時腳本完全不碰 `vercel.json`。

`--preview-alias` 是 workflow 會主動指派的 `*.vercel.app` 網址，名稱帶上 team 避免撞名。
自訂測試網域放 `--preview-url`，並在 Vercel 把它綁到 Preview 的 `develop` 分支。

### 5. 建立遠端設定

順序有關係：Claude App 要求 workflow 已經在預設分支上。

1. 還沒有 repo 就用 `gh repo create <帳號>/<repo> --private`（或 `--public`）建立。
2. `vercel link --yes --project <專案>`。它可能在 `.gitignore` 加重複規則，也會產生 `.env.local`，
   確認 `.vercel`、`.env*` 都被忽略。
3. 執行 `vercel pull --yes`，看 `.vercel/project.json` 的 `settings.framework`。若是 `null`，
   在 `vercel.json` 補上 `framework`（例如 `"nextjs"`），否則 `vercel build` 可能用錯建置方式。
4. commit 後推送 `main`，再從它建立 `develop` 並推送，讓兩邊起點一致。
   這時還沒有 secrets，推送 `develop` 觸發的 `preview.yml` 會失敗，屬於預期，第 7 步會重跑。
5. 預設分支設為 `develop`（`Closes #N` 只對預設分支有效）。
6. 設定 variables `VERCEL_ORG_ID`、`VERCEL_PROJECT_ID`（值在 `.vercel/project.json`），建立 `claude` 標籤。
7. 允許 Actions 建立 PR，預設權限維持唯讀：

   ```bash
   gh api -X PUT repos/<帳號>/<repo>/actions/permissions/workflow \
     -f default_workflow_permissions=read -F can_approve_pull_request_reviews=true
   ```

8. 查 `gh api repos/<帳號>/<repo>/rulesets`。能用就提議替 `main`、`develop` 設定禁止刪除、
   必須經過 PR、CI 必須通過；回 403 就告訴使用者目前方案不支援，沒有東西會擋直接推送或刪除分支。
   approve 數不要設為必要：使用者不能 approve 自己開的 PR，會把自己卡住。

### 6. 請使用者做的事

一次列清楚。**不要請使用者把 token 貼到對話裡**：

```
1. 到 https://github.com/apps/claude 安裝，並選取這個 repo
2. claude setup-token，再執行 gh secret set CLAUDE_CODE_OAUTH_TOKEN
3. vercel tokens create "<專案> CI" --project <專案>，再執行 gh secret set VERCEL_TOKEN
```

使用者說好了之後，用 `gh secret list` 確認兩個名稱都在再往下走。

### 7. 驗證

1. `gh workflow run deploy.yml`、`gh workflow run preview.yml`，確認兩個網址都有回應。
2. 用真實的小問題開測試 issue 並加標籤，看 PR 內容，確認沒有動到 `.github/`。
3. 請使用者 approve，再確認：合併、issue 關閉、測試環境更新、上線 PR 出現，而正式網站沒變。
4. 請使用者 approve 上線 PR，確認正式網站更新。

approve 和 merge 是兩條不同的路，**只測過其中一條就不能說另一條也通過**。
使用者說「approve 了」時，先用 `gh pr view <編號> --json reviews,mergedBy` 看實際紀錄，
手機上很容易按成 Merge。

## 導入現有專案

原則：**新流程驗證過之前，不關掉原本的部署方式**。先關再驗證，中間推 `main` 就不會更新網站。

### 先盤點，不改任何東西

| 檢查 | 不符合時 |
| --- | --- |
| 用 npm、專案在 repo 根目錄 | pnpm、yarn、monorepo 要先改範本的安裝與 build 步驟 |
| 正式分支是 `main`，而且 Vercel 的 Production Branch 也是 | 分支名稱寫死在範本裡，要先和使用者決定改名或改範本 |
| `develop` 還不存在，或內容和 `main` 一致 | 已有未上線的內容時先問使用者，不要覆蓋 |
| 現有 workflow | 列出哪些會部署、哪些與範本同名、原本的 CI 跑哪些測試 |
| 未合併的 PR | 目標是 `main` 的要請使用者決定改到 `develop` 或先處理完 |
| build 用到的環境變數（`vercel env ls`） | Sensitive 變數可能無法由 `vercel pull` 取得，要另外設成 GitHub secrets 並傳給 build |
| Preview 環境連到哪個資料庫、誰執行 migration | 測試環境連到正式資料庫時先停下來；範本不處理 migration |

把結果和會變動的地方告訴使用者，同意後再動手。

### 步驟

1. **準備遠端設定**：完成第 5 步的 variables、標籤與 Actions 權限，以及第 6 步的 App 與 secrets。
   從 `main` 建立 `develop` 並推送。預設分支改成 `develop` 會影響其他協作者，先說明再改。
2. **產生檔案**：開分支執行腳本，**不加 `--disable-git-deploy`**。有同名檔案時不要用 `--force`，
   把 `package.json`、`package-lock.json`、`vercel.json`（如果有）複製到暫存資料夾，用 `--out` 產生在那裡再手動合併。
   原本 CI 的測試要併進 `ci.yml`，合併前的檢查才會包含它們；
   `ci.yml` 必須保留 `workflow_call` 與 `workflow_dispatch`。
3. **避免重複部署**：原本就用 Actions 部署的，讓舊 workflow 不要監聽 `develop`，正式環境的部分先留著。
   Vercel 的 Git 自動部署會讓 `develop` 多部署一次，過渡期可以接受。
4. **驗證測試環境**：發 PR 到 `develop`，由使用者合併，再走第 7 步的第 2、3 項。
   這段期間**不要合併上線 PR，也不要執行 `deploy.yml`**：它會直接更新正式網站。
5. **預演正式 build**：在本機的 `main` 執行，確認正式環境的變數齊全，且不會切換正式網域：

   ```bash
   vercel pull --yes --environment=production
   vercel build --prod
   vercel deploy --prebuilt --prod --skip-domain
   ```

   這個部署用的是正式環境的變數與資料庫，只檢查頁面，不要做會寫入資料的操作。
   本機通過不代表 Actions 一定通過，Sensitive 變數與作業系統都可能不同。
6. **切換**：記下目前的正式部署網址（`vercel ls <專案> --environment production`），再發一個 PR 到 `develop`：
   - `vercel.json` 加上 `"git": { "deploymentEnabled": false }`，保留其他設定
   - 停用舊的正式部署 workflow
   - 把 `deploy.md` 裡「尚未由這套流程關閉」那句改成已關閉

   合併後，由使用者 approve 或 merge 上線 PR。設定跟著 commit 走，所以 `main` 在這次上線之前仍維持原本的部署方式。
7. **確認**：正式網站是新版本、同一個 commit 只部署一次。確認後才刪除舊的 workflow 檔案。

### 切換失敗時

- **網站壞了**：`vercel rollback <剛才記下的網址>`。修好後要執行 `vercel promote <新的部署網址>`，網站才會更新。
- **部署沒成功、網站還是舊版**：不用 rollback，看 Actions 的錯誤，修好後重跑。
- **要退回原本的流程**：還原切換那個 PR，並讓它進到 `main`；Git 自動部署與舊 workflow 就會恢復。

## 尚未實際跑過的部分

範本取自一個實際運作的專案（個人帳號、私有 repo、Next.js）。以下幾項寫好了但還沒有實際執行過，
第 7 步要特別確認，跑過之後就更新這一段：

- 用 **approve** 上線（`approve-release.yml`）。用 merge 上線的路徑有跑過。
- 自動把審查者設為 reviewer（`claude-fix.yml`、`preview.yml`）。失敗只會少一個通知。
- `preview.yml` 找不到 `main` 時的錯誤訊息。
- 以參數指定審查者，包括 repo 屬於組織的情況。原專案是比對 repo 擁有者。
- 在全新的 repo 從頭走完整套步驟。
- 「導入現有專案」的整個流程。

## 改範本前要知道的事

這些設計看起來多餘，拿掉就會壞：

| 設計 | 原因 |
| --- | --- |
| 部署用 `workflow_call` 直接呼叫 | `GITHUB_TOKEN` 做的合併不會觸發 `push` |
| 上線 PR 另外執行 `gh workflow run ci.yml` | `GITHUB_TOKEN` 開的 PR，CI 會停在等待核准 |
| `claude-fix.yml` 不傳 `github_token` | PR 要由 Claude App 開，CI 才會觸發，使用者也才能 approve |
| 用 `prompt` 明寫 `gh pr create` | action 預設只推分支，不開 PR |
| `deploy.yml` 不監聽 `push` | 誤推 `main` 才不會直接上線 |
| `vercel.json` 關閉 Git 部署 | 否則 Vercel 與 Actions 會各部署一次 |
| 合併加 `--match-head-commit` | approve 之後才推的 commit 不會混進去 |
| 上線 PR 用 merge commit | 兩個長期分支 squash 後歷史會分岔 |
| 合併後明確關閉 issue | 自動合併後 `Closes #N` 不一定生效 |
| 更新 PR 用 REST API | `gh pr edit` 在 Actions 的 token 下可能因權限範圍失敗 |

Claude App 本身可能有修改 workflow 的權限，禁止改 `.github/` 只是指示，不是技術封鎖。
提醒使用者 approve 前看一下檔案清單。

## 排查

產出的 `deploy.md` 有完整的疑難排解表。最常見的三個：

- **approve 後沒反應**：看 `reviews` 是不是空的、帳號是不是指定的審查者。
- **上線 PR 沒出現**：先看是不是已經有一個開著，新內容會加在裡面；再看 `main` 還在不在。
- **`main` 不見了**：多半是合併 `main` → `develop` 的 PR 後按了 Delete branch。
  從最後一次上線的 merge commit 重建：`git push origin <commit>:refs/heads/main`。
  上線後本來就不需要把 `main` 合併回 `develop`。

自訂網域打不開但 `*.vercel.app` 正常時，先比對公開 DNS 與本機 DNS，常是內部 DNS 快取了查無結果。

## 回報

分開講「已驗證」與「已建置但沒跑過」。附上兩個網址、上線 PR 連結，以及使用者下一步要按哪裡。
