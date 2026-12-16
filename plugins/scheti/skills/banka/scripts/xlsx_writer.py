#!/usr/bin/env python3
"""xlsx_writer — a small .xlsx writer on the standard library only.

The plugin's Excel files (the review of an import file, the partner checks) must
be written where only Python's standard library exists, so this module writes
the Office Open XML package itself. It knows what those files need and nothing
more: text, numbers, dates, a link (a HYPERLINK formula with its text), simple
formulas with a cached value, a few cell styles, column widths, frozen panes,
an autofilter and merged cells.

    wb = Workbook()
    ws = wb.add_sheet("Документи")
    head = wb.style(bold=True, fill="D9E1F2", wrap=True)
    ws.append(["№", "Сума"], style=head)
    ws.append([1, Decimal("1200.50")], styles=[None, wb.style(num_fmt="#,##0.00")])
    ws.widths[2] = 14
    ws.freeze = "A2"
    wb.save("out.xlsx")

Rows and columns are 1-based. A value is None, str, bool, int, float, Decimal,
datetime.date / datetime.datetime, Link or Formula.
"""
from __future__ import annotations

import datetime as _dt
import os
import re
import tempfile
import zipfile
from decimal import Decimal
from xml.sax.saxutils import escape

MAIN_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG_REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
MAX_TEXT = 32767                     # Excel's limit for one cell
MAX_ROWS = 1048576
MAX_COLS = 16384
_ILLEGAL = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f￾￿]")   # not allowed in XML 1.0
_ESCAPE_LIKE = re.compile(r"_(x[0-9A-Fa-f]{4}_)")                  # Excel reads _xHHHH_ as a character
_EPOCH = _dt.datetime(1899, 12, 30)
_BUILTIN_FORMATS = {"General": 0, "0": 1, "0.00": 2, "#,##0": 3, "#,##0.00": 4, "@": 49}


class Link:
    """A cell that opens a web page: =HYPERLINK(url; text)."""

    def __init__(self, url, text=None):
        self.url, self.text = str(url), str(text if text is not None else url)


class Formula:
    """A formula (without the leading =) and the value to show until Excel calculates it."""

    def __init__(self, formula, cached=None):
        self.formula, self.cached = str(formula).lstrip("="), cached


def col_letter(col):
    """1 → A, 26 → Z, 27 → AA."""
    s, n = "", int(col)
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def ref(row, col):
    return f"{col_letter(col)}{row}"


def _parse_ref(text):
    m = re.fullmatch(r"([A-Z]{1,3})(\d+)", text.strip().upper())
    if not m:
        raise ValueError(f"not a cell reference: {text!r}")
    col = 0
    for ch in m.group(1):
        col = col * 26 + ord(ch) - 64
    return int(m.group(2)), col


def _text(value):
    s = _ESCAPE_LIKE.sub(r"_x005F_\1", str(value))
    s = _ILLEGAL.sub("?", s)
    if len(s) > MAX_TEXT:
        s = s[:MAX_TEXT - 1] + "…"
    return escape(s)


def _formula_text(s):
    return '"' + str(s).replace('"', '""') + '"'


def _number(v):
    if isinstance(v, Decimal):
        if not v.is_finite():
            raise ValueError(f"not a finite number: {v}")
        s = format(v, "f")
        if "." in s:
            s = s.rstrip("0").rstrip(".")
        return s if s not in ("", "-0") else "0"
    if isinstance(v, float):
        if v != v or v in (float("inf"), float("-inf")):
            raise ValueError(f"not a finite number: {v}")
        return repr(v)
    return str(int(v))


def _serial(v):
    if isinstance(v, _dt.datetime):
        delta = v.replace(tzinfo=None) - _EPOCH
    else:
        delta = _dt.datetime(v.year, v.month, v.day) - _EPOCH
    serial = delta.days + delta.seconds / 86400
    return repr(serial) if isinstance(serial, float) and not serial.is_integer() else str(int(serial))


def _safe_sheet_name(name, taken):
    base = re.sub(r"[\[\]:*?/\\]", "_", str(name or "").strip()).strip("'") or "Лист"
    base = base[:31]
    candidate, n = base, 2
    while candidate.lower() in taken:
        suffix = f" ({n})"
        candidate = base[:31 - len(suffix)] + suffix
        n += 1
    taken.add(candidate.lower())
    return candidate


