# Отчет за приходите и разходите (ОПР) — how it is built

The income statement of a company that applies the НСС: its forms, how the
period's entries become its lines, how the result is computed, and how it ties
to the balance and to the tax return.

- The lines, their codes and the forms: `../data/income-statement.csv`.
- The typical account → line rules: `../data/income-map.csv`, explained in
  `account-mapping.md`.
- The checks (О1–О16): `controls.md`.

The law is as of 18.12.2026: ЗСч (ДВ бр. 113/2026); СС 1 т. 17–21 and its
Приложения № 2 and № 3; СС 12; ЗКПО (ДВ бр. 110/2026). The line texts are the
standard's. Check them against the official form before the first release.

## Contents
1. The forms
2. What it is built from
3. The lines and their sources
4. The result
5. The abbreviated forms
6. Closing the year — the order
7. Ties to the balance, the tax return and the НСИ
8. An ОПР during the year

## 1. The forms

- **Two-sided, by the nature of the expenses** (СС 1 т. 18.1, Прил. № 2).
  - Раздел А holds the expenses: Р-1 … Р-12.
  - Раздел Б holds the revenue: П-1 … П-10.
  - The plugin's default: it is the usual form under the НСС.
- **One-sided, by function** (т. 18.2, Прил. № 3): Ф-1 … Ф-15. It needs the
  client's split of costs by function (production, selling, administration),
  which comes from its 61x accounts. Not before the samples show how a client
  books.
- **The form is kept** from year to year. A change, and why, goes into the
  приложение (т. 10.2; О10).
- **Abbreviated forms** (§5):
  - micro: at least 8 lines, М-1 … М-8;
  - small: may merge lines into „Брутен финансов резултат“.

  Whether the office uses them: ВО-02.
- **An ЕТ** with net revenue ≤ 130 000 € and no audit may present only the ОПР
  (ЗСч чл. 29 ал. 3).

**Net revenue from sales** is the sales of products, goods and services, less
trade discounts, VAT and other taxes linked directly to the revenue (ЗСч § 1
т. 11). It is П-1 here, and it is one of the three figures that set the
category, the audit and the 130 000 € limits (`annual-report.md`).

## 2. What it is built from

The ОПР shows the period's revenue and expenses (СС 1 т. 20.2). They are the
**movements** of the revenue and expense accounts during the period, not their
balances. Four amounts come from other accounts:

- а) the taxes on profit charged for the period;
- б) the change in the inventories of products and work in progress;
- в) the costs of assets built in-house;
- г) the carrying amount of the assets sold.

The movements leave out the entries that only carry amounts within the
closing. They keep everything else, a correction included: a storno on an
expense account reduces the expense. The entries left out are:
- the closing of revenue and expenses to 123 (Дт 7xx / Кт 123, Дт 123 / Кт 6xx);
- the distribution of the costs by element (60x) to the costs by activity
  (Дт 61x / Кт 60x) and to the assets built in-house (Дт 613 / Кт 60x).

So the ОПР is built from the entries with their counter-accounts: the
хронология, or the главна книга's correspondences. The оборотна ведомост alone
is not enough once there are closing or distribution entries. It is the check
that the entries are complete.

## 3. The lines and their sources

The typical rules are in `income-map.csv`. What needs a word:

- **Expenses by element** (60x) give Р-2 … Р-5:
  - 601 and 602 → Р-2 а / б;
  - 604 and 605 → Р-3 а / б;
  - 603 → Р-4 а-аа;
  - 608 → Р-4 а-бб or б, by its analytics;
  - 606 and 609 → Р-5;
  - 607 → Р-5 б.
- **Expenses booked straight on 61x**, not through 60x, have no line in the
  form by nature. The plugin warns (О16) and asks.
- **Financial expenses** (62x) → Р-6 and Р-7. The negative exchange
  differences (624) are the „в т.ч.“ of Р-6.
