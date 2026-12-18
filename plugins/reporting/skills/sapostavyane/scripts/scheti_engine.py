#!/usr/bin/env python3
"""scheti_engine — import files for Счетоводство Плюс (BMScety V3.0 / V2.0).

Takes documents in a normalized JSON shape (see references/json-format.md) and
writes the pipe-delimited, Windows-1251 file that Счетоводство Плюс imports.

The byte layout is a port of the SchetiWeb engine (the web converters):

    sales      ← Domain/Sales/OutputGenerator.cs, Domain/AiAccounting/AiAccountingOutput.cs
    purchases  ← Domain/Purchases/PurchaseDocument.cs, Domain/Purchases/PurchaseFileEmitter.cs
    protocols  ← Domain/Protocols/ProtocolFileEmitter.cs (+ OutputGenerator.ProdSlots,
                 PurchaseFileEmitter.BuildPokRow — one writer per diary layout)

and is checked byte for byte against that code by tools/oracle (docs/DESIGN.md
lists every place where the plugin deliberately differs).

Standard library only, so it runs wherever Python 3.8+ runs.
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import re
import unicodedata
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

def plugin_version():
    """The plugin's version: the VERSION file that tools/sync.py writes beside
    the scripts of every skill (from plugin.json); "dev" when run from engine/."""
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "VERSION"),
                  encoding="utf-8") as f:
            return f.read().strip() or "dev"
    except OSError:
        return "dev"


FORMAT_DOCUMENTS = "scheti-documents/1"
FORMAT_PROFILE = "scheti-profile/1"

CRLF = "\r\n"
HEADER_V3 = "Text Export To BMScety V3.0"
HEADER_V2 = "Text Export To BMScety V2.0"

# ============================================================================
# Numbers
# ============================================================================

ZERO = Decimal(0)
CENT = Decimal("0.01")
EQUALIZE_TOLERANCE = Decimal("0.05")   # a gap beyond this is a data problem, never fudged


class InputError(ValueError):
    """A value in the input that cannot be used. The message is Bulgarian."""


_CURRENCY_TOKENS = re.compile(r"(лв\.?|bgn|eur|€|евро|usd|\$)", re.IGNORECASE)


def to_decimal(value, what=""):
    """Number from JSON: int, float or a string in a Bulgarian/English format.

    None, "" and "-" (the OCR's "nothing" sentinel) give None. Strings accept
    "1 234,56", "1234.56", "1.234,56", "(12,50)" (negative) and a trailing
    currency word. Anything else raises InputError — a wrong amount must never
    become a quiet zero.
    """
    if value is None:
        return None
    if isinstance(value, bool):
        raise InputError(f"{what}: очаква се число, а не да/не")
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, float):
        if value != value or value in (float("inf"), float("-inf")):
            raise InputError(f"{what}: невалидно число")
        return Decimal(repr(value))
    if isinstance(value, Decimal):
        return value
    s = str(value).strip().replace(" ", " ").replace(" ", " ")
    if s in ("", "-", "—"):
        return None
    neg = False
    if s.startswith("(") and s.endswith(")"):
        neg, s = True, s[1:-1].strip()
    s = _CURRENCY_TOKENS.sub("", s).strip()
    s = s.replace(" ", "").replace("'", "")
    if s.startswith("+"):
        s = s[1:]
    if s.endswith("-") and not s.startswith("-"):      # "12,50-" (some ERP exports)
        neg, s = not neg, s[:-1]
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", "") if s.count(",") > 1 else s.replace(",", ".")
    elif s.count(".") > 1:
        s = s.replace(".", "")
    try:
        d = Decimal(s)
    except InvalidOperation:
        raise InputError(f"{what}: „{value}“ не е число")
    if not d.is_finite():
        raise InputError(f"{what}: „{value}“ не е число")
    return -d if neg else d


def round2(d):
    return d.quantize(CENT, rounding=ROUND_HALF_UP)


def _dotnet_fixed(v, decimals):
    """decimal.ToString("0.##") / ("0.###") as .NET writes it, comma decimal.

    .NET rounds half away from zero (ROUND_HALF_UP in Python's terms) and
    drops trailing zeros. A decimal that rounds to zero prints "0" — without
    the sign, even when it was negative (checked against .NET 9 by tools/oracle).
    """
    q = Decimal(1).scaleb(-decimals)
    r = v.quantize(q, rounding=ROUND_HALF_UP)
    if r == 0:
        return "0"
    s = format(r, "f")
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s.replace(".", ",")


def fmt_amount(v):
    """Sales / protocol diary amounts: bg-BG "0.##", zero and null blank (no pre-rounding)."""
    if v is None or v == 0:
        return ""
    return _dotnet_fixed(v, 2)


def fmt_quantity(v):
    """Quantities: "0.###", zero and null blank."""
    if v is None or v == 0:
        return ""
    return _dotnet_fixed(v, 3)


def fmt_amount_r(v):
    """Purchases / protocols: round to 2 first, then a zero is blank (PurchaseFileEmitter.Amt)."""
    if v is None:
        return ""
    r = round2(v)
    if r == 0:
        return ""
    return _dotnet_fixed(r, 2)


def fmt_amount_r0(v):
    """Like fmt_amount_r, but an explicit "0" — the purchases credit total is never blank."""
    s = fmt_amount_r(v if v is not None else ZERO)
    return s if s else "0"


def fmt_folder(v):
    """Folder code: a whole number plainly ("5"), a fractional one with a comma ("2,5")."""
    if v is None:
        return ""
    if isinstance(v, (int, float, Decimal)) and not isinstance(v, bool):
        d = to_decimal(v, "папка")
    else:
        s = norm(v)
        if s is None:
            return ""
        try:
            d = to_decimal(s, "папка")
        except InputError:
            return pipe_safe(s)
    if d is None:
        return ""
    return _dotnet_fixed(d, 2)


def int_code(raw):
    """Numeric codes (doc type, operation, folder) print as integers ("10", not "10.0");
    a non-numeric code passes through unchanged (PurchaseFileEmitter.IntCode)."""
    if raw is None:
        return ""
    if isinstance(raw, bool):
        return ""
    if isinstance(raw, (int, float, Decimal)):
        d = to_decimal(raw, "код")
        if d is not None and d == d.to_integral_value():
            return str(int(d))
        return pipe_safe(str(raw))
    s = norm(raw)
    if s is None:
        return ""
    try:
        d = to_decimal(s, "код")
    except InputError:
        d = None
    if d is not None and d == d.to_integral_value():
        return str(int(d))
    return pipe_safe(s)


def plain_code(raw):
    """Codes the sales writer copies as text (its Row 2 operation, cash operation)."""
    if raw is None or isinstance(raw, bool):
        return ""
    if isinstance(raw, float) and raw == int(raw):
        return str(int(raw))
    if isinstance(raw, (int, Decimal)):
        return str(raw)
    return pipe_safe(norm(raw) or "")


# ============================================================================
# Text
# ============================================================================

def norm(raw):
    """Trim; "-" and blank are "nothing" (None); "|" is removed (AiAccParse.Norm)."""
    if raw is None:
        return None
    s = str(raw)
    if not s.strip():
        return None
    s = s.strip()
    if s == "-":
        return None
    if "|" in s:
        s = s.replace("|", "")
    return s if s else None


def pipe_safe(s):
    return "" if s is None else str(s).replace("|", "")


def one_line(s):
    """A value that must stay on one line of the file: CR, LF and TAB become spaces."""
    if s is None:
        return None
    return str(s).replace("\r\n", " ").replace("\r", " ").replace("\n", " ").replace("\t", " ")


def text_field(raw):
    """Normalized, pipe-free, single-line text ("" for nothing)."""
    return pipe_safe(norm(one_line(raw)) or "")


def sanitize_comment(raw):
    s = norm(raw)
    if s is None:
        return ""
    s = s.replace("|", "").replace("\r", " ").replace("\n", " ")
    return s[:255]


def cap_operation_name(s):
    s = pipe_safe(norm(one_line(s)) or "")
    return s[:30]


def extract_digits(s):
    return "".join(ch for ch in (s or "") if ch.isdigit())


# ---- Greek letters → Latin (SchetiWeb GreekLetters.cs, 2026-12-03) ----------
_GREEK_LETTERS = "ABGDEZHUIKLMNJOPRSSTYFXCV"
_GREEK_EXTRA = {
    "Ά": "A", "ά": "A", "Έ": "E", "έ": "E", "Ή": "H", "ή": "H",
    "Ί": "I", "ί": "I", "Ϊ": "I", "ϊ": "I", "ΐ": "I", "Ό": "O", "ό": "O",
    "Ύ": "Y", "ύ": "Y", "Ϋ": "Y", "ϋ": "Y", "ΰ": "Y", "Ώ": "V", "ώ": "V",
    "ϐ": "B", "ϑ": "U", "ϴ": "U", "ϒ": "Y", "ϓ": "Y", "ϔ": "Y", "ϕ": "F",
    "ϖ": "P", "ϰ": "K", "ϱ": "R", "ϲ": "S", "Ϲ": "S", "ϵ": "E",
}


def _greek_block(c):
    return "Ͱ" <= c <= "Ͽ" or "ἀ" <= c <= "῿"


def _latin_of(c):
    if "Α" <= c <= "Ω":
        return "" if c == "΢" else _GREEK_LETTERS[ord(c) - ord("Α")]
    if "α" <= c <= "ω":
        return _GREEK_LETTERS[ord(c) - ord("α")]
    if c in _GREEK_EXTRA:
        return _GREEK_EXTRA[c]
    if "ἀ" <= c <= "῿":
        d = unicodedata.normalize("NFD", c)
        if d and d[0] < "ἀ":
            return _latin_of(d[0])
    return ""


def greek_to_latin(value):
    """Greek letters → Latin, combining marks after a letter dropped. Windows-1251
    cannot carry Greek, so a number like „ΤΔΑ-12“ is written „TDA-12“."""
    if not value or not any(_greek_block(c) for c in value):
        return value
    out, changed, after_letter = [], False, False
    for c in value:
        if after_letter and "̀" <= c <= "ͯ":
            changed = True
            continue
        lat = _latin_of(c)
        if lat:
            out.append(lat)
            changed, after_letter = True, True
        else:
            out.append(c)
            after_letter = False
    return "".join(out) if changed else value


# ---- Windows-1251, exactly as .NET writes it ---------------------------------
# .NET's Encoding.GetEncoding(1251).GetBytes() (what SchetiWeb uses) maps a
# character that Windows-1251 lacks through Windows "best fit" (ö → o, ă → a)
# or to "?" (ß, ș), and a character outside the BMP (an emoji) to "??".
# cp1251_dotnet.json is that table, dumped from .NET by tools/oracle.
_DOTNET_TABLE = None


def _dotnet_table():
    """{code point: bytes} for every non-ASCII BMP character .NET does not turn
    into "?", plus the bytes of a surrogate pair under key -1."""
    global _DOTNET_TABLE
    if _DOTNET_TABLE is None:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cp1251_dotnet.json")
        table = {}
        try:
            with open(path, encoding="utf-8") as f:
                raw = json.load(f)
            for k, v in raw.get("map", {}).items():
                table[int(k, 16)] = bytes.fromhex(v)
            table[-1] = bytes.fromhex(raw.get("surrogate_pair", "3f3f"))
        except FileNotFoundError:
            table = None          # no table beside the engine: best effort below
        _DOTNET_TABLE = table if table is not None else {}
    return _DOTNET_TABLE


def _cp1251_fallback(ch):
    """Without the .NET table: strict Windows-1251, else the NFKD base letter, else "?"."""
    if ord(ch) > 0xFFFF:
        return b"??"
    try:
        return ch.encode("cp1251")
    except UnicodeEncodeError:
        base = unicodedata.normalize("NFKD", ch)
        base = "".join(c for c in base if ord(c) < 0x80 and not unicodedata.combining(c))
        return base[:1].encode("ascii") if base else b"?"


def encode_cp1251(text, replaced=None):
    """Encode like .NET. `replaced` (a dict) collects every character that did
    not survive as itself → what it became."""
    table = _dotnet_table()
    out = bytearray()
    for ch in text:
        cp = ord(ch)
        if cp < 0x80:
            out.append(cp)
            continue
        if not table:
            b = _cp1251_fallback(ch)
        elif cp > 0xFFFF:
            b = table.get(-1, b"??")
        else:
            b = table.get(cp, b"?")
        back = b.decode("cp1251", errors="replace")
        if back != ch and replaced is not None:
            replaced[ch] = back
        out += b
    return bytes(out)


def dotnet_upper(s):
    """String.ToUpperInvariant: simple (one-to-one) case mapping — „ß“ stays „ß“."""
    out = []
    for c in s:
        u = c.upper()
        out.append(u if len(u) == 1 else c)
    return "".join(out)


# ---- List<T>.Sort(Comparison<T>) as .NET 9 orders it -------------------------
# Introsort, NOT stable. The cent-balancing of Row 2 sorts its candidates with
# it; ties only reorder differently from a stable sort in rare cases, but those
# decide which account gets the cent, so the order is reproduced exactly.

def dotnet_sort(a, cmp):
    n = len(a)
    if n < 2:
        return
    _intro_sort(a, 0, n, 2 * ((n.bit_length() - 1) + 1), cmp)


def _swap_if_greater(a, i, j, cmp):
    if cmp(a[i], a[j]) > 0:
        a[i], a[j] = a[j], a[i]


def _intro_sort(a, lo, size, depth, cmp):
    while size > 1:
        if size <= 16:
            if size == 2:
                _swap_if_greater(a, lo, lo + 1, cmp)
                return
            if size == 3:
                _swap_if_greater(a, lo, lo + 1, cmp)
                _swap_if_greater(a, lo, lo + 2, cmp)
                _swap_if_greater(a, lo + 1, lo + 2, cmp)
                return
            _insertion_sort(a, lo, size, cmp)
            return
        if depth == 0:
            _heap_sort(a, lo, size, cmp)
            return
        depth -= 1
        p = _pick_pivot_and_partition(a, lo, size, cmp)
        _intro_sort(a, lo + p + 1, size - (p + 1), depth, cmp)
        size = p


def _pick_pivot_and_partition(a, lo, size, cmp):
    hi = size - 1
    mid = hi >> 1
    _swap_if_greater(a, lo, lo + mid, cmp)
    _swap_if_greater(a, lo, lo + hi, cmp)
    _swap_if_greater(a, lo + mid, lo + hi, cmp)
    pivot = a[lo + mid]
    a[lo + mid], a[lo + hi - 1] = a[lo + hi - 1], a[lo + mid]
    left, right = 0, hi - 1
    while left < right:
        left += 1
        while cmp(a[lo + left], pivot) < 0:
            left += 1
        right -= 1
        while cmp(pivot, a[lo + right]) < 0:
            right -= 1
        if left >= right:
            break
        a[lo + left], a[lo + right] = a[lo + right], a[lo + left]
    if left != hi - 1:
        a[lo + left], a[lo + hi - 1] = a[lo + hi - 1], a[lo + left]
    return left


def _heap_sort(a, lo, n, cmp):
    for i in range(n >> 1, 0, -1):
        _down_heap(a, lo, i, n, cmp)
    for i in range(n, 1, -1):
        a[lo], a[lo + i - 1] = a[lo + i - 1], a[lo]
        _down_heap(a, lo, 1, i - 1, cmp)


def _down_heap(a, lo, i, n, cmp):
    d = a[lo + i - 1]
    while i <= (n >> 1):
        child = 2 * i
        if child < n and cmp(a[lo + child - 1], a[lo + child]) < 0:
            child += 1
        if not cmp(d, a[lo + child - 1]) < 0:
            break
        a[lo + i - 1] = a[lo + child - 1]
        i = child
    a[lo + i - 1] = d


def _insertion_sort(a, lo, n, cmp):
    for i in range(n - 1):
        t = a[lo + i + 1]
        j = i
        while j >= 0 and cmp(t, a[lo + j]) < 0:
            a[lo + j + 1] = a[lo + j]
            j -= 1
        a[lo + j + 1] = t


# ============================================================================
# Dates
# ============================================================================

_DATE_PATTERNS = [
    (re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})(?:[T ].*)?$"), ("y", "m", "d")),
    (re.compile(r"^(\d{1,2})[./-](\d{1,2})[./-](\d{4})(?:\s.*)?$"), ("d", "m", "y")),
    (re.compile(r"^(\d{1,2})[./-](\d{1,2})[./-](\d{2})$"), ("d", "m", "yy")),
    (re.compile(r"^(\d{4})(\d{2})(\d{2})$"), ("y", "m", "d")),
]


def to_date(value, what="дата"):
    if value is None:
        return None
    if isinstance(value, _dt.datetime):
        return value.date()
    if isinstance(value, _dt.date):
        return value
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if 20000 <= value <= 80000:                        # an Excel serial date
            return _dt.date(1899, 12, 30) + _dt.timedelta(days=int(value))
        raise InputError(f"{what}: „{value}“ не е дата")
    s = str(value).strip().rstrip("г").rstrip(".").strip()
    if s in ("", "-"):
        return None
    for rx, order in _DATE_PATTERNS:
        m = rx.match(s)
        if not m:
            continue
        parts = dict(zip(order, m.groups()))
        y = int(parts["y"]) if "y" in parts else 2000 + int(parts["yy"])
        try:
            return _dt.date(y, int(parts["m"]), int(parts["d"]))
        except ValueError:
            raise InputError(f"{what}: „{value}“ не е валидна дата")
    raise InputError(f"{what}: „{value}“ не е дата (очаква се дд.мм.гггг или гггг-мм-дд)")


def fmt_date(d):
    return d.strftime("%d.%m.%Y") if d else ""


def tax_period_start(value):
    """„11.2026“, „11/2026“, „11-2026“ (also „2026-11“) → the first day of that month.
    A full date is taken as it is (AiAccParse.TaxPeriodStart)."""
    if value is None:
        return None
    if isinstance(value, _dt.datetime):
        return value.date()
    if isinstance(value, _dt.date):
        return value
    s = str(value).strip()
    if not s or s == "-":
        return None
    m = re.match(r"^(\d{4})-(\d{1,2})$", s)
    if m:
        y, mo = int(m.group(1)), int(m.group(2))
    else:
        parts = re.split(r"[./-]", s)
        if len(parts) == 3:
            return to_date(s, "данъчен период")
        if len(parts) != 2:
            raise InputError(f"данъчен период: „{value}“ (очаква се мм.гггг)")
        try:
            mo, y = int(parts[0]), int(parts[1])
        except ValueError:
            raise InputError(f"данъчен период: „{value}“ (очаква се мм.гггг)")
        if y < 100:
            y += 2000
    if not (1 <= mo <= 12) or not (1900 <= y <= 9999):
        raise InputError(f"данъчен период: „{value}“ (очаква се мм.гггг)")
    return _dt.date(y, mo, 1)


def resolve_accounting_date(doc_date, period_start):
    """AiAccParse.ResolveAccountingDate: the 1st of the period month, never before the
    document date, never outside the period month. Returns (date, month_violation)."""
    if period_start is None:
        return doc_date, False
    if doc_date <= period_start:
        return period_start, False
    if doc_date.year == period_start.year and doc_date.month == period_start.month:
        return doc_date, False
    return doc_date, True


# ============================================================================
# Counterparty origin (PurchaseCounterpartyOrigin)
# ============================================================================

def normalize_id(raw):
    if raw is None:
        return None
    s = "".join(ch.upper() for ch in str(raw) if ch.isalnum())
    return s or None


def program_bulgarian(raw):
    """Whether Счетоводство Плюс takes the partner for a Bulgarian one: a number of digits only, with or without BG.
    It took a supplier's 6-digit partner number for one and asked for a 10-digit document number (F-0003,
    18.12.2026); a foreign VAT number has its country's letters. Nothing given: not judged."""
    s = normalize_id(raw)
    if not s:
        return False
    if s.startswith("BG"):
        s = s[2:]
    return s.isdigit()


def ten_digits(ctx, number):
    """A Bulgarian partner's document number as Счетоводство Плюс takes it: exactly 10 digits — it refused a number
    of 14 characters with letters and dashes („Неправилна (14) дължина“, „Нецифров символ“; F-0003, 18.12.2026).
    Fewer digits get leading zeros, as the accountant does by hand; anything else stops the document, for only
    the accountant knows the number to write: for that one it was not its digits in a row. A number is proposed
    only where nothing is guessed: digits split by signs, or one leading zero too many (В-31 г)."""
    plain = (number or "").strip()
    if re.fullmatch(r"[0-9]{10}", plain):
        return plain
    if re.fullmatch(r"[0-9]{1,9}", plain):
        ctx.warn(f"номер „{plain}“ → „{plain.zfill(10)}“: при български контрагент Счетоводство Плюс приема само 10 цифри")
        return plain.zfill(10)
    digits = re.sub(r"[^0-9]", "", plain)
    if re.search(r"[^\W\d_]", plain):
        why, offer = "с букви", ""
    elif plain.isdigit():
        why = f"с {len(plain)} цифри"
        offer = f" Ако водещата нула е в повече — „{plain[1:]}“ (В-31 г)." if len(plain) == 11 and plain[0] == "0" else ""
    else:
        why = "с нецифрови знаци"
        offer = f" Само цифрите му — „{digits.zfill(10)}“." if 0 < len(digits) <= 10 else ""
    ctx.error(f"номер „{plain}“ {why} — при български контрагент Счетоводство Плюс приема само 10 цифри (импортът спира "
              f"с „Неправилна дължина“ или „Нецифров символ“; за фактура — чл.114, ал.1, т.2 ЗДДС).{offer} Попитайте "
              f"счетоводителя кой номер да се запише и го сложете в „number“, или оставете документа за ръчно въвеждане "
              f"(build.py --skip-invalid записва останалите)")
    return plain


CUSTOMS_DOC_TYPE = "7"                   # its number is the MRN of the declaration, not 10 digits


def is_bulgarian_id(raw):
    """[BG] + 9 (ЕИК), 10 (ЕГН) or 13 (клон) digits. Nothing to judge → Bulgarian
    (calling a document foreign is the destructive outcome)."""
    s = normalize_id(raw)
    if s is None:
        return True
    if s.startswith("BG"):
        s = s[2:]
    return s.isdigit() and len(s) in (9, 10, 13)


# ============================================================================
# Code lists
# ============================================================================

# „Номенклатури. Вид документ" of Счетоводство Плюс (Sales/DocTypeNomenclature.cs).
DOC_TYPES = {
    1: "Фактура", 2: "Дебитно известие", 3: "Кредитно известие",
    4: "Регистър на стоки, изпратени от територията на страната",
    5: "Регистър на стоки, получени на територията на страната",
    7: "Митнически документ", 9: "Протокол или друг документ за ДДС разчет",
    11: "Фактура - касова отчетност", 12: "Дебитно известие – касова отчетност",
    13: "Кредитно известие – касова отчетност",
    23: "Кредитно известие по чл. 126б, ал. 1 от ЗДДС",
    29: "Протокол по чл. 126б, ал. 2 и 7 от ЗДДС",
    50: "Доставките на гориво, с предоставени компенсации",
    81: "Отчет за извършените продажби", 82: "Отчет за продажбите при спец. ред на облагане",
    83: "Отчет продажби компенсации за горива", 84: "Отчет за извършените продажби на хляб",
    85: "Отчет за извършените продажби на брашно", 90: "Протокол без ДДС",
    91: "Протокол за изискуемия данък по чл. 151в, ал.3",
    92: "Протокол за Д.К. по чл. 151г, ал.8 ЗДДС/отчет чл. 104ж, ал. 14",
    93: "Протокол за изискуемия данък чл. 151в, ал.7 от лице без С.Р.",
    94: "Протокол за изискуемия данък чл. 151в, ал.7 от лице със С.Р.",
    95: "Протокол за безвъзмездно предоставяне на хранителни стоки",
}
DEFAULT_NEGATIVE_DOC_TYPES = (3, 13, 23)
BANK_DOC_TYPE = "200"                    # „Банково извлечение“ — outside the ДДС дневници (bank.py)
BANK_FX_DOC_TYPE = "210"                 # „Банково извлечение във валута“: the same, for an account in a currency (В-36)
BANK_DOC_TYPES = (BANK_DOC_TYPE, BANK_FX_DOC_TYPE)
NOTE_DOC_TYPE = "800"                    # „Счетоводна справка / мемориален ордер“ (statii.py)
NO_DIARY_KINDS = ("bank", "entries")     # files without ДДС дневник: статия 2 is no payment in cash there


def outside_diaries(doc_type):
    """Whether a document type is the program's own, outside the ДДС дневници: the codes from 100 up (200 a bank
    statement, 210 one in a currency, 800 „Счетоводна справка“). The ДДС ones end at 95 (DOC_TYPES)."""
    t = str(doc_type or "").strip()
    return t.isdigit() and int(t) >= 100

# Sales — the дневник продажби category of a line → where it lands.
# (base column, tax column, DDSVid, STTV code, label). Columns are the ledger's
# к.N numbers, which are also the 1-based field positions of the Prod row.
# Columns and codes are the DDSDiaryDefinitions seed (Sales/DDSDiaryDefinition.cs).
# The labels — shown in messages only, never written — follow the current ledger
# headings (ППЗДДС, Приложение № 10; sales-diary.md).
SALES_CATEGORIES = {
    "20":          (11, 12, 0, 0,  "облагаема доставка 20% (к.11/к.12)"),
    "9":           (17, 18, 5, 0,  "облагаема доставка 9% (к.17/к.18)"),
    "0-export":    (19, 0, 3, 10,  "0% по глава трета — износ, международен транспорт (к.19)"),
    "vod":         (20, 0, 2, 8,   "ВОД на стоки (к.20)"),
    "0-art140":    (21, 0, 6, 10,  "0% по чл.140, 146, 173 (к.21)"),
    "eu-services": (22, 0, 6, 10,  "услуги по чл.21, ал.2 в друга държава членка (к.22)"),
    "art69":       (23, 0, 6, 10,  "доставки по чл.69, ал.2, вкл. дистанционни продажби (к.23)"),
    "exempt":      (24, 0, 1, 0,   "освободени доставки (к.24)"),
    "triangular":  (25, 0, 6, 10,  "посредник в тристранна операция (к.25)"),
    "vop":         (13, 15, 4, 7,  "ВОП — самоначисляване (к.13/к.15)"),
    "art82":       (14, 15, 4, 7,  "чл.82, ал.2–6 — самоначисляване (к.14/к.15)"),
    "tax-16":      (0, 16, 4, 10,  "данък за лични нужди (к.16)"),
}
# No "transport" alias: by law international transport is к.19 (глава трета),
# while the AI Accounting column AH writes к.21 — the caller names the column
# (open-questions.md, item 7).
SALES_CATEGORY_ALIASES = {
    "20%": "20", "9%": "9", "0": "0-export", "export": "0-export", "износ": "0-export",
    "вод": "vod", "ics": "vod", "140": "0-art140", "art140": "0-art140",
    "21": "eu-services", "art21": "eu-services",
    "69": "art69", "освободени": "exempt", "освободена": "exempt",
    "тристранна": "triangular", "вoп": "vop", "вop": "vop", "вОП": "vop", "вОп": "vop",
    "none": "none", "no-diary": "none", "без": "none", "без дневник": "none",
}
SUBTOTAL_EXCLUDED = range(22, 26)          # к.22..к.25 are outside к.9 / к.10 (by law)

# Purchases — ДДС третиране (Purchases/PurchaseTreatment.cs; ids = VBA Buyer_Treatment_DDS).
PURCHASE_TREATMENTS = {
    #               id row_case dds_vid sttv  4531  k8a  gross  in_diary bucket
    "full":         (1, 1,  "1", 0, True,  "",   False, True,  "full"),
    "partial":      (4, 2,  "2", 0, True,  "",   False, True,  "partial"),
    "no-credit":    (3, 0,  "0", 9, False, "",   True,  True,  "nocredit"),
    "untaxed":      (2, 0,  "0", 9, False, "",   True,  True,  "nocredit"),
    "163a-01":      (5, -1, "3", 9, False, "01", True,  True,  "none"),
    "163a-02":      (6, -1, "3", 9, False, "02", True,  True,  "none"),
    "not-in-diary": (7, -1, "0", 0, False, "",   True,  False, "none"),
    # No credit column at all — the AI Accounting export's row whose AB..AF are
    # empty (AiPurchaseLine.RowCase -1). Books the gross; the document goes into
    # the diary with no amounts („различна основа“). No licensed-module twin.
    "other":        (0, -1, "3", 9, False, "",   True,  True,  "none"),
}
PURCHASE_TREATMENT_LABELS = {
    "full": "Пълен данъчен кредит", "partial": "Частичен данъчен кредит",
    "no-credit": "Без данъчен кредит", "untaxed": "Необлагаема с ДДС",
    "163a-01": "Обратно начисляване 163а - 01", "163a-02": "Обратно начисляване 163а - 02",
    "not-in-diary": "Не влиза в дневник покупки",
    "other": "Без колона за данъчен кредит (различна основа)",
}
PURCHASE_TREATMENT_ALIASES = {
    "пълен": "full", "пълен дк": "full", "full-credit": "full", "1": "full",
    "частичен": "partial", "2": "partial",
    "без дк": "no-credit", "без": "no-credit", "без кредит": "no-credit", "nocredit": "no-credit",
    "необлагаема": "untaxed", "exempt": "untaxed",
    "163а-01": "163a-01", "163a01": "163a-01", "163а-02": "163a-02", "163a02": "163a-02",
    "не влиза": "not-in-diary", "no-diary": "not-in-diary", "none": "not-in-diary",
}

# Protocols — основание (Protocols/ProtocolGround.cs). Only "services" is
# verified against an accepted file; the others are the engine's inferred defaults.
PROTOCOL_GROUNDS = {
    #                 base tax prod_vid sttv pok_vid k8a  emit_pok default_credit verified label
    "services":       (14, 15, 6, 5, 3, "",   True,  "full", True,
                       "Услуги от доставчик извън страната (чл.82, ал.2, т.3 ЗДДС)"),
    "vop":            (13, 15, 6, 5, 3, "",   True,  "full", False,
                       "Вътреобщностно придобиване на стоки (чл.84 ЗДДС)"),
    "install":        (14, 15, 6, 5, 3, "",   True,  "full", False,
                       "Монтаж/инсталиране на стоки от доставчик от ЕС (чл.82, ал.2, т.2, отменена от 01.01.2026)"),
    "gas-electricity": (14, 15, 6, 5, 3, "",  True,  "full", False,
                       "Природен газ, електроенергия, топлинна енергия (чл.82, ал.2, т.1)"),
    "163a-01":        (14, 15, 6, 5, 3, "01", True,  "full", False,
                       "Обратно начисляване 163а - 01 (отпадъци)"),
    "163a-02":        (14, 15, 6, 5, 3, "02", True,  "full", False,
                       "Обратно начисляване 163а - 02 (зърнени култури)"),
    "personal-use":   (11, 12, 0, 0, 0, "",   False, "none", False,
                       "Стоки/услуги за лични нужди (чл.9, ал.3 / чл.6, ал.3)"),
}
PROTOCOL_DOC_ID_DIGITS = 10

# Defaults per kind. A profile and the file's "settings" override them; a
# document's own fields override those.
DEFAULT_SETTINGS = {
    "sales": {
        "vat_account": "4532",
        "receivable": {"account": None, "sub": "AN"},
        "quantities": False,
        "accounting_date": "document",
        "negative_doc_types": list(DEFAULT_NEGATIVE_DOC_TYPES),
        "receivable_currency_code": None,
        "folder": None,
        "operation": None,
        "cash": None,
    },
    "purchases": {
        "vat_account": "4531",
        "payable": {"account": None, "marker": "PN"},
        "quantities": True,
        "accounting_date": "tax_period",
        "negative_doc_types": list(DEFAULT_NEGATIVE_DOC_TYPES),
        "foreign_header_only": True,
        "strict_numbers": False,
        "currency_marker": None,
        "currency_with_quantities": False,
        "diary_rule": "vba",
        "uppercase_names": True,
        "equalize": True,
        "folder": None,
        "operation": None,
        "cash": None,
    },
    "protocols": {
        "version": "V2.0",
        "doc_type": 9,
        "tax_debit": "4531",
        "tax_credit": "4532",
        "no_credit_debit": "",
        "folder": None,
        "operation": {"code": "459", "name_sales": "Самоначислен ДДС",
                      "name_purchases": "Самоначислен ДДС"},
        "ground": "services",
        "credit": None,
        "vat_rate": 20,
        "comment_prefix": "ф. ",
        "comment_with_invoice_date": False,
        "different_base": True,
        "skip_bulgarian": True,
        "numbering": None,
        "accounting_date": None,
    },
}


def merged_settings(kind, profile=None, file_settings=None):
    """Built-in defaults ← profile[kind] ← the file's settings (shallow per key,
    one level deep for dict values)."""
    out = json.loads(json.dumps(DEFAULT_SETTINGS[kind]))
    for layer in ((profile or {}).get(kind) or {}, file_settings or {}):
        for k, v in layer.items():
            if isinstance(v, dict) and isinstance(out.get(k), dict):
                merged = dict(out[k])
                merged.update(v)
                out[k] = merged
            else:
                out[k] = v
    return out


# ============================================================================
# Result / issues
# ============================================================================

class Issue:
    __slots__ = ("level", "doc", "message")

    def __init__(self, level, doc, message):
        self.level, self.doc, self.message = level, doc, message

    def as_dict(self):
        return {"level": self.level, "document": self.doc, "message": self.message}

    def __repr__(self):
        return f"{self.level}[{self.doc}]: {self.message}"


class DocLabel:
    """How a document is named in messages: „№ 0000123 (ред 4)“."""

    @staticmethod
    def of(index, doc):
        num = norm((doc or {}).get("number")) if isinstance(doc, dict) else None
        where = f"документ {index + 1}"
        rows = (doc or {}).get("source_rows") if isinstance(doc, dict) else None
        if isinstance(rows, list) and rows and all(isinstance(r, int) for r in rows):
            lo, hi = min(rows), max(rows)
            where += f", ред {lo}" if lo == hi else f", редове {lo}–{hi}"
        if num:
            return f"№ {num} ({where})"
        inv = (doc or {}).get("invoice") if isinstance(doc, dict) else None
        inv_no = norm(inv.get("number")) if isinstance(inv, dict) else None
        return f"ф. {inv_no} ({where})" if inv_no else where


class BuildResult:
    def __init__(self, kind):
        self.kind = kind
        self.text = ""
        self.data = b""
        self.issues = []
        self.written = 0
        self.skipped = []
        self.summary = {}
        self.replaced_chars = {}
        self.version = HEADER_V3
        self.sources = []        # per written document (seq 1, 2, …): its index in the input documents
        self.not_written = {}    # input index → why it was left out without an error

    @property
    def errors(self):
        return [i for i in self.issues if i.level == "error"]

    @property
    def warnings(self):
        return [i for i in self.issues if i.level == "warning"]

    def as_dict(self):
        return {
            "kind": self.kind, "written": self.written, "skipped": self.skipped,
            "issues": [i.as_dict() for i in self.issues], "summary": self.summary,
            "replaced_chars": self.replaced_chars, "version": self.version,
        }


class _DocErrors(Exception):
    pass


class _Ctx:
    """Collects the issues of one document; an error stops that document."""

    def __init__(self, result, label):
        self.result, self.label, self.errors = result, label, []

    def error(self, msg):
        self.errors.append(msg)

    def warn(self, msg):
        self.result.issues.append(Issue("warning", self.label, msg))

    def check(self):
        if self.errors:
            raise _DocErrors()

    def num(self, value, what, required=False):
        try:
            d = to_decimal(value, what)
        except InputError as e:
            self.error(str(e))
            return ZERO
        if d is None:
            if required:
                self.error(f"липсва {what}")
            return ZERO if required else None
        return d

    def date(self, value, what, required=False):
        try:
            d = to_date(value, what)
        except InputError as e:
            self.error(str(e))
            return None
        if d is None and required:
            self.error(f"липсва {what}")
        return d


def _text(ctx, value, what, required=False, greek=False):
    s = norm(one_line(value))
    if s is None:
        if required:
            ctx.error(f"липсва {what}")
        return ""
    if one_line(value) != str(value):
        ctx.warn(f"{what}: нов ред в текста е заменен с интервал")
    if greek:
        lat = greek_to_latin(s)
        if lat != s:
            ctx.warn(f"{what}: гръцки букви заменени с латински ({s} → {lat}) — Windows-1251 не ги поддържа")
            s = lat
    return pipe_safe(s)


INVOICE_DOC_TYPES = {"1", "2", "3", "11", "12", "13", "23"}   # фактури и известия (as insights.INVOICE_TYPES)


def _doc_type(ctx, value, required=True):
    if value is None or value == "":
        if required:
            ctx.error("липсва вид документ (код от номенклатурата, напр. 1 фактура, 3 кредитно известие)")
        return None
    try:
        d = to_decimal(value, "вид документ")
    except InputError:
        d = None
    if d is None or d != d.to_integral_value() or d <= 0:
        ctx.error(f"вид документ „{value}“ трябва да е числов код от номенклатурата (1, 2, 3, 9, 11, …)")
        return None
    code = int(d)
    if code not in DOC_TYPES:
        ctx.warn(f"вид документ {code} не е в стандартната номенклатура на Счетоводство Плюс")
    return code


def _counterparty(ctx, doc, what="контрагент", key="counterparty"):
    cp = doc.get(key) or {}
    if not isinstance(cp, dict):
        cp = {"name": cp}
    name = _text(ctx, cp.get("name"), f"наименование на {what}а", required=True)
    vat = norm(one_line(cp.get("vat")))
    eik = norm(one_line(cp.get("eik")))
    ident = pipe_safe(vat or eik or "")
    return name, ident, cp


def _account(ctx, acc, what, required=True):
    """{"account": "...", "sub": "..."} or "411" → (account, sub)."""
    if isinstance(acc, (str, int)) and not isinstance(acc, bool):
        acc = {"account": acc}
    acc = acc or {}
    a = norm(acc.get("account"))
    if a is None and required:
        ctx.error(f"липсва {what}")
    sub = norm(acc.get("sub"))
    return pipe_safe(a or ""), pipe_safe(sub or "")


def _settings_value(doc, settings, key):
    v = doc.get(key)
    return v if v is not None else settings.get(key)


def _is_negative_type(code, settings):
    try:
        neg = {int(x) for x in (settings.get("negative_doc_types") or DEFAULT_NEGATIVE_DOC_TYPES)}
    except (TypeError, ValueError):
        neg = set(DEFAULT_NEGATIVE_DOC_TYPES)
    return code in neg


def _operation(ctx, doc, settings, lines_ops=None, need_name=True, what="операция"):
    """Document → line-derived → settings. Returns (code, name)."""
    op = doc.get("operation")
    if isinstance(op, (str, int)) and not isinstance(op, bool):
        op = {"code": op}
    code = name = None
    if isinstance(op, dict):
        code, name = op.get("code"), op.get("name")
    if (code is None or norm(code) is None) and lines_ops:
        code = code if norm(code) is not None else lines_ops[0]
    if (name is None or norm(name) is None) and lines_ops:
        name = name if norm(name) is not None else lines_ops[1]
    so = settings.get("operation") or {}
    if isinstance(so, dict):
        if code is None or norm(code) is None:
            code = so.get("code")
        if name is None or norm(name) is None:
            name = so.get("name")
    if code is None or (not isinstance(code, (int, float)) and norm(code) is None):
        ctx.error(f"липсва код на {what} (от „Счетоводни операции“ на програмата — обикновено първите три "
                  f"цифри на сметката)")
    if need_name and norm(name) is None:
        ctx.error(f"липсва наименованието на {what} — текстът в дневника (к.8, до 30 символа, отива в НАП)")
    nm = norm(one_line(name)) or ""
    _warn_diary_text(ctx, nm)
    return code, nm


def _op_dict(op):
    """An operation as given: {code, name…}, or the code alone."""
    if isinstance(op, (str, int, float)) and not isinstance(op, bool):
        return {"code": op}
    return op if isinstance(op, dict) else {}


def _warn_diary_text(ctx, text, which=""):
    """The diary text (к.8) is cut to 30 characters in the file: say so."""
    safe = pipe_safe(norm(one_line(text)) or "")
    if len(safe) > 30:
        ctx.warn(f"текстът в дневника{which} „{safe}“ е над 30 символа — съкратен до „{safe[:30]}“")


COMMENT_QUOTES = '"„“”'


def _warn_comment(ctx, text):
    """The comment (STTV) is written with „|“ removed, line breaks as spaces and at most
    255 characters. Quotes stay, but are best left out: the office has seen them confuse
    the reading of the file (the user, 14.12.2026)."""
    s = norm(one_line(text)) if text is not None else None
    if not s:
        return
    if any(q in s for q in COMMENT_QUOTES):
        ctx.warn(f"коментарът „{pipe_safe(s)[:60]}“ съдържа кавички — по-добре без тях (може да объркат четенето на файла)")
    if len(pipe_safe(s)) > 255:
        ctx.warn("коментарът е над 255 символа — съкратен до 255")


def _cash(ctx, doc, settings):
    """None, or (account, sub, op_code)."""
    c = doc.get("cash")
    if not c:
        return None
    base = settings.get("cash") or {}
    if c is True:
        c = {}
    if not isinstance(c, dict):
        ctx.error("„cash“ трябва да е true/false или обект със сметка и код на операция")
        return None
    merged = dict(base) if isinstance(base, dict) else {}
    merged.update({k: v for k, v in c.items() if v is not None})
    acc = norm(merged.get("account"))
    if acc is None:
        ctx.error("документ платен в брой, но липсва сметка каса (обикновено 501)")
    op = merged.get("operation_code")
    if op is None or (not isinstance(op, (int, float)) and norm(op) is None):
        ctx.error("документ платен в брой, но липсва код на операцията за плащане в брой")
    return pipe_safe(acc or ""), pipe_safe(norm(merged.get("sub")) or ""), op


def _folder(ctx, doc, settings):
    f = doc.get("folder")
    if f is None or (isinstance(f, str) and not f.strip()):
        f = settings.get("folder")
    if f is None or (isinstance(f, str) and not f.strip()):
        ctx.error("липсва счетоводна папка (номенклатура „Папки“ на клиента)")
        return ""
    return fmt_folder(f)


def _accounting_date(ctx, doc, settings, doc_date):
    explicit = ctx.date(doc.get("accounting_date"), "счетоводна дата")
    if explicit:
        if explicit < doc_date:
            ctx.warn("счетоводната дата е преди датата на документа")
        return explicit
    mode = settings.get("accounting_date") or "document"
    if mode == "tax_period" and doc.get("tax_period") is not None:
        try:
            start = tax_period_start(doc.get("tax_period"))
        except InputError as e:
            ctx.error(str(e))
            return doc_date
        acc, violation = resolve_accounting_date(doc_date, start)
        if violation:
            ctx.warn(f"датата на документа ({fmt_date(doc_date)}) е в по-късен месец от данъчния период "
                     f"({start.month:02d}.{start.year}) — счетоводната дата остава датата на документа")
        return acc
    return doc_date


class _Block:
    """One account block of an accounting statement: side+account|sub|pnomer|amount|qty."""
    __slots__ = ("side", "account", "sub", "pnomer", "amount", "qty")

    def __init__(self, side, account, sub, pnomer, amount, qty=""):
        self.side, self.account, self.sub = side, account, sub
        self.pnomer, self.amount, self.qty = pnomer, amount, qty

    def render(self):
        return (self.side + pipe_safe(self.account) + "|" + pipe_safe(self.sub) + "|"
                + pipe_safe(self.pnomer) + "|" + fmt_amount(self.amount) + "|" + pipe_safe(self.qty))


def _sign(v):
    return (v > 0) - (v < 0)


def _nudge(items, residual):
    """Row-2 equalization (Row2_Equalization.md): spread `residual` over the items
    whose value had more than 2 decimals, one cent each — those whose own rounding
    went the needed way first, larger remainder first, in .NET's sort order."""
    if residual == 0 or abs(residual) > EQUALIZE_TOLERANCE:
        return
    steps = int((abs(residual) * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))
    step = CENT if residual > 0 else -CENT
    direction = 1 if residual > 0 else -1
    pool = [it for it in items if it["remainder"] != 0]

    def cmp(x, y):
        xm = 0 if _sign(x["remainder"]) == direction else 1
        ym = 0 if _sign(y["remainder"]) == direction else 1
        if xm != ym:
            return xm - ym
        ax, ay = abs(x["remainder"]), abs(y["remainder"])
        return (ay > ax) - (ay < ax)

    dotnet_sort(pool, cmp)
    for it in pool[:min(steps, len(pool))]:
        it["rounded"] += step


def _write_file(result, header, bulstat, rows):
    body = header + CRLF + "BULSTAT=" + bulstat + CRLF
    for r in rows:
        body += r + CRLF
    body += "0"
    result.text = body
    result.data = encode_cp1251(body, result.replaced_chars)
    if result.replaced_chars:
        sample = ", ".join(f"{k}→{v}" for k, v in list(result.replaced_chars.items())[:12])
        result.issues.append(Issue("warning", "файл",
                                   f"знаци, които Windows-1251 не поддържа, са заменени: {sample}"))


def _company_bulstat(result, data, profile):
    comp = data.get("company") or (profile or {}).get("company") or {}
    eik = comp.get("eik") if isinstance(comp, dict) else comp
    digits = extract_digits(str(eik or ""))
    if not digits:
        result.issues.append(Issue("error", "файл", "липсва ЕИК на фирмата (company.eik) — първият ред BULSTAT="))
    elif len(digits) not in (9, 10, 13):
        result.issues.append(Issue("warning", "файл",
                                   f"ЕИК на фирмата „{eik}“ — {len(digits)} цифри (очакват се 9, 10 или 13)"))
    return digits


def _duplicates(result, keys):
    seen = {}
    for label, key in keys:
        if key in seen:
            result.issues.append(Issue("warning", label, f"повторен документ — същият вид, номер и контрагент като {seen[key]}"))
        else:
            seen[key] = label


def _lines_of(doc):
    lines = doc.get("lines")
    if lines:
        return lines
    keys = ("account", "sub", "net", "vat", "total", "qty", "category", "treatment", "operation")
    if any(k in doc for k in keys):
        return [{k: doc.get(k) for k in keys if k in doc}]
    return []


# ============================================================================
# SALES — дневник продажби
# ============================================================================

def _sales_category(ctx, value, default=None):
    v = value if value is not None else default
    if v is None or (isinstance(v, str) and not v.strip()):
        ctx.error("ред без колона в дневника (category: 20, 9, 0-export, vod, eu-services, exempt, … или none)")
        return None
    key = str(v).strip()
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        key = str(int(v)) if float(v) == int(v) else str(v)
    low = key.lower()
    if key in SALES_CATEGORIES or low == "none":
        return "none" if low == "none" else key
    if low in SALES_CATEGORY_ALIASES:
        return SALES_CATEGORY_ALIASES[low]
    ctx.error(f"непозната колона в дневника „{v}“ (позволени: {', '.join(list(SALES_CATEGORIES) + ['none'])})")
    return None


def build_sales(data, profile=None, skip_invalid=False):
    result = BuildResult("sales")
    settings = merged_settings("sales", profile, data.get("settings"))
    bulstat = _company_bulstat(result, data, profile)
    rows, dup_keys, emitted = [], [], []
    seq = 0
    stats = _new_sales_stats()

    for index, doc in enumerate(data.get("documents") or []):
        label = DocLabel.of(index, doc)
        ctx = _Ctx(result, label)
        try:
            built = _sales_document(ctx, doc, settings)
        except _DocErrors:
            built = None
        if ctx.errors:
            for e in ctx.errors:
                result.issues.append(Issue("error", label, e))
            result.skipped.append(label)
            continue
        seq += 1
        result.sources.append(index)
        built["rows"] = [r.replace("{seq}", str(seq), 1) for r in built["rows"]]
        rows.extend(built["rows"])
        dup_keys.append((label, built["key"]))
        emitted.append(built)
        _add_sales_stats(stats, built)

    _duplicates(result, dup_keys)
    result.summary = stats
    if not (data.get("documents") or []):
        result.issues.append(Issue("error", "файл", "няма документи"))
    if any(i.level == "error" for i in result.issues) and not skip_invalid:
        return result
    if not bulstat:
        return result
    _write_file(result, HEADER_V3, bulstat, rows)
    result.written = seq
    return result


def _sales_document(ctx, doc, settings):
    code = _doc_type(ctx, doc.get("doc_type"))
    number = _text(ctx, doc.get("number"), "номер на документа", required=True, greek=True)
    if len(number) > 20:
        ctx.warn(f"номерът „{number}“ е над 20 символа")
    doc_date = ctx.date(doc.get("date"), "дата на документа", required=True)
    name, ident, _ = _counterparty(ctx, doc)
    if not ident:
        ctx.warn("липсва ДДС номер / ЕИК на контрагента")
    folder = _folder(ctx, doc, settings)
    recv_acc, recv_sub = _account(ctx, {**(settings.get("receivable") or {}), **(doc.get("receivable") or {})},
                                  "сметка на клиента (Дт, напр. 411)")
    if recv_sub == "" and (doc.get("receivable") or {}).get("sub") is None:
        recv_sub = (settings.get("receivable") or {}).get("sub") or ""
    vat_account = pipe_safe(norm(_settings_value(doc, settings, "vat_account")) or "4532")
    quantities = bool(_settings_value(doc, settings, "quantities"))
    ctx.check()

    negative = code is not None and _is_negative_type(code, settings)
    sign = Decimal(-1) if negative else Decimal(1)

    # ---- lines → accounts (first-appearance order) ----
    raw_lines = _lines_of(doc)
    if not raw_lines:
        ctx.error("документът няма редове (lines) със сметка и суми")
        ctx.check()
    diary_off = doc.get("diary") is False
    default_cat = doc.get("category")
    lines = []
    for li, ln in enumerate(raw_lines):
        what = f"ред {li + 1}"
        acc, sub = _account(ctx, ln, f"приходна сметка (Кт) на {what}")
        net = ctx.num(ln.get("net"), f"данъчна основа на {what}", required=True)
        vat = ctx.num(ln.get("vat"), f"ДДС на {what}") or ZERO
        total = ctx.num(ln.get("total"), f"обща сума на {what}")
        if total is None:
            total = net + vat
        elif abs(total - (net + vat)) > CENT:
            ctx.error(f"{what}: общата сума {total} не е равна на основа + ДДС ({net + vat})")
        qty = ctx.num(ln.get("qty"), f"количество на {what}") or ZERO
        cat = "none" if diary_off else _sales_category(ctx, ln.get("category"), default_cat)
        if cat and cat != "none":
            base_col, tax_col = SALES_CATEGORIES[cat][0], SALES_CATEGORIES[cat][1]
            if tax_col == 0 and vat != 0:
                ctx.error(f"{what}: има ДДС {vat}, а колоната „{SALES_CATEGORIES[cat][4]}“ е без данък")
            elif cat in ("20", "9") and net != 0 and vat != 0:
                rate = Decimal(20 if cat == "20" else 9)
                expected = round2(abs(net) * rate / 100)
                if abs(abs(vat) - expected) > Decimal("0.02") * max(1, len(raw_lines)):
                    ctx.warn(f"{what}: ДДС {vat} не отговаря на {rate}% от {net} (очаквано ≈ {expected})")
        op = ln.get("operation")
        if isinstance(op, (str, int)) and not isinstance(op, bool):
            op = {"code": op}
        lines.append({"acc": acc, "sub": sub, "net": net, "vat": vat, "total": total, "qty": qty,
                      "cat": cat, "op": op if isinstance(op, dict) else None})
    ctx.check()

    signs = {(l["total"] > 0) - (l["total"] < 0) for l in lines if l["total"] != 0}
    if len(signs) > 1:
        ctx.error("документът съдържа редове с различни знаци (напр. приспадане на аванс). "
                  "Конверторът записва всички суми на продажба със знака на вида документ — "
                  "уточнете със счетоводителя как да се осчетоводи (отделен документ или кредитно известие).")
    if not negative and signs == {-1}:
        ctx.warn("всички суми са отрицателни, а видът документ не е кредитно известие — записани са като положителни")
    ctx.check()

    accounts, order = {}, []
    for l in lines:
        key = (l["acc"], l["sub"])
        a = accounts.get(key)
        if a is None:
            a = accounts[key] = {"acc": l["acc"], "sub": l["sub"], "base": ZERO, "total": ZERO,
                                 "qty": ZERO, "op_code": None, "op_name": None}
            order.append(key)
        a["base"] += l["net"]
        a["total"] += l["total"]
        a["qty"] += l["qty"]
        if l["op"]:
            if a["op_code"] in (None, "") and norm(l["op"].get("code")) is not None:
                a["op_code"] = l["op"].get("code")
            if a["op_name"] in (None, "") and norm(l["op"].get("name")) is not None:
                a["op_name"] = l["op"].get("name")

    # Main account = the biggest by total (AiAccountingDocument.ResolveMainOperation).
    main = None
    for key in order:
        a = accounts[key]
        mag = a["total"] if a["total"] != 0 else a["base"]
        if main is None or mag > main[0]:
            main = (mag, a)
    line_ops = (main[1]["op_code"], main[1]["op_name"]) if main else None
    # A document is in the diary when any category SUM is non-zero (a +100 / -100
    # pair in one column cancels out) — AiAccountingOutput.HasDiaryValues.
    sums = _sales_diary_sums(lines)
    has_diary = any(v != 0 for v in sums["base"].values()) or any(v != 0 for v in sums["tax_col"].values())
    for l in lines:
        if l["cat"] == "none" and l["vat"] != 0:
            ctx.warn("ред извън дневника има ДДС — данъкът влиза в статията (4532), но не и в дневника")
            break
    op_code, op_name = _operation(ctx, doc, settings, line_ops, need_name=has_diary)
    cash = _cash(ctx, doc, settings)
    acc_date = _accounting_date(ctx, doc, settings, doc_date) if doc_date else None
    ctx.check()

    sum_net = sum((l["net"] for l in lines), ZERO)
    sum_vat = sum((l["vat"] for l in lines), ZERO)
    sum_total = sum((l["total"] for l in lines), ZERO)

    def signed(v):
        return sign * abs(v)

    # ---- Row 1 ----
    row1 = f"{{seq}}|{code}|{number}|{fmt_date(doc_date)}|{ident}|{fmt_date(acc_date)}|{folder}|{name}|"

    # ---- Row 2: one debit against the revenue credits + one 4532 ----
    debit_sub, debit_qty = recv_sub, ""
    cur = doc.get("currency") or {}
    cur_code = settings.get("receivable_currency_code")
    if cur_code and isinstance(cur, dict):
        ccy = (norm(cur.get("code")) or "EUR").upper()
        amount = ctx.num(cur.get("amount"), "сума във валута")
        if ccy not in ("EUR", "ЕВРО") and amount is not None and amount != 0:
            debit_sub = pipe_safe(norm(cur_code).upper())
            debit_qty = fmt_amount(signed(amount))
    pnomer = "$" if any(not ch.isdigit() for ch in debit_sub) else ""
    debit = {"block": _Block("D", recv_acc, debit_sub, pnomer, signed(sum_total), debit_qty)}
    credits = []
    for key in order:
        a = accounts[key]
        credits.append(_Block("K", a["acc"], a["sub"], "", signed(a["base"]),
                              fmt_quantity(signed(a["qty"])) if quantities else ""))
    if sum_vat != 0:
        credits.append(_Block("K", vat_account, "", "", signed(sum_vat)))

    # Row-2 equalization: anchor = the debit, nudge imprecise credits (Row2_Equalization.md).
    debit["block"].amount = round2(debit["block"].amount)
    items = []
    for b in credits:
        r = round2(b.amount)
        items.append({"block": b, "rounded": r, "remainder": b.amount - r})
    residual = debit["block"].amount - sum((it["rounded"] for it in items), ZERO)
    if abs(residual) > EQUALIZE_TOLERANCE:
        ctx.error(f"статията не се балансира: дебит {debit['block'].amount}, кредит {sum((it['rounded'] for it in items), ZERO)}")
        ctx.check()
    _nudge(items, residual)
    for it in items:
        it["block"].amount = it["rounded"]
    blocks = [debit["block"]] + credits
    row2 = f"{{seq}}|1|{plain_code(op_code)}|" + "|".join(b.render() for b in blocks) + "|"

    out = [row1, row2]
    prod_cols = {}
    meta = {"ddsvid": "", "sttv": 0}
    if has_diary:
        marker = norm(doc.get("marker_8a")) or ""
        if marker and marker not in ("01", "02"):
            ctx.error("marker_8a трябва да е „01“ (отпадъци) или „02“ (зърнени култури)")
            ctx.check()
        slots, prod_cols, meta = _sales_prod_slots(sums, sign, marker, signed(sum_net))
        diff = "T" if doc.get("different_base") else "F"
        out.append(f"{{seq}}|1|Prod|{cap_operation_name(op_name)}|{meta['ddsvid']}|{diff}||" + "|".join(slots) + "|")
        _warn_comment(ctx, doc.get("comment"))
        out.append(f"{{seq}}|1|STTV|{meta['sttv']}|{sanitize_comment(doc.get('comment'))}")
    elif norm(doc.get("comment")):
        ctx.warn("документ без дневник — коментарът (STTV) не се записва")
    if cash:
        cash_acc, cash_sub, cash_op = cash
        total_s = fmt_amount(signed(sum_total))
        out.append(f"{{seq}}|2|{plain_code(cash_op)}|D{cash_acc}|{cash_sub}||{total_s}||"
                   f"K{recv_acc}|{recv_sub}|$|{total_s}||")
    return {
        "rows": out,
        "key": (code, number.upper(), normalize_id(ident) or name.upper()),
        "code": code, "negative": negative, "cash": bool(cash), "diary": has_diary,
        "net": signed(sum_net), "vat": signed(sum_vat) if sum_vat else ZERO, "total": signed(sum_total),
        "prod": prod_cols, "ddsvid": meta["ddsvid"],
    }


def _sales_diary_sums(lines):
    """Per category: Σ base and Σ tax; per ledger tax column: Σ tax."""
    base_by_cat, tax_by_cat, tax_by_col = {}, {}, {}
    for l in lines:
        if l["cat"] in (None, "none"):
            continue
        base_by_cat[l["cat"]] = base_by_cat.get(l["cat"], ZERO) + l["net"]
        tax_by_cat[l["cat"]] = tax_by_cat.get(l["cat"], ZERO) + l["vat"]
        tc = SALES_CATEGORIES[l["cat"]][1]
        if tc:
            tax_by_col[tc] = tax_by_col.get(tc, ZERO) + l["vat"]
    return {"base": base_by_cat, "tax": tax_by_cat, "tax_col": tax_by_col}


def _sales_prod_slots(sums, sign, marker, signed_net):
    """The 18 Prod slots (к.8а..к.25) and the DDSVid / STTV of a document.

    DDSVid / STTV: one category with a non-zero base → its own; more than one →
    6 / 10 („Други"); none → empty / 0 (AiAccountingOutput.ResolveDiaryMeta). A
    category without a base column (к.16) counts by its tax."""
    slots = [""] * 18
    cols = {}
    base_by_cat, tax_by_col = sums["base"], sums["tax_col"]
    active = [c for c, b in base_by_cat.items() if b != 0]
    active += [c for c, t in sums["tax"].items()
               if SALES_CATEGORIES[c][0] == 0 and t != 0 and c not in active]
    if len(active) == 1:
        meta = {"ddsvid": str(SALES_CATEGORIES[active[0]][2]), "sttv": SALES_CATEGORIES[active[0]][3]}
    elif len(active) > 1:
        meta = {"ddsvid": "6", "sttv": 10}
    else:
        meta = {"ddsvid": "", "sttv": 0}

    def put(col, value):
        slots[col - 8] = fmt_amount(value)
        if slots[col - 8]:
            cols[col] = value

    if marker:
        # чл.163а on the SUPPLIER's side: invoiced without VAT, the recipient self-charges.
        # Exactly three slots: к.8а = marker, к.9 = к.11 = the base (OutputGenerator).
        slots[0] = marker
        cols["8a"] = marker
        put(9, signed_net)
        put(11, signed_net)
        return slots, cols, meta

    base_total, tax_total = ZERO, ZERO
    for cat, b in base_by_cat.items():
        bc = SALES_CATEGORIES[cat][0]
        if b != 0 and bc:
            put(bc, sign * abs(b))
        if bc not in SUBTOTAL_EXCLUDED:
            base_total += b
    for tc, t in tax_by_col.items():
        if t != 0:
            put(tc, sign * abs(t))
            tax_total += t
    put(9, sign * abs(base_total))
    put(10, sign * abs(tax_total))
    return slots, cols, meta


def _new_sales_stats():
    return {"documents": 0, "by_type": {}, "cash": 0, "no_diary": 0,
            "net": ZERO, "vat": ZERO, "total": ZERO, "diary": {}, "ddsvid": {}}


def _add_sales_stats(stats, b):
    stats["documents"] += 1
    stats["by_type"][b["code"]] = stats["by_type"].get(b["code"], 0) + 1
    stats["cash"] += 1 if b["cash"] else 0
    stats["no_diary"] += 0 if b["diary"] else 1
    stats["net"] += b["net"]
    stats["vat"] += b["vat"]
    stats["total"] += b["total"]
    for col, v in b["prod"].items():
        if col == "8a":
            stats["diary"]["8a"] = stats["diary"].get("8a", 0) + 1
        else:
            stats["diary"][col] = stats["diary"].get(col, ZERO) + v
    if b["diary"]:
        stats["ddsvid"][b["ddsvid"]] = stats["ddsvid"].get(b["ddsvid"], 0) + 1


# ============================================================================
# PURCHASES — дневник покупки
# ============================================================================

def _purchase_treatment(ctx, value, default=None):
    v = value if value is not None else default
    if v is None or (isinstance(v, str) and not v.strip()):
        ctx.error("ред без ДДС третиране (treatment: full, partial, no-credit, untaxed, 163a-01, 163a-02, not-in-diary)")
        return None
    key = str(v).strip().lower()
    if key in PURCHASE_TREATMENTS:
        return key
    if key in PURCHASE_TREATMENT_ALIASES:
        return PURCHASE_TREATMENT_ALIASES[key]
    for k, lbl in PURCHASE_TREATMENT_LABELS.items():
        if lbl.lower() == key:
            return k
    ctx.error(f"непознато ДДС третиране „{v}“ (позволени: {', '.join(PURCHASE_TREATMENTS)})")
    return None


def build_purchases(data, profile=None, skip_invalid=False):
    result = BuildResult("purchases")
    settings = merged_settings("purchases", profile, data.get("settings"))
    bulstat = _company_bulstat(result, data, profile)
    if settings.get("out_of_diary_sttv"):
        result.issues.append(Issue("warning", "файл", "„out_of_diary_sttv“ не се прилага: ред STTV се пише само с "
                                   "ред в дневника — без него Счетоводство Плюс създава празен ред в дневника"))
    rows, dup_keys = [], []
    seq = 0
    stats = _new_purchase_stats()
    for index, doc in enumerate(data.get("documents") or []):
        label = DocLabel.of(index, doc)
        ctx = _Ctx(result, label)
        try:
            built = _purchase_document(ctx, doc, settings)
        except _DocErrors:
            built = None
        if ctx.errors:
            for e in ctx.errors:
                result.issues.append(Issue("error", label, e))
            result.skipped.append(label)
            continue
        seq += 1
        result.sources.append(index)
        rows.extend(r.replace("{seq}", str(seq), 1) for r in built["rows"])
        dup_keys.append((label, built["key"]))
        _add_purchase_stats(stats, built)
    _duplicates(result, dup_keys)
    result.summary = stats
    if not (data.get("documents") or []):
        result.issues.append(Issue("error", "файл", "няма документи"))
    if any(i.level == "error" for i in result.issues) and not skip_invalid:
        return result
    if not bulstat:
        return result
    _write_file(result, HEADER_V3, bulstat, rows)
    result.written = seq
    return result


def _purchase_document(ctx, doc, settings):
    code = _doc_type(ctx, doc.get("doc_type"))
    number = _text(ctx, doc.get("number"), "номер на документа", required=True, greek=True)
    if len(number) > 20:
        ctx.warn(f"номерът „{number}“ е над 20 символа")
    doc_date = ctx.date(doc.get("date"), "дата на документа", required=True)
    name, ident, cp = _counterparty(ctx, doc, "доставчик")
    if settings.get("uppercase_names"):
        name = dotnet_upper(name)      # the VBA's UCase, kept by both engine lanes
    if not ident:
        ctx.warn("липсва ДДС номер / ЕИК на доставчика")
    folder = _folder(ctx, doc, settings)
    payable = {**(settings.get("payable") or {}), **(doc.get("payable") or {})}
    pay_acc = pipe_safe(norm(payable.get("account")) or "")
    if not pay_acc:
        ctx.error("липсва сметка на доставчика (Кт, напр. 401)")
    marker = norm(payable.get("marker")) or "PN"
    # With currency operations on, the expense quantities stay blank for the whole
    # file (AiPurchaseOutput: the credit's quantity slot carries the currency).
    quantities = bool(_settings_value(doc, settings, "quantities")) and (
        not norm(settings.get("currency_marker")) or bool(settings.get("currency_with_quantities")))
    ctx.check()

    raw_lines = _lines_of(doc)
    if not raw_lines:
        ctx.error("документът няма редове (lines) със сметка и суми")
        ctx.check()
    lines = []
    for li, ln in enumerate(raw_lines):
        what = f"ред {li + 1}"
        acc = norm(ln.get("account"))
        if acc is None:
            ctx.error(f"липсва разходна сметка (Дт) на {what}")
        sub = norm(ln.get("sub"))
        net = ctx.num(ln.get("net"), f"данъчна основа на {what}") or ZERO
        vat = ctx.num(ln.get("vat"), f"ДДС на {what}") or ZERO
        total = ctx.num(ln.get("total"), f"обща сума на {what}")
        if total is None:
            total = net + vat
        elif abs(total - (net + vat)) > CENT and (net != 0 or vat != 0):
            ctx.error(f"{what}: общата сума {total} не е равна на основа + ДДС ({net + vat})")
        qty = ctx.num(ln.get("qty"), f"количество на {what}") or ZERO
        tr = _purchase_treatment(ctx, ln.get("treatment"), doc.get("treatment"))
        op = ln.get("operation")
        if isinstance(op, (str, int)) and not isinstance(op, bool):
            op = {"code": op}
        lines.append({"acc": pipe_safe(acc or ""), "sub": sub, "net": net, "vat": vat, "total": total,
                      "qty": qty, "tr": tr, "op": op if isinstance(op, dict) else None})
    ctx.check()

    # Sign: the purchases writer keeps the source's signs (an advance offset line stays
    # negative). A credit note given with positive amounts is turned negative as a whole.
    negative = code is not None and _is_negative_type(code, settings)
    doc_total = sum((l["total"] for l in lines), ZERO)
    if negative and doc_total > 0:
        for l in lines:
            for k in ("net", "vat", "total", "qty"):
                l[k] = -l[k]
        ctx.warn("кредитно известие с положителни суми — записано с отрицателни суми")
    elif not negative and doc_total < 0:
        ctx.warn("документът е с отрицателна обща сума, а видът не е кредитно известие — проверете вида документ")

    rule = (settings.get("diary_rule") or "vba").lower()
    resolved = (_resolve_purchase_ai if rule == "ai" else _resolve_purchase_vba)(lines, doc)
    main_code = main_name = None
    big = None
    for a in resolved["accounts"]:
        if big is None or a["net"] > big["net"]:
            big = a
    if big:
        main_code, main_name = big["op_code"], big["op_name"]
    if rule != "ai":
        if main_code in (None, ""):
            main_code = next((l["op"].get("code") for l in lines if l["op"] and norm(l["op"].get("code"))), None)
        if main_name in (None, ""):
            main_name = next((l["op"].get("name") for l in lines if l["op"] and norm(l["op"].get("name"))), None)

    bulgarian = doc.get("bulgarian")
    if bulgarian is None:
        bulgarian = is_bulgarian_id(ident)
    header_only = bool(settings.get("foreign_header_only")) and not bulgarian
    if settings.get("strict_numbers") and program_bulgarian(ident) and str(code) != CUSTOMS_DOC_TYPE:
        # Счетоводство Плюс refused such numbers in real imports (the user, 14.12.2026; F-0003, 18.12.2026), in
        # the дневник and outside it alike.
        number = ten_digits(ctx, number)
    op_code, op_name = _operation(ctx, doc, settings, (main_code, main_name),
                                  need_name=(not header_only and resolved["emit_pok"]))
    cash = None if header_only else _cash(ctx, doc, settings)
    money = pay_acc.startswith("50")       # paid straight from the cash or a bank account (a РКО): no partner on it
    if cash and money:
        ctx.warn(f"платено направо от {pay_acc} — втора статия за плащане не се пише")
        cash = None
    acc_date = _accounting_date(ctx, doc, settings, doc_date) if doc_date else None
    ctx.check()

    # ---- Row 1 ----
    row1 = f"{{seq}}|{code}|{number}|{fmt_date(doc_date)}|{ident}|{fmt_date(acc_date)}|{folder}|{name}|"

    # ---- Row 2: N expense debits (+ D4531) against ONE payable credit ----
    sum_tax = resolved["sum_tax"]
    sum_gross = resolved["sum_gross"]
    emit_tax = resolved["dds_account"] and not header_only
    exp = []
    for a in resolved["accounts"]:
        amount = a["gross"] if header_only else a["net"]
        r = round2(amount)
        exp.append({"acc": a, "rounded": r, "remainder": amount - r})
    tax_r = round2(sum_tax)
    credit_r = round2(sum_gross)
    residual = credit_r - (sum((e["rounded"] for e in exp), ZERO) + (tax_r if emit_tax else ZERO))
    if abs(residual) > EQUALIZE_TOLERANCE:
        ctx.error(f"статията не се балансира: дебит {sum((e['rounded'] for e in exp), ZERO) + (tax_r if emit_tax else ZERO)}, "
                  f"кредит {credit_r} (проверете основа / ДДС / обща сума)")
        ctx.check()
    if settings.get("equalize", True):
        _nudge(exp, residual)
    vat_account = pipe_safe(norm(settings.get("vat_account")) or "4531")
    blocks = []
    for e in exp:
        qty = fmt_quantity_inv(e["acc"]["qty"]) if quantities else ""
        blocks.append(f"D{pipe_safe(e['acc']['acc'])}|{pipe_safe(e['acc']['sub'])}||{fmt_amount_r(e['rounded'])}|{qty}")
    if emit_tax:
        blocks.append(f"D{vat_account}|||{fmt_amount_r(tax_r)}|")
    credit_marker, credit_qty = marker, ""
    cur = doc.get("currency") or {}
    cmark = settings.get("currency_marker")
    if cmark and isinstance(cur, dict):
        ccy = (norm(cur.get("code")) or "EUR").upper()
        amount = ctx.num(cur.get("amount"), "сума във валута")
        if ccy not in ("EUR", "ЕВРО", "EURO") and amount is not None:
            credit_marker = pipe_safe(norm(cmark) or "PN")
            credit_qty = fmt_amount_r(amount)
    if money:                              # „Добавяте подсметка на синтетична крайна“ (F-0003): 5011 has no sub-account
        blocks.append(f"K{pay_acc}|||{fmt_amount_r0(credit_r)}|{credit_qty}")
    else:
        blocks.append(f"K{pay_acc}|{pipe_safe(credit_marker)}|$|{fmt_amount_r0(credit_r)}|{credit_qty}")
    row2 = f"{{seq}}|1|{int_code(op_code)}|" + "|".join(blocks) + "|"

    out = [row1, row2]
    pok = None
    sttv_written = False
    if not header_only:
        # The STTV row goes only with a diary row: its code makes Счетоводство Плюс create a
        # diary row, so a document outside the diary would get an empty one (the user,
        # 14.12.2026). The licensed module writes it — a deliberate difference.
        emit_sttv = resolved["emit_pok"]
        if resolved["emit_pok"]:
            pok = build_pok_fields(op_name, resolved["ddsvid"], resolved["diff"], resolved["k8a"],
                                   resolved["nocredit"], resolved["full_net"], resolved["full_vat"],
                                   resolved["part_net"], resolved["part_vat"])
            out.append("{seq}|" + "|".join(pok[1:]) + "|")
        if emit_sttv:
            _warn_comment(ctx, doc.get("comment"))
            out.append(f"{{seq}}|1|STTV|{resolved['sttv']}|{sanitize_comment(doc.get('comment'))}")
            sttv_written = True
        if cash:
            cash_acc, _cash_sub, cash_op = cash
            gross_s = fmt_amount_r(sum_gross)
            qty = fmt_quantity_inv(resolved["sum_qty"]) if quantities else ""
            out.append(f"{{seq}}|2|{int_code(cash_op)}|D{pay_acc}|PN|$|{gross_s}|{qty}|K{cash_acc}|||{gross_s}||")
    elif doc.get("cash"):
        ctx.warn("чуждестранен доставчик — записват се само ред 1 и ред 2 (без плащане в брой)")
    if not sttv_written and norm(doc.get("comment")):
        ctx.warn("документ без дневник — коментарът (STTV) не се записва")
    return {
        "rows": out, "key": (code, number.upper(), normalize_id(ident) or name.upper()),
        "code": code, "header_only": header_only, "cash": bool(cash) and not header_only,
        "pok": pok, "ddsvid": resolved["ddsvid"] if pok else None,
        "net": sum((e["rounded"] for e in exp), ZERO) if not header_only else sum((a["gross"] for a in resolved["accounts"]), ZERO),
        "vat": tax_r if emit_tax else ZERO, "total": credit_r,
    }


def fmt_quantity_inv(v):
    """PurchaseFileEmitter.Qty: "0.###" (invariant, then comma), zero blank."""
    if v is None or v == 0:
        return ""
    return _dotnet_fixed(v, 3)


def build_pok_fields(vid_stock, dds_vid, different_base, k8a, nocredit, full_net, full_vat, part_net, part_vat):
    """PurchaseFileEmitter.BuildPokRow — the 15 fields of the дневник-покупки row.
    Index 0 is the sequence placeholder."""
    return ["{seq}", "1", "POK", cap_operation_name(vid_stock), dds_vid or "",
            "T" if different_base else "", pipe_safe(k8a or ""), "",
            fmt_amount_r(nocredit), fmt_amount_r(full_net), fmt_amount_r(full_vat),
            fmt_amount_r(part_net), fmt_amount_r(part_vat), "", ""]


def _fold_purchase_accounts(lines, foundation_of, tax_of):
    accounts, order = {}, []
    agg = {"sum_net": ZERO, "sum_tax": ZERO, "sum_gross": ZERO, "sum_qty": ZERO,
           "nocredit": ZERO, "full_net": ZERO, "full_vat": ZERO, "part_net": ZERO, "part_vat": ZERO}
    for l in lines:
        f, t = foundation_of(l), tax_of(l)
        key = (l["acc"], l["sub"] or "")
        a = accounts.get(key)
        if a is None:
            a = accounts[key] = {"acc": l["acc"], "sub": l["sub"] or "", "net": ZERO, "gross": ZERO,
                                 "qty": ZERO, "op_code": None, "op_name": None}
            order.append(key)
        a["net"] += f
        a["gross"] += l["total"]
        a["qty"] += l["qty"]
        if l["op"]:
            if a["op_code"] in (None, "") and norm(l["op"].get("code")) is not None:
                a["op_code"] = l["op"].get("code")
            if a["op_name"] in (None, "") and norm(l["op"].get("name")) is not None:
                a["op_name"] = l["op"].get("name")
        agg["sum_net"] += f
        agg["sum_tax"] += t
        agg["sum_gross"] += l["total"]
        agg["sum_qty"] += l["qty"]
        bucket = PURCHASE_TREATMENTS[l["tr"]][8]
        if bucket == "nocredit":
            agg["nocredit"] += f
        elif bucket == "full":
            agg["full_net"] += f
            agg["full_vat"] += t
        elif bucket == "partial":
            agg["part_net"] += f
            agg["part_vat"] += t
    agg["accounts"] = [accounts[k] for k in order]
    return agg


def _is_value_line(l):
    return l["net"] != 0 or l["vat"] != 0 or l["total"] != 0


def _resolve_purchase_vba(lines, doc):
    """PurchaseDocument (licensed module) — the VBA OBJ_Invoice.Set_General_Data rules."""
    def books_gross(l):
        return PURCHASE_TREATMENTS[l["tr"]][6]

    agg = _fold_purchase_accounts(
        lines,
        lambda l: l["total"] if books_gross(l) else l["net"],
        lambda l: ZERO if books_gross(l) else l["vat"])
    trs = [l["tr"] for l in lines if _is_value_line(l)] or [l["tr"] for l in lines]
    first = PURCHASE_TREATMENTS[trs[0]]
    simple = all(PURCHASE_TREATMENTS[t][1] == first[1] for t in trs)
    diff, k8a = False, ""
    for t in trs:
        d = PURCHASE_TREATMENTS[t]
        if d[1] < 0:
            diff = True
        if d[5]:
            diff = True
            if not k8a:
                k8a = d[5]
    x = abs(agg["full_vat"]) + abs(agg["part_vat"])
    y = abs(agg["nocredit"]) + abs(agg["full_net"]) + abs(agg["full_vat"]) + abs(agg["part_net"]) + abs(agg["part_vat"])
    z = abs(agg["full_net"]) + abs(agg["full_vat"]) + abs(agg["part_net"]) + abs(agg["part_vat"])
    emit = True
    if simple:
        if first[1] == 1:
            sttv, ddsvid, dds_acc, diff = 0, "1", abs(agg["sum_tax"]) > 0, False
        elif first[1] == 2:
            sttv, ddsvid, dds_acc, diff = 0, "2", abs(agg["sum_tax"]) > 0, False
        elif first[8] == "nocredit" and agg["nocredit"] != 0:
            sttv, ddsvid, dds_acc, diff = 9, "0", False, False
        elif k8a:
            sttv, ddsvid, dds_acc = 9, "3", False
        elif not first[7] or (first[8] == "nocredit" and diff):
            sttv, ddsvid, dds_acc, diff, emit = 0, "0", False, False, False
        else:
            sttv, ddsvid = first[3], first[2]
            dds_acc = first[4] and abs(agg["sum_tax"]) > 0
            emit = first[7]
    else:
        sttv = 9
        if y == 0:
            ddsvid, diff, dds_acc = "3", True, False
            if not k8a:
                emit = False
        elif z > 0:
            ddsvid, dds_acc = "0", x > 0
        else:
            ddsvid, dds_acc = "3", x > 0
    agg.update({"ddsvid": ddsvid, "sttv": sttv, "dds_account": dds_acc, "diff": diff, "k8a": k8a,
                "emit_pok": emit and doc.get("diary") is not False})
    return agg


def _resolve_purchase_ai(lines, doc):
    """AiPurchaseDocument (the AI Accounting „Разходи“ lane) — mixed → DDSVid 3 / STTV 9."""
    case_of = {"full": 1, "partial": 2, "nocredit": 0, "none": -1}

    def case(l):
        return case_of[PURCHASE_TREATMENTS[l["tr"]][8]]

    agg = _fold_purchase_accounts(
        lines,
        lambda l: l["net"] if case(l) in (1, 2) else l["total"],
        lambda l: l["vat"] if case(l) in (1, 2) else ZERO)
    cases = {case(l) for l in lines if _is_value_line(l)} or {-1}
    if cases == {1}:
        ddsvid, sttv, dds_acc, diff = "1", 0, True, False
    elif cases == {2}:
        ddsvid, sttv, dds_acc, diff = "2", 0, True, False
    elif cases == {0}:
        ddsvid, sttv, dds_acc, diff = "0", 9, False, False
    else:
        ddsvid, sttv, diff = "3", 9, True
        dds_acc = abs(agg["full_vat"]) + abs(agg["part_vat"]) > 0
    out_of_diary = doc.get("diary") is False or any(l["tr"] == "not-in-diary" for l in lines)
    agg.update({"ddsvid": ddsvid, "sttv": sttv, "dds_account": dds_acc, "diff": diff, "k8a": "",
                "emit_pok": not out_of_diary})
    return agg


def _new_purchase_stats():
    return {"documents": 0, "by_type": {}, "cash": 0, "foreign": 0, "out_of_diary": 0,
            "net": ZERO, "vat": ZERO, "total": ZERO, "diary": {}}


POK_COLUMNS = {8: "8a", 9: 9, 10: 10, 11: 11, 12: 12, 13: 13}


def _add_purchase_stats(stats, b):
    stats["documents"] += 1
    stats["by_type"][b["code"]] = stats["by_type"].get(b["code"], 0) + 1
    stats["cash"] += 1 if b["cash"] else 0
    stats["foreign"] += 1 if b["header_only"] else 0
    stats["out_of_diary"] += 1 if (not b["header_only"] and b["pok"] is None) else 0
    stats["net"] += b["net"]
    stats["vat"] += b["vat"]
    stats["total"] += b["total"]
    if b["pok"]:
        for idx, col in ((8, 9), (9, 10), (10, 11), (11, 12), (12, 13)):
            v = parse_amount(b["pok"][idx])
            if v is not None:
                stats["diary"][col] = stats["diary"].get(col, ZERO) + v
        if b["pok"][6]:
            stats["diary"]["8a"] = stats["diary"].get("8a", 0) + 1


def parse_amount(s):
    if not s:
        return None
    try:
        return Decimal(s.replace(",", "."))
    except InvalidOperation:
        return None


# ============================================================================
# PROTOCOLS — протоколи за самоначисляване (both diaries)
# ============================================================================

def protocol_vat_country(vat):
    """ProtocolRow.ResolveVatCountry: the country of a VAT number — its two-letter
    prefix, or „BG“ for a bare 9- or 13-digit number; "" when it cannot tell.
    A protocol's supplier is Bulgarian only when this says „BG“ (an empty or
    10-digit number is NOT taken as Bulgarian here, unlike in purchases)."""
    v = "".join(dotnet_upper(c) for c in (vat or "") if c.isalnum())
    if not v:
        return ""
    if v.startswith("CHE"):
        return "CHE"
    if len(v) >= 2 and v[0].isalpha() and v[1].isalpha():
        return v[:2]
    if len(v) in (9, 13) and v.isdigit():
        return "BG"
    return ""


def sanitize_comment_raw(raw):
    """The protocols writer's comment: „|“ removed, CR/LF → space, cap 255 — not trimmed."""
    if not raw:
        return ""
    s = str(raw).replace("|", "").replace("\r", " ").replace("\n", " ")
    return s[:255]


def normalize_protocol_number(raw):
    """ProtocolClient.NormalizeDocumentId: the trailing digit run padded to 10;
    a prefix is kept („ПР-100“ → „ПР-0000000100“)."""
    s = (raw or "").strip()
    if not s:
        return s
    i = len(s)
    while i > 0 and s[i - 1].isdigit():
        i -= 1
    if i == len(s):
        return s
    prefix, digits = s[:i], s[i:]
    if len(digits) < PROTOCOL_DOC_ID_DIGITS:
        digits = digits.rjust(PROTOCOL_DOC_ID_DIGITS, "0")
    return prefix + digits


def prod_slots(base_col, tax_col, net, tax, marker, exclude_subtotals):
    """OutputGenerator.ProdSlots — the 18 Prod slots from explicit ledger columns."""
    slots = [""] * 18
    if marker:
        slots[0] = marker
    if not exclude_subtotals:
        slots[1] = fmt_amount(net)
        slots[2] = fmt_amount(tax)
    if 8 <= base_col <= 25:
        slots[base_col - 8] = fmt_amount(net)
    if 8 <= tax_col <= 25:
        slots[tax_col - 8] = fmt_amount(tax)
    return slots


def downgrade_prod(slots):
    """V3 → V2: no к.8а slot, everything one position left, padded back."""
    return slots[1:] + [""]


def downgrade_pok(v3_row):
    parts = v3_row.split("|")
    if len(parts) > 6:
        del parts[6]
    while len(parts) < 19:
        parts.append("")
    if len(parts) > 2:
        parts[2] = "Pok"
    return "|".join(parts)


def _protocol_ground(ctx, doc, settings):
    g = doc.get("ground") or settings.get("ground") or "services"
    if isinstance(g, dict):
        return None, g
    key = str(g).strip().lower()
    if key not in PROTOCOL_GROUNDS:
        ctx.error(f"непознато основание „{g}“ (позволени: {', '.join(PROTOCOL_GROUNDS)})")
        return None, None
    return key, None


def build_protocols(data, profile=None, skip_invalid=False):
    result = BuildResult("protocols")
    settings = merged_settings("protocols", profile, data.get("settings"))
    bulstat = _company_bulstat(result, data, profile)
    version = str(settings.get("version") or "V2.0").upper().replace(" ", "")
    v3 = version in ("V3", "V3.0", "3", "3.0")
    built_docs = []
    stats = {"documents": 0, "skipped_bulgarian": 0, "base": ZERO, "tax": ZERO,
             "prod": {}, "pok": {}, "no_pok": 0, "by_ground": {}}
    earlier = _earlier_rule(result, settings)
    for index, doc in enumerate(data.get("documents") or []):
        label = DocLabel.of(index, doc)
        ctx = _Ctx(result, label)
        try:
            built = _protocol_document(ctx, doc, settings, earlier)
        except _DocErrors:
            built = None
        if ctx.errors:
            for e in ctx.errors:
                result.issues.append(Issue("error", label, e))
            result.skipped.append(label)
            continue
        if built is None:
            continue
        if built.get("skip_bg"):
            stats["skipped_bulgarian"] += 1
            result.not_written[index] = "български доставчик — без протокол"
            continue
        built["label"] = label
        built["index"] = index
        built_docs.append(built)

    moved = [b for b in built_docs if b.get("moved_from")]
    if moved:
        result.issues.append(Issue("warning", "файл",
                                   f"протоколи с дата преди {fmt_date(earlier[0])}: {len(moved)} — записани с дата "
                                   f"{fmt_date(earlier[1])} (earlier_date)"))
    other = [b for b in built_docs if b.get("invoice_date") and
             (b["date"].year, b["date"].month) != (b["invoice_date"].year, b["invoice_date"].month)]
    if other:
        shown = ", ".join(str(b["label"]) for b in other[:6]) + (f" и още {len(other) - 6}" if len(other) > 6 else "")
        result.issues.append(Issue("warning", "файл",
                                   f"протоколи в друг месец от фактурата си: {len(other)} ({shown}) — по-добре в "
                                   f"същия период като документа; потвърдете"))

    if any(b["k8a"] for b in built_docs) and not v3:
        v3 = True
        result.issues.append(Issue("warning", "файл",
                                   "протокол по чл.163а: маркерът за к.8а съществува само във формат V3.0 — "
                                   "файлът е записан като V3.0"))

    numbering = settings.get("numbering") or {}
    if numbering.get("last_used"):
        order = list(built_docs)
        if numbering.get("by_date", False):
            order.sort(key=lambda b: b["date"])
        prefix, value, width = _split_last_number(str(numbering["last_used"]))
        for i, b in enumerate(order, start=1):
            digits = str(value + i)
            target = max(width, PROTOCOL_DOC_ID_DIGITS)
            b["number"] = prefix + digits.rjust(target, "0")
        built_docs = order

    rows = []
    result.sources = [b["index"] for b in built_docs]
    for seq, b in enumerate(built_docs, start=1):
        rows.append(f"{seq}|{b['code']}|{b['number']}|{fmt_date(b['date'])}|{b['ident']}|"
                    f"{fmt_date(b['acc_date'])}|{b['folder']}|{b['name']}|")
        rows.append(f"{seq}|1|{b['op_code']}|D{b['debit']}|||{b['tax_s']}||K{b['credit']}|||{b['tax_s']}||")
        slots = b["prod_slots"] if v3 else downgrade_prod(b["prod_slots"])
        rows.append(f"{seq}|1|Prod|{b['name_sales']}|{b['prod_vid']}|{b['diff_prod']}||" + "|".join(slots) + "|")
        if b["pok"]:
            pok = f"{seq}|" + "|".join(b["pok"][1:]) + "|"
            rows.append(pok if v3 else downgrade_pok(pok))
        rows.append(f"{seq}|1|STTV|{b['sttv']}|{b['comment']}")
        stats["documents"] += 1
        stats["base"] += b["net"]
        stats["tax"] += b["tax"]
        stats["by_ground"][b["ground"]] = stats["by_ground"].get(b["ground"], 0) + 1
        for col, v in b["prod_cols"].items():
            stats["prod"][col] = stats["prod"].get(col, ZERO) + v
        if b["pok"]:
            for idx, col in ((8, 9), (9, 10), (10, 11), (11, 12), (12, 13)):
                v = parse_amount(b["pok"][idx])
                if v is not None:
                    stats["pok"][col] = stats["pok"].get(col, ZERO) + v
        else:
            stats["no_pok"] += 1

    result.summary = stats
    result.version = HEADER_V3 if v3 else HEADER_V2
    if not (data.get("documents") or []):
        result.issues.append(Issue("error", "файл", "няма документи"))
    if any(i.level == "error" for i in result.issues) and not skip_invalid:
        return result
    if not bulstat:
        return result
    _write_file(result, result.version, bulstat, rows)
    result.written = len(built_docs)
    return result


def _split_last_number(raw):
    s = raw.strip()
    i = len(s)
    while i > 0 and s[i - 1].isdigit():
        i -= 1
    if i == len(s):
        return s, 0, 0
    return s[:i], int(s[i:]), len(s) - i


def _earlier_rule(result, settings):
    """settings.earlier_date {"before", "date"}: a protocol dated before `before`
    gets `date`. The office's rule of thumb (the user, 14.12.2026): in a month's
    file, the protocols for an earlier month's invoices get the last day of the
    previous month, so that the numbers follow the dates — Счетоводство Плюс
    lists the protocols by date. A plugin setting; the web forms have none."""
    rule = settings.get("earlier_date")
    if not rule:
        return None
    before = to = None
    if isinstance(rule, dict):
        try:
            before = to_date(rule.get("before"), "earlier_date.before")
            to = to_date(rule.get("date"), "earlier_date.date")
        except InputError as e:
            result.issues.append(Issue("error", "файл", str(e)))
            return None
    if not before or not to:
        result.issues.append(Issue("error", "файл",
                                   'earlier_date: нужни са „before“ (първият ден на периода) и „date“ (датата за '
                                   'протоколите преди него), например {"before": "01.12.2026", "date": "30.11.2026"}'))
        return None
    return before, to


def _invoice_date(doc):
    """The invoice's date, when the protocol names it and it reads as a date."""
    inv = doc.get("invoice")
    if not isinstance(inv, dict) or not inv.get("date"):
        return None
    try:
        return to_date(inv.get("date"), "дата на фактурата")
    except InputError:
        return None


def _protocol_document(ctx, doc, settings, earlier=None):
    number = _text(ctx, doc.get("number"), "номер на протокола", required=not (settings.get("numbering") or {}).get("last_used"), greek=True)
    number = normalize_protocol_number(number)
    date = ctx.date(doc.get("date"), "дата на протокола", required=True)
    moved_from = None
    if date and earlier and date < earlier[0]:
        moved_from, date = date, earlier[1]
    invoice_date = _invoice_date(doc)
    if date and invoice_date and date < invoice_date:
        ctx.error(f"датата на протокола ({fmt_date(date)}) е преди датата на фактурата ({fmt_date(invoice_date)}) — "
                  f"протокол не може да е с дата преди документа")
    name, ident, cp = _counterparty(ctx, doc, "доставчик", key="supplier" if "supplier" in doc else "counterparty")
    if not ident:
        ctx.error("липсва ДДС номер на чуждестранния доставчик (ред 1 на протокола е за доставчика)")
    folder = _folder(ctx, doc, settings)
    ground_key, custom = _protocol_ground(ctx, doc, settings)
    ctx.check()

    if settings.get("skip_bulgarian", True) and protocol_vat_country(ident) == "BG" and doc.get("force") is not True:
        ctx.warn("български доставчик — протокол за самоначисляване не се издава, документът е пропуснат")
        return {"skip_bg": True}

    if custom is not None:
        base_col = int(custom.get("prod_base", 14))
        tax_col = int(custom.get("prod_tax", 15))
        prod_vid, sttv, pok_vid = int(custom.get("prod_vid", 6)), int(custom.get("sttv", 5)), int(custom.get("pok_vid", 3))
        k8a = str(custom.get("k8a") or "")
        emit_pok = custom.get("emit_pok", True)
        default_credit, ground_label = custom.get("credit", "full"), "custom"
    else:
        g = PROTOCOL_GROUNDS[ground_key]
        base_col, tax_col, prod_vid, sttv, pok_vid, k8a, emit_pok, default_credit = g[:8]
        ground_label = ground_key
        if not g[8]:
            ctx.warn(f"основание „{g[9]}“ не е проверено с приет от Счетоводство Плюс файл — потвърдете колоните")
        # Messages only — the columns stay the web application's (open-questions.md, items 2 and 8).
        if ground_key == "personal-use":
            ctx.warn("по чл.113а ППЗДДС данъкът за лични нужди се посочва само в к.16, без основа; "
                     "основанието записва к.11/к.12, както уеб приложението — попитайте счетоводителя")
        if ground_key == "install" and date and date >= _dt.date(2026, 1, 1):
            ctx.warn("чл.82, ал.2, т.2 ЗДДС (монтаж/инсталиране) е отменена от 01.01.2026 — "
                     "попитайте счетоводителя как се третира тази доставка")

    credit = (doc.get("credit") or settings.get("credit") or default_credit or "full")
    credit = str(credit).strip().lower()
    credit = {"пълен": "full", "частичен": "partial", "без": "none", "no-credit": "none",
              "nocredit": "none", "absent": "absent"}.get(credit, credit)
    if credit not in ("full", "partial", "none", "absent"):
        ctx.error(f"право на данъчен кредит „{credit}“ (позволени: full, partial, none, absent)")
    if credit == "absent":
        emit_pok = False

    base = ctx.num(doc.get("base"), "данъчна основа (сумата по документа)", required=True)
    tax = ctx.num(doc.get("tax"), "данък")
    rate = ctx.num(doc.get("vat_rate") if doc.get("vat_rate") is not None else settings.get("vat_rate"), "ставка")
    if tax is None:
        if rate is None:
            ctx.error("липсва данък или ставка")
            ctx.check()
        tax = round2(base * rate / 100)
    elif rate is not None and base != 0 and abs(round2(base * rate / 100) - tax) > CENT:
        ctx.warn(f"данъкът {tax} не е {rate}% от основата {base}")

    op, sop = _op_dict(doc.get("operation")), _op_dict(settings.get("operation"))
    op_code = op.get("code") if op.get("code") is not None else sop.get("code")
    name_sales = op.get("name_sales") or op.get("name") or sop.get("name_sales") or sop.get("name")
    name_purchases = op.get("name_purchases") or op.get("name") or sop.get("name_purchases") or sop.get("name")
    if op_code is None or norm(str(op_code)) is None:
        ctx.error("липсва код на операцията (обикновено 459 „Самоначислен ДДС“)")
    if norm(name_sales) is None:
        ctx.error("липсва наименованието на операцията за дневник продажби (текстът в к.8)")
    if emit_pok and norm(name_purchases) is None:
        ctx.error("липсва наименованието на операцията за дневник покупки (текстът в к.8)")
    _warn_diary_text(ctx, name_sales, " продажби")
    if emit_pok and norm(name_purchases) != norm(name_sales):
        _warn_diary_text(ctx, name_purchases, " покупки")
    acc_date = ctx.date(doc.get("accounting_date") or settings.get("accounting_date"), "счетоводна дата") or date
    if date and acc_date < date:
        ctx.warn("счетоводната дата е преди датата на протокола")
    code = int_code(doc.get("doc_type") if doc.get("doc_type") is not None else settings.get("doc_type", 9))
    ctx.check()

    diff = doc.get("different_base")
    if diff is None:
        diff = settings.get("different_base", True)
    no_credit = credit == "none"
    debit = settings.get("no_credit_debit") if (no_credit and norm(settings.get("no_credit_debit"))) else settings.get("tax_debit")
    slots = prod_slots(base_col, tax_col, base, tax, k8a, base_col in SUBTOTAL_EXCLUDED)
    prod_cols = {}
    for i, s in enumerate(slots):
        if s and i > 0:
            prod_cols[i + 8] = parse_amount(s)
    pok = None
    if emit_pok:
        nc = fn = fv = pn = pv = ZERO
        if credit == "full":
            fn, fv = base, tax
        elif credit == "partial":
            pn, pv = base, tax
        else:
            nc = base + tax
        pok = build_pok_fields(name_purchases, str(pok_vid), diff, k8a, nc, fn, fv, pn, pv)
    comment = doc.get("comment")
    if comment is None:
        inv = doc.get("invoice") or {}
        inv_no = norm(greek_to_latin(norm(inv.get("number")) or "")) if inv else None
        if inv_no:
            comment = (settings.get("comment_prefix") if settings.get("comment_prefix") is not None else "ф. ") + inv_no
            if settings.get("comment_with_invoice_date") and inv.get("date"):
                d = ctx.date(inv.get("date"), "дата на фактурата")
                if d:
                    comment += " от " + fmt_date(d)
    _warn_comment(ctx, comment)
    return {
        "code": code, "number": pipe_safe(number), "date": date, "acc_date": acc_date,
        "ident": pipe_safe(ident), "name": name, "folder": folder,
        "op_code": int_code(op_code), "debit": pipe_safe(norm(debit) or ""),
        "credit": pipe_safe(norm(settings.get("tax_credit")) or ""),
        "tax_s": fmt_amount_r(tax), "net": base, "tax": tax,
        "name_sales": cap_operation_name(name_sales), "prod_vid": prod_vid,
        "diff_prod": "T" if diff else "F", "prod_slots": slots, "prod_cols": prod_cols,
        "pok": pok, "sttv": sttv, "comment": sanitize_comment_raw(comment), "k8a": k8a,
        "ground": ground_label, "moved_from": moved_from, "invoice_date": invoice_date,
    }


# ============================================================================
# Reading an existing import file
# ============================================================================

PROD_COLUMN_NAMES = {
    "8a": "к.8а чл.163а", 9: "к.9 ДО общо", 10: "к.10 ДДС общо", 11: "к.11 ДО 20%",
    12: "к.12 ДДС 20%", 13: "к.13 ДО ВОП", 14: "к.14 ДО чл.82", 15: "к.15 ДДС ВОП/чл.82",
    16: "к.16 ДДС др. случаи", 17: "к.17 ДО 9%", 18: "к.18 ДДС 9%", 19: "к.19 ДО 0% гл.3",
    20: "к.20 ДО ВОД", 21: "к.21 ДО чл.140/146/173", 22: "к.22 ДО чл.21/22–24",
    23: "к.23 ДО чл.69", 24: "к.24 ДО освободени", 25: "к.25 ДО тристранни",
}
POK_COLUMN_NAMES = {
    "8a": "к.8а чл.163а", 9: "к.9 ДО и ДДС без ДК", 10: "к.10 ДО пълен ДК", 11: "к.11 ДДС пълен ДК",
    12: "к.12 ДО частичен ДК", 13: "к.13 ДДС частичен ДК", 14: "к.14 год. корекция",
    15: "к.15 ДО тристранни",
}


def read_import_file(data):
    """Parse a BMScety file (bytes or str) → dict with documents, diary totals and
    the problems found (unbalanced statements, broken rows)."""
    if isinstance(data, bytes):
        if data.startswith(b"\xef\xbb\xbf"):
            text = data[3:].decode("utf-8", errors="replace")
            encoding = "UTF-8 (с BOM)"
        else:
            try:
                data.decode("utf-8")
                is_utf8 = any(b >= 0x80 for b in data)
            except UnicodeDecodeError:
                is_utf8 = False
            text = data.decode("utf-8") if is_utf8 else data.decode("cp1251", errors="replace")
            encoding = "UTF-8" if is_utf8 else "Windows-1251"
    else:
        text, encoding = data, "текст"
    problems = []
    if encoding.startswith("UTF-8"):
        problems.append("файлът е в UTF-8 — Счетоводство Плюс очаква Windows-1251 (кирилицата ще излезе нечетима)")
    raw_lines = text.split("\r\n") if "\r\n" in text else text.split("\n")
    if "\r\n" not in text and len(raw_lines) > 1:
        problems.append("редовете не завършват с CRLF (Windows)")
    lines = [l for l in raw_lines]
    out = {"encoding": encoding, "header": lines[0] if lines else "", "bulstat": "", "documents": [],
           "problems": problems, "kind": None}
    if not lines or not lines[0].startswith("Text Export To BMScety"):
        problems.append("първият ред не е „Text Export To BMScety V3.0“ (или V2.0)")
    v2 = lines[0].strip().endswith("V2.0") if lines else False
    if len(lines) > 1 and lines[1].startswith("BULSTAT="):
        out["bulstat"] = lines[1][8:]
    else:
        problems.append("вторият ред не е „BULSTAT=…“")
    body = lines[2:]
    pipe_tail = 0                                   # lines of only „|“ after the „0“: the office's Excel
    while body and not body[-1].strip(" \t|"):      # templates end so, and Счетоводство Плюс imported
        pipe_tail += 1 if body[-1].strip() else 0   # those files to the last статия (its logs, 2022–2023)
        body.pop()
    if body and body[-1] == "0":
        body.pop()
    else:
        problems.append("файлът не завършва с ред „0“")
    docs = {}
    for ln_no, ln in enumerate(body, start=3):
        if not ln:
            continue
        f = ln.split("|")
        seq = f[0]
        d = docs.get(seq)
        if d is None:
            d = docs[seq] = {"seq": seq, "header": None, "statements": [], "prod": None, "pok": None, "sttv": None}
            out["documents"].append(d)
            if len(f) < 8:
                problems.append(f"ред {ln_no}: заглавният ред на документ {seq} е непълен")
            d["header"] = {"doc_type": f[1] if len(f) > 1 else "", "number": f[2] if len(f) > 2 else "",
                           "date": f[3] if len(f) > 3 else "", "id": f[4] if len(f) > 4 else "",
                           "accounting_date": f[5] if len(f) > 5 else "", "folder": f[6] if len(f) > 6 else "",
                           "name": f[7] if len(f) > 7 else ""}
            continue
        tag = f[2] if len(f) > 2 else ""
        upper = tag.upper()                         # the specification names the row „PROD“
        if upper == "PROD":
            start = 7 if v2 else 8
            vals = {}
            if not v2 and len(f) > 7 and f[7]:
                vals["8a"] = f[7]
            for col in range(9, 26):
                idx = start + (col - 9)
                if idx < len(f) and f[idx]:
                    vals[col] = parse_amount(f[idx])
            d["prod"] = {"vid": f[3], "ddsvid": f[4], "diff": f[5] if len(f) > 5 else "", "values": vals}
        elif upper == "POK":
            vals = {}
            off = 0 if tag == "POK" and not v2 else -1
            if off == 0 and len(f) > 6 and f[6]:
                vals["8a"] = f[6]
            for col, idx in ((9, 8), (10, 9), (11, 10), (12, 11), (13, 12), (14, 13), (15, 14)):
                i = idx + off
                if i < len(f) and f[i]:
                    vals[col] = parse_amount(f[i])
            d["pok"] = {"vid": f[3], "ddsvid": f[4], "diff": f[5] if len(f) > 5 else "", "values": vals}
        elif upper == "STTV":
            d["sttv"] = {"code": f[3] if len(f) > 3 else "", "comment": "|".join(f[4:]) if len(f) > 4 else ""}
            for st in d["statements"]:
                if st["no"] == f[1]:
                    st["comment"] = d["sttv"]["comment"]
        else:
            blocks_raw = f[3:]
            if blocks_raw and blocks_raw[-1] == "":
                blocks_raw = blocks_raw[:-1]
            blocks = []
            if len(blocks_raw) % 5 != 0:
                problems.append(f"ред {ln_no}: статия {f[1] if len(f) > 1 else '?'} на документ {seq} — "
                                f"{len(blocks_raw)} полета, не се делят на блокове по 5")
            for i in range(0, len(blocks_raw) - len(blocks_raw) % 5, 5):
                side_acc = blocks_raw[i]
                blocks.append({"side": side_acc[:1], "account": side_acc[1:], "sub": blocks_raw[i + 1],
                               "pnomer": blocks_raw[i + 2], "amount": parse_amount(blocks_raw[i + 3]),
                               "qty": blocks_raw[i + 4], "quantity": parse_amount(blocks_raw[i + 4])})
            st = {"no": f[1] if len(f) > 1 else "", "operation": f[2] if len(f) > 2 else "", "blocks": blocks}
            dsum = sum((b["amount"] or ZERO) for b in blocks if b["side"] == "D")
            ksum = sum((b["amount"] or ZERO) for b in blocks if b["side"] == "K")
            st["debit"], st["credit"] = dsum, ksum
            if abs(dsum - ksum) > Decimal("0.005"):
                problems.append(f"документ {seq} ({d['header']['number']}): статия {st['no']} не се балансира — "
                                f"Дт {dsum} ≠ Кт {ksum}")
            d["statements"].append(st)
    out["protocol_numbers"], out["remarks"] = None, []
    if pipe_tail:
        out["remarks"].append(f"след реда „0“ има {pipe_tail} реда само с „|“ — Счетоводство Плюс ги пропуска "
                              "(така завършват файловете от шаблоните в Excel)")
    for d in out["documents"]:
        if d["sttv"] is None or d["prod"] is not None or d["pok"] is not None:
            continue
        doc_type = d["header"]["doc_type"]
        if doc_type in BANK_DOC_TYPES:
            continue                                               # imported so, without a diary row (В-32)
        if outside_diaries(doc_type):                              # not tried yet (В-37): a reminder, not a fault
            out["remarks"].append(f"документ {d['seq']} (вид {doc_type}): коментар (ред STTV) без ред в дневника — при "
                                  "банково извлечение се импортира така, при този вид още не е пробвано: импортирайте "
                                  "първо в копие на фирмата и вижте дали в дневниците не се появява празен ред")
        else:
            problems.append(f"документ {d['seq']}: ред STTV без ред в дневника — Счетоводство Плюс ще създаде "
                            f"празен ред в дневника")
    has_prod = any(d["prod"] for d in out["documents"])
    has_pok = any(d["pok"] for d in out["documents"])
    out["kind"] = "protocols" if has_prod and has_pok else "sales" if has_prod else "purchases" if has_pok else (
        "sales" if any(b["side"] == "K" and b["account"].startswith("7") for d in out["documents"]
                       for st in d["statements"] for b in st["blocks"]) else "purchases")
    types = [d["header"]["doc_type"] for d in out["documents"]]
    if types and all(t in BANK_DOC_TYPES for t in types):
        out["kind"] = "bank"
    elif types and all(outside_diaries(t) for t in types):
        out["kind"] = "entries"
    if out["kind"] == "protocols":
        first, last, remarks = protocol_numbering(out["documents"])
        out["protocol_numbers"] = (first, last) if first else None
        out["remarks"] += remarks
    out["prod_totals"], out["pok_totals"] = {}, {}
    for d in out["documents"]:
        for key, target in (("prod", out["prod_totals"]), ("pok", out["pok_totals"])):
            if d[key]:
                for col, v in d[key]["values"].items():
                    if col == "8a":
                        target["8a"] = target.get("8a", 0) + 1
                    elif v is not None:
                        target[col] = target.get(col, ZERO) + v
    return out


def protocol_numbering(documents):
    """The protocol numbers of a file → (first, last, remarks). Protocols are
    numbered without a gap, on from the client's last protocol in Счетоводство
    Плюс, and the program lists them by date (the user, 14.12.2026): the remarks
    name the numbers missing between the first and the last, the numbers written
    twice, and a higher number with an earlier date."""
    groups, counts = {}, {}
    for d in documents:
        number = (d["header"].get("number") or "").strip()
        i = len(number)
        while i > 0 and number[i - 1].isdigit():
            i -= 1
        if i == len(number):
            continue
        group = groups.setdefault(number[:i], {"values": set(), "width": 0, "dated": []})
        group["values"].add(int(number[i:]))
        group["width"] = max(group["width"], len(number) - i)
        try:
            when = to_date(d["header"].get("date"), "дата")
        except InputError:
            when = None
        if when:
            group["dated"].append((int(number[i:]), when, number))
        counts[number] = counts.get(number, 0) + 1
    remarks = []
    twice = sorted(n for n, c in counts.items() if c > 1)
    if twice:
        remarks.append("номер на протокол, записан повече от веднъж: " + ", ".join(twice[:6]) +
                       (f" и още {len(twice) - 6}" if len(twice) > 6 else ""))
    if len(groups) != 1:
        if len(groups) > 1:
            remarks.append("номера с различно начало: " + ", ".join(f"„{k}…“" if k else "само цифри"
                                                                    for k in sorted(groups)))
        return None, None, remarks
    (prefix, group), = groups.items()
    fmt = lambda v: prefix + str(v).rjust(group["width"], "0")
    values = sorted(group["values"])
    gaps = [(a + 1, b - 1) for a, b in zip(values, values[1:]) if b - a > 1]
    if gaps:
        missing = sum(hi - lo + 1 for lo, hi in gaps)
        shown = ", ".join(fmt(lo) if lo == hi else f"{fmt(lo)}–{fmt(hi)}" for lo, hi in gaps[:6])
        remarks.append(f"номерата на протоколите не са поредни — липсват {missing}: {shown}" +
                       (f" и още {len(gaps) - 6} празнини" if len(gaps) > 6 else ""))
    dated = sorted(group["dated"])
    back = [(n2, w2, n1, w1) for (_, w1, n1), (_, w2, n2) in zip(dated, dated[1:]) if w2 < w1]
    if back:
        remarks.append("номерата не следват датите (Счетоводство Плюс подрежда протоколите по дата): " +
                       ", ".join(f"№ {n2} от {fmt_date(w2)} е след № {n1} от {fmt_date(w1)}" for n2, w2, n1, w1 in back[:3]) +
                       (f" и още {len(back) - 3}" if len(back) > 3 else ""))
    return fmt(values[0]), fmt(values[-1]), remarks


def protocol_number_before(number):
    """„0000000893“ → „0000000892“: the client's last protocol before a file that
    starts at this number."""
    prefix, value, width = _split_last_number(number)
    return prefix + str(max(value - 1, 0)).rjust(width, "0") if width else number


# ============================================================================
# Bulgarian report
# ============================================================================

def money(v):
    """1234567.8 → „1 234 567,80“ (a report number, not a file number)."""
    if v is None:
        return ""
    v = round2(Decimal(v))
    sign = "-" if v < 0 else ""
    whole, frac = f"{abs(v):.2f}".split(".")
    groups = []
    while len(whole) > 3:
        groups.insert(0, whole[-3:])
        whole = whole[:-3]
    groups.insert(0, whole)
    return sign + " ".join(groups) + "," + frac


KIND_TITLES = {"sales": "Продажби (Приходи)", "purchases": "Покупки (Разходи)",
               "protocols": "Протоколи за самоначисляване", "bank": "Банково извлечение",
               "entries": "Документи извън дневниците (счетоводни статии)"}


def turnover(documents, accounts=None):
    """{account: {"D", "K", "qD", "qK"}}: what the статии of the documents book on each account (only those that
    start with one of `accounts`, when given), the amounts and the quantities."""
    out = {}
    for d in documents:
        for st in d["statements"]:
            for b in st["blocks"]:
                if accounts and not b["account"].startswith(tuple(accounts)):
                    continue
                t = out.setdefault(b["account"], {"D": ZERO, "K": ZERO, "qD": ZERO, "qK": ZERO})
                t[b["side"]] = t.get(b["side"], ZERO) + (b["amount"] or ZERO)
                t["q" + b["side"]] = t.get("q" + b["side"], ZERO) + (b.get("quantity") or ZERO)
    return out


def turnover_text(account, t):
    """„5042 Дт 1 234,56 (к-во 1 000), Кт …“ — a quantity only where there is one."""
    side = lambda s: f"{'Дт' if s == 'D' else 'Кт'} {money(t[s])}" + (f" (к-во {quantity_text(t['q' + s])})" if t["q" + s] else "")
    return f"{account} {side('D')}, {side('K')}"


def quantity_text(v):
    """A quantity for a report: 1234.5 → „1 234,5“ — grouped like money(), up to 3 decimals, none when whole."""
    s = _dotnet_fixed(Decimal(v), 3)
    whole, _, frac = s.lstrip("-").partition(",")
    groups = []
    while len(whole) > 3:
        groups.insert(0, whole[-3:])
        whole = whole[:-3]
    groups.insert(0, whole)
    return ("-" if s.startswith("-") else "") + " ".join(groups) + ("," + frac if frac else "")


def report(result, out_path=None):
    """The build summary in Bulgarian, as plain text for the conversation."""
    s, lines = result.summary, []
    title = KIND_TITLES.get(result.kind, result.kind)
    if result.data:
        lines.append(f"Файл за импорт — {title}: {out_path or ''}".rstrip())
        lines.append(f"  {result.version}, Windows-1251, {len(result.data)} байта, документи: {result.written}")
    else:
        lines.append(f"{title}: файлът НЕ е записан.")
    if result.kind in ("sales", "purchases"):
        if s.get("documents"):
            types = ", ".join(f"{DOC_TYPES.get(k, 'код ' + str(k)).lower()} {n}" for k, n in sorted(s["by_type"].items(), key=lambda kv: (kv[0] is None, kv[0] or 0)))
            lines.append(f"  Документи: {s['documents']} ({types})")
            extra = [f"в брой {s['cash']}"]
            if result.kind == "sales":
                extra.append(f"без дневник {s['no_diary']}")
            else:
                extra.append(f"чуждестранни (само ред 1 и 2) {s['foreign']}")
                extra.append(f"извън дневника {s['out_of_diary']}")
            lines.append("  " + ", ".join(extra))
            lines.append(f"  Общо: ДО {money(s['net'])} · ДДС {money(s['vat'])} · сума {money(s['total'])}")
            names = PROD_COLUMN_NAMES if result.kind == "sales" else POK_COLUMN_NAMES
            diary = s.get("diary") or {}
            if diary:
                lines.append("  Дневник " + ("продажби:" if result.kind == "sales" else "покупки:"))
                for col in sorted(diary, key=lambda c: (-1 if c == "8a" else c)):
                    v = diary[col]
                    lines.append(f"    {names.get(col, col)}: " + (f"{v} док." if col == "8a" else money(v)))
    else:
        if s.get("documents"):
            lines.append(f"  Протоколи: {s['documents']}; основа {money(s['base'])}, данък {money(s['tax'])}")
            if s.get("skipped_bulgarian"):
                lines.append(f"  Пропуснати (български доставчик): {s['skipped_bulgarian']}")
            if s.get("no_pok"):
                lines.append(f"  Без ред в дневник покупки: {s['no_pok']}")
            for title2, key, names in (("продажби", "prod", PROD_COLUMN_NAMES), ("покупки", "pok", POK_COLUMN_NAMES)):
                if s.get(key):
                    lines.append(f"  Дневник {title2}:")
                    for col in sorted(s[key], key=lambda c: (-1 if c == "8a" else c)):
                        lines.append(f"    {names.get(col, col)}: {money(s[key][col])}")
    if result.errors:
        lines.append(f"Грешки ({len(result.errors)}) — тези документи не са записани:")
        for i in result.errors:
            lines.append(f"  ✗ {i.doc}: {i.message}")
    if result.warnings:
        lines.append(f"Предупреждения ({len(result.warnings)}):")
        for i in result.warnings:
            lines.append(f"  ! {i.doc}: {i.message}")
    return "\n".join(lines)


def read_report(parsed, path=""):
    lines = [f"Файл: {path}".rstrip(), f"  {parsed['header']} · BULSTAT={parsed['bulstat']} · {parsed['encoding']}",
             f"  Вид: {KIND_TITLES.get(parsed['kind'], parsed['kind'])} · документи: {len(parsed['documents'])}"]
    for title, key, names in (("продажби", "prod_totals", PROD_COLUMN_NAMES), ("покупки", "pok_totals", POK_COLUMN_NAMES)):
        if parsed.get(key):
            lines.append(f"  Дневник {title}:")
            for col in sorted(parsed[key], key=lambda c: (-1 if c == "8a" else c)):
                v = parsed[key][col]
                lines.append(f"    {names.get(col, col)}: " + (f"{v} док." if col == "8a" else money(v)))
    if parsed["kind"] == "bank":
        for d in parsed["documents"]:
            h, banks = d["header"], turnover([d], ("503", "504"))
            lines.append(f"  № {h['number']} от {h['date']}, вид {h['doc_type']}, папка {h['folder']}: {len(d['statements'])} статии; "
                         + "; ".join(turnover_text(a, t) for a, t in sorted(banks.items())))
        comments = [len(st.get("comment") or "") for d in parsed["documents"] for st in d["statements"]]
        lines.append(f"  Коментари: {sum(1 for n in comments if n)}, най-дългият е {max(comments, default=0)} знака")
    elif parsed["kind"] == "entries":
        for d in parsed["documents"]:
            h = d["header"]
            lines.append(f"  вид {h['doc_type']} № {h['number']} от {h['date']} (сч. {h['accounting_date']}), папка {h['folder']}: "
                         f"{len(d['statements'])} статии, Дт {money(sum((st['debit'] for st in d['statements']), ZERO))}")
        lines.append("  Обороти по сметки:")
        accounts = sorted(turnover(parsed["documents"]).items())
        lines += [f"    {turnover_text(a, t)}" for a, t in accounts[:40]]
        if len(accounts) > 40:
            lines.append(f"    … и още {len(accounts) - 40} сметки")
    if parsed.get("protocol_numbers"):
        first, last = parsed["protocol_numbers"]
        lines.append(f"  Номера на протоколите: {first} – {last}; преди този файл последният протокол на "
                     f"клиента в Счетоводство Плюс трябва да е {protocol_number_before(first)}")
    if parsed.get("remarks"):
        lines.append(f"Забележки ({len(parsed['remarks'])}):")
        for r in parsed["remarks"]:
            lines.append(f"  ! {r}")
    if parsed["problems"]:
        lines.append(f"Проблеми ({len(parsed['problems'])}):")
        for p in parsed["problems"]:
            lines.append(f"  ✗ {p}")
    else:
        lines.append("  Всички статии се балансират; структурата е наред.")
    return "\n".join(lines)


def build(kind, data, profile=None, skip_invalid=False):
    fn = {"sales": build_sales, "purchases": build_purchases, "protocols": build_protocols}.get(kind)
    if fn is None:
        raise InputError(f"непознат вид „{kind}“ (sales, purchases или protocols)")
    return fn(data, profile=profile, skip_invalid=skip_invalid)
