#!/usr/bin/env python3
"""equity — отчет за собствения капитал (ОСК, СС 1 Приложение № 4), from the books.

The columns are the lines of the баланс's section „А. Собствен капитал“ (reporting/data/equity.csv): an
account belongs to the column its balance rule puts it on. The rows:
  1    the balances at the end of the year before (the баланс's comparative column);
  6    the result of the period — the ОПР's, in the column of the current result;
  2, 3, 5, 7, 8, 9, 10, 12
       the movements of the equity accounts in the хронология, each side of a correspondence by
       reporting/data/equity-map.csv (account, counter-account, side of the equity account → row) and the
       client's equity_rules before them; the closing of the result accounts into 123 is not a movement
       (row 6 is the result), and a movement without a rule goes to 10 for the accountant to confirm;
  11, 13
       the balances at the end — which must be the баланс's: each column is checked.
In thousands, each column is rounded by the largest remainder so that it ends on the баланс's thousands,
with row 6 fixed at the ОПР's; a report the accountant checked keeps its own (checked.py).

The workbook „Собствен капитал … .xlsx“: ОСК (in thousands), ОСК (EUR) — the movements added up with
formulas, Движения — every movement with its row as a drop-down, Баланс, ОПР, Контроли, Списъци, Указания.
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
FORM, FORM_EUR, MOVES = "ОСК", "ОСК (EUR)", "Движения"
ATOMS = ["2", "3", "5-а", "5-б", "7", "7-а", "8", "9-а", "9-б", "10", "12"]      # the rows a movement may take


def load(folder=None):
    d = folder or ST._data_dir()
    rows = ST.read_csv(os.path.join(d, "equity.csv"))
    return {"columns": [r for r in rows if r["kind"] == "column"],
            "rows": [r for r in rows if r["kind"] == "row"],
            "rules": ST.read_csv(os.path.join(d, "equity-map.csv"))}


def rule_for(rules, account, counter, side):
    """The client's rule before a typical one; then the longest account, a named counter-account (the
    longest), a rule for the side before one for both."""
    best, key = None, None
    for own, pool in rules:
        for r in pool:
            if not account.startswith(r["account"]):
                continue
            if r.get("counter") and not counter.startswith(r["counter"]):
                continue
            if r["side"] not in ("±", side):
                continue
            k = (own, len(r["account"]), len(r.get("counter") or ""), r["side"] != "±")
            if key is None or k > key:
                best, key = r, k
    return best


def column_of(model, account, columns):
    """The column of an equity account: the line its balance rule puts it on (None if not in the section)."""
    if not account.startswith("1"):                # the capital is class 1 (10, 11, 12); 6 and 7 are the result
        return None
    data, client = model["data"], model["client"]
    acc = model["accounts"].get(account) or {}
    side = ST.side_of(acc.get("closing") or acc.get("opening") or Decimal(-1))
    r = ST.balance_rule(data["balance_rules"], account, side, "", client["balance_rules"], model["names"].get(account, ""))
    if r is None:
        return None
    return columns.get(r["target"])


def compute(model, data_folder=None):
    """{columns, rows, moves: [...], eur: {(row, column code): Decimal}, k: {(row, column code): int},
    opening, closing, notes} — the ОСК of the model's period."""
    d = load(data_folder)
    columns = {c["source"]: c for c in d["columns"] if c["source"] != "П-А"}
    rules = [(1, model["client"].get("equity_rules") or []), (0, d["rules"])]
    moves, notes = [], []
    cache = {}

    def col(account):
        if account not in cache:
            cache[account] = column_of(model, account, columns)
        return cache[account]

    for index, e in model["entries"]:
        pairs, rest = books.pairs(e)
        ref = {"entry": index, "id": e["id"], "no": e["no"], "date": books.entry_day(e), "document": e["document"],
               "number": e["number"], "partner": e["partner"]}
        for dr, kr, amount in pairs:
            for side, account, counter in (("Дт", dr, kr), ("Кт", kr, dr)):
                c = col(account)
                if c is not None:
                    moves.append(_move(ref, account, counter, side, amount, c, rules, dr, kr))
        for line in rest:
            c = col(line["account"])
            if c is None:
                continue
            side = "Дт" if line["side"] == "D" else "Кт"
            others = sorted({x["account"] for x in rest if x["side"] != line["side"]})
            found = {(r or {}).get("row") for r in (rule_for(rules, line["account"], o, side) for o in others)}
            m = _move(ref, line["account"], "+".join(others), side, line["amount"], c, rules,
                      *(("+".join(others), line["account"]) if side == "Кт" else (line["account"], "+".join(others))))
            if len(found) != 1:
                m["row"], m["rule"], m["note"] = "10", "", ("статия с няколко сметки от двете страни — редът зависи "
                                                            "от насрещната сметка: изберете го")
                m["check"] = True
            moves.append(m)

    codes = [c["code"] for c in d["columns"]]
    b = model["balance"]
    opening = {c["code"]: S.dec(b["prior"]["values"].get(c["source"])) for c in d["columns"]}
    closing = {c["code"]: S.dec(b["current"]["values"].get(c["source"])) for c in d["columns"]}
    k_open = {c["code"]: int(b["prior_thousands"]["lines"].get(c["source"], 0)) for c in d["columns"]}
    k_close = {c["code"]: int(b["thousands"]["lines"].get(c["source"], 0)) for c in d["columns"]}
    result_col = columns["П-А-VI"]["code"]
    result = S.dec((model["opr"]["values"] or {}).get("result"))
    k_result = int(S.dec(((model["opr"]["thousands"] or {}).get("values") or {}).get("result")))
    eur = defaultdict(lambda: ZERO)
    for m in moves:
        if m["row"] in ATOMS:
            eur[(m["row"], m["column"])] += m["signed"]
    k, rounded = {}, []
    for code in codes[:-1]:
        items = [(row, eur[(row, code)] / THOUSAND) for row in ATOMS]
        total = k_close[code] - k_open[code]
        if code == result_col:
            total -= k_result
        moved, left = rounding.movements(items, total, "10", "10")
        if left:
            rounded.append((code, left))
        k.update({(row, code): v for row, v in moved.items()})
    for m in moves:
        if m.get("check") and m["row"] != NONE:
            notes.append(m)
    calc = {"columns": d["columns"], "rows": d["rows"], "moves": moves, "eur": eur, "k": k,
            "opening": opening, "closing": closing, "k_open": k_open, "k_close": k_close,
            "result": result, "k_result": k_result, "result_col": result_col, "notes": notes, "rounded": rounded}
    k.update(CH.cells(model, "equity", *made_of(calc)))
    return calc


