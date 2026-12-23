#!/usr/bin/env python3
"""forms — the basic output: the official forms of the баланс and the ОПР, as an Excel workbook.

Sheets:
  Баланс, ОПР            the forms in thousands (the largest remainder: rounding.py), the current period and
                         the year before, side by side as the forms are printed (актив | пасив, разходи | приходи);
  Баланс (EUR), ОПР (EUR) the same to the cent;
  Изчисления             every amount of the forms: the accounts (or correspondences) it is made of, the exact
                         sum, the thousands and the rounding correction, for both columns;
  Контроли               the checks (report.checks), and what is left for the accountant to confirm;
  Данни                  the firm, the period, the files, the figures for the category.
Totals are formulas over the lines, with their values, so the forms stay right when a line is edited: a line
is the sum of its „в т.ч.“ parts where they are all of it, and „до 1 година“ is the line less „над 1 година“.
"""
from __future__ import annotations

import datetime as _dt
import os
import re
import sys
from collections import defaultdict
from decimal import Decimal

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)
import report as R  # noqa: E402
import rounding  # noqa: E402
import xlsx_writer as X  # noqa: E402

ZERO = Decimal(0)
SIDE_TITLE = {"А": "АКТИВ", "П": "ПАСИВ"}
TOTAL_TEXT = {"А": "СУМА НА АКТИВА (А + Б + В + Г)", "П": "СУМА НА ПАСИВА (А + Б + В + Г)"}

# The colours of the forms — the same as the page's (explorer_template.html): the актив and the приходи
# green, the пасив and the разходи red; by the level of a row: a bar (the side and its total), a section, a
# group; the lines grey, the parts white. Each pair is (the current period, the year before): every second
# amount column a shade darker. The grid is thin and black.
TONES = {
    "green": {"bar": ("008000", "007400"), "section": ("CCFFCC", "B9E7B9"), "group": ("D8E4BC", "C4CFAA")},
    "red": {"bar": ("953735", "873130"), "section": ("E6B8B7", "D1A7A6"), "group": ("F2DCDB", "DBC7C7")},
}
PLAIN = {"line": ("EAEAEA", "D4D4D4"), "part": ("FFFFFF", "E7E7E7")}
GRID = "000000"
BALANCE_COLOUR = {"А": "green", "П": "red"}
INCOME_COLOUR = {"Р": "red", "П": "green"}


def children(rows):
    kids = defaultdict(list)
    for code, r in rows.items():
        if r.get("parent"):
            kids[r["parent"]].append(code)
    return kids


def total_label(row):
    text = row["text"]
    m = re.match(r"^([IVX]+|[А-Г])\.", text)
    if not m:
        return f"Общо: {text}"
    return f"Общо за група {m.group(1)}:" if row["kind"] == "group" else f"ОБЩО ЗА РАЗДЕЛ {m.group(1)}:"


def subtree(rows, kids, code):
    out = [code]
    for k in kids[code]:
        out += subtree(rows, kids, k)
    return out


