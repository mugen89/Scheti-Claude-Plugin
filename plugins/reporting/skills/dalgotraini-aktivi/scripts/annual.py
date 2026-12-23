#!/usr/bin/env python3
"""annual — what a client's accountant answered for the yearly reports: scheti-clients/<ЕИК>/annual.json. And what such a
report may start from (gate): the ГФО of a whole year, which the accountant went through and gave back.

    {"god": {
      "rules": [{"of": "03400", "account": "5033", "analytic": "", "code": "03414", "note": "блокирана сметка"}],
      "years": {"2025": {"answers": {"05121": {"1": 2, "2": 0, "of": {"1": 5, "2": 5}, "note": "апорт"}},
                         "values": {"15132": 24}, "currency": "BGN", "at": "2026-02-10T10:00:00", "by": "…",
                         "file": "ГОД ….xlsx"}}}}

  rules    the finer row of the ГОД an account (or one analytic of it) goes to; „of“ is the row it is a part of, „—“
           none of its parts. They hold every year, before the plugin's own (reporting/data/god-map.csv).
  answers  the amounts given for a year, in thousands, by code: „1“ the year, „2“ the year before (in form 8 — its
           columns). „of“ is what the whole row was then: when it is another by now, the answer is asked about again.
  values   column 1 of the finer rows as the accountant gave the ГОД back, in thousands of „currency“: the next year's
           column 2.

  „notes“ is the same of the приложение: notes.py says what is in it.

A file of its own: report.save_client writes only the keys it knows, so an older copy of the plugin would erase these
from reporting.json. What this copy does not know is kept.
"""
from __future__ import annotations

import json
import os
import re
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)
import checked as CH  # noqa: E402
import scheti_engine as E  # noqa: E402

FILE = "annual.json"
GOD, NOTES = "god", "notes"


def gate(model, what):
    """Refuses what a yearly report cannot start from: not a whole year, no ОПР, a ГФО nobody checked, or one that is another
    by now. what: its name, for the text."""
    import report as R
    start, end = model["start"], model["end"]
    if (end.month, end.day) != (12, 31):
        raise E.InputError(f"{what} се прави към 31.12., а експортите са до {R.bg_date(end)}")
    if (start.month, start.day) != (1, 1) and any(a["opening"] for a in model["accounts"].values()):
        raise E.InputError(f"{what} е за цялата година, а ведомостта започва от {R.bg_date(start)}: извадете я от "
                           f"01.01.{end.year} г.")
    if not model["opr"]["thousands"]:
        raise E.InputError(f"{what} иска и ОПР, а от ведомостта сама той не излиза: дайте и хронологията за годината (или "
                           "главната книга)")
    CH.need(model)


def path_of(root, eik):
    return os.path.join(root, eik, FILE)


def load(root, eik):
    """The client's file, {} when there is none yet. An InputError names what is not as it should be."""
    path = path_of(root, eik)
    try:
        with open(path, encoding="utf-8-sig") as f:
            raw = json.load(f)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as e:
        raise E.InputError(f"{path} не се чете: {e}")
    wrong = problems(raw)
    if wrong:
        raise E.InputError(f"{path}: {CH.some(wrong)}")
    return raw


def save(root, eik, data):
    path = path_of(root, eik)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, path)
    return path


def part(data, report=GOD):
    """{"rules": […], "years": {…}} of one report, to read or to add to."""
    found = data.setdefault(report, {})
    found.setdefault("rules", [])
    found.setdefault("years", {})
    return found


def year(data, which, report=GOD):
    """{"answers": {…}, "values": {…}} of one year, to add to."""
    found = part(data, report)["years"].setdefault(str(which), {})
    found.setdefault("answers", {})
    found.setdefault("values", {})
    return found


def _whole(v):
    return isinstance(v, int) and not isinstance(v, bool)


