#!/usr/bin/env python3
"""mapping — turn any table (Excel, CSV, TXT export) into plugin documents by a
column mapping (scheti-mapping/1). See references/mapping-format.md.

    data, notes = apply(mapping, sheets)

A mapping says where each field is (a column letter, a header text, a constant,
or a small expression), which rows to skip, and how rows fold into documents.
It is plain JSON, so it is saved in the client's folder and reused next month.
"""
from __future__ import annotations

import datetime as _dt
import re
from decimal import Decimal, ROUND_HALF_UP

import scheti_engine as E
from tables import col_index, col_letter

FORMAT_MAPPING = "scheti-mapping/1"

NUMERIC_FIELDS = {"net", "vat", "total", "qty", "base", "tax", "vat_rate", "currency.amount"}
BOOL_FIELDS = {"cash", "diary", "bulgarian", "different_base", "force"}
_TRUE = {"да", "yes", "true", "1", "x", "в брой", "брой", "кеш", "cash"}
_FALSE = {"не", "no", "false", "0", ""}
DATE_FIELDS = {"date", "accounting_date", "invoice.date"}
DOC_FIELDS = {
    "sales": {"doc_type", "number", "date", "tax_period", "accounting_date", "counterparty.name",
              "counterparty.vat", "counterparty.eik", "folder", "comment", "cash", "cash.account",
              "cash.operation_code", "currency.code", "currency.amount", "operation.code", "operation.name",
              "receivable.account", "receivable.sub", "diary", "marker_8a", "different_base", "category"},
    "purchases": {"doc_type", "number", "date", "tax_period", "accounting_date", "counterparty.name",
                  "counterparty.vat", "counterparty.eik", "folder", "comment", "cash", "cash.account",
                  "cash.operation_code", "currency.code", "currency.amount", "operation.code",
                  "operation.name", "payable.account", "payable.marker", "diary", "bulgarian", "treatment"},
    "protocols": {"doc_type", "number", "date", "accounting_date", "supplier.name", "supplier.vat",
                  "folder", "comment", "invoice.number", "invoice.date", "ground", "credit", "base", "tax",
                  "vat_rate", "operation.code", "operation.name_sales", "operation.name_purchases",
                  "different_base", "force"},
}
LINE_FIELDS = {"account", "sub", "net", "vat", "total", "qty", "category", "treatment",
               "operation.code", "operation.name"}
DEFAULT_GROUP_BY = {"sales": ["doc_type", "number", "counterparty.vat", "counterparty.name"],
                    "purchases": ["doc_type", "number", "counterparty.vat", "counterparty.name"],
                    "protocols": None}


class MappingError(Exception):
    """A mapping that cannot be used. The message is Bulgarian."""


# ----------------------------------------------------------------------------- cells

def _cell(v):
    """A cell as the converters read it: floats with 15 significant digits (the
    engine's CellText), text trimmed, empty → None. Dates stay dates."""
    if v is None:
        return None
    if isinstance(v, bool):
        return v
    if isinstance(v, float):
        return Decimal(format(v, ".15g"))
    if isinstance(v, int):
        return Decimal(v)
    if isinstance(v, (_dt.date, _dt.datetime)):
        return v
    s = str(v).strip()
    return s if s else None


def _is_empty(v):
    return v is None or (isinstance(v, str) and not v.strip())


def _norm_key(v):
    return " ".join(str(v).split()).lower() if v is not None else ""


class _Sheet:
    def __init__(self, sheet, header_row):
        self.sheet = sheet
        self.headers = {}
        if header_row:
            if header_row > len(sheet.rows):
                raise MappingError(f"няма ред {header_row} за заглавия (листът има {len(sheet.rows)} реда)")
            for i, h in enumerate(sheet.rows[header_row - 1]):
                if h is not None and str(h).strip():
                    self.headers.setdefault(_norm_key(h), i)

    def column(self, spec_key, value):
        if spec_key == "col":
            i = col_index(str(value))
            if i is None:
                raise MappingError(f"„{value}“ не е буква на колона (A, B, …, AA)")
            return i
        if spec_key == "header":
            k = _norm_key(value)
            if k not in self.headers:
                raise MappingError(f"няма колона със заглавие „{value}“; заглавията са: "
                                   + "; ".join(f"{col_letter(i)}={h}" for h, i in sorted(self.headers.items(), key=lambda x: x[1])))
            return self.headers[k]
        if spec_key == "header_contains":
            k = _norm_key(value)
            hits = [i for h, i in self.headers.items() if k in h]
            if len(hits) != 1:
                raise MappingError(f"„{value}“ се среща в {len(hits)} заглавия — трябва да е точно едно")
            return hits[0]
        raise MappingError(f"непознат начин за колона „{spec_key}“")


