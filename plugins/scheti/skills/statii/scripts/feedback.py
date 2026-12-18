#!/usr/bin/env python3
"""feedback — the accountants' feedback on the plugin's work, kept for the developer.

    python feedback.py add entry.json                  # one entry, written by Claude as JSON
    python feedback.py list [--client 123456786] [--json]
    python feedback.py export [--out obratna-vrazka.xlsx] [--since 01.12.2026] [--anonymize] [--hide текст …]

When the accountant says something is wrong, Claude asks what the right
treatment is, why, and whether it holds for this document, this client or all
clients, fixes what it can — and records it here. export writes the log as
a workbook (and a .json beside it) to send to the plugin's developer.

An entry (JSON; only "what" is required):

    {"type": "грешка",                  грешка | предложение | добре
     "skill": "razhodi",
     "client": {"eik": "123456786", "name": "Примерна фирма ООД"},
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

--anonymize is for a log that leaves the office: every client becomes
„клиент 1, 2 …“ — in its own columns and wherever its name (whole, without
the legal form, its first word, in Latin letters) or its ЕИК is in a text;
file names become „файл 1, 2 …“; any other number of 9–13 digits (ЕИК, ДДС №,
ЕГН, invoice) becomes „[номер]“. Names of partners and persons in the texts
cannot be found by a script: read the export and hide them with --hide.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import re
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


LEGAL_FORMS = {"ад", "еад", "оод", "еоод", "ет", "сд", "кд", "кда", "дззд", "ad", "ead", "ood", "eood", "et",
               "ltd", "llc", "gmbh", "sa", "srl", "bv", "nv", "inc", "ag", "plc"}
GENERIC_WORDS = {"фирма", "компания", "търговска", "дружество", "агенция", "група", "клиент"}
# Words of a file name that say what the file is, not whose: the rest of a client's file
# names (its short name, a town) is hidden like its name.
FILE_WORDS = GENERIC_WORDS | {
    "импорт", "експорт", "протоколи", "протокол", "покупки", "продажби", "приходи", "разходи", "преглед", "файл",
    "дневник", "дневници", "фактури", "чуждестранни", "ддс", "месец", "общо", "справка", "нов", "нова", "ново",
    "копие", "версия", "окончателен", "окончателна", "тест", "проба", "сметки", "счети", "счетоводство", "плюс",
    "обратна", "връзка", "плъгин", "анонимна", "януари", "февруари", "март", "април", "май", "юни", "юли",
    "август", "септември", "октомври", "ноември", "декември",
    "import", "export", "protokoli", "pokupki", "prodazhbi", "prihodi", "razhodi", "pregled", "fail", "file",
    "dnevnik", "fakturi", "copy", "final", "test", "new", "scheti", "plus", "obratna", "vrazka", "documents",
    "mapping", "profile", "yanuari", "fevruari", "mart", "april", "may", "yuni", "yuli", "avgust", "septemvri",
    "oktomvri", "noemvri", "dekemvri", "eur", "bgn", "usd", "gbp", "chf", "txt", "xlsx", "json", "csv", "pdf"}
TRANSLIT = {"а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ж": "zh", "з": "z", "и": "i", "й": "y",
            "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u",
            "ф": "f", "х": "h", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "sht", "ъ": "a", "ь": "y", "ю": "yu", "я": "ya"}
FILE_NAME = re.compile(r"[^\s\"'„“”«»()\[\]<>|,;]+\.(?:txt|xlsx|xlsm|xls|csv|json|pdf|xml|docx|doc)\b", re.IGNORECASE)
NUMBER = re.compile(r"(?<!\w)(?:[A-Za-z]{2})?(\d{9,13})(?!\w)")
TEXT_FIELDS = ("document", "field", "what", "correct", "reason", "done")


def _latin(text):
    return "".join(TRANSLIT.get(ch.lower(), ch) for ch in text)


def name_variants(name):
    """How a client's name may stand in a text: whole, without the legal form, each
    of its words of 4 letters or more (not a generic one), its initials (3 or more),
    and each in Latin letters."""
    name = " ".join(re.sub(r"[„“”\"«»]", " ", str(name or "")).split())
    core = [w.strip(".,") for w in name.split(" ") if w.strip(".,").casefold() not in LEGAL_FORMS]
    core = [w for w in core if w]
    found = {name, " ".join(core)}
    found |= {w for w in core if len(w) >= 4 and w.casefold() not in GENERIC_WORDS}
    if len(core) >= 3:
        found.add("".join(w[0] for w in core).upper())
    found |= {_latin(v) for v in list(found)}
    return {v for v in found if len(v) >= 3 and v.casefold() not in GENERIC_WORDS}


def file_words(name):
    """The words of a file name that are not about the file's kind (a short name, a town)."""
    stem = os.path.splitext(os.path.basename(str(name or "")))[0]
    return {t for t in re.split(r"[\W\d_]+", stem) if len(t) >= 3 and t.casefold() not in FILE_WORDS}


