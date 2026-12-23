#!/usr/bin/env python3
"""report — the баланс and the ОПР of a period, in the three outputs.

    python report.py ОВ.XLS Хронология.XLS [Хронология_2.XLS …] [ГК.XLS] --out ПАПКА
                     [--clients scheti-clients --eik 123456786] [--to 2026-09-30] [--only forms,mapping,explorer] [--json]
    python report.py … --only cashflow | equity | fixed-assets | ratios      one of the separate reports
    python report.py … --only god | notes      a yearly report, from the checked ГФО
    python report.py ОВ.XLS Хронология.XLS --clients scheti-clients --eik 123456786 --read-back Съпоставяне.xlsx [--save]
    python report.py ОВ.XLS Хронология.XLS --clients scheti-clients --eik 123456786 --checked Отчети.xlsx [--by ИМЕ]
                     [--notes-ok] [--save]
    python report.py … --clients scheti-clients --eik 123456786 --only notes --answers отговори.json [--save]
    (--client reporting.json names the client's file directly, as before)

The outputs (reporting/references/outputs.md):
  forms     „Отчети … .xlsx“ — the official forms (баланс, ОПР) in thousands and to the cent, with the
            comparatives, the sheet „Изчисления“ (every line: the accounts it is made of, the exact sum, the
            thousands, the rounding correction) and „Контроли“;
  mapping   „Съпоставяне … .xlsx“ — the workbook the accountant confirms: the оборотна ведомост rebuilt from
            the хронология, every account (or partner) with the line it goes to as a drop-down, the forms
            as formulas over those choices, the checks as formulas;
  explorer  „Разгъваем отчет … .html“ — one page that opens offline: every line opens to its accounts, an
            account to its partners and months, down to the entries and the documents.
The separate reports, each only when --only names it (each a workbook with live formulas):
  cashflow      „Парични потоци … .xlsx“ — the ОПП by the direct method (cashflow.py);
  equity        „Собствен капитал … .xlsx“ — the ОСК (equity.py);
  fixed-assets  „Дълготрайни активи … .xlsx“ — the справка for the non-current assets (fixed_assets.py);
  ratios        „Показатели … .xlsx“ — the economic ratios (ratios.py).
The yearly reports, only from a ГФО the accountant checked, at 31.12.:
  god           „ГОД … .xlsx“ — справки 4–8 of the yearly report to НСИ (god.py);
  notes         „Приложение … .docx“ — приложението към ГФО (notes.py), with the questions it asks. The answers come with
                --answers (a JSON file), or with the document given back (--checked). --last-year: the exports of the year
                before (once for each file), for the comparatives of its finer rows.

The client's own choices are one file (reporting.json, in the client's folder): rules that win over the
typical ones, where the ведомост's opening difference goes, and per balance date the amounts no export
holds — an account split by amount, the part of a liability due after one year, the ОПР of the year before.
--read-back takes the workbook back after the accountant changed lines: the changes become the client's
rules (shown, and written with --save).
--checked takes „Отчети“ (or a separate report) back after the accountant went through it: the same figures
are recorded as checked, a difference is listed and nothing is recorded (returned.py). A report built later
keeps the checked thousands while its amounts are the same, and says so when they are not (checked.py).

With --clients and --eik the client's file is scheti-clients/<ЕИК>/reporting.json (a client's first report
uses the typical rules), and every run is recorded in the client's history, reporting-history.jsonl: a
report built, a workbook read back, rules saved, files it could not read, a failure (report_log.py).

Every figure comes from the books and the client's file; nothing is typed. Exit 0, 2 on an input error, and
1 from --checked when nothing was recorded.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import re
import sys
import zipfile
from collections import defaultdict
from decimal import Decimal, InvalidOperation

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)
import annual  # noqa: E402
import books  # noqa: E402
import checked as CH  # noqa: E402
import rounding  # noqa: E402
import statements as ST  # noqa: E402
import report_log as LOG  # noqa: E402
import scheti_engine as E  # noqa: E402

ZERO = Decimal(0)
RATE = Decimal("1.95583")              # лева for one euro (ЗВЕРБ)
CENT = Decimal("0.01")
OUTPUTS = ("forms", "mapping", "explorer")                            # built when --only is left out
EXTRA = ("cashflow", "equity", "fixed-assets", "ratios")              # only when --only names them
YEARLY = ("god", "notes")                                             # the same, of a whole year with a checked ГФО
MODULES = {"forms": "forms", "mapping": "workbook", "explorer": "explorer", "cashflow": "cashflow",
           "equity": "equity", "fixed-assets": "fixed_assets", "ratios": "ratios", "god": "god", "notes": "notes"}


# ----------------------------------------------------------------------------- the client's file
def _dec(v, what):
    try:
        return Decimal(str(v).replace(" ", "").replace(",", "."))
    except (InvalidOperation, ValueError):
        raise E.InputError(f"{what}: „{v}“ не е сума")


def load_client(path=None, data=None):
    """The client's choices: {firm, eik, compiler, manager, difference_line, balance_rules, income_rules,
    dates: {iso date: {allocations: [(account, target, amount)], over1: {line: amount}, currency,
    opr: {line: amount}, opr_note, opr_currency}}} — amounts as Decimal; every line checked against the forms."""
    raw = {}
    if path:
        if not os.path.exists(path):
            raise E.InputError(f"няма файла на клиента {path}")
        with open(path, encoding="utf-8") as f:
            raw = json.load(f)
    data = data or ST.load_data()
    sheet, statement = data["sheet"], data["statement"]
    out = {"file": path, "firm": raw.get("firm", ""), "eik": str(raw.get("eik", "") or ""),
           "compiler": raw.get("compiler", ""), "manager": raw.get("manager", ""),
           "difference_line": raw.get("difference_line") or None, "balance_rules": [], "income_rules": [],
           "cash_flow_rules": [], "equity_rules": [], "asset_rules": [],
           "cash_flow_asset_vat": raw.get("cash_flow_asset_vat") or "", "dates": {}}
    if out["cash_flow_asset_vat"] not in ("", "А-1", "Б-1"):
        raise E.InputError(f"cash_flow_asset_vat „{out['cash_flow_asset_vat']}“: Б-1 (ДДС-то върви с актива) или А-1")
    extra = _extra_codes() if any(raw.get(k) for k in ("cash_flow_rules", "equity_rules")) or any(
        d.get("cash_flow") or d.get("cash_flow_parts") for d in (raw.get("dates") or {}).values()) else None
    if out["difference_line"] and out["difference_line"] not in sheet:
        raise E.InputError(f"difference_line „{out['difference_line']}“ не е ред от баланса")
    for r in raw.get("balance_rules", []):
        rule = {"account": str(r["account"]).strip(), "side": r.get("side") or "±", "level": r.get("level", ""),
                "target": r["target"], "check": r.get("check", ""), "note": r.get("note", ""),
                "analytic": r.get("analytic", "")}
        if rule["target"] != "—" and rule["target"] not in sheet:
            raise E.InputError(f"правило за {rule['account']}: „{rule['target']}“ не е ред от баланса")
        if rule["side"] not in ("Дт", "Кт", "±"):
            raise E.InputError(f"правило за {rule['account']}: страна „{rule['side']}“ (Дт, Кт или ±)")
        out["balance_rules"].append(rule)
    for r in raw.get("income_rules", []):
        rule = {"account": str(r["account"]).strip(), "counter": str(r.get("counter", "") or "").strip(),
                "direction": r.get("direction") or "Дт", "target": r["target"], "check": r.get("check", ""),
                "note": r.get("note", "")}
        if rule["target"] not in ("—", ST.CHANGE) and rule["target"] not in statement:
            raise E.InputError(f"правило за {rule['account']}/{rule['counter']}: „{rule['target']}“ не е ред от ОПР")
        out["income_rules"].append(rule)
    for r in raw.get("cash_flow_rules", []):
        rule = {"account": str(r["account"]).strip(), "partner": r.get("partner", ""),
                "direction": r.get("direction") or "±", "line": r["line"], "note": r.get("note", "")}
        if rule["line"] not in extra["cash_flow"]:
            raise E.InputError(f"правило за ОПП за {rule['account']}: „{rule['line']}“ не е ред от ОПП")
        if rule["direction"] not in ("±", "постъпление", "плащане"):
            raise E.InputError(f"правило за ОПП за {rule['account']}: посока „{rule['direction']}“ "
                               "(постъпление, плащане или ±)")
        out["cash_flow_rules"].append(rule)
    for r in raw.get("equity_rules", []):
        rule = {"account": str(r["account"]).strip(), "counter": str(r.get("counter", "") or "").strip(),
                "side": r.get("side") or "±", "row": str(r["row"]), "note": r.get("note", "")}
        if rule["row"] not in extra["equity"]:
            raise E.InputError(f"правило за ОСК за {rule['account']}: „{rule['row']}“ не е ред от ОСК")
        if rule["side"] not in ("Дт", "Кт", "±"):
            raise E.InputError(f"правило за ОСК за {rule['account']}: страна „{rule['side']}“ (Дт, Кт или ±)")
        out["equity_rules"].append(rule)
    for r in raw.get("asset_rules", []):
        rule = {"account": str(r["account"]).strip(), "counter": str(r.get("counter", "") or "").strip(),
                "side": r.get("side") or "±", "column": str(r["column"]), "note": r.get("note", "")}
        if rule["column"] not in _asset_columns(rule["account"]):
            raise E.InputError(f"правило за ДА за {rule['account']}: „{rule['column']}“ не е колона за движенията ѝ "
                               f"({', '.join(_asset_columns(rule['account']))})")
        if rule["side"] not in ("Дт", "Кт", "±"):
            raise E.InputError(f"правило за ДА за {rule['account']}: страна „{rule['side']}“ (Дт, Кт или ±)")
        out["asset_rules"].append(rule)
    for day, d in (raw.get("dates") or {}).items():
        entry = {"allocations": [], "over1": {}, "currency": d.get("currency", ""), "opr": {},
                 "opr_note": d.get("opr_note", ""),
                 "opr_currency": d.get("opr_currency", "EUR"), "cash_flow_parts": [], "cash_flow": {},
                 "cash_flow_currency": d.get("cash_flow_currency", "EUR")}
        for p in d.get("cash_flow_parts") or []:
            if p.get("line") not in extra["cash_flow"]:
                raise E.InputError(f"ОПП на {day}: „{p.get('line')}“ не е ред от ОПП")
            entry["cash_flow_parts"].append({"account": str(p["account"]).strip(), "partner": p.get("partner", ""),
                                             "direction": p.get("direction") or "±", "line": p["line"],
                                             "amount": _dec(p["amount"], f"ОПП на {day}, {p['account']}"),
                                             "note": p.get("note", "")})
        for line, v in (d.get("cash_flow") or {}).items():
            if line not in extra["cash_flow"]:
                raise E.InputError(f"ОПП на {day}: „{line}“ не е ред от ОПП")
            v = v if isinstance(v, dict) else {}
            entry["cash_flow"][line] = {k: _dec(v.get(k) or 0, f"ОПП на {day}, {line}") for k in ("in", "out")}
        for a in d.get("allocations", []):
            account, target, amount = (a["account"], a["target"], a["amount"]) if isinstance(a, dict) else a
            if target not in sheet:
                raise E.InputError(f"разпределение на {account} към „{target}“: не е ред от баланса")
            entry["allocations"].append((str(account), target, _dec(amount, f"разпределение на {account}")))
        for line, amount in (d.get("over1") or {}).items():
            if line not in sheet:
                raise E.InputError(f"над 1 година: „{line}“ не е ред от баланса")
            entry["over1"][line] = _dec(amount, f"над 1 година, {line}")
        for line, amount in (d.get("opr") or {}).items():
            if line not in statement:
                raise E.InputError(f"ОПР на {day}: „{line}“ не е ред от ОПР")
            entry["opr"][line] = _dec(amount, f"ОПР на {day}, {line}")
        out["dates"][str(day)] = entry
    return out


def _asset_columns(account):
    """The columns of the справка за ДА that a movement of the account may take, or „—“ — not a movement."""
    import fixed_assets as FA
    return FA.MOVE_COLS[FA.kind_of(account)] + (FA.NONE,)


def _extra_codes():
    """The lines of the ОПП and the rows of the ОСК a client's rule may name: the ОСК's rows a movement may take
    (not the balances, the result or the sums), or „—“ — not a movement."""
    d = ST._data_dir()
    return {"cash_flow": {r["code"] for r in ST.read_csv(os.path.join(d, "cash-flow.csv")) if r["kind"] == "line"},
            "equity": {r["code"] for r in ST.read_csv(os.path.join(d, "equity.csv"))
                       if r["kind"] == "row" and not r["source"]} | {"—"}}


def save_client(path, client):
    """Writes the client's file back (rules, dates), amounts as text."""
    def plain(rule, keys):
        return {k: rule[k] for k in keys if rule.get(k)}
    raw = {"firm": client.get("firm", ""), "eik": client.get("eik", ""), "compiler": client.get("compiler", ""),
           "manager": client.get("manager", ""), "difference_line": client.get("difference_line") or "",
           "balance_rules": [plain(r, ("account", "side", "level", "target", "analytic", "check", "note"))
                             for r in client["balance_rules"]],
           "income_rules": [plain(r, ("account", "counter", "direction", "target", "check", "note"))
                            for r in client["income_rules"]],
           "cash_flow_rules": [plain(r, ("account", "partner", "direction", "line", "note"))
                               for r in client.get("cash_flow_rules") or []],
           "equity_rules": [plain(r, ("account", "counter", "side", "row", "note"))
                            for r in client.get("equity_rules") or []],
           "asset_rules": [plain(r, ("account", "counter", "side", "column", "note"))
                           for r in client.get("asset_rules") or []],
           "cash_flow_asset_vat": client.get("cash_flow_asset_vat") or "", "dates": {}}
    for key in ("cash_flow_rules", "equity_rules", "asset_rules", "cash_flow_asset_vat"):
        if not raw[key]:
            del raw[key]
    for day, d in sorted(client["dates"].items()):
        given = {k: v for k, v in {
            "allocations": [{"account": a, "target": t, "amount": str(x)} for a, t, x in d["allocations"]],
            "over1": {k: str(v) for k, v in d["over1"].items()}, "currency": d.get("currency", ""),
            "opr": {k: str(v) for k, v in d["opr"].items()},
            "opr_note": d.get("opr_note", ""), "opr_currency": d.get("opr_currency", "") if d["opr"] else "",
            "cash_flow_parts": [{k: str(v) if k == "amount" else v for k, v in p.items() if v}
                                for p in d.get("cash_flow_parts") or []],
            "cash_flow": {k: {x: str(y) for x, y in v.items()} for k, v in (d.get("cash_flow") or {}).items()},
            "cash_flow_currency": d.get("cash_flow_currency", "") if d.get("cash_flow") else ""}.items() if v}
        if given:
            raw["dates"][day] = given
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)      # the client's folder, on the first save
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(raw, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, path)