# ----------------------------------------------------------------------------- the баланс, as rows
def balance_rows(model, side):
    """The rows of one side of the баланс as printed: [{kind (head, line, part, due, total, grand), code,
    text, level, cur: (exact, thousands), pri: (exact, thousands), sums: [row indices it adds], or by column
    {"cur", "pri"}, less: (row, row) — the first less the second}]."""
    sheet = model["data"]["sheet"]
    kids = children(sheet)
    b = model["balance"]
    cols = {"cur": (b["current"]["values"], b["thousands"], b["over1"]),
            "pri": (b["prior"]["values"], b["prior_thousands"], b["prior_over1"])}
    rows = []

    def amounts(code, due=None):
        out = {}
        for col, (values, k, over1) in cols.items():
            exact = values.get(code, ZERO)
            if due:
                later = sum((Decimal(over1.get(c, 0)) for c in subtree(sheet, kids, code)), ZERO)
                exact = later if due == "над" else exact - later
                out[col] = (exact, k["due"].get((code, due), 0))
            else:
                out[col] = (exact, k["lines"].get(code, 0))
        return out

    def add(kind, code, text, level, due=None, sums=None):
        rows.append({"kind": kind, "code": code, "text": text, "level": level, "due": due, "sums": sums or [],
                     "line_kind": sheet[code]["kind"], **amounts(code, due)})
        return len(rows) - 1

    dues = {}

    def due_rows(code, level):
        if rounding.is_split(sheet, code):
            within, after = (add("due", code, f"{d} 1 година", level + 1, d) for d in rounding.DUE)
            rows[within]["less"] = (within - 1, after)
            dues.setdefault(sheet[code]["parent"], []).append((within, after))
        elif sheet[code].get("maturity") == "over1" and any(model["balance"][o].get(code) for o in ("over1", "prior_over1")):
            add("due", code, "в т.ч. над 1 година", level + 1, "над")

    def walk(code, level):
        r = sheet[code]
        ks = kids[code]
        if r["kind"] in ("section", "group") and any(sheet[k]["kind"] not in ("part", "incl") for k in ks):
            add("head", code, r["text"], level)
            parts = [walk(k, level + 1) for k in ks]
            t = add("total", code, total_label(r), level, sums=[p for p in parts if p is not None])
            if code == "П-В":
                for j, d in enumerate(rounding.DUE):
                    add("due", code, f"в т.ч. {d} 1 година", level + 1, d, [pair[j] for pair in dues.get(code, [])])
            return t
        kind = "part" if r["kind"] in ("part", "incl") else "line"
        i = add(kind, code, r["text"], level)
        if kind == "line":
            due_rows(code, level)
        parts = []
        for k in ks:
            first = len(rows)
            walk(k, level + 1)
            if sheet[k]["kind"] != "incl":
                parts.append(first)
        rows[i]["sums"] = whole_of_parts(rows, i, parts)
        return i if kind == "line" else None             # a part is shown, not added

    tops = [walk(k, 0) for k in kids[side]]
    add("grand", side, TOTAL_TEXT[side], 0, sums=[t for t in tops if t is not None])
    return rows


def whole_of_parts(rows, i, parts):
    """{"cur" / "pri": the rows of the parts} for the columns where the parts are the whole of the line, to the
    cent and in thousands: there the line is their sum."""
    if not parts:
        return {}
    return {col: parts for col in ("cur", "pri")
            if all(sum((rows[p][col][j] for p in parts), ZERO) == rows[i][col][j] for j in (0, 1))}


# ----------------------------------------------------------------------------- the ОПР, as rows
OPR_BLOCKS = [
    (["Р-1", "Р-2", "Р-3", "Р-4", "Р-5"], "Р-общо-оп", ["П-1", "П-2", "П-3", "П-4"], "П-общо-оп"),
    (["Р-6", "Р-7"], "Р-общо-фин", ["П-5", "П-6", "П-7"], "П-общо-фин"),
    ([], "Р-8", [], "П-8"),
    ([], "Р-общо", [], "П-общо"),
    ([], "Р-9", [], "П-9"),
    (["Р-10", "Р-11"], None, [], None),
    ([], "Р-12", [], "П-10"),
    ([], "Р-всичко", [], "П-всичко"),
]


def income_rows(model, side_codes, total):
    """One side of a block of the ОПР: the articles with their parts, then the block's total or result row."""
    statement = model["data"]["statement"]
    rows = {c: r for c, r in statement.items() if r["form"] == "nature"}
    kids = children(rows)
    o = model["opr"]
    cur, kcur = o["values"] or {}, (o["thousands"] or {}).get("values", {})
    pri, kpri = o["prior_values"] or {}, (o["prior_thousands"] or {}).get("values", {})
    kl, kl0 = (o["thousands"] or {}).get("lines", {}), (o["prior_thousands"] or {}).get("lines", {})
    out = []

    def add(kind, code, level):
        out.append({"kind": kind, "code": code, "text": rows[code]["text"], "level": level,
                    "cur": (cur.get(code, ZERO), kl.get(code, kcur.get(code, 0))),
                    "pri": (pri.get(code, ZERO), kl0.get(code, kpri.get(code, 0)))})

    def walk(code, level):
        i = len(out)
        add("line" if level == 0 else "part", code, level)
        parts = []
        for k in kids[code]:
            if rows[k]["kind"] != "incl":
                parts.append(len(out))
            walk(k, level + 1)
        out[i]["sums"] = whole_of_parts(out, i, parts)

    for c in side_codes:
        walk(c, 0)
    if total:
        add("total" if rows[total]["kind"] == "total" else "result", total, 0)
    return out


# ----------------------------------------------------------------------------- writing
def balance_tone(r):
    """The level a row of the баланс is coloured by: bar, section, group, line or part."""
    if r["kind"] == "grand":
        return "bar"
    if r["kind"] in ("part", "due"):
        return "part"
    return r["line_kind"] if r["line_kind"] in ("section", "group") else "line"


