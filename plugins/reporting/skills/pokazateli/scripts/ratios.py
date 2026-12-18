#!/usr/bin/env python3
"""ratios — икономически показатели: the usual ratios of rentability, efficiency, liquidity, financial
autonomy and the turnover of the inventories, from the баланс and the ОПР of the report.

The definitions are reporting/data/ratios.csv:
  input  a figure: „Б:код“ a line of the баланс (and „Б:П-В:до“ / „Б:П-В:над“ the liabilities due within /
         after one year), „О:код“ a line of the ОПР („О:result“ the result), „avg(Б:код)“ a balance line's
         average of the period's start and end, „days“ the days of the period (360 a year, 30 a month);
  ratio  a formula over the inputs' codes (+ − * / and brackets, separated by spaces).
The workbook „Показатели … .xlsx“:
  Показатели     every ratio for the period and the year before, its formula, the change;
  Изходни данни  every input as a formula over „Баланс“ and „ОПР“ — in thousands (as the forms are
                 filed) or to the cent, by a switch; the days of the period are a yellow cell;
  Баланс, ОПР    the lines of the forms (sheets.sources);
  Контроли, Указания.
The year before needs last year's ОПР in the client's file; an average needs the balance a year earlier
still, so its ratios show „—“ there.
"""
from __future__ import annotations

import os
import sys
from decimal import Decimal, InvalidOperation

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)
import report as R  # noqa: E402
import sheets as S  # noqa: E402
import statements as ST  # noqa: E402
import xlsx_writer as X  # noqa: E402

ZERO = Decimal(0)
NA = "—"
SHEET, INPUTS = "Показатели", "Изходни данни"
EXACT, THOUSANDS = "до цент", "в хиляди"
OPS = {"+", "-", "*", "/"}


def load(folder=None):
    d = folder or ST._data_dir()
    rows = ST.read_csv(os.path.join(d, "ratios.csv"))
    return [r for r in rows if r["kind"] == "input"], [r for r in rows if r["kind"] == "ratio"]


# ----------------------------------------------------------------------------- the formulas
def parse(text):
    """„( КВ + КИ + ПС ) / КЗ“ → a tree: ("op", op, a, b) or ("arg", token)."""
    tokens = text.split()
    pos = 0

    def take():
        nonlocal pos
        pos += 1
        return tokens[pos - 1]

    def expr():
        node = term()
        while pos < len(tokens) and tokens[pos] in ("+", "-"):
            op = take()
            node = ("op", op, node, term())
        return node

    def term():
        node = factor()
        while pos < len(tokens) and tokens[pos] in ("*", "/"):
            op = take()
            node = ("op", op, node, factor())
        return node

    def factor():
        if pos >= len(tokens):
            raise ValueError(f"формулата свършва рано: „{text}“")
        t = take()
        if t == "(":
            node = expr()
            if pos >= len(tokens) or take() != ")":
                raise ValueError(f"няма затваряща скоба: „{text}“")
            return node
        if t in OPS or t == ")":
            raise ValueError(f"„{t}“ на неочаквано място: „{text}“")
        return ("arg", t)

    tree = expr()
    if pos != len(tokens):
        raise ValueError(f"излишно „{tokens[pos]}“: „{text}“")
    return tree


def args(tree):
    if tree[0] == "arg":
        return [tree[1]]
    return args(tree[2]) + args(tree[3])


def to_excel(tree, ref, ops=None):
    """The formula's text with each argument replaced by ref(argument); ops: how to write the operators."""
    if tree[0] == "arg":
        return ref(tree[1])
    _, op, a, b = tree
    left, right = to_excel(a, ref, ops), to_excel(b, ref, ops)
    if op in ("*", "/") and b[0] == "op" and b[1] in ("+", "-", "*", "/"):
        right = f"({right})"
    if op in ("*", "/") and a[0] == "op" and a[1] in ("+", "-"):
        left = f"({left})"
    if op == "-" and b[0] == "op" and b[1] in ("+", "-"):
        right = f"({right})"
    return f"{left}{(ops or {}).get(op, op)}{right}"


def value(tree, get):
    """The formula's value, NA when an argument is NA or a division is by zero."""
    if tree[0] == "arg":
        return get(tree[1])
    _, op, a, b = tree
    x, y = value(a, get), value(b, get)
    if x == NA or y == NA:
        return NA
    try:
        if op == "+":
            return x + y
        if op == "-":
            return x - y
        if op == "*":
            return x * y
        if not y:
            return NA
        return x / y
    except InvalidOperation:
        return NA


