#!/usr/bin/env python3
"""bank_statement — a bank's statement (Excel, CSV, TXT) as a list of operations.

    read(paths, columns=None)  →  {operations, accounts (the IBANs), files: [{file, header_row,
                                   fields, operations, opening, closing, currency, …}], start, end,
                                   until, total_in, total_out, problems, notes}

start and end are the period the bank writes, until is the last day the statement covers:
that end, else the month's last day once the month is over, else the last operation's.

The columns are found by their headings, whatever the bank calls them: a date
and an amount with a direction (Дт/Кт), or two amount columns, or an amount with
a sign. When a bank's headings are not known, `columns` says which is which —
{"header_row": 5, "columns": {"value_date": "A", "debit": "D", "credit": "E",
"name": "F", "basis": "G"}} — and is kept in the client's profile (bank.accounts).

An operation: {n, date, incoming, amount, currency, name, iban, card, basis, kind, ref,
period, person, balance, source: {file, row}}, oldest first. `incoming` is the bank's
Кт: money that came in. Everything a bank writes into one long text (УниКредит's
transfers in currency) is taken apart into name, basis and IBAN. A card payment has no
IBAN: its name is the merchant from the text, `card` the merchant's letters alone.

comment(op) is the text for „Коментар“ of the statement in Счетоводство Плюс.
"""
from __future__ import annotations

import datetime as _dt
import os
import re
import sys
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import reports  # noqa: E402
import scheti_engine as E  # noqa: E402
import tables  # noqa: E402

ZERO = Decimal(0)
COMMENT_LIMIT = 180                     # the program keeps 200 characters; its „Универсален импорт. “ takes 20
NUMBER_WIDTH = 10                       # an invoice number in the program: „0000001260“
BASIS_ROOM = 40                         # what the basis keeps before the zeros of the missing documents get room

# Every heading known for a field, folded (reports.fold: small letters, Latin look-alikes as Cyrillic).
HEADINGS = {
    "value_date": ("вальор", "value date", "дата вальор", "дата на вальор"),
    "date": ("дата на плащане", "дата на осчетоводяване", "счетоводна дата", "дата на операцията", "дата на операция",
             "дата/час", "дата на трансакция", "дата на транзакция", "дата", "booking date", "transaction date", "date"),
    "ref": ("референция", "реф", "референтен номер", "номер на операция", "reference", "идентификатор на операцията"),
    "debit": ("дебит", "оборот дебит", "дебитен оборот", "обороти дебит", "дт", "дт оборот", "изходящи", "плащания",
              "сума дебит", "дебит сума", "debit", "изтеглено", "разход"),
    "credit": ("кредит", "оборот кредит", "кредитен оборот", "обороти кредит", "кт", "кт оборот", "входящи", "постъпления",
               "сума кредит", "кредит сума", "credit", "внесено", "приход"),
    "amount": ("сума във валута на сметката", "сума по сметката", "сума", "amount", "сума на операцията", "сума на превода"),
    "direction": ("тип", "дт/кт", "дебит/кредит", "д/к", "дб/кр", "d/c", "dt/ct", "debit/credit", "знак", "посока"),
    "currency": ("валута", "валута на сметката", "currency"),
    "name_in": ("наредител", "име на наредител", "име на наредителя", "платец", "ordering customer"),
    "name_out": ("бенефициент", "получател", "име на бенефициент", "име на получател", "име на получателя", "beneficiary"),
    "name": ("контрагент", "име на контрагент", "име на контрагента", "наредител/получател", "получател/наредител",
             "наредител / получател", "получател / наредител", "кореспондент", "насрещна страна", "counterparty",
             "наредител/бенефициент", "бенефициент/наредител"),
    "iban_in": ("iban наредител", "iban на наредителя", "сметка на наредителя", "сметка наредител"),
    "iban_out": ("iban бенефициент", "iban на бенефициента", "iban получател", "iban на получателя",
                 "сметка на получателя", "сметка бенефициент"),
    "iban": ("iban на контрагента", "iban контрагент", "сметка на контрагента", "сметка контрагент",
             "кореспондираща сметка", "насрещна сметка", "iban"),
    "basis": ("основание за плащане", "основание", "основание за превода", "основание на плащането", "payment details",
              "details", "remittance information"),
    "more": ("още пояснения", "пояснения", "допълнително основание", "още основание", "основание 2", "допълнителни пояснения",
             "още обяснения"),
    "kind": ("описание на операцията", "вид операция", "вид на операцията", "тип операция", "тип на операцията",
             "вид плащане", "описание", "операция", "transaction type", "description"),
    "balance": ("салдо", "наличност", "салдо след операцията", "крайно салдо", "balance", "разполагаемост"),
    "rate": ("обменен курс", "курс", "exchange rate"),
    "person": ("задължено лице", "име на задълженото лице"),
    "period_start": ("начална дата", "период от", "от дата"),
    "period_end": ("крайна дата", "период до", "до дата"),
    "original": ("сума във валута на операцията", "сума във валутата на операцията", "сума в оригиналната валута",
                 "оригинална сума", "original amount"),
    "account_name": ("сметка",),                 # УниКредит: the account's own name, its currency at the end („… GBP“)
}
EXACT_ONLY = {"account_name"}                    # „Сметка на наредителя“ is no account name
FIELD_TITLES = {
    "value_date": "вальор", "date": "дата", "ref": "референция", "debit": "дебит", "credit": "кредит", "amount": "сума",
    "direction": "Дт/Кт", "currency": "валута", "name_in": "наредител", "name_out": "получател", "name": "контрагент",
    "iban_in": "IBAN наредител", "iban_out": "IBAN получател", "iban": "IBAN", "basis": "основание", "more": "пояснения",
    "kind": "вид операция", "balance": "салдо", "rate": "курс", "person": "задължено лице", "period_start": "период от",
    "period_end": "период до", "original": "сума във валутата на операцията", "account_name": "сметка"}
