"""User confirmation and layer snapshots run only on the QGIS main thread."""

from . import survey_time as st
from .i18n import tr as _t, stored_status, LANGUAGE
import math
import tempfile
from pathlib import Path
from qgis.PyQt.QtWidgets import (
    QDialog,
    QFormLayout,
    QLineEdit,
    QComboBox,
    QCheckBox,
    QPushButton,
    QMessageBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QWidget,
    QVBoxLayout,
    QScrollArea,
)
from qgis.PyQt.QtCore import QUrl
from qgis.PyQt.QtGui import QDesktopServices
from qgis.core import Qgis, QgsProject, QgsVectorLayer
from qgis.gui import QgsCollapsibleGroupBox
from . import layers as L, workflow as w, lines, minlod, input_files


def combo(kind, preferred=None):
    box = QComboBox()
    box.setMinimumContentsLength(24)
    box.setSizeAdjustPolicy(
        QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
    )
    box.addItem(_t("指定なし"), None)

    def sort_key(layer):
        date = str(
            layer.customProperty("bathyassist/date", "")
            or layer.name()[:10]
        )
        return (date, L.role(layer), layer.name(), layer.id())

    for map_layer in sorted(
        QgsProject.instance().mapLayers().values(), key=sort_key
    ):
        if (
            not isinstance(map_layer, QgsVectorLayer)
            or not map_layer.isValid()
        ):
            continue
        role = L.role(map_layer)
        if role == "raw":
            from .site_zoom import paused

            if paused(map_layer):
                continue
        if kind == "external":
            ok = (
                not role
                and map_layer.geometryType() == Qgis.GeometryType.Point
            )
        elif kind == "polygon":
            ok = (
                map_layer.geometryType() == Qgis.GeometryType.Polygon
                and not role
            )
        elif kind == "line":
            ok = (
                map_layer.geometryType() == Qgis.GeometryType.Line
                and "confirmed" in map_layer.fields().names()
                and not map_layer.isEditable()
            )
        else:
            ok = role in kind.split()
        if ok:
            label = map_layer.name()
            if role in ("point", "bed"):
                date = map_layer.customProperty("bathyassist/date", "")
                if date and not label.startswith(date):
                    label = date + " " + label
                status = map_layer.customProperty(
                    "bathyassist/reference", ""
                )
                kind_label = _t("保存面") if role == "bed" else _t("測点")
                datum = map_layer.customProperty(
                    "bathyassist/datum", ""
                ) or _t("基準名は詳細で確認")
                if status not in (
                    _t("基準名未登録"),
                    _t("基準名登録済・根拠未確認"),
                    _t("基準確認済"),
                ):
                    try:
                        _, record, _ = L.binding(map_layer, preview=True)
                        datum = record.get("datum") or _t("未登録")
                        status = L.datum_status(record)
                    except Exception:
                        status = _t("記録を確認してください")
                label = label.replace(_t(" 基準要確認"), "").replace(
                    " " + status, ""
                )
                run = map_layer.customProperty("bathyassist/run", "")[:5]
                if LANGUAGE == "ja":
                    label = (
                        f"{kind_label} 【{datum}】 {status} {label} ｜"
                        f" [{run}]"
                    )
                else:
                    label = (
                        f"{kind_label} [{datum}] {status} {label} • [{run}]"
                    )
            box.addItem(
                _t("{0}  ｜ {1}件・選択{2}  [{3}]").format(
                    label,
                    map_layer.featureCount(),
                    map_layer.selectedFeatureCount(),
                    map_layer.id()[-5:],
                ),
                map_layer.id(),
            )
            if map_layer.id() == preferred:
                box.setCurrentIndex(box.count() - 1)
    return box


def selected(box):
    if not box.currentData():
        return None
    layer = QgsProject.instance().mapLayer(box.currentData())
    if not layer:
        raise ValueError(_t("選択レイヤが削除されました。"))
    return layer


def table(text):
    from qgis.PyQt.QtWidgets import (
        QTableWidget,
        QTableWidgetItem,
        QAbstractItemView,
    )

    rows = [r.split("｜", 1) for r in text.splitlines() if r.strip()]
    t = QTableWidget(len(rows), 2)
    t.setHorizontalHeaderLabels([_t("項目"), _t("内容・単位")])
    t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    for i, r in enumerate(rows):
        if len(r) == 1:
            r = [_t("確認"), r[0]]
        for j, v in enumerate(r):
            t.setItem(i, j, QTableWidgetItem(v))
    t.setColumnWidth(0, 145)
    t.horizontalHeader().setStretchLastSection(True)
    t.horizontalHeader().sectionResized.connect(
        lambda *_: t.resizeRowsToContents()
    )
    t.resizeRowsToContents()
    return t


def ask(win, title, text, question=False, *, confirm=None):
    d = QDialog(win)
    d.resize(660, 480)
    d.setWindowTitle(title)
    v = QVBoxLayout(d)
    b = table(text)
    v.addWidget(b)
    for title, action in (
        [
            (
                confirm or _t("内容・単位・測量方式・比較順を確認して実行"),
                d.accept,
            ),
            (_t("修正に戻る"), d.reject),
        ]
        if question
        else [(_t("閉じる"), d.accept)]
    ):
        button = QPushButton(title)
        button.clicked.connect(action)
        v.addWidget(button)
    return d.exec()


def details(s):
    if s.get("xyz"):
        return w.xyz.summary(s)
    n = s["total"]
    rows = [
        _t("調査日｜{0}  {1}").format(s["date"], " ～ ".join(s["local"])),
        _t("GPS有効｜{0}/{1} ({2})\u3000無効 {3} 件").format(
            s["gps"], n, format(s["gps"] / n, ".1%"), n - s["gps"]
        ),
        _t("異なるXY｜{0} 点\u3000重複 {1} 行").format(
            s["gps"] - s["duplicates"], s["duplicates"]
        ),
        _t("時刻不明｜{0} 件").format(s["missing_time"]),
        _t("品質条件通過｜{0}/{1} 行（外周・孤立判定前）").format(
            s["usable"], n
        ),
    ]
    from .i18n import bi

    if not s.get("gps"):
        rows.append(
            bi(
                "位置なし。時系列のみ利用できます。",
                "No positions. Time series only.",
            )
        )
    if s.get("coordinate_issues"):
        reasons = {
            "partial": "片側欠測",
            "invalid": "数値不正",
            "missing": "両方欠測",
            "range": "範囲外",
            "zero_pair": "原点欠測",
        }
        rows.append(
            bi("座標内訳", "Coordinate issues")
            + " | "
            + "  ".join(
                f"{bi(reasons.get(k, k), k)} {v}"
                for k, v in s["coordinate_issues"].items()
            )
        )
    if s.get("categories"):
        rows.append(
            _t("主区分｜")
            + "　".join(f"{_t(k)} {v}" for k, v in s["categories"].items())
        )
    if s.get("gap_rows"):
        rows.append(
            _t("注意｜水位の長い空白内 {0} 行").format(s["gap_rows"])
        )
    if s.get("raw"):
        rows.append(_t("水深補正・河床高｜未計算"))
        if s["outside"]:
            rows.append(_t("注意｜水位範囲外 {0} 件").format(s["outside"]))
    else:
        rows.extend(
            [
                _t(
                    "水位範囲外等｜{0} 件\u3000要確認 {1} 件（重複あり）"
                ).format(s["outside"], s["review"]),
                _t("参照水面｜{0} m").format(s["refs"] or _t("未取得")),
                _t(
                    "補正水深あり｜{0}/{1} ({2})\u3000河床高欠測 {3} 件"
                ).format(
                    s["success"],
                    n,
                    format(s["success"] / n, ".1%"),
                    s["missing_bed"],
                ),
            ]
        )
    return "\n".join(rows)


