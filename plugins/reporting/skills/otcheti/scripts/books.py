#!/usr/bin/env python3
"""books — the books Счетоводство Плюс exports, read for the reports, and whether they agree.

    python books.py ОВ.XLS [ГК.XLS] [Хронология.XLS …]      what is in them and whether they agree
    python books.py ОВ.XLS … --json                         the same as JSON

  оборотна ведомост  „Аналитична оборотна ведомост“: a sheet per month („01“ … „12“), every account of the
                     client's chart with its balances and turnover, and under an account its analytics (the
                     partners, the loans, the years of the retained profit …), each with its own numbers.
                     The program's „Общо:“ row is not used: it adds the analytics where an account has them,
                     so an account whose analytics miss some of its entries makes it wrong.
  главна книга       „Главна книга“: for each account its opening balance, its debit turnover by the
                     credited account, its credit turnover by the debited account, and its closing balance.
                     These correspondences are the program's own: the ОПР is read from them.
  хронология         the journal (reports.read_journal): every entry with its document and lines — what a
                     report line is expanded to. One file of the old .XLS stops at 65 536 rows: give all.

agree() checks them against each other to the cent:
  - every month of the ведомост balances and follows the month before; a difference in the opening
    balances is reported (the conversion to euro left one of a few cents in 2026);
  - an account's analytics add up to it — when they do not, the account is reported and is used whole;
  - the хронология gives every account's debit and credit of every month;
  - the главна книга gives every account's turnover and closing balance of its period, and the
    хронология's correspondences.
Exports made at different moments do not agree: the differences are listed, never mended.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import re
import sys
from collections import defaultdict
from decimal import Decimal

_HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (_HERE, os.path.join(_HERE, "..", "..", "engine")):   # beside it in a plugin, ../../engine here
    if os.path.exists(os.path.join(_p, "reports.py")):
        sys.path.insert(0, os.path.abspath(_p))
        break
import reports  # noqa: E402
import scheti_engine as E  # noqa: E402
import tables  # noqa: E402

ZERO = Decimal(0)
_ACCOUNT = re.compile(r"\d{3,6}")
_PERIOD = re.compile(r"от:?\s*(\d{2}\.\d{2}\.\d{4}).*?до:?\s*(\d{2}\.\d{2}\.\d{4})")
_SIDE = re.compile(r"^(Дт|Кт)\s*(\d*)$")
_NUMBER = re.compile(r"-?\d+(?:\.\d+)?")


def _money(v):
    return reports._money(v)


def _six(row):
    return [_money(v) for v in (list(row[2:8]) + [None] * 6)[:6]]


def _period(rows):
    """(start, end, firm) from the title rows of a report."""
    start = end = None
    firm = ""
    for r in rows[:8]:
        for v in r:
            if not isinstance(v, str) or not v.strip():
                continue
            m = _PERIOD.search(v)
            if m:
                start, end = reports._date(m.group(1)), reports._date(m.group(2))
            elif not firm and not reports.fold(v).startswith(("аналитична", "оборотна", "главна", "суми")):
                firm = reports._text(v)
    return start, end, firm


# ----------------------------------------------------------------------------- оборотна ведомост
def read_trial_sheet(rows, name=""):
    """One sheet of the ведомост: {name, start, end, firm, accounts: {code: account}, total} or None.
    account = {name, opening, debit, credit, closing, analytics: [{name, opening, debit, credit, closing}]};
    opening and closing are Дт less Кт."""
    head, cols = reports._header(rows, ["сметка", "нач сдо дт", "кр сдо кт"])
    if head is None:
        return None
    start, end, firm = _period(rows[:head])
    a = cols["сметка"]
    n = a + 1
    accounts, current, total = {}, None, None
    for r in rows[head + 1:]:
        cells = list(r) + [None] * 8
        account = reports.code(cells[a])
        label = reports._text(cells[n])
        six = _six(cells[a:a + 8]) if a else _six(cells)
        values = {"opening": six[0] - six[1], "debit": six[2], "credit": six[3], "closing": six[4] - six[5]}
        if _ACCOUNT.fullmatch(account):
            current = {"name": label, **values, "analytics": []}
            accounts[account] = current
        elif label.startswith("Общо"):
            total = values
        elif current is not None and label:
            current["analytics"].append({"name": label, **values})
    return {"name": name, "start": start, "end": end, "firm": firm, "accounts": accounts, "total": total}


def read_trial_book(path):
    """The whole ведомост: {kind, file, firm, periods: [sheet …] (in date order), problems}."""
    try:
        sheets = tables.load(path)
    except tables.TableError as e:
        raise E.InputError(str(e))
    periods, problems = [], []
    for sh in sheets:
        p = read_trial_sheet(sh.rows, sh.name)
        if p is None:
            continue
        if not p["accounts"]:
            problems.append(f"лист „{sh.name}“: заглавията са, но няма нито една сметка")
            continue
        if not any(v["debit"] or v["credit"] for v in p["accounts"].values()) and periods:
            continue                                                    # a month not yet booked
        periods.append(p)
    if not periods:
        raise E.InputError(f"{os.path.basename(path)}: не е оборотна ведомост (няма Сметка / Нач.Сдо Дт / Кр.Сдо Кт)")
    periods.sort(key=lambda p: (p["start"] or _dt.date.min, p["name"]))
    return {"kind": "trial-book", "file": os.path.basename(path), "firm": periods[0]["firm"],
            "periods": periods, "problems": problems}


# ----------------------------------------------------------------------------- главна книга
def read_ledger_rows(rows):
    """{start, end, firm, accounts: {code: {opening, before, debit, credit, closing, debits: {counter: amount},
    credits: {counter: amount}}}, problems}. debits[c] is this account's debit against a credit of c."""
    start, end, firm = _period(rows)
    accounts, problems = {}, []
    cur = None
    for i, r in enumerate(rows):
        cells = [c for c in r]
        texts = [reports._text(c) if isinstance(c, str) else c for c in cells]
        if "Дебит" in texts and "Кредит" in texts:
            j = texts.index("Дебит")
            k = texts.index("Кредит")
            account = next((reports.code(c) for c in cells[j + 1:k] if _ACCOUNT.fullmatch(reports.code(c) or "")), "")
            if account:
                cur = {"opening": ZERO, "before": (ZERO, ZERO), "debit": ZERO, "credit": ZERO, "closing": None,
                       "debits": defaultdict(lambda: ZERO), "credits": defaultdict(lambda: ZERO),
                       "sum": [None, None], "row": i + 1}
                accounts[account] = cur
            continue
        if cur is None:
            continue
        labels = [reports.fold(t) for t in texts if isinstance(t, str)]
        if any(l.startswith("начални") for l in labels):
            nums = [[Decimal(x) for x in _NUMBER.findall(str(c))] for c in cells if isinstance(c, str) and _NUMBER.search(c)]
            if len(nums) >= 2 and len(nums[0]) >= 2 and len(nums[-1]) >= 2:
                cur["opening"] = nums[0][0] - nums[-1][0]
                cur["before"] = (nums[0][1], nums[-1][1])
            continue
        if any(l.startswith("крайно салдо") for l in labels):
            nums = [_money(c) for c in cells if isinstance(c, (int, float)) and not isinstance(c, bool)]
            cur["closing"] = (nums[0] - nums[-1]) if len(nums) >= 2 else None
            continue
        if any(l.startswith("сума") for l in labels):
            for c, cell in enumerate(cells):
                if isinstance(cell, str) and reports.fold(cell).startswith("сума"):
                    nxt = cells[c + 1] if c + 1 < len(cells) else None
                    slot = 0 if cur["sum"][0] is None else 1
                    cur["sum"][slot] = _money(nxt)
            continue
        for c, cell in enumerate(cells):
            m = _SIDE.match(cell.strip()) if isinstance(cell, str) else None
            if not m:
                continue
            amount = _money(cells[c + 1]) if c + 1 < len(cells) else ZERO
            counter = m.group(2)
            if not counter:
                if amount:
                    problems.append(f"ред {i + 1}: {m.group(1)} без сметка, а със сума {amount}")
                continue
            # under „Дебит“ the counter is credited („Кт 3021“): this account's debit against it
            if m.group(1) == "Кт":
                cur["debits"][counter] += amount
            else:
                cur["credits"][counter] += amount
    for code, acc in accounts.items():
        acc["debit"] = sum(acc["debits"].values(), ZERO)
        acc["credit"] = sum(acc["credits"].values(), ZERO)
        for slot, (got, what) in enumerate(zip(acc["sum"], ("дебитен", "кредитен"))):
            mine = acc["debit"] if slot == 0 else acc["credit"]
            if got is not None and got != mine:
                problems.append(f"сметка {code}: {what} оборот по кореспонденции {mine}, а „Сума:“ {got}")
        if acc["closing"] is None:
            problems.append(f"сметка {code}: няма „Крайно салдо“")
            acc["closing"] = acc["opening"] + acc["debit"] - acc["credit"]
        elif acc["opening"] + acc["debit"] - acc["credit"] != acc["closing"]:
            problems.append(f"сметка {code}: начално {acc['opening']} + обороти ≠ крайно {acc['closing']}")
        acc["debits"], acc["credits"] = dict(acc["debits"]), dict(acc["credits"])
        del acc["sum"], acc["row"]
    return {"start": start, "end": end, "firm": firm, "accounts": accounts, "problems": problems}


