#!/usr/bin/env python3
"""returned — a report the accountant went through and gave back: compared with the books, and recorded (checked.py).

    report.py ОВ.XLS Хронология.XLS --clients scheti-clients --eik 123456786 --checked "Отчети … .xlsx"
              [--checked "Собствен капитал … .xlsx"] [--by ИМЕ] [--notes-ok] [--save]

Every figure of the returned workbook is compared with the same report built from the exports now:
  - the same: the report is recorded as checked, and what starts from it may be built;
  - only the rounding is the accountant's — the cents are the books', every thousand is its amount rounded up or down
    (or one line of the side takes the whole correction), and the form adds up: recorded with the accountant's
    thousands, and the reports built later show them;
  - another amount: listed, with the accounts that may explain it, and nothing is recorded. An amount typed over the
    books' is never taken: the answer is a rule of the client, or an entry in the books and a new export;
  - a figure no export holds is an answer, which --save writes into the client's file: last year's ОПР or ОПП typed
    in its column, a liability's part due after one year, a line chosen for a movement in „Движения“;
  - the books or the rules changed after the workbook was made: its sheet „Изчисления“ holds the amounts it was made
    with, so the accountant's changes are told from the books', and a typed amount the books have by now is settled.
Texts and comments left in the workbook are shown, and nothing is recorded until --notes-ok says they ask for no
change. A ✗ of „Контроли“ stops the recording; one of the year before alone does not.
Exit 0 when every workbook was recorded, 1 when one was not.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import importlib
import os
import posixpath
import re
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP
from difflib import SequenceMatcher

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)
import checked as CH  # noqa: E402
import report as R  # noqa: E402
import report_log as LOG  # noqa: E402
import rounding  # noqa: E402
import scheti_engine as E  # noqa: E402
import statements as ST  # noqa: E402
import tables  # noqa: E402
import xlsx_writer as X  # noqa: E402

ZERO = Decimal(0)
THOUSAND = Decimal(1000)
CENT = Decimal("0.01")
BALANCE, INCOME, CALC = "Баланс", "ОПР", "Изчисления"
# the forms of a workbook: (sheet, the row of its headings, [(the text's column, the code's, the amounts')]); in a
# separate report the amounts are the numbered columns
_PAIR = ((1, 2, (3, 4)), (6, 7, (8, 9)))
SHEETS = {CH.FORMS: ((BALANCE, 6, _PAIR), (INCOME, 6, _PAIR)), "equity": (("ОСК", 9, ((1, 2, None),)),),
          "cashflow": (("ОПП", 9, ((1, 2, None),)),), "fixed-assets": (("ДА", 8, ((1, 2, None),)),),
          "god": tuple((name, 7, ((1, 2, None),)) for name in ("4 Баланс", "5 ОПР", "6 Собствен капитал", "7 Парични потоци",
                                                               "8 ДА"))}            # read by god.py
PARTS = {(BALANCE, 0): "balance", (BALANCE, 1): "balance_prior", (INCOME, 0): "opr", (INCOME, 1): "opr_prior"}
SHOWN = 30                                  # how many of a list are printed; the rest are counted
TICKS = {"✓", "✔", "√", "☑", "v", "ok", "ок", "да", "+", "x", "х", "-", "–", "—", "попълнено", "липсва", "потвърди"}
SIGNED = ("дата на съставяне", "съставител", "ръководител")


# ----------------------------------------------------------------------------- the workbook
_MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"


def _at(ref):
    m = re.fullmatch(r"\$?([A-Z]{1,3})\$?(\d+)", ref or "")
    if not m:
        return None
    col = 0
    for ch in m.group(1):
        col = col * 26 + ord(ch) - 64
    return int(m.group(2)) - 1, col - 1


def _ref(rc):
    return X.ref(rc[0] + 1, rc[1] + 1)


def _tag(node):
    return node.tag.rsplit("}", 1)[-1]


def _package(path):
    """(formulas, comments) of an .xlsx — what the reader of values leaves out: {sheet: {(row, col): text}}, the
    formulas of the forms' sheets only. Both empty for another kind of file."""
    formulas, comments = {}, {}
    if not zipfile.is_zipfile(path):
        return formulas, comments
    forms = tuple(name for sheets in SHEETS.values() for name, _head, _blocks in sheets)
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())

        def rels(part):
            folder, base = posixpath.split(part)
            name = f"{folder}/_rels/{base}.rels"
            if name not in names:
                return {}
            return {r.get("Id"): ((r.get("Type") or "").rsplit("/", 1)[-1],
                                  posixpath.normpath(posixpath.join("/" + folder, r.get("Target") or "")).lstrip("/"))
                    for r in ET.fromstring(z.read(name))}

        parts = rels("xl/workbook.xml")
        for s in ET.fromstring(z.read("xl/workbook.xml")).iter(_MAIN + "sheet"):
            name, (_kind, part) = s.get("name"), parts.get(s.get(_REL + "id"), ("", ""))
            if part not in names:
                continue
            if name.startswith(forms):
                formulas[name] = {_at(c.get("r")): c.find(_MAIN + "f").text or ""
                                  for c in ET.fromstring(z.read(part)).iter(_MAIN + "c") if c.find(_MAIN + "f") is not None}
            found = {"threadedComment": defaultdict(list), "comments": defaultdict(list)}
            for kind, target in rels(part).values():
                for c in ET.fromstring(z.read(target)).iter() if kind in found and target in names else ():
                    if _tag(c) in ("comment", "threadedComment") and _at(c.get("ref")):
                        text = " ".join("".join(t.text or "" for t in c.iter() if _tag(t) in ("t", "text")).split())
                        found[kind][_at(c.get("ref"))].append(text)
            # Excel keeps an old-style copy of a threaded comment, with a text of its own: the thread stands
            comments[name] = {rc: " / ".join(texts) for rc, texts in {**found["comments"], **found["threadedComment"]}.items()}
    return formulas, comments


def read(path):
    """A workbook: {"file", "rows": {sheet: values}, "formulas", "comments"}; rows and columns count from 0."""
    try:
        rows = {s.name: s.rows for s in tables.load(path)}
        formulas, comments = _package(path)
    except (tables.TableError, zipfile.BadZipFile, ET.ParseError, KeyError, OSError) as e:
        raise E.InputError(f"{os.path.basename(path)} не се чете: {e}")
    return {"file": os.path.basename(path), "rows": rows, "formulas": formulas, "comments": comments}


def made(model, kind):
    """The same report as the plugin makes it now, read as the returned one is; "checks": the ones it must pass."""
    copy = dict(model, reports={})
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "made.xlsx")
        importlib.import_module(R.MODULES[kind]).write(copy, path)
        out = read(path)
    out["checks"] = model["checks"] if kind == CH.FORMS else [c for r in copy["reports"].values() for c in r["checks"]]
    return out


def kind_of(back):
    """Which report a workbook is, by its sheets: a key of SHEETS."""
    names = back["rows"]
    for kind in ("equity", "cashflow", "fixed-assets"):              # they have a sheet „Баланс“ too
        if SHEETS[kind][0][0] in names:
            return kind
    if SHEETS["god"][0][0] in names and "Разбивки" in names:
        return "god"
    if "Съпоставяне баланс" in names:
        raise E.InputError(f"{back['file']} е „Съпоставяне“: променените редове в нея се четат с --read-back")
    if BALANCE in names and INCOME in names and "Показатели" not in names:
        return CH.FORMS
    raise E.InputError(f"{back['file']}: няма листовете „Баланс“ и „ОПР“ (или „ОСК“, „ОПП“, „ДА“) — върнете книгата, както "
                       "я направи плъгинът, с вашите промени в нея")