def describe(tree):
    """The input's formula in words."""
    def word(t):
        if t.startswith("Б:"):
            return f"баланс {t[2:]}"
        if t.startswith("О:"):
            return "ОПР резултат" if t[2:] == "result" else f"ОПР {t[2:]}"
        if t.startswith("avg(Б:"):
            return f"(баланс {t[6:-1]} в началото + в края) / 2"
        if t == "days":
            return "дни в периода"
        return t
    return to_excel(tree, word, {"+": " + ", "-": " − ", "*": " × ", "/": " / "})


# ----------------------------------------------------------------------------- the model
def days(model):
    n = len(model["periods"])
    return 360 if n >= 12 else 30 * n


def compute(model, data_folder=None):
    """{inputs: [{code, text, how, cur, pri, note}], ratios: [{code, group, text, formula, cur, pri, fmt}],
    used: "k"} — values in thousands for the inputs (as the workbook opens), the ratios from them."""
    inputs, ratios = load(data_folder)
    return _values(model, inputs, ratios, "k")


def _source_value(model, token, which, scale):
    """One argument of an input: a figure of the баланс or the ОПР (in thousands with scale "k")."""
    b, o = model["balance"], model["opr"]
    if token == "days":
        return Decimal(days(model) if which == "cur" else 360)
    if token.startswith("avg(Б:") and token.endswith(")"):
        if which == "pri":
            return NA
        code = token[6:-1]
        return (_source_value(model, f"Б:{code}", "cur", scale) + _source_value(model, f"Б:{code}", "pri", scale)) / 2
    if token.startswith("Б:"):
        code = token[2:]
        if ":" in code:
            line, part = code.split(":")
            due = S._due(model, which)
            return Decimal(due[part][1]) if scale == "k" else due[part][0]
        if scale == "k":
            k = b["thousands" if which == "cur" else "prior_thousands"]
            return Decimal(k["totals"][code] if code in ("А", "П") else k["lines"].get(code, 0))
        return S.dec(b["current" if which == "cur" else "prior"]["values"].get(code))
    if token.startswith("О:"):
        code = token[2:]
        if which == "pri" and o["prior_values"] is None:
            return NA
        if scale == "k":
            th = o["thousands" if which == "cur" else "prior_thousands"]
            return S.dec(((th or {}).get("values") or {}).get(code))
        return S.dec((o["values" if which == "cur" else "prior_values"] or {}).get(code))
    raise ValueError(f"не е източник: „{token}“")


def _values(model, inputs, ratios, scale):
    out_in, known = [], {}
    for r in inputs:
        tree = parse(r["formula"])
        row = {"code": r["code"], "text": r["text"], "how": describe(tree), "note": r["note"], "tree": tree}
        for which in ("cur", "pri"):
            row[which] = value(tree, lambda t, w=which: _source_value(model, t, w, scale))
            known[(r["code"], which)] = row[which]
        out_in.append(row)
    out_r = []
    for r in ratios:
        tree = parse(r["formula"])
        row = {"code": r["code"], "group": r["group"], "text": r["text"], "formula": r["formula"],
               "fmt": r["format"] or "0.000", "note": r["note"], "tree": tree}
        for which in ("cur", "pri"):
            row[which] = value(tree, lambda t, w=which: known[(t, w)])
        out_r.append(row)
    return {"inputs": out_in, "ratios": out_r, "scale": scale}


def check_definitions(inputs, ratios):
    """Problems in ratios.csv: unknown arguments, bad formulas."""
    problems, codes = [], set()
    for r in inputs:
        codes.add(r["code"])
        try:
            for t in args(parse(r["formula"])):
                if not (t == "days" or t.startswith(("Б:", "О:", "avg(Б:"))):
                    problems.append(f"{r['code']}: „{t}“ не е източник")
        except ValueError as e:
            problems.append(f"{r['code']}: {e}")
    for r in ratios:
        try:
            for t in args(parse(r["formula"])):
                if t not in codes:
                    problems.append(f"{r['code']}: „{t}“ не е изходна величина")
        except ValueError as e:
            problems.append(f"{r['code']}: {e}")
    return problems


# ----------------------------------------------------------------------------- the workbook
def write(model, path, data_folder=None):
    if not model["opr"]["values"]:
        raise R.E.InputError("показателите искат ОПР — дайте и хронологията (или главната книга) за периода")
    inputs, ratios = load(data_folder)
    bad = check_definitions(inputs, ratios)
    if bad:
        raise R.E.InputError("ratios.csv: " + "; ".join(bad))
    calc = _values(model, inputs, ratios, "k")
    bk = S.Book(model, "Показатели")
    wb = bk.wb
    main = wb.add_sheet(SHEET)
    ins = wb.add_sheet(INPUTS)
    src = S.sources(bk)
    refs = _inputs_sheet(bk, ins, calc, src)
    _ratios_sheet(bk, main, calc, refs)
    _checks(bk, calc, src, refs)
    _guide(bk)
    main.landscape = main.fit_width = True
    wb.save(path)
    return path


