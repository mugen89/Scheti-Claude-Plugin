#!/usr/bin/env python3
"""xls_reader — the old .xls files (Excel 97–2003, BIFF8) with the standard library only.

    sheets = read("partidi.XLS")          # [(name, rows)], rows = [[value, …], …]

tables.py uses it when xlrd is missing or cannot open the file. That is the case
with every report Счетоводство Плюс exports as .XLS: the workbook in it takes
more sectors than the file's directory says, and xlrd calls that corruption.
Here the sectors are followed to their end and the records are read until the
workbook's own end mark, so the stated size does not matter.

Values are None, str, int, float, bool, datetime.date or datetime.datetime —
as tables.py gives them for every other file. A password-protected file and the
formats before Excel 97 raise XlsError (Bulgarian message).
"""
from __future__ import annotations

import datetime as _dt
import struct

from tables import DATE_FORMAT_IDS, is_date_format

OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
_END = 0xFFFFFFFA                         # sector numbers from here on are marks, not sectors
ERROR_TEXT = {0: "#NULL!", 7: "#DIV/0!", 15: "#VALUE!", 23: "#REF!", 29: "#NAME?", 36: "#NUM!", 42: "#N/A"}

BOF, EOF, CONTINUE, FILEPASS, DATEMODE = 0x0809, 0x000A, 0x003C, 0x002F, 0x0022
BOUNDSHEET, SST, FORMAT, XF = 0x0085, 0x00FC, 0x041E, 0x00E0
NUMBER, RK, MULRK, LABELSST, LABEL = 0x0203, 0x027E, 0x00BD, 0x00FD, 0x0204
FORMULA, STRING, BOOLERR = 0x0006, 0x0207, 0x0205


class XlsError(Exception):
    """A file that cannot be read. The message is Bulgarian."""


