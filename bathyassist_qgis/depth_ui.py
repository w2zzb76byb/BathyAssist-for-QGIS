"""Single-survey raw or corrected depths. \
All Qt objects stay on the GUI thread."""
from qgis.PyQt.QtWidgets import (
    QDialog, QFormLayout, QHBoxLayout, QPushButton, QCheckBox, QLabel,
    QLineEdit, QDoubleSpinBox, QFileDialog, QMessageBox, QVBoxLayout,
)
from qgis.gui import QgsCollapsibleGroupBox
from qgis.core import QgsRasterLayer
from . import depth_map, workflow as w, forms, layers as L, spatial_ui, support
from .i18n import bi


def register(result):
    folder, s = result
    for rel in s["files"]:
        w.resolve(folder, s, rel)
    tag = s["date"] + (
        bi(" 未補正", " Uncorrected")
        if not s.get("corrected", True)
        else bi(" 補正済", " Corrected")
    )
    descriptor = dict(
        run_id=s["id"],
        tag=tag,
        surveys=[dict(date=tag)],
        area=dict(origin=s["origin"], range=s["colors"]),
        files={},
    )
    opts = dict(
        limits=s["colors"],
        labels=s["labels"],
        continuous=True,
        opacity=96,
        color="#b03568",
        width=0.14,
        points=False,
    )
    return spatial_ui.register(
        (folder, dict(s, index=0)), folder, descriptor, opts
    )


def _print_result(win, title, folder, meta, added, background, msg):
    """Keep the standard print available even if the basemap fails."""
    from . import depth_print, outputs

    items = []
    warning = ""
    jobs = [(bi("通常版", "Standard"), "depth", None)]
    if background:
        jobs.append((bi("背景地図付き", "With basemap"),
                     "depth_basemap", background))
    for caption, stem, layer in jobs:
        try:
            depth_print.export(folder, meta, added, background=layer)
        except depth_print.LayoutRegistrationError:
            warning = bi(
                "PDF・PNGは保存済みです。レイアウトを登録できません。",
                "Saved PDF and PNG. Could not add the layout.",
            )
        except Exception as exc:
            if not items:
                QMessageBox.warning(
                    win, title, bi(
                        "地図は保存済み。印刷時にエラーが発生しました。",
                        "Map saved. Printing failed.",
                    ) + f"\n{folder}\n{exc}",
                )
                return
            # Never expose credentials or the background provider URI.
            warning = bi(
                "通常版は保存済みです。背景版の出力に問題があります。"
                "選択レイヤの範囲・通信・保存先を確認してください。",
                "Standard files saved. Check basemap coverage, "
                "connectivity and output directory.",
            )
            break
        items.append((caption, stem))
        if warning:
            break

    outputs.saved(
        win, bi("等水深線図を保存しました", "Depth map saved"),
        folder / "print", items,
        summary=msg.strip(), warning=warning,
    )


