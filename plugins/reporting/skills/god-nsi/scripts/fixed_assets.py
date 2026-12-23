#!/usr/bin/env python3
"""fixed_assets — справка за нетекущите (дълготрайните) активи, from the books.

The rows are the lines of the баланс's section „Б. Нетекущи (дълготрайни) активи“. A line's accounts are the
ones its balance rules put there, at either date, and those whose rule would put them there that moved in
the period without a balance at either end: an account of group 24 is its depreciation (and impairment),
every other one its value (отчетна стойност). The columns (СС 1, the справка of the приложение and of the
ГОД):
  1 value at the start   2 added   3 gone   4 at the end (1 + 2 − 3)
  5 / 6 revaluation up / down       7 revalued (4 + 5 − 6)
  8 depreciation at the start   9 charged   10 written off   11 at the end (8 + 9 − 10)
  12 / 13 its revaluation up / down   14 revalued (11 + 12 − 13)   15 balance-sheet value (7 − 14)
1 and 8 are the balances at the end of the year before (the баланс's comparative column); the movements
are the хронология's (reporting/data/fixed-assets-map.csv: the kind, the side and the counter-account →
the column; a correspondence between two accounts of the same kind on the same line is not a movement);
an account a line holds by an analytic or by an amount (an allocation) moves by the change of its
balance. Column 15 must be the баланс's line: each row is checked.

In thousands, a line's value is rounded on its own and its depreciation is the value less the баланс's
thousands (so that column 15 is the баланс's line); a line without depreciation is the баланс's line. The
movements are rounded by the largest remainder so that each end is reached.

The workbook „Дълготрайни активи … .xlsx“: ДА (in thousands), ДА (EUR) — formulas over the accounts and the
movements, Сметки, Движения (the column as a drop-down), Баланс, Контроли, Списъци, Указания.
"""
from __future__ import annotations

import os
import sys
from collections import defaultdict
from decimal import Decimal

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)
import books  # noqa: E402
import checked as CH  # noqa: E402
import report as R  # noqa: E402
import rounding  # noqa: E402
import sheets as S  # noqa: E402
import statements as ST  # noqa: E402
import xlsx_writer as X  # noqa: E402

ZERO = Decimal(0)
THOUSAND = Decimal(1000)
NONE = "—"
VALUE, DEPR = "стойност", "амортизация"
FORM, FORM_EUR, ACCOUNTS, MOVES = "ДА", "ДА (EUR)", "Сметки", "Движения"
COLUMNS = [
    ("1", "Отчетна стойност в началото на периода"), ("2", "Постъпили през периода"),
    ("3", "Излезли през периода"), ("4", "В края на периода (1 + 2 − 3)"),
    ("5", "Последваща оценка — увеличение"), ("6", "Последваща оценка — намаление"),
    ("7", "Преоценена стойност (4 + 5 − 6)"),
    ("8", "Амортизация в началото на периода"), ("9", "Начислена през периода"),
    ("10", "Отписана през периода"), ("11", "В края на периода (8 + 9 − 10)"),
    ("12", "Последваща оценка на амортизацията — увеличение"),
    ("13", "Последваща оценка на амортизацията — намаление"),
    ("14", "Преоценена амортизация в края на периода (11 + 12 − 13)"),
    ("15", "Балансова стойност в края на периода (7 − 14)"),
]
MOVE_COLS = {VALUE: ("2", "3", "5", "6"), DEPR: ("9", "10", "12", "13")}
SIGN = {"2": 1, "3": -1, "5": 1, "6": -1, "9": 1, "10": -1, "12": 1, "13": -1}
TOP = "А-Б"
CHARGED = "Р-4-а-аа"                                  # the depreciation in the ОПР


def load(folder=None):
    d = folder or ST._data_dir()
    return ST.read_csv(os.path.join(d, "fixed-assets-map.csv"))


def kind_of(account):
    return DEPR if account.startswith("24") else VALUE


def own_rule(rules, account, side, counter):
    """The client's rule for a movement: the longest account, then the longest counter-account, then the named side."""
    best, key = None, None
    for r in rules or []:
        if (account.startswith(r["account"]) and counter.startswith(r.get("counter") or "")
                and r["side"] in ("±", side)):
            k = (len(r["account"]), len(r.get("counter") or ""), r["side"] != "±")
            if key is None or k > key:
                best, key = r, k
    return best


