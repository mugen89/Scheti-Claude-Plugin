# Икономически показатели (ratios)

The usual ratios of a company's rentability, efficiency, liquidity, financial
autonomy and inventory turnover, from its баланс and ОПР. They are not filed.
The accountant uses them for the owners, a bank or an analysis. The plugin
computes them from the report's баланс and ОПР: `report.py … --only ratios`,
the workbook „Показатели … .xlsx“, and the skill `pokazateli`.

## Contents
1. The ratios
2. The inputs
3. The year before, a shorter period
4. The workbook

## 1. The ratios

`data/ratios.csv`, with the inputs in §2:

| group | ratio | formula |
|---|---|---|
| Рентабилност | на приходите от продажби (КРПП) | ФР / НПП |
| | на собствения капитал (КРСК) | ФР / СК |
| | на пасивите (КРП) | ФР / Пас |
| | капитализация на активите (ККА) | ФР / СА |
| Ефективност | на разходите (КЕР) | ОП / ОР |
| | на приходите (КЕП) | ОР / ОП |
| Ликвидност | обща (КОЛ) | КА / КЗ |
| | бърза (КБЛ) | (КВ + КИ + ПС) / КЗ |
| | незабавна (КНЛ) | (КИ + ПС) / КЗ |
| | абсолютна (КАЛ) | ПС / КЗ |
| Финансова автономност | автономност (КФА) | СК / Пас |
| | задлъжнялост (КЗД) | Пас / СК |
| Обращаемост на запасите | времетраене на един оборот, дни (ВО) | СМЗ × Дни / НПП |
| | брой обороти (БО) | НПП / СМЗ |
| | заетост на запасите (КЗМ) | СМЗ / НПП |

The definitions are the usual ones. Books and practices differ in places,
which the accountant confirms (ВО-09):
- **Пас** is the liabilities (sections В of the пасив) or all the capital
  borrowed;
- the days of a shorter period;
- whether receivables count in the immediate liquidity.

## 2. The inputs

| input | what | from |
|---|---|---|
| ФР | the result of the period | баланс П-А-VI (= the ОПР's result) |
| НПП | net revenue from sales | ОПР П-1 |
| ОП, ОР | total income, total expenses | ОПР П-общо, Р-общо |
| СК | equity | баланс П-А |
| Пас | liabilities | баланс П-В |
| СА | the real assets: total assets less capital subscribed but not paid | баланс А − А-А |
| КА | current assets | баланс А-В |
| КЗ | liabilities due within one year | баланс П-В, the part due within a year |
| КВ, КИ, ПС, МЗ | receivables, short-term investments, cash, inventories | баланс А-В-II, III, IV, I |
| СМЗ | the average inventories: (start + end) / 2 | баланс А-В-I at both dates |
| Дни | the days of the period: 360 a year, 30 a month | the period |

## 3. The year before, a shorter period

- The year before needs last year's ОПР in the client's file
  (`dates.<end of last year>.opr`). Without it, the ratios that use the ОПР
  show „—“ for that year.
- An average needs the баланс a year earlier still, so the turnover ratios show
  „—“ for the year before.
- For a period shorter than a year, the days are 30 per month. The turnover
  in days then compares a part of the year's revenue with the inventories.
  Change the yellow cell when the accountant counts it otherwise.

## 4. The workbook

| sheet | what |
|---|---|
| Показатели | every ratio for the period and the year before, its formula in words, the change |
| Изходни данни | every input as a formula over „Баланс“ and „ОПР“. A switch (yellow, a drop-down) takes them in thousands, as the forms are filed, or to the cent. The days are a yellow cell. |
| Баланс, ОПР | the forms' lines, both dates |
| Контроли, Указания | the checks (the баланс's result is the ОПР's; the current assets add up), the guide |

A ratio whose divisor is zero shows „—“. The values are formulas, so a changed
input or the switch recalculates everything.
