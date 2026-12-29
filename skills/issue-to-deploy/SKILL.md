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
  --preview-url https://<測試網域> --prod-url https://<正式網域> --dry-run
```

看過 `--dry-run` 的結果再拿掉它執行。檔案已存在時腳本會拒絕，先看過既有內容、
問過使用者才用 `--force`。`vercel.json` 是合併，不會蓋掉既有設定。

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

## 尚未實際跑過的部分

範本取自一個實際運作的專案（個人帳號、私有 repo、Next.js）。以下幾項寫好了但還沒有實際執行過，
第 7 步要特別確認，跑過之後就更新這一段：

- 用 **approve** 上線（`approve-release.yml`）。用 merge 上線的路徑有跑過。
- 自動把審查者設為 reviewer（`claude-fix.yml`、`preview.yml`）。失敗只會少一個通知。
- `preview.yml` 找不到 `main` 時的錯誤訊息。
- 以參數指定審查者，包括 repo 屬於組織的情況。原專案是比對 repo 擁有者。
- 在全新的 repo 從頭走完整套步驟。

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
