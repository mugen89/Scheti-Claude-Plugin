#!/usr/bin/env python3
"""checked — the reports the accountant went through and gave back: the record of them, and what the model takes from it.

    scheti-clients/<ЕИК>/reporting-checked.json
    {"reports": {"2026-12-31": {"forms": {"at", "by", "file", "plugin", "exports", "currency", "figures"},
                                "equity": {…}, "cashflow": {…}, "fixed-assets": {…}}}}

A report is recorded by returned.py (report.py --checked) once every figure of the returned workbook is the books'.
figures: {part: {key: [the exact amount, its thousands]}} — the amounts a form is made of (rounding.py's atoms, and
the „в т.ч.“ parts beside them); the lines and the totals are their sums.

The model (report.build) and the separate reports take the thousands from here while the amounts are the same, so a
report built again shows the accountant's own rounding. When an amount is another by now, the record no longer holds:
„Контроли“ says which (check), and what starts from the checked ГФО — ГОД, ГДД — is refused (need).
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import sys
from decimal import Decimal

_HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (os.path.join(_HERE, "..", "..", "engine"), _HERE):        # scheti_engine: beside it in a plugin, ../../engine here
    if os.path.exists(_p):
        sys.path.insert(0, os.path.abspath(_p))
import rounding  # noqa: E402
import scheti_engine as E  # noqa: E402

ZERO = Decimal(0)
FILE = "reporting-checked.json"
FORMS = "forms"
NAMES = {FORMS: "ГФО", "equity": "ОСК", "cashflow": "ОПП", "fixed-assets": "справката за ДА"}
PART_NAMES = {"balance": "баланс", "balance_prior": "баланс, предходна година", "opr": "ОПР",
              "opr_prior": "ОПР, предходна година", "cells": ""}


# ----------------------------------------------------------------------------- the record
def path_of(root, eik):
    return os.path.join(root, eik, FILE)


def load(root, eik):
    """{date: {forms / equity / cashflow / fixed-assets: record}}, {} for a client with nothing checked yet."""
    path = path_of(root, eik)
    try:
        with open(path, encoding="utf-8") as f:
            reports = json.load(f)["reports"]
        if not isinstance(reports, dict):
            raise ValueError
        return reports
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, KeyError, TypeError):
        raise E.InputError(f"{path} не се чете: преименувайте го и дайте проверените отчети отново (--checked)")


def save(root, eik, reports):
    path = path_of(root, eik)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"reports": dict(sorted(reports.items()))}, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, path)
    return path


def record_of(client, day, part=FORMS):
    """The record of a checked report of a date, or {}."""
    return ((client.get("checked") or {}).get(day.isoformat() if day else "") or {}).get(part) or {}


def as_kept(amounts):
    """{key: (exact, thousands)} as the record keeps it; what is nothing in both is left out."""
    return {rounding.key_text(key): [str(x), int(k)] for key, (x, k) in amounts.items() if x or k}


# ----------------------------------------------------------------------------- what the model takes
def thousands(client, amounts, *places):
    """{key: thousands} of the first of places — (date, part of the figures) of a checked ГФО — whose amounts are all
    these, else None. amounts: [(key, exact)]."""
    for day, name in places:
        kept = rounding.same_amounts(amounts, (record_of(client, day).get("figures") or {}).get(name))
        if kept is not None:
            return kept
    return None


def cells(model, part, amounts, taken):
    """The same for a separate report: {key: thousands} of its checked cells while its amounts are these and what it
    takes from the ГФО is the same, else {}. amounts, taken: [(key, exact, thousands)]."""
    kept = rounding.same_amounts([(key, x) for key, x, _ in amounts + taken],
                                 (record_of(model["client"], model["end"], part).get("figures") or {}).get("cells"))
    if kept is None or any(kept[key] != k for key, _, k in taken):
        return {}
    return {key: kept[key] for key, _, _ in amounts}


def cell_figures(amounts, taken):
    """What a separate report is made of, as figures() of the ГФО."""
    return {"cells": {rounding.key_text(key): (x, k) for key, x, k in amounts + taken}}


def figures(model):
    """What the ГФО is made of: {"balance", "balance_prior", "opr", "opr_prior": {key text: (exact, thousands)}}."""
    sheet, statement = model["data"]["sheet"], model["data"]["statement"]
    b, o = model["balance"], model["opr"]
    out = {}
    for name, which, k, over1 in (("balance", "current", b["thousands"], b["over1"]),
                                  ("balance_prior", "prior", b["prior_thousands"], b["prior_over1"])):
        out[name] = {rounding.key_text(a["key"]): (a["exact"], a["value"]) for a in k["atoms"]}
        for key, exact in rounding.balance_parts(sheet, b[which]["values"], over1):
            out[name][rounding.key_text(key)] = (exact, k["lines"][key] if isinstance(key, str) else k["due"][key])
    for name, values, k in (("opr", o["values"], o["thousands"]),
                            ("opr_prior", o["prior_values"], o["prior_thousands"])):
        out[name] = {a["key"]: (a["exact"], a["value"]) for a in k["atoms"]} if k else {}
        for key, exact in rounding.income_parts(statement, values) if k else []:
            out[name][key] = (exact, k["lines"][key])
    return out


# ----------------------------------------------------------------------------- does it still hold
def key_words(key):
    code, _, due = key.partition(":")
    return f"{code} {due} 1 година" if due else code.replace("|", ", ")


def changed(record, now):
    """What a record has and the report has not by now: [„баланс: П-В-4 188,00 → 88,00“, …]. now: as figures()."""
    import report as R
    was, out = record.get("figures") or {}, []
    for name, new in now.items():
        old = {k: (Decimal(v[0]), int(v[1])) for k, v in (was.get(name) or {}).items()}
        title = f"{PART_NAMES[name]}: " if PART_NAMES[name] else ""
        for key in dict.fromkeys(list(old) + list(new)):
            (e0, k0), (e1, k1) = old.get(key, (ZERO, 0)), new.get(key, (ZERO, 0))
            if e0 != e1:
                out.append(f"{title}{key_words(key)} {R._fmt(e0)} → {R._fmt(e1)}")
            elif k0 != k1:
                out.append(f"{title}{key_words(key)} {k0} → {k1} хил.")
    return out


def some(texts, n=6):
    return "; ".join(texts[:n]) + (f"; … още {len(texts) - n}" if len(texts) > n else "")


def on(record):
    try:
        return "на " + _dt.datetime.fromisoformat(record.get("at", "")).strftime("%d.%m.%Y г.")
    except ValueError:
        return "по-рано"


def check(model, part=FORMS, now=None):
    """The line of „Контроли“ on a report that was checked: its figures hold, or what is another by now; [] when it
    was not. now: the report's figures (the ГФО's by default)."""
    record = record_of(model["client"], model["end"], part)
    if not record:
        return []
    other = changed(record, now or figures(model))
    text = f"{NAMES[part]} — прегледано от счетоводителя {on(record)}"
    if not other:
        return [{"group": "прегледано", "ok": True, "text": f"{text}: числата са същите"}]
    return [{"group": "прегледано", "ok": None, "text": f"{text}, но оттогава други са: {some(other)} — счетоводителят "
             "преглежда отчета отново и го връща"}]


def need(model, part=FORMS, now=None):
    """The record that a report built on the checked one stands on. An InputError when there is none, or when the
    exports give other figures by now."""
    import report as R
    name, day = NAMES[part], R.bg_date(model["end"])
    record = record_of(model["client"], model["end"], part)
    if not record:
        raise E.InputError(f"{name} към {day} още не е прегледано от счетоводителя: направете отчета, счетоводителят го "
                           "преглежда и го връща (--checked), и оттам се продължава")
    other = changed(record, now or figures(model))
    if other:
        raise E.InputError(f"{name} към {day} е прегледано {on(record)}, но оттогава други са: {some(other)} — направете "
                           "отчета отново; счетоводителят го преглежда и го връща (--checked)")
    return record
