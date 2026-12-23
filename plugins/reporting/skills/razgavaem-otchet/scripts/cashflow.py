#!/usr/bin/env python3
"""cashflow — отчет за паричните потоци по прекия метод (ОПП), from the хронология.

The cash: the accounts whose debit balance the баланс puts on „IV. Парични средства“. A flow is a
correspondence between a cash account and another one (the counter-account): a debit to cash is a
receipt, a credit a payment; a correspondence between two cash accounts is a transfer, not a flow. A flow
goes to a line of the form (reporting/data/cash-flow.csv) by its counter-account and direction
(reporting/data/cash-flow-map.csv), the client's cash_flow_rules first (an account, a partner of it, a
direction). The flows are added up by counter-account, partner and direction — a row of „Движения“ each.

A supplier's payments are split by what its invoices of the period were for: up to its invoices for
non-current assets (the accounts the баланс puts in section „Б. Нетекущи активи“, with their share of the
VAT) they are investing (Б-1), then up to its invoices on 159 (a lease's principal) a lease (В-5); a
customer's receipts up to its invoices for assets sold (705, with the VAT) are investing (Б-1). The client's
file may give such a part as an amount instead (dates.<end>.cash_flow_parts).

СС 7 leaves some of it to the firm, so it is asked once per client (ВО-13, ВО-14): the VAT of the assets' invoices
with the asset or with the trade partners (cash_flow_asset_vat: Б-1 or А-1), the interest and the dividends in the
operating or in the financing activity (cash_flow_rules).

The баланс's cash is only the debit balances: a cash account in credit is a liability (an overdraft, П-В-2).
The change of those credit balances is a flow of its own, in В-3 (получени заеми), so that the form adds up
to the change of the баланс's cash.

In thousands Д and Е are the баланс's cash, and the receipts and payments are rounded by the largest
remainder so that А + Б + В = Е − Д. The year before is the client's (dates.<prior end>.cash_flow).

The workbook „Парични потоци … .xlsx“: ОПП (in thousands), ОПП (EUR) — SUMIFS over the movements,
Движения (the line as a drop-down), Плащания (every flow), Парични сметки, Баланс, Контроли, Списъци,
Указания.
"""
from __future__ import annotations

import os
import re
import sys
from collections import defaultdict
from decimal import Decimal

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)
import books  # noqa: E402
import checked as CH  # noqa: E402
import report as R  # noqa: E402
import rounding  # noqa: E402
import sheets as S  # noqa: E402
import statements as ST  # noqa: E402
import xlsx_writer as X  # noqa: E402

ZERO = Decimal(0)
THOUSAND = Decimal(1000)
NONE = "—"
IN, OUT = "постъпление", "плащане"
OVERDRAFT = "овърдрафт"
CASH = "А-В-IV"
FORM, FORM_EUR, MOVES, FLOWS, ACCOUNTS = "ОПП", "ОПП (EUR)", "Движения", "Плащания", "Парични сметки"
FIXED = "А-Б"
WITH_ASSET, APART = "Б-1", "А-1"                 # cash_flow_asset_vat: the VAT of an asset's invoice


def load(folder=None):
    d = folder or ST._data_dir()
    return {"form": ST.read_csv(os.path.join(d, "cash-flow.csv")),
            "rules": ST.read_csv(os.path.join(d, "cash-flow-map.csv"))}


def map_rule(rules, account, direction):
    """The typical rule: the longest account prefix; one for the direction before one for both."""
    best, key = None, None
    for r in rules:
        if not account.startswith(r["account"]) or r["direction"] not in ("±", direction):
            continue
        k = (len(r["account"]), r["direction"] != "±")
        if key is None or k > key:
            best, key = r, k
    return best


NO_PRIOR = ("Предходната година: попълнете жълтите клетки или дайте миналогодишния ОПП на Claude (във файла на клиента) — "
            "тоталите и Д се смятат сами.")


def same_partner(a, b):
    """The same partner: without case, spaces and punctuation (a name in the client's file is typed)."""
    def key(x):
        return " ".join(re.sub(r"[^\w]+", " ", str(x or "").casefold()).split())
    return key(a) == key(b)


def client_rule(rules, account, partner, direction):
    """The client's rule: the longest account prefix; one for the partner before one for any; one for the
    direction before one for both."""
    best, key = None, None
    for r in rules:
        if not account.startswith(str(r["account"])):
            continue
        if r.get("partner") and not same_partner(r["partner"], partner):
            continue
        if (r.get("direction") or "±") not in ("±", direction):
            continue
        k = (len(str(r["account"])), bool(r.get("partner")), (r.get("direction") or "±") != "±")
        if key is None or k > key:
            best, key = r, k
    return best


class Places:
    """Where an account's balance goes: is it cash, is it a non-current asset."""

    def __init__(self, model):
        self.data, self.client, self.names = model["data"], model["client"], model["names"]
        self.cache = {}

    def target(self, account, side="Дт"):
        key = (account, side)
        if key not in self.cache:
            r = ST.balance_rule(self.data["balance_rules"], account, side, "", self.client["balance_rules"],
                                self.names.get(account, ""))
            self.cache[key] = r["target"] if r else ""
        return self.cache[key]

    def cash(self, account):
        return self.target(account).startswith(CASH)

    def fixed(self, account):
        return self.target(account).startswith(FIXED) and not account.startswith("24")


