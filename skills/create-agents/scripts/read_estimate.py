#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把工時估算表（xlsx 或 markdown）解析成結構化資料，供撰寫 AGENTS.md 使用。

用法：
    python read_estimate.py <estimate.xlsx|estimate.md> [--format json|md] [--sheet <name>] [--out <path>]

依副檔名自動判斷：.md／.markdown 走 markdown 解析，其餘一律當 xlsx。兩種來源產出同一份結構，
下游（init_progress.py、AGENTS.md 撰寫）不需要知道原始格式。

Markdown 估算表格式：
    # 標題                  ← 一級標題 = 估算表名稱（取代 xlsx 的工作表名）
    ## 1. 項目分類          ← 二級標題 = 項目分類，原文照收（含編號）
    ### 1.1 作業項目        ← 三級標題 = 作業項目，開頭編號當項次
    - 作業數量：47          ← 「欄名：值」條列，欄名用與 xlsx 標題列相同的關鍵字比對
    - 項目備註：            ← 值可留空，改用下一層條列寫多行
      - 第一點
    小計工時：19 小時       ← 分類小計，掛回該分類的 hours

預設輸出 JSON（UTF-8）到 stdout；`--format md` 輸出人類可讀的大綱，方便直接貼進思考流程。

Windows 提醒：stdout 一律以 UTF-8 位元組輸出，但用管線接給另一支程式時，
對方可能以 cp950 解碼而讀成亂碼／JSON 解析失敗。要接續處理時請用 `--out` 直接寫檔。

設計重點：
- 工時估算表常見的三個坑：標題列不在第 1 列、「項目分類」只寫在該區塊第一列（合併儲存格）、
  每個區塊尾端有「小計」列。這支腳本都會處理，避免每次用技能時重新寫一份解析程式。
- 欄位名稱以關鍵字模糊比對，所以欄位順序不同、多了「作業數量」之類的欄位也不會壞掉。
- 手工維護的估算表常有資料打錯欄（例如標題「驗收項目」在 K 欄、內容卻打在 L 欄）。
  這種資料不會被丟掉，而是收進 item["extra"] 並在 warnings 中示警，讓使用者判斷該歸到哪一欄。
