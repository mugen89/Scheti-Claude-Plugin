#!/usr/bin/env python3
"""lookup — check counterparty numbers and take exchange rates from the official sources.

    python lookup.py ids BG123456789 IE1234567T 999999999999999-0001     # offline: format and check digit
    python lookup.py ids --documents pokupki.documents.json             # every partner of a documents file
    python lookup.py vat BG123456789 DE123456789                         # VIES, the EU's check (online)
    python lookup.py vat --documents prodazhbi.documents.json
    python lookup.py vat --table klienti.xlsx --vat-col F --name-col E --excel proverka.xlsx
    python lookup.py rate USD 07.12.2026 05.12.2026                      # БНБ's rate in force on each day (online)
    python lookup.py rate USD 03.03.2026 --source ecb                    # the ECB's own rate (when asked for)
    python lookup.py rate USD 07.12.2026:1250.00                         # … and 1250.00 USD in euro
    python lookup.py rate USD 07.12.2026:1150.48 --from-eur              # 1150.48 EUR in USD
    python lookup.py convert USD:1250.00:07.12.2026 --to GBP             # any currency into any other
    python lookup.py convert --table fakturi.xlsx --amount-col F --date-col C --currency-col E --excel v_evro.xlsx

--documents takes a documents JSON or a Счетоводство Плюс import .txt; --table
any table (xlsx, xls, csv, txt) with the partner's number in --vat-col (and
--eik-col where the VAT number is empty) and the name in --name-col. --excel
writes the result as a workbook for the accountant.

Rates are БНБ's tables, read from kik-info.com (one page per day: the table in
force on it), and every rate used is checked against the ECB's own (one request
per run to data-api.ecb.europa.eu); a rate that differs is refused. --source ecb
takes the ECB's rates instead, when the accountant asks for them.

convert turns amounts from one currency into another through these rates (to
the euro: the amount ÷ the rate; between two currencies: through the euro,
rounded once, to the cent). On a day without a table — a weekend, a holiday —
the last table published before it is in force. Before 2026 БНБ's tables are
in leva: an amount into BGN is converted by БНБ's own leva rate.

--json prints one JSON document instead of text. Only the number (VIES) or the
day (kik-info.com, the ECB) is sent; a 10-digit number without BG (an ЕГН or ЛНЧ — a person's
number) and the substitute numbers are never sent anywhere. Sources, limits and
what a result proves: references/online-checks.md.

Exit code: 0 when every number or day got an answer, 1 when some could not be
checked (no network, a service down, no rate), 2 for a usage error.
"""
from __future__ import annotations

import argparse
import csv
import datetime as _dt
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from decimal import Decimal, InvalidOperation

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scheti_engine as E  # noqa: E402

USER_AGENT = "Mozilla/5.0 (compatible; scheti-lookup)"   # generic: nothing about the user
TIMEOUT = 25                                             # seconds per request
# What a network that lets through only allowed sites (an office firewall, the Claude app's code
# environment) must allow for the checks — said whenever a site cannot be reached.
SITES_NEEDED = "kik-info.com и data-api.ecb.europa.eu (курсове), ec.europa.eu (VIES)"
SITE_TIMEOUT = {"ecb": 60}      # the ECB's data API took 10–15 s on 2026-12-14, once more than 25
RETRY_WAIT = 3                  # seconds before the one retry of a request that got no answer (2026-12-18: once 25 s
                                # without one from kik-info.com, the next request 0.1 s later answered)


def _utf8_stdout():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


class SourceError(Exception):
    """A source could not answer (network, refusal, a page not understood)."""


# ============================================================================
# 1. Numbers — offline: kind, format, check digit
# ============================================================================

# The part after the prefix (general-truths.md §6). VIES checks the rest.
EU_FORMATS = {
    "AT": r"U\d{8}",
    "BE": r"[01]\d{9}",
    "BG": r"\d{9,10}",
    "CY": r"\d{8}[A-Z]",
    "CZ": r"\d{8,10}",
    "DE": r"\d{9}",
    "DK": r"\d{8}",
    "EE": r"\d{9}",
    "EL": r"\d{9}",
    "ES": r"[A-Z0-9]\d{7}[A-Z0-9]",
    "FI": r"\d{8}",
    "FR": r"[0-9A-HJ-NP-Z]{2}\d{9}",
    "HR": r"\d{11}",
    "HU": r"\d{8}",
    "IE": r"\d{7}[A-W][A-IW]?|\d[A-Z]\d{5}[A-W]",
    "IT": r"\d{11}",
    "LT": r"\d{9}|\d{12}",
    "LU": r"\d{8}",
    "LV": r"\d{11}",
    "MT": r"\d{8}",
    "NL": r"\d{9}B\d{2}",
    "PL": r"\d{10}",
    "PT": r"\d{9}",
    "RO": r"[1-9]\d{1,9}",
    "SE": r"\d{12}",
    "SI": r"\d{8}",
    "SK": r"\d{10}",
    "XI": r"\d{9}|\d{12}|GD\d{3}|HA\d{3}",   # Northern Ireland, goods only — in VIES
}
# Outside the EU, though they look alike — not in VIES.
NON_EU_FORMATS = {
    "NO": r"\d{9}(MVA)?",
    "CHE": r"\d{9}(MWST|TVA|IVA)?",
    "GB": r"\d{9}|\d{12}|GD\d{3}|HA\d{3}",
}
# Numbers of other countries' own registers, as suppliers' programs give them: no country prefix, so the form tells.
FOREIGN_FORMS = (
    (r"\d{2}-\d{7}", "американски номер (EIN)"),
    (r"[0-9A-HJ-NPQRTUWXY]{2}\d{6}[0-9A-HJ-NPQRTUWXY]{10}", "китайски номер (18 знака)"),
    (r"\d{2}[A-Z]{5}\d{4}[A-Z][0-9A-Z]Z[0-9A-Z]", "индийски номер (GSTIN)"),
    (r"100\d{12}", "номер в ОАЕ (TRN, 15 цифри)"),
    (r"3\d{13}3", "номер в Саудитска Арабия (15 цифри)"),
    (r"\d{8}-\d{3}(-\d{2}-\d{2}-[0-9A-Z])?", "хонконгски номер (BR)"),
    (r"T?\d{13}", "японски номер (13 цифри)"),
)
NINES = "9" * 15
MAX_PARTNER_NUMBER = 20          # Kontr_IDZDDS: text, at most 20 characters
PROGRAM_NUMBER = "вземете номера, под който Счетоводство Плюс го води, от текущата справка „Асоциирани ИН по ЗДДС към подсметки“ (general-truths.md §4)"
NOT_BULGARIAN = f"не е верен български номер: сгрешен е или е на партньор от друга държава — тогава {PROGRAM_NUMBER}"
GROUP_WORDS = {"BG": "група България", "EU": "група ЕС", "outside": "група извън ЕС",
               "substitute": "заместващ номер"}


# Check digits — CounterpartyIds.cs of the web application (the diary comparison), line for line.
def valid_eik9(d):
    if len(d) != 9 or not d.isdigit():
        return False
    r = sum(int(d[i]) * (i + 1) for i in range(8)) % 11
    if r == 10:
        r = sum(int(d[i]) * (i + 3) for i in range(8)) % 11
        if r == 10:
            r = 0
    return r == int(d[8])


def valid_eik13(d):
    if len(d) != 13 or not d.isdigit():
        return False
    w1, w2 = (2, 7, 3, 5), (4, 9, 5, 7)
    r = sum(int(d[8 + i]) * w1[i] for i in range(4)) % 11
    if r == 10:
        r = sum(int(d[8 + i]) * w2[i] for i in range(4)) % 11
        if r == 10:
            r = 0
    return r == int(d[12])


def valid_egn(d):
    if len(d) != 10 or not d.isdigit():
        return False
    w = (2, 4, 8, 5, 10, 9, 7, 3, 6)
    r = sum(int(d[i]) * w[i] for i in range(9)) % 11
    if r == 10:
        r = 0
    return r == int(d[9])


def valid_lnch(d):
    if len(d) != 10 or not d.isdigit():
        return False
    w = (21, 19, 17, 13, 11, 9, 7, 3, 1)
    return sum(int(d[i]) * w[i] for i in range(9)) % 10 == int(d[9])


def _japanese(d):
    """A 13-digit Corporate Number: its first digit checks the other twelve."""
    return 9 - sum(int(ch) * (1 + i % 2) for i, ch in enumerate(reversed(d[1:]))) % 9 == int(d[0])


def foreign_form(text):
    """The kind of another country's own number, told by its form, or ""."""
    written = re.sub(r"\s", "", str(text or "")).upper()
    kind = next((k for form, k in FOREIGN_FORMS if re.fullmatch(form, written)), "")
    if kind.startswith("японски"):                                 # 13 digits are a Bulgarian branch too: the check digits tell
        digits = written.lstrip("T")
        branch = valid_eik9(digits[:9]) and valid_eik13(digits)
        return kind if _japanese(digits) and not (branch and written == digits) else ""
    return kind


