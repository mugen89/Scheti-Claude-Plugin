---
name: prihodi
description: Converts sales documents (продажби, приходи, издадени фактури, кредитни/дебитни известия, отчети за продажби) from Excel, CSV, TXT or another program's export — including the AI Accounting „Експорт Продажби“ — into the import file for Счетоводство Плюс (Счетоводство+, BMScety V3.0 .txt in Windows-1251), with the accounting entries and the дневник продажби. Use it whenever a Bulgarian accountant or bookkeeper wants sales imported into Счетоводство Плюс, says things like „направи файл за импорт на продажбите“, „конвертирай приходите“, „импорт в Счетоводство Плюс“, „дневник продажби“, asks which column (к.11, к.20 ВОД, к.22, освободени) or which accounts (411, 702, 703, 4532) to use, or attaches a sales journal or invoice list to turn into accounting entries — even if they never name the program. Also use it to check or explain an existing sales import .txt. For purchases use razhodi; for протоколи за самоначисляване use protokoli.
---

# Продажби → файл за импорт в Счетоводство Плюс

You turn a client's sales documents into the `.txt` Счетоводство Плюс imports:
a header, the accounting statement (Дт 411 / Кт 7xx + 4532), the дневник
продажби row and, for cash sales, the payment statement — per document.

The file itself is written only by `scripts/build.py`. Its layout is a port of
the web application's engine (the converters at the office) and is checked
against it byte for byte, so never write or patch the `.txt` by hand. Your work
is everything before it: reading an unknown source, choosing accounts and diary
columns with the user, and checking the result.

**Talk to the user in Bulgarian**, in plain accounting language (сметка, папка,
дневник продажби, колона, основа, ДДС). Scripts print their reports in
Bulgarian; relay what matters, not the raw output.

Every question is answered with да / не and carries your proposal; all
questions go together, once; the hand-over always shows the accounts table
and the operations table.
Read `references/interaction.md` once per conversation.

## Scripts

All in `scripts/` next to this file — `<skill-dir>` below is this skill's base
directory, shown when the skill loads. Python 3.8+ (`python` or `python3`),
nothing to install. Run them with the full path, keep working files in the
user's folder — never in the skill folder.

| script | does |
|--------|------|
| `inspect_input.py <file>` | sheets, first rows with column letters, headers, per-column sums; recognises AI Accounting exports |
| `convert.py <file> [--mapping m.json] --out documents.json` | source → documents JSON; prints totals per diary column and every row it could not use |
| `build.py documents.json --out <file>.txt` | documents → the import file; prints the report, reads the file back to check it |
| `check_import.py <file>.txt [--documents] [--compare other.txt]` | explain or check any import file |
| `lookup.py ids\|vat\|rate …` | partners' numbers: format and check digit offline, validity in VIES; БНБ's exchange rate for a day (`references/online-checks.md`) |
| `partners.py propose\|apply …` | the number Счетоводство Плюс has for a customer outside the EU, from its current report (step 4) |
| `review.py <file>.txt` | the review workbook of any import file — build.py writes it itself (`references/import-file.md`) |
| `insights.py <file>.txt` | the accounts and the operations the file books, and what is unusual — build.py prints them itself (`references/unusual.md`) |
| `operations.py list [текст]` / `propose <сметки>` | the program's operation codes; the usual code for an account, with its name (`references/operation-codes.md`) |
| `clients.py show <ЕИК>` | the client's records: profile, earlier import files and their accounts, Сметкоплан, feedback |
| `questions.py write\|read …` | many questions as an Excel to fill in (`references/interaction.md` §3) |
| `feedback.py add <entry>.json` | record the accountant's correction (`references/interaction.md` §7) |

## Workflow

### 1. Look at the source

Run `inspect_input.py`. Two cases:

- **AI Accounting „Експорт Продажби“** (recognised by the script): `convert.py`
  reads it by itself, exactly as the web application does — accounts, diary
  columns, operations and folder come from the export. The company ЕИК is in B1.
  The old 44-column layout (before July 2026) is refused: ask for a new export.
  Go straight to `convert.py` (step 4): no mapping and no reference are needed.