def rule_for(rules, kind, side, counter):
    best, key = None, None
    for r in rules:
        if r["kind"] != kind or r["side"] != side:
            continue
        if r["counter"] and not counter.startswith(r["counter"]):
            continue
        k = len(r["counter"])
        if key is None or k > key:
            best, key = r, k
    return best


def leaves(sheet):
    """The lines of the section in the form's order: [(code, row)] of the lines with figures of their own."""
    kids = defaultdict(list)
    for c, r in sheet.items():
        if r["parent"]:
            kids[r["parent"]].append(c)
    out = []

    def walk(code):
        own = [k for k in kids[code] if sheet[k]["kind"] != "incl"]
        if not own and code != TOP:
            out.append(code)
        for k in own:
            walk(k)
    walk(TOP)
    return out, kids


def compute(model, data_folder=None):
    """{lines, kids, items: [{line, account, analytic, label, kind, start, end}], moves: [...], eur: {(line, col)},
    k: {(line, col)}, start/end per line and kind, notes, inside: [{line, kind, debit, credit, amount}] — what moved
    between two accounts of one line, which is no movement of the line}"""
    rules = load(data_folder)
    data, client = model["data"], model["client"]
    sheet = data["sheet"]
    lines, kids = leaves(sheet)
    in_section = set(lines)
    b = model["balance"]
    items = {}
    for which in ("prior", "current"):
        for line in lines:
            for t in b[which]["trace"].get(line, []):
                how = ("allocation" if t.get("rule") == "разпределение" else
                       "analytic" if t.get("analytic") else "account")
                key = (line, t["account"], t.get("analytic") or "", how)
                it = items.setdefault(key, {"line": line, "account": t["account"], "analytic": t.get("analytic") or "",
                                            "how": how, "kind": kind_of(t["account"]), "start": ZERO, "end": ZERO,
                                            "name": (model["accounts"].get(t["account"]) or {}).get("name", "")})
                sign = 1 if it["kind"] == VALUE else -1           # depreciation: the credit balance, positive
                it["start" if which == "prior" else "end"] += sign * S.dec(t["amount"])
    whole = {}                                                    # an account placed whole → its line
    for (line, account, analytic, how), it in items.items():
        if how == "account":
            whole.setdefault(account, line)
    # accounts of the section that moved without a balance at either end
    for account, acc in model["accounts"].items():
        if account in whole or not (acc["debit"] or acc["credit"]):
            continue
        if any(it["account"] == account for it in items.values()):
            continue
        side = "Кт" if kind_of(account) == DEPR else "Дт"
        r = ST.balance_rule(data["balance_rules"], account, side, "", client["balance_rules"], acc.get("name", ""))
        if r and r["target"] in in_section:
            whole[account] = r["target"]
            items[(r["target"], account, "", "account")] = {
                "line": r["target"], "account": account, "analytic": "", "how": "account", "kind": kind_of(account),
                "start": ZERO, "end": ZERO, "name": acc.get("name", "")}
    moves, notes, inside = [], [], []

    def own(account, side, counter):
        return own_rule(client.get("asset_rules"), account, side, counter)
    has_journal = bool(model["files"]["хронология"])
    if has_journal:
        for index, e in model["entries"]:
            pairs, rest = books.pairs(e)
            ref = {"entry": index, "id": e["id"], "no": e["no"], "date": books.entry_day(e),
                   "document": e["document"], "number": e["number"], "partner": e["partner"]}
            for dr, kr, amount in pairs:
                for side, account, counter in (("Дт", dr, kr), ("Кт", kr, dr)):
                    line = whole.get(account)
                    if line is None:
                        continue
                    if whole.get(counter) == line and kind_of(counter) == kind_of(account):
                        if side == "Дт":                          # within the line: not a movement of it
                            inside.append({"line": line, "kind": kind_of(account), "debit": dr, "credit": kr, "amount": amount})
                        continue
                    moves.append(_move(rules, ref, line, account, counter, side, amount, dr, kr, own(account, side, counter)))
            for l in rest:
                line = whole.get(l["account"])
                if line is None:
                    continue
                side = "Дт" if l["side"] == "D" else "Кт"
                others = "+".join(sorted({x["account"] for x in rest if x["side"] != l["side"]}))
                dr, kr = (l["account"], others) if side == "Дт" else (others, l["account"])
                moves.append(_move(rules, ref, line, l["account"], others, side, l["amount"], dr, kr,
                                   own(l["account"], side, others)))
    else:
        for account, line in whole.items():
            acc = model["accounts"][account] if account in model["accounts"] else None
            if not acc:
                continue
            ref = {"entry": None, "id": "ведомост", "no": "", "date": None, "document": "обороти за периода",
                   "number": "", "partner": ""}
            for side, amount in (("Дт", acc["debit"]), ("Кт", acc["credit"])):
                if amount:
                    moves.append(_move(rules, ref, line, account, "", side, amount, "", "", own(account, side, "")))
    # an analytic or an allocation moves by the change of its balance
    for it in items.values():
        if it["how"] == "account":
            continue
        change = it["end"] - it["start"]
        if not change:
            continue
        col = ("2" if change > 0 else "3") if it["kind"] == VALUE else ("9" if change > 0 else "10")
        label = "разпределение" if it["how"] == "allocation" else f"аналитичност {it['analytic']}"
        side = "Дт" if change > 0 else "Кт"
        rule = own(it["account"], side, "")
        moves.append({"entry": None, "id": "салдо", "no": "", "date": None, "document": f"изменение ({label})",
                      "number": "", "partner": it["analytic"], "debit": "", "credit": "", "line": it["line"],
                      "account": it["account"], "kind": it["kind"], "side": side, "counter": "", "amount": abs(change),
                      "column": rule["column"] if rule else col, "rule": "клиент" if rule else "изменение на салдото",
                      "note": "сумата е на счетоводителя (или по аналитичност) — движението е разликата в салдото",
                      "check": False})
    eur = defaultdict(lambda: ZERO)
    for m in moves:
        if m["column"] in SIGN:
            eur[(m["line"], m["column"])] += m["amount"]
    start = defaultdict(lambda: ZERO)
    end = defaultdict(lambda: ZERO)
    for it in items.values():
        start[(it["line"], it["kind"])] += it["start"]
        end[(it["line"], it["kind"])] += it["end"]
    k, rounded = {}, []
    bk0, bk1 = b["prior_thousands"]["lines"], b["thousands"]["lines"]
    for line in lines:
        depr = start[(line, DEPR)] or end[(line, DEPR)] or any(eur[(line, c)] for c in MOVE_COLS[DEPR])
        if depr:
            g0, g1 = rounding.thousands(start[(line, VALUE)]), rounding.thousands(end[(line, VALUE)])
        else:
            g0, g1 = int(bk0.get(line, 0)), int(bk1.get(line, 0))
        d0, d1 = g0 - int(bk0.get(line, 0)), g1 - int(bk1.get(line, 0))
        k[(line, "1")], k[(line, "8")] = g0, d0
        for kind, total, up, down in ((VALUE, g1 - g0, "2", "3"), (DEPR, d1 - d0, "9", "10")):
            atoms = [(c, SIGN[c] * eur[(line, c)] / THOUSAND) for c in MOVE_COLS[kind]]
            moved, left = rounding.movements(atoms, total, up, down)
            if left:
                rounded.append((line, up if left > 0 else down, abs(left)))
            for c, v in moved.items():
                k[(line, c)] = SIGN[c] * v
    booked = _as_in_the_opr(model["opr"], lines, eur, k, start, end)
    for m in moves:
        if m.get("check"):
            notes.append(m)
    calc = {"lines": lines, "kids": kids, "items": list(items.values()), "moves": moves, "eur": eur, "k": k,
            "start": start, "end": end, "notes": notes, "journal": has_journal, "inside": inside, "rounded": rounded,
            "on_balance": {line: ((S.dec(b["prior"]["values"].get(line)), int(bk0.get(line, 0))),
                                  (S.dec(b["current"]["values"].get(line)), int(bk1.get(line, 0)))) for line in lines}}
    k.update(CH.cells(model, "fixed-assets", *made_of(calc)))
    charged = sum(k[(line, "9")] for line in lines if eur[(line, "9")])
    calc["charged"] = (charged, booked) if booked not in (None, charged) else None      # … and where the rounding leaves no way to it
    return calc