def income_tone(r):
    """The level a row of the ОПР is coloured by: the „Всичко“ rows a bar, the totals of the side and the
    results a section, the operating and financial totals a group."""
    if r["kind"] in ("line", "part"):
        return r["kind"]
    if r["code"].endswith("-всичко"):
        return "bar"
    return "section" if r["kind"] == "result" or r["code"] in ("Р-общо", "П-общо") else "group"


class Styles:
    def __init__(self, wb):
        s = wb.style
        self.title = s(bold=True, size=16, halign="center")
        self.firm = s(bold=True, size=12, halign="center")
        self.sub = s(halign="center")
        self.note = s(italic=True, color="595959")
        self.head = s(bold=True, size=10, fill="D9D9D9", wrap=True, halign="center", valign="center", box=GRID)
        self.k = {}
        self.wb = wb

    def column_head(self, prior=False):
        """A heading of the forms' columns: white, the year before's a shade darker."""
        return self.wb.style(bold=True, size=10, fill=PLAIN["part"][1] if prior else None, wrap=True,
                             halign="center", valign="center", box=GRID)

    def bar(self, colour):
        """A side's title and its total: white on the side's colour."""
        return self.wb.style(bold=True, size=10, color="FFFFFF", fill=TONES[colour]["bar"][0], halign="center",
                             valign="center", box=GRID)

    def cell(self, colour, tone, what, exact=False, prior=False, level=0, due=False):
        """A cell of a form: what is the text, the code or the money; prior: the year before's column."""
        key = (colour, tone, what, exact, prior, level, due)
        if key not in self.k:
            fill = (TONES[colour].get(tone) or PLAIN[tone])[1 if prior else 0]
            bar = tone == "bar"
            ink = "FFFFFF" if bar else "595959" if due or what == "code" else None
            self.k[key] = self.wb.style(
                bold=tone in ("bar", "section", "group") and what != "code", italic=tone == "part" and what == "text",
                color=ink, size=9 if what == "code" else 10, fill=None if fill == "FFFFFF" else fill,
                num_fmt=("#,##0.00" if exact else "#,##0") if what == "money" else None, wrap=what == "text",
                halign="center" if bar and what == "text" else None, valign="center",
                indent=level if what == "text" and not bar else 0, box=GRID)
        return self.k[key]


def _units(model, exact):
    cur = "EUR" if model["currency"] == "EUR" else "лв."
    return cur if exact else f"хил. {cur}"


def _header(ws, st, model, title, exact, last_col):
    ws.set(1, 1, title, st.title)
    ws.merge(1, 1, 1, last_col)
    ws.set(2, 1, f"на {model['firm']}" + (f", ЕИК {model['eik']}" if model["eik"] else ""), st.firm)
    ws.merge(2, 1, 2, last_col)
    when = (f"към {R.bg_date(model['end'])} г." if title.startswith("БАЛАНС") else
            f"за периода {R.bg_date(model['start'])} – {R.bg_date(model['end'])} г.")
    ws.set(3, 1, when, st.sub)
    ws.merge(3, 1, 3, last_col)
    ws.set(4, last_col, f"({_units(model, exact)})", st.note)


def _balance_sheet(wb, st, model, exact):
    ws = wb.add_sheet("Баланс" + (" (EUR)" if exact and model["currency"] == "EUR" else " (лв.)" if exact else ""))
    _header(ws, st, model, "БАЛАНС", exact, 9)
    heads = ["Раздели, групи, статии", "код", "Текущ период", "Предходна година"]
    for col, side in ((1, "А"), (6, "П")):
        bar = st.bar(BALANCE_COLOUR[side])
        for j in range(4):
            ws.set(5, col + j, SIDE_TITLE[side] if j == 0 else None, bar)
        ws.merge(5, col, 5, col + 3)
        for j, h in enumerate(heads):
            ws.set(6, col + j, h, st.column_head(prior=j == 3))
        ws.set(7, col + 2, R.bg_date(model["end"]), st.column_head())
        ws.set(7, col + 3, R.bg_date(model["prior_end"]), st.column_head(prior=True))
        ws.set(7, col, "", st.column_head())
        ws.set(7, col + 1, "", st.column_head())
    left, right = balance_rows(model, "А"), balance_rows(model, "П")
    n = max(len(left), len(right))
    # the grand totals on the same row
    left = left[:-1] + [{"kind": "blank"}] * (n - len(left)) + left[-1:]
    right = right[:-1] + [{"kind": "blank"}] * (n - len(right)) + right[-1:]
    for rows, col, side in ((left, 1, "А"), (right, 6, "П")):
        real = [r for r in rows if r["kind"] != "blank"]
        index = {id(r): i for i, r in enumerate(real)}
        at = {}
        for i, r in enumerate(rows):
            if r["kind"] == "blank":
                continue
            at[index[id(r)]] = 8 + i
        _put_rows(ws, st, real, at, col, exact, BALANCE_COLOUR[side])
    ws.widths.update({1: 58, 2: 11, 3: 14, 4: 14, 5: 2, 6: 58, 7: 11, 8: 14, 9: 14})
    ws.freeze = "A8"
    ws.landscape = ws.fit_width = True
    _sign(ws, st, model, 8 + n + 1)
    return ws


