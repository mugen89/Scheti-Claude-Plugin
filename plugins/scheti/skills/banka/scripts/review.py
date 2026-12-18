#!/usr/bin/env python3
"""review — an import file as an Excel workbook the accountant can check.

    python review.py prodazhbi.txt [--documents prodazhbi.documents.json] [--out prodazhbi_pregled.xlsx]

build.py writes it beside every import file (<file>_pregled.xlsx). Run this for
a file another program wrote, or to write the review again. The sheets:

  Преглед     what the file is, the ledger totals, the warnings, what was left out
  Документи   the .txt flattened: one row per document, its lines side by side
              under the field names of the Счетоводство Плюс import
              specification; „%“ is an empty field (as in the office's own
              sheets), an empty cell a field that line does not have
  Сметки      every account the file books, with the partners' groups, and
              what is unusual (insights.py)
  Източник    the client's rows as read, at the same rows and columns, and the
              document each row went into; rows with data that went into no
              document are coloured
  Полета      what each field means

The workbook is for reading. The import file is the .txt: a correction is made
in the documents or the decisions, and the file is built again.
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
import scheti_engine as E  # noqa: E402
import insights  # noqa: E402
import operations  # noqa: E402
import xlsx_writer as X  # noqa: E402

MAX_SOURCE_ROWS = 20000

# (field, kind, ledger column) — kind: int, text, amount, qty
HEADER = [("Poreden_No_Doc1", "int"), ("VidDoc", "int"), ("NoDoc", "text"), ("DataDoc", "text"),
          ("Kontr_IDZDDS", "text"), ("DataZapis", "text"), ("Papka", "int"), ("Kontr_Name", "text")]
STATEMENT = [("Poreden_No_Doc1", "int"), ("SttNo1", "int"), ("ScOper", "int")]
BLOCK = [("Smetka", "text"), ("ASubSm", "text"), ("PNomer", "text"), ("Value", "amount"), ("Quantity", "qty")]
PROD_SLOTS = [("DO_All", 9), ("DDS_All", 10), ("DO_20", 11), ("DDS_20", 12), ("DO_VOP", 13), ("DO_82", 14),
              ("DDS_VOP", 15), ("DDS_Drug", 16), ("DO_7", 17), ("DDS_7", 18), ("DO_0", 19), ("DO_0VOD", 20),
              ("DO_140", 21), ("DO_22_24", 22), ("DO_69", 23), ("DO_0VOP", 24), ("DO_3D", 25)]
POK_SLOTS = [("BezDK", 9), ("FullDK", 10), ("FullDDS", 11), ("PartDK", 12), ("PartDDS", 13), ("Year_KK", 14),
             ("DO_3D", 15)]


def _prod_fields(v3):
    head = [("Poreden_No_Doc1", "int"), ("SttNo1", "int"), ("PROD", "text"), ("VidStock", "text"),
            ("DDSVid", "int"), ("DiffDO", "text"), ("ZVOP_50", "text")] + ([("к.8а", "text")] if v3 else [])
    return head + [(name, "amount", col) for name, col in PROD_SLOTS]


def _pok_fields(v3):
    head = [("Poreden_No_Doc1", "int"), ("SttNo1", "int"), ("POK" if v3 else "Pok", "text"), ("VidStock", "text"),
            ("DDSVid", "int"), ("DiffDO", "text")] + ([("к.8а", "text")] if v3 else []) + [("AllSum", "amount")]
    return head + [(name, "amount", col) for name, col in POK_SLOTS]


STTV = [("Poreden_No_Doc1", "int"), ("SttNo1", "int"), ("STTV", "text"), ("Cod", "int"), ("Comment", "text")]

PROD_HEADINGS = {
    9: "общ размер на данъчните основи", 10: "всичко начислен ДДС", 11: "ДО 20 %", 12: "ДДС 20 %",
    13: "ДО на ВОП", 14: "ДО по чл.82, ал.2–6", 15: "ДДС за ВОП и к.14", 16: "данък за лични нужди",
    17: "ДО 9 %", 18: "ДДС 9 %", 19: "ДО 0 % по глава трета", 20: "ДО на ВОД", 21: "ДО по чл.140, 146, 173",
    22: "услуги по чл.21, ал.2 в друга държава членка", 23: "ДО по чл.69, ал.2, дистанционни продажби",
    24: "освободени доставки и освободени ВОП", 25: "посредник в тристранна операция"}
POK_HEADINGS = {
    9: "без право на данъчен кредит (ДО и данък)", 10: "пълен ДК — ДО", 11: "пълен ДК — ДДС",
    12: "частичен ДК — ДО", 13: "частичен ДК — ДДС", 14: "годишна корекция по чл.73, ал.8",
    15: "придобиване от посредник в тристранна операция"}

FIELD_HELP = [
    ("Заглавен ред", "Poreden_No_Doc1", "пореден номер на документа във файла: 1, 2, 3…; всеки ред на документа започва с него"),
    ("Заглавен ред", "VidDoc", "вид документ: 1 фактура, 2 дебитно известие, 3 кредитно известие, 9 протокол…"),
    ("Заглавен ред", "NoDoc", "номер на документа (до 20 знака)"),
    ("Заглавен ред", "DataDoc", "дата на документа"),
    ("Заглавен ред", "Kontr_IDZDDS", "ДДС номер или ЕИК на контрагента — по него Счетоводство Плюс намира подсметката му"),
    ("Заглавен ред", "DataZapis", "счетоводна дата (дата на запис)"),
    ("Заглавен ред", "Papka", "папка — код от номенклатура „Папки“"),
    ("Заглавен ред", "Kontr_Name", "име на контрагента"),
    ("Статия", "SttNo1", "номер на статията в документа: 1 — основната, 2 — плащането в брой"),
    ("Статия", "ScOper", "код на счетоводната операция"),
    ("Статия", "D'Smetka' / K'Smetka'", "страна (D дебит, K кредит) и сметка; блоковете от 5 полета се повтарят"),
    ("Статия", "ASubSm", "подсметка: код или буква за вида подсметка (AN, PN…)"),
    ("Статия", "PNomer", "партида: $ — по номера на документа"),
    ("Статия", "Value", "сума"),
    ("Статия", "Quantity", "количество (при валутна подсметка — сумата във валута)"),
    ("Дневник продажби", "PROD", "ред за дневник продажби"),
    ("Дневник продажби", "VidStock", "вид на стоката/услугата — името на операцията в дневника (до 30 знака)"),
    ("Дневник продажби", "DDSVid", "вид данъчна основа: 0 облагаеми, 1 освободени, 2 ВОД, 3 износ, 4 ВОП, 5 туризъм, 6 други"),
    ("Дневник продажби", "DiffDO", "различна данъчна основа: T / F"),
    ("Дневник продажби", "ZVOP_50", "доставки по чл.50, т.2: T / F"),
    ("Дневник продажби", "к.8а", "маркер по чл.163а / чл.167а (само във V3.0)"),
] + [("Дневник продажби", f"{name} · к.{col}", PROD_HEADINGS[col]) for name, col in PROD_SLOTS] + [
    ("Дневник покупки", "POK (V2.0: Pok)", "ред за дневник покупки"),
    ("Дневник покупки", "VidStock", "вид на стоката/услугата — името на операцията в дневника"),
    ("Дневник покупки", "DDSVid", "вид данъчен кредит: 0 без, 1 пълен, 2 частичен, 3 друг"),
    ("Дневник покупки", "DiffDO", "различна данъчна основа: T или празно"),
    ("Дневник покупки", "к.8а", "маркер по чл.163а / чл.167а (само във V3.0)"),
    ("Дневник покупки", "AllSum", "сума на статията — празно, попълва я Счетоводство Плюс"),
] + [("Дневник покупки", f"{name} · к.{col}", POK_HEADINGS[col]) for name, col in POK_SLOTS] + [
    ("Вид статия", "STTV", "ред „вид статия“"),
    ("Вид статия", "Cod", "код на вида статия: 0 обикновена, 5 протокол с ДДС, 7 ВОП, 8 ВОД, 9 с дневник покупки, "
                          "10 с дневник продажби"),
    ("Вид статия", "Comment", "коментар (до 255 знака)"),
]

FILL = {"H": "D9E1F2", "S": "E2EFDA", "PROD": "FFF2CC", "POK": "FCE4D6", "STTV": "EDEDED", "X": "EDEDED"}
UNUSED_FILL = "FFE699"
ERROR_FILL = "F8CBAD"


# ============================================================================
# The import file, line by line
# ============================================================================

def decode(raw):
    if isinstance(raw, str):
        return raw
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw[3:].decode("utf-8", errors="replace")
    if any(b >= 0x80 for b in raw):
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError:
            pass
    return raw.decode("cp1251", errors="replace")


def parse(raw):
    """The file's documents, each a list of (key, fields) in file order. key is
    (type, sub, n): ("H", "", 1), ("S", "1", 1), ("PROD", "", 1), ("POK", "", 1),
    ("STTV", "", 1); n counts repeats of the same line in one document."""
    text = decode(raw)
    lines = text.split("\r\n") if "\r\n" in text else text.split("\n")
    head = lines[0] if lines else ""
    bulstat = lines[1][8:] if len(lines) > 1 and lines[1].startswith("BULSTAT=") else ""
    body = lines[2:]
    while body and not body[-1].strip(" \t|"):     # lines of only „|“ after the „0“ (Excel templates)
        body.pop()
    if body and body[-1] == "0":
        body.pop()
    docs, by_seq = [], {}
    for ln in body:
        if not ln:
            continue
        f = ln.split("|")
        d = by_seq.get(f[0])
        if d is None:
            d = by_seq[f[0]] = {"seq": f[0], "lines": [(("H", "", 1), f)]}
            docs.append(d)
            continue
        tag = (f[2] if len(f) > 2 else "").upper()     # „Prod“, and „PROD“ as in the specification
        if tag == "PROD":
            base = ("PROD", "")
        elif tag == "POK":
            base = ("POK", "")
        elif tag == "STTV":
            base = ("STTV", "")
            if len(f) > 5:
                f = f[:4] + ["|".join(f[4:])]
        else:
            base = ("S", f[1] if len(f) > 1 else "?")
        n = 1 + sum(1 for k, _ in d["lines"] if k[:2] == base)
        d["lines"].append((base + (n,), f))
    return {"head": head, "v3": head.strip().endswith("V3.0"), "bulstat": bulstat, "documents": docs}


def _blocks(f):
    raw = f[3:]
    if raw and raw[-1] == "" and len(raw) % 5 == 1:
        raw = raw[:-1]
    return raw


def _segment_order(docs):
    order = []
    for d in docs:
        prev = None
        for key, _f in d["lines"]:
            if key not in order:
                order.insert(order.index(prev) + 1 if prev in order else (0 if prev is None else len(order)), key)
            prev = key
    return order


class Segment:
    def __init__(self, key, fields, label, values_of):
        self.key, self.fields, self.label, self.values_of = key, fields, label, values_of
        self.start = 0


def _segments(parsed):
    docs, v3 = parsed["documents"], parsed["v3"]
    lines_by_key = {}
    for d in docs:
        for key, f in d["lines"]:
            lines_by_key.setdefault(key, []).append(f)
    segments = []
    for key in _segment_order(docs):
        kind, sub, n = key
        lines = lines_by_key[key]
        rep = f" ({n})" if n > 1 else ""
        if kind == "S":
            nblocks = max((len(_blocks(f)) + 4) // 5 for f in lines)
            fields = list(STATEMENT)
            for b in range(nblocks):
                sides = {f[3 + 5 * b][:1] for f in lines if len(f) > 3 + 5 * b and f[3 + 5 * b]}
                side = "D" if sides == {"D"} else "K" if sides == {"K"} else "D/K"
                fields += [(f"{side}'Smetka'", "text")] + BLOCK[1:]
            label = {"1": "Статия 1", "2": "Статия 2 — плащане"}.get(sub, f"Статия {sub}") + rep
            segments.append(Segment(key, fields, label, lambda f: f[:3] + _blocks(f)))
            continue
        if kind == "H":
            fields, label = list(HEADER), "Заглавен ред" + rep
        elif kind == "PROD":
            fields, label = _prod_fields(v3), "Дневник продажби (Prod)" + rep
        elif kind == "POK":
            pok_v3 = v3 and all(len(f) > 2 and f[2] == "POK" for f in lines)
            fields, label = _pok_fields(pok_v3), f"Дневник покупки ({'POK' if pok_v3 else 'Pok'})" + rep
        else:
            fields, label = list(STTV), "Вид статия (STTV)" + rep
        known = len(fields)
        extra = max(len(f) - known for f in lines)
        if extra > 0 and any(any(x for x in f[known:]) for f in lines):
            fields = fields + [(f"поле {known + i + 1}", "text") for i in range(extra)]
        segments.append(Segment(key, fields, label, lambda f, k=len(fields): f[:k]))
    return segments


def _cell(value, kind):
    if value == "":
        return "%"
    if kind in ("amount", "qty"):
        d = E.parse_amount(value)
        return d if d is not None else value
    if kind == "int" and re.fullmatch(r"-?(0|[1-9]\d{0,8})", value):
        return int(value)
    return value


def _rows_text(rows):
    rows = sorted({int(r) for r in rows if isinstance(r, int) or str(r).isdigit()})
    if not rows:
        return ""
    parts, lo, prev = [], rows[0], rows[0]
    for r in rows[1:] + [None]:
        if r is not None and r == prev + 1:
            prev = r
            continue
        parts.append(str(lo) if lo == prev else f"{lo}–{prev}")
        if r is not None:
            lo = prev = r
    return ", ".join(parts)


# ============================================================================
# The workbook
# ============================================================================

class _Styles:
    def __init__(self, wb):
        self.wb = wb
        self.title = wb.style(bold=True, size=14)
        self.bold = wb.style(bold=True)
        self.head = wb.style(bold=True, fill="D9E1F2", wrap=True, valign="top", border_bottom=True)
        self.label = wb.style(bold=True, color="595959")
        self.money = wb.style(num_fmt="#,##0.00")
        self.money_bold = wb.style(num_fmt="#,##0.00", bold=True)
        self.muted = wb.style(color="A6A6A6")
        self.note = wb.style(wrap=True, valign="top")
        self.warn = wb.style(fill="FFF2CC", wrap=True, valign="top")
        self.error = wb.style(fill=ERROR_FILL, wrap=True, valign="top")

    def seg(self, kind, title=False):
        return self.wb.style(bold=True, fill=FILL.get(kind, "EDEDED"), wrap=title, valign="top",
                             halign=None if title else "center", border_bottom=title)


def _documents_sheet(wb, st, parsed, sources_col):
    """sources_col: {seq: "12–14"} or None."""
    ws = wb.add_sheet("Документи")
    if not parsed["documents"]:
        ws.set(1, 1, "Във файла няма документи.", st.bold)
        ws.widths[1] = 40
        return ws
    segments = _segments(parsed)
    col = 2 if sources_col is not None else 1
    if sources_col is not None:
        ws.set(1, 1, "Източник", st.seg("X"))
        ws.set(2, 1, "Редове в източника", st.seg("X", True))
    for seg in segments:
        seg.start = col
        kind = seg.key[0]
        ws.set(1, col, seg.label, st.seg(kind))
        for i in range(1, len(seg.fields)):
            ws.set(1, col + i, None, st.seg(kind))
        ws.merge(1, col, 1, col + len(seg.fields) - 1)
        for i, spec in enumerate(seg.fields):
            title = spec[0] + (f" · к.{spec[2]}" if len(spec) > 2 else "")
            ws.set(2, col + i, title, st.seg(kind, True))
        col += len(seg.fields)
    last_col = col - 1
    totals = {}
    row = 3
    for d in parsed["documents"]:
        if sources_col and sources_col.get(d["seq"]):
            ws.set(row, 1, sources_col[d["seq"]])
        lines = {k: f for k, f in d["lines"]}
        for seg in segments:
            f = lines.get(seg.key)
            if f is None:
                continue
            values = seg.values_of(f)
            for i, spec in enumerate(seg.fields):
                if i >= len(values):
                    break
                v = _cell(values[i], spec[1])
                c = seg.start + i
                if v == "%":
                    ws.set(row, c, v, st.muted)
                elif isinstance(v, Decimal):
                    ws.set(row, c, v, st.money if spec[1] == "amount" else None)
                    if len(spec) > 2:
                        totals[c] = totals.get(c, Decimal(0)) + v
                else:
                    ws.set(row, c, v)
        row += 1
    last_data = row - 1
    if parsed["documents"]:
        diary_cols = [seg.start + i for seg in segments for i, spec in enumerate(seg.fields) if len(spec) > 2]
        ws.set(row, 1, "Общо", st.bold)
        for c in diary_cols:
            letter = X.col_letter(c)
            ws.set(row, c, X.Formula(f"SUM({letter}3:{letter}{last_data})", totals.get(c, Decimal(0))), st.money_bold)
    head = next((s for s in segments if s.key[0] == "H"), None)
    ws.freeze = X.ref(3, (head.start + 3) if head else 1)
    ws.filter = (2, 1, max(last_col, 1))
    ws.auto_width(minimum=5, maximum=40, from_row=2)
    ws.heights[2] = 30
    return ws


def _source_sheet(wb, st, src_sheet, source, docs, doc_seq, doc_number, not_written):
    """The client's rows at their own rows and columns, and where each went."""
    ws = wb.add_sheet("Източник")
    rows = src_sheet.rows
    width = max((len(r) for r in rows), default=0)
    status_col = width + 1
    header_row = source.get("header_row") or None
    first_row = source.get("first_row") or None
    last_row = source.get("last_row") or None
    title_row = header_row or (first_row - 1 if first_row and first_row > 1 else 1)
    by_row = {}
    for idx, doc in enumerate(docs):
        for r in (doc.get("source_rows") or []):
            if isinstance(r, int):
                by_row.setdefault(r, []).append(idx)
    fills = {}

    def style_for(value, fill):
        kind = "date" if isinstance(value, (_dt.date, _dt.datetime)) else "other"
        key = (kind, isinstance(value, _dt.datetime), fill)
        if key not in fills:
            fmt = ("dd.mm.yyyy hh:mm" if key[1] else "dd.mm.yyyy") if kind == "date" else None
            fills[key] = wb.style(fill=fill, num_fmt=fmt) if (fill or fmt) else None
        return fills[key]

    counts = {"used": 0, "unused": 0, "error": 0}
    shown = min(len(rows), MAX_SOURCE_ROWS)
    for r in range(1, shown + 1):
        values = rows[r - 1]
        has_data = any(v is not None and not (isinstance(v, str) and not v.strip()) for v in values)
        status, fill, status_style = None, None, None
        if r in by_row and doc_seq is None:
            status = "; ".join("→ " + (str(docs[i].get("number") or "") or f"документ {i + 1}") for i in by_row[r])
            counts["used"] += 1
        elif r in by_row:
            parts, bad = [], []
            for idx in by_row[r]:
                if idx in doc_seq:
                    parts.append(f"→ док. {doc_seq[idx]} (№ {doc_number.get(doc_seq[idx], '')})")
                else:
                    bad.append(not_written.get(idx) or "не е записан")
            if bad:
                status, fill, status_style = "✗ " + "; ".join(bad), ERROR_FILL, st.error
                counts["error"] += 1
            else:
                status = "; ".join(parts)
                counts["used"] += 1
        elif has_data and r != title_row and not (first_row and r < first_row):
            if last_row and r > last_row:
                status, status_style = "(след последния ред с данни)", st.muted
            else:
                status, fill, status_style = "— не е в нито един документ", UNUSED_FILL, st.warn
                counts["unused"] += 1
        for c, v in enumerate(values, start=1):
            if v is None and not fill:
                continue
            ws.set(r, c, v, style_for(v, fill))
        if status:
            ws.set(r, status_col, status, status_style)
    ws.set(title_row, status_col, "→ в кой документ (scheti)", st.head)
    if len(rows) > shown:
        ws.set(shown + 2, 1, f"… показани са първите {shown} от {len(rows)} реда", st.muted)
    ws.widths[status_col] = 42
    ws.auto_width(minimum=4, maximum=40)
    ws.freeze = X.ref(title_row + 1, 1)
    ws.filter = (title_row, 1, status_col)
    return ws, counts


