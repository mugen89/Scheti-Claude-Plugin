# The common part of the three skills

The plugin's three skills build from the same exports and the same model:
- `otcheti` — the forms, „Отчети … .xlsx“;
- `sapostavyane` — the mapping workbook, „Съпоставяне … .xlsx“, and reading it
  back;
- `razgavaem-otchet` — the report that opens down to the documents,
  „Разгъваем отчет … .html“.

What they share is here. Read it once per conversation.

## Contents
1. What is wanted
2. The exports
3. Running the script
4. The questions — what the books cannot say
5. The client's file
6. Rules

## 1. What is wanted

Ask only what you cannot see:
- the client (name, ЕИК) and the date: the end of the year for the ГФО, or the
  end of a month for a report during the year (`--to`, when the ведомост has
  later months booked);
- look yourself for the client's file,
  `<work>/scheti-clients/<ЕИК>/reporting.json`. With it the report follows the
  client's earlier choices; without it the typical rules alone.

The category (ЗСч чл. 19, `annual-report.md` §3) decides which forms the client
files. The sheet „Данни“ of the forms gives the asset sum and the net revenue;
the average staff count is not in the books: ask it when the category matters.

The plugin makes the баланс and the ОПР, in the full forms of the НСС (the ОПР
by nature). Not yet: the abbreviated forms of micro and small companies (ВО-02),
the ОПП, the ОСК and the приложение.

## 2. The exports

Ask for them from Счетоводство Плюс, for the year from 01.01 up to the report's
date, as the program saves them (.XLS):
- **„Аналитична оборотна ведомост“**, a sheet for each month: the balances and
  the analytics (partners). Required.
- **„Хронология“** of the same months: every entry. The ОПР needs it, and so does
  everything that opens down to the entries and the documents. When the program
  cuts it at 65 536 rows, export it in parts (by months, for example) and give
  all of them.
- **„Главна книга“**: optional, a cross-check, and the ОПР's source when there is
  no хронология.

Export them at the same moment: a главна книга exported after the month's VAT
was closed differs from a ведомост exported before (ПО-02). The script tells the
files apart by their headings; the order does not matter.

## 3. Running the script

`<skill-dir>` is the skill's base directory, shown when the skill loads.
`scripts/report.py` needs Python 3.8+ (`python` or `python3`), nothing to
install, nothing online. Run it with the full path; keep working files in the
user's folder (`<work>`), never in the skill folder.

```
python "<skill-dir>/scripts/report.py" "<ведомост>.XLS" "<хронология>.XLS" ["<главна книга>.XLS"] --client "<work>/scheti-clients/<ЕИК>/reporting.json" --out "<work>/<папка>" --only <forms|mapping|explorer>
```

- Leave out `--client` while the client has no file yet: the typical rules
  alone.
- `--only` names the outputs, comma-separated: each skill builds its own. When
  the accountant wants all three, leave it out.
- `--json` prints the figures and the checks as JSON, for your own reading.
- Exit 2 is an input error: its message (after „ГРЕШКА:“) says what is missing
  or wrong — tell the user in plain words.

The script prints a summary: актив = пасив at both dates; the ОПР's result and
the current result in the баланс; the checks. A „!“ line (✗) is not right; a „?“
line is for the accountant. Give the accountant **in one message**:
1. the summary as printed;
2. what is not right, in plain words, and what is needed;
3. the „?“ lines as questions, each with the plugin's proposal (§4);
4. where the file is, and what it is for in one line.

## 4. The questions — what the books cannot say

The script marks them „?“. On a client's first report there are more of them;
the answers become the client's rules, so the next report asks only what is new.
- a partner with a balance on the „wrong“ side: a client with a credit balance
  (an advance received?), a supplier with a debit one (ВО-03);
- the client's own use of an account, different from the typical chart: the
  rules marked „to check“ in `account-mapping.md`;
- the part of a liability due after one year, of a receivable after one year
  (ВО-04): amounts from loan schedules or contracts, given by the accountant;
- last year's ОПР for the comparative column (ВО-05): from last year's ГФО;
- opening balances that do not balance, by cents from the conversion to euro
  (ВО-06): left shown, or put on a line the accountant names;
- 752: a grant or deferred income (ВО-07);
- an entry with several accounts on both sides whose line depends on the
  counter-account (ВО-08): its amount stays out of the ОПР (✗) until the client
  has one line for the account against all of them.

## 5. The client's file

`<work>/scheti-clients/<ЕИК>/reporting.json` — the client's own rules and the
amounts no export holds, per balance date. Its format and every key:
`outputs.md` §4. Read it before writing into it, and keep what is there.

The answers to §4 go into it: through the mapping workbook (`sapostavyane`,
`outputs.md` §5), or written by you from the accountant's words. Then build
again. An answer that is an amount (the part over one year, last year's ОПР) is
the accountant's figure: write it exactly as given, and show it back in the
rebuilt output for confirmation.

## 6. Rules

- **Every figure is the script's.** Never write, round or correct one by hand,
  in the files or in your messages: quote what the script printed. If one looks
  wrong, find why („Изчисления“, the report's line) and say it; the fix is a
  rule or an export, never a typed number.
- A ✗ check means the report is not final: say why, and what is needed.
- The thousands are rounded by the largest remainder, so that the lines add up
  to the totals; a corrected line is listed in „Изчисления“ and in the checks
  (ВО-01).
- What the books cannot settle is the accountant's: ask, do not decide.
  Propose, with the reason.
- **The files hold the client's books**; the report holds every entry of the
  period. They stay in the accountant's folder: send them only to whom may see
  the books. Never upload, publish or paste them anywhere.
- Talk to the user in Bulgarian, in plain accounting language, briefly. Amounts
  as the script prints them: a space between the thousands, a decimal comma
  (12 345,67).