def made_of(calc):
    """What the form is made of: [(key, exact, thousands)] of the movements' cells, key = (row, column), and of what is
    taken from the баланс and the ОПР."""
    codes = [c["code"] for c in calc["columns"]][:-1]
    amounts = [((row, col), calc["eur"][(row, col)], calc["k"][(row, col)]) for col in codes for row in ATOMS]
    taken = [((row, col), x[col], k[col]) for row, x, k in (("1", calc["opening"], calc["k_open"]),
                                                            ("13", calc["closing"], calc["k_close"])) for col in codes]
    return amounts, taken + [(("6", calc["result_col"]), calc["result"], calc["k_result"])]


def _move(ref, account, counter, side, amount, column, rules, dr, kr):
    r = rule_for(rules, account, counter, side)
    own = r is not None and any(r is x for x in rules[0][1])
    return {**ref, "account": account, "counter": counter, "side": side, "amount": amount, "debit": dr,
            "credit": kr, "column": column["code"], "line": column["source"],
            "signed": amount if side == "Кт" else -amount,
            "row": r["row"] if r else "10", "rule": (("клиент: " if own else "типично: ") + r["account"]
                                                     + ("/" + r["counter"] if r.get("counter") else "")
                                                     + " " + r["side"]) if r else "без правило",
            "note": (r.get("note") or "") if r else "няма правило: изберете ред",
            "check": (r is None) or r.get("check") == "yes"}


