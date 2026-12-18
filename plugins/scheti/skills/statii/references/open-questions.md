# Open questions — decisions that belong to the accountant

Known gaps. When a conversion touches one, say so to the user in plain words,
apply the default below, and record the accountant's answer in the client
profile's `notes` (with the date). Never present a default from this page as
settled law.

## Contents
1. Foreign suppliers in дневник покупки
2. Protocol grounds other than services
3. Mixed treatments in one purchase document
4. Sales — a document with lines of different signs
5. Sales in a foreign currency
6. The ledger column labels
7. International transport and the AI Accounting column AH
8. Tax for personal use — к.16
9. Purchases к.14 and к.15
10. Leva in 2026 periods
11. OSS and deferred import VAT
12. Counterparty numbers, individuals, sub-account types, payments
13. Exchange rates and online checks

## 1. Foreign suppliers in дневник покупки — the criteria are not collected yet

The plugin, like the web application, writes a document from a supplier that is
not Bulgarian (by its ДДС №: not BG + 9/10/13 digits) as **header + statement
only** — gross amounts on the expense accounts, no 4531, no дневник-покупки row
(`settings.foreign_header_only: true`). The VAT side comes from a протокол за
самоначисляване (the `protokoli` skill) or the customs document. That is also
the law's baseline: the ledger takes the протокол or the customs document, not
the supplier's invoice (`purchases-diary.md` §6).

Not confirmed by the accountants yet:

- imports — the customs document's counterparty, and whether the plugin
  should write it;
- invoices carrying another country's VAT (a hotel, fuel or a fee abroad);
- foreign suppliers registered for VAT in Bulgaria that charge Bulgarian VAT.

Until then:

- keep the default and tell the user that the foreign documents carry no
  diary data in this file;
- if the accountant wants a foreign document in the diary, set
  `"bulgarian": true` on it (or `foreign_header_only: false`) **and** its
  treatment explicitly, after they confirm the column;
- write down every answer they give (which supplier / kind of supply → which
  treatment or column) in the profile's notes — these become the criteria.

## 2. Protocol grounds other than services

Only `services` (услуги от доставчик извън страната, чл.82, ал.2, т.3) is
confirmed by a file Счетоводство Плюс accepted. `vop`, `install`,
`gas-electricity`, `163a-01/02` and `personal-use` use the engine's inferred
columns; the build warns on every such document. Ask the accountant to confirm
the first import.

- `install` rests on чл.82, ал.2, т.2, repealed from 1 January 2026. Use it
  only for earlier supplies, and ask how later ones are treated.
- Goods transport to or from a country outside the EU is 0% (чл.30). Whether
  its протокол is written at 0% is not confirmed. Give `vat_rate: 0` only on
  the accountant's word.
- A supplier registered in Bulgaria for the EU small-enterprise scheme (since
  2026) gets no протокол. How its invoice is recorded is not confirmed.

## 3. Mixed treatments in one purchase document

With `diary_rule: vba` (default) the rules are the licensed module's (VBA).
With `diary_rule: ai` a document mixing treatments becomes „различна основа“
(ДДС вид 3, STTV 9) — the AI lane's placeholder until confirmed samples exist.

