#!/usr/bin/env python3
"""reports — the reports Счетоводство Плюс exports, read for the other scripts.

    python reports.py partidi-4111.XLS                 which report it is and what is in it
    python reports.py partidi-4111.XLS --find 45001    the open items with this number or name

  партиди      „Състояние на всички партиди за сметка …“ — the items of one
               account: which invoice opened each one and what is left to pay
  хронология   the journal: every line with its document, operation, sub-account
               and item
  номера       „Асоциирани ИН по ЗДДС към подсметки“ — whose number belongs to
               which sub-account
  сметкоплан   the accounts with their sub-accounts
  статия       „Счетоводна статия“ — one document as the program booked it
  обороти      „Аналитични обороти на сметка“ — the sub-accounts of one account,
               with their quantities when it is kept in them
  ведомост     „Оборотна ведомост“ — every account's balances and turnover
  IBAN-и       our own register: whose an IBAN is (the sheet „IBAN“ of the bank's
               workbook, bank.py, as the accountant gives it back)

A report is recognised by its headings, so it may be the program's .XLS or the
same table saved as .xlsx or .csv, with or without its title rows.

The words: a „подсметка“ (sub-account) is one partner under an account, 4111-12;
a „партида“ (item) is what one invoice opened there and a payment closes, 4111-12
item 7. In the program an item has its own number, given when it is opened.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import os
import re
import sys
from collections import Counter
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scheti_engine as E  # noqa: E402
import tables  # noqa: E402

ZERO = Decimal(0)
TITLES = {"items": "партиди", "journal": "хронология", "numbers": "асоциирани номера по ЗДДС",
          "chart": "сметкоплан", "posted": "счетоводна статия", "ibans": "регистър на IBAN-ите",
          "turnover": "аналитични обороти на сметка", "trial": "оборотна ведомост"}
XLS_LAST_ROW = 65536                     # where an .xls ends: a journal of this length was cut
_LOOKALIKE = str.maketrans("abcehkmoptxy", "авсенкмортху")


def fold(text):
    """A heading for comparing: small letters, Latin look-alikes as Cyrillic, no dots, single spaces."""
    return " ".join(str(text or "").lower().translate(_LOOKALIKE).replace(".", " ").split())


def code(value):
    """An account, sub-account or item code as text: 4111.0 → „4111“."""
    if value is None or isinstance(value, bool):
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).strip()


def _text(value):
    return " ".join(str(value).split()) if value is not None else ""


def _money(value):
    if isinstance(value, float):
        return E.round2(Decimal(repr(value)))
    try:
        d = E.to_decimal(value)
    except E.InputError:
        return ZERO
    return d if d is not None else ZERO


def _date(value):
    try:
        return E.to_date(value, "дата")
    except E.InputError:
        return None


def _quantity(value):
    """A quantity of the program's reports, to 3 decimals as the program keeps them; 0 when there is none."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return Decimal(repr(value)).quantize(Decimal("0.001"))
    try:
        d = E.to_decimal(value)
    except E.InputError:
        return ZERO
    return d.quantize(Decimal("0.001")) if d is not None else ZERO


def _six(row, read=None):
    """The six numbers of a report row (Нач.Сдо Дт, Нач.Сдо Кт, Дт, Кт, Кр.Сдо Дт, Кр.Сдо Кт), from column C."""
    return [(read or _money)(v) for v in (list(row[2:8]) + [None] * 6)[:6]]


# „Цена: 0;  1.1962001;  1.1962001[EUR/бр.]“ — the row under an item or a sub-account of an account kept in
# quantities: its numbers are the quantities, the prices are those at the start, of the turnover and at the end.
_PRICE = re.compile(r"^Цена:\s*(.*?)\[\s*(\w+)\s*/\s*([^\]]*)\]", re.S)


def _price(match):
    """(the last price, the unit) of a „Цена:“ row."""
    prices = re.findall(r"-?\d+(?:\.\d+)?", match.group(1))
    return (Decimal(prices[-1]) if prices else None), match.group(3).strip()


def bare(number):
    """A document number without its leading zeros: „0000045001“ → „45001“."""
    return str(number or "").strip().lstrip("0")


