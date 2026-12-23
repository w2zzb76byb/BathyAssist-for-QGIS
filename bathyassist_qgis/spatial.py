"""Native WGS84 orthographic grid. All exclusions below are derived,
never edits."""

from .i18n import tr as _t
import csv
import json
import math
import uuid
import tempfile
from pathlib import Path
import numpy as np
from scipy.ndimage import label
from osgeo import gdal, ogr, osr
from .engine import surface as sf, core
from . import workflow as w, analysis


def components(z, shape):
    masks = [np.isfinite(a) for a in z]
    if len(z) == 2:
        masks.append(masks[0] & masks[1])
    return [label(a.reshape(shape))[0] for a in masks]


def diagnostics(folder, meta, product, surveys, cancel):
    q, shape, z, mask, surfaces = product
    meta["components"] = []
    for lab in components(z, shape):
        counts = np.bincount(lab.ravel())[1:]
        meta["components"].append(
            dict(number=len(counts), cells=counts.tolist(), connectivity=4)
        )
    for i, s in enumerate(surveys):
        if cancel():
            raise ValueError(_t("中断"))
        xy, stats, *_ = sf.read_area(s, meta["origin"])
        keep, inside, isolated, dist = sf.point_masks(
            xy, sf.Options(**meta["settings"]), meta["outer"], meta["holes"]
        )
        outer = core.inside_region(xy, meta["outer"], [])
        pos = sf.geographic(xy, meta["origin"])
        with (folder / f"quality_{i}.csv").open(
            "w", encoding="utf-8-sig", newline=""
        ) as f:
            writer = csv.writer(f)
            writer.writerow(
                "lat lon samples nearest_m outside hole isolated reason"
                .split()
            )
            for j, (y, x) in enumerate(pos):
                writer.writerow([
                    y,
                    x,
                    int(stats[j, 0]),
                    dist[j] if np.isfinite(dist[j]) else "",
                    int(not outer[j]),
                    int(outer[j] and not inside[j]),
                    int(isolated[j]),
                    (
                        _t("外周外")
                        if not outer[j]
                        else (
                            _t("除外域")
                            if not inside[j]
                            else (
                                _t("孤立")
                                if isolated[j]
                                else _t("補間候補")
                            )
                        )
                    ),
                ])


def crs(origin):
    s = osr.SpatialReference()
    if s.ImportFromProj4(
        f"+proj=ortho +lat_0={origin[0]} +lon_0={origin[1]} +datum=WGS84"
        " +units=m +type=crs"
    ):
        raise ValueError(_t("局所直交CRSを定義できません。"))
    return s


def position(s, q, h):
    geo = osr.SpatialReference()
    geo.ImportFromEPSG(4326)
    geo.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    tx = osr.CoordinateTransformation(s, geo)
    maximum = 0.0
    for block in np.array_split(q, max(1, math.ceil(len(q) / 8192))):
        xy = (
            block[:, None, :]
            + np.array([[0, 0], [-1, -1], [-1, 1], [1, -1], [1, 1]]) * h / 2
        ).reshape(-1, 2)
        ll = np.asarray(tx.TransformPoints(xy.tolist()))[:, [1, 0]]
        err = np.linalg.norm(
            core.to_xy(ll, position_origin(s)) - xy, axis=1
        ).max()
        if not np.isfinite(err) or err > 0.001:
            raise ValueError(
                _t("GeoTIFF 位置誤差 {0} m。出力停止").format(err)
            )
        maximum = max(maximum, float(err))
    return maximum


def position_origin(s):
    return [
        s.GetProjParm("latitude_of_origin"),
        s.GetProjParm("central_meridian"),
    ]


