"""Post-processing of verified native grids. Project writes on the GUI
thread."""

from .i18n import tr as _t, stored_status
import math
from qgis.PyQt.QtWidgets import (
    QDialog,
    QFormLayout,
    QComboBox,
    QCheckBox,
    QPushButton,
    QLineEdit,
    QSpinBox,
    QMessageBox,
    QLabel,
)
from qgis.PyQt.QtGui import QColor
from qgis.core import (
    Qgis,
    QgsProject,
    QgsRasterLayer,
    QgsVectorLayer,
    QgsRasterShader,
    QgsColorRampShader,
    QgsSingleBandPseudoColorRenderer,
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsPointXY,
    QgsPalLayerSettings,
    QgsVectorLayerSimpleLabeling,
    QgsMarkerSymbol,
    QgsCategorizedSymbolRenderer,
    QgsRendererCategory,
)
from . import (
    layers as L,
    workflow as w,
    presentation as view,
    spatial,
    support,
)


def paint(layer, lo, hi, n, continuous, opacity, key, reverse=False):
    palette = view.CHANGE if key == "delta" else view.BED
    if key == "depth_m":
        palette = [
            "#ffffff",
            "#cce9fc",
            "#81c7ed",
            "#348cc8",
            "#11549b",
            "#072856",
        ]
    if reverse:
        palette = palette[::-1]
    shader = QgsRasterShader()
    r = QgsColorRampShader()
    enum = getattr(Qgis, "ShaderInterpolationMethod", QgsColorRampShader)
    if key == "support":
        from .support_classes import entries

        items = entries(layer.customProperty("bathyassist/single", False))
        lo, hi = items[0][0], items[-1][0]
        r.setColorRampType(enum.Exact)
    elif key.startswith("components"):
        r.setColorRampType(enum.Exact)
        count = int(layer.customProperty("bathyassist/count"))
        if count > 2048:
            layer.renderer().setOpacity(opacity / 100)
            return
        items = [
            (i, QColor.fromHsv((i * 137) % 360, 185, 208).name(), str(i))
            for i in range(1, count + 1)
        ]
    else:
        if key == "delta":
            hi = max(abs(hi), abs(lo), 1e-9)
            lo = -hi
        if lo == hi:
            lo -= 0.001
            hi += 0.001
        (
            r.setColorRampType(enum.Linear if continuous else enum.Discrete)
            if hasattr(enum, "Linear")
            else r.setColorRampType(
                enum.Interpolated if continuous else enum.Discrete
            )
        )
        items = []
        for j in range(n):
            t = j / (n - 1)
            end = lo + (hi - lo) * (t if continuous else (j + 1) / n)
            pos = t * (len(palette) - 1)
            a = int(pos)
            b = min(a + 1, len(palette) - 1)
            color = QColor(
                *[
                    round(
                        (1 - pos + a) * QColor(palette[a]).getRgb()[i]
                        + (pos - a) * QColor(palette[b]).getRgb()[i]
                    )
                    for i in range(3)
                ]
            )
            items.append(
                (
                    end
                    if continuous or j < n - 1
                    else 1.7976931348623157e308,
                    color.name(),
                    f"{end:.5g} m",
                )
            )
    r.setColorRampItemList(
        [
            QgsColorRampShader.ColorRampItem(v, QColor(c), name)
            for v, c, name in items
        ]
    )
    r.setClip(False)
    shader.setRasterShaderFunction(r)
    renderer = QgsSingleBandPseudoColorRenderer(
        layer.dataProvider(), 1, shader
    )
    renderer.setClassificationMin(float(lo))
    renderer.setClassificationMax(float(hi))
    renderer.setOpacity(opacity / 100)
    layer.setRenderer(renderer)
    layer.triggerRepaint()


