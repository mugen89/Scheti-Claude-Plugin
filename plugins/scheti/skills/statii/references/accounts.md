# Accounts, codes and the conversation about them

The import file books every document with accounts and a folder from **the
client's own** Счетоводство Плюс nomenclatures, and an operation code from the
program's list (`operation-codes.md`). Most firms use the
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
   Accountants usually keep Bulgarian and foreign partners on different
   accounts, and every foreign currency on its own (`general-truths.md` §1–2):
   ask for each group and currency the client has.
3. **Revenue / expense accounts** per kind of line (стоки 702, услуги 703,
   продукция 701; външни услуги 602, материали 601, стоки 304…), again per
   group when the client splits them. An export that already names the account
   per line (AI Accounting does) needs no question.
4. **Folder** („папка“) — from the client's Счетоводство Плюс. **Operation
   code** — propose it by the main account, with the program's name
   (`operation-codes.md` §2). **The diary text** (к.8, max 30 characters — it
   goes to НАП): one text, or a short description per document
   (`operation-codes.md` §3).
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
- a client / supplier kept in a foreign currency: the currency type `AV` / `PV`
  in place of `AN` / `PN`, with the currency amount in the quantity slot;
- revenue / expense accounts: the analytic code from the source (e.g. `1`,
  `Стоки`), no marker, the quantity when quantities are on.

These are the web application's values; change them only when the accountant
says the client's Счетоводство Плюс is set up differently. The letters are
sub-account types, not codes. On an account kept with a партида per partner,
the program looks for the partner's партида by the partner's number (ЕИК /
ДДС №) and creates it when it is missing, of the type the letters give — as a
rule the type of the account's партиди. So the type goes with the account:
ask it once per account of the client, not per partner (`general-truths.md` §7).

## Document types („Вид документ“)

| code | type | written |
|------|------|---------|
| 1 | Фактура | positive |
| 2 | Дебитно известие | positive |
| 3 | Кредитно известие | negative |
| 4 / 5 | Регистър на стоки, изпратени / получени при складиране до поискване (чл.15а) | |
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

Not every code fits every ledger: the codes each ledger accepts are in
`sales-diary.md` §7 and `purchases-diary.md` §7. Codes 50 and 83–85 were
temporary measures and ended on 31 December 2023.

## Folders and operation codes

The folder is a number from the client's Счетоводство Плюс („Номенклатури →
Папки“) — there is no standard, ask. The operation codes are the program's own
list, the same for every client: which code goes with which account, and the
text the diary gets (к.8, max 30 characters, it goes to НАП), is in
`operation-codes.md`. Protocols use 459 „Самоначислен ДДС“ by default.