def entry_pairs(entry):
    """([(debit account, its partner, credit account, its partner, amount)], unpaired lines) — like
    books.pairs, keeping the partners: the side of one account gives each line of the other side a pair."""
    debit = [l for l in entry["lines"] if l["side"] == "D"]
    credit = [l for l in entry["lines"] if l["side"] == "K"]

    def one(lines):
        accounts = {l["account"] for l in lines}
        if len(accounts) != 1:
            return None
        partners = {l["sub_name"] or "" for l in lines}
        return next(iter(accounts)), (next(iter(partners)) if len(partners) == 1 else "")

    k = one(credit)
    if k and debit:
        return [(l["account"], l["sub_name"] or "", k[0], k[1], l["amount"]) for l in debit], []
    d = one(debit)
    if d and credit:
        return [(d[0], d[1], l["account"], l["sub_name"] or "", l["amount"]) for l in credit], []
    return [], debit + credit


def invoice_shares(model, places):
    """What the period's invoices of each partner were for: {partner: {"fixed": supplier's invoices for
    non-current assets, "lease": supplier's invoices on 159, "sold": customer's invoices for assets sold (705),
    "fixed_vat", "sold_vat": their VAT}}."""
    out = defaultdict(lambda: defaultdict(lambda: ZERO))
    for _, e in model["entries"]:
        debit = [l for l in e["lines"] if l["side"] == "D"]
        credit = [l for l in e["lines"] if l["side"] == "K"]
        sup = [l for l in credit if l["account"].startswith("40") and l["sub_name"]]
        if sup:
            whole = sum((l["amount"] for l in sup), ZERO)
            vat = sum((l["amount"] for l in debit if l["account"].startswith("453")), ZERO)
            base = sum((l["amount"] for l in debit), ZERO) - vat
            fixed = sum((l["amount"] for l in debit if places.fixed(l["account"])), ZERO)
            lease = sum((l["amount"] for l in debit if l["account"].startswith("159")), ZERO)
            for l in sup:
                share = l["amount"] / whole if whole else ZERO
                if fixed and base:
                    out[l["sub_name"]]["fixed"] += share * fixed
                    out[l["sub_name"]]["fixed_vat"] += share * vat * fixed / base
                if lease:
                    out[l["sub_name"]]["lease"] += share * lease
        cus = [l for l in debit if l["account"].startswith("41") and l["sub_name"]]
        if cus:
            whole = sum((l["amount"] for l in cus), ZERO)
            vat = sum((l["amount"] for l in credit if l["account"].startswith("453")), ZERO)
            base = sum((l["amount"] for l in credit), ZERO) - vat
            sold = sum((l["amount"] for l in credit if l["account"].startswith("705")), ZERO)
            for l in cus:
                share = l["amount"] / whole if whole else ZERO
                if sold and base:
                    out[l["sub_name"]]["sold"] += share * sold
                    out[l["sub_name"]]["sold_vat"] += share * vat * sold / base
    return out