EURO = "EUR"
CURRENCIES = ("EUR", "BGN", "USD", "GBP", "CHF", "RON", "TRY", "PLN", "CZK", "HUF", "SEK", "NOK", "DKK", "JPY", "CNY",
              "CAD", "AUD", "AED", "UAH", "RSD", "MKD")
_CODES = "|".join(CURRENCIES)
_AT_END = re.compile(rf"\b({_CODES})\s*$")                                    # „Фирма ООД GBP“
_NAMED = re.compile(rf"(?<![\d.,])(\d+(?:[.,]\d{{1,2}})?)\s?({_CODES})\b")       # „209101.01 GBP“
_RATE_TEXT = re.compile(rf"(\d+(?:[.,]\d+)?)\s*({_CODES})\s*/\s*({_CODES})")  # „0.816411 EUR / GBP“
_DEAL = re.compile(r"Deal\s*Rate\s*:?\s*(\d+(?:[.,]\d+)?)", re.I)               # УниКредит: „FXS-FX,1234567,Deal Rate:0.8600“
_SYNONYMS = {"ЕВРО": "EUR", "€": "EUR", "EURO": "EUR", "ЛВ": "BGN", "ЛВ.": "BGN", "ЛЕВА": "BGN", "BGL": "BGN"}


def currency_code(text):
    """The ISO code of a currency as a bank or an accountant writes it („евро“, „€“, „gbp“), or ""."""
    t = clean(text).upper()
    return _SYNONYMS.get(t, t if t in CURRENCIES else "")
IBAN = re.compile(r"\b([A-Z]{2}\d{2}(?: ?[A-Z0-9]){11,30})\b")
_TOTALS = re.compile(r"\b(общо|всичко|итого|оборот|салдо|total)\b", re.I)


def clean(value):
    """Text as one line; „-“ and blanks are nothing."""
    s = " ".join(str(value).replace("\xa0", " ").split()) if value is not None else ""
    return "" if s in ("-", "—", "N/A") else s


def valid_iban(text):
    """The IBAN without spaces when its check digits are right, else ""."""
    s = re.sub(r"\s", "", str(text or "")).upper()
    if not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{11,30}", s):
        return ""
    return s if int("".join(str(int(ch, 36)) for ch in s[4:] + s[:4])) % 97 == 1 else ""


def find_iban(text):
    """The first valid IBAN in a text (it may be written with spaces, or run into the next word)."""
    for m in IBAN.finditer(str(text or "").upper()):
        s = re.sub(r"\s", "", m.group(1))
        for end in range(len(s), 14, -1):
            if valid_iban(s[:end]):
                return s[:end]
    return ""


# ----------------------------------------------------------------------------- the columns
_FOLDED = {field: [reports.fold(n) for n in names] for field, names in HEADINGS.items()}


def _fields_of(row):
    """{field: column} for a row of headings: a heading equal to a known one first, then one that starts with it."""
    heads = [(c, reports.fold(clean(v))) for c, v in enumerate(row) if isinstance(v, str) and clean(v)]
    found, used = {}, set()
    for exact in (True, False):
        for field, names in _FOLDED.items():
            if field in found or not exact and field in EXACT_ONLY:
                continue
            for name in names:
                hit = next((c for c, h in heads if c not in used and
                            (h == name if exact else len(name) > 3 and h.startswith(name))), None)
                if hit is not None:
                    found[field] = hit
                    used.add(hit)
                    break
    return found


