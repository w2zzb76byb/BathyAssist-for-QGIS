from __future__ import annotations
from ..i18n import tr as _t

import csv
import hashlib
import math
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone, timedelta
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree, Delaunay, QhullError
from matplotlib.path import Path as PolygonPath

JST = timezone(timedelta(hours=9))


@dataclass
class Settings:
    output_step_m: float = 0.05
    bin_m: float = 0.5
    band_half_m: float = 3.0
    max_gap_m: float = 3.0
    cluster_radius_m: float = 0.0
    min_unique: int = 10
    min_span_m: float = 5.0
    area_max_edge_m: float = 10.0
    area_radius_m: float = 5.0
    water_max_gap_s: float = 600.0
    bends: int = -1
    isolated_threshold_m: float = 0.0
    representative: str = "median"
    area_method: str = "TIN"
    idw_power: float = 2.0
    idw_neighbors: int = 8
    track_filter: bool = (
        False  # legacy projects preserve their calculation until enabled
    )
    track_search_m: float = 9.0
    track_ambiguity_m: float = 2.0
    track_jump_m: float = 5.0
    track_gap_s: float = 15.0
    track_turn_m: float = 2.0
    track_min_span_m: float = 5.0
    track_min_unique: int = 8
    track_min_progress: float = 0.40
    track_max_angle_deg: float = 45.0
    track_height_warning_m: float = 0.20
    track_transit_cross_m: float = 3.0
    track_transit_ratio: float = 1.5

    def validate(self):
        for key in (
            "output_step_m",
            "bin_m",
            "band_half_m",
            "max_gap_m",
            "min_span_m",
            "area_max_edge_m",
            "area_radius_m",
            "water_max_gap_s",
        ):
            if (
                not np.isfinite(getattr(self, key))
                or getattr(self, key) <= 0
            ):
                raise ValueError(
                    _t("{0} は正の有限値にしてください。").format(key)
                )
        if self.output_step_m < 0.01:
            raise ValueError(
                _t(
                    "出力間隔の下限は 0.01 m です。出力間隔は測定精度ではありません。"
                )
            )
        if (
            not np.isfinite(self.isolated_threshold_m)
            or self.isolated_threshold_m < 0
        ):
            raise ValueError(
                _t("孤立点しきい値は0以上の有限値にしてください。")
            )
        if (
            self.area_method not in ("TIN", "IDW")
            or not np.isfinite(self.idw_power)
            or self.idw_power <= 0
            or self.idw_power > 10
            or not isinstance(self.idw_neighbors, int)
            or not 3 <= self.idw_neighbors <= 64
        ):
            raise ValueError(
                _t(
                    "面補間方式、IDWべき指数 (0 < p <= 10) または近傍点数"
                    " (3～64) が不正です。"
                )
            )
        if self.representative not in ("median", "mean"):
            raise ValueError(
                _t("代表値は中央値または平均値を指定してください。")
            )
        if not isinstance(self.track_filter, bool):
            raise ValueError(_t("軌跡選別設定が不正です。"))
        for key in (
            "track_search_m",
            "track_ambiguity_m",
            "track_jump_m",
            "track_gap_s",
            "track_turn_m",
            "track_min_span_m",
            "track_height_warning_m",
            "track_transit_cross_m",
            "track_transit_ratio",
        ):
            if (
                not np.isfinite(getattr(self, key))
                or getattr(self, key) <= 0
            ):
                raise ValueError(
                    _t("{0} は正の有限値にしてください。").format(key)
                )
        if (
            not isinstance(self.track_min_unique, int)
            or self.track_min_unique < 3
            or not 0 < self.track_min_progress <= 1
            or not 0 < self.track_max_angle_deg <= 90
        ):
            raise ValueError(_t("軌跡選別の点数・方向条件が不正です。"))
        if (
            self.min_unique < 3
            or self.cluster_radius_m < 0
            or self.bends < -1
        ):
            raise ValueError(_t("検出条件または折れ点数が不正です。"))


@dataclass
class Survey:
    path: str
    name: str
    date: str
    sha256: str
    data: (
        np.ndarray
    )  # latitude, longitude, depth, temperature, unix_ms, bed_elevation
    rows: np.ndarray
    quality: dict
    mode: str = "line"
    constant_level_m: float | None = None
    datum: str = ""
    raw_depth: np.ndarray | None = None
    track_segments: np.ndarray | None = None


@dataclass
class Section:
    id: str
    a: list
    b: list
    diagnostics: dict = field(default_factory=dict)
    river_station_m: float | None = None

    @property
    def length(self):
        return float(np.linalg.norm(np.array(self.b) - self.a))

    @property
    def direction(self):
        if self.length <= 0:
            raise ValueError(_t("測線の両端が同じ位置です。"))
        return (np.array(self.b) - self.a) / self.length


@dataclass
class Profile:
    section: Section
    survey_name: str
    date: str
    s: np.ndarray
    z: np.ndarray
    valid_edges: np.ndarray
    kind: str
    datum: str
    warnings: list = field(default_factory=list)
    raw_s: np.ndarray = field(default_factory=lambda: np.array([]))
    raw_z: np.ndarray = field(default_factory=lambda: np.array([]))
    raw_rows: np.ndarray = field(
        default_factory=lambda: np.array([], dtype=int)
    )
    metadata: dict = field(default_factory=dict)

    left_offset_m: np.ndarray = field(default_factory=lambda: np.array([]))

    def evaluate(self, x):
        x = np.asarray(x, dtype=float)
        out = np.full(x.shape, np.nan)
        if not len(self.s):
            return out
        ix = np.searchsorted(self.s, x, side="right") - 1
        inside = (ix >= 0) & (ix < len(self.s) - 1)
        ii = np.clip(ix, 0, max(0, len(self.s) - 2))
        if len(self.s) > 1:
            good = inside & self.valid_edges[ii]
            k = ii[good]
            w = (x[good] - self.s[k]) / (self.s[k + 1] - self.s[k])
            out[good] = self.z[k] * (1 - w) + self.z[k + 1] * w
        # An isolated observed knot is a valid point, but never creates a
        # valid interval.
        near = np.searchsorted(self.s, x)
        near = np.clip(near, 0, len(self.s) - 1)
        exact = np.isclose(self.s[near], x, rtol=0, atol=1e-9)
        out[exact] = self.z[near[exact]]
        return out

    def grid(self, step):
        n = int(np.ceil(self.section.length / step))
        if n > 200000:
            raise ValueError(
                _t("出力点が多すぎます。間隔を広げてください。")
            )
        x = np.unique(np.r_[np.arange(n) * step, self.section.length])
        return x, self.evaluate(x)


def sha_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as src:
        for chunk in iter(lambda: src.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def parse_time(value, tz=JST):
    value = str(value).strip()
    try:
        x = float(value)
        if np.isfinite(x):
            return x * 1000 if 1e8 < x < 1e11 else x
    except ValueError:
        pass
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=tz)
    return dt.timestamp() * 1000


