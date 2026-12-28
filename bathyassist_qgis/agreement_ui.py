"""Session-only imbalance prompts and an independent profile statistics tab."""

from qgis.PyQt.QtCore import Qt, pyqtSignal
from qgis.PyQt.QtWidgets import (
    QComboBox,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from . import agreement as ag
from .i18n import bi


def note(text=""):
    w = QLabel(text)
    w.setWordWrap(True)
    w.setTextFormat(Qt.TextFormat.PlainText)
    w.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return w


class Thresholds(QGroupBox):
    changed = pyqtSignal()

    def __init__(self, plugin):
        super().__init__(bi("偏在率の表示設定", "Imbalance alerts"))
        self.owner = plugin
        grid = QGridLayout(self)
        self.low, self.high = QSpinBox(), QSpinBox()
        limits = getattr(plugin, "imbalance_limits", None)
        low, high = (
            limits if isinstance(limits, tuple) else ag.DEFAULT_LIMITS
        )
        for j, (w, text, k, v) in enumerate(
            (
                (self.low, bi("注意", "Review"), "imbalanceLow", low),
                (self.high, bi("偏在大", "High"), "imbalanceHigh", high),
            )
        ):
            w.setObjectName(k)
            w.setSuffix(" %")
            w.setRange(1, 99)
            w.setValue(v)
            w.setKeyboardTracking(False)
            grid.addWidget(QLabel(text + " ≥"), 0, j * 2)
            grid.addWidget(w, 0, j * 2 + 1)
        self.low.setMaximum(high - 1)
        self.high.setMinimum(low + 1)
        self.low.valueChanged.connect(self.update_limits)
        self.high.valueChanged.connect(self.update_limits)
        grid.addWidget(
            note(
                bi(
                    "仮の目安です。採否・計算値は変わりません。次の起動で初期値に戻ります。",
                    "Review only. Does not filter data. Defaults restored "
                    "on restart.",
                )
            ),
            1,
            0,
            1,
            4,
        )

    def values(self):
        return self.low.value(), self.high.value()

    def update_limits(self, *_):
        low, high = self.values()
        self.low.setMaximum(high - 1)
        self.high.setMinimum(low + 1)
        self.owner.imbalance_limits = (low, high)
        self.changed.emit()


class TimeEdit(QLineEdit):
    def __init__(self):
        super().__init__()
        self.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        self.setAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        )
        self.setPlaceholderText("090113 / 09:01:13")
        self.editingFinished.connect(self.format_time)

    def format_time(self):
        from .repeat import clock, TimeInputError

        try:
            text = clock(self.text())
        except TimeInputError:
            return  # Preserve partial input for the user to correct.
        if text != self.text():
            self.setText(text)


class Windows(QWidget):
    (
        "Explicit same-day windows. No inference of travel direction from "
        "file order."
    )

    def __init__(self):
        super().__init__()
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        self.line = QComboBox()
        self.line.setObjectName("repeatSection")
        self.line.setMinimumContentsLength(8)
        self.line.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        grid.addWidget(QLabel(bi("対象測線", "Section")), 0, 0)
        grid.addWidget(self.line, 0, 1, 1, 2)
        self.fields = []
        heads = [bi("開始", "Start"), bi("終了", "End")]
        for j, text in enumerate(heads):
            grid.addWidget(QLabel(text), 1, j + 1)
            grid.setColumnStretch(j + 1, 1)
        for i, key in enumerate(("A", "B")):
            grid.addWidget(QLabel(bi("時間帯 ", "Window ") + key), i + 2, 0)
            for j, name in enumerate(("Start", "End")):
                field = TimeEdit()
                field.setObjectName("repeat" + key + name)
                field.setAccessibleName(key + " " + heads[j])
                field.setToolTip(
                    bi(
                        "6桁で入力。090113、09:0113、0901:13 → 09:01:13",
                        "Six digits. 090113, 09:0113, 0901:13 → 09:01:13",
                    )
                )
                grid.addWidget(field, i + 2, j + 1)
                self.fields.append(field)