def register(result, root, m, opts):
    from qgis.PyQt.QtCore import QUrl

    d, summary = result
    proj = QgsProject.instance()
    meta = m["area"]
    names = {
        "bed_0": _t("河床高 A"),
        "bed_1": _t("河床高 B"),
        "delta": _t("変動 先−元"),
        "height": _t("相対高"),
        "depth": _t("水深"),
        "depth_m": _t("水深") + " (m)",
        "support": _t("支持"),
        "components_A": _t("成分 A"),
        "components_B": _t("成分 B"),
        "components_common": _t("共通成分"),
    }
    prepared = []
    for f in sorted(d.glob("*.tif")):
        k = f.stem
        tag = (
            m["surveys"][int(k[-1])]["date"]
            if k.startswith("bed_")
            else m["tag"]
        )
        map_layer = QgsRasterLayer(str(f), tag + " " + names[k])
        if not map_layer.isValid() or not map_layer.crs().isValid():
            raise ValueError(_t("ラスタCRSを確認できません。"))
        tx = QgsCoordinateTransform(
            map_layer.crs(), QgsCoordinateReferenceSystem("EPSG:4326"), proj
        )
        p = tx.transform(QgsPointXY(0, 0))
        if (
            max(
                abs(p.y() - meta["origin"][0]),
                abs(p.x() - meta["origin"][1]),
            )
            > 1e-8
        ):
            raise ValueError(_t("QGISのCRS原点不一致。登録停止"))
        map_layer.setCustomProperty(
            "bathyassist/single", len(m["surveys"]) == 1
        )
        if k.startswith("components"):
            count = meta.get("components", [{}, {}, {}])[
                ["components_A", "components_B", "components_common"].index(
                    k
                )
            ].get("number")
            if count is None:
                from osgeo import gdal

                count = int(gdal.Open(str(f)).ReadAsArray().max())
            map_layer.setCustomProperty("bathyassist/count", count)
        limits = meta["range"]
        if k == "delta":
            limits = [-(meta["limit"] or 0.01), meta["limit"] or 0.01]
        if k in ("height", "depth"):
            limits = sorted(
                [
                    (v - meta["reference_m"]) * (1 if k == "height" else -1)
                    for v in limits
                ]
            )
        map_layer.setCustomProperty("bathyassist/run", m["run_id"])
        map_layer.setCustomProperty("bathyassist/raster", k)
        map_layer.setCustomProperty(
            "bathyassist/range", list(opts["limits"] or limits)
        )
        paint(
            map_layer,
            *(opts["limits"] or limits),
            9 if opts["continuous"] else opts["classes"],
            opts["continuous"],
            opts["opacity"],
            k,
            opts.get("reverse", False),
        )
        prepared.append(
            (
                map_layer,
                k == ("delta" if len(m["surveys"]) == 2 else "bed_0")
                and summary["kind"] == "bed"
                or k == summary["kind"]
                or k == "depth_m",
            )
        )
    line_path = d / (
        "isobaths.gpkg"
        if summary.get("field") in ("depth_ref_m", "depth_raw_m")
        else "contours.gpkg"
    )
    if line_path.exists():
        map_layer = QgsVectorLayer(
            str(line_path),
            m["surveys"][summary["index"]]["date"]
            + " "
            + {
                "bed": _t("等高線"),
                "height": _t("相対高等値線"),
                "depth": _t("等深線"),
            }[summary["kind"]]
            + " m",
            "ogr",
        )
        if not map_layer.isValid():
            raise IOError(_t("等値線読込失敗"))
        map_layer.renderer().symbol().setWidth(opts.get("width", 0.25))
        map_layer.renderer().symbol().setColor(
            QColor(opts.get("color", "#24517a"))
        )
        minor = map_layer.renderer().symbol().clone()
        major = minor.clone()
        major.setWidth(minor.width() * 1.9)
        map_layer.setRenderer(
            QgsCategorizedSymbolRenderer(
                "major",
                [
                    QgsRendererCategory(
                        0,
                        minor,
                        _t("補助線 {0} m").format(
                            format(summary["interval"], "g")
                        ),
                    ),
                    QgsRendererCategory(
                        1,
                        major,
                        _t("主曲線 {0} m").format(
                            format(summary["interval"] * 5, "g")
                        ),
                    ),
                ],
            )
        )
        if opts["labels"]:
            p = QgsPalLayerSettings()
            p.isExpression = True
            p.fieldName = label_expression(
                summary["interval"], summary.get("base", 0)
            )
            from qgis.core import QgsTextFormat, QgsTextBufferSettings
            from .fonts import label_font

            fmt = QgsTextFormat()
            fmt.setFont(label_font(9))
            p.setFormat(fmt)
            if summary.get("field") in ("depth_ref_m", "depth_raw_m"):
                # Avoid labels on tiny rings.
                # @map_scale converts 12 mm on paper to metres.
                p.fieldName = (
                    'CASE WHEN "major" = 1 AND '
                    "length($geometry) >= 0.012 * @map_scale THEN "
                    + p.fieldName
                    + " END"
                )
                fmt.setSize(8.5)
                fmt.setColor(QColor("#152f44"))
                halo = QgsTextBufferSettings()
                halo.setEnabled(True)
                halo.setColor(QColor("#ffffff"))
                halo.setSize(0.65)
                fmt.setBuffer(halo)
                p.setFormat(fmt)
            p.placement = Qgis.LabelPlacement.Line
            map_layer.setLabeling(QgsVectorLayerSimpleLabeling(p))
            map_layer.setLabelsEnabled(True)
        if summary.get("field") in ("depth_ref_m", "depth_raw_m"):
            prepared.insert(0, (map_layer, True))
        else:
            prepared.append((map_layer, True))
    for i in range(len(m["surveys"])):
        rel = "area/" + m["tag"] + f"_quality_{i}.csv"
        if rel not in m["files"]:
            continue
        url = (
            QUrl.fromLocalFile(str(w.resolve(root, m, rel))).toString()
            + "?delimiter=,&xField=lon&yField=lat&crs=EPSG:4326&encoding=UTF-8"
        )
        map_layer = QgsVectorLayer(
            url, _t("XY診断 ") + m["surveys"][i]["date"], "delimitedtext"
        )
        if not map_layer.isValid():
            raise IOError(_t("診断点読込失敗"))
        values = map_layer.uniqueValues(
            map_layer.fields().indexFromName("reason")
        )
        cats = [
            QgsRendererCategory(
                k,
                QgsMarkerSymbol.createSimple({"color": c, "size": "2"}),
                k,
            )
            for k, c in zip(
                [_t("孤立"), _t("外周外"), _t("除外域"), _t("補間候補")],
                ["red", "orange", "purple", "teal"],
            )
            if k in values
        ]
        map_layer.setRenderer(QgsCategorizedSymbolRenderer("reason", cats))
        prepared.append((map_layer, opts["points"]))
    group = proj.layerTreeRoot().insertGroup(
        0, m["tag"] + " GIS " + d.name[-5:]
    )
    added = []
    try:
        for map_layer, visible in prepared:
            if not proj.addMapLayer(map_layer, False):
                raise IOError(_t("等値線読込失敗"))
            added.append(map_layer.id())
            group.addLayer(map_layer).setItemVisibilityChecked(visible)
    except Exception:
        proj.removeMapLayers(added)
        proj.layerTreeRoot().removeChildNode(group)
        raise
    from .overlay import front

    front()
    return prepared


