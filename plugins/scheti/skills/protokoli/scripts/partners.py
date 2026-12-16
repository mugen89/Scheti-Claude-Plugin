#!/usr/bin/env python3
"""partners — a number for every partner that has none the program can use, before the file is built.

    python partners.py propose documents.json [more.json …] --report "Асоциирани ИН.XLS" --out nomera.json
                               [--excel kontragenti.xlsx] [--questions vaprosi.xlsx] [--first 999999999999999-0261]
    python partners.py apply nomera.json documents.json [more.json …] --accept намерен 4 7
                               [--set 5=999999999999999-0208] [--answers vaprosi.xlsx] [--remember]

Счетоводство Плюс knows a partner by its number. A Bulgarian ДДС № / ЕИК and an EU VAT number stay
as the client gives them. A partner outside the EU comes with its own country's tax number, or with
none, and the program has it under another one — usually fifteen nines and a suffix
(general-truths.md §4). An engine that sees nine digits, or nothing, takes the partner for a
Bulgarian one.

propose looks each such partner up by name in the program's current report „Асоциирани ИН по ЗДДС
към подсметки“ and proposes the number it has there; a partner that is not there gets the next
number of the client's own series. It writes the proposals to --out and changes nothing else.
apply writes the accepted numbers into the documents files. Nothing is accepted by itself.

The proposals are for this import only: the report is asked for every time, because the
accountants open partners by hand. What --remember keeps in the client's profile is names, never
numbers: „Alfa Pvt Ltd“ in the client's files is „Alfa Private Limited“ in the program.
"""
from __future__ import annotations

import argparse
import difflib
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bank_match as M  # noqa: E402
import clients  # noqa: E402
import lookup  # noqa: E402
import reports as R  # noqa: E402
import scheti_engine as E  # noqa: E402

FORMAT = "scheti-partners/1"
NINES = lookup.NINES
FOUND, LIKELY, NEW, ASK = "намерен", "вероятен", "нов", "без предложение"
STATUSES = (FOUND, LIKELY, NEW, ASK)
_FORMS = {"LIMITED": "LTD", "ООД": "OOD", "ЕООД": "EOOD", "АД": "AD", "ЕАД": "EAD", "CORPORATION": "CORP", "INCORPORATED": "INC"}
_FORM = re.compile(r"\b(LTD|LIMITED|LLC|LLP|INC|INCORPORATED|CORP|CORPORATION|GMBH|AG|S\.?A|B\.?V|PLC|KFT|S\.?R\.?L|S\.?P\.?A|"
                   r"W\.?L\.?L|FZE|PTE|PTY|D\.?O\.?O|OOD|EOOD|AD|EAD|ООД|ЕООД|АД|ЕАД)\b")
_BULGARIAN = re.compile(r"(?<![\w.])(ООД|ЕООД|АД|ЕАД|ЕТ|СД|КД|КДА|ДЗЗД|OOD|EOOD|EAD)(?![\w.])", re.I)


def forms(name):
    """The legal forms in a name: „… Inc.“ and „… GmbH“ are two firms."""
    found = {m.group(1).replace(".", "") for m in _FORM.finditer(str(name or "").upper())}
    return {_FORMS.get(f, f) for f in found}


# ----------------------------------------------------------------------------- the report
def load_report(path):
    """The associates report; from a folder, the newest one in it."""
    if not os.path.isdir(path):
        rep = R.load(path)
        if rep["kind"] != "numbers":
            raise E.InputError(f"{os.path.basename(path)}: това е „{R.TITLES[rep['kind']]}“, а трябва „Асоциирани ИН по ЗДДС към подсметки“")
        return rep
    found = []
    for name in sorted(os.listdir(path)):
        if name.lower().endswith((".xls", ".xlsx", ".csv")) and not name.startswith("~$"):
            try:
                rep = R.load(os.path.join(path, name))
            except E.InputError:
                continue
            if rep["kind"] == "numbers":
                found.append(rep)
    if not found:
        raise E.InputError(f"{path}: няма справка „Асоциирани ИН по ЗДДС към подсметки“")
    return max(found, key=lambda rep: (rep["date"] is not None, rep["date"] or 0))