# ----------------------------------------------------------------------------- which report
def _header(rows, needed, limit=40):
    """(row index, {heading: column}) of the first row that has all the headings."""
    for i, r in enumerate(rows[:limit]):
        cols = {}
        for c, v in enumerate(r):
            if isinstance(v, str) and v.strip():
                cols.setdefault(fold(v), c)
        if all(any(h == n or h.startswith(n) for h in cols) for n in needed):
            return i, cols
    return None, None


def detect(rows):
    for r in rows[:12]:
        for v in r:
            if isinstance(v, str) and "партиди за сметка" in v.lower():
                return "items"
    if _header(rows, ["документ №"])[1] and _header(rows, ["кр сдо дт"])[1]:
        return "items"
    for r in rows[:12]:
        for v in r:
            if isinstance(v, str) and "аналитични обороти на сметка" in v.lower():
                return "turnover"
    if _header(rows, ["дт сметка", "кт сметка"])[1]:
        return "journal"
    if _header(rows, ["сметка", "нач сдо дт", "кр сдо кт"])[1]:
        return "trial"
    if _header(rows, [fold("IBAN"), "сметка", "подсметка"])[1]:
        return "ibans"
    if _header(rows, ["сметка", "подсметка", "ин по здд"])[1]:
        return "numbers"
    if _header(rows, ["сметка", "код подсм"])[1]:
        return "chart"
    if any(isinstance(v, str) and re.match(r"Статия № \d+ \(", v) for r in rows[:40] for v in r[:1]):
        return "posted"
    return None


def load(path):
    """{"kind", "file", …} — the fields of each kind are at its reader."""
    try:
        sheets = tables.load(path)
    except tables.TableError as e:
        raise E.InputError(str(e))
    for sh in sheets:
        kind = detect(sh.rows)
        if kind:
            rep = READERS[kind](sh.rows)
            rep.update(kind=kind, file=os.path.basename(path), rows=len(sh.rows))
            return rep
    raise E.InputError(f"{os.path.basename(path)}: не е справка, която познавам (партиди, хронология, "
                       "асоциирани номера, сметкоплан, счетоводна статия, аналитични обороти, оборотна ведомост)")


# ----------------------------------------------------------------------------- партиди
_SUB = re.compile(r"^\((\d+)\)\s*(.*)$")
_ITEM = re.compile(r"^\((\d+)\)\s*(.*?)[\s/]*(\d{2}\.\d{2}\.\d{4})(;\s*Н\. ?салдо:?)?\s*(.*)$", re.S)
_DOC_KINDS = re.compile(r"^(Фактура|Кредитно известие|Дебитно известие|Протокол\S*|Банково извлечение|"
                        r"Касов ордер|Приходен касов ордер|Разходен касов ордер|Мемориален ордер|Авансов отчет|"
                        r"Друг документ)", re.I)


