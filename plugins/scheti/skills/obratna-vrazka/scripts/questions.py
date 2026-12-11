#!/usr/bin/env python3
"""questions — many questions for the accountant at once, as an Excel sheet to fill in.

    python questions.py write vaprosi.json --out vaprosi.xlsx
    python questions.py read vaprosi.xlsx [--json]

A few questions are asked in the conversation, each answerable with да / не.
When there are more (references/interaction.md), Claude writes them to a
workbook: one row per question with Claude's proposal, a drop-down „Отговор“
(да / не, or the question's own choices) and a free „Бележка“. The accountant
fills it in, saves it and gives it back; read prints the answers.

The questions file (JSON):

    {"title": "Покупки 11.2026 — Примерна фирма ООД",
     "questions": [
       {"question": "Да остане ли Дт 602 и за чуждестранните доставчици?",
        "proposal": "не — отделна сметка 6021",
        "about": "№ 123, № 456",                       the documents or the rows it is about
        "choices": ["да", "не"]},                        optional; да / не by default
       …]}
"""
from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scheti_engine as E  # noqa: E402

HEAD = ["№", "За какво", "Въпрос", "Предложение на Claude", "Отговор", "Бележка"]
DEFAULT_CHOICES = ["да", "не"]
FIRST_ROW = 5            # the first question's row


def load_questions(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
    except json.JSONDecodeError as e:
        raise E.InputError(f"{path}: невалиден JSON ({e.msg}, ред {e.lineno})")
    qs = data.get("questions") if isinstance(data, dict) else data
    if not isinstance(qs, list) or not qs:
        raise E.InputError(f"{path}: няма въпроси („questions“)")
    out = []
    for i, q in enumerate(qs, start=1):
        if isinstance(q, str):
            q = {"question": q}
        text = str(q.get("question") or "").strip()
        if not text:
            raise E.InputError(f"въпрос {i}: празен")
        choices = [str(c).strip() for c in (q.get("choices") or DEFAULT_CHOICES) if str(c).strip()]
        out.append({"no": i, "question": text, "proposal": str(q.get("proposal") or "").strip(),
                    "about": str(q.get("about") or "").strip(), "choices": choices or DEFAULT_CHOICES})
    return (data.get("title") if isinstance(data, dict) else "") or "", out


def write(path, title, questions):
    import xlsx_writer as X
    wb = X.Workbook()
    big = wb.style(bold=True, size=13)
    note = wb.style(italic=True, color="595959", wrap=True, valign="top")
    head = wb.style(bold=True, fill="D9E1F2", wrap=True, valign="top", border_bottom=True)
    wrap = wb.style(wrap=True, valign="top")
    answer = wb.style(fill="FFF2CC", valign="top")
    ws = wb.add_sheet("Въпроси")
    ws.set(1, 1, title or "Въпроси за потвърждение", big)
    ws.set(2, 1, "Изберете отговор в жълтата колона „Отговор“ (стрелката в клетката) и при нужда пишете в "
                 "„Бележка“. Запишете файла и го върнете на Claude.", note)
    ws.merge(2, 1, 2, len(HEAD))
    ws.heights[2] = 32
    for c, h in enumerate(HEAD, start=1):
        ws.set(4, c, h, head)
    row = FIRST_ROW
    for q in questions:
        ws.set(row, 1, q["no"], wrap)
        ws.set(row, 2, q["about"], wrap)
        ws.set(row, 3, q["question"], wrap)
        ws.set(row, 4, q["proposal"], wrap)
        ws.set(row, 5, None, answer)
        ws.set(row, 6, None, wrap)
        ws.choice(row, 5, row, q["choices"])
        row += 1
    ws.widths.update({1: 5, 2: 24, 3: 60, 4: 36, 5: 14, 6: 40})
    ws.freeze = "A5"
    wb.save(path)
    return path


def read(path):
    """[{no, question, proposal, answer, note}] from a filled-in workbook."""
    import tables
    try:
        sheets = tables.load(path)
    except tables.TableError as e:
        raise E.InputError(str(e))
    sh = next((s for s in sheets if s.name == "Въпроси"), sheets[0] if sheets else None)
    if sh is None:
        raise E.InputError(f"{path}: празен файл")
    head_row, cols = None, {}
    for r_no, r in enumerate(sh.rows, start=1):
        texts = [str(v).strip() if v is not None else "" for v in r]
        if "Въпрос" in texts and "Отговор" in texts:
            head_row, cols = r_no, {t: i for i, t in enumerate(texts) if t}
            break
    if head_row is None:
        raise E.InputError(f"{path}: не намирам реда със заглавията „Въпрос“ и „Отговор“")

    def cell(r, name):
        i = cols.get(name)
        v = r[i] if i is not None and i < len(r) else None
        if isinstance(v, float) and v.is_integer():
            v = int(v)
        return "" if v is None else str(v).strip()
    out = []
    for r in sh.rows[head_row:]:
        q = cell(r, "Въпрос")
        if not q:
            continue
        no = cell(r, "№")
        out.append({"no": int(no) if no.isdigit() else no, "about": cell(r, "За какво"), "question": q,
                    "proposal": cell(r, "Предложение на Claude"), "answer": cell(r, "Отговор"),
                    "note": cell(r, "Бележка")})
    return out


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--version", action="version", version=f"scheti {E.plugin_version()}")
    sub = ap.add_subparsers(dest="command", required=True)
    p = sub.add_parser("write", help="въпросите (JSON) → Excel за попълване")
    p.add_argument("questions")
    p.add_argument("--out", required=True)
    p = sub.add_parser("read", help="попълненият Excel → отговорите")
    p.add_argument("file")
    p.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    try:
        if args.command == "write":
            title, qs = load_questions(args.questions)
            write(args.out, title, qs)
            print(f"Въпросите са записани: {os.path.abspath(args.out)} — {len(qs)} въпроса")
        else:
            answers = read(args.file)
            if args.json:
                print(json.dumps(answers, ensure_ascii=False, indent=1))
                return 0
            missing = [a for a in answers if not a["answer"]]
            print(f"Отговори: {len(answers) - len(missing)} от {len(answers)}")
            for a in answers:
                print(f"  {a['no']}. {a['answer'] or '(без отговор)'} — {a['question']}"
                      + (f" · бележка: {a['note']}" if a["note"] else ""))
            if missing:
                print("Без отговор: " + ", ".join(str(a["no"]) for a in missing) + " — питайте за тях.")
    except E.InputError as e:
        print(f"Грешка: {e}")
        return 2
    except PermissionError:
        print("Файлът не може да се запише — отворен ли е в Excel? Затворете го и опитайте пак.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
