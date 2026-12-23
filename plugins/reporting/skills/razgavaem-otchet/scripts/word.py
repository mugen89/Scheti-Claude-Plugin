#!/usr/bin/env python3
"""word — a Word document (.docx) on the standard library: written, and read back after somebody worked in it.

Writing (Document): titles, headings, paragraphs, tables of figures, pairs and small grids, in one look — the styles
„Число“, „Число друго“, „Число сбор“ … hold the font and the colour, so a figure typed by hand looks as the others do,
and nothing is aligned with spaces.

What has to be found again is marked, each in the way that survives an edit in Word:
  a paragraph   a hidden bookmark (mark): it holds nothing, or is gone, when the paragraph is deleted;
  a place       a content control with a tag (Field): the text in it can be typed over, and it is found by its tag;
  a table       a content control around it (tag): its rows may be added, deleted and moved. Word drops the control when a
                row is added at the end, so a bookmark in the first cell says the same.
The document also carries what was written there, as short hashes in a part of its own (customXml): so read() can tell
what somebody changed from what was so, without the document holding its own earlier text — it may be published.

Reading (read): the paragraphs, the tables and the comments in their order, deleted text of tracked changes left out,
each place by its tag, and changed(…) for each mark.

    doc = Document("Приложение", footer="Фирма ООД")
    doc.heading(1, "Информация")
    doc.text(["Срокът е ", Field("срок", "[срок]", open=True), " дни."], mark="1-а")
    doc.save("….docx")
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import io
import os
import re
import sys
import tempfile
import zipfile
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape

_HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (os.path.join(_HERE, "..", "..", "engine"), _HERE):        # scheti_engine: beside it in a plugin, ../../engine here
    if os.path.exists(_p):
        sys.path.insert(0, os.path.abspath(_p))
import scheti_engine as E  # noqa: E402

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
W15_NS = "http://schemas.microsoft.com/office/word/2012/wordml"
MC_NS = "http://schemas.openxmlformats.org/markup-compatibility/2006"
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
OWN_NS = "urn:scheti:marks"
XML = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
ROOT = (f'xmlns:w="{W_NS}" xmlns:r="{R_NS}" xmlns:mc="{MC_NS}" xmlns:w15="{W15_NS}" mc:Ignorable="w15"')

FONT, FALLBACK = "Roboto", "Calibri"
NAVY, BLUE, GREY, DARK, LINE, HAIR = "15308F", "1B9DD9", "7F7F7F", "595959", "BFC5D2", "DDE3EC"
CM = 567                                            # twips
WIDTH = 17.0                                        # of the text, in centimetres
AUTHOR = "Claude"
BULLET = "– "
NBSP = "\u00a0"
MAX_PART = 60_000_000                               # a part of a returned file, unpacked


# ----------------------------------------------------------------------------- what a paragraph is made of
class Run:
    """A piece of text with its look."""

    def __init__(self, text, bold=None, italic=None, color=None, size=None, fill=False):
        self.text, self.bold, self.italic, self.color, self.size, self.fill = str(text), bold, italic, color, size, fill


class Field(Run):
    """A place found again by its tag. open: nobody has answered it — a click selects the whole of it; fill: yellow;
    options: a list to choose from, where another text can be typed too; hidden: a place of the document's own, without
    a frame around it; note: the comment beside it."""

    def __init__(self, tag, text, title="", open=False, fill=False, options=None, note="", hidden=False, bold=None,
                 italic=None, color=None, size=None):
        super().__init__(text, bold, italic, color, size, fill or open)
        self.tag, self.title, self.open, self.options = tag, title, open, options
        self.note, self.hidden = note, hidden


def flat(text):
    """A text to compare: without the differences Word makes by itself."""
    text = str(text).replace(NBSP, " ").replace("\u00ad", "").replace("\u2011", "-")
    return re.sub(r"\s+", " ", text).strip()


def digest(text):
    return hashlib.sha256(flat(text).encode("utf-8")).hexdigest()[:12]


NOT_XML = re.compile("[^\t\n\r\u0020-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]")


def clean(text):
    """Without what an XML document cannot hold."""
    return NOT_XML.sub("", str(text))


# ----------------------------------------------------------------------------- the styles
def _style(name, ppr="", rpr="", based="Normal", ident=None, kind="paragraph", extra=""):
    ident = ident or name
    custom = "" if ident in ("Normal", "Heading1", "Heading2", "Footer", "CommentText", "CommentReference") else ' w:customStyle="1"'
    return (f'<w:style w:type="{kind}"{custom} w:styleId="{ident}"><w:name w:val="{name}"/>'
            + (f'<w:basedOn w:val="{based}"/>' if based and ident != "Normal" else "") + extra
            + (f"<w:pPr>{ppr}</w:pPr>" if ppr else "") + (f"<w:rPr>{rpr}</w:rPr>" if rpr else "") + "</w:style>")


def _spacing(before=0, after=0, line=None):
    rule = f' w:line="{line}" w:lineRule="auto"' if line else ""
    return f'<w:spacing w:before="{round(before * 20)}" w:after="{round(after * 20)}"{rule}/>'


def _fonts():
    return f'<w:rFonts w:ascii="{FONT}" w:hAnsi="{FONT}" w:cs="{FONT}" w:eastAsia="{FONT}"/>'


def _look(bold=None, italic=None, color=None, size=None, fill=False):
    """The properties of a run, in the order the schema wants them."""
    out = []
    if bold is not None:
        out.append("<w:b/>" if bold else '<w:b w:val="0"/>')
    if italic is not None:
        out.append("<w:i/>" if italic else '<w:i w:val="0"/>')
    if color:
        out.append(f'<w:color w:val="{color}"/>')
    if size:
        out.append(f'<w:sz w:val="{round(size * 2)}"/><w:szCs w:val="{round(size * 2)}"/>')
    if fill:
        out.append('<w:highlight w:val="yellow"/>')
    return "".join(out)


ROW, SUB, SUM, GROUP = "Данни ред", "Данни подред", "Данни сбор", "Данни група"
NUM, OTHER, TOTAL, HEAD, HEAD_OTHER = "Число", "Число друго", "Число сбор", "Колона", "Колона друга"
KEY, VALUE, LEAD, GAP, TITLE, SUBTITLE = "Данни име", "Данни стойност", "Точка", "Разстояние", "Заглавие", "Подзаглавие"


def _ident(name):
    return name.replace(" ", "")


def _styles():
    q = "<w:qFormat/>"

    def cell(name, right=False, left=0.0, before=2.0, **look):
        ppr = (_spacing(before, 2, 240) + (f'<w:ind w:left="0" w:right="85" w:firstLine="0"/><w:jc w:val="right"/>' if right
                                           else f'<w:ind w:left="{round(left * CM)}" w:firstLine="0"/><w:jc w:val="left"/>'))
        return _style(name, ppr, _look(**{"size": 9.5, "bold": False, **look}), ident=_ident(name), extra=q)
    return (f"{XML}<w:styles {ROOT}><w:docDefaults><w:rPrDefault><w:rPr>{_fonts()}<w:sz w:val=\"20\"/><w:szCs w:val=\"20\"/>"
            '<w:lang w:val="bg-BG" w:eastAsia="en-US" w:bidi="ar-SA"/></w:rPr></w:rPrDefault><w:pPrDefault/></w:docDefaults>'
            '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:qFormat/><w:pPr>'
            f'<w:widowControl/>{_spacing(0, 4, 259)}<w:jc w:val="both"/></w:pPr></w:style>'
            '<w:style w:type="character" w:default="1" w:styleId="DefaultParagraphFont"><w:name w:val="Default Paragraph '
            'Font"/><w:uiPriority w:val="1"/><w:semiHidden/></w:style>'
            '<w:style w:type="table" w:default="1" w:styleId="TableNormal"><w:name w:val="Normal Table"/><w:uiPriority '
            'w:val="99"/><w:semiHidden/><w:tblPr><w:tblInd w:w="0" w:type="dxa"/><w:tblCellMar><w:left w:w="0" w:type="dxa"/>'
            '<w:right w:w="0" w:type="dxa"/></w:tblCellMar></w:tblPr></w:style>'
            + _style("heading 1", '<w:keepNext/>' + _spacing(18, 5, 240) + '<w:jc w:val="left"/><w:outlineLvl w:val="0"/>',
                     _look(True, color=NAVY, size=12), ident="Heading1", extra='<w:next w:val="Normal"/>' + q)
            + _style("heading 2", '<w:keepNext/>' + _spacing(11, 3, 240) + '<w:jc w:val="left"/><w:outlineLvl w:val="1"/>',
                     _look(True, color="000000", size=11), ident="Heading2", extra='<w:next w:val="Normal"/>' + q)
            + _style(TITLE, _spacing(0, 2, 240) + '<w:jc w:val="center"/>', _look(True, color=NAVY, size=16), ident=TITLE, extra=q)
            + _style(SUBTITLE, _spacing(0, 2, 240) + '<w:jc w:val="center"/>', _look(size=11), ident=SUBTITLE, extra=q)
            + _style(LEAD, _spacing(0, 2, 259) + '<w:ind w:left="510" w:hanging="227"/>', ident=LEAD, extra=q)
            + _style(GAP, '<w:spacing w:before="0" w:after="0" w:line="140" w:lineRule="exact"/>', _look(size=2), ident=GAP)
            + cell(ROW, left=0.3) + cell(SUB, left=0.75) + cell(SUM, left=0.3, bold=True)
            + cell(GROUP, left=0.3, bold=True, before=5)
            + cell(NUM, True) + cell(OTHER, True, color=DARK) + cell(TOTAL, True, bold=True)
            + cell(HEAD, True, bold=True, color=NAVY, size=9) + cell(HEAD_OTHER, True, bold=True, color=GREY, size=9)
            + cell(KEY, before=1.5, color=GREY) + cell(VALUE, before=1.5, size=10)
            + _style("footer", '<w:tabs><w:tab w:val="right" w:pos="9639"/></w:tabs>' + _spacing(4, 0, 240) + '<w:jc w:val="left"/>',
                     _look(color=GREY, size=8), ident="Footer")
            + _style("annotation text", _spacing(0, 2, 240) + '<w:jc w:val="left"/>', _look(size=9), ident="CommentText")
            + '<w:style w:type="character" w:styleId="CommentReference"><w:name w:val="annotation reference"/><w:rPr>'
              '<w:sz w:val="16"/><w:szCs w:val="16"/></w:rPr></w:style></w:styles>')


# ----------------------------------------------------------------------------- the document
class Document:
    """The blocks in their order; save() writes the file."""

    def __init__(self, title="", footer="", about=""):
        self.title, self.footer_text, self.about = title, footer, about
        self.body, self.notes = [], []
        self.marks = []                             # [(kind, name, hash, state)] — the part with the hashes
        self._ids = 0

    # -- inside a paragraph ------------------------------------------------------------
    def _next(self):
        self._ids += 1
        return self._ids

    def _text(self, text, look):
        """The runs of a text: a line break and a tab inside it are Word's own."""
        out = []
        for piece in re.split(r"(\n|\t)", clean(text)):
            if piece == "\n":
                out.append("<w:br/>")
            elif piece == "\t":
                out.append("<w:tab/>")
            elif piece:
                out.append(f'<w:t xml:space="preserve">{escape(piece)}</w:t>')
        return f"<w:r>{f'<w:rPr>{look}</w:rPr>' if look else ''}{''.join(out)}</w:r>" if out else ""

    def _field(self, f):
        look = _look(f.bold, f.italic, f.color, f.size)
        chosen = "".join(f'<w:listItem w:displayText="{escape(clean(o), QUOTE)}" w:value="{escape(clean(o), QUOTE)}"/>'
                         for o in dict.fromkeys(f.options or []))
        return ("<w:sdt><w:sdtPr>" + (f"<w:rPr>{look}</w:rPr>" if look else "")
                + (f'<w:alias w:val="{escape(clean(f.title)[:60], QUOTE)}"/>' if f.title else "")
                + f'<w:tag w:val="{escape(f.tag[:64], QUOTE)}"/><w:id w:val="{100000 + self._next()}"/>'
                + ("<w:showingPlcHdr/>" if f.open else "")
                + ('<w15:appearance w15:val="hidden"/>' if f.hidden else "")
                + (f"<w:comboBox>{chosen}</w:comboBox>" if chosen else '<w:text w:multiLine="1"/>')
                + "</w:sdtPr><w:sdtContent>" + self._text(f.text or " ", look + ('<w:highlight w:val="yellow"/>' if f.fill else ""))
                + "</w:sdtContent></w:sdt>")

    def _comment(self, xml, text):
        n = len(self.notes)
        self.notes.append(text)
        return (f'<w:commentRangeStart w:id="{n}"/>{xml}<w:commentRangeEnd w:id="{n}"/><w:r><w:rPr><w:rStyle '
                f'w:val="CommentReference"/></w:rPr><w:commentReference w:id="{n}"/></w:r>')

    def inline(self, parts, note=""):
        """The XML of a paragraph's parts: texts, Runs and Fields; note: a comment on the whole."""
        out = []
        for p in [parts] if isinstance(parts, (str, Run)) else parts:
            if isinstance(p, Field):
                xml = self._field(p)
                self.marks.append(("f", p.tag, digest(p.text), "!" if p.open else "?" if p.fill else ""))
                out.append(self._comment(xml, p.note) if p.note else xml)
            elif isinstance(p, Run):
                out.append(self._text(p.text, _look(p.bold, p.italic, p.color, p.size, p.fill)))
            else:
                out.append(self._text(p, ""))
        xml = "".join(out)
        return self._comment(xml, note) if note else xml

    def _paragraph(self, xml, style="", mark="", keep=False):
        ppr = (f'<w:pStyle w:val="{_ident(style)}"/>' if style else "") + ("<w:keepNext/>" if keep else "")
        if mark:
            n = self._next()
            xml = f'<w:bookmarkStart w:id="{n}" w:name="{bookmark(mark)}"/>{xml}<w:bookmarkEnd w:id="{n}"/>'
        return f"<w:p>{f'<w:pPr>{ppr}</w:pPr>' if ppr else ''}{xml}</w:p>"

    # -- the blocks --------------------------------------------------------------------
    def heads(self, first, *others, note=""):
        """The title of the document and what is under it."""
        self.body.append(self._paragraph(self.inline(first, note), TITLE))
        for text in others:
            self.body.append(self._paragraph(self.inline(text), SUBTITLE))
        self.gap()

    def heading(self, level, text, mark=""):
        self.body.append(self._paragraph(self.inline(text), f"Heading{level}", mark))

    def text(self, parts, mark="", bullet=False, keep=False, note="", state=""):
        """A paragraph. mark: its name, for reading it back; state: „?“ when its own wording is still to be confirmed."""
        xml = self.inline(([BULLET] if bullet else []) + ([parts] if isinstance(parts, (str, Run)) else list(parts)), note)
        self.body.append(self._paragraph(xml, LEAD if bullet else "", mark, keep))
        if mark:
            self.marks.append(("p", mark, digest((BULLET if bullet else "") + plain(parts)), state))

    def gap(self):
        self.body.append(self._paragraph("", GAP))

    def _cell(self, width, xml, style, keep=False, borders="", span=1, mark="", room=False):
        """A cell; room: 2 mm are left free at its right, so that a long text does not touch the next one."""
        return (f'<w:tc><w:tcPr><w:tcW w:w="{width}" w:type="dxa"/>' + (f'<w:gridSpan w:val="{span}"/>' if span > 1 else "")
                + (f"<w:tcBorders>{borders}</w:tcBorders>" if borders else "")
                + ('<w:tcMar><w:right w:w="113" w:type="dxa"/></w:tcMar>' if room else "") + '<w:vAlign w:val="center"/></w:tcPr>'
                + self._paragraph(xml, style, mark, keep) + "</w:tc>")

    def _table(self, tag, widths, rows, title=""):
        """A table in its content control; rows: [[cell xml]]."""
        grid = [round(w * CM) for w in widths]
        xml = ('<w:tbl><w:tblPr><w:tblW w:w="{}" w:type="dxa"/><w:tblInd w:w="0" w:type="dxa"/><w:tblLayout w:type="fixed"/>'
               '<w:tblCellMar><w:left w:w="0" w:type="dxa"/><w:right w:w="0" w:type="dxa"/></w:tblCellMar></w:tblPr><w:tblGrid>{}'
               "</w:tblGrid>{}</w:tbl>").format(sum(grid), "".join(f'<w:gridCol w:w="{w}"/>' for w in grid), "".join(
                   f"<w:tr><w:trPr><w:cantSplit/>{'<w:tblHeader/>' if head else ''}</w:trPr>{''.join(cells)}</w:tr>"
                   for head, cells in rows))
        if tag:
            xml = ("<w:sdt><w:sdtPr>" + (f'<w:alias w:val="{escape(clean(title)[:60], QUOTE)}"/>' if title else "")
                   + f'<w:tag w:val="{escape(tag[:64], QUOTE)}"/><w:id w:val="{100000 + self._next()}"/>'
                   f'<w15:appearance w15:val="hidden"/></w:sdtPr><w:sdtContent>{xml}</w:sdtContent></w:sdt>')
        self.body.append(xml)
        self.gap()

    def figures(self, tag, unit, columns, rows, current=0, title="", note="", width=None):
        """A table of figures. columns: the heads; current: the column that is this year's; rows: [(kind, label, cells)] —
        kind: „“ a row, „-“ a part of the row above, „h“ a group's name, „=“ a sum; label and cells: a text, or parts.
        A fourth item of a row is the mark of its label: the row is found by it, and so is another wording of it."""
        n = len(columns)
        width = width or 2.1
        widths = [round(CM * w) for w in ([9.4 if n == 2 else WIDTH - width * n] + [width] * n)]
        accent = f'<w:left w:val="single" w:sz="18" w:space="0" w:color="{BLUE}"/>'
        name = ([Run(title + "  ", True, color=NAVY)] if title else []) + [Run(unit, False, True, GREY, 8.5)]
        out = [(True, [self._cell(widths[0], self.inline(name, note), ROW, True, accent, mark=f"t:{tag}")]
                + [self._cell(w, self.inline(c), HEAD if j == current else HEAD_OTHER, True)
                   for j, (c, w) in enumerate(zip(columns, widths[1:]))])]
        rows = [(*r, "")[:4] for r in rows]
        for i, (kind, label, cells, mark) in enumerate(rows):
            last, after = i == len(rows) - 1, rows[i + 1][0] if i + 1 < len(rows) else None
            top = f'<w:top w:val="single" w:sz="6" w:space="0" w:color="{NAVY}"/>' if kind == "=" and len(rows) > 1 else ""
            hair = "" if kind in ("=", "h") or after in ("=", None) else (
                f'<w:bottom w:val="single" w:sz="2" w:space="0" w:color="{HAIR}"/>')
            line = [self._cell(widths[0], self.inline(label), {"=": SUM, "h": GROUP, "-": SUB}.get(kind, ROW), not last,
                               top + accent + hair, 1 + n if kind == "h" else 1, mark)]
            if mark:
                self.marks.append(("p", mark, digest(plain(label)), ""))
            for j, w in enumerate(widths[1:] if kind != "h" else []):
                line.append(self._cell(w, self.inline(cells[j]), TOTAL if kind == "=" else NUM if j == current else OTHER,
                                       not last, top + hair))
            out.append((False, line))
        self._table(tag, [w / CM for w in widths], out, title)
        self.marks.append(("t", tag, digest(cells_text([[label, *cells] for _, label, cells, _ in rows])), ""))

    def pairs(self, tag, rows, key=4.6, state="", note=""):
        """A table „name — value“: [(name, value)], each a text or parts."""
        widths = [round(CM * key), round(CM * (WIDTH - key))]
        out = [(False, [self._cell(widths[0], self.inline(k, note if not i else ""), KEY, i < len(rows) - 1, mark="" if i or not tag else f"t:{tag}"),
                        self._cell(widths[1], self.inline(v), VALUE, i < len(rows) - 1)]) for i, (k, v) in enumerate(rows)]
        self._table(tag, [w / CM for w in widths], out)
        if tag:
            self.marks.append(("t", tag, digest(cells_text(rows)), state))

    def grid(self, tag, heads, rows, widths, state="", note=""):
        """A small table with a line under its heads; rows: [[a text, or parts]]."""
        w = [round(CM * x) for x in widths]
        under = f'<w:bottom w:val="single" w:sz="6" w:space="0" w:color="{NAVY}"/>'
        hair = f'<w:bottom w:val="single" w:sz="2" w:space="0" w:color="{HAIR}"/>'
        out = [(True, [self._cell(x, self.inline(Run(h, True, color=NAVY, size=9), note if not j else ""), VALUE, True, under,
                                  mark="" if j or not tag else f"t:{tag}", room=j < len(w) - 1)
                       for j, (h, x) in enumerate(zip(heads, w))])]
        out += [(False, [self._cell(x, self.inline(c), VALUE, False, hair, room=j < len(w) - 1) for j, (c, x) in enumerate(zip(row, w))])
                for row in rows]
        self._table(tag, widths, out)
        if tag:
            self.marks.append(("t", tag, digest(cells_text(rows)), state))

    def signatures(self, *people):
        """[(what somebody signs as, the name)] side by side."""
        w = [round(CM * WIDTH / len(people))] * len(people)
        self.gap()
        self._table("", [x / CM for x in w], [
            (False, [self._cell(x, self.inline(Run(role + ":", True)), VALUE, True) for (role, _), x in zip(people, w)]),
            (False, [self._cell(x, "", VALUE, True) for x in w]),
            (False, [self._cell(x, self.inline(name), VALUE) for (_, name), x in zip(people, w)])])

    # -- the file ----------------------------------------------------------------------
    def _footer(self):
        look = _look(color=GREY, size=8)

        def field(name):
            return (f'<w:r><w:rPr>{look}</w:rPr><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:rPr>{look}</w:rPr><w:instrText '
                    f'xml:space="preserve"> {name} </w:instrText></w:r><w:r><w:rPr>{look}</w:rPr><w:fldChar '
                    f'w:fldCharType="separate"/></w:r><w:r><w:rPr>{look}</w:rPr><w:t>1</w:t></w:r><w:r><w:rPr>{look}</w:rPr>'
                    '<w:fldChar w:fldCharType="end"/></w:r>')
        line = f'<w:pBdr><w:top w:val="single" w:sz="4" w:space="2" w:color="{LINE}"/></w:pBdr>'
        return (f'{XML}<w:ftr {ROOT}><w:p><w:pPr><w:pStyle w:val="Footer"/>{line}</w:pPr>'
                + self._text(self.footer_text, look) + f"<w:r><w:rPr>{look}</w:rPr><w:tab/></w:r>" + self._text("стр. ", look)
                + field("PAGE") + self._text(" от ", look) + field("NUMPAGES") + "</w:p></w:ftr>")

    def _comments(self, now):
        out = []
        for n, text in enumerate(self.notes):
            lines = "".join('<w:p><w:pPr><w:pStyle w:val="CommentText"/></w:pPr>' + (
                '<w:r><w:rPr><w:rStyle w:val="CommentReference"/></w:rPr><w:annotationRef/></w:r>' if not i else "")
                + self._text(line, "") + "</w:p>" for i, line in enumerate(str(text).split("\n")))
            out.append(f'<w:comment w:id="{n}" w:author="{AUTHOR}" w:date="{now}" w:initials="C">{lines}</w:comment>')
        return f"{XML}<w:comments {ROOT}>{''.join(out)}</w:comments>"

    def to_bytes(self):
        now = _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        page = ('<w:sectPr><w:footerReference w:type="default" r:id="rId3"/><w:pgSz w:w="11906" w:h="16838"/><w:pgMar '
                'w:top="1020" w:right="1134" w:bottom="1020" w:left="1134" w:header="680" w:footer="510" w:gutter="0"/></w:sectPr>')
        document = f"{XML}<w:document {ROOT}><w:body>{''.join(self.body)}{page}</w:body></w:document>"
        marks = "".join(f'<m k="{k}" n="{escape(n, QUOTE)}" h="{h}"' + (f' s="{s}"' if s else "") + "/>"
                        for k, n, h, s in self.marks)
        office = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
        types = "application/vnd.openxmlformats-officedocument.wordprocessingml"
        parts = [
            ("[Content_Types].xml", (
                f'{XML}<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" '
                'ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" '
                'ContentType="application/xml"/>' + "".join(
                    f'<Override PartName="/word/{name}.xml" ContentType="{types}.{kind}+xml"/>' for name, kind in (
                        ("document", "document.main"), ("styles", "styles"), ("settings", "settings"), ("fontTable", "fontTable"),
                        ("footer1", "footer"), ("comments", "comments")))
                + '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
                '<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>'
                '<Override PartName="/customXml/itemProps1.xml" ContentType="application/vnd.openxmlformats-officedocument.customXmlProperties+xml"/>'
                "</Types>")),
            ("_rels/.rels", (
                f'{XML}<Relationships xmlns="{REL_NS}"><Relationship Id="rId1" Type="{office}/officeDocument" Target="word/document.xml"/>'
                '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" '
                f'Target="docProps/core.xml"/><Relationship Id="rId3" Type="{office}/extended-properties" Target="docProps/app.xml"/>'
                "</Relationships>")),
            ("docProps/core.xml", (
                f'{XML}<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
                'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
                f'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"><dc:title>{escape(clean(self.title))}</dc:title>'
                f'<dc:creator>scheti</dc:creator><dcterms:created xsi:type="dcterms:W3CDTF">{now}</dcterms:created>'
                f'<dcterms:modified xsi:type="dcterms:W3CDTF">{now}</dcterms:modified></cp:coreProperties>')),
            ("docProps/app.xml", (
                f'{XML}<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">'
                "<Application>scheti</Application></Properties>")),
            ("word/document.xml", document),
            ("word/_rels/document.xml.rels", f'{XML}<Relationships xmlns="{REL_NS}">' + "".join(
                f'<Relationship Id="rId{i}" Type="{office}/{kind}" Target="{target}"/>' for i, (kind, target) in enumerate((
                    ("styles", "styles.xml"), ("settings", "settings.xml"), ("footer", "footer1.xml"),
                    ("comments", "comments.xml"), ("fontTable", "fontTable.xml"), ("customXml", "../customXml/item1.xml")), 1))
                + "</Relationships>"),
            ("word/styles.xml", _styles()),
            ("word/settings.xml", (
                f'{XML}<w:settings {ROOT}><w:zoom w:percent="100"/><w:defaultTabStop w:val="708"/><w:characterSpacingControl '
                'w:val="doNotCompress"/><w:compat><w:compatSetting w:name="compatibilityMode" '
                'w:uri="http://schemas.microsoft.com/office/word" w:val="15"/></w:compat><w:themeFontLang w:val="bg-BG"/>'
                '<w:decimalSymbol w:val=","/><w:listSeparator w:val=";"/></w:settings>')),
            ("word/fontTable.xml", (
                f'{XML}<w:fonts {ROOT}><w:font w:name="{FONT}"><w:altName w:val="{FALLBACK}"/><w:charset w:val="CC"/><w:family '
                f'w:val="auto"/><w:pitch w:val="variable"/></w:font><w:font w:name="{FALLBACK}"><w:charset w:val="CC"/><w:family '
                'w:val="swiss"/><w:pitch w:val="variable"/></w:font></w:fonts>')),
            ("word/footer1.xml", self._footer()),
            ("word/comments.xml", self._comments(now)),
            ("customXml/item1.xml", f'{XML}<marks xmlns="{OWN_NS}" about="{escape(clean(self.about), QUOTE)}" at="{now}">{marks}</marks>'),
            ("customXml/_rels/item1.xml.rels", (
                f'{XML}<Relationships xmlns="{REL_NS}"><Relationship Id="rId1" Type="{office}/customXmlProps" '
                'Target="itemProps1.xml"/></Relationships>')),
            ("customXml/itemProps1.xml", (
                f'{XML}<ds:datastoreItem ds:itemID="{{7B0E5D0A-6C1B-4B7E-9C55-3E0B6B1F2A10}}" '
                'xmlns:ds="http://schemas.openxmlformats.org/officeDocument/2006/customXml"><ds:schemaRefs>'
                f'<ds:schemaRef ds:uri="{OWN_NS}"/></ds:schemaRefs></ds:datastoreItem>')),
        ]
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for name, xml in parts:
                z.writestr(name, xml.encode("utf-8"))
        return buf.getvalue()

    def save(self, path):
        """Write the document; the file appears whole or not at all. One that is open in Word cannot be replaced on
        Windows: that is a PermissionError."""
        data = self.to_bytes()
        folder = os.path.dirname(os.path.abspath(path)) or "."
        os.makedirs(folder, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".~scheti-", suffix=".docx", dir=folder)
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