def read_items(rows):
    """The open items of one account:
    {account, firm, start, end, subs: {code: {name, items: [item], quantity}}, problems}
    item: {item, number, date, what, balance, qty, price, unit, documents: [{number, date, what}]}

    balance is what is left, Дт less Кт: plus = the partner owes (an unpaid sale),
    minus = owed to the partner (an unpaid purchase) or paid too much. number is
    the document that opened the item; when a payment came first, the invoice.
    An account kept in quantities (a client who pays in pounds) has a „Цена:“ row
    under each item: qty is what is left in quantity, Дт less Кт, price the
    program's price at the end (EUR for one), unit its measure; else qty and
    price are None. A sub-account with such rows has quantity True."""
    out = {"account": "", "firm": "", "start": None, "end": None, "subs": {}, "problems": []}
    first = 0
    for i, r in enumerate(rows[:12]):
        for v in r:
            if not isinstance(v, str):
                continue
            m = re.search(r"партиди за сметка\s+(\d+)", v, re.I)
            if m:
                out["account"] = m.group(1)
            m = re.search(r"от:?\s*(\d{2}\.\d{2}\.\d{4}).*?до:?\s*(\d{2}\.\d{2}\.\d{4})", v)
            if m:
                out["start"], out["end"] = _date(m.group(1)), _date(m.group(2))
            if i == 0 and len(v) > 2:
                out["firm"] = _text(v)
        if any(isinstance(v, str) and fold(v).startswith("документ №") for v in r):
            first = i + 1
    total, qty_total, sub, item, after_total = None, None, None, None, False

    def close():
        if sub is None:
            return
        got = sum((it["balance"] for it in sub["items"]), ZERO)
        if total is not None and abs(got - total) > Decimal("0.005"):
            out["problems"].append(f"{out['account']}-{sub['code']} {sub['name']}: прочетените партиди са "
                                   f"{E.money(got)}, а справката дава {E.money(total)}")
        got = sum((it["qty"] or ZERO for it in sub["items"]), ZERO)
        if sub["quantity"] and qty_total is not None and abs(got - qty_total) > Decimal("0.0005"):
            out["problems"].append(f"{out['account']}-{sub['code']} {sub['name']}: прочетените количества са "
                                   f"{E.quantity_text(got)}, а справката дава {E.quantity_text(qty_total)}")
    for r in rows[first:]:
        a, b = (r + [None, None])[0], (r + [None, None])[1]
        if isinstance(a, str) and _SUB.match(a.strip()):
            close()
            m = _SUB.match(a.strip())
            sub = out["subs"].setdefault(m.group(1), {"code": m.group(1), "name": _text(m.group(2)), "items": [],
                                                      "quantity": False})
            total = qty_total = item = None
            continue
        if after_total:                                            # the quantities of „Сума за партидата“
            after_total = False
            if not (isinstance(b, str) and b.strip()):
                qty = _six(r, _quantity)
                qty_total = qty[4] - qty[5] if any(qty) else None
                continue
        if not isinstance(b, str):
            continue
        sums = _six(r)
        if fold(b).startswith("сума за партидата"):
            total, after_total = sums[4] - sums[5], True
            continue
        price = _PRICE.match(b.strip())
        if price:
            if item is not None:                                   # the quantities of the row above
                qty = _six(r, _quantity)
                item["qty"] = qty[4] - qty[5]
                item["price"], item["unit"] = _price(price)
                sub["quantity"] = True
            continue
        m = _ITEM.match(b.strip())
        if not m:
            continue
        if sub is None:                                            # an account without sub-accounts
            sub = out["subs"].setdefault("", {"code": "", "name": "", "items": [], "quantity": False})
        number, date, opening, rest = m.group(2).strip(), _date(m.group(3)), bool(m.group(4)), m.group(5).strip()
        kind = _DOC_KINDS.match(rest)
        what = "начално салдо" if opening else (kind.group(1) if kind else " ".join(rest.split()[:2]))
        if item is None or item["item"] != m.group(1):
            item = next((it for it in sub["items"] if it["item"] == m.group(1)), None)
            if item is None:
                item = {"item": m.group(1), "number": "", "date": None, "what": "", "balance": ZERO, "documents": [],
                        "qty": None, "price": None, "unit": ""}
                sub["items"].append(item)
        item["documents"].append({"number": number, "date": date, "what": what})
        item["balance"] = sums[4] - sums[5]
    close()
    for s in out["subs"].values():
        for it in s["items"]:
            main = next((d for d in it["documents"] if not re.match(r"банково|касов|приходен|разходен", d["what"], re.I)),
                        it["documents"][0])
            it["number"], it["date"], it["what"] = main["number"], main["date"], main["what"]
    if not out["account"]:
        out["problems"].append("справката не казва за коя сметка е („… партиди за сметка 4111“)")
    return out


def item_count(rep):
    return sum(len(s["items"]) for s in rep["subs"].values())


