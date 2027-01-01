"""Shared controls for a uniform, vertical minimum level of detection."""

from qgis.PyQt.QtCore import Qt, pyqtSignal
from qgis.PyQt.QtWidgets import (
    QComboBox,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)
from .i18n import bi
from . import minlod as limits


def info(text=""):
    out = QLabel(text)
    out.setWordWrap(True)
    out.setTextFormat(Qt.TextFormat.PlainText)
    return out


def field(name, value=""):
    out = QLineEdit(value)
    out.setObjectName("lod" + name)
    out.setAlignment(
        Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
    )
    return out


def caption(spec):
    if not spec:
        return bi("閾値なし", "No threshold")
    result = f"minLoD   ±{spec['threshold_m'] * 1000:.6g} mm"
    if spec["mode"] == "propagated":
        result += (
            f"    uΔ {spec['u_delta_m'] * 1000:.5g} mm"
            f"   k {spec['k']:g}   ρ {spec['rho']:g}"
        )
    else:
        result += bi("   手動設定", "   Manual")
    if spec.get("water_link"):
        link = spec["water_link"]
        result += bi("   水位連携・一律上限", "   Linked input bound")
        if any(link["water_only"]):
            result += bi("（水位のみの調査あり）", " (water-only input)")
    return result


class Controls(QGroupBox):
    changed = pyqtSignal()

    def __init__(self, eps=None):
        super().__init__(
            bi("最小検出限界  minLoD", "Minimum level of detection")
        )
        self.area = eps is not None
        layout = QVBoxLayout(self)
        self.mode = QComboBox()
        self.mode.setObjectName("lodMode")
        if not self.area:
            self.mode.addItem(bi("適用しない", "Off"), "off")
        self.mode.addItem(
            bi(
                "積算閾値を使用（0 でオフ）",
                "Use threshold above (0 = off)",
            )
            if self.area
            else bi("閾値を指定", "Manual threshold"),
            "manual",
        )
        self.mode.addItem(
            bi("標準不確かさから計算", "Propagate standard uncertainties"),
            "propagated",
        )
        self.mode.addItem(bi(
            "補正測点の不確かさと連携", "Use corrected point uncertainties",
        ), "linked")
        self.project = None
        self.budgets = None
        layout.addWidget(self.mode)
        self.fixed = eps if self.area else field("Fixed")
        self.original = self.fixed.text()
        if not self.area:
            self.fixed.setPlaceholderText(
                bi(
                    "閾値 m　例 0.005（5 mm）",
                    "Threshold in m, e.g. 0.005 (5 mm)",
                )
            )
            self.fixed.setAccessibleName(bi("閾値 m", "Threshold (m)"))
            self.manual = QWidget()
            line = QHBoxLayout(self.manual)
            line.setContentsMargins(0, 0, 0, 0)
            line.addWidget(QLabel(bi("閾値 (m)", "Threshold (m)")))
            line.addWidget(self.fixed, 1)
            layout.addWidget(self.manual)
        self.assumptions = QWidget()
        layout.addWidget(self.assumptions)
        grid = QGridLayout(self.assumptions)
        grid.setContentsMargins(0, 0, 0, 0)
        self.a, self.b = field("A"), field("B")
        self.k, self.rho = field("K", "1.96"), field("Rho", "0")
        for i, (name, edit) in enumerate(
            (
                (bi("A の u (m)", "u A (m)"), self.a),
                (bi("B の u (m)", "u B (m)"), self.b),
                (bi("包含係数 k", "Factor k"), self.k),
                (bi("誤差相関 ρ", "Error ρ"), self.rho),
            )
        ):
            grid.addWidget(QLabel(name), i // 2, 2 * (i % 2))
            grid.addWidget(edit, i // 2, 2 * (i % 2) + 1)
            edit.setAccessibleName(name)
        grid.addWidget(
            info(
                bi(
                    "各回の河床標高の標準不確かさを入力。ρ は同じ位置の測量誤差の相関です。0 は無相関の仮定です。断面の相関 "
                    "r は使いません。",
                    "Enter standard uncertainties of bed elevation. Set ρ "
                    "for errors at the same location (0 assumes "
                    "uncorrelated errors). Do not use profile r.",
                )
            ),
            2,
            0,
            1,
            4,
        )
        self.link_box = QWidget()
        link_grid = QGridLayout(self.link_box)
        link_grid.setContentsMargins(0, 0, 0, 0)
        self.extra_a, self.extra_b = field("ExtraA"), field("ExtraB")
        self.factor = field("LinkedK", "1.96")
        for j, (name, edit) in enumerate((
            (bi("追加 u A (m)", "Extra u A (m)"), self.extra_a),
            (bi("追加 u B (m)", "Extra u B (m)"), self.extra_b),
            (bi("包含係数 k", "Factor k"), self.factor),
        )):
            link_grid.addWidget(QLabel(name), 0, j)
            link_grid.addWidget(edit, 1, j)
            edit.setAccessibleName(name)
            edit.textChanged.connect(self.update_state)
        link_grid.addWidget(info(bi(
            "水位と測深 u を継承。追加 u は独立成分だけを指定します。"
            "測深 u が未設定ならここに入力。水位のみの試算は 0。"
            "有効測点の一律上限で、同じ水位観測の共通分を考慮します。",
            "Uses water and depth u. Add independent terms only. If depth "
            "u is missing enter it here, or 0 for water only. One bound "
            "covers valid input points and accounts for shared readings.",
        )), 2, 0, 1, 3)
        layout.addWidget(self.link_box)
        self.basis = field("Basis")
        self.basis.setMaxLength(160)
        self.basis.setPlaceholderText(
            bi(
                "設定根拠（任意・解析記録に保存）",
                "Basis (optional, stored with results)",
            )
        )
        layout.addWidget(self.basis)
        self.hint = info()
        layout.addWidget(self.hint)
        self.help = info(
            bi(
                "共通範囲で |B − A| が閾値を超える場所の差を全量積算します。閾値内でも変動は否定できません。",
                "Keep full changes beyond ±minLoD on shared support. "
                "Smaller changes remain unresolved.",
            )
        )
        layout.addWidget(self.help)
        self.mode.currentIndexChanged.connect(self.update_state)
        for edit in (
            self.fixed,
            self.a,
            self.b,
            self.k,
            self.rho,
            self.basis,
        ):
            edit.textChanged.connect(self.update_state)
        self.update_state()

    def linked(self):
        return self.mode.currentData() == "linked"

    def set_project(self, project):
        self.project = project
        self.budgets = None
        self.extra_a.clear()
        self.extra_b.clear()
        self.update_state()

    def from_inputs(self, budgets):
        from .bed_limit import linked

        spec = linked(
            budgets, self.extra_a.text().strip(), self.extra_b.text().strip(),
            self.factor.text(), self.basis.text(),
        )
        if self.area:
            self.replace_text(str(spec["threshold_m"]))
        return spec

    def value(self):
        mode = self.mode.currentData()
        if self.linked():
            if self.project is None:
                raise limits.LimitError(bi(
                    "入力概要で連携結果を確認できます。",
                    "The input summary will show the linked threshold.",
                ))
            if self.budgets is None:
                from .bed_limit import pair
                from .engine.core import sha_file
                from pathlib import Path

                surveys = self.project.surveys
                paths = [Path(s.path) for s in surveys]
                try:
                    if any(sha_file(p) != s.sha256
                           for p, s in zip(paths, surveys)):
                        raise limits.LimitError(bi(
                            "測点が変わりました。再計算してください。",
                            "Points changed. Recalculate the profiles.",
                        ))
                    self.budgets = pair(
                        paths, [set(map(int, s.rows)) for s in surveys]
                    )
                except OSError as exc:
                    raise limits.LimitError(bi(
                        "測点の読込に失敗しました。",
                        "Cannot read the corrected points.",
                    )) from exc
            return self.from_inputs(self.budgets)
        if mode == "off":
            return None
        if mode == "manual":
            v = limits.setting(self.fixed.text(), basis=self.basis.text())
            if not v and not self.area:
                raise limits.LimitError(
                    bi(
                        "正の閾値を指定するか「適用しない」を選んでください。",
                        "Enter a positive threshold or select Off.",
                    )
                )
            return v
        return limits.setting(
            a=self.a.text(),
            b=self.b.text(),
            k=self.k.text(),
            rho=self.rho.text(),
            basis=self.basis.text(),
        )

    def update_state(self, *_):
        mode = self.mode.currentData()
        prop = mode in ("linked", "propagated")
        self.assumptions.setVisible(mode == "propagated")
        self.link_box.setVisible(self.linked())
        self.basis.setVisible(mode != "off")
        self.help.setVisible(mode != "off")
        if self.area:
            if prop and not self.fixed.isReadOnly():
                self.original = self.fixed.text()
                self.fixed.setReadOnly(True)
            elif not prop and self.fixed.isReadOnly():
                self.fixed.setReadOnly(False)
                self.replace_text(self.original)
        else:
            self.manual.setVisible(mode == "manual")
        try:
            spec = self.value()
            if prop and self.area:
                self.replace_text(str(spec["threshold_m"]))
            self.hint.setStyleSheet("")
            self.hint.setText(caption(spec))
        except limits.LimitError as e:
            if prop and self.area:
                self.replace_text("")
            pending = self.area and self.linked()
            self.hint.setStyleSheet("" if pending else "color:#ac441c")
            self.hint.setText(str(e))
        self.changed.emit()

    def replace_text(self, text):
        blocked = self.fixed.blockSignals(True)
        try:
            self.fixed.setText(text)
        finally:
            self.fixed.blockSignals(blocked)


class Panel(QWidget):
    def __init__(self):
        super().__init__()
        box = QVBoxLayout(self)
        row = QHBoxLayout()
        self.line = QComboBox()
        self.line.setObjectName("lodSection")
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
        box.addLayout(row)
        self.controls = Controls()
        box.addWidget(self.controls)
        self.title = info()
        box.addWidget(self.title)
        self.results = QGroupBox(
            bi("閾値ごとの断面積（m²）", "Section areas by threshold (m²)")
        )
        grid = QGridLayout(self.results)
        heads = [
            bi("閾値 mm", "Limit mm"),
            bi("堆積", "Deposit"),
            bi("侵食", "Erosion"),
            bi("差引", "Net"),
            bi("閾値内 m", "Within m"),
        ]
        for j, name in enumerate(heads):
            grid.addWidget(QLabel(name), 0, j)
        self.rows = []
        for i, ratio in enumerate(limits.LEVELS, 1):
            labels = []
            for j in range(5):
                w = QLabel()
                w.setTextInteractionFlags(
                    Qt.TextInteractionFlag.TextSelectableByMouse
                )
                if ratio == 1:
                    font = w.font()
                    font.setBold(True)
                    w.setFont(font)
                grid.addWidget(w, i, j)
                labels.append(w)
            self.rows.append(labels)
        box.addWidget(self.results)
        self.results.hide()
        box.addWidget(
            info(
                bi(
                    "太字は設定値。全測線に同じ閾値を使います。元の断面・相関・採用点は維持します。差引は閾値適用前の値も"
                    "確認してください。",
                    "Bold row = selected limit for all sections. Profiles, "
                    "r and point selection stay fixed. Check the "
                    "unfiltered net.",
                )
            )
        )
        self.current = QPushButton(
            bi(
                "この測線を保存（検出限界を含む）",
                "Save current including minLoD",
            )
        )
        self.current.setObjectName("saveLimit")
        self.all = QPushButton(
            bi(
                "全測線を保存（検出限界を含む）",
                "Save all including minLoD",
            )
        )
        self.all.setObjectName("saveLimits")
        for btn in (self.current, self.all):
            btn.setAutoDefault(False)
            box.addWidget(btn)
        box.addStretch()
        self.clear()

    def clear(self, text=""):
        self.title.setText(text)
        self.results.hide()
        self.all.setEnabled(False)
        self.current.setEnabled(False)

    def populate(self, rows):
        for labels, row in zip(self.rows, rows):
            for lab, value in zip(
                labels,
                [
                    f"{1000 * row['threshold_m']:.5g}",
                    f"{row['deposit_m2']:.6g}",
                    f"{row['erosion_m2']:.6g}",
                    f"{row['net_m2']:+.6g}",
                    f"{row['within_m']:.3f}",
                ],
            ):
                lab.setText(value)
        self.results.show()
        self.all.setEnabled(True)
        self.current.setEnabled(True)
        self.title.setText(
            bi(
                "共通長 {:.3f} m　｜　閾値を超える長さ {:.3f} m",
                "Shared {:.3f} m   |   Beyond limit {:.3f} m",
            ).format(
                rows[0]["common_m"],
                rows[2]["deposit_m"] + rows[2]["erosion_m"],
            )
        )