def _as_in_the_opr(opr, lines, eur, k, start, end):
    """One amount is one number in the whole ГФО: when the depreciation charged is the ОПР's, its thousands are made the ОПР's too.
    Every line is rounded on its own, and together they may be one off. One of them gives it up — with what was written off, or
    with the cost at the end — where that costs the least; what the баланс shows stays as it is, and no number goes further than
    the next one. → the ОПР's thousands; None when its amount is another."""
    mine, t = [line for line in lines if eur[(line, "9")]], opr.get("thousands")
    exact = S.dec((opr.get("values") or {}).get(CHARGED))
    if not t or not mine or abs(sum(eur[(line, "9")] for line in mine) - exact) >= Decimal("0.005"):
        return None
    booked, tried = int(t["lines"].get(CHARGED, t["values"].get(CHARGED, 0))), dict(k)
    left = booked - sum(k[(line, "9")] for line in mine)
    step = 1 if left > 0 else -1

    def price(value, true):
        return rounding.error(value + step, true) - rounding.error(value, true) if abs(value + step - true) < 1 else None
    for _ in range(abs(left)):
        ways = []
        for line in mine:
            charged = price(tried[(line, "9")], eur[(line, "9")] / THOUSAND)
            if charged is None:
                continue
            for col, way in (("10", step), ("2", step), ("3", -step)):
                true, value = eur[(line, col)] / THOUSAND, tried[(line, col)] + way
                if not true or abs(value - true) >= 1:
                    continue
                more = rounding.error(value, true) - rounding.error(value - way, true)
                if col != "10":                                 # then the cost and the depreciation at the end are another too
                    cost = tried[(line, "1")] + sum(SIGN[c] * tried[(line, c)] for c in MOVE_COLS[VALUE])
                    worn = tried[(line, "8")] + sum(SIGN[c] * tried[(line, c)] for c in MOVE_COLS[DEPR])
                    ends = [price(cost, end[(line, VALUE)] / THOUSAND), price(worn, end[(line, DEPR)] / THOUSAND)]
                    if None in ends:
                        continue
                    more += sum(ends)
                ways.append((charged + more, line, col, way))
        if not ways:
            break
        _, line, col, way = min(ways)
        tried[(line, "9")] += step
        tried[(line, col)] += way
    k.update(tried)
    return booked