# ----------------------------------------------------------------------------- хронология
def read_journal(rows):
    """{entries: [{id, no, type, document, number, date, folder, partner_id, partner, posted,
    operation, comment, lines: [{side, account, name, sub, sub_name, item, amount, qty, unit}]}], cut}
    qty is 0 and unit "" on a line without a quantity (and in a journal exported without those columns)."""
    head, cols = _header(rows, ["дт сметка", "кт сметка"])
    names = list(cols)

    def at(name, after=-1):
        hits = [cols[n] for n in names if n == name or n.startswith(name)]
        hits = [c for c in hits if c > after]
        return min(hits) if hits else None
    dt, kt = cols["дт сметка"], cols["кт сметка"]
    head_row = [fold(v) for v in rows[head]]

    def side(start, stop, letter):
        found = {"side": letter, "account": start, "name": start + 1, "sub": None, "sub_name": None,
                 "item": None, "amount": None, "qty": None, "unit": None}
        for c in range(start + 1, min(stop, len(head_row))):
            h = head_row[c]
            if "колич" in h and found["qty"] is None:
                found["qty"] = c
            elif "мярка" in h and found["unit"] is None:
                found["unit"] = c
            elif "подсм" in h and "име" not in h and found["sub"] is None:
                found["sub"] = c
            elif "подсм" in h and "име" in h and found["sub_name"] is None:
                found["sub_name"] = c
            elif "партида" in h:
                found["item"] = c
            elif h in ("дебит", "кредит"):
                found["amount"] = c
        return found
    sides = [side(dt, kt, "D"), side(kt, len(head_row), "K")]
    meta = {"id": at("id"), "no": at("сс"), "type": at("код док"), "document": at("документ"), "number": at("номер"),
            "date": at("дата"), "folder": at("папка"), "partner_id": at("ин здд"), "partner": at("контрагент"), "posted": at("сч дата"),
            "operation": at("операция"), "comment": at("коментар")}
    entries, last, key = [], None, None
    for r in rows[head + 1:]:
        def cell(c):
            return r[c] if c is not None and c < len(r) else None
        new = (code(cell(meta["id"])), code(cell(meta["no"])))
        if not new[0] and not new[1]:
            continue
        if new != key:
            key = new
            last = {"id": new[0], "no": new[1], "type": code(cell(meta["type"])),
                    "document": _text(cell(meta["document"])), "number": code(cell(meta["number"])),
                    "date": _date(cell(meta["date"])), "folder": _text(cell(meta["folder"])), "partner_id": code(cell(meta["partner_id"])),
                    "partner": _text(cell(meta["partner"])), "posted": _date(cell(meta["posted"])),
                    "operation": _text(cell(meta["operation"])), "comment": _text(cell(meta["comment"])), "lines": []}
            entries.append(last)
        for s in sides:
            account = code(cell(s["account"]))
            if account:
                last["lines"].append({"side": s["side"], "account": account, "name": _text(cell(s["name"])),
                                      "sub": code(cell(s["sub"])), "sub_name": _text(cell(s["sub_name"])),
                                      "item": code(cell(s["item"])).strip("0") and code(cell(s["item"])),   # „0“ is no item
                                      "amount": _money(cell(s["amount"])), "qty": _quantity(cell(s["qty"])),
                                      "unit": _text(cell(s["unit"]))})
    return {"entries": entries, "cut": len(rows) >= XLS_LAST_ROW}


def usage(journal, bank_account):
    """How the client books this bank account: {(direction, account): {count, operations:
    Counter, subs: Counter, sets: Counter}}; direction is „in“ or „out“ of the bank
    account, a set is the accounts one entry was divided between (4211 and 4213)."""
    out = {}
    for e in journal["entries"]:
        own = [l for l in e["lines"] if l["account"] == bank_account]
        if not own:
            continue
        direction = "in" if own[0]["side"] == "D" else "out"
        others = sorted({l["account"] for l in e["lines"] if l["account"] != bank_account and l["side"] != own[0]["side"]})
        for account in others:
            u = out.setdefault((direction, account), {"count": 0, "operations": Counter(), "subs": Counter(),
                                                      "sets": Counter()})
            u["count"] += 1
            u["sets"][tuple(a for a in others if a[:1] == account[:1])] += 1
            u["operations"][e["operation"]] += 1
            for l in e["lines"]:
                if l["account"] == account and l["sub"]:
                    u["subs"][(l["sub"], l["sub_name"])] += 1
    return out