def read_ledger(path):
    try:
        sheets = tables.load(path)
    except tables.TableError as e:
        raise E.InputError(str(e))
    for sh in sheets:
        if any(isinstance(v, str) and reports.fold(v) == "главна книга" for r in sh.rows[:6] for v in r):
            out = read_ledger_rows(sh.rows)
            out.update(kind="ledger", file=os.path.basename(path))
            return out
    raise E.InputError(f"{os.path.basename(path)}: не е главна книга (няма заглавие „ГЛАВНА КНИГА“)")


# ----------------------------------------------------------------------------- хронология
def read_journals(paths):
    """One journal from one or more files (the old .XLS stops at 65 536 rows): {kind, files, entries, cut,
    problems}. An entry that is in more than one file is taken once."""
    entries, seen, files, problems, cut = [], set(), [], [], False
    for path in paths:
        rep = reports.load(path)
        if rep["kind"] != "journal":
            raise E.InputError(f"{os.path.basename(path)}: не е хронология ({reports.TITLES.get(rep['kind'], rep['kind'])})")
        files.append(rep["file"])
        cut = cut or rep["cut"]
        for e in rep["entries"]:
            key = (e["folder"], e["id"], e["no"], e["document"], e["number"], e["date"],
                   tuple((l["side"], l["account"], l["sub"], l["item"], l["amount"]) for l in e["lines"]))
            if key in seen:
                continue
            seen.add(key)
            entries.append(e)
    if cut:
        problems.append("хронологията е прекъсната на 65 536 реда — дайте и следващия файл")
    return {"kind": "journal", "files": files, "entries": entries, "cut": cut, "problems": problems}


