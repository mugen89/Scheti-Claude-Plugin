# Accounts → lines — the mapping rules

How an account's balance or movements reach a line of the balance or the ОПР.
The rules are data:
- `../data/balance-map.csv` for the closing balances → the balance;
- `../data/income-map.csv` for the period's movements → the ОПР.

`tests/reporting_data.py` checks them on invented figures.

## Contents
1. Typical rules and the client's own
2. The balance map
3. The ОПР map
4. When no rule fits
5. What the accountant sees

## 1. Typical rules and the client's own

- **There is no mandatory chart of accounts** for companies outside the budget
  sector. ЗСч and the НСС do not impose one. Each company keeps its own
  individual chart (индивидуален сметкоплан) as part of its accounting policy.
- **The typical rules** follow the account numbering that most Bulgarian charts
  share. It is inherited from the former national chart of accounts: 101
  capital, 123 the current result, 20x fixed assets, 24x their depreciation,
  30x inventories, 401 suppliers, 411 clients, 453 VAT, 50x cash, 60x expenses
  by element, 70x revenue … The client's chart comes from Счетоводство Плюс's
  „Сметкоплан“ export.
- **A client's own rules** live in its folder, never in the plugin. They come
  before the typical ones, even a typical rule with a longer account. An account
  whose name or use departs from the typical numbering gets one. A rule the
  accountant changes in the review workbook becomes one.
  - A client's rule may name an **analytic** (a partner, a loan): then it takes
    only that analytic's balance, and the rest of the account follows the other
    rules. Advances on one account can go to two lines this way: those for fixed
    assets, and the others.
  - An **allocation** puts an amount of an account on a line, when the books do
    not show the split at all. The rest of the account follows the rules.
- In one real client's report, nearly a quarter of the balance-sheet accounts
  with a balance were placed otherwise than the typical rules place them. Most
  followed the client's own chart; the rest were partners netted per account
  (ВО-03). Expect client rules: a client's first report is where they are made.
- **The name of an account tells what its number cannot.** The number of a
  sub-account is the client's own: 4219 is the provision for unused leave at one
  client and something else at another. So a few typical rules go by the words in
  the name (the column `words`), before the number alone. They are always „to
  check“, and the report names the word they went by:

  | the account | its name says | where it goes |
  |---|---|---|
  | 42x, 46x, credit | провизия | П-Б-3, provisions: the unused leave and the contributions on it; not to the staff |
  | 604x, 605x | провизия | Р-5-б, provisions; not wages |
  | 45x | временни разлики, отсрочени данъци | А-Б-IV or П-Б-2-а, the deferred taxes, net; not a claim on the budget. Its entries against 123 go to Р-10 |
  | 50x | ваучери | А-В-II-4, other receivables; not cash, and not in the ОПП |

- **A rule marked `check = yes`** is a default that depends on the client: an
  advance's subject, a group company, a deposit's maturity … The plugin shows
  such accounts and has the accountant confirm them once for the client.

## 2. The balance map

| column | meaning |
|---|---|
| `account` | an account number or its start: `40` covers 401, 402, 4011 … |
| `words` | the rule is only for an account whose name has one of these words, at the start of a word (§1); empty: whatever the name |
| `side` | `Дт`: the rule takes debit balances; `Кт`: credit balances; `±`: either |
| `level` | where the side is decided. `analytic`: per analytic (подсметка — a partner, a bank account). `account`: on the account's net over all its analytics. `group`: on the net of every account under the rule's `account` (the VAT accounts 453x). Empty for `±` |
| `target` | the line code (`balance-sheet.csv`), a „в т.ч.“ part (counts in its article too), or `—`: not in the balance |
| `check` | `yes`: confirm for the client (§1) |
| `note` | for the accountant |

**The input holds each amount once.** The balances of the accounts that carry
postings, and of their analytics — never a total beside its parts. In an
оборотна ведомост where 205 and 2051 are both rows, the reader must know
whether 205 is an account of its own or the total of 2051 and its siblings.

**Which rule applies:**
1. a client's rule before a typical one;
2. among them, one that names the analytic;
3. then one for the words of the account's name;
4. then the longest `account` that the account starts with, among the rules for
   the balance's side or `±`. So 4538 takes the rule for 453, and 4521 the rule
   for 45.

**Analytics that do not add up.** When an account's analytics do not give its
balance (the program kept an analytic the account no longer has), the side
cannot be decided per analytic. The account is taken whole, on its net, and the
plugin says so.

