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
    name = bi("水位Excel {0}件", "{0} water workbooks").format(
        len(spec.sources)
    )
    return name + bi("（加重平均）", " (weighted)") if spec.weights else name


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
    if info.get("weighting"):
        lines.append(bi(
            "加重平均　{0} 時刻 ／ {1} ファイル　許容差 {2} m",
            "Weighted mean at {0} times / {1} workbooks. Tolerance {2} m.",
        ).format(
            info["weighted_count"], len(info["sources"]), info["tolerance_m"]
        ))
        for row in info["weighted_observations"][:3]:
            if row["spread_m"].get("water_level_el_m"):
                field, title = "water_level_el_m", bi("標高", "Elevation")
            else:
                field, title = "upstream_level_m", bi("相対水位", "Gauge")
            n = sum(item["used"] for item in row["inputs"])
            lines.append(bi(
                "加重例｜{0}　{1}　{2}件　差 {3:g} m → {4:.10g} m",
                "Example｜{0}  {1}, {2} readings, spread {3:g} m → {4:.10g} m",
            ).format(
                row["local"], title, n, row["spread_m"][field], row[field]
            ))
        if any(
            row["upstream_level_m"] is None
            and "upstream_level_m" in row["spread_m"]
            for row in info["weighted_observations"]
        ):
            lines.append(bi(
                "標高のみの記録と加重平均した時刻は相対水位を空欄にします。",
                "Averages involving elevation-only records omit gauge levels.",
            ))
    for a, b in info["gap_preview"]:
        lines.append(bi("空白例｜", "Gap｜") + a + " – " + b)
    for source in info["sources"]:
        lines.append(
            bi("#{id}　{name}　採用 {accepted} ／ 重複 {duplicates}",
               "#{id}  {name}  Kept {accepted} / duplicates {duplicates}")
            .format(**source) + "  " + " – ".join(source["local"])
        )
        if "weight" in source:
            lines[-1] += bi("　重み ", "  Weight ") + str(source["weight"])
    return "\n".join(lines)


class Editor(QDialog):
    def __init__(self, parent, initial, datum, single):
        super().__init__(parent)
        self.setWindowTitle(bi("水位Excelの統合", "Merge water workbooks"))
        self.setObjectName("waterEditor")
        self.resize(740, 530)
        self.result_set = None
        self.paths = []
        layout = QVBoxLayout(self)
        note = QLabel(bi(
            "同じ観測所のExcelを2件以上選び、各表の高さ基準名を入力します。"
            "通常は同時刻の水位が一致する場合だけ統合します。先頭シートを読みます。",
            "Select two or more Excel files from one gauge. Enter the "
            "datum for each file. By default, readings at the same time "
            "must match exactly. The first sheet is used.",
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
        self.grid = QTableWidget(0, 3)
        self.grid.setAlternatingRowColors(True)
        self.grid.setHorizontalHeaderLabels([
            bi("水位Excel", "Workbook"), bi("高さ基準名", "Vertical datum"),
            bi("相対重み", "Relative weight"),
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
        choices = QHBoxLayout()
        layout.addLayout(choices)
        self.weighted = QCheckBox(bi(
            "同時刻の水位を加重平均する", "Weight simultaneous readings",
        ))
        self.weighted.setObjectName("waterWeighted")
        choices.addWidget(self.weighted)
        self.tol_label = QLabel(bi("許容する水位差（m）", "Tolerance (m)"))
        choices.addWidget(self.tol_label)
        self.tolerance = QLineEdit()
        self.tolerance.setObjectName("waterTolerance")
        self.tolerance.setPlaceholderText(bi(
            "許容する最大値と最小値の差", "Maximum allowed range",
        ))
        self.tol_label.setBuddy(self.tolerance)
        choices.addWidget(self.tolerance)
        self.help = QLabel(bi(
            "許容差以内の異なる値だけを平均します。超過や同じ表内の矛盾は中止します。"
            "重みは寄与の比率です（全て1なら等重み）。測定精度を表しません。"
            "同値の重複は最大の重みで1回だけ使います。",
            "The full range must fit the tolerance. Conflicts within a "
            "workbook stop the merge. Weights control influence, not "
            "accuracy. Set all to 1 for equal weights. Copies of a reading "
            "count once with their highest weight.",
        ))
        self.help.setWordWrap(True)
        layout.addWidget(self.help)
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
            for i, (path, name) in enumerate(initial.sources):
                self.add(path, name,
                         initial.weights[i] if initial.weights else 1)
            self.seconds.setText(str(initial.max_seconds))
            if initial.weights:
                self.weighted.setChecked(True)
                self.tolerance.setText(str(initial.tolerance_m))
        elif single:
            self.add(single, datum)
        self.default = datum
        self.grid.itemChanged.connect(self.reset)
        self.seconds.textChanged.connect(self.reset)
        self.tolerance.textChanged.connect(self.reset)
        self.weighted.toggled.connect(self.update_weighting)
        self.update_weighting(self.weighted.isChecked())

    def update_weighting(self, enabled):
        self.grid.setColumnHidden(2, not enabled)
        for widget in (self.tol_label, self.tolerance, self.help):
            widget.setVisible(enabled)
        self.reset()

    def reset(self, *_):
        self.confirmed.setChecked(False)
        self.error.clear()

    def add(self, path, name="", weight=1):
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
        self.grid.setItem(i, 2, QTableWidgetItem(str(weight)))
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
            weights = ()
            tolerance = 0.0
            if self.weighted.isChecked():
                try:
                    tolerance = float(self.tolerance.text())
                    weights = tuple(
                        float(self.grid.item(i, 2).text())
                        for i in range(len(self.paths))
                    )
                except ValueError:
                    self.error.setText(bi(
                        "許容差と各ファイルの重みに正の数を入力してください。",
                        "Enter positive values for tolerance and weights.",
                    ))
                    return
            item = wm.WaterSet(tuple(
                (p, self.grid.item(i, 1).text().strip())
                for i, p in enumerate(self.paths)
            ), maximum, weights, tolerance)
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
