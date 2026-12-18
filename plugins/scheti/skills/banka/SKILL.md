---
name: banka
description: Books a bank statement (банково извлечение from any bank — Excel, CSV or TXT) in Счетоводство Плюс (Счетоводство+, BMScety V3.0 .txt in Windows-1251) as one import file, with an entry for every operation that closes the right партида of the client or the supplier and keeps the whole transfer in the comment. Use it whenever a Bulgarian accountant wants the bank booked, says things like „осчетоводи банката“, „файл за импорт на банковото извлечение“, „закрий партидите“, „кое плащане коя фактура закрива“, asks where a payment goes (клиенти 411, доставчици 401, такси 629, заплати 421, осигуровки 461, ДДС 453, без документ or неясни 489), or attaches a bank statement or a report of open партиди — even if they never name the program. An account in a currency (GBP, USD) too. Also use it to compare a bank import with the manual booking (Счетоводна статия), or to explain why one stopped („Нулева партида“). To book the invoices themselves use prihodi or razhodi.
---

# Банково извлечение → файл за импорт в Счетоводство Плюс

You turn a bank statement into the `.txt` Счетоводство Плюс imports: one
document (вид 200) with one статия per operation, each closing the партиди it
pays. An account in a currency gets вид 210, with the currency as the quantity
and the euro as the value — see „Сметка във валута“ below.

`scripts/bank.py` decides which партида every payment closes, says how sure it
is, and writes the file. Never write or patch the `.txt` by hand, and never make
up an item or sub-account code: a wrong one closes somebody else's invoice, a
missing one stops the import half-way. Your work is around it: the statement,
the program's reports, the questions to the accountant.

Two words to keep apart: a **подсметка** is the partner's own account under
4111 or 4011; a **партида** is what an invoice opens there and a payment closes.

**Talk to the user in Bulgarian**, in plain accounting language, briefly. First
the list, then the questions — all together, numbered, each with your proposal,
answerable with да / не — and only then the file. Read
`references/interaction.md` once per conversation.

## Scripts

All in `scripts/` next to this file — `<skill-dir>` below is this skill's base
directory, shown when the skill loads. Python 3.8+ (`python` or `python3`),
nothing to install, nothing online — except БНБ's rates for an account in a
currency. Run them with the full path; keep working
files in the user's folder (`<work>`), never in the skill folder.

