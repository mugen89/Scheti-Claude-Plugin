#!/usr/bin/env python3
"""operations — the codes of „Счетоводни операции“ in Счетоводство Плюс, and the operations an import file uses.

    python operations.py list                     the program's codes (131)
    python operations.py list услуги              … those whose name has the text
    python operations.py propose 7031 602 4021    the usual code for each account, with the program's name
    python operations.py file prodazhbi.txt       the operations of an import file (--json)

Every statement of an import file carries an operation code. The codes are the
program's own „Счетоводни операции“ — one list for every client (CODES). Which
code a client's documents get is the accountant's choice: usually the first
three digits of the main account (7031 → 703, 602 → 602), sometimes another
(протоколи → 459). Propose it, confirm it once for the client, keep it in the
client's profile (references/operation-codes.md).

The text of the diary rows (Prod / POK — дневник к.8 „вид на стоката/услугата“)
is not the program's name of the code: it goes into the дневник and to НАП as
written, at most 30 characters. The program's name is only a fallback; the
column is for a short description of what was sold or bought.

The table of a file — one row per statement (main / payment), code and diary
text, with the program's name, the accounts and the documents — is printed by
build.py and insights.py under the accounts table and is the sheet
„Операции“ of the review workbook.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scheti_engine as E  # noqa: E402

# The program's list, as the program spells it („Плочено“, „Прикючвателни“ included),
# from the office's copy of Счетоводство Плюс (12.2026).
CODES = {
    "101": "Начисляване на записан капитал",
    "102": "Внасяне на основен капитал",
    "103": "Изменение на капитала",
    "112": "Отписване на преоценъчен резерв",
    "121": "Покриване на загуба",
    "122": "Разпределена печалба",
    "123": "Пренасяне на финансов резултат от минали години",
    "151": "Получен кредит",
    "152": "Погасяване на кредит",
    "159": "Лизингова вноска",
    "200": "Придобиване на Дълготраен актив",
    "201": "Покупка на Дълготраен актив чрез финансов лизинг",
    "203": "Заприхождаване на дълготраен актив",
    "204": "Увеличаване стойността на Дълготраен актив",
    "211": "Подобрение на нает дълготраен актив",
    "212": "Преоценка/обезценка на отчетна стойност",
    "213": "Преоценка на натрупана амортизация",
    "214": "Отписване на Дълготраен актив",
    "215": "Отписване на амортизация",
    "220": "Придобиване на участие в дъщерни или асоциирани предприятия",
    "223": "Продажба на участие в дъщерни или асоциирани предприятия",
    "224": "Трансформация на земя или сграда в инвестиционен имот",
    "231": "Възникнала репутация",
    "232": "Обезценка/Амортизация на репутация",
    "301": "Заприходени/Приети стоково-материални запаси",
    "302": "Покупка на материали",
    "303": "Заприходена готова продукция",
    "304": "Покупка на стоки",
    "305": "Върнати стоково-материални запаси",
    "306": "Вътрешен трансфер на стоково-материални запаси",
    "307": "Влагане на стоково-материални запаси в производство",
    "308": "Реализация на стоково-материални запаси",
    "309": "Обезценка / Корекция на обезценка на стоково-материални запаси",
    "310": "Заприходени излишъци на стоково-материални запаси",
    "311": "Отписани липси/брак на стоково-материални запаси",
    "401": "Плащане на доставчик",
    "402": "Аванс по доставка от доставчик",
    "411": "Плащане от клиенти",
    "412": "Аванс от клиент",
    "420": "Начисления и удръжки по граждански договори",
    "421": "Начисления и удръжки по трудови договори",
    "422": "Отпуснат служебен аванс",
    "423": "Отчетен служебен аванс",
    "424": "Изплатени възнаграждения",
    "425": "Изплащане на дивиденти",
    "428": "Начислена авансова вноска за корпоративен данък",
    "429": "Платена авансова вноска за корпоративен данък",
    "430": "Възстановен данък",
    "431": "Прихващане на данък",
    "432": "Допълнително установени данъчни и осигурителни задължения по ревизионен акт",
    "433": "Активи и пасиви по отсрочени данъци",
    "444": "Вземане по съдебен спор",
    "445": "Присъдено / Отхвърлено вземане по съдебен спор",
    "451": "Начислени местни данъци и такси",
    "452": "Начислен Корпоративен данък",
    "453": "Платен данък",
    "455": "Начислен патентен данък",
    "457": "Начислено мито/акциз",
    "458": "Начислен алтернативен данък / данък при източника/ данък върху разходите",
    "459": "Самоначислен ДДС",
    "461": "Платени осигуровки",
    "487": "Плочено вземане от дебитори",
    "488": "Плащане на доверители (при инвестиционни посредници)",
    "489": "Плащане от доверители",
    "490": "Платена гаранция/обезпечение по договор",
    "491": "Получена гаранция/обезпечение по договор",
    "492": "Върната гаранция/обезпечение по договор",
    "493": "Начислени социални осигуровки на самоосигуряващ се",
    "494": "Получени парични средства от кредитор",
    "495": "Продажба/Покупка на вземане (цесия)",
    "496": "Смяна на кредитор (при цесия на задължение от страна на кредитор)",
    "497": "Платено задължение към кредитор",
    "498": "Предоставени парични средства на дебитор",
    "501": "Приход каса в лева",
    "502": "Приход каса във валута",
    "503": "Внесена сума в банкова сметка в лева",
    "504": "Внесена сума в банкова сметка във валута",
    "505": "Разход каса в лева",
    "506": "Разход каса във валута",
    "507": "Блокиране на парични средства",
    "508": "Възстановени блокирани парични средства",
    "511": "Покупка на Краткотрайни финансови активи",
    "512": "Продажба на Краткотрайни финансови активи",
    "513": "Прехвърляне на суми по собствени сметки",
    "530": "Изтеглена сума от банкова сметка в лева",
    "540": "Изтеглена сума от банкова сметка във валута",
    "542": "Покупка на валута",
    "543": "Продажба на валута",
    "601": "Разход за материали",
    "602": "Разход за външни услуги",
    "603": "Разход за амортизации",
    "606": "Разходи за данъци, такси и други подобни",
    "607": "Разход за провизия",
    "608": "Разход от последваща оценка на пасиви и активи",
    "609": "Друг разход",
    "611": "Отчитане на себестойност на продукция",
    "613": "Разход за придобиване на Дълготраен актив",
    "616": "Разход за ликвидация на Дълготраен актив",
    "621": "Финансов разход",
    "623": "Разход по операция с инвестиции",
    "624": "Валутни разлики",
    "651": "Начислен разход за бъдещ период",
    "652": "Признаване на разход за бъдещ период като текущ",
    "691": "Извънреден разход",
    "692": "Отписване на вземане",
    "701": "Приход от продажба на продукция",
    "702": "Приход от продажба на стоки",
    "703": "Приход от продажба на услуги",
    "704": "Приход от наем",
    "705": "Приход от продажба на Дълготрайни активи",
    "706": "Приход от продажба на материали",
    "707": "Приход от финансиране",
    "708": "Приходи от Ликвидация и Несъстоятелност",
    "709": "Друг приход",
    "721": "Финансов приход",
    "723": "Приход от операции с инвестиции",
    "751": "Начислен приход за бъдещ период",
    "752": "Признаване на приход за бъдещ период като текущ",
    "791": "Извънреден приход",
    "792": "Отписване на задължение",
    "800": "Прикючвателни операции по ДДС",
    "801": "Приключвателни операции",
    "802": "Прехвърляне на салдо по счетоводни сметки",
    "803": "Дарение",
    "820": "Сторно",
    "821": "Корекция на сделка",
    "840": "Прихващане на насрещни задължения",
    "902": "Изплатено в брой",
    "903": "Плащане в брой",
    "910": 'Друга счетоводна операция (в "коментар" към операцията се описва за какво се отнася)',
    "915": "За уточняване",
}

TEXT_MAX = 30                    # the diary text (к.8) in the file
PROTOCOL_CODE = "459"            # „Самоначислен ДДС“ — the protocols' default
STATEMENT_TITLES = {"1": "основна", "2": "плащане"}


def code_text(code):
    """A code as the file has it: "703" from 703, 703.0 or " 703 "."""
    if code is None or isinstance(code, bool):
        return ""
    if isinstance(code, float) and code.is_integer():
        code = int(code)
    s = str(code).strip()
    if s.endswith(".0") and s[:-2].isdigit():
        s = s[:-2]
    return s


def name_of(code):
    """The program's name of a code, or None when the program has no such code."""
    return CODES.get(code_text(code))


