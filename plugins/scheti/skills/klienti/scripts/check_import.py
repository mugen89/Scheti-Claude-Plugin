#!/usr/bin/env python3
"""check_import — read a Счетоводство Плюс import file (BMScety V3.0 / V2.0) and
say what is in it: documents, totals per VAT-diary column, and every problem
(wrong encoding, an unbalanced statement, a broken row).

    python check_import.py prodazhbi.txt
    python check_import.py prodazhbi.txt --documents          # one line per document
    python check_import.py new.txt --compare old.txt          # what differs between two files

Use it on the file build.py wrote, on a file from another program the user wants
explained, or to compare the plugin's file with one the web application wrote.
"""
from __future__ import annotations

import argparse
import os
import sys
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scheti_engine as E  # noqa: E402


def _utf8_stdout():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def statement_line(st):
    """One статия of a document outside the diaries (a bank statement, „Счетоводна справка“): the accounts, the
    amount, the quantities and its comment."""
    def side(letter):
        return " + ".join(f"{b['account']}{'/' + b['sub'] if b['sub'] else ''}{' п.' + b['pnomer'] if b['pnomer'] else ''}"
                          + (f" {E.money(b['amount'])}" if sum(1 for x in st["blocks"] if x["side"] == letter) > 1 else "")
                          + (f" (к-во {E.quantity_text(b['quantity'])})" if b.get("quantity") else "")
                          for b in st["blocks"] if b["side"] == letter)
    return f"  {st['no']:>4}. {E.money(st['debit'])}: Дт {side('D')} / Кт {side('K')} ({st['operation']}) — {st.get('comment', '')}"


def doc_line(d):
    h = d["header"] or {}
    st = d["statements"][0] if d["statements"] else None
    amount = st["debit"] if st else Decimal(0)
    paid = not E.outside_diaries(h.get("doc_type")) and any(s["no"] == "2" for s in d["statements"])
    cash = " · в брой" if paid else ""                             # статия 2 of an invoice is its payment
    diary = ""
    if d["prod"]:
        diary += f" · продажби вид {d['prod']['ddsvid'] or '—'}"
    if d["pok"]:
        diary += f" · покупки вид {d['pok']['ddsvid'] or '—'}"
    return (f"  {d['seq']:>4}. вид {h.get('doc_type')} № {h.get('number')} от {h.get('date')} "
            f"(сч. {h.get('accounting_date')}, папка {h.get('folder')}) {h.get('name')} [{h.get('id')}] "
            f"— {E.money(amount)}{cash}{diary}")


def compare(a_raw, b_raw, a_name, b_name):
    a, b = a_raw.split(b"\r\n"), b_raw.split(b"\r\n")
    if a_raw == b_raw:
        return [f"Файловете са еднакви байт по байт ({len(a_raw)} байта)."]
    out = [f"Файловете се различават ({a_name}: {len(a_raw)} байта, {b_name}: {len(b_raw)} байта)."]
    shown = 0
    for i in range(max(len(a), len(b))):
        x = a[i] if i < len(a) else None
        y = b[i] if i < len(b) else None
        if x != y:
            out.append(f"  ред {i + 1}:")
            out.append(f"    {a_name}: {x.decode('cp1251', 'replace') if x is not None else '(няма)'}")
            out.append(f"    {b_name}: {y.decode('cp1251', 'replace') if y is not None else '(няма)'}")
            shown += 1
            if shown >= 10:
                out.append("  … (показани са първите 10 разлики)")
                break
    return out


def main(argv=None):
    _utf8_stdout()
    ap = argparse.ArgumentParser(description="Проверка на файл за импорт в Счетоводство Плюс")
    ap.add_argument("--version", action="version", version=f"scheti {E.plugin_version()}")
    ap.add_argument("file")
    ap.add_argument("--documents", action="store_true", help="list every document")
    ap.add_argument("--compare", help="another import file to compare with")
    args = ap.parse_args(argv)
    with open(args.file, "rb") as f:
        raw = f.read()
    parsed = E.read_import_file(raw)
    print(E.read_report(parsed, args.file))
    if args.documents:
        print("Документи:")
        for d in parsed["documents"]:
            if parsed["kind"] in E.NO_DIARY_KINDS:
                print(f"  вид {d['header']['doc_type']} № {d['header']['number']} от {d['header']['date']}:")
                print("\n".join(map(statement_line, d["statements"])))
            else:
                print(doc_line(d))
    if args.compare:
        with open(args.compare, "rb") as f:
            other = f.read()
        print()
        for line in compare(raw, other, os.path.basename(args.file), os.path.basename(args.compare)):
            print(line)
    return 1 if parsed["problems"] else 0


if __name__ == "__main__":
    sys.exit(main())
