#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 assets/ 的範本代入專案設定，寫進專案的 .github/workflows/ 與 deploy.md。

用法（在專案根目錄）：
    python init_pipeline.py --approver <GitHub 帳號> --vercel-project <專案名稱> \
        --preview-alias <名稱>.vercel.app [--preview-url https://…] [--prod-url https://…] \
        [--model claude-opus-5-6] [--node-version 26] [--vercel-cli 69] [--out .] \
        [--disable-git-deploy] [--force] [--dry-run]

預設不碰 vercel.json，Vercel 原本的 Git 自動部署照常運作。新專案才直接加 --disable-git-deploy；
現有專案等新流程驗證過再關閉（見 SKILL.md「導入現有專案」）。

只寫本機檔案：不 commit、不 push、不碰 GitHub 與 Vercel。
先檢查全部條件才開始寫，任何一項不符就什麼都不寫。只用標準函式庫。
"""

import argparse
import json
import os
import re
import sys

ASSETS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets")
HOST = r"(?=.{1,253}$)[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+"

# 這些值會寫進 workflow 的 YAML 與 shell，所以只收明確的格式
RULES = {
    "approver": (r"[A-Za-z0-9]([A-Za-z0-9-]{0,37}[A-Za-z0-9])?", "GitHub 帳號"),
    "vercel_project": (r"[a-z0-9][a-z0-9._-]{0,99}", "Vercel 專案名稱（小寫英數、. _ -）"),
    "preview_alias": (HOST, "網域，不含 https://"),
    "preview_url": (r"https://" + HOST.replace("(?=.{1,253}$)", ""), "https:// 開頭的網址，不含路徑"),
    "prod_url": (r"https://" + HOST.replace("(?=.{1,253}$)", ""), "https:// 開頭的網址，不含路徑"),
    "model": (r"claude-[a-z0-9.-]+", "Claude 模型 ID"),
    "node_version": (r"\d{2}", "Node.js 主版號"),
    "vercel_cli": (r"\d{1,4}", "Vercel CLI 主版號"),
}


def say(text):
    sys.stdout.buffer.write((text + "\n").encode("utf-8"))
    sys.stdout.flush()


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def check_package(out):
    """workflow 固定跑 npm ci、npm run lint、npm run build，缺一個 CI 就一定失敗。"""
    path = os.path.join(out, "package.json")
    if not os.path.isfile(path):
        return ["找不到 package.json：請先建立能 build 的專案"]
    try:
        scripts = json.loads(read(path)).get("scripts") or {}
    except ValueError as e:
        return ["package.json 不是合法的 JSON：%s" % e]
    errors = ["package.json 沒有 scripts.%s" % s for s in ("lint", "build") if s not in scripts]
    if not os.path.isfile(os.path.join(out, "package-lock.json")):
        errors.append("找不到 package-lock.json：範本只支援 npm；用其他套件管理員時請手動調整範本")
    return errors


GIT_DEPLOY_OFF = "Vercel 內建的 Git 自動部署已在 `vercel.json` 關閉，避免重複部署。"
GIT_DEPLOY_ON = ("**Vercel 內建的 Git 自動部署尚未由這套流程關閉**，切換完成前，同一個 commit 可能會部署兩次，"
                 "直接推送到 `main` 也可能更新正式網站。")


def load_vercel_json(out):
    path = os.path.join(out, "vercel.json")
    data = {"$schema": "https://openapi.vercel.sh/vercel.json"}
    if os.path.isfile(path):
        data = json.loads(read(path))
        if not isinstance(data, dict) or not isinstance(data.get("git", {}), dict):
            raise ValueError("內容不是預期的物件")
    return data


def main():
    ap = argparse.ArgumentParser(description="產生 issue 到上線的部署流程檔案")
    ap.add_argument("--approver", required=True, help="唯一能 approve 與上線的 GitHub 帳號")
    ap.add_argument("--vercel-project", required=True)
    ap.add_argument("--preview-alias", required=True, help="固定的測試網域，例如 my-app-develop.vercel.app")
    ap.add_argument("--preview-url", help="顯示在 PR 與文件的測試網址，預設用 --preview-alias")
    ap.add_argument("--prod-url", help="正式網址，預設 https://<vercel-project>.vercel.app")
    ap.add_argument("--model", default="claude-opus-5-6")
    ap.add_argument("--node-version", default="26")
    ap.add_argument("--vercel-cli", default="69")
    ap.add_argument("--out", default=".")
    ap.add_argument("--disable-git-deploy", action="store_true",
                    help="在 vercel.json 關閉 Vercel 的 Git 自動部署（保留其他設定）；預設不碰")
    ap.add_argument("--force", action="store_true", help="覆寫已存在的 workflow 與 deploy.md")
    ap.add_argument("--dry-run", action="store_true", help="只檢查並列出會寫的檔案")
    a = ap.parse_args()
    a.preview_url = a.preview_url or "https://" + a.preview_alias
    a.prod_url = a.prod_url or "https://%s.vercel.app" % a.vercel_project

    errors = ["--%s 格式不對（要是%s）：%s" % (k.replace("_", "-"), hint, getattr(a, k))
              for k, (rule, hint) in RULES.items() if not re.fullmatch(rule, getattr(a, k))]
    errors += check_package(a.out)

    git_deploy_off = a.disable_git_deploy
    vercel = {}
    try:
        vercel = load_vercel_json(a.out)
        git_deploy_off = git_deploy_off or vercel.get("git", {}).get("deploymentEnabled") is False
    except ValueError as e:
        errors.append("vercel.json 無法解析：%s" % e)

    values = {
        "__GIT_DEPLOY_NOTE__": GIT_DEPLOY_OFF if git_deploy_off else GIT_DEPLOY_ON,
        "__APPROVER__": a.approver, "__VERCEL_PROJECT__": a.vercel_project,
        "__PREVIEW_ALIAS__": a.preview_alias, "__PREVIEW_URL__": a.preview_url,
        "__PROD_URL__": a.prod_url, "__MODEL__": a.model,
        "__NODE_VERSION__": a.node_version, "__VERCEL_CLI__": a.vercel_cli,
    }
    sources = {"deploy.md": os.path.join(ASSETS, "deploy.template.md")}
    workflows = os.path.join(ASSETS, "workflows")
    for name in sorted(os.listdir(workflows)):
        sources[".github/workflows/" + name] = os.path.join(workflows, name)

    files = {}
    for target, src in sources.items():
        text = read(src)
        for key, value in values.items():
            text = text.replace(key, value)
        left = sorted(set(re.findall(r"__[A-Z_]+__", text)))
        if left:
            errors.append("%s 還有沒代入的欄位：%s" % (target, "、".join(left)))
        if os.path.exists(os.path.join(a.out, target)) and not a.force:
            errors.append("%s 已存在：確認可以覆寫後再加 --force" % target)
        files[target] = text
    if a.disable_git_deploy:
        vercel.setdefault("git", {})["deploymentEnabled"] = False
        files["vercel.json"] = json.dumps(vercel, ensure_ascii=False, indent=2) + "\n"

    if errors:
        say("沒有寫入任何檔案：")
        for e in errors:
            say("  - " + e)
        return 1
    for target, text in files.items():
        if not a.dry_run:
            path = os.path.join(a.out, target)
            os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
        say(("會寫入 " if a.dry_run else "已寫入 ") + target)
    if not git_deploy_off:
        say("注意：沒有關閉 Vercel 的 Git 自動部署。新專案請加 --disable-git-deploy；"
            "現有專案等新流程驗證過再關閉。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
