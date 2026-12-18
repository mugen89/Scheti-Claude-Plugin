#!/usr/bin/env python3
"""bank — a bank statement and the client's open items → the bank document for Счетоводство Плюс.

    python bank.py read izvlechenie.xls
        what is in the statement: the columns found, the totals, the balance — and the text
        asking for the program's reports, above all the one with the open items (партиди)
    python bank.py match izvlechenie.xls --client 123456786 --reports <справки или папка с тях>
        which item (партида) every payment closes: сигурно, вероятно, несигурно, няма документ,
        чака справка, трябва информация — with the questions and the text asking for a newer report.
        Writes the list as <statement>_partidi.xlsx; --questions writes the questions as an
        Excel to fill in (questions.py)
    python bank.py build … --answers otgovori.json [--out banka.txt]
        the import file, once every operation is „сигурно“ or answered
    python bank.py compare banka.txt "Счетоводна статия.XLS"
        the file against a document exported from the program (booked by hand, or imported)

One bank account at a time; a month in several files goes in together. A month is
one document: вид 200, number ГГГГММДД (digits only), one статия per row of the
statement in the bank's order, with the row itself as its comment
(bank_statement.comment, references/bank-statements.md).

An account in a currency (GBP, USD — read from the statement, or --currency) is kept
with quantities: вид 210, № ГГГГММ01 and the month's next, the currency as the quantity
and the euro as the value — БНБ's rate of the day for what comes in, the average price
for what goes out, 624 / 724 for the rest (bank_fx.py, references/bank-statements.md
§10). It needs the account's balance at the start (--opening ВАЛУТА:ЕВРО, or the report
„Аналитични обороти на сметка“) and the rates: from kik-info.com, or --rates <таблица>.

--reports takes the program's own exports, recognised by reports.py, or a folder
with them: „Състояние на всички партиди“ (незакрити) for 4111 and 4011,
„Асоциирани ИН по ЗДДС към подсметки“, the сметкоплан, the хронология — and the
sheet „IBAN“ of an earlier workbook, corrected by the accountant.

Settings: the client's profile, section "bank" (references/bank-statements.md) —
the 503… account and the folder for each own IBAN, the account for sums without a
document and unclear ones (489), where transfers between the own accounts are booked,
the client's rules. --account,
--folder, --unclear, --rest and "settings" in the answers give them for one run;
--remember writes them into the profile.

--answers: {"accept": ["вероятно", 50], "operations": {"91": {"account": "4522", "sub": "8"},
"81": {"lines": [{"account": "4211", "amount": 1500}, …]}, "85": {"skip": true}}} — by the
operation's number in the list; „skip“ is an operation already booked elsewhere. A „да“ to
a question is its number in "accept": the question is always about the proposal. The
question sheet of --questions, filled in, goes here too: its „да“ accepts the proposal,
any other answer is shown, to be written in the JSON (which wins).

The IBANs of what was booked are kept in scheti-clients/<ЕИК>/ibans.json for next month,
and the сметкоплан given with the reports as the client's chart.

Exit code: 0 done · 1 something is unanswered or would stop the import (no file) ·
2 the input cannot be used.
"""
from __future__ import annotations

import argparse
import calendar
import datetime as _dt
import itertools
import json
import os
import re
import sys
from collections import Counter
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bank_fx as FX  # noqa: E402
import bank_match as M  # noqa: E402
import bank_statement as S  # noqa: E402
import clients  # noqa: E402
import operations as O  # noqa: E402
import reports as R  # noqa: E402
import scheti_engine as E  # noqa: E402

ZERO = Decimal(0)
IBANS = "ibans.json"
DOC_TYPE = E.BANK_DOC_TYPE
EDGE = 5                                 # days over the edge of a month that stay with the statement
MONTHS = ("януари", "февруари", "март", "април", "май", "юни", "юли", "август", "септември", "октомври", "ноември",
          "декември")
HEADS = {M.LIKELY: "Вероятни", M.UNSURE: "Несигурни", M.ABSENT: "Документът не е намерен", M.ASK: "Трябва ми информация"}
CONFIRMED, ELSEWHERE = "потвърдено от счетоводителя", "записва се другаде — пропуска се"
TABLES = (".xls", ".xlsx", ".csv")


def _pair(value, what, one=False):
    """„12500.00:14980.25“ — the quantity in the currency and the euro — or {"qty", "eur"}: (quantity, euro). `one`:
    a single amount (in the currency)."""
    if value in (None, ""):
        return None
    if one:
        return E.to_decimal(value.get("qty") if isinstance(value, dict) else value, what)
    parts = [value.get("qty"), value.get("eur")] if isinstance(value, dict) else re.split(r"\s*[:/;]\s*", str(value).strip())
    if len(parts) != 2:
        raise E.InputError(f"{what} „{value}“: пишете ВАЛУТА:ЕВРО — например 12500.00:14980.25")
    return tuple(E.to_decimal(v, what) for v in parts)


