#!/usr/bin/env python3
"""report_log — what was done for each client's reports, and the accountants' feedback, for the developer.

    python report_log.py clients                      # the clients with reports: ЕИК, name, last report, rules, feedback
    python report_log.py show 123456786 [--all]       # one client: the reports built, the read-backs, the rules, the feedback
    python report_log.py add entry.json               # one entry of feedback or a decision, written by Claude as JSON
    python report_log.py list [--client 123456786] [--json]
    python report_log.py export [--out obratna-vrazka-otcheti.xlsx] [--since 01.12.2026] [--client 123456786]
                                [--anonymize] [--hide текст …]

Everything is kept in the working folder's scheti-clients/ — the same client folders, by ЕИК, as the
import plugin's:

    scheti-clients/
      123456786/
        reporting.json            the client's rules and the amounts no export holds (report.py)
        reporting-checked.json    the reports the accountant went through and gave back (checked.py)
        annual.json               the answers for the yearly reports: the ГОД, the приложение (annual.py)
        reporting-history.jsonl   one line per run of report.py: a report built, a workbook read back,
                                  rules saved, a report given back, files it could not read, a failure
      _feedback/
        reporting-feedback.jsonl  the accountants' feedback and decisions on the reports (R-0001 …)

report.py records its runs itself when it knows the client: --clients with --eik, or a --client file in
its client's folder. --clients names the scheti-clients folder; by default the nearest one in the current
folder or up to 3 folders above, else ./scheti-clients.

An entry (JSON; only "what" is required):

    {"type": "грешка",                  грешка | решение | предложение | добре
     "skill": "otcheti",
     "report": "ГФО",                   ГФО, ОПП, ОСК, ДА, показатели, ГОД, приложение …
     "by": "…",                         who went through the report
     "client": {"eik": "123456786", "name": "Примерна фирма ООД"},
     "date": "2026-12-31",              the report's date
     "file": "Отчети … .xlsx",          the output or the export (name only)
     "line": "П-В-3",                   the line of the баланс or the ОПР
     "account": "411 Клиент У",         the account, and the partner
     "what": "what was wrong — or the question — in the accountant's words",
     "correct": "the right treatment — or the answer",
     "reason": "why: the rule or the case",
     "scope": "клиент",                 отчет | клиент | всички
     "done": "what was changed: a rule of the client, the report built again …"}

export writes the log as a workbook (and a .json beside it) to send to the plugin's developer: the feedback,
the history of every client's reports (what was built, the checks that failed, the questions, the
read-backs, the files that could not be read) and the clients' own rules — never the books, never an amount
the accountant typed. Folders are never exported, only file names.

--anonymize is for a log that leaves the office: clients become „клиент 1, 2 …" (in their columns and
wherever their name or ЕИК stands in a text), the partners named in the checks and the rules
„контрагент 1, 2 …", who went through the reports „проверяващ 1, 2 …", files „файл 1, 2 …", numbers of
9–13 digits „[номер]". Other names in the texts (a person, an address) cannot be found by a script: read
the export and hide them with --hide.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import re
import sys
import traceback
from decimal import Decimal, InvalidOperation

_HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (_HERE, os.path.join(_HERE, "..", "..", "engine")):   # beside it in a plugin, ../../engine here
    if os.path.exists(os.path.join(_p, "scheti_engine.py")):
        sys.path.insert(0, os.path.abspath(_p))
        break
import scheti_engine as E  # noqa: E402

FOLDER = "scheti-clients"
CLIENT_FILE, HISTORY = "reporting.json", "reporting-history.jsonl"
FEEDBACK_DIR, FEEDBACK = "_feedback", "reporting-feedback.jsonl"
TYPES = ("грешка", "решение", "предложение", "добре")
SCOPES = ("отчет", "клиент", "всички")
EIK = re.compile(r"\d{9}|\d{10}|\d{13}")
NO_CHANGES = "Няма промени спрямо правилата."          # workbook.describe_changes, when nothing changed
OUTPUT_WORDS = {"forms": "Отчети", "mapping": "Съпоставяне", "explorer": "Разгъваем отчет",
                "cashflow": "Парични потоци", "equity": "Собствен капитал", "fixed-assets": "Дълготрайни активи",
                "ratios": "Показатели", "god": "ГОД", "notes": "Приложение"}


# ----------------------------------------------------------------------------- where
def find_root(*starts):
    """The scheti-clients folder: the nearest existing one from each start (a file or folder) up to
    3 folders above, else <first start>/scheti-clients — as the import plugin's clients.py."""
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
    eik = re.sub(r"\D", "", str(value or ""))
    if not EIK.fullmatch(eik):
        raise E.InputError(f"„{value}“ не е ЕИК (9 или 13 цифри; 10 за физическо лице)")
    return eik


def client_of_file(path):
    """(the scheti-clients folder, the ЕИК) when a client's file lies in its client's folder, else (None, None)."""
    folder = os.path.dirname(os.path.abspath(path))
    root = os.path.dirname(folder)
    if EIK.fullmatch(os.path.basename(folder)) and os.path.basename(root) == FOLDER:
        return root, os.path.basename(folder)
    return None, None


def _read_json(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _read_lines(path):
    out = []
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        out.append(json.loads(line))
                    except ValueError:
                        continue
    except OSError:
        pass
    return out


def _now():
    return _dt.datetime.now().isoformat(timespec="seconds")


def _iso(d):
    return d.isoformat() if hasattr(d, "isoformat") else (str(d) if d else "")


# ----------------------------------------------------------------------------- the client's history
def load_history(root, eik):
    return _read_lines(os.path.join(root, eik_of(eik), HISTORY))


def record(root, eik, entry):
    """Adds one event to the client's history (the client's folder is made on its first report).
    Returns the file — or None when it could not be written: the run it records goes on."""
    try:
        folder = os.path.join(root, eik_of(eik))
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, HISTORY)
        line = json.dumps({"at": _now(), **entry, "plugin": E.plugin_version()}, ensure_ascii=False, default=str)
        with open(path, "a", encoding="utf-8") as f:
            f.write(line + "\n")
        return path
    except (OSError, E.InputError):
        return None


