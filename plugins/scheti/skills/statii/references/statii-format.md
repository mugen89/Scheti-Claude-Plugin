# Статии — the input, the checks, a recipe

What `statii.py` takes, what it checks and why, and what a client's recipe
holds. The file it writes is the same BMScety V3.0 as every import file
(`import-file.md`): a document line, then a line per статия, `0` at the end.

## Contents
1. The JSON (`scheti-entries/1`)
2. A table instead
3. The checks
4. The balances before the document
5. A recipe's files, and `calc.py`
6. Not settled yet

## 1. The JSON (`scheti-entries/1`)

```json
{
  "format": "scheti-entries/1",
  "company": {"eik": "123456786", "name": "Примерна Фирма ООД"},
  "recipe": "amortizacii",
  "parameters": {"Месец": "11.2026", "Норма": "15% годишно"},
  "checks": {"zero": ["601/1"], "quantitative": ["3031"], "balances": {"601/1": "-150.00"}},
  "documents": [{
    "doc_type": "800", "number": "2026113001", "date": "30.11.2026", "folder": "10",
    "statements": [
      {"operation": "603", "comment": "Амортизации 11.2026",
       "lines": [{"side": "Дт", "account": "603", "amount": "1250.00"},
                 {"side": "Кт", "account": "241", "sub": "2", "amount": "1250.00"}]},
      {"operation": "303", "debit": [{"account": "3031", "sub": "5", "amount": "450.00", "qty": "60"}],
       "credit": [{"account": "601", "sub": "1", "amount": "450.00"}]}
    ]
  }]
}
```

