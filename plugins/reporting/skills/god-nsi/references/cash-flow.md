# Отчет за паричните потоци — прекият метод (ОПП)

The ОПП shows where the company's cash came from and went to in the period:
the receipts and payments of the cash accounts, by the lines of the form
(СС 1, Приложение № 3; СС 7 „Отчети за паричните потоци“). Medium and large
companies file it. A small company may file it, and a micro company does not
(`annual-report.md` §4). Under the НСС it uses only the direct method. The
plugin builds it from the хронология: `report.py … --only cashflow`, the
workbook „Парични потоци … .xlsx“, the skill `parichni-potoci`.

## Contents
1. The form
2. What is cash
3. From the entries to the lines
4. Investing and leasing: the supplier's invoices
5. The overdraft
6. Thousands, the year before, the checks
7. The workbook
8. The client's rules and amounts

## 1. The form

Three sections, each with receipts (постъпления), payments (плащания) and the
net flow (нетен поток), for the period and for the year before
(`data/cash-flow.csv`):
- **А. Основна дейност** (operating activities): customers and suppliers, staff,
  interest and fees, exchange differences, income taxes, distributions of
  profit, other;
- **Б. Инвестиционна дейност** (investing activities): non-current assets,
  short-term financial assets, interest and dividends received, acquisitions,
  exchange differences, other;
- **В. Финансова дейност** (financing activities): shares issued or bought back,
  owners' additional contributions, loans received or given, interest and
  dividends, lease payments, exchange differences, other.

Г = А + Б + В is the change of the cash; Д is the cash at the start, Е at the
end. Д and Е are the баланс's „IV. Парични средства“ at the two dates.

## 2. What is cash

A cash account is one whose debit balance the баланс puts on „IV. Парични
средства“: the client's balance rules decide. An account the client keeps out
of the cash, such as vouchers, is not cash: a payment into it is a flow like
any other.

## 3. From the entries to the lines

A flow is a correspondence of the хронология between a cash account and
another account, the counter-account:
- a debit to the cash account is a **receipt**, a credit is a **payment**;
- a correspondence between two cash accounts is a **transfer**: a deposit, a
  withdrawal, or a move between banks. It is not a flow. Transfers are listed
  apart.

The flows are added up by counter-account, partner and direction. Each group
goes to the line of its counter-account (`data/cash-flow-map.csv`: the longest
account prefix, then the direction). The client's own rules come first. The
typical lines include:
- suppliers, customers and VAT go to А-1;
- staff, their taxes and their social security go to А-3;
- bank fees go to А-4, and so does the interest on loans and leasing until
  the client's rule says В-4;
- exchange differences go to А-5;
- income tax goes to А-6;
- non-current assets paid directly, and assets sold (705), go to Б-1;
- loans go to В-3;
- capital goes to В-1.

A rule marked „to check“ is asked about (the sheet „Контроли“). The lines
that depend on what the payment was for include:
- an advance given (402), which may be for a non-current asset;
- a partner loan through 429 or 493;
- 499 („other creditors“), which is sometimes a loan.

**What СС 7 leaves to the firm** is asked once per client, when it has such
flows, and the answer goes into the client's file (§8). Its т. 8 lets the
interest and the dividends stand in either activity. The example at the end of
the standard only shows how it may be applied:

| the question | now | in the example of СС 7 |
|---|---|---|
| the interest on loans and leasing (621) | А-4 | В-4 |
| the dividends paid (425, 12x) | В-4 | А-7 |
| the VAT of the invoices for non-current assets (§4) | Б-1, with the asset | А-1, with the trade partners |

Ask the three in one message, each with both options. The приложение към ГФО
describes the ОПП by the lines the client's flows are on, so the answers are
its text too.

An entry with several accounts on both sides is one flow per cash line, with
all its counter-accounts named. When they all go to one line, it is that line.
Otherwise it goes to А-8 and is marked for the accountant.

## 4. Investing and leasing: the supplier's invoices

A supplier is paid through 401. The payment is investing only when the invoice
was for a non-current asset. So a supplier's payments in the period are split
by what its invoices of the period were for:
- **Б-1**, up to its invoices for non-current assets: the debits to the
  accounts that the баланс puts in section „Б. Нетекущи активи“, with their
  share of the VAT. When the client's file says that the VAT stands apart
  (`cash_flow_asset_vat` А-1, §8), only the asset is in Б-1;
