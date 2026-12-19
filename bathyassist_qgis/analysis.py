from .i18n import tr as _t
import json
import csv
import shutil
import tempfile
import uuid
from pathlib import Path
from types import SimpleNamespace
from dataclasses import asdict
import numpy as np
from osgeo import ogr, osr
from .engine import surface as sf, core


def save(path, obj):
    path.write_text(
        json.dumps(
            obj, ensure_ascii=False, indent=2, default=lambda v: v.item()
        ),
        encoding="utf8",
    )


def correct(
    paths,
    water,
    out,
    version=0,
    clock=0,
    offset=0,
    sound=False,
    zone="+09:00",
    salinity=0,
    speed=1500,
):
    from .engine import correction16, correction19

    args = [
        "--raw",
        *map(str, paths),
        "--out",
        str(out),
        "--clock-offset-seconds",
        str(clock),
        "--depth-offset",
        str(offset),
        "--timezone=" + zone,
        "--salinity-psu",
        str(salinity),
        "--nominal-sound-speed",
        str(speed),
    ]
    if water:
        args += ["--water", str(water)]
    if sound:
        args += ["--sound-speed-correction"]
    if version == 2:
        args += ["--water-method", "previous"]
    try:
        (correction19 if version else correction16).main(args)
    except SystemExit as error:
        raise ValueError(
            _t("補正設定・時差・観測ファイルを確認してください。")
        ) from error
    if not water:
        return []
    corrected = {}
    for p in out.rglob("depth_corrected_all.csv"):
        meta = json.loads(
            (p.parent / "processing_summary.json").read_text("utf8")
        )
        corrected[meta["raw_sha256"]] = p
    return [corrected[core.sha_file(p)] for p in paths]


def write_cells(path, product, origin, h, support, cancel):
    q, shape, z, mask, _ = product
    ny, nx = shape
    crs = osr.SpatialReference()
    crs.ImportFromEPSG(4326)
    crs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    ds = ogr.GetDriverByName("GPKG").CreateDataSource(str(path))
    layer = ds.CreateLayer("cells", crs, ogr.wkbPolygon)
    names = [
        "id",
        "east_m",
        "north_m",
        "cell_m2",
        "before_m",
        "after_m",
        "delta_m",
        "support",
    ]
    for name in names:
        layer.CreateField(
            ogr.FieldDefn(
                name,
                (
                    ogr.OFTInteger
                    if name in ("id", "support")
                    else ogr.OFTReal
                ),
            )
        )
    layer.StartTransaction()
    values = [*z, z[1] - z[0]] if len(z) == 2 else z
    for start in range(0, len(q), 4096):
        if cancel():
            raise ValueError(_t("中断"))
        block = q[start: start + 4096]
        vertices = (
            block[:, None, :]
            + np.array([[-1, -1], [1, -1], [1, 1], [-1, 1]]) * h / 2
        )
        ll = sf.geographic(vertices.reshape(-1, 2), origin).reshape(
            -1, 4, 2
        )
        for i, points in enumerate(ll, start):
            ring = ogr.Geometry(ogr.wkbLinearRing)
            for lat, lon in points:
                ring.AddPoint_2D(lon, lat)
            ring.CloseRings()
            poly = ogr.Geometry(ogr.wkbPolygon)
            poly.AddGeometry(ring)
            f = ogr.Feature(layer.GetLayerDefn())
            f.SetGeometry(poly)
            for name, v in zip(
                names, [i, *q[i], h * h, *[a[i] for a in values]]
            ):
                if np.isfinite(v):
                    f.SetField(name, int(v) if name == "id" else float(v))
            f.SetField("support", int(support[i]))
            if layer.CreateFeature(f) != 0:
                raise IOError(_t("格子の保存に失敗"))
    if layer.CommitTransaction() != 0:
        raise IOError(_t("格子の確定に失敗"))
    f = layer = ds = None
    ds = ogr.Open(str(path))
    if not ds or ds.GetLayer().GetFeatureCount() != len(q):
        raise IOError(_t("格子再読込に失敗"))


