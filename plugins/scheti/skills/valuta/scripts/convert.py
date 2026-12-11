#!/usr/bin/env python3
"""convert — a source table → documents JSON for build.py.

    python convert.py export.xlsx --out documents.json                 # AI Accounting export, found by itself
    python convert.py matra.xls --mapping razhodi-matra.mapping.json --out documents.json
    python convert.py file.csv --mapping m.json --show 5               # also print 5 documents

An AI Accounting export („Експорт Продажби / Разходи / Чуждестранни“) is read
by the built-in reader, exactly like the web application reads it. Anything else
needs a mapping (references/mapping-format.md) — write one after inspect_input.py.

The summary lists the documents, the totals per diary column, and every row that
could not be used. Exit code: 0 · 1 rows or documents were left out · 2 failure.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scheti_engine as E  # noqa: E402
import tables  # noqa: E402
import presets  # noqa: E402
import mapping as M  # noqa: E402


def _utf8_stdout():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def _d(v):
    try:
        return E.to_decimal(v) or Decimal(0)
    except E.InputError:
        return Decimal(0)


def _type_code(v):
    try:
        return int(str(v).strip())
    except (TypeError, ValueError):
        return None


def _negative_types(data):
    s = data.get("settings") or {}
    if s.get("negative_doc_types") is not None:
        return {int(x) for x in s["negative_doc_types"]}
    return {int(x) for x in (E.DEFAULT_SETTINGS.get(data["kind"], {}).get("negative_doc_types") or [])}


def summary(data):
    kind, docs = data["kind"], data["documents"]
    out = [f"Документи: {len(docs)} ({E.KIND_TITLES.get(kind, kind)})"]
    if kind == "protocols":
        base = sum((_d(d.get("base")) for d in docs), Decimal(0))
        tax = sum((_d(d.get("tax")) for d in docs if d.get("tax") is not None), Decimal(0))
        grounds = {}
        for d in docs:
            grounds[d.get("ground") or "(по подразбиране)"] = grounds.get(d.get("ground") or "(по подразбиране)", 0) + 1
        out.append(f"  основа {E.money(base)}" + (f", данък (където е даден) {E.money(tax)}" if tax else ""))
        out.append("  основания: " + ", ".join(f"{k} {v}" for k, v in grounds.items()))
        return "\n".join(out)
    n_lines = sum(len(d.get("lines") or []) for d in docs)
    by = {}
    key = "category" if kind == "sales" else "treatment"
    tot = [Decimal(0)] * 3
    negative = _negative_types(data)
    turned = 0
    for d in docs:
        neg = _type_code(d.get("doc_type")) in negative
        if neg and any(_d(l.get(f)) > 0 for l in d.get("lines") or [] for f in ("net", "vat", "total")
                       if l.get(f) is not None):
            turned += 1
        for l in d.get("lines") or []:
            k = l.get(key) or d.get(key) or "(няма)"
            b = by.setdefault(k, [Decimal(0)] * 3)
            for i, f in enumerate(("net", "vat", "total")):
                v = _d(l.get(f)) if l.get(f) is not None else (_d(l.get("net")) + _d(l.get("vat")) if f == "total" else Decimal(0))
                if neg:
                    v = -abs(v)       # as the file will book it
                b[i] += v
                tot[i] += v
    out.append(f"  редове: {n_lines}; ДО {E.money(tot[0])} · ДДС {E.money(tot[1])} · общо {E.money(tot[2])}")
    if turned:
        out.append(f"  (сумите са със знака, с който ще се запишат: {turned} документа от вид "
                   f"{', '.join(str(t) for t in sorted(negative))} са дадени положителни и се записват с минус)")
    title = "колона в дневника" if kind == "sales" else "ДДС третиране"
    for k, (n, v, t) in sorted(by.items(), key=lambda kv: str(kv[0])):
        label = (E.SALES_CATEGORIES.get(k, (0, 0, 0, 0, k))[4] if kind == "sales"
                 else E.PURCHASE_TREATMENT_LABELS.get(k, k))
        out.append(f"    {title} {k} — {label}: ДО {E.money(n)}, ДДС {E.money(v)}, общо {E.money(t)}")
    cash = sum(1 for d in docs if d.get("cash"))
    types = {}
    for d in docs:
        types[str(d.get("doc_type"))] = types.get(str(d.get("doc_type")), 0) + 1
    out.append("  видове документи: " + ", ".join(f"{k} × {v}" for k, v in sorted(types.items()))
               + (f"; в брой: {cash}" if cash else ""))
    return "\n".join(out)


def main(argv=None):
    _utf8_stdout()
    ap = argparse.ArgumentParser(description="Таблица → документи (JSON)")
    ap.add_argument("--version", action="version", version=f"scheti {E.plugin_version()}")
    ap.add_argument("input")
    ap.add_argument("--mapping", help="scheti-mapping/1 JSON")
    ap.add_argument("--preset", choices=sorted(presets.LAYOUT_KIND), help="force a built-in reader")
    ap.add_argument("--sheet", help="sheet name or number (built-in readers)")
    ap.add_argument("--out", help="documents JSON to write (default: <input>.documents.json)")
    ap.add_argument("--company-eik", help="the company's ЕИК, if the source does not have it")
    ap.add_argument("--as", dest="as_kind", choices=["protocols"],
                    help="protocols: one протокол per foreign-supplier purchase (an AI Accounting "
                         "foreign export, or a purchases documents JSON)")
    ap.add_argument("--show", type=int, default=0, help="print the first N documents")
    args = ap.parse_args(argv)

    if args.input.lower().endswith(".json"):
        # a documents JSON (e.g. the purchases one) → protocols
        with open(args.input, encoding="utf-8-sig") as f:
            src = json.load(f)
        if args.as_kind != "protocols" or src.get("kind") != "purchases":
            print("От документи (JSON) може само: покупки → протоколи (--as protocols).")
            return 2
        data, notes = presets.purchases_to_protocols(src)
        return finish(args, data, notes, "протоколи от документите за покупки")
    try:
        sheets = tables.load(args.input)
    except tables.TableError as e:
        print(f"Файлът не може да се прочете: {e}")
        return 2
    try:
        if args.mapping:
            with open(args.mapping, encoding="utf-8-sig") as f:
                m = json.load(f)
            data, notes = M.apply(m, sheets)
            how = f"описание „{m.get('name') or os.path.basename(args.mapping)}“"
        else:
            sheet = sheets[0]
            if args.sheet:
                sheet = tables.load(args.input, sheet=args.sheet)[0]
            layout = args.preset or presets.detect(sheet)
            if layout is None:
                print("Форматът не е разпознат като експорт от AI Accounting. Разгледайте файла с "
                      "inspect_input.py и опишете колоните в mapping (references/mapping-format.md).")
                return 2
            data, notes = presets.read_preset(layout, sheet)
            how = presets.LAYOUT_TITLES.get(layout, layout)
    except (M.MappingError, E.InputError, json.JSONDecodeError) as e:
        print(f"Грешка: {e}")
        return 2
    if args.as_kind == "protocols":
        if data["kind"] != "purchases":
            print("--as protocols е за покупки от чуждестранни доставчици (напр. „Експорт Чуждестранни“).")
            return 2
        data, more = presets.purchases_to_protocols(data)
        notes = notes + more
        how += " → протоколи за самоначисляване"
    return finish(args, data, notes, how)


def finish(args, data, notes, how):
    if args.company_eik:
        data["company"] = {"eik": args.company_eik}
    if not args.input.lower().endswith(".json"):
        # where the rows came from: build.py's review workbook shows them beside the documents
        data.setdefault("source", {})["file"] = os.path.abspath(args.input)
    out = args.out or os.path.splitext(os.path.abspath(args.input))[0] + ".documents.json"
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    print(f"Прочетено: {args.input}")
    print(f"  как: {how}")
    eik = (data.get("company") or {}).get("eik")
    print(f"  фирма (ЕИК): {eik or '— няма във файла (добавете --company-eik или от профила)'}")
    print(summary(data))
    if notes:
        print(f"Бележки ({len(notes)}):")
        for n in notes:
            print(f"  ! {n}")
    for d in data["documents"][:args.show]:
        print(json.dumps(d, ensure_ascii=False))
    print(f"Документите са записани в: {out}")
    return 1 if notes and any("не е прехвърлен" in n or n.startswith("ред ") for n in notes) else 0


if __name__ == "__main__":
    sys.exit(main())
