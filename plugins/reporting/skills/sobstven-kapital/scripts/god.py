#!/usr/bin/env python3
"""god — годишен отчет за дейността към НСИ (ГОД): справки 4–8, from the reports the accountant checked.

НСИ's rows, codes and order are a table per year, reporting/data/god-<year>.csv. A row of it is
  ours      a line of our баланс, ОПР, ОСК, ОПП or справка за ДА: its thousands are the checked report's, never rounded
            again;
  a sum     a formula over НСИ's codes; where the sum is ours too, it is checked against ours;
  finer     a part that our line does not show. An account of the line goes to one by its number or by the words in its
            name (god-map.csv; the client's own rules first), and the exact amounts share the line's thousands by the
            largest remainder. What no account tells is asked (god-questions.csv): 0 is proposed, or nothing;
  МСС       only for firms on МСС: left empty.
Every finer figure is „сигурно“, „потвърди“ (yellow: proposed) or „липсва“ (orange: nobody can tell but the accountant).

It is built only from a ГФО the accountant went through and gave back (checked.py), for a whole year. Forms 6, 7 and 8
are in it when their own report was checked too; „Указател“ says which are not, and lists the other forms of the set.

The workbook „ГОД … .xlsx“: Указател, Въпроси, the forms, Разбивки (every account behind a finer row, with its row as a
drop-down), Контроли, Указания, Списъци. The accountant answers in it — a drop-down in „Разбивки“, a yellow or an orange
cell of a form — and gives it back: report.py --checked "ГОД … .xlsx" --save keeps the answers in the client's annual.json
(annual.py) and the ГОД is built again. A figure that is the ГФО's is not changed here.
"""
from __future__ import annotations

import copy
import datetime as _dt
import importlib
import os
import re
import sys
from collections import defaultdict
from decimal import Decimal

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)
import annual  # noqa: E402
import books  # noqa: E402
import cashflow as CF  # noqa: E402
import checked as CH  # noqa: E402
import fixed_assets as FA  # noqa: E402
import report as R  # noqa: E402
import rounding  # noqa: E402
import scheti_engine as E  # noqa: E402
import sheets as S  # noqa: E402
import statements as ST  # noqa: E402
import xlsx_writer as X  # noqa: E402

ZERO = Decimal(0)
THOUSAND = Decimal(1000)
NONE = "—"
CUR, PRI = "1", "2"                                   # the columns of forms 4 and 5: the year, the year before
INDEX, ASK, SPLIT = "Указател", "Въпроси", "Разбивки"
SHEETS = {"4": "4 Баланс", "5": "5 ОПР", "6": "6 Собствен капитал", "7": "7 Парични потоци", "8": "8 ДА"}
SEPARATE = {"6": "equity", "7": "cashflow", "8": "fixed-assets"}
SURE, CONFIRM, OPEN, FILLED = "сигурно", "потвърди", "липсва", "попълнено"
WORSE = {"": 0, SURE: 1, CONFIRM: 2, OPEN: 3}
BY_ACCOUNT, ALL_OF_IT, EACH = "сметка", "цяло", "всяка"            # god-questions.csv: by, mode
ANALYTIC, YEARLY = "аналитичност", "всяка година"
HEAD, FIRST = 8, 9                                    # a form's row of column numbers, and its first row
ASSETS = {"6141": "02141", "6241": "02241", "6231": "6231"}        # a finer row of form 8 ← the accounts chosen for
BASE = ("1", "2", "3", "5", "6", "8", "9", "10", "12", "13")       # form 8's columns that are not a sum


# ----------------------------------------------------------------------------- the year's table
def load(year, folder=None):
    """The table of a year's forms, or of the last year that has one: {"year", "set": the forms of the set, "forms":
    {form: {"title", "columns", "rows"}}, "rows": {code: row}, "rules", "questions"}."""
    d = folder or ST._data_dir()
    have = sorted(int(m.group(1)) for f in os.listdir(d) if (m := re.fullmatch(r"god-(\d{4})\.csv", f)))
    use = max((y for y in have if y <= year), default=None)
    if use is None:
        raise E.InputError(f"ГОД за {year} г. не се прави: формите на НСИ в плъгина са от {have[0]} г. нататък")
    out = {"year": use, "set": [], "forms": {}, "rows": {}, "rules": ST.read_csv(os.path.join(d, "god-map.csv")),
           "questions": ST.read_csv(os.path.join(d, "god-questions.csv"))}
    for r in ST.read_csv(os.path.join(d, f"god-{use}.csv")):
        if r["kind"] == "form":
            out["set"].append(r)
        elif r["kind"] == "title":
            out["forms"][r["form"]] = {"title": r["text"].replace(str(use), str(year)), "columns": [], "rows": []}
        elif r["kind"] == "column":
            out["forms"][r["form"]]["columns"].append(r)
        else:
            out["forms"][r["form"]]["rows"].append(r)
            if r["code"]:
                out["rows"][r["code"]] = r
    return out


def terms(formula):
    """(is it „max“ — nothing below zero, [(sign, a code or a column)]) of a formula of the table."""
    top = formula.startswith("max ")
    found = re.findall(r"([+-]?)(\d+)", formula[4:] if top else formula)
    return top, [(-1 if sign == "-" else 1, code) for sign, code in found]


def by_accounts(accounts):
    """„сметка 501“, „сметки 206, 2416“, or nothing."""
    found = list(dict.fromkeys(accounts))
    return f"сметк{'и' if len(found) > 1 else 'а'} {', '.join(found)}" if found else ""


def gate(model):
    """Refuses what a ГОД cannot start from (annual.gate)."""
    annual.gate(model, "ГОД")