# ----------------------------------------------------------------------------- номера, сметкоплан
def read_numbers(rows):
    """{numbers: [{account, sub, sub_name, vat, partner}], firm, date, noted} — noted: the numbers
    somebody wrote over the table, where an office keeps its next free one."""
    head, cols = _header(rows, ["сметка", "подсметка", "ин по здд"])
    title = [next((_text(v) for v in r if isinstance(v, str) and v.strip()), "") for r in rows[:head]]
    when = next((m for m in (re.match(r"Към\s+(\d{2}\.\d{2}\.\d{4})", t) for t in title) if m), None)

    def col(*names):
        return next((c for h, c in cols.items() if any(h.startswith(n) for n in names)), None)
    c = {"account": cols.get("сметка", col("сметка")), "sub": cols.get("подсметка", col("подсметка")),
         "sub_name": col("име на подсм"), "vat": col("ин по здд"), "partner": col("контрагент")}
    out = []
    for r in rows[head + 1:]:
        def cell(k):
            return r[c[k]] if c[k] is not None and c[k] < len(r) else None
        if code(cell("account")) and code(cell("sub")):
            out.append({"account": code(cell("account")), "sub": code(cell("sub")), "sub_name": _text(cell("sub_name")),
                        "vat": code(cell("vat")).replace(" ", "").upper(), "partner": _text(cell("partner"))})
    firm = title[0] if title and not title[0].startswith(("Асоциирани", "Към")) else ""
    noted = [t for r in rows[:head] for t in map(_text, r) if re.match(r"9{15}\S", t)]
    return {"numbers": out, "firm": firm, "date": _date(when.group(1)) if when else None, "noted": noted}


def read_ibans(rows):
    """{ibans: {IBAN: [{account, sub, name}]}}"""
    head, cols = _header(rows, [fold("IBAN"), "сметка", "подсметка"])
    c = {"iban": cols.get(fold("IBAN")), "account": cols.get("сметка"), "sub": cols.get("подсметка"),
         "name": next((c for h, c in cols.items() if h.startswith("име на подсм")), None)}
    out = {}
    for r in rows[head + 1:]:
        cell = lambda k: r[c[k]] if c[k] is not None and c[k] < len(r) else None
        iban = re.sub(r"\s", "", _text(cell("iban"))).upper()
        if iban and code(cell("account")):
            entry = {"account": code(cell("account")), "sub": code(cell("sub")), "name": _text(cell("name"))}
            if entry not in out.setdefault(iban, []):
                out[iban].append(entry)
    return {"ibans": out}


def read_chart(rows):
    """{accounts: {account: name}, subs: {account: {sub: name}}, eik}"""
    head, cols = _header(rows, ["сметка", "код подсм"])

    def col(*names):
        return next((c for h, c in cols.items() if any(h.startswith(n) for n in names)), None)
    a, n, s, sn = cols.get("сметка", col("сметка")), col("име на сметка"), col("код подсм"), col("име на подсм")
    accounts, subs, e = {}, {}, cols.get(fold("EIK"), cols.get("еик"))
    eik = next((code(r[e]) for r in rows[head + 1:] if e < len(r) and code(r[e])), "") if e is not None else ""
    for r in rows[head + 1:]:
        def cell(c):
            return r[c] if c is not None and c < len(r) else None
        account = code(cell(a))
        if not re.fullmatch(r"\d{3,6}", account):
            continue
        accounts.setdefault(account, _text(cell(n)))
        if code(cell(s)):
            subs.setdefault(account, {})[code(cell(s))] = _text(cell(sn))
    return {"accounts": accounts, "subs": subs, "eik": eik}


# ----------------------------------------------------------------------------- счетоводна статия
def read_posted(rows):
    """{entries: [{no, operation, comment, lines: [{side, account, sub, item, amount, name}]}]}
    — the levels of a side come one under another: the account, its sub-account,
    the items. A line is the lowest level there is."""
    entries, cur, stage = [], None, None
    for r in rows:
        r = list(r) + [None] * 6
        a = r[0]
        m = re.match(r"Статия № (\d+)", a) if isinstance(a, str) else None
        if m:
            cur = {"no": int(m.group(1)), "operation": "", "comment": "", "rows": [], "lines": []}
            entries.append(cur)
            stage = "head"
        elif cur is None:
            continue
        elif isinstance(a, str) and a.startswith("Счетоводна Операция:"):
            cur["operation"], stage = a.split(":", 1)[1].strip(), "comment"
        elif a == "ДЕБИТ":
            stage = "sides"
        elif stage == "comment" and a is not None:
            cur["comment"] += str(a)
        elif stage == "sides" and fold(a) == "сметка":
            stage = "rows"
        elif stage == "rows" and fold(r[1]) == "общо":
            stage = "end"
            cur["lines"] = _side(cur["rows"], 0, "D", _money(r[2])) + _side(cur["rows"], 3, "K", _money(r[5]))
        elif stage == "rows":
            cur["rows"].append(r[:6])
    for e in entries:
        del e["rows"]
    return {"entries": entries}