def _usable(fields):
    return ("value_date" in fields or "date" in fields) and \
        ("amount" in fields or "debit" in fields and "credit" in fields)


def find_columns(rows):
    """(row of the headings, {field: column}) or (None, {}): the row with the most known
    headings. A heading split over two rows („Обороти“ above „Дебит | Кредит“) is joined."""
    best = (None, {})
    for i, row in enumerate(rows[:60]):
        fields = _fields_of(row)
        if i and not _usable(fields) and fields:
            above = rows[i - 1]
            joined = [v if clean(v) else (above[c] if c < len(above) else None)
                      for c, v in enumerate(list(row) + [None] * max(0, len(above) - len(row)))]
            fields = _fields_of(joined)
        if _usable(fields) and len(fields) > len(best[1]):
            best = (i, fields)
    return best


def _given_columns(columns):
    """The same from a column map: {"header_row", "columns": {field: letter}}."""
    out = {}
    for field, letters in (columns.get("columns") or {}).items():
        if field not in HEADINGS:
            raise E.InputError(f"колони на извлечението: „{field}“ не е поле ({', '.join(HEADINGS)})")
        c = tables.col_index(str(letters))
        if c is None:
            raise E.InputError(f"колони на извлечението: „{letters}“ не е буква на колона")
        out[field] = c
    if not _usable(out):
        raise E.InputError("колони на извлечението: нужни са дата и сума (сума с Дт/Кт или със знак, или дебит и кредит)")
    return int(columns.get("header_row") or 0) - 1, out


# ----------------------------------------------------------------------------- the operations
_IN = re.compile(r"^(\+|кт|кред|cr|вход|постъп|получен|in)")
_OUT = re.compile(r"^(-|дт|деб|d|изход|плащ|издаден|out)")


def _is_incoming(text):
    s = clean(text).lower()
    if s in ("к", "c", "k", "с"):
        return True
    if s == "д":
        return False
    return True if _IN.match(s) else False if _OUT.match(s) else None


def _amount(value):
    try:
        return E.to_decimal(value, "сума")
    except E.InputError:
        return None


def _date(value):
    try:
        return E.to_date(value, "дата")
    except E.InputError:
        return None


# УниКредит: a transfer in currency has no name and basis of its own, one text holds them all.
_AZV = re.compile(r"^AZV-(?P<name>[^,]*),\s*(?P<basis>.*?)\s*,\s*GPP Ref\.?:\s*(?P<ref>[^,]*),(?P<rest>.*?)(?:,\s*/(?P<kind>.*))?$", re.S)


# УниКредит: a card payment has the merchant in its text, „… авт.код:123456-NORDWIND* TEAM PLAN/TEST CITY/…“.
_CARD = re.compile(r"авт\.?\s?код:?\s*\w+\s*-\s*(?P<merchant>[^/]+)/", re.I)
_COLLECTS = re.compile(r"^(paypal|pp|sumup|sq|stripe|mypos|zettle|viva|iz)\b", re.I)      # takes the money for the one after „*“


def _take_apart(op):
    m = _AZV.match(op["kind"])
    if m and not op["name"] and not op["basis"]:
        op["name"], op["basis"] = clean(m.group("name")), clean(m.group("basis"))
        op["iban"] = op["iban"] or find_iban(m.group("rest"))
        op["kind"] = clean(m.group("kind")) or "Превод във валута"
    m = None if op["name"] or op["iban"] else _CARD.search(f"{op['basis']} {op['kind']}")
    if m:
        first, _, second = (clean(x) for x in m.group("merchant").partition("*"))
        op["name"] = second if second and _COLLECTS.match(first) else first
        op["card"] = re.sub(r"[\W\d_]", "", op["name"]).upper()


def _join(basis, more):
    """Basis and what is written beside it. A bank cuts the basis at 70 characters and goes on
    in the next cell: such a piece is joined without a space."""
    if not more or more in basis:
        return basis
    if not basis or basis in more:
        return more
    cut = len(basis) >= 69 and more[:1].isalnum()
    return basis + ("" if cut else " ") + more


def _period(text):
    """(start, end) of „от 01.10.2026 до 31.10.2026“ in a text, or (None, None)."""
    m = re.search(r"(\d{1,2}[./-]\d{1,2}[./-]\d{4})\D{1,12}(\d{1,2}[./-]\d{1,2}[./-]\d{4})", text or "")
    return (_date(m.group(1)), _date(m.group(2))) if m else (None, None)


