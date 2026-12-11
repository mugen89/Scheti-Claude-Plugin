---
name: eik-check
description: Checks the counterparties of a client's file — ЕИК, БУЛСТАТ and ДДС номера of customers and suppliers in an Excel, CSV or TXT table, a documents JSON or a Счетоводство Плюс import .txt — and returns an Excel workbook with the result for each partner. Offline it checks the format and the check digit (ЕИК, ЕГН, ЛНЧ, EU VAT formats, the 15 nines), one number under two names and one name under two numbers; online, with the accountant's agreement, whether each VAT number is valid in VIES and the name and address VIES gives. Use it whenever an accountant only wants to verify partners, says things like „провери контрагентите“, „провери ЕИК-тата“, „валидни ли са ДДС номерата“, „регистрирани ли са по ДДС“, „провери във VIES“, or sends a list of clients or suppliers just to check — even without naming the plugin. To convert sales, purchases or протоколи use prihodi, razhodi or protokoli, which check the numbers along the way.
---

# Проверка на контрагенти → Excel

The accountant is not sure about the partners in a file and wants them
checked, not converted. You find the number and name columns, check every
partner, and hand over a workbook with the result. Nothing is converted, and
the client's file is never changed.

**Talk to the user in Bulgarian**, briefly (`references/interaction.md`).

## Scripts

All in `scripts/` next to this file — `<skill-dir>` below is this skill's base
directory, shown when the skill loads. Python 3.8+, nothing to install. Run
them with the full path, and write results into the user's folder.

| script | does |
|--------|------|
| `inspect_input.py <file>` | sheets, first rows with column letters, headers — to find the number and name columns |
| `lookup.py ids --table <file> --vat-col F [--eik-col G] [--name-col E] [--sheet S]… [--first-row N] [--last-row N] --excel <out>.xlsx` | every partner offline: kind of number, format, check digit, collisions |
| `lookup.py vat …same options… --excel <out>.xlsx` | the same, plus VIES (online): valid or not, the name and address VIES gives |
| `lookup.py ids\|vat --documents <file>` | the partners of a documents JSON or of an import `.txt` |
| `convert.py <AI Accounting export> --out <work>/x.documents.json` | an AI Accounting export → documents, whose partners `--documents` then checks |

## Workflow

### 1. Find the columns

Run `inspect_input.py`. Find:
- the sheet or sheets with the partners;
- the header row and the first and last data row — stop before a totals row;
- the column with the VAT number („ДДС №“, „VAT“, „ИН по ЗДДС“);
- the column with the ЕИК / БУЛСТАТ if it is separate (used where the VAT
  number is empty);
- the name column.

Several sheets with the same columns: repeat `--sheet`, and the rows read „BG!12“.
Sheets with different columns: run each separately.

Other kinds of input:
- **An AI Accounting export**: run `convert.py` first, then `--documents` on the
  documents JSON. Its rows then say „ред 12“ or „редове 12–14“.
- **A Счетоводство Плюс import file** (`.txt`): `--documents <file>.txt` reads
  the partners from the documents' header rows.
- **Numbers in the message**: give them directly, `lookup.py ids BG… DE…`.

### 2. Check offline

```
python <skill-dir>/scripts/lookup.py ids --table "<file>" --vat-col F --eik-col G --name-col E --excel "<work>/proverka_<name>.xlsx"
```

The offline check finds:
- wrong check digits and wrong formats;
- GR used instead of EL;
- rows with no number;
- one number under two names, and one name under two numbers;
- an ЕИК without BG;
- personal numbers (ЕГН / ЛНЧ — private persons). These are never sent
  anywhere.

### 3. Check online (VIES) — when agreed

VIES says whether a VAT number is valid **now** — not on the invoice date. For a
Bulgarian number it means registered under ЗДДС; for a foreign one, valid for
trade within the EU. Only the number is sent; never a name, never an ЕГН.

- If the request already asks for it („регистрирани ли са по ДДС“, „провери
  във VIES“), that is the agreement. Otherwise ask once: „Да проверя ли ДДС
  номерата във VIES? Изпраща се само номерът.“
- Run `lookup.py vat` with the same options and the same `--excel` path. It
  writes the workbook again, now with the VIES columns. The number of
  requests is capped at 100 (`--max N` for more). VIES needs about a second
  per number: tell the accountant how long a long list will take.
- No connection: say so and hand over the offline result. The fallback is in
  `references/online-checks.md` §1.

### 4. Hand over

In Bulgarian, short (`references/interaction.md` §1):
- where the workbook is. Its sheets:
  - **Проверка** — one row per partner: the number, the name, where in the
    file, the kind, the offline result, VIES (valid / invalid / not checked),
    the name and address in VIES, whether the names match, a finansi.bg link;
  - **Внимание** — the collisions;
  - **Бележки** — what each check proves;
- the counts: how many partners, how many with problems, how many valid or
  invalid in VIES;
- the problems themselves, one line each: wrong check digits, invalid
  numbers, names that differ from VIES, collisions;
- what VIES does not prove:
  - valid now, not on the invoice date;
  - a Bulgarian number with a correct check digit that is invalid in VIES
    belongs to a company not registered under ЗДДС, or deregistered;
  - some countries (Germany) give no name.

For a Bulgarian company's VAT registration history (registered from when,
deregistered), a person opens finansi.bg or papagal.bg. The workbook has the
links, but the sites do not allow automated checks
(`references/online-checks.md`).

## Good to know

- An ЕИК in a number cell has lost its leading zeros. The workbook says so for
  numbers shorter than 9 digits.
- The workbook is the result: do not change the client's file. If the
  accountant wants corrections, list which numbers to fix and why.
- A client folder (`scheti-clients/`) is not needed for a check. A check
  changes no client records.
- If the accountant says a result is wrong, ask and record it
  (`references/interaction.md` §7).
- Converting the same file afterwards: prihodi (sales), razhodi (purchases),
  protokoli (протоколи) — they run the offline check themselves.

## References

| when | read |
|------|------|
| what each check proves; VIES statuses; finansi.bg and papagal.bg; when there is no connection | `references/online-checks.md` |
| the 15 nines, physical persons, EU VAT formats, EL for Greece | `references/general-truths.md` §4–6 |
| how to ask and hand over | `references/interaction.md` |