def same_report(model, back, kind):
    """Refuses a workbook of another client or date, by its title; → a line to say when the firm is written otherwise."""
    rows = back["rows"][SHEETS[kind][0][0]][:8]
    texts = [str(v).strip() for row in rows for v in row if isinstance(v, str)]
    title = next((t for t in texts if t.startswith("на ")), "")
    when = next((t for t in texts if t.startswith(("към ", "за периода "))), "")
    eik = re.search(r"ЕИК (\d{9,13})", title)
    if eik and model["eik"] and eik.group(1) != model["eik"]:
        raise E.InputError(f"{back['file']} е на ЕИК {eik.group(1)}, а клиентът е {model['eik']}")
    dates = re.findall(r"\d{2}\.\d{2}\.\d{4}", when)
    if dates and dates[-1] != R.bg_date(model["end"]):
        day = _dt.datetime.strptime(dates[-1], "%d.%m.%Y").date()
        raise E.InputError(f"{back['file']} е към {dates[-1]}, а отчетът от тези експорти — към {R.bg_date(model['end'])}: "
                           f"дайте експортите до тази дата, или --to {day.isoformat()}, ако ведомостта я обхваща")
    firm = title[3:].split(", ЕИК")[0].strip()
    if firm and _norm(firm) != _norm(model["firm"]):
        return f"фирмата в книгата е „{firm}“, в експортите — „{model['firm']}“"
    return ""


# ----------------------------------------------------------------------------- a form, cell by cell
def _plain(v):
    """A cell as text: a number without its „.0“, the spaces single."""
    if v is None:
        return ""
    return " ".join(str(int(v) if isinstance(v, float) and v.is_integer() else v).split())


def _norm(v):
    return _plain(v).casefold()


def _align(a, b):
    """([(i, j)] — the same rows in both lists, in their order; the rows only in b). As many rows in the place of others
    are the same rows with another text."""
    pairs, new = [], []
    for tag, i0, i1, j0, j1 in SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag == "equal" or i1 - i0 == j1 - j0:
            pairs += zip(range(i0, i1), range(j0, j1))
        else:
            new += range(j0, j1)
    return pairs, new


def _heading(rows, want, sheet, file):
    """(the row of the headings, {the form's column: the returned sheet's}): rows and columns may have moved."""
    cells = [(j, _norm(v)) for j, v in enumerate(want) if _norm(v)]
    best = (-1, {})
    for i, row in enumerate(rows[:60]):
        have = [(j, _norm(v)) for j, v in enumerate(row) if _norm(v)]
        found = {}
        for tag, a0, a1, b0, _b1 in SequenceMatcher(None, [t for _, t in cells], [t for _, t in have],
                                                    autojunk=False).get_opcodes():
            if tag == "equal":
                found.update({cells[a0 + n][0]: have[b0 + n][0] for n in range(a1 - a0)})
        if len(found) > len(best[1]):
            best = (i, found)
    missing = [str(want[j]) for j, _ in cells if j not in best[1]]
    if missing:
        raise E.InputError(f"{file}, лист „{sheet}“: няма заглавията на формата ({', '.join(missing[:4])}) — върнете листа "
                           "с колоните му, както е направен")
    return best


def _due(text):
    return next((d for d in rounding.DUE if f"{d} 1 година" in _norm(text)), None)


def _rows(rows, head, text_col, code_col):
    """The rows of a block under its headings: [{"row", "key", "code", "due", "text"}]. „до / над 1 година“ belongs to the
    line above it; a heading and its total have one code."""
    out, last = [], ""
    for i in range(head + 1, len(rows)):
        r = rows[i]
        text, code = (_plain(r[c]) if c < len(r) else "" for c in (text_col, code_col))
        if not text and not code:
            continue
        due = None if code else _due(text)
        last = code or last
        total = "+" if code and _norm(text).startswith(("общо", "сума на")) else ""
        out.append({"row": i, "key": f"{last}:{due}" if due else code + total if code else "~" + _norm(text),
                    "code": last if due else code, "due": due, "text": text})
    return out


def _number(v, exact):
    """The amount of a cell: Decimal (an empty cell or a dash is 0), or its text when it is not an amount."""
    if v is None or isinstance(v, str) and v.strip() in ("", "-", "–", "—"):
        return ZERO
    try:
        d = E.to_decimal(v)
    except E.InputError:
        d = None
    if d is None:
        return str(v).strip()
    if exact:
        return d.quantize(CENT, rounding=ROUND_HALF_UP)
    near = d.to_integral_value(rounding=ROUND_HALF_UP)
    return near if abs(d - near) < Decimal("0.000001") else d


def _amount(v):
    return v if isinstance(v, Decimal) else ZERO


_TOKEN = re.compile(r"\s*(?:(\d+(?:\.\d+)?)|(\$?[A-Z]{1,3}\$?\d+)(?::(\$?[A-Z]{1,3}\$?\d+))?|([A-Z]+)\(|([-+*/(),]))")
_FUNCTIONS = {"SUM": lambda v: sum(v, ZERO), "MAX": max, "MIN": min}


def evaluate(formula, at):
    """The value of a formula over the cells of its own sheet: + − * /, SUM, MAX, MIN — all that the forms' totals use,
    and what is typed in their place. at: (row, col) → the amount of a cell. ValueError for any other formula."""
    tokens, i, pos = [], 0, 0
    while i < len(formula):
        m = _TOKEN.match(formula, i)
        if not m or m.group(4) and m.group(4) not in _FUNCTIONS:
            raise ValueError(formula)
        tokens.append(m.groups())
        i = m.end()

    def op(*which):
        nonlocal pos
        if pos < len(tokens) and tokens[pos][4] in which:
            pos += 1
            return tokens[pos - 1][4]
        return None

    def items():
        nonlocal pos
        if pos < len(tokens) and tokens[pos][2]:
            (r0, c0), (r1, c1) = _at(tokens[pos][1]), _at(tokens[pos][2])
            pos += 1
            return [at((r, c)) for r in range(r0, r1 + 1) for c in range(c0, c1 + 1)]
        return [total()]

    def factor():
        nonlocal pos
        sign = op("-", "+")
        if sign:
            return -factor() if sign == "-" else factor()
        if op("("):
            v = total()
            op(")")
            return v
        if pos == len(tokens) or tokens[pos][4]:
            raise ValueError(formula)
        number, ref, _to, name, _op = tokens[pos]
        pos += 1
        if number:
            return Decimal(number)
        if ref:
            return at(_at(ref))
        args = items()
        while op(","):
            args += items()
        op(")")
        return _FUNCTIONS[name](args)

    def product():
        v = factor()
        while o := op("*", "/"):
            v = v * factor() if o == "*" else v / factor()
        return v

    def total():
        v = product()
        while o := op("+", "-"):
            v = v + product() if o == "+" else v - product()
        return v

    value = total()
    if pos < len(tokens):
        raise ValueError(formula)
    return value


