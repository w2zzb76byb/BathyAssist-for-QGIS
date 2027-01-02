"""Bounded input conversion. \
No external spreadsheet or ZIP extraction tools."""

import csv
from decimal import Decimal, InvalidOperation
import datetime as dt
import io
import math
import re
import zipfile
import unicodedata
from pathlib import Path

from .i18n import bi
from .engine import correction19 as c, observations as obs

LIMIT = 64 * 1024**2


def csv_source(path, delimiter=None):
    path = Path(path)
    if path.suffix.lower() == ".zip":
        with zipfile.ZipFile(path) as z:
            entries = [
                e
                for e in z.infolist()
                if e.filename.split("/")[-1].lower()
                in ("bathymetry.csv", "depth_map_data.csv")
            ]
            if (
                len(entries) != 1
                or len(z.infolist()) > 4096
                or entries[0].file_size > LIMIT
            ):
                raise ValueError(
                    bi(
                        "ZIP内の測深CSVを1件にしてください（64 MiB以下）。",
                        "Expected one bathymetry CSV in ZIP (up to 64 MiB).",
                    )
                )
            with z.open(entries[0]) as stream:
                data = stream.read(LIMIT + 1)
    else:
        with path.open("rb") as stream:
            data = stream.read(LIMIT + 1)
    if len(data) > LIMIT:
        raise ValueError(
            bi("列割当は64 MiBまでです。", "Mapping limit is 64 MiB.")
        )
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("cp932")
    if "\x00" in text:
        raise ValueError(bi(
            "UTF-8 または CP932 のテキストを選択してください。",
            "Choose UTF-8 or CP932 text.",
        ))
    if delimiter is None:
        delimiter = {".tsv": "\t", ".txt": "auto"}.get(
            path.suffix.lower(), ","
        )
    if delimiter == "auto":
        sample = [line for line in text[:65536].splitlines() if line.strip()]
        marks = ("\t", ";", ",")
        hits = [sum(mark in line for line in sample) for mark in marks]
        delimiter = marks[hits.index(max(hits))] if any(hits) else " "
    if delimiter not in (",", "\t", ";", " "):
        raise ValueError(bi("区切り文字を確認してください。", "Check delimiter."))

    def records():
        reader = csv.reader(
            io.StringIO(text, newline=""), delimiter=delimiter,
            skipinitialspace=delimiter == " ", strict=True,
        )
        try:
            yield from reader
        except csv.Error as exc:
            raise ValueError(bi(
                "引用符と区切りを確認してください。行 ",
                "Check quoting or delimiter, line ",
            ) + str(reader.line_num)) from exc

    return records()


def raw_rows(path, sheet, zone, delimiter=None):
    """Keep numeric spreadsheet timestamps typed until interpretation."""
    if Path(path).suffix.lower() != ".xlsx":
        yield from csv_source(path, delimiter)
        return
    _, rows = sheet_data(path, sheet, zone)
    width = 1 + max((max(r) for r in rows.values()), default=-1)
    for i in range(1, max(rows, default=0) + 1):
        row = rows.get(i, {})
        yield [row.get(n, "") for n in range(width)]


def _height(value, factor):
    # Scaling decimal observations using floats can break strict overlap.
    try:
        if factor not in (1, 0.01, 0.001):
            raise ValueError
        x = Decimal(str(value).strip())
        if not x.is_finite() or abs(x.adjusted()) > 300:
            raise ValueError
        return x * Decimal(str(factor))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(bi(
            "高さ・水深の数値と単位を確認してください。",
            "Check heights, depths and units.",
        )) from exc


def _sounding_stamp(row, spec, tz):
    stamp = row[spec["columns"][4]]
    if spec["unit"] == "split":
        a = spec.get("date_column")
        if a is None or a in spec["columns"]:
            raise ValueError
        date = day(row[a])
        if isinstance(stamp, (int, float)):
            if not 0 <= stamp < 1:
                raise ValueError
            stamp = dt.datetime.combine(date, dt.time()) + dt.timedelta(
                days=stamp
            )
        else:
            stamp = combined_time(str(date) + " " + stamp.strip(), tz)
    else:
        stamp = combined_time(stamp, tz)
    delta = (stamp.replace(tzinfo=tz) -
             dt.datetime(1970, 1, 1, tzinfo=dt.timezone.utc))
    return str(round(delta / dt.timedelta(milliseconds=1)))


