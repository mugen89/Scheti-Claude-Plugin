# Годишен финансов отчет (ГФО) — what a company must present

What the annual financial statements of a company under the НСС consist of. How
much of them a company must present depends on its category. This file also
gives the currency, the deadlines around the ГФО, and the checklist the plugin
keeps.

- How the parts are built: `balance-sheet.md`, `income-statement.md`.
- The checks: `controls.md`.

The law is as of 18.12.2026, including the amendment of ЗСч in ДВ бр.
113/16.12.2026, which puts the thresholds and the fines in euro.

## Contents
1. The parts
2. The basis: НСС or МСС
3. The category
4. What each category presents
5. Audit
6. The currency
7. Deadlines
8. The checklist

## 1. The parts

The full set under the НСС (СС 1 т. 2):
1. счетоводен баланс;
2. отчет за приходите и разходите (ОПР);
3. отчет за собствения капитал (ОСК);
4. отчет за паричните потоци (ОПП);
5. приложение.

The minimum for every company is the баланс, the ОПР and the приложение (ЗСч
чл. 29 ал. 1). §4 gives the exceptions.

The plugin builds the баланс and the ОПР (the skill `otcheti`), and once the
accountant has gone through them and given them back, the приложение (`notes.md`,
`prilozhenie`). Each of these is a separate report, built only when it is asked
for, with its own skill:
- the ОСК, from the movements of groups 10–12 (`equity.md`, `sobstven-kapital`);
- the ОПП, by the direct method, which is the only one the НСС allows, from the
  хронология's correspondences of the cash accounts (`cash-flow.md`,
  `parichni-potoci`);
- the справка за дълготрайните активи of the НСИ report (`fixed-assets.md`,
  `dalgotraini-aktivi`);
- the economic ratios, an analysis that is not filed (`ratios.md`,
  `pokazateli`).

Not yet: the доклад за дейността.

The ГФО is drawn up at 31 December, for the calendar year (ЗСч чл. 27 т. 1).
A company founded during the year covers the period from its founding and has
no comparatives (СС 1 т. 7.3).

## 2. The basis: НСС or МСС

- **The НСС apply by default** (ЗСч чл. 34 ал. 1).
- **The МСС are mandatory** for banks, insurers, investment firms, funds,
  listed companies and similar (чл. 34 ал. 2). Other companies may choose them
  (ал. 4), and change the basis at most once (ал. 6).
- **The НСС are mandatory** in liquidation or insolvency, and for non-profit
  bodies (ЮЛНЦ) (чл. 35).

The plugin covers the НСС only. A client on the МСС is out of scope for now.

## 3. The category

**The rule** (ЗСч чл. 19–20):
- the category is set at 31 December;
- a company is in a category if it does not exceed at least 2 of its 3
  thresholds;
- it is large if it exceeds at least 2 of the 3 thresholds of a medium one.

**The thresholds** (ЗСч чл. 19 as amended by ДВ бр. 113/2026):

| category | balance-sheet total | net revenue | average staff |
|---|---|---|---|
| micro | ≤ 450 000 € | ≤ 900 000 € | ≤ 10 |
| small | ≤ 5 000 000 € | ≤ 10 000 000 € | ≤ 50 |
| medium | ≤ 25 000 000 € | ≤ 50 000 000 € | ≤ 250 |
| large | > 25 000 000 € | > 50 000 000 € | > 250 |

**The three figures:**
- the balance-sheet total is the sum of the assets;
- the net revenue is П-1 of the ОПР (§ 1 т. 11);
- the average staff is the average list number (§ 1 т. 11а). It is not in the
  books.

**A change of category** happens when two consecutive years fall outside the
current one. The new category applies from the third year (чл. 20).

**For 2026** the categories are set by the new criteria (§ 33 ПЗР, ДВ бр.
113/2026). How this combines with the two-year rule is not settled. The
Ministry of Finance's guidance is awaited.

**For the ГФО 2025**, the thresholds in leva apply (ДВ бр. 72/2024):

| category | balance-sheet total | net revenue | average staff |
|---|---|---|---|
| micro | 900 000 лв. | 1 800 000 лв. | 10 |
| small | 10 млн. лв. | 20 млн. лв. | 50 |
| medium | 50 млн. лв. | 100 млн. лв. | 250 |

**Of public interest (ПОИ)** (§ 1 т. 22): listed companies, banks, insurers,
pension companies, large investment firms and funds, energy and gas companies,
the railway companies, medium and large water companies.

**What the plugin does:**
- it computes the two figures it can: the assets from the balance, the net
  revenue from the ОПР;
- it asks for the average staff and the previous year's category;
- it shows what the figures suggest;
- the accountant confirms the category. It is never assumed silently.

## 4. What each category presents