def _fold(text):
    return " ".join(str(text or "").split()).casefold()


_BY_NAME = {}
for _code, _name in CODES.items():
    for _key in (_fold(_name), _fold(_name[:TEXT_MAX])):
        _BY_NAME.setdefault(_key, _code)


def code_named(text):
    """The code whose program name the text is (also cut to 30 characters, as in the
    file), or None — a diary text that only repeats the operation's name."""
    return _BY_NAME.get(_fold(text)) if _fold(text) else None


def propose(account, kind=None):
    """(code or None, why) — the usual code for a main account."""
    if kind == "protocols":
        return PROTOCOL_CODE, "протоколи — самоначислен ДДС"
    digits = "".join(ch for ch in str(account or "") if ch.isdigit())
    if len(digits) < 3:
        return None, "сметката е под три цифри — питайте"
    if digits[:3] in CODES:
        return digits[:3], "първите три цифри на сметката"
    return None, f"програмата няма код {digits[:3]} — питайте"


# ----------------------------------------------------------------------------- a file's operations
def _label(d):
    h = d["header"] or {}
    return f"№ {h.get('number') or '?'} (док. {d['seq']})"


def _diary_text(d):
    """The text of the document's diary rows; None when it has none (outside the
    diary, a foreign supplier's header-only document, a payment)."""
    texts = []
    for key in ("prod", "pok"):
        row = d.get(key)
        if row is not None and (row.get("vid") or "") not in texts:
            texts.append(row.get("vid") or "")
    return " / ".join(texts) if texts else None


