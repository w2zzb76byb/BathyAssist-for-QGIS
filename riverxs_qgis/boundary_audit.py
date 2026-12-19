"""Quantify finite cell footprints in local EN metres. Never modify the grid.

A polygon intersection here measures the parts of square cells that already
contributed. It supplies no height for any unsampled location.
"""

from .i18n import tr as _t
import csv
import math
import numpy as np
from osgeo import ogr

RULE = "cell_center_full_area"
FILENAME = "boundary_cells.csv"
CONTACT_M = 5e-9


def saved_policy(meta):
    # Missing fields in the v0.6 schema mean legacy centre-based accounting.
    edge = meta.get("edge_policy", "as_drawn")
    contact = meta.get("boundary_contact_m", 0.0)
    report = meta.get("boundary_audit", {})
    if (
        edge not in ("ccw", "as_drawn")
        or contact != (CONTACT_M if edge == "ccw" else 0.0)
        or report.get("rule", RULE) != RULE
        or report.get("edge_policy", edge) != edge
        or report.get("boundary_contact_m", contact) != contact
    ):
        raise ValueError(
            _t("保存面の境界方式が未対応、または記録と不一致です。")
        )
    return edge


def oriented(rings, normalize):
    (
        "Return rings copied in local EN. Preserve first point and all "
        "coordinates."
    )
    out = []
    directions = []
    for ring in rings:
        if not ring:
            out.append([])
            directions.append(None)
            continue
        # Translate before computing signed double area for small distant
        # polygons.
        xy = np.asarray(ring, dtype=float)
        x, y = (xy - xy[0]).T
        clockwise = np.dot(x, np.roll(y, -1)) < np.dot(y, np.roll(x, -1))
        directions.append("cw" if clockwise else "ccw")
        out.append(
            [ring[0], *ring[:0:-1]]
            if normalize and clockwise
            else list(ring)
        )
    return out, directions


def _polygon(ring):
    line = ogr.Geometry(ogr.wkbLinearRing)
    for x, y in ring:
        line.AddPoint_2D(float(x), float(y))
    line.CloseRings()
    poly = ogr.Geometry(ogr.wkbPolygon)
    poly.AddGeometry(line)
    if not poly.IsValid():
        raise ValueError(
            _t(
                "境界診断に使用できない形状です。外周と除外ポリゴンを確認してください。"
            )
        )
    return poly


def _overlap(polygon, box):
    if polygon is None:
        return 0.0
    part = polygon.Intersection(box)
    if part is None:
        raise ValueError(
            _t(
                "境界の交差計算に失敗しました。外周・除外域を確認してください。"
            )
        )
    if part.IsEmpty() or part.GetDimension() < 2:
        return 0.0
    return part.GetArea()


def _near_edges(q, shape, h, rings, cancel):
    # Edge samples at most one grid step apart in each direction. Even when
    # a sample falls on a vertex, its 3 x 3 neighbourhood covers every cut.
    ny, nx = shape
    first = q[0] - h / 2
    edges = np.zeros(shape, bool)
    for ring in rings:
        scaled = (np.asarray(ring) - first) / h
        for a, b in zip(scaled, np.roll(scaled, -1, axis=0)):
            if cancel():
                raise ValueError(_t("中断"))
            # Clip long exclusion edges before sampling (holes without outer).
            lo, hi = 0.0, 1.0
            for u, v, limit in zip(a, b, (nx, ny)):
                if u == v:
                    if u < -1 or u > limit + 1:
                        hi = -1.0
                        break
                else:
                    start, stop = sorted(
                        ((-1 - u) / (v - u), (limit + 1 - u) / (v - u))
                    )
                    lo, hi = max(lo, start), min(hi, stop)
            if hi < lo:
                continue
            count = max(1, math.ceil(np.max(np.abs(b - a)) * (hi - lo)))
            ts = np.linspace(lo, hi, count + 1)
            x, y = np.floor(a[:, None] + (b - a)[:, None] * ts).astype(int)
            edges[np.clip(y, 0, ny - 1), np.clip(x, 0, nx - 1)] = True
    from scipy.ndimage import binary_dilation

    return binary_dilation(edges, structure=np.ones((3, 3), bool)).ravel()