def read_sheet(sheet, columns=None, name=""):
    """The operations of one sheet, in the file's order, with what stands around them."""
    rows = sheet.rows
    head, fields = _given_columns(columns) if columns else find_columns(rows)
    if head is None:
        return None
    out = {"operations": [], "fields": fields, "header_row": head + 1, "iban": "", "currency": "", "start": None,
           "end": None, "opening": None, "closing": None, "skipped": [], "signs": {}, "own": {}}

    def cell(row, field):
        c = fields.get(field)
        return row[c] if c is not None and c < len(row) else None
    for i, row in enumerate(rows):
        line = " ".join(clean(v) for v in row if clean(v))
        if i > head:
            date = _date(cell(row, "value_date")) or _date(cell(row, "date"))
            amount, incoming = _signed(cell, row)
            if date and amount:
                op = {"date": date, "incoming": incoming, "amount": abs(amount), "source": {"file": name, "row": i + 1}}
                side = "_in" if incoming else "_out"
                op["name"] = clean(cell(row, "name" + side)) if "name" + side in fields else clean(cell(row, "name"))
                op["iban"] = valid_iban(cell(row, "iban" + side) if "iban" + side in fields else cell(row, "iban"))
                op["card"] = ""
                op["basis"] = _join(clean(cell(row, "basis")), clean(cell(row, "more")))
                for f in ("kind", "ref", "currency", "person"):
                    op[f] = clean(cell(row, f))
                start, end = _date(cell(row, "period_start")), _date(cell(row, "period_end"))
                if not end:
                    start, end = _period(clean(cell(row, "more")) or op["basis"])
                op["period"] = (start, end) if end else None
                op["balance"] = _amount(cell(row, "balance"))
                if incoming is None:
                    out["skipped"].append((i + 1, "не се вижда дали е дебит или кредит"))
                    continue
                _currency_signs(op, cell(row, "account_name"), cell(row, "original"), cell(row, "rate"), out["signs"])
                _take_apart(op)                                    # after: it drops „209101.01 GBP“ from the text
                if not op["iban"]:
                    op["iban"] = find_iban(op["basis"])
                if "iban_in" in fields and "iban_out" in fields:   # our side of a transfer is our account
                    own = valid_iban(cell(row, "iban_out" if incoming else "iban_in"))
                    if own:
                        out["own"][own] = out["own"].get(own, 0) + 1
                out["operations"].append(op)
                continue
            if out["operations"] and not date and not amount and not _TOTALS.search(line):
                extra = clean(cell(row, "basis")) or clean(cell(row, "more"))
                if extra:                                          # the basis goes on on the next row
                    last = out["operations"][-1]
                    last["basis"] = _join(last["basis"], extra)
                    continue
        if not line:
            continue
        # outside the operations: the account, the period, the balances
        if not out["iban"]:
            out["iban"] = find_iban(line)
        low = line.lower()
        number = next((a for a in (_amount(v) for v in reversed(row) if not isinstance(v, _dt.date)) if a is not None), None)
        if re.search(r"начално салдо|салдо в началото|opening balance", low) and out["opening"] is None:
            out["opening"] = number
        elif re.search(r"крайно салдо|салдо в края|closing balance", low) and i != head:
            out["closing"] = number
        if out["end"] is None and re.search(r"период|от\b.*\bдо\b|from\b.*\bto\b", low):
            out["start"], out["end"] = _period(line)
        m = re.search(r"\b(EUR|BGN|USD|GBP|CHF|RON|TRY)\b", line)
        if m and i <= head and not out["currency"]:
            out["currency"] = m.group(1)
    if not out["iban"] and len(out["own"]) == 1:
        out["iban"] = next(iter(out["own"]))
    return out


def _currency_signs(op, account, original, rate, signs):
    """What a row says of the account's currency, into signs {code: [why]}; the operation gets „original“ —
    (amount, currency) when it was in another currency (a payment in euro into an account in pounds), with the
    bank's rate: account currency for one of it — and „deal_rate“ (a currency sold: account currency for one euro)."""
    add = lambda code, why: signs.setdefault(code, []).append(why)
    m = _AT_END.search(clean(account))
    if m:
        add(m.group(1), f"колоната „Сметка“: „{clean(account)}“")
    text = f"{op['kind']} {op['basis']}"
    for amount, code in _NAMED.findall(text):
        if _amount(amount) == op["amount"]:                        # the bank names the amount itself, in its currency
            add(code, f"„{amount} {code}“ в операцията")
    op["original"], op["bank_rate"] = None, None
    paid, m = _amount(original), _RATE_TEXT.search(clean(rate))
    if paid and m:
        r, first, second = _amount(m.group(1)), m.group(2), m.group(3)
        for theirs, ours in ((first, second), (second, first)):    # which way the bank wrote it: the amounts say
            if r and abs(abs(paid) * r - op["amount"]) <= Decimal("0.011"):
                op["original"], op["bank_rate"] = (abs(paid), theirs), r
                add(ours, f"курсът „{clean(rate)}“")
                break
            if r and abs(op["amount"] * r - abs(paid)) <= Decimal("0.011"):
                op["original"], op["bank_rate"] = (abs(paid), theirs), (1 / r).quantize(Decimal("0.0000001"))
                add(ours, f"курсът „{clean(rate)}“")
                break
    m = _DEAL.search(text)
    op["deal_rate"] = _amount(m.group(1)) if m else None