def report(m):
    from .i18n import bi

    single = bool(m.get("area")) and len(m["surveys"]) == 1
    method = {
        "linear": _t("線形補間"),
        "previous": _t("直前観測値"),
        "time-only": _t("時刻のみ"),
    }.get(m.get("water_method"), _t("登録データ"))
    if all(s.get("xyz") for s in m["surveys"]):
        method = bi("XYZ（補正済み）", "XYZ (corrected)")
    parts = [
        _t("調査日｜{0}\u3000測量方式｜{1}\u3000水位｜{2}").format(
            m["tag"], L.method_name(m), method
        ),
        _t("処理時間｜{0} 秒\u3000高さ基準｜{1}\u3000{2}").format(
            format(m["seconds"], ".2f"),
            m["datum"] or _t("未登録"),
            L.datum_status(m),
        ),
    ]
    if m.get("review"):
        r = m["review"]
        parts.append(
            bi("除外行数｜", "Excluded | ")
            + str(r["excluded"])
            + " / "
            + str(r["before"])
        )
    if isinstance(m.get("water"), dict) and m["water"].get("sources"):
        parts.append(bi("水位統合記録｜", "Water audit｜") + "water_merge.json")
    if m.get("merged_inputs"):
        parts.append(bi(
            "統合した入力｜レイヤパネルに追加しました。02・07の一覧から再利用できます。",
            "Merged inputs｜Added to Layers. Select them again in 02 or 07.",
        ))
    many = len(m["surveys"]) > 2
    if many:
        parts.append(bi(
            "個別保存｜{0}調査。補正・時刻整形の結果は correction フォルダ内。",
            "Separate results｜{0} surveys. See the correction folder for "
            "per-file results.",
        ).format(len(m["surveys"])))
    for i, s in enumerate(m["surveys"], 1):
        if many:
            parts.append(bi("調査 {0}｜", "Survey {0}｜").format(i)
                         + (s.get("csv") or _t("時刻のみ")))
        if s.get("survey_merge"):
            from .survey_ui import summary

            merged = s["survey_merge"]
            parts.append(summary(merged))
            parts.append(bi("測深統合記録｜", "Survey audit｜")
                         + "survey_merge.json")
            parts.append(bi("元行の対応表｜", "Row mapping｜")
                         + merged["mapping"])
        parts.append(details(s))
    if single:
        parts.append(
            bi(
                "河床標高図｜川底の標高（m）を表示します。"
                "等高線を追加するには06で「河床標高」を選びます。",
                "Bed elevation (m) | To add contours, choose bed elevation "
                "in 06.",
            )
        )
    elif not m.get("datum"):
        parts.append(
            _t("確定断面比較には02で基準名と根拠を登録してください。")
        )
    elif not m.get("evidence"):
        parts.append(_t("確定断面比較には02で確認根拠を登録してください。"))
    a = m.get("area", {})
    parts.append(
        _t("時差｜{0}\u3000根拠 {1}\u3000(0,0) {2}").format(
            m.get("zone", ""),
            m.get("evidence") or _t("未確認"),
            _t("許可") if m.get("allow_zero") else _t("欠測"),
        )
    )
    for j, comp in enumerate(a.get("components", [])):
        parts.append(
            (
                bi("河床標高図", "Bed elevation")
                if single
                else [_t("元"), _t("先"), _t("共通")][j]
            )
            + _t("の支持領域｜{0} 成分（4近傍・削除なし）").format(
                comp["number"]
            )
        )
    if a:
        parts.append(
            (
                bi("河床標高図（暫定）", "Bed elevation (provisional)")
                if single and stored_status(a["status"]) == _t("単日・暫定")
                else stored_status(a["status"])
            )
            + (_t("\u3000参照水面 {0} m").format(a["reference_m"])
               if a["reference_m"] is not None else bi(
                   "　共通参照水面なし（標高）", "  Bed elevations only",
               ))
        )
    if a:
        from .boundary_audit import describe

        parts.extend(describe(a.get("boundary_audit", {})))
        if a.get("skipped_sensitivity"):
            parts.append(
                bi(
                    "格子数の制限で除外した感度条件｜",
                    "Skipped sensitivity scenarios (grid size) | ",
                )
                + str(len(a["skipped_sensitivity"]))
            )
    if "selected_summary" in a:
        r = {
            k: 0.0 if v == 0 else v
            for k, v in a["selected_summary"].items()
        }
        parts.append(
            _t("比較不能（共通支持なし）")
            if r["net_m3"] is None
            else _t(
                "共通支持 {0} m²\u3000堆積 {1}\u3000侵食 {2}\u3000差引 {3} m³"
            ).format(
                format(r["common_m2"], ".3f"),
                format(r["deposit_m3"], ".6f"),
                format(r["erosion_m3"], ".6f"),
                format(r["net_m3"], ".6f"),
            )
        )
    if a.get("storage"):
        from .storage_ui import summary as storage_summary

        parts.insert(0, storage_summary(a["storage"]))
    if a.get("minlod"):
        from .lod_ui import caption

        record = a["minlod"]
        raw, filtered = record["scenarios"][0], record["scenarios"][2]
        parts.append(caption(record["settings"]))
        if raw["net_m3"] is not None:
            parts.append(
                bi(
                    "適用前の堆積 {:.6g} ／ 侵食 {:.6g} ／ 差引 {:+.6g} m³",
                    "Unfiltered deposit {:.6g} / erosion {:.6g} / net "
                    "{:+.6g} m³",
                ).format(
                    raw["deposit_m3"], raw["erosion_m3"], raw["net_m3"]
                )
            )
            parts.append(
                bi(
                    "閾値内 {:.5g} m²　図と感度表は area/minlod に保存しました。",
                    "Within limit {:.5g} m². Charts and sensitivity saved "
                    "in area/minlod.",
                ).format(filtered["within_m2"])
            )
    if any(s["usable"] < s["total"] for s in m["surveys"]):
        parts.append(
            _t("注意\u3000除外・無効行または絶対標高の欠測があります。")
        )
    return "\n\n".join(parts)


def import_settings(win, mode, directory):
    """One editable draft. Only the explicit import button accepts it."""
    from .i18n import bi
    raw = mode == "raw"
    d = QDialog(win)
    d.setWindowTitle(
        _t("生測深点を追加") if raw else _t("水位観測表を追加")
    )
    form = QFormLayout(d)
    form.addRow(QLabel(_t("取り込む前に、どの項目も選び直せます。")))

    def button(label, slot):
        b = QPushButton(label, d)
        b.setAutoDefault(False)
        b.clicked.connect(slot)
        return b

    def path_row(label, initial, folder=False):
        edit = QLineEdit(str(initial or ""), d)
        edit.setMinimumWidth(350)

        def browse():
            current = edit.text().strip()
            if folder:
                result = QFileDialog.getExistingDirectory(
                    d, _t("保存先"), current
                )
            else:
                result = QFileDialog.getOpenFileName(
                    d,
                    _t("原本を選択"),
                    current,
                    input_files.file_filter(raw),
                )[0]
            if result:
                edit.setText(result)
                edit.setToolTip(result)

        row = QHBoxLayout()
        row.addWidget(edit)
        row.addWidget(button(_t("選択…"), browse))
        form.addRow(label, row)
        return edit

    source = path_row(
        bi("測深ファイル", "Soundings") if raw
        else bi("水位ファイル", "Water file"), ""
    )
    target = path_row(_t("保存先"), directory, True)
    zone = QLineEdit("+09:00", d)
    form.addRow(_t("現地時差"), zone)
    if raw:
        method = QComboBox(d)
        for label, value in [
            (_t("未確認"), "unknown"),
            (_t("面測量"), "area"),
            (_t("測線測量"), "line"),
        ]:
            method.addItem(label, value)
        form.addRow(_t("測量方式"), method)
        zero = QComboBox(d)
        zero.addItems([_t("欠測"), _t("実座標として許可")])
        form.addRow(_t("緯度・経度が両方0"), zero)
        zoom = QCheckBox(_t("登録後に生測点範囲にズーム"), d)
        zoom.setChecked(True)
        form.addRow(zoom)
    error = QLabel(d)
    error.setWordWrap(True)
    form.addRow(error)

    def submit():
        path = Path(source.text().strip())
        if (not path.is_file()
                or path.suffix.lower() not in input_files.extensions(raw)):
            error.setText(_t("原本ファイルを選び直してください。"))
            return
        if not target.text().strip() or not zone.text().strip():
            error.setText(_t("保存先と現地時差を指定してください。"))
            return
        try:
            w.c.parse_timezone(zone.text().strip())
            w.validate(target.text().strip())
        except (ValueError, OSError) as exc:
            error.setText(str(exc))
            return
        d.accept()

    buttons = QHBoxLayout()
    buttons.addWidget(button(_t("キャンセル"), d.reject))
    buttons.addWidget(button(_t("取り込む"), submit))
    form.addRow(buttons)
    if not d.exec():
        return None
    return (
        source.text().strip(),
        target.text().strip(),
        zone.text().strip(),
        method.currentData() if raw else "unknown",
        raw and zero.currentIndex() == 1,
        raw and zoom.isChecked(),
    )