def load_survey(path, mode="line", name=None, tz=JST):
    path = Path(path)
    raw = path.read_bytes()
    try:
        txt = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        txt = raw.decode("cp932")
    from itertools import chain

    digest = hashlib.sha256(raw).hexdigest()
    del raw
    lines = (
        (i + 1, r)
        for i, r in enumerate(csv.reader(txt.splitlines()))
        if r and any(v.strip() for v in r)
    )
    del txt
    first = next(lines, None)
    if first is None:
        raise ValueError(_t("CSVが空です。"))
    aliases = {
        "lat": ["latitude", "lat", "緯度"],
        "lon": ["longitude", "longtitude", "lon", "lng", "経度"],
        "depth": [
            "depth",
            "depth_m",
            "水深",
            "水深m",
            "水深(m)",
            "corrected_depth_m",
        ],
        "temp": ["temperature", "temperature_c", "temp_c", "temp", "水温"],
        "time": [
            "timestamp",
            "unix_ms",
            "timestamp_ms",
            "time",
            "日時",
            "時刻",
            "timestamp_jst",
        ],
        "bed": [
            "bed_elevation_m",
            "bed_elevation",
            "河床標高",
            "河床標高(m)",
        ],
    }
    header = [v.strip().lower() for v in first[1]]
    has_header = any(v in aliases["lat"] for v in header)
    if (
        has_header
        and "longtitude" in header
        and sum(v in aliases["lon"] for v in header) > 1
    ):
        raise ValueError(_t("CSV見出しが重複しています。"))
    if (
        has_header
        and "depth_corrected_m" in header
        and "depth_ref_m" not in header
    ):
        raise ValueError(
            _t(
                "追記CSVではなく調査別 depth_corrected_all.csv または"
                " qgis_depth_points.csv を選択してください。"
            )
        )
    mapping = {}
    corrected = has_header and "depth_ref_m" in header
    if has_header:
        for key, options in aliases.items():
            mapping[key] = next(
                (i for i, v in enumerate(header) if v in options), None
            )
        if corrected:
            mapping["depth"] = header.index("depth_ref_m")
            mapping["bed"] = (
                header.index("bed_el_m_provisional")
                if "bed_el_m_provisional" in header
                else None
            )
            mapping["time"] = (
                header.index("time_aligned_unix_ms")
                if "time_aligned_unix_ms" in header
                else None
            )
        if (
            mapping["lat"] is None
            or mapping["lon"] is None
            or (mapping["depth"] is None and mapping["bed"] is None)
        ):
            raise ValueError(
                _t(
                    "緯度・経度と、水深または河床標高の列が必要です。"
                    "列名の例は説明書を参照してください。"
                )
            )
    else:
        lines = chain([first], lines)
        from .observations import infer

        _, cols = infer(header)
        mapping = dict(
            zip(("lat", "lon", "depth", "temp", "time"), cols), bed=None
        )
    # First occurrence, including duplicate non-coordinate column names.
    columns = {k: header.index(k) for k in set(header)} if corrected else {}
    # Merged raw snapshots retain the same segment IDs as corrected rows.
    segment_col = columns.get("track_segment_id")
    if has_header and not corrected and {
        "track_segment_id", "survey_source_id", "source_csv_row"
    }.issubset(header):
        segment_col = header.index("track_segment_id")
    indices = tuple(mapping[k] for k in (
        "lat", "lon", "depth", "temp", "time", "bed"
    ))
    data = []
    source_rows = []
    segments = []
    bad = 0
    raw_depth = []
    corrected_bed = False
    references = set()
    for line_no, r in lines:
        vals = []
        for index, j in enumerate(indices):
            try:
                v = (
                    (parse_time(r[j], tz) if index == 4 else float(r[j]))
                    if j is not None and r[j].strip()
                    else np.nan
                )
            except (ValueError, IndexError, OverflowError):
                v = np.nan
            vals.append(v)
        if not (math.isfinite(vals[0]) and math.isfinite(vals[1])):
            bad += 1
        if corrected:
            # Preserve original source row and reject excluded rows without
            # inventing values.
            def cell(key):
                col = columns.get(key)
                if col is not None and col < len(r):
                    return r[col].strip()
                return ""

            try:
                measured = float(cell("depth_raw_m"))
            except ValueError:
                measured = np.nan
            valid_raw = (
                cell("gps_valid") == "1"
                and cell("depth_valid") == "1"
                and cell("water_coverage") == "in_range"
                and cell("review_depth_flag") == "0"
            )
            raw_depth.append(
                measured
                if valid_raw and measured >= 0 and np.isfinite(measured)
                else np.nan
            )
            if "gps_valid" in header and cell("gps_valid").lower() not in (
                "1",
                "true",
            ):
                vals[:2] = [np.nan, np.nan]
            # Keep the trace, row ID and time for diagnostics. A present
            # quality flag must explicitly clear the height for profile use.
            if (
                (
                    "depth_valid" in header
                    and cell("depth_valid").lower() not in ("1", "true")
                )
                or (
                    "water_coverage" in header
                    and cell("water_coverage") != "in_range"
                )
                or (
                    "review_depth_flag" in header
                    and cell("review_depth_flag").lower()
                    not in ("0", "false")
                )
            ):
                vals[2] = vals[5] = np.nan
            if cell("reference_el_m"):
                corrected_bed = True
                try:
                    references.add(float(cell("reference_el_m")))
                except ValueError:
                    raise ValueError(_t("基準標高が不正です。"))
            if cell("reference_level_m"):
                try:
                    references.add(float(cell("reference_level_m")))
                except ValueError:
                    raise ValueError(_t("基準水位が不正です。"))
            if "source_row" in header:
                try:
                    line_no = int(cell("source_row"))
                except ValueError:
                    raise ValueError(_t("source_row が不正です。"))
        if segment_col is not None:
            try:
                segment = int(r[segment_col])
                if not 0 < segment <= 2**63 - 1:
                    raise ValueError
            except (ValueError, IndexError) as exc:
                raise ValueError(_t("source_row が不正です。")) from exc
            segments.append(segment)
        data.append(vals)
        source_rows.append(line_no)
    if not data:
        raise ValueError(_t("CSVにデータ行がありません。"))
    a = np.asarray(data, float)
    del data
    from .policy import zero

    coord = (
        np.isfinite(a[:, :2]).all(axis=1)
        & (np.abs(a[:, 0]) <= 90)
        & (np.abs(a[:, 1]) <= 180)
        & (zero.get() | ~np.all(a[:, :2] == 0, axis=1))
    )
    t = a[np.isfinite(a[:, 4]), 4]
    unique_t = np.unique(t)
    usable_time = len(unique_t) > 1 and len(unique_t) >= max(
        2, 0.01 * len(t)
    )
    date = (
        datetime.fromtimestamp(float(np.median(t)) / 1000, tz)
        .date()
        .isoformat()
        if len(t)
        else "unknown"
    )
    uq = np.unique(a[coord, :2], axis=0)
    lat = np.unique(uq[:, 0])
    lon = np.unique(uq[:, 1])
    quality = {
        "rows": len(a),
        "gps_rows": int(coord.sum()),
        "unique_xy": len(uq),
        "invalid_coordinate_rows": int((~coord).sum()),
        "malformed_coordinate_rows": bad,
        "unique_times": len(unique_t),
        "time_usable": bool(usable_time),
        "duplicate_times": len(t) - len(unique_t),
        "time_reversals": int(np.sum(np.diff(t) < 0)),
        "latitude_step_deg": (
            float(np.min(np.diff(lat)))
            if len(lat) > 1
            else None
        ),
        "longitude_step_deg": (
            float(np.min(np.diff(lon)))
            if len(lon) > 1
            else None
        ),
        "column_mapping": mapping,
        "gps_interpolation": "disabled in beta; recorded coordinates only",
    }
    if corrected:
        if len(set(source_rows)) != len(source_rows):
            raise ValueError(
                _t(
                    "source_row が重複しています。調査別CSVを選択してください。"
                )
            )
        if (
            any(not np.isfinite(v) for v in references)
            or len(references) > 1
        ):
            raise ValueError(
                _t(
                    "補正済みCSV内に異なる基準水位が混在しています。"
                    "調査別CSVを指定してください。"
                )
            )
        if "survey_index" in header:
            raise ValueError(
                _t(
                    "統合CSVではなく調査別の depth_corrected_all.csv または"
                    " qgis_depth_points.csv を指定してください。"
                )
            )
        quality.update(
            corrected_input=True,
            corrected_bed=bool(corrected_bed or np.isfinite(a[:, 5]).any()),
            reference_m=next(iter(references), None),
        )
    return Survey(
        str(path.resolve()),
        name or path.stem,
        date,
        digest,
        a,
        np.asarray(source_rows, int),
        quality,
        mode,
        raw_depth=np.array(raw_depth) if corrected else None,
        track_segments=np.asarray(segments, np.int64) if segments else None,
    )


