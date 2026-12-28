from .fonts import label_font
from math import floor, log10, isclose, isfinite

from . import survey_time as st
from .i18n import bi, tr as _t, stored_status
from qgis.core import (
    QgsProject,
    QgsVectorLayer,
    QgsFillSymbol,
    QgsGraduatedSymbolRenderer,
    QgsRendererRange,
    QgsCategorizedSymbolRenderer,
    QgsRendererCategory,
    QgsPrintLayout,
    QgsLayoutItemMap,
    QgsLayoutItemScaleBar,
    Qgis,
    QgsLayoutItemLabel,
    QgsTextFormat,
    QgsLayoutPoint,
    QgsLayoutSize,
    QgsLayoutExporter,
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
)
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QColor
from .support_classes import CLASSES
from .boundary_audit import _shown

BED = [
    "#123458",
    "#165382",
    "#167698",
    "#1998a3",
    "#55b8ac",
    "#9cd2b0",
    "#dce8b4",
    "#ffdf98",
    "#e8aa68",
]
CHANGE = [
    "#174583",
    "#307bc1",
    "#73afe0",
    "#bfdff2",
    "#f9faf9",
    "#fcd1bf",
    "#f58e70",
    "#dd453a",
    "#9c192b",
]
SUPPORT = [color for _, color, _ in CLASSES]
SUP_LABEL = [label for _, _, label in CLASSES]


def fill(color):
    return QgsFillSymbol.createSimple({"color": color, "outline_style": "no"})


def styled(path, field, title, limits, colors):
    layer = QgsVectorLayer(str(path) + "|layername=cells", title, "ogr")
    if not layer.isValid():
        raise ValueError(_t("GeoPackageを開けません。"))
    if field == "support":
        renderer = QgsCategorizedSymbolRenderer(
            field,
            [
                QgsRendererCategory(i - 1, fill(c), SUP_LABEL[i])
                for i, c in enumerate(colors)
            ],
        )
    else:
        lo, hi = limits
        if lo == hi:
            lo -= 0.001
            hi += 0.001
        edges = [
            lo + (hi - lo) * i / len(colors) for i in range(len(colors))
        ] + [hi]
        ranges = [
            QgsRendererRange(a, b, fill(c), f"{a:.4g} – {b:.4g}")
            for a, b, c in zip(edges, edges[1:], colors)
        ]
        renderer = QgsGraduatedSymbolRenderer(field, ranges)
    layer.setRenderer(renderer)
    layer.setReadOnly(True)
    return layer


def label(layout, x, y, w, h, text, size=9, bg=None, bold=False):
    item = QgsLayoutItemLabel(layout)
    item.setText(text)
    font = label_font(size)
    font.setBold(bold)
    fmt = QgsTextFormat()
    fmt.setFont(font)
    fmt.setSize(size)
    item.setTextFormat(fmt)
    if bg:
        item.setBackgroundEnabled(True)
        item.setBackgroundColor(QColor(bg))
    layout.addLayoutItem(item)
    item.attemptMove(QgsLayoutPoint(x, y))
    item.attemptResize(QgsLayoutSize(w, h))
    return item


def _scale_steps(metres_per_mm):
    """Try readable metric intervals near 47 mm of printed length."""
    target = 47 * metres_per_mm
    order = floor(log10(target))
    choices = [
        (count, value * 10 ** exponent)
        for exponent in (order - 2, order - 1, order)
        for value in (1, 2, 2.5, 5)
        for count in (2, 3, 4)
    ]
    return sorted(choices, key=lambda p: (abs(p[0] * p[1] - target), p[0]))