def _partners(model):
    """Every partner the books and the client's rules know: the analytics of the ведомост."""
    names = set()
    for account in (model.get("accounts") or {}).values():
        analytics = account.get("analytics") or []
        for a in (analytics.values() if isinstance(analytics, dict) else analytics):
            name = str(a.get("name") or "").strip()
            if name:
                names.add(name)
    for rule in (model.get("client") or {}).get("balance_rules") or []:
        if rule.get("analytic"):
            names.add(str(rule["analytic"]).strip())
    for _, e in model.get("entries") or []:                 # the хронология's partners (the separate reports name them)
        for name in [e.get("partner")] + [l.get("sub_name") for l in e.get("lines") or []]:
            name = str(name or "").strip()
            if name:
                names.add(name)
    return names


def named(model, texts):
    """The partners the texts name — kept with the event, so that an anonymized export can hide them."""
    joined = "\n".join(texts)
    if not joined:
        return []
    return sorted(n for n in _partners(model)
                  if len(n) >= 2 and re.search(rf"(?<!\w){re.escape(n)}(?!\w)", joined))


def _checks(model):
    ok = sum(1 for c in model["checks"] if c["ok"])
    bad = [f"[{c['group']}] {c['text']}" for c in model["checks"] if c["ok"] is False]
    info = [f"[{c['group']}] {c['text']}" for c in model["checks"] if c["ok"] is None]
    return ok, bad, info


def report_entry(model, outputs, out_folder=None):
    """What report.py records for a report it built (or only showed)."""
    ok, bad, info = _checks(model)
    b = model["balance"]["current"]["values"]
    totals = {"актив": str(b.get("А", 0)), "пасив": str(b.get("П", 0))}
    v = model["opr"]["values"]
    if v:
        totals.update({"приходи": str(v.get("П-общо", 0)), "разходи": str(v.get("Р-общо", 0)),
                       "резултат": str(v["result"])})
    client = model["client"]
    reports = {}
    for kind, r in (model.get("reports") or {}).items():         # the separate reports (ОПП, ОСК, ДА, показатели)
        reports[kind] = {"headline": list(r["headline"]), "ok": sum(1 for c in r["checks"] if c["ok"]),
                         "bad": [f"[{c['group']}] {c['text']}" for c in r["checks"] if c["ok"] is False],
                         "info": [f"[{c['group']}] {c['text']}" for c in r["checks"] if c["ok"] is None]}
    texts = bad + info + [t for r in reports.values() for t in r["headline"] + r["bad"] + r["info"]]
    entry = {"event": "отчет", "firm": model["firm"], "start": _iso(model["start"]), "to": _iso(model["end"]),
             "files": {k: v for k, v in model["files"].items() if v}, "outputs": list(outputs),
             "out": os.path.abspath(out_folder) if out_folder else "",
             "totals": totals, "checks": {"ok": ok, "bad": len(bad), "info": len(info)}, "bad": bad, "info": info,
             "rules": {"balance": len(client["balance_rules"]), "income": len(client["income_rules"]),
                       "dates": sorted(client["dates"])},
             "names": named(model, texts)}
    if reports:
        entry["reports"] = reports
    for key in ("cash_flow_rules", "equity_rules", "asset_rules"):
        if client.get(key):
            entry["rules"][key.replace("_rules", "")] = len(client[key])
    return entry


def readback_entry(model, workbook, described, saved):
    """What report.py records for a workbook read back (and its changes saved as the client's rules)."""
    lines = [x.strip() for x in described.splitlines() if x.strip() and x.strip() != NO_CHANGES]
    return {"event": "правила" if saved else "съпоставяне", "firm": model["firm"], "to": _iso(model["end"]),
            "workbook": os.path.basename(workbook),
            "changes": [x for x in lines if not x.startswith("!")],
            "warnings": [x.lstrip("!").strip() for x in lines if x.startswith("!")],
            "names": named(model, lines)}


def returned_entry(model, report, workbook, recorded, changes, warnings):
    """What returned.py records for a report the accountant gave back: recorded as checked, or what stopped it. The
    texts are without the amounts the accountant typed."""
    return {"event": "прегледан" if recorded else "върнат", "firm": model["firm"], "to": _iso(model["end"]),
            "report": report, "workbook": os.path.basename(workbook), "changes": changes, "warnings": warnings,
            "names": named(model, changes + warnings)}


def answers_entry(model, report, saved, changes, warnings):
    """What the accountant answered in the conversation with Claude; no document was given back."""
    return {"event": "отговори", "firm": model["firm"], "to": _iso(model["end"]), "report": report, "saved": saved,
            "changes": changes, "warnings": warnings, "names": named(model, changes + warnings)}


def error_entry(files, error, crashed=False):
    """What report.py records when it cannot read the files (an input error) or fails (a bug)."""
    entry = {"event": "срив" if crashed else "не е прочетено", "files": [os.path.basename(str(f)) for f in files],
             "error": (f"{type(error).__name__}: {error}" if crashed else str(error))[:2000]}
    if crashed:
        entry["where"] = [f"{os.path.basename(fr.filename)}:{fr.lineno} {fr.name}"
                          for fr in traceback.extract_tb(error.__traceback__)[-4:]]
    return entry


