"""Single-survey map from raw or corrected depths. \
No elevation is inferred from stage."""
import csv
from collections import Counter, defaultdict
from dataclasses import asdict
import math
from pathlib import Path
import statistics
import tempfile
import uuid
import numpy as np
from .i18n import bi
from . import spatial, workflow as w, boundary_audit
from .engine import core, surface as sf, policy

LIMIT = 4_000_000


def prepare(
    path,
    expected,
    opt,
    region=None,
    origin=None,
    cancel=lambda: False,
    raw=False,
    site=None,
):
    opt.validate()
    if not expected or w.sha(path) != expected:
        raise ValueError(bi("測点ファイルの変更を検出しました。", "Input changed."))
    groups = defaultdict(list)
    refs = set()
    counts = Counter()
    if raw:
        refs.add((None, None))
        records = w.c._read_raw_csv(Path(path), 0, w.dt.timezone.utc)[1]
        for n, (_, y, x, d, *_) in enumerate(records):
            if n % 1024 == 0 and cancel():
                raise ValueError(bi("中断", "Cancelled"))
            counts["total"] += 1
            if not w.c._is_valid_xy(y, x) or not math.isfinite(d) or d <= 0:
                counts["invalid"] += 1
                continue
            if site and not (
                site[0] <= x <= site[2] and site[1] <= y <= site[3]
            ):
                counts["outside_site"] += 1
                continue
            groups[y, x].append(d)
            counts["valid"] += 1
        if len(groups) < 3:
            raise ValueError(
                bi(
                    "正の生水深を持つ3地点以上が必要です。",
                    "At least three positions with positive depth required.",
                )
            )
    else:
        with Path(path).open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            if not set(w.REQUIRED + ["depth_ref_m"]) <= set(
                reader.fieldnames or []
            ):
                raise ValueError(bi("補正水深 depth_ref_m が必要です。生水深で代用できません。",
                                    "Corrected depth_ref_m is required. "
                                    "No raw-depth fallback."))
            for n, r in enumerate(reader):
                if n % 1024 == 0 and cancel():
                    raise ValueError(bi("中断", "Cancelled"))
                counts["total"] += 1
                if (
                    r["gps_valid"],
                    r["depth_valid"],
                    r["water_coverage"],
                    r["review_depth_flag"],
                ) != ("1", "1", "in_range", "0"):
                    counts["flags"] += 1
                    continue
                try:
                    y, x, d = map(
                        float,
                        (r["latitude"], r["longitude"], r["depth_ref_m"]),
                    )
                    if (
                        not w.c._is_valid_xy(y, x)
                        or not math.isfinite(d)
                        or d <= 0
                    ):
                        raise ValueError
                except (ValueError, TypeError):
                    counts["invalid"] += 1
                    continue
                keys = [
                    k
                    for k in ("reference_el_m", "reference_level_m")
                    if r.get(k) not in (None, "")
                ]
                if len(keys) != 1 or not math.isfinite(float(r[keys[0]])):
                    raise ValueError(
                        bi(
                            "基準水位または参照水面を1つ確認してください。",
                            "Expected one finite reference level.",
                        )
                    )
                refs.add((keys[0], float(r[keys[0]])))
                groups[y, x].append(d)
                counts["valid"] += 1
    if len(groups) < 3 or len(refs) != 1:
        raise ValueError(
            bi(
                "同一基準で、補正水深が正の3座標以上が必要です。",
                "Need one reference and ≥3 distinct points "
                "with positive corrected depths.",
            )
        )
    if origin is None:
        origin = np.median(list(groups), axis=0).tolist()
    if (
        len(origin) != 2
        or not all(map(math.isfinite, origin))
        or abs(origin[0]) >= 90
        or abs(origin[1]) > 180
    ):
        raise ValueError(bi("原点を確認してください。", "Invalid origin."))
    coords = np.array(list(groups))
    if np.any(np.abs(coords[:, 0] - origin[0]) > 1) or np.any(
        np.abs(coords[:, 1] - origin[1]) > 90
    ):
        raise ValueError(
            bi(
                "離れた点群を検出。座標を確認してください。",
                "Distant points. Check coordinates.",
            )
        )
    xy = core.to_xy(coords, origin)
    rings = [core.to_xy(r, origin).tolist() if r else [] for r in region or []]
    rings, _ = boundary_audit.oriented(rings, True)
    outer, holes = (rings[0], rings[1:]) if rings else ([], [])
    if holes and not outer:
        raise ValueError(
            bi(
                "除外域には外周を指定してください。",
                "An exclusion requires an outer boundary.",
            )
        )
    for ring in rings:
        core.validate_polygon(ring)
    stats = np.zeros((len(groups), 4))
    stats[:, 3] = [statistics.median(g) for g in groups.values()]
    data = (xy, stats)
    with policy.boundary_contact(boundary_audit.CONTACT_M):
        keep = sf.point_masks(xy, opt, outer, holes)[0]
    if keep.sum() < 3:
        raise ValueError(
            bi(
                "外周・孤立判定後に測点が不足します。",
                "Too few points after masking.",
            )
        )
    extent = np.array(outer) if outer else xy[keep]
    lo = np.floor(extent.min(axis=0)/opt.h)
    hi = np.ceil(extent.max(axis=0)/opt.h)
    nx, ny = map(int, hi-lo)
    if min(nx, ny) < 2 or nx*ny > LIMIT:
        raise ValueError(
            bi(
                "格子数を確認（最小2×2、上限400万）。間隔か範囲を調整してください。",
                "Adjust extent or cell size (2×2 minimum, 4M maximum).",
            )
            + f" {nx} × {ny}"
        )
    counts.update(unique=len(groups), used=int(keep.sum()))
    ref_key, ref = refs.pop()
    meta = dict(
        field="depth_raw_m" if raw else "depth_ref_m",
        corrected=not raw,
        site_wgs84=site,
        unit="m",
        positive="down",
        origin=list(origin),
        outer=outer,
        holes=holes,
        reference_field=ref_key,
        reference=ref,
        input_sha256=expected,
        counts=dict(counts),
        shape=[ny, nx],
        settings=asdict(opt),
        aggregation="median per identical WGS84 coordinate",
        mask="centre in supported TIN; finite corners for contours",
        allow_zero=policy.zero.get(),
        plugin_version=w.VERSION,
        affine=[
            float(lo[0] * opt.h),
            opt.h,
            0.0,
            float(hi[1] * opt.h),
            0.0,
            -opt.h,
        ],
    )
    return data, meta


