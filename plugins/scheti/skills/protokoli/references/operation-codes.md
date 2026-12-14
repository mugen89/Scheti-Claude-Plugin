# Operation codes („Счетоводни операции“) and the diary text

Every statement of an import file carries an operation code; every diary row
(Prod, POK) carries a text. They are two different things: the code is one of
the program's operations, the text is what the VAT diary — and НАП — gets.

## Contents
- 1. The code is the program's
- 2. Which code: by the account, confirmed once
- 3. The diary text (к.8) goes to НАП
- 4. Where the accountant sees them
- 5. The program's codes

## 1. The code is the program's

The codes are Счетоводство Плюс's own „Счетоводни операции“: one list, the
same for every client (§5, 131 codes, spelt as the program spells them). A code
outside the list is flagged (U-09, `unusual.md`): ask whether the program has it.

`python <scripts>/operations.py list [текст]` prints the list, or the codes
whose name has the text.

## 2. Which code: by the account, confirmed once

Which code a client's documents get is the accountant's choice. Usually it is
the first three digits of the document's main account — the revenue account in
sales, the expense, stock or asset account in purchases:

| account | code | the program's name |
|---------|------|--------------------|
| 7031 | 703 | Приход от продажба на услуги |
| 602 | 602 | Разход за външни услуги |
| 3041 | 304 | Покупка на стоки |

Sometimes it is another:
- протоколи: 459 „Самоначислен ДДС“ (the plugin's default);
- an account whose three digits are no code (205, 206…), or a code whose name
  does not fit the document (account 204 gives code 204 „Увеличаване стойността
  на Дълготраен актив“): show the name and ask.

`python <scripts>/operations.py propose <account…> [--kind …]` gives the usual
code with the program's name, so the accountant sees at once whether it fits.

The payment statement (статия 2, cash) has its own code: ask. The cash codes of
the list are 501 / 502 (приход каса), 505 / 506 (разход каса), 902 „Изплатено в
брой“ and 903 „Плащане в брой“.

Ask once per client, with the other questions, as a да / не question with the
proposed code and its name („Код 703 „Приход от продажба на услуги“ за сметка
7031?“). Keep the answer in the profile (`operation`, `cash.operation_code`)
and use it from then on without asking. An AI Accounting export brings its own
codes: the operations table shows them, ask only about a flagged one.

## 3. The diary text (к.8) goes to НАП

The text of the Prod / POK row is дневник column 8, „вид на стоката /
услугата“. It is not the program's name of the code: Счетоводство Плюс takes it
into the дневник as written, and from there it goes to НАП. At most 30
characters — a longer one is cut, with a warning.

The program's name of the code (what AI Accounting writes, e.g. „Приход от
продажба на услуги“) names the booking, not what was sold or bought. Suggest a
short description instead, like the office's own:
- „Подновяване КУКЕП“
- „Счет. обслужване и заплати“
- „ДДС чл.82 - AI Anthropic“ (a protocol)

Ask once per client how the text should be, and keep the answer in the
profile's `notes`, with the date:
- **one text for all** documents (or per kind of line): the profile's or the
  line's `operation.name`;
- **a short description per document**: propose one from each document's lines
  and partner, at most 30 characters, and show them for confirmation (the
  questionnaire when there are many). Write each into its document as
  `"operation": {"name": "…"}` — the code still comes from the lines or the
  settings;
- **from a column of the source**: a mapping with `operation.name` on the
  document. Check the texts the build cut.

A protocol takes `"operation": {"name": "…"}` for both diaries; `name_sales` /
`name_purchases` give each diary its own.

## 4. Where the accountant sees them

`build.py` (and `insights.py`) print **„Операции във файла“** under the
accounts table: one row per statement (основна / плащане), code and diary text
— with the program's name of the code, the accounts, the number of documents
and a note:
- „текстът е наименованието на операцията“ — the text only repeats a code's
  name (§3);
- „по сметката обичайно …“ — the code is not the account's three digits (fine
  when the accountant chose it);
- „кодът не е от „Счетоводни операции“ на програмата“ — U-09.

The review workbook has the same table as the sheet „Операции“, with the
documents of each row. Show the table at the hand-over (`interaction.md` §5).

## 5. The program's codes

