#!/usr/bin/env python3
"""feedback — the accountants' feedback on the plugin's work, kept for the developer.

    python feedback.py add entry.json                  # one entry, written by Claude as JSON
    python feedback.py list [--client 201654603] [--json]
    python feedback.py export [--out obratna-vrazka.xlsx] [--since 01.12.2026] [--anonymize]

When the accountant says something is wrong, Claude asks what the right
treatment is, why, and whether it holds for this document, this client or all
clients, fixes what it can — and records it here. export writes the log as
a workbook (and a .json beside it) to send to the plugin's developer.

An entry (JSON; only "what" is required):

    {"type": "грешка",                  грешка | предложение | добре
     "skill": "razhodi",
     "client": {"eik": "201654603", "name": "Примерна фирма ООД"},
     "file": "pokupki_11_2026.txt",     the import file (name only)
     "document": "№ 123 (док. 4)",
     "field": "сметка 602",
     "what": "what was wrong, in the accountant's words",
     "correct": "the right treatment",
     "reason": "why — the rule or the case",
     "scope": "документ",               документ | клиент | всички
     "done": "what was changed: the profile, the file built again …"}

Kept in scheti-clients/_feedback/feedback.jsonl in the working folder (--root
names the scheti-clients folder, as for clients.py).
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scheti_engine as E  # noqa: E402

FOLDER, LOG = "_feedback", "feedback.jsonl"
TYPES = ("грешка", "предложение", "добре")
SCOPES = ("документ", "клиент", "всички")
FIELDS = ["id", "at", "type", "skill", "client_eik", "client_name", "file", "document", "field", "what", "correct",
          "reason", "scope", "done", "plugin"]
TITLES = {"id": "№", "at": "кога", "type": "вид", "skill": "умение", "client_eik": "ЕИК на клиента",
          "client_name": "клиент", "file": "файл", "document": "документ", "field": "поле / сметка",
          "what": "какво не е наред", "correct": "правилното третиране", "reason": "защо (правило, случай)",
          "scope": "важи за", "done": "какво е направено", "plugin": "версия"}


def log_path(root):
    return os.path.join(root, FOLDER, LOG)


def load(root):
    out = []
    try:
        with open(log_path(root), encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        out.append(json.loads(line))
                    except json.JSONDecodeError:
                        continue
    except OSError:
        pass
    return out


def add(root, entry):
    """Check an entry, number it and append it; returns it as kept."""
    if not isinstance(entry, dict):
        raise E.InputError("записът трябва да е JSON обект")
    what = str(entry.get("what") or "").strip()
    if not what:
        raise E.InputError("„what“ (какво не е наред) е задължително")
    kind = str(entry.get("type") or "грешка").strip().lower()
    if kind not in TYPES:
        raise E.InputError(f"„type“ е едно от: {', '.join(TYPES)}")
    scope = str(entry.get("scope") or "").strip().lower()
    if scope and scope not in SCOPES:
        raise E.InputError(f"„scope“ е едно от: {', '.join(SCOPES)}")
    client = entry.get("client") or {}
    if isinstance(client, str):
        client = {"eik": client}
    eik = E.extract_digits(str(client.get("eik") or ""))
    existing = load(root)
    number = 1 + max((int(str(e.get("id", "F-0"))[2:] or 0) for e in existing
                      if str(e.get("id", "")).startswith("F-") and str(e.get("id"))[2:].isdigit()), default=0)
    kept = {
        "id": f"F-{number:04d}",
        "at": _dt.datetime.now().isoformat(timespec="seconds"),
        "type": kind,
        "skill": str(entry.get("skill") or "").strip(),
        "client": {"eik": eik, "name": str(client.get("name") or "").strip()},
        "file": os.path.basename(str(entry.get("file") or "").strip()),
        "document": str(entry.get("document") or "").strip(),
        "field": str(entry.get("field") or "").strip(),
        "what": what,
        "correct": str(entry.get("correct") or "").strip(),
        "reason": str(entry.get("reason") or "").strip(),
        "scope": scope,
        "done": str(entry.get("done") or "").strip(),
        "plugin": E.plugin_version(),
    }
    os.makedirs(os.path.dirname(log_path(root)), exist_ok=True)
    with open(log_path(root), "a", encoding="utf-8") as f:
        f.write(json.dumps(kept, ensure_ascii=False) + "\n")
    return kept


def _flat(e):
    row = {k: e.get(k, "") for k in FIELDS}
    row["client_eik"] = (e.get("client") or {}).get("eik", "")
    row["client_name"] = (e.get("client") or {}).get("name", "")
    return row


def _day(iso):
    try:
        return _dt.datetime.fromisoformat(iso)
    except (TypeError, ValueError):
        return None


def export(root, out, since=None, anonymize=False):
    import xlsx_writer as X
    entries = load(root)
    if since:
        entries = [e for e in entries if (_day(e.get("at")) or _dt.datetime.min).date() >= since]
    rows = [_flat(e) for e in entries]
    if anonymize:
        names = {}
        for r in rows:
            key = r["client_eik"] or r["client_name"]
            if key:
                names.setdefault(key, f"клиент {len(names) + 1}")
                r["client_eik"], r["client_name"] = "", names[key]
    wb = X.Workbook()
    head = wb.style(bold=True, fill="D9E1F2", wrap=True, valign="top", border_bottom=True)
    wrap = wb.style(wrap=True, valign="top")
    fills = {"грешка": wb.style(fill="F8CBAD", wrap=True, valign="top"),
             "предложение": wb.style(fill="FFF2CC", wrap=True, valign="top"),
             "добре": wb.style(fill="C6EFCE", wrap=True, valign="top")}
    ws = wb.add_sheet("Обратна връзка")
    ws.append([TITLES[k] for k in FIELDS], style=head)
    for r in rows:
        values = [r[k] for k in FIELDS]
        values[1] = (_day(r["at"]) or r["at"])
        styles = [wrap] * len(FIELDS)
        styles[2] = fills.get(r["type"], wrap)
        styles[1] = None
        ws.append(values, styles=styles)
    ws.freeze = "B2"
    ws.filter = (1, 1, len(FIELDS))
    widths = {"id": 8, "at": 16, "type": 12, "skill": 12, "client_eik": 14, "client_name": 24, "file": 24,
              "document": 22, "field": 16, "what": 45, "correct": 45, "reason": 40, "scope": 10, "done": 35,
              "plugin": 9}
    for i, k in enumerate(FIELDS, start=1):
        ws.widths[i] = widths[k]
    wn = wb.add_sheet("За разработчика")
    bold = wb.style(bold=True)
    counts = {t: sum(1 for r in rows if r["type"] == t) for t in TYPES}
    for k, v in (("Записи", f"{len(rows)} — " + ", ".join(f"{t}: {n}" for t, n in counts.items() if n)),
                 ("Изведено", _dt.datetime.now().strftime("%d.%m.%Y %H:%M") + f" · плъгин scheti {E.plugin_version()}"),
                 ("От дата", E.fmt_date(since) if since else "всички"),
                 ("Клиенти", "заменени с „клиент 1, 2…“" if anonymize else
                  "с имена и ЕИК — файлът е за вътрешно ползване в офиса")):
        wn.append([k, v], styles=[bold, wrap])
    wn.widths.update({1: 16, 2: 90})
    wb.save(out)
    json_path = os.path.splitext(out)[0] + ".json"
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump({"format": "scheti-feedback/1", "plugin": E.plugin_version(), "anonymized": anonymize,
                   "entries": rows}, f, ensure_ascii=False, indent=1)
    return out, json_path, len(rows)


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    import clients
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--version", action="version", version=f"scheti {E.plugin_version()}")
    sub = ap.add_subparsers(dest="command", required=True)
    p = sub.add_parser("add", help="запиши една обратна връзка (JSON файл)")
    p.add_argument("entry", help="JSON файл със записа")
    p.add_argument("--root")
    p = sub.add_parser("list", help="записите")
    p.add_argument("--client", help="само за този ЕИК")
    p.add_argument("--root")
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("export", help="Excel (и .json) за разработчика")
    p.add_argument("--out", help="по подразбиране obratna-vrazka_<дата>.xlsx в текущата папка")
    p.add_argument("--since", help="само от тази дата (дд.мм.гггг)")
    p.add_argument("--anonymize", action="store_true", help="без имена и ЕИК на клиентите")
    p.add_argument("--root")
    args = ap.parse_args(argv)
    root = os.path.abspath(args.root) if args.root else clients.find_root(os.getcwd())
    try:
        if args.command == "add":
            with open(args.entry, encoding="utf-8-sig") as f:
                try:
                    entry = json.load(f)
                except json.JSONDecodeError as e:
                    raise E.InputError(f"невалиден JSON ({e.msg}, ред {e.lineno})")
            kept = add(root, entry)
            print(f"Записано: {kept['id']} — {log_path(root)}")
        elif args.command == "list":
            entries = load(root)
            if args.client:
                eik = E.extract_digits(args.client)
                entries = [e for e in entries if (e.get("client") or {}).get("eik") == eik]
            if args.json:
                print(json.dumps(entries, ensure_ascii=False, indent=1))
            elif not entries:
                print(f"Няма записана обратна връзка ({log_path(root)}).")
            else:
                print(f"Обратна връзка: {len(entries)} ({log_path(root)})")
                for e in entries:
                    c = e.get("client") or {}
                    print(f"  {e.get('id')} {str(e.get('at', ''))[:10]} {e.get('type')} · {e.get('skill') or '—'} · "
                          f"{c.get('name') or c.get('eik') or 'без клиент'}: {e.get('what')}"
                          + (f" → {e['correct']}" if e.get("correct") else ""))
        elif args.command == "export":
            since = E.to_date(args.since, "--since") if args.since else None
            out = args.out or os.path.join(os.getcwd(), f"obratna-vrazka_{_dt.date.today():%Y-%m-%d}.xlsx")
            path, json_path, n = export(root, out, since, args.anonymize)
            print(f"Изведени {n} записа: {os.path.abspath(path)} (и {os.path.basename(json_path)})")
    except E.InputError as e:
        print(f"Грешка: {e}")
        return 2
    except PermissionError:
        print("Файлът не може да се запише — отворен ли е в Excel? Затворете го и опитайте пак.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