# ----------------------------------------------------------------------------- feedback
def feedback_path(root):
    return os.path.join(root, FEEDBACK_DIR, FEEDBACK)


def load_feedback(root):
    return _read_lines(feedback_path(root))


def _date_text(value):
    value = str(value or "").strip()
    if not value:
        return ""
    try:
        return E.to_date(value, "date").isoformat()
    except Exception:          # kept as given: a date is a help here, never a reason to refuse an entry
        return value


def add(root, entry):
    """Checks an entry, numbers it (R-0001 …) and appends it; returns it as kept."""
    if not isinstance(entry, dict):
        raise E.InputError("записът трябва да е JSON обект")
    what = str(entry.get("what") or "").strip()
    if not what:
        raise E.InputError("„what“ (какво не е наред, или въпросът) е задължително")
    kind = str(entry.get("type") or "грешка").strip().lower()
    if kind not in TYPES:
        raise E.InputError(f"„type“ е едно от: {', '.join(TYPES)}")
    scope = str(entry.get("scope") or "").strip().lower()
    if scope and scope not in SCOPES:
        raise E.InputError(f"„scope“ е едно от: {', '.join(SCOPES)}")
    client = entry.get("client") or {}
    if isinstance(client, str):
        client = {"eik": client}
    numbers = [int(str(e.get("id"))[2:]) for e in load_feedback(root)
               if str(e.get("id", "")).startswith("R-") and str(e.get("id"))[2:].isdigit()]
    kept = {
        "id": f"R-{1 + max(numbers, default=0):04d}",
        "at": _now(),
        "type": kind,
        "skill": str(entry.get("skill") or "").strip(),
        "report": str(entry.get("report") or "").strip(),
        "by": str(entry.get("by") or "").strip(),
        "client": {"eik": re.sub(r"\D", "", str(client.get("eik") or "")), "name": str(client.get("name") or "").strip()},
        "date": _date_text(entry.get("date")),
        "file": os.path.basename(str(entry.get("file") or "").strip()),
        "line": str(entry.get("line") or "").strip(),
        "account": str(entry.get("account") or "").strip(),
        "what": what,
        "correct": str(entry.get("correct") or "").strip(),
        "reason": str(entry.get("reason") or "").strip(),
        "scope": scope,
        "done": str(entry.get("done") or "").strip(),
        "plugin": E.plugin_version(),
    }
    os.makedirs(os.path.dirname(feedback_path(root)), exist_ok=True)
    with open(feedback_path(root), "a", encoding="utf-8") as f:
        f.write(json.dumps(kept, ensure_ascii=False) + "\n")
    return kept


# ----------------------------------------------------------------------------- the clients
def _client_dirs(root):
    if not os.path.isdir(root):
        return []
    return sorted(n for n in os.listdir(root) if EIK.fullmatch(n) and os.path.isdir(os.path.join(root, n)))


def client_summary(root, eik, feedback=None):
    """One client's reports, rules and feedback; None for a client with no report (imports only)."""
    eik = eik_of(eik)
    history = load_history(root, eik)
    rules = _read_json(os.path.join(root, eik, CLIENT_FILE))
    if not history and rules is None:
        return None
    annual = _read_json(os.path.join(root, eik, "annual.json")) or {}    # annual.py: the rules of the ГОД and of the приложение
    for key, report in (("god_rules", "god"), ("notes_rules", "notes")):
        yearly = [r for r in (annual.get(report) or {}).get("rules") or [] if isinstance(r, dict)]
        rules = {**(rules or {}), key: yearly} if yearly else rules
    names = []
    for n in [(rules or {}).get("firm")] + [h.get("firm") for h in reversed(history)]:
        if n and n not in names:
            names.append(n)
    reports = [h for h in history if h.get("event") == "отчет"]
    notes = [f for f in (load_feedback(root) if feedback is None else feedback)
             if (f.get("client") or {}).get("eik") == eik]
    return {"eik": eik, "names": names, "history": history, "rules": rules, "reports": reports,
            "last": max((h.get("at", "") for h in history), default=""), "feedback": notes}


def all_clients(root):
    feedback = load_feedback(root)
    out = [s for s in (client_summary(root, e, feedback) for e in _client_dirs(root)) if s]
    out.sort(key=lambda s: s["last"], reverse=True)
    return out


def _when(iso, with_time=False):
    try:
        return _dt.datetime.fromisoformat(iso).strftime("%d.%m.%Y %H:%M" if with_time else "%d.%m.%Y")
    except (TypeError, ValueError):
        return ""


def _day(iso):
    try:
        return _dt.date.fromisoformat(str(iso)[:10]).strftime("%d.%m.%Y")
    except (TypeError, ValueError):
        return str(iso or "")


RULE_LISTS = ("balance_rules", "income_rules", "cash_flow_rules", "equity_rules", "asset_rules", "god_rules", "notes_rules")
SETTLED = "сделки"                                       # the приложение's rules whose row is a related party's name


def _own_rules(rules):
    rules = rules or {}
    return sum(len(rules.get(key) or []) for key in RULE_LISTS) + bool(rules.get("cash_flow_asset_vat"))


def _separate_rules(rules):
    """The rules of the separate reports: [(report, account, side / counter-account, partner, line, note)]."""
    out = []
    for r in rules.get("cash_flow_rules") or []:
        out.append(("ОПП", r.get("account", ""), r.get("direction") or "±", r.get("partner", ""), r.get("line", ""),
                    r.get("note", "")))
    if rules.get("cash_flow_asset_vat"):
        out.append(("ОПП", "ДДС на активите", "по фактурите", "", str(rules["cash_flow_asset_vat"]), ""))
    for report, key, line in (("ОСК", "equity_rules", "row"), ("ДА", "asset_rules", "column")):
        for r in rules.get(key) or []:
            out.append((report, r.get("account", ""), "/".join(x for x in (r.get("counter", ""), r.get("side") or "±") if x),
                        "", str(r.get(line, "")), r.get("note", "")))
    for r in rules.get("god_rules") or []:
        out.append(("ГОД", r.get("account", ""), f"ред {r.get('of', '')}", r.get("analytic", ""), r.get("code", ""),
                    r.get("note", "")))
    for r in rules.get("notes_rules") or []:
        out.append(("Приложение", r.get("account", ""), f"таблица {r.get('table', '')}", r.get("analytic", ""),
                    str(r.get("row", "")).lstrip("="), ""))
    return out


