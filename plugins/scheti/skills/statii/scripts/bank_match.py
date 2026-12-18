#!/usr/bin/env python3
"""bank_match — which account, sub-account and item (партида) each bank operation goes to.

    match(operations, books, settings, answers)  →  [posting], in the operations' order

A posting: {n, status, why, question, operation (code), partner, lines: [{account, sub,
item, amount, name, number, date, left}], missing: [what the report of open items does
not have], absent: [the documents the basis names that are not open], confirmed, skip}.
The lines are the other side of the bank account and make
the operation's amount; a negative line is written on the opposite side (a credit note
taken off a payment). `skip`: the entry is already made with another statement (a
transfer between the firm's own accounts is in both). `asks`: a setting of the client
answers it (whose account an IBAN is, where own transfers are booked), not a question of
its own. A question is always about the proposal: „да“ takes it as it stands.

Status, in the accountants' words:
  сигурно             the invoices named, or the month, make the amount exactly; or the
                      client's own rule says so
  вероятно            one explanation fits the amount, but the basis does not say it
  несигурно           a part or all of it is a guess — the accountant decides
  няма документ       the basis names a document that is not among the open items: the
                      money waits on the account for that, with the number in its comment
  чака справка        the payment is for invoices newer than the report of open items:
                      a new report answers it
  трябва информация   it cannot be booked without an answer
Only „сигурно“ and what the accountant confirmed goes into an import file (bank.py).

How the statement is read: the client's rules, taxes and bank charges; then the
invoices named in the basis, over the whole statement, before anything is guessed —
a payment never takes an item another one names; then payments known by their words
(salaries, dividends, own accounts, cash); then the partner, known by IBAN or name or
named in the basis, with the month, the date or the items that make the amount; last,
what is left of a payment after its invoices, and what nothing explains.

A bank account in a currency (pounds; bank.py, bank_fx.py): the operations are in that currency, and so are
the items of the partners kept in quantities (4112) — compared in pounds. An item kept in euro only (4111, a
supplier booked in euro) is compared at the operation's rate: the bank's own, when it gives the amount in euro,
else the day's (op["rate"]); its few per cent off are the rate, not a part of it. Euro values and the 624 / 724
of each статия are bank_fx.py's. Currency sold or bought (УниКредит's „Deal Rate“) is booked with the
statement of the currency account only.
"""
from __future__ import annotations

import bisect
import calendar
import datetime as _dt
import difflib
import functools
import os
import re
import sys
from collections import Counter
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bank_statement as S  # noqa: E402
import operations as O  # noqa: E402
import reports as R  # noqa: E402
import scheti_engine as E  # noqa: E402

ZERO = Decimal(0)
CENT = Decimal("0.01")
SURE, LIKELY, UNSURE, ABSENT, WAIT, ASK = "сигурно", "вероятно", "несигурно", "няма документ", "чака справка", "трябва информация"
STATUSES = (SURE, LIKELY, UNSURE, ABSENT, WAIT, ASK)
NEW_ITEM = "$"                           # the program opens an item and names it after the document
SMALL = Decimal("1.00")                  # a difference up to this (and 2% of the payment) is a slip, not an invoice
EARLY = 5                                # days a payment may be before its invoice without a remark
RATE_SLIP = Decimal("0.03")              # a payment in currency may differ this much from the invoice booked at БНБ's rate
# What is known of a number the basis names and is not open: another payment closes it, the journal has it closed, it is
# newer than the report, the journal does not have it, it is older than what is open, there is no report to look in.
GIVEN, PAID, NEW, NEVER, OLD, UNREAD = "given", "paid", "new", "never", "old", "unread"
LATE, MISSING = (NEW, NEVER), (NEW, NEVER, OLD)                    # a newer report may have it; it is not found, whatever the reason
_TOLD = {NEW: ("не е в справката", "не са в справката"),
         NEVER: ("не е осчетоводена — няма я и в хронологията", "не са осчетоводени — няма ги и в хронологията"),
         OLD: ("не е сред отворените партиди (вече закрита?)", "не са сред отворените партиди (вече закрити?)"),
         UNREAD: ("не е проверена — няма справка", "не са проверени — няма справка")}
_EXCHANGE = re.compile(r"FXS-FX|DEAL RATE|ПОКУПКО-ПРОДАЖБА НА ВАЛУТА|ПОКУПКА НА ВАЛУТА|ПРОДАЖБА НА ВАЛУТА")
_FOREIGN = re.compile(r"\d\s?(USD|GBP|CHF|RON|TRY|PLN|CZK|HUF|SEK|NOK|DKK|JPY|CNY|CAD|AUD|AED|UAH|RSD|MKD)\b")

# The operation for an account, when the client's journal does not say (codes: operations.CODES).
_OPERATIONS = (("411", "411"), ("412", "412"), ("401", "401"), ("402", "402"), ("452", "429"), ("45", "453"),
               ("46", "461"), ("421", "424"), ("422", "422"), ("425", "425"), ("62", "621"), ("72", "721"),
               ("503", "513"), ("504", "513"), ("444", "444"), ("151", "152"))


# ----------------------------------------------------------------------------- numbers, dates, months in a text
_D, _M, _Y = r"(0?[1-9]|[12]\d|3[01])", r"(0?[1-9]|1[0-2])", r"(20\d{2})"
_DATE = re.compile(rf"(?<!\d){_D}([./,-])\s?{_M}\2\s?(20\d{{2}}(?!\d)|\d{{2}}(?![./-]?\d))")
_UNTIL = re.compile(rf"\bдо\s+{_D}[./]{_M}(?:[./](20\d{{2}}|\d{{2}}))?(?!\d)", re.I)
_MONTHS = re.compile(rf"(?<!\d){_M}\s?[-–]\s?{_M}[./, ]\s?{_Y}(?!\d)")
_MONTH = re.compile(rf"(?<!\d){_M}[./, ]\s?{_Y}(?!\d)")
_MONTH_WORD = re.compile(rf"\b(?:м|m|мес|месец|месеца|mesec)\b\s?\.?\s?{_M}(?!\d)", re.I)
_MONTH_NAMES = ("януар", "февруар", "март", "април", "май", "юни", "юли", "август", "септемвр", "октомвр", "ноемвр",
                "декемвр")


def _year(text):
    y = int(text)
    return y + 2000 if y < 100 else y


def dates_in(text):
    """The dates written in a text; „05112026“ too."""
    out = []
    for d, _sep, m, y in _DATE.findall(text):
        try:
            out.append(_dt.date(_year(y), int(m), int(d)))
        except ValueError:
            continue
    return out + [d for d in map(_compact_date, re.findall(r"(?<!\d)\d{8}(?!\d)", text)) if d]


def _compact_date(run):
    """The date „05112026“ or „051126“ is, or False."""
    try:
        year = int(run[4:]) + (2000 if len(run) == 6 else 0)
        return 2000 <= year < 2100 and _dt.date(year, int(run[2:4]), int(run[:2]))
    except ValueError:
        return False


def _undated(text):
    """The text with blanks for its dates and months."""
    for pattern in (_DATE, _MONTHS, _MONTH, _MONTH_WORD):
        text = pattern.sub(lambda m: " " * len(m.group()), text)
    return text


def numbers_in(text, known=()):
    """The numbers in a text that may be document numbers, without leading zeros, in their
    order. Dates and months are not among them; „0000045 001“ is 45001 when that is known."""
    plain = _undated(text)
    out, runs = [], [(m.group(), m.end()) for m in re.finditer(r"\d+", plain)]
    for i, (run, end) in enumerate(runs):
        n = run.lstrip("0")
        if len(run) == 8 and n not in known and _compact_date(run):
            continue
        if n and n not in out:
            out.append(n)
        if i + 1 < len(runs) and plain[end:end + 1] == " " and runs[i + 1][1] == end + 1 + len(runs[i + 1][0]):
            joined = (run + runs[i + 1][0]).lstrip("0")
            if joined in known and len(run + runs[i + 1][0]) >= 8 and joined not in out:
                out.append(joined)
    return out


# What stands before a document's number — after „№“ alone a short number may be anything's — and what makes it another's.
_DOC = r"(?:ф(?:акт[а-я]*|ак|д|-?р[аи])?|ки|известие|fakt[a-z]*|f-?r[ai]|inv(?:oices?)?)"
_DOC_WORD, _NO_WORD = re.compile(_DOC, re.I), re.compile(r"№|n|no|nr|номера?", re.I)
_GLUED = re.compile(rf"(?:{_DOC}|no|n)-?(\d+)", re.I)               # „ф1201“, „INV38199“
_OTHERS = re.compile(r"дог[а-я]*|dog[a-z]*|contract|проформ[а-я]*|pro|proforma|клиент[а-я]*|кл|client|абонат[а-я]*|аб|полиц[а-я]*|"
                     r"поръчк[а-я]*|order|заявк[а-я]*|сметк[а-я]*|партид[а-я]*|еик|егн|булстат|eik|egn|тел|tel|iban", re.I)
_LINKS = re.compile(r"и|and|от|ot|до|do|to|г|дата|date", re.I)
_RANGE = re.compile(r"\s*(?:[-–—÷]|до|do|to)\s*№?\s*", re.I)
_CURRENCY = r"\s?(?:лв|bgn|eur|евро|usd|€|\$)"
_MONEY, _PRICE = re.compile(rf"[.,]\d\d(?![\d,])|{_CURRENCY}", re.I), re.compile(rf"(?:[.,]\d\d)?{_CURRENCY}", re.I)
LONGEST = 500                            # numbers in a range; a longer one is two numbers


