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

Every question is answered with да / не and carries your proposal; all
questions go together, once; the hand-over always shows the accounts table
and the operations table.
Read `references/interaction.md` once per conversation.

## Scripts

All in `scripts/` next to this file — `<skill-dir>` below is this skill's base
directory, shown when the skill loads. Python 3.8+ (`python` or `python3`),
nothing to install. Run them with the full path; keep working files in the
user's folder, never in the skill folder.

| script | does |
|--------|------|
| `inspect_input.py <file>` | sheets, first rows with column letters, headers, per-column sums; recognises AI Accounting exports |
| `convert.py <file> [--mapping m.json] --out documents.json` | source → documents JSON; prints totals per treatment and every row it could not use |
| `build.py documents.json --out <file>.txt` | documents → the import file; prints the report, reads the file back to check it |
| `check_import.py <file>.txt [--documents] [--compare other.txt]` | explain or check any import file |
| `lookup.py ids\|vat\|rate …` | partners' numbers: format and check digit offline, validity in VIES; БНБ's exchange rate for a day (`references/online-checks.md`) |
| `partners.py propose\|apply …` | the number Счетоводство Плюс has for a supplier outside the EU, from its current report (step 4) |
| `review.py <file>.txt` | the review workbook of any import file — build.py writes it itself (`references/import-file.md`) |
| `insights.py <file>.txt` | the accounts and the operations the file books, and what is unusual — build.py prints them itself (`references/unusual.md`) |
| `operations.py list [текст]` / `propose <сметки>` | the program's operation codes; the usual code for an account, with its name (`references/operation-codes.md`) |
| `clients.py show <ЕИК>` | the client's records: profile, earlier import files and their accounts, Сметкоплан, feedback |
| `questions.py write\|read …` | many questions as an Excel to fill in (`references/interaction.md` §3) |
| `feedback.py add <entry>.json` | record the accountant's correction (`references/interaction.md` §7) |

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
**Check the buyer on every invoice**: it must be the client — its name and ЕИК
under „Получател“ / „Купувач“. An invoice issued to a natural person or to
another firm (a shop's invoice to an employee) does not go into the client's
file: leave it out, list it, and ask (F-0002, the QA, 18.12.2026). For a cash
payment look at the receipt too (step 3).

### 2. The client

Find the company ЕИК (the export's B1, the file name, or ask). Run `clients.py show <ЕИК> --root "<work>/scheti-clients"` (`<work>`: the
user's working folder). It shows the profile (`references/profile-format.md`),
the earlier import files and the accounts they booked, the Сметкоплан and the
feedback recorded for the client. Reuse what is settled and say so in one line.
With no Сметкоплан, ask once whether the accountant can give it — `klienti`
keeps it, and from then on every account is checked against it. For a long
history, the sub-agent `scheti:client-keeper` gives a short brief
(`references/interaction.md` §6, §8). Never take another client's settings
unless the accountant names the client.
Otherwise agree the setup in step 3.

### 3. Agree what is not in the source

An AI Accounting export already carries the accounts, treatments, folder,
operations and cash data — ask only what it leaves open (a profile setting such
as the accounting date, a treatment that looks wrong). For any other source, ask
**once**, all together, each as a да / не question with a proposed answer
(`references/accounts.md`; more than five — the questionnaire workbook,
`references/interaction.md` §3):

- payable account (401 or analytic) and expense accounts per kind of line —
  and per supplier group (Bulgaria, the EU, outside the EU) and per currency,
  which accountants keep apart (`references/general-truths.md`);
- the folder; the operation code, proposed by the expense account with the
  program's name (`operations.py propose`); the diary text (к.8, ≤30
  characters — it goes to НАП as written): one text, or a short description
  per document (`references/operation-codes.md`);
- cash account and cash operation code, if there are cash purchases. **Paid in
  cash only when the receipt shows it** (the касова бележка says „в брой“): an
  invoice that says „в брой“ but was paid by card (a POS slip, „карта“ on the
  receipt) gets no cash статия — the payment goes through the bank. Ask when
  only the invoice is given (F-0006, the QA, 18.12.2026). A РКО paid straight
  from the cash is booked against 5011 itself (`payable`), without a payment
  статия;
- accounting date: the tax period (the converters' default for purchases) or the document date;
- **the ДДС третиране** of lines the source does not decide — read
  `references/purchases-diary.md` and propose per group of lines with the
  evidence („горива за лек автомобил → без право на ДК?“);
- **foreign suppliers**: by default their documents get only the header and the
  statement (gross, no 4531, no diary) — the VAT goes through протоколи
  (`protokoli` skill) or the customs document. That is also the law's baseline
  (`references/purchases-diary.md` §6). Imports, invoices carrying another
  country's VAT and foreign suppliers registered in Bulgaria are **not settled
  yet** (`references/open-questions.md`, item 1): keep the default, say so, and
  record what the user decides. A supplier outside the EU is in the program
  under a number of its own: ask now for the current export of the report
  „Асоциирани ИН по ЗДДС към подсметки“ — for every file, never from memory
  (step 4; `references/general-truths.md` §4).
  A source with Bulgarian and foreign suppliers becomes two purchase files
  (`references/general-truths.md` §8).

Never guess silently — a wrong treatment changes the VAT the client deducts.
A document whose VAT is 20%, 9% or 0% of its base gets one treatment
throughout. VAT that fits none of these means mixed treatments (a part without
VAT, two rates) or a wrong amount: build the parts from the source's rows if it
has them, otherwise ask — an office enters such a document by hand
(`references/general-truths.md` §10; `build.py` asks it as U-13).

### 4. Convert and compare with the source

```
python "<skill-dir>/scripts/convert.py" "<source>" [--mapping "<mapping>"] --out "<work>/pokupki.documents.json"
```

Compare the totals (base, VAT, total, per treatment) with the source's own totals
(the inspect sums, its totals row). Resolve or explain every note about a row
left out — a missing invoice is the worst outcome. Fix and convert again until
they agree.

**Suppliers the program would not know**: no number, or one that is neither
Bulgarian nor an EU VAT number — an American EIN, a Chinese code, nine digits
that are no ЕИК. Left so, the supplier is opened a second time, and one with
nine digits or no number is booked as Bulgarian, with a row in the дневник.
With the current report:

```
python "<skill-dir>/scripts/partners.py" propose "<work>/pokupki.documents.json" --report "<справката>" --out "<work>/nomera.json"
python "<skill-dir>/scripts/partners.py" apply "<work>/nomera.json" "<work>/pokupki.documents.json" --accept намерен 4 7 --set 5=<номер> --remember
```

`propose` changes nothing. Show its tables and ask its questions: one да for all
that are „намерен“, one for each that is „вероятен“ or „нов“. `apply` writes the
accepted numbers; `--remember` keeps the names that differ, never the numbers.
When the same invoices get протоколи, give both documents files to both
commands.

### 5. Build

```
python "<skill-dir>/scripts/build.py" "<work>/pokupki.documents.json" --out "<work>/pokupki_<period>.txt" --clients "<work>/scheti-clients"
```

- **Errors**: no file is written. Fix the cause and build again; `--skip-invalid`
  only with the user's agreement, listing what was left out. A Bulgarian
  supplier's invoice number with letters is an error: Счетоводство Плюс refuses
  it. Ask for the 10-digit number on the invoice itself, or leave the document
  to be entered by hand.
- **Warnings**: explain those that matter — a credit note given with positive
  amounts (written negative), a document date after its tax period, duplicates,
  names cut to 30 characters, characters Windows-1251 lacks.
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
2. documents by type, how many in cash, how many foreign (header + statement
   only), how many outside the diary;
3. the дневник покупки totals (к.9 без ДК, к.10/к.11 пълен ДК, к.12/к.13
   частичен) — to check against the VAT return;
4. **the accounts table** and **the operations table** as `build.py` printed
   them; where the diary text only repeats the code's name, suggest a short
   description (`references/operation-codes.md` §3), unless the client decided;
5. what is unusual, as numbered да / не questions — or „Необичайно: нищо“;
6. anything decided by default, to confirm;
7. „Ако нещо не е наред — кажете кой документ и какво.“

### 8. Keep the decisions

With the user's agreement save or update `scheti-clients/<ЕИК>/profile.json`
and the mapping, with dated notes on treatments and accounts, so next month's
file converts without questions.

When the accountant says something is wrong — now or in a later conversation —
ask what, the right treatment, why, and for whom it holds; fix it; record it
with `feedback.py add` (`references/interaction.md` §7).

## Good to know

- Supplier names are written in capitals (as the converters always did).
- The supplier is Bulgarian when its ДДС № is BG + 9/10/13 digits or the digits
  alone; an empty number counts as Bulgarian. Override per document with
  `"bulgarian": true/false`.
- Rounding: the statement is balanced on the payable; cents are spread over
  expense lines with more than 2 decimals, never more than 5 cents in all.
- Foreign-currency exports: the file books euro; whether the payable also gets
  the currency amount is the client's choice (`currency_marker`, see
  `references/purchases-diary.md`). A source with the amounts only in the
  currency: euro = amount ÷ БНБ's rate in force on the document date
  (`lookup.py rate USD <date>:<amount>`). Say the rate and the table's date.
- **Suppliers' numbers**:
  - `lookup.py ids --documents <file>` checks every supplier's number without
    the internet: format, check digit, one number under two names.
  - A Bulgarian supplier who charges VAT must be registered under ЗДДС, or the
    client gets no tax credit (ЗДДС чл.69). Offer `lookup.py vat` (VIES), and
    run it when the user agrees.
  - Report what comes back; never change a treatment because of it alone
    (`references/online-checks.md`).
- `diary_rule`: AI Accounting exports use the AI lane's rule (set by the
  reader); everything else the licensed module's (VBA) rule — mixed documents
  differ between the two.