def compute(
    folder,
    paths,
    opt,
    origin=None,
    region=None,
    datum="",
    evidence="",
    dates=None,
    sensitivity=False,
    cancel=lambda: False,
    progress=lambda s: None,
    profiles=None,
    persist=False,
    beds=None,
    normalize_edges=False,
):
    surveys = []
    for i, p in enumerate(paths):
        with Path(p).open(encoding="utf-8-sig", newline="") as stream:
            header = next(csv.reader(stream), [])
        if len(set(header)) != len(header):
            raise ValueError(_t("CSV見出しが重複しています。"))
        if "depth_ref_m" in header:
            survey = core.load_survey(p, "area")
        else:
            with Path(p).open(encoding="utf-8-sig", newline="") as stream:
                coords = []
                for row in csv.DictReader(stream):
                    if row.get("gps_valid") != "1":
                        continue
                    try:
                        lat, lon = float(row["latitude"]), float(
                            row["longitude"]
                        )
                    except (KeyError, ValueError, TypeError):
                        continue
                    if (
                        abs(lat) <= 90
                        and abs(lon) <= 180
                        and (lat or lon or sf.policy.zero.get())
                    ):
                        coords.append([lat, lon])
            if not coords:
                raise ValueError(_t("有効なWGS84補正座標がありません。"))
            survey = SimpleNamespace(
                path=str(p),
                mode="area",
                date="unknown",
                sha256=core.sha_file(p),
                data=np.asarray(coords),
            )
        survey.datum = datum
        if dates and dates[i]:
            survey.date = dates[i]
        surveys.append(survey)
    if origin is None:
        origin = core.default_origin(surveys[0])
    if not -80 <= origin[0] <= 84 or not -179.8 <= origin[1] <= 179.8:
        raise ValueError(
            _t("表示用UTMの適用範囲外または日付変更線付近です。")
        )
    if (
        len(origin) != 2
        or not all(np.isfinite(origin))
        or abs(origin[0]) >= 90
        or abs(origin[1]) > 180
    ):
        raise ValueError(_t("原点は緯度,経度です。"))
    if any(
        np.any(
            np.abs(s.data[:, 1][core.coordinate_mask(s)] - origin[1]) > 90
        )
        or np.any(
            np.abs(s.data[:, 0][core.coordinate_mask(s)] - origin[0]) > 1
        )
        for s in surveys
    ):
        raise ValueError(_t("入力座標と原点が大きく離れています。"))
    rings = [
        core.to_xy(r, origin).tolist() if r else [] for r in region or []
    ]
    from .boundary_audit import CONTACT_M, oriented

    rings, directions = oriented(rings, normalize_edges)
    edge_policy = "ccw" if normalize_edges and rings else "as_drawn"
    outer, holes = (rings[0], rings[1:]) if rings else ([], [])
    if beds:
        if region or normalize_edges:
            raise ValueError(_t("保存面の領域は変更できません。"))
        edge_policy = beds[0][1]["area"].get("edge_policy", "as_drawn")
        directions = beds[0][1]["area"].get("input_ring_directions")
        b = beds[0][1]["area"]
        outer, holes = b["outer"], b["holes"]
    for ring in rings:
        if ring:
            core.validate_polygon(ring)
    project = SimpleNamespace(
        surveys=surveys, outer=outer, holes=holes, origin=origin
    )
    contact_m = CONTACT_M if edge_policy == "ccw" else 0.0
    if len(paths) == 2:
        cache = None
        if beds:
            if sensitivity:
                raise ValueError(
                    _t(
                        "感度分析は元の測点を指定してください。保存面の比較では再補間しません。"
                    )
                )
            from .workflow import reuse

            if profiles:
                raise ValueError(
                    _t("断面解析には元の測点を指定してください。")
                )
            cache = reuse(
                beds,
                None,
                opt,
                project,
                sf.read_area(surveys[0], origin)[2],
            )
        with sf.policy.boundary_contact(contact_m):
            meta, product, support = sf.run(
                project,
                [0, 1],
                folder,
                opt,
                evidence,
                False,
                sensitivity,
                cancel,
                progress=progress,
                cache=cache,
            )
    else:
        data = sf.read_area(surveys[0], origin)
        with sf.policy.boundary_contact(contact_m):
            product = sf.grid([data], opt, outer, holes)
        support = np.where(
            product[3], np.isfinite(product[2][0]).astype(int), -1
        )
        folder.mkdir()
        meta = dict(
            origin=origin,
            settings=asdict(opt),
            reference_m=data[2],
            datum=datum,
            outer=outer,
            holes=holes,
            status=_t("単日・暫定"),
            inputs=[
                dict(
                    date=surveys[0].date,
                    counts=data[3],
                    used_unique=len(product[4][0].xy),
                    sha256=surveys[0].sha256,
                )
            ],
        )
    progress(_t("GIS格子を保存"))
    z = product[2]
    allz = np.concatenate(z)
    if not np.isfinite(allz).any():
        raise ValueError(
            _t("支持セルがありません。条件を確認してください。")
        )
    meta["range"] = [float(np.nanmin(allz)), float(np.nanmax(allz))]
    meta["limit"] = (
        max(1e-9, float(np.nanmax(abs(z[1] - z[0]))))
        if np.any(support == 3)
        else None
    )
    meta.update(
        plugin_version="0.11.0",
        reused=bool(beds),
        engine_version="0.2.9-beta",
        gis_crs="EPSG:4326",
        shape=product[1],
    )
    meta.update(
        edge_policy=edge_policy,
        boundary_contact_m=contact_m,
        input_ring_directions=directions,
    )
    meta.update(
        allow_zero=sf.policy.zero.get(), inside_only=sf.policy.local.get()
    )
    if persist:
        from .spatial import diagnostics

        diagnostics(folder, meta, product, surveys, cancel)
    from .boundary_audit import inspect

    progress(_t("格子境界を診断"))
    from .support_classes import classify, entries

    if not np.array_equal(support, classify(product[3], z)):
        raise ValueError(_t("格子と支持区分が一致しません。"))
    meta["support_classes"] = entries(len(z) == 1)
    meta["boundary_audit"] = inspect(folder, meta, product[0], z, cancel)
    save(folder / "metadata.json", meta)
    if persist:
        np.savez(
            folder / "surface.npz", xy=product[0], mask=product[3], z=z
        )
    write_cells(
        folder / "grid.gpkg", product, origin, opt.h, support, cancel
    )
    if profiles:
        with (folder / "sections.csv").open(
            "w", encoding="utf-8-sig", newline=""
        ) as f:
            writer = csv.writer(f)
            writer.writerow(
                ["id", "distance_m", "before_m", "after_m", "delta_m"]
            )
            for name, ends in profiles:
                a, b = core.to_xy(ends, origin)
                length = np.linalg.norm(b - a)
                if length <= 0 or length / opt.h > 200000:
                    raise ValueError(_t("測線長・間隔が不正です。"))
                x = np.r_[np.arange(0, length, opt.h), length]
                query = a + x[:, None] * (b - a) / length
                v, w = [s.sample(query)[0] for s in product[4]]
                for row in zip(x, v, w, w - v):
                    writer.writerow(
                        [name, *[k if np.isfinite(k) else "" for k in row]]
                    )
        save(folder / "sections_wgs84.json", profiles)
    return meta


def execute(
    parent,
    mode,
    paths,
    water=None,
    correction=None,
    cancel=lambda: False,
    **kwargs,
):
    root = Path(parent)
    if (
        not root.is_dir()
        or any(p.is_symlink() for p in (root, *root.parents))
        or shutil.disk_usage(root).free < 128 * 1024**2
    ):
        raise ValueError(_t("保存先・空き容量を確認してください。"))
    dest = root / ("BathyAssist_" + uuid.uuid4().hex[:12])
    with tempfile.TemporaryDirectory(dir=root) as temp:
        stage = Path(temp) / "result"
        stage.mkdir()
        if len({core.sha_file(p) for p in paths}) != len(paths):
            raise ValueError(_t("同一入力です。"))
        if mode == "batch" and not water:
            raise ValueError(
                _t("一括解析には水位・水面標高の記録が必要です。")
            )
        if mode in ("batch", "correct"):
            paths = correct(
                paths, water, stage / "correction", **(correction or {})
            )
        meta = None
        if mode != "correct":
            meta = compute(stage / "area", paths, cancel=cancel, **kwargs)
        if cancel():
            raise ValueError(_t("中断"))
        stage.rename(dest)
    return dest, meta
