#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""create-agents 專案的 git 控管閘門：開始前檢查、原子提交、提交前驗證、回溯與風險控制。

progress.md 管「計畫與覆蓋率」，git 管「證據、驗證與回溯」。這支腳本把 AGENTS.md §13 的規則
變成跑不過就擋下的檢查——只寫成文字規則，代理人一忙就會略過。

用法（在專案根目錄，或加 --repo <專案路徑>）：
    python git_gate.py preflight [--item 2.3]
        開始一個項次前：工作區乾淨、data/ 已排除、hook 已啟用、progress.md 與 git log 一致。
        印出「基準 commit」，寫進提示檔。專案不是 git repo 時 exit 2（降級只用 progress.md）。

    python git_gate.py commit --item 2.3 --kind 完成 --summary "AD 帳號盤點報告" \\
        --files doc/2.3-ad.md --prompt prompts/ad.md --base a1b2c3d --verified "連結檢查通過"
        原子提交：只 add 明確列出的檔案＋progress.md＋提示檔，先跑 verify 再 commit。
        --kind：提示（核准點，狀態→進行中）／完成／延後／不適用／修正

    python git_gate.py verify [--msg-file <commit 訊息檔>]
        提交前驗證（commit-msg hook 也呼叫這個）：暫存檔白名單、機敏掃描、progress.md 範圍、
        commit 訊息格式。

    python git_gate.py install-hooks [--allow <估算表路徑> [<原始需求文件> ...]]
        把自己與 commit-msg hook 放進 .githooks/ 並設定 core.hooksPath；估算表與原始需求文件寫進 gate.json 的 allow；
        .gitignore 補上 data/、.claude/settings.local.json。.claude/skills/ 底下的 symlink 會被擋下不進版控
        （建議用 npx skills add ... --copy 安裝成實體目錄）。
        .agents/skills/、skills-lock.json 預設就允許進版控——技能要跟著專案走。
    python git_gate.py branch --item 2.3 --slug fw-rules   變更型案子：開 item/2.3-fw-rules 分支
    python git_gate.py merge --item 2.3 --summary "..." [--into main]   以 --no-ff 合回主線
    python git_gate.py tag --milestone "<分類名>" | --delivery v1       里程碑／交付標記
    python git_gate.py log --item 2.3       列出某項次的所有 commit
    python git_gate.py revert <sha>         以 git revert 回溯（不改寫歷史）

