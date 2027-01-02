"""Direct imports in 01, 02 and 07. Preserve legacy parsers by default."""

from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

from .engine import core
from .i18n import bi, tr as _t


class Cancelled(Exception):
    """Return to the input form without discarding a selection."""


def extensions(raw):
    common = (".csv", ".tsv", ".txt", ".xlsx")
    return common + (".zip",) if raw else common


def file_filter(raw):
    title = bi("測深ファイル", "Soundings") if raw else bi(
        "水位ファイル", "Water observations"
    )
    patterns = " ".join(
        "*" + case for ext in extensions(raw) for case in (ext, ext.upper())
    )
    return f"{title} ({patterns})"


def mapping(parent, path, raw, zone, force=False):
    """A cancelled preview must never fall back to native."""
    from .mapping_ui import choose_mapping

    path = Path(path)
    if not path.is_file() or path.suffix.lower() not in extensions(raw):
        raise ValueError(_t("原本ファイルを選び直してください。"))
    if not force and path.suffix.lower() == (".csv" if raw else ".xlsx"):
        return None, None
    digest = core.sha_file(path)
    spec = choose_mapping(parent, path, raw, zone)
    if spec is None:
        raise Cancelled()
    if ((spec["type"] == "csv") != raw
            or spec.get("zone", zone) != zone
            or core.sha_file(path) != digest):
        raise ValueError(_t("入力変更を検出"))
    return spec, digest


class Conversions:
    """File-only state. The preview and background job share the same bytes."""

    def __init__(self):
        self.folder = None
        self.checks = []
        self.records = []

    def close(self):
        if self.folder is not None:
            self.folder.cleanup()
            self.folder = None

    def convert(self, parent, path, raw, zone, force=False):
        from .import_tools import normalize

        src = Path(path)
        spec, digest = mapping(parent, src, raw, zone, force)
        if spec is None:
            return src
        if self.folder is None:
            self.folder = TemporaryDirectory(prefix="BathyAssist_")
        temp = Path(self.folder.name) / str(len(self.records))
        temp.mkdir()
        # Keep names distinguishable even when A.csv and A.xlsx coexist.
        dst = temp / (src.name + (".csv" if raw else ".xlsx"))
        summary = normalize(src, dst, spec, zone, lambda: False)
        if core.sha_file(src) != digest:
            raise ValueError(_t("入力変更を検出"))
        normalized = core.sha_file(dst)
        self.checks.extend(((src, digest), (dst, normalized)))
        self.records.append(dict(
            role="raw" if raw else "water",
            name=src.name, original_sha256=digest, mapping=spec,
            conversion=summary, normalized=dst.name, sha256=normalized,
        ))
        return dst

    def water(self, parent, value, zone, force=False):
        from .water_merge import WaterSet

        if isinstance(value, WaterSet):
            return replace(value, sources=tuple(
                (str(self.convert(parent, p, False, zone, force)), datum)
                for p, datum in value.sources
            ))
        if value:
            return self.convert(parent, value, False, zone, force)
        return value

    def verify(self):
        for path, expected in self.checks:
            if not path.is_file() or core.sha_file(path) != expected:
                raise ValueError(_t("確認後に入力が変わりました。再確認してください。"))
