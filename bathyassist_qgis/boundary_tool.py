"""Capture or edit a copy. Only completed rings reach the project."""

from .i18n import tr as _t
import uuid
from pathlib import Path
from qgis.gui import QgsMapTool, QgsRubberBand
from . import overlay
from qgis.core import (
    QgsProject,
    Qgis,
    QgsCoordinateTransform,
    QgsPointXY,
    QgsGeometry,
    QgsVectorLayer,
    QgsVectorFileWriter,
    QgsFeature,
)
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtCore import Qt, QTimer
from qgis.PyQt.QtWidgets import (
    QPushButton,
    QHBoxLayout,
    QDialog,
    QVBoxLayout,
    QLabel,
    QComboBox,
)
from . import lines, workflow, support


def controls(plugin, dialog, form, box, root, name):
    row = QHBoxLayout()

    def start(edit):
        from .forms import selected

        try:
            folder = workflow.validate(root.text()) if root.text() else None
            if not folder:
                raise ValueError(_t("先に作業ルートを指定してください。"))
            rings = lines.region(selected(box)) if edit else []
            if len(rings) > 1:
                raise ValueError(
                    _t("穴付き外周はQGIS標準編集をご利用ください。")
                )
            tool = Capture(plugin, dialog, box, folder, name, rings)
            plugin.drawing = tool
            dialog.done(77)
            tool.canvas().setMapTool(tool)
            tool.show_panel()
        except Exception as e:
            support.warn(dialog, e)

    for text, fn in [
        (_t("地図で描く"), lambda: start(False)),
        (_t("頂点編集（別名）"), lambda: start(True)),
        (_t("解除"), lambda: box.setCurrentIndex(0)),
    ]:
        b = QPushButton(text)
        b.clicked.connect(fn)
        row.addWidget(b)
    form.addRow(name, row)
    return [row.itemAt(i).widget() for i in range(row.count())]