def _put_rows(ws, st, rows, at, col, exact, colour):
    for i, r in enumerate(rows):
        row = at[i]
        tone, due = balance_tone(r), r["kind"] == "due"
        ws.set(row, col, r["text"], st.cell(colour, tone, "text", exact, level=r["level"], due=due))
        ws.set(row, col + 1, "" if due else r["code"], st.cell(colour, tone, "code", exact))
        if r["kind"] == "head":
            for j, c in enumerate((col + 2, col + 3)):
                ws.set(row, c, None, st.cell(colour, tone, "money", exact, prior=j == 1))
            continue
        for j, which in enumerate(("cur", "pri")):
            value = r[which][0] if exact else r[which][1]
            c = col + 2 + j
            style = st.cell(colour, tone, "money", exact, prior=j == 1, due=due)
            formula = _over_rows(r, which, lambda i, c=c: X.ref(at[i], c))
            ws.set(row, c, X.Formula(formula, value) if formula else value, style)


def _over_rows(r, which, ref):
    """The formula of a row over other rows of its block (sums, less), or None; ref: row index → the cell."""
    if r.get("less"):
        return "-".join(ref(i) for i in r["less"])
    sums = r.get("sums") or []
    sums = sums.get(which) if isinstance(sums, dict) else sums
    return f"SUM({','.join(ref(i) for i in sums)})" if sums else None


def _sign(ws, st, model, row):
    ws.set(row, 1, f"Дата на съставяне: {R.bg_date(_dt.date.today())} г.", st.note)
    ws.set(row + 1, 1, "Съставител: " + (model.get("compiler") or "____________________"), st.note)
    ws.set(row + 1, 6, "Ръководител: " + (model.get("manager") or "____________________"), st.note)


def _income_sheet(wb, st, model, exact):
    ws = wb.add_sheet("ОПР" + (" (EUR)" if exact and model["currency"] == "EUR" else " (лв.)" if exact else ""))
    _header(ws, st, model, "ОТЧЕТ ЗА ПРИХОДИТЕ И РАЗХОДИТЕ", exact, 9)
    heads = ["Наименование на разходите", "код", "Текущ период", "Предходна година"]
    heads_p = ["Наименование на приходите", "код", "Текущ период", "Предходна година"]
    for col, title, hs, colour in ((1, "РАЗХОДИ", heads, "red"), (6, "ПРИХОДИ", heads_p, "green")):
        bar = st.bar(colour)
        for j in range(4):
            ws.set(5, col + j, title if j == 0 else None, bar)
        ws.merge(5, col, 5, col + 3)
        for j, h in enumerate(hs):
            ws.set(6, col + j, h, st.column_head(prior=j == 3))
    row = 7
    if model["opr"]["values"] is None:
        ws.set(row, 1, "Няма хронология: ОПР не е съставен.", st.note)
        return ws
    statement = model["data"]["statement"]
    placed = {}
    for left_codes, ltotal, right_codes, rtotal in OPR_BLOCKS:
        left = income_rows(model, left_codes, None)
        right = income_rows(model, right_codes, None)
        n = max(len(left), len(right))
        for rows, col in ((left, 1), (right, 6)):
            for i, r in enumerate(rows):
                _income_cell(ws, st, row + i, col, r, exact, placed, first=row)
        row += n
        for code, col in ((ltotal, 1), (rtotal, 6)):
            if code:
                r = income_rows(model, [], code)[0]
                _income_cell(ws, st, row, col, r, exact, placed, statement)
        if ltotal or rtotal:
            row += 1
    ws.widths.update({1: 58, 2: 11, 3: 14, 4: 14, 5: 2, 6: 58, 7: 11, 8: 14, 9: 14})
    ws.freeze = "A7"
    ws.landscape = ws.fit_width = True
    _sign(ws, st, model, row + 1)
    return ws