class Register:
    """The report as partners: one number, the names and the accounts it has."""

    def __init__(self, rep, side):
        self.rep, self.side, self.by_number = rep, side, {}
        for row in rep["numbers"]:
            if not row["vat"]:
                continue
            p = self.by_number.setdefault(row["vat"], {"number": row["vat"], "names": [], "accounts": []})
            for name in (row["partner"], row["sub_name"]):           # the partner's own name leads
                if name and name not in p["names"]:
                    p["names"].append(name)
            p["partner"] = p.get("partner") or row["partner"]
            p["accounts"].append(f"{row['account']}/{row['sub']}")
        self.by_key = {E.normalize_id(number): p for number, p in self.by_number.items()}
        self.words = {}
        for p in self.by_number.values():
            p["words"] = [M.name_words(n) for n in p["names"]]
            for w in {w for ws in p["words"] for w in ws}:
                self.words[w] = self.words.get(w, 0) + 1

    def common(self, words):
        """Words that many partners have — „LOGISTICS“ — say nothing about who one is."""
        return all(self.words.get(w, 0) > 2 for w in words)

    def likeness(self, words, other):
        """0…2, as bank_match.same_name, without the matches that rest on common words only."""
        score = M.same_name(words, other)
        if score == 1 and self.common(min((set(words), set(other)), key=len)):
            score = difflib.SequenceMatcher(None, "".join(words), "".join(other)).ratio()
            score = score if score >= 0.88 else 0
        if not score and words and other and words[0] == other[0] and len(words[0]) > 3 and not self.common(words[:1]):
            return 0.6                                             # the same first word, and few have it
        return score

    def look_up(self, names, limit=4):
        """The partners with such a name, the surest first: [(rank, partner, its name)]. The rank: how
        alike the names are, 2 the same text as the partner's (1 as its sub-account's), an account of the right side."""
        out = []
        for p in self.by_number.values():
            best = (0, 0, "")
            for n in names:
                for w, other in zip(p["words"], p["names"]):
                    score = self.likeness(M.name_words(n), w)
                    if score > 1.4 and forms(n) and forms(other) and forms(n) != forms(other):
                        score = 1.2                                # the same words, another legal form
                    same = _squeezed(n) == _squeezed(other)
                    best = max(best, (2 if same else score, (2 if other == p["partner"] else 1) if same else 0, other))
            if best[0]:
                out.append(((*best[:2], any(a.startswith(self.side) for a in p["accounts"])), p, best[2]))
        return sorted(out, key=lambda x: x[0], reverse=True)[:limit]

    def series(self):
        """How the client's substitute numbers go on: ("running", highest, prefix, width), ("letters",) or None."""
        runs, letters = {}, 0
        for number in self.by_number:
            suffix = number[len(NINES):] if number.startswith(NINES) else ""
            m = re.fullmatch(r"(\D*)(\d+)", suffix)
            if m:
                runs.setdefault((m.group(1), len(m.group(2))), []).append(int(m.group(2)))
            elif suffix:
                letters += 1
        if runs and max(map(len, runs.values())) >= letters:
            (prefix, width), values = max(runs.items(), key=lambda kv: len(kv[1]))
            return "running", max(values), prefix, width
        return ("letters",) if letters else None


def _squeezed(name):
    return re.sub(r"\W", "", str(name or "").upper())


# ----------------------------------------------------------------------------- the partners of the documents
def read_documents(path):
    with open(path, encoding="utf-8-sig") as f:
        data = json.load(f)
    if not isinstance(data.get("documents"), list):
        raise E.InputError(f"{path}: не е файл с документи (scheti-documents)")
    return data


def party_of(data, doc):
    return (doc.get("supplier") if data.get("kind") == "protocols" else doc.get("counterparty")) or {}


def key_of(party):
    """One partner: its number, or its name when it has none."""
    return E.normalize_id(party.get("vat") or party.get("eik") or "") or "име: " + lookup.fold_name(str(party.get("name") or ""))


