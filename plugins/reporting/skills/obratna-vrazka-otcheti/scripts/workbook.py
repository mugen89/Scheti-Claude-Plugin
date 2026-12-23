#!/usr/bin/env python3
"""workbook — the workbook the accountant confirms: how every amount of the баланс and the ОПР is mapped,
as formulas they can follow and change.

The chain, every link a formula:
  Хронология           the period's entries, a row per line (the export, as read);
  Оборотна ведомост    every account and analytic as the ведомост gives it — and beside it the same
                       rebuilt: the opening balance plus the turnover of the хронология (SUMIFS), and the
                       difference (zero: the ведомост is the opening balances and the хронология);
  Съпоставяне баланс   a row per account (or partner, or amount split off) with its balance at both dates
                       (a formula to the ведомост) and the line it goes to — a drop-down („Ред“) the
                       accountant may change;
  Кореспонденции       the pairs of accounts the ОПР is made of (Дт / Кт / сума, with the entry);
  Съпоставяне ОПР      a row per account, side and counter-account, with its amount (SUMIFS over the pairs),
                       the line („Ред“, a drop-down) and which side adds („Посока“);
  Баланс, ОПР          every line a SUMIF over the „Ред“ column, the totals and results as formulas;
  Контроли             А = П, the result = the current profit, the ведомост = opening + хронология, every
                       balance with a line — formulas — and the checks of the build;
  Редове               the lines, the drop-downs' lists.
Each formula is written with its value, so the workbook reads right before Excel recalculates; the tests
recalculate it and compare.

read_back() takes the workbook after the accountant changed lines: what differs from the plugin's lines
(the columns „по правилата“) becomes the client's own rules (apply_changes).
"""
from __future__ import annotations

import datetime as _dt
import os
import sys
from collections import defaultdict
from decimal import Decimal

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)
import report as R  # noqa: E402
import reports  # noqa: E402
import statements as ST  # noqa: E402
import xlsx_writer as X  # noqa: E402

ZERO = Decimal(0)
CENT = Decimal("0.01")
GUIDE, BAL, OPR, MAPB, MAPO, CHECK, OV, JOUR, CORR, LISTS = (
    "Указания", "Баланс", "ОПР", "Съпоставяне баланс", "Съпоставяне ОПР", "Контроли", "Оборотна ведомост",
    "Хронология", "Кореспонденции", "Редове")
NONE = "—"
BOTH, ONLY_D, ONLY_K = "двете страни", "само Дт", "само Кт"
DIFFERENCE = "разлика във ведомостта"
KINDS = ("account", "analytic", "allocation", "difference")


def q(sheet):
    return "'" + sheet.replace("'", "''") + "'"


def col_range(sheet, col, first, last):
    c = X.col_letter(col)
    return f"{q(sheet)}!${c}${first}:${c}${max(first, last)}"


def side_word(side):
    return "Дт" if side in ("D", "Дт") else "Кт"


# ----------------------------------------------------------------------------- analytics' keys
def analytic_keys(model):
    """{account: {name: key}} and {account: [(key, analytic)]}: an analytic's key is its account and its place
    among the account's analytics („4111/№17“) — a SUMIFS criterion Excel cannot read as a number or a
    date, with no wildcard in it. A хронология line names the analytic, so of two analytics with the same
    name it finds the first."""
    names, listed = {}, {}
    for code, acc in model["accounts"].items():
        m, rows = {}, []
        for i, x in enumerate(acc["analytics"], start=1):
            key = f"{code}/№{i}"
            rows.append((key, x))
            m.setdefault(x["name"], key)
            m.setdefault("~" + reports.fold(x["name"]), key)
        names[code], listed[code] = m, rows
    return names, listed


def line_key(names, account, sub_name):
    m = names.get(account)
    if not m or not sub_name:
        return ""
    return m.get(sub_name) or m.get("~" + reports.fold(sub_name), "")


# ----------------------------------------------------------------------------- what the rows hold
def _rule_label(rule):
    if rule.endswith("(клиент)"):
        return "клиент: " + rule.replace(" (клиент)", "")
    if rule.endswith("(нетно)"):
        return "група " + rule.replace(" (нетно)", "") + ", нетно"
    return "типично: " + rule


def balance_items(model, which):
    """{key: {line, value (Дт − Кт), rule, note}} of one date ("current" or "prior"). key: (kind, account,
    name, n) — kind account, analytic (name: the analytic), allocation (name: its line) or difference;
    n counts the same (kind, account, name)."""
    b = model["balance"][which]
    out = {}
    seen = defaultdict(int)

    def put(kind, account, name, line, value, rule, note=""):
        base = (kind, account, name)
        seen[base] += 1
        out[base + (seen[base],)] = {"line": line, "value": value, "rule": rule, "note": note}

    placed_difference = False
    for line, items in b["trace"].items():
        for t in items:
            value = t["amount"] if line.startswith("А") else -t["amount"]
            if t["account"] == "разлика":
                placed_difference = True
                put("difference", "", "", line, value, "разликата във ведомостта (файлът на клиента)")
            elif t["rule"] == "разпределение":
                put("allocation", t["account"], line, line, value, "разпределение (файлът на клиента)")
            elif t.get("analytic"):
                put("analytic", t["account"], t["analytic"], line, value, _rule_label(t["rule"]))
            else:
                put("account", t["account"], "", line, value, _rule_label(t["rule"]))
    for x in b["excluded"]:
        put("analytic" if x.get("analytic") else "account", x["account"], x.get("analytic", ""), NONE, x["amount"],
            "не е в баланса", x.get("note", ""))
    for x in b["unmapped"]:
        put("analytic" if x.get("analytic") else "account", x["account"], x.get("analytic", ""), "", x["amount"],
            "без правило", "няма правило за тази сметка: изберете ред")
    if b["difference"] and not placed_difference:
        put("difference", "", "", "", -b["difference"], "не е отнесена",
            "ведомостта не е равна (Дт − Кт ≠ 0): изберете ред за разликата или я оставете празна (ВО-06)")
    notes = {(c["account"], c["analytic"]): c["note"] for c in b["confirm"]}
    for key, item in out.items():
        n = notes.get((key[1], key[2] if key[0] == "analytic" else ""))
        if n and not item["note"]:
            item["note"] = n
    return out


def relevant(rules, account, counter, names):
    return ST.income_rule(rules, account, counter, names) is not None or ST.is_result_account(account)


