#!/usr/bin/env python3
"""presets — ready readers for the AI Accounting exports („Счетоводство Плюс“ OCR).

    layout = detect(sheet)                     # "ai-sales", "ai-purchases", "ai-foreign", "ai-sales-old" or None
    data, notes = read_preset(layout, sheet)   # scheti-documents/1 + Bulgarian notes

They read the export the way the SchetiWeb engine reads it (the web lanes
„Счетоводство Плюс - Приходи / Разходи / Чуждестранни разходи“): by column
POSITION, data from row 5, rows grouped by column A, blank rows between
documents, client ЕИК in B1. tests/real_samples.py builds the result and checks
it against the engine's own file for the same export, byte for byte.

Where the plugin cannot say what the engine would write (a line whose diary
columns do not add up to its amounts, a row that mixes credit kinds) the
document is NOT produced and a note says which row to fix — those are errors in
the export, and a quiet guess would land in the VAT return.
"""
from __future__ import annotations

import datetime as _dt
from decimal import Decimal

import scheti_engine as E
from tables import col_letter

LAYOUT_TITLES = {
    "ai-sales": "AI Accounting — Експорт Продажби (47 колони, от юли 2026)",
    "ai-sales-old": "AI Accounting — Експорт Продажби, стар формат (44 колони, до юли 2026)",
    "ai-purchases": "AI Accounting — Експорт Разходи (Покупки)",
    "ai-foreign": "AI Accounting — Експорт Чуждестранни (разходи от чуждестранни доставчици)",
}
LAYOUT_KIND = {"ai-sales": "sales", "ai-purchases": "purchases", "ai-foreign": "purchases"}

FIRST_DATA_ROW = 5          # 1-based worksheet row


# ----------------------------------------------------------------------------- cells

def cell_text(v):
    """CellText.Of + AiAccParse.Norm: the text the engine sees. A number prints
    with 15 significant digits (the desktop's double.ToString); "-" and blanks are
    nothing; "|" is removed. Dates stay dates."""
    if v is None:
        return None
    if isinstance(v, (_dt.date, _dt.datetime)):
        return v
    if isinstance(v, bool):
        s = "True" if v else "False"
    elif isinstance(v, float):
        s = format(v, ".15g")
    else:
        s = str(v)
    s = s.strip()
    if not s or s == "-":
        return None
    s = s.replace("|", "")
    return s or None


def _header(sheet, col):
    rows = sheet.rows
    if len(rows) < 3 or col >= len(rows[2]):
        return ""
    v = rows[2][col]
    return " ".join(str(v).split()) if v is not None else ""


def _is_ai_export(sheet):
    rows = sheet.rows
    if len(rows) < 4:
        return False
    a3 = rows[2][0] if rows[2] else None
    r4 = rows[3][:3] if len(rows) > 3 else []
    try:                                   # 1 | 2 | 2.1 — numbers, or text such as „2,1“
        nums = [E.to_decimal(cell_text(x)) for x in r4]
    except E.InputError:
        return False
    return str(a3 or "").strip() == "№" and nums == [1, 2, Decimal("2.1")]


def detect(sheet):
    if not _is_ai_export(sheet):
        return None
    k, ai = _header(sheet, 10).lower(), _header(sheet, 34).lower()
    if "vat" in k and ("евро" in ai or "eur" in ai):
        return "ai-foreign"
    if "третиране" in _header(sheet, 25).lower():
        return "ai-purchases"
    if "дневник продажби" in _header(sheet, 26).lower():
        if "транспорт" in _header(sheet, 33).lower():
            return "ai-sales"
        return "ai-sales-old"
    return None


# ----------------------------------------------------------------------------- shared

class _Rows:
    """Data rows grouped by column A (else D, else the row), first-seen order."""

    def __init__(self, sheet):
        self.groups, order = {}, []
        for r_idx in range(FIRST_DATA_ROW - 1, len(sheet.rows)):
            row = sheet.rows[r_idx]

            def c(i, row=row, raw=False):
                if i >= len(row):
                    return None
                v = row[i]
                # a date column: an Excel serial number stays a number for to_date
                if raw and isinstance(v, (int, float)) and not isinstance(v, bool):
                    return v
                return cell_text(v)
            if c(0) is None and c(3) is None:
                continue
            key = c(0) if c(0) is not None else c(3) if c(3) is not None else f"row{r_idx + 1}"
            key = str(key)
            if key not in self.groups:
                self.groups[key] = []
                order.append(key)
            self.groups[key].append((r_idx + 1, c))
        self.order = order