def sounding(row, spec, tz):
    """The preview and conversion must use the same units and clock."""
    columns = spec["columns"]
    unit = spec["unit"]
    cells = [str(v) for v in row]
    try:
        if unit in ("datetime", "split"):
            cells[columns[4]] = _sounding_stamp(row, spec, tz)
            unit = "ms"
        if spec.get("factor", 1) != 1:
            cells[columns[2]] = str(_height(cells[columns[2]], spec["factor"]))
    except (IndexError, KeyError, ValueError, TypeError, OverflowError) as exc:
        raise ValueError(bi(
            "測深の日時・水深・列を確認してください。",
            "Check sounding date, time, depth and columns.",
        )) from exc
    return obs.canonical(cells, columns, unit)


def normalize_csv(path, output, spec, cancel):
    columns = spec["columns"]
    warnings = {}
    issues = {}
    scale = None
    zone = spec.get("zone", "+09:00")
    tz = c.parse_timezone(zone)[0]
    source = raw_rows(
        path, spec.get("sheet", 0), zone, spec.get("delimiter")
    )
    with output.open("w", encoding="utf8", newline="") as out:
        writer = csv.writer(out)
        for n, row in enumerate(source, 1):
            if cancel():
                raise ValueError(bi("中断", "Cancelled"))
            if n < spec["start"] or not any(str(v).strip() for v in row):
                writer.writerow([])
                continue
            try:
                raw, parsed, reason = sounding(row, spec, tz)
                if spec["unit"] == "auto":
                    current = abs(
                        Decimal(str(row[columns[4]]).strip())
                    ) < obs.Decimal("1e11")
                    if scale is not None and scale != current:
                        raise ValueError(
                            bi(
                                "UNIX秒とミリ秒が混在しています。",
                                "Mixed UNIX s and ms.",
                            )
                        )
                    scale = current
            except ValueError as e:
                raise ValueError(f"{n}: {e}") from e
            if reason != "ok":
                issues[reason] = issues.get(reason, 0) + 1
            if reason in ("invalid", "range"):
                warnings[str(n)] = reason
            writer.writerow(raw)
    return dict(invalid_coordinate_rows=warnings, coordinate_issues=issues)


def sheet_data(path, sheet, zone, delimiter=None, cancel=lambda: False):
    path = Path(path)
    if path.suffix.lower() in (".csv", ".tsv", ".txt"):
        rows = {}
        count = 0
        for i, row in enumerate(csv_source(path, delimiter), 1):
            if i % 1024 == 1 and cancel():
                raise ValueError(bi("中断", "Cancelled"))
            count += len(row)
            if len(row) > 26 or i > 1000000 or count > 2000000:
                raise ValueError(bi(
                    "水位表は26列・100万行・200万セルまでです。",
                    "Limit: 26 columns, 1 million rows, 2 million cells.",
                ))
            if any(cell.strip() for cell in row):
                rows[i] = {j: v.strip() for j, v in enumerate(row)}
        return [path.stem], rows
    names, cells = c.read_water_xlsx(
        path, c.parse_timezone(zone)[0], preview_sheet=sheet
    )
    rows = {}
    for name, value in cells.items():
        n = int(name[1:])
        if n > 1048576:
            raise ValueError(bi("シートの行番号が不正です。", "Invalid sheet row."))
        rows.setdefault(n, {})[ord(name[0]) - 65] = value
    return names, rows


def sounding_header(row):
    """Treat explicit metric labels as depth, but require manual units."""
    fields = []
    for value in row:
        label = unicodedata.normalize("NFKC", value).casefold().strip()
        if re.fullmatch(
            r"(?:depth|depth_raw|水深)[ _]*(?:[([] *)?(?:cm|mm|m) *[)\]]?",
            label,
        ):
            label = "depth"
        if label in ("datetime", "date_time", "date and time", "観測日時"):
            label = "time"
        if label in ("水温(°c)", "temperature (°c)"):
            label = "temperature"
        fields.append(label)
    return obs.infer(fields)


