#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""用途：交付前檢查待辦清單（xlsx 或 markdown）。執行對象：本機檔案；唯讀（重算時另存到暫存目錄，不改原檔）。

用法：
    python check_todo.py doc/xxx-todo.xlsx [--list-label 帳戶] [--soffice <soffice 路徑>]
        [--create-agents <create-agents 技能目錄>]
    python check_todo.py doc/xxx-todo.md [--list-label 帳戶]

markdown 版只適用第 3、4、5、7 項（沒有儲存格註解、工作表與公式）；第 5 項改為驗算
每項「L2：」、每類「小計工時」與「總計工時」寫的數字是否等於數量 × 單位工時的加總。

檢查項目（每項印出 OK／WARN／FAIL）：
1. 沒有任何儲存格註解（VS Code xlsx 預覽遇到註解會整份空白）。
2. 工作表名稱為 ASCII（中文工作表名在部分預覽器顯示空白）。
3. 機敏字串：AccountKey、SharedAccessSignature、sig=、password、secret、token → FAIL；
   GUID（可能是 Tenant／Subscription ID）→ WARN，請人工判斷是否可揭露。
4. 作業數量與備註中「<清單標籤>：a、b、c」的筆數一致。
5. 以 Python 驗算每類小計與總計（數量 × 單位工時）。
6. 有 LibreOffice 時另存重算，確認公式無錯誤值、且總計與 Python 驗算一致。
7. 用 create-agents 的 read_estimate.py 讀回，確認能當下一期估算表、項目數一致。
   自動尋找順序：--create-agents 指定 > 與本技能同一個 skills 目錄 > ~/.claude/skills
   > 專案的 .claude/skills、.agents/skills。找不到只會 WARN。
