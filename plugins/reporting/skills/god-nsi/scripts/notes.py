#!/usr/bin/env python3
"""notes — приложение към ГФО: the Word document, from the ГФО the accountant checked.

What stands in it is a table, reporting/data/notes.csv: the points in their order, each with when it is there. A point, a
table and a question have a name of words („политика-разходи-1“, „услуги“, „отпуски“); the numbers come with the document, by
what is in it, and what is said to somebody names a point by them. A text has
  {…}      a figure or a name of the books and of the client's file: not to be changed in the document;
  […]      the answer to a question (notes-questions.csv);
  <…>      a word that depends on the firm: „<дружеството>“, „<евро>“.
The tables under it are breakdown.py's: every line of the баланс and of the ОПР opened into finer rows.

Nothing in it is taken for granted. An answer is
  given     by the accountant, for this year or once for the client: plain text;
  proposed  from the books, from last year's answer or as firms like this one usually have it: yellow, with a comment
            where it comes from. Left as it is and given back, it is confirmed;
  open      nobody can tell but the accountant: yellow, „[…]“.
A point the standard asks for only when there is something to say („няма“ is proposed) waits in the table „За уточняване“ at
the end, and is not in the document until somebody says there is. When nothing is yellow, the document is ready.

The answers come from the conversation (report.py --only notes --answers file.json --save) or from the document itself, given
back (report.py --checked "Приложение … .docx" --save), and are kept in the client's annual.json (annual.py):
  {"notes": {"rules": [{"table", "account", "analytic", "row"}],     which row of a table an account goes to
             "once": {code: answer},                                 what is asked once for a client
             "texts": {point: {"text", "year"}},                     the accountant's own wording; "" — the point is left out
             "added": [{"id", "after", "text", "year"}],             the paragraphs the accountant added
             "years": {"2026": {"answers": {code: answer}, "cells": {table: {row: {"1" / "2": thousands}}},
                                "values": {table: {row: "exact thousands"}}, "waiting": [what was put off for the next
                                conversation], "currency", "at", "by", "file"}}}}
"""
from __future__ import annotations

import copy
import datetime as _dt
import difflib
import json
import os
import re
import sys
from collections import defaultdict
from decimal import Decimal, InvalidOperation

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)
import annual  # noqa: E402
import breakdown as B  # noqa: E402
import cashflow as CF  # noqa: E402
import checked as CH  # noqa: E402
import equity as EQ  # noqa: E402
import report as R  # noqa: E402
import rounding  # noqa: E402
import scheti_engine as E  # noqa: E402
import statements as ST  # noqa: E402
import word as W  # noqa: E402

ZERO = Decimal(0)
SURE, PROPOSED, OPEN = B.SURE, B.PROPOSED, B.OPEN
NAME = "Приложението"                               # in what is said about it
LATER = "уточняване"                                # the table of the points that are there only when there is something to say
PEOPLE = "лица"                                     # … and the one on top: who manages, who compiles, the banks
PARTIES, DEALS = "свързани", B.DEALS
NOBODY, WITHOUT = "без-сделки", "През годината няма сделки и разчети с: "        # the parties there was nothing with
PROPERTY = "А-Б-III-5"                              # the line the investment property is on, by the typical rules
IN_GROUP = ("А-Б-III-1", "А-Б-III-2", "А-В-II-2", "А-В-III-1", "П-В-6")          # the lines of the firms of a group …
ASSOCIATED = ("А-Б-III-3", "А-Б-III-4", "А-В-II-3", "П-В-7")                     # … and of the associated and the joint ones
NO = re.compile(r"^\W*(няма|не|no|none|-|–|—)\W*$", re.I)
TOKEN = re.compile(r"\*\*(.+?)\*\*|\{([^{}]+)\}|\[([^\[\]]+)\]", re.S)
WAITS = re.compile(r"^\s*\[[^\]]*\]\s*$|^\s*…?\s*$")         # „[име]“, „…“: a cell nobody filled in
SHORT = (PEOPLE, "бележка")                         # what a бележка under the баланс has (СС 1, т. 24.3) …
APPROVED = "след-баланса-2"                         # … and who approved the ГФО, and when
LASTING = (PEOPLE, "фирма", "база", "политика")     # the chapters whose texts hold from year to year
ORDER = ("микропредприятие", "малко предприятие", "средно предприятие", "голямо предприятие")
FORMS = (("ЕООД", "еднолично дружество с ограничена отговорност"), ("ООД", "дружество с ограничена отговорност"),
         ("ЕАД", "еднолично акционерно дружество"), ("АД", "акционерно дружество"), ("КД", "командитно дружество"),
         ("СД", "събирателно дружество"), ("ЕТ", "едноличен търговец"), ("ПК", "кооперация"), ("КООПЕРАЦИЯ", "кооперация"))
BANKS = {"UNCR": "УниКредит Булбанк", "STSA": "Банка ДСК", "UBBS": "Обединена българска банка", "FINV": "Първа инвестиционна банка",
         "BPBI": "Юробанк България", "CECB": "Централна кооперативна банка", "BUIN": "Алианц Банк България", "REVO": "Revolut"}
# the same by the words of an account's name: the bank as it is called now
BANK_WORDS = tuple((re.compile(words, re.I), name) for words, name in (
    (r"уникреди|unicredit|булбанк|bulbank", "УниКредит Булбанк"), (r"\bдск\b|\bdsk\b|експресбанк", "Банка ДСК"),
    (r"\bобб\b|\bubb\b|обединена българска|райфайзен|raiffeisen|\bкбс\b|\bkbc\b", "Обединена българска банка"),
    (r"\bпиб\b|fibank|първа инвестиционна", "Първа инвестиционна банка"), (r"юробанк|eurobank|пощенска банка|постбанк|postbank|пиреос", "Юробанк България"),
    (r"\bцкб\b|централна кооперативна", "Централна кооперативна банка"), (r"алианц|allianz", "Алианц Банк България"),
    (r"\bбакб\b|българо.американска", "Българо-американска кредитна банка"), (r"инвестбанк|investbank", "Инвестбанк"),
    (r"общинска банка", "Общинска банка"), (r"асет банк|iabank", "Интернешънъл Асет Банк"), (r"прокредит|procredit", "ПроКредит Банк"),
    (r"тексим", "Тексим Банк"), (r"токуда", "Токуда Банк"), (r"\bд банк|\bd bank", "Търговска банка Д"),
    (r"банка за развитие|\bббр\b", "Българска банка за развитие"), (r"ти би ай|\btbi\b", "ТИ БИ АЙ Банк"), (r"revolut|револют", "Revolut"),
    (r"\bwise\b|\bуайз\b", "Wise")))
IBAN = re.compile(r"\b[A-Z]{2}\d{2}\s?([A-Z]{4})[\sA-Z0-9]*", re.I)
FIGURE = re.compile(r"(?<![\w-])\d")               # a number of its own, „15 хил.“; not the one in „ИЗМ-1“
AMOUNT = re.compile(r"([-−(]?)\s*(\d[\d ]*)([.,]\d+)?\s*\)?\s*(хил\.?|хиляди|млн\.?|милиона?)?\s*(евро|лева|лв\.?|€)?", re.I)
SHARES = re.compile(r"(\d[\d ]*?)\s+(?:[а-я]+ ){0,2}(?:дял\w*|акци\w*)\D*?(\d[\d ]*(?:[.,]\d+)?)\s*(лева|лв|евро|€)", re.I)     # „500 дяла по 10 лева“
PERCENT = re.compile(r"(\d+(?:[.,]\d+)?)\s*(?:%|на сто|процент)", re.I)
LISTED = 60                                         # how many of a list are printed

# the heads of the tables: (the title when a point has several, the columns). {0} and {1} are the start and the end
MOVES = {"активи-стойност": ("Отчетна стойност", ("Придобити", "Отписани")), "активи-амортизация": ("Амортизация", ("Начислена", "Отписана")),
         "финансови-активи": ("Финансови активи", ("Увеличения", "Намаления")), "провизии": ("", ("Начислени", "Използвани и отписани")),
         "финансирания": ("", ("Получени", "Признати за приход"))}
TITLES = {"активи-балансова": "Балансова стойност", "финансови-разходи": "Финансови разходи", "финансови-приходи": "Финансови приходи"}


def load(folder=None):
    """{"points": [row, with „part“ — the chapter it is in — and „heads“ — the headings it is under, the nearest first],
    "questions": {code: row}, "sizes": [row]}."""
    d = folder or ST._data_dir()
    points, chapter, section = ST.read_csv(os.path.join(d, "notes.csv")), "", ""
    for p in points:
        if p["kind"] == "h1":
            chapter, section = p["id"], ""
        elif p["kind"] == "h2":
            section = p["id"]
        p.update(part=chapter or PEOPLE, heads=[x for x in (section, chapter) if x and x != p["id"]])
    return {"points": points,
            "questions": {r["code"]: r for r in ST.read_csv(os.path.join(d, "notes-questions.csv"))},
            "sizes": ST.read_csv(os.path.join(d, "company-size.csv"))}


# ----------------------------------------------------------------------------- small things
def number(v):
    """Thousands as the tables show them."""
    if v is None:
        return "…"
    return "–" if not v else (f"({abs(v):,})" if v < 0 else f"{v:,}").replace(",", W.NBSP)


def read_number(text):
    """What somebody typed in a cell: a whole number, None when nothing, or the text itself."""
    t = W.flat(text).replace(" ", "").replace("−", "-")
    if WAITS.match(text or "") or not t:
        return None
    if t in ("–", "—", "-"):
        return 0
    m = re.fullmatch(r"\((\d+)\)|(-?\d+)", t.replace("хил.", ""))
    return text if not m else -int(m.group(1)) if m.group(1) else int(m.group(2))


def sentence(text):
    """With a capital letter and a full stop."""
    text = str(text).strip()
    text = text[:1].upper() + text[1:]
    return text if not text or text[-1] in ".!?:;" else text + "."


def is_egn(digits):
    """Is a number of ten digits an ЕГН: a date of birth and its check digit."""
    if not re.fullmatch(r"\d{10}", digits):
        return False
    year, month, day = int(digits[:2]), int(digits[2:4]), int(digits[4:6])
    for add, century in ((0, 1900), (20, 1800), (40, 2000)):
        if 1 <= month - add <= 12:
            try:
                _dt.date(century + year, month - add, day)
            except ValueError:
                return False
            weights = (2, 4, 8, 5, 10, 9, 7, 3, 6)
            return sum(int(d) * w for d, w in zip(digits, weights)) % 11 % 10 == int(digits[9])
    return False


def is_eik(digits):
    """Is a number an ЕИК: nine digits, or thirteen for a branch, with their check digits."""
    def digit(part, *weights):
        rests = [sum(int(d) * w for d, w in zip(part, ws)) % 11 for ws in weights]
        return next((r for r in rests if r < 10), 0)
    if not re.fullmatch(r"\d{9}(\d{4})?", digits):
        return False
    return digit(digits[:8], range(1, 9), range(3, 11)) == int(digits[8]) and (
        len(digits) == 9 or digit(digits[8:12], (2, 7, 3, 5), (4, 9, 5, 7)) == int(digits[12]))


def personal(text):
    """What of a person may not stand in a document that is published: „“ when there is nothing."""
    if any(is_egn(d) for d in re.findall(r"(?<!\d)\d{10}(?!\d)", str(text))):
        return "има ЕГН"
    return ""


def optional(q):
    """May the answer to a question be „няма“ although nothing is written then."""
    return q["propose"].endswith("няма")


def fingerprint(value):
    return W.flat(json.dumps(value, ensure_ascii=False) if isinstance(value, list) else value)


