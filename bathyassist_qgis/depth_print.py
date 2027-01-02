"""A4 preview for one raw or corrected survey. \
Runs only on the QGIS GUI thread."""

from pathlib import Path
import math
import tempfile

from qgis.core import (
    QgsProject,
    QgsPrintLayout,
    QgsLayoutExporter,
    QgsLayoutItemMap,
    QgsLayoutPoint,
    QgsLayoutSize,
    QgsRasterLayer,
)
from qgis.PyQt.QtGui import QColor
from .i18n import bi
from .presentation import label
from .map_stack import in_panel_order


class LayoutRegistrationError(ValueError):
    """Both print files were committed before layout registration failed."""


def background_layer(layer_id, opacity, credit):
    """Resolve only a raster already in the project. Do not persist its URI."""
    layer = QgsProject.instance().mapLayer(layer_id)
    if (
        not isinstance(layer, QgsRasterLayer)
        or not layer.isValid()
        or not layer.crs().isValid()
        or not 1 <= opacity <= 100
    ):
        raise ValueError(
            bi(
                "有効な背景ラスターと不透明度を確認してください。",
                "Check the background raster and opacity.",
            )
        )
    # QGIS evaluates expressions inside layout labels.
    if (
        not credit.strip()
        or len(credit) > 110
        or "[%" in credit
        or "<" in credit
        or ">" in credit
        or any(ord(c) < 32 for c in credit)
    ):
        raise ValueError(
            bi(
                "出典を110字以内の通常の文字で指定してください（式は不可）。",
                "Use plain text for attribution (up to 110 characters).",
            )
        )
    return layer


def background_layers(ids, opacities, credit):
    """Validate the entire selection before creating or exporting frames."""
    if isinstance(ids, str):
        ids, opacities = (ids,), (opacities,)
    if (not ids or len(ids) != len(opacities) or len(set(ids)) != len(ids)):
        raise ValueError(bi(
            "背景ラスターを重複なく選択してください。",
            "Choose one or more distinct background rasters.",
        ))
    tree = QgsProject.instance().layerTreeRoot()
    result = []
    for key, opacity in in_panel_order(zip(ids, opacities)):
        if tree.findLayer(key) is None:
            raise ValueError(bi(
                "背景レイヤがありません。選び直してください。",
                "A background layer is missing. Select it again.",
            ))
        result.append((background_layer(key, opacity, credit), opacity))
    return result