def income_items(model):
    """The ОПР's rows {(account, side, counter): {amount, rule}}, the pairs they come from
    [(ref, debit, credit, amount, how)] — how: both sides count, or only one (a line of an entry that could
    not be paired) — and the client's rules."""
    data, client = model["data"], model["client"]["income_rules"]
    rules, names = list(client) + data["income_rules"], model["names"]
    o = model["opr"]
    rows, pairs = {}, []

    def move(account, counter, side, amount):
        rule = ST.income_rule(rules, account, counter, names)
        if rule is None and not ST.is_result_account(account):
            return
        r = rows.setdefault((account, side, counter), {"amount": ZERO, "rule": rule})
        r["amount"] += amount

    for d, k, amount, ref in o["pairs"]:
        if relevant(rules, d, k, names) or relevant(rules, k, d, names):
            pairs.append((ref, d, k, amount, BOTH))
            move(d, k, "Дт", amount)
            move(k, d, "Кт", amount)
    for account, counter, side, amount, ref in o["lines"]:
        if relevant(rules, account, counter, names):
            d, k = (account, counter) if side == "Дт" else (counter, account)
            pairs.append((ref, d, k, amount, ONLY_D if side == "Дт" else ONLY_K))
            move(account, counter, side, amount)
    return rows, pairs, client


def unpaired_counters(model):
    """{(account, side, counter): {counter-accounts}} of the lines of entries with several accounts on both
    sides (statements.unpaired_lines): such a line is under its first counter-account, and it stays in the
    ОПР only while the rules against all its counter-accounts agree."""
    out = defaultdict(set)
    for _ref, lines in model["opr"].get("unpaired") or []:
        for l in lines:
            others = sorted({x["account"] for x in lines if x["side"] != l["side"]})
            if others:
                out[(l["account"], "Дт" if l["side"] == "D" else "Кт", others[0])].update(others)
    return out


def needed_accounts(model):
    """The accounts and (account, analytic) the баланс names, whatever their balance."""
    out = set()
    for which in ("current", "prior"):
        b = model["balance"][which]
        for items in b["trace"].values():
            for t in items:
                out.add(t["account"])
                if t.get("analytic"):
                    out.add((t["account"], t["analytic"]))
        for x in b["excluded"] + b["unmapped"]:
            out.add(x["account"])
            if x.get("analytic"):
                out.add((x["account"], x["analytic"]))
    return out


# ----------------------------------------------------------------------------- writing
class Book:
    def __init__(self, model):
        self.model = model
        self.wb = X.Workbook()
        s = self.wb.style
        self.head = s(bold=True, fill="D9E1F2", wrap=True, valign="center", halign="center", box=True)
        self.money = s(num_fmt="#,##0.00")
        self.money_b = s(num_fmt="#,##0.00", bold=True)
        self.text = s()
        self.wrap = s(wrap=True, valign="top")
        self.grey = s(color="7F7F7F")
        self.input = s(fill="FFF2CC", box=True)
        self.bold = s(bold=True)
        self.title = s(bold=True, size=13)
        self.note = s(italic=True, color="595959")
        self.date = s(num_fmt="dd.mm.yyyy")
        self.bad = self.wb.highlight_style(fill="FFC7CE", color="9C0006", bold=True)
        self.good = self.wb.highlight_style(fill="C6EFCE", color="006100")
        self.changed = self.wb.highlight_style(fill="F4B183", bold=True)


def write(model, path):
    bk = Book(model)
    wb = bk.wb
    names, listed = analytic_keys(model)
    # the sheets in the order the accountant reads them, filled in the order the formulas need
    guide, bal_ws, opr_ws, mapb, mapo, check_ws, ov, jour, corr, lists = (
        wb.add_sheet(n) for n in (GUIDE, BAL, OPR, MAPB, MAPO, CHECK, OV, JOUR, CORR, LISTS))
    lists_info = _lists(bk, lists, model)
    jinfo = _journal(bk, jour, model, names)
    ovinfo = _ledger_of_accounts(bk, ov, model, listed, jinfo)
    binfo = _balance_map(bk, mapb, model, ovinfo, lists_info)
    oinfo = _income_map(bk, mapo, corr, model, lists_info)
    bform = _balance_form(bk, bal_ws, model, binfo)
    oform = _income_form(bk, opr_ws, model, oinfo)
    _checks(bk, check_ws, model, bform, oform, ovinfo, binfo, oinfo, jinfo)
    _guide(bk, guide, model, jinfo)
    for ws in (bal_ws, opr_ws, mapb, mapo):
        ws.landscape = ws.fit_width = True
    wb.save(path)
    return path


def _lists(bk, ws, model):
    """The drop-downs' lists: balance lines in A:B, ОПР lines in D:E."""
    sheet, statement = model["data"]["sheet"], model["data"]["statement"]
    kids = defaultdict(list)
    for c, r in sheet.items():
        if r["parent"]:
            kids[r["parent"]].append(c)
    ws.append(["Ред (баланс)", "Наименование", "", "Ред (ОПР)", "Наименование"], style=bk.head)
    bal_lines = [(c, r["text"]) for c, r in sheet.items()
                 if r["kind"] != "side" and not (r["kind"] in ("section", "group")
                                                and any(sheet[k]["kind"] not in ("part", "incl") for k in kids[c]))]
    bal_lines.append((NONE, "не е в баланса"))
    opr_lines = [(c, r["text"]) for c, r in statement.items()
                 if r["form"] == "nature" and r["kind"] in ("article", "part", "incl")]
    opr_lines += [(ST.CHANGE, "изменение на запасите от продукция и незавършено производство: увеличение → П-2, "
                   "намаление → Р-1"), (NONE, "не е в ОПР")]
    for i in range(max(len(bal_lines), len(opr_lines))):
        a = bal_lines[i] if i < len(bal_lines) else ("", "")
        b = opr_lines[i] if i < len(opr_lines) else ("", "")
        ws.append([a[0], a[1], None, b[0], b[1]])
    ws.widths.update({1: 12, 2: 70, 3: 2, 4: 12, 5: 70})
    ws.freeze = "A2"
    bk.wb.define("Balance_Lines", col_range(LISTS, 1, 2, 1 + len(bal_lines)))
    bk.wb.define("Income_Lines", col_range(LISTS, 4, 2, 1 + len(opr_lines)))
    return {"bal": f"{q(LISTS)}!$A$2:$B${1 + len(bal_lines)}", "opr": f"{q(LISTS)}!$D$2:$E${1 + len(opr_lines)}",
            "bal_names": dict(bal_lines), "opr_names": dict(opr_lines)}