def analyse(raw):
    """What a partner's number is. Returns a dict:
    input, key (upper-case letters and digits), group (BG / EU / outside / substitute /
    empty / unknown), kind, ok, problems, notes, vies (country, number) or None,
    vies_skip (why it is not sent), registry (the ЕИК to look up on the
    Bulgarian company sites) or None. Digits that are no valid Bulgarian number are
    "unknown": a mistake, or the own number of a partner abroad."""
    text = "" if raw is None else str(raw).strip()
    key = E.normalize_id(text) or ""
    res = {"input": text, "key": key, "group": "unknown", "kind": "", "ok": False,
           "problems": [], "notes": [], "vies": None, "vies_skip": "", "registry": None}
    p, n = res["problems"], res["notes"]

    if not key:
        res.update(group="empty", kind="няма номер")
        p.append("няма номер — Счетоводство Плюс разпознава контрагента по номера")
        res["vies_skip"] = "няма номер"
        return res

    if len(text) > MAX_PARTNER_NUMBER:
        p.append(f"{len(text)} знака — Счетоводство Плюс приема до {MAX_PARTNER_NUMBER} (Kontr_IDZDDS)")

    # The substitute number: fifteen nines + a suffix (general-truths.md §4).
    if key.startswith("9" * 9) and key.isalnum():
        res["group"] = "substitute"
        res["vies_skip"] = "заместващ номер — не се изпраща"
        if not key.startswith(NINES):
            res["kind"] = "заместващ номер?"
            p.append(f"започва с {len(key) - len(key.lstrip('9'))} деветки, а НАП използва 15")
            return res
        suffix = text[len(NINES):] if text.startswith(NINES) else key[len(NINES):]
        res["kind"] = "заместващ номер (15 деветки)"
        if not suffix:
            p.append("само деветки, без наставка — всички такива партньори ще попаднат в една подсметка; "
                     "вземете номера на партньора от текущата справка „Асоциирани ИН по ЗДДС към подсметки“ "
                     "(general-truths.md §4)")
        else:
            n.append(f"наставка „{suffix}“ — трябва да е същата във всеки импорт; проверете я в текущата справка "
                     f"„Асоциирани ИН по ЗДДС към подсметки“")
        res["ok"] = not p
        return res

    kind = foreign_form(text)
    if kind:
        res.update(group="outside", kind=kind, vies_skip="извън ЕС — VIES не го знае")
        p.append(f"номер от държавата на партньора — {PROGRAM_NUMBER}")
        return res

    prefix = key[:2] if key[:2].isalpha() else ""
    body = key[2:] if prefix else key

    # Bulgarian: BG + digits, or digits only (the engine's rule).
    if prefix in ("", "BG") and body.isdigit():
        res["group"] = "BG"
        if len(body) == 9:
            res["kind"] = "ДДС № (BG + ЕИК)" if prefix else "ЕИК"
            if not valid_eik9(body):
                p.append("грешна контролна цифра на ЕИК — номерът е сгрешен" if prefix else NOT_BULGARIAN)
            else:
                res["registry"] = body
                res["vies"] = ("BG", body)
                if not prefix:
                    n.append("ЕИК без BG: ако фирмата е регистрирана по ЗДДС, ДДС номерът е BG" + body)
        elif len(body) == 13:
            res["kind"] = "БУЛСТАТ на клон (13 цифри)"
            if not (valid_eik9(body[:9]) and valid_eik13(body)):
                p.append("грешна контролна цифра на 13-цифрения БУЛСТАТ — номерът е сгрешен" if prefix else NOT_BULGARIAN)
            else:
                res["registry"] = body[:9]
                res["vies"] = ("BG", body[:9])
                n.append(f"ДДС номерът на клона е този на фирмата: BG{body[:9]}")
        elif len(body) == 10:
            if valid_egn(body):
                res["kind"] = "ЕГН" if not prefix else "ДДС № на физическо лице (BG + ЕГН)"
            elif valid_lnch(body):
                res["kind"] = "ЛНЧ" if not prefix else "ДДС № на физическо лице (BG + ЛНЧ)"
            else:
                res["kind"] = "10 цифри (ЕГН или ЛНЧ)"
                p.append("грешна контролна цифра — не е валидно ЕГН или ЛНЧ" if prefix else NOT_BULGARIAN)
            if not p:
                if prefix:
                    res["vies"] = ("BG", body)
                    n.append("номер на физическо лице — проверявайте го само във VIES, никъде другаде")
                else:
                    res["vies_skip"] = "личен номер (ЕГН/ЛНЧ) — не се изпраща никъде"
                    n.append("личен номер — лични данни; за частно лице вижте „Физически лица“ (general-truths.md §5)")
        else:
            res["kind"] = f"{len(body)} цифри"
            p.append("български номер е 9 цифри (ЕИК), 13 (клон) или 10 (ЕГН/ЛНЧ)"
                     + ("" if prefix else f"; на партньор от друга държава — {PROGRAM_NUMBER}"))
        if p and not prefix:
            res.update(group="unknown", kind=f"{len(body)} цифри, не е български номер")
        if p and not res["vies_skip"]:
            res["vies_skip"] = "номерът не е верен — не се изпраща"
        res["ok"] = not p
        return res

    if not prefix:
        res["kind"] = "непознат"
        p.append("нито български номер, нито ДДС номер с префикс на държава")
        res["vies_skip"] = "непознат номер"
        return res

    country = prefix
    if country == "GR":
        p.append("Гърция е EL, не GR (general-truths.md §6)")
        country = "EL"
    # The EU small-enterprise scheme (since 2026): the number ends in „-EX“ (ЗДДС чл.168ж, ал.11; чл.114, ал.13–14).
    if country in EU_FORMATS and body.endswith("EX") and sum(ch.isdigit() for ch in body) >= 4:
        res.update(group="BG" if country == "BG" else "EU", kind="номер по режима за малки предприятия в ЕС (-EX)")
        n.append("не е ДДС номер: лицето прилага режима за малки предприятия и не начислява ДДС; "
                 "как се записва фактурата му — open-questions.md, т.2")
        res["vies_skip"] = "номер -EX — не е ДДС номер, не се изпраща"
        res["ok"] = not p
        return res
    if country in EU_FORMATS:
        res["group"] = "EU"
        res["kind"] = "ДДС номер в ЕС"
        if country == "XI":
            res["kind"] = "ДДС номер в Северна Ирландия (XI)"
            n.append("XI е за стоки; как се третира — open-questions.md, т.12")
        if country == "BE" and re.fullmatch(r"\d{9}", body):
            n.append("стар белгийски номер с 9 цифри — пред тях се добавя 0")
            body = "0" + body
        if not re.fullmatch(EU_FORMATS[country], body):
            p.append(f"не отговаря на формата за {country} (general-truths.md §6)")
            res["vies_skip"] = "грешен формат — не се изпраща"
        else:
            res["vies"] = (country, body)
        res["ok"] = not p
        return res

    if key.startswith("CHE"):
        res.update(group="outside", kind="швейцарски номер (CHE)")
        if not re.fullmatch(NON_EU_FORMATS["CHE"], key[3:]):
            p.append("CHE + 9 цифри (+ MWST/TVA/IVA)")
    elif country in NON_EU_FORMATS:
        res.update(group="outside", kind={"NO": "норвежки номер", "GB": "британски номер (GB)"}[country])
        if not re.fullmatch(NON_EU_FORMATS[country], body):
            p.append(f"не отговаря на формата за {country} (general-truths.md §6)")
    elif country == "EU":
        res.update(group="outside", kind="номер EU… (режим извън Съюза)")
        n.append("лице извън ЕС, регистрирано по режима извън Съюза (OSS) — не е в VIES")
    elif len(body) < 4 or not any(ch.isdigit() for ch in body):
        res["kind"] = "непознат"
        p.append("нито български номер, нито ДДС номер с префикс на държава")
        res["vies_skip"] = "непознат номер"
        return res
    else:
        res.update(group="outside", kind=f"префикс {country}")
        n.append("префиксът не е на държава от ЕС — извън ЕС ли е партньорът?")
    n.append(f"извън ЕС програмата често води партньора под друг номер — {PROGRAM_NUMBER}")
    res["vies_skip"] = "извън ЕС — VIES не го знае"
    res["ok"] = not p
    return res


# ============================================================================
# 2. Partners of a documents file
# ============================================================================

def gather(entries):
    """entries: (number, name, where[, numeric]) → (partners, collisions).

    A partner is one number (normalised: BG123456789 and bg 123456789 are one);
    rows without a number are one partner per name. partners, in first-seen
    order: {"number", "names", "count", "where", "numeric"}. collisions: one
    number under several names, one name under several numbers (or none)."""
    order, by_key = [], {}
    for entry in entries:
        number, name, where = entry[0], entry[1], entry[2]
        numeric = len(entry) > 3 and entry[3]
        number = "" if number is None else str(number).strip()
        name = re.sub(r"\s+", " ", str(name or "")).strip()
        key = E.normalize_id(number) or ""
        if not key:
            number = ""
            key = "\x00" + fold_name(name)
        if key not in by_key:
            by_key[key] = {"number": number, "names": [], "count": 0, "where": [], "numeric": False}
            order.append(key)
        p = by_key[key]
        p["count"] += 1
        p["numeric"] = p["numeric"] or bool(numeric)
        if where is not None and str(where) not in p["where"]:
            p["where"].append(str(where))
        if name and name not in p["names"]:
            p["names"].append(name)
    numbers_of_name = {}
    for key in order:
        for name in by_key[key]["names"]:
            numbers_of_name.setdefault(fold_name(name), []).append(key)
    collisions = []
    for key in order:
        if not key.startswith("\x00") and len(by_key[key]["names"]) > 1:
            collisions.append(f"номер {by_key[key]['number']} — с различни имена: " + "; ".join(by_key[key]["names"]))
    for folded, keys in numbers_of_name.items():
        if len(keys) > 1:
            name = next(n for k in keys for n in by_key[k]["names"] if fold_name(n) == folded)
            collisions.append(f"„{name}“ — с различни номера: " + ", ".join(by_key[k]["number"] or "(няма)" for k in keys))
    return [by_key[k] for k in order], collisions


def partners_of(path):
    """[(number, names, documents)] of a scheti-documents file — the counterparty
    of sales and purchases, the supplier of protocols — and the collisions."""
    found, collisions = _partners_of_documents(path)
    return [(p["number"], " / ".join(p["names"]), p["count"]) for p in found], collisions


def _partners_of_documents(path):
    with open(path, "rb") as f:
        raw = f.read()
    if raw.lstrip(b"\xef\xbb\xbf").startswith(b"Text Export To BMScety"):
        parsed = E.read_import_file(raw)
        return gather((d["header"]["id"], d["header"]["name"], f"док. {d['seq']} (№ {d['header']['number']})")
                      for d in parsed["documents"] if d["header"])
    try:
        data = json.loads(raw.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise E.InputError(f"{path}: нито документи (JSON), нито файл за импорт в Счетоводство Плюс ({e})")
    kind = data.get("kind")
    entries = []
    for i, doc in enumerate(data.get("documents") or []):
        party = (doc.get("supplier") if kind == "protocols" else doc.get("counterparty")) or {}
        rows = doc.get("source_rows") or []
        where = f"ред {rows[0]}" if len(rows) == 1 else (f"редове {rows[0]}–{rows[-1]}" if rows
                                                          else f"документ {i + 1}")
        entries.append((party.get("vat") or party.get("eik") or "", party.get("name") or "", where))
    return gather(entries)


def cell_number(v):
    """A table cell as the partner's number → (text, the cell was a number).
    A number cell has lost any leading zeros: 012345678 became 12345678."""
    if v is None:
        return "", False
    if isinstance(v, bool):
        return "", False
    if isinstance(v, int):
        return str(v), True
    if isinstance(v, float):
        return (str(int(v)) if v.is_integer() else repr(v)), True
    if isinstance(v, Decimal):
        return (str(int(v)) if v == v.to_integral_value() else str(v)), True
    if isinstance(v, (_dt.date, _dt.datetime)):
        return "", False
    return str(v).strip(), False


def partners_of_table(path, vat_col, eik_col=None, name_col=None, sheets=None, first_row=2, last_row=None):
    """The partners of any table: the number from vat_col, else from eik_col;
    the name from name_col. sheets: names or numbers (default: the first);
    the same columns on every sheet."""
    import tables
    cols = {}
    for what, letters in (("vat", vat_col), ("eik", eik_col), ("name", name_col)):
        if letters:
            i = tables.col_index(letters)
            if i is None:
                raise E.InputError(f"„{letters}“ не е буква на колона (A, B, … AA)")
            cols[what] = i
    try:
        all_sheets = tables.load(path)
    except tables.TableError as e:
        raise E.InputError(str(e))
    if sheets:
        picked = []
        for s in sheets:
            hit = [sh for i, sh in enumerate(all_sheets) if sh.name == s or str(i + 1) == str(s)]
            if not hit:
                raise E.InputError(f"няма лист „{s}“; листовете са: " + ", ".join(sh.name for sh in all_sheets))
            picked.extend(hit)
    else:
        picked = all_sheets[:1]
    many = len(picked) > 1
    entries = []
    for sh in picked:
        end = min(last_row or len(sh.rows), len(sh.rows))
        for r in range(max(1, first_row), end + 1):
            row = sh.rows[r - 1]

            def cell(what, row=row):
                i = cols.get(what)
                return row[i] if i is not None and i < len(row) else None
            number, numeric = cell_number(cell("vat"))
            if not E.normalize_id(number) and "eik" in cols:
                number, numeric = cell_number(cell("eik"))
            name = cell("name")
            name = "" if name is None else str(name).strip()
            if not E.normalize_id(number) and not name:
                continue
            entries.append((number, name, f"{sh.name}!{r}" if many else str(r), numeric))
    return gather(entries)


def fold_name(name):
    return re.sub(r"[\s\"'„“”«».,-]+", " ", name.upper()).strip()


# ============================================================================
# 3. HTTP — one request at a time
# ============================================================================

class Http:
    """GET/POST with a pause between requests to one site; the sleep and the
    transport can be replaced in tests."""

    def __init__(self, gap=1.0, sleep=time.sleep, clock=time.monotonic, transport=None):
        self.gap, self.sleep, self.clock = gap, sleep, clock
        self.transport = transport or self._urllib
        self._next = {}

    def request(self, site, url, body=None):
        """One request — asked once more after a pause when it gets no answer at all (no connection, the time ran
        out); an answer, an error page too, is final."""
        for attempt in range(2):
            wait = self._next.get(site, 0) - self.clock()
            if wait > 0:
                self.sleep(wait)
            try:
                return self.transport(url, body, SITE_TIMEOUT.get(site, TIMEOUT))
            except SourceError:
                if attempt:
                    raise
                self._next[site] = self.clock() + RETRY_WAIT
            finally:
                self._next[site] = max(self._next.get(site, 0), self.clock() + self.gap)

    @staticmethod
    def _urllib(url, body, timeout=TIMEOUT):
        headers = {"User-Agent": USER_AGENT, "Accept": "*/*"}
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=data, headers=headers, method="POST" if data else "GET")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.status, resp.read(4_000_000).decode("utf-8", errors="replace")
        except urllib.error.HTTPError as e:
            return e.code, e.read(1_000_000).decode("utf-8", errors="replace")
        except (urllib.error.URLError, OSError) as e:
            reason = getattr(e, "reason", e)
            host = urllib.parse.urlsplit(url).hostname or "сайта"
            raise SourceError(f"няма връзка с {host} ({reason}). Ако мрежата пуска само разрешени сайтове "
                              f"(например средата на Claude), трябва да се разрешат: {SITES_NEEDED}")


