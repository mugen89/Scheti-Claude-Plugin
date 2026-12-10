#!/usr/bin/env python3
"""build — documents JSON → the import file for Счетоводство Плюс.

    python build.py documents.json --out prodazhbi.txt
    python build.py documents.json --profile scheti-clients/201654603/profile.json --out f.txt
    python build.py documents.json --check            # report only, no file

The kind (sales / purchases / protocols) is the file's "kind" (or --kind).
Settings come from: built-in defaults ← the client profile ← the file's
"settings" ← each document's own fields. With no --profile, the profile of the
file's company ЕИК is used when scheti-clients/<ЕИК>/profile.json exists (next to
the documents file or in the current folder).

A document with an error is not written, and with errors no file is written at
all unless --skip-invalid (then the good documents are written and the report
lists the rest). The written file is read back and checked before the report.

Exit code: 0 written and clean · 1 errors · 2 the input cannot be used.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scheti_engine as E  # noqa: E402


def _utf8_stdout():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def find_profile(data, documents_path):
    eik = E.extract_digits(str(((data.get("company") or {}).get("eik")) or ""))
    if not eik:
        return None
    for base in (os.path.dirname(os.path.abspath(documents_path)), os.getcwd()):
        d = base
        for _ in range(4):
            p = os.path.join(d, "scheti-clients", eik, "profile.json")
            if os.path.exists(p):
                return p
            parent = os.path.dirname(d)
            if parent == d:
                break
            d = parent
    return None


def load_json(path, what):
    try:
        with open(path, encoding="utf-8-sig") as f:
            return json.load(f)
    except FileNotFoundError:
        raise SystemExit(f"{what}: файлът не съществува — {path}")
    except json.JSONDecodeError as e:
        raise SystemExit(f"{what}: невалиден JSON ({e.msg}, ред {e.lineno}, позиция {e.colno}) — {path}")


def self_check(result):
    """Read the written bytes back like Счетоводство Плюс would: structure, balance."""
    parsed = E.read_import_file(result.data)
    problems = list(parsed["problems"])
    if len(parsed["documents"]) != result.written:
        problems.append(f"прочетени {len(parsed['documents'])} документа, записани {result.written}")
    return problems


def main(argv=None):
    _utf8_stdout()
    ap = argparse.ArgumentParser(description="Документи (JSON) → файл за импорт в Счетоводство Плюс")
    ap.add_argument("--version", action="version", version=f"scheti {E.plugin_version()}")
    ap.add_argument("documents", help="documents JSON (scheti-documents/1)")
    ap.add_argument("--kind", choices=["sales", "purchases", "protocols"])
    ap.add_argument("--profile", help="client profile JSON (scheti-profile/1)")
    ap.add_argument("--no-profile", action="store_true", help="do not look for a client profile")
    ap.add_argument("--out", help="the .txt to write (default: next to the documents file)")
    ap.add_argument("--skip-invalid", action="store_true", help="write the good documents even if some have errors")
    ap.add_argument("--check", action="store_true", help="report only, write nothing")
    ap.add_argument("--json", action="store_true", help="also print the result as JSON")
    args = ap.parse_args(argv)

    data = load_json(args.documents, "документи")
    if not isinstance(data, dict):
        print("документи: очаква се JSON обект с „documents“")
        return 2
    kind = args.kind or data.get("kind")
    if kind not in ("sales", "purchases", "protocols"):
        print("не е ясно какъв е файлът: посочете --kind sales | purchases | protocols (или „kind“ в JSON)")
        return 2
    profile, profile_path = None, None
    if args.profile:
        profile_path = args.profile
    elif not args.no_profile:
        profile_path = find_profile(data, args.documents)
    if profile_path:
        profile = load_json(profile_path, "профил")

    try:
        result = E.build(kind, data, profile=profile, skip_invalid=args.skip_invalid)
    except E.InputError as e:
        print(f"Грешка: {e}")
        return 2

    out = None
    if result.data and not args.check:
        out = args.out or os.path.splitext(os.path.abspath(args.documents))[0] + ".txt"
        os.makedirs(os.path.dirname(os.path.abspath(out)) or ".", exist_ok=True)
        with open(out, "wb") as f:
            f.write(result.data)
    print(E.report(result, out))
    print(f"Плъгин scheti {E.plugin_version()}")
    if profile_path:
        print(f"Профил на клиента: {profile_path}")
    if result.data:
        problems = self_check(result)
        if problems:
            print("Проверка на записания файл — ПРОБЛЕМИ:")
            for p in problems:
                print(f"  ✗ {p}")
        else:
            print("Проверка на записания файл: структурата е наред, всички статии се балансират.")
    elif args.check and not result.errors:
        print("(--check: файлът не е записан)")
    if args.json:
        print(json.dumps(result.as_dict(), ensure_ascii=False, indent=1, default=str))
    if result.errors:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