def problems(raw):
    """What is not as it is described above: [text]."""
    if not isinstance(raw, dict) or not isinstance(raw.get(GOD, {}), dict):
        return ["файлът е обект с ключ „god“"]
    out, god = _notes_problems(raw.get(NOTES, {})), raw.get(GOD, {})
    rules, years = god.get("rules") or [], god.get("years") or {}
    if not isinstance(rules, list) or not isinstance(years, dict):
        return out + ["„rules“ е списък, а „years“ — обект по години"]
    for r in rules:
        if not isinstance(r, dict) or not all(isinstance(r.get(k), str) and r[k].strip() for k in ("of", "account", "code")):
            out.append(f"правило {json.dumps(r, ensure_ascii=False)[:80]}: иска „of“, „account“ и „code“ като текст")
    for y, d in years.items():
        if not re.fullmatch(r"20\d\d", str(y)) or not isinstance(d, dict):
            out.append(f"„{y}“ не е година с отговори")
            continue
        answers, values = d.get("answers") or {}, d.get("values") or {}
        if not isinstance(answers, dict) or not isinstance(values, dict):
            out.append(f"{y}: „answers“ и „values“ са обекти по кодове")
            continue
        for code, a in answers.items():
            columns = {k: v for k, v in a.items() if str(k).isdigit()} if isinstance(a, dict) else {}
            if not columns or not all(_whole(v) for v in columns.values()):
                out.append(f"{y}, код {code}: иска цели хиляди по колони, например {{\"1\": 24, \"2\": 20}}")
        for code, v in values.items():
            if not _whole(v):
                out.append(f"{y}, код {code}: „{v}“ не е цяло число хиляди")
    return out


def _notes_problems(notes):
    """The same of the приложение's part."""
    kinds = {"rules": list, "once": dict, "texts": dict, "added": list, "years": dict}
    if not isinstance(notes, dict) or any(not isinstance(notes.get(k, kind()), kind) for k, kind in kinds.items()):
        return ["„notes“ е обект: „rules“ и „added“ са списъци, „once“, „texts“ и „years“ — обекти"]
    out = []
    for r in notes.get("rules", []):
        if not isinstance(r, dict) or not all(isinstance(r.get(k), str) and r[k].strip() for k in ("table", "account", "row")):
            out.append(f"правило {json.dumps(r, ensure_ascii=False)[:80]}: иска „table“, „account“ и „row“ като текст")
    for point, t in notes.get("texts", {}).items():
        if not isinstance(t, dict) or not isinstance(t.get("text"), str):
            out.append(f"текст на {point}: иска „text“")
    for a in notes.get("added", []):
        if not isinstance(a, dict) or not all(isinstance(a.get(k), str) and a[k] for k in ("id", "after", "text")):
            out.append(f"добавен абзац {json.dumps(a, ensure_ascii=False)[:80]}: иска „id“, „after“ и „text“")

    def answered(answers, where):
        for code, v in answers.items() if isinstance(answers, dict) else ():
            if not isinstance(v, str) and not (isinstance(v, list) and v and all(
                    isinstance(row, list) and row and all(isinstance(x, str) for x in row) for row in v)):
                out.append(f"{where}, {code}: иска текст или редове от текстове")
    answered(notes.get("once", {}), "веднъж")
    for y, d in notes.get("years", {}).items():
        if not re.fullmatch(r"20\d\d", str(y)) or not isinstance(d, dict) or any(
                not isinstance(d.get(k, {}), dict) for k in ("answers", "cells", "values")):
            out.append(f"„{y}“ не е година с отговори")
            continue
        if not isinstance(d.get("waiting", []), list) or not all(isinstance(x, str) for x in d.get("waiting", [])):
            out.append(f"{y}, waiting: иска списък от текстове")
        answered(d.get("answers", {}), y)
        for table, rows in d.get("cells", {}).items():
            if not isinstance(rows, dict) or not all(isinstance(c, dict) and c and all(
                    k in ("1", "2") and (_whole(v) or isinstance(v, str) and re.fullmatch(r"-?\d+(\.\d+)?", v)) for k, v in c.items())
                    for c in rows.values()):
                out.append(f"{y}, таблица {table}: иска хиляди по редове и колони, например {{\"наеми\": {{\"2\": 24}}}} (точните — "
                           "като текст: \"24.3182\")")
        for table, rows in d.get("values", {}).items():
            if not isinstance(rows, dict) or not all(isinstance(v, str) and re.fullmatch(r"-?\d+(\.\d+)?(E[+-]?\d+)?", v) for v in rows.values()):
                out.append(f"{y}, разбивка {table}: иска суми в хиляди като текст")
    return out
