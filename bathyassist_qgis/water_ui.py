"""Optional editor for a single gauge split over several Excel files."""
import json
from pathlib import Path

from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtWidgets import (
    QCheckBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
    QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox, QPushButton,
    QTableWidget, QTableWidgetItem, QVBoxLayout,
)

from . import water_merge as wm
from .i18n import bi


def label(spec):
    return bi("水位Excel {0}件", "{0} water workbooks").format(
        len(spec.sources)
    )


def summary(info):
    message = bi(
        "高さ基準 {0}　同値重複 {1} 行を除外\n"
        "{2:g} 秒を超える空白 {3} 区間。両端の観測値は使用し、"
        "区間内は補間も直前値の適用もしません。",
        "Datum {0}   Removed {1} duplicate rows\n"
        "{3} gaps longer than {2:g} s. Endpoints are valid. "
        "No interpolation or carry-forward inside gaps.",
    ).format(
        info["datum"], info["duplicate_rows"],
        info["max_interval_ms"] / 1000, len(info["gaps"]),
    )
    lines = [message]
    for a, b in info["gap_preview"]:
        lines.append(bi("空白例｜", "Gap｜") + a + " – " + b)
    for source in info["sources"]:
        lines.append(
            bi("#{id}　{name}　採用 {accepted} ／ 重複 {duplicates}",
               "#{id}  {name}  Kept {accepted} / duplicates {duplicates}")
            .format(**source) + "  " + " – ".join(source["local"])
        )
    return "\n".join(lines)


class Editor(QDialog):
    def __init__(self, parent, initial, datum, single):
        super().__init__(parent)
        self.setWindowTitle(bi("水位Excelの統合", "Merge water workbooks"))
        self.setObjectName("waterEditor")
        self.resize(710, 450)
        self.result_set = None
        self.paths = []
        layout = QVBoxLayout(self)
        note = QLabel(bi(
            "同じ観測所のExcelを2件以上選び、各表の高さ基準名を入力します。"
            "時刻の重複は水位が一致する場合だけ統合します。先頭シートを読みます。",
            "Select two or more Excel files from one gauge. Enter the "
            "datum for each file. Only equal readings at the same time "
            "can be merged. The first sheet is used.",
        ))
        note.setWordWrap(True)
        layout.addWidget(note)
        row = QHBoxLayout()
        layout.addLayout(row)
        for text, callback in [
            (bi("追加…", "Add…"), self.browse),
            (bi("選択行を削除", "Remove selected"), self.remove),
            (bi("先頭行の基準名を空欄にコピー", "Fill blanks from row 1"),
             self.fill),
        ]:
            button = QPushButton(text)
            button.setAutoDefault(False)
            button.clicked.connect(callback)
            row.addWidget(button)
        self.grid = QTableWidget(0, 2)
        self.grid.setAlternatingRowColors(True)
        self.grid.setHorizontalHeaderLabels([
            bi("水位Excel", "Workbook"), bi("高さ基準名", "Vertical datum"),
        ])
        header = self.grid.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.grid)
        fields = QFormLayout()
        layout.addLayout(fields)
        self.seconds = QLineEdit()
        self.seconds.setPlaceholderText(bi(
            "例　5分間隔なら 300", "e.g. 300 for 5-minute readings",
        ))
        fields.addRow(bi("許容する最大間隔（秒）", "Maximum interval (s)"),
                      self.seconds)
        tip = QLabel(bi(
            "この間隔を超えた観測の間は補正しません。"
            "全件を削除すると複数選択を解除できます。",
            "No correction across longer gaps. Remove all rows to clear "
            "the selection.",
        ))
        tip.setWordWrap(True)
        layout.addWidget(tip)
        self.confirmed = QCheckBox(bi(
            "全ファイルの観測所・高さ基準・単位（m）・時差を確認した",
            "I checked the gauge, datum, units (m) and UTC offset.",
        ))
        layout.addWidget(self.confirmed)
        self.error = QLabel()
        self.error.setWordWrap(True)
        self.error.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.error)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(
            bi("取消", "Cancel")
        )
        buttons.accepted.connect(self.apply)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        if initial:
            for path, name in initial.sources:
                self.add(path, name)
            self.seconds.setText(str(initial.max_seconds))
        elif single:
            self.add(single, datum)
        self.default = datum
        self.grid.itemChanged.connect(self.reset)
        self.seconds.textChanged.connect(self.reset)

    def reset(self, *_):
        self.confirmed.setChecked(False)
        self.error.clear()

    def add(self, path, name=""):
        if path in self.paths:
            return
        i = len(self.paths)
        self.paths.append(path)
        self.grid.insertRow(i)
        item = QTableWidgetItem(Path(path).name)
        item.setToolTip(path)
        item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
        self.grid.setItem(i, 0, item)
        self.grid.setItem(i, 1, QTableWidgetItem(name))
        self.reset()

    def browse(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, self.windowTitle(), "", "Excel (*.xlsx)"
        )
        for path in paths:
            self.add(path, "" if self.paths else self.default)

    def remove(self):
        rows = {i.row() for i in self.grid.selectedIndexes()}
        for i in sorted(rows, reverse=True):
            self.paths.pop(i)
            self.grid.removeRow(i)
        self.reset()

    def fill(self):
        for i in range(1, len(self.paths)):
            if not self.grid.item(i, 1).text().strip():
                self.grid.item(i, 1).setText(self.grid.item(0, 1).text())

    def apply(self):
        if self.paths:
            try:
                maximum = float(self.seconds.text())
            except ValueError:
                maximum = 0
            item = wm.WaterSet(tuple(
                (p, self.grid.item(i, 1).text().strip())
                for i, p in enumerate(self.paths)
            ), maximum)
            try:
                wm.check(item)
            except ValueError as exc:
                self.error.setText(str(exc))
                return
            if not self.confirmed.isChecked():
                self.error.setText(bi(
                    "観測条件を確認し、チェックしてください。",
                    "Check the observation settings and tick the box.",
                ))
                return
            self.result_set = item
        self.accept()


def show_conflict(parent, error):
    title = bi("水位統合を中止", "Water merge stopped")
    msg = QMessageBox(parent)
    msg.setWindowTitle(title)
    msg.setTextFormat(Qt.TextFormat.PlainText)
    msg.setText(str(error))
    msg.setInformativeText(bi(
        "補正は実行していません。任意のログにはファイル名・基準・観測情報を含みます。",
        "No correction was run. The optional local log contains file "
        "names, datum and observations.",
    ))
    msg.setStandardButtons(QMessageBox.StandardButton.Close)
    save = msg.addButton(
        bi("ローカルに記録…", "Save local log…"),
        QMessageBox.ButtonRole.ActionRole,
    )
    msg.exec()
    if msg.clickedButton() == save:
        path, _ = QFileDialog.getSaveFileName(
            parent, title, "water_conflict.json", "JSON (*.json)"
        )
        if path:
            try:
                with open(path, "x", encoding="utf-8") as f:
                    json.dump(error.audit, f, ensure_ascii=False, indent=2)
            except OSError:
                QMessageBox.warning(parent, title, bi(
                    "保存できません。未使用のファイル名を指定してください。",
                    "Cannot save. Choose a new file name.",
                ))