def common_scale(layout, frames):
    """Link to the baseline map even when cloning reverses item order."""
    first = layout.itemById("four-map-0")
    if (
        len(frames) != 4 or first is None or first not in frames
        or len({m.id() for m in frames}) != 4
        or not first.crs().isValid()
        or first.crs().mapUnits() != Qgis.DistanceUnit.Meters
        or not isfinite(first.scale()) or first.scale() <= 0
        or any(
            m.crs() != first.crs()
            or not isclose(m.scale(), first.scale(), rel_tol=1e-8)
            for m in frames
        )
    ):
        raise ValueError(bi(
            "4図の座標系と縮尺を確認してください。",
            "Check the coordinate system and scale of all four maps.",
        ))
    for key in ("four-scale", "four-scale-title"):
        old = layout.itemById(key)
        if old is not None:
            layout.removeLayoutItem(old)

    bar = QgsLayoutItemScaleBar(layout)
    layout.addLayoutItem(bar)
    bar.setId("four-scale")
    bar.setStyle("Single Box")
    bar.setLinkedMap(first)
    bar.setUnits(Qgis.DistanceUnit.Meters)
    bar.setUnitLabel("m")
    bar.setMapUnitsPerScaleBarUnit(1)
    bar.setNumberOfSegmentsLeft(0)
    bar.setHeight(2.4)
    bar.setBoxContentSpace(.15)
    bar.setLabelBarSpace(.5)
    fmt = QgsTextFormat()
    fmt.setFont(label_font(9))
    fmt.setSize(9)
    bar.setTextFormat(fmt)
    # Fit the native item including labels above the basemap footer.
    if bar.minimumSize().height() > 8.4:
        fmt.setSize(8)
        bar.setTextFormat(fmt)
    ratio = first.extent().width() / first.sizeWithUnits().width()
    for count, segment in _scale_steps(ratio):
        bar.setNumberOfSegments(count)
        bar.setUnitsPerSegment(segment)
        if bar.minimumSize().width() <= 64:
            break
    bar.attemptResize(bar.minimumSize())
    width = bar.sizeWithUnits().width()
    bar.attemptMove(QgsLayoutPoint(288 - width, 188.5))
    title = label(
        layout, 224, 184, 64, 4.5,
        bi("縮尺（4図共通）", "Scale for all four maps"), 8, bold=True,
    )
    for size in (7.5, 7, 6.5):
        if title.sizeForText().width() <= title.rect().width():
            break
        text_format = title.textFormat()
        text_format.setSize(size)
        title.setTextFormat(text_format)
    title.setId("four-scale-title")
    title.setHAlign(Qt.AlignmentFlag.AlignHCenter)
    title.setVAlign(Qt.AlignmentFlag.AlignVCenter)
    return bar