def _journal(bk, ws, model, names):
    """The хронология of the period, a row per line → {rows: (first, last), turnover: {(account, side): sum},
    by_key: {(analytic key, side): sum}, unmatched: {account: lines whose analytic is not in the ведомост},
    has}"""
    head = ["№", "ID", "СС", "Папка", "Документ", "Номер", "Дата", "Сч. дата", "Контрагент", "Операция", "Страна",
            "Сметка", "Аналитичност", "Партида", "Сума", "Ключ"]
    ws.append(head, style=bk.head)
    turnover, by_key, unmatched = defaultdict(lambda: ZERO), defaultdict(lambda: ZERO), defaultdict(int)
    styles = [None] * 6 + [bk.date, bk.date] + [None] * 6 + [bk.money, bk.grey]
    for i, e in model["entries"]:
        for line in e["lines"]:
            side = side_word(line["side"])
            key = line_key(names, line["account"], line["sub_name"])
            if not key and model["accounts"].get(line["account"], {}).get("analytics"):
                unmatched[line["account"]] += 1
            turnover[(line["account"], side)] += line["amount"]
            if key:
                by_key[(key, side)] += line["amount"]
            ws.append([i + 1, e["id"], e["no"], e["folder"], e["document"], e["number"], e["date"], e["posted"],
                       e["partner"], e["operation"], side, line["account"], line["sub_name"], line["item"],
                       line["amount"], key], styles=styles)
    last = ws.next_row - 1
    ws.widths.update({1: 7, 2: 8, 3: 5, 4: 18, 5: 22, 6: 12, 7: 11, 8: 11, 9: 28, 10: 22, 11: 6, 12: 8, 13: 28,
                      14: 8, 15: 14, 16: 10})
    ws.freeze = "A2"
    ws.filter = (1, 1, len(head))
    return {"rows": (2, max(2, last)), "turnover": turnover, "by_key": by_key, "unmatched": dict(unmatched),
            "has": bool(model["entries"])}


def _ledger_of_accounts(bk, ws, model, listed, jinfo):
    """The оборотна ведомост of the period, and beside it the same rebuilt from the хронология.
    → {rows: {account or analytic key: row}, by_name: {(account, analytic): [(key, opening, closing)]},
       first, last, total, totals, differences}"""
    end, start = R.bg_date(model["end"]), R.bg_date(model["start"])
    ws.set(1, 1, f"Оборотна ведомост {start} – {end}", bk.title)
    ws.set(2, 1, "Вляво — ведомостта, както е изнесена; вдясно — началното салдо плюс оборотите от хронологията "
                 "(SUMIFS по листа „Хронология“). „Разлика“ ≠ 0: хронологията не дава ведомостта. Аналитичностите "
                 "са под сметката (бутонът „+“ вляво).", bk.note)
    head = ["Сметка", "Ключ", "Наименование", "Нач. салдо Дт", "Нач. салдо Кт", "Оборот Дт", "Оборот Кт",
            "Кр. салдо Дт", "Кр. салдо Кт", "Нач. салдо (Дт − Кт)", "Кр. салдо (Дт − Кт)",
            "По хронологията: оборот Дт", "По хронологията: оборот Кт", "По хронологията: кр. салдо",
            "Разлика", "Вид"]
    ws.skip()
    hr = ws.append(head, style=bk.head)
    j0, j1 = jinfo["rows"]
    amt, acc_col, side_col, key_col = (col_range(JOUR, c, j0, j1) for c in (15, 12, 11, 16))
    needed = needed_accounts(model)
    rows, by_name = {}, defaultdict(list)
    totals = defaultdict(lambda: ZERO)
    differences = 0
    first = hr + 1
    acc_money, acc_text = bk.wb.style(bold=True, num_fmt="#,##0.00"), bk.bold
    an_text = bk.wb.style(indent=1)

    def row(r, code, key, name, x, kind, money, text, criterion_col):
        nonlocal differences
        o, c = x["opening"], x["closing"]
        ws.set(r, 1, code, text)
        ws.set(r, 2, key if kind == "аналитичност" else None, bk.grey)
        ws.set(r, 3, name, text)
        values = {4: max(o, ZERO), 5: max(-o, ZERO), 6: x["debit"], 7: x["credit"], 8: max(c, ZERO), 9: max(-c, ZERO)}
        for col, v in values.items():
            ws.set(r, col, v, money)
        ws.set(r, 10, X.Formula(f"D{r}-E{r}", o), money)
        ws.set(r, 11, X.Formula(f"H{r}-I{r}", c), money)
        values.update({10: o, 11: c})
        if jinfo["has"]:
            src = jinfo["by_key"] if kind == "аналитичност" else jinfo["turnover"]
            ld, lk = src.get((key, "Дт"), ZERO), src.get((key, "Кт"), ZERO)
            crit = f"$B{r}" if kind == "аналитичност" else f"$A{r}"
            ws.set(r, 12, X.Formula(f'SUMIFS({amt},{criterion_col},{crit},{side_col},"Дт")', ld), money)
            ws.set(r, 13, X.Formula(f'SUMIFS({amt},{criterion_col},{crit},{side_col},"Кт")', lk), money)
            rebuilt = o + ld - lk
            diff = (rebuilt - c).quantize(CENT)
            ws.set(r, 14, X.Formula(f"J{r}+L{r}-M{r}", rebuilt), money)
            ws.set(r, 15, X.Formula(f"ROUND(N{r}-K{r},2)", diff), money)
            differences += diff != 0
            values.update({12: ld, 13: lk, 14: rebuilt})
        ws.set(r, 16, kind, bk.grey)
        return values

    for code in sorted(model["accounts"]):
        acc = model["accounts"][code]
        if not (acc["opening"] or acc["debit"] or acc["credit"] or acc["closing"] or code in needed):
            continue
        r = ws.next_row
        rows[code] = r
        for col, v in row(r, code, code, acc["name"], acc, "сметка", acc_money, acc_text, acc_col).items():
            totals[col] += v
        group = []
        for key, x in listed.get(code, []):
            if not (x["opening"] or x["debit"] or x["credit"] or x["closing"] or (code, x["name"]) in needed):
                continue
            rr = ws.next_row
            rows[key] = rr
            by_name[(code, x["name"])].append((key, x["opening"], x["closing"]))
            row(rr, code, key, x["name"], x, "аналитичност", bk.money, an_text, key_col)
            group.append(rr)
        if group:
            ws.group(group[0], group[-1], 1, collapsed=True)
    last = max(first, ws.next_row - 1)
    tr = ws.next_row + 1
    ws.set(tr, 1, "Общо (сметките)", bk.bold)
    kind = col_range(OV, 16, first, last)
    for c in sorted(totals):
        ws.set(tr, c, X.Formula(f'SUMIFS({col_range(OV, c, first, last)},{kind},"сметка")', totals[c]), bk.money_b)
    ws.widths.update({1: 8, 2: 9, 3: 40, 4: 14, 5: 14, 6: 14, 7: 14, 8: 14, 9: 14, 10: 15, 11: 15, 12: 15, 13: 15,
                      14: 15, 15: 11, 16: 12})
    ws.freeze = X.ref(hr + 1, 4)
    if jinfo["has"]:
        ws.highlight(f"O{first}:O{last}", f"ABS(O{first})>0.004", bk.bad)
    return {"rows": rows, "by_name": by_name, "first": first, "last": last, "total": tr, "totals": dict(totals),
            "differences": differences}


def _ov_analytic(ovinfo, account, name, value, which, used):
    """The key of the ведомост's analytic with this name and balance (of two with the same name, the one whose
    balance it is)."""
    for key, opening, closing in ovinfo["by_name"].get((account, name), []):
        if (key, which) not in used and (closing if which == "current" else opening) == value:
            used.add((key, which))
            return key
    return None