# ----------------------------------------------------------------------------- the document's content
class Notes:
    """The приложение of a model.

    answer(code) → {"value": what was answered or proposed (a text, or rows), "text": what stands in the document, „“ when
    the point drops out, "state", "from": where a proposal comes from, "last": last year's answer}. blocks: what is shown, in
    its order: [{"id", "kind", "text", "own", "state"}]; asked: the codes used in it, in their order."""

    def __init__(self, model, data_folder=None):
        self.model, self.year, self.data = model, model["end"].year, load(data_folder)
        self.questions, self.points = self.data["questions"], {p["id"]: p for p in self.data["points"]}
        self.own = (model["client"].get("annual") or {}).get(annual.NOTES) or {}
        years = self.own.get("years") or {}
        now, last = years.get(str(self.year)) or {}, years.get(str(self.year - 1)) or {}
        self.given, self.once = now.get("answers") or {}, self.own.get("once") or {}
        self.last_given, self.texts, self.added = last.get("answers") or {}, self.own.get("texts") or {}, self.own.get("added") or []
        self.euro = model["currency"] == "EUR"
        self.was_leva, self.last_leva = self.euro and self.year == 2026, not self.euro and self.year == 2025
        self.from_leva = last.get("currency") == "BGN" != model["currency"]
        values = {t: {row: Decimal(v) / (R.RATE if self.from_leva else 1) for row, v in rows.items()}
                  for t, rows in (last.get("values") or {}).items()}
        self.b = B.Breakdown(model, self.own.get("rules"), now.get("cells"), values, data_folder)
        self.flags, self.cache, self.waiting = {}, {}, set()    # a condition and a question may have one name
        self.put_off = now.get("waiting") or []
        self.form = self._form()
        self.blocks = self._blocks()
        self.numbers = self._numbers()
        self.asked = self._asked()

    # -- the firm ----------------------------------------------------------------------
    def _form(self):
        """The legal form: the answer, or the one in the firm's name. It gives the words of the document."""
        said = self.given.get("форма") or self.once.get("форма")
        return said or self._form_of_name()

    def _form_of_name(self):
        words = re.findall(r"\w+", str(self.model["firm"]).upper())
        return next((form for sign, form in FORMS if sign in (words[-1:] + words[:1])), "")

    def words(self, text):
        """The text with its <…> words for this firm; „<условие?текст>“ is there only for a firm the condition holds for."""
        coop, sole, stock = self.form == "кооперация", self.form == "едноличен търговец", "акционерно" in self.form
        firm = "кооперацията" if coop else "предприятието" if sole or not self.form else "дружеството"
        one = "еднолично" in self.form
        out = {"дружеството": firm, "Дружеството": firm[:1].upper() + firm[1:], "вписано": "вписана" if coop else "вписан" if sole else "вписано",
               "длъжност": "Председател" if coop else "Собственик" if sole else "Изпълнителен директор" if stock else "Управител",
               "собственици": "собственикът", "евро": "евро" if self.euro else "лева", "други ": "други " if self.last_leva else "",
               "Собственици": "Едноличен собственик на капитала е" if one else "Членове са" if coop else "Собственици на капитала са"}

        def one(m):
            when, only, piece = m.group(1).partition("?")
            try:
                return (piece if self.holds(when) else "") if only else out.get(when, m.group(0))
            except E.InputError:                                # somebody's own words, not a condition of notes.csv
                return m.group(0)
        return re.sub(r"<([^<>]+)>", one, str(text))

    @property
    def unit(self):
        return "хил. евро" if self.euro else "хил. лева"

    def money(self, v):
        return f"{number(v) if v else '0'} {self.unit}"

    def too_large(self, v):
        """Is an amount in thousands over ten times all the firm has and moves in a year: then it is in whole euro or leva."""
        b, opr = self.model["balance"], self.model["opr"]
        known = [b[t]["totals"]["А"] for t in ("thousands", "prior_thousands")] + [
            t["values"].get(x, 0) for t in (opr["thousands"], opr["prior_thousands"]) if t for x in ("П-общо", "Р-общо")]
        return v >= 1000 and v > 10 * max(abs(int(x)) for x in known)

    def value(self, name):
        """A {…} of the texts."""
        b = self.model["balance"]
        if name in ("капитал",):
            x = Decimal(b["current"]["values"].get("П-А-I", 0))
            text = f"{x:,.2f}".replace(",", W.NBSP).replace(".", ",")
            return (text[:-3] if text.endswith(",00") else text) + (" евро" if self.euro else " лева")
        return {"фирма": self.model["firm"], "еик": self.model["eik"] or "…", "година": str(self.year), "предходна": str(self.year - 1),
                "рбп": self.money(self.b.k("А-Г")), "рбп-преди": self.money(self.b.k("А-Г", B.BEFORE)),
                "невнесен": self.money(self.b.k("А-А")), "имоти": self.money(self._property())}.get(name)

    # -- when a point is there -----------------------------------------------------------
    def holds(self, when):
        return all(any(self.flag(x.lstrip("!")) != x.startswith("!") for x in one.split("|")) for one in when.split())

    def flag(self, name):
        line, _, at = name.partition(":")                       # „А-Г“: in either year; „А-Г:сега“, „А-Г:преди“: in that one
        if at in ("", "сега", "преди") and (line in self.b.sheet or line in self.b.statement):
            return at != "преди" and bool(self.b.k(line)) or at != "сега" and self.b.two and bool(self.b.k(line, B.BEFORE))
        if name not in self.flags:
            self.flags[name] = bool(self._flag(name))
        return self.flags[name]

    def _any(self, table, *rows):
        """Has a table an amount in any of the rows, in either year."""
        return any(v for r in (self.b.tables.get(table) or {"rows": []})["rows"] for v in r["values"]
                   if r["id"].partition(":")[0] in rows)

    def _flag(self, name):
        size = self.answer("категория")["value"]
        if name in ("средно", "голямо"):
            return size in ORDER[2 if name == "средно" else 3:]
        if name == "бележка":
            return size == ORDER[0] and self.answer("обхват")["value"] == "бележка"
        if name == "ЕТ":
            return self.form == "едноличен търговец"
        if name in ("евро", "лева"):
            return self.euro == (name == "евро")
        if name == "първо-евро":
            return self.was_leva
        if name == "последна-левова":
            return self.last_leva
        if name == "инвестиционни-имоти":
            return bool(self._property())
        if name == "сравнителни":
            return self.b.two
        if name == "валута":
            return bool(self._currencies()) or self._any("финансови-разходи", "курсови") or self._any("финансови-приходи", "курсови")
        if name == "ОПП":
            return bool(CH.record_of(self.model["client"], self.model["end"], "cashflow"))
        if name == "отпуски":
            return self._any("провизии", "отпуски") or self._any("разходи", "отпуски")
        if name == "финансирания":
            return self._any("финансирания", "финансирания") or self._any("приходи", "финансирания")
        if name == "амортизация":
            return "активи-амортизация" in self.b.tables
        if name == "лизинг":
            return self._any("задължения", "лизинг")
        if name == "дадени-заеми":
            return self._any("вземания", "заеми") or self._any("активи-балансова", "заеми-група", "заеми-асоциирани", "заеми")
        if name == "получени-заеми":
            return self._any("задължения", "облигации", "заеми", "лизинг", "овърдрафт", "получени")
        if name == "овърдрафт":
            return self._any("задължения", "овърдрафт")
        if name == "производство":                              # its own: in stock, unfinished or sold
            return any(self.flag(x) for x in ("А-В-I-2", "А-В-I-3-а", "П-1-а"))
        if name == "провизии":
            return "провизии" in self.b.tables
        if name == "други-нма":
            return self._any("активи-балансова", "нма") or self._any("активи-стойност", "нма")
        if name == "група":
            return self._in_group() or self.answer("група")["text"] != self.words(self.questions["група"]["none"])
        if name == "свързани":
            return self.answer(PARTIES)["value"] != "няма"
        raise E.InputError(f"notes.csv: непознато условие „{name}“")

    def _in_group(self):
        return any(self.flag(x) for x in IN_GROUP)

    def _property(self):
        """The investment property among the long-term investments, in thousands."""
        all_of = self.b.atoms.get(PROPERTY, [])
        mine = [a for a in all_of if a["account"].startswith(("224", "243")) or re.search(r"инвестиционн\w* имот", a["name"], re.I)]
        return self.b.k(PROPERTY) if mine and len(mine) == len(all_of) else rounding.thousands(sum((a["exact"][0] for a in mine), ZERO))

    def _currencies(self):
        """The currencies of the cash the firm holds, beside its own."""
        return sorted({c for line in ("А-В-IV-а", "А-В-IV-б", "А-В-IV") for a in self.b.atoms.get(line, []) for c in self.b.foreign(a)})

    # -- the answers -------------------------------------------------------------------
    def answer(self, code):
        if code not in self.cache:
            if code in self.waiting:                            # a proposal that asks for itself
                return {"value": "", "text": "", "state": OPEN, "from": "", "last": ""}
            self.waiting.add(code)
            self.cache[code] = self._answer(code)
            self.waiting.discard(code)
        return self.cache[code]

    def _answer(self, code):
        q = self.questions[code]
        yearly = q["often"] != "веднъж"
        value = self.given.get(code)
        value = self.once.get(code) if value is None and not yearly else value
        last = self.last_given.get(code) if yearly else None
        out = {"value": "", "text": "", "state": OPEN, "from": "", "last": "" if last is None else last}
        if value is not None and code == NOBODY:
            return self._still_nobody(value, out)
        if value is not None:
            leva = not yearly and code not in self.given and self._in_leva(code, value)
            return {**out, "value": value, "text": self.shown(q, value), "state": PROPOSED if leva else SURE,
                    "from": "отговорено е в лева, а книгите вече са в евро" if leva else ""}
        source, own = "", q["propose"].startswith("=")          # „=“: from the books and the other answers
        if own:
            value, source, *state = self._proposals().get(code, lambda: ("", ""))()
            if state:                                           # sure by itself: last year's own figure
                return {**out, "value": value, "text": self.shown(q, value), "state": SURE}
        elif q["propose"]:
            value, source = self.words(q["propose"]), "" if q["propose"] == "няма" else "обичайното"
        usual = optional(q) and bool(NO.match(str(value)))      # „няма“ because it usually is so, not because the books say it
        was = usual and last is not None and not NO.match(str(last))
        value = "" if was else value                            # the year before there was something: is there still
        if last is not None and not (isinstance(last, str) and FIGURE.search(last)) and q["kind"] in ("текст", "изречение", "таблица", "избор"):
            if code not in ("категория", NOBODY) and not (value and value != last and own and not usual):
                source = f"от приложението за {self.year - 1} г." + (f"; {source}" if source and not value and last != value else "")
                value = last
        if not value:
            return {**out, "from": source or (f"за {self.year - 1} г. е имало" if was else "")}
        if isinstance(value, list) and any(WAITS.match(x) for row in value for x in row[1:]):
            return {**out, "value": value, "text": value, "from": source}               # known in part
        return {**out, "value": value, "text": self.shown(q, value), "state": PROPOSED, "from": source}

    def _in_leva(self, code, value):
        """Is a lasting answer from the years in leva, with an amount in them: the capital, the threshold. Given or confirmed since
        the books are in euro, it holds."""
        text = W.cells_text(value) if isinstance(value, list) else str(value)
        return self.euro and bool(re.search(r"(?<!\w)(лева|лв)(?!\w)", text, re.I)) and not any(
            int(y) >= 2026 and code in (d.get("answers") or {}) for y, d in (self.own.get("years") or {}).items())

    def shown(self, q, value):
        """What stands in the document for an answer; „“ — the point drops out."""
        if isinstance(value, list):
            return value
        value = str(value)
        if NO.match(value):
            return self.words(q["none"])
        if q["kind"] == "изречение":
            return sentence(value)
        return value.strip().rstrip(".") if q["kind"] == "текст" and not re.search(r"(г|лв|хил|др|пр|ул|бул|т|св)\.$", value.strip()) else value.strip()

    # -- what is proposed ----------------------------------------------------------------
    def _proposals(self):
        """{code: () → (the value, where it comes from[, True: it needs nobody's yes])}. An empty value is an open question; its
        source says why."""
        return {
            "управител": lambda: (self.model["manager"], "файла на клиента"),
            "съставител": lambda: (self.model["compiler"], "файла на клиента"),
            "банки": self._banks, "форма": lambda: (self._form_of_name(), "името на фирмата"),
            "група": lambda: ("", "има разчети или дялове в предприятия от група") if self._in_group() else (
                "няма", "няма салда с предприятия от група"),
            "персонал-преди": lambda: (str(self.last_given.get("персонал") or ""), "миналогодишното приложение", True)
            if self.last_given.get("персонал") else ("", ""),
            "категория": self._category, "действащо": self._going_on,
            "други-нма": lambda: self._names("активи-балансова", "нма"), "норми": self._rates, "пенсиониране": self._pensions,
            "обезценка": lambda: ("", f"в ОПР има обезценка на дълготрайни активи: {self.money(self.b.k('Р-4-а-бб'))}")
            if self.b.k("Р-4-а-бб") else ("няма", "в ОПР няма обезценка на дълготрайни активи"),
            "тежести": self._no_loans, "обезпечени": self._no_loans, "временни-разлики": self._differences,
            "отсрочени-движение": self._deferred,
            "над5": lambda: ("", f"над 1 година са {self.money(self.b.due('П-В'))}") if self.b.due("П-В") else (
                "няма", "няма задължения над 1 година"),
            "отписани": lambda: ("", f"в ОПР има обезценка на вземания: {self.money(self.b.k('Р-4-б'))}") if self.b.k("Р-4-б") else (
                "няма", "в ОПР няма обезценка на вземания; отписани без обезценка биха били в „Други разходи“"),
            "блокирани": self._blocked, "рбп": self._prepaid, "капитал-движение": self._equity, "решение": self._decision,
            "данъчен-резултат": self._taxable, "данъчен-резултат-преди": self._taxable_before, "авансови": self._advances,
            "довнасяне": self._tax_due, PARTIES: self._parties, NOBODY: self._nobody, "свързани-условия": self._beside_the_accounts,
            "гаранции": self._guarantees, "ръководство-заеми": self._management, "имоти-модел": self._property_model, "промени": self._changes,
            "непризнати-данъци": self._unrecognised,
            "одобрен-от": lambda: ({"Управител": "управителя", "Собственик": "собственика", "Председател": "управителния съвет"}.get(
                self.words("<длъжност>"), "съвета на директорите"), "правната форма") if self.form else ("", ""),
        }

    def _category(self):
        """By the law's three criteria: a category is the first one whose limits two of them do not pass."""
        o = self.model["opr"]["values"] or {}
        now = {"assets": Decimal(self.model["balance"]["current"]["values"].get("А", 0)), "revenue": Decimal(o.get("П-1", 0))}
        staff = re.search(r"\d+(?:[.,]\d+)?", str(self.given.get("персонал", "")))
        now["staff"] = Decimal(staff.group().replace(",", ".")) if staff else None
        rows = [r for r in self.data["sizes"] if r["currency"] == self.model["currency"] and int(r["from"]) <= self.year]
        rows = [r for r in rows if r["from"] == max(x["from"] for x in rows)]
        words = {"assets": "активите", "revenue": "приходите от продажби", "staff": "персонала"}
        found = ""
        for r in rows:
            under = [k for k, v in now.items() if v is not None and v <= Decimal(r[k])]
            if len(under) >= 2:
                found = r["category"]
                break
            if len(under) == 1 and now["staff"] is None:
                return "", f"зависи от персонала: по {words[under[0]]} е {r['category']}, по другия показател — не"
        found = found or ORDER[3]
        was = self.last_given.get("категория")
        note = f"; за {self.year - 1} г. е {was}, а категорията се сменя след две поредни години" if was and was != found else ""
        return found, "активите, приходите от продажби и персонала" + note

    def _going_on(self):
        """The going concern, unless the figures themselves ask."""
        own, k = self.b.k("П-А"), self.b.k
        loss = (self.model["opr"]["values"] or {}).get("result", 0) < 0
        soon, to_pay = k("А-В") - self.b.due("А-В-II"), k("П-В") - self.b.due("П-В")
        why = [f"собственият капитал е отрицателен ({self.money(own)})"] * (own < 0) + [
            f"има загуба, а краткосрочните задължения ({self.money(to_pay)}) са повече от краткотрайните активи ({self.money(soon)})"
        ] * (loss and to_pay > soon)
        if why:
            return "", "пита се, защото " + " и ".join(why)
        return self.words("Отчетът е съставен за действащо предприятие: приема се, че <дружеството> ще продължи да работи в обозримо бъдеще. "
                          "Ръководството няма намерение и не е принудено да прекрати дейността или съществено да я намали."), "собствения капитал и резултата"

    def _banks(self):
        """The banks by the names of the bank accounts and of their analytics: a bank it knows, an IBAN by its bank, or the name
        as it is, without the words that are not a bank's."""
        out = []
        for code, acc in sorted(self.model["accounts"].items()):
            if not code.startswith(("503", "504")):
                continue
            for x in acc["analytics"] or [acc]:
                if not (x["closing"] or x["debit"] or x["credit"]):
                    continue
                m = IBAN.search(x["name"])
                name = m and BANKS.get(m.group(1).upper()) or next((bank for words, bank in BANK_WORDS if words.search(x["name"])), "")
                left = B.titled(re.sub(r"\b(USD|EUR|BGN|GBP|в|във|лева|евро|валута|разпл\w*|сметк\w*|с/ка|блокиран\w*|депозит\w*)\b", "",
                                       IBAN.sub("", x["name"]), flags=re.I), 60).strip(" -–,.()")
                out.append(name or left)
        return ", ".join(dict.fromkeys(x for x in out if len(x) > 2)), "имената на сметките 503 и 504 и партидите им"

    def _names(self, table, row):
        """What is behind a row, by its names, as a list in a sentence."""
        names = [B.titled(analytic or name, 90) for account, analytic, name in self.b.names_of(table, row) if not account.startswith("24")]
        return ", ".join(n[:1].lower() + n[1:] if not n[1:2].isupper() else n for n in dict.fromkeys(names)
                         if n and not B.GENERIC.match(n)), "имената на сметките"

    def _rates(self):
        """The kinds of assets that are depreciated; their rates are asked."""
        rows = [r for r in (self.b.tables.get("активи-амортизация") or {"rows": []})["rows"] if not r["kind"]]
        return [[r["text"], "[норма в %]"] for r in rows] or "", "видовете активи в таблицата на дълготрайните; нормите — от САП"

    def _pensions(self):
        if self.b.k("П-Б-1"):
            return f"Начислено е задължение от {self.money(self.b.k('П-Б-1'))}.", "баланса"
        return "няма", "в баланса няма такова задължение"

    def _no_loans(self):
        return ("", "има получени заеми: по договорите за тях") if self.flag("получени-заеми") else ("няма", "няма получени заеми")

    def _under(self, *lines):
        """The names of what is on these lines of the баланс: the analytics of their accounts, or the accounts themselves."""
        out = []
        for account, name in dict.fromkeys((a["account"], a["name"]) for line in lines for a in self.b.atoms.get(line, []) if a["exact"][0]):
            analytics = (self.model["accounts"].get(account) or {}).get("analytics") or []
            out += [x["name"] for x in analytics if x["closing"]] or [name]
        names = [B.titled(n, 90) for n in out]
        return [n if n[1:2].isupper() else n[:1].lower() + n[1:] for n in dict.fromkeys(names) if n]

    def _differences(self):
        names = [re.sub(r"^данъ\w+ (при|върху|за|от) ", "", n, flags=re.I) for n in self._under("А-Б-IV", "П-Б-2-а")
                 if not re.search(r"временн|отсрочен", n, re.I)]
        if names:
            return ", ".join(names), "партидите на отсрочените данъци"
        return ("провизии за неизползвани отпуски", "провизията за отпуски") if self.flag("отпуски") else ("", "")

    def _deferred(self):
        """How the deferred taxes moved in the year."""
        moved = [(name, self.b.k(line) - self.b.k(line, B.BEFORE)) for line, name in (
            ("А-Б-IV", "активите по отсрочени данъци"), ("П-Б-2-а", "пасивите по отсрочени данъци"))]
        said = [f"{name} са се {'увеличили' if v > 0 else 'намалили'} с {self.money(abs(v))}" for name, v in moved if v]
        return "През годината " + (" и ".join(said) or "отсрочените данъци не са се изменили") + ".", "двете колони на таблицата"

    def _blocked(self):
        here = self.b.value("пари", "ограничени")
        named = [a for line in ("А-В-IV-а", "А-В-IV-б", "А-В-IV") for a in self.b.atoms.get(line, [])
                 if re.search(r"блокир|запор|залож|акредитив|гаранц", f"{a['name']} {a['analytic']}", re.I) and a["exact"][0]]
        if here or named:
            return "", "по името на сметка или партида изглежда има такива: " + self.money(here or rounding.thousands(sum(a["exact"][0] for a in named)))
        return "няма", "няма сметка 508 и партида с такова име"

    def _said(self, words, *but):
        """What another answer says of something: „в [блокирани] пише: „…““; „“ when none does, or only says there is none."""
        for code, value in {**self.once, **self.given}.items():
            text = W.cells_text(value) if isinstance(value, list) else str(value)
            for part in re.split(r"(?<=\.)\s+(?=[А-ЯA-Z„])|\n", text) if code not in but else ():     # not at „49 хил. лева“
                if re.search(words, part, re.I) and not re.search(r"(?<!\w)(няма|не са|не е|без)(?!\w)", part, re.I):
                    return f"в [{code}] пише: „{part.strip()}“"
        return ""

    def _guarantees(self):
        told = self._said(r"гаранц|поръчител|съдебн", "гаранции")
        return ("", told) if told else ("няма", "")

    def _management(self):
        """Nothing is lent to the management, unless an account in the name of one of them says otherwise."""
        names = [x.strip() for x in re.split(r"[,;]| и ", str(self.answer("управител")["value"])) if len(x.split()) > 1]
        owed = [f"{account} {x['name']} ({self.money(rounding.thousands(max(x['opening'], x['closing'])))})"
                for of in self.b.parties(names)[0].values() for account, x in of
                if account.startswith(("26", "422", "424", "428", "429", "493", "498", "499", "52")) and max(x["opening"], x["closing"]) > 0]
        return ("", "по книгите има вземане на името му: " + ", ".join(owed)) if owed else ("няма", "")

    def _property_model(self):
        """The model of the investment property: a depreciation of its own (243) tells it."""
        if any(a["account"].startswith("243") for a in self.b.atoms.get(PROPERTY, [])):
            return self.words(self.questions["имоти-модел"]["options"].split("|")[0]), "има амортизация по сметка 243"
        return "", ""

    def _prepaid(self):
        return ", ".join(n for n in self._under("А-Г") if not re.search(r"бъдещи период", n, re.I)), "имената на сметките и партидите им"

    # -- the capital, the tax ----------------------------------------------------------
    def _owners(self):
        if "ОСК" not in self.cache:
            self.cache["ОСК"] = EQ.compute(self.model)
        return self.cache["ОСК"]

    def _equity(self):
        """What moved in the capital, from the ОСК."""
        calc = self._owners()
        col = {c["source"]: c["code"] for c in calc["columns"]}
        k = {key: v for key, v in calc["k"].items() if calc["eur"].get(key)}      # what moved, not what is only rounded
        before = self.b.k("П-А-VI", B.BEFORE) if self.b.two else 0
        prior, out = self.year - 1, []
        dividends = -sum(v for (row, _), v in k.items() if row == "7-а")
        reserves = sum(k.get(("7", col[c]), 0) + k.get(("10", col[c]), 0) for c in ("П-А-IV-1", "П-А-IV-2", "П-А-IV-3", "П-А-IV-4"))
        if before > 0:
            out.append(f"Печалбата за {prior} г. ({self.money(before)}) е отнесена в неразпределената печалба")
        elif before < 0:
            out.append(f"Загубата за {prior} г. ({self.money(-before)}) е отнесена в непокритата загуба")
        if reserves > 0:
            out.append(f"За резерви са отделени {self.money(reserves)}")
        if dividends > 0:
            out.append(f"Разпределени са дивиденти от {self.money(dividends)}")
        paid = k.get(("5-а", col["П-А-I"]), 0)
        if paid:
            out.append(f"Записаният капитал е увеличен с {self.money(paid)}")
        back = -k.get(("5-б", col["П-А-I"]), 0)
        if back:
            out.append(f"Записаният капитал е намален с {self.money(back)}")
        if before > 0 and not dividends:
            out[0] += ", дивиденти не са разпределяни"
        return (". ".join(out) + "." if out else "През годината в собствения капитал се е променил само резултатът."), "движенията на сметките за капитала"

    def _decision(self):
        result = (self.model["opr"]["values"] or {}).get("result", 0)
        return self.words(f"До датата на съставяне на отчета няма решение за {'разпределяне на печалбата' if result >= 0 else 'покриване на загубата'} "
                          f"за {self.year} г."), "обичайното, докато собствениците решат"

    def _changes(self):
        moved = [v for (row, _), v in self._owners()["k"].items() if row in ("2", "3") and v]
        return ("", "в ОСК има движения за промяна в политиката или за грешки") if moved else ("няма", "в ОСК няма такива движения")

    def _taxable(self):
        current = self.b.exact("резултат").get("текущ", ZERO)
        if not current:
            return "", "в ОПР няма текущ данък"
        return f"печалба от {self.money(rounding.half_up(-current * 10))}", "текущия данък в ОПР × 10; сверява се с част V на ГДД"

    def _taxable_before(self):
        last = self.last_given.get("данъчен-резултат")
        if not last:
            return "", "ГДД за предходната година"
        return self._converted(str(last)), "миналогодишното приложение", True

    def _converted(self, text):
        """Last year's amount in this year's currency: „печалба от 120 хил. лева“ → „… 61 хил. евро“."""
        if not self.from_leva:
            return text
        return re.sub(r"(\d[\d\s\u00a0]*) хил\. лева", lambda m: self.money(rounding.half_up(
            Decimal(re.sub(r"\D", "", m.group(1))) / R.RATE)), text)

    def _advances(self):
        """What was paid for the corporate tax in the year, without what was owed from the year before; when the advances have an
        account of their own, what was booked on it."""
        tax = self._tax_accounts()
        own = [a for a in tax.values() if re.search(r"аванс", a["name"], re.I)]
        if any(a["debit"] for a in own):
            return f"Внесени са авансови вноски за {self.money(rounding.thousands(sum(a['debit'] for a in own)))}.", f"сметка „{own[0]['name']}“"
        paid = ZERO
        for _, e in self.model["entries"]:
            for dr, _, kr, _, amount in CF.entry_pairs(e)[0]:
                if dr in tax and kr.startswith("50"):
                    paid += amount
        owed = max(-sum((a["opening"] for a in tax.values()), ZERO), ZERO)
        k = rounding.thousands(max(paid - owed, ZERO))
        return f"Внесени са авансови вноски за {self.money(k)}." if k else "няма", "платеното по 452 през годината без задължението от предходната"

    def _tax_accounts(self):
        """The accounts of the corporate tax, without the deferred one."""
        return {c: a for c, a in self.model["accounts"].items() if c.startswith("452") and not re.search(r"временн|отсрочен", a["name"], re.I)}

    def _tax_due(self):
        due = -sum((a["closing"] for a in self._tax_accounts().values()), ZERO)
        k = rounding.thousands(abs(due))
        if not k and not self.b.exact("резултат").get("текущ"):  # nothing owed, and nothing charged either: is that so
            taxable, result = self.tax_result(), self.b.value("резултат", "счетоводна")
            if taxable is not None and taxable > 0 or taxable is None and result > 0:
                return "", f"в книгите няма начислен данък, а {'данъчният' if taxable else 'счетоводният'} резултат е печалба"
        return ("Няма данък за довнасяне." if not k else f"Данъкът за довнасяне е {self.money(k)}." if due > 0 else
                f"Надвнесеният данък е {self.money(k)}."), "салдото на 452"

    def tax_result(self):
        """The taxable result as it is answered, in thousands; None when it is not, or is said in other words."""
        a = self.answer("данъчен-резултат")
        m = re.fullmatch(r"(печалба|загуба) от (\d[\d ]*) хил\. \w+|0 хил\. \w+", W.flat(a["value"])) if a["state"] == SURE else None
        return None if not m else 0 if not m.group(2) else (-1 if m.group(1) == "загуба" else 1) * int(m.group(2).replace(" ", ""))

    def _unrecognised(self):
        """A loss by the tax law with no deferred asset in the баланс is one nobody recognised a tax for."""
        if (self.tax_result() or 0) < 0 and not self.b.k("А-Б-IV"):
            return "", "данъчният резултат е загуба, а в баланса няма актив по отсрочени данъци за нея"
        return "няма", ""

    # -- the related parties -------------------------------------------------------------
    def _parties(self):
        """Who may be a related party, by the books: the owners, the management, the firms with a share in them."""
        out = {B.partner_key(row[0]): list(row) for row in self.last_given.get(PARTIES) or [] if isinstance(row, list)}

        def add(name, link):
            key = B.partner_key(name)
            if key and key not in out and not NO.match(str(name)) and not WAITS.match(str(name)):
                firm = set(re.findall(r"\w+", str(name).casefold())) & B.LEGAL
                out[key] = [str(name).strip(), self._number_of(key) or ("[ЕИК]" if firm else "–"), link]
        for row in self.answer("собственици")["value"] or []:
            if isinstance(row, list) and row:
                add(row[0], "собственик на капитала")
        add(self.answer("управител")["value"], "управление и представителство")
        for code, acc in sorted(self.model["accounts"].items()):
            for x in acc["analytics"] if self.b.link(code) else ():
                add(x["name"], self.b.link(code))
        return list(out.values()) or "", "собствениците, управлението и партидите на 22, 425, 426, 493"

    def _number_of(self, key):
        """The ЕИК of a partner by the documents in the хронология; a foreign firm's number for VAT; never a person's number."""
        if "номера" not in self.cache:
            self.cache["номера"] = found = {}
            for _, e in self.model["entries"]:
                number = re.sub(r"[^A-Z0-9]", "", str(e.get("partner_id") or "").upper())
                number = number[2:] if number.startswith("BG") else number
                if is_eik(number) or re.fullmatch(r"[A-Z]{2}[A-Z0-9]{2,13}", number):
                    found.setdefault(B.partner_key(e.get("partner")), number)
        return self.cache["номера"].get(key, "")

    def deals(self):
        """([(kind, text, [the four amounts])] of the settlements with the parties, [those without any], [those the books do not
        know by this name]); nothing where the document has no table of the parties."""
        if not any(b["kind"] == "parties" for b in self.blocks):
            return [], [], []
        if "разчети" in self.cache:
            return self.cache["разчети"]
        rows, without, unknown = self.cache["разчети"] = [], [], []
        value = self.answer(PARTIES)["value"]
        names = list(dict.fromkeys(row[0] for row in value if not WAITS.match(row[0]))) if isinstance(value, list) else []
        found, self.cache["може"] = self.b.parties(names)
        self.cache["партиди"], self.cache["малко"] = found, []
        settled = self.b.settlements(found, self._in_the_capital())
        for name in names:
            moved = [s for s in settled[name] if any(s["values"])]
            if moved:
                rows += [("h", name, [])] + [("", s["text"], s["values"]) for s in moved]
            elif any(any(s["exact"]) for s in settled[name]):   # something, but under a thousand: neither a row nor „нямa“
                self.cache["малко"].append(name)
            else:
                without.append(name)
            if not found[name]:
                unknown.append(name)
        return rows, without, unknown

    def _unclaimed(self):
        """Of the accounts nobody said whose they are, those of a related party by what they are, or with nearly the name of one the
        books show nothing with: until it is said, that there was nothing may not be true."""
        _, without, _ = self.deals()
        return [f"{account} {x['name'] or self.b._name(account)}" for account, x in self.cache.get("може") or []
                if self.b.link(account) or x["name"] and any(B.alike(n, x["name"]) for n in without)]

    def _in_the_capital(self):
        """{„дивиденти“ / „капитал“: {an exact amount of the ОСК: its thousands there}}: one amount is one number in the whole document."""
        calc, out = self._owners(), {"дивиденти": {}, "капитал": {}}
        for kind, row in (("дивиденти", "7-а"), ("капитал", "5-а"), ("капитал", "5-б")):
            exact, k = (sum(calc[x].get((row, c["code"]), 0) for c in calc["columns"]) for x in ("eur", "k"))
            if exact:
                out[kind][abs(exact)] = abs(int(k))
        return out

    def _nobody(self):
        """The parties the books show nothing with. That there was nothing, somebody has to say."""
        _, without, unknown = self.deals()
        still, unclaimed = [x for x in without if x not in unknown], self._unclaimed() if without else []
        if unclaimed:
            return "", f"първо се казва на кое от лицата е {'; '.join(unclaimed)} — правило в таблица „{DEALS}“; още нищо не е показано с: {', '.join(without)}"
        return WITHOUT + ", ".join(without) + "." if without else "", "; ".join(
            [f"няма ги в партидите на сметките: {', '.join(unknown)}"] * bool(unknown) + [f"без салдо и оборот: {', '.join(still)}"] * bool(still))

    def _still_nobody(self, said, out):
        """… and what was said holds for those it names: one who is new to the list is asked about."""
        if not said.startswith(WITHOUT):                        # in the accountant's own words
            return {**out, "value": said, "text": sentence(said), "state": SURE}
        now, source = self._nobody()
        if not now:
            return {**out, "from": source}
        new = any(x not in said for x in self.deals()[1])
        return {**out, "value": now, "text": now, "state": PROPOSED if new else SURE, "from": source if new else ""}

    def _beside_the_accounts(self):
        """What there was with the related parties beside their accounts: a contribution in kind is in the entries — from whom, what and
        for how much; the rest is asked."""
        got = defaultdict(lambda: ZERO)                         # {(who, the account of what was brought in): amount}
        for _, e in self.model["entries"]:
            for dr, _, kr, of, amount in CF.entry_pairs(e)[0]:
                if kr.startswith(("10", "426")) and dr.startswith(("20", "21", "22", "30")):
                    got[(str(of or e.get("partner") or "").strip(), dr)] += amount
        if not got:
            return "няма", ""
        whole = sum(got.values(), ZERO)
        k = rounding.largest_remainder([(x, v / 1000) for x, v in got.items()], self._in_the_capital()["капитал"].get(whole, rounding.thousands(whole)))
        accounts = ", ".join(f"{dr} {self.b._name(dr)}" for dr in dict.fromkeys(dr for _, dr in got))
        if any(not who for who, _ in got):
            return "", f"капиталът е увеличен с непарична вноска от {self.money(sum(k.values()))} ({accounts}): от кого е"
        what = {who: ", ".join(f"{_inside(self.b._name(dr))} за {self.money(k[(x, dr)])}" for x, dr in got if x == who) for who, _ in got}
        return ("Капиталът е увеличен с непарична вноска: " + "; ".join(f"от {who} — {said}" for who, said in what.items()),
                f"записванията по дебита на {accounts} срещу капитала")

    def may_be(self):
        """[text] of the accounts that may be a related party's: a name like one of theirs, or no analytics to tell by."""
        self.deals()
        return [f"{account} {x['name'] or self.model['accounts'][account]['name']}" for account, x in self.cache.get("може") or []]

    # -- the points ----------------------------------------------------------------------
    def places(self, text):
        """The question codes in a text."""
        return [m.group(3) for m in TOKEN.finditer(text) if m.group(3) in self.questions]

    def _blocks(self):
        """The points that are shown. A heading is there when something under it is. held: those this document may have."""
        out, only, self.held = [], self.flag("бележка"), set()
        shown = {}                                              # {a heading: does it hold}
        for p in self.data["points"]:
            ident = p["id"]
            if only and p["part"] not in SHORT and ident != APPROVED or p["when"] and not self.holds(p["when"]):
                shown[ident] = False
                continue
            if any(shown.get(x) is False for x in p["heads"]) and not (only and ident == APPROVED):
                shown[ident] = False
                continue
            self.held.add(ident)
            own = self.texts.get(ident)
            if own is not None and not own["text"]:             # left out by the accountant
                shown[ident] = False
                continue
            shown[ident] = True
            out += self._block(p, own["text"] if own else "", self._late(own, ident))
            out += [{"id": a["id"], "kind": "p", "text": a["text"], "own": True, "state": self._late(a, ident)} for a in self.added if a["after"] == ident]
        last = None                                             # a heading with nothing under it
        for i in range(len(out) - 1, -1, -1):
            b = out[i]
            if b["kind"] == "h2" and last in (None, "h1", "h2") or b["kind"] == "h1" and last in (None, "h1"):
                del out[i]
                continue
            last = b["kind"]
        return out

    def _numbers(self):
        """{a heading: its number in the document}: „5.2“."""
        out, first, second = {}, 0, 0
        for b in self.blocks:
            if b["kind"] == "h1" and b["id"] != "бележка":
                first, second = first + 1, 0
                out[b["id"]] = f"{first}"
            elif b["kind"] == "h2":
                second += 1
                out[b["id"]] = f"{first}.{second}"
        return out

    def title(self, ident):
        """A heading, as the accountant has it."""
        return self.words((self.texts.get(ident) or {}).get("text") or self.points[ident]["text"])

    def where(self, ident):
        """Where a point — or a paragraph somebody added — is, by what is printed: „т. 5.2 „Разходи за външни услуги““; without a
        number, when this document has no such heading."""
        after = next((a["after"] for a in self.added if a["id"] == ident), "")
        p = self.points.get(ident) or self.points.get(after) or self.points[ident.rpartition("-")[0]]
        if p["part"] in SHORT:
            return "таблицата с имената най-горе" if p["part"] == PEOPLE else "бележката"
        head = ident if p["kind"] in ("h1", "h2") else p["heads"][0]
        return (f"т. {self.numbers[head]} " if head in self.numbers else "") + f"„{self.title(head)}“"

    def called(self, table):
        """The same of a table; with its own title, where a point has several."""
        if table == DEALS:
            return self.where(next(p["id"] for p in self.data["points"] if p["kind"] == "parties"))
        of = [p for p in self.data["points"] if p["kind"] == "t" and (p["text"] == table or p["text"].startswith(f"{table}-"))]
        if not of:
            return f"таблица „{table}“"
        title = (MOVES.get(table) or ("",))[0] or TITLES.get(table, "")
        return self.where(of[0]["id"]) + (f", таблица „{title}“" if title else "")

    def _late(self, own, ident):
        """The state of a text of the accountant's: one of another year is asked about again when it has a figure in it, or is
        about the year; one of the firm, of the base and of the policy holds."""
        if not own or str(own.get("year")) == str(self.year):
            return SURE
        return PROPOSED if FIGURE.search(TOKEN.sub("", own["text"])) or self.points[ident]["part"] not in LASTING else SURE

    def old_texts(self):
        """Those of them that wait for a yes."""
        return [b for b in self.blocks if b["own"] and b["state"]]

    def _block(self, p, own, state):
        """The blocks of one point; own: the accountant's text of it, state: is it still to be confirmed."""
        ident, kind, text = p["id"], p["kind"], own or p["text"]
        block = {"id": ident, "kind": kind, "text": text, "own": bool(own), "state": state if own else SURE}
        if kind == "t":
            return [block] if text in self.b.tables else []
        if kind == "opp":
            return [{**block, "id": f"{ident}-{key}", "kind": "b", "text": (self.texts.get(f"{ident}-{key}") or {}).get("text", said)}
                    for key, said in self._cash_flow() if (self.texts.get(f"{ident}-{key}") or {"text": said})["text"]]
        if kind in ("q", PARTIES, "parties"):
            return [{**block, "text": text}]
        if kind == "kv":
            return [] if self._dropped(self.places(text)[0]) else [block]
        if kind == "p":
            codes = self.places(text)
            alone = codes and not TOKEN.sub("", text).strip(" .") and not TOKEN.search(re.sub(r"\*\*.+?\*\*|\[[^\]]+\]", "", text))
            if alone and all(self._dropped(c) for c in codes):
                return []
        return [block]

    def _later(self, code):
        """Does the question wait in „За уточняване“: „няма“ is proposed, and then there is nothing to write."""
        q, a = self.questions[code], self.answer(code)
        return optional(q) and not q["none"] and a["state"] == PROPOSED and bool(NO.match(str(a["value"])))

    def _dropped(self, code):
        a = self.answer(code)
        return self._later(code) or a["state"] != OPEN and not a["text"]

    def _cash_flow(self):
        """What the policy says of the ОПП: where the client's own puts what the standard lets it choose."""
        calc = CF.compute(self.model)
        lines = defaultdict(set)
        for m in calc["moves"]:
            lines[m["counter"][:3]].add(m["line"])
        used, out = {m["line"] for m in calc["moves"]}, []
        part = {"А": "основната", "Б": "инвестиционната", "В": "финансовата"}
        if "А-1" in used:
            out.append(("контрагенти", "потоците от клиенти и към доставчици са с включения в тях ДДС"))
        if "Б-1" in used and (calc["asset_vat"] or calc["ask_vat"]):
            out.append(("ддс-активи", "ДДС по покупките и продажбите на дълготрайни активи е " + (
                "в основната дейност" if calc["asset_vat"] == CF.APART else "в инвестиционната дейност, заедно с тях")))
        if "А-6" in used:
            out.append(("данък", "платеният данък върху печалбата е в основната дейност, на свой ред"))
        if "В-3" in used:
            out.append(("заеми", "получените и върнатите заеми са във финансовата дейност"))
        if "В-5" in used:
            out.append(("лизинг", "плащанията по финансов лизинг са във финансовата дейност"))
        interest = {x for c in ("621", "496") for x in lines[c] if x in ("А-4", "В-4")}
        if len(interest) == 1:
            out.append(("лихви", f"платените лихви са във {part[interest.pop()[0]]} дейност".replace("във основната", "в основната")))
        dividends = {x for x in lines["425"] if x in ("А-7", "В-4")}
        if len(dividends) == 1:
            out.append(("дивиденти", f"изплатените дивиденти са във {part[dividends.pop()[0]]} дейност".replace("във основната", "в основната")))
        return [(key, text + (";" if i < len(out) - 1 else ".")) for i, (key, text) in enumerate(out)]

    def _asked(self):
        """The codes of the questions the document has, in its order: those in its places, then those of „За уточняване“."""
        out = []
        for b in self.blocks:
            out += [b["text"]] if b["kind"] in ("q", "parties") else self.places(b["text"]) if b["kind"] not in ("t", "h1", "h2") else []
            out += [NOBODY] if b["kind"] == "parties" and self.deals()[1] else []
        for code in ("категория", "обхват"):
            if code not in out and (code != "обхват" or self.answer("категория")["value"] == ORDER[0]):
                out.insert(0, code)
        self.later = self._waiting_later()
        return list(dict.fromkeys(out + self.later))

    def _waiting_later(self):
        """The optional points of the document whose question nobody answered."""
        out = []
        for p in self.data["points"]:
            if p["kind"] not in ("p", "kv") or self.flag("бележка") and p["part"] not in SHORT:
                continue
            if self.texts.get(p["id"]) is not None or any((self.texts.get(x) or {"text": "x"})["text"] == "" for x in p["heads"]):
                continue
            if all(self.holds(x["when"]) for x in [p, *(self.points[x] for x in p["heads"])] if x["when"]):
                out += [c for c in self.places(p["text"]) if self._later(c)]
        return out

    # -- what is still yellow ------------------------------------------------------------
    @property
    def no_prior(self):
        """Has the ГФО no ОПР of the year before, though it has a баланс of it: nothing to compare with, until it is given."""
        return any(whole is None for whole, _ in self.b.before.values())

    def cells(self, state):
        """[(table, row, column, the row's text)] of the figures in this state; without those that wait for the ГФО itself."""
        shown = {b["text"] for b in self.blocks if b["kind"] == "t"}
        return [(name, r["id"], str(col + 1), r["text"]) for name, t in self.b.tables.items()
                if name in shown and self.b.before.get(name, (0,))[0] is not None
                for r in t["rows"] for col, s in enumerate(r["states"]) if s == state]

    def new_rows(self):
        return [(name, r) for name, t in self.b.tables.items() for r in t["rows"] if r.get("new")]

    def ready(self):
        return not (any(self.answer(c)["state"] for c in self.asked) or self.no_prior or self.cells(OPEN) or self.cells(PROPOSED) or self.new_rows()
                    or any(b["state"] for b in self.blocks))


