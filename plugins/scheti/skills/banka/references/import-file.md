# The import file (BMScety V3.0 / V2.0)

What `build.py` writes and `check_import.py` reads — for explaining a file to the
user or finding why Счетоводство Плюс rejected one. Never write or edit this file
by hand: the byte layout is reproduced from the web application's engine and
checked against it; a hand edit breaks what the checks guarantee.

## Encoding and frame

- Windows-1251 (Cyrillic), lines ending CRLF; characters outside Windows-1251
  are replaced (ö→o, ß→?) and reported.
- Line 1: `Text Export To BMScety V3.0` (protocols: `V2.0` by default).
- Line 2: `BULSTAT=<ЕИК of the company>`.
- Documents, then a last line `0` (no line break after it).
- Fields are separated by `|`; amounts use a decimal comma, no thousands
  separator, no trailing zeros (`1200`, `1200,5`); an empty slot is nothing.
- Files made by hand or by other programs may differ. Счетоводство Плюс
  imported the office's files of 2022–2023 with a decimal dot, and with lines
  of only `|` after the `0` (the end of the office's Excel templates); its
  logs show every статия. The specification names the sales diary row `PROD`,
  in capitals. `check_import.py` reads all three.

## One document

Every row of a document starts with its sequence number (1, 2, 3… in the file).

```
1|1|0000001234|03.11.2026|BG123456789|03.11.2026|1|Алфа ООД|          ← header
1|1|10|D411|AN|$|1200||K702|||1000||K4532|||200||                     ← статия 1
1|1|Prod|Продажби|0|F|||1000|200|1000|200||||||||||||||               ← дневник продажби
1|1|STTV|0|коментар                                                   ← ДДС вид / коментар
1|2|20|D501|||1200||K411|AN|$|1200||                                  ← статия 2: плащане в брой
```

**Header**: seq | doc type | number | date | counterparty ДДС № / ЕИК |
счетоводна дата | folder | counterparty name |

**Statement** (статия): seq | statement no. (1, or 2 for the cash payment) |
operation code | then blocks of 5: `D`/`K`+account (at most 6 characters) |
sub | marker | amount | quantity. Debits must equal credits. The sub and the
marker (партида) are explained in `general-truths.md` §7.

- Sales: `D411` (gross) against one `K7xx` per revenue account + `K4532` (VAT).
- Purchases: one `D6xx/3xx` per expense account + `D4531` (VAT with credit
  right) against `K401` (gross). A foreign supplier: gross debits, no 4531.
- Protocols: `D4531` (or the no-credit account) against `K4532`, the tax only.

**Prod** (дневник продажби): seq | 1 | Prod | operation name (≤30) | ДДС вид |
различна основа T/F | then the ledger slots: V3.0 к.8а, к.9 … к.25 (V2.0 has
no к.8а slot). к.9 = sum of the bases (к.22–к.25 excluded), к.10 = sum of the taxes.

**POK** (дневник покупки; V2.0 writes `Pok`): seq | 1 | POK | operation name |
ДДС вид | T or empty | к.8а | (empty) | к.9 без право на ДК (основа + ДДС) |
к.10 / к.11 пълен ДК основа / ДДС | к.12 / к.13 частичен ДК основа / ДДС | …

**A bank statement** (doc type 200, `bank.py`, the skill `banka`): one document
for the month, whose partner is the firm itself, with one статия per operation
and no diary row. A payment closes a партида by its code, in the marker's place:

```
1|200|20261130|30.11.2026|BG204123459|30.11.2026|3|Примерна Търговия ООД|
1|1|411|D5031|||240||K4111|12|7|240||                                 ← подсметка 12, партида 7
1|1|STTV|0|02.11 ф-ра 1204; АЛФА ООД, BG80BNBG96611020345678; 240,00
1|2|621|D629|||2,5||K5031|||2,5||
1|2|STTV|0|05.11 Такса превод; 2,50
```

Every статия has its own STTV row with its comment. A code is the number of an
existing подсметка or партида; an account kept by партиди with none stops the
import with „Нулева партида“.

**STTV**: seq | 1 | STTV | вид статия (the kind of statement) | comment
(≤255). The import specification's codes: 0 обикновена, 1 преоценка,
2 служебен приход, 3 служебна валутна разлика, 4 приключване на ДДС,
5 протокол с ДДС, 6 анулиране на документ, 7 ВОП, 8 ВОД, 9 с дневник покупки,
10 с дневник продажби, 11 отложен данъчен кредит. Only together
with a diary row (Prod or POK): its code makes Счетоводство Плюс create a
diary row, so an STTV row on a document outside the diary gives it an empty
one. A document meant to have an empty or zero diary row (rare) gets that
diary row itself; the STTV row then goes with it. An invoice or note outside the
diary has no STTV row, and its comment is not written (`build.py` warns).
`check_import.py` flags an STTV row without a diary row. A bank statement is
the exception: its type (200) is not a ДДС document, and its STTV rows with
code 0 only carry the comments.

The comment: the converters remove `|`, write line breaks as spaces and cut
it at 255 characters. An imported bank document showed only the first 200 in the
program, „Универсален импорт. “ in front included — 180 of the comment itself. Leave quotes out — they can confuse the reading of the
file (`build.py` warns, the office, 14.12.2026). For a протокол the office
writes the invoice's number, „ф. <номер>“ — the protocols' default.

A протокол за самоначисляване is the one document with both a Prod and a POK row.
Its number is the client's own series: consecutive, with no gap, on from the
last protocol in Счетоводство Плюс. Accountants also make protocols by hand,
so the last number is asked for every file (`build.py --last-protocol`) and
never kept (the user, 14.12.2026). Счетоводство Плюс lists the protocols by
date, so the numbers follow the dates; a protocol is never dated before its
document. `check_import.py` names the gaps, the repeats and the numbers out of
date order in a protocols file, and the number that must come before it.

## ДДС вид codes written by the converters

Sales (Prod): 0 (20%), 5 (9%), 3 (износ 0%), 2 (ВОД), 1 (освободени),
6 (other 0% columns, or several columns at once), 4 (ВОП / чл.82 / к.16).
Purchases (POK): 1 пълен ДК, 2 частичен ДК, 0 без ДК, 3 различна основа /
обратно начисляване / смесено. STTV: sales 0, 8 (ВОД), 7, 10; purchases 0 or 9;
protocols 5.

## The review workbook

Beside every file `build.py` writes `<file>_pregled.xlsx` (`review.py`), for the
accountant to check the conversion:

- **Преглед** — the file, the ledger totals, the warnings, what is unusual,
  what was left out;
- **Документи** — the file flattened: one row per document, its lines side by
  side under the field names of the specification (Poreden_No_Doc1, VidDoc,
  NoDoc … D'Smetka', ASubSm, PNomer, Value … DO_All · к.9 …). „%“ is an empty
  field, as in the office's own working sheets; an empty cell is a field that
  line does not have. A row „Общо“ sums the ledger columns;
- **Сметки** — every account booked, with its side, documents, amount and the
  partners' groups; then what is unusual (`unusual.md`);
- **Източник** — the client's rows at their own rows and columns, each with
  the document it went into; a row with data in no document is yellow, a
  document not written red;
- **Полета** — what each field means.

The workbook is for reading: a correction goes into the documents, the
mapping or the profile, and the file is built again. For a file another
program wrote: `review.py <file>.txt`.

## Reading a rejected or unknown file

Run `check_import.py <file>`: it reports the encoding (UTF-8 is the usual reason
for unreadable Cyrillic), unbalanced statements, rows that do not split into
5-field blocks, the missing closing `0`, and the diary totals.

Счетоводство Плюс stopping at the **last** statement with „Прекратен поради
грешка“ and no reason is the missing closing `0`, not that statement: the
accountants lost time changing its партида, operation and account before
finding it.

„Дублиран документ“: a document of the file is already in the program,
imported before. The import stops at the first such document and imports none
after it — the program's manual says so, and the user has seen it (В-39). Before
a new attempt, delete that document in the program, or leave it out of the
file.

A file made or edited by hand: check it before the import. With `--compare`
it shows the first lines where two files differ — useful against a file the web
application wrote for the same source.

**The program's import log.** After an import Счетоводство Плюс gives a text
file, `Import_<дата>.txt` (in the office's folders it lies beside the imported
file). The program's manual says it holds the number of documents booked and
the documents it could not read, with the reason, and asks you to check that
number against the file: `check_import.py` prints „документи: N“. Its lines:
the file's path, „Начало: …“, one line per статия — `Док. No: N,Статия: M O.K.
ID = …` — and „Край: …“. When a статия opened a партида, its line goes on with
`Нови Партиди: См.:<сметка>,ПодСм.:<код>,П.№:<код>, Име: <име>`. Ask for it
after an import that matters:
- every статия should be O.K.;
- a sales or purchases file opens a партида for each invoice
  („<номер>/<дата>“);
- a file that only closes партиди — a bank statement, an offset — should open
  none, apart from the advances the accountant chose to book so. Any other
  „Нови Партиди“ line there is a payment that found no invoice and now waits
  on a партида of its own.