def _between(a, b):
    """The numbers of a range „1202-1205“, or () when the two are not its ends."""
    a, b = a.lstrip("0"), b.lstrip("0")
    if not a or len(a) != len(b) or len(a) < 3 or not 0 < int(b) - int(a) < LONGEST or len(b) == 4 and 2015 <= int(b) <= 2035:
        return ()
    return tuple(str(n) for n in range(int(a), int(b) + 1))


@functools.lru_cache(maxsize=4096)
def documents_in(text):
    """The numbers a text gives as documents', without leading zeros: after „ф.“, „фактура“, „inv“, „№“, with the list
    that follows; written with all ten digits, with zeros or after „фактура на …“; or alone in the text. „1202-1205“ and
    „от 1202 до 1205“ are all the numbers of the range. A number with letters in it stays as the bank wrote it."""
    plain, out = _undated(text), []
    runs = [(m.group(), m.start(), m.end()) for m in re.finditer(r"№|[^\W_]+(?:[-/][^\W_]+)*", plain)]
    alone = not any(re.search(r"[^\W\d_]|№", r) and not _LINKS.fullmatch(r) for r, _a, _b in runs)
    mode, first, last, skip, said = "", False, None, 0, False      # mode: doc, no, other (a contract's, a client's …)
    for run, start, end in runs:
        if start < skip:                                           # the cents of an amount
            continue
        if not re.search(r"\d", run):
            if _DOC_WORD.fullmatch(run):
                mode, first = ("doc", True) if mode != "other" else (mode, first)
                said = said or mode == "doc"
            elif _NO_WORD.fullmatch(run):
                mode, first = mode or "no", True
            elif _OTHERS.fullmatch(run):
                mode = "other"
            elif not _LINKS.fullmatch(run) or mode == "other" and run.lower() in ("и", "and"):
                mode = ""
            continue
        glued = _GLUED.fullmatch(run)
        if glued:
            mode, first, run = "doc", True, glued.group(1)
        whole = len(run) == 10 and (run.startswith("00") or said and mode != "other" and run[0] != "0")
        if mode == "other" and not whole:
            mode = ""
            continue
        parts, named = re.split(r"[-/]", run), mode == "doc" or alone
        if run.isdigit():
            money = (_PRICE if first and mode == "doc" else _MONEY).match(plain, end)       # „Ф-РИ 2950.31.10“: a date
            if money and not whole:
                skip = money.end()
                continue
            n, near = run.lstrip("0"), last and last[0].isdigit() and abs(int(last[0]) - int(run)) < LONGEST
            if (len(run) == 8 or len(run) == 6 and not first and not near) and _compact_date(run):
                continue
            year = len(run) == 4 and 2015 <= int(run) <= 2035 and not first and not near
            enough = first or (len(n) >= min(3, len(last[0])) and abs(len(n) - len(last[0])) < 2 if last else len(n) > 2)
            if n and (whole or named and enough and not year or mode == "no" and len(run) > 3):
                out += (_between(last[0], n) if last and _RANGE.fullmatch(plain, last[1], start) else ()) or (n,)
                last = (n, end)
        elif all(p.isdigit() for p in parts):
            same = len({len(p) for p in parts}) == 1 and len(parts[0]) > 2 and parts[0][:2] != "20"
            if named or mode == "no" and len(parts[0]) > 3 or len(parts[0]) == 10:
                if len(parts) == 2 and len(parts[1]) in (2, 4) and not same and "/" in run or parts[-1][:2] == "20" and len(parts) == 2 and len(parts[1]) == 4:
                    out.append(parts[0].lstrip("0"))               # „1201/2026“: the year
                elif same:
                    out += ("-" in run and len(parts) == 2 and _between(*parts)) or [p.lstrip("0") for p in parts]
                else:
                    out.append(run)
        elif (named or mode == "no" and len(run) > 4 or re.match(rf"{_DOC}[-/]", run, re.I)) and not re.fullmatch(r"\d+[^\W\d_]{1,4}", run):
            out.append(run)
        first = False
    return tuple(dict.fromkeys(n for n in out if n))


def periods_in(text, today):
    """The periods a text speaks of, as (first day, last day): „м.10“, „месец 10“, „10.2026“,
    „01-10.2026“, „октомври“, „до 30.09“ (everything until then, or only from that year).
    A month without a year is the last such month before today."""
    low = " ".join(text.lower().split())
    last = lambda month: today.year - (month > today.month)
    dates = dates_in(low)
    if len(dates) == 2 and re.search(r"\bот\b.{4,14}\bдо\b", low):
        return [(min(dates), max(dates))]
    m = _UNTIL.search(low)
    if m:
        year = _year(m.group(3)) if m.group(3) else last(int(m.group(2)))
        try:
            end = _dt.date(year, int(m.group(2)), int(m.group(1)))
        except ValueError:
            return []
        return [(_dt.date.min, end), (_dt.date(year, 1, 1), end)]
    plain = _DATE.sub(" ", low)
    found = [(int(y), int(a), int(b)) for a, b, y in _MONTHS.findall(plain)] or \
        [(int(y), int(a), int(a)) for a, y in _MONTH.findall(plain)] or \
        [(last(int(a)), int(a), int(a)) for a in _MONTH_WORD.findall(plain)] or \
        [(last(i), i, i) for i, name in enumerate(_MONTH_NAMES, start=1) if re.search(rf"\b{name}", plain)]
    if not found:
        return []
    (y1, a, _b), (y2, _a, b) = min(found), max(found)
    return [(_dt.date(y1, a, 1), _dt.date(y2, b, calendar.monthrange(y2, b)[1]))]


# ----------------------------------------------------------------------------- names
_TO_LATIN = dict(zip("АБВГДЕЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЬЮЯ",
                     "A B V G D E ZH Z I I K L M N O P R S T U F H TS CH SH SHT A I U A".split()))
_LEGAL = set("EOOD OOD AD EAD ET KD SD LTD LLC GMBH INC SPA SRL SA BV KG CO KHT ADSITS DZZD LIMITED COMPANY GRUP "
             "BALGARIA BULGARIA BG KLON PLC AS AO I AND THE".split())
# What both alphabets' spellings of one name agree on: „INTERNATIONAL“ and „ИНТЕРНЕШЪНЪЛ“ are NTRNSNL.
_SOUNDS = (("TION", "SHN"), ("SION", "SHN"), ("DZH", "G"), ("ZH", "G"), ("SHT", "ST"), ("CH", "C"), ("TS", "C"),
           ("PH", "F"), ("TH", "T"), ("CI", "SI"), ("CE", "SE"), ("C", "K"), ("Q", "K"), ("Z", "S"))


def name_words(name):
    """The words that tell one name from another: Latin letters, without ЕООД and the like; „А.Б.В.Г.“ is one word."""
    s = re.sub(r"\b(?:[^\W\d]\.\s?){2,}", lambda m: re.sub(r"\W", "", m.group()) + " ", str(name or "").upper())
    latin = "".join(_TO_LATIN.get(ch, ch) for ch in s)
    for a, b in (("Y", "I"), ("J", "I"), ("W", "V"), ("X", "KS"), ("CK", "K")):
        latin = latin.replace(a, b)
    return [w for w in re.findall(r"[A-Z]+|\d+", latin) if w not in _LEGAL and len(w) > 1]


@functools.lru_cache(None)
def _sounds(word):
    for a, b in _SOUNDS:
        word = word.replace(a, b)
    return re.sub(r"(.)\1+", r"\1", re.sub(r"[AEIOUH]", "", word))


def _alike(s, t):
    if 2 * min(len(s), len(t)) < 0.85 * (len(s) + len(t)):
        return 0
    return difflib.SequenceMatcher(None, s, t).ratio()


def same_name(a, b):
    """How surely two names (lists of name_words) are one: 2 the same words, 1.5 the same in the
    other alphabet, 1 one inside the other, under 1 nearly the same, 0 different."""
    if not a or not b:
        return 0
    sa, sb = set(a), set(b)
    if sa == sb:
        return 2
    small, large = sorted((sa, sb), key=len)
    if small <= large and (len(small) > 1 or len(next(iter(small))) > 5):
        return 1
    xs, ys = [_sounds(w) for w in a], [_sounds(w) for w in b]
    x, y, p, q = "".join(xs), "".join(ys), "".join(a), "".join(b)
    short = min(len(x), len(y))
    if x == y and short > 4:
        return 1.5
    if len(p) != len(q) and min(len(p), len(q)) > 11 and (p.startswith(q) or q.startswith(p)):
        return 1                                                   # a name the bank or the program cut
    if short > 5 and _alike(x, y) >= 0.9:
        return _alike(x, y)
    for one, two in ((a, sb), (b, sa)):                            # a person with and without the middle name
        if len(one) == 3 and one[0] in two and one[2] in two:
            return 0.9
    for one, two in ((xs, ys), (ys, xs)):                          # some of the words, in the other alphabet
        one = {w for w in one if len(w) > 1}
        if len(one) > 1 and len("".join(one)) > 4 and one <= set(two):
            return 0.9
    if p[0] == q[0] and short > 2 and (_alike(p, q) >= 0.88 or _alike(x, y) >= 0.85 and _alike(p, q) >= 0.75):
        return 0.85
    return 0


