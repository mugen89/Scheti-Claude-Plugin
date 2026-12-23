# Отчет за собствения капитал (ОСК)

The ОСК shows how each part of the equity moved from the end of the year
before to the end of the period. Its form is СС 1, Приложение № 4. Medium and
large companies file it; a small company may (`annual-report.md` §4). The
plugin builds it from the хронология's movements of the equity accounts:
`report.py … --only equity`, the workbook „Собствен капитал … .xlsx“, and the
skill `sobstven-kapital`.

## Contents
1. The form
2. The columns: from the баланс
3. The rows: from the entries
4. Thousands and the checks
5. The workbook
6. The client's rules

## 1. The form

The columns are the parts of the equity, as the баланс's section „А.
Собствен капитал“ (`data/equity.csv`):
1. записан капитал;
2. премии от емисии;
3. резерв от последващи оценки;
4. законови резерви;
5. резерв, свързан с изкупени собствени акции;
6. резерви съгласно учредителен акт;
7. други резерви;
8. неразпределена печалба;
9. непокрита загуба;
10. текущ финансов резултат;
11. общо.

The rows:

| row | what |
|---|---|
| 1 | the balance at the end of the year before |
| 2, 3 | changes of the accounting policy, errors |
| 4 | the balance after them (1 + 2 + 3) |
| 5 | changes from the owners: increases, decreases |
| 6 | the result of the period |
| 7 | distribution of profit, of which dividends |
| 8 | covering a loss |
| 9 | revaluations of assets and liabilities: increases, decreases |
| 10 | other changes |
| 11 | the balance at the end (4 + 5 + 6 + 7 + 8 + 9 + 10) |
| 12 | translation of foreign operations |
| 13 | the equity at the end (11 ± 12) |

## 2. The columns: from the баланс

An account belongs to the column its balance rule puts it on: the client's
rules, then the typical ones. Row 1 is the баланс's comparative column. Rows
11 and 13 must be the баланс at the end, column by column.

## 3. The rows: from the entries

Every correspondence of the хронология that touches an equity account (class
1, groups 10–12) is a movement of its column. The movement's row comes from
the equity account, the counter-account and the side
(`data/equity-map.csv`, the client's `equity_rules` first). A credit adds and
a debit takes away. The typical rows include:
- a contribution to the capital (10 against 50 or 426) goes to row 5-а, and a
  decrease goes to 5-б;
- a profit distributed to reserves (11 against 12) goes to row 7, and a
  distribution for dividends (122 against 425) goes to 7-а;
- a loss covered from reserves or profit (121 credited) goes to row 8;
- a revaluation (112, 113) goes to rows 9-а and 9-б;
- **last year's result moved into the accumulated result** (123 against 122 or
  121) goes to row 10. Some accountants show a profit's transfer in row 7
  instead (ВО-10).

The closing of the income and expense accounts into 123 (and the income tax
on it) is not a movement. The result is row 6, taken from the ОПР, in the
column of the current result.

A movement without a rule goes to row 10 and is listed for the accountant. So
does an entry with several accounts on both sides whose row depends on the
counter-account.

## 4. Thousands and the checks

In thousands, each column runs from the баланс's thousands at the start to
the баланс's thousands at the end. Row 6 is fixed at the ОПР's result in
thousands, and the movements are rounded by the largest remainder (ВО-01).
Each thousand is a formula, `ROUND(the cent sheet's cell/1000, 0)`, plus or
minus its correction.

The checks: row 13 equals the баланс at the end, in every column, both to the
cent and in thousands. If a column differs, an account has changed its column
between the two dates, or a movement is missing from the хронология.

## 5. The workbook

| sheet | what |
|---|---|
| ОСК | the form in thousands, as filed |
| ОСК (EUR) | the same to the cent: every movement row a SUMIFS over „Движения“; rows 4, 5, 9, 11, 13 are sums |
| Движения | every movement: entry, document, accounts, column, the signed amount; the yellow „Ред“ is a drop-down (orange when changed) |
| Баланс, ОПР | the sources of rows 1 and 6 and the check |
| Контроли, Списъци, Указания | the checks, the drop-down's list, the guide |

Changing a „Ред“ moves the amount and recalculates both forms. Tell Claude
when the change should become the client's rule.

## 6. The client's rules

In `reporting.json` (`outputs.md` §4):

```json
"equity_rules": [
  {"account": "122", "counter": "123", "side": "Кт", "row": "7", "note": "печалбата — в разпределение"},
  {"account": "11", "counter": "", "side": "±", "row": "10"}
]
```

- `account`, `counter`: account prefixes; `counter` empty for any;
- `side`: the equity account's side (Дт, Кт or ±);
- `row`: one of 2, 3, 5-а, 5-б, 7, 7-а, 8, 9-а, 9-б, 10, 12, or „—“ (not a
  movement).

A row chosen in „Движения“ becomes such a rule when the workbook is given back
(`workflow.md` §8). It holds for every movement with the same account, side and
counter-account.
