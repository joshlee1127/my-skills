# 部署流程

程式碼先進 `develop` 並部署到測試環境，確認後再合併到 `main` 上線。測試環境的部署是自動的，**正式環境一定要由審查者（`__APPROVER__`）approve 或 merge 才會更新**。

| 環境 | 分支 | 網址 | 何時部署 |
|---|---|---|---|
| 測試（Preview） | `develop` | __PREVIEW_URL__ | `develop` 有更新時 |
| 正式（Production） | `main` | __PROD_URL__ | 審查者 approve 或 merge 上線 PR 後 |

測試環境受 Vercel Authentication 保護，要登入有權限的 Vercel 帳號才能看。

## 流程總覽

```mermaid
flowchart TD
    A[issue 加上 claude 標籤] --> B[Claude 修復並開 PR]
    C[開發者從 develop 開分支並發 PR] --> D
    B --> D{PR 到 develop<br/>審查者 approve 或 merge}
    D --> E[合併進 develop]
    E --> F[部署測試環境]
    F --> G[自動開啟或更新上線 PR<br/>develop → main]
    G --> H{在測試環境確認後<br/>審查者 approve 或 merge}
    H --> I[合併進 main]
    I --> J[部署正式環境]
```

## 步驟

### 1. 修改進入 `develop`

| 來源 | 做法 |
|---|---|
| Claude | issue 加上 `claude` 標籤，Claude 修復後開 PR 到 `develop` |
| 開發者 | 從 `develop` 開分支，發 PR 回 `develop` |

PR 會自動執行 CI（lint 與 build）。接著二選一：

- **Approve**：再跑一次 CI，通過後自動以 squash 合併、刪除來源分支並關閉對應的 issue。
- **Merge**：直接合併。GitHub 不允許 approve 自己開的 PR，所以自己的 PR 要用這個方式。

### 2. 部署測試環境

合併後自動部署到測試環境。部署成功後，會自動開啟「上線：develop → main」PR，內文列出這次要上線的內容。

同一時間只會有一個上線 PR。如果已經有一個開著，新的修改會加進同一個 PR，不會另外開新的。

### 3. 上線

1. 在測試環境確認結果。
2. 到上線 PR 二選一：
   - **Approve**：跑 CI，通過後自動合併並部署。如果 approve 之後 `develop` 又有新內容，會拒絕合併，需要重新 approve。
   - **Merge**：選 **Create a merge commit**，合併後立即部署。這個方式不會等 CI，請先確認 CI 已通過。
3. 到正式網址確認結果。

> **不要 squash 上線 PR，也不要刪除 `develop`。** 兩者都是長期分支，squash 會讓歷史分岔，之後容易衝突。上線後也不需要把 `main` 合併回 `develop`——那種 PR 的來源分支是 `main`，合併後按到 Delete branch 會把 `main` 刪掉。

## Workflow

都在 `.github/workflows/`：

| 檔案 | 觸發時機 | 作用 |
|---|---|---|
| `ci.yml` | PR、被其他 workflow 呼叫、手動 | lint 與 build |
| `claude-fix.yml` | issue 加上 `claude` 標籤 | Claude 修復並開 PR 到 `develop` |
| `approve-merge.yml` | 審查者 approve 進 `develop` 的 PR | CI、合併、關閉 issue、呼叫 `preview.yml` |
| `preview.yml` | `develop` 有推送、被呼叫、手動 | 部署測試環境，開啟或更新上線 PR |
| `approve-release.yml` | 審查者 approve 上線 PR | CI、合併、呼叫 `deploy.yml` |
| `deploy.yml` | 審查者 merge 進 `main` 的 PR、被呼叫、手動 | 部署正式環境 |

部署都在 GitHub Actions 上執行 `vercel build`，再用 `vercel deploy --prebuilt` 上傳結果。Vercel 內建的 Git 自動部署已在 `vercel.json` 關閉，避免重複部署。

