"""Explicit preview for nonstandard data. The user confirms each mapping."""

from collections import Counter
from html import escape
from itertools import islice
from pathlib import Path
from qgis.PyQt.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QMessageBox,
)
from . import forms, workflow as w, layers, support, import_tools as io
from .i18n import bi


def _examples(rows, width):
    """Most frequent nonzero observation's integer part per column."""
    counts = [Counter() for _ in range(width)]
    for row in rows:
        for bucket, text in zip(counts, row):
            try:
                value = float(text)
            except (TypeError, ValueError):
                continue
            if 0 < abs(value) < 1e16 and value != -9999:
                integer = ("-" if value < 0 else "") + str(int(abs(value)))
                bucket[integer] += 1
    return [c.most_common(1)[0][0] if c else "—" for c in counts]


def combo(items):
    b = QComboBox()
    for name, data in items:
        b.addItem(name, data)
    return b


def dialog(plugin):
    win = plugin.iface.mainWindow()
    name = QFileDialog.getOpenFileName(
        win,
        bi("測深CSV・ZIP または 水位XLSX", "Soundings CSV/ZIP or water XLSX"),
        "",
        "CSV / ZIP / Excel (*.csv *.zip *.xlsx)",
    )[0]
    if not name:
        return
    path = Path(name)
    raw = path.suffix.lower() != ".xlsx"
    expected = w.sha(path)
    d = QDialog(win)
    d.resize(740, 620)
    d.setWindowTitle(
        bi("列を選んで取り込む", "Import with column mapping")
        + " | "
        + path.name
    )
    layout = QVBoxLayout(d)
    preview = QTableWidget()
    preview.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    layout.addWidget(preview, 1)
    form = QFormLayout()
    layout.addLayout(form)
    zone = QLineEdit("+09:00")
    form.addRow(bi("現地時差", "UTC offset"), zone)
    start, end = QSpinBox(), QSpinBox()
    start.setRange(1, 1000000)
    end.setRange(1, 1000000)
    form.addRow(bi("データ開始行", "First data row"), start)
    if raw:
        labels = [
            bi("緯度", "Latitude"),
            bi("経度", "Longitude"),
            bi("水深 (m)", "Depth (m)"),
            bi("水温 (℃)・任意", "Temperature (°C), optional"),
            bi("時刻", "Timestamp"),
        ]
        examples = list(islice(io.csv_source(path), 4096))
        sample = examples[:25]
        if not sample or max(map(len, sample)) > 26:
            raise ValueError(
                bi(
                    "1～26列のCSVを指定してください。",
                    "Select CSV with 1–26 columns.",
                )
            )
        unit = combo(
            [
                (
                    bi("自動（UNIX秒・ミリ秒）", "Automatic (UNIX s/ms)"),
                    "auto",
                ),
                ("UNIX ms", "ms"),
                ("UNIX s", "s"),
            ]
        )
        method = combo(
            [
                (bi("方式未確認", "Unspecified"), "unknown"),
                (bi("面測量", "Area"), "area"),
                (bi("測線測量", "Line"), "line"),
            ]
        )
        zero = QCheckBox(
            bi("(0,0) を実座標として使用", "Allow actual (0,0) coordinates")
        )
        form.addRow(bi("時刻単位", "Time unit"), unit)
        form.addRow(bi("測量方式", "Survey type"), method)
        form.addRow(zero)
        zoom = QCheckBox(
            bi(
                "登録後に生測点範囲にズーム",
                "Zoom to raw soundings after import",
            )
        )
        zoom.setChecked(True)
        form.addRow(zoom)
    else:
        labels = [
            bi("日付列・任意", "Date, optional"),
            bi("時刻または日時", "Time or date and time"),
            bi("水位", "Level"),
            bi("水面標高・任意", "Surface elevation, optional"),
        ]
        names, _ = io.sheet_data(path, 0, zone.text())
        sheet = combo([(s, i) for i, s in enumerate(names)])
        form.addRow(bi("シート", "Sheet"), sheet)
        form.addRow(bi("データ終了行", "Last data row"), end)
        date = QLineEdit()
        date.setPlaceholderText("YYYY-MM-DD")
        form.addRow(bi("時刻のみの開始日", "Start date for time only"), date)
        scale = combo([("m", 1.0), ("cm", 0.01), ("mm", 0.001)])
        form.addRow(bi("水位・標高の単位", "Unit for both heights"), scale)
        rollover = QCheckBox(
            bi(
                "日付省略時に12時間以上の逆転を翌日とする",
                "Allow midnight rollover (backstep ≥12 h)",
            )
        )
        form.addRow(rollover)
        as_el = QCheckBox(
            bi(
                "水位列の値を水面標高（EL）として使用",
                "Use the level column as elevation (EL)",
            )
        )
        form.addRow(as_el)
        sheet_rows = {}
    boxes = [QComboBox() for _ in labels]
    for label, box in zip(labels, boxes):
        form.addRow(label, box)
    hint = QLabel(
        bi(
            "先頭25行まで表示。単位・日付・列を確認してください。原本のコピーと列設定を保存します。",
            "First 25 rows. Verify units, date and columns. "
            "A copy and the mapping will be retained.",
        )
    )
    default_hint = hint.text()
    hint.setWordWrap(True)
    layout.addWidget(hint)
    buttons = QHBoxLayout()
    layout.addLayout(buttons)
    go, cancel = (
        QPushButton(bi("確認して登録", "Review and import")),
        QPushButton(bi("取消", "Cancel")),
    )
    buttons.addWidget(go)
    buttons.addWidget(cancel)
    cancel.clicked.connect(d.reject)

    def update_time():
        if raw or not sheet_rows:
            return
        fields = [b.currentData() for b in boxes]
        try:
            tz = io.c.parse_timezone(zone.text().strip())[0]
        except ValueError:
            tz = None
        combined = io.combined_column(sheet_rows, start.value(), fields, tz)
        date.setEnabled(fields[0] is None and not combined)
        rollover.setEnabled(not combined)
        for i in range(preview.rowCount()):
            for j, value in sheet_rows.get(i + 1, {}).items():
                item = preview.item(i, j)
                if not item:
                    continue
                text = str(value)
                if j == fields[1]:
                    try:
                        if combined:
                            stamp = io.combined_time(value, tz)
                            text = io.rounded(stamp, True).isoformat(
                                " ", timespec="milliseconds"
                            )
                        else:
                            text = str(
                                io.dt.timedelta(seconds=io.clock(value))
                            )
                    except (TypeError, ValueError, OverflowError):
                        pass
                item.setText(text[:100])
                item.setToolTip(escape(str(value)[:100]))
        preview.resizeColumnsToContents()

    def refresh():
        go.setEnabled(False)
        hint.setText(default_hint)
        if raw:
            rows = sample
            offset = next(
                (
                    i
                    for i, row in enumerate(rows)
                    if any(cell.strip() for cell in row)
                ),
                0,
            )
            try:
                first, cols = io.obs.infer(rows[offset])
                first += offset
            except (TypeError, ValueError):
                first, cols = offset + 1, [None] * 5
        else:
            sheet_rows.clear()
            _, data = io.sheet_data(path, sheet.currentData(), zone.text())
            if not data:
                preview.clear()
                preview.setRowCount(0)
                preview.setColumnCount(0)
                for box in boxes:
                    box.clear()
                date.clear()
                hint.setText(
                    bi(
                        "A～Z列にデータがありません。シートを選び直してください。",
                        "No data in A–Z. Choose another sheet.",
                    )
                )
                return
            first, cols, title = io.suggest(
                data, sheet.currentText(), io.c.parse_timezone(zone.text())[0]
            )
            as_el.setChecked(io.elevation_header(data, first, cols[2]))
            date.setText(title)
            end.setValue(max(data))
            width = max(max(r) for r in data.values()) + 1
            rows = [
                [data.get(i, {}).get(k, "") for k in range(width)]
                for i in range(1, min(max(data), 25) + 1)
            ]
            if io._small_height_unit(rows[: first - 1] if first > 1 else rows):
                scale.setCurrentIndex(-1)
                hint.setText(
                    bi(
                        "cm または mm の表記があります。水位と標高が同じ単位か確認し、単位を選択してください。",
                        "Found cm or mm. Check that both heights "
                        "use the same unit and choose it.",
                    )
                )
            else:
                scale.setCurrentIndex(0)
        start.setValue(first)
        letters = [chr(65 + i) for i in range(max(map(len, rows)))]
        preview.clear()
        preview.setColumnCount(len(letters))
        preview.setHorizontalHeaderLabels(letters)
        preview.setRowCount(len(rows))
        for i, row in enumerate(rows):
            for j, value in enumerate(row):
                text = str(value)
                preview.setItem(i, j, QTableWidgetItem(text[:100]))
        if raw:

            def update_examples():
                values = _examples(examples[start.value() - 1:], len(letters))
                preview.setHorizontalHeaderLabels(
                    [f"{k}  ({v})" for k, v in zip(letters, values)]
                )
                for field in boxes:
                    for j, value in enumerate(values, 1):
                        field.setItemText(j, f"{letters[j - 1]}  ({value})")
                preview.resizeColumnsToContents()

            start.valueChanged.connect(update_examples)
            hint.setWordWrap(True)
            hint.setText(
                bi(
                    "先頭25行を表示。括弧内は先頭4096行内の開始行以降で多い整数部"
                    "（0値・空欄・−9999を除外した参考値）。列と単位を確認してください。",
                    "First 25 rows. Parentheses show common integer parts "
                    "from the start row through row 4096, ignoring blanks, "
                    "zeros and -9999. Check columns and units.",
                )
            )
        preview.resizeColumnsToContents()
        for box, idx in zip(boxes, cols):
            box.clear()
            box.addItem("—", None)
            for i, letter in enumerate(letters):
                box.addItem(letter, i)
            box.setCurrentIndex(0 if idx is None else idx + 1)
        if raw:
            update_examples()
        else:
            sheet_rows.update(data)
            update_time()
        go.setEnabled(True)

    def changed():
        try:
            refresh()
        except Exception as e:
            support.warn(d, e)

    def submit():
        try:
            tz = zone.text().strip()
            w.c.parse_timezone(tz)
            cols = [b.currentData() for b in boxes]
            used = [i for i in (cols if raw else cols[1:]) if i is not None]
            required = (0, 1, 2, 4) if raw else (1, 2)
            if any(cols[i] is None for i in required) or len(used) != len(
                set(used)
            ):
                raise ValueError(
                    bi(
                        "必須列の未選択または重複があります。",
                        "Missing or duplicate required field.",
                    )
                )
            spec = dict(start=start.value(), columns=cols)
            if raw:
                spec.update(type="csv", unit=unit.currentData())
                example = next(
                    islice(io.csv_source(path), start.value() - 1, None), []
                )
                _, record, status = io.obs.canonical(
                    example, cols, unit.currentData()
                )
                text = (
                    f"WGS84 ({record[0]}, {record[1]}) [{status}]\n"
                    f"{record[2]} m   "
                    + w.stamp(record[4], w.c.parse_timezone(tz)[0])
                )
                if cols[3] is None:
                    text += bi(
                        "\n水温なし。音速補正はオフにしてください。",
                        "\nNo temperature. Disable sound speed correction.",
                    )
            else:
                if scale.currentData() is None:
                    raise ValueError(
                        bi("単位を指定してください。", "Select the unit.")
                    )
                if as_el.isChecked() and cols[3] is not None:
                    raise ValueError(
                        bi(
                            "水位列をELにする場合、水面標高列は「—」にしてください。",
                            "Clear optional elevation when using level as EL.",
                        )
                    )
                spec.update(
                    type="water",
                    zone=tz,
                    level_is_el=as_el.isChecked(),
                    sheet=sheet.currentData(),
                    end=end.value(),
                    date=date.text().strip(),
                    factor=scale.currentData(),
                    rollover=rollover.isChecked(),
                )
                _, data = io.sheet_data(path, sheet.currentData(), tz)
                specified = io.combined_column(
                    data, start.value(), cols, io.c.parse_timezone(tz)[0]
                )
                if specified:
                    spec.update(date="", rollover=False)
                values = io.water_values(data, spec)
                text = f"{len(values)} " + bi("件", "rows") + "  UTC" + tz
                for row in (values[0], values[-1]):
                    t = io.c.EXCEL_EPOCH + io.dt.timedelta(
                        days=row[0], seconds=row[1] * 86400
                    )
                    precision = "milliseconds" if t.microsecond else "seconds"
                    shown = t.isoformat(" ", timespec=precision)
                    text += f"\n{shown}   {row[2]} m"
                    if len(row) == 4:
                        text += f"   EL {row[3]} m"
                if specified:
                    text += bi("\n日時1列", "\nCombined date and time")
                    text += (
                        bi("（ミリ秒単位）", " (milliseconds)")
                        if as_el.isChecked()
                        else bi(
                            "（1ミリ秒以内の端数は秒に丸めます）",
                            " (within 1 ms of a whole second: rounded)",
                        )
                    )
                if as_el.isChecked():
                    text += bi(
                        "\n水位列を水面標高（EL）として登録。基準を確認してください。",
                        "\nUsing level as elevation (EL). Verify datum.",
                    )
                elif cols[3] is None:
                    text += bi(
                        "\n水位のみ。水面標高は未指定です。",
                        "\nLevel only. No elevation.",
                    )
            if (
                QMessageBox.question(
                    d, bi("割当確認", "Confirm mapping"), text
                )
                != QMessageBox.StandardButton.Yes
            ):
                return
            dest = QFileDialog.getExistingDirectory(
                d, bi("保存先", "Output directory"), plugin.directory
            )
            if not dest:
                return
            plugin.directory = str(w.validate(dest))
            allow = raw and zero.isChecked()
            kind = method.currentData() if raw else "unknown"
            zoom_after_import = raw and zoom.isChecked()

            def done(result):
                layer = layers.input_layer(*result)
                plugin.iface.setActiveLayer(layer)
                info = result[1]["info"]
                if zoom_after_import and info.get("gps"):
                    from .site_zoom import zoom as zoom_sites

                    zoom_sites(plugin, layer)
                forms.ask(
                    win,
                    bi("登録完了", "Import complete"),
                    (
                        forms._import_summary(info, kind)
                        if raw
                        else str(info["rows"])
                        + " | "
                        + " – ".join(info["local"])
                    )
                    + "\n"
                    + str(result[0]),
                )

            plugin.start(
                lambda t: w.ingest(
                    dest,
                    path,
                    "raw" if raw else "water",
                    tz,
                    t.isCanceled,
                    method=kind,
                    allow_zero=allow,
                    mapping=spec,
                    expected=expected,
                ),
                done,
            )
            d.accept()
        except Exception as e:
            support.warn(d, e)

    if not raw:
        sheet.currentIndexChanged.connect(changed)
        for field in boxes[:2]:
            field.currentIndexChanged.connect(update_time)
        start.valueChanged.connect(update_time)
        zone.editingFinished.connect(update_time)
        boxes[2].currentIndexChanged.connect(
            lambda: (
                as_el.setChecked(
                    io.elevation_header(
                        sheet_rows, start.value(), boxes[2].currentData()
                    )
                )
                if sheet_rows
                else None
            )
        )
    refresh()
    go.clicked.connect(submit)
    d.exec()