# ----------------------------------------------------------------------------- the period's ведомост
def period_accounts(book, last):
    """The ведомост's months 0..last as one: {code: {name, opening, debit, credit, closing, months:
    [{name, debit, credit, closing}], analytics: [{name, key, opening, debit, credit, closing}]}}. opening is
    the first month's, closing the last month's; an analytic is matched by its name (and its place among
    analytics of the same name)."""
    ps = book["periods"][:last + 1]
    out = {}
    for i, p in enumerate(ps):
        for code, a in p["accounts"].items():
            acc = out.get(code)
            if acc is None:
                acc = out[code] = {"name": a["name"], "opening": a["opening"] if i == 0 else ZERO, "debit": ZERO,
                                   "credit": ZERO, "closing": ZERO, "months": [], "analytics": {}}
            acc["debit"] += a["debit"]
            acc["credit"] += a["credit"]
            acc["closing"] = a["closing"]
            acc["months"].append({"name": p["name"], "start": p["start"], "end": p["end"], "debit": a["debit"],
                                  "credit": a["credit"], "closing": a["closing"]})
            seen = defaultdict(int)
            for x in a["analytics"]:
                seen[x["name"]] += 1
                key = (x["name"], seen[x["name"]])
                an = acc["analytics"].get(key)
                if an is None:
                    an = acc["analytics"][key] = {"name": x["name"], "key": seen[x["name"]],
                                                  "opening": x["opening"] if i == 0 else ZERO,
                                                  "debit": ZERO, "credit": ZERO, "closing": ZERO}
                an["debit"] += x["debit"]
                an["credit"] += x["credit"]
                an["closing"] = x["closing"]
    for acc in out.values():
        acc["analytics"] = list(acc["analytics"].values())
    return out