def _import_summary(info, method):
    """Point to existing workflows without assuming that stage data exists."""
    from .i18n import bi

    text = details(info)
    if method == "line":
        hint = bi(
            "測線測量は05で確認。水位補正を行う場合は02へ。",
            "Inspect line surveys in 05. Use 02 for water-level correction.",
        )
    elif info["usable"] >= 3 and info["gps"] - info["duplicates"] >= 3:
        hint = bi(
            "面測量は03で未補正の等水深線図を作成できます。水位補正を行う場合は先に02へ。",
            "For area surveys, map raw depths in 03 "
            "or use 02 first for water-level correction.",
        )
    else:
        hint = bi(
            "等水深線図には正の水深を持つ異なる座標が3点以上必要です。",
            "Depth maps require positive depths at three "
            "or more distinct locations.",
        )
    return text + "\n" + hint


def simple(plugin, mode):
    from .i18n import bi

    win = plugin.iface.mainWindow()
    if mode == "diagnose":
        p = QFileDialog.getExistingDirectory(
            win, _t("人工デモの area フォルダを選択（旧版も可）")
        )
        if p:
            from .diagnostics import compare

            ask(
                win,
                _t("人工デモの旧版基準との差 ｜ cell_ids は 1e-9 m 超"),
                w.json.dumps(compare(p), indent=2, ensure_ascii=False),
            )
        return
    if mode in ("raw", "water"):
        settings = import_settings(win, mode, plugin.directory)
        if not settings:
            return
        p, target, zone, kind, allow, zoom = settings
        plugin.directory = str(w.validate(target))
        try:
            spec, digest = input_files.mapping(win, p, mode == "raw", zone)
        except input_files.Cancelled:
            return

        def done(result):
            map_layer = L.input_layer(*result)
            plugin.iface.setActiveLayer(map_layer)
            if zoom and result[1]["info"].get("gps"):
                from .site_zoom import zoom as zoom_sites

                zoom_sites(plugin, map_layer)
            info = result[1]["info"]
            ask(
                win,
                _t("取込完了"),
                (
                    _import_summary(info, kind)
                    if mode == "raw"
                    else _t(
                        "{0}\u3000{1}件\u3000標高あり {2}\u3000間隔（秒）{3}"
                    ).format(
                        info["local"],
                        info["rows"],
                        info["elevation"],
                        info["intervals_s"],
                    )
                ),
            )

        plugin.start(
            lambda task: w.ingest(
                target,
                p,
                mode,
                zone,
                task.isCanceled,
                allow_zero=allow,
                method=kind,
                mapping=spec,
                expected=digest,
            ),
            done,
        )
        return
    if mode == "reload":
        p = QFileDialog.getOpenFileName(
            win, _t("過去の成果を再登録"), "", "Manifest (manifest.json)"
        )[0]
        if p:
            m = w.manifest(Path(p))
            root = Path(p).parent
            if m.get("role") in ("raw", "water"):
                L.input_layer(root, m)
            else:
                plugin.show((root, m))
        return
    d = QDialog(win)
    d.setWindowTitle(_t("BathyAssist ｜ 保存済みレイヤ"))
    d.resize(620, 180)
    form = QFormLayout(d)
    kind = {
        "detect": "point raw",
        "four": "change",
        "chart": "change",
        "external": "external",
        "info": "point bed change support",
    }[mode]
    box = combo(kind, plugin.last.get(kind))
    form.addRow(_t("対象レイヤ"), box)
    if mode == "detect":
        file = QLineEdit()
        form.addRow(_t("または測線CSV（JST）"), file)
        direct_zero = QCheckBox(_t("直接CSVの (0°,0°) を有効とする"))
        form.addRow(direct_zero)
        b = QPushButton(_t("ファイル選択"))
        form.addRow(b)
        b.clicked.connect(
            lambda: file.setText(
                QFileDialog.getOpenFileName(
                    d, _t("測線データ"), "", "CSV (*.csv)"
                )[0]
            )
        )
    if mode == "four":
        d.setWindowTitle("06 ｜ " + _t("4分割図・PNG・PDF"))
        helptext = QLabel(
            bi(
                "比較元・比較先・変動量・補間の支持区分を同じ範囲で並べます。\n"
                "背景付きは周囲を少し広く表示し、別のPNGとPDFに保存します。",
                "Choose a change layer. All four panels use the same extent. "
                "The optional basemap copy shows more of the surroundings.",
            )
        )
        helptext.setWordWrap(True)
        form.addRow(helptext)
        dpi = QComboBox()
        dpi.addItems(["300", "160"])
        form.addRow(_t("解像度 dpi"), dpi)
        from .basemap import Options

        backdrop = Options(form)
    if mode == "external":
        external_zero = QCheckBox(_t("WGS84の (0°,0°) を許可"))
        form.addRow(external_zero)
        external_zone = QLineEdit("+09:00")
        form.addRow(_t("現地時差"), external_zone)
        fields = {}
        form.addRow(
            QLabel(
                _t(
                    "点のジオメトリを WGS84 に変換。全地物・m・UNIXミリ秒。"
                    "空欄の品質は有効扱いしません。"
                )
            )
        )
        for k in w.REQUIRED[2:] + [
            "time_aligned_unix_ms",
            "depth_ref_m",
            "temperature_c",
        ]:
            fields[k] = QComboBox()
            form.addRow(k, fields[k])

        def refresh():
            names = selected(box).fields().names() if selected(box) else []
            for name, f in fields.items():
                f.clear()
                f.addItems([""] + names)
                f.setCurrentText(name)

        box.currentIndexChanged.connect(refresh)
        refresh()

    def accept():
        if mode == "four":
            try:
                backdrop.value()
            except ValueError as exc:
                QMessageBox.warning(d, "BathyAssist", str(exc))
                return
        d.accept()

    go = QPushButton(_t("次へ"))
    go.clicked.connect(accept)
    form.addRow(go)
    if not d.exec():
        return
    layer = selected(box)
    if mode == "detect":
        if file.text() and layer:
            raise ValueError(_t("入力は1つだけ指定してください。"))
        if (
            not file.text()
            and L.role(layer) == "point"
            and L.binding(layer)[1]["method"] == "area"
        ):
            raise ValueError(
                _t(
                    "面測量として登録されたデータです。測線測量の点を選択してください。"
                )
            )
        if (
            not file.text()
            and L.role(layer) == "raw"
            and L.original(layer)[1].get("method") == "area"
        ):
            raise ValueError(_t("面測量は対象外です。"))
        p = (
            Path(file.text())
            if file.text()
            else (
                L.original(layer)[0]
                if L.role(layer) == "raw"
                else L.source(layer)[0]
            )
        )
        if (
            QMessageBox.question(
                win,
                _t("測線測量の確認"),
                _t(
                    "WGS84・単一調査の測線データですか？"
                    " 面測量には使用しません。全行を使用します。"
                ),
            )
            == QMessageBox.StandardButton.Yes
        ):
            allow = (
                direct_zero.isChecked()
                if file.text()
                else (
                    L.original(layer)[1]
                    if L.role(layer) == "raw"
                    else L.binding(layer)[1]
                ).get("allow_zero", False)
            )
            date = None
            if not file.text():
                date = (
                    L.original(layer)[1]["info"]
                    if L.role(layer) == "raw"
                    else L.binding(layer)[1]["surveys"][L.binding(layer)[2]]
                )
            plugin.start(
                lambda task: lines.detect(p, allow_zero=allow, date=date),
                plugin.add_lines,
            )
        return
    if not layer:
        raise ValueError(_t("対象レイヤを選択してください。"))
    if mode == "external":
        target = QFileDialog.getExistingDirectory(win, _t("取込先"))
        if not target:
            return
        with (
            tempfile.TemporaryDirectory() as tmp,
            w.policy.scope(external_zero.isChecked()),
        ):
            p = L.snapshot(
                layer,
                Path(tmp) / "mapped.csv",
                {
                    k: f.currentText()
                    for k, f in fields.items()
                    if f.currentText()
                },
            )
            if ask(
                win,
                _t("割当と品質を確認"),
                details(w.describe(p, zone=external_zone.text()))
                + "\n"
                + w.c.parse_timezone(external_zone.text())[1]
                + " | m · gps_valid=1 · depth_valid=1 · "
                "review_depth_flag=0 · in_range",
                True,
            ):
                plugin.show(
                    w.run(
                        target,
                        "import",
                        [p],
                        method="unknown",
                        parents=[layer.id()],
                        zone=w.c.parse_timezone(external_zone.text())[1],
                        allow_zero=external_zero.isChecked(),
                    )
                )
    elif mode == "info":
        ask(win, _t("調査・処理概要"), report(L.binding(layer)[1]))
    else:
        background = backdrop.value() if mode == "four" else None
        folder, layout, charts = L.figure_files(
            layer, mode, int(dpi.currentText()) if mode == "four" else 300
        )
        if layout:
            from .designer import present

            present(plugin, layout, folder, background=background)
        elif charts:
            from . import outputs

            outputs.saved(
                win,
                bi("横断面図を保存しました", "Cross-section images saved"),
                folder,
                charts,
                png_only=True,
            )
        else:
            QMessageBox.information(win, _t("作図完了"), str(folder))