def entry_day(e):
    """The day an entry counts on: its accounting date („Сч.Дата“), else the document's."""
    d = e.get("posted") or e.get("date")
    return d.date() if isinstance(d, _dt.datetime) else d


def pairs(entry):
    """The correspondences of one entry: ([(debit account, credit account, amount)], unpaired lines).
    An entry has one debit or one credit account (its other side may be several lines); an entry with
    several accounts on both sides cannot be paired from the хронология and is returned unpaired."""
    debit = [l for l in entry["lines"] if l["side"] == "D"]
    credit = [l for l in entry["lines"] if l["side"] == "K"]
    d_acc = {l["account"] for l in debit}
    k_acc = {l["account"] for l in credit}
    if len(k_acc) == 1 and debit:
        k = next(iter(k_acc))
        return [(l["account"], k, l["amount"]) for l in debit], []
    if len(d_acc) == 1 and credit:
        d = next(iter(d_acc))
        return [(d, l["account"], l["amount"]) for l in credit], []
    return [], debit + credit


# ----------------------------------------------------------------------------- do they agree
def _add(problems, kind, text, **data):
    problems.append({"kind": kind, "text": text, **data})


def check_trial(book):
    """The ведомост on its own: every month balances and follows the one before; analytics add up."""
    out = []
    prev = None
    for p in book["periods"]:
        acc = p["accounts"]
        opening = sum((a["opening"] for a in acc.values()), ZERO)
        debit = sum((a["debit"] for a in acc.values()), ZERO)
        credit = sum((a["credit"] for a in acc.values()), ZERO)
        closing = sum((a["closing"] for a in acc.values()), ZERO)
        if debit != credit:
            _add(out, "trial-turnover", f"{p['name']}: дебитният оборот {debit} ≠ кредитния {credit}", period=p["name"])
        if opening:
            _add(out, "trial-opening", f"{p['name']}: началните салда не са равни с {opening} (Дт − Кт)",
                 period=p["name"], amount=opening)
        for code, a in acc.items():
            if a["opening"] + a["debit"] - a["credit"] != a["closing"]:
                _add(out, "trial-account", f"{p['name']}: сметка {code} — начално + обороти ≠ крайно", period=p["name"], account=code)
            if a["analytics"]:
                net = sum((x["closing"] for x in a["analytics"]), ZERO)
                if net != a["closing"]:
                    _add(out, "trial-analytics",
                         f"{p['name']}: аналитичностите на {code} дават {net}, а сметката — {a['closing']}",
                         period=p["name"], account=code, analytics=net, total=a["closing"])
            if prev is not None and code in prev["accounts"] and prev["accounts"][code]["closing"] != a["opening"]:
                _add(out, "trial-chain", f"{p['name']}: сметка {code} започва с {a['opening']}, "
                     f"а {prev['name']} е завършил с {prev['accounts'][code]['closing']}", period=p["name"], account=code)
        prev = p
    return out


