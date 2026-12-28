"""Mapped coordinates, independent site copies and map boundary capture."""

from test_dirs import test_dir

from pathlib import Path
from unittest.mock import Mock, patch
from testflow import app, pr, w, layer_tools as layers
from qgis.core import QgsPointXY, QgsCoordinateReferenceSystem
from qgis.gui import QgsMapCanvas, QgsMapToolPan
from qgis.PyQt.QtWidgets import (
    QDialog,
    QFileDialog,
    QInputDialog,
    QMainWindow,
    QTableWidget,
    QPushButton,
    QDoubleSpinBox,
)
from bathyassist_qgis import site_zoom as z, mapping_ui, depth_ui, forms

win = QMainWindow()
canvas = QgsMapCanvas()
canvas.setDestinationCrs(QgsCoordinateReferenceSystem("EPSG:4326"))
pan = QgsMapToolPan(canvas)
canvas.setMapTool(pan)
iface = Mock()
iface.mainWindow.return_value = win
iface.mapCanvas.return_value = canvas
iface.setActiveLayer.side_effect = lambda v: setattr(
    iface.activeLayer, "return_value", v
)
plugin = Mock(iface=iface, alive=True)
plugin.start = lambda fn, done: done(fn(Mock(isCanceled=lambda: False)))


def choose(layer, index):
    with patch.object(
        QInputDialog, "getItem", side_effect=lambda *a: (a[3][index], True)
    ):
        z.zoom(plugin, layer)


def preview(d):
    table = d.findChild(QTableWidget)
    assert table.rowCount() == 25
    assert "39" in table.horizontalHeaderItem(0).text()
    assert "140" in table.horizontalHeaderItem(1).text()
    return 0


def draw(d):
    d.findChild(QDoubleSpinBox).setValue(0.27)
    next(
        b for b in d.findChildren(QPushButton) if "地図で描く" in b.text()
    ).click()
    return 77


with test_dir() as tmp:
    plugin.directory = tmp
    p = Path(tmp) / "sample.csv"
    rows = (
        ["0,0"] * 30
        + [f"39.00{i},140.001" for i in range(4)]
        + [f"40.00{i},141.001" for i in range(3)]
    )
    p.write_text(
        "".join(
            f"{xy},0.4,21,{1786944033408 + i * 1000}\n"
            for i, xy in enumerate(rows)
        )
    )
    with (
        patch.object(
            QFileDialog, "getOpenFileName", return_value=(str(p), "")
        ),
        patch.object(QDialog, "exec", preview),
    ):
        mapping_ui.dialog(plugin)
    layer = layers.input_layer(
        *w.ingest(tmp, p, "raw", "+09:00", method="area")
    )
    with patch.object(QFileDialog, "getExistingDirectory", return_value=""):
        choose(layer, 3)
    assert not z.paused(layer)
    with patch.object(
        QFileDialog, "getExistingDirectory", return_value=tmp
    ):
        choose(layer, 3)
    child = iface.activeLayer()
    assert z.paused(layer) and child.featureCount() == 4
    assert {f["source_row"] for f in child.getFeatures()} == set(
        range(31, 35)
    )
    assert forms.combo("raw").findData(layer.id()) == -1
    choose(child, 1)
    assert not z.paused(layer) and iface.activeLayer() == layer
    for finish in (False, True):
        with patch.object(QDialog, "exec", draw):
            depth_ui.dialog(plugin)
        tool = plugin.drawing
        if finish:
            tool.points = [
                QgsPointXY(140, 39),
                QgsPointXY(140.1, 39),
                QgsPointXY(140, 39.1),
            ]
            tool.finish()
            assert (
                pr.mapLayer(tool.box.currentData()).selectedFeatureCount()
                == 1
            )
        else:
            tool.stop()
            assert not tool.box.currentData()
        app.processEvents()
        assert tool.dialog.findChild(QDoubleSpinBox).value() == 0.27
        tool.dialog.reject()
    pr.clear()
print("Mapping, site copy, restore, boundary resume OK")