def _overview_sheet(wb, st, info, read, issues, left_out, counts, notes, unusual=()):
    ws = wb.add_sheet("Преглед")
    wb.sheets.insert(0, wb.sheets.pop())      # first in the workbook
    ws.append(["Преглед на файла за импорт в Счетоводство Плюс"], style=st.title)
    ws.skip()
    for k, v in info:
        ws.append([k, v], styles=[st.label, None])
    ws.skip()
    for title, totals, headings in (("Дневник продажби", read["prod_totals"], PROD_HEADINGS),
                                    ("Дневник покупки", read["pok_totals"], POK_HEADINGS)):
        if not totals:
            continue
        ws.append([title, "колона", "сума"], style=st.head)
        if "8a" in totals:
            ws.append(["к.8а", "маркер по чл.163а — документи", totals["8a"]])
        for col in sorted(c for c in totals if c != "8a"):
            ws.append([f"к.{col}", headings.get(col, ""), totals[col]], styles=[None, None, st.money])
        ws.skip()
    if counts:
        ws.append(["Редове на източника", "", ""], style=st.head)
        ws.append(["в документи", counts["used"]])
        if counts["unused"]:
            ws.append(["с данни, но в нито един документ", counts["unused"]], styles=[st.warn, st.warn])
        if counts["error"]:
            ws.append(["в документ, който не е записан", counts["error"]], styles=[st.error, st.error])
        ws.skip()
    if unusual:
        ws.append(["Необичайно — потвърдете", "какво", "въпрос"], style=st.head)
        for u in unusual:
            ws.append([f"{u['code']} {u['title']}", u["message"], u["question"]],
                      style=st.warn if u["level"] == insights.CONFIRM else st.note)
        ws.skip()
    if issues:
        ws.append(["Предупреждения", "документ", "съобщение"], style=st.head)
        for level, doc, msg in issues:
            ws.append(["грешка" if level == "error" else "внимание", doc, msg],
                      style=st.error if level == "error" else st.warn)
        ws.skip()
    if left_out:
        ws.append(["Не са записани", "документ", "защо"], style=st.head)
        for doc, why in left_out:
            ws.append(["", doc, why], style=st.error)
        ws.skip()
    if read["problems"]:
        ws.append(["Проблеми във файла", "", ""], style=st.head)
        for p in read["problems"]:
            ws.append(["", p], style=st.error)
        ws.skip()
    ws.append(["Как се чете", "", ""], style=st.head)
    for line in notes:
        r = ws.append(["", line], style=st.note)
        ws.merge(r, 2, r, 3)
    ws.widths.update({1: 30, 2: 60, 3: 18})
    return ws


