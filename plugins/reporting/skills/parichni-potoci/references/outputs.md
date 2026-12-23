# The outputs, the client's file and its history

`scripts/report.py` writes three main files for a client and a date, from the
same model, four separate reports when they are asked for (§7) and two yearly
ones from a checked ГФО (§9). Every figure comes from the books and the client's
file; nothing is typed. The files hold the client's books: they stay in the
accountant's folder.

## Contents
1. „Отчети … .xlsx“ — the forms
2. „Съпоставяне … .xlsx“ — the workbook the accountant confirms
3. „Разгъваем отчет … .html“ — the report that opens down to the documents
4. The client's file (reporting.json)
5. Reading the workbook back
6. The client's history and the feedback
7. The separate reports
8. The checked reports (reporting-checked.json)
9. The yearly reports (annual.json)

## 1. „Отчети … .xlsx“ — the forms

- **Баланс** and **ОПР** in thousands, as they are filed, with the comparative
  column (the end of the year before; last year's ОПР from the client's file).
- The same to the cent.
- **„Изчисления“**: every line — the accounts and partners it is made of, the
  exact sum, the thousands, the rounding correction. The thousands are rounded
  by the largest remainder, so that the lines add up to the totals (ВО-01).
  When the accountant rounded otherwise in a workbook given back (§8), the
  thousands are theirs.
- **„Контроли“**: the outcome of the checks (`controls.md`).
- **„Данни“**: the firm, the period, the files, and the figures for the category
  (the asset sum, the net revenue; the staff count is not in the books).

The forms' totals are formulas over their lines.

## 2. „Съпоставяне … .xlsx“ — the workbook the accountant confirms

Every link of the chain is a formula, so the accountant can follow a figure and
change where it goes.

| sheet | what it holds |
|---|---|
| Указания | how to use it |
| Баланс, ОПР | every line a SUMIF over the „Ред“ column of the mapping sheets; totals and results as formulas |
| Съпоставяне баланс | a row per account (or partner, or an amount split off) with its balance at both dates (SUMIFS over the ведомост) and its line: the yellow „Ред“ cells are drop-downs; „Ред по правилата“ is the plugin's line |
| Съпоставяне ОПР | a row per account, side and counter-account with its amount (SUMIFS over „Кореспонденции“), its line (drop-down) and „Посока“ — the side that adds to the line |
| Контроли | А = П at both dates, the ведомост's totals, the ведомост = opening + хронология, balances and ОПР movements without a line, the ОПР result = the current result in the баланс — as formulas, then the checks of the build |
| Оборотна ведомост | every account and analytic as the ведомост gives it, and beside it the same rebuilt from the хронология (SUMIFS); „Разлика“ must be 0 |
| Хронология | the period's entries, a row per line |
| Кореспонденции | the pairs of accounts the ОПР is made of, each with its entry |
| Редове | the lines of both forms: the drop-downs' lists |

A changed „Ред“ cell turns orange. A row of „Съпоставяне ОПР“ that holds lines
of entries with several accounts on both sides (payroll, for example) says so
in its note: such a line stays in the ОПР only while its counter-accounts all
go to one line.

## 3. „Разгъваем отчет … .html“ — the report that opens down to the documents

One file that opens in any browser, offline; the books are inside it.

- **Баланс / ОПР**: the forms, in thousands or to the cent. A line opens to:
  - баланс: the accounts, partners and amounts on it, each with its balance and
    rule → an account: opening balance + each month's turnover from the
    хронология = its closing balance, checked month by month against the
    ведомост; its analytics; its entries → an entry with all its lines and the
    other статии of its document;
  - ОПР: the accounts and counter-accounts it is made of → the entries →
    the document; its months as a chart and a table.
- **Оборотна ведомост**: every account, with a mark whether the хронология
  rebuilds it.
- **Документи**: search by number, partner, account, amount (1234,56).
- **Контроли**: the checks, and the page's own: every line is the sum of what
  it opens to.

