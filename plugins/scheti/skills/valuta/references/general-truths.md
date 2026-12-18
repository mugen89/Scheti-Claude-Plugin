# General truths — the office's rules for every client

These rules hold for every client unless the client's profile `notes` say
otherwise. They come from the office's accountants and from the Счетоводство
Плюс import specification. The law behind the VAT parts is in `sales-diary.md`
and `purchases-diary.md`.

- Each rule ends with **Check**: a document that breaks the rule is an
  irregular operation. Stop, tell the user, and never „fix“ it silently.
- Where a rule leaves a value open (which account, which suffix), the value
  belongs to the client: ask once and save it in the profile notes.
- What only an accountant can settle is in `open-questions.md`.

## Contents
1. Three groups of counterparties
2. One currency per account
3. Cash or bank
4. The counterparty's number
5. Individuals (физически лица)
6. EU VAT numbers
7. Sub-account types („Дефиниране на подсметка“)
8. One kind of document per import file
9. The declaration deadline
10. One VAT treatment per document

## 1. Three groups of counterparties

Every counterparty belongs to one of three groups: **Bulgaria**, **the EU**
(the other 26 member states) or **outside the EU** (трети страни). The group
decides most of its VAT treatment, its number and, usually, its accounts.

| | Bulgaria | the EU | outside the EU |
|---|---|---|---|
| number | ДДС № `BG` + 9/10 digits, or the ЕИК (9 digits, 13 for a branch) | VAT number with the country prefix (§6) | seldom one: 15 nines + a suffix (§4) |
| sales, usually | к.11–к.18, exempt к.24 | goods ВОД к.20, services к.22, triangular к.25, distance sales к.23 | export and international transport к.19, services к.23 |
| purchases, usually | the invoice, by its treatment | the invoice is not in the ledger: a протокол (ВОП к.13, services к.14) | import: the customs document; services: a протокол |
| accounts | the client's accounts for Bulgaria | the client's accounts for abroad (some split EU / outside the EU) | the client's accounts for abroad |