def _ov_lookup(ovinfo, which, kind, value):
    """A balance from the ведомост by account or analytic key — a lookup, not a cell: the formula stays right
    when the accountant sorts either sheet."""
    a, z = ovinfo["first"], ovinfo["last"]
    col = 11 if which == "current" else 10
    if kind == "сметка":
        return (f'SUMIFS({col_range(OV, col, a, z)},{col_range(OV, 1, a, z)},"{value}",'
                f'{col_range(OV, 16, a, z)},"сметка")')
    return f'SUMIFS({col_range(OV, col, a, z)},{col_range(OV, 2, a, z)},"{value}")'


def _balance_map(bk, ws, model, ovinfo, lists_info):
    end, pend = R.bg_date(model["end"]), R.bg_date(model["prior_end"])
    ws.set(1, 1, "Съпоставяне на баланса: всяка сметка (или аналитичност) и редът, в който отива", bk.title)
    ws.set(2, 1, "Сменете „Ред“ (жълтите клетки, падащ списък): баланс и контроли се преизчисляват; оранжево = не "
                 "е редът по правилата. „Салдо“ е Дт − Кт от оборотната ведомост; активът го взема със знака му, "
                 "пасивът — с обратния. Листът може да се сортира и филтрира.", bk.note)
    head = ["Сметка", "Аналитичност", "Ключ", "Наименование", f"Салдо към {end}", f"Ред към {end}",
            "Наименование на реда", f"В отчета към {end}", f"Салдо към {pend}", f"Ред към {pend}",
            "Наименование на реда", f"В отчета към {pend}", f"По правилата към {end}", f"По правилата към {pend}",
            "Правило", "Да се потвърди"]
    ws.skip()
    hr = ws.append(head, style=bk.head)
    cur, pri = balance_items(model, "current"), balance_items(model, "prior")
    keys = sorted(set(cur) | set(pri), key=lambda k: (k[0] == "difference", k[1], KINDS.index(k[0]), k[2], k[3]))
    first = hr + 1
    rows = {key: first + i for i, key in enumerate(keys)}
    last = max(first, first + len(keys) - 1)
    acc_names = {c: a["name"] for c, a in model["accounts"].items()}
    ovr = ovinfo["rows"]
    used = set()
    found = {}                                     # (key, which) → the analytic's key in the ведомост
    for which, items in (("current", cur), ("prior", pri)):
        for key, item in items.items():
            if key[0] == "analytic":
                found[(key, which)] = _ov_analytic(ovinfo, key[1], key[2], item["value"], which, used)
    by_account = defaultdict(list)
    for key in keys:
        if key[0] != "difference":
            by_account[key[1]].append(key)
    unplaced = {"current": 0, "prior": 0}
    L = X.col_letter
    for key in keys:
        r = rows[key]
        kind, account, name, _n = key
        label = {"account": "", "analytic": name, "allocation": f"разпределение → {name}",
                 "difference": DIFFERENCE}[kind]
        ws.set(r, 1, account or None, bk.text)
        ws.set(r, 2, label or None, bk.text)
        ws.set(r, 3, found.get((key, "current")) or found.get((key, "prior")), bk.grey)
        ws.set(r, 4, "Дт − Кт на всички сметки, с обратен знак" if kind == "difference" else acc_names.get(account, ""),
               bk.text)
        rule, note = "", ""
        for col_bal, col_line, col_name, col_out, col_default, which, items in (
                (5, 6, 7, 8, 13, "current", cur), (9, 10, 11, 12, 14, "prior", pri)):
            item = items.get(key)
            if item is None:
                ws.set(r, col_line, None, bk.input)
                continue
            rule, note = item["rule"] or rule, item["note"] or note
            value = item["value"]
            formula = None
            if kind == "analytic" and found.get((key, which)):
                formula = _ov_lookup(ovinfo, which, "аналитичност", found[(key, which)])
            elif kind == "account" and account in ovr:
                # the account less what is placed on its own: analytics named by a rule, amounts split off
                parts = [_ov_lookup(ovinfo, which, "сметка", account)]
                for k in by_account[account]:
                    if k == key or k not in items:
                        continue
                    if k[0] == "analytic" and found.get((k, which)):
                        parts.append(_ov_lookup(ovinfo, which, "аналитичност", found[(k, which)]))
                    else:
                        parts.append(format(items[k]["value"], "f"))
                formula = parts[0] + "".join(f"-({p})" for p in parts[1:])
            elif kind == "difference":
                a, z = ovinfo["first"], ovinfo["last"]
                formula = (f'-SUMIFS({col_range(OV, 11 if which == "current" else 10, a, z)},'
                           f'{col_range(OV, 16, a, z)},"сметка")')
            ws.set(r, col_bal, X.Formula(formula, value) if formula else value, bk.money)
            ws.set(r, col_line, item["line"] or None, bk.input)
            line_cell = f"{L(col_line)}{r}"
            ws.set(r, col_name, X.Formula(f'IFERROR(VLOOKUP({line_cell},{lists_info["bal"]},2,FALSE),"")',
                                          lists_info["bal_names"].get(item["line"], "")), bk.grey)
            out = "" if item["line"] == "" else ZERO if item["line"] == NONE else (
                value if item["line"].startswith("А") else -value)
            ws.set(r, col_out, X.Formula(f'IF({line_cell}="","",IF({line_cell}="{NONE}",0,IF(LEFT({line_cell},1)="А",'
                                         f'{L(col_bal)}{r},-{L(col_bal)}{r})))', out), bk.money)
            ws.set(r, col_default, item["line"] or None, bk.grey)
            unplaced[which] += item["line"] == "" and value != 0
        ws.set(r, 15, rule, bk.grey)
        ws.set(r, 16, note or None, bk.wrap)
    for col in (6, 10):
        ws.choice_from(first, col, last, "Balance_Lines")
    ws.widths.update({1: 8, 2: 30, 3: 10, 4: 30, 5: 15, 6: 11, 7: 34, 8: 15, 9: 15, 10: 11, 11: 34, 12: 15, 13: 11,
                      14: 11, 15: 22, 16: 50})
    ws.freeze = X.ref(hr + 1, 5)
    ws.filter = (hr, 1, 16)
    ws.highlight(f"F{first}:F{last}", f'AND(F{first}<>M{first},E{first}<>"")', bk.changed)
    ws.highlight(f"J{first}:J{last}", f'AND(J{first}<>N{first},I{first}<>"")', bk.changed)
    return {"first": first, "last": last, "rows": rows, "cur": cur, "pri": pri, "unplaced": unplaced}