def _read_json(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            return json.load(f)
    except OSError as e:
        raise E.InputError(f"{path}: {e.strerror or e}")
    except json.JSONDecodeError as e:
        raise E.InputError(f"{path}: невалиден JSON ({e.msg}, ред {e.lineno})")


def _squeeze(iban):
    return re.sub(r"\s", "", str(iban or "")).upper()


def _merged(saved, given):
    """The profile's bank settings with the ones given now; accounts and rules are added to the saved ones."""
    accounts = {_squeeze(iban) if S.valid_iban(iban) else iban: dict(a)
                for part in (saved, given) for iban, a in (part.get("accounts") or {}).items()}
    rules = list(saved.get("rules") or [])
    return {**saved, **given, "accounts": accounts, "rules": rules + [r for r in given.get("rules") or [] if r not in rules]}


def folder_code(value):
    """The folder as the program reads it: „3.00“ → 3, „3.01“ stays. A single digit after the point is not clear."""
    s = str("" if value is None else value).strip().replace(",", ".")
    m = re.fullmatch(r"(\d+)(?:\.(\d+))?", s)
    if not m:
        raise E.InputError(f"папка „{s}“: очаква се номерът ѝ от Счетоводство Плюс (3.00, 3.01)")
    if not (m.group(2) or "0").strip("0"):
        return m.group(1)
    if len(m.group(2)) != 2:
        raise E.InputError(f"папка „{s}“: пишете я с две цифри след точката, както е в програмата ({m.group(1)}.0{m.group(2)})")
    return s


def load_reports(given, statement):
    """(reports, notes). A folder gives every report in it; of two reports of open items for one account
    the newer is used."""
    paths, notes = [], []
    skip = {os.path.normcase(os.path.abspath(p)) for p in statement}
    folders = {os.path.normcase(os.path.abspath(g)) for g in given}
    for g in given:
        if os.path.isdir(g):
            paths += [(os.path.join(g, n), True) for n in sorted(os.listdir(g)) if n.lower().endswith(TABLES) and not n.startswith("~$")]
            inner = [n for n in sorted(os.listdir(g)) if os.path.isdir(os.path.join(g, n)) and
                     os.path.normcase(os.path.abspath(os.path.join(g, n))) not in folders and
                     any(x.lower().endswith(TABLES) for x in os.listdir(os.path.join(g, n)))]
            if inner:
                notes.append(f"! в „{os.path.basename(os.path.abspath(g))}“ има и {'подпапка' if len(inner) == 1 else 'подпапки'} с таблици, "
                             f"които не са прочетени: {', '.join(inner[:6])}{' …' if len(inner) > 6 else ''} — ако справките са там, "
                             "дайте и нея в --reports")
        else:
            paths.append((g, False))
    loaded, items = [], {}
    for path, from_folder in paths:
        if os.path.normcase(os.path.abspath(path)) in skip:
            continue
        try:
            rep = R.load(path)
        except E.InputError:
            if from_folder:
                notes.append(f"{os.path.basename(path)}: не е справка — пропуснат")
                continue
            raise
        if rep["kind"] == "posted":
            continue
        if rep["kind"] == "items":
            old = items.get(rep["account"])
            if old and (old["end"] or _dt.date.min) >= (rep["end"] or _dt.date.min):
                notes.append(f"{rep['file']}: не е ползвана — {old['file']} е по-нова")
                continue
            if old:
                loaded.remove(old)
                notes.append(f"{old['file']}: не е ползвана — {rep['file']} е по-нова")
            items[rep["account"]] = rep
        first = next((r for r in loaded if r["kind"] == rep["kind"] == "journal"), None)
        if first:                                                  # a journal exported in parts
            first["entries"] += rep["entries"]
            continue
        loaded.append(rep)
    return loaded, notes


def load_answers(paths):
    """(answers, notes) from JSON files and filled-in question sheets. A „да“ without a remark accepts the
    proposal; every other answer is said, for whoever writes the JSON."""
    out, said = {"accept": [], "operations": {}, "settings": {}}, {}
    for path in paths or ():
        if path.lower().endswith(".json"):
            data = _read_json(path)
            accept = data.get("accept") or []
            out["accept"] += [accept] if isinstance(accept, (str, int)) else accept
            for key in ("operations", "settings"):
                out[key].update(data.get(key) or {})
            continue
        import questions
        for q in questions.read(path):
            if R.fold(q["answer"]) == "да" and not q["note"]:
                out["accept"].append(q["no"])
            elif q["answer"] or q["note"]:
                said[str(q["no"])] = " — ".join(x for x in (q["answer"], q["note"]) if x)
    return out, [f"! операция {n}: отговорът във въпросника е „{text}“ — впишете го в отговорите (JSON)"
                 for n, text in said.items() if n not in {str(k) for k in out["operations"]}]


class Job:
    """One statement with the client's reports and settings, and where every operation goes."""

    def __init__(self, args):
        self.eik = clients.eik_of(args.client)
        self.root = os.path.abspath(args.clients) if args.clients else clients.find_root(args.statement[0], os.getcwd())
        self.home = os.path.join(self.root, self.eik)
        self.profile = _read_json(os.path.join(self.home, clients.PROFILE)) \
            if os.path.exists(os.path.join(self.home, clients.PROFILE)) else {}
        self.answers, unread = load_answers(args.answers)
        self.set = _merged(self.profile.get("bank") or {}, self.answers["settings"])
        own = self.set["accounts"]
        self.columns = _read_json(args.columns) if args.columns else None
        given = (getattr(args, "currency", None) or "").upper() or None
        self.st = self._statement(args.statement, own, self.columns, given)
        self.iban = (self.st["accounts"] or [""])[0]
        mine = own.get(self.iban) or (next(iter(own.values())) if len(own) == 1 and not self.iban else {})
        if not given and mine.get("currency") and mine["currency"] != self.st["currency"]:
            self.st = self._statement(args.statement, own, self.columns, mine["currency"])
        self.ops = self.st["operations"]
        self.code = self.st["currency"]                            # the account's currency
        self.fx = self.code != S.EURO                              # kept in a currency: вид 210, quantities, bank_fx.py
        self.reports, self.notes = load_reports(args.reports or [], args.statement)
        self.notes += unread
        journal = next((r for r in self.reports if r["kind"] == "journal"), None)
        self.journal = journal
        self.guessed = ""                                          # why this bank account, until the accountant says it
        self.account, _, self.account_sub = (R.code(args.account or mine.get("account")) or self._account_in(journal)).partition("/")
        if self.fx and self.account and not self.account_sub:
            self.account_sub = self._sub_in(journal)
        self.doc_type = str(mine.get("doc_type") or (E.BANK_FX_DOC_TYPE if self.fx else E.BANK_DOC_TYPE))
        self.folder = args.folder if args.folder is not None else mine.get("folder")
        self.number = args.number or ""
        if args.unclear:
            account, _, sub = args.unclear.partition("/")
            self.set["unclear"] = {"account": account, "sub": sub}
        if args.rest:
            self.set["rest"] = args.rest
        company = self.profile.get("company") or {}
        before = next((e for e in reversed((journal or {"entries": []})["entries"])
                       if e["type"] in E.BANK_DOC_TYPES and self.eik in e["partner_id"] and e["partner"]), {})
        firms = [r["firm"] for r in self.reports if r.get("firm")]
        names = clients.client_names(self.root, self.eik, profile=self.profile)
        self.name = (names or [before.get("partner")] or firms + [""])[0] or (firms + [""])[0]
        self.vat = company.get("vat") or before.get("partner_id") or "BG" + self.eik
        self._same_client(firms)
        self.set["own_names"] = [self.name] if self.name else []
        self.set["own_ibans"] = {iban: a.get("account") for iban, a in own.items() if iban != self.iban and a.get("account")}
        register = os.path.join(self.home, IBANS)
        self.ibans = _read_json(register).get("ibans", {}) if os.path.exists(register) else {}
        if self.fx:                                                # the day's rate of every operation, before matching
            FX.day_rates(self.ops, self.code, table=getattr(args, "rates", None), source=getattr(args, "rate_source", None) or "kik")
        self.books = M.Books(self.reports, self.ibans, self.account,
                             clients.load_chart(self.root, self.eik) if os.path.isdir(self.home) else None, currency=self.fx)
        self.history = clients.load_history(self.root, self.eik) if os.path.isdir(self.home) else []
        self.books.transfers += [{"date": E.to_date(t[0], "дата"), "ends": tuple(t[1:3]), "amount": Decimal(t[3]),
                                  "where": e["file"]} for e in self.history if e.get("bank_account") not in (self.account, self.bank_text)
                                 for t in e.get("transfers") or []]
        self.postings = M.match(self.ops, self.books, self.set, self.answers)
        self.booked = [(op, p) for op, p in zip(self.ops, self.postings) if not p["skip"]]
        for date, ops in self.documents():
            over = [op for op in ops if (op["date"].year, op["date"].month) != (date.year, date.month)]
            if over:
                self.notes.append(f"! {_count(len(over), 'операция е', 'операции са')} с дата от {MONTHS[over[0]['date'].month - 1]} "
                                  f"({E.money(sum(op['amount'] for op in over))}, операция {_numbers([op['n'] for op in over])}) — влизат в "
                                  f"документа за {MONTHS[date.month - 1]}; ако са записани и с другото извлечение, пропуснете ги")
        self.limit = int(self.set.get("comment_limit") or S.COMMENT_LIMIT)
        self.last = self.ops[-1]["date"]
        self.notes += self._gaps(journal, answered=bool(args.answers))
        self.opening, self.ledger, self.closing = None, None, None
        if self.fx:
            self.opening = self._opening(getattr(args, "opening", None))
            self.closing = _pair(getattr(args, "closing", None) or self.set.get("closing"), "--closing", one=True)
            if self.opening:
                self.ledger = FX.value(self.ops, self.postings, self.opening, self.books.quantitative)
                self.notes += self.ledger.notes
            self.diff_accounts = {"624": self.books.account_like(False, "624"), "724": self.books.account_like(True, "724")}

    @property
    def bank_text(self):
        """The bank account as the accountant writes it: 5031, 5042/1."""
        return self.account + (f"/{self.account_sub}" if self.account_sub else "")

    def _sub_in(self, journal):
        """The sub-account of a bank account kept in a currency: the one its bank documents used, else the one of the
        chart named with the currency, else the only one."""
        used = Counter(l["sub"] for e in (journal or {"entries": []})["entries"] if e["type"] in E.BANK_DOC_TYPES
                       for l in e["lines"] if l["account"] == self.account and l["sub"] and l.get("qty"))
        if len(used) == 1:
            return next(iter(used))
        subs = next((r["subs"].get(self.account) for r in self.reports if r["kind"] == "chart" and r["subs"].get(self.account)), None) or {}
        named = [k for k, n in subs.items() if re.search(rf"\b{self.code}\b", n or "", re.I)]
        if len(named) == 1:
            return named[0]
        if len(subs) == 1:
            return next(iter(subs))
        if used:
            self.guessed = self.guessed or f"подсметките ѝ в банковите документи: {', '.join(sorted(used))}"
            return used.most_common(1)[0][0]
        return ""

    def _opening(self, given):
        """(quantity, euro) of the account before the statement: given now (--opening, „opening“ in the settings),
        else from a report „Аналитични обороти на сметка“ that ends the day before."""
        pair = _pair(given or self.set.get("opening"), "--opening")
        if pair:
            self.opening_from = "дадено от счетоводителя"
            return pair
        first = self.st["start"] or self.ops[0]["date"]
        for rep in self.reports:
            if rep["kind"] == "turnover" and rep["account"] == self.account:
                found = R.balance_at(rep, self.account_sub, first) or (R.balance_at(rep, self.account_sub, self.ops[0]["date"])
                                                                        if first != self.ops[0]["date"] else None)
                if found and found[1] is not None:
                    self.opening_from = f"{rep['file']}, към {E.fmt_date(rep['end'] or rep['start'])}"
                    return found[1], found[0]
                if rep["subs"].get(self.account_sub):
                    self.notes.append(f"! {rep['file']}: справката е за {E.fmt_date(rep['start'])}–{E.fmt_date(rep['end'])}, а "
                                      f"салдото трябва към началото на {E.fmt_date(first)}")
        self.opening_from = ""
        return None

    def doc_number(self, date):
        """The document's number: given, else ГГГГММДД for a statement in euro; in a currency the month's next one —
        ГГГГММ01, ГГГГММ02… (В-36): after the last one of the account in the journal or in the files made before."""
        if self.number:
            return self.number
        if not self.fx:
            return f"{date:%Y%m%d}"
        month, first = f"{date:%Y%m}", self.ops[0]["date"]
        used = [e["number"] for e in (self.journal or {"entries": []})["entries"] if e["type"] == self.doc_type
                and any(l["account"] == self.account for l in e["lines"])]
        used += [n for h in self.history if h.get("kind") == "bank" and h.get("bank_account") == self.bank_text
                 and len(h.get("period") or []) == 2 and E.to_date(h["period"][1], "дата") < first for n in h.get("numbers") or []]
        mine = [int(n) for n in used if str(n).isdigit() and len(str(n)) == 8 and str(n).startswith(month)]
        return str(max(mine) + 1) if mine else month + "01"

    def _same_client(self, firms):
        """Clients never mix: a chart of another ЕИК stops the work, another firm's name is said."""
        for rep in self.reports:
            if rep["kind"] == "chart" and rep["eik"] and rep["eik"] != self.eik:
                raise E.InputError(f"{rep['file']}: сметкопланът е на ЕИК {rep['eik']}, а клиентът е {self.eik}")
        for firm in dict.fromkeys(firms):
            if self.name and not M.same_name(M.name_words(firm), M.name_words(self.name)):
                self.notes.append(f"! справка е на „{firm}“, а клиентът е „{self.name}“ — същата фирма ли е?")

    @staticmethod
    def _statement(paths, own, columns, currency=None):
        """The statement, with the columns given now or kept for this bank account (its IBAN is in the file's name, or
        the headings are unknown and they fit)."""
        kept = {iban: a["columns"] for iban, a in own.items() if a.get("columns")}
        if columns or not kept:
            return S.read(paths, columns, currency)
        files = " ".join(_squeeze(os.path.basename(p)) for p in paths)
        named = next((c for iban, c in kept.items() if iban in files), None)
        if named:
            return S.read(paths, named, currency)
        try:
            return S.read(paths, None, currency)
        except E.InputError:
            return S.read(paths, next(iter(kept.values())), currency)

    def _account_in(self, journal):
        """The account to read the statement as until the accountant names it: the one in the journal most of this
        statement's payers are on, else the most used one; without a journal, the only one in the chart."""
        entries = [e for e in (journal or {"entries": []})["entries"] if e["type"] in E.BANK_DOC_TYPES]
        payers, used, names = {op["iban"] for op in self.ops if op["iban"]}, {}, {}
        for e in entries:
            for l in e["lines"]:
                if l["account"].startswith(("503", "504")):
                    known, numbers = used.setdefault(l["account"], (set(), set()))
                    numbers.add((e["id"], e["no"]))
                    known.update({S.find_iban(e["comment"])} & payers if e["comment"] else ())
                    names[l["account"]] = l["name"]
        if not used:
            chart = next((r["accounts"] for r in self.reports if r["kind"] == "chart"), {})
            used = {a: ((), ()) for a in chart if re.fullmatch(r"50[34]\d+", a)}
            names = chart
        listed = "; ".join(f"{a} {names[a]}".strip() for a in sorted(used))
        if not used or not entries and len(used) > 1:
            self.notes += [f"банковите сметки на клиента: {listed}"] if used else []
            return ""
        others = {R.code(a.get("account")) for iban, a in self.set["accounts"].items() if iban != self.iban}
        best = max(used, key=lambda a: (a not in others, len(used[a][0]), len(used[a][1])))
        self.guessed = f"банковите сметки на клиента: {listed}" if len(used) > 1 else f"единствената му банкова сметка: {listed}"
        return best

    def _gaps(self, journal, answered=False):
        """What the reports do not cover, though it would help. `answered`: the accountant has already been asked."""
        out, entries = [], (journal or {"entries": []})["entries"]
        dates = sorted(e["posted"] or e["date"] for e in entries if e["posted"] or e["date"])
        if dates and (self.ops[0]["date"] - dates[0]).days < 45:
            out.append(f"! хронологията е само за {E.fmt_date(dates[0])}–{E.fmt_date(dates[-1])}: с хронология от 01.01.{self.last.year} "
                       "повече операции ще се познаят сами")
        month = self.last.year, self.last.month
        for a, end in self.books.ends.items():
            items = [it for it in self.books.items if it.account == a and it.date]
            if items and end and (end.year, end.month) >= month and not answered and \
                    not any((it.date.year, it.date.month) == month for it in items):
                out.append(f"! в справката за {a} няма незакрит документ от {MONTHS[month[1] - 1]}: импортирани ли са "
                           f"{'продажбите' if a.startswith('41') else 'покупките'} за месеца? Ако са и всички са платени, е наред")
        return out

    # ------------------------------------------------------------------------- what to ask for
    def request(self):
        """The text that asks for the report of open items: it is missing, or ends before the payments do."""
        out, waiting = [], [(op, p) for op, p in self.booked if p["status"] == M.WAIT and not p["confirmed"]]
        for start, incoming in (("41", True), ("40", False)):
            accounts = [a for a in self.books.ends if a.startswith(start)]
            mine = [(op, p) for op, p in waiting if op["incoming"] is incoming]
            unsure = any(p["status"] in (M.UNSURE, M.ASK) and op["incoming"] is incoming for op, p in self.booked)
            if not mine and (accounts or not unsure):
                continue
            end = min((self.books.ends[a] for a in accounts if self.books.ends[a]), default=None)
            out += ask_items(accounts or [start + "11"], self.st, "нова " if accounts else "")
            if mine:
                who = {}
                for op, p in mine:
                    who.setdefault(p["partner"], []).extend(m for m in p["missing"] if m not in who.get(p["partner"], []))
                total, short = sum((op["amount"] for op, _p in mine), ZERO), sum((p["short"] for _op, p in mine), ZERO)
                out.append(f"{_count(len(mine), 'плащане', 'плащания')} за {E.money(total)} {'е' if len(mine) == 1 else 'са'} "
                           f"{'и ' if short < total else ''}по фактури, които ги няма в справката към {E.fmt_date(end)}"
                           + (f" — без партида остават {E.money(short)}" if short < total else "") + ":")
                out += [f"- {name}: {S.number_list(what)}" for name, what in who.items()]
                u = (self.set.get("unclear") or {}).get("account")
                out.append(f"Без новата справка {E.money(short)} могат да минат само по " + (str(u) if u else "сметка за неясни суми (489 или 498)")
                           + " и после се прехвърлят на ръка.")
        return out

    def unset(self):
        """The client's settings nobody has given yet: [(what the file cannot do without, or "", the question)]."""
        out, u = [], (self.set.get("unclear") or {}).get("account")
        if self.guessed or not self.account:
            out.append(("сметката на банката (--account 503…)", f"Извлечението {self.iban} за сметка {self.bank_text} ли е ({self.guessed})? Предлагам да."
                        if self.account else f"По коя сметка {'504' if self.fx else '503'}… е извлечението {self.iban}"
                                             f"{f' (в {self.code})' if self.fx else ''}?"))
        elif self.fx and not self.account_sub and self.books.subs.get(self.account):
            subs = self.books.subs[self.account]
            out.append(("подсметката на банката (--account 5042/1)", f"По коя подсметка на {self.account} е извлечението в {self.code}? Има: "
                        + "; ".join(f"{k} {n}" for k, n in list(subs.items())[:8]) + "."))
        if self.fx and not self.opening:
            first = self.st["start"] or self.ops[0]["date"]
            out.append((f"началното салдо на {self.bank_text or 'сметката'} в {self.code} и в евро (--opening {self.code}:ЕВРО)",
                        f"Какво е салдото на {self.bank_text or 'сметката'} в началото на {E.fmt_date(first)} — в {self.code} и в евро? "
                        "От него е средната цена, по която се изписват плащанията. Най-лесно — справка „Аналитични обороти на сметка“ "
                        f"за {self.account or '504…'} с количества, до {E.fmt_date(first - _dt.timedelta(days=1))}, в Excel; или кажете двете "
                        "числа (след преоценката в края на миналия месец, ако е правена)."))
        if self.folder in (None, ""):
            journal = next((r for r in self.reports if r["kind"] == "journal"), {"entries": []})
            name = Counter(e.get("folder") for e in journal["entries"] if e["type"] in E.BANK_DOC_TYPES and e.get("folder") and
                           any(l["account"] == self.account for l in e["lines"])).most_common(1)
            out.append(("папката (--folder 3.00)", f"Кой е номерът на папка{f' „{name[0][0]}“' if name else 'та за банката'} "
                                                   "(в програмата: Номенклатури → Папки), например 3.00?"))
        if not self.name:
            out.append(("името на фирмата (clients.py name)", "Как е името на фирмата?"))
        if not u and self.open():
            guess, subs = self._unclear_like()
            name = f"{guess} {self.books.name_of(guess)}".strip()
            out.append(("сметката за суми без документ и неясни (--unclear 489)", (
                f"По коя подсметка на {name} да отиват сумите, когато документът не е намерен или не личи чие е "
                f"плащането? Има: {'; '.join(f'{k} {n}' for k, n in list(subs.items())[-6:])}. Може и друга сметка." if subs else
                f"Когато документът по плащане не е намерен, или не личи чие е то, сумата по {name} ли да отива? "
                "Предлагам да; може и друга сметка.") if guess else
                "По коя сметка да отива сумата, когато документът по плащане не е намерен или не личи чие е то (489 и 498 ги няма в сметкоплана)?"))
        rest = [p["n"] for _op, p in self.booked if p.get("rest") and not p["confirmed"]]
        if rest and not self.set.get("rest"):
            out.append(("", f"Когато е платено повече от посочените фактури (операция {_numbers(rest)}): остатъкът да закрива ли другите отворени "
                            "фактури на контрагента, от най-старата? Предлагам да; при „не“ отива по сметката за неясни суми."))
        own, others = {}, self.books.other_banks()
        for op, p in self.open():
            if p["asks"] and op["iban"] not in self.set["own_ibans"]:
                own.setdefault(op["iban"], []).append((op, p))
        for iban, some in own.items():
            whose, account = f"{iban} на {some[0][0]['name']} (операция {_numbers([op['n'] for op, _p in some])})", some[0][1]["lines"][0]["account"]
            out.append(("", f"{whose} — сметка {account} ли е? Предлагам да." if account and len(others) == 1 else
                            f"Коя сметка 503… е {whose}?" + (f" Другите банкови сметки: {'; '.join(others)}." if others else "")))
        coming = [op["n"] for op, p in self.open() if p["asks"] and op["incoming"]]
        if coming and not self.set.get("transfers"):
            out.append(("", f"Получените от другите сметки на фирмата (операция {_numbers(coming)}) записват ли се с извлечението на сметката, от "
                            "която излизат? Предлагам да: тук се пропускат, за да не влязат два пъти."))
        return out

    def _unclear_like(self):
        """(the account to propose for such sums, its sub-accounts when one must be said): what the bank entries used
        so far, else 489 or 498, whichever the chart has without sub-accounts. 489 when there is no chart."""
        start, books = ("489", "498"), self.books
        used = [a for a, _n in Counter({a: u["count"] for (_d, a), u in books.usage.items() if a.startswith(start)}).most_common(1)]
        have = used + sorted(a for a in books.accounts if a.startswith(start))
        plain = [a for a in have if not books.subs.get(a)]
        guess = (plain or have or ([] if books.accounts else ["489"]) or [""])[0]
        return guess, books.subs.get(guess) or {}

    @staticmethod
    def state(p):
        """Where a posting stands now: its status until the accountant has confirmed it."""
        return p["status"] if not p["confirmed"] else ELSEWHERE if p["skip"] else M.SURE if p["status"] == M.SURE else CONFIRMED

    def groups(self):
        """[(where they stand, operations)] for a table; what is booked elsewhere comes last."""
        out = {s: [] for s in (M.SURE, CONFIRMED, *M.STATUSES[1:], ELSEWHERE)}
        for op, p in zip(self.ops, self.postings):
            out[self.state(p)].append(op)
        return [(s, ops) for s, ops in out.items() if ops]

    def totals(self):
        """[text]: what the file does with the items, for the hand-over."""
        paying = [p for _op, p in self.booked if any(l["item"] for l in p["lines"])]
        items = {(l["account"], l["sub"], l["item"]): l["left"] for p in paying for l in p["lines"] if l["item"]}
        u, loose = _where({k: R.code((self.set.get("unclear") or {}).get(k)) for k in ("account", "sub")}), self.loose()
        skipped = [op for op, p in zip(self.ops, self.postings) if p["skip"]]
        out = [f"По партиди: {_count(len(paying), 'операция', 'операции')} по {_count(len(items), 'партида', 'партиди')}; изцяло закрити — "
               f"{sum(1 for left in items.values() if left == 0)}"]
        for what, some in (("документът липсва", [x for x in loose if x[1]["absent"]]), ("неясни", [x for x in loose if not x[1]["absent"]])):
            if some:
                out.append(f"По {u} ({what}): {E.money(sum(v for _op, _p, v in some))} — операция {_numbers([op['n'] for op, _p, _v in some])}")
        if skipped:
            out.append(f"Пропуснати, записват се другаде: {E.money(sum(op['amount'] for op in skipped))} — операция {_numbers([op['n'] for op in skipped])}")
        return out

    def loose(self):
        """[(operation, posting, amount)]: the money on the account for missing documents and unclear sums."""
        u = self.set.get("unclear") or {}
        account, sub = R.code(u.get("account")), R.code(u.get("sub"))
        there = lambda l: account and l["account"] == account and (not sub or l["sub"] == sub)
        sums = [(op, p, sum((l["amount"] for l in p["lines"] if there(l)), ZERO)) for op, p in self.booked]
        return [x for x in sums if x[2]]

    def entries(self):
        """{operation: the number its статия has in the file}, „2/5“ when there are several documents; {} while something is open."""
        documents = self.documents() if not self.open() else []
        return {op["n"]: f"{seq}/{i}" if len(documents) > 1 else i for seq, (_d, ops) in enumerate(documents, start=1) for i, op in enumerate(ops, start=1)}

    def to_connect(self):
        """What the accountant returns to after the import: the money waiting for a document, by the number of the статия."""
        entry = self.entries()
        return [f"статия {entry.get(op['n'], '?')}, {op['date']:%d.%m}, {'+' if op['incoming'] else '−'}{E.money(v)}, {op['name'][:40] or '(без име)'}"
                + (f": липсва {S.number_list(p['absent'])}" if p["absent"] else f": „{op['basis'][:60]}“") for op, p, v in self.loose()]

    def stale(self):
        """Reports that end before the statement, when no payment waits for a newer one."""
        return [f"справката за {a} е към {E.fmt_date(end)}, а извлечението — до {E.fmt_date(self.last)}"
                for a, end in self.books.ends.items() if end and end < self.last]

    def questions(self):
        """[(operation, posting, question)] still to be answered by the accountant."""
        return [(op, p, p["question"]) for op, p in self.open() if p["question"]]

    # ------------------------------------------------------------------------- what would stop the import
    def check(self):
        """(errors, warnings) about the accounts, sub-accounts and items of the postings."""
        books, errors, warnings = self.books, {}, {}
        plain, whole = set(), set()                                # booked before without an item / without a sub-account
        for e in (books.journal or {"entries": []})["entries"]:
            for l in e["lines"]:
                if not l["item"]:
                    plain.add((l["account"], l["sub"]))
                if not l["sub"]:
                    whole.add(l["account"])
        items = {(it.account, it.sub, it.code) for it in books.items}
        for op, p in self.booked:
            if p["question"] and not p["confirmed"]:
                continue                                           # the answer may change it
            for l in p["lines"]:
                a, s, where = l["account"], l["sub"], f"{l['account']}{'/' + l['sub'] if l['sub'] else ''}"
                if not a:
                    continue
                if books.accounts and a not in books.accounts:
                    errors.setdefault(f"сметка {a} я няма в сметкоплана", []).append(op["n"])
                elif s and books.subs.get(a) and s not in books.subs[a]:
                    errors.setdefault(f"подсметка {where} я няма в сметкоплана — отворете я преди импорта и изнесете сметкоплана пак", []).append(op["n"])
                elif not s and books.subs.get(a) and a not in whole:
                    errors.setdefault(f"сметка {a} има подсметки — посочете коя", []).append(op["n"])
                elif l["item"][:1] in ("$", "#"):
                    if a.startswith("40"):                         # opened twice for a supplier, stopped for a client (В-33)
                        warnings.setdefault(f"{where} {l['name']}: нова партида — при доставчик досега е минавало; пробвайте файла в "
                                            "копие на фирмата", []).append(op["n"])
                    else:
                        errors.setdefault(f"{where}: нова партида на клиент не се отваря с банков документ — импортът спира с "
                                          "„Нулева партида“", []).append(op["n"])
                elif a in books.ends and not l["item"] and (a, s) not in plain:
                    errors.setdefault(f"{where} се води по партиди — без партида импортът спира с „Нулева партида“", []).append(op["n"])
                elif l["item"] and a in books.ends and (a, s, l["item"]) not in items:
                    errors.setdefault(f"партида {l['item']} на {where} я няма в справката", []).append(op["n"])
                elif l["left"] is not None and l["left"] < 0 < l["amount"]:
                    warnings.setdefault(f"{where} {l['name']}: партида {l['item']} ({R.bare(l['number'])}) остава надплатена с "
                                        f"{E.money(-l['left'])}", []).append(op["n"])
        text = lambda found: [f"{msg} (операция {_numbers(ns)})" for msg, ns in found.items()]
        return text(errors), text(warnings)

    def open(self):
        return [(op, p) for op, p in zip(self.ops, self.postings) if not p["confirmed"]]

    def turnover(self):
        """What the file must book on the bank account: the statement without the operations booked elsewhere."""
        return {side: sum((op["amount"] for op, _p in self.booked if op["incoming"] is (side == "D")), ZERO) for side in "DK"}

    # ------------------------------------------------------------------------- the import file
    def documents(self):
        """[(date, operations)]: a document for each month, dated its last day once the statement covers it. A few
        operations over the edge — a card payment of the 31st in the next month's statement — stay with their statement."""
        months = [(key, list(ops)) for key, ops in
                  itertools.groupby((op for op, _p in self.booked), key=lambda op: (op["date"].year, op["date"].month))]
        last_day = lambda key: calendar.monthrange(*key)[1]
        if len(months) > 1 and len(months[0][1]) < len(months[1][1]) and months[0][1][0]["date"].day > last_day(months[0][0]) - EDGE:
            months[:2] = [(months[1][0], months[0][1] + months[1][1])]
        if len(months) > 1 and len(months[-1][1]) < len(months[-2][1]) and months[-1][1][-1]["date"].day <= EDGE:
            months[-2:] = [(months[-2][0], months[-2][1] + months[-1][1])]
        return [(min(self.st["until"], _dt.date(*key, last_day(key))), ops) for key, ops in months]

    def comment(self, op, p):
        """The row of the statement: with the invoices it closes when the bank does not name them, and with the
        documents it names first when money is left without them."""
        closed = [n for n in dict.fromkeys(R.bare(l["number"]) for l in p["lines"]) if n]
        loose = any(not l["item"] or l["item"][:1] in ("$", "#") for l in p["lines"])
        return S.comment(op, self.limit, self.set["own_names"], closed, p["absent"] if loose else ())

    def blocks(self, op, p):
        """The статия: (side, account, sub, item, amount, quantity), Дт first; the bank account leads its side. In a
        currency the amounts are the euro of bank_fx.py, the quantities the currency — on the bank account and on the
        партиди kept in it — and the difference goes to 624 / 724."""
        side, other = ("D", "K") if op["incoming"] else ("K", "D")
        if not self.fx:
            rows = [(side, self.account, self.account_sub, "", op["amount"], "")]
            rows += [(other if l["amount"] > 0 else side, l["account"], l["sub"], l["item"], abs(l["amount"]), "") for l in p["lines"]]
            return sorted(rows, key=lambda r: r[0])
        row = self.ledger.rows[op["n"]] if self.ledger else None
        if row is None:                                            # no opening balance yet: the currency, to show
            return [(side, self.account, self.account_sub, "", op["amount"], "")] + [
                (other if l["amount"] > 0 else side, l["account"], l["sub"], l["item"], abs(l["amount"]), "") for l in p["lines"]]
        rows = [(side, self.account, self.account_sub, "", row["bank"], E.fmt_quantity(op["amount"]))]
        for l, eur, q in zip(p["lines"], row["lines"], row["qty"]):
            if eur or q:
                rows.append((other if (eur or q) > 0 else side, l["account"], l["sub"], l["item"], abs(eur), E.fmt_quantity(abs(q)) if q else ""))
        if row["diff"]:
            rows.append(("D", self.diff_accounts["624"], "", "", row["diff"], "") if row["diff"] > 0 else
                        ("K", self.diff_accounts["724"], "", "", -row["diff"], ""))
        return sorted(rows, key=lambda r: r[0])

    def build(self):
        result, rows, by_n, number = E.BuildResult("bank"), [], {p["n"]: p for p in self.postings}, ""
        for seq, (date, ops) in enumerate(self.documents(), start=1):
            if self.fx and not self.number and number[:6] == f"{date:%Y%m}":
                number = str(int(number) + 1)                      # the month's next one
            else:
                number = self.doc_number(date)
            rows.append("|".join([str(seq), self.doc_type, number, E.fmt_date(date), self.vat, E.fmt_date(date),
                                  folder_code(self.folder), E.pipe_safe(E.one_line(self.name))]) + "|")
            for i, op in enumerate(ops, start=1):
                p = by_n[op["n"]]
                rows.append(f"{seq}|{i}|{p['operation']}|" + "|".join(E._Block(*b).render() for b in self.blocks(op, p)) + "|")
                rows.append(f"{seq}|{i}|STTV|0|{self.comment(op, p)}")
            result.written += 1
        E._write_file(result, E.HEADER_V3, self.eik, rows)
        return result

    # ------------------------------------------------------------------------- what is kept for next month
    def learn(self):
        """The IBANs of what was booked: {IBAN: [{account, sub, name}]}. (How many are new, who pays for somebody else)."""
        new, others, unclear = 0, [], str((self.set.get("unclear") or {}).get("account") or "")
        for op, p in self.booked:
            if not M.payer(op) or op["iban"] in self.set["own_ibans"]:
                continue
            for place in dict.fromkeys((l["account"], l["sub"]) for l in p["lines"]):
                name = self.books.name_of(*place)
                if place[0] != unclear and not place[0].startswith(("50", "62", "72")) and self.books.learn(M.payer(op), *place, name):
                    new += 1
                    if op["iban"] and name and op["name"] and place[0][:2] in ("40", "41") and \
                            not M.same_name(M.name_words(op["name"]), M.name_words(name)):
                        others.append(f"{op['name']} — {name} ({place[0]}/{place[1]})")
        return new, list(dict.fromkeys(others))

    def keep(self, path, remember):
        """Write the IBAN register, the history and, when asked, the settings; what to say about it."""
        os.makedirs(self.home, exist_ok=True)
        new, others = self.learn()
        clients._write_json(os.path.join(self.home, IBANS), {"format": "scheti-ibans/1", "ibans": self.books.ibans})
        out = [f"Регистърът с IBAN-ите: {len(self.books.ibans)} (нови връзки: {new})"]
        if others:
            out.append(f"! запомних кой за кого плаща: {'; '.join(others[:8])}{' …' if len(others) > 8 else ''} — ако е било само този път, кажете")
        total = [(a, s, side) for op, p in self.booked for side, a, s, _i, _v, _q in self.blocks(op, p)]
        euro = lambda op, p: self.ledger.rows[op["n"]]["lines"][0] if self.fx and self.ledger else op["amount"]
        own = [[E.fmt_date(op["date"]), *((a, self.bank_text) if op["incoming"] else (self.bank_text, a)), f"{abs(euro(op, p)).normalize():f}"]
               for op, p in self.booked for a in [p["lines"][0]["account"]] if a.startswith(("503", "504"))]
        clients.record(self.root, self.eik, {
            "at": _dt.datetime.now().isoformat(timespec="seconds"), "kind": "bank", "file": os.path.basename(path),
            "file_path": os.path.abspath(path), "source": ", ".join(f["file"] for f in self.st["files"]), "name": self.name,
            "documents": len(self.documents()), "period": [E.fmt_date(self.ops[0]["date"]), E.fmt_date(self.last)],
            "prod_totals": {}, "pok_totals": {}, "accounts": [list(x) for x in dict.fromkeys(total)], "unusual": [],
            "profile": bool(self.profile), "plugin": E.plugin_version(), "bank_account": self.bank_text, "transfers": own,
            **({"currency": self.code, "doc_type": self.doc_type, "numbers": [r.split("|")[2] for r in self.headers()],
                "closing": [str(v) for v in self.ledger.closing] if self.ledger else None} if self.fx else {})})
        chart = next((r for r in self.reports if r["kind"] == "chart" and r["accounts"]), None)
        if chart:
            accounts = [(a, name) for a, name in chart["accounts"].items() if clients.ACCOUNT_RE.match(a)]
            clients.save_chart(self.root, self.eik, accounts, chart["file"])
            out.append(f"Сметкопланът е запомнен: {len(accounts)} сметки от {chart['file']}.")
        if remember:
            mine = self.set["accounts"].setdefault(self.iban or "по подразбиране", {})
            mine.update(account=self.bank_text, folder=str(self.folder), **({"columns": self.columns} if self.columns else {}),
                        **({"currency": self.code} if self.fx else {}))
            self.profile.setdefault("bank", {}).update({k: self.set[k] for k in ("accounts", "unclear", "rest", "transfers", "rules") if self.set.get(k)})
            self.profile.setdefault("format", "scheti-profile/1")
            self.profile.setdefault("company", {"eik": self.eik, "name": self.name})
            clients._write_json(os.path.join(self.home, clients.PROFILE), self.profile)
            out.append("Настройките за банката са запомнени в профила на клиента.")
        return out

    def headers(self):
        """The document lines of the file, as build() writes them."""
        return [r for r in self.build().text.split("\r\n")[2:] if r.count("|") > 6 and r.split("|")[1] == self.doc_type]

    def made_before(self, path):
        """Import files already made for this bank account and period."""
        first, out = self.ops[0]["date"], []
        for e in self.history:
            if e.get("kind") == "bank" and e.get("bank_account") in (self.account, self.bank_text) and len(e.get("period") or []) == 2 \
                    and os.path.normcase(e.get("file_path") or "") != os.path.normcase(os.path.abspath(path)):
                a, b = (E.to_date(d, "дата") for d in e["period"])
                if (min(b, self.last) - max(a, first)).days > EDGE or a <= first and self.last <= b:
                    out.append(f"за {self.bank_text} вече има файл за {e['period'][0]}–{e['period'][1]}: {e['file']} — ако е импортиран, "
                               "банката ще се отрази два пъти")
        return out


# ----------------------------------------------------------------------------- texts
def ask_items(accounts, st, word=""):
    """The request for the program's report of open items, until the statement's last day."""
    until = st["until"]
    files = [text for start, text in (("41", "продажбите"), ("40", "покупките")) if any(a.startswith(start) for a in accounts)]
    return [f"За да закрия правилните партиди, ми трябва {word}справка от Счетоводство Плюс:",
            f"„Състояние на всички партиди за сметка {'“ и „… '.join(accounts)}“, незакрити партиди, за период от "
            f"01.01.{until.year} до {E.fmt_date(until)}, изнесена в Excel.",
            f"Преди това {' и '.join(files)} за {MONTHS[until.month - 1]} трябва да са импортирани: партидата на фактура се "
            "появява чак след импорта ѝ."]


def ask_missing(st, found):
    """The request for the reports that are not at hand, or end before the statement does."""
    last, have = st["operations"][-1]["date"], {r["kind"] for r in found}
    ends = {r["account"]: r["end"] for r in found if r["kind"] == "items"}
    old = [a for a, end in ends.items() if end and end < last]
    none = [start + "11" for start in ("41", "40") if not any(a.startswith(start) for a in ends)]
    out = ask_items(sorted(old + none, reverse=True), st, "нова " if old and not none else "") if old or none else []
    more = ["„Асоциирани ИН по ЗДДС към подсметки“"] if "numbers" not in have else []
    first = [text for kind, text in (("chart", "сметкопланът"), ("journal", "хронологията от началото на годината")) if kind not in have]
    if first:
        more.append(f"при първо извлечение на клиента — и {' и '.join(first)}, за да осчетоводя таксите, данъците и заплатите както досега")
    if more:
        out.append(("Освен нея: " if out else "Ще помогнат и: ") + ", а ".join(more) + ".")
    return out or ["Справките са налице — може да се продължи с match."]


def _count(n, one, many):
    return f"{n} {one if n == 1 else many}"


def _numbers(ns, most=12):
    ns = list(dict.fromkeys(ns))
    return ", ".join(map(str, ns[:most])) + (f" и още {len(ns) - most}" if len(ns) > most else "")


def _where(l):
    return l["account"] + ("/" + l["sub"] if l["sub"] else "") if l["account"] else "?"


def _goes(p):
    """Where an operation goes, in a few words: the sub-account and the invoices."""
    if p["skip"]:
        return "пропуска се"
    places = {}
    for l in p["lines"]:
        places.setdefault((_where(l), l["name"]), []).append(R.bare(l["number"]) or l["item"])
    return " + ".join(f"{w} {name}".strip() + (f" — {', '.join(x for x in items[:8] if x)}{' …' if len(items) > 8 else ''}" if any(items) else "")
                      for (w, name), items in places.items())


def _line_text(op, p):
    """One operation for the conversation: what it is, where it goes and why."""
    return (f"  {op['n']}. {op['date']:%d.%m} {'+' if op['incoming'] else '−'}{E.money(op['amount'])} {op['name'][:40]} "
            f"„{op['basis'][:70]}“ → {_goes(p)} · {p['why']}")


def fx_lines(job):
    """The account in a currency, in a few lines: the balances, what came and went in euro, the differences."""
    if not job.fx:
        return []
    led, code = job.ledger, job.code
    if not led:
        return [f"Сметка {job.bank_text or '504…'} в {code}: без началното салдо в {code} и в евро сумите в евро не се изчисляват."]
    booked = [led.rows[op["n"]] for op, _p in job.booked]
    out = [f"Сметка {job.bank_text} в {code} — начално салдо {FX.balance_text(*led.opening, code)} ({job.opening_from})",
           f"  постъпления {E.money(led.debit[0])} {code} = {E.money(led.debit[1])} € (по курса на БНБ за деня); "
           f"изписани {E.money(led.credit[0])} {code} = {E.money(led.credit[1])} € (по средната цена)",
           f"  крайно салдо {FX.balance_text(*led.closing, code)}"]
    loss, gain = sum((r["diff"] for r in booked if r["diff"] > 0), ZERO), -sum((r["diff"] for r in booked if r["diff"] < 0), ZERO)
    if loss or gain:
        out.append(f"  валутни разлики: Дт {job.diff_accounts['624']} {E.money(loss)} €, Кт {job.diff_accounts['724']} {E.money(gain)} €")
    days = sorted({(op["date"], op["day_rate"], op["rate_info"]["source"]) for op in job.ops}, key=lambda x: x[0])
    sources = list(dict.fromkeys(s for _d, _r, s in days))
    out.append(f"  курсове ({code} за 1 евро): " + ", ".join(f"{d:%d.%m} {r.normalize():f}" for d, r, _s in days) +
               f" — {'; '.join(sources)}")
    if job.closing is None:
        out.append(f"  ! крайното салдо по банка не е дадено (--closing): дайте го, за да проверя дали не липсва ред — "
                   "в извлечението няма колона салдо")
    return out


def setting_lines(job):
    """The questions about the client, asked once; letters, because the numbers are the operations'."""
    return [f"  {'АБВГДЕЖЗ'[i]}. {q}" for i, (_what, q) in enumerate(job.unset())]


def question_lines(job, most=40):
    """The open questions; the same question about several operations is asked once."""
    same, absent = {}, set()
    for op, p, q in job.questions():
        if p["status"] == M.ABSENT:
            absent.add(q)
            op = dict(op, amount=sum((l["amount"] for l in p["lines"] if not l["item"]), ZERO))
        same.setdefault(q, []).append(op)
    out = []
    for q, ops in list(same.items())[:most]:
        op = ops[0]
        if q in absent:
            q += (" „Да“ е за всички; ако някоя е по друга сметка или фактура, кажете коя." if len(ops) > 1 else
                  " Ако е по друга сметка или фактура, кажете коя.") + \
                " Ако документът влезе в програмата преди банката, дайте нова справка и ще го закрия."
        out.append(f"  {op['n']}. ({op['date']:%d.%m}, {E.money(op['amount'])}, {op['name'][:40] or op['basis'][:40]}) {q}" if len(ops) == 1 else
                   f"  {_numbers([o['n'] for o in ops])}. ({len(ops)} операции за {E.money(sum(o['amount'] for o in ops))}) {q}")
    return out + ([f"  … и още {len(same) - most} — в таблицата"] if len(same) > most else [])


def report(job, most=40):
    """The list for the accountant: by status, by account, what is not sure, the questions, what to send."""
    out = S.describe(job.st)
    for rep in job.reports:
        out += R.describe(rep)
    out += [f"  {n}" for n in job.notes]
    if job.fx:
        out += [""] + fx_lines(job) + [f"  Документ вид {job.doc_type} „Банково извлечение във валута“, № {job.doc_number(job.documents()[0][0]) if job.documents() else '?'}"
                                       + (" (следващият по ред за месеца — ако вече има друг, кажете номера: --number)" if not job.number else "")]
    out += ["", "| статус | операции | сума |", "|---|---|---|"]
    out += [f"| {status} | {len(ops)} | {E.money(sum(op['amount'] for op in ops))} |" for status, ops in job.groups()]
    groups = {}
    for op, p in job.booked:
        first = p["lines"][0]
        if not any(l["item"] for l in p["lines"]) and p["status"] != M.WAIT:
            g = groups.setdefault((op["incoming"], _where(first), first["name"], p["operation"]), [0, ZERO])
            g[0] += 1
            g[1] += op["amount"]
    if groups:
        out += ["", "Без партиди:", "| статия | какво | операция | брой | сума |", "|---|---|---|---|---|"]
        bank = job.account or "503?"
        for (incoming, where, name, code), (n, total) in sorted(groups.items(), key=lambda g: (not g[0][0], -g[1][1])):
            out.append(f"| {f'Дт {bank} / Кт {where}' if incoming else f'Дт {where} / Кт {bank}'} | {name} | "
                       f"{code} {O.name_of(code)} | {n} | {E.money(total)} |")
    out += [""] + job.totals()
    settled = [(op, p) for op, p in zip(job.ops, job.postings) if job.state(p) == CONFIRMED]
    if settled:
        out += ["", f"Потвърдени от счетоводителя ({len(settled)}) — това ли потвърди:"] + [_line_text(op, p) for op, p in settled[:most]]
        if len(settled) > most:
            out.append(f"  … и още {len(settled) - most} — в таблицата")
    for status, title in HEADS.items():
        some = [(op, p) for op, p in job.open() if p["status"] == status]
        if some:
            out += ["", f"{title} ({len(some)}):"] + [_line_text(op, p) for op, p in some[:most]]
            if len(some) > most:
                out.append(f"  … и още {len(some) - most} — в таблицата")
    if job.unset():
        out += ["", "Настройки за клиента (питат се веднъж):"] + setting_lines(job)
    asked = question_lines(job, most)
    if asked:
        out += ["", "Въпроси по операциите:"] + asked
    wanted = job.request()
    if wanted:
        out += ["", "ЗА СПРАВКАТА С ПАРТИДИТЕ (текст за счетоводителя):"] + wanted
    elif job.stale():
        out += [""] + [f"  ! {n} — всички плащания са намерени в нея" for n in job.stale()]
    errors, warnings = job.check()
    if errors or warnings:
        out += ["", "Преди импорта:"] + [f"  ✗ {x}" for x in errors] + [f"  ! {x}" for x in warnings]
    return out


def write_questions(job, path):
    """What the accountant has to answer, as an Excel to fill in (questions.py): the likely ones with да / не."""
    import questions
    rows = []
    for op, p in job.open():
        if p["status"] == M.WAIT or p["asks"]:
            continue                                               # a newer report answers it, or a setting
        goes = _goes(p)
        rows.append({"no": op["n"], "about": f"{op['date']:%d.%m} {'+' if op['incoming'] else '−'}{E.money(op['amount'])} {op['name']} „{op['basis']}“",
                     "question": p["question"] or f"Така ли е? {p['why']}", "proposal": goes if goes != "?" else "", "choices": ["да", "не"]})
    questions.write(path, f"Банка {E.fmt_date(job.ops[0]['date'])}–{E.fmt_date(job.last)} — {job.name or job.eik}", rows)
    return len(rows)


# ----------------------------------------------------------------------------- the workbook
def write_workbook(job, path):
    """The list in Excel: a summary with the questions, the payments by items, the rest by account, every статия
    with its comment, the IBAN register. Once nothing is open, with the number each статия has in the file."""
    import xlsx_writer as X
    wb = X.Workbook()
    title, bold = wb.style(bold=True, size=14), wb.style(bold=True)
    head = wb.style(bold=True, fill="D9E1F2", wrap=True, valign="top", border_bottom=True)
    fills = {M.LIKELY: "E2EFDA", M.UNSURE: "FFF2CC", M.ABSENT: "FCE4D6", M.WAIT: "DDEBF7", M.ASK: "F8CBAD"}
    styles, entry = {}, job.entries()

    def st(kind, fill=None):
        key = (kind, fill)
        if key not in styles:
            fmt = {"money": "#,##0.00", "date": "dd.mm.yyyy"}.get(kind)
            styles[key] = wb.style(num_fmt=fmt, fill=fill, wrap=kind == "wrap", valign="top")
        return styles[key]

    ws = wb.add_sheet("Обобщение")
    ws.append([f"Банково извлечение — {job.name or job.eik}"], style=title)
    ws.append([f"Сметка {job.account or '503?'} {job.iban}, {E.fmt_date(job.ops[0]['date'])}–{E.fmt_date(job.last)}"])
    ws.append([])
    ws.append(["Статус", "Операции", "Сума"], style=head)
    for status, ops in job.groups():
        fill = fills.get(status)
        ws.append([status, len(ops), sum(op["amount"] for op in ops)], styles=[st("text", fill), st("text", fill), st("money", fill)])
    ws.append(["Постъпления", sum(1 for op in job.ops if op["incoming"]), job.st["total_in"]], styles=[bold, bold, st("money")])
    ws.append(["Плащания", sum(1 for op in job.ops if not op["incoming"]), job.st["total_out"]], styles=[bold, bold, st("money")])
    if entry:
        ws.append([])
        ws.append(["№ е операцията в извлечението, „Статия“ — номерът ѝ в импортирания документ (по него програмата казва къде е спряла)."])
    errors, warnings = job.check()
    for name, lines in (("Настройки за клиента", [x.strip() for x in setting_lines(job)]),
                        ("Въпроси", [x.strip() for x in question_lines(job, 200)]), ("За справката с партидите", job.request()),
                        ("Спира импорта", errors), ("Проверете", warnings), ("Чакат документ или изясняване", job.to_connect() if entry else [])):
        if lines:
            ws.append([])
            ws.append([name], style=bold)
            for line in lines:
                row = ws.append([line], style=st("wrap"))
                ws.merge(row, 1, row, 8)
                ws.heights[row] = 15 * (1 + len(line) // 135)
    ws.widths.update({1: 30, 2: 12, 3: 16, 4: 16, 5: 16, 6: 16, 7: 16, 8: 16})

    ws = wb.add_sheet("По партиди")
    columns = (("№", 5), ("Статия", 7), ("Вальор", 11), ("Наредител / Получател", 30), ("Основание", 44), ("Сума", 12), ("Статус", 13), ("Защо", 50),
               ("Сметка", 8), ("Подсметка", 11), ("Име", 32), ("Партида", 8), ("Фактура", 14), ("Дата ф-ра", 11), ("Закрива", 12),
               ("Остава", 12))
    ws.append([c for c, _w in columns], style=head)
    for op, p in zip(job.ops, job.postings):
        if p["status"] == M.SURE and not any(l["item"] for l in p["lines"]) and not p["skip"]:
            continue
        fill = None if p["confirmed"] else fills.get(p["status"])
        for i, l in enumerate(p["lines"]):
            status = "пропусната" if p["skip"] else f"{p['status']} — потвърдено" if p["confirmed"] and p["status"] != M.SURE else p["status"]
            row = [op["n"], entry.get(op["n"]), op["date"], op["name"], op["basis"], op["amount"] * (1 if op["incoming"] else -1), status, p["why"]] \
                if i == 0 else [op["n"], entry.get(op["n"])] + [None] * 6
            number = l["number"] or (f"липсва {S.number_list(p['absent'])}" if p["absent"] and not l["item"] else "")
            row += [l["account"], l["sub"], l["name"], l["item"], number, l["date"], l["amount"], l["left"]]
            kinds = ["text", "text", "date", "wrap", "wrap", "money", "wrap", "wrap", "text", "text", "wrap", "text", "wrap", "date", "money", "money"]
            ws.append(row, styles=[st(k, fill) for k in kinds])
    ws.widths.update({i: w for i, (_c, w) in enumerate(columns, start=1)})
    ws.freeze, ws.filter = "A2", (1, 1, len(columns))

    ws = wb.add_sheet("Статии")
    columns = (("№", 5), ("Статия", 7), ("Дата", 11), ("Дт", 26), ("Кт", 26), ("Сума", 12), ("Операция", 34), ("Коментар", 120), ("Знаци", 7))
    ws.append([c for c, _w in columns], style=head)
    for op, p in job.booked:
        sides = {"D": [], "K": []}
        for side, a, s, item, _v, _q in job.blocks(op, p):
            text = (a or "?") + (f"/{s}" if s else "") + (f" п.{item}" if item else "")
            if text not in sides[side]:
                sides[side].append(text)
        text = job.comment(op, p)
        ws.append([op["n"], entry.get(op["n"]), op["date"], ", ".join(sides["D"]), ", ".join(sides["K"]), op["amount"],
                   f"{p['operation']} {O.name_of(p['operation'])}", text, len(text)],
                  styles=[st(k) for k in ("text", "text", "date", "wrap", "wrap", "money", "wrap", "wrap", "text")])
    ws.widths.update({i: w for i, (_c, w) in enumerate(columns, start=1)})
    ws.freeze, ws.filter = "A2", (1, 1, len(columns))

    if job.fx and job.ledger:
        ws = wb.add_sheet("Валута")
        code, led = job.code, job.ledger
        columns = (("№", 5), ("Статия", 7), ("Вальор", 11), ("Наредител / Получател", 30), (f"Постъпление {code}", 14),
                   (f"Плащане {code}", 14), (f"Курс ({code} за 1 €)", 12), ("Средна цена €", 12), (f"{job.bank_text} €", 14),
                   (f"Дт {job.diff_accounts['624']}", 11), (f"Кт {job.diff_accounts['724']}", 11), (f"Салдо {code}", 15),
                   ("Салдо €", 15), ("Курсът — откъде", 40), ("Бележка", 40))
        ws.append([f"Сметка {job.bank_text} в {code}: количеството — {code}, стойността — евро. Постъпленията — по курса на БНБ за "
                   "деня; плащанията, таксите и продадената валута — по средната цена (салдо в евро ÷ салдо във валута преди "
                   "статията, до 7 знака). Партидите се закриват по своята стойност, разликата — 624 / 724."], style=st("wrap"))
        ws.merge(1, 1, 1, len(columns))
        ws.heights[1] = 45
        ws.append(["", "", None, "Начално салдо", None, None, None, None, None, None, None, led.opening[0], led.opening[1],
                   job.opening_from], styles=[bold] * 4 + [st("money")] * 10 + [st("wrap")])
        ws.append([c for c, _w in columns], style=head)
        for op, p in zip(job.ops, job.postings):
            r = led.rows[op["n"]]
            info = op["rate_info"]
            source = info["source"] + (f", таблица от {E.fmt_date(info['table_date'])}" if info.get("table_date") and info["table_date"] != op["date"] else "")
            ws.append([op["n"], entry.get(op["n"]), op["date"], op["name"], op["amount"] if op["incoming"] else None,
                       None if op["incoming"] else op["amount"], r["rate"], r["price"], r["bank"],
                       r["diff"] if r["diff"] > 0 else None, -r["diff"] if r["diff"] < 0 else None, r["qty_after"], r["eur_after"],
                       source, "; ".join(r["notes"]) or ("пропуска се — салдото се движи" if p["skip"] else None)],
                      styles=[st(k) for k in ("text", "text", "date", "wrap", "money", "money", "text", "text", "money", "money", "money",
                                              "money", "money", "wrap", "wrap")])
        ws.append(["", "", None, "Общо", led.debit[0], led.credit[0], None, None, led.debit[1] - led.credit[1], led.loss, led.gain,
                   led.qty, led.eur], styles=[bold] * 4 + [st("money")] * 9)
        ws.widths.update({i: w for i, (_c, w) in enumerate(columns, start=1)})
        ws.freeze = "A4"

    ws = wb.add_sheet("IBAN")
    columns = (("IBAN", 28), ("Име в банката", 36), ("Сметка", 8), ("Подсметка", 10), ("Име на подсметката", 40), ("ИН по ЗДДС", 16),
               ("Плащания", 9), ("Бележка", 36))
    ws.append([c for c, _w in columns], style=head)
    paid = {}
    for op, p in zip(job.ops, job.postings):
        if M.payer(op) and p["confirmed"] and not p["skip"]:
            for place in dict.fromkeys((l["account"], l["sub"]) for l in p["lines"]):
                paid.setdefault(M.payer(op), {}).setdefault(place, []).append(op["name"])
    for iban in sorted(set(job.books.ibans) | set(paid)):
        places = dict.fromkeys([(k["account"], k["sub"]) for k in job.books.ibans.get(iban, [])] + list(paid.get(iban, {})))
        for place in places:
            names = paid.get(iban, {}).get(place, [])
            many = len(places) > 1
            ws.append([iban, names[0] if names else None, *place, job.books.name_of(*place), job.books.vat.get(place), len(names) or None,
                       "един IBAN плаща за няколко" if many else None if S.valid_iban(iban) else "търговец при плащане с карта"],
                      style=st("wrap", "FFF2CC" if many else None))
    ws.widths.update({i: w for i, (_c, w) in enumerate(columns, start=1)})
    ws.freeze = "A2"
    wb.save(path)
    return path


# ----------------------------------------------------------------------------- the file against the program
def compare(txt, exported):
    """What differs between an import file and „Счетоводна статия“ from the program, статия by статия."""
    with open(txt, "rb") as f:
        read = E.read_import_file(f.read())
    rep = R.load(exported)
    if rep["kind"] != "posted":
        raise E.InputError(f"{rep['file']}: очаква се „Счетоводна статия“, а това е {R.TITLES[rep['kind']]}")
    ours = [(s["no"], s["operation"], sorted((b["side"], b["account"], b["sub"], b["pnomer"], b["amount"]) for b in s["blocks"]))
            for d in read["documents"] for s in d["statements"]]
    theirs = [(e["no"], e["operation"], sorted((l["side"], l["account"], l["sub"], l["item"], l["amount"]) for l in e["lines"]))
              for e in rep["entries"]]
    bank = Counter(l[:2] for _n, _o, ls in ours for l in {l[:2] for l in ls}).most_common()
    bank = next((a for (_s, a), _c in bank if a.startswith("50")), "503")
    key = lambda lines: next(((s, v) for s, a, _s, _i, v in lines if a == bank), None)
    out, same, only_operation = [], 0, 0
    text = lambda ls: "; ".join(f"{'Дт' if s == 'D' else 'Кт'} {a}{'/' + b if b else ''}{' п.' + i if i else ''} {E.money(v)}"
                                for s, a, b, i, v in ls if a != bank)
    rest = list(theirs)
    pairs = []
    for exact in (True, False):
        for o in list(ours):
            t = next((t for t in rest if (t[2] == o[2] if exact else key(t[2]) == key(o[2]))), None)
            if t:
                pairs.append((o, t))
                rest.remove(t)
                ours.remove(o)
    for (no, code, lines), (no2, name, lines2) in sorted(pairs, key=lambda p: int(p[0][0]) if str(p[0][0]).isdigit() else 0):
        if lines != lines2:
            out.append(f"  {no} (в програмата {no2}): {text(lines)} ≠ {text(lines2)}")
        elif M._operation_code(name) != code:
            only_operation += 1
        else:
            same += 1
    out = [f"Еднакви статии: {same}", f"Различава се само операцията: {only_operation}", f"Различни: {len(out)}"] + out
    out += [f"  {no}: само във файла — {text(lines)}" for no, _c, lines in ours]
    return out + [f"  {no}: само в програмата — {text(lines)}" for no, _c, lines in rest]


# ----------------------------------------------------------------------------- the command
def _build(job, args):
    errors, warnings = job.check()
    waiting, missing = job.open(), [what for what, _q in job.unset() if what]
    if job.fx and job.closing is not None and job.ledger and job.ledger.qty != job.closing:
        errors.append(f"началното салдо + постъпленията − плащанията дават {E.money(job.ledger.qty)} {job.code}, а банката казва "
                      f"{E.money(job.closing)} — липсва операция за {E.money(job.ledger.qty - job.closing)} или салдото е друго")
    if job.st["problems"] or errors or waiting or missing:
        print("Файлът за импорт НЕ е записан:")
        for text in job.st["problems"] + [f"липсва {m}" for m in missing] + errors:
            print(f"  ✗ {text}")
        for note in job.notes:
            if note.startswith("!"):
                print(f"  {note}")
        for status in M.STATUSES:
            some = [op["n"] for op, p in waiting if p["status"] == status]
            if some:
                print(f"  ✗ {status}, без отговор: {_count(len(some), 'операция', 'операции')} — {_numbers(some, 40)}")
        if job.unset() or question_lines(job):
            print("\n".join(["Въпроси:"] + setting_lines(job) + question_lines(job)))
        if job.request():
            print("\n".join(["", "ЗА СПРАВКАТА С ПАРТИДИТЕ (текст за счетоводителя):"] + job.request()))
        return 1
    out = os.path.abspath(args.out or _beside(args.statement[0], "_import.txt"))
    before = job.made_before(out)
    result = job.build()
    with open(out, "wb") as f:
        f.write(result.data)
    read = E.read_import_file(result.data)
    print(f"Файл за импорт — банково извлечение: {out}")
    for d in read["documents"]:
        h = d["header"]
        print(f"  Документ вид {h['doc_type']} № {h['number']} от {h['date']}, папка {job.folder}, {_count(len(d['statements']), 'статия', 'статии')}")
    mine = lambda b: b["account"] == job.account and b["sub"] == job.account_sub
    field = "quantity" if job.fx else "amount"
    totals = {side: sum((b[field] or ZERO for d in read["documents"] for s in d["statements"] for b in s["blocks"]
                         if mine(b) and b["side"] == side), ZERO) for side in "DK"}
    wanted, skipped = job.turnover(), [op for op, p in zip(job.ops, job.postings) if p["skip"]]
    agree = totals == wanted
    unit = f" {job.code}" if job.fx else ""
    print(f"  Сметка {job.bank_text}: Дт {E.money(totals['D'])}{unit}, Кт {E.money(totals['K'])}{unit} — "
          + ("колкото в извлечението" if agree else f"В ИЗВЛЕЧЕНИЕТО са {E.money(wanted['D'])} и {E.money(wanted['K'])}!")
          + (f", без пропуснатите {E.money(sum(op['amount'] for op in skipped))}" if skipped else ""))
    if job.fx:
        euro = {side: sum((b["amount"] for d in read["documents"] for s in d["statements"] for b in s["blocks"]
                           if mine(b) and b["side"] == side), ZERO) for side in "DK"}
        print(f"  В евро: Дт {E.money(euro['D'])} €, Кт {E.money(euro['K'])} € — по курса на БНБ за деня и по средната цена")
        for text in fx_lines(job):
            print(f"  {text}")
    for text in job.totals():
        print(f"  {text}")
    waiting = job.to_connect()
    if waiting:
        print("  Чакат документ или изясняване — липсващият номер е в началото на коментара на статията:")
        print("\n".join(f"    {x}" for x in waiting[:15]) + (f"\n    … и още {len(waiting) - 15} — в таблицата" if len(waiting) > 15 else ""))
    lengths = [len(job.comment(op, p)) for op, p in job.booked]
    print(f"  Коментари: {len(lengths)}, най-дългият {max(lengths)} знака (до {job.limit} остават цели в програмата)")
    problems = read["problems"] + [i.message for i in result.issues]
    print("\n".join(f"  ✗ {x}" for x in problems) if problems else "  Проверка на файла: структурата е наред, всички статии се балансират.")
    if job.fx:
        print(f"  Преоценката на {job.bank_text} и на партидите в {job.code} в края на месеца остава ръчна, в програмата.")
    for text in warnings + before:
        print(f"  ! {text}")
    for text in job.keep(out, args.remember):
        print(f"  {text}")
    print(f"Списък в Excel: {write_workbook(job, args.excel or os.path.splitext(out)[0] + '_partidi.xlsx')}")
    print("  Колоната „Статия“ в него е номерът на статията в документа: ако импортът спре, по нея се намира операцията.")
    print(f"Плъгин scheti {E.plugin_version()}")
    return 0 if agree and not read["problems"] else 1


def _beside(path, ending):
    return os.path.splitext(os.path.abspath(path))[0] + ending


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--version", action="version", version=f"scheti {E.plugin_version()}")
    sub = ap.add_subparsers(dest="command", required=True)
    for name, text in (("read", "какво има в извлечението"), ("match", "кое плащане коя партида закрива"), ("build", "файлът за импорт")):
        p = sub.add_parser(name, help=text)
        p.add_argument("statement", nargs="+", help="извлечението (Excel, CSV, TXT); няколко файла за една сметка — заедно")
        p.add_argument("--columns", help="JSON с колоните, когато заглавията не се познават")
        p.add_argument("--reports", nargs="*", help="справките от Счетоводство Плюс (файлове или папка)")
        p.add_argument("--currency", help="валутата на сметката (GBP, USD…), когато не личи от извлечението или личи грешно")
        if name == "read":
            continue
        p.add_argument("--client", required=True, help="ЕИК на фирмата")
        p.add_argument("--clients", help="папката scheti-clients")
        p.add_argument("--account", help="сметката на банката: 5031, с подсметка — 5042/1")
        p.add_argument("--opening", help="сметка във валута: салдото в началото — ВАЛУТА:ЕВРО, например 12500.00:14980.25")
        p.add_argument("--closing", help="сметка във валута: крайното салдо по банка, във валутата — за проверка, че нищо не липсва")
        p.add_argument("--rates", help="сметка във валута: таблица с курсовете (дата и курс — колко единици валута за 1 евро), "
                                       "когато сайтовете с курсовете не се отварят")
        p.add_argument("--rate-source", choices=["kik", "ecb"], help="курсовете: kik — таблиците на БНБ (по подразбиране), ecb — ЕЦБ")
        p.add_argument("--folder", help="папката на банката (3.00)")
        p.add_argument("--number", help="номер на документа (само цифри; по подразбиране ГГГГММДД)")
        p.add_argument("--unclear", help="сметка за суми без документ и неясни: 489 или 498/3")
        p.add_argument("--rest", choices=["items", "unclear"], help="остатък над фактурите: по другите отворени партиди или по неясни")
        p.add_argument("--answers", nargs="+", help="отговорите на счетоводителя: JSON и/или попълненият въпросник")
        p.add_argument("--excel", help="таблицата (по подразбиране <извлечение>_partidi.xlsx)")
        if name == "match":
            p.add_argument("--questions", help="запиши въпросите в Excel за попълване")
        if name == "build":
            p.add_argument("--out", help="файлът за импорт (.txt)")
            p.add_argument("--remember", action="store_true", help="запомни сметката, папката и сметката за неясни в профила")
    p = sub.add_parser("compare", help="файлът срещу „Счетоводна статия“ от програмата")
    p.add_argument("file")
    p.add_argument("exported")
    args = ap.parse_args(argv)
    try:
        if args.command == "read":
            st = S.read(args.statement, _read_json(args.columns) if args.columns else None, (args.currency or "").upper() or None)
            found, notes = load_reports(args.reports or [], args.statement)
            print("\n".join(S.describe(st) + [x for rep in found for x in R.describe(rep)] + notes + [""] + ask_missing(st, found)))
            return 1 if st["problems"] else 0
        if args.command == "compare":
            print("\n".join(compare(args.file, args.exported)))
            return 0
        if args.number and not args.number.isdigit():
            raise E.InputError(f"номер „{args.number}“: Счетоводство Плюс приема само цифри")
        job = Job(args)
        if args.command == "build":
            return _build(job, args)
        print("\n".join(report(job)))
        print(f"\nСписък в Excel: {write_workbook(job, args.excel or _beside(args.statement[0], '_partidi.xlsx'))}")
        if args.questions:
            n = write_questions(job, args.questions)
            print(f"Въпроси за попълване: {os.path.abspath(args.questions)} — {_count(n, 'въпрос', 'въпроса')}")
        return 0
    except E.InputError as e:
        print(f"Грешка: {e}")
        return 2
    except PermissionError as e:
        print(f"Не мога да запиша {e.filename}: отворен ли е (в Excel)? Затворете го и пуснете пак.")
        return 2


if __name__ == "__main__":
    sys.exit(main())