def show(plugin, result, style=None):
    win = plugin.iface.mainWindow()
    folder, m = result
    try:
        created = L.attach(folder, m)
    except Exception as e:
        raise ValueError(
            _t(
                "数値保存済み。地図登録失敗。01で再登録できます。\n{0}\n{1}"
            ).format(folder, e)
        )
    if "area" in m:
        from . import display_grid as dg

        try:
            dg.apply(folder, m, created, style or dg.DEFAULT)
        except Exception as exc:
            from .support import warn

            warn(
                win,
                ValueError(
                    _t(
                        "数値は保存済み。06で表示を再設定できます。{0}"
                    ).format(exc)
                ),
            )
    # The project work root changes only on explicit user input.
    ids = [
        map_layer.id()
        for map_layer in created
        if L.role(map_layer) == "point"
    ]
    if ids:
        plugin.points = ids
    for map_layer in created:
        plugin.last[L.role(map_layer)] = map_layer.id()
    active = next(
        (
            map_layer
            for map_layer in created
            if L.role(map_layer) == "change"
        ),
        created[0] if created else None,
    )
    if active:
        plugin.iface.setActiveLayer(active)
        if plugin.zoom and any(x.get("gps", 0) for x in m["surveys"]):
            if ids and "area" not in m:
                plugin.iface.mapCanvas().zoomToFeatureExtent(
                    union(plugin, created)
                )
            else:
                plugin.iface.zoomToActiveLayer()
    d = QDialog(win)
    d.setWindowTitle(_t("BathyAssist ｜ 数値保存完了"))
    d.resize(665, 460)
    v = QVBoxLayout(d)
    b = table(
        _t("登録 {0} レイヤ\u3000{1}\n\n").format(
            len(created) + len(m.get("merged_inputs", [])), folder
        )
        + report(m)
    )
    v.addWidget(b)
    if m.get("area", {}).get("storage", {}).get("charts"):
        from .i18n import bi

        def view_curves():
            try:
                pdf = w.resolve(folder, m, "area/storage/curves.pdf")
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(pdf)))
            except ValueError as exc:
                from .support import warn

                warn(win, exc)

        curves = QPushButton(bi(
            "H–V・H–A 曲線を開く（PDF）", "Open H–V and H–A curves (PDF)",
        ))
        curves.clicked.connect(view_curves)
        v.addWidget(curves)
    op = QPushButton(_t("保存先を開く"))
    op.clicked.connect(
        lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))
    )
    v.addWidget(op)
    nextmode = []
    actions = (
        [
            (_t("04 河床変動解析へ"), "area"),
            (_t("03 河床標高図を作成"), "single"),
        ]
        if ids
        else []
    )
    if (
        ids
        and m.get("method") != "line"
        and not any(s.get("xyz") for s in m["surveys"])
        and any(s.get("gps", 0) for s in m["surveys"])
    ):
        from .i18n import bi

        actions.insert(
            0,
            (bi("03 等水深線図を作成", "03 Create depth map"), "isobaths"),
        )
    if "selected_summary" in m.get("area", {}):
        actions.append((_t("06 4分割図を作成"), "four"))
    if "sections" in m:
        actions.append((_t("06 横断面図を作成"), "chart"))
    for name, key in actions:
        btn = QPushButton(name)
        btn.clicked.connect(
            lambda checked=False, k=key: (nextmode.append(k), d.accept())
        )
        v.addWidget(btn)
    close = QPushButton(_t("閉じて地図を確認"))
    close.clicked.connect(d.reject)
    v.addWidget(close)
    if d.exec() and nextmode:
        plugin.guard(
            nextmode[0],
            tuple(ids) if (
                (nextmode[0] == "area" and len(ids) == 2)
                or (nextmode[0] == "single" and len(ids) <= 2)
            ) else (),
        )


def union(plugin, layers):
    from qgis.core import QgsRectangle

    r = QgsRectangle()
    for map_layer in layers:
        r.combineExtentWith(
            plugin.iface.mapCanvas()
            .mapSettings()
            .layerExtentToOutputExtent(map_layer, map_layer.extent())
        )
    return r


def bind_common(inputs, edit):
    # Read the registered manifest, never promote a display label into
    # evidence.
    automatic = [""]

    def refresh(*_):
        if not edit.isEnabled():
            return
        if edit.text() and edit.text() != automatic[0]:
            return
        values = []
        for box, item in inputs:
            try:
                layer = selected(box)
                if item.text() or L.role(layer) != "point":
                    break
                values.append(
                    (
                        L.binding(layer, preview=True)[1].get("datum") or ""
                    ).strip()
                )
            except Exception:
                break
        value = (
            values[0]
            if len(values) == len(inputs) and len(set(values)) == 1
            else ""
        )
        automatic[0] = value
        edit.setText(value)

    for box, item in inputs:
        box.currentIndexChanged.connect(refresh)
        item.textChanged.connect(refresh)
    refresh()