def dialog(plugin):
    from .forms import combo, selected, ask

    win = plugin.iface.mainWindow()
    d = QDialog(win)
    d.setWindowTitle(_t("06 ｜ 保存格子からGIS成果を作成"))
    from qgis.PyQt.QtCore import QTimer
    from qgis.PyQt.QtWidgets import QScrollArea, QVBoxLayout, QWidget
    from .basemap import Options

    column = QVBoxLayout(d)
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    content = QWidget()
    form = QFormLayout(content)
    scroll.setWidget(content)
    column.addWidget(scroll)
    d.resize(850, 690)
    box = combo("bed", plugin.last.get("bed"))
    form.addRow(_t("河床標高のレイヤ（比較時は対象日を指定）"), box)
    info = QLabel()
    info.setWordWrap(True)
    form.addRow(info)

    def field(label, v=""):
        b = QLineEdit(v)
        form.addRow(label, b)
        return b

    def flag(title, on=False):
        b = QCheckBox(title)
        b.setChecked(on)
        form.addRow(b)
        return b

    ids = field(_t("除外する単日／共通成分ID（カンマ）"))

    def selected_ids():
        try:
            values = component_ids(selected(box))
            ids.setText(",".join(map(str, values)))
        except Exception as e:
            support.warn(d, e)

    use = QPushButton(_t("指定河床面の選択セルから除外IDを取得"))
    use.clicked.connect(selected_ids)
    form.addRow(use)

    def update():
        ids.clear()
        info.clear()
        panels.setEnabled(False)
        try:
            if not selected(box):
                panels.setChecked(False)
                return
            root, m, i = L.binding(selected(box))
            panels.setEnabled(len(m["surveys"]) == 2)
            if not panels.isEnabled():
                panels.setChecked(False)
            comps = m["area"].get("components", [])
            if comps:
                sizes = comps[-1]["cells"]
                h = m["area"]["settings"]["h"]
                info.setText(
                    _t("4近傍 {0}成分。IDと面積 m²（先頭10件） ").format(
                        len(sizes)
                    )
                    + ", ".join(
                        f"{j + 1}: {v * h * h:.3f}"
                        for j, v in enumerate(sizes[:10])
                    )
                )
        except Exception:
            panels.setChecked(False)
            info.setText(_t("リンクを確認してください。"))

    form.addRow(
        QLabel(
            _t(
                "除外は派生結果のみ。空欄で元の全成分を復元。元の図表は変更しません。"
            )
        )
    )
    kind = QComboBox()
    kind.addItems(
        [
            _t("河床標高 m"),
            _t("相対高 m（河床−参照水面）"),
            _t("水深 m（参照水面−河床）"),
        ]
    )
    form.addRow(_t("表示・等値線"), kind)
    line = flag(_t("等値線を作成"))
    step = field(_t("間隔 m"), "0.1")
    base = field(_t("基準 m"), "0")
    labels = flag(_t("等値線ラベル"))
    width = field(_t("線幅 mm"), "0.25")
    color = field(_t("線色"), "#24517a")
    continuous = flag(_t("連続色（OFFで階級色）"), True)
    classes = QSpinBox()
    classes.setRange(2, 100)
    classes.setValue(9)
    classes.setEnabled(False)
    continuous.toggled.connect(classes.setDisabled)
    form.addRow(_t("色の段階数"), classes)
    reverse = flag(_t("連続量の配色を反転"))
    low = field(_t("色下限 m（空欄は自動）"))
    high = field(_t("色上限 m（差分は0対称）"))
    opacity = QSpinBox()
    opacity.setRange(0, 100)
    opacity.setValue(100)
    form.addRow(_t("不透明度 %"), opacity)
    grid = flag(_t("派生4分割図の格子線"))
    grid.setEnabled(False)
    points = flag(_t("診断点を表示（重複XYは1点）"))
    panels = flag(_t("派生4分割図も作成（2日比較のみ）"))
    panels.toggled.connect(grid.setEnabled)
    backdrop = Options(form, panels)

    # Wait for the scroll range to reflect the expanded form. A dialog-owned
    # timer cannot run after its widgets have been destroyed.
    reveal = QTimer(d)
    reveal.setSingleShot(True)
    reveal.timeout.connect(
        lambda: scroll.ensureWidgetVisible(backdrop.panel)
    )
    backdrop.check.toggled.connect(
        lambda checked: reveal.start(0) if checked else reveal.stop()
    )
    box.currentIndexChanged.connect(update)
    update()
    go = QPushButton(_t("GeoTIFFを作成・登録"))
    column.addWidget(go)

    def submit():
        try:
            map_layer = selected(box)
            if not map_layer:
                raise ValueError(_t("河床面を指定してください。"))
            root, m, i = L.binding(map_layer)
            w.validate(root, derived=True)
            values = sorted(
                set(int(v) for v in ids.text().split(",") if v.strip())
            )
            if (
                values
                and QMessageBox.question(
                    d,
                    _t("派生結果のみ変更"),
                    _t(
                        "選択した成分 {0} を対象外にして再集計しますか？"
                    ).format(values),
                )
                != QMessageBox.StandardButton.Yes
            ):
                return
            limits = (
                [float(low.text()), float(high.text())]
                if low.text() or high.text()
                else None
            )
            if limits and (
                not all(map(math.isfinite, limits))
                or limits[0] >= limits[1]
            ):
                raise ValueError(_t("上下限を確認してください。"))
            if (
                not QColor(color.text()).isValid()
                or not 0 < float(width.text()) <= 10
            ):
                raise ValueError(_t("色と線幅を確認してください。"))
            opts = dict(
                reverse=reverse.isChecked(),
                width=float(width.text()),
                color=color.text(),
                labels=labels.isChecked(),
                continuous=continuous.isChecked(),
                classes=classes.value(),
                opacity=opacity.value(),
                limits=limits,
                points=points.isChecked(),
            )
            args = (
                root,
                m,
                i,
                ["bed", "height", "depth"][kind.currentIndex()],
                float(step.text()) if line.isChecked() else None,
                float(base.text()) if line.isChecked() else 0.0,
                values,
            )
            grid_on = grid.isChecked()
            make_panels = panels.isChecked()
            background = backdrop.value()

            def done(result):
                register(result, root, m, opts)
                dest, r = result
                layout = None
                if make_panels and "derived" in r:
                    _, layout = derived_layout(
                        root, m, dest, r, grid_on, opts
                    )
                text = _t(
                    "派生結果｜{0}\n最大位置差｜{1} m\n除外｜{2} m²"
                ).format(
                    dest,
                    format(r["position_max_m"], ".3g"),
                    format(r["removed_m2"], ".3f"),
                )
                if "derived" in r:

                    def number(v):
                        return 0.0 if v == 0 else v

                    for key, label in [
                        ("common_m2", _t("共通 m²")),
                        ("deposit_m3", _t("堆積 m³")),
                        ("erosion_m3", _t("侵食 m³")),
                        ("net_m3", _t("差引 m³")),
                    ]:
                        text += (
                            f"\n{label}｜{number(r['original'][key])} →"
                            f" {number(r['derived'][key])}"
                        )
                from .boundary_audit import describe

                ask(
                    win,
                    _t("GIS登録完了"),
                    text + "\n" + "\n".join(describe(r["boundary_audit"])),
                )
                if layout:
                    from .designer import present

                    present(
                        plugin,
                        layout,
                        dest,
                        stem="four",
                        background=background,
                    )

            plugin.start(
                lambda task: spatial.export(
                    *args, cancel=task.isCanceled, panels=make_panels
                ),
                done,
            )
            d.accept()
        except Exception as e:
            support.warn(d, e)

    go.clicked.connect(submit)
    d.exec()