def compute(model, data_folder=None):
    d = load(data_folder)
    places = Places(model)
    client = model["client"]
    end_in = client["dates"].get(R._iso(model["end"])) or {}
    prior_in = client["dates"].get(R._iso(model["prior_end"])) or {}
    own_rules = client.get("cash_flow_rules") or []
    parts_in = [dict(p, left=Decimal(str(p["amount"]))) for p in (end_in.get("cash_flow_parts") or [])]
    lines = {r["code"]: r for r in d["form"]}

    # the flows, entry by entry
    flows, transfers, unpaired = [], [], []
    for index, e in model["entries"]:
        pairs, rest = entry_pairs(e)
        ref = {"entry": index, "id": e["id"], "no": e["no"], "date": books.entry_day(e),
               "document": " ".join(x for x in (e["document"], e["number"]) if x), "partner": e["partner"] or ""}
        for dr, dp, kr, kp, amount in pairs:
            dc, kc = places.cash(dr), places.cash(kr)
            if dc and kc:
                transfers.append({**ref, "cash": kr, "counter": dr, "amount": amount})
            elif dc:
                flows.append({**ref, "cash": dr, "counter": kr, "cpartner": kp, "direction": IN, "amount": amount})
            elif kc:
                flows.append({**ref, "cash": kr, "counter": dr, "cpartner": dp, "direction": OUT, "amount": amount})
        cash_lines = [l for l in rest if places.cash(l["account"])]
        for l in cash_lines:
            others = sorted({x["account"] for x in rest if x["side"] != l["side"] and not places.cash(x["account"])})
            if not others:
                continue
            flows.append({**ref, "cash": l["account"], "counter": "+".join(others), "cpartner": "",
                          "direction": IN if l["side"] == "D" else OUT, "amount": l["amount"], "several": others})
            unpaired.append(ref)

    # added up by counter-account, partner, direction
    groups = {}
    for f in flows:
        key = (f["counter"], f["cpartner"], f["direction"])
        g = groups.setdefault(key, {"counter": f["counter"], "partner": f["cpartner"], "direction": f["direction"],
                                    "amount": ZERO, "count": 0, "several": f.get("several")})
        g["amount"] += f["amount"]
        g["count"] += 1
        f["group"] = key
    shares = invoice_shares(model, places)
    asset_vat = client.get("cash_flow_asset_vat") or ""
    with_vat = asset_vat != APART
    left = {p: {k: (v[k] + (v[f"{k}_vat"] if with_vat else ZERO)).quantize(Decimal("0.01")) for k in ("fixed", "lease", "sold")}
            for p, v in shares.items()}
    said = "с ДДС" if with_vat else "без ДДС: то е в А-1"
    vat_moved = False
    moves = []
    for key in sorted(groups, key=lambda k: (k[0], k[2], k[1])):
        g = groups[key]
        rest = g["amount"]
        pieces = []
        # a partner the accountant named (a rule or an amount) gets no typical split
        named = any(g["counter"].startswith(str(r["account"])) and r.get("partner")
                    and same_partner(r["partner"], g["partner"])
                    for r in own_rules + parts_in) if g["partner"] else False
        for p in parts_in:                                       # the accountant's amounts
            if (g["counter"].startswith(str(p["account"])) and (not p.get("partner") or same_partner(p["partner"], g["partner"]))
                    and (p.get("direction") or "±") in ("±", g["direction"]) and p["left"] > 0 and rest > 0):
                x = min(p["left"], rest)
                p["left"] -= x
                rest -= x
                pieces.append((p["line"], x, "клиент: сума", p.get("note") or "сума от файла на клиента", False))
        mine = left.get(g["partner"]) if g["partner"] and not named else None
        if mine and rest > 0 and g["counter"].startswith("40") and g["direction"] == OUT:
            for kind, line, why in (("fixed", "Б-1", f"до фактурите на доставчика за дълготрайни активи ({said})"),
                                    ("lease", "В-5", "до фактурите на доставчика по 159 — главница по лизинг")):
                x = min(mine.get(kind, ZERO), rest)
                if x > 0:
                    mine[kind] -= x
                    rest -= x
                    pieces.append((line, x, "типично: по фактурите", why, True))
                    vat_moved = vat_moved or bool(shares[g["partner"]][f"{kind}_vat"])
        if mine and rest > 0 and g["counter"].startswith("41") and g["direction"] == IN:
            x = min(mine.get("sold", ZERO), rest)
            if x > 0:
                mine["sold"] -= x
                rest -= x
                pieces.append(("Б-1", x, "типично: по фактурите", "до фактурите на клиента за продадени дълготрайни "
                               f"активи (705, {said})", True))
                vat_moved = vat_moved or bool(shares[g["partner"]]["sold_vat"])
        if rest:
            pieces.append(_line_for(g, own_rules, d["rules"], lines))
            pieces[-1] = (pieces[-1][0], rest) + pieces[-1][2:]
        for line, amount, rule, note, check in pieces:
            moves.append({"counter": g["counter"], "partner": g["partner"], "direction": g["direction"],
                          "count": g["count"], "amount": amount, "line": line, "rule": rule, "note": note,
                          "check": check, "key": key, "split": len(pieces) > 1})

    # the cash on the баланс, the cash accounts' balances, the overdraft
    b = model["balance"]
    accs = model["accounts"]
    cash_accounts = sorted(a for a in accs if places.cash(a))
    n0 = sum((accs[a]["opening"] for a in cash_accounts), ZERO)
    n1 = sum((accs[a]["closing"] for a in cash_accounts), ZERO)
    c0, c1 = S.dec(b["prior"]["values"].get(CASH)), S.dec(b["current"]["values"].get(CASH))
    o0, o1 = c0 - n0, c1 - n1
    overdraft = o1 - o0
    if overdraft:
        moves.append({"counter": OVERDRAFT, "partner": "", "direction": IN if overdraft > 0 else OUT, "count": 0,
                      "amount": abs(overdraft), "line": "В-3", "rule": "кредитни салда на паричните сметки",
                      "note": "изменението на кредитните салда (овърдрафт, кредитна карта): те са задължения в "
                              "баланса, не отрицателни парични средства", "check": False, "key": None,
                      "split": False})
    eur = defaultdict(lambda: ZERO)
    for m in moves:
        if m["line"] in lines and lines[m["line"]]["kind"] == "line":
            eur[(m["line"], m["direction"])] += m["amount"]
    k0, k1 = int(b["prior_thousands"]["lines"].get(CASH, 0)), int(b["thousands"]["lines"].get(CASH, 0))
    atoms = []
    for code, r in lines.items():
        if r["kind"] == "line":
            atoms.append(((code, IN), eur[(code, IN)] / THOUSAND))
            atoms.append(((code, OUT), -eur[(code, OUT)] / THOUSAND))
    k = rounding.largest_remainder(atoms, k1 - k0)
    k = {key: (v if key[1] == IN else -v) for key, v in k.items()}
    prior = _prior(prior_in, lines, model["currency"])
    explained = sum((f["amount"] if f["direction"] == IN else -f["amount"] for f in flows), ZERO)
    calc = {"lines": d["form"], "moves": moves, "flows": flows, "transfers": transfers, "unpaired": unpaired,
            "eur": eur, "k": k, "cash_accounts": cash_accounts, "n0": n0, "n1": n1, "c0": c0, "c1": c1,
            "o0": o0, "o1": o1, "k0": k0, "k1": k1, "explained": explained, "prior": prior, "shares": shares,
            "asset_vat": asset_vat, "ask_vat": vat_moved and not asset_vat}
    k.update(CH.cells(model, "cashflow", *made_of(calc)))
    return calc