def print_clients(root, clients):
    if not clients:
        print(f"Няма клиенти с отчети в {root} — папката се попълва при всеки отчет (report.py с --clients и --eik).")
        return
    print(f"Клиенти с отчети в {root}: {len(clients)}")
    print("| ЕИК | клиент | последно | отчети | последният отчет: към, ✗, ? | свои правила | обратна връзка |")
    print("|---|---|---|---|---|---|---|")
    for c in clients:
        last = c["reports"][-1] if c["reports"] else None
        last_text = (f"{_day(last.get('to'))}, ✗ {last['checks']['bad']}, ? {last['checks']['info']}"
                     if last and last.get("checks") else "—")
        print(f"| {c['eik']} | {' / '.join(c['names']) or '(без име)'} | {_when(c['last']) or '—'} | "
              f"{len(c['reports']) or '—'} | {last_text} | {_own_rules(c['rules']) or '—'} | {len(c['feedback']) or '—'} |")


def _event_line(h):
    when = _when(h.get("at"), True)
    event = h.get("event", "")
    if event == "отчет":
        outs = ", ".join(OUTPUT_WORDS.get(o, o) for o in h.get("outputs") or []) or "само обобщението"
        c = h.get("checks") or {}
        return (f"{when} отчет към {_day(h.get('to'))} · {outs} · ✓ {c.get('ok', 0)}, ✗ {c.get('bad', 0)}, "
                f"? {c.get('info', 0)} · {h.get('plugin', '')}")
    if event in ("съпоставяне", "правила"):
        return (f"{when} {event} ({h.get('workbook', '')}) · промени {len(h.get('changes') or [])}, "
                f"внимание {len(h.get('warnings') or [])} · {h.get('plugin', '')}")
    if event in ("прегледан", "върнат"):
        return (f"{when} {event}: {h.get('report', '')} към {_day(h.get('to'))} ({h.get('workbook', '')}) · промени "
                f"{len(h.get('changes') or [])}, внимание {len(h.get('warnings') or [])} · {h.get('plugin', '')}")
    if event == "отговори":
        return (f"{when} отговори в разговора: {h.get('report', '')} към {_day(h.get('to'))} · "
                f"{'записани' if h.get('saved') else 'не са записани'} {len(h.get('changes') or [])}, внимание "
                f"{len(h.get('warnings') or [])} · {h.get('plugin', '')}")
    return f"{when} {event}: {h.get('error', '')} · {h.get('plugin', '')}"


def print_show(s, everything=False):
    print(f"{' / '.join(s['names']) or '(без име)'} (ЕИК {s['eik']})")
    rules = s["rules"]
    if rules is None:
        print("Правила на клиента: няма — типичните правила")
    else:
        b, i = rules.get("balance_rules") or [], rules.get("income_rules") or []
        dates = sorted((rules.get("dates") or {}).keys())
        print(f"Правила на клиента: {len(b)} за баланса, {len(i)} за ОПР"
              + (f"; суми към {', '.join(_day(d) for d in dates)}" if dates else ""))
        for r in b:
            print(f"  баланс: {r.get('account')}{' ' + r['analytic'] if r.get('analytic') else ''} "
                  f"({r.get('side') or '±'}) → {r.get('target')}{' — ' + r['note'] if r.get('note') else ''}")
        for r in i:
            print(f"  ОПР: {r.get('account')}{'/' + r['counter'] if r.get('counter') else ''} "
                  f"({r.get('direction') or ''}) → {r.get('target')}{' — ' + r['note'] if r.get('note') else ''}")
        for report, account, side, partner, line, note in _separate_rules(rules):
            print(f"  {report}: {account}{' ' + partner if partner else ''} ({side}) → {line}{' — ' + note if note else ''}")
    history = s["history"] if everything else s["history"][-15:]
    print(f"История: {len(s['history'])} записа" + ("" if everything or len(s["history"]) <= 15 else ", последните 15"))
    for h in history:
        print("  " + _event_line(h))
    last = s["reports"][-1] if s["reports"] else None
    if last and (last.get("bad") or last.get("info")):
        print(f"Последният отчет (към {_day(last.get('to'))}):")
        for t in last.get("bad") or []:
            print(f"  ! {t}")
        for t in last.get("info") or []:
            print(f"  ? {t}")
    if s["feedback"]:
        print(f"Обратна връзка: {len(s['feedback'])}")
        for f in s["feedback"]:
            print(f"  {f.get('id')} {_when(f.get('at'))} {f.get('type')}: {f.get('what')}"
                  + (f" → {f['correct']}" if f.get("correct") else ""))


# ----------------------------------------------------------------------------- the export
LEGAL_FORMS = {"ад", "еад", "оод", "еоод", "ет", "сд", "кд", "кда", "дззд", "ad", "ead", "ood", "eood", "et",
               "ltd", "llc", "gmbh", "sa", "srl", "bv", "nv", "inc", "ag", "plc"}
GENERIC_WORDS = {"фирма", "компания", "търговска", "търговия", "дружество", "агенция", "група", "клиент",
                 "контрагент", "доставчик", "банка", "отчет", "отчети", "баланс", "сметка"}