# ----------------------------------------------------------------------------- the document
def _inside(name):
    """The name of an account within a sentence: „Транспортни средства“ → „транспортни средства“, but „ДМА - Машини“."""
    return name if name[1:2].isupper() else name[:1].lower() + name[1:]


class _Writer:
    def __init__(self, notes):
        self.n, self.draft = notes, not notes.ready()
        model = notes.model
        about = f"notes|{model['eik']}|{notes.year}"
        place = notes.answer("адрес")
        self.doc = W.Document(f"Приложение към ГФО {model['firm']} {notes.year}", " | ".join(x for x in (
            model["firm"], f"ЕИК: {model['eik']}" if model["eik"] else "", place["text"] if place["state"] == SURE else "") if x), about)

    def note(self, code):
        """The comment beside a place somebody has to look at."""
        q, a = self.n.questions[code], self.n.answer(code)
        lines = [f"{'Предложение' if a['state'] == PROPOSED else 'Без отговор'}: {self.n.words(q['question'])}"]
        if a["from"]:
            lines.append(f"{'Взето от' if a['state'] == PROPOSED else 'Знае се'}: {a['from']}")
        if a["last"] and a["last"] != a["value"]:
            lines.append(f"За {self.n.year - 1} г.: {self._short(a['last'])}")
        if q["note"]:
            lines.append(f"Откъде се вижда: {q['note']}")
        return "\n".join(lines)

    @staticmethod
    def _short(value):
        """An answer in one line; a list whole, since it is what somebody has to confirm."""
        if isinstance(value, list):
            return "; ".join(" — ".join(row) for row in value)
        return str(value) if len(str(value)) <= 400 else str(value)[:400] + "…"

    def field(self, code, noted=True, **look):
        """The place of a question."""
        q, a = self.n.questions[code], self.n.answer(code)
        options = [self.n.words(o) for o in q["options"].split("|")] if q["kind"] == "избор" else None
        text = a["text"] or "няма" if a["state"] != OPEN else f"[{self.n.words(q['place']) or code}]"
        return W.Field(code, text, title=code[:1].upper() + code[1:], open=a["state"] == OPEN, fill=a["state"] == PROPOSED, options=options,
                       note=self.note(code) if a["state"] and noted else "", **look)

    def parts(self, text, fill=False):
        """A point's text as the parts of a paragraph."""
        text, out, at = self.n.words(text), [], 0

        def say(piece):
            if piece:
                out.append(W.Run(piece, fill=True) if fill else piece)
        for m in TOKEN.finditer(text):
            lead, name, code = m.groups()
            known = lead or name and self.n.value(name) is not None or code in self.n.questions
            if not known:
                continue
            piece = text[at:m.start()]
            if out and isinstance(out[-1], W.Field) and out[-1].text.endswith(".") and piece.startswith("."):
                piece = piece[1:]                               # „… на 15.03.2027 г.“
            say(piece)
            at = m.end()
            if lead:
                out.append(W.Run(lead, True, fill=fill))
            elif name:
                out.append(W.Field(f"={name}", self.n.value(name), hidden=True, fill=fill))
            elif self.n._dropped(code):
                if out and isinstance(out[-1], str):
                    out[-1] = out[-1].rstrip()
            else:
                out.append(self.field(code))
        piece = text[at:]
        if out and isinstance(out[-1], W.Field) and out[-1].text.endswith(".") and piece.startswith("."):
            piece = piece[1:]
        say(piece)
        return out

    def write(self):
        n, doc = self.n, self.doc
        guide = ("Чернова. Жълтото чака Вас: предложенията, които са верни, остават, както са; останалото се пише на мястото си. „няма“ е "
                 "отговор. Всеки текст може да се промени, изтрие или допълни. Числата в таблиците са на прегледания ГФО и не се пипат тук. "
                 "Върнете файла на Claude: той записва отговорите и прави документа без жълто и без бележки.") if self.draft else ""
        doc.heads("ПРИЛОЖЕНИЕ", "към годишния финансов отчет", ["на ", W.Field("=фирма", n.value("фирма"), hidden=True)],
                  ["към 31 декември ", W.Field("=година", n.value("година"), hidden=True), " г."], note=guide)
        people = [b for b in n.blocks if b["kind"] == "kv"]
        if people:
            doc.pairs(PEOPLE, [(n.words(b["text"].partition("|")[0]), self.parts(b["text"].partition("|")[2])) for b in people])
        for b in n.blocks:
            kind, ident = b["kind"], b["id"]
            if kind in ("h1", "h2"):
                title = n.words(b["text"])
                doc.heading(1 if kind == "h1" else 2, f"{n.numbers[ident]}. {title}" if ident in n.numbers else title, ident)
                doc.marks.append(("p", ident, W.digest(title), ""))
            elif kind in ("p", "b"):
                doc.text(self.parts(b["text"], bool(b["state"])), ident, kind == "b", state=b["state"], note=(
                    "Вашият текст от предишна година, с числа в него: още ли е верен?" if b["state"] else ""))
            elif kind == "t":
                self.table(b["text"])
            elif kind == "q":
                self.grid(b["text"])
            elif kind == "parties":
                self.parties()
        if n.later:
            doc.gap()
            doc.text([W.Run("За уточняване", True), " — тези точки са в приложението само когато има какво да се каже:"], "за-уточняване",
                     keep=True)
            doc.grid(LATER, ["Въпрос", "Отговор"], [[n.words(n.questions[c]["question"]), self.field(c, False)] for c in n.later],
                     [10.5, 6.5], note="„няма“ остава, когато няма: тогава таблицата я няма в готовия документ. Когато има — напишете го "
                     "така, както да стои в приложението.")
        doc.signatures(("Съставител", self.who("съставител")), (n.words("<длъжност>"), self.who("управител")))
        return doc

    def who(self, code):
        a = self.n.answer(code)
        return self.field(code, False) if a["state"] else a["text"]

    # -- the tables ----------------------------------------------------------------------
    def table(self, name):
        n, t = self.n, self.n.b.tables[name]
        start, end = R.bg_date(n.model["start"]), R.bg_date(n.model["end"])
        title, unit = TITLES.get(name, ""), n.unit
        if name in MOVES:
            title, moves = MOVES[name]
            columns = [start, *moves, *(["Преоценка"] if t.get("again") else []), end]
            current, width = len(columns) - 1, 2.4
        else:
            columns = [f"{n.year} г.", f"{n.year - 1} г."] if name in B.OF_YEAR else [end, R.bg_date(n.model["prior_end"])]
            columns, current, width = columns[:len(t["rows"][0]["values"])], 0, 2.6
        if len(columns) > 4:
            width = 2.2
        rows = []
        for r in t["rows"]:
            mark = f"r:{name}|{r['id']}"
            own = (n.texts.get(f"{name}|{r['id']}") or {}).get("text")
            label = own or r["text"]
            if r.get("new"):
                label, mark = W.Field(f"l|{name}|{r['id']}", r["text"], fill=True, note=(
                    "Вид разход, за който приложението няма свой ред, а сумата е голяма. Остане ли така, редът се пази за клиента; "
                    "може да напишете и друго име, или името на друг ред от таблицата, за да отиде там.")), ""
            cells = [self.cell(name, r, col, v, s) for col, (v, s) in enumerate(zip(r["values"], r["states"]))]
            rows.append((r["kind"], label, cells, mark if not r["kind"] else ""))
        self.doc.figures(f"t:{name}", unit, columns, rows, current, title, self.behind(name, t), width)

    def cell(self, name, r, col, v, state):
        if not state:
            return number(v)
        return W.Field(f"c|{name}|{r['id']}|{col + 1}", number(v), open=state == OPEN, fill=state == PROPOSED)

    def behind(self, name, t):
        """The comment of a table while the document is a draft: the accounts behind its rows, and what of it is not known."""
        if not self.draft:
            return ""
        n, lines = self.n, []
        for r in t["rows"]:
            who = [f"{account} {analytic or name_}".strip() for account, analytic, name_ in dict.fromkeys(map(tuple, r["who"]))]
            if who:
                lines.append(f"{r['text']}: {', '.join(who[:6])}" + (f" и още {len(who) - 6}" if len(who) > 6 else ""))
        out = (["Сметките зад редовете (друг ред за сметка се казва на Claude):"] + lines[:25]) if len(t["rows"]) > 1 and lines else []
        if name in n.b.before:
            whole, _ = n.b.before[name]
            out.insert(0, f"В ГФО няма ОПР за {n.year - 1} г.: колоната чака него." if whole is None else
                       f"Колоната за {n.year - 1} г. се попълва на ръка: редовете дават общо {number(whole)} {n.unit}. Числата са в "
                       "миналогодишното приложение, или излизат от миналогодишните ведомост и хронология.")
        out += [text for table, text, _ in n.b.said if table == name]
        return "\n".join(out)

    def grid(self, code):
        """A question answered with a table."""
        q, a = self.n.questions[code], self.n.answer(code)
        heads = q["options"].split("|")
        rows = a["value"] if isinstance(a["value"], list) else [[f"[{x}]" for x in q["place"].split("|")]] * 2
        widths = [W.WIDTH - 5.5 * (len(heads) - 1)] + [5.5] * (len(heads) - 1) if len(heads) < 3 else [8.0, 3.2, 5.8]
        self.doc.grid(code, heads, [[W.Run(x, fill=bool(a["state"])) for x in (list(row) + [""] * len(heads))[:len(heads)]] for row in rows],
                      widths, a["state"], self.note(code) if a["state"] else "")

    def parties(self):
        """The related parties: who they are, what there was with them, and with whom there was nothing."""
        n, a = self.n, self.n.answer(PARTIES)
        if isinstance(a["value"], str) and NO.match(a["value"]):
            self.doc.text(self.parts(f"[{PARTIES}]"), "свързани-няма")
            return
        self.grid(PARTIES)
        rows, without, _ = n.deals()
        if rows:
            trade = any(account.startswith(("40", "41")) for of in n.cache["партиди"].values() for account, _ in of)
            self.doc.text(["Разчетите със свързани лица" + (" (по фактурите — с ДДС)" if trade else "") + ":"], "свързани-разчети", keep=True)
            self.doc.figures(f"t:{DEALS}", n.unit, [R.bg_date(n.model["start"]), "Възникнали", "Погасени", R.bg_date(n.model["end"])],
                             [(kind, text, [number(v) for v in vs], "") for kind, text, vs in rows], 3, width=2.4)
        if without:
            self.doc.text(self.parts(f"[{NOBODY}]"), "свързани-без")