def _side(rows, at, side, total):
    """One side's rows → lines. Nothing in the report says which level a row is, but the
    sums do: the accounts make the total, the sub-accounts their account, the items
    their sub-account."""
    cells = [(code(r[at]), _text(r[at + 1]), _money(r[at + 2])) for r in rows if code(r[at]) or _text(r[at + 1])]
    tree = next((nodes for end, nodes in _levels(cells, 0, total, 0) if end == len(cells)), None) if len(cells) < 200 else None
    if tree is None:                                              # sums that do not fit: the rows as they are
        return [{"side": side, "account": c, "sub": "", "item": "", "amount": amount, "name": name}
                for c, name, amount in cells]
    lines = []
    for account, name, amount, subs in tree:
        if not subs:
            lines.append({"side": side, "account": account, "sub": "", "item": "", "amount": amount, "name": name})
        for sub, sub_name, sub_amount, items in subs:
            if not items:
                lines.append({"side": side, "account": account, "sub": sub, "item": "", "amount": sub_amount,
                              "name": sub_name})
            lines += [{"side": side, "account": account, "sub": sub, "item": item, "amount": item_amount,
                       "name": sub_name} for item, _name, item_amount, _none in items]
    return lines


def _levels(cells, i, target, level):
    """Every way to read cells from i on as one level (0 accounts, 1 sub-accounts, 2 items)
    that makes the target: (the next cell, [(code, name, amount, lower level)])."""
    if i >= len(cells) or (level == 0 and not re.fullmatch(r"\d{3,6}", cells[i][0])):
        return
    c, name, amount = cells[i]
    lower = [(end, nodes) for end, nodes in _levels(cells, i + 1, amount, level + 1)] if level < 2 else []
    for end, nodes in lower + [(i + 1, [])]:
        node = (c, name, amount, nodes)
        if amount == target:
            yield end, [node]
        else:
            for last, more in _levels(cells, end, target - amount, level):
                yield last, [node] + more


# ----------------------------------------------------------------------------- аналитични обороти
def read_turnover(rows):
    """„Аналитични обороти на сметка“: the sub-accounts of one account over a period —
    {account, name, firm, start, end, subs: {code: {code, name, opening, debit, credit, closing, qty, price, unit}},
    problems}. opening and closing are Дт less Кт. An account kept in quantities (the pounds of a bank account in
    pounds, the goods of 3031) has a „Цена:“ row under each sub-account: qty is then {opening, debit, credit,
    closing} the same way, price the program's price at the end; else qty is None."""
    out = {"account": "", "name": "", "firm": "", "start": None, "end": None, "subs": {}, "problems": []}
    first, total = 0, None
    for i, r in enumerate(rows[:12]):
        for v in r:
            if not isinstance(v, str):
                continue
            m = re.match(r"\s*(\d{3,})\s*-\s*(.*)$", v)
            if m and not out["account"]:
                out["account"], out["name"] = m.group(1), _text(m.group(2))
            m = re.search(r"от:?\s*(\d{2}\.\d{2}\.\d{4}).*?до:?\s*(\d{2}\.\d{2}\.\d{4})", v)
            if m:
                out["start"], out["end"] = _date(m.group(1)), _date(m.group(2))
            if i == 0 and len(v) > 2:
                out["firm"] = _text(v)
        if any(isinstance(v, str) and fold(v) == "подсметка" for v in r):
            first = i + 1
    sub = None
    for r in rows[first:]:
        if all(v is None or isinstance(v, str) and not v.strip() for v in r):
            continue                                               # a page break: the „Цена:“ row may come after it
        a, b = (list(r) + [None, None])[:2]
        price = _PRICE.match(b.strip()) if isinstance(b, str) else None
        if price:
            if sub is not None:
                q = _six(r, _quantity)
                sub["qty"] = {"opening": q[0] - q[1], "debit": q[2], "credit": q[3], "closing": q[4] - q[5]}
                sub["price"], sub["unit"] = _price(price)
            continue
        sub = None
        if isinstance(a, str) and fold(a).startswith("общо"):
            sums = _six(r)
            total = sums[4] - sums[5]
            continue
        if not isinstance(b, str) or not b.strip() or isinstance(a, str) and not a.strip().isdigit():
            continue
        number, _, name = b.strip().partition(" ")
        sums = _six(r)
        sub = out["subs"][number] = {"code": number, "name": _text(name), "opening": sums[0] - sums[1], "debit": sums[2],
                                     "credit": sums[3], "closing": sums[4] - sums[5], "qty": None, "price": None, "unit": ""}
    got = sum((x["closing"] for x in out["subs"].values()), ZERO)
    if total is not None and abs(got - total) > Decimal("0.005"):
        out["problems"].append(f"прочетените подсметки дават {E.money(got)}, а справката — {E.money(total)}")
    if not out["account"]:
        out["problems"].append("справката не казва за коя сметка е („3031 - Продукция“ под заглавието)")
    return out


