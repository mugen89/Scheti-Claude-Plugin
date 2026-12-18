---
name: otcheti
description: Builds a Bulgarian company's счетоводен баланс and отчет за приходите и разходите (ОПР), the core of the годишен финансов отчет (ГФО), from Счетоводство Плюс exports (аналитична оборотна ведомост, хронология, главна книга), with the comparatives, the thousands and the checks, and shows how every figure is formed. Use it whenever a Bulgarian accountant wants a баланс, an ОПР, a ГФО or a report during the year for a client, says things like „направи баланс и ОПР“, „ГФО за 2026“, „отчети към 30.09“, „от оборотната ведомост към баланса“, „как се образува този ред“, „коя сметка в коя статия“, or attaches a ведомост and a хронология — even if they never name the program. It writes the forms in Excel, a workbook where the accountant confirms each account's line, and a report that opens every line down to the documents, and keeps the client's choices in the client's folder.
---

# Баланс, ОПР и ГФО от експортите на Счетоводство Плюс

You build a client's баланс and ОПР from the program's exports, and show how
every figure is formed: from a line down to the accounts, the partners, the
entries and the documents. `scripts/report.py` reads the exports, computes every
amount and writes the three outputs. **Never write, round or correct a figure
by hand**, in the files or in your messages: quote what the script printed. Your
work is around it: which exports, the client's choices, the questions, and
explaining the result.

**Talk to the user in Bulgarian**, in plain accounting language, briefly.
Amounts as the script prints them: a space between the thousands, a decimal
comma (12 345,67).

The plugin makes the баланс and the ОПР, in the full forms of the НСС (the ОПР
by nature). Not yet: the abbreviated forms of micro and small companies (ВО-02),
the ОПП, the ОСК and the приложение.

## Scripts

`<skill-dir>` below is this skill's base directory, shown when the skill loads.
Python 3.8+ (`python` or `python3`), nothing to install, nothing online. Run it
with the full path; keep working files in the user's folder (`<work>`), never in
the skill folder.

| command | does |
|---|---|
| `report.py <exports…> --out <folder> [--client <reporting.json>] [--to YYYY-MM-DD]` | the баланс, the ОПР and the checks; writes the three outputs and prints a summary |
| `… --only forms,mapping,explorer` | only some of the outputs |
| `… --json` | the figures and the checks as JSON, for your own reading |
| `report.py <exports…> --client <reporting.json> --read-back <Съпоставяне>.xlsx [--save]` | the accountant's changes in the workbook: listed, and with `--save` written into the client's file |

Exit 2 is an input error: its message (after „ГРЕШКА:“) says what is missing or
wrong — tell the user in plain words.

## Workflow

### 1. What is wanted

Ask only what you cannot see:
- the client (name, ЕИК) and the date: the end of the year for the ГФО, or the
  end of a month for a report during the year (`--to`, when the ведомост has
  later months booked);
- look yourself for the client's file,
  `<work>/scheti-clients/<ЕИК>/reporting.json`. With it the report follows the
  client's earlier choices; without it the typical rules alone.

The category (ЗСч чл. 19, `references/annual-report.md` §3) decides which forms
the client files. The sheet „Данни“ of the forms gives the asset sum and the net
revenue; the average staff count is not in the books: ask it when the category
matters.

### 2. The exports

Ask for them from Счетоводство Плюс, for the year from 01.01 up to the report's
date, as the program saves them (.XLS):
- **„Аналитична оборотна ведомост“**, a sheet for each month: the balances and
  the analytics (partners). Required.
- **„Хронология“** of the same months: every entry. The ОПР and the opening of the
  lines down to the documents need it. When the program cuts it at 65 536 rows,
  export it in parts (by months, for example) and give all of them.
- **„Главна книга“**: optional, a cross-check, and the ОПР's source when there is
  no хронология.

Export them at the same moment: a главна книга exported after the month's VAT
was closed differs from a ведомост exported before (ПО-02). The script tells the
files apart by their headings; the order does not matter.

### 3. Build, and show

```
python "<skill-dir>/scripts/report.py" "<ведомост>.XLS" "<хронология>.XLS" ["<главна книга>.XLS"] --client "<work>/scheti-clients/<ЕИК>/reporting.json" --out "<work>/<папка>"
```

Leave out `--client` while the client has no file yet: the typical rules alone.

Give the accountant **in one message**:
1. the summary as printed: актив = пасив at both dates; the ОПР's result and the
   current result in the баланс;
