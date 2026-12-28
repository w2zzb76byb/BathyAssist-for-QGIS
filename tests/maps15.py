"""Test labels and optional background copies using local artificial data."""

from test_dirs import test_dir

from pathlib import Path
from math import isclose
import time
from unittest.mock import Mock, patch

import numpy as np
from osgeo import gdal
from qgis.PyQt.QtGui import QImage
from qgis.PyQt.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
)
from qgis.core import QgsRasterLayer, QgsLayoutItemMap, QgsLayoutExporter
from qgis.gui import QgsMessageBar
from testflow import app, layer_tools as layers, paths, opts, pr, w
from bathyassist_qgis import (
    basemap,
    classFactory,
    designer,
    forms,
    i18n,
    outputs,
    spatial,
    spatial_ui,
    display_grid,
    presentation,
    support_classes,
)


def raster(root, name, x):
    path = root / (name + ".tif")
    ds = gdal.GetDriverByName("GTiff").Create(str(path), 100, 100, 3)
    ds.SetProjection("EPSG:4326")
    ds.SetGeoTransform([x, 0.0002, 0, 10.01, 0, -0.0002])
    for k, value in enumerate([244, 22, 213], 1):
        ds.GetRasterBand(k).Fill(value)
    ds = None
    return pr.addMapLayer(QgsRasterLayer(str(path), name))


def frames(layout):
    return [m for m in layout.items() if isinstance(m, QgsLayoutItemMap)]


def check_scale(layout, reopened=False):
    bar = layout.itemById("four-scale")
    title = layout.itemById("four-scale-title")
    assert bar is not None and title is not None
    assert bar.linkedMap() == layout.itemById("four-map-0")
    assert bar.unitLabel() == "m" and bar.mapUnitsPerScaleBarUnit() == 1
    assert 2 <= bar.numberOfSegments() <= 4
    if not reopened:
        assert title.text() == i18n.bi(
            "縮尺（4図共通）", "Scale for all four maps"
        )
    for item in (bar, title):
        items = [i for i in layout.items() if isinstance(i, type(item))]
        assert sum(i.id() == item.id() for i in items) == 1
        assert item.x() >= 223
        assert abs(item.x() + item.rect().width() - 288) < 0.1
        assert item.y() + item.rect().height() <= 197
    assert title.y() >= 184
    assert title.y() + title.rect().height() <= bar.y() + 0.01
    assert title.sizeForText().width() <= title.rect().width()
    totals = layout.itemById("four-summary")
    assert totals.sizeForText().width() <= totals.rect().width()
    assert totals.x() + totals.rect().width() < bar.x()
    ref = bar.linkedMap()
    for frame in frames(layout):
        assert frame.crs() == ref.crs()
        assert isclose(frame.scale(), ref.scale(), rel_tol=1e-7)
    distance = bar.unitsPerSegment() * bar.numberOfSegments()
    length_mm = ref.rect().width() * distance / ref.extent().width()
    assert 32 <= length_mm <= 57


def test_rejection(original):
    copy = original.clone()
    maps = frames(copy)
    bar = copy.itemById("four-scale")
    maps[0].setScale(maps[0].scale() * 1.1)
    for invalid in ([], maps[:3], maps, [maps[1]] * 4):
        try:
            presentation.common_scale(copy, invalid)
        except ValueError:
            assert copy.itemById("four-scale") == bar
        else:
            raise AssertionError("Invalid common scale accepted")


def check_copy(original, copy, base, folder, stem):
    assert len(frames(original)) == 4 and len(frames(copy)) == 8
    for layout in (original, copy):
        check_scale(layout)
    test_rejection(original)

    for m in frames(original):
        assert base not in m.layers()
        pair = [x for x in frames(copy) if x.pos() == m.pos()]
        assert len(pair) == 2
        front, back = sorted(pair, key=lambda x: -x.zValue())
        assert back.layers() == [base] and front.layers() == m.layers()
        assert front.crs() == back.crs() == m.crs()
        assert front.extent() == back.extent()
        assert abs(back.itemOpacity() - 0.70) < 1e-6
        assert (
            abs(front.extent().width() / m.extent().width() - 1.20) < 1e-8
        )
    for ext in (".pdf", ".png"):
        assert (folder / (stem + "_basemap" + ext)).stat().st_size > 3000
    a = QImage(str(folder / (stem + ".png")))
    b = QImage(str(folder / (stem + "_basemap.png")))
    assert not b.isNull() and b.size() == a.size()
    for x in (10, 153):
        for y in (28, 113):
            rgb = b.pixelColor(
                int(x * b.width() / 297), int(y * b.height() / 210)
            )
            assert (
                rgb.red() > 210 and rgb.green() < 140 and rgb.blue() > 180
            )
    assert base.renderer().opacity() == 1.0
    caption = "four-outside-caption"
    assert (
        original.itemById(caption).text() == support_classes.CLASSES[0][2]
    )
    assert copy.itemById(caption).text() == i18n.bi(
        "領域外は透明", "Outside = map"
    )
    assert original.itemById("four-outside-swatch").frameEnabled()
    assert not copy.itemById("four-outside-swatch").frameEnabled()


