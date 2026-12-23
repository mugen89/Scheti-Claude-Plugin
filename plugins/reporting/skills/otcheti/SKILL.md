---
name: otcheti
description: Builds a Bulgarian company's счетоводен баланс and отчет за приходите и разходите (ОПР), the core of the годишен финансов отчет (ГФО), as Excel forms from Счетоводство Плюс exports (аналитична оборотна ведомост, хронология, главна книга) — in thousands as filed and to the cent, with the comparatives, what every line is made of, and the checks. Use it whenever a Bulgarian accountant wants a баланс, an ОПР, a ГФО or a report during the year for a client, says things like „направи баланс и ОПР“, „ГФО за 2026“, „отчети към 30.09“, „закръгли до хиляди“, or attaches a ведомост and a хронология — even if they never name the program — and when they give the „Отчети“ workbook back („прегледах отчета“, „връщам книгата“). For the workbook where the accountant confirms which account goes on which line use sapostavyane; for the report that opens every line down to the documents use razgavaem-otchet.
---

# Баланс и ОПР — формите

You build the client's баланс and ОПР as they are filed, from the program's
exports: the workbook „Отчети … .xlsx“. `scripts/report.py` reads the exports,
computes every amount and writes the workbook. **Never write, round or correct a
figure by hand**: your work is around the script — the exports, the client's
choices, the questions, and explaining the result.

**Talk to the user in Bulgarian**, in plain accounting language, briefly.

**Read `references/workflow.md` once per conversation**: what to ask, the
exports, running the script, the questions, the client's file, the report given
back and the rules. It is common to the plugin's skills.

## The workbook „Отчети … .xlsx“

| sheet | what |
|---|---|
| Баланс, ОПР | the forms in thousands, as filed, with the comparative column (the end of the year before; last year's ОПР from the client's file) |
| Баланс (EUR), ОПР (EUR) | the same to the cent |
| Изчисления | every line: the accounts and partners it is made of, the exact sum, the thousands, the rounding correction |
| Контроли | the checks, and what is left for the accountant to confirm |
| Данни | the firm, the period, the files, the figures for the category |

The totals are formulas over the lines. The ОПР needs the хронология (or the
главна книга); with the ведомост alone there is only the баланс.

## Workflow

1. **What is wanted, and the exports**: `workflow.md` §1–2.
2. **Build**:
   ```
   python "<skill-dir>/scripts/report.py" "<ведомост>.XLS" "<хронология>.XLS" ["<главна книга>.XLS"] --clients "<work>/scheti-clients" --eik <ЕИК> --out "<work>/<папка>" --only forms
   ```
   The ЕИК is the client's (`workflow.md` §1); a client without its own rules
   yet gets the typical ones. Every run is recorded in the client's history.
3. **Show**, in one message (`workflow.md` §3): the summary, what is not right,
   the „?“ questions with the plugin's proposals, where the file is.
4. **The answers** go into the client's file (`workflow.md` §5); build again.
   When there are many lines to place, propose `sapostavyane`: the accountant
   chooses them in Excel and the plugin reads the choices back.
   **When the accountant says something is wrong**, or answers a question:
   ask, fix, and record it (`workflow.md` §6) — „Записах го като R-0007“.
5. **Hand over**, in Bulgarian and briefly:
   - where the workbook is, and its sheets in one line;
   - the lines the rounding corrected, if any (they are in „Изчисления“);
   - what is left for the accountant to confirm, and what was decided this time;
   - what happens next: „Прегледайте книгата в Excel. Ако закръгляте друго или
     знаете число, което го няма в експортите („над 1 година“, миналогодишния
     ОПР) — напишете го направо във формите. После ми я върнете: сверявам я с
     книгите и я записвам като прегледана.“;
   - the workbook holds the client's books: send it only to whom may see them;
   - then one line offering the other two: „Ако искате да проверите
     съпоставянето сметка → статия или да видите как се образува всеки ред до
     документите — кажете.“;
   - and one inviting feedback: „Ако нещо в отчета не е както трябва — кажете
     ми какво и защо; записвам го за разработчика.“
6. **The workbook comes back** (`workflow.md` §8): compare it with
   `--checked`, tell what the script found, settle it with the accountant, until
   it says „ЗАПИСАНО“. The separate reports of the same date (ОСК, ОПП, the
   справка за ДА) are taken after it.
7. **At 31.12., once it is recorded**, offer the next part of the ГФО in one line:
   „ГФО е прегледан. Да направя ли и приложението към него?“ That is
   `prilozhenie`. Do not offer the other reports.

## References

| file | read it for |
|---|---|
| `references/workflow.md` | the common part: exports, the script, the questions, the client's file and history, recording feedback and decisions, the rules, the report given back (§8) |
| `references/outputs.md` | the three outputs, the client's file, reading the workbooks back, the checked reports |
| `references/balance-sheet.md` | the баланс: the forms, the codes, from the ведомост to the lines |
| `references/income-statement.md` | the ОПР: the forms, the lines and their sources, the result |
| `references/account-mapping.md` | how an account reaches a line; the typical rules and the client's |
| `references/annual-report.md` | the ГФО: its parts, the category, the currency, the deadlines, the checklist |
| `references/controls.md` | the checks К (баланс) and О (ОПР) |

`data/*.csv` are the forms' lines and the typical rules; the script reads them.
