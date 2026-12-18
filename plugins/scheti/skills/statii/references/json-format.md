# Documents JSON (`scheti-documents/1`)

The one input `build.py` takes. `convert.py` writes it from an AI Accounting
export or through a mapping; you can also write it yourself (a small Python
script) when a source is too irregular for a mapping. Unknown keys are ignored,
so you can keep notes in it.

## Contents
- Top level
- Values (numbers, dates, codes)
- Sales document (`kind: "sales"`)
- Purchases document (`kind: "purchases"`)
- Protocol document (`kind: "protocols"`)
- Where a value comes from (document → file settings → profile → default)

## Top level

```json
{
  "format": "scheti-documents/1",
  "kind": "sales",
  "company": {"eik": "123456786"},
  "settings": {"accounting_date": "tax_period"},
  "documents": [ ... ]
}
```

| key | meaning |
|-----|---------|
| `kind` | `sales` (продажби), `purchases` (покупки), `protocols` (протоколи за самоначисляване) |
| `company.eik` | the client company's ЕИК — the file's `BULSTAT=` line (digits only are written; 9, 10 or 13 expected). Can come from the profile instead. |
| `settings` | overrides the profile's settings for this file (see `profile-format.md`) |
| `documents` | the documents, in the order they are written |
| `source_rows`, `source_index` (in a document) | where it came from: messages („№ 123 (документ 4, редове 5–7)“) and the review workbook's „Източник“ sheet |
| `source` | what convert.py read: `file` (full path), `sheet`, `layout` or `mapping`, `header_row`, `first_row`, `last_row` — the review workbook shows those rows with the document each went into. Write it when you make the documents yourself from a table. |

## Values

- **Numbers**: JSON numbers or strings — `1234.56`, `"1 234,56"`, `"1.234,56"`,
  `"(12,50)"` (negative), `"12,50-"`, `"100 лв."`. `null`, `""` and `"-"` are empty.
  Anything else is an error — a wrong amount never becomes a quiet zero.