QUOTE = {'"': "&quot;"}


def bookmark(mark):
    """The bookmark of a paragraph's mark: hidden, only of the signs Word takes, and no longer than it takes."""
    name = re.sub(r"[^0-9A-Za-zА-Яа-я]", "_", mark)
    return "_n_" + (name if len(name) <= 36 else f"{name[:27]}_{digest(mark)[:8]}")


def plain(parts):
    """The text of parts as read() gives it, each place as ⟦its tag⟧: two wordings are the same when these are."""
    return "".join(f"⟦{p.tag}⟧" if isinstance(p, Field) else p.text if isinstance(p, Run) else str(p)
                   for p in ([parts] if isinstance(parts, (str, Run)) else parts))


def cells_text(rows):
    """The text of a table's rows, without its heads, as Table.text gives it. rows: [[a text, or parts]]."""
    return "\n".join("\t".join(flat(plain(x)) for x in row) for row in rows)


# ----------------------------------------------------------------------------- reading one back
class Paragraph:
    """text: as plain() writes it; fields: [(tag, text, open)]; held: {a mark: its text in this paragraph}. A deleted
    paragraph's mark slides to the next one and holds nothing there."""

    def __init__(self):
        self.pieces, self.fields, self.held, self.style = [], [], {}, ""

    @property
    def marks(self):
        return [m for m, text in self.held.items() if flat(text)]

    @property
    def text(self):
        return "".join(self.pieces)

    @property
    def shown(self):
        """The text as somebody sees it."""
        found = iter(self.fields)
        return re.sub(r"⟦[^⟧]*⟧", lambda m: next(found)[1], self.text)