def _accounts_sheet(wb, st, insight):
    ws = wb.add_sheet("Сметки")
    ws.append(["сметка", "подсметка", "страна", "статия", "документи", "сума", "България", "ЕС", "извън ЕС",
               "без номер", "операции"], style=st.head)
    for r in insight["accounts"]:
        g = r["groups"]
        ws.append([r["account"], r["sub"], insights.SIDE_TITLES.get(r["side"], r["side"]),
                   "плащане" if r["statement"] == "2" else "основна", r["docs"], r["amount"],
                   g.get("BG") or None, g.get("EU") or None, g.get("outside") or None, g.get("none") or None,
                   ", ".join(r["operations"])],
                  styles=[st.bold, None, None, None, None, st.money, None, None, None, None, None])
    ws.freeze = "A2"
    ws.filter = (1, 1, 11)
    ws.widths.update({1: 10, 2: 10, 3: 8, 4: 10, 5: 11, 6: 15, 7: 10, 8: 8, 9: 10, 10: 10, 11: 14})
    if insight["unusual"]:
        ws.skip()
        row = ws.append(["Необичайно — за потвърждение"], style=st.head)
        ws.merge(row, 1, row, 11)
        for u in insight["unusual"]:
            row = ws.append([u["code"], u["title"]], style=st.warn if u["level"] == insights.CONFIRM else st.note)
            ws.merge(row, 2, row, 11)
            row = ws.append(["", u["message"] + (f" Документи: {insights._list(u['documents'], 12)}."
                                                  if u["documents"] else "")], style=st.note)
            ws.merge(row, 2, row, 11)
            ws.heights[row] = 30
            row = ws.append(["", "Въпрос: " + u["question"]], style=st.note)
            ws.merge(row, 2, row, 11)
    return ws


