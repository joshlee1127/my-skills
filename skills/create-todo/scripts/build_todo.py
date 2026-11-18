#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""用途：以工時估算表 xlsx 為版式範本，把建議待辦規格（JSON）產生成待辦清單 xlsx。
執行對象：本機檔案（讀範本、寫輸出）；不連線任何雲端服務，屬唯讀於客戶環境。

用法：
    python build_todo.py --template context/xxx-task.xlsx --spec spec.json --out doc/xxx-todo.xlsx
        [--sheet <範本工作表名>]

做了什麼：
- 沿用範本的欄位順序、字型、框線、填色、欄寬；資料列樣式取範本第一個資料列，
  小計／總計列樣式取範本的「小計」列（找不到就用資料列樣式＋粗體黃底）。
- 刪除範本原有資料列（範本備註欄常夾帶 tenantId 等機敏資訊，一列都不帶過來）。
- 每個分類：A 欄合併到小計列；小計 =SUM；最後一列總計＝各小計相加。
- 有填單位工時時：I（L2）＝作業數量×單位工時（公式），L1 同理；未填則留白。
- 不寫任何儲存格註解（VS Code 的 xlsx 預覽遇到註解會整份顯示空白）——估算依據改寫進 Notes 表。
- 只留兩個工作表：主表（預設 Overall）與 Notes，名稱用英文，理由同上（部分預覽器不支援中文工作表名）。