def made_of(calc):
    """What the form is made of: [(key, exact, thousands)] of its cells that are not a sum, key = (line, column), and of
    the баланс's lines at both ends („салдо“)."""
    amounts, taken = [], []
    for line in calc["lines"]:
        exact = {"1": calc["start"][(line, VALUE)], "8": calc["start"][(line, DEPR)],
                 **{c: calc["eur"][(line, c)] for c in MOVE_COLS[VALUE] + MOVE_COLS[DEPR]}}
        amounts += [((line, c), x, calc["k"][(line, c)]) for c, x in exact.items()]
        taken += [((line, when), *x) for when, x in zip(("салдо в началото", "салдо в края"), calc["on_balance"][line])]
    return amounts, taken


def _move(rules, ref, line, account, counter, side, amount, dr, kr, own=None):
    """own: the client's rule for it, before the typical ones."""
    kind = kind_of(account)
    r = own or rule_for(rules, kind, side, counter)
    what = f"клиент: {own['account']} {own['side']}" if own else f"{kind} {side}"
    return {**ref, "debit": dr, "credit": kr, "line": line, "account": account, "kind": kind, "side": side,
            "counter": counter, "amount": amount, "column": r["column"] if r else NONE,
            "rule": what + (f" / {r['counter']}" if r and r.get("counter") else ""),
            "note": (r.get("note") or "") if r else "няма правило", "check": bool(r and r.get("check") == "yes")}


# ----------------------------------------------------------------------------- the workbook
def write(model, path, data_folder=None):
    calc = compute(model, data_folder)
    bk = S.Book(model, "ДА")
    wb = bk.wb
    form_k, form_eur, acc_ws, mv_ws = (wb.add_sheet(n) for n in (FORM, FORM_EUR, ACCOUNTS, MOVES))
    src = S.sources(bk, opr=False)
    texts = dict(COLUMNS)
    S.lists(bk, [("Asset_Columns", "Колона", [(c, texts[c]) for c in MOVE_COLS[VALUE] + MOVE_COLS[DEPR]]
                  + [(NONE, "не е движение")])])
    ai = _accounts_sheet(bk, acc_ws, calc)
    mi = _moves_sheet(bk, mv_ws, calc)
    cells = _form(bk, form_eur, calc, src, ai, mi, exact=True)
    cells_k = _form(bk, form_k, calc, src, ai, mi, exact=False, eur=cells)
    _checks(bk, calc, cells, cells_k)
    _guide(bk, calc)
    for ws in (form_k, form_eur):
        ws.landscape = ws.fit_width = True
    wb.save(path)
    return path