| script | does |
|--------|------|
| `bank.py read <извлечение…> [--reports <папка>]` | what is in the statement, in the reports already given (with the firm's name and ЕИК), and the ready text asking for the rest |
| `bank.py match <извлечение…> --client <ЕИК> --reports <папка или файлове>` | the list: which партида every payment closes, how surely, and the questions. Writes it as `<извлечение>_partidi.xlsx` |
| `bank.py build <same> --answers <…> --out <file>.txt --remember` | the import file, once nothing is open |
| `bank.py compare <file>.txt "<Счетоводна статия>"` | the file against a document exported from the program |
| `clients.py show <ЕИК>` | the client's records: the bank's settings, earlier files, decisions |
| `check_import.py <file>.txt --documents` | any import file, статия by статия |
| `inspect_input.py <file>` | the columns of a statement whose headings are not known |
| `feedback.py add <entry>.json` | record the accountant's correction (`references/interaction.md` §7) |

## Workflow

### 1. Read the statement

```
python "<skill-dir>/scripts/bank.py" read "<извлечение>" [--reports "<папка>"]
```

A month given in several files of one account goes in together. One bank
account at a time: each gets its own file. Compare what it prints with the
bank's own totals — the account, the number of operations, постъпления and
плащания. A „✗“ line comes first: a balance that does not follow, files that
overlap, a sum with no direction. When it says the statement has no balance,
nothing could be checked: ask the accountant to compare the two totals.

- **Headings it does not know**: look with `inspect_input.py` and give the
  columns (`references/bank-statements.md` §8). They are kept for next month.
- **A PDF**: ask for the Excel or CSV export of the internet banking. If the bank
  has none, write the rows to a CSV yourself (дата; сума; Дт/Кт; контрагент;
  IBAN; основание; референция; салдо) — `read` then checks the balance after
  every row, so a misread number shows.

### 2. Ask for the open партиди — before anything else

Which партида a payment closes is known only from the program's current report.
Unless the accountant has given it already, send the text `read` prints, as it
is:

> За да закрия правилните партиди, ми трябва справка от Счетоводство Плюс:
> „Състояние на всички партиди за сметка 4111“ и „… 4011“, незакрити партиди,
> за период от 01.01.2026 до 30.11.2026, изнесена в Excel.
> Преди това продажбите и покупките за ноември трябва да са импортирани:
> партидата на фактура се появява чак след импорта ѝ.

In the same message ask for „Асоциирани ИН по ЗДДС към подсметки“ and, for the
client's first statement, the сметкоплан and the хронология since January: they
show how this client books fees, taxes, salaries and transfers. With
`--reports`, `read` asks only for what is missing. Tell them they can put
everything in one folder: each report is recognised by itself. Subfolders are
named, not read — when a newer report is in one, give both:
`--reports "<папка>" "<папка>/<подпапка>"`.

**A new report for every statement.** The codes change when an invoice is
deleted and imported again, so last month's report closes the wrong invoices.
Never keep item codes from one month to the next.

### 3. The client

Find the company's ЕИК (`read --reports` prints it from the сметкоплан or the
хронология; else ask) and run
`clients.py show <ЕИК> --root "<work>/scheti-clients"`. The profile keeps the
bank's settings: the bank's account (503…) and папка, the account for payments
whose document is missing or that nobody can explain (489 or 498), what happens
with money above the invoices named, the firm's other bank accounts. You do not
have to collect them first — what is missing, `match` asks in step 4, with a
proposal from the client's own books.

### 4. Match, and show the list

```
python "<skill-dir>/scripts/bank.py" match "<извлечение>" --client <ЕИК> --reports "<папка>" --clients "<work>/scheti-clients" [--account 5031] [--folder 3.00] [--unclear 489]
```

Give the accountant **everything in one message**, in this order:
1. the table by status and the table „Без партиди“, as printed, and where the
   Excel list is;
2. „Настройки за клиента“ — the questions with letters (А, Б, В …), asked once
   for a client and kept: the bank's account and папка, the account for sums
   without a document, the firm's other bank accounts and where transfers
   between them are booked;
3. the „Вероятни“ as one question: „Тези 7 така ли да ги закрия? Предлагам да.“
   with a line for each — they fit the amount, but the bank does not say so;
4. **„Документът не е намерен“ as one question too**: the bank names an invoice
   that is not among the open партиди. A line for each — who, how much, which
   number, and the open invoice for exactly that sum when the list shows one —
   then, with the account the list proposes: „Да отидат ли сумите без документ
   по 489, или някоя е по друга сметка или фактура? Предлагам да. Номерът
   остава в началото на коментара, за да ги свържете лесно. Ако вкарате
   документите преди банката, дайте нова справка и ще ги закрия.“ Never close
   another invoice in its place unasked;
