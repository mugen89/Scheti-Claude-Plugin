#!/usr/bin/env python3
"""statements — the баланс and the ОПР from the books, every line with what makes it.

    python statements.py ОВ.XLS Хронология.XLS [Хронология_2.XLS …] [--rules правила.csv] [--json]
    python statements.py ОВ.XLS ГК.XLS …                 the ОПР from the главна книга (no хронология)

The баланс is the ведомост's last month: each account's closing balance goes to a line by the rule that fits
it best — the client's own rules first (--rules), then the typical ones (reporting/data/balance-map.csv).
The ОПР is the period's correspondences (the хронология, or the главна книга) by reporting/data/income-map.csv.
Nothing is rounded here: every line is exact, and each keeps the accounts (and analytics, and pairs) it is
made of, so a report can be opened down to the documents.

Rules (reporting/references/account-mapping.md):
  balance  account;words;side;level;target;check;note — the longest account prefix among the rules for the
           balance's side (Дт / Кт) or „±“. level: „analytic“ decides the side per analytic (a partner),
           „account“ on the account's balance, „group“ on the balance of all the accounts under the prefix
           (453: the VAT accounts netted). A client's rule may also name an analytic, and wins over the typical.
  ОПР      account;words;counter;counter_words;direction;target;check;note — each side of a correspondence is
           looked up on its own, with the other side as the counter; „Дт“ adds the account's debits and takes
           off its credits, „Кт“ the reverse; „—“ leaves the side out. The target „П-2|Р-1“ is the change of
           the production and work in progress: an increase goes to П-2, a decrease to Р-1.
  words    a rule for the accounts of that number whose name says it („провизия“, „отсрочени данъци“): the number
           of a sub-account is the client's own, its name tells what it holds. It wins over the number alone.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
from collections import defaultdict
from decimal import Decimal

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)
import books  # noqa: E402
import scheti_engine as E  # noqa: E402

ZERO = Decimal(0)
CHANGE = "П-2|Р-1"
ARTICLES_R = [f"Р-{i}" for i in range(1, 8)]
ARTICLES_P = [f"П-{i}" for i in range(1, 8)]


def _data_dir():
    for p in (os.path.join(_HERE, "..", "data"), os.path.join(_HERE, "data")):
        if os.path.exists(os.path.join(p, "balance-sheet.csv")):
            return os.path.abspath(p)
    raise E.InputError("няма данните на отчетите (balance-sheet.csv)")


def read_csv(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return [{k: (v or "").strip() for k, v in r.items()} for r in csv.DictReader(f, delimiter=";")]


def load_data(folder=None):
    """{sheet: {code: row}, statement: {code: row}, balance_rules, income_rules}."""
    d = folder or _data_dir()
    return {"sheet": {r["code"]: r for r in read_csv(os.path.join(d, "balance-sheet.csv"))},
            "statement": {r["code"]: r for r in read_csv(os.path.join(d, "income-statement.csv"))},
            "balance_rules": read_csv(os.path.join(d, "balance-map.csv")),
            "income_rules": read_csv(os.path.join(d, "income-map.csv"))}


def side_of(balance):
    return "Дт" if balance >= 0 else "Кт"


def says(words, name):
    """The one of the words („отпуск|провизи“) a name has, at the start of a word of it; "" when it has none."""
    for w in words.split("|"):
        m = re.search(rf"(?<!\w){re.escape(w)}\w*", name or "", re.I)
        if m:
            return m.group()
    return ""


# ----------------------------------------------------------------------------- the баланс
def balance_rule(rules, account, side, analytic="", client=(), name=""):
    """The rule for one balance: a client's rule before a typical one; among them one that names the
    analytic, one for the words of the account's name, then the longest account prefix, then one for the
    balance's side before one for both („±“)."""
    best, key = None, None
    for own, pool in ((1, client), (0, rules)):
        for r in pool:
            if not account.startswith(r["account"]) or r["side"] not in ("±", side):
                continue
            if r.get("analytic") and r["analytic"] != analytic:
                continue
            if r.get("words") and not says(r["words"], name):
                continue
            k = (own, bool(r.get("analytic")), bool(r.get("words")), len(r["account"]), r["side"] != "±")
            if key is None or k > key:
                best, key = r, k
    return best