| category | баланс | ОПР | ОСК, ОПП | приложение | доклад за дейността | публикуване |
|---|---|---|---|---|---|---|
| ЕТ, net revenue ≤ 130 000 €, not audited | not required | ✔ — may be the whole ГФО | — | — | no | **no** (ЗСч чл. 38 ал. 9 т. 1) |
| micro | abbreviated by sections | abbreviated, ≥ 8 lines | — | a note under the balance instead (СС 1 т. 24.3) | no, if not audited and the own-shares information is disclosed (чл. 42) | yes |
| small, not audited | abbreviated by sections and groups | abbreviated, may use „Брутен финансов резултат“ | optional | ✔ | no (чл. 42) | at least the баланс and the приложение (чл. 38 ал. 4) |
| small, audited | abbreviated or full | abbreviated or full | optional | ✔ | ✔ | the ГФО, the доклад and the auditor's report |
| medium | full | full | ✔ | ✔ + СС 1 т. 24.4 | ✔ | the same; АД, КДА, ООД also the distribution of the profit (чл. 38 ал. 5) |
| large, ПОИ | full | full | ✔ | ✔ + т. 24.4 (24.5 large); ЗСч чл. 30 | ✔ (ПОИ: + corporate governance statement) | as medium |

Basis: ЗСч чл. 29 ал. 1–9; СС 1 т. 16.24–16.25, 20.4–20.5, 24.3–24.5; чл. 37,
38, 42.

- **Anyone may present the full set** (чл. 29 ал. 8).
- **Micro investment companies and financial holdings** may not use the micro
  relief (чл. 29 ал. 5).
- **The note under the balance** of a micro company holds:
  - the contingent liabilities;
  - the advances and loans to the management;
  - the own shares (чл. 187д ТЗ).

## 5. Audit

Audited are (ЗСч чл. 37):
- **small** companies that exceed at least 2 of: 2 050 000 € balance-sheet
  total, 4 100 000 € net revenue, 50 average staff;
- **every medium and large** company, and every ПОИ;
- the companies for which a law requires it;
- the non-profit bodies in public benefit above their own thresholds.

An audited company presents its ГФО as audited, with the auditor's report.

## 6. The currency

| report | currency | comparatives |
|---|---|---|
| ГФО 2025 (report date 31.12.2025, before the euro) | thousands of leva | 2024 in thousands of leva |
| ГФО 2026 and after | thousands of euro (ЗСч чл. 23) | 2025 converted at 1,95583 лв. for 1 € |

From the Ministry of Finance's guidelines on ЗВЕРБ:
- **Converting a line:** the amount in leva ÷ 1,95583, rounded mathematically
  (т. 4.3). The conversion is done line by line (т. 4.5). How exactly the
  comparatives are converted: ВО-05.
- **The equity** is converted without reclassification (т. 4.8).
- **The exchange differences** from the conversion of the other items go to the
  ОПР of the conversion period, with the analytics „превалутиране“ (т. 4.6).
  They are recognized for tax purposes.
- **Earlier reports.** Reports dated before the euro stay in leva and are not
  restated (т. 2.4).
- **The приложение** of the first report in euro states why the presentation
  currency changed (т. 6.2).

## 7. Deadlines

For the ГФО 2026, drawn up in 2027:

| when | what |
|---|---|
| 31.12.2026 | the report date; the stock-take, unless net revenue ≤ 130 000 € (ЗСч чл. 28) |
| 1 March – 30 June 2027 | the annual activity report to the НСИ (ГОД), then the tax return (ГДД, in euro) with the ГОД's number |
| by 30 June 2027 | the corporate tax paid, after the advance payments |
| by 30 June 2027 | a company without activity: a one-time declaration instead of publishing |
| by 30 September 2027 | publication in the Търговски регистър (the application filed by then) |

- **The numbers are needed by 30 June.** The ГОД carries the balance and the
  ОПР, so they must be final by then, although the ГФО is published by 30
  September.
- **How the ГФО 2026 is filed.** НСИ announced on 17.12.2026 that its single
  entry point (ИСЕВТ) starts on 1.1.2027, under an ordinance just adopted. By the
  ordinance's draft it is the only channel for the ГФО, and НАП accepts the ГДД
  only after the ГОД is processed. The adopted text was not found: check it
  before filing.

## 8. The checklist

**Before:**
- the basis (НСС), the category (§3), the audit (§5) and the parts (§4) are
  set;
- the оборотна ведомост balances (К2);
- the revenue and expense accounts are zero after the closing (К5);
- 123 is the result (К3).

**The баланс:**
- АКТИВ = ПАСИВ, after rounding too (К1);
- the empty lines are left out (К16);
- negative amounts only where allowed (К13);
- the maturity split is given (К15).

**The ОПР:**
- the same form as last year (О10);
- the result = П-А-VI = 123 (О1);
- the tax is in its line (О6, О11, О15).

**The comparatives** equal last year's approved ГФО — for 2026 ÷ 1,95583 (К7,
О9).

**Presentation:**
- thousands of euro (from 2026);
- the identification;
- the date of preparation;
- the manager's and the compiler's names and signatures (К17, О13).

**The приложение** (`notes.md`):
- every line of the баланс and the ОПР with an amount is opened in it, for both
  years;
- nothing in it is still yellow; the date of approval is after the year's end;
- no ЕГН, birth dates or home addresses.

**Not the plugin's work**, but on the list:
- the доклад за дейността and the audit;
- the owners' decision approving the ГФО and the distribution of the profit;
- the publication;
- the ГДД, and the ГОД beyond справки 4–8 (`god-nsi.md`).
