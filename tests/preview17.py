"""Synthetic offline preview exercise. No live XYZ requests or external
data."""

from test_dirs import test_dir
from pathlib import Path
from time import monotonic
from unittest.mock import Mock, patch

import numpy as np
from osgeo import gdal, osr
from qgis.core import (
    QgsApplication,
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsProject,
    QgsRasterLayer,
)
from qgis.PyQt.QtCore import QPoint, QPointF, Qt, QEvent
from qgis.PyQt.QtGui import QMouseEvent, QWheelEvent
from qgis.PyQt.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QMainWindow,
    QPushButton,
)
from qgis.PyQt.QtTest import QTest

from bathyassist_qgis import classFactory, plan_ui
from bathyassist_qgis.engine import surface
from bathyassist_qgis.plan_map import local_crs


def background(path, control=False, away=False):
    """Artificial river in EPSG:3857 over the synthetic fixture, not a
    real site."""
    epsg = osr.SpatialReference()
    epsg.ImportFromEPSG(3857)
    n = 960
    y, x = np.mgrid[0:n, 0:n]
    ratio = np.cos(np.radians(10))
    north, east = (
        (n / 2 - y - 0.5) * 0.125 * ratio * 0.9935,
        (x + 0.5 - n / 2) * 0.125 * ratio,
    )
    u, v = 0.8 * east + 0.6 * north, -0.6 * east + 0.8 * north
    rng = np.random.default_rng(17)
    bank = u - 0.5 * np.sin(v / 8)
    w = 10.7 + 0.7 * np.cos(v / 6)
    data = np.zeros((n, n, 3))
    data[:] = [204, 215, 179]
    data[(np.abs(bank) - w) < 4.5] = [157, 187, 140]
    data[abs(abs(bank) - w - 5.4) < 1.0] = [245, 237, 215]
    data[abs(abs(bank) - w - 5.4) < 0.55] = [195, 187, 167]
    data[abs(bank) < w + 0.65] = [241, 226, 181]
    wet = abs(bank) < w
    data[wet] = [126, 183, 197]
    data += np.where(wet, (bank / 11) ** 2 * 50 + 2 * np.cos(v * 1.2), 0)[
        :, :, None
    ]
    data[wet & (abs((abs(bank) + 0.05) % 2.5) < 0.10)] += 14
    data[(abs(bank) > w + 7) & ((v + 30) % 15 < 0.28)] = [236, 233, 206]
    data[(abs(bank) > w + 7) & ((u + 30) % 20 < 0.28)] = [236, 233, 206]
    data += rng.normal(0, 3.0, (n, n, 1))
    if control:
        data[:] = [35, 72, 106]
        data[(east - 9.0) ** 2 + (north - 4.0) ** 2 < 0.9**2] = [248, 2, 0]
    lon = -150.0 + (1.0 if away else 0.0)
    cx = 6378137.0 * np.radians(lon)
    cy = 6378137.0 * np.arcsinh(np.tan(np.radians(10)))
    ds = gdal.GetDriverByName("GTiff").Create(
        str(path), n, n, 3, gdal.GDT_Byte, options=["COMPRESS=DEFLATE"]
    )
    ds.SetGeoTransform((cx - 60, 0.125, 0, cy + 60, 0, -0.125))
    ds.SetProjection(epsg.ExportToWkt())
    for channel in range(3):
        ds.GetRasterBand(channel + 1).WriteArray(
            np.clip(data[:, :, channel], 0, 255).astype("uint8")
        )
    ds = None


def wait(condition, timeout=7):
    start = monotonic()
    while not condition() and monotonic() - start < timeout:
        QTest.qWait(15)
    assert condition(), "timed out waiting for map"


def mouse(widget, typ, x, y):
    key = Qt.MouseButton.LeftButton
    no = Qt.MouseButton.NoButton
    pt = QPointF(x, y)
    event = QMouseEvent(
        typ,
        pt,
        pt,
        pt,
        no if typ == QEvent.Type.MouseMove else key,
        no if typ == QEvent.Type.MouseButtonRelease else key,
        Qt.KeyboardModifier.NoModifier,
    )
    QgsApplication.sendEvent(widget, event)


