# Протоколи за самоначисляване — grounds, credit, numbering

A протокол (чл.117 ЗДДС) is issued by the client when it must charge the VAT on
a purchase itself: a service or goods from a supplier outside Bulgaria. It is
the one document written in **both** VAT diaries: the self-charged tax as a sale
(Prod row) and, with a right to credit, as a purchase (POK row). The statement is
the tax only: Дт 4531 / Кт 4532. What each column holds is in `sales-diary.md`
(к.13–к.16) and `purchases-diary.md` (к.9–к.13).

## Grounds (`ground`)

| `ground` | основание | дневник продажби | дневник покупки | status |
|----------|-----------|------------------|-----------------|--------|
| `services` | услуги от доставчик извън страната с място на изпълнение в България (чл.82, ал.2, т.3) | к.14 base / к.15 tax, вид 6 | per `credit`, вид 3 | **confirmed** by a file Счетоводство Плюс accepted |
| `vop` | вътреобщностно придобиване на стоки (чл.84) | к.13 / к.15 | per `credit` | engine default, unconfirmed |
| `install` | стоки с монтаж/инсталиране от доставчик от ЕС (чл.82, ал.2, т.2 — отменена от 01.01.2026) | к.14 / к.15 | per `credit` | unconfirmed; only for supplies before 2026 |
| `gas-electricity` | природен газ, електроенергия, топлинна или хладилна енергия чрез мрежи (чл.82, ал.2, т.1) | к.14 / к.15 | per `credit` | unconfirmed |
| `163a-01` / `163a-02` | обратно начисляване чл.163а — отпадъци / зърнени култури | к.14 / к.15 + к.8а marker | к.8а marker | unconfirmed; needs V3.0 (chosen automatically) |
| `personal-use` | стоки/услуги за лични нужди | к.11 / к.12, вид 0 | none | unconfirmed — see the note below |

Unconfirmed grounds build with a warning on every document — say so, and ask
the accountant to look at the first import.

What the law says about them:

- **`services`**: since 1 January 2026, not when the supplier is registered in
  Bulgaria for the EU small-enterprise scheme. That supplier charges no VAT,
  and the recipient does not self-charge.
- **`vop`**: the tax becomes chargeable on the 15th of the month after the month
  of the acquisition, or on the invoice date if the invoice is earlier (an
  invoice for an advance does not count) — ЗДДС чл.63.
- **`install`**: чл.82, ал.2, т.2 was repealed from 1 January 2026. Use it only
  for earlier supplies, and ask the accountant how later ones are treated.
- **`163a-01` / `163a-02`**: ППЗДДС чл.97а puts the recipient's base in к.9 and
  к.14 and the tax in к.10 and к.15. That is what the engine writes.
- **`personal-use`**: ППЗДДС чл.113а puts the tax on goods or services used for
  personal needs (чл.6, ал.3, т.1 and чл.9, ал.3, т.1–2) in **к.16 alone**,
  with no base. The engine writes к.11 / к.12, as the web application does.
  Tell the user and point to `open-questions.md`. The протокол is the
  supplier's own (чл.117, ал.1, т.3), code 09.

## Other cases — no ground of their own

| case | where the law puts it |
|------|-----------------------|
| the final acquirer in a triangular operation (чл.82, ал.3) | к.14 / к.15, like `services` |
| investment gold (чл.82, ал.4 and чл.161), goods for the continental shelf (чл.82, ал.6) | к.14 / к.15 |
| import VAT deferred under чл.167а (Приложение № 3): the протокол по чл.57, ал.6 | к.8а code 03, base in к.9 and к.11, tax in к.10 and к.12; purchases by the right to credit (ППЗДДС чл.49а) |

A case the grounds do not cover can be given as an object, **only on the
accountant's instruction**:

```json
{"prod_base": 14, "prod_tax": 15, "prod_vid": 6, "sttv": 5, "pok_vid": 3,
 "k8a": "", "emit_pok": true, "credit": "full"}
```

The ДДС вид and вид статия of these cases in Счетоводство Плюс are not
confirmed.

## Evidence

- Services from an EU or non-EU supplier → `services`: subscriptions,
  software, advertising, consulting, and transport of goods between EU states.
- Goods bought from an EU supplier and shipped to Bulgaria → `vop`.
- The invoice text helps: „reverse charge“, „Art. 196 Directive 2006/112“,
  „intra-community supply“.