def _small_height_unit(rows):
    """Require the existing manual choice for e.g. 水位（cm） and Level [mm]."""
    for row in rows:
        for value in row:
            label = unicodedata.normalize("NFKC", str(value)).casefold()
            if re.search(r"(?<![a-z])(?:cm|mm)(?![a-z])", label):
                return True
    return False


def day(v):
    if isinstance(v, (int, float)) and 25569 <= v <= 2958465 and v == int(v):
        return c.EXCEL_EPOCH.date() + dt.timedelta(days=int(v))
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    text = str(v).strip()
    if re.fullmatch(r"[0-9]{8}", text):
        return dt.datetime.strptime(text, "%Y%m%d").date()
    return dt.datetime.strptime(text.replace("/", "-"), "%Y-%m-%d").date()


def clock(v):
    if isinstance(v, (int, float)):
        s = v * 86400
    else:
        text = str(v).strip()
        if re.fullmatch(r"[0-9]:[0-9]{2}(:[0-9]{2})?", text):
            text = "0" + text
        t = dt.time.fromisoformat(text)
        if t.tzinfo is not None:
            raise ValueError
        s = t.hour * 3600 + t.minute * 60 + t.second + t.microsecond / 1e6
    if not 0 <= s < 86400 or round(s) == 86400 or abs(round(s) - s) > 1e-4:
        raise ValueError
    return round(s)


def combined_time(value, tz=None):
    """Recognize Excel serials and date-time strings."""
    if isinstance(value, (float, int)):
        if not 25569 <= value < 2958466:
            raise ValueError
        stamp = c.EXCEL_EPOCH + dt.timedelta(days=value)
    elif c._is_combined_datetime_value(value):
        stamp = c._parse_datetime_text(value)
        if stamp.tzinfo is not None:
            if tz is None:
                raise ValueError
            stamp = stamp.astimezone(tz).replace(tzinfo=None)
    else:
        raise ValueError
    return stamp


class _FractionError(ValueError):
    """The standard level format cannot store fractional seconds."""


def rounded(stamp, elevation):
    # Match the native C/D millisecond reader. Relative water is in seconds.
    if elevation:
        millis = round((stamp - c.EXCEL_EPOCH).total_seconds() * 1000)
        return c.EXCEL_EPOCH + dt.timedelta(milliseconds=millis)
    micros = stamp.microsecond
    if min(micros, 1000000 - micros) > 1000:
        raise _FractionError
    return stamp.replace(microsecond=0) + dt.timedelta(
        seconds=int(micros > 500000)
    )


def combined_column(rows, start, cols, tz=None):
    if cols[1] is None or cols[0] not in (None, cols[1]):
        return False
    try:
        combined_time(rows[start][cols[1]], tz)
        return True
    except (KeyError, ValueError, OverflowError):
        return False


def elevation_header(rows, start, col):
    for n in range(max(1, start - 8), start):
        text = unicodedata.normalize("NFKC", str(rows.get(n, {}).get(col, "")))
        if re.search(
            r"水面標高|^標高|elevation|(?<![a-z])EL(?![a-z])", text, re.I
        ):
            return True
    return False


def suggest(rows, title, tz=None):
    try:
        date = day(title).isoformat()
    except ValueError:
        date = ""
    for n, r in sorted(rows.items()):
        keys = sorted(k for k, v in r.items() if not obs.missing(v))
        for mode in ("split", "combined", "clock"):
            size = 3 if mode == "split" else 2
            for index in range(len(keys) - size + 1):
                fields = keys[index: index + size]
                time, level = fields[-2:]
                try:
                    if mode == "split":
                        day(r[fields[0]])
                        # A combined column can start at exact midnight.
                        next_date = rows.get(n + 1, {}).get(fields[0])
                        if (
                            isinstance(next_date, float)
                            and next_date >= 25569
                            and not next_date.is_integer()
                        ):
                            continue
                    if mode == "combined":
                        combined_time(r[time], tz)
                    else:
                        clock(r[time])
                    if not math.isfinite(float(r[level])):
                        continue
                except (ValueError, TypeError, OverflowError):
                    continue
                a = fields[0] if mode == "split" else None
                el = None
                if not elevation_header(rows, n, level):
                    el = next((k for k in keys if k not in fields
                               and elevation_header(rows, n, k)), None)
                return n, (a, time, level, el), date
    return 1, (None, None, None, None), date


