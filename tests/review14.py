"""Column mapping, geometry parity, progress, preview and layered printing."""

from test_dirs import test_dir

import json
import time
from pathlib import Path
from unittest.mock import Mock, patch
import numpy as np
from osgeo import gdal, ogr
from testflow import app, pr, paths, opts, sf, w
from qgis.core import QgsRasterLayer, QgsLayoutItemMap
from qgis.gui import QgsMessageBar
from qgis.PyQt.QtGui import QImage
from qgis.PyQt.QtWidgets import (
    QDialog,
    QComboBox,
    QFileDialog,
    QCheckBox,
    QTableWidget,
    QMainWindow,
    QSpinBox,
    QPushButton,
    QMessageBox,
)
from bathyassist_qgis import (
    depth_map,
    depth_ui,
    depth_print,
    import_tools as io,
    mapping_ui,
    profiles,
    classFactory,
)
from bathyassist_qgis.engine import core, policy


def reject(fn):
    try:
        fn()
    except ValueError:
        return
    raise AssertionError("Expected rejection")


def water(root):
    p = root / "combined.xlsx"
    io.write_water(
        p,
        [
            [46308, 7.196e-9, -5.35],
            [46308, 1 / 24, -5.36],
            [46309, 0, -5.4],
        ],
        True,
    )
    before = w.sha(p)
    names, rows = io.sheet_data(p, 0, "+09:00")
    start, cols, date = io.suggest(rows, names[0])
    assert start == 2 and cols == (None, 2, 3, None)
    assert io.elevation_header(rows, start, 3)
    spec = dict(
        type="water",
        columns=cols,
        date=date,
        start=2,
        end=4,
        sheet=0,
        rollover=False,
        factor=1,
        level_is_el=True,
    )
    vals = io.water_values(rows, spec)
    assert vals == io.water_values(
        rows, dict(spec, columns=[2, 2, 3, None])
    )
    assert vals[2] == [46309, 0, -5.4]
    for bad in ([None, 2, 2, None], [2, 2, 2, None], [None, 2, 3, 3]):
        reject(lambda: io.water_values(rows, dict(spec, columns=bad)))
    for bad in (rows[2], {2: 0.5, 3: 1}, {2: 46308.5, 3: float("nan")}):
        reject(lambda: io.water_values({**rows, 3: bad}, spec))
    reject(lambda: io.water_values(rows, spec, lambda: True))
    relative = dict(spec, level_is_el=False)
    assert io.water_values(rows, relative)[0][1] == 0
    reject(
        lambda: io.water_values(
            {**rows, 2: {2: 46308.000004, 3: 1}}, relative
        )
    )
    iso = {
        2: {2: "2026-10-12T15:00:00+00:00", 3: 1},
        3: {2: "2026-10-13 01:00:00", 3: 2},
    }
    assert io.water_values(iso, dict(spec, zone="+09:00", end=3))[0][
        :2
    ] == [
        46308,
        0,
    ]
    assert io.suggest({2: {2: 46308, 3: 0.5, 4: 2}}, "")[1] == (
        2,
        3,
        4,
        None,
    )

    def enter(d):
        c = d.findChildren(QComboBox)
        assert [i.currentData() for i in c[2:]] == list(cols)
        assert d.findChildren(QSpinBox)[0].value() == 2
        assert (
            "2026-10-13 00:00"
            in d.findChild(QTableWidget).item(1, 2).text()
        )
        assert next(
            i for i in d.findChildren(QCheckBox) if "EL" in i.text()
        ).isChecked()
        next(
            i for i in d.findChildren(QPushButton) if "登録" in i.text()
        ).click()
        return 1

    with (
        patch.object(
            QFileDialog, "getOpenFileName", return_value=(str(p), "")
        ),
        patch.object(QDialog, "exec", enter),
        patch.object(
            QMessageBox,
            "question",
            return_value=QMessageBox.StandardButton.Yes,
        ),
        patch.object(
            QFileDialog, "getExistingDirectory", return_value=str(root)
        ),
        patch.object(mapping_ui.support, "warn") as warn,
        patch.object(plugin, "start") as task,
    ):
        mapping_ui.dialog(plugin)
        assert not warn.called, warn.call_args
        result, m = task.call_args.args[0](Mock(isCanceled=lambda: False))
        assert m["info"]["elevation"]
        assert w.sha(p) == before == w.sha(result / "original.xlsx")
        keys = ["time_unix_ms", "water_level_el_m"]

        def signature(path):
            return [[r[k] for k in keys] for r in w.c.read_water_xlsx(path)]

        assert signature(p) == signature(result / m["source"])
    print("Combined timestamps, midnight, EL, units and dialog OK")