def label_expression(step, base):
    from decimal import Decimal

    digits = max(
        0,
        *[
            -Decimal(str(v)).normalize().as_tuple().exponent
            for v in (step, base)
        ],
    )
    if digits > 12:
        raise ValueError(
            _t("表示桁数が過大です。等値線間隔・基準値を確認してください。")
        )
    value = f'round("value_m",{digits})'
    return f"format_number(if({value}=0,0,{value}),{digits})"


def visibility(layers, grid, points, opacity=100):
    from qgis.PyQt.QtCore import Qt
    from qgis.core import QgsRenderContext

    for map_layer in layers:
        if L.role(map_layer) == "point":
            node = (
                QgsProject.instance()
                .layerTreeRoot()
                .findLayer(map_layer.id())
            )
            if node:
                node.setItemVisibilityChecked(points)
        elif L.role(map_layer) in ("bed", "support", "change"):
            map_layer.setCustomProperty("bathyassist/grid", grid)
            for symbol in map_layer.renderer().symbols(QgsRenderContext()):
                stroke = symbol.symbolLayer(0)
                stroke.setStrokeStyle(
                    Qt.PenStyle.SolidLine if grid else Qt.PenStyle.NoPen
                )
                stroke.setStrokeWidth(0.08)
                stroke.setStrokeColor(QColor("#596875"))
            map_layer.setOpacity(opacity / 100)
            map_layer.triggerRepaint()