def _iso(d):
    return d.isoformat() if d else ""


def bg_date(d):
    return d.strftime("%d.%m.%Y") if d else ""


# ----------------------------------------------------------------------------- the model
def complete_income(statement, values):
    """An article given only by its parts gets their sum (the ОПР of the year before, from the client's file)."""
    rows = {c: r for c, r in statement.items() if r["form"] == "nature"}
    out = dict(values)
    for code in reversed(list(rows)):
        r = rows[code]
        if code in out or r["kind"] in ("section", "total", "result"):
            continue
        parts = [c for c, x in rows.items() if x["parent"] == code and x["kind"] not in ("incl", "total", "result")]
        if any(c in out for c in parts):
            out[code] = sum((out.get(c, ZERO) for c in parts), ZERO)
    return out


def in_currency(amount, given, report):
    """An amount of the client's file in the report's currency. Leva are converted, line by line (ЗВЕРБ т. 4.3,
    4.5), only for a report in euro: one until 2025 is in leva, and so are the amounts given for it."""
    if report == "EUR" and (given or "").upper() in ("BGN", "ЛВ", "ЛВ."):
        return (amount / RATE).quantize(CENT)
    return amount


def as_given(amount, given, report):
    """The other way round: an amount of the report as the client's file has it for a date given in leva."""
    if report == "EUR" and (given or "").upper() in ("BGN", "ЛВ", "ЛВ."):
        return (amount * RATE).quantize(CENT)
    return amount