def inspect(folder, meta, q, z, cancel):
    outer, holes = meta["outer"], meta["holes"]
    h = meta["settings"]["h"]
    eps = meta["settings"]["epsilon"]
    cell = h * h
    double = len(z) == 2
    if double:
        delta = z[1] - z[0]
        selected = np.isfinite(delta)
    else:
        selected = np.isfinite(z[0])
    n = int(selected.sum())
    report = dict(
        rule=RULE,
        frame="local_EN_m",
        full_cell_m2=cell,
        edge_policy=meta.get("edge_policy", "as_drawn"),
        boundary_contact_m=meta.get("boundary_contact_m", 0.0),
        support="common" if double else "single",
        counted_cells=n,
        counted_m2=n * cell,
        threshold_m=eps if double else None,
        extent=(
            "outer"
            if outer
            else "exclusions_only" if holes else "automatic"
        ),
    )
    if not (outer or holes):
        return report
    perimeter = _polygon(outer) if outer else None
    excluded = None
    for ring in holes:
        poly = _polygon(ring)
        if perimeter is not None and not perimeter.Contains(poly):
            raise ValueError(_t("除外域が外周に収まりません。"))
        excluded = poly if excluded is None else excluded.Union(poly)
        if excluded is None:
            raise ValueError(_t("除外域の結合に失敗しました。"))
    target = (
        perimeter.GetArea() - (excluded.GetArea() if excluded else 0.0)
        if outer
        else None
    )
    near = _near_edges(
        q,
        tuple(meta["shape"]),
        h,
        ([outer] if outer else []) + holes,
        cancel,
    )
    r = h / 2
    tol = max(1e-12 * cell, h * 1e-11)
    out = hole = dep = ero = 0.0
    crossing = 0
    with (folder / FILENAME).open(
        "w", encoding="utf-8-sig", newline=""
    ) as stream:
        writer = csv.writer(stream)
        writer.writerow([
            "id",
            "east_m",
            "north_m",
            "outside_outer_m2",
            "within_exclusions_m2",
            "inside_m2",
            "delta_m",
            "outside_net_m3",
        ])
        for k, i in enumerate(np.flatnonzero(near & selected)):
            if k % 256 == 0 and cancel():
                raise ValueError(_t("中断"))
            x, y = q[i]
            box = _polygon([
                (x - r, y - r),
                (x + r, y - r),
                (x + r, y + r),
                (x - r, y + r),
            ])
            beyond = (
                max(0.0, cell - _overlap(perimeter, box)) if outer else 0.0
            )
            cut = _overlap(excluded, box)
            if beyond + cut <= tol:
                continue
            if not math.isfinite(beyond + cut) or beyond + cut > cell + tol:
                raise ValueError(_t("境界診断の面積が不整合です。"))
            over = min(cell, beyond + cut)
            contribution = 0.0
            if double and abs(delta[i]) > eps:
                contribution = float(delta[i]) * over
                dep += max(contribution, 0.0)
                ero += max(-contribution, 0.0)
            out += beyond
            hole += cut
            crossing += 1
            writer.writerow([
                i,
                x,
                y,
                beyond,
                cut,
                cell - over,
                delta[i] if double else "",
                contribution if double else "",
            ])
    within = n * cell - out - hole
    missing = None if target is None else target - within
    if missing is not None and missing < -max(
        1e-8, (crossing + int(near.sum())) * tol
    ):
        raise ValueError(
            _t("境界診断と支持面積が不整合です。外周を確認してください。")
        )
    report.update(
        crossing_cells=crossing,
        outside_outer_m2=out,
        within_exclusions_m2=hole,
        counted_outside_m2=out + hole,
        counted_inside_m2=within,
        polygon_net_m2=target,
        uncovered_inside_m2=None if missing is None else max(0.0, missing),
    )
    if double and n:
        report.update(
            outside_deposit_m3=dep,
            outside_erosion_m3=ero,
            outside_net_m3=dep - ero,
        )
    return report


def _shown(value):
    # Suppress roundoff far below the reporting precision, never change the
    # audit.
    return 0.0 if abs(value) < 1e-9 else value


def describe(a):
    rows = [
        _t("境界方式｜局所EN・中心で採否、1セル全体を集計（面積按分なし）")
    ]
    if "crossing_cells" in a:
        rows.append(
            _t("境界線上｜")
            + (
                _t("方向を統一（外周線を含め、除外線は除く）")
                if a.get("edge_policy") == "ccw"
                else _t(
                    "従来判定。線上の測点やセル中心は描いた向きで採否が変わる場合があります。"
                )
            )
        )
        rows.append(
            _t(
                "集計範囲のはみ出し｜{0} セル\u3000外周外 {1}"
                " m²\u3000除外域内 {2} m²"
            ).format(
                a["crossing_cells"],
                format(_shown(a["outside_outer_m2"]), ".6g"),
                format(_shown(a["within_exclusions_m2"]), ".6g"),
            )
        )
        if a["polygon_net_m2"] is not None:
            rows.append(
                _t(
                    "外周内（除外域を除く）｜面積 {0} m²\u3000集計外 {1}"
                    " m²（未支持を含む）"
                ).format(
                    format(a["polygon_net_m2"], ".6g"),
                    format(_shown(a["uncovered_inside_m2"]), ".6g"),
                )
            )
        if "outside_net_m3" in a:
            rows.append(
                _t(
                    "はみ出し分の内訳｜堆積 {0}\u3000侵食 {1}"
                    " m³（集計に含む・中心値で推定）"
                ).format(
                    format(_shown(a["outside_deposit_m3"]), ".6g"),
                    format(_shown(a["outside_erosion_m3"]), ".6g"),
                )
            )
    return rows