def coordinate_mask(survey):
    from .policy import zero

    a = survey.data
    return (
        np.isfinite(a[:, :2]).all(axis=1)
        & (np.abs(a[:, 0]) <= 90)
        & (np.abs(a[:, 1]) <= 180)
        & (
            getattr(survey, "allow_zero", zero.get())
            | ~np.all(a[:, :2] == 0, axis=1)
        )
    )


def default_origin(survey):
    m = coordinate_mask(survey)
    if not m.any():
        raise ValueError(_t("座標を持つ測点がありません。"))
    return list(np.median(survey.data[m, :2], axis=0))


def to_xy(lat_lon, origin):
    "WGS84 ECEF -> shared local east/north plane (height=0). Max extent 10 km."
    p = np.asarray(lat_lon, float)
    lat = np.radians(p[:, 0])
    lon = np.radians(p[:, 1])
    la, lo = np.radians(origin)
    a = 6378137.0
    e2 = 6.6943799901413165e-3
    n = a / np.sqrt(1 - e2 * np.sin(lat) ** 2)
    ecef = np.c_[
        n * np.cos(lat) * np.cos(lon),
        n * np.cos(lat) * np.sin(lon),
        n * (1 - e2) * np.sin(lat),
    ]
    n0 = a / np.sqrt(1 - e2 * np.sin(la) ** 2)
    o = np.array(
        [
            n0 * np.cos(la) * np.cos(lo),
            n0 * np.cos(la) * np.sin(lo),
            n0 * (1 - e2) * np.sin(la),
        ]
    )
    R = np.array(
        [
            [-np.sin(lo), np.cos(lo), 0],
            [
                -np.sin(la) * np.cos(lo),
                -np.sin(la) * np.sin(lo),
                np.cos(la),
            ],
        ]
    )
    xy = (ecef - o) @ R.T
    if np.any(np.linalg.norm(xy, axis=1) > 10000):
        raise ValueError(
            _t(
                "基準点から10kmを超える測点があります。座標・対象区間を確認してください。"
            )
        )
    return xy


def groups_with_radius(points, radius):
    tree = cKDTree(points)
    neighbors = tree.query_ball_point(points, radius)
    core = np.array([len(n) >= 3 for n in neighbors])
    parent = np.arange(len(points))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, ns in enumerate(neighbors):
        if not core[i]:
            continue
        for j in ns:
            if core[j]:
                ri, rj = find(i), find(j)
                if ri != rj:
                    parent[max(ri, rj)] = min(ri, rj)
    labels = np.full(len(points), -1, int)
    for i in range(len(points)):
        if core[i]:
            labels[i] = find(i)
        else:
            cc = [j for j in neighbors[i] if core[j]]
            if cc:
                j = min(
                    cc,
                    key=lambda j: (
                        np.linalg.norm(points[i] - points[j]),
                        j,
                    ),
                )
                labels[i] = find(j)
    return [np.flatnonzero(labels == i) for i in sorted(set(labels) - {-1})]


def detect_sections(survey, origin, settings):
    settings.validate()
    if survey.mode == "area":
        raise ValueError(
            _t(
                "面データでは基準測線を読込むか、平面図で測線を指定してください。"
            )
        )
    xy = np.unique(
        to_xy(survey.data[coordinate_mask(survey), :2], origin), axis=0
    )
    if len(xy) < settings.min_unique:
        raise ValueError(_t("検出に必要な異なる座標が不足しています。"))
    dd, _ = cKDTree(xy).query(xy, k=min(4, len(xy)))
    radius = settings.cluster_radius_m or float(
        np.clip(np.median(dd[:, -1]) * 1.7, 1, 6)
    )
    gps = coordinate_mask(survey)
    track = to_xy(survey.data[gps, :2], origin)
    times = survey.data[gps, 4]

    def line_fit(pts):
        center = pts.mean(axis=0)
        _, _, vv = np.linalg.svd(pts - center, full_matrices=False)
        direction = vv[0]
        return center, direction

    def source_groups(rad):
        spatial = [
            xy[g]
            for g in groups_with_radius(xy, rad)
            if len(g) >= settings.min_unique
        ]
        spans = []
        for pts in spatial:
            center, direction = line_fit(pts)
            spans.append(float(np.ptp((pts - center) @ direction)))
        unusually_long = (
            any(
                span
                > 3
                * max(
                    settings.min_span_m,
                    float(
                        np.median(
                            [s for j, s in enumerate(spans) if i != j]
                        )
                    ),
                )
                for i, span in enumerate(spans)
            )
            if len(spans) > 1
            else False
        )
        temporal = False
        if (
            unusually_long
            and survey.quality["time_usable"]
            and not survey.quality["time_reversals"]
        ):
            jumps = np.linalg.norm(np.diff(track, axis=0), axis=1)
            gap = (jumps > max(10.0, 5 * rad)) | (np.diff(times) > 30000)
            if survey.track_segments is not None:
                gap |= np.diff(survey.track_segments[gps]) != 0
            cuts = np.flatnonzero(gap) + 1
            chunks = [np.unique(p, axis=0) for p in np.split(track, cuts)]
            chunks = [p for p in chunks if len(p) >= settings.min_unique]
            if len(chunks) > 1:
                temporal = True
        if not temporal:
            chunks = spatial
        # Rejoin separated visits/fragments only when both direction and
        # lateral position agree.
        again = True
        while again:
            again = False
            for i in range(len(chunks)):
                ci, ui = line_fit(chunks[i])
                for j in range(i + 1, len(chunks)):
                    cj, uj = line_fit(chunks[j])
                    angle = abs(np.dot(ui, uj))
                    crossdist = max(
                        abs(cross2(cj - ci, ui)), abs(cross2(cj - ci, uj))
                    )
                    pi = (chunks[i] - ci) @ ui
                    pj = (chunks[j] - ci) @ ui
                    gap = max(0.0, pi.min() - pj.max(), pj.min() - pi.max())
                    if (
                        angle > math.cos(math.radians(25))
                        and crossdist < math.sqrt(2) * rad
                        and gap < max(3 * rad, 5.0)
                    ):
                        chunks[i] = np.unique(
                            np.vstack([chunks[i], chunks[j]]), axis=0
                        )
                        chunks.pop(j)
                        again = True
                        break
                if again:
                    break
        return chunks, temporal

    rejected_by_radius = {}

    def candidates(rad):
        out = []
        chunks, temporal = source_groups(rad)
        for pts in chunks:
            c = pts.mean(axis=0)
            _, _, vt = np.linalg.svd(pts - c, full_matrices=False)
            u = vt[0]
            if u[0] < 0 or (abs(u[0]) < 1e-8 and u[1] < 0):
                u = -u
            s = (pts - c) @ u
            r = (pts - c) @ np.array([-u[1], u[0]])
            span = float(np.ptp(s))
            rms = float(np.sqrt(np.mean(r * r)))
            if span < settings.min_span_m or rms > span * 0.30:
                continue
            a = c + s.min() * u
            b = c + s.max() * u
            out.append(
                Section(
                    "",
                    a.tolist(),
                    b.tolist(),
                    dict(
                        source=survey.name,
                        source_sha256=survey.sha256,
                        support_unique=len(pts),
                        rms_cross_m=rms,
                        p95_cross_m=float(np.quantile(abs(r), 0.95)),
                        span_m=span,
                        radius_m=rad,
                        temporal_segmentation=temporal,
                        endpoint="observed extent, not confirmed bank",
                    ),
                )
            )
        rejected = []
        keep = []
        for i, sec in enumerate(out):
            others = [s for j, s in enumerate(out) if i != j]
            suspect = False
            if len(others) >= 2:
                theta = np.array(
                    [
                        np.arctan2(s.direction[1], s.direction[0])
                        for s in others
                    ]
                )
                axis = 0.5 * np.arctan2(
                    np.sin(2 * theta).mean(), np.cos(2 * theta).mean()
                )
                consistency = float(
                    np.hypot(
                        np.sin(2 * theta).mean(), np.cos(2 * theta).mean()
                    )
                )
                alignment = abs(
                    np.dot(sec.direction, [np.cos(axis), np.sin(axis)])
                )
                suspect = (
                    consistency > 0.75
                    and sec.length
                    > 2.5 * np.median([s.length for s in others])
                    and alignment < 0.5
                )
            if suspect:
                rejected.append(
                    dict(
                        a=sec.a,
                        b=sec.b,
                        reason=(
                            "long candidate nearly perpendicular to other"
                            " candidates; suspected transfer track"
                        ),
                        diagnostics=sec.diagnostics,
                    )
                )
            else:
                keep.append(sec)
        rejected_by_radius[rad] = rejected
        return sorted(
            keep,
            key=lambda x: (
                -np.mean([x.a[1], x.b[1]]),
                np.mean([x.a[0], x.b[0]]),
            ),
        )

    out = candidates(radius)
    counts = [len(candidates(radius * v)) for v in (0.8, 1, 1.2)]
    for i, sec in enumerate(out, 1):
        sec.id = f"S{i:02d}"
        sec.diagnostics["radius_sensitivity_counts"] = counts
    report = dict(
        radius_m=radius,
        counts_at_80_100_120_percent=counts,
        detected=len(out),
        rejected_transit_candidates=rejected_by_radius[radius],
        id_order="north to south; not original survey numbering",
        limitations=(
            "dense transfer tracks or nearby lines may merge; confirm"
            " candidate geometry"
        ),
    )
    if not out:
        raise ValueError(
            _t(
                "測線を確定できません。検出半径を調整するか、"
                "測線の両端を指定してください。"
            )
        )
    return out, report


