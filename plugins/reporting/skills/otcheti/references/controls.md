# The checks — balance (К) and ОПР (О)

Every report the plugin builds runs these checks and shows their outcome with
the report.

| kind | meaning |
|---|---|
| **blocking** | the report is not final while it fails: show the reason and ask |
| **warning** | the report can stand, but the accountant sees it |
| **reminder** | the books cannot show it: the plugin asks the accountant to confirm |
| **cosmetic** | the plugin fixes it itself |

During the year (`balance-sheet.md` §6) some year-end checks do not apply: К4,
К5, О4, О6. The plugin says which.

## Balance

| № | check | kind | basis |
|---|---|---|---|
| К1 | СУМА НА АКТИВА = СУМА НА ПАСИВА, for both years, after rounding too | blocking | СС 1 Прил. № 1 |
| К2 | The оборотна ведомост balances: debit = credit for the opening balances, the movements and the closing balances | blocking | — |
| К3 | П-А-VI = the ОПР's result = the closing balance of 123 | blocking | СС 1 т. 20.3 |
| К4 | The opening balance of 123 is zero: last year's result was moved to 121 / 122 | warning | — |
| К5 | Groups 60, 61 (except 611 and 613), 62, 70 and 72 are zero after the closing | blocking | — |
| К6 | Every account with a balance has a line in the balance or the ОПР; group 9 is outside both | blocking | — |
| К7 | The previous year's column equals the current column of last year's approved ГФО — except a correction of an error (СС 8), a change of form required by law (т. 7.4), and the conversion ÷ 1,95583 | blocking | СС 1 т. 5.1, 7.4 |
| К8 | The cash (А-В-IV) at the start and the end equals the ОПП's, when there is an ОПП | blocking | СС 7 т. 14 |
| К9 | Section П-А equals, group by group, the last line of the ОСК, when there is an ОСК | blocking | СС 1 т. 22 |
| К10 | Normal sides: groups 10, 15, 24 and 122 credit; groups 20–22 and 30 debit; 401 credit; 411 debit; 421 credit; 501 / 502 debit; 503 / 504 debit (else an overdraft); 4538 debit; no credit balances in groups 60–69 | warning | — |
| К11 | 4531 and 4532 are zero; 4538 / 4539 match the last VAT return | warning | — |
| К12 | The fixed assets match the stock-take, the depreciation the depreciation plan | reminder | ЗСч чл. 28 |
| К13 | Negative amounts only in П-А-V, П-А-VI, А-Б-I-3, and П-А-III where allowed | blocking | СС 1 т. 15.6 |
| К14 | Deferred taxes on one side only, net (except consolidated) | blocking | СС 12 т. 6.2 |
| К15 | Receivables over 1 year and liabilities до / над 1 година are given; in the small form, in total | blocking | СС 1 т. 13, 16.25 |
| К16 | Lines with no amount in both years are left out | cosmetic | СС 1 т. 11.4 |
| К17 | The identification, the currency („хил. евро“ from 2026), the date of preparation, the manager's and the compiler's names and signatures | blocking | СС 1 т. 8.3; ЗСч чл. 25 |

## ОПР

| № | check | kind | basis |
|---|---|---|---|
| О1 | The result (Р-12 or П-10; Ф-15; М-8) = П-А-VI = the closing balance of 123 | blocking | СС 1 т. 20.3 |
| О2 | Всичко А = Всичко Б (two-sided form) | blocking | СС 1 Прил. № 2 |
| О3 | Only one of Р-8 / П-8, of Р-9 / П-9 and of Р-12 / П-10 carries an amount | blocking | СС 1 Прил. № 2 |
| О4 | Groups 60, 61 (except 611 and 613), 62, 70 and 72 are zero after the closing | blocking | — |
| О5 | The change in inventories (Р-1 / П-2) matches Δ(303 + 611) in the balances, after the exceptions of т. 21.3 | blocking | СС 1 т. 21.3 |
| О6 | Р-10 = the current tax of the tax return ± the change in the deferred taxes (494) | blocking | СС 12 т. 6.3, 7.1–7.5 |
| О7 | The movements agree: 603 with the credit of group 24; 604 with 421; 605 with 454 and group 46; 701 with 303; 702 with 304; 705 with group 20; 706 with 302; 623 and 723 with group 51; 624 and 724 with 502 / 504 or the currency accounts; group 70 with group 41 | warning | — |
| О8 | With fixed assets other than land, there is depreciation (Дт 603 / Кт 24x) in every month | warning | — |
| О9 | The previous year's column equals last year's approved ОПР (for 2026 ÷ 1,95583) | blocking | СС 1 т. 5.1 |
| О10 | The form is last year's; a change is disclosed | warning | СС 1 т. 10.2 |
| О11 | Alternative and patent taxes are in Р-11 / Ф-14, not in Р-10 (an ЕТ: т. 21.8) | blocking | СС 1 т. 21.8 |
| О12 | П-1 is net revenue as ЗСч § 1 т. 11 defines it (no VAT, net of discounts); the category, audit and 130 000 € limits are computed from it | information | ЗСч § 1 т. 11; чл. 19, 28, 29, 37 |
| О13 | The currency („хил. евро“ from 2026), the date of preparation, the names and signatures | blocking | ЗСч чл. 23, 25 |
| О14 | The tax return: ред 1 = Общо приходи (П-1 … П-7); ред 1.1 = П-1; ред 2 = Общо разходи (Р-1 … Р-7); ред 3.1 / 3.2 = ред 9 — compared after rounding | warning | ЗКПО § 1 т. 16 ДР |
| О15 | The tax on expenses is in Р-5 (606), not in Р-10 / Р-11 | warning | ЗКПО чл. 206 |
| О16 | No expense booked straight on 61x (other than from 60x): the form by nature would lose it | warning | the plugin's own check |