class Table:
    """rows: [[the cell's paragraphs]], the heads first when it has them."""

    def __init__(self, tag):
        self.tag, self.rows = tag, []

    def cells(self, shown=False):
        """[[the text of a cell]] — with its places as ⟦tag⟧, or as somebody sees it."""
        return [[flat(" ".join(p.shown if shown else p.text for p in cell)) for cell in row] for row in self.rows]

    def text(self, heads=1):
        """What cells_text() gives of the same rows; an empty cell at the end of a row does not count."""
        return "\n".join("\t".join(row) for row in self.cells()[heads:])


class Back:
    """A document read back: blocks (Paragraph and Table, in their order), fields {tag: [(text, open)]}, tables {tag: Table},
    comments [(author, text, what it is on)], tracked: has it changes nobody accepted, made: {(kind, name): (hash, state)} —
    what it was written with, about: whose it is."""

    def __init__(self, path):
        self.path, self.file = path, os.path.basename(path)
        self.blocks, self.fields, self.tables, self.comments = [], {}, {}, []
        self.tracked, self.made, self.about, self.at = False, {}, "", ""

    def changed(self, kind, name, text):
        """Is the text another than the one written there; None when the document does not know."""
        was = self.made.get((kind, name))
        return None if was is None else was[0] != digest(text)

    def state(self, kind, name):
        """How it was written: „“ sure, „?“ proposed, „!“ open; None when it was not there."""
        was = self.made.get((kind, name))
        return None if was is None else was[1]