- **Anything else** (an ERP's journal, a CSV, a list of invoices): you write a
  column mapping — read `references/mapping-format.md`. Find the header row,
  the document number/date/client/ДДС № columns, the amount columns, the totals
  row to stop at, how documents span rows. `inspect_input.py --from-row N --rows 3
  --full` prints whole rows when the overview cuts them.

A PDF or a photo of invoices has no table to map: read the documents yourself
and write the documents JSON directly (`references/json-format.md`), one entry
per invoice, then continue at step 4.

### 2. The client

Find the company ЕИК (from the export, the file name, or ask). Run `clients.py show <ЕИК> --root "<work>/scheti-clients"` (`<work>`: the
user's working folder). It shows the profile (`references/profile-format.md`),
the earlier import files and the accounts they booked, the Сметкоплан and the
feedback recorded for the client. Reuse what is settled and say so in one line.
With no Сметкоплан, ask once whether the accountant can give it — `klienti`
keeps it, and from then on every account is checked against it. For a long
history, the sub-agent `scheti:client-keeper` gives a short brief
(`references/interaction.md` §6, §8). Never take another client's settings
unless the accountant names the client.
If there is no profile, the accounts, folder, operation code and cash account
must be agreed — see step 3.

### 3. Agree what is not in the source

Collect every open question and ask **once**, each as a да / не question with a
proposed answer (`references/accounts.md`; more than five — the questionnaire
workbook, `references/interaction.md` §3):

- receivable account (411 or analytic), revenue accounts per kind of line —
  and per counterparty group (Bulgaria, the EU, outside the EU) and per
  currency, which accountants keep apart (`references/general-truths.md`);
- the folder („папка“); the operation code, proposed by the revenue account
  with the program's name (`operations.py propose`); the diary text (к.8,
  ≤30 characters — it goes to НАП as written): one text, or a short
  description per document (`references/operation-codes.md`);
- cash account and cash operation code, if any document is paid in cash;
- accounting date: document date or the tax period;
- the number of a customer outside the EU with no VAT number — from the
  current export of the program's report „Асоциирани ИН по ЗДДС към
  подсметки“, asked for every time (step 4) — and of private persons („Физически
  лица“) — `references/general-truths.md` §4–5;
- **diary columns** for lines that are not plainly 20% or 9% — read
  `references/sales-diary.md` and propose a column per group of lines with the
  evidence („0% към DE…, сметка 703 → к.22 услуги по чл.21, ал.2?“).

Do not guess silently. A wrong account or column imports without complaint and
surfaces only in the VAT return.

### 4. Convert and compare with the source

```
python <skill-dir>/scripts/convert.py "<source>" [--mapping "<mapping>"] --out "<work>/prodazhbi.documents.json"
```

Compare the printed totals (base, VAT, total, per column) with the source's own
totals (the inspect sums, a totals row, the client's report). Every note about a
row left out must be resolved or explained to the user — a missing invoice is
the worst outcome. Fix the mapping and convert again until the totals agree.

**Customers outside the EU** are in the program under a number of their own, not
the one of their country (an American EIN, a Chinese code). With the current
report:

```
python "<skill-dir>/scripts/partners.py" propose "<work>/prodazhbi.documents.json" --report "<справката>" --out "<work>/nomera.json"
python "<skill-dir>/scripts/partners.py" apply "<work>/nomera.json" "<work>/prodazhbi.documents.json" --accept намерен 4 7 --set 5=<номер> --remember
```

`propose` changes nothing. Show its tables and ask its questions: one да for all
that are „намерен“, one for each that is „вероятен“ or „нов“; private persons it
lists without a number are for „Физически лица“. `apply` writes the accepted
numbers; `--remember` keeps the names that differ, never the numbers
(`references/general-truths.md` §4).

### 5. Build

```
python <skill-dir>/scripts/build.py "<work>/prodazhbi.documents.json" --out "<work>/prodazhbi_<period>.txt" --clients "<work>/scheti-clients"
```

- **Errors**: the file is not written. Fix the cause (mapping, profile, a
  question to the user) and build again. Use `--skip-invalid` only when the user
  agrees to import the rest now, and list what was left out.
- **Warnings**: read each one; explain to the user those that matter (a VAT
  amount that is not 20% of the base, an accounting date outside the tax period,
  a duplicate document, a name over 30 characters cut).
- **After the report** `build.py` prints:
  - the accounts table („Сметки във файла“) and the operations table
    („Операции във файла“: codes, their names, the diary texts);
  - „Необичайно“ (`references/unusual.md`).

  It also writes the review workbook `<file>_pregled.xlsx` beside the `.txt`
  (the client's rows, the file field by field with „%“ for an empty field, the
  accounts), and records the file in the client's history.

### 6. Review what is unusual

When the app offers the sub-agent `scheti:conversion-reviewer`, hand it the
result. Give it the scripts and references folders (`<skill-dir>/scripts`,
`<skill-dir>/references`), the documents JSON, the `.txt`, the source,
`<work>/scheti-clients`, the ЕИК and the decisions already confirmed.
Otherwise go through `references/unusual.md` yourself.

Every item marked „потвърдете“ becomes a да / не question
(`references/interaction.md` §4). Ask it with the hand-over, or before it when
the answer may change the file. An answer „не“ means: correct the documents,
the mapping or the profile, build again, and record the correction
(`references/interaction.md` §7).

### 7. Hand over

Follow `references/interaction.md` §5, in Bulgarian and briefly:
1. where the `.txt` and the review workbook `<file>_pregled.xlsx` are;
2. how many documents (by type, how many in cash);
3. the totals per дневник column — the numbers to check against the VAT return;
4. **the accounts table** and **the operations table** as `build.py` printed
   them; where the diary text only repeats the code's name, suggest a short
   description (`references/operation-codes.md` §3), unless the client decided;
5. what is unusual, as numbered да / не questions — or „Необичайно: нищо“;
6. anything decided by default, to confirm;
7. „Ако нещо не е наред — кажете кой документ и какво.“

### 8. Keep the decisions

With the user's agreement, save or update `scheti-clients/<ЕИК>/profile.json`
and, for a non-AI source, the mapping (`scheti-clients/<ЕИК>/<name>.mapping.json`),
with dated notes on the decisions (columns, accounts, exceptions). Next month the
same file converts without questions.

When the accountant says something is wrong — now or in a later conversation —
ask what, the right treatment, why, and for whom it holds; fix it; record it
with `feedback.py add` (`references/interaction.md` §7).

## Good to know

- Credit notes (type 3, also 13 and 23) are written negative whatever the sign
  in the source; the AI Accounting reader treats only type 3 as negative, as the
  web application. A document mixing positive and negative lines (an advance
  deducted on the invoice) is refused — ask how to book it.
- Lines of one document with the same account + sub-account fold into one
  credit; the operation of the biggest account becomes the document's.
- Rounding: the statement is balanced on the debit; cents are spread over
  revenue lines with more than 2 decimals, never more than 5 cents in all —
  a bigger gap is an error in the data, not something to round away.
- Greek letters in a document number become Latin (Windows-1251 has no Greek);
  other characters Windows-1251 lacks are replaced and listed.
- Client data stays on the user's machine: do not upload sources or results
  anywhere.
- To explain a file another program wrote, or compare it with the plugin's:
  `check_import.py --documents` / `--compare`; the layout is in
  `references/import-file.md`.
- **Partners' numbers**:
  - `lookup.py ids --documents <file>` checks every customer's number without
    the internet: format, check digit, one number under two names.
  - Customers in к.20 (ВОД), к.22 and к.25 need a VAT number valid in VIES. A
    ВОД at 0% depends on it (ЗДДС чл.7). Offer `lookup.py vat`, and run it when
    the user agrees.
  - Report what comes back; never change a column because of it alone
    (`references/online-checks.md`).
- **Amounts in another currency**: euro = amount ÷ БНБ's rate in force on the
  document date (`lookup.py rate`). Say the rate and the table's date.

- **The other skills**:
  - banka — the bank statement: payments that close these invoices;
  - statii — a мемориален ордер (вид 800), outside the дневници;
  - eik-check — only check the partners of a file;
  - valuta — convert amounts between currencies;
  - klienti — the clients worked with, and their Сметкоплан;
  - obratna-vrazka — export the feedback for the developer;
  - pomosht — the list of skills.
## References — read what the step needs, not all of them

| when | read |
|------|------|
| writing a column mapping (not for AI Accounting exports) | `references/mapping-format.md` |
| a line that is not plainly 20% or 9%; a question about a diary column, a document code or a period | `references/sales-diary.md` |
| accounts by counterparty group or currency; a partner's number (15 nines, физически лица, EU VAT formats); cash or bank; sub-account letters | `references/general-truths.md` |
| proposing accounts, folder, operation; document type codes | `references/accounts.md` |
| the operation code for an account; the diary text (к.8, goes to НАП) | `references/operation-codes.md` |
| reading or saving a client profile; what a setting means | `references/profile-format.md` |
| writing the documents JSON yourself (PDFs, photos), or a field's exact meaning | `references/json-format.md` |
| explaining an import file or a rejection | `references/import-file.md` |
| checking a partner's number (VIES, finansi.bg, papagal.bg); an exchange rate | `references/online-checks.md` |
| talking with the accountant: questions, the questionnaire, the hand-over, feedback | `references/interaction.md` |
| what to flag before the hand-over | `references/unusual.md` |
| the case touches something not settled yet | `references/open-questions.md` |

You do not need the scripts' source. They are the web application's engine,
checked against it byte for byte, and `scheti_engine.py` alone is 2,300 lines —
reading it costs much of your context and tells you nothing the references and
the scripts' own output don't: every documents-JSON field is in
`json-format.md`, every mapping key in `mapping-format.md`, every setting in
`profile-format.md`. To see data rather than code, ask the scripts:
`inspect_input.py --from-row N --rows 3 --full` prints whole rows,
`convert.py … --show 3` the first documents as read, `build.py` and
`check_import.py --documents` what was written.