def water_values(rows, spec, cancel=lambda: False):
    a, b, level, el = spec["columns"]
    tz = c.parse_timezone(spec["zone"])[0] if spec.get("zone") else None
    combined = combined_column(rows, spec["start"], spec["columns"], tz)
    el_only = spec.get("level_is_el", False)
    cols = [v for v in (b, level, el) if v is not None]
    if not combined and a is not None:
        cols.append(a)
    if (
        len(cols) != len(set(cols))
        or b is None
        or level is None
        or (el_only and el is not None)
    ):
        raise ValueError(
            bi(
                "時刻と水位は必須です。日時1列以外は列を重複させないでください。",
                "Choose distinct columns except for a combined timestamp.",
            )
        )
    date = None
    if not combined and a is None:
        try:
            date = day(spec["date"])
        except (ValueError, TypeError, KeyError) as exc:
            raise ValueError(
                bi(
                    "時刻のみの表には開始日（YYYY-MM-DD）が必要です。日時列と開始行も確認してください。",
                    "Enter a start date (YYYY-MM-DD) for times without dates, "
                    "or check the timestamp column and first row.",
                )
            ) from exc
    last = None
    output = []
    for n in range(spec["start"], spec["end"] + 1):
        if (n - spec["start"]) % 1024 == 0 and cancel():
            raise ValueError(bi("中断", "Cancelled"))
        try:
            r = rows[n]
            explicit = combined or (
                a is not None and not obs.missing(r.get(a))
            )
            if combined:
                stamp = combined_time(r[b], tz)
                stamp = rounded(stamp, el_only)
                date = stamp.date()
                sec = (
                    stamp - dt.datetime.combine(date, dt.time())
                ).total_seconds()
            else:
                if explicit:
                    date = day(r[a])
                sec = clock(r[b])
            if not date:
                raise ValueError
            if (
                last
                and not explicit
                and last[1] - sec >= 43200
                and spec["rollover"]
            ):
                date += dt.timedelta(days=1)
            if last and (date, sec) <= last:
                raise ValueError
            last = date, sec
            values = [
                float(_height(r[k], spec["factor"]))
                for k in (level, el)
                if k is not None
            ]
            if not all(math.isfinite(v) for v in values):
                raise ValueError
            output.append(
                [(date - c.EXCEL_EPOCH.date()).days, sec / 86400, *values]
            )
        except (ValueError, KeyError, TypeError, OverflowError) as e:
            if isinstance(e, _FractionError):
                raise ValueError(
                    bi(
                        "相対水位の日時は秒単位です。1ミリ秒を超える端数があります。行 ",
                        "Level requires seconds (1 ms tolerance). Row ",
                    )
                    + str(n)
                ) from e
            raise ValueError(
                bi(
                    "水位表の欠測・重複・日付・時刻・列を確認してください。行 ",
                    "Check columns, missing values, date or time order. Row ",
                )
                + str(n)
            ) from e
    if len(output) < 2:
        raise ValueError(
            bi(
                "観測は2件以上必要です。",
                "At least two observations are required.",
            )
        )
    return output