def _income_map(bk, ws, corr, model, lists_info):
    """The pairs (Кореспонденции) and the ОПР's rows (Съпоставяне ОПР)."""
    rows, pairs, client = income_items(model)
    corr.append(["№", "ID", "СС", "Дата", "Документ", "Номер", "Контрагент", "Дт сметка", "Кт сметка", "Сума",
                 "Взема се"], style=bk.head)
    styles = [None] * 3 + [bk.date] + [None] * 5 + [bk.money, bk.grey]
    for ref, d, k, amount, how in pairs:
        day = ref.get("date") or ""
        try:
            day = _dt.date.fromisoformat(day[:10]) if day else None
        except ValueError:
            pass
        corr.append([ref["entry"] + 1 if "entry" in ref else None, ref.get("id"), ref.get("no"), day,
                     ref.get("document"), ref.get("number"), ref.get("partner"), d, k, amount, how], styles=styles)
    c0, c1 = 2, max(2, corr.next_row - 1)
    corr.widths.update({1: 7, 2: 8, 3: 5, 4: 11, 5: 22, 6: 12, 7: 30, 8: 9, 9: 9, 10: 14, 11: 13})
    corr.freeze = "A2"
    corr.filter = (1, 1, 11)
    amt, dt_, kt_, how_ = (col_range(CORR, c, c0, c1) for c in (10, 8, 9, 11))

    start, end = R.bg_date(model["start"]), R.bg_date(model["end"])
    ws.set(1, 1, f"Съпоставяне на ОПР {start} – {end}: всяка сметка, страна и насрещна сметка — и редът", bk.title)
    ws.set(2, 1, "„Сума“ е от листа „Кореспонденции“. „Посока“ е страната на сметката, която прибавя към реда "
                 "(разходите — Дт, приходите — Кт); другата страна изважда. „П-2|Р-1“ е изменението на запасите. "
                 "Правилото е за двойката сметки: двете страни отиват на един ред.", bk.note)
    head = ["Сметка", "Страна", "Насрещна", "Наименование", "Сума", "Ред", "Наименование на реда", "Посока",
            "В отчета", "Ред по правилата", "Посока по правилата", "Правило", "Да се потвърди"]
    ws.skip()
    hr = ws.append(head, style=bk.head)
    first = hr + 1
    acc_names = {c: a["name"] for c, a in model["accounts"].items()}
    several = unpaired_counters(model)
    out, unplaced = {}, 0
    for (account, side, counter), item in sorted(rows.items()):
        r = ws.next_row
        rule = item["rule"]
        line = rule["target"] if rule else ""
        direction = rule["direction"] if rule and rule["direction"] in ("Дт", "Кт") else (
            "Кт" if account.startswith("7") else "Дт")
        if side == "Дт":
            f = f'SUMIFS({amt},{dt_},$A{r},{kt_},$C{r},{how_},"<>{ONLY_K}")'
        else:
            f = f'SUMIFS({amt},{kt_},$A{r},{dt_},$C{r},{how_},"<>{ONLY_D}")'
        value = item["amount"]
        ws.set(r, 1, account, bk.text)
        ws.set(r, 2, side, bk.text)
        ws.set(r, 3, counter, bk.text)
        ws.set(r, 4, acc_names.get(account, ""), bk.text)
        ws.set(r, 5, X.Formula(f, value), bk.money)
        ws.set(r, 6, line or None, bk.input)
        ws.set(r, 7, X.Formula(f'IFERROR(VLOOKUP(F{r},{lists_info["opr"]},2,FALSE),"")',
                               lists_info["opr_names"].get(line, "")), bk.grey)
        ws.set(r, 8, direction, bk.input)
        signed = ZERO if line in ("", NONE) else (value if side == direction else -value)
        ws.set(r, 9, X.Formula(f'IF(OR(F{r}="",F{r}="{NONE}"),0,IF(B{r}=H{r},E{r},-E{r}))', signed), bk.money)
        ws.set(r, 10, line or None, bk.grey)
        ws.set(r, 11, direction, bk.grey)
        if rule:
            said = (ST.says(rule["words"], acc_names.get(account)) if rule.get("words") else
                    ST.says(rule["counter_words"], acc_names.get(counter)) if rule.get("counter_words") else "")
            label = ("клиент: " if rule in client else "типично: ") + rule["account"] + (
                "/" + rule["counter"] if rule["counter"] else "") + (f" „{said}“" if said else "")
        else:
            label = "без правило"
        ws.set(r, 12, label, bk.grey)
        note = rule.get("note") if rule and rule.get("check") == "yes" else (None if rule else "няма правило: изберете ред")
        if (account, side, counter) in several:
            note = ((note + " ") if note else "") + (
                "Включва редове от статии с няколко сметки от двете страни (насрещни: "
                f"{', '.join(sorted(several[(account, side, counter)]))}): те остават в ОПР само ако редът е един и същ "
                "срещу всички тях.")
        ws.set(r, 13, note, bk.wrap)
        out[(account, side, counter)] = r
        unplaced += line == "" and value != 0
    last = max(first, ws.next_row - 1)
    ws.choice_from(first, 6, last, "Income_Lines")
    ws.choice(first, 8, last, ["Дт", "Кт"])
    ws.widths.update({1: 8, 2: 7, 3: 9, 4: 30, 5: 15, 6: 11, 7: 40, 8: 8, 9: 15, 10: 11, 11: 9, 12: 18, 13: 50})
    ws.freeze = X.ref(hr + 1, 5)
    ws.filter = (hr, 1, 13)
    ws.highlight(f"F{first}:F{last}", f"F{first}<>J{first}", bk.changed)
    ws.highlight(f"H{first}:H{last}", f"H{first}<>K{first}", bk.changed)
    return {"first": first, "last": last, "rows": out, "unplaced": unplaced, "pairs": len(pairs)}


def _levels(rows):
    levels = {}
    for c, r in rows.items():
        levels[c] = 0 if not r["parent"] else levels.get(r["parent"], 0) + 1
    return levels


