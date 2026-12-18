# Счетоводен баланс — how it is built

The balance sheet of a company that applies the Национални счетоводни
стандарти (НСС): its forms, how the closing balances become its lines, and what
a finished balance must meet.

- The lines, their codes and what each form shows: `../data/balance-sheet.csv`.
- The typical account → line rules: `../data/balance-map.csv`, explained in
  `account-mapping.md`.
- The checks (К1–К17): `controls.md`.

The law is as of 18.12.2026: ЗСч last amended by ДВ бр. 113/16.12.2026, СС 1
„Представяне на финансови отчети“ last amended by ДВ бр. 3/2016. The line texts
are the standard's (its Приложение № 1 and № 6). Check them against the official
form before the first release.

## Contents
1. The forms
2. The codes
3. From the оборотна ведомост to the lines
4. Lines with rules of their own
5. Presentation
6. A balance during the year
7. Not covered

## 1. The forms

| Company | Form | Basis |
|---|---|---|
| medium, large, of public interest (ПОИ) | **full**: sections (А–Г), groups (I–VI), articles (1–8) | ЗСч чл. 29 ал. 9; СС 1 т. 13, Прил. № 1 |
| small | may be **abbreviated to sections and groups**. Receivables over 1 year and liabilities до / над 1 година are shown in total | ЗСч чл. 29 ал. 6; СС 1 т. 16.25, Прил. № 6 |
| micro | may be **abbreviated to sections** (the lettered lines). A note under the balance replaces the приложение | ЗСч чл. 29 ал. 4; СС 1 т. 16.24, 24.3 |
| micro investment companies and financial holdings | may not abbreviate | ЗСч чл. 29 ал. 5 |
| ЕТ with net revenue ≤ 130 000 €, not audited | may present only the ОПР — no balance | ЗСч чл. 29 ал. 3 |

Any company may present the full form (чл. 29 ал. 8). Which form the office
uses for micro and small clients is ВО-02.

The abbreviated forms are sums of the full lines. So the plugin always computes
the full balance and prints the form asked for: sections only, sections and
groups, or everything.

## 2. The codes

The codes are the plugin's, not the standard's:
- **А** (актив) or **П** (пасив);
- then the section letter, the group's Roman numeral, the article's number.

For example, А-Б-II-1 is „Земи и сгради“. The „в т.ч.“ lines (земи / сгради,
в брой / в безсрочни сметки …) are rows of kind `part` under their article, with
a letter added: А-Б-II-1-а „земи“. A part is a breakdown of its article and adds
nothing to it beyond its own accounts.

## 3. From the оборотна ведомост to the lines

**The input** is the closing balances at the report date, by account and by
analytic (подсметка). For the ГФО these are taken after the closing entries and
after the income tax (СС 1 т. 15.2).

1. **Check the оборотна ведомост:**
   - debit equals credit for the opening balances, the movements and the
     closing balances (К2);
   - the revenue and expense accounts are zero after the closing (К5);
   - no balance has the wrong sign (К10).
2. **Route every balance to a line** by the account rules (`account-mapping.md`).
   The client's own rules, kept in its folder, come before the typical ones.
3. **Pure accounts** have one normal side. They go to their line whatever the
   sign. A balance of the wrong sign is a warning (К10), and an error when it
   makes a line negative that may not be negative (К13).
4. **Active-passive accounts** decide the line by the side of the balance: a
   debit balance is an asset, a credit balance a liability. These are the
   разчети (40x, 41x, 42x, 44x–46x, 49x) and the bank accounts 503 / 504.
   - The side is decided **per analytic** — per partner, per bank account —
     never on the account's net. A supplier who was overpaid is a receivable even
     when 401 as a whole is a credit: no offsetting (СС 1 т. 6.1).
   - It is decided per partner (подсметка), not per партида: one partner's
     invoices and payments net against each other.
   - If the export has no analytics, the plugin can only use the account's net.
     It says so with the report.
5. **Deferred taxes (494) are the exception: they are netted** over the whole
   account. A net debit goes to А-Б-IV, a net credit to П-Б-2 „в т.ч.
   отсрочени данъци“ (СС 12 т. 6.2; СС 1 т. 16.17–16.19). A consolidated report
   shows them gross.
6. **Correctives reduce their asset.** The accumulated depreciation (24x) and
   impairment (25x) map to the same line as the asset, with their credit
   balance. The line then shows the carrying amount, cost minus corrective
   (СС 1 т. 15.4). For example, 202 Дт 600 000 and 2412 Кт 144 000 give
   „Земи и сгради“ 456 000.
7. **Maturity.**
   - Receivables over one year are shown for each article in the full form, and
     in total in the small form.
   - Liabilities до / над 1 година are shown for each article and for the
     section.
   - The books rarely show maturity (ВО-04). Until the accountants answer, the
     plugin asks for the amounts over one year and does not guess them.
8. **The current result.** П-А-VI is the balance of 123: a credit is a profit, a
   debit a loss in parentheses. It must equal the ОПР's result (К3, О1).
9. **The comparatives** are the approved balance of the previous year (К7). For
   the ГФО 2026 they are converted to euro (§5).