def _inputs_sheet(bk, ws, calc, src):
    m = bk.model
    ws.set(1, 1, f"Изходни данни за показателите — {m['firm']}, {R.bg_date(m['start'])} – {R.bg_date(m['end'])}",
           bk.bold)
    ws.set(3, 1, "Сумите от отчетите:", bk.bold)
    switch = S.cell(INPUTS, 3, 3)
    ws.set(3, 3, THOUSANDS, bk.input)
    ws.choice(3, 3, 3, [THOUSANDS, EXACT])
    ws.set(3, 4, "в хиляди — както се подават отчетите; до цент — точните суми (изберете от списъка)", bk.note)
    heads = ["Код", "Наименование", "Как се получава", f"Текущ период\n{R.bg_date(m['end'])}",
             f"Предходна година\n{R.bg_date(m['prior_end'])}", "Бележка"]
    for j, h in enumerate(heads, 1):
        ws.set(5, j, h, bk.list_head)
    refs = {}
    row = 6
    for it in calc["inputs"]:
        ws.set(row, 1, it["code"], bk.bold)
        ws.set(row, 2, it["text"])
        ws.set(row, 3, it["how"], bk.grey)
        for col, which in ((4, "cur"), (5, "pri")):
            v = it[which]
            if it["tree"] == ("arg", "days"):
                ws.set(row, col, int(v), bk.input)          # the accountant's to change
            elif v == NA:
                ws.set(row, col, NA, bk.grey)
            else:
                text = _input_formula(it["tree"], which, src, switch)
                ws.set(row, col, X.Formula(text, v), bk.money)
            refs[(it["code"], which)] = S.cell(INPUTS, row, col)
        ws.set(row, 6, it["note"] or None, bk.wrap)
        row += 1
    ws.widths.update({1: 9, 2: 44, 3: 44, 4: 17, 5: 17, 6: 60})
    ws.freeze = "D6"
    return refs


def _input_formula(tree, which, src, switch):
    def ref(t):
        if t == "days":
            raise ValueError("days is a typed cell")
        if t.startswith("avg(Б:"):
            code = t[6:-1]
            item = src["Б"][code]
            return (f'(IF({switch}="{EXACT}",{item["cur"][0]},{item["cur_k"][0]})'
                    f'+IF({switch}="{EXACT}",{item["pri"][0]},{item["pri_k"][0]}))/2')
        book = "Б" if t.startswith("Б:") else "О"
        item = src[book][t[2:]]
        return f'IF({switch}="{EXACT}",{item[which][0]},{item[which + "_k"][0]})'
    return to_excel(tree, ref)


def _ratios_sheet(bk, ws, calc, refs):
    m = bk.model
    last = 6
    S.header(bk, ws, "ИКОНОМИЧЕСКИ ПОКАЗАТЕЛИ", None, last, exact=False)
    ws.set(5, last, f"сумите: „{INPUTS}“", bk.unit)
    heads = ["Показател", "Съкращение", "Формула", f"Текущ период\n{R.bg_date(m['start'])} – {R.bg_date(m['end'])}",
             f"Предходна година\nдо {R.bg_date(m['prior_end'])}", "Изменение"]
    for j, h in enumerate(heads, 1):
        ws.set(7, j, h, bk.head)
    row = 8
    group = None
    styles = {}
    for r in calc["ratios"]:
        if r["group"] != group:
            group = r["group"]
            ws.set(row, 1, f"Показатели за {group.lower()}" if group else "", bk.text_section)
            for col in range(2, last + 1):
                ws.set(row, col, None, bk.text_section)
            row += 1
        if r["fmt"] not in styles:
            styles[r["fmt"]] = bk.wb.style(num_fmt=r["fmt"], valign="center", box=S.GRID)
        ws.set(row, 1, r["text"], bk.text)
        ws.set(row, 2, r["code"], bk.code)
        ws.set(row, 3, to_excel(r["tree"], str, {"+": " + ", "-": " − ", "*": " × ", "/": " / "}), bk.code)
        for col, which in ((4, "cur"), (5, "pri")):
            text = to_excel(r["tree"], lambda t, w=which: refs[(t, w)])
            ws.set(row, col, X.Formula(f'IFERROR({text},"{NA}")', _cached(r[which])), styles[r["fmt"]])
        change = NA if NA in (r["cur"], r["pri"]) else r["cur"] - r["pri"]
        ws.set(row, 6, X.Formula(f'IFERROR(D{row}-E{row},"{NA}")', _cached(change)), styles[r["fmt"]])
        row += 1
    ws.set(row + 1, 1, "Сумите са от „Изходни данни“ — там се избира дали в хиляди или до цент, и се сменя броят "
           "на дните. Формулите могат да се променят направо в клетките.", bk.note)
    S.signature(bk, ws, row + 3, 4)
    ws.widths.update({1: 58, 2: 11, 3: 22, 4: 16, 5: 16, 6: 13})
    ws.freeze = "A8"