def load_water(path, tz=JST):
    with open(path, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise ValueError(_t("水位CSVにデータ行がありません。"))
    out = []
    for r in rows:
        datum = r.get("datum", "").strip()
        if not datum:
            raise ValueError(
                _t("水位CSVには共通の datum（高さ基準名）が必要です。")
            )
        level = float(r["water_level_m"])
        if not np.isfinite(level):
            raise ValueError(_t("水位は有限の数値にしてください。"))
        if r.get("timestamp", "").strip():
            out.append(
                dict(
                    timestamp=parse_time(r["timestamp"], tz),
                    level=level,
                    datum=datum,
                )
            )
        elif r.get("date", "").strip():
            if r.get("constant_for_survey", "").strip().lower() not in (
                "true",
                "1",
                "yes",
            ):
                raise ValueError(
                    _t(
                        "日代表水位を使う場合は constant_for_survey=true"
                        " を明示してください。"
                    )
                )
            out.append(
                dict(date=r["date"].strip(), level=level, datum=datum)
            )
        else:
            raise ValueError(
                _t("水位CSVには timestamp または date が必要です。")
            )
    seen = {}
    for r in out:
        key = (
            ("time", r["timestamp"])
            if "timestamp" in r
            else ("date", r["date"])
        )
        if key in seen and seen[key] != r:
            raise ValueError(_t("同じ日時に異なる水位・基準があります。"))
        seen[key] = r
    return list(seen.values())


def vertical_values(survey, water, settings):
    a = survey.data
    if survey.quality.get("corrected_input"):
        if survey.quality.get("corrected_bed"):
            return (
                a[:, 5].copy(),
                "bed",
                survey.datum,
                [
                    _t(
                        "測深補正済み河床標高を使用。"
                        "水位・音速補正は再適用しません。"
                        "高さ基準名を確認してください。"
                    )
                ],
            )
        return (
            -a[:, 2].copy(),
            "corrected_relative",
            "",
            [
                _t(
                    "補正済み水深の符号を反転。基準水面からの相対高さ。堆砂比較は不可。"
                )
            ],
        )
    if np.isfinite(a[:, 5]).any():
        return (
            a[:, 5].copy(),
            "bed",
            survey.datum,
            [
                _t(
                    "入力済み河床標高を使用。datum未登録の場合は堆砂比較不可。"
                )
            ],
        )
    depth = a[:, 2].copy()
    depth[(depth < 0) | ~np.isfinite(depth)] = np.nan
    if survey.constant_level_m is not None:
        if not survey.datum:
            raise ValueError(_t("定水位には高さ基準名が必要です。"))
        return (
            survey.constant_level_m - depth,
            "bed",
            survey.datum,
            [_t("測定中の水位を一定と仮定。")],
        )
    daily = [r for r in water if r.get("date") == survey.date]
    if daily:
        if len(daily) != 1:
            raise ValueError(_t("日代表水位が重複しています。"))
        r = daily[0]
        return (
            r["level"] - depth,
            "bed",
            r["datum"],
            [_t("登録された日代表水位を使用。測定中一定の仮定。")],
        )
    timed = [r for r in water if "timestamp" in r]
    if timed and survey.quality["time_usable"]:
        t = a[:, 4]
        finite = t[np.isfinite(t)]
        relevant = [
            r
            for r in timed
            if len(finite)
            and min(finite) - settings.water_max_gap_s * 1000
            <= r["timestamp"]
            <= max(finite) + settings.water_max_gap_s * 1000
        ]
        if relevant:
            datums = {r["datum"] for r in relevant}
            if len(datums) != 1:
                raise ValueError(
                    _t("対象期間の水位に異なる高さ基準が混在しています。")
                )
            relevant = sorted(relevant, key=lambda r: r["timestamp"])
            tt = np.array([r["timestamp"] for r in relevant])
            hh = np.array([r["level"] for r in relevant])
            h = np.full(len(t), np.nan)
            if len(tt) > 1:
                j = np.searchsorted(tt, t, side="right") - 1
                valid = (j >= 0) & (j < len(tt) - 1) & np.isfinite(t)
                k = np.clip(j, 0, len(tt) - 2)
                valid &= (
                    tt[k + 1] - tt[k]
                ) <= settings.water_max_gap_s * 1000
                h[valid] = np.interp(t[valid], tt, hh)
            j = np.clip(np.searchsorted(tt, t), 0, len(tt) - 1)
            eq = np.isclose(t, tt[j], rtol=0, atol=0.001)
            h[eq] = hh[j[eq]]
            return (
                h - depth,
                "bed",
                next(iter(datums)),
                [
                    _t(
                        "水位を時間内挿。未被覆時刻・長い欠測区間は標高欠測。"
                    )
                ],
            )
    warnings = [
        _t(
            "水位未登録：各測定時の水面を0とした相対高さ。堆砂量は計算しません。"
        )
    ]
    if not survey.quality["time_usable"]:
        warnings.append(
            _t(
                "元時刻なし：時刻水位補正は不可。日代表水位は明示指定で使用可能。"
            )
        )
    return -depth, "relative", "", warnings


def cross2(a, b):
    return a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]