def _dec(c, i, notes, row_no, letter):
    """AiAccParse.Dec — None for nothing; a text that is not a number is a note
    (the engine would read it as 0)."""
    t = c(i)
    if t is None:
        return None
    if isinstance(t, (_dt.date, _dt.datetime)):
        notes.append(f"ред {row_no}, кол. {letter}: дата вместо сума")
        return None
    try:
        return E.to_decimal(t, f"ред {row_no}, кол. {letter}")
    except E.InputError as e:
        notes.append(str(e))
        return None


def _str(d):
    return None if d is None else format(d, "f")




def _client_eik(sheet):
    r1 = sheet.rows[0] if sheet.rows else []
    return cell_text(r1[1]) if len(r1) > 1 else None


def _is_cash(text):
    return text is not None and "брой" in str(text).lower()


# ----------------------------------------------------------------------------- sales

SALES_COLS = {  # AiAccountingColumns (0-based)
    "group": 0, "code": 2, "number": 3, "date": 4, "period": 7, "name": 8, "vat_no": 9,
    "account": 10, "sub": 12, "qty": 18, "currency": 19, "net": 21, "vat": 23, "total": 24,
    "base20": 27, "vat20": 28, "base9": 29, "vat9": 30, "vod": 31, "base0": 32,
    "transport": 33, "eu": 34, "noneu": 35, "exempt": 36,
    "payment": 37, "debit": 38, "cash_acc": 39, "op_code": 40, "op_name": 41,
    "cash_op": 42, "comment": 44, "folder": 45,
}
SALES_SPLIT = [("20", "base20", "vat20"), ("9", "base9", "vat9"), ("vod", "vod", None),
               ("0-export", "base0", None), ("0-art140", "transport", None),
               ("eu-services", "eu", None), ("art69", "noneu", None), ("exempt", "exempt", None)]


def ai_sales(sheet):
    C = SALES_COLS
    notes, docs = [], []
    groups = _Rows(sheet)
    currencies = set()
    for index, key in enumerate(groups.order):
        rows = groups.groups[key]
        first_no, f = rows[0]
        problems, lines = [], []
        for row_no, c in rows:
            def num(name, c=c, row_no=row_no):
                return _dec(c, C[name], problems, row_no, col_letter(C[name]))
            cats = []
            for cat, bcol, vcol in SALES_SPLIT:
                b = num(bcol) or Decimal(0)
                v = (num(vcol) or Decimal(0)) if vcol else Decimal(0)
                if b != 0 or v != 0:
                    cats.append((cat, b, v))
            net, vat, total = num("net") or Decimal(0), num("vat") or Decimal(0), num("total") or Decimal(0)
            qty = num("qty")
            ccy = c(C["currency"])
            if ccy is not None and str(ccy).strip().upper() not in ("EUR", "ЕВРО", "€"):
                currencies.add(str(ccy).strip().upper())
            base = {"account": c(C["account"]), "sub": c(C["sub"]),
                    "operation": {"code": c(C["op_code"]), "name": c(C["op_name"])}}
            if not cats:
                lines.append({**base, "net": _str(net), "vat": _str(vat), "total": _str(total),
                              "qty": _str(qty), "category": "none"})
            elif len(cats) == 1 and cats[0][1] == net and cats[0][2] == vat:
                lines.append({**base, "net": _str(net), "vat": _str(vat), "total": _str(total),
                              "qty": _str(qty), "category": cats[0][0]})
            else:
                sn = sum((x[1] for x in cats), Decimal(0))
                sv = sum((x[2] for x in cats), Decimal(0))
                if sn != net or sv != vat or total != net + vat:
                    problems.append(f"ред {row_no}: колоните на дневника (AB–AK: ДО {sn}, ДДС {sv}) не "
                                    f"съвпадат с данъчната основа / ДДС / общата сума на реда (V {net}, X {vat}, Y {total})")
                    continue
                for i, (cat, b, v) in enumerate(cats):
                    lines.append({**base, "net": _str(b), "vat": _str(v), "total": _str(b + v),
                                  "qty": _str(qty) if i == 0 else None, "category": cat})
        if problems:
            notes.append(f"документ {f(C['number']) or key} (редове {rows[0][0]}–{rows[-1][0]}) не е прехвърлен: "
                         + "; ".join(problems))
            continue
        doc = {
            "source_index": index,
            "source_rows": [r for r, _ in rows],
            "doc_type": f(C["code"]), "number": f(C["number"]), "date": f(C["date"], raw=True),
            "tax_period": f(C["period"]),
            "counterparty": {"name": f(C["name"]), "vat": f(C["vat_no"])},
            "receivable": {"account": f(C["debit"])},
            "folder": f(C["folder"]), "comment": f(C["comment"]),
            "lines": lines,
        }
        if _is_cash(f(C["payment"])):
            doc["cash"] = {"account": f(C["cash_acc"]), "operation_code": f(C["cash_op"])}
        docs.append(doc)
    if currencies:
        notes.append("в колона T има валута (" + ", ".join(sorted(currencies)) + "): сумите във файла са в евро; "
                     "сумата във валута по сметката на клиента (опцията „Клиент във валута“ на уеб приложението) "
                     "иска курс за деня и не се попълва тук")
    data = {"format": E.FORMAT_DOCUMENTS, "kind": "sales", "company": {"eik": _client_eik(sheet)},
            "settings": {"negative_doc_types": [3]}, "documents": docs,
            "source": {"layout": "ai-sales", "sheet": sheet.name, "first_row": FIRST_DATA_ROW}}
    return data, notes