def collect(files):
    """[{key, old, names, documents, currencies}] over the files, and the kind's side (40 / 41)."""
    order, side = {}, "40"
    for data in files:
        side = "41" if data.get("kind") == "sales" else side
        for doc in data["documents"]:
            party = party_of(data, doc)
            p = order.setdefault(key_of(party), {"key": key_of(party), "old": str(party.get("vat") or party.get("eik") or "").strip(),
                                                 "names": [], "documents": 0})
            name = " ".join(str(party.get("name") or "").split())
            if name and name not in p["names"]:
                p["names"].append(name)
            p["documents"] += 1
    return list(order.values()), side


def next_numbers(series, taken, first):
    """Gives the next free substitute number for a name, by the client's series."""
    state = {"at": None}
    if first:
        m = re.fullmatch(rf"{NINES}(\D*)(\d+)", first.replace(" ", ""))
        if not m:
            raise E.InputError(f"--first: „{first}“ не е номер от вида {NINES}-0261")
        series = ("running", int(m.group(2)) - 1, m.group(1), len(m.group(2)))

    def give(name):
        if not series:
            return ""
        if series[0] == "letters":
            number = NINES + "".join(ch for ch in lookup.fold_name(name) if ch.isalnum())[:5]
            return "" if number in taken else number
        _how, highest, prefix, width = series
        state["at"] = (state["at"] or highest) + 1
        while f"{NINES}{prefix}{state['at']:0{width}d}" in taken:
            state["at"] += 1
        return f"{NINES}{prefix}{state['at']:0{width}d}"
    return give


def profile_of(files, paths, root=None):
    """(the path of the client's profile, the profile) — by the ЕИК in the documents; ("", {}) when it is not known."""
    eik = next((E.extract_digits((data.get("company") or {}).get("eik")) for data in files if data.get("company")), "")
    if not eik:
        return "", {}
    path = os.path.join(clients.client_dir(os.path.abspath(root) if root else clients.find_root(paths[0], os.getcwd()), eik), clients.PROFILE)
    return path, clients._read_json(path) if os.path.exists(path) else {}


def propose(files, rep, first="", known=None):
    """{kept: {group: count}, partners: [a proposal for each partner that needs one]}. known: the client's
    remembered names, {name in its files: name in the program}."""
    found, side = collect(files)
    known = {_squeezed(name): program for name, program in (known or {}).items()}
    reg = Register(rep, side)
    taken = set(reg.by_number) | {p["old"].replace(" ", "").upper() for p in found}
    series = reg.series()
    noted = max((n for n in rep.get("noted") or [] if re.fullmatch(rf"{NINES}\D*\d+", n)), default="")
    if not first and series and series[0] == "running" and noted > f"{NINES}{series[2]}{series[1]:0{series[3]}d}":
        first = noted
    give = next_numbers(series, taken, first)
    kept, out = {}, []
    for p in found:
        a = lookup.analyse(p["old"])
        in_report = reg.by_key.get(p["key"])
        if a["group"] in ("BG", "EU") and a["ok"] or in_report and a["group"] != "substitute":
            group = "вече в справката" if a["group"] not in ("BG", "EU") else {"BG": "България", "EU": "ЕС"}[a["group"]]
            kept[group] = kept.get(group, 0) + 1
            continue
        kept_names = [known[k] for k in map(_squeezed, p["names"]) if k in known]
        like = reg.look_up(p["names"] + kept_names)
        row = {"n": len(out) + 1, "key": p["key"], "names": p["names"], "old": p["old"], "kind": a["kind"], "documents": p["documents"],
               "number": "", "status": ASK, "why": "", "others": [], "ok": False}
        if a["group"] == "substitute":
            if in_report and any(reg.likeness(M.name_words(n), w) for n in p["names"] for w in in_report["words"]):
                kept["със заместващ номер от справката"] = kept.get("със заместващ номер от справката", 0) + 1
                continue
            own = [x for x in like if x[1] is not in_report][:1]
            if in_report:
                row.update(why=f"номерът в справката е на „{in_report['names'][0]}“", number=own[0][1]["number"] if own else "", status=LIKELY if own else ASK)
            elif own:
                row.update(number=own[0][1]["number"], status=LIKELY,
                           why=f"номерът във файла е нов, а в справката има „{own[0][2]}“ ({', '.join(own[0][1]['accounts'])})")
            else:
                row.update(number=p["old"], status=NEW, why="номерът от файла го няма в справката — ще се отвори нов контрагент")
            out.append(row)
            continue
        top = [x for x in like if x[0] == like[0][0]]
        bulgarian = any(_BULGARIAN.search(n) for n in p["names"])
        if top:
            (score, same, _mine), q, name = top[0]
            where = f"„{name}“, {', '.join(q['accounts'])}"
            near = [x for x in like[1:] if x[0][0] >= min(score, 1.2)]       # as good as the first one, or nearly
            row["others"] = [f"{x[1]['number']} „{x[1]['partner'] or x[2]}“ ({', '.join(x[1]['accounts'])})" for x in near]
            if len(top) > 1:
                row["why"] = f"няколко с такова име в справката: {q['number']} {where}"
            elif score >= 1.5 and (same == 2 or not near) and (q["number"].startswith(NINES) or bulgarian):
                row.update(number=q["number"], status=FOUND, why=where + (" — запомнено име" if name in kept_names else ""))
            else:
                row.update(number=q["number"], status=LIKELY, why=f"прилича на {where}")
        elif bulgarian:
            row["why"] = "български контрагент без верен номер — трябва ЕИК от документа"
        else:
            number = give(p["names"][0] if p["names"] else "")
            row.update(number=number, status=NEW if number else ASK,
                       why="няма го в справката" + ("" if number else " — по каква схема са номерата при този клиент?"))
            taken.add(number)
        out.append(row)
    return {"format": FORMAT, "report": rep["file"], "date": E.fmt_date(rep["date"]) if rep["date"] else "",
            "firm": rep["firm"], "noted": first if first == noted else "", "kept": kept, "partners": out,
            "register": {p["number"]: p["partner"] or p["names"][0] for p in reg.by_number.values() if p["names"]}}