# ----------------------------------------------------------------------------- what the books know
def payer(op):
    """What the other side of an operation is remembered by: its IBAN, or the merchant of a card payment."""
    return op["iban"] or op.get("card") or ""


class Item:
    """One open item. `left` is what is still due on it — by a client, to a supplier; under 0 for a
    credit note or an overpayment. For a bank account in a currency (`currency`) an item kept in quantities
    is due in that currency: `left` is its quantity; `value` and `qty` are what the report had — euro and
    quantity, due the same way (qty None: an item in euro only) — `price` the program's, euro for one."""
    __slots__ = ("account", "sub", "name", "code", "number", "date", "what", "left", "numbers", "by", "qty", "value",
                 "price")

    def __init__(self, account, sub, name, it, currency=False):
        self.account, self.sub, self.name, self.code = account, sub, name, it["item"]
        self.number, self.date, self.what, self.by = it["number"], it["date"], it["what"], None
        due = 1 if account.startswith("41") else -1
        self.value = it["balance"] * due
        self.qty = it["qty"] * due if it.get("qty") is not None else None
        self.price = it.get("price")
        self.left = self.qty if currency and self.qty is not None else self.value
        self.numbers = {R.bare(d["number"]) for d in it["documents"]
                        if d["number"] and not re.match(r"банково|касов|приходен|разходен", d["what"], re.I)}

    def label(self):
        return (R.bare(self.number) or self.number) + (f" от {self.date:%d.%m.%Y}" if self.date else "")


def _age(it):
    return it.date or _dt.date.min, len(it.code), it.code


def _listed(items, most=8):
    return ", ".join(R.bare(it.number) or it.number for it in items[:most]) + (" …" if len(items) > most else "")


class Books:
    """The client's reports, ready to ask: whose is an IBAN or a name, which item has a number,
    how such payments were booked before."""

    def __init__(self, loaded=(), ibans=None, bank_account="", chart=None, currency=False):
        self.items, self.ends, self.names, self.vat = [], {}, {}, {}
        self.accounts, self.subs, self.journal, self.usage = {}, {}, None, {}
        self.bank, self.transfers = bank_account, []               # booked transfers between own accounts
        self.rules = []                                            # the client's rules that name a partner (match)
        self.ibans = ibans if ibans is not None else {}
        self.currency = currency
        self.quantitative = set()                                  # (account, sub) kept in a currency (in quantities)
        for rep in loaded:
            if rep["kind"] == "items":
                self.ends[rep["account"]] = rep["end"]
                for s in rep["subs"].values():
                    self._name(rep["account"], s["code"], s["name"])
                    if s.get("quantity"):
                        self.quantitative.add((rep["account"], s["code"]))
                    self.items += [Item(rep["account"], s["code"], s["name"], it, currency) for it in s["items"]]
            elif rep["kind"] == "numbers":
                for n in rep["numbers"]:
                    self._name(n["account"], n["sub"], n["sub_name"], n["partner"])
                    self.vat.setdefault((n["account"], n["sub"]), n["vat"])
            elif rep["kind"] == "chart":
                self.accounts, self.subs = rep["accounts"], rep["subs"]
            elif rep["kind"] == "journal":
                self.journal = rep
            elif rep["kind"] == "ibans":
                for iban, places in rep["ibans"].items():
                    for k in places:
                        self.learn(iban, k["account"], k["sub"], k["name"])
        for account, subs in self.subs.items():
            for sub, name in subs.items():
                self._name(account, sub, name)
        if chart and not self.accounts:
            self.accounts = {a: "" for a in chart}
        self.before = []                                           # earlier bank entries with one account on the other side
        if self.journal:
            self.usage = R.usage(self.journal, bank_account)
            self._learn_from_entries(bank_account)
        self.words = {key: [w for w in {tuple(name_words(n)): 1 for n in names} if w] for key, names in self.names.items()}
        self.by_number, self._partners, self._closed, self._numbers = {}, {}, None, None
        for it in self.items:
            for n in it.numbers:
                self.by_number.setdefault(n, []).append(it)
        self.ours = sorted({int(n) for it in self.items if it.account.startswith("41") for n in it.numbers if n.isdigit()})

    def _name(self, account, sub, *names):
        known = self.names.setdefault((account, sub), [])
        known += [n for n in names if n and n not in known]

    def _learn_from_entries(self, bank_account):
        """Earlier bank entries: the IBANs in their comments (the comments this skill writes carry them), and
        what the same words or the same amount were booked to."""
        for e in self.journal["entries"]:
            own = next((l for l in e["lines"] if l["account"] == bank_account), None)
            others = {(l["account"], l["sub"], l["sub_name"]) for l in e["lines"] if l["account"] != bank_account}
            if not own or not others:
                continue
            for account, _sub, _name in others:
                if account.startswith(("503", "504")):
                    ends = (account, bank_account) if own["side"] == "D" else (bank_account, account)
                    self.transfers.append({"date": e["posted"] or e["date"], "ends": ends, "amount": own["amount"],
                                           "where": f"в хронологията, {e['number']}"})
            iban = S.find_iban(e["comment"]) if e["comment"] else ""
            for account, sub, name in others if iban else ():
                self.learn(iban, account, sub, name)
            if len(others) == 1:
                account, sub, _name = next(iter(others))
                self.before.append((own["side"] == "D", own["amount"], _letters(e["comment"]), account, sub, e["number"]))

    def learn(self, iban, account, sub, name=""):
        """Remember whose an IBAN is; True when that is new. Not an account at БНБ: one IBAN of НАП takes many taxes."""
        if iban[4:8] == "BNBG":
            return False
        known = self.ibans.setdefault(iban, [])
        if any(k["account"] == account and k["sub"] == sub for k in known):
            return False
        known.append({"account": account, "sub": sub, "name": name})
        return True

    def name_of(self, account, sub=""):
        return (self.names.get((account, sub)) or [""])[0] if sub else self.accounts.get(account, "")

    def _booked(self):
        """The invoices of the journal: {(account, number): the item it opened}, {item: the bank document that closed it}."""
        if self._closed is None:
            opened, paid = {}, {}
            for e in (self.journal or {"entries": []})["entries"]:
                for l in e["lines"]:
                    if l["item"] and l["account"][:2] in ("40", "41"):
                        key = (l["account"], l["sub"], l["item"])
                        if e["type"] in ("1", "2", "3"):
                            opened.setdefault((l["account"], R.bare(e["number"])), key)
                        elif e["type"] in E.BANK_DOC_TYPES:
                            paid[key] = e["number"]
            self._closed = opened, paid
        return self._closed

    def settled(self, account, number):
        """What the journal knows of an invoice that is no longer open: the text for „защо“, or ""."""
        opened, paid = self._booked()
        key = opened.get((account, number))
        return "" if not key else f"{number} вече е закрита" + (f" с {paid[key]}" if key in paid else "")

    def skipped(self, number):
        """Whether one of the firm's own invoice numbers is missing from the journal, between numbers that are there."""
        if self._numbers is None:
            self._numbers = sorted({int(n) for a, n in self._booked()[0] if a.startswith("41") and n.isdigit()})
        at = bisect.bisect_left(self._numbers, int(number))
        return 0 < at < len(self._numbers) and int(number) != self._numbers[at] < self._numbers[at - 1] + 50

    def like_ours(self, number):
        """(whether open invoices of the firm have numbers like this one, whether it is newer than them)"""
        if not number.isdigit():
            return False, True
        n, size = int(number), len(number)
        some = self.ours[bisect.bisect_left(self.ours, max(n - 20000, 10 ** (size - 1))):
                         bisect.bisect_left(self.ours, min(n + 20000, 10 ** size))]
        return bool(some) or bool(self.ours) and 0 < n - self.ours[-1] < 1000, not some or n > some[-1]

    def partners(self, op, account):
        """{sub-account: how surely} for the other side of an operation — 3 by a rule of the client, its IBAN or
        its card merchant, else as same_name says; only the best."""
        key = (payer(op), op["name"], account, op["basis"] if self.rules else "")
        if key not in self._partners:
            out = {R.code(r["sub"]): 3 for r in self.rules if R.code(r["account"]) == account and _rule_fits(r, op)} or \
                {k["sub"]: 3 for k in self.ibans.get(payer(op), []) if k["account"] == account}
            words = name_words(op["name"])
            if words and not out:
                for (a, sub), variants in self.words.items():
                    if a == account:
                        score = max((same_name(words, list(v)) for v in variants), default=0)
                        if score:
                            out[sub] = score
            best = max(out.values(), default=0)
            self._partners[key] = {s: v for s, v in out.items() if v == best}
        return self._partners[key]

    def named_in(self, text, account):
        """The sub-accounts of an account whose name is in a text, the longest name only: „ОТ ИМЕТО НА …“."""
        words, best, length = name_words(text), set(), 0
        for (a, sub), variants in self.words.items():
            if a != account:
                continue
            for v in variants:
                n = len(v)
                if n < max(length, 1) or n == 1 and (len(v[0]) < 4 or v[0].isdigit()):
                    continue
                if any(tuple(words[i:i + n]) == v for i in range(len(words) - n + 1)):
                    best, length = ({sub}, n) if n > length else (best | {sub}, n)
        return best

    def as_before(self, op):
        """Where such a payment went before: (account, sub-account, why), or None — by its IBAN, by the words of its
        basis in the comments of earlier entries, or by an amount that always went to one place. Clients and
        suppliers are not answered here: their payments close invoices."""
        usual = lambda places: next(iter(places)) if len(places) == 1 and next(iter(places))[0][:2] not in ("40", "41") else None
        place = usual({(k["account"], k["sub"]) for k in self.ibans.get(payer(op), [])})
        if place:
            return *place, "досега по този IBAN" if op["iban"] else "досега при този търговец"
        words, same = _letters(op["basis"]), [b for b in self.before if b[0] == op["incoming"]]
        if len(words) > 9:
            hits = [b for b in same if words in b[2]]
            place = usual({b[3:5] for b in hits})
            if place:
                return *place, f"такова основание е осчетоводено така в {hits[-1][5]}"
        hits = [b for b in same if b[1] == op["amount"]]
        place = usual({b[3:5] for b in hits}) if len(hits) > 2 else None
        return (*place, f"същата сума досега — {len(hits)} пъти") if place else None

    def sub_named(self, account, words):
        """The sub-account of an account whose name has one of the words (a regular expression), or ""."""
        known = [(s, n) for (_d, a), u in self.usage.items() if a == account for (s, n), _c in u["subs"].most_common()]
        known += list((self.subs.get(account) or {}).items())
        known += [(sub, n) for (a, sub), names in self.names.items() if a == account for n in names]
        return next((s for s, n in known if re.search(words, n or "", re.I)), "")

    def account_like(self, incoming, account):
        """The client's own account for a kind of payment: the usual one when the client has it, else the one
        of the same group the bank entries use, else the only one of the group in the chart."""
        used = Counter({a: u["count"] for (d, a), u in self.usage.items() if (d == "in") == incoming})
        if account in used or not used and not self.accounts:
            return account
        group = [a for a, _n in used.most_common() if a.startswith(account[:3])] or \
            ([] if account in self.accounts else [a for a in self.accounts if len(a) > 3 and a.startswith(account[:3])][:2])
        return group[0] if group and (len(group) == 1 or group[0] in used) else account

    def other_banks(self):
        """The firm's other bank accounts: those of the transfers in the books, else those of the chart."""
        ends = {a for t in self.transfers for a in t["ends"]} or {a for a in self.accounts if re.fullmatch(r"50[34]\d+", a)}
        return sorted(ends - {self.bank})

    def has(self, account):
        """Whether the client has an account: in the chart, or used with the bank."""
        return account in self.accounts or any(a == account for _d, a in self.usage)

    def operation(self, incoming, account):
        """The operation the client's bank entries use for this account, else the usual one. Suppliers and clients
        keep theirs also when the money goes the other way (a credit note paid back)."""
        u = self.usage.get(("in" if incoming else "out", account)) if account[:2] not in ("40", "41") else None
        for name, _n in u["operations"].most_common() if u else []:
            code = _operation_code(name)
            if code and code != "915":                             # „За уточняване“ has another code in some databases
                return code
        if account.startswith("501"):
            return "503" if incoming else "530"
        return next((c for start, c in _OPERATIONS if account.startswith(start)), "411" if incoming else "401")