def _accounts_sheet(bk, ws, calc):
    m = bk.model
    heads = ["Ред", "Сметка", "Аналитичност / разпределение", "Наименование", "Вид",
             f"В началото\n{R.bg_date(m['prior_end'])}", f"В края\n{R.bg_date(m['end'])}"]
    ws.set(1, 1, "Сметките на всеки ред: отчетната стойност и амортизацията (група 24) — салдата, от които "
           "е балансът към двете дати.", bk.note)
    for j, h in enumerate(heads, 1):
        ws.set(3, j, h, bk.list_head)
    first = row = 4
    order = {c: i for i, c in enumerate(calc["lines"])}
    for it in sorted(calc["items"], key=lambda x: (order[x["line"]], x["kind"] != VALUE, x["account"], x["analytic"])):
        ws.set(row, 1, it["line"])
        ws.set(row, 2, it["account"], bk.bold)
        ws.set(row, 3, "разпределение" if it["how"] == "allocation" else it["analytic"] or None)
        ws.set(row, 4, it["name"] or None)
        ws.set(row, 5, it["kind"])
        ws.set(row, 6, it["start"], bk.money)
        ws.set(row, 7, it["end"], bk.money)
        row += 1
    last = max(first, row - 1)
    ws.widths.update({1: 12, 2: 9, 3: 30, 4: 44, 5: 13, 6: 16, 7: 16})
    ws.freeze = "A4"
    ws.filter = (3, 1, 7)
    return {"line": S.col_range(ACCOUNTS, 1, first, last), "kind": S.col_range(ACCOUNTS, 5, first, last),
            "start": S.col_range(ACCOUNTS, 6, first, last), "end": S.col_range(ACCOUNTS, 7, first, last)}


def _moves_sheet(bk, ws, calc):
    heads = ["Статия", "Дата", "Документ", "Партньор", "Дт", "Кт", "Сума", "Ред", "Сметка", "Вид", "Страна",
             "Колона", "Колона по правилата", "Правило", "Бележка"]
    ws.set(1, 1, "Движенията по сметките на дълготрайните активи за периода. Сменете „Колона“ (жълто) и ДА (EUR) "
           "се преизчислява; оранжево = различно от правилата.", bk.note)
    for j, h in enumerate(heads, 1):
        ws.set(3, j, h, bk.list_head)
    first = row = 4
    for m in calc["moves"]:
        ws.set(row, 1, f"{m['id']}/{m['no']}" if m["no"] else str(m["id"]))
        if m["date"]:
            ws.set(row, 2, m["date"], bk.date)
        ws.set(row, 3, " ".join(x for x in (m["document"], m["number"]) if x) or None)
        ws.set(row, 4, m["partner"] or None)
        ws.set(row, 5, m["debit"] or None)
        ws.set(row, 6, m["credit"] or None)
        ws.set(row, 7, m["amount"], bk.money)
        ws.set(row, 8, m["line"])
        ws.set(row, 9, m["account"], bk.bold)
        ws.set(row, 10, m["kind"])
        ws.set(row, 11, m["side"])
        ws.set(row, 12, m["column"], bk.input)
        ws.set(row, 13, m["column"], bk.grey)
        ws.set(row, 14, m["rule"], bk.grey)
        ws.set(row, 15, m["note"] or None, bk.wrap if m["check"] else bk.grey)
        row += 1
    last = max(first, row - 1)
    if row > first:
        ws.choice_from(first, 12, last, "Asset_Columns")
        ws.highlight(f"L{first}:L{last}", f"L{first}<>M{first}", bk.changed)
    ws.widths.update({1: 10, 2: 11, 3: 26, 4: 24, 5: 8, 6: 8, 7: 14, 8: 12, 9: 8, 10: 12, 11: 7, 12: 8, 13: 9,
                      14: 18, 15: 46})
    ws.freeze = "A4"
    ws.filter = (3, 1, 15)
    return {"amount": S.col_range(MOVES, 7, first, last), "line": S.col_range(MOVES, 8, first, last),
            "column": S.col_range(MOVES, 12, first, last)}