def _put(out, sheet, target, amount, why):
    if target not in sheet:
        raise E.InputError(f"правило към ред „{target}“, който го няма в баланса")
    signed = amount if target.startswith("А") else -amount
    code = target
    while code:
        out["values"][code] += signed
        code = sheet[code]["parent"]
    out["trace"][target].append({**why, "amount": signed})


def balance(data, accounts, client_rules=(), allocations=(), difference_line=None):
    """The баланс from closing balances.
    accounts: {code: {name, closing, analytics: [{name, closing}]}} (the ведомост's month);
    allocations: [(account, target, amount)] — an amount of an account the accountant puts on a line
    (a split the books do not show); the rest of the account follows the rules.
    → {values: {line: amount}, trace: {line: [{account, analytic, amount, rule}]}, excluded, unmapped,
       checks, confirm: [{account, analytic, rule, note, target}] (the lines a typical rule marks „to
       confirm“), difference}"""
    sheet, rules = data["sheet"], data["balance_rules"]
    out = {"values": defaultdict(lambda: ZERO), "trace": defaultdict(list), "excluded": [], "unmapped": [],
           "checks": [], "confirm": [], "difference": ZERO}
    allocated = defaultdict(lambda: ZERO)
    for account, target, amount in allocations:
        acc = accounts.get(account)
        if acc is None:
            out["checks"].append(f"разпределение за {account}: такава сметка няма")
            continue
        signed = amount if acc["closing"] >= 0 else -amount
        _put(out, sheet, target, signed, {"account": account, "analytic": "", "rule": "разпределение"})
        allocated[account] += signed
    groups = {}

    def place(account, analytic, amount, name=""):
        if not amount:
            return
        rule = balance_rule(rules, account, side_of(amount), analytic, client_rules, name)
        if rule is None:
            out["unmapped"].append({"account": account, "analytic": analytic, "name": name, "amount": amount})
            return
        if rule["target"] == "—":
            out["excluded"].append({"account": account, "analytic": analytic, "amount": amount, "note": rule.get("note", "")})
            return
        said = f" „{says(rule['words'], name)}“" if rule.get("words") else ""
        _put(out, sheet, rule["target"], amount, {"account": account, "analytic": analytic,
                                                   "rule": rule["account"] + said + (" (клиент)" if rule in client_rules else "")})
        if rule.get("check") == "yes":
            out["confirm"].append({"account": account, "analytic": analytic, "rule": rule["account"],
                                   "note": rule.get("note") or "да се потвърди", "target": rule["target"],
                                   "amount": amount})

    for account in sorted(accounts):
        acc = accounts[account]
        net = acc["closing"] - allocated[account]
        nonzero = net or any(x["closing"] for x in acc.get("analytics", []))
        if not nonzero:
            continue
        rule = balance_rule(rules, account, side_of(net), "", client_rules, acc.get("name", ""))
        level = rule["level"] if rule else ""
        if level == "group":
            g = groups.setdefault(rule["account"], {"net": ZERO, "accounts": []})
            g["net"] += net
            g["accounts"].append((account, net))
            continue
        analytics = acc.get("analytics", [])
        whole = sum((x["closing"] for x in analytics), ZERO) == acc["closing"]
        if level == "analytic" and analytics and not allocated[account]:
            if whole:
                for x in analytics:
                    place(account, x["name"], x["closing"], acc.get("name", ""))
                continue
            out["checks"].append(f"{account}: аналитичностите не дават салдото на сметката — сметката е взета цяла")
        # a client's rule may name an analytic of an account placed whole: place those analytics first
        named = [r for r in client_rules if r.get("analytic") and account.startswith(r["account"])]
        if named and analytics and whole:
            for x in analytics:
                if any(r["analytic"] == x["name"] for r in named) and x["closing"]:
                    place(account, x["name"], x["closing"], acc.get("name", ""))
                    net -= x["closing"]
        place(account, "", net, acc.get("name", ""))

    for prefix, g in groups.items():
        rule = balance_rule(rules, prefix, side_of(g["net"]), "", client_rules)
        if not g["net"]:
            continue
        if rule is None or rule["target"] == "—":
            out["unmapped" if rule is None else "excluded"].append({"account": prefix + "…", "analytic": "",
                                                                     "amount": g["net"]})
            continue
        for account, net in g["accounts"]:          # each account on its own: the line opens to them
            _put(out, sheet, rule["target"], net, {"account": account, "analytic": "",
                                                   "rule": rule["account"] + " (нетно)"})
        if any(a[:4] in ("4531", "4532") and b for a, b in g["accounts"]):
            out["checks"].append("4531 / 4532 не са приключени за последния месец — в баланса са нетно с 4538 / 4539 (К11)")
    # the ведомост's own difference: the sum of every account's balance (Дт − Кт), 0 when it balances. Placed
    # on a line, it is a balance of −difference, like an account that closes the ведомост: an А line grows by
    # −difference, a П line by difference. A balance left out („—“) or without a rule is not in it: it
    # shows as АКТИВ ≠ ПАСИВ.
    diff = sum((acc["closing"] for acc in accounts.values()), ZERO)
    out["difference"] = diff
    if diff and difference_line:
        _put(out, sheet, difference_line, -diff,
             {"account": "разлика", "analytic": "", "rule": "разликата в оборотната ведомост"})
    out["values"] = dict(out["values"])
    out["trace"] = dict(out["trace"])
    return out