def write(model, path, data_folder=None):
    """The document of a model → model["reports"]["Приложение"]."""
    annual.gate(model, NAME)
    notes = Notes(model, data_folder)
    _Writer(notes).write().save(path)
    model.setdefault("reports", {})["Приложение"] = {"headline": headline(notes), "questions": questions_text(notes), "checks": checks(notes),
                                                "asked": asked_json(notes)}
    return path


# ----------------------------------------------------------------------------- what is said about it
def headline(n):
    states = [n.answer(c)["state"] for c in n.asked]
    waits = states.count(OPEN) + len(n.cells(OPEN)) + n.no_prior
    if n.ready():
        first = [f"{title}: {k}" for title, k in (("НЕ СЕ ВРЪЗВА", len(contradictions(n))), ("ОТЛОЖЕНО", len(n.put_off))) if k]
        return [f"Приложение за {n.year} г.: готово — няма въпроси и предложения" + (
            f"; {', '.join(first)} — вижте ги, преди да го дадете" if first else "")]
    proposed = states.count(PROPOSED) + len(n.cells(PROPOSED)) + len(n.new_rows()) + len(n.old_texts())
    return [f"Приложение за {n.year} г.: чернова — без отговор {waits}, предложени {proposed}"
            f" (от тях „няма“ в „За уточняване“: {len(n.later)})" + (f"; отложено: {len(n.put_off)}" if n.put_off else "")]


