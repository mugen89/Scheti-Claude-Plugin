# Дневник покупки — what each column holds and how a document gets there

The дневник за покупките (ППЗДДС, Приложение № 11) lists every tax document the
client **receives**, including those that give no right to credit. Its totals
are the input side of the справка-декларация and decide how much VAT the client
deducts. In the plugin each purchase line carries a ДДС третиране (`treatment`)
that decides its column; a протокол's purchases row comes from its `credit`
(`protocol-grounds.md`). Both are VAT decisions: propose them from evidence, let
the accountant confirm, and record the client's rules in the profile notes. What
only an accountant can settle is in `open-questions.md`.

## Contents
1. Choosing the column — start here
2. The columns
3. What each treatment writes
4. Documents mixing treatments (`diary_rule`)
5. Evidence for the choice
6. Foreign suppliers, imports and protocols
7. Document codes and the supplier's number
8. Periods, credit notes, corrections, euro
9. Foreign currency on the payable
10. Checks
11. Worked examples
12. Sources

## 1. Choosing the column — start here

| situation | code | ledger columns | `treatment` |
|-----------|------|----------------|-------------|
| invoice from a VAT-registered supplier, used for the client's taxable activity | 01 | к.10 base, к.11 VAT | `full` |
| no right to credit (чл.70 ЗДДС): представителни разходи, a passenger car and its costs without a qualifying activity, purchases used only for exempt supplies, personal needs | 01 | к.9 = base + VAT | `no-credit` |
| supplier not registered for VAT, or an invoice with no VAT | 01 | к.9 | `untaxed` |
| used for both taxable and exempt supplies (чл.73) | 01 | к.12 base, к.13 the **full** VAT | `partial` |
| partly private use (пропорционален кредит) | 01 | к.9 the private part, gross; к.10/к.11 the business part | a `no-credit` and a `full` line in one document — only on the accountant's instruction |
| domestic reverse charge, чл.163а (Приложение № 2: отпадъци 01, зърнени култури 02) | 01 | only the к.8а code; the VAT comes through a протокол | `163a-01` / `163a-02` |
| received credit note | 03 | the original's columns, negative | as the original |
| ВОП, a service from a foreign supplier, the final acquirer in a triangular operation, other supplies under чл.82, ал.2–6 | 09 протокол | by the right to credit: к.10/к.11, к.12/к.13 or к.9 | the `protokoli` skill; the supplier's own invoice gets no ledger row (§6) |
| import from outside the EU | 07 митнически документ | by the right to credit | not produced by the plugin (§6) |
| annual adjustment of partial credit (чл.73, ал.8) | 09 | к.14 (+/−) | not produced by the plugin |
| the client is the intermediary in a triangular operation: the first supplier's invoice | the document's own code | к.15 only (§2) | not produced by the plugin |
| receipt or internal document with no VAT data | — | not in the ledger | `not-in-diary` |

## 2. The columns

Headings as in ППЗДДС, Приложение № 11 (ДО = данъчна основа). „Return“ is the
справка-декларация cell; „Сч. Плюс“ is the POK row's field.

| к. | heading | return | Сч. Плюс | written by |
|----|---------|--------|----------|------------|
| 8а | Доставка по чл. 163а ЗДДС или внос по чл. 167а от ЗДДС — a code, empty for ordinary purchases | — | к.8а (V3.0 only) | `163a-01`, `163a-02` |
| 9 | ДО и данък на получените доставки, ВОП, получените доставки по чл. 82, ал. 2–6 и вносът без право на данъчен кредит или без данък | 30 | BezDK | `no-credit`, `untaxed`; протокол with `credit: none` |
| 10 | ДО на получените доставки, ВОП, получени доставки по чл. 82, ал. 2–6, вносът, както и ДО на получените доставки, използвани за доставки по чл. 69, ал. 2, с право на пълен данъчен кредит | 31 | FullDK | `full`; протокол with `credit: full` |
| 11 | ДДС с право на пълен данъчен кредит | 41 | FullDDS | the same |
| 12 | as к.10, с право на частичен данъчен кредит | 32 | PartDK | `partial`; протокол with `credit: partial` |
| 13 | ДДС с право на частичен данъчен кредит | 42 | PartDDS | the same |
| 14 | Годишна корекция по чл. 73, ал. 8 ЗДДС (+/−) | 43 | Year_KK | — |
| 15 | ДО от придобиване на стоки от посредник в тристранна операция | 44, carried into 30 | DO_3D | — |