def _signed(cell, row):
    """(amount, incoming) of a row: from the two columns, from the direction, or from the sign."""
    debit, credit = _amount(cell(row, "debit")), _amount(cell(row, "credit"))
    if debit or credit:
        if debit and credit:
            return credit - debit, credit > debit
        return (credit, credit > 0) if credit else (debit, debit < 0)
    amount = _amount(cell(row, "amount"))
    if not amount:
        return None, None
    incoming = _is_incoming(cell(row, "direction"))
    if incoming is None and cell(row, "direction") is None:
        return amount, amount > 0
    return amount, incoming


def _balances(ops, newest_first):
    """Does the balance after each operation follow from the one before? (agree, checked)"""
    chain = list(reversed(ops)) if newest_first else ops
    agree = checked = 0
    for a, b in zip(chain, chain[1:]):
        if a["balance"] is None or b["balance"] is None:
            continue
        checked += 1
        agree += a["balance"] + (b["amount"] if b["incoming"] else -b["amount"]) == b["balance"]
    return agree, checked


def read(paths, columns=None, currency=None):
    """One or more statement files of one bank account as a single list, oldest first. `currency`: the account's
    currency as the accountant says it (else it is read from the file: a currency column, the lines above the table,
    the account's name, the amounts the bank names with their currency, the rate of a payment in another currency)."""
    result = {"operations": [], "accounts": [], "files": [], "start": None, "end": None, "problems": [], "notes": []}
    signs = {}
    seen, twice = {}, 0
    for no, path in enumerate([paths] if isinstance(paths, str) else paths):
        name = os.path.basename(path)
        try:
            sheets = tables.load(path)
        except tables.TableError as e:
            raise E.InputError(f"{name}: {e}")
        parts = [p for p in (read_sheet(s, columns, name) for s in sheets) if p and p["operations"]]
        if not parts:
            raise E.InputError(f"{name}: не намирам колоните на извлечението (дата, сума, Дт/Кт). Вижте файла с "
                               "inspect_input.py и посочете колоните (references/bank-statements.md, „Друга банка“)")
        part = max(parts, key=lambda p: len(p["operations"]))
        part["iban"] = part["iban"] or find_iban(name)             # „BG… - 01.11.2026 - 23.11.2026.xls“
        if not part["end"]:
            part["start"], part["end"] = _period(name)
        ops = part["operations"]
        newest_first = ops[0]["date"] > ops[-1]["date"]
        agree, checked = _balances(ops, newest_first)
        if checked and agree < checked:
            result["problems"].append(f"{name}: салдото след операцията не излиза при {checked - agree} от {checked} "
                                      "реда — колоните или посоката (Дт/Кт) може да са сбъркани")
        elif checked:
            result["notes"].append(f"{name}: салдото излиза след всяка операция ({checked} проверени)")
        elif part["opening"] is None or part["closing"] is None:
            result["notes"].append(f"{name}: няма салдо, по което да проверя прочетеното — сверете двата оборота с банката")
        came, went = _sums(ops)
        if part["opening"] is not None and part["closing"] is not None:
            if part["opening"] + came - went != part["closing"]:
                result["problems"].append(
                    f"{name}: начално салдо {E.money(part['opening'])} + {E.money(came)} − {E.money(went)} не дава "
                    f"крайното {E.money(part['closing'])} — липсват редове или колоните са сбъркани")
            else:
                result["notes"].append(f"{name}: от началното до крайното салдо излиза")
        for row, why in part["skipped"]:
            result["problems"].append(f"{name}, ред {row}: {why}")
        for code, why in part["signs"].items():
            signs.setdefault(code, []).extend(f"{name}: {w}" for w in why)
        if part["currency"]:
            signs.setdefault(part["currency"], []).insert(0, f"{name}: над таблицата")
        if newest_first:
            ops = ops[::-1]
        for op in ops:
            key = (op["ref"], op["date"], op["amount"], op["incoming"], op["basis"], op["name"])
            other = seen.setdefault(key, (no, name))
            if other[0] != no:
                if op["ref"]:
                    result["notes"].append(f"{name}, ред {op['source']['row']}: същата операция е и в {other[1]} — взета е веднъж")
                    continue
                twice += 1
            result["operations"].append(op)
        if part["iban"] and part["iban"] not in result["accounts"]:
            result["accounts"].append(part["iban"])
        result["files"].append({"file": name, "sheet_rows": len(sheets[0].rows), "header_row": part["header_row"],
                                "fields": {f: tables.col_letter(c) for f, c in part["fields"].items()},
                                "operations": len(part["operations"]), "opening": part["opening"],
                                "closing": part["closing"], "currency": part["currency"], "newest_first": newest_first})
        for k, pick in (("start", min), ("end", max)):
            if part[k]:
                result[k] = pick(result[k], part[k]) if result[k] else part[k]
    result["operations"].sort(key=lambda op: op["date"])          # stable: the bank's order within a day
    for n, op in enumerate(result["operations"], start=1):
        op["n"] = n
    if twice:
        result["problems"].append(f"{twice} операции са еднакви в два от файловете, а банката не дава референция, по която да "
                                  "се познае дали са едни и същи — дайте файлове, които не се застъпват")
    if not result["operations"]:
        raise E.InputError("в извлечението няма операции")
    last = result["operations"][-1]["date"]
    month = (last.replace(day=28) + _dt.timedelta(days=4)).replace(day=1) - _dt.timedelta(days=1)
    result["until"] = max(last, result["end"]) if result["end"] else month if month < _dt.date.today() else last
    if len(result["accounts"]) > 1:
        result["problems"].append("файловете са за различни сметки: " + ", ".join(result["accounts"]) +
                                  " — за всяка банкова сметка се прави отделен файл за импорт")
    for op in result["operations"]:
        code = currency_code(op["currency"])
        if code:
            signs.setdefault(code, []).append(f"колоната „валута“: „{op['currency']}“")
    result["currency"], result["currency_signs"] = _account_currency(signs, currency, result["problems"])
    result["total_in"], result["total_out"] = _sums(result["operations"])
    return result