def given_for(client, day, currency):
    """What the client's file gives for a balance date, its amounts in the report's currency."""
    d = client["dates"].get(_iso(day)) or {"allocations": [], "over1": {}, "opr": {}}
    c = d.get("currency")
    return {**d, "allocations": [(a, t, in_currency(x, c, currency)) for a, t, x in d["allocations"]],
            "over1": {k: in_currency(v, c, currency) for k, v in d["over1"].items()}}


def prior_income(data, client_date, currency="EUR"):
    """The ОПР of the year before from the client's file: {line: amount in the report's currency}. The amounts
    are the form's: an article with its parts."""
    if not client_date or not client_date["opr"]:
        return None
    values = {line: in_currency(amount, client_date.get("opr_currency"), currency)
              for line, amount in client_date["opr"].items()}
    return ST.results(data, complete_income(data["statement"], values))


def _income_lines(statement, values):
    return {c: v for c, v in values.items() if c in statement and statement[c]["form"] == "nature"}


def build(book, journal=None, ledger=None, client=None, until=None, data=None):
    """Everything the three outputs show. book: books.read_trial_book; journal: books.read_journals;
    ledger: books.read_ledger; client: load_client(); until: the last month's end (a date) or None for the
    ведомост's last month."""
    data = data or ST.load_data()
    client = client or load_client(data=data)
    periods = book["periods"]
    last = len(periods) - 1
    if until:
        found = [i for i, p in enumerate(periods) if p["end"] == until]
        if not found:
            raise E.InputError(f"няма месец, който да свършва на {bg_date(until)}, във ведомостта "
                               f"({', '.join(bg_date(p['end']) for p in periods)})")
        last = found[0]
    first, final = periods[0], periods[last]
    start, end = first["start"], final["end"]
    prior_end = start - _dt.timedelta(days=1) if start else None
    currency = "EUR" if end and end.year >= 2026 else "BGN"
    cur_in, pri_in = given_for(client, end, currency), given_for(client, prior_end, currency)

    # do the books agree
    sub = dict(book, periods=periods[:last + 1])
    problems = list(book["problems"]) + (ledger["problems"] if ledger else []) + (journal["problems"] if journal else [])
    agreement = books.agree(sub, ledger if ledger and ledger["end"] and ledger["end"] <= end else None, journal)

    # the баланс at the end and at the start (the comparative column)
    rules = client["balance_rules"]
    bal = ST.balance(data, ST.closing_accounts(book, last), rules, cur_in["allocations"], client["difference_line"])
    bal0 = ST.balance(data, ST.closing_accounts(book, 0, "opening"), rules, pri_in["allocations"],
                      client["difference_line"])

    # the ОПР of the period
    source, pairs, lines, doubtful, unpaired = None, [], [], [], []
    accounts = period_accounts(book, last)
    names = {code: a["name"] for code, a in accounts.items()}
    if journal is not None:
        source = "хронология"
        pairs, unpaired = ST.journal_pairs(journal, start, end)
        lines, doubtful = ST.unpaired_lines(data, unpaired, client["income_rules"], names)
    elif ledger is not None and ledger["start"] == start and ledger["end"] == end:
        source = "главна книга"
        pairs = ST.ledger_pairs(ledger)
    opr = ST.income(data, pairs, client["income_rules"], lines, names) if source else None
    opr_values = ST.results(data, opr["values"]) if opr else None
    opr0_values = prior_income(data, pri_in, currency)

    # in thousands: the largest remainder, or a checked report's own thousands while its amounts are these
    sheet, statement = data["sheet"], data["statement"]

    def balance_k(values, over1, *checked):
        amounts = rounding.balance_atoms(sheet, values, over1) + rounding.balance_parts(sheet, values, over1)
        return rounding.balance_thousands(sheet, values, over1, kept=CH.thousands(client, amounts, *checked))

    def income_k(values, *checked):
        if not values:
            return None
        amounts = rounding.income_atoms(statement, values) + rounding.income_parts(statement, values)
        k = rounding.income_thousands(statement, values, kept=CH.thousands(client, amounts, *checked))
        k["values"] = ST.results(data, {c: Decimal(v) for c, v in k["lines"].items()})
        return k

    k_bal = balance_k(bal["values"], cur_in["over1"], (end, "balance"))
    k_bal0 = balance_k(bal0["values"], pri_in["over1"], (end, "balance_prior"), (prior_end, "balance"))
    k_opr = income_k(opr_values, (end, "opr"))
    k_opr0 = income_k(opr0_values, (end, "opr_prior"), (prior_end, "opr"))

    model = {
        "firm": client.get("firm") or book["firm"], "eik": client.get("eik", ""),
        "compiler": client.get("compiler", ""), "manager": client.get("manager", ""),
        "start": start, "end": end, "prior_end": prior_end, "months": [p["name"] for p in periods[:last + 1]],
        "periods": [{"name": p["name"], "start": p["start"], "end": p["end"]} for p in periods[:last + 1]],
        "currency": currency,
        "files": {"ведомост": book["file"], "хронология": ", ".join(journal["files"]) if journal else "",
                  "главна книга": ledger["file"] if ledger else ""},
        "client_file": client.get("file") or "", "client": client, "data": data,
        "balance": {"current": bal, "prior": bal0, "thousands": k_bal, "prior_thousands": k_bal0,
                    "over1": cur_in["over1"], "prior_over1": pri_in["over1"],
                    "allocations": cur_in["allocations"], "prior_allocations": pri_in["allocations"]},
        "opr": {"source": source, "current": opr, "values": opr_values, "thousands": k_opr,
                "prior_values": opr0_values, "prior_thousands": k_opr0, "prior_note": pri_in.get("opr_note", ""),
                "doubtful": doubtful, "pairs": pairs, "lines": lines, "unpaired": unpaired},
        "accounts": accounts, "names": names,
        "entries": [(i, e) for i, e in enumerate(journal["entries"])
                    if (d := books.entry_day(e)) and start <= d <= end] if journal else [],
        "problems": problems, "agreement": agreement,
    }
    model["checks"] = checks(model)
    return model