def render(
    folder,
    meta,
    *,
    register_only=False,
    path=None,
    existing=None,
    output=None,
    dpi=160,
    stacks=None,
):
    project = QgsProject.instance()
    folder = folder / "area"
    path = path or folder / "grid.gpkg"
    name = folder.parent.name
    dates = st.labels(meta.get("survey_times", meta["inputs"]))
    if output:
        folder = output
        dates_label = " → ".join(dates)
        base = (
            (
                _t("派生 ")
                if stored_status(meta["status"]).startswith(_t("派生"))
                else ""
            )
            + _t("河床変動 ")
            + dates_label
            + f" (±{meta['settings']['epsilon']:g} m)"
        )
        name = base
        number = 1
        while project.layoutManager().layoutByName(name) is not None:
            number += 1
            name = f"{base} ({number})"
    limit = meta["limit"] or 0
    title = _t("比較元  ") if len(dates) == 2 else _t("河床標高 (m) ")
    specs = [("before_m", title + dates[0], meta["range"], BED)]
    if len(dates) == 2:
        specs.extend(
            [
                ("after_m", _t("比較先  ") + dates[1], meta["range"], BED),
                (
                    "delta_m",
                    _t("河床変動\u3000比較先 − 比較元"),
                    [-limit, limit],
                    CHANGE,
                ),
                ("support", _t("補間の支持区分"), None, SUPPORT),
            ]
        )
    layers = existing or [styled(path, *s) for s in specs]
    group = None if existing else project.layerTreeRoot().insertGroup(0, name)
    try:
        for i, layer in enumerate([] if existing else layers):
            project.addMapLayer(layer, False)
            group.addLayer(layer).setItemVisibilityChecked(
                i == (2 if len(layers) > 1 else 0)
            )
        if register_only or len(layers) == 1:
            return layers, None
        layout = QgsPrintLayout(project)
        layout.initializeDefaults()
        layout.setName(name)
        layout.renderContext().setDpi(dpi)
        summary = meta["selected_summary"]
        settings = meta["settings"]
        label(
            layout,
            8,
            2,
            280,
            9,
            _t("河床変動  /  ")
            + dates[0]
            + "  →  "
            + dates[1]
            + "     "
            + stored_status(meta["status"]),
            10 if len(" → ".join(dates)) > 30 else 13,
            bold=True,
        )
        style = meta.get("style05", {})
        colors_note = (
            _t("青＝堆積\u3000赤＝侵食")
            if style.get("reverse")
            else _t("赤＝堆積\u3000青＝侵食")
        )
        label(
            layout,
            8,
            11,
            282,
            6,
            _t(
                "河床標高 m\u3000{0}\u3000{1}\u3000格子 {2} m\u3000積算閾値"
                " ±{3} m\u3000色は閾値適用前\u3000{4}"
            ).format(
                meta["datum"],
                settings["method"],
                settings["h"],
                settings["epsilon"],
                colors_note,
            ),
        )
        lat, lon = meta["origin"]
        crs = QgsCoordinateReferenceSystem(
            "EPSG:"
            + str(
                (32600 if lat >= 0 else 32700)
                + min(60, int((lon + 180) // 6) + 1)
            )
        )
        extent = QgsCoordinateTransform(
            layers[0].crs(), crs, project
        ).transformBoundingBox(layers[0].extent())
        extent.scale(1.035)
        frames = []
        for i, (layer, (_, title, rng, colors)) in enumerate(
            zip(layers, specs)
        ):
            x = 8 + 143 * (i % 2)
            y = 19 + 85 * (i // 2)
            label(layout, x, y, 137, 6, title, 10, bold=True)
            m = QgsLayoutItemMap(layout)
            layout.addLayoutItem(m)
            frames.append(m)
            m.setId("four-support" if i == 3 else f"four-map-{i}")
            m.attemptMove(QgsLayoutPoint(x, y + 7))
            m.attemptResize(QgsLayoutSize(137, 65))
            m.setCrs(crs)
            m.setLayers(stacks[i] if stacks else [layer])
            m.setKeepLayerSet(True)
            m.storeCurrentLayerStyles()
            m.setKeepLayerStyles(True)
            m.zoomToExtent(extent)
            m.setFrameEnabled(True)
            if rng:
                if style:
                    stops = (
                        layer.renderer()
                        .shader()
                        .rasterShaderFunction()
                        .colorRampItemList()
                    )
                    colors = [stop.color.name() for stop in stops]
                    if style["continuous"]:
                        import numpy as np

                        colors = [
                            QColor(
                                *[
                                    round(
                                        np.interp(
                                            t,
                                            range(len(colors)),
                                            [
                                                QColor(col).getRgb()[ch]
                                                for col in colors
                                            ],
                                        )
                                    )
                                    for ch in range(3)
                                ]
                            ).name()
                            for t in np.linspace(0, len(colors) - 1, 72)
                        ]
                    label(
                        layout,
                        x + 32,
                        y + 77,
                        98,
                        6,
                        (
                            _t("連続色")
                            if style["continuous"]
                            else str(len(colors)) + _t("階級")
                        )
                        + _t("\u3000範囲外は端色\u3000")
                        + str(style["opacity"])
                        + "%",
                        8,
                    )
                width = 72 / len(colors)
                for j, c in enumerate(colors):
                    label(
                        layout,
                        x + 32 + width * j,
                        y + 74,
                        width,
                        3,
                        "",
                        bg=c,
                    )
                label(layout, x + 1, y + 72, 31, 7, f"{rng[0]:.4f} m", 8)
                label(layout, x + 107, y + 72, 30, 7, f"{rng[1]:.4f} m", 8)
                if i == 2 and not style:
                    label(
                        layout,
                        x + 65,
                        y + 77,
                        28,
                        5,
                        "0 m" if limit else _t("共通支持なし"),
                        7,
                    )
            else:
                for j, c in enumerate(colors):
                    swatch = label(layout, x + 27 * j, y + 75, 5, 4, "", bg=c)
                    if j == 0:
                        swatch.setFrameEnabled(True)
                        swatch.setId("four-outside-swatch")
                    caption = label(
                        layout,
                        x + 27 * j + 6,
                        y + 73,
                        21,
                        7,
                        SUP_LABEL[j],
                        8,
                    )
                    if j == 0:
                        caption.setId("four-outside-caption")
        common_scale(layout, frames)
        desc = (
            _t("比較不能（共通支持なし）")
            if summary["net_m3"] is None
            else "   ".join(
                f"{t} {(summary[k] if summary[k] != 0 else 0.):+.3f} m³"
                for t, k in [
                    (_t("堆積"), "deposit_m3"),
                    (_t("侵食"), "erosion_m3"),
                    (_t("差引"), "net_m3"),
                ]
            )
        )
        totals = label(
            layout,
            8,
            189,
            214,
            7.5,
            desc
            + _t("    共通支持 {0} m²").format(
                format(summary["common_m2"], ".3f")
            ),
            11,
            bold=True,
        )
        totals.setId("four-summary")
        for size in (10, 9, 8, 7):
            if totals.sizeForText().width() <= 213:
                break
            fmt = totals.textFormat()
            fmt.setSize(size)
            totals.setTextFormat(fmt)
        audit = meta.get("boundary_audit", {})
        desc = (
            _t("北が上 ｜ ")
            + crs.authid()
            + _t(
                " ｜ 局所EN・セル中心判定、採用セルは全体を積算 ｜"
                " 白抜きは未支持・領域外"
            )
        )
        if "counted_outside_m2" in audit:
            desc += _t(" ｜ 外周外・除外域を含む分 {0} m²").format(
                format(_shown(audit["counted_outside_m2"]), ".5g")
            )
            desc += (
                _t(" ｜ 境界方向統一")
                if audit.get("edge_policy") == "ccw"
                else _t(" ｜ 従来判定")
            )
        label(layout, 8, 199, 284, 7, desc, 8).setId("four-notes")
        exporter = QgsLayoutExporter(layout)
        ok = QgsLayoutExporter.ExportResult.Success
        pdf = exporter.PdfExportSettings()
        pdf.exportMetadata = False
        if (
            not exporter.renderPageToImage(0, dpi=dpi).save(
                str(folder / "four.png")
            )
            or exporter.exportToPdf(str(folder / "four.pdf"), pdf) != ok
        ):
            raise IOError(_t("図の書出に失敗しました。"))
        if not project.layoutManager().addLayout(layout):
            raise ValueError(_t("レイアウト名が重複しています。"))
        return layers, layout
    except Exception:
        if group is not None:
            project.removeMapLayers([map_layer.id() for map_layer in layers])
            project.layerTreeRoot().removeChildNode(group)
        raise


def profile_charts(folder, meta, source=None):
    """Render supported consecutive samples, leaving gaps blank."""
    import csv
    from itertools import groupby
    from qgis.PyQt.QtGui import QImage, QPainter, QPen
    from qgis.PyQt.QtCore import QPointF, Qt

    labels = []
    with (source or folder / "sections.csv").open(
        encoding="utf-8-sig"
    ) as stream:
        for index, (uid, records) in enumerate(
            groupby(csv.DictReader(stream), lambda r: r["id"]), 1
        ):
            rows = list(records)
            image = QImage(1600, 680, QImage.Format.Format_RGB32)
            image.fill(QColor("white"))
            painter = QPainter(image)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            font = label_font(10)
            font.setPixelSize(24)
            painter.setFont(font)
            painter.drawText(
                90,
                47,
                _t("{0}\u3000河床標高 (m)  ｜  {1}\u3000{2}").format(
                    uid,
                    stored_status(meta["status"]),
                    meta["settings"]["method"],
                ),
            )
            fields = ["before_m", "after_m"]
            heights = [float(r[k]) for r in rows for k in fields if r[k]]
            if heights:
                lo = min(heights) - 0.05
                hi = max(heights) + 0.05
                span = float(rows[-1]["distance_m"])
                for j in range(6):
                    y = 560 - 88 * j
                    painter.setPen(QColor("#dce2e8"))
                    painter.drawLine(150, y, 1530, y)
                    painter.setPen(QColor("#213246"))
                    painter.drawText(10, y + 8, f"{lo+(hi-lo)*j/5:.3f}")
                    painter.drawText(135 + 276 * j, 600, f"{span*j/5:.2f}")
                for j, k in enumerate(fields):
                    painter.setPen(
                        QPen(
                            QColor(["#1262a3", "#bc4325"][j]),
                            4,
                            (
                                Qt.PenStyle.DashLine
                                if j
                                else Qt.PenStyle.SolidLine
                            ),
                        )
                    )
                    painter.drawText(
                        150 + 500 * j,
                        94,
                        (_t("比較先（破線）") if j else _t("比較元（実線）"))
                        + " "
                        + st.labels(meta.get("survey_times", meta["inputs"]))[
                            j
                        ],
                    )
                    prev = None
                    for r in rows:
                        if not r[k]:
                            prev = None
                            continue
                        pt = QPointF(
                            150 + 1380 * float(r["distance_m"]) / span,
                            560 - 440 * (float(r[k]) - lo) / (hi - lo),
                        )
                        if prev is not None:
                            painter.drawLine(prev, pt)
                        painter.drawPoint(pt)
                        prev = pt
                painter.setPen(QColor("#213246"))
                painter.drawText(
                    160,
                    650,
                    _t(
                        "A から B への距離"
                        " (m)　｜　縦横別縮尺　｜　空白は未支持　｜　各標本位置で面を評価"
                    ),
                )
            else:
                painter.drawText(150, 300, _t("支持された標本がありません"))
            painter.end()
            if not image.save(str(folder / f"profile_{index:03}.png")):
                raise IOError(_t("横断図の保存に失敗しました。"))
            labels.append(uid)
    return labels
