#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""用途：交付前檢查待辦清單 xlsx。執行對象：本機檔案；唯讀（重算時另存到暫存目錄，不改原檔）。

用法：
    python check_todo.py doc/xxx-todo.xlsx [--list-label 帳戶] [--soffice <soffice 路徑>]

檢查項目（每項印出 OK／WARN／FAIL）：
1. 沒有任何儲存格註解（VS Code xlsx 預覽遇到註解會整份空白）。
2. 工作表名稱為 ASCII（中文工作表名在部分預覽器顯示空白）。
3. 機敏字串：AccountKey、SharedAccessSignature、sig=、password、secret、token → FAIL；
   GUID（可能是 Tenant／Subscription ID）→ WARN，請人工判斷是否可揭露。
4. 作業數量與備註中「<清單標籤>：a、b、c」的筆數一致。
5. 以 Python 驗算每類小計與總計（數量 × 單位工時）。
6. 有 LibreOffice 時另存重算，確認公式無錯誤值、且總計與 Python 驗算一致。
"""

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile

import openpyxl

results = []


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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("--list-label", default="帳戶")
    ap.add_argument("--soffice")
    a = ap.parse_args()

    wb = openpyxl.load_workbook(a.path)
    ws = wb.worksheets[0]

    # 1 註解
    n_comments = sum(1 for s in wb for row in s.iter_rows() for c in row if c.comment)
    rec("OK" if n_comments == 0 else "FAIL", f"儲存格註解 {n_comments} 個")

    # 2 工作表名稱
    bad = [s.title for s in wb if not s.title.isascii()]
    rec("OK" if not bad else "WARN", f"工作表名稱 {[s.title for s in wb]}" + (f"；非 ASCII：{bad}" if bad else ""))

    # 3 機敏字串
    hard = re.compile(r"AccountKey|SharedAccessSignature|sig=|password|secret|token", re.I)
    guid = re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.I)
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
    mism, n_items = [], 0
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
        m = re.search(label + r"：([^\n]+)", note)
        if m:
            n = len([x for x in m.group(1).split("、") if x.strip()])
            if n != qty:
                mism.append(f"{no}：數量 {qty}／清單 {n}")
        u = ws.cell(r, cols["l2u"]).value
        if isinstance(u, (int, float)):
            cur += qty * u
    rec("OK" if not mism else "FAIL", f"{n_items} 項；數量與{label}清單" + ("一致" if not mism else f"不一致：{mism}"))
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
            total = None
            for r in range(1, wv.max_row + 1):
                if str(wv.cell(r, cols["task"]).value or "").strip() == "總計":
                    total = wv.cell(r, cols["l2"]).value
            ok = not errs and (total or 0) == grand
            rec("OK" if ok else "FAIL",
                f"LibreOffice 重算：錯誤值 {errs or '無'}；總計 {total}（Python {grand:,.0f}）")
        shutil.rmtree(tmp, ignore_errors=True)

    emit("結果：" + ("FAIL" if "FAIL" in results else "WARN" if "WARN" in results else "全部通過"))
    sys.exit(1 if "FAIL" in results else 0)


if __name__ == "__main__":
    main()
