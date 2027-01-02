"""Merge split workbooks or independent sensors at one station."""
import json
from pathlib import Path

from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
    QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox, QPushButton,
    QScrollArea, QSizePolicy, QTableWidget, QTableWidgetItem, QVBoxLayout,
    QWidget,
)

from . import water_merge as wm
from .input_files import file_filter
from .i18n import bi


def methods():
    return {
        "relative": bi("相対重みを手動指定", "Manual relative weights"),
        "equal": bi("等重み（単純平均）", "Equal weights (mean)"),
        "instrument": bi("機器の標準不確かさから自動",
                         "From instrument standard uncertainty"),
        "estimate": bi("重複観測から自動推定",
                       "Estimate from simultaneous readings"),
    }


def label(spec):
    name = bi("水位ファイル {0}件", "{0} water files").format(
        len(spec.sources)
    )
    if spec.mode:
        return name + "  " + methods()[spec.mode]
    return name + bi("（加重平均）", " (weighted)") if spec.weights else name


def diagnostics(info):
    details = info["diagnostics"]
    lines = [
        bi("全水位計に共通する時刻 {0} 件。偏りの疑い {1} 組、"
           "異常値の候補 {2} 件（組・時刻）。",
           "{0} times shared by all sensors. Possible offsets in {1} pairs, "
           "{2} potential outliers across pairs and times.")
        .format(details["common_count"], details["offset_count"],
                details["anomaly_count"])
    ]
    if details["offset_count"] or details["anomaly_count"]:
        lines.append(bi(
            "注意｜原本を確認してください。偏りの自動補正や異常値の除外はしません。",
            "Warning | Check source data. Offsets remain and flagged "
            "readings are retained.",
        ))
        shown = 0
        for pair in details["pairs"]:
            if pair["offset"] or pair["anomaly_count"]:
                lines.append(bi(
                    "#{i} − #{j}　平均差 {mean_diff_m:+.6g} m　"
                    "一致時刻 {count} 件　異常候補 {anomaly_count} 件",
                    "#{i} − #{j}  Mean difference {mean_diff_m:+.6g} m "
                    "over {count} times, {anomaly_count} possible outliers.",
                ).format(**pair))
                shown += 1
                if shown >= 3:
                    break
    if "water_u_range_m" in info:
        lines.append(bi(
            "統合後の水位の標準不確かさ u　{0:.6g} ～ {1:.6g} m",
            "Merged water standard uncertainty u  {0:.6g} to {1:.6g} m",
        ).format(*info["water_u_range_m"]))
    return lines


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
        lines.append(methods()[info["weighting"]])
        if "diagnostics" in info:
            lines.extend(diagnostics(info))
        lines.append(bi(
            "加重平均　{0} 時刻 ／ {1} ファイル　許容差 {2} m",
            "Weighted mean at {0} times / {1} files. Tolerance {2} m.",
        ).format(
            info["weighted_count"], len(info["sources"]), info["tolerance_m"]
        ))
        for row in info["weighted_observations"][:3]:
            if (row["spread_m"].get("water_level_el_m")
                    or row["upstream_level_m"] is None):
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
            lines[-1] += bi("　重み ", "  Weight ") + f'{source["weight"]:.8g}'
        if "u_m" in source:
            lines[-1] += f'  u {source["u_m"]:.6g} m'
    return "\n".join(lines)