class Sheet:
    def __init__(self, book, name):
        self.book, self.name = book, name
        self.cells = {}            # row → {col: (value, style)}
        self.widths = {}           # col → width in characters
        self.heights = {}          # row → height in points
        self.freeze = None         # "C3": rows above 3 and columns left of C stay visible
        self.filter = None         # (header_row, first_col, last_col); the last row is the sheet's last
        self.merges = []
        self.tab_color = None
        self.choices = []          # (first_row, col, last_row, [options]): a drop-down list in those cells
        self._next = 1

    # -- writing -----------------------------------------------------------
    def set(self, row, col, value, style=None):
        if not (1 <= row <= MAX_ROWS and 1 <= col <= MAX_COLS):
            raise ValueError(f"cell outside the sheet: row {row}, column {col}")
        self.cells.setdefault(row, {})[col] = (value, style)
        self._next = max(self._next, row + 1)

    def choice(self, first_row, col, last_row, options):
        """A drop-down list (Excel's data validation) in one column, rows first_row..last_row."""
        options = [str(o) for o in options]
        text = ",".join(options)
        if not options or any("," in o or '"' in o for o in options) or len(text) > 255:
            raise ValueError(f"options for a drop-down list: no commas or quotes, 255 characters in all: {options}")
        self.choices.append((first_row, col, last_row, options))

    def append(self, values, style=None, styles=None, first_col=1):
        """Write a row below the last written one; returns its number. styles (a
        list) gives one style per value, style one for all."""
        row = self._next
        for i, v in enumerate(values):
            st = styles[i] if styles is not None and i < len(styles) and styles[i] is not None else style
            if v is None and st is None:
                continue
            self.set(row, first_col + i, v, st)
        self._next = row + 1
        return row

    def skip(self, rows=1):
        self._next += rows

    @property
    def next_row(self):
        return self._next

    @next_row.setter
    def next_row(self, row):
        self._next = int(row)

    def merge(self, row1, col1, row2, col2):
        if (row1, col1) != (row2, col2):
            self.merges.append(f"{ref(row1, col1)}:{ref(row2, col2)}")

    def auto_width(self, minimum=4, maximum=50, cols=None, from_row=1):
        """Widths from the longest text in each column (a rough measure, as Excel's own)."""
        longest = {}
        for r, row in self.cells.items():
            if r < from_row:
                continue
            for c, (v, _st) in row.items():
                if cols is not None and c not in cols:
                    continue
                longest[c] = max(longest.get(c, 0), _display_length(v))
        for c, n in longest.items():
            if c not in self.widths:
                self.widths[c] = max(minimum, min(maximum, n + 2))

    # -- XML ---------------------------------------------------------------
    def _last(self):
        rows = max(self.cells) if self.cells else 1
        cols = max((max(r) for r in self.cells.values() if r), default=1)
        return rows, cols

    def _cell_xml(self, row, col, value, style):
        r = ref(row, col)
        s = f' s="{style}"' if style else ""
        if value is None:
            return f'<c r="{r}"{s}/>'
        if isinstance(value, bool):
            return f'<c r="{r}"{s} t="b"><v>{int(value)}</v></c>'
        if isinstance(value, (int, float, Decimal)):
            return f'<c r="{r}"{s}><v>{_number(value)}</v></c>'
        if isinstance(value, (_dt.date, _dt.datetime)):
            if not style:
                s = f' s="{self.book.date_style(isinstance(value, _dt.datetime))}"'
            return f'<c r="{r}"{s}><v>{_serial(value)}</v></c>'
        if isinstance(value, Link):
            f = f"HYPERLINK({_formula_text(value.url)},{_formula_text(value.text)})"
            if not style:
                s = f' s="{self.book.link_style()}"'
            return f'<c r="{r}"{s} t="str"><f>{_text(f)}</f><v>{_text(value.text)}</v></c>'
        if isinstance(value, Formula):
            cached = value.cached
            if cached is None:
                return f'<c r="{r}"{s}><f>{_text(value.formula)}</f></c>'
            if isinstance(cached, (int, float, Decimal)) and not isinstance(cached, bool):
                return f'<c r="{r}"{s}><f>{_text(value.formula)}</f><v>{_number(cached)}</v></c>'
            return f'<c r="{r}"{s} t="str"><f>{_text(value.formula)}</f><v>{_text(cached)}</v></c>'
        return f'<c r="{r}"{s} t="inlineStr"><is><t xml:space="preserve">{_text(value)}</t></is></c>'

    def xml(self, selected=False):
        last_row, last_col = self._last()
        out = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n',
               f'<worksheet xmlns="{MAIN_NS}" xmlns:r="{REL_NS}">']
        if self.tab_color:
            out.append(f'<sheetPr><tabColor rgb="FF{self.tab_color}"/></sheetPr>')
        out.append(f'<dimension ref="A1:{ref(last_row, last_col)}"/>')
        view = '<sheetView workbookViewId="0"' + (' tabSelected="1"' if selected else "") + ">"
        if self.freeze:
            frow, fcol = _parse_ref(self.freeze)
            xs, ys = fcol - 1, frow - 1
            if xs or ys:
                pane = "bottomRight" if xs and ys else ("bottomLeft" if ys else "topRight")
                view += ("<pane" + (f' xSplit="{xs}"' if xs else "") + (f' ySplit="{ys}"' if ys else "")
                         + f' topLeftCell="{self.freeze}" activePane="{pane}" state="frozen"/>'
                         + f'<selection pane="{pane}" activeCell="{self.freeze}" sqref="{self.freeze}"/>')
        out.append(f"<sheetViews>{view}</sheetView></sheetViews>")
        out.append('<sheetFormatPr defaultRowHeight="15"/>')
        if self.widths:
            out.append("<cols>")
            for c in sorted(self.widths):
                out.append(f'<col min="{c}" max="{c}" width="{float(self.widths[c]):.2f}" customWidth="1"/>')
            out.append("</cols>")
        out.append("<sheetData>")
        for r in sorted(self.cells):
            row = self.cells[r]
            h = self.heights.get(r)
            out.append(f'<row r="{r}"' + (f' ht="{h}" customHeight="1"' if h else "") + ">")
            for c in sorted(row):
                v, st = row[c]
                out.append(self._cell_xml(r, c, v, st))
            out.append("</row>")
        out.append("</sheetData>")
        if self.filter:
            hr, c1, c2 = self.filter
            out.append(f'<autoFilter ref="{ref(hr, c1)}:{ref(max(last_row, hr), c2)}"/>')
        if self.merges:
            out.append(f'<mergeCells count="{len(self.merges)}">')
            out.extend(f'<mergeCell ref="{m}"/>' for m in self.merges)
            out.append("</mergeCells>")
        if self.choices:
            out.append(f'<dataValidations count="{len(self.choices)}">')
            for r1, c, r2, options in self.choices:
                out.append(f'<dataValidation type="list" allowBlank="1" showErrorMessage="1" '
                           f'errorTitle="{_text("Отговор")}" error="{_text("Изберете от списъка: " + ", ".join(options))}" '
                           f'sqref="{ref(r1, c)}:{ref(r2, c)}"><formula1>{_text(chr(34) + ",".join(options) + chr(34))}'
                           f'</formula1></dataValidation>')
            out.append("</dataValidations>")
        out.append('<pageMargins left="0.5" right="0.5" top="0.6" bottom="0.6" header="0.3" footer="0.3"/>')
        out.append("</worksheet>")
        return "".join(out)

    def filter_range(self):
        if not self.filter:
            return None
        last_row, _ = self._last()
        hr, c1, c2 = self.filter
        q = "'" + self.name.replace("'", "''") + "'"
        return (f"{q}!${col_letter(c1)}${hr}:${col_letter(c2)}${max(last_row, hr)}")


