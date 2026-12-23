#!/usr/bin/env python3
"""sheets — what the workbooks of the separate reports share (ОПП, ОСК, справка за ДА, показатели).

Each of those reports is a workbook of its own, built from the same model as the forms (report.build), and
each is made to be worked in, not only read:
  - the form to the cent adds the books up with formulas (SUMIFS over the sheet of movements, references to
    the баланс and the ОПР); the form in thousands rounds those cells with ROUND(…/1000; 0), and where the
    largest remainder (ВО-01) moved a cell by a thousand, the correction stands in the formula (+1 / −1);
  - „Баланс“ and „ОПР“: the lines as the forms have them, to the cent and in thousands — the figures the
    report takes from the forms are formulas over these;
  - the movements carry a yellow drop-down: change one and the forms follow; orange marks a choice that
    differs from the plugin's;
  - „Контроли“: the checks as formulas (✓ / ✗), then the remarks of the build;
  - „Указания“: how to read and change the workbook.
Every formula is written with its value, so the file shows the figures before Excel calculates.
"""
from __future__ import annotations

import datetime as _dt
import os
import sys
from decimal import Decimal

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)
import report as R  # noqa: E402
import rounding  # noqa: E402
import xlsx_writer as X  # noqa: E402

ZERO = Decimal(0)
THOUSAND = Decimal(1000)
GRID = "000000"
BAL, OPR, CHECKS, GUIDE, LISTS = "Баланс", "ОПР", "Контроли", "Указания", "Списъци"
OK, BAD, INFO = "✓", "✗", "?"
EPS = "0.005"                   # cents: a formula check passes within half a cent


def q(sheet):
    return "'" + sheet.replace("'", "''") + "'"


def cell(sheet, row, col, absolute=True):
    c = X.col_letter(col)
    return f"{q(sheet)}!${c}${row}" if absolute else f"{q(sheet)}!{c}{row}"


def col_range(sheet, col, first, last):
    c = X.col_letter(col)
    return f"{q(sheet)}!${c}${first}:${c}${max(first, last)}"


def dec(x):
    return Decimal(x or 0)


def k_cell(eur_ref, exact, k):
    """A cell in thousands: ROUND of the cent cell, with the largest remainder's correction in the formula."""
    corr = int(k) - rounding.thousands(exact)
    tail = f"+{corr}" if corr > 0 else (str(corr) if corr < 0 else "")
    return X.Formula(f"ROUND({eur_ref}/1000,0){tail}", int(k))


def fmt(x):
    return R._fmt(x)


class Book:
    """The workbook and its styles; report: the report's name, under which its checks are kept on the model
    (model["reports"]) for report.py's summary and the client's history."""

    def __init__(self, model, report=""):
        self.model = model
        self.report = report
        self.wb = X.Workbook()
        s = self.wb.style
        self.title = s(bold=True, size=14, halign="center")
        self.firm = s(bold=True, size=11, halign="center")
        self.sub = s(halign="center")
        self.note = s(italic=True, color="595959")
        self.unit = s(italic=True, color="595959", halign="right")
        self.head = s(bold=True, size=10, fill="D9D9D9", wrap=True, halign="center", valign="center", box=GRID)
        self.num = s(size=8, color="595959", halign="center", valign="center", box=GRID)
        self.text = s(wrap=True, valign="center", box=GRID)
        self.text_part = s(wrap=True, valign="center", indent=2, italic=True, box=GRID)
        self.text_section = s(bold=True, wrap=True, valign="center", fill="EAEAEA", box=GRID)
        self.text_total = s(bold=True, wrap=True, valign="center", fill="D9D9D9", box=GRID)
        self.code = s(size=9, color="595959", halign="center", valign="center", box=GRID)
        self.code_section = s(size=9, color="595959", halign="center", valign="center", fill="EAEAEA", box=GRID)
        self.code_total = s(size=9, color="595959", halign="center", valign="center", fill="D9D9D9", box=GRID)
        self.eur = s(num_fmt="#,##0.00", valign="center", box=GRID)
        self.eur_section = s(num_fmt="#,##0.00", bold=True, valign="center", fill="EAEAEA", box=GRID)
        self.eur_total = s(num_fmt="#,##0.00", bold=True, valign="center", fill="D9D9D9", box=GRID)
        self.k = s(num_fmt="#,##0", valign="center", box=GRID)
        self.k_section = s(num_fmt="#,##0", bold=True, valign="center", fill="EAEAEA", box=GRID)
        self.k_total = s(num_fmt="#,##0", bold=True, valign="center", fill="D9D9D9", box=GRID)
        self.empty = s(fill="F2F2F2", box=GRID)
        self.input = s(fill="FFF2CC", box=True)
        self.input_eur = s(num_fmt="#,##0.00", fill="FFF2CC", box=True)
        self.input_k = s(num_fmt="#,##0", fill="FFF2CC", box=True)
        self.plain = s()
        self.money = s(num_fmt="#,##0.00")
        self.money_k = s(num_fmt="#,##0")
        self.bold = s(bold=True)
        self.wrap = s(wrap=True, valign="top")
        self.grey = s(color="7F7F7F")
        self.date = s(num_fmt="dd.mm.yyyy")
        self.list_head = s(bold=True, fill="D9E1F2", wrap=True, valign="center", halign="center", box=True)
        self.mark = s(bold=True, halign="center", valign="top")
        self.bad = self.wb.highlight_style(fill="FFC7CE", color="9C0006", bold=True)
        self.good = self.wb.highlight_style(fill="C6EFCE", color="006100")
        self.warn = self.wb.highlight_style(fill="FFEB9C", color="9C5700")
        self.changed = self.wb.highlight_style(fill="F4B183", bold=True)

    def styles(self, kind, exact):
        """(text, code, money) styles of a form's row by its kind: section, total, part or a line."""
        if kind == "section":
            return self.text_section, self.code_section, self.eur_section if exact else self.k_section
        if kind == "total":
            return self.text_total, self.code_total, self.eur_total if exact else self.k_total
        return (self.text_part if kind == "part" else self.text), self.code, self.eur if exact else self.k