# ----------------------------------------------------------------------------- the figures
class God:
    """The forms of a model: cells {(code, column): cell}, the accounts behind the finer rows (groups) and what is asked.

    A cell: {"kind", "value": thousands or None, "state", "why"} — kind: „ours“, „sum“ (over codes, „formula“), „across“
    (over the columns of its row, „formula“), „opening“ (the cash at the start of the year before), „split“ (the accounts
    chosen for it in a group; „exact“, „of“), „given“ (an amount that can be typed over), „empty“, „crossed“."""

    def __init__(self, model, data_folder=None):
        self.model, self.year = model, model["end"].year
        self.table = load(self.year, data_folder)
        self.rows = self.table["rows"]
        own = (model["client"].get("annual") or {}).get(annual.GOD) or {}
        years = own.get("years") or {}
        self.answers = (years.get(str(self.year)) or {}).get("answers") or {}
        last = years.get(str(self.year - 1)) or {}
        self.before, self.was_leva = last.get("values") or {}, last.get("currency") == "BGN" != model["currency"]
        if self.was_leva:                                       # the ГОД of 2025 is in leva, that of 2026 in euro
            self.before = {code: rounding.half_up(Decimal(v) / R.RATE) for code, v in self.before.items()}
        self.kept, self.kept_why = (CONFIRM, f"от ГОД за {self.year - 1} г., превалутирано") if self.was_leva else (
            SURE, f"от ГОД за {self.year - 1} г.")
        self.own_rules = [dict(r, own=True) for r in own.get("rules") or []]
        self.calc, self.missing = {}, {}
        self._separate()
        self.forms = [f for f in SHEETS if f in ("4", "5") or f in self.calc]
        self.ours = self._ours()
        self.cells, self.groups = {}, []
        self._whole_rows()
        self._refuse_wrong()
        self._by_account()
        self._amounts()
        self._assets()
        self.asked = self._asked()

    # -- from our reports ------------------------------------------------------------
    def _separate(self):
        """The ОСК, the ОПП and the справка за ДА, each when the accountant checked it and its figures still hold."""
        for form, part in SEPARATE.items():
            known = bool(CH.record_of(self.model["client"], self.model["end"], part))
            if form != "8" and not self.model["files"]["хронология"]:
                self.missing[form] = (None, f"{CH.NAMES[part]} иска хронологията за годината")
                continue
            module = importlib.import_module(R.MODULES[part])
            calc = module.compute(self.model)
            try:
                CH.need(self.model, part, CH.cell_figures(*module.made_of(calc)))
                self.calc[form] = calc
            except E.InputError as e:
                self.missing[form] = (False if known else None, str(e))

    def _ours(self):
        """{(code, column): thousands} of the rows, and of the sums, that are ours; None where our report has nothing."""
        out = {}
        b, o = self.model["balance"], self.model["opr"]
        for form in self.forms:
            for r in self.table["forms"][form]["rows"]:
                line, due = r["line"], r["due"]
                if not line:
                    continue
                sign = -1 if r["sign"] == "-" else 1
                for col, v in self._line(form, line, due, b, o).items():
                    out[(r["code"], col)] = None if v is None else sign * int(v)
        return out

    def _line(self, form, line, due, b, o):
        """{column: thousands} of one of our lines in a form."""
        if form == "4":
            return {col: k["totals"][line] if line in k["totals"] else k["due"].get((line, due), 0) if due else
                    k["lines"].get(line, 0) for col, k in ((CUR, b["thousands"]), (PRI, b["prior_thousands"]))}
        if form == "5":
            return {col: k["values"].get(line, 0) if k else None
                    for col, k in ((CUR, o["thousands"]), (PRI, o["prior_thousands"]))}
        calc = self.calc[form]
        k = calc["k"]
        if form == "6":
            columns = [c["code"] for c in calc["columns"]][:-1]
            if line in ("1", "13"):
                return dict(calc["k_open" if line == "1" else "k_close"])
            if line == "6":
                return {c: calc["k_result"] if c == calc["result_col"] else 0 for c in columns}
            also = "7-а" if line == "7" else ""                # row 7 is shown with its dividends
            return {c: k[(line, c)] + k.get((also, c), 0) for c in columns if (line, c) in k}
        if form == "7":
            if line in ("Д", "Е"):
                return {"3": calc["k0"]} if line == "Д" else {"3": calc["k1"], "6": calc["k0"]}
            if (line, CF.IN) not in k:
                return {}
            last = calc["prior"]
            return {"1": k[(line, CF.IN)], "2": k[(line, CF.OUT)],
                    **{c: None if last is None else rounding.thousands(last.get((line, d), ZERO))
                       for c, d in (("4", CF.IN), ("5", CF.OUT))}}
        return {c: k[(line, c)] for c in BASE if (line, c) in k}

    def columns(self, form):
        return self.table["forms"][form]["columns"]

    def _whole_rows(self):
        """The cells of the rows that are ours and of the sums."""
        for form in self.forms:
            for r in self.table["forms"][form]["rows"]:
                code = r["code"]
                for c in self.columns(form) if code and r["kind"] != "fine" else ():
                    col, across = c["code"], c["formula"]
                    if r["kind"] == "ifrs":
                        cell = {"kind": "empty", "value": None, "why": "само по МСС"}
                    elif form == "7" and r["line"] in ("Д", "Е"):
                        cell = ({"kind": "opening", "why": "каса в края − изменението"} if (r["line"], col) == ("Д", "6") else
                                {"kind": "ours", "value": self.ours[(code, col)]} if (code, col) in self.ours else
                                {"kind": "crossed", "value": None})
                    elif across:
                        cell = {"kind": "across", "formula": across}
                    elif r["kind"] == "total":
                        cell = {"kind": "sum", "formula": r["formula"]}
                    else:
                        v = self.ours.get((code, col), 0)
                        cell = {"kind": "ours", "value": v} if v is not None else self._given(code, col, None)
                    self.cells[(code, col)] = {"state": "", "why": "", **cell}

    def _given(self, code, col, propose, state=OPEN, why="", whole=None):
        """An amount the accountant answers: this year's answer, else what is proposed (None — nothing), with its state."""
        answer = self.answers.get(code) or {}
        if col in answer:
            was = (answer.get("of") or {}).get(col)
            if whole is None or was is None or was == whole:
                return {"kind": "given", "value": answer[col], "state": SURE, "why": answer.get("note") or "ваш отговор"}
            return {"kind": "given", "value": answer[col], "state": CONFIRM,
                    "why": f"отговорено е, когато целият ред беше {was}, а сега е {whole}"}
        return {"kind": "given", "value": propose, "state": state, "why": why}

    def value(self, code, col):
        """The thousands of a cell; what is empty counts as 0 in a sum, as Excel takes it."""
        cell = self.cells.get((code, col))
        if cell is None:
            return 0
        if "value" not in cell:
            if cell["kind"] == "opening":
                cell["value"] = self.value(self._code("7", "Е"), col) - self.value(self._code("7", "Г"), col)
            else:
                top, parts = terms(cell["formula"])
                v = sum(sign * (self.value(code, x) if cell["kind"] == "across" else self.value(x, col)) for sign, x in parts)
                cell["value"] = max(v, 0) if top else v
        return cell["value"] or 0

    def _code(self, form, line):
        return next(r["code"] for r in self.table["forms"][form]["rows"] if r["line"] == line)

    # -- the finer rows, by account --------------------------------------------------
    def questions(self, by_account):
        return [q for q in self.table["questions"] if (q["by"] == BY_ACCOUNT) is by_account
                and self.rows.get(q["of"], {}).get("form") in self.forms]

    def _refuse_wrong(self):
        """An answer or a rule of the client to a row there is not."""
        groups = {q["of"]: q for q in self.table["questions"] if q["by"] == BY_ACCOUNT}
        for r in self.own_rules:
            q = groups.get(r["of"])
            if q is None or r["code"] not in q["codes"].split() + [NONE] * (q["mode"] != ALL_OF_IT):
                raise E.InputError(f"annual.json: правило за {r['account']} — ред {r['code']} не е част от {r['of']}")
        for code in self.answers:
            if self.rows.get(code, {}).get("kind") not in ("fine", "line"):
                raise E.InputError(f"annual.json, {self.year} г.: код {code} не е ред, който се попълва")

    def _by_account(self):
        for q in self.questions(True):
            form, codes = self.rows[q["of"]]["form"], q["codes"].split()
            g = {"q": q, "of": q["of"], "form": form, "codes": codes, "atoms": self._atoms(q)}
            for a in g["atoms"]:
                r = self._rule(q["of"], a)
                a["code"] = r["code"] if r else NONE if q["mode"] not in (ALL_OF_IT, EACH) else ""
                a["own"], a["why"] = bool(r and r.get("own")), self._reason(r, a)
                a["state"] = OPEN if not a["code"] else SURE if a["own"] or not r else CONFIRM if r["check"] else SURE
            self.groups.append(g)
            if form != "8":                                     # the справка за ДА: _assets
                self._share(g)

    def _atoms(self, q):
        """The accounts behind a row, as its trace has them: [{account, analytic, name, "1": exact now, "2": before}]."""
        r = self.rows[q["of"]]
        if r["form"] == "8":
            return [{"account": it["account"], "analytic": it["analytic"], "how": it["how"], "kind": it["kind"],
                     "name": it["name"], CUR: it["end"] * (1 if it["kind"] == FA.VALUE else -1),
                     PRI: it["start"] * (1 if it["kind"] == FA.VALUE else -1)}
                    for it in self.calc["8"]["items"] if it["line"] == r["line"]]
        out, income = {}, r["form"] == "5"
        rows = self.model["data"]["statement" if income else "sheet"]
        shown = {x["line"] for x in self.table["forms"][r["form"]]["rows"]}
        lines, more = [], [r["line"]]
        while more:                                             # the line, and its parts that have no row of their own
            line = more.pop()
            lines.append(line)
            more += [c for c, x in rows.items() if x["parent"] == line and x["kind"] != "incl" and c not in shown]
        b, o = self.model["balance"], self.model["opr"]
        traces = ((CUR, o["current"]["trace"]),) if income else ((CUR, b["current"]["trace"]), (PRI, b["prior"]["trace"]))
        for col, trace in traces:
            for t in (t for line in lines for t in trace.get(line, [])):
                given = t.get("rule") == "разпределение"
                key = (t["account"], "" if income else t["analytic"], given)
                name = (self.model["accounts"].get(t["account"]) or {}).get("name", "") or (
                    "в началните салда на ведомостта" if t["account"] == "разлика" else "")
                a = out.setdefault(key, {"account": t["account"], "analytic": key[1], "how": "allocation" if given else "",
                                         "name": name, CUR: ZERO, PRI: ZERO})
                a[col] += t["amount"]
        atoms = [a for _, a in sorted(out.items()) if a[CUR] or a[PRI]]
        if q["level"] == ANALYTIC:
            atoms = [x for a in atoms for x in self._analytics(a, 1 if r["line"].startswith("А") else -1)]
        return atoms

    def _analytics(self, atom, sign):
        """An account the баланс takes whole, by its analytics — when they give its amount at both dates."""
        found = (self.model["accounts"].get(atom["account"]) or {}).get("analytics") or []
        if atom["analytic"] or atom["how"] or not found:
            return [atom]
        out = {}
        for x in found:
            a = out.setdefault(x["name"], dict(atom, **{"analytic": x["name"], CUR: ZERO, PRI: ZERO}))
            a[CUR] += sign * x["closing"]
            a[PRI] += sign * x["opening"]
        if any(sum((a[col] for a in out.values()), ZERO) != atom[col] for col in (CUR, PRI)):
            return [atom]
        return [a for a in out.values() if a[CUR] or a[PRI]]

    def _rule(self, of, atom):
        """The rule for an account: the client's before a typical one; then one for the analytic, one by words, the
        longest account."""
        best, key, name = None, None, f"{atom['name']} {atom['analytic']}"
        for r in self.own_rules + self.table["rules"]:
            if r["of"] != of or not atom["account"].startswith(r["account"]):
                continue
            if r.get("analytic") and not CF.same_partner(r["analytic"], atom["analytic"]):
                continue
            if r.get("words") and not self._says(r["words"], name):
                continue
            k = (bool(r.get("own")), bool(r.get("analytic")), bool(r.get("words")), len(r["account"]))
            if key is None or k > key:
                best, key = r, k
        return best

    def _says(self, words, name):
        """The one of the words a name has (at the start of a word), or — „фирма: …“ — the firm's legal form; else ""."""
        if words.startswith("фирма:"):
            firm = re.findall(r"\w+", self.model["firm"].upper())
            return next((w for w in re.findall(r"\w+", words[6:]) if w in firm), "")
        for w in words.split("|"):
            m = re.search(r"\b(?!BG)[A-Z]{2}\d{2} ?(?:[A-Z0-9]{4} ?){2,7}[A-Z0-9]{0,4}\b", name.upper()) if w == "IBAN≠BG" else None
            found = m.group() if m else "" if w == "IBAN≠BG" else ST.says(w, name)
            if found:
                return found
        return ""

    def _reason(self, r, atom):
        """Why an account goes to its row, as „Разбивки“ says it."""
        if r is None:
            return ""
        if r.get("own"):
            why = "ваш избор"
        elif r["words"]:
            said = self._says(r["words"], f"{atom['name']} {atom['analytic']}")
            why = f"фирмата е {said}" if r["words"].startswith("фирма:") else f"в името има „{said}“"
        else:
            why = f"сметка {r['account']}" if r["account"] else "всички сметки на реда"
        return why + (f": {r['note']}" if r.get("note") else "")

    def _share(self, g):
        """The thousands of a group's rows: the line's own, shared by the exact amounts of the accounts chosen for each."""
        q, of, form = g["q"], g["of"], g["form"]
        own = all(a["own"] for a in g["atoms"])
        found = {a["code"] for a in g["atoms"]} & set(g["codes"])
        g["exact"], g["k"] = {}, {}
        for col in (CUR, PRI):
            whole = self.ours.get((of, col))
            if form == "5" and col == PRI or whole is None:
                continue
            beside = sum(self.ours[(c, col)] for c, r in self.rows.items()
                         if r["of"] == of and r["kind"] == "line" and (c, col) in self.ours and not r["due"])
            exact = {c: sum((a[col] for a in g["atoms"] if a["code"] == c), ZERO) for c in g["codes"]}
            rest = sum((a[col] for a in g["atoms"]), ZERO) - sum(exact.values(), ZERO)
            k = rounding.largest_remainder([(c, x / THOUSAND) for c, x in exact.items()] + [("", rest / THOUSAND)],
                                           whole - beside)
            g["exact"][col], g["k"][col] = exact, k
        for code in g["codes"]:
            mine = [a for a in g["atoms"] if a["code"] == code]
            for col in (CUR, PRI):
                whole = self.ours.get((of, col))
                if col not in g["k"]:
                    self.cells[(code, col)] = self._last_year(code, whole)
                    continue
                state, why = SURE, by_accounts(a["account"] for a in mine if a[col])
                if any(a["state"] == CONFIRM and a[col] for a in mine):
                    state = CONFIRM
                elif not found and not own and whole and q["none"] != SURE:
                    if self.before.get(code) == 0 and q["often"] != YEARLY:
                        why = f"0, както в ГОД за {self.year - 1} г."
                    else:
                        state, why = q["none"], "предлага се 0: името на никоя сметка не го казва"
                if code in self.answers and col in self.answers[code]:
                    cell = self._given(code, col, None, whole=whole)
                else:
                    cell = {"kind": "split", "value": g["k"][col][code], "exact": g["exact"][col][code], "of": of,
                            "state": state, "why": why}
                self.cells[(code, col)] = cell

    def _last_year(self, code, whole):
        """Column 2 of a finer row of the ОПР: the exports hold no accounts for it, the ГОД of the year before does."""
        if whole == 0:
            return self._given(code, PRI, 0, SURE, "целият ред е 0", whole)
        if code in self.before:
            return self._given(code, PRI, self.before[code], self.kept, self.kept_why, whole)
        return self._given(code, PRI, None, OPEN, f"в ГОД за {self.year - 1} г. е в колона 1", whole)

    # -- the finer rows no account tells -----------------------------------------------
    def _amounts(self):
        for q in self.questions(False):
            form, codes = self.rows[q["of"]]["form"], q["codes"].split()
            for col in (CUR, PRI):
                missing = (q["of"], col) in self.ours and self.ours[(q["of"], col)] is None
                whole = None if missing else self.value(q["of"], col)
                for i, code in enumerate(codes):
                    if missing or form == "5" and col == PRI:
                        self.cells[(code, col)] = self._last_year(code, whole)
                    elif whole <= 0:
                        self.cells[(code, col)] = self._given(code, col, 0, SURE, "целият ред е 0" if not whole else
                                                              "няма печалба", whole)
                    elif len(codes) == 2:
                        self.cells[(code, col)] = self._given(code, col, *self._by_due(q["of"], col, i, whole), whole)
                    elif q["none"] == OPEN:
                        self.cells[(code, col)] = (
                            self._given(code, col, self.before[code], self.kept, self.kept_why, whole) if col == PRI and code
                            in self.before else self._given(code, col, None, OPEN, "книгите не го показват", whole))
                    else:
                        seen, why = self._seen(code, col)
                        was = self.before.get(code, 0) if col == PRI or q["often"] != YEARLY else 0
                        sure = code in self.before and not seen and (col == PRI or q["often"] != YEARLY)
                        self.cells[(code, col)] = self._given(
                            code, col, was + seen, self.kept if sure else CONFIRM,
                            why or (self.kept_why if sure else "предлага се 0: книгите не го показват"), whole)

    def _seen(self, code, col):
        """(thousands, why): what the books show of an amount that no account of its own holds."""
        if code == "05121" and col == CUR:                      # the capital paid in with an asset, not with money
            found = defaultdict(lambda: ZERO)
            for _, e in self.model["entries"]:
                for dr, kr, amount in books.pairs(e)[0]:
                    if kr.startswith("10") and dr[:1] in ("2", "3"):
                        found[dr] += amount
            total = rounding.thousands(sum(found.values(), ZERO))
            if total:
                return total, f"през годината капиталът е увеличен срещу {', '.join(sorted(found))}"
        if code == "05601":                                     # the profit of the ОПР that the баланс no longer has
            o = self.model["opr"]["thousands" if col == CUR else "prior_thousands"]
            gone = int(o["values"].get("result", 0)) - self.value("05700", col) if o else 0
            if gone > 0:
                return gone, "резултатът по ОПР е с толкова повече от този в баланса"
        return 0, ""

    def _by_due(self, of, col, i, whole):
        """The part of a „в т.ч.“ row due within (i = 0) or after one year: known when the whole liability is due so."""
        line = self.model["data"]["sheet"][self.rows[of]["line"]]["parent"]
        k = self.model["balance"]["thousands" if col == CUR else "prior_thousands"]["due"]
        within, after = k.get((line, "до"), 0), k.get((line, "над"), 0)
        if within and after:
            return None, OPEN, "задължението е и до, и над 1 година"
        return whole if bool(after) == bool(i) else 0, SURE, "целият заем е " + ("над" if after else "до") + " 1 година"

    # -- the справка за ДА ---------------------------------------------------------------
    def _assets(self):
        """The finer rows of form 8: the accounts chosen for them, with their movements by column."""
        if "8" not in self.calc:
            return
        calc = self.calc["8"]
        for code, source in ASSETS.items():
            r, chosen = self.rows[code], [a for g in self.groups for a in g["atoms"] if a["code"] == source]
            line = self.rows[r["of"]]["line"]
            state = max((a["state"] for a in chosen), key=WORSE.get, default=SURE)
            vague_only = False
            why = by_accounts(a["account"] for a in chosen)
            keys = {(a["account"], a["analytic"]) for a in chosen}
            items = [it for it in calc["items"] if it["line"] == line]
            mine = [it for it in items if (it["account"], it["analytic"]) in keys]
            vague = [a["account"] for g in self.groups if g["form"] == "8" and g["codes"] == [code] for a in g["atoms"]
                     if a["kind"] == FA.DEPR and a["code"] == NONE and not a["own"]]
            if vague and any(it["kind"] == FA.VALUE for it in mine) and not any(it["kind"] == FA.DEPR for it in mine):
                state, why = CONFIRM, f"{why}; амортизацията не е по видове ({', '.join(dict.fromkeys(vague))})"
                vague_only = True
            k = ({c: self.ours[(r["of"], c)] for c in BASE} if mine and len(mine) == len(items) else
                 self._asset_thousands(calc, line, mine, ASSETS[code] if ASSETS[code] in self.rows and code != source else ""))
            for c in self.columns("8"):
                col = c["code"]
                if c["formula"]:
                    self.cells[(code, col)] = {"kind": "across", "formula": c["formula"], "state": "", "why": ""}
                else:                                           # follows: confirmed with the accounts, not by itself
                    self.cells[(code, col)] = {**self._given(code, col, k[col], state, why, self.ours[(r["of"], col)]),
                                               "follows": not vague_only}

    def _asset_thousands(self, calc, line, items, on_balance):
        """{column: thousands} of a part of a line of the справка: the accounts' balances and movements. on_balance: the
        row of form 4 with the same accounts, whose thousands the two ends are."""
        start = {kind: sum((it["start"] for it in items if it["kind"] == kind), ZERO) for kind in (FA.VALUE, FA.DEPR)}
        end = {kind: sum((it["end"] for it in items if it["kind"] == kind), ZERO) for kind in (FA.VALUE, FA.DEPR)}
        whole = {it["account"] for it in items if it["how"] == "account"}
        parts = {(it["account"], it["analytic"]) for it in items if it["how"] != "account"}
        eur = defaultdict(lambda: ZERO)
        for m in calc["moves"]:
            by_change = m["entry"] is None and m["id"] == "салдо"         # an analytic moves by the change of its balance
            if m["line"] == line and m["column"] in FA.SIGN and (
                    (m["account"], m["partner"]) in parts if by_change else m["account"] in whole):
                eur[m["column"]] += m["amount"]
        out = {}
        for kind, first, up, down in ((FA.VALUE, "1", "2", "3"), (FA.DEPR, "8", "9", "10")):
            k0, k1 = rounding.thousands(start[kind]), rounding.thousands(end[kind])
            if on_balance and kind == FA.VALUE:
                k0, k1 = self.value(on_balance, PRI), self.value(on_balance, CUR)
            out[first] = k0
            atoms = [(c, FA.SIGN[c] * eur[c] / THOUSAND) for c in FA.MOVE_COLS[kind]]
            out.update({c: FA.SIGN[c] * v for c, v in rounding.movements(atoms, k1 - k0, up, down)[0].items()})
        return out

    # -- what is asked ----------------------------------------------------------------------
    def state(self, code):
        """The state of a row: its worst cell's."""
        return max((self.cells[(code, c["code"])]["state"] for c in self.columns(self.rows[code]["form"])), key=WORSE.get)

    def _asked(self):
        """[{"form", "codes", "text", "note", "often", "state", "cells", "group"}] — what is open or to be confirmed."""
        out = []
        for q in self.table["questions"]:
            if self.rows.get(q["of"], {}).get("form") not in self.forms:
                continue
            form, codes = self.rows[q["of"]]["form"], q["codes"].split()
            group = next((g for g in self.groups if g["q"] is q), None)
            cells = [(c, col["code"]) for c in codes for col in self.columns(form)
                     if not (form == "5" and col["code"] == PRI) and self.cells[(c, col["code"])]["state"] in (CONFIRM, OPEN)]
            states = [self.cells[x]["state"] for x in cells] + [a["state"] for a in (group or {}).get("atoms", [])
                                                                if a["state"] in (CONFIRM, OPEN)]
            if states:
                out.append({"form": form, "codes": codes, "text": q["question"], "note": q["note"], "often": q["often"],
                            "state": max(states, key=WORSE.get), "cells": cells, "group": group})
        last = f"ГОД за {self.year - 1} г."
        euro = " Там са в хил. лв., а тук — в хил. евро: разделете на 1,95583." if (
            self.year == 2026 and self.model["currency"] == "EUR") else ""
        empty = {form: [(code, col) for (code, col), c in self.cells.items() if c["state"] == OPEN and c["kind"] == "given"
                        and self.rows[code]["form"] == form and self.rows[code]["kind"] == "line"] for form in ("5", "7")}
        fine = [(code, col) for (code, col), c in self.cells.items() if col == PRI and self.rows[code]["form"] == "5"
                and self.rows[code]["kind"] == "fine" and c["state"] == OPEN]
        for form, cells, text, note in (
                ("5", empty["5"], "Какъв е ОПР за предходната година?", "Въведете го в „Отчети“, в колоната за предходната "
                 "година, и върнете ГФО отново: така го има и в него. Може и направо тук."),
                ("7", empty["7"], "Какви са паричните потоци за предходната година?", "Въведете ги в „Парични потоци“, в "
                 "жълтите клетки, и върнете отчета отново. Може и направо тук."),
                ("5", fine, f"Какви са тези суми в {last}?", f"В {last} те са в колона 1, тук влизат в колона 2.{euro}")):
            if cells:
                out.append({"form": form, "codes": list(dict.fromkeys(c for c, _ in cells)), "text": text, "note": note,
                            "often": "само първата година", "state": OPEN, "cells": cells, "group": None})
        return out

    def fine(self):
        """{code: column 1} of the finer rows that are filled in: what the ГОД of the next year has as its column 2."""
        return {code: self.value(code, CUR) for code, r in self.rows.items() if r["kind"] == "fine" and r["form"] in "45"
                and self.cells[(code, CUR)].get("value") is not None}


