"""05: evaluate on copied records, inspect a plan, then create draft lines."""

from qgis.core import QgsProject
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QIcon, QPixmap, QColor
from qgis.PyQt.QtWidgets import (
    QLineEdit,
    QToolButton,
    QMenu,
    QSlider,
    QGroupBox,
    QTabWidget,
    QSizePolicy,
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QGridLayout,
    QLabel,
    QComboBox,
    QCheckBox,
    QPushButton,
    QDoubleSpinBox,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QAbstractItemView,
    QWidget,
    QSplitter,
    QScrollArea,
)

from .i18n import bi
from .map_stack import Picker
from . import agreement as ag
from .agreement_ui import Thresholds
from .plan import Plan, Rule, fit
from .plan_audit import layer_estimates, overlapping_bands
from .plan_map import Sketch, PALETTE, project_layers, is_point


def meters(value, low=0.01, high=100000):
    w = QDoubleSpinBox()
    w.setDecimals(3)
    w.setRange(low, high)
    w.setValue(value)
    w.setSingleStep(0.25)
    w.setSuffix(" m")
    return w


class PlanDialog(QDialog):
    def __init__(
        self, editor, records, args, bearing, demo=False, origin=None
    ):
        super().__init__(editor)
        self.setObjectName("planDialog")
        self.setWindowTitle(
            bi("05 ｜ 計画条件で比較", "05 | Compare survey plans")
        )
        self.records = records
        self.args = args
        self.bearing = bearing
        self.proposal = None
        root = QVBoxLayout(self)
        label = QLabel(
            bi(
                "隣り合うグループを抜けなく選択。平行化後の法線位置順に並べます。"
                "調整率 0% は調整前の値、100% は目標値です。測深点は動きません。",
                "Select consecutive groups. Spacing uses physical order. "
                "0% keeps the baseline, 100% uses the target. Soundings "
                "stay fixed.",
            )
        )
        label.setWordWrap(True)
        root.addWidget(label)
        split = QSplitter(Qt.Orientation.Horizontal)
        root.addWidget(split, 3)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setMinimumWidth(
            min(505, int(self.screen().availableGeometry().width() * 0.61))
        )
        content = QWidget()
        scroll.setWidget(content)
        self.tabs = QTabWidget()
        self.tabs.setObjectName("planTabs")
        self.tabs.addTab(scroll, bi("計画条件", "Plan settings"))
        split.addWidget(self.tabs)
        grid = QGridLayout(content)
        self.parallel = QCheckBox(
            bi(
                "平行制約（間隔の指定に必要）",
                "Parallel axes (needed for spacing)",
            )
        )
        self.parallel.setObjectName("parallel")
        self.parallel.setChecked(editor.parallel.isChecked())
        grid.addWidget(self.parallel, 0, 0, 1, 3)
        grid.addWidget(
            QLabel(
                bi("方位 自動", "Auto bearing")
                if bearing is None
                else f"{bearing:g}°"
            ),
            0,
            3,
        )
        for j, name in enumerate(
            [
                bi("項目", "Rule"),
                bi("方式", "Mode"),
                bi("指定値 m", "Target m"),
                bi("調整率", "Adjustment"),
            ]
        ):
            grid.addWidget(QLabel(name), 1, j)
        self.rules = {}
        for i, (key, title, default) in enumerate(
            [
                ("spacing", bi("間隔", "Spacing"), 25.0),
                ("length", bi("測線長", "Length"), 16.0),
                (
                    "band",
                    bi("抽出半幅", "Half-width"),
                    2.0 if demo else 3.0,
                ),
            ],
            2,
        ):
            grid.addWidget(QLabel(title), i, 0)
            mode = QComboBox()
            off = (
                bi("断面で指定", "In profiles")
                if key == "band"
                else bi("調整しない", "Unchanged")
            )
            mode.addItems([off, bi("自動", "Auto"), bi("指定", "Manual")])
            if key == "length":
                mode.setItemText(1, bi("自動・中央値", "Auto median"))
                mode.addItems(
                    [
                        bi("自動・共通範囲", "Common span"),
                        bi("自動・最短共通長", "Shortest common"),
                    ]
                )
                mode.setMinimumContentsLength(8)
                mode.setSizeAdjustPolicy(
                    QComboBox.SizeAdjustPolicy
                    .AdjustToMinimumContentsLengthWithIcon
                )
            mode.setCurrentIndex(2 if demo else 0)
            target = meters(default)
            target.setSuffix("")
            strength = QSpinBox()
            strength.setRange(0, 100)
            strength.setSuffix(" %")
            strength.setValue(100)
            self.rules[key] = mode, target, strength
            for j, (w, suffix) in enumerate(
                zip(self.rules[key], ["Mode", "Value", "Weight"]), 1
            ):
                w.setObjectName(key + suffix)
                grid.addWidget(w, i, j)
        self.bound = QCheckBox(
            bi("目標間隔からの許容差 ±", "Limit gap error to ±")
        )
        self.tol = meters(1.0, 0.0)
        self.cap = meters(5.0, 0.1)
        self.floor = meters(0.1)
        self.floor.setObjectName("halfFloor")
        self.cap.setObjectName("halfCap")
        self.scope = QComboBox()
        self.scope.setObjectName("halfScope")
        self.scope.addItems(
            [bi("全測線共通", "Uniform"), bi("測線別", "Per section")]
        )
        self.base = meters(3.0)
        self.limit = meters(2.0, 0.0)
        for i, (item, widget) in enumerate(
            [
                (self.bound, self.tol),
                (
                    QLabel(
                        bi("間隔による移動上限", "Maximum spacing shift")
                    ),
                    self.limit,
                ),
                (
                    QLabel(
                        bi(
                            "半幅の起点（混合時）",
                            "Initial width for blending",
                        )
                    ),
                    self.base,
                ),
                (
                    QLabel(bi("自動半幅の範囲", "Automatic width scope")),
                    self.scope,
                ),
                (
                    QLabel(bi("自動半幅の下限", "Auto half-width floor")),
                    self.floor,
                ),
                (
                    QLabel(bi("自動半幅の上限", "Auto half-width cap")),
                    self.cap,
                ),
            ],
            5,
        ):
            grid.addWidget(item, i, 0, 1, 2)
            grid.addWidget(widget, i, 2, 1, 2)
        help_text = QLabel(
            bi(
                "間隔は最小二乗、中央値は中点固定。共通範囲は各測線の投影の重なり、"
                "最短共通長はその最短値を各範囲の中央に配置（ともに100%固定）。"
                "半幅は離隔P95と候補端のずれから推定。共通投影と断面の支持は別です。",
                "Auto spacing uses least squares. Median keeps midpoints. "
                "Common spans "
                "intersect projections per line. Shortest centres the "
                "minimum length in "
                "each span (both fixed at 100%). Width uses P95 plus "
                "endpoint offsets. "
                "Overlap does not guarantee support.",
            )
        )
        help_text.setWordWrap(True)
        grid.addWidget(help_text, 11, 0, 1, 4)
        self.threshold = Thresholds(getattr(editor, "p", editor) or self)
        grid.addWidget(self.threshold, 12, 0, 1, 4)
        grid.setRowStretch(13, 1)
        self.sketch = Sketch(origin)
        layers = QScrollArea()
        layers.setWidgetResizable(True)
        layers.setWidget(self.view_options())
        self.tabs.addTab(
            layers, bi("背景・測点・寸法", "Map, points && dimensions")
        )
        panel = QWidget()
        view = QVBoxLayout(panel)
        view.setContentsMargins(0, 0, 0, 0)
        toolbar = QHBoxLayout()
        hint = QLabel(
            bi(
                "ホイールで拡大縮小　ドラッグで移動",
                "Wheel to zoom · Drag to pan",
            )
        )
        hint.setWordWrap(True)
        toolbar.addWidget(hint, 1)
        home = QPushButton(bi("全体表示", "Fit all"))
        home.setObjectName("fitAll")
        home.setAutoDefault(False)
        home.clicked.connect(self.sketch.fit_all)
        self.save_image = QPushButton(bi("PNG保存", "Save PNG"))
        self.save_image.setObjectName("savePlanImage")
        self.save_image.setAutoDefault(False)
        self.save_image.clicked.connect(self.export_image)
        toolbar.addWidget(self.save_image)
        toolbar.addWidget(home)
        view.addLayout(toolbar)
        view.addWidget(self.sketch, 1)
        self.map_status = QLabel()
        self.map_status.setTextFormat(Qt.TextFormat.PlainText)
        self.map_status.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed
        )
        self.map_status.setFixedHeight(self.fontMetrics().height() + 5)
        self.sketch.status.connect(self.map_status.setToolTip)
        self.sketch.status.connect(self.map_status.setText)
        view.addWidget(self.map_status)
        split.addWidget(panel)
        split.setChildrenCollapsible(False)
        split.setSizes([515, 650])
        split.setStretchFactor(0, 0)
        split.setStretchFactor(1, 1)
        legend = QLabel(
            bi(
                "灰  検出測線　橙破線  統合測線（調整前）　青緑  計画測線（調整後・●始点）　淡色  抽出帯　赤紫  "
                "表で選択中　赤破線  共通範囲外",
                "Grey  Sources     Orange dashed  Merged (before)     Teal "
                " Plan (dot at start)"
                "     Tint  Band     Magenta  Selected row    Red dashes  "
                "Outside common span",
            )
        )
        legend.setWordWrap(True)
        root.addWidget(legend)
        self.table = QTableWidget(0, 8)
        self.table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.table.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )
        self.table.itemSelectionChanged.connect(self.highlight)
        self.table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )
        self.table.setHorizontalHeaderLabels(
            [
                bi("測線", "Group"),
                bi("隣線", "Neighbour"),
                bi("間隔 調整前→後", "Gap old→new"),
                bi("移動", "Shift"),
                bi("長さ 調整前→後", "Length old→new"),
                bi("半幅", "Half-width"),
                bi("中点RMS", "Midpoint RMS"),
                bi("共通範囲外", "Beyond common"),
            ]
        )
        self.table.setMinimumHeight(
            min(
                155,
                self.table.horizontalHeader().sizeHint().height()
                + 3 * self.table.verticalHeader().defaultSectionSize()
                + 8,
            )
        )
        self.results = QTabWidget()
        self.results.setObjectName("planResults")
        self.results.addTab(self.table, bi("計画比較", "Plan"))
        self.daily = QTableWidget(0, 9)
        self.daily.setObjectName("dailyAudit")
        header = self.daily.verticalHeader()
        height = self.daily.fontMetrics().height() + 7
        header.setMinimumSectionSize(height)
        header.setDefaultSectionSize(height)
        self.daily.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.daily.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )
        self.daily.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )
        self.daily.setHorizontalHeaderLabels(
            [
                bi("測線", "ID"),
                bi("調査日・レイヤ", "Date / layer"),
                bi("採用見込", "Est. count"),
                bi("うち端外", "Beyond ends"),
                bi("左", "Left"),
                bi("軸上", "On axis"),
                bi("右", "Right"),
                bi("偏在率", "Imbalance"),
                bi("注意", "Review"),
            ]
        )
        self.daily.itemSelectionChanged.connect(self.highlight)
        self.results.addTab(self.daily, "")
        self.results.currentChanged.connect(self.highlight)
        root.addWidget(self.results, 1)
        self.notice = QLabel()
        self.notice.setWordWrap(True)
        self.notice.setTextFormat(Qt.TextFormat.PlainText)
        root.addWidget(self.notice)
        buttons = QHBoxLayout()
        root.addLayout(buttons)
        self.inspect = QPushButton(bi("比較を更新", "Recalculate"))
        self.inspect.setDefault(True)
        self.next_btn = QPushButton(bi("地図で確認へ", "Preview on map"))
        self.next_btn.setObjectName("planPreview")
        self.next_btn.setAutoDefault(False)
        cancel = QPushButton(bi("取消", "Cancel"))
        for w, cb in [
            (self.inspect, self.update_plan),
            (self.next_btn, self.accept),
            (cancel, self.reject),
        ]:
            buttons.addWidget(w)
            w.clicked.connect(cb)
        self.scope.currentIndexChanged.connect(self.invalidate)
        for mode, _, _ in self.rules.values():
            mode.currentIndexChanged.connect(self.invalidate)
        for w in (self.bound, self.parallel):
            w.toggled.connect(self.invalidate)
        for w in self.findChildren(QDoubleSpinBox) + self.findChildren(
            QSpinBox
        ):
            if (w is not self.gap and not self.threshold.isAncestorOf(w)
                    and not self.backdrops.isAncestorOf(w)):
                w.valueChanged.connect(self.invalidate)
        self.threshold.changed.connect(self.audit)
        bounds = self.screen().availableGeometry()
        self.resize(
            min(1210, int(bounds.width() * 0.96)),
            min(885, int(bounds.height() * 0.92)),
        )
        self.update_plan()
        QgsProject.instance().layersRemoved.connect(self.refresh_removed)

    def refresh_removed(self, ids):
        if self.isVisible() and any(
            k in ids for k, _ in self.sketch.point_keys
        ):
            self.audit()

    def highlight(self, *_):
        table = self.results.currentWidget()
        rows = table.selectionModel().selectedRows()
        index = rows[0].row() if rows else -1
        if index >= 0 and table is self.daily:
            item = table.item(index, 0)
            index = item.data(Qt.ItemDataRole.UserRole) if item else -1
        self.sketch.selected = index
        self.sketch.update()

    def view_options(self):
        box = QGroupBox(bi("プレビュー表示", "Preview layers"))
        grid = QGridLayout(box)
        self.show_base = QCheckBox(bi("背景地図", "Background"))
        self.show_base.setObjectName("showBackground")
        self.show_base.setToolTip(
            bi(
                "上ほど手前。QGISのレイヤパネルの順で重ねます。",
                "Backgrounds follow the Layers panel, topmost first.",
            )
        )
        self.backdrops = Picker(project_layers(), preview=True)
        self.background = self.backdrops.rows[0][0]
        grid.addWidget(self.show_base, 0, 0)
        grid.addWidget(self.backdrops, 0, 1, 1, 3)
        self.fade = QSlider(Qt.Orientation.Horizontal)
        self.fade.setObjectName("backgroundTransparency")
        self.fade.setRange(0, 100)
        self.fade.setValue(35)
        self.fade_pct = QLabel()
        grid.addWidget(QLabel(bi("全体の透明度", "Transparency")), 1, 0)
        grid.addWidget(self.fade, 1, 1, 1, 2)
        grid.addWidget(self.fade_pct, 1, 3)
        note = QLabel(
            bi(
                "背景はレイヤパネルの順で、% は各層の不透明度です。\n"
                "オンライン地図の表示時は配信元に範囲が伝わります。",
                "Panel order. Each layer shows its opacity.\n"
                "Online map requests reveal the viewed area to the provider.",
            )
        )
        note.setWordWrap(True)
        grid.addWidget(note, 2, 0, 1, 4)
        self.show_dots = QCheckBox(bi("測点", "Soundings"))
        self.show_dots.setObjectName("showPoints")
        self.choose = QToolButton()
        self.choose.setObjectName("pointLayers")
        self.choose.setPopupMode(
            QToolButton.ToolButtonPopupMode.InstantPopup
        )
        menu = QMenu(self.choose)
        self.choose.setMenu(menu)
        dots = []
        hashes = {r["id"].split("/")[0] for r in self.records}
        for layer in project_layers():
            name = f"{layer.name()}  [{layer.id()[-5:]}]"
            if is_point(layer):
                dots.append((layer, name))
        dots.sort(
            key=lambda row: (
                0
                if row[0].customProperty("bathyassist/points_sha", "")
                in hashes
                else 1,
                row[1],
            )
        )
        self.point_choices = []
        self.dates = {}
        self.day = QComboBox()
        self.day.setObjectName("surveyDay")
        self.day.addItem(bi("すべての選択日", "All selected dates"), None)
        self.gap = meters(3.0, 0.0)
        self.gap.setObjectName("previewGap")
        self.gap.valueChanged.connect(self.audit)
        self.gap.setToolTip(
            bi(
                "解析画面の最大欠測幅に合わせてください。",
                "Match the max gap in Profiles.",
            )
        )
        self.color_mode = QCheckBox(bi("帯内外で色分け", "Colour by band"))
        self.color_mode.setObjectName("colourByBand")
        self.color_mode.toggled.connect(
            lambda state: self.toggle_view("by_band", state)
        )
        self.outside = QCheckBox(bi("共通範囲外", "Extensions"))
        self.outside.setObjectName("extensions")
        self.outside.setChecked(True)
        self.outside.toggled.connect(
            lambda state: self.toggle_view("extensions", state)
        )
        by_hash = {
            r["id"].split("/")[0]: str(r["date"]) for r in self.records
        }
        matched = set()
        for i, (layer, name) in enumerate(dots):
            color = PALETTE[i % len(PALETTE)]
            chip = QPixmap(12, 12)
            chip.fill(QColor(color))
            action = menu.addAction(QIcon(chip), name.replace("&", "&&"))
            action.setCheckable(True)
            sha = layer.customProperty("bathyassist/points_sha", "")
            self.dates[layer.id()] = str(
                by_hash.get(sha)
                or layer.customProperty("bathyassist/date", "")
                or bi("日付不明", "Undated")
            )
            if sha and sha in hashes and sha not in matched:
                action.setChecked(True)
                matched.add(sha)
            self.point_choices.append((action, layer.id(), color))
            action.toggled.connect(self.update_points)
        for date in sorted(set(self.dates.values())):
            self.day.addItem(date, date)
        self.day.currentIndexChanged.connect(self.update_points)
        possible = self.sketch.crs is not None
        self.show_dots.setChecked(possible and bool(matched))
        self.show_dots.setEnabled(possible and bool(self.point_choices))
        self.choose.setEnabled(self.show_dots.isEnabled())
        self.choose.setToolTip(
            bi(
                "選んだレイヤごとに位置だけで集計します。",
                "Estimate by position for each chosen layer.",
            )
        )
        self.show_dots.toggled.connect(self.update_points)
        self.show_base.setEnabled(possible and self.background.count() > 1)
        self.show_base.toggled.connect(self.update_background)
        self.backdrops.selectionChanged.connect(self.update_background)
        self.backdrops.opacityChanged.connect(self.update_background)
        self.fade.valueChanged.connect(self.update_background)
        self.update_background()
        self.update_points()
        grid.addWidget(self.show_dots, 3, 0)
        grid.addWidget(self.choose, 3, 1, 1, 3)
        for i, (key, attr, text) in enumerate(
            [
                ("showSpacing", "dimensions", bi("測線間隔", "Spacing")),
                ("showLengths", "lengths", bi("測線長", "Length")),
                ("showBand", "bands", bi("抽出帯", "Bands")),
                ("showSources", "sources", bi("検出測線", "Sources")),
                (
                    "showBaseline",
                    "baseline",
                    bi("統合測線（調整前）", "Merged (before)"),
                ),
                (
                    "showPlan",
                    "planned",
                    bi("計画測線（調整後）", "Planned (after)"),
                ),
            ]
        ):
            check = QCheckBox(text)
            check.setObjectName(key)
            check.setChecked(True)
            check.toggled.connect(
                lambda state, a=attr: self.toggle_view(a, state)
            )
            grid.addWidget(
                check, 4 + i // 3, i % 3, 1, 2 if i % 3 == 2 else 1
            )
            if key == "showSpacing":
                check.setEnabled(self.parallel.isChecked())
                self.parallel.toggled.connect(check.setEnabled)
        grid.addWidget(QLabel(bi("測点の調査日", "Point date")), 6, 0)
        grid.addWidget(self.day, 6, 1, 1, 3)
        grid.addWidget(self.color_mode, 7, 0, 1, 2)
        grid.addWidget(self.outside, 7, 2, 1, 2)
        grid.addWidget(
            QLabel(bi("端外余裕（見込用）", "End margin (est.)")),
            8,
            0,
            1,
            2,
        )
        grid.addWidget(self.gap, 8, 2, 1, 2)
        note = QLabel(
            bi(
                "色分け時は青＝帯内、橙＝端外候補、灰＝帯外。表の選択線が対象（未選択は全線の和集合）。"
                "見込みは画面外を含む位置判定。標高欠測・外周・孤立点・軌跡選別は未反映。"
                "偏在率＝左右差の絶対値÷採用見込。端外余裕は解析時の最大欠測幅に合わせます。",
                "Blue: inside, orange: beyond ends, grey: outside. "
                "Selected line or union. "
                "Estimates include offscreen points before height, area, "
                "isolation and track "
                "filters. Imbalance = |L−R| / estimated count. Match "
                "margin to profile max gap.",
            )
        )
        note.setWordWrap(True)
        grid.addWidget(note, 9, 0, 1, 4)
        self.credit = QLineEdit()
        self.credit.setObjectName("previewCredit")
        self.credit.setPlaceholderText(
            bi("全背景の出典を入力", "Credit all selected layers")
        )
        self.credit.setMaxLength(160)
        self.backdrops.selectionChanged.connect(self.credit.clear)
        grid.addWidget(QLabel(bi("PNG 背景出典", "PNG credit")), 10, 0)
        grid.addWidget(self.credit, 10, 1, 1, 3)
        grid.setRowStretch(11, 1)
        return box

    def toggle_view(self, key, checked):
        setattr(self.sketch, key, checked)
        self.sketch.update()

    def update_background(self, *_):
        enabled = self.show_base.isChecked()
        self.backdrops.setEnabled(enabled)
        values = self.backdrops.values() if enabled else ()
        key = values or None
        if len(values) == 1 and values[0][1] == 100:
            key = values[0][0]
        self.fade.setEnabled(bool(key))
        self.fade_pct.setText(f"{self.fade.value():3} %")
        opacity = 1.0 - self.fade.value() / 100.0
        request = key != self.sketch.base_key or bool(opacity) != bool(
            self.sketch.opacity
        )
        self.sketch.opacity = opacity
        self.sketch.base_key = key
        if request:
            self.sketch.schedule()
        else:
            self.sketch.update()

    def update_points(self, *_):
        keys = [
            (k, col) for a, k, col in self.point_choices if a.isChecked()
        ]
        self.choose.setText(
            bi("測点レイヤを選択", "Point layers") + f" ({len(keys)})"
        )
        if (
            self.sender() is not self.show_dots
            and keys
            and self.show_dots.isEnabled()
        ):
            self.show_dots.setChecked(True)
        self.sketch.show_points = self.show_dots.isChecked()
        date = self.day.currentData()
        self.sketch.point_keys = [
            (k, col)
            for k, col in keys
            if date is None or self.dates[k] == date
        ]
        self.day.setEnabled(bool(keys) and self.sketch.show_points)
        self.audit()
        self.sketch.points = []
        self.sketch.schedule()

    def invalidate(self, *_):
        self.proposal = None
        self.table.setRowCount(0)
        self.sketch.set_rows([])
        self.next_btn.setEnabled(False)
        self.save_image.setEnabled(False)
        self.audit()
        self.notice.setText(
            bi(
                "条件を変更しました。比較を更新してください。",
                "Settings changed. Recalculate before preview.",
            )
        )
        for mode, value, weight in self.rules.values():
            value.setEnabled(mode.currentIndex() == 2)
            weight.setEnabled(mode.currentIndex() != 0)
        length, _, pct = self.rules["length"]
        if length.currentIndex() >= 3:
            pct.blockSignals(True)
            if pct.isEnabled() and pct.property("stored") is None:
                pct.setProperty("stored", pct.value())
            pct.setValue(100)
            pct.setEnabled(False)
            pct.blockSignals(False)
        elif pct.property("stored") is not None:
            pct.blockSignals(True)
            pct.setValue(pct.property("stored"))
            pct.setProperty("stored", None)
            pct.blockSignals(False)
        gap, _, pct = self.rules["spacing"]
        active = gap.currentIndex() > 0 and pct.value() > 0
        self.bound.setEnabled(active)
        self.tol.setEnabled(active and self.bound.isChecked())
        self.limit.setEnabled(active)
        band, _, pct = self.rules["band"]
        self.base.setEnabled(
            band.currentIndex() > 0 and 0 < pct.value() < 100
        )
        for w in (self.cap, self.floor, self.scope):
            w.setEnabled(band.currentIndex() == 1 and pct.value() > 0)

    def settings(self):
        rules = {
            key: Rule(
                ("off", "auto", "manual", "common", "shortest")[
                    mode.currentIndex()
                ],
                value.value(),
                pct.value(),
            )
            for key, (mode, value, pct) in self.rules.items()
        }
        return Plan(
            **rules,
            auto_cap_m=self.cap.value(),
            base_half_m=self.base.value(),
            max_shift_m=self.limit.value(),
            per_section=self.scope.isEnabled()
            and self.scope.currentIndex() == 1,
            auto_floor_m=self.floor.value()
            if self.floor.isEnabled()
            else 0.1,
            gap_tolerance_m=self.tol.value()
            if self.bound.isEnabled() and self.bound.isChecked()
            else None,
        )

    def update_plan(self):
        self.invalidate()
        try:
            rows = fit(
                self.records,
                self.settings(),
                *self.args,
                parallel=self.parallel.isChecked(),
                bearing=self.bearing,
            )
        except ValueError as exc:
            self.notice.setText(str(exc))
            return
        self.table.setRowCount(len(rows))
        notes = [
            bi(
                "単位 m。半幅「—」は断面画面で指定。",
                "Metres. Set width in Profiles if marked —.",
            )
        ]
        for i, r in enumerate(rows):
            gap = r["gap_after_m"]
            half = r["half_m"]
            values = [
                r["group"],
                r["previous"] or "—",
                "—"
                if gap is None
                else f"{r['gap_before_m']:.3f} → {gap:.3f}",
                f"{abs(r['spacing_shift_m']):.3f}",
                f"{r['length_before_m']:.3f} → {r['length_m']:.3f}",
                "—" if half is None else f"{half:.3f}",
                f"{r['rms_m']:.3f}",
                f"{r['outside_common_m']:.3f}",
            ]
            for j, text in enumerate(values):
                self.table.setItem(i, j, QTableWidgetItem(str(text)))
        self.table.resizeColumnsToContents()
        for j in range(self.table.columnCount()):
            self.table.setColumnWidth(j, self.table.columnWidth(j) + 13)
        if any(r["outside_common_m"] > 1e-6 for r in rows):
            notes.append(
                bi(
                    "延長あり。共通範囲外は観測支持を確認。",
                    "Extended. Check support beyond the common span.",
                )
            )
        if any(r["auto_raised"] for r in rows):
            notes.append(
                bi("自動半幅は下限で制限。", "Auto width raised to floor.")
            )
        if any(r["auto_clipped"] for r in rows):
            notes.append(
                bi("自動半幅は上限で制限。", "Auto half-width capped.")
            )
        if any(
            r["half_m"] and r["max_end_offset_m"] > r["half_m"]
            for r in rows
        ):
            notes.append(
                bi(
                    "帯の外に検出測線の端点あり。",
                    "Some source endpoints fall beyond the band.",
                )
            )
        if overlapping_bands(rows):
            notes.append(
                bi(
                    "抽出帯が接触・重複。測点の重複に注意。",
                    "Bands touch or overlap. Check repeated points.",
                )
            )
        self.notice.setText("  ".join(notes))
        self.sketch.set_rows(rows)
        self.proposal = rows
        self.next_btn.setEnabled(True)
        self.save_image.setEnabled(True)
        self.audit()

    def audit(self, *_):
        self.sketch.preview_gap = self.gap.value()
        self.sketch.update()
        if not hasattr(self, "daily"):
            return
        self.daily.setRowCount(0)
        rows = self.proposal
        enabled = bool(
            rows
            and rows[0]["half_m"] is not None
            and self.sketch.show_points
            and self.sketch.point_keys
        )
        self.color_mode.setEnabled(enabled)
        self.gap.setEnabled(enabled)
        title = bi("日別の採用見込み", "Daily estimates")
        if not enabled:
            self.daily.setMinimumHeight(0)
            self.results.setTabText(
                1,
                title
                + " · "
                + bi("半幅と測点が必要", "Set width and points"),
            )
            return
        warnings = 0
        data = []
        conflicts = overlapping_bands(rows, self.sketch.preview_gap)
        for key, _ in self.sketch.point_keys:
            layer = QgsProject.instance().mapLayer(key)
            if layer and layer.isValid() and is_point(layer):
                stats, error = layer_estimates(
                    layer, self.sketch.crs, rows, self.sketch.preview_gap
                )
            else:
                stats, error = None, bi("レイヤなし", "No layer")
            for i, row in enumerate(rows):
                name = self.dates[key] + " [" + key[-5:] + "]"
                values = [row["group"], name]
                review = []
                if stats is None:
                    values += ["—"] * 6
                    review.append(error)
                else:
                    a = stats[i]
                    values += [
                        a[k]
                        for k in (
                            "possible",
                            "bracket",
                            "left",
                            "axis",
                            "right",
                        )
                    ]
                    values.append(
                        "—"
                        if not a["possible"]
                        else f"{a['imbalance']:.1%}"
                    )
                    alert = ag.label(
                        ag.level(a["imbalance"], self.threshold.values())
                    )
                    if a["possible"] and alert:
                        review.append(alert)
                    if not a["possible"]:
                        review.append(bi("候補なし", "No points"))
                if i in conflicts:
                    review.append(
                        bi("端外含む帯重複", "Overlap incl. margin")
                    )
                if row["outside_common_m"] > 1e-6:
                    review.append(bi("共通範囲外", "Extended"))
                warnings += bool(review)
                values.append(" / ".join(review))
                data.append((i, values, layer.name() if layer else ""))
        self.daily.setRowCount(len(data))
        for line, (i, values, name) in enumerate(data):
            for j, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                item.setData(Qt.ItemDataRole.UserRole, i)
                if j == 1:
                    item.setToolTip(name)
                if j == 8 and value:
                    item.setForeground(QColor("#b04318"))
                self.daily.setItem(line, j, item)
        self.daily.resizeColumnsToContents()
        self.daily.setMinimumHeight(
            min(
                int(self.height() * 0.24),
                self.daily.horizontalHeader().sizeHint().height()
                + min(6, len(data))
                * self.daily.verticalHeader().defaultSectionSize()
                + 5,
            )
        )
        if warnings:
            title += bi("  ⚠ 注意 {} 件", "  ⚠ Review {}").format(warnings)
        self.results.setTabText(1, title)
        self.highlight()

    def export_image(self):
        from .plan_png import save_preview
        from . import support

        try:
            save_preview(self)
        except Exception as exc:
            support.warn(self, exc)