def _cached(v):
    return NA if v == NA else v


def _checks(bk, calc, src, refs):
    m = bk.model
    b, o = src["Б"], src["О"]
    formulas = [
        ("Финансовият резултат в баланса = резултата по ОПР (текущ период)",
         S.same(b["П-А-VI"]["cur"][0], o["result"]["cur"][0]),
         abs(b["П-А-VI"]["cur"][1] - o["result"]["cur"][1]) < Decimal(S.EPS),
         "баланс П-А-VI и ОПР резултат, до цент"),
        ("Краткотрайните активи = запаси + вземания + инвестиции + парични средства",
         S.same(b["А-В"]["cur"][0], "+".join(b[c]["cur"][0] for c in ("А-В-I", "А-В-II", "А-В-III", "А-В-IV"))),
         abs(b["А-В"]["cur"][1] - sum(b[c]["cur"][1] for c in ("А-В-I", "А-В-II", "А-В-III", "А-В-IV"))) < Decimal(S.EPS),
         "баланс А-В = А-В-I + А-В-II + А-В-III + А-В-IV — бързата ликвидност разчита на това"),
    ]
    remarks = [{"group": "показатели", "ok": None, "text":
                "Определенията са обичайните; за потвърждение от счетоводителя: пасивите (само задълженията или "
                "целият привлечен капитал), дните на период, по-кратък от година, незабавната ликвидност (ВО-09)."}]
    if m["opr"]["prior_values"] is None:
        remarks.append({"group": "показатели", "ok": None, "text":
                        "предходната година е без ОПР: показателите от ОПР са „—“ — дайте миналогодишния ОПР "
                        f"(dates.{R._iso(m['prior_end'])}.opr във файла на клиента)"})
    remarks.append({"group": "показатели", "ok": None, "text":
                    "средната наличност на запасите иска и баланса година по-рано — за предходната година е „—“"})
    shown = {r["code"]: r for r in calc["ratios"]}
    headline = ["Показатели (от сумите в хиляди): " + "; ".join(
        f"{r['text'].replace('Коефициент на ', 'к. ')} {_num(r['cur'])}" for code, r in shown.items()
        if code in ("КРСК", "КОЛ", "КБЛ", "КАЛ", "КФА"))]
    S.checks_sheet(bk, formulas, remarks, headline)


def _num(v):
    return NA if v == NA else f"{v:.3f}".replace(".", ",")


def _guide(bk):
    m = bk.model
    S.guide(bk, [
        (f"{m['firm']} — икономически показатели за {R.bg_date(m['start'])} – {R.bg_date(m['end'])}", bk.title),
        "Коефициентите на рентабилност, ефективност, ликвидност, финансова автономност и обращаемост на "
        "материалните запаси — от баланса и ОПР на същия отчет.",
        "",
        ("Как се чете", bk.bold),
        f"1. „{SHEET}“ — всеки показател за периода и за предходната година, формулата му и изменението.",
        f"2. „{INPUTS}“ — сумите, от които се смятат: всяка е формула към „{S.BAL}“ и „{S.OPR}“, с описание "
        "откъде е.",
        f"3. „{S.BAL}“ и „{S.OPR}“ — редовете на отчетите, до цент и в хиляди, както ги дава скриптът.",
        "",
        ("Как се променя", bk.bold),
        f"• В „{INPUTS}“ жълтата клетка избира сумите: в хиляди (както се подават отчетите) или до цент.",
        "• Броят на дните (жълт) е 360 за година и 30 за всеки месец на по-кратък период — сменя се.",
        "• Формулата на всеки показател и на всяка изходна сума може да се промени направо в клетката.",
        "• Предходната година иска миналогодишния ОПР във файла на клиента; средната наличност — и баланса "
        "година по-рано, затова там е „—“.",
        "",
        ("Какво е за потвърждение", bk.bold),
        "Определенията са обичайните в практиката, не са по стандарт. Пасивите, дните на по-кратък период и "
        "незабавната ликвидност са за потвърждение от счетоводителя (ВО-09).",
    ])