# ============================================================================
# 4. VIES — the EU's VAT number check (REST)
# ============================================================================

VIES = "https://ec.europa.eu/taxation_customs/vies/rest-api"
VIES_ERRORS = {   # the codes VIES returns (its test service shows each one)
    "INVALID_INPUT": "VIES не приема номера — грешна държава или формат",
    "INVALID_REQUESTER_INFO": "номерът на заявителя (--requester) не е приет",
    "SERVICE_UNAVAILABLE": "VIES не работи в момента",
    "MS_UNAVAILABLE": "системата на държавата не отговаря в момента",
    "TIMEOUT": "държавата не отговори навреме",
    "VAT_BLOCKED": "VIES отказва проверка на този номер",
    "IP_BLOCKED": "VIES блокира заявките от този компютър",
    "GLOBAL_MAX_CONCURRENT_REQ": "VIES е претоварен",
    "GLOBAL_MAX_CONCURRENT_REQ_TIME": "VIES е претоварен",
    "MS_MAX_CONCURRENT_REQ": "твърде много заявки към държавата наведнъж",
    "MS_MAX_CONCURRENT_REQ_TIME": "твърде много заявки към държавата наведнъж",
}
VIES_RETRY = {"SERVICE_UNAVAILABLE", "MS_UNAVAILABLE", "TIMEOUT", "GLOBAL_MAX_CONCURRENT_REQ",
              "GLOBAL_MAX_CONCURRENT_REQ_TIME", "MS_MAX_CONCURRENT_REQ", "MS_MAX_CONCURRENT_REQ_TIME"}
VIES_STOP = {"VAT_BLOCKED", "IP_BLOCKED"}
VIES_WAITS = (3, 10)              # seconds before the 2nd and the 3rd try


def _blank(v):
    v = (v or "").strip()
    return None if v in ("", "---") else re.sub(r"\s+", " ", v)


def parse_vies(status, text):
    """One VIES answer → {status: valid / invalid / error, code, name, address,
    checked (VIES's own time, UTC), consultation}. Both the GET (isValid,
    userError) and the POST (valid / actionSucceed + errorWrappers) shapes."""
    try:
        j = json.loads(text)
    except ValueError:
        return {"status": "error", "code": f"HTTP {status}", "detail": "отговорът не е JSON"}
    if isinstance(j, dict) and j.get("actionSucceed") is False:
        errs = j.get("errorWrappers") or [{}]
        code = (errs[0] or {}).get("error") or "UNKNOWN"
        return {"status": "error", "code": code}
    if not isinstance(j, dict) or ("isValid" not in j and "valid" not in j):
        return {"status": "error", "code": f"HTTP {status}", "detail": "непознат отговор"}
    user_error = j.get("userError")
    if user_error and user_error not in ("VALID", "INVALID"):
        return {"status": "error", "code": user_error}
    valid = j.get("isValid", j.get("valid"))
    return {"status": "valid" if valid else "invalid", "code": user_error or ("VALID" if valid else "INVALID"),
            "name": _blank(j.get("name")), "address": _blank(j.get("address")),
            "checked": j.get("requestDate"), "consultation": _blank(j.get("requestIdentifier"))}


def vies_check(http, country, number, requester=None):
    """VIES for one number — the published contract's POST /check-vat-number —
    with retries on 'busy / unavailable'. The requester (the client's own VAT
    number) makes VIES return a consultation number."""
    url, body = f"{VIES}/check-vat-number", {"countryCode": country, "vatNumber": number}
    if requester:
        body.update(requesterMemberStateCode=requester[0], requesterNumber=requester[1])
    result = None
    for attempt in range(len(VIES_WAITS) + 1):
        if attempt:
            http.sleep(VIES_WAITS[attempt - 1])
        status, text = http.request("vies", url, body)
        result = parse_vies(status, text)
        if result["status"] != "error" or result["code"] not in VIES_RETRY:
            break
    return result


def vies_status(http):
    """{country: availability} from VIES's check-status; {} when it cannot tell."""
    try:
        status, text = http.request("vies", f"{VIES}/check-status")
        j = json.loads(text)
        return {c.get("countryCode"): c.get("availability") for c in j.get("countries") or []}
    except (SourceError, ValueError, AttributeError):
        return {}


# ============================================================================
# 5. Exchange rates — БНБ's tables through kik-info.com, checked with the ECB
#    (since 01.01.2026 БНБ publishes the ECB's reference rates of the euro)
# ============================================================================

KIK_PAGE = "https://kik-info.com/spravochnik/currency-rates.php"
ECB_API = "https://data-api.ecb.europa.eu/service/data/EXR"
EURO_SINCE = _dt.date(2026, 1, 1)
LEVA_PER_EURO = Decimal("1.95583")      # fixed by law (ЗВЕРБ)
MAX_BACK = 14                           # days without a table: Christmas + a weekend + a moved holiday is six
# Units for one euro that say a table is the right way round (BnbFile.Doubt).
PER_EURO_RANGE = {"DKK": (Decimal("6.5"), Decimal("8.5")), "CZK": (Decimal(10), Decimal(100)),
                  "HUF": (Decimal(100), Decimal(2000)), "JPY": (Decimal(20), Decimal(1000))}
WEEKDAYS = ("понеделник", "вторник", "сряда", "четвъртък", "петък", "събота", "неделя")
SOURCES = ("kik", "ecb")


def kik_day_url(day):
    """kik-info.com's page of one day: the БНБ table in force on it — the day's
    own, or else the last one published before it. The page names the table's
    date in its title."""
    return f"{KIK_PAGE}?date={day:%d.%m.%Y}"


def ecb_url(start, end):
    """The ECB's daily reference rates of every currency against the euro over
    a span of days, as CSV (TIME_PERIOD, OBS_VALUE)."""
    return (f"{ECB_API}/D..EUR.SP00.A?startPeriod={start.isoformat()}&endPeriod={end.isoformat()}"
            f"&format=csvdata&detail=dataonly")


class Table:
    """One day's table: date, currency (EUR since 2026, BGN before), rows
    {code: (name, units, rate, reverse)} — rate: units for one euro (EUR) or
    leva for the units (BGN); reverse: the source's rounded inverse, never used
    to calculate."""

    def __init__(self, date, currency, rows):
        self.date, self.currency, self.rows = date, currency, rows

    def per_euro(self, code):
        _, units, rate, _ = self.rows[code]
        return rate if self.currency == "EUR" else LEVA_PER_EURO * units / rate

    def values(self):
        return {c: (u, r) for c, (_, u, r, _) in self.rows.items()}

    def to_json(self):
        return {"currency": self.currency,
                "rows": {c: [n, str(u), str(r), str(v)] for c, (n, u, r, v) in self.rows.items()}}

    @classmethod
    def from_json(cls, date, j):
        return cls(date, j["currency"], {c: (n, Decimal(u), Decimal(r), Decimal(v)) for c, (n, u, r, v) in j["rows"].items()})


def _clean(text):
    return re.sub(r"[\s​﻿]+", " ", text or "").strip()


def _num(text):
    try:
        d = Decimal(_clean(text).replace(" ", "").replace(",", "."))
        return d if d.is_finite() else None
    except InvalidOperation:
        return None


_KIK_DATE = re.compile(r"Валутни курсове за\s*(\d{1,2})\.(\d{1,2})\.(\d{4})")


def _row_cells(row, expand=False):
    """The cells of one <tr>, as text; with expand a header cell counts once for
    every column it spans."""
    out = []
    for attrs, inner in re.findall(r"<t[hd]\b([^>]*)>(.*?)</t[hd]>", row, flags=re.S | re.I):
        text = _clean(html.unescape(re.sub(r"<[^>]+>", " ", inner)))
        span = re.search(r"colspan\s*=\s*[\"']?(\d+)", attrs, re.I) if expand else None
        out.extend([text] * (int(span.group(1)) if span else 1))
    return out


def parse_kik(text):
    """kik-info.com's page of one day → the БНБ table it shows (its date is the
    page's). Anything not certainly understood raises: a wrong rate is worse
    than none."""
    body = text or ""

    def tag_text(tag):
        m = re.search(rf"<{tag}\b[^>]*>(.*?)</{tag}>", body, re.S | re.I)
        return _clean(html.unescape(re.sub(r"<[^>]+>", " ", m.group(1)))) if m else None

    title, heading = tag_text("title"), tag_text("h1")
    found = _KIK_DATE.search(title or "")
    if not found:
        raise SourceError("вместо таблицата с курсове kik-info.com върна друга страница"
                          + (f" („{title[:80]}“)" if title else ""))
    if heading is not None and _KIK_DATE.search(heading) and \
            _KIK_DATE.search(heading).groups() != found.groups():
        raise SourceError("заглавието и страницата на kik-info.com назовават различни дати")
    d, m, y = (int(x) for x in found.groups())
    try:
        date = _dt.date(y, m, d)
    except ValueError:
        raise SourceError("датата на таблицата в kik-info.com не се чете")
    grids = [g for g in re.findall(r"<table\b[^>]*>(.*?)</table>", body, flags=re.S | re.I) if "КОД" in g]
    if len(grids) != 1:
        raise SourceError("в страницата на kik-info.com няма таблица с курсове")
    rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", grids[0], flags=re.S | re.I)
    head = _row_cells(rows[0], expand=True) if rows else []
    col, currency = {}, None
    for i, label in enumerate(head):
        low = label.lower()
        if label == "КОД":
            col.setdefault("code", i)
        elif low.endswith("(eur)") or low.endswith("(bgn)"):
            col.setdefault("rate", i)
            currency = "EUR" if low.endswith("(eur)") else "BGN"
        elif low.startswith("обратен"):
            col.setdefault("reverse", i)
        elif "единиц" in low:
            col.setdefault("units", i)
    if set(col) != {"code", "rate", "reverse", "units"} or col["code"] < 1:
        raise SourceError("колоните на таблицата в kik-info.com не са познатите (код, курс, обратен курс, единици)")
    if (currency == "EUR") != (date >= EURO_SINCE):
        raise SourceError(f"таблица {'за едно евро' if currency == 'EUR' else 'в лева'} за {E.fmt_date(date)}")
    read = {}
    for row in rows[1:]:
        cells = _row_cells(row)
        if len(cells) != len(head):
            continue
        code = cells[col["code"]].upper()
        if not re.fullmatch(r"[A-Z]{3}", code) or code == "EUR":   # the leva tables list the euro itself
            continue
        if code in read:
            raise SourceError(f"{code} е два пъти в таблицата на kik-info.com")
        units, rate, reverse = (_num(cells[col[k]]) for k in ("units", "rate", "reverse"))
        if units == 0 or rate == 0:        # listed without a rate (the ruble since 2022: all zeros)
            continue
        if None in (units, rate, reverse) or units < 0 or units != units.to_integral_value() \
                or rate < 0 or reverse < 0:
            raise SourceError(f"курсът на {code} в kik-info.com не се чете")
        read[code] = (cells[col["code"] - 1], units, rate, reverse)
    table = Table(date, currency, read)
    doubt = _doubt(table)
    if doubt:
        raise SourceError(f"таблицата на kik-info.com не е в очаквания вид: {doubt}")
    return table


