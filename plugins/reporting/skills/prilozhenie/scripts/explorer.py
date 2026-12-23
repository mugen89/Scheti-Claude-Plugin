#!/usr/bin/env python3
"""explorer — the report that opens down to the documents („Разгъваем отчет“): one HTML file that works
offline, with the books inside it.

At the top are the баланс and the ОПР as they will be filed. Every line opens to what it is made of:
  a баланс line   → the accounts, partners and amounts on it, each with its balance and the rule that put it
                    there → an account: its opening balance plus each month's turnover from the хронология =
                    its closing balance, checked against the ведомост month by month, its analytics and its
                    entries → an entry (статия) with all its lines and the other статии of its document;
  an ОПР line     → the pairs of accounts (Дт / Кт) that make it → the entries → the document.
Beside them are the оборотна ведомост, a search over the documents and the checks.

The page is explorer_template.html with the data as JSON in it (amounts in cents, repeated texts in a
table). Nothing is fetched: the file is the client's data and is written only where the accountant keeps
the outputs.
"""
from __future__ import annotations

import datetime as _dt
import html
import json
import os
import sys
from decimal import Decimal, ROUND_HALF_UP

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)
import books  # noqa: E402
import report as R  # noqa: E402
import statements as ST  # noqa: E402
import workbook as W  # noqa: E402

TEMPLATE = os.path.join(_HERE, "explorer_template.html")
HOW = {W.BOTH: 0, W.ONLY_D: 1, W.ONLY_K: 2}


def cents(x):
    return int((Decimal(x) * 100).to_integral_value(rounding=ROUND_HALF_UP))


def iso(d):
    if isinstance(d, _dt.datetime):
        d = d.date()
    return d.isoformat() if isinstance(d, _dt.date) else ""


class Strings:
    """The texts that repeat (partners, documents, analytics) once each; the data holds their numbers."""
    def __init__(self):
        self.items, self.index = [""], {"": 0}

    def __call__(self, text):
        text = "" if text is None else str(text)
        i = self.index.get(text)
        if i is None:
            i = self.index[text] = len(self.items)
            self.items.append(text)
        return i


def _month(periods, day):
    if day:
        for i, p in enumerate(periods):
            if p["start"] <= day <= p["end"]:
                return i
    return -1