def geometry(root):
    rand = np.random.default_rng(45)
    outer = [[0, 0], [7, 0], [7, 7], [5, 7], [5, 3], [4, 3], [4, 7], [0, 7]]
    holes = [[[1, 1], [2, 1], [2, 2], [1, 2]]]
    tri = rand.uniform(-1, 8, (400, 3, 2))
    tri[:8, 0] = outer
    tri[:8, 1] = np.roll(outer, -1, axis=0)
    tri[:8, 2] = tri[:8, 1] + 1e-10
    for tol in (0, 1e-7):
        with policy.boundary_contact(tol):
            for ring in (outer, outer[::-1], []):
                np.testing.assert_array_equal(
                    sf._triangles(tri, ring, holes),
                    [core.triangle_in_region(t, ring, holes) for t in tri],
                )
                np.testing.assert_array_equal(
                    sf._segments(tri[:, 0], tri[:, 2], ring, holes),
                    [
                        core.segment_in_region(a, b, ring, holes)
                        for a, _, b in tri
                    ],
                )
    ticks = []
    folder, meta = w.run(root, "area", paths, progress=ticks.append, **opts)
    ds = ogr.Open(str(folder / meta["grid"]))
    report = ds.ExecuteSQL("SELECT COUNT(*) FROM rtree_cells_geom")
    layer = ds.GetLayerByName("cells")
    assert report.GetNextFeature()[0] == layer.GetFeatureCount() > 0
    ds.ReleaseResultSet(report)
    west, east, south, north = layer.GetExtent()
    x, y = (west + east) / 2, (south + north) / 2
    expected = set()
    for feature in layer:
        left, right, bottom, top = feature.GetGeometryRef().GetEnvelope()
        if left <= x and bottom <= y:
            expected.add(feature["id"])
    layer.SetSpatialFilterRect(west, south, x, y)
    assert expected and {f["id"] for f in layer} == expected
    layer = ds = None
    values = [v.percent for v in ticks]
    assert sorted(values) == values and values[-1] == 98
    assert any("/" in v and v.percent >= 62 for v in ticks)
    saved = set(root.iterdir())
    ticks.clear()
    reject(
        lambda: w.run(
            root,
            "area",
            paths,
            progress=ticks.append,
            cancel=lambda: bool(ticks and ticks[-1].percent >= 62),
            **opts,
        )
    )
    assert set(root.iterdir()) == saved
    with patch.object(ogr.Layer, "CreateFeature", return_value=1):
        try:
            w.run(root, "area", paths, **opts)
        except OSError:
            pass
        else:
            raise AssertionError("expected grid rollback")
    assert set(root.iterdir()) == saved
    print("Parity, progress, transaction cancellation OK")


