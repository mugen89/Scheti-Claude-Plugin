#!/usr/bin/env python3
"""lookup — check counterparty numbers and take exchange rates from the official sources.

    python lookup.py ids BG123456789 IE1234567T 999999999999999-0001     # offline: format and check digit
    python lookup.py ids --documents pokupki.documents.json             # every partner of a documents file
    python lookup.py vat BG123456789 DE123456789                         # VIES, the EU's check (online)
    python lookup.py vat --documents prodazhbi.documents.json
    python lookup.py vat --table klienti.xlsx --vat-col F --name-col E --excel proverka.xlsx
    python lookup.py rate USD 07.12.2026 05.12.2026                      # БНБ's rate in force on each day (online)
    python lookup.py rate USD 07.12.2026:1250.00                         # … and 1250.00 USD in euro
    python lookup.py rate USD 07.12.2026:1150.48 --from-eur              # 1150.48 EUR in USD
    python lookup.py convert USD:1250.00:07.12.2026 --to GBP             # any currency into any other
    python lookup.py convert --table fakturi.xlsx --amount-col F --date-col C --currency-col E --excel v_evro.xlsx

--documents takes a documents JSON or a Счетоводство Плюс import .txt; --table
any table (xlsx, xls, csv, txt) with the partner's number in --vat-col (and
--eik-col where the VAT number is empty) and the name in --name-col. --excel
writes the result as a workbook for the accountant.

convert turns amounts from one currency into another through БНБ's rates (to
the euro: the amount ÷ the rate; between two currencies: through the euro,
rounded once, to the cent). On a day without a table — a weekend, a holiday —
the last table published before it is in force. Before 2026 БНБ's tables are
in leva: an amount into BGN is converted by БНБ's own leva rate.

--json prints one JSON document instead of text. Only the number (VIES) or the
day (bnb.bg) is sent; a 10-digit number without BG (an ЕГН or ЛНЧ — a person's
number) and the substitute numbers are never sent anywhere. Sources, limits and
what a result proves: references/online-checks.md.

Exit code: 0 when every number or day got an answer, 1 when some could not be
checked (no network, a service down, no rate), 2 for a usage error.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from decimal import Decimal, InvalidOperation

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scheti_engine as E  # noqa: E402

USER_AGENT = "Mozilla/5.0 (compatible; scheti-lookup)"   # generic: nothing about the user
TIMEOUT = 25                                             # seconds per request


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
NINES = "9" * 15
MAX_PARTNER_NUMBER = 20          # Kontr_IDZDDS: text, at most 20 characters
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


def analyse(raw):
    """What a partner's number is. Returns a dict:
    input, key (upper-case letters and digits), group (BG / EU / outside / substitute /
    empty / unknown), kind, ok, problems, notes, vies (country, number) or None,
    vies_skip (why it is not sent), registry (the ЕИК to look up on the
    Bulgarian company sites) or None."""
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
                     "питайте за наставката на партньора (general-truths.md §4)")
        else:
            n.append(f"наставка „{suffix}“ — трябва да е същата във всеки импорт")
        res["ok"] = not p
        return res

    prefix = key[:2] if key[:2].isalpha() else ""
    body = key[2:] if prefix else key

    # Bulgarian: BG + digits, or digits only (the engine's rule).
    if prefix in ("", "BG") and body.isdigit():
        res["group"] = "BG"
        if len(body) == 9:
            res["kind"] = "ДДС № (BG + ЕИК)" if prefix else "ЕИК"
            if not valid_eik9(body):
                p.append("грешна контролна цифра на ЕИК — номерът е сгрешен")
            else:
                res["registry"] = body
                res["vies"] = ("BG", body)
                if not prefix:
                    n.append("ЕИК без BG: ако фирмата е регистрирана по ЗДДС, ДДС номерът е BG" + body)
        elif len(body) == 13:
            res["kind"] = "БУЛСТАТ на клон (13 цифри)"
            if not (valid_eik9(body[:9]) and valid_eik13(body)):
                p.append("грешна контролна цифра на 13-цифрения БУЛСТАТ — номерът е сгрешен")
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
                p.append("грешна контролна цифра — не е валидно ЕГН или ЛНЧ")
            if not p:
                if prefix:
                    res["vies"] = ("BG", body)
                    n.append("номер на физическо лице — проверявайте го само във VIES, никъде другаде")
                else:
                    res["vies_skip"] = "личен номер (ЕГН/ЛНЧ) — не се изпраща никъде"
                    n.append("личен номер — лични данни; за частно лице вижте „Физически лица“ (general-truths.md §5)")
        else:
            res["kind"] = f"{len(body)} цифри"
            p.append("български номер е 9 цифри (ЕИК), 13 (клон) или 10 (ЕГН/ЛНЧ)")
        if p and not res["vies_skip"]:
            res["vies_skip"] = "номерът е сгрешен — не се изпраща"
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
            key = "\x00" + _fold_name(name)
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
            numbers_of_name.setdefault(_fold_name(name), []).append(key)
    collisions = []
    for key in order:
        if not key.startswith("\x00") and len(by_key[key]["names"]) > 1:
            collisions.append(f"номер {by_key[key]['number']} — с различни имена: " + "; ".join(by_key[key]["names"]))
    for folded, keys in numbers_of_name.items():
        if len(keys) > 1:
            name = next(n for k in keys for n in by_key[k]["names"] if _fold_name(n) == folded)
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


def _fold_name(name):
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
        wait = self._next.get(site, 0) - self.clock()
        if wait > 0:
            self.sleep(wait)
        try:
            return self.transport(url, body)
        finally:
            self._next[site] = self.clock() + self.gap

    @staticmethod
    def _urllib(url, body):
        headers = {"User-Agent": USER_AGENT, "Accept": "*/*"}
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=data, headers=headers, method="POST" if data else "GET")
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
                return resp.status, resp.read(4_000_000).decode("utf-8", errors="replace")
        except urllib.error.HTTPError as e:
            return e.code, e.read(1_000_000).decode("utf-8", errors="replace")
        except (urllib.error.URLError, OSError) as e:
            reason = getattr(e, "reason", e)
            raise SourceError(f"няма връзка със сайта ({reason})")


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
# 5. БНБ — exchange rates (since 01.01.2026 the ECB's reference rates of the euro)
# ============================================================================

BNB_PAGE = "https://www.bnb.bg/Statistics/StExternalSector/StExchangeRates/StERForeignCurrencies/index.htm"
BNB_NO_DATA = "Няма данни по избраните критерии"
EURO_SINCE = _dt.date(2026, 1, 1)
LEVA_PER_EURO = Decimal("1.95583")      # fixed by law (ЗВЕРБ)
MAX_BACK = 14                           # days without a table: Christmas + a weekend + a moved holiday is six
# Units for one euro that say a table is the right way round (BnbFile.Doubt).
PER_EURO_RANGE = {"DKK": (Decimal("6.5"), Decimal("8.5")), "CZK": (Decimal(10), Decimal(100)),
                  "HUF": (Decimal(100), Decimal(2000)), "JPY": (Decimal(20), Decimal(1000))}
WEEKDAYS = ("понеделник", "вторник", "сряда", "четвъртък", "петък", "събота", "неделя")


def bnb_day_url(day):
    """The address of one day's table — the search form's own XML download."""
    return (f"{BNB_PAGE}?downloadOper=true&group1=first&firstDays={day:%d}&firstMonths={day:%m}"
            f"&firstYear={day:%Y}&search=true&showChart=false&showChartButton=false&type=XML")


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


def is_refusal(text):
    """The site's protection refusing a request: „This page can't be displayed … incident ID“."""
    low = (text or "").lower()
    return "incident id" in low or "can't be displayed" in low


def parse_bnb(text):
    """bnb.bg's file of one day → Table; None for its page „no data“ (a weekend, a
    holiday, a table not out yet). Anything not certainly understood raises:
    a wrong rate is worse than none (BnbFile.Parse)."""
    body = (text or "").lstrip("﻿ \t\r\n")
    if not (body.startswith("<?xml") or body.startswith("<ROWSET")):
        if BNB_NO_DATA in body:
            return None
        if is_refusal(body):
            raise SourceError("сайтът на БНБ временно отказва заявките (защитата срещу много заявки) — "
                               "опитайте след 20 минути")
        title = re.search(r"<title[^>]*>(.*?)</title>", body, re.S | re.I)
        raise SourceError("вместо файла с курсове БНБ върна друга страница"
                           + (f" („{_clean(title.group(1))[:80]}“)" if title else ""))
    if "<!DOCTYPE" in body or "<!ENTITY" in body:
        raise SourceError("файлът на БНБ не е в очаквания вид (DTD)")
    try:
        root = ET.fromstring(body.encode("utf-8"))
    except ET.ParseError:
        raise SourceError("файлът на БНБ не се чете")
    rows = root.findall("ROW") if root.tag == "ROWSET" else []
    field = lambda row, name: _clean(row.findtext(name, default=""))  # noqa: E731
    if len(rows) < 2 or field(rows[0], "GOLD") != "0":
        raise SourceError("във файла на БНБ няма таблица с курсове")
    m = re.search(r"(\d{1,2})\.(\d{1,2})\.(\d{4})\s*$", field(rows[0], "TITLE"))
    if not m:
        raise SourceError("в заглавието на таблицата на БНБ няма дата")
    date = _dt.date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    head = field(rows[0], "RATE").lower()
    currency = "BGN" if ("(bgn)" in head or head.startswith("лева")) else "EUR" if "за едно евро" in head else None
    if currency is None:
        raise SourceError("не е ясно в лева или за едно евро са курсовете на БНБ")
    if (currency == "EUR") != (date >= EURO_SINCE):
        raise SourceError(f"таблица {'за едно евро' if currency == 'EUR' else 'в лева'} за {E.fmt_date(date)}")
    read = {}
    for row in rows[1:]:
        if field(row, "GOLD") != "1":            # 2: the gold
            continue
        code = field(row, "CODE").upper()
        if not re.fullmatch(r"[A-Z]{3}", code) or code in read:
            continue
        if field(row, "CURR_DATE") != E.fmt_date(date) and field(row, "CURR_DATE") != f"{date.day}.{date.month}.{date.year}":
            raise SourceError(f"курсът на {code} в таблицата на БНБ е с друга дата")
        units = Decimal(1) if row.find("RATIO") is None else _num(field(row, "RATIO"))
        rate, reverse = _num(field(row, "RATE")), _num(field(row, "REVERSERATE"))
        if units and units > 0 and rate and rate > 0 and reverse is not None:
            read[code] = (field(row, "NAME_"), units, rate, reverse)
    table = Table(date, currency, read)
    doubt = _doubt(table)
    if doubt:
        raise SourceError(f"таблицата на БНБ не е в очаквания вид: {doubt}")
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


class Rates:
    """The table in force on a day: that day's, or the closest earlier one
    (a weekend: Friday's; a holiday: the day before; today before about 17:00:
    yesterday's) — the web application's rule (BnbSource.GetAsync). An optional
    cache file keeps tables and the days that have none."""

    def __init__(self, http, cache_dir=None, today=None):
        self.http = http
        self.today = today or _dt.date.today()
        self.tables, self.none = {}, set()
        self.cache_path = os.path.join(cache_dir, "bnb-tables.json") if cache_dir else None
        self.requests = 0
        self.stopped = None
        if self.cache_path and os.path.isfile(self.cache_path):
            try:
                with open(self.cache_path, encoding="utf-8") as f:
                    j = json.load(f)
                for d, t in (j.get("tables") or {}).items():
                    self.tables[_dt.date.fromisoformat(d)] = Table.from_json(_dt.date.fromisoformat(d), t)
                self.none = {_dt.date.fromisoformat(d) for d in j.get("none") or []}
            except (ValueError, KeyError, TypeError, InvalidOperation):
                self.tables, self.none = {}, set()     # a damaged cache is ignored and rewritten

    def published_on(self, day):
        if day in self.tables:
            return self.tables[day]
        if day in self.none:
            return None
        if self.stopped:
            raise SourceError(self.stopped)
        self.requests += 1
        status, text = self.http.request("bnb", bnb_day_url(day))
        if status != 200:
            raise SourceError(f"сайтът на БНБ отговори с грешка {status}")
        try:
            table = parse_bnb(text)
        except SourceError as e:
            if is_refusal(text):
                self.stopped = str(e)
            raise
        if table is None:
            self.none.add(day)
            return None
        if table.date != day:
            raise SourceError(f"БНБ отговори с курсове за {E.fmt_date(table.date)}, а са поискани за {E.fmt_date(day)}")
        self.tables[day] = table
        return table

    def in_force(self, day):
        if day > self.today:
            raise SourceError(f"{E.fmt_date(day)} е в бъдещето — курс още няма")
        for back in range(MAX_BACK + 1):
            table = self.published_on(day - _dt.timedelta(days=back))
            if table:
                return table
        raise SourceError(f"БНБ не дава курсове за нито един от {MAX_BACK + 1} дни до {E.fmt_date(day)}")

    def save(self):
        if not self.cache_path:
            return
        latest = max(self.tables) if self.tables else None
        # A day without a table is kept only once a later table exists — until then its own may still come.
        final_none = sorted(d for d in self.none if latest and d < latest)
        os.makedirs(os.path.dirname(self.cache_path), exist_ok=True)
        tmp = self.cache_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"source": "bnb.bg", "tables": {d.isoformat(): self.tables[d].to_json() for d in sorted(self.tables)},
                       "none": [d.isoformat() for d in final_none]}, f, ensure_ascii=False, indent=1)
        os.replace(tmp, self.cache_path)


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
            raise SourceError(f"{code} няма в таблицата на БНБ от {E.fmt_date(table.date)}")
        name, units, rate, reverse = table.rows[code]
        per_euro = table.per_euro(code)
        res.update(name=name, table_date=table.date.isoformat(), table_currency=table.currency,
                   per_euro=str(per_euro if table.currency == "EUR" else per_euro.quantize(Decimal("0.000001"))),
                   source="БНБ (bnb.bg)" + (" — референтен курс на ЕЦБ" if table.currency == "EUR" else ""))
        if table.currency == "BGN":
            res.update(leva_for_units=str(rate), units=str(units))
            res["notes"].append(f"таблица в лева (преди 2026 г.): {rate} лв. за {units} {code}; "
                                f"за едно евро — през 1,95583")
        if table.date != day:
            res["notes"].append(f"на {E.fmt_date(day)} таблица няма — {why_no_table(day, rates.today)}; "
                                f"в сила е тази от {E.fmt_date(table.date)}")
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
        raise SourceError(f"{code} няма в таблицата на БНБ от {E.fmt_date(table.date)}")
    _name, units, rate, _rev = table.rows[code]
    info = {"source": "БНБ", "table_date": table.date, "table_currency": table.currency, "units": units, "rate": rate}
    if table.date != day:
        info["note"] = (f"на {E.fmt_date(day)} таблица няма — {why_no_table(day, rates.today)}; "
                        f"в сила е тази от {E.fmt_date(table.date)}")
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
        if info.get("note") and info["note"] not in out["notes"]:
            out["notes"].append(info["note"])
    out["table_date"] = a.get("table_date") or b.get("table_date")
    out.update(rate_src=pe_src, rate_dst=pe_dst)
    if dst == "BGN" and a.get("table_currency") == "BGN":
        out["result"] = E.round2(amount * a["rate"] / a["units"])
        out["notes"].append(f"преди 2026 г.: по курса на БНБ в лева — {a['rate']} лв. за {a['units']} {src}")
    elif src == "BGN" and b.get("table_currency") == "BGN":
        out["result"] = E.round2(amount * b["units"] / b["rate"])
        out["notes"].append(f"преди 2026 г.: по курса на БНБ в лева — {b['rate']} лв. за {b['units']} {dst}")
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
              "Таблица на БНБ от", "Бележка"]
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
                 ("Курсове", "БНБ (bnb.bg) — от 2026 г. референтните курсове на ЕЦБ: колко единици валута за 1 евро; "
                             "до 2025 г. — таблиците на БНБ в лева. Лев — фиксираният курс 1,95583."),
                 ("Ден без таблица", "събота, неделя, празник или днес преди около 17:00 — в сила е последната "
                                     "публикувана таблица (решено от офиса, 11.12.2026)."),
                 ("Сметнато", "към евро: сумата ÷ курса; между две валути — през еврото: сума × курс на новата ÷ "
                              "курс на старата; закръглено веднъж, до цент."),
                 ("Направено", _dt.datetime.now().strftime("%d.%m.%Y %H:%M") + f" · плъгин scheti {E.plugin_version()}")):
        wn.append([k, v], styles=[bold, wrap])
    wn.widths.update({1: 18, 2: 100})
    wb.save(path)
    return path


def cmd_convert(args, http=None, today=None):
    dst = currency_code(args.to)
    rates = Rates(http or Http(), args.cache, today)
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
        print(json.dumps({"command": "convert", "to": dst, "results": [fmt(r) for r in results],
                          "requests": rates.requests}, ensure_ascii=False, indent=1, default=str))
    else:
        shown = results if len(results) <= 30 else results[:30]
        for r in shown:
            where = f"ред {r['row']}" if isinstance(r["row"], int) else r["row"]
            if r["status"] != "ok":
                print(f"??  {where}: {r['detail']}")
                continue
            table = f", таблица от {E.fmt_date(r['table_date'])}" if r.get("table_date") else ""
            print(f"OK  {where}: {E.money(r['amount'])} {r['from']} ({E.fmt_date(r['day'])}) = "
                  f"{E.money(r['result'])} {dst}{table}")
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
              + (f"; заявки към БНБ: {rates.requests}" if rates.requests else ""))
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
    rates = Rates(http or Http(), args.cache, today)
    results, failed = [], 0
    for text in args.days:
        day, amount = _day_amount(text)
        try:
            results.append(rate_for(rates, code, day, amount, args.from_eur))
        except SourceError as e:
            failed += 1
            results.append({"day": day.isoformat(), "currency": code, "status": "error", "detail": str(e)})
    rates.save()
    if args.json:
        print(json.dumps({"command": "rate", "results": results, "requests": rates.requests},
                         ensure_ascii=False, indent=1))
    else:
        for r in results:
            day = E.fmt_date(_dt.date.fromisoformat(r["day"]))
            if r["status"] == "error":
                print(f"??  {day} {r['currency']}: {r['detail']}")
                continue
            table = f" — таблица от {E.fmt_date(_dt.date.fromisoformat(r['table_date']))}" if r.get("table_date") else ""
            print(f"OK  {day} {r['currency']}: {r['per_euro']} за 1 евро ({r['source']}{table})")
            if "amount" in r:
                if args.from_eur:
                    print(f"     {r['amount_eur']} EUR = {r['amount']} {r['currency']}")
                else:
                    print(f"     {r['amount']} {r['currency']} = {r['amount_eur']} EUR (сумата ÷ курса, до цент)"
                          + (f"; в лева: {r['amount_bgn']}" if r.get("amount_bgn") else ""))
            for n in r["notes"]:
                print(f"     {n}")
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

    p = sub.add_parser("rate", help="курсът на БНБ, в сила на всеки ден; по избор — сума в евро")
    p.add_argument("currency", help="код на валутата: USD, GBP… (BGN — фиксиран курс)")
    p.add_argument("days", nargs="+", help="дд.мм.гггг или гггг-мм-дд, по избор с :сума")
    p.add_argument("--from-eur", action="store_true", help="сумите са в евро — превърни ги във валутата")
    p.add_argument("--cache", help="папка за запазените таблици на БНБ (по-малко заявки)")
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
    p.add_argument("--cache", help="папка за запазените таблици на БНБ (по-малко заявки)")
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
