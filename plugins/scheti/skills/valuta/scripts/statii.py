#!/usr/bin/env python3
"""statii — a document outside the ДДС дневници, from a table of статии, checked and
written as the import file for Счетоводство Плюс (BMScety V3.0, Windows-1251).

    python statii.py check <статии.json|.xlsx|.csv> --client <ЕИК> [--reports <папка или файлове>]
    python statii.py build <same> --out <file>.txt [--comments]
    python statii.py recipes --client <ЕИК> [--new <име> --title "…"]

The документ is вид 800 „Счетоводна справка / мемориален ордер“ by default — any code
from 100 up (200 a bank statement, 210 one in a currency) is outside the дневници. What
goes into it — production, a revaluation, accruals, depreciation, payroll, corrections —
is the accountant's: a client's own procedure („рецепта“) lives in that client's folder,
scheti-clients/<ЕИК>/recipes/<име>/, with the script that computes the статии; this
script only checks them and writes the file (references/statii-format.md).

The статии: JSON („scheti-entries/1“) or a table — one line a row: Статия, Операция,
Дт/Кт, Сметка, Подсметка, Партида, Количество, Сума, Коментар; or the хронология's way,
a Дт and a Кт side on each row (Дт сметка … Кт сметка … Сума). For a table the document
is given with --type, --number, --date, --folder.

What is checked, against the reports given (the сметкоплан, the хронология, „Аналитични
обороти на сметка“, the „Оборотна ведомост“, the партиди):
  every статия balances, to the cent; amounts have 2 decimals, quantities 3;
  the accounts and sub-accounts are in the сметкоплан; an account kept by партиди has one;
  a line on an account kept in quantities has its quantity;
  after the document no stock or money account (3…, 50…) is below zero, in value or in
  quantity, and nothing is left with a value and no quantity;
  the accounts of --zero (601/1, 7012) end at 0.
The balances before the document are the reports' closing balances: they must end on or
before its date and not contain it yet.

Exit code: 0 done · 1 something would stop the import or a check failed (no file) ·
2 the input cannot be used.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import re
import sys
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clients  # noqa: E402
import reports as R  # noqa: E402
import scheti_engine as E  # noqa: E402
import tables  # noqa: E402
from bank import folder_code, load_reports  # noqa: E402

ZERO = Decimal(0)
CENT = Decimal("0.01")
TABLES = (".xls", ".xlsx", ".csv")
FORMAT = "scheti-entries/1"
RECIPES = "recipes"
COMMENT_LIMIT = 180                      # the program keeps 200 and writes „Универсален импорт. “ in front
KNOWN_TYPES = {E.NOTE_DOC_TYPE: "Счетоводна справка / мемориален ордер", E.BANK_DOC_TYPE: "Банково извлечение",
               E.BANK_FX_DOC_TYPE: "Банково извлечение във валута"}
STOCK = ("3", "50")                      # stock and money: never below zero after the document
SIDES = {"d": "D", "дт": "D", "д": "D", "дебит": "D", "debit": "D", "k": "K", "кт": "K", "к": "K", "кредит": "K",
         "credit": "K"}


def _read_json(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            return json.load(f, parse_float=Decimal)
    except OSError as e:
        raise E.InputError(f"{path}: {e.strerror or e}")
    except json.JSONDecodeError as e:
        raise E.InputError(f"{path}: невалиден JSON ({e.msg}, ред {e.lineno})")


def _place(account, sub):
    return f"{account}/{sub}" if sub else account


def _decimals(d):
    return max(0, -d.as_tuple().exponent) if d is not None and d.is_finite() else 0


def _qty_text(q):
    return E.quantity_text(q) if q is not None else ""


def _dc(v):
    """„Дт 1 234,56“ / „Кт 150,00“ / „0,00“ — a balance."""
    return "0,00" if not v else f"{'Дт' if v > 0 else 'Кт'} {E.money(abs(v))}"


# ----------------------------------------------------------------------------- the input
def _head(rows, limit=40):
    """(row index, {heading: column}) of the first row with „Сметка“, or „Дт сметка“ and „Кт сметка“."""
    for i, r in enumerate(rows[:limit]):
        cols = {}
        for c, v in enumerate(r):
            if isinstance(v, str) and v.strip():
                cols.setdefault(R.fold(v), c)
        if "сметка" in cols or ("дт сметка" in cols and "кт сметка" in cols):
            return i, cols
    return None, None


def _cell(v):
    """A table's number as Excel shows it: 15 significant digits (727668.5399999999 is 727668.54)."""
    if isinstance(v, float) and v == v and v not in (float("inf"), float("-inf")):
        return Decimal(format(v, ".15g"))
    return v


def _table_input(path, args):
    """A table of статии → the JSON form, one document; its fields come from the arguments."""
    try:
        sheets = tables.load(path, args.sheet)
    except tables.TableError as e:
        raise E.InputError(str(e))
    for sh in sheets:
        head, cols = _head(sh.rows)
        if head is None:
            continue

        def col(*names):
            return next((cols[h] for n in names for h in cols if h == n), None)
        journal = col("дт сметка") is not None and col("кт сметка") is not None
        side = col("дт/кт", "дт / кт", "д/к", "страна", "дебит/кредит")
        if not journal and side is None:
            continue
        no, op, comment = col("статия", "№ статия", "статия №"), col("операция", "код операция"), col("коментар")
        amount = col("сума", "сума eur", "сума €", "стойност")
        if amount is None:
            raise E.InputError(f"{os.path.basename(path)}: няма колона „Сума“")
        sides = ({"D": (col("дт сметка"), col("дт подсметка"), col("дт партида"), col("дт количество", "дт к-во")),
                  "K": (col("кт сметка"), col("кт подсметка"), col("кт партида"), col("кт количество", "кт к-во"))} if journal else
                 {None: (col("сметка"), col("подсметка"), col("партида"), col("количество", "к-во"))})
        statements, current, last_no = [], None, None
        for i, r in enumerate(sh.rows[head + 1:], start=head + 2):
            cell = lambda c: _cell(r[c]) if c is not None and c < len(r) else None
            if not any(cell(c) not in (None, "") for cs in sides.values() for c in cs[:1]) and cell(amount) in (None, ""):
                continue
            n = R.code(cell(no))
            if current is None or (n and n != last_no):
                current = {"no": n, "operation": "", "comment": "", "lines": [], "row": i}
                statements.append(current)
                last_no = n or last_no
            current["operation"] = current["operation"] or R.code(cell(op))
            current["comment"] = current["comment"] or R._text(cell(comment))
            for s, (a, sub, item, q) in sides.items():
                if R.code(cell(a)):
                    current["lines"].append({"side": s or cell(side), "account": cell(a), "sub": cell(sub), "item": cell(item),
                                             "qty": cell(q), "amount": cell(amount), "row": i})
        if not statements:
            raise E.InputError(f"{os.path.basename(path)}: под заглавията няма нито една статия")
        return {"format": FORMAT, "document": {}, "statements": statements, "source": f"{os.path.basename(path)}, лист „{sh.name}“"}
    raise E.InputError(f"{os.path.basename(path)}: не намирам таблица със статии — колони Сметка, Дт/Кт и Сума, или Дт сметка, "
                       "Кт сметка и Сума")


