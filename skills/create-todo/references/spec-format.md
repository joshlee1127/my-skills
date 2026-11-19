# 待辦規格檔（spec.json）格式

`build_todo.py` 只負責「把規格排成範本版式」，內容全部來自這份 JSON。
同一份規格可產出 xlsx（`--out *.xlsx`，需 `--template`）或 markdown（`--out *.md`）；
`sheet_names` 只對 xlsx 有意義，markdown 版的 `notes` 與工時依據表寫在檔尾「## 附註」。
規格檔是中間產物，放 scratchpad 或 `data/`，不要放進 `doc/`。

```json
{
  "title": "ACME Azure Storage 建議待辦清單",
  "list_label": "帳戶",
  "sheet_names": {"main": "Overall", "notes": "Notes"},
  "notes": [
    "來源：盤點結果 doc/1.2–1.6（2026-11-18，唯讀盤點）；版式沿用 context/acme-task.xlsx。",
    "本表所列皆為建議，盤點期間未對環境做任何變更；是否執行由 ACME 決定。",
    "每個分類的小計與最後一列總計以 SUM 公式自動加總 H（L1）、I（L2）欄。",
    "工時單位為分鐘，以資深工程師估算，填於 L2 欄：G「L2作業時間」為單位工時，I「L2」＝作業數量 × 單位工時（公式）。L1 欄未估算、留白。",
    "工時含執行、Portal 驗證與紀錄；不含等待客戶回覆、核准與變更視窗的時間。各項估算依據見下方「工時估算依據」表。"
  ],
  "categories": [
    {
      "name": "1. 診斷 Log 啟用（承盤點 1.3）",
      "items": [
        {
          "no": "1.1",
          "task": "規劃診斷 Log 目的地與保留期",
          "qty": 1, "unit": "式",
          "note": "決定接收 Log 的 workspace、保留天數，並估算費用。\n依據：doc/1.3-diagnostic-log.md §3",
          "acceptance": "客戶確認 workspace、保留天數與預估費用",
          "l2_minutes": 120,
          "basis": "workspace 選定、保留期與資料量／費用估算"
        },
        {
          "no": "1.2",
          "task": "高優先帳戶建立 Blob 服務診斷設定",
          "members": ["acmeprod01", "acmeprod02", "acmetfstate"],
          "note": "啟用 StorageRead、StorageWrite、StorageDelete，送往 1.1 決定的 workspace。",
          "acceptance": "Portal → Monitoring → Diagnostic settings → blob 可見設定且三類 Log 皆勾選",
          "l2_minutes": 10,
          "basis": "CLI 批次建立診斷設定＋Portal 抽驗"
        }
      ]
    }
  ]
}
```

## 欄位

| 欄位 | 必填 | 說明 |
| --- | --- | --- |
| `title` | 建議 | Notes 第一列的標題 |
| `list_label` | 否 | 成員清單的標籤，預設「帳戶」；主機盤點可用「主機」、網路可用「設備」 |
| `sheet_names` | 否 | 預設 `Overall`／`Notes`。保持英文（理由見 SKILL.md） |
| `notes` | 建議 | Notes 的說明列，一句一列 |
| `basis_title` | 否 | 工時依據表標題，預設「工時估算依據（資深工程師，L2）」 |
| `categories[].name` | 是 | 分類名稱，寫在 A 欄並合併到小計列 |
| `items[].no` | 是 | 項次（字串，如 `"2.3"`），全表不可重複 |
| `items[].task` | 是 | 作業項目 |
| `items[].members` | 否 | 涉及的對象清單。給了就自動在備註最後加「<list_label>：a、b、c」，且 `qty` 預設為清單長度、`unit` 預設為 `list_label` |
| `items[].qty` | 否 | 作業數量；與 `members` 同時給且不相等會報錯（刻意的，避免數字和清單對不上） |
| `items[].unit` | 否 | 作業單位：帳戶／share／主機／式……，未給且無 members 時為「式」 |
| `items[].note` | 否 | 項目備註；換行用 `\n` |
| `items[].acceptance` | 建議 | 驗收項目 |
| `items[].l2_minutes` | 否 | L2（資深工程師）單位工時，分鐘；有填才寫 G 欄與 I 欄公式 |
| `items[].l1_minutes` | 否 | L1 單位工時；使用者有要求才填 |
| `items[].basis` | 有工時就要填 | 估算依據，寫進 Notes 的依據表（不寫成儲存格註解） |

## 從盤點文件抽成員清單

成員清單一定要由程式從盤點文件或 `data/` 原始輸出讀出來，並 `assert` 筆數，不要手打——
手打 47 個帳戶名稱幾乎必錯，而數量欄就是報價依據。典型寫法（依實際文件表格調整 regex）：

```python
import re
def priority_lists(doc_path):
    """讀「| 高（20） | 理由 | `a`、`b`… |」這種建議表，回傳 {'高': [...], ...}"""
    out = {}
    for line in open(doc_path, encoding="utf-8"):
        m = re.match(r"^\| (高|中|低)（(\d+)） \| [^|]+ \| (.+) \|$", line.strip())
        if m:
            names = re.findall(r"`([^`]+)`", m.group(3))
            assert len(names) == int(m.group(2)), (doc_path, m.group(1))
            out[m.group(1)] = names
    assert set(out) == {"高", "中", "低"}, doc_path
    return out
```

抽取腳本與規格檔都是一次性的中間產物，寫在 scratchpad；`build_todo.py` 才是要重複用的部分。
