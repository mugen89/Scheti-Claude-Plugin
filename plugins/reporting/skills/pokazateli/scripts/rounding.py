#!/usr/bin/env python3
"""rounding — a form's exact amounts in thousands, so that the form adds up in thousands as it does to the cent.

The method is the largest remainder (ВО-01):
- a form is made of „atoms“: the amounts that are not a sum of others — a line without parts, the rest of a
  line beside its parts („други“), and for a liability its parts due within and after one year;
- the side's total is rounded from its exact amount (half up);
- every atom is rounded down, and the thousands still missing go one each to the atoms with the largest
  remainders (ties: the larger amount, then the line higher in the form);
- a line is the sum of its rounded atoms, so every total of the form is the sum of its lines;
- an atom's „корекция“ is how far it ended from its own rounding (half up): −1, 0 or +1;
- the current result is fixed at its own rounding, so that the баланс and the ОПР show the same thousands;
- a part „в т.ч.“ that is only a part of its line (kind „incl“, and the receivables due after one year) is
  rounded on its own and adds to nothing.

    largest_remainder([("a", Decimal("1.4")), ("b", Decimal("1.4"))], 3)  →  {"a": 2, "b": 1}
"""
from __future__ import annotations

from collections import defaultdict
from decimal import Decimal, ROUND_FLOOR, ROUND_HALF_UP

ZERO = Decimal(0)
THOUSAND = Decimal(1000)
DUE = ("до", "над")                 # the parts of a liability: due within one year, after one year


