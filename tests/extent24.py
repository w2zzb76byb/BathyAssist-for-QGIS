"""Check wet polygons against the grid, including dry cells and holes."""
from pathlib import Path

import numpy as np
from osgeo import ogr

from bathyassist_qgis.engine.surface import geographic
from bathyassist_qgis.storage_extent import save
from test_dirs import test_dir


def check(folder):
    h, origin = .25, [39.0, 140.0]
    rows, cols = np.indices((7, 8))
    xy = np.c_[cols.ravel(), rows.ravel()] * h + [-21.75, 8.125]
    latlon = geographic(xy, origin)
    a = np.ones(rows.shape, dtype=bool)
    a[1:3, 2:4] = False
    a[3, 4] = False  # Hole touches the first one only at a corner.
    a[0, :2] = False
    b = np.zeros_like(a)
    b[-1, 0] = True
    dry = np.zeros_like(a)

    def run(name, masks, cancel=lambda: False, centres=xy):
        directory = folder / name
        directory.mkdir(exist_ok=True)
        info = dict(target_m=-4.375, series=[
            dict(target_m2=m.sum() * h**2, target_m3=m.sum() * h**2 * 2)
            for m in masks
        ])
        n = save(directory, centres, origin, h, masks, info, cancel)
        assert n == sum(m.any() for m in masks)
        ds = ogr.Open(str(directory / "inundation.gpkg"))
        layer = ds.GetLayerByName("inundation")
        assert layer.GetFeatureCount() == n
        assert layer.GetSpatialRef().GetAuthorityCode(None) == "4326"
        assert layer.GetGeomType() == ogr.wkbMultiPolygon
        for survey, mask in zip("AB", masks):
            if not mask.any():
                continue
            f = layer.GetNextFeature()
            assert f["survey"] == survey and f["level_m"] == -4.375
            area = mask.sum() * h**2
            assert f["area_m2"] == area and f["volume_m3"] == area * 2
            poly = f.GetGeometryRef()
            assert poly.IsValid()
            if mask is a:
                assert poly.GetGeometryRef(0).GetGeometryCount() == 3
            for wet, (lat, lon) in zip(mask.flat, latlon):
                p = ogr.Geometry(ogr.wkbPoint)
                p.AddPoint_2D(float(lon), float(lat))
                assert bool(wet) == bool(poly.Contains(p))
        ds = None

    run("both", [a, b])
    run("dry", [dry])
    run("dry_one", [dry, b])
    run("single", [a])
    pinched = a.copy()
    pinched[0, 4] = False
    run("pinched", [pinched])
    ticks = iter([False, True])
    for name, args in [
        ("cancel", dict(cancel=lambda: next(ticks, True))),
        ("reversed", dict(centres=xy[::-1])),
    ]:
        try:
            run(name, [a], **args)
        except ValueError:
            assert not list((folder / name).iterdir())
        else:
            raise AssertionError(name)
    path = folder / "both" / "inundation.gpkg"
    before = path.read_bytes()
    try:
        run("both", [b])
    except ValueError:
        assert path.read_bytes() == before
    else:
        raise AssertionError("Existing extent overwritten")
    print("Wet-cell coverage, pinched holes, dry, cancellation, overwrite")


if __name__ == "__main__":
    with test_dir() as tmp:
        check(Path(tmp))
