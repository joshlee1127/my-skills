#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""用途：把整理好的作業項目規格（JSON）產生成 create-agents 讀得懂的工時估算表——markdown 或 xlsx。
執行對象：本機檔案；不連線任何服務。

用法：
    python build_estimate.py --spec spec.json --out context/<proj>-task.md
    python build_estimate.py --spec spec.json --out context/<proj>-task.xlsx
        [--create-agents <create-agents 技能目錄>]   # 自我檢查用，預設自動尋找

輸出格式依 --out 副檔名決定（.md／.markdown → markdown，其餘 → xlsx）。

- markdown：與 create-agents 的 markdown 估算表格式相同（# 標題／## 分類／### 項次 作業項目／- 欄名：值）。
- xlsx：公司工時估算表的 11 欄版式（項目分類、項次、作業項目、作業數量、作業單位、
  L1作業時間、L2作業時間、L1、L2、項目備註、驗收項目），分類合併儲存格、小計列 SUM、總計列。
- 產出後自動用 create-agents 的 read_estimate.py 讀回來，核對項目數並印出它的警告——
  「create-agents 認得」是用它本身驗證，不是用猜的。找不到 create-agents 時只略過這步並提示。

規格格式見 references/spec-format.md。這支腳本只負責排版與驗證，內容是否忠於來源由使用者確認。
"""

import argparse
import importlib.util
import json
import os
import re
import sys

MD_EXTENSIONS = (".md", ".markdown")
# 帳密「值」一律不准寫進估算表（估算表會被當成專案來源到處引用）。
# 只比對「關鍵字＋冒號／等號＋值」這種真的帶了值的寫法——「密碼原則檢查」「Token 到期盤點」
# 是正當的作業項目，不能因為出現這兩個字就擋掉。
SECRET_RE = re.compile(
    r"(password|passwd|pwd|密碼|secret|token|api[_ ]?key)\s*[:：=]\s*\S{3,}"
    r"|AccountKey=|SharedAccessSignature=|[?&]sig=|-----BEGIN [A-Z ]*PRIVATE KEY",
    re.I)
HEADERS = ["項目分類", "項次", "作業項目", "作業數量", "作業單位",
           "L1作業時間", "L2作業時間", "L1", "L2", "項目備註", "驗收項目"]
WIDTHS = [30, 7, 52, 9, 9, 12, 12, 10, 10, 70, 52]


def emit(text, stream=None):
    stream = stream or sys.stdout
    stream.buffer.write((str(text) + "\n").encode("utf-8"))
    stream.buffer.flush()


def die(text):
    emit("錯誤：" + text, sys.stderr)
    sys.exit(1)


def as_lines(value):
    """note／acceptance 可以是字串（\\n 分行）或字串陣列。"""
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        parts = [str(v) for v in value]
    else:
        parts = str(value).split("\n")
    return [p.strip() for p in parts if p.strip()]


def num(v):
    return f"{v:,.0f}" if float(v).is_integer() else f"{v:,}"


def normalize(spec):
    """驗證並補齊規格：自動編項次、檢查重複與空白、擋下帳密。回傳 (categories, warnings)。"""
    if not spec.get("categories"):
        die("規格沒有 categories")
    cats, seen, warnings = [], set(), []
    for ci, cat in enumerate(spec["categories"], 1):
        name = str(cat.get("name", "")).strip()
        if not name:
            die(f"第 {ci} 個分類沒有 name")
        if not cat.get("items"):
            die(f"分類「{name}」沒有任何作業項目")
        m = re.match(r"^(\d+(?:[-.]\w+)*)", name)
        prefix = m.group(1) if m else str(ci)
        items = []
        for ii, it in enumerate(cat["items"], 1):
            task = str(it.get("task", "")).strip()
            if not task:
                die(f"分類「{name}」第 {ii} 項沒有 task")
            no = str(it.get("no") or f"{prefix}.{ii}").strip()
            if no in seen:
                die(f"項次重複：{no}")
            seen.add(no)
            qty = it.get("qty")
            if qty is not None and not isinstance(qty, (int, float)):
                die(f"{no} 的 qty 必須是數字（現在是 {qty!r}）；單位請寫在 unit")
            row = {
                "no": no, "task": task, "qty": qty, "unit": str(it.get("unit") or "").strip(),
                "note": as_lines(it.get("note")), "acceptance": as_lines(it.get("acceptance")),
                "l1": it.get("l1_minutes"), "l2": it.get("l2_minutes"),
            }
            for lvl in ("l1", "l2"):
                if row[lvl] is not None and not isinstance(row[lvl], (int, float)):
                    die(f"{no} 的 {lvl}_minutes 必須是分鐘數（數字）")
            text = " ".join([task] + row["note"] + row["acceptance"])
            if SECRET_RE.search(text):
                die(f"{no} 疑似含帳密／金鑰字樣，請移除或遮罩後再產出")
            items.append(row)
        cats.append({"name": name, "items": items})
    missing = [it["no"] for c in cats for it in c["items"] if not it["acceptance"]]
    if missing:
        warnings.append(f"{len(missing)} 項沒有驗收項目：{'、'.join(missing)}"
                        "（create-agents 會在撰寫 §4／§11 時追問）")
    return cats, warnings


def item_total(it, lvl):
    mins = it[lvl]
    if mins is None:
        return None
    return mins * (it["qty"] if it["qty"] is not None else 1)


# ------------------------------------------------------------------ markdown

def md_field(label, value):
    parts = as_lines(value) if not isinstance(value, (int, float)) else [num(value)]
    if not parts:
        return []
    if len(parts) == 1:
        return [f"- {label}：{parts[0]}"]
    return [f"- {label}："] + [f"  - {p}" for p in parts]


def write_markdown(title, cats, out):
    levels = [l for l in ("l1", "l2") if any(it[l] is not None for c in cats for it in c["items"])]

    def hours_text(sums):
        return "／".join(f"{l.upper()} {num(sums[l])} 分鐘" for l in levels)

    lines = [f"# {title}", ""]
    grand = {l: 0 for l in levels}
    for cat in cats:
        lines += [f"## {cat['name']}", ""]
        sub = {l: 0 for l in levels}
        for it in cat["items"]:
            lines += [f"### {it['no']} {it['task']}", ""]
            if it["qty"] is not None:
                lines += md_field("作業數量", it["qty"])
            if it["unit"]:
                lines += md_field("作業單位", it["unit"])
            for l in levels:
                if it[l] is None:
                    continue
                per = f"／{it['unit']}" if it["unit"] else ""
                lines += md_field(f"{l.upper()}作業時間", f"{num(it[l])} 分鐘{per}")
                lines += md_field(l.upper(), f"{num(item_total(it, l))} 分鐘")
                sub[l] += item_total(it, l)
            lines += md_field("項目備註", it["note"]) + md_field("驗收項目", it["acceptance"])
            lines.append("")
        if levels:
            lines += [f"小計工時：{hours_text(sub)}", ""]
            for l in levels:
                grand[l] += sub[l]
    if levels:
        lines += [f"總計工時：{hours_text(grand)}", ""]
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines).rstrip() + "\n")


# ------------------------------------------------------------------ xlsx

def write_xlsx(title, cats, out):
    try:
        import openpyxl
        from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
        from openpyxl.utils import get_column_letter
    except ImportError:
        die("輸出 xlsx 需要 openpyxl：pip install openpyxl（或改輸出 .md）")

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Overall"  # 英文工作表名：部分預覽器對中文工作表名顯示空白
    font, bold = Font(name="微軟正黑體", size=10), Font(name="微軟正黑體", size=10, bold=True)
    thin = Side(style="thin")
    box = Border(left=thin, right=thin, top=thin, bottom=thin)
    head_fill = PatternFill("solid", fgColor="FF9DC3E6")
    sub_fill = PatternFill("solid", fgColor="FFFFFF00")
    wrap = Alignment(vertical="center", wrap_text=True)
    center = Alignment(horizontal="center", vertical="center", wrap_text=True)
    C = {h: i for i, h in enumerate(HEADERS, 1)}
    L = {h: get_column_letter(i) for h, i in C.items()}

    for h, i in C.items():
        cell = ws.cell(1, i, h)
        cell.font, cell.fill, cell.border, cell.alignment = bold, head_fill, box, center
        ws.column_dimensions[L[h]].width = WIDTHS[i - 1]
    ws.freeze_panes = "A2"

    def styled_row(r, fill=None, is_bold=False):
        for i in range(1, len(HEADERS) + 1):
            cell = ws.cell(r, i)
            cell.font, cell.border = (bold if is_bold else font), box
            cell.alignment = center if i in (C["項次"], C["作業數量"], C["作業單位"]) else wrap
            if fill:
                cell.fill = fill

    r, subtotal_rows = 2, []
    for cat in cats:
        start = r
        for it in cat["items"]:
            styled_row(r)
            ws.cell(r, C["項次"], it["no"])
            ws.cell(r, C["作業項目"], it["task"])
            if it["qty"] is not None:
                ws.cell(r, C["作業數量"], it["qty"])
            if it["unit"]:
                ws.cell(r, C["作業單位"], it["unit"])
            for lvl, unit_col, tot_col in (("l1", "L1作業時間", "L1"), ("l2", "L2作業時間", "L2")):
                if it[lvl] is None:
                    continue
                ws.cell(r, C[unit_col], it[lvl])
                qty_ref = f"{L['作業數量']}{r}*" if it["qty"] is not None else ""
                ws.cell(r, C[tot_col], f"={qty_ref}{L[unit_col]}{r}")
            ws.cell(r, C["項目備註"], "\n".join(it["note"]) or None)
            ws.cell(r, C["驗收項目"], "\n".join(it["acceptance"]) or None)
            r += 1
        styled_row(r, sub_fill, True)
        ws.cell(r, C["作業項目"], "小計")
        for col in ("L1", "L2"):
            ws.cell(r, C[col], f"=SUM({L[col]}{start}:{L[col]}{r - 1})")
        ws.cell(start, C["項目分類"], cat["name"])
        ws.merge_cells(start_row=start, start_column=1, end_row=r, end_column=1)
        ws.cell(start, 1).alignment = wrap
        subtotal_rows.append(r)
        r += 1

    styled_row(r, sub_fill, True)
    ws.cell(r, C["作業項目"], "總計")
    for col in ("L1", "L2"):
        ws.cell(r, C[col], "=" + "+".join(f"{L[col]}{x}" for x in subtotal_rows))
    wb.properties.title = title
    wb.save(out)


# ------------------------------------------------------------------ 自我檢查

def find_read_estimate(given):
    here = os.path.dirname(os.path.abspath(__file__))
    candidates = [given] if given else []
    candidates += [
        os.path.join(here, "..", "..", "create-agents"),                      # 同一個 skills 目錄
        os.path.join(os.path.expanduser("~"), ".claude", "skills", "create-agents"),
        os.path.join(os.getcwd(), ".claude", "skills", "create-agents"),
        os.path.join(os.getcwd(), ".agents", "skills", "create-agents"),
    ]
    for c in candidates:
        p = os.path.join(c, "scripts", "read_estimate.py")
        if os.path.exists(p):
            return os.path.abspath(p)
    return None


def self_check(out, cats, given):
    path = find_read_estimate(given)
    if not path:
        emit("略過自我檢查：找不到 create-agents 的 read_estimate.py（可用 --create-agents 指定技能目錄）")
        return True
    spec = importlib.util.spec_from_file_location("read_estimate", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    data = mod.parse(out)
    got = [it["no"] for c in data["categories"] for it in c["items"]]
    want = [it["no"] for c in cats for it in c["items"]]
    ok = got == want
    emit(f"自我檢查（create-agents read_estimate.py）：讀回 {len(data['categories'])} 類、{len(got)} 項"
         + ("，與規格一致" if ok else f"，與規格不一致！規格 {want}，讀回 {got}"))
    for w in data.get("warnings", []):
        emit("  read_estimate 警告：" + w)
    return ok


def main():
    ap = argparse.ArgumentParser(description="作業項目規格 → create-agents 讀得懂的工時估算表（md／xlsx）")
    ap.add_argument("--spec", required=True)
    ap.add_argument("--out", required=True, help="副檔名 .md／.markdown 輸出 markdown，其餘輸出 xlsx")
    ap.add_argument("--create-agents", help="create-agents 技能目錄，自我檢查用；預設自動尋找")
    a = ap.parse_args()

    with open(a.spec, encoding="utf-8") as f:
        spec = json.load(f)
    title = str(spec.get("title") or "工時估算表").strip()
    cats, warnings = normalize(spec)

    if os.path.splitext(a.out)[1].lower() in MD_EXTENSIONS:
        write_markdown(title, cats, a.out)
    else:
        write_xlsx(title, cats, a.out)
    n = sum(len(c["items"]) for c in cats)
    emit(f"已產生 {a.out}：{len(cats)} 類、{n} 項")
    for w in warnings:
        emit("提醒：" + w)
    if not self_check(a.out, cats, a.create_agents):
        sys.exit(1)


if __name__ == "__main__":
    main()