# ----------------------------------------------------------------------------- the workbook
NUM = '#,##0;-#,##0;"–"'
NOTHING = "— не е от тях"
PICKED = "избрано"
MISSING = "F8CBAD"                                    # orange: only the accountant can tell; yellow: proposed
SUMMED = re.compile(r"Общо|Сума на|Всичко|Собствен капитал към")
SPLIT_AT = {"form": 1, "of": 2, "text": 3, "account": 4, "name": 5, "analytic": 6, CUR: 7, PRI: 8, "pick": 9,
            "rules": 10, "why": 11, "state": 12}
SPLIT_HEAD = 4


def write(model, path, data_folder=None):
    gate(model)
    return _Writer(God(model, data_folder)).save(path)


def short(text):
    """The text of a finer row without its „в т. ч.“ and its asterisk."""
    return re.sub(r"^(в т\. ?ч\.|от тях:)\s*", "", text).rstrip("*")


class _Writer:
    """The sheets of a God. Where a figure stands: self.at[code] is its row, self.col(form, column) its column."""

    def __init__(self, calc):
        self.calc, self.model = calc, calc.model
        self.bk = bk = S.Book(calc.model, "ГОД")
        s = bk.wb.style
        look = {"valign": "center", "box": S.GRID}
        self.k, self.k_total = s(num_fmt=NUM, **look), s(num_fmt=NUM, bold=True, fill="D9D9D9", **look)
        self.k_input = s(num_fmt=NUM, fill="FFF2CC", **look)
        self.k_grey = s(num_fmt=NUM, size=9, color="7F7F7F", **look)
        self.grey, self.mid = s(size=9, color="595959", wrap=True, **look), s(size=9, halign="center", **look)
        self.crossed = s(color="7F7F7F", halign="center", **look)
        self.ifrs = s(size=9, color="7F7F7F", wrap=True, indent=2, **look)
        self.band = s(bold=True, size=12, fill="D9E1F2", **look)
        self.pick, self.pick_input = s(num_fmt="@", **look), s(num_fmt="@", fill="FFF2CC", **look)
        self.link = s(color="0563C1", underline=True, wrap=True, **look)
        self.missing = bk.wb.highlight_style(fill=MISSING, bold=True)
        names = [INDEX, ASK, *(SHEETS[f] for f in calc.forms), SPLIT]
        self.ws = {name: bk.wb.add_sheet(name) for name in names}
        self.at, self.rows = {}, {}                             # code → its row; form → [(row, r, or a block's title)]
        for form in calc.forms:
            row, block, self.rows[form] = FIRST, "", []
            for r in calc.table["forms"][form]["rows"]:
                if r["block"] != block:
                    block = r["block"]
                    self.rows[form].append((row, block))
                    row += 1
                self.rows[form].append((row, r))
                if r["code"]:
                    self.at[r["code"]] = row
                row += 1
        self.atoms = [(g, a) for g in calc.groups for a in g["atoms"]]
        for row, (_, a) in enumerate(self.atoms, SPLIT_HEAD + 1):
            a["row"] = row
        self.last = SPLIT_HEAD + max(len(self.atoms), 1)

    def save(self, path):
        for form in self.calc.forms:
            self._form(form)
        self._split()
        self._questions()
        self._index()
        self._checks()
        self._guide()
        self._lists()
        for ws in self.bk.wb.sheets:
            ws.landscape = ws.fit_width = True
        self.bk.wb.save(path)
        return path

    # -- where things stand ------------------------------------------------------------
    def col(self, form, column):
        return 3 + [c["code"] for c in self.calc.columns(form)].index(column)

    def here(self, code, column):
        """A cell's reference on its own sheet."""
        return X.ref(self.at[code], self.col(self.calc.rows[code]["form"], column))

    def there(self, code, column):
        """The same from another sheet."""
        form = self.calc.rows[code]["form"]
        return S.cell(SHEETS[form], self.at[code], self.col(form, column))

    def state_at(self, code):
        form = self.calc.rows[code]["form"]
        return S.cell(SHEETS[form], self.at[code], 3 + len(self.calc.columns(form)))

    def split_range(self, name):
        return S.col_range(SPLIT, SPLIT_AT[name], SPLIT_HEAD + 1, self.last)

    def option(self, code):
        return "" if not code else NOTHING if code == NONE else f"{code} {short(self.calc.rows[code]['text'])}"

    def unplaced(self, of):
        """A condition: an account behind the row „of“ has no row chosen."""
        return f'COUNTIFS({self.split_range("of")},"{of}",{self.split_range("pick")},"")>0'

    # -- a form ----------------------------------------------------------------------------
    def _form(self, form):
        calc, bk, ws, m = self.calc, self.bk, self.ws[SHEETS[form]], self.model
        table = calc.table["forms"][form]
        columns, numbers = table["columns"], range(3, 3 + len(table["columns"]))
        told, beside = form != "6", form in "45"
        heads = [c["text"] for c in columns] + (["Състояние"] if told else []) + ["Откъде"] + (
            ["ГФО, текуща година", "ГФО, предходна година", "Разлика"] if beside else [])
        last = 2 + len(heads)
        when = f"към {R.bg_date(m['end'])} г." if form == "4" else None
        S.header(bk, ws, table["title"], f"Справка № {form} от годишния отчет за дейността", numbers[-1], False, when)
        ws.set(6, 1, X.Link(f"#{S.q(INDEX)}!A1", "← Указател"))
        for j, h in enumerate(["Показатели", "Код"] + heads, 1):
            ws.set(HEAD - 1, j, h, bk.head)
            ws.set(HEAD, j, None, bk.num)
        ws.set(HEAD, 1, "а", bk.num)
        ws.set(HEAD, 2, "б", bk.num)
        for j, c in zip(numbers, columns):
            ws.set(HEAD, j, int(c["code"]), bk.num)
        for row, r in self.rows[form]:
            if isinstance(r, str) or r["kind"] == "head":
                style = self.band if isinstance(r, str) else bk.text_section
                for j in range(1, last + 1):
                    ws.set(row, j, None, style)
                ws.set(row, 1, r if isinstance(r, str) else r["text"], style)
                continue
            total = r["kind"] == "total" and bool(SUMMED.match(r["text"]))
            part = r["of"] or r["kind"] == "fine"
            ws.set(row, 1, r["text"], self.ifrs if r["kind"] == "ifrs" else bk.text_total if total else
                   bk.text_part if part else bk.text)
            ws.set(row, 2, r["code"], bk.code_total if total else bk.code)
            for j, c in zip(numbers, columns):
                self._cell(ws, row, j, r["code"], c["code"], self.k_total if total else self.k)
            if told:
                self._state(ws, row, 3 + len(columns), r)
            ws.set(row, last if not beside else last - 3, self._why(r), self.grey)
            if beside:
                self._beside(ws, row, last, r)
        first, end = FIRST, self.rows[form][-1][0]
        if told:
            j = 3 + len(columns)
            for text, style in ((OPEN, self.missing), (CONFIRM, bk.warn), (FILLED, bk.good)):
                ws.highlight(f"{X.ref(first, j)}:{X.ref(end, j)}", f'{X.ref(first, j)}="{text}"', style)
        if beside:
            ws.highlight(f"{X.ref(first, last)}:{X.ref(end, last)}", f"{X.ref(first, last)}<>0", bk.bad)
        ws.widths.update({1: 62 if form != "6" else 50, 2: 8, **{j: 13 if beside else 11.5 for j in numbers}})
        if told:
            ws.widths[3 + len(columns)] = 12
        ws.widths[last if not beside else last - 3] = 46 if told else 12
        if beside:
            ws.widths.update({last - 2: 12, last - 1: 12, last: 10})
        ws.freeze = X.ref(FIRST, 3)
        ws.number_text = [f"B{first}:B{end}"]

    def _cell(self, ws, row, j, code, column, style):
        cell, v = self.calc.cells[(code, column)], self.calc.value(code, column)
        kind = cell["kind"]
        if kind == "empty":
            ws.set(row, j, None, self.bk.empty)
        elif kind == "crossed":
            ws.set(row, j, "х", self.crossed)
        elif kind == "ours":
            ws.set(row, j, v, style)
        elif kind == "sum" or kind == "across":
            top, parts = terms(cell["formula"])
            refs = "".join(("-" if sign < 0 else "+" if i else "") + self.here(
                *((x, column) if kind == "sum" else (code, x))) for i, (sign, x) in enumerate(parts))
            ws.set(row, j, X.Formula(f"MAX({refs},0)" if top else refs, v), style)
        elif kind == "opening":                                 # with last year's flows missing it says nothing yet
            flows = [self.here(c, x) for c, r in self.calc.rows.items() for x in ("4", "5")
                     if r["form"] == "7" and self.calc.cells.get((c, x), {}).get("state") == OPEN]
            sums = f"{self.here(self.calc._code('7', 'Е'), column)}-{self.here(self.calc._code('7', 'Г'), column)}"
            ws.set(row, j, X.Formula(f'IF({flows[0]}="","",{sums})', "") if flows else X.Formula(sums, v), style)
        elif kind == "split":
            exact = (f'SUMIFS({self.split_range(column)},{self.split_range("of")},"{cell["of"]}",'
                     f'{self.split_range("pick")},"{code}*")')
            ws.set(row, j, S.k_cell(exact, cell["exact"], v), self.k_input if cell["state"] == CONFIRM else style)
        else:
            asked = cell["state"] in (CONFIRM, OPEN)
            ws.set(row, j, cell["value"], self.k_input if asked else style)
            if cell["state"] == OPEN:
                at = X.ref(row, j)
                ws.highlight(at, f'{at}=""', self.missing)
                ws.highlight(at, f'{at}<>""', self.bk.good)

    def _state(self, ws, row, j, r):
        """„липсва“ goes away by itself: when the cell is filled in, or every account has its row."""
        calc, code = self.calc, r["code"]
        cells = [(X.ref(row, self.col(r["form"], c["code"])), calc.cells[(code, c["code"])]) for c in calc.columns(r["form"])]
        empty = [ref for ref, c in cells if c["state"] == OPEN]
        rest = max((c["state"] for _, c in cells if c["state"] != OPEN and (c["why"] or c["state"] == CONFIRM)),
                   key=WORSE.get, default="")
        group = next((g for g in calc.groups if g["of"] == code and r["form"] != "8"
                      and any(a["state"] == OPEN for a in g["atoms"])), None)
        if empty:
            blank = ",".join(f'{x}=""' for x in empty)
            blank = f"OR({blank})" if len(empty) > 1 else blank
            v = X.Formula(f'IF({blank},"{OPEN}","{CONFIRM if rest == CONFIRM else FILLED}")', OPEN)
        elif group:
            v = X.Formula(f'IF({self.unplaced(code)},"{OPEN}","{FILLED}")', OPEN)
        else:
            v = rest or None
        ws.set(row, j, v, self.mid)

    def _why(self, r):
        """What a figure comes from: our line, the accounts, or what is asked."""
        calc, code = self.calc, r["code"]
        if r["kind"] == "ifrs":
            return "само по МСС"
        texts = {}
        for c in calc.columns(r["form"]):
            cell = calc.cells[(code, c["code"])]
            if cell["why"] and cell["state"]:
                texts.setdefault(cell["why"], []).append(c["code"])
        if len(texts) == 1:
            return next(iter(texts))
        if texts:
            return "; ".join(f"кол. {', '.join(cols)}: {text}" for text, cols in texts.items())
        report = {"6": "ОСК, ред ", "7": "ОПП, ред "}.get(r["form"], "")
        return report + r["line"] + (f" {r['due']} 1 г." if r["due"] else "") if r["line"] and r["kind"] == "line" else None

    def _beside(self, ws, row, last, r):
        """The checked ГФО's own figure beside a form's, and how far they are."""
        parts = []
        for j, column in ((last - 2, CUR), (last - 1, PRI)):
            v = self.calc.ours.get((r["code"], column))
            ws.set(row, j, v, self.k_grey)
            if v is not None:
                parts.append((f"ABS({self.here(r['code'], column)}-{X.ref(row, j)})",
                              abs(self.calc.value(r["code"], column) - v)))
        ws.set(row, last, X.Formula("+".join(f for f, _ in parts), sum(d for _, d in parts)) if parts else None, self.k_grey)

    # -- the accounts behind the finer rows ----------------------------------------------------
    def _split(self):
        calc, bk, ws, m = self.calc, self.bk, self.ws[SPLIT], self.model
        ws.set(1, 1, "Сметките зад редовете, които НСИ иска по-подробно", bk.bold)
        ws.set(2, 1, "„Към кой ред“ е с падащ списък: изберете друг ред и справките 4 и 5 се преизчисляват (справка 8 — след "
               "като върнете книгата). Оранжево: изберете вие. Жълто: предложено е. Един избор важи и за следващите години.",
               bk.note)
        cur = "EUR" if m["currency"] == "EUR" else "лв."
        heads = {"form": "Справка", "of": "Ред", "text": "Наименование на реда", "account": "Сметка", "name": "Име на сметката",
                 "analytic": "Аналитичност", CUR: f"{calc.year} г. ({cur})", PRI: f"{calc.year - 1} г. ({cur})",
                 "pick": "Към кой ред", "rules": "По правилата", "why": "Защо", "state": "Състояние"}
        for name, j in SPLIT_AT.items():
            ws.set(SPLIT_HEAD, j, heads[name], bk.list_head)
        for g, a in self.atoms:
            row, option = a["row"], self.option(a["code"])
            pick, rules = (X.ref(row, SPLIT_AT[x]) for x in ("pick", "rules"))
            money = bk.money
            for name, v, style in (
                    ("form", g["form"], bk.grey), ("of", g["of"], bk.grey), ("text", calc.rows[g["of"]]["text"], bk.grey),
                    ("account", a["account"], bk.bold), ("name", a["name"] or None, bk.plain),
                    ("analytic", a["analytic"] or None, bk.plain), (CUR, a[CUR], money),
                    (PRI, None if g["form"] == "5" else a[PRI], money), ("pick", option or None,
                                                                                    self.pick if a["state"] == SURE else self.pick_input),
                    ("rules", option or None, bk.grey), ("why", a["why"] or None, bk.grey),
                    ("state", X.Formula(f'IF({pick}="","{OPEN}",IF({pick}={rules},"{a["state"] if option else PICKED}",'
                                        f'"{PICKED}"))', a["state"]), bk.plain)):
                ws.set(row, SPLIT_AT[name], v, style)
        first, end = SPLIT_HEAD + 1, self.last
        for g in calc.groups:
            if g["atoms"]:
                ws.choice_from(g["atoms"][0]["row"], SPLIT_AT["pick"], g["atoms"][-1]["row"], f"Rows_{g['of']}")
        pick, state, rules = (X.col_letter(SPLIT_AT[x]) for x in ("pick", "state", "rules"))
        if self.atoms:
            ws.highlight(f"{pick}{first}:{pick}{end}", f'{pick}{first}=""', self.missing)
            ws.highlight(f"{pick}{first}:{pick}{end}", f"{pick}{first}<>{rules}{first}", bk.good)
            for text, style in ((OPEN, self.missing), (CONFIRM, bk.warn), (PICKED, bk.good)):
                ws.highlight(f"{state}{first}:{state}{end}", f'{state}{first}="{text}"', style)
        ws.widths.update(dict(zip(range(1, 13), (9, 8, 34, 9, 34, 30, 15, 15, 48, 30, 62, 12))))
        ws.freeze, ws.filter = X.ref(first, 5), (SPLIT_HEAD, 1, 12)
        ws.number_text = [f"A{first}:D{end}"]

    # -- the questions ----------------------------------------------------------------------------
    def _questions(self):
        bk, ws = self.bk, self.ws[ASK]
        ws.set(1, 1, "Какво да се попълни или потвърди", bk.bold)
        ws.set(2, 1, "Щракнете „Къде“ и отговорете там. Оранжево: липсва и само вие го знаете. Жълто: плъгинът предлага, вие "
               "потвърждавате — ако го оставите, както е, се приема. После върнете книгата на Claude.", bk.note)
        for j, h in enumerate(("№", "Справка", "Код", "Въпрос", "Какво показват книгите", "Къде", "Колко често", "Състояние"), 1):
            ws.set(4, j, h, bk.list_head)
        row = 5
        for n, x in enumerate(self.calc.asked, 1):
            place, state = self._answer(x)
            for j, v, style in ((1, n, self.mid), (2, x["form"], self.mid), (3, codes_text(x["codes"]), self.grey),
                                (4, " ".join(t for t in (x["text"], x["note"]) if t), bk.text), (5, self._shown(x), self.grey),
                                (6, place, self.link), (7, x["often"], self.grey), (8, state, self.mid)):
                ws.set(row, j, v, style)
            row += 1
        if row == 5:
            ws.set(5, 1, "Няма: всичко е от книгите и от предишните ви отговори.", bk.plain)
        else:
            for text, style in ((OPEN, self.missing), (CONFIRM, bk.warn), (FILLED, bk.good)):
                ws.highlight(f"H5:H{row - 1}", f'H5="{text}"', style)
        ws.widths.update(dict(zip(range(1, 9), (5, 9, 15, 62, 52, 22, 20, 12))))
        ws.freeze = "A5"
        ws.number_text = [f"B5:C{max(5, row - 1)}"]

    def _answer(self, x):
        """(the link to where a question is answered, its state)."""
        group = x["group"]
        if group:
            waiting = [a for a in group["atoms"] if a["state"] in (CONFIRM, OPEN)] or group["atoms"]
            at = X.ref(waiting[0]["row"], SPLIT_AT["pick"]) if waiting else ""
            if any(a["state"] == OPEN for a in group["atoms"]):
                rest = CONFIRM if any(a["state"] == CONFIRM for a in group["atoms"]) else FILLED
                state = X.Formula(f'IF({self.unplaced(group["of"])},"{OPEN}","{rest}")', OPEN)
            else:
                state = x["state"]
            if at:
                return X.Link(f"#{S.q(SPLIT)}!{at}", f"{SPLIT}, ред {waiting[0]['row']}"), state
        code, column = x["cells"][0]
        sheet = SHEETS[x["form"]]
        states = [self.state_at(c) for c in x["codes"]]
        if x["state"] != OPEN:
            state = x["state"]
        elif len(states) == 1:
            state = X.Formula(states[0], OPEN)
        else:
            state = X.Formula("IF(OR(" + ",".join(f'{s}="{OPEN}"' for s in states) + f'),"{OPEN}","{FILLED}")', OPEN)
        return X.Link(f"#{S.q(sheet)}!{self.here(code, column)}", f"{sheet}, {self.here(code, column)}"), state

    def _shown(self, x):
        """What the books have on it: the accounts that wait, each with the row proposed, or the amount of the whole row and
        what is proposed of it."""
        if x["group"]:
            waiting = [a for a in x["group"]["atoms"] if a["state"] in (CONFIRM, OPEN)]
            if waiting:
                return CH.some([f"{a['account']} {a['analytic'] or a['name']}: {S.fmt(a[CUR] or a[PRI])} → {a['code'] or '?'}"
                                for a in waiting], 5)
        calc = self.calc
        rows = list(dict.fromkeys(calc.rows[c]["of"] for c in x["codes"] if calc.rows[c]["kind"] == "fine"))
        if len(rows) > 1 or not rows:
            return None
        seen = dict.fromkeys(calc.cells[k]["why"] for k in x["cells"] if calc.cells[k]["value"])
        both = x["form"] == "4"
        said = [f"целият ред {rows[0]}: {calc.value(rows[0], CUR)}" + (f" / {calc.value(rows[0], PRI)}" if both else "") + " хил."]
        if x["state"] == CONFIRM and len(x["codes"]) == 1:
            said.append(f"предлага се {calc.value(x['codes'][0], CUR)}" + (
                f" / {calc.value(x['codes'][0], PRI)}" if both else ""))
        return "; ".join([*said, *seen])

    # -- the index of the set ------------------------------------------------------------------------
    def _index(self):
        calc, bk, ws, m = self.calc, self.bk, self.ws[INDEX], self.model
        ws.set(1, 1, f"ГОДИШЕН ОТЧЕТ ЗА ДЕЙНОСТТА ЗА {calc.year} Г.", bk.title)
        ws.merge(1, 1, 1, 6)
        ws.set(2, 1, f"на {m['firm']}" + (f", ЕИК {m['eik']}" if m["eik"] else ""), bk.firm)
        ws.merge(2, 1, 2, 6)
        ws.set(3, 1, f"от ГФО, прегледан от счетоводителя {CH.on(CH.record_of(m['client'], m['end']))}; сумите са в "
               f"{S.units(m, False)}", bk.sub)
        ws.merge(3, 1, 3, 6)
        if calc.table["year"] != calc.year:
            ws.set(4, 1, self._trial(), bk.wb.style(bold=True, color="9C0006", halign="center"))
            ws.merge(4, 1, 4, 6)
        for j, h in enumerate(("№", "Справка", "Кой я подава", "Липсват", "За потвърждение", "Бележка"), 1):
            ws.set(6, j, h, bk.list_head)
        row = 7
        for f in calc.table["set"]:
            form = f["form"]
            here = form in calc.forms
            title = X.Link(f"#{S.q(SHEETS[form])}!A1", f["text"]) if here else f["text"]
            note = ("в книгата" if here else calc.missing[form][1] if form in calc.missing else "засега се попълва без плъгина")
            ws.set(row, 1, int(form), self.mid)
            ws.set(row, 2, title, self.link if here else bk.text)
            ws.set(row, 3, f["of"], self.grey)
            for j, state in ((4, OPEN), (5, CONFIRM)):
                if here and form != "6":
                    c = 3 + len(calc.columns(form))
                    found = S.col_range(SHEETS[form], c, FIRST, self.rows[form][-1][0])
                    n = sum(1 for _, r in self.rows[form] if not isinstance(r, str) and r["code"] and self._first_state(r) == state)
                    ws.set(row, j, X.Formula(f'COUNTIF({found},"{state}")', n), self.k)
                else:
                    ws.set(row, j, None, self.k)
            ws.set(row, 6, note, self.grey)
            row += 1
        ws.highlight(f"D7:D{row - 1}", "D7>0", self.missing)
        ws.highlight(f"E7:E{row - 1}", "E7>0", bk.warn)
        for text, style in (("Оранжево — липсва: само счетоводителят го знае.", bk.wb.style(fill=MISSING)),
                            ("Жълто — предложено от плъгина: потвърждава се или се сменя.", bk.wb.style(fill="FFF2CC")),
                            ("Без цвят — от прегледания ГФО или сигурно по сметката.", bk.plain)):
            row += 1
            ws.set(row, 2, text, style)
        ws.widths.update(dict(zip(range(1, 7), (6, 66, 44, 11, 15, 60))))
        ws.freeze = "A7"

    def _first_state(self, r):
        """A row's state when the workbook is made, as _state writes it."""
        state = self.calc.state(r["code"])
        waits = any(a["state"] == OPEN for g in self.calc.groups if g["of"] == r["code"] and r["form"] != "8" for a in g["atoms"])
        return OPEN if waits else state

    def _trial(self):
        return (f"Формите са от комплекта за {self.calc.table['year']} г.: НСИ обявява тези за {self.calc.year} г. в началото на "
                "следващата година. Книгата е само за проба.")

    # -- the checks ----------------------------------------------------------------------------------------
    def _checks(self):
        calc, m = self.calc, self.model
        v, at = calc.value, self.there
        out = []

        def equal(what, pairs, how):
            """pairs: [(a formula, its value, another, its value)] — a check that all are the same."""
            if pairs:
                test = ",".join(f"{a}={b}" for a, _, b, _ in pairs)
                out.append((what, f'IF({f"AND({test})" if len(pairs) > 1 else test},"{S.OK}","{S.BAD}")',
                            all(x == y for _, x, _, y in pairs), how))
        both = (CUR, PRI)
        for form, name in (("4", "баланса"), ("5", "ОПР")):
            j = 5 + len(calc.columns(form)) + 2
            found = S.col_range(SHEETS[form], j, FIRST, self.rows[form][-1][0])
            ours = [k for k in calc.ours if calc.rows[k[0]]["form"] == form and calc.ours[k] is not None]
            out.append((f"Справка {form}: числата и сборовете са на прегледания ГФО", f'IF(SUM({found})=0,"{S.OK}","{S.BAD}")',
                        all(v(*k) == calc.ours[k] for k in ours), f"колоната „Разлика“ срещу {name} е нула на всеки ред"))
        equal("Справка 4: сумата на актива = сумата на пасива",
              [(at("04500", c), v("04500", c), at("08500", c), v("08500", c)) for c in both], "04500 = 08500, двете години")
        result = [c for c in both if calc.ours.get(("10500", c)) is not None]
        equal("Печалбата в справка 4 = резултата в справка 5",
              [(at("05600", c), v("05600", c), f"{at('14400', c)}-{at('19200', c)}", v("14400", c) - v("19200", c))
               for c in result], "05600 = 14400 − 19200")
        wholes = [r for r in calc.rows.values() if r["kind"] == "line" and r["formula"] and r["form"] in calc.forms]
        for r in wholes:
            parts = [x for _, x in terms(r["formula"])[1]]
            equal(f"Ред {r['code']} = сбора на частите му", [
                ("+".join(at(p, c) for p in parts), sum(v(p, c) for p in parts), at(r["code"], c), v(r["code"], c)) for c in both],
                f"{r['formula'].replace('+', ' + ')} = {r['code']}: всяка сметка има ред в „{SPLIT}“" if r["code"] != "07110" else
                f"{r['formula'].replace('+', ' + ')} = {r['code']}")
        typed = [(code, c) for (code, c), cell in calc.cells.items() if cell["kind"] == "given" and calc.rows[code]["form"] in "45"
                 and calc.rows[code]["kind"] == "fine" and (code != "05601" and code[:3] != "071")]
        if typed:
            pairs = [(at(*k), v(*k), at(calc.rows[k[0]]["of"], k[1]), v(calc.rows[k[0]]["of"], k[1])) for k in typed]
            out.append(("Въведените части не са повече от целия ред",
                        "IF(AND(" + ",".join(f"ABS({a})<=ABS({b})" for a, _, b, _ in pairs) + f'),"{S.OK}","{S.BAD}")',
                        all(abs(x) <= abs(y) for _, x, _, y in pairs), "„в т. ч.“ редовете, които се попълват на ръка"))
        self._separate_checks(equal)
        S.checks_sheet(self.bk, out, self._remarks(), self._headline())
        m["reports"]["ГОД"]["questions"] = [
            f"  въпрос ({x['state']}): {x['text']} [{codes_text(x['codes'])}]" + (f" — {shown}" if (shown := self._shown(x)) else "")
            for x in calc.asked]                                # said, not kept in the history: they name accounts and amounts

    def _separate_checks(self, equal):
        """The forms 6, 7 and 8 against forms 4 and 5."""
        calc, v, at = self.calc, self.calc.value, self.there
        line4 = {r["line"]: r["code"] for r in calc.table["forms"]["4"]["rows"] if r["line"] and not r["due"]}
        if "6" in calc.forms:
            columns = [(c["code"], line4[c["source"]]) for c in calc.calc["6"]["columns"][:-1]]
            opening, closing = calc._code("6", "1"), calc._code("6", "13")
            for what, code, c in (("в началото", opening, PRI), ("в края", closing, CUR)):
                equal(f"Справка 6: салдото {what} = собствения капитал в справка 4", [
                    (at(code, col), v(code, col), at(x, c), v(x, c)) for col, x in columns], f"код {code}, по колони")
            result, col = calc._code("6", "6"), calc.calc["6"]["result_col"]
            equal("Справка 6: финансовият резултат = резултата в справка 5", [
                (at(result, col), v(result, col), f"{at('14400', CUR)}-{at('19200', CUR)}", v("14400", CUR) - v("19200", CUR))],
                f"{result}, колона {col} = 14400 − 19200")
        if "7" in calc.forms:
            start, end, change = (calc._code("7", x) for x in "ДЕГ")
            equal("Справка 7: паричните средства = справка 4", [
                (at(start, "3"), v(start, "3"), at("03400", PRI), v("03400", PRI)),
                (at(end, "3"), v(end, "3"), at("03400", CUR), v("03400", CUR)),
                (at(change, "3"), v(change, "3"), f"{at(end, '3')}-{at(start, '3')}", v(end, "3") - v(start, "3"))],
                f"{start} и {end} = 03400; {change} е разликата им")
        if "8" in calc.forms:
            rows = [(r["code"], line4[r["line"]]) for r in calc.table["forms"]["8"]["rows"] if r["line"] in line4]
            equal("Справка 8: балансовата стойност в края = справка 4", [
                (at(code, "15"), v(code, "15"), at(x, CUR), v(x, CUR)) for code, x in rows], "колона 15, по редове")
            equal("Справка 8: в началото, отчетна стойност без амортизация = справка 4, предходна година", [
                (f"{at(code, '1')}-{at(code, '8')}", v(code, "1") - v(code, "8"), at(x, PRI), v(x, PRI)) for code, x in rows],
                "колона 1 − колона 8, по редове")

    def _count(self, state):
        return sum(1 for form in self.calc.forms if form != "6" for _, r in self.rows[form]
                   if not isinstance(r, str) and r["code"] and self._first_state(r) == state)

    def _remarks(self):
        calc, m, out = self.calc, self.model, []

        def add(group, text, ok=None):
            out.append({"group": group, "ok": ok, "text": text})
        if calc.table["year"] != calc.year:
            add("формите", self._trial())
        n, c = self._count(OPEN), self._count(CONFIRM)
        if n or c:
            add("за попълване", f"редове, които липсват: {n}; за потвърждение: {c} — листът „{ASK}“")
        for form, (stale, why) in calc.missing.items():
            add(f"справка {form}", f"не е в книгата: {why}", False if stale is False else None)
        rents = [t["account"] for t in m["opr"]["current"]["trace"].get("П-4", [])
                 if t["account"].startswith("704") and t["amount"]]
        if rents:
            add("наеми", f"сметка {', '.join(dict.fromkeys(rents))} е в „Други приходи“ (П-4) на ГФО, а НСИ има наемите в услугите "
                "(15132 е част от 15130) — ако са приход от дейността, редът се сменя в ГФО")
        return out

    def _headline(self):
        calc = self.calc
        codes = {state: [codes_text(x["codes"]) for x in calc.asked if x["state"] == state] for state in (OPEN, CONFIRM)}
        return [f"ГОД за {calc.year} г.: справки {', '.join(calc.forms)}; " + ("; ".join(
            f"{what} {len(codes[state])} ({', '.join(codes[state])})" for state, what in (
                (OPEN, "въпроси без отговор:"), (CONFIRM, "за потвърждение:")) if codes[state]) or "без въпроси")]

    # -- the guide and the lists -------------------------------------------------------------------------------
    def _guide(self):
        bk, calc = self.bk, self.calc
        S.guide(bk, [
            (f"{self.model['firm']} — годишен отчет за дейността за {calc.year} г.", bk.title),
            "Справките са по формите на НСИ, с техните кодове и ред. Числата са на ГФО, който прегледахте: в хиляди, без ново "
            "закръгляване. Книгата помага да се попълни отчетът в системата на НСИ; тя не се подава.",
            "",
            ("Как се работи", bk.bold),
            f"1. Започнете от „{ASK}“: всеки въпрос води до клетката, в която се отговаря.",
            f"2. „{SPLIT}“: всяка сметка зад ред, който НСИ иска по-подробно. Изберете реда от списъка; справките се "
            "преизчисляват. Изборът се помни за клиента.",
            "3. Оранжева клетка в справка: попълнете я (цели хиляди). Жълта: предложена е; сменете я или я оставете, ако е вярна.",
            "4. Върнете книгата на Claude. Отговорите се записват за клиента, ГОД се прави отново с тях и догодина не се питат, "
            "освен ако нещо се е сменило.",
            "",
            ("Какво не се сменя тук", bk.bold),
            "• Числата без цвят са на ГФО. Ако някое не е вярно, сменя се в книгите или в „Отчети“, ГФО се връща отново и ГОД се "
            "прави от него.",
            "• В справки 4 и 5 колоните „ГФО“ показват същия ред в прегледания отчет, а „Разлика“ е нула, докато са еднакви.",
            f"• „{S.CHECKS}“ са формули: ✗ значи, че нещо не се засича.",
            "",
            ("Кои справки са вътре", bk.bold),
            "Справки 4 и 5 са винаги. Справки 6, 7 и 8 влизат, когато счетоводителят е прегледал и върнал ОСК, ОПП и справката за "
            f"ДА. Останалите от комплекта са изброени в „{INDEX}“; плъгинът още не ги прави.",
            "Редовете „само за предприятията, прилагащи МСС“ са оставени празни.",
        ])

    def _lists(self):
        """The options of the drop-downs, a column for each row that has parts."""
        ws, j = self.bk.wb.add_sheet(S.LISTS), 0
        for j, g in enumerate((g for g in self.calc.groups if g["atoms"]), 1):
            options = [self.option(c) for c in g["codes"] + [NONE] * (g["q"]["mode"] != ALL_OF_IT)]
            ws.set(1, j, f"Ред {g['of']}", self.bk.list_head)
            for i, text in enumerate(options, 2):
                ws.set(i, j, text)
            self.bk.wb.define(f"Rows_{g['of']}", S.col_range(S.LISTS, j, 2, 1 + len(options)))
            ws.widths[j] = 46
        if not j:
            ws.set(1, 1, "Няма: никоя сметка не е зад ред с части.", self.bk.plain)
        ws.freeze = "A2"


