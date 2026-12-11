#!/usr/bin/env python3
"""insights — an import file at a glance: the accounts it books, and what is unusual in it.

    python insights.py prodazhbi.txt
    python insights.py prodazhbi.txt --clients scheti-clients     # … and against the client's Сметкоплан and history
    python insights.py prodazhbi.txt --json

The accounts table: every account the file books (with the sub-account it
gives), on which side, in how many documents, the amounts, and the partners'
groups (България, ЕС, извън ЕС). Read it at a glance: a foreign partner on the
Bulgarian partners' account, an expense account in a sales file, an account
the client has never used.

The unusual things (references/unusual.md) are what a script can see in the
file — the same account for Bulgarian and foreign partners, a sales file that
books an expense, a ledger column that does not fit the partner's group, an
invoice with a negative amount, an account missing from the client's
Сметкоплан. Each is a question for the accountant (a yes/no question comes
with it), not an error: the file is written as it is.

build.py prints both under its report and puts them in the review workbook.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scheti_engine as E  # noqa: E402
import lookup  # noqa: E402

ZERO = Decimal(0)
GROUPS = ("BG", "EU", "outside", "none")
GROUP_TITLES = {"BG": "България", "EU": "ЕС", "outside": "извън ЕС", "none": "без номер"}
SIDE_TITLES = {"D": "Дт", "K": "Кт"}
CONFIRM, INFO = "потвърдете", "за сведение"
KIND_WORDS = {"sales": "продажби", "purchases": "покупки", "protocols": "протоколи"}

# The accounts each kind of file does not book: the other kind's partner, revenue or expense, VAT side.
FOREIGN_TO_KIND = {
    "sales": [(r"^6", "разходна сметка"), (r"^40", "сметка на доставчици"), (r"^4531", "ДДС за покупки")],
    "purchases": [(r"^7", "приходна сметка"), (r"^41", "сметка на клиенти"), (r"^4532", "ДДС за продажби")],
}
# Accounts the same for every partner: VAT, cash and bank.
SHARED_ACCOUNTS = re.compile(r"^(453|50)")


def partner_group(number):
    group = lookup.analyse(number)["group"]
    if group == "substitute":
        return "outside"
    return group if group in ("BG", "EU", "outside") else "none"


def sub_type(sub):
    """The sub-account as written: type letters (AN, PV…) or a code."""
    return (sub or "").strip()


def _label(d):
    h = d["header"] or {}
    return f"№ {h.get('number') or '?'} (док. {d['seq']})"


def _list(labels, limit=6):
    labels = list(labels)
    return ", ".join(labels[:limit]) + (f" и още {len(labels) - limit}" if len(labels) > limit else "")


def _groups_text(groups):
    return " · ".join(f"{GROUP_TITLES[g]} {groups[g]}" for g in GROUPS if groups.get(g))


def accounts_table(read):
    """[{account, sub, side, statement, docs, amount, groups{group: documents}, operations[]}],
    by account; statement is "1" for the main statement, "2" for a payment."""
    rows = {}
    for d in read["documents"]:
        group = partner_group((d["header"] or {}).get("id"))
        counted = set()
        for st in d["statements"]:
            statement = "2" if st["no"] == "2" else "1"
            for b in st["blocks"]:
                key = (b["account"], sub_type(b["sub"]), b["side"], statement)
                r = rows.get(key)
                if r is None:
                    r = rows[key] = {"account": b["account"], "sub": key[1], "side": b["side"], "statement": statement,
                                     "docs": 0, "amount": ZERO, "groups": {}, "operations": [], "labels": []}
                r["amount"] += b["amount"] or ZERO
                if st["operation"] and st["operation"] not in r["operations"]:
                    r["operations"].append(st["operation"])
                if key not in counted:
                    counted.add(key)
                    r["docs"] += 1
                    r["groups"][group] = r["groups"].get(group, 0) + 1
                    r["labels"].append(_label(d))
    return sorted(rows.values(), key=lambda r: (r["statement"], r["account"], r["side"], r["sub"]))


def unusual(read, kind=None, company=None, chart=None, history=None):
    """[{code, level, title, message, question, documents}] — see references/unusual.md.
    chart: the client's accounts (a set of strings) or None; history: earlier
    conversions [{kind, accounts: [[account, sub, side], …]}] or None."""
    kind = kind or read.get("kind")
    company = E.extract_digits(company or read.get("bulstat") or "")
    found = []

    def add(code, level, title, message, question, documents=()):
        found.append({"code": code, "level": level, "title": title, "message": message, "question": question,
                      "documents": list(documents)})

    docs = read["documents"]
    groups = {d["seq"]: partner_group((d["header"] or {}).get("id")) for d in docs}

    # U-01 one account for Bulgarian and foreign partners
    if kind in ("sales", "purchases"):
        by_account = {}
        for d in docs:
            for st in d["statements"]:
                if st["no"] == "2":
                    continue
                for b in st["blocks"]:
                    if SHARED_ACCOUNTS.match(b["account"]):
                        continue
                    by_account.setdefault((b["account"], b["side"]), {}).setdefault(groups[d["seq"]], []).append(d)
        for (account, side), per_group in sorted(by_account.items()):
            foreign = [g for g in ("EU", "outside") if g in per_group]
            if "BG" in per_group and foreign:
                counts = {g: len({x["seq"] for x in per_group[g]}) for g in per_group}
                foreign_docs = [_label(x) for g in foreign for x in _unique(per_group[g])]
                add("U-01", CONFIRM, "една сметка за български и чуждестранни контрагенти",
                    f"{SIDE_TITLES[side]} {account} е и за български, и за чуждестранни контрагенти "
                    f"({_groups_text(counts)} док.). Обикновено се водят по различни сметки.",
                    f"Да остане ли {SIDE_TITLES[side]} {account} и за чуждестранните контрагенти?",
                    foreign_docs)

    # U-02 an account the kind of file does not book (sales and purchases in one file)
    for pattern, what in FOREIGN_TO_KIND.get(kind, []):
        hits = {}
        for d in docs:
            for st in d["statements"]:
                for b in st["blocks"]:
                    if re.match(pattern, b["account"]):
                        hits.setdefault((b["account"], b["side"]), []).append(d)
        for (account, side), ds in sorted(hits.items()):
            ds = _unique(ds)
            add("U-02", CONFIRM, f"{what} във файл за {KIND_WORDS[kind]}",
                f"{SIDE_TITLES[side]} {account} ({what}) в {len(ds)} док. Импортът е само за {KIND_WORDS[kind]} — "
                f"продажбите, покупките и протоколите са в отделни файлове.",
                f"Правилно ли е {SIDE_TITLES[side]} {account} в {KIND_WORDS[kind]}те?",
                [_label(d) for d in ds])

    # U-03 the partner is the company itself
    if company:
        own = [d for d in docs if _bg_number((d["header"] or {}).get("id")) == company]
        if own:
            add("U-03", CONFIRM, "контрагентът е самата фирма",
                f"В {len(own)} док. номерът на контрагента е ЕИК-ът на фирмата ({company}).",
                "Тези документи от този вид ли са (а не от обратния — продажба вместо покупка)?",
                [_label(d) for d in own])

    # U-04 a ledger column that does not fit the partner's group
    if kind == "sales":
        rules = [((20, 22, 25), ("BG",), "ВОД / услуга по чл.21, ал.2 / тристранна операция към български контрагент",
                  "к.20, к.22 и к.25 са за контрагенти от ЕС"),
                 ((20,), ("outside",), "ВОД (к.20) към контрагент извън ЕС",
                  "към държава извън ЕС е износ — к.19"),
                 ((11, 12, 17, 18), ("EU",), "български ДДС към контрагент с ДДС номер от ЕС",
                  "дали не е ВОД (к.20) или услуга по чл.21, ал.2 (к.22)")]
        diary = "prod"
    elif kind == "purchases":
        rules = [((10, 11, 12, 13), ("EU", "outside"), "данъчен кредит по фактура от чуждестранен доставчик",
                  "фактура от чуждестранен доставчик обикновено е с протокол (чл.117) или е внос")]
        diary = "pok"
    else:
        rules, diary = [], None
    for cols, bad_groups, title, why in rules:
        ds = [d for d in docs if d[diary] and groups[d["seq"]] in bad_groups
              and any(d[diary]["values"].get(c) for c in cols)]
        if ds:
            add("U-04", CONFIRM, title, f"{len(ds)} док. — {why}.",
                f"Да останат ли така ({', '.join('к.' + str(c) for c in cols)})?", [_label(d) for d in ds])

    # U-05 sub-account types mixed on one account
    types = {}
    for d in docs:
        for st in d["statements"]:
            for b in st["blocks"]:
                s = sub_type(b["sub"])
                if re.fullmatch(r"[A-Za-z]{2,6}", s):
                    types.setdefault(b["account"], {}).setdefault(s.upper(), []).append(d)
    for account, per_type in sorted(types.items()):
        if len(per_type) > 1:
            add("U-05", CONFIRM, "различни типове подсметки на една сметка",
                f"Сметка {account} е с подсметки от различен тип: "
                + ", ".join(f"{t} ({len(_unique(ds))} док.)" for t, ds in sorted(per_type.items()))
                + ". Типовете на една сметка не се смесват.",
                f"Правилни ли са типовете подсметки на {account}?", [])

    # U-06 an invoice with a negative amount
    for d in docs:
        h = d["header"] or {}
        if h.get("doc_type") == "1":
            total = sum((b["amount"] or ZERO) for st in d["statements"] if st["no"] != "2"
                        for b in st["blocks"] if b["side"] == "D")
            if total < 0:
                add("U-06", CONFIRM, "фактура с отрицателна сума",
                    f"{_label(d)}: вид 1 (фактура), а сумата е отрицателна.",
                    "Да не е кредитно известие (вид 3)?", [_label(d)])

    # U-07 an account missing from the client's Сметкоплан
    if chart:
        missing = {}
        for d in docs:
            for st in d["statements"]:
                for b in st["blocks"]:
                    if not in_chart(b["account"], chart):
                        missing.setdefault(b["account"], []).append(d)
        for account, ds in sorted(missing.items()):
            add("U-07", CONFIRM, "сметка извън сметкоплана на клиента",
                f"Сметка {account} я няма в сметкоплана на клиента ({len(_unique(ds))} док.).",
                f"Да остане ли сметка {account} (или е друга)?", [_label(d) for d in _unique(ds)])

    # U-08 an account the client has not used in this kind of file before
    if history:
        before = [h for h in history if h.get("kind") == kind]
        if before:
            used = {(a[0], a[2]) for h in before for a in h.get("accounts") or []}
            new = {}
            for d in docs:
                for st in d["statements"]:
                    for b in st["blocks"]:
                        if (b["account"], b["side"]) not in used:
                            new.setdefault((b["account"], b["side"]), []).append(d)
            for (account, side), ds in sorted(new.items()):
                add("U-08", INFO, "сметка за пръв път при този клиент",
                    f"{SIDE_TITLES[side]} {account} — в предишните {len(before)} импорта на "
                    f"{KIND_WORDS[kind]} на клиента не е използвана ({len(_unique(ds))} док. сега).",
                    f"Нова сметка ли е {account} за клиента?", [_label(d) for d in _unique(ds)])
    return found


def _bg_number(raw):
    """A Bulgarian partner number without BG ("" for any other)."""
    key = E.normalize_id(raw or "") or ""
    if key.startswith("BG"):
        key = key[2:]
    return key if key.isdigit() else ""


def _unique(ds):
    seen, out = set(), []
    for d in ds:
        if d["seq"] not in seen:
            seen.add(d["seq"])
            out.append(d)
    return out


def in_chart(account, chart):
    """An account is in the Сметкоплан when it, or the synthetic account it is an
    analytic of (4111 → 411), is listed."""
    a = str(account).strip()
    if a in chart:
        return True
    return any(a.startswith(c) and len(c) >= 3 for c in chart)


def analyse(txt, kind=None, company=None, chart=None, history=None):
    read = E.read_import_file(txt)
    return {"kind": kind or read.get("kind"), "accounts": accounts_table(read),
            "unusual": unusual(read, kind, company, chart, history)}


# ----------------------------------------------------------------------------- text
def accounts_markdown(rows):
    """The accounts table as Markdown — for the report and the hand-over."""
    out = ["| сметка | подсметка | страна | статия | док. | сума | контрагенти |",
           "|---|---|---|---|---:|---:|---|"]
    for r in rows:
        out.append(f"| {r['account']} | {r['sub']} | {SIDE_TITLES.get(r['side'], r['side'])} | "
                   f"{'плащане' if r['statement'] == '2' else 'основна'} | {r['docs']} | {E.money(r['amount'])} | "
                   f"{_groups_text(r['groups'])} |")
    return out


def report_lines(result):
    out = ["Сметки във файла:"]
    out += ["  " + line for line in accounts_markdown(result["accounts"])]
    if result["unusual"]:
        out.append("Необичайно — за потвърждение от счетоводителя (references/unusual.md):")
        for u in result["unusual"]:
            out.append(f"  ? {u['code']} {u['title']}: {u['message']}")
            if u["documents"]:
                out.append(f"      документи: {_list(u['documents'])}")
            out.append(f"      въпрос: {u['question']}")
    else:
        out.append("Необичайно: нищо от проверките в references/unusual.md.")
    return out


def as_json(result):
    def conv(o):
        if isinstance(o, Decimal):
            return str(o)
        raise TypeError(type(o))
    return json.dumps(result, ensure_ascii=False, indent=1, default=conv)


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--version", action="version", version=f"scheti {E.plugin_version()}")
    ap.add_argument("file", help="файлът за импорт (.txt)")
    ap.add_argument("--kind", choices=["sales", "purchases", "protocols"], help="видът, ако не се познава от файла")
    ap.add_argument("--clients", help="папката scheti-clients — за сметкоплана и историята на клиента")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    with open(args.file, "rb") as f:
        txt = f.read()
    chart = history = None
    read = E.read_import_file(txt)
    eik = E.extract_digits(read.get("bulstat") or "")
    if args.clients and eik:
        import clients
        chart = clients.load_chart(args.clients, eik)
        history = clients.load_history(args.clients, eik, exclude_file=os.path.abspath(args.file))
    result = analyse(txt, args.kind, eik, chart, history)
    if args.json:
        print(as_json(result))
    else:
        print("\n".join(report_lines(result)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
