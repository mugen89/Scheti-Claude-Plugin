---
name: razhodi
description: Converts purchase documents (покупки, разходи, получени фактури, доставчици, чуждестранни разходи) from Excel, CSV, TXT or another program's export — including the AI Accounting „Експорт Разходи“ and „Експорт Чуждестранни“ — into the import file for Счетоводство Плюс (Счетоводство+, BMScety V3.0 .txt in Windows-1251), with the accounting entries, the 4531 VAT and the дневник покупки. Use it whenever a Bulgarian accountant or bookkeeper wants purchases or expenses imported into Счетоводство Плюс, says things like „направи файл за импорт на покупките“, „конвертирай разходите“, „дневник покупки“, „пълен / частичен / без данъчен кредит“, asks about accounts like 401, 602, 601, 304, 4531, about foreign suppliers or invoices in USD, or attaches a list of supplier invoices to book — even if they never name the program. Also use it to check or explain an existing purchases import .txt. For sales use prihodi; for протоколи за самоначисляване use protokoli.
---

# Покупки → файл за импорт в Счетоводство Плюс

You turn a client's purchase documents into the `.txt` Счетоводство Плюс
imports: a header, the statement (Дт 6xx/3xx + 4531 / Кт 401), the дневник
покупки row and, for cash purchases, the payment statement — per document.

The file itself is written only by `scripts/build.py`. Its layout is a port of
the web application's engine and is checked against it byte for byte, so never
write or patch the `.txt` by hand. Your work is everything before it: reading an
unknown source, choosing accounts and VAT treatments with the user, checking.

**Talk to the user in Bulgarian**, in plain accounting language (сметка,
доставчик, данъчен кредит, дневник покупки, папка). Relay what the scripts
report, not their raw output.

## Scripts

All in `scripts/` next to this file — `<skill-dir>` below is this skill's base
directory, shown when the skill loads. Python 3.8+ (`python` or `python3`),
nothing to install (`.xls` needs `xlrd`, or save the file as `.xlsx`). Run them
with the full path; keep working files in the user's folder, never in the skill
folder.

| script | does |
|--------|------|
| `inspect_input.py <file>` | sheets, first rows with column letters, headers, per-column sums; recognises AI Accounting exports |
| `convert.py <file> [--mapping m.json] --out documents.json` | source → documents JSON; prints totals per treatment and every row it could not use |
| `build.py documents.json --out <file>.txt` | documents → the import file; prints the report, reads the file back to check it |
| `check_import.py <file>.txt [--documents] [--compare other.txt]` | explain or check any import file |

## Workflow

### 1. Look at the source

Run `inspect_input.py`.

- **AI Accounting „Експорт Разходи“ or „Експорт Чуждестранни“** (recognised by
  the script): `convert.py` reads it by itself, exactly as the web
  application's „Разходи“ / „Чуждестранни разходи“ lanes do — accounts,
  treatments (AB–AF), „без ДДС дневник“ (AG), operations, folder, cash. The
  company ЕИК is in B1. Its notes name rows whose credit columns do not match the
  amounts — those documents are left out until the export is fixed. Go straight
  to `convert.py` (step 4): no mapping and no reference are needed to read it.
- **Anything else**: write a column mapping (`references/mapping-format.md`).
  Find the header row, number/date/supplier/ДДС № columns, the amounts (one pair
  per VAT rate is common — use `line_sets`), the totals row to stop at.

A PDF or a photo of invoices has no table: read them yourself and write the
documents JSON directly (`references/json-format.md`), then continue at step 4.

### 2. The client