class Sheet:
    """A returned sheet, for its amounts: a formula over the sheet is worked out from what is in it now, whatever value
    was saved with it; another one has the value it was saved with."""

    def __init__(self, back, name, exact):
        self.rows, self.formulas = back["rows"][name], back["formulas"].get(name, {})
        self.file, self.name, self.exact, self.values = back["file"], name, exact, {}

    def __call__(self, rc):
        """The amount of a cell — Decimal, or the text typed for one."""
        if rc in self.values:
            return self.values[rc]
        saved = self.rows[rc[0]][rc[1]] if rc[0] < len(self.rows) and rc[1] < len(self.rows[rc[0]]) else None
        self.values[rc] = _number(saved, self.exact)            # what a formula that leads back to itself finds
        if rc in self.formulas:
            try:
                self.values[rc] = _number(evaluate(self.formulas[rc] or "?", lambda x: _amount(self(x))), self.exact)
            except (ValueError, ArithmeticError):
                if saved is None:
                    raise E.InputError(f"{self.file}, лист „{self.name}“, клетка {_ref(rc)}: формула без стойност — отворете "
                                       "книгата в Excel, запазете я и я дайте отново")
        return self.values[rc]


class Form:
    """A sheet as the plugin makes it, beside the returned one. cells: {(row, col) in the plugin's sheet: {code, due,
    text, column (its heading), n (which of the block's amount columns, from 0), want, got (Decimal, or a text typed for
    an amount), formula (over cells of the sheet: a total, or a line that is the sum of its parts), at (its place in the
    returned sheet), typed (an amount is typed over the formula)}}. extra: [(text, amounts)] of the rows the form does
    not have."""

    def __init__(self, ours, back, sheet, head, blocks, exact):
        self.sheet, self.exact, self.cells, self.extra = sheet, exact, {}, []
        rows, formulas, there = ours["rows"][sheet], ours["formulas"].get(sheet, {}), Sheet(back, sheet, exact)
        want = rows[head - 1]
        top, cols = _heading(there.rows, want, sheet, back["file"])
        for text_col, code_col, amounts in blocks:
            amounts = [c - 1 for c in amounts] if amounts else [
                j for j in range(code_col, len(want)) if _norm(want[j]).isdigit()]
            block = _rows(rows, head - 1, text_col - 1, code_col - 1)
            back_block = _rows(there.rows, top, cols[text_col - 1], cols[code_col - 1])
            pairs, new = _align([r["key"] for r in block], [r["key"] for r in back_block])
            place = {i: back_block[j]["row"] for i, j in pairs}
            for i, r in enumerate(block):
                line = [rows[r["row"]][c] if c < len(rows[r["row"]]) else None for c in amounts]
                if not r["code"] or all(v is None for v in line):
                    continue                                              # a heading, or a line under the form
                for n, (c, value) in enumerate(zip(amounts, line)):
                    formula = formulas.get((r["row"], c))
                    at = (place[i], cols[c]) if i in place else None      # None: the row was deleted, nothing is on it
                    self.cells[(r["row"], c)] = {
                        "code": r["code"], "due": r["due"], "text": r["text"], "n": n, "column": _norm(want[c]), "at": at,
                        "want": _number(value, exact), "got": there(at) if at else ZERO,
                        "formula": formula if formula and "!" not in formula else None,
                        "typed": at is not None and bool(formula) and at not in there.formulas}
            for j in new:
                found = [there((back_block[j]["row"], cols[c])) for c in amounts]
                if any(isinstance(v, Decimal) and v for v in found):
                    self.extra.append((back_block[j]["text"] or back_block[j]["code"], [v for v in found if v]))

    def _got(self, rc):
        return _amount(self.cells[rc]["got"]) if rc in self.cells else ZERO

    def leaves(self, n=None):
        """The cells that are not a formula over the sheet: the amounts themselves."""
        return [(rc, c) for rc, c in self.cells.items() if not c["formula"] and n in (None, c["n"])]

    def broken(self, n=None):
        """[(cell, what its rows give)] of the totals that are not what the returned rows give."""
        out = []
        for c in self.cells.values():
            if c["formula"] and c["at"] and n in (None, c["n"]):
                gives = evaluate(c["formula"], self._got)
                if c["got"] != gives:
                    out.append((c, gives))
        return out

    def filled(self, use=None):
        """{(row, col): amount} of every cell from the returned lines — use: {(row, col): what stands instead}."""
        use, out = use or {}, {}

        def value(rc):
            if rc not in out:
                c = self.cells.get(rc)
                out[rc] = (ZERO if c is None else evaluate(c["formula"], value) if c["formula"]
                           else use.get(rc, _amount(c["got"])))
            return out[rc]
        return {rc: value(rc) for rc in self.cells}


# ----------------------------------------------------------------------------- what was found
class Found:
    """What the comparison of a returned report found. A report is recorded with figures when nothing is left in wrong,
    old, near and answers."""

    def __init__(self):
        self.count = 0              # how many amounts were compared
        self.wrong = []             # amounts that are not the books': with "part", "code", "change", "exact"
        self.old = []               # the books (or the rules) have another amount since the workbook was made
        self.near = []              # thousands within their rounding, but the form does not add up yet
        self.moves = []             # the accountant's rounding, taken
        self.settled = []           # typed amounts the books have by now
        self.answers = []           # figures no export holds: with "write", which puts them into the client's file
        self.figures = {}           # {part: {key text: (exact, thousands)}}

    @staticmethod
    def add(where, text, log, **about):
        """text: what is printed; log: the same without the amounts, for the client's history."""
        where.append({"text": text, "log": log, **about})


def _shown(v, exact):
    return f"„{v}“" if isinstance(v, str) else R._fmt(v) if exact else f"{v} хил."


def _signed(x, exact):
    return ("+" if x > 0 else "") + (R._fmt(x) if exact else str(x))


def _name(cell):
    text = cell["text"] if len(cell["text"]) <= 60 else cell["text"][:57] + "…"
    return f"{cell['code']}, {text}" if cell["due"] else f"{cell['code']} {text}"


def _wrong_cell(found, title, cell, want, got, exact, **about):
    change = got - want if isinstance(got, Decimal) else ZERO
    found.add(found.wrong, f"{title}: {_name(cell)} — в книгите {_shown(want, exact)}, върнато "
              + ("без реда" if cell["at"] is None else _shown(got, exact))
              + (f" ({_signed(change, exact)})" if change and cell["at"] else ""),
              f"{title}: {_name(cell)} — " + ("редът е махнат" if cell["at"] is None else "друга сума"),
              code=cell["code"], due=cell["due"], change=change, exact=exact, **about)


def _broken(found, title, form, n, skip=()):
    for c, gives in form.broken(n):
        if c["code"] not in skip:
            found.add(found.wrong, f"{title}: {_name(c)} — въведено е {_shown(c['got'], form.exact)}, а редовете му дават "
                      f"{_shown(gives, form.exact)}", f"{title}: {_name(c)} — сборът не е на редовете му")


def _extra(found, form):
    for text, values in form.extra:
        found.add(found.wrong, f"{form.sheet}: ред, който го няма във формата — {text}: "
                  + ", ".join(_shown(v, form.exact) for v in values), f"{form.sheet}: ред, който го няма във формата")