An amount outside VAT on an invoice (a donation, a third party's fee) is a line
with `treatment: not-in-diary` in the same document — one statement, one
партида of the supplier. A second statement on the supplier's account opens a
new партида (tested by the office). With full-credit lines beside it, the
office's tested diary row is ДДС вид 1, „различна основа“ T, STTV 0; the
licensed module's rules write ДДС вид 0, STTV 9 — same amounts. Tell the user
when a file has such a document.

`insights.py` U-12 asks about every purchase with and without credit in one
document. In a real month an office entered such invoices by hand: only a part
of each needed VAT treatment (the user, 14.12.2026). A source with rows
(amounts and accounts, as AI Accounting's) carries the parts; a source with
totals only shows them as VAT that is not 0%, 9% or 20% of the base (U-13,
`general-truths.md` §10).

## 4. Sales — a document with lines of different signs

An invoice that deducts an advance (positive and negative lines) is refused:
the converters write all amounts of a sale with one sign. Ask how the client
books it (a separate credit note, or a different statement).

## 5. Sales in a foreign currency

AI Accounting sales exports are in euro. The web application can add the
amount in the client's currency on 411 („Клиент във валута“): euro total × the
rate of the document date, to the cent. The plugin writes a currency amount
only when the documents give it (`settings.receivable_currency_code`). With the
user's agreement, `scripts/lookup.py rate <CUR> <date>:<euro> --from-eur` gives
it the web application's way (`online-checks.md` §6). Put it into the
document's `currency` (`json-format.md`).

## 6. The ledger column labels

The column headings in `sales-diary.md` and `purchases-diary.md` are the
current legal ones. Счетоводство Плюс's field names are older (DO_7 for the 9%
column, „чл.82, ал.2–4“ for ал.2–6), and the program reads positions, not
names. If the accountant's form numbers the columns differently, trust the
position and ask.

## 7. International transport and the AI Accounting column AH

By the law, international transport at 0% is к.19 (глава трета: чл.29–31), and
к.21 holds only чл.140, 146 and 173. The AI Accounting „Продажби“ export
labels its column AH „международен транспорт 0% (чл.140/146/173)“, and the
reader writes it to к.21, as the web application does.

When `convert.py` reports amounts under `0-art140` (к.21) for such an export,
tell the user, and ask whether they belong in к.19. For other sources, choose
`0-export` (к.19) for international transport.

## 8. Tax for personal use — к.16

ППЗДДС чл.113а puts the tax on goods and services used for personal needs in
к.16, tax only. The plugin has two ways to write it, and neither is confirmed:

- the `protokoli` ground `personal-use` writes base and tax in к.11 / к.12, as
  the web application does;
- the sales category `tax-16` writes the tax in к.16, with ДДС вид 4 and вид
  статия 10.

Tell the user which one you used, and ask the accountant.

## 9. Purchases к.14 and к.15

The plugin writes neither column:

- к.14 is the annual adjustment of partial credit;
- к.15 is the intermediary's purchase in a triangular operation.

Such documents are entered by hand in Счетоводство Плюс. Say so when a source
has one.

## 10. Leva in 2026 periods

From 2026 the ledgers are in euro. A document in leva entered in a 2026 period
is converted: base and VAT each ÷ 1.95583, rounded to the cent. The plugin does
not convert. Ask the user to give euro amounts, or to confirm the conversion
before you make it.

## 11. OSS and deferred import VAT

- **OSS** (the EU special schemes, чл.154, 156, 157а): a client in them records
  the sales report on one line (code 81, к.23), and the invoices for those
  supplies stay out of the ledger (ППЗДДС чл.113, ал.19). The plugin does not
  recognise OSS sales by itself. Ask when a client sells to consumers in other
  EU states.
- **Deferred import VAT** (чл.167а, Приложение № 3): the протокол has к.8а code
  03, with the base in к.11 and the tax in к.12 (ППЗДДС чл.49а). The plugin has
  no ground for it.

## 12. Counterparty numbers, individuals, sub-account types, payments

The rules are in `general-truths.md`. These details are not settled yet:

- **numbers outside the EU**: the scheme is the client's and the numbers come
  from the program's current report „Асоциирани ИН по ЗДДС към подсметки“
  (`general-truths.md` §4). The plugin has no reader for the report yet: read
  it with `inspect_input.py`, propose, and let the user confirm every number.
  Never invent a scheme;
- **individuals**: the number of the shared „Физически лица“ sub-account, and
  whether purchases from individuals go into the ledger (к.9);
- **sub-account types**:
  - as a rule a partner's sub-account has its account's type
    (`general-truths.md` §7): ask the type once per account of the client;
    which partners are kept otherwise comes from the client's партиди;
  - which currency type the office uses (`PV`, `PU`, `PW`…);
  - whether the currency code follows the letters as the unit of measure;
- **accounts per group and per currency**: whether the office has standard
  numbers, or each client its own. Ask per client;
- **card payments**: cash or bank;
- **cash limit**: whether to flag cash payments above the legal limit;
- **Northern Ireland** (`XI`): whether goods to an XI number are ВОД (к.20).

## 13. Exchange rates and online checks

The defaults (`online-checks.md`), the web application's:

- **The rate.** A document takes БНБ's table in force on its date — the day's,
  or the working day's before. The euro amount is the amount ÷ the rate, to the
  cent.
- **VIES.** An answer is evidence for the accountant. It is never applied on
  its own.

Decided by the office (2026-12-11):

- **Bulgarian holidays.** On these days the ECB fixes a rate but БНБ publishes
  none. The last rate published is used — the table of the working day before.

Not confirmed by the accountants:

- **The document date or the tax event.** When the two differ, which date's
  rate applies.
- **When to check VIES.** Every ВОД customer, every supplier, or only on
  request. And whether to keep a consultation number as the client's evidence
  for a ВОД.
- **An invalid number.** What follows for a ВОД at 0%, or for a Bulgarian
  supplier who charged VAT.

Until then, tell the user which rate and table date you used. Report every
invalid number, and leave the document as the source has it.