def _income_cell(ws, st, row, col, r, exact, placed, statement=None, first=0):
    colour, tone = INCOME_COLOUR[r["code"][0]], income_tone(r)
    ws.set(row, col, r["text"], st.cell(colour, tone, "text", exact, level=r["level"]))
    ws.set(row, col + 1, r["code"], st.cell(colour, tone, "code", exact))
    for j, which in enumerate(("cur", "pri")):
        c = col + 2 + j
        value = r[which][0] if exact else r[which][1]
        formula = _over_rows(r, which, lambda i, c=c: X.ref(first + i, c))
        if statement is not None:
            formula = _income_formula(r["code"], statement, placed, c)
        ws.set(row, c, X.Formula(formula, value) if formula else value,
               st.cell(colour, tone, "money", exact, prior=j == 1))
        placed[(r["code"], j)] = X.ref(row, c)
    placed[(r["code"], "col")] = col


def _income_formula(code, statement, placed, c):
    """The formula of a total or a result row of the ОПР, over the cells already written."""
    j = 0 if c in (3, 8) else 1

    def cell(x):
        return placed.get((x, j))
    row = statement[code]
    if row["kind"] == "total":
        terms = [(s, cell(x)) for s, x in _formula_codes(row["formula"])]
        if any(ref is None for _s, ref in terms):
            return None
        return "".join(("+" if s > 0 else "-") + ref for s, ref in terms).lstrip("+")
    p = "+".join(cell(x) for x in ("П-1", "П-2", "П-3", "П-4", "П-5", "П-6", "П-7") if cell(x))
    r = "+".join(cell(x) for x in ("Р-1", "Р-2", "Р-3", "Р-4", "Р-5", "Р-6", "Р-7") if cell(x))
    if not p or not r:
        return None
    delta = f"(({p})-({r}))"
    taxes = "-".join(x for x in (cell("Р-10"), cell("Р-11")) if x)
    after = f"({delta}-{taxes})" if taxes else delta
    return {"Р-8": f"MAX({delta},0)", "Р-9": f"MAX({delta},0)", "П-8": f"MAX(-{delta},0)",
            "П-9": f"MAX(-{delta},0)", "Р-12": f"MAX({after},0)", "П-10": f"MAX(-{after},0)"}.get(code)


def _formula_codes(formula):
    import statements as ST
    return ST.formula_codes(formula)


# ----------------------------------------------------------------------------- Изчисления
def _money(x):
    return R._fmt(x)


def _balance_sources(model, which, code, due):
    """The accounts of a line, as text: „4111 465 385,27; 4112 858 322,14“."""
    trace = model["balance"][which]["trace"].get(code, [])
    by = defaultdict(lambda: ZERO)
    names = defaultdict(int)
    for t in trace:
        key = t["account"] if t["rule"] != "разпределение" else f"{t['account']} (разпределение)"
        by[key] += t["amount"]
        if t.get("analytic"):
            names[key] += 1
    over1 = Decimal(model["balance"]["over1" if which == "current" else "prior_over1"].get(code, 0))
    text = "; ".join(f"{k}{f' ({n} аналитичности)' if (n := names.get(k)) else ''} {_money(v)}"
                     for k, v in by.items() if v)
    if due == "над":
        return f"по погасителните планове: {_money(over1)}" if over1 else ""
    if due == "до" and over1:
        return f"{text} − над 1 година {_money(over1)}"
    return text


def _income_sources(trace, limit=8):
    by = defaultdict(lambda: ZERO)
    for t in trace:
        key = (f"Дт {t['account']} / Кт {t['counter']}" if t["side"] == "Дт" else f"Кт {t['account']} / Дт {t['counter']}")
        by[key] += t["amount"]
    items = sorted(by.items(), key=lambda kv: -abs(kv[1]))
    text = "; ".join(f"{k}: {_money(v)}" for k, v in items[:limit] if v)
    return text + (f"; … още {len(items) - limit}" if len(items) > limit else "")