直接推送到 `main` 不會觸發部署，這是刻意的設計。

## 手動部署

```bash
gh workflow run preview.yml   # 將目前的 develop 部署到測試環境
gh workflow run deploy.yml    # 將目前的 main 部署到正式環境
```

也可以在 GitHub 的 **Actions** 分頁選擇 workflow，按 **Run workflow**。

## 還原正式環境

**緊急時，先切回上一個部署**，不需要重新建置：

```bash
vercel ls __VERCEL_PROJECT__ --environment production   # 找出要還原的部署網址
vercel rollback <部署網址>
```

這只會切換 Vercel 上的版本，`main` 的程式碼不變。可還原的範圍依 Vercel 方案而定，Hobby 只能還原到前一個正式部署。

> **還原後，新的正式部署不會自動套用到正式網址。** 修正版部署完成後，要執行 `vercel promote <新的部署網址>`，網站才會更新，之後的部署也才會恢復自動上線。

**接著修正程式碼**：從 `develop` 開分支，用 `git revert <commit>` 還原有問題的修改，再走一次正常流程上線。

## 必要設定

重建環境或更換 repo 時需要以下設定。

**GitHub Actions secrets**

| 名稱 | 用途 | 取得方式 |
|---|---|---|
| `VERCEL_TOKEN` | 部署到 Vercel | `vercel tokens create "__VERCEL_PROJECT__ CI" --project __VERCEL_PROJECT__` |
| `CLAUDE_CODE_OAUTH_TOKEN` | 執行 Claude 修復 | `claude setup-token` |

用 `gh secret set <名稱>` 設定，並在提示出現時貼上，不要寫進指令或檔案。

**GitHub Actions variables**

`VERCEL_ORG_ID` 與 `VERCEL_PROJECT_ID`，執行 `vercel link` 後可在 `.vercel/project.json` 找到。

**其他**

- 安裝 [Claude GitHub App](https://github.com/apps/claude)，並允許存取這個 repo。
- **Settings → Actions → General** 勾選允許 GitHub Actions 建立 PR。
- 預設分支設為 `develop`，否則 PR 裡的 `Closes #編號` 不會連結 issue。
- 建立 `claude` 標籤。
- Vercel 專案的網域：正式網域指向 Production；自訂的測試網域指向 Preview 的 `develop` 分支。

## 疑難排解

| 狀況 | 原因與處理 |
|---|---|
| approve 後沒有動作 | 確認 PR 上有「approved these changes」紀錄，而且是 `__APPROVER__` 的帳號。只留言不算 approve。 |
| approve 後合併失敗 | approve 之後又有新 commit。看過新內容後重新 approve。 |
| 沒有出現新的上線 PR | 先看是否已有開著的上線 PR，新內容會加在裡面。沒有的話，檢查 `preview.yml` 是否執行失敗。 |
| 上線 PR 的 CI 顯示等待核准 | GitHub 對機器人所開 PR 的限制。`preview.yml` 會另外執行一次 CI，可在 Actions 查看結果。 |
| 加了標籤但 Claude 沒開 PR | 查看 issue 留言。資訊不足時，Claude 會留言說明而不開 PR。補充後移除並重新加上 `claude` 標籤。 |
| 開上線 PR 時找不到 `main` | `main` 被 **Delete branch** 刪掉了。找出最後一次上線的 merge commit，執行 `git push origin <commit>:refs/heads/main` 重建，再重跑失敗的 workflow。 |
| 測試網址要求登入 | 正常行為，由 Vercel 的 Deployment Protection 控制。 |

部署紀錄可在 GitHub 的 **Actions** 分頁或 Vercel 專案的 **Deployments** 查看。

## 分支保護

GitHub 方案支援時，請對 `main` 與 `develop` 設定禁止刪除、必須經過 PR、CI 必須通過。私有 repo 需要付費方案才能使用；沒有設定時，GitHub 不會阻擋直接推送、刪除分支，或在 CI 失敗時合併。