# ----------------------------------------------------------------------------- showing and applying
def table(rows):
    out = ["| № | контрагент | номер във файла | предложение | защо | док. |", "|---|---|---|---|---|---:|"]
    for r in rows:
        out.append(f"| {r['n']} | {' / '.join(r['names']) or '(без име)'} | {r['old'] or '—'} | {r['number'] or '?'} | {r['why']}"
                   + (f"; други: {'; '.join(r['others'])}" if r["others"] else "") + f" | {r['documents']} |")
    return out


def questions_of(res):
    """One question for each partner that is not simply found."""
    out = []
    for r in res["partners"]:
        who = " / ".join(r["names"]) or "(без име)"
        if r["status"] == LIKELY:
            out.append({"n": r["n"], "about": who, "question": f"{who}: {r['why']} — същият ли е? „Да“ — с номер {r['number']}.", "proposal": "да"})
        elif r["status"] == NEW:
            out.append({"n": r["n"], "about": who, "question": f"{who}: {r['why']}. Нов контрагент с номер {r['number']}?", "proposal": "да"})
        elif r["status"] == ASK:
            others = f" ({'; '.join(r['others'])})" if r["others"] else ""
            out.append({"n": r["n"], "about": who, "question": f"{who}: {r['why']}{others}. Кой е номерът му?", "proposal": ""})
    return out


def report(res):
    rows, kept = res["partners"], res["kept"]
    out = [f"Справка: {res['report']} — {res['firm'] or 'без име на фирма'}" + (f", към {res['date']}" if res["date"] else ""),
           "Номерата остават: " + (", ".join(f"{k} {n}" for k, n in kept.items()) or "никой") + ".",
           f"Трябва номер от програмата: {len(rows)}."]
    for status, title in ((FOUND, "Намерени в справката"), (LIKELY, "Вероятни — името се различава"), (NEW, "Нови — следващите номера"), (ASK, "Без предложение")):
        part = [r for r in rows if r["status"] == status]
        if part:
            out += ["", f"{title} ({len(part)}):", *table(part)]
    qs = questions_of(res)
    found = [r for r in rows if r["status"] == FOUND]
    if found or qs:
        out += ["", "Въпроси:"]
    if res["noted"] and any(r["status"] == NEW for r in rows):
        out.append(f"  Над таблицата в справката е записан {res['noted']}. Това ли е първият свободен номер? Предлагам да.")
    if found:
        out.append(f"  Намерените {len(found)} са със същото име в справката. С тези номера ли да ги запиша? Предлагам да.")
    out += [f"  {q['n']}. {q['question']}" + (f" Предлагам {q['proposal']}." if q["proposal"] else "") for q in qs]
    return out


