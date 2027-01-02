"""Opt-in project raster for print copies. Only run on the GUI thread."""

from pathlib import Path
from tempfile import TemporaryDirectory

from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtWidgets import (
    QCheckBox, QFormLayout, QLabel, QLineEdit, QWidget,
)
from qgis.core import (
    QgsCategorizedSymbolRenderer, QgsColorRampShader,
    QgsCoordinateTransform, QgsLayoutExporter, QgsLayoutItemMap,
    QgsLayoutPoint, QgsLayoutSize, QgsMapLayerStyle, QgsProject,
    QgsRasterLayer, QgsRectangle, QgsSingleBandPseudoColorRenderer,
)

from .depth_print import background_layers, LayoutRegistrationError
from .map_stack import Picker
from .i18n import bi
from .presentation import label, common_scale


class Options:
    """Share explicit layer selection and mandatory credit across maps."""

    def __init__(self, form, gate=None, *, paired=False):
        self.gate = gate
        self.check = QCheckBox(bi(
            "背景地図付きも保存", "Also save with basemap",
        ))
        if paired:
            form.addRow(gate, self.check)
        else:
            form.addRow(self.check)
        self.panel = QWidget()
        details = QFormLayout(self.panel)
        details.setContentsMargins(0, 0, 0, 0)
        tree = QgsProject.instance().layerTreeRoot()
        self.stack = Picker(
            layer for layer in (n.layer() for n in tree.findLayers())
            if isinstance(layer, QgsRasterLayer) and layer.isValid()
        )
        self.layers, self.opacity = self.stack.rows[0]
        details.addRow(bi("背景レイヤ・不透明度", "Layer and opacity"), self.stack)
        self.credit = QLineEdit()
        self.credit.setObjectName("basemap_credit")
        self.credit.setPlaceholderText(bi(
            "全背景の出典（必須・合計110字以内）", "Credit all layers (max 110 characters)",
        ))
        self.stack.selectionChanged.connect(self.credit.clear)
        details.addRow(bi("背景地図の出典", "Basemap credit"), self.credit)
        note = QLabel(bi(
            "上ほど手前。重ね順はQGISのレイヤパネルに従います。\n"
            "背景地図の利用・転載条件を確認してください。\n"
            "オンライン地図は描画時に通信する場合があります。",
            "Topmost first, as in the QGIS Layers panel.\n"
            "Check reuse and attribution terms.\n"
            "Online layers may request tiles when drawn.",
        ))
        note.setObjectName("basemap_notice")
        details.addRow(note)
        form.addRow(self.panel)
        if gate is not None:
            gate.toggled.connect(self.refresh)
        self.check.toggled.connect(self.refresh)
        self.refresh()

    def refresh(self):
        enabled = self.gate is None or self.gate.isChecked()
        self.check.setEnabled(enabled)
        self.panel.setVisible(enabled and self.check.isChecked())

    def value(self):
        if not self.check.isChecked() or not self.check.isEnabled():
            return None
        values = self.stack.values()
        if len(values) == 1:
            choice = (*values[0], self.credit.text().strip())
        else:
            choice = (tuple(k for k, _ in values),
                      tuple(v for _, v in values), self.credit.text().strip())
        background_layers(*choice)
        return choice

    def summary(self):
        return "\n".join(
            self.stack.names[k] + f"  {v}%" for k, v in self.stack.values()
        )


def _underlays(layout, front, layers):
    """Widen each foreground only once, regardless of the stack size."""
    src = QgsRectangle(front.extent())
    for base, _ in layers:
        if not base.extent().intersects(QgsCoordinateTransform(
            front.crs(), base.crs(), QgsProject.instance()
        ).transformBoundingBox(src)):
            raise ValueError("outside basemap")
    src.scale(1.20)
    front.zoomToExtent(src)
    front.setBackgroundEnabled(False)
    # Moving each new item to the bottom preserves top-to-bottom order.
    return [_underlay(layout, front, base, alpha) for base, alpha in layers]


def _underlay(layout, front, base, opacity):
    back = QgsLayoutItemMap(layout)
    layout.addLayoutItem(back)
    back.attemptMove(front.positionWithUnits())
    back.attemptResize(front.sizeWithUnits())
    back.setCrs(front.crs())
    back.setLayers([base])
    back.setKeepLayerSet(True)
    back.storeCurrentLayerStyles()
    back.setKeepLayerStyles(True)
    back.setBackgroundEnabled(False)
    back.setItemOpacity(opacity / 100.0)
    back.zoomToExtent(front.extent())
    layout.moveItemToBottom(back)
    return back


