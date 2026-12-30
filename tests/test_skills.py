#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""技能腳本的冒煙測試：一個指令確認改完沒有把既有流程弄壞。

用法（在 repo 根目錄）：
    python -m unittest discover -s tests -v
    python tests/test_skills.py            # 同上

只用標準函式庫（unittest），以子行程呼叫各腳本的 CLI——測的就是代理人實際會下的指令。
需要 openpyxl；python-pptx 沒裝時 freedom-reports 的測試會自動略過。
輸入只用 examples/ 下的假資料與測試內產生的暫存檔，不讀 context/（客戶資料、不進版控）。
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILLS = os.path.join(ROOT, "skills")
EXAMPLES = os.path.join(ROOT, "examples")

READ_ESTIMATE = os.path.join(SKILLS, "create-agents", "scripts", "read_estimate.py")
INIT_PROGRESS = os.path.join(SKILLS, "create-agents", "scripts", "init_progress.py")
GIT_GATE = os.path.join(SKILLS, "create-agents", "scripts", "git_gate.py")
BUILD_TODO = os.path.join(SKILLS, "create-todo", "scripts", "build_todo.py")
CHECK_TODO = os.path.join(SKILLS, "create-todo", "scripts", "check_todo.py")
READ_EXCEL = os.path.join(SKILLS, "read-excel", "scripts", "read_excel.py")
BUILD_ESTIMATE = os.path.join(SKILLS, "create-estimate", "scripts", "build_estimate.py")
INIT_PIPELINE = os.path.join(SKILLS, "issue-to-deploy", "scripts", "init_pipeline.py")
MIX = os.path.join(SKILLS, "video-voiceover", "scripts", "mix.mjs")
DECK_UTILS_DIR = os.path.join(SKILLS, "freedom-reports", "scripts")
PPTX_TEMPLATE = os.path.join(SKILLS, "freedom-reports", "assets", "自由系統簡報模板_2021.pptx")

XLSX_EXAMPLE = os.path.join(EXAMPLES, "AWS健檢工時估算(範例假資料).xlsx")
MD_EXAMPLE = os.path.join(EXAMPLES, "Azure儲存體健檢工時估算(範例假資料).md")

SPEC = {
    "title": "範例 建議待辦清單",
    "list_label": "帳戶",
    "notes": ["本表所列皆為建議，盤點期間未做任何變更。"],
    "categories": [
        {"name": "1. 診斷 Log 啟用（承盤點 1.3）", "items": [
            {"no": "1.1", "task": "規劃診斷 Log 目的地", "qty": 1, "unit": "式",
             "note": "決定 workspace 與保留天數。\n依據：doc/1.3.md §3",
             "acceptance": "客戶確認 workspace", "l2_minutes": 120, "basis": "規劃"},
            {"no": "1.2", "task": "高優先帳戶建立診斷設定", "members": ["acc01", "acc02", "acc03"],
             "acceptance": "Portal 可見設定", "l2_minutes": 10, "basis": "CLI 批次"},
        ]},
        {"name": "2. 原估算延後項目", "items": [
            {"no": "2.1", "task": "temp/ 自動清理（原估算 2.3）", "qty": 1, "unit": "式",
             "acceptance": "規則可查詢\n範圍僅限 temp/", "l2_minutes": 180, "basis": "含備份 policy"},
        ]},
    ],
}


def run(*args):
    """執行腳本，回傳 (exit code, stdout+stderr 文字)。腳本一律輸出 UTF-8 位元組。"""
    p = subprocess.run([sys.executable, *args], capture_output=True, cwd=ROOT,
                       env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    out = (p.stdout + p.stderr).decode("utf-8", errors="replace")
    return p.returncode, out


class TempDirCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="skills-test-")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def path(self, name):
        return os.path.join(self.tmp, name)

    def write(self, name, text):
        p = self.path(name)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)
        return p

    def ok(self, *args):
        code, out = run(*args)
        self.assertEqual(code, 0, out)
        return out

    def estimate(self, path):
        """用 read_estimate.py 解析成 dict。"""
        out_json = self.path("estimate.json")
        self.ok(READ_ESTIMATE, path, "--out", out_json)
        with open(out_json, encoding="utf-8") as f:
            return json.load(f)


def items_of(data):
    return [it for c in data["categories"] for it in c["items"]]


# ------------------------------------------------------------------ create-agents

