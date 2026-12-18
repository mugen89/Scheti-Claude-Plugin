# The common part of the skills

The plugin's skills build from the same exports and the same model:
- `otcheti` — the forms, „Отчети … .xlsx“;
- `sapostavyane` — the mapping workbook, „Съпоставяне … .xlsx“, and reading it
  back;
- `razgavaem-otchet` — the report that opens down to the documents,
  „Разгъваем отчет … .html“;
- `obratna-vrazka-otcheti` — the clients' history and the feedback, exported
  for the developer.

The separate reports, each a workbook with live formulas, built only when the
accountant asks for it by name (the main report is the баланс with the ОПР):
- `parichni-potoci` — the ОПП by the direct method, „Парични потоци … .xlsx“
  (`cash-flow.md`);
- `sobstven-kapital` — the ОСК, „Собствен капитал … .xlsx“ (`equity.md`);
- `dalgotraini-aktivi` — the справка за дълготрайните активи, „Дълготрайни
  активи … .xlsx“ (`fixed-assets.md`);
- `pokazateli` — the economic ratios, „Показатели … .xlsx“ (`ratios.md`).

What they all share is here. Read it once per conversation.

## Contents
1. What is wanted
2. The exports
3. Running the script
4. The questions — what the books cannot say
5. The client's file and history
6. Feedback and decisions — recorded for the developer
7. Rules

## 1. What is wanted

Ask only what you cannot see:
- **the client's ЕИК** — the key of its folder: its rules and its history. The
  exports carry the firm's name, not its ЕИК. Run
  `python "<skill-dir>/scripts/report_log.py" clients --clients "<work>/scheti-clients"`:
  if the firm is listed, take its ЕИК and say so in one line; else ask for it.
  Never take one client's rules or history for another;
- for a client that has reports, `report_log.py show <ЕИК>` gives its rules,
  its earlier reports with what was left open, and its feedback: reuse what is
  settled, and say it in one line;
- the date: the end of the year for the ГФО, or the end of a month for a report
  during the year (`--to`, when the ведомост has later months booked).

The category (ЗСч чл. 19, `annual-report.md` §3) decides which forms the client
files. The sheet „Данни“ of the forms gives the asset sum and the net revenue;
the average staff count is not in the books: ask it when the category matters.

The plugin makes the баланс and the ОПР, in the full forms of the НСС (the ОПР
by nature). It also makes the separate reports above, when they are asked for.
Not yet: the abbreviated forms of micro and small companies (ВО-02) and the
приложение.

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
python "<skill-dir>/scripts/report.py" "<ведомост>.XLS" "<хронология>.XLS" ["<главна книга>.XLS"] --clients "<work>/scheti-clients" --eik <ЕИК> --out "<work>/<папка>" --only <forms|mapping|explorer>
```

- **Always `--clients` and `--eik`.** The client's file is
  `<work>/scheti-clients/<ЕИК>/reporting.json`; a client without its own rules
  yet gets the typical ones. Every run is recorded in the client's history: the
  report built, a workbook read back, files the script could not read, a
  failure (§5).
- `--only` names the outputs, comma-separated: each skill builds its own. The
  three main ones are `forms`, `mapping` and `explorer`; leave `--only` out
  for all three. The separate reports are `cashflow`, `equity`,
  `fixed-assets` and `ratios`, and each is built only when `--only` names it.
  Their summary comes after the баланс's and the ОПР's, with their own checks.
- `--json` prints the figures and the checks as JSON, for your own reading.
- Exit 2 is an input error: its message (after „ГРЕШКА:“) says what is missing
  or wrong — tell the user in plain words. It is recorded too: an export the
  script cannot read is an edge case for the developer.

The script prints a summary: актив = пасив at both dates; the ОПР's result and
the current result in the баланс; the checks. A „!“ line (✗) is not right; a „?“
line is for the accountant. Give the accountant **in one message**:
1. the summary as printed;
2. what is not right, in plain words, and what is needed;
3. the „?“ lines as questions, each with the plugin's proposal (§4);
4. where the file is, and what it is for in one line;
5. one line inviting feedback (§6).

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

Every answer is a decision: record it (§6).

## 5. The client's file and history

The client's folder, `<work>/scheti-clients/<ЕИК>/` — the same folders as the
import plugin's clients:
- `reporting.json` — the client's own rules and the amounts no export holds,
  per balance date. Its format and every key: `outputs.md` §4. Read it before
  writing into it, and keep what is there.
- `reporting-history.jsonl` — every run of the script for the client. The
  script writes it; never edit it.

The answers to §4 go into `reporting.json`: through the mapping workbook
(`sapostavyane`, `outputs.md` §5), or written by you from the accountant's
words. Then build again. An answer that is an amount (the part over one year,
last year's ОПР) is the accountant's figure: write it exactly as given, and
show it back in the rebuilt output for confirmation.

The folder is the plugin's memory: tell the accountant once to work in the same
folder and keep `scheti-clients`.

## 6. Feedback and decisions — recorded for the developer

The plugin is being tested on real clients: every correction, every answer to
a question and every remark is how it learns. Every time:

1. **Ask** — in one short message, only what is missing:
   - what exactly — which line, account, partner or figure;
   - what the right treatment is;
   - why — the rule or the case;
   - whether it holds for this report, this client or all clients.
2. **Fix** what can be fixed now: a rule in the client's file, an export again;
   build again, and show the changed part.
3. **Record** it: write the entry as JSON in the working folder and run
   ```
   python "<skill-dir>/scripts/report_log.py" add "<work>/entry.json" --clients "<work>/scheti-clients"
   ```
   The fields (the docstring of `report_log.py` has an example): `type`,
   `skill`, `client` (`eik`, `name`), `date` (the report's), `file`, `line`,
   `account`, `what`, `correct`, `reason`, `scope` (отчет / клиент / всички),
   `done` (what you changed). Say it in one line: „Записах го като R-0007 —
   ще стигне до разработчика.“

The types:
- **грешка** — something in a report was wrong;
- **решение** — the accountant's answer to a „?“ question or a choice of a
  line: `what` is the question with the plugin's proposal, `correct` the
  answer, `reason` why. Scope „всички“ marks a rule the developer may make
  typical;
- **предложение** — an idea, a format, something missing;
- **добре** — a result the accountant confirmed right. Record it in one line.

At every hand-over, one line inviting it: „Ако нещо в отчета не е както
трябва — кажете ми какво и защо; записвам го за разработчика.“ The skill
`obratna-vrazka-otcheti` shows the log and exports it for the developer.

## 7. Rules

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