def _doubt(table):
    if len(table.rows) < 5:
        return "таблицата е празна"
    for code, (_, units, rate, reverse) in table.rows.items():
        if reverse > 0 and abs(rate * reverse / units - 1) > Decimal("0.02") + Decimal("0.000001") / reverse:
            return f"курсът и обратният курс на {code} не си съответстват"
    known = [c for c in table.rows if c in PER_EURO_RANGE]
    if not known or not all(PER_EURO_RANGE[c][0] <= table.per_euro(c) <= PER_EURO_RANGE[c][1] for c in known):
        return "курсовете не са за едно евро" if table.currency == "EUR" else "курсовете не са в лева за единици валута"
    return None


def parse_ecb(text):
    """The ECB's CSV (format=csvdata, detail=dataonly) → {date: {code: rate}},
    a rate being units of the currency for one euro."""
    lines = (text or "").lstrip("﻿").splitlines()
    reader = csv.DictReader(lines)
    if not {"CURRENCY", "CURRENCY_DENOM", "TIME_PERIOD", "OBS_VALUE"} <= set(reader.fieldnames or []):
        raise SourceError("отговорът на ЕЦБ не е в очаквания вид")
    out = {}
    for row in reader:
        if (row.get("CURRENCY_DENOM") or "").strip() != "EUR" or not (row.get("OBS_VALUE") or "").strip():
            continue
        code = (row.get("CURRENCY") or "").strip().upper()
        value = _num(row["OBS_VALUE"])
        try:
            day = _dt.date.fromisoformat((row.get("TIME_PERIOD") or "").strip())
        except ValueError:
            raise SourceError("дата в отговора на ЕЦБ не се чете")
        if value is None or value <= 0 or not re.fullmatch(r"[A-Z]{3}", code):
            raise SourceError("курс в отговора на ЕЦБ не се чете")
        out.setdefault(day, {})[code] = value
    return out


class Rates:
    """The rate in force on a day.

    source "kik" (the default): БНБ's table in force on the day as
    kik-info.com serves it — the day's own, or else the closest earlier one (a
    weekend: Friday's; a holiday: the working day's before; today before about
    17:00: yesterday's), the web application's rule and the office's
    (2026-12-11). Every rate used is checked against the ECB's own rate; one that
    differs is refused.

    source "ecb": the ECB's own rates — its last rate on or before the day —
    only when the accountant asks for them.

    An optional cache keeps kik-info.com's tables and which table each past day
    got; the ECB's rates are asked once per run, in one request."""

    def __init__(self, http, cache_dir=None, today=None, source="kik"):
        if source not in SOURCES:
            raise E.InputError(f"източник „{source}“ (позволени: {', '.join(SOURCES)})")
        self.http, self.source = http, source
        self.today = today or _dt.date.today()
        self.tables, self.asked = {}, {}         # table date → Table; asked day → its table's date
        self.failed = {}                          # day → why kik-info.com gave no table (asked once per run)
        self.requests = 0                         # to kik-info.com
        self.ecb_requests = 0
        self.stopped = None
        self.ecb, self.ecb_span, self.ecb_error = {}, None, None
        self.cache_path = os.path.join(cache_dir, "rate-tables.json") if cache_dir else None
        if self.cache_path and os.path.isfile(self.cache_path):
            try:
                with open(self.cache_path, encoding="utf-8") as f:
                    j = json.load(f)
                if j.get("source") == "kik-info.com":
                    tables = {_dt.date.fromisoformat(d): Table.from_json(_dt.date.fromisoformat(d), t)
                              for d, t in (j.get("tables") or {}).items()}
                    asked = {_dt.date.fromisoformat(d): _dt.date.fromisoformat(t)
                             for d, t in (j.get("in_force") or {}).items()}
                    if all(t in tables and t <= d for d, t in asked.items()):
                        self.tables, self.asked = tables, asked
            except (ValueError, KeyError, TypeError, AttributeError, InvalidOperation):
                self.tables, self.asked = {}, {}     # a damaged cache is ignored and rewritten

    # --- kik-info.com: БНБ's tables
    def _known(self, day):
        if day in self.tables:                   # a day's own table is in force on it
            return self.tables[day]
        if day in self.asked:
            return self.tables[self.asked[day]]
        for later, t in self.asked.items():      # nothing came out between t and a later asked day
            if t < day < later:
                return self.tables[t]
        return None

    def in_force(self, day):
        if day > self.today:
            raise SourceError(f"{E.fmt_date(day)} е в бъдещето — курс още няма")
        if self.source == "ecb":
            return self._ecb_table(day)
        known = self._known(day)
        if known:
            return known
        if self.stopped:
            raise SourceError(self.stopped)
        if day in self.failed:
            raise SourceError(self.failed[day])
        try:
            return self._fetch(day)
        except SourceError as e:
            if not self.stopped:
                self.failed[day] = str(e)
            raise

    def _fetch(self, day):
        self.requests += 1
        try:
            status, text = self.http.request("kik", kik_day_url(day))
        except SourceError as e:
            self.stopped = f"kik-info.com: {e}"
            raise SourceError(self.stopped)
        if status != 200:
            if status in (403, 429) or status >= 500:
                self.stopped = f"kik-info.com отказва заявките (грешка {status}) — опитайте по-късно" + (
                    f". Ако мрежата пуска само разрешени сайтове, трябва да се разрешат: {SITES_NEEDED}"
                    if status == 403 else "")
                raise SourceError(self.stopped)
            raise SourceError(f"kik-info.com отговори с грешка {status}")
        table = parse_kik(text)
        if table.date > day:
            raise SourceError(f"kik-info.com върна таблица от {E.fmt_date(table.date)} за {E.fmt_date(day)}")
        if (day - table.date).days > MAX_BACK:
            raise SourceError(f"няма таблица на БНБ за нито един от {MAX_BACK + 1} дни до {E.fmt_date(day)}")
        old = self.tables.get(table.date)
        if old is not None and old.values() != table.values():
            raise SourceError(f"kik-info.com показа два различни варианта на таблицата от {E.fmt_date(table.date)}")
        self.tables[table.date] = table
        self.asked[day] = table.date
        return table

    # --- the ECB
    def prepare(self, days):
        """Before a run: the tables of its days, newest first (a weekend's page
        names the Friday's table, so that day needs no request of its own), and
        one ECB request for the whole span. Problems surface later, day by day."""
        days = sorted({d for d in days if isinstance(d, _dt.date) and d <= self.today}, reverse=True)
        if not days:
            return
        if self.source == "kik":
            for day in days:
                if self.stopped:
                    break
                try:
                    self.in_force(day)
                except SourceError:
                    pass        # kept in failed / stopped
        try:   # the day's table can be MAX_BACK days older, and the ECB's last rate before it as much again
            self._ecb_cover(days[-1] - _dt.timedelta(days=2 * MAX_BACK), days[0])
        except SourceError:
            pass        # kept in ecb_error: each rate then says it was not checked

    def _ecb_cover(self, start, end):
        if self.ecb_span and self.ecb_span[0] <= start and end <= self.ecb_span[1]:
            return
        if self.ecb_error:
            raise SourceError(self.ecb_error)
        if self.ecb_span:
            start, end = min(start, self.ecb_span[0]), max(end, self.ecb_span[1])
        self.ecb_requests += 1
        try:
            status, text = self.http.request("ecb", ecb_url(start, end))
        except SourceError as e:
            self.ecb_error = f"ЕЦБ: {e}"
            raise SourceError(self.ecb_error)
        if status == 404:                          # the API's „no results“: a span without a rate
            data = {}
        elif status != 200:
            self.ecb_error = f"ЕЦБ отговори с грешка {status}"
            raise SourceError(self.ecb_error)
        else:
            try:
                data = parse_ecb(text)
            except SourceError as e:
                self.ecb_error = f"ЕЦБ: {e}"
                raise SourceError(self.ecb_error)
        for d, rows in data.items():
            self.ecb.setdefault(d, {}).update(rows)
        self.ecb_span = (start, end)

    def ecb_last(self, code, day):
        """The ECB's last rate of a currency on or before a day: (date, rate) or None."""
        self._ecb_cover(day - _dt.timedelta(days=MAX_BACK), day)
        for back in range(MAX_BACK + 1):
            d = day - _dt.timedelta(days=back)
            if code in self.ecb.get(d, {}):
                return d, self.ecb[d][code]
        return None

    def _ecb_table(self, day):
        self._ecb_cover(day - _dt.timedelta(days=MAX_BACK), day)
        for back in range(MAX_BACK + 1):
            d = day - _dt.timedelta(days=back)
            if self.ecb.get(d):
                return Table(d, "EUR", {c: (c, Decimal(1), r, (1 / r).quantize(Decimal("0.000001")))
                                        for c, r in self.ecb[d].items()})
        raise SourceError(f"ЕЦБ няма курс за нито един от {MAX_BACK + 1} дни до {E.fmt_date(day)}")

    def verify(self, table, code, day):
        """A БНБ rate against the ECB's: {"ecb_check": да / не / …, "notes": […]}.
        A rate that differs raises — it is not used."""
        if self.source == "ecb":
            return {"ecb_check": "източникът е ЕЦБ", "notes": []}
        if table.currency != "EUR":       # before 2026: БНБ's own leva rates, nothing to check them with
            return {"ecb_check": "не", "notes": []}
        rate = table.rows[code][2]
        try:
            self._ecb_cover(table.date - _dt.timedelta(days=MAX_BACK), day)
            last = self.ecb_last(code, table.date)
        except SourceError as e:
            return {"ecb_check": "не", "notes": [f"не е сверен с ЕЦБ — {e}"]}
        if last is None:
            return {"ecb_check": "не", "notes": [f"ЕЦБ не публикува курс за {code} — не е сверен"]}
        ecb_day, ecb_rate = last
        if ecb_rate != rate:
            raise SourceError(f"курсът на {code} от kik-info.com за {E.fmt_date(table.date)} ({rate}) не е като на "
                              f"ЕЦБ ({ecb_rate}, {E.fmt_date(ecb_day)}) — не е използван; проверете ръчно")
        notes = []
        own = self.ecb.get(day, {}).get(code) if day != table.date else None
        if own is not None and own != rate:
            if day == self.today:
                notes.append(f"ЕЦБ вече публикува курс за днес ({own}); днешната таблица на БНБ още не се вижда "
                             f"в kik-info.com — ползвана е последната, от {E.fmt_date(table.date)}")
            else:
                notes.append(f"ЕЦБ има курс и за самия {E.fmt_date(day)}: {own} — по правилото на офиса (в празник — "
                             f"последната таблица на БНБ) се ползва този от {E.fmt_date(table.date)}")
        return {"ecb_check": "да", "notes": notes}

    # --- texts
    def source_text(self, table):
        if self.source == "ecb":
            return "ЕЦБ (data-api.ecb.europa.eu) — по искане на счетоводителя"
        return "БНБ (през kik-info.com)" + (" — референтният курс на ЕЦБ" if table.currency == "EUR" else "")

    def no_table_note(self, day, table_date):
        if self.source == "ecb":
            return f"на {E.fmt_date(day)} ЕЦБ няма курс — ползва се последният, от {E.fmt_date(table_date)}"
        return (f"на {E.fmt_date(day)} таблица няма — {why_no_table(day, self.today)}; "
                f"в сила е тази от {E.fmt_date(table_date)}")

    def requests_text(self):
        parts = []
        if self.requests:
            parts.append(f"към kik-info.com: {self.requests}")
        if self.ecb_requests:
            parts.append(f"към ЕЦБ: {self.ecb_requests}")
        return ("заявки " + ", ".join(parts)) if parts else ""

    def save(self):
        if not self.cache_path or self.source != "kik":
            return
        # Which table a day got is kept once final: a past day, or a day that had its own table.
        final = {d: t for d, t in self.asked.items() if d < self.today or d == t}
        os.makedirs(os.path.dirname(self.cache_path) or ".", exist_ok=True)
        tmp = self.cache_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"source": "kik-info.com",
                       "tables": {d.isoformat(): self.tables[d].to_json() for d in sorted(self.tables)},
                       "in_force": {d.isoformat(): final[d].isoformat() for d in sorted(final)}},
                      f, ensure_ascii=False, indent=1)
        os.replace(tmp, self.cache_path)