def _rule_fits(rule, op):
    """Whether a rule of the client (profile, bank.rules) is about this operation: its words, its IBAN, its direction."""
    words = [rule["when"]] if isinstance(rule.get("when"), str) else rule.get("when") or []
    if rule.get("direction") not in (None, "", "in" if op["incoming"] else "out") or not (words or rule.get("iban")):
        return False
    if rule.get("iban") and re.sub(r"\s", "", rule["iban"]).upper() != op["iban"]:
        return False
    row = R.fold(" ".join((op["name"], op["basis"], op["kind"])))
    return not words or any(R.fold(w) in row for w in words)


def _letters(text):
    """A text for finding it in another: its letters only, without the digits that change every month."""
    return re.sub(r"[\W\d_]", "", R.fold(text))


def _operation_code(name):
    """The code of an operation the journal names; the list differs a little from client to
    client („Плащане от клиент“ / „… клиенти“)."""
    key = R.fold(name)
    hits = [c for c, n in O.CODES.items() if len(key) > 9 and (R.fold(n).startswith(key) or key.startswith(R.fold(n)))]
    return O.code_named(name) or (hits[0] if len(hits) == 1 else "")


# ----------------------------------------------------------------------------- items and amounts
def _due(op, it):
    """What an operation may take from an item: money in closes what a client owes or a supplier
    gives back, money out what we owe a supplier or give back to a client. In the operation's currency: an
    item in euro paid from an account in a currency is converted at the operation's rate."""
    left = (it.left * op["rate"]).quantize(CENT) if op.get("rate") and it.qty is None else it.left
    return left if it.account.startswith("41") == op["incoming"] else -left


def _take(op, line, back=False):
    it = line.get("of")
    if it is not None:
        amount = line["amount"] if it.account.startswith("41") == op["incoming"] else -line["amount"]
        if op.get("rate") and it.qty is None:                      # an item in euro, from an account in a currency
            if back:
                amount = line.pop("taken", amount)
            else:                                                  # within the rate's few per cent: the whole of it
                whole = (it.left * op["rate"]).quantize(CENT)
                amount = it.left if amount == whole or whole and amount * whole > 0 and abs(amount - whole) <= abs(whole) * RATE_SLIP \
                    else (amount / op["rate"]).quantize(CENT)
                line["taken"] = amount
        it.left += amount if back else -amount
        it.by = None if back else op["n"]


def _line(op, it, amount=None):
    return {"account": it.account, "sub": it.sub, "item": it.code, "of": it,
            "amount": _due(op, it) if amount is None else amount}


def _total(op, items):
    return sum((_due(op, it) for it in items), ZERO)


def combination(op, items, limit=30, strict=False):
    """Some of the items (oldest first) that make the operation's amount: (items, sure). Sure when they are the
    oldest ones in a row, or the only way (`strict`: only that); with several ways a run of consecutive invoices
    is preferred."""
    items = [it for it in items if _due(op, it) > 0][:limit]
    runs = [items[i:j] for i in range(len(items)) for j in range(i + 1, len(items) + 1) if _total(op, items[i:j]) == op["amount"]]
    if runs and runs[0][0] is items[0] and not strict:
        return runs[0], True
    target, ways = int(op["amount"] * 100), {0: [()]}
    for i, it in enumerate(items):
        cents = int(_due(op, it) * 100)
        for total, found in list(ways.items()):
            if total + cents <= target:
                kept = ways.setdefault(total + cents, [])
                kept += [f + (i,) for f in found][:2 - len(kept)]
        if len(ways) > 200000:
            return runs[0] if runs else [], False
    found = ways.get(target, [])
    if len(found) == 1:
        return [items[i] for i in found[0]], True
    return (runs[0] if runs else [items[i] for i in found[0]] if found else []), False


def _spread(op, items, amount):
    """(lines, what is left of the amount): the oldest items first; credit notes among them come off whole."""
    notes = [it for it in items if _due(op, it) < 0]
    lines = [_line(op, it) for it in notes]
    amount -= _total(op, notes)
    for it in items:
        part = min(_due(op, it), amount)
        if part > 0:
            lines.append(_line(op, it, part))
            amount -= part
    return lines, amount