def _rows(bk, calc):
    """The form's rows: [(kind, code, text, parts)] — kind: group (a heading), line, sum (an article with
    parts), total (a group's or the section's), with the lines it adds up."""
    sheet = bk.model["data"]["sheet"]
    kids = calc["kids"]
    out = []
    for g in [k for k in kids[TOP] if sheet[k]["kind"] != "incl"]:
        own = [k for k in kids[g] if sheet[k]["kind"] != "incl"]
        if not own:
            out.append(("line", g, sheet[g]["text"].upper(), [g]))
            continue
        out.append(("group", g, sheet[g]["text"].upper(), []))
        members = []
        for a in own:
            parts = [k for k in kids[a] if sheet[k]["kind"] != "incl"]
            if parts:
                out.append(("sum", a, sheet[a]["text"], parts))
                out += [("part", p, sheet[p]["text"], [p]) for p in parts]
                members += parts
            else:
                out.append(("line", a, sheet[a]["text"], [a]))
                members.append(a)
        out.append(("total", g, f"Общо за група {sheet[g]['text'].split('.')[0]}", members))
    out.append(("total", TOP, "ОБЩО НЕТЕКУЩИ (ДЪЛГОТРАЙНИ) АКТИВИ", list(calc["lines"])))
    return out


def _form(bk, ws, calc, src, ai, mi, exact, eur=None):
    m = bk.model
    ncol = len(COLUMNS)
    first, last = 3, 2 + ncol
    S.header(bk, ws, "СПРАВКА ЗА НЕТЕКУЩИТЕ (ДЪЛГОТРАЙНИТЕ) АКТИВИ", None, last + 2, exact,
             when=f"за периода {R.bg_date(m['start'])} – {R.bg_date(m['end'])} г.")
    ws.set(7, 1, "Показатели", bk.head)
    ws.set(7, 2, "Ред", bk.head)
    for j, (code, text) in enumerate(COLUMNS):
        ws.set(7, first + j, text, bk.head)
        ws.set(8, first + j, int(code), bk.num)
    ws.set(7, last + 1, f"По баланса към {R.bg_date(m['end'])}", bk.head)
    ws.set(7, last + 2, "Разлика (15 − баланса)", bk.head)
    ws.set(8, 1, "а", bk.num)
    ws.set(8, 2, "б", bk.num)
    ws.set(8, last + 1, None, bk.num)
    ws.set(8, last + 2, None, bk.num)
    rows = _rows(bk, calc)
    at = {}
    r = 9
    for kind, code, text, parts in rows:
        at[(kind, code)] = r
        r += 1
    col_of = {code: first + j for j, (code, _) in enumerate(COLUMNS)}
    out = {}
    diffs = []
    zero = ZERO if exact else 0

    def put(rr, code, f, value, style):
        ws.set(rr, col_of[code], f, style)
        return value

    order = [x for x in rows if x[0] not in ("sum", "total")] + [x for x in rows if x[0] in ("sum", "total")]
    for kind, code, text, parts in order:          # the sums after the lines they add up
        rr = at[(kind, code)]
        sk = "section" if kind == "group" else "total" if kind in ("total", "sum") else "part" if kind == "part" else "line"
        ts, cs, ms = bk.styles(sk, exact)
        ws.set(rr, 1, text, ts)
        ws.set(rr, 2, None if kind == "group" else code, cs)        # a group's code is on its total
        if kind == "group":
            for j in range(ncol + 2):
                ws.set(rr, first + j, None, bk.empty)
            continue
        vals = {}
        if kind in ("sum", "total"):
            members = [at[("part" if (("part", p) in at) else "line", p)] for p in parts]
            for c, _ in COLUMNS:
                cc = col_of[c]
                v = sum((out[(p, c)] for p in parts), zero)
                refs = ",".join(X.ref(x, cc) for x in members)
                vals[c] = put(rr, c, X.Formula(f"SUM({refs})", v), v, ms)
        else:
            line = code
            for c in ("1", "8"):
                kind_ = VALUE if c == "1" else DEPR
                e = calc["start"][(line, kind_)]
                f = (f'SUMIFS({ai["start"]},{ai["line"]},"{line}",{ai["kind"]},"{kind_}")')
                if exact:
                    vals[c] = put(rr, c, X.Formula(f, e), e, ms)
                else:
                    vals[c] = put(rr, c, S.k_cell(f"{S.q(FORM_EUR)}!{X.ref(rr, col_of[c])}", e, calc["k"][(line, c)]),
                                  calc["k"][(line, c)], ms)
            for c in MOVE_COLS[VALUE] + MOVE_COLS[DEPR]:
                e = calc["eur"][(line, c)]
                if exact:
                    f = f'SUMIFS({mi["amount"]},{mi["line"]},"{line}",{mi["column"]},"{c}")'
                    vals[c] = put(rr, c, X.Formula(f, e), e, ms)
                else:
                    vals[c] = put(rr, c, S.k_cell(f"{S.q(FORM_EUR)}!{X.ref(rr, col_of[c])}", e, calc["k"][(line, c)]),
                                  calc["k"][(line, c)], ms)
            for c, (a, p, n) in (("4", ("1", "2", "3")), ("7", ("4", "5", "6")), ("11", ("8", "9", "10")),
                                 ("14", ("11", "12", "13"))):
                v = vals[a] + vals[p] - vals[n]
                vals[c] = put(rr, c, X.Formula(f"{X.ref(rr, col_of[a])}+{X.ref(rr, col_of[p])}-{X.ref(rr, col_of[n])}",
                                               v), v, ms)
            v = vals["7"] - vals["14"]
            vals["15"] = put(rr, "15", X.Formula(f"{X.ref(rr, col_of['7'])}-{X.ref(rr, col_of['14'])}", v), v, ms)
        for c, _ in COLUMNS:
            out[(code, c)] = vals[c]
        item = src["Б"][code]
        ref, bal = item["cur"] if exact else item["cur_k"]
        ws.set(rr, last + 1, X.Formula(ref, bal), ms)
        d = vals["15"] - bal
        ws.set(rr, last + 2, X.Formula(f"{X.ref(rr, col_of['15'])}-{X.ref(rr, last + 1)}", d), ms)
        diffs.append((X.ref(rr, last + 2), d, code))
    end = r - 1
    ws.highlight(f"{X.ref(9, last + 2)}:{X.ref(end, last + 2)}", f"ABS({X.ref(9, last + 2)})>0.004", bk.bad)
    S.signature(bk, ws, end + 3, 10)
    ws.widths.update({1: 44, 2: 11})
    for j in range(ncol + 2):
        ws.widths[first + j] = 13 if exact else 10
    ws.freeze = X.ref(9, 3)
    return {"diff": diffs, "values": out}