def units(model, exact):
    cur = "EUR" if model["currency"] == "EUR" else "лв."
    return cur if exact else f"хил. {cur}"


def header(bk, ws, title, subtitle, last_col, exact, when=None):
    """The title rows of a form: the title, the firm, the period (or the date), the units — rows 1-4."""
    m = bk.model
    ws.set(1, 1, title, bk.title)
    ws.merge(1, 1, 1, last_col)
    if subtitle:
        ws.set(2, 1, subtitle, bk.firm)
        ws.merge(2, 1, 2, last_col)
    ws.set(3, 1, f"на {m['firm']}" + (f", ЕИК {m['eik']}" if m["eik"] else ""), bk.firm)
    ws.merge(3, 1, 3, last_col)
    ws.set(4, 1, when or f"за периода {R.bg_date(m['start'])} – {R.bg_date(m['end'])} г.", bk.sub)
    ws.merge(4, 1, 4, last_col)
    ws.set(5, last_col, f"({units(m, exact)})", bk.unit)


def signature(bk, ws, row, right_col):
    m = bk.model
    ws.set(row, 1, f"Дата на съставяне: {R.bg_date(_dt.date.today())} г.", bk.note)
    ws.set(row + 1, 1, "Съставител: " + (m.get("compiler") or "____________________"), bk.note)
    ws.set(row + 1, right_col, "Ръководител: " + (m.get("manager") or "____________________"), bk.note)


# ----------------------------------------------------------------------------- the баланс and the ОПР
def _due(model, which):
    """The liabilities (section П-В) due within and after one year: exact and in thousands."""
    b = model["balance"]
    values = b["current" if which == "cur" else "prior"]["values"]
    over1 = b["over1" if which == "cur" else "prior_over1"] or {}
    k = b["thousands" if which == "cur" else "prior_thousands"]
    later = sum((dec(v) for v in over1.values()), ZERO)
    whole = dec(values.get("П-В"))
    due = k.get("due") or {}
    return {"до": (whole - later, int(due.get(("П-В", "до"), 0))),
            "над": (later, int(due.get(("П-В", "над"), 0)))}