# ----------------------------------------------------------------------------- matching
class _Match:
    """One pass over the statement; an item a payment has closed is not offered to the next one."""

    def __init__(self, ops, books, settings):
        self.ops, self.books, self.set, self.out = ops, books, settings, {}
        others = books.other_banks()
        self.other = others[0] if len(others) == 1 else ""         # the one account an own transfer can be with
        self.held = set()                                          # items that the basis of a waiting payment names
        named = lambda r: r.get("sub") and not r.get("item") and R.code(r["account"]) in books.ends
        books.rules = [r for r in settings.get("rules") or [] if named(r)]
        self.rules = [r for r in settings.get("rules") or [] if not named(r)]

    def run(self):
        wait = [op for op in self.ops if not (self.rule(op) or self.tax_or_charge(op) or self.settle(op))]
        wait = [op for op in wait if not self.settle(op)]          # an earlier payment took the first part of an invoice
        self.held = {id(it) for op in wait for it in self.cited(op)[0]}
        for op in wait:
            if self.cited(op)[0]:
                self.own_instead(op)
            elif not self.kind(op):
                self.by_partner(op)
        self.held = set()
        for last in (False, True):                                 # an amount alone takes an invoice after everything else
            for op in wait:
                if op["n"] not in self.out:
                    self.guess(op, last)
        return [self.out[op["n"]] for op in self.ops]

    @staticmethod
    def told(gone):
        """What is known of the numbers that are not open, in words: ["1260, 1261 не са в справката", …]."""
        groups = {where: [n for n, _t, w in gone if w == where] for where in _TOLD}
        return [f"{S.number_list(some)} {_TOLD[where][len(some) > 1]}" for where, some in groups.items() if some] + \
            [text for _n, text, where in gone if where not in _TOLD][:6]

    def post(self, op, status, why, lines, question="", operation=None, gone=(), missing=(), skip=False, asks=False):
        lines = [l for l in lines if l["amount"]]
        later = [l["of"] for l in lines if l.get("of") and l["amount"] > 0 and l["of"].date and (l["of"].date - op["date"]).days > EARLY]
        if later:
            why += f"; {_listed(later)} {'е от' if len(later) == 1 else 'са след плащането, първата от'} {later[0].date:%d.%m.%Y}" + \
                   (", след плащането" if len(later) == 1 else "")
        for l in lines:
            _take(op, l)
        account = next((l["account"] for l in lines if l["account"]), "")
        partner = next((l["of"].name for l in lines if l.get("of")), "") or \
            next((self.books.name_of(a, next(iter(subs))) for a, subs, _s, _b in self.candidates(op) if len(subs) == 1), "")
        self.out[op["n"]] = {
            "n": op["n"], "skip": skip, "asks": asks, "status": status, "why": "; ".join(x for x in [why, *self.told(gone)] if x),
            "question": question, "lines": lines, "partner": partner or op["name"],
            "missing": [n for n, _t, where in gone if where in LATE] + list(missing),
            "absent": [n for n, _t, where in gone if where in _TOLD],
            "operation": str(operation or self.unclear_operation(lines) or self.books.operation(op["incoming"], account))}
        return True

    def unclear_operation(self, lines):
        """„За уточняване“, when the client's settings give its code and all of the money is unclear."""
        u = self.set.get("unclear") or {}
        return u.get("operation") if lines and all(l["account"] == R.code(u.get("account")) for l in lines) else None

    def main_account(self, op):
        """4111 for money in, 4011 for money out — or as the client's reports have them."""
        start = "41" if op["incoming"] else "40"
        return next((a for a in self.books.ends if a.startswith(start)), start + "11")

    def to_unclear(self, what=""):
        """The yes / no question for a sum nobody can explain: „да“ takes it to the unclear account."""
        return f"По {R.code((self.set.get('unclear') or {}).get('account')) or 'сметката за неясни суми'} ли да отиде{what}?"

    def unclear(self, amount):
        u = self.set.get("unclear") or {}
        return {"account": R.code(u.get("account")), "sub": R.code(u.get("sub")), "item": R.code(u.get("item")),
                "amount": amount}

    # -- the client's rules, taxes, bank charges
    def rule(self, op):
        """The client's own rules (profile, bank.rules): words of the row or an IBAN → an account. A rule for a
        partner with open items only says whose the payment is (Books.partners): the item is looked for."""
        r = next((r for r in self.rules if _rule_fits(r, op)), None)
        return bool(r) and self.post(op, SURE, r.get("note") or "по правило на клиента", [
            {"account": R.code(r["account"]), "sub": R.code(r.get("sub")), "item": R.code(r.get("item")), "amount": op["amount"]}],
            operation=r.get("operation"))

    def known(self, op, account, why, words="", shared=False):
        """A payment whose words say the account: sure when the client has booked it so before. `shared`: salaries and
        contributions, which one payment may cover for employees and for civil contracts."""
        account = self.books.account_like(op["incoming"], account)
        u = self.books.usage.get(("in" if op["incoming"] else "out", account))
        sub = (self.books.sub_named(account, words) if words else "") or next(iter(self.books.partners(op, account)), "")
        status, question = (SURE, "") if u else (LIKELY, "")
        why += " — както досега" if u else ""
        if not sub and (self.books.subs.get(account) or u and u["subs"]):
            subs = list((self.books.subs.get(account) or {}).items())
            listed = "; ".join(f"{code} {name}" for code, name in subs[-8:])
            status, question = ASK, f"по коя подсметка на {account} ({why})?" + (f" Има: {'… ' if len(subs) > 8 else ''}{listed}" if subs else "")
        divided = u["sets"].most_common(1)[0][0] if shared and u and u["sets"] else ()
        if len(divided) > 1:
            others = ", ".join(a for a in divided if a != account)
            status = UNSURE
            question = f"цялата сума по {account} ли е? Досега сте я делили с {others} — ако и сега, каква част е за {others}?"
        return self.post(op, status, why, [{"account": account, "sub": sub, "item": "", "amount": op["amount"]}], question)

    def tax_or_charge(self, op):
        name, text = op["name"].upper(), " ".join((op["basis"], op["kind"])).upper()
        if not name or re.search(r"BANK|БАНК|\bДСК\b|\bОББ\b|\bПИБ\b", name):
            if re.search(r"ЛИХВ|INTEREST", text):
                return self.known(op, *(("721", "лихва от банката") if op["incoming"] else ("621", "лихва към банката")))
            if not op["incoming"] and re.search(r"ТАКС|КОМИСИ|\bFEE|CHARGE|COMMISSION", text):
                return self.known(op, "629", "такса на банката")
        revenue = re.search(r"\bНАП\b|\bNRA\b|АГЕНЦИЯ ЗА ПРИХОД", name)
        if op["incoming"] or not (revenue or op["iban"][4:8] == "BNBG"):
            return False
        for words, account, sub, why in (
                (r"ДЗПО|ДОПЪЛНИТЕЛНО ЗАДЪЛЖИТЕЛНО ПЕНС|ADD\. PENSION|\bУПФ\b", "4611", r"ДЗПО|УПФ|допълнителн", "ДЗПО"),
                (r"\bДОО\b|ДЪРЖАВНО ОБЩЕСТВЕНО|PENSION", "4611", r"ДОО|обществ", "ДОО"),
                (r"НЗОК|ЗДРАВН|HEALTH|\bЗО\b", "4631", r"\bЗО\b|НЗОК|здрав", "здравни осигуровки"),
                (r"ДДФЛ|PERSONAL TAX|ДОХОДИ НА ФИЗИЧЕСК|\bДОД\b", "454", "", "ДДФЛ"),
                (r"\bДДС\b|\bVAT\b|ДОБАВЕНАТА СТОЙНОСТ", "4539", "", "ДДС"),
                (r"ЗКПО|КОРПОРАТИВ", "4522", "", "корпоративен данък")):
            if re.search(words, text):
                return self.known(op, account, why, words=sub, shared=account.startswith("46"))
        line = self.unclear(op["amount"])
        return bool(revenue) and self.post(op, UNSURE if line["account"] else ASK, "плащане към НАП без ясен вид", [line],
                                           f"не личи за какъв данък или вноска е „{op['basis']}“. {self.to_unclear()} Ако се знае, "
                                           "кажете кой е.", "453")

    # -- the invoices the basis names
    def cited(self, op):
        """(the open items the basis names, its invoice numbers that are not open)."""
        text = op["basis"] or op["kind"]
        tokens, docs = numbers_in(text, self.books.by_number), documents_in(text)
        items, inner = self.items_named(op, text, tokens), [n for n in docs if n.isdigit() and n not in tokens]
        if inner and _total(op, items) != op["amount"]:            # a range, if the sum does not say that only its ends are meant
            wider = self.items_named(op, text, tokens + inner)
            if _total(op, items) < _total(op, wider) <= op["amount"]:
                items = wider
            inner = []
        return items, self.gone(op, tokens, [n for n in docs if n not in inner], items)

    def items_named(self, op, text, tokens):
        """The open items with one of these numbers: of one partner, unless those of several make the amount."""
        books, written = self.books, dates_in(text)
        squeezed, hits = re.sub(r"[\W_]", "", R.fold(text)), {}
        for it in books.items:
            due = _due(op, it)
            if not due or due < 0 and it.account.startswith("41") != op["incoming"]:
                continue
            score = max((_named(n, tokens, squeezed, books.by_number) for n in it.numbers), default=0)
            if score:
                proof = (it.sub in books.partners(op, it.account)) + (it.date in written) + (due == op["amount"])
                if score + proof >= 3:
                    hits.setdefault((it.account, it.sub), []).append((it, score + proof))
        items = [it for group in hits.values() for it, _s in group]
        if len(hits) > 1 and _total(op, items) != op["amount"]:
            best = max(hits, key=lambda k: (sum(s for _it, s in hits[k]), k[1] in books.partners(op, k[0])))
            items = [it for it, _s in hits[best]]
        return sorted(items, key=_age)

    def gone(self, op, tokens, docs, items):
        """The invoice numbers of the basis that are not among the items: [(number, text, what is known of it)]. A client
        pays the firm's own invoices, so there a number unlike them is the payer's own reference, not a document."""
        books, out, account = self.books, [], self.main_account(op)
        letters = [re.sub(r"[\W_]", "", R.fold(it.number)) for it in items]
        for t in dict.fromkeys([*docs, *tokens]):
            known = books.by_number.get(t) or []
            if any(it in items for it in known) or any(n.endswith(t) for it in items for n in it.numbers) or \
                    not t.isdigit() and re.sub(r"[\W_]", "", R.fold(t)) in letters:
                continue
            by = next((it for it in known if it.by and not it.left), None)
            settled = "" if by else books.settled(account, t)
            if by or settled:
                out.append((t, settled or f"{t} ({by.name}) се закрива от операция {by.by}", PAID if settled else GIVEN))
            elif not known:
                like, newer = books.like_ours(t) if op["incoming"] else (False, True)
                if t in docs and (like or not op["incoming"] or len(t) == 10 or not books.ours) or like and len(t) > 4:
                    out.append((t, "", UNREAD if account not in books.ends else NEW if newer else
                                NEVER if books.skipped(t) else OLD))
        return out

    def payer(self, op, items):
        """When somebody else pays the invoices: (the text, whether the payer is another known partner)."""
        own = self.books.partners(op, items[0].account)
        if all(it.sub in own for it in items):
            return "", False
        names = ", ".join(dict.fromkeys(it.name for it in items if it.sub not in own))
        return f"; плаща {op['name']}, фактурата е на {names}", bool(own)

    def settle(self, op, final=False):
        """Book the invoices the basis names. Without `final` only what fits exactly: the rest waits until
        every payment has taken the invoices it names."""
        items, gone = self.cited(op)
        if not items:
            return False
        amount, total = op["amount"], _total(op, items)
        who, stranger = self.payer(op, items)
        why = f"{_listed(items)} в основанието"
        if total == amount:
            return self.post(op, LIKELY if stranger or gone else SURE, f"{why}, сумата съвпада{who}",
                             [_line(op, it) for it in items], gone=gone)
        if op.get("rate") and all(it.qty is None for it in items) and abs(total - amount) <= amount * RATE_SLIP:
            return self.post(op, LIKELY if stranger or gone else SURE,     # in euro, paid in the currency: the rate's few per cent
                             f"{why}, във валута сумата е {E.money(total)} — разликата е от курса", [_line(op, it) for it in items],
                             gone=gone)
        if len(items) == 1 and amount < total and re.search(r"частичн|част от", op["basis"], re.I):
            return self.post(op, SURE, f"частично плащане по {_listed(items)}{who}", [_line(op, items[0], amount)], gone=gone)
        if not final:
            return False
        others = [it for it in self.siblings(items[0]) if it not in items]
        if total < amount:
            return self.rest(op, amount - total, others, [_line(op, it) for it in items], why + who, gone)
        notes = [it for it in others if _due(op, it) < 0]
        for group in [notes] + [[n] for n in notes]:
            if group and total + _total(op, group) == amount:
                return self.post(op, LIKELY, f"{why}, приспаднато е кредитно известие {_listed(group)}{who}",
                                 [_line(op, it) for it in items + group], gone=gone)
        lines, _left = _spread(op, items, amount)
        return self.post(op, LIKELY, f"{why}, платени са с {E.money(total - amount)} по-малко — остават по "
                         f"{_listed(items[-1:])}{who}", lines, gone=gone)

    def own_instead(self, op):
        """The number is of another partner's invoice, but the amount is exactly one of the payer's own."""
        items, gone = self.cited(op)
        own = self.books.partners(op, items[0].account)
        if not own or any(it.sub in own for it in items):
            return False
        same = [it for it in self.open_items(op, items[0].account, own) if _due(op, it) == op["amount"]]
        if len(same) != 1:
            return False
        return self.post(op, LIKELY, f"{same[0].name}: точно колкото {same[0].label()}; {_listed(items)} в основанието "
                         f"е на {items[0].name}", [_line(op, same[0])], gone=gone)

    # -- payments known by their words
    def kind(self, op):
        text = " ".join((op["basis"], op["kind"])).upper()
        own = {re.sub(r"\s", "", k).upper(): R.code(v) for k, v in (self.set.get("own_ibans") or {}).items()}
        if op.get("deal_rate") or _EXCHANGE.search(text):
            return self.exchange(op, own)
        if op["iban"] and op["iban"] in own:
            return self.transfer(op, own[op["iban"]])
        if op["incoming"]:
            if re.search(r"(АТМ|\bATM\b|КАСА|В БРОЙ).*(ВНОС|ВНАС|DEPOSIT)|(ВНОС|ВНАС|DEPOSIT).*(АТМ|\bATM\b|КАСА|В БРОЙ)", text):
                return self.known(op, "5011", "внесени пари")
            if re.search(r"\bПОС\b|\bPOS\b|ТЕРМИНАЛ", text):
                return self.known(op, self.main_account(op), "плащания с карта на ПОС", words=r"\bПОС\b|\bPOS\b")
        else:
            for words, account, why in ((r"ДИВИДЕНТ", "425", "дивидент"),
                                        (r"\bГД\b|ГРАЖДАНСКИ ДОГОВОР|ХОНОРАР", "4213", "възнаграждение по граждански договор"),
                                        (r"ЗАПЛАТ|ВЪЗНАГРАЖДЕНИ|МАСОВО ПЛАЩАНЕ|\bРЗ\b|SALAR", "4211", "заплати"),
                                        (r"ТЕГЛЕНЕ|WITHDRAWAL", "5011", "изтеглени пари")):
                if re.search(words, text):
                    return self.known(op, account, why, shared=account == "4211")
        if re.search(r"КОМАНДИРОВ|СЛУЖЕБЕН АВАНС|ПОДОТЧЕТ", text):
            return self.known(op, "422", "служебен аванс")
        if not op["incoming"] and re.search(r"СТОЙНОСТ НА ВАУЧЕР|ВАУЧЕРИ ЗА ХРАНА", text) and self.books.has("5091"):
            return self.known(op, "5091", "ваучери за храна")
        mine = max((same_name(name_words(op["name"]), name_words(n)) for n in self.set.get("own_names") or []), default=0)
        partner = max((score for _a, _subs, score, basis in self.candidates(op) if not basis), default=0)
        if mine >= max(1, partner) and not documents_in(op["basis"]):       # a firm of the same group pays invoices
            return self.transfer(op, self.other, known=False)
        return False

    def exchange(self, op, own):
        """Currency bought or sold between the firm's own accounts: booked with the statement of the account in
        the currency only — it has the quantity and the deal's rate (bank_fx.py) — skipped with the one in euro.
        The other account: the client's setting (bank.exchange), else its only other bank account."""
        given = self.set.get("exchange") or {}
        others = sorted(set(own.values()) - {""}) or self.books.other_banks()
        account = R.code(given.get("account") if isinstance(given, dict) else given) or (others[0] if len(others) == 1 else "")
        sub = R.code(given.get("sub")) if isinstance(given, dict) else ""
        here = bool(op.get("rate"))                                # this statement is of the account in a currency
        line = [{"account": account, "sub": sub, "item": "", "amount": op["amount"], "exchange": True}]
        rate = f", курс по сделката {op['deal_rate'].normalize():f}" if op.get("deal_rate") else ""
        why = (f"{'продажба' if not op['incoming'] else 'покупка'} на валута{rate} — " +
               (f"срещу {account or 'другата сметка'}, записва се тук" if here else
                "записва се с извлечението на валутната сметка, тук се пропуска"))
        operation = (given.get("operation") if isinstance(given, dict) else "") or "802"
        if here and not account:
            return self.post(op, ASK, why, line, "по коя сметка 503… е еврото от сделката?", operation)
        if here and not op.get("deal_rate"):
            return self.post(op, ASK, why, line, f"курсът на сделката не личи от извлечението — колко евро влязоха в {account} "
                             "(или излязоха от нея)?", operation)
        return self.post(op, SURE, why, line, operation=operation, skip=not here)

    def transfer(self, op, account, known=True):
        """Between the firm's own accounts: the bank shows it in both statements, the books have it once. Already
        booked (the journal, an earlier file of the other account) — skipped. Money out is booked here; money in
        where the client's setting says (bank.transfers): "paying" — with the statement of the account it left, so it
        is skipped here — or "here". Not `known`: the other side has the firm's name, and which account its IBAN is
        has not been said. What a setting answers is asked with the settings (bank.py), once for all transfers."""
        ends = (account, self.books.bank) if op["incoming"] else (self.books.bank, account)
        line = [{"account": account, "sub": "", "item": "", "amount": op["amount"]}]
        done = next((t for t in self.books.transfers if (tuple(t["ends"]), t["amount"]) == (ends, op["amount"]) and (
            (t["date"].year, t["date"].month) == (op["date"].year, op["date"].month) or abs((t["date"] - op["date"]).days) < 4)), None)
        if done:
            self.books.transfers.remove(done)
            return self.post(op, SURE, f"прехвърляне {ends[0]} → {ends[1]}: вече е записано ({done['where']}), не се записва втори път",
                             line, skip=True)
        rule, whose = self.set.get("transfers"), f"на {account}" if account else "на другата сметка"
        skip = op["incoming"] and rule != "here"
        why = f"прехвърляне от собствената сметка{' ' + account if account else ''}: " + (
            f"записва се с извлечението {whose}" if skip else "записва се тук") if op["incoming"] else "прехвърляне между собствени сметки"
        if known:
            return self.post(op, SURE if rule or not op["incoming"] else UNSURE, why, line, skip=skip, asks=not rule and op["incoming"])
        if op["iban"]:
            return self.post(op, UNSURE if account else ASK, why, line, skip=skip and bool(account), asks=True)
        return self.post(op, UNSURE if account else ASK, why, line, skip=skip and bool(account),
                         question=f"другата сметка на {op['name']} — {account} ли е? „Да“ — " +
                         ("тук се пропуска, за да не влезе два пъти." if skip else f"по {account}.") if account else
                         f"коя сметка 503… е другата сметка на {op['name']}?")

    # -- the partner, when no invoice is named
    def siblings(self, item):
        return sorted((it for it in self.books.items if (it.account, it.sub) == (item.account, item.sub)), key=_age)

    def open_items(self, op, account, subs):
        """The partner's open items, oldest first, without the ones another payment names."""
        main = account.startswith("41") == op["incoming"]
        return sorted((it for it in self.books.items if it.account == account and it.sub in subs and
                       id(it) not in self.held and (_due(op, it) if main else _due(op, it) > 0)), key=_age)

    def candidates(self, op):
        """Whose the payment may be: [(account, sub-accounts, how surely, known from the basis)]."""
        main, out = self.main_account(op), []
        for account in dict.fromkeys([main] + [it.account for it in self.books.items]):
            own = self.books.partners(op, account)
            if own:
                out.append((account, set(own), max(own.values()), False))
        named = self.books.named_in(op["basis"], main) - {s for a, subs, _v, _b in out if a == main for s in subs}
        return out + ([(main, named, 0.9, True)] if named else [])

    def fit(self, op, items, one, dated=False):
        """The items of a partner that make the amount: (status, why, items), or None. `dated`: only with their date
        or month — the basis names a document that is not found, so an equal sum alone proves nothing."""
        amount, text = op["amount"], op["basis"] or op["kind"]
        if op.get("card"):                                         # a card is charged around the invoice's date
            items = sorted(items, key=lambda it: abs((op["date"] - (it.date or _dt.date.min)).days))
        groups = [("датата", [it for it in items if it.date in dates_in(text)])]
        groups += [("месецът" if a > _dt.date.min else "срокът", [it for it in items if it.date and a <= it.date <= b])
                   for a, b in periods_in(text, op["date"])]
        for word, some in groups:
            if some and _total(op, some) == amount:
                return SURE, f"{word} и сумата съвпадат", some
        for word, some in groups:
            same = [it for it in some if _due(op, it) == amount]
            if same:
                return (SURE if len(same) == 1 and word != "срокът" else LIKELY), f"{word} и сумата съвпадат", same[:1]
        if dated:
            return None
        same = [it for it in items if _due(op, it) == amount]
        if same:
            return LIKELY, ("една отворена фактура е точно за тази сума" if len(same) == 1 else
                            f"{len(same)} отворени фактури са за тази сума — взета е "
                            + ("най-близката по дата" if op.get("card") else "най-старата")), same[:1]
        if _FOREIGN.search(f"{text} {op['kind']}") or op.get("rate"):
            pool = [it for it in items if it.qty is None] if op.get("rate") else items   # in pounds the pounds are exact
            near = [it for it in pool if _due(op, it) > 0 and abs(_due(op, it) - amount) <= amount * RATE_SLIP]
            if near:
                best = min(near, key=lambda it: abs(_due(op, it) - amount))
                return LIKELY, f"плащане във валута, {best.label()} е за {E.money(_due(op, best))} — разликата е валутна", [best]
        some, only = combination(op, items) if one else ([], False)
        if some:
            return ((LIKELY, "тези фактури заедно дават точно сумата", some) if only else
                    (UNSURE, "повече от една комбинация от фактури дава сумата", some))
        near = [it for it in [i for _w, some in groups for i in some] or items
                if 0 < abs(_due(op, it) - amount) <= min(SMALL, amount / 50)]
        if near:
            diff = _due(op, near[0]) - amount
            return LIKELY, f"платени са с {E.money(abs(diff))} {'по-малко' if diff > 0 else 'повече'} от {near[0].label()}", near[:1]
        return None

    def by_partner(self, op):
        fits, gone = [], self.cited(op)[1]
        absent = any(where in MISSING for _n, _t, where in gone)
        for account, subs, score, basis in self.candidates(op):
            items = self.open_items(op, account, subs)
            fit = self.fit(op, items, len(subs) == 1, dated=absent) if items else None
            if fit:
                status, why, some = fit
                if status == SURE and (basis or score < 1 or len(subs) > 1):
                    status = LIKELY
                fits.append((status, f"{some[0].name}: {'името е в основанието, ' if basis else ''}{why}", some, basis))
        if not fits:
            return False
        status, why, some, _basis = next((f for f in fits if f[0] == SURE), None) or next((f for f in fits if f[3]), fits[0])
        diff = op["amount"] - _total(op, some)
        if not diff:
            lines = [_line(op, it) for it in some]
        elif "валутна" in why:                                     # the item closes whole; a loss goes to 624, a gain to 724
            account = "624" if (diff > 0) != op["incoming"] else "724"
            lines = [_line(op, some[0])] + ([] if op.get("rate") else       # in a currency: bank_fx.py's
                                            [{"account": self.books.account_like(op["incoming"], account), "sub": "", "item": "", "amount": diff}])
        else:
            lines = [_line(op, some[0], op["amount"])]
        question = "" if status != UNSURE else f"{_listed(some)} ли закрива?{self.others(op, self.siblings(some[0]), some)}"
        return self.post(op, LIKELY if gone and status == SURE else status, why, lines, question, gone=gone)

    # -- what is left
    def free(self, op, items):
        """The open items, oldest first, without the pairs of an invoice and a credit note for its whole amount."""
        due = [it for it in items if _due(op, it) > 0 and id(it) not in self.held]
        for note in (it for it in items if _due(op, it) < 0):
            pair = [it for it in due if _due(op, it) == -_due(op, note)]
            if pair:
                due.remove(min(pair, key=lambda it: abs(((it.date or _dt.date.min) - (note.date or _dt.date.min)).days)))
        return sorted(due, key=_age)

    def others(self, op, items, taken=()):
        """The partner's other open items, for a question."""
        due = [it for it in items if _due(op, it) > 0 and not any(it is t for t in taken)]
        listed = "; ".join(f"{it.label()} за {E.money(_due(op, it))}" for it in due[:6]) + (" …" if len(due) > 6 else "")
        return f" {'Други отворени' if taken else 'Отворени'}: {listed}." if listed else ""

    def wait(self, op, amount, account, lines, why, gone):
        """The payment is for invoices the report of open items does not have yet: it ends before the payment."""
        end = self.books.ends.get(account)
        if not end or end >= op["date"]:
            return False
        missing = () if any(where in LATE for _n, _t, where in gone) else (f"фактурите след {end:%d.%m.%Y}",)
        self.post(op, WAIT, f"{why} — справката е към {end:%d.%m.%Y}", lines + [self.unclear(amount)], gone=gone, missing=missing)
        self.out[op["n"]]["short"] = amount                        # what the report has no item for
        return True

    def no_document(self, op, amount, others, lines, why, gone):
        """The basis names a document that is not found — nor known to be closed — and no other open invoice explains
        the money. It goes on the unclear account, to be moved once the document is there; invoices for exactly this
        amount are only mentioned. One question for all such payments."""
        same = [it for it in others if _due(op, it) == amount]
        if 0 < len(same) < 4:
            whose = (lambda it: "") if len({it.sub for it in others}) == 1 else (lambda it: f" на {it.name}")
            why += f"; точно толкова остава{'т' if len(same) > 1 else ''} по {', '.join(it.label() + whose(it) for it in same)}"
        return self.post(op, ABSENT, why, lines + [self.unclear(amount)],
                         f"документът не е намерен сред отворените партиди. {self.to_unclear(' сумата без документ')}", gone=gone)

    def rest(self, op, amount, others, lines, why, gone=()):
        """Money above the invoices named: on the partner's other open items — the ones that make it exactly, else
        the oldest first — or on the unclear account (bank.rest). A bank document cannot open a new item
        (references/bank-statements.md), so with nothing else open it stays on the last item as overpaid. When a
        number is not found, only the one way to make the sum of invoices the payer already had is proposed."""
        if lines and amount <= SMALL:
            lines[-1]["amount"] += amount
            return self.post(op, LIKELY, f"{why}; платени са с {E.money(amount)} повече — остават по партидата", lines, gone=gone)
        due = [it for it in self.free(op, others) if _due(op, it) > SMALL]
        last = max(others + [l["of"] for l in lines if l.get("of")], key=_age)
        why += f"; остават {E.money(amount)}" if lines else ""
        named, absent, late = (bool(lines), *(any(w in group for _n, _t, w in gone) for group in (MISSING, LATE)))
        if (late or _total(op, due) < amount) and self.wait(op, amount, last.account, lines, why, gone):
            return True
        had = [it for it in due if not absent or not it.date or (it.date - op["date"]).days <= EARLY]
        some, only = combination(dict(op, amount=amount), had, strict=absent)
        if absent and not only:
            return self.no_document(op, amount, due, lines, why, gone)
        if self.set.get("rest") == "unclear" and not absent:
            line = self.unclear(amount)
            question = f"по {line['account'] or 'сметката за неясни'} ли да отидат {E.money(amount)}?{self.others(op, others)}"
            return self.post(op, UNSURE if line["account"] else ASK, f"{why} — по сметката за неясни", lines + [line], question, gone=gone)
        extra, left = ([_line(op, it) for it in some], ZERO) if some else _spread(op, due, amount)
        taken = [l["of"] for l in extra]
        parts = [f"{'точно колкото' if some else 'предложени по'} {_listed(taken)}"] if extra else []
        question = [f"по {_listed(taken)} ли да отидат {E.money(amount - left)}?{self.others(op, others, taken)}"] if extra else []
        if left:
            parts.append(f"{E.money(left)} надплатени по {last.label()}")
            question.append(f"{E.money(left)} да останат ли надплатени по {last.label()} (друга отворена фактура няма)?")
            over = next((l for l in lines + extra if l.get("of") is last), None)
            if over:
                over["amount"] += left
            else:
                extra.append(_line(op, last, left))
        if absent:
            names = [n for n, _t, where in gone if where in MISSING]
            question = [f"{S.number_list(names)} не {'е намерен' if len(names) == 1 else 'са намерени'} сред отворените партиди, а точно "
                        f"{E.money(amount)} {'остава' if len(some) == 1 else 'остават общо'} по {', '.join(it.label() for it in some)} — по "
                        f"{'нея' if len(some) == 1 else 'тях'} ли е? Ако не е, отива по {self.unclear(amount)['account'] or 'сметката за неясни суми'}."]
        self.post(op, UNSURE, f"{why} — {', '.join(parts)}", lines + extra, " ".join(question), gone=gone)
        self.out[op["n"]]["rest"] = bool(named and taken and not absent)        # the client's rule (bank.rest) would answer it
        return True

    def guess(self, op, last=True):
        """What nothing above explained. `last`: every other payment has taken its invoices, so an invoice of any
        partner that is for exactly this amount may be proposed."""
        if self.settle(op, final=True):
            return True
        gone, text, main = self.cited(op)[1], op["basis"] or op["kind"], self.main_account(op)
        absent = any(where in MISSING for _n, _t, where in gone)
        if absent and not last:                                    # what is left for it is known after the others
            return False
        before = None if gone else self.books.as_before(op)
        if before:
            account, sub, why = before
            return self.post(op, LIKELY, f"{account}{'/' + sub if sub else ''} {self.books.name_of(account, sub)}: {why}",
                             [{"account": account, "sub": sub, "item": "", "amount": op["amount"]}])
        candidates = [c for c in self.candidates(op) if len(c[1]) == 1]
        for account, subs, _score, basis in candidates:
            items = sorted((it for it in self.books.items if it.account == account and it.sub in subs), key=_age)
            if not items or account != main and not any(_due(op, it) > 0 for it in items):
                continue
            why = f"{items[0].name}: {'името е в основанието, ' if basis else ''}"
            if absent:
                return self.rest(op, op["amount"], items, [], items[0].name + (" (името е в основанието)" if basis else ""), gone)
            for a, b in periods_in(text, op["date"]):
                some = [it for it in self.free(op, items) if it.date and a <= it.date <= b]
                if some and _total(op, some) < op["amount"]:
                    return self.rest(op, op["amount"] - _total(op, some), [it for it in items if it not in some],
                                     [_line(op, it) for it in some], f"{why}фактурите за месеца са за {E.money(_total(op, some))}", gone)
            return self.rest(op, op["amount"], items, [], f"{why}сумата не отговаря на отворените фактури", gone)
        line, why = self.unclear(op["amount"]), "не личи по кой контрагент и фактура е"
        if candidates:
            account, sub = candidates[0][0], next(iter(candidates[0][1]))
            why = f"{self.books.name_of(account, sub)} ({account}/{sub}) няма партиди в справката"
        if (candidates or any(where in LATE for _n, _t, where in gone)) and self.wait(op, op["amount"], main, [], why, gone):
            return True
        if absent:
            others = [it for it in self.books.items if it.account == main] if not candidates else []
            return self.no_document(op, op["amount"], others, [], why if candidates else "не личи кой е контрагентът", gone)
        if candidates and not op["incoming"] and account.startswith("40"):
            name = self.books.name_of(account, sub)
            return self.post(op, UNSURE, why, [{"account": account, "sub": sub, "item": NEW_ITEM, "amount": op["amount"]}],
                             f"аванс към {name} ли е? „Да“ — по {account}/{sub} с нова партида; ако не е, кажете фактурата или сметката.", gone=gone)
        if not last:
            return False
        same = [it for it in self.books.items if it.account == main and _due(op, it) == op["amount"]]
        listed = "; ".join(f"{it.label()} на {it.name} ({it.account}/{it.sub})" for it in same[:4])
        if len(same) == 1 and not candidates:
            return self.post(op, UNSURE, f"{why}; точно толкова остава по {listed}", [_line(op, same[0])],
                             f"по {listed} ли е? Точно толкова остава по нея. Ако не е и не се знае чие е, отива по "
                             f"{line['account'] or 'сметката за неясни суми'}.", gone=gone)
        return self.post(op, UNSURE if line["account"] else ASK, why, [line],
                         f"{why}. {self.to_unclear()} Ако се знае, кажете контрагента и фактурата."
                         + (f" Точно толкова остава{'т' if len(same) > 1 else ''} по {listed}." if 0 < len(same) < 5 else ""), gone=gone)