def checks(n):
    """The checks of the приложение; without names and the accountant's own texts: they are kept in the client's history. „told“:
    the questions say the same in full."""
    out = []

    def add(ok, text, told=False):
        out.append({"group": "приложение", "ok": ok, "text": text, **({"told": True} if told else {})})
    add(True, "всеки ред на баланса и на ОПР е разбит, а сборовете са на прегледания ГФО")
    for table, text, short in n.b.said:
        add(None, f"{n.called(table)}: {short}", text != short)
    for _, short in contradictions(n):
        add(None, f"не се връзва — {short}", True)
    if n.no_prior:
        add(None, f"в ГФО няма ОПР за {n.year - 1} г.: приложението няма сравнителни данни за приходите и разходите")
    for table, (whole, rows) in n.b.before.items():
        if whole is not None:
            add(None, f"{n.called(table)}: колоната за {n.year - 1} г. чака — редовете дават {whole} хил.")
    gone = [n.called(p["text"]) for p in n.data["points"] if p["kind"] == "t" and (n.texts.get(p["id"]) or {"text": "x"})["text"] == ""
            and p["text"] in n.b.tables]
    if gone:
        add(None, f"изтрити от счетоводителя таблици: {', '.join(gone)}")
    if n.flag("средно"):
        for part in ("equity", "cashflow"):
            if not CH.record_of(n.model["client"], n.model["end"], part):
                add(None, f"средните и големите предприятия имат в ГФО и {CH.NAMES[part]}: още не е прегледан")
    if not n.b.k("П-А-VI") == int((n.model["opr"]["thousands"] or {"values": {"result": 0}})["values"]["result"]):
        add(False, "печалбата (загубата) в баланса и в ОПР са различни")
    if n.flag("свързани") and NOBODY in n.asked and n.answer(NOBODY)["state"]:
        add(None, f"свързани лица, с които в книгите няма нищо: {len(n.deals()[1])}", True)
    return out


def contradictions(n):
    """What does not agree: the answers with each other and with the ГФО — [(what, the same without amounts and names, for the
    client's history)]. What is still open contradicts nothing."""
    out, b = [], n.b

    def given(code):
        a = n.answer(code) if code in n.asked else {"state": OPEN}
        return a["value"] if a["state"] == SURE else None

    def add(ident, text, short=""):
        out.append((f"{n.where(ident)}: {text}", f"{n.where(ident)}: {short or text}"))
    shares, capital = str(given("дялове") or ""), Decimal(n.model["balance"]["current"]["values"].get("П-А-I", 0))
    m = SHARES.search(shares) if len(re.findall(r"(?<!\w)(?:дял|акци)", shares, re.I)) == 1 else None
    if m:
        whole = Decimal(m.group(1).replace(" ", "")) * Decimal(m.group(2).replace(" ", "").replace(",", "."))
        leva = m.group(3).lower().startswith("л")
        other = leva == n.euro                                  # … in the other currency: rounded, share by share
        inside = whole if not other else whole / R.RATE if leva else whole * R.RATE
        if abs(inside - capital) > (max(1, abs(capital) / 100) if other else 1):
            add("фирма-собственост-1", f"„{shares}“ дава {_whole(whole)} {'лева' if leva else 'евро'}, а записаният капитал е {n.value('капитал')}",
                "броят на дяловете по номинала им не дава записания капитал")
    owners = given("собственици")
    parts = [PERCENT.search(row[1]) for row in owners] if isinstance(owners, list) and all(len(row) > 1 for row in owners) else []
    if parts and all(parts):
        whole = sum(Decimal(p.group(1).replace(",", ".")) for p in parts)
        if abs(whole - 100) > Decimal("0.1"):
            add("фирма-собственост-2", f"дяловете на собствениците са общо {str(whole.normalize() if whole % 1 else int(whole)).replace('.', ',')} на сто",
                "дяловете на собствениците не са общо 100 на сто")
    if given("група") == "няма" and n._in_group():
        add("фирма-собственост-5", "отговорено е, че фирмата не е част от група, а в баланса има салда с предприятия от група")
    result, booked = n.tax_result(), -b.value("резултат", "текущ")
    more, less = (re.fullmatch(r"(\d[\d ]*) хил\. \w+", W.flat(given(code) or "")) for code in ("увеличения", "намаления"))
    if None not in (result, more, less):
        more, less, own = int(more.group(1).replace(" ", "")), int(less.group(1).replace(" ", "")), b.value("резултат", "счетоводна")
        if abs(own + more - less - result) > 2:
            add("опр-резултат", f"счетоводен резултат {number(own)}, увеличения {number(more)} и намаления {number(less)} дават "
                f"{number(own + more - less)}, а данъчният резултат е {number(result)} — сверете ги с част V на ГДД",
                "счетоводният резултат с увеличенията и намаленията не дава данъчния — сверете ги с част V на ГДД")
    if result is not None and abs(booked - rounding.half_up(Decimal(max(result, 0)) / 10)) > 1:
        add("опр-резултат", f"данъчният резултат е {number(result)}, 10 на сто от него са {number(rounding.half_up(Decimal(max(result, 0)) / 10))}, а "
            f"текущият данък в ОПР е {number(booked)}: ако не е начислен, се оправя в книгите и ГФО се преглежда отново; ако е преотстъпен, "
            "се казва тук",
            "текущият данък в ОПР не е 10 на сто от данъчния резултат")
    if given("гаранции") == "няма" and n._said(r"гаранц|поръчител|съдебн", "гаранции"):
        add("други-гаранции", f"отговорено е, че няма гаранции и дела, а {n._said(r'гаранц|поръчител|съдебн', 'гаранции')}",
            "отговорено е, че няма гаранции и дела, а друг отговор говори за такива")
    related, _ = given(PARTIES), n.deals()
    theirs = [(account, x["name"] or b._name(account)) for account, x in (b.partners() if related == "няма" else n.cache.get("може") or []) if b.link(account)]
    if theirs and related == "няма":
        add("други-свързани", f"отговорено е, че няма свързани лица, а в книгите има салда или обороти по {', '.join(dict.fromkeys(a for a, _ in theirs))}")
    elif theirs and related and NOBODY not in n.asked:          # there it is open already, for the same reason
        add("други-свързани", f"по вида на сметката на свързано лице е {'; '.join(' '.join(x) for x in theirs)}, а в таблицата на разчетите го няма: на кое е, "
            f"се казва с правило в таблица „{DEALS}“ („–“: на никое)",
            f"в таблицата на разчетите няма сметка, която по вида си е на свързано лице: {', '.join(dict.fromkeys(a for a, _ in theirs))}")
    for name, link, line, account in _other_links(n):
        add("други-свързани", f"„{name}“ е „{link}“, а {account} е на ред „{b.sheet[line]['text']}“ в баланса: редът се сменя в ГФО (съпоставянето), "
            "или връзката — тук", f"видът на свързаността не е този на реда в баланса ({account}, {line})")
    return out


def _other_links(n):
    """[(a related party, its link, the line of the баланс, the account)] where the line says another link: a joint firm among
    those of the group, a subsidiary among the associated ones."""
    a, found = n.answer(PARTIES) if PARTIES in n.asked else {"state": OPEN}, []
    n.deals()
    for name, _, link in a["value"] if a["state"] == SURE and isinstance(a["value"], list) else ():
        joint, group = (re.search(words, link, re.I) for words in (r"асоциир|смесен|съвместн", r"дъщерн|майк|от група"))
        for line in IN_GROUP if joint and not group else ASSOCIATED if group and not joint else ():
            mine = {(account, x["name"]) for account, x in n.cache["партиди"].get(name, [])}
            for atom in n.b.atoms.get(line, []):
                if any(atom["account"] == account and atom["analytic"] in ("", of) for account, of in mine) and any(atom["exact"]):
                    found.append((name, link, line, atom["account"]))
    return list(dict.fromkeys(found))


def _whole(v):
    """An amount with its thousands apart, the cents only when there are any."""
    return f"{v:,.2f}".replace(",", W.NBSP).replace(".", ",").removesuffix(",00")


def _wanted(n, q):
    """What an answer has to be, as the question is printed."""
    place = n.words(q["place"])
    return {"число": "число", "дата": "дата", "избор": "едно от: " + " / ".join(n.words(o) for o in q["options"].split("|")),
            "таблица": "редове „" + " | ".join(q["options"].split("|")) + "“",
            "сума": f"сума: цели {n.unit}, или точната с валутата ѝ"}.get(q["kind"]) or (
        "изречение" if q["kind"] == "изречение" else "няколко думи") + (f" — {place}" if place else "")


def _line(n, code):
    """A question as it is asked: what is proposed and where from, last year's answer, what an answer is, where to look."""
    q, a = n.questions[code], n.answer(code)
    text = f"[{code}] {n.words(q['question'])}"
    if a["state"] == PROPOSED:
        text += f" → „{_Writer._short(a['value'])}“" + (f" ({a['from']})" if a["from"] else "")
    else:
        text += f" — {_Writer._short(a['value'])}" if a["value"] else ""
        text += f" ({a['from']})" if a["from"] else ""
    if a["last"] and a["last"] != a["value"]:
        text += f" | за {n.year - 1} г.: „{_Writer._short(a['last'])}“"
    return text + (f" [иска: {_wanted(n, q)}]" if a["state"] != PROPOSED else "") + (f" [виж: {q['note']}]" if q["note"] else "")


def by_topic(n, codes):
    """[(a topic, its codes)], in the order of the document: what one paper or one person answers is asked at once."""
    out = defaultdict(list)
    for c in codes:
        out[n.questions[c]["topic"]].append(c)
    return list(out.items())


def questions_text(n):
    """What to ask: what was put off, the open questions, the proposals, the open figures, what does not agree."""
    out = [f"Отложено от предишен разговор ({len(n.put_off)}):"] + ["  " + x for x in n.put_off] if n.put_off else []
    rest = [c for c in n.asked if c not in n.later]
    groups = (("Без отговор", [c for c in rest if n.answer(c)["state"] == OPEN]), ("Предложено — да се потвърди", [
        c for c in rest if n.answer(c)["state"] == PROPOSED]), ("Само когато има (предложено е „няма“)", n.later))
    for title, codes in groups:
        out += [f"{title} ({len(codes)}):"] if codes else []
        for topic, mine in by_topic(n, codes):
            out += [f"  {topic}:"] + ["    " + _line(n, c) for c in mine]
    more = []
    if n.no_prior:
        more.append(f"в ГФО няма ОПР за {n.year - 1} г.: дава се във файла на клиента, ГФО се преглежда отново и едва тогава приложението има сравнителни данни")
    cells = defaultdict(list)
    for state in (OPEN, PROPOSED):
        for table, row, col, text in n.cells(state):
            cells[(table, col)].append(f"{text} [{row}]" + (f" → {number(n.b.value(table, row, int(col) - 1))}" if state == PROPOSED else ""))
    for (table, col), rows in cells.items():
        whole = (n.b.before.get(table) or (None,))[0]
        more.append(f"{n.called(table)} (таблица „{table}“), колона {col} — {n.year - int(col) + 1} г.: {'; '.join(rows)}" + (
            f" — общо {whole} хил." if whole and col == "2" else ""))
    more += [f"{n.called(table)}: {text}" for table, text, short in n.b.said if text != short]
    more += [f"{n.called(table)} (таблица „{table}“): нов ред „{r['text']}“ ({', '.join(sorted({w[0] for w in r['who']}))}) — свой ред ли да е?"
             for table, r in n.new_rows()]
    out += [f"Числа и редове в таблиците ({len(more)}):"] + ["  " + x for x in more] if more else []
    old = [f"[{b['id']}] {n.where(b['id'])}: „{n.words(b['text'])}“" for b in n.old_texts()]
    out += [f"Ваш текст от предишна година — още ли е верен? ({len(old)}):"] + ["  " + x for x in old] if old else []
    if n.may_be():
        out.append(f"На свързано лице ли са и на кое (правило в таблица „{DEALS}“; „–“ — не са): {'; '.join(n.may_be()[:LISTED])}")
    if n.cache.get("малко"):
        out.append(f"Има и обороти под 1 {n.unit.split()[0]}, които не излизат в таблицата на разчетите, с: {', '.join(n.cache['малко'])}")
    odd = contradictions(n)
    out += [f"НЕ СЕ ВРЪЗВА ({len(odd)}) — кое е вярното:"] + ["  " + text for text, _ in odd] if odd else []
    return out