def raster(path, array, gt, s, integer=False):
    ny, nx = array.shape
    ds = gdal.GetDriverByName("GTiff").Create(
        str(path),
        nx,
        ny,
        1,
        gdal.GDT_Int32 if integer else gdal.GDT_Float64,
        options=["COMPRESS=DEFLATE"],
    )
    if ds is None:
        raise IOError(_t("GeoTIFF作成失敗"))
    ds.SetGeoTransform(gt)
    ds.SetProjection(s.ExportToWkt())
    b = ds.GetRasterBand(1)
    b.SetNoDataValue(-2147483648 if integer else float("nan"))
    if not integer:
        b.SetUnitType("m")
    if b.WriteArray(array[::-1]):
        raise IOError(_t("GeoTIFF書込失敗"))
    b = ds = None
    ds = gdal.Open(str(path))
    if (
        not ds
        or not ds.GetSpatialRef().IsSame(s)
        or tuple(ds.GetGeoTransform()) != tuple(gt)
        or not np.array_equal(ds.ReadAsArray(), array[::-1], equal_nan=True)
    ):
        raise ValueError(_t("GeoTIFF再読込で位置または値が不一致"))
    return ds.GetSpatialRef().Clone()


def contours(
    path, x, y, z, s, meta, step, base, kind, tag, cancel=lambda: False
):
    import contourpy

    if not math.isfinite(step) or not math.isfinite(base) or step <= 0:
        raise ValueError(_t("間隔は正の有限値です。"))
    if min(z.shape) < 2 or not np.isfinite(z).any():
        raise ValueError(_t("等値線を作る支持範囲がありません。"))
    low = (float(np.nanmin(z)) - base) / step
    high = (float(np.nanmax(z)) - base) / step
    if (
        not np.isfinite([low, high]).all()
        or max(abs(low), abs(high)) > 1e12
        or high - low > 1000
    ):
        raise ValueError(
            _t("等値線の間隔・基準を調整してください（最大1000段）。")
        )
    gen = contourpy.contour_generator(
        x=x, y=y, z=np.ma.masked_invalid(z), corner_mask=False
    )
    poly = None
    if meta["outer"]:
        poly = ogr.Geometry(ogr.wkbPolygon)
        for ring in [meta["outer"], *meta["holes"]]:
            r = ogr.Geometry(ogr.wkbLinearRing)
            for a, b in ring:
                r.AddPoint_2D(a, b)
            r.CloseRings()
            poly.AddGeometry(r)
    fields = [
        ("value_m", ogr.OFTReal),
        ("kind", ogr.OFTString),
        ("survey", ogr.OFTString),
        ("major", ogr.OFTInteger),
    ]
    count = 0

    def add(g):
        nonlocal count
        if g is None:
            raise IOError(_t("等値線クリップ失敗"))
        if g.GetGeometryCount():
            for part in g:
                add(part)
        elif g.GetGeometryName() == "LINESTRING" and g.Length() > 1e-10:
            f = ogr.Feature(layer.GetLayerDefn())
            f.SetGeometry(g)
            for i, v in enumerate([level, kind, tag, int(k % 5 == 0)]):
                f.SetField(i, v)
            if layer.CreateFeature(f):
                raise IOError(_t("等値線の保存失敗"))
            count += 1

    with analysis._gpkg_writer(
        path, "contours", s, ogr.wkbLineString, fields
    ) as layer:
        for k in range(math.ceil(low), math.floor(high) + 1):
            if cancel():
                raise ValueError(_t("中断"))
            level = float(base + k * step)
            for points in gen.lines(level):
                g = ogr.Geometry(ogr.wkbLineString)
                for a, b in points:
                    g.AddPoint_2D(a, b)
                add(g.Intersection(poly) if poly else g)
    if analysis._saved_count(path) != count:
        raise IOError(_t("等値線の確定失敗"))
    return count