def _named(number, tokens, squeezed, known):
    """How surely a text names a number: 3 it is there, 2 it is short or only its end is there, 1 very short, 0 no."""
    if number.isdigit():
        if number in tokens:
            return 3 if len(number) > 4 else 2 if len(number) > 2 else 1
        return 2 if len(number) > 5 and any(len(t) > 4 and t not in known and number.endswith(t) for t in tokens) else 0
    plain = re.sub(r"[\W_]", "", R.fold(number))
    return 3 if len(plain) > 5 and plain in squeezed else 0


# ----------------------------------------------------------------------------- the accountant's answers
def match(ops, books, settings=None, answers=None):
    """The postings of the operations, with the accountant's answers applied."""
    postings = _Match(ops, books, settings or {}).run()
    apply_answers(ops, postings, answers or {}, books)
    for p in postings:
        for l in p["lines"]:
            l.pop("taken", None)
            it = l.pop("of", None)
            if it is not None and books.currency:                  # what bank_fx.py values the line by
                l["fx"] = {"key": (it.account, it.sub, it.code), "qty": it.qty, "value": it.value, "price": it.price}
            l["name"] = it.name if it else books.name_of(l["account"], l["sub"])
            l["number"], l["date"], l["left"] = (it.number, it.date, it.left) if it else ("", None, None)
    return postings