Find the company ЕИК (the export's B1, the file name, or ask). Look for
`scheti-clients/<ЕИК>/profile.json` in the user's working folder
(`references/profile-format.md`); use it and say what it brings. Otherwise
agree the setup in step 3.

### 3. Agree what is not in the source

An AI Accounting export already carries the accounts, treatments, folder,
operations and cash data — ask only what it leaves open (a profile setting such
as the accounting date, a treatment that looks wrong). For any other source, ask
**once**, all together, each with a proposed answer (`references/accounts.md`):

- payable account (401 or analytic) and expense accounts per kind of line;
- folder and operation code + name (≤30 characters, goes into the diary);
- cash account and cash operation code, if there are cash purchases;
- accounting date: the tax period (the converters' default for purchases) or the document date;
- **the ДДС третиране** of lines the source does not decide — read
  `references/purchases-diary.md` and propose per group of lines with the
  evidence („горива за лек автомобил → без право на ДК?“);
- **foreign suppliers**: by default their documents get only the header and the
  statement (gross, no 4531, no diary) — the VAT goes through протоколи
  (`protokoli` skill). How accountants pick дневник columns for suppliers
  outside Bulgaria is **not settled yet** (`references/open-questions.md`, item 1):
  keep the default, say so, and record what the user decides.

Never guess silently — a wrong treatment changes the VAT the client deducts.

### 4. Convert and compare with the source

```
python "<skill-dir>/scripts/convert.py" "<source>" [--mapping "<mapping>"] --out "<work>/pokupki.documents.json"
```

Compare the totals (base, VAT, total, per treatment) with the source's own totals
(the inspect sums, its totals row). Resolve or explain every note about a row
left out — a missing invoice is the worst outcome. Fix and convert again until
they agree.

### 5. Build

```
python "<skill-dir>/scripts/build.py" "<work>/pokupki.documents.json" --out "<work>/pokupki_<period>.txt"
```

- **Errors**: no file is written. Fix the cause and build again; `--skip-invalid`
  only with the user's agreement, listing what was left out.
- **Warnings**: explain those that matter — a credit note given with positive
  amounts (written negative), a document date after its tax period, duplicates,
  names cut to 30 characters, characters Windows-1251 lacks.

### 6. Hand over

In Bulgarian, briefly: where the `.txt` is; documents by type, how many in cash,
how many foreign (header + statement only), how many outside the diary; the
дневник покупки totals (к.9 без ДК, к.10/к.11 пълен ДК, к.12/к.13 частичен) —
to check against the VAT return; the warnings that need attention; anything
decided by default.

### 7. Keep the decisions

With the user's agreement save or update `scheti-clients/<ЕИК>/profile.json`
and the mapping, with dated notes on treatments and accounts, so next month's
file converts without questions.

## Good to know

- Supplier names are written in capitals (as the converters always did).
- The supplier is Bulgarian when its ДДС № is BG + 9/10/13 digits or the digits
  alone; an empty number counts as Bulgarian. Override per document with
  `"bulgarian": true/false`.
- Rounding: the statement is balanced on the payable; cents are spread over
  expense lines with more than 2 decimals, never more than 5 cents in all.
- Foreign-currency exports: the file books euro; whether the payable also gets
  the currency amount is the client's choice (`currency_marker`, see
  `references/purchases-diary.md`).
- `diary_rule`: AI Accounting exports use the AI lane's rule (set by the
  reader); everything else the licensed module's (VBA) rule — mixed documents
  differ between the two.
- Client data stays on the user's machine: do not upload sources or results.

## References — read what the step needs, not all of them

An AI Accounting export needs none of them to convert: run `convert.py` and
read its report. Then:

| when | read |
|------|------|
| a treatment to decide, explain or question; foreign suppliers; currency | `references/purchases-diary.md` |
| writing a column mapping (not for AI Accounting exports) | `references/mapping-format.md` |
| proposing accounts, folder, operation; document type codes | `references/accounts.md` |
| reading or saving a client profile; what a setting means (e.g. accounting date) | `references/profile-format.md` |
| writing the documents JSON yourself (PDFs, photos), or a field's exact meaning | `references/json-format.md` |
| explaining an import file or a rejection | `references/import-file.md` |
| foreign-supplier diary columns, or anything else not settled yet | `references/open-questions.md` |

You do not need the scripts' source. They are the web application's engine,
checked against it byte for byte, and `scheti_engine.py` alone is 2,300 lines —
reading it costs much of your context and tells you nothing the references and
the scripts' own output don't: every documents-JSON field is in
`json-format.md`, every mapping key in `mapping-format.md`, every setting in
`profile-format.md`. To see data rather than code, ask the scripts:
`inspect_input.py --from-row N --rows 3 --full` prints whole rows,
`convert.py … --show 3` the first documents as read, `build.py` and
`check_import.py --documents` what was written.