def codes_text(codes):
    """„03411–03424“, „15131, 15132“: the codes of a question, short."""
    return ", ".join(codes) if len(codes) < 4 else f"{codes[0]}–{codes[-1]}"


# ----------------------------------------------------------------------------- the workbook the accountant gives back
def give_back(a, root, eik, model, back):
    """report.py --checked "ГОД … .xlsx": the accountant's answers in it — shown, and with --save kept for the client
    (annual.json). A proposal left as it is counts as confirmed. → 0, or 1 when an answer waits for --save or something
    in the workbook is not taken."""
    import report_log as LOG
    import returned as RT
    gate(model)
    own = annual.load(root, eik)
    model["client"]["annual"] = own
    before = God(model)
    cells, then = _forms_of(before, back, RT)
    rules, amounts, kept, refused, old, cleared = [], {}, [], [], [], []
    picked = _picks_of(before, back)
    for g in before.groups:
        for atom in g["atoms"]:
            text, where = next(iter(picked[(g["of"], atom["account"], RT._norm(atom["analytic"]))][:1]), (None, ""))
            del picked[(g["of"], atom["account"], RT._norm(atom["analytic"]))][:1]
            code = _code_of(text, g)
            who = f"{atom['account']} {atom['analytic'] or atom['name']}"
            if not text:                                        # the row is not there, or still waits
                cleared += [f"{who} — {short_code(before, atom['code'])}"] if text == "" and atom["code"] else []
                continue
            if code is None:
                refused.append(f"{where}: {who} — „{text}“ не е ред от списъка")
            elif code != atom["code"] or atom["state"] == CONFIRM:
                rules.append({"of": g["of"], "account": atom["account"], "analytic": atom["analytic"], "code": code, "note": ""})
                (kept if code == atom["code"] else rules[-1].setdefault("said", [])).append(f"{who} → {short_code(before, code)}")
    wholes = {c: q["of"] for q in before.table["questions"] for c in q["codes"].split()}
    said = []
    for key, cell in before.cells.items():
        if key not in cells:
            continue
        code, col = key
        (v, where, typed), base = cells[key], cell.get("value")
        n = _thousands_of(v, RT)
        name = f"{where}: код {code}, колона {col}"
        if cell["kind"] in ("ours", "empty"):
            if isinstance(n, str) or (n or 0) != (base or 0):
                if key in then and (then[key] or 0) == (n or 0):
                    old.append(f"код {code}, колона {col}: {n or 0} → {base}")
                else:
                    refused.append(f"{name} — {RT._plain(v) or 'празно'} вместо {base if base is not None else 'празно'}: " + (
                        "числото е на прегледания отчет и се сменя там" if cell["kind"] == "ours" else "редът е само по МСС"))
            continue
        proposed = cell["kind"] == "split" and not any(x["code"] == code for g in before.groups for x in g["atoms"])
        if cell["kind"] in ("given", "split") and typed:         # a formula there: the workbook is from before an answer
            whole = cells.get((wholes.get(code), col), (None,))[0]
            whole = whole if isinstance(whole, (int, float)) and not isinstance(whole, bool) else None
            if n is None:
                continue
            if isinstance(n, str):
                refused.append(f"{name} — „{v}“ не е цяло число хиляди")
            elif n == base and (cell["state"] != CONFIRM or cell.get("follows") or whole == 0 != n):
                continue                                        # whole == 0: a choice above left the row empty
            elif whole is not None and abs(n) > abs(whole) and code != "05601":
                refused.append(f"{name} — {n} е повече от целия ред {wholes[code]} ({int(whole)}): сумите са в хиляди")
            else:
                amounts[key] = (n, whole)
                (kept if n == base else said).append(f"код {code}, колона {col}: {n}")
        elif cell["kind"] == "split" and proposed and cell["state"] == CONFIRM and n == base:
            amounts[key] = (n, before.ours.get((wholes[code], col)))
            kept.append(f"код {code}, колона {col}: {n}")
    new = copy.deepcopy(own)
    chosen = [t for r in rules for t in r.pop("said", [])]
    all_rules = annual.part(new)["rules"]
    for r in rules:
        same = [x for x in all_rules if (x["of"], x["account"], RT._norm(x.get("analytic"))) == (
            r["of"], r["account"], RT._norm(r["analytic"]))]
        for x in same:
            all_rules.remove(x)
        all_rules.append(r)
    year = annual.year(new, before.year)
    for (code, col), (n, whole) in sorted(amounts.items()):
        kept_as = year["answers"].setdefault(code, {})
        kept_as[col] = n
        if whole is not None:
            kept_as.setdefault("of", {})[col] = int(whole)
    model["client"]["annual"] = new
    after = God(model)
    for key, cell in after.cells.items():                       # a sum typed over
        if key in cells and cell["kind"] in ("sum", "across", "opening") and cells[key][2]:
            n = _thousands_of(cells[key][0], RT)
            if isinstance(n, str) or (n or 0) != after.value(*key):
                refused.append(f"{cells[key][1]}: код {key[0]}, колона {key[1]} — {RT._plain(cells[key][0]) or 'празно'} е "
                               f"написано върху формула: сборът е {after.value(*key)}")
    year["values"], year["currency"] = after.fine(), model["currency"]
    year.update(at=_dt.datetime.now().isoformat(timespec="seconds"), by=a.by or "", file=back["file"])
    was_made = RT.made(dict(model, client={**model["client"], "annual": own}), annual.GOD)
    notes = [(where, text) for where, text in RT.notes(was_made, back, annual.GOD)[0] if not _ours_to_say(back, where)]
    waiting = [f"{x['text']} [{codes_text(x['codes'])}]" for x in after.asked if x["state"] == OPEN]

    lines = [f"{back['file']}: ГОД за {before.year} г."]

    def tell(title, items):
        if items:
            lines.append(f"{title} ({len(items)}):")
            lines.extend("  " + x for x in items[:RT.SHOWN])
            lines.extend([f"  … още {len(items) - RT.SHOWN}"] if len(items) > RT.SHOWN else [])
    answered = bool(rules or amounts)
    tell("Избрано в „Разбивки“", chosen)
    tell("Въведено (хиляди)", said)
    tell("Потвърдено — оставено, както е предложено", kept)
    tell("Изтрит избор — не се записва нищо; за друг ред изберете го от списъка", cleared)
    tell("НЕ СЕ ВЗЕМА", refused)
    tell("Прегледаният отчет е друг, откакто е направена тази книга — ГОД се прави отново", old)
    tell("Бележки в книгата", [f"{where}: „{text}“" for where, text in notes])
    tell("Без отговор остават", waiting)
    if answered and a.save:
        lines.append(f"ЗАПИСАНО за клиента ({annual.save(root, eik, new)}). ГОД се прави отново с отговорите: --only god")
    elif answered:
        lines.append("НЕ Е ЗАПИСАНО: същата команда със --save записва отговорите за клиента")
    else:
        lines.append("Няма нови отговори" + ("" if waiting else ": всичко е попълнено"))
    print("\n".join(lines))
    done = (not answered or bool(a.save)) and not refused and not old
    LOG.record(root, eik, LOG.returned_entry(model, "ГОД", back["file"], done, [
        f"ред {r['of']}: сметка {r['account']} → {r['code']}" for r in rules] + sorted({f"отговорен код {c}" for c, _ in amounts}),
        [f"не е взето: {len(refused)}"] * bool(refused) + [f"друг отчет: {len(old)}"] * bool(old)
        + [f"без отговор: {len(waiting)}"] * bool(waiting)))
    return 0 if done else 1


