# Column mapping (`scheti-mapping/1`)

How `convert.py --mapping` reads a table that is not an AI Accounting export:
an ERP's Excel, a CSV/TXT journal, another program's export. A mapping is JSON,
saved in the client's folder (`scheti-clients/<ЕИК>/<name>.mapping.json`) and
reused for the next month's file of the same shape — the desktop app's „шаблон“.

Write one after `inspect_input.py` has shown the sheet, its header row and the
column letters. Then run `convert.py` and compare its totals with the source's
own totals before building.

## Contents
- A complete example
- Top-level keys
- Value sources
- Modifiers
- Rows: skip, stop, fill_down
- Documents and lines (grouping, line_sets)
- Recipes

## A complete example

A purchases journal, one row per invoice, 20% and 9% bases in separate columns,
continuation rows without a number:

```json
{
  "format": "scheti-mapping/1",
  "kind": "purchases",
  "name": "Покупки от Microinvest Склад (Excel)",
  "sheet": 1,
  "header_row": 2,
  "stop": [{"col": "A", "regex": "^(Общо|Всичко)"}],
  "fill_down": ["number", "date", "counterparty.name", "counterparty.vat"],
  "company": {"eik": "201654603"},
  "document": {
    "doc_type": {"col": "B", "map": {"Фактура": 1, "Дебитно известие": 2, "Кредитно известие": 3}},
    "number": "C",
    "date": "D",
    "counterparty.name": {"header": "Доставчик"},
    "counterparty.vat": {"first": [{"header": "ДДС №"}, {"header": "ЕИК"}]},
    "cash": {"col": "M", "map": {"в брой": true, "*": false}}
  },
  "line": {"account": {"value": "602"}, "treatment": {"value": "full"}},
  "line_sets": [
    {"net": "G", "vat": "H"},
    {"net": "I", "vat": "J"}
  ]
}
```

## Top-level keys

| key | meaning |
|-----|---------|
| `kind` | `sales`, `purchases` or `protocols` (required) |
| `name` | what it is, for the user |
| `sheet` | sheet name or number (1 = first; default 1) |
| `header_row` | the header row, 1-based (0 = none); `{"header": ...}` sources read it |
| `first_row` / `last_row` | data rows (default: after the header, to the end) |
| `skip` / `stop` | row rules (below) |
| `fill_down` | `true` or a list of document fields carried down from the row above when empty |
| `group_by` | document fields that identify a document (default: doc_type, number, counterparty.vat, counterparty.name; protocols: every row is a document) |
| `document` | document fields → value sources |
| `line` | line fields → value sources (sales, purchases) |
| `line_sets` | several lines from one row (below) |
| `company`, `settings` | copied into the documents JSON |

Document fields — sales: `doc_type number date tax_period accounting_date
counterparty.name counterparty.vat counterparty.eik folder comment cash
cash.account cash.operation_code currency.code currency.amount operation.code
operation.name receivable.account receivable.sub diary marker_8a different_base
category`. Purchases: the same, with `payable.account payable.marker bulgarian
treatment` instead of the receivable/marker/category ones. Protocols: `doc_type
number date accounting_date supplier.name supplier.vat folder comment
invoice.number invoice.date ground credit base tax vat_rate operation.code
operation.name_sales operation.name_purchases different_base force`.

Line fields: `account sub net vat total qty category treatment operation.code
operation.name`.

## Value sources

| form | value |
|------|-------|
| `"G"` | the cell in column G (a bare string is always a column letter) |
| `{"col": "G"}` | same |
| `{"header": "Дата"}` | the column whose header (in `header_row`) is exactly this (spaces and case ignored) |
| `{"header_contains": "основа"}` | the one column whose header contains this |
| `{"value": "602"}` | a constant |
| `{"first": [src, src, …]}` | the first non-empty |
| `{"sum": [src, src]}` / `{"diff": [a, b]}` | a + b … / a − b … (numbers) |
| `{"rate": [net_src, vat_src]}` | the VAT rate in whole percent, as text: `"20"`, `"9"`, `"0"` — use with `map` to pick a category |
| `{"template": "ф. {K} от {L}"}` | text with cells by letter or header name in braces |

Numbers in cells are read as Excel shows them (15 significant digits), so
1304.5800000000002 is 1304.58. Numbers written as text are read too: „1 234,56“,
„1234.56“, „(120,00)“ (negative), „-60“. Text dates „dd.mm.yyyy“ (also with
„/“ or „-“) and Excel dates are read without `date_format`.

After `convert.py`, `--show 3` prints the first documents as read — the quickest
way to see that a mapping does what you meant.

## Modifiers (on any `{...}` source)

| modifier | effect |
|----------|--------|
| `"map": {"Фактура": 1, "*": 1, "": 1}` | replace by a table (case and spaces ignored); `"*"` = anything else, `""` = empty. An unmapped value is an error, so new values in next month's file are noticed. |
| `"regex": "№\\s*(\\d+)"` | keep the first group (or the whole match) |
| `"date_format": "%m/%d/%Y"` | parse text dates in this format (American exports) |
| `"default": x` | when empty |
| `"negate": true` | change the sign |
| `"scale": 0.01` | multiply (e.g. amounts in стотинки) |

## Rows

- `skip`: a row is skipped when ANY rule matches (rules see the row before
  `fill_down`, so do not skip on a column that `fill_down` fills). `stop`: reading ends at the
  first row where any rule matches (totals rows).
- A rule: `{"col": "A", "empty": true}`, `{"col": "A", "not_empty": true}`,
  `{"header": "Вид", "regex": "^Общо"}`, `{"field": "number", "equals": "x"}`
  (`field` = a document field after its modifiers).
- Empty rows are always skipped.
- `fill_down`: ERP exports often write the number and date only on the first
  row of a document — list those fields.

## Documents and lines

Rows with equal `group_by` values make one document (in the order first seen);
document fields come from its first row (a different value on a later row is a
note). Each row adds its lines:

- with `line` only: one line per row;
- with `line_sets`: one line per set (`line` + the set's fields), skipping sets
  whose amounts are all empty or zero — for exports with a column pair per VAT
  rate or per diary column.

Rows whose amounts are all zero give no line (counted in the notes).

## Recipes

- **Category from the rate** (sales): `"category": {"rate": ["F", "G"], "map": {"20": "20", "9": "9", "0": "exempt"}}`
  — but 0% is ambiguous (ВОД, износ, услуги в ЕС, освободена): ask, or map 0% by
  another column (the client's country, an „основание“ text).
- **Treatment from a text column** (purchases): `"treatment": {"col": "N", "map": {"с право на пълен ДК": "full", "без право на ДК": "no-credit"}}`.
- **Only total and VAT given**: `"net": {"diff": ["H", "G"]}`, `"vat": "G"`, `"total": "H"`.
- **Number inside text** („Ф-ра № 1234/03.11“): `"number": {"col": "B", "regex": "№\\s*([0-9]+)"}`.
- **Credit notes with positive amounts**: map the type to 3; the builder writes
  type 3 negative (sales always; purchases with a warning).
- **Cash payment**: `"cash": {"col": "P", "map": {"В брой": true, "*": false}}` and the cash
  account / operation code in the profile (`settings.cash`).