# ----------------------------------------------------------------------------- purchases

PURCHASE_COLS = {  # AiPurchaseColumns (0-based)
    "code": 2, "number": 3, "date": 4, "period": 7, "name": 8, "vat_no": 9,
    "account": 10, "sub": 12, "kind": 16, "qty": 18, "net": 21, "vat": 23, "total": 24,
    "nocredit": 27, "full_net": 28, "full_vat": 29, "part_net": 30, "part_vat": 31,
    "no_diary": 32, "payment": 33, "payable": 34, "cash_acc": 35, "op_code": 36, "op_name": 37,
    "cash_op": 38, "comment": 40, "folder": 41,
}
FOREIGN_COLS = {  # AiForeignPurchaseColumns (0-based)
    "code": 2, "number": 3, "date": 4, "period": 7, "name": 8, "eik": 9, "vat_no": 10,
    "account": 11, "sub": 13, "kind": 17, "qty": 19, "currency": 20, "net": 22, "vat": 24, "total": 25,
    "nocredit": 28, "full_net": 29, "full_vat": 30, "part_net": 31, "part_vat": 32,
    "no_diary": 33, "total_eur": 34, "payment": 35, "payable": 36, "cash_acc": 37,
    "op_code": 38, "op_name": 39, "cash_op": 40, "comment": 42, "folder": 43,
}


def _is_euro(code):
    return code is None or str(code).strip().upper() in ("EUR", "ЕВРО", "€")