def plot(root):
    spec = json.loads(Path("synthetic06.json").read_text())
    sec = core.Section(**spec["section"])
    cfg = core.Settings(**spec["settings"])
    with patch.object(core, "sediment_change", side_effect=AssertionError):
        model = profiles.calculate(
            paths,
            ["2000-01-01", "2000-01-02"],
            "",
            spec["origin"],
            [sec],
            cfg,
            "area",
            stage="preview",
            approve=lambda _: False,
        )
        assert not model.display.show_change_fill
        model.display.show_change_fill = True
        fig = profiles.figure(model, 0)
        labels = fig.axes[0].get_legend_handles_labels()[1]
        assert any("堆積" in tag for tag in labels)
        assert any("侵食" in tag for tag in labels)
        assert any("積算不可" in tag.get_text() for tag in fig.texts)
        model.display.show_target = False
        fig = profiles.figure(model, 0)
        assert not any(
            "堆積" in tag
            for tag in fig.axes[0].get_legend_handles_labels()[1]
        )
        model.display.show_target = True
        reject(lambda: profiles.export(model, root))
        dest = profiles.reference(model, root, [0])
        assert w.read(dest / "preview_manifest.json")["display"][
            "show_change_fill"
        ]
    print("Preview only, no quantitative export OK")


def prints(root):
    src = paths[0]
    result = depth_map.create(
        root, src, w.sha(src), "2000-01-01", h=0.4, labels=True
    )
    folder, meta = result
    layers = depth_ui.register(result)
    path = root / "background.tif"
    ds = gdal.GetDriverByName("GTiff").Create(str(path), 100, 100, 3)
    ds.SetProjection("EPSG:4326")
    ds.SetGeoTransform([-150.01, 0.0002, 0, 10.01, 0, -0.0002])
    for k, v in enumerate([255, 30, 40], 1):
        ds.GetRasterBand(k).Fill(v)
    ds = None
    base = pr.addMapLayer(QgsRasterLayer(str(path), "Synthetic"))
    opacity = base.renderer().opacity()
    regular = depth_print.export(folder, meta, layers, 96)
    png = folder / "print/depth.png"
    digest = w.sha(png)
    for credit in ("", "[% 1+1 %]", "a" * 111):
        reject(lambda: depth_print.background_layer(base.id(), 70, credit))
    reject(
        lambda: depth_print.export(
            folder, meta, layers, 96, ("missing", 70, "Test")
        )
    )
    overlay = depth_print.export(
        folder, meta, layers, 96, (base.id(), 70, "Synthetic map")
    )
    maps = [i for i in overlay.items() if isinstance(i, QgsLayoutItemMap)]
    assert len(maps) == 2 and maps[0].extent() == maps[1].extent()
    assert base.renderer().opacity() == opacity
    assert (
        w.sha(png) == digest
        and (png.parent / "depth_basemap.pdf").stat().st_size > 1000
    )
    bg = QImage(str(png.parent / "depth_basemap.png"))
    plain = QImage(str(png))
    assert bg.size() == plain.size()

    def samples(im):
        return [
            im.pixelColor(x, y)
            for x in range(50, im.width() - 50, 10)
            for y in range(110, im.height() - 260, 10)
        ]

    assert sum(c.red() - c.green() > 90 for c in samples(bg)) > 100
    assert sum(c.blue() - c.red() > 60 for c in samples(bg)) > 100
    assert all(
        base not in i.layers()
        for i in regular.items()
        if isinstance(i, QgsLayoutItemMap)
    )
    assert not list(png.parent.glob("*.qgs"))
    print("Separate basemap, CRS, overlay, labels and fallback OK")
    pr.clear()


win = QMainWindow()
bar = QgsMessageBar(win)
iface = Mock()
iface.messageBar.return_value = bar
iface.mainWindow.return_value = win
plugin = classFactory(iface)
plugin.initGui()
with test_dir() as tmp:
    root = Path(tmp)
    water(root)
    geometry(root)
    plot(root)
    prints(root)
    job = Mock(progress=lambda: 35, isCanceled=lambda: False)
    plugin.job = job
    plugin.show_progress(job, ["Testing"])
    end = time.monotonic() + 0.6
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.01)
    assert "35%" in plugin.running_item.text()
    plugin.reset()
    assert plugin.running_item is None
    plugin.unload()
print("Status and cleanup OK")