def made_of(calc):
    """What the form is made of: [(key, exact, thousands)] of its lines, key = (line, direction), and of what is not
    from the хронология: the cash on the баланс and the year before."""
    codes = [r["code"] for r in calc["lines"] if r["kind"] == "line"]
    amounts = [((c, d), calc["eur"][(c, d)], calc["k"][(c, d)]) for c in codes for d in (IN, OUT)]
    taken = [(("Д", "салдо"), calc["c0"], calc["k0"]), (("Е", "салдо"), calc["c1"], calc["k1"])]
    return amounts, taken + [((c, f"{d}, предходна година"), x, rounding.thousands(x))
                             for (c, d), x in (calc["prior"] or {}).items()]


def _line_for(g, own_rules, rules, lines):
    """(line, amount, rule, note, check) of a group's rest: the client's rule, the typical one, or none."""
    r = client_rule(own_rules, g["counter"], g["partner"], g["direction"])
    if r is not None and r.get("line") in lines:
        return (r["line"], None, "клиент: " + str(r["account"]) + (f" ({r['partner']})" if r.get("partner") else ""),
                r.get("note") or "", False)
    if g.get("several"):
        found = {(map_rule(rules, a, g["direction"]) or {}).get("line") for a in g["several"]}
        if len(found) == 1 and None not in found:
            line = found.pop()
            return (line, None, "типично: " + "+".join(g["several"]), "статия с няколко сметки — всички към един ред",
                    False)
        return ("А-8", None, "без правило", "статия с няколко сметки от двете страни — изберете реда", True)
    r = map_rule(rules, g["counter"], g["direction"])
    if r is None:
        return ("А-8", None, "без правило", "няма правило: изберете реда", True)
    return (r["line"], None, "типично: " + r["account"], r.get("note") or "", r.get("check") == "yes")


def _prior(prior_in, lines, currency):
    """The year before from the client's file: {(line, direction): amount in the report's currency} or None."""
    raw = prior_in.get("cash_flow")
    if not raw:
        return None
    out = {}
    for line, v in raw.items():
        for key, direction in (("in", IN), ("out", OUT)):
            x = S.dec(v.get(key) if isinstance(v, dict) else None)
            out[(line, direction)] = R.in_currency(x, prior_in.get("cash_flow_currency"), currency)
    return out


# ----------------------------------------------------------------------------- the workbook
def write(model, path, data_folder=None):
    if not model["files"]["хронология"]:
        raise R.E.InputError("ОПП иска хронологията за периода — паричните потоци са кореспонденциите на "
                             "паричните сметки")
    calc = compute(model, data_folder)
    bk = S.Book(model, "ОПП")
    wb = bk.wb
    form_k, form_eur, mv, fl, ac = (wb.add_sheet(n) for n in (FORM, FORM_EUR, MOVES, FLOWS, ACCOUNTS))
    src = S.sources(bk, opr=False)
    choices = [(r["code"], r["text"]) for r in calc["lines"] if r["kind"] == "line"] + [(NONE, "не е паричен поток")]
    S.lists(bk, [("Cash_Lines", "Ред", choices)])
    mi = _moves_sheet(bk, mv, calc)
    _flows_sheet(bk, fl, calc, mi)
    ci = _accounts_sheet(bk, ac, calc, src)
    cells = _form(bk, form_eur, calc, src, mi, exact=True)
    cells_k = _form(bk, form_k, calc, src, mi, exact=False, eur=cells)
    _checks(bk, calc, cells, cells_k, mi, ci)
    _guide(bk)
    for ws in (form_k, form_eur):
        ws.landscape = ws.fit_width = True
    wb.save(path)
    return path