def _balance_form(bk, ws, model, binfo):
    sheet = model["data"]["sheet"]
    b = model["balance"]
    end, pend = R.bg_date(model["end"]), R.bg_date(model["prior_end"])
    ws.set(1, 1, f"БАЛАНС на {model['firm']} към {end} — от „{MAPB}“ ({model['currency']})", bk.title)
    ws.set(2, 1, "Всеки ред е SUMIF по колоната „Ред“ на съпоставянето плюс редовете под него. „Над 1 година“ е от "
                 "файла на клиента (погасителните планове). Формите в хиляди са в другия файл, „Отчети …“.", bk.note)
    ws.skip()
    hr = ws.append(["Код", "Ред", f"Към {end}", f"Към {pend}", f"Над 1 година, {end}", f"Над 1 година, {pend}"],
                   style=bk.head)
    f0, f1 = binfo["first"], binfo["last"]
    rows = {code: hr + 1 + i for i, code in enumerate(sheet)}
    kids = defaultdict(list)
    for c, r in sheet.items():
        if r["parent"]:
            kids[r["parent"]].append(c)
    levels = _levels(sheet)
    for code, r in sheet.items():
        row = rows[code]
        bold = r["kind"] in ("side", "section", "group")
        ws.set(row, 1, code, bk.bold if bold else bk.text)
        ws.set(row, 2, r["text"], bk.wb.style(bold=bold, indent=levels[code]))
        for col, line_col, out_col, which in ((3, 6, 8, "current"), (4, 10, 12, "prior")):
            terms = [f"SUMIF({col_range(MAPB, line_col, f0, f1)},$A{row},{col_range(MAPB, out_col, f0, f1)})"]
            terms += [f"{X.col_letter(col)}{rows[k]}" for k in kids[code]]
            ws.set(row, col, X.Formula("+".join(terms), b[which]["values"].get(code, ZERO)),
                   bk.money_b if bold else bk.money)
        for col, key in ((5, "over1"), (6, "prior_over1")):
            if code in b[key]:
                ws.set(row, col, b[key][code], bk.money)
    cr = hr + len(sheet) + 2
    ws.set(cr, 2, "Актив − пасив", bk.bold)
    for col, which in ((3, "current"), (4, "prior")):
        L = X.col_letter(col)
        v = b[which]["values"]
        ws.set(cr, col, X.Formula(f"ROUND({L}{rows['А']}-{L}{rows['П']},2)", v.get("А", ZERO) - v.get("П", ZERO)),
               bk.money_b)
    ws.highlight(f"C{cr}:D{cr}", f"ABS(C{cr})>0.004", bk.bad)
    ws.widths.update({1: 12, 2: 70, 3: 16, 4: 16, 5: 14, 6: 14})
    ws.freeze = X.ref(hr + 1, 3)
    return {"rows": rows, "check": cr}


def _income_form(bk, ws, model, oinfo):
    statement = model["data"]["statement"]
    nature = {c: r for c, r in statement.items() if r["form"] == "nature"}
    o = model["opr"]
    start, end = R.bg_date(model["start"]), R.bg_date(model["end"])
    ws.set(1, 1, f"ОТЧЕТ ЗА ПРИХОДИТЕ И РАЗХОДИТЕ на {model['firm']} за {start} – {end} — от „{MAPO}“", bk.title)
    ws.set(2, 1, "Статиите са SUMIF по колоната „Ред“ на съпоставянето; изменението на запасите („П-2|Р-1“) отива "
                 "в П-2 при увеличение и в Р-1 при намаление; сборовете и резултатите са формули. Предходната "
                 "година е от файла на клиента.", bk.note)
    ws.skip()
    hr = ws.append(["Код", "Ред", f"{start} – {end}", "Предходна година"], style=bk.head)
    if o["values"] is None:
        ws.set(hr + 1, 2, "Няма хронология за периода: ОПР не е съставен.", bk.note)
        return {"rows": {}, "result": None}
    f0, f1 = oinfo["first"], oinfo["last"]
    line_rng, out_rng = col_range(MAPO, 6, f0, f1), col_range(MAPO, 9, f0, f1)
    change = f'SUMIF({line_rng},"{ST.CHANGE}",{out_rng})'
    kids = defaultdict(list)
    for c, r in nature.items():
        if r["parent"]:
            kids[r["parent"]].append(c)
    levels = _levels(nature)
    rows = {code: hr + 1 + i for i, code in enumerate(nature)}
    res = hr + 1 + len(nature)
    cell = {c: f"C{rows[c]}" for c in rows}
    for code, r in nature.items():
        row = rows[code]
        bold = r["kind"] in ("section", "total", "result")
        ws.set(row, 1, code, bk.bold if bold else bk.text)
        ws.set(row, 2, r["text"], bk.wb.style(bold=bold, indent=levels[code]))
        value = o["values"].get(code, ZERO)
        formula = None
        if r["kind"] in ("article", "part", "incl"):
            terms = [f"SUMIF({line_rng},$A{row},{out_rng})"] + [cell[k] for k in kids[code]]
            if code == "П-2":
                terms.append(f"MAX({change},0)")
            if code == "Р-1":
                terms.append(f"MAX(-{change},0)")
            formula = "+".join(terms)
        elif r["kind"] == "total":
            formula = "".join(("+" if s > 0 else "-") + cell[c] for s, c in ST.formula_codes(r["formula"])).lstrip("+")
        elif r["kind"] == "result":
            p = "+".join(cell[c] for c in ST.ARTICLES_P)
            m = "+".join(cell[c] for c in ST.ARTICLES_R)
            delta = f"(({p})-({m}))"
            after = f"({delta}-{cell['Р-10']}-{cell['Р-11']})"
            formula = {"Р-8": f"MAX({delta},0)", "Р-9": f"MAX({delta},0)", "П-8": f"MAX(-{delta},0)",
                       "П-9": f"MAX(-{delta},0)", "Р-12": f"MAX({after},0)", "П-10": f"MAX(-{after},0)"}[code]
        if formula:
            ws.set(row, 3, X.Formula(formula, value), bk.money_b if bold else bk.money)
        if o["prior_values"] is not None and r["kind"] != "section":
            ws.set(row, 4, o["prior_values"].get(code, ZERO), bk.money_b if bold else bk.money)
    ws.set(res, 2, "Печалба (загуба) за периода", bk.bold)
    ws.set(res, 3, X.Formula(f"{cell['Р-12']}-{cell['П-10']}", o["values"]["result"]), bk.money_b)
    if o["prior_values"] is not None:
        ws.set(res, 4, o["prior_values"]["result"], bk.money_b)
    ws.widths.update({1: 12, 2: 80, 3: 18, 4: 18})
    ws.freeze = X.ref(hr + 1, 3)
    return {"rows": rows, "result": res}


