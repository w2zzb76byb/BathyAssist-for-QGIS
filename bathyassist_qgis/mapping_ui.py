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
    QRadioButton,
    QScrollArea,
    QWidget,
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
    from .input_files import file_filter

    options = "*.csv *.tsv *.txt *.xlsx *.zip *.CSV *.TSV *.TXT *.XLSX *.ZIP"
    water_filter = file_filter(False)
    sonar_filter = file_filter(True)
    name, selected = QFileDialog.getOpenFileName(
        win, bi("測深・水位データ", "Soundings or water data"), "",
        "CSV / TSV / TXT / XLSX / ZIP (" + options + ");;"
        + sonar_filter + ";;" + water_filter,
    )
    if not name:
        return
    path = Path(name)
    raw = (
        selected == sonar_filter
        or (selected != water_filter and path.suffix.lower() != ".xlsx")
    )
    while True:
        result = _mapping(win, path, raw, "+09:00", plugin)
        if result != "switch":
            return
        raw = not raw


def choose_mapping(parent, path, raw, zone):
    """Confirm a format without registering a layer or changing the job."""
    return _mapping(parent, Path(path), raw, zone, None)


def _mapping(win, path, raw, initial_zone, plugin):
    expected = w.sha(path)
    result = []
    d = QDialog(win)
    d.resize(760, 690)
    title = bi("測深", "Soundings") if raw else bi("水位", "Water")
    d.setWindowTitle(
        bi("列を選んで取り込む", "Import with column mapping")
        + " | " + title + " | " + path.name
    )
    layout = QVBoxLayout(d)
    head = QHBoxLayout()
    head.addWidget(QLabel(bi("データ種別　", "Input: ") + title))
    head.addStretch(1)
    layout.addLayout(head)
    suffix = path.suffix.lower()
    if plugin is not None and suffix != ".zip":
        switch = QPushButton(
            bi("水位データに切替", "Switch to water") if raw else
            bi("測深データに切替", "Switch to soundings")
        )
        switch.setObjectName("switchInputType")
        switch.clicked.connect(lambda: d.done(2))
        head.addWidget(switch)
    preview = QTableWidget()
    preview.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    preview.setMinimumHeight(130)
    layout.addWidget(preview, 2)
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    panel = QWidget()
    form = QFormLayout(panel)
    scroll.setWidget(panel)
    layout.addWidget(scroll, 4)
    zone = QLineEdit(initial_zone)
    zone.setReadOnly(plugin is None)
    form.addRow(bi("現地時差", "UTC offset"), zone)
    sheet = None
    delimiter = None
    if suffix == ".xlsx":
        names, _ = io.sheet_data(path, 0, zone.text())
        sheet = combo([(s, i) for i, s in enumerate(names)])
        form.addRow(bi("シート", "Sheet"), sheet)
    elif suffix in (".txt", ".tsv") or (not raw and suffix == ".csv"):
        delimiter = combo([
            (bi("自動", "Automatic"), "auto"),
            (bi("カンマ", "Comma"), ","),
            (bi("タブ", "Tab"), "\t"),
            (bi("セミコロン", "Semicolon"), ";"),
            (bi("空白", "Space"), " "),
        ])
        delimiter.setCurrentIndex({".tsv": 2, ".csv": 1}.get(suffix, 0))
        form.addRow(bi("区切り", "Delimiter"), delimiter)

    def layout_settings():
        return dict(
            sheet=sheet.currentData() if sheet else 0,
            delimiter=delimiter.currentData() if delimiter else None,
        )

    start, end = QSpinBox(), QSpinBox()
    start.setRange(1, 1048576)
    end.setRange(1, 1048576)
    form.addRow(bi("データ開始行", "First data row"), start)
    if raw:
        labels = [
            bi("緯度", "Latitude"),
            bi("経度", "Longitude"),
            bi("水深", "Depth"),
            bi("水温 (℃)・任意", "Temperature (°C), optional"),
            bi("時刻", "Timestamp"),
        ]
        examples = []
        unit = combo(
            [
                (
                    bi("自動（UNIX秒・ミリ秒）", "Automatic (UNIX s/ms)"),
                    "auto",
                ),
                ("UNIX ms", "ms"),
                ("UNIX s", "s"),
                (bi("日時1列（ISO・Excel）", "Date and time"), "datetime"),
                (bi("日付と時刻が別の列", "Separate date and time"), "split"),
            ]
        )
        unit.setObjectName("soundingTimeFormat")
        form.addRow(bi("時刻形式", "Time format"), unit)
        depths = {}
        units = QWidget()
        array = QHBoxLayout(units)
        array.setContentsMargins(0, 0, 0, 0)
        for label, factor in (("m", 1.0), ("cm", 0.01), ("mm", 0.001)):
            button = QRadioButton(label)
            depths[factor] = button
            array.addWidget(button)
        form.addRow(bi("水深の単位", "Depth unit"), units)
        date_field = []

        def split_date():
            split = unit.currentData() == "split"
            if split and not date_field:
                control = QComboBox()
                control.setObjectName("soundingDate")
                form.addRow(bi("日付", "Date"), control)
                date_field.append(control)
            if date_field:
                control = date_field[0]
                control.setVisible(split)
                form.labelForField(control).setVisible(split)
                control.clear()
                control.addItem("—", None)
                for i in range(preview.columnCount()):
                    control.addItem(chr(65 + i), i)

        unit.currentIndexChanged.connect(split_date)
    if raw and plugin is not None:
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
    if not raw:
        labels = [
            bi("日付列・任意", "Date, optional"),
            bi("時刻または日時", "Time or date and time"),
            bi("水位", "Level"),
            bi("水面標高・任意", "Surface elevation, optional"),
        ]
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
    for index, (label, box) in enumerate(zip(labels, boxes)):
        box.setObjectName("column" + str(index))
        form.addRow(label, box)
    hint = QLabel(
        bi(
            "先頭25行まで表示。単位・日付・列を確認してください。",
            "First 25 rows. Verify units, dates and columns.",
        )
    )
    default_hint = hint.text()
    hint.setWordWrap(True)
    layout.addWidget(hint)
    buttons = QHBoxLayout()
    layout.addLayout(buttons)
    go, cancel = (
        QPushButton(
            bi("確認して登録", "Review and import") if plugin is not None
            else bi("確認して使用", "Review and use")
        ),
        QPushButton(bi("取消", "Cancel")),
    )
    go.setObjectName("confirmMapping")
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

    def update_examples():
        width = preview.columnCount()
        values = _examples(examples[start.value() - 1:], width)
        formatted = [f"{chr(65+i)}  ({v})" for i, v in enumerate(values)]
        preview.setHorizontalHeaderLabels(formatted)
        for field in boxes:
            for j, value in enumerate(formatted, 1):
                field.setItemText(j, value)
        preview.resizeColumnsToContents()

    def refresh():
        go.setEnabled(False)
        hint.setText(default_hint)
        if raw:
            source = io.raw_rows(path, zone=zone.text(), **layout_settings())
            examples.clear()
            first_rows = list(islice(source, 4096))
            for record in first_rows:
                examples.append([str(v) for v in record[:27]])
            rows = examples[:25]
            if not rows or not 1 <= max(map(len, rows)) <= 26:
                preview.clear()
                preview.setRowCount(0)
                hint.setText(bi(
                    "先頭25行で1～26列のデータを確認してください。",
                    "Check the first 25 rows for 1–26 data columns.",
                ))
                return
            offset = next(
                (
                    i
                    for i, row in enumerate(rows)
                    if any(cell.strip() for cell in row)
                ),
                0,
            )
            try:
                first, cols = io.sounding_header(rows[offset])
                first += offset
            except (TypeError, ValueError):
                first, cols = offset + 1, [None] * 5
            unit.setCurrentIndex(0)
            if cols[4] is not None and first <= len(first_rows):
                try:
                    stamp = first_rows[first - 1][cols[4]]
                    tz = io.c.parse_timezone(zone.text())[0]
                    io.combined_time(stamp, tz)
                except (IndexError, ValueError, TypeError, OverflowError):
                    pass
                else:
                    unit.setCurrentIndex(unit.findData("datetime"))
        else:
            sheet_rows.clear()
            names, data = io.sheet_data(
                path, zone=zone.text(), **layout_settings()
            )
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
                data, names[layout_settings()["sheet"]],
                io.c.parse_timezone(zone.text())[0],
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
            split_date()
            small = io._small_height_unit(rows[:max(1, first - 1)])
            for factor, button in depths.items():
                button.setAutoExclusive(False)
                button.setChecked(not small and factor == 1.0)
                button.setAutoExclusive(True)
            hint.setText(
                bi("cm・mm の表記があります。水深の単位を選択してください。",
                   "Found cm or mm. Choose a depth unit.") if small else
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
            spec = dict(
                start=start.value(), columns=cols, zone=tz, **layout_settings()
            )
            if raw:
                factor = next(
                    (k for k, b in depths.items() if b.isChecked()), None
                )
                if factor is None:
                    raise ValueError(bi("水深の単位を選択", "Choose a depth unit."))
                spec.update(type="csv", unit=unit.currentData(), factor=factor)
                if unit.currentData() == "split":
                    spec["date_column"] = date_field[0].currentData()
                rows = io.raw_rows(path, zone=tz, **layout_settings())
                example = next(islice(rows, start.value() - 1, None), [])
                _, record, status = io.sounding(
                    example, spec, w.c.parse_timezone(tz)[0]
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
                    level_is_el=as_el.isChecked(),
                    end=end.value(),
                    date=date.text().strip(),
                    factor=scale.currentData(),
                    rollover=rollover.isChecked(),
                )
                _, data = io.sheet_data(path, zone=tz, **layout_settings())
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
            if w.sha(path) != expected:
                raise ValueError(bi(
                    "選択後にファイルが変わりました。選び直してください。",
                    "Input changed. Reselect the file.",
                ))
            if plugin is None:
                result.append(spec)
                d.accept()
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

    for control in (sheet, delimiter):
        if control is not None:
            control.currentIndexChanged.connect(changed)
    if raw:
        start.valueChanged.connect(update_examples)
    else:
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
    answer = d.exec()
    if answer == 2 and plugin is not None:
        return "switch"
    return result[0] if result else None
