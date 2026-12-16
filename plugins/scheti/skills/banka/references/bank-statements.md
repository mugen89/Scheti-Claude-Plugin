# Bank statements — reports, партиди, settings

What `bank.py` needs, what it decides and why. From the office's bank imports of
November and December 2026 for three firms; those of two have gone through
Счетоводство Плюс and were compared with the manual booking.

## Contents
1. The reports from Счетоводство Плюс
2. Партиди: what a bank document can do and what it cannot
3. How a payment is recognised, and the statuses
4. The comment
5. Settings, rules and answers
6. Transfers between the firm's own accounts
7. When the import stops
8. Друга банка — a statement with other headings
9. Not settled yet

## 1. The reports from Счетоводство Плюс

| report | what it gives | when |
|--------|---------------|------|
| „Състояние на всички партиди“ for 4111 and for 4011 — незакрити партиди, from 01.01 to the statement's last day | the code of every open партида, its invoice and what is left on it | **every statement**, after the month's invoices are imported |
| „Асоциирани ИН по ЗДДС към подсметки“ | the подсметка of partners with nothing open | every statement |
| Сметкоплан | the accounts and подсметки that exist: a missing one stops the import | the first statement, and after a new подсметка |
| Хронология since January | how this client books fees, taxes, salaries and transfers; which invoices are already closed and which were never entered | the first statement; later when something is unclear |
| the sheet „IBAN“ of an earlier list, corrected | whose an IBAN is | when the accountant corrects it |

Exported to Excel; the program's `.XLS` files are read as they are. `--reports`
takes files and folders, several at once, and knows each report by its contents.
A folder's subfolders are named, not read. Of two reports for one account the
newer is used; files that are not reports are named and left out. An `.xls` holds 65 536 rows: a longer хронология is cut by the program, so
ask for it in two or three periods — they are joined.

The invoices come first, then the report, then the bank. The report must be
made after the month's sales and purchases are in the program, or the new
invoices have no партида yet. A statement for a part of the month (until the
14th) needs the report until that day.

Clients never mix: a сметкоплан of another ЕИК stops the work, and a report
with another firm's name is pointed out.

## 2. Партиди: what a bank document can do and what it cannot

An invoice opens a партида in the partner's подсметка; a payment closes it when
its entry carries the партида's **code** (a number from the report). Codes are
not stable: an invoice deleted and imported again gets a new one. That is why
the report is asked for every time and codes are never kept.

**A bank document cannot open a партида for a client.** The office would like
one for the part of a payment above the invoice it names. But the document's
partner is the firm itself, so the подсметка is given by its code, and then a
new партида — „$“ (the program names it) or „#име“ — stopped the import with
„Нулева партида“ each time it was tried on 4111. For a supplier (Дт 4011) it
did open one, in two files. So the script:
- never opens one for a client;
- proposes one for a supplier only as a question („аванс към … ли е?“), and
  warns to try the file in a copy of the firm.

What follows from it:
- **An invoice newer than the report** („чака справка“): a newer report, not a
  new партида.
- **An invoice that is nowhere** („няма документ“): the basis names it, the
  report covers the payment, and it is not among the open партиди. The sum goes
  on the account for such sums (`unclear`, §5 — 489 when the client has no other
  habit) with the number first in the comment, so that it can be connected once
  the document is entered. One question for all of them; the accountant may name
  another account or invoice for some. No other invoice is closed in its place
  because the sum is the same: monthly fees are alike. Only when there is one
  way to make the sum exactly, of invoices the payer already had, is that
  proposed — as a question of its own.
- **An invoice that is closed already**, which the хронология shows (or another
  payment of this statement): the money is for the client's other open invoices,
  as below. Without a хронология the script cannot tell „closed“ from „never
  entered“ and says „вече закрита?“.
- **More money than the invoices named**: the rest goes on the client's other
  open invoices — those that make it exactly, else the oldest first. With
  nothing else open it stays on the last one, which shows as overpaid. Or all
  of it goes on the `unclear` account (`rest`, §5). Always a question.
- **Less money than the invoice**: the difference stays open on it.
- **Кредитно известие** is a партида with a minus. It is taken off when the
  payment names it or only fits with it; the статия then has a Дт line for it.
- **An invoice in another currency**: when the payment is within 3% of it, the
  партида closes whole and the difference goes to 624 (loss) or 724 (gain).

## 3. How a payment is recognised, and the statuses