def ai_purchases(sheet, foreign=False):
    C = FOREIGN_COLS if foreign else PURCHASE_COLS
    notes, docs, no_columns = [], [], []
    groups = _Rows(sheet)
    for index, key in enumerate(groups.order):
        rows = groups.groups[key]
        _, f = rows[0]
        problems, lines = [], []
        no_diary = False
        ccy_codes, ccy_sum = [], Decimal(0)
        for row_no, c in rows:
            def num(name, c=c, row_no=row_no):
                return _dec(c, C[name], problems, row_no, col_letter(C[name]))
            nd = c(C["no_diary"])
            if nd is not None and str(nd).strip().lower() == "да":
                no_diary = True
            buckets = {k: num(k) or Decimal(0) for k in ("nocredit", "full_net", "full_vat", "part_net", "part_vat")}
            if foreign:
                currency = c(C["currency"])
                total_ccy, eur, vat_ccy = num("total"), num("total_eur"), num("vat")
                ccy_codes.append("EUR" if _is_euro(currency) else str(currency).strip().upper())
                ccy_sum += total_ccy or Decimal(0)
                if eur is None and _is_euro(currency):
                    eur = total_ccy
                factor = eur / total_ccy if (eur is not None and total_ccy not in (None, 0)) else None
                if eur is None:
                    net = vat = total = Decimal(0)
                    problems.append(f"ред {row_no}: няма сума в евро (кол. AI), а валутата е {currency}")
                else:
                    vat = E.round2(vat_ccy * factor) if (factor is not None and vat_ccy is not None) else Decimal(0)
                    total, net = eur, eur - vat
                if factor is not None:
                    buckets = {k: E.round2(v * factor) for k, v in buckets.items()}
            else:
                net, vat, total = num("net") or Decimal(0), num("vat") or Decimal(0), num("total") or Decimal(0)
            x = abs(buckets["nocredit"])
            y = abs(buckets["full_net"]) + abs(buckets["full_vat"])
            z = abs(buckets["part_net"]) + abs(buckets["part_vat"])
            if foreign:
                # every foreign document is Row 1 + Row 2 only (gross debits, no diary):
                # the credit columns do not reach the file, so they are not checked here
                tr, ok = ("full" if (y > 0 and x == 0 and z == 0) else "partial" if (z > 0 and x == 0 and y == 0)
                          else "no-credit" if (x > 0 and y == 0 and z == 0) else "other"), True
            elif x > 0 and y == 0 and z == 0:
                tr, ok = "no-credit", buckets["nocredit"] == total
            elif x == 0 and y > 0 and z == 0:
                tr, ok = "full", buckets["full_net"] == net and buckets["full_vat"] == vat
            elif x == 0 and y == 0 and z > 0:
                tr, ok = "partial", buckets["part_net"] == net and buckets["part_vat"] == vat
            elif x == 0 and y == 0 and z == 0:
                tr, ok = "other", True
            else:
                problems.append(f"ред {row_no}: един ред с няколко вида данъчен кредит (AB–AF) — разделете го на редове")
                continue
            if not ok:
                problems.append(f"ред {row_no}: сумите за данъчен кредит (AB–AF) не съвпадат с основата / ДДС / "
                                f"общата сума на реда (V {net}, X {vat}, Y {total})")
                continue
            lines.append({"account": c(C["account"]), "sub": c(C["sub"]),
                          "net": _str(net), "vat": _str(vat), "total": _str(total),
                          "qty": _str(num("qty")), "treatment": tr, "kind": c(C["kind"]),
                          "operation": {"code": c(C["op_code"]), "name": c(C["op_name"])}})
        if problems:
            notes.append(f"документ {f(C['number']) or key} (редове {rows[0][0]}–{rows[-1][0]}) не е прехвърлен: "
                         + "; ".join(problems))
            continue
        if not foreign and any(l["treatment"] == "other" for l in lines):
            no_columns.append(str(f(C["number"]) or key))
        vat_no = f(C["vat_no"])
        if foreign and vat_no is None:
            vat_no = f(C["eik"])
        doc = {
            "source_index": index,
            "source_rows": [r for r, _ in rows],
            "doc_type": f(C["code"]), "number": f(C["number"]), "date": f(C["date"], raw=True),
            "tax_period": f(C["period"]),
            "counterparty": {"name": f(C["name"]), "vat": vat_no},
            "payable": {"account": f(C["payable"])},
            "folder": f(C["folder"]), "comment": f(C["comment"]),
            "lines": lines,
        }
        if no_diary:
            doc["diary"] = False
        if foreign:
            doc["bulgarian"] = False
            if len(set(ccy_codes)) == 1 and ccy_codes[0] != "EUR":
                doc["currency"] = {"code": ccy_codes[0], "amount": _str(ccy_sum)}
            elif len(set(ccy_codes)) > 1:
                notes.append(f"документ {f(C['number']) or key}: редове в различни валути — без сума във валута")
        if _is_cash(f(C["payment"])):
            doc["cash"] = {"account": f(C["cash_acc"]), "operation_code": f(C["cash_op"])}
        docs.append(doc)
    if no_columns:
        shown = ", ".join(no_columns[:8]) + (f" и още {len(no_columns) - 8}" if len(no_columns) > 8 else "")
        notes.append(f"{len(no_columns)} документа имат ред без суми в колоните за данъчен кредит (AB–AF): {shown} — "
                     "влизат в дневника покупки без суми, вид „различна основа“ (както в уеб приложението); "
                     "проверете дали третирането им е попълнено")
    settings = {"diary_rule": "ai", "uppercase_names": True, "foreign_header_only": bool(foreign)}
    data = {"format": E.FORMAT_DOCUMENTS, "kind": "purchases", "company": {"eik": _client_eik(sheet)},
            "settings": settings, "documents": docs,
            "source": {"layout": "ai-foreign" if foreign else "ai-purchases", "sheet": sheet.name,
                       "first_row": FIRST_DATA_ROW}}
    return data, notes