# ----------------------------------------------------------------------------- the workbook
def write(model, path, data_folder=None):
    if not model["opr"]["values"] or not model["files"]["хронология"]:
        raise R.E.InputError("ОСК иска хронологията за периода (движенията по капитала и резултата по ОПР)")
    calc = compute(model, data_folder)
    bk = S.Book(model, "ОСК")
    wb = bk.wb
    form_k, form_eur, moves = wb.add_sheet(FORM), wb.add_sheet(FORM_EUR), wb.add_sheet(MOVES)
    src = S.sources(bk)
    row_texts = {r["code"]: r["text"] for r in calc["rows"]}
    choices = [(code, row_texts[code]) for code in ATOMS] + [(NONE, "не е движение на капитала (резултатът е ред 6)")]
    S.lists(bk, [("Equity_Rows", "Ред", choices)])
    mv = _moves_sheet(bk, moves, calc)
    cells = _form(bk, form_eur, calc, src, mv, exact=True)
    cells_k = _form(bk, form_k, calc, src, mv, exact=False, eur_cells=cells)
    _checks(bk, calc, cells, cells_k)
    _guide(bk)
    for ws in (form_k, form_eur):
        ws.landscape = ws.fit_width = True
    wb.save(path)
    return path


def _moves_sheet(bk, ws, calc):
    heads = ["Статия", "Дата", "Документ", "Партньор", "Дт", "Кт", "Сума", "Сметка", "Страна", "Колона",
             "Ред", "Ред по правилата", "Със знак", "Правило", "Бележка"]
    ws.set(1, 1, "Движенията по сметките на собствения капитал за периода — всяка страна на всяка "
           "кореспонденция. Сменете „Ред“ (жълто) и ОСК (EUR) се преизчислява; оранжево = различно от правилата.",
           bk.note)
    for j, h in enumerate(heads, 1):
        ws.set(3, j, h, bk.list_head)
    first = row = 4
    for m in calc["moves"]:
        ws.set(row, 1, f"{m['id']}/{m['no']}" if m["no"] else str(m["id"]))
        if m["date"]:
            ws.set(row, 2, m["date"], bk.date)
        ws.set(row, 3, " ".join(x for x in (m["document"], m["number"]) if x) or None)
        ws.set(row, 4, m["partner"] or None)
        ws.set(row, 5, m["debit"])
        ws.set(row, 6, m["credit"])
        ws.set(row, 7, m["amount"], bk.money)
        ws.set(row, 8, m["account"], bk.bold)
        ws.set(row, 9, m["side"])
        ws.set(row, 10, m["column"])
        ws.set(row, 11, m["row"], bk.input)
        ws.set(row, 12, m["row"], bk.grey)
        ws.set(row, 13, X.Formula(f'IF(I{row}="Кт",G{row},-G{row})', m["signed"]), bk.money)
        ws.set(row, 14, m["rule"], bk.grey)
        ws.set(row, 15, m["note"] or None, bk.wrap if m["check"] else bk.grey)
        row += 1
    last = max(first, row - 1)
    if row > first:
        ws.choice_from(first, 11, last, "Equity_Rows")
        ws.highlight(f"K{first}:K{last}", f"K{first}<>L{first}", bk.changed)
    ws.widths.update({1: 10, 2: 11, 3: 22, 4: 24, 5: 7, 6: 7, 7: 14, 8: 8, 9: 7, 10: 8, 11: 7, 12: 9, 13: 14,
                      14: 22, 15: 50})
    ws.freeze = "A4"
    ws.filter = (3, 1, 15)
    return {"amount": S.col_range(MOVES, 13, first, last), "column": S.col_range(MOVES, 10, first, last),
            "row": S.col_range(MOVES, 11, first, last)}


