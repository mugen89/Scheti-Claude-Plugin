# Accounts, codes and the conversation about them

The import file books every document with accounts, a folder and an operation
code from **the client's own** Счетоводство Плюс nomenclatures. Most firms use the
national chart of accounts, often with their own analytic sub-accounts
(4111, 7031, 6021…). Propose the standard ones, but take the client's — a wrong
account imports without complaint and is found only at the balance sheet.

## Contents
- What to ask, and when
- Standard accounts
- Markers and sub-accounts in the file
- Document types („Вид документ“)
- Folders and operation codes

## What to ask, and when

Ask once per client and save the answers in the profile (`profile-format.md`):

1. **ЕИК of the company** (the first line of the file). AI Accounting exports
   carry it in B1.
2. **Receivable / payable**: 411 клиенти / 401 доставчици — or analytic ones (4111, 4011…)?
3. **Revenue / expense accounts** per kind of line (стоки 702, услуги 703,
   продукция 701; външни услуги 602, материали 601, стоки 304…). An export that
   already names the account per line (AI Accounting does) needs no question.
4. **Folder** („папка“) and **operation codes** (Row 2's code and the diary's
   operation name, max 30 characters) — from the client's Счетоводство Плюс.
5. **Cash**: the cash account (501) and the operation code of the cash payment.
6. **Accounting date**: the document date, or the 1st of the tax period's month.

Ask in Bulgarian, all open questions together, each with a proposed answer the
user can just confirm, e.g. „Сметка клиенти: 411 (или аналитична, напр. 4111)?“.
Never guess silently; never change an account the source gives.

## Standard accounts (Национален сметкоплан)

| account | name | used for |
|---------|------|----------|
| 411 | Клиенти | sales debit (receivable) |
| 401 | Доставчици | purchases credit (payable) |
| 4531 | Начислен ДДС за покупките | purchases debit with credit right; protocols debit |
| 4532 | Начислен ДДС за продажбите | sales credit; protocols credit |
| 501 | Каса | cash payments (статия 2) |
| 503 | Разплащателна сметка | bank (not written by the converters — bank payments come from the bank statement) |
| 701 | Приходи от продажби на продукция | sales |
| 702 | Приходи от продажби на стоки | sales |
| 703 | Приходи от продажби на услуги | sales |
| 709 | Други приходи | sales |
| 601 | Разходи за материали | purchases |
| 602 | Разходи за външни услуги | purchases |
| 609 | Други разходи | purchases; protocols without credit right (`no_credit_debit`) |
| 302 | Материали | purchases (stocked materials) |
| 304 | Стоки | purchases (stocked goods) |

## Markers and sub-accounts in the file

Each account block in the statement is `account|sub|marker|amount|quantity`.
The converters write:

- the receivable (sales): sub `AN`, marker `$` (the marker is written when the
  receivable's sub is text — a numeric sub gets none);
- the payable (purchases): sub `PN`, marker `$`;
- a client / supplier kept in currency: the currency's code (`AV`, `PV`…) in
  place of `AN` / `PN`, with the currency amount in the quantity slot;
- revenue / expense accounts: the analytic code from the source (e.g. `1`,
  `Стоки`), no marker, the quantity when quantities are on.

These are the web application's values; change them only when the accountant
says the client's Счетоводство Плюс is set up differently.

## Document types („Вид документ“)

| code | type | written |
|------|------|---------|
| 1 | Фактура | positive |
| 2 | Дебитно известие | positive |
| 3 | Кредитно известие | negative |
| 4 / 5 | Регистър на стоки, изпратени / получени (чл.15) | |
| 7 | Митнически документ | |
| 9 | Протокол или друг документ за ДДС разчет | protocols |
| 11 / 12 / 13 | Фактура / ДИ / КИ — касова отчетност | 13 negative |
| 23 | Кредитно известие по чл.126б, ал.1 | negative |
| 29 | Протокол по чл.126б, ал.2 и 7 | |
| 50 | Доставки на гориво с компенсации | |
| 81 | Отчет за извършените продажби | positive |
| 82–85 | Отчети за продажбите (спец. ред, горива, хляб, брашно) | |
| 90–95 | Протоколи (без ДДС, чл.151в, чл.151г, безвъзмездни храни) | |

„Negative“ = written with negative amounts whatever the sign in the source
(sales: always; purchases: a positive credit note is turned, with a warning).

## Folders and operation codes

Both are numbers from the client's Счетоводство Плюс („Номенклатури → Папки“,
„Счетоводни операции“). There is no standard — ask. The operation's **name**
goes into the VAT diary (max 30 characters, longer is cut with a warning).
Protocols use 459 „Самоначислен ДДС“ by default.