def sources(bk, opr=True):
    """The sheets „Баланс“ and „ОПР“: every line with its figures — to the cent and in thousands, now and at
    the end of the year before. → {"Б": {code: {"cur", "pri", "cur_k", "pri_k"}}, "О": {…}}: each a pair
    (an absolute reference, the value); the ОПР's year before is None where the client's file has none."""
    m = bk.model
    out = {"Б": {}, "О": {}}
    ws = bk.wb.add_sheet(BAL)
    sheet = m["data"]["sheet"]
    b = m["balance"]
    ws.set(1, 1, f"Баланс на {m['firm']} — редовете, както са в отчетите", bk.bold)
    ws.set(2, 1, "Сумите на този лист са на скрипта (от книгите и файла на клиента); отчетът в тази книга взема "
           "от тях с формули. Сменете сума тук, за да видите какво следва от нея.", bk.note)
    heads = ["Код", "Ред", f"Текущ период\n{R.bg_date(m['end'])}", f"Предходен период\n{R.bg_date(m['prior_end'])}",
             "Текущ период (хил.)", "Предходен период (хил.)"]
    for j, h in enumerate(heads, 1):
        ws.set(4, j, h, bk.list_head)
    row = 5
    k, k0 = b["thousands"], b["prior_thousands"]
    for code, r in sheet.items():
        cur, pri = dec(b["current"]["values"].get(code)), dec(b["prior"]["values"].get(code))
        ck = k["totals"][code] if r["kind"] == "side" else k["lines"].get(code, 0)
        pk = k0["totals"][code] if r["kind"] == "side" else k0["lines"].get(code, 0)
        bold = r["kind"] in ("side", "section", "group")
        ws.set(row, 1, code, bk.bold if bold else bk.grey)
        ws.set(row, 2, r["text"], bk.bold if bold else bk.plain)
        for col, v in ((3, cur), (4, pri)):
            ws.set(row, col, v, bk.money)
        for col, v in ((5, ck), (6, pk)):
            ws.set(row, col, int(v), bk.money_k)
        out["Б"][code] = {"cur": (cell(BAL, row, 3), cur), "pri": (cell(BAL, row, 4), pri),
                          "cur_k": (cell(BAL, row, 5), int(ck)), "pri_k": (cell(BAL, row, 6), int(pk))}
        row += 1
    dues = {w: _due(m, w) for w in ("cur", "pri")}
    for part, text in (("до", "в т.ч. до 1 година"), ("над", "в т.ч. над 1 година")):
        code = f"П-В:{part}"
        ws.set(row, 1, code, bk.grey)
        ws.set(row, 2, f"Задължения (раздел В), {text}", bk.plain)
        ws.set(row, 3, dues["cur"][part][0], bk.money)
        ws.set(row, 4, dues["pri"][part][0], bk.money)
        ws.set(row, 5, dues["cur"][part][1], bk.money_k)
        ws.set(row, 6, dues["pri"][part][1], bk.money_k)
        out["Б"][code] = {"cur": (cell(BAL, row, 3), dues["cur"][part][0]),
                          "pri": (cell(BAL, row, 4), dues["pri"][part][0]),
                          "cur_k": (cell(BAL, row, 5), dues["cur"][part][1]),
                          "pri_k": (cell(BAL, row, 6), dues["pri"][part][1])}
        row += 1
    ws.widths.update({1: 12, 2: 80, 3: 17, 4: 17, 5: 14, 6: 14})
    ws.freeze = "C5"
    if opr:
        out["О"] = _income_source(bk)
    return out


def _income_source(bk):
    m = bk.model
    o = m["opr"]
    ws = bk.wb.add_sheet(OPR)
    statement = m["data"]["statement"]
    ws.set(1, 1, f"ОПР на {m['firm']} — редовете, както са в отчетите", bk.bold)
    ws.set(2, 1, "Предходният период е от файла на клиента (миналогодишният ОПР); празен е, когато го няма там.",
           bk.note)
    heads = ["Код", "Ред", "Текущ период", "Предходен период", "Текущ период (хил.)", "Предходен период (хил.)"]
    for j, h in enumerate(heads, 1):
        ws.set(4, j, h, bk.list_head)
    v, v0 = o["values"] or {}, o["prior_values"]
    kv = (o["thousands"] or {}).get("values") or {}
    kv0 = (o["prior_thousands"] or {}).get("values") if o["prior_thousands"] else None
    out = {}
    row = 5
    codes = [(c, r["text"], r["kind"]) for c, r in statement.items() if r["form"] == "nature"]
    codes.append(("result", "Финансов резултат: печалба (+), загуба (−)", "total"))
    for code, text, kind in codes:
        bold = kind in ("section", "total", "result")
        cur, ck = dec(v.get(code)), int(dec(kv.get(code)))
        ws.set(row, 1, code, bk.bold if bold else bk.grey)
        ws.set(row, 2, text, bk.bold if bold else bk.plain)
        ws.set(row, 3, cur, bk.money)
        ws.set(row, 5, ck, bk.money_k)
        item = {"cur": (cell(OPR, row, 3), cur), "cur_k": (cell(OPR, row, 5), ck), "pri": None, "pri_k": None}
        if v0 is not None:
            pri, pk = dec(v0.get(code)), int(dec((kv0 or {}).get(code)))
            ws.set(row, 4, pri, bk.money)
            ws.set(row, 6, pk, bk.money_k)
            item["pri"], item["pri_k"] = (cell(OPR, row, 4), pri), (cell(OPR, row, 6), pk)
        out[code] = item
        row += 1
    ws.widths.update({1: 12, 2: 80, 3: 17, 4: 17, 5: 14, 6: 14})
    ws.freeze = "C5"
    return out


