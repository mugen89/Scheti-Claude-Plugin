#!/usr/bin/env python3
"""tables — read any table the plugin is given: .xlsx/.xlsm, .xls, .csv, .txt.

    sheets = load("file.xlsx")            # [Sheet(name, rows)], rows = [[value, ...], ...]

Values are None, str, int, float, bool, datetime.date or datetime.datetime.
.xlsx uses openpyxl when it is installed and a small built-in reader when not;
.xls uses xlrd when it is installed and opens the file, else xls_reader.py (the
program's own .XLS reports always need the second). A file is read by what it
is, not by its name: an .xls that is really a web page with a table, an .xlsx or
text is read as that. Text files: the encoding (UTF-8, UTF-16, Windows-1251) and
the delimiter (; , TAB |) are detected; a file with no delimiter comes back as
one column of whole lines (fixed-width exports).
"""
from __future__ import annotations

import csv
import datetime as _dt
import io
import os
import re
import zipfile
import xml.etree.ElementTree as ET
from html.parser import HTMLParser


class Sheet:
    def __init__(self, name, rows, note=""):
        self.name, self.rows, self.note = name, rows, note

    @property
    def width(self):
        return max((len(r) for r in self.rows), default=0)

    def __repr__(self):
        return f"Sheet({self.name!r}, {len(self.rows)} rows × {self.width})"


class TableError(Exception):
    """A file that cannot be read. The message is Bulgarian."""


def col_letter(index):
    """0 → A, 25 → Z, 26 → AA."""
    s, n = "", index + 1
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def col_index(letters):
    """A → 0, AA → 26. None when it is not a column letter."""
    letters = letters.strip().upper()
    if not re.fullmatch(r"[A-Z]{1,3}", letters):
        return None
    n = 0
    for ch in letters:
        n = n * 26 + (ord(ch) - 64)
    return n - 1


def load(path, sheet=None):
    ext = os.path.splitext(path)[1].lower()
    if not os.path.exists(path):
        raise TableError(f"файлът не съществува: {path}")
    if ext in (".xlsx", ".xlsm", ".xltx"):
        sheets = _load_xlsx(path)
    elif ext in (".csv", ".txt", ".tsv", ".prn", ".dat", ""):
        sheets = [_load_text(path)]
    else:
        # Programs and banks export .xls that is really a web page or text: by content.
        with open(path, "rb") as f:
            head = f.read(2048)
        if head.startswith(b"PK"):
            sheets = _load_xlsx(path)
        elif head.startswith(b"\xd0\xcf\x11\xe0"):
            sheets = _load_xls(path)
        elif re.search(rb"<(!doctype html|html|table)", head.replace(b"\x00", b""), re.I):
            sheets = _load_html(path)
        else:
            sheets = [_load_text(path)]
    if sheet is not None:
        pick = [s for i, s in enumerate(sheets) if s.name == sheet or str(i) == str(sheet) or str(i + 1) == str(sheet)]
        if not pick:
            raise TableError(f"няма лист „{sheet}“; листовете са: " + ", ".join(s.name for s in sheets))
        return pick
    return sheets


# ----------------------------------------------------------------------------- xlsx

def _load_xlsx(path):
    try:
        import openpyxl  # noqa: F401
    except ImportError:
        return _load_xlsx_builtin(path)
    import openpyxl
    try:
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    except Exception as e:                                     # noqa: BLE001
        try:
            return _load_xlsx_builtin(path)
        except Exception:                                      # noqa: BLE001
            raise TableError(f"Excel файлът не може да се прочете: {e}")
    out = []
    for ws in wb.worksheets:
        rows = []
        for r in ws.iter_rows(values_only=True):
            rows.append(list(r))
        _trim(rows)
        out.append(Sheet(ws.title, rows))
    wb.close()
    return out


_NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
       "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
       "rel": "http://schemas.openxmlformats.org/package/2006/relationships"}
DATE_FORMAT_IDS = set(range(14, 23)) | set(range(27, 37)) | set(range(45, 48)) | set(range(50, 59))


def is_date_format(code):
    code = re.sub(r'"[^"]*"|\[[^\]]*\]|\\.', "", code or "").lower()
    return bool(re.search(r"[dmy]", code)) and not re.fullmatch(r"[#0.,% ]*", code)