def _sumifs(mv, column, row):
    return f'SUMIFS({mv["amount"]},{mv["column"]},"{column}",{mv["row"]},"{row}")'


def _form(bk, ws, calc, src, mv, exact, eur_cells=None):
    """The form; → {(row code, column code): cell reference} (and the balance check row)."""
    cols = calc["columns"]
    first_col, last = 3, 2 + len(cols)
    title = "ОТЧЕТ ЗА СОБСТВЕНИЯ КАПИТАЛ"
    S.header(bk, ws, title, None, last, exact)
    # the column headings: a group over its parts, the rest down two rows
    groups = defaultdict(list)
    for j, c in enumerate(cols):
        head, _, part = c["text"].partition(" — ")
        groups[head].append((j, part))
    ws.set(7, 1, "Показатели", bk.head)
    ws.merge(7, 1, 8, 1)
    ws.set(8, 1, None, bk.head)
    ws.set(7, 2, "Ред", bk.head)
    ws.merge(7, 2, 8, 2)
    ws.set(8, 2, None, bk.head)
    for head, parts in groups.items():
        c0 = first_col + parts[0][0]
        c1 = first_col + parts[-1][0]
        if parts[0][1]:
            ws.set(7, c0, head, bk.head)
            for j in range(c0 + 1, c1 + 1):
                ws.set(7, j, None, bk.head)
            ws.merge(7, c0, 7, c1)
            for j, part in parts:
                ws.set(8, first_col + j, part, bk.head)
        else:
            ws.set(7, c0, head, bk.head)
            ws.set(8, c0, None, bk.head)
            ws.merge(7, c0, 8, c0)
    ws.set(9, 1, "а", bk.num)
    ws.set(9, 2, "б", bk.num)
    for j, c in enumerate(cols):
        ws.set(9, first_col + j, int(c["code"]), bk.num)
    at = {}
    row = 10
    rows = calc["rows"]
    for r in rows:
        at[r["code"]] = row
        row += 1
    out = {}
    total_col = cols[-1]["code"]
    sums = ("4", "5", "9", "11", "13")             # after the rows they add up
    for r in [r for r in rows if r["code"] not in sums] + [r for s in sums for r in rows if r["code"] == s]:
        code = r["code"]
        rr = at[code]
        kind = "total" if code in ("1", "4", "11", "13") else "part" if r["parent"] else "line"
        ts, cs, ms = bk.styles(kind, exact)
        ws.set(rr, 1, r["text"], ts)
        ws.set(rr, 2, code, cs)
        for j, c in enumerate(cols):
            cc = first_col + j
            col = c["code"]
            if col == total_col:
                value = sum((out[(code, x["code"])][1] for x in cols[:-1]), ZERO if exact else 0)
                f = X.Formula(f"SUM({X.ref(rr, first_col)}:{X.ref(rr, cc - 1)})", value)
            else:
                f, value = _cell(calc, src, mv, code, c, at, first_col + j, exact, eur_cells, out)
            ws.set(rr, cc, f, ms)
            out[(code, col)] = (X.ref(rr, cc), value)
    # the баланс at the end, beside the form's end
    rb = row + 1
    ws.set(rb, 1, f"По баланса към {R.bg_date(bk.model['end'])}", bk.text_section)
    ws.set(rb + 1, 1, "Разлика (ред 13 − баланса)", bk.text_total)
    ws.set(rb, 2, None, bk.code_section)
    ws.set(rb + 1, 2, None, bk.code_total)
    diffs = []
    for j, c in enumerate(cols):
        cc = first_col + j
        item = src["Б"][c["source"]]
        ref, val = item["cur"] if exact else item["cur_k"]
        ws.set(rb, cc, X.Formula(ref, val), bk.styles("section", exact)[2])
        d = out[("13", c["code"])][1] - val
        ws.set(rb + 1, cc, X.Formula(f"{X.ref(at['13'], cc)}-{X.ref(rb, cc)}", d), bk.styles("total", exact)[2])
        diffs.append((X.ref(rb + 1, cc), d))
    ws.highlight(f"{X.ref(rb + 1, first_col)}:{X.ref(rb + 1, last)}", f"ABS({X.ref(rb + 1, first_col)})>0.004",
                 bk.bad)
    out["diff"] = diffs
    S.signature(bk, ws, rb + 4, 8)
    ws.widths.update({1: 46, 2: 6})
    for j in range(len(cols)):
        ws.widths[first_col + j] = 14 if exact else 11
    ws.freeze = X.ref(10, 3)
    return out