def _checks(bk, calc, cells, cells_k):
    m = bk.model
    ok_eur = all(abs(d) < Decimal(S.EPS) for _, d, _ in cells["diff"])
    ok_k = all(d == 0 for _, d, _ in cells_k["diff"])
    formulas = [
        (f"Балансовата стойност в края (колона 15) = баланса към {R.bg_date(m['end'])}, ред по ред (до цент)",
         "IF(AND(" + ",".join(f"ABS({S.q(FORM_EUR)}!{r})<{S.EPS}" for r, _, _ in cells["diff"]) + f'),"{S.OK}","{S.BAD}")',
         ok_eur, f"„{FORM_EUR}“: колоната „Разлика“ — нула на всеки ред"),
        ("Същото в хиляди",
         "IF(AND(" + ",".join(f"{S.q(FORM)}!{r}=0" for r, _, _ in cells_k["diff"]) + f'),"{S.OK}","{S.BAD}")',
         ok_k, f"„{FORM}“: колоната „Разлика“ в хиляди"),
    ]
    remarks = []
    if not calc["journal"]:
        remarks.append({"group": "ДА", "ok": None, "text": "без хронология движенията са оборотите от ведомостта: "
                        "дебитът — постъпили (начислена), кредитът — излезли (отписана); последващите оценки не "
                        "се отделят"})
    if not ok_eur:
        bad = [code for r, d, code in cells["diff"] if abs(d) >= Decimal(S.EPS)]
        remarks.append({"group": "ДА", "ok": False, "text": "движенията не стигат до баланса на редове "
                        + ", ".join(bad) + " — сметка, която е сменила реда си, или движение без правило"})
    seen = set()
    for x in calc["notes"]:
        key = (x["account"], x["counter"], x["side"], x["column"])
        if key not in seen:
            seen.add(key)
            remarks.append({"group": "за потвърждение", "ok": None,
                            "text": f"{x['side']} {x['account']} / {x['counter']} → колона {x['column']}: {x['note']}"})
    remarks.append({"group": "ДА", "ok": None, "text":
                    "в хиляди отчетната стойност на всеки ред е закръглена сама, а амортизацията е разликата до "
                    "баланса — така колона 15 е редът от баланса (ВО-11)"})
    for line, column, by in calc["rounded"]:
        remarks.append({"group": "ДА", "ok": None, "text": f"{line}: движение няма, а балансът закръглява реда на "
                        f"{calc['on_balance'][line][0][1]} и {calc['on_balance'][line][1][1]} хил. — разликата от {by} хил. е в "
                        f"колона {column}, само в хиляди"})
    if calc["charged"]:
        remarks.append({"group": "ДА", "ok": None, "text": f"начислената амортизация в хиляди е {calc['charged'][0]}, а в ОПР — {calc['charged'][1]}: "
                        "точните суми са равни, а разликата е от закръглението по редове"})
    remarks += CH.check(m, "fixed-assets", CH.cell_figures(*made_of(calc)))
    g0 = sum((v for (l, kind), v in calc["start"].items() if kind == VALUE), ZERO)
    g1 = sum((v for (l, kind), v in calc["end"].items() if kind == VALUE), ZERO)
    d0 = sum((v for (l, kind), v in calc["start"].items() if kind == DEPR), ZERO)
    d1 = sum((v for (l, kind), v in calc["end"].items() if kind == DEPR), ZERO)
    headline = [f"ДА: отчетна стойност {S.fmt(g0)} → {S.fmt(g1)}, амортизация {S.fmt(d0)} → {S.fmt(d1)}, балансова "
                f"стойност {S.fmt(g1 - d1)}; движения: {len(calc['moves'])}"]
    S.checks_sheet(bk, formulas, remarks, headline)


