"""Two-layer basemaps with reversed selection, opacity and offline exports."""

from math import isclose
from pathlib import Path
from types import SimpleNamespace

from osgeo import gdal
from qgis.core import QgsLayoutItemMap, QgsRasterLayer
from qgis.PyQt.QtGui import QImage
from qgis.PyQt.QtWidgets import QDialog, QFormLayout, QLineEdit

from test_dirs import test_dir
from testflow import app, layer_tools as layers, paths, opts, pr, w
from preview17 import wait
from bathyassist_qgis import (
    basemap, depth_map, depth_print, depth_ui, plan_png, spatial, spatial_ui,
)
from bathyassist_qgis.plan_map import Sketch
from bathyassist_qgis.plan import fit, Plan


def raster(root, name, rgb, lon=-150.01):
    path = root / (name + ".tif")
    ds = gdal.GetDriverByName("GTiff").Create(str(path), 64, 64, 3)
    ds.SetProjection("EPSG:4326")
    ds.SetGeoTransform([lon, 0.0004, 0, 10.01, 0, -0.0004])
    for i, val in enumerate(rgb, 1):
        ds.GetRasterBand(i).Fill(val)
    ds = None
    return pr.addMapLayer(QgsRasterLayer(str(path), name))


def rejected(fn):
    try:
        fn()
    except ValueError:
        return
    raise AssertionError("Invalid stack accepted")


def select(box, layer):
    index = box.findData(layer.id())
    assert index > 0
    box.setCurrentIndex(index)


def picker(root):
    bottom = raster(root, "blue", [0, 0, 255])
    top = raster(root, "red", [255, 0, 0])
    extra = raster(root, "extra", [0, 255, 0])
    d = QDialog()
    opts = basemap.Options(QFormLayout(d))
    d.show()
    opts.check.click()
    app.processEvents()
    rows = opts.stack.rows
    assert len(rows) == 1 and opts.layers.isVisible()
    rejected(opts.value)
    select(opts.layers, bottom)
    opts.opacity.setValue(100)
    assert len(rows) == 2 and rows[1][0].findData(bottom.id()) < 0
    opts.credit.setText("Blue")
    assert opts.value() == (bottom.id(), 100, "Blue")
    select(rows[1][0], top)
    assert not opts.credit.text()
    assert len(rows) == 3 and rows[0][0].currentData() == top.id()
    rejected(opts.value)
    opts.opacity.setValue(25)
    select(rows[2][0], extra)
    assert len(opts.stack.values()) == 3
    pr.removeMapLayer(extra.id())
    opts.credit.setText("All three")
    rejected(opts.value)
    rows[0][0].setCurrentIndex(0)
    opts.credit.setText("Red / Blue")
    choice = opts.value()
    assert choice == ((top.id(), bottom.id()), (25, 100), "Red / Blue")
    rejected(lambda: depth_print.background_layers(
        (top.id(), top.id()), (20, 30), "Test"
    ))
    opts.check.click()
    assert opts.value() is None
    d.close()
    screen = basemap.Picker([bottom, top], preview=True)
    select(screen.rows[0][0], top)
    assert screen.values() == ((top.id(), 100),)
    select(screen.rows[1][0], bottom)
    assert screen.values() == ((top.id(), 70), (bottom.id(), 100))
    screen.rows[1][0].setCurrentIndex(0)
    assert screen.values() == ((top.id(), 100),)
    select(screen.rows[1][0], bottom)
    screen.rows[0][1].setValue(35)
    screen.rows[1][0].setCurrentIndex(0)
    assert screen.values() == ((top.id(), 35),)
    select(screen.rows[1][0], bottom)
    assert screen.values() == ((top.id(), 35), (bottom.id(), 100))
    return choice


def blended(rgb):
    return (abs(rgb.red() - 64) <= 3 and rgb.green() < 3
            and abs(rgb.blue() - 191) <= 3)


def check_frames(layout, panels):
    maps = [x for x in layout.items() if isinstance(x, QgsLayoutItemMap)]
    assert len(maps) == 3 * panels
    for front in sorted(maps, key=lambda x: -x.zValue())[:panels]:
        stack = sorted((x for x in maps if x.pos() == front.pos()),
                       key=lambda x: -x.zValue())
        assert len(stack) == 3
        for m, name, pct in zip(stack[1:], ["red", "blue"], [.25, 1.]):
            assert m.layers()[0].name() == name
            assert m.keepLayerSet()
            assert isclose(m.itemOpacity(), pct)
            assert m.extent() == front.extent()
            assert m.crs() == front.crs()


def prints(root, choice):
    source = paths[0]
    result = depth_map.create(
        root, source, w.sha(source), "2000-01-01", h=.4, labels=True
    )
    folder, meta = result
    added = depth_ui.register(result)
    depth_print.export(folder, meta, added, 96)
    depth = depth_print.export(folder, meta, added, 96, choice)
    check_frames(depth, 1)
    image = QImage(str(folder / "print/depth_basemap.png"))
    assert not image.isNull()
    assert sum(
        blended(image.pixelColor(x, y))
        for x in range(50, image.width() - 50, 10)
        for y in range(110, image.height() - 260, 10)
    ) > 100
    assert (folder / "print/depth_basemap.pdf").stat().st_size > 1000
    out, meta = w.run(root, "demo", paths, **opts)
    change = layers.attach(out, meta)[-2]
    for derived in (False, True):
        if derived:
            path, info = spatial.export(out, meta, panels=True)
            _, original = spatial_ui.derived_layout(
                out, meta, path, info, True
            )
            stem = "four"
        else:
            path, original = layers.figures(change, dpi=140)
            stem = path.name
        result = basemap.export(original, path, stem, choice)
        check_frames(result, 4)
        image = QImage(str(path / (stem + "_basemap.png")))
        assert not image.isNull()
        for x in (10, 153):
            for y in (28, 113):
                rgb = image.pixelColor(
                    int(x * image.width() / 297), int(y * image.height() / 210)
                )
                assert blended(rgb), rgb.name()
        assert (path / (stem + "_basemap.pdf")).stat().st_size > 1000
    assert all(pr.mapLayer(k).renderer().opacity() == 1. for k in choice[0])


def preview(choice):
    m = Sketch(opts["origin"])
    m.resize(550, 480)
    m.show()
    m.base_key = tuple(zip(*choice[:2]))
    m.set_rows(fit([
        dict(id=str(i), group=str(i), date="2000", ab=[[-10, i], [10, i]])
        for i in (-25., 0., 25.)
    ], Plan()))
    wait(lambda: m.image is not None and not m.job)
    assert blended(m.image.pixelColor(275, 240))
    d = SimpleNamespace(sketch=m, proposal=True, credit=QLineEdit(choice[2]))
    assert not plan_png.snapshot(d).isNull()
    pr.removeMapLayer(choice[0][1])
    wait(lambda: not m.timer.isActive() and bool(m.map_info))
    assert m.image is None and m.cache is None
    rejected(lambda: plan_png.snapshot(d))
    m.close()


with test_dir() as tmp:
    root = Path(tmp)
    try:
        choice = picker(root)
        prints(root, choice)
        project = str(root / "reopened.qgz")
        assert pr.write(project)
        pr.clear()
        assert pr.read(project)
        for layout in pr.layoutManager().printLayouts():
            n = sum(isinstance(m, QgsLayoutItemMap) for m in layout.items())
            if n in (3, 12):
                check_frames(layout, n // 3)
        preview(choice)
        print("Two-raster depth, four-panel, derived and preview maps OK")
    finally:
        pr.clear()
