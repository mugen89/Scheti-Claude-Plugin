# Дневник покупки — choosing a line's `treatment`

Every purchase line has a ДДС третиране: whether the client has a right to
deduct the VAT, and so where the line lands in the дневник покупки and whether
the VAT is debited to 4531 or stays in the cost. It is a VAT decision: propose
it from evidence, let the user confirm, record the client's rules in the profile
notes.

## The treatments

| `treatment` | for | statement | дневник покупки |
|-------------|-----|-----------|-----------------|
| `full` | пълен данъчен кредит — a VAT invoice from a registered supplier, for the client's taxable activity | expense = base, 4531 = VAT | к.10 base / к.11 VAT, ДДС вид 1 |
| `partial` | частичен данъчен кредит (чл.73 — taxable and exempt activity together, coefficient) | expense = base, 4531 = VAT | к.12 / к.13, вид 2 |
| `no-credit` | без право на ДК (чл.70: представителни разходи, леки автомобили, лични нужди…) | expense = gross | к.9 = base + VAT, вид 0, STTV 9 |
| `untaxed` | необлагаема / освободена доставка, нерегистриран доставчик | expense = gross | к.9, вид 0, STTV 9 |
| `163a-01` / `163a-02` | обратно начисляване по чл.163а — отпадъци (01), зърнени култури (02) | expense = gross | к.8а marker, вид 3, различна основа |
| `not-in-diary` | a document outside the VAT diary (a receipt without VAT data, an internal document) | expense = gross | none |
| `other` | AI Accounting rows whose credit columns are all empty | expense = gross | вид 3, T, no amounts |

A document mixing treatments is resolved by `settings.diary_rule`:

- `vba` (default) — the licensed „Покупки“ module's rules (the VBA): one kind →
  its own ДДС вид; mixed → STTV 9, and вид 0 when the document has full or
  partial credit amounts, otherwise 3.
  STTV is kept for documents outside the diary only with `out_of_diary_sttv`.
- `ai` — the AI Accounting „Разходи“ lane: one kind → its own; anything mixed →
  вид 3 / STTV 9 / различна основа; a document marked „без ДДС дневник“ gets no
  POK and no STTV. The AI Accounting reader sets `ai` itself, so an export
  converts exactly as the web application converts it.

## Evidence for the choice

- **The supplier**: ДДС № BG… (registered) and VAT on the invoice → usually
  `full`; no VAT on the invoice from a Bulgarian supplier → `untaxed`; a foreign
  supplier → see below.
- **The client's activity**: does it also make exempt supplies (a bank, a
  doctor, residential rent)? → `partial` for shared costs — ask.
- **The kind of cost**: fuel and costs of a лек автомобил, представителни
  разходи, gifts → often `no-credit` — ask, the rules have exceptions.
- **AI Accounting exports** carry the decision in AB–AF (без ДК, пълен ДК
  основа/ДДС, частичен ДК основа/ДДС) and AG „без ДДС дневник“; the reader
  applies them as they are.

## Foreign suppliers

A supplier whose ДДС № is not Bulgarian (`BG`+9/10/13 digits, or digits alone)
is foreign. With `foreign_header_only: true` (default, as the web application)
its document is written as the header + one statement: gross on the expense
accounts against the payable, no 4531, no дневник row, no cash payment. The
VAT is reported through a протокол за самоначисляване (`protokoli` skill) or
the customs document.

**How the accountants choose дневник-покупки columns for suppliers outside
Bulgaria is not collected yet** — see `open-questions.md`, item 1. Do not invent
a rule; keep the default, tell the user, and record what they decide.

A supplier with no ДДС № and no ЕИК counts as Bulgarian (calling a document
foreign removes its VAT data, the more harmful mistake). Override per document
with `"bulgarian": true / false`.

## Currency (foreign suppliers)

The AI Accounting „Чуждестранни“ export has the amounts in the invoice currency
and in euro (column AI); the file books euro. Two options, as in the web
application's „Вид Доставчик“:

- `currency_marker: "PN"` (or another code) — „неколичествен – валута“: the
  payable gets the currency amount under that code, no quantities on the
  expense accounts;
- `currency_marker: "PV"` + `currency_with_quantities: true` — „количество (PV)“:
  quantities stay, and a document not in euro gets the currency amount under PV.

Without `currency_marker` every payable gets `PN` and no currency amount.