TRANSLIT = {"а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ж": "zh", "з": "z", "и": "i", "й": "y",
            "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u",
            "ф": "f", "х": "h", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "sht", "ъ": "a", "ь": "y", "ю": "yu", "я": "ya"}
FILE_NAME = re.compile(r"[^\s\"'„“”«»()\[\]<>|,;]+\.(?:txt|xlsx|xlsm|xls|csv|json|pdf|xml|html|htm|docx|doc)\b",
                       re.IGNORECASE)
# the folders of a path (Windows, a share, the app's Linux folders): an export keeps only the file's name
PATH = re.compile(r"(?:\b[A-Za-z]:|\\\\[^\\/\s]+|(?<![\w/])/(?:mnt|sessions|home|tmp|Users|var|root))"
                  r"[\\/](?:[^\\/\r\n\"„“”<>|:]*[\\/])*")
NUMBER = re.compile(r"(?<!\w)(?:[A-Za-z]{2})?(\d{9,13})(?!\w)")


def _latin(text):
    return "".join(TRANSLIT.get(ch.lower(), ch) for ch in text)


def name_variants(name):
    """How a client's name may stand in a text: whole, without the legal form, each of its words of 4
    letters or more (not a generic one), its initials (3 or more), and each in Latin letters."""
    name = " ".join(re.sub(r"[„“”\"«»]", " ", str(name or "")).split())
    core = [w.strip(".,") for w in name.split(" ") if w.strip(".,").casefold() not in LEGAL_FORMS]
    core = [w for w in core if w]
    found = {name, " ".join(core)}
    found |= {w for w in core if len(w) >= 4 and w.casefold() not in GENERIC_WORDS}
    if len(core) >= 3:
        found.add("".join(w[0] for w in core).upper())
    found |= {_latin(v) for v in list(found)}
    return {v for v in found if len(v) >= 3 and v.casefold() not in GENERIC_WORDS}


class Cleaner:
    """What an export may carry: never a folder; with anonymize clients → „клиент N", partners →
    „контрагент N", files → „файл N", numbers → „[номер]"; the texts to hide → „[скрито]"."""

    def __init__(self, anonymize=False, hide=()):
        self.anonymize = anonymize
        self.hide = [h for h in (str(x).strip() for x in hide) if h]
        self.labels, self.eiks, self.names, self.partners, self.files, self.testers = {}, {}, {}, {}, {}, {}

    def client(self, eik, names=()):
        if not self.anonymize:
            return None
        key = eik or (names[0] if names else "")
        if not key:
            return ""
        label = self.labels.setdefault(key, f"клиент {len(self.labels) + 1}")
        if eik:
            self.eiks[eik] = label
        for n in names:
            for v in name_variants(n):
                self.names.setdefault(v.casefold(), label)
        return label

    def partner(self, name):
        name = str(name or "").strip()
        if not self.anonymize or not name:
            return name
        return self.partners.setdefault(name.casefold(), f"контрагент {len(self.partners) + 1}")

    def tester(self, name):
        """Who goes through the reports: a label too, and in the texts."""
        name = str(name or "").strip()
        if not self.anonymize or not name:
            return name
        label = self.testers.setdefault(name.casefold(), f"проверяващ {len(self.testers) + 1}")
        for v in name_variants(name):
            self.names.setdefault(v.casefold(), label)
        return label

    def file(self, name):
        name = os.path.basename(str(name or ""))
        if not self.anonymize or not name:
            return name
        key = name.casefold()
        if key not in self.files:
            self.files[key] = f"файл {len(self.files) + 1}{os.path.splitext(key)[1]}"
        return self.files[key]

    def text(self, s):
        if not s:
            return s
        s = PATH.sub("", str(s))
        if self.anonymize:
            s = FILE_NAME.sub(lambda m: self.file(m.group(0)), s)
        for h in self.hide:
            s = re.sub(re.escape(h), "[скрито]", s, flags=re.IGNORECASE)
        if not self.anonymize:
            return s
        for name, label in sorted(self.partners.items(), key=lambda kv: -len(kv[0])):
            s = re.sub(rf"(?<!\w){re.escape(name)}(?!\w)", label, s, flags=re.IGNORECASE)
        for v, label in sorted(self.names.items(), key=lambda kv: -len(kv[0])):
            tail = r"\w{0,3}" if " " not in v else ""        # „Алфата“, „Алфа-та“ — the article
            s = re.sub(rf"(?<!\w){re.escape(v)}{tail}(?!\w)", label, s, flags=re.IGNORECASE)
        s = re.sub(r"(клиент \d+)(?:\s+\1(?!\d))+", r"\1", s)
        return NUMBER.sub(lambda m: f"[ЕИК на {self.eiks[m.group(1)]}]" if m.group(1) in self.eiks else "[номер]", s)


def _amount(v):
    try:
        return Decimal(str(v))
    except (InvalidOperation, TypeError, ValueError):
        return None


def _since_ok(at, since):
    if not since:
        return True
    try:
        return _dt.datetime.fromisoformat(str(at)).date() >= since
    except (TypeError, ValueError):
        return False