# ----------------------------------------------------------------------------- the checks
def _fmt(x):
    x = Decimal(x)
    s = f"{abs(x):,.2f}".replace(",", " ").replace(".", ",")
    return ("-" if x < 0 else "") + s


def checks(model):
    """[{group, ok (True / False / None for information), text}] — what the outputs show under „Контроли“; prior
    marks a check of the comparative column alone."""
    out = []

    def add(group, ok, text, prior=False):
        out.append({"group": group, "ok": ok, "text": text, **({"prior": True} if prior else {})})

    sheet = model["data"]["sheet"]
    bal, bal0 = model["balance"]["current"], model["balance"]["prior"]
    k, k0 = model["balance"]["thousands"], model["balance"]["prior_thousands"]
    end, prior_end = bg_date(model["end"]), bg_date(model["prior_end"])
    # the books
    kinds = defaultdict(list)
    for c in model["agreement"]:
        kinds[c["kind"]].append(c)
    journal_bad = any(k.startswith("journal-turnover") or k.startswith("trial-") and k not in ("trial-opening", "trial-analytics")
                      for k in kinds)
    if not model["agreement"]:
        add("книгите", True, "ведомостта, хронологията и главната книга се засичат до цент")
    for kind, items in kinds.items():
        if kind == "journal-outside":
            add("книгите", None, items[0]["text"] + " — не са в отчета")
        elif kind == "trial-opening":
            amounts = sorted({str(c["amount"]) for c in items})
            add("книгите", None, f"началните салда във ведомостта не са равни: {', '.join(amounts)} (Дт − Кт) — "
                "разликата от превалутирането (ВО-06)")
        elif kind == "trial-analytics":
            add("книгите", None, "аналитичностите не дават салдото на сметката (сметката е взета цяла): "
                + ", ".join(sorted({c["account"] for c in items})))
        elif kind == "journal-unpaired":
            add("книгите", None, items[0]["text"])
        elif kind.startswith("ledger") and model["files"]["хронология"] and not journal_bad:
            add("книгите", None, f"главната книга се различава ({kind}: {len(items)}) — изглежда е от друг момент; "
                "отчетите са от ведомостта и хронологията, които се засичат: " + "; ".join(c["text"] for c in items[:2])
                + (" …" if len(items) > 2 else ""))
        else:
            add("книгите", False, f"{kind}: {len(items)} — " + "; ".join(c["text"] for c in items[:3])
                + (" …" if len(items) > 3 else ""))
    if model["files"]["хронология"]:
        if not any(c["kind"].startswith("journal-turnover") for c in model["agreement"]):
            add("книгите", True, "хронологията дава оборотите на всяка сметка за всеки месец (ведомостта = "
                "начални салда + хронология)")
    for p in model["problems"]:
        add("книгите", False, p)
    # the баланс
    for label, b, kk, day in (("текущ", bal, k, end), ("предходен", bal0, k0, prior_end)):
        a, p, before = b["values"].get("А", ZERO), b["values"].get("П", ZERO), b is bal0
        add("баланс", a == p, f"към {day}: сума на актива {_fmt(a)} = сума на пасива {_fmt(p)}" if a == p else
            f"към {day}: сума на актива {_fmt(a)} ≠ сума на пасива {_fmt(p)} (разлика {_fmt(a - p)})", before)
        add("баланс", kk["totals"]["А"] == kk["totals"]["П"],
            f"към {day} в хиляди: актив {kk['totals']['А']} = пасив {kk['totals']['П']}" if kk["totals"]["А"] == kk["totals"]["П"]
            else f"към {day} в хиляди: актив {kk['totals']['А']} ≠ пасив {kk['totals']['П']}", before)
        if b["difference"]:
            placed = model["client"]["difference_line"]
            add("баланс", None, f"към {day}: разликата в оборотната ведомост {_fmt(b['difference'])} е "
                + (f"в ред {placed}" if placed else "показана, не е отнесена (ВО-06)"))
        for u in b["unmapped"]:
            add("баланс", False, f"към {day}: без правило — {u['account']} {u.get('analytic', '')} {_fmt(u['amount'])}",
                before)
        corr = [x for x in kk["atoms"] if x["correction"]]
        if corr:
            add("баланс", None, f"към {day}: корекции от закръглянето — " + ", ".join(
                f"{x['line']}{' ' + x['due'] + ' 1 г.' if x['due'] else ''} {x['correction']:+d}" for x in corr))
    for c in sorted(set(bal["checks"]) | set(bal0["checks"])):
        add("за потвърждение", None, c)
    grouped = {}
    for which, b in (("current", bal), ("prior", bal0)):
        for c in b["confirm"]:
            g = grouped.setdefault((c["rule"], c["note"], c["target"]), {"accounts": set(), "analytics": []})
            g["accounts"].add(c["account"])
            if c["analytic"] and c["analytic"] not in g["analytics"]:
                g["analytics"].append(c["analytic"])
    for (rule, note, target), g in sorted(grouped.items()):
        names = g["analytics"]
        more = (f" — {len(names)} аналитичности: " + ", ".join(names[:6]) + (" …" if len(names) > 6 else "")) if names else ""
        add("за потвърждение", None, f"{', '.join(sorted(g['accounts']))} → {target}: {note}{more}")
    # the ОПР
    opr = model["opr"]
    if opr["values"] is None:
        add("ОПР", False, "няма хронология (нито главна книга за същия период) — ОПР не е съставен")
    else:
        result = opr["values"]["result"]
        current = bal["values"].get("П-А-VI", ZERO)
        add("ОПР", result == current, f"резултатът по ОПР {_fmt(result)} = текущата печалба (загуба) в баланса "
            f"{_fmt(current)}" if result == current else
            f"резултатът по ОПР {_fmt(result)} ≠ текущата печалба (загуба) в баланса {_fmt(current)}")
        kr, kc = opr["thousands"]["values"]["result"], k["lines"].get("П-А-VI", 0)
        add("ОПР", kr == kc, f"в хиляди: {kr} и {kc}")
        for u in opr["current"]["unmapped"]:
            add("ОПР", False, f"без правило — {u['side']} {u['account']} / {u['counter']} {_fmt(u['amount'])}")
        for x in opr["doubtful"]:
            add("ОПР", False, f"{x['side']} {x['account']} {_fmt(x['amount'])} в статия {x['ref']['id']}/{x['ref']['no']} "
                f"срещу {', '.join(x['counters'])}: редът зависи от насрещната сметка — не е в ОПР")
        for c in opr["current"]["checks"]:
            add("за потвърждение", None, c)
        corr = [x for x in opr["thousands"]["atoms"] if x["correction"]]
        if corr:
            add("ОПР", None, "корекции от закръглянето — " + ", ".join(f"{x['line']} {x['correction']:+d}" for x in corr))
    if opr["prior_values"] is None:
        add("ОПР", None, "предходната година на ОПР е празна: дайте миналогодишния ОПР (dates." +
            _iso(model["prior_end"]) + ".opr във файла на клиента)")
    else:
        r0, c0 = opr["prior_values"]["result"], bal0["values"].get("П-А-VI", ZERO)
        in_k = not any(v % 1000 for v in opr["prior_values"].values())       # the client's file has it in thousands
        add("ОПР", None if abs(r0 - c0) <= (1000 if in_k else CENT) else False,
            f"предходната година: резултатът по ОПР {_fmt(r0)}{' (даден е в хиляди)' if in_k else ''}, а печалбата "
            f"(загубата) в баланса {_fmt(c0)}", True)
        kr0, kc0 = opr["prior_thousands"]["values"]["result"], k0["lines"].get("П-А-VI", 0)
        add("ОПР", kr0 == kc0, f"предходната година в хиляди: {kr0} и {kc0}", True)
    # the client's file: amounts for a date before the euro, in a report in euro
    given = model["client"]["dates"].get(_iso(model["prior_end"])) or {}
    if (model["currency"] == "EUR" and model["prior_end"] and model["prior_end"].year < 2026
            and (given.get("allocations") or given.get("over1")) and not given.get("currency")):
        add("за потвърждение", None, f"сумите към {prior_end} във файла на клиента (разпределения, част над 1 година) "
            f"са приети в евро; ако са в лева, там се пише dates.{_iso(model['prior_end'])}.currency = BGN")
    # the ГФО the accountant checked
    out += CH.check(model)
    return out


