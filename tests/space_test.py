from test_dirs import test_dir
from pathlib import Path
from qgis.core import QgsCoordinateReferenceSystem, QgsPointXY
from testflow import app, layer_tools, opts, paths, pr, raw, sf, w, water
from bathyassist_qgis import (
    spatial as sp,
    spatial_ui as ui,
    boundary_tool as bt,
    forms,
)
from bathyassist_qgis.engine import policy
from osgeo import ogr
import numpy as np
import csv
from qgis.gui import QgsMapCanvas, QgsMapToolPan
from qgis.PyQt.QtWidgets import QDialog, QComboBox
from unittest.mock import Mock


def rejected(fn):
    try:
        fn()
    except ValueError:
        return
    raise AssertionError("expected rejection")


def run(base):
    canvas = QgsMapCanvas()
    canvas.setDestinationCrs(QgsCoordinateReferenceSystem("EPSG:4326"))
    pan = QgsMapToolPan(canvas)
    canvas.setMapTool(pan)
    plug = Mock()
    plug.iface.mapCanvas.return_value = canvas
    dlg = QDialog()
    box = QComboBox()
    for save in [False, True]:
        tool = bt.Capture(plug, dlg, box, base, "test", [])
        plug.drawing = tool
        canvas.setMapTool(tool)
        tool.points = [
            QgsPointXY(x, y) for x, y in [(0, 0), (1, 1), (0, 1), (1, 0)]
        ]
        rejected(tool.save)
        if save:
            tool.points.reverse()
            tool.points.pop()
            tool.save()
        tool.stop(False)
        assert canvas.mapTool() == pan and box.count() == int(save)
    assert len(layer_tools.polygon(forms.selected(box), None)[0]) == 3
    print("capture save, invalid geometry, cancel, tool restored")
    pr.clear()
    xy = np.array([[1.0, 1.0], [1, 1], [1, -0.2], [9, 9], [9, 8]])
    ring = [[0, 0], [10, 0], [10, 10], [0, 10]]
    with policy.scope(False, True):
        assert sf.point_masks(xy, sf.Options(), ring, [])[2][0]
        assert not sf.point_masks(xy, sf.Options(isolate=0), ring, [])[
            2
        ].any()
    assert not sf.point_masks(xy, sf.Options(), ring, [])[2][0]
    print("population effects, duplicate XY, isolate off OK")
    path = base / "zero.csv"
    rows = list(csv.reader(raw[0].open(encoding="utf-8-sig")))
    with path.open("w", newline="") as f:
        for y, x, *tail in rows:
            csv.writer(f).writerow(
                [round(float(y) - 39, 8), round(float(x) - 140, 8), *tail]
            )
    for allow in (False, True):
        a, b = w.ingest(base, path, "raw", "+09:00", allow_zero=allow)
        assert b["info"]["gps"] == len(rows) - 1 + allow
        ll = layer_tools.input_layer(a, b)
        assert next(ll.getFeatures()).hasGeometry() == allow
        output, m = w.run(
            base, "correct", [path], water=water, allow_zero=allow
        )
        assert m["surveys"][0]["gps"] == len(rows) - 1 + allow
        f = output / m["surveys"][0]["csv"]
        _, mm = w.run(
            base, "single", [f], allow_zero=allow, opt=sf.Options(h=0.5)
        )
        assert (
            mm["area"]["inputs"][0]["counts"]["valid"]
            == len(rows) - 1 + allow
        )
        rejected(lambda: w.validate(output))
        assert w.manifest(output / "manifest.json")["allow_zero"] == allow
        (output / "manifest.json").write_text("{}")
        rejected(lambda: w.manifest(output / "manifest.json"))
    assert not w.c._is_valid_xy(0, 0) and w.c._is_valid_xy(0, 1)
    print(
        "zero policy raw -> GPKG -> correction -> single, inputs retained"
    )
    inputs = [
        sf.read_area(sp.core.load_survey(file, "area"), opts["origin"])
        for file in paths
    ]
    outer = [[-2, -2], [43, -2], [43, 12], [20, 12], [20, 23], [-2, 23]]
    holes = [[[4, 4], [8, 4], [8, 8], [4, 8]]]
    q, shape, z, mask, _ = sf.grid(
        inputs, sf.Options(h=1, edge=3, radius=1.5), outer, holes
    )
    for values in z:
        assert (
            np.isfinite(values).any()
            and not np.isfinite(values[~mask]).any()
        )
        assert not np.isfinite(values[q[:, 0] > 41]).any()
        assert not np.isfinite(
            values[
                (q[:, 0] > 4)
                & (q[:, 0] < 8)
                & (q[:, 1] > 4)
                & (q[:, 1] < 8)
            ]
        ).any()
    print("concave polygon, hole and expanded outer mask passed")
    for mode in ("single", "demo"):
        root, m = w.run(
            base, mode, paths[:1] if mode == "single" else paths, **opts
        )
        old = w.sha(root / m["cache"])
        res = sp.export(root, m, 0, "depth", 0.1)
        d, r = res
        assert r["lines"] and r["position_max_m"] < 1e-5
        assert (
            (r["derived"] == {k: r["original"][k] for k in r["derived"]})
            if mode == "demo"
            else True
        )
        settings = dict(
            labels=True,
            classes=9,
            limits=None,
            continuous=True,
            opacity=85,
            points=True,
        )
        layers = ui.register(res, root, m, settings)
        assert all(ll.isValid() for ll, _ in layers)
        ui.paint(layers[0][0], 90, 100, 5, False, 50, "bed_0")
        assert w.sha(root / m["cache"]) == old
        if mode == "demo":
            from bathyassist_qgis.compare_local import compare

            other, _ = w.run(base, "area", paths, **opts)
            check = compare(root / "area", other / "area")
            assert (
                check["max_abs_m"]
                == check["net_m3"]
                == check["support_changes"]
                == 0
            )
            print("numeric folder comparison OK")
            d2, r2 = sp.export(root, m, 0, "bed", exclude=[1])
            assert r2["derived"]["net_m3"] is None
            d3, r3 = sp.export(root, m)
            assert r3["derived"] == r["derived"]
        print(
            mode,
            r["position_max_m"],
            r["lines"],
            len(layers),
            "QGIS layers OK",
        )
        pr.clear()
    x = np.arange(9.0)
    z = np.tile(x, (9, 1))
    z[3:6, :] = np.nan
    cnt = sp.contours(
        base / "slope.gpkg",
        x,
        x,
        z,
        sp.crs([39, 140]),
        {"outer": []},
        1,
        0.5,
        "bed",
        "artificial",
    )
    ds = ogr.Open(str(base / "slope.gpkg"))
    assert cnt == 16
    for f in ds.GetLayer():
        pts = np.array(f.GetGeometryRef().GetPoints())
        assert np.allclose(pts[:, 0], f["value_m"]) and (
            max(pts[:, 1]) <= 2 or min(pts[:, 1]) >= 6
        )
    assert len(np.unique(sp.components([z], z.shape)[0])) == 3
    print("slope, two islands, masked contours OK")


with test_dir() as temp:
    run(Path(temp))
pr.clear()
app.exitQgis()