def _moves_sheet(bk, ws, calc):
    heads = ["Насрещна сметка", "Партньор", "Посока", "Брой", "Сума", "Ред", "Ред по правилата", "Правило",
             "Бележка"]
    ws.set(1, 1, "Паричните потоци, събрани по насрещна сметка, партньор и посока. Сменете „Ред“ (жълто) и "
           "ОПП (EUR) се преизчислява; оранжево = различно от правилата. Всеки поток е в „Плащания“.", bk.note)
    for j, h in enumerate(heads, 1):
        ws.set(3, j, h, bk.list_head)
    first = row = 4
    rows = {}
    for m in calc["moves"]:
        ws.set(row, 1, m["counter"], bk.bold)
        ws.set(row, 2, m["partner"] or None)
        ws.set(row, 3, m["direction"])
        ws.set(row, 4, m["count"] or None)
        ws.set(row, 5, m["amount"], bk.money)
        ws.set(row, 6, m["line"], bk.input)
        ws.set(row, 7, m["line"], bk.grey)
        ws.set(row, 8, m["rule"], bk.grey)
        ws.set(row, 9, (m["note"] or "") + (" (част от плащанията към партньора)" if m["split"] else "") or None,
               bk.wrap if m["check"] else bk.grey)
        if m["key"] is not None:
            rows.setdefault(m["key"], row)
        m["row"] = row
        row += 1
    last = max(first, row - 1)
    if row > first:
        ws.choice_from(first, 6, last, "Cash_Lines")
        ws.highlight(f"F{first}:F{last}", f"F{first}<>G{first}", bk.changed)
    ws.widths.update({1: 14, 2: 34, 3: 13, 4: 7, 5: 15, 6: 7, 7: 9, 8: 26, 9: 60})
    ws.freeze = "A4"
    ws.filter = (3, 1, 9)
    return {"counter": S.col_range(MOVES, 1, first, last), "direction": S.col_range(MOVES, 3, first, last),
            "amount": S.col_range(MOVES, 5, first, last), "line": S.col_range(MOVES, 6, first, last),
            "rows": rows, "first": first, "last": last}


def _flows_sheet(bk, ws, calc, mi):
    heads = ["Статия", "Дата", "Документ", "Партньор на статията", "Парична сметка", "Насрещна сметка",
             "Партньор на насрещната", "Постъпление", "Плащане", "Ред в „Движения“"]
    ws.set(1, 1, "Всеки паричен поток от хронологията, и преводите между паричните сметки (те не са потоци).",
           bk.note)
    for j, h in enumerate(heads, 1):
        ws.set(3, j, h, bk.list_head)
    row = 4
    for f in calc["flows"]:
        ws.set(row, 1, f"{f['id']}/{f['no']}" if f["no"] else str(f["id"]))
        if f["date"]:
            ws.set(row, 2, f["date"], bk.date)
        ws.set(row, 3, f["document"] or None)
        ws.set(row, 4, f["partner"] or None)
        ws.set(row, 5, f["cash"])
        ws.set(row, 6, f["counter"], bk.bold)
        ws.set(row, 7, f["cpartner"] or None)
        ws.set(row, 8 if f["direction"] == IN else 9, f["amount"], bk.money)
        ws.set(row, 10, mi["rows"].get(f["group"]))
        row += 1
    for t in calc["transfers"]:
        ws.set(row, 1, f"{t['id']}/{t['no']}" if t["no"] else str(t["id"]))
        if t["date"]:
            ws.set(row, 2, t["date"], bk.date)
        ws.set(row, 3, t["document"] or None)
        ws.set(row, 4, t["partner"] or None)
        ws.set(row, 5, t["cash"])
        ws.set(row, 6, t["counter"], bk.bold)
        ws.set(row, 7, "превод между паричните сметки", bk.grey)
        ws.set(row, 8, t["amount"], bk.grey)
        row += 1
    ws.widths.update({1: 10, 2: 11, 3: 24, 4: 30, 5: 9, 6: 10, 7: 30, 8: 15, 9: 15, 10: 9})
    ws.freeze = "A4"
    ws.filter = (3, 1, 10)


def _accounts_sheet(bk, ws, calc, src):
    m = bk.model
    accs = m["accounts"]
    heads = ["Сметка", "Наименование", f"Салдо {R.bg_date(m['start'])}", "Дебит (постъпления)", "Кредит (плащания)",
             f"Салдо {R.bg_date(m['end'])}"]
    ws.set(1, 1, "Паричните сметки — тези, чието дебитно салдо балансът дава в „IV. Парични средства“. Кредитното "
           "салдо (овърдрафт, кредитна карта) е задължение в баланса.", bk.note)
    for j, h in enumerate(heads, 1):
        ws.set(3, j, h, bk.list_head)
    first = row = 4
    for a in calc["cash_accounts"]:
        x = accs[a]
        ws.set(row, 1, a, bk.bold)
        ws.set(row, 2, x["name"])
        ws.set(row, 3, x["opening"], bk.money)
        ws.set(row, 4, x["debit"], bk.money)
        ws.set(row, 5, x["credit"], bk.money)
        ws.set(row, 6, x["closing"], bk.money)
        row += 1
    last = max(first, row - 1)
    tot = row
    ws.set(tot, 2, "Общо (нетно)", bk.bold)
    for col, v in ((3, calc["n0"]), (6, calc["n1"])):
        ws.set(tot, col, X.Formula(f"SUM({X.ref(first, col)}:{X.ref(last, col)})", v), bk.money)
    bal = tot + 1
    ws.set(bal, 2, "Парични средства по баланса (IV, дебитните салда)", bk.bold)
    ws.set(bal, 3, X.Formula(src["Б"][CASH]["pri"][0], calc["c0"]), bk.money)
    ws.set(bal, 6, X.Formula(src["Б"][CASH]["cur"][0], calc["c1"]), bk.money)
    od = bal + 1
    ws.set(od, 2, "Кредитни салда (на пасива)", bk.bold)
    ws.set(od, 3, X.Formula(f"C{bal}-C{tot}", calc["o0"]), bk.money)
    ws.set(od, 6, X.Formula(f"F{bal}-F{tot}", calc["o1"]), bk.money)
    ws.widths.update({1: 9, 2: 50, 3: 16, 4: 17, 5: 17, 6: 16})
    ws.freeze = "A4"
    return {"n0": S.cell(ACCOUNTS, tot, 3), "n1": S.cell(ACCOUNTS, tot, 6), "o0": S.cell(ACCOUNTS, od, 3),
            "o1": S.cell(ACCOUNTS, od, 6)}