def export(
    root,
    m,
    idx=0,
    kind="bed",
    step=None,
    base=0.0,
    exclude=(),
    cancel=lambda: False,
    panels=False,
):
    w.validate(root, derived=True)
    meta = m["area"]
    if w.read(w.resolve(root, m, "area/metadata.json")) != json.loads(
        json.dumps(meta, default=lambda v: v.item())
    ):
        raise ValueError(_t("解析メタデータが不整合です。"))
    shape = tuple(meta["shape"])
    h = meta["settings"]["h"]
    with np.load(
        w.resolve(root, m, m["cache"]), allow_pickle=False
    ) as data:
        q, z, mask = data["xy"], data["z"], data["mask"]
    ny, nx = shape
    xy = q.reshape(ny, nx, 2)
    x = xy[0, :, 0]
    y = xy[:, 0, 1]
    gt = (float(x[0] - h / 2), h, 0.0, float(y[-1] + h / 2), 0.0, -h)
    if not (
        np.isfinite(q).all()
        and np.allclose(
            xy[:, :, 0],
            gt[0] + h * (np.arange(nx) + 0.5),
            rtol=0,
            atol=1e-8,
        )
        and np.allclose(
            xy[:, :, 1],
            (gt[3] - h * (np.arange(ny)[::-1] + 0.5))[:, None],
            rtol=0,
            atol=1e-8,
        )
    ):
        raise ValueError(_t("格子位置不整合"))
    s = crs(meta["origin"])
    labs = components(z, shape)
    lab = labs[-1]
    if not set(exclude) <= set(range(1, int(lab.max()) + 1)):
        raise ValueError(_t("成分IDが範囲外です。"))
    omit = np.isin(lab, exclude).ravel()
    z[:, omit] = np.nan
    from .support_classes import classify, entries

    support = classify(mask, z)
    arrays = {"bed_" + str(j): a for j, a in enumerate(z)}
    summary = dict(
        run=m["run_id"],
        source_sha256=m["files"][m["cache"]],
        origin=meta["origin"],
        datum=m["datum"],
        reference_m=meta["reference_m"],
        affine=gt,
        kind=kind,
        index=idx,
        interval=step,
        base=base,
        excluded_common_or_single=list(exclude),
        removed_m2=int(omit.sum()) * h * h,
        settings=meta["settings"],
        status=meta["status"],
    )
    if len(z) == 2:
        arrays["delta"] = z[1] - z[0]
        summary.update(
            original=meta["selected_summary"],
            derived=sf.integrate(
                arrays["delta"], h, meta["settings"]["epsilon"]
            ),
        )
    arrays["support"] = support
    summary["support_classes"] = entries(len(z) == 1)
    for key, component_ids in zip(
        ["components_A", "components_B", "components_common"], labs
    ):
        arrays[key] = component_ids
    if kind != "bed":
        ref = meta["reference_m"]
        if ref is None or not math.isfinite(ref):
            raise ValueError(_t("参照水面が必要です。"))
        arrays[kind] = (z[idx] - ref) * (1 if kind == "height" else -1)
    dest = root / ("gis_" + uuid.uuid4().hex[:10])
    with tempfile.TemporaryDirectory(dir=root) as t:
        d = Path(t) / "gis"
        d.mkdir()
        for key, a in arrays.items():
            if cancel():
                raise ValueError(_t("中断"))
            actual = raster(
                d / (key + ".tif"),
                a.reshape(shape),
                gt,
                s,
                key.startswith(("support", "components")),
            )
            if key == "bed_0":
                if not np.allclose(
                    position_origin(actual),
                    meta["origin"],
                    atol=1e-10,
                    rtol=0,
                ):
                    raise ValueError(_t("CRS原点が一致しません"))
                summary["position_max_m"] = position(actual, q, h)
        from .boundary_audit import inspect

        summary["boundary_audit"] = inspect(d, meta, q, z, cancel)
        if step is not None:
            a = arrays["bed_" + str(idx) if kind == "bed" else kind]
            summary["lines"] = contours(
                d / "contours.gpkg",
                x,
                y,
                a.reshape(shape),
                s,
                meta,
                step,
                base,
                kind,
                m["surveys"][idx]["date"],
            )
        if panels and len(z) == 2:
            from .analysis import write_cells

            write_cells(
                d / "derived.gpkg",
                (q, shape, z, mask, None),
                meta["origin"],
                h,
                support,
                cancel,
            )
            summary["derived_grid_sha256"] = w.sha(d / "derived.gpkg")
        (d / "derived.json").write_text(
            json.dumps(summary, ensure_ascii=False, indent=2),
            encoding="utf8",
        )
        if cancel():
            raise ValueError(_t("中断"))
        d.rename(dest)
    return dest, summary