def _within(day, p):
    return day is not None and p["start"] is not None and p["start"] <= day <= p["end"]


def check_journal(book, journal):
    """The хронология against the ведомост: every account's debit and credit of every month."""
    out = []
    turn = defaultdict(lambda: [ZERO, ZERO])
    outside = 0
    periods = book["periods"]
    for e in journal["entries"]:
        day = entry_day(e)
        p = next((p for p in periods if _within(day, p)), None)
        if p is None:
            outside += 1
            continue
        for l in e["lines"]:
            turn[(p["name"], l["account"])][0 if l["side"] == "D" else 1] += l["amount"]
    if outside:
        _add(out, "journal-outside", f"{outside} статии от хронологията са извън месеците на ведомостта", count=outside)
    for p in periods:
        for code, a in p["accounts"].items():
            d, k = turn.pop((p["name"], code), (ZERO, ZERO))
            if d != a["debit"] or k != a["credit"]:
                _add(out, "journal-turnover", f"{p['name']}: сметка {code} — по ведомостта Дт {a['debit']} / Кт {a['credit']}, "
                     f"по хронологията Дт {d} / Кт {k}", period=p["name"], account=code,
                     trial=[str(a["debit"]), str(a["credit"])], journal=[str(d), str(k)])
    for (name, code), (d, k) in sorted(turn.items()):
        _add(out, "journal-turnover", f"{name}: сметка {code} е в хронологията (Дт {d} / Кт {k}), а не е във ведомостта",
             period=name, account=code)
    return out


def span(book, start, end):
    """The months of the ведомост from start to end: [period …] or None."""
    ps = [p for p in book["periods"] if p["start"] and start <= p["start"] and p["end"] <= end]
    if not ps or ps[0]["start"] != start or ps[-1]["end"] != end:
        return None
    return ps


def check_ledger(book, ledger, journal=None):
    """The главна книга against the ведомост (turnover and balances of its period) and the хронология
    (the correspondences)."""
    out = []
    ps = span(book, ledger["start"], ledger["end"]) if ledger["start"] else None
    if ps is None:
        _add(out, "ledger-period", "периодът на главната книга не е от месеците на ведомостта")
    else:
        for code in sorted(set(ledger["accounts"]) | set(ps[-1]["accounts"])):
            g = ledger["accounts"].get(code)
            d = sum((p["accounts"].get(code, {}).get("debit", ZERO) for p in ps), ZERO)
            k = sum((p["accounts"].get(code, {}).get("credit", ZERO) for p in ps), ZERO)
            first, last = ps[0]["accounts"].get(code), ps[-1]["accounts"].get(code)
            o = first["opening"] if first else ZERO
            c = last["closing"] if last else ZERO
            if g is None:
                if d or k or o or c:
                    _add(out, "ledger-missing", f"сметка {code} я няма в главната книга (по ведомостта Дт {d} / Кт {k}, "
                         f"крайно {c})", account=code)
                continue
            if (g["debit"], g["credit"], g["opening"], g["closing"]) != (d, k, o, c):
                _add(out, "ledger-turnover", f"сметка {code} — по ведомостта начално {o}, Дт {d}, Кт {k}, крайно {c}; "
                     f"по главната книга {g['opening']}, {g['debit']}, {g['credit']}, {g['closing']}", account=code)
    if journal is not None:
        corr = defaultdict(lambda: ZERO)
        unpaired, loose, loose_total = 0, set(), ZERO
        for e in journal["entries"]:
            day = entry_day(e)
            if ledger["start"] and not (day and ledger["start"] <= day <= ledger["end"]):
                continue
            ps_, rest = pairs(e)
            if rest:                    # its correspondences are the главна книга's: any debit against any credit
                unpaired += 1
                loose |= {(d["account"], k["account"]) for d in rest if d["side"] == "D" for k in rest if k["side"] == "K"}
                loose_total += sum((l["amount"] for l in rest if l["side"] == "D"), ZERO)
            for d, k, amount in ps_:
                corr[(d, k)] += amount
        explained = ZERO
        for code, g in ledger["accounts"].items():
            for k, amount in g["debits"].items():
                got = corr.pop((code, k), ZERO)
                if got != amount:
                    if (code, k) in loose:
                        explained += amount - got
                        continue
                    _add(out, "ledger-correspondence", f"Дт {code} / Кт {k}: по главната книга {amount}, по хронологията {got}",
                         debit=code, credit=k)
        for (d, k), amount in sorted(corr.items()):
            if amount:
                if (d, k) in loose:
                    explained -= amount
                    continue
                _add(out, "ledger-correspondence", f"Дт {d} / Кт {k}: по хронологията {amount}, в главната книга я няма",
                     debit=d, credit=k)
        if unpaired:
            _add(out, "journal-unpaired", f"{unpaired} статии със сметки от двете страни ({loose_total}) — "
                 "кореспонденцията им е от главната книга", count=unpaired, amount=loose_total)
            if explained != loose_total:
                _add(out, "ledger-correspondence", f"статиите със сметки от двете страни: по хронологията {loose_total}, "
                     f"а главната книга им дава {explained}", amount=explained - loose_total)
    return out