def decide(res, accept, given, sheets):
    """Marks what the accountant accepted or corrected; returns what could not be read."""
    rows, notes = {r["n"]: r for r in res["partners"]}, []
    words = {w.lower() for w in accept if not w.isdigit()}
    unknown = words - {s.lower() for s in STATUSES} - {"всички"}
    if unknown:
        raise E.InputError(f"--accept: {', '.join(sorted(unknown))} — номер от списъка или {', '.join(STATUSES[:3])}, всички")
    numbers = {int(w) for w in accept if w.isdigit()}
    for path in sheets:
        import questions
        for q in questions.read(path):
            if R.fold(q["answer"]) == "да" and not q["note"]:
                numbers.add(q["no"])
            elif q["answer"] or q["note"]:
                notes.append(f"! {q['no']}. във въпросника е „{' — '.join(x for x in (q['answer'], q['note']) if x)}“ — дайте номера с --set {q['no']}=…")
    for n in numbers - rows.keys():
        raise E.InputError(f"--accept: няма контрагент {n} в списъка")
    for r in rows.values():
        if r["number"] and (r["n"] in numbers or r["status"] in words or "всички" in words):
            r["ok"] = True
    for text in given:
        n, _eq, number = text.partition("=")
        if not n.strip().isdigit() or int(n) not in rows or not number.strip():
            raise E.InputError(f"--set „{text}“: пише се номерът от списъка = номерът на контрагента, например 5={NINES}-0208")
        if len(number.strip()) > lookup.MAX_PARTNER_NUMBER:
            raise E.InputError(f"--set „{text}“: номерът е до {lookup.MAX_PARTNER_NUMBER} знака")
        rows[int(n)].update(number=number.strip(), ok=True, status="даден", why="от счетоводителя")
    return notes


def apply(res, files):
    """Writes the accepted numbers into the documents; returns ({n: documents}, the partners left without one)."""
    by_key, done, left = {r["key"]: r for r in res["partners"]}, {}, {}
    for data in files:
        for doc in data["documents"]:
            party = party_of(data, doc)
            r = by_key.get(key_of(party))
            if not r:
                continue
            if not r["ok"]:
                left[r["n"]] = r
                continue
            party["vat"] = r["number"]
            party.pop("eik", None)                                 # the partner's own number from the file
            done[r["n"]] = done.get(r["n"], 0) + 1
    return done, list(left.values())


def remember(res, path, profile, files):
    """Keeps in the client's profile the names that differ from the program's. How many are new."""
    names, new = profile.setdefault("partner_names", {}), 0
    for r in res["partners"]:
        program = res["register"].get(r["number"]) if r["ok"] else None
        for name in r["names"] if program else ():
            if _squeezed(name) != _squeezed(program) and names.get(name) != program:
                names[name], new = program, new + 1
    if new:
        profile.setdefault("format", "scheti-profile/1")
        profile.setdefault("company", next(data["company"] for data in files if data.get("company")))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        clients._write_json(path, profile)
    return new


def write_excel(path, res):
    import xlsx_writer as X
    wb = X.Workbook()
    head, wrap = wb.style(bold=True, fill="D9E1F2", wrap=True, valign="top"), wb.style(wrap=True, valign="top")
    look = wb.style(wrap=True, valign="top", fill="FFF2CC")
    ws = wb.add_sheet("Контрагенти")
    for c, h in enumerate(("№", "Контрагент", "Номер във файла", "Вид номер", "Статус", "Предложен номер", "Защо", "Други подобни", "Документи"), 1):
        ws.set(1, c, h, head)
    for i, r in enumerate(res["partners"], 2):
        cells = (r["n"], " / ".join(r["names"]), r["old"], r["kind"], r["status"], r["number"], r["why"], "; ".join(r["others"]), r["documents"])
        for c, v in enumerate(cells, 1):
            ws.set(i, c, v, wrap if r["status"] == FOUND else look)
    ws.widths.update({1: 5, 2: 44, 3: 24, 4: 26, 5: 14, 6: 24, 7: 60, 8: 50, 9: 10})
    ws.freeze = "A2"
    wb.save(path)