def _form(bk, ws, calc, src, mi, exact, eur=None):
    m = bk.model
    last = 8
    S.header(bk, ws, "ОТЧЕТ ЗА ПАРИЧНИТЕ ПОТОЦИ", "по прекия метод", last, exact)
    for col, text in ((1, "Наименование на паричните потоци"), (2, "Код")):
        ws.set(7, col, text, bk.head)
        ws.set(8, col, None, bk.head)
        ws.merge(7, col, 8, col)
    for c0, text in ((3, f"Текущ период\n{R.bg_date(m['start'])} – {R.bg_date(m['end'])}"),
                     (6, f"Предходна година\nдо {R.bg_date(m['prior_end'])}")):
        ws.set(7, c0, text, bk.head)
        ws.set(7, c0 + 1, None, bk.head)
        ws.set(7, c0 + 2, None, bk.head)
        ws.merge(7, c0, 7, c0 + 2)
        for j, h in enumerate(("постъпления", "плащания", "нетен поток")):
            ws.set(8, c0 + j, h, bk.head)
    for j, h in enumerate(("а", "б", "1", "2", "3", "4", "5", "6"), 1):
        ws.set(9, j, h, bk.num)
    at = {}
    row = 10
    for r in calc["lines"]:
        at[r["code"]] = row
        row += 1
    zero = ZERO if exact else 0
    out = {}
    prior = calc["prior"]
    totals = {r["code"]: [x["code"] for x in calc["lines"] if x["parent"] == r["parent"] and x["kind"] == "line"]
              for r in calc["lines"] if r["kind"] == "total"}
    sections = {r["parent"]: r["code"] for r in calc["lines"] if r["kind"] == "total"}
    order = ([r for r in calc["lines"] if r["kind"] in ("section", "line")]
             + [r for r in calc["lines"] if r["kind"] == "total"]
             + [r for r in calc["lines"] if r["kind"] in ("change", "opening", "closing")])
    for r in order:
        code, kind = r["code"], r["kind"]
        rr = at[code]
        style = "section" if kind == "section" else "total" if kind in ("total", "change", "opening", "closing") else "line"
        ts, cs, ms = bk.styles(style, exact)
        ws.set(rr, 1, r["text"], ts)
        ws.set(rr, 2, code, cs)
        if kind == "section":
            for col in range(3, last + 1):
                ws.set(rr, col, None, bk.empty)
            continue
        if kind == "line":
            for col, direction in ((3, IN), (4, OUT)):
                e = calc["eur"][(code, direction)]
                if exact:
                    f = f'SUMIFS({mi["amount"]},{mi["line"]},"{code}",{mi["direction"]},"{direction}")'
                    out[(code, col)] = e
                    ws.set(rr, col, X.Formula(f, e), ms)
                else:
                    v = calc["k"][(code, direction)]
                    out[(code, col)] = v
                    ws.set(rr, col, S.k_cell(f"{S.q(FORM_EUR)}!{X.ref(rr, col)}", e, v), ms)
            for col, direction in ((6, IN), (7, OUT)):
                v = prior.get((code, direction), ZERO) if prior else None
                if v is not None and not exact:
                    v = rounding.thousands(v)
                out[(code, col)] = v if v is not None else zero
                ws.set(rr, col, v if v else None, bk.input_eur if exact else bk.input_k)
            for col in (5, 8):
                v = out[(code, col - 2)] - out[(code, col - 1)]
                out[(code, col)] = v
                ws.set(rr, col, X.Formula(f"{X.ref(rr, col - 2)}-{X.ref(rr, col - 1)}", v), ms)
            continue
        if kind == "total":
            parts = totals[code]
            for col in range(3, 9):
                v = sum((out[(p, col)] for p in parts), zero)
                out[(code, col)] = v
                ws.set(rr, col, X.Formula(f"SUM({X.ref(at[parts[0]], col)}:{X.ref(at[parts[-1]], col)})", v), ms)
            continue
        if kind == "change":
            subs = [sections[s] for s in ("А", "Б", "В")]
            for col in range(3, 9):
                v = sum((out[(s, col)] for s in subs), zero)
                out[(code, col)] = v
                ws.set(rr, col, X.Formula("+".join(X.ref(at[s], col) for s in subs), v), ms)
            continue
    # Д and Е: the current period from the баланс; the year before ends where this one starts
    rd, re_ = at["Д"], at["Е"]
    item = src["Б"][CASH]
    ref0, v0 = item["pri"] if exact else item["pri_k"]
    ws.set(rd, 5, X.Formula(ref0, v0), bk.styles("total", exact)[2])
    out[("Д", 5)] = v0
    v1 = v0 + out[("Г", 5)]
    ws.set(re_, 5, X.Formula(f"{X.ref(rd, 5)}+{X.ref(at['Г'], 5)}", v1), bk.styles("total", exact)[2])
    out[("Е", 5)] = v1
    ws.set(re_, 8, X.Formula(X.ref(rd, 5), v0), bk.styles("total", exact)[2])
    pv = v0 - out[("Г", 8)]
    ws.set(rd, 8, X.Formula(f"{X.ref(re_, 8)}-{X.ref(at['Г'], 8)}", pv), bk.styles("total", exact)[2])
    for rr in (rd, re_):
        for col in (3, 4, 6, 7):
            ws.set(rr, col, None, bk.empty)
    # the check against the баланс
    rb = re_ + 2
    ref1, b1 = item["cur"] if exact else item["cur_k"]
    ws.set(rb, 1, f"Парични средства по баланса към {R.bg_date(m['end'])}", bk.text_section)
    ws.set(rb, 2, None, bk.code_section)
    ws.set(rb, 5, X.Formula(ref1, b1), bk.styles("section", exact)[2])
    ws.set(rb + 1, 1, "Разлика (Е − баланса)", bk.text_total)
    ws.set(rb + 1, 2, None, bk.code_total)
    d = v1 - b1
    ws.set(rb + 1, 5, X.Formula(f"{X.ref(re_, 5)}-{X.ref(rb, 5)}", d), bk.styles("total", exact)[2])
    ws.highlight(X.ref(rb + 1, 5), f"ABS({X.ref(rb + 1, 5)})>0.004", bk.bad)
    if not prior:
        ws.set(rb + 3, 1, NO_PRIOR, bk.note)
    S.signature(bk, ws, rb + 5, 5)
    ws.widths.update({1: 62, 2: 8, 3: 15 if exact else 11, 4: 15 if exact else 11, 5: 15 if exact else 11,
                      6: 15 if exact else 11, 7: 15 if exact else 11, 8: 15 if exact else 11})
    ws.freeze = X.ref(10, 3)
    return {"diff": (X.ref(rb + 1, 5), d), "change": (X.ref(at["Г"], 5), out[("Г", 5)]), "values": out}


