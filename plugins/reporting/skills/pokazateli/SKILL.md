---
name: pokazateli
description: Computes a Bulgarian company's икономически показатели (финансови коефициенти) from the баланс and the ОПР built out of Счетоводство Плюс exports (аналитична оборотна ведомост and хронология) as an Excel workbook with live formulas — rentability, efficiency, liquidity, financial autonomy and inventory turnover for the period and the year before, every input traced to the forms, in thousands or to the cent by a switch. Use it only when the accountant asks for it by name, with things like „икономически показатели“, „финансови коефициенти“, „коефициенти на ликвидност“, „рентабилност“ or „financial ratios“. The main report is the баланс with the ОПР and the ГФО — that is otcheti. The ОПП is parichni-potoci, the ОСК is sobstven-kapital, the справка за ДА is dalgotraini-aktivi.
---

# Икономически показатели

You compute the client's ratios from the баланс and the ОПР that the plugin
builds from the program's exports: the workbook „Показатели … .xlsx“.
`scripts/report.py` reads the exports, computes every amount and writes the
workbook. **Never compute, round or correct a figure by hand**. Your work is
around the script: the exports, the client's choices, and explaining the
result.

**Talk to the user in Bulgarian**, in plain accounting language, briefly.

**Read `references/workflow.md` once per conversation.** It covers the
exports, the script, the client's file and recording feedback, and is common
to the plugin's skills. `references/ratios.md` covers the ratios and their
inputs.

This is a separate report, built when the accountant asks for it. The main
report is the баланс with the ОПР (`otcheti`): do not offer it unasked.

## The workbook „Показатели … .xlsx“

| sheet | what |
|---|---|
| Показатели | every ratio for the period and the year before, its formula, the change |
| Изходни данни | the inputs as formulas over „Баланс“ and „ОПР“; a switch (in thousands or to the cent) and the days of the period, both yellow |
| Баланс, ОПР | the forms' lines at both dates |
| Контроли, Указания | the checks, the guide |

It needs the хронология (for the ОПР) and the ведомост. For the year before,
it needs last year's ОПР in the client's file, which is the same as for the
ОПР's comparative column.

## Workflow

1. **What is wanted, and the exports**: `workflow.md` §1–2.
2. **Build**:
   ```
   python "<skill-dir>/scripts/report.py" "<ведомост>.XLS" "<хронология>.XLS" --clients "<work>/scheti-clients" --eik <ЕИК> --out "<work>/<папка>" --only ratios
   ```
3. **Show**, in one message (`workflow.md` §3). The summary first gives the
   баланс's and the ОПР's checks, because the ratios are only as right as the
   forms. Then come the main ratios and the checks. Give the accountant:
   - the ratios' line;
   - what is not right in the forms;
   - the definitions to confirm (ВО-09);
   - where the file is.

   Explain a ratio in words when asked. Do not judge the company: the
   accountant draws the conclusions.
4. **The answers**: a missing year before is last year's ОПР for the client's
   file (`outputs.md` §4). A different definition is a decision to record
   (`workflow.md` §6), and the accountant can change the inputs' formulas in
   the workbook meanwhile.
5. **Hand over**, in Bulgarian and briefly:
   - where the workbook is, and its sheets in one line;
   - the switch (in thousands or to the cent) and the days of the period;
   - the workbook holds the client's figures: send it only to whom may see
     them;
   - one line inviting feedback: „Ако нещо в отчета не е както трябва — кажете
     ми какво и защо; записвам го за разработчика.“

## References

| file | read it for |
|---|---|
| `references/workflow.md` | the common part: exports, the script, the questions, the client's file and history, feedback, the rules |
| `references/ratios.md` | the ratios, the inputs, the year before, the workbook |
| `references/outputs.md` | the client's file (§4) and its history (§6) |
| `references/income-statement.md` | the ОПР the ratios use |

`data/ratios.csv` holds the inputs and the ratios; the script reads it.