def _operations_sheet(wb, st, insight):
    ws = wb.add_sheet("Операции")
    ws.append(["статия", "код", "наименование в програмата", "текст в дневника (к.8 → НАП)", "сметки",
               "документи", "бележка", "кои документи"], style=st.head)
    for r in insight.get("operations") or []:
        ws.append([operations.STATEMENT_TITLES[r["statement"]], r["code"], r["name"] or None,
                   operations.text_cell(r), ", ".join(r["accounts"]) or None, r["docs"],
                   "; ".join(r["notes"]) or None, insights._list(r["documents"], 12)],
                  styles=[None, st.bold, None, st.bold, None, None, st.warn if r["notes"] else None, None])
    ws.freeze = "A2"
    ws.filter = (1, 1, 8)
    ws.widths.update({1: 9, 2: 7, 3: 34, 4: 34, 5: 14, 6: 11, 7: 40, 8: 60})
    ws.skip()
    for line in ("Кодът е от „Счетоводни операции“ на Счетоводство Плюс — обичайно първите три цифри на сметката.",
                 "Текстът в дневника (к.8 „вид на стоката/услугата“) не е наименованието на кода: в дневника и в "
                 "НАП отива той, до 30 символа. Кратко описание на стоката или услугата е по-ясно от общото "
                 "наименование на операцията."):
        row = ws.append([line], style=st.note)
        ws.merge(row, 1, row, 8)
    return ws