@policy.scoped
def create(
    parent,
    path,
    expected,
    date,
    h=0.25,
    edge=10.0,
    radius=5.0,
    isolate=0.0,
    step=0.1,
    region=None,
    origin=None,
    colors=None,
    labels=False,
    cancel=lambda: False,
    identity=None,
    raw=False,
    site=None,
):
    root = w.validate(parent)
    opt = sf.Options(h=h, edge=edge, radius=radius, isolate=isolate)
    data, meta = prepare(
        path, expected, opt, region, origin, cancel, raw, site
    )
    nx, ny = meta["shape"][::-1]
    gt = meta["affine"]
    x = gt[0]+(np.arange(nx)+.5)*h
    y = gt[3]-(np.arange(ny)[::-1]+.5)*h
    s = spatial.crs(meta["origin"])
    with policy.boundary_contact(boundary_audit.CONTACT_M):
        surface = sf.Surface(data, opt, meta["outer"], meta["holes"])
    z = np.empty((ny, nx), dtype=float)
    for i in range(0, z.size, 8192):
        if cancel():
            raise ValueError(bi("中断", "Cancelled"))
        j = np.arange(i, min(i+8192, z.size))
        z.ravel()[i:i+len(j)] = surface.sample(np.c_[x[j % nx], y[j//nx]])[0]
    if not np.isfinite(z).any():
        raise ValueError(
            bi(
                "補間可能な範囲がありません。測点間隔・外周・最大辺長を確認してください。",
                "No support. Check spacing, mask and maximum edge length.",
            )
        )
    limits = [float(np.nanmin(z)), float(np.nanmax(z))]
    if colors is not None and (
        not np.isfinite(colors).all() or not colors[0] < colors[1]
    ):
        raise ValueError(bi("配色範囲の上下限を確認してください。", "Invalid colour limits."))
    tag = uuid.uuid4().hex[:10]
    dest = root/("BathyAssist_Depth_"+tag)
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        folder = Path(tmp)/"map"
        folder.mkdir()
        actual = spatial.raster(folder/"depth_m.tif", z, tuple(gt), s)
        check = np.array(
            [[a, b] for a in (x[0], x[-1]) for b in (y[0], y[-1])]
        )
        err = spatial.position(actual, check, h)
        lines = 0
        if step is not None:
            lines = spatial.contours(
                folder / "isobaths.gpkg",
                x,
                y,
                z,
                s,
                meta,
                step,
                0.0,
                "raw_depth" if raw else "depth",
                date,
                cancel=cancel,
            )
        meta.update(
            date=date,
            id=tag,
            kind="depth",
            interval=step,
            major_every=5,
            lines=lines,
            labels=labels,
            limits=limits,
            colors=colors or limits,
            valid_cells=int(np.isfinite(z).sum()),
            source=identity,
            corner_roundtrip_m=err,
            crs=s.ExportToWkt(),
            files={p.name: w.sha(p) for p in folder.iterdir()},
        )
        w.a.save(folder/"depth_map.json", meta)
        if (
            cancel()
            or w.sha(path) != expected
            or dest.exists()
            or dest.is_symlink()
        ):
            raise ValueError(
                bi(
                    "中断・入力変更・出力先重複を検出。",
                    "Cancelled, changed input or destination collision.",
                )
            )
        folder.rename(dest)
    return dest, meta