def half_up(x):
    """A number of thousands (already divided) to the nearest whole, a half away from zero."""
    return int(Decimal(x).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def thousands(amount):
    return half_up(Decimal(amount) / THOUSAND)


def largest_remainder(items, total, fixed=()):
    """items: [(key, exact in thousands)] in the form's order; total: the whole they must give.
    fixed: keys kept at their own rounding. Atoms of exactly 0 stay 0. → {key: int}"""
    out, free, left = {}, [], int(total)
    for i, (key, x) in enumerate(items):
        x = Decimal(x)
        if key in fixed:
            out[key] = half_up(x)
        elif not x:
            out[key] = 0
        else:
            low = int(x.to_integral_value(rounding=ROUND_FLOOR))
            out[key] = low
            free.append((x - low, abs(x), -i, key))
        left -= out[key]
    order = [f[3] for f in sorted(free, reverse=True)]
    i = 0
    while left > 0 and order:
        out[order[i % len(order)]] += 1
        left, i = left - 1, i + 1
    i = 0
    while left < 0 and order:
        out[order[::-1][i % len(order)]] -= 1
        left, i = left + 1, i + 1
    return out


def _tree(rows):
    kids = defaultdict(list)
    for code, r in rows.items():
        if r.get("parent"):
            kids[r["parent"]].append(code)
    return kids


def _top(rows, code):
    while rows[code].get("parent"):
        code = rows[code]["parent"]
    return code


def _clamp(value, whole):
    """A part „в т.ч.“ never shows more than its line."""
    if whole >= 0:
        return max(0, min(value, whole)) if value >= 0 else value
    return min(0, max(value, whole)) if value <= 0 else value


# ----------------------------------------------------------------------------- the баланс
def is_split(sheet, code):
    """A liability shown with its parts due within and after one year (the section „В. Задължения“)."""
    c = code
    while c:
        if sheet[c].get("maturity") == "split":
            return True
        c = sheet[c]["parent"]
    return False


def balance_atoms(sheet, values, over1=None):
    """[(key, exact EUR)] in the form's order. key: a line's code, or (code, "до" / "над") for a liability.
    over1: {code: the part of that line's own amount due after one year}."""
    over1 = {k: Decimal(v) for k, v in (over1 or {}).items()}
    kids = _tree(sheet)
    out = []
    for code, r in sheet.items():
        if r["kind"] in ("incl", "side"):
            continue
        own = values.get(code, ZERO) - sum((values.get(k, ZERO) for k in kids[code] if sheet[k]["kind"] != "incl"), ZERO)
        if is_split(sheet, code):
            later = over1.get(code, ZERO)
            for due, x in zip(DUE, (own - later, later)):
                if x:
                    out.append(((code, due), x))
        elif own:
            out.append((code, own))
    return out


def balance_thousands(sheet, values, over1=None, fixed=("П-А-VI",)):
    """The баланс in thousands. → {lines: {code: int}, due: {(code, "до"/"над"): int} (the liabilities, and
    the receivables' „над 1 година“), atoms: [{key, side, exact, value, plain, correction}], totals}"""
    over1 = {k: Decimal(v) for k, v in (over1 or {}).items()}
    atoms = balance_atoms(sheet, values, over1)
    rounded = {}
    totals = {}
    for side in ("А", "П"):
        items = [(k, x / THOUSAND) for k, x in atoms if _top(sheet, k if isinstance(k, str) else k[0]) == side]
        totals[side] = thousands(values.get(side, ZERO))
        rounded.update(largest_remainder(items, totals[side], fixed))
    kids = _tree(sheet)
    lines, due = {}, defaultdict(int)

    def line(code):
        if code in lines:
            return lines[code]
        own = rounded.get(code, 0) + sum(rounded.get((code, d), 0) for d in DUE)
        for d in DUE:
            due[(code, d)] += rounded.get((code, d), 0)
        for k in kids[code]:
            if sheet[k]["kind"] == "incl":
                continue
            own += line(k)
            if is_split(sheet, k):
                for d in DUE:
                    due[(code, d)] += due[(k, d)]
        lines[code] = own
        return own

    for code in sheet:
        line(code)
    for code, r in sheet.items():
        if r["kind"] == "incl":
            lines[code] = _clamp(thousands(values.get(code, ZERO)), lines.get(r["parent"], 0))
        elif r.get("maturity") == "over1" and over1.get(code):          # receivables due after a year
            due[(code, "над")] = _clamp(thousands(over1[code]), lines[code])
    out_atoms = []
    for k, x in atoms:
        code = k if isinstance(k, str) else k[0]
        plain = thousands(x)
        out_atoms.append({"key": k, "line": code, "due": None if isinstance(k, str) else k[1],
                          "side": _top(sheet, code), "exact": x, "value": rounded[k], "plain": plain,
                          "correction": rounded[k] - plain})
    return {"lines": lines, "due": dict(due), "atoms": out_atoms, "totals": totals}


# ----------------------------------------------------------------------------- the ОПР
NATURE_SKIP = ("section", "total", "result", "incl")


def income_atoms(statement, values):
    """[(code, exact EUR)] of the form by nature: articles and parts, each line's own amount beside its parts."""
    rows = {c: r for c, r in statement.items() if r["form"] == "nature"}
    kids = _tree(rows)
    out = []
    for code, r in rows.items():
        if r["kind"] in NATURE_SKIP:
            continue
        own = values.get(code, ZERO) - sum((values.get(k, ZERO) for k in kids[code] if rows[k]["kind"] not in NATURE_SKIP), ZERO)
        if own:
            out.append((code, own))
    return out


def income_thousands(statement, values):
    """The ОПР (by nature) in thousands. values: statements.results() — articles, parts and the result.
    → {lines: {code: int} (the articles and parts; the totals and results come from statements.results over
    them), atoms: [...], result: int, total: int}"""
    rows = {c: r for c, r in statement.items() if r["form"] == "nature"}
    atoms = income_atoms(statement, values)
    result = values.get("result", ZERO)
    income = values.get("П-общо", ZERO)
    costs = values.get("Р-общо", ZERO) + values.get("Р-10", ZERO) + values.get("Р-11", ZERO)
    fixed_line = "Р-12" if result >= 0 else "П-10"
    fixed_value = thousands(abs(result))
    total = thousands(income if result >= 0 else costs)
    rounded = {}
    for side in ("Р", "П"):
        items = [(k, x / THOUSAND) for k, x in atoms if _top(rows, k) == side]
        target = total - (fixed_value if _top(rows, fixed_line) == side else 0)
        rounded.update(largest_remainder(items, target))
    kids = _tree(rows)
    lines = {}

    def line(code):
        if code not in lines:
            lines[code] = rounded.get(code, 0) + sum(line(k) for k in kids[code] if rows[k]["kind"] not in NATURE_SKIP)
        return lines[code]

    for code, r in rows.items():
        if r["kind"] not in NATURE_SKIP:
            line(code)
    for code, r in rows.items():
        if r["kind"] == "incl":
            lines[code] = _clamp(thousands(values.get(code, ZERO)), lines.get(r["parent"], 0))
    out_atoms = []
    for k, x in atoms:
        plain = thousands(x)
        out_atoms.append({"key": k, "line": k, "due": None, "side": _top(rows, k), "exact": x, "value": rounded[k],
                          "plain": plain, "correction": rounded[k] - plain})
    return {"lines": lines, "atoms": out_atoms, "result": fixed_value if result >= 0 else -fixed_value, "total": total}