def purchases_to_protocols(data):
    """Purchase documents from foreign suppliers → протоколи за самоначисляване
    (one per invoice): the base is the document's total in euro, the comment
    „ф. <invoice number>“. The ground is set only when the lines say it plainly
    (all „Услуга“ → services); anything else is a note to decide. The protocol
    number is the client's own sequence — give settings.numbering.last_used.

    A credit note (a negative type, as build.py reads it: settings.negative_doc_types,
    3 · 13 · 23) given with positive amounts gets a negative base — build.py writes
    the purchase negative, so its protocol must reduce the VAT too. Repeated notes
    come as one note per kind, with the documents listed."""
    docs, bg = [], 0
    settings = E.merged_settings("purchases", None, data.get("settings"))
    goods, unclear, flipped, negative = [], [], [], []
    for d in data.get("documents") or []:
        cp = d.get("counterparty") or {}
        ident = cp.get("vat") or cp.get("eik")
        if d.get("bulgarian") is True or (d.get("bulgarian") is None and E.is_bulgarian_id(ident)):
            bg += 1
            continue
        base = Decimal(0)
        for l in d.get("lines") or []:
            t = E.to_decimal(l.get("total"))
            if t is None:
                t = (E.to_decimal(l.get("net")) or Decimal(0)) + (E.to_decimal(l.get("vat")) or Decimal(0))
            base += t
        label = d.get("number") or f"документ {len(docs) + 1}"
        code = _doc_code(d.get("doc_type"))
        if code is not None and E._is_negative_type(code, settings) and base > 0:
            base = -base
            flipped.append(label)
        kinds = {str(l.get("kind") or "").strip().lower() for l in d.get("lines") or []}
        p = {"source_index": d.get("source_index"), "source_rows": d.get("source_rows"),
             "date": d.get("date"),
             "supplier": {"name": cp.get("name"), "vat": ident},
             "base": _str(base),
             "invoice": {"number": d.get("number"), "date": d.get("date")}}
        if kinds == {"услуга"}:
            p["ground"] = "services"
        elif kinds == {"стока"}:
            goods.append(f"{label} ({cp.get('name')})")
        else:
            unclear.append(f"{label} ({cp.get('name')})")
        if base < 0:
            negative.append(label)
        docs.append(p)
    notes = []
    if goods:
        notes.append(f"{_count(goods)}: стоки — основание „vop“ (ВОП) или друго? Не е зададено, по подразбиране е "
                     f"„services“ — {_few(goods)}")
    if unclear:
        notes.append(f"{_count(unclear)}: не е ясно стока или услуга — потвърдете основанието (по подразбиране "
                     f"„services“; за всички — settings.ground) — {_few(unclear)}")
    if flipped:
        notes.append(f"{_count(flipped, 'кредитно известие', 'кредитни известия')} с положителни суми — протоколът е с "
                     f"отрицателна основа, както build.py записва покупката — {_few(flipped)}")
    if negative:
        notes.append(f"{_count(negative)} с отрицателна сума (кредитно известие) — протоколът е с отрицателна основа — "
                     f"{_few(negative)}")
    if bg:
        notes.append(f"{bg} документа от български доставчици — без протокол")
    out = {"format": E.FORMAT_DOCUMENTS, "kind": "protocols", "company": data.get("company"),
           "documents": docs, "source": dict(data.get("source") or {}, converted_from="purchases")}
    return out, notes


def _doc_code(value):
    """The document type as a number (1, 3 …), or None when it is not one."""
    try:
        d = E.to_decimal(value)
    except E.InputError:
        return None
    return int(d) if d is not None and d == d.to_integral_value() else None


def _count(items, one="документ", many="документа"):
    return f"1 {one}" if len(items) == 1 else f"{len(items)} {many}"


def _few(items, limit=6):
    items = list(items)
    return ", ".join(items[:limit]) + (f" и още {len(items) - limit}" if len(items) > limit else "")


def read_preset(layout, sheet):
    if layout == "ai-sales":
        return ai_sales(sheet)
    if layout == "ai-purchases":
        return ai_purchases(sheet, foreign=False)
    if layout == "ai-foreign":
        return ai_purchases(sheet, foreign=True)
    if layout == "ai-sales-old":
        raise E.InputError("това е старият формат на AI Accounting продажби (44 колони, до юли 2026) — "
                           "уеб приложението вече не го чете; изтеглете експорта отново от платформата")
    raise E.InputError(f"непознат готов формат „{layout}“ (позволени: {', '.join(LAYOUT_KIND)})")
