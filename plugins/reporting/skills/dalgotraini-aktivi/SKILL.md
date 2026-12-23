---
name: dalgotraini-aktivi
description: Builds a Bulgarian company's справка за нетекущите (дълготрайните) активи from Счетоводство Плюс exports (аналитична оборотна ведомост and хронология) as an Excel workbook with live formulas — every line of the non-current assets with its value at the start, additions, disposals, depreciation and balance-sheet value, in thousands and to the cent, every movement with its column as a drop-down, the checks against the баланс. Use it only when the accountant asks for it by name, with things like „справка за ДА“, „справка за дълготрайните активи“, „движение на ДМА“ or „амортизации за ГОД“. The main report is the баланс with the ОПР and the ГФО — that is otcheti. The ОПП is parichni-potoci, the ОСК is sobstven-kapital, the economic ratios are pokazateli.
---

# Справка за нетекущите (дълготрайните) активи

You build the client's справка за ДА from the program's exports: the workbook
„Дълготрайни активи … .xlsx“. `scripts/report.py` reads the exports, computes
every amount and writes the workbook. **Never write, round or correct a figure
by hand**. Your work is around the script: the exports, the client's choices,
the questions, and explaining the result.

**Talk to the user in Bulgarian**, in plain accounting language, briefly.

**Read `references/workflow.md` once per conversation.** It covers the
exports, the script, the client's file and recording feedback, and is common
to the plugin's skills. `references/fixed-assets.md` is the справка itself:
the columns, a line's accounts, the movements, and the thousands.

This is a separate report, built when the accountant asks for it. The main
report is the баланс with the ОПР (`otcheti`): do not offer it unasked.

## The workbook „Дълготрайни активи … .xlsx“

| sheet | what |
|---|---|
| ДА | the справка in thousands: columns 1–15 for every line of section „Б. Нетекущи активи“ |
| ДА (EUR) | the same to the cent, every amount a formula over „Сметки“ and „Движения“ |
| Сметки | each line's accounts: value or depreciation (group 24), balances at both dates |
| Движения | every movement with its entry; the yellow „Колона“ is a drop-down |
| Баланс, Контроли, Списъци, Указания | the check's source, the checks, the drop-down's list, the guide |

It needs the ведомост. The хронология gives the movements; without it they are
the ведомост's turnovers, and the checks say so. The lines are the баланс's, so
the client's balance rules decide them.

## Workflow

1. **What is wanted, and the exports**: `workflow.md` §1–2.
2. **Build**:
   ```
   python "<skill-dir>/scripts/report.py" "<ведомост>.XLS" "<хронология>.XLS" --clients "<work>/scheti-clients" --eik <ЕИК> --out "<work>/<папка>" --only fixed-assets
   ```
3. **Show**, in one message (`workflow.md` §3). The summary first gives the
   баланс's checks, because the справка rests on them. Then come the
   справка's line (value, depreciation and balance-sheet value, the
   movements) and its checks. Give the accountant:
   - the справка's part;
   - what is not right;
   - the „?“ questions with the plugin's proposals: impairments, movements
     without a rule, and the thousands rule (ВО-11);
   - where the file is.
4. **The answers**: an account on another line is a balance rule
   (`outputs.md` §4), and the справка follows it. A movement in another column
   is one of the client's `asset_rules` (`fixed-assets.md` §6): written by you,
   or taken from the column the accountant chose in „Движения“ (step 6). Build
   again. Record every correction and decision (`workflow.md` §6).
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
| `references/fixed-assets.md` | the справка: the columns, the accounts, the movements, the thousands, the client's rules |
| `references/outputs.md` | the client's file (§4) and its history (§6) |
| `references/balance-sheet.md` | the баланс, whose section Б the lines are |

`data/fixed-assets-map.csv` holds the typical rules for the movements; the
script reads it.