def _details(h):
    if h.get("event") == "отчет":
        parts = []
        if h.get("bad"):
            parts.append("за оправяне:\n" + "\n".join(f"- {t}" for t in h["bad"]))
        if h.get("info"):
            parts.append("за сведение:\n" + "\n".join(f"- {t}" for t in h["info"]))
        for kind, r in (h.get("reports") or {}).items():
            parts.append(f"{OUTPUT_WORDS.get(kind, kind)}:\n" + "\n".join(f"- {t}" for t in r.get("headline") or [])
                         + "".join(f"\n- ✗ {t}" for t in r.get("bad") or [])
                         + "".join(f"\n- ? {t}" for t in r.get("info") or []))
        return "\n".join(parts)
    if h.get("event") in ("съпоставяне", "правила", "прегледан", "върнат", "отговори"):
        parts = []
        if h.get("changes"):
            parts.append("промени:\n" + "\n".join(f"- {t}" for t in h["changes"]))
        if h.get("warnings"):
            parts.append("внимание:\n" + "\n".join(f"- {t}" for t in h["warnings"]))
        return "\n".join(parts) or ("без промени" if h.get("report") else NO_CHANGES)
    return h.get("error", "") + ("\n" + "\n".join(h["where"]) if h.get("where") else "")


def collect(root, since=None, only=None, anonymize=False, hide=()):
    """The export's rows: (feedback, history, rules, counts) — cleaned, anonymized when asked."""
    only = eik_of(only) if only else None
    cl = Cleaner(anonymize, hide)
    clients = {c["eik"]: c for c in all_clients(root)}
    feedback = [f for f in load_feedback(root) if _since_ok(f.get("at"), since)
                and (not only or (f.get("client") or {}).get("eik") == only)]
    # the clients first, so that their names are known before any text is cleaned
    for eik, c in sorted(clients.items()):
        if not only or eik == only:
            cl.client(eik, c["names"])
    for f in feedback:
        c = f.get("client") or {}
        if c.get("eik") not in clients:
            cl.client(c.get("eik", ""), [c["name"]] if c.get("name") else [])
        cl.tester(f.get("by"))
    for c in clients.values():
        if only and c["eik"] != only:
            continue
        for h in c["history"]:
            for n in h.get("names") or []:
                cl.partner(n)
        for r in (c["rules"] or {}).get("balance_rules") or []:
            if r.get("analytic"):
                cl.partner(r["analytic"])
        for r in _separate_rules(c["rules"] or {}):
            cl.partner(r[3])
        for r in (c["rules"] or {}).get("notes_rules") or []:
            if r.get("table") == SETTLED and r.get("row") != "–":
                cl.partner(r.get("row"))

    def who(eik, name):
        label = cl.client(eik, [name] if name else [])
        return ("", label) if anonymize else (eik, name)

    fb_rows = []
    for f in feedback:
        c = f.get("client") or {}
        eik, name = who(c.get("eik", ""), c.get("name", ""))
        fb_rows.append({"id": f.get("id", ""), "at": f.get("at", ""), "type": f.get("type", ""),
                        "skill": f.get("skill", ""), "report": f.get("report", ""), "by": cl.tester(f.get("by", "")),
                        "client_eik": eik, "client_name": name,
                        "date": f.get("date", ""), "file": cl.file(f.get("file", "")),
                        "line": f.get("line", ""), "account": cl.text(f.get("account", "")),
                        "what": cl.text(f.get("what", "")), "correct": cl.text(f.get("correct", "")),
                        "reason": cl.text(f.get("reason", "")), "scope": f.get("scope", ""),
                        "done": cl.text(f.get("done", "")), "plugin": f.get("plugin", "")})
    history_rows, rule_rows = [], []
    for eik_, c in sorted(clients.items()):
        if only and eik_ != only:
            continue
        name0 = c["names"][0] if c["names"] else ""
        eik, name = who(eik_, name0)
        for h in c["history"]:
            if not _since_ok(h.get("at"), since):
                continue
            files = h.get("files")
            files = list(files.values()) if isinstance(files, dict) else (files or [])
            if h.get("workbook"):
                files = [h["workbook"]]
            names = [cl.file(n) for f in files for n in str(f).split(", ") if n]
            totals = h.get("totals") or {}
            checks = h.get("checks") or {}
            history_rows.append({
                "at": h.get("at", ""), "client_eik": eik, "client_name": name, "event": h.get("event", ""),
                "to": h.get("to", ""), "files": "\n".join(names),
                "outputs": ", ".join(OUTPUT_WORDS.get(o, o) for o in h.get("outputs") or []) or h.get("report", ""),
                "assets": _amount(totals.get("актив")), "liabilities": _amount(totals.get("пасив")),
                "result": _amount(totals.get("резултат")),
                "ok": checks.get("ok"), "bad": checks.get("bad"), "info": checks.get("info"),
                "details": cl.text(_details(h)), "plugin": h.get("plugin", "")})
        for r in (c["rules"] or {}).get("balance_rules") or []:
            rule_rows.append({"client_eik": eik, "client_name": name, "kind": "баланс", "account": r.get("account", ""),
                              "side": r.get("side") or "±", "partner": cl.partner(r.get("analytic", "")),
                              "line": r.get("target", ""), "note": cl.text(r.get("note", ""))})
        for r in (c["rules"] or {}).get("income_rules") or []:
            rule_rows.append({"client_eik": eik, "client_name": name, "kind": "ОПР", "account": r.get("account", ""),
                              "side": "/".join(x for x in (r.get("counter", ""), r.get("direction", "")) if x),
                              "partner": "", "line": r.get("target", ""), "note": cl.text(r.get("note", ""))})
        for report, account, side, partner, line, note in _separate_rules(c["rules"] or {}):
            rule_rows.append({"client_eik": eik, "client_name": name, "kind": report, "account": account, "side": side,
                              "partner": cl.partner(partner), "line": cl.text(line), "note": cl.text(note)})
        for day, d in sorted(((c["rules"] or {}).get("dates") or {}).items()):
            given = [f"разпределение {a.get('account', '')} → {a.get('target', '')}" for a in d.get("allocations") or []]
            given += [f"над 1 г. на {line}" for line in (d.get("over1") or {})]
            if d.get("opr"):
                given.append(f"ОПР на предходната година ({len(d['opr'])} реда)")
            if d.get("cash_flow"):
                given.append(f"ОПП на предходната година ({len(d['cash_flow'])} реда)")
            given += [f"ОПП: част от {p.get('account', '')} → {p.get('line', '')}" for p in d.get("cash_flow_parts") or []]
            for g in given:
                rule_rows.append({"client_eik": eik, "client_name": name, "kind": "сума", "account": "",
                                  "side": "", "partner": "", "line": "", "note": f"към {_day(day)}: {g} — "
                                  "сумата е във файла на клиента"})
    counts = {"clients": len({(r["client_eik"], r["client_name"]) for r in history_rows + rule_rows}),
              "feedback": {t: sum(1 for r in fb_rows if r["type"] == t) for t in TYPES},
              "history": {}}
    for r in history_rows:
        counts["history"][r["event"]] = counts["history"].get(r["event"], 0) + 1
    return fb_rows, history_rows, rule_rows, counts, cl


