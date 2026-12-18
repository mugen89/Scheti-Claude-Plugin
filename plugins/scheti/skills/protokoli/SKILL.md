---
name: protokoli
description: Creates протоколи за самоначисляване на ДДС (чл.117 ЗДДС — протоколи по чл.82, ВОП, услуги от чуждестранни доставчици, чл.163а) as an import file for Счетоводство Плюс (Счетоводство+, BMScety .txt in Windows-1251), written in both дневник продажби and дневник покупки with the 4531/4532 statement. Use it whenever a Bulgarian accountant needs protocols for invoices from foreign suppliers (Google, Meta, Anthropic, OpenAI, EU transport or software companies, ВОП на стоки), says things like „направи протоколи“, „самоначисляване“, „протокол по чл.117“, „протоколи за чуждестранните фактури“, „к.14 / к.15“, or has an AI Accounting „Експорт Чуждестранни“ or a list of foreign invoices — even if they never name the program. Also use it to check or explain an existing protocols import file. For ordinary purchases use razhodi; for sales use prihodi.
---

# Протоколи за самоначисляване → файл за импорт в Счетоводство Плюс

A протокол is issued by the client when it must charge the VAT itself — on a
service or goods from a supplier outside Bulgaria. In the file it is one
document with a header, the statement Дт 4531 / Кт 4532 (the tax), a дневник
продажби row and, with a right to credit, a дневник покупки row.

The file is written only by `scripts/build.py`; its layout is the web
application's engine, checked byte for byte — including against a protocols file
Счетоводство Плюс accepted. Never write or patch the `.txt` by hand.

**Talk to the user in Bulgarian** (протокол, основание, данъчен кредит, дневник,
папка). Relay what the scripts report, not their raw output.

Every question is answered with да / не and carries your proposal; all
questions go together, once; the hand-over always shows the accounts table
and the operations table.
Read `references/interaction.md` once per conversation.

## Scripts

All in `scripts/` next to this file — `<skill-dir>` below is this skill's base
directory, shown when the skill loads. Python 3.8+ (`python` or `python3`),
nothing to install. Run them with the full path; keep working files in the
user's folder.

| script | does |
|--------|------|
| `inspect_input.py <file>` | what is in a source file; recognises AI Accounting exports |
| `convert.py <file> --as protocols --out protokoli.documents.json` | AI Accounting „Експорт Чуждестранни“ (or a purchases documents JSON) → one протокол per foreign invoice |
| `convert.py <file> --mapping m.json --out …` | any other list of invoices (a mapping with `"kind": "protocols"`) |
| `build.py protokoli.documents.json --last-protocol <№> --out protokoli.txt` | the import file, numbered on from the client's last protocol (asked for every file); the report, a read-back check |
| `check_import.py <file>.txt` | explain or check any import file; for protocols also the gaps and repeats in the numbers |
| `lookup.py ids\|vat\|rate …` | suppliers' numbers: format offline, validity in VIES; БНБ's exchange rate for a day (`references/online-checks.md`) |
| `partners.py propose\|apply …` | the number Счетоводство Плюс has for a supplier outside the EU, from its current report (step 3) |
| `review.py <file>.txt` | the review workbook of any import file — build.py writes it itself (`references/import-file.md`) |
| `insights.py <file>.txt` | the accounts and the operations the file books, and what is unusual — build.py prints them itself (`references/unusual.md`) |
| `operations.py list [текст]` / `propose <сметки>` | the program's operation codes; the usual code for an account, with its name (`references/operation-codes.md`) |
| `clients.py show <ЕИК>` | the client's records: profile, earlier import files and their accounts, Сметкоплан, feedback |
| `questions.py write\|read …` | many questions as an Excel to fill in (`references/interaction.md` §3) |
| `feedback.py add <entry>.json` | record the accountant's correction (`references/interaction.md` §7) |

## Workflow

### 1. The source

- **AI Accounting „Експорт Чуждестранни“**: `convert.py <export> --as protocols`.
  The base is each invoice's total in euro (column AI — the export's own
  conversion), the comment „ф. <invoice number>“.
- **Purchases already converted with razhodi**: `convert.py pokupki.documents.json
  --as protocols` — the foreign-supplier documents of that file become protocols.
- **Any other list of foreign invoices**: run `inspect_input.py`, then write a
  mapping with `"kind": "protocols"` (`references/mapping-format.md`):
  `invoice.number`, `date`, `supplier.name`, `supplier.vat`, `base` (in euro),
  optionally `ground`, `credit` (a `map` on a column such as the country or the
  description sets the ground per row).