def _accounts(st, kind, statement):
    """The statement's own accounts: revenue or expense in the main statement, cash
    or bank in a payment — not the partner's, not the VAT."""
    side = ({"sales": "D", "purchases": "K"} if statement == "2" else {"sales": "K", "purchases": "D"}).get(kind)
    out = []
    for b in st["blocks"]:
        a = b["account"]
        if not a or a.startswith("453") or (side and b["side"] != side):
            continue
        if a not in out:
            out.append(a)
    return out


def _notes(r, kind):
    notes = []
    if r["code"] not in CODES:
        notes.append("кодът не е от „Счетоводни операции“ на програмата")
    if r["statement"] != "1":
        return notes
    for part in (r["text"] or "").split(" / "):
        named = code_named(part)
        if named:
            notes.append("текстът е наименованието на операцията" + (f" {named}" if named != r["code"] else "")
                         + " — в НАП отива той")
            break
    if kind != "protocols" and r["code"] in CODES and r["accounts"] \
            and not any(a[:3] == r["code"] for a in r["accounts"]):
        usual = []
        for a in r["accounts"]:
            code, _why = propose(a)
            if code and code not in usual:
                usual.append(code)
        if usual:
            notes.append(f"по сметката обичайно {', '.join(usual)}")
    return notes


def table(read, kind=None):
    """[{statement, code, name, text, accounts, docs, documents, notes}] for an import
    file read by scheti_engine.read_import_file — one row per statement (main /
    payment), code and diary text; text None = no diary row."""
    kind = kind or read.get("kind")
    rows = {}
    for d in read["documents"]:
        text = _diary_text(d)
        counted = set()
        for st in d["statements"]:
            statement = "2" if st["no"] == "2" and kind not in E.NO_DIARY_KINDS else "1"
            code = code_text(st["operation"])
            key = (statement, code, text if statement == "1" else None)
            r = rows.get(key)
            if r is None:
                r = rows[key] = {"statement": statement, "code": code, "name": CODES.get(code, ""),
                                 "text": key[2], "accounts": [], "docs": 0, "documents": [], "notes": []}
            for a in _accounts(st, kind, statement):
                if a not in r["accounts"]:
                    r["accounts"].append(a)
            if key not in counted:
                counted.add(key)
                r["docs"] += 1
                r["documents"].append(_label(d))
    for r in rows.values():
        r["notes"] = _notes(r, kind)
    return sorted(rows.values(), key=lambda r: (r["statement"], r["code"].zfill(6), r["text"] or ""))


def text_cell(r):
    """The diary text as the tables show it."""
    if r["statement"] != "1":
        return "—"
    return "— (без дневник)" if r["text"] is None else f"„{r['text']}“"


def markdown(rows):
    """The operations table as Markdown — for the report and the hand-over."""
    out = ["| статия | код | в програмата | текст в дневника (к.8 → НАП) | сметки | док. | бележка |",
           "|---|---|---|---|---|---:|---|"]
    for r in rows:
        out.append(f"| {STATEMENT_TITLES[r['statement']]} | {r['code'] or '—'} | {r['name'] or '—'} | "
                   f"{text_cell(r)} | {', '.join(r['accounts']) or '—'} | {r['docs']} | {'; '.join(r['notes'])} |")
    return out


def generic_text(rows):
    """True when a diary text only repeats an operation's name."""
    return any(n.startswith("текстът е наименованието") for r in rows for n in r["notes"])


# ----------------------------------------------------------------------------- command line
def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--version", action="version", version=f"scheti {E.plugin_version()}")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("list", help="кодовете на програмата")
    p.add_argument("text", nargs="?", help="само кодовете, в чието наименование е този текст")
    p = sub.add_parser("propose", help="обичайният код за всяка сметка")
    p.add_argument("accounts", nargs="+")
    p.add_argument("--kind", choices=["sales", "purchases", "protocols"])
    p = sub.add_parser("file", help="операциите във файл за импорт")
    p.add_argument("file", help="файлът за импорт (.txt)")
    p.add_argument("--kind", choices=["sales", "purchases", "protocols", "bank", "entries"], help="видът, ако не се познава от файла")
    p.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    if args.cmd == "list":
        want = _fold(args.text) if args.text else ""
        shown = [(c, n) for c, n in CODES.items() if want in _fold(n) or want == c]
        for c, n in shown:
            print(f"{c}  {n}")
        if not shown:
            print(f"Няма код с „{args.text}“ в наименованието.")
        return 0
    if args.cmd == "propose":
        for a in args.accounts:
            code, why = propose(a, args.kind)
            print(f"{a} → {code} „{CODES[code]}“ ({why})" if code else f"{a} → ? ({why})")
        return 0
    with open(args.file, "rb") as f:
        rows = table(E.read_import_file(f.read()), args.kind)
    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=1))
    else:
        print("\n".join(markdown(rows)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
