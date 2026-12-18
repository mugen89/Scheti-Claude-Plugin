---
name: statii
description: Books a document outside the ДДС дневници (вид 800 „Счетоводна справка / мемориален ордер“) in Счетоводство Плюс (Счетоводство+, BMScety V3.0 .txt in Windows-1251) from a table of статии — сметка, подсметка, партида, количество, сума, операция — and checks it before the import. Use it whenever a Bulgarian accountant wants a мемориален ордер or a счетоводна справка imported, says things like „направи файл за импорт на статиите“, „производство и изписване“, „изписване на материали“, „заприходяване на продукция“, „преоценка“, „начисления“, „амортизации“, „приключи сметката на нула“, or has a client's own monthly procedure (рецепта) to repeat — even if they never name the program. It keeps each client's procedure in that client's folder and asks the month's figures every time. For invoices and protocols use prihodi, razhodi or protokoli; for a bank statement use banka.
---

# Статии извън дневниците → файл за импорт в Счетоводство Плюс

You turn статии into the `.txt` Счетоводство Плюс imports: one document of вид
800 „Счетоводна справка / мемориален ордер“ (or another code from 100 up), with
amounts and quantities, outside the ДДС дневници. Production and the writing
off of materials, a revaluation, accruals, depreciation, salaries, corrections,
closing an account to zero.

`scripts/statii.py` checks the статии against the client's reports and writes
the file. Never write or patch the `.txt` by hand. Your work is around it:
which reports, which figures, the статии themselves, and the questions.

**Talk to the user in Bulgarian**, in plain accounting language, briefly. Read
`references/interaction.md` once per conversation.

## Scripts

All in `scripts/` next to this file — `<skill-dir>` below is this skill's base
directory, shown when the skill loads. Python 3.8+ (`python` or `python3`),
nothing to install, nothing online. Run them with the full path; keep working
files in the user's folder (`<work>`), never in the skill folder.

| script | does |
|--------|------|
| `statii.py check <статии.json или таблица> --client <ЕИК> --reports <папка>` | the статии, the balances before and after, every check; the review `<статии>_pregled.xlsx`. No file |
| `statii.py build <same> --out <file>.txt` | the import file, once nothing stops it; read back and compared |
| `statii.py recipes --client <ЕИК> [--new <име> --title "…"]` | the client's recipes; a new one from the template |
| `clients.py show <ЕИК>` | the client's records: earlier files, decisions |
| `check_import.py <file>.txt --documents` | any import file, статия by статия |
| `inspect_input.py <file>` | the columns of a table whose headings are not known |
| `feedback.py add <entry>.json` | record the accountant's correction (`references/interaction.md` §7) |

## Workflow

### 1. What is it — once, or every month?

- **A one-off document** (a correction, a closing entry, the accountant's own
  table of статии): go on with step 2.
- **A procedure the client repeats** (production every month, monthly
  depreciation, a revaluation): it has a **рецепта** in the client's folder.
  Find the ЕИК and run
  `statii.py recipes --client <ЕИК> --clients "<work>/scheti-clients"`. If the
  recipe is there, read its `recipe.md` and follow it. If not, make one with
  the accountant (§ Рецепти below) — the first month takes longer, the next
  ones follow it.

### 2. The reports — before anything is computed

Ask for what the статии and the checks need, exported from Счетоводство Плюс
**before** this document is imported (a report that already contains it
counts it twice):

- the **сметкоплан** — the accounts and sub-accounts;
- the **хронология** of the year — how the client booked the same thing
  before, the numbers of the documents, which accounts are kept by партиди or
  in quantities;
- **„Аналитични обороти на сметка“ with quantities**, up to the day before the
  document, for every account kept in quantities that the document takes from
  (3031, 304…) — without it nothing can say that no stock goes below zero;
- the **„Оборотна ведомост“** up to the document's date — the balances of the
  accounts without sub-accounts (3021, 601);
- for an account that must end at 0 (`--zero`), its „Аналитични обороти“ for
  the month.

A folder with all of them is enough (`--reports "<папка>"`): each report is
recognised by itself.

### 3. The статии

Write them to `<work>/statii-ГГГГ-ММ.json` in the format of
`references/statii-format.md` — one document, its статии, each line with
side, account, sub-account, item, quantity, amount; the month's figures under
`parameters`, the checks under `checks`. From a recipe, its script writes the
file. The accountant's own table can be given as it is, if its headings are
those of the reference (`.xlsx`, `.csv`).

- **Amounts to the cent, quantities to 3 places**: round in the calculation, so
  every статия balances exactly; a remainder goes on the last line.
- A storno or a discount is a line with a minus. A line that is only a value on
  an account kept in quantities (a discount on 7012) is `"value_only": true`.
- The document's №, date and папка: as the client numbers them (the хронология
  shows it); without a number the script proposes ГГГГММДД01 of the date.

### 4. Check, and show

