#!/usr/bin/env python3
"""bank_fx — the euro of a bank account kept in a currency: what every статия of its statement is worth (В-36).

    day_rates(ops, code, table=None, source="kik", cache=None)   the rate of БНБ in force on each operation's day
    value(ops, postings, opening, quantitative) → Ledger          the euro of every статия, in the statement's order

Счетоводство Плюс keeps such an account (5042) with a quantity — the currency — and a value — the euro; so are the
partners kept in the currency (4112): the quantity of a партида is the currency, its value the euro. The rules are the
QA's, checked to the cent against a month booked by hand (For_verification.md, В-36):
- money in: Дт 5042 — the amount ÷ the rate of БНБ for the day (units of the currency for one euro), to the cent;
- everything that takes from the account — payments, bank charges, currency sold — at the average price of what it
  holds: the balance in euro ÷ the balance in the currency just before the статия, to 7 places, × the amount, to the
  cent;
- a партида closes at its own value: whole — what is left of it in euro; in part — the currency × its price; credit
  notes with a minus, in both; what is paid over stays on the last партида, at the day's rate;
- a partner kept in euro only: the euro of its партида, without a quantity;
- currency sold or bought: the other bank account gets the amount ÷ the deal's rate from the statement;
- what is left between the two sides: Дт 624 (a loss) or Кт 724 (a gain);
- a sum without a партида (charges, an advance, an unclear sum) — its share of the bank's euro, so it makes no
  difference.
The revaluation at the end of the month stays the accountant's, by hand in the program.
"""
from __future__ import annotations

import os
import sys
from decimal import ROUND_HALF_UP, Decimal

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scheti_engine as E  # noqa: E402

ZERO = Decimal(0)
CENT = Decimal("0.01")
PRICE = Decimal("0.0000001")             # the average price: 7 places, as the program shows it
SLIP = Decimal("0.03")                   # a партида in euro paid this close in the currency is paid whole (bank_match.RATE_SLIP)


def r2(v):
    return v.quantize(CENT, rounding=ROUND_HALF_UP)


def r7(v):
    return v.quantize(PRICE, rounding=ROUND_HALF_UP)


class RatesError(E.InputError):
    """A day without a rate: the file cannot be valued."""


def day_rates(ops, code, table=None, source="kik", cache=None, today=None, http=None):
    """Set op["day_rate"] (units of `code` for one euro, БНБ's table in force that day) and op["rate_info"] on every
    operation; op["rate"] — what a партида in euro is compared at: the bank's own rate when it gives the amount in
    euro, else the day's. `table`: the accountant's table of rates (lookup.TableRates), when the sites cannot be
    reached. A day without a rate stops the work (RatesError) — the euro of the account would be wrong."""
    import lookup as L
    rates = L.TableRates(table, code, today) if table else L.Rates(http or L.Http(), cache, today, source=source)
    rates.prepare(sorted({op["date"] for op in ops}))
    missing = []
    for op in ops:
        try:
            per_euro, info = L._leg(rates, code, op["date"])
        except L.SourceError as e:
            missing.append(f"{E.fmt_date(op['date'])}: {e}")
            continue
        op["day_rate"] = per_euro
        op["rate_info"] = {"source": info["source"], "table_date": info.get("table_date"), "notes": info.get("notes") or []}
        original = op.get("original")
        op["rate"] = op["bank_rate"] if op.get("bank_rate") and original and original[1] == "EUR" else per_euro
    rates.save()
    if missing:
        raise RatesError(f"няма курс на {code} за {len(missing)} от дните на извлечението — {'; '.join(dict.fromkeys(missing))}. "
                         "Без курса на БНБ сумите в евро не могат да се изчислят. Ако сайтовете с курсовете не се отварят "
                         "оттук, дайте таблица с курсовете (--rates: дата и курс — колко "
                         f"{code} за едно евро, от сайта на БНБ или ЕЦБ)")
    return rates


class Ledger:
    """The account's run through the statement: {n: row} and the totals.
    A row: rate (the day's), price (the average one the статия took the money out at, or None), bank (the euro on the
    bank account), lines (the euro of each line, signed as its amount), qty (the quantity of each line, or None),
    diff (> 0: Дт 624, < 0: Кт 724), qty_after, eur_after, notes."""

    def __init__(self, opening):
        self.opening = opening
        self.rows, self.notes = {}, []
        self.qty, self.eur = opening
        self.debit = [ZERO, ZERO]                                  # quantity, euro
        self.credit = [ZERO, ZERO]
        self.loss = self.gain = ZERO
        self.items = {}                                            # (account, sub, item) → [quantity, euro] still due after

    @property
    def closing(self):
        return self.qty, self.eur

    def price(self):
        return r7(self.eur / self.qty) if self.qty > 0 else None