def asked_json(n):
    """The same for a program: [{"code", "topic", "question", "state", "kind", "wants", "options", "proposal", "from", "last", "note"}]."""
    names = {SURE: "отговорено", PROPOSED: "предложено", OPEN: "без отговор"}
    return [{"code": c, "topic": q["topic"], "question": n.words(q["question"]), "state": names[a["state"]], "kind": q["kind"], "wants": _wanted(n, q),
             "options": [n.words(o) for o in q["options"].split("|") if o], "proposal": a["value"] if a["state"] == PROPOSED else "",
             "from": a["from"], "last": a["last"], "note": q["note"]} for c in n.asked for q, a in [(n.questions[c], n.answer(c))]] + [
            {"code": b["id"], "topic": n.where(b["id"]), "question": "Вашият текст от предишна година още ли е верен?", "state": names[PROPOSED],
             "kind": "собствен текст", "wants": "", "options": [], "proposal": n.words(b["text"]), "from": "", "last": "", "note": ""} for b in n.old_texts()]


# ----------------------------------------------------------------------------- the answers
class Given:
    """What somebody answered: answers {code: value}, confirmed — the codes of those that were proposals left as they are, cells
    {(table, row, column): thousands}, rules, texts {point: text}, added [(after, text, its id)]; and what to say: said, kept (what
    else was left as it is), refused, old (a proposal that is another by now), remarks."""

    def __init__(self):
        self.answers, self.cells, self.rules, self.texts, self.added = {}, {}, [], {}, []
        self.confirmed = set()
        self.gone = []                                          # ids of added paragraphs that were deleted
        self.waiting = None                                     # what is put off for the next conversation; None: nothing said of it
        self.said, self.kept, self.refused, self.old, self.remarks = [], [], [], [], []

    def __bool__(self):
        return bool(self.answers or self.cells or self.rules or self.texts or self.added or self.gone or self.waiting is not None)


def _one_point(digits):
    """A number with one sign in it at the most, the one of its cents: „254.318,20“, „1.254.318“."""
    for sign, other in ((".", ","), (",", ".")):
        if digits.count(sign) > 1 or sign in digits and digits.rfind(sign) < digits.rfind(other):
            digits = digits.replace(sign, "")
    return digits


def _amount_in(text):
    """The parts of an amount — its sign, whole and cents, „хил.“, the currency — or None when the text is no amount."""
    text = W.flat(text).rstrip(" .;")
    m = AMOUNT.fullmatch(re.sub(r"\d[\d .,]*\d", lambda x: _one_point(x.group()), text, count=1))
    return m if m and len(m.group(3) or "") <= 4 else None      # „12.2025“ is a month


def exact_thousands(n, text):
    """An amount somebody gave → (Decimal thousands, „“) or (None, why it is not taken). „380“ and „380 хил. евро“ are thousands;
    „254 318,20“ and „15 000 евро“ are exact amounts, and one in the other currency goes by the fixed rate. What may be either — a
    large number alone, a small one with a currency — and thousands in the other currency are given back as a question."""
    text, m = W.flat(text), _amount_in(text)
    if not m:
        return None, f"иска сума: цели {n.unit}, или точната с валутата ѝ (254 318,20 {'евро' if n.euro else 'лв.'})"
    sign, whole, part, unit, currency = m.groups()
    whole, part, unit = whole.replace(" ", ""), (part or "").replace(",", "."), (unit or "").lower()
    v = Decimal(whole + (part[1:] if len(part) == 4 else part))  # „200.000“: the thousands apart
    leva, cents = (currency or "").lower().startswith("л"), len(part) == 3
    other = bool(currency) and leva == n.euro
    rate = Decimal(1) if not other else 1 / R.RATE if leva else R.RATE
    if unit and other:
        return None, f"закръглена е и в друга валута, а отчетът е в {n.unit}: дайте точната сума с валутата ѝ"
    if unit.startswith("м"):
        v *= 1000
    elif not unit and (cents or currency and v >= 10000):
        v /= 1000
    elif not unit and (currency or n.too_large(v)):
        return None, (f"„{text}“ — {n.money(rounding.half_up(v * rate / 1000))} ли са, или {n.money(rounding.half_up(v * rate))}? "
                      "Точната сума се пише със стотинките")
    return (-v if sign else v) * rate, ""


def _amount(n, text):
    """The same in whole thousands."""
    v, why = exact_thousands(n, text)
    return (None, why) if why else (rounding.half_up(v), "")


def normal(n, code, value):
    """(the answer as it is kept, „“) or (None, why it is not taken)."""
    q = n.questions[code]
    if q["kind"] == "таблица":
        if isinstance(value, str):
            return ("няма", "") if NO.match(value) and q["none"] else (None, "иска редове: " + " | ".join(q["options"].split("|")))
        heads = q["options"].split("|")
        rows = [[W.flat(x) for x in (row.values() if isinstance(row, dict) else row)] for row in value if isinstance(row, (list, tuple, dict))]
        rows = [(row + [""] * len(heads))[:len(heads)] for row in rows if any(not WAITS.match(x) for x in row)]
        if not rows:
            return None, "няма попълнен ред"
        for row in rows:
            if any(personal(x) for x in row):
                return None, "има ЕГН: приложението се публикува и лични данни няма в него"
            if code in ("собственици", PARTIES) and any(re.search(r"\b(роден|род\.|ул\.|бул\.|ж\.к\.|жк )", x, re.I) or re.search(
                    r"\b\d{1,2}\.\d{1,2}\.(19|20)\d\d\b", x) for x in row):
                return None, "има рождена дата или личен адрес: приложението се публикува и лични данни няма в него"
            if WAITS.match(row[0]):
                return None, "ред без име"
            if code == PARTIES and WAITS.match(row[2]):
                return None, f"„{row[0]}“ е без вид на свързаността"
            if code == PARTIES and row[1].startswith("["):
                return None, f"„{row[0]}“ е без ЕИК („–“, когато няма)"
            if code == "норми" and WAITS.match(row[1]):
                return None, f"„{row[0]}“ е без норма"
        return [["–" if WAITS.match(x) else x for x in row] for row in rows], ""
    text = W.flat(value)
    if not text or WAITS.match(text):
        return None, "празно"
    if personal(text):
        return None, "има ЕГН: приложението се публикува и лични данни няма в него"
    if code == NOBODY and (NO.match(text) or re.fullmatch(r"\W*(да|така е|вярно)\W*", text, re.I)):
        now, why = n._nobody()
        return (now, "") if now else (None, why or "в списъка няма свързано лице, с което в книгите да няма нищо")
    none = W.flat(n.words(q["none"]))
    if NO.match(text) or none and text.rstrip(".") == none.rstrip("."):
        if none or optional(q):
            return "няма", ""
        if q["kind"] == "сума":
            return f"0 {n.unit}", ""
        at = next((b["id"] for b in n.blocks if b["kind"] == "p" and code in n.places(b["text"])), "")
        return None, "„няма“ не е отговор на този въпрос" + (f"; за да отпадне изречението: texts {{\"{at}\": \"\"}}" if at and q["kind"] == "изречение" else "")
    if q["kind"] == "число":
        return (text, "") if re.fullmatch(r"\d+([.,]\d+)?", text) else (None, "иска число")
    if q["kind"] == "сума":
        v, why = _amount(n, text)
        return (None, why) if why else (None, f"иска цяло число в {n.unit}, без знак") if v < 0 else (n.money(v), "")
    if code.startswith("данъчен-резултат"):                     # „печалба 285“, „-12“: as it stands in the sentence
        m = re.fullmatch(r"(?:(печалба|загуба) (?:от )?)?(.+)", text, re.I)
        if _amount_in(m.group(2)):
            v, why = _amount(n, m.group(2))
            word = (m.group(1) or ("загуба" if v and v < 0 else "печалба")).lower()
            return (None, why) if why else (f"{word} от {n.money(abs(v))}" if v else n.money(0), "")
    if q["kind"] == "дата":
        try:
            day = E.to_date(re.sub(r"\s*(г\.?|година)$", "", text), "date")
        except Exception:
            return None, "иска дата, например 15.03.2027"
        if code == "одобрен" and day <= n.model["end"]:
            return None, f"датата на одобрение е след края на годината, а {R.bg_date(day)} не е"
        return f"{R.bg_date(day)} г.", ""
    if q["kind"] == "избор":
        options = [n.words(o) for o in q["options"].split("|")]
        same = next((o for o in options if W.flat(o).casefold() == text.casefold()), None)
        if same is None and code in ("категория", "обхват", "форма"):
            return None, "иска едно от: " + " / ".join(options)
        return same or text, ""
    return text, ""


def _answered(n, given, code, value, where, confirmed=False):
    kept, why = normal(n, code, value)
    if why:
        given.refused.append(f"[{code}]{where}: {why}")
    elif code in given.answers and fingerprint(given.answers[code]) != fingerprint(kept):
        given.refused.append(f"[{code}]{where}: на две места е отговорено различно — „{_Writer._short(given.answers[code])}“ и „{_Writer._short(kept)}“")
        del given.answers[code]
    else:
        given.answers[code] = kept
        if confirmed:
            given.confirmed.add(code)
        else:
            rounded = n.questions[code]["kind"] == "сума" or code.startswith("данъчен-резултат")
            given.said.append(f"[{code}] {_Writer._short(kept)}{_from(value, kept) if rounded else ''}")


def _still_true(n, given, name):
    """A text of the accountant's from another year, left as it is: it holds for this one."""
    own = next((a for a in n.added if a["id"] == name), None)
    if own:
        given.added.append((own["after"], own["text"], name))
    elif name in n.texts:
        given.texts[name] = n.texts[name]["text"]
    given.kept.append(f"Вашият текст в {n.where(name)}")


def _cell_kept(n, given, table, row, col):
    """A proposed figure of a table, left as it is."""
    v = n.b.value(table, row, int(col) - 1)
    given.cells[(table, row, col)] = v
    text = next((r["text"] for r in n.b.tables[table]["rows"] if r["id"] == row), row)
    given.kept.append(f"{n.called(table)}, „{text}“, {n.year - int(col) + 1}: {number(v)}")


def _new_row(n, given, table, r, name):
    """The accounts of a kind the plugin did not know, in a row of this name."""
    for account, analytic, _ in dict.fromkeys(map(tuple, r["who"])):
        _row_rule(n, given, table, account, analytic, name)


def typed_number(n, text):
    """What somebody typed for a figure of a table: whole thousands, exact ones, None when nothing, or why it is not taken."""
    v = read_number(text)
    if not isinstance(v, str):
        return v
    v, why = exact_thousands(n, text)
    return why if why else int(v) if v == int(v) else v


def _from(was, now):
    """„(от „254 318,20 лв.“)“ — what somebody gave, when it is not what is kept."""
    was = W.flat(was) if isinstance(was, str) else ""
    return f" (от „{was}“)" if was and not NO.match(was) and re.sub(r"\D", "", was) != re.sub(r"\D", "", str(now)) else ""


def _cell(n, given, table, row, col, v, was=""):
    """An amount typed in a table; was: as it was given."""
    t = {r["id"]: r for r in (n.b.tables.get(table) or {"rows": []})["rows"]}
    ids = {r["row"]: r["text"] for r in n.b.rows.get(table, []) if r["kind"] not in ("=", "incl")}
    if table not in n.b.tables:
        given.refused.append(f"таблица „{table}“: няма такава. {_tables_of(n, table)}")
        return
    name = f"{n.called(table)}, „{t[row]['text'] if row in t else ids.get(row, row)}“, {n.year - int(col) + 1 if col in ('1', '2') else f'колона {col}'}"
    asked = row in t and col in ("1", "2") and int(col) <= len(t[row]["states"]) and t[row]["states"][int(col) - 1]
    again = ((n.own.get("years") or {}).get(str(n.year)) or {}).get("cells") or {}
    if v is None:
        given.refused.append(f"{name}: празно")
    elif isinstance(v, str):
        given.refused.append(f"{name}: {v}")
    elif table in n.b.before and n.b.before[table][0] is None:
        given.refused.append(f"{name}: в ГФО няма ОПР за {n.year - 1} г. — първо той (във файла на клиента), после ГФО се преглежда отново")
    elif row not in t and row not in ids:
        given.refused.append(f"{name}: няма такъв ред (редовете: {', '.join(sorted(ids))})")
    elif not (asked or col == "2" and table in n.b.before or col in (again.get(table) or {}).get(row, {})):
        given.refused.append(f"{name}: числото е от книгите")
    else:
        given.cells[(table, row, col)] = v
        shown = number(rounding.half_up(v))
        given.said.append(f"{name}: {shown}{_from(was, shown)}")


def _tables_of(n, key=""):
    """The tables of this document with their names — all of them, or those of the point with this number."""
    shown = [b["text"] for b in n.blocks if b["kind"] == "t"]
    own = [t for t in shown if (m := re.match(r"\d+(\.\d+)?", key)) and n.called(t).startswith(f"т. {m.group()} ")] or shown
    return "Таблиците: " + "; ".join(f"{t} — {n.called(t)}" for t in own)


def _row_rule(n, given, table, account, analytic, row):
    """An account's row in a table; in the table of the settlements: whose it is, or „–“ — nobody's."""
    if table == DEALS and account and row.strip():
        given.rules.append({"table": table, "account": account, "analytic": analytic, "row": "–" if NO.match(row) else W.flat(row)})
        given.said.append(f"разчети: {account} {analytic}".rstrip() + (" не е на свързано лице" if NO.match(row) else f" е на {W.flat(row)}"))
        return
    ids = {r["row"]: r["text"] for r in n.b.rows.get(table, []) if r["kind"] not in ("=", "incl")}
    named = {W.flat(t).casefold(): r for r, t in ids.items()}
    row = named.get(W.flat(row).casefold(), row)
    if row not in ids:
        if table not in B.BY_KIND:
            given.refused.append(f"{n.called(table)}: „{row}“ не е ред от нея ({', '.join(ids.values())})" if ids else
                                 f"таблица „{table}“: няма такава. {_tables_of(n, table)}")
            return
        row = B.OWN + B.titled(row.lstrip(B.OWN))
    given.rules.append({"table": table, "account": account, "analytic": analytic, "row": row})
    given.said.append(f"{n.called(table)}: {account} {analytic}".rstrip() + f" → {ids.get(row) or row[len(B.OWN):]}")


def _plain(n, text):
    """A text as it reads now: what stands in its places; „[code]“ where a question is open."""
    def one(m):
        lead, name, code = m.groups()
        if code in n.questions:
            a = n.answer(code)
            return f"[{code}]" if a["state"] == OPEN else "" if n._dropped(code) else str(a["text"])
        return lead or str(name and n.value(name) or m.group())
    return W.flat(TOKEN.sub(one, n.words(text)))


def _gone_with(n, texts):
    """The questions whose place goes with a sentence that is left out or written anew: nobody agreed with what stood there."""
    left, gone = set(), set()
    for b in n.blocks:
        kind, new = b["kind"], texts.get(b["id"])
        mine = {b["text"], NOBODY} if kind == "parties" else {b["text"]} if kind == "q" else set(n.places(b["text"])) if kind in ("p", "b", "kv") else set()
        out = new == "" or any(texts.get(h) == "" for h in (n.points.get(b["id"]) or {}).get("heads") or ())
        now = set() if out else mine & set(n.places(new)) if new else mine
        left |= now
        gone |= mine - now
    return gone - left