In this order: the client's own rules (§5); taxes, contributions and bank fees,
by their words and НАП's accounts; the invoice numbers in the basis — over the
whole statement, before anything is guessed, so that no payment takes an invoice
another one names; words (заплати, граждански договор, дивидент, АТМ, ПОС,
командировка, ваучери) and the firm's own accounts; the partner, by IBAN, by
the merchant of a card payment, by name in either alphabet, or named in the
basis — with the month, the date or the sum; how the same IBAN, words or sum
were booked before; last of all, an unknown payer whose sum is exactly what one
open invoice still has — always a question. A payment more than five days before
the invoice it closes is said („след плащането“): an advance, or a wrong guess.

**What counts as a document's number** in the basis: what follows „ф.“, „фактура“,
„ф-ра“, „КИ“, „inv“, „№“, with the list after it; a range („1202-1205“, „от 1202
до 1205“); a number of ten digits; or numbers alone. Dates, months, sums, a
contract's, a client's or a проформа's number are not. In money that comes in, a
number unlike the firm's own invoices is the payer's own reference.

| status | means | into the file |
|--------|-------|---------------|
| сигурно | the invoices named, or the month, make the sum exactly; or a rule, or a kind of payment this client has booked before | yes |
| вероятно | one explanation fits the sum, but the bank does not say it; or a kind of payment seen for the first time | after one „да“ for all of them, written by number |
| несигурно | a part or all of it is a guess, or it waits for a setting of the client (transfers) | after an answer |
| няма документ | the bank names a document that is not found (§2) | after one „да“ for all of them, or another account |
| чака справка | for invoices newer than the report | after a newer report; accepted without one, the missing part goes on the `unclear` account |
| трябва информация | cannot be booked without an answer | after an answer |

On a real month of 164 operations with all the reports, 144 were „сигурно“, and
every one of them was what the accountants had booked.

## 4. The comment

The bank's whole row, in one line that fits:

> 02.11 счетоводство октомври; ф. 1204; АЛФА ООД, BG80BNBG96611020345678; 240,00; BLINK; 123ABC4567890XYZ
>
> 06.11 липсва док. 0000001260; ф. 1207; БЕТА ООД, BG12BNBG96611020345679; 1120,00; 123ABC4567890XYZ

- **Order**: date, basis, the invoices closed („ф. …“ — only those the basis
  does not name), name and IBAN, tax period, obliged person, amount, kind of
  transfer, reference. No labels: each part is clear by itself. The tax period
  is written as a month („10.2026“).
- **180 characters** (`comment_limit`): of an imported bank document the program
  showed 200, with „Универсален импорт. “ in front. With labels („Наредител:“,
  „Основание:“) every comment of that month was cut, usually losing the
  reference.
- **Missing documents come first**, when money is left without them, so that the
  статия is found by the number: each with its ten digits, as the program writes
  them; without the room, three or more in a row as a range
  (0000012222-0000012319); then without the zeros; and what still does not fit is
  counted („и още 14“). The basis then keeps only what it says besides them.
- **When it does not fit**, whole parts are left out: first the kind, then the
  reference, the amount, the invoices closed. The date and the basis always stay.
- „|“ becomes „/“ and quotes become „'“: they would break the file.

An accountant who wants something else in it says what matters most; the limit
is the only setting.

## 5. Settings, rules and answers

In `scheti-clients/<ЕИК>/profile.json`, section `bank`; `build --remember` writes
them.

```json
"bank": {
  "accounts": {
    "BG80BNBG96611020345678": {"account": "5031", "folder": "3.00"},
    "<IBAN на втората сметка>": {"account": "5033", "folder": "3.01"}
  },
  "unclear": {"account": "489"},
  "rest": "items",
  "transfers": "paying",
  "rules": [
    {"when": "FLORA SHOP", "account": "4011", "sub": "17", "note": "счетоводителят, 16.12.2026"},
    {"when": ["паркинг", "parking"], "direction": "out", "account": "602", "sub": "9"}
  ]
}
```