def segments_cross(a, b, c, d):
    return (
        cross2(b - a, c - a) * cross2(b - a, d - a) < -1e-12
        and cross2(d - c, a - c) * cross2(d - c, b - c) < -1e-12
    )


def validate_polygon(poly):
    p = np.asarray(poly, float)
    if len(p) < 3 or not np.isfinite(p).all():
        raise ValueError(_t("領域には3点以上が必要です。"))
    if abs(np.sum(cross2(p, np.roll(p, -1, axis=0)))) < 1e-6:
        raise ValueError(_t("領域の面積が0です。"))
    for i in range(len(p)):
        for j in range(i + 1, len(p)):
            if j == i + 1 or (i == 0 and j == len(p) - 1):
                continue
            if segments_cross(
                p[i], p[(i + 1) % len(p)], p[j], p[(j + 1) % len(p)]
            ):
                raise ValueError(_t("領域線が自己交差しています。"))


def in_polygon(points, poly):
    # Repeat the first vertex explicitly, so no user vertex is discarded as
    # CLOSEPOLY.
    return PolygonPath(
        np.vstack([poly, poly[0]]), closed=True
    ).contains_points(points, radius=1e-8)


def inside_region(points, outer, holes):
    ok = np.ones(len(points), bool)
    if outer:
        ok &= in_polygon(points, np.asarray(outer))
    for hole in holes:
        ok &= ~in_polygon(points, np.asarray(hole))
    return ok


def _boundary_cross(a, b, c, d):
    if not segments_cross(a, b, c, d):
        return False
    from .policy import contact_m

    tol = contact_m.get()
    if not tol:
        return True
    # Local EN round trips can place a touching vertex nanometres across
    # a boundary. Use perpendicular distances on both segments in metres.
    u, v = b - a, d - c
    return min(
        abs(cross2(u, c - a)), abs(cross2(u, d - a))
    ) > tol * math.hypot(*u) and min(
        abs(cross2(v, a - c)), abs(cross2(v, b - c))
    ) > tol * math.hypot(*v)


def triangle_in_region(tri, outer, holes):
    checks = np.vstack(
        [tri, (tri + np.roll(tri, -1, axis=0)) / 2, tri.mean(axis=0)]
    )
    if not inside_region(checks, outer, holes).all():
        return False
    for poly in ([outer] if outer else []) + holes:
        p = np.asarray(poly)
        for a, b in zip(tri, np.roll(tri, -1, axis=0)):
            for c, d in zip(p, np.roll(p, -1, axis=0)):
                if _boundary_cross(a, b, c, d):
                    return False
    for hole in holes:
        if in_polygon(np.asarray(hole), tri).any():
            return False
    return True


def segment_in_region(a, b, outer, holes):
    for poly in ([outer] if outer else []) + list(holes or []):
        for c, d in zip(poly, poly[1:] + poly[:1]):
            if _boundary_cross(
                np.asarray(a), np.asarray(b), np.asarray(c), np.asarray(d)
            ):
                return False
    return bool(inside_region(np.array([(a + b) / 2]), outer, holes)[0])


def isolation_flags(xy, threshold):
    "Distinct positions only. No automatic deletion at 0."
    pts, inv = np.unique(xy, axis=0, return_inverse=True)
    if len(pts) < 2:
        return np.full(len(xy), np.nan), np.zeros(len(xy), bool)
    d = cKDTree(pts).query(pts, k=2)[0][:, 1][inv]
    return d, (d > threshold) if threshold > 0 else np.zeros(len(xy), bool)


def local_stats(xs, zs, xy, bin_m, representative="median"):
    "Raw and coordinate-median spreads, without uncertainty intervals."
    bins = np.floor(np.maximum(xs, 0) / bin_m).astype(int)
    out = []
    for bi in np.unique(bins):
        pick = bins == bi
        pts = xy[pick]
        raw = zs[pick]
        uni, inv = np.unique(pts, axis=0, return_inverse=True)
        zv = np.array([np.median(raw[inv == j]) for j in range(len(uni))])
        q10, q25, q50, q75, q90 = np.quantile(
            zv, [0.1, 0.25, 0.5, 0.75, 0.9]
        )
        out.append(
            dict(
                s_m=float(
                    np.median(
                        [
                            np.median(xs[pick][inv == j])
                            for j in range(len(uni))
                        ]
                    )
                ),
                z_m=float(np.mean(zv) if representative == "mean" else q50),
                n_rows=int(pick.sum()),
                n_unique=len(uni),
                q10_m=float(q10),
                q90_m=float(q90),
                q25_m=float(q25),
                q75_m=float(q75),
                iqr_m=float(q75 - q25),
                std_m=float(np.std(zv, ddof=1)) if len(zv) > 1 else None,
                raw_std_m=(
                    float(np.std(raw, ddof=1)) if len(raw) > 1 else None
                ),
                raw_range_m=float(np.ptp(raw)),
            )
        )
    return out


def direct_window(station, offset, length, half, gap):
    """Keep observations bracketing the endpoints."""
    return (
        (np.abs(offset) <= half)
        & (station >= -gap)
        & (station <= length + gap)
    )


