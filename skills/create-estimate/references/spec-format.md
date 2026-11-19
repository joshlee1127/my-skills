# 估算表規格檔（spec.json）格式

`build_estimate.py` 只負責排版與驗證，內容全部來自這份 JSON。規格檔是中間產物，寫在 scratchpad。
欄位命名與 create-todo 的 spec.json 相同（`no`、`task`、`qty`、`unit`、`note`、`acceptance`、`l1_minutes`、`l2_minutes`），
兩邊的知識可以互通。

```json
{
  "title": "ACME 網路設備盤點工時估算表",
  "categories": [
    {
      "name": "1. 前置作業",
      "items": [
        {
          "task": "取得交換器唯讀帳號",
          "acceptance": "可用唯讀帳號登入所有交換器"
        },
        {
          "task": "確認設備清單",
          "qty": 12, "unit": "台",
          "note": ["由客戶提供", "含機房與分點"]
        }
      ]
    },
    {
      "name": "2. 設定檢查",
      "items": [
        {
          "no": "2.1",
          "task": "檢查 VLAN 設定",
          "qty": 12, "unit": "台",
          "l2_minutes": 10,
          "acceptance": ["每台列出 VLAN 與用途", "標出未使用的 VLAN"]
        }
      ]
    }
  ]
}
```

## 欄位

| 欄位 | 必填 | 說明 |
| --- | --- | --- |
| `title` | 建議 | markdown 的一級標題；xlsx 寫進檔案屬性。預設「工時估算表」 |
| `categories[].name` | 是 | 項目分類，建議「N. 名稱」；開頭的編號也用來自動編項次 |
| `items[].task` | 是 | 作業項目，保留來源用詞 |
| `items[].no` | 否 | 項次。沒給就依分類編號自動編（`1.1`、`1.2`…）；來源有完整編號時照抄。全表不可重複 |
| `items[].qty` | 否 | 作業數量，必須是數字。**來源沒寫就不要給**，不要用 1 補 |
| `items[].unit` | 否 | 作業單位：帳戶／台／訂閱／式…… |
| `items[].note` | 否 | 項目備註，字串（`\n` 分行）或字串陣列；多行會變成下一層條列 |
| `items[].acceptance` | 建議 | 驗收項目，格式同 `note`。只放使用者確認過的 |
| `items[].l1_minutes` | 否 | L1（一般工程師）單位工時，分鐘 |
| `items[].l2_minutes` | 否 | L2（資深工程師）單位工時，分鐘 |

工時：有 `qty` 時合計＝數量 × 單位工時，沒有 `qty` 時合計＝單位工時。
markdown 每類尾端寫「小計工時」、全表寫「總計工時」；xlsx 用公式。沒有任何工時時不寫小計數字。

## 輸出對照

markdown（與 create-agents 的 markdown 估算表格式相同）：

```markdown
# ACME 網路設備盤點工時估算表

## 2. 設定檢查

### 2.1 檢查 VLAN 設定

- 作業數量：12
- 作業單位：台
- L2作業時間：10 分鐘／台
- L2：120 分鐘
- 驗收項目：
  - 每台列出 VLAN 與用途
  - 標出未使用的 VLAN

小計工時：L2 120 分鐘
```

xlsx：工作表 `Overall`，欄位依序為
項目分類｜項次｜作業項目｜作業數量｜作業單位｜L1作業時間｜L2作業時間｜L1｜L2｜項目備註｜驗收項目。