def check_support(image, transparent):
    """Sample the support map interior only, excluding its frame and key."""
    assert not image.isNull()
    colors = {
        image.pixelColor(
            int(x * image.width() / 297), int(y * image.height() / 210)
        ).name()
        for x in range(153, 286)
        for y in range(113, 174)
    }
    assert ("#ffffff" not in colors) == transparent
    assert {
        c for code, c, _ in support_classes.CLASSES if code >= 0
    } <= colors


def test_outside(root):
    pr.clear()
    rings = [
        [(-4, 6), (14, -4), (44, 12), (34, 24), (18, 23)],
        [(15, 6), (20, 6), (20, 11), (15, 11)],
    ]
    region = [
        w.sf.geographic(np.array(r, float), opts["origin"]).tolist()
        for r in rings
    ]
    out, m = w.run(root, "area", paths, region=region, **opts)
    grids = layers.attach(out, m)
    codes = {f["support"] for f in grids[-1].getFeatures()}
    assert codes == {-1, 0, 1, 2, 3}
    base = raster(root, "test_domain", -150.01)
    for mode in ("vector", "raster", "derived"):
        if mode == "raster":
            display_grid.apply(out, m, grids, display_grid.DEFAULT)
        if mode == "derived":
            d, r = spatial.export(out, m, panels=True)
            _, original = spatial_ui.derived_layout(out, m, d, r, True)
            stem = "four"
        else:
            d, original = layers.figures(grids[-2], dpi=140)
            stem = d.name
        original.setName(mode)
        frame = original.itemById("four-support")
        locked = frame.layerStyleOverrides()
        copied = basemap.export(original, d, stem, (base.id(), 70, "Test"))
        assert frame.layerStyleOverrides() == locked
        assert (
            copied.itemById("four-support").layerStyleOverrides() != locked
        )
        check_support(QImage(str(d / (stem + ".png"))), False)
        check_support(QImage(str(d / (stem + "_basemap.png"))), True)
    project = str(root / "domain.qgz")
    assert pr.write(project)
    pr.clear()
    assert pr.read(project)
    layouts = pr.layoutManager().printLayouts()
    assert len(layouts) == 6
    for layout in layouts:
        check_scale(layout, reopened=True)
        img = QgsLayoutExporter(layout).renderPageToImage(0, dpi=140)
        check_support(img, len(frames(layout)) == 8)
    print("Outside transparent only on basemap copies, including reload")


def test_single(p, root):
    layer = layers.attach(*w.run(root, "import", [paths[0]]))[0]

    def verify(dialog):
        assert "河床標高図" in dialog.windowTitle()
        labels = "\n".join(b.text() for b in dialog.findChildren(QLabel))
        assert "水面" in labels and "補正済み測点" in labels
        for key in ("比較元", "先 − 元", "積算閾値", "変動 ±"):
            assert key not in labels
        next(
            b
            for b in dialog.findChildren(QPushButton)
            if "入力概要" in b.text()
        ).click()
        return 0

    with (
        patch.object(QDialog, "exec", verify),
        patch.object(QMessageBox, "warning") as warning,
        patch.object(forms, "ask", return_value=False) as ask,
    ):
        forms.process(p, "single", (layer.id(),))
        warning.assert_not_called()
        ask.assert_called_once()
        text = ask.call_args.args[2]
        assert "河床標高図" in text and "比較元" not in text
        assert "積算閾値" not in text and "差分" not in text
    out, m = w.run(root, "single", [paths[0]], **opts)
    assert "河床標高" in layers.attach(out, m)[0].name()
    assert "河床標高図" in forms.report(m)
    print("Survey labels and single survey handoff OK", flush=True)