def process(plugin, mode, handoff=()):
    from .i18n import bi

    single = mode == "single"
    win = plugin.iface.mainWindow()
    raw = mode in ("correct", "batch")
    area = mode not in ("correct", "import")
    d = QDialog(win)
    d.setWindowTitle("BathyAssist for QGIS   0.22.0-dev6")
    if single:
        d.setWindowTitle("03 ｜ " + _t("河床標高図の作成（1回分の調査）"))
    d.resize(715, 590)
    v = QVBoxLayout(d)
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    v.addWidget(scroll)
    widget = QWidget()
    scroll.setWidget(widget)
    form = QFormLayout(widget)

    def field(label, value="", target=form):
        item = QLineEdit(value)
        item.setAccessibleName(label)
        target.addRow(label, item)
        return item

    if raw:
        from . import survey_ui

        raw_inputs = survey_ui.Inputs(d, mode)

    mapped = mode in ("import", "area", "single")
    if mapped:
        from .xyz_bind import Inputs

        xyz_files = Inputs(d, lambda: datum, lambda: survey)

    def file(label, ext="csv", value="", extra=None, raw_box=None,
             xyz_slot=None):
        row = QHBoxLayout()
        item = QLineEdit(value)
        row.addWidget(item)
        button = QPushButton(_t("選択…"))
        row.addWidget(button)
        if extra:
            row.addWidget(extra)
        if xyz_slot is not None:
            xyz_files.bind(xyz_slot, item, row)
        if raw_box is not None:
            raw_inputs.bind(raw_box, item, button, row)

        def choose():
            p = (
                QFileDialog.getOpenFileName(
                    d, label, "",
                    input_files.file_filter(raw_box is not None)
                    if raw and (raw_box is not None or ext == "xlsx")
                    else f"{ext} (*.{ext})"
                )[0]
                if ext
                else QFileDialog.getExistingDirectory(d, label)
            )
            if p:
                if xyz_slot is not None:
                    xyz_files.clear(xyz_slot)
                item.setText(p)

        button.clicked.connect(choose)
        item.textChanged.connect(item.setToolTip)
        form.addRow(label, row)
        return item

    if single:
        intro = QLabel(
            bi(
                "川底の高さを色で示します。水面標高を使って補正した面測量を1回分選びます。\n"
                "例　水面の標高 10.00 m − 水深 2.00 m ＝ 川底の標高 8.00 m\n"
                "地図の選択にかかわらず全件を確認し、有効な測点を使います。",
                "Map bed elevation from one area survey corrected with water "
                "surface elevations.\nExample   10.00 m surface − 2.00 m "
                "depth "
                "= 8.00 m bed elevation.\nAll eligible points are used, "
                "regardless of map selection.",
            )
        )
        intro.setWordWrap(True)
        form.addRow(intro)
    else:
        form.addRow(
            QLabel(
                bi("測深・水位　CSV / TSV / TXT / XLSX　｜　測深は WGS84",
                   "Soundings and water   CSV / TSV / TXT / XLSX   "
                   "WGS84 soundings")
                if raw
                else bi(
                    "補正済み全件CSVを1回分または2回分登録します。WGS84・m",
                    "Register one or two full corrected CSVs. WGS84, m.",
                )
                if mode == "import"
                else _t(
                    "全件使用（選択は無視）｜ WGS84・m ｜ 先 − 元、正が堆積"
                )
            )
        )
    if handoff:
        form.addRow(
            QLabel(
                bi(
                    "補正結果を引き継ぎました。調査日を確認してください。",
                    "Correction result selected. Check the survey date.",
                )
                if single
                else _t(
                    "数値保存完了画面から引継ぎ ｜ 日付と比較順を確認してください。"
                )
            )
        )
    if mapped:
        tip = QLabel(bi(
            "XYZ… から補正済みの表を選ぶと、列・水平座標系・Z単位を指定できます。"
            "座標変換のみの場合は 01 で別の出力座標系を選びます。",
            "Use XYZ… to map a corrected table, horizontal CRS and Z unit. "
            "Use 01 for coordinate export without gridding.",
        ))
        tip.setWordWrap(True)
        form.addRow(tip)
    inputs = []
    for i in range(1 if mode == "single" else 2):
        label = [
            bi("補正済み測点（1回分）", "Corrected survey")
            if single
            else _t("比較元 / 単日"),
            _t("比較先") + (_t("（任意）") if not area else ""),
        ][i]
        if raw:
            box = combo("raw")
            form.addRow(label, box)
        elif area:
            box = combo(
                "point bed" if mode == "area" else "point",
                handoff[i] if i < len(handoff) else None,
            )
            form.addRow(label, box)
        else:
            box = None
        item = file(
            bi("または補正済み全件CSV", "Or full corrected CSV")
            if single
            else (bi("または測深ファイル", "Or sounding file")
                  if raw else _t("または全件CSV"))
            if box
            else label,
            raw_box=box if raw else None,
            xyz_slot=i if mapped else None,
        )
        if box:
            box.setObjectName("source" + str(i))
            item.textChanged.connect(
                lambda t, b=box: b.setCurrentIndex(0) if t else None
            )
            box.currentIndexChanged.connect(
                lambda n, it=item: it.clear() if n else None
            )
        inputs.append((box, item))
    if len(inputs) == 2:

        def swap():
            if raw:
                raw_inputs.swap()
                return
            previous = list(xyz_files.choices) if mapped else None
            (x, a), (y, b) = inputs
            u, v = a.text(), b.text()
            if x:
                k, j = x.currentIndex(), y.currentIndex()
                x.setCurrentIndex(j)
                y.setCurrentIndex(k)
            a.setText(v)
            b.setText(u)
            if mapped:
                xyz_files.restore(0, previous[1])
                xyz_files.restore(1, previous[0])

        rev = QPushButton(_t("比較元 ⇄ 比較先"))
        rev.clicked.connect(swap)
        form.addRow(rev)
        if raw:
            raw_inputs.reverse = rev
    if raw:
        waterbox = combo("water")
        waterbox.setObjectName("waterLayer")
        form.addRow(_t("水位観測表"), waterbox)
        from . import water_ui, water_merge as wm

        multiple = None
        auto_datum = ""
        edit_water = QPushButton(bi("複数…", "Multiple…"))
        edit_water.setObjectName("waterMultiple")
        excel = file(bi("または水位ファイル", "Or water file"),
                     "xlsx", extra=edit_water)
        excel.setObjectName("waterFile")

        def select_one(text):
            nonlocal multiple, auto_datum
            if auto_datum and datum.text() == auto_datum:
                datum.clear()
            auto_datum = ""
            multiple = None
            depth_u.setEnabled(False)
            excel.setReadOnly(False)
            if text:
                waterbox.setCurrentIndex(0)

        def select_many():
            nonlocal multiple, auto_datum
            dialog = water_ui.Editor(
                d, multiple, datum.text().strip(), excel.text().strip()
            )
            if dialog.exec():
                result = dialog.result_set
                if result:
                    waterbox.setCurrentIndex(0)
                    excel.setText(water_ui.label(result))
                    excel.setReadOnly(True)
                    if (not datum.text().strip()
                            or datum.text() == auto_datum):
                        auto_datum = wm.check(result)
                        datum.setText(auto_datum)
                else:
                    excel.clear()
                multiple = result
                depth_u.setEnabled(bool(
                    result and result.mode in ("instrument", "estimate")
                ))
            dialog.deleteLater()

        edit_water.clicked.connect(select_many)
        excel.textChanged.connect(select_one)

        def pick_registered(index):
            nonlocal auto_datum
            if index:
                excel.clear()
            if auto_datum and datum.text() == auto_datum:
                datum.clear()
            auto_datum = ""
            layer = QgsProject.instance().mapLayer(
                waterbox.currentData() or ""
            )
            depth_u.setEnabled(bool(
                layer and layer.customProperty(
                    "bathyassist/waterMode", ""
                ) in ("instrument", "estimate")
            ))
            if (layer and layer.customProperty("bathyassist/merged", "")
                    and not datum.text().strip()):
                auto_datum = str(layer.customProperty("bathyassist/datum", ""))
                datum.setText(auto_datum)

        waterbox.currentIndexChanged.connect(pick_registered)
        method = QComboBox()
        method.addItems([_t("線形補間"), _t("直前観測値")])
        form.addRow(_t("水位補正"), method)
        depth_u = field(bi("測深の標準不確かさ u (m)", "Depth u (m)"))
        depth_u.setObjectName("depthUncertainty")
        depth_u.setEnabled(False)
        depth_u.setPlaceholderText(bi(
            "水位の自動重み付け時のみ。空欄は未評価",
            "Automatic weighting only. Blank = unknown",
        ))
        depth_u.setToolTip(bi(
            "補正後の測深値に共通の標準不確かさ。水位の成分は含めません。",
            "Common standard uncertainty of adjusted depth. Exclude water.",
        ))
        if not area:
            form.addRow(
                QLabel(
                    bi("水位の指定がない場合は時刻整形のみ。補正済み点は作成しません。",
                       "No water selected: time formatting only.")
                )
            )
    directory = file(_t("保存先"), None, plugin.directory)
    zone = field(bi("現地時差（取得日・水位）", "UTC offset") if raw
                 else _t("現地時差（取得日・Excel）"), "+09:00")
    survey = QComboBox()
    survey.addItems([_t("面測量"), _t("測線測量"), _t("未確認")])
    form.addRow(_t("測量方式"), survey)
    if not area:
        survey.setCurrentIndex(2)
    zero = QCheckBox(
        _t(
            "(0°, 0°) を実座標として許可（直接入力のみ。登録済みは設定を継承）"
        )
    )
    form.addRow(zero)
    datum = field(
        bi("高さ基準名", "Vertical datum")
        if single
        else _t("共通の高さ基準名")
    )
    datum.setObjectName("waterDatum")
    evidence = field(_t("確認根拠（空欄は暫定）"))
    group = QgsCollapsibleGroupBox(_t("詳細設定"))
    detail = QFormLayout(group)
    if area:
        if mode == "profile":
            sections = combo("line")
            form.addRow(_t("確定測線（全線）"), sections)
        if mode == "area":
            hint = QLabel()
            hint.setObjectName("inherited")
            hint.setWordWrap(True)
            form.addRow(hint)
        region = combo("polygon")
        exclude = combo("polygon")
        form.addRow(_t("外周（空欄は自動支持）"), region)
        form.addRow(_t("除外（1件選択）"), exclude)
        from .boundary_tool import controls

        buttons = controls(plugin, d, form, region, directory, _t("外周"))
        buttons += controls(plugin, d, form, exclude, directory, _t("除外"))
        local = QCheckBox(
            _t("外周内だけで孤立を再判定（新方式・既定は全点で判定）")
        )
        form.addRow(local)
        interp = QComboBox()
        interp.addItems(["TIN", "IDW"])
        form.addRow(_t("補間"), interp)
        h = field(_t("格子幅 m"), "0.25")
        if not single:
            eps = field(_t("積算閾値 m"), "0")
            from .lod_ui import Controls, caption

            detection = Controls(eps)
            form.addRow(detection)
        if mode in ("single", "area", "batch"):
            from .storage_ui import Controls as StorageControls

            storage_controls = StorageControls(form)
        lat = field(_t("原点緯度 °（空欄は自動）"), "", detail)
        lon = field(_t("原点経度 °"), "", detail)
        cfg = [
            field(n, x, detail)
            for n, x in zip(
                [
                    _t("最大辺 m"),
                    _t("近傍半径 m"),
                    _t("IDW指数"),
                    _t("最大近傍数 k"),
                    _t("孤立距離 m"),
                    _t("格子シフト m"),
                ],
                ["10", "5", "2", "8", "5", "0"],
            )
        ]

        def toggle():
            for j in [2, 3]:
                cfg[j].setEnabled(interp.currentIndex() == 1)

        interp.currentIndexChanged.connect(toggle)
        toggle()
        detail.addRow(
            QLabel(_t("孤立距離0でOFF。未支持域に標高を外挿しません。"))
        )
        normalize = QCheckBox(
            _t("境界判定を統一（向き・微小な座標誤差を考慮）")
        )
        normalize.setToolTip(
            _t(
                "面解析のみ。反時計回りにそろえて外周線を含め、"
                "除外線は除きます。交差の接触許容差は 5 nm。"
                "既定は従来の入力順です。"
            )
        )
        detail.addRow(normalize)
        if not single:
            sensitivity = QCheckBox(_t("感度分析"))
            detail.addRow(sensitivity)
    if raw:
        raw_map = QCheckBox(bi(
            "標準の測深CSVも列と単位を指定する", "Map native sounding CSVs too",
        ))
        raw_map.setObjectName("mapSoundings")
        water_map = QCheckBox(bi(
            "水位XLSXも列と単位を指定する", "Map water workbooks too",
        ))
        water_map.setObjectName("mapWater")
        detail.addRow(raw_map)
        detail.addRow(water_map)
        clock = field(_t("時計加算 秒"), "0", detail)
        offset = field(_t("喫水加算 m"), "0", detail)
        sound = QCheckBox(_t("音速補正"))
        detail.addRow(sound)
        sal = field(_t("塩分 PSU"), "0", detail)
        speed = field(_t("基準音速 m/s"), "1500", detail)
        for item in (sal, speed):
            item.setEnabled(False)
            sound.toggled.connect(item.setEnabled)
    form.addRow(group)
    group.setCollapsed(True)
    advanced = group
    zoom = QCheckBox(_t("結果にズーム"))
    zoom.setChecked(plugin.zoom)
    form.addRow(zoom)
    hide = QCheckBox(_t("成功後に使用した入力点を隠す（06で復元）"))
    if area:
        from .display_grid import Fields

        group = QgsCollapsibleGroupBox(
            _t("表示設定 ｜ ラスタ（格子値を保持）")
        )
        display = Fields(QFormLayout(group), single=single)
        group.setCollapsed(True)
        form.addRow(group)
        hide.setChecked(True)
        form.addRow(hide)
    go = QPushButton(_t("入力概要を確認 → 実行"))
    v.addWidget(go)
    if mode == "area":
        from .saved_form import PairControls

        locked = dict(
            zone=zone,
            survey=survey,
            datum=datum,
            evidence=evidence,
            zero=zero,
            local=local,
            normalize=normalize,
            region=region,
            exclude=exclude,
            interp=interp,
            h=h,
            lat=lat,
            lon=lon,
            sensitivity=sensitivity,
            hide=hide,
        )
        locked.update(
            zip(("edge", "radius", "power", "k", "isolate", "shift"), cfg)
        )
        for key, widget in locked.items():
            widget.setObjectName("option_" + key)
        eps.setObjectName("threshold")
        pair = PairControls(
            [box for box, _ in inputs], locked, buttons, hint, go
        )
    if mode in ("area", "single"):
        bind_common(inputs, datum)

    def num(edit):
        try:
            n = float(edit.text())
            key = edit.accessibleName()
            if math.isfinite(n) and abs(n) <= 1e8:
                if (
                    key
                    in (
                        _t("格子幅 m"),
                        _t("最大辺 m"),
                        _t("近傍半径 m"),
                        _t("IDW指数"),
                    )
                    and n <= 0
                ):
                    raise ValueError()
                if (
                    key
                    in (
                        _t("孤立距離 m"),
                        _t("積算閾値 m"),
                        _t("格子シフト m"),
                    )
                    and n < 0
                ):
                    raise ValueError()
                if key == _t("最大近傍数 k") and (
                    not n.is_integer() or not 3 <= n <= 64
                ):
                    raise ValueError()
                return n
        except ValueError:
            pass
        advanced.setCollapsed(False)
        edit.setFocus()
        edit.selectAll()
        raise ValueError(
            edit.accessibleName()
            + _t(
                " の範囲を確認してください。有限値を入力し、"
                "幅・半径・辺・指数は正、近傍数は3～64の整数です。"
            )
        )

    def prepare(conversions):
        target = w.validate(directory.text()) if directory.text() else None
        if not target:
            raise ValueError(_t("保存先を指定してください。"))
        tz = zone.text().strip()
        w.c.parse_timezone(tz)
        if not tz:
            raise ValueError(_t("時差を指定してください。"))
        kind = ["area", "line", "unknown"][survey.currentIndex()]
        if area and kind != "area":
            raise ValueError(_t("河床面には面測量が必要です。"))
        registered = set()
        unconfirmed = False
        paths = []
        refs = []
        parents = []
        names = []
        beds = []
        zones = []
        policies = []
        proofs = []
        groups = []
        direct = set()
        for i, (box, it) in enumerate(inputs):
            if raw and raw_inputs.groups[i]:
                for group in raw_inputs.groups[i].groups():
                    if not all(p.is_file() for p in group):
                        raise ValueError(_t("CSVが見つかりません。"))
                    direct.add(len(groups))
                    groups.append(group)
                    paths.extend(group)
                    names.append(", ".join(p.name for p in group))
                    policies.append(zero.isChecked())
                    proofs.append("")
                continue
            map_layer = selected(box) if box else None
            if map_layer and raw:
                p, m = L.original(map_layer, parts=True)
                if m.get("method") in ("line", "area"):
                    registered.add(m["method"])
                zones.append(m["zone"])
                parents.append(m["run_id"])
                names.append(map_layer.name())
            elif map_layer:
                p, link = L.source(map_layer)
                root, m, j = link
                if m["method"] == "line":
                    raise ValueError(
                        _t("測線測量として登録されたデータです。")
                    )
                if L.role(map_layer) == "bed":
                    beds.append(link)
                if m.get("datum_revision", {}).get("state") == "name_only":
                    unconfirmed = True
                refs.append(m["datum"])
                parents.append(m["surveys"][j]["dataset_id"])
                zones.append(m["zone"])
                names.append(map_layer.name())
            elif it.text():
                direct.add(len(groups))
                p = Path(it.text())
                names.append(p.name)
            elif i and not area:
                continue
            else:
                raise ValueError(
                    _t("入力レイヤまたはCSVを選択してください。")
                )
            selection = p if isinstance(p, tuple) else (p,)
            if not all(item.is_file() for item in selection):
                raise ValueError(_t("CSVが見つかりません。"))
            policies.append(
                m.get("allow_zero", False)
                if map_layer
                else zero.isChecked()
            )
            proofs.append(
                m.get("evidence", "") if map_layer and not raw else ""
            )
            paths.extend(selection)
            groups.append(selection)
        if registered:
            if len(registered) > 1 or (
                kind != "unknown" and kind not in registered
            ):
                raise ValueError(
                    _t("登録された測量方式と指定が異なります。")
                )
            kind = next(iter(registered))
        if len(set(zones)) > 1:
            raise ValueError(_t("登録された時差が異なります。"))
        if zones:
            tz = zones[0]
        if len(set(filter(None, refs + [datum.text().strip()]))) > 1:
            raise ValueError(_t("高さ基準名が一致しません。"))
        base = datum.text().strip() or (
            refs[0]
            if refs and all(refs) and len(refs) == len(paths)
            else ""
        )
        kw = dict(
            datum=base,
            evidence=evidence.text().strip(),
            method=kind,
            parents=parents,
            zone=tz,
        )
        if len(set(policies)) != 1:
            raise ValueError(
                _t("GPS原点設定が異なります。別々に処理してください。")
            )
        if len(set(filter(None, proofs + [kw["evidence"]]))) > 1:
            raise ValueError(_t("確認根拠が異なります。"))
        if all(proofs) and not kw["evidence"] and base:
            kw["evidence"] = proofs[0]
        kw["allow_zero"] = policies[0]
        if unconfirmed and kw["evidence"]:
            raise ValueError(
                _t(
                    "基準名のみの測点です。根拠欄を空にして暫定比較するか、"
                    "02で確認済みとして登録してください。"
                )
            )
        if kw["evidence"] and not base:
            raise ValueError(_t("基準名が必要です。"))
        wi = None
        clockval = 0
        note = [
            survey.currentText()
            + _t("\u3000時差 {0}\u3000高さ基準 {1}\u3000単位 m").format(
                tz, base or _t("未確認")
            )
        ]
        note.append(
            _t("GPS (0°,0°)｜{0}\u3000確認根拠 {1}").format(
                _t("許可") if policies[0] else _t("欠測"),
                kw["evidence"] or _t("未確認"),
            )
        )
        if raw:
            clockval = num(clock)
            o = dict(
                version=method.currentIndex() + 1,
                clock=clockval,
                offset=num(offset),
                sound=sound.isChecked(),
                salinity=num(sal) if sound.isChecked() else 0,
                speed=num(speed) if sound.isChecked() else 1500,
            )
            if not 0 <= o["salinity"] <= 45 or o["speed"] <= 0:
                raise ValueError(_t("塩分0～45、基準音速は正値です。"))
            # Resolve the actual registered zone before calendar conversion.
            with w.policy.scope(policies[0]):
                groups = [
                    tuple(conversions.convert(
                        d, path, True, tz, raw_map.isChecked()
                    ) for path in group) if j in direct else group
                    for j, group in enumerate(groups)
                ]
            paths = [p for group in groups for p in group]
            xl = multiple or excel.text().strip()
            if selected(waterbox):
                xl, m = L.original(selected(waterbox))
                parents.append(m["run_id"])
                if m["zone"] != tz:
                    raise ValueError(
                        _t("水位表の登録時差と入力時差が異なります。")
                    )
            else:
                xl = conversions.water(d, xl, tz, water_map.isChecked())
            multi_water = isinstance(xl, wm.WaterSet)
            if conversions.records:
                kw["conversions"] = conversions
                for record in conversions.records:
                    note.append(bi(
                        "列・単位変換｜{0} → {1}",
                        "Column and unit conversion｜{0} → {1}",
                    ).format(record["name"], record["normalized"]))
            if multi_water or any(len(g) > 1 for g in groups):
                note.append(bi(
                    "統合レイヤ｜再利用のため入力のコピーを merged_inputs に保存します。"
                    "他の列やシートも含む場合があります。共有前に内容を確認してください。",
                    "Merged layers｜Copies in merged_inputs enable reuse. "
                    "Check for extra sheets or columns before sharing.",
                ))
            if depth_u.isEnabled() and depth_u.text().strip():
                u = num(depth_u)
                if u < 0:
                    raise ValueError(bi(
                        "測深 u は0以上です。",
                        "Depth uncertainty must be nonnegative.",
                    ))
                o["depth_u_m"] = u
                note.append(bi(
                    "全調査共通の測深 u（独立） ", "Independent depth u "
                ) + f"{u:g} m")
            kw.update(correction=o, water=xl)
            if xl:
                if multi_water and wm.check(xl) != base:
                    raise ValueError(_t("高さ基準名が一致しません。"))
                try:
                    merged = wm.load(xl, tz) if multi_water else None
                    wi = w.water_info(merged or xl, tz)
                except wm.Conflict as exc:
                    water_ui.show_conflict(d, exc)
                    return
                note.append(
                    _t(
                        "{0}\u3000{1}\u3000{2}件\u3000標高{3}\n{4}\u3000間隔"
                        " {5} ～ {6} 秒（長い空白に注意）"
                    ).format(
                        water_ui.label(xl) if multi_water else Path(xl).name,
                        method.currentText(),
                        wi["rows"],
                        _t("あり") if wi["elevation"] else _t("なし"),
                        " ～ ".join(wi["local"]),
                        min(wi["intervals_s"]),
                        max(wi["intervals_s"]),
                    )
                )
            else:
                note.append(_t("時刻整形のみ。水位補正なし"))
            if area and (not wi or not wi["elevation"]):
                raise ValueError(_t("一括解析には水面標高が必要です。"))
        individual = raw and raw_inputs.individual
        if individual:
            note.append(survey_ui.shared(len(groups), bool(wi)))
        if len(groups) != len(paths):
            kw["survey_groups"] = tuple(map(len, groups))
        previews = [None] * len(groups)
        linked = area and not single and detection.linked()
        if linked and raw:
            from .bed_limit import Preview

            if not merged:
                raise minlod.LimitError(bi(
                    "水位ファイルの「複数…」で自動重み付けを指定してください。",
                    "Select automatic weighting in Multiple workbooks.",
                ))
            previews = [
                Preview(merged, "previous" if method.currentIndex()
                        else "linear", o.get("depth_u_m"))
                for _ in groups
            ]
        if mapped:
            xyz_files.settings(paths, kw)
        with w.policy.scope(policies[0]):
            stats = [
                xyz_files.describe(i, group[0], kw)
                if mapped and xyz_files.choices[i] else w.describe(
                    group[0], raw, tz, clockval, wi, raw and sound.isChecked(),
                    collector,
                ) if len(group) == 1 else w.describe_group(
                    group, tz, clockval, wi, sound.isChecked(), collector,
                )
                for i, (group, collector) in enumerate(zip(groups, previews))
            ]
        if mapped:
            for s in stats:
                w.xyz.verify_datum(s, base, kind)
            if "xyz_mappings" in kw:
                kw["xyz_expected"] = [s.get("xyz_import") for s in stats]
        if wi and "sources" in wi:
            note.append(water_ui.summary(wi))
            for name, stat in zip(names, stats):
                if stat["outside"] + stat["gap_rows"] == stat["total"]:
                    raise ValueError(name + " — " + bi(
                        "全測点が水位の観測範囲外または空白内です。"
                        "時差・観測時刻・最大間隔と対象ファイルを確認してください。",
                        "All soundings fall outside the water record or "
                        "in gaps. Check offset, times, interval and files.",
                    ))
        elif wi:
            note.append(
                _t("代表間隔｜{0} 分\u3000中央値の1.5倍超 {1} 区間").format(
                    format(wi["typical"] / 60, "g"), len(wi["gaps"])
                )
            )
            if wi["gaps"]:
                note.append(
                    _t(
                        "注意｜長い間隔でも従来の補正方式を適用します。観測表を確認してください。"
                    )
                )
        hashes = [
            digest for s in stats
            for digest in (s["source_hashes"] if "source_hashes" in s
                           else [s["sha256"]])
        ]
        w.xyz.distinct(hashes, {
            i: s["xyz_import"] for i, s in enumerate(stats)
            if "xyz_import" in s
        })
        indices = range(len(stats))
        if individual:
            indices = sorted(indices, key=lambda j: stats[j]["local"])
        for i in indices:
            s = stats[i]
            if individual:
                title = bi("調査 {0}｜", "Survey {0}｜").format(i + 1)
            elif single:
                title = bi("調査　", "Survey  ")
            else:
                title = [_t("元\u3000"), _t("先\u3000")][i]
            if len(groups[i]) > 1:
                title += survey_ui.summary(s) + "\n"
                note.append(title + "\n".join(
                    bi("入力｜", "Input｜") + p.name for p in groups[i]
                ) + "\n" + details(s))
            else:
                note.append(title + names[i] + "\n" + details(s))
        if raw:
            note.append(
                _t(
                    "補正前のため補正水深・河床高の件数は未集計。有効はGPSと正水深。"
                )
            )
        if area:
            if single and not stats[0].get("xyz") and (
                not stats[0]["refs"]
                or stats[0]["missing_bed"] == stats[0]["total"]
            ):
                raise ValueError(
                    bi(
                        "河床標高には水面標高と基準水面が必要です。"
                        "02で水面標高を使って補正してください。"
                        "深さだけを見る場合は03の等水深線図を選びます。",
                        "Bed elevation needs a water surface elevation and "
                        "reference. Correct in 02 or map depths in 03.",
                    )
                )
            if not raw:
                w.xyz.check_pair(stats)
                if (any(s.get("xyz") for s in stats)
                        and stats[0]["refs"] != stats[-1]["refs"]):
                    note.append(bi(
                        "基準水面が異なります。同じ高さ基準での底面標高を比較し、"
                        "共通の水深は出力しません。",
                        "Water references differ. Compare bed elevations "
                        "on one vertical datum. No shared depth surface.",
                    ))
                if linked and any(s.get("xyz") for s in stats):
                    raise minlod.LimitError(bi(
                        "XYZには水位の誤差情報がありません。手動設定を選んでください。",
                        "XYZ has no gauge budget. Use manual settings.",
                    ))
            if not single:
                if linked:
                    from .bed_limit import pair as linked_pair

                    budgets = ([p.budget for p in previews]
                               if raw else linked_pair(paths))
                    spec = detection.from_inputs(budgets)
                else:
                    spec = detection.value()
                if spec:
                    kw["lod_spec"] = spec
                    note.append(caption(spec))
            if beds:
                if len(beds) != 2 or selected(region) or selected(exclude):
                    raise ValueError(
                        _t(
                            "保存面2枚を選び、領域の指定を解除してください。"
                        )
                    )
                inherited = pair.validate(beds)
                meta = beds[0][1]["area"]
                kw["inside_only"] = meta.get("inside_only", False)
                kw.update(
                    origin=meta["origin"],
                    beds=beds,
                    opt=w.replace(
                        w.sf.Options(**meta["settings"]), epsilon=num(eps)
                    ),
                )
                note.append(
                    _t(
                        "保存面から継承｜原点 {0}\u3000{1}\u3000除外 {2}"
                        " 件\u3000格子シフト {3} m"
                    ).format(
                        meta["origin"],
                        _t("指定外周") if meta["outer"] else _t("自動支持"),
                        len(meta["holes"]),
                        format(inherited[0].shift, "g"),
                    )
                )
                note.append(
                    _t(
                        "今回の積算閾値｜{0} m（保存時は元 {1} m、先 {2}"
                        " m）\u3000再補間なし、感度分析なし"
                    ).format(
                        format(num(eps), "g"),
                        format(inherited[0].epsilon, "g"),
                        format(inherited[1].epsilon, "g"),
                    )
                )
            else:
                kw["normalize_edges"] = normalize.isChecked()
                kw["inside_only"] = local.isChecked()
                if local.isChecked() and not selected(region):
                    raise ValueError(_t("領域内再判定には外周が必要です。"))
                e, r, p, k, iso, shift = [
                    num(item) if item.isEnabled() else default
                    for item, default in zip(cfg, [10, 5, 2, 8.0, 5, 0])
                ]
                if not k.is_integer():
                    raise ValueError(_t("k は整数です。"))
                opt = w.sf.Options(
                    interp.currentText(),
                    num(h),
                    e,
                    r,
                    p,
                    int(k),
                    iso,
                    0.0 if single else num(eps),
                    shift,
                )
                kw.update(
                    opt=opt,
                    origin=(
                        [num(lat), num(lon)]
                        if lat.text() or lon.text()
                        else None
                    ),
                    region=L.polygon(selected(region), selected(exclude)),
                )
            kw["opt"].validate()
            if (mode in ("single", "area", "batch")
                    and storage_controls.enable.isChecked()):
                kw["storage_spec"] = storage_controls.read(
                    kw["datum"], bool(beds), note
                )
            kw["sensitivity"] = (
                not single and not beds and sensitivity.isChecked()
            )
            o = kw["opt"]
            region_name = (
                _t("保存面")
                if beds
                else _t("自動・除外あり")
                if kw.get("region") and not kw["region"][0]
                else _t("指定外周")
                if kw.get("region")
                else _t("自動")
            )
            if single:
                note.append(
                    bi(
                        "河床標高図｜{0}　格子 {1:g} m　孤立 {2:g} m　{3}\n"
                        "範囲｜{4}　辺 {5:g} m　半径 {6:g} m\n"
                        "今回の設定｜原点 {7}　格子シフト {8:g} m",
                        "Bed elevation | {0}  Cell {1:g} m  Isolation "
                        "{2:g} m  "
                        "{3}\nExtent | {4}  Edge {5:g} m  Radius {6:g} m\n"
                        "Settings | Origin {7}  Grid shift {8:g} m",
                    ).format(
                        o.method,
                        o.h,
                        o.isolate,
                        _t("領域内判定")
                        if kw["inside_only"]
                        else _t("従来判定"),
                        region_name,
                        o.edge,
                        o.radius,
                        kw["origin"] or _t("自動"),
                        o.shift,
                    )
                )
            else:
                note.append(
                    _t(
                        "補間｜{0}\u3000格子 {1} m\u3000積算閾値 {2}"
                        " m\u3000孤立 {3} m\u3000{4}\n範囲｜{5}\u3000辺 {6}"
                        " m\u3000半径 {7} m"
                    ).format(
                        o.method,
                        format(o.h, "g"),
                        format(o.epsilon, "g"),
                        format(o.isolate, "g"),
                        _t("領域内判定")
                        if kw["inside_only"]
                        else _t("従来判定"),
                        region_name,
                        format(o.edge, "g"),
                        format(o.radius, "g"),
                    )
                    + _t(
                        "\n差分は先 − 元。領域・基準・根拠の不足時は暫定。"
                    )
                )
            if o.method == "IDW":
                note.append(
                    _t("IDW｜指数 {0}\u3000最大近傍数 {1}").format(
                        format(o.power, "g"), o.k
                    )
                )
            if not beds and not single:
                note.append(
                    _t(
                        "今回の設定｜原点 {0}\u3000格子シフト {1}"
                        " m\u3000感度分析 {2}"
                    ).format(
                        kw["origin"] or _t("比較元から自動"),
                        format(o.shift, "g"),
                        _t("あり") if kw["sensitivity"] else _t("なし"),
                    )
                )
            note.append(
                _t(
                    "境界方式｜局所EN・中心で採否、セル全体を積算。"
                    "外周外・除外域に一部重なる場合があります。"
                )
            )
            if (beds and (meta["outer"] or meta["holes"])) or kw.get(
                "region"
            ):
                note.append(
                    _t("境界線上｜")
                    + (
                        _t(
                            "反時計回りに統一。外周線を含め、除外線は除く。接触許容差 5 nm。"
                        )
                        if normalize.isChecked()
                        else _t(
                            "従来判定。線上の測点やセル中心は描いた向きで採否が変わる場合があります。"
                        )
                    )
                )
            if (
                len(stats) == 2
                and all(len(s["date"]) == 10 for s in stats)
                and not st.ordered(*stats)
            ):
                note.insert(
                    0,
                    _t(
                        "比較順を確認｜逆順、時刻不明または時間帯の重複があります。"
                    ),
                )
            style = display.get()
            note.append(
                _t(
                    "表示専用｜{0}\u3000不透明度 {1}%\u3000格子線"
                    " {2}\u3000ズーム {3}"
                ).format(
                    (
                        _t("連続色")
                        if style["continuous"]
                        else str(style["classes"]) + _t("階級")
                    ),
                    style["opacity"],
                    _t("表示") if style["grid"] else _t("非表示"),
                    _t("あり") if zoom.isChecked() else _t("なし"),
                )
            )
            if mode == "profile":
                line = selected(sections)
                L.checked(line)
                kw["profiles"] = lines.confirmed(line)
        if any(s["missing_time"] and not s.get("xyz") for s in stats):
            note.append(
                _t(
                    "注意\u3000取得時刻の欠測あり。日付は時刻のある行のみで判定。"
                )
            )
        if not ask(
            win,
            _t("全件概要 ｜ WGS84・選択にかかわらず全測点"),
            "\n\n".join(note),
            True,
            **(
                {
                    "confirm": bi(
                        "内容を確認して河床標高図を作成",
                        "Confirm and map bed elevation",
                    )
                }
                if single
                else {}
            ),
        ):
            return
        kw["expected"] = hashes + ([wi["sha256"]] if wi else [])
        plugin.zoom = zoom.isChecked()
        plugin.directory = str(target)

        state = [_t("入力検証")]

        def worker(task):
            def progress(s):
                state[0] = str(s)
                if hasattr(s, "percent"):
                    task.setProgress(s.percent)

            try:
                result = w.run(
                    target, mode, paths, cancel=task.isCanceled,
                    progress=progress, **kw,
                )
                task.setProgress(100)
                return result
            finally:
                conversions.close()

        worker.stage = state
        hidden = (
            [
                box.currentData()
                for box, it in inputs
                if box
                and box.currentData()
                and L.role(selected(box)) in ("raw", "point")
            ]
            if hide.isChecked()
            else []
        )
        if not area:
            style = None
        boundaries = (
            [
                (box.currentData(), hole)
                for box, hole in ((region, False), (exclude, True))
                if box.currentData()
            ]
            if area and not beds
            else []
        )

        def complete(result):
            from .overlay import upgrade_boundary

            for layer_id, hole in boundaries:
                upgrade_boundary(
                    QgsProject.instance().mapLayer(layer_id), hole
                )
            if (
                mode in ("area", "batch", "profile")
                and not result[1]["area"]["outer"]
            ):
                from .domain import review

                try:
                    result = review(win, result)
                except Exception as exc:
                    from .support import warn

                    warn(win, exc)
            if style:
                show(plugin, result, style)
            else:
                plugin.show(result)
            for lid in hidden:
                node = QgsProject.instance().layerTreeRoot().findLayer(lid)
                if node and node.itemVisibilityChecked():
                    plugin.hidden.add(lid)
                    node.setItemVisibilityChecked(False)

        d.accept()
        plugin.start(worker, complete)
        return True

    def submit():
        conversions = input_files.Conversions()
        queued = False
        try:
            queued = prepare(conversions)
        except input_files.Cancelled:
            return
        except minlod.LimitError as e:
            QMessageBox.warning(
                d, bi("検出限界の設定を確認", "Check minLoD"), str(e)
            )
        except Exception as e:
            from .support import warn

            warn(d, e)
        finally:
            if not queued:
                conversions.close()

    go.clicked.connect(submit)
    d.exec()
