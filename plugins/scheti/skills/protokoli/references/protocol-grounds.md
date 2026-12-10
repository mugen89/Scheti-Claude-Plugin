# Протоколи за самоначисляване — grounds, credit, numbering

A протокол (чл.117 ЗДДС) is issued by the client when it must charge the VAT on
a purchase itself: a service or goods from a supplier outside Bulgaria. It is
the one document written in **both** VAT diaries: the self-charged tax as a sale
(Prod row) and, with a right to credit, as a purchase (POK row). The statement is
the tax only: Дт 4531 / Кт 4532.

## Grounds (`ground`)

| `ground` | основание | дневник продажби | дневник покупки | status |
|----------|-----------|------------------|-----------------|--------|
| `services` | услуги от доставчик извън страната с място на изпълнение в България (чл.82, ал.2, т.3) | к.14 base / к.15 tax, вид 6 | per `credit`, вид 3 | **confirmed** by a file Счетоводство Плюс accepted |
| `vop` | вътреобщностно придобиване на стоки (чл.84) | к.13 / к.15 | per `credit` | engine default, unconfirmed |
| `install` | стоки с монтаж/инсталиране от доставчик от ЕС (чл.82, ал.2, т.2) | к.14 / к.15 | per `credit` | unconfirmed |
| `gas-electricity` | природен газ, електроенергия, топлинна енергия (чл.82, ал.2, т.1) | к.14 / к.15 | per `credit` | unconfirmed |
| `163a-01` / `163a-02` | обратно начисляване чл.163а — отпадъци / зърнени култури | к.14 / к.15 + к.8а marker | к.8а marker | unconfirmed; needs V3.0 (chosen automatically) |
| `personal-use` | стоки/услуги за лични нужди | к.11 / к.12, вид 0 | none | unconfirmed |

Unconfirmed grounds build with a warning on every document — say so, and ask
the accountant to look at the first import. A ground the table does not cover
can be given as an object (`{"prod_base": 14, "prod_tax": 15, "prod_vid": 6,
"sttv": 5, "pok_vid": 3, "k8a": "", "emit_pok": true, "credit": "full"}`) —
only on the accountant's instruction.

**Evidence**: services (subscriptions, software, advertising, transport,
consulting) from an EU or non-EU supplier → `services`; goods bought from an EU
supplier and shipped to Bulgaria → `vop`. The invoice text („reverse charge“,
„Art. 196 Directive 2006/112“, „intra-community supply“) helps.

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
given in another currency must be converted by the user/accountant first —
the plugin has no exchange rates.

## Supplier

The supplier's ДДС № is required (it is the header row's identifier). A supplier
whose number is Bulgarian (BG…, or 9/13 digits) gets **no** protocol — it is
skipped and listed, because a Bulgarian supplier charges the VAT itself. For a
чл.163а protocol (the supplier IS Bulgarian) set `"force": true` on the
document, or `skip_bulgarian: false` for the file.

## Number, date, comment

- `number`: written with 10 digits (`893` → `0000000893`). To number a batch
  from the client's last protocol number:
  `"numbering": {"last_used": "0000000892"}` (in file order) or with
  `"by_date": true` (by protocol date). Ask for the last used number — it lives
  in the client's Счетоводство Плюс, not in the source.
- `date`: the protocol date (usually the invoice's date or the date of
  receipt — the accountant's rule); `accounting_date` defaults to it.
- `comment` (STTV): by convention „ф. <invoice number>“ — give `invoice:
  {"number": …}` and the comment is made; `comment_with_invoice_date` adds
  „от <date>“.

## Version

V2.0 is the default — the accepted reference file is V2.0. V3.0 is needed for
к.8а and is chosen automatically when a 163а ground appears (with a warning). Set
`version: "V3.0"` only if the client's Счетоводство Плюс expects it.