def _text_in(n, ident):
    """What stands at a point now."""
    return next((b["text"] for b in n.blocks if b["id"] == ident), (n.texts.get(ident) or {}).get("text") or n.points.get(ident, {}).get("text", ""))


def _sentences(n, key):
    """What somebody may have meant by a name no sentence has: the sentences of the point with this number, or with this word in its
    heading or in its name, each with its own name."""
    number_, word = re.match(r"\d+(\.\d+)?", key.strip()), re.sub(r"[\d\s.-]+$", "", key.strip()).casefold()
    under, at = defaultdict(list), ""
    for b in n.blocks:
        at = b["id"] if b["kind"] in ("h1", "h2") else at
        if b["kind"] in ("p", "b"):
            said = _plain(n, b["text"])
            under[at].append(f"{b['id']} — „{said[:70]}{'…' * (len(said) > 70)}“")
    heads = [h for h, x in n.numbers.items() if (x == number_.group() if number_ else word and (word in n.title(h).casefold() or word in h))]
    said = [f"{n.where(h)}: {'; '.join(under[h])}" for h in heads if under[h]]
    return "Изреченията там: " + " | ".join(said) if said else ("Имената им: на мястото на името се пише номерът на точката („3.8“) или дума от "
                                                               "заглавието ѝ, и тук излизат изреченията от нея")


def from_file(n, path):
    """The answers of a conversation, a JSON file: {"answers": {code: text or rows}, "confirm": true or [codes], "cells": {table:
    {row: {"2": thousands}}}, "rows": [{"table", "account", "analytic", "row"}], "texts": {point: text}, "waiting": [text]}."""
    try:
        with open(path, encoding="utf-8-sig") as f:
            raw = json.load(f)
        if not isinstance(raw, dict):
            raise ValueError("не е обект")
    except (OSError, ValueError) as e:
        raise E.InputError(f"{path} не се чете: {e}")
    known = ("answers", "confirm", "cells", "rows", "texts", "waiting")
    if set(raw) - set(known):
        raise E.InputError(f"{os.path.basename(path)}: непознати ключове {', '.join(sorted(set(raw) - set(known)))} ({', '.join(known)})")
    given, texts = Given(), {x: None if t is None else str(t).strip() for x, t in (raw.get("texts") or {}).items()}
    for r in raw.get("rows") or []:
        _row_rule(n, given, str(r.get("table", "")), str(r.get("account", "")), str(r.get("analytic") or ""), str(r.get("row", "")))
    for code, value in sorted((raw.get("answers") or {}).items(), key=lambda x: x[0] == NOBODY):      # it is said of the list and the rules given with it
        if code not in n.questions:
            given.refused.append(f"[{code}]: няма такъв въпрос")
        else:
            _answered(_after(n, given) if code == NOBODY and given else n, given, code, value if isinstance(value, list) else str(value), "")
    confirm, own = raw.get("confirm") or [], set(raw.get("answers") or {})        # what has an answer here is not as it was proposed, taken or not
    old, gone = {b["id"] for b in n.old_texts()} - set(texts), _gone_with(n, texts)
    proposed = [c for c in n.asked if n.answer(c)["state"] == PROPOSED and c not in own] + sorted(old)
    for code in [c for c in proposed if c not in gone] if confirm is True else confirm:
        if code in own:
            continue
        if code in old:
            _still_true(n, given, code)
        elif code not in proposed:
            given.refused.append(f"[{code}]: няма предложение за потвърждаване")
        else:
            _answered(n, given, code, n.answer(code)["value"], "", True)
    if confirm is True:                                         # the tables' own proposals; one that is given below is as it is given
        typed = {(t, row, str(col)) for t, rows in (raw.get("cells") or {}).items() for row, columns in rows.items()
                 for col in (columns if isinstance(columns, dict) else "2")}
        for table, row, col, _ in n.cells(PROPOSED):
            if (table, row, col) not in typed:
                _cell_kept(n, given, table, row, col)
        chosen = {(r.get("table"), str(r.get("account", "")), str(r.get("analytic") or "")) for r in raw.get("rows") or []}
        for table, r in n.new_rows():
            r = {**r, "who": [w for w in r["who"] if (table, w[0], w[1]) not in chosen and (table, w[0], "") not in chosen]}
            _new_row(n, given, table, r, r["id"])
    for table, rows in (raw.get("cells") or {}).items():
        for row, columns in rows.items():
            for col, v in (columns if isinstance(columns, dict) else {"2": columns}).items():
                _cell(n, given, table, row, str(col), v if isinstance(v, int) and not isinstance(v, bool) else typed_number(n, str(v)), v)
    shown, added = {b["id"]: b["kind"] for b in n.blocks}, {a["id"]: a for a in n.added}
    for ident, text in texts.items():
        kind = shown.get(ident) or (n.points.get(ident) or {}).get("kind")
        if kind is None:
            given.refused.append(f"текст „{ident}“: няма изречение с такова име. {_sentences(n, ident)}")
        elif ident not in shown and ident not in n.held and ident not in n.texts:
            given.refused.append(f"текст „{ident}“ ({n.where(ident)}): точката я няма в този документ. {_sentences(n, ident.rpartition('-')[0])}")
        elif text and kind not in ("p", "b", "h1", "h2"):
            given.refused.append(f"текст „{ident}“ ({n.where(ident)}): това е таблица или отговор — може само да отпадне („“)")
        elif personal(text or ""):
            given.refused.append(f"текст „{ident}“: има ЕГН — приложението се публикува")
        else:
            was = _Writer._short(_plain(n, _text_in(n, ident)))
            if ident not in added:
                given.texts[ident] = text
            elif text:
                given.added.append((added[ident]["after"], text, ident))
            elif text is not None:
                given.gone.append(ident)
            given.said.append(f"текст в {n.where(ident)} [{ident}]: " + (
                "отново този на плъгина" if text is None else f"Вашият, вместо „{was}“" if text else f"отпада — „{was}“"))
    if raw.get("waiting") is not None:
        items = raw["waiting"] if isinstance(raw["waiting"], list) else [raw["waiting"]]
        texts_only = all(isinstance(x, str) for x in items)
        items = [W.flat(x) for x in items if texts_only and W.flat(x)]
        if not texts_only:
            given.refused.append("waiting: иска списък от текстове")
        elif any(personal(x) for x in items):
            given.refused.append("waiting: има ЕГН")
        else:
            given.waiting = items
            given.said.append(f"отложено за следващия разговор: {len(items)}" if items else "нищо вече не е отложено")
    return given


def kept_in(own, n, given, by="", file=""):
    """The client's annual.json with the answers in it."""
    new = copy.deepcopy(own)
    part, year = annual.part(new, annual.NOTES), annual.year(new, n.year, annual.NOTES)
    once, texts, added = part.setdefault("once", {}), part.setdefault("texts", {}), part.setdefault("added", [])
    for r in given.rules:
        part["rules"] = [x for x in part["rules"] if (x["table"], x["account"], x.get("analytic") or "") != (r["table"], r["account"], r["analytic"])]
        part["rules"].append(r)
    for code, value in given.answers.items():
        year["answers"][code] = value
        if n.questions[code]["often"] == "веднъж":
            once[code] = value
    for (table, row, col), v in given.cells.items():
        year.setdefault("cells", {}).setdefault(table, {}).setdefault(row, {})[col] = v if isinstance(v, int) else f"{v:f}"
    for ident, text in given.texts.items():
        if text is None:
            texts.pop(ident, None)
        else:
            texts[ident] = {"text": text, "year": n.year}
    for after, text, ident in given.added:
        old = next((a for a in added if a["id"] == ident), None)
        if old:
            old.update(text=text, year=n.year)
        else:
            free = next(f"д{i}" for i in range(1, 10 ** 6) if f"д{i}" not in {a["id"] for a in added})
            added.append({"id": free, "after": after, "text": text, "year": n.year})
    part["added"] = [a for a in added if a["id"] not in given.gone]
    if given.waiting is not None:
        year["waiting"] = given.waiting
    year["currency"] = n.model["currency"]
    year.update(at=_dt.datetime.now().isoformat(timespec="seconds"), by=by or year.get("by", ""), file=file or year.get("file", ""))
    return new


def _after(n, given):
    """The приложение as it is with these answers in it."""
    client = n.model["client"]
    own = client.get("annual") or {}
    client["annual"] = kept_in(own, n, given)
    try:
        return Notes(n.model)
    finally:
        client["annual"] = own


def still_proposed(n, given):
    """A proposal left as it is holds while the other answers do not make it another one: new owners are new related parties."""
    others = copy.copy(given)
    others.answers = {c: v for c, v in given.answers.items() if c not in given.confirmed}
    after = _after(n, others)
    for code in sorted(given.confirmed & set(given.answers)):
        a = after.answer(code)
        now = normal(after, code, a["value"])[0] if a["state"] == PROPOSED else None
        if now is None or fingerprint(now) != fingerprint(given.answers[code]):
            del given.answers[code]
            given.old.append(f"[{code}]: с другите отговори предложението вече е друго")


def with_values(new, model):
    """What this year's costs by kind are, for the comparatives of the next year's приложение."""
    model["client"]["annual"] = new
    n = Notes(model)
    annual.year(new, n.year, annual.NOTES)["values"] = {t: {row: str(v) for row, v in rows.items() if v} for t, rows in n.b.exact().items() if rows}
    return n


def last_year(model, own, build):
    """The costs by kind of the year before, from its own exports: build() → its model. → (the file with them, what to say)."""
    before = build()
    if before["end"] != model["prior_end"]:
        raise E.InputError(f"--last-year: експортите са до {R.bg_date(before['end'])}, а предходната година свършва на {R.bg_date(model['prior_end'])}")
    if not before["opr"]["values"]:
        raise E.InputError("--last-year: нужна е и хронологията за предходната година")
    new = copy.deepcopy(own)
    rules = (own.get(annual.NOTES) or {}).get("rules")
    values = B.Breakdown(before, rules).exact()
    year = annual.year(new, before["end"].year, annual.NOTES)
    year["values"] = {t: {row: str(v) for row, v in rows.items() if v} for t, rows in values.items() if rows}
    year["currency"] = before["currency"]
    return new, f"Разбивките за {before['end'].year} г. са взети от експортите за нея ({', '.join(x for x in before['files'].values() if x)})"


# ----------------------------------------------------------------------------- the document given back
def from_word(n, back):
    """The answers in a document somebody went through."""
    given, tags = Given(), {W.bookmark(p["id"]): p["id"] for p in n.data["points"]}
    if not back.made:
        raise E.InputError(f"{back.file}: в документа ги няма знаците на плъгина (записан е от друга програма?) — върнете файла .docx, който той "
                           "направи, или кажете отговорите на Claude")
    parts = back.about.split("|")
    if parts[:1] != ["notes"] or len(parts) != 3:
        raise E.InputError(f"{back.file} не е приложение от плъгина")
    if parts[1] != (n.model["eik"] or "") or parts[2] != str(n.year):
        raise E.InputError(f"{back.file} е за ЕИК {parts[1]}, {parts[2]} г., а не за {n.model['eik']}, {n.year} г.")
    for kind, name in back.made:                                # the paragraphs of its own: generated, added, the labels of rows
        if kind == "p":
            tags.setdefault(W.bookmark(name), name)

    _places(n, back, given)
    _tables(n, back, given)
    _paragraphs(n, back, given, tags)
    given.remarks += [f"{author or 'бележка'}: „{text}“" + (f" (до „{on}“)" if on else "") for author, text, on in back.comments
                      if author != W.AUTHOR and text]
    if back.tracked:
        given.remarks.append("в документа има неприети промени (Проследяване на промените): взети са като приети")
    return given


def _places(n, back, given):
    """The places: a question's answer, a figure of the books, an open figure of a table, the name of a new row."""
    for (kind, tag), (_, state) in back.made.items():
        if kind != "f":
            continue
        texts = list(dict.fromkeys(back.fields.get(tag, [])))
        if not texts:                                           # its paragraph or row is gone, or its place is typed over
            continue
        changed = [(t, waits) for t, waits in texts if back.changed("f", tag, t)]
        if tag.startswith("="):
            given.refused += [f"„{W.flat(t)}“: това е от книгите и от файла на клиента, не се сменя в документа" for t, _ in changed]
            continue
        if tag.startswith("c|"):
            _, table, row, col = tag.split("|")
            for t, waits in changed:
                v = None if waits else typed_number(n, t)
                if v is not None:
                    _cell(n, given, table, row, col, v, t)
            if not changed and state == PROPOSED:
                now = next((r["values"][int(col) - 1] for r in (n.b.tables.get(table) or {"rows": []})["rows"] if r["id"] == row), None)
                if now is not None and number(now) == W.flat(texts[0][0]).replace(" ", W.NBSP):
                    _cell_kept(n, given, table, row, col)
            continue
        if tag.startswith("l|"):
            _, table, row = tag.split("|")
            for t, r in n.new_rows():
                if (t, r["id"]) == (table, row):
                    _new_row(n, given, table, r, W.flat(changed[0][0]) if changed else row)
            continue
        if tag not in n.questions:
            continue
        for t, waits in changed:
            if waits or WAITS.match(t):
                given.refused.append(f"[{tag}]: изтрито е, а отговорът се пише на мястото му („няма“, когато няма)")
            else:
                _answered(n, given, tag, t, "")
        if not changed and state == PROPOSED and tag not in given.answers:
            a = n.answer(tag)
            if a["state"] == PROPOSED and W.digest(a["text"] or "няма") == back.made[("f", tag)][0]:
                _answered(n, given, tag, a["value"], "", True)
            elif a["state"] != SURE:
                given.old.append(f"[{tag}]: предложението вече е друго")


def _beside(n, back, given, name):
    """The tables „what — answer“ (the people on top, „За уточняване“): an answer typed over its place, a row that was deleted."""
    if name == LATER:
        known = {W.flat(n.words(q["question"])): code for code, q in n.questions.items()}
        asked = n.later
    else:
        known = {W.flat(n.words(p["text"].partition("|")[0])): n.places(p["text"])[0] for p in n.data["points"] if p["kind"] == "kv"}
        there = {n.places(b["text"])[0] for b in n.blocks if b["kind"] == "kv"}
        asked = [c for c in known.values() if c in there and ("f", c) in back.made]
    table, here = back.tables.get(name), set()
    for shown, text in zip(table.cells(True), table.cells()) if table else ():
        code = known.get(shown[0]) if len(shown) > 1 else None
        if code is None:
            if any(shown) and shown[:2] != ["Въпрос", "Отговор"]:
                given.refused.append(f"добавеният ред „{' — '.join(shown)[:80]}“ не се взема: добавете го като абзац")
            continue
        here.add(code)
        if f"⟦{code}⟧" in text[1] or code not in asked:
            continue
        if WAITS.match(shown[1]):
            given.refused.append(f"[{code}]: изтрито е, а отговорът се пише на мястото му („няма“, когато няма)")
        else:
            _answered(n, given, code, shown[1], "")
    for code in (c for c in asked if c not in here):
        if optional(n.questions[code]):                         # there is nothing to say
            _answered(n, given, code, "няма", "", name == LATER)
        elif table is None:
            given.refused.append("таблицата с управителя, съставителя и банките е изтрита: тя остава")
            break
        else:
            ident = next(p["id"] for p in n.data["points"] if p["kind"] == "kv" and n.places(p["text"])[0] == code)
            given.texts[ident] = ""
            given.said.append(f"редът [{code}] горе: отпада")


