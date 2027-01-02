"""Polygonize connected wet cells without rounding their geographic corners."""
import math
from pathlib import Path
import struct
import tempfile

import numpy as np
from osgeo import gdal, ogr, osr

from .analysis import _gpkg_writer, _saved_count
from .engine import surface
from .i18n import bi, tr as _t


def _check(ok):
    if not ok:
        raise ValueError(bi(
            "湛水範囲を保存できません。格子・原点・保存先を確認してください。",
            "Cannot save inundation polygons. Check grid, origin and folder.",
        ))


def _stop(cancel):
    if cancel():
        raise ValueError(_t("中断"))


def _parts(geometry):
    kind = geometry.GetGeometryType()
    if kind == ogr.wkbPolygon:
        yield geometry
    elif kind in (ogr.wkbMultiPolygon, ogr.wkbGeometryCollection):
        for i in range(geometry.GetGeometryCount()):
            yield from _parts(geometry.GetGeometryRef(i))


def _project(polygon, corner, h, origin, cancel):
    # One vertex per cell corner preserves coincidence with the cells layer
    # even along long straight local edges that curve in geographic space.
    polygon = polygon.Clone()
    polygon.Segmentize(1.0)
    count = polygon.GetGeometryCount()
    data = bytearray(struct.pack("<BII", 1, ogr.wkbPolygon, count))
    for i in range(count):
        _stop(cancel)
        ring = polygon.GetGeometryRef(i)
        points = np.asarray(ring.GetPoints())[:, :2]
        data.extend(struct.pack("<I", len(points)))
        for j in range(0, len(points), 16384):
            _stop(cancel)
            grid = corner + h * points[j:j + 16384]
            ll = surface.geographic(grid, origin)
            _check(np.isfinite(ll).all())
            data.extend(ll[:, ::-1].astype("<f8", copy=False).tobytes())
    result = ogr.CreateGeometryFromWkb(bytes(data))
    _check(result is not None)
    return result


def _geometry(mask, corner, h, origin, cancel):
    # GDAL uses pixel coordinates increasing with the row index, here
    # south to north. No top-down geotransform or y reversal is applied.
    ny, nx = mask.shape
    raster = gdal.GetDriverByName("MEM").Create("", nx, ny, 1, gdal.GDT_Byte)
    driver = ogr.GetDriverByName("Memory") or ogr.GetDriverByName("MEM")
    _check(raster is not None and driver is not None)
    vectors = driver.CreateDataSource("")
    _check(vectors is not None)
    layer = vectors.CreateLayer("wet", geom_type=ogr.wkbPolygon)
    _check(layer is not None)
    band = raster.GetRasterBand(1)
    _check(band.WriteArray(mask.astype(np.uint8)) == 0)
    status = gdal.Polygonize(
        band, band, layer, -1, [], callback=lambda *_: int(not cancel())
    )
    _stop(cancel)
    _check(status == 0)
    layer.ResetReading()
    multi = ogr.Geometry(ogr.wkbMultiPolygon)
    cells = 0.0
    for feature in layer:
        _stop(cancel)
        raw = feature.GetGeometryRef()
        _check(raw is not None)
        # Diagonally touching dry cells may pinch a ring. Repair topology
        # on exact integer boundaries before geographic conversion.
        geom = raw.MakeValid() if hasattr(raw, "MakeValid") else raw.Buffer(0)
        _check(geom is not None)
        for poly in _parts(geom):
            cells += poly.GetArea()
            part = _project(poly, corner, h, origin, cancel)
            _check(multi.AddGeometry(part) == 0)
    _check(cells == np.count_nonzero(mask))
    left, right, _, _ = multi.GetEnvelope()
    _check(right - left < 180 and multi.IsValid())
    return multi


def save(folder, xy, origin, h, wet, info, cancel=lambda: False):
    """Save one multipolygon per nonempty survey, or an empty GPKG layer."""
    _stop(cancel)
    dest = Path(folder) / "inundation.gpkg"
    _check(not dest.exists() and not dest.is_symlink())
    _check(math.isfinite(h) and h > 0 and 1 <= len(wet) <= 2)
    _check(len(info["series"]) == len(wet) and wet[0].ndim == 2)
    ny, nx = wet[0].shape
    xy = np.asarray(xy)
    _check(ny * nx > 0 and xy.shape == (ny * nx, 2))
    corner = xy[0] - h / 2
    grid = xy.reshape(ny, nx, 2)
    for axis, steps in enumerate((np.arange(nx), np.arange(ny)[:, None])):
        _check(np.allclose(
            grid[:, :, axis], xy[0, axis] + h * steps, atol=h * 1e-6, rtol=0
        ))
    crs = osr.SpatialReference()
    _check(crs.ImportFromEPSG(4326) == 0)
    crs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    fields = [
        ("survey", ogr.OFTString), ("level_m", ogr.OFTReal),
        ("area_m2", ogr.OFTReal), ("volume_m3", ogr.OFTReal),
    ]
    count = 0
    with tempfile.TemporaryDirectory(dir=dest.parent) as temp:
        path = Path(temp) / dest.name
        with _gpkg_writer(
            path, "inundation", crs, ogr.wkbMultiPolygon, fields
        ) as layer:
            for name, mask, item in zip("AB", wet, info["series"]):
                _stop(cancel)
                _check(mask.dtype == np.bool_ and mask.shape == (ny, nx))
                area = float(item["target_m2"])
                volume = float(item["target_m3"])
                level = float(info["target_m"])
                _check(math.isfinite(volume) and math.isfinite(level))
                _check(math.isclose(area, np.count_nonzero(mask) * h * h))
                if not area:
                    _check(volume == 0)
                    continue
                geom = _geometry(mask, corner, h, origin, cancel)
                feature = ogr.Feature(layer.GetLayerDefn())
                _check(feature.SetGeometry(geom) == 0)
                for i, value in enumerate((name, level, area, volume)):
                    feature.SetField(i, value)
                _check(layer.CreateFeature(feature) == 0)
                feature = None
                count += 1
        layer = None
        _stop(cancel)
        _check(_saved_count(path) == count)
        path.rename(dest)
    return count