# ----------------------------------------------------------------------------- the container (OLE2)
def workbook_stream(data):
    """The bytes of the „Workbook“ stream, whatever size the directory gives it."""
    if data[:8] != OLE_MAGIC:
        raise XlsError("файлът не е .xls (Excel 97–2003)")
    size = 1 << struct.unpack_from("<H", data, 30)[0]
    mini_size = 1 << struct.unpack_from("<H", data, 32)[0]
    dir_start, cutoff = struct.unpack_from("<I", data, 48)[0], struct.unpack_from("<I", data, 56)[0]
    minifat_start, _, difat, _ = struct.unpack_from("<IIII", data, 60)

    def sector(i):
        return data[512 + i * size: 512 + (i + 1) * size]

    def numbers(raw):
        return struct.unpack(f"<{len(raw) // 4}I", raw[:len(raw) // 4 * 4])

    fat_sectors = [n for n in struct.unpack_from("<109I", data, 76) if n < _END]
    seen = set()
    while difat < _END and difat not in seen:
        seen.add(difat)
        values = numbers(sector(difat))
        if not values:
            break
        fat_sectors += [n for n in values[:-1] if n < _END]
        difat = values[-1]
    fat = []
    for i in fat_sectors:
        fat += numbers(sector(i))

    def chain(start, table, part):
        out, i, done = [], start, set()
        while i < len(table) and i not in done:
            done.add(i)
            out.append(part(i))
            i = table[i]
        return b"".join(out)

    directory = chain(dir_start, fat, sector)
    root = entry = None
    for o in range(0, len(directory) - 127, 128):
        length = struct.unpack_from("<H", directory, o + 64)[0]
        name = directory[o:o + max(0, length - 2)].decode("utf-16-le", "replace").lower()
        start, stated = struct.unpack_from("<II", directory, o + 116)
        if directory[o + 66] == 5:
            root = (start, stated)
        elif directory[o + 66] == 2 and name in ("workbook", "book") and (entry is None or name == "workbook"):
            entry = (start, stated)
    if entry is None:
        raise XlsError("във файла няма работна книга на Excel")
    start, stated = entry
    if stated < cutoff and root is not None:                       # a small stream, kept in the mini sectors
        mini = chain(root[0], fat, sector)
        table = numbers(chain(minifat_start, fat, sector))
        return chain(start, table, lambda i: mini[i * mini_size: (i + 1) * mini_size])
    return chain(start, fat, sector)


# ----------------------------------------------------------------------------- the records (BIFF8)
def _records(raw, pos):
    """(type, data, position after it) from pos; a record running past the end is cut."""
    while pos + 4 <= len(raw):
        kind, length = struct.unpack_from("<HH", raw, pos)
        pos += 4
        yield kind, raw[pos:pos + length], pos + length
        pos += length


class _Parts:
    """The data of a record and of the CONTINUE records after it. Text that runs
    over into the next part starts there with a byte saying how it is written."""

    def __init__(self, parts):
        self.parts, self.part, self.at = parts, 0, 0

    def _more(self):
        while self.at >= len(self.parts[self.part]):
            self.part, self.at = self.part + 1, 0
            if self.part >= len(self.parts):
                raise XlsError("файлът е отрязан")
            return True
        return False

    def take(self, n):
        out = b""
        while n > 0:
            self._more()
            chunk = self.parts[self.part][self.at:self.at + n]
            out += chunk
            self.at += len(chunk)
            n -= len(chunk)
        return out

    def text(self, count, wide):
        out = b""
        while count > 0:
            if self._more():
                wide, self.at = self.parts[self.part][0] & 1, 1
            left = len(self.parts[self.part]) - self.at
            n = min(count, left // 2 if wide else left)
            if n == 0:
                raise XlsError("файлът е отрязан")
            chunk = self.take(n * 2 if wide else n)
            out += chunk if wide else chunk.decode("latin-1").encode("utf-16-le")
            count -= n
        return out.decode("utf-16-le", "replace")

    def string(self, count=None):
        """A string with its header: length (unless given), how it is written, and
        the formatting and phonetic data after it, which are skipped."""
        if count is None:
            count = struct.unpack("<H", self.take(2))[0]
        flags = self.take(1)[0]
        runs = struct.unpack("<H", self.take(2))[0] if flags & 8 else 0
        extra = struct.unpack("<I", self.take(4))[0] if flags & 4 else 0
        value = self.text(count, flags & 1)
        self.take(runs * 4 + extra)
        return value


def _rk(n):
    if n & 2:
        value = (n >> 2) - (1 << 30 if n & 0x80000000 else 0)
    else:
        value = struct.unpack("<d", b"\0\0\0\0" + struct.pack("<I", n & 0xFFFFFFFC))[0]
    return value / 100 if n & 1 else value


def read(source):
    """[(sheet name, rows)] of a path or of the file's bytes."""
    if isinstance(source, (bytes, bytearray)):
        data = bytes(source)
    else:
        with open(source, "rb") as f:
            data = f.read()
    raw = workbook_stream(data)
    sheets, strings, formats, styles = [], [], {}, []
    epoch = _dt.datetime(1899, 12, 30)
    started = False
    pending, pending_kind = [], None

    def finish():
        if pending_kind == SST:
            parts = _Parts(pending)
            count = struct.unpack("<II", parts.take(8))[1]
            for _ in range(count):
                strings.append(parts.string())

    for kind, rec, _ in _records(raw, 0):
        if kind == CONTINUE:
            if pending_kind is not None:
                pending.append(rec)
            continue
        finish()
        pending, pending_kind = [], None
        if kind == BOF:
            if not started and struct.unpack_from("<H", rec)[0] != 0x0600:
                raise XlsError("файлът е от Excel преди 97 — отворете го в Excel и го запазете като .xlsx")
            started = True
        elif not started:
            raise XlsError("файлът не започва като работна книга на Excel")
        elif kind == FILEPASS:
            raise XlsError("файлът е с парола — запазете го без парола")
        elif kind == DATEMODE and struct.unpack_from("<H", rec)[0]:
            epoch = _dt.datetime(1904, 1, 1)
        elif kind == BOUNDSHEET:
            start, _hidden, sheet_type, length = struct.unpack_from("<IBBB", rec)
            if sheet_type == 0:
                sheets.append((_Parts([rec[7:]]).string(length), start))
        elif kind == FORMAT:
            formats[struct.unpack_from("<H", rec)[0]] = _Parts([rec[2:]]).string()
        elif kind == XF:
            styles.append(struct.unpack_from("<H", rec, 2)[0])
        elif kind == SST:
            pending, pending_kind = [rec], SST
        elif kind == EOF:
            break
    dates = {i for i, f in enumerate(styles)
             if f in DATE_FORMAT_IDS or (f in formats and is_date_format(formats[f]))}
    return [(name, _sheet(raw, start, strings, dates, epoch)) for name, start in sheets]


def _sheet(raw, start, strings, dates, epoch):
    cells, width, depth, waiting = {}, 0, 0, None

    def put(row, col, value):
        nonlocal width
        cells.setdefault(row, {})[col] = value
        width = max(width, col + 1)

    def number(value, style):
        if style in dates and 0 < value < 2958466:
            d = epoch + _dt.timedelta(days=value)
            d = (d + _dt.timedelta(microseconds=500000)).replace(microsecond=0)
            return d.date() if d.time() == _dt.time(0) else d
        return int(value) if float(value).is_integer() else value

    for kind, rec, _ in _records(raw, start):
        if kind == BOF:
            depth += 1
        elif kind == EOF:
            depth -= 1
            if depth <= 0:
                break
        elif depth != 1:                                          # a chart inside the sheet
            continue
        elif kind == LABELSST:
            row, col, _style, i = struct.unpack_from("<HHHI", rec)
            put(row, col, strings[i] if i < len(strings) else None)
        elif kind == RK:
            row, col, style, n = struct.unpack_from("<HHHI", rec)
            put(row, col, number(_rk(n), style))
        elif kind == MULRK:
            row, col = struct.unpack_from("<HH", rec)
            for i in range((len(rec) - 6) // 6):
                style, n = struct.unpack_from("<HI", rec, 4 + i * 6)
                put(row, col + i, number(_rk(n), style))
        elif kind == NUMBER:
            row, col, style, value = struct.unpack_from("<HHHd", rec)
            put(row, col, number(value, style))
        elif kind == LABEL:
            row, col = struct.unpack_from("<HH", rec)
            put(row, col, _Parts([rec[6:]]).string())
        elif kind == BOOLERR:
            row, col, _style, value, is_error = struct.unpack_from("<HHHBB", rec)
            put(row, col, ERROR_TEXT.get(value, "#N/A") if is_error else bool(value))
        elif kind == FORMULA:
            row, col, style = struct.unpack_from("<HHH", rec)
            result = rec[6:14]
            if result[6:8] != b"\xff\xff":
                put(row, col, number(struct.unpack("<d", result)[0], style))
            elif result[0] == 0:
                waiting = (row, col)                              # the text is in the STRING record after it
            elif result[0] == 1:
                put(row, col, bool(result[2]))
            elif result[0] == 2:
                put(row, col, ERROR_TEXT.get(result[2], "#N/A"))
        elif kind == STRING and waiting:
            put(*waiting, _Parts([rec]).string())
            waiting = None
    return [[cells.get(r, {}).get(c) for c in range(width)] for r in range(max(cells) + 1)] if cells else []