def _display_length(v):
    if v is None:
        return 0
    if isinstance(v, Link):
        return len(v.text)
    if isinstance(v, Formula):
        return _display_length(v.cached)
    if isinstance(v, (_dt.date, _dt.datetime)):
        return 10
    if isinstance(v, (int, float, Decimal)) and not isinstance(v, bool):
        s = _number(v)
        return len(s) + (len(s.split(".")[0]) - 1) // 3 + (3 if "." not in s else 0)
    return max((len(part) for part in str(v).split("\n")), default=0)


class Workbook:
    def __init__(self):
        self.sheets = []
        self._names = set()
        self._xfs = [None]          # index 0: the default style
        self._style_ids = {}
        self._fonts, self._fills, self._borders, self._formats = [], [], [], []

    def add_sheet(self, name):
        ws = Sheet(self, _safe_sheet_name(name, self._names))
        self.sheets.append(ws)
        return ws

    # -- styles ------------------------------------------------------------
    def style(self, bold=False, italic=False, color=None, size=None, underline=False, fill=None,
              num_fmt=None, wrap=False, halign=None, valign=None, border_bottom=False):
        """The index of a cell style; the same arguments give the same index.
        Colours are RRGGBB hex."""
        key = (bool(bold), bool(italic), (color or "").upper() or None, size, bool(underline),
               (fill or "").upper() or None, num_fmt, bool(wrap), halign, valign, bool(border_bottom))
        if key in self._style_ids:
            return self._style_ids[key]
        font = (key[0], key[1], key[2], key[3], key[4])
        if font not in self._fonts:
            self._fonts.append(font)
        if key[5] and key[5] not in self._fills:
            self._fills.append(key[5])
        if num_fmt and num_fmt not in _BUILTIN_FORMATS and num_fmt not in self._formats:
            self._formats.append(num_fmt)
        self._xfs.append(key)
        self._style_ids[key] = len(self._xfs) - 1
        return self._style_ids[key]

    def date_style(self, with_time=False):
        return self.style(num_fmt="dd.mm.yyyy hh:mm" if with_time else "dd.mm.yyyy")

    def link_style(self):
        return self.style(color="0563C1", underline=True)

    def _styles_xml(self):
        fonts = [(False, False, None, None, False)] + [f for f in self._fonts if f != (False, False, None, None, False)]
        fills = self._fills
        out = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n', f'<styleSheet xmlns="{MAIN_NS}">']
        if self._formats:
            out.append(f'<numFmts count="{len(self._formats)}">')
            for i, f in enumerate(self._formats):
                out.append(f'<numFmt numFmtId="{164 + i}" formatCode="{escape(f, {chr(34): "&quot;"})}"/>')
            out.append("</numFmts>")
        out.append(f'<fonts count="{len(fonts)}">')
        for bold, italic, color, size, underline in fonts:
            out.append("<font>" + ("<b/>" if bold else "") + ("<i/>" if italic else "") + ("<u/>" if underline else "")
                       + f'<sz val="{size or 11}"/>' + (f'<color rgb="FF{color}"/>' if color else "")
                       + '<name val="Calibri"/><family val="2"/></font>')
        out.append("</fonts>")
        out.append(f'<fills count="{2 + len(fills)}"><fill><patternFill patternType="none"/></fill>'
                   '<fill><patternFill patternType="gray125"/></fill>')
        for f in fills:
            out.append(f'<fill><patternFill patternType="solid"><fgColor rgb="FF{f}"/><bgColor indexed="64"/></patternFill></fill>')
        out.append("</fills>")
        out.append('<borders count="2"><border><left/><right/><top/><bottom/><diagonal/></border>'
                   '<border><left/><right/><top/><bottom style="thin"><color rgb="FF808080"/></bottom><diagonal/></border>'
                   "</borders>")
        out.append('<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>')
        out.append(f'<cellXfs count="{len(self._xfs)}"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>')
        for key in self._xfs[1:]:
            bold, italic, color, size, underline, fill, num_fmt, wrap, halign, valign, border = key
            font_id = fonts.index((bold, italic, color, size, underline))
            fill_id = 2 + fills.index(fill) if fill else 0
            fmt_id = _BUILTIN_FORMATS.get(num_fmt, 164 + self._formats.index(num_fmt) if num_fmt in self._formats else 0) \
                if num_fmt else 0
            attrs = (f'numFmtId="{fmt_id}" fontId="{font_id}" fillId="{fill_id}" borderId="{1 if border else 0}" xfId="0"'
                     + (' applyNumberFormat="1"' if fmt_id else "") + (' applyFont="1"' if font_id else "")
                     + (' applyFill="1"' if fill_id else "") + (' applyBorder="1"' if border else ""))
            align = ((f' horizontal="{halign}"' if halign else "") + (f' vertical="{valign}"' if valign else "")
                     + (' wrapText="1"' if wrap else ""))
            if align:
                out.append(f'<xf {attrs} applyAlignment="1"><alignment{align}/></xf>')
            else:
                out.append(f"<xf {attrs}/>")
        out.append("</cellXfs>")
        out.append('<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>')
        out.append("</styleSheet>")
        return "".join(out)

    # -- package -----------------------------------------------------------
    def _workbook_xml(self):
        out = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n',
               f'<workbook xmlns="{MAIN_NS}" xmlns:r="{REL_NS}">',
               '<bookViews><workbookView activeTab="0"/></bookViews><sheets>']
        for i, ws in enumerate(self.sheets, start=1):
            out.append(f'<sheet name="{escape(ws.name, {chr(34): "&quot;"})}" sheetId="{i}" r:id="rId{i}"/>')
        out.append("</sheets>")
        names = [(i, ws.filter_range()) for i, ws in enumerate(self.sheets) if ws.filter]
        if names:
            out.append("<definedNames>")
            for i, rng in names:
                out.append(f'<definedName name="_xlnm._FilterDatabase" localSheetId="{i}" hidden="1">{escape(rng)}</definedName>')
            out.append("</definedNames>")
        out.append('<calcPr calcId="191029" fullCalcOnLoad="1"/></workbook>')
        return "".join(out)

    def to_bytes(self):
        import io
        if not self.sheets:
            self.add_sheet("Лист1")
        n = len(self.sheets)
        now = _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        parts = {
            "[Content_Types].xml": (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
                '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                '<Default Extension="xml" ContentType="application/xml"/>'
                '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
                + "".join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" '
                          'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                          for i in range(1, n + 1))
                + '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
                '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
                '<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>'
                "</Types>"),
            "_rels/.rels": (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
                f'<Relationships xmlns="{PKG_REL_NS}">'
                '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
                '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>'
                '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>'
                "</Relationships>"),
            "docProps/core.xml": (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
                '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
                'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
                'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
                "<dc:creator>scheti</dc:creator>"
                f'<dcterms:created xsi:type="dcterms:W3CDTF">{now}</dcterms:created>'
                f'<dcterms:modified xsi:type="dcterms:W3CDTF">{now}</dcterms:modified>'
                "</cp:coreProperties>"),
            "docProps/app.xml": (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
                '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">'
                "<Application>scheti</Application></Properties>"),
            "xl/workbook.xml": self._workbook_xml(),
            "xl/_rels/workbook.xml.rels": (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
                f'<Relationships xmlns="{PKG_REL_NS}">'
                + "".join(f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
                          f'Target="worksheets/sheet{i}.xml"/>' for i in range(1, n + 1))
                + f'<Relationship Id="rId{n + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
                "</Relationships>"),
        }
        sheet_parts = {f"xl/worksheets/sheet{i}.xml": ws.xml(selected=(i == 1))
                       for i, ws in enumerate(self.sheets, start=1)}
        parts["xl/styles.xml"] = self._styles_xml()       # after the sheets: they may add styles
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for name in ("[Content_Types].xml", "_rels/.rels", "docProps/core.xml", "docProps/app.xml",
                         "xl/workbook.xml", "xl/_rels/workbook.xml.rels", "xl/styles.xml"):
                z.writestr(name, parts[name].encode("utf-8"))
            for name, xml in sheet_parts.items():
                z.writestr(name, xml.encode("utf-8"))
        return buf.getvalue()

    def save(self, path):
        """Write the workbook; the file appears whole or not at all. A file open in
        Excel cannot be replaced on Windows: that is a PermissionError."""
        data = self.to_bytes()
        folder = os.path.dirname(os.path.abspath(path)) or "."
        os.makedirs(folder, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".~scheti-", suffix=".xlsx", dir=folder)
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(data)
            os.replace(tmp, path)
        except BaseException:
            try:
                os.remove(tmp)
            except OSError:
                pass
            raise
        return path
