"""Explicit horizontal CRS, column order and height model for survey points."""

import math
from datetime import date
from pathlib import Path

from qgis.core import QgsCoordinateReferenceSystem
from qgis.gui import QgsProjectionSelectionWidget
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDialog, QDialogButtonBox,
    QFormLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea,
    QSizePolicy, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from . import xyz_table
from .i18n import bi


def _label(text=""):
    label = QLabel()
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    label.setText(text)
    return label


def _combo(items=()):
    box = QComboBox()
    box.setMinimumContentsLength(8)
    box.setSizeAdjustPolicy(
        QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
    )
    for key, name in items:
        box.addItem(name, key)
    return box


def _row(*widgets):
    row = QHBoxLayout()
    for w in widgets:
        row.addWidget(w, int(not isinstance(w, (QLabel, QCheckBox))))
    return row


def _looks_like_point(row):
    """Keep the first observation when a plain XYZ table lacks headings."""
    count = 0
    for text in row:
        try:
            float(text)
            count += 1
        except ValueError:
            continue
    return count >= 3


def _selector():
    widget = QgsProjectionSelectionWidget()
    widget.setOptionVisible(widget.CrsOption.CrsNotSet, True)
    widget.setNotSetText(bi("座標系を選択…", "Select CRS…"))
    widget.setCrs(QgsCoordinateReferenceSystem())
    return widget


def _crs(widget):
    crs = widget.crs()
    if not (crs.isValid() and crs.authid()):
        raise ValueError(bi(
            "座標系を選択してください。EPSG などの識別子が必要です。",
            "Select a CRS with an authority code such as EPSG.",
        ))
    return crs.authid()