# ----------------------------------------------------------------------------- the ОПР
def income_rule(rules, account, counter, names=None):
    """The rule for one side of a correspondence: one for the counter-account first, then one for the words of a
    name, then the longest account. names: {account: its name}."""
    best, key, names = None, None, names or {}
    for r in rules:
        if not account.startswith(r["account"]):
            continue
        if r["counter"] and not counter.startswith(r["counter"]):
            continue
        words, counter_words = r.get("words"), r.get("counter_words")
        if words and not says(words, names.get(account)) or counter_words and not says(counter_words, names.get(counter)):
            continue
        k = (bool(r["counter"]), bool(words or counter_words), len(r["account"]), len(r["counter"]))
        if key is None or k > key:
            best, key = r, k
    return best


def is_result_account(account):
    """An account whose movements are revenue or expense: groups 6 and 7, but not 61 (costs by activity),
    nor 65 / 75 (deferred), nor 69 / 79 if a chart has them as clearing accounts."""
    return account[:1] in "67" and account[:2] not in ("61", "65", "75")


def income(data, pairs, client_rules=(), lines=(), names=None):
    """The ОПР lines from correspondences: pairs [(debit account, credit account, amount, ref)], and lines
    [(account, counter, side, amount, ref)]: single sides of the entries that could not be paired, each one
    whose ОПР line is the same whatever its counter (unpaired_lines). names: {account: its name}.
    → {values: {line: amount}, trace: {line: [{account, counter, amount, ref}]}, unmapped, checks}"""
    statement = data["statement"]
    rules = list(client_rules) + data["income_rules"]
    values = defaultdict(lambda: ZERO)
    trace = defaultdict(list)
    unmapped, checks = defaultdict(lambda: ZERO), []
    flagged = set()
    moves = [m for d, k, amount, ref in pairs for m in ((d, k, "Дт", amount, ref), (k, d, "Кт", amount, ref))]
    for account, counter, side, amount, ref in moves + list(lines):
        rule = income_rule(rules, account, counter, names)
        if rule is None:
            if is_result_account(account):
                unmapped[(account, counter, side)] += amount
            continue
        if rule["target"] == "—":
            continue
        signed = amount if rule["direction"] == side else -amount
        values[rule["target"]] += signed
        trace[rule["target"]].append({"account": account, "counter": counter, "side": side, "amount": signed,
                                      "ref": ref, "rule": rule})
        if rule.get("check") == "yes" and (rule["account"], rule["counter"]) not in flagged:
            flagged.add((rule["account"], rule["counter"]))
            checks.append(f"{rule['account']}{'/' + rule['counter'] if rule['counter'] else ''}: "
                          f"{rule.get('note') or 'да се потвърди'}")
    change = values.pop(CHANGE, ZERO)
    moved = trace.pop(CHANGE, [])
    line = "П-2" if change >= 0 else "Р-1"
    if change:
        values[line] += abs(change)
        trace[line].extend(moved)
    out = defaultdict(lambda: ZERO)
    for code, amount in values.items():
        c = code
        while c:
            out[c] += amount
            c = statement[c]["parent"] if c in statement else ""
    return {"values": dict(out), "trace": dict(trace),
            "unmapped": [{"account": a, "counter": c, "side": s, "amount": x} for (a, c, s), x in sorted(unmapped.items())],
            "checks": checks}