- **Revenue** (70x, 72x) is the credit movements, net of discounts and returns:
  - 701, 702 and 703 → П-1 а / б / в;
  - 704 … 709 → П-4. Rent is in П-1 в when renting is the main business (НСИ
    always has it there: ВО-23);
  - 708 → П-4 „в т.ч. приходи от финансирания“;
  - 722 → П-5;
  - 721, 723 → П-7, or П-6 when they come from non-current investments and
    loans;
  - 724 → П-7 в;
  - 725, 729 → П-7.
- **The carrying amount of what was sold** (т. 20.2 „г“). In the usual
  Bulgarian practice it is debited to the revenue account:
  - goods: Дт 702 / Кт 304;
  - materials: Дт 706 / Кт 302;
  - fixed assets: Дт 705 / Кт 20x (and 21x).

  The revenue line takes the sale price. These debits are the carrying amount
  and go to **Р-5 а**.
- **Products sold are different.** Their cost (Дт 701 / Кт 303) is no line of
  the form by nature. The costs are already in the elements, and the change in
  inventories corrects them. A real client's report confirmed it.
- **The change in inventories** (т. 21.3) is (opening 303 + 611) − (closing
  303 + 611).
  - A positive result is a decrease: Р-1. A negative one is an increase: П-2.
  - Leave out the products and work in progress written off or missing at the
    company's expense, the surpluses found, and the revaluation decreases and
    later increases.
  - So it is computed from the entries, not the balances: what went into 303
    and 611 from the elements, less the cost of the products sold and the work
    in progress closed (`account-mapping.md` §3). The difference from the
    balances is the entries left out: list them for the accountant.
- **Assets built in-house** (П-3) are the costs collected on 613 in the period
  from the elements (Дт 613 / Кт 60x). Those costs stay in Р-2 … Р-5. П-3
  balances them.
- **Taxes on profit** (Р-10) are the current tax plus the change in the
  deferred taxes (СС 12 т. 6.3, 7.1–7.6).
  - The current tax: Дт 123 / Кт 4521.
  - The deferred taxes: Дт 123 / Кт 494 is an expense, Дт 494 / Кт 123 an
    income. Deferred taxes on items in equity go to equity, not here.
  - These entries are made against 123, not through an expense account. They
    come from the хронология.
  - For an ЕТ, the tax under ЗДДФЛ is here too (т. 21.8).
- **Taxes in place of the corporate tax** (alternative taxes under ЗКПО, the
  patent tax) → Р-11 (т. 21.8; О11).
- **The tax on expenses** (representation, social expenses in kind …) is not a
  tax on profit. It is final and stays in Р-5 through 606 (ЗКПО чл. 204, 206;
  О15).
- **No offsetting** of revenue and expenses (т. 6.2). The exceptions: a
  standard requires or allows it, or both come from one transaction and the
  amount is immaterial.

## 4. The result

```
Общо разходи = Р-1 + … + Р-7          Общо приходи = П-1 + … + П-7
Δ = Общо приходи − Общо разходи
Δ ≥ 0:  Р-8 = Р-9 = Δ       (печалба от обичайна дейност = счетоводна печалба)
Δ < 0:  П-8 = П-9 = −Δ      (загуба от обичайна дейност = счетоводна загуба)
R = Δ − Р-10 − Р-11
R ≥ 0:  Р-12 (Печалба) = R
R < 0:  П-10 (Загуба) = −R
Всичко А = Общо разходи + Р-10 + Р-11 + Р-12  =  Всичко Б = Общо приходи + П-10
```

- The profit from ordinary activity is the profit before the taxes on profit
  (т. 21.1–21.2). Since 2016, when the extraordinary items were removed, it
  equals the accounting profit.
- Only one line of each pair carries an amount: Р-8 / П-8, Р-9 / П-9,
  Р-12 / П-10 (О3).
- The form's words for П-10, „9 + ред 10 и 11 от раздел А“, describe a loss
  before tax. When there is a profit before tax but the taxes exceed it, R is
  negative while П-9 is empty. The rule above covers that case:
  `tests/reporting_data.py` checks „Всичко“ А = Б for it.
- The result is the balance of 123 after the tax: П-А-VI in the balance (О1).

## 5. The abbreviated forms