2. what is not right („!“ lines, ✗), in plain words, and what is needed;
3. the „?“ lines as questions, each with the plugin's proposal (§4);
4. where the three files are, one line each (§6).

### 4. The questions — what the books cannot say

The script marks them „?“. On a client's first report there are more of them;
the answers become the client's rules, so the next report asks only what is new.
- a partner with a balance on the „wrong“ side: a client with a credit balance
  (an advance received?), a supplier with a debit one (ВО-03);
- the client's own use of an account, different from the typical chart: the
  rules marked „to check“ in `references/account-mapping.md`;
- the part of a liability due after one year, of a receivable after one year
  (ВО-04): amounts from loan schedules or contracts, given by the accountant;
- last year's ОПР for the comparative column (ВО-05): from last year's ГФО;
- opening balances that do not balance, by cents from the conversion to euro
  (ВО-06): left shown, or put on a line the accountant names;
- 752: a grant or deferred income (ВО-07).

The answers go into the client's file: through the workbook (§5), or written by
you from the accountant's words (`references/outputs.md` §4). Then build again.
An answer that is an amount (the part over one year, last year's ОПР) is the
accountant's figure: write it exactly as given, and show it back in the rebuilt
forms for confirmation.

### 5. The workbook — the accountant confirms the mapping

„Съпоставяне … .xlsx“ (`references/outputs.md` §2): every account or partner with
its balance and the line it goes to, as a drop-down; the forms as formulas over
those choices; the checks as formulas. The accountant changes a yellow „Ред“
cell, sees the forms follow (the cell turns orange) and saves the file. Then:

```
python "<skill-dir>/scripts/report.py" <the same exports> --client "<work>/scheti-clients/<ЕИК>/reporting.json" --read-back "<the saved workbook>.xlsx"
```

It lists the changes, each against the plugin's line: tell them in plain words
and ask to confirm. A line starting with „!“ cannot be taken as it is:
- a conflict (two lines for one balance at the two dates, the two sides of an
  ОПР pair apart): ask which;
- a change that takes an entry's amount out of the ОПР. An entry with several
  accounts on both sides (payroll, for example) stays in the ОПР only while all
  its counter-accounts go to one line. Propose one line for the account against
  all of them: a rule without a counter-account.

Once confirmed, the same command with `--save` writes the rules into the
client's file (created on the first save, with its folder). Build again: the new
workbook has nothing left to change.

### 6. Hand over

In Bulgarian and briefly:
- **„Отчети … .xlsx“**: the баланс and the ОПР in thousands as filed, the same to
  the cent, „Изчисления“ (what every line is made of) and „Контроли“;
- **„Съпоставяне … .xlsx“**: to see and change which account goes to which line;
- **„Разгъваем отчет … .html“**: opens in the browser, offline. A click on a line
  shows what it is made of, down to the entries and the documents; „Оборотна
  ведомост“, „Документи“ (search) and „Контроли“ are tabs;
- the checks that passed, and what is left for the accountant to confirm;
- what was decided for this client this time.

**The files hold the client's books**; the report holds every entry of the
period. They stay in the accountant's folder: send them only to whom may see the
books. Never upload, publish or paste them anywhere.

## Rules

- Every figure is the script's. If one looks wrong, find why („Изчисления“, the
  report's line) and say it; the fix is a rule or an export, never a typed number.
- A ✗ check means the report is not final: say why, and what is needed.
- The thousands are rounded by the largest remainder, so that the lines add up
  to the totals; a corrected line is listed in „Изчисления“ and in the checks
  (ВО-01).
- What the books cannot settle is the accountant's: ask, do not decide. Propose,
  with the reason.
- The client's file: read it before writing into it, and keep what is there.

## References

| file | read it for |
|---|---|
| `references/outputs.md` | the three outputs, the client's file, reading the workbook back |
| `references/account-mapping.md` | how an account reaches a line; the typical rules and the client's; when no rule fits |
| `references/balance-sheet.md` | the баланс: the forms, the codes, from the ведомост to the lines |
| `references/income-statement.md` | the ОПР: the forms, the lines and their sources, the result |
| `references/annual-report.md` | the ГФО: its parts, the category, the currency, the deadlines, the checklist |
| `references/controls.md` | the checks К (баланс) and О (ОПР) |

`data/*.csv` are the forms' lines and the typical rules; the script reads them.