規格檔格式見 references/spec-format.md。
"""

import argparse
import copy
import json
import math
import sys

try:
    import openpyxl
    from openpyxl.styles import Alignment, Font, PatternFill, Border, Side
except ImportError:  # pragma: no cover
    sys.exit("需要 openpyxl：pip install openpyxl")


def emit(text):
    sys.stdout.buffer.write((str(text) + "\n").encode("utf-8"))
    sys.stdout.buffer.flush()


def die(text):
    sys.stderr.buffer.write(("錯誤：" + text + "\n").encode("utf-8"))
    sys.exit(1)


HEADER_KEYS = [
    ("category", ["項目分類", "分類"]),
    ("no", ["項次", "編號"]),
    ("task", ["作業項目", "工作項目"]),
    ("qty", ["作業數量", "數量"]),
    ("unit", ["作業單位", "單位"]),
    ("note", ["項目備註", "備註"]),
    ("acceptance", ["驗收項目", "驗收標準"]),
]
CANONICAL = {"category": 1, "no": 2, "task": 3, "qty": 4, "unit": 5,
             "l1_unit": 6, "l2_unit": 7, "l1": 8, "l2": 9, "note": 10, "acceptance": 11}


def text(v):
    return "" if v is None else str(v).replace(" ", "").replace("　", "").strip()


def locate_columns(ws):
    """找標題列並對應欄位；找不到的欄位退回估算表慣用的 A–K 版位。"""
    for r in range(1, min(ws.max_row, 15) + 1):
        vals = {c: text(ws.cell(r, c).value) for c in range(1, ws.max_column + 1)}
        if not any("作業項目" in v for v in vals.values()):
            continue
        cols = {}
        for key, kws in HEADER_KEYS:
            for c, v in vals.items():
                if v and any(k in v for k in kws) and c not in cols.values():
                    cols[key] = c
                    break
        for c, v in vals.items():
            u = v.upper()
            if "L1" in u and "時間" in u:
                cols.setdefault("l1_unit", c)
            elif "L2" in u and "時間" in u:
                cols.setdefault("l2_unit", c)
            elif u == "L1":
                cols.setdefault("l1", c)
            elif u == "L2":
                cols.setdefault("l2", c)
        for k, c in CANONICAL.items():
            cols.setdefault(k, c)
        return r, cols
    return 1, dict(CANONICAL)


def find_style_rows(ws, header_row, cols):
    data_row = sub_row = None
    for r in range(header_row + 1, ws.max_row + 1):
        t = text(ws.cell(r, cols["task"]).value)
        if not t:
            continue
        if any(w in t for w in ("小計", "合計", "總計")):
            sub_row = sub_row or r
        elif data_row is None:
            data_row = r
    return data_row or header_row + 1, sub_row


def row_height(texts):
    lines = 1
    for t, w in texts:
        if not t:
            continue
        n = 0
        for seg in str(t).split("\n"):
            n += max(1, math.ceil(sum(2 if ord(ch) > 255 else 1 for ch in seg) / max(w * 0.95, 8)))
        lines = max(lines, n)
    return max(18, 15 * lines + 4)


def build(template, spec, out, sheet=None):
    wb = openpyxl.load_workbook(template)
    ws = wb[sheet] if sheet else wb.worksheets[0]
    header_row, cols = locate_columns(ws)
    data_row, sub_row = find_style_rows(ws, header_row, cols)
    last_col = max(cols.values())
    letters = {c: openpyxl.utils.get_column_letter(c) for c in range(1, last_col + 1)}

    st_data = {c: copy.copy(ws.cell(data_row, c)._style) for c in range(1, last_col + 1)}
    if sub_row:
        st_sub = {c: copy.copy(ws.cell(sub_row, c)._style) for c in range(1, last_col + 1)}
        sub_fallback = False
    else:
        st_sub = st_data
        sub_fallback = True

    # 第一個資料列（含標題下的空白第二列）之後全部清掉
    first = header_row + 1
    while first <= ws.max_row and not any(ws.cell(first, c).value for c in range(1, last_col + 1)) \
            and first < data_row:
        first += 1  # 保留標題下方的空白標題列（範本常見兩列式標題）
    for rng in list(ws.merged_cells.ranges):
        if rng.max_row >= first:
            ws.unmerge_cells(str(rng))
    if ws.max_row >= first:
        ws.delete_rows(first, ws.max_row - first + 1)
    for k in [k for k in ws.row_dimensions if k >= first]:
        del ws.row_dimensions[k]
    for row in ws.iter_rows():
        for cell in row:
            cell.comment = None

    acc_letter = letters[cols["acceptance"]]
    if not ws.column_dimensions[acc_letter].width or ws.column_dimensions[acc_letter].width < 20:
        ws.column_dimensions[acc_letter].width = 55
    width = lambda key: ws.column_dimensions[letters[cols[key]]].width or 20

    num_fmt = "#,##0"
    list_label = spec.get("list_label", "帳戶")
    wrap = Alignment(horizontal="general", vertical="center", wrap_text=True)
    yellow = PatternFill("solid", fgColor="FFFFFF00")

    def style_row(r, styles):
        for c in range(1, last_col + 1):
            ws.cell(r, c)._style = copy.copy(styles[c])

    r = first
    subtotal_rows = []
    basis_rows = []
    total_items = 0
    for cat in spec["categories"]:
        start = r
        for it in cat["items"]:
            style_row(r, st_data)
            note = it.get("note", "")
            members = it.get("members")
            if members:
                note = (note + "\n" if note else "") + f"{list_label}：" + "、".join(members)
            qty = it.get("qty", len(members) if members else 1)
            if members and "qty" in it and it["qty"] != len(members):
                die(f"{it['no']} 的 qty={it['qty']} 與 members 數 {len(members)} 不一致")
            vals = {"category": cat["name"] if r == start else None, "no": str(it["no"]),
                    "task": it["task"], "qty": qty, "unit": it.get("unit", list_label if members else "式"),
                    "note": note, "acceptance": it.get("acceptance", "")}
            for k, v in vals.items():
                if v is not None:
                    ws.cell(r, cols[k]).value = v
            for k in ("task", "note", "acceptance"):
                ws.cell(r, cols[k]).alignment = wrap
            qcol = letters[cols["qty"]]
            for lvl in ("l1", "l2"):
                mins = it.get(f"{lvl}_minutes")
                if mins is not None:
                    u = ws.cell(r, cols[f"{lvl}_unit"]); u.value = mins; u.number_format = num_fmt
                    t = ws.cell(r, cols[lvl])
                    t.value = f"={qcol}{r}*{letters[cols[lvl + '_unit']]}{r}"; t.number_format = num_fmt
            if it.get("l2_minutes") is not None or it.get("l1_minutes") is not None:
                basis_rows.append(it)
            ws.row_dimensions[r].height = row_height(
                [(it["task"], width("task")), (note, width("note")), (vals["acceptance"], width("acceptance"))])
            total_items += 1
            r += 1
        end = r - 1
        style_row(r, st_sub)
        ws.cell(r, cols["task"]).value = "小計"
        for lvl in ("l1", "l2"):
            L = letters[cols[lvl]]
            c = ws.cell(r, cols[lvl]); c.value = f"=SUM({L}{start}:{L}{end})"; c.number_format = num_fmt
            if sub_fallback:
                c.fill = yellow
        if sub_fallback:
            ws.cell(r, cols["task"]).font = Font(name=ws.cell(start, cols["task"]).font.name, bold=True)
        ws.row_dimensions[r].height = 18
        ws.merge_cells(start_row=start, start_column=cols["category"], end_row=r, end_column=cols["category"])
        subtotal_rows.append(r)
        r += 1

    style_row(r, st_sub)
    ws.cell(r, cols["task"]).value = "總計"
    for lvl in ("l1", "l2"):
        L = letters[cols[lvl]]
        c = ws.cell(r, cols[lvl]); c.value = "=" + "+".join(f"{L}{x}" for x in subtotal_rows)
        c.number_format = num_fmt
        if sub_fallback:
            c.fill = yellow
    ws.row_dimensions[r].height = 18

    # 只留主表，再新建 Notes
    names = spec.get("sheet_names", {})
    for other in [s for s in wb.worksheets if s is not ws]:
        wb.remove(other)
    ws.title = names.get("main", "Overall")
    ns = wb.create_sheet(names.get("notes", "Notes"))
    font_name = ws.cell(header_row, cols["task"]).font.name or "微軟正黑體"
    f_norm, f_bold = Font(name=font_name, size=10), Font(name=font_name, size=10, bold=True)
    thin = Side(style="thin")
    box = Border(left=thin, right=thin, top=thin, bottom=thin)
    nr = 1
    ns.cell(nr, 1, spec.get("title", "建議待辦清單")).font = f_bold
    nr += 1
    for line in spec.get("notes", []):
        ns.cell(nr, 1, line).font = f_norm
        nr += 1
    if basis_rows:
        nr += 1
        ns.cell(nr, 1, spec.get("basis_title", "工時估算依據（資深工程師，L2）")).font = f_bold
        nr += 1
        for c, h in enumerate(["項次", "作業項目", "L2 單位工時（分鐘）", "估算依據"], 1):
            cell = ns.cell(nr, c, h); cell.font = f_bold; cell.border = box
            cell.alignment = Alignment(horizontal="center", vertical="center")
        nr += 1
        for it in basis_rows:
            mins = it.get("l2_minutes", it.get("l1_minutes"))
            for c, v in enumerate([str(it["no"]), it["task"], mins, it.get("basis", "")], 1):
                cell = ns.cell(nr, c, v); cell.font = f_norm; cell.border = box
                cell.alignment = Alignment(vertical="center", wrap_text=True,
                                           horizontal="center" if c in (1, 3) else "general")
            nr += 1
    for col, w in zip("ABCD", (10, 55, 18, 55)):
        ns.column_dimensions[col].width = w

    wb.active = 0
    wb.save(out)
    emit(f"已產生 {out}：{len(spec['categories'])} 類、{total_items} 項；小計列 {subtotal_rows}；總計列 {r}"
         + ("；範本無小計列，已用粗體黃底替代" if sub_fallback else ""))


def main():
    ap = argparse.ArgumentParser(description="以估算表為範本產生建議待辦清單 xlsx")
    ap.add_argument("--template", required=True)
    ap.add_argument("--spec", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--sheet")
    a = ap.parse_args()
    with open(a.spec, encoding="utf-8") as f:
        spec = json.load(f)
    nos = [str(it["no"]) for c in spec["categories"] for it in c["items"]]
    dup = {n for n in nos if nos.count(n) > 1}
    if dup:
        die(f"項次重複：{sorted(dup)}")
    build(a.template, spec, a.out, a.sheet)


if __name__ == "__main__":
    main()