def _calc_sheet(wb, st, model):
    ws = wb.add_sheet("Изчисления")
    money, k = wb.style(num_fmt="#,##0.00", valign="top"), wb.style(num_fmt="#,##0", valign="top")
    wrap = wb.style(wrap=True, valign="top")
    corr = wb.style(num_fmt="+0;-0;\"\"", bold=True, color="C00000", valign="top")
    bold = wb.style(bold=True)
    ws.set(1, 1, f"{model['firm']} — изчисления на отчетите към {R.bg_date(model['end'])} г. ({model['currency']})",
           wb.style(bold=True, size=13))
    ws.set(2, 1, "Хилядите: всяка сума се закръглява надолу, а хилядите до сбора (закръглен от точната сума) "
                 "отиват по една в сумите с най-голям остатък. „Корекция“ е разликата от обикновеното закръгляне (ВО-01).",
           wb.style(italic=True, color="595959"))
    sheet = model["data"]["sheet"]
    b = model["balance"]
    head = ["БАЛАНС", "Ред", f"Сметки към {R.bg_date(model['end'])}", "Точна сума", "хил.", "Корекция",
            f"Сметки към {R.bg_date(model['prior_end'])}", "Точна сума", "хил.", "Корекция"]
    ws.append([])
    r0 = ws.append(head, style=st.head)
    atoms = {}
    for which, kk in (("current", b["thousands"]), ("prior", b["prior_thousands"])):
        for a in kk["atoms"]:
            atoms.setdefault(a["key"], {})[which] = a
    order = list(sheet)
    keys = sorted(atoms, key=lambda key: (order.index(key if isinstance(key, str) else key[0]),
                                          0 if isinstance(key, str) else rounding.DUE.index(key[1]) + 1))
    for key in keys:
        code = key if isinstance(key, str) else key[0]
        due = None if isinstance(key, str) else key[1]
        label = sheet[code]["text"] + (f" — {due} 1 година" if due else "")
        has_parts = any(sheet[c]["parent"] == code and sheet[c]["kind"] != "incl" for c in sheet)
        if has_parts and not due:
            label += " — без „в т.ч.“"
        row = [label, code]
        for which in ("current", "prior"):
            a = atoms[key].get(which)
            if a is None:
                row += ["", "", "", ""]
            else:
                row += [_balance_sources(model, which, code, due), a["exact"], a["value"], a["correction"] or None]
        ws.append(row, styles=[wrap, None, wrap, money, k, corr, wrap, money, k, corr])
    for side in ("А", "П"):
        ws.append([TOTAL_TEXT[side], side, "", b["current"]["values"].get(side, ZERO), b["thousands"]["totals"][side],
                   None, "", b["prior"]["values"].get(side, ZERO), b["prior_thousands"]["totals"][side]],
                  styles=[bold, None, None, money, k, None, None, money, k])
    o = model["opr"]
    if o["values"] is not None:
        ws.append([])
        ws.append(["ОПР", "Ред", f"Кореспонденции {R.bg_date(model['start'])} – {R.bg_date(model['end'])}",
                   "Точна сума", "хил.", "Корекция", "Предходна година", "Точна сума", "хил.", "Корекция"],
                  style=st.head)
        statement = model["data"]["statement"]
        cur = {a["key"]: a for a in o["thousands"]["atoms"]}
        pri = {a["key"]: a for a in (o["prior_thousands"] or {"atoms": []})["atoms"]}
        trace = o["current"]["trace"]
        for code, r in statement.items():
            if code not in cur and code not in pri:
                continue
            has_parts = any(x["parent"] == code and x["kind"] not in rounding.NATURE_SKIP for x in statement.values())
            label = r["text"] + (" — без „в т.ч.“" if has_parts else "")
            row = [label, code]
            a = cur.get(code)
            row += [_income_sources(trace.get(code, [])), a["exact"], a["value"], a["correction"] or None] if a else ["", "", "", ""]
            a = pri.get(code)
            row += [o["prior_note"] or "", a["exact"], a["value"], a["correction"] or None] if a else ["", "", "", ""]
            ws.append(row, styles=[wrap, None, wrap, money, k, corr, wrap, money, k, corr])
        for incl in (c for c, r in statement.items() if r["form"] == "nature" and r["kind"] == "incl"):
            if o["values"].get(incl) or (o["prior_values"] or {}).get(incl):
                ws.append([statement[incl]["text"] + " (в т.ч. — закръглява се отделно)", incl,
                           _income_sources(trace.get(incl, [])), o["values"].get(incl, ZERO),
                           o["thousands"]["lines"].get(incl, 0), None, "",
                           (o["prior_values"] or {}).get(incl, ""),
                           (o["prior_thousands"] or {"lines": {}})["lines"].get(incl, "")],
                          styles=[wrap, None, wrap, money, k, None, wrap, money, k])
        v = o["values"]
        pv = o["prior_values"] or {}
        ws.append(["Печалба (загуба) за периода", "резултат", "", v["result"], o["thousands"]["values"]["result"], None,
                   "", pv.get("result", ""), (o["prior_thousands"] or {"values": {}})["values"].get("result", "")],
                  styles=[bold, None, None, money, k, None, None, money, k])
    ws.widths.update({1: 46, 2: 11, 3: 60, 4: 15, 5: 9, 6: 9, 7: 50, 8: 15, 9: 9, 10: 9})
    ws.freeze = X.ref(r0 + 1, 3)
    return ws