# ----------------------------------------------------------------------------- the accountant's thousands
def _fair(new, exact, sides, base):
    """Are these thousands a rounding of the amounts: each rounded up or down (or no further than the plugin's own), or
    one line of a side that takes what the others, rounded as usual, leave of the total. sides: {key: side}; a key
    without a side is judged alone."""
    def off(key, k):
        return abs(Decimal(k) - exact[key] / THOUSAND)
    for key in new:
        if off(key, new[key]) < 1 or off(key, new[key]) <= off(key, base[key]):
            continue
        rest = [x for x in new if x != key and sides.get(x) == sides[key]] if sides.get(key) else []
        if not rest or any(new[x] != rounding.thousands(exact[x]) for x in rest):
            return False
        if abs(sum(new[x] for x in rest) + new[key] - sum((exact[x] for x in rest), exact[key]) / THOUSAND) >= 1:
            return False
    return True


def balance_from(model, n, seen):
    """{key: thousands} of what the баланс is made of, from the thousands of its rows — seen: {(code, due): thousands},
    every row — or None when they are not a rounding of the books' amounts that adds up. n: 0 now, 1 the year before."""
    sheet, b = model["data"]["sheet"], model["balance"]
    values, over1 = b["prior" if n else "current"]["values"], b["prior_over1" if n else "over1"]
    k = b["prior_thousands" if n else "thousands"]
    exact = dict(rounding.balance_atoms(sheet, values, over1))
    sides = {key: rounding._top(sheet, key if isinstance(key, str) else key[0]) for key in exact}
    base = {a["key"]: a["value"] for a in k["atoms"]}
    for key, x in rounding.balance_parts(sheet, values, over1):
        exact[key], base[key] = x, k["lines"][key] if isinstance(key, str) else k["due"][key]
    kids = defaultdict(list)
    for code, r in sheet.items():
        kids[r["parent"]].append(code)
    new = dict(base)

    def moved(code, due=None):
        was = k["due"].get((code, due), 0) if due else k["lines"].get(code, 0)
        return int(seen.get((code, due), was)) - was

    def add(key, change):
        if change:
            new[key] += change                                  # KeyError: a thousand on a line with nothing in it
    try:
        for code, r in sheet.items():
            parts = [c for c in kids[code] if sheet[c]["kind"] != "incl"]
            split = rounding.is_split(sheet, code)
            if r["kind"] == "side" or r["kind"] in ("section", "group") and parts or split and r["kind"] == "part":
                continue                                        # a total; a liability's parts go with their line
            own = moved(code) - sum(moved(c) for c in parts)
            if r["kind"] == "incl" or not split:
                add(code, own)
                add((code, "над"), moved(code, "над"))
                continue
            after, both = moved(code, "над"), []
            for c, change in [(c, moved(c)) for c in parts] + [(code, own)]:
                dues = [d for d in rounding.DUE if (c, d) in new]
                if len(dues) == 2:
                    both.append((c, change))
                else:
                    add((c, dues[0] if dues else "до"), change)
                    after -= change if dues == ["над"] else 0
            for c, change in both:                              # the change of „над 1 година“ goes to the first
                add((c, "над"), after)
                add((c, "до"), change - after)
                after = 0
            if after:
                return None
    except KeyError:
        return None
    again = rounding.balance_thousands(sheet, values, over1, kept=new)
    if any(v != (again["due"].get((code, due), 0) if due else again["lines"].get(code, 0)) for (code, due), v in seen.items()):
        return None
    if again["totals"]["А"] != again["totals"]["П"] and k["totals"]["А"] == k["totals"]["П"]:
        return None
    return new if _fair(new, exact, sides, base) else None


def income_from(model, n, seen):
    """The same for the ОПР."""
    statement, o = model["data"]["statement"], model["opr"]
    values, k = o["prior_values" if n else "values"], o["prior_thousands" if n else "thousands"]
    if not k:
        return None
    rows = {c: r for c, r in statement.items() if r["form"] == "nature"}
    exact = dict(rounding.income_atoms(statement, values))
    sides = {key: rounding._top(rows, key) for key in exact}
    base = {a["key"]: a["value"] for a in k["atoms"]}
    for key, x in rounding.income_parts(statement, values):
        exact[key], base[key] = x, k["lines"][key]
    new = dict(base)

    def moved(code):
        return int(seen.get((code, None), k["lines"].get(code, 0))) - k["lines"].get(code, 0)
    for code, r in rows.items():
        if r["kind"] in ("section", "total", "result"):
            continue
        change = moved(code) - sum(moved(c) for c, x in rows.items()
                                   if x["parent"] == code and x["kind"] not in rounding.NATURE_SKIP)
        if change and code not in new:
            return None
        if change:
            new[code] += change
    again = rounding.income_thousands(statement, values, kept=new)
    whole = ST.results(model["data"], {c: Decimal(v) for c, v in again["lines"].items()})
    if any(v != whole.get(code, 0) for (code, _none), v in seen.items()):
        return None
    return new if _fair(new, exact, sides, base) else None


# ----------------------------------------------------------------------------- „Отчети“
def made_with(back):
    """The amounts a returned „Отчети“ was made with, from its sheet „Изчисления“: as checked.figures, without the parts
    beside the баланс's sums, which are not on it. None when the sheet is not there."""
    part, out = None, {name: {} for name in PARTS.values()}
    for r in back["rows"].get(CALC) or []:
        r = list(r) + [None] * 10
        label, code = str(r[0] or "").strip(), str(r[1] or "").strip()
        if code == "Ред":
            part = {"БАЛАНС": "balance", "ОПР": "opr"}.get(label)
        elif part and code and code not in ("А", "П", "резултат"):
            due = _due(label.rsplit("—", 1)[-1]) if part == "balance" and "—" in label else None
            for name, x, k in ((part, r[3], r[4]), (part + "_prior", r[7], r[8])):
                x, k = _amount(_number(x, True)), _amount(_number(k, False))
                if x or k:
                    out[name][f"{code}:{due}" if due else code] = (x, int(k))
    return out if out["balance"] else None


def _lines(rows, amounts):
    """{(code, due): (exact, thousands)} of every row of a form, from the amounts it is made of."""
    out = {(code, due): (ZERO, 0) for code in rows for due in (None,) + rounding.DUE}
    for key, (x, k) in amounts.items():
        code, _, due = key.partition(":")
        beside = _beside(rows, code, due)
        while code:
            for d in {due or None} if beside else {None, due or None}:
                out[(code, d)] = (out[(code, d)][0] + x, out[(code, d)][1] + k)
            code = "" if beside else rows[code].get("parent")
    return out


def _beside(rows, code, due):
    """Is it a part that adds to nothing: „в т.ч.“, or the receivables due after one year."""
    return rows[code]["kind"] == "incl" or bool(due) and rows[code].get("maturity") == "over1"


def _what(books, first, got):
    """What became of an amount: "same", "amount" (another one was typed), "thousands" (the thousands are the
    accountant's) or "old" (the books have another since). Each of books (now), first (when the workbook was made) and
    got (in it now) is (exact, thousands)."""
    typed_x, typed_k = got[0] != first[0], got[1] != first[1]
    if got == books:
        return "same"
    if typed_x and got[0] != books[0]:
        return "amount"
    if first[0] != books[0] and not typed_x and not typed_k:
        return "old"
    return "same" if got[1] == books[1] or typed_x and not typed_k else "thousands"