- **к.9 is one gross amount** — base and VAT together.
- **к.12 and к.13 carry the full amounts.** The coefficient is applied in the
  return, not in the ledger: cell 40 = 41 + 42 × 33 + 43. Cell 33 is the
  coefficient under чл.73, ал.5 (0.00–1.00): turnover with a right to credit ÷
  total turnover, rounded **up** at the second decimal, from the previous
  calendar year.
- **к.14** is the year-end recalculation: the partial-credit VAT of the year ×
  the year's final coefficient − the partial credit already used. It is
  documented with a протокол issued by the last day of the year's last period,
  and entered in that period. The sign can be either.
- **к.15** is filled by the **intermediary** of a triangular operation, not by
  the final acquirer: the first supplier's invoice goes in the period of the
  intermediary's own sales invoice (sales к.25), with к.9–к.14 empty. It has no
  VAT and does not change the period's result (ППЗДДС чл.113, ал.12). The final
  acquirer self-charges with a протокол (чл.82, ал.3).
- **к.8а codes**: 01 and 02 for чл.163а (Приложение № 2, parts I and II), 03 for
  deferred import VAT (Приложение № 3); the 5x codes belong to the call-off
  stock register.
- Счетоводство Плюс's own field descriptions still quote „чл.82, ал.2–4“; the
  law says ал.2–6. The program reads the positions, so the names do not matter.

## 3. What each treatment writes

| `treatment` | statement | POK row | ДДС вид | вид статия |
|-------------|-----------|---------|---------|------------|
| `full` | expense = base, Дт 4531 = VAT, Кт 401 = gross | к.10, к.11 | 1 | 0 |
| `partial` | expense = base, Дт 4531 = VAT | к.12, к.13 | 2 | 0 |
| `no-credit` | expense = gross | к.9 | 0 | 9 |
| `untaxed` | expense = gross | к.9 | 0 | 9 |
| `163a-01` / `163a-02` | expense = gross | the к.8а code, no amounts, различна основа | 3 | 9 |
| `not-in-diary` | expense = gross | none | — | — |
| `other` (AI Accounting rows whose credit columns are all empty) | expense = gross | no amounts, различна основа | 3 | 9 |

What these codes mean in Счетоводство Плюс:

- **ДДС вид** on the POK row is the kind of base: 0 без, 1 пълен, 2 частичен,
  3 друг.
- **Вид статия** (the STTV row): 0 обикновена, 9 „с дневник покупки“; a
  протокол's is 5 „протокол с ДДС“.
- **Различна основа** (T) marks a row whose diary amounts are not what the
  statement books.

The engine sets all three from the treatments — never set them by hand.

## 4. Documents mixing treatments (`diary_rule`)

A document whose lines have different treatments is resolved by
`settings.diary_rule`:

- `vba` (default) — the licensed „Покупки“ module's rules (the VBA): one kind →
  its own ДДС вид; mixed → вид статия 9, and ДДС вид 0 when the document has
  full or partial credit amounts, otherwise 3. STTV is kept for documents
  outside the diary only with `out_of_diary_sttv`.
- `ai` — the AI Accounting „Разходи“ lane: one kind → its own; anything mixed →
  ДДС вид 3, вид статия 9, различна основа; a document marked „без ДДС
  дневник“ gets no POK and no STTV. The AI Accounting reader sets `ai` itself,
  so an export converts exactly as the web application converts it.

## 5. Evidence for the choice