- **Finding the group**: `BG` or digits only → Bulgaria (the engine's rule).
  An EU prefix → the EU. Anything else → outside the EU: 15 nines, `CHE`, `NO`,
  `GB` (since 2021) and the rest. With no number, use the address or the
  currency.
- **Columns**: the group alone does not decide the ledger column. Take it from
  the diary references (`sales-diary.md` §1, `purchases-diary.md` §1 and §6).
- **Accounts**: accountants usually keep the groups on separate accounts, for
  sales and purchases alike — a purchase from Bulgaria on one expense or
  payable account, a purchase from abroad on another. The numbers are the
  client's own:
  - ask which account the client uses for each group, and save the answers in
    the profile notes;
  - in the documents JSON, give each document its group's line `account` and,
    when it differs from the profile's, its own `receivable` / `payable`;
  - when the profile has a single account, ask before putting a foreign
    document on it.

**Check**: the group agrees with the number, and the accounts are the group's.
A foreign partner on an account the client keeps for Bulgaria, or the reverse,
is irregular. A file with Bulgarian partners and a few foreign ones, all on the
same accounts, is the typical case: warn and have the accountant confirm it
(`insights.py` reports it as U-01, `unusual.md`).

## 2. One currency per account

Accountants never keep two currencies on one account. A partner who invoices in
both EUR and USD gets a separate account for each currency, because exchange
differences are calculated per currency. Since 1 January 2026 the euro is the
national currency, so a foreign currency is anything but EUR. For leva on a
document entered in 2026, see `purchases-diary.md` §8.

Why the import cares: Счетоводство Плюс looks for the partner by its number
alone among the sub-accounts of the account the row names, and books on the
first match (§7). The currency plays no part. So two currencies of one partner
under one account end up on one sub-account, and only a separate account keeps
them apart.

- A document in another currency carries the account the client keeps for that
  currency: `payable` (purchases) or `receivable` (sales) on the document. Ask
  which account; save it in the profile notes.
- The currency amount goes to the partner's sub-account. That sub-account is
  created with a currency type (`PV` / `AV`, §7), and the amount sits in its
  quantity slot — see `currency_marker` in `purchases-diary.md` §9.
- A document whose amounts exist only in the currency gets its euro amounts
  from БНБ's rate in force on its date: amount ÷ rate, to the cent
  (`scripts/lookup.py rate`, `online-checks.md` §6).
- Sales in a foreign currency are not settled yet (`open-questions.md`).

**Check**: one account, one currency. Irregular:

- documents of one partner in different currencies on the same account;
- a non-euro document on an account the client keeps in euro.

## 3. Cash or bank

Every document is paid either in cash (каса, 501) or through the bank (503, or
the client's own bank accounts):

- **cash**: the payment goes into the same import as the document's second
  statement (статия 2). In the documents JSON that is `"cash": true`, with the
  cash account and operation code from the profile (`settings.cash`);
- **bank**: nothing is written. Bank payments are booked from the bank
  statement.

Evidence:

- **cash**: a payment column saying „в брой“ or „каса“, or a fiscal receipt
  (касов бон);
- **bank**: „банков превод“, „по сметка“, or an IBAN given as the way to pay.

When the source says nothing, nothing is written; say so in the report. When
the source has a payment value you cannot read, ask. Card payments are open
(`open-questions.md`).

**Check**: a cash document while the profile has no cash account → ask. Large
cash payments → flag them for the accountant, because the law limits payments
in cash.

## 4. The counterparty's number

The partner's number (Kontr_IDZDDS, text, at most 20 characters) is how
Счетоводство Плюс recognises the partner. It looks for that number among the
sub-accounts of the row's account and books on the first match, or creates a
sub-account under that number (§7). So one partner keeps one number in every
import, and two partners never share one.

- **Bulgaria**: the ДДС № (`BG` + the ЕИК) for a partner registered for VAT,
  otherwise the ЕИК.
- **The EU**: the VAT number with its country prefix (§6).
- **Outside the EU**, when the partner has no VAT number in Bulgaria or the EU:
  - НАП's code is fifteen nines, `999999999999999` (ППЗДДС, Приложение № 12).
  - All such partners would then share one number, and so one sub-account. The
    office therefore adds a suffix per partner. The whole number goes into the
    ledger and to НАП (the office, 13.12.2026).
  - **What the client's file has instead**: nothing, or the partner's number in
    its own country — an American EIN (`12-3456789`), a Chinese code of 18
    characters, 13 digits from Japan, 15 from the Emirates, a Hong Kong or a
    Serbian one. Счетоводство Плюс does not have the partner under it. And the
    engine takes nine digits, or no number at all, for a Bulgarian supplier:
    the invoice gets a row in the дневник покупки. In the raw export of a real
    month the accountant had changed the numbers of exactly these partners —
    21 of 112; the Bulgarian (`BG` + ЕИК) and the EU ones stayed as given.
  - The scheme is the client's: ask it once and keep it in the profile notes.
    Seen so far: the first five letters of the name, upper case, without
    spaces (`999999999999999ANTHR` for Anthropic PBC); a running number after a hyphen
    (`999999999999999-0082` — 20 characters, the field's limit).
  - **The numbers themselves come from Счетоводство Плюс, every time.** Its
    report „Асоциирани ИН по ЗДДС към подсметки“ (exported as .XLS: account,
    sub-account, its name, ИН по ЗДДС, partner) lists the number on each
    sub-account. When a file has partners outside the EU without a VAT number,
    ask the user for the current export of that report before giving any of
    them a number. Never take numbers from the profile, the history or an
    earlier conversation: the accountants open partners by hand between
    imports, so a number remembered from last month may be someone else's by
    now. The import then books on that partner's sub-account, overwrites it,
    or the program refuses it (the user, 14.12.2026).
  - **`scripts/partners.py` looks them up.** `propose <documents.json>
    --report <справката> --out nomera.json` lists every partner whose number
    the program would not know, with what it found in the report by name:
    „намерен“ (the same name), „вероятен“ (a little different: the legal form,
    a shortened name), „нов“, or nothing to propose. It changes nothing. Show
    the tables and ask: one да for all that are „намерен“, one for each of the
    rest — two partners can share most of a name (an „… Inc.“ and a „… GmbH“).
    `apply nomera.json <documents.json> --accept намерен 4 7 --set 5=<номер>`
    writes the accepted numbers into the documents; give it the purchases and
    the protocols of the same invoices together.
  - `--remember` keeps in the profile which name in the program a name in the
    client's files is — the names only, so next month the same partner is
    „намерен“ under whatever number the report then has.
  - The program finds the partner by the number and only reports a different
    name, so the number leads. A name written differently — one mistyped
    letter, „Pvt Ltd“ for „Private Limited“ — is how a partner gets opened a
    second time: in that real month one of the two „new“ partners was already
    in the report.
  - A partner missing from the report gets the next number of the client's
    scheme, worked out from that report: the running number after the highest
    one in it (the office does not fill the gaps) — or the number somebody wrote
    over the table as the next free one, which the script asks about — or the
    five letters, checked against the numbers already there.
  - A Bulgarian firm with no number is not one of these: ask for the ЕИК from the
    invoice. „1111111111“ in an office's file was only its workbook's filler for
    an empty cell, and that invoice ended among the foreign ones, with a протокол.
  - A partner keeps one number on every account: the same as a supplier and
    as a customer.
  - The engine treats any number that starts with the nines as foreign:
    purchases get the header only, and protocols are issued.

**Check**: irregular are

- a partner with no number, with digits that are no valid ЕИК, or with another
  country's own number (`insights.py` U-14);
- a partner whose number changes between documents or imports;
- two partners with one number;
- a partner outside the EU with bare nines and no suffix — ask for the current
  associates report and take its number from there.

## 5. Individuals (физически лица)

Private persons who do not act for a company are usually kept together on one
sub-account named „Физически лица“, not one each.

- The number the office keeps that sub-account under is not known yet
  (`open-questions.md`).
- In НАП's ledger file the law uses the fifteen nines for a non-taxable
  individual whose number the invoice need not show.
- The engine treats the nines as foreign. A purchase from a Bulgarian
  individual under that number therefore needs `"bulgarian": true`.

**Check**: irregular are a private person on a company's sub-account, and a
company on „Физически лица“.

## 6. EU VAT numbers

The prefix is part of the number: in the partner's number, in VIES (к.20, к.22,
к.25) and in the ledger file. Write the number without spaces, dots or dashes.
Greece is `EL`, not `GR`.

| country | prefix | after the prefix | kinks |
|---------|--------|------------------|-------|
| Austria | AT | U + 8 digits | always starts with U |
| Belgium | BE | 10 digits | an old 9-digit number gets a leading 0 |
| Bulgaria | BG | 9 or 10 digits | |
| Croatia | HR | 11 digits | |
| Cyprus | CY | 8 digits + a letter | always ends in a letter |
| Czech Republic | CZ | 8, 9 or 10 digits | |
| Denmark | DK | 8 digits | |
| Estonia | EE | 9 digits | |
| Finland | FI | 8 digits | |
| France | FR | 11 characters | the 1st and 2nd may be letters (not O or I) |
| Germany | DE | 9 digits | |
| Greece | EL | 9 digits | EL, not GR |
| Hungary | HU | 8 digits | |
| Ireland | IE | 8 or 9 characters | one or two letters, at the end or in the middle (1234567WA) |
| Italy | IT | 11 digits | |
| Latvia | LV | 11 digits | |
| Lithuania | LT | 9 or 12 digits | |
| Luxembourg | LU | 8 digits | |
| Malta | MT | 8 digits | |
| Netherlands | NL | 12 characters | 9 digits + `B` + 2 digits (123456789B01) |
| Poland | PL | 10 digits | |
| Portugal | PT | 9 digits | |
| Romania | RO | 2 to 10 digits | |
| Slovakia | SK | 10 digits | |
| Slovenia | SI | 8 digits | |
| Spain | ES | 9 characters | may begin and/or end with a letter |
| Sweden | SE | 12 digits | |

Outside the EU, though they look alike:

- **Norway**: `NO` + 9 digits + `MVA`.
- **Switzerland**: `CHE` + 9 digits (written 123.456.789) + `MWST`, `TVA` or
  `IVA`.
- **United Kingdom**: `GB` + 9 or 12 digits; some carry a 2-letter extension.
- **Northern Ireland**: `XI`, used for trade in goods. How the office treats
  it is open (`open-questions.md`).

**Check**: irregular are

- a number that does not fit its country's pattern;
- an EU customer in к.20, к.22 or к.25 without a prefix;
- `GR` written for Greece.

`scripts/lookup.py ids` checks the format and, for Bulgarian numbers, the check
digit, without the internet. `lookup.py vat` asks VIES whether a number is valid
now (`online-checks.md`).

## 7. Sub-account types („Дефиниране на подсметка“)

From the Счетоводство Плюс import specification. The account itself must exist
in the client's chart of accounts.

- **The partner's sub-account**: the program looks for the row's partner
  number among the sub-accounts of the row's account and stops at the first
  match.
  - Found: it uses that sub-account, with its own code and type.
  - Not found: it creates one named after the partner (Kontr_Name), of the type
    the letters in ASubSm give, under the partner's number.

  So the type letters matter only when a sub-account is created. That is how
  the accountants keep a партида per partner on an account (411, 401, 4011…):
  the import finds the partner's партида by the number, or opens a new one.
  The report „Асоциирани ИН по ЗДДС към подсметки“ shows what the import will
  find. A partner opened twice under one number has two sub-accounts; the
  import books on the first.
- **The rule of thumb** (the office, 14.12.2026): a partner's sub-account has
  the type of its main account — the type the account's партиди are kept in.
  The type belongs to the account, not to the partner: know it once per account
  of the client (the profile), and every new partner on that account gets it.
- **ASubSm**: a number above 0 is an existing sub-account's code. Otherwise it
  holds the type letters, optionally followed by a unit of measure (up to 6
  letters). It is ignored when the account has no sub-accounts. **Letters only
  on a partner's account** (401, 411…): the program's manual says the import
  adds new sub-accounts only for partners. Any other sub-account (goods,
  expenses, a bank account in a currency) must exist and is given by its code.
- **PNomer**, for a sub-account kept in batches (партидна):
  - a number above 0 is the batch code;
  - `#text` is the batch with that name, found or created, for example `#3201`;
  - `$` lets the program name the batch after the document, „<номер>/<дата>“
    (the program's import log). The converters write `$`.

  It is ignored for a sub-account without batches.

  **`#text` is the risky one.** The text must be the партида's name exactly as
  the program keeps it — for an invoice, „<номер>/<дата>“ with the number as
  the invoice was imported, all its digits. When no партида has the name, the
  import opens a new one under that text, reports the статия „O.K.“, and only
  its log names the new партида („Нови Партиди“, `import-file.md`). The office's
  hand-made payment files of 2022–2023 show both sides:
  - every payment written with the invoice's 10-digit number closed its
    invoice — more than 1,700 of them;
  - all 56 that opened a new партида instead had a number of another length.

  So `banka` closes a партида by its code from the current report, never by
  name.

The type letters. The first letter is the side: `A` активна, `P` пасивна, `*`
активно-пасивна. The second letter:

| second | kept as | final or in batches | method | revaluation |
|--------|---------|---------------------|--------|-------------|
| A | стойностна | крайна | — | — |
| B / C / D | количествена | крайна | без метод | няма / към дата / годишно |
| E / F / G | количествена | крайна | СПЦ | the same three |
| H / I / J | количествена | крайна | валута | the same three |
| K / L / M | количествена | крайна | FIFO | the same three |
| N | стойностна | партидна | — | — |
| O / P / Q | количествена | партидна | без метод | the same three |
| R / S / T | количествена | партидна | СПЦ | the same three |
| U / V / W | количествена | партидна | валута | the same three |
| X / Y / Z | количествена | партидна | FIFO | the same three |

With `*` there are only `*A` (стойностна, крайна) and `*B` (стойностна,
партидна).

What the converters write:

- the receivable gets `AN` and the payable `PN` — kept by value, in batches;
- a partner kept in a foreign currency gets `AV` / `PV` — kept by quantity, in
  batches, method „валута“, revaluation „към дата“. The currency amount goes
  in the quantity slot.

The office's rule: **do not mix types**. The partners of one account are
created with one type. How far the rule goes is open (`open-questions.md`).

**Check**: a type that differs from the type the account's partners already
have is irregular — for example `PV` under a payable kept in euro. Ask.

## 8. One kind of document per import file

Accountants never mix their imports: sales (продажби), purchases (покупки) and
протоколи за самоначисляване each go into their own file — one skill each
(`prihodi`, `razhodi`, `protokoli`). The протокол is the one document written
in both ledgers, but a protocols file holds only протоколи.

- A source that holds both — issued and received invoices in one table, or
  foreign invoices that need a протокол among ordinary purchases — is split:
  tell the accountant what goes where and make each file with its skill.
- In the file itself, the other kind's accounts are the sign: an expense
  account, a supplier account or 4531 in a sales file; a revenue account, a
  customer account or 4532 in a purchases file (`insights.py` U-02).
- **One file per case, too.** From one client file the office makes several
  imports — Bulgarian purchases, foreign purchases (header only), протоколи —
  and keeps them apart. Each is quick to check, and a wrong import is taken
  back by the range of its document IDs: the administrator deletes everything
  between a first and a last ID in the client's database. A file that mixes
  cases cannot be taken back without the others (the user, 14.12.2026). A
  source with Bulgarian and foreign suppliers becomes two purchase files.

**Check**: every document of the file is of the file's kind. One that is not
is irregular: ask before writing it.

## 9. The declaration deadline

The VAT return for a month (справка-декларация, with both ledgers) is filed
by the 14th of the next month (чл.125 ЗДДС); when the 14th is not a working
day, by the first working day after it (the user, 14.12.2026). After that the
month is declared.

- A document dated in a declared month has usually been accounted for
  already: the client sent it the month before. In a real month all five such
  purchases had been, and the office kept them out of the import. Ask about
  every one — importing it again books it twice (`insights.py` U-10 names the
  month and its deadline). Never move its date silently.
- Protocols for an earlier month's invoices get the office's date
  (`earlier_date` in the `protokoli` skill).
- `insights.py` knows the weekends and the official holidays (Кодекс на
  труда, чл.154: the fixed dates and the Orthodox Easter days). A working day
  the government moves, or the day off after a holiday on a weekend, it does
  not know: when the deadline is close, say so.

## 10. One VAT treatment per document

When a document's VAT is 20%, 9% or 0% of its base, the whole document is
treated the same (the user, 14.12.2026). Amounts that fit none of these mean
mixed treatments — part of the document without VAT, or two rates — or a
wrong amount.

- A source with rows — each with its amount and account, as AI Accounting's
  export — shows the parts: build the document from them.
- A source with totals only does not. Ask: the accountant may enter such a
  document by hand, as an office did in a real month (`insights.py` U-13 and
  U-12; `open-questions.md` §3).

**Check**: the VAT of every document is 20%, 9% or 0% of its base, or the
document is explained.