def value(ops, postings, opening, quantitative=frozenset()):
    """The euro of every операция, in the statement's order (`ops`; the postings in the same order). `opening`:
    (quantity, euro) of the account before the first one. `quantitative`: {(account, sub)} kept in the currency — a
    line there without a партида still gets its quantity. A posting that is skipped (booked with another statement)
    moves the balance all the same."""
    led = Ledger(opening)
    state = {}                                                     # партида → [quantity due, euro due]
    for op, p in zip(ops, postings):
        if "day_rate" not in op:
            raise RatesError(f"операция {op['n']}: няма курс за {E.fmt_date(op['date'])}")
        amount, rate = op["amount"], op["day_rate"]
        row = {"n": op["n"], "rate": rate, "price": None, "lines": [], "qty": [], "diff": ZERO, "notes": []}
        if op["incoming"]:
            bank = r2(amount / rate)
        else:
            price = led.price()
            if price is None:
                price = r7(1 / rate)
                row["notes"].append(f"салдото преди нея е {E.quantity_text(led.qty)} — изписано по курса за деня")
            row["price"], bank = price, r2(amount * price)
        row["bank"] = bank
        if not p["skip"]:
            _lines(op, p, row, state, quantitative, bank)
        elif p["lines"]:
            row["notes"].append("пропуска се тук — салдото се движи все пак")
        led.qty += amount if op["incoming"] else -amount
        led.eur += bank if op["incoming"] else -bank
        side = led.debit if op["incoming"] else led.credit
        side[0] += amount
        side[1] += bank
        if row["diff"] > 0:
            led.loss += row["diff"]
        else:
            led.gain -= row["diff"]
        row["qty_after"], row["eur_after"] = led.qty, led.eur
        if led.qty == 0 and led.eur != 0:
            row["notes"].append(f"в {op['date']:%d.%m} в сметката не остава валута, а остават {E.money(led.eur)} € — изравнете с "
                                "преоценката в края на месеца")
        led.rows[op["n"]] = row
        led.notes += [f"операция {op['n']}: {n}" for n in row["notes"]]
    led.items = state
    return led


def _lines(op, p, row, state, quantitative, bank):
    """The euro and the quantity of each line of a posting, and what is left for 624 / 724."""
    lines, euro, qty = p["lines"], [], []
    shares = []                                                    # the lines that take a share of the bank's euro
    for i, l in enumerate(lines):
        due = 1 if l["account"].startswith("41") == op["incoming"] else -1
        fx, q = l.get("fx"), l["amount"]
        quant = fx is not None and fx["qty"] is not None or (l["account"], l["sub"]) in quantitative
        qty.append(q if quant else None)
        if l.get("eur") is not None:                               # the accountant's
            euro.append(l["eur"])
        elif fx is not None:
            left = state.setdefault(fx["key"], [fx["qty"], fx["value"]])
            euro.append(_item(op, q * due, fx, left) * due)
        elif l.get("exchange") and op.get("deal_rate"):
            euro.append(r2(q / op["deal_rate"]))
        else:
            euro.append(None)
            shares.append(i)
    if shares:                                                     # their part of the bank's euro, the last takes the rest
        total = sum((lines[i]["amount"] for i in shares), ZERO)
        whole = r2(total * row["price"]) if row["price"] is not None else r2(total / op["day_rate"])
        if total == op["amount"]:
            whole = bank
        given = ZERO
        for i in shares[:-1]:
            euro[i] = r2(whole * lines[i]["amount"] / total) if total else ZERO
            given += euro[i]
        euro[shares[-1]] = whole - given
    other = sum(euro, ZERO)
    row["lines"], row["qty"] = euro, qty
    row["diff"] = other - bank if op["incoming"] else bank - other


def _item(op, q, fx, left):
    """The euro a line takes from its партида (in the direction of what is due): whole — what is left; in part —
    the quantity × the партида's price (in euro only: ÷ the operation's rate); over it — the rest at the day's rate.
    `left` ([quantity, euro] still due) moves."""
    q_left, v_left = left
    if fx["qty"] is not None:                                      # kept in the currency
        if q == q_left:
            eur = v_left
        elif q_left > 0 and q > q_left or q_left < 0 and q < q_left:
            eur = v_left + r2((q - q_left) / op["day_rate"])
        else:
            price = fx["price"] or (r7(fx["value"] / fx["qty"]) if fx["qty"] else None)
            eur = r2(q * price) if price else r2(q / op["day_rate"])
        left[0] -= q
    else:                                                          # in euro: compared at the operation's rate
        rate = op.get("rate") or op["day_rate"]
        whole = r2(v_left * rate)
        if q == whole or whole and q * whole > 0 and abs(q - whole) <= abs(whole) * SLIP:
            eur = v_left                                           # paid whole: the few per cent are the rate (В-36 г)
        elif v_left > 0 and q > whole or v_left < 0 and q < whole:
            eur = v_left + r2((q - whole) / op["day_rate"])
        else:
            eur = r2(q / rate)
    left[1] -= eur
    return eur


def balance_text(qty, eur, code):
    price = f", средна цена {r7(eur / qty)}" if qty > 0 else ""
    return f"{E.quantity_text(qty)} {code} / {E.money(eur)} €{price}"