def make_profile(
    survey,
    section,
    origin,
    settings,
    water=None,
    outer=None,
    holes=None,
    track_context=None,
    spatial_idw=False,
):
    settings.validate()
    water = water or []
    outer = outer or []
    holes = holes or []
    z, kind, datum, warnings = vertical_values(survey, water, settings)
    valid = coordinate_mask(survey) & np.isfinite(z)
    xy = to_xy(survey.data[valid, :2], origin)
    zz = z[valid]
    rr = survey.rows[valid]
    nearest, isolated = isolation_flags(xy, settings.isolated_threshold_m)
    excluded = rr[isolated].tolist()
    xy, zz, rr = xy[~isolated], zz[~isolated], rr[~isolated]
    if excluded:
        warnings.append(
            _t(
                "孤立点しきい値 {0} m により {1} 行を除外（原本保持）。"
            ).format(
                format(settings.isolated_threshold_m, "g"), len(excluded)
            )
        )
    if not len(xy):
        raise ValueError(
            _t("{0}: 使用できる座標・高さがありません。").format(
                survey.name
            )
        )
    if not survey.quality["time_usable"]:
        warnings.append(
            _t("時刻が使用できないため、空間情報のみで処理しています。")
        )
    u = section.direction
    v = np.array([-u[1], u[0]])
    ss = (xy - section.a) @ u
    off = (xy - section.a) @ v
    meta = {
        "mode": survey.mode,
        "source_sha256": survey.sha256,
        "settings": asdict(settings),
        "stage_missing_rows": int(
            (coordinate_mask(survey) & ~np.isfinite(z)).sum()
        ),
        "isolated_source_rows": excluded,
        "nearest_max_m": (
            float(np.nanmax(nearest))
            if np.isfinite(nearest).any()
            else None
        ),
        "reference_m": survey.quality.get("reference_m"),
    }
    if survey.mode == "line" and not spatial_idw:
        # Observations just outside the cut endpoints may bracket them; no
        # extrapolation.
        use = direct_window(
            ss,
            off,
            section.length,
            settings.band_half_m,
            settings.max_gap_m,
        ) & inside_region(xy, outer, holes)
        if track_context is not None:
            lookup = dict(
                zip(track_context["rows"], track_context["pass_ids"])
            )
            use &= np.isin(rr, track_context["rows"])
            warnings.append(
                _t(
                    "軌跡候補選別：共通測線の帯内に残る実測点のみ。"
                    "座標移動・水深による選別なし。"
                )
            )
            if not track_context["time_verified"]:
                warnings.append(
                    _t(
                        "時刻順を確認できないため、記録順による暫定軌跡候補。堆砂比較不可。"
                    )
                )
        xs = ss[use]
        zs = zz[use]
        rows = rr[use]
        off = off[use]
        bins = np.floor(np.maximum(xs, 0) / settings.bin_m).astype(int)
        knots = []
        values = []
        stats = []
        for bi in np.unique(bins):
            pick = bins == bi
            # Median of per-position medians limits dwell-time overweighting.
            pts = xy[use][pick]
            zbin = zs[pick]
            uni, inv = np.unique(pts, axis=0, return_inverse=True)
            zv = np.array(
                [np.median(zbin[inv == j]) for j in range(len(uni))]
            )
            xval = float(np.median((uni - section.a) @ u))
            zval = float(
                np.mean(zv)
                if settings.representative == "mean"
                else np.median(zv)
            )
            knots.append(xval)
            values.append(zval)
            # Additional spread is computed separately, not used to change
            # the legacy nodes.
        stats = local_stats(
            xs, zs, xy[use], settings.bin_m, settings.representative
        )
        for rec, xval, zval in zip(stats, knots, values):
            rec.update(s_m=xval, z_m=zval)
        if len(xs):
            for endpoint in [float(xs.min()), float(xs.max())]:
                knots.append(endpoint)
                values.append(
                    float(
                        np.median(
                            zs[np.isclose(xs, endpoint, rtol=0, atol=1e-8)]
                        )
                    )
                )
        knot_values = {}
        for xval, zval in zip(knots, values):
            knot_values.setdefault(xval, []).append(zval)
        s = np.array(sorted(knot_values))
        val = np.array([np.median(knot_values[v]) for v in s])
        edge = (
            np.diff(s) <= settings.max_gap_m
            if len(s) > 1
            else np.array([], bool)
        )
        if track_context is not None:
            from .tracks import supported_intervals, interval_mask

            groups = np.array([lookup[r] for r in rows], dtype=str)
            intervals = supported_intervals(xs, groups, settings.max_gap_m)
            edge &= interval_mask(s[:-1], s[1:], intervals)
            # Different passes may sample different physical bed locations.
            # Quantify disagreement,
            # don't delete a depth merely because it differs from the other
            # passes.
            conflicts = []
            for bi in np.unique(bins):
                medians = []
                for g in np.unique(groups[bins == bi]):
                    sel = (bins == bi) & (groups == g)
                    pts, inv = np.unique(
                        xy[use][sel], axis=0, return_inverse=True
                    )
                    if len(pts) < 2:
                        continue
                    zv = zs[sel]
                    medians.append(
                        float(
                            np.median(
                                [
                                    np.median(zv[inv == j])
                                    for j in range(len(pts))
                                ]
                            )
                        )
                    )
                if (
                    len(medians) > 1
                    and np.ptp(medians) > settings.track_height_warning_m
                ):
                    conflicts.append(
                        dict(
                            bin_index=int(bi),
                            difference_m=float(np.ptp(medians)),
                        )
                    )
            # Do not connect through a flagged bin; retain observations and
            # knots for review.
            for c in conflicts:
                lo = c["bin_index"] * settings.bin_m
                hi = lo + settings.bin_m
                edge &= ~((s[:-1] < hi) & (s[1:] > lo))
            if conflicts:
                warnings.append(
                    _t(
                        "複数軌跡候補の代表値差が {0} m 超の区間 {1}"
                        " 件：接続・堆砂比較を保留。"
                    ).format(
                        format(settings.track_height_warning_m, "g"),
                        len(conflicts),
                    )
                )
            meta["track"] = {
                k: v
                for k, v in track_context.items()
                if k not in ("rows", "pass_ids")
            }
            meta["track"]["used_pass_ids"] = sorted(set(groups.tolist()))
            meta["track"]["pass_conflicts"] = conflicts
            block_reasons = []
            if conflicts:
                block_reasons.append(
                    _t("候補間高さ差が暫定しきい値を超えています。")
                )
            if not track_context["time_verified"]:
                block_reasons.append(
                    _t("時刻列による記録順の確認ができません。")
                )
            if not track_context.get("reference_confirmed", True):
                block_reasons.append(_t("固定基準測線が未確認です。"))
            meta["track"]["comparison_blocked"] = bool(block_reasons)
            meta["track"]["comparison_block_reasons"] = block_reasons
            high_iqr = [
                dict(s_m=b["s_m"], iqr_m=b["iqr_m"])
                for b in stats
                if b["n_unique"] >= 2
                and b["iqr_m"] > settings.track_height_warning_m
            ]
            meta["track"]["high_iqr_bins"] = high_iqr
            if high_iqr:
                warnings.append(
                    _t(
                        "実測値のIQRが {0} m 超の区間 {1}"
                        " 件：位置ずれ・勾配・測定誤差の混在に注意。"
                    ).format(
                        format(settings.track_height_warning_m, "g"),
                        len(high_iqr),
                    )
                )
            meta["track"]["single_pass_intervals"] = intervals
        tmp = Profile(
            section, survey.name, survey.date, s, val, edge, kind, datum
        )
        clipped = np.unique(
            np.r_[0.0, s[(s > 0) & (s < section.length)], section.length]
        )
        val = tmp.evaluate(clipped)
        mid = tmp.evaluate((clipped[:-1] + clipped[1:]) / 2)
        edge = (
            np.isfinite(val[:-1]) & np.isfinite(val[1:]) & np.isfinite(mid)
        )
        s = clipped
        if track_context is not None:
            meta["track"]["coverage_m"] = float(np.diff(s)[edge].sum())
            meta["track"]["coverage_fraction"] = (
                meta["track"]["coverage_m"] / section.length
            )
            if meta["track"]["coverage_fraction"] < 0.8:
                warnings.append(
                    _t("基準測線の支持区間が80%未満。欠測は補完しません。")
                )
        meta["bins"] = stats
        meta["used_rows"] = rows.tolist()
        # Signed left of A -> B, using the same rows as cross-distance RMS.
        # Avoid treating floating-point noise on the centreline as a side.
        left = int(np.count_nonzero(off > 1e-6))
        right = int(np.count_nonzero(off < -1e-6))
        meta["offset_summary"] = dict(
            left_count=left,
            right_count=right,
            on_axis_count=len(off) - left - right,
            on_axis_tol_m=1e-6,
            mean_left_m=float(np.mean(off)) if len(off) else None,
            all_one_side=bool(len(off) and max(left, right) == len(off)),
        )
        meta["cross_distance_rms_m"] = (
            float(np.sqrt(np.mean(off**2))) if len(off) else None
        )
        if not np.isfinite(val).any():
            warnings.append(_t("測線の帯内に測点がありません。"))
        else:
            warnings.append(_t("岸端は未確認。観測された範囲のみを表示。"))
        return Profile(
            section,
            survey.name,
            survey.date,
            s,
            val,
            edge,
            kind,
            datum,
            warnings,
            xs,
            zs,
            rows,
            meta,
            left_offset_m=off,
        )
    if survey.mode != "area" and not spatial_idw:
        raise ValueError(_t("mode は line または area です。"))
    if outer:
        validate_polygon(outer)
    for h in holes:
        validate_polygon(h)
    region = inside_region(xy, outer, holes)
    xy = xy[region]
    zz = zz[region]
    rr = rr[region]
    pts, inv = np.unique(xy, axis=0, return_inverse=True)
    if len(pts) < 3:
        raise ValueError(_t("面補間には3点以上の異なる位置が必要です。"))
    vals = np.array([np.median(zz[inv == i]) for i in range(len(pts))])
    try:
        tri = Delaunay(pts)
    except QhullError as e:
        raise ValueError(
            _t(
                "測点がほぼ一直線のため面補間できません。測線モードを使用してください。"
            )
        ) from e
    verts = pts[tri.simplices]
    lengths = np.linalg.norm(verts - np.roll(verts, -1, axis=1), axis=2)
    allowed = lengths.max(axis=1) <= settings.area_max_edge_m
    if outer or holes:
        for i in np.flatnonzero(allowed):
            allowed[i] = triangle_in_region(verts[i], outer, holes)
    if not outer:
        warnings.append(
            _t("河道領域未指定：面補間は暫定。堆砂比較には領域指定が必要。")
        )
    if settings.area_method == "IDW":
        warnings.append(
            _t(
                "IDWはTIN支持域内の距離加重推定。"
                "断面積は出力刻みに依存する近似。"
                "従来QGISの設定と一致する保証はありません。"
            )
        )
    tree = cKDTree(pts)

    def sample(x):
        q = np.array(section.a) + np.asarray(x)[:, None] * u
        j = tri.find_simplex(q)
        k = np.maximum(j, 0)
        out = np.full(len(q), np.nan)
        near = tree.query(q)[0]
        ok = (
            (j >= 0)
            & allowed[k]
            & (near <= settings.area_radius_m)
            & inside_region(q, outer, holes)
        )
        if settings.area_method == "IDW":
            # Restrict to the same supported TIN footprint. No
            # extrapolation. IDW uses
            # unique coordinate medians within the search radius and no
            # across-hole edge.
            for i in np.flatnonzero(ok):
                ds, js = tree.query(
                    q[i],
                    k=min(settings.idw_neighbors, len(pts)),
                    distance_upper_bound=settings.area_radius_m,
                )
                keep = np.isfinite(ds) & (js < len(pts))
                ds = ds[keep]
                js = js[keep]
                if not len(ds):
                    continue
                if ds[0] < 1e-9:
                    out[i] = vals[js[0]]
                    continue
                if outer or holes:
                    keep = np.array(
                        [
                            segment_in_region(q[i], pts[j], outer, holes)
                            for j in js
                        ]
                    )
                    ds = ds[keep]
                    js = js[keep]
                if len(ds) < 3:
                    continue
                w = (ds.min() / ds) ** settings.idw_power
                out[i] = np.dot(w, vals[js]) / w.sum()
            return out
        trans = tri.transform[k[ok]]
        bary = np.einsum(
            "nij,nj->ni", trans[:, :2, :], q[ok] - trans[:, 2, :]
        )
        w = np.c_[bary, 1 - bary.sum(axis=1)]
        out[ok] = np.sum(w * vals[tri.simplices[k[ok]]], axis=1)
        return out

    # Include every intersection with a triangle edge, plus a fixed fine
    # sampling grid.
    a = np.array(section.a)
    d = np.array(section.b) - a
    edgepts = verts.reshape(-1, 2)
    edgeends = np.roll(verts, -1, axis=1).reshape(-1, 2)
    e = edgeends - edgepts
    den = cross2(np.broadcast_to(d, e.shape), e)
    nz = abs(den) > 1e-12
    t = np.full(len(e), np.nan)
    w = np.full(len(e), np.nan)
    t[nz] = cross2(edgepts[nz] - a, e[nz]) / den[nz]
    w[nz] = (
        cross2(edgepts[nz] - a, np.broadcast_to(d, (nz.sum(), 2))) / den[nz]
    )
    cuts = t[(t > 0) & (t < 1) & (w >= 0) & (w <= 1)] * section.length
    n = int(np.ceil(section.length / settings.output_step_m))
    if n > 200000:
        raise ValueError(_t("出力点が多すぎます。"))
    s = np.unique(
        np.round(
            np.r_[
                np.arange(n) * settings.output_step_m, cuts, section.length
            ],
            10,
        )
    )
    val = sample(s)
    middle = sample((s[:-1] + s[1:]) / 2)
    edge = (
        np.isfinite(val[:-1]) & np.isfinite(val[1:]) & np.isfinite(middle)
    )
    nearline = (
        (abs((xy - section.a) @ v) <= settings.band_half_m)
        & (((xy - section.a) @ u) >= 0)
        & (((xy - section.a) @ u) <= section.length)
    )
    meta["bins"] = local_stats(
        (xy[nearline] - section.a) @ u,
        zz[nearline],
        xy[nearline],
        settings.bin_m,
    )
    meta.update(
        used_rows=rr.tolist(),
        triangles=len(allowed),
        accepted_triangles=int(allowed.sum()),
        outer_defined=bool(outer),
        interpolation=(
            "IDW on supported TIN footprint, sampled approximation"
            if settings.area_method == "IDW"
            else "piecewise linear TIN, distance/edge/region constraints"
        ),
    )
    return Profile(
        section,
        survey.name,
        survey.date,
        s,
        val,
        edge,
        kind,
        datum,
        warnings,
        (xy[nearline] - section.a) @ u,
        zz[nearline],
        rr[nearline],
        meta,
    )