def _save(path, data):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)


def main(argv=None):
    lookup._utf8_stdout()
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--version", action="version", version=f"scheti {E.plugin_version()}")
    sub = ap.add_subparsers(dest="command", required=True)
    p = sub.add_parser("propose", help="контрагентите без използваем номер → предложения от справката")
    p.add_argument("documents", nargs="+")
    p.add_argument("--report", required=True, help="„Асоциирани ИН по ЗДДС към подсметки“ (или папката с нея)")
    p.add_argument("--out", required=True, help="предложенията (JSON)")
    p.add_argument("--excel")
    p.add_argument("--questions")
    p.add_argument("--first", default="", help="първият нов номер, когато счетоводителят го каже")
    p.add_argument("--clients", help="папката scheti-clients")
    p = sub.add_parser("apply", help="приетите номера → в документите")
    p.add_argument("proposals")
    p.add_argument("documents", nargs="+")
    p.add_argument("--accept", nargs="*", default=[], help="номера от списъка или намерен, вероятен, нов, всички")
    p.add_argument("--set", nargs="*", default=[], dest="given", help="5=999999999999999-0208")
    p.add_argument("--answers", nargs="*", default=[], help="попълненият въпросник")
    p.add_argument("--remember", action="store_true", help="запомни в профила кое име в програмата кой контрагент е (не номерата)")
    p.add_argument("--clients", help="папката scheti-clients")
    args = ap.parse_args(argv)
    try:
        files = [read_documents(p) for p in args.documents]
        profile_path, profile = profile_of(files, args.documents, args.clients)
        if args.command == "propose":
            res = propose(files, load_report(args.report), args.first, profile.get("partner_names"))
            print("\n".join(report(res)))
            _save(args.out, res)
            if args.excel:
                write_excel(args.excel, res)
                print(f"\nСписък в Excel: {os.path.abspath(args.excel)}")
            if args.questions:
                import questions
                qs = [dict(q, no=q["n"], choices=questions.DEFAULT_CHOICES) for q in questions_of(res)]
                if qs:
                    questions.write(args.questions, "Номера на контрагентите", qs)
                    print(f"Въпросник: {os.path.abspath(args.questions)} — {len(qs)} въпроса")
            print(f"\nПредложенията са в {os.path.abspath(args.out)}; в документите нищо не е променено.")
            return 0
        with open(args.proposals, encoding="utf-8") as f:
            res = json.load(f)
        if res.get("format") != FORMAT:
            raise E.InputError(f"{args.proposals}: не е файл от partners.py propose")
        notes = decide(res, args.accept, args.given, args.answers)
        done, left = apply(res, files)
        for documents, data in zip(args.documents, files):
            _save(documents, data)
        _save(args.proposals, res)
        print(f"Записани номера: {len(done)} контрагента в {sum(done.values())} документа.")
        for r in res["partners"]:
            if r["n"] in done:
                print(f"  {r['n']}. {' / '.join(r['names'])}: {r['old'] or '(няма)'} → {r['number']}")
        for note in notes:
            print(note)
        if args.remember:
            print(f"Запомнени имена: {remember(res, profile_path, profile, files)} нови — в {profile_path}" if profile_path else
                  "Имената не са запомнени: в документите няма ЕИК на фирмата (company.eik).")
        if left:
            print(f"Без приет номер още: {len(left)} — " + "; ".join(f"{r['n']}. {' / '.join(r['names'])}" for r in left))
            return 1
        return 0
    except (E.InputError, OSError, json.JSONDecodeError) as e:
        print(f"Грешка: {e}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