def _far(x, k, got):
    """Is a thousand further from its amount than a rounding, and than the plugin's own."""
    off = abs(got - x / THOUSAND)
    return off >= 1 and off > abs(k - x / THOUSAND)


def compare_forms(model, ours, back):
    found, seen = Found(), {}
    now, first = CH.figures(model), made_with(back)
    for name, head, blocks in SHEETS[CH.FORMS]:
        cents = next(s for s in ours["rows"] if s.startswith(name + " ("))
        k_form = Form(ours, back, name, head, blocks, False)
        e_form = Form(ours, back, cents, head, blocks, True) if cents in back["rows"] else None
        for form in filter(None, (k_form, e_form)):
            found.count += len(form.cells)
            _extra(found, form)
        for n in (0, 1):
            seen[(name, n)] = _column(model, found, now, first, name, n, k_form, e_form)
    for n in (0, 1):                                            # the result is one in both forms
        balance, income = seen[(BALANCE, n)], seen[(INCOME, n)]
        k, o = model["balance"]["prior_thousands" if n else "thousands"], model["opr"]["prior_thousands" if n else "thousands"]
        if balance and income and o and o["values"]["result"] == k["lines"].get("П-А-VI", 0):
            result = income[("Р-12", None)] - income[("П-10", None)]
            if result != balance[("П-А-VI", None)]:
                title = CH.PART_NAMES[PARTS[(INCOME, n)]]
                found.add(found.wrong, f"{title}: резултатът в хиляди е {result}, а в баланса (П-А-VI) — "
                          f"{balance[('П-А-VI', None)]}", f"{title}: резултатът не е този от баланса")
    return found


def _column(model, found, now, first, name, n, k_form, e_form):
    """One column of the баланс or the ОПР. → {(code, due): thousands} of its rows as the accountant has them, or None
    when they do not stand yet."""
    part, title = PARTS[(name, n)], CH.PART_NAMES[PARTS[(name, n)]]
    rows = model["data"]["sheet" if name == BALANCE else "statement"]
    books, was = _lines(rows, now[part]), {}
    if first:                                                   # „Изчисления“ leaves out what adds to nothing in the баланс
        was = {key: v for key, v in _lines(rows, first[part]).items() if name == INCOME or not _beside(rows, *key)}
    use, typed, thousands, open_ = {}, [], [], (len(found.wrong), len(found.old), len(found.answers))
    for rc, c in k_form.leaves(n):
        key, e = (c["code"], c["due"]), e_form.cells.get(rc) if e_form else None
        x, k = books[key]
        start = was.get(key, (x, k))
        got = (e["got"] if e else start[0], c["got"])
        if not all(isinstance(v, Decimal) for v in got):
            bad = c if not isinstance(c["got"], Decimal) else e
            _wrong_cell(found, title, bad, k if bad is c else x, bad["got"], bad is e, part=part)
            continue
        what = _what((x, k), start, got)
        if what == "same":
            use[rc] = Decimal(k) if got[1] == start[1] else got[1]
            if start[0] != x:
                found.add(found.settled, f"{title}: {_name(c)}", f"{title}: {_name(c)}")
        elif what == "old":
            found.add(found.old, f"{title}: {_name(c)} {_shown(start[0], True)} → {_shown(x, True)}", f"{title}: {_name(c)}")
        elif what == "amount" or _far(x, k, got[1]):
            typed.append((c, e, x, k, got, what == "amount"))
        else:
            thousands.append((c, k, got[1]))
    if part == "opr_prior" and typed:
        _given_income(model, found, k_form, e_form, books, was)
        return None
    for c, e, x, k, got, exact in typed:
        if c["due"] == "над" and _given_over1(model, found, part, c, x, got, exact, books[(c["code"], None)]):
            continue
        _wrong_cell(found, title, e if exact else c, x if exact else k, got[0] if exact else got[1], exact, part=part)
    for form in filter(None, (k_form, e_form)):
        _broken(found, title, form, n)
    filled = k_form.filled(use)
    seen = {(c["code"], c["due"]): int(filled[rc]) for rc, c in k_form.cells.items() if c["n"] == n}
    if open_ == (len(found.wrong), len(found.old), len(found.answers)):
        kept = (balance_from if name == BALANCE else income_from)(model, n, seen) if thousands else {
            key: k for key, (_x, k) in now[part].items()}
        if kept is not None:
            kept = {rounding.key_text(key): k for key, k in kept.items()}
            found.figures[part] = {key: (x, kept[key]) for key, (x, _k) in now[part].items()}
            for key, (_x, k) in now[part].items():
                if kept[key] != k:
                    found.add(found.moves, f"{title}: {CH.key_words(key)} {k} → {kept[key]} хил.",
                              f"{title}: {CH.key_words(key)} {kept[key] - k:+d} хил.")
            return seen
    for c, k, got in thousands:
        found.add(found.near, f"{title}: {_name(c)} {k} → {got} хил.", f"{title}: {_name(c)}")
    return None


def _entry(client, day):
    """What the client's file has for a date, made when it has nothing."""
    return client["dates"].setdefault(day.isoformat(), {
        "allocations": [], "over1": {}, "currency": "", "opr": {}, "opr_note": "", "opr_currency": "",
        "cash_flow_parts": [], "cash_flow": {}, "cash_flow_currency": ""})


def _given_over1(model, found, part, c, x, got, exact, line):
    """„над 1 година“ typed for a line: no export holds it, so it is the accountant's answer. line: (exact, thousands) of
    the whole line. False when it cannot be one: more than its line."""
    amount = got[0] if exact else line[0] if got[1] == line[1] else got[1] * THOUSAND
    if amount < 0 or amount > line[0]:
        return False
    day = model["end"] if part == "balance" else model["prior_end"]

    def write(client):
        d = _entry(client, day)
        d["currency"] = d.get("currency") or model["currency"]
        d["over1"][c["code"]] = R.as_given(amount, d["currency"], model["currency"])
        if not amount:
            del d["over1"][c["code"]]
    what = f"{CH.PART_NAMES[part]}: {c['code']} — над 1 година"
    found.add(found.answers, f"{what} {R._fmt(x)} → {R._fmt(amount)}" + ("" if exact else " (въведено е в хиляди)"), what,
              write=write)
    return True


def _given_income(model, found, k_form, e_form, books, was):
    """The ОПР of the year before as the accountant typed it: no export holds it. To the cent where it was typed so,
    else the thousands; a row left as it was is what the client's file has. books, was: {(code, due): (exact,
    thousands)} now, and when the workbook was made."""
    statement, given, in_k = model["data"]["statement"], {}, False
    for rc, c in k_form.cells.items():
        if c["n"] != 1 or statement[c["code"]]["kind"] in ("section", "total", "result"):
            continue
        value, first = books[(c["code"], None)][0], was.get((c["code"], None), books[(c["code"], None)])
        if e_form and e_form.cells[rc]["got"] != first[0]:
            value = _amount(e_form.cells[rc]["got"])
        elif c["got"] != first[1]:
            value, in_k = _amount(c["got"]) * THOUSAND, True
        if value:
            given[c["code"]] = value
    title, stop = CH.PART_NAMES["opr_prior"], len(found.wrong)
    for code, whole in given.items():
        parts = sum((given.get(c, ZERO) for c, r in statement.items()
                     if r["parent"] == code and r["kind"] not in rounding.NATURE_SKIP), ZERO)
        if parts > whole > 0:
            found.add(found.wrong, f"{title}: частите на {code} са {R._fmt(parts)}, а редът — {R._fmt(whole)}",
                      f"{title}: частите на {code} са повече от реда")
    lines = {c for c, r in statement.items() if r["kind"] not in ("section", "total", "result")}
    for form in filter(None, (k_form, e_form)):
        _broken(found, title, form, 1, lines)
    if len(found.wrong) > stop:
        return
    values = ST.results(model["data"], R.complete_income(statement, given))

    def write(client):
        d = _entry(client, model["prior_end"])
        d.update(opr=dict(given), opr_currency=model["currency"],
                 opr_note=f"въведен от счетоводителя в „Отчети“ ({R.bg_date(_dt.date.today())} г.)")
    found.add(found.answers, f"{title}: приходи {R._fmt(values.get('П-общо', 0))}, разходи {R._fmt(values.get('Р-общо', 0))}, "
              f"резултат {R._fmt(values['result'])}" + (" (въведен е в хиляди)" if in_k else ""), title, write=write)