def _w(name):
    return f"{{{W_NS}}}{name}"


SKIPPED = {_w(x) for x in ("del", "moveFrom", "delText", "instrText", "pPr", "rPr", "sdtPr", "sdtEndPr", "tblPr", "tblGrid", "trPr",
                           "tcPr", "sectPr", "proofErr", "annotationRef", "drawing", "pict", "object", "ruby", "fldChar")}
MARKED = re.compile(r"^_n_")


class _Reader:
    """open_marks: the bookmarks begun and not ended, by their number; ranges: the same for the comments."""

    def __init__(self, back):
        self.back, self.open_marks, self.ranges, self.on = back, {}, {}, {}

    def _control(self, el):
        """(tag, showing its placeholder) of a content control."""
        pr = el.find(_w("sdtPr"))
        tag = pr.find(_w("tag")) if pr is not None else None
        return (tag.get(_w("val"), "") if tag is not None else ""), pr is not None and pr.find(_w("showingPlcHdr")) is not None

    def _mark(self, x):
        if x.tag == _w("bookmarkEnd"):
            self.open_marks.pop(x.get(_w("id")), None)
        elif MARKED.match(x.get(_w("name"), "")):
            self.open_marks[x.get(_w("id"))] = x.get(_w("name"))

    def _say(self, text, p, field):
        if field is not None:
            field.append(text)
        else:
            p.pieces.append(text)
        for mark in self.open_marks.values():
            p.held[mark] = p.held.get(mark, "") + text
        for n in self.ranges:
            self.on.setdefault(n, []).append(text)

    def _inline(self, el, p, field=None):
        for x in el:
            if x.tag in (_w("ins"), _w("moveTo")):
                self.back.tracked = True
            elif x.tag in (_w("del"), _w("moveFrom")):
                self.back.tracked = True
                continue
            if x.tag == _w("t"):
                self._say(x.text or "", p, field)
            elif x.tag == _w("tab"):
                self._say("\t", p, field)
            elif x.tag in (_w("br"), _w("cr")):
                if x.get(_w("type")) not in ("page", "column"):
                    self._say("\n", p, field)
            elif x.tag == _w("noBreakHyphen"):
                self._say("-", p, field)
            elif x.tag in (_w("bookmarkStart"), _w("bookmarkEnd")):
                self._mark(x)
            elif x.tag == _w("commentRangeStart"):
                self.ranges[x.get(_w("id"))] = True
            elif x.tag == _w("commentRangeEnd"):
                self.ranges.pop(x.get(_w("id")), None)
            elif x.tag == _w("sdt"):
                tag, waits = self._control(x)
                content = x.find(_w("sdtContent"))
                if content is None:
                    continue
                if tag and field is None:
                    found = []
                    self._inline(content, p, found)
                    text = "".join(found)
                    p.pieces.append(f"⟦{tag}⟧")
                    p.fields.append((tag, text, waits))
                    for mark in self.open_marks.values():       # an emptied place still holds its paragraph
                        p.held[mark] = p.held.get(mark, "") + "⟦⟧"
                    self.back.fields.setdefault(tag, []).append((text, waits))
                else:
                    self._inline(content, p, field)
            elif x.tag == f"{{{MC_NS}}}AlternateContent":
                chosen = x.find(f"{{{MC_NS}}}Fallback")
                if chosen is not None:
                    self._inline(chosen, p, field)
            elif x.tag not in SKIPPED:
                self._inline(x, p, field)

    def paragraph(self, el):
        p = Paragraph()
        style = el.find(f"{_w('pPr')}/{_w('pStyle')}")
        p.style = style.get(_w("val"), "") if style is not None else ""
        self._inline(el, p)
        return p

    def blocks(self, el, tag=""):
        out = []
        for x in el:
            if x.tag == _w("p"):
                out.append(self.paragraph(x))
            elif x.tag == _w("tbl"):
                out.append(self.table(x, tag))
            elif x.tag == _w("sdt"):
                content = x.find(_w("sdtContent"))
                if content is not None:
                    out += self.blocks(content, self._control(x)[0] or tag)
            elif x.tag in (_w("bookmarkStart"), _w("bookmarkEnd")):
                self._mark(x)
            elif x.tag in (_w("ins"), _w("customXml"), _w("moveTo")):
                out += self.blocks(x, tag)
        return out

    def table(self, el, tag):
        t = Table(tag)

        def rows(parent):
            for x in parent:
                if x.tag == _w("tr"):
                    if x.find(f"{_w('trPr')}/{_w('del')}") is not None:
                        self.back.tracked = True
                        continue
                    t.rows.append(cells(x))
                elif x.tag == _w("sdt") and x.find(_w("sdtContent")) is not None:
                    rows(x.find(_w("sdtContent")))
                elif x.tag in (_w("ins"), _w("customXml")):
                    rows(x)

        def cells(row):
            found = []
            for x in row:
                if x.tag == _w("tc"):
                    found.append([b for b in self.blocks(x) if isinstance(b, Paragraph)])
                elif x.tag == _w("sdt") and x.find(_w("sdtContent")) is not None:
                    found += cells(x.find(_w("sdtContent")))
            return found
        rows(el)
        if tag:
            self.back.tables.setdefault(tag, t)
        return t