class ReadEstimateTest(TempDirCase):
    def test_xlsx_example(self):
        data = self.estimate(XLSX_EXAMPLE)
        self.assertEqual(data["warnings"], [])
        self.assertEqual(len(data["categories"]), 11)
        self.assertEqual(len(items_of(data)), 104)

    def test_md_example(self):
        data = self.estimate(MD_EXAMPLE)
        self.assertEqual(data["warnings"], [])
        self.assertEqual(data["sheet"], "Azure 儲存體健檢工時估算表（範例假資料）")
        self.assertEqual([c["category"] for c in data["categories"]], ["1. 前置作業", "2. 儲存體盤點"])
        self.assertEqual([c["hours"] for c in data["categories"]],
                         [{"工時": "1.5 小時"}, {"工時": "5 小時"}])
        first = data["categories"][0]["items"][0]
        self.assertEqual(first["no"], "1.1")
        self.assertEqual(first["task"], "健檢標的訂閱確認")
        self.assertEqual(first["quantity"], "2 訂閱")
        self.assertEqual(len(first["note"]), 2)  # 下一層條列 = 多行備註
        self.assertEqual(len(first["acceptance"]), 1)
        self.assertIn("工時", first["hours"])

    def test_md_messy_content_goes_to_extra_with_warnings(self):
        src = self.write("messy.md", "\n".join([
            "# 測試", "", "## 1. 前置", "",
            "### 1.1 權限", "- 作業數量：1", "- 驗收項目：可登入", "- 交付物：報告一份", "- 隨手寫的一句", "",
            "### 1.2 沒有驗收", "- 項目備註：無", "",
            "小計工時：3 小時", "", "總計工時：99 小時", "",
        ]))
        data = self.estimate(src)
        joined = "\n".join(data["warnings"])
        self.assertIn("交付物", joined)            # 欄名對不上
        self.assertIn("未標欄名", joined)          # 條列沒寫欄名
        self.assertIn("下列作業項目沒有驗收項目：沒有驗收", joined)
        extra = {e["column"]: e["value"] for e in items_of(data)[0]["extra"]}
        self.assertEqual(extra["交付物"], ["報告一份"])
        self.assertEqual(extra["(未標欄名)"], ["隨手寫的一句"])
        # 總計不能蓋掉最後一個分類的小計
        self.assertEqual(data["categories"][0]["hours"], {"工時": "3 小時"})


    def test_md_soft_wrapped_lines_join_previous_value(self):
        src = self.write("wrap.md", "\n".join([
            "# T", "", "## 1. A", "", "### 1.1 x",
            "- 驗收項目：每個帳戶都標明是否", "  啟用診斷 Log",
            "- 項目備註：", "  - 使用 Azure", "    Portal 查詢", "  - 第二點",
            "- 工時：2 小時", "  （含整理）", "",
        ]))
        data = self.estimate(src)
        it = items_of(data)[0]
        self.assertEqual(it["acceptance"], ["每個帳戶都標明是否啟用診斷 Log"])
        self.assertEqual(it["note"], ["使用 Azure Portal 查詢", "第二點"])
        self.assertEqual(it["hours"], {"工時": "2 小時（含整理）"})
        self.assertEqual(data["warnings"], [])


class InitProgressTest(TempDirCase):
    def test_expands_every_item(self):
        progress = self.path("progress.md")
        self.ok(INIT_PROGRESS, MD_EXAMPLE, "--out", progress, "--date", "2026-01-01")
        with open(progress, encoding="utf-8") as f:
            text = f.read()
        self.assertIn("覆蓋率：0 / 5 項已完成", text)
        self.assertEqual(text.count("| 未開始 |"), 5)

    def test_rerun_keeps_status_and_flags_removed_items(self):
        progress = self.path("progress.md")
        self.ok(INIT_PROGRESS, MD_EXAMPLE, "--out", progress)
        with open(progress, encoding="utf-8") as f:
            text = f.read()
        text = text.replace("| 1.1 | 健檢標的訂閱確認 | 未開始 |  |  |",
                            "| 1.1 | 健檢標的訂閱確認 | 已完成 | 2026-01-02 | 已確認 |")
        with open(progress, "w", encoding="utf-8") as f:
            f.write(text)

        # 估算表改版：刪掉 2.3
        with open(MD_EXAMPLE, encoding="utf-8") as f:
            est = f.read()
        cut = est.index("### 2.3")
        revised = self.write("revised.md", est[:cut] + "小計工時：3 小時\n")
        self.ok(INIT_PROGRESS, revised, "--out", progress)

        with open(progress, encoding="utf-8") as f:
            text = f.read()
        self.assertIn("| 1.1 | 健檢標的訂閱確認 | 已完成 | 2026-01-02 | 已確認 |", text)
        self.assertIn("覆蓋率：1 / 4 項已完成", text)
        orphan = text[text.index("估算表已無此項"):]
        self.assertIn("temp/ 自動清理", orphan)