class Editor(QDialog):
    def __init__(self, parent, initial, datum, single):
        super().__init__(parent)
        self.setWindowTitle(bi("水位ファイルの統合", "Merge water records"))
        self.setObjectName("waterEditor")
        self.resize(748, 595)
        self.result_set = None
        self.paths = []
        frame = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        scroll.setWidget(body)
        frame.addWidget(scroll)
        layout = QVBoxLayout(body)
        layout.setSpacing(4)
        note = QLabel(bi(
            "同じ観測所の表を2件以上選び、各表の高さ基準名を入力します。"
            "同時刻の水位は原則完全一致です。テキストの列と単位は実行前に指定します。",
            "Choose two or more files from one station and enter each "
            "datum. Simultaneous readings must match by default. "
            "Confirm text columns and units before running.",
        ))
        note.setWordWrap(True)
        layout.addWidget(note)
        choices = QHBoxLayout()
        layout.addLayout(choices)
        self.weighted = QCheckBox(bi(
            "同時刻の水位を加重平均する", "Weight simultaneous readings",
        ))
        self.weighted.setObjectName("waterWeighted")
        choices.addWidget(self.weighted)
        self.mode = QComboBox()
        self.mode.setObjectName("waterWeightMethod")
        self.mode.setAccessibleName(bi("重み付け方式", "Weighting method"))
        for key, title in methods().items():
            self.mode.addItem(title, key)
        choices.addWidget(self.mode, 1)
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
        self.grid = QTableWidget(0, 4)
        self.grid.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Ignored
        )
        self.grid.setMinimumHeight(133)
        self.grid.setAlternatingRowColors(True)
        self.grid.setHorizontalHeaderLabels([
            bi("水位ファイル", "Water file"), bi("高さ基準名", "Vertical datum"),
            bi("相対重み", "Relative weight"),
            bi("標準不確かさ u（m）", "Standard uncertainty u (m)"),
        ])
        header = self.grid.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.grid, 1)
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
        self.tol_label = QLabel(bi("許容する水位差（m）", "Tolerance (m)"))
        self.tolerance = QLineEdit()
        self.tolerance.setObjectName("waterTolerance")
        self.tolerance.setPlaceholderText(bi(
            "許容する最大値と最小値の差", "Maximum allowed range",
        ))
        self.tol_label.setBuddy(self.tolerance)
        fields.addRow(self.tol_label, self.tolerance)
        self.help = QLabel()
        self.help.setWordWrap(True)
        layout.addWidget(self.help)
        self.independent = QCheckBox(bi(
            "同じ水位を測る独立した機器で、誤差は無相関、偏りなしと仮定できる",
            "I assume the sensors are independent and unbiased.",
        ))
        self.independent.setObjectName("waterIndependent")
        layout.addWidget(self.independent)
        self.confirmed = QCheckBox(bi(
            "全ファイルの観測所・高さ基準・単位（m）・時差を確認した",
            "I checked the gauge, datum, units (m) and UTC offset.",
        ))
        layout.addWidget(self.confirmed)
        self.error = QLabel()
        self.error.setWordWrap(True)
        self.error.setTextFormat(Qt.TextFormat.PlainText)
        frame.addWidget(self.error)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(
            bi("取消", "Cancel")
        )
        buttons.accepted.connect(self.apply)
        buttons.rejected.connect(self.reject)
        frame.addWidget(buttons)
        if initial:
            for i, (path, name) in enumerate(initial.sources):
                self.add(path, name,
                         initial.weights[i] if initial.weights else 1,
                         initial.uncertainties_m[i]
                         if initial.uncertainties_m else "")
            self.seconds.setText(str(initial.max_seconds))
            if initial.mode or initial.weights:
                self.mode.setCurrentIndex(self.mode.findData(
                    initial.mode or "relative"
                ))
                self.weighted.setChecked(True)
                self.tolerance.setText(str(initial.tolerance_m))
        elif single:
            self.add(single, datum)
        self.default = datum
        self.grid.itemChanged.connect(self.reset)
        self.seconds.textChanged.connect(self.reset)
        self.tolerance.textChanged.connect(self.reset)
        self.weighted.toggled.connect(self.update_weighting)
        self.mode.currentIndexChanged.connect(self.update_weighting)
        self.update_weighting()

    def update_weighting(self, *_):
        enabled = self.weighted.isChecked()
        mode = self.mode.currentData()
        self.grid.setColumnHidden(2, not enabled or mode != "relative")
        self.grid.setColumnHidden(3, not enabled or mode != "instrument")
        for widget in (self.tol_label, self.tolerance, self.help, self.mode):
            widget.setVisible(enabled)
        automatic = enabled and mode in ("instrument", "estimate")
        self.independent.setVisible(automatic)
        intro = bi(
            "最大差が許容差を超える場合や、同じ表内に矛盾がある場合は中止します。",
            "Excessive spread or a conflict within a workbook stops the run.",
        )
        detail = {
            "relative": bi(
                "相対重みは寄与の比率です。同値の重複は最大の重みで1回だけ使います。",
                "Relative weights set influence. Repeated values count once "
                "at the highest weight.",
            ),
            "equal": bi(
                "同時刻の異なる水位を等しい重みで平均します。",
                "Average distinct simultaneous readings with equal weights.",
            ),
            "instrument": bi(
                "表の右端に機器ごとの標準不確かさ u（m）を入力します。"
                "仕様書の±値はそのまま使えません。",
                "Enter each instrument's standard uncertainty u in metres "
                "in the last column. A ± specification alone is insufficient.",
            ),
            "estimate": bi(
                "3台以上、全台で一致する時刻が30件以上必要です。"
                "各組の水位差の分散から u を推定します。",
                "Estimate u from variances of pairwise differences. "
                "At least 3 sensors and 30 shared timestamps are required.",
            ),
        }[mode]
        if automatic:
            detail += bi(
                "同じ地点で1台1ファイル。分割記録や複製は使えません。"
                "重みは 1/u² に比例します。偏りは自動補正しません。",
                " One file per co-located sensor. No splits or copies. "
                "Weights scale as 1/u². Bias is not corrected.",
            )
        self.help.setText(intro + " " + detail)
        self.reset()

    def reset(self, *_):
        self.confirmed.setChecked(False)
        self.independent.setChecked(False)
        self.error.clear()

    def add(self, path, name="", weight=1, uncertainty=""):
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
        self.grid.setItem(i, 3, QTableWidgetItem(str(uncertainty)))
        self.reset()

    def browse(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, self.windowTitle(), "", file_filter(False)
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
            uncertainty = ()
            mode = ""
            tolerance = 0.0
            if self.weighted.isChecked():
                method = self.mode.currentData()
                mode = "" if method == "relative" else method
                try:
                    tolerance = float(self.tolerance.text())
                except ValueError:
                    self.error.setText(bi(
                        "許容する水位差に正の数を入力してください。",
                        "Enter a positive tolerance in metres.",
                    ))
                    return
                if method in ("relative", "instrument"):
                    col = 2 if method == "relative" else 3
                    values = []
                    for i in range(len(self.paths)):
                        try:
                            values.append(float(self.grid.item(i, col).text()))
                        except ValueError:
                            self.grid.setCurrentCell(i, col)
                            self.error.setText(bi(
                                "{0} 行目の「{1}」に正の数を入力してください。",
                                "Enter a positive value in row {0}, {1}.",
                            ).format(
                                i + 1,
                                self.grid.horizontalHeaderItem(col).text(),
                            ))
                            return
                    if method == "relative":
                        weights = tuple(values)
                    else:
                        uncertainty = tuple(values)
            item = wm.WaterSet(tuple(
                (p, self.grid.item(i, 1).text().strip())
                for i, p in enumerate(self.paths)
            ), maximum, weights, tolerance, mode=mode,
                uncertainties_m=uncertainty,
                independent=(mode in ("instrument", "estimate")
                             and self.independent.isChecked()))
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
