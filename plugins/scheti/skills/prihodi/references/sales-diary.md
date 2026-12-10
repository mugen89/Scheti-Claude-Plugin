# Дневник продажби — choosing a line's `category`

Every sales line names the column of the дневник продажби its base (and tax)
goes to. The category also decides the diary's „ДДС вид“ and STTV code. The
amounts in the statement do not depend on it; the VAT return does — so a
category is a VAT decision: propose it from evidence, let the user confirm,
record the rule in the client profile's notes.

## The categories

| `category` | base / tax column | for | ДДС вид / STTV |
|------------|-------------------|-----|----------------|
| `20` | к.11 / к.12 | облагаема доставка 20% | 0 / 0 |
| `9` | к.17 / к.18 | облагаема доставка 9% (настаняване в хотели и др. по закон) | 5 / 0 |
| `0-export` | к.19 | 0% по глава трета — износ на стоки извън ЕС | 3 / 10 |
| `vod` | к.20 | ВОД — стоки към лице, регистрирано по ДДС в друга държава членка | 2 / 8 |
| `0-art140` | к.21 | 0% по чл.140, 146, 173 (международен транспорт и др.) | 6 / 10 |
| `eu-services` | к.22 | услуги по чл.21, ал.2/ал.3 и чл.22–24 с място на изпълнение в друга държава членка (получателят самоначислява) | 6 / 10 |
| `art69` | к.23 | доставки по чл.69, ал.2 (място на изпълнение извън страната, вкл. дистанционни продажби) | 6 / 10 |
| `exempt` | к.24 | освободени доставки (чл.39–49 ЗДДС) | 1 / 0 |
| `triangular` | к.25 | посредник в тристранна операция | 6 / 10 |
| `vop` / `art82` / `tax-16` | к.13 / к.15, к.14 / к.15, к.16 | самоначислен данък — normally through протоколи, not sales | 4 / 7, 7, 10 |
| `none` | — | the line is booked but not in the diary | — |

A document with several categories gets ДДС вид 6 / STTV 10 („Други“). к.9 is
the sum of all bases except к.22–к.25, к.10 the sum of the taxes. A category
without a tax column (all 0% ones) must have VAT 0 on its lines — a line with VAT
in a 0% column is an error.

## Evidence for the choice

- **The rate** (VAT ÷ base): 20% → `20`, 9% → `9`. 0% is the hard case.
- **Counterparty ДДС №**: an EU prefix (DE, RO, GR = EL, IT…) points to `vod`
  (goods) or `eu-services` (services); no EU VAT number and a foreign client →
  `0-export` (goods) or `art69`.
- **Goods or services**: the revenue account (701/702 goods, 703 services), the
  export's „Вид“ column (Стока / Услуга), the article text.
- **Text on the invoice**: „чл.53“ / „ВОД“ → `vod`; „чл.21“, „обратно
  начисляване“, „reverse charge“ → `eu-services`; „чл.28“ / „износ“ →
  `0-export`; „чл.140“, „чл.146“, „чл.173“ → `0-art140`; „чл.39“–„чл.49“,
  „освободена доставка“ → `exempt`.
- **The source's own diary column** — AI Accounting exports carry the decision
  (columns AB–AK), the reader applies it as is:
  AB/AC → `20`, AD/AE → `9`, AF → `vod`, AG → `0-export`, AH → `0-art140`,
  AI → `eu-services`, AJ → `art69`, AK → `exempt`; a line with none of them →
  `none`.

When the evidence is thin — 0% with no text and no VAT number — ask, giving
your best guess and why: „0% към Gamma GmbH (DE123456789), сметка 703: това
услуга по чл.21 ли е (к.22)?“. A rule the accountant states for a client
(„всички 0% на този клиент са ВОД“) goes into the profile notes and into the
client's mapping (`map` on the rate or the country).

## Signs and document types

Credit notes (types 3, 13, 23 by default; the AI Accounting reader: type 3
only, as the web application) are written negative in the statement and the
diary. Debit notes and invoices positive. Lines of one document must share a
sign.