def read_trial(rows):
    """„Оборотна ведомост“: every account over a period — {start, end, firm, accounts: {code: {opening, debit, credit,
    closing}}}. opening and closing are Дт less Кт. The program's default is the first 4 digits of the accounts: an
    account of 3 digits and one of 4 under it (205, 2051) are two rows, each with its own numbers."""
    out = {"start": None, "end": None, "firm": "", "accounts": {}, "problems": []}
    head, cols = _header(rows, ["сметка", "нач сдо дт", "кр сдо кт"])
    for r in rows[:head]:
        for v in r:
            if not isinstance(v, str):
                continue
            m = re.search(r"от:?\s*(\d{2}\.\d{2}\.\d{4}).*?до:?\s*(\d{2}\.\d{2}\.\d{4})", v)
            if m:
                out["start"], out["end"] = _date(m.group(1)), _date(m.group(2))
            elif not out["firm"] and v.strip() and not fold(v).startswith(("суми", "оборотна")):
                out["firm"] = _text(v)

    def col(name):
        return next((c for h, c in cols.items() if h == name or h.startswith(name)), None)
    at = [col(n) for n in ("нач сдо дт", "нач сдо кт", "дебит", "кредит", "кр сдо дт", "кр сдо кт")]
    if None in at:
        out["problems"].append("не намирам всички колони: Нач.Сдо Дт, Нач.Сдо Кт, Дебит, Кредит, Кр.Сдо Дт, Кр.Сдо Кт")
        return out
    a = cols["сметка"]
    for r in rows[head + 1:]:
        account = code(r[a]) if a < len(r) else ""
        if not re.fullmatch(r"\d{3,6}", account):
            continue
        n = [_money(r[c]) if c < len(r) else ZERO for c in at]
        out["accounts"][account] = {"opening": n[0] - n[1], "debit": n[2], "credit": n[3], "closing": n[4] - n[5]}
    if not out["accounts"]:
        out["problems"].append("няма нито една сметка под заглавията")
    return out


def balance_at(rep, sub, day):
    """(EUR, quantity) of a sub-account in an „Аналитични обороти“ report at the start of a day: its closing balance
    when the report ends the day before, its opening when the report starts that day; None for another day (the
    report then says nothing about that day)."""
    s = rep["subs"].get(sub)
    if s is None:
        return None
    q = s["qty"] or {}
    if rep["end"] and (day - rep["end"]).days == 1:
        return s["closing"], q.get("closing")
    if rep["start"] == day:
        return s["opening"], q.get("opening")
    return None


READERS = {"items": read_items, "journal": read_journal, "numbers": read_numbers, "chart": read_chart, "ibans": read_ibans,
           "posted": read_posted, "turnover": read_turnover, "trial": read_trial}