class GitGateTest(TempDirCase):
    """git_gate.py：在暫存目錄建一個專案 repo，走一輪 preflight → 原子提交 → hook 擋下 → 回溯。"""

    def setUp(self):
        super().setUp()
        if not shutil.which("git"):
            self.skipTest("沒有 git")
        self.repo = self.path("proj")
        os.makedirs(os.path.join(self.repo, "doc"))
        os.makedirs(os.path.join(self.repo, "data"))
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "test@example.com")
        self.git("config", "user.name", "test")
        self.git("config", "core.autocrlf", "false")
        self.ok(INIT_PROGRESS, MD_EXAMPLE, "--out", self.file("progress.md"), "--date", "2026-01-01")
        self.put(".gitignore", "data/\n")
        self.put("AGENTS.md", "# AGENTS\n")
        self.gate("install-hooks")
        self.git("add", ".gitignore", "AGENTS.md", "progress.md", ".githooks")
        self.git("commit", "-q", "-m", "[init] 技能產出初始檔案")

    def file(self, name):
        return os.path.join(self.repo, name)

    def put(self, name, text):
        with open(self.file(name), "w", encoding="utf-8") as f:
            f.write(text)

    def git(self, *args):
        p = subprocess.run(["git", "-c", "core.quotepath=off", *args], cwd=self.repo, capture_output=True,
                           env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        return p.returncode, (p.stdout + p.stderr).decode("utf-8", errors="replace")

    def gate(self, *args, expect=0):
        code, out = run(GIT_GATE, "--repo", self.repo, *args)
        self.assertEqual(code, expect, out)
        return out

    def set_status(self, no, status, done):
        with open(self.file("progress.md"), encoding="utf-8") as f:
            text = f.read()
        text = re.sub(r"^\| %s \| ([^|]+?) \| [^|]+ \| [^|]* \|" % re.escape(no),
                      lambda m: "| %s | %s | %s | 2026-01-02 |" % (no, m.group(1), status), text, flags=re.M)
        text = re.sub(r"覆蓋率：\d+ / ", "覆蓋率：%d / " % done, text)
        self.put("progress.md", text)

    def test_preflight_degrades_outside_repo(self):
        lonely = self.path("lonely")
        os.makedirs(lonely)
        code, out = run(GIT_GATE, "--repo", lonely, "preflight")
        self.assertEqual(code, 2, out)
        self.assertIn("[DEGRADE]", out)

    def test_atomic_commit_then_revert(self):
        self.assertIn("基準 commit", self.gate("preflight", "--item", "1.1"))
        self.put("doc/1.1.md", "訂閱清單\n")
        self.set_status("1.1", "已完成", 1)
        self.gate("commit", "--item", "1.1", "--kind", "完成", "--summary", "訂閱確認",
                  "--files", "doc/1.1.md", "--verified", "ok")
        _, files = self.git("show", "--name-only", "--format=", "HEAD")
        self.assertEqual(sorted(files.split()), ["doc/1.1.md", "progress.md"])
        _, sha = self.git("rev-parse", "--short", "HEAD")
        self.assertIn("1.1", self.gate("log", "--item", "1.1"))

        self.gate("revert", sha.strip())
        with open(self.file("progress.md"), encoding="utf-8") as f:
            self.assertIn("覆蓋率：0 / 5 項已完成", f.read())
        self.assertFalse(os.path.exists(self.file("doc/1.1.md")))

    def test_blocks_data_and_secrets_without_leaving_staged_files(self):
        self.put("data/raw.json", "{}")
        self.put("doc/s.md", "password = Hunter2xx\n")
        out = self.gate("commit", "--item", "1.1", "--kind", "修正", "--summary", "x",
                        "--files", "doc/s.md", "data/raw.json", expect=1)
        self.assertIn("data/ 是原始輸出", out)
        out = self.gate("commit", "--item", "1.1", "--kind", "修正", "--summary", "x",
                        "--files", "doc/s.md", expect=1)
        self.assertIn("疑似帳密指派", out)
        _, staged = self.git("diff", "--cached", "--name-only")
        self.assertEqual(staged.strip(), "")

    def test_hook_blocks_scope_creep_and_bad_message(self):
        with open(self.file("progress.md"), "a", encoding="utf-8") as f:
            f.write("| 9.9 | 偷渡項目 | 未開始 |  |  |\n")
        self.git("add", "progress.md")
        code, out = self.git("commit", "-q", "-m", "[1.1] 修正：順手加一列")
        self.assertNotEqual(code, 0, out)
        self.assertIn("不得新增估算表上沒有的列", out)
        self.git("reset", "-q")
        self.git("checkout", "-q", "progress.md")

        self.put("doc/a.md", "a\n")
        self.git("add", "doc/a.md")
        code, out = self.git("commit", "-q", "-m", "update stuff")
        self.assertNotEqual(code, 0, out)
        self.assertIn("要以 [項次] 開頭", out)

    def test_estimate_and_project_skills_travel_with_repo(self):
        os.makedirs(self.file("context"))
        shutil.copyfile(MD_EXAMPLE, self.file("context/task.md"))
        self.put("context/客戶架構圖.pdf", "pdf")
        os.makedirs(self.file(".agents/skills/demo"))
        self.put(".agents/skills/demo/SKILL.md", "# demo\n")
        self.put("skills-lock.json", '{"version": 1}\n')
        self.gate("install-hooks", "--allow", "context/task.md")
        self.put("AGENTS.md", "# AGENTS\n\n§3 已安裝 demo\n")
        self.git("add", ".githooks", "context/task.md", ".agents/skills", "skills-lock.json", "AGENTS.md")
        code, out = self.git("commit", "-q", "-m", "[skills] 安裝 demo、同步 AGENTS.md §3")
        self.assertEqual(code, 0, out)

        self.git("add", "context/客戶架構圖.pdf")      # 估算表以外的 context/ 檔案不放行
        code, out = self.git("commit", "-q", "-m", "[sync] 架構圖")
        self.assertNotEqual(code, 0, out)
        self.assertIn("不在允許進版控的路徑內", out)
        self.git("reset", "-q")

        os.makedirs(self.file(".claude"), exist_ok=True)
        self.put(".claude/settings.local.json", "{}")
        self.git("add", "-f", ".claude/settings.local.json")
        code, out = self.git("commit", "-q", "-m", "[init] 本機設定")
        self.assertNotEqual(code, 0, out)
        self.assertIn("個人本機設定", out)

    def test_skills_commit_cannot_change_status(self):
        self.set_status("1.1", "已完成", 1)
        self.git("add", "progress.md")
        code, out = self.git("commit", "-q", "-m", "[skills] 安裝 demo")
        self.assertNotEqual(code, 0, out)
        self.assertIn("[skills] commit 只裝技能", out)

    def test_linked_skill_dir_is_blocked(self):
        os.makedirs(self.file(".agents/skills/demo"))
        self.put(".agents/skills/demo/SKILL.md", "# demo\n")
        os.makedirs(self.file(".claude/skills"))
        link = os.path.normpath(self.file(".claude/skills/demo"))
        target = os.path.normpath(self.file(".agents/skills/demo"))
        try:
            os.symlink(target, link, target_is_directory=True)
        except OSError:
            if os.name != "nt" or subprocess.run(["cmd", "/c", "mklink", "/J", link, target],
                                                 capture_output=True).returncode != 0:
                self.skipTest("無法建立 symlink／junction")
        self.assertIn(".claude/skills/demo 是 symlink", self.gate("preflight", expect=1))   # 工作區有新檔，exit 1
        self.git("add", ".claude/skills/demo")
        code, out = self.git("commit", "-q", "-m", "[skills] 安裝 demo")
        self.assertNotEqual(code, 0, out)
        self.assertIn("是 symlink", out)

    def test_fix_commit_cannot_change_status(self):
        self.set_status("1.2", "已完成", 1)
        self.put("doc/1.2.md", "x\n")
        out = self.gate("commit", "--item", "1.2", "--kind", "修正", "--summary", "x",
                        "--files", "doc/1.2.md", expect=1)
        self.assertIn("「修正」commit 不得改狀態", out)


# ------------------------------------------------------------------ create-todo

class CreateTodoTest(TempDirCase):
    def setUp(self):
        super().setUp()
        self.spec = self.write("spec.json", json.dumps(SPEC, ensure_ascii=False))

    def assert_reads_back(self, path):
        data = self.estimate(path)
        self.assertEqual(data["warnings"], [])
        self.assertEqual([it["no"] for it in items_of(data)], ["1.1", "1.2", "2.1"])
        return data

    def test_md_roundtrip(self):
        out = self.path("todo.md")
        self.ok(BUILD_TODO, "--spec", self.spec, "--out", out)
        check = self.ok(CHECK_TODO, out)
        self.assertIn("總計 330 分鐘", check)
        self.assertIn("[OK] 讀回成估算表", check)   # check_todo 自己找到 create-agents 並讀回
        data = self.assert_reads_back(out)
        # 小計：120 + 3×10 = 150；180。總計行不能蓋掉第二類的小計。
        self.assertEqual([c["hours"] for c in data["categories"]],
                         [{"工時": "L2 150 分鐘"}, {"工時": "L2 180 分鐘"}])
        self.assertIn("帳戶：acc01、acc02、acc03", items_of(data)[1]["note"])
        # 附註不能被讀成作業項目，也要能展開成進度表
        self.ok(INIT_PROGRESS, out, "--out", self.path("progress.md"))

    def test_md_tampered_numbers_fail(self):
        out = self.path("todo.md")
        self.ok(BUILD_TODO, "--spec", self.spec, "--out", out)
        with open(out, encoding="utf-8") as f:
            text = f.read()
        # 1.2 只有成員清單、沒有其他備註，會寫成單行「- 項目備註：帳戶：…」——這種寫法也要比對得到
        self.assertIn("- 項目備註：帳戶：acc01、acc02、acc03", text)
        text = (text.replace("- 作業數量：3", "- 作業數量：4")
                    .replace("小計工時：L2 180", "小計工時：L2 999")
                    .replace("決定 workspace", "決定 workspace 6ca5cfb7-1111-2222-3333-444455556666"))
        bad = self.write("bad.md", text)
        code, out_text = run(CHECK_TODO, bad)
        self.assertEqual(code, 1, out_text)
        self.assertIn("數量 4／清單 3", out_text)
        self.assertIn("寫 999，應為 180", out_text)
        self.assertIn("[WARN] GUID", out_text)

    def test_xlsx_roundtrip(self):
        out = self.path("todo.xlsx")
        self.ok(BUILD_TODO, "--template", XLSX_EXAMPLE, "--spec", self.spec, "--out", out)
        check = self.ok(CHECK_TODO, out)  # 沒有 LibreOffice 時是 WARN，結束碼仍為 0
        self.assertIn("總計 330 分鐘", check)
        self.assert_reads_back(out)

    def test_wrong_list_label_warns_instead_of_passing(self):
        # 清單標籤給錯時備註裡一筆清單都找不到，不能照樣報「一致」
        for ext, extra in ((".md", []), (".xlsx", ["--template", XLSX_EXAMPLE])):
            out = self.path("todo" + ext)
            self.ok(BUILD_TODO, *extra, "--spec", self.spec, "--out", out)
            check = self.ok(CHECK_TODO, out, "--list-label", "主機")
            self.assertIn("找不到任何「主機：」清單", check, ext)
            self.assertIn("核對 1 筆清單", self.ok(CHECK_TODO, out), ext)

    def test_xlsx_member_list_accepts_halfwidth_colon(self):
        out = self.path("todo.xlsx")
        self.ok(BUILD_TODO, "--template", XLSX_EXAMPLE, "--spec", self.spec, "--out", out)
        import openpyxl
        wb = openpyxl.load_workbook(out)
        ws = wb.worksheets[0]
        for row in ws.iter_rows():
            for c in row:
                if isinstance(c.value, str) and "帳戶：acc01" in c.value:
                    c.value = c.value.replace("帳戶：", "帳戶: ") + "、acc04"
        wb.save(out)
        code, text = run(CHECK_TODO, out)
        self.assertEqual(code, 1, text)
        self.assertIn("數量 3／清單 4", text)

    def test_check_warns_when_create_agents_missing(self):
        # 把 check_todo.py 單獨放到沒有 create-agents 的地方，家目錄也指過去，模擬只裝了 create-todo
        out = self.path("todo.md")
        self.ok(BUILD_TODO, "--spec", self.spec, "--out", out)
        lonely = os.path.join(self.tmp, "skills", "create-todo", "scripts")
        os.makedirs(lonely)
        shutil.copy(CHECK_TODO, lonely)
        env = {**os.environ, "PYTHONIOENCODING": "utf-8", "HOME": self.tmp, "USERPROFILE": self.tmp}
        p = subprocess.run([sys.executable, os.path.join(lonely, "check_todo.py"), out],
                           capture_output=True, cwd=self.tmp, env=env)
        text = (p.stdout + p.stderr).decode("utf-8", errors="replace")
        self.assertEqual(p.returncode, 0, text)   # 只是 WARN，不擋交付
        self.assertIn("[WARN] 找不到 create-agents", text)

    def test_format_mismatch_is_rejected(self):
        code, out = run(BUILD_TODO, "--spec", self.spec, "--out", self.path("x.xlsx"))
        self.assertNotEqual(code, 0)
        self.assertIn("--template", out)
        code, out = run(BUILD_TODO, "--template", MD_EXAMPLE, "--spec", self.spec,
                        "--out", self.path("x.xlsx"))
        self.assertNotEqual(code, 0)
        self.assertIn("markdown", out)

    def test_qty_members_mismatch_is_rejected(self):
        spec = json.loads(json.dumps(SPEC))
        spec["categories"][0]["items"][1]["qty"] = 5
        bad = self.write("bad.json", json.dumps(spec, ensure_ascii=False))
        for out in ("x.md", "x.xlsx"):
            code, text = run(BUILD_TODO, "--template", XLSX_EXAMPLE, "--spec", bad, "--out", self.path(out))
            self.assertNotEqual(code, 0, out)
            self.assertIn("不一致", text)

    def test_duplicate_no_is_rejected(self):
        spec = json.loads(json.dumps(SPEC))
        spec["categories"][1]["items"][0]["no"] = "1.1"
        bad = self.write("dup.json", json.dumps(spec, ensure_ascii=False))
        code, text = run(BUILD_TODO, "--spec", bad, "--out", self.path("x.md"))
        self.assertNotEqual(code, 0)
        self.assertIn("項次重複", text)


# ------------------------------------------------------------------ create-estimate

ESTIMATE_SPEC = {
    "title": "範例 網路設備盤點工時估算表",
    "categories": [
        {"name": "1. 前置作業", "items": [
            {"task": "取得交換器唯讀帳號", "acceptance": "可用唯讀帳號登入所有交換器"},
            {"task": "密碼原則檢查", "note": ["含本機帳號"], "acceptance": "列出密碼長度與複雜度設定"},
        ]},
        {"name": "2. 設定檢查", "items": [
            {"no": "2.1", "task": "檢查 VLAN 設定", "qty": 12, "unit": "台", "l2_minutes": 10,
             "acceptance": ["每台列出 VLAN 與用途", "標出未使用的 VLAN"]},
            {"task": "確認設備清單", "qty": 12, "unit": "台"},
        ]},
    ],
}


class CreateEstimateTest(TempDirCase):
    def build(self, spec, out):
        src = self.write("spec.json", json.dumps(spec, ensure_ascii=False))
        return run(BUILD_ESTIMATE, "--spec", src, "--out", self.path(out))

    def assert_roundtrip(self, out):
        code, text = self.build(ESTIMATE_SPEC, out)
        self.assertEqual(code, 0, text)
        self.assertIn("與規格一致", text)          # 腳本自己用 read_estimate 讀回
        self.assertIn("1 項沒有驗收項目：2.2", text)
        data = self.estimate(self.path(out))
        self.assertEqual([it["no"] for it in items_of(data)], ["1.1", "1.2", "2.1", "2.2"])
        self.assertEqual(items_of(data)[2]["quantity"], "12 台")
        self.assertEqual(len(items_of(data)[2]["acceptance"]), 2)
        self.assertNotIn("quantity", items_of(data)[0])  # 來源沒寫數量就不補
        self.ok(INIT_PROGRESS, self.path(out), "--out", self.path("progress.md"))
        return data

    def test_md_roundtrip(self):
        data = self.assert_roundtrip("task.md")
        self.assertEqual(data["sheet"], "範例 網路設備盤點工時估算表")
        self.assertEqual(data["categories"][1]["hours"], {"工時": "L2 120 分鐘"})

    def test_xlsx_roundtrip(self):
        self.assert_roundtrip("task.xlsx")
        out = self.ok(READ_EXCEL, self.path("task.xlsx"))
        self.assertIn("| 項目分類 | 項次 | 作業項目 | 作業數量 | 作業單位 | L1作業時間 | L2作業時間 | L1 | L2 |", out)

    def test_rejects_bad_spec(self):
        cases = {
            "重複項次": lambda s: s["categories"][1]["items"][0].update(no="1.1"),
            "qty 必須是數字": lambda s: s["categories"][1]["items"][0].update(qty="十二"),
            "沒有 task": lambda s: s["categories"][0]["items"][0].update(task=" "),
            "帳密": lambda s: s["categories"][0]["items"][0].update(note="admin 密碼：P@ssw0rd"),
        }
        for label, mutate in cases.items():
            spec = json.loads(json.dumps(ESTIMATE_SPEC))
            mutate(spec)
            code, text = self.build(spec, "bad.md")
            self.assertNotEqual(code, 0, label)
            expected = {"重複項次": "項次重複", "qty 必須是數字": "qty", "沒有 task": "沒有 task",
                        "帳密": "帳密"}[label]
            self.assertIn(expected, text, label)


# ------------------------------------------------------------------ read-excel

class ReadExcelTest(TempDirCase):
    def test_list_sheets(self):
        out = self.ok(READ_EXCEL, XLSX_EXAMPLE, "--list-sheets")
        self.assertIn("整體", out)

    def test_dump_json(self):
        out_json = self.path("sheet.json")
        self.ok(READ_EXCEL, XLSX_EXAMPLE, "--format", "json", "--max-rows", "0", "--out", out_json)
        with open(out_json, encoding="utf-8") as f:
            data = json.load(f)
        self.assertGreater(data["row_count"], 100)
        self.assertEqual(data["omitted_rows"], 0)


# ------------------------------------------------------------------ freedom-reports

try:
    import pptx  # noqa: F401
    HAS_PPTX = True
except ImportError:
    HAS_PPTX = False


@unittest.skipUnless(HAS_PPTX, "python-pptx 未安裝")
class DeckUtilsTest(TempDirCase):
    def test_duplicate_add_delete_roundtrip(self):
        if DECK_UTILS_DIR not in sys.path:
            sys.path.insert(0, DECK_UTILS_DIR)
        from pptx import Presentation
        import deck_utils as du

        copy_path = self.path("deck.pptx")
        shutil.copyfile(PPTX_TEMPLATE, copy_path)
        prs = Presentation(copy_path)
        n = len(prs.slides)
        self.assertEqual(n, 6, "template_map.md 記載模板有 6 張投影片")

        du.duplicate_slide(prs, 2)
        slide = prs.slides.add_slide(du.find_layout(prs, "標題及內容"))
        du.set_placeholder_text(slide, 0, "測試標題")
        du.delete_slide(prs, 3)
        prs.save(copy_path)

        reopened = Presentation(copy_path)
        self.assertEqual(len(reopened.slides), n + 1)
        titles = [s.shapes.title.text for s in reopened.slides if s.shapes.title is not None]
        self.assertIn("測試標題", titles)
        with open(PPTX_TEMPLATE, "rb") as a, open(copy_path, "rb") as b:
            self.assertNotEqual(a.read(), b.read())  # 改的是副本，不是母版


class InitPipelineTest(TempDirCase):
    WORKFLOWS = {"approve-merge.yml", "approve-release.yml", "ci.yml", "claude-fix.yml",
                 "deploy.yml", "preview.yml"}

    def setUp(self):
        super().setUp()
        self.write("package.json", '{"scripts": {"lint": "eslint", "build": "next build"}}')
        self.write("package-lock.json", "{}")

    def init(self, *extra, approver="example-user"):
        return run(INIT_PIPELINE, "--approver", approver, "--vercel-project", "demo",
                   "--preview-alias", "demo-develop.vercel.app", "--out", self.tmp, *extra)

    def text(self, *parts):
        with open(os.path.join(self.tmp, *parts), encoding="utf-8") as f:
            return f.read()

    def assert_nothing_written(self):
        self.assertFalse(os.path.exists(self.path(".github")))
        self.assertFalse(os.path.exists(self.path("deploy.md")))

    def test_renders_everything(self):
        code, out = self.init("--preview-url", "https://preview.example.com", "--disable-git-deploy")
        self.assertEqual(code, 0, out)
        names = set(os.listdir(os.path.join(self.tmp, ".github", "workflows")))
        self.assertEqual(names, self.WORKFLOWS)
        for name in names:
            self.assertNotRegex(self.text(".github", "workflows", name), r"__[A-Z_]+__")
        self.assertNotRegex(self.text("deploy.md"), r"__[A-Z_]+__")
        for name in ("approve-merge.yml", "approve-release.yml"):
            self.assertIn("review.user.login == 'example-user'", self.text(".github", "workflows", name))
        self.assertIn("https://preview.example.com", self.text(".github", "workflows", "preview.yml"))
        self.assertIs(json.loads(self.text("vercel.json"))["git"]["deploymentEnabled"], False)

    def test_keeps_safety_design(self):
        self.assertEqual(self.init()[0], 0)
        deploy = self.text(".github", "workflows", "deploy.yml")
        self.assertNotRegex(deploy, r"(?m)^  push:")  # 直接推 main 不能上線
        self.assertNotRegex(self.text(".github", "workflows", "claude-fix.yml"), r"(?m)^\s+github_token:")
        self.assertIn("--match-head-commit", self.text(".github", "workflows", "approve-merge.yml"))
        self.assertIn("--match-head-commit", self.text(".github", "workflows", "approve-release.yml"))

    def test_merges_existing_vercel_json(self):
        self.write("vercel.json", '{"framework": "nextjs", "git": {"exampleKey": 1}}')
        self.assertEqual(self.init("--disable-git-deploy")[0], 0)
        data = json.loads(self.text("vercel.json"))
        self.assertEqual(data["framework"], "nextjs")
        self.assertEqual(data["git"], {"exampleKey": 1, "deploymentEnabled": False})

    def test_git_deploy_untouched_by_default(self):
        code, out = self.init()
        self.assertEqual(code, 0, out)
        self.assertFalse(os.path.exists(self.path("vercel.json")))
        self.assertIn("--disable-git-deploy", out)
        self.assertIn("尚未由這套流程關閉", self.text("deploy.md"))
        original = '{"framework":"nextjs"}'
        self.write("vercel.json", original)
        self.assertEqual(self.init("--force")[0], 0)
        self.assertEqual(self.text("vercel.json"), original)

    def test_already_disabled_git_deploy_is_recognised(self):
        self.write("vercel.json", '{"git": {"deploymentEnabled": false}}')
        code, out = self.init()
        self.assertEqual(code, 0, out)
        self.assertNotIn("注意", out)
        self.assertIn("已在 `vercel.json` 關閉", self.text("deploy.md"))

    def test_existing_file_blocks_all_writes(self):
        self.write("deploy.md", "手寫內容")
        code, out = self.init()
        self.assertEqual(code, 1, out)
        self.assertEqual(self.text("deploy.md"), "手寫內容")
        self.assertFalse(os.path.exists(self.path(".github")))
        self.assertEqual(self.init("--force")[0], 0)

    def test_bad_input_and_dry_run_write_nothing(self):
        self.assertEqual(self.init(approver="a' || true || 'b")[0], 1)
        self.assertEqual(self.init("--model", "claude-x\n--evil")[0], 1)
        self.assertEqual(self.init("--dry-run")[0], 0)
        self.assert_nothing_written()

    def test_requires_npm_project(self):
        os.remove(self.path("package-lock.json"))
        code, out = self.init()
        self.assertEqual(code, 1)
        self.assertIn("package-lock.json", out)
        self.assert_nothing_written()


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("node"), "需要 ffmpeg 與 node")
class MixVoiceoverTest(TempDirCase):
    """video-voiceover 的混音：用產生的測試音代替旁白，不連網、不需要語音模型。"""

    def setUp(self):
        super().setUp()
        os.mkdir(self.path("voice"))
        self.ff("-f", "lavfi", "-i", "color=c=black:s=320x180:r=10:d=6", "-pix_fmt", "yuv420p", self.path("picture.mp4"))
        self.ff("-f", "lavfi", "-i", "sine=f=220:d=6", self.path("music.wav"))
        self.ff("-f", "lavfi", "-i", "sine=f=500:d=2", self.path("voice/a.wav"))

    def ff(self, *args):
        subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)

    def mix(self, line, out="out.mp4"):
        self.write("voiceover.json", json.dumps({"duration": 6, "picture": "picture.mp4", "music": "music.wav", "voice": {},
                                                  "lines": [dict({"id": "a", "start": 1, "end": 5, "text": "測試"}, **line)]}))
        r = subprocess.run(["node", MIX, self.path("voiceover.json"), self.path(out)], capture_output=True, text=True, encoding="utf-8")
        return r.returncode, r.stdout + r.stderr

    def test_pause_moves_the_end(self):
        code, out = self.mix({})
        self.assertEqual(code, 0, out)
        self.assertIn("a  1.4–3.4s", out)
        self.assertIn("成品 6.0s", out)
        self.assertIn("a  1.4–3.9s", self.mix({"pauses": [{"at": 1, "add": 0.5}]})[1])
        self.assertIn("a  1.4–2.9s", self.mix({"pauses": [{"at": 1, "add": -0.5}]})[1])

    def test_warns_when_line_is_too_long(self):
        self.assertIn("太長", self.mix({"end": 3})[1])

    def test_never_overwrites_the_picture(self):
        size = os.path.getsize(self.path("picture.mp4"))
        self.assertEqual(self.mix({}, "picture.mp4")[0], 1)
        self.assertEqual(os.path.getsize(self.path("picture.mp4")), size)


if __name__ == "__main__":
    unittest.main(verbosity=2)
