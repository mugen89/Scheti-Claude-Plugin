#!/usr/bin/env python3
"""build — documents JSON → the import file for Счетоводство Плюс.

    python build.py documents.json --out prodazhbi.txt
    python build.py documents.json --profile scheti-clients/123456786/profile.json --out f.txt
    python build.py documents.json --check            # report only, no file
    python build.py protokoli.documents.json --last-protocol 0000001311 --out p.txt

The kind (sales / purchases / protocols) is the file's "kind" (or --kind).

Protocols need --last-protocol: the client's last protocol number in
Счетоводство Плюс, asked of the accountant for every file. The protocols are
numbered on from it, with no gap; a number in the documents is written over
(with a note), and one kept in the profile is not used (the user, 14.12.2026:
accountants make protocols by hand between imports, so a remembered number
leaves a gap or a repeat). An earlier_date kept in the profile is not used
either: its dates belong to one month.

Purchases: an invoice from a Bulgarian supplier whose number has letters is an
error (settings.strict_numbers, on here unless the file or the profile turns it
off) — Счетоводство Плюс refused such numbers (the user, 14.12.2026).
Settings come from: built-in defaults ← the client profile ← the file's
"settings" ← each document's own fields. With no --profile, the profile of the
file's company ЕИК is used when scheti-clients/<ЕИК>/profile.json exists (next to
the documents file or in the current folder).

A document with an error is not written, and with errors no file is written at
all unless --skip-invalid (then the good documents are written and the report
lists the rest). The written file is read back and checked before the report.

After the report: the accounts the file books (a table to show the user) and
what is unusual in it (insights.py, references/unusual.md) — against the
client's Сметкоплан and earlier imports when the client is in scheti-clients/.
Beside the .txt build.py writes the review workbook <file>_pregled.xlsx
(review.py): the documents flattened under the import specification's field
names, the accounts, and the client's rows with the document each went into
(--no-excel: none). The file is recorded in the client's history
(scheti-clients/<ЕИК>/history.jsonl, clients.py) when --clients names the
folder or a scheti-clients folder is found beside the documents (--no-record:
not recorded).

Exit code: 0 written and clean · 1 errors · 2 the input cannot be used.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scheti_engine as E  # noqa: E402
import clients  # noqa: E402
import insights  # noqa: E402
import review  # noqa: E402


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


def take_last_protocol(data, profile, value):
    """Number the protocols on from --last-protocol, the number the accountant
    gave for this file. Returns (profile, notes); raises E.InputError without it."""
    value = (value or "").strip()
    if not value:
        raise E.InputError(
            "липсва последният номер на протокол (--last-protocol). Попитайте счетоводителя кой е "
            "последният протокол на клиента в Счетоводство Плюс — за всеки файл: номерата трябва да са "
            "поредни, а между два файла може да има протоколи, направени на ръка. Ако клиентът няма "
            "протоколи досега: --last-protocol 0")
    if not value[-1].isdigit():
        raise E.InputError(f"--last-protocol „{value}“: номерът трябва да завършва с цифри")
    notes = []
    settings = data.get("settings")
    if not isinstance(settings, dict):
        settings = data["settings"] = {}
    numbering = dict(settings.get("numbering") or {})
    before = str(numbering.get("last_used") or "").strip()
    if before and E.normalize_protocol_number(before) != E.normalize_protocol_number(value):
        notes.append(f"последният номер в документите ({before}) е заменен с дадения сега ({value})")
    numbering["last_used"] = value
    settings["numbering"] = numbering
    kept = (((profile or {}).get("protocols") or {}).get("numbering") or {})
    if str(kept.get("last_used") or "").strip():
        notes.append(f"профилът пази последен номер на протокол ({kept['last_used']}) — не се ползва, номерът "
                     f"се пита за всеки файл; махнете го от профила")
        profile = json.loads(json.dumps(profile))
        profile["protocols"]["numbering"].pop("last_used", None)
    if ((profile or {}).get("protocols") or {}).get("earlier_date"):
        # Its dates are the month's: kept in the profile they would move next month's protocols wrongly.
        notes.append("профилът пази earlier_date — не се ползва: датите са на месеца и се дават в настройките "
                     "на файла; махнете го от профила")
        profile = json.loads(json.dumps(profile))
        profile["protocols"].pop("earlier_date", None)
    return profile, notes


def numbering_lines(data, result, last, notes, by_date=False):
    """The numbers written, and what took their place."""
    notes = list(notes)
    lines = []
    if result.data:
        parsed = E.read_import_file(result.data)
        if parsed.get("protocol_numbers"):
            first, final = parsed["protocol_numbers"]
            lines.append(f"Номера на протоколите: {first} – {final} (след последния в Счетоводство Плюс: "
                         f"{E.normalize_protocol_number(last)})")
        documents = data.get("documents") or []
        changed = 0
        for pos, index in enumerate(result.sources or []):
            own = str((documents[index] if index < len(documents) else {}).get("number") or "").strip()
            if own and pos < len(parsed["documents"]) and \
                    E.normalize_protocol_number(own) != parsed["documents"][pos]["header"]["number"]:
                changed += 1
        if changed:
            notes.append(f"{changed} протокол{'а' if changed != 1 else ''} с друг номер в документите — "
                         f"записани са поредните номера")
        notes.extend(parsed.get("remarks") or [])
        if not by_date and any(r.startswith("номерата не следват датите") for r in parsed.get("remarks") or []):
            notes.append('номерирайте по дата: "numbering": {"by_date": true} в настройките')
    lines.extend(f"  ! {n}" for n in notes)
    return lines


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
    ap.add_argument("--excel", help="the review workbook (default: <file>_pregled.xlsx beside the .txt)")
    ap.add_argument("--no-excel", action="store_true", help="no review workbook")
    ap.add_argument("--source", help="the client's file, when it is no longer where convert.py read it")
    ap.add_argument("--clients", help="the scheti-clients folder (default: one found beside the documents)")
    ap.add_argument("--no-record", action="store_true", help="do not record the file in the client's history")
    ap.add_argument("--last-protocol", help="protocols: the client's last protocol number in Счетоводство Плюс — "
                                            "ask the accountant for every file (0: none yet)")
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
    if kind == "purchases":
        # A Bulgarian supplier's invoice number with letters stops the document: the program refused
        # such numbers (the user, 14.12.2026). Off only when the file or the profile says so.
        if not isinstance(data.get("settings"), dict):
            data["settings"] = {}
        if "strict_numbers" not in data["settings"] and \
                "strict_numbers" not in (((profile or {}).get("purchases") or {})):
            data["settings"]["strict_numbers"] = True
    numbering_notes = []
    if kind == "protocols":
        try:
            profile, numbering_notes = take_last_protocol(data, profile, args.last_protocol)
        except E.InputError as e:
            print(f"Грешка: {e}")
            return 2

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
    if kind == "protocols":
        by_date = bool((E.merged_settings("protocols", profile, data.get("settings")).get("numbering") or {})
                       .get("by_date"))
        for line in numbering_lines(data, result, args.last_protocol, numbering_notes, by_date):
            print(line)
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
    insight, root, eik = None, None, E.extract_digits(str(((data.get("company") or {}).get("eik")) or ""))
    if out:
        root = os.path.abspath(args.clients) if args.clients else clients.find_root(args.documents, os.getcwd())
        known = os.path.isdir(os.path.join(root, eik)) if eik else False
        chart = clients.load_chart(root, eik) if known else None
        history = clients.load_history(root, eik, exclude_file=os.path.abspath(out)) if known else None
        insight = insights.analyse(result.data, result.kind, eik, chart, history)
        print("\n".join(insights.report_lines(insight)))
        if eik and not chart and (args.clients or os.path.isdir(root)):
            print("Сметкоплан на клиента: няма — поискайте го (clients.py chart), за да се проверяват сметките.")
        if not args.no_record and eik:
            if args.clients or os.path.isdir(root):
                try:
                    clients.record(root, eik, clients.history_entry(result, insight, out, data,
                                                                    (data.get("source") or {}).get("file"),
                                                                    profile_path))
                    print(f"Записано в историята на клиента: {os.path.join(root, eik)}")
                except OSError as e:
                    print(f"Историята на клиента не е записана: {e}")
            else:
                print("Историята на клиента не е записана: няма папка scheti-clients (--clients <папка> я създава).")
    if out and not args.no_excel:
        xlsx = args.excel or review.default_path(out)
        try:
            path, notes = review.write_review(xlsx, result.data, txt_name=out, documents=data, result=result,
                                              source_file=args.source, insight=insight)
            print(f"Преглед в Excel: {path}")
            for n in notes:
                print(f"  ! {n}")
        except PermissionError:
            print(f"Прегледът в Excel не е записан: {xlsx} е отворен (в Excel?) — затворете го и пуснете пак.")
        except Exception as e:   # the review never stops the import file
            print(f"Прегледът в Excel не е записан: {e}")
    if args.json:
        print(json.dumps(result.as_dict(), ensure_ascii=False, indent=1, default=str))
    if result.errors:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