- **The supplier**: ДДС № BG… and VAT on the invoice → usually `full`; a
  Bulgarian supplier with no VAT on the invoice → `untaxed`; a foreign supplier →
  §6.
- **The client's activity**: does it also make exempt supplies (a bank, a
  doctor, residential rent, insurance)? Then shared costs are `partial` — ask.
- **The kind of cost**: fuel and costs of a лек автомобил, представителни
  разходи, gifts, anything for the owner's or staff's private use → often
  `no-credit` — ask; the rules have exceptions (taxi, security, courier,
  driving-school and transport activities keep the credit on cars).
- **AI Accounting exports** carry the decision in AB–AF (без ДК, пълен ДК
  основа/ДДС, частичен ДК основа/ДДС) and AG „без ДДС дневник“; the reader
  applies them as they are.

## 6. Foreign suppliers, imports and protocols

What goes into the ledger is the **document that carries the Bulgarian VAT**,
not the foreign supplier's invoice:

- **ВОП (чл.84) and the supplies under чл.82, ал.2–6** (services from a foreign
  supplier, among others): the client issues a протокол по чл.117 (code 09). It
  goes into **both** ledgers — the charged tax in the sales ledger (к.13 or
  к.14, к.15), and in the purchases ledger by the right to credit. That is the
  `protokoli` skill.
- **Import from outside the EU**: the customs document (code 07), with the base
  and VAT from the customs declaration. With deferred import VAT (чл.167а,
  Приложение № 3) the customs document fills only columns 1–8, and the VAT goes
  through a протокол по чл.57, ал.6 with к.8а code 03: in the sales ledger
  к.9/к.11 and к.10/к.12, in the purchases ledger by the right to credit
  (ППЗДДС чл.49а).
- **The supplier's own invoice** is booked (expense against the payable) but has
  no ledger row. That is the plugin's default (`foreign_header_only: true`):
  header and statement, gross, no 4531, no POK, no cash payment.

A supplier is foreign when its ДДС № is not Bulgarian (`BG` + 9/10/13 digits, or
the digits alone). A supplier with no ДДС № and no ЕИК counts as Bulgarian:
calling a document foreign removes its VAT data, the more harmful mistake.
Override per document with `"bulgarian": true / false`.

Cases the accountants have not confirmed yet are in `open-questions.md`, item 1:
imports, invoices carrying another country's VAT, and foreign suppliers
registered for VAT in Bulgaria. Do not invent a rule: keep the default, tell the
user, and record what they decide.

## 7. Document codes and the supplier's number

Codes allowed in the purchases ledger (ППЗДДС, Приложение № 12):

- 01 фактура, 02 дебитно известие, 03 кредитно известие;
- 05 регистър на стоки, получени при складиране до поискване (чл.15а);
- 07 митнически документ, 09 протокол или друг документ;
- 11–13 the same three under касова отчетност;
- 23 кредитно известие по чл.126б, ал.1;
- 91–94 протоколи по чл.151в / чл.151г.

04, 50 and 81–85 are not allowed. Codes 05, 11, 12, 13 and 94 are entered but
do **not** count in the return's totals. The plugin's `doc_type` is the same
number (`accounts.md`).

**The supplier's identifier** (column 6):

- its ДДС № when it is registered for VAT, in Bulgaria or in another member
  state, with the country prefix (Greece: `EL`);
- otherwise its identifier under § 1 of the ППЗДДС: ЕИК / БУЛСТАТ, or НАП's
  service number for individuals;
- a foreign person with no Bulgarian registration and no EU VAT number:
  `999999999999999` (fifteen nines).

The plugin writes what the source gives (ДДС № first, then ЕИК) and warns when
there is neither.

## 8. Periods, credit notes, corrections, euro

