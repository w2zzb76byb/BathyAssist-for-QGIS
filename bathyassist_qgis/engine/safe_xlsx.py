"""Bounded reading of the five XML parts used by the water-level importer.

QGIS supplies Qt's streaming reader. The stand-alone correction scripts can
also run without QGIS when defusedxml is installed. Neither reader needs a
DTD, entity resolver, file path or network connection.
"""

from collections import Counter
from zipfile import ZIP_DEFLATED, ZIP_STORED

if __package__:
    from ..i18n import tr as _t
else:

    def _t(text):
        return text


PART_LIMIT = 64 * 1024 * 1024
TOTAL_LIMIT = 128 * 1024 * 1024
NODE_LIMIT = 1_000_000
DEPTH_LIMIT = 64
MAX_PARTS = 4096


def _invalid():
    return ValueError(
        _t(
            "水位ExcelのXMLが不正です。"
            "DTD・外部参照を含まないXLSXで保存し直してください。"
        )
    )


def _oversized():
    return ValueError(
        _t(
            "水位Excelのサイズまたは構造が上限を超えています。"
            "必要な観測行だけに絞ってください。"
        )
    )


class _Element:
    """Store fields for the direct child paths used in water tables."""

    __slots__ = ("tag", "get", "text", "children")

    def __init__(self, tag, attrs):
        self.tag = tag
        self.get = attrs.get
        self.text = None
        self.children = []

    def __iter__(self):
        return iter(self.children)

    def findall(self, path, ns):
        head, sep, tail = path.partition("/")
        prefix, name = head.split(":", 1)
        tag = "{" + ns[prefix] + "}" + name
        for child in self.children:
            if child.tag == tag:
                if sep:
                    yield from child.findall(tail, ns)
                else:
                    yield child

    def find(self, path, ns):
        return next(self.findall(path, ns), None)


class _Tree:
    """Receive namespace-expanded events. Ignore tails as in Element.text."""

    def __init__(self):
        self.root = None
        self.stack = []
        self.parts = []
        self.count = 0

    def _finish_text(self):
        if self.parts:
            self.stack[-1].text = "".join(self.parts)
            self.parts.clear()

    def start(self, tag, attrs):
        self.count += 1
        if self.count > NODE_LIMIT or len(self.stack) >= DEPTH_LIMIT:
            raise _oversized()
        node = _Element(tag, attrs)
        if self.stack:
            self._finish_text()
            self.stack[-1].children.append(node)
        elif self.root is None:
            self.root = node
        else:
            raise _invalid()
        self.stack.append(node)

    def data(self, text):
        if self.stack and not self.stack[-1].children:
            self.parts.append(text)

    def end(self, tag):
        self._finish_text()
        if not self.stack or self.stack.pop().tag != tag:
            raise _invalid()

    def close(self):
        if self.stack or self.root is None:
            raise _invalid()
        return self.root


def _expanded(item):
    uri = item.namespaceUri()
    return "{" + uri + "}" + item.name() if uri else item.name()


def _qt_xml(data, qt):
    # Use the device overload to preserve the original bytes in Qt 5 and 6.
    # The text overload of the Qt 6 constructor can corrupt UTF-16 input.
    device = qt.QBuffer()
    device.setData(data)
    if not device.open(qt.QIODevice.OpenModeFlag.ReadOnly):
        raise _invalid()
    reader = qt.QXmlStreamReader(device)
    if hasattr(reader, "setEntityExpansionLimit"):
        reader.setEntityExpansionLimit(1)
    kind = qt.QXmlStreamReader.TokenType
    target = _Tree()
    while not reader.atEnd():
        event = reader.readNext()
        if event in (kind.DTD, kind.EntityReference, kind.Invalid):
            raise _invalid()
        if event == kind.StartElement:
            attrs = {_expanded(a): a.value() for a in reader.attributes()}
            target.start(_expanded(reader), attrs)
        elif event == kind.Characters:
            target.data(reader.text())
        elif event == kind.EndElement:
            target.end(_expanded(reader))
    if reader.hasError():
        raise _invalid()
    return target.close()


def _defused_xml(data):
    try:
        from defusedxml.ElementTree import DefusedXMLParser, ParseError
        from defusedxml.common import DefusedXmlException
    except ImportError as exc:
        raise ValueError(
            _t("水位Excelを読むにはQGISのQtまたはdefusedxmlが必要です。")
        ) from exc

    parser = DefusedXMLParser(
        target=_Tree(),
        forbid_dtd=True,
        forbid_entities=True,
        forbid_external=True,
    )
    try:
        parser.feed(data)
        return parser.close()
    except (ParseError, DefusedXmlException, LookupError) as exc:
        raise _invalid() from exc


def _parse(data):
    try:
        from qgis.PyQt import QtCore
    except ImportError:
        return _defused_xml(data)
    return _qt_xml(data, QtCore)


class Workbook:
    """Keep limits local to a workbook. Never extract parts to disk."""

    def __init__(self, archive):
        if len(archive.infolist()) > MAX_PARTS:
            raise _oversized()
        self.archive = archive
        self.remaining = TOTAL_LIMIT
        self.names = Counter(archive.namelist())

    def read(self, name):
        if self.names[name] != 1:
            raise _invalid()
        entry = self.archive.getinfo(name)
        if entry.flag_bits & 1 or entry.compress_type not in (
            ZIP_STORED,
            ZIP_DEFLATED,
        ):
            raise _invalid()
        limit = min(self.remaining, PART_LIMIT)
        if entry.file_size > limit:
            raise _oversized()
        with self.archive.open(entry) as stream:
            data = stream.read(limit + 1)
        if len(data) > limit or len(data) != entry.file_size:
            raise _oversized()
        self.remaining -= len(data)
        return _parse(data)


def sheet_location(relationships, rel_id):
    """Resolve only an internal worksheet in this ZIP."""
    matches = [r for r in relationships if r.get("Id") == rel_id]
    if not rel_id or len(matches) != 1:
        raise _invalid()
    rel = matches[0]
    if rel.get("TargetMode", "Internal") != "Internal":
        raise _invalid()
    path = rel.get("Target", "")
    if path.startswith("/"):
        path = path[1:]
    else:
        path = "xl/" + path.removeprefix("./")
    if (
        not path.startswith("xl/worksheets/")
        or not path.endswith(".xml")
        or any(s in ("", ".", "..") for s in path.split("/"))
        or any(c in path for c in ("\\", ":", "?", "#"))
    ):
        raise _invalid()
    return path
