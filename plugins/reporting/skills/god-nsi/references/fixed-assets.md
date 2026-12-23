# Справка за нетекущите (дълготрайните) активи (ДА)

The справка shows each line of the non-current assets: its value (отчетна
стойност) at the start, what was added and what went, its depreciation, and
its balance-sheet value at the end. It is part of the НСИ's annual report (the
ГОД), and the приложение of the ГФО discloses the same movements (СС 1, СС 16).
The plugin builds it from the balances and the хронология:
`report.py … --only fixed-assets`, the workbook „Дълготрайни активи … .xlsx“,
and the skill `dalgotraini-aktivi`.

## Contents
1. The form
2. The accounts of a line
3. The movements
4. Thousands and the checks
5. The workbook
6. The client's rules

## 1. The form

The rows are the lines of the баланс's section „Б. Нетекущи (дълготрайни)
активи“: the intangible assets, the tangible assets (land and buildings,
machines, facilities, advances and assets in progress), the long-term
financial assets and the deferred taxes, with their group totals.

The columns:

| column | what |
|---|---|
| 1 | the value at the start of the period |
| 2 | added |
| 3 | gone |
| 4 | at the end (1 + 2 − 3) |
| 5, 6 | revaluation: increase, decrease |
| 7 | revalued (4 + 5 − 6) |
| 8 | depreciation at the start |
| 9 | charged |
| 10 | written off |
| 11 | at the end (8 + 9 − 10) |
| 12, 13 | revaluation of the depreciation |
| 14 | revalued depreciation (11 + 12 − 13) |
| 15 | the balance-sheet value at the end (7 − 14) |

## 2. The accounts of a line

A line holds the accounts its balance rules put there at either date, the
client's rules first. It also holds the accounts that moved in the period with
no balance at either end, but whose rule would put them there. An account of
group 24 is the line's depreciation (and impairment); every other account is
its value.

Columns 1 and 8 come from the баланс at the end of the year before.

## 3. The movements

From the хронология, each side of a correspondence of a line's account goes to
a column by its kind, its side and the counter-account
(`data/fixed-assets-map.csv`):
- a value account: a debit is added (2) and a credit is gone (3). Against 11
  it is a revaluation (5, 6). An impairment (a credit against 608) reduces the
  value and is listed for the accountant;
- a depreciation account (24): a credit is charged (9) and a debit is written
  off (10). Against 11 it is a revaluation of the depreciation (12, 13).

A correspondence between two accounts of the same kind on the same line is
not a movement: an asset in progress put into use within one line, for
example.

An account that a line holds only by a partner, or by an amount split off
(an allocation), moves by the change of its balance. Without a хронология the
movements are the ведомост's turnovers: a debit is added, a credit is gone,
and revaluations are not told apart. The checks say so.

## 4. Thousands and the checks

In thousands, each line's value is rounded on its own. Its depreciation is the
value less the баланс's thousands, so that column 15 is the баланс's line. A
line without depreciation is simply the баланс's line. The movements are
rounded by the largest remainder so that each end is reached (ВО-01, ВО-11).
Each thousand is a formula, `ROUND(the cent sheet's cell/1000, 0)`, plus or
minus its correction.

The checks: column 15 equals the баланс at the end, row by row, both to the
cent and in thousands. If a row differs, an account changed its line between
the dates, or a movement has no rule.

## 5. The workbook

| sheet | what |
|---|---|
| ДА | the справка in thousands |
| ДА (EUR) | the same to the cent: the start and the end from „Сметки“, the movements as SUMIFS over „Движения“ |
| Сметки | each line's accounts: kind (value or depreciation), balance at both dates |
| Движения | every movement with its entry, accounts and column; the yellow „Колона“ is a drop-down (orange when changed) |
| Баланс | the баланс's lines: the check |
| Контроли, Списъци, Указания | the checks, the drop-down's list, the guide |

Changing a „Колона“ moves the amount and recalculates both forms.

## 6. The client's rules

In `reporting.json` (`outputs.md` §4):

```json
"asset_rules": [
  {"account": "205", "counter": "609", "side": "Кт", "column": "6", "note": "обезценка"}
]
```

- `account`, `counter`: account prefixes; `counter` empty for any;
- `side`: the asset account's side (Дт, Кт or ±);
- `column`: 2, 3, 5 or 6 for a value account, 9, 10, 12 or 13 for a
  depreciation one, or „—“ (not a movement).

A client's rule wins over the typical ones; the longest account wins, then the
longest counter-account. A column chosen in „Движения“ becomes such a rule when
the workbook is given back (`workflow.md` §8). It holds for every movement with
the same account, side and counter-account.