def load_input(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".json":
        data = _read_json(path)
        if not isinstance(data, dict):
            raise E.InputError(f"{path}: очаква се обект {{\"documents\": [...]}}")
        return data
    if ext in TABLES:
        return None
    raise E.InputError(f"{path}: очаква се .json, .xlsx, .xls или .csv")


class Job:
    """The статии of one file with the client's reports: what they book and what the checks say."""

    def __init__(self, args):
        self.args = args
        data = load_input(args.input)
        if data is None:
            data = _table_input(args.input, args)
        self.data = data
        company = data.get("company") or {}
        self.eik = clients.eik_of(args.client or company.get("eik") or "")
        self.root = os.path.abspath(args.clients) if args.clients else clients.find_root(args.input, os.getcwd())
        self.home = os.path.join(self.root, self.eik)
        self.profile = _read_json(os.path.join(self.home, clients.PROFILE)) if os.path.exists(os.path.join(self.home, clients.PROFILE)) else {}
        self.history = clients.load_history(self.root, self.eik, exclude_file=getattr(args, "out", None))
        self.reports, self.notes = load_reports(args.reports or [], [args.input])
        self.journal = next((r for r in self.reports if r["kind"] == "journal"), None)
        self.recipe = str(data.get("recipe") or args.recipe or "")
        self.parameters = data.get("parameters") or {}
        checks = data.get("checks") or {}
        self.errors, self.warnings, self.remarks, self.passed = [], [], [], []
        self.zero = list(dict.fromkeys([str(z) for z in checks.get("zero") or []] + list(args.zero or [])))
        self.declared = [str(q) for q in checks.get("quantitative") or []]
        self.given = {}
        for b in args.balance or []:
            if "=" not in b:
                raise E.InputError(f"--balance {b}: пишете го сметка=салдо, например 601/1=-150.00 или 3031/5=12.34:10")
        for key, value in list((checks.get("balances") or {}).items()) + [tuple(b.split("=", 1)) for b in args.balance or []]:
            self.given[tuple((str(key).strip().split("/", 1) + [""])[:2])] = self._balance(key, value)
        self.company = company
        self.documents = self._documents(data)
        if not self.documents:
            raise E.InputError("няма нито един документ със статии")
        self.first = min(d["date"] for d in self.documents if d["date"]) if any(d["date"] for d in self.documents) else None
        self._chart()
        self._quantitative()
        self.check()

    # ------------------------------------------------------------------------- reading
    @staticmethod
    def _balance(key, value):
        """(value, quantity or None) of „-150.00“, „-150.00:0“ or {"eur": …, "qty": …}."""
        if isinstance(value, dict):
            v, q = value.get("eur", value.get("amount")), value.get("qty")
        else:
            v, _, q = str(value).partition(":")
        try:
            return E.to_decimal(v, f"салдо на {key}") or ZERO, E.to_decimal(q, f"количество на {key}") if q not in (None, "") else None
        except E.InputError as e:
            raise E.InputError(f"салдото на {key}: „{value}“ — очаква се сума, или сума:количество ({e})")

    def _documents(self, data):
        raw = data.get("documents")
        if raw is None:
            raw = [dict(data.get("document") or {}, statements=data.get("statements") or [])]
        if not isinstance(raw, list):
            raise E.InputError("„documents“ трябва да е списък")
        if len(raw) > 1 and self.args.number:
            raise E.InputError("--number е за файл с един документ: при няколко номерът е в самия документ")
        return [self._document(d, i) for i, d in enumerate(raw, start=1)]

    def _document(self, d, seq):
        a, where = self.args, f"документ {seq}"
        doc = {"seq": seq, "where": where}
        doc["doc_type"] = R.code(a.type or d.get("doc_type") or d.get("type") or E.NOTE_DOC_TYPE)
        if not E.outside_diaries(doc["doc_type"]):
            self.errors.append(f"{where}: вид {doc['doc_type']} е документ с ред в дневника по ДДС — тук са само видовете от 100 "
                               "нагоре (800 мемориален ордер); фактурите и протоколите са в prihodi, razhodi, protokoli")
        elif doc["doc_type"] not in KNOWN_TYPES:
            self.warnings.append(f"{where}: вид {doc['doc_type']} — проверете, че програмата има такъв вид документ")
        doc["date"] = self._date(a.date or d.get("date"), f"{where}: дата")
        doc["accounting_date"] = self._date(a.accounting_date or d.get("accounting_date"), f"{where}: счетоводна дата") or doc["date"]
        folder = a.folder if a.folder is not None else d.get("folder")
        doc["folder"] = ""
        if folder in (None, ""):
            self.errors.append(f"{where}: липсва папката (--folder или „folder“) — номерът ѝ в Счетоводство Плюс")
        else:
            try:
                doc["folder"] = folder_code(folder)
            except E.InputError as e:
                self.errors.append(f"{where}: {e}")
        partner = d.get("partner") or {}
        doc["vat"] = R.code(partner.get("id") or self.company.get("vat") or (self.profile.get("company") or {}).get("vat")
                            or self._own()[0] or "BG" + self.eik)
        doc["name"] = R._text(partner.get("name") or self.company.get("name") or self._own()[1])
        if not doc["name"]:
            self.errors.append(f"{where}: липсва името на фирмата за документа („company“: {{\"name\": …}}, или хронологията)")
        doc["number"] = R.code(a.number or d.get("number"))
        doc["proposed"] = not doc["number"]
        if doc["number"] and (not doc["number"].isdigit() or len(doc["number"]) > 10):
            self.errors.append(f"{where}: № „{doc['number']}“ — номерът на документа е само цифри, до 10")
        doc["statements"] = []
        for n, st in enumerate(d.get("statements") or [], start=1):
            doc["statements"].append(self._statement(st, f"{where}, статия {n}"))
        if not doc["statements"]:
            self.errors.append(f"{where}: няма статии")
        return doc

    def _date(self, value, what):
        if value in (None, ""):
            if what.endswith(": дата"):
                self.errors.append(f"{what}та липсва (--date или „date“)")
            return None
        try:
            return E.to_date(value, what)
        except E.InputError as e:
            self.errors.append(str(e))
            return None

    def _statement(self, st, where):
        if "row" in st:
            where = f"{where} (ред {st['row']})"
        lines = list(st.get("lines") or [])
        lines += [dict(l, side="D") for l in st.get("debit") or []] + [dict(l, side="K") for l in st.get("credit") or []]
        out = {"where": where, "operation": R.code(st.get("operation")), "comment": E.one_line(str(st.get("comment") or "")),
               "lines": [self._line(l, f"{where}, ред {i}" if "row" not in l else f"{where.split(' (ред')[0]} (ред {l['row']})")
                         for i, l in enumerate(lines, start=1)]}
        out["lines"] = [l for l in out["lines"] if l]
        if not out["operation"]:
            self.errors.append(f"{where}: липсва операцията (кодът ѝ от програмата, например 701)")
        sides = {l["side"] for l in out["lines"]}
        if sides != {"D", "K"}:
            self.errors.append(f"{where}: трябва поне един ред по Дт и един по Кт")
        debit = sum((l["amount"] for l in out["lines"] if l["side"] == "D"), ZERO)
        credit = sum((l["amount"] for l in out["lines"] if l["side"] == "K"), ZERO)
        out["debit"], out["credit"] = debit, credit
        if debit != credit:
            self.errors.append(f"{where}: не се балансира — Дт {E.money(debit)}, Кт {E.money(credit)}, разлика {E.money(debit - credit)}")
        if len(out["comment"]) > COMMENT_LIMIT:
            self.warnings.append(f"{where}: коментарът е {len(out['comment'])} знака — във файла влизат първите {COMMENT_LIMIT}")
        return out

    def _line(self, l, where):
        side = SIDES.get(str(l.get("side") or "").strip().lower().rstrip("."))
        if side is None:
            self.errors.append(f"{where}: страна „{l.get('side')}“ — Дт или Кт")
            return None
        account, sub, item = R.code(l.get("account")), R.code(l.get("sub")), R.code(l.get("item"))
        if not re.fullmatch(r"\d{3,6}", account):
            self.errors.append(f"{where}: сметка „{account}“ — очакват се 3 до 6 цифри")
            return None
        try:
            amount = E.to_decimal(l.get("amount"), f"{where}: сума")
            qty = E.to_decimal(l.get("qty"), f"{where}: количество")
        except E.InputError as e:
            self.errors.append(str(e))
            return None
        if amount is None:
            self.errors.append(f"{where}: {_place(account, sub)} без сума")
            return None
        if _decimals(amount) > 2:
            self.errors.append(f"{where}: сумата {amount} е с повече от 2 знака след запетаята — закръглете я в изчислението, "
                               "иначе статията не се балансира в програмата")
        if qty is not None and _decimals(qty) > 3:
            self.errors.append(f"{where}: количеството {qty} е с повече от 3 знака след запетаята — програмата пази 3")
        if amount == 0 and not qty:
            self.warnings.append(f"{where}: {_place(account, sub)} — ред без сума и без количество, не се записва")
            return None
        if qty and amount and (qty > 0) != (amount > 0):
            self.warnings.append(f"{where}: {_place(account, sub)} — сумата и количеството са с различни знаци")
        return {"side": side, "account": account, "sub": sub, "item": item, "amount": amount.quantize(CENT) if _decimals(amount) <= 2 else amount,
                "qty": qty if qty else None, "value_only": bool(l.get("value_only")), "where": where}

    def _own(self):
        """(the firm's VAT number, its name) from the хронология's documents in its own name, else the client's records."""
        if not hasattr(self, "_own_cache"):
            vat, name = "", ""
            for e in reversed((self.journal or {"entries": []})["entries"]):
                if E.outside_diaries(e["type"]) and self.eik in e["partner_id"] and e["partner"]:
                    vat, name = e["partner_id"], e["partner"]
                    break
            names = clients.client_names(self.root, self.eik, history=self.history, profile=self.profile)
            firms = [r["firm"] for r in self.reports if r.get("firm")]
            self._own_cache = (vat, name or (names + firms + [""])[0])
        return self._own_cache

    # ------------------------------------------------------------------------- what the reports say
    def _chart(self):
        chart = next((r for r in self.reports if r["kind"] == "chart" and r["accounts"]), None)
        self.chart_from = chart["file"] if chart else ""
        self.accounts = set(chart["accounts"]) if chart else (clients.load_chart(self.root, self.eik) or set())
        if self.accounts and not chart:
            self.chart_from = "сметкопланът, запазен за клиента"
        self.subs = chart["subs"] if chart else {}
        self.names = {}
        for a, n in (chart["accounts"] if chart else {}).items():
            self.names[(a, "")] = n
        for a, subs in self.subs.items():
            for s, n in subs.items():
                self.names[(a, s)] = n
        for rep in self.reports:
            if rep["kind"] == "turnover":
                self.names.setdefault((rep["account"], ""), rep["name"])
                for s in rep["subs"].values():
                    self.names.setdefault((rep["account"], s["code"]), s["name"])
        self.items = {}                                            # (account, sub) → the item codes open in a report
        self.by_items, self.plain, self.whole = set(), set(), set()
        for rep in self.reports:
            if rep["kind"] == "items":
                for s, sub in rep["subs"].items():
                    self.items[(rep["account"], s)] = {it["code"] for it in sub["items"]}
                    self.names.setdefault((rep["account"], s), sub["name"])
        for e in (self.journal or {"entries": []})["entries"]:
            for l in e["lines"]:
                self.names.setdefault((l["account"], l["sub"]), l["sub_name"] or l["name"])
                if l["item"]:
                    self.by_items.add(l["account"])
                else:
                    self.plain.add((l["account"], l["sub"]))
                if not l["sub"]:
                    self.whole.add(l["account"])

    def _quantitative(self):
        """Which accounts and sub-accounts are kept in quantities: the „Цена:“ rows of the reports, the хронология's
        quantities, what the статии declare. self.counted: (account, sub) and (account, None) for a whole account."""
        self.counted, self.uncounted = set(), set()
        for rep in self.reports:
            if rep["kind"] == "turnover":
                with_qty = [s["code"] for s in rep["subs"].values() if s["qty"] is not None]
                if with_qty:
                    self.counted.add((rep["account"], None))
                    self.counted.update((rep["account"], s) for s in with_qty)
                elif rep["subs"]:
                    self.uncounted.add(rep["account"])
            elif rep["kind"] == "items":
                for s, sub in rep["subs"].items():
                    if sub.get("quantity"):
                        self.counted.add((rep["account"], s))
        for e in (self.journal or {"entries": []})["entries"]:
            for l in e["lines"]:
                if l["qty"]:
                    self.counted.update({(l["account"], l["sub"]), (l["account"], None)})
        for q in self.declared:
            a, _, s = q.partition("/")
            self.counted.add((a, s or None))

    def is_counted(self, account, sub):
        return (account, sub) in self.counted or (account, None) in self.counted

    # ------------------------------------------------------------------------- the checks
    def lines(self):
        for d in self.documents:
            for st in d["statements"]:
                for l in st["lines"]:
                    yield d, st, l

    def check(self):
        self._numbers()
        self._accounts()
        self._quantities()
        self._balances()
        self._comments()

    def _numbers(self):
        taken = {}
        for e in (self.journal or {"entries": []})["entries"]:
            if E.outside_diaries(e["type"]) and e["number"]:
                taken.setdefault((e["type"], e["number"].lstrip("0")), e)
        for h in self.history:
            if h.get("kind") == "entries":
                for t, n in zip(h.get("doc_types") or [], h.get("numbers") or []):
                    taken.setdefault((t, n.lstrip("0")), {"date": None, "file": h.get("file")})
        used = set()
        for d in self.documents:
            if d["proposed"] and d["date"]:
                n = 1
                while (d["doc_type"], f"{d['date']:%Y%m%d}{n:02d}") in taken or f"{d['date']:%Y%m%d}{n:02d}" in used:
                    n += 1
                d["number"] = f"{d['date']:%Y%m%d}{n:02d}"
                self.remarks.append(f"{d['where']}: № {d['number']} е предложен — ГГГГММДД на датата и пореден номер"
                                    + (", първият свободен в хронологията и в направените файлове" if n > 1 else "")
                                    + "; ако документите от този вид се номерират другояче, дайте --number")
            elif d["number"]:
                before = taken.get((d["doc_type"], d["number"].lstrip("0")))
                if before:
                    when = f" от {E.fmt_date(before['date'])}" if before.get("date") else f" (файл {before.get('file')})"
                    self.warnings.append(f"{d['where']}: вид {d['doc_type']} № {d['number']} вече го има{when} — проверете, "
                                         "че не е същият документ, импортиран втори път")
            if d["number"] in used:
                self.errors.append(f"{d['where']}: № {d['number']} е и на друг документ в този файл")
            used.add(d["number"])

    def _accounts(self):
        found = {}
        for d, st, l in self.lines():
            a, s, where = l["account"], l["sub"], _place(l["account"], l["sub"])
            msg = None
            if self.accounts and a not in self.accounts:
                msg = ("error", f"сметка {a} я няма в сметкоплана")
            elif s and self.subs.get(a) and s not in self.subs[a]:
                msg = ("error", f"подсметка {where} я няма в сметкоплана — открийте я преди импорта и изнесете сметкоплана пак")
            elif not s and self.subs.get(a) and a not in self.whole:
                msg = ("error", f"сметка {a} има подсметки — посочете коя")
            elif l["item"][:1] in ("$", "#"):
                msg = ("warning", f"{where}: нова партида — с документ вид {d['doc_type']} не е пробвано; импортирайте първо в копие на фирмата")
            elif a in self.by_items and not l["item"] and (a, s) not in self.plain:
                msg = ("error", f"{where} се води по партиди — без партида импортът спира с „Нулева партида“")
            elif l["item"] and (a, s) in self.items and l["item"] not in self.items[(a, s)]:
                msg = ("error", f"партида {l['item']} на {where} я няма в справката с отворените партиди")
            if msg:
                found.setdefault(msg, []).append(st["where"])
        for (kind, text), wheres in found.items():
            where = "; ".join(dict.fromkeys(w.split(" (ред")[0] for w in wheres))
            (self.errors if kind == "error" else self.warnings).append(f"{text} ({_short(where)})")

    def _quantities(self):
        missing, extra = {}, {}
        for d, st, l in self.lines():
            key = (l["account"], l["sub"])
            if l["qty"] is None and l["amount"] and self.is_counted(*key) and not l["value_only"]:
                missing.setdefault(key, []).append(st["where"])
            elif l["qty"] is not None and l["account"] in self.uncounted and not self.is_counted(*key):
                extra.setdefault(key, []).append(st["where"])
        for key, wheres in missing.items():
            self.warnings.append(f"{_place(*key)}: ред без количество, а сметката се води с количества — ако е само стойност "
                                 f"(отстъпка, корекция), така е; иначе дайте количеството ({_short('; '.join(dict.fromkeys(wheres)))})")
        for key, wheres in extra.items():
            self.warnings.append(f"{_place(*key)}: ред с количество, а справката я показва без количества — проверете "
                                 f"({_short('; '.join(dict.fromkeys(wheres)))})")

    def _sources(self, kind):
        """{account: report}: the newest report of this kind for each account that ends on or before the document."""
        out = {}
        for rep in self.reports:
            if rep["kind"] != kind:
                continue
            if not rep.get("end") or not self.first:
                continue
            if rep["end"] > self.first:
                self.remarks.append(f"{rep['file']}: справката е до {E.fmt_date(rep['end'])}, след датата на документа "
                                    f"({E.fmt_date(self.first)}) — не е ползвана за салдата преди него")
                continue
            for account in ([rep["account"]] if kind == "turnover" else list(rep["accounts"])):
                if account and (account not in out or out[account]["end"] < rep["end"]):
                    out[account] = rep
        return out

    def _balances(self):
        """self.rows: [{account, sub, name, before (value, qty) or None, source, D, K, qD, qK, after}] — every place the
        document books on, and the other sub-accounts of an account to end at 0; then the stock and zero checks."""
        moves = {}
        for d, st, l in self.lines():
            m = moves.setdefault((l["account"], l["sub"]), {"D": ZERO, "K": ZERO, "qD": ZERO, "qK": ZERO})
            m[l["side"]] += l["amount"]
            m["q" + l["side"]] += l["qty"] or ZERO
        aov, trial, used = self._sources("turnover"), self._sources("trial"), set()
        zero_accounts = {z.split("/")[0] for z in self.zero if "/" not in z}
        places = list(moves)
        for a in zero_accounts:
            if a in aov:
                places += [(a, s) for s in aov[a]["subs"] if (a, s) not in moves]
        self.rows = []
        for a, s in sorted(dict.fromkeys(places), key=lambda k: (k[0], _sort_code(k[1]))):
            m = moves.get((a, s), {"D": ZERO, "K": ZERO, "qD": ZERO, "qK": ZERO})
            before, source = None, ""
            if (a, s) in self.given:
                before, source = self.given[(a, s)], "дадено"
            elif a in aov and s:
                rep = aov[a]
                sub = rep["subs"].get(s)
                counted = any(x["qty"] is not None for x in rep["subs"].values())
                before = (sub["closing"], sub["qty"]["closing"] if sub["qty"] else None) if sub else (ZERO, ZERO if counted else None)
                source, used = f"{rep['file']} до {E.fmt_date(rep['end'])}", used | {rep["file"]}
            elif a in aov and not s:
                rep = aov[a]
                before = (sum((x["closing"] for x in rep["subs"].values()), ZERO), None)
                source, used = f"{rep['file']} до {E.fmt_date(rep['end'])}", used | {rep["file"]}
            elif a in trial and not s:
                rep = trial[a]
                before, source = (rep["accounts"][a]["closing"], None), f"{rep['file']} до {E.fmt_date(rep['end'])}"
                used |= {rep["file"]}
            row = {"account": a, "sub": s, "name": self.names.get((a, s), ""), "before": before, "source": source, **m,
                   "counted": self.is_counted(a, s)}
            if before is not None:
                q = before[1]                                      # None: the report gives no quantity
                row["after"] = (before[0] + m["D"] - m["K"], q + m["qD"] - m["qK"] if q is not None else None)
            else:
                row["after"] = None
            self.rows.append(row)
        for a in sorted({a for a, _s in moves} - set(aov)):            # a whole account from the „Оборотна ведомост“
            if a in trial and any(s for x, s in moves if x == a):
                rep = trial[a]
                d = sum((m["D"] for (x, _s), m in moves.items() if x == a), ZERO)
                k = sum((m["K"] for (x, _s), m in moves.items() if x == a), ZERO)
                before = (rep["accounts"][a]["closing"], None)
                self.rows.append({"account": a, "sub": "", "name": self.names.get((a, ""), ""), "before": before,
                                  "source": f"{rep['file']} до {E.fmt_date(rep['end'])} (цялата сметка)", "D": d, "K": k,
                                  "qD": ZERO, "qK": ZERO, "counted": False, "after": (before[0] + d - k, None), "whole": True})
                used |= {rep["file"]}
        for rep in self.reports:
            if rep["file"] in used and rep["end"] and self.first and (self.first - rep["end"]).days > 1:
                self.remarks.append(f"{rep['file']}: салдата са към {E.fmt_date(rep['end'])} — движенията от "
                                    f"{E.fmt_date(rep['end'] + _dt.timedelta(days=1))} до {E.fmt_date(self.first - _dt.timedelta(days=1))} "
                                    "не са в проверката; ако има такива, дайте справката до деня преди документа")
        self._stock()
        self._zero()

    def _stock(self):
        unknown, seen, before = {}, {}, len(self.errors)
        for r in self.rows:
            if not r["account"].startswith(STOCK):
                continue
            where = f"{_place(r['account'], r['sub'])}{' ' + r['name'] if r['name'] else ''}"
            if r["after"] is None:
                if r["K"] or r["qK"]:
                    unknown.setdefault(r["account"], []).append(r["sub"] or r["account"])
                continue
            value, qty = r["after"]
            seen.setdefault(r["account"], []).append(r["sub"])
            if qty is not None and qty < 0:
                self.errors.append(f"{where}: след документа количеството е {E.quantity_text(qty)} — отрицателна наличност")
            if value < 0:
                self.errors.append(f"{where}: след документа салдото е {_dc(value)} — запас или пари не може да са с кредитно салдо")
            elif qty is not None and qty == 0 and value != 0:
                self.warnings.append(f"{where}: количеството става 0, а остава стойност {E.money(value)} — когато се изписва "
                                     "всичко, се взема цялото салдо")
            elif qty is not None and qty > 0 and value == 0:
                self.warnings.append(f"{where}: остава количество {E.quantity_text(qty)} без стойност")
        if seen and len(self.errors) == before:
            self.passed.append("след документа нищо не става отрицателно: " + ", ".join(
                f"{a} ({_count(len(subs), 'подсметка', 'подсметки')})" if any(subs) else a for a, subs in seen.items()))
        for a, subs in unknown.items():
            self.warnings.append(f"{a}: не знам наличността преди документа ({_count(len(subs), 'подсметка', 'подсметки')}) — не е "
                                 f"проверено дали не става отрицателна; дайте „Аналитични обороти на сметка {a}“ с количествата "
                                 "до деня преди документа")

    def _zero(self):
        done = []
        for z in self.zero:
            a, _, s = z.partition("/")
            rows = [r for r in self.rows if r["account"] == a and (r["sub"] == s or not s)]
            if not s and any(r.get("whole") for r in rows):          # only the „Оборотна ведомост“: the whole account
                rows = [r for r in rows if r.get("whole")]
            if not rows:
                self.warnings.append(f"--zero {z}: документът не пипа {z}")
                continue
            if any(r["after"] is None for r in rows):
                self.errors.append(f"{z} трябва да приключи на 0, а не знам салдото преди документа — дайте „Аналитични обороти на "
                                   f"сметка {a}“ до деня преди документа, или --balance {z}=<салдо>")
                continue
            left = [(r, r["after"]) for r in rows if r["after"][0] != 0 or (r["after"][1] or 0) != 0]
            if not left:
                done.append(z)
            for r, (value, qty) in left:
                self.errors.append(f"{_place(r['account'], r['sub'])} {r['name']}".rstrip() + f" трябва да приключи на 0, а остава "
                                   f"{_dc(value)}" + (f", количество {E.quantity_text(qty)}" if qty else ""))
        if done:
            self.passed.append(f"{', '.join(done)} приключва{'т' if len(done) > 1 else ''} на 0")

    def _comments(self):
        with_comment = sum(1 for d in self.documents for st in d["statements"] if st["comment"])
        self.write_comments = {d["seq"]: bool(self.args.comments) or d["doc_type"] in E.BANK_DOC_TYPES for d in self.documents}
        if with_comment and not all(self.write_comments.values()):
            self.remarks.append(f"коментарите ({with_comment}) са само в прегледа: при вид 800 редът с коментар още не е пробван "
                                "(В-37). С --comments влизат във файла — за проба в копие на фирмата")
        elif with_comment and any(self.write_comments[d["seq"]] for d in self.documents if d["doc_type"] not in E.BANK_DOC_TYPES):
            self.remarks.append("коментарите влизат във файла (--comments): импортирайте първо в копие на фирмата и вижте дали в "
                                "дневниците по ДДС не се появява празен ред (В-37)")

    # ------------------------------------------------------------------------- the file
    def build(self):
        result, rows = E.BuildResult("entries"), []
        for d in self.documents:
            rows.append("|".join([str(d["seq"]), d["doc_type"], d["number"], E.fmt_date(d["date"]), E.pipe_safe(d["vat"]),
                                  E.fmt_date(d["accounting_date"]), d["folder"], E.pipe_safe(E.one_line(d["name"]))]) + "|")
            for i, st in enumerate(d["statements"], start=1):
                blocks = [E._Block(l["side"], l["account"], l["sub"], l["item"], l["amount"],
                                   E.fmt_quantity(l["qty"]) if l["qty"] is not None else "").render()
                          for l in sorted(st["lines"], key=lambda l: l["side"])]
                rows.append(f"{d['seq']}|{i}|{st['operation']}|" + "|".join(blocks) + "|")
                if st["comment"] and self.write_comments[d["seq"]]:
                    rows.append(f"{d['seq']}|{i}|STTV|0|{E.pipe_safe(st['comment'][:COMMENT_LIMIT])}")
            result.written += 1
        E._write_file(result, E.HEADER_V3, self.eik, rows)
        return result

    def read_back(self, result):
        """What the written file says, against the статии: every account's turnover and quantity."""
        parsed = E.read_import_file(result.data)
        problems = list(parsed["problems"])
        got = E.turnover(parsed["documents"])
        want = {}
        for _d, _st, l in self.lines():
            t = want.setdefault(l["account"], {"D": ZERO, "K": ZERO, "qD": ZERO, "qK": ZERO})
            t[l["side"]] += l["amount"]
            t["q" + l["side"]] += l["qty"] or ZERO
        for a in sorted(set(got) | set(want)):
            g, w = got.get(a, {}), want.get(a, {})
            if any((g.get(k) or ZERO) != (w.get(k) or ZERO) for k in ("D", "K", "qD", "qK")):
                problems.append(f"сметка {a}: във файла {E.turnover_text(a, g)}, в статиите {E.turnover_text(a, w)}")
        return parsed, problems


def _sort_code(code):
    return (0, int(code), "") if code.isdigit() else (1, 0, code)


def _count(n, one, many):
    return f"{n} {one if n == 1 else many}"


def _short(text, most=160):
    return text if len(text) <= most else text[:most].rsplit(";", 1)[0] + " …"


# ----------------------------------------------------------------------------- text
def statement_text(st, i):
    """„3. 601: Дт 601/1 4 500,00 / Кт 3021 3 750,00, 3023 750,00“ — the subs of one account folded together."""
    parts = []
    for side in ("D", "K"):
        groups = {}
        for l in st["lines"]:
            if l["side"] == side:
                g = groups.setdefault(l["account"], {"subs": [], "amount": ZERO, "qty": ZERO})
                g["subs"].append(l["sub"])
                g["amount"] += l["amount"]
                g["qty"] += l["qty"] or ZERO
        text = []
        for a, g in groups.items():
            subs = [s for s in g["subs"] if s]
            name = _place(a, subs[0]) if len(subs) == 1 and len(g["subs"]) == 1 else (
                f"{a} ({_count(len(subs), 'подсметка', 'подсметки')}" + (f", к-во {E.quantity_text(g['qty'])}" if g["qty"] else "") + ")"
                if subs else a)
            if len(subs) == 1 and g["qty"]:
                name += f" (к-во {E.quantity_text(g['qty'])})"
            text.append(f"{name} {E.money(g['amount'])}")
        parts.append(("Дт " if side == "D" else "Кт ") + ", ".join(text))
    return f"  {i}. {st['operation'] or '?'}: {' / '.join(parts)}" + (f" — {st['comment'][:60]}" if st["comment"] else "")


def report(job, most=40):
    out = []
    for d in job.documents:
        title = KNOWN_TYPES.get(d["doc_type"], "")
        out.append(f"Документ вид {d['doc_type']}{' „' + title + '“' if title else ''} № {d['number'] or '?'} от "
                   f"{E.fmt_date(d['date']) if d['date'] else '?'}"
                   + (f" (счетоводна дата {E.fmt_date(d['accounting_date'])})" if d["accounting_date"] and d["accounting_date"] != d["date"] else "")
                   + f", папка {d['folder'] or '?'}, контрагент {d['name'] or '?'} ({d['vat']})")
        total = sum((st["debit"] for st in d["statements"]), ZERO)
        out.append(f"  {_count(len(d['statements']), 'статия', 'статии')}, Дт = Кт {E.money(total)}")
        out += [statement_text(st, i) for i, st in enumerate(d["statements"], start=1)]
    if job.recipe or job.parameters:
        out.append("")
        out.append(f"Рецепта: {job.recipe}" if job.recipe else "Параметри:")
        for k, v in _parameters(job.parameters):
            out.append(f"  {k}: {v}")
    if job.reports:
        out.append("")
        out.append("Справки:")
        for rep in job.reports:
            out += ["  " + x for x in R.describe(rep)[:1]]
    rows = [r for r in job.rows if r["before"] is not None]
    if rows:
        out.append("")
        out.append("Салда преди → след документа:")
        for r in rows[:most]:
            out.append(f"  {_place(r['account'], r['sub'])} {r['name'][:40]}".rstrip() + f": {_dc(r['before'][0])}"
                       + (f" (к-во {_qty_text(r['before'][1])})" if r["before"][1] is not None else "")
                       + f" → {_dc(r['after'][0])}" + (f" (к-во {_qty_text(r['after'][1])})" if r["after"][1] is not None else ""))
        if len(rows) > most:
            out.append(f"  … и още {len(rows) - most} — в прегледа, лист „Салда“")
    blind = sorted({r["account"] for r in job.rows if r["before"] is None})
    if blind:
        out.append(f"  Без справка за салдото: {', '.join(blind)}")
    out.append("")
    if job.errors:
        out.append("Спира файла:")
        out += [f"  ✗ {e}" for e in job.errors]
    if job.warnings:
        out.append("Проверете:")
        out += [f"  ! {w}" for w in job.warnings]
    if job.remarks or job.notes:
        out.append("Бележки:")
        out += [f"  · {r}" for r in job.remarks + [n.lstrip("! ") for n in job.notes]]
    passed = ["всяка статия се балансира"] if not any("не се балансира" in e for e in job.errors) else []
    if job.accounts and not any("сметкоплана" in e for e in job.errors):
        passed.append(f"сметките и подсметките са в сметкоплана ({job.chart_from})")
    elif not job.accounts:
        out.append("  · сметкопланът не е даден — сметките не са проверени")
    passed += job.passed
    if passed:
        out.append("Наред:")
        out += [f"  ✓ {p}" for p in passed]
    return "\n".join(out)


def _parameters(params):
    if isinstance(params, dict):
        return [(str(k), v if not isinstance(v, (dict, list)) else json.dumps(v, ensure_ascii=False, default=str)) for k, v in params.items()]
    return [(str(p[0]), p[1] if len(p) > 1 else "") for p in params if isinstance(p, (list, tuple)) and p]


def write_workbook(job, path, parsed=None):
    import xlsx_writer as X
    wb = X.Workbook()
    title, bold = wb.style(bold=True, size=14), wb.style(bold=True)
    head = wb.style(bold=True, fill="D9E1F2", wrap=True, valign="top", border_bottom=True)
    money, qty, wrap = wb.style(num_fmt="#,##0.00"), wb.style(num_fmt="#,##0.###"), wb.style(wrap=True, valign="top")
    red, yellow = wb.style(fill="F8CBAD", wrap=True, valign="top"), wb.style(fill="FFF2CC", wrap=True, valign="top")
    price = wb.style(num_fmt="#,##0.0000000")

    ws = wb.add_sheet("Обобщение")
    ws.append([f"Документи извън дневниците — {job.documents[0]['name'] or job.eik}"], style=title)
    for d in job.documents:
        ws.append([f"Вид {d['doc_type']} № {d['number']} от {E.fmt_date(d['date']) if d['date'] else '?'}, папка {d['folder']}, "
                   f"{_count(len(d['statements']), 'статия', 'статии')}, Дт = Кт {E.money(sum((st['debit'] for st in d['statements']), ZERO))}"])
    if job.recipe:
        ws.append([f"Рецепта: {job.recipe} (scheti-clients/{job.eik}/{RECIPES}/{job.recipe})"])
    params = _parameters(job.parameters)
    if params:
        ws.append([])
        ws.append(["Параметри", "Стойност"], style=head)
        for k, v in params:
            ws.append([k, v], styles=[wrap, wrap])
    for name, lines, style in (("Спира файла", job.errors, red), ("Проверете", job.warnings, yellow),
                               ("Бележки", job.remarks + [n.lstrip("! ") for n in job.notes], wrap)):
        if lines:
            ws.append([])
            ws.append([name], style=bold)
            for line in lines:
                row = ws.append([line], style=style)
                ws.merge(row, 1, row, 6)
                ws.heights[row] = 15 * (1 + len(line) // 110)
    ws.widths.update({1: 40, 2: 40, 3: 14, 4: 14, 5: 14, 6: 14})

    ws = wb.add_sheet("Статии")
    columns = (("Док. №", 12), ("Статия", 7), ("Операция", 9), ("Дт/Кт", 6), ("Сметка", 8), ("Подсметка", 10), ("Име", 36),
               ("Партида", 9), ("Количество", 12), ("Сума", 14), ("Цена", 13), ("Коментар", 50))
    ws.append([c for c, _w in columns], style=head)
    for d in job.documents:
        for i, st in enumerate(d["statements"], start=1):
            for j, l in enumerate(sorted(st["lines"], key=lambda l: l["side"])):
                unit = (l["amount"] / l["qty"]).quantize(Decimal("0.0000001")) if l["qty"] else None
                ws.append([d["number"], i, st["operation"], "Дт" if l["side"] == "D" else "Кт", l["account"], l["sub"] or None,
                           job.names.get((l["account"], l["sub"]), ""), l["item"] or None, l["qty"], l["amount"], unit,
                           st["comment"] if j == 0 else None],
                          styles=[None] * 8 + [qty, money, price, wrap])
            ws.append([None, None, None, None, None, None, f"Статия {i}: Дт = Кт", None, None, st["debit"]], styles=[None] * 9 + [money])
    for c, (_n, w) in enumerate(columns, start=1):
        ws.widths[c] = w
    ws.freeze = "A2"

    ws = wb.add_sheet("Салда")
    columns = (("Сметка", 8), ("Подсметка", 10), ("Име", 36), ("Преди", 15), ("К-во преди", 12), ("Дт", 15), ("К-во Дт", 12),
               ("Кт", 15), ("К-во Кт", 12), ("След", 15), ("К-во след", 12), ("Цена след", 13), ("Откъде е салдото", 40))
    ws.append([c for c, _w in columns], style=head)
    for r in job.rows:
        before, after = r["before"] or (None, None), r["after"] or (None, None)
        unit = (after[0] / after[1]).quantize(Decimal("0.0000001")) if after[1] else None
        bad = after[0] is not None and r["account"].startswith(STOCK) and (after[0] < 0 or (after[1] is not None and after[1] < 0))
        style = red if bad else None
        ws.append([r["account"], r["sub"] or None, r["name"], before[0], before[1], r["D"], r["qD"] or None, r["K"], r["qK"] or None,
                   after[0], after[1], unit, r["source"] or "няма справка"],
                  styles=[style, style, style, money, qty, money, qty, money, qty, money, qty, price, wrap])
    for c, (_n, w) in enumerate(columns, start=1):
        ws.widths[c] = w
    ws.freeze = "A2"
    wb.save(path)
    return path


# ----------------------------------------------------------------------------- recipes
RECIPE_TEMPLATE = """# {title}

Рецепта на клиента {eik} за умението statii. Пази се само тук, в папката на
клиента, на компютъра на счетоводителя.

## Какво прави

(Кой документ, кога — например всеки месец, с датата на последния му ден —
и защо.)

## Справки от Счетоводство Плюс

- (Коя справка, за коя сметка, за кой период, с количества ли.)

## Параметри на месеца — питат се всеки път

| параметър | какво значи | последно |
|---|---|---|

## Документ

- вид 800, № ГГГГММДД01, дата …, папка …, контрагент — самата фирма
- статии: (по ред — Дт / Кт, операция, откъде е сумата)

## Изчисление

`calc.py` в тази папка чете справките и параметрите на месеца
(`params-ГГГГ-ММ.json`) и пише `statii-ГГГГ-ММ.json` за `statii.py build`.

## Проверки

(`--zero …`, сметки, които не могат да станат отрицателни, какво да се сравни.)

## Месеци

| месец | параметри | файл | какво каза счетоводителят |
|---|---|---|---|
"""


def recipes(args):
    eik = clients.eik_of(args.client)
    root = os.path.abspath(args.clients) if args.clients else clients.find_root(os.getcwd())
    home = os.path.join(root, eik, RECIPES)
    if args.new:
        name = args.new.strip()
        if not re.fullmatch(r"[\w-]{2,40}", name):
            raise E.InputError(f"„{name}“: името на рецептата е една дума — букви, цифри, „-“ или „_“")
        folder = os.path.join(home, name)
        if os.path.exists(folder):
            raise E.InputError(f"рецептата „{name}“ вече я има: {folder}")
        os.makedirs(folder)
        with open(os.path.join(folder, "recipe.md"), "w", encoding="utf-8") as f:
            f.write(RECIPE_TEMPLATE.format(title=args.title or name, eik=eik))
        print(f"Рецептата е създадена: {os.path.join(folder, 'recipe.md')}")
        return 0
    found = sorted(n for n in os.listdir(home) if os.path.isdir(os.path.join(home, n))) if os.path.isdir(home) else []
    if not found:
        print(f"Клиентът {eik} няма рецепти ({home}).")
        return 0
    history = clients.load_history(root, eik)
    print(f"Рецепти на клиента {eik} ({home}):")
    for n in found:
        folder = os.path.join(home, n)
        heading = ""
        try:
            with open(os.path.join(folder, "recipe.md"), encoding="utf-8") as f:
                heading = next((line[2:].strip() for line in f if line.startswith("# ")), "")
        except OSError:
            heading = "(няма recipe.md)"
        last = next((h for h in reversed(history) if h.get("kind") == "entries" and h.get("recipe") == n), None)
        files = ", ".join(sorted(x for x in os.listdir(folder) if not x.startswith(".")))
        print(f"  {n} — {heading}" + (f"; последно: {last.get('file')} ({str(last.get('at', ''))[:10]})" if last else "; не е ползвана"))
        print(f"    файлове: {files}")
    return 0


# ----------------------------------------------------------------------------- main
def _beside(path, ending):
    return os.path.splitext(os.path.abspath(path))[0] + ending


def _run(job, args, write):
    review = args.review or _beside(args.out if write and args.out else args.input, "_pregled.xlsx")
    if not write or job.errors:
        print(report(job))
        write_workbook(job, review)
        print(f"\nПрегледът: {review}")
        if write and job.errors:
            print("Файлът за импорт НЕ е записан: първо оправете редовете под „Спира файла“.")
        return 1 if job.errors else 0
    result = job.build()
    parsed, problems = job.read_back(result)
    if problems:
        print(report(job))
        print("\nФайлът НЕ е записан — прочетен обратно, не е като статиите:")
        print("\n".join(f"  ✗ {p}" for p in problems))
        return 1
    with open(args.out, "wb") as f:
        f.write(result.data)
    write_workbook(job, review, parsed)
    print(report(job))
    print(f"\nФайлът за импорт: {os.path.abspath(args.out)} ({len(result.data)} байта, Windows-1251)")
    print(f"Прегледът: {review}")
    print("Прочетен обратно: всяка статия се балансира, оборотите по сметки са като в статиите.")
    for issue in result.issues:
        print(f"  ! {issue.message}")
    clients.record(job.root, job.eik, {
        "at": _dt.datetime.now().isoformat(timespec="seconds"), "kind": "entries", "file": os.path.basename(args.out),
        "file_path": os.path.abspath(args.out), "source": os.path.basename(args.input), "name": job.documents[0]["name"],
        "documents": len(job.documents), "period": [E.fmt_date(min(d["date"] for d in job.documents)),
                                                    E.fmt_date(max(d["date"] for d in job.documents))],
        "prod_totals": {}, "pok_totals": {}, "unusual": [], "profile": bool(job.profile), "plugin": E.plugin_version(),
        "accounts": [list(x) for x in dict.fromkeys((l["account"], l["sub"], l["side"]) for _d, _s, l in job.lines())],
        "doc_types": [d["doc_type"] for d in job.documents], "numbers": [d["number"] for d in job.documents],
        "recipe": job.recipe, "parameters": dict(_parameters(job.parameters)) if job.parameters else {}})
    print(f"Записано в историята на клиента ({job.eik}).")
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(description="Документ извън дневниците (вид 800 и други от 100 нагоре) от таблица със статии "
                                            "→ файл за импорт в Счетоводство Плюс, с проверки.")
    sub = p.add_subparsers(dest="command", required=True)
    for name, text in (("check", "провери статиите и направи прегледа, без файл"), ("build", "провери и запиши файла за импорт")):
        c = sub.add_parser(name, help=text)
        c.add_argument("input", help="статиите: .json (scheti-entries/1) или таблица .xlsx / .xls / .csv")
        c.add_argument("--client", help="ЕИК на фирмата (иначе company.eik от JSON-а)")
        c.add_argument("--clients", help="папката scheti-clients")
        c.add_argument("--reports", nargs="*", help="справките: папка или файлове (сметкоплан, хронология, аналитични обороти, "
                                                    "оборотна ведомост, партиди)")
        c.add_argument("--type", help="вид на документа (800 по подразбиране)")
        c.add_argument("--number", help="№ на документа (иначе ГГГГММДД01 на датата)")
        c.add_argument("--date", help="дата на документа")
        c.add_argument("--accounting-date", help="счетоводна дата, ако е друга")
        c.add_argument("--folder", help="папка (номерът ѝ в програмата)")
        c.add_argument("--sheet", help="листът на таблицата")
        c.add_argument("--zero", nargs="*", help="сметки, които трябва да приключат на 0 след документа: 601/1, 7012")
        c.add_argument("--balance", nargs="*", help="салдо преди документа, когато справката го няма: 601/1=-150.00 или "
                                                    "3031/5=12.34:10 (сума:количество; Кт с минус)")
        c.add_argument("--recipe", help="рецептата, от която са статиите (за историята)")
        c.add_argument("--review", help="къде да е прегледът (.xlsx)")
        if name == "build":
            c.add_argument("--out", required=True, help="файлът за импорт (.txt)")
            c.add_argument("--comments", action="store_true", help="коментарите на статиите — и във файла (при вид 800 за проба, В-37)")
    r = sub.add_parser("recipes", help="рецептите на клиента; --new създава нова")
    r.add_argument("--client", required=True)
    r.add_argument("--clients")
    r.add_argument("--new", help="име на новата рецепта (една дума)")
    r.add_argument("--title", help="заглавие на новата рецепта")
    args = p.parse_args(argv)
    try:
        if args.command == "recipes":
            return recipes(args)
        if not hasattr(args, "comments"):
            args.comments = False
        job = Job(args)
        return _run(job, args, args.command == "build")
    except E.InputError as e:
        print(f"Грешка: {e}", file=sys.stderr)
        return 2
    except PermissionError as e:
        print(f"Не мога да запиша {e.filename}: отворен ли е (в Excel)? Затворете го и пуснете пак.")
        return 2


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