# ----------------------------------------------------------------------------- outputs
def _safe(name):
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .") or "клиент"


def output_names(model):
    firm = _safe(model["firm"])
    day = _iso(model["end"])
    return {"forms": f"Отчети {firm} {day}.xlsx", "mapping": f"Съпоставяне {firm} {day}.xlsx",
            "explorer": f"Разгъваем отчет {firm} {day}.html", "cashflow": f"Парични потоци {firm} {day}.xlsx",
            "equity": f"Собствен капитал {firm} {day}.xlsx", "fixed-assets": f"Дълготрайни активи {firm} {day}.xlsx",
            "ratios": f"Показатели {firm} {day}.xlsx", "god": f"ГОД {firm} {model['end'].year}.xlsx",
            "notes": f"Приложение {firm} {model['end'].year}.docx"}


def _as_written(path):
    """Is a workbook or a document still as the plugin wrote it? Another program that saves it puts its own name in it."""
    try:
        with zipfile.ZipFile(path) as z:
            return b"<Application>scheti</Application>" in z.read("docProps/app.xml")
    except PermissionError:
        return True                                              # open: writing over it says so
    except (OSError, KeyError, zipfile.BadZipFile):
        return False


def write_outputs(model, folder, which=OUTPUTS):
    """{output: its path}. A workbook or a document the accountant saved is theirs: it stays, and the new one is „… (2)“."""
    import importlib
    os.makedirs(folder, exist_ok=True)
    names = output_names(model)
    done = {}
    for kind in which:
        path, n = os.path.join(folder, names[kind]), 1
        while path.endswith((".xlsx", ".docx")) and os.path.exists(path) and not _as_written(path):
            n += 1
            path = os.path.join(folder, f"{names[kind][:-5]} ({n}){names[kind][-5:]}")
        try:
            importlib.import_module(MODULES[kind]).write(model, path)
        except PermissionError:
            raise E.InputError(f"{os.path.basename(path)} е отворен ({'Word' if path.endswith('.docx') else 'Excel'}?) — затворете го и пуснете отново")
        done[kind] = path
    return done