def _show_outside(layout):
    """Change only class -1 in the basemap copy's locked support style."""
    frame = layout.itemById("four-support")
    swatch = layout.itemById("four-outside-swatch")
    caption = layout.itemById("four-outside-caption")
    if not frame or not swatch or not caption:
        raise ValueError("missing support map or legend")
    # A grid overlay, if present, precedes the filled layer in this stack.
    layer = frame.layers()[-1]
    styles = frame.layerStyleOverrides()
    snapshot = QgsMapLayerStyle(styles[layer.id()])
    scratch = layer.clone()
    if not snapshot.isValid() or not scratch or not scratch.isValid():
        raise ValueError("invalid support style")
    snapshot.writeToLayer(scratch)
    renderer = scratch.renderer()
    if isinstance(renderer, QgsSingleBandPseudoColorRenderer):
        ramp = renderer.shader().rasterShaderFunction()
        items = ramp.colorRampItemList()
        if [item.value for item in items] != [-1, 0, 1, 2, 3]:
            raise ValueError("unexpected support codes")
        items[0] = QgsColorRampShader.ColorRampItem(
            -1, QColor(255, 255, 255, 0), items[0].label
        )
        ramp.setColorRampItemList(items)
    elif isinstance(renderer, QgsCategorizedSymbolRenderer):
        index = renderer.categoryIndexForValue(-1)
        if index < 0 or not renderer.updateCategoryRenderState(index, False):
            raise ValueError("missing outside class")
    else:
        raise ValueError("unexpected support renderer")
    style = QgsMapLayerStyle()
    style.readFromLayer(scratch)
    if not style.isValid():
        raise ValueError("could not save support style")
    styles[layer.id()] = style.xmlData()
    frame.setLayerStyleOverrides(styles)
    swatch.setBackgroundEnabled(False)
    swatch.setFrameEnabled(False)
    caption.attemptMove(QgsLayoutPoint(swatch.x(), caption.y()))
    caption.attemptResize(QgsLayoutSize(26, 7))
    caption.setText(bi("領域外は透明", "Outside = map"))


def _save(layout, frames, folder, stem, dpi):
    exporter = QgsLayoutExporter(layout)
    pdf = exporter.PdfExportSettings()
    pdf.dpi = dpi
    pdf.exportMetadata = False
    with TemporaryDirectory(dir=folder) as tmp:
        png = Path(tmp) / (stem + ".png")
        doc = Path(tmp) / (stem + ".pdf")
        image = exporter.renderPageToImage(0, dpi=dpi)
        if (
            any(m.renderingErrors() for m in frames)
            or not image.save(str(png))
            or exporter.exportToPdf(str(doc), pdf)
            != QgsLayoutExporter.ExportResult.Success
            or any(m.renderingErrors() for m in frames)
        ):
            raise OSError("basemap render failed")
        placed = []
        try:
            for item in (png, doc):
                target = folder / item.name
                # Exclusive creation protects existing files and symlinks.
                with target.open("xb") as stream:
                    placed.append(target)
                    stream.write(item.read_bytes())
        except Exception:
            for item in placed:
                item.unlink(missing_ok=True)
            raise


def export(original, folder, stem, choice):
    """Keep the standard layout and its files intact even on render failure."""
    if not stem or any(c in stem for c in ("/", "\\", ":")):
        raise ValueError("invalid map name")
    layers = background_layers(*choice)
    dpi = original.renderContext().dpi()
    layout = original.clone()
    layout.renderContext().setDpi(dpi)
    layout.setName(original.name() + bi("（背景地図付き）", " (basemap)"))
    fronts = [x for x in layout.items() if isinstance(x, QgsLayoutItemMap)]
    if len(fronts) != 4 or any(
        not m.keepLayerSet() or not m.layers() for m in fronts
    ):
        raise ValueError("invalid foreground")
    _show_outside(layout)
    backs = [b for m in fronts for b in _underlays(layout, m, layers)]
    common_scale(layout, fronts)
    note = layout.itemById("four-notes")
    note.setText(note.text().replace(
        bi("白抜きは未支持・領域外", "White outside or unsupported"),
        bi("背景地図は位置の参考", "Basemap for orientation"),
    ))
    note.attemptMove(QgsLayoutPoint(8, 197))
    label(
        layout, 8, 203, 282, 6,
        bi("背景地図出典　", "Basemap credit: ") + choice[2], 6,
    )
    _save(layout, fronts + backs, folder, stem + "_basemap", dpi)
    try:
        ok = QgsProject.instance().layoutManager().addLayout(layout)
    except RuntimeError as exc:
        raise LayoutRegistrationError() from exc
    if not ok:
        raise LayoutRegistrationError()
    return layout