def _account_currency(signs, given, problems):
    """(the account's currency, why so): what the accountant said, else what the file shows; euro when nothing in it
    names another currency. Signs of two currencies stop the work until the accountant says which — pounds must
    never be booked as euro."""
    said = currency_code(given) if given else ""
    if given and not said:
        raise E.InputError(f"валута „{given}“: не я познавам ({', '.join(CURRENCIES)})")
    seen = {code: why for code, why in signs.items() if code}
    if said:
        other = {c: w for c, w in seen.items() if c != said}
        if other:
            problems.append(f"казано е, че сметката е в {said}, а извлечението показва {', '.join(other)} ("
                            + "; ".join(w[0] for w in other.values()) + ") — проверете файла")
        return said, ["казано от счетоводителя"]
    if len(seen) > 1:
        problems.append("не личи в каква валута е сметката: " + "; ".join(f"{c} — {w[0]}" for c, w in seen.items())
                        + " — кажете валутата (--currency)")
        return "", [w[0] for w in seen.values()]
    if seen:
        code, why = next(iter(seen.items()))
        if code == "BGN":
            problems.append("сметка в лева: от 2026 г. сметките са в евро — за извлечение отпреди 2026 г. това умение не е готово")
        return code, list(dict.fromkeys(why))[:3]
    return EURO, []


def _sums(ops):
    return (sum((op["amount"] for op in ops if op["incoming"]), ZERO),
            sum((op["amount"] for op in ops if not op["incoming"]), ZERO))


def describe(st):
    """What was read, for the conversation."""
    ops = st["operations"]
    out = [f"Извлечение: {', '.join(f['file'] for f in st['files'])}",
           f"  Сметка: {', '.join(st['accounts']) or 'IBAN не е намерен във файла'}"
           + (f", валута {st['currency']} ({'; '.join(st['currency_signs'])})" if st.get("currency") and st["currency"] != EURO else
              "" if st.get("currency") else ", валутата не личи"),
           f"  {len(ops)} операции, {E.fmt_date(ops[0]['date'])}–{E.fmt_date(ops[-1]['date'])}"]
    for title, incoming, total in (("Постъпления", True, st["total_in"]), ("Плащания", False, st["total_out"])):
        out.append(f"  {title}: {sum(1 for op in ops if op['incoming'] is incoming)} за {E.money(total)}")
    for f in st["files"]:
        out.append(f"  Колони в {f['file']} (заглавия на ред {f['header_row']}): "
                   + ", ".join(f"{FIELD_TITLES[k]} = {c}" for k, c in f["fields"].items()))
    kinds = {}
    for op in ops:
        k = kinds.setdefault((op["incoming"], op["kind"] or "(без вид)"), [0, ZERO])
        k[0] += 1
        k[1] += op["amount"]
    out.append("  По вид операция:")
    for (incoming, kind), (n, total) in sorted(kinds.items(), key=lambda kv: (not kv[0][0], -kv[1][0]))[:20]:
        out.append(f"    {'+' if incoming else '−'} {kind[:60]}: {n} за {E.money(total)}")
    out += [f"  {n}" for n in st["notes"]]
    out += [f"  ✗ {p}" for p in st["problems"]]
    return out