# ----------------------------------------------------------------------------- ОСК, ОПП, справка за ДА
MOVED = "Движения"
# the sheet of each: the columns its movements are told apart by, the amount's and the chosen line's (from 1; the line by
# the rules is beside it); what a line is called
MOVES = {"equity": ((8, 9, 5, 6), 7, 11, "ред"), "cashflow": ((1, 2, 3), 5, 6, "ред"),
         "fixed-assets": ((9, 11, 5, 6), 7, 12, "колона")}


def compare_separate(kind):
    """The comparison of a separate report: the lines chosen for the movements, then the cells of the form."""
    def compare(model, ours, back):
        import cashflow as CF
        found, module = Found(), importlib.import_module(R.MODULES[kind])
        amounts, taken = module.made_of(module.compute(model))
        (name, head, blocks), = SHEETS[kind]
        cents = next(s for s in ours["rows"] if s.startswith(name + " ("))
        if cents not in back["rows"]:
            raise E.InputError(f"{back['file']}: няма лист „{cents}“ — върнете книгата с листовете ѝ")
        k_form, e_form = (Form(ours, back, sheet, head, blocks, sheet == cents) for sheet in (name, cents))
        for form in (k_form, e_form):
            found.count += len(form.cells)
            _extra(found, form)
        mine, theirs, first = (_chosen(book, kind, ours["rows"][MOVED][2], by_rules)
                               for book, by_rules in ((ours, 0), (back, 0), (back, 1)))
        for group in dict.fromkeys([*mine, *theirs]):
            a, b = mine.get(group, {}), theirs.get(group, {})
            what = f"{MOVED}: {' '.join(x for x in group if x)}"
            if sum(a.values()) != sum(b.values()):
                found.add(found.old, f"{what} {R._fmt(sum(b.values()))} → {R._fmt(sum(a.values()))}", what)
            elif a != b and b == first[group]:                  # nothing was chosen here: the rules are others by now
                found.add(found.old, f"{what} — {MOVES[kind][3]} {', '.join(sorted(b))} → {', '.join(sorted(a))}", what)
            elif a != b:
                _chosen_line(found, model, kind, group, a, b)
        prior = [(c, e_form.cells[rc]) for rc, c in k_form.leaves() if kind == "cashflow" and c["column"] in ("4", "5")]
        _given_cashflow(model, found, prior)
        if found.old or found.answers or found.wrong:
            return found                                        # the form follows the movements: first they are settled

        # the form: to the cent it is what the movements give; in thousands the rounding may be the accountant's
        exact, base = {key: x for key, x, _ in amounts}, {key: k for key, _, k in amounts}
        new, bad = dict(base), set()
        for form in (e_form, k_form):
            for rc, c in form.leaves():
                if kind == "cashflow" and c["column"] in ("4", "5"):
                    continue
                key = (c["code"], {"1": CF.IN, "2": CF.OUT}.get(c["column"]) if kind == "cashflow" else c["column"])
                if c["got"] == c["want"] or rc in bad and not c["typed"]:       # the thousands of a cell typed over
                    continue
                if key not in new:
                    found.add(found.old, f"{form.sheet}: {_name(c)}, колона {c['column']} (от ГФО) {_shown(c['got'], form.exact)} "
                              f"→ {_shown(c['want'], form.exact)}", f"{form.sheet}: {_name(c)}, колона {c['column']} — от ГФО")
                elif (form.exact or not isinstance(c["got"], Decimal)
                      or c["typed"] and c["code"] != "7" and _far(exact[key], c["want"], c["got"])):
                    bad.add(rc)
                    _wrong_cell(found, f"{form.sheet}, колона {c['column']}", c, c["want"], c["got"], form.exact)
                else:
                    change = int(c["got"] - c["want"])
                    new[key] += change
                    if kind == "equity" and c["code"] == "7-а":            # ред 7 is shown with it
                        new[("7", c["column"])] -= change
            _broken(found, form.sheet, form, None)
        ends = {"equity": lambda c: c["code"] == "13", "cashflow": lambda c: (c["code"], c["column"]) == ("Е", "3"),
                "fixed-assets": lambda c: c["column"] == "15"}[kind]
        filled = k_form.filled()
        stands = (_fair(new, exact, {}, base) and all(filled[rc] == c["want"] for rc, c in k_form.cells.items() if ends(c))
                  and (kind != "fixed-assets" or all(new[key] - base[key] == new[(key[0], "8")] - base[(key[0], "8")]
                                                     for key in new if key[1] == "1")))
        for key, k in new.items():
            if k != base[key]:
                where = f"{CH.NAMES[kind]}: {key[0]}, {key[1] if kind == 'cashflow' else 'колона ' + key[1]}"
                found.add(found.moves if stands else found.near, f"{where} {base[key]} → {k} хил.", f"{where} {k - base[key]:+d} хил.")
        if stands and not found.wrong and not found.old:
            found.figures = CH.cell_figures([(key, x, new[key]) for key, x, _ in amounts], taken)
        return found
    return compare


def _chosen(book, kind, heads, by_rules):
    """{(what tells a group of movements apart): {the line chosen for it: amount}} of a workbook's sheet „Движения“;
    by_rules (1): the line the workbook was made with."""
    known, amount, line, _word = MOVES[kind]
    line += by_rules
    if MOVED not in book["rows"]:
        raise E.InputError(f"{book['file']}: няма лист „{MOVED}“ — върнете книгата с листовете ѝ")
    rows, out = book["rows"][MOVED], {}
    top, cols = _heading(rows, heads, MOVED, book["file"])
    for row in rows[top + 1:]:
        cells = {c: row[cols[c - 1]] if cols[c - 1] < len(row) else None for c in (*known, amount, line)}
        x = _amount(_number(cells[amount], True))
        if x:
            lines = out.setdefault(tuple(_plain(cells[c]) for c in known), {})
            lines[_plain(cells[line])] = lines.get(_plain(cells[line]), ZERO) + x
    return out