The address bar keeps the path (the browser's Back works), so a line's page
can be bookmarked or sent to a colleague who has the same file.

## 4. The client's file (reporting.json)

What only the accountant knows, kept in the client's folder
(`scheti-clients/<ЕИК>/reporting.json`). Every key is optional. The script
finds it by `--clients <scheti-clients> --eik <ЕИК>`; `--client <file>` names
it directly. A client without the file gets the typical rules; the file is
made on the first `--save`.

```json
{
  "firm": "Примерна Търговия ООД",
  "eik": "000000000",
  "compiler": "",
  "manager": "",
  "difference_line": "П-А-IV-4",
  "balance_rules": [
    {"account": "411", "side": "Кт", "analytic": "Клиент У", "target": "П-В-3", "note": "аванс"}
  ],
  "income_rules": [
    {"account": "702", "counter": "411", "direction": "Кт", "target": "П-1-а", "note": "клиентът води продукцията си на 702"}
  ],
  "dates": {
    "2026-12-31": {
      "allocations": [{"account": "159", "target": "П-В-8", "amount": "12000.00"}],
      "over1": {"П-В-2": "8000.00"},
      "currency": "EUR"
    },
    "2025-12-31": {
      "opr": {"П-1-б": "150000.00", "Р-2-а": "40000.00"},
      "opr_currency": "BGN",
      "opr_note": "от ГФО 2025"
    }
  }
}
```

- `balance_rules`: as the typical ones (`account-mapping.md`): `side` Дт, Кт
  or ± (both), `analytic` for one partner, `target` a line code or „—“ (left
  out). A client's rule wins over a typical one.
- `income_rules`: `counter` empty for any counter-account; `direction` the
  side that adds to the line; `target` a line code, „П-2|Р-1“ (the change of
  stocks) or „—“.
- `difference_line`: the line for the ведомост's own difference (ВО-06), if
  the accountant wants it placed.
- `compiler`, `manager`: the names under the forms (Съставител, Ръководител).
- `dates.<date>`: amounts no export holds, for that balance date —
  `allocations` (a part of an account on another line), `over1` (the part of a
  liability due after one year), and for the end of the year before, `opr`:
  last year's ОПР. `currency` is the one of `allocations` and `over1`,
  `opr_currency` the ОПР's. Amounts in leva (BGN) are converted line by line in
  a report in euro, and stay as they are in a report in leva.
- For the separate reports (§7):
  - `cash_flow_rules` and `dates.<date>.cash_flow_parts` place payments and
    receipts on the ОПП's lines, `cash_flow_asset_vat` says where the VAT of
    the assets' invoices stands, and `dates.<end of last year>.cash_flow`
    (with `cash_flow_currency`) is last year's ОПП (`cash-flow.md` §8);
  - `equity_rules` place the movements of the equity accounts on the ОСК's
    rows (`equity.md` §6);
  - `asset_rules` place the movements of the non-current assets in the columns
    of the справка за ДА (`fixed-assets.md` §6).

  The ratios follow the balance rules and last year's ОПР.

## 5. Reading the workbook back

```
python report.py <files> --clients <scheti-clients> --eik <ЕИК> --read-back "<Съпоставяне>.xlsx" [--save]
```

- Without `--save` it only lists the changes: each changed line against the
  plugin's, the conflicts (two lines for one balance at the two dates, the two
  sides of an ОПР pair apart), and the entries a change takes out of the ОПР.
- With `--save` the changes become the client's rules (the file is created on
  the first save). A balance rule holds for both dates.
- Then build again: the new workbook has nothing left to change.

## 6. The client's history and the feedback