def _tables(n, back, given):
    """The tables: the figures are the ГФО's; the grids are answers."""
    for (kind, name), (_, state) in back.made.items():
        if kind != "t":
            continue
        if name in (LATER, PEOPLE):
            _beside(n, back, given, name)
            continue
        table = back.tables.get(name)
        if name in n.questions:
            if table is None:
                point = next((p["id"] for p in n.data["points"] if p["kind"] == "q" and p["text"] == name), None)
                if point:
                    given.texts[point] = ""
                    given.said.append(f"таблицата „{name}“: отпада")
                else:
                    given.refused.append(f"[{name}]: таблицата е изтрита — ако няма такива, отговорът е „няма“")
                continue
            rows = [r for r in table.cells(True)[1:] if any(not WAITS.match(x) for x in r)]
            if back.changed("t", name, table.text()):
                _answered(n, given, name, "няма" if len(rows) == 1 and NO.match(rows[0][0]) else rows, "")
            elif state == PROPOSED:
                a = n.answer(name)
                if a["state"] == PROPOSED and isinstance(a["value"], list) and W.digest(W.cells_text(a["value"])) == back.made[(kind, name)][0]:
                    _answered(n, given, name, a["value"], "", True)
                elif a["state"] != SURE:
                    given.old.append(f"[{name}]: предложението вече е друго")
            continue
        if table is None:
            if name.startswith("t:") and name != f"t:{DEALS}":
                ident = next((p["id"] for p in n.data["points"] if p["kind"] == "t" and p["text"] == name[2:]), "")
                if ident:
                    given.texts[ident] = ""
                    given.said.append(f"{n.called(name[2:])}: таблицата отпада")
            continue
        if back.changed("t", name, table.text()) and name.startswith("t:"):
            _figures(n, given, name[2:], table)


def _figures(n, given, name, table):
    """A table of figures that is another by now: the wording of a row is the accountant's, a figure is not."""
    if name == DEALS:
        given.refused.append("таблицата на разчетите със свързани лица е от книгите: променя се списъкът на лицата, на кого е една сметка (правило в "
                             f"таблица „{DEALS}“) или какво е (правило в таблица „вземания“ или „задължения“, например ред „заеми“)")
        return
    called = n.called(name)
    ours = {r["id"]: r for r in (n.b.tables.get(name) or {"rows": []})["rows"]}
    marks, said = {W.bookmark(f"r:{name}|{i}"): i for i in ours}, {W.flat(r["text"]): i for i, r in ours.items() if r["kind"]}
    of = [(row, W.flat(" ".join(p.text for p in row[0]))) for row in table.rows[1:] if row]
    held = [next((marks[m] for p in row[0] for m in p.marks if m in marks), None) or said.get(text) or next(
        (i for i in ours if text == f"⟦l|{name}|{i}⟧"), None) for row, text in of]
    for at, (row, text) in enumerate(of):                       # another name typed over the whole cell: known by its figures
        if held[at] is None and text:
            same = [i for i, r in ours.items() if i not in held and not r["kind"] and any(r["values"])
                    and [read_number(" ".join(p.shown for p in c)) for c in row[1:]] == r["values"]]
            if len(same) == 1:
                held[at] = same[0]
                given.texts[f"{name}|{same[0]}"] = text
                given.said.append(f"{called}: ред „{ours[same[0]]['text']}“ → „{text}“")
    for (row, text), i in zip(of, held):
        if i is None:
            if text:
                given.refused.append(f"{called}: добавеният ред „{text[:60]}“ не се взема — за друг ред се казва коя сметка отива в него")
            continue
        r = ours[i]
        for col, (cell, v, state) in enumerate(zip(row[1:], r["values"], r["states"]), 1):
            text = " ".join(p.shown for p in cell)
            if not state and "⟦" not in "".join(p.text for p in cell) and read_number(text) != v:
                given.refused.append(f"{called}, „{r['text']}“, колона {col}: {W.flat(text) or 'празно'} вместо {number(v)} — числата са на "
                                     "прегледания ГФО и се сменят там")
    given.refused += [f"{called}: редът „{r['text']}“ го няма — сборът е на всички редове" for i, r in ours.items() if i not in held]


def _paragraphs(n, back, given, tags):
    """The paragraphs: the accountant's own wording, what was left out, what was added."""
    found, order = defaultdict(list), []
    under = {(f"t:{p['text']}" if p["kind"] == "t" else p["text"]): p["id"] for p in n.data["points"] if p["kind"] in ("t", "q", "parties")}
    for p in back.blocks:
        if isinstance(p, W.Table):
            order.append((under.get(p.tag), p))
            for q in (q for row in p.rows for cell in row for q in cell):
                for m in q.marks:
                    if m in tags:
                        found[tags[m]].append(q)
            continue
        mine = next((tags[m] for m in p.marks if m in tags), None)
        order.append((mine, p))
        if mine:
            found[mine].append(p)
    points = n.points
    ids = {a["id"]: a for a in n.added}
    generated = {"за-уточняване": "", "свързани-няма": PARTIES, "свързани-разчети": "", "свързани-без": NOBODY}      # with the question in it
    texts, mark_of = {b["id"]: n.words(b["text"]) for b in n.blocks}, {id(p): mine for mine, p in order}

    def kind_of(name):
        return (points.get(name) or {"kind": "p"})["kind"]

    def like(p, name):
        return difflib.SequenceMatcher(None, _own_text(n, _bare(p.text, kind_of(name), name), ""), texts.get(name, "")).ratio()
    for name, several in found.items():                         # a paragraph typed beside one is in its mark too: which is it
        if len(several) > 1 and not name.startswith("r:"):
            one = next((p for p in several if back.changed("p", name, _bare(p.text, kind_of(name), name)) is False), None) or max(
                several, key=lambda p: like(p, name))
            mark_of.update({id(p): None for p in several if p is not one})
            found[name] = [one]
    for (kind, name), _ in back.made.items():                   # one typed over whole lost its mark: known by its words
        if kind == "p" and name in texts and name not in found:
            free = [p for _, p in order if isinstance(p, W.Paragraph) and not mark_of[id(p)] and W.flat(p.shown) and not _ours_unmarked(n, p)]
            one = max(free, key=lambda p: like(p, name), default=None)
            if one and like(one, name) > 0.55:
                found[name], mark_of[id(one)] = [one], name
    for name, one in _by_place([m for (kind, m), _ in back.made.items() if kind == "p" and m in texts], found, [
            (mark_of[id(p)], p, isinstance(p, W.Paragraph) and bool(W.flat(p.shown)) and not _ours_unmarked(n, p)) for _, p in order]):
        found[name], mark_of[id(one)] = [one], name
    order = [(mark_of[id(p)], p) for _, p in order]
    for (kind, name), _ in back.made.items():
        if kind != "p":
            continue
        text = "\n".join(W.flat(p.text) if "\n" not in p.text else p.text for p in found.get(name, []))
        if name in generated:
            if generated[name] and text.strip() and "⟦" not in text and generated[name] not in given.answers:       # typed over whole
                _answered(n, given, generated[name], text, "")
            continue
        point = points.get(name) or {"kind": "p", "text": ids[name]["text"] if name in ids else ""}
        if name in found and not back.changed("p", name, _bare(text, point["kind"], name)):
            if back.state("p", name) == PROPOSED:               # an older text of the accountant's, left as it is
                _still_true(n, given, name)
            continue
        if name.startswith("r:"):
            if name in found and text.strip():
                given.texts[name[2:]] = W.flat(text)
                given.said.append(f"{n.called(name[2:].partition('|')[0])}: ред „{W.flat(text)}“")
            continue
        text = _bare(text, point["kind"], name)
        was = (n.texts.get(name) or {}).get("text") or point["text"]
        own = _own_text(n, text, was)
        typed = _typed_in(n, back, was, own)
        if typed:
            for code, value in typed.items():
                _answered(n, given, code, value, "")
            continue
        if not own and point["kind"] in ("h1", "h2") and any(name in points[x]["heads"] for x in found if x in points):
            given.refused.append(f"заглавието „{n.words(point['text'])}“ е изтрито, а под него има текст: остава")
            continue
        if name in ids:
            if own:
                given.added.append((ids[name]["after"], own, name))
            else:
                given.gone.append(name)
            given.said.append(f"добавеният от Вас абзац в {n.where(name)}: " + ("променен" if own else "отпада"))
            continue
        if personal(own):
            given.refused.append(f"текстът в {n.where(name)}: има ЕГН — приложението се публикува")
            continue
        standard = own and W.flat(own) == W.flat(n.words(point["text"]))
        given.texts[name] = None if standard else own
        given.said.append(f"текстът в {n.where(name)} [{name}]: " + ("отново този на плъгина" if standard else "Вашият" if own else "отпада"))
        for code in set(n.places(point["text"])) - set(n.places(own)):
            given.answers.pop(code, None)                       # its place is gone with it
    place = {ident: i for i, ident in enumerate(points)}
    moved = [place[mine] for mine, _ in order if mine in place]
    if moved != sorted(moved):
        given.remarks.append("точки са разместени: остават в реда на плъгина (за друго място текстът се изтрива и се пише там)")
    last = ""
    for mine, p in order:
        if mine:
            last = mine if mine in points else last
        elif isinstance(p, W.Paragraph) and W.flat(p.shown) and last and not _ours_unmarked(n, p):
            if personal(p.shown):
                given.refused.append(f"добавеният текст в {n.where(last)}: има ЕГН — приложението се публикува")
                continue
            given.added.append((last, _own_text(n, p.text, ""), None))
            given.said.append(f"добавен абзац в {n.where(last)}: „{W.flat(p.shown)[:80]}“")


def _by_place(marks, found, order):
    """[(name, its paragraph)] of the points whose paragraph lost its mark, where exactly one new paragraph stands between the
    points around it. marks: the points in the document's order; order: [(its point or None, the block, can it be one)]."""
    at = {mine: i for i, (mine, _, _) in reversed(list(enumerate(order))) if mine}
    here = [m for m in marks if m in found and m in at]
    out = []
    for before, after in zip([None, *here], [*here, None]):
        i, j = marks.index(before) + 1 if before else 0, marks.index(after) if after else len(marks)
        lost = [m for m in marks[i:j] if m not in found]
        free = [p for mine, p, fits in order[at[before] + 1 if before else 0:at[after] if after else len(order)] if fits and not mine]
        if len(lost) == len(free) == 1:
            out.append((lost[0], free[0]))
    return out


def _ours_unmarked(n, p):
    """Is a paragraph without a mark one the plugin wrote: the title and what is under it."""
    return p.style in ("Заглавие", "Подзаглавие", "Разстояние")


def _bare(text, kind, name):
    """A paragraph's text without its number (a heading's) or as the document keeps it."""
    return re.sub(r"^\s*\d[\d.]*\s+", "", text) if kind in ("h1", "h2") else text


def _typed_in(n, back, was, text):
    """{code: what was typed} when a paragraph is as it was, only an answer is written over its place; None when it is another."""
    was, out, at, codes = W.flat(n.words(was)), "", 0, []
    for m in TOKEN.finditer(was):
        code = m.group(3)
        if code not in n.questions or f"[{code}]" in text:
            continue
        if ("f", code) not in back.made:                        # it was not there
            out += re.escape(was[at:m.start()].rstrip())
        else:
            out += re.escape(was[at:m.start()]) + "(.+?)"
            codes.append(code)
        at = m.end()
    found = re.fullmatch(out + re.escape(was[at:]), W.flat(text)) if codes else None
    return dict(zip(codes, found.groups())) if found else None


def _own_text(n, text, was):
    """A paragraph read back as a text of notes.csv: its places as […] and {…}, the lead in bold as it was, no bullet."""
    text = text[len(W.BULLET):] if text.startswith(W.BULLET) else text
    text = re.sub(r"⟦=([^⟧]*)⟧", r"{\1}", text)
    text = re.sub(r"⟦([^⟧]*)⟧", r"[\1]", text).strip()
    text = re.sub(r"[ \t]+", " ", text.replace(W.NBSP, " "))
    for code in re.findall(r"(\[[^\[\]]+\])\.", n.words(was)):    # „… г.“ ends the sentence too: its full stop is not written
        if code in text and code + "." not in text:
            text = text.replace(code, code + ".", 1)
    lead = re.match(r"\*\*(.+?)\*\*", n.words(was))
    if lead and text.startswith(lead.group(1)):
        text = f"**{lead.group(1)}**" + text[len(lead.group(1)):]
    return text


def give_back(a, root, eik, model, source, read=None):
    """report.py --checked "Приложение … .docx" and --only notes --answers file.json: the answers — shown, and with --save kept for
    the client. → 0, or 1 when they wait for --save or something is not taken."""
    import report_log as LOG
    annual.gate(model, NAME)
    own = annual.load(root, eik)
    model["client"]["annual"] = own
    before = Notes(model)
    given = (read or (lambda n, path: from_word(n, W.read(path))))(before, source)
    file = os.path.basename(source)
    try:
        still_proposed(before, given)
        new = kept_in(own, before, given, a.by, file)
        after = with_values(new, model)
    finally:
        model["client"]["annual"] = own
    lines = [f"{file}: приложение за {before.year} г."]

    def tell(title, items):
        if items:
            lines.append(f"{title} ({len(items)}):")
            lines.extend("  " + x for x in items[:LISTED])
            lines.extend([f"  … още {len(items) - LISTED}"] if len(items) > LISTED else [])
    tell("Отговорено", given.said)
    tell("Потвърдено — оставено, както е предложено", [f"[{c}] {_Writer._short(v)}" for c, v in given.answers.items() if c in given.confirmed]
         + given.kept)
    tell("НЕ СЕ ВЗЕМА", given.refused)
    tell("Не е потвърдено — пита се отново", given.old)
    tell("Бележки в документа — прочетете ги", given.remarks)

    def figures(state):
        return [f"{after.called(t)}, „{text}“, {after.year - int(col) + 1}" for t, _, col, text in after.cells(state)]
    left = [_line(after, c) for _, mine in by_topic(after, [c for c in after.asked if after.answer(c)["state"] == OPEN]) for c in mine] + figures(OPEN)
    tell("Без отговор остават", left)
    more = [_line(after, c) for _, mine in by_topic(after, [c for c in after.asked if after.answer(c)["state"] == PROPOSED]) for c in mine]
    more += figures(PROPOSED) + [f"{after.called(t)}: нов ред „{r['text']}“" for t, r in after.new_rows()]
    more += [f"Вашият текст в {after.where(b['id'])} от предишна година" for b in after.old_texts()]
    tell("Предложено — още да се потвърди", more)
    odd = contradictions(after)
    tell("НЕ СЕ ВРЪЗВА — кое е вярното", [text for text, _ in odd])
    if given and a.save:
        lines.append(f"ЗАПИСАНО за клиента ({annual.save(root, eik, new)}). Приложението се прави отново с отговорите: --only notes")
    elif given:
        lines.append("НЕ Е ЗАПИСАНО: същата команда със --save записва отговорите за клиента")
    else:
        lines.append("Няма нови отговори" + (": приложението е готово" if after.ready() else ""))
    print("\n".join(lines))
    done = (not given or bool(a.save)) and not given.refused and not given.old
    changes = sorted([f"отговорен въпрос {c}" for c in given.answers] + [f"таблица {r['table']}: сметка {r['account']} на друг ред" for r in given.rules]
                     + [f"таблица {t}: въведена сума" for t in {t for t, _, _ in given.cells}]
                     + [f"собствен текст на {x.partition('|')[0]}" for x in given.texts] + ["добавен абзац"] * len(given.added)
                     + [f"отложено: {len(given.waiting or [])}"] * (given.waiting is not None))
    warnings = ([f"не е взето: {len(given.refused)}"] * bool(given.refused) + [f"предложението е друго: {len(given.old)}"] * bool(given.old)
                + [f"без отговор: {len(left)}"] * bool(left) + [f"не се връзва — {short}" for _, short in odd])
    if read is None:
        LOG.record(root, eik, LOG.returned_entry(model, "Приложение", file, done, changes, warnings))
    elif given and a.save or given.refused:                     # in the conversation: what was kept, or could not be
        LOG.record(root, eik, LOG.answers_entry(model, "Приложение", bool(given and a.save), changes, warnings))
    return 0 if done else 1