def _fields_sheet(wb, st):
    ws = wb.add_sheet("Полета")
    ws.append(["ред", "поле", "какво е"], style=st.head)
    for group, field, text in FIELD_HELP:
        ws.append([group, field, text], styles=[None, st.bold, st.note])
    ws.widths.update({1: 18, 2: 24, 3: 90})
    ws.freeze = "A2"
    return ws


def write_review(path, txt, txt_name=None, documents=None, result=None, source_file=None, insight=None):
    """Write the review workbook. txt: the import file's bytes. documents: the
    documents JSON it was built from, result: the BuildResult (which input
    document became which seq), insight: insights.analyse() of the file (made
    here when not given). Returns (path, notes for the report)."""
    parsed = parse(txt)
    read = E.read_import_file(txt)
    report_notes = []
    wb = X.Workbook()
    st = _Styles(wb)

    docs = (documents or {}).get("documents") or []
    source = dict((documents or {}).get("source") or {})
    doc_seq, sources_col, not_written, left_out = None, None, {}, []
    if documents is not None and result is not None:
        doc_seq = {idx: seq for seq, idx in enumerate(result.sources, start=1)}
        if any(docs[idx].get("source_rows") for idx in doc_seq if idx < len(docs)):
            sources_col = {str(seq): _rows_text(docs[idx].get("source_rows") or [])
                           for idx, seq in doc_seq.items() if idx < len(docs)}
        labels = {E.DocLabel.of(i, d): i for i, d in enumerate(docs)}
        for issue in result.issues:
            if issue.level == "error" and issue.doc in labels:
                i = labels[issue.doc]
                not_written[i] = (not_written[i] + "; " if i in not_written else "") + issue.message
        for i, why in result.not_written.items():
            not_written.setdefault(i, why)
        left_out = [(E.DocLabel.of(i, docs[i]), why) for i, why in sorted(not_written.items()) if i < len(docs)]
    doc_number = {}
    for d in parsed["documents"]:
        head = d["lines"][0][1]
        doc_number[int(d["seq"]) if d["seq"].isdigit() else d["seq"]] = head[2] if len(head) > 2 else ""

    _documents_sheet(wb, st, parsed, sources_col)
    if insight is None:
        insight = insights.analyse(txt, result.kind if result is not None else None, parsed["bulstat"])
    _accounts_sheet(wb, st, insight)
    _operations_sheet(wb, st, insight)

    counts = None
    src_path = source_file or source.get("file")
    src_label = ""
    if src_path:
        src_label = os.path.basename(src_path) + (f" · лист „{source['sheet']}“" if source.get("sheet") else "")
        try:
            import tables
            sheets = tables.load(src_path)
            pick = [s for s in sheets if s.name == source.get("sheet")] or sheets[:1]
            if pick:
                _ws, counts = _source_sheet(wb, st, pick[0], source, docs, doc_seq, doc_number, not_written)
                if counts["unused"]:
                    report_notes.append(f"{counts['unused']} реда на източника с данни не са в нито един документ "
                                        f"— оцветени в листа „Източник“")
        except Exception as e:      # the review never stops the import file
            report_notes.append(f"листът „Източник“ не е направен: {e}")
    _fields_sheet(wb, st)

    kind = read.get("kind")
    if result is not None:
        kind = result.kind
    info = [("Файл", os.path.basename(txt_name) if txt_name else ""),
            ("Вид", E.KIND_TITLES.get(kind, kind or "")),
            ("Формат", parsed["head"]),
            ("ЕИК на фирмата (BULSTAT)", parsed["bulstat"]),
            ("Документи", len(parsed["documents"]))]
    if src_label:
        info.append(("Източник", src_label))
    info.append(("Направен", _dt.datetime.now().strftime("%d.%m.%Y %H:%M") + f" · плъгин scheti {E.plugin_version()}"))
    issues = []
    if result is not None:
        issues = [(i.level, i.doc, i.message) for i in result.issues if i.level == "warning"]
    notes = [
        "„Документи“: един ред е един документ от файла. Редовете му във файла (заглавен ред, статии, дневник, "
        "STTV) са един до друг, под имената на полетата от спецификацията на Счетоводство Плюс (лист „Полета“).",
        "„%“ е празно поле във файла — както в работните таблици. Празна клетка: такова поле този ред няма "
        "(например по-малко сметки в статията).",
        "Сумите са числа и се сумират; редът „Общо“ под документите сумира колоните на дневника. Във файла "
        "сумите са с десетична запетая, без нули накрая.",
        "„Сметки“: всяка сметка във файла — страна, документи, сума и от кои групи са контрагентите (България, "
        "ЕС, извън ЕС). Под нея — необичайното, всяко с въпрос за потвърждение.",
        "„Операции“: всеки код на операция във файла, наименованието му в програмата и текстът в дневника "
        "(к.8) — той отива в НАП.",
        "„Източник“: редовете от файла на клиента на същите места. Последната колона казва в кой документ е "
        "отишъл редът. Жълто: ред с данни, който не е в нито един документ — проверете го. Червено: документ, "
        "който не е записан.",
        "Не поправяйте .txt на ръка. Кажете на Claude кой документ и кое поле не е наред — файлът се прави наново.",
    ]
    _overview_sheet(wb, st, info, read, issues, left_out, counts, notes, insight["unusual"])
    wb.save(path)
    return path, report_notes