def _checks(bk, ws, model, bform, oform, ovinfo, binfo, oinfo, jinfo):
    ws.set(1, 1, "Контроли — формули (преизчисляват се при всяка промяна) и проверките при съставянето", bk.title)
    ws.skip()
    hr = ws.append(["Контрола", "Стойност", "Резултат"], style=bk.head)
    b, o = model["balance"], model["opr"]
    br = bform["rows"]
    f0, f1 = binfo["first"], binfo["last"]
    ov0, ov1, tr = ovinfo["first"], ovinfo["last"], ovinfo["total"]

    def count_blank(sheet, line_col, value_col, a, z):
        lines, values = col_range(sheet, line_col, a, z), col_range(sheet, value_col, a, z)
        return f'COUNTIFS({lines},"",{values},">0")+COUNTIFS({lines},"",{values},"<0")'

    cur, pri = b["current"]["values"], b["prior"]["values"]
    items = [
        ("Актив − пасив, текущ период", f"ROUND({q(BAL)}!C{br['А']}-{q(BAL)}!C{br['П']},2)",
         cur.get("А", ZERO) - cur.get("П", ZERO)),
        ("Актив − пасив, предходна година", f"ROUND({q(BAL)}!D{br['А']}-{q(BAL)}!D{br['П']},2)",
         pri.get("А", ZERO) - pri.get("П", ZERO)),
        ("Оборотната ведомост: сума на началните салда (Дт − Кт)", f"ROUND({q(OV)}!J{tr},2)",
         ovinfo["totals"].get(10, ZERO)),
        ("Оборотната ведомост: сума на крайните салда (Дт − Кт)", f"ROUND({q(OV)}!K{tr},2)",
         ovinfo["totals"].get(11, ZERO)),
    ]
    if jinfo["has"]:
        o_rng = col_range(OV, 15, ov0, ov1)
        items.append(("Ведомостта ≠ начални салда + хронология: редове с разлика",
                      f'COUNTIF({o_rng},">0.004")+COUNTIF({o_rng},"<-0.004")', ovinfo["differences"]))
    items += [
        ("Салда без ред в баланса, текущ период", count_blank(MAPB, 6, 5, f0, f1), binfo["unplaced"]["current"]),
        ("Салда без ред в баланса, предходна година", count_blank(MAPB, 10, 9, f0, f1), binfo["unplaced"]["prior"]),
    ]
    if oform["result"]:
        items += [
            ("Обороти по сметки от групи 6 и 7 без ред в ОПР", count_blank(MAPO, 6, 5, oinfo["first"], oinfo["last"]),
             oinfo["unplaced"]),
            ("Резултат по ОПР − текуща печалба (загуба) в баланса",
             f"ROUND({q(OPR)}!C{oform['result']}-{q(BAL)}!C{br['П-А-VI']},2)",
             o["values"]["result"] - cur.get("П-А-VI", ZERO)),
        ]
    first = hr + 1
    for label, formula, value in items:
        r = ws.next_row
        ws.set(r, 1, label, bk.text)
        ws.set(r, 2, X.Formula(formula, value), bk.money)
        ok = abs(Decimal(value)) < Decimal("0.005")
        ws.set(r, 3, X.Formula(f'IF(ABS(B{r})<0.005,"✓","✗")', "✓" if ok else "✗"), bk.bold)
    last = ws.next_row - 1
    ws.highlight(f"C{first}:C{last}", f'C{first}="✗"', bk.bad)
    ws.highlight(f"C{first}:C{last}", f'C{first}="✓"', bk.good)
    ws.skip()
    ws.append(["При съставянето (✓ наред, ✗ за оправяне, ? за сведение или за потвърждение)", None, None],
              style=bk.head)
    for c in model["checks"]:
        mark = {True: "✓", False: "✗", None: "?"}[c["ok"]]
        ws.append([f"[{c['group']}] {c['text']}", None, mark], styles=[bk.wrap, None, bk.bold])
    ws.widths.update({1: 110, 2: 16, 3: 10})
    return {"first": first, "last": last}


def _guide(bk, ws, model, jinfo):
    lines = [
        (f"{model['firm']} — съпоставяне на отчетите {R.bg_date(model['start'])} – {R.bg_date(model['end'])}", bk.title),
        ("Тази работна книга показва как всяка сума от баланса и ОПР се получава от книгите — и позволява да се "
         "смени редът, в който отива.", bk.wrap),
        (None, None),
        ("Как се чете", bk.bold),
        (f"1. „{JOUR}“ — статиите от хронологията за периода, ред по ред." if jinfo["has"] else
         f"1. „{JOUR}“ — празен: не е дадена хронология за периода (ОПР не е съставен).", bk.wrap),
        (f"2. „{OV}“ — ведомостта, както е изнесена, и до нея началните салда плюс оборотите от хронологията; "
         "разликата между двете е нула, когато ведомостта е точно начални салда + хронология.", bk.wrap),
        (f"3. „{MAPB}“ — всяка сметка (или контрагент, или сума, отделена от счетоводителя) със салдото си към "
         "двете дати и реда от баланса. Активът взема салдото със знака му, пасивът — с обратния.", bk.wrap),
        (f"4. „{CORR}“ и „{MAPO}“ — двойките сметки от хронологията и редът от ОПР за всяка сметка, страна и "
         "насрещна сметка.", bk.wrap),
        (f"5. „{BAL}“ и „{OPR}“ — отчетите като формули по колоната „Ред“. „{CHECK}“ — проверките като формули "
         "и бележките при съставянето.", bk.wrap),
        (None, None),
        ("Как се променя", bk.bold),
        ("• Жълтите клетки „Ред“ имат падащ списък (листът „Редове“). Сменете реда — отчетите и контролите се "
         "преизчисляват. Оранжево = различно от предложеното от плъгина.", bk.wrap),
        ("• В ОПР „Посока“ казва коя страна на сметката прибавя към реда; ако преместите ред от разходи в приходи, "
         "сменете и нея.", bk.wrap),
        ("• Правилото за баланса е за сметката (или контрагента) и страната на салдото — важи и за двете дати; "
         "правилото за ОПР е за двойката сметки — важи и за двете страни.", bk.wrap),
        ("• Върнете файла на Claude: промените стават правила на клиента и следващите отчети ги ползват.", bk.wrap),
        (None, None),
        ("Сумите са до цент. Отчетите в хиляди (със закръглянето) са в другия файл — „Отчети …“.", bk.note),
    ]
    for text, style in lines:
        ws.append([text], style=style)
    ws.widths[1] = 130


# ----------------------------------------------------------------------------- reading the changes back
def _header_row(rows, sheet_name):
    for i, r in enumerate(rows):
        if r and str(r[0] or "").strip() == "Сметка":
            return i
    raise R.E.InputError(f"„{sheet_name}“: няма заглавния ред (Сметка …)")


def _text(v):
    return "" if v is None else str(v).strip()


def _row_key(account, label):
    if label == DIFFERENCE:
        return ("difference", "", "")
    if label.startswith("разпределение → "):
        return ("allocation", account, label.split("→", 1)[1].strip())
    return ("analytic", account, label) if label else ("account", account, "")


