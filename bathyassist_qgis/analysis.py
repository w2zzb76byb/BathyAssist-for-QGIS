from .i18n import tr as _t, bi
from contextlib import contextmanager
import json
import csv
import shutil
import struct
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
    survey_sources=None,
    depth_u_m=None,
):
    from .engine import correction16, correction19
    from .water_merge import Merged, WaterSet, load

    if isinstance(water, WaterSet):
        water = load(water, zone)
    merged = isinstance(water, Merged)

    if depth_u_m is not None and not merged:
        raise ValueError(bi(
            "測深 u には水位の自動重み付けが必要です。",
            "Depth u requires automatic water weighting.",
        ))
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
    if water and not merged:
        args += ["--water", str(water)]
    if sound:
        args += ["--sound-speed-correction"]
    if version == 2:
        args += ["--water-method", "previous"]
    try:
        if merged or survey_sources:
            if version not in (1, 2):
                raise ValueError("Multi-file water requires 3.1.19")
            correction19.main(
                args, merged=water if merged else None,
                survey_sources=survey_sources, depth_u_m=depth_u_m,
            )
        else:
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


@contextmanager
def _gpkg_writer(path, name, crs, geometry, fields):
    """Check GDAL return codes even when the host disables GDAL exceptions."""
    error = bi(
        "GeoPackageに保存できません。空き容量と書込権限を確認してください。",
        "Cannot save GeoPackage. Check disk space and write permission.",
    )
    driver = ogr.GetDriverByName("GPKG")
    if driver is None:
        raise IOError(error)
    ds = driver.CreateDataSource(str(path))
    if ds is None:
        raise IOError(error)
    layer = None
    try:
        # Create the index on the new empty cells table. The GeoPackage
        # driver can now maintain it during the same insert transaction
        # instead of doing a separate full rebuild when the file closes.
        cells = name == "cells" and geometry == ogr.wkbPolygon
        if cells:
            layer = ds.CreateLayer(
                name, crs, geometry, options=["SPATIAL_INDEX=NO"]
            )
        else:
            layer = ds.CreateLayer(name, crs, geometry)
        if layer is None:
            raise IOError(error)
        for field, kind in fields:
            if layer.CreateField(ogr.FieldDefn(field, kind)) != 0:
                raise IOError(error)
        # Materialize the table before starting a rollback-capable write.
        if layer.SyncToDisk() != 0:
            raise IOError(error)
        if cells:
            result = ds.ExecuteSQL(
                "SELECT CreateSpatialIndex('cells','geom')"
            )
            if result is None:
                raise IOError(error)
            try:
                row = result.GetNextFeature()
                if row is None or row.GetField(0) != 1:
                    raise IOError(error)
            finally:
                ds.ReleaseResultSet(result)
        if layer.StartTransaction() != 0:
            raise IOError(error)
        committed = False
        try:
            yield layer
            if layer.CommitTransaction() != 0:
                raise IOError(error)
            committed = True
        finally:
            if not committed and layer.RollbackTransaction() != 0:
                raise IOError(error)
    finally:
        # Drop the owning dataset before cleanup of the staging directory.
        layer = ds = None


def _saved_count(path):
    ds = ogr.Open(str(path))
    try:
        if ds is None or ds.GetLayerCount() != 1:
            raise IOError(
                bi("GeoPackage再読込失敗", "Cannot reopen GeoPackage.")
            )
        count = ds.GetLayer().GetFeatureCount()
        if count < 0:
            raise IOError(
                bi("件数を確認できません。", "Cannot verify feature count.")
            )
        return count
    finally:
        ds = None


def _rings(ll):
    """Pack little-endian OGC WKB polygons, one closed five-point ring."""
    block = np.empty(
        len(ll), dtype=[("header", "S13"), ("xy", "<f8", (5, 2))]
    )
    block["header"] = struct.pack("<BIII", 1, 3, 1, 5)
    block["xy"][:, :4] = ll[:, :, ::-1]
    block["xy"][:, 4] = ll[:, 0, ::-1]
    return block