class TableRates:
    """Rates the accountant gives in a table (П-17), for when kik-info.com and the ECB cannot be reached — in
    Claude's environment until the organization allows them. One currency; each row a date and the rate: units of
    the currency for one euro, as БНБ and the ECB publish it. A day without a row gets the last earlier one (a
    weekend, a holiday — as БНБ's tables), never more than MAX_BACK days back. Answers like Rates, so that `rate`,
    `convert` and the bank in a currency take it the same way.

    The table is checked before it is used: a date given twice with two rates, a rate that is no number above zero,
    one that differs by more than 3% from the one before it (a mistyped digit, a rate the other way round) — each
    stops the work. The checks cannot tell a right rate from a wrong one that looks right: where it came from is said
    in every answer, and the rates go into the review."""

    source = "table"
    JUMP = Decimal("0.03")

    def __init__(self, path, code, today=None):
        import tables
        self.file, self.code, self.today = os.path.basename(path), code, today or _dt.date.today()
        self.requests = self.ecb_requests = 0
        self.rates, self.rows = {}, {}
        try:
            sheets = tables.load(path)
        except tables.TableError as e:
            raise E.InputError(f"{self.file}: {e}")
        problems = []
        for sh in sheets:
            for i, row in enumerate(sh.rows, start=1):
                cells = [v for v in row if v not in (None, "")]
                day = next((d for d in map(_table_day, cells) if d), None)
                if day is None:
                    continue
                codes = {c for v in cells if isinstance(v, str) for c in re.findall(r"\b[A-Z]{3}\b", v.upper())} - {"EUR"}
                if codes and code not in codes:
                    continue                                   # a row of another currency
                numbers = [n for n in (_cell_amount(v) if not _table_day(v) else None for v in cells) if n is not None]
                if len(numbers) != 1 or numbers[0] <= 0:
                    problems.append(f"ред {i}: {E.fmt_date(day)} — " + ("няма курс" if not numbers else
                                    "курсът не е число над нула" if len(numbers) == 1 else
                                    f"повече от едно число ({', '.join(map(str, numbers))}) — кое е курсът?"))
                    continue
                if day in self.rates and self.rates[day] != numbers[0]:
                    problems.append(f"ред {i}: {E.fmt_date(day)} е и на ред {self.rows[day]} с друг курс")
                    continue
                self.rates[day], self.rows[day] = numbers[0], i
        if not self.rates and not problems:
            problems.append(f"няма редове с дата и курс за {code}")
        before = None
        for day in sorted(self.rates):
            if before and abs(self.rates[day] - self.rates[before]) > self.rates[before] * self.JUMP:
                problems.append(f"{E.fmt_date(day)}: {self.rates[day]} е с над 3% различен от {self.rates[before]} "
                                f"({E.fmt_date(before)}) — сбъркан курс или обратен (евро за единица вместо единици за евро)?")
            before = day
        low, high = PER_EURO_RANGE.get(code, (None, None))
        wrong = [d for d, r in self.rates.items() if low is not None and not low <= r <= high]
        if wrong:
            problems.append(f"курсът на {code} за {E.fmt_date(wrong[0])} ({self.rates[wrong[0]]}) не е колко {code} за едно "
                            "евро — обърнат ли е?")
        if problems:
            raise E.InputError(f"таблицата с курсове {self.file}: " + "; ".join(problems[:6])
                               + (f" … и още {len(problems) - 6}" if len(problems) > 6 else ""))

    def prepare(self, days):
        pass

    def in_force(self, day):
        if day > self.today:
            raise SourceError(f"{E.fmt_date(day)} е в бъдещето — курс още няма")
        for back in range(MAX_BACK + 1):
            d = day - _dt.timedelta(days=back)
            if d in self.rates:
                r = self.rates[d]
                return Table(d, "EUR", {self.code: (self.code, Decimal(1), r, (1 / r).quantize(Decimal("0.000001")))})
        raise SourceError(f"в таблицата {self.file} няма курс на {self.code} за {E.fmt_date(day)} "
                          f"(нито за {MAX_BACK} дни преди това)")

    def verify(self, table, code, day):
        return {"ecb_check": "таблица", "notes": []}

    def source_text(self, table):
        return f"таблицата {self.file}, ред {self.rows[table.date]} (дадена от счетоводителя, не е сверена с ЕЦБ)"

    def no_table_note(self, day, table_date):
        return f"на {E.fmt_date(day)} в таблицата няма курс — ползва се последният преди това, от {E.fmt_date(table_date)}"

    def requests_text(self):
        return ""

    def save(self):
        pass


def _table_day(v):
    """A date in a cell of a rates table, or None — a number is a rate here, never an Excel date."""
    if isinstance(v, (_dt.date, _dt.datetime)):
        return v.date() if isinstance(v, _dt.datetime) else v
    if not isinstance(v, str) or not re.search(r"\d{1,4}[./-]\d{1,2}[./-]\d{1,4}", v):
        return None
    try:
        return E.to_date(v.strip(), "дата")
    except E.InputError:
        return None


def rates_source(args, http=None, today=None, code=None):
    """The rates of a command: the accountant's table (--rates), else the sites (--source)."""
    if getattr(args, "rates", None):
        if not code:
            raise E.InputError("--rates: таблицата е за една валута — кажете коя")
        return TableRates(args.rates, code, today)
    return Rates(http or Http(), args.cache, today, source=args.source)


def why_no_table(day, today):
    if day == today:
        return "днешната таблица още не е публикувана (БНБ я публикува около 17:00)"
    if day.weekday() >= 5:
        return f"{WEEKDAYS[day.weekday()]} — БНБ не публикува"
    return "неработен ден в България — БНБ не публикува"


def rate_for(rates, code, day, amount=None, from_eur=False):
    """One answer of `rate`: the table, the rate, the converted amount."""
    res = {"day": day.isoformat(), "currency": code, "status": "ok", "notes": []}
    if code == "EUR":
        res.update(per_euro="1", source="евро — без курс")
        per_euro = Decimal(1)
    elif code == "BGN":
        res.update(per_euro=str(LEVA_PER_EURO), source="фиксиран курс 1,95583 (ЗВЕРБ) — без таблица")
        per_euro = LEVA_PER_EURO
    else:
        table = rates.in_force(day)
        if code not in table.rows:
            raise SourceError(f"{code} няма в таблицата от {E.fmt_date(table.date)}")
        name, units, rate, reverse = table.rows[code]
        per_euro = table.per_euro(code)
        check = rates.verify(table, code, day)
        res.update(name=name, table_date=table.date.isoformat(), table_currency=table.currency,
                   per_euro=str(per_euro if table.currency == "EUR" else per_euro.quantize(Decimal("0.000001"))),
                   source=rates.source_text(table), ecb_check=check["ecb_check"])
        if table.currency == "BGN":
            res.update(leva_for_units=str(rate), units=str(units))
            res["notes"].append(f"таблица в лева (преди 2026 г.): {rate} лв. за {units} {code}; "
                                f"за едно евро — през 1,95583")
        if table.date != day:
            res["notes"].append(rates.no_table_note(day, table.date))
        res["notes"].extend(check["notes"])
    if amount is not None:
        if from_eur:
            res.update(amount_eur=str(amount), amount=str(E.round2(amount * per_euro)))
        else:
            res.update(amount=str(amount), amount_eur=str(E.round2(amount / per_euro)))
            if code not in ("EUR", "BGN") and res.get("table_currency") == "BGN":
                res["amount_bgn"] = str(E.round2(amount * Decimal(res["leva_for_units"]) / Decimal(res["units"])))
    return res


CURRENCY_WORDS = {"ЛВ": "BGN", "ЛВ.": "BGN", "ЛЕВА": "BGN", "ЛЕВ": "BGN", "BGL": "BGN", "ЕВРО": "EUR", "€": "EUR",
                  "EURO": "EUR", "$": "USD", "ДОЛАР": "USD", "ДОЛАРА": "USD", "£": "GBP", "CHF.": "CHF"}


def currency_code(text):
    s = str(text or "").strip().upper()
    s = CURRENCY_WORDS.get(s, s)
    if not re.fullmatch(r"[A-Z]{3}", s):
        raise E.InputError(f"„{text}“ не е код на валута (три латински букви, например USD)")
    return s


def _leg(rates, code, day):
    """(units of the currency for one euro — exact, what was used) on that day."""
    if code == "EUR":
        return Decimal(1), {"source": "евро"}
    if code == "BGN":
        return LEVA_PER_EURO, {"source": "фиксиран курс 1,95583 (ЗВЕРБ)"}
    table = rates.in_force(day)
    if code not in table.rows:
        raise SourceError(f"{code} няма в таблицата от {E.fmt_date(table.date)}")
    _name, units, rate, _rev = table.rows[code]
    check = rates.verify(table, code, day)
    info = {"source": rates.source_text(table), "table_date": table.date, "table_currency": table.currency,
            "units": units, "rate": rate, "ecb_check": check["ecb_check"], "notes": []}
    if table.date != day:
        info["notes"].append(rates.no_table_note(day, table.date))
    info["notes"].extend(check["notes"])
    return table.per_euro(code), info


