---
name: valuta
description: Converts amounts between currencies by the official БНБ exchange rates (from 2026 the ECB reference rates БНБ publishes; before 2026 БНБ's leva rates; the lev at the fixed 1.95583) — one amount, or a whole Excel, CSV or TXT table of invoices with dates, currencies and amounts, returned as an Excel workbook with the rate, the table date and the converted amount beside every row. On a weekend or holiday the last published rate applies. Use it whenever an accountant asks to recalculate amounts into euro or from euro into another currency, says things like „превалутирай“, „преизчисли в евро“, „по курса на БНБ“, „какъв е курсът на долара към дата“, „сметни сумите в лева“, or sends a list of foreign-currency invoices to convert — even without naming the plugin. For importing foreign-currency documents into Счетоводство Плюс use razhodi, prihodi or protokoli.
---

# Превалутиране по курса на БНБ

The accountant needs amounts in another currency — usually foreign invoices
in euro, sometimes euro into a currency, or leva for documents of 2025. You
take БНБ's rate in force on each document's date and convert. A table comes
back as the client's own table, with the conversion beside every row.

**Talk to the user in Bulgarian**, briefly (`references/interaction.md`).

## Scripts

In `scripts/` next to this file (`<skill-dir>` — this skill's base directory,
shown when the skill loads). Python 3.8+, internet access to kik-info.com (БНБ's
tables) and data-api.ecb.europa.eu (the ECB, the check).

| script | does |
|--------|------|
| `lookup.py rate USD 07.12.2026 [05.12.2026 …]` | БНБ's rate in force on each day, which table it is, and whether the ECB confirms it |
| `lookup.py rate USD 07.12.2026:1250.00 [--from-eur]` | one amount into euro (or, with `--from-eur`, euro into the currency) |
| `lookup.py convert USD:1250.00:07.12.2026 … [--to GBP]` | amounts from any currency into any other |
| `lookup.py convert --table <file> --amount-col F --date-col C --currency-col E [--to EUR] [--sheet S] [--first-row N] [--last-row N] --excel <out>.xlsx` | a whole table |
| `inspect_input.py <file>` | the table's sheets, rows and columns — to find the amount, date and currency |

Add `--cache "<work>/scheti-clients/_rates"` to `rate` and `convert`. The
tables read from kik-info.com are then kept, and the next run asks less.

When the sites cannot be reached (in Claude's environment until the
organization allows them), ask the accountant for a table of the rates — a date
and a rate per row, how many units of the currency for one euro, from БНБ's or
the ECB's site — and add `--rates "<file>"`: it is checked and used instead
(`references/online-checks.md` §6).

## Workflow

1. **What to convert.** Single amounts from the message, or a table. For a
   table, run `inspect_input.py` and find:
   - the amount column;
   - the date column (the document date, unless the accountant says another);
   - the currency column — or one currency for all, with `--currency USD`;
   - the first and last data row — stop before the totals.
2. **Into what.** Euro by default (`--to EUR`). Another currency: `--to USD`.
   Leva for 2025 documents: `--to BGN` uses БНБ's own leva rate of the day.
   Ask only if the request leaves it open: „В евро ли?“.
3. **Convert.**
   ```
   python <skill-dir>/scripts/lookup.py convert --table "<file>" --amount-col F --date-col C --currency-col E --excel "<work>/<name>_v_evro.xlsx" --cache "<work>/scheti-clients/_rates"
   ```
   Rows without an amount are skipped. A row with a problem (no date, no
   currency, a code БНБ does not publish) is listed and marked red in the
   workbook.
4. **Hand over**, short:
   - where the workbook is;
   - how many rows were converted, and the totals per currency (the script
     prints them);
   - the rows with problems — a rate refused because it is not the ECB's is
     one: give both numbers from the script's message;
   - the rule used, in one line: „по курса на БНБ, в сила на датата на
     документа; в почивен ден — последният публикуван; сверен с ЕЦБ“. If the
     script says a rate was not checked with the ECB, say so.
   For a few single amounts, give a small table: сума, валута, дата, курс,
   таблица от, сума в евро.

## The rules (`references/online-checks.md` §6)

- A document takes БНБ's table in force on its date. On a weekend, a holiday,
  or today before about 17:00, that is the last table published before it.
  This is the office's rule, decided 2026-12-11. On a Bulgarian holiday the
  script's note also gives the ECB's own rate of the day — information, not
  the rate used.
- The tables come from kik-info.com, and every rate is checked against the
  ECB's. `--source ecb` takes the ECB's rates instead — only when the
  accountant asks for them.
- Into euro: the amount ÷ the rate (units of the currency for one euro), to
  the cent. Between two currencies: through the euro, rounded once.
- Before 2026 БНБ's tables are in leva. Into BGN, БНБ's leva rate applies.
  Into euro, through the fixed 1.95583.
- Which date applies when the document date and the tax event differ is
  still open (`references/open-questions.md`, item 13). Use the date the
  accountant names, and say which one you used.

## Good to know

- Only the dates are sent, to kik-info.com and the ECB — no amounts, no names.
- No connection: say so. Give the links for the day — kik-info.com's page and
  БНБ's (`references/online-checks.md` §6) — and ask for a table of the rates
  (`--rates`), instead of a rate from memory.
- Converting is not importing. For a file to import into Счетоводство Плюс
  use razhodi (foreign purchases), prihodi or protokoli: they take the rate
  the same way.
- If the accountant says a rate or a result is wrong, ask why, correct it and
  record it (`references/interaction.md` §7).

## References

| when | read |
|------|------|
| the rate rules, БНБ's tables, the ECB check, holidays, no connection | `references/online-checks.md` |
| a currency partner's accounts | `references/general-truths.md` §2 |
| how to ask and hand over | `references/interaction.md` |