def connected_runs(p):
    runs = []
    start = None
    for i in range(len(p.s)):
        if not np.isfinite(p.z[i]):
            if start is not None:
                runs.append(np.arange(start, i))
                start = None
            continue
        if start is None:
            start = i
        if i == len(p.s) - 1 or not p.valid_edges[i]:
            runs.append(np.arange(start, i + 1))
            start = None
    return runs


def simplify_profile(p, bends):
    runs = connected_runs(p)
    if bends < 0:
        return [np.c_[p.s[r], p.z[r]] for r in runs], dict(
            requested_bends=bends,
            actual_bends=sum(max(0, len(r) - 2) for r in runs),
            max_vertical_error_m=0.0,
        )
    selected = [set([int(r[0]), int(r[-1])]) for r in runs]
    budget = min(bends, sum(max(0, len(r) - 2) for r in runs))
    for _ in range(budget):
        best = None
        for ri, chosen in enumerate(selected):
            ordered = sorted(chosen)
            for a, b in zip(ordered[:-1], ordered[1:]):
                if b - a <= 1:
                    continue
                ids = np.arange(a + 1, b)
                pred = np.interp(p.s[ids], p.s[[a, b]], p.z[[a, b]])
                errors = abs(p.z[ids] - pred)
                j = int(np.argmax(errors))
                candidate = (
                    float(errors[j]),
                    -ri,
                    -int(ids[j]),
                    ri,
                    int(ids[j]),
                )
                if best is None or candidate > best:
                    best = candidate
        if best is None:
            break
        selected[best[3]].add(best[4])
    output = []
    err = 0.0
    for r, chosen in zip(runs, selected):
        ix = sorted(chosen)
        output.append(np.c_[p.s[ix], p.z[ix]])
        if len(ix) > 1:
            err = max(
                err,
                float(
                    np.max(
                        abs(p.z[r] - np.interp(p.s[r], p.s[ix], p.z[ix]))
                    )
                ),
            )
    return output, dict(
        requested_bends=bends,
        actual_bends=sum(max(0, len(v) - 2) for v in output),
        max_vertical_error_m=err,
        gap_segments=len(output),
        calculation_source="unsimplified profile",
    )


