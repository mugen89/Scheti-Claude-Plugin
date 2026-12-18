#!/usr/bin/env python3
"""clients — the clients worked with: who they are, what was converted, their Сметкоплан.

    python clients.py list                                   # every client in scheti-clients/
    python clients.py show 123456786                         # one client: profile, conversions, accounts, Сметкоплан
    python clients.py chart 123456786 --file smetkoplan.xlsx # keep the client's Сметкоплан (chart of accounts)
    python clients.py chart 123456786 --file smetkoplan.xlsx --account-col A --name-col B --first-row 2
    python clients.py name 123456786 "Примерна фирма ООД"    # the client's name, when no import file gives it

Everything is kept in the user's working folder, one folder per client ЕИК
(the ЕИК is the BULSTAT line of every import file — clients never mix):

    scheti-clients/
      123456786/
        profile.json        the client's settings and decisions (profile-format.md)
        history.jsonl       one line per import file build.py wrote: kind, documents,
                            ledger totals, the accounts it booked, what was unusual
        smetkoplan.json     the client's Сметкоплан, when the accountant gave it
        client.json         the client's name, when no import file gives it
        ibans.json          whose the IBANs in the client's bank statements are (bank.py)
        *.mapping.json      column mappings of the client's sources
      _feedback/            the accountants' feedback (feedback.py)
      _rates/               БНБ's rates already fetched (lookup.py)

--root names the scheti-clients folder; by default the nearest one in the
current folder or up to 3 folders above, else ./scheti-clients.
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
import operations  # noqa: E402

FOLDER = "scheti-clients"
HISTORY, CHART, PROFILE = "history.jsonl", "smetkoplan.json", "profile.json"
KIND_WORDS = {"sales": "продажби", "purchases": "покупки", "protocols": "протоколи", "bank": "банка"}


def find_root(*starts):
    """The scheti-clients folder: the nearest existing one from each start (a
    file or folder) up to 3 folders above, else <first start>/scheti-clients."""
    starts = [s for s in starts if s] or [os.getcwd()]
    for start in starts:
        d = os.path.abspath(start)
        if os.path.isfile(d):
            d = os.path.dirname(d)
        for _ in range(4):
            if os.path.basename(d) == FOLDER and os.path.isdir(d):
                return d
            p = os.path.join(d, FOLDER)
            if os.path.isdir(p):
                return p
            parent = os.path.dirname(d)
            if parent == d:
                break
            d = parent
    first = os.path.abspath(starts[0])
    if os.path.isfile(first):
        first = os.path.dirname(first)
    return os.path.join(first, FOLDER)


def eik_of(value):
    eik = E.extract_digits(str(value or ""))
    if len(eik) not in (9, 10, 13):
        raise E.InputError(f"„{value}“ не е ЕИК (9 или 13 цифри; 10 за физическо лице)")
    return eik


def client_dir(root, eik, create=False):
    d = os.path.join(root, eik_of(eik))
    if create:
        os.makedirs(d, exist_ok=True)
    return d


def _read_json(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return None


def _write_json(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


# ----------------------------------------------------------------------------- history
def load_history(root, eik, exclude_file=None):
    """The client's conversions, oldest first; exclude_file leaves out the
    entry of that import file (a file built again is compared with the rest)."""
    path = os.path.join(root, eik_of(eik), HISTORY)
    out = []
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    entry = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if exclude_file and _same_file(entry.get("file_path"), exclude_file):
                    continue
                out.append(entry)
    except OSError:
        pass
    return out


def _same_file(a, b):
    return bool(a and b) and os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def record(root, eik, entry):
    """Add a conversion to the client's history. An entry for the same import
    file replaces the earlier one (a file built again)."""
    d = client_dir(root, eik, create=True)
    path = os.path.join(d, HISTORY)
    kept = [e for e in load_history(root, eik) if not _same_file(e.get("file_path"), entry.get("file_path"))]
    kept.append(entry)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        for e in kept:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
    os.replace(tmp, path)
    return path


def history_entry(result, insight, txt_path, documents=None, source_file=None, profile_path=None):
    """What build.py records for one written file."""
    read = E.read_import_file(result.data)
    dates = sorted(E.to_date(d["header"]["date"], "дата") for d in read["documents"]
                   if d["header"] and _is_date(d["header"]["date"]))
    company = ((documents or {}).get("company") or {})
    return {
        "at": _dt.datetime.now().isoformat(timespec="seconds"),
        "kind": result.kind,
        "file": os.path.basename(txt_path),
        "file_path": os.path.abspath(txt_path),
        "source": os.path.basename(source_file) if source_file else "",
        "name": company.get("name") or "",
        "documents": len(read["documents"]),
        "period": [E.fmt_date(dates[0]), E.fmt_date(dates[-1])] if dates else [],
        "prod_totals": {str(k): str(v) for k, v in read["prod_totals"].items()},
        "pok_totals": {str(k): str(v) for k, v in read["pok_totals"].items()},
        "accounts": [[r["account"], r["sub"], r["side"]] for r in insight["accounts"]],
        "unusual": sorted({u["code"] for u in insight["unusual"]}),
        "profile": bool(profile_path),
        "plugin": E.plugin_version(),
    }


def _is_date(text):
    try:
        E.to_date(text, "дата")
        return True
    except E.InputError:
        return False


# ----------------------------------------------------------------------------- Сметкоплан
ACCOUNT_RE = re.compile(r"^\d{3,6}$")


def load_chart(root, eik):
    """The client's accounts as a set of strings, or None when there is no Сметкоплан."""
    data = _read_json(os.path.join(root, eik_of(eik), CHART))
    if not data or not data.get("accounts"):
        return None
    return {str(a["account"]) for a in data["accounts"]}