def export(folder, meta, added, dpi=240, background=None):
    folder = Path(folder)
    dest = folder / "print"
    project = QgsProject.instance()
    raw = meta["field"] == "depth_raw_m"
    name = (
        (
            bi("未補正水深図 ", "Raw map ")
            if raw
            else bi("水深図 ", "Depth map ")
        )
        + meta["date"]
        + " · "
        + meta["id"]
    )
    if background:
        bases = background_layers(*background)
        name += bi(" · 背景あり", " · Basemap")
    if (
        (not background and dest.exists())
        or (background and not dest.is_dir())
        or dest.is_symlink()
        or project.layoutManager().layoutByName(name)
    ):
        raise ValueError(
            bi("同名の図があります。", "An output with this name exists.")
        )
    layers = [v for v, _ in added]
    raster = next(v for v in layers if isinstance(v, QgsRasterLayer))
    extent = raster.extent()
    wide = extent.width() >= extent.height()
    width, height = (297, 210) if wide else (210, 297)
    layout = QgsPrintLayout(project)
    layout.initializeDefaults()
    layout.setName(name)
    layout.pageCollection().pages()[0].setPageSize(
        QgsLayoutSize(width, height)
    )
    layout.renderContext().setDpi(dpi)

    def write(
        x, y, w, h, text="", size=9, color="#143451", bg=None, bold=False
    ):
        it = label(layout, x, y, w, h, text, size, bg=bg, bold=bold)
        fmt = it.textFormat()
        fmt.setColor(QColor(color))
        it.setTextFormat(fmt)
        return it

    title = bi("補正水深図", "Corrected water depth")
    if meta["lines"]:
        title = bi("等水深線図", "Depth contours")
    if raw:
        title = (
            bi("等水深線図（未補正）", "Raw contours")
            if meta["lines"]
            else bi("水深図（未補正）", "Raw depth")
        )
    write(10, 6, width - 85, 11, title + "    " + meta["date"], 17, bold=True)
    write(
        width - 66,
        8,
        56,
        7,
        "BathyAssist   /   " + meta["plugin_version"],
        10,
        "#157777",
        bold=True,
    )
    write(10, 18, width - 20, 0.65, bg="#147579")
    extent.scale(1.04)

    def map_frame(stack):
        frame = QgsLayoutItemMap(layout)
        layout.addLayoutItem(frame)
        frame.attemptMove(QgsLayoutPoint(10, 23))
        frame.attemptResize(QgsLayoutSize(width - 20, height - 90))
        frame.setCrs(raster.crs())
        frame.setLayers(stack)
        frame.setKeepLayerSet(True)
        frame.storeCurrentLayerStyles()
        frame.setKeepLayerStyles(True)
        frame.zoomToExtent(extent)
        frame.setBackgroundEnabled(False)
        return frame

    backdrops = []
    if background:
        from qgis.core import QgsCoordinateTransform

        # Transform the small survey rectangle, not the global tile extent.
        for base, opacity in reversed(bases):
            to_base = QgsCoordinateTransform(
                raster.crs(), base.crs(), project.transformContext()
            )
            rect = to_base.transformBoundingBox(extent)
            if not base.extent().intersects(rect):
                raise ValueError(
                    bi("背景が測量範囲外です。", "Basemap outside survey.")
                )
            backdrop = map_frame([base])
            backdrop.setItemOpacity(opacity / 100)
            backdrops.append(backdrop)
    view = map_frame(layers)
    if not background:
        view.setBackgroundEnabled(True)
        view.setBackgroundColor(QColor("#f3f6f8"))
    y = height - 64
    write(
        10,
        y,
        108,
        7,
        bi("生水深 (m)   下向き正", "Raw depth (m)   Positive down")
        if raw
        else bi("補正水深 (m)   下向き正", "Depth (m)   Positive down"),
        10,
        bold=True,
    )
    # A scale based on the visible map width in projected metres,
    # at original page size.
    target = view.extent().width() * 39 / (width - 20)
    base = 10 ** math.floor(math.log10(target))
    length = max(t * base for t in (1, 2, 5) if t * base <= target)
    bar = length / view.extent().width() * (width - 20)
    write(width - 63, y, 50, 6, bi("上が格子北", "Grid north up"), 8)
    write(width - 63, y + 9, bar, 1, bg="#173c56")
    for dx in [0, bar]:
        write(width - 63 + dx, y + 7, 0.4, 3, bg="#173c56")
    write(width - 63, y + 10, 52, 7, f"{length:g} m", 8)

    stops = (
        raster.renderer().shader().rasterShaderFunction().colorRampItemList()
    )
    for i in range(80):
        t = (len(stops) - 1) * i / 79
        a = int(t)
        b = min(len(stops) - 1, a + 1)
        rgb = [
            round(
                stops[a].color.getRgb()[k] * (1 - t + a)
                + stops[b].color.getRgb()[k] * (t - a)
            )
            for k in range(3)
        ]
        write(10 + i * 1.5, y + 8, 1.53, 4, bg=QColor(*rgb).name())
    for i in range(5):
        v = stops[0].value + (stops[-1].value - stops[0].value) * i / 4
        write(10 + i * 29, y + 12, 25, 6, format(v, ".5g"), 8)

    h = meta["settings"]["h"]
    step = meta["interval"]
    description = bi("線形TIN   格子 ", "Linear TIN   Cell ") + f"{h:g} m"
    if meta["lines"]:
        description += bi("     等水深線 ", "     Interval ") + f"{step:g} m"
        description += bi("     太線 ", "     Bold ") + f"{5 * step:g} m"
    write(10, y + 20, width - 20, 7, description, 10, bold=True)
    ref = (
        bi("基準水位", "Reference level")
        if meta["reference_field"] == "reference_level_m"
        else bi("基準水面標高", "Reference elevation")
    )
    reference = (
        bi("水位補正なし", "Uncorrected")
        if raw
        else ref + f" {meta['reference']:.6g} m"
    )
    desc = (
        reference
        + "     "
        + bi("採用座標 ", "Locations ")
        + f"{meta['counts']['used']:,}"
    )
    desc += (
        bi("     最大辺長 ", "     Max edge ")
        + f"{meta['settings']['edge']:g} m"
    )
    write(10, y + 28, width - 20, 6, desc)
    flag = (
        bi("外周指定あり", "Outline applied")
        if meta["outer"]
        else bi("外周未指定・岸の位置は要確認", "No outline. Verify banks.")
    )
    write(
        10,
        y + 35,
        width - 20,
        6,
        flag
        + (
            bi(
                "    背景地図は位置の参考用。格子間隔は測量精度を示しません。",
                "    Basemap for context only. Cell size is not accuracy.",
            )
            if background
            else bi(
                "    灰色は補間対象外。格子間隔は測量精度を示しません。",
                "    Grey indicates no data. "
                "Cell size does not indicate accuracy.",
            )
        ),
        8,
        "#845017",
    )
    if background:
        credit = bi("背景地図出典　", "Basemap: ") + background[2]
        for i in range(0, len(credit), 60):
            write(
                10,
                y + 41 + 4.5 * (i // 60),
                width - 20,
                4.5,
                credit[i: i + 60],
                7,
            )
        y += 6
    write(10, y + 45, width - 20, 0.3, bg="#93afb9")
    write(
        10,
        y + 47,
        width - 20,
        6,
        bi(
            "確認用  /  作図条件は depth_map.json に記録",
            "Review copy  /  Settings in depth_map.json",
        )
        + "      ID   "
        + meta["id"],
        8,
        "#426478",
    )
    exp = QgsLayoutExporter(layout)
    pdf = exp.PdfExportSettings()
    pdf.dpi = dpi
    pdf.exportMetadata = False
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        stage = Path(tmp) / "print"
        stage.mkdir()
        stem = "depth_basemap" if background else "depth"
        png = stage / (stem + ".png")
        document = stage / (stem + ".pdf")
        image = exp.renderPageToImage(0, dpi=dpi)
        if (
            any(m.renderingErrors() for m in backdrops)
            or view.renderingErrors()
            or not image.save(str(png))
            or exp.exportToPdf(str(document), pdf)
            != QgsLayoutExporter.ExportResult.Success
            or any(m.renderingErrors() for m in backdrops)
            or view.renderingErrors()
        ):
            raise OSError(
                bi(
                    "印刷用の図を保存できません。",
                    "Cannot save the print files.",
                )
            )
        if not background:
            stage.rename(dest)
        else:
            placed = []
            try:
                for file in (png, document):
                    target = dest / file.name
                    if target.exists() or target.is_symlink():
                        raise FileExistsError(target.name)
                    file.rename(target)
                    placed.append(target)
            except OSError:
                for file in placed:
                    file.unlink()
                raise
    try:
        registered = project.layoutManager().addLayout(layout)
    except RuntimeError as exc:
        raise LayoutRegistrationError() from exc
    if not registered:
        raise LayoutRegistrationError(
            bi(
                "PDF・PNGは保存済みです。レイアウトを登録できません。",
                "Saved PDF and PNG. Could not add the layout.",
            )
        )
    return layout