10. **Round, drop the empty lines, check again** (§5).

**Completeness.** Every account with a balance ends up in the balance or in the
ОПР (К6). An account with no rule is not guessed: the plugin shows it and asks.
The off-balance accounts (group 9) are not in the balance. The приложение
discloses them (СС 1 т. 24.2 „г“).

## 4. Lines with rules of their own (СС 1 т. 16)

- **Current or non-current** follows the purpose at acquisition: the assets of
  the operating cycle and those held for sale are current, even beyond 12 months
  (т. 16.1–16.6).
- **„Концесии, патенти …“** holds only rights acquired for consideration or
  created in-house (т. 16.7).
- **„Земи и сгради“** includes the rights over real estate (т. 16.8).
- **Own shares** and holdings in associated and joint companies go only to the
  lines meant for them (т. 16.9–16.13).
  - „Предприятия от група“ are the parent and all its subsidiaries (СС 27).
  - The books show this only through analytics the accountant marks. By
    default the plugin assumes none.
- **„Облигационни заеми“** shows the convertible ones separately (т. 16.14).
  „Задължения по полици“ are bills of exchange and promissory notes (т. 16.15).
- **„Резерв, свързан с изкупени собствени акции“** is the reserve under чл. 187в
  ал. 4 ТЗ (т. 16.16).
- **Prepaid expenses and deferred income** go to А-Г and П-Г (т. 16.20–16.21).
- **„Записан капитал“**: a company that does not register its capital shows the
  contributions under its contract, paid or not (т. 16.22).
- **Investment property** belongs to „Дългосрочни инвестиции“ (т. 16.23).
- **An overdraft** is a credit balance on a bank account. It is not negative
  cash: it is a liability to a financial company (П-В-2).
- **Advances given** go by their subject: for НМА to А-Б-I-4, for ДМА to
  А-Б-II-4, for inventories to А-В-I-4 (ВО-03).

## 5. Presentation

- **Form and order.** Two sides, АКТИВ and ПАСИВ, in the order of the standard.
  - A finer breakdown is allowed if the structure is kept (СС 1 т. 7.5,
    11.1–11.2).
  - A new line only for content no existing line covers (т. 11.2).
  - Names and order change only when the nature of the business requires it
    (т. 11.3).
- **Empty lines.** A line with no amount in both years is left out (т. 11.4).
- **Negative amounts** are allowed only in:
  - П-А-V (непокрита загуба);
  - П-А-VI (загуба);
  - А-Б-I-3 (отрицателна репутация);
  - П-А-III, where a standard allows it.

  They are written in parentheses (т. 15.6, 7.6).
- **No offsetting** of assets and liabilities (т. 6.1), except the deferred
  taxes (§3).
- **Comparatives** for every line (т. 5.1–5.2). A newly founded company has none
  (т. 7.3).
- **Identification** (т. 8.3; ЗСч чл. 25 ал. 1):
  - name, legal form, seat and address, register and number;
  - individual or group;
  - the period, the report date and the date of preparation;
  - the currency and the precision;
  - „в ликвидация“ added to the name when so (СС 13 т. 3.8).
- **Signatures** (ЗСч чл. 25 ал. 2–5):
  - the manager and the compiler sign, with their names written;
  - electronic signatures are allowed;
  - a stamp is needed only where another law requires one.
- **Currency and precision.** Thousands of euro for the reports from 2026 on;
  the ГФО 2025 is in thousands of leva (ЗСч чл. 23). The standard does not say
  how to round: ВО-01.
- **The euro** (the Ministry of Finance's guidelines on ЗВЕРБ):
  - the 2025 comparatives in the 2026 report: each line ÷ 1,95583, rounded
    mathematically (т. 4.3, 4.5, 6.1) — and how exactly: ВО-05;
  - the equity is converted without reclassification. Rounding differences on
    the registered capital go to retained earnings or the uncovered loss
    (т. 4.8–4.9);
  - reports dated before the euro stay in leva (т. 2.4);
  - the приложение states why the presentation currency changed (т. 6.2).

## 6. A balance during the year

For a balance at a date inside the year (a management report), the revenue and
expense accounts still have balances, and 123 holds only what was closed. Then:

- The current result is 123 plus the balances of the revenue and expense
  accounts. The map sends 60, 61 (except 611 and 613), 62, 70 and 72 to П-А-VI.
  After the closing they are zero, so the same rules serve both cases.
- 611 is shown as work in progress. Before the closing that is only an
  approximation.
- 4531 / 4532 are not zero until the VAT is closed for the month. They are
  netted with the other VAT accounts (453x) into one receivable or payable, so
  the balance stays whole. К11 warns that the month's VAT is not closed.

Say these with the report. A balance during the year is not a ГФО.

## 7. Not covered

- **Under МСС** the report is the „Отчет за финансовото състояние“. Its form is
  not fixed by a template; МСС 1 sets its minimum lines.
- **The consolidated balance** sheet is a separate report.
- **The НСИ's version.** The annual activity report to the НСИ (ГОД) carries
  the same balance on its own form and codes.

All three come later.