class Editor(QDialog):
    """Confirm an example in the analysis CRS before accepting a mapping."""

    def __init__(self, parent, path, datum=""):
        super().__init__(parent)
        self.path = Path(path)
        self.mapping = self._checked = None
        self.rows = []
        self.setWindowTitle(bi("補正済み XYZ", "Corrected XYZ")
                            + "  |  " + self.path.name)
        self.resize(740, 680)
        if self.screen():
            screen = self.screen().availableGeometry()
            self.resize(min(740, screen.width() - 24),
                        min(680, screen.height() - 64))
        layout = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        pane = QWidget()
        scroll.setWidget(pane)
        layout.addWidget(scroll)
        form = QFormLayout(pane)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        form.setFieldGrowthPolicy(
            QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow
        )

        self.header = QCheckBox(bi("先頭行は見出し", "First row has headers"))
        self.header.setChecked(True)
        self.sheet = _combo()
        self.delimiter = _combo([
            ("auto", bi("自動", "Auto")),
            ("comma", bi("コンマ", "Comma")),
            ("tab", bi("タブ", "Tab")),
            ("semicolon", bi("セミコロン", "Semicolon")),
            ("whitespace", bi("空白", "Whitespace")),
        ])
        sheets = xyz_table.sheets(self.path)
        for name in sheets:
            self.sheet.addItem(name, name)
        chooser = self.sheet if sheets else self.delimiter
        form.addRow(bi("シート", "Sheet") if sheets
                    else bi("区切り", "Delimiter"), _row(chooser, self.header))
        self.table = QTableWidget()
        self.table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )
        self.table.setAlternatingRowColors(True)
        self.table.setFixedHeight(self.fontMetrics().height() * 5 + 26)
        self.table.setAccessibleName(bi("入力例", "Input sample"))
        form.addRow(self.table)

        self.gis = QPushButton(bi("GIS　X＝東・Y＝北", "GIS   X east, Y north"))
        self.survey = QPushButton(bi(
            "測量　X＝北・Y＝東", "Survey   X north, Y east",
        ))
        self.gis.clicked.connect(lambda: self._assign(False))
        self.survey.clicked.connect(lambda: self._assign(True))
        for button in (self.gis, self.survey):
            button.setAutoDefault(False)
        self.axis = QLabel()
        form.addRow(self.axis, _row(self.gis, self.survey))
        self.east, self.north, self.z = _combo(), _combo(), _combo()
        self.columns = self.east, self.north, self.z
        names = [bi("東 / 経度", "East / lon"), bi("北 / 緯度", "North / lat"),
                 "Z"]
        row = QHBoxLayout()
        for field, name in zip(self.columns, names):
            field.setAccessibleName(name)
            row.addWidget(QLabel(name))
            row.addWidget(field, 1)
            field.currentIndexChanged.connect(self._reset)
        form.addRow(row)
        self.source = _selector()
        form.addRow(bi("入力座標系", "Input CRS"), self.source)
        form.addRow(_label(bi(
            "水平単位は入力座標系に従います。解析用に WGS84 経緯度へ変換します。"
            "高さの基準は変換しません。",
            "X and Y use the units of the input CRS. Analysis uses WGS84 "
            "longitude and latitude. The vertical datum is unchanged.",
        )))
        self.export = QCheckBox(bi("変換 CSV も保存", "Export converted CSV"))
        self.target = _selector()
        self.target.setEnabled(False)
        self.export.toggled.connect(self.target.setEnabled)
        form.addRow(self.export, self.target)
        self.target.setAccessibleName(bi("CSV 出力座標系", "CSV output CRS"))
        self.kind = _combo([
            ("elevation", bi("底面標高（上向き正）", "Bed elevation (+ up)")),
            ("depth", bi("水深（下向き正）", "Depth (+ down)")),
            ("negative_depth", bi("水深（下向き負）", "Depth (− down)")),
        ])
        self.unit = _combo([
            ("m", "m"), ("cm", "cm"), ("mm", "mm"),
            ("ft", bi("国際フィート", "International ft")),
            ("us-ft", bi("米国測量フィート", "US survey ft")),
        ])
        self.unit.setAccessibleName(bi("Z の単位", "Z unit"))
        form.addRow(bi("Z の意味・単位", "Z and unit"),
                    _row(self.kind, self.unit))
        self.reference = QLineEdit()
        self.reference.setPlaceholderText(bi(
            "水深を選んだ場合は必須", "Required for depth",
        ))
        form.addRow(bi("基準水面標高 (m)", "Water elevation (m)"),
                    self.reference)
        self.datum = QLineEdit(datum)
        self.datum.setPlaceholderText(bi(
            "例　T.P.（必須）", "e.g. T.P. (required)",
        ))
        form.addRow(bi("高さ基準名", "Vertical datum"), self.datum)
        self.date = QLineEdit()
        self.date.setPlaceholderText(bi(
            "YYYY-MM-DD（任意）", "YYYY-MM-DD (optional)",
        ))
        form.addRow(bi("調査日", "Survey date"), self.date)

        self.error = _label()
        self.error.setSizePolicy(QSizePolicy.Policy.Ignored,
                                 QSizePolicy.Policy.Preferred)
        layout.addWidget(self.error)
        self.confirmed = QCheckBox(bi(
            "変換例、座標系、列の順序、高さ基準を確認した",
            "I checked the example, CRS, column order and vertical datum",
        ))
        layout.addWidget(self.confirmed)
        std = QDialogButtonBox.StandardButton
        buttons = QDialogButtonBox(std.Ok | std.Cancel)
        self.check = buttons.addButton(
            bi("先頭の測点を変換", "Preview first point"),
            QDialogButtonBox.ButtonRole.ActionRole,
        )
        buttons.button(std.Cancel).setText(bi("取消", "Cancel"))
        self.ok = buttons.button(std.Ok)
        self.ok.setText(bi("この設定を使う", "Use settings"))
        self.check.setDefault(True)
        self.check.clicked.connect(self.preview)
        buttons.accepted.connect(self.apply)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self.confirmed.toggled.connect(self.ok.setEnabled)
        for field in (self.datum, self.reference, self.date):
            field.textChanged.connect(self._reset)
        for field in (self.kind, self.unit):
            field.currentIndexChanged.connect(self._reset)
        for field in (self.source, self.target):
            field.crsChanged.connect(self._reset)
            field.cleared.connect(self._reset)
        self.export.toggled.connect(self._reset)
        self.header.toggled.connect(lambda: self._reload())
        chooser.currentIndexChanged.connect(lambda: self._reload(True))
        self._reload(True)

    def _reset(self):
        self.mapping = self._checked = None
        self.confirmed.setChecked(False)
        self.confirmed.setEnabled(False)
        self.ok.setEnabled(False)
        if self.rows:
            self.error.setText(bi(
                "設定後に「先頭の測点を変換」で結果を確認してください。",
                "Use Preview first point to check the result.",
            ))

    def _format(self):
        return dict(sheet=self.sheet.currentData() or "",
                    delimiter=self.delimiter.currentData(),
                    header=self.header.isChecked())

    def _reload(self, automatic=False):
        self.axis.setText(bi("列の割当", "Assign columns"))
        self.rows = []
        self._reset()
        self.check.setEnabled(False)
        self.table.setColumnCount(0)
        self.table.setRowCount(0)
        for field in self.columns:
            field.clear()
            field.addItem(bi("選択…", "Choose…"))
        for button in (self.gis, self.survey):
            button.setEnabled(False)
        try:
            options = self._format()
            if automatic:
                options["header"] = False
            headers, rows = xyz_table.preview(self.path, **options)
            if automatic and rows:
                headings = not _looks_like_point(rows[0])
                blocked = self.header.blockSignals(True)
                self.header.setChecked(headings)
                self.header.blockSignals(blocked)
                if headings:
                    headers, rows = xyz_table.preview(
                        self.path, **self._format()
                    )
            if len(headers) < 3 or not rows:
                raise ValueError(bi(
                    "3 列以上のデータが必要です。区切りと見出しを確認してください。",
                    "Need three or more columns. Check delimiter and header.",
                ))
        except Exception as exc:
            self.error.setText(str(exc))
            return
        self.rows = rows
        self.table.setColumnCount(len(headers))
        self.table.setRowCount(len(rows))
        titles = []
        for i, header in enumerate(headers):
            title = (f"{i+1}  {header[:70]}" if self.header.isChecked()
                     else str(i+1))
            titles.append(title)
            for field in self.columns:
                field.addItem(title, i)
        self.table.setHorizontalHeaderLabels(titles)
        for i, row in enumerate(rows):
            for j, text in enumerate(row):
                self.table.setItem(i, j, QTableWidgetItem(text[:120]))
        self.table.horizontalHeader().setMaximumSectionSize(220)
        self.table.resizeColumnsToContents()
        self.table.resizeRowsToContents()
        names = [h.strip().casefold() for h in headers]
        self.xy = ([names.index("x"), names.index("y")]
                   if names.count("x") == names.count("y") == 1 else [0, 1])
        cols = ", ".join(str(i+1) for i in self.xy)
        self.axis.setText(bi("X, Y の列番号　", "X, Y columns  ") + cols)
        for button in (self.gis, self.survey):
            button.setEnabled(True)
        for field, keys in zip(self.columns, (
                ("east", "easting", "lon", "longitude", "経度", "東距"),
                ("north", "northing", "lat", "latitude", "緯度", "北距"),
                ("z", "標高", "elevation", "bed_el_m_provisional"))):
            matches = [i for i, h in enumerate(names) if h in keys]
            if len(matches) == 1:
                field.setCurrentIndex(field.findData(matches[0]))
        self.check.setEnabled(True)
        self._reset()

    def _assign(self, north_first):
        x, y = self.xy
        e, n = (y, x) if north_first else (x, y)
        self.east.setCurrentIndex(self.east.findData(e))
        self.north.setCurrentIndex(self.north.findData(n))
        if self.z.currentData() is None and self.table.columnCount() == 3:
            self.z.setCurrentIndex(self.z.findData(3 - e - n))

    def _settings(self):
        cols = [field.currentData() for field in self.columns]
        if None in cols or len(set(cols)) != 3:
            raise ValueError(bi(
                "東・北・Z に異なる 3 列を指定してください。",
                "Choose three different columns for east, north and Z.",
            ))
        when = self.date.text().strip()
        if when:
            try:
                if date.fromisoformat(when).isoformat() != when:
                    raise ValueError
            except ValueError:
                raise ValueError(bi(
                    "調査日を YYYY-MM-DD で入力してください。",
                    "Enter the survey date as YYYY-MM-DD.",
                )) from None
        datum = self.datum.text().strip()
        if not datum:
            raise ValueError(bi(
                "高さ基準名を入力してください。", "Enter the vertical datum.",
            ))
        value = self.reference.text().strip()
        try:
            reference = float(value) if value else None
            if reference is not None and not math.isfinite(reference):
                raise ValueError
            if reference is None and self.kind.currentData() != "elevation":
                raise ValueError
        except ValueError:
            raise ValueError(bi(
                "基準水面標高を m 単位で入力してください。",
                "Enter the water elevation in metres.",
            )) from None
        return dict(
            columns=cols, source_crs=_crs(self.source),
            target_crs=_crs(self.target) if self.export.isChecked() else "",
            kind=self.kind.currentData(), unit=self.unit.currentData(),
            reference_m=reference, datum=datum, date=when, **self._format(),
        )

    def preview(self):
        from .xyz_import import sample

        self._reset()
        if not self.rows:
            return
        try:
            mapping = self._settings()
            example = sample(mapping, self.rows[0])
        except Exception as exc:
            self.error.setText(str(exc))
            return
        self._checked = mapping
        self.error.setText(example)
        self.confirmed.setEnabled(True)

    def apply(self):
        if not self._checked or not self.confirmed.isChecked():
            return
        try:
            if self._checked != self._settings():
                self._reset()
                return
        except ValueError as exc:
            self._reset()
            self.error.setText(str(exc))
            return
        self.mapping = self._checked
        self.accept()