def data(model):
    """Everything the page shows, as plain lists and numbers (see explorer_template.html for the layout)."""
    S = Strings()
    d = model["data"]
    periods = model.get("periods") or []
    names, listed = W.analytic_keys(model)

    # the accounts of the period: the ведомост's figures, month by month
    accounts = {}
    for code, a in model["accounts"].items():
        by_name = {m["name"]: m for m in a["months"]}
        months, last = [], a["opening"]
        for p in periods:
            m = by_name.get(p["name"])
            if m:
                last = m["closing"]
                months.append([cents(m["debit"]), cents(m["credit"]), cents(m["closing"])])
            else:
                months.append([0, 0, cents(last)])
        accounts[code] = {"n": a["name"], "o": cents(a["opening"]), "d": cents(a["debit"]), "k": cents(a["credit"]),
                          "c": cents(a["closing"]), "m": months,
                          "a": [[key, x["name"], cents(x["opening"]), cents(x["debit"]), cents(x["credit"]),
                                 cents(x["closing"])] for key, x in listed.get(code, [])]}

    # the entries of the period
    pos, entries = {}, []
    for j, (i, e) in enumerate(model["entries"]):
        pos[i] = j
        lines = []
        for line in e["lines"]:
            key = W.line_key(names, line["account"], line["sub_name"])
            lines.append([0 if line["side"] == "D" else 1, line["account"], S(line["sub_name"]),
                          "" if line["item"] is None else str(line["item"]), cents(line["amount"]), S(key)])
        entries.append([i + 1, str(e["id"] or ""), str(e["no"] or ""), S(e["folder"]), S(e["document"]),
                        str(e["number"] or ""), iso(e["date"]), iso(e["posted"]), S(e["partner"]), S(e["operation"]),
                        S(e["comment"]), _month(periods, books.entry_day(e)), lines])

    # the баланс: its lines, and what is on them at both dates
    sheet = d["sheet"]
    b = model["balance"]
    cur, pri = W.balance_items(model, "current"), W.balance_items(model, "prior")
    by_name = {}
    for code, rows in listed.items():
        for key, x in rows:
            by_name.setdefault((code, x["name"]), []).append((key, x["opening"], x["closing"]))
    used = set()

    def analytic_key(account, name, value, which):
        for key, opening, closing in by_name.get((account, name), []):
            if (key, which) not in used and (closing if which == "current" else opening) == value:
                used.add((key, which))
                return key
        return ""

    items = []
    order = sorted(set(cur) | set(pri), key=lambda k: (k[0] == "difference", k[1], W.KINDS.index(k[0]), k[2], k[3]))
    for key in order:
        kind, account, name, _n = key
        c, p = cur.get(key), pri.get(key)
        akey = ""
        if kind == "analytic":
            akey = (analytic_key(account, name, c["value"], "current") if c else "") or \
                   (analytic_key(account, name, p["value"], "prior") if p else "")
        items.append([kind, account, name, akey, c["line"] if c else None, p["line"] if p else None,
                      cents(c["value"]) if c else None, cents(p["value"]) if p else None,
                      c["rule"] if c else "", p["rule"] if p else "", c["note"] if c else "", p["note"] if p else ""])

    def corrections(k):
        out = {}
        for a in k["atoms"]:
            if a["correction"]:
                out[a["line"]] = out.get(a["line"], 0) + a["correction"]
        return out

    def due(k):
        out = {}
        for (code, part), n in k["due"].items():
            out.setdefault(code, [0, 0])[0 if part == "до" else 1] = n
        return out

    balance = {"cur": {c: cents(v) for c, v in b["current"]["values"].items()},
               "pri": {c: cents(v) for c, v in b["prior"]["values"].items()},
               "k": b["thousands"]["lines"], "k0": b["prior_thousands"]["lines"],
               "fix": corrections(b["thousands"]), "fix0": corrections(b["prior_thousands"]),
               "due": due(b["thousands"]), "due0": due(b["prior_thousands"]),
               "over1": {c: cents(v) for c, v in b["over1"].items()},
               "over10": {c: cents(v) for c, v in b["prior_over1"].items()},
               "diff": cents(b["current"]["difference"]), "diff0": cents(b["prior"]["difference"])}

    # the ОПР: its lines, the pairs of accounts and the flows (account, side, counter) they make
    o = model["opr"]
    statement = {c: r for c, r in d["statement"].items() if r["form"] == "nature"}
    flows, pairs = [], []
    if o["values"] is not None:
        rows, prs, client = W.income_items(model)
        by_dk = {}
        for ref, dt_, kt_, amount, how in prs:
            j = pos.get(ref["entry"], -1) if "entry" in ref else -1
            by_dk.setdefault((dt_, kt_), []).append(len(pairs))
            pairs.append([j, dt_, kt_, cents(amount), HOW[how]])
        change = sum(((x["amount"] if side == x["rule"]["direction"] else -x["amount"])
                      for (_a, side, _c), x in rows.items() if x["rule"] and x["rule"]["target"] == ST.CHANGE), Decimal(0))
        for (account, side, counter), x in sorted(rows.items()):
            rule = x["rule"]
            line = rule["target"] if rule else ""
            direction = rule["direction"] if rule and rule["direction"] in ("Дт", "Кт") else (
                "Кт" if account.startswith("7") else "Дт")
            signed = Decimal(0) if line in ("", W.NONE) else (x["amount"] if side == direction else -x["amount"])
            shown, part = line, signed
            if line == ST.CHANGE:
                shown = "П-2" if change >= 0 else "Р-1"
                part = signed if change >= 0 else -signed
            idx = [i for i in by_dk.get((account, counter) if side == "Дт" else (counter, account), [])
                   if pairs[i][4] != (2 if side == "Дт" else 1)]
            own = rule is not None and any(rule is r for r in client)
            label = (("клиент: " if own else "типично: ") + rule["account"]
                     + ("/" + rule["counter"] if rule["counter"] else "")) if rule else "без правило"
            note = (rule.get("note") or "") if rule else "няма правило: сметката е от група 6 или 7"
            flows.append([account, side, counter, line, "" if shown == W.NONE else shown, direction, cents(x["amount"]),
                          cents(part), label, note, idx, 1 if rule and rule.get("check") == "yes" else 0])

    def k_values(k):
        return {c: int(v) for c, v in k["values"].items()} if k else None

    opr = {"source": o["source"] or "", "cur": {c: cents(v) for c, v in (o["values"] or {}).items()} if o["values"] else None,
           "pri": {c: cents(v) for c, v in o["prior_values"].items()} if o["prior_values"] else None,
           "k": k_values(o["thousands"]), "k0": k_values(o["prior_thousands"]),
           "fix": corrections(o["thousands"]) if o["thousands"] else {},
           "fix0": corrections(o["prior_thousands"]) if o["prior_thousands"] else {},
           "prior_note": o.get("prior_note") or ""}

    files = {k: ", ".join(os.path.basename(x.strip()) for x in v.split(",")) if v else ""
             for k, v in model["files"].items()}
    meta = {"firm": model["firm"], "eik": model["eik"], "start": iso(model["start"]), "end": iso(model["end"]),
            "prior_end": iso(model["prior_end"]), "currency": model["currency"],
            "periods": [[p["name"], iso(p["start"]), iso(p["end"])] for p in periods],
            "files": files, "client_file": os.path.basename(model.get("client_file") or ""),
            "built": _dt.date.today().isoformat()}
    return {"v": 1, "meta": meta, "s": S.items,
            "sheet": [[c, r["parent"], r["kind"], r["text"]] for c, r in sheet.items()],
            "stmt": [[c, r["parent"], r["kind"], r["text"], r["formula"]] for c, r in statement.items()],
            "bal": balance, "items": items, "opr": opr, "flows": flows, "pairs": pairs, "acc": accounts,
            "E": entries, "checks": [[c["group"], c["ok"], c["text"]] for c in model["checks"]]}


def page(payload):
    with open(TEMPLATE, encoding="utf-8") as f:
        template = f.read()
    # "<" only occurs inside the JSON's strings: as \u003c no text in the data can end the <script> element
    blob = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    title = f"Разгъваем отчет — {payload['meta']['firm']} — {R.bg_date(_dt.date.fromisoformat(payload['meta']['end']))}" \
        if payload["meta"]["end"] else "Разгъваем отчет"
    return template.replace("__TITLE__", html.escape(title)).replace("__DATA__", blob)


def write(model, path):
    text = page(data(model))
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    os.replace(tmp, path)
    return path