本腳本不會 push、不會 reset --hard、不會 rebase、不會刪分支——那些不在代理人的授權範圍內。
只用標準函式庫，可被複製到專案的 .githooks/ 獨立執行。
"""

import argparse
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile

STATUSES = ("未開始", "進行中", "已完成", "延後", "不適用")
PROGRESS = "progress.md"
HOOK_DIR = ".githooks"
GATE_CONFIG = HOOK_DIR + "/gate.json"

# 允許進版控的路徑（前綴以 / 結尾者為目錄）。其他路徑要在 .githooks/gate.json 的 allow 明確加入
# （估算表與原始需求文件由 install-hooks --allow 寫進去）。
# .agents/skills/、.claude/skills/（實體目錄）、skills-lock.json 要跟著專案走：換機器、換代理人才拿得到同一批技能。
SKILL_PATHS = [".agents/skills/", ".claude/skills/", "skills-lock.json"]
DEFAULT_ALLOW = ["doc/", "prompts/", "scripts/", HOOK_DIR + "/", PROGRESS, "AGENTS.md", "CLAUDE.md",
                 ".gitignore", ".gitattributes", "README.md"] + SKILL_PATHS
ALWAYS_BLOCK = ["data/"]   # 原始輸出含機敏資料，就算加進 allow 也擋
BLOCK_NAMES = {".env"}
LOCAL_NAMES = {"settings.local.json"}   # Claude Code 的個人本機設定
BLOCK_EXTS = {".pem", ".key", ".pfx", ".p12", ".kdbx", ".ppk", ".jks"}

# commit 訊息：[2.3] 完成：摘要／[2.1-2.9] 提示：摘要／[init] ...／[sync] ...
SUBJECT_RE = re.compile(r"^\[(?P<tag>[^\]]+)\]\s*(?P<kind>[^：:\s]+)?\s*[：:]?\s*(?P<rest>.*)$")
ITEM_KINDS = {"提示": "進行中", "完成": "已完成", "延後": "延後", "不適用": "不適用",
              "修正": None, "合併": None}
# init：技能產出的初始檔案；sync：估算表改版後重跑 init_progress；
# skills：安裝使用者核准的技能（.agents/skills/、skills-lock.json）並同步 AGENTS.md §3，不得改 progress.md
SPECIAL_TAGS = {"init", "sync", "skills"}
ROW_ADD_TAGS = {"init", "sync"}

ROW_RE = re.compile(r"^\|\s*(?P<no>[^|]*?)\s*\|\s*(?P<task>[^|]+?)\s*\|\s*(?P<status>[^|]*?)\s*\|"
                    r"\s*(?P<date>[^|]*?)\s*\|\s*(?P<note>[^|]*?)\s*\|\s*$")
COVER_RE = re.compile(r"^覆蓋率：\s*(\d+)\s*/\s*(\d+)\s*項已完成")

SECRET_BLOCK = [
    ("私鑰", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("AWS Access Key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    # 只認 token 會出現的字元且要夠長——\S+ 會把「偵測金鑰用的正規表示式」本身當成金鑰
    ("Azure 金鑰／連線字串", re.compile(r"AccountKey=[A-Za-z0-9+/=]{20,}"
                                    r"|SharedAccessSignature=[A-Za-z0-9%&=+/._:-]{20,}"
                                    r"|[?&]sig=[A-Za-z0-9%]{20,}")),
    ("JWT／Bearer Token", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.|Bearer\s+[A-Za-z0-9._-]{20,}")),
    ("帳密指派", re.compile(r"(?i)\b(password|passwd|pwd|secret|token|api[_-]?key|client[_-]?secret)\b"
                         r"\s*[:=]\s*(?P<v>[^\s,;'\"`|]+)")),
]
SECRET_WARN = [
    ("密碼欄位", re.compile(r"密碼\s*[:：=]\s*(?P<v>[^\s,;|]+)")),
]
IPV4_RE = re.compile(r"(?<![\d.])(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)(?![\d.])")
MASKED_RE = re.compile(r"^(\*+|x{3,}|X{3,}|•+|#+|<.*|\[.*|\{.*|\(.*|\$.*|%.*|REDACTED.*|已遮罩.*|遮罩.*|略.*)$")
ALLOW_MARK = "gitgate:allow"
# 安裝來的技能程式碼（skills-lock.json 有紀錄、非專案交付物）常內含偵測金鑰的規則或範例字串，
# 命中只警告不擋下，免得每裝一個技能就卡住 commit。
SKILL_DIRS = (".agents/skills/", ".claude/skills/")


# ------------------------------------------------------------------ 輸出與 git

def emit(text, stream=None):
    """以 UTF-8 位元組輸出，避開 Windows 主控台預設 cp950 把中文寫成亂碼。"""
    stream = stream or sys.stderr
    stream.buffer.write((text + "\n").encode("utf-8"))
    stream.buffer.flush()


def die(message, code=1):
    emit(message)
    sys.exit(code)


class GitError(RuntimeError):
    pass


def git(repo, *args, check=True):
    p = subprocess.run(["git", "-c", "core.quotepath=off", *args], cwd=repo, capture_output=True)
    out = p.stdout.decode("utf-8", errors="replace")
    if check and p.returncode != 0:
        raise GitError("git %s 失敗：%s" % (" ".join(args), p.stderr.decode("utf-8", errors="replace").strip()))
    return p.returncode, out


def is_repo(repo):
    code, out = git(repo, "rev-parse", "--is-inside-work-tree", check=False)
    return code == 0 and out.strip() == "true"


def toplevel(repo):
    return git(repo, "rev-parse", "--show-toplevel")[1].strip()


def head_sha(repo):
    code, out = git(repo, "rev-parse", "--short", "--verify", "-q", "HEAD", check=False)
    return out.strip() if code == 0 else None


def show(repo, spec):
    """git show <spec>，不存在時回傳 None（例如第一個 commit 前的 HEAD:progress.md）。"""
    code, out = git(repo, "show", spec, check=False)
    return out if code == 0 else None


def dirty_lines(repo):
    return [l for l in git(repo, "status", "--porcelain")[1].splitlines() if l.strip()]


def staged_files(repo, diff_filter="ACMR"):
    out = git(repo, "diff", "--cached", "--name-only", "--diff-filter=" + diff_filter)[1]
    return [l for l in out.splitlines() if l.strip()]


# ------------------------------------------------------------------ progress.md

def parse_progress(text):
    """回傳 {"rows": [...], "coverage": (done, total) or None}。檔尾「估算表已無此項」區的列標 orphan。"""
    rows, coverage, category, orphan = [], None, "", False
    for line in (text or "").splitlines():
        line = line.rstrip()
        m = COVER_RE.match(line)
        if m:
            coverage = (int(m.group(1)), int(m.group(2)))
            continue
        if line.startswith("## "):
            category = line[3:].strip()
            orphan = "估算表已無此項" in line
            continue
        if line.startswith("|---") or line.startswith("| 項次"):
            continue
        m = ROW_RE.match(line)
        if m and m.group("task").strip():
            rows.append({"category": category, "no": m.group("no").strip(), "task": m.group("task").strip(),
                         "status": m.group("status").strip(), "date": m.group("date").strip(),
                         "note": m.group("note").strip(), "orphan": orphan})
    return {"rows": rows, "coverage": coverage}


def active_rows(progress):
    return [r for r in progress["rows"] if not r["orphan"]]


def expand_items(tag, progress):
    """'2.3'、'2.1-2.9'、'2.1,2.4'、'2.1–2.3、3.1' → 依 progress.md 順序展開的項次清單。"""
    order = [r["no"] for r in active_rows(progress) if r["no"]]
    items, unknown = [], []
    for part in re.split(r"[,，、]\s*", tag.strip()):
        part = part.strip()
        if not part:
            continue
        rng = re.split(r"\s*[-–~～]\s*", part)
        if len(rng) == 2 and rng[0] in order and rng[1] in order:
            a, b = order.index(rng[0]), order.index(rng[1])
            if a > b:
                a, b = b, a
            items.extend(order[a:b + 1])
        elif part in order:
            items.append(part)
        else:
            unknown.append(part)
    return items, unknown


def check_progress_file(progress, errors, warnings, label="progress.md"):
    for r in active_rows(progress):
        if r["status"] not in STATUSES:
            errors.append("%s 項次 %s 的狀態「%s」不合法，只能是 %s" % (label, r["no"] or r["task"], r["status"],
                                                                "／".join(STATUSES)))
    rows = active_rows(progress)
    done = sum(1 for r in rows if r["status"] == "已完成")
    if progress["coverage"] is None:
        warnings.append("%s 找不到「覆蓋率：X / Y 項已完成」統計行" % label)
    elif progress["coverage"] != (done, len(rows)):
        errors.append("%s 覆蓋率統計寫 %d / %d，實際是 %d / %d——更新狀態時要一起重算"
                      % (label, progress["coverage"][0], progress["coverage"][1], done, len(rows)))


# ------------------------------------------------------------------ verify

def load_allow(repo):
    allow = list(DEFAULT_ALLOW)
    path = os.path.join(repo, GATE_CONFIG)
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                allow += json.load(f).get("allow", [])
        except (ValueError, OSError) as e:
            raise GitError("%s 讀取失敗：%s" % (GATE_CONFIG, e))
    return allow


def path_allowed(path, allow):
    return any(path == a or (a.endswith("/") and path.startswith(a)) for a in allow)


def check_paths(files, allow, errors):
    for f in files:
        name = f.rsplit("/", 1)[-1]
        ext = os.path.splitext(name)[1].lower()
        if any(f.startswith(b) for b in ALWAYS_BLOCK):
            errors.append("%s：data/ 是原始輸出（含機敏資料），一律不進版控" % f)
        elif name in LOCAL_NAMES:
            errors.append("%s：個人本機設定，不進版控（應在 .gitignore 裡）" % f)
        elif name in BLOCK_NAMES or ext in BLOCK_EXTS:
            errors.append("%s：憑證／金鑰類檔案不得進版控" % f)
        elif not path_allowed(f, allow):
            errors.append("%s：不在允許進版控的路徑內（%s）。確定要納入，請加進 %s 的 allow"
                          % (f, "、".join(allow), GATE_CONFIG))


LINK_FIX = ("改用 `npx skills add <來源> --skill <技能名> --copy` 重新安裝，讓 .claude/skills/<技能名> 變成實體目錄再提交"
            "（clone 下來就能用）；或把它加進 .gitignore，接手的人用 `npx skills experimental_install` 依 skills-lock.json 重建")


def check_symlinks(repo, errors):
    """symlink 不進版控。macOS／Linux 存成 120000，Windows clone 後變成內容是路徑的文字檔；
    Windows（core.symlinks=false）則會穿過連結把內容當一般檔案再存一份，跟 .agents/skills/ 的實體各自漂移。"""
    out = git(repo, "diff", "--cached", "--raw", "--diff-filter=ACMR")[1]
    links = set(skill_links(repo))
    reported = set()
    for line in out.splitlines():
        meta, _, path = line.partition("\t")
        fields = meta.split()
        if len(fields) >= 2 and fields[1] == "120000":
            errors.append("%s：是 symlink，不進版控。%s" % (path, LINK_FIX))
            continue
        parts = path.split("/")
        top = "/".join(parts[:3])
        if len(parts) > 3 and top in links and top not in reported:
            reported.add(top)
            errors.append("%s：是 symlink，git 穿過連結把內容當一般檔案提交，會跟 .agents/skills/ 的實體各自漂移。%s"
                          % (top, LINK_FIX))


def check_secrets(repo, errors, warnings):
    diff = git(repo, "diff", "--cached", "-U0", "--no-color", "--no-ext-diff")[1]
    current, ips = None, {}
    for line in diff.splitlines():
        if line.startswith("+++ "):
            current = line[6:] if line.startswith("+++ b/") else None
            continue
        if not line.startswith("+") or current is None:
            continue
        if current.endswith("git_gate.py") or ALLOW_MARK in line:
            continue
        text = line[1:]
        for label, pat in SECRET_BLOCK:
            for m in pat.finditer(text):
                v = m.groupdict().get("v")
                if v and MASKED_RE.match(v):
                    continue
                if current.startswith(SKILL_DIRS):
                    warnings.append("%s：疑似%s——「%s」。這是安裝的技能程式碼，多半是偵測規則或範例，"
                                    "請確認不是真的憑證" % (current, label, text.strip()[:80]))
                else:
                    errors.append("%s：疑似%s——「%s」。遮罩後再提交；確定不是機敏資料，在該行加註 %s"
                                  % (current, label, text.strip()[:80], ALLOW_MARK))
                break
        for label, pat in SECRET_WARN:
            m = pat.search(text)
            if m and not MASKED_RE.match(m.group("v")):
                warnings.append("%s：疑似%s——「%s」，請確認已遮罩" % (current, label, text.strip()[:80]))
        for ip in IPV4_RE.findall(text):
            if not ip.startswith(("0.", "127.", "255.")):
                ips.setdefault(current, []).append(ip)
    for f, found in ips.items():
        uniq = sorted(set(found))
        warnings.append("%s：含 IP 位址 %s%s——確認在可揭露範圍內（AGENTS.md §8）"
                        % (f, "、".join(uniq[:5]), " 等 %d 個" % len(uniq) if len(uniq) > 5 else ""))


def row_key(r):
    return r["task"]


def check_progress_change(repo, subject, files, errors, warnings):
    """progress.md 的暫存版本 vs HEAD：狀態合法、覆蓋率、沒有偷渡新列、變動列對得上 commit 的項次。"""
    staged_text = show(repo, ":" + PROGRESS)
    if staged_text is None:
        return
    staged = parse_progress(staged_text)
    if PROGRESS in files:
        check_progress_file(staged, errors, warnings, "progress.md（暫存版本）")
    head_text = show(repo, "HEAD:" + PROGRESS)
    head = parse_progress(head_text) if head_text is not None else None

    changed = []
    if head is not None and PROGRESS in files:
        before = {row_key(r): r for r in active_rows(head)}
        added = [r for r in active_rows(staged) if row_key(r) not in before]
        if added and not (subject and subject["tag"] in ROW_ADD_TAGS):
            errors.append("progress.md 新增了 %d 列（%s）——不得新增估算表上沒有的列；"
                          "估算表改版時請重跑 init_progress.py，並以 [sync] 提交"
                          % (len(added), "、".join(r["no"] or r["task"] for r in added[:5])))
        for r in active_rows(staged):
            b = before.get(row_key(r))
            if b and (b["status"], b["date"], b["note"]) != (r["status"], r["date"], r["note"]):
                changed.append((b, r))
                if b["status"] != r["status"] and not r["date"]:
                    warnings.append("progress.md 項次 %s 改了狀態但沒有填更新日期" % r["no"])

    if subject and subject["tag"] == "skills" and changed:
        errors.append("[skills] commit 只裝技能與同步 AGENTS.md §3，不得改 progress.md 的狀態（項次 %s）"
                      % "、".join(r["no"] for _, r in changed))
    if not subject or subject["tag"] in SPECIAL_TAGS or subject.get("free"):
        return
    items, unknown = expand_items(subject["tag"], staged)
    if unknown:
        errors.append("commit 訊息的項次 %s 不在 progress.md 裡" % "、".join(unknown))
    kind = subject["kind"]
    outside = [r["no"] for _, r in changed if r["no"] not in items]
    if outside:
        errors.append("progress.md 改到了 commit 訊息沒列的項次 %s——一個 commit 只處理它宣告的項次"
                      % "、".join(outside))
    target = ITEM_KINDS.get(kind)
    if kind == "修正":
        flipped = [r["no"] for b, r in changed if b["status"] != r["status"]]
        if flipped:
            errors.append("「修正」commit 不得改狀態（項次 %s）——狀態變更要用 提示／完成／延後／不適用"
                          % "、".join(flipped))
    if target:
        wrong = [r["no"] for b, r in changed if r["no"] in items and b["status"] != r["status"]
                 and r["status"] != target]
        if wrong:
            errors.append("「%s」commit 應把狀態改為「%s」，但項次 %s 不是" % (kind, target, "、".join(wrong)))
        moved = {r["no"] for b, r in changed if r["status"] == target}
        missing = [i for i in items if i not in moved
                   and next((r["status"] for r in active_rows(staged) if r["no"] == i), None) != target]
        if missing:
            warnings.append("commit 宣告了項次 %s，但 progress.md 沒有把它們改為「%s」" % ("、".join(missing), target))
    if kind == "完成" and not [f for f in files if f != PROGRESS and not f.startswith("prompts/")]:
        warnings.append("「完成」commit 只有 progress.md／提示檔，沒有交付物——確認交付物有一起提交")


def parse_subject(msg):
    lines = [l for l in msg.splitlines() if l.strip() and not l.startswith("#")]
    if not lines:
        return None, "commit 訊息是空的"
    first = lines[0].strip()
    if first.startswith(("Revert \"", "Merge ")):
        return {"tag": None, "kind": None, "free": True, "line": first}, None
    m = SUBJECT_RE.match(first)
    if not m:
        return None, ("commit 訊息第一行要以 [項次] 開頭，例如「[2.3] 完成：AD 帳號盤點報告」；"
                      "初始檔案用 [init]，估算表重新展開用 [sync]，安裝核准的技能用 [skills]。目前是：「%s」" % first)
    tag, kind = m.group("tag").strip(), (m.group("kind") or "").strip()
    if tag in SPECIAL_TAGS:
        return {"tag": tag, "kind": kind, "line": first}, None
    if kind not in ITEM_KINDS:
        return None, ("[%s] 後面要接動作：%s，例如「[%s] 完成：摘要」" % (tag, "／".join(ITEM_KINDS), tag))
    if not m.group("rest").strip():
        return None, "commit 訊息「%s」缺少摘要" % first
    return {"tag": tag, "kind": kind, "line": first}, None


def run_verify(repo, msg=None, require_msg=False):
    errors, warnings = [], []
    try:
        allow = load_allow(repo)
    except GitError as e:
        return [str(e)], []
    files = staged_files(repo)
    if not files and not staged_files(repo, "D"):
        warnings.append("沒有任何暫存的變更")
    check_paths(files, allow, errors)
    check_symlinks(repo, errors)
    check_secrets(repo, errors, warnings)
    subject = None
    if msg is not None:
        subject, err = parse_subject(msg)
        if err:
            errors.append(err)
    elif require_msg:
        errors.append("缺少 commit 訊息")
    check_progress_change(repo, subject, files, errors, warnings)
    return errors, warnings


def report(errors, warnings, ok_text):
    for w in warnings:
        emit("[WARN] " + w)
    for e in errors:
        emit("[FAIL] " + e)
    if errors:
        emit("git_gate：驗證未通過，沒有提交。修正後重試；不要用 --no-verify 繞過。")
        return 1
    emit("[OK] " + ok_text, sys.stdout)
    return 0


def cmd_verify(args):
    repo = toplevel(args.repo)
    msg = None
    if args.msg_file:
        with open(args.msg_file, encoding="utf-8", errors="replace") as f:
            msg = f.read()
    errors, warnings = run_verify(repo, msg)
    return report(errors, warnings, "提交前驗證通過")


# ------------------------------------------------------------------ preflight

def committed_items(repo, progress):
    """從 git log 主旨推出「已有完成證據」的項次（完成／合併算入，Revert 扣回）。"""
    if head_sha(repo) is None:
        return set()
    subjects = git(repo, "log", "--reverse", "--format=%s")[1].splitlines()
    done = set()
    for s in subjects:
        revert = s.startswith("Revert \"")
        inner = s[len("Revert \""):].rstrip("\"") if revert else s
        m = SUBJECT_RE.match(inner)
        if not m or (m.group("kind") or "") not in ("完成", "合併"):
            continue
        items, _ = expand_items(m.group("tag"), progress)
        if revert:
            done.difference_update(items)
        else:
            done.update(items)
    return done


def cmd_preflight(args):
    repo = args.repo
    if not is_repo(repo):
        emit("[DEGRADE] 這裡不是 git repo。先問使用者要不要 git init；不同意就降級只用 progress.md，"
             "並在 AGENTS.md 註明「本案無版控，沒有提交驗證與回溯能力」。", sys.stdout)
        return 2
    repo = toplevel(repo)
    errors, warnings = [], []

    dirty = dirty_lines(repo)
    if dirty:
        errors.append("工作區有未提交的變更，先問使用者怎麼處理（不要自動 stash、checkout 或丟棄）：\n    "
                      + "\n    ".join(dirty[:20]) + ("\n    ..." if len(dirty) > 20 else ""))
        try:
            allow = load_allow(repo)
        except GitError:
            allow = list(DEFAULT_ALLOW)
        travel_targets = SKILL_PATHS + [a for a in allow if a not in DEFAULT_ALLOW]
        travel = []
        for l in dirty:
            p = l[3:].strip().strip('"')
            if any(t.startswith(p) or p.startswith(t) for t in travel_targets) and has_real_content(repo, p):
                travel.append(p)
        if travel:
            warnings.append("其中 %s 是要跟著專案走的範圍來源／技能，應該進版控而不是加進 .gitignore："
                            "新裝的技能用 `[skills] 安裝 <技能名>` commit（連同 AGENTS.md §3），"
                            "估算表改版用 [sync]，初次建置用 [init]" % "、".join(travel))
    loose = [p for p in skill_links(repo) if not is_ignored(repo, p)]
    if loose:
        warnings.append("%s 是 symlink、還沒被 .gitignore 排除——symlink 不進版控，先問使用者選哪一種：%s"
                        % ("、".join(loose), LINK_FIX))

    if git(repo, "check-ignore", "-q", "data/__probe__", check=False)[0] != 0:
        warnings.append("data/ 沒有被 .gitignore 排除——原始輸出可能被誤加入版控")
    hooks = git(repo, "config", "--get", "core.hooksPath", check=False)[1].strip()
    if hooks.rstrip("/") != HOOK_DIR:
        warnings.append("commit-msg hook 未啟用（core.hooksPath 不是 %s）——提交前驗證要靠手動跑 verify" % HOOK_DIR)

    branch = git(repo, "rev-parse", "--abbrev-ref", "HEAD", check=False)[1].strip()
    code, counts = git(repo, "rev-list", "--left-right", "--count", "@{u}...HEAD", check=False)
    remote = ""
    if code == 0 and counts.split():
        behind, ahead = counts.split()[:2]
        remote = "（相對上游：落後 %s、領先 %s；不會自動 pull／push）" % (behind, ahead)

    ppath = os.path.join(repo, PROGRESS)
    if not os.path.exists(ppath):
        errors.append("找不到 progress.md，先用 init_progress.py 從估算表展開")
    else:
        with open(ppath, encoding="utf-8") as f:
            progress = parse_progress(f.read())
        check_progress_file(progress, errors, warnings)
        rows = active_rows(progress)
        evidence = committed_items(repo, progress)
        no_proof = [r["no"] for r in rows if r["status"] == "已完成" and r["no"] not in evidence]
        if no_proof:
            warnings.append("progress.md 標「已完成」但 git log 沒有對應「完成」commit 的項次：%s"
                            % "、".join(no_proof))
        doing = [r["no"] for r in rows if r["status"] == "進行中" and r["no"] != args.item]
        if doing:
            warnings.append("上一輪留下「進行中」的項次：%s——先問使用者要接續還是重來，不要直接開新項次"
                            % "、".join(doing))
        if args.item:
            items, unknown = expand_items(args.item, progress)
            if unknown:
                errors.append("項次 %s 不在 progress.md 裡——不得做估算表以外的工作" % "、".join(unknown))
            for i in items:
                st = next(r["status"] for r in rows if r["no"] == i)
                if st == "已完成" or i in evidence:
                    warnings.append("項次 %s 已經完成過（狀態：%s）——確認是要重做還是修正" % (i, st))

    for w in warnings:
        emit("[WARN] " + w)
    for e in errors:
        emit("[FAIL] " + e)
    base = head_sha(repo)
    emit("分支：%s%s" % (branch or "（無）", remote), sys.stdout)
    emit("基準 commit：%s（寫進提示檔的「基準 commit」欄）" % (base or "（尚無 commit）"), sys.stdout)
    if errors:
        emit("preflight 未通過，先處理上面的 [FAIL] 再開始。")
        return 1
    emit("[OK] preflight 通過", sys.stdout)
    return 0


# ------------------------------------------------------------------ commit

def cmd_commit(args):
    repo = toplevel(args.repo)
    if args.kind not in ITEM_KINDS or args.kind == "合併":
        die("--kind 只能是 提示／完成／延後／不適用／修正（合併請用 merge 子命令）")
    paths = list(args.files or [])
    if args.prompt:
        paths.append(args.prompt)
    paths.append(PROGRESS)
    bad = []
    for p in paths:
        if any(c in p for c in "*?[") or p in (".", "./") or p.endswith("/"):
            bad.append("%s（不得用萬用字元或整個目錄，請列出明確檔案）" % p)
        elif not os.path.exists(os.path.join(repo, p)) and p != PROGRESS:
            bad.append("%s（檔案不存在）" % p)
        elif os.path.isdir(os.path.join(repo, p)):
            bad.append("%s（是目錄，請列出明確檔案）" % p)
    if bad:
        die("[FAIL] 以下路徑不能提交：\n    " + "\n    ".join(bad))
    norm = {os.path.normpath(p).replace("\\", "/") for p in paths}

    pre = [f for f in staged_files(repo, "ACMRD") if f not in norm]
    if pre:
        die("[FAIL] 暫存區已有本次提交以外的檔案：%s——一個 commit 只放一個項次，先問使用者怎麼處理"
            % "、".join(pre))

    path_errors = []
    check_paths(sorted(norm), load_allow(repo), path_errors)
    if path_errors:
        return report(path_errors, [], "")
    try:
        git(repo, "add", "--", *sorted(norm))
    except GitError as e:
        git(repo, "reset", "-q", "--", *sorted(norm), check=False)   # add 失敗可能已加入一部分，取消暫存
        die("[FAIL] %s" % e)
    lines =["[%s] %s：%s" % (args.item, args.kind, args.summary), "", "項次: %s" % args.item]
    if args.prompt:
        lines.append("提示: %s" % args.prompt)
    if args.base:
        lines.append("基準: %s" % args.base)
    if args.verified:
        lines.append("驗證: %s" % args.verified)
    msg = "\n".join(lines) + "\n"

    errors, warnings = run_verify(repo, msg)
    if errors:
        git(repo, "reset", "-q", "--", *sorted(norm), check=False)   # 只取消暫存，不動工作區檔案
        return report(errors, warnings, "")
    fd, msg_path = tempfile.mkstemp(prefix="gitgate-msg-", suffix=".txt")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(msg)
        code, out = git(repo, "commit", "-F", msg_path, check=False)
    finally:
        os.remove(msg_path)
    if code != 0:
        git(repo, "reset", "-q", "--", *sorted(norm), check=False)
        die("[FAIL] git commit 失敗（hook 擋下或其他錯誤），已取消暫存：\n" + out)
    for w in warnings:
        emit("[WARN] " + w)
    emit("[OK] 已提交 %s：%s" % (head_sha(repo), lines[0]), sys.stdout)
    return 0


# ------------------------------------------------------------------ hooks / branch / merge / tag / log / revert

COMMIT_MSG_HOOK = """#!/bin/sh
# 由 create-agents 產生：提交前驗證（暫存檔白名單、機敏掃描、progress.md 範圍、commit 訊息格式）。
# 不要用 git commit --no-verify 繞過；誤判請在該行加註 gitgate:allow，或把路徑加進 .githooks/gate.json。
DIR=$(dirname "$0")
for PY in python python3 py; do
  if command -v "$PY" >/dev/null 2>&1 && "$PY" -c "import sys" >/dev/null 2>&1; then
    exec "$PY" "$DIR/git_gate.py" verify --msg-file "$1"
  fi