| case | rule |
|------|------|
| invoices, debit notes, customs documents | the period of issue, or one of the next 12 tax periods (чл.72 ЗДДС) |
| received credit notes | **only** the period of issue — even if the supplier has deregistered since |
| an error found before the 14th | correct and resubmit the return and the ledgers |
| a document left out, found after the deadline | entered in the period it is found |
| a document entered wrongly, found after the deadline | НАП is notified in writing |
| a document cancelled in its own period | not entered |
| a document cancelled in a later period | entered again with the opposite sign |

The ledgers and the return are filed by the 14th of the following month; a
period with no documents still gets an empty ledger.

**Euro.** From 1 January 2026 the ledgers are in euro.

- A document in leva entered in a 2026 period is converted: the base and the
  VAT each, ÷ 1.95583, rounded to the cent. This follows НАП and Ministry of
  Finance opinions under ЗВЕРБ, чл.12–13.
- Returns and corrections for periods up to 31 December 2025 stay in leva.
- Debit and credit notes issued after 1 January 2026 are in euro, also for an
  invoice in leva.

The plugin does not convert. Give it euro amounts, and ask when a source holds
leva.

## 9. Foreign currency on the payable

The AI Accounting „Чуждестранни“ export has the amounts in the invoice currency
and in euro (column AI); the file books euro. Two options, as in the web
application's „Вид Доставчик“:

- `currency_marker: "PN"` (or another code) — „неколичествен – валута“: the
  payable gets the currency amount under that code, no quantities on the
  expense accounts;
- `currency_marker: "PV"` + `currency_with_quantities: true` — „количество (PV)“:
  quantities stay, and a document not in euro gets the currency amount under PV.

Without `currency_marker` every payable gets `PN` and no currency amount.

## 10. Checks

The engine warns by itself about a credit note given with positive amounts
(written negative), a document date after its tax period, and duplicates.
Check these yourself and tell the user:

- a document dated more than 12 periods before the ledger's period — its credit
  right has lapsed;
- a received credit note outside its period of issue;
- every протокол for a foreign invoice is in **both** ledgers (the `protokoli`
  skill writes it so);
- the document code is one the purchases ledger accepts (§7);
- euro amounts for 2026 periods.

## 11. Worked examples

From balans.bg, in leva and mostly 2018–2019 — use them for the column logic,
not for current rates or thresholds.

| example | к.9 | к.10 | к.11 |
|---------|-----|------|------|
| import of electrical appliances (customs document) | – | 200 000 | 40 000 |
| ВОП of televisions (протокол) | – | 400 000 | 80 000 |
| a company registered only for ВОП (10 000 + 2 000) | 12 000 | – | – |
| a vehicle, 100 000 + 20 000 VAT, 20% private use | 24 000 | 80 000 | 16 000 |
| a house, half private (200 000 + 40 000 the private part) | 240 000 | 200 000 | 40 000 |
| credit note for one damaged table | – | −200 | −40 |

- **Partial credit:** base 1 000, VAT 200, coefficient 0.60 → к.12 = 1 000 and
  к.13 = 200 in the ledger; the return credits 200 × 0.60 = 120.
- **Annual adjustment:** partial-credit VAT of the year 10 000, credit used
  6 000, final coefficient 0.70 → к.14 = 10 000 × 0.70 − 6 000 = +1 000.
- **Triangular operation:** the intermediary's purchase, к.15 = 37 000.

## 12. Sources

- ППЗДДС, Приложения № 11 and 12 (ledger, file structure, codes, column 6):
  https://lex.bg/laws/ldoc/2135534826 — last amended ДВ бр. 54/2024; the ledger
  annexes unchanged since 2020 and 2023.
- ЗДДС: https://lex.bg/laws/ldoc/2135533201
- ЗВЕРБ (the euro), чл.12–13 and 50–51; НАП's euro questions and answers.
- balans.bg — Сборник „Документиране и отчитане“ and its worked examples:
  https://balans.bg/sbornik/statiya/25052 (periods and corrections),
  https://balans.bg/sbornik/statiya/25022 (partial credit),
  https://balans.bg/sbornik/statiya/25018 (deferred import VAT).
