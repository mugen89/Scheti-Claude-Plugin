---
name: parichni-potoci
description: Builds a Bulgarian company's отчет за паричните потоци (ОПП) by the direct method from Счетоводство Плюс exports (хронология and аналитична оборотна ведомост) as an Excel workbook with live formulas — the form in thousands and to the cent, every receipt and payment with its line as a drop-down, the overdraft, the year before, the checks against the баланс. Use it only when the accountant asks for it by name, with things like „направи ОПП“, „отчет за паричните потоци“, „паричните потоци по прекия метод“ or „cash flow“. The main report is the баланс with the ОПР and the ГФО — that is otcheti. The ОСК is sobstven-kapital, the справка за ДА is dalgotraini-aktivi, the economic ratios are pokazateli.
---

# Отчет за паричните потоци (ОПП)

You build the client's ОПП by the direct method from the program's exports:
the workbook „Парични потоци … .xlsx“. `scripts/report.py` reads the exports,
computes every amount and writes the workbook. **Never write, round or correct
a figure by hand**. Your work is around the script: the exports, the client's
choices, the questions, and explaining the result.

**Talk to the user in Bulgarian**, in plain accounting language, briefly.

**Read `references/workflow.md` once per conversation.** It covers the
exports, the script, the client's file and recording feedback, and is common
to the plugin's skills. `references/cash-flow.md` is the ОПП itself: how a
payment reaches a line, the investing split, the overdraft, and the client's
rules.

This is a separate report, built when the accountant asks for it. The main
report is the баланс with the ОПР (`otcheti`): do not offer the ОПП unasked.

## The workbook „Парични потоци … .xlsx“

| sheet | what |
|---|---|
| ОПП | the form in thousands, as filed: receipts, payments and the net flow of the period and of the year before |
| ОПП (EUR) | the same to the cent, every amount a formula over „Движения“ |
| Движения | the flows added up by counter-account, partner and direction; the yellow „Ред“ is a drop-down |
| Плащания | every flow with its entry and document; the transfers between cash accounts |
| Парични сметки | the cash accounts' balances and turnovers; the overdraft |
| Баланс, Контроли, Списъци, Указания | the source of Д and Е, the checks, the drop-down's list, the guide |

It needs the хронология of the period and the ведомост. The cash accounts and
the non-current assets are the баланс's, so the client's balance rules decide
them.

## Workflow

1. **What is wanted, and the exports**: `workflow.md` §1–2.
2. **Build**:
   ```
   python "<skill-dir>/scripts/report.py" "<ведомост>.XLS" "<хронология>.XLS" --clients "<work>/scheti-clients" --eik <ЕИК> --out "<work>/<папка>" --only cashflow
   ```
3. **Show**, in one message (`workflow.md` §3). The summary first gives the
   баланс's and the ОПР's checks, because the ОПП rests on them. Then come
   the ОПП's lines (the net flow of each section, the cash at both dates) and
   its checks. Give the accountant:
   - the ОПП's part;
   - what is not right;
   - the „?“ questions with the plugin's proposals. These are what СС 7 leaves
     to the firm (the interest, the dividends, the VAT of the assets:
     `cash-flow.md` §3, once per client), the supplier payments split by their
     invoices, the lines marked to check, and the overdraft. Ask about the баланс's own questions only when they change the
     ОПП, such as which accounts are cash;
   - where the file is.
4. **The answers** go into the client's file (`cash-flow.md` §8):
   - a line for an account or a partner goes in `cash_flow_rules`, also when the
     accountant confirms the typical one; the VAT of the assets in
     `cash_flow_asset_vat`;
   - an amount the books cannot show goes in `dates.<date>.cash_flow_parts`.
     Examples are a supplier's payment for an asset invoiced last year, or an
     advance;
   - last year's ОПП from last year's ГФО goes in
     `dates.<end of last year>.cash_flow`. Ask for it once per client.

   Then build again. The accountant may also change „Ред“ in „Движения“ and type
   last year in the yellow columns: with the workbook given back (step 6) both go
   into the client's file. Record every correction and decision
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
| `references/cash-flow.md` | the ОПП: the form, the cash, the lines, the investing split, the overdraft, the thousands, the client's rules |
| `references/outputs.md` | the client's file (§4) and its history (§6) |
| `references/balance-sheet.md` | the баланс, whose cash and non-current assets the ОПП uses |

`data/cash-flow.csv` and `data/cash-flow-map.csv` are the form's lines and the
typical rules; the script reads them.