def _cell_text(v):
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v).strip()


def read_chart(path, account_col=None, name_col=None, sheet=None, first_row=None):
    """[(account, name)] from a table. Without the columns: the column where most
    cells are account numbers, and the first mostly-text column right of it."""
    import tables
    try:
        sheets = tables.load(path)
    except tables.TableError as e:
        raise E.InputError(str(e))
    if sheet:
        picked = [s for i, s in enumerate(sheets) if s.name == sheet or str(i + 1) == str(sheet)]
        if not picked:
            raise E.InputError(f"няма лист „{sheet}“; листовете са: " + ", ".join(s.name for s in sheets))
        sh = picked[0]
    else:
        sh = sheets[0]
    rows = sh.rows
    width = max((len(r) for r in rows), default=0)

    def col(letters, what):
        i = tables.col_index(letters)
        if i is None:
            raise E.InputError(f"{what}: „{letters}“ не е буква на колона")
        return i
    if account_col:
        a = col(account_col, "--account-col")
    else:
        scores = [sum(1 for r in rows if c < len(r) and ACCOUNT_RE.match(_cell_text(r[c]))) for c in range(width)]
        if not scores or max(scores) == 0:
            raise E.InputError("не намирам колона с номера на сметки — посочете --account-col")
        a = scores.index(max(scores))
    if name_col:
        n = col(name_col, "--name-col")
    else:
        n = None
        for c in range(a + 1, width):
            texts = sum(1 for r in rows if c < len(r) and re.search(r"[А-Яа-яA-Za-z]", _cell_text(r[c])))
            if texts >= max(1, len(rows) // 3):
                n = c
                break
    out, seen = [], set()
    for r_no, r in enumerate(rows, start=1):
        if first_row and r_no < first_row:
            continue
        account = _cell_text(r[a]) if a < len(r) else ""
        if not ACCOUNT_RE.match(account) or account in seen:
            continue
        seen.add(account)
        out.append((account, _cell_text(r[n]) if n is not None and n < len(r) else ""))
    if not out:
        raise E.InputError("в колоната няма номера на сметки (3 до 6 цифри)")
    return out


def save_chart(root, eik, accounts, source):
    d = client_dir(root, eik, create=True)
    path = os.path.join(d, CHART)
    _write_json(path, {"format": "scheti-smetkoplan/1", "eik": eik_of(eik),
                       "imported": _dt.datetime.now().isoformat(timespec="seconds"),
                       "source": os.path.basename(source),
                       "accounts": [{"account": a, "name": n} for a, n in accounts]})
    return path


# ----------------------------------------------------------------------------- overview
def client_names(root, eik, history=None, profile=None):
    names = []
    for n in [((profile or {}).get("company") or {}).get("name")] + [e.get("name") for e in reversed(history or [])]:
        if n and n not in names:
            names.append(n)
    meta = _read_json(os.path.join(root, eik_of(eik), "client.json")) or {}
    if meta.get("name") and meta["name"] not in names:
        names.insert(0, meta["name"])
    return names


def summary(root, eik):
    d = os.path.join(root, eik_of(eik))
    profile = _read_json(os.path.join(d, PROFILE))
    history = load_history(root, eik)
    chart = _read_json(os.path.join(d, CHART))
    mappings = sorted(f for f in os.listdir(d) if f.endswith(".mapping.json")) if os.path.isdir(d) else []
    kinds = {}
    for e in history:
        kinds[e.get("kind")] = kinds.get(e.get("kind"), 0) + 1
    try:
        import feedback
        notes = [f for f in feedback.load(root) if (f.get("client") or {}).get("eik") == eik_of(eik)]
    except Exception:
        notes = []
    return {"eik": eik_of(eik), "names": client_names(root, eik, history, profile), "profile": profile,
            "history": history, "kinds": kinds, "chart": chart, "mappings": mappings, "feedback": notes,
            "ibans": len((_read_json(os.path.join(d, "ibans.json")) or {}).get("ibans") or {}),
            "last": max((e.get("at", "") for e in history), default="")}


def all_clients(root):
    if not os.path.isdir(root):
        return []
    out = []
    for name in sorted(os.listdir(root)):
        if name.startswith("_") or not os.path.isdir(os.path.join(root, name)):
            continue
        if not re.fullmatch(r"\d{9}|\d{10}|\d{13}", name):
            continue
        out.append(summary(root, name))
    out.sort(key=lambda s: s["last"], reverse=True)
    return out


def _when(iso):
    try:
        return _dt.datetime.fromisoformat(iso).strftime("%d.%m.%Y")
    except (TypeError, ValueError):
        return ""


def print_list(root, clients):
    if not clients:
        print(f"Няма клиенти в {root} — папката се попълва при всеки файл за импорт (build.py).")
        return
    print(f"Клиенти в {root}: {len(clients)}")
    print("| ЕИК | име | последно | импорти | профил | сметкоплан | обратна връзка |")
    print("|---|---|---|---|---|---|---|")
    for c in clients:
        kinds = ", ".join(f"{KIND_WORDS.get(k, k)} {n}" for k, n in sorted(c["kinds"].items(), key=lambda x: str(x[0])))
        chart = f"{len(c['chart']['accounts'])} сметки" if c["chart"] else "—"
        print(f"| {c['eik']} | {' / '.join(c['names']) or '(без име)'} | {_when(c['last']) or '—'} | "
              f"{kinds or '—'} | {'да' if c['profile'] else '—'} | {chart} | {len(c['feedback']) or '—'} |")


def operation_text(op):
    """A profile's operation: the code with its name in the program, and the diary
    text — `name`, or `name_sales` / `name_purchases` (protocols)."""
    if not isinstance(op, dict):
        op = {"code": op}
    code = operations.code_text(op.get("code"))
    out = f"операция {code or '?'}"
    if code:
        out += f" ({operations.name_of(code) or 'не е от кодовете на програмата'})"
    texts = {key: str(op[key]).strip() for key in ("name", "name_sales", "name_purchases")
             if op.get(key) is not None and str(op[key]).strip()}
    if "name" in texts:
        shown = [f"„{texts['name']}“"]
    elif texts.get("name_sales") == texts.get("name_purchases"):
        shown = [f"„{texts['name_sales']}“"] if texts else []
    else:
        shown = [f"{word} „{texts[key]}“" for key, word in (("name_sales", "продажби"), ("name_purchases", "покупки"))
                 if key in texts]
    return out + (", текст в дневника " + ", ".join(shown) if shown else "")


def print_show(c, limit=12):
    print(f"Клиент {c['eik']}" + (f" — {' / '.join(c['names'])}" if c["names"] else ""))
    p = c["profile"]
    if p:
        print("Профил (scheti-clients/<ЕИК>/profile.json):")
        for kind in ("sales", "purchases", "protocols"):
            s = p.get(kind)
            if not s:
                continue
            parts = []
            for key in ("receivable", "payable"):
                if s.get(key):
                    parts.append(f"{key}: {s[key].get('account', '')} {s[key].get('sub') or s[key].get('marker') or ''}".strip())
            if s.get("folder") is not None:
                parts.append(f"папка {s['folder']}")
            if s.get("operation") not in (None, "", {}):
                parts.append(operation_text(s["operation"]))
            print(f"  {KIND_WORDS[kind]}: " + "; ".join(parts))
        bank = p.get("bank") or {}
        for iban, a in (bank.get("accounts") or {}).items():
            print(f"  банка {iban}: сметка {a.get('account')}, папка {a.get('folder')}")
        if bank.get("unclear"):
            u = bank["unclear"]
            print(f"  банка, суми без документ и неясни: {u.get('account')}{'/' + str(u['sub']) if u.get('sub') else ''}"
                  + (f"; остатък над фактурите: {'по неясни' if bank['rest'] == 'unclear' else 'по другите отворени партиди'}" if bank.get("rest") else ""))
        if bank.get("transfers"):
            print("  банка, прехвърляния между своите сметки: " + ("записват се и получените" if bank["transfers"] == "here" else
                                                                   "с извлечението на сметката, от която излизат; получените се пропускат"))
        for r in bank.get("rules") or []:
            when = r.get("when") or r.get("iban")
            print(f"  банка, правило: „{when if isinstance(when, str) else ' / '.join(when)}“ → {r.get('account')}"
                  f"{'/' + str(r['sub']) if r.get('sub') else ''}" + (f" ({r['note']})" if r.get("note") else ""))
        for note in (p.get("notes") or [])[-8:]:
            print(f"  бележка: {note if isinstance(note, str) else json.dumps(note, ensure_ascii=False)}")
    else:
        print("Профил: няма (настройките се уточняват при следващото конвертиране).")
    if c["mappings"]:
        print("Разпределения на колони: " + ", ".join(c["mappings"]))
    if c["chart"]:
        print(f"Сметкоплан: {len(c['chart']['accounts'])} сметки, от {c['chart'].get('source', '')} "
              f"({_when(c['chart'].get('imported'))})")
    else:
        print("Сметкоплан: няма — поискайте го от счетоводителя (clients.py chart).")
    if c["ibans"]:
        print(f"Регистър на IBAN-ите от банковите извлечения: {c['ibans']}")
    h = c["history"]
    print(f"Импорти: {len(h)}" + (f" (последните {limit})" if len(h) > limit else ""))
    for e in h[-limit:]:
        period = "–".join(dict.fromkeys(e.get("period") or [])) if e.get("period") else ""
        print(f"  {_when(e.get('at'))} {KIND_WORDS.get(e.get('kind'), e.get('kind'))}: {e.get('file')} — "
              f"{e.get('documents')} док." + (f", {period}" if period else "")
              + (f"; необичайно: {', '.join(e['unusual'])}" if e.get("unusual") else ""))
    used = {}
    for e in h:
        for key in {(e.get("kind"), a[0], a[2]) for a in e.get("accounts") or []}:      # once per import, whatever the sub-accounts
            used[key] = used.get(key, 0) + 1
    if used:
        print("Сметки в импортите (вид · сметка · страна · в колко импорта):")
        for (kind, account, side), n in sorted(used.items(), key=lambda x: (str(x[0][0]), x[0][1], x[0][2])):
            print(f"  {KIND_WORDS.get(kind, kind)} · {account} · {'Дт' if side == 'D' else 'Кт'} · {n}")
    if c["feedback"]:
        print(f"Обратна връзка за клиента: {len(c['feedback'])}")
        for f in c["feedback"][-limit:]:
            print(f"  {f.get('id')} {_when(f.get('at'))}: {f.get('what')} → {f.get('correct')}")


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--version", action="version", version=f"scheti {E.plugin_version()}")
    sub = ap.add_subparsers(dest="command", required=True)
    p = sub.add_parser("list", help="всички клиенти")
    p.add_argument("--root")
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("show", help="един клиент")
    p.add_argument("eik")
    p.add_argument("--root")
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("chart", help="запази сметкоплана на клиента")
    p.add_argument("eik")
    p.add_argument("--file", required=True, help="сметкопланът (xlsx, xls, csv, txt)")
    p.add_argument("--account-col", help="колоната с номера на сметките (буква)")
    p.add_argument("--name-col", help="колоната с имената на сметките")
    p.add_argument("--sheet")
    p.add_argument("--first-row", type=int)
    p.add_argument("--root")
    p = sub.add_parser("name", help="името на клиента")
    p.add_argument("eik")
    p.add_argument("name")
    p.add_argument("--root")
    args = ap.parse_args(argv)
    root = os.path.abspath(args.root) if args.root else find_root(os.getcwd())
    try:
        if args.command == "list":
            clients = all_clients(root)
            if args.json:
                print(json.dumps([dict({k: v for k, v in c.items() if k != "history"}, conversions=len(c["history"]))
                                  for c in clients], ensure_ascii=False, indent=1, default=str))
            else:
                print_list(root, clients)
        elif args.command == "show":
            if not os.path.isdir(os.path.join(root, eik_of(args.eik))):
                print(f"Клиент {eik_of(args.eik)} не е в {root}.")
                return 1
            c = summary(root, args.eik)
            if args.json:
                print(json.dumps(c, ensure_ascii=False, indent=1, default=str))
            else:
                print_show(c)
        elif args.command == "chart":
            accounts = read_chart(args.file, args.account_col, args.name_col, args.sheet, args.first_row)
            path = save_chart(root, args.eik, accounts, args.file)
            print(f"Сметкопланът е записан: {path} — {len(accounts)} сметки")
            for a, n in accounts[:8]:
                print(f"  {a} {n}")
            if len(accounts) > 8:
                print(f"  … и още {len(accounts) - 8}")
        elif args.command == "name":
            d = client_dir(root, args.eik, create=True)
            meta = _read_json(os.path.join(d, "client.json")) or {}
            meta.update(name=args.name.strip(), eik=eik_of(args.eik))
            _write_json(os.path.join(d, "client.json"), meta)
            print(f"Името на клиента {eik_of(args.eik)}: {args.name.strip()}")
    except E.InputError as e:
        print(f"Грешка: {e}")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