- **Dates**: `"dd.mm.yyyy"` (also `/` and `-`), `"yyyy-mm-dd"`, or an Excel serial number.
- **Tax period**: `"mm.yyyy"` (also `mm/yyyy`, `yyyy-mm`); a full date is taken as it is.
- **Codes** (document type, operation codes): integers or digit strings.
- **Text**: one line; `|` is removed (it is the file's separator); Greek letters in
  a document number become Latin (Windows-1251 has no Greek) with a warning.

## Sales document

```json
{
  "doc_type": 1, "number": "0000001234", "date": "03.11.2026",
  "tax_period": "11.2026",
  "counterparty": {"name": "Алфа ООД", "vat": "BG123456789"},
  "folder": 1,
  "operation": {"code": "10", "name": "Продажба на стоки"},
  "cash": true,
  "comment": "по договор 12/2026",
  "lines": [
    {"account": "702", "sub": "1", "net": 1000, "vat": 200, "total": 1200, "qty": 5,
     "category": "20", "operation": {"code": "10", "name": "Продажба на стоки"}}
  ]
}
```

| field | required | meaning |
|-------|----------|---------|
| `doc_type` | yes | code from „Вид документ“ (`doc-types` in `accounts.md`): 1 фактура, 2 дебитно, 3 кредитно известие, 11–13 касова отчетност, 81 отчет за продажбите… |
| `number` | yes | document number (over 20 characters → warning) |
| `date` | yes | document date |
| `tax_period` | no | used when `settings.accounting_date` is `tax_period` |
| `accounting_date` | no | explicit счетоводна дата (wins over everything) |
| `counterparty.name` | yes | client name |
| `counterparty.vat` / `.eik` | no (warning) | the identifier written in the header row: `vat` (ДДС №, e.g. BG123456789, IT01234567897) when present, else `eik`. A source column holding either („ДДС № / ЕИК“) → map it to `vat` as it is. For purchases it also decides Bulgarian vs foreign (BG/digits = Bulgarian). Счетоводство Плюс finds the partner by this number: a partner outside the EU with none gets the client's substitute (fifteen nines + a suffix), a private person the number of „Физически лица“ (`general-truths.md` §4–5) |
| `folder` | yes* | папка (номенклатура „Папки“) — *or `settings.folder` |
| `receivable` | no | `{"account": "411", "sub": "AN"}` — overrides `settings.receivable` |
| `operation` | yes* | `{code, name}`, just the code, or just `{name}` (the code then comes from the lines or the settings). *If missing: the operation of the line account with the biggest total, then `settings.operation`. The code is from the program's list (`operation-codes.md`); the name is the diary text (к.8, max 30 characters) — it goes to НАП, so a short description of the document beats the code's name. |
| `cash` | no | `true` (account and code from `settings.cash`) or `{"account": "501", "operation_code": "20"}` → the cash-payment statement (статия 2) |
| `currency` | no | `{"code": "USD", "amount": 1234.5}` — written on the receivable only when `settings.receivable_currency_code` is set |
| `comment` | no | the STTV comment (max 255 characters) |
| `diary` | no | `false` → no дневник rows (Prod/STTV) for this document |
| `category` | no | default `category` for its lines |
| `marker_8a` | no | `"01"` / `"02"` — чл.163а on the supplier's side (к.8а; only к.9 and к.11 filled) |
| `different_base` | no | `true` → „различна основа“ (T) |
| `lines` | yes | one per revenue account / diary column — see below |

Line: `account` (Кт, required), `sub` (подсметка / аналитичност), `net`
(required), `vat`, `total` (= net + vat when missing; checked when given),
`qty`, `category` (дневник column — `sales-diary.md`), `operation`.
Lines with the same `account`+`sub` fold into one credit; the diary sums lines by
category. A line in category `none` goes into the statement but not the diary.

**Signs.** Write amounts as they are on the document. Document types listed in
`settings.negative_doc_types` (default 3, 13, 23 — the кредитни известия) are
written negative whatever the sign in the source; all other types positive. A
document whose lines have different signs (an advance deducted on the invoice) is
refused — ask the accountant how to book it.

## Purchases document

Same header fields as sales, with the supplier in `counterparty`, plus:

| field | meaning |
|-------|---------|
| `payable` | `{"account": "401", "marker": "PN"}` — overrides `settings.payable` |
| `treatment` | default ДДС третиране for its lines |
| `bulgarian` | `true` / `false` — overrides the rule „BG/9/10/13 digits = Bulgarian supplier“ |
| `currency` | `{"code": "USD", "amount": ...}` — the payable gets the amount in currency when `settings.currency_marker` is set |
| `diary` | `false` → not in дневник покупки (no POK/STTV) |

Line: `account` (Дт: 602, 601, 304…), `sub`, `net`, `vat`, `total`, `qty`,
`treatment` (`purchases-diary.md`: full, partial, no-credit, untaxed, 163a-01,
163a-02, not-in-diary, other), `operation`. Lines fold into one debit per
`account`+`sub`; the operation of the account with the biggest base becomes the
document's (`operation` on the document wins).

The supplier name is written in capitals (as the converters always did; turn off
with `settings.uppercase_names: false`). A кредитно известие with positive
amounts is written negative (warning). A foreign supplier — not Bulgarian by its
ДДС №, or `bulgarian: false` — gets only the header row and the statement
(gross, no 4531, no diary) while `settings.foreign_header_only` is on; see
`open-questions.md`. A Bulgarian partner's document number is exactly 10
digits in `build.py` — in the diary and outside it: a shorter one gets leading
zeros („1234“ → „0000001234“), any other is an error, with the number's digits
proposed; Счетоводство Плюс refuses them (`settings.strict_numbers`,
`profile-format.md`). A payable account of the cash or a bank (`5011` — a РКО
paid straight from the cash) is written without sub-account and partida, and
without a second payment статия.

## Protocol document

```json
{
  "date": "04.11.2026",
  "supplier": {"name": "Example Software GmbH", "vat": "DE123456789"},
  "base": 250, "vat_rate": 20,
  "ground": "services", "credit": "full",
  "invoice": {"number": "INV-2026-0042"}
}
```

| field | meaning |
|-------|---------|
| `number` | protocol number (written with 10 digits: `0000000893`). `build.py` numbers the protocols on from `--last-protocol`, the client's last number, asked for every file, and writes over this one (with a note) |
| `date` | protocol date — never before the invoice's (`invoice.date`; `build.py` stops it); `settings.earlier_date` may move it (`protocol-grounds.md`); `accounting_date` defaults to it |
| `supplier` | `{name, vat}` — the foreign supplier (ДДС № required) |
| `base` | данъчна основа — the document amount |
| `tax` / `vat_rate` | the tax, or the rate to compute it (`settings.vat_rate`, default 20) |
| `ground` | основание: `services`, `vop`, `install`, `gas-electricity`, `163a-01`, `163a-02`, `personal-use` (`protocol-grounds.md`) |
| `credit` | право на данъчен кредит: `full` (default), `partial`, `none`, `absent` (no дневник-покупки row) |
| `comment` or `invoice` | STTV comment; or `{"number": "...", "date": "..."}` → „ф. <number>“ |
| `operation` | `{code, name_sales, name_purchases}`, `{name}` for both diaries, or the code alone — default 459 „Самоначислен ДДС“. The names are the diary texts (к.8, max 30 characters, they go to НАП): a short description such as „ДДС чл.82 - AI Anthropic“ (`operation-codes.md` §3) |
| `folder`, `doc_type` (default 9), `different_base`, `force` | `force: true` keeps a Bulgarian supplier, normally skipped |

## Where a value comes from

document field → the file's `settings` → the client profile → built-in default.
The report (`build.py`) names every document it could not write and why.