def convert_amount(rates, amount, src, dst, day):
    """One conversion: {result, rate_src, rate_dst (units for one euro), table_date, notes}."""
    out = {"amount": amount, "from": src, "to": dst, "day": day, "notes": []}
    if src == dst:
        out.update(result=E.round2(amount), rate_src=Decimal(1), rate_dst=Decimal(1))
        return out
    pe_src, a = _leg(rates, src, day)
    pe_dst, b = _leg(rates, dst, day)
    for info in (a, b):
        for note in info.get("notes", []):
            if note not in out["notes"]:
                out["notes"].append(note)
    out["table_date"] = a.get("table_date") or b.get("table_date")
    checks = [i["ecb_check"] for i in (a, b) if "ecb_check" in i]
    if checks:
        out["ecb_check"] = "да" if all(c == "да" for c in checks) else checks[0] if len(set(checks)) == 1 else "не"
        out["source"] = (a if "ecb_check" in a else b)["source"]
    out.update(rate_src=pe_src, rate_dst=pe_dst)
    if dst == "BGN" and a.get("table_currency") == "BGN":
        out["result"] = E.round2(amount * a["rate"] / a["units"])
        out["notes"].append(f"преди 2026 г.: по курса на БНБ в лева — {a['rate']} лв. за {a['units']} {src}")
    elif src == "BGN" and b.get("table_currency") == "BGN":
        out["result"] = E.round2(amount * b["units"] / b["rate"])
        out["notes"].append(f"преди 2026 г.: по курса на БНБ в лева — {b['rate']} лв. за {b['units']} {dst}")
    elif "BGN" in (src, dst) and rates.source == "ecb" and day < EURO_SINCE:
        out["result"] = E.round2(amount * pe_dst / pe_src)
        out["notes"].append("преди 2026 г.: през курса на ЕЦБ и 1,95583, не по таблицата на БНБ в лева")
    else:
        out["result"] = E.round2(amount * pe_dst / pe_src)
    return out


def _cell_amount(v):
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, Decimal)):
        return Decimal(v)
    if isinstance(v, float):
        return Decimal(repr(v))
    return E.parse_amount(str(v).strip()) if str(v).strip() else None


def _cell_day(v):
    if isinstance(v, _dt.datetime):
        return v.date()
    if isinstance(v, _dt.date):
        return v
    if v is None or str(v).strip() == "":
        return None
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return _dt.date(1899, 12, 30) + _dt.timedelta(days=int(v))
    return E.to_date(str(v).strip(), "дата")


def table_items(args):
    """(sheet, [(row, amount, currency, day, problem)]) from --table."""
    import tables
    try:
        sheets = tables.load(args.table)
    except tables.TableError as e:
        raise E.InputError(str(e))
    if args.sheet:
        hit = [s for i, s in enumerate(sheets) if s.name == args.sheet or str(i + 1) == str(args.sheet)]
        if not hit:
            raise E.InputError(f"няма лист „{args.sheet}“; листовете са: " + ", ".join(s.name for s in sheets))
        sh = hit[0]
    else:
        sh = sheets[0]

    def col(letters, what):
        i = tables.col_index(letters)
        if i is None:
            raise E.InputError(f"{what}: „{letters}“ не е буква на колона")
        return i
    ia, idate = col(args.amount_col, "--amount-col"), col(args.date_col, "--date-col")
    icur = col(args.currency_col, "--currency-col") if args.currency_col else None
    items = []
    last = min(args.last_row or len(sh.rows), len(sh.rows))
    for r in range(max(1, args.first_row), last + 1):
        row = sh.rows[r - 1]

        def cell(i, row=row):
            return row[i] if i is not None and i < len(row) else None
        problem, amount, code, day = None, None, None, None
        try:
            amount = _cell_amount(cell(ia))
        except E.InputError:
            problem = f"сумата „{cell(ia)}“ не е число"
        if amount is None and problem is None:
            continue                       # a row without an amount: not a document row
        try:
            code = currency_code(cell(icur) if icur is not None else args.currency)
        except E.InputError as e:
            problem = problem or ("няма валута" if not str(cell(icur) or "").strip() else str(e))
        try:
            day = _cell_day(cell(idate))
            if day is None:
                problem = problem or "няма дата"
        except E.InputError:
            problem = problem or f"датата „{cell(idate)}“ не се разчита"
        items.append((r, amount, code, day, problem))
    return sh, items


def write_convert_excel(path, sh, results, args, dst):
    import xlsx_writer as X
    wb = X.Workbook()
    head = wb.style(bold=True, fill="D9E1F2", wrap=True, valign="top", border_bottom=True)
    money = wb.style(num_fmt="#,##0.00", fill="E2EFDA")
    rate = wb.style(num_fmt="0.0000######")
    bad, note = wb.style(fill="FFC7CE", wrap=True), wb.style(wrap=True, color="595959")
    wrap, bold = wb.style(wrap=True, valign="top"), wb.style(bold=True)
    ws = wb.add_sheet("Превалутиране")
    width = max((len(r) for r in sh.rows), default=0)
    c0 = width + 1
    titles = [f"Сума в {dst}", "Курс на валутата (за 1 евро)", f"Курс на {dst} (за 1 евро)" if dst != "EUR" else None,
              "Таблица от", "Бележка"]
    titles = [x for x in titles if x]
    title_row = max(1, args.first_row - 1)
    fills = {}
    for r, values in enumerate(sh.rows, start=1):
        for c, v in enumerate(values, start=1):
            if v is None:
                continue
            if isinstance(v, (_dt.date, _dt.datetime)):
                key = isinstance(v, _dt.datetime)
                fills.setdefault(key, wb.style(num_fmt="dd.mm.yyyy hh:mm" if key else "dd.mm.yyyy"))
                ws.set(r, c, v, fills[key])
            else:
                ws.set(r, c, v)
    for i, t_ in enumerate(titles):
        ws.set(title_row, c0 + i, t_, head)
    for res in results:
        r = res["row"]
        if res["status"] != "ok":
            ws.set(r, c0, None, bad)
            ws.set(r, c0 + len(titles) - 1, res["detail"], bad)
            continue
        values = [res["result"], res["rate_src"]] + ([res["rate_dst"]] if dst != "EUR" else []) \
            + [res.get("table_date"), "; ".join(res["notes"])]
        styles = [money, rate] + ([rate] if dst != "EUR" else []) + [None, note]
        for i, (v, s) in enumerate(zip(values, styles)):
            ws.set(r, c0 + i, v, s)
    ws.widths.update({c0: 14, c0 + 1: 14, c0 + len(titles) - 2: 14, c0 + len(titles) - 1: 50})
    if dst != "EUR":
        ws.widths[c0 + 2] = 14
    ws.auto_width(minimum=4, maximum=40, cols=range(1, c0))
    ws.freeze = X.ref(title_row + 1, 1)
    wn = wb.add_sheet("Бележки")
    ok = sum(1 for r in results if r["status"] == "ok")
    for k, v in (("Източник", f"{os.path.basename(args.table)} · лист „{sh.name}“ · сума {args.amount_col}, "
                              f"дата {args.date_col}, валута " + (args.currency_col or args.currency or "")),
                 ("Превалутирани", f"{ok} от {len(results)} реда в {dst}"),
                 ("Курсове", _rates_source_text(getattr(args, "source", "kik"))),
                 ("Ден без таблица", "събота, неделя, празник или днес преди около 17:00 — в сила е последната "
                                     "публикувана таблица (решено от офиса, 11.12.2026)."),
                 ("Сметнато", "към евро: сумата ÷ курса; между две валути — през еврото: сума × курс на новата ÷ "
                              "курс на старата; закръглено веднъж, до цент."),
                 ("Направено", _dt.datetime.now().strftime("%d.%m.%Y %H:%M") + f" · плъгин scheti {E.plugin_version()}")):
        wn.append([k, v], styles=[bold, wrap])
    wn.widths.update({1: 18, 2: 100})
    wb.save(path)
    return path


def _rates_source_text(source):
    if source == "ecb":
        return ("ЕЦБ (data-api.ecb.europa.eu) — по искане на счетоводителя: колко единици валута за 1 евро. На "
                "български празник ЕЦБ има собствен курс, а таблицата на БНБ е от предходния работен ден. Лев — "
                "фиксираният курс 1,95583.")
    return ("Таблиците на БНБ (през kik-info.com), всеки курс сверен с ЕЦБ (data-api.ecb.europa.eu) — от 2026 г. "
            "референтните курсове на ЕЦБ: колко единици валута за 1 евро; до 2025 г. — таблиците на БНБ в лева, "
            "без сверяване. Лев — фиксираният курс 1,95583.")


def cmd_convert(args, http=None, today=None):
    dst = currency_code(args.to)
    given = {currency_code(args.currency)} if getattr(args, "currency", None) else set()
    given |= {currency_code(t.split(":")[0]) for t in args.items if ":" in t}
    rates = rates_source(args, http, today, next(iter(given - {dst, "EUR", "BGN"}), None) if args.rates else None)
    sh, items = None, []
    if args.table:
        if not (args.amount_col and args.date_col and (args.currency_col or args.currency)):
            raise E.InputError("--table иска --amount-col, --date-col и --currency-col (или --currency за всички)")
        sh, items = table_items(args)
    for n, text in enumerate(args.items, start=1):
        parts = text.split(":")
        if len(parts) != 3:
            raise E.InputError(f"„{text}“ — пишете ВАЛУТА:СУМА:ДАТА, например USD:1250.00:07.12.2026")
        items.append((f"#{n}", E.to_decimal(parts[1], "сума"), currency_code(parts[0]), E.to_date(parts[2], "дата"),
                      None))
    rates.prepare([day for _r, _a, code, day, problem in items
                   if not problem and code and code != dst and not {code, dst} <= {"EUR", "BGN"}])
    results, failed = [], 0
    for row, amount, code, day, problem in items:
        res = {"row": row, "amount": amount, "from": code, "to": dst, "day": day}
        if problem:
            res.update(status="error", detail=problem)
        else:
            try:
                res.update(convert_amount(rates, amount, code, dst, day), status="ok")
            except SourceError as e:
                res.update(status="error", detail=str(e))
        failed += res["status"] != "ok"
        results.append(res)
    rates.save()
    if args.excel and sh is not None:
        try:
            write_convert_excel(args.excel, sh, results, args, dst)
            print(f"Резултатът е записан в Excel: {os.path.abspath(args.excel)}", file=sys.stderr)
        except PermissionError:
            print(f"Excel файлът не е записан: {args.excel} е отворен — затворете го и пуснете пак.", file=sys.stderr)

    def fmt(r):
        return {k: (E.fmt_date(v) if isinstance(v, _dt.date) else str(v) if isinstance(v, Decimal) else v)
                for k, v in r.items()}
    if args.json:
        print(json.dumps({"command": "convert", "to": dst, "source": rates.source, "results": [fmt(r) for r in results],
                          "requests": rates.requests, "ecb_requests": rates.ecb_requests},
                         ensure_ascii=False, indent=1, default=str))
    else:
        shown = results if len(results) <= 30 else results[:30]
        for r in shown:
            where = f"ред {r['row']}" if isinstance(r["row"], int) else r["row"]
            if r["status"] != "ok":
                print(f"??  {where}: {r['detail']}")
                continue
            table = f", таблица от {E.fmt_date(r['table_date'])}" if r.get("table_date") else ""
            checked = ", сверен с ЕЦБ" if r.get("ecb_check") == "да" else ""
            print(f"OK  {where}: {E.money(r['amount'])} {r['from']} ({E.fmt_date(r['day'])}) = "
                  f"{E.money(r['result'])} {dst}{table}{checked}")
            for note in r["notes"]:
                print(f"     {note}")
        if len(results) > len(shown):
            print(f"… и още {len(results) - len(shown)} реда (всички — в Excel или с --json)")
        total = {}
        for r in results:
            if r["status"] == "ok":
                total[r["from"]] = total.get(r["from"], (Decimal(0), Decimal(0)))
                total[r["from"]] = (total[r["from"]][0] + r["amount"], total[r["from"]][1] + r["result"])
        for code, (a, b) in sorted(total.items()):
            print(f"Общо {code}: {E.money(a)} → {E.money(b)} {dst}")
        print(f"{len(results)} реда: превалутирани {len(results) - failed}, без курс или с проблем {failed}"
              + (f"; {rates.requests_text()}" if rates.requests_text() else ""))
    return 1 if failed else 0