def _checks(bk, calc, cells, cells_k, mi, ci):
    m = bk.model
    dref, d = cells["diff"]
    kref, kd = cells_k["diff"]
    flows = (f'SUMIFS({mi["amount"]},{mi["direction"]},"{IN}",{mi["counter"]},"<>{OVERDRAFT}")'
             f'-SUMIFS({mi["amount"]},{mi["direction"]},"{OUT}",{mi["counter"]},"<>{OVERDRAFT}")')
    explained_ok = abs(calc["explained"] - (calc["n1"] - calc["n0"])) < Decimal(S.EPS)
    formulas = [
        (f"Е = паричните средства по баланса към {R.bg_date(m['end'])} (до цент)",
         f'IF(ABS({S.q(FORM_EUR)}!{dref})<{S.EPS},"{S.OK}","{S.BAD}")', abs(d) < Decimal(S.EPS),
         f"„{FORM_EUR}“: Е = Д + Г, Д и балансът — от листа „{S.BAL}“"),
        ("Същото в хиляди", f'IF({S.q(FORM)}!{kref}=0,"{S.OK}","{S.BAD}")', kd == 0,
         f"„{FORM}“: Е − баланса в хиляди"),
        ("Хронологията обяснява паричните сметки: потоците = крайното − началното салдо",
         S.same(flows, f"{ci['n1']}-{ci['n0']}"), explained_ok,
         f"„{MOVES}“ без овърдрафта и „{ACCOUNTS}“: общо нетно в края − в началото"),
    ]
    remarks = []
    if not explained_ok:
        remarks.append({"group": "ОПП", "ok": False, "text":
                        f"потоците от хронологията дават {S.fmt(calc['explained'])}, а паричните сметки са се "
                        f"изменили с {S.fmt(calc['n1'] - calc['n0'])} — хронологията не е за целия период или "
                        "не се засича с ведомостта"})
    if calc["transfers"]:
        total = sum((t["amount"] for t in calc["transfers"]), ZERO)
        remarks.append({"group": "ОПП", "ok": True, "text": f"преводи между паричните сметки: {len(calc['transfers'])}"
                        f" за {S.fmt(total)} — не са потоци"})
    if calc["o0"] or calc["o1"]:
        remarks.append({"group": "ОПП", "ok": None, "text":
                        f"кредитни салда на паричните сметки (овърдрафт): {S.fmt(calc['o0'])} в началото, "
                        f"{S.fmt(calc['o1'])} в края — изменението е в В-3 като получени (върнати) заеми"})
    seen = set()
    for x in calc["moves"]:
        if not x["check"]:
            continue
        if x["rule"] == "типично: по фактурите":
            remarks.append({"group": "за потвърждение", "ok": None, "text":
                            f"{x['counter']} {x['partner']}: {S.fmt(x['amount'])} в {x['line']} — {x['note']}"})
            continue
        key = (x["rule"], x["note"], x["line"])
        if key in seen:
            continue
        seen.add(key)
        same = [y for y in calc["moves"] if y["check"] and (y["rule"], y["note"], y["line"]) == key]
        accounts = sorted({y["counter"] for y in same})
        remarks.append({"group": "за потвърждение", "ok": None, "text":
                        f"{', '.join(accounts[:6])}{' …' if len(accounts) > 6 else ''} → {x['line']}: {x['note']}"})
    if calc["ask_vat"]:
        remarks.append({"group": "за потвърждение", "ok": None, "text":
                        "ДДС-то по фактурите за дълготрайни активи е в Б-1, заедно с актива. В примера към СС 7 целият ДДС е в "
                        "А-1, при търговските контрагенти: къде да е за този клиент?"})
    if calc["prior"] is None:
        remarks.append({"group": "ОПП", "ok": None, "text":
                        "предходната година е празна: дайте миналогодишния ОПП "
                        f"(dates.{R._iso(m['prior_end'])}.cash_flow във файла на клиента) или попълнете жълтите клетки"})
    remarks += CH.check(m, "cashflow", CH.cell_figures(*made_of(calc)))
    net = {}
    for s in ("А", "Б", "В"):
        codes = [r["code"] for r in calc["lines"] if r["parent"] == s and r["kind"] == "line"]
        net[s] = sum((calc["eur"][(c, IN)] - calc["eur"][(c, OUT)] for c in codes), ZERO)
        net[s + "k"] = sum((calc["k"][(c, IN)] - calc["k"][(c, OUT)] for c in codes), 0)
    headline = [f"ОПП: основна дейност {S.fmt(net['А'])}, инвестиционна {S.fmt(net['Б'])}, финансова "
                f"{S.fmt(net['В'])}; паричните средства {S.fmt(calc['c0'])} → {S.fmt(calc['c1'])}",
                f"ОПП в хиляди: А {net['Аk']}, Б {net['Бk']}, В {net['Вk']}; Д {calc['k0']} → Е {calc['k1']}"]
    S.checks_sheet(bk, formulas, remarks, headline)