class _Anonymizer:
    """Clients → „клиент N“, files → „файл N“, numbers → „[номер]“, the texts to hide → „[скрито]“."""

    def __init__(self, root, hide=()):
        self.root, self.hide = root, [h for h in (str(x).strip() for x in hide) if h]
        self.labels, self.eiks, self.names, self.files = {}, {}, {}, {}

    def client(self, eik, name, files=()):
        key = eik or name
        if not key:
            return ""
        label = self.labels.setdefault(key, f"клиент {len(self.labels) + 1}")
        for f in files:
            for w in file_words(f):
                self.names.setdefault(w.casefold(), label)
        names = [name] if name else []
        if eik:
            self.eiks[eik] = label
            try:
                import clients
                names += clients.client_names(self.root, eik, clients.load_history(self.root, eik),
                                              clients._read_json(os.path.join(self.root, eik, "profile.json")))
            except Exception:       # the registry is a help here, never a reason to fail
                pass
        for n in names:
            for v in name_variants(n):
                self.names.setdefault(v.casefold(), label)
        return label

    def file(self, name):
        key = os.path.basename(name).casefold()
        if key not in self.files:
            self.files[key] = f"файл {len(self.files) + 1}{os.path.splitext(key)[1]}"
        return self.files[key]

    def text(self, s):
        if not s:
            return s
        s = FILE_NAME.sub(lambda m: self.file(m.group(0)), s)
        for h in self.hide:
            s = re.sub(re.escape(h), "[скрито]", s, flags=re.IGNORECASE)
        for v, label in sorted(self.names.items(), key=lambda kv: -len(kv[0])):
            tail = r"\w{0,3}" if " " not in v else ""        # „Алфата“, „Алфа-та“ — the article
            s = re.sub(rf"(?<!\w){re.escape(v)}{tail}(?!\w)", label, s, flags=re.IGNORECASE)
        s = re.sub(r"(клиент \d+)(?:\s+\1(?!\d))+", r"\1", s)        # „АБВ Ямбол“ → one label, not two
        return NUMBER.sub(lambda m: f"[ЕИК на {self.eiks[m.group(1)]}]" if m.group(1) in self.eiks else "[номер]", s)


def export(root, out, since=None, anonymize=False, hide=()):
    import xlsx_writer as X
    entries = load(root)
    if since:
        entries = [e for e in entries if (_day(e.get("at")) or _dt.datetime.min).date() >= since]
    rows = [_flat(e) for e in entries]
    if anonymize or hide:
        an = _Anonymizer(root, hide)
        if anonymize:
            files_of = {}
            for r in rows:
                files_of.setdefault(r["client_eik"] or r["client_name"], []).append(r["file"])
            for r in rows:
                files = files_of.get(r["client_eik"] or r["client_name"], ())
                r["client_eik"], r["client_name"] = "", an.client(r["client_eik"], r["client_name"], files)
            for r in rows:
                r["file"] = an.file(r["file"]) if r["file"] else ""
        for r in rows:
            for k in TEXT_FIELDS + (() if anonymize else ("file",)):
                r[k] = an.text(r[k]) if anonymize else _hide_only(an, r[k])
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
                 ("Клиенти", "заменени с „клиент 1, 2…“, и в текстовете; файловете — „файл 1, 2…“; номерата "
                  "от 9–13 цифри — „[номер]“. Имена на контрагенти и лица в текстовете скриптът не намира сам: "
                  f"скрити ръчно (--hide) — {len(hide)}." if anonymize else
                  "с имена и ЕИК — файлът е за вътрешно ползване в офиса")):
        wn.append([k, v], styles=[bold, wrap])
    wn.widths.update({1: 16, 2: 90})
    wb.save(out)
    json_path = os.path.splitext(out)[0] + ".json"
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump({"format": "scheti-feedback/1", "plugin": E.plugin_version(), "anonymized": anonymize,
                   "entries": rows}, f, ensure_ascii=False, indent=1)
    return out, json_path, len(rows)


def _hide_only(an, s):
    for h in an.hide:
        s = re.sub(re.escape(h), "[скрито]", s or "", flags=re.IGNORECASE)
    return s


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
    p.add_argument("--anonymize", action="store_true",
                   help="без имената и ЕИК на клиентите, без имената на файловете и без номерата")
    p.add_argument("--hide", action="append", default=[], metavar="ТЕКСТ",
                   help="текст, който да не излиза (име на контрагент, лице…); може няколко пъти")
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
            path, json_path, n = export(root, out, since, args.anonymize, args.hide)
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
