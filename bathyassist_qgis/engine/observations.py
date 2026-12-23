"""Shared input contract. Leave both correction algorithms independent."""
import csv
import datetime as dt
import math
from decimal import Decimal, InvalidOperation

if __package__:
    from ..i18n import bi
    from . import policy
else:
    import policy

    def bi(ja, en):
        return ja

MISSING = {"", "na", "n/a", "null", "nan", "none", "#n/a"}
ALIASES = (
    {"lat", "latitude", "緯度"},
    {"lon", "lng", "longitude", "longtitude", "経度"},
    {"depth", "depth_m", "depth_raw_m", "水深", "水深(m)", "水深m"},
    {"temperature_c", "temperature", "temp_c", "temp", "水温", "水温(℃)"},
    {
        "unix_ms",
        "timestamp_ms",
        "time_unix_ms",
        "timestamp",
        "unix",
        "時刻",
        "日時",
        "time",
    },
)


def missing(x):
    return str(x).strip().lower() in MISSING


def coord(x, limit):
    if missing(x):
        return None, "missing"
    try:
        v = float(x)
    except (ValueError, TypeError):
        return None, "invalid"
    if not math.isfinite(v):
        return None, "invalid"
    if abs(v) > limit:
        return None, "range"
    return v, ""


def coordinates(y, x):
    lat, a = coord(y, 90)
    lon, b = coord(x, 180)
    if "invalid" in (a, b):
        reason = "invalid"
    elif "range" in (a, b):
        reason = "range"
    elif a and b:
        reason = "missing"
    elif a or b:
        reason = "partial"
    elif lat == lon == 0 and not policy.zero.get():
        reason = "zero_pair"
    else:
        reason = "ok"
    return lat, lon, reason


def epoch(v, unit="auto"):
    try:
        x = Decimal(str(v).strip())
        if (
            not x.is_finite()
            or x.copy_abs() >= Decimal("1e15")
            or (x and x.adjusted() < -3)
        ):
            raise ValueError
        if unit not in ("auto", "ms", "s"):
            raise ValueError
        if unit == "s" or (unit == "auto" and 1e8 <= abs(x) < 1e11):
            x *= 1000
        elif unit == "auto" and abs(x) < 1e8:
            raise ValueError
        if x != x.to_integral_value():
            raise ValueError
        return int(x)
    except (InvalidOperation, ValueError, OverflowError):
        raise ValueError(
            bi(
                "UNIX秒またはミリ秒を確認してください。",
                "Check UNIX seconds or milliseconds.",
            )
        ) from None


def infer(fields):
    (
        "Return (first data record, "
        "0-based column indices) or require manual mapping."
    )
    header = [v.strip().lower() for v in fields]
    if {"depth_ref_m", "depth_corrected_m", "gps_valid"} & set(header):
        raise ValueError(
            bi(
                "補正済み全件CSVの取り込みを使用してください。",
                "Use the corrected CSV importer.",
            )
        )
    columns = [
        [i for i, v in enumerate(header) if v in names] for names in ALIASES
    ]
    if all(len(a) == 1 or (j == 3 and not a) for j, a in enumerate(columns)):
        return 2, [a[0] if a else None for a in columns]
    if len(header) in (4, 5):
        ts = []
        for i in range(3, len(header)):
            try:
                epoch(header[i])
                ts.append(i)
            except ValueError:
                pass
        if len(ts) == 1:
            return 1, [0, 1, 2, None if len(header) == 4 else 7-ts[0], ts[0]]
    raise ValueError(bi("列を判定できません。01 の列割当で確認してください。",
                        "Ambiguous fields. Use column mapping under 01."))


def canonical(line, cols, unit="auto"):
    if len([i for i in cols if i is not None]) != len(
        set(i for i in cols if i is not None)
    ):
        raise ValueError(bi("列が重複しています。", "Column used twice."))
    try:
        y, x, depth, temp, stamp = [
            line[i].strip() if i is not None else "" for i in cols
        ]
        z = float(depth)
        c = None if missing(temp) or float(temp) == -9999 else float(temp)
        if not math.isfinite(z) or (
            c is not None and (not math.isfinite(c) or abs(c) >= 1e8)
        ):
            raise ValueError
    except (ValueError, IndexError, TypeError):
        raise ValueError(
            bi(
                "列数・水深・水温を確認してください。",
                "Check columns, depth and temperature.",
            )
        ) from None
    t = epoch(stamp, unit)
    # The staged five-column CSV is read back in auto mode. Do not allow
    # the confirmation and the actual import to disagree by a factor of 1000.
    if unit != "auto" and abs(t) < 100_000_000_000:
        raise ValueError(bi("ミリ秒に統一すると秒と区別できません。時刻単位と元の値を確認してください。",
                            "Ambiguous normalized timestamp. "
                            "Check units and original values."))
    lat, lon, reason = coordinates(y, x)
    # Never export an invalid coordinate string into a spreadsheet cell.
    raw = (y if lat is not None else "", x if lon is not None else "",
           depth, temp if c is not None else "", str(t))
    return raw, (lat, lon, z, c, t), reason


class Records(list):
    """Extra metadata does not alter the eight-element legacy tuple."""
    def __init__(self):
        super().__init__()
        self.reasons = {}


def read(path, offset, tz, sound=False):
    raw, data = [], Records()
    time_scale = None
    cols = None
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for n, line in enumerate(csv.reader(stream), 1):
            if not any(s.strip() for s in line):
                continue
            try:
                if cols is None:
                    start, cols = infer(line)
                    width = len(line)
                    if start == 2:
                        continue
                if len(line) != width:
                    raise ValueError(
                        bi(
                            "途中で列数が変わりました。",
                            "Column count changed.",
                        )
                    )
                cells, (lat, lon, depth, temp, timestamp), reason = canonical(
                    line, cols
                )
                current_scale = abs(Decimal(line[cols[4]].strip())) < Decimal(
                    "1e11"
                )
                if time_scale is not None and time_scale != current_scale:
                    raise ValueError(
                        bi(
                            "UNIX秒とミリ秒が混在しています。",
                            "Mixed UNIX s and ms.",
                        )
                    )
                time_scale = current_scale
                if (
                    sound
                    and depth > 0
                    and (temp is None or not -2 <= temp <= 45)
                ):
                    raise ValueError(
                        bi(
                            "水温欠測または範囲外。音速補正をオフにしてください。",
                            "Missing or invalid temperature. Disable "
                            "sound speed correction.",
                        )
                    )
                t = timestamp + offset
                stamp = (
                    (
                        dt.datetime(1970, 1, 1, tzinfo=dt.timezone.utc)
                        + dt.timedelta(milliseconds=t)
                    )
                    .astimezone(tz)
                    .isoformat(timespec="milliseconds")
                )
                raw.append(cells)
                data.append((n, lat, lon, depth, temp, timestamp, t, stamp))
                if reason != "ok":
                    data.reasons[n] = reason
            except (ValueError, OverflowError) as e:
                raise ValueError(f"{path.name} [{n}] {e}") from e
    if not data:
        raise ValueError(bi("観測記録がありません。", "No observations."))
    unique = set(r[5] for r in data)
    if (
        len(data) >= 100
        and len(unique) <= max(2, len(data) // 1000)
        and all(t % 1000000 == 0 for t in unique)
    ):
        raise ValueError(
            bi(
                "時刻が大幅に丸められています。元のCSVを再出力してください。",
                "Severely rounded timestamps. Export the original CSV again.",
            )
        )
    return raw, data
