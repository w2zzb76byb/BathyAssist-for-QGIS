"""Read-only EN preview. Never changes the project's map canvas, extent
or style."""

import math

import numpy as np
from qgis.core import (
    Qgis,
    QgsApplication,
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsCsException,
    QgsFeatureRequest,
    QgsMapRendererParallelJob,
    QgsMapSettings,
    QgsProject,
    QgsRasterLayer,
    QgsRectangle,
    QgsVectorLayer,
)
from qgis.PyQt.QtCore import Qt, QPointF, QRectF, QTimer, pyqtSignal
from qgis.PyQt.QtGui import QColor, QImage, QPainter, QPen, QPolygonF
from qgis.PyQt.QtWidgets import QWidget

from .i18n import bi
from .plan_audit import classify

PALETTE = ("#2253ad", "#d14900", "#7337a8", "#006b4d", "#a8276e")
LIMIT = 25000
NO_PEN = Qt.PenStyle.NoPen


def project_layers():
    (
        "Collect IDs only. Selected layers may be removed during a modal "
        "dialog."
    )
    seen = set()
    for node in QgsProject.instance().layerTreeRoot().findLayers():
        layer = node.layer()
        if (
            layer is not None
            and layer.isValid()
            and layer.isSpatial()
            and layer.crs().isValid()
            and layer.id() not in seen
        ):
            seen.add(layer.id())
            if isinstance(layer, (QgsVectorLayer, QgsRasterLayer)) or (
                layer.type() == Qgis.LayerType.VectorTile
            ):
                yield layer


def is_point(layer):
    return (
        isinstance(layer, QgsVectorLayer)
        and layer.geometryType() == Qgis.GeometryType.Point
        and layer.providerType() in ("memory", "ogr")
    )


def local_crs(origin):
    # PROJ ellipsoidal orthographic coordinates equal WGS84 ECEF tangent EN.
    # Check the match so an incompatible PROJ never draws a displaced layer.
    from .engine import surface

    if origin is None:
        return None
    try:
        lat, lon = map(float, origin)
        crs = QgsCoordinateReferenceSystem.fromProj(
            f"+proj=ortho +lat_0={lat:.14f} +lon_0={lon:.14f} "
            "+datum=WGS84 +units=m +no_defs +type=crs"
        )
        if not crs.isValid():
            return None
        ct = QgsCoordinateTransform(
            QgsCoordinateReferenceSystem("EPSG:4326"),
            crs,
            QgsProject.instance(),
        )
        refs = np.array([[0.0, 0.0], [2000.0, 1000.0], [-50.0, 100.0]])
        ll = surface.geographic(refs, origin)
        for (y, x), (e, n) in zip(ll, refs):
            p = ct.transform(float(x), float(y))
            if not math.hypot(p.x() - e, p.y() - n) < 0.001:
                return None
        return crs
    except (RuntimeError, ValueError, QgsCsException):
        return None


def event_point(event):
    # Qt5: localPos (mouse) or posF (wheel). Qt6: position.
    if hasattr(event, "position"):
        xy = event.position()
    elif hasattr(event, "localPos"):
        xy = event.localPos()
    else:
        xy = event.posF()
    return np.array([xy.x(), xy.y()])