def _cell(calc, src, mv, code, c, at, cc, exact, eur_cells, out):
    """One cell of the form (not of the total column): (formula, value)."""
    col = c["code"]
    item = src["Б"][c["source"]]
    sums = {"4": ("1", "2", "3"), "5": ("5-а", "5-б"), "9": ("9-а", "9-б"),
            "11": ("4", "5", "6", "7", "8", "9", "10"), "13": ("11", "12")}
    if code == "1":
        ref, value = item["pri"] if exact else item["pri_k"]
        return X.Formula(ref, value), value
    if code in sums:
        parts = sums[code]
        value = sum((out[(p, col)][1] for p in parts), ZERO if exact else 0)
        return X.Formula("+".join(X.ref(at[p], cc) for p in parts), value), value
    if code == "6":
        if col != calc["result_col"]:
            return (Decimal(0), Decimal(0)) if exact else (0, 0)
        o = src["О"]["result"]
        ref, value = o["cur"] if exact else o["cur_k"]
        return X.Formula(ref, value), value
    if code == "7":
        if exact:
            value = calc["eur"][("7", col)] + calc["eur"][("7-а", col)]
            return X.Formula(f"{_sumifs(mv, col, '7')}+{_sumifs(mv, col, '7-а')}", value), value
        value = calc["k"][("7", col)] + calc["k"][("7-а", col)]
        return _k(eur_cells[("7", col)][0], calc["eur"][("7", col)] + calc["eur"][("7-а", col)], value), value
    if exact:
        value = calc["eur"][(code, col)]
        return X.Formula(_sumifs(mv, col, code), value), value
    value = calc["k"][(code, col)]
    return _k(eur_cells[(code, col)][0], calc["eur"][(code, col)], value), value


def _k(eur_ref, exact, k):
    return S.k_cell(f"{S.q(FORM_EUR)}!{eur_ref}", exact, k)