done
echo "git_gate: 找不到 Python，無法執行提交前驗證；請安裝 Python 後再提交。" >&2
exit 1
"""


def is_link(path):
    """symlink 或 Windows junction（npx skills 在 .claude/skills/ 建的連結可能是其中之一）。"""
    return os.path.islink(path) or bool(getattr(os.path, "isjunction", lambda p: False)(path))


def skill_links(repo):
    """.claude/skills/ 底下的連結，回傳相對路徑（如 .claude/skills/azure-storage）。"""
    base = os.path.join(repo, ".claude", "skills")
    if not os.path.isdir(base):
        return []
    return [".claude/skills/" + n for n in sorted(os.listdir(base)) if is_link(os.path.join(base, n))]


def has_real_content(repo, p):
    """路徑存在且不是只有技能連結（.claude/ 底下只有 symlink 時不算要進版控的內容）。"""
    full = os.path.join(repo, p.rstrip("/"))
    if not os.path.exists(full) or is_link(full):
        return False
    if p.rstrip("/") in (".claude", ".claude/skills"):
        links = set(skill_links(repo))
        base = os.path.join(repo, ".claude", "skills")
        real_skills = os.path.isdir(base) and any(".claude/skills/" + n not in links for n in os.listdir(base))
        if p.rstrip("/") == ".claude/skills":
            return real_skills
        others = [n for n in os.listdir(full) if n != "skills" and not is_ignored(repo, ".claude/" + n)]
        return real_skills or bool(others)
    return True


def is_ignored(repo, rel):
    return git(repo, "check-ignore", "-q", rel, check=False)[0] == 0


def ensure_gitignore(repo):
    """data/ 與本機設定一律排除；回傳這次新加入的規則。
    技能連結不自動排除：使用者可能改用 --copy 重裝成實體目錄，排除規則會把它藏起來。"""
    wanted = ["data/", ".claude/settings.local.json"]
    path = os.path.join(repo, ".gitignore")
    existing = ""
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            existing = f.read()
    lines = {l.strip() for l in existing.splitlines()}
    added = [w for w in wanted if w not in lines and w.lstrip("/") not in lines
             and not is_ignored(repo, w.lstrip("/").rstrip("/") + ("/__probe__" if w.endswith("/") else ""))]
    if added:
        with open(path, "a", encoding="utf-8", newline="\n") as f:
            if existing and not existing.endswith("\n"):
                f.write("\n")
            f.write("\n# create-agents：原始輸出與本機設定不進版控\n")
            f.write("\n".join(added) + "\n")
    return added


def add_allow(repo, paths):
    """把要跟著專案走的檔案（估算表、原始需求文件）寫進 .githooks/gate.json 的 allow。"""
    cfg_path = os.path.join(repo, GATE_CONFIG)
    cfg = {}
    if os.path.exists(cfg_path):
        with open(cfg_path, encoding="utf-8") as f:
            cfg = json.load(f)
    allow = cfg.setdefault("allow", [])
    added = []
    for p in paths:
        full = p if os.path.isabs(p) else os.path.join(repo, p)   # 相對路徑以專案根目錄為準
        try:
            rel = os.path.relpath(os.path.abspath(full), repo).replace("\\", "/")
        except ValueError:   # Windows 不同磁碟
            rel = "../"
        if rel.startswith("../") or not os.path.exists(full):
            if os.path.exists(full) or rel.startswith("../"):
                die("[FAIL] %s 在專案目錄外——估算表要先複製進專案（例如 context/）才能跟著專案走" % p)
            die("[FAIL] %s 不存在（相對路徑以專案根目錄為準）" % p)
        if rel.startswith("../"):
            die("[FAIL] %s 在專案目錄外——估算表要先複製進專案（例如 context/）才能跟著專案走" % p)
        if rel not in allow:
            allow.append(rel)
            added.append(rel)
    with open(cfg_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
        f.write("\n")
    return added


def cmd_install_hooks(args):
    repo = toplevel(args.repo)
    hook_dir = os.path.join(repo, HOOK_DIR)
    os.makedirs(hook_dir, exist_ok=True)
    target = os.path.join(hook_dir, "git_gate.py")
    if os.path.abspath(__file__) != os.path.abspath(target):
        shutil.copyfile(os.path.abspath(__file__), target)
    hook = os.path.join(hook_dir, "commit-msg")
    with open(hook, "w", encoding="utf-8", newline="\n") as f:
        f.write(COMMIT_MSG_HOOK)
    os.chmod(hook, os.stat(hook).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    git(repo, "config", "core.hooksPath", HOOK_DIR)
    emit("[OK] 已寫入 %s/git_gate.py、%s/commit-msg，並設定 core.hooksPath=%s" % (HOOK_DIR, HOOK_DIR, HOOK_DIR),
         sys.stdout)
    allowed = add_allow(repo, args.allow or [])
    if allowed:
        emit("[OK] 已把 %s 加進 %s 的 allow（範圍來源跟著專案走）" % ("、".join(allowed), GATE_CONFIG), sys.stdout)
    ignored = ensure_gitignore(repo)
    if ignored:
        emit("[OK] .gitignore 新增：%s" % "、".join(ignored), sys.stdout)
    travel = [p for p in SKILL_PATHS + (args.allow or []) if has_real_content(repo, p)]
    if travel:
        emit("     要跟著專案走、請在 [init] commit 一起提交：%s" % "、".join(travel), sys.stdout)
    emit("     .githooks/ 要一起提交進版控；換一台機器 clone 後需再跑一次 install-hooks（core.hooksPath 不隨 repo 走）。",
         sys.stdout)
    return 0


def require_clean(repo, what):
    dirty = dirty_lines(repo)
    if dirty:
        die("[FAIL] 工作區有未提交的變更，不能%s：\n    %s" % (what, "\n    ".join(dirty[:20])))


def default_branch(repo):
    for b in ("main", "master"):
        if git(repo, "rev-parse", "--verify", "-q", "refs/heads/" + b, check=False)[0] == 0:
            return b
    die("[FAIL] 找不到 main／master，請用 --into 指定主線分支")


def cmd_branch(args):
    repo = toplevel(args.repo)
    require_clean(repo, "開分支")
    slug = re.sub(r"[^\w.-]+", "-", args.slug).strip("-") if args.slug else ""
    name = "item/%s%s" % (args.item, "-" + slug if slug else "")
    git(repo, "switch", "-c", name)
    emit("[OK] 已建立並切換到 %s。項次驗證完成後用 merge --item %s 合回主線（分支保留不刪）。"
         % (name, args.item), sys.stdout)
    return 0


def cmd_merge(args):
    repo = toplevel(args.repo)
    require_clean(repo, "合併")
    out = git(repo, "branch", "--list", "item/%s" % args.item, "item/%s-*" % args.item,
              "--format=%(refname:short)")[1]
    branches = [b for b in out.splitlines() if b.strip()]
    if len(branches) != 1:
        die("[FAIL] 找到 %d 個 item/%s 分支：%s" % (len(branches), args.item, "、".join(branches) or "無"))
    into = args.into or default_branch(repo)
    git(repo, "switch", into)
    code, out = git(repo, "merge", "--no-ff", "-m", "[%s] 合併：%s" % (args.item, args.summary), branches[0],
                    check=False)
    if code != 0:
        git(repo, "merge", "--abort", check=False)
        die("[FAIL] 合併失敗，已 merge --abort 回到合併前狀態，請交給使用者處理：\n" + out)
    emit("[OK] 已將 %s 以 --no-ff 合併進 %s（%s）。要整體撤回：revert %s"
         % (branches[0], into, head_sha(repo), head_sha(repo)), sys.stdout)
    return 0


def cmd_tag(args):
    repo = toplevel(args.repo)
    require_clean(repo, "打標記")
    with open(os.path.join(repo, PROGRESS), encoding="utf-8") as f:
        progress = parse_progress(f.read())
    rows = active_rows(progress)
    if args.milestone:
        cat_rows = [r for r in rows if r["category"] == args.milestone]
        if not cat_rows:
            die("[FAIL] progress.md 沒有分類「%s」，可用：%s"
                % (args.milestone, "、".join(sorted({r["category"] for r in rows}))))
        open_rows = [r["no"] for r in cat_rows if r["status"] not in ("已完成", "不適用")]
        if open_rows:
            die("[FAIL] 分類「%s」還有未完成的項次：%s" % (args.milestone, "、".join(open_rows)))
        name = "milestone/" + re.sub(r"[^\w.-]+", "-", args.milestone).strip("-")
        message = "分類完成：%s（%d 項）" % (args.milestone, len(cat_rows))
    else:
        open_rows = [r["no"] for r in rows if r["status"] not in ("已完成", "不適用")]
        if open_rows:
            emit("[WARN] 交付時仍有未結項次：%s（延後的項次要在交付說明中列出）" % "、".join(open_rows))
        name = "delivery/" + args.delivery
        message = "交付 %s：覆蓋率 %d / %d" % (args.delivery, sum(r["status"] == "已完成" for r in rows), len(rows))
    git(repo, "tag", "-a", name, "-m", message)
    emit("[OK] 已建立標記 %s（%s）。標記不會自動推送。" % (name, message), sys.stdout)
    return 0


def cmd_log(args):
    repo = toplevel(args.repo)
    with open(os.path.join(repo, PROGRESS), encoding="utf-8") as f:
        progress = parse_progress(f.read())
    out = git(repo, "log", "--format=%h%x09%ad%x09%s", "--date=short")[1]
    found = 0
    for line in out.splitlines():
        sha, date, subject = line.split("\t", 2)
        inner = subject[len("Revert \""):] if subject.startswith("Revert \"") else subject
        m = SUBJECT_RE.match(inner)
        if m and args.item in expand_items(m.group("tag"), progress)[0]:
            emit("%s  %s  %s" % (sha, date, subject), sys.stdout)
            found += 1
    if not found:
        emit("項次 %s 沒有任何 commit" % args.item, sys.stdout)
    return 0


def cmd_revert(args):
    repo = toplevel(args.repo)
    require_clean(repo, "回溯")
    parents = git(repo, "rev-list", "--parents", "-n", "1", args.sha)[1].split()
    extra = ["-m", "1"] if len(parents) > 2 else []
    code, out = git(repo, "revert", "--no-edit", *extra, args.sha, check=False)
    if code != 0:
        git(repo, "revert", "--abort", check=False)
        die("[FAIL] revert 有衝突，已 revert --abort 回到原狀，請交給使用者處理：\n" + out)
    emit("[OK] 已以新 commit %s 回溯 %s（交付物與 progress.md 狀態一起退回，歷史保留）。"
         "注意：git 只回溯 repo 內的文件，客戶環境的變更要依提示檔的回復計畫另外處理。"
         % (head_sha(repo), args.sha), sys.stdout)
    return 0


# ------------------------------------------------------------------ main

def main():
    ap = argparse.ArgumentParser(description="create-agents 專案的 git 控管閘門")
    ap.add_argument("--repo", default=".", help="專案路徑（預設目前目錄）")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("preflight", help="開始一個項次前的檢查")
    p.add_argument("--item", help="要開始的項次（可用 2.1-2.3 範圍）")
    p.set_defaults(func=cmd_preflight)

    p = sub.add_parser("verify", help="提交前驗證（commit-msg hook 也呼叫這個）")
    p.add_argument("--msg-file", help="commit 訊息檔")
    p.set_defaults(func=cmd_verify)

    p = sub.add_parser("commit", help="原子提交一個項次")
    p.add_argument("--item", required=True)
    p.add_argument("--kind", required=True, help="提示／完成／延後／不適用／修正")
    p.add_argument("--summary", required=True)
    p.add_argument("--files", nargs="*", help="交付物，明確檔案路徑")
    p.add_argument("--prompt", help="提示檔路徑")
    p.add_argument("--base", help="基準 commit（preflight 印出的）")
    p.add_argument("--verified", help="實際執行過的檢查與結果")
    p.set_defaults(func=cmd_commit)

    p = sub.add_parser("install-hooks", help="安裝 commit-msg hook 到 .githooks/")
    p.add_argument("--allow", nargs="*", help="要跟著專案走的範圍來源（估算表、原始需求文件），寫進 .githooks/gate.json")
    p.set_defaults(func=cmd_install_hooks)

    p = sub.add_parser("branch", help="變更型案子：開項次分支")
    p.add_argument("--item", required=True)
    p.add_argument("--slug")
    p.set_defaults(func=cmd_branch)

    p = sub.add_parser("merge", help="以 --no-ff 合回主線")
    p.add_argument("--item", required=True)
    p.add_argument("--summary", required=True)
    p.add_argument("--into")
    p.set_defaults(func=cmd_merge)

    p = sub.add_parser("tag", help="里程碑／交付標記")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--milestone", help="progress.md 的分類名（## 後面的文字）")
    g.add_argument("--delivery", help="交付版本，例：v1")
    p.set_defaults(func=cmd_tag)

    p = sub.add_parser("log", help="列出某項次的所有 commit")
    p.add_argument("--item", required=True)
    p.set_defaults(func=cmd_log)

    p = sub.add_parser("revert", help="以 git revert 回溯某個 commit")
    p.add_argument("sha")
    p.set_defaults(func=cmd_revert)

    args = ap.parse_args()
    if args.cmd != "preflight" and not is_repo(args.repo):
        die("[FAIL] 這裡不是 git repo（本案若已降級只用 progress.md，就不需要跑這支腳本）", 2)
    try:
        sys.exit(args.func(args))
    except GitError as e:
        die("[FAIL] " + str(e))


if __name__ == "__main__":
    main()