def load_books(files):
    book = ledger = None
    jfiles = []
    for f in files:
        kind, rep = books.load_any(f)
        if kind == "trial-book":
            if book is not None:
                raise E.InputError("две оборотни ведомости — дайте една")
            book = rep
        elif kind == "ledger":
            ledger = rep
        else:
            jfiles.append(f)
    if book is None:
        raise E.InputError("нужна е оборотната ведомост (Аналитична оборотна ведомост, лист за всеки месец)")
    return book, (books.read_journals(jfiles) if jfiles else None), ledger


def summary(model, done=None):
    lines = [f"{model['firm']}: {bg_date(model['start'])} – {bg_date(model['end'])} "
             f"(сравнителни данни към {bg_date(model['prior_end'])}), суми в {model['currency']}"]
    b, k = model["balance"]["current"]["values"], model["balance"]["thousands"]
    lines.append(f"Баланс: актив {_fmt(b.get('А', 0))} ({k['totals']['А']} хил.), пасив {_fmt(b.get('П', 0))}")
    if model["opr"]["values"]:
        v = model["opr"]["values"]
        lines.append(f"ОПР ({model['opr']['source']}): приходи {_fmt(v.get('П-общо', 0))}, разходи {_fmt(v.get('Р-общо', 0))}, "
                     f"резултат {_fmt(v['result'])}")
    bad = [c for c in model["checks"] if c["ok"] is False]
    info = [c for c in model["checks"] if c["ok"] is None]
    seen = bool(done) and set(done) <= set(YEARLY)              # a yearly report: the accountant went through them with the ГФО
    lines.append(f"Контроли: {sum(1 for c in model['checks'] if c['ok'])} наред, {len(bad)} за оправяне, "
                 f"{len(info)} за сведение" + (" — казани са с ГФО, който е прегледан" if seen and info else ""))
    for c in bad:
        lines.append(f"  ! [{c['group']}] {c['text']}")
    for c in info if not seen else ():
        lines.append(f"  ? [{c['group']}] {c['text']}")
    for kind, rep in (model.get("reports") or {}).items():
        lines += rep["headline"] + rep.get("questions", [])
        bad_r = [c for c in rep["checks"] if c["ok"] is False]
        info_r = [c for c in rep["checks"] if c["ok"] is None]
        lines.append(f"Контроли на {kind}: {sum(1 for c in rep['checks'] if c['ok'])} наред, {len(bad_r)} за оправяне, "
                     f"{len(info_r)} за сведение")
        lines += [f"  ! [{c['group']}] {c['text']}" for c in bad_r]
        lines += [f"  ? [{c['group']}] {c['text']}" for c in info_r if not c.get("told")]      # told: among the questions, in full
    names = output_names(model)
    for kind, path in (done or {}).items():
        lines.append(f"{kind}: {path}" + ("" if os.path.basename(path) == names[kind] else
                                          f" („{names[kind]}“ е запазван от счетоводителя и остава, както е)"))
    return "\n".join(lines)


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("files", nargs="+")
    ap.add_argument("--client", help="the client's file (reporting.json)")
    ap.add_argument("--to", help="the report's date: the end of a month in the ведомост (YYYY-MM-DD)")
    ap.add_argument("--out", help="where to write the outputs (a folder)")
    ap.add_argument("--only", help="forms, mapping, explorer (comma-separated; the three by default), or a separate "
                    "report: cashflow, equity, fixed-assets, ratios; after a checked ГФО: god, notes")
    ap.add_argument("--read-back", help="a Съпоставяне workbook the accountant changed")
    ap.add_argument("--checked", action="append", metavar="ФАЙЛ", help="a report the accountant went through and gives "
                    "back („Отчети“, „Собствен капитал“, „Парични потоци“, „Дълготрайни активи“; once for each file): "
                    "compared with the exports and recorded as checked; or „ГОД“ and „Приложение“ with their answers; with "
                    "--clients and --eik")
    ap.add_argument("--answers", metavar="ФАЙЛ", help="with --only notes: the accountant's answers, a JSON file (notes.py)")
    ap.add_argument("--last-year", action="append", metavar="ФАЙЛ", help="with --only notes: the ведомост and the хронология of "
                    "the year before (once for each file), for the comparatives no other place has")
    ap.add_argument("--by", help="with --checked: who went through it")
    ap.add_argument("--notes-ok", action="store_true", help="with --checked: the texts and comments left in the workbook "
                    "were read and ask for no change")
    ap.add_argument("--save", action="store_true", help="with --read-back, --checked, --answers or --last-year: write the changes (what no "
                    "export holds) into the client's file")
    ap.add_argument("--clients", help="the scheti-clients folder: with --eik the client's file is "
                    "<clients>/<ЕИК>/reporting.json (a new client: the typical rules), and every run is recorded in "
                    "the client's history (report_log.py)")
    ap.add_argument("--eik", help="the client's ЕИК, with --clients")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    root, eik, new_client = client_place(a)
    try:
        return run(a, root, eik, new_client)
    except E.InputError as e:
        if root:
            LOG.record(root, eik, LOG.error_entry(a.files, e))
        raise
    except Exception as e:
        if root:
            LOG.record(root, eik, LOG.error_entry(a.files, e, crashed=True))
        raise