# ----------------------------------------------------------------------------- the comment
_KIND_WORDS = (("BLINK", "BLINK"), ("незабав", "незабавен"), ("SEPA", "SEPA"), ("вътр", "вътрешнобанков"),
               ("валута", "валутен"), ("междубанк", "междубанков"), ("ПОС", "ПОС"), ("карт", "карта"), ("АТМ", "АТМ"))


def short_kind(kind):
    """The bank's words for the kind of transfer, in one: „Получен превод SEPA в ЕИП“ → „SEPA“, „Получен превод“ → ""."""
    low = kind.lower()
    if re.fullmatch(r"(получен|издаден|входящ|изходящ|изх\.?|вх\.?|кредитен|нареден)\w*( кредитен)? превод", low):
        return ""
    return next((word for mark, word in _KIND_WORDS if mark.lower() in low), kind if len(kind) <= 24 else "")


def _same(a, b):
    squeeze = lambda s: re.sub(r"[\W_]", "", s).lower()
    a, b = squeeze(a), squeeze(b)
    return bool(a) and bool(b) and (a in b or b in a)


def _short_period(period):
    """The month of a period („10.2026“) when it is one whole month, else its two dates."""
    start, end = period
    if start and start.day == 1 and start.month == end.month and start.year == end.year and \
            (end + _dt.timedelta(days=1)).day == 1:
        return f"{end.month:02d}.{end.year}"
    return f"{start:%d.%m.}–{end:%d.%m.%Y}" if start else f"{end:%d.%m.%Y}"


def _pieces(numbers, width=0, run=3):
    """Document numbers as [(text, how many numbers it is)]: in order, `run` or more in a row as one range
    („1204-1210“; 0: no ranges), with zeros in front up to `width` digits. A number with letters stays as it is."""
    pad, out = (lambda n: str(n).zfill(width)), []
    plain = sorted({int(n) for n in numbers if n.isdigit()})
    while plain:
        n = next((i for i in range(1, len(plain)) if plain[i] != plain[0] + i), len(plain))
        n = n if run and n >= run else 1
        out.append((pad(plain[0]) if n == 1 else f"{pad(plain[0])}-{pad(plain[n - 1])}", n))
        plain = plain[n:]
    return out + [(n, 1) for n in dict.fromkeys(numbers) if not n.isdigit()]


def number_list(numbers, width=0, run=3):
    """Document numbers in one text: „1202, 1204-1210“."""
    return ", ".join(text for text, _n in _pieces(numbers, width, run))


def _first_of(numbers, room):
    """As many of the numbers as the room takes: „1202, 1204-1210 и още 14“."""
    pieces, n = _pieces(numbers), 0
    text = lambda: ", ".join(t for t, _n in pieces[:n]) + f" и още {sum(k for _t, k in pieces[n:])}"
    while n < len(pieces):
        n += 1
        if len(text()) > room:
            n -= 1
            break
    return text() if n < len(pieces) else number_list(numbers)


# The words a basis puts before a document's number; what is left without them and the numbers is what it says besides.
_DOC_WORDS = r"(?:ф(?:акт\w*|ак|д|-?р[аи])?|fakt\w*|f-?r[ai]|inv(?:oices?)?|no|nr|№|номер\w?)"
_LINK_WORDS = r"(?:и|and|от|до|по|за|г|плащане|plashtane|po|ot|do|payment)"


def _besides(basis, numbers):
    """What a basis says besides these document numbers („ф-ри 1260, 1261 за обект София“ → „за обект София“),
    or "" when that is nothing."""
    some = "|".join(re.escape(n) for n in sorted(numbers, key=len, reverse=True))
    one = rf"(?:(?<![^\W_]){_DOC_WORDS}[\s.:#№-]*)*(?<!\d)0*(?:{some})(?!\d)"
    left = re.sub(rf"(?i)(?:(?<![^\W_])(?:по|po)\s+)?{one}(?:(?:[\s,;+&/-]|\bи\b|\band\b)*{one})*", " ", basis)
    if not re.search(r"\w", re.sub(rf"(?i)(?<![^\W_])(?:{_DOC_WORDS}|{_LINK_WORDS})(?![^\W_])", "", left)):
        return ""
    left = re.sub(r"([,;])\s*[/+-]+\s*", r"\1 ", re.sub(r"\s+([,;.])", r"\1", " ".join(left.split())))      # „…/23.06.26“ without its number
    return left.strip(" ,;+/-:")