class Review(QWidget):
    def __init__(self, plugin):
        super().__init__()
        layout = QVBoxLayout(self)
        row = QHBoxLayout()
        self.line = QComboBox()
        self.line.setObjectName("reviewLine")
        self.line.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.zoom = QComboBox()
        self.zoom.addItems(
            [bi("画面に合わせる", "Fit"), "100%", "150%", "200%"]
        )
        row.addWidget(QLabel(bi("測線", "Section")))
        row.addWidget(self.line, 1)
        row.addWidget(self.zoom)
        layout.addLayout(row)
        self.title = note()
        font = self.title.font()
        font.setBold(True)
        self.title.setFont(font)
        layout.addWidget(self.title)
        self.metrics = QGroupBox(
            bi("共通区間の河床標高", "Shared bed elevations")
        )
        grid = QGridLayout(self.metrics)
        self.fields = {}
        for i, (key, title) in enumerate(
            [
                ("pearson_r", "Pearson r"),
                ("r2_ols", bi("R²（切片あり）", "OLS R²")),
                ("rmse_m", "RMSE"),
                ("mae_m", "MAE"),
                ("bias_m", "Bias  B − A"),
                ("max_abs_m", bi("最大絶対差", "Max |Δ|")),
            ]
        ):
            row, col = divmod(i, 2)
            grid.addWidget(QLabel(title), row, 2 * col)
            value = note()
            value.setObjectName(key)
            value.setFont(font)
            self.fields[key] = value
            grid.addWidget(value, row, 2 * col + 1)
        layout.addWidget(self.metrics)
        self.sampling = note()
        self.sampling.setObjectName("reviewSampling")
        layout.addWidget(self.sampling)
        self.threshold = Thresholds(plugin)
        layout.addWidget(self.threshold)
        layout.addWidget(
            note(
                bi(
                    "r は標高の相関、RMSE は標高差の大きさです。"
                    "差は B（後）− A（先）。共通区間を長さで重み付けし、欠測部は除きます。"
                    "一定標高では r・R² は「—」。点の位置や河床の変化も含み、絶対精度は示しません。",
                    "r measures linear association. RMSE measures gaps. "
                    "Difference = B (later) − A (earlier). "
                    "Weighted by shared length, gaps excluded. Constant "
                    "height: r and R² unavailable. "
                    "Differences can reflect sampling or bed changes, not "
                    "absolute accuracy.",
                )
            )
        )
        self.current = QPushButton(
            bi(
                "この測線の断面図と統計を保存",
                "Save section and statistics",
            )
        )
        self.all = QPushButton(
            bi(
                "全測線の断面図と統計を保存",
                "Save all sections and statistics",
            )
        )
        for w in (self.current, self.all):
            w.setAutoDefault(False)
            layout.addWidget(w)
        layout.addWidget(
            note(
                bi(
                    "統計表・図・対応点は保存先の comparison フォルダに出力します。",
                    "See the comparison subfolder for tables, charts and "
                    "pairs.",
                )
            )
        )
        layout.addStretch()
        self.reset()

    def reset(self):
        self.line.blockSignals(True)
        self.line.clear()
        self.line.blockSignals(False)
        self.title.setText(bi("比較結果がありません", "No comparison yet"))
        self.sampling.clear()
        self.metrics.hide()
        self.current.setEnabled(False)
        self.all.setEnabled(False)

    def populate(self, project, i, data):
        m = data["summary"]
        self.title.setText(
            ag.caption(project)
            + bi(
                "    共通長 {:.3f} m（{:.1%}）・{} 区間",
                "   Shared {:.3f} m ({:.1%}), {} run(s)",
            ).format(m["common_m"], m["support_fraction"], m["runs"])
        )
        self.metrics.show()
        for key, label in self.fields.items():
            label.setText(
                ag.fmt(m[key], 2, 1000) + " mm"
                if key.endswith("_m")
                else ag.fmt(m[key], 6)
            )
        self.current.setEnabled(True)
        self.all.setEnabled(True)
        self.sample(project, i, data)

    def sample(self, project, i, data):
        m = data["summary"]
        lines = []
        if data["bins"]:
            for k, row in zip("AB", project.results):
                q = ag.sampling_info(row[i], self.threshold.values())
                lines.append(
                    bi(
                        "{}　{}点　横離隔 RMS {:.3f} m　P95 {:.3f} m\n"
                        "左 {} ／ 軸上 {} ／ 右 {}　偏在率 {:.1%}　{}",
                        "{}   n={}   Offset RMS {:.3f} m   P95 {:.3f} m\n"
                        "Left {} / On {} / Right {}    Imbalance {:.1%}   {}",
                    ).format(
                        k,
                        q["n"],
                        q["offset_rms_m"],
                        q["offset_p95_m"],
                        q["left"],
                        q["axis"],
                        q["right"],
                        q["imbalance"],
                        ag.label(q["review"]),
                    )
                )
            lines.append(
                bi(
                    "横離隔 RMS と標高差 MAE の相関（参考）\nr = {}　両方に点があるビン {} 個",
                    "Offset RMS vs MAE (exploratory)\nr = {}   {} paired bins",
                ).format(ag.fmt(m["offset_mae_r"]), m["offset_bins"])
            )
        else:
            lines.append(
                bi(
                    "横離隔の評価は測線直接で利用できます。",
                    "Offsets require direct profiles.",
                )
            )
        self.sampling.setText("\n\n".join(lines))