5. „Въпроси по операциите“, with their numbers (the operation's № in the list).
   When these are more than five, add `--questions "<work>/vaprosi.xlsx"` and
   ask for the yellow column to be filled in; the letters stay in the message;
6. what stops the import („✗“ under „Преди импорта“), in plain words — for
   example a подсметка that has to be opened in the сметкоплан first;
7. the „!“ lines about the reports: a хронология of one month only, a report
   without a single document from this month.

**When it prints „ЗА СПРАВКАТА С ПАРТИДИТЕ“**, payments are waiting (status
„чака справка“): they are for invoices the report does not have — it ends
before them, or the month's invoices are not imported yet. Send that text as it
is, in the same message as the questions; it names the clients and the
invoices. With the new report match again, with the answers so far: it may
answer some questions by itself. A bank document cannot open a партида for a
client's invoice, so there is nothing to build from in the meantime — unless
the accountant says to go on without it: then accept those operations, and the
sums without a партида go to the account for sums without a document, 489.

### 5. The answers

Write them to `<work>/otgovori.json`, by the operation's number:

```json
{"accept": [2, 15, 50, 72],
 "operations": {"91": {"account": "4522", "sub": "8"},
                "12": {"account": "4111", "sub": "37", "item": "1204"},
                "81": {"lines": [{"account": "4211", "amount": 1500}, {"account": "4213", "amount": 200}]},
                "85": {"skip": true}},
 "settings": {"accounts": {"<IBAN на извлечението>": {"account": "5031", "folder": "3.00"},
                           "<IBAN на другата сметка>": {"account": "5033"}},
              "unclear": {"account": "489"}, "rest": "items", "transfers": "paying"}}
```

- **„Да“ is the operation's number in `accept`**: every question is about the
  printed proposal, and accepting takes it as it stands. Write numbers, not a
  status: after a new report other payments may be „вероятно“.
- „Не“, or a better answer, goes under `operations`: `item` is the партида's code
  or the invoice's number; `skip` is an operation that is already booked. A
  supplier's advance is `{"account": "4011", "sub": "15", "item": "$"}`: a new
  партида, which only a supplier can get.
- Another account for a sum without a document goes there too; another account
  for all such sums is the setting `unclear`.
- The letters go under `settings`: `rest` — `items` („да“) or `unclear`;
  `transfers` — `paying` („да“: booked with the statement of the account the
  money leaves) or `here`.

The question sheet, filled in, can be given as it is:
`--answers "<work>/vaprosi.xlsx" "<work>/otgovori.json"` — its „да“ is taken,
any other answer is printed for you to write in the JSON.

Run `match` again with `--answers` until no question is left: an answer can
free a партида that another payment needs. Read „Потвърдени от счетоводителя“
each time: after a new report a proposal may have changed. A line that is not
what the accountant said „да“ to is asked again.

What the accountant says for good („винаги“, „всеки месец“) is a rule: put it
under `settings.rules` (`references/bank-statements.md` §5).

### 6. Build

```
python "<skill-dir>/scripts/bank.py" build "<извлечение>" --client <ЕИК> --reports "<папка>" --clients "<work>/scheti-clients" --answers "<work>/otgovori.json" --out "<work>/banka_<period>.txt" --remember
```

While anything is open, missing or sure to stop the import, it writes no file
and says why. Otherwise it writes the file, reads it back and compares the
turnover of the bank's account with the statement. `--remember` keeps the
settings in the profile; the IBANs and the сметкоплан are kept by themselves,
so next month more payments are „сигурно“.

### 7. Hand over

In Bulgarian and briefly:
1. where the `.txt` and the list `<file>_partidi.xlsx` are (the list of step 4
   is no longer needed);
2. the document: вид 200 (210 in a currency), №, дата, папка, how many статии;
   the turnover of the bank's account, „колкото в извлечението“ (in a currency:
   also the euro, the balance after, 624 / 724 — the lines `build` prints);
3. as `build` prints it: how many payments went on how many партиди, what was
   left out and where it is booked; what stays overpaid; who was remembered as
   paying for somebody else;
4. **what waits for a document** — the list „Чакат документ или изясняване“:
   the статия, the sum, the client, the missing number. Say how it is found
   later: the number is at the beginning of the статия's comment;
5. what to do before the import — every „!“ line: a подсметка to open, an
   earlier file for the same month, a new партида at a supplier;
6. „Първо импортирайте в копие на фирмата. Ако импортът спре, кажете ми на коя
   статия и какво пише. Преди нов опит изтрийте частично импортирания документ —
   иначе импортът спира на него с „Дублиран документ“.“ The статия's number is the column „Статия“ of the
   list; „№“ is the operation in the statement.

### 8. After the import

- **It stopped**: the message and what to do — `references/bank-statements.md` §7.
- **„Провери дали е вярно“**: the accountant exports „Счетоводна статия“ of the
  imported document — or of their own booking of the same month — and
  `bank.py compare` shows what differs.