def _part(z, name):
    """A part of the package as XML, None when it is not there. A document with a DTD, or unpacked too large, is refused."""
    try:
        info = z.getinfo(name)
    except KeyError:
        return None
    if info.file_size > MAX_PART:
        raise E.InputError(f"{name} е твърде голям ({info.file_size:,} байта)")
    data = z.read(name)
    if b"<!DOCTYPE" in data[:4096]:
        raise E.InputError(f"{name} не е от Word")
    return ET.fromstring(data)


def read(path):
    """The document as it is now → Back."""
    back = Back(path)
    try:
        with zipfile.ZipFile(path) as z:
            document = _part(z, "word/document.xml")
            if document is None:
                raise E.InputError(f"{back.file} не е документ на Word (.docx)")
            comments = _part(z, "word/comments.xml")
            for name in z.namelist():
                if re.fullmatch(r"customXml/item\d+\.xml", name):
                    own = _part(z, name)
                    if own.tag == f"{{{OWN_NS}}}marks":
                        back.about, back.at = own.get("about", ""), own.get("at", "")
                        back.made = {(m.get("k"), m.get("n")): (m.get("h"), m.get("s", "")) for m in own}
    except (zipfile.BadZipFile, ET.ParseError, OSError, RuntimeError) as e:
        raise E.InputError(f"{back.file} не се чете: {e}")
    reader = _Reader(back)
    body = document.find(_w("body"))
    back.blocks = reader.blocks(body if body is not None else [])
    named = {bookmark(f"t:{name}"): name for kind, name in back.made if kind == "t"}
    for t in back.blocks:                                       # one that lost its control
        if isinstance(t, Table) and not t.tag and t.rows and t.rows[0]:
            t.tag = next((named[m] for p in t.rows[0][0] for m in p.marks if m in named), "")
            if t.tag:
                back.tables.setdefault(t.tag, t)
    for c in comments if comments is not None else ():
        text = "\n".join("".join(t.text or "" for t in p.iter(_w("t"))) for p in c.iter(_w("p"))).strip()
        back.comments.append((c.get(_w("author"), ""), text, flat("".join(reader.on.get(c.get(_w("id")), [])))[:80]))
    return back