**The client.** Find the company ЕИК (the export, the file name, or ask).
Run `clients.py show <ЕИК> --root "<work>/scheti-clients"` (`<work>`: the
user's working folder). It shows the profile (`references/profile-format.md`),
the earlier import files and the accounts they booked, the Сметкоплан and the
feedback recorded for the client. Reuse what is settled and say so in one line.
With no Сметкоплан, ask once whether the accountant can give it — `klienti`
keeps it, and from then on every account is checked against it. For a long
history, the sub-agent `scheti:client-keeper` gives a short brief
(`references/interaction.md` §6, §8). Never take another client's settings
unless the accountant names the client.

### 2. Agree what is not in the source

Ask **once**, all together, as да / не questions with proposals
(`references/protocol-grounds.md`; more than five — the questionnaire workbook,
`references/interaction.md` §3):

- **the last protocol number** in the client's Счетоводство Плюс — **for
  every file, before building**, even when the client is known: the protocols
  must go on from it with no gap or repeat, and the accountant may have made
  protocols by hand since the last file. Never take it from the profile, the
  history or an earlier conversation. It goes to `build.py --last-protocol`
  (`0` when the client has none yet); the order is the file's, or the protocol
  dates' with `settings.numbering.by_date: true`;
- **the ground** of each invoice: services (most foreign subscriptions,
  software, advertising, transport between EU states) → `services` (к.14/к.15,
  confirmed); goods from an EU supplier → `vop` (к.13/к.15). `convert.py` sets
  `services` only when the export says „Услуга“ on every line and notes the
  rest — the export's Стока/Услуга is often wrong (a subscription marked
  „Стока“), so decide by what was bought. Goods transport to or from outside the
  EU is 0% (чл.30), and its protocol is not settled
  (`references/open-questions.md`, item 2);
- **the supplier's number**: its VAT number with the country prefix; a supplier
  outside the EU with none gets the client's substitute number, taken from the
  current export of the program's report „Асоциирани ИН по ЗДДС към подсметки“
  — ask for it every time, never from memory (step 3;
  `references/general-truths.md` §4). `lookup.py ids --documents` checks the
  formats offline; offer `lookup.py vat` (VIES) and run it when the user agrees.
  A number ending in `-EX` is a small-enterprise supplier that charges no VAT —
  ask (`references/open-questions.md`, item 2);
- **the right to credit**: full (default), partial, none, or no дневник-покупки
  row (`absent`);
- the protocol date: the invoice's, never earlier. For the invoices of an
  earlier month the office's rule is the last day of the previous month,
  numbered by date, so the numbers follow the dates in Счетоводство Плюс
  (`earlier_date`, `numbering.by_date` — `references/protocol-grounds.md`).
  Propose the dates for the month being worked on and confirm them for every
  file;
- the folder, the operation (default 459 „Самоначислен ДДС“), the format
  version (V2.0 default);
- the diary text (к.8, ≤30 characters — it goes to НАП as written): the
  default „Самоначислен ДДС“, or a short description per protocol such as
  „ДДС чл.82 - AI Anthropic“ (`references/operation-codes.md` §3).

Grounds other than `services` are not yet confirmed with an accepted file:
every such protocol builds with a warning — tell the user to look at the first
import. A Bulgarian supplier gets no protocol (skipped and listed); a чл.163а
protocol, where the supplier is Bulgarian, needs `"force": true`.

### 3. Convert, build, check

```
python "<skill-dir>/scripts/convert.py" "<source>" --as protocols --out "<work>/protokoli.documents.json"
python "<skill-dir>/scripts/partners.py" propose "<work>/protokoli.documents.json" --report "<справката>" --out "<work>/nomera.json"
python "<skill-dir>/scripts/partners.py" apply "<work>/nomera.json" "<work>/protokoli.documents.json" --accept намерен 4 7 --set 5=<номер> --remember
python "<skill-dir>/scripts/build.py" "<work>/protokoli.documents.json" --last-protocol "<the last number, asked now>" --out "<work>/protokoli_<period>.txt" --clients "<work>/scheti-clients"
```

`partners.py` is for suppliers the program would not know: no number, or one
that is neither Bulgarian nor an EU VAT number (an EIN, a Chinese code).
`propose` looks them up by name in the report and changes nothing; show its
tables, ask its questions — one да for all that are „намерен“, one for each
other — and `apply` the accepted ones. When the invoices' numbers were settled
in razhodi, give it the same `nomera.json`.

Put the agreed folder, ground and credit into the documents' `settings` (or
the profile's `protocols` settings) and build — the last protocol number only
on the command line. Errors stop the file (no `--last-protocol`, a missing
folder, a supplier ДДС №) — fix and build again.
Credit notes from a foreign supplier become protocols with a negative base;
say so.