**The amount it adds:**
- A target under АКТИВ (А-…) gets the debit balance as plus.
- A target under ПАСИВ (П-…) gets the credit balance as plus.
- So a corrective (2412 credit) mapped to an asset line reduces it.
- A loss (121 or 123 debit) on a ПАСИВ line is negative, in parentheses.

**Pure and active-passive accounts:**
- A **pure** account has one `±` rule: its line takes it whatever the sign. A
  wrong sign shows in К10 and К13.
- An **active-passive** account has a `Дт` rule and a `Кт` rule. They usually
  have level `analytic`: a supplier with a debit balance is a receivable while
  the other suppliers are liabilities.
- **494** has level `account`: the deferred taxes are netted first. So are they on
  a sub-account of 45 whose name says it.
- **453** has level `group`: the VAT accounts are netted together. After the
  month's VAT is closed, 4531 / 4532 are zero and the group is 4538 or 4539.
  Before that — a report during the year — they still carry the month's VAT,
  and netting them with the rest keeps the balance whole (К11 says so).

**The revenue and expense accounts** map to П-А-VI with `±`. Before the closing
they carry the year's result; after it they are zero (`balance-sheet.md` §6).

**`—` marks what is never a balance line:** group 9, off-balance, disclosed in
the приложение.

**The difference of the opening balances.** The conversion of the books to euro
left some charts a few cents out of balance, and the difference stays in every
later оборотна ведомост. Then АКТИВ ≠ ПАСИВ by those cents. The plugin shows
the difference. A client may name the line that takes it (ВО-06 is the
question).

## 3. The ОПР map

The ОПР is built from entries: each has a debit account, a credit account and an
amount. Each side of an entry is looked up on its own.

| column | meaning |
|---|---|
| `account` | the account (or its start) whose movement this is |
| `words` | only for an account whose name has one of these words (§1) |
| `counter` | the other side of the entry (or its start); empty: any account not taken by a rule with a counter |
| `counter_words` | only when the name of the account on the other side has one of these words |
| `direction` | `Дт`: the account's debits are plus and its credits minus (expenses); `Кт`: credits plus, debits minus (revenue); `±` only with `—` |
| `target` | an ОПР line of the form by nature, or a „в т.ч.“ part; `—`: the movement is not ОПР |

**Which rule applies:**
- A rule with a matching `counter` comes before a rule without one.
- Then one for the words of a name.
- Then the longer `account`.
- Then the longer `counter`.

So:
- the closing entries (`6` / `123`, `7` / `123`) are left out whatever the
  account;
- the distribution to the activities (`60` / `61`) is left out;
- 702's debits against 304 (the cost of goods sold) go to Р-5 а, while its
  other movements are the revenue.

**The change in inventories** (Р-1 / П-2) is the target `П-2|Р-1`. The
movements that make it:
- the elements taken into the products and the work in progress (Дт 303 or
  611 / Кт 60x) add;
- the cost of the products sold (Дт 701 / Кт 303) and the work in progress
  closed to 123 (Дт 123 / Кт 611) take off.

The sum is П-2 when the inventories grew, Р-1 when they fell. This is the
change of 303 and 611 between the two dates, without the movements т. 21.3
leaves out: the write-offs, the shortages, a product given straight to a client.
Those are other entries, and they show as the difference from the balances
(`income-statement.md` §3).

**The parts that need analytics** are marked `check = yes`:
- the pensions in 605: the part against 461x (ДОО, ДЗПО) is the rule, to
  confirm;
- impairment of fixed vs current assets in 608;
- long-term vs other interest in 721 / 723;
- the group companies.

**Entries that cannot be paired.** The хронология pairs an entry's lines when
one side has a single account. An entry with several accounts on both sides
(payroll: Дт 604, 605 / Кт 421, 461, 4631) has no pairs. Its lines still count
when each line's rule is the same against every account of the other side:
604 does. 605 does not (its pensions go to their own part), so it is listed for
the accountant. The главна книга has the program's own pairs, if the
accountant gives it.

## 4. When no rule fits

An account with a balance or a movement and no rule is not guessed.

1. The plugin lists it with its name from the chart and its amount.
2. It proposes a line from the name and the account's place in the chart, and
   asks.
3. The answer is saved as the client's rule (§1).

Until every account has a line, К6 fails and the report is not final.

## 5. What the accountant sees

Every amount in a report can be traced:

line → its accounts → their analytics (partners, bank accounts) → the entries →
the documents

In the review workbook, each account (or analytic) carries the line it went to.
The report's lines are formulas over that column. The accountant can move an
account to another line and see the report change. The change is then kept as
the client's rule.
