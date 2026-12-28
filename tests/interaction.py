from test_dirs import test_dir
from pathlib import Path
from qgis.core import QgsCoordinateReferenceSystem, QgsPointXY, QgsRectangle
from testflow import app, pr
from qgis.PyQt.QtCore import QTimer, Qt
from qgis.PyQt.QtWidgets import (
    QApplication,
    QMainWindow,
    QPushButton,
    QLineEdit,
)
from qgis.gui import QgsMapCanvas, QgsMapToolPan
from bathyassist_qgis import classFactory, forms
from unittest.mock import Mock
import gc

canvas = QgsMapCanvas()
canvas.setDestinationCrs(QgsCoordinateReferenceSystem("EPSG:4326"))
pan = QgsMapToolPan(canvas)
canvas.setMapTool(pan)
iface = Mock()
iface.mainWindow.return_value = QMainWindow()
iface.mapCanvas.return_value = canvas
p = classFactory(iface)
p.initGui()


def click():
    dlg = QApplication.activeModalWidget()
    dlg.findChildren(QLineEdit)[0].setText("retain.csv")
    next(
        b for b in dlg.findChildren(QPushButton) if b.text() == "地図で描く"
    ).click()


def event(x, y, button=Qt.MouseButton.RightButton):
    e = Mock()
    e.button.return_value = button
    e.snapPoint.return_value = QgsPointXY(x, y)
    p.drawing.canvasReleaseEvent(e)


with test_dir() as t:
    p.directory = t
    for key in ("single", "area", "batch"):
        QTimer.singleShot(10, click)
        forms.process(p, key)
        gc.collect()
        assert canvas.mapTool() is p.drawing
        dlg = p.drawing.dialog
        tool = p.drawing
        tool.style.setCurrentIndex(0)
        event(0, 0, Qt.MouseButton.LeftButton)
        assert not tool.points
        for xy in [(0, 0), (2, 2), (0, 2), (2, 0)]:
            event(*xy)
        assert not tool.ok.isEnabled()
        e = Mock()
        e.modifiers.return_value = Qt.KeyboardModifier.ControlModifier
        e.key.return_value = Qt.Key.Key_Z
        tool.keyPressEvent(e)
        assert tool.valid()
        e.key.return_value = Qt.Key.Key_Y
        tool.keyPressEvent(e)
        assert not tool.valid()
        tool.clear()
        assert not tool.points
        from qgis.PyQt.QtTest import QTest
        from qgis.PyQt.QtCore import QPoint

        canvas.resize(600, 400)
        canvas.show()
        canvas.setExtent(QgsRectangle(0, 0, 10, 10))
        app.processEvents()
        tool.mode.setCurrentIndex(1)
        assert tool.mode.currentIndex() == 0
        event(1, 1)
        tool.mode.setCurrentIndex(1)
        tool.undo()
        assert not tool.points and tool.mode.currentIndex() == 0
        event(1, 1)
        before = canvas.extent().center()
        QTest.mousePress(
            canvas.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(80, 80)
        )
        QTest.mouseMove(canvas.viewport(), QPoint(170, 150))
        QTest.mouseRelease(
            canvas.viewport(),
            Qt.MouseButton.LeftButton,
            pos=QPoint(170, 150),
        )
        app.processEvents()
        assert canvas.extent().center() != before and tool.points == [
            QgsPointXY(1, 1)
        ]
        tool.clear()
        tool.style.setCurrentIndex(1)
        event(0, 0, Qt.MouseButton.LeftButton)
        assert len(tool.points) == 1
        tool.clear()
        tool.style.setCurrentIndex(0)
        for x, y in [(0, 0), (2, 0), (2, 2), (0, 2)]:
            event(x, y)
        e.key.return_value = Qt.Key.Key_Return
        tool.keyPressEvent(e)
        app.processEvents()
        assert (
            dlg.isVisible()
            and canvas.mapTool() == pan
            and dlg.findChildren(QLineEdit)[0].text() == "retain.csv"
        )
        edit = next(
            b
            for b in dlg.findChildren(QPushButton)
            if b.text() == "頂点編集（別名）"
        )
        edit.click()
        event(0, 0)
        event(0.2, 0.2)
        p.drawing.finish()
        assert len(list(Path(t).glob("*.gpkg"))) > 1
        next(
            b
            for b in dlg.findChildren(QPushButton)
            if b.text() == "地図で描く"
        ).click()
        e = Mock()
        e.key.return_value = Qt.Key.Key_Escape
        p.drawing.keyPressEvent(e)
        assert canvas.mapTool() == pan and dlg.isVisible()
        dlg.reject()
        print(key, "draw, save, return, edit copy, escape OK")
    assert len(list(Path(t).glob("*.gpkg"))) == 6
    QTimer.singleShot(10, click)
    forms.process(p, "area")
    p.unload()
    assert (
        canvas.mapTool() == pan and len(list(Path(t).glob("*.gpkg"))) == 6
    )
    pr.clear()
app.exitQgis()