# ----------------------------------------------------------------------------- text
def describe(rep):
    out = [f"{rep['file']}: {TITLES[rep['kind']]}"]
    if rep["kind"] == "items":
        period = f" за {E.fmt_date(rep['start'])}–{E.fmt_date(rep['end'])}" if rep["end"] else ""
        due = sum((it["balance"] for s in rep["subs"].values() for it in s["items"]), ZERO)
        out[0] += f" по сметка {rep['account'] or '?'}{period}"
        out.append(f"  {len(rep['subs'])} подсметки, {item_count(rep)} партиди, салдо {E.money(abs(due))} "
                   f"{'Дт' if due >= 0 else 'Кт'}")
        out += [f"  ✗ {p}" for p in rep["problems"][:8]]
        if not rep["problems"]:
            out.append("  Сумите по подсметки излизат.")
    elif rep["kind"] == "journal":
        dates = sorted(e["posted"] or e["date"] for e in rep["entries"] if e["posted"] or e["date"])
        out.append(f"  {len(rep['entries'])} статии, {E.fmt_date(dates[0])}–{E.fmt_date(dates[-1])}" if dates
                   else f"  {len(rep['entries'])} статии")
        own = Counter((e["partner_id"], e["partner"]) for e in rep["entries"] if e["type"] in E.BANK_DOC_TYPES).most_common(1)
        if own:                                                    # a bank document is in the firm's own name
            out.append(f"  Фирмата: {own[0][0][1]} {own[0][0][0]}".rstrip())
        if rep["cut"]:
            out.append(f"  ! Файлът свършва на ред {XLS_LAST_ROW} — толкова побира .xls, останалото липсва. "
                       "Изнесете хронологията за по-къс период.")
    elif rep["kind"] == "numbers":
        per = Counter(n["account"] for n in rep["numbers"])
        out.append("  " + ", ".join(f"{a}: {n}" for a, n in per.most_common()))
    elif rep["kind"] == "chart":
        out.append(f"  {len(rep['accounts'])} сметки, {sum(len(s) for s in rep['subs'].values())} подсметки"
                   + (f", фирма с ЕИК {rep['eik']}" if rep["eik"] else ""))
    elif rep["kind"] == "ibans":
        out.append(f"  {len(rep['ibans'])} IBAN-а")
    elif rep["kind"] == "trial":
        period = f" за {E.fmt_date(rep['start'])}–{E.fmt_date(rep['end'])}" if rep["end"] else ""
        out[0] += period
        out.append(f"  {len(rep['accounts'])} сметки" + (f", {rep['firm']}" if rep["firm"] else ""))
        out += [f"  ✗ {p}" for p in rep["problems"]]
    elif rep["kind"] == "turnover":
        period = f" за {E.fmt_date(rep['start'])}–{E.fmt_date(rep['end'])}" if rep["end"] else ""
        out[0] += f" {rep['account'] or '?'} {rep['name']}{period}".rstrip()
        for s in list(rep["subs"].values())[:8]:
            q = s["qty"]
            out.append(f"  {rep['account']}/{s['code']} {s['name']}: начално {E.money(s['opening'])}"
                       + (f" (к-во {E.quantity_text(q['opening'])})" if q else "")
                       + f", крайно {E.money(s['closing'])}" + (f" (к-во {E.quantity_text(q['closing'])})" if q else ""))
        if len(rep["subs"]) > 8:
            out.append(f"  … и още {len(rep['subs']) - 8} подсметки")
        out += [f"  ✗ {p}" for p in rep["problems"]]
    else:
        out.append(f"  {len(rep['entries'])} статии")
    return out


def find(rep, text):
    """The open items with this number, or of a partner with this in the name."""
    wanted, small = bare(text), text.lower()
    out = []
    for s in rep["subs"].values():
        for it in s["items"]:
            if (wanted and any(bare(d["number"]) == wanted for d in it["documents"])) or \
                    (not text.isdigit() and small in s["name"].lower()):
                out.append(f"  {rep['account']}-{s['code']} {s['name']}, партида {it['item']}: {it['what'].lower()} "
                           f"{it['number']} от {E.fmt_date(it['date'])}, остава {E.money(it['balance'])}")
    return out


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--version", action="version", version=f"scheti {E.plugin_version()}")
    ap.add_argument("file", nargs="+")
    ap.add_argument("--find", help="номер на фактура или име на контрагент — в справка с партиди")
    args = ap.parse_args(argv)
    bad = 0
    for path in args.file:
        try:
            rep = load(path)
        except E.InputError as e:
            print(f"Грешка: {e}")
            bad = 2
            continue
        print("\n".join(describe(rep)))
        if args.find and rep["kind"] == "items":
            print("\n".join(find(rep, args.find) or [f"  няма отворена партида за „{args.find}“"]))
    return bad


if __name__ == "__main__":
    sys.exit(main())