def write_water(path, values, elevation_only=False):
    """Minimal numeric OOXML with built-in date/time formats, no formulas."""
    ns = c.NS["s"]
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    parts = "http://schemas.openxmlformats.org/package/2006/relationships"
    mime = "application/vnd.openxmlformats-officedocument.spreadsheetml."

    def part(name):
        # Stable normalized inputs keep their identities across runs.
        item = zipfile.ZipInfo(name)
        item.compress_type = zipfile.ZIP_DEFLATED
        item.create_system = 3
        return item

    with zipfile.ZipFile(path, "x", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr(
            part("[Content_Types].xml"),
            '<Types xmlns="http://schemas.openxmlformats.org/'
            'package/2006/content-types">\n'
            '<Default Extension="rels" ContentType="application/'
            'vnd.openxmlformats-package.relationships+xml"/>\n'
            '<Default Extension="xml" ContentType="application/xml"/>\n'
            '<Override PartName="/xl/workbook.xml" '
            f'ContentType="{mime}sheet.main+xml"/>\n'
            '<Override PartName="/xl/worksheets/sheet1.xml" '
            f'ContentType="{mime}worksheet+xml"/>\n'
            '<Override PartName="/xl/styles.xml" '
            f'ContentType="{mime}styles+xml"/></Types>',
        )
        z.writestr(
            part("_rels/.rels"),
            f'<Relationships xmlns="{parts}">'
            f'<Relationship Id="rId1" Type="{rel}/officeDocument" '
            'Target="xl/workbook.xml"/></Relationships>',
        )
        z.writestr(
            part("xl/workbook.xml"),
            f'<workbook xmlns="{ns}" xmlns:r="{rel}">'
            '<sheets><sheet name="Water" sheetId="1" r:id="rId1"/>'
            "</sheets></workbook>",
        )
        z.writestr(
            part("xl/_rels/workbook.xml.rels"),
            f'<Relationships xmlns="{parts}">'
            f'<Relationship Id="rId1" Type="{rel}/worksheet" '
            'Target="worksheets/sheet1.xml"/>'
            f'<Relationship Id="rId2" Type="{rel}/styles" '
            'Target="styles.xml"/></Relationships>',
        )
        z.writestr(
            part("xl/styles.xml"),
            f'<styleSheet xmlns="{ns}">'
            '<fonts count="1"><font><sz val="11"/>'
            '<name val="Calibri"/></font></fonts>\n'
            '<fills count="2">'
            '<fill><patternFill patternType="none"/></fill>'
            '<fill><patternFill patternType="gray125"/></fill></fills>\n'
            '<borders count="1"><border/></borders>'
            '<cellStyleXfs count="1">'
            '<xf numFmtId="0" fontId="0" fillId="0" borderId="0"/>'
            "</cellStyleXfs>\n"
            '<cellXfs count="4"><xf numFmtId="0" xfId="0"/>'
            '<xf numFmtId="14" xfId="0" applyNumberFormat="1"/>'
            '<xf numFmtId="21" xfId="0" applyNumberFormat="1"/>'
            '<xf numFmtId="22" xfId="0" applyNumberFormat="1"/></cellXfs>\n'
            '<cellStyles count="1"><cellStyle name="Normal" xfId="0" '
            'builtinId="0"/></cellStyles></styleSheet>',
        )
        with z.open(part("xl/worksheets/sheet1.xml"), "w") as f:
            f.write(
                (
                    f'<worksheet xmlns="{ns}"><cols>'
                    '<col min="1" max="4" width="19" customWidth="1"/>'
                    '</cols><sheetData><row r="1">'
                ).encode()
            )
            columns = "ABCD"[: len(values[0])]
            titles = ("Date", "Time", "Level (m)", "Elevation (m)")
            styles = (1, 2, 0, 0)
            if elevation_only:
                columns, titles, styles = (
                    "CD",
                    ("Date and time", "EL.m"),
                    (3, 0),
                )
            for k, title in zip(columns, titles):
                f.write(
                    (
                        f'<c r="{k}1" t="inlineStr">'
                        f"<is><t>{title}</t></is></c>"
                    ).encode()
                )
            f.write(b"</row>")
            for n, row in enumerate(values, 2):
                if elevation_only:
                    row = (row[0] + row[1], row[2])
                cells = "".join(
                    f'<c r="{k}{n}" s="{i}"><v>{v}</v></c>'
                    for k, i, v in zip(columns, styles, row)
                )
                f.write(f'<row r="{n}">{cells}</row>'.encode())
            f.write(b"</sheetData></worksheet>")


def normalize(path, output, spec, zone, cancel):
    if spec["type"] == "csv":
        return normalize_csv(path, output, dict(spec, zone=zone), cancel)
    names, rows = sheet_data(
        path, spec.get("sheet", 0), zone, spec.get("delimiter"), cancel
    )
    values = water_values(rows, dict(spec, zone=zone), cancel)
    write_water(output, values, spec.get("level_is_el", False))
    return dict(sheet_name=names[spec.get("sheet", 0)], rows=len(values))