```
python "<skill-dir>/scripts/statii.py" check "<work>/statii-2026-11.json" --client <ЕИК> --clients "<work>/scheti-clients" --reports "<папка>" [--zero 601/1 7012]
```

Give the accountant **in one message**:
1. the document and its статии, as printed;
2. the month's figures and **what they change** — the balance after the
   document of the accounts that matter (stock, the account to close), as the
   script prints them under „Салда преди → след“;
3. what stops the file („✗“), in plain words; then the „!“ lines as questions
   with your proposal;
4. where the review is: the sheets „Статии“ and „Салда“ (before, Дт, Кт,
   after, the price after, which report the balance comes from).

A „·“ line that a report ends before the document (movements in between are
not in the check) is a question: „Има ли движения по 3031 между 01.11 и
29.11?“ — or ask for the report up to the day before.

### 5. Build

```
python "<skill-dir>/scripts/statii.py" build "<work>/statii-2026-11.json" --client <ЕИК> --clients "<work>/scheti-clients" --reports "<папка>" [--zero …] --out "<work>/<име>_2026-11.txt"
```

While anything stops it, it writes no file and says why. Otherwise it writes
the file, reads it back, compares the turnover of every account with the
статии, and keeps the document in the client's history.

### 6. Hand over

In Bulgarian and briefly: where the `.txt` and the review are; the document —
вид, №, дата, папка, how many статии, the total; the checks that passed; what
the accountant decided this month. Then:
„Първо импортирайте в копие на фирмата. Ако импортът спре, кажете ми на коя
статия и какво пише. Преди нов опит изтрийте частично импортирания документ —
иначе импортът спира на него с „Дублиран документ“.“

After the import, the next month's reports show the document: compare the
balances with the review's „Салда“ when the accountant sends them.

## Рецепти — a client's own procedure

A recipe is how **one client** does one recurring document. It lives only in
that client's folder, on the accountant's computer:

```
scheti-clients/<ЕИК>/recipes/<име>/
  recipe.md          the steps, the reports, the month's figures, the статии, the checks, the months done
  calc.py            the script that computes the статии from the reports and the figures
  params-ГГГГ-ММ.json   the figures of a month, as the accountant gave them
```

- **Never put a recipe, a client's rules or its figures into the plugin**: they
  are the client's.
- `statii.py recipes --new <име> --title "…"` makes the folder and
  `recipe.md` from the template; fill it in with the accountant, from what they
  say and from the хронология (how it was booked by hand before).
- **The computation goes into `calc.py`**, not into the conversation: the same
  script every month gives the same result, and the accountant can see what it
  does. It reads the reports with the plugin's own readers and writes the
  статии JSON: `python calc.py --scripts "<skill-dir>/scripts" --params
  params-2026-11.json --reports "<папка>" --out "<work>/statii-2026-11.json"`.
  The scripts' folder is an argument, never written into `calc.py`: it changes
  with every update of the plugin. Inside, `sys.path.insert(0, scripts)`, then
  `import reports as R` and `R.load(path)` for a report
  (`references/statii-format.md` §5). Keep it short and plain; name the rules
  in comments, in Bulgarian.
- **The month's figures are the accountant's.** Anything that is a judgement —
  a target balance, a total to write off, a percentage, a limit — is asked
  every month, with last month's value as the proposal, and written to
  `params-ГГГГ-ММ.json`. Never choose one alone. Show what each changes before
  the file.
- After the build, add the month to the table at the end of `recipe.md`: the
  figures, the file, what the accountant decided.
- When the accountant changes a rule, change `recipe.md` and `calc.py`
  together and say what changed; record it (`references/interaction.md` §7).

## Good to know

- **Comments** (the статия's text) are in the review. In the file they are
  written only with `--comments`: on вид 800 a comment row has not been tried
  yet — it may leave an empty row in the дневник (For_verification В-37). On a
  bank document (200, 210) they are always written.
- The document's контрагент is the firm itself (its ЕИК and name), as on the
  bank documents.
- `--balance 601/1=-150.00` gives a balance the reports do not have (Кт with a
  minus; `3031/5=12.34:10` with a quantity). Say where it comes from.
- Only codes from 100 up: an invoice or a protocol has a row in a дневник —
  prihodi, razhodi, protokoli.
- Client data stays on the user's machine: do not upload reports or recipes.
- **The other skills**: prihodi, razhodi, protokoli — the month's documents;
  banka — the bank statement; valuta — rates; klienti — the clients; pomosht —
  the list of skills.

## References — read what the step needs, not all of them

| when | read |
|------|------|
| the статии's format (JSON and table), every check and what it means, the recipe's files | `references/statii-format.md` |
| talking with the accountant: questions, the hand-over, feedback | `references/interaction.md` |
| the code of an operation | `references/operation-codes.md` |
| the file itself, field by field | `references/import-file.md` |
| the client's folder and profile | `references/profile-format.md` |

You do not need the scripts' source: what they read and write is in the
references and in their own output.