def _load_xlsx_builtin(path):
    try:
        z = zipfile.ZipFile(path)
    except zipfile.BadZipFile:
        raise TableError("файлът не е валиден .xlsx (повреден или е друг формат)")
    names = set(z.namelist())

    def xml(name):
        return ET.fromstring(z.read(name))

    shared = []
    if "xl/sharedStrings.xml" in names:
        for si in xml("xl/sharedStrings.xml").findall("m:si", _NS):
            shared.append("".join(t.text or "" for t in si.iter("{%s}t" % _NS["m"])))
    date_styles = set()
    if "xl/styles.xml" in names:
        st = xml("xl/styles.xml")
        custom = {}
        nf = st.find("m:numFmts", _NS)
        if nf is not None:
            for f in nf.findall("m:numFmt", _NS):
                custom[int(f.get("numFmtId"))] = f.get("formatCode")
        xfs = st.find("m:cellXfs", _NS)
        if xfs is not None:
            for i, xf in enumerate(xfs.findall("m:xf", _NS)):
                fid = int(xf.get("numFmtId", "0"))
                if fid in DATE_FORMAT_IDS or (fid in custom and is_date_format(custom[fid])):
                    date_styles.add(i)
    wbx = xml("xl/workbook.xml")
    pr = wbx.find("m:workbookPr", _NS)
    epoch = _dt.datetime(1904, 1, 1) if pr is not None and pr.get("date1904") in ("1", "true") else _dt.datetime(1899, 12, 30)
    rels = {}
    for r in xml("xl/_rels/workbook.xml.rels").findall("rel:Relationship", _NS):
        rels[r.get("Id")] = r.get("Target")
    out = []
    for s in wbx.find("m:sheets", _NS).findall("m:sheet", _NS):
        target = rels.get(s.get("{%s}id" % _NS["r"]), "")
        target = target.lstrip("/")
        if not target.startswith("xl/"):
            target = "xl/" + target
        rows_by_index = {}
        root = xml(target)
        for row in root.iter("{%s}row" % _NS["m"]):
            r_idx = int(row.get("r")) - 1 if row.get("r") else len(rows_by_index)
            cells = {}
            for c in row.findall("m:c", _NS):
                ref = c.get("r") or ""
                ci = col_index(re.sub(r"\d", "", ref)) if ref else len(cells)
                t = c.get("t")
                v = c.find("m:v", _NS)
                val = None
                if t == "s" and v is not None:
                    val = shared[int(v.text)]
                elif t == "inlineStr":
                    val = "".join(x.text or "" for x in c.iter("{%s}t" % _NS["m"]))
                elif t == "str":
                    val = v.text if v is not None else ""
                elif t == "b" and v is not None:
                    val = v.text == "1"
                elif t == "e":
                    val = v.text if v is not None else None
                elif v is not None and v.text is not None:
                    num = float(v.text)
                    if int(c.get("s", "0")) in date_styles and 0 < num < 2958466:
                        val = epoch + _dt.timedelta(days=num)
                        if val.time() == _dt.time(0):
                            val = val.date()
                    else:
                        val = int(num) if num.is_integer() and "E" not in v.text.upper() and "." not in v.text else num
                cells[ci] = val
            if cells:
                rows_by_index[r_idx] = cells
        n_rows = max(rows_by_index) + 1 if rows_by_index else 0
        width = max((max(c) + 1 for c in rows_by_index.values()), default=0)
        rows = [[rows_by_index.get(i, {}).get(j) for j in range(width)] for i in range(n_rows)]
        _trim(rows)
        out.append(Sheet(s.get("name"), rows, note="(вграден четец на .xlsx)"))
    return out


# ----------------------------------------------------------------------------- xls