def positive_negative_integral(x, d, valid):
    dep = ero = 0.0
    for a, b, da, db, ok in zip(x[:-1], x[1:], d[:-1], d[1:], valid):
        if not ok:
            continue
        width = b - a
        if da >= 0 and db >= 0:
            dep += (da + db) * width / 2
        elif da <= 0 and db <= 0:
            ero -= (da + db) * width / 2
        else:
            frac = abs(da) / (abs(da) + abs(db))
            if da > 0:
                dep += da * width * frac / 2
                ero += -db * width * (1 - frac) / 2
            else:
                ero += -da * width * frac / 2
                dep += db * width * (1 - frac) / 2
    return dep, ero


def sediment_change(old, new):
    base = dict(
        section_id=old.section.id,
        before=old.survey_name,
        after=new.survey_name,
        reference_length_m=old.section.length,
    )
    if (
        old.section.id != new.section.id
        or not np.allclose(old.section.a, new.section.a)
        or not np.allclose(old.section.b, new.section.b)
    ):
        return {
            **base,
            "status": "blocked",
            "reason": _t("共通の基準測線ではありません。"),
        }
    if any(
        p.metadata.get("track", {}).get("comparison_blocked")
        for p in (old, new)
    ):
        return {
            **base,
            "status": "blocked",
            "reason": (
                _t("軌跡診断により比較を保留：")
                + " / ".join(
                    sorted(
                        {
                            r
                            for p in (old, new)
                            for r in p.metadata.get("track", {}).get(
                                "comparison_block_reasons", []
                            )
                        }
                    )
                )
            ),
        }
    if old.kind != "bed" or new.kind != "bed":
        return {
            **base,
            "status": "blocked",
            "reason": _t("水位未登録のため堆砂量を計算できません。"),
        }
    if not old.datum or old.datum != new.datum:
        return {
            **base,
            "status": "blocked",
            "reason": _t("高さ基準名が未登録または不一致です。"),
        }
    accepted = old.metadata.get("support_region_id") and old.metadata.get(
        "support_region_id"
    ) == new.metadata.get("support_region_id")
    if not accepted and any(
        p.metadata.get("mode") == "area"
        and not p.metadata.get("outer_defined")
        for p in (old, new)
    ):
        return {
            **base,
            "status": "blocked",
            "reason": _t("面補間の河道領域を指定してください。"),
        }
    x = np.unique(np.r_[0, old.s, new.s, old.section.length])
    x = x[(x >= 0) & (x <= old.section.length)]
    a = old.evaluate(x)
    b = new.evaluate(x)
    d = b - a
    mid = (x[:-1] + x[1:]) / 2
    valid = (
        np.isfinite(d[:-1])
        & np.isfinite(d[1:])
        & np.isfinite(old.evaluate(mid))
        & np.isfinite(new.evaluate(mid))
    )
    covered = float(np.diff(x)[valid].sum())
    if covered <= 0:
        return {
            **base,
            "status": "blocked",
            "reason": _t("比較可能な共通区間がありません。"),
        }
    dep, ero = positive_negative_integral(x, d, valid)
    return {
        **base,
        "status": "computed",
        "datum": old.datum,
        "deposition_area_m2": dep,
        "erosion_area_m2": ero,
        "net_area_m2": dep - ero,
        "covered_length_m": covered,
        "coverage_fraction": covered / old.section.length,
        "mean_change_m": (dep - ero) / covered,
        "uncertainty": "unvalidated; cm resolution is not cm accuracy",
        "s_m": x.tolist(),
        "delta_z_m": d.tolist(),
        "valid_intervals": valid.tolist(),
    }


def volume_between_sections(changes, sections):
    results = []
    if any(s.river_station_m is None for s in sections):
        return [
            dict(
                status="blocked",
                reason=_t(
                    "体積には各断面の河道沿い距離（river_station_m）が必要です。"
                ),
            )
        ]
    ordered = sorted(sections, key=lambda s: s.river_station_m)
    for a, b in zip(ordered[:-1], ordered[1:]):
        ca = changes.get(a.id, {})
        cb = changes.get(b.id, {})
        base = dict(
            from_section=a.id,
            to_section=b.id,
            length_m=b.river_station_m - a.river_station_m,
        )
        if base["length_m"] <= 0:
            results.append(
                {
                    **base,
                    "status": "blocked",
                    "reason": _t("河道沿い距離が重複しています。"),
                }
            )
            continue
        if any(
            c.get("status") != "computed"
            or c.get("coverage_fraction", 0) < 0.999999
            for c in (ca, cb)
        ):
            results.append(
                {
                    **base,
                    "status": "blocked",
                    "reason": _t(
                        "両端断面の指定全区間に共通データが必要です。欠測部分は外挿しません。"
                    ),
                }
            )
            continue
        if ca["datum"] != cb["datum"]:
            results.append(
                {
                    **base,
                    "status": "blocked",
                    "reason": _t("断面間で高さ基準が異なります。"),
                }
            )
            continue
        result = {
            **base,
            "status": "estimated",
            "method": "average end area",
            "scope": (
                "between specified sections and their specified endpoints"
                " only; not necessarily full river width"
            ),
        }
        for key in ("deposition", "erosion", "net"):
            result[key + "_volume_m3"] = (
                (ca[key + "_area_m2"] + cb[key + "_area_m2"])
                * base["length_m"]
                / 2
            )
        results.append(result)
    return results


def compare_manual(p, records):
    rows = [
        r
        for r in records
        if r["section_id"] == p.section.id and r["date"] == p.date
    ]
    if not rows:
        return dict(
            status="pending",
            reason=_t("同日・同測線の手測り断面が未登録です。"),
        )
    if (
        p.kind != "bed"
        or not p.datum
        or any(r["datum"] != p.datum for r in rows)
    ):
        return dict(
            status="blocked",
            reason=_t("水位補正または高さ基準の一致が必要です。"),
        )
    x = np.array([r["s_m"] for r in rows])
    ref = np.array([r["bed_elevation_m"] for r in rows])
    pred = p.evaluate(x)
    ok = np.isfinite(pred)
    d = pred[ok] - ref[ok]
    if not len(d):
        return dict(
            status="blocked",
            reason=_t("手測り点に対応する有効区間がありません。"),
        )
    return dict(
        status="computed",
        n=int(ok.sum()),
        bias_m=float(d.mean()),
        mae_m=float(abs(d).mean()),
        rmse_m=float(np.sqrt(np.mean(d * d))),
        outside_support=int((~ok).sum()),
    )