# ============================================================================
# 6. Commands
# ============================================================================

def _numbers(args):
    partners, collisions = [], []
    if getattr(args, "documents", None):
        partners, collisions = _partners_of_documents(args.documents)
    elif getattr(args, "table", None):
        if not args.vat_col:
            raise E.InputError("--table иска --vat-col (колоната с номера; --eik-col за ЕИК, когато ДДС № липсва)")
        partners, collisions = partners_of_table(args.table, args.vat_col, args.eik_col, args.name_col,
                                                 args.sheet, args.first_row, args.last_row)
    extra, _ = gather((n, "", None) for n in args.numbers)
    return partners + extra, collisions


def _analysed(p):
    a = analyse(p["number"])
    a.update(name=" / ".join(p["names"]), documents=p["count"], where=p["where"])
    if p.get("numeric") and a["group"] in ("BG", "unknown") and len(E.extract_digits(p["number"])) < 9:
        a["notes"].append("в таблицата клетката е число — водещите нули може да са изгубени")
    return a


def cmd_ids(args):
    items, collisions = _numbers(args)
    results = [_analysed(p) for p in items]
    if args.excel:
        _excel_or_say(args.excel, results, collisions, vies=False, source=_source_text(args))
    if args.json:
        print(json.dumps({"command": "ids", "results": results, "collisions": collisions}, ensure_ascii=False, indent=1))
    else:
        for a in results:
            _print_id(a)
        for c in collisions:
            print(f"ВНИМАНИЕ: {c}")
        bad = sum(1 for a in results if not a["ok"])
        print(f"{len(results)} номера: {len(results) - bad} без забележки, {bad} с проблем"
              + (f"; {len(collisions)} разминавания номер/име" if collisions else ""))
    return 0


def _print_id(a):
    head = f"{a['input'] or '(няма)'}" + (f"  „{a['name']}“" if a.get("name") else "") \
        + (f"  ({_where_text(a)})" if a.get("where") else f"  ({a['documents']} док.)" if a.get("documents") else "")
    group = GROUP_WORDS.get(a["group"])
    print(f"{'OK ' if a['ok'] else '!! '} {head}")
    print(f"     {a['kind']}" + (f" · {group}" if group else ""))
    for p in a["problems"]:
        print(f"     проблем: {p}")
    for n in a["notes"]:
        print(f"     {n}")


def _requester(text):
    if not text:
        return None
    a = analyse(text)
    if a["group"] not in ("BG", "EU") or not a["vies"] or not text.strip().upper()[:2].isalpha():
        raise E.InputError(f"--requester: „{text}“ не е ДДС номер с префикс на държава от ЕС")
    return a["vies"]


def cmd_vat(args, http=None):
    http = http or Http()
    requester = _requester(args.requester)
    items, collisions = _numbers(args)
    plan = [_analysed(p) for p in items]
    to_send = [a for a in plan if a["vies"]]
    if len(to_send) > args.max:
        for a in to_send[args.max:]:
            a["vies_skip"] = f"над --max {args.max} — не е проверен"
            a["vies"] = None
        to_send = to_send[:args.max]
    availability = vies_status(http) if len(to_send) > 3 else {}
    stopped = None
    failed = 0
    asked = {}          # the same number written twice (with and without BG) is asked once
    for i, a in enumerate(to_send, 1):
        country, number = a["vies"]
        if (country, number) in asked:
            a["vies_result"] = dict(asked[(country, number)])
            failed += a["vies_result"]["status"] == "error"
            continue
        if stopped:
            a["vies_result"] = {"status": "error", "code": "STOPPED", "detail": stopped}
            failed += 1
            continue
        if availability.get(country) == "Unavailable":
            a["vies_result"] = {"status": "error", "code": "MS_UNAVAILABLE", "detail": "по check-status"}
            failed += 1
            continue
        if len(to_send) > 5 and not args.json:
            print(f"  VIES {i}/{len(to_send)}…", file=sys.stderr)
        try:
            r = vies_check(http, country, number, requester)
        except SourceError as e:
            stopped = str(e)
            r = {"status": "error", "code": "NETWORK", "detail": stopped}
        if r["status"] == "error":
            failed += 1
            r.setdefault("detail", VIES_ERRORS.get(r["code"], ""))
            if r["code"] in VIES_STOP:
                stopped = VIES_ERRORS[r["code"]]
        a["vies_result"] = r
        if r["status"] != "error":
            asked[(country, number)] = r
    if args.excel:
        _excel_or_say(args.excel, plan, collisions, vies=True, source=_source_text(args))
    if args.json:
        print(json.dumps({"command": "vat", "source": "VIES (ec.europa.eu)", "results": plan,
                          "collisions": collisions}, ensure_ascii=False, indent=1))
    else:
        for a in plan:
            _print_vat(a)
        for c in collisions:
            print(f"ВНИМАНИЕ: {c}")
        counts = {}
        for a in plan:
            s = a.get("vies_result", {}).get("status", "не изпратен")
            counts[s] = counts.get(s, 0) + 1
        words = {"valid": "валидни", "invalid": "невалидни", "error": "без отговор", "не изпратен": "не изпратени"}
        print("VIES: " + ", ".join(f"{words.get(k, k)} {v}" for k, v in counts.items()))
    return 1 if failed else 0


def _print_vat(a):
    r = a.get("vies_result")
    head = f"{a['input'] or '(няма)'}" + (f"  „{a['name']}“" if a.get("name") else "")
    if r is None:
        print(f"--  {head}: не е проверен във VIES — {a['vies_skip'] or 'няма какво да се провери'}")
    elif r["status"] == "valid":
        print(f"OK  {head}: валиден във VIES (към {_local_time(r.get('checked')) or 'сега'})")
        print(f"     {r.get('name') or '(държавата не съобщава име)'}" + (f" · {r['address']}" if r.get("address") else ""))
        if r.get("consultation"):
            print(f"     номер на справката (consultation number): {r['consultation']}")
    elif r["status"] == "invalid":
        why = ("фирмата не е регистрирана по ЗДДС (или регистрацията е прекратена) — "
               "контролната цифра на ЕИК е вярна" if a["group"] == "BG"
               else "номерът не е валиден за сделки в ЕС — сгрешен или без регистрация")
        print(f"!!  {head}: НЕВАЛИДЕН във VIES (към {_local_time(r.get('checked')) or 'сега'}) — {why}")
    else:
        print(f"??  {head}: без отговор — {r['code']}: {r.get('detail') or ''}")
    for p in a["problems"]:
        print(f"     проблем: {p}")
    for n in a["notes"]:
        print(f"     {n}")
    if a.get("registry"):
        print(f"     за човек: https://finansi.bg/eik/{a['registry']} · papagal.bg → търсене по ЕИК")


def _where_text(a, limit=5):
    where = a.get("where") or []
    if len(where) <= limit:
        return ", ".join(where)
    return ", ".join(where[:limit]) + f" … (+{len(where) - limit})"


def _source_text(args):
    if getattr(args, "documents", None):
        return os.path.basename(args.documents)
    if getattr(args, "table", None):
        cols = ", ".join(f"{w} {c}" for w, c in (("ДДС №", args.vat_col), ("ЕИК", args.eik_col),
                                                  ("име", args.name_col)) if c)
        sheets = f" · листове: {', '.join(args.sheet)}" if args.sheet else ""
        return f"{os.path.basename(args.table)}{sheets} · колони: {cols} · от ред {args.first_row}"
    return "номера, дадени поотделно"


_LATIN = str.maketrans({"А": "A", "Б": "B", "В": "V", "Г": "G", "Д": "D", "Е": "E", "Ж": "ZH", "З": "Z", "И": "I",
                        "Й": "Y", "К": "K", "Л": "L", "М": "M", "Н": "N", "О": "O", "П": "P", "Р": "R", "С": "S",
                        "Т": "T", "У": "U", "Ф": "F", "Х": "H", "Ц": "TS", "Ч": "CH", "Ш": "SH", "Щ": "SHT",
                        "Ъ": "A", "Ь": "Y", "Ю": "YU", "Я": "YA"})
_LEGAL_WORDS = {"OOD", "EOOD", "AD", "EAD", "ET", "KD", "SD", "KDA", "DZZD", "LTD", "LIMITED", "GMBH", "SRL", "SA",
                "SAS", "SARL", "BV", "NV", "AB", "AS", "OY", "SPA", "SL", "KFT", "SP", "ZOO", "SRO", "INC", "LLC",
                "PLC", "CO", "KO", "END", "AND", "I", "THE", "PBC", "AG", "KG", "OHG", "UG", "SE"}


def _name_words(name):
    s = str(name or "").upper().translate(_LATIN)
    return {w for w in re.split(r"[^A-Z0-9]+", s) if len(w) > 1 and w not in _LEGAL_WORDS}


def name_matches(file_names, registry_name):
    """None when there is nothing to compare; else whether the names share most
    of their words (Cyrillic read as Latin, legal forms left out)."""
    other = _name_words(registry_name)
    if not other:
        return None
    best = None
    for n in str(file_names or "").split(" / "):
        mine = _name_words(n)
        if mine:
            score = len(mine & other) / min(len(mine), len(other))
            best = score if best is None else max(best, score)
    return None if best is None else best >= 0.5


def _local_time(iso):
    try:
        t = _dt.datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
        return t.astimezone().strftime("%d.%m.%Y %H:%M")
    except (TypeError, ValueError):
        return str(iso or "")