| code | name |
|------|------|
| 101 | Начисляване на записан капитал |
| 102 | Внасяне на основен капитал |
| 103 | Изменение на капитала |
| 112 | Отписване на преоценъчен резерв |
| 121 | Покриване на загуба |
| 122 | Разпределена печалба |
| 123 | Пренасяне на финансов резултат от минали години |
| 151 | Получен кредит |
| 152 | Погасяване на кредит |
| 159 | Лизингова вноска |
| 200 | Придобиване на Дълготраен актив |
| 201 | Покупка на Дълготраен актив чрез финансов лизинг |
| 203 | Заприхождаване на дълготраен актив |
| 204 | Увеличаване стойността на Дълготраен актив |
| 211 | Подобрение на нает дълготраен актив |
| 212 | Преоценка/обезценка на отчетна стойност |
| 213 | Преоценка на натрупана амортизация |
| 214 | Отписване на Дълготраен актив |
| 215 | Отписване на амортизация |
| 220 | Придобиване на участие в дъщерни или асоциирани предприятия |
| 223 | Продажба на участие в дъщерни или асоциирани предприятия |
| 224 | Трансформация на земя или сграда в инвестиционен имот |
| 231 | Възникнала репутация |
| 232 | Обезценка/Амортизация на репутация |
| 301 | Заприходени/Приети стоково-материални запаси |
| 302 | Покупка на материали |
| 303 | Заприходена готова продукция |
| 304 | Покупка на стоки |
| 305 | Върнати стоково-материални запаси |
| 306 | Вътрешен трансфер на стоково-материални запаси |
| 307 | Влагане на стоково-материални запаси в производство |
| 308 | Реализация на стоково-материални запаси |
| 309 | Обезценка / Корекция на обезценка на стоково-материални запаси |
| 310 | Заприходени излишъци на стоково-материални запаси |
| 311 | Отписани липси/брак на стоково-материални запаси |
| 401 | Плащане на доставчик |
| 402 | Аванс по доставка от доставчик |
| 411 | Плащане от клиенти |
| 412 | Аванс от клиент |
| 420 | Начисления и удръжки по граждански договори |
| 421 | Начисления и удръжки по трудови договори |
| 422 | Отпуснат служебен аванс |
| 423 | Отчетен служебен аванс |
| 424 | Изплатени възнаграждения |
| 425 | Изплащане на дивиденти |
| 428 | Начислена авансова вноска за корпоративен данък |
| 429 | Платена авансова вноска за корпоративен данък |
| 430 | Възстановен данък |
| 431 | Прихващане на данък |
| 432 | Допълнително установени данъчни и осигурителни задължения по ревизионен акт |
| 433 | Активи и пасиви по отсрочени данъци |
| 444 | Вземане по съдебен спор |
| 445 | Присъдено / Отхвърлено вземане по съдебен спор |
| 451 | Начислени местни данъци и такси |
| 452 | Начислен Корпоративен данък |
| 453 | Платен данък |
| 455 | Начислен патентен данък |
| 457 | Начислено мито/акциз |
| 458 | Начислен алтернативен данък / данък при източника/ данък върху разходите |
| 459 | Самоначислен ДДС |
| 461 | Платени осигуровки |
| 487 | Плочено вземане от дебитори |
| 488 | Плащане на доверители (при инвестиционни посредници) |
| 489 | Плащане от доверители |
| 490 | Платена гаранция/обезпечение по договор |
| 491 | Получена гаранция/обезпечение по договор |
| 492 | Върната гаранция/обезпечение по договор |
| 493 | Начислени социални осигуровки на самоосигуряващ се |
| 494 | Получени парични средства от кредитор |
| 495 | Продажба/Покупка на вземане (цесия) |
| 496 | Смяна на кредитор (при цесия на задължение от страна на кредитор) |
| 497 | Платено задължение към кредитор |
| 498 | Предоставени парични средства на дебитор |
| 501 | Приход каса в лева |
| 502 | Приход каса във валута |
| 503 | Внесена сума в банкова сметка в лева |
| 504 | Внесена сума в банкова сметка във валута |
| 505 | Разход каса в лева |
| 506 | Разход каса във валута |
| 507 | Блокиране на парични средства |
| 508 | Възстановени блокирани парични средства |
| 511 | Покупка на Краткотрайни финансови активи |
| 512 | Продажба на Краткотрайни финансови активи |
| 513 | Прехвърляне на суми по собствени сметки |
| 530 | Изтеглена сума от банкова сметка в лева |
| 540 | Изтеглена сума от банкова сметка във валута |
| 542 | Покупка на валута |
| 543 | Продажба на валута |
| 601 | Разход за материали |
| 602 | Разход за външни услуги |
| 603 | Разход за амортизации |
| 606 | Разходи за данъци, такси и други подобни |
| 607 | Разход за провизия |
| 608 | Разход от последваща оценка на пасиви и активи |
| 609 | Друг разход |
| 611 | Отчитане на себестойност на продукция |
| 613 | Разход за придобиване на Дълготраен актив |
| 616 | Разход за ликвидация на Дълготраен актив |
| 621 | Финансов разход |
| 623 | Разход по операция с инвестиции |
| 624 | Валутни разлики |
| 651 | Начислен разход за бъдещ период |
| 652 | Признаване на разход за бъдещ период като текущ |
| 691 | Извънреден разход |
| 692 | Отписване на вземане |
| 701 | Приход от продажба на продукция |
| 702 | Приход от продажба на стоки |
| 703 | Приход от продажба на услуги |
| 704 | Приход от наем |
| 705 | Приход от продажба на Дълготрайни активи |
| 706 | Приход от продажба на материали |
| 707 | Приход от финансиране |
| 708 | Приходи от Ликвидация и Несъстоятелност |
| 709 | Друг приход |
| 721 | Финансов приход |
| 723 | Приход от операции с инвестиции |
| 751 | Начислен приход за бъдещ период |
| 752 | Признаване на приход за бъдещ период като текущ |
| 791 | Извънреден приход |
| 792 | Отписване на задължение |
| 800 | Прикючвателни операции по ДДС |
| 801 | Приключвателни операции |
| 802 | Прехвърляне на салдо по счетоводни сметки |
| 803 | Дарение |
| 820 | Сторно |
| 821 | Корекция на сделка |
| 840 | Прихващане на насрещни задължения |
| 902 | Изплатено в брой |
| 903 | Плащане в брой |
| 910 | Друга счетоводна операция (в "коментар" към операцията се описва за какво се отнася) |
| 915 | За уточняване |