class Sketch(QWidget):
    status = pyqtSignal(str)

    def __init__(self, origin=None):
        super().__init__()
        self.setObjectName("planCanvas")
        self.setMinimumSize(225, 205)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setMouseTracking(True)
        self.crs = local_crs(origin)
        self.items = []
        self.dimensions = self.lengths = True
        self.bands = self.sources = self.baseline = self.planned = True
        self.selected = -1
        self.show_points = True
        self.by_band = False
        self.preview_gap = 3.0
        self.extensions = True
        self.point_keys = []
        self.points = []
        self.base_key = None
        self.pending = []
        self.composite = None
        self.opacity = 0.65
        self.image = self.job = self.cache = None
        self.center = np.zeros(2)
        self.scale = 1.0
        self.auto = True
        self.drag = None
        self.info = ""
        self.map_info = ""
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.render_layers)
        QgsProject.instance().layersWillBeRemoved.connect(self.removing)
        self.dims_drawn = []

    def backgrounds(self):
        if isinstance(self.base_key, str):
            return [(self.base_key, 100)]
        return self.base_key or ()

    def removing(self, keys):
        if any(k in keys for k, _ in self.backgrounds()) or any(
            k in keys for k, _ in self.point_keys
        ):
            self.points = []
            self.cache = None
            self.schedule()

    def cancel(self):
        self.timer.stop()
        self.pending.clear()
        self.composite = None
        job, self.job = self.job, None
        if job is not None:
            job.cancelWithoutBlocking()

    def hideEvent(self, event):
        self.cancel()
        self.drag = None
        super().hideEvent(event)

    def showEvent(self, event):
        super().showEvent(event)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.schedule()

    def set_rows(self, rows):
        self.items = rows
        self.selected = -1
        if rows:
            self.fit_all()
        else:
            self.schedule()

    def size_xy(self):
        return np.array([self.width(), self.height()], dtype=float)

    def fit_all(self):
        if not self.items:
            return
        vertices = []
        for r in self.items:
            ab = np.asarray(r["ab"])
            normal = np.array([-r["axis"][1], r["axis"][0]])
            side = normal * (r["half_m"] or 0.0)
            vertices.extend((ab - side, ab + side, r["baseline_ab"]))
            vertices.extend(t["ab"] for t in r["inputs"])
        pts = np.array(vertices).reshape(-1, 2)
        self.center = (pts.min(0) + pts.max(0)) / 2
        usable = np.maximum(self.size_xy() - [142, 136], [75, 60])
        self.scale = float(
            min(usable / np.maximum(0.01, np.ptp(pts, axis=0)))
        )
        self.auto = True
        self.schedule()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.auto:
            self.fit_all()
        else:
            self.schedule()

    def factor(self):
        return np.array([self.scale, -self.scale])

    def world(self, pos):
        return self.center + (pos - self.size_xy() / 2) / self.factor()

    def screen(self, xy):
        return (
            self.size_xy() / 2
            + (np.asarray(xy) - self.center) * self.factor()
        )

    def wheelEvent(self, event):
        dy = event.angleDelta().y() or event.pixelDelta().y()
        if self.items and dy:
            point = event_point(event)
            anchor = self.world(point)
            self.scale = float(
                np.clip(
                    self.scale * 1.25 ** np.clip(dy / 120.0, -5.0, 5.0),
                    0.0001,
                    1e5,
                )
            )
            self.center += anchor - self.world(point)
            self.auto = False
            self.schedule()
        event.accept()

    def mousePressEvent(self, event):
        if event.button() in (
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.MiddleButton,
        ):
            self.drag = (event_point(event), self.center.copy())
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.drag is not None:
            start, center = self.drag
            self.center = (
                center - (event_point(event) - start) / self.factor()
            )
            self.auto = False
            self.schedule()
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self.drag is not None:
            self.drag = None
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            self.schedule()
        else:
            super().mouseReleaseEvent(event)

    def describe(self):
        self.status.emit(
            "  ·  ".join(filter(None, [self.info, self.map_info]))
        )

    def schedule(self, *_):
        self.cancel()
        if (
            not self.items
            or not self.base_key
            or self.opacity <= 0
            or (self.cache and self.cache[0] != self.base_key)
        ):
            self.cache = None
        self.image = None
        self.info = self.map_info = ""
        if not self.show_points or not self.items:
            self.points = []
        self.describe()
        self.update()
        if self.items and self.isVisible() and self.drag is None:
            self.timer.start(130)

    def extent(self):
        x, y = self.center
        w, h = self.size_xy() / (2 * self.scale)
        return QgsRectangle(x - w, y - h, x + w, y + h)

    def read_points(self, rect):
        project = QgsProject.instance()
        n = 0
        warnings = []
        for key, color in self.point_keys:
            layer = project.mapLayer(key)
            if not layer or not layer.isValid() or not is_point(layer):
                warnings.append(bi("測点レイヤなし", "Points unavailable"))
                continue
            try:
                req = QgsFeatureRequest()
                req.setDestinationCrs(self.crs, project.transformContext())
                req.setFilterRect(rect)
                req.setNoAttributes()
                req.setLimit(LIMIT + 1)
                coords = []
                for feature in layer.getFeatures(req):
                    geom = feature.geometry()
                    for v in geom.vertices():
                        if rect.contains(v.x(), v.y()):
                            coords.append((v.x(), v.y()))
                        if len(coords) > LIMIT:
                            break
                    if len(coords) > LIMIT:
                        break
                if len(coords) > LIMIT:
                    warnings.append(
                        bi(
                            "一部省略・拡大してください",
                            "Subset only, zoom in",
                        )
                    )
                if coords:
                    self.points.append((color, np.array(coords[:LIMIT])))
                    n += min(len(coords), LIMIT)
            except (RuntimeError, QgsCsException, ValueError):
                warnings.append(bi("測点の描画不可", "Point read failed"))
        self.info = (
            bi("表示測点 ", "Points ")
            + str(n)
            + "  "
            + " ".join(dict.fromkeys(warnings))
        ).strip()

    def render_layers(self):
        self.points = []
        self.info = self.map_info = ""
        rect = self.extent()
        if not self.items or not self.isVisible():
            return
        if self.crs is None:
            self.info = bi(
                "座標変換不可・模式図のみ", "No local CRS; sketch only"
            )
        else:
            if self.show_points and self.point_keys:
                self.read_points(rect)
            if self.base_key and self.opacity > 0:
                self.render_map(rect)
        if self.job is None and self.image is None:
            self.cache = None
        self.describe()
        self.update()

    def render_map(self, rect):
        project = QgsProject.instance()
        failed = bi("背景を描画できません", "Cannot render background")
        try:
            queue = []
            for key, percent in self.backgrounds():
                layer = project.mapLayer(key)
                if layer is None or not layer.isValid():
                    self.map_info = failed
                    return
                transform = QgsCoordinateTransform(
                    self.crs, layer.crs(), project
                )
                if not transform.transformBoundingBox(rect).intersects(
                    layer.extent()
                ):
                    self.map_info = bi("背景の範囲外", "Outside map extent")
                    return
                settings = QgsMapSettings()
                settings.setTransformContext(project.transformContext())
                settings.setDestinationCrs(self.crs)
                settings.setLayers([layer])
                settings.setBackgroundColor(QColor(0, 0, 0, 0))
                settings.setOutputSize(self.size())
                settings.setExtent(rect)
                settings.setFlag(Qgis.MapSettingsFlag.DrawSelection, False)
                if not settings.hasValidSettings():
                    self.map_info = failed
                    return
                queue.append((settings, percent))
            self.pending = queue
            self.composite = None
            self.render_next()
        except (RuntimeError, ValueError, QgsCsException):
            self.map_info = failed

    def render_next(self):
        # Draw back to front without changing project styles or opacity.
        settings, self.layer_percent = self.pending.pop()
        job = QgsMapRendererParallelJob(settings)
        job.setParent(QgsApplication.instance())
        job.finished.connect(self.map_finished)
        job.finished.connect(job.deleteLater)
        self.job = job
        self.map_info = bi("背景を描画中…", "Rendering…")
        job.start()

    def map_finished(self):
        job = self.sender()
        if self.job is None or job is not self.job:
            return
        self.job = None
        image = job.renderedImage()
        try:
            if job.errors() or image.isNull():
                raise ValueError("render failed")
            if self.composite is None:
                self.composite = QImage(
                    image.size(), QImage.Format.Format_ARGB32_Premultiplied
                )
                self.composite.fill(0)
            if self.composite.isNull():
                raise ValueError("cannot allocate preview")
            painter = QPainter(self.composite)
            try:
                painter.setOpacity(self.layer_percent / 100.0)
                painter.drawImage(0, 0, image)
            finally:
                painter.end()
            if self.pending:
                self.render_next()
                return
            self.image = self.composite
            self.cache = (self.base_key, self.extent(), self.image)
            self.map_info = ""
        except (RuntimeError, ValueError, QgsCsException):
            self.cache = None
            self.pending.clear()
            self.map_info = bi("背景読込エラー", "Map failed")
        self.composite = None
        self.describe()
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        try:
            p.fillRect(self.rect(), QColor("#f3f7fa"))
            if not self.items:
                p.setPen(QColor("#51677c"))
                p.drawText(
                    self.rect(),
                    Qt.AlignmentFlag.AlignCenter,
                    bi("比較を更新してください", "Recalculate to preview"),
                )
                return
            if self.cache is not None:
                # Keep the last image anchored in metres during a pan/zoom.
                _, box, image = self.cache
                pos = self.screen([box.xMinimum(), box.yMaximum()])
                w = box.width() * self.scale
                h = box.height() * self.scale
                p.setOpacity(self.opacity)
                p.drawImage(QRectF(*pos, w, h), image)
                p.setOpacity(1.0)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            self.draw(p)
        finally:
            p.end()

    def draw(self, p):
        from .fonts import label_font

        face = label_font(9)
        face.setPixelSize(12)
        p.setFont(face)
        self.dims_drawn = []
        self.occupied = [
            QRectF(8, 8, 39, 23),
            QRectF(8, self.height() - 32, 160, 26),
        ]
        lines = [self.screen(r["ab"]) for r in self.items]
        if self.planned and self.bands:
            p.setPen(NO_PEN)
            for i, (r, (a, b)) in enumerate(zip(self.items, lines)):
                n = np.array([r["axis"][1], r["axis"][0]])
                offset = n * (r["half_m"] or 0) * self.scale
                p.setBrush(
                    QColor(22, 151, 168, 42 if i != self.selected else 85)
                )
                p.drawPolygon(
                    QPolygonF(
                        [
                            QPointF(*pt)
                            for pt in [
                                a - offset,
                                a + offset,
                                b + offset,
                                b - offset,
                            ]
                        ]
                    )
                )
        if self.show_points:
            for color, coords in self.points:
                if self.by_band and self.items[0]["half_m"] is not None:
                    if self.selected in range(len(lines)):
                        painted = [self.items[self.selected]]
                    else:
                        painted = self.items
                    kinds = np.zeros(len(coords), dtype=np.uint8)
                    for row in painted:
                        k, _ = classify(row, coords, self.preview_gap)
                        np.maximum(kinds, k, out=kinds)
                    for kind, ink in enumerate(
                        ("#78828d", "#ba5400", "#203cc1")
                    ):
                        self.dots(p, coords[kinds == kind], ink)
                else:
                    self.dots(p, coords, color)
        for i, (r, (a, b)) in enumerate(zip(self.items, lines)):
            if self.sources:
                p.setPen(QPen(QColor("#788497"), 1.25))
                for t in r["inputs"]:
                    p.drawLine(
                        *(QPointF(*pt) for pt in self.screen(t["ab"]))
                    )
            if self.baseline:
                p.setPen(QPen(QColor("#d25c10"), 4.0, Qt.PenStyle.DashLine))
                p.drawLine(
                    *(QPointF(*pt) for pt in self.screen(r["baseline_ab"]))
                )
            if self.planned:
                p.setPen(QPen(QColor("#006778"), 2.1))
                p.drawLine(QPointF(*a), QPointF(*b))
                p.setBrush(QColor("#006778"))
                p.setPen(QPen(QColor("#ffffff"), 1.0))
                p.drawEllipse(QPointF(*a), 4.0, 4.0)
        if self.selected in range(len(lines)):
            i = self.selected
            a, b = (
                lines[i]
                if self.planned
                else self.screen(self.items[i]["baseline_ab"])
            )
            if self.planned or self.baseline:
                for color, width in (("#ffffff", 7.0), ("#bc146a", 4.0)):
                    p.setPen(QPen(QColor(color), width))
                    p.drawLine(QPointF(*a), QPointF(*b))
                p.setBrush(QColor("#bc146a"))
                p.setPen(QPen(QColor("white"), 1.5))
                p.drawEllipse(QPointF(*a), 5.0, 5.0)
        if self.planned and self.extensions:
            for r, (a, b) in zip(self.items, lines):
                lo, hi = r["common_stations_m"]
                for x, y in ((0.0, lo), (hi, r["length_m"])):
                    x, y = max(0.0, x), min(r["length_m"], y)
                    if y - x <= 1e-6:
                        continue
                    unit = (b - a) / r["length_m"]
                    for color, width, style in (
                        ("white", 4.5, Qt.PenStyle.SolidLine),
                        ("#c5252e", 3.0, Qt.PenStyle.DashLine),
                    ):
                        p.setPen(QPen(QColor(color), width, style))
                        p.drawLine(
                            QPointF(*(a + x * unit)),
                            QPointF(*(a + y * unit)),
                        )
        # Reserve labels and map furniture first. Try the opposite side when
        # dimension text would collide or leave the view.
        if self.planned or self.baseline:
            for i in sorted(
                range(len(lines)), key=lambda x: x != self.selected
            ):
                r = self.items[i]
                end = (
                    lines[i][1]
                    if self.planned
                    else self.screen(r["baseline_ab"])[1]
                )
                self.tag(p, end, str(r["group"])[:14], self.selected == i)
        if self.planned and self.dimensions and self.items[0]["parallel"]:
            u = np.asarray(self.items[0]["axis"]) * [1, -1]
            points = np.array([a for a, b in lines])
            station = min(points @ u) - 26.0
            ends = points + np.outer(station - points @ u, u)
            for i, r in enumerate(self.items[1:]):
                for delta in (0.0, 22.0, 44.0):
                    if self.dimension(
                        p,
                        points[i: i + 2],
                        ends[i: i + 2] - delta * u,
                        r["gap_after_m"],
                        "gap",
                    ):
                        break
        if self.planned and self.lengths:
            for r, ab in zip(self.items, lines):
                n = np.array([r["axis"][1], r["axis"][0]])
                extra = (
                    min(55.0, self.scale * (r["half_m"] or 0))
                    if self.bands
                    else 0
                )
                for shift in (
                    21 + extra,
                    -21 - extra,
                    43 + extra,
                    -43 - extra,
                    21,
                    -21,
                ):
                    if self.dimension(
                        p, ab, ab + shift * n, r["length_m"], "length"
                    ):
                        break
        self.furniture(p)

    def dots(self, p, coords, color):
        if not len(coords):
            return
        dots = QPolygonF([QPointF(*q) for q in self.screen(coords)])
        for pen, size in (("#ffffff", 5.0), (color, 3.4)):
            marker = QPen(QColor(pen), size)
            marker.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(marker)
            p.drawPoints(dots)

    def dimension(self, p, points, ends, value, kind):
        if not value or value <= 0:
            return
        a, b = ends
        length = np.linalg.norm(b - a)
        label = f"{value:.3f} m"
        face = p.font()
        for pixels in (12, 11, 10):
            face.setPixelSize(pixels)
            from qgis.PyQt.QtGui import QFontMetricsF
            metrics = QFontMetricsF(face, p.device())
            width = metrics.horizontalAdvance(label) + 8.0
            height = metrics.height() + 4.0
            if length >= width + 12:
                break
        if length < width + 12 or not np.all(
            (ends > 3) & (ends < self.size_xy() - 3)
        ):
            return
        v = (b - a) / length
        cross = np.array([-v[1], v[0]])
        center = (a + b) / 2
        box = QRectF(-width / 2, -height / 2, width, height)
        angle = float((np.degrees(np.arctan2(v[1], v[0])) + 90) % 180 - 90)
        p.save()
        p.translate(QPointF(*center))
        p.rotate(angle)
        bounds = p.transform().mapRect(box)
        p.restore()
        if not QRectF(self.rect()).contains(bounds) or any(
            bounds.intersects(q) for q in self.occupied
        ):
            return
        self.occupied.append(bounds)
        self.dims_drawn.append((kind, label))
        p.save()
        p.setFont(face)
        p.setPen(QPen(QColor("#708699"), 1.0, Qt.PenStyle.DotLine))
        for start, end in zip(points, ends):
            p.drawLine(QPointF(*start), QPointF(*end))
        ink = QColor("#294663" if kind == "gap" else "#005760")
        p.setPen(QPen(ink, 1.25))
        p.setBrush(ink)
        p.drawLine(QPointF(*a), QPointF(*b))
        for end, d in [(a, v), (b, -v)]:
            p.drawPolygon(
                QPolygonF(
                    [
                        QPointF(*end),
                        QPointF(*(end + 7 * d + 3 * cross)),
                        QPointF(*(end + 7 * d - 3 * cross)),
                    ]
                )
            )
        p.translate(QPointF(*center))
        p.rotate(angle)
        p.setPen(NO_PEN)
        p.setBrush(QColor("#e1ebf4" if kind == "gap" else "#d4efec"))
        p.drawRoundedRect(box, 4.0, 4.0)
        p.setPen(ink)
        p.drawText(box, Qt.AlignmentFlag.AlignCenter, label)
        p.restore()
        return True

    def tag(self, p, at, text, highlight):
        if np.any(at < -2) or np.any(at > self.size_xy() + 2):
            return
        width = p.fontMetrics().horizontalAdvance(text) + 12
        height = p.fontMetrics().height() + 4
        for dx, dy in (
            (6, -height),
            (6, 4),
            (-width - 5, -height),
            (-width - 5, 4),
        ):
            rect = QRectF(at[0] + dx, at[1] + dy, width, height)
            if QRectF(self.rect()).contains(rect) and not any(
                rect.intersects(q) for q in self.occupied
            ):
                self.occupied.append(rect)
                p.setPen(NO_PEN)
                p.setBrush(QColor("#bc146a" if highlight else "#006778"))
                p.drawRoundedRect(rect, 4.0, 4.0)
                p.setPen(QColor("white"))
                p.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)
                break

    def furniture(self, p):
        p.setPen(NO_PEN)
        p.setBrush(QColor(255, 255, 255, 215))
        p.drawRoundedRect(QRectF(8, 8, 39, 23), 4.0, 4.0)
        p.setPen(QColor("#284557"))
        p.drawText(
            QRectF(8, 8, 39, 23), Qt.AlignmentFlag.AlignCenter, "N ↑"
        )
        target = 84.0 / self.scale
        unit = 10.0 ** math.floor(math.log10(target))
        length = max(
            x * unit
            for x in (1.0, 2.0, 5.0)
            if x * unit <= target * (1 + 1.0e-12)
        )
        w = length * self.scale
        y = self.height() - 13.0
        p.setPen(NO_PEN)
        p.drawRoundedRect(QRectF(8, y - 19, w + 76, 26), 4.0, 4.0)
        p.setPen(QPen(QColor("#284557"), 1.6))
        p.drawLine(QPointF(15, y), QPointF(15 + w, y))
        for x in (15, 15 + w):
            p.drawLine(QPointF(x, y), QPointF(x, y - 6))
        p.drawText(QPointF(22 + w, y), f"{length:g} m")