def _chosen_line(found, model, kind, group, was, now):
    """Another line chosen for a group of movements: a rule of the client — or, for the ОПП, its amounts at this date
    when the group is on several lines."""
    import cashflow as CF
    import equity as EQ
    import fixed_assets as FA
    word, note = MOVES[kind][3], f"избрано от счетоводителя в „{MOVED}“ ({R.bg_date(_dt.date.today())} г.)"
    if kind == "cashflow":
        account, partner, side = group
        what = f"{account}{f' „{partner}“' if partner else ''}, {side}"
        allowed = [r["code"] for r in CF.load()["form"] if r["kind"] == "line"]
    else:
        account, side, debit, credit = group
        counter = credit if side == "Дт" else debit
        what = f"{side} {account}" + (f" / {counter}" if counter else "")
        allowed = (EQ.ATOMS if kind == "equity" else list(FA.MOVE_COLS[FA.kind_of(account)])) + [EQ.NONE]
    title = f"{CH.NAMES[kind]}: {what} — {word} "
    bad = [x for x in now if x not in allowed]
    several = len(now) > 1 and kind != "cashflow"
    if bad or several or account == CF.OVERDRAFT:
        why = (f"„{bad[0]}“ не може да се избере за него" if bad else "овърдрафтът е изменението на кредитните салда — редът му "
               "не се сменя" if account == CF.OVERDRAFT else "правилото е за всички такива движения, а са избрани "
               + ", ".join(sorted(now)))
        found.add(found.wrong, f"{title}{', '.join(sorted(was))}: {why}", f"{title}{', '.join(sorted(was))}: не може да се избере")
        return

    def write(client):
        if kind == "cashflow":
            d = client["dates"].get(model["end"].isoformat()) or {"cash_flow_parts": []}
            d["cash_flow_parts"] = [p for p in d["cash_flow_parts"] if (p["account"], p.get("direction") or "±") != (account, side)
                                    or not CF.same_partner(p.get("partner"), partner)]
            if len(now) > 1:
                _entry(client, model["end"])["cash_flow_parts"] += [
                    {"account": account, "partner": partner, "direction": side, "line": line, "amount": x, "note": note}
                    for line, x in now.items()]
                return
            rules = client["cash_flow_rules"]
            rule = {"account": account, "partner": partner, "direction": side, "line": next(iter(now)), "note": note}
        else:
            rules = client["equity_rules" if kind == "equity" else "asset_rules"]
            rule = {"account": account, "counter": counter, "side": side,
                    "row" if kind == "equity" else "column": next(iter(now)), "note": note}
        same = [k for k in ("account", "partner", "counter", "direction", "side") if k in rule]
        rules[:] = [r for r in rules if any((r.get(k) or "") != rule[k] for k in same)] + [rule]
    text = f"{title}{', '.join(sorted(was))} → " + ", ".join(
        line + (f" ({R._fmt(x)})" if len(now) > 1 else "") for line, x in now.items())
    found.add(found.answers, text, f"{title}{', '.join(sorted(was))} → {', '.join(now)}", write=write)


def _given_cashflow(model, found, prior):
    """The ОПП of the year before as the accountant typed it in its yellow cells: no export holds it. prior: [(the cell
    in thousands, the same to the cent)] — what is typed in one of them is enough; an empty one is no answer."""
    given, typed, in_k, title = defaultdict(dict), False, False, "ОПП, предходна година"
    for c, e in prior:
        x = e["want"]
        if e["got"] and e["got"] != e["want"]:
            x, typed = _amount(e["got"]), True
        elif c["got"] and c["got"] != c["want"]:
            x, typed, in_k = _amount(c["got"]) * THOUSAND, True, True
        if x:
            given[c["code"]]["in" if c["column"] == "4" else "out"] = x
    if not typed:
        if any(e["want"] and not e["got"] and not c["got"] for c, e in prior):
            found.add(found.old, f"{title}: въведена е във файла на клиента след тази книга", title)
        return

    def write(client):
        _entry(client, model["prior_end"]).update(
            cash_flow={line: {k: v.get(k, ZERO) for k in ("in", "out")} for line, v in given.items()},
            cash_flow_currency=model["currency"])
    into, out = (sum((v.get(k, ZERO) for v in given.values()), ZERO) for k in ("in", "out"))
    found.add(found.answers, f"{title}: постъпления {R._fmt(into)}, плащания {R._fmt(out)}"
              + (" (въведен е в хиляди)" if in_k else ""), title, write=write)


# ----------------------------------------------------------------------------- what may explain an amount
def explain(model, item, wrong, limit=3):
    """What may be behind a changed amount, as texts: the line that lost as much, or the accounts and partners (for the
    ОПР: the pairs of accounts) with that amount — on the line itself when it lost it, on another when it gained it. To
    the cent, or within its thousand when only the thousands were typed."""
    import workbook as W
    part, change = item.get("part"), item.get("change")
    if not change or part not in ("balance", "balance_prior", "opr"):
        return []
    if change > 0:
        lost = [x["code"] for x in wrong if x.get("part") == part and x["exact"] == item["exact"] and x["change"] == -change]
        if lost:
            return [f"толкова е по-малко на {', '.join(lost)}"]
    pool = defaultdict(lambda: ZERO)                             # (what it is, its line) → its amount
    if part == "opr":
        for (account, side, counter), r in W.income_items(model)[0].items():
            line = r["rule"]["target"] if r["rule"] else "без правило"
            pool[(f"{side} {account} / {'Кт' if side == 'Дт' else 'Дт'} {counter}", line)] += r["amount"]
            pool[(f"{side} {account}", line)] += r["amount"]
    else:
        for (kind, account, name, _n), x in W.balance_items(model, "current" if part == "balance" else "prior").items():
            line = x["line"] or "без правило"
            if kind == "analytic":
                pool[(f"{account} „{name}“", line)] += x["value"]
            pool[(account or "разликата във ведомостта", line)] += x["value"]
    amount, found = abs(change) * (1 if item["exact"] else THOUSAND), {}
    for (what, line), value in pool.items():
        off = abs(abs(value) - amount)
        if value and (line == item["code"]) == (change < 0) and (off == 0 if item["exact"] else off < THOUSAND):
            found.setdefault((line, value), (off, what))            # an account and its only partner are one amount
    return [f"може да е {what} {R._fmt(abs(value))}" + ("" if change < 0 else f", сега на {line}")
            for (line, value), (_off, what) in sorted(found.items(), key=lambda x: x[1])[:limit]]


# ----------------------------------------------------------------------------- texts left in the workbook
def notes(ours, back, kind):
    """([(where, text)], how many amounts stand outside the forms): the comments, the texts typed in the forms and beside
    the plugin's columns of the other sheets, and what is on a sheet the plugin did not make. Marks (✓, ок …) and the
    signatures are left out."""
    import cashflow as CF
    forms = {s for s in ours["rows"] if s.startswith(tuple(name for name, _h, _b in SHEETS[kind]))}
    out, amounts = [], 0
    for sheet, rows in back["rows"].items():
        mine = ours["rows"].get(sheet)
        known = {_norm(v) for row in mine or [] for v in row if isinstance(v, str)} | {_norm(CF.NO_PRIOR)}
        width = max((len(row) for row in mine or []), default=0)
        for i, row in enumerate(rows):
            if any(isinstance(v, str) and _norm(v).startswith(SIGNED) for v in row):
                continue
            for j, v in enumerate(row):
                outside = mine is None or j >= width
                if isinstance(v, str) and v.strip() and (outside or sheet in forms and i >= 5):
                    if _norm(v) not in known and _norm(v) not in TICKS and not isinstance(_number(v, True), Decimal):
                        out.append((f"{sheet}!{_ref((i, j))}", " ".join(v.split())))
                elif v is not None and outside and not isinstance(v, str):
                    amounts += 1
        out += [(f"{sheet}!{_ref(rc)}, коментар", text) for rc, text in sorted(back["comments"].get(sheet, {}).items())
                if text and _norm(text) not in TICKS]
    return out, amounts