def write_check_excel(path, results, collisions, vies, source=""):
    """The partners and what the checks found, for the accountant."""
    import xlsx_writer as X
    wb = X.Workbook()
    head = wb.style(bold=True, fill="D9E1F2", wrap=True, valign="top", border_bottom=True)
    good, bad, warn, grey = (wb.style(fill="C6EFCE"), wb.style(fill="FFC7CE"), wb.style(fill="FFEB9C"),
                             wb.style(fill="EDEDED"))
    wrap, bold = wb.style(wrap=True, valign="top"), wb.style(bold=True)
    ws = wb.add_sheet("Проверка")
    cols = ["№", "Номер във файла", "Име във файла", "Брой", "Къде във файла", "Вид на номера", "Група",
            "Без интернет", "Забележки"]
    consult = vies and any((a.get("vies_result") or {}).get("consultation") for a in results)
    if vies:
        cols += ["VIES", "Име във VIES", "Адрес във VIES", "Името съвпада ли", "Проверено"]
        if consult:
            cols.append("Номер на справката")
    cols.append("За проверка от човек")
    ws.append(cols, style=head)
    counts = {}
    for i, a in enumerate(results, start=1):
        remarks = "; ".join(a["problems"] + a["notes"])
        row = [i, a["input"] or "(няма)", a.get("name") or "", a.get("documents") or None, _where_text(a, 12),
               a["kind"], GROUP_WORDS.get(a["group"], ""), "OK" if a["ok"] else "проблем", remarks]
        styles = [None, bold, None, None, wrap, None, None, good if a["ok"] else bad, wrap]
        if vies:
            r = a.get("vies_result")
            if r is None:
                status, st = "не е проверен — " + (a.get("vies_skip") or ""), grey
            elif r["status"] == "valid":
                status, st = "валиден", good
            elif r["status"] == "invalid":
                status = "НЕВАЛИДЕН" + (" — не е регистриран по ЗДДС (или е дерегистриран)" if a["group"] == "BG"
                                        else " — не е валиден за сделки в ЕС")
                st = bad
            else:
                status, st = f"без отговор — {r.get('code')}: {r.get('detail') or ''}", warn
            counts[status.split(" —")[0]] = counts.get(status.split(" —")[0], 0) + 1
            vname = (r or {}).get("name") or ("(държавата не съобщава име)" if r and r["status"] == "valid" else "")
            match = name_matches(a.get("name"), (r or {}).get("name")) if r and r["status"] == "valid" else None
            row += [status, vname, (r or {}).get("address") or "",
                    "" if match is None else ("да" if match else "НЕ — проверете"),
                    _local_time(r["checked"]) if r and r.get("checked") else ""]
            styles += [st, None, wrap, None if match is not False else warn, None]
            if consult:
                row.append((r or {}).get("consultation") or "")
                styles.append(None)
        row.append(X.Link(f"https://finansi.bg/eik/{a['registry']}", "finansi.bg") if a.get("registry") else "")
        styles.append(None)
        ws.append(row, styles=styles)
    ws.freeze = "C2"
    ws.filter = (1, 1, len(cols))
    ws.widths.update({1: 5, 2: 20, 3: 34, 4: 7, 5: 22, 6: 28, 7: 14, 8: 11, 9: 48})
    if vies:
        ws.widths.update({10: 26, 11: 34, 12: 40, 13: 14, 14: 17})
    ws.widths[len(cols)] = 16
    ws.heights[1] = 32

    if collisions:
        wc = wb.add_sheet("Внимание")
        wc.append(["Номер под няколко имена или име под няколко номера"], style=head)
        for c in collisions:
            wc.append([c], style=wrap)
        wc.widths[1] = 110

    wn = wb.add_sheet("Бележки")
    lines = [
        ("Източник", source),
        ("Направено", _dt.datetime.now().strftime("%d.%m.%Y %H:%M") + f" · плъгин scheti {E.plugin_version()}"),
        ("Номера", f"{len(results)}; без забележки без интернет: {sum(1 for a in results if a['ok'])}"),
    ]
    if vies:
        lines.append(("VIES", ", ".join(f"{k}: {v}" for k, v in counts.items())))
    lines += [
        ("Без интернет", "формат и контролна цифра на ЕИК / БУЛСТАТ / ЕГН / ЛНЧ, формат на ДДС номерата в ЕС; "
                         "заместващ номер (15 деветки) и номер по режима за малки предприятия (-EX)."),
        ("VIES", "проверката на Европейската комисия: дали номерът е валиден за ДДС сега — не към датата на "
                 "фактурата. Невалиден български номер с вярна контролна цифра: фирмата не е регистрирана по ЗДДС "
                 "или регистрацията е прекратена. Някои държави (Германия) не съобщават име."),
        ("Името", "сравнение на думите в двете имена, без правната форма (ООД, GmbH…) и с кирилицата на латиница; "
                  "„НЕ“ значи, че името във файла и във VIES се различават — проверете дали е същата фирма."),
        ("За проверка от човек", "finansi.bg показва регистрацията по ДДС от коя дата, статуса и последната промяна; "
                                 "papagal.bg — търсене по ЕИК. Отварят се от човек: сайтовете не позволяват "
                                 "автоматични проверки."),
        ("Изпратено", "към VIES — само номерът. ЕГН и ЛНЧ не се изпращат никъде."),
    ]
    for k, v in lines:
        wn.append([k, v], styles=[bold, wrap])
    wn.widths.update({1: 22, 2: 110})
    wb.save(path)
    return path


def _excel_or_say(path, results, collisions, vies, source):
    """Messages go to stderr: with --json stdout is the JSON document."""
    try:
        write_check_excel(path, results, collisions, vies, source)
        print(f"Резултатът е записан в Excel: {os.path.abspath(path)}", file=sys.stderr)
    except PermissionError:
        print(f"Excel файлът не е записан: {path} е отворен (в Excel?) — затворете го и пуснете пак.", file=sys.stderr)


def _day_amount(text):
    day_text, _, amount_text = text.partition(":")
    day = E.to_date(day_text.strip(), "дата")
    amount = E.to_decimal(amount_text.strip(), "сума") if amount_text.strip() else None
    return day, amount


def cmd_rate(args, http=None, today=None):
    code = {"ЛВ": "BGN", "ЛВ.": "BGN", "ЛЕВА": "BGN", "ЕВРО": "EUR", "€": "EUR"}.get(args.currency.upper(), args.currency.upper())
    if not re.fullmatch(r"[A-Z]{3}", code):
        raise E.InputError(f"„{args.currency}“ не е код на валута (три латински букви, например USD)")
    rates = rates_source(args, http, today, code)
    asked = [_day_amount(text) for text in args.days]
    if code not in ("EUR", "BGN"):
        rates.prepare([day for day, _ in asked])
    results, failed = [], 0
    for day, amount in asked:
        try:
            results.append(rate_for(rates, code, day, amount, args.from_eur))
        except SourceError as e:
            failed += 1
            results.append({"day": day.isoformat(), "currency": code, "status": "error", "detail": str(e)})
    rates.save()
    if args.json:
        print(json.dumps({"command": "rate", "source": rates.source, "results": results, "requests": rates.requests,
                          "ecb_requests": rates.ecb_requests}, ensure_ascii=False, indent=1))
    else:
        for r in results:
            day = E.fmt_date(_dt.date.fromisoformat(r["day"]))
            if r["status"] == "error":
                print(f"??  {day} {r['currency']}: {r['detail']}")
                continue
            table = f" — таблица от {E.fmt_date(_dt.date.fromisoformat(r['table_date']))}" if r.get("table_date") else ""
            checked = ", сверен с ЕЦБ" if r.get("ecb_check") == "да" else ""
            table = "" if rates.source == "table" else table
            print(f"OK  {day} {r['currency']}: {r['per_euro']} за 1 евро ({r['source']}{checked}{table})")
            if "amount" in r:
                if args.from_eur:
                    print(f"     {r['amount_eur']} EUR = {r['amount']} {r['currency']}")
                else:
                    print(f"     {r['amount']} {r['currency']} = {r['amount_eur']} EUR (сумата ÷ курса, до цент)"
                          + (f"; в лева: {r['amount_bgn']}" if r.get("amount_bgn") else ""))
            for n in r["notes"]:
                print(f"     {n}")
        if rates.requests_text():
            print(rates.requests_text())
    return 1 if failed else 0


def main(argv=None, http=None, today=None):
    _utf8_stdout()
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0],
                                 epilog="Подробно: references/online-checks.md")
    ap.add_argument("--version", action="version", version=f"scheti {E.plugin_version()}")
    sub = ap.add_subparsers(dest="command", required=True)

    def partner_inputs(p):
        p.add_argument("numbers", nargs="*")
        p.add_argument("--documents", help="документи (JSON) или файл за импорт (.txt): всички контрагенти от тях")
        p.add_argument("--table", help="таблица (xlsx, xls, csv, txt) с контрагентите")
        p.add_argument("--vat-col", help="--table: колоната с ДДС номера (буква)")
        p.add_argument("--eik-col", help="--table: колоната с ЕИК — когато ДДС номерът липсва")
        p.add_argument("--name-col", help="--table: колоната с името")
        p.add_argument("--sheet", action="append", help="--table: лист (име или номер; може няколко пъти)")
        p.add_argument("--first-row", type=int, default=2, help="--table: първият ред с данни (по подразбиране 2)")
        p.add_argument("--last-row", type=int, help="--table: последният ред с данни")
        p.add_argument("--excel", help="запиши резултата в Excel (.xlsx)")
        p.add_argument("--json", action="store_true")

    p = sub.add_parser("ids", help="вид, формат и контролна цифра на номерата — без интернет")
    partner_inputs(p)

    p = sub.add_parser("vat", help="проверка във VIES (ЕС), след проверката без интернет")
    partner_inputs(p)
    p.add_argument("--requester", help="ДДС номерът на клиента — VIES връща номер на справката")
    p.add_argument("--max", type=int, default=100, help="най-много толкова заявки (по подразбиране 100)")

    def rate_source(p):
        p.add_argument("--source", choices=SOURCES, default="kik",
                       help="kik — таблиците на БНБ през kik-info.com, сверени с ЕЦБ (по подразбиране); "
                            "ecb — курсовете на ЕЦБ, само по искане на счетоводителя")
        p.add_argument("--cache", help="папка за запазените таблици (по-малко заявки)")
        p.add_argument("--rates", help="таблица с курсовете (дата и курс — единици валута за 1 евро, от БНБ или ЕЦБ), "
                                       "когато сайтовете не се отварят; за една валута")

    p = sub.add_parser("rate", help="курсът на БНБ, в сила на всеки ден, сверен с ЕЦБ; по избор — сума в евро")
    p.add_argument("currency", help="код на валутата: USD, GBP… (BGN — фиксиран курс)")
    p.add_argument("days", nargs="+", help="дд.мм.гггг или гггг-мм-дд, по избор с :сума")
    p.add_argument("--from-eur", action="store_true", help="сумите са в евро — превърни ги във валутата")
    rate_source(p)
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("convert", help="суми от една валута в друга по курса на БНБ — поотделно или цяла таблица")
    p.add_argument("items", nargs="*", help="ВАЛУТА:СУМА:ДАТА, например USD:1250.00:07.12.2026")
    p.add_argument("--to", default="EUR", help="в коя валута (по подразбиране EUR)")
    p.add_argument("--table", help="таблица (xlsx, xls, csv, txt) със сумите")
    p.add_argument("--amount-col", help="--table: колоната със сумата")
    p.add_argument("--date-col", help="--table: колоната с датата")
    p.add_argument("--currency-col", help="--table: колоната с валутата")
    p.add_argument("--currency", help="--table: една валута за всички редове")
    p.add_argument("--sheet", help="--table: листът (име или номер)")
    p.add_argument("--first-row", type=int, default=2, help="--table: първият ред с данни (по подразбиране 2)")
    p.add_argument("--last-row", type=int, help="--table: последният ред с данни")
    p.add_argument("--excel", help="--table: таблицата с превалутираните суми в Excel (.xlsx)")
    rate_source(p)
    p.add_argument("--json", action="store_true")

    args = ap.parse_args(argv)
    try:
        if args.command in ("ids", "vat"):
            if not args.numbers and not args.documents and not args.table:
                ap.error("дайте номера, --documents или --table")
            if args.documents and args.table:
                ap.error("или --documents, или --table")
            return cmd_ids(args) if args.command == "ids" else cmd_vat(args, http)
        if args.command == "convert":
            if not args.items and not args.table:
                ap.error("дайте ВАЛУТА:СУМА:ДАТА или --table")
            return cmd_convert(args, http, today)
        return cmd_rate(args, http, today)
    except E.InputError as e:
        print(f"грешка: {e}", file=sys.stderr)
        return 2
    except (OSError, ValueError) as e:
        print(f"грешка: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