# ----------------------------------------------------------------------------- lists, checks, the guide
def lists(bk, columns):
    """The drop-downs' lists, side by side: columns = [(name, heading, [(code, text)])]; each becomes a
    defined name over its codes."""
    ws = bk.wb.add_sheet(LISTS)
    col = 1
    for name, heading, items in columns:
        ws.set(1, col, heading, bk.list_head)
        ws.set(1, col + 1, "Наименование", bk.list_head)
        for i, (code, text) in enumerate(items, 2):
            ws.set(i, col, code)
            ws.set(i, col + 1, text)
        bk.wb.define(name, col_range(LISTS, col, 2, 1 + len(items)))
        ws.widths.update({col: 12, col + 1: 70, col + 2: 3})
        col += 3
    ws.freeze = "A2"
    return ws


def checks_sheet(bk, formulas, remarks, headline=()):
    """„Контроли“: formulas = [(what, formula giving ✓ or ✗, its value, how it is computed)], then the
    remarks of the build: [{group, ok (True / False / None), text}]. headline: the lines report.py prints
    for the report. Both are kept on the model under the report's name."""
    if bk.report:
        bk.model.setdefault("reports", {})[bk.report] = {
            "headline": list(headline),
            "checks": [{"group": bk.report, "ok": bool(ok), "text": what} for what, _, ok, _ in formulas] + list(remarks)}
    ws = bk.wb.add_sheet(CHECKS)
    ws.append(["Проверка", "Резултат", "Как се проверява"], style=bk.list_head)
    first = ws.next_row
    for what, formula, ok, how in formulas:
        r = ws.append([what, None, how], styles=[bk.wrap, None, bk.wrap])
        ws.set(r, 2, X.Formula(formula, OK if ok else BAD), bk.mark)
    last = ws.next_row - 1
    if remarks:
        ws.skip()
        ws.append(["Бележки при съставянето", "", ""], style=bk.list_head)
        for c in remarks:
            mark = {True: OK, False: BAD, None: INFO}[c["ok"]]
            ws.append([c["group"], mark, c["text"]], styles=[bk.wrap, bk.mark, bk.wrap])
    end = ws.next_row - 1
    ws.highlight(f"B{first}:B{max(first, end)}", f'B{first}="{BAD}"', bk.bad)
    ws.highlight(f"B{first}:B{max(first, end)}", f'B{first}="{OK}"', bk.good)
    ws.highlight(f"B{first}:B{max(first, end)}", f'B{first}="{INFO}"', bk.warn)
    ws.widths.update({1: 55, 2: 10, 3: 95})
    ws.freeze = "A2"
    ws.landscape = ws.fit_width = True
    return ws, (first, last)


def same(a, b):
    """The formula of a check that two cells agree to half a cent."""
    return f'IF(ABS(({a})-({b}))<{EPS},"{OK}","{BAD}")'


def guide(bk, lines):
    """„Указания“: lines = [text or (text, style)]."""
    ws = bk.wb.add_sheet(GUIDE)
    for line in lines:
        text, style = (line, None) if not isinstance(line, tuple) else line
        ws.append([text], style=style if style is not None else bk.wrap)
    ws.widths[1] = 130
    return ws


def files_line(model):
    f = model["files"]
    parts = [f"ведомост: {f['ведомост']}"]
    if f["хронология"]:
        parts.append(f"хронология: {f['хронология']}")
    if f["главна книга"]:
        parts.append(f"главна книга: {f['главна книга']}")
    return "; ".join(parts)