def default_path(txt_path):
    return os.path.splitext(os.path.abspath(txt_path))[0] + "_pregled.xlsx"


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="Файл за импорт → преглед в Excel")
    ap.add_argument("--version", action="version", version=f"scheti {E.plugin_version()}")
    ap.add_argument("file", help="файлът за импорт (.txt)")
    ap.add_argument("--documents", help="документите (JSON), от които е направен — за листа „Източник“")
    ap.add_argument("--source", help="файлът на клиента, ако е преместен")
    ap.add_argument("--out", help="къде да се запише (по подразбиране <файл>_pregled.xlsx)")
    args = ap.parse_args(argv)
    with open(args.file, "rb") as f:
        raw = f.read()
    if E.read_import_file(raw)["kind"] == "bank":                  # one document of hundreds of статии: its list reads better
        print("Банково извлечение: прегледът му е таблицата „…_partidi.xlsx“, която bank.py записва до файла. "
              "Статиите една по една: check_import.py <файл> --documents.")
        return 0
    documents = result = None
    if args.documents:
        import build
        documents = build.load_json(args.documents, "документи")
        kind = documents.get("kind")
        profile_path = build.find_profile(documents, args.documents)
        profile = build.load_json(profile_path, "профил") if profile_path else None
        try:
            again = E.build(kind, documents, profile=profile, skip_invalid=True)
        except E.InputError:
            again = None
        if again is not None and again.data == raw:
            result = again
        else:
            print("Документите не дават същия файл (променени ли са?) — листът „Източник“ е без връзка "
                  "към документите.")
    out = args.out or default_path(args.file)
    try:
        path, notes = write_review(out, raw, txt_name=args.file, documents=documents, result=result,
                                   source_file=args.source)
    except PermissionError:
        print(f"Не може да се запише {out} — отворен ли е в Excel? Затворете го и опитайте пак.")
        return 1
    print(f"Преглед в Excel: {path}")
    for n in notes:
        print(f"  ! {n}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