def formula_codes(formula):
    tokens = formula.split()
    out, sign = [], 1
    for i, t in enumerate(tokens):
        if i % 2:
            sign = 1 if t == "+" else -1
        else:
            out.append((sign, t))
    return out


def results(data, values):
    """Adds the result lines (Р-8 … Р-12, П-8 … П-10) and the totals of the form by nature, and those of the
    abbreviated forms. values: the article and part lines; returns a new dict."""
    v = dict(values)
    delta = sum((v.get(c, ZERO) for c in ARTICLES_P), ZERO) - sum((v.get(c, ZERO) for c in ARTICLES_R), ZERO)
    v["Р-8"] = v["Р-9"] = max(delta, ZERO)
    v["П-8"] = v["П-9"] = max(-delta, ZERO)
    after = delta - v.get("Р-10", ZERO) - v.get("Р-11", ZERO)
    v["Р-12"], v["П-10"] = max(after, ZERO), max(-after, ZERO)
    rows = list(data["statement"].values())
    for form in ("nature", "micro", "small"):
        for r in rows:
            if r["form"] == form and r["formula"] and r["formula"] != "special":
                v[r["code"]] = sum((s * v.get(c, ZERO) for s, c in formula_codes(r["formula"])), ZERO)
    v["result"] = after
    return v


# ----------------------------------------------------------------------------- from the books
def journal_pairs(journal, start=None, end=None):
    """[(debit, credit, amount, ref)] of the хронология's entries in the period, and [(ref, lines)] of
    the entries it cannot pair (several accounts on both sides)."""
    out, unpaired = [], []
    for i, e in enumerate(journal["entries"]):
        day = books.entry_day(e)
        if start and not (day and start <= day <= end):
            continue
        ps, rest = books.pairs(e)
        ref = {"id": e["id"], "no": e["no"], "document": e["document"], "number": e["number"],
               "date": str(e["date"] or ""), "partner": e["partner"], "operation": e["operation"], "entry": i}
        out += [(d, k, a, ref) for d, k, a in ps]
        if rest:
            unpaired.append((ref, rest))
    return out, unpaired


def unpaired_lines(data, unpaired, client_rules=(), names=None):
    """What the ОПР can take from the entries that cannot be paired: a line whose rule (line and
    direction) is the same against every account of the entry's other side. Payroll — Дт 604 and 605 /
    Кт 421, 461 and 4631 — gives 604 whole; 605 has a line of its own against 461 (the pensions), so it is
    doubtful there. → (lines [(account, counter, side, amount, ref)], doubtful [{account, side, amount,
    counters, ref}])"""
    rules = list(client_rules) + data["income_rules"]
    lines, doubtful = [], []
    for ref, entry_lines in unpaired:
        for l in entry_lines:
            others = sorted({x["account"] for x in entry_lines if x["side"] != l["side"]})
            side = "Дт" if l["side"] == "D" else "Кт"
            found = {(r["target"], r["direction"]) if r else None
                     for r in (income_rule(rules, l["account"], c, names) for c in others)}
            if len(found) == 1:
                lines.append((l["account"], others[0], side, l["amount"], ref))
            else:
                doubtful.append({"account": l["account"], "side": side, "amount": l["amount"],
                                 "counters": others, "ref": ref})
    return lines, doubtful