def component_ids(layer):
    import numpy as np

    root, m, _ = L.binding(layer)
    if L.role(layer) != "bed" or not layer.selectedFeatureCount():
        raise ValueError(
            _t(
                "対象河床面で除外する成分の格子を選択してから開いてください。"
            )
        )
    with np.load(
        w.resolve(root, m, m["cache"]), allow_pickle=False
    ) as data:
        labels = spatial.components(data["z"], tuple(m["area"]["shape"]))[
            -1
        ].ravel()
        xy = data["xy"]
    result = set()
    for f in layer.getSelectedFeatures():
        i = int(f["id"])
        if not 0 <= i < len(labels) or not np.allclose(
            xy[i], [f["east_m"], f["north_m"]], atol=1e-8, rtol=0
        ):
            raise ValueError(_t("セルIDと格子座標が一致しません。"))
        if labels[i]:
            result.add(int(labels[i]))
    if not result:
        raise ValueError(_t("選択範囲に対象の支持セルがありません。"))
    return sorted(result)


def derived_layout(root, m, dest, r, grid, opts=None):
    path = dest / "derived.gpkg"
    if r["run"] != m["run_id"] or w.sha(path) != r["derived_grid_sha256"]:
        raise ValueError(_t("派生格子の整合性を確認できません。"))
    meta = dict(
        m["area"],
        boundary_audit=r.get("boundary_audit", {}),
        selected_summary=r["derived"],
        status=_t("派生 ")
        + dest.name
        + " "
        + stored_status(m["area"]["status"]),
    )
    layers, _ = view.render(
        root, meta, path=path, register_only=True, output=dest
    )
    for layer, key in zip(layers, ["bed", "bed", "change", "support"]):
        layer.setName(_t("派生 ") + dest.name + " " + layer.name())
        layer.setCustomProperty("bathyassist/role", key)
    from . import display_grid as dg

    for i, map_layer in enumerate(layers):
        map_layer.setCustomProperty("bathyassist/index", i)
    style = dict(dg.DEFAULT, grid=grid)
    if opts:
        for key in ("classes", "continuous", "reverse", "opacity"):
            style[key] = opts[key]
        if opts["limits"]:
            a, b = opts["limits"]
            style.update(
                low=str(a), high=str(b), limit=str(max(abs(a), abs(b)))
            )
    try:
        rasters, styled, stacks = dg.apply(
            root, dict(m, area=meta), layers, style, dest
        )
    finally:
        for layer in layers:
            layer.removeCustomProperty("bathyassist/role")
    return view.render(
        root, styled, existing=rasters, output=dest, stacks=stacks
    )