- **В-5**, up to its invoices on 159: a lease's principal;
- **А-1**, the rest.

A customer's receipts are split the same way. Up to its invoices for assets
sold (705, with the VAT unless it stands apart), they go to Б-1.

Every such split is listed for the accountant to confirm. What the invoices of
the period cannot show is the accountant's to give as an amount (§8):
- an invoice of the year before paid this year;
- an advance invoice;
- a supplier who delivers both goods and assets.

## 5. The overdraft

The баланс's cash is only the debit balances. A cash account in credit is a
liability to the bank (П-В-2), such as an overdraft or a credit card, not
negative cash. The change of those credit balances in the period is a flow of
its own, in В-3 (loans received or repaid). Only with it does Г equal Е − Д.

## 6. Thousands, the year before, the checks

- **Thousands**: Д and Е are the баланс's thousands. Every receipt and payment
  is rounded by the largest remainder (ВО-01), so that the lines add up to
  Е − Д. Each thousand is a formula, `ROUND(the cent sheet's cell/1000, 0)`,
  plus or minus its correction.
- **The year before**: the ОПП cannot be rebuilt from this year's books.
  Last year's lines come from the client's file
  (`dates.<end of last year>.cash_flow`, from last year's ГФО), or the
  accountant fills the yellow cells. Last year's Д is worked out as Е − Г,
  where Е is this year's Д.
- **Checks**:
  - Е equals the баланс's cash, to the cent and in thousands;
  - the flows of the хронология equal the change of the cash accounts. If
    they do not, the хронология does not cover the whole period;
  - the „to check“ lines and the splits by invoices are listed for the
    accountant.

## 7. The workbook

| sheet | what |
|---|---|
| ОПП | the form in thousands, as filed |
| ОПП (EUR) | the same to the cent: every receipt and payment a SUMIFS over „Движения“ |
| Движения | the groups (counter-account, partner, direction) with their amount and line; the yellow „Ред“ is a drop-down (orange when changed) |
| Плащания | every flow, with its entry, document, cash account and group; the transfers between cash accounts |
| Парични сметки | the cash accounts: balances, debits, credits; the баланс's cash and the credit balances |
| Баланс | the баланс's lines, the source of Д and Е |
| Контроли, Списъци, Указания | the checks, the drop-down's list, the guide |

Changing a „Ред“ moves the amount and recalculates both forms. The choice stays
in that workbook until the workbook is given back (`workflow.md` §8). Then it
becomes the client's rule, or the client's amounts when one partner's flows are
put on several lines. Last year's ОПП typed in the yellow columns goes into the
client's file the same way.

## 8. The client's rules and amounts

In `reporting.json` (`outputs.md` §4):

```json
"cash_flow_rules": [
  {"account": "499", "line": "В-3", "note": "заем от свързано лице"},
  {"account": "401", "partner": "Доставчик Машини ООД", "direction": "плащане", "line": "Б-1"},
  {"account": "621", "line": "В-4", "note": "лихвите са във финансовата дейност"}
],
"cash_flow_asset_vat": "А-1",
"dates": {
  "2026-12-31": {
    "cash_flow_parts": [
      {"account": "401", "partner": "Строител ЕООД", "direction": "плащане", "line": "Б-1", "amount": "24000.00",
       "note": "аванс за сграда"}
    ]
  },
  "2025-12-31": {
    "cash_flow": {"А-1": {"in": "820000.00", "out": "760000.00"}, "В-3": {"out": "12000.00"}},
    "cash_flow_currency": "EUR"
  }
}
```

- `cash_flow_rules`: an account (prefix), optionally one partner of it and a
  direction (`постъпление`, `плащане` or ±), and the line. A rule wins over the
  typical one. A rule for a partner also turns off that partner's split by
  invoices. A rule that repeats the typical line („621“ → А-4) says that the
  accountant confirmed it, and the question is not asked again.
- `cash_flow_asset_vat`: the VAT of the invoices for non-current assets, `Б-1`
  with the asset or `А-1` with the trade partners.
- `dates.<date>.cash_flow_parts`: amounts. Up to `amount` of the partner's
  flows on the account go to the line, and the rest follows the rules.
- `dates.<end of last year>.cash_flow`: last year's ОПП, `in` and `out` per
  line, in euro (or in leva with `cash_flow_currency` BGN, converted at the
  fixed rate).

Partner names are compared without case and punctuation.