def apply_answers(ops, postings, answers, books):
    """{"accept": ["вероятно", 50, …], "operations": {"91": {"account", "sub", "item", "operation", "lines", "skip"}}}.
    A status or a number in "accept" takes those operations as proposed. An answer gives the lines, or one account
    for the whole amount; a partner's sub-account without an item takes its open items — the ones that make the
    amount, else the oldest first. "skip": true — the operation is already booked and gets no entry (false: it does)."""
    accept = answers.get("accept") or []
    accept = {str(a) for a in ([accept] if isinstance(accept, (str, int)) else accept)}
    given = {str(k): v for k, v in (answers.get("operations") or {}).items()}
    unknown = set(given) - {str(op["n"]) for op in ops}
    if unknown:
        raise E.InputError(f"отговорите: няма операция {', '.join(sorted(unknown))} (операциите са {len(ops)})")
    for op, p in zip(ops, postings):
        a = given.get(str(op["n"]))
        if not a:
            p["confirmed"] = p["status"] == SURE or \
                (str(p["n"]) in accept or p["status"] != ASK and p["status"] in accept) and all(l["account"] for l in p["lines"])
            continue
        where = f"отговорите, операция {op['n']} от {E.fmt_date(op['date'])} за {E.money(op['amount'])}"
        if a.get("lines") or a.get("account"):
            for l in p["lines"]:
                _take(op, l, back=True)
            p["lines"] = []
            for l in a.get("lines") or [dict(a, amount=op["amount"])]:
                for line in _answered(op, l, books, where):
                    _take(op, line)
                    p["lines"].append(line)
            total = sum((l["amount"] for l in p["lines"]), ZERO)
            if total != op["amount"]:
                raise E.InputError(f"{where}: редовете са за {E.money(total)}")
            p["operation"] = books.operation(op["incoming"], p["lines"][0]["account"])
            p["missing"] = []
        p["skip"] = bool(a.get("skip", p["skip"] and not (a.get("lines") or a.get("account"))))
        if p["skip"]:
            for l in p["lines"]:
                _take(op, l, back=True)
            p["missing"], p["lines"] = [], [dict(l, of=None) for l in p["lines"]]
        p["operation"] = str(a.get("operation") or p["operation"])
        p["why"] = a.get("why") or ("вече е записано — не се записва втори път" if p["skip"] else "по отговор на счетоводителя")
        p["question"], p["confirmed"] = "", True


def _answered(op, a, books, where):
    account, sub, item = (R.code(a.get(k)) for k in ("account", "sub", "item"))
    amount = E.to_decimal(a.get("amount"), f"{where}, сума")
    if not account or amount is None:
        raise E.InputError(f"{where}: всеки ред иска сметка (account) и сума (amount)")
    items = [it for it in books.items if (it.account, it.sub) == (account, sub)]
    it = next((i for i in items if i.code == item or R.bare(i.number) == R.bare(item)), None) if item else None
    eur = E.to_decimal(a.get("eur"), f"{where}, сума в евро") if a.get("eur") not in (None, "") else None
    if it is not None or item or not items:
        return [{"account": account, "sub": sub, "item": it.code if it else item, "amount": amount, "of": it,
                 **({"eur": eur} if eur is not None else {})}]
    items = sorted((i for i in items if _due(op, i) > 0), key=_age)
    some, _only = combination(dict(op, amount=amount), items)
    lines, left = ([_line(op, i) for i in some], ZERO) if some else _spread(op, items, amount)
    if left:
        raise E.InputError(f"{where}: отворените партиди на {account}/{sub} са за {E.money(amount - left)} — "
                           "посочете партидата (item) или сметка за остатъка")
    return lines