- **Something is wrong**: ask what, the right way, why, and for whom it holds;
  fix the answer or the settings, build again, record it
  (`references/interaction.md` §7).

## Сметка във валута (паунди, долари)

`read` prints the account's currency and why it thinks so (the currency above
the table, the account's name, the amounts the bank names, its rate). When it
is not euro, the account is kept with quantities: the currency is the quantity,
the euro the value — on the bank's account (504…, often with a подсметка:
`--account 5042/1`) and on the partners kept in that currency (4112, some
4011). The rules are the QA's, checked to the cent against a month booked by
hand (`references/bank-statements.md` §10). What changes in the steps:

1. **Ask for more, in the same message as the партиди**: the report of open
   партиди for 4112 (and 4011, and 4111 when clients in euro pay into this
   account); the **balance of the account at the start of the statement, in the
   currency and in euro** — „Аналитични обороти на сметка 5042“ with quantities
   up to the day before, or the two numbers (after last month's revaluation, if
   it was made); and the bank's closing balance in the currency, to check that
   no row is missing. The opening goes with `--opening 12500.00:14980.25`
   (currency:euro), or the report with the others; the closing with `--closing`.
2. **The rates**: `match` takes БНБ's rate in force on each day from
   kik-info.com, checked against the ECB. When the sites cannot be reached from
   the user's environment, it stops and says so: ask the accountant for a table
   of the rates (date and rate — how many units for one euro, from БНБ's or the
   ECB's site) and give it with `--rates "<file>"`. Never type rates from
   memory.
3. **The list** shows the account before and after, what came in and went out
   in euro, the differences (624 / 724) and the rates used; the Excel list gets
   the sheet „Валута“ — the rate or average price of every статия and the
   balance after it.
4. **The document**: вид 210, № ГГГГММ01 and the month's next one after it
   (from the хронология and from the files made before — say it in the
   questions: „Документ № 20261201 — ако за месеца вече има друго извлечение
   във валута, кажете номера“), dated the statement's last day.
5. **Currency sold or bought** (УниКредит: „FXS-FX … Deal Rate“) is booked only
   here, against the euro account (Дт 5031 at the deal's rate, operation 802);
   on the euro account's statement it is skipped.
6. **Hand over**: the revaluation at the end of the month stays the
   accountant's, by hand in the program — say so.

## Good to know

- **The comment** of every статия is the bank's row in one line: date, basis,
  the invoices closed when the bank does not name them, name and IBAN, amount,
  kind, reference. A missing document comes first, with its ten digits:
  „06.11 липсва док. 0000001260; …“; many in a row as a range. It stays within
  180 characters, because the program keeps 200 and writes „Универсален импорт. “
  in front (`references/bank-statements.md` §4).
- The number of the document has digits only: ГГГГММДД of its date. Two bank
  accounts of one firm may share it.
- The bank's document does not enter the дневници.
- An account in a currency: the section below. A card payment in dollars from a
  euro account is an ordinary one — the small difference goes to 624 or 724.
- Salaries and taxes: only the payment is booked here (Дт 4211, 454, 4539, 461…),
  not the payroll.
- Client data stays on the user's machine: do not upload statements or reports.
- **The other skills**:
  - prihodi, razhodi — the month's invoices, before the bank;
  - protokoli — протоколи за самоначисляване;
  - statii — a мемориален ордер (вид 800): production, a revaluation, corrections;
  - eik-check — check partners; valuta — convert amounts;
  - klienti — the clients worked with; obratna-vrazka — the feedback;
  - pomosht — the list of skills.

## References — read what the step needs, not all of them

| when | read |
|------|------|
| the reports and how to export them; what a status means; the settings, rules and answers; the comment; transfers between own accounts; a bank with other headings; why an import stopped | `references/bank-statements.md` |
| talking with the accountant: questions, the questionnaire, the hand-over, feedback | `references/interaction.md` |
| the code of an operation | `references/operation-codes.md` |
| the file itself, field by field | `references/import-file.md` |
| the client's folder and profile | `references/profile-format.md` |

You do not need the scripts' source: what they read and write is in the
references and in their own output.