"""

import argparse
import json
import os
import re
import sys


# 欄位關鍵字 → 正規化欄名。比對時取第一個命中的關鍵字。
COLUMN_PATTERNS = [
    ("category", ["項目分類", "分類", "作業分類"]),
    ("no", ["項次", "編號", "序號"]),
    ("task", ["作業項目", "工作項目", "項目名稱"]),
    ("qty", ["作業數量", "數量"]),
    ("unit", ["作業單位", "單位"]),
    ("note", ["項目備註", "備註", "說明"]),
    ("acceptance", ["驗收項目", "驗收標準", "交付項目"]),
]

# 工時欄位另外處理：欄名含 L1/L2/工時/人天/人時 的都收進 hours。
HOURS_PATTERN = re.compile(r"(L\d|工時|人時|人天|時數)")

SUBTOTAL_WORDS = ("小計", "合計", "總計", "小　計", "Subtotal", "Total")
# 全表總計：不是作業項目，也不屬於任何分類——不能掛回最後一個分類，否則會蓋掉它的小計。
GRAND_TOTAL_WORDS = ("總計", "Total")


def is_grand_total(text):
    return any(w in text for w in GRAND_TOTAL_WORDS) and "Subtotal" not in text


def emit(text, stream=None):
    """以 UTF-8 位元組輸出，避開 Windows 主控台預設 cp950 把中文寫成亂碼。"""
    stream = stream or sys.stderr
    stream.buffer.write((text + "\n").encode("utf-8"))
    stream.buffer.flush()


def die(message):
    emit(message)
    sys.exit(1)


def cell_text(value):
    if value is None:
        return ""
    return str(value).strip()


def normalize_multiline(text):
    """儲存格內的換行在估算表裡代表「條列」，保留成 list 比壓成一行有用。"""
    parts = [p.strip() for p in re.split(r"[\r\n]+", text) if p.strip()]
    return parts


def find_header_row(ws, max_scan=15):
    """找出標題列：第一列同時出現「作業項目」類與其他已知欄位關鍵字的列。

    關鍵字直接取自 COLUMN_PATTERNS/HOURS_PATTERN，避免這裡另外維護一份字面
    清單、跟欄位比對邏輯本身的關鍵字表脫節（例如新增了同義詞卻漏改這裡）。
    """
    task_keywords = next(kws for key, kws in COLUMN_PATTERNS if key == "task")
    other_keywords = [kw for key, kws in COLUMN_PATTERNS if key != "task" for kw in kws]
    for row in ws.iter_rows(min_row=1, max_row=min(ws.max_row, max_scan)):
        texts = [cell_text(c.value) for c in row]
        joined = " ".join(texts)
        if any(k in joined for k in task_keywords) and (
            any(k in joined for k in other_keywords) or HOURS_PATTERN.search(joined)
        ):
            return row[0].row, texts
    return None, None


def map_columns(header_texts):
    """回傳 {正規化欄名: 欄索引(0-based)} 與 hours 欄清單。"""
    mapping = {}
    hours_cols = []
    for idx, text in enumerate(header_texts):
        if not text:
            continue
        flat = text.replace(" ", "")
        matched = False
        for key, keywords in COLUMN_PATTERNS:
            if key in mapping:
                continue
            if any(kw in flat for kw in keywords):
                mapping[key] = idx
                matched = True
                break
        if not matched and HOURS_PATTERN.search(flat):
            hours_cols.append((idx, text))
    return mapping, hours_cols


MD_EXTENSIONS = (".md", ".markdown")


def parse(path, sheet_name=None):
    """依副檔名分派：markdown 走 parse_markdown，其餘當 xlsx。"""
    if os.path.splitext(path)[1].lower() in MD_EXTENSIONS:
        return parse_markdown(path)
    return parse_xlsx(path, sheet_name)


def parse_xlsx(path, sheet_name=None):
    try:
        import openpyxl  # 延遲匯入：只讀 markdown 時不需要裝 openpyxl
    except ImportError:  # pragma: no cover
        die("需要 openpyxl：pip install openpyxl")
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb[sheet_name] if sheet_name else wb.worksheets[0]

    header_row, header_texts = find_header_row(ws)
    if header_row is None:
        die(
            "找不到標題列（需含「作業項目」與「項目分類/項次/備註/工時」之一）。"
            "請用 --sheet 指定工作表，或確認這份檔案是工時估算表。"
        )

    cols, hours_cols = map_columns(header_texts)
    if "task" not in cols:
        die("標題列缺少「作業項目」欄，無法解析。")

    def get(row, key):
        idx = cols.get(key)
        if idx is None or idx >= len(row):
            return ""
        return cell_text(row[idx].value)

    known_cols = set(cols.values()) | {idx for idx, _ in hours_cols}
    warnings = []
    orphan_cols = set()

    categories = []
    current = None
    current_name = ""

    for row in ws.iter_rows(min_row=header_row + 1):
        cat = get(row, "category")
        task = get(row, "task")

        # 分類欄有值就開新區塊；沒值代表沿用上一個分類（合併儲存格或留白）。
        if cat and cat != current_name:
            current_name = cat
            current = {"category": cat, "items": [], "hours": {}}
            categories.append(current)

        if not task:
            continue

        if any(w in task for w in SUBTOTAL_WORDS):
            # 小計列：把工時掛回該分類，不當成作業項目；總計列直接略過。
            if current is not None and not is_grand_total(task):
                for idx, label in hours_cols:
                    val = cell_text(row[idx].value) if idx < len(row) else ""
                    if val:
                        current["hours"][label.strip()] = val
            continue

        if current is None:
            current = {"category": "(未分類)", "items": [], "hours": {}}
            categories.append(current)

        item = {
            "no": get(row, "no"),
            "task": task,
            "note": normalize_multiline(get(row, "note")),
            "acceptance": normalize_multiline(get(row, "acceptance")),
        }
        qty, unit = get(row, "qty"), get(row, "unit")
        if qty or unit:
            item["quantity"] = (qty + " " + unit).strip()
        item_hours = {}
        for idx, label in hours_cols:
            val = cell_text(row[idx].value) if idx < len(row) else ""
            if val and val != "0":
                item_hours[label.strip()] = val
        if item_hours:
            item["hours"] = item_hours

        # 標題列沒有涵蓋到的欄位：不要靜靜丟掉，收進 extra 並記下欄位代號。
        extra = []
        for idx, cell in enumerate(row):
            if idx in known_cols:
                continue
            text = cell_text(cell.value)
            if text:
                extra.append({"column": cell.column_letter, "value": normalize_multiline(text)})
                orphan_cols.add(cell.column_letter)
        if extra:
            item["extra"] = extra

        current["items"].append(item)

    if orphan_cols:
        warnings.append(
            "欄位 %s 有資料但標題列沒有對應欄名，內容已放進各項目的 extra；"
            "常見原因是打錯欄（例如驗收項目往右偏一欄），請人工判斷歸屬。"
            % "、".join(sorted(orphan_cols))
        )
    if "acceptance" not in cols:
        warnings.append("標題列沒有「驗收項目」欄，AGENTS.md 的驗收標準需另行向使用者確認。")

    categories = [c for c in categories if c["items"]]
    return {
        "source": path,
        "sheet": ws.title,
        "header_row": header_row,
        "columns": sorted(cols.keys()) + [l for _, l in hours_cols],
        "warnings": warnings,
        "categories": categories,
    }


# ---------------------------------------------------------------- markdown

MD_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
MD_NUMBER_RE = re.compile(r"^(\d+(?:\.\d+)*)\.?\s+(.*)$")
MD_BULLET_RE = re.compile(r"^(\s*)[-*+]\s+(.*)$")
MD_KV_RE = re.compile(r"^\**([^：:*`]{1,20}?)\**\s*[：:]\s*(.*)$")
MD_SUBTOTAL_RE = re.compile(r"^\**(小計|合計|總計|Subtotal|Total)([^：:*]*)\**\s*[：:]\s*(.+)$",
                            re.IGNORECASE)
LOOSE_LABEL = "(未標欄名)"


def md_field_key(label):
    """把條列欄名對到正規化欄名；工時類回傳 'hours'，對不上回傳 None。

    沿用 xlsx 標題列的同一份關鍵字表，兩種格式的欄名認法才不會各走各的。
    """
    flat = label.replace(" ", "")
    for key, keywords in COLUMN_PATTERNS:
        if key in ("category", "task"):
            continue  # 分類與作業項目由標題層級決定
        if any(kw in flat for kw in keywords):
            return key
    if HOURS_PATTERN.search(flat):
        return "hours"
    return None


def parse_markdown(path):
    with open(path, encoding="utf-8-sig") as f:
        lines = f.read().splitlines()

    title = ""
    categories = []
    current = None
    item = None
    field = None  # (key, label)：目前的「欄名：值」條列，接收下一層條列與續行
    field_indent = -1
    in_code = False
    unknown_labels = set()
    loose_items = []

    def new_category(name):
        cat = {"category": name, "items": [], "hours": {}}
        categories.append(cat)
        return cat

    def add_value(it, key, label, value):
        if not value:
            return
        if key in ("note", "acceptance"):
            it[key].append(value)
        elif key in ("qty", "unit"):
            it["_" + key] = value
        elif key == "no":
            it["no"] = value
        elif key == "hours":
            it.setdefault("hours", {})[label] = value
        else:
            # 對不上的欄名不丟掉，收進 extra；column 放欄名（xlsx 放的是欄位代號）。
            extras = it.setdefault("extra", [])
            for ex in extras:
                if ex["column"] == label:
                    ex["value"].append(value)
                    break
            else:
                extras.append({"column": label, "value": [value]})
            if label == LOOSE_LABEL and it["task"] not in loose_items:
                loose_items.append(it["task"])

    def joined(prev, text):
        # 英數字之間補空白（"Azure" + "Portal"），中文之間直接相接（「逐一列」+「出」）
        sep = " " if prev and prev[-1].isascii() and prev[-1].isalnum() \
            and text[0].isascii() and text[0].isalnum() else ""
        return prev + sep + text

    def continue_value(it, key, label, text):
        """續行：接到該欄位目前最後一個值後面；該欄位還沒有值時就當成第一個值。"""
        if key in ("note", "acceptance"):
            values = it[key]
        elif key in ("qty", "unit"):
            it["_" + key] = joined(it.get("_" + key, ""), text)
            return
        elif key == "no":
            it["no"] = joined(it["no"], text)
            return
        elif key == "hours":
            hours = it.setdefault("hours", {})
            hours[label] = joined(hours.get(label, ""), text)
            return
        else:
            values = next((ex["value"] for ex in it.get("extra", []) if ex["column"] == label), None)
        if values:
            values[-1] = joined(values[-1], text)
        else:
            add_value(it, key, label, text)

    def finish(it):
        if it is None:
            return
        qty, unit = it.pop("_qty", ""), it.pop("_unit", "")
        if qty or unit:
            it["quantity"] = (qty + " " + unit).strip()

    for raw in lines:
        if raw.strip().startswith("```"):
            in_code = not in_code
            continue
        if in_code or not raw.strip():
            continue

        h = MD_HEADING_RE.match(raw)
        if h:
            level, text = len(h.group(1)), h.group(2).strip()
            if level == 1:
                title = title or text
                continue
            m = MD_NUMBER_RE.match(text)
            no, name = (m.group(1), m.group(2).strip()) if m else ("", text)
            if level == 2:
                finish(item)
                item, field = None, None
                current = new_category(text)  # 分類保留原文（含編號），與 xlsx 儲存格原樣一致
            elif level == 3:
                finish(item)
                if current is None:
                    current = new_category("(未分類)")
                item = {"no": no, "task": name, "note": [], "acceptance": []}
                current["items"].append(item)
                field, field_indent = None, -1
            continue

        stripped = raw.strip()
        bullet = MD_BULLET_RE.match(raw)

        sub = MD_SUBTOTAL_RE.match(stripped)
        if sub and not bullet:
            if current is not None and not is_grand_total(sub.group(1)):
                current["hours"][sub.group(2).strip() or "工時"] = sub.group(3).strip()
            finish(item)
            item, field = None, None
            continue

        if item is None:
            continue  # 作業項目以外的說明文字不影響結構

        if bullet:
            indent = len(bullet.group(1).expandtabs(4))
            content = bullet.group(2).strip()
            if field is not None and indent > field_indent:
                add_value(item, field[0], field[1], content)
                continue
            kv = MD_KV_RE.match(content)
            if kv:
                label, value = kv.group(1).strip(), kv.group(2).strip()
                key = md_field_key(label)
                if key is None:
                    unknown_labels.add(label)
                field, field_indent = (key, label), indent
                add_value(item, key, label, value)
            else:
                field, field_indent = None, -1
                add_value(item, None, LOOSE_LABEL, content)
            continue

        # 非條列文字：Markdown 的軟換行——接回前一個欄位最後一句的尾巴，不另成一條；
        # 沒有欄位可接就收進 extra。
        if field is not None:
            continue_value(item, field[0], field[1], stripped)
        else:
            add_value(item, None, LOOSE_LABEL, stripped)

    finish(item)

    warnings = []
    if unknown_labels:
        warnings.append(
            "條列欄名 %s 對不上已知欄位（作業數量／作業單位／工時／項目備註／驗收項目…），"
            "內容已放進各項目的 extra；請人工判斷歸屬，常見情況是驗收標準換了說法。"
            % "、".join(sorted(unknown_labels))
        )
    if loose_items:
        warnings.append(
            "作業項目 %s 有不是「欄名：值」格式的內容，已放進 extra 的「%s」，請人工判斷歸屬。"
            % ("、".join(loose_items), LOOSE_LABEL)
        )
    all_items = [it for c in categories for it in c["items"]]
    missing = [it["task"] for it in all_items if not it["acceptance"]]
    if all_items and len(missing) == len(all_items):
        warnings.append("沒有任何作業項目寫「驗收項目」，AGENTS.md 的驗收標準需另行向使用者確認。")
    elif missing:
        warnings.append("下列作業項目沒有驗收項目：%s" % "、".join(missing))

    return {
        "source": path,
        "sheet": title or os.path.basename(path),
        "header_row": None,
        "columns": ["markdown"],
        "warnings": warnings,
        "categories": [c for c in categories if c["items"]],
    }


def to_markdown(data):
    label = "標題" if data.get("header_row") is None else "工作表"
    lines = [f"# 工時估算表解析：{data['source']}（{label}：{data['sheet']}）", ""]
    for w in data.get("warnings", []):
        lines.append(f"> ⚠️ {w}")
    if data.get("warnings"):
        lines.append("")
    for cat in data["categories"]:
        hours = "、".join(f"{k}={v}" for k, v in cat["hours"].items())
        lines.append(f"## {cat['category']}" + (f"　（小計 {hours}）" if hours else ""))
        for item in cat["items"]:
            no = f"{item['no']} " if item["no"] else ""
            lines.append(f"- {no}{item['task']}")
            for n in item["note"]:
                lines.append(f"  - 備註：{n}")
            for a in item["acceptance"]:
                lines.append(f"  - 驗收：{a}")
            for ex in item.get("extra", []):
                for v in ex["value"]:
                    lines.append(f"  - 未對應欄位({ex['column']})：{v}")
        lines.append("")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("--format", choices=["json", "md"], default="json")
    ap.add_argument("--sheet")
    ap.add_argument("--out", help="輸出檔路徑（UTF-8）。要接續處理時用這個，避免管線編碼問題。")
    args = ap.parse_args()

    data = parse(args.path, args.sheet)
    if args.format == "md":
        out = to_markdown(data)
    else:
        out = json.dumps(data, ensure_ascii=False, indent=2)

    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(out + "\n")
        emit("wrote %s (%d categories)" % (args.out, len(data["categories"])), sys.stdout)
        for w in data.get("warnings", []):
            emit("WARNING: " + w)
        return

    # Windows 主控台預設是 cp950，中文會炸；直接寫 UTF-8 bytes 繞開。
    sys.stdout.buffer.write(out.encode("utf-8"))
    sys.stdout.buffer.write(b"\n")


if __name__ == "__main__":
    main()
