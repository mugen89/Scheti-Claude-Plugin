#!/usr/bin/env python3
"""inspect_input — what is in a source file, before deciding how to convert it.

    python inspect_input.py file.xlsx                  # every sheet: size, first rows, columns
    python inspect_input.py file.xlsx --sheet 2 --rows 25
    python inspect_input.py export.txt --header-row 3

Prints for each sheet: the recognised format (AI Accounting export, a BMScety
import file, or unknown), the first non-empty rows with column letters, the
probable header row, and per column: header, kind of values, how many are
filled, and the sum of the numbers — the sums are what to check the converted
documents against.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import os
import re
import sys
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scheti_engine as E  # noqa: E402
import tables  # noqa: E402
import presets  # noqa: E402


def _utf8_stdout():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def _show(v, width=24):
    if v is None:
        return ""
    if isinstance(v, _dt.datetime):
        s = v.strftime("%d.%m.%Y %H:%M") if v.time() != _dt.time(0) else v.strftime("%d.%m.%Y")
    elif isinstance(v, _dt.date):
        s = v.strftime("%d.%m.%Y")
    elif isinstance(v, float):
        s = format(v, ".15g")
    else:
        s = " ".join(str(v).split())
    return s if len(s) <= width else s[:width - 1] + "…"


_DATE_TEXT = re.compile(r"^\s*(\d{1,2}[./-]\d{1,2}[./-]\d{2,4}|\d{4}-\d{1,2}-\d{1,2})(\s.*)?$")


def _is_date(v):
    return isinstance(v, (_dt.date, _dt.datetime)) or (isinstance(v, str) and bool(_DATE_TEXT.match(v)))


_PERIOD_TEXT = re.compile(r"^\s*(0?[1-9]|1[0-2])[./](19|20)\d\d\s*$")     # данъчен период „10.2026“
_CODE_TEXT = re.compile(r"^\s*0\d+\s*$")                                    # номер с водещи нули „0000001201“


def _num(v):
    if isinstance(v, bool) or _is_date(v):
        return None
    if isinstance(v, str) and (_PERIOD_TEXT.match(v) or _CODE_TEXT.match(v)):
        return None
    if isinstance(v, (int, float)):
        return Decimal(format(v, ".15g")) if isinstance(v, float) else Decimal(v)
    if isinstance(v, str):
        try:
            return E.to_decimal(v)
        except E.InputError:
            return None
    return None


def guess_header_row(rows, limit=15):
    """The row (1-based) with the most text cells among the first rows, where the
    next row has data under it."""
    best, best_score = 0, 0
    for i, r in enumerate(rows[:limit]):
        texts = sum(1 for c in r if isinstance(c, str) and c.strip() and _num(c) is None)
        if texts >= 2 and texts > best_score:
            best, best_score = i + 1, texts
    return best


def column_profile(rows, header_row, max_rows=5000, first_data_row=None):
    hdr = rows[header_row - 1] if header_row else []
    width = max((len(r) for r in rows), default=0)
    start = (first_data_row - 1) if first_data_row else header_row
    body = rows[start:start + max_rows]
    cols = []
    for j in range(width):
        vals = [r[j] for r in body if j < len(r) and r[j] is not None and not (isinstance(r[j], str) and not r[j].strip())]
        if not vals:
            continue
        nums = [n for n in (_num(v) for v in vals) if n is not None]
        dates = [v for v in vals if _is_date(v)]
        periods = [v for v in vals if isinstance(v, str) and _PERIOD_TEXT.match(v)]
        codes = [v for v in vals if isinstance(v, str) and _CODE_TEXT.match(v)]
        if dates and len(dates) >= len(vals) * 0.8:
            kind = "дати"
        elif periods and len(periods) >= len(vals) * 0.8:
            kind = "периоди (месец.година)"
        elif codes and len(codes) >= len(vals) * 0.8:
            kind = "номера (с водещи нули)"
        elif nums and len(nums) >= len(vals) * 0.8:
            kind = "числа"
        else:
            kind = "текст"
        distinct = []
        for v in vals:
            s = _show(v, 18)
            if s not in distinct:
                distinct.append(s)
            if len(distinct) >= 4:
                break
        cols.append({"col": tables.col_letter(j), "header": _show(hdr[j], 40) if j < len(hdr) else "",
                     "kind": kind, "filled": len(vals), "sum": sum(nums, Decimal(0)) if kind == "числа" else None,
                     "examples": distinct})
    return cols, len(body)


def main(argv=None):
    _utf8_stdout()
    ap = argparse.ArgumentParser(description="Какво има в изходния файл")
    ap.add_argument("--version", action="version", version=f"scheti {E.plugin_version()}")
    ap.add_argument("input")
    ap.add_argument("--sheet", help="only this sheet (name or number)")
    ap.add_argument("--rows", type=int, default=12, help="how many rows to print")
    ap.add_argument("--from-row", type=int, default=1, help="print rows starting from this one (1-based)")
    ap.add_argument("--full", action="store_true",
                    help="print every non-empty cell of the printed rows, whole (no cutting)")
    ap.add_argument("--header-row", type=int, help="the header row (1-based), if the guess is wrong")
    args = ap.parse_args(argv)

    with open(args.input, "rb") as f:
        head = f.read(64)
    if head.startswith(b"Text Export To BMScety"):
        print("Това вече е файл за импорт в Счетоводство Плюс (BMScety). Проверете го с check_import.py.")
        return 0
    try:
        sheets = tables.load(args.input, sheet=args.sheet)
    except tables.TableError as e:
        print(f"Файлът не може да се прочете: {e}")
        return 2
    print(f"Файл: {args.input} ({os.path.getsize(args.input)} байта), листове: {len(sheets)}")
    for s in sheets:
        print()
        print(f"== Лист „{s.name}“: {len(s.rows)} реда × {s.width} колони {s.note}".rstrip())
        if not s.rows:
            continue
        layout = presets.detect(s)
        if layout:
            print(f"Разпознат формат: {presets.LAYOUT_TITLES[layout]}")
            if layout in presets.LAYOUT_KIND:
                print(f"  → convert.py го чете сам (вид: {presets.LAYOUT_KIND[layout]}); ЕИК на фирмата от B1: "
                      f"{presets.cell_text(s.rows[0][1]) if len(s.rows[0]) > 1 else '—'}")
        shown = 0
        width, limit = (10 ** 6, 10 ** 6) if args.full else (24, 16)
        for i, r in enumerate(s.rows):
            if i + 1 < args.from_row:
                continue
            if shown >= args.rows:
                break
            cells = [(tables.col_letter(j), _show(v, width)) for j, v in enumerate(r)
                     if v is not None and str(v).strip()]
            if not cells:
                continue
            shown += 1
            print(f"  ред {i + 1}: " + " | ".join(f"{c}={v}" for c, v in cells[:limit])
                  + (f" | … (+{len(cells) - limit}; --full за всички)" if len(cells) > limit else ""))
        header_row = args.header_row if args.header_row is not None else (3 if layout else guess_header_row(s.rows))
        cols, n = column_profile(s.rows, header_row, first_data_row=presets.FIRST_DATA_ROW if layout else None)
        print(f"Колони (заглавия от ред {header_row or '—'}, данни: {n} реда):")
        for c in cols:
            extra = f", сума {E.money(c['sum'])}" if c["sum"] is not None else ""
            print(f"  {c['col']:>3} {c['header'][:40]:40s} {c['kind']}, попълнени {c['filled']}{extra}"
                  f" — напр. {', '.join(c['examples'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
