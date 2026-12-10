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

## Scripts

All in `scripts/` next to this file — `<skill-dir>` below is this skill's base
directory, shown when the skill loads. Python 3.8+ (`python` or `python3`),
nothing to install (`.xls` needs `xlrd`, or save the file as `.xlsx`). Run them
with the full path, keep working files in the user's folder — never in the
skill folder.

| script | does |
|--------|------|
| `inspect_input.py <file>` | sheets, first rows with column letters, headers, per-column sums; recognises AI Accounting exports |
| `convert.py <file> [--mapping m.json] --out documents.json` | source → documents JSON; prints totals per diary column and every row it could not use |
| `build.py documents.json --out <file>.txt` | documents → the import file; prints the report, reads the file back to check it |
| `check_import.py <file>.txt [--documents] [--compare other.txt]` | explain or check any import file |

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

Find the company ЕИК (from the export, the file name, or ask). Look for
`scheti-clients/<ЕИК>/profile.json` in the user's working folder
(`references/profile-format.md`). If it exists, use it and mention which
settings it brings. If not, the accounts, folder, operation code and cash
account must be agreed — see step 3.

### 3. Agree what is not in the source

Collect every open question and ask **once**, each with a proposed answer
(`references/accounts.md`):

- receivable account (411 or analytic), revenue accounts per kind of line;
- the folder („папка“) and the operation code + name (≤30 characters, goes into the diary);
- cash account and cash operation code, if any document is paid in cash;
- accounting date: document date or the tax period;
- **diary columns** for lines that are not plainly 20% or 9% — read
  `references/sales-diary.md` and propose a column per group of lines with the
  evidence („0% към DE…, сметка 703 → к.22 услуги по чл.21?“).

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

### 5. Build

```
python <skill-dir>/scripts/build.py "<work>/prodazhbi.documents.json" --out "<work>/prodazhbi_<period>.txt"
```

- **Errors**: the file is not written. Fix the cause (mapping, profile, a
  question to the user) and build again. Use `--skip-invalid` only when the user
  agrees to import the rest now, and list what was left out.
- **Warnings**: read each one; explain to the user those that matter (a VAT
  amount that is not 20% of the base, an accounting date outside the tax period,
  a duplicate document, a name over 30 characters cut).

### 6. Hand over

Tell the user, in Bulgarian and briefly: where the `.txt` is; how many documents
(by type, how many in cash); the totals per дневник column — these are the
numbers to check against the VAT return; every warning that needs their
attention; anything decided by default that they should confirm.

### 7. Keep the decisions

With the user's agreement, save or update `scheti-clients/<ЕИК>/profile.json`
and, for a non-AI source, the mapping (`scheti-clients/<ЕИК>/<name>.mapping.json`),
with dated notes on the decisions (columns, accounts, exceptions). Next month the
same file converts without questions.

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

## References — read what the step needs, not all of them

| when | read |
|------|------|
| writing a column mapping (not for AI Accounting exports) | `references/mapping-format.md` |
| a line that is not plainly 20% or 9%, or a question about a diary column | `references/sales-diary.md` |
| proposing accounts, folder, operation; document type codes | `references/accounts.md` |
| reading or saving a client profile; what a setting means | `references/profile-format.md` |
| writing the documents JSON yourself (PDFs, photos), or a field's exact meaning | `references/json-format.md` |
| explaining an import file or a rejection | `references/import-file.md` |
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