def _load_xls(path):
    try:
        import xlrd
        book = xlrd.open_workbook(path)
    except Exception:                                          # noqa: BLE001 — no xlrd, or a file it refuses
        import xls_reader
        try:
            sheets = xls_reader.read(path)
        except xls_reader.XlsError as e:
            raise TableError(f".xls файлът не може да се прочете: {e}")
        out = []
        for name, rows in sheets:
            _trim(rows)
            out.append(Sheet(name, rows))
        return out
    import xls_reader
    out = []
    for sh in book.sheets():
        rows = []
        for r in range(sh.nrows):
            row = []
            for c in range(sh.ncols):
                cell = sh.cell(r, c)
                if cell.ctype == xlrd.XL_CELL_EMPTY or cell.ctype == xlrd.XL_CELL_BLANK:
                    row.append(None)
                elif cell.ctype == xlrd.XL_CELL_DATE:
                    try:
                        d = xlrd.xldate.xldate_as_datetime(cell.value, book.datemode)
                        row.append(d.date() if d.time() == _dt.time(0) else d)
                    except Exception:                          # noqa: BLE001
                        row.append(cell.value)
                elif cell.ctype == xlrd.XL_CELL_NUMBER:
                    v = cell.value
                    row.append(int(v) if float(v).is_integer() else v)
                elif cell.ctype == xlrd.XL_CELL_BOOLEAN:
                    row.append(bool(cell.value))
                elif cell.ctype == xlrd.XL_CELL_ERROR:
                    row.append(xls_reader.ERROR_TEXT.get(cell.value, "#N/A"))
                else:
                    row.append(cell.value)
            rows.append(row)
        _trim(rows)
        out.append(Sheet(sh.name, rows))
    return out


# ----------------------------------------------------------------------------- html

class _HtmlTables(HTMLParser):
    """The rows of the tables in a web page; a cell over several columns fills them with blanks."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables, self._open, self._cell = [], [], None

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self._open.append([])
            self.tables.append(self._open[-1])
        elif tag == "tr" and self._open:
            self._end_cell()
            self._open[-1].append([])
        elif tag in ("td", "th") and self._open:
            self._end_cell()
            if not self._open[-1]:
                self._open[-1].append([])
            span = dict(attrs).get("colspan") or "1"
            self._cell = ([], int(span) if span.isdigit() else 1)
        elif tag == "br" and self._cell:
            self._cell[0].append(" ")

    def handle_endtag(self, tag):
        if tag in ("td", "th", "tr"):
            self._end_cell()
        elif tag == "table" and self._open:
            self._end_cell()
            self._open.pop()

    def handle_data(self, data):
        if self._cell:
            self._cell[0].append(data)

    def _end_cell(self):
        if self._cell and self._open and self._open[-1]:
            text = " ".join("".join(self._cell[0]).split())
            self._open[-1][-1].extend([text or None] + [None] * (self._cell[1] - 1))
        self._cell = None


def _load_html(path):
    text, enc = read_text(path)
    parser = _HtmlTables()
    parser.feed(text)
    parser.close()
    out = []
    for i, rows in enumerate(parser.tables, start=1):
        _trim(rows)
        if rows:
            out.append(Sheet(f"таблица {i}", rows, note=f"(уеб страница, {enc})"))
    if not out:
        raise TableError("файлът е уеб страница без таблица")
    return out


# ----------------------------------------------------------------------------- text

def read_text(path):
    """(text, encoding name) — BOM, then strict UTF-8, then Windows-1251."""
    with open(path, "rb") as f:
        raw = f.read()
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw[3:].decode("utf-8", errors="replace"), "UTF-8 (BOM)"
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16", errors="replace"), "UTF-16"
    try:
        return raw.decode("utf-8"), "UTF-8"
    except UnicodeDecodeError:
        return raw.decode("cp1251", errors="replace"), "Windows-1251"


def _load_text(path):
    text, enc = read_text(path)
    lines = text.splitlines()
    sample = [l for l in lines[:60] if l.strip()]
    best, best_score = None, 0
    for d in (";", "\t", ",", "|"):
        counts = [l.count(d) for l in sample]
        if not counts or max(counts) == 0:
            continue
        top = max(set(counts), key=counts.count)
        score = counts.count(top) * top if top else 0
        if score > best_score:
            best, best_score = d, score
    if best is None:
        rows = [[l] for l in lines]
        _trim(rows)
        return Sheet(os.path.basename(path), rows, note=f"{enc}, без разделител (всеки ред е една клетка)")
    rows = [list(r) for r in csv.reader(io.StringIO(text), delimiter=best)]
    rows = [[(c if c.strip() != "" else None) for c in r] for r in rows]
    _trim(rows)
    shown = {"\t": "TAB"}.get(best, best)
    return Sheet(os.path.basename(path), rows, note=f"{enc}, разделител „{shown}“")


def _trim(rows):
    """Drop trailing empty rows and the empty tail of every row."""
    for r in rows:
        while r and (r[-1] is None or (isinstance(r[-1], str) and not r[-1].strip())):
            r.pop()
    while rows and not rows[-1]:
        rows.pop()