def _checks(bk, calc, cells, cells_k):
    m = bk.model
    ok_eur = all(abs(d) < Decimal(S.EPS) for _, d in cells["diff"])
    ok_k = all(d == 0 for _, d in cells_k["diff"])
    formulas = [
        (f"Салдото в края по всяка колона = баланса към {R.bg_date(m['end'])} (до цент)",
         "IF(AND(" + ",".join(f"ABS({S.q(FORM_EUR)}!{r})<{S.EPS}" for r, _ in cells["diff"]) + f'),"{S.OK}","{S.BAD}")',
         ok_eur, f"„{FORM_EUR}“: ред 13 − баланса, по колони — всички нула"),
        ("Същото в хиляди",
         "IF(AND(" + ",".join(f"{S.q(FORM)}!{r}=0" for r, _ in cells_k["diff"]) + f'),"{S.OK}","{S.BAD}")',
         ok_k, f"„{FORM}“: ред 13 − баланса в хиляди, по колони"),
    ]
    remarks = []
    if not ok_eur:
        bad = [(c["text"], d) for c, (_, d) in zip(calc["columns"], cells["diff"]) if abs(d) >= Decimal(S.EPS)]
        remarks.append({"group": "ОСК", "ok": False, "text": "движенията не стигат до баланса: " + "; ".join(
            f"{t} {S.fmt(d)}" for t, d in bad) + " — движение без сметка от капитала, разлика от превалутирането "
            "или резултат по ОПР ≠ текущата печалба в баланса"})
    seen = set()
    for x in calc["notes"]:
        key = (x["account"], x["counter"], x["side"], x["row"])
        if key in seen:
            continue
        seen.add(key)
        remarks.append({"group": "за потвърждение", "ok": None,
                        "text": f"{x['side']} {x['account']} / {x['counter']} → ред {x['row']}: {x['note']}"})
    transfer = [x for x in calc["moves"] if x["account"][:3] in ("121", "122") and x["counter"].startswith("123")]
    if transfer:
        remarks.append({"group": "за потвърждение", "ok": None, "text":
                        "резултатът от миналата година, прехвърлен към натрупания (123 → 122 / 121), е в ред 10 "
                        "„Други изменения“; някои го показват в ред 7 (ВО-10)"})
    texts = {c["code"]: c["text"] for c in calc["columns"]}
    for code, by in calc["rounded"]:
        remarks.append({"group": "ОСК", "ok": None, "text": f"„{texts[code]}“: движение няма, а балансът закръглява сумата на "
                        f"{calc['k_open'][code]} и {calc['k_close'][code]} хил. — разликата от {abs(by)} хил. е в ред 10, само в хиляди"})
    remarks += CH.check(m, "equity", CH.cell_figures(*made_of(calc)))
    total = calc["columns"][-1]["code"]
    rows = sorted({x["row"] for x in calc["moves"] if x["row"] in ATOMS})
    headline = [f"ОСК: собствен капитал {S.fmt(calc['opening'][total])} → {S.fmt(calc['closing'][total])} "
                f"({calc['k_open'][total]} → {calc['k_close'][total]} хил.), резултат по ОПР {S.fmt(calc['result'])}; "
                f"движения по капитала: {sum(1 for x in calc['moves'] if x['row'] in ATOMS)}"
                + (f" (редове {', '.join(rows)})" if rows else "")]
    S.checks_sheet(bk, formulas, remarks, headline)


def _guide(bk):
    m = bk.model
    S.guide(bk, [
        (f"{m['firm']} — отчет за собствения капитал, {R.bg_date(m['start'])} – {R.bg_date(m['end'])}", bk.title),
        "По формата на СС 1 (Приложение № 4): колоните са редовете от раздел „А. Собствен капитал“ на баланса, "
        "редовете — салдото в началото, движенията през периода и салдото в края.",
        "",
        ("Как се чете", bk.bold),
        f"1. „{FORM}“ — отчетът в хиляди, както се подава; „{FORM_EUR}“ — същият до цент.",
        f"2. Ред 1 е балансът към края на предходната година (листът „{S.BAL}“), ред 6 — резултатът по ОПР "
        f"(листът „{S.OPR}“), останалите редове — движенията по сметките на капитала от хронологията.",
        f"3. „{MOVES}“ — всяко движение: статията, сметките, сумата, колоната (по правилото за баланса на "
        "сметката) и реда. Приключването на приходите и разходите към 123 не е движение — то е резултатът "
        "в ред 6.",
        "4. Под отчета: балансът към края на периода и разликата — нула по всяка колона, когато движенията "
        "обясняват салдата.",
        "",
        ("Как се променя", bk.bold),
        f"• В „{MOVES}“ жълтата клетка „Ред“ има падащ списък (листът „{S.LISTS}“). Сменете реда — "
        f"„{FORM_EUR}“ и „{FORM}“ се преизчисляват. Оранжево = различно от предложеното от плъгина.",
        f"• Хилядите са ROUND на сумите до цент; където закръгляването по метода на най-големия остатък е "
        "преместило клетка с хиляда, поправката е в самата формула (+1 / −1).",
        "• След смяна на ред поправките остават, където са били: ако контролата в хиляди покаже ✗, кажете на "
        "Claude — изгражда отчета отново с новия ред като правило на клиента и хилядите пак се засичат.",
        "• Кажете на Claude кое движение е в друг ред и защо — то става правило на клиента и следващият отчет "
        "го ползва.",
    ])