# ----------------------------------------------------------------------------- the command
COMPARE = {CH.FORMS: compare_forms, **{kind: compare_separate(kind) for kind in MOVES}}


def run(a, root, eik, client, build):
    """report.py --checked: the workbooks one by one, the ГФО first. build: () → the model of the exports with the
    client's file as it is now."""
    if not root:
        raise E.InputError("--checked иска клиента (--clients с --eik): там се записва кой отчет е прегледан")
    papers = [path for path in a.checked if path.lower().endswith(".docx")]           # the приложение: after the ГФО
    books = [read(path) for path in a.checked if path not in papers]
    books.sort(key=lambda b: list(SHEETS).index(kind_of(b)))
    done = [one(a, root, eik, client, build, back) for back in books]
    return max(done + [importlib.import_module("notes").give_back(a, root, eik, build(), path) for path in papers])


def one(a, root, eik, client, build, back):
    """One returned workbook: compared, shown, recorded when it stands. → 0 recorded, 1 not."""
    kind, model = kind_of(back), build()
    firm = same_report(model, back, kind)
    if kind == "god":
        return importlib.import_module("god").give_back(a, root, eik, model, back)
    if kind == CH.FORMS and not model["opr"]["values"]:
        raise E.InputError("без хронологията (или главната книга) няма ОПР — ГФО се приема с двете форми")
    if kind != CH.FORMS:
        CH.need(model)
    saved = []
    for _again in range(4):                                     # what is saved is built in, and the workbook compared again
        ours = made(model, kind)
        found = COMPARE[kind](model, ours, back)
        if not found.answers or not a.save or found.answers[0]["text"] in [x["text"] for x in saved]:
            break
        for answer in found.answers:
            answer["write"](client)
        saved += found.answers
        client["firm"] = client.get("firm") or model["firm"]
        R.save_client(a.client, client)
        model = build()
    left, amounts = notes(ours, back, kind)
    bad = [c for c in ours["checks"] if c["ok"] is False and not c.get("prior")]

    # what to say, and what has to be done before it is recorded
    lines, todo = [f"{back['file']}: {CH.NAMES[kind]} към {R.bg_date(model['end'])} г. — сравнени {found.count} числа"], []

    def tell(title, items, then=None):
        if items:
            lines.append(title)
            lines.extend("  " + x for x in items[:SHOWN])
            lines.extend([f"  … още {len(items) - SHOWN}"] if len(items) > SHOWN else [])
            todo.extend([then] if then else [])

    def texts(items):
        return [x["text"] for x in items]
    tell("Да се види:", [firm] if firm else [])
    tell(f"Записано във файла на клиента ({a.client}):", texts(saved))
    tell("Закръгляването на счетоводителя (до цент сумите са същите) — приема се:", texts(found.moves))
    tell("Въведеното вече е и в отчета:", texts(found.settled) if not saved else [])
    wrong = []
    for item in found.wrong:
        wrong += [item["text"]] + [f"    {x}" for x in explain(model, item, found.wrong)]
    tell("Други суми от тези в книгите:", wrong, "другите суми не се приемат на ръка: " + (
         "преместена сметка или партньор става правило на клиента (sapostavyane)" if kind == CH.FORMS else
         f"{'друга колона' if kind == 'fixed-assets' else 'друг ред'} за движение се избира в листа „{MOVED}“ (жълтите "
         "клетки), а не се пише във формата")
         + ", липсваща или грешна статия се оправя в книгите и се изважда нов експорт. После отчетът се прави отново и "
         "счетоводителят преглежда новата книга")
    tell("Променено в книгите или в правилата, след като е направена тази книга:", texts(found.old),
         "книгата е от преди промяната: отчетът се прави отново и счетоводителят го преглежда")
    tell("Числа и избор на счетоводителя, които ги няма в експортите:", texts(found.answers),
         "те се записват във файла на клиента със --save (същата команда)")
    if found.near and (found.wrong or found.old or found.answers):
        tell("В рамките на закръгляването — приемат се, когато останалото е наред:", texts(found.near))
    else:
        tell("Хиляди, с които формата не се събира:", texts(found.near),
             "хилядите се оправят, така че сборовете и двете страни да излизат" if kind == CH.FORMS else
             "след смяна на ред поправките от закръгляването остават по старите места: отчетът се прави отново и "
             "счетоводителят го преглежда")
    tell("Контроли ✗:", [f"[{c['group']}] {c['text']}" for c in bad], "контролите с ✗ се оправят, после отчетът се прави отново")
    tell("Бележки в книгата:", [f"{where}: „{text}“" for where, text in left], None if a.notes_ok else
         "бележките се прочитат: ако не искат промяна в числата, същата команда се пуска с --notes-ok")
    if amounts:
        lines.append(f"Числа извън формите: {amounts} — не се сравняват")
    if todo:
        lines += ["НЕ Е ЗАПИСАНО като прегледано:"] + ["  - " + x for x in todo]
    else:
        lines += _record(a, root, eik, client, model, kind, back, found)
    print("\n".join(lines))
    LOG.record(root, eik, LOG.returned_entry(
        model, CH.NAMES[kind], back["file"], not todo,
        [x["log"] for x in found.moves] + [f"записано: {x['log']}" for x in saved],
        [x["log"] for x in found.wrong] + [f"променено след книгата: {x['log']}" for x in found.old]
        + [f"не е записано: {x['log']}" for x in found.answers] + [f"[{c['group']}] {c['text']}" for c in bad]
        + [f"бележки: {len(left)}"] * (bool(left) and not a.notes_ok)))
    return 1 if todo else 0


def _record(a, root, eik, client, model, kind, back, found):
    reports, day = CH.load(root, eik), model["end"].isoformat()
    of_day = reports.setdefault(day, {})
    before = (of_day.get(kind) or {}).get("figures")
    figures = {part: CH.as_kept(amounts) for part, amounts in found.figures.items()}
    of_day[kind] = {
        "at": _dt.datetime.now().isoformat(timespec="seconds"), "by": a.by or "", "file": back["file"],
        "plugin": E.plugin_version(), "start": model["start"].isoformat(), "currency": model["currency"],
        "exports": [{"file": os.path.basename(f), "sha256": _sha256(f)} for f in a.files], "figures": figures}
    again = [k for k in of_day if k != kind] if kind == CH.FORMS and before and before != figures else []
    for k in again:
        del of_day[k]
    path = CH.save(root, eik, reports)
    client["checked"] = reports
    out = [f"ЗАПИСАНО: {CH.NAMES[kind]} към {R.bg_date(model['end'])} г. — прегледано от счетоводителя ({path}). Отчетите към "
           "тази дата вече показват тези хиляди" + (", а каквото тръгва от ГФО, може да се прави." if kind == CH.FORMS else ".")]
    if again:
        out.append("Числата на ГФО са други от предишния път: прегледаните към него " + ", ".join(CH.NAMES[k] for k in again)
                   + " се преглеждат и се връщат отново.")
    return out


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()