# ----------------------------------------------------------------------------- values

def _resolve(spec, row, sh, field):
    """A value source → the value for this row (None when empty)."""
    if spec is None:
        return None
    if isinstance(spec, str):
        if col_index(spec) is None:
            raise MappingError(f"поле „{field}“: „{spec}“ не е буква на колона — за заглавие пишете "
                               f'{{"header": "{spec}"}}, за постоянна стойност {{"value": "{spec}"}}')
        spec = {"col": spec}
    if isinstance(spec, (int, float, bool)):
        return spec
    if not isinstance(spec, dict):
        raise MappingError(f"поле „{field}“: неразбираемо описание {spec!r}")

    if "value" in spec:
        v = spec["value"]
    elif any(k in spec for k in ("col", "header", "header_contains")):
        k = next(k for k in ("col", "header", "header_contains") if k in spec)
        i = sh.column(k, spec[k])
        v = _cell(row[i]) if i < len(row) else None
    elif "first" in spec:
        v = None
        for s in spec["first"]:
            v = _resolve(s, row, sh, field)
            if not _is_empty(v):
                break
    elif "sum" in spec or "diff" in spec:
        parts = [_num(_resolve(s, row, sh, field), field) for s in (spec.get("sum") or spec.get("diff"))]
        if all(p is None for p in parts):
            v = None
        elif "sum" in spec:
            v = sum((p or Decimal(0) for p in parts), Decimal(0))
        else:
            v = (parts[0] or Decimal(0)) - sum((p or Decimal(0) for p in parts[1:]), Decimal(0))
    elif "rate" in spec:
        net = _num(_resolve(spec["rate"][0], row, sh, field), field)
        vat = _num(_resolve(spec["rate"][1], row, sh, field), field)
        if net in (None, 0):
            v = None
        else:
            v = str(((vat or Decimal(0)) / net * 100).copy_abs().quantize(Decimal(1), rounding=ROUND_HALF_UP))
    elif "template" in spec:
        def sub(m):
            ref = m.group(1)
            idx = col_index(ref)
            if idx is None:
                idx = sh.column("header", ref)
            val = _cell(row[idx]) if idx < len(row) else None
            if isinstance(val, (_dt.date, _dt.datetime)):
                return val.strftime("%d.%m.%Y")
            return "" if val is None else str(val)
        v = re.sub(r"\{([^{}]+)\}", sub, str(spec["template"])).strip() or None
    else:
        raise MappingError(f"поле „{field}“: липсва col / header / value / first / sum / diff / rate / template")

    if "regex" in spec and not _is_empty(v):
        m = re.search(spec["regex"], str(v))
        v = (m.group(1) if m and m.groups() else m.group(0) if m else None)
    if "date_format" in spec and not _is_empty(v) and isinstance(v, str):
        try:
            v = _dt.datetime.strptime(v.strip(), spec["date_format"]).date()
        except ValueError:
            raise E.InputError(f"{field}: „{v}“ не е дата във формат {spec['date_format']}")
    if "map" in spec:
        table = {_norm_key(k): val for k, val in spec["map"].items()}
        key = _norm_key(v.strftime("%d.%m.%Y") if isinstance(v, (_dt.date, _dt.datetime)) else v) if not _is_empty(v) else ""
        if key in table:
            v = table[key]
        elif "*" in table and not _is_empty(v):
            v = table["*"]
        elif "" in table and _is_empty(v):
            v = table[""]
        elif not _is_empty(v) and spec.get("strict_map", True):
            raise E.InputError(f"{field}: стойност „{v}“ няма съответствие в „map“ "
                               f"(налични: {', '.join(k for k in spec['map'] if k != '*')})")
    if _is_empty(v) and "default" in spec:
        v = spec["default"]
    if not _is_empty(v) and (spec.get("negate") or spec.get("scale") is not None):
        d = _num(v, field)
        if d is not None:
            if spec.get("scale") is not None:
                d = d * Decimal(str(spec["scale"]))
            v = -d if spec.get("negate") else d
    return None if _is_empty(v) else v


