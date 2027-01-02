"""Optional storage controls shared by 03, 04 and 07."""

import math

from qgis.PyQt.QtWidgets import (
    QCheckBox, QFormLayout, QGroupBox, QLabel, QLineEdit,
)

from .i18n import bi


def _number(field):
    try:
        n = float(field.text().strip())
        if math.isfinite(n):
            return n
    except ValueError:
        pass
    field.setFocus()
    raise ValueError(field.accessibleName() + bi(
        " に数値を指定してください。", " needs a number.",
    ))


class _Note(QLabel):
    """Keep all wrapped lines visible in the host scrolling form."""

    def resizeEvent(self, event):
        super().resizeEvent(event)
        height = self.heightForWidth(event.size().width())
        if height > 0 and self.minimumHeight() != height:
            self.setMinimumHeight(height)


class Controls:
    def __init__(self, form):
        self.enable = QCheckBox(bi(
            "貯水容量と H–V・H–A 曲線を計算",
            "Calculate storage and H–V / H–A curves",
        ))
        self.enable.setObjectName("storageEnable")
        form.addRow(self.enable)
        panel = QGroupBox()
        panel.setObjectName("storagePanel")
        layout = QFormLayout(panel)
        form.addRow(panel)
        panel.hide()
        self.enable.toggled.connect(panel.setVisible)

        def line(label, key, default=""):
            field = QLineEdit(default)
            field.setObjectName("storage" + key)
            field.setAccessibleName(label)
            layout.addRow(label, field)
            return field

        def note(ja, en):
            label = _Note(bi(ja, en))
            label.setWordWrap(True)
            layout.addRow(label)

        note("水平な水面を想定します。水位 H は地形と同じ基準の標高です。"
             "2時期では両方に標高がある格子を使います。",
             "Use horizontal water elevations in the bed datum. Comparisons "
             "use cells supported by both surveys.")
        self.low = line(bi("下限水位 (m)", "Lower level (m)"), "Low")
        self.high = line(bi("上限水位 (m)", "Upper level (m)"), "High")
        self.step = line(bi("水位刻み (m)", "Step (m)"), "Step", "0.1")
        self.target = line(bi("指定水位 (m)", "Target (m)"), "Target")
        self.target.setPlaceholderText(bi(
            "空欄は上限水位", "Blank uses upper level",
        ))
        note("有効容量は上下限の容量差です。指定水位は刻みの途中でも計算します。",
             "Active storage is the volume between the limits. The target "
             "is evaluated exactly, even between steps.")
        self.manual = QCheckBox(bi(
            "湛水の起点を指定（WGS84）", "Specify an inundation seed (WGS84)",
        ))
        self.manual.setObjectName("storageManual")
        layout.addRow(self.manual)
        self.lat = line(bi("緯度 °", "Latitude °"), "Lat")
        self.lon = line(bi("経度 °", "Longitude °"), "Lon")
        for f in (self.lat, self.lon):
            f.setEnabled(False)
            self.manual.toggled.connect(f.setEnabled)
        note("自動ではAの最低セルを起点にします。水位より低く上下左右に"
             "つながる範囲のみを集計します。孤立した深みがあれば起点を指定します。",
             "The default seed is the lowest supported cell in A. Only cells "
             "below H connected by shared edges count. Specify a seed if a "
             "separate depression is deeper.")
        self.u = line(bi(
            "鉛直変動幅 ± (m)", "Vertical offset ± (m)",
        ), "Offset")
        self.u.setPlaceholderText(bi(
            "空欄はオフ。地形を一律に上下", "Optional uniform bed shift",
        ))
        self.variants = QCheckBox(bi(
            "補間方式・格子幅・位置を変えて比較（再計算）",
            "Test interpolation, grid size and shift (recompute)",
        ))
        self.variants.setObjectName("storageVariants")
        layout.addRow(self.variants)
        self.charts = QCheckBox(bi(
            "曲線図を保存（PNG・PDF）", "Save charts (PNG and PDF)",
        ))
        self.extent = QCheckBox(bi(
            "指定水位の湛水範囲を保存（GeoPackage）",
            "Save target inundation polygons (GeoPackage)",
        ))
        for key, box in (("Charts", self.charts), ("Extent", self.extent)):
            box.setObjectName("storage" + key)
            box.setChecked(True)
            layout.addRow(box)
        note("CSVと計算条件を保存します。未測域の容量は含みません。"
             "水面が計算範囲の端に達する場合は岸や欠測を確認してください。",
             "CSV and settings are always saved. Unmeasured terrain is "
             "excluded. Check shorelines and gaps at the support boundary.")

    def read(self, datum, reused, notes):
        from .storage_analysis import check

        high = _number(self.high)
        spec = dict(
            low=_number(self.low), high=high, step=_number(self.step),
            target=(_number(self.target) if self.target.text().strip()
                    else high),
            uncertainty=_number(self.u) if self.u.text().strip() else 0.0,
            extent=self.extent.isChecked(), charts=self.charts.isChecked(),
            variants=self.variants.isChecked(),
        )
        if self.manual.isChecked():
            spec["seed_ll"] = [_number(self.lat), _number(self.lon)]
        heights = check(spec, datum, reused)
        notes.append(bi(
            "貯水容量 H–V / H–A ｜ {low:g} ～ {high:g} m　刻み {step:g} m"
            "　指定 {target:g} m　計 {n} 水位　鉛直 ±{uncertainty:g} m\n"
            "起点 {seed}　4近傍の連結域。未測域と孤立域を除きます。",
            "Storage H–V / H–A | {low:g} to {high:g} m, step {step:g} m, "
            "target {target:g} m, {n} levels, vertical ±{uncertainty:g} m\n"
            "Seed {seed}. Four neighbours, no missing or disconnected cells.",
        ).format(n=len(heights), seed=spec.get("seed_ll", bi(
            "Aの最低セル", "lowest in A",
        )), **spec))
        return spec