def agree(book, ledger=None, journal=None):
    """Every check that the given books allow: [{kind, text, …}]."""
    out = check_trial(book)
    if journal is not None:
        out += check_journal(book, journal)
    if ledger is not None:
        out += check_ledger(book, ledger, journal)
    return out


# ----------------------------------------------------------------------------- the command
def load_any(path):
    """(kind, report) of one file: the ведомост, the главна книга or a хронология."""
    rows = None
    try:
        sheets = tables.load(path)
    except tables.TableError as e:
        raise E.InputError(str(e))
    for sh in sheets:
        rows = sh.rows
        if any(isinstance(v, str) and reports.fold(v) == "главна книга" for r in rows[:6] for v in r):
            return "ledger", read_ledger(path)
        if reports._header(rows, ["сметка", "нач сдо дт", "кр сдо кт"])[0] is not None:
            return "trial-book", read_trial_book(path)
        if reports._header(rows, ["дт сметка", "кт сметка"])[0] is not None:
            return "journal", None
    raise E.InputError(f"{os.path.basename(path)}: не е оборотна ведомост, главна книга или хронология")


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("files", nargs="+")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    book = ledger = None
    journal_files = []
    for f in a.files:
        kind, rep = load_any(f)
        if kind == "trial-book":
            book = rep
        elif kind == "ledger":
            ledger = rep
        else:
            journal_files.append(f)
    journal = read_journals(journal_files) if journal_files else None
    if book is None:
        raise E.InputError("нужна е оборотната ведомост")
    found = book["problems"] + (ledger["problems"] if ledger else []) + (journal["problems"] if journal else [])
    checks = agree(book, ledger, journal)
    if a.json:
        print(json.dumps({"problems": found, "checks": checks}, ensure_ascii=False, default=str, indent=1))
        return 0
    ps = book["periods"]
    print(f"Оборотна ведомост: {book['firm']}, {len(ps)} месеца ({ps[0]['start']} – {ps[-1]['end']}), "
          f"{len(ps[-1]['accounts'])} сметки, с аналитичност {sum(1 for x in ps[-1]['accounts'].values() if x['analytics'])}")
    if ledger:
        print(f"Главна книга: {ledger['start']} – {ledger['end']}, {len(ledger['accounts'])} сметки")
    if journal:
        print(f"Хронология: {', '.join(journal['files'])} — {len(journal['entries'])} статии")
    for p in found:
        print("  ! " + p)
    kinds = defaultdict(list)
    for c in checks:
        kinds[c["kind"]].append(c)
    if not checks:
        print("Всичко се засича до цент.")
    for kind, items in kinds.items():
        print(f"{kind}: {len(items)}")
        for c in items[:12]:
            print("   " + c["text"])
        if len(items) > 12:
            print(f"   … и още {len(items) - 12}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except E.InputError as e:
        print("ГРЕШКА: " + str(e), file=sys.stderr)
        sys.exit(2)