def _num(v, field):
    if v is None or isinstance(v, Decimal):
        return v
    if isinstance(v, (_dt.date, _dt.datetime)):
        raise E.InputError(f"{field}: дата вместо число")
    return E.to_decimal(v, field)


def _truthy(field, v):
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float, Decimal)):
        return v != 0
    k = _norm_key(v)
    if k in _TRUE:
        return True
    if k in _FALSE:
        return False
    raise E.InputError(f"{field}: „{v}“ — очаква се да/не (използвайте „map“)")


def _doc_values(values):
    """Document fields → JSON values. „cash“ is special: the flag decides, and
    cash.account / cash.operation_code only fill it in; with no flag, a cash
    account on the row is what marks the document as paid in cash."""
    out, cash = {}, {}
    for f, v in values.items():
        if f == "cash" or v is None:
            continue
        if f.startswith("cash."):
            cash[f[5:]] = _json_value(f, v)
        else:
            out[f] = _json_value(f, v)
    if "cash" in values:
        if values["cash"] is not None and _truthy("cash", values["cash"]):
            out["cash"] = cash or True
    elif cash:
        out["cash"] = cash
    return out


def _json_value(field, v):
    """The value as it goes into the documents JSON."""
    if v is None:
        return None
    if field in BOOL_FIELDS:
        return _truthy(field, v)
    if field in NUMERIC_FIELDS:
        d = _num(v, field)
        return None if d is None else format(d.normalize() if d == d.to_integral_value() else d, "f")
    if isinstance(v, (_dt.date, _dt.datetime)):
        return v.strftime("%d.%m.%Y")
    if isinstance(v, Decimal):
        return format(v, "f") if v != v.to_integral_value() else str(int(v))
    return v


def _set(obj, dotted, value):
    parts = dotted.split(".")
    for p in parts[:-1]:
        nxt = obj.get(p)
        if not isinstance(nxt, dict):
            nxt = obj[p] = {}
        obj = nxt
    obj[parts[-1]] = value


def _rule_hits(rule, row, sh, values):
    if "field" in rule:
        v = values.get(rule["field"])
    else:
        k = next((k for k in ("col", "header", "header_contains") if k in rule), None)
        if k is None:
            raise MappingError(f"правило за пропускане без col/header/field: {rule}")
        i = sh.column(k, rule[k])
        v = _cell(row[i]) if i < len(row) else None
    if rule.get("empty") is True:
        return _is_empty(v)
    if rule.get("not_empty") is True:
        return not _is_empty(v)
    if "regex" in rule:
        return not _is_empty(v) and re.search(rule["regex"], str(v)) is not None
    if "equals" in rule:
        return _norm_key(v) == _norm_key(rule["equals"])
    raise MappingError(f"правило без empty / not_empty / regex / equals: {rule}")


# ----------------------------------------------------------------------------- apply