def _guide(bk):
    m = bk.model
    S.guide(bk, [
        (f"{m['firm']} — отчет за паричните потоци по прекия метод, {R.bg_date(m['start'])} – {R.bg_date(m['end'])}",
         bk.title),
        "Постъпленията и плащанията по паричните сметки от хронологията, по редовете на формата (основна, "
        "инвестиционна и финансова дейност).",
        "",
        ("Как се чете", bk.bold),
        f"1. „{FORM}“ — отчетът в хиляди; „{FORM_EUR}“ — същият до цент. Д и Е са паричните средства по баланса.",
        f"2. „{MOVES}“ — потоците, събрани по насрещна сметка, партньор и посока, с реда им. Плащанията към "
        "доставчик по фактури за дълготрайни активи са в Б-1, по лизинг — в В-5; останалото — по сметката.",
        f"3. „{FLOWS}“ — всеки поток поотделно (и преводите между паричните сметки, които не са потоци); "
        f"последната колона казва реда му в „{MOVES}“.",
        f"4. „{ACCOUNTS}“ — паричните сметки: салдата и оборотите им. Кредитното салдо (овърдрафт) е задължение — "
        "изменението му е отделен поток в В-3.",
        "",
        ("Как се променя", bk.bold),
        f"• В „{MOVES}“ жълтата клетка „Ред“ има падащ списък (листът „{S.LISTS}“). Сменете реда — "
        f"„{FORM_EUR}“ и „{FORM}“ се преизчисляват. Оранжево = различно от предложеното от плъгина.",
        "• Предходната година (жълтите колони) може да се попълни направо; тоталите и Д се смятат сами.",
        "• Хилядите са ROUND на сумите до цент; поправките по метода на най-големия остатък са в самата формула "
        "(+1 / −1), така че А + Б + В = Е − Д.",
        "• След смяна на ред поправките остават, където са били: ако контролата в хиляди покаже ✗, кажете на "
        "Claude — изгражда отчета отново с новия ред като правило на клиента и хилядите пак се засичат.",
        "• Кажете на Claude кое плащане е в друг ред и защо (например кой доставчик е за дълготрайни активи и с "
        "каква сума) — то става правило на клиента.",
    ])