- Client data stays on the user's machine: do not upload sources or results.

- **The other skills**:
  - banka — the bank statement: payments that close these invoices;
  - statii — a мемориален ордер (вид 800), outside the дневници;
  - eik-check — only check the partners of a file;
  - valuta — convert amounts between currencies;
  - klienti — the clients worked with, and their Сметкоплан;
  - obratna-vrazka — export the feedback for the developer;
  - pomosht — the list of skills.
## References — read what the step needs, not all of them

An AI Accounting export needs none of them to convert: run `convert.py` and
read its report. Then:

| when | read |
|------|------|
| a treatment to decide, explain or question; foreign suppliers; currency; a document code or a period | `references/purchases-diary.md` |
| accounts by supplier group or currency; a partner's number (15 nines, физически лица, EU VAT formats); cash or bank; sub-account letters | `references/general-truths.md` |
| writing a column mapping (not for AI Accounting exports) | `references/mapping-format.md` |
| proposing accounts, folder, operation; document type codes | `references/accounts.md` |
| the operation code for an account; the diary text (к.8, goes to НАП) | `references/operation-codes.md` |
| reading or saving a client profile; what a setting means (e.g. accounting date) | `references/profile-format.md` |
| writing the documents JSON yourself (PDFs, photos), or a field's exact meaning | `references/json-format.md` |
| explaining an import file or a rejection | `references/import-file.md` |
| checking a supplier's number (VIES, finansi.bg, papagal.bg); an exchange rate | `references/online-checks.md` |
| talking with the accountant: questions, the questionnaire, the hand-over, feedback | `references/interaction.md` |
| what to flag before the hand-over | `references/unusual.md` |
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