def apply(mapping, sheets):
    if not isinstance(mapping, dict):
        raise MappingError("описанието (mapping) трябва да е JSON обект")
    kind = mapping.get("kind")
    if kind not in DOC_FIELDS:
        raise MappingError("„kind“ трябва да е sales, purchases или protocols")
    sel = mapping.get("sheet", 1)
    sheet = None
    for i, s in enumerate(sheets):
        if s.name == sel or str(i + 1) == str(sel):
            sheet = s
    if sheet is None:
        raise MappingError(f"няма лист „{sel}“; листовете са: " + ", ".join(s.name for s in sheets))
    header_row = int(mapping.get("header_row") or 0)
    sh = _Sheet(sheet, header_row)
    first = int(mapping.get("first_row") or (header_row + 1))
    last = int(mapping.get("last_row") or len(sheet.rows))
    doc_specs = dict(mapping.get("document") or {})
    line_spec = dict(mapping.get("line") or {})
    line_sets = mapping.get("line_sets")
    for f in doc_specs:
        if f not in DOC_FIELDS[kind]:
            raise MappingError(f"„{f}“ не е поле на документ за {kind}; позволени: {', '.join(sorted(DOC_FIELDS[kind]))}")
    for spec in [line_spec] + list(line_sets or []):
        for f in spec:
            if f not in LINE_FIELDS:
                raise MappingError(f"„{f}“ не е поле на ред; позволени: {', '.join(sorted(LINE_FIELDS))}")
    if kind == "protocols" and (line_spec or line_sets):
        raise MappingError("протоколите нямат редове — всичко е в „document“ (base, tax, vat_rate, …)")
    group_by = mapping.get("group_by", DEFAULT_GROUP_BY[kind])
    fill = mapping.get("fill_down")
    fill_fields = set(doc_specs) if fill is True else set(fill or [])

    notes, docs, by_key = [], [], {}
    skipped_rows, zero_lines, carried = 0, 0, {}
    for r in range(first, min(last, len(sheet.rows)) + 1):
        row = sheet.rows[r - 1]
        if all(_is_empty(_cell(c)) for c in row):
            continue
        if any(_rule_hits(rule, row, sh, {}) for rule in (mapping.get("stop") or [])):
            break
        try:
            values = {}
            for f, spec in doc_specs.items():
                values[f] = _resolve(spec, row, sh, f)
            if any(_rule_hits(rule, row, sh, values) for rule in (mapping.get("skip") or [])):
                skipped_rows += 1
                continue
            for f in fill_fields:
                if _is_empty(values.get(f)) and f in carried:
                    values[f] = carried[f]
                elif not _is_empty(values.get(f)):
                    carried[f] = values[f]
            lines = []
            for spec in ([dict(line_spec, **s) for s in line_sets] if line_sets else ([line_spec] if line_spec else [])):
                lv = {f: _resolve(s, row, sh, f) for f, s in spec.items()}
                amounts = [_num(lv.get(k), k) for k in ("net", "vat", "total")]
                if all(a in (None, 0) for a in amounts):
                    zero_lines += 1
                    continue
                line = {}
                for f, v in lv.items():
                    if v is not None:
                        _set(line, f, _json_value(f, v))
                lines.append(line)
        except E.InputError as e:
            notes.append(f"ред {r}: {e}")
            continue
        if group_by:
            key = tuple(_norm_key(values.get(f)) for f in group_by)
        else:
            key = ("row", r)
        try:
            dv = _doc_values(values)
        except E.InputError as e:
            notes.append(f"ред {r}: {e}")
            continue
        doc = by_key.get(key)
        if doc is None:
            doc = {"source_index": len(docs), "source_rows": []}
            for f, jv in dv.items():
                _set(doc, f, jv)
            if kind != "protocols":
                doc["lines"] = []
            by_key[key] = doc
            docs.append(doc)
        else:
            for f, jv in dv.items():
                have = doc
                for p in f.split("."):
                    have = have.get(p) if isinstance(have, dict) else None
                if have is None:
                    _set(doc, f, jv)
                elif kind == "protocols" and f in ("base", "tax"):
                    _set(doc, f, format(Decimal(have) + Decimal(jv), "f"))
                elif str(have) != str(jv) and f not in fill_fields:
                    notes.append(f"ред {r}: „{f}“ = „{jv}“, а първият ред на документа има „{have}“ — взета е първата стойност")
        doc["source_rows"].append(r)
        if kind != "protocols":
            doc["lines"].extend(lines)
    for d in docs:
        if kind != "protocols" and not d["lines"]:
            notes.append(f"документ {d.get('number') or d['source_index'] + 1} (ред {d['source_rows'][0]}): без редове със суми")
    if skipped_rows:
        notes.append(f"пропуснати редове по правилата „skip“: {skipped_rows}")
    if zero_lines:
        notes.append(f"редове с нулеви суми (не са прехвърлени): {zero_lines}")
    data = {"format": E.FORMAT_DOCUMENTS, "kind": kind, "documents": docs,
            "source": {"mapping": mapping.get("name") or "", "sheet": sheet.name,
                       "header_row": header_row or None, "first_row": first, "last_row": last}}
    if mapping.get("company"):
        data["company"] = mapping["company"]
    if mapping.get("settings"):
        data["settings"] = mapping["settings"]
    return data, notes