`report.py` records every run for a client it knows (`--clients` with
`--eik`, or a `--client` file in its client's folder) in
`scheti-clients/<ЕИК>/reporting-history.jsonl`, one line per run:

| event | what it keeps |
|---|---|
| отчет | the date, the exports' names, the outputs, the totals (актив, пасив, приходи, разходи, резултат), the checks (✓, ✗, ?) with the texts of ✗ and ?, how many rules the client has; for a separate report also its summary line and its own checks |
| съпоставяне | a workbook read back: the changes and the „!“ lines |
| правила | the same, saved as the client's rules |
| прегледан | a report given back and recorded as checked: which, the workbook's name, the thousands moved, what was saved as the client's; for the ГОД and the приложение the accounts chosen and the codes answered, never the answers |
| върнат | a report given back and not recorded: what stopped it, without the amounts the accountant typed |
| отговори | the answers of a conversation for the приложение, when they were saved or something was not taken: the codes answered, how many wait, what contradicts — never the answers, names or amounts |
| не е прочетено | the exports' names and the input error |
| срив | the exports' names, the error and where it happened in the scripts |

The history keeps none of the entries: of the books only the totals and the
checks' texts, of the folders only the output folder, which an export leaves
out. The accountants' feedback and decisions are
`scheti-clients/_feedback/reporting-feedback.jsonl` (R-0001 …), apart from the
import plugin's. `report_log.py` lists both and exports them for the developer
(the skill `obratna-vrazka-otcheti`).

## 7. The separate reports

Each is a workbook with live formulas, built only when `--only` names it:

| `--only` | file | what | reference |
|---|---|---|---|
| `cashflow` | „Парични потоци … .xlsx“ | the ОПП by the direct method | `cash-flow.md` |
| `equity` | „Собствен капитал … .xlsx“ | the ОСК | `equity.md` |
| `fixed-assets` | „Дълготрайни активи … .xlsx“ | the справка за дълготрайните активи | `fixed-assets.md` |
| `ratios` | „Показатели … .xlsx“ | the economic ratios | `ratios.md` |

They share a pattern:
- the form in thousands, as filed: every thousand is
  `ROUND(the cent sheet's cell/1000, 0)`, with its largest-remainder
  correction written into the formula;
- the same form to the cent: SUMIFS over a sheet of movements whose yellow
  cells are drop-downs, so a changed line or row recalculates both forms.
  Orange marks a change from the plugin's choice;
- the баланс's and the ОПР's lines as a source sheet;
- „Контроли“: formulas that must show ✓, then the remarks of the build;
- „Указания“: how to read and change it.

A change made in a workbook stays there until the workbook is given back
(`workflow.md` §8): then the chosen line becomes the client's rule. The ratios
are not given back; they follow the forms.

## 8. The checked reports (reporting-checked.json)

`scheti-clients/<ЕИК>/reporting-checked.json` holds, by the report's date, each
report the accountant went through and gave back (`workflow.md` §8): when, by
whom, the workbook's name, the exports with their fingerprints, the currency,
and the figures — every amount the forms are made of, to the cent and in
thousands. The script writes it; never edit it.

- A report built later takes the thousands from it while the amounts are the
  same, so it shows the accountant's rounding.
- When an amount is another by now, the record no longer holds: „Контроли“ says
  which, and what is built on the checked report is refused until the new one
  is given back.
- When the ГФО is given back with other figures, the separate reports checked
  on the old ones are given back again too.

## 9. The yearly reports (annual.json)

| `--only` | file | what | reference |
|---|---|---|---|
| `notes` | „Приложение … .docx“ | the приложение към ГФО, a Word document | `notes.md` |
| `god` | „ГОД … .xlsx“ | справки 4–8 of the ГОД към НСИ | `god-nsi.md` |

- Built only at 31.12. and only from a checked ГФО whose figures still hold (§8).
- `scheti-clients/<ЕИК>/annual.json` keeps what the accountant answered: which
  account goes to which finer row, for every year, the texts, and the answers of
  each year (`notes.md` §11, `god-nsi.md` §7). They come from the file given back
  (`--checked` with `--save`), or from the conversation: for the приложение with
  `--answers`, for the ГОД written by you from the accountant's words.
- The history keeps the codes that were asked about and answered, never the
  answers or the amounts.
