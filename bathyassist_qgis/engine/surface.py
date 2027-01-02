"""Common-grid bathymetric difference. Local EN cell centres, full
cell area."""

from ..i18n import tr as _t
from collections import Counter, defaultdict
from dataclasses import dataclass, asdict, replace
from pathlib import Path
import csv
import json
import tempfile
import numpy as np
from scipy.spatial import cKDTree, Delaunay, QhullError
from ..i18n import bi

from . import policy
from .core import (
    to_xy,
    inside_region,
    cross2,
    _boundary_cross,
    in_polygon,
    isolation_flags,
    validate_polygon,
    sha_file,
)
from . import __version__


class GridLimit(ValueError):
    pass


@dataclass(frozen=True)
class Options:
    method: str = "TIN"
    h: float = 0.25
    edge: float = 10
    radius: float = 5
    power: float = 2
    k: int = 8
    isolate: float = 5
    epsilon: float = 0
    shift: float = 0

    def validate(self):
        if (
            self.method not in ("TIN", "IDW")
            or not all(
                np.isfinite(x) and x > 0
                for x in (self.h, self.edge, self.radius, self.power)
            )
            or not 3 <= self.k <= 64
            or int(self.k) != self.k
            or not all(
                np.isfinite(x) and x >= 0
                for x in (self.isolate, self.epsilon, self.shift)
            )
        ):
            raise ValueError(_t("格子・補間条件が不正です。"))