FB_COLUMNS = [("id", "№", 8), ("at", "кога", 16), ("type", "вид", 12), ("skill", "умение", 16),
              ("report", "отчет", 12), ("by", "проверил", 16),
              ("client_eik", "ЕИК на клиента", 14), ("client_name", "клиент", 24), ("date", "отчет към", 11),
              ("file", "файл", 24), ("line", "ред", 11), ("account", "сметка / контрагент", 18),
              ("what", "какво не е наред (или въпросът)", 45), ("correct", "правилното (или отговорът)", 45),
              ("reason", "защо (правило, случай)", 40), ("scope", "важи за", 10), ("done", "какво е направено", 35),
              ("plugin", "версия", 9)]
HISTORY_COLUMNS = [("at", "кога", 16), ("client_eik", "ЕИК на клиента", 14), ("client_name", "клиент", 24),
                   ("event", "какво", 14), ("to", "към дата", 11), ("files", "файлове", 30), ("outputs", "изходи", 22),
                   ("assets", "актив", 14), ("liabilities", "пасив", 14), ("result", "резултат ОПР", 14),
                   ("ok", "✓", 5), ("bad", "✗", 5), ("info", "?", 5), ("details", "подробности", 80),
                   ("plugin", "версия", 9)]
RULE_COLUMNS = [("client_eik", "ЕИК на клиента", 14), ("client_name", "клиент", 24), ("kind", "вид", 9),
                ("account", "сметка", 9), ("side", "страна / насрещна", 16), ("partner", "контрагент", 22),
                ("line", "ред", 12), ("note", "бележка", 60)]


def export(root, out, since=None, only=None, anonymize=False, hide=()):
    import xlsx_writer as X
    fb_rows, history_rows, rule_rows, counts, cl = collect(root, since, only, anonymize, hide)
    wb = X.Workbook()
    head = wb.style(bold=True, fill="D9E1F2", wrap=True, valign="top", border_bottom=True)
    wrap = wb.style(wrap=True, valign="top")
    money = wb.style(num_fmt="#,##0.00", valign="top")
    when = wb.style(num_fmt="dd.mm.yyyy hh:mm", valign="top")
    day = wb.style(num_fmt="dd.mm.yyyy", valign="top")
    fills = {"грешка": wb.style(fill="F8CBAD", wrap=True, valign="top"),
             "решение": wb.style(fill="DDEBF7", wrap=True, valign="top"),
             "предложение": wb.style(fill="FFF2CC", wrap=True, valign="top"),
             "добре": wb.style(fill="C6EFCE", wrap=True, valign="top"),
             "не е прочетено": wb.style(fill="F8CBAD", wrap=True, valign="top"),
             "срив": wb.style(fill="F8CBAD", wrap=True, valign="top")}

    def at(v):
        try:
            return _dt.datetime.fromisoformat(v)
        except (TypeError, ValueError):
            return v

    def on(v):
        try:
            return _dt.date.fromisoformat(v)
        except (TypeError, ValueError):
            return v

    def sheet(name, columns, rows, colour_key=None):
        ws = wb.add_sheet(name)
        ws.append([title for _k, title, _w in columns], style=head)
        for r in rows:
            values, styles = [], []
            for k, _title, _w in columns:
                v = r.get(k, "")
                if k == "at":
                    values.append(at(v))
                    styles.append(when)
                elif k in ("to", "date"):
                    values.append(on(v))
                    styles.append(day)
                elif isinstance(v, Decimal):
                    values.append(v)
                    styles.append(money)
                else:
                    values.append("" if v is None else v)
                    styles.append(fills.get(r.get(colour_key), wrap) if k == colour_key else wrap)
            ws.append(values, styles=styles)
        ws.freeze = "B2"
        ws.filter = (1, 1, len(columns))
        for i, (_k, _t, w) in enumerate(columns, start=1):
            ws.widths[i] = w

    sheet("Обратна връзка", FB_COLUMNS, fb_rows, "type")
    sheet("История", HISTORY_COLUMNS, history_rows, "event")
    sheet("Правила", RULE_COLUMNS, rule_rows)
    wn = wb.add_sheet("За разработчика")
    bold = wb.style(bold=True)
    fb = counts["feedback"]
    for k, v in (("Обратна връзка", f"{len(fb_rows)} — " + (", ".join(f"{t}: {n}" for t, n in fb.items() if n) or "няма")),
                 ("История", f"{len(history_rows)} — " + (", ".join(f"{e}: {n}" for e, n in counts["history"].items())
                                                         or "няма")),
                 ("Клиенти", str(counts["clients"])),
                 ("Изведено", _dt.datetime.now().strftime("%d.%m.%Y %H:%M") + f" · плъгин reporting {E.plugin_version()}"),
                 ("От дата", since.strftime("%d.%m.%Y") if since else "всички"),
                 ("Само клиент", "да" if only else "всички"),
                 ("Данни", "без книгите и без сумите, дадени от счетоводителя; папките са махнати, остават имената "
                  "на файловете"),
                 ("Клиенти и имена", "заменени с „клиент 1, 2…“ (и в текстовете), контрагентите — „контрагент 1, 2…“, "
                  "проверяващите — „проверяващ 1, 2…“, "
                  "файловете — „файл 1, 2…“, номерата от 9–13 цифри — „[номер]“. Други имена в текстовете скриптът "
                  f"не намира сам: скрити ръчно (--hide) — {len(cl.hide)}. Сумите остават (итоговете и разликите "
                  "в проверките)." if anonymize else
                  "с имена и ЕИК — файлът е за вътрешно ползване в офиса")):
        wn.append([k, v], styles=[bold, wrap])
    wn.widths.update({1: 18, 2: 100})
    wb.save(out)
    json_path = os.path.splitext(out)[0] + ".json"

    def plain(rows):
        return [{k: (str(v) if isinstance(v, Decimal) else v) for k, v in r.items()} for r in rows]

    with open(json_path, "w", encoding="utf-8") as f:
        json.dump({"format": "scheti-reporting-log/1", "plugin": E.plugin_version(), "anonymized": anonymize,
                   "feedback": plain(fb_rows), "history": plain(history_rows), "rules": plain(rule_rows)},
                  f, ensure_ascii=False, indent=1)
    return out, json_path, len(fb_rows), len(history_rows), len(rule_rows)