def read_back(path, model):
    """The accountant's changes in a Съпоставяне workbook against the plugin's lines (its „по правилата“
    columns): {balance: [...], income: [...], difference: line or None, allocations: [...], conflicts: [...]}.
    A balance's side is the model's (the same books), so the workbook may come back without its values."""
    import tables
    try:
        sheets = {s.name: s.rows for s in tables.load(path)}
    except tables.TableError as e:
        raise R.E.InputError(str(e))
    if MAPB not in sheets or MAPO not in sheets:
        raise R.E.InputError(f"{os.path.basename(path)}: не е работна книга „Съпоставяне“ (няма листове „{MAPB}“ и "
                             f"„{MAPO}“)")
    out = {"balance": [], "income": [], "difference": None, "allocations": [], "conflicts": []}
    sheet, statement = model["data"]["sheet"], model["data"]["statement"]
    items = {}
    for which in ("current", "prior"):
        pool = defaultdict(list)
        for key, item in balance_items(model, which).items():
            pool[key[:3]].append(item)
        items[which] = pool
    taken = defaultdict(int)
    rows = sheets[MAPB]
    chosen = {}
    for r in rows[_header_row(rows, MAPB) + 1:]:
        r = list(r) + [None] * 16
        account, label = _text(r[0]), _text(r[1])
        if not account and not label:
            continue
        base = _row_key(account, label)
        for line_col, default_col, bal_col, which, day in ((5, 12, 4, "current", model["end"]),
                                                            (9, 13, 8, "prior", model["prior_end"])):
            line, default = _text(r[line_col]), _text(r[default_col])
            pool = items[which].get(base, [])
            item = pool[taken[(base, which)]] if taken[(base, which)] < len(pool) else None
            if item is not None:
                taken[(base, which)] += 1
            if line == default:
                continue
            if item is None:
                if r[bal_col] in (None, ""):
                    continue                   # no balance at that date: nothing to place
                out["conflicts"].append(f"{account} {label}: това салдо го няма в книгите — файлът е от други книги?")
                continue
            if line and line != NONE and line not in sheet:
                out["conflicts"].append(f"{account} {label}: „{line}“ не е ред от баланса")
                continue
            change = {"account": account, "analytic": "", "line": line, "was": default, "date": day,
                      "side": ST.side_of(item["value"]), "balance": item["value"]}
            if base[0] == "difference":
                if out["difference"] not in (None, line):
                    out["conflicts"].append("разликата във ведомостта: различни редове към двете дати — изберете един")
                    continue
                out["difference"] = line
            elif base[0] == "allocation":
                change["target"] = base[2]
                out["allocations"].append(change)
            else:
                change["analytic"] = base[2]
                key = (account, base[2], change["side"])
                if key in chosen:
                    if chosen[key] != line:
                        out["conflicts"].append(f"{account}{' ' + label if label else ''}: различни редове към двете "
                                                "дати за едно и също салдо (правилото важи и за двете) — изберете един")
                    continue
                chosen[key] = line
                out["balance"].append(change)
    rows = sheets[MAPO]
    seen = {}
    for r in rows[_header_row(rows, MAPO) + 1:]:
        r = list(r) + [None] * 13
        account, side, counter = _text(r[0]), _text(r[1]), _text(r[2])
        line, direction, default, default_dir = _text(r[5]), _text(r[7]), _text(r[9]), _text(r[10])
        if not account or (line == default and direction == default_dir):
            continue
        if line not in ("", NONE, ST.CHANGE) and line not in statement:
            out["conflicts"].append(f"{account}/{counter}: „{line}“ не е ред от ОПР")
            continue
        if direction not in ("Дт", "Кт"):
            out["conflicts"].append(f"{account}/{counter}: посока „{direction}“ (Дт или Кт)")
            continue
        key = (account, counter)
        if key in seen:
            if seen[key] != (line, direction):
                out["conflicts"].append(f"{account}/{counter}: двете страни са към различни редове — правилото на ОПР "
                                        "е за двойката сметки, изберете един ред")
            continue
        seen[key] = (line, direction)
        out["income"].append({"account": account, "counter": counter, "side": side, "line": line,
                              "direction": direction, "was": default})
    out["doubtful"] = leaving(model, out["income"])
    return out


def leaving(model, income_changes):
    """The lines of entries with several accounts on both sides that the changes take out of the ОПР: the
    rules against their counter-accounts no longer agree (statements.unpaired_lines). The workbook shows
    such a line under its first counter-account and moves it with that row; the engine does not."""
    unpaired = model["opr"].get("unpaired") or []
    if not unpaired or not income_changes:
        return []
    rules = [dict(r) for r in model["client"]["income_rules"]]
    apply_changes({"balance_rules": [], "income_rules": rules, "dates": {}}, {
        "balance": [], "allocations": [], "difference": None, "income": income_changes})
    before = {(x["ref"].get("entry"), x["account"], x["side"]) for x in model["opr"]["doubtful"]}
    _lines, doubtful = ST.unpaired_lines(model["data"], unpaired, rules, model["names"])
    return [x for x in doubtful if (x["ref"].get("entry"), x["account"], x["side"]) not in before]


def describe_changes(changes):
    lines = []
    for c in changes["balance"]:
        lines.append(f"баланс: {c['account']}{' ' + c['analytic'] if c['analytic'] else ''} ({c['side']} салдо) "
                     f"{c['was'] or 'без ред'} → {c['line'] or 'без ред'} (от колоната към {R.bg_date(c['date'])}; "
                     "важи за двете дати)")
    for c in changes["allocations"]:
        lines.append(f"разпределение към {R.bg_date(c['date'])}: {c['account']} {c['target']} → {c['line']}")
    if changes["difference"] is not None:
        lines.append(f"разликата във ведомостта → {changes['difference'] or 'не се отнася'}")
    for c in changes["income"]:
        lines.append(f"ОПР: {c['account']}/{c['counter']} {c['was'] or 'без ред'} → {c['line'] or 'без ред'} "
                     f"(посока {c['direction']}; важи за двете страни)")
    for x in changes.get("doubtful", []):
        lines.append(f"! статия {x['ref'].get('id')}/{x['ref'].get('no')}: {x['side']} {x['account']} {R._fmt(x['amount'])} "
                     f"е срещу {', '.join(x['counters'])} — с промяната редовете срещу тях се различават и сумата няма "
                     f"да е в ОПР (в съпоставянето е под {x['counters'][0]}). Изберете един ред за {x['account']} срещу "
                     "всички тях (правило без насрещна сметка във файла на клиента) или оставете стария.")
    for c in changes["conflicts"]:
        lines.append(f"! {c}")
    return "\n".join(lines) if lines else "Няма промени спрямо правилата."


def apply_changes(client, changes):
    """The changes as the client's rules; a later rule for the same account (and analytic, side or counter)
    replaces an earlier one. Conflicts are left out."""
    def upsert(pool, rule, keys):
        for i, r in enumerate(pool):
            if all((r.get(k) or "") == (rule.get(k) or "") for k in keys):
                pool[i] = rule
                return
        pool.append(rule)
    for c in changes["balance"]:
        rule = {"account": c["account"], "side": c["side"], "level": "", "target": c["line"] or NONE,
                "analytic": c["analytic"], "check": "", "note": "от съпоставянето"}
        upsert(client["balance_rules"], rule, ("account", "side", "analytic"))
    for c in changes["allocations"]:
        d = client["dates"].get(c["date"].isoformat())
        if d:
            d["allocations"] = [(a, c["line"] if (a, t) == (c["account"], c["target"]) else t, x)
                                for a, t, x in d["allocations"]]
    if changes["difference"] is not None:
        client["difference_line"] = changes["difference"] if changes["difference"] not in ("", NONE) else None
    for c in changes["income"]:
        rule = {"account": c["account"], "counter": c["counter"], "direction": c["direction"],
                "target": c["line"] or NONE, "check": "", "note": "от съпоставянето"}
        upsert(client["income_rules"], rule, ("account", "counter"))
    return client