def _ours_to_say(back, where):
    """Is a cell in „Откъде“ — a text of the plugin, another one in a workbook from before an answer."""
    sheet, _, at = where.partition("!")
    head = next((row for row in back["rows"][sheet][:20] if "Откъде" in row), None)
    return bool(head) and re.match(rf"{X.col_letter(head.index('Откъде') + 1)}\d+$", at) is not None


def short_code(calc, code):
    return "не е от тях" if code == NONE else f"{code} {short(calc.rows[code]['text'])}"


def _forms_of(calc, back, RT):
    """({(code, column): (value, where, typed: a value and not a formula)}, the ГФО's figures the workbook was made with:
    {(code, column): value}) of a returned workbook's forms; rows and columns may have moved."""
    cells, then = {}, {}
    for form in calc.forms:
        sheet = SHEETS[form]
        rows = back["rows"].get(sheet)
        if rows is None:
            continue
        head = next((i for i, row in enumerate(rows[:20]) if "Код" in row and "Показатели" in row), None)
        if head is None or head + 1 >= len(rows):
            raise E.InputError(f"{back['file']}, лист „{sheet}“: няма заглавията „Показатели“ и „Код“ — върнете листа с тях")
        at = rows[head].index("Код")
        numbers = {str(int(v)): j for j, v in enumerate(rows[head + 1]) if j > at and isinstance(v, (int, float))}
        beside = [j for j, v in enumerate(rows[head]) if isinstance(v, str) and v.startswith("ГФО")]
        formulas = back["formulas"].get(sheet, {})
        for i in range(head + 2, len(rows)):
            row = rows[i]
            code = RT._plain(row[at]) if at < len(row) else ""
            code = code if code in calc.rows else code.zfill(5)
            if calc.rows.get(code, {}).get("form") != form:
                continue
            for col, j in numbers.items():
                v = row[j] if j < len(row) else None
                cells[(code, col)] = (v, f"{sheet}!{RT._ref((i, j))}", (i, j) not in formulas)
            for col, j in zip((CUR, PRI), beside):
                if j < len(row) and row[j] is not None:
                    then[(code, col)] = _thousands_of(row[j], RT)
    return cells, then