def client_place(a):
    """(the scheti-clients folder, the ЕИК, a new client?) — where the client's file is and where the run is
    recorded: --clients with --eik, or a --client file in its client's folder; (None, None, False) otherwise."""
    if a.clients or a.eik:
        if a.client:
            raise E.InputError("дайте или --client, или --clients с --eik")
        if not (a.clients and a.eik):
            raise E.InputError("--clients и --eik вървят заедно: папката scheti-clients и ЕИК на клиента")
        root, eik = os.path.abspath(a.clients), LOG.eik_of(a.eik)
        a.client = os.path.join(root, eik, LOG.CLIENT_FILE)
        return root, eik, not os.path.exists(a.client)
    if a.client:
        root, eik = LOG.client_of_file(a.client)
        return root, eik, False
    return None, None, False


def run(a, root, eik, new_client):
    data = ST.load_data()
    first_time = bool(a.read_back and a.save and a.client and not os.path.exists(a.client))
    client = load_client(None if first_time or new_client else a.client, data)
    if eik:
        client["eik"] = client.get("eik") or eik
        client["checked"] = CH.load(root, eik)
        client["annual"] = annual.load(root, eik)
    book, journal, ledger = load_books(a.files)
    until = _dt.date.fromisoformat(a.to) if a.to else None
    if a.checked:
        import returned
        return returned.run(a, root, eik, client, lambda: build(book, journal, ledger, client, until, data))
    model = build(book, journal, ledger, client, until, data)
    if a.read_back:
        import workbook
        changes = workbook.read_back(a.read_back, model)
        described = workbook.describe_changes(changes)
        print(described)
        if a.save:
            if not a.client:
                raise E.InputError("--save иска клиента (--clients с --eik, или --client): там се записват правилата")
            workbook.apply_changes(client, changes)
            client["firm"] = client.get("firm") or model["firm"]
            save_client(a.client, client)
            print(f"записано в {a.client}")
        if root:
            _recorded(LOG.record(root, eik, LOG.readback_entry(model, a.read_back, described, bool(a.save))))
        return 0
    which = OUTPUTS if not a.only else tuple(x.strip() for x in a.only.split(",") if x.strip())
    for w in which:
        if w not in OUTPUTS + EXTRA + YEARLY:
            raise E.InputError(f"--only: „{w}“ (forms, mapping, explorer; cashflow, equity, fixed-assets, ratios, god, notes)")
    if a.answers or a.last_year:
        return _yearly_answers(a, root, eik, client, model, which, data)
    done = write_outputs(model, a.out, which) if a.out else {}
    history = LOG.record(root, eik, LOG.report_entry(model, done, a.out)) if root else None
    if a.json:
        print(json.dumps({"firm": model["firm"], "start": _iso(model["start"]), "end": _iso(model["end"]),
                          "balance": model["balance"]["current"]["values"],
                          "opr": model["opr"]["values"], "checks": model["checks"], "outputs": done,
                          "reports": model.get("reports") or {}, "history": history or ""},
                         ensure_ascii=False, default=str, indent=1))
    else:
        print(summary(model, done))
        if new_client:
            print(f"клиент {eik}: още няма свои правила — отчетът е по типичните (файлът с правилата му се "
                  "създава, когато се запишат)")
        if root:
            _recorded(history)
    return 0


def _yearly_answers(a, root, eik, client, model, which, data):
    """--answers and --last-year of the приложение: what the accountant said, what the exports of the year before give."""
    import notes
    if "notes" not in which or not root:
        raise E.InputError("--answers и --last-year са за приложението: --only notes, с --clients и --eik")
    annual.gate(model, notes.NAME)
    if a.last_year:
        def build_last():
            book, journal, ledger = load_books(a.last_year)
            return build(book, journal, ledger, client, None, data)
        new, said = notes.last_year(model, annual.load(root, eik), build_last)
        print(said + (f" и са записани ({annual.save(root, eik, new)})" if a.save else ". НЕ Е ЗАПИСАНО: същата команда със --save"))
        model["client"]["annual"] = new
    return notes.give_back(a, root, eik, model, a.answers, notes.from_file) if a.answers else 0


def _recorded(path):
    if not path:
        print("(историята на клиента не е записана — папката scheti-clients не може да се пише)")


if __name__ == "__main__":
    try:
        sys.exit(main())
    except E.InputError as e:
        print("ГРЕШКА: " + str(e), file=sys.stderr)
        sys.exit(2)