**Micro** (СС 1 т. 20.4): at least these 8 lines.

| | line | from the full form |
|---|---|---|
| М-1 | Нетни приходи от продажби | П-1 |
| М-2 | Други приходи | П-4, and, until ВО-02 is answered, П-2, П-3, П-5, П-6, П-7 |
| М-3 | Разходи за суровини, материали и външни услуги | Р-2 |
| М-4 | Разходи за персонала | Р-3 |
| М-5 | Разходи за амортизации и обезценки | Р-4 |
| М-6 | Други разходи | Р-5, and, until ВО-02, Р-1, Р-6, Р-7 |
| М-7 | Разходи за данъци | Р-10 + Р-11 |
| М-8 | Финансов резултат | the result |

The standard does not say where the financial items and the change in
inventories go in the micro form. „Други приходи / Други разходи“ is the
practical reading, unless a line of its own is added (т. 11.2). The accounting
policy should fix it.

**Small** (т. 20.5) may merge lines into one, „Брутен финансов резултат“:
- by nature: П-1 + П-2 + П-3 + П-4 − Р-1 − Р-2;
- by function: Ф-1 − Ф-2 + Ф-6 (the lines Ф-1, Ф-2, Ф-3 and Ф-6).

The other lines stay. On which side of the two-sided form the merged line
stands when it is negative: ВО-02.

## 6. Closing the year — the order

1. **Every document of the year is booked**, with the year-end accruals:
   - depreciation, provisions, impairment;
   - unused leave;
   - prepaid expenses and deferred income;
   - the revaluation of the foreign-currency items at the report date (СС 21).
2. **Check the оборотна ведомост** before the closing (К2, К10, К11).
3. **Distribute the elements** (60x) to the activities (61x) by the accounting
   policy, if the client uses 61x.
4. **Close the costs to 123:**
   - Дт 123 / Кт 611 (the part sold), 614, 615 and 62x;
   - what stays on 611 is work in progress;
   - 613 is capitalized.
5. **Close the revenue:** Дт 70x, 72x / Кт 123.
6. **The оборотна ведомост after the closing**, before the tax: the revenue and
   expense accounts are zero, and 123 is the accounting profit or loss.
7. **The tax return** (ГДД, ЗКПО чл. 92):
   - the accounting result before the taxes on profit is adjusted by the tax
     differences;
   - the rate is 10 % for 2025–2027;
   - the advance payments are deducted;
   - filed from 1 March to 30 June, with the tax paid by 30 June.
8. **Book the tax:**
   - Дт 123 / Кт 4521;
   - the deferred taxes: Дт 123 / Кт 494, or Дт 494 / Кт 123.
9. **The ОПР** from the movements without the closing entries, plus the four
   amounts of §2. Its result equals the balance of 123 (О1).

## 7. Ties to the balance, the tax return and the НСИ

- **The balance.** The result is П-А-VI and the balance of 123 (К3, О1). The
  change in inventories ties to 303 and 611 in the two balances (О5).
- **The tax return** (ГДД, образец 1010 for 2025, част V; ЗКПО § 1 т. 16 ДР):
  - ред 1 = Общо приходи (П-1 … П-7);
  - ред 1.1 = П-1;
  - ред 2 = Общо разходи (Р-1 … Р-7);
  - ред 3.1 / 3.2 = ред 9 of the ОПР, the result before the taxes on profit.

  Р-10 is not in ред 2: the tax return starts from the result before the tax.
  The tax return is in leva and cents (2025) or in euro (2026), the ОПР in
  thousands. They are compared after rounding (О14).
- **The НСИ** (годишен отчет за дейността, ГОД, filed before the ГДД by 30
  June):
  - it carries the same ОПР on its own form and codes;
  - it is required from micro and small companies too.

  Later.

## 8. An ОПР during the year

For a month or a quarter the ОПР is built the same way, from the period's
movements:
- there are usually no closing entries yet;
- the tax is usually not booked;
- the change in inventories is computed from the period's entries, as for the
  year.

Say with the report that it is not a ГФО.
