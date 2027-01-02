"""Progressive project-layer picker. Only store project IDs, never URIs."""

from qgis.core import QgsProject
from qgis.PyQt.QtCore import Qt, pyqtSignal
from qgis.PyQt.QtWidgets import (
    QComboBox, QFrame, QHBoxLayout, QScrollArea, QSpinBox, QVBoxLayout,
    QWidget,
)

from .i18n import bi


def in_panel_order(values):
    """Top first, including explicitly selected unchecked layers."""
    tree = QgsProject.instance().layerTreeRoot()
    positions = {}
    for i, node in enumerate(tree.findLayers()):
        positions.setdefault(node.layerId(), i)
    # Keep a removed layer's ID. Never silently export a partial stack.
    return tuple(sorted(
        values, key=lambda x: positions.get(x[0], len(positions))
    ))


class Picker(QScrollArea):
    """Keep one spare row, and compact the chosen ones in panel order."""

    selectionChanged = pyqtSignal()
    opacityChanged = pyqtSignal()

    def __init__(self, layers, *, preview=False):
        super().__init__()
        self.preview = preview
        self.prefix = "planBackground" if preview else "basemap"
        self.names = {}
        for layer in layers:
            name = layer.name()
            if preview or name in self.names.values():
                name += "  [" + layer.id()[-5:] + "]"
            self.names.setdefault(layer.id(), name)
        self.rows = []
        self.custom_opacity = {}
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        content = QWidget()
        self.column = QVBoxLayout(content)
        self.column.setContentsMargins(0, 0, 0, 0)
        self.column.setSpacing(4)
        self.setWidget(content)
        self._refresh()

    def _add(self):
        row = QWidget()
        cell = QHBoxLayout(row)
        cell.setContentsMargins(0, 0, 0, 0)
        combo = QComboBox()
        combo.setMinimumContentsLength(10)
        combo.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        key = self.prefix + (str(len(self.rows) + 1) if self.rows else "")
        combo.setObjectName(key)
        cell.addWidget(combo, 1)
        alpha = QSpinBox()
        alpha.setObjectName(key + "Opacity")
        alpha.setRange(1, 100)
        alpha.setSuffix(" %")
        alpha.setToolTip(bi("このレイヤの不透明度", "Opacity of this layer"))
        alpha.setAccessibleName(alpha.toolTip())
        cell.addWidget(alpha)
        self.column.addWidget(row)
        self.rows.append((combo, alpha))
        combo.currentIndexChanged.connect(self._refresh)

        def changed(value):
            if combo.currentData():
                self.custom_opacity[combo.currentData()] = value
                self.opacityChanged.emit()

        alpha.valueChanged.connect(changed)

    def values(self):
        return in_panel_order(
            (box.currentData(), alpha.value())
            for box, alpha in self.rows if box.currentData()
        )

    def _refresh(self, *_):
        selected = self.values()
        used = dict(selected)
        n = len(selected)
        count = max(1, n + int(n < len(self.names)))
        while len(self.rows) < count:
            self._add()
        while len(self.rows) > count:
            self.rows.pop()
            item = self.column.takeAt(len(self.rows)).widget()
            item.hide()
            item.deleteLater()
        for i, (combo, alpha) in enumerate(self.rows):
            current = selected[i][0] if i < n else None
            combo.blockSignals(True)
            alpha.blockSignals(True)
            combo.clear()
            if current:
                prompt = bi("このレイヤを外す", "Remove this layer")
            elif n:
                prompt = bi("＋ 背景を追加（任意）", "+ Add background (optional)")
            else:
                prompt = bi("レイヤを選択", "Choose a layer")
            combo.addItem(prompt, None)
            for key, name in self.names.items():
                if key not in used or key == current:
                    combo.addItem(name, key)
            combo.setCurrentIndex(combo.findData(current) if current else 0)
            # Fade the upper photos by default so the bottom is visible.
            # Explicit user settings always follow the layer, even if the
            # selection order changes or a removed layer is added again.
            default = 100 if self.preview and i >= n - 1 else 70
            alpha.setValue(self.custom_opacity.get(current, default))
            editable = (
                not self.preview or n > 1 or current in self.custom_opacity
            )
            alpha.setVisible(bool(current) and editable)
            alpha.blockSignals(False)
            combo.blockSignals(False)
        h = max(self.rows[0][0].sizeHint().height(),
                self.rows[0][1].sizeHint().height())
        step = h + self.column.spacing()
        self.widget().setMinimumHeight(step * count - self.column.spacing())
        self.setFixedHeight(step * min(count, 3))
        self.selectionChanged.emit()