def _guide(bk, calc):
    m = bk.model
    S.guide(bk, [
        (f"{m['firm']} — справка за нетекущите (дълготрайните) активи, {R.bg_date(m['start'])} – "
         f"{R.bg_date(m['end'])}", bk.title),
        "Редовете са статиите от раздел „Б. Нетекущи (дълготрайни) активи“ на баланса; колоните — отчетната "
        "стойност, последващите оценки и амортизацията в началото, през периода и в края.",
        "",
        ("Как се чете", bk.bold),
        f"1. „{FORM}“ — справката в хиляди; „{FORM_EUR}“ — същата до цент.",
        f"2. „{ACCOUNTS}“ — сметките на всеки ред със салдата им към двете дати: група 24 е амортизацията, "
        "останалите — отчетната стойност. Колони 1 и 8 са сумата им в началото.",
        f"3. „{MOVES}“ — движенията през периода: покупки и прехвърляния (постъпили), продажби и отписвания "
        "(излезли), начислена и отписана амортизация, последващи оценки. Прехвърляне между две сметки на един "
        "и същ ред не е движение.",
        "4. Вдясно от справката: редът от баланса и разликата — нула на всеки ред, когато движенията обясняват "
        "салдата.",
        "",
        ("Как се променя", bk.bold),
        f"• В „{MOVES}“ жълтата клетка „Колона“ има падащ списък (листът „{S.LISTS}“). Сменете колоната — "
        f"„{FORM_EUR}“ и „{FORM}“ се преизчисляват. Оранжево = различно от предложеното от плъгина.",
        "• Хилядите са ROUND на сумите до цент; поправките от закръгляването са в самата формула (+1 / −1). "
        "Отчетната стойност е закръглена сама, амортизацията стига до баланса.",
        "• След смяна на колона поправките остават, където са били: ако контролата в хиляди покаже ✗, кажете на "
        "Claude — изгражда справката отново с новата колона като правило на клиента и хилядите пак се засичат.",
        "• Кажете на Claude кое движение е в друга колона и защо — то става правило на клиента и следващата справка "
        "го ползва.",
    ])