def test_maps(p, root):
    out, m = w.run(root, "demo", paths, **opts)
    change = layers.attach(out, m)[-2]
    p.last["change"] = change.id()
    base = raster(root, "test", -150.01)
    other = raster(root, "other", -1.01)

    def choose(d):
        boxes = d.findChildren(QComboBox)
        assert boxes[0].currentData() == change.id()
        boxes[1].setCurrentText("160")
        layer = d.findChild(QComboBox, "basemap")
        credit = d.findChild(QLineEdit, "basemap_credit")
        assert layer.currentData() is None and not credit.text()
        check = next(
            b for b in d.findChildren(QCheckBox) if "背景地図" in b.text()
        )
        assert check.isEnabled() and not check.isChecked()
        d.show()
        check.click()
        app.processEvents()
        notice = d.findChild(QLabel, "basemap_notice")
        assert notice.isVisible()
        assert notice.height() >= notice.sizeHint().height()
        assert "通信" in notice.text()
        credit.setText("discard")
        layer.setCurrentIndex(layer.findData(base.id()))
        assert not credit.text()
        credit.setText("Synthetic only")
        return 1

    bar = QgsMessageBar()
    win = QMainWindow()
    view = Mock()
    p.iface.openLayoutDesigner.return_value = Mock(
        window=lambda: win, view=lambda: view, messageBar=lambda: bar
    )
    with (
        patch.object(QDialog, "exec", choose),
        patch.object(outputs, "_open", return_value=True) as launch,
    ):
        forms.simple(p, "four")
        # The designer is opened by a queued Qt timer. Wait for its actual
        # message widget instead of assuming three event polls are enough.
        deadline = time.monotonic() + 3.0
        while True:
            app.processEvents()
            box = bar.findChild(QComboBox)
            if box is not None or time.monotonic() >= deadline:
                break
            time.sleep(0.01)
        launch.assert_not_called()
        assert box and box.currentData().endswith("_basemap"), (
            p.iface.messageBar().pushWarning.call_args_list,
            p.iface.openLayoutDesigner.call_count,
        )
        button = next(
            b for b in bar.findChildren(QPushButton) if "PNG" in b.text()
        )
        button.click()
        folder, image = launch.call_args.args
        assert image == folder.name + "_basemap.png"
        box.setCurrentIndex(1)
        button.click()
        assert launch.call_args.args[1] == folder.name + ".png"
    original, copy = pr.layoutManager().layouts()[-2:]
    check_copy(original, copy, base, folder, folder.name)
    digest = {f: w.sha(f) for f in folder.iterdir() if f.is_file()}
    with patch.object(designer.QTimer, "singleShot"):
        for layer, credit in [
            (other, "outside"),
            (base, "[%1%]"),
            (base, "duplicate"),
        ]:
            designer.present(
                p, original, folder, background=(layer.id(), 70, credit)
            )
    assert p.iface.messageBar().pushWarning.call_count == 3
    assert digest == {f: w.sha(f) for f in folder.iterdir() if f.is_file()}
    print(
        "Four maps, layer isolation, failed copy and open actions OK",
        flush=True,
    )
    with patch.object(i18n, "LANGUAGE", "en"):
        dest, meta = spatial.export(out, m, panels=True)
        _, layout = spatial_ui.derived_layout(out, m, dest, meta, True)
        copied = basemap.export(
            layout, dest, "four", (base.id(), 70, "TEST")
        )
        check_copy(layout, copied, base, dest, "four")
        assert "orientation" in copied.itemById("four-notes").text()
        assert "White" in layout.itemById("four-notes").text()
        assert "White" not in copied.itemById("four-notes").text()
    print("Derived four-panel map, grid and English footer OK", flush=True)
    win.close()
    project = root / "reopen.qgz"
    assert pr.write(str(project))
    pr.clear()
    assert pr.read(str(project))
    for layout in pr.layoutManager().printLayouts():
        check_scale(layout, reopened=True)
    maps = [frames(x) for x in pr.layoutManager().printLayouts()]
    assert sorted(map(len, maps)) == [4, 4, 8, 8]
    for group in maps:
        selected = [
            x for x in group if [v.name() for v in x.layers()] == ["test"]
        ]
        assert len(selected) == (4 if len(group) == 8 else 0)
        for x in selected:
            assert x.keepLayerSet() and abs(x.itemOpacity() - 0.70) < 1e-6
    print(
        "Both pairs reopened with the chosen layer and opacity", flush=True
    )


with test_dir() as temp:
    root = Path(temp)
    window = QMainWindow()
    plugin = classFactory(Mock())
    plugin.iface.mainWindow.return_value = window
    plugin.directory = temp
    plugin.initGui()
    try:
        test_single(plugin, root)
        test_maps(plugin, root)
        test_outside(root)
    finally:
        plugin.unload()
        pr.clear()
        window.close()