def write_cells(
    path, product, origin, h, support, cancel, progress=None, lod_spec=None
):
    q, shape, z, mask, _ = product
    ny, nx = shape
    crs = osr.SpatialReference()
    crs.ImportFromEPSG(4326)
    crs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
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
    fields = [
        (name, ogr.OFTInteger if name in ("id", "support") else ogr.OFTReal)
        for name in names
    ]
    if lod_spec:
        threshold = lod_spec["threshold_m"]
        fields.append(("lod_class", ogr.OFTInteger))
        fields.extend(
            (key, ogr.OFTReal)
            for key in ("retained_m", "lower_m", "upper_m")
        )
    with _gpkg_writer(path, "cells", crs, ogr.wkbPolygon, fields) as layer:
        values = [*z, z[1] - z[0]] if len(z) == 2 else z
        definition = layer.GetLayerDefn()
        total = len(q)
        for start in range(0, total, 4096):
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
            geometries = _rings(ll)
            rows = np.column_stack(
                [
                    block,
                    np.full(len(block), h * h),
                    *(v[start: start + len(block)] for v in values),
                ]
            )
            finite = np.isfinite(rows).tolist()
            for offset, row in enumerate(rows.tolist()):
                i = start + offset
                if offset % 512 == 0 and cancel():
                    raise ValueError(_t("中断"))
                poly = ogr.CreateGeometryFromWkb(
                    geometries[offset].tobytes()
                )
                f = ogr.Feature(definition)
                if poly is None or f.SetGeometry(poly) != 0:
                    raise IOError(_t("格子の保存に失敗"))
                f.SetField(0, i)
                for j, (v, valid) in enumerate(zip(row, finite[offset]), 1):
                    if valid:
                        f.SetField(j, v)
                f.SetField(7, int(support[i]))
                if lod_spec and support[i] == 3:
                    delta = row[5]
                    change = (
                        1
                        if delta > threshold
                        else -1
                        if delta < -threshold
                        else 0
                    )
                    f.SetField(8, change)
                    f.SetField(9, delta if change else 0.0)
                    f.SetField(10, delta - threshold)
                    f.SetField(11, delta + threshold)
                if layer.CreateFeature(f) != 0:
                    raise IOError(_t("格子の保存に失敗"))
            if progress:
                count = start + len(block)
                progress(
                    sf.Step(
                        f"{_t('GIS格子を保存')}  {count:,}/{total:,}",
                        62 + 33 * count / total,
                    )
                )
        if cancel():
            raise ValueError(_t("中断"))
        if progress:
            progress(sf.Step(bi("格子の保存確認", "Checking grid"), 96))
    if _saved_count(path) != len(q):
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
    zone="+09:00",
    lod_spec=None,
    storage_spec=None,
):
    from .engine.correction19 import parse_timezone

    if lod_spec:
        from . import minlod

        if (
            len(paths) != 2
            or opt.epsilon != lod_spec["threshold_m"]
            or not np.isfinite(opt.epsilon)
            or opt.epsilon <= 0
        ):
            raise minlod.LimitError(
                bi(
                    "2回の測量と積算閾値を確認してください。",
                    "Check both surveys and the integration threshold.",
                )
            )
        if "water_link" in lod_spec:
            from .bed_limit import verify

            verify(paths, lod_spec, cancel)
    if storage_spec is not None:
        from . import storage_analysis

        storage_analysis.check(storage_spec, datum, bool(beds))
    surveys = []
    for i, p in enumerate(paths):
        with Path(p).open(encoding="utf-8-sig", newline="") as stream:
            header = next(csv.reader(stream), [])
        if len(set(header)) != len(header):
            raise ValueError(_t("CSV見出しが重複しています。"))
        if "depth_ref_m" in header:
            survey = core.load_survey(p, "area", tz=parse_timezone(zone)[0])
        else:
            with Path(p).open(encoding="utf-8-sig", newline="") as stream:
                coords = []
                for row in csv.DictReader(stream):
                    if row.get("gps_valid") != "1":
                        continue
                    try:
                        lat, lon = (
                            float(row["latitude"]),
                            float(row["longitude"]),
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
                sf.shared_reference([
                    sf.read_area(survey, origin) for survey in surveys
                ]),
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
            progress(sf.Step(_t("面補間"), 16))
            product = sf.grid(
                [data],
                opt,
                outer,
                holes,
                cancel,
                lambda n, total: progress(
                    sf.Step(
                        _t("面補間") + f"  {n:,}/{total:,}",
                        16 + 38 * n / total,
                    )
                ),
            )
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
    progress(sf.Step(bi("支持領域の診断", "Checking support"), 55))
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
        plugin_version="0.22.0-dev5",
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

    progress(sf.Step(_t("格子境界を診断"), 59))
    from .support_classes import classify, entries

    if not np.array_equal(support, classify(product[3], z)):
        raise ValueError(_t("格子と支持区分が一致しません。"))
    meta["support_classes"] = entries(len(z) == 1)
    meta["boundary_audit"] = inspect(folder, meta, product[0], z, cancel)
    if lod_spec:
        from . import lod_report

        delta = np.where(support == 3, z[1] - z[0], np.nan)
        record = minlod.surface(folder, delta, opt.h, lod_spec, cancel)
        meta["minlod"] = record
        if not cancel():
            lod_report.surface(
                folder, delta, product[1], opt.h, record, dates
            )
    if storage_spec is not None:
        progress(sf.Step(bi("貯水容量・湛水範囲", "Storage curves"), 61))
        with sf.policy.boundary_contact(contact_m):
            meta["storage"] = storage_analysis.write(
                folder / "storage", meta, product, project, opt,
                storage_spec, evidence, cancel,
            )
    save(folder / "metadata.json", meta)
    if persist:
        np.savez(
            folder / "surface.npz", xy=product[0], mask=product[3], z=z
        )
    progress(sf.Step(_t("GIS格子を保存"), 62))
    write_cells(
        folder / "grid.gpkg",
        product,
        origin,
        opt.h,
        support,
        cancel,
        progress,
        lod_spec,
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