# ----------------------------------------------------------------------------- Контроли, Данни
def checks_sheet(wb, st, model, name="Контроли"):
    ws = wb.add_sheet(name)
    ok, bad, info = (wb.style(fill="C6EFCE", halign="center", valign="top", bold=True),
                     wb.style(fill="FFC7CE", halign="center", valign="top", bold=True),
                     wb.style(fill="FFEB9C", halign="center", valign="top", bold=True))
    wrap = wb.style(wrap=True, valign="top")
    ws.append(["Група", "Резултат", "Описание"], style=st.head)
    for c in model["checks"]:
        mark, style = {True: ("✓", ok), False: ("✗", bad), None: ("?", info)}[c["ok"]]
        ws.append([c["group"], mark, c["text"]], styles=[wrap, style, wrap])
    ws.widths.update({1: 18, 2: 10, 3: 120})
    ws.freeze = "A2"
    ws.filter = (1, 1, 3)
    ws.landscape = ws.fit_width = True
    return ws


def data_sheet(wb, st, model):
    ws = wb.add_sheet("Данни")
    bold, wrap = wb.style(bold=True), wb.style(wrap=True, valign="top")
    k = model["balance"]["thousands"]
    v = model["opr"]["values"] or {}
    kv = (model["opr"]["thousands"] or {"values": {}})["values"]
    rows = [
        ("Предприятие", model["firm"]), ("ЕИК", model["eik"] or "— (в reporting.json на клиента)"),
        ("Период", f"{R.bg_date(model['start'])} – {R.bg_date(model['end'])}"),
        ("Сравнителни данни", f"баланс към {R.bg_date(model['prior_end'])}; ОПР — "
         + (model["opr"]["prior_note"] or "от файла на клиента" if model["opr"]["prior_values"] else "няма")),
        ("Валута", f"{model['currency']}; формите — в хиляди, „(EUR)“ — до цент"),
        ("Оборотна ведомост", model["files"]["ведомост"]), ("Хронология", model["files"]["хронология"] or "—"),
        ("Главна книга", model["files"]["главна книга"] or "—"), ("ОПР от", model["opr"]["source"] or "—"),
        ("Правила на клиента", model["client_file"] or "само типичните"),
        ("Съставено", R.bg_date(_dt.date.today())),
        ("", ""),
        ("За категорията (ЗСч чл. 19)", "сумата на актива и нетните приходи са от отчетите; средната численост "
         "на персонала я няма в книгите. Категорията се потвърждава от счетоводителя."),
        ("Сума на актива", f"{_money(model['balance']['current']['values'].get('А', 0))} ({k['totals']['А']} хил.)"),
        ("Нетни приходи от продажби", f"{_money(v.get('П-1', 0))} ({kv.get('П-1', 0)} хил.)" if v else "—"),
    ]
    for a, b_ in rows:
        ws.append([a, b_], styles=[bold, wrap])
    ws.widths.update({1: 32, 2: 100})
    return ws


def write(model, path):
    wb = X.Workbook()
    st = Styles(wb)
    _balance_sheet(wb, st, model, exact=False)
    _income_sheet(wb, st, model, exact=False)
    _balance_sheet(wb, st, model, exact=True)
    _income_sheet(wb, st, model, exact=True)
    _calc_sheet(wb, st, model)
    checks_sheet(wb, st, model)
    data_sheet(wb, st, model)
    return wb.save(path)