def account_names(book, last=-1):
    """{account: its name} of the ведомост."""
    return {code: a["name"] for code, a in book["periods"][last]["accounts"].items()}


def ledger_pairs(ledger):
    return [(code, k, amount, {"ledger": True}) for code, acc in ledger["accounts"].items()
            for k, amount in acc["debits"].items()]


def closing_accounts(book, period=-1, at="closing"):
    """The balances the баланс is made from: a month's closing ones, or with at="opening" its opening
    ones (the first month's: the comparative column, the end of the year before)."""
    p = book["periods"][period]
    return {code: {"name": a["name"], "closing": a[at],
                   "analytics": [{"name": x["name"], "closing": x[at]} for x in a["analytics"]]}
            for code, a in p["accounts"].items()}


# ----------------------------------------------------------------------------- the command
def _fmt(x):
    return f"{x:,.2f}".replace(",", " ")


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("files", nargs="+")
    ap.add_argument("--rules", help="the client's own balance rules (CSV like balance-map.csv, + analytic)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    book = ledger = None
    jfiles = []
    for f in a.files:
        kind, rep = books.load_any(f)
        if kind == "trial-book":
            book = rep
        elif kind == "ledger":
            ledger = rep
        else:
            jfiles.append(f)
    if book is None:
        raise E.InputError("нужна е оборотната ведомост")
    data = load_data()
    client = read_csv(a.rules) if a.rules else []
    bal = balance(data, closing_accounts(book), client)
    p0, p1 = book["periods"][0], book["periods"][-1]
    doubtful = []
    if jfiles:
        journal = books.read_journals(jfiles)
        prs, unpaired = journal_pairs(journal, p0["start"], p1["end"])
        lines, doubtful = unpaired_lines(data, unpaired, (), account_names(book))
    elif ledger:
        prs, lines = ledger_pairs(ledger), []
    else:
        prs, lines = [], []
    opr = income(data, prs, (), lines, account_names(book)) if prs or lines else None
    if a.json:
        print(json.dumps({"balance": bal, "opr": opr}, ensure_ascii=False, default=str, indent=1))
        return 0
    print(f"Баланс към {p1['end']}:")
    for code, row in data["sheet"].items():
        x = bal["values"].get(code)
        if x:
            print(f"  {code:14} {_fmt(x):>18}  {row['text'][:70]}")
    print(f"  разлика актив − пасив: {_fmt(bal['difference'])}")
    for u in bal["unmapped"]:
        print(f"  ! без правило: {u['account']} {u['analytic']} {_fmt(u['amount'])}")
    for c in sorted(set(bal["checks"])):
        print(f"  ? {c}")
    for c in bal["confirm"]:
        print(f"  ? {c['account']}{' ' + c['analytic'] if c['analytic'] else ''}: {c['note']}")
    if opr:
        v = results(data, opr["values"])
        print(f"ОПР {p0['start']} – {p1['end']}:")
        for code, row in data["statement"].items():
            if row["form"] == "nature" and v.get(code):
                print(f"  {code:10} {_fmt(v[code]):>18}  {row['text'][:70]}")
        for u in opr["unmapped"]:
            print(f"  ! без правило: {u['side']} {u['account']} / {u['counter']} {_fmt(u['amount'])}")
        for x in doubtful:
            print(f"  ! {x['side']} {x['account']} {_fmt(x['amount'])} в статия {x['ref']['id']}/{x['ref']['no']} "
                  f"срещу {', '.join(x['counters'])}: редът зависи от това срещу коя — не е в ОПР")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except E.InputError as e:
        print("ГРЕШКА: " + str(e), file=sys.stderr)
        sys.exit(2)
