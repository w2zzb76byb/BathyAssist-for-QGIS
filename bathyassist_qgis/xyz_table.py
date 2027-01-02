"""Read three explicitly mapped, unscaled columns of a corrected XYZ survey.

Keep source line numbers (first physical line for a quoted CSV record) or
worksheet row numbers. No spreadsheet formula or cached result is evaluated.
Only columns chosen by the user must contain finite decimal numbers.
"""

from array import array
import csv
from itertools import islice
import math
from numbers import Integral
from pathlib import Path
import re
from zipfile import BadZipFile, ZipFile
from zlib import error as CompressionError

import numpy as np

from .engine import safe_xlsx
from .engine.correction19 import NS
from .i18n import bi, tr

_REL_ID = ("{http://schemas.openxmlformats.org/officeDocument/"
           "2006/relationships}id")
_DELIMS = {"tab": "\t", "semicolon": ";", "comma": ",", "whitespace": " "}
_DECIMAL = re.compile(
    r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[Ee][+-]?[0-9]+)?"
)
_CELL = re.compile(r"([A-Z]{1,3})([1-9][0-9]{0,6})")
_FORMAT_ERROR = (OSError, BadZipFile, CompressionError, EOFError, RuntimeError)


def _check(cancel):
    if cancel is not None and cancel():
        raise ValueError(tr("中断"))


def _excel(path):
    suffix = path.suffix.lower()
    if suffix not in (".csv", ".tsv", ".xyz", ".txt", ".xlsx"):
        raise ValueError(bi(
            "XYZはCSV、TSV、TXT、XYZまたはXLSXを選択してください。",
            "Select CSV, TSV, TXT, XYZ or XLSX for XYZ input.",
        ))
    return suffix == ".xlsx"


def _invalid():
    return ValueError(bi(
        "XYZのXLSXを確認してください。外部参照や数式を含まない"
        "小さい表にして保存し直してください。",
        "Check the XYZ workbook. Save a smaller XLSX table with "
        "plain values and no external links.",
    ))


def _xml(book, name):
    try:
        return book.read(name)
    except (ValueError, KeyError) as exc:
        raise _invalid() from exc


def _book(archive):
    try:
        book = safe_xlsx.Workbook(archive)
    except ValueError as exc:
        raise _invalid() from exc
    root = _xml(book, "xl/workbook.xml")
    names = {}
    for sheet in root.findall("s:sheets/s:sheet", NS):
        name, key = sheet.get("name"), sheet.get(_REL_ID)
        if not name or name in names or not key:
            raise _invalid()
        names[name] = key
    if not names:
        raise _invalid()
    return book, names


def sheets(path):
    """Return Excel sheet names in workbook order, or [] for text."""
    if not _excel(Path(path)):
        return []
    try:
        with ZipFile(path) as z:
            return list(_book(z)[1])
    except _FORMAT_ERROR as exc:
        raise _invalid() from exc


def _text(node):
    if node is None:
        return ""
    return "".join(
        t.text or "" for key in ("s:t", "s:r/s:t")
        for t in node.findall(key, NS)
    ).strip()


def _value(cell, strings, dates):
    if cell.find("s:f", NS) is not None:
        return "=…"
    kind = cell.get("t", "n")
    if kind == "inlineStr":
        return _text(cell.find("s:is", NS))
    v = cell.find("s:v", NS)
    value = (v.text or "").strip() if v is not None else ""
    if kind == "s":
        if not re.fullmatch(r"[0-9]{1,9}", value) or int(value) >= len(
            strings
        ):
            raise _invalid()
        return strings[int(value)]
    if kind == "n" and value and cell.get("s") in dates:
        return bi("[日時]", "[date/time]")
    if kind not in ("n", "str"):
        return bi("[非数値]", "[non-numeric]")
    return value