- **After the report** `build.py` prints:
  - the accounts table („Сметки във файла“) and the operations table
    („Операции във файла“: codes, their names, the diary texts);
  - „Необичайно“ (`references/unusual.md`).

  It also writes the review workbook `<file>_pregled.xlsx` beside the `.txt`
  (the client's rows, the file field by field with „%“ for an empty field, the
  accounts), and records the file in the client's history.

### 4. Review what is unusual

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

### 5. Hand over

Follow `references/interaction.md` §5, in Bulgarian and briefly:
1. where the `.txt` and the review workbook `<file>_pregled.xlsx` are;
2. the protocol numbers used (first–last), as `build.py` printed them; the
   skipped Bulgarian suppliers;
3. the totals in both diaries (к.9/к.10, к.13–к.15 in sales; к.10/к.11 or
   к.12/к.13 or к.9 in purchases);
4. **the accounts table** and **the operations table** as `build.py` printed
   them; where the diary text only repeats the code's name, suggest a short
   description (`references/operation-codes.md` §3), unless the client decided;
5. what is unusual, as numbered да / не questions — or „Необичайно: нищо“;
6. anything decided by default, to confirm;
7. „Ако нещо не е наред — кажете кой документ и какво.“

### 6. Keep the decisions

With the user's agreement update `scheti-clients/<ЕИК>/profile.json` →
`protocols` (folder, operation, version, credit) and add a dated note per
decided supplier („Anthropic, PBC → services, пълен ДК“), so next month's
protocols need no other questions. Never keep the last protocol number: the
next file asks for it again.

When the accountant says something is wrong — now or in a later conversation —
ask what, the right treatment, why, and for whom it holds; fix it; record it
with `feedback.py add` (`references/interaction.md` §7).

## Good to know

- The tax is `base × rate / 100` rounded to the cent (rate default 20%), or the
  `tax` given. A base in another currency is converted to euro first: amount ÷
  БНБ's rate in force on the protocol's date (`lookup.py rate USD
  <date>:<amount>`). Say the rate and the table's date. The AI Accounting
  export already has the euro (column AI).
- Numbers are written with 10 digits (`893` → `0000000893`).
- The ordinary purchase of the same invoice (razhodi) is written for a foreign
  supplier as header + statement only — the VAT side is this protocol, which is
  also the law's baseline. Imports, invoices carrying another country's VAT and
  foreign suppliers registered in Bulgaria are not settled yet
  (`references/open-questions.md`, item 1).
- Client data stays on the user's machine: do not upload sources or results.

- **The other skills**:
  - banka — the bank statement, after the month's invoices;
  - statii — a мемориален ордер (вид 800), outside the дневници;
  - eik-check — only check the partners of a file;
  - valuta — convert amounts between currencies;
  - klienti — the clients worked with, and their Сметкоплан;
  - obratna-vrazka — export the feedback for the developer;
  - pomosht — the list of skills.
## References — read what the step needs, not all of them

| when | read |
|------|------|
| grounds, credit, numbering, dates, version — almost every time | `references/protocol-grounds.md` |
| what a diary column holds (sales к.13–к.16, purchases к.9–к.13) | `references/sales-diary.md`, `references/purchases-diary.md` |
| the supplier's number (15 nines, EU VAT formats); accounts by group or currency | `references/general-truths.md` |
| checking a supplier's number in VIES; an exchange rate | `references/online-checks.md` |
| talking with the accountant: questions, the questionnaire, the hand-over, feedback | `references/interaction.md` |
| what to flag before the hand-over | `references/unusual.md` |
| a list that is not an AI Accounting export or a purchases JSON | `references/mapping-format.md` |
| a protocol field's exact meaning (`supplier`, `invoice`, `force`…) | `references/json-format.md` |
| reading or saving the client profile; the protocols settings | `references/profile-format.md` |
| accounts other than 4531/4532 (e.g. no right to credit) | `references/accounts.md` |
| the operation code for an account; the diary text (к.8, goes to НАП) | `references/operation-codes.md` |
| explaining an import file or a rejection | `references/import-file.md` |
| anything not settled yet | `references/open-questions.md` |

You do not need the scripts' source. They are the web application's engine,
checked against it byte for byte, and `scheti_engine.py` alone is 2,300 lines —
reading it costs much of your context and tells you nothing the references and
the scripts' own output don't: every documents-JSON field is in
`json-format.md`, every mapping key in `mapping-format.md`, every setting in
`profile-format.md`. To see data rather than code, ask the scripts:
`inspect_input.py --from-row N --rows 3 --full` prints whole rows,
`convert.py … --show 3` the first documents as read, `build.py` and
`check_import.py --documents` what was written.
