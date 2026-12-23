---
name: sobstven-kapital
description: Builds a Bulgarian company's отчет за собствения капитал (ОСК) from Счетоводство Плюс exports (хронология and аналитична оборотна ведомост) as an Excel workbook with live formulas — the form in thousands and to the cent, every movement of the capital, reserve and result accounts with its row as a drop-down, the result from the ОПР, the checks against the баланс. Use it only when the accountant asks for it by name, with things like „направи ОСК“, „отчет за собствения капитал“, „движение на капитала“ or „statement of changes in equity“. The main report is the баланс with the ОПР and the ГФО — that is otcheti. The ОПП is parichni-potoci, the справка за ДА is dalgotraini-aktivi, the economic ratios are pokazateli.
---

# Отчет за собствения капитал (ОСК)

You build the client's ОСК from the program's exports: the workbook
„Собствен капитал … .xlsx“. `scripts/report.py` reads the exports, computes
every amount and writes the workbook. **Never write, round or correct a figure
by hand**. Your work is around the script: the exports, the client's choices,
the questions, and explaining the result.

**Talk to the user in Bulgarian**, in plain accounting language, briefly.

**Read `references/workflow.md` once per conversation.** It covers the
exports, the script, the client's file and recording feedback, and is common
to the plugin's skills. `references/equity.md` is the ОСК itself: the columns,
how a movement reaches a row, and the client's rules.

This is a separate report, built when the accountant asks for it. The main
report is the баланс with the ОПР (`otcheti`): do not offer the ОСК unasked.

## The workbook „Собствен капитал … .xlsx“

| sheet | what |
|---|---|
| ОСК | the form in thousands, as filed: the parts of the equity by columns, rows 1–13 |
| ОСК (EUR) | the same to the cent, every movement row a formula over „Движения“ |
| Движения | every movement of an equity account, with its entry; the yellow „Ред“ is a drop-down |
| Баланс, ОПР | the sources of row 1 (the end of the year before), row 6 (the result) and the check |
| Контроли, Списъци, Указания | the checks, the drop-down's list, the guide |

It needs the хронология of the period (the movements, and the ОПР for the
result) and the ведомост.

## Workflow

1. **What is wanted, and the exports**: `workflow.md` §1–2.
2. **Build**:
   ```
   python "<skill-dir>/scripts/report.py" "<ведомост>.XLS" "<хронология>.XLS" --clients "<work>/scheti-clients" --eik <ЕИК> --out "<work>/<папка>" --only equity
   ```
3. **Show**, in one message (`workflow.md` §3). The summary first gives the
   баланс's and the ОПР's checks, because the ОСК rests on them. Then come
   the ОСК's line (the equity at both dates, the result, the movements) and
   its checks. Give the accountant:
   - the ОСК's part;
   - what is not right;
   - the „?“ questions with the plugin's proposals: movements without a row,
     and where last year's result was moved to (ВО-10);
   - where the file is.
4. **The answers** go into the client's file as `equity_rules`
   (`equity.md` §6): written by you, or taken from the rows the accountant chose
   in „Движения“ (step 6). Build again. Record every correction and decision
   (`workflow.md` §6).
5. **Hand over**, in Bulgarian and briefly:
   - where the workbook is, and its sheets in one line;
   - the checks, and what is left for the accountant to confirm;
   - if they change something in the workbook: „Върнете ми я — избраното става
     правило на клиента.“ (`workflow.md` §8);
   - the workbook holds the client's books: send it only to whom may see them;
   - one line inviting feedback: „Ако нещо в отчета не е както трябва — кажете
     ми какво и защо; записвам го за разработчика.“
6. **The workbook comes back** (`workflow.md` §8): after the ГФО of the same
   date, with `--checked`.

## References

| file | read it for |
|---|---|
| `references/workflow.md` | the common part: exports, the script, the questions, the client's file and history, feedback, the rules, the report given back (§8) |
| `references/equity.md` | the ОСК: the columns, the rows, the movements, the thousands, the client's rules |
| `references/outputs.md` | the client's file (§4) and its history (§6) |
| `references/balance-sheet.md` | the баланс, whose section А the columns are |

`data/equity.csv` and `data/equity-map.csv` are the form and the typical rules;
the script reads them.