def comment(op, limit=COMMENT_LIMIT, own_names=(), closes=(), missing=()):
    """Everything the bank says about an operation, in one line that fits.

        02.11 счетоводство октомври; ф. 1204; АЛФА ООД, BG80BNBG96611020345678; 240,00; BLINK; 123ABC4567890XYZ
        06.11 липсва док. 0000001260; ф. 1207; БЕТА ООД, BG12BNBG96611020345679; 1120,00; 123ABC4567890XYZ

    No labels: each part is recognised by itself. `closes` is what the bank does not say: the
    invoices the payment closes, when the basis does not name them. `missing` are the documents
    it names that are not in the program: they come first, so that the entry is found by the
    number once the document is there. With room each has its ten digits; without it three or
    more in a row become a range (0000012222-0000012319), then the zeros go.

    The parts are written in the order they are read, but room is given by what matters: date,
    missing documents, basis, name, IBAN, period or obliged person, the invoices, amount,
    reference, kind. A part that does not fit is left out whole; only a basis longer than the
    room itself is cut, and beside missing documents it says what is not in them. Quotes and
    „|“ do not go into the file, so they become ' and /."""
    text = lambda s: re.sub(r'["„“”«»]', "'", clean(s)).replace("|", "/")
    basis = text(op["basis"])
    kind = text(op["kind"])
    if not basis or _same(basis, kind):
        basis, kind = basis or kind, ""
    period = op.get("period")
    if period:                                                    # „от 01.10.2026 до 31.10.2026“ → „10.2026“
        short = _short_period(period)
        dates = re.compile(r"(?:за период\s*)?(?:от\s*)?\d{1,2}[./-]\d{1,2}[./-]\d{4}\D{1,12}\d{1,2}[./-]\d{1,2}[./-]\d{4}", re.I)
        basis, period = (dates.sub(short, basis), "") if dates.search(basis) else (basis, short)
    person = text(op.get("person"))
    if person and any(_same(person[:20], n) for n in own_names):
        person = ""
    parts = {                                                     # in reading order
        "missing": "", "basis": basis, "closes": "", "name": text(op["name"]), "iban": op["iban"], "period": period or "",
        "person": f"за {person}" if person else "", "amount": E.money(op["amount"]).replace(" ", ""),
        "kind": short_kind(kind), "ref": text(op["ref"])}
    if parts["name"] and _same(parts["name"], basis) and len(parts["name"]) < len(basis):
        parts["name"] = ""
    start, order = f"{op['date']:%d.%m} ", ("basis", "name", "iban")
    chosen = {}
    if missing:
        order = ("missing", "name", "iban", "basis")
        parts["basis"] = _besides(basis, [*missing, *closes])
        word = "липсва док. " if len(set(missing)) == 1 else "липсват док. "
        room = limit - len(start) - len(word)
        taken = sum(len(parts[k]) + 2 for k in ("name", "iban") if parts[k]) + min(len(parts["basis"]) + 2, BASIS_ROOM)
        forms = [number_list(missing, NUMBER_WIDTH, 0), number_list(missing, NUMBER_WIDTH), number_list(missing)]
        numbers = next((f for f in forms if len(f) + taken <= room), forms[-1])
        if len(numbers) > room:                                   # some are left out, and the payer keeps its place
            numbers = _first_of(missing, room - min(len(parts["name"]) + 2, BASIS_ROOM))
        parts["missing"] = word + numbers
    others = [n for n in closes if n not in parts["basis"]]
    if others:
        pieces = _pieces(others)
        parts["closes"] = "ф. " + ", ".join(t for t, _n in pieces[:5]) + (" и др." if len(pieces) > 5 else "")

    def render():
        out = ""
        for k in parts:
            if k in chosen:
                out += chosen[k] if not out else (", " if k == "iban" and "name" in chosen else "; ") + chosen[k]
        return start + out
    for k in (*order, "period", "person", "closes", "amount", "ref", "kind"):
        if not parts[k]:
            continue
        chosen[k] = parts[k]
        over = len(render()) - limit
        if over > 0:
            del chosen[k]
            if k == "basis" and len(parts[k]) - over > 12:
                chosen[k] = parts[k][:len(parts[k]) - over - 1].rstrip() + "…"
    return render()