def summary(info):
    header = bi(
        "貯水容量 ｜ 指定水位 {target_m:g} m　対象 {support_m2:,.6g} m²",
        "Storage | Target {target_m:g} m, support {support_m2:,.6g} m²",
    )
    rows = [header.format(**info)]
    for side, s in zip("AB", info["series"]):
        rows.append(side + bi(
            "　容量 {target_m3:,.6g} m³　水面積 {target_m2:,.6g} m²"
            "　有効容量 {active_m3:,.6g} m³",
            "  Volume {target_m3:,.6g} m³   Area {target_m2:,.6g} m²"
            "   Active {active_m3:,.6g} m³",
        ).format(**s))
        if s["dry_seed_warning"]:
            rows.append(bi(
                "　指定水位では起点が水面下にありません。容量ゼロの解釈に注意。",
                "  The seed is dry at this level. Check any zero volume.",
            ))
        if s["disconnected_m2"]:
            rows.append(bi(
                "　起点とつながらない低地 {disconnected_m2:,.6g} m² を除外。"
                "起点を確認してください。",
                "  Excluded {disconnected_m2:,.6g} m² below H disconnected "
                "from the seed. Check the seed.",
            ).format(**s))
    if info.get("comparison"):
        change = info["comparison"]
        pct = change["target_loss_pct"]
        rows.append(bi(
            "容量損失（A−B） {:+,.6g} m³　減少率 {}",
            "Storage loss (A−B) {:+,.6g} m³   Loss rate {}",
        ).format(change["target_loss_m3"],
                 "—" if pct is None else f"{pct:.5g}%"))
    if info["provisional"]:
        rows.append(bi(
            "暫定値です。高さ基準・岸・未測域を確認してください。",
            "Provisional. Check the datum, shoreline and missing terrain.",
        ))
    if any(s["touch_upper_scenario"] for s in info["series"]):
        rows.append(bi(
            "湛水域が有効範囲の端に達します。全体容量は確認できません。",
            "Water reaches the support boundary. Full capacity is unknown.",
        ))
    if any(s["above_observed"] for s in info["series"]):
        rows.append(bi(
            "観測水面より高い水位を含みます。陸側の地形を確認してください。",
            "Some levels exceed observed water. Check terrain above water.",
        ))
    if any(v["status"] == "skipped" for v in info.get("scenarios", [])):
        rows.append(bi(
            "一部の再計算を省略しました。sensitivity.csv を確認してください。",
            "Some grid scenarios skipped. Check sensitivity.csv.",
        ))
    rows.append("area/storage/curves.csv")
    return "\n".join(rows)