def _date_styles(book):
    # A date/time stored as a floating-point serial is not a coordinate.
    if "xl/styles.xml" not in book.names:
        return set()
    styles = _xml(book, "xl/styles.xml")
    ids = {str(i) for a, b in [(14, 22), (27, 36), (45, 47), (50, 58)]
           for i in range(a, b + 1)}
    for fmt in styles.findall("s:numFmts/s:numFmt", NS):
        pattern = re.sub(
            r'"[^"]*"|\\.|_.|\*.|\[(?![hms]+\])[^\]]*\]', "",
            fmt.get("formatCode", "").lower(),
        )
        if re.search("[ymdhs]", pattern):
            ids.add(fmt.get("numFmtId"))
    return {
        str(i) for i, style in enumerate(
            styles.findall("s:cellXfs/s:xf", NS)
        ) if style.get("numFmtId", "0") in ids
    }


def _row_error(n):
    return ValueError(bi(
        f"XYZの{n}行目の形式または列数を確認してください。",
        f"Check the format and column count in XYZ row {n}.",
    ))


def _sheet_rows(book, key, cancel):
    rels = _xml(book, "xl/_rels/workbook.xml.rels")
    try:
        part = safe_xlsx.sheet_location(rels, key)
    except ValueError as exc:
        raise _invalid() from exc
    strings = []
    if "xl/sharedStrings.xml" in book.names:
        root = _xml(book, "xl/sharedStrings.xml")
        strings = [_text(t) for t in root.findall("s:si", NS)]
    dates = _date_styles(book)
    _check(cancel)
    last = 0
    root = _xml(book, part)
    for physical, row in enumerate(root.findall("s:sheetData/s:row", NS)):
        if physical % 1024 == 0:
            _check(cancel)
        address = row.get("r", str(last + 1))
        if not re.fullmatch(r"[1-9][0-9]{0,6}", address):
            raise _invalid()
        n = int(address)
        if not last < n <= 1048576:
            raise _row_error(n)
        last = n
        # Retain sparse positions, including holes before the first cell.
        cells = {}
        j = -1
        for c in row.findall("s:c", NS):
            ref = c.get("r")
            if ref is None:
                j += 1
            else:
                match = _CELL.fullmatch(ref)
                if not match or int(match[2]) != n:
                    raise _row_error(n)
                j = 0
                for ch in match[1]:
                    j = 26 * j + ord(ch) - 64
                j -= 1
            if j >= 16384 or j in cells:
                raise _row_error(n)
            cells[j] = _value(c, strings, dates)
        if cells and any(cells.values()):
            yield n, cells


def _delimiter(stream, requested):
    for key, value in _DELIMS.items():
        if requested in (key, value):
            return key
    if requested != "auto":
        raise ValueError(bi("区切り文字が無効です。", "Invalid delimiter."))
    # Read one logical record per candidate, including quoted newlines.
    # Rewind even if a wrong separator does not parse the record.
    for key in ("tab", "semicolon", "comma"):
        try:
            rows = csv.reader(stream, delimiter=_DELIMS[key], strict=True)
            first = next((row for row in rows if row and (
                len(row) > 1 or row[0].strip()
            )), ())
        except csv.Error:
            continue
        finally:
            stream.seek(0)
        if len(first) >= 3:
            return key
    return "whitespace"


def _text_rows(stream, delim, cancel):
    if delim == "whitespace":
        for n, line in enumerate(stream, 1):
            if (n - 1) % 1024 == 0:
                _check(cancel)
            if line.strip():
                yield n, line.split()
        return
    reader = csv.reader(stream, delimiter=_DELIMS[delim], strict=True)
    while True:
        n = reader.line_num + 1
        try:
            row = next(reader, None)
        except csv.Error as exc:
            raise _row_error(n) from exc
        if row is None:
            return
        if (n - 1) % 1024 == 0:
            _check(cancel)
        if row and (len(row) > 1 or row[0].strip()):
            yield n, row


def _width(row):
    return max(row) + 1 if isinstance(row, dict) else len(row)


def _at(row, i):
    try:
        return row[i].strip()
    except (IndexError, KeyError):
        return ""