"""

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile

results = []

HARD_RE = re.compile(r"AccountKey|SharedAccessSignature|sig=|password|secret|token", re.I)
GUID_RE = re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.I)


def emit(t):
    sys.stdout.buffer.write((t + "\n").encode("utf-8"))


def rec(level, msg):
    results.append(level)
    emit(f"[{level}] {msg}")


def find_soffice(given):
    for p in [given, shutil.which("soffice"), shutil.which("libreoffice"),
              r"C:\Program Files\LibreOffice\program\soffice.exe",
              r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
              "/Applications/LibreOffice.app/Contents/MacOS/soffice"]:
        if p and os.path.exists(p):
            return p
    return None


def find_read_estimate(given):
    """找 create-agents 的 read_estimate.py：--create-agents 指定 > 同一個 skills 目錄 > 使用者／專案層級安裝位置。"""
    here = os.path.dirname(os.path.abspath(__file__))
    candidates = [given] if given else []
    candidates += [
        os.path.join(here, "..", "..", "create-agents"),
        os.path.join(os.path.expanduser("~"), ".claude", "skills", "create-agents"),
        os.path.join(os.getcwd(), ".claude", "skills", "create-agents"),
        os.path.join(os.getcwd(), ".agents", "skills", "create-agents"),
    ]
    for c in candidates:
        p = os.path.join(c, "scripts", "read_estimate.py")
        if os.path.exists(p):
            return os.path.abspath(p)
    return None


def check_readback(path, n_items, given):
    """7. 用 create-agents 的 read_estimate.py 讀回：待辦清單要能直接當下一期估算表。"""
    script = find_read_estimate(given)
    if not script:
        rec("WARN", "找不到 create-agents 的 read_estimate.py，未驗證能否讀回成估算表"
                    "（裝 create-agents，或用 --create-agents 指定技能目錄）")
        return
    import importlib.util
    spec = importlib.util.spec_from_file_location("read_estimate", script)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    data = mod.parse(path)
    got = sum(len(c["items"]) for c in data["categories"])
    rec("OK" if got == n_items else "FAIL",
        f"讀回成估算表（{script}）：{len(data['categories'])} 類、{got} 項"
        + ("" if got == n_items else f"，與本檢查計到的 {n_items} 項不一致"))
    for w in data.get("warnings", []):
        rec("WARN", "read_estimate 警告：" + w)


def finish():
    emit("結果：" + ("FAIL" if "FAIL" in results else "WARN" if "WARN" in results else "全部通過"))
    sys.exit(1 if "FAIL" in results else 0)


def parse_minutes(text):
    """從「L1 30 分鐘／L2 1,200 分鐘」取出 {'L1': 30, 'L2': 1200}。"""
    return {lvl: float(v.replace(",", "")) for lvl, v in re.findall(r"(L\d)\s*([\d,.]+)\s*分鐘", text)}


def check_markdown(path, label, create_agents=None):
    with open(path, encoding="utf-8-sig") as f:
        lines = f.read().splitlines()

    rec("OK", "markdown 版：儲存格註解、工作表名稱、公式重算不適用")

    # 3 機敏字串（以行號標示位置）
    hits = [f"L{i}" for i, l in enumerate(lines, 1) if HARD_RE.search(l)]
    guids = [f"L{i}" for i, l in enumerate(lines, 1) if GUID_RE.search(l)]
    rec("OK" if not hits else "FAIL", "機敏關鍵字" + (f"命中：{hits}" if hits else "未命中"))
    rec("OK" if not guids else "WARN", "GUID" + (f"出現於 {guids}，確認是否可揭露" if guids else "未出現"))

    # 4 數量一致 & 5 驗算
    item_re = re.compile(r"^###\s+(\S+)\s+(.*)$")
    qty_re = re.compile(r"^-\s*作業數量\s*[：:]\s*([\d,.]+)")
    unit_min_re = re.compile(r"^-\s*(L\d)作業時間\s*[：:]\s*([\d,.]+)")
    total_re = re.compile(r"^-\s*(L\d)\s*[：:]\s*([\d,.]+)")
    # 成員清單可能是下一層條列「  - 帳戶：a、b」，也可能（備註只有這一行時）是「- 項目備註：帳戶：a、b」
    member_re = re.compile(r"^-\s*(?:項目備註\s*[：:]\s*)?" + member_pattern(label) + r"(.+)$")

    mism, calc_err, n_items, n_lists = [], [], 0, 0
    cur, item = {}, None
    cat_sums, grand = [], {}

    def close_item():
        if item is None:
            return
        nonlocal n_lists
        q = item.get("qty")
        if item.get("members") is not None:
            n_lists += 1
        if q is not None and item.get("members") is not None and item["members"] != q:
            mism.append(f"{item['no']}：數量 {num(q)}／清單 {item['members']}")
        for lvl, u in item["unit"].items():
            expect = (q or 0) * u
            cur[lvl] = cur.get(lvl, 0) + expect
            stated = item["total"].get(lvl)
            if stated is not None and abs(stated - expect) > 1e-6:
                calc_err.append(f"{item['no']} {lvl}：寫 {num(stated)}，應為 {num(expect)}")

    for line in lines:
        if re.match(r"^##\s+(附註|Notes)\s*$", line.strip()):
            break
        m = item_re.match(line)
        if m:
            close_item()
            item = {"no": m.group(1), "qty": None, "members": None, "unit": {}, "total": {}}
            n_items += 1
            continue
        s = line.strip()
        if s.startswith(("小計", "總計")) and ("：" in s or ":" in s):
            close_item()
            item = None
            stated = parse_minutes(s)
            if s.startswith("小計"):
                for lvl, v in stated.items():
                    if abs(v - cur.get(lvl, 0)) > 1e-6:
                        calc_err.append(f"小計 {lvl}：寫 {num(v)}，應為 {num(cur.get(lvl, 0))}")
                    grand[lvl] = grand.get(lvl, 0) + cur.get(lvl, 0)
                cat_sums.append(cur.get("L2", 0))
                cur = {}
            else:
                for lvl, v in stated.items():
                    if abs(v - grand.get(lvl, 0)) > 1e-6:
                        calc_err.append(f"總計 {lvl}：寫 {num(v)}，應為 {num(grand.get(lvl, 0))}")
            continue
        if item is None:
            continue
        m = qty_re.match(s)
        if m:
            item["qty"] = float(m.group(1).replace(",", ""))
            continue
        m = unit_min_re.match(s)
        if m:
            item["unit"][m.group(1)] = float(m.group(2).replace(",", ""))
            continue
        m = total_re.match(s)
        if m:
            item["total"][m.group(1)] = float(m.group(2).replace(",", ""))
        m = member_re.match(s)
        if m:
            item["members"] = len([x for x in m.group(1).split("、") if x.strip()])
    close_item()

    report_members(label, n_items, n_lists, mism)
    total_l2 = grand.get("L2", 0)
    rec("OK" if not calc_err else "FAIL",
        f"驗算 L2：各類小計 {[num(x) for x in cat_sums]}，總計 {num(total_l2)} 分鐘（約 {total_l2/60:.1f} 小時）"
        + ("" if not calc_err else f"；與檔案寫的不符：{calc_err}"))
    check_readback(path, n_items, create_agents)
    finish()


def num(v):
    return f"{v:,.0f}" if float(v).is_integer() else f"{v:,}"


def member_pattern(label):
    """備註裡「<清單標籤>：a、b、c」的抽取規則；xlsx 與 markdown 共用，全形／半形冒號都認。"""
    return re.escape(label) + r"\s*[：:]\s*"


def report_members(label, n_items, n_lists, mism):
    """4. 數量與清單筆數。一筆清單都沒找到時給 WARN——多半是 --list-label 與 spec 的 list_label 不同。"""
    if mism:
        rec("FAIL", f"{n_items} 項；數量與{label}清單不一致：{mism}")
    elif n_items and not n_lists:
        rec("WARN", f"{n_items} 項；備註裡找不到任何「{label}：」清單，未核對數量"
                    "（清單標籤不是「帳戶」時，用 --list-label 指定成 spec.json 的 list_label）")
    else:
        rec("OK", f"{n_items} 項；數量與{label}清單一致（核對 {n_lists} 筆清單）")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("--list-label", default="帳戶")
    ap.add_argument("--soffice")
    ap.add_argument("--create-agents", help="create-agents 技能目錄，讀回檢查用；預設自動尋找")
    a = ap.parse_args()

    if os.path.splitext(a.path)[1].lower() in (".md", ".markdown"):
        check_markdown(a.path, a.list_label, a.create_agents)

    import openpyxl  # 延遲匯入：檢查 markdown 版不需要 openpyxl

    wb = openpyxl.load_workbook(a.path)
    ws = wb.worksheets[0]

    # 1 註解
    n_comments = sum(1 for s in wb for row in s.iter_rows() for c in row if c.comment)
    rec("OK" if n_comments == 0 else "FAIL", f"儲存格註解 {n_comments} 個")

    # 2 工作表名稱
    bad = [s.title for s in wb if not s.title.isascii()]
    rec("OK" if not bad else "WARN", f"工作表名稱 {[s.title for s in wb]}" + (f"；非 ASCII：{bad}" if bad else ""))

    # 3 機敏字串
    hard, guid = HARD_RE, GUID_RE
    hits, guids = [], []
    for s in wb:
        for row in s.iter_rows():
            for c in row:
                if isinstance(c.value, str):
                    if hard.search(c.value):
                        hits.append(f"{s.title}!{c.coordinate}")
                    if guid.search(c.value):
                        guids.append(f"{s.title}!{c.coordinate}")
    rec("OK" if not hits else "FAIL", "機敏關鍵字" + (f"命中：{hits}" if hits else "未命中"))
    rec("OK" if not guids else "WARN", "GUID" + (f"出現於 {guids}，確認是否可揭露" if guids else "未出現"))

    # 找欄位（與 build_todo 相同的 A–K 慣例，標題列找得到就以標題為準）
    cols = {"no": 2, "task": 3, "qty": 4, "l2u": 7, "l2": 9, "note": 10}
    for r in range(1, 15):
        vals = {c: str(ws.cell(r, c).value or "").replace(" ", "") for c in range(1, ws.max_column + 1)}
        if any("作業項目" in v for v in vals.values()):
            for c, v in vals.items():
                if "項次" in v: cols["no"] = c
                elif "作業項目" in v: cols["task"] = c
                elif "數量" in v: cols["qty"] = c
                elif "L2" in v and "時間" in v: cols["l2u"] = c
                elif v == "L2": cols["l2"] = c
                elif "備註" in v: cols["note"] = c
            break

    # 4 數量一致 & 5 Python 驗算
    label = a.list_label
    mism, n_items, n_lists = [], 0, 0
    member_re = re.compile(member_pattern(label) + r"([^\n]+)")
    cat_sums, cur, grand = [], 0, 0
    for r in range(1, ws.max_row + 1):
        task = str(ws.cell(r, cols["task"]).value or "").strip()
        if task in ("小計",):
            cat_sums.append(cur); grand += cur; cur = 0
            continue
        no = ws.cell(r, cols["no"]).value
        qty = ws.cell(r, cols["qty"]).value
        if not no or not isinstance(qty, (int, float)):
            continue
        n_items += 1
        note = str(ws.cell(r, cols["note"]).value or "")
        m = member_re.search(note)
        if m:
            n_lists += 1
            n = len([x for x in m.group(1).split("、") if x.strip()])
            if n != qty:
                mism.append(f"{no}：數量 {qty}／清單 {n}")
        u = ws.cell(r, cols["l2u"]).value
        if isinstance(u, (int, float)):
            cur += qty * u
    report_members(label, n_items, n_lists, mism)
    rec("OK", f"Python 驗算 L2：各類小計 {cat_sums}，總計 {grand:,.0f} 分鐘（約 {grand/60:.1f} 小時）")

    # 6 LibreOffice 重算
    so = find_soffice(a.soffice)
    if not so:
        rec("WARN", "找不到 LibreOffice，公式未經重算（僅有上方 Python 驗算）")
    else:
        tmp = tempfile.mkdtemp(prefix="todo-recalc-")
        prof = "file:///" + os.path.join(tmp, "profile").replace("\\", "/").lstrip("/")
        cmd = [so, f"-env:UserInstallation={prof}", "--headless", "--calc",
               "--convert-to", "xlsx", "--outdir", os.path.join(tmp, "out"), os.path.abspath(a.path)]
        subprocess.run(cmd, capture_output=True, timeout=180)
        outp = os.path.join(tmp, "out", os.path.basename(a.path))
        if not os.path.exists(outp):
            rec("WARN", "LibreOffice 重算失敗，未產生輸出")
        else:
            wv = openpyxl.load_workbook(outp, data_only=True).worksheets[0]
            errs = [c.coordinate for row in wv.iter_rows() for c in row
                    if isinstance(c.value, str) and c.value.startswith("#")]
            total_row, total = None, None
            for r in range(1, wv.max_row + 1):
                if str(wv.cell(r, cols["task"]).value or "").strip() == "總計":
                    total_row, total = r, wv.cell(r, cols["l2"]).value
            if total_row is None:
                rec("FAIL", f"LibreOffice 重算：找不到「總計」列；錯誤值 {errs or '無'}")
            else:
                total = 0 if total is None else total  # 未填工時時總計格為空，視同 0
                ok = (not errs and isinstance(total, (int, float))
                      and abs(total - grand) <= 1e-6 * max(1, abs(grand)))
                rec("OK" if ok else "FAIL",
                    f"LibreOffice 重算：錯誤值 {errs or '無'}；總計 {total}（Python {grand:,.0f}）")
        shutil.rmtree(tmp, ignore_errors=True)

    check_readback(a.path, n_items, a.create_agents)
    finish()


if __name__ == "__main__":
    main()