| field | meaning |
|-------|---------|
| `company` | `eik` (or `--client`), `name` — else from the хронология (the firm's own documents) or the client's records; `vat` when the firm's ДДС number is not BG + ЕИК |
| `recipe` | the recipe the статии come from: kept in the history, so `recipes` says when it was used last |
| `parameters` | the month's figures, as the accountant gave them — printed and in the review; an object, or a list of [name, value] |
| `checks.zero` | accounts that must end at 0 after the document: `601/1` one sub-account, `7012` all of them (`--zero` adds more) |
| `checks.quantitative` | accounts kept in quantities that no report shows (`3031`, `5042/1`) |
| `checks.balances` | a balance before the document that no report gives: `"-150.00"` (Кт with a minus), `"12.34:10"` with a quantity (`--balance` too) |
| `documents` | one or more; a single one may also be `"document": {…}` with `"statements"` beside it |
| `doc_type` | 800 by default; any code from 100 up — 200 and 210 are the bank's |
| `number` | digits only, up to 10. Without it: ГГГГММДД01 of the date, the next free one when the хронология or a file made before has it |
| `date`, `accounting_date` | the document's date; the accounting date when it differs |
| `folder` | the папка as the program shows it: `10`, `3.01` |
| `partner` | `{"id", "name"}` — the firm itself when left out |
| `statements` | in order; numbered 1, 2, … in the file |
| `operation` | the operation's code (`701`, `303`, `601`) — required |
| `comment` | the статия's text: in the review; in the file only with `--comments` (§6) or on a bank document |
| `lines` | `side` (Дт / Кт, D / K), `account`, `sub`, `item` (a партида's code; `$` a new one), `amount`, `qty`, `value_only`. Or `debit` and `credit` lists without `side` |

Amounts and quantities may be numbers or text („1 234,56“). An amount has at
most 2 decimals, a quantity 3: round in the calculation, so that the статия
balances exactly as the program will see it. A minus is a storno or a
discount. In the file the Дт lines come first, each side in the order given.

## 2. A table instead

`.xlsx`, `.xls` or `.csv`, the first sheet with these headings (or `--sheet`).
The document comes from `--type`, `--number`, `--date`, `--folder`.

**A line a row:**

| Статия | Операция | Дт/Кт | Сметка | Подсметка | Партида | Количество | Сума | Коментар |
|---|---|---|---|---|---|---|---|---|
| 1 | 701 | Дт | 7012 | 4 | | 65 | 520,00 | Нулиране на 7012 |
| 1 | | Дт | 7012 | 16 | | 230 | 1 840,00 | |
| 1 | | Кт | 7011 | | | | 2 360,00 | |

**The хронология's way** — both sides on a row, as the program exports it:
`Статия`, `Операция`, `Дт сметка`, `Дт подсметка`, `Дт партида`,
`Дт количество`, `Кт сметка`, `Кт подсметка`, `Кт партида`, `Кт количество`,
`Сума`.

Rows with the same number in „Статия“ are one статия (an empty one continues
the статия above). A number Excel computed is taken as Excel shows it, to 15
digits.

## 3. The checks

„✗“ stops the file; „!“ is a question for the accountant; „·“ a remark.

| check | when it fails |
|-------|---------------|
| every статия balances | ✗ Дт ≠ Кт, to the cent |
| amounts 2 decimals, quantities 3 | ✗ — round in the calculation |
| a line on each side, an operation | ✗ |
| вид from 100 up; № digits only; папка given; the firm's name known | ✗ |
| the account in the сметкоплан | ✗ „сметка 7019 я няма в сметкоплана“ |
| the sub-account in the сметкоплан | ✗ — open it in the program, export the сметкоплан again |
| an account with sub-accounts gets one | ✗ — unless the хронология books it without one |
| an account kept by партиди gets a партида | ✗ „Нулева партида“; a партида not in the report of open ones — ✗ |
| a new партида (`$`) | ! — not tried on вид 800: import into a copy first |
| an account kept in quantities gets its quantity | ! — unless the line is `value_only` |
| a quantity on an account the report shows without quantities | ! |
| after the document, stock and money (3…, 50…) not below zero | ✗ a negative quantity or a Кт balance; ! a value left with quantity 0, or a quantity with no value |
| `--zero` accounts end at 0 | ✗ what is left; ✗ when the balance before is not known |
| the same вид and № in the хронология or a file made before | ! — imported twice? |
| the written file, read back | the file is not written if any account's turnover or quantity differs from the статии |

Which accounts are kept in quantities: the „Цена:“ rows of the reports, the
quantities in the хронология, and `checks.quantitative`. Which are kept by
партиди: the хронология's lines with a партида, and the reports of open ones.

## 4. The balances before the document

From, in this order:
1. `--balance` / `checks.balances` — given; the review says „дадено“;
2. „Аналитични обороти на сметка“ — each sub-account, with its quantity when
   the account is kept in quantities. A sub-account missing from the report
   has 0;
3. the „Оборотна ведомост“ — the whole account, without sub-accounts and
   quantities: it checks an account booked without sub-accounts (3021, 601).

A report is used when it ends on or before the document's date — the closing
balance of its last day, without this document, which is not imported yet. A
report that ends after the document is not used (it may contain it). When it
ends earlier than the day before, the remark names the days in between: the
movements on those days are not in the check — ask whether there were any, or
for the report up to the day before.

The review's sheet „Салда“ has, for every place the document books on (and
every sub-account of a `--zero` account): before, Дт, Кт, after — each with its
quantity — the price after (value ÷ quantity) and the report it comes from.

## 5. A recipe's files, and `calc.py`

```
scheti-clients/<ЕИК>/recipes/<име>/
  recipe.md             what it does, the reports, the month's figures, the document, the статии, the checks, the months done
  calc.py               the статии from the reports and the figures
  params-2026-11.json   the figures of a month, as the accountant gave them
```

`recipe.md` comes from `statii.py recipes --new`. `calc.py` is short and
plain:

```python
"""Амортизации: статиите на месеца от справките и параметрите."""
import argparse, json, os, sys
from decimal import Decimal, ROUND_HALF_UP

p = argparse.ArgumentParser()
p.add_argument("--scripts", required=True)    # <skill-dir>/scripts — мени се с всяка версия на плъгина
p.add_argument("--params", required=True)
p.add_argument("--reports", required=True)
p.add_argument("--out", required=True)
a = p.parse_args()
sys.path.insert(0, a.scripts)
import reports as R                           # справките на Счетоводство Плюс

params = json.load(open(a.params, encoding="utf-8"), parse_float=Decimal)
found = []
for name in sorted(os.listdir(a.reports)):
    try:
        found.append(R.load(os.path.join(a.reports, name)))
    except Exception:                         # не е справка
        pass
aov = {r["account"]: r for r in found if r["kind"] == "turnover"}

def r2(v):
    return v.quantize(Decimal("0.01"), ROUND_HALF_UP)

# … the rules, each with a comment …
statements = [...]
out = {"format": "scheti-entries/1", "company": {"eik": params["eik"], "name": params["firm"]},
       "recipe": "amortizacii", "parameters": params["shown"], "checks": {"zero": []},
       "documents": [{"doc_type": "800", "date": params["date"], "folder": params["folder"],
                      "statements": statements}]}
json.dump(out, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
```

What `R.load(path)` gives (numbers are `Decimal`, dates `datetime.date`;
balances are Дт less Кт):

| `kind` | fields |
|--------|--------|
| `turnover` — „Аналитични обороти на сметка“ | `account`, `name`, `start`, `end`, `subs`: {code: {`name`, `opening`, `debit`, `credit`, `closing`, `qty` ({`opening`, `debit`, `credit`, `closing`} or None), `price`, `unit`}} |
| `trial` — „Оборотна ведомост“ | `start`, `end`, `accounts`: {code: {`opening`, `debit`, `credit`, `closing`}} |
| `journal` — хронология | `entries`: [{`type`, `number`, `date`, `posted`, `operation`, `comment`, `partner`, `lines`: [{`side`, `account`, `sub`, `sub_name`, `item`, `amount`, `qty`, `unit`}]}] |
| `chart` — сметкоплан | `accounts`: {code: name}, `subs`: {account: {sub: name}} |
| `items` — партиди | `account`, `subs`: {code: {`name`, `items`: [{`code`, `number`, `date`, `balance`, …}]}} |

A sub-account's names may differ between two accounts kept for the same goods
(7012/12 and 3031/40 for one product): match them by name, and say which did
not match.

## 6. Not settled yet

- **A comment row on вид 800** (STTV): on the bank's documents it is safe
  (В-32); on вид 800 it has not been tried (В-37). `--comments` writes them —
  for a test import into a copy of the firm: if no empty row appears in the
  дневници, say so, and the default can change.
- **A new партида** (`$`) by a вид 800 document — not tried.
- **Other codes from 100 up** than 200, 210 and 800: the program must have
  them; the script only warns.
- The balances come from reports exported before the import: a report that
  already contains the document cannot be told from one that does not.