def exercise(app, win, folder, images=None):
    project = QgsProject.instance()
    for origin in ([10, -150], [39.7, 140.1], [-32.5, 119.0]):
        crs = local_crs(origin)
        assert crs and crs.isValid()
        ct = QgsCoordinateTransform(
            QgsCoordinateReferenceSystem("EPSG:4326"), crs, project
        )
        for dx, dy in [(7100, -4900), (0, 30)]:
            y, x = surface.geographic(np.array([[dx, dy]]), origin)[0]
            q = ct.transform(float(x), float(y))
            assert np.hypot(q.x() - dx, q.y() - dy) < 0.001
    rasters = []
    for name in ("Demo river · DEMO", "Check", "Outside"):
        path = folder / (name + ".tif")
        background(path, name == "Check", name == "Outside")
        layer = QgsRasterLayer(str(path), name)
        assert layer.isValid()
        project.addMapLayer(layer)
        project.layerTreeRoot().findLayer(
            layer.id()
        ).setItemVisibilityChecked(False)
        rasters.append(layer)
    iface = Mock()
    iface.mainWindow.return_value = win
    plugin = classFactory(iface)
    plugin.initGui()
    seen = []

    def preview(d):
        d.show()
        d.resize(1230, 895)
        m = d.sketch
        app.processEvents()
        assert d.proposal and len(d.proposal) == 3 and m.crs
        assert (
            not d.show_base.isChecked()
            and not m.image
            and len(m.point_keys) == 2
        )
        wait(lambda: len(m.points) == 2)
        assert sum(len(p) for _, p in m.points) == 444
        old = d.proposal

        def check(name):
            return d.findChild(QCheckBox, name)

        def select(bg):
            d.background.setCurrentIndex(d.background.findData(bg.id()))

        def rendered():
            wait(lambda: m.image is not None)
            app.processEvents()

        def save(name):
            if images:
                d.grab().save(str(images / (name + ".png")))

        d.table.selectRow(1)
        assert m.selected == 1
        first = m.grab().toImage()
        print(m.width(), m.height(), m.dims_drawn)
        assert m.dims_drawn.count(("gap", "25.000 m")) == 2
        assert m.dims_drawn.count(("length", "16.000 m")) == 3
        d.table.clearSelection()
        assert m.selected == -1 and m.grab().toImage() != first
        for name, kind in (
            ("showLengths", "length"),
            ("showSpacing", "gap"),
        ):
            check(name).click()
            m.grab()
            assert not any(k == kind for k, _ in m.dims_drawn)
            check(name).click()
        for name in ("showBaseline", "showSources", "showPlan", "showBand"):
            before = m.grab().toImage()
            check(name).click()
            assert m.grab().toImage() != before
            check(name).click()
        save("plain")
        d.show_dots.click()
        assert not m.points
        d.point_choices[0][0].trigger()
        wait(lambda: len(m.points) == 1)
        d.point_choices[0][0].trigger()
        wait(lambda: len(m.points) == 2)
        d.show_base.click()
        select(rasters[1])
        rendered()
        d.fade.setValue(0)
        # Position of an independent fiducial, in local EN of the comparison.
        from bathyassist_qgis.engine.core import to_xy

        ll = surface.geographic(np.array([[9.0, 4.0]]), [10.0, -150.0])
        origin = d.parent().inputs(True)[0]
        q = m.screen(to_xy(ll, origin)[0])
        x, y = map(int, q)
        assert m.image.pixelColor(x, y).red() > 200, (
            x,
            y,
            m.image.pixelColor(x, y),
        )
        # A changed table height can put fixed screen pixels outside the tile.
        # Sample a known, unlabelled part of the control raster in world
        # metres.
        sample = surface.geographic(
            np.array([[-38.0, 0.0]]), [10.0, -150.0]
        )
        pos = m.screen(to_xy(sample, origin)[0])
        x, y = map(int, pos)
        assert m.image.pixelColor(x, y).red() == 35, (x, y)

        def red():
            pix = m.grab()
            ratio = pix.devicePixelRatio()
            return (
                pix.toImage()
                .pixelColor(int(x * ratio), int(y * ratio))
                .red()
            )

        rgb = red()
        assert rgb == 35, (x, y, rgb)
        d.fade.setValue(50)
        mid = red()
        d.fade.setValue(100)
        pale = red()
        assert pale == 243, pale
        assert rgb < mid < pale and abs(mid - (rgb + pale) / 2.0) < 2
        assert rasters[1].renderer().opacity() == 1
        d.fade.setValue(40)
        select(rasters[2])
        wait(
            lambda: (
                not m.timer.isActive()
                and m.job is None
                and bool(m.map_info)
            )
        )
        assert m.image is None
        select(rasters[0])
        rendered()
        d.table.selectRow(1)
        d.tabs.setCurrentIndex(1)
        save("preview")
        d.tabs.setCurrentIndex(0)
        anchor = np.array([m.width() / 2 - 12, m.height() / 2 + 16])
        initial = m.world(anchor)
        old_scale = m.scale
        event = QWheelEvent(
            QPointF(*anchor),
            QPointF(*anchor),
            QPoint(),
            QPoint(0, 120),
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
            Qt.ScrollPhase.ScrollUpdate,
            False,
        )
        app.sendEvent(m, event)
        np.testing.assert_allclose(m.world(anchor), initial, atol=1e-8)
        assert m.scale > old_scale
        start = m.center.copy()
        mouse(m, QEvent.Type.MouseButtonPress, 100, 100)
        mouse(m, QEvent.Type.MouseMove, 125, 80)
        mouse(m, QEvent.Type.MouseButtonRelease, 125, 80)
        np.testing.assert_allclose(
            m.center, start - [25 / m.scale, 20 / m.scale]
        )
        rendered()
        d.findChild(QPushButton, "fitAll").click()
        rendered()
        assert m.auto and np.isclose(m.scale, old_scale)
        assert d.proposal is old and d.next_btn.isEnabled()
        assert (
            not project.layerTreeRoot()
            .findLayer(rasters[0].id())
            .isVisible()
        )
        d.show_base.click()
        assert m.image is None and not m.job
        for key, (mode, _, _) in d.rules.items():
            mode.setCurrentIndex(int(key == "spacing"))
        assert not d.proposal and not d.next_btn.isEnabled()
        d.update_plan()
        d.show_base.click()
        rendered()
        save("automatic")
        for _ in range(5):
            app.sendEvent(m, event)
        rendered()
        check("showBaseline").click()
        check("showSources").click()
        save("zoom")
        d.resize(890, 600)
        app.processEvents()
        save("small")
        d.show_base.click()
        assert not m.image
        d.parallel.click()
        d.rules["spacing"][0].setCurrentIndex(0)
        d.update_plan()
        assert d.proposal and not check("showSpacing").isEnabled()
        m.grab()
        assert not any(k == "gap" for k, _ in m.dims_drawn)
        d.show_base.click()
        m.timer.stop()
        m.render_layers()
        select(rasters[1])
        rendered()
        assert m.cache[0] == rasters[1].id()
        project.removeMapLayer(rasters[1].id())
        wait(lambda: not m.timer.isActive() and bool(m.map_info))
        assert m.cache is None
        select(rasters[0])
        m.timer.stop()
        m.render_layers()
        d.hide()
        seen.append(True)
        return 0

    with (
        patch.object(
            QFileDialog, "getExistingDirectory", return_value=str(folder)
        ),
        patch.object(plan_ui.PlanDialog, "exec", preview),
    ):
        plugin.run("plan_demo")
    assert seen
    QTest.qWait(150)
    plugin.unload()
    project.clear()
    print(
        "Preview: EN transforms, points, background, outside, transparency, "
        "dimensions, highlight, zoom, pan, reset, invalidation, close OK"
    )


if __name__ == "__main__":
    with test_dir() as tmp:
        app = QgsApplication([], False, tmp)
        app.initQgis()
        win = QMainWindow()
        root = Path(tmp) / "preview map"
        root.mkdir()
        exercise(app, win, root)
        win.close()
        app.exitQgis()