class Capture(QgsMapTool):
    def __init__(
        self, plugin, dialog, box, folder, name, rings, callback=None
    ):
        c = plugin.iface.mapCanvas()
        super().__init__(c)
        self.plugin, self.dialog, self.box, self.folder, self.name = (
            plugin,
            dialog,
            box,
            folder,
            name,
        )
        self.previous = c.mapTool()
        self.crs = c.mapSettings().destinationCrs()
        if not self.crs.isValid():
            raise ValueError(_t("地図CRSが不明です。"))
        from qgis.core import QgsCoordinateReferenceSystem

        self.tx = QgsCoordinateTransform(
            QgsCoordinateReferenceSystem("EPSG:4326"),
            self.crs,
            QgsProject.instance(),
        )
        self.points = (
            [self.tx.transform(QgsPointXY(x, y)) for y, x in rings[0]]
            if rings
            else []
        )
        self.callback = callback
        self.edit = bool(rings)
        self.pick = None
        self.history = []
        self.future = []
        self.press = None
        self.pan = None
        self.panel = QDialog(c.window(), Qt.WindowType.Tool)
        self.panel.setWindowTitle("BathyAssist ｜ " + name)
        form = QVBoxLayout(self.panel)
        self.style = QComboBox()
        self.style.addItems([
            _t("BathyAssist：右で追加・選択、左ドラッグで移動"),
            _t("標準：左で追加・選択、右で確定、中ドラッグで移動"),
        ])
        form.addWidget(self.style)
        from qgis.PyQt.QtCore import QSettings

        self.style.setCurrentIndex(
            int(QSettings().value("bathyassist/mapStyle", 0))
        )
        self.style.currentIndexChanged.connect(
            lambda i: QSettings().setValue("bathyassist/mapStyle", i)
        )
        self.mode = QComboBox()
        self.mode.addItems(
            [_t("描画"), _t("頂点選択 → 移動先"), _t("頂点削除")]
            + ([] if callback else [_t("最近辺に挿入")])
        )
        self.mode.setCurrentIndex(int(self.edit))
        form.addWidget(self.mode)
        self.status = QLabel()
        form.addWidget(self.status)
        form.addWidget(
            QLabel(
                _t(
                    "Enter 確定\u3000Esc 取消\u3000Ctrl+Z 戻す\u3000Ctrl+Y"
                    " やり直す"
                )
            )
        )
        row = QHBoxLayout()
        form.addLayout(row)
        for title, fn in [
            (_t("戻す"), self.undo),
            (_t("やり直す"), self.redo),
            (_t("全消去"), self.clear),
            (_t("取消"), self.stop),
            (_t("確定"), self.finish),
        ]:
            btn = QPushButton(title)
            btn.setAutoDefault(False)
            btn.clicked.connect(lambda _, f=fn: f())
            row.addWidget(btn)
            if title == _t("確定"):
                self.ok = btn
        self.panel.rejected.connect(self.stop)
        self.panel.keyPressEvent = self.keyPressEvent
        self.mode.currentIndexChanged.connect(self.reset_pick)
        self.geom = (
            Qgis.GeometryType.Line
            if callback
            else Qgis.GeometryType.Polygon
        )
        self.band = QgsRubberBand(c, self.geom)
        self.band.setColor(QColor(0, 145, 190, 95))
        self.band.setWidth(3)
        self.vertices = QgsRubberBand(c, Qgis.GeometryType.Point)
        self.vertices.setColor(QColor("#114880"))
        self.vertices.setIconSize(8)
        self.refresh()

    def show_panel(self):
        self.panel.show()
        self.canvas().setFocus()

    def reset_pick(self, *a):
        self.pick = None
        self.refresh()

    def valid(self):
        if self.callback:
            return (
                len(self.points) == 2 and self.points[0] != self.points[1]
            )
        if len(self.points) < 3:
            return False
        if len({(p.x(), p.y()) for p in self.points}) != len(self.points):
            return False
        g = QgsGeometry.fromPolygonXY([self.points + [self.points[0]]])
        return g.isGeosValid() and g.area() > 0

    def refresh(self):
        if not self.points:
            self.pick = None
            if self.mode.currentIndex():
                self.mode.setCurrentIndex(0)
        valid = self.valid()
        self.ok.setEnabled(valid)
        bad = len(self.points) >= (2 if self.callback else 3) and not valid
        self.status.setText(
            _t("頂点 {0}\u3000").format(len(self.points))
            + (
                _t("移動先を指定")
                if self.pick is not None
                else (
                    _t("確定可能")
                    if valid
                    else (
                        _t("自己交差・重複・面積を確認")
                        if bad
                        else _t("頂点不足")
                    )
                )
            )
        )
        self.band.reset(self.geom)
        self.band.setColor(
            QColor(210, 40, 35, 150) if bad else QColor(0, 145, 190, 145)
        )
        self.vertices.reset(Qgis.GeometryType.Point)
        for p in self.points:
            self.band.addPoint(p)
            self.vertices.addPoint(p)
        if valid and not self.callback:
            try:
                from .engine.core import to_xy
                from qgis.core import QgsCoordinateReferenceSystem

                tr = QgsCoordinateTransform(
                    self.crs,
                    QgsCoordinateReferenceSystem("EPSG:4326"),
                    QgsProject.instance(),
                )
                ll = [
                    [p.y(), p.x()] for p in map(tr.transform, self.points)
                ]
                xy = to_xy(ll, ll[0]).tolist()
                area = (
                    abs(
                        sum(
                            x * v - y * u
                            for (x, y), (u, v) in zip(xy, xy[1:] + xy[:1])
                        )
                    )
                    / 2
                )
                self.status.setText(
                    self.status.text()
                    + _t(" ／ 外形概算 {0} m²（支持面積とは別）").format(
                        format(area, ".1f")
                    )
                )
            except Exception:
                self.status.setText(
                    self.status.text() + _t(" ／ 面積未評価")
                )

    def checkpoint(self):
        self.history.append(self.points.copy())
        self.history = self.history[-100:]
        self.future.clear()

    def undo(self):
        if self.history:
            self.future.append(self.points.copy())
            self.points = self.history.pop()
        self.reset_pick()

    def redo(self):
        if self.future:
            self.history.append(self.points.copy())
            self.points = self.future.pop()
        self.reset_pick()

    def clear(self):
        self.checkpoint()
        self.points = []
        self.mode.setCurrentIndex(0)
        self.reset_pick()

    def keyPressEvent(self, e):
        k = e.key()
        if k == Qt.Key.Key_Escape:
            self.stop()
        elif k in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.finish()
        elif k == Qt.Key.Key_Backspace:
            self.undo()
        elif e.modifiers() & Qt.KeyboardModifier.ControlModifier:
            if k == Qt.Key.Key_Z:
                self.undo()
            elif k == Qt.Key.Key_Y:
                self.redo()

    def finish(self):
        if not self.valid():
            self.refresh()
            return
        try:
            if self.canvas().mapSettings().destinationCrs() != self.crs:
                raise ValueError(
                    _t("地図CRS変更。取消後に再開してください。")
                )
            if self.callback:
                self.callback(self.points, self.crs)
            else:
                self.save()
        except Exception as e:
            support.warn(self.panel, e)
            return
        self.stop()

    def canvasPressEvent(self, e):
        self.press = e.pos()
        self.pan = (
            e.button()
            if e.button()
            == (
                Qt.MouseButton.MiddleButton
                if self.style.currentIndex()
                else Qt.MouseButton.LeftButton
            )
            else None
        )

    def canvasMoveEvent(self, e):
        if self.pan and e.buttons() & self.pan:
            self.canvas().panAction(e)

    def canvasReleaseEvent(self, e):
        try:
            if self.pan:
                self.pan = None
                self.canvas().panActionEnd(e.pos())
                return
            standard = self.style.currentIndex()
            if (
                self.press is not None
                and (self.press - e.pos()).manhattanLength() > 4
            ):
                return
            if standard and e.button() == Qt.MouseButton.RightButton:
                self.finish()
                return
            if e.button() != (
                Qt.MouseButton.LeftButton
                if standard
                else Qt.MouseButton.RightButton
            ):
                return
            p = e.snapPoint()
            mode = self.mode.currentIndex()
            if mode and not self.points:
                self.mode.setCurrentIndex(0)
                mode = 0
            if mode:
                i = min(
                    range(len(self.points)),
                    key=lambda j: self.points[j].distance(p),
                )
                if mode == 1 and self.pick is None:
                    self.pick = i
                    self.refresh()
                    return
            if mode == 0 and self.callback and len(self.points) >= 2:
                return
            self.checkpoint()
            if mode == 0:
                self.points.append(p)
            elif mode == 1:
                self.points[self.pick] = p
            elif mode == 2:
                self.points.pop(i)
            else:
                g = QgsGeometry.fromPolylineXY(
                    self.points + [self.points[0]]
                )
                self.points.insert(g.closestSegmentWithContext(p)[2], p)
            self.reset_pick()
        except Exception as e:
            support.warn(self.panel, e)
        finally:
            self.press = None

    def save(self):
        if len(self.points) < 3:
            raise ValueError(_t("3頂点以上が必要です。"))
        g = QgsGeometry.fromPolygonXY([self.points + [self.points[0]]])
        if not g.isGeosValid() or g.area() <= 0:
            raise ValueError(_t("自己交差・面積を確認し修正してください。"))
        v = QgsVectorLayer("Polygon?field=id:integer", self.name, "memory")
        v.setCrs(self.crs)
        f = QgsFeature(v.fields())
        f.setGeometry(g)
        f.setAttributes([1])
        if not v.dataProvider().addFeature(f):
            raise IOError()
        p = self.folder / ("boundary_" + uuid.uuid4().hex + ".gpkg")
        opt = QgsVectorFileWriter.SaveVectorOptions()
        opt.driverName = "GPKG"
        import tempfile

        with tempfile.TemporaryDirectory(dir=self.folder) as temp:
            tmp = Path(temp) / p.name
            err = QgsVectorFileWriter.writeAsVectorFormatV3(
                v, str(tmp), QgsProject.instance().transformContext(), opt
            )
            if err[0] != QgsVectorFileWriter.WriterError.NoError:
                raise IOError(str(err))
            tmp.rename(p)
        map_layer = QgsVectorLayer(
            str(p), self.name + " " + p.stem[-5:], "ogr"
        )
        if not map_layer.isValid():
            p.unlink()
            raise IOError()
        map_layer.setCustomProperty("bathyassist/kind", "outer")
        overlay.style_boundary(map_layer, self.name == _t("除外"))
        overlay.add(map_layer)
        map_layer.selectAll()
        self.box.addItem(map_layer.name(), map_layer.id())
        self.box.setCurrentIndex(self.box.count() - 1)

    def deactivate(self):
        super().deactivate()
        if self.plugin.drawing is self:
            QTimer.singleShot(0, self.stop)

    def stop(self, resume=True):
        if self.plugin.drawing is not self:
            return
        self.plugin.drawing = None
        self.panel.hide()
        self.panel.deleteLater()
        c = self.canvas()
        c.scene().removeItem(self.band)
        c.scene().removeItem(self.vertices)
        if c.mapTool() == self:
            if self.previous:
                c.setMapTool(self.previous)
            else:
                c.unsetMapTool(self)
        if resume and self.plugin.alive:
            if self.callback:
                self.dialog.show()
            else:
                self.dialog.open()
        else:
            self.dialog.reject()