- Goods transport to or from a country outside the EU is 0% under чл.30. How
  its протокол is written is open (`open-questions.md`).

## Right to credit (`credit`)

| `credit` | дневник покупки |
|----------|-----------------|
| `full` (default for most grounds) | к.10 base / к.11 tax |
| `partial` | к.12 / к.13 |
| `none` | к.9 = base + tax; with `no_credit_debit` the statement debits that account instead of 4531 |
| `absent` | no дневник-покупки row at all |

## Amounts

`base` is the document's amount (in euro). The tax is `tax`, or
`base × vat_rate / 100` rounded to the cent (`vat_rate` default 20). A base
given in another currency is converted first, at БНБ's rate in force on the
day the tax becomes chargeable — by default the protocol's date:
`scripts/lookup.py rate USD <date>:<amount>` gives amount ÷ rate, to the cent
(`online-checks.md` §6). Tell the user the rate and the table's date. The AI
Accounting export already has the euro amount (column AI).

## Supplier

The supplier's identifier is required: it is the header row's. Give its VAT
number with the country prefix. A supplier outside the EU with no VAT number
gets the client's substitute, fifteen nines and a suffix, taken from the
current export of the report „Асоциирани ИН по ЗДДС към подсметки“ — asked
for every time (`general-truths.md` §4). The engine treats that substitute as
foreign.

`scripts/lookup.py ids --documents protokoli.documents.json` checks every
supplier's number without the internet. `vat` asks VIES, when the user agrees
(`online-checks.md`). A supplier with a number ending in `-EX` is in the EU
small-enterprise scheme and charges no VAT. Whether it gets a protocol is open
(`open-questions.md`, item 2): ask.

A supplier whose number is Bulgarian (BG…, or 9/10/13 digits) gets **no**
protocol: it is skipped and listed, because a Bulgarian supplier charges the
VAT itself. For a чл.163а protocol (the supplier IS Bulgarian), set
`"force": true` on the document, or `skip_bulgarian: false` for the file.

## Number, date, period, comment

- **The numbers are consecutive**: the client's series goes on from its last
  protocol in Счетоводство Плюс, with no gap and no repeat. The accountants
  also make protocols by hand, so ask for the last number **before every
  file** — never from the profile, the history or an earlier conversation —
  and give it to `build.py --last-protocol 0000000892` (`0` when the client
  has none yet). `build.py` refuses a protocols file without it and numbers
  the protocols on from it, 10 digits (`0000000893`…), in file order or with
  `"numbering": {"by_date": true}` by protocol date. A `number` in the
  documents is written over, with a note (the user, 14.12.2026).
- `date`: the protocol date; `accounting_date` defaults to it. The protocol
  is issued within 15 days of the date the tax became chargeable (чл.117,
  ал.3). The office's rule of thumb (the user, 14.12.2026):
  - **never before the document**: `build.py` stops a protocol dated before
    its invoice (`invoice.date`);
  - preferably in the invoice's period — ideally the invoice date, the
    accounting period and the protocol date are one. `build.py` lists the
    protocols that land in another month than their invoice;
  - Счетоводство Плюс lists the protocols by date, so the numbers should
    follow the dates: a protocol numbered 874 among March's 10–50 looks
    wrong. So in a month's file the current month's invoices keep their date,
    and the protocols for every earlier invoice get the last day of the
    previous month: `"earlier_date": {"before": "01.12.2026", "date":
    "30.11.2026"}` with `"numbering": {"by_date": true}`, in the documents'
    `settings`. Propose the dates from the month being worked on and confirm
    them for every file; never keep them in the profile (`build.py` ignores
    them there). An invoice from before the previous month also gets that
    date, outside its own period — say so.
- **Period**: the tax belongs to the period in which the protocol is issued.
  A protocol issued late belongs to the period in which the tax became
  chargeable (чл.86, ал.2). The credit may be used in that period or in one of
  the next 12 (чл.72).
- A change of the base or a cancellation gets a new protocol that cites the
  original's number and date (чл.117, ал.4).
- `comment` (STTV): by convention „ф. <invoice number>“ — give `invoice:
  {"number": …}` and the comment is made; `comment_with_invoice_date` adds
  „от <date>“.

## Version

V2.0 is the default — the accepted reference file is V2.0. V3.0 is needed for
к.8а and is chosen automatically when a 163а ground appears (with a warning). Set
`version: "V3.0"` only if the client's Счетоводство Плюс expects it.