# ----------------------------------------------------------------------------- the command
def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--version", action="version", version=f"reporting {E.plugin_version()}")
    sub = ap.add_subparsers(dest="command", required=True)
    p = sub.add_parser("clients", help="клиентите с отчети")
    p.add_argument("--clients", help="папката scheti-clients")
    p = sub.add_parser("show", help="един клиент: отчетите, правилата, обратната връзка")
    p.add_argument("eik")
    p.add_argument("--all", action="store_true", help="цялата история, не само последните 15")
    p.add_argument("--clients", help="папката scheti-clients")
    p = sub.add_parser("add", help="запиши обратна връзка или решение (JSON файл)")
    p.add_argument("entry", help="JSON файл със записа")
    p.add_argument("--clients", help="папката scheti-clients")
    p = sub.add_parser("list", help="записите на обратната връзка")
    p.add_argument("--client", help="само за този ЕИК")
    p.add_argument("--json", action="store_true")
    p.add_argument("--clients", help="папката scheti-clients")
    p = sub.add_parser("export", help="Excel (и .json) за разработчика")
    p.add_argument("--out", help="по подразбиране obratna-vrazka-otcheti_<дата>.xlsx в текущата папка")
    p.add_argument("--since", help="само от тази дата (дд.мм.гггг)")
    p.add_argument("--client", help="само за този ЕИК")
    p.add_argument("--anonymize", action="store_true",
                   help="без имената и ЕИК на клиентите, без контрагентите, файловете и номерата")
    p.add_argument("--hide", action="append", default=[], metavar="ТЕКСТ",
                   help="текст, който да не излиза (име на лице, адрес…); може няколко пъти")
    p.add_argument("--clients", help="папката scheti-clients")
    args = ap.parse_args(argv)
    root = os.path.abspath(args.clients) if args.clients else find_root(os.getcwd())
    try:
        if args.command == "clients":
            print_clients(root, all_clients(root))
        elif args.command == "show":
            s = client_summary(root, args.eik)
            if s is None:
                print(f"Няма отчети за ЕИК {eik_of(args.eik)} в {root}.")
            else:
                print_show(s, args.all)
        elif args.command == "add":
            with open(args.entry, encoding="utf-8-sig") as f:
                try:
                    entry = json.load(f)
                except json.JSONDecodeError as e:
                    raise E.InputError(f"невалиден JSON ({e.msg}, ред {e.lineno})")
            kept = add(root, entry)
            print(f"Записано: {kept['id']} — {feedback_path(root)}")
        elif args.command == "list":
            entries = load_feedback(root)
            if args.client:
                eik = eik_of(args.client)
                entries = [e for e in entries if (e.get("client") or {}).get("eik") == eik]
            if args.json:
                print(json.dumps(entries, ensure_ascii=False, indent=1))
            elif not entries:
                print(f"Няма записана обратна връзка за отчетите ({feedback_path(root)}).")
            else:
                print(f"Обратна връзка за отчетите: {len(entries)} ({feedback_path(root)})")
                for e in entries:
                    c = e.get("client") or {}
                    print(f"  {e.get('id')} {str(e.get('at', ''))[:10]} {e.get('type')} · {e.get('skill') or '—'} · "
                          f"{c.get('name') or c.get('eik') or 'без клиент'}: {e.get('what')}"
                          + (f" → {e['correct']}" if e.get("correct") else ""))
        elif args.command == "export":
            since = E.to_date(args.since, "--since") if args.since else None
            out = args.out or os.path.join(os.getcwd(), f"obratna-vrazka-otcheti_{_dt.date.today():%Y-%m-%d}.xlsx")
            path, json_path, n_fb, n_hist, n_rules = export(root, out, since, args.client, args.anonymize, args.hide)
            print(f"Изведени: обратна връзка {n_fb}, история {n_hist}, правила {n_rules} — {os.path.abspath(path)} "
                  f"(и {os.path.basename(json_path)})")
    except E.InputError as e:
        print(f"ГРЕШКА: {e}")
        return 2
    except PermissionError:
        print("Файлът не може да се запише — отворен ли е в Excel? Затворете го и опитайте пак.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