def _picks_of(calc, back):
    """{(the row, account, analytic): [(the chosen text, where)]} of the sheet „Разбивки“."""
    import returned as RT
    rows, out = back["rows"].get(SPLIT), defaultdict(list)
    head = next((i for i, row in enumerate(rows or []) if "Към кой ред" in row and "Сметка" in row), None)
    if head is None:
        raise E.InputError(f"{back['file']}: няма листа „{SPLIT}“ със заглавията му — върнете книгата, както я направи плъгинът")
    at = {name: rows[head].index(title) for name, title in (("of", "Ред"), ("account", "Сметка"), ("analytic", "Аналитичност"),
                                                           ("pick", "Към кой ред")) if title in rows[head]}
    for i in range(head + 1, len(rows)):
        cell = {name: RT._plain(rows[i][j]) if j < len(rows[i]) else "" for name, j in at.items()}
        if cell["account"]:
            of = cell["of"] if cell["of"] in calc.rows else cell["of"].zfill(5)
            out[(of, cell["account"], RT._norm(cell.get("analytic", "")))].append(
                (cell["pick"], f"{SPLIT}!{RT._ref((i, at['pick']))}"))
    return out


def _code_of(text, group):
    """The code a drop-down's text names; None when the row has no such part."""
    if not text:
        return ""
    m = re.match(r"\d+", text)
    code = NONE if text[0] in "—–-" else m.group().zfill(len(group["codes"][0])) if m else None
    return code if code in group["codes"] or code == NONE and group["q"]["mode"] != ALL_OF_IT else None


def _thousands_of(v, RT):
    """A cell's thousands: int, None when it is empty, its text when it is not a whole number."""
    if v is None or isinstance(v, str) and not v.strip():
        return None
    n = RT._number(v, False)
    return int(n) if isinstance(n, Decimal) and n == n.to_integral_value() else str(v)