def _collect(rows, meta, cols, header, cancel):
    labels = next(rows, (None, []))[1] if header else []
    if cols is None:
        sample = [row for _, row in islice(rows, 5)]
        if not sample:
            raise ValueError(bi("XYZの測点がありません。", "No XYZ data."))
        width = max(_width(row) for row in [labels, *sample])
        headings = [_at(labels, i) or str(i + 1) for i in range(width)]
        return headings, [
            [_at(row, i) for i in range(width)] for row in sample
        ]

    if header and all(_DECIMAL.fullmatch(_at(labels, j)) for j in cols):
        raise ValueError(bi(
            "XYZの先頭行が数値です。測点を取りこぼさないよう、"
            "「先頭行は見出し」を解除するか、列名を付けてください。",
            "The first XYZ row is numeric. Uncheck ‘First row has headers’ "
            "or supply column names to avoid skipping a point.",
        ))
    values, numbers = array("d"), array("q")
    expected = len(labels) or None
    for i, (n, row) in enumerate(rows):
        if i % 1024 == 0:
            _check(cancel)
        if isinstance(row, list):
            expected = expected or len(row)
            if len(row) != expected:
                raise _row_error(n)
        for j in cols:
            raw = _at(row, j)
            if not _DECIMAL.fullmatch(raw) or not math.isfinite(float(raw)):
                raise ValueError(bi(
                    f"XYZの{n}行目、{j + 1}列目を確認してください。"
                    "空欄・数式・日時を避け、半角数字と小数点で入力します。",
                    f"Check XYZ row {n}, column {j + 1}. Provide a finite "
                    "decimal value without blanks, formulas or dates.",
                ))
            values.append(float(raw))
        numbers.append(n)
    _check(cancel)
    if not numbers:
        raise ValueError(bi("XYZの測点がありません。", "No XYZ data."))
    meta.update(header=header, columns=cols, rows=len(numbers),
                labels=[_at(labels, i) or str(i + 1) for i in cols])
    return (np.frombuffer(values, dtype=np.float64).reshape(-1, 3),
            np.frombuffer(numbers, dtype=np.int64), meta)


def _load(path, sheet, delimiter, header, cols, cancel):
    _check(cancel)
    path = Path(path)
    if _excel(path):
        try:
            with ZipFile(path) as archive:
                book, names = _book(archive)
                name = sheet or next(iter(names))
                if name not in names:
                    raise ValueError(bi(
                        "指定シートがありません。",
                        "The selected worksheet was not found.",
                    ))
                meta = dict(format="xlsx", sheet=name, encoding="",
                            delimiter="")
                rows = _sheet_rows(book, names[name], cancel)
                return _collect(rows, meta, cols, header, cancel)
        except _FORMAT_ERROR as exc:
            raise _invalid() from exc
    for codec in ("utf-8-sig", "cp932"):
        try:
            with path.open("r", encoding=codec, newline="") as stream:
                delim = _delimiter(stream, delimiter)
                meta = dict(format="text", sheet="", encoding=codec,
                            delimiter=delim)
                rows = _text_rows(stream, delim, cancel)
                return _collect(rows, meta, cols, header, cancel)
        except UnicodeDecodeError:
            continue
        except csv.Error as exc:
            raise _row_error(1) from exc
        except OSError as exc:
            raise ValueError(bi(
                "XYZファイルを開けません。", "Could not open XYZ file.",
            )) from exc
    raise ValueError(bi(
        "XYZはUTF-8またはCP932で保存してください。",
        "Save the XYZ file in UTF-8 or CP932.",
    ))


def preview(path, sheet="", delimiter="auto", header=True):
    """Return unscaled column labels and at most five sample records."""
    return _load(path, sheet, delimiter, header, None, None)


def read(path, columns, sheet="", delimiter="auto", header=True, cancel=None):
    """Return an N×3 float array, 1-based source row numbers and metadata."""
    cols = list(columns)
    if (len(cols) != 3 or not all(
        isinstance(i, Integral) and not isinstance(i, bool) and i >= 0
        for i in cols
    ) or len(set(cols)) != 3):
        raise ValueError(bi(
            "XYZの3列は別々に選んでください。",
            "Choose three distinct XYZ columns.",
        ))
    return _load(path, sheet, delimiter, header, list(map(int, cols)), cancel)