| setting | meaning |
|---------|---------|
| `accounts` | every bank account of the firm, by IBAN (the statement's own is asked for too, even when the хронология shows only one: the whole file is booked on it): its 503…, its папка as the program shows it (3.00, 3.01), its `columns` (§8). The ones that are not this statement's are known as own accounts (§6) |
| `unclear` | where money goes when its document is not found or nobody can say whose it is: 489 „Други разчети“ or 498, with `sub` when the account has подсметки; `operation` when the client's program has „За уточняване“ (often 915). Proposed is what the client's bank entries use, else the one without подсметки |
| `rest` | money above the invoices named: `items` — the client's other open invoices (default), `unclear` — the account above |
| `transfers` | transfers between the firm's own accounts: `paying` — booked with the statement of the account the money leaves; `here` — the ones that come in are booked too (§6) |
| `rules` | what the accountant said for good: `when` (words of the row; small and capital letters are the same) and/or `iban`, optional `direction` (`in` / `out`), then `account`, `sub`, optional `operation` and `note` |
| `comment_limit` | 180 |

A rule for a partner kept by партиди (4111, 4011) needs only the подсметка: it
says whose the payment is, and the партида is still looked for.

`ibans.json` beside the profile is the register of whose an IBAN is — and which
supplier a card merchant is. It fills itself from every file built; one IBAN may
pay for several firms. НАП's accounts are never kept: one takes many taxes.

**Answers** (`--answers`, one or more files) are by the operation's number:
`accept` — the numbers taken as proposed, which is what „да“ means to every
question (a status is taken too, but after a new report it may hold other
payments); `operations` — where an
operation goes: `account` and `sub` (with no `item`, the open партиди are
found by the sum, else the oldest first), `item` (a code, an invoice number, or
`$` — a new партида, at a supplier only),
`lines` for several, `operation` for its code, `skip`; `settings` — any of the
settings above, added to the saved ones.

## 6. Transfers between the firm's own accounts

The bank shows such a transfer in both statements, the books have it once. The
statement of the **paying** account books it (операция 513); in the other
statement it is left out. Two settings decide, each asked once, with a letter:

- whose the other account is: `accounts`, by its IBAN. Until it is there, a
  payment to or from the firm's own name is recognised, and when the books know
  only one other bank account, that one is proposed („сметка 5033 ли е?“);
- where the money that comes in is booked: `transfers`. „Да“ is `paying` — left
  out here. „Не“ is `here`: this statement books it too, for a client whose other
  account is not booked by its statement.

A transfer that is already in the хронология, or in an earlier file of this
skill, is left out whatever the setting. One operation can go the other way:
`{"skip": false}` or `{"skip": true}` under its number.

## 7. When the import stops

The entries before the one it stopped at are already in the program. **Delete
the partly imported document first**, then import the whole file again;
otherwise those entries are doubled.

| what the program says | why | what to do |
|-----------------------|-----|------------|
| „Нулева партида“ | an entry on an account kept by партиди has no партида, or opens a new one for a client | the entry after the last one imported: give it a партида from the report, build again |
| a партида „липсва“ | its invoice was deleted and imported again — the code is new | a new report, build again |
| a missing подсметка | the import cannot open it | open it by hand in the сметкоплан (or choose another account), then import again |
| „Невъведена счетоводна операция“ in a booked entry | the client's program has no such code; „За уточняване“ is not 915 everywhere | ask for the code, put it in `unclear.operation` or in the answer |
| „Прекратен поради грешка“ at the very last entry | a file without its closing `0` — one made by hand | build it with `bank.py` |

Before a client's first file: import it in a copy of the firm. And when the month
was already booked by hand, the program does not see a duplicate if the number
differs: the bank would be in twice.

## 8. Друга банка — a statement with other headings

`read` finds the columns by their headings. It needs a date and a sum — with
Дт/Кт, with a sign, or in two columns. Always look at the line „Колони в …“ it
prints: is each one what it says? When a heading is not known, say which column
is which:

```json
{"header_row": 5,
 "columns": {"value_date": "A", "debit": "D", "credit": "E", "name": "F", "iban": "G", "basis": "H", "ref": "I", "balance": "J"}}
```

Give it with `--columns koloni.json`; `build --remember` keeps it for this bank
account. The fields: `date` or `value_date` (вальорът, when there are both);
`amount` with `direction`, or `debit` and `credit`; `name` and `iban` of the
other side — or `name_in`/`iban_in` (наредител) and `name_out`/`iban_out`
(получател); `basis`, `more` (a second cell of the basis); `kind` (видът на
операцията); `ref`; `balance`; `currency`; `person` (задължено лице) with
`period_start`, `period_end` for payments to НАП.

With a balance column every row is checked against the one before; without it,
compare the turnover with the bank's own.

## 9. Not settled yet

- **A new партида for a client** by import. A separate bank document in the
  client's own name (подсметка `AN`, партида `$`) should open one, as invoices
  do, but the office wanted all entries in one document and it was never tried.
  Until then a client's advance goes on the `unclear` account.
- **Connecting later what waits on 489**: by hand, by the number in the comment.
  When the document has been entered and the next хронология shows both, the
  script does not yet propose the entry that closes them.
- **A supplier's invoice that is not found** waits on the same account; some
  offices book it as an advance (4011 with a new партида). The accountant says so
  in the answer.
- **A bank account in another currency**: refused; the sums must be in euro.
- **Which statement books an own transfer** is taken from the books seen so far
  (the paying account's); ask when a client does it otherwise.
- Only one bank's own export has been read so far; a new bank's columns deserve
  a look (§8).