def read_area(s, origin):
    if s.mode != "area" or sha_file(Path(s.path)) != s.sha256:
        raise ValueError(_t("面測量の入力と登録ハッシュを確認してください。"))
    groups = defaultdict(list)
    refs = set()
    xyz = False
    counts = Counter()
    with open(s.path, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        needed = (
            "latitude longitude gps_valid depth_valid water_coverage"
            " review_depth_flag reference_el_m bed_el_m_provisional"
            " source_row".split()
        )
        if not set(needed) <= set(reader.fieldnames or []):
            raise ValueError(
                _t("補正済み河床標高・品質フラグ付きのCSVが必要です。")
            )
        xyz = "xyz_datum" in reader.fieldnames
        if xyz:
            from ..xyz_import import MARK

        for r in reader:
            if xyz and (not s.datum or r["xyz_datum"] != s.datum
                        or r["water_coverage"] != MARK):
                raise ValueError(_t("高さ基準名が一致しません。"))
            counts["total"] += 1
            if r["gps_valid"] != "1":
                counts["gps_invalid"] += 1
                continue
            if (r["depth_valid"] != "1"
                    or not xyz and r["water_coverage"] != "in_range"):
                counts["depth_or_time_invalid"] += 1
                continue
            if r["review_depth_flag"] != "0":
                counts["review_or_missing"] += 1
                continue
            try:
                lat, lon, z = map(
                    float,
                    [
                        r["latitude"],
                        r["longitude"],
                        r["bed_el_m_provisional"],
                    ],
                )
                value = r["reference_el_m"]
                ref = None if xyz and value == "" else float(value)
            except (ValueError, TypeError):
                counts["invalid_number"] += 1
                continue
            if (
                not np.isfinite([lat, lon, z]).all()
                or (ref is not None and not np.isfinite(ref))
                or abs(lat) > 90
                or abs(lon) > 180
                or ((lat, lon) == (0, 0) and not policy.zero.get())
            ):
                counts["invalid_number"] += 1
                continue
            groups[lat, lon].append(z)
            refs.add(ref)
            counts["valid"] += 1
    if len(refs) != 1 or len(groups) < 3:
        raise ValueError(_t("単一の有限な参照水面と3座標以上が必要です。"))
    xy = to_xy(list(groups), origin)
    stats = np.array(
        [
            [len(v), min(v), *np.quantile(v, [0.25, 0.50, 0.75]), max(v)]
            for v in groups.values()
        ]
    )
    if xyz:
        counts["xyz_bed"] = counts["valid"]
    return xy, stats, refs.pop(), dict(counts)


def shared_reference(data):
    """Preserve sonar reference checks when comparing two bed grids."""
    ref = data[0][2]
    if ref != data[1][2]:
        if not any(row[3].get("xyz_bed") for row in data):
            raise ValueError(_t("参照水面が一致しないため比較保留です。"))
        # XYZ is already in bed elevations in the checked common datum.
        # Do not expose a shared depth surface when levels differ.
        ref = None
    return ref


def point_masks(xy, opt, outer, holes):
    inside = inside_region(xy, outer, holes)
    population = inside if policy.local.get() else np.ones(len(xy), bool)
    dist = np.full(len(xy), np.nan)
    isolated = np.zeros(len(xy), bool)
    dist[population], isolated[population] = isolation_flags(
        xy[population], opt.isolate
    )
    return inside & ~isolated, inside, isolated, dist


class Step(str):
    """Keep the original text callback and expose weighted completion."""

    def __new__(cls, text, percent):
        message = super().__new__(cls, text)
        message.percent = percent
        return message


def _segments(a, b, outer, holes, cancel=lambda: False):
    """Same midpoint and proper-crossing rules as core.segment_in_region."""
    ok = inside_region((a + b) / 2, outer, holes)
    u = b - a
    for ring in ([outer] if outer else []) + list(holes):
        vertices = np.asarray(ring)
        edges = zip(vertices, np.roll(vertices, -1, axis=0))
        for index, (c, d) in enumerate(edges):
            if index % 64 == 0 and cancel():
                raise ValueError(_t("中断しました。"))
            v = d - c
            crosses = (
                (cross2(u, c - a) * cross2(u, d - a) < -1e-12)
                & (cross2(v, a - c) * cross2(v, b - c) < -1e-12)
                & ok
            )
            if policy.contact_m.get():
                # Preserve the scalar hypot and both distance tolerances.
                for i in np.flatnonzero(crosses):
                    if _boundary_cross(a[i], b[i], c, d):
                        ok[i] = False
            else:
                ok[crosses] = False
    return ok


def _triangles(tri, outer, holes, cancel=lambda: False):
    starts = tri.reshape(-1, 2)
    ends = np.roll(tri, -1, axis=1).reshape(-1, 2)
    keep = (
        inside_region(starts, outer, holes).reshape(-1, 3).all(axis=1)
        & inside_region(tri.mean(axis=1), outer, holes)
        & _segments(starts, ends, outer, holes, cancel).reshape(-1, 3).all(1)
    )
    for hole in holes:
        pts = np.asarray(hole)
        for pos, i in enumerate(np.flatnonzero(keep)):
            if pos % 128 == 0 and cancel():
                raise ValueError(_t("中断しました。"))
            if in_polygon(pts, tri[i]).any():
                keep[i] = False
    return keep


class Surface:
    def __init__(self, data, opt, outer, holes, cancel=lambda: False):
        xy, stats, *_ = data
        keep = point_masks(xy, opt, outer, holes)[0]
        self.xy = xy[keep]
        self.z = stats[keep, 3]
        self.cfg = opt
        self.region = outer, holes
        if len(self.xy) < 3:
            raise ValueError(_t("領域内の有効座標が3点未満です。"))
        try:
            self.tri = Delaunay(self.xy)
        except QhullError:
            raise ValueError(
                bi(
                    "有効点がほぼ一直線です。面状に分布した点が必要です。",
                    "Cannot triangulate. "
                    "Check collinear or degenerate points.",
                )
            ) from None
        self.tree = cKDTree(self.xy)
        verts = self.xy[self.tri.simplices]
        self.good = (
            np.linalg.norm(verts - np.roll(verts, 1, axis=1), axis=2).max(
                axis=1
            )
            <= opt.edge
        )
        if outer or holes:
            good = np.flatnonzero(self.good)
            for offset in range(0, len(good), 2048):
                if cancel():
                    raise ValueError(_t("中断しました。"))
                ids = good[offset: offset + 2048]
                self.good[ids] = _triangles(verts[ids], outer, holes, cancel)

    def sample(self, q, cancel=lambda: False):
        opt = self.cfg
        tri = self.tri
        j = tri.find_simplex(q)
        out = np.full(len(q), np.nan)
        ok = np.flatnonzero(
            (j >= 0)
            & self.good[np.maximum(j, 0)]
            & (self.tree.query(q)[0] <= opt.radius)
            & inside_region(q, *self.region)
        )
        if not len(ok):
            return out, j
        if opt.method == "TIN":
            t = tri.transform[j[ok]]
            b = np.einsum("nij,nj->ni", t[:, :2], q[ok] - t[:, 2])
            out[ok] = (
                np.c_[b, 1 - b.sum(axis=1)] * self.z[tri.simplices[j[ok]]]
            ).sum(axis=1)
        else:
            d, n = self.tree.query(
                q[ok], k=opt.k, distance_upper_bound=opt.radius
            )
            valid = np.isfinite(d)
            if any(self.region):
                rows, cols = np.where(valid)
                for offset in range(0, len(rows), 16384):
                    if cancel():
                        raise ValueError(_t("中断しました。"))
                    block = slice(offset, offset + 16384)
                    r, k = rows[block], cols[block]
                    valid[r, k] = _segments(
                        q[ok[r]], self.xy[n[r, k]], *self.region, cancel
                    )
            exact = (d[:, 0] < 1e-9) & valid[:, 0]
            out[ok[exact]] = self.z[n[exact, 0]]
            enough = (valid.sum(axis=1) >= 3) & ~exact
            ds = np.where(valid[enough], d[enough], np.inf)
            w = (ds.min(axis=1)[:, None] / ds) ** opt.power
            out[ok[enough]] = (
                w * self.z[np.minimum(n[enough], len(self.z) - 1)]
            ).sum(axis=1) / w.sum(axis=1)
        return out, j


def integrate(d, h, e):
    valid = np.isfinite(d)
    v = d.ravel() if valid.all() else d[valid]
    del valid
    a = h * h
    pos = v[v > e]
    neg = v[v < -e]
    dep = float(pos.sum() * a)
    ero = float(-neg.sum() * a)
    return dict(
        common_m2=len(v) * a,
        deposit_m2=len(pos) * a,
        erosion_m2=len(neg) * a,
        within_m2=(len(v) - len(pos) - len(neg)) * a,
        deposit_m3=dep if len(v) else None,
        erosion_m3=ero if len(v) else None,
        net_m3=dep - ero if len(v) else None,
        mean_m=(dep - ero) / (len(v) * a) if len(v) else None,
    )


def grid(data, opt, outer, holes, cancel=lambda: False, tick=None):
    opt.validate()
    surfaces = [Surface(v, opt, outer, holes, cancel) for v in data]
    pts = np.asarray(outer) if outer else np.vstack([s.xy for s in surfaces])
    lo = np.floor((pts.min(axis=0) - opt.shift) / opt.h)
    hi = np.ceil((pts.max(axis=0) - opt.shift) / opt.h)
    if not np.isfinite(hi - lo).all() or (hi - lo > 1000000).any():
        raise GridLimit(_t("格子数が範囲外です（上限100万）。"))
    nx, ny = map(int, hi - lo)
    if nx * ny > 1000000 or min(nx, ny) < 1:
        raise GridLimit(_t("格子数が範囲外です（上限100万）。"))
    y, x = np.indices((ny, nx))
    q = (np.c_[x.ravel(), y.ravel()] + lo + 0.5) * opt.h + opt.shift
    z = []
    for surface in surfaces:
        values = np.empty(len(q))
        for i in range(0, len(q), 8192):
            if cancel():
                raise ValueError(_t("中断しました。"))
            values[i: i + 8192] = surface.sample(q[i: i + 8192], cancel)[0]
            if tick:
                tick(
                    len(z) * len(q) + min(i + 8192, len(q)),
                    len(surfaces) * len(q),
                )
        z.append(values)
    mask = inside_region(q, outer, holes)
    return q, (ny, nx), z, mask, surfaces


def geographic(q, origin):
    # Invert horizontal orthographic EN exactly by intersecting local-up
    # rays with WGS84.
    lat, lon = np.radians(origin)
    a = 6378137.0
    b = a * np.sqrt(1 - 6.6943799901413165e-3)
    up = np.array(
        [np.cos(lat) * np.cos(lon), np.cos(lat) * np.sin(lon), np.sin(lat)]
    )
    east = np.array([-np.sin(lon), np.cos(lon), 0])
    north = np.cross(up, east)
    axes = np.array([a, a, b])
    base = axes**2 * up / np.linalg.norm(axes * up)
    p = base + q[:, 0, None] * east + q[:, 1, None] * north
    u = up / axes
    t = p / axes
    B = t @ u
    C = (t * t).sum(axis=1) - 1
    offset = -C / (B + np.sqrt(B**2 - (u @ u) * C))
    normal = (p + offset[:, None] * up) / axes**2
    return np.degrees(
        np.c_[
            np.arctan2(normal[:, 2], np.hypot(normal[:, 0], normal[:, 1])),
            np.arctan2(normal[:, 1], normal[:, 0]),
        ]
    )


def table(path, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def run(
    project,
    indices,
    destination,
    opt=Options(),
    evidence="",
    relative=True,
    sensitivity=True,
    cancel=lambda: False,
    depth_display=False,
    bed_range=None,
    delta_limit=None,
    cache=None,
    progress=lambda step: None,
):
    progress(Step(_t("入力検証"), 12))
    opt.validate()
    if bed_range is not None and (
        len(bed_range) != 2
        or not all(np.isfinite(bed_range))
        or bed_range[0] >= bed_range[1]
    ):
        raise ValueError(_t("河床色範囲の上下限を確認してください。"))
    if delta_limit is not None and (
        not np.isfinite(delta_limit) or delta_limit <= 0
    ):
        raise ValueError(_t("差分色範囲は正の有限値です。"))
    if depth_display:
        relative = True
    if len(indices) != 2 or any(
        not isinstance(i, (int, np.integer))
        or isinstance(i, bool)
        or i < 0
        or i >= len(project.surveys)
        for i in indices
    ):
        raise ValueError(_t("有効な入力番号を2件指定してください。"))
    surveys = [project.surveys[i] for i in indices]
    if surveys[0].sha256 == surveys[1].sha256:
        raise ValueError(_t("同じ入力を二重に指定しています。"))
    if surveys[0].datum != surveys[1].datum:
        raise ValueError(_t("高さ基準名が一致しません。"))
    outer, holes = project.outer, project.holes
    for poly in ([outer] if outer else []) + holes:
        validate_polygon(poly)
    data = [read_area(s, project.origin) for s in surveys]
    ref = shared_reference(data)
    state = (
        _t("確認根拠あり")
        if outer and surveys[0].datum and evidence.strip()
        else _t("暫定プレビュー（領域または高さ基準未確認）")
    )
    destination = Path(destination)
    if destination.exists():
        raise ValueError(_t("新規出力フォルダを指定してください。"))
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        path = Path(tmp) / "result"
        path.mkdir()
        key = (
            __version__,
            policy.zero.get(),
            policy.local.get(),
            policy.contact_m.get(),
            tuple((s.sha256, s.datum, s.mode) for s in surveys),
            ref,
            json.dumps([project.origin, outer, holes]),
            replace(opt, epsilon=0),
        )
        hit = cache is not None and cache.get("key") == key
        progress(Step(_t("格子再利用") if hit else _t("面補間"), 16))
        end = 28 if sensitivity else 44

        def interpolation(start, stop, name):
            def tick(done, total):
                progress(
                    Step(
                        f"{name}  {done:,}/{total:,}",
                        start + (stop - start) * done / total,
                    )
                )

            return tick

        if hit:
            product, d = cache["product"], cache["delta"]
        else:
            product = grid(
                data,
                opt,
                outer,
                holes,
                cancel,
                interpolation(16, end, _t("面補間")),
            )
            d = product[2][1] - product[2][0]
        q, shape, z, mask, surfaces = product
        rows = []
        from copy import deepcopy

        differences = dict(cache["differences"]) if hit else {}
        table_key = (
            sensitivity,
            opt.epsilon,
            state,
            tuple(s.date for s in surveys),
        )
        table_hit = hit and cache.get("table_key") == table_key
        if cancel():
            raise ValueError(_t("中断しました。"))
        skipped = []
        if table_hit:
            skipped = deepcopy(cache.get("skipped", []))
            rows, shared, summary = deepcopy(cache["tables"])
        else:
            scenarios = [opt]
            if sensitivity:
                scenarios.extend(
                    replace(opt, **v)
                    for v in [
                        dict(method="IDW"),
                        dict(method="TIN"),
                        dict(h=0.1),
                        dict(h=0.5),
                        dict(edge=5, radius=3),
                        dict(edge=3, radius=2),
                        dict(shift=opt.h / 2),
                        dict(method="IDW", power=1, k=4),
                        dict(method="IDW", power=3, k=16),
                    ]
                )
            aligned = []
            cases = list(dict.fromkeys(scenarios))
            span = (46 - end) / len(cases)
            for number, cfg in enumerate(cases, 1):
                label = _t("集計・感度分析 {0}/{1}").format(number, len(cases))
                begin = end + (number - 1) * span
                progress(Step(label, begin))
                if cancel():
                    raise ValueError(_t("中断しました。"))
                condition = replace(cfg, epsilon=0)
                if cfg == opt:
                    delta = d
                elif condition in differences:
                    delta = differences[condition]
                else:
                    try:
                        zz = grid(
                            data,
                            cfg,
                            outer,
                            holes,
                            cancel,
                            interpolation(begin, begin + span, label),
                        )[2]
                    except GridLimit:
                        skipped.append(
                            dict(settings=asdict(cfg), reason="grid_size")
                        )
                        continue
                    delta = zz[1] - zz[0]
                    if (
                        cache is not None
                        and delta.nbytes
                        + sum(v.nbytes for v in differences.values())
                        <= 64 * 1024**2
                    ):
                        differences[condition] = delta
                if (cfg.h, cfg.shift) == (opt.h, opt.shift):
                    aligned.append((cfg, delta))
                for e in sorted(
                    set([0, cfg.epsilon, 0.05, 0.1])
                    if sensitivity
                    else {0, cfg.epsilon}
                ):
                    rows.append(
                        dict(
                            **asdict(replace(cfg, epsilon=e)),
                            **integrate(delta, cfg.h, e),
                        )
                    )
            common = np.logical_and.reduce(
                [np.isfinite(v) for _, v in aligned]
            )
            shared = [
                dict(**asdict(c), **integrate(v[common], c.h, c.epsilon))
                for c, v in aligned
            ]
            summary = []
            for e in sorted({0, opt.epsilon}):
                summary.append(
                    dict(
                        status=state,
                        from_date=surveys[0].date,
                        to_date=surveys[1].date,
                        epsilon_m=e,
                        **integrate(d, opt.h, e),
                        only_before_m2=float(
                            (np.isfinite(z[0]) & ~np.isfinite(z[1])).sum()
                            * opt.h**2
                        ),
                        only_after_m2=float(
                            (np.isfinite(z[1]) & ~np.isfinite(z[0])).sum()
                            * opt.h**2
                        ),
                        neither_m2=float(
                            (
                                mask & ~np.isfinite(z[0]) & ~np.isfinite(z[1])
                            ).sum()
                            * opt.h**2
                        ),
                        domain_m2=(
                            float(mask.sum() * opt.h**2) if outer else None
                        ),
                        coverage=(
                            float(np.isfinite(d).sum() / mask.sum())
                            if outer and mask.any()
                            else None
                        ),
                    )
                )
        progress(Step(_t("格子・集計出力"), 46))
        table(path / "summary.csv", summary)
        table(path / "sensitivity.csv", rows)
        table(path / "same_support.csv", shared)
        ll = geographic(q, project.origin)
        support = np.where(
            mask, np.isfinite(z[0]).astype(int) + 2 * np.isfinite(z[1]), -1
        )
        with (path / "grid.csv").open(
            "w", encoding="utf-8-sig", newline=""
        ) as f:
            w = csv.writer(f)
            w.writerow(
                "id row_south col_east east_m north_m latitude longitude"
                " before_m after_m delta_m cell_m2 support class".split()
            )
            positive, negative, small, missing = map(
                _t, ("堆積", "侵食", "閾値内", "対象外／欠測")
            )
            for i, (xy, geo, status) in enumerate(zip(q, ll, support)):
                if i % 4096 == 0:
                    if cancel():
                        raise ValueError(_t("中断しました。"))
                    progress(
                        Step(
                            f"{_t('格子・集計出力')}  {i:,}/{len(q):,}",
                            46 + 9 * i / len(q),
                        )
                    )
                vals = [v[i] if np.isfinite(v[i]) else "" for v in (*z, d)]
                w.writerow(
                    [
                        i,
                        *divmod(i, shape[1]),
                        *xy,
                        *geo,
                        *vals,
                        opt.h**2,
                        status,
                        (
                            (
                                positive
                                if d[i] > opt.epsilon
                                else negative
                                if d[i] < -opt.epsilon
                                else small
                            )
                            if status == 3
                            else missing
                        ),
                    ]
                )
        metadata = dict(
            depth_display=depth_display,
            bed_range=bed_range,
            delta_limit=delta_limit,
            selected_summary=summary[-1],
            skipped_sensitivity=skipped,
            version=__version__,
            status=state,
            datum=surveys[0].datum,
            evidence=evidence,
            reference_m=ref,
            origin=project.origin,
            outer=outer,
            holes=holes,
            settings=asdict(opt),
            grid_shape=shape,
            grid_first_center=q[0].tolist(),
            relative_display=relative,
            method="WGS84 local EN; cell centre integral; no extrapolation",
            inputs=[],
        )
        for j, (s, (xy, stats, _, counts)) in enumerate(zip(surveys, data)):
            np.savetxt(
                path / f"points_{j}.csv",
                np.c_[xy, stats],
                delimiter=",",
                header="east_m,north_m,n,min_m,q25_m,median_m,q75_m,max_m",
                comments="",
            )
            metadata["inputs"].append(
                dict(
                    file=Path(s.path).name,
                    date=s.date,
                    mode=s.mode,
                    sha256=s.sha256,
                    counts=counts,
                    unique=len(xy),
                    used_unique=len(surfaces[j].xy),
                )
            )
        (path / "metadata.json").write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2),
            encoding="utf8",
        )
        if cancel():
            raise ValueError(_t("中断しました。"))
        path.rename(destination)
        if cache is not None:
            cache.update(
                key=key,
                product=product,
                delta=d,
                differences=differences,
                table_key=table_key,
                tables=deepcopy((rows, shared, summary)),
                skipped=deepcopy(skipped),
            )
        return metadata, product, support