def dialog(plugin):
    win = plugin.iface.mainWindow()
    active = plugin.iface.activeLayer()
    d = QDialog(win)
    d.setWindowTitle(bi(
        "等水深線図の作成（水面からの深さ）", "Map raw or corrected depths",
    ))
    d.resize(610, 420)
    layout = QVBoxLayout(d)
    form = QFormLayout()
    layout.addLayout(form)
    intro = QLabel(bi(
        "水面から川底までの深さを色で示し、同じ水深の場所を線で結びます。深いほど濃い青です。",
        "Darker blue means deeper water. Contours connect equal depths.",
    ))
    intro.setWordWrap(True)
    form.addRow(intro)
    points = forms.combo(
        "point raw",
        active.id() if L.role(active) in ("point", "raw") else None,
    )
    form.addRow(bi("測点（生・補正済）", "Raw or corrected survey"), points)

    def number(parent, text, value, minimum=.01):
        spin = QDoubleSpinBox()
        spin.setRange(minimum, 10000.)
        spin.setDecimals(3)
        spin.setSingleStep(.05)
        spin.setValue(value)
        spin.setSuffix(" m")
        parent.addRow(text, spin)
        return spin

    h = number(form, bi("格子間隔", "Cell size"), .10)
    step = number(form, bi("等水深線間隔", "Contour interval"), .10)
    labels = QCheckBox(bi("主曲線ラベル", "Major labels"))
    lines = QCheckBox(
        bi("等水深線（5本ごとに主曲線）", "Contours (every fifth level bold)")
    )
    lines.setChecked(True)
    lines.toggled.connect(labels.setEnabled)
    lines.toggled.connect(step.setEnabled)
    form.addRow(lines, labels)
    printing = QCheckBox(
        bi(
            "A4レイアウト・PDF・PNGも作成",
            "Also create A4 layout, PDF and PNG",
        )
    )
    from .basemap import Options

    backdrop = Options(form, printing, paired=True)
    dest = QLineEdit(plugin.directory or "")
    outer = forms.combo("polygon")
    form.addRow(bi("外周（1件選択）", "Outline (one selected feature)"), outer)
    from .boundary_tool import controls
    from .i18n import tr

    controls(plugin, d, form, outer, dest, tr("外周"))
    advanced = QgsCollapsibleGroupBox(bi("詳細設定", "Advanced"))
    more = QFormLayout(advanced)
    hole = forms.combo("polygon")
    more.addRow(bi("除外域（外周内）", "Exclusion inside outline"), hole)
    edge = number(more, bi("TIN最大辺長", "Max triangle edge"), 10.)
    radius = number(more, bi("最寄点までの上限", "Nearest point limit"), 5.)
    isolate = number(more, bi("孤立判定（0で無効）", "Isolation (0 disables)"), 0., 0.)
    cmin, cmax = QLineEdit(), QLineEdit()
    for box in (cmin, cmax):
        box.setPlaceholderText(bi("空欄で自動", "Automatic if blank"))
    more.addRow(bi("配色の下限 (m)", "Minimum colour (m)"), cmin)
    more.addRow(bi("配色の上限 (m)", "Maximum colour (m)"), cmax)
    centre = QLineEdit()
    centre.setPlaceholderText(
        bi("緯度,経度　空欄で中央値", "lat,lon or blank for median")
    )
    more.addRow(bi("格子原点 WGS84", "Grid origin WGS84"), centre)
    advanced.setCollapsed(True)
    layout.addWidget(advanced)
    choose = QPushButton(bi("保存先", "Folder"))
    row = QHBoxLayout()
    row.addWidget(dest)
    row.addWidget(choose)
    layout.addLayout(row)
    choose.clicked.connect(
        lambda: dest.setText(
            QFileDialog.getExistingDirectory(d, choose.text(), dest.text())
            or dest.text()
        )
    )
    helptext = QLabel()

    def describe_input():
        if not points.currentData():
            helptext.setText(bi("面測量の生測深点または補正済み測点を選んでください。生水深の作図には水位記録は不要です。",
                                "Choose a raw or corrected area survey. "
                                "Mapping raw depths needs no water record."))
            return
        layer = forms.selected(points)
        raw = L.role(layer) == "raw"
        text = (bi("生水深（未補正）｜水位記録は不要。観測中の水位変動を含みます。",
                   "Raw depths. No stage required. "
                   "Water level changes are included.")
                if raw else bi("補正水深｜基準水面からの深さ（depth_ref_m）を使います。",
                               "Depth from reference (depth_ref_m)."))
        helptext.setText(text + bi(" 地図の選択状態は使いません。外周なしでは岸を判定できません。",
                                   " Map selection is ignored. Verify banks."))
    points.currentIndexChanged.connect(describe_input)
    describe_input()
    helptext.setWordWrap(True)
    layout.addWidget(helptext)
    buttons = QHBoxLayout()
    layout.addLayout(buttons)
    go = QPushButton(bi("条件を確認して作成", "Review and create"))
    close = QPushButton(bi("取消", "Cancel"))
    buttons.addWidget(go)
    buttons.addWidget(close)
    close.clicked.connect(d.reject)

    title = d.windowTitle()

    def done(result, export_print, background):
        folder, meta = result
        try:
            added = register(result)
            raster = next(v for v, _ in added if isinstance(v, QgsRasterLayer))
            plugin.iface.setActiveLayer(raster)
            if plugin.zoom:
                plugin.iface.zoomToActiveLayer()
        except Exception as e:
            raise ValueError(
                bi(
                    "保存済み。地図登録を確認してください。",
                    "Saved. Check layer registration.",
                )
                + f"\n{folder}\n{e}"
            ) from e
        msg = (
            bi("有効セル・線数", "Supported cells / lines")
            + f"  {meta['valid_cells']:,} / {meta['lines']:,}\n"
        )
        if meta['interval'] and not meta['lines']:
            msg += (
                bi(
                    "等水深線がありません。間隔・支持域を確認してください。",
                    "No contours. Check interval and support.",
                )
                + "\n"
            )
        if export_print:
            _print_result(win, title, folder, meta, added, background, msg)
        else:
            QMessageBox.information(win, title, msg+str(folder))

    def submit():
        try:
            layer = forms.selected(points)
            if layer is None:
                raise ValueError(bi("測点を選んでください。", "Choose a survey."))
            raw = L.role(layer) == "raw"
            site = None
            if raw:
                path, m = L.original(layer)
                s = dict(m["info"], dataset_id=m["run_id"])
                from .site_zoom import groups
                from qgis.PyQt.QtWidgets import QInputDialog
                sites = [] if m["method"] == "line" else groups(layer)
                if sites:
                    names = []
                    for j, (a, b, n, _) in enumerate(sites, 1):
                        end = b[11:19] if a[:10] == b[:10] else b[:19]
                        names.append(f"{j}   {a[:19]} – {end}   ({n:,})")
                    name, ok = QInputDialog.getItem(
                        d,
                        title,
                        bi(
                            "作図する地点を選択（この地点だけを内挿）",
                            "Choose one site to interpolate",
                        ),
                        names,
                        0,
                        False,
                    )
                    if not ok:
                        return
                    box = sites[names.index(name)][3]
                    site = [
                        box.xMinimum(),
                        box.yMinimum(),
                        box.xMaximum(),
                        box.yMaximum(),
                    ]
            else:
                path, (_, m, i) = L.source(layer)
                s = m["surveys"][i]
            if m["method"] == "line":
                raise ValueError(
                    bi(
                        "測線測量は対象外です。",
                        "Line surveys cannot be used here.",
                    )
                )
            if not dest.text().strip():
                raise ValueError(bi("保存先を指定してください。", "Choose a directory."))
            parent = w.validate(dest.text().strip())
            region = L.polygon(forms.selected(outer), forms.selected(hole))
            origin = (
                [float(v) for v in centre.text().split(",")]
                if centre.text().strip()
                else None
            )
            colors = (
                [float(b.text()) for b in (cmin, cmax)]
                if cmin.text() or cmax.text()
                else None
            )
            args = dict(
                h=h.value(),
                edge=edge.value(),
                radius=radius.value(),
                isolate=isolate.value(),
            )
            allow = m.get("allow_zero", False)
            with w.policy.scope(allow, True):
                _, meta = depth_map.prepare(
                    path,
                    s["sha256"],
                    w.sf.Options(**args),
                    region,
                    origin,
                    raw=raw,
                    site=site,
                )
            nx, ny = meta["shape"][::-1]
            counts = meta["counts"]
            text = (
                layer.name()
                + "\n"
                + bi(
                    "面測量であることを確認してください。",
                    "Confirm area coverage.",
                )
                + "\n"
            )
            text += (
                bi(
                    "全件 → 対象の有効点 → 異なる座標 → 採用座標",
                    "Rows → valid → distinct → retained",
                )
                + "\n"
            )
            text += (
                " → ".join(
                    str(counts[k])
                    for k in ("total", "valid", "unique", "used")
                )
                + "\n"
            )
            text += f"Linear TIN   {nx} × {ny}   {h.value()} m\n"
            if raw:
                text += bi("未補正の生水深を使います。水位・喫水・音速補正なし。\n",
                           "Raw depths. No stage, draft or "
                           "sound speed corrections.\n")
            else:
                text += f"{meta['reference_field']} = {meta['reference']} m\n"
            text += bi(
                "同一座標は中央値。外周はセル中心で判定。",
                "Median at coincident points. Mask by cell centre.",
            )
            if not region:
                text += "\n" + bi(
                    "外周なし。陸域や未測区間への補間に注意。",
                    "No boundary. Check land and unsurveyed gaps.",
                )
            background = backdrop.value()
            if background:
                text += "\n" + bi("背景地図", "Basemap") + "  "
                text += backdrop.layers.currentText() + f"  {background[1]}%"
                text += "\n" + background[2]
            if (
                QMessageBox.question(d, go.text(), text)
                != QMessageBox.StandardButton.Yes
            ):
                return
            args.update(
                raw=raw,
                site=site,
                step=step.value() if lines.isChecked() else None,
                labels=lines.isChecked() and labels.isChecked(),
                colors=colors,
                origin=origin,
                region=region,
                allow_zero=allow,
                inside_only=True,
                identity=dict(
                    dataset_id=s["dataset_id"],
                    datum=m.get("datum", ""),
                    zone=m["zone"],
                ),
            )
            plugin.directory = str(parent)
            export_print = printing.isChecked()
            plugin.start(
                lambda task: depth_map.create(
                    parent,
                    path,
                    s["sha256"],
                    s["date"],
                    cancel=task.isCanceled,
                    **args,
                ),
                lambda result: done(result, export_print, background),
            )
            d.accept()
        except Exception as e:
            support.warn(d, e)
    go.clicked.connect(submit)
    d.exec()
