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
| `build.py protokoli.documents.json --out protokoli.txt` | the import file, the report, a read-back check |
| `check_import.py <file>.txt` | explain or check any import file |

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

### 2. Agree what is not in the source

Ask **once**, all together, with proposals (`references/protocol-grounds.md`):

- **the last protocol number used** in the client's Счетоводство Плюс → 
  `settings.numbering.last_used` (numbering in file order, or `by_date: true`);
- **the ground** of each invoice: services (most foreign subscriptions,
  software, advertising, transport) → `services` (к.14/к.15, confirmed); goods
  from an EU supplier → `vop` (к.13/к.15). `convert.py` sets `services` only when
  the export says „Услуга“ on every line and notes the rest — the export's
  Стока/Услуга is often wrong (a subscription marked „Стока“), so decide by what
  was bought;
- **the right to credit**: full (default), partial, none, or no дневник-покупки
  row (`absent`);
- the protocol date (default: the invoice date), the folder, the operation
  (default 459 „Самоначислен ДДС“), the format version (V2.0 default).

Grounds other than `services` are not yet confirmed with an accepted file:
every such protocol builds with a warning — tell the user to look at the first
import. A Bulgarian supplier gets no protocol (skipped and listed); a чл.163а
protocol, where the supplier is Bulgarian, needs `"force": true`.

### 3. Convert, build, check

```
python "<skill-dir>/scripts/convert.py" "<source>" --as protocols --out "<work>/protokoli.documents.json"
python "<skill-dir>/scripts/build.py" "<work>/protokoli.documents.json" --out "<work>/protokoli_<period>.txt"
```

Put the agreed numbering, folder, ground and credit into the profile's
`protocols` settings (or the documents' `settings`) and build. Errors stop the
file (a missing number, folder, supplier ДДС №) — fix and build again.
Credit notes from a foreign supplier become protocols with a negative base;
say so.

### 4. Hand over

In Bulgarian: where the `.txt` is; the protocol numbers used (first–last) — the
client's next number is the last plus one; the totals in both diaries (к.9/к.10,
к.13–к.15 in sales; к.10/к.11 or к.12/к.13 or к.9 in purchases); the skipped
Bulgarian suppliers; every warning and default the accountant should confirm.

### 5. Keep the decisions

With the user's agreement update `scheti-clients/<ЕИК>/profile.json` →
`protocols` (folder, operation, version, credit) and add a dated note per
decided supplier („Anthropic, PBC → services, пълен ДК“), so next month's
protocols need no questions. Remind the user the last number changes every month.

## Good to know

- The tax is `base × rate / 100` rounded to the cent (rate default 20%), or the
  `tax` given. A base in another currency must be converted to euro first; the
  plugin has no exchange rates.
- Numbers are written with 10 digits (`893` → `0000000893`).
- The ordinary purchase of the same invoice (razhodi) is written for a foreign
  supplier as header + statement only — the VAT side is this protocol. How
  accountants choose дневник-покупки columns for foreign suppliers in general is
  still being collected (`references/open-questions.md`, item 1).
- Client data stays on the user's machine: do not upload sources or results.

## References — read what the step needs, not all of them

| when | read |
|------|------|
| grounds, credit, numbering, dates, version — almost every time | `references/protocol-grounds.md` |
| a list that is not an AI Accounting export or a purchases JSON | `references/mapping-format.md` |
| a protocol field's exact meaning (`supplier`, `invoice`, `force`…) | `references/json-format.md` |
| reading or saving the client profile; the protocols settings | `references/profile-format.md` |
| accounts other than 4531/4532 (e.g. no right to credit) | `references/accounts.md` |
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
