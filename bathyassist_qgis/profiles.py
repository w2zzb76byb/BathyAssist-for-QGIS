"""Fixed-section analysis using the desktop engine and its plotting code."""

from .i18n import tr as _t, bi
import re
from itertools import chain
import datetime
import json
import csv
import math
import tempfile
import uuid
from pathlib import Path
from dataclasses import asdict, replace
from types import SimpleNamespace
import numpy as np
from .engine import core, tracks, policy, display, plots
from . import (
    plan,
    agreement as ag,
    agreement_report as report,
    repeat,
    minlod,
    lod_report,
)


def natural(s):
    return [
        int(v) if v.isdigit() else v.casefold()
        for v in re.split(r"(\d+)", s)
    ]


def number(label, text, low, high, integer=False):
    try:
        v = float(text)
        if (
            math.isfinite(v)
            and low <= v <= high
            and (not integer or v.is_integer())
        ):
            return int(v) if integer else v
    except (TypeError, ValueError):
        pass
    raise ValueError(
        _t("{0} は {1}～{2} の").format(label, low, high)
        + (_t("整数") if integer else _t("有限値"))
        + _t("で入力してください。")
    )


def intervals(a, b):
    x = np.union1d(a.s, b.s)
    ok = np.diff(x) > 0
    for p in (a, b):
        if not len(p.valid_edges):
            return []
        j = np.searchsorted(p.s, x[:-1], side="right") - 1
        ok &= (
            (j >= 0)
            & (j < len(p.valid_edges))
            & p.valid_edges[np.clip(j, 0, len(p.valid_edges) - 1)]
        )
    runs = np.flatnonzero(np.diff(np.r_[False, ok, False])).reshape(-1, 2)
    return [
        [float(x[i]), float(x[j])] for i, j in runs if x[j] - x[i] > 1e-8
    ]


def has_common(a, b):
    return bool(intervals(a, b))


def checked_change(a, b):
    if not has_common(a, b):
        return dict(
            status="blocked",
            reason=_t(
                "共通の支持辺がありません。単日で支持を確認してください。"
            ),
        )
    return core.sediment_change(a, b)


def calculate(
    paths,
    dates,
    datum,
    origin,
    sections,
    cfg,
    mode,
    outer=None,
    holes=None,
    allow=False,
    inside=False,
    stage="confirmed",
    approve=None,
    zone="+09:00",
    widths=None,
    prepared=None,
):
    from .engine.correction19 import parse_timezone

    cfg.validate()
    if widths and (
        mode != "line" or set(widths) != {sec.id for sec in sections}
    ):
        raise ValueError(
            bi(
                "測線別半幅の対応を確認してください。",
                "Check half-width IDs.",
            )
        )
    if (
        any(sec.length / cfg.bin_m > 100000 for sec in sections)
        or sum(
            sec.length / min(cfg.output_step_m, cfg.bin_m)
            for sec in sections
        )
        > 2000000
    ):
        raise ValueError(
            _t(
                "ビン幅・間隔が狭すぎます。測線を分割するか間隔を広げてください。"
            )
        )
    with policy.scope(allow, inside):
        surveys = []
        results = []
        for path, date in zip(paths, dates):
            s = (
                prepared[len(surveys)]
                if prepared is not None
                else core.load_survey(
                    path, mode, tz=parse_timezone(zone)[0]
                )
            )
            s.allow_zero = allow
            s.datum = datum
            s.date = date
            s.name = date
            surveys.append(s)
            analysis = (
                tracks.analyze_tracks(
                    s, sections, origin, cfg, outer, holes
                )
                if cfg.track_filter and mode == "line"
                else None
            )
            profiles = []
            for sec in sections:
                if (
                    not 0.001 <= sec.length
                    or sec.length / cfg.output_step_m > 500000
                ):
                    raise ValueError(
                        _t("測線長または標本数を確認してください。")
                    )
                ctx = (
                    tracks.fixed_context(analysis, sec.id)
                    if analysis
                    else None
                )
                if ctx is not None:
                    ctx["reference_confirmed"] = True
                profiles.append(
                    core.make_profile(
                        s,
                        sec,
                        origin,
                        replace(cfg, band_half_m=widths[sec.id])
                        if widths
                        else cfg,
                        [],
                        outer,
                        holes,
                        track_context=ctx,
                    )
                )
            if mode == "line":
                for prof in profiles:
                    prof.metadata["sampling"] = plan.profile_summary(
                        prof, s
                    )
            results.append(profiles)

    def preview(a, b):
        if a.kind != "bed" or b.kind != "bed":
            raise ValueError(
                _t("暫定比較には同じ単位の補正済み河床標高が必要です。")
            )
        if any(
            x.metadata.get("track", {}).get("comparison_blocked")
            for x in (a, b)
        ):
            raise ValueError(
                _t("軌跡判定により比較保留。単日で支持を確認してください。")
            )
        x = np.union1d(a.s, b.s)
        mid = (x[:-1] + x[1:]) / 2
        if not has_common(a, b) or not np.any(
            np.isfinite(a.evaluate(mid)) & np.isfinite(b.evaluate(mid))
        ):
            raise ValueError(_t("共通支持なし。単日で確認してください。"))
        return dict(
            status="preview",
            reason=_t("暫定比較・基準未確定\u3000断面積は算定不可"),
        )

    region = dict(mode="manual" if outer else "unbounded", accepted=False)
    if mode == "area" and not outer and len(results) == 2 and approve:
        spans = {a.section.id: intervals(a, b) for a, b in zip(*results)}
        if not all(spans.values()):
            raise ValueError(
                _t(
                    "共通支持のない測線があります。対象セットと単日図を確認してください。"
                )
            )
        region.update(
            mode="continuous_support",
            intervals_m=spans,
            id=uuid.uuid4().hex,
        )
        if stage == "confirmed":
            if not approve(spans):
                raise ValueError(
                    _t("領域未採用。手動外周または暫定比較を選択できます。")
                )
            region.update(
                accepted=True,
                utc=datetime.datetime.now(
                    datetime.timezone.utc
                ).isoformat(),
            )
            for row in results:
                for prof in row:
                    prof.metadata["support_region_id"] = region["id"]
                    prof.warnings[:] = [
                        t
                        for t in prof.warnings
                        if not t.startswith(_t("河道領域未指定"))
                    ]
    changes = (
        [
            (preview(a, b) if stage == "preview" else checked_change(a, b))
            for a, b in zip(*results)
        ]
        if len(results) == 2
        else [None] * len(sections)
    )
    return SimpleNamespace(
        surveys=surveys,
        sections=sections,
        origin=origin,
        water=[],
        manual=[],
        settings=cfg,
        outer=outer,
        holes=holes,
        downstream=None,
        results=results,
        changes=changes,
        display=display.DisplaySettings(
            show_change_fill=stage == "confirmed"
        ),
        context=dict(
            region=region,
            band_half_by_id=widths or {},
            stage=stage,
            allow_zero=allow,
            inside_only=inside,
            mode=mode,
        ),
    )


@plots.local_style
def figure(project, i):
    from matplotlib import rc_context

    a = project.results[-1][i]
    b = project.results[0][i] if project.changes[i] else None
    cfg = project.display
    cfg.validate()
    tentative = project.context.get("stage") == "preview"
    if b and not cfg.show_target:
        if not cfg.show_comparison:
            raise ValueError(_t("比較元または比較先を表示してください。"))
        a, b = b, None
    if cfg.show_comparison and b:
        if project.changes[i]["status"] == "blocked":
            raise ValueError(
                project.changes[i]["reason"]
                + _t(" 比較表示を解除して単日図を確認してください。")
            )
        if cfg.height_mode != display.HEIGHT_MODES[0] and (
            a.metadata["reference_m"] is None
            or a.metadata["reference_m"] != b.metadata["reference_m"]
        ):
            raise ValueError(
                _t("基準水面が異なります。河床標高表示を選択してください。")
            )
    with (
        rc_context(),
        policy.scope(
            project.context["allow_zero"], project.context["inside_only"]
        ),
    ):
        from .survey_time import labels

        records = project.context.get("survey_times")
        if records:
            for row, caption in zip(project.results, labels(records)):
                row[i].time_caption = caption
        fig = plots.section_figure(project, a, b)
        fig.text(
            0.1,
            0.012,
            (
                _t("直接測線")
                if a.metadata["mode"] == "line"
                else _t("面測量 ") + project.settings.area_method
            ),
            fontsize=8,
        )
        if tentative:
            fig.text(
                0.5,
                0.238,
                (
                    bi(
                        "暫定比較 ／ 基準差による見かけの変動を含む可能性あり ／ 積算不可",
                        "Preview. Datum offsets may mimic change. No areas.",
                    )
                    if cfg.show_change_fill and b and cfg.show_comparison
                    else _t(
                        "暫定比較 ／ 高さ基準未確認 ／ 正式な断面積算定不可"
                    )
                ),
                ha="center",
                color="#ac3611",
                weight="bold",
            )
            fig.texts[0].set_text(_t("【暫定】") + fig.texts[0].get_text())
        if project.changes[i] and (
            not cfg.show_target or not cfg.show_comparison
        ):
            fig.texts[0].set_text(
                fig.texts[0]
                .get_text()
                .replace(
                    _t("単日断面"),
                    (
                        _t("比較元のみ")
                        if not cfg.show_target
                        else _t("比較先のみ")
                    ),
                )
            )
        return fig


def clean(v):
    if isinstance(v, np.ndarray):
        return clean(v.tolist())
    if isinstance(v, np.generic):
        return clean(v.item())
    if isinstance(v, float) and not math.isfinite(v):
        return None
    if isinstance(v, (tuple, list)):
        return [clean(x) for x in v]
    if isinstance(v, dict):
        return {str(k): clean(a) for k, a in v.items()}
    return v


def subset(project, ids):
    if not ids:
        raise ValueError(_t("保存対象の測線を選択してください。"))
    return [(i, project.sections[i]) for i in sorted(set(ids))]


def file_key(project, i, sec):
    key = f"XS{i + 1:03}"
    if any(
        r.get("display_name") == sec.id
        for r in project.context.get("confirmed", [])
    ):
        clean_name = (
            re.sub(r"[^一-龯ぁ-んァ-ヶー々a-zA-Z0-9_.-]+", "_", sec.id)
            .strip(" ._")[:32]
            .rstrip(".")
        )
        if clean_name and clean_name != key:
            key += "_" + clean_name
    return key


def _figure_stem(project, i, sec):
    key = file_key(project, i, sec)
    if project.context.get("stage") == "preview":
        return _t(
            "PREVIEW_{0}_暫定比較_高さ基準未確認_正式な断面積算定不可"
        ).format(key)
    return key


def uniform_width(project):
    widths = set(project.context.get("band_half_by_id", {}).values())
    if len(widths) > 1:
        return None
    return next(iter(widths), project.settings.band_half_m)


def reference(project, folder, ids):
    if project.context["stage"] != "preview":
        raise ValueError(_t("暫定比較のみです。"))
    dest = Path(folder) / (
        "PREVIEW_" + _t("暫定図") + "_" + uuid.uuid4().hex[:12]
    )
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        out = Path(tmp) / "result"
        out.mkdir()
        records = []
        for i, sec in subset(project, ids):
            fig = figure(project, i)
            name = _figure_stem(project, i, sec)
            records.append(dict(id=sec.id, file=name))
            for ext in ["png", "pdf"]:
                fig.savefig(
                    out / (name + "." + ext), dpi=project.display.dpi
                )
            fig.clear()
        data = dict(
            stage="preview",
            reason=_t("高さ基準未確認・積算禁止"),
            runs=project.context.get("runs"),
            dates=project.context.get("dates"),
            sections=records,
            sampling_half_m=uniform_width(project),
            band_half_by_id=project.context.get("band_half_by_id", {}),
            planned_width=project.context.get("planned_width", False),
            display=asdict(project.display),
            bends=project.settings.bends,
            utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        )
        (out / "preview_manifest.json").write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding="utf8"
        )
        out.rename(dest)
    return dest


def export(project, folder, ids=None, *, receipt=None):
    if project.context.get("stage") == "preview":
        raise ValueError(_t("暫定比較は画面表示専用です。"))
    dest = Path(folder) / (
        "sections_" + _t("断面図") + "_" + uuid.uuid4().hex[:10]
    )
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        out = Path(tmp) / "result"
        out.mkdir()
        written = []

        def record(name):
            written.append(name)
            return out / name

        audit = dict(
            version="0.22.0-dev4",
            context=project.context,
            origin=project.origin,
            outer=project.outer,
            holes=project.holes,
            settings=dict(
                asdict(project.settings), band_half_m=uniform_width(project)
            ),
            display=asdict(project.display),
            sections=[],
        )
        measurements = []
        spec = (
            project.context.get("minlod")
            if project.context.get("stage") == "confirmed"
            else None
        )
        limits = []
        directory = out / "comparison" / "minlod"
        for i, sec in subset(
            project, range(len(project.sections)) if ids is None else ids
        ):
            name = _figure_stem(project, i, sec)
            data = dict(
                file=name,
                section=asdict(sec),
                change=project.changes[i],
                profiles=[],
            )
            audit["sections"].append(data)
            for j, row in enumerate(project.results):
                p = row[i]
                segs, info = core.simplify_profile(
                    p, project.settings.bends
                )
                data["profiles"].append(
                    dict(
                        date=p.date,
                        datum=p.datum,
                        kind=p.kind,
                        metadata=p.metadata,
                        warnings=p.warnings,
                        simplification=info,
                        source_rows=p.raw_rows,
                    )
                )

                def table(suffix, header, rows):
                    with record(f"{name}_{j + 1}_{suffix}.csv").open(
                        "w", encoding="utf-8-sig", newline=""
                    ) as f:
                        w = csv.writer(f)
                        w.writerow(
                            ["section", "date", "mode", "kind", "datum"]
                            + header
                        )
                        for rec in rows:
                            w.writerow(
                                [
                                    sec.id,
                                    p.date,
                                    p.metadata["mode"],
                                    p.kind,
                                    p.datum,
                                ]
                                + clean(list(rec))
                            )

                table(
                    "calc",
                    ["s_m", "z_m", "supported_to_next"],
                    zip(p.s, p.z, chain(p.valid_edges, (None,))),
                )
                table(
                    "display",
                    ["segment", "s_m", "z_m"],
                    (
                        (k, x, y)
                        for k, seg in enumerate(segs)
                        for x, y in seg
                    ),
                )
                if p.metadata["mode"] == "line" and project.context.get(
                    "plan_audit"
                ):
                    table(
                        "sampling",
                        [
                            "input_row",
                            "status",
                            "station_m",
                            "left_offset_m",
                        ],
                        plan.point_audit(
                            project.surveys[j], p, project.origin
                        ),
                    )
                bins = p.metadata.get("bins", [])
                if bins:
                    table("bins", list(bins[0]), (r.values() for r in bins))
            ch = project.changes[i]
            stats = ag.result(project, i)
            if stats is not None:
                data["agreement"] = stats["summary"]
                measurements.append(
                    report.export_section(out, name, project, i, stats)
                )
                for suffix in ("_pairs.csv", ".png", ".pdf"):
                    record(f"comparison/{name}{suffix}")
                if stats["bins"]:
                    record(f"comparison/{name}_offset_bins.csv")
            if ch and ch.get("status") == "computed":
                if spec:
                    directory.mkdir(parents=True, exist_ok=True)
                    rows = minlod.section(ch, spec)
                    data["minlod"] = rows
                    limits.extend(dict(file=name, **r) for r in rows)
                    minlod.write_fragments(
                        directory / (name + "_intervals.csv"), ch, spec
                    )
                    lod_report.save(
                        lod_report.section(project, i, spec, rows),
                        directory,
                        name,
                        project.display.dpi,
                    )
                    for suffix in ("_intervals.csv", ".png", ".pdf"):
                        record(f"comparison/minlod/{name}{suffix}")
                with record(name + "_change.csv").open(
                    "w", encoding="utf-8-sig", newline=""
                ) as fp:
                    writer = csv.writer(fp)
                    writer.writerow(
                        ["s_m", "after_minus_before_m", "common_to_next"]
                    )
                    writer.writerows(
                        clean(row)
                        for row in zip(
                            ch["s_m"],
                            ch["delta_z_m"],
                            chain(ch["valid_intervals"], (None,)),
                        )
                    )
            fig = figure(project, i)
            try:
                for ext in ("png", "pdf"):
                    fig.savefig(
                        record(name + "." + ext), dpi=project.display.dpi
                    )
            finally:
                fig.clear()
        if measurements:
            audit["comparison"] = dict(
                type=ag.classification(project),
                difference="B - A (bed elevation in m)",
                weight="length of shared linear intervals, gaps excluded",
                r2_identity_a=(
                    "1 - mean squared difference / variance of A, "
                    "undefined for constant A"
                ),
                r2=(
                    "OLS with intercept, r squared, undefined if either "
                    "profile constant"
                ),
                validation=(
                    "descriptive differences only, no independent truth"
                ),
                offset_correlation=(
                    "unweighted across common bin fragments with both "
                    "surveys"
                ),
                table="comparison/metrics.csv",
            )
            report.summary(out, measurements)
            record("comparison/metrics.csv")
        if limits:
            minlod.table(
                record("comparison/minlod/sensitivity.csv"), limits
            )
            audit["minlod"] = dict(
                settings=spec,
                table="comparison/minlod/sensitivity.csv",
                codes={"1": "deposition", "-1": "erosion", "0": "within"},
            )
        with record("analysis.json").open("w", encoding="utf8") as stream:
            json.dump(
                clean(audit),
                stream,
                ensure_ascii=False,
                indent=2,
                allow_nan=False,
            )
        out.rename(dest)
        if receipt is not None:
            receipt.update(data=audit, names=tuple(written))
    return dest


def dialog(plugin, preferred_line=None):
    from qgis.PyQt.QtWidgets import (
        QDialog,
        QHBoxLayout,
        QVBoxLayout,
        QFormLayout,
        QLineEdit,
        QCheckBox,
        QComboBox,
        QLabel,
        QPushButton,
        QFileDialog,
        QMessageBox,
        QTabWidget,
        QWidget,
    )
    from qgis.PyQt.QtGui import QPixmap
    from . import forms as f, lines, layers as L, support
    import io

    d = QDialog(plugin.iface.mainWindow())
    d.setWindowTitle(_t("研究断面 ｜ 計算と表示"))
    layout = QHBoxLayout(d)
    tabs = QTabWidget()
    layout.addWidget(tabs)

    from .agreement_ui import Review, Windows

    def tab(name, bottom=None):
        from qgis.PyQt.QtWidgets import QScrollArea

        w = QWidget()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(w)
        scroll.setMinimumWidth(390)
        if bottom is None:
            tabs.addTab(scroll, name)
        else:
            page = QWidget()
            box = QVBoxLayout(page)
            box.setContentsMargins(0, 0, 0, 0)
            scroll.setObjectName("inputScroll")
            box.addWidget(scroll, 1)
            box.addWidget(bottom)
            tabs.addTab(page, name)
        return QFormLayout(w)

    calc = QPushButton(_t("計算"))
    calc.setObjectName("calculate")
    calc.setAutoDefault(False)
    form = tab(_t("入力・解析"), calc)
    view = tab(_t("表示・保存"))
    from .share_ui import ShareOptions

    sharing = ShareOptions()
    view.addRow(sharing)
    stagebox = QComboBox()
    stagebox.addItems(
        [
            _t("単日"),
            _t("暫定比較（参考図のみ）"),
            _t("確定比較"),
            bi(
                "反復比較（1レイヤ・2時間帯）",
                "Repeat (one layer, two windows)",
            ),
        ]
    )
    form.addRow(_t("解析区分"), stagebox)
    stagebox.setObjectName("stage")
    target = f.combo("point raw")
    base = f.combo("point")
    line = f.combo("line", preferred=preferred_line)
    outer = f.combo("polygon")
    hole = f.combo("polygon")
    base.setObjectName("base")
    line.setObjectName("lines")
    outer.setObjectName("outer")
    target.setObjectName("target")
    method = QComboBox()
    method.setObjectName("profileMethod")
    method.addItems([_t("面測量 TIN"), _t("面測量 IDW"), _t("測線直接")])
    origin = QLineEdit()
    origin.setPlaceholderText(_t("空欄は対象日の自動原点"))
    for title, box in zip(
        [
            _t("比較元（早い日）"),
            _t("比較先・単日対象"),
            _t("確定測線"),
            _t("外周（空欄は自動支持）"),
            _t("除外（選択1件）"),
            _t("方式"),
            _t("原点 緯度,経度"),
        ],
        [base, target, line, outer, hole, method, origin],
    ):
        form.addRow(title, box)
    if preferred_line:
        method.setCurrentIndex(2)
    params = {}
    for label, key in [
        (_t("間隔 m"), "output_step_m"),
        (_t("ビン幅 m"), "bin_m"),
        (_t("帯半幅 m"), "band_half_m"),
        (_t("最大欠測幅 m"), "max_gap_m"),
        (_t("最大辺 m"), "area_max_edge_m"),
        (_t("半径 m"), "area_radius_m"),
        (_t("孤立距離 m"), "isolated_threshold_m"),
        (_t("IDW指数"), "idw_power"),
        (_t("近傍数"), "idw_neighbors"),
    ]:
        params[key] = QLineEdit(str(getattr(core.Settings(), key)))
        params[key].setObjectName(key)
        params[key].setAccessibleName(label)
        form.addRow(label, params[key])
    use_plan = QCheckBox(
        bi("確定線に保存した計画半幅を使う", "Use saved plan half-width")
    )
    use_plan.setObjectName("usePlanWidth")
    use_plan.setChecked(True)
    use_plan.hide()
    form.addRow(use_plan)
    plan_text = QLabel()
    plan_text.setWordWrap(True)
    plan_text.hide()
    form.addRow(plan_text)
    point_report = QCheckBox(
        bi(
            "測点別の採否・離隔CSVも保存（単日・確定）",
            "Include row and offset CSV (single / confirmed)",
        )
    )
    point_report.setObjectName("pointAudit")
    form.addRow(point_report)

    def get_details(layer):
        return [
            (str(r["uid"]), json.loads(r["details"] or "{}"))
            for r in layer.getFeatures()
        ]

    track = QCheckBox(_t("直接方式で軌跡選別"))
    form.addRow(track)
    field = params["band_half_m"]
    manual = [field.text()]
    from qgis.PyQt.QtCore import Qt

    plan_text.setTextFormat(Qt.TextFormat.PlainText)
    plan_text.setObjectName("effectivePlanWidth")

    def update_plan_inputs(*_):
        direct = method.currentIndex() == 2
        track.setEnabled(direct)
        track.setVisible(direct)
        params["max_gap_m"].setEnabled(direct)
        for key in ("area_max_edge_m", "area_radius_m"):
            params[key].setEnabled(not direct)
        for key in ("idw_power", "idw_neighbors"):
            params[key].setEnabled(method.currentIndex() == 1)
        for key in (
            "max_gap_m",
            "area_max_edge_m",
            "area_radius_m",
            "idw_power",
            "idw_neighbors",
        ):
            edit = params[key]
            edit.setVisible(edit.isEnabled())
            form.labelForField(edit).setVisible(edit.isEnabled())
        point_report.setVisible(direct and stagebox.currentIndex() != 1)
        use_plan.hide()
        plan_text.hide()
        if field.isEnabled():
            manual[0] = field.text()
        else:
            field.setText(manual[0])
        field.setEnabled(True)
        field.setToolTip("")
        if not direct or not line.currentData():
            return
        widths = {}
        value = bi("要確認", "Check plan")
        try:
            layer = f.selected(line)
            if not layer or "details" not in layer.fields().names():
                return
            details = get_details(layer)
            if not any(
                v.get("plan", {}).get("half_m") is not None
                for _, v in details
            ):
                return
            widths = plan.verified_widths(details, lines.confirmed(layer))
            widths = dict(
                sorted(widths.items(), key=lambda kv: natural(kv[0]))
            )
            lo, hi = min(widths.values()), max(widths.values())
            if lo == hi:
                value = f"{lo:.4f}"
                note = bi(
                    "計画半幅 ±{} m", "Planned half-width ±{} m"
                ).format(value)
            else:
                value = bi("測線別 ", "By ID ") + f"{lo:.4f}–{hi:.4f}"
                note = bi(
                    "計画半幅（m） ", "Plan widths (m) "
                ) + "   ".join(
                    f"{uid} ±{w:.4f}" for uid, w in list(widths.items())[:5]
                )
                if len(widths) > 5:
                    note += " …"
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            note = str(exc)
        use_plan.show()
        plan_text.show()
        if use_plan.isChecked():
            field.setEnabled(False)
            field.setText(value)
            field.setToolTip(
                "\n".join(f"{k} ±{w:.6f} m" for k, w in widths.items())
            )
        else:
            note += bi(
                "（解除中。手入力値を使用）", " (off, manual value used)"
            )
        plan_text.setText(note)

    for combo in (method, line, stagebox):
        combo.currentIndexChanged.connect(update_plan_inputs)
    use_plan.toggled.connect(update_plan_inputs)
    update_plan_inputs()
    index = QComboBox()
    index.setObjectName("sectionIndex")
    height = QComboBox()
    height.addItems(display.HEIGHT_MODES)
    bends = QLineEdit("-1")
    scale = QLineEdit("1")
    for title, widget in [
        (_t("測線"), index),
        (_t("縦軸"), height),
        (_t("折れ点（−1 全点）"), bends),
        (_t("鉛直倍率"), scale),
    ]:
        view.addRow(title, widget)
    flags = {}
    for key, title in zip(
        (
            "comparison target change_fill points iqr calc simple water "
            "shared"
        ).split(),
        [
            _t("比較元を表示"),
            _t("比較先を表示"),
            _t("堆積・侵食"),
            _t("近傍実測点"),
            _t("IQR（中央50%・精度ではありません）"),
            _t("計算断面"),
            _t("表示折れ線"),
            _t("基準水面"),
            _t("共通軸"),
        ],
    ):
        b = QCheckBox(title)
        b.setObjectName(key)
        b.setChecked(True)
        view.addRow(b)
        flags["shared_axes" if key == "shared" else "show_" + key] = b
    side = QVBoxLayout()
    layout.addLayout(side)
    pic = QLabel(_t("入力を選択し「計算」を押してください。"))
    from qgis.PyQt.QtWidgets import (
        QScrollArea,
        QListWidget,
        QAbstractItemView,
    )
    from qgis.PyQt.QtCore import Qt, QTimer

    scroll = QScrollArea()
    scroll.setWidget(pic)
    scroll.setAlignment(Qt.AlignmentFlag.AlignCenter)
    side.addWidget(scroll, 1)
    zoom = QComboBox()
    zoom.addItems([_t("画面に合わせる"), "100%", "150%", "200%"])
    view.addRow(_t("拡大"), zoom)
    multi = QListWidget()
    multi.setSelectionMode(
        QAbstractItemView.SelectionMode.ExtendedSelection
    )
    multi.setMaximumHeight(92)
    view.addRow(_t("選択保存用 Ctrl"), multi)
    options = tab(_t("軸・画質"))
    fields = {}
    for k, title, value in [
        ("x_range", _t("横軸 最小,最大"), ""),
        ("y_range", _t("縦軸 最小,最大"), ""),
        ("x_tick", _t("横目盛 m"), ""),
        ("y_tick", _t("縦目盛 m"), ""),
        ("width_in", _t("幅 inch"), "11"),
        ("height_in", _t("高さ inch"), "7"),
        ("dpi", _t("保存 dpi"), "200"),
    ]:
        fields[k] = QLineEdit(value)
        options.addRow(title, fields[k])
    options.addRow(QLabel(_t("軸の空欄は自動。倍率欄は「自動」も可。")))
    review = Review(plugin)
    review_page = QScrollArea()
    review_page.setWidgetResizable(True)
    review_page.setWidget(review)
    review_tab = tabs.addTab(
        review_page, bi("再現性・差分", "Repeat / differences")
    )
    tabs.setTabEnabled(review_tab, False)
    tabs.setTabToolTip(
        review_tab,
        bi(
            "確定比較または反復比較を計算すると開けます。",
            "Calculate a confirmed or repeat comparison first.",
        ),
    )
    from . import lod_ui

    panel = lod_ui.Panel()
    extra = QScrollArea()
    extra.setWidgetResizable(True)
    extra.setWidget(panel)
    lod_tab = tabs.addTab(extra, bi("検出限界", "minLoD"))
    tabs.setTabEnabled(lod_tab, False)
    tabs.setTabToolTip(
        lod_tab,
        bi(
            "確定比較・反復比較の計算後に使えます。",
            "Compute a confirmed comparison or repeat pair first.",
        ),
    )
    raster = []

    def fit():
        if not raster:
            return
        src = raster[0]
        zoom_box = {review_tab: review.zoom, lod_tab: panel.zoom}.get(
            tabs.currentIndex(), zoom
        )
        ratio = pic.devicePixelRatioF()
        size = scroll.viewport().size()
        scale = (
            min(
                (size.width() - 5) / src.width(),
                (size.height() - 5) / src.height(),
            )
            if not zoom_box.currentIndex()
            else [1, 1, 1.5, 2][zoom_box.currentIndex()] / ratio
        )
        out = src.scaledToWidth(
            max(1, int(min(6000, src.width() * scale * ratio))),
            Qt.TransformationMode.SmoothTransformation,
        )
        out.setDevicePixelRatio(ratio)
        pic.setPixmap(out)
        pic.resize(pic.sizeHint())

    timer = QTimer(d)
    timer.setSingleShot(True)
    timer.timeout.connect(fit)
    resize = scroll.resizeEvent

    def onresize(event):
        resize(event)
        timer.start(100)

    scroll.resizeEvent = onresize
    zoom.currentIndexChanged.connect(lambda *_: fit())
    review.zoom.currentIndexChanged.connect(lambda *_: fit())
    panel.zoom.currentIndexChanged.connect(lambda *_: fit())
    refresh_lod = QTimer(d)
    refresh_lod.setSingleShot(True)
    status = QLabel()
    status.setWordWrap(True)
    side.addWidget(status)
    cache = []
    ab_cache = []
    rings_cache = []
    hashes = []

    def clear_results(*_):
        cache.clear()
        raster.clear()
        pic.clear()
        status.clear()
        review.reset()
        refresh_lod.stop()
        panel.line.blockSignals(True)
        panel.line.clear()
        panel.line.blockSignals(False)
        panel.controls.mode.setCurrentIndex(0)
        panel.controls.set_project(None)
        panel.clear()
        tabs.setTabEnabled(lod_tab, False)
        tabs.setTabEnabled(review_tab, False)
        for btn, _label in saves:
            btn.setEnabled(False)

    def read():
        from .datum import check

        clear_results()
        split_mode = stagebox.currentIndex() == 3
        stage = ["single", "preview", "confirmed", "confirmed"][
            stagebox.currentIndex()
        ]
        paired = stage != "single" and not split_mode
        if paired and base.count() < 3:
            raise ValueError(hint.text())
        if not target.currentData():
            raise ValueError(_t("比較先・単日対象を選択してください。"))
        if paired and not base.currentData():
            raise ValueError(_t("比較元を指定してください。"))
        if paired and base.currentData() == target.currentData():
            raise ValueError(hint.text())
        if L.role(f.selected(target)) == "raw":
            if stage != "single" or method.currentIndex() != 2:
                raise ValueError(
                    _t(
                        "生測点は測線直接・単日表示専用です。"
                        "比較には補正済み測点を指定してください。"
                    )
                )
            path, m = L.original(f.selected(target))
            if m.get("method") == "area":
                raise ValueError(
                    _t("面測量の生測点です。02で補正してください。")
                )
            datasets = [
                (
                    path,
                    (
                        None,
                        dict(
                            m, datum="", method="line", surveys=[m["info"]]
                        ),
                        0,
                    ),
                )
            ]
        else:
            datasets = [
                L.source(f.selected(b))
                for b in ((base, target) if paired else (target,))
            ]
        prepared = period = None
        if split_mode:
            period = repeat.periods(
                [edit.text() for edit in windows.fields]
            )
            for edit, value in zip(windows.fields, period):
                if edit.text() != value:
                    edit.setText(value)
            datasets, prepared = repeat.split(datasets[0], period)
        if not target.currentData():
            raise ValueError(_t("対象日の測点を指定してください。"))
        mode = "line" if method.currentIndex() == 2 else "area"
        meta = [
            (
                m["datum"],
                m["zone"],
                m.get("allow_zero", False),
                m.get("inside_only", False),
            )
            for _, (_, m, j) in datasets
        ]
        if (
            stage != "single"
            and plan_demo.DEMO_DATUM in {v[0] for v in meta}
            and meta[0][0] != meta[1][0]
        ):
            raise ValueError(
                bi(
                    "人工デモと他の高さ基準を混ぜないでください。",
                    "Do not mix demo and other datums.",
                )
            )
        auto = mode == "area" and not outer.currentData()
        info, errors = check(
            datasets, mode, stage, auto or bool(outer.currentData())
        )
        status.setText("\n".join(info + errors))
        if errors:
            raise ValueError("\n".join(errors))
        if (
            stage == "preview"
            and QMessageBox.question(
                d,
                _t("暫定表示の条件"),
                "\n".join(info)
                + _t(
                    "\n同じ鉛直基準の可能性を資料で確認しましたか？"
                    " 異なる基準は重ねられません。正式積算なし。"
                    "参考図だけ保存できます。"
                ),
                QMessageBox.StandardButton.Yes
                | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            != QMessageBox.StandardButton.Yes
        ):
            return
        datum, zone, allow, inside = meta[0]
        from .engine.correction19 import parse_timezone

        if stage == "preview":
            datum = ""
        dates = [m["surveys"][j]["date"] for _, (_, m, j) in datasets]
        if not line.currentData():
            raise ValueError(_t("05で保存した確定測線を選択してください。"))
        paths = [p for p, _ in datasets]
        layer = f.selected(line)
        ab = lines.confirmed(layer)
        details = get_details(layer)
        planned_half = (
            plan.verified_widths(details, ab)
            if mode == "line" and use_plan.isChecked()
            else {}
        )
        rings = L.polygon(f.selected(outer), f.selected(hole)) or []
        with policy.scope(allow, inside):
            org = (
                [
                    number(_t("原点 緯度,経度"), x, -180, 180)
                    for x in origin.text().split(",")
                ]
                if origin.text().strip()
                else core.default_origin(
                    core.load_survey(
                        paths[-1], mode, tz=parse_timezone(zone)[0]
                    )
                )
            )
        if len(org) != 2 or not (abs(org[0]) <= 90 and abs(org[1]) <= 180):
            raise ValueError(_t("原点の緯度経度を確認してください。"))
        ss = [
            core.Section(uid, *core.to_xy(ll, org).tolist())
            for uid, ll in sorted(ab, key=lambda x: natural(x[0]))
        ]
        if split_mode:
            ss = [sec for sec in ss if sec.id == windows.line.currentText()]
            if len(ss) != 1:
                raise ValueError(
                    bi(
                        "対象測線を選択してください。",
                        "Select one section.",
                    )
                )
            if planned_half:
                planned_half = {ss[0].id: planned_half[ss[0].id]}
        region = [core.to_xy(r, org).tolist() if r else [] for r in rings]

        def approve(spans):
            rows = [
                _t("共通の連続支持区間（始点から m）／ 河岸を表しません。")
            ]
            for key, parts in spans.items():
                rows.append(
                    key
                    + "　"
                    + "、".join(f"{a:.3f}～{b:.3f}" for a, b in parts)
                )
            return f.ask(
                d,
                _t("自動支持を解析領域として採用しますか？"),
                "\n".join(rows),
                True,
            )

        values = {}
        for k, v in params.items():
            if k == "band_half_m" and planned_half:
                # Per-ID values override the base settings before sampling.
                values[k] = max(planned_half.values())
                continue
            if not v.isEnabled():
                continue
            lo, hi = {
                "idw_neighbors": (3, 64),
                "isolated_threshold_m": (0, 100000),
                "idw_power": (0.00001, 10),
                "output_step_m": (0.01, 100000),
            }.get(k, (0.00001, 100000))
            try:
                values[k] = number(
                    v.accessibleName(),
                    v.text(),
                    lo,
                    hi,
                    k == "idw_neighbors",
                )
            except ValueError:
                v.setFocus()
                v.selectAll()
                raise
        cfg = core.Settings(
            **values,
            area_method="IDW" if method.currentIndex() == 1 else "TIN",
            track_filter=track.isChecked() and mode == "line",
        )
        rings_cache[:] = [rings]
        ab_cache[:] = [ab, details]
        distinct_hashes = {
            p: core.sha_file(p) for p in dict.fromkeys(paths)
        }
        hashes[:] = [(p, distinct_hashes[p]) for p in paths]
        pr = calculate(
            paths,
            dates,
            datum,
            org,
            ss,
            cfg,
            mode,
            region[0] if region else [],
            region[1:],
            allow,
            inside,
            stage,
            approve,
            zone=zone,
            widths=planned_half,
            prepared=prepared,
        )
        if split_mode and pr.changes[0]["status"] == "blocked":
            from .clock_input import support_message

            counts = [
                row[0].metadata["sampling"]["n_used"] for row in pr.results
            ]
            reason = f"{ss[0].id}  " + support_message(*counts)
            pr.changes[0]["reason"] = reason
            QMessageBox.warning(
                d,
                bi("反復比較の対象を確認", "Check repeat selection"),
                reason,
            )
        pr.context.update(
            windows=period,
            imbalance_limits_pct=review.threshold.values(),
            survey_times=[m["surveys"][j] for _, (_, m, j) in datasets],
            inputs_sha256=[h for _, h in hashes],
            info=info,
            evidence=[m.get("evidence", "") for _, (_, m, j) in datasets],
            zone=zone,
            dates=dates,
            datum=datum,
            confirmed=[record for _, record in details],
            planned_width=bool(planned_half),
            plan_audit=(
                mode == "line"
                and stage != "preview"
                and point_report.isChecked()
            ),
            runs=[m["run_id"] for _, (_, m, j) in datasets],
        )
        previous = (
            index.currentText()
            if index.property("source") == line.currentData()
            else ""
        )
        index.blockSignals(True)
        try:
            index.clear()
            multi.clear()
            names = [sec.id for sec in ss]
            index.addItems(names)
            multi.addItems(names)
            if stage == "confirmed":
                review.line.blockSignals(True)
                review.line.addItems(names)
                review.line.blockSignals(False)
                tabs.setTabEnabled(review_tab, True)
                panel.line.blockSignals(True)
                panel.line.addItems(names)
                panel.line.blockSignals(False)
                tabs.setTabEnabled(lod_tab, True)
            index.setCurrentIndex(max(0, index.findText(previous)))
            index.setProperty("source", line.currentData())
        finally:
            index.blockSignals(False)
        if stage == "confirmed":
            review.line.setCurrentIndex(index.currentIndex())
            panel.line.setCurrentIndex(index.currentIndex())
            panel.controls.set_project(pr)
        flags["show_change_fill"].setText(
            bi("堆積・侵食（参考表示）", "Deposition/erosion (preview)")
            if stage == "preview"
            else _t("堆積・侵食")
        )
        for key in ("show_comparison", "show_target", "show_change_fill"):
            flags[key].setEnabled(stage != "single")
            flags[key].setChecked(
                key == "show_target"
                or stage == "confirmed"
                or (stage == "preview" and key == "show_comparison")
            )
        for btn, label in saves:
            btn.setEnabled(True)
            btn.setText(
                label.replace(_t("を保存"), _t("の参考図を保存"))
                if stage == "preview"
                else label
            )
        tabs.setCurrentIndex(1)
        cache[:] = [pr]
        draw(False)

    def render(fig):
        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=205)
        fig.clear()
        pix = QPixmap()
        pix.loadFromData(buf.getvalue())
        raster[:] = [pix]
        fit()

    def show_review(pr):
        i = index.currentIndex()
        data = ag.result(pr, i)
        if not data:
            reason = (pr.changes[i] or {}).get("reason") or bi(
                "共通区間がありません。", "No shared support."
            )
            review.metrics.hide()
            review.title.setText(reason)
            review.sampling.clear()
            review.current.setEnabled(False)
            review.all.setEnabled(
                any(
                    (ch or {}).get("status") == "computed"
                    for ch in pr.changes
                )
            )
            status.setText(reason)
            return
        review.populate(pr, i, data)
        render(report.chart(pr, i, data))
        a, b = report.times(pr, i)
        status.setText(
            index.currentText()
            + "   "
            + ag.caption(pr)
            + "\nA   "
            + a
            + "\nB   "
            + b
            + "   "
            + pr.context["zone"]
        )

    def show_lod(pr):
        refresh_lod.stop()
        i = index.currentIndex()
        try:
            spec = panel.controls.value()
        except minlod.LimitError:
            panel.clear()
            return
        if not spec:
            panel.clear(
                bi(
                    "閾値の指定方法を選んでください。通常の保存では閾値を適用しません。",
                    "Choose how to set a limit. Standard export is "
                    "currently unfiltered.",
                )
            )
            return
        ch = pr.changes[i]
        rows = minlod.section(ch, spec)
        if not rows:
            panel.clear(
                (ch or {}).get("reason")
                or bi("共通区間がありません。", "No shared support.")
            )
            return
        render(lod_report.section(pr, i, spec, rows))
        panel.populate(rows)
        status.setText(
            index.currentText()
            + "    "
            + lod_ui.caption(spec)
            + "\n"
            + bi(
                "保存時に comparison/minlod に出力します。",
                "Export adds a comparison/minlod folder.",
            )
        )

    def draw(save):
        if not cache:
            raise ValueError(_t("入力変更後は再計算してください。"))
        raster.clear()
        pic.clear()
        status.clear()
        pr = cache[0]
        if save and pr.context["stage"] == "confirmed":
            pr.context["minlod"] = panel.controls.value()
        if tabs.currentIndex() == lod_tab and not save:
            show_lod(pr)
            return
        if tabs.currentIndex() == review_tab and not save:
            show_review(pr)
            return
        pr.settings.bends = number(
            _t("折れ点数"), bends.text(), -1, 10000, True
        )
        pr.settings.validate()
        more = {}
        for k, w in fields.items():
            text = w.text().strip()
            if k.endswith("range"):
                if text:
                    more[k] = [
                        number(_t("軸範囲"), v, -1e6, 1e6)
                        for v in text.split(",")
                    ]
            elif k.endswith("tick"):
                if text:
                    more[k] = number(_t("目盛間隔"), text, 0.000001, 1e6)
            else:
                lo, hi = {
                    "dpi": (96, 450),
                    "width_in": (10, 16),
                    "height_in": (6, 12),
                }[k]
                more[k] = number(
                    w.accessibleName() or k, text, lo, hi, k == "dpi"
                )
        if (
            more["dpi"] ** 2 * more["width_in"] * more["height_in"]
            > 24000000
        ):
            raise ValueError(
                _t("画像は2400万画素以内。dpiか寸法を下げてください。")
            )
        pr.display = display.DisplaySettings(
            height_mode=height.currentText(),
            exaggeration=(
                None
                if scale.text().strip() == _t("自動")
                else number(_t("鉛直倍率"), scale.text(), 0.1, 100)
            ),
            **more,
            **{k: v.isChecked() for k, v in flags.items()},
        )
        both = pr.display.show_comparison and pr.display.show_target
        flags["show_change_fill"].setEnabled(
            both and pr.context["stage"] in ("preview", "confirmed")
        )
        if not both:
            pr.display.show_change_fill = False
        for btn, _ in saves:
            btn.setEnabled(
                pr.display.show_comparison or pr.display.show_target
            )
        if not (pr.display.show_comparison or pr.display.show_target):
            if save:
                raise ValueError(
                    _t("表示する日を選んでください。保存できません。")
                )
            status.setText(
                _t("表示する日を選んでください。保存できません。")
            )
            return
        i = index.currentIndex()
        a = pr.changes[i]
        pic.clear()
        status.setText(
            "\n".join(pr.context["info"])
            + "\n"
            + stagebox.currentText()
            + "　"
            + (
                a.get("reason")
                or _t(
                    "堆積 {0}\u3000侵食 {1} m²\u3000共通 {2}"
                    " m（{3}）\u3000差引 {4} m²"
                ).format(
                    format(a["deposition_area_m2"], ".6f"),
                    format(a["erosion_area_m2"], ".6f"),
                    format(a["covered_length_m"], ".3f"),
                    format(a["coverage_fraction"], ".1%"),
                    format(a["net_area_m2"], ".6f"),
                )
                if a
                else _t("単日")
            )
        )
        if pr.context["mode"] == "line":
            half = pr.results[-1][i].metadata["settings"]["band_half_m"]
            note = (
                bi("計画半幅", "Plan half-width")
                if pr.context.get("planned_width")
                else bi("半幅", "Half-width")
            )
            extra = [f"{note} ±{half:.4f} m"]
            for row in pr.results:
                q = row[i].metadata["sampling"]
                extra.append(
                    bi(
                        "{}　採用 {} 行（端外 {}）／除外 {} 行　支持 {:.1%}",
                        "{}  {} used ({} outside ends) / {} excluded  "
                        "{:.1%} supported",
                    ).format(
                        row[i].date,
                        q["n_used"],
                        q["bracket_rows"],
                        q["n_excluded"],
                        q["fraction"],
                    )
                )
                if q["n_used"]:
                    label = bi(
                        "横離隔RMS {:.3f} m　左 {}／軸上 {}／右 {}",
                        "Offset RMS {:.3f} m   Left {} / on {} / right {}",
                    ).format(
                        q["lateral_rms_m"],
                        q["left_count"],
                        q["on_axis_count"],
                        q["right_count"],
                    )
                    alert = ag.label(
                        ag.level(q["imbalance"], review.threshold.values())
                    )
                    if alert:
                        label += "　" + alert
                    extra.append(label)
            status.setText(status.text() + "\n" + "\n".join(extra))
        fig = figure(pr, i)
        render(fig)
        if a and not both:
            status.setText(
                status.text() + _t("\u3000積算欄は両日比較の結果を保持中")
            )
        if not np.any(pr.results[-1][i].valid_edges):
            status.setText(
                status.text()
                + _t(
                    "\u3000支持区間なし。測線位置・帯半幅・採用点を確認してください。"
                )
            )
        if save:
            if (
                L.polygon(f.selected(outer), f.selected(hole)) or []
            ) != rings_cache[0]:
                raise ValueError(
                    _t("外周・除外変更後は再計算してください。")
                )
            ids = (
                [i]
                if save == "current"
                else (
                    [multi.row(r) for r in multi.selectedItems()]
                    if save == "selected"
                    else list(range(len(pr.sections)))
                )
            )
            subset(pr, ids)
            if [
                lines.confirmed(f.selected(line)),
                get_details(f.selected(line)),
            ] != ab_cache:
                raise ValueError(_t("測線変更後は再計算してください。"))
            for p, h in dict(hashes).items():
                if core.sha_file(p) != h:
                    raise ValueError(_t("入力変更後は再計算してください。"))
            path = QFileDialog.getExistingDirectory(d, _t("断面の保存先"))
            if path:
                from . import outputs
                from .workflow import validate

                validate(path)
                preview = pr.context["stage"] == "preview"
                from qgis.PyQt.QtWidgets import QApplication

                QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
                receipt = {}
                try:
                    if preview:
                        dest = reference(pr, path, ids)
                    else:
                        dest = export(pr, path, ids, receipt=receipt)
                finally:
                    QApplication.restoreOverrideCursor()
                zip_note = (
                    sharing.finish(d, dest, receipt) if not preview else ""
                )
                figures = [
                    (
                        bi("測線", "Line") + f" {sec.id}   (XS{j + 1:03})",
                        _figure_stem(pr, j, sec),
                    )
                    for j, sec in subset(pr, ids)
                ]
                has_comparison = (
                    Path(dest) / "comparison" / "metrics.csv"
                ).is_file()
                outputs.saved(
                    d,
                    bi(
                        "暫定比較の参考図を保存しました",
                        "Preview plots saved",
                    )
                    if preview
                    else bi("断面図を保存しました", "Sections saved"),
                    dest,
                    figures,
                    warning=_t("高さ基準未確認・積算禁止")
                    if preview
                    else "",
                    summary=(
                        bi(
                            "比較統計と図を comparison フォルダに保存しました。",
                            "Statistics and charts saved in the comparison "
                            "folder.",
                        )
                        if has_comparison
                        else ""
                    )
                    + (
                        bi(
                            " 検出限界の図と表は comparison/minlod にあります。",
                            " Detection limits saved in comparison/minlod.",
                        )
                        if (
                            Path(dest)
                            / "comparison"
                            / "minlod"
                            / "sensitivity.csv"
                        ).is_file()
                        else ""
                    )
                    + zip_note,
                    comparison=has_comparison,
                )

    def swap():
        a, b = (
            target.findData(base.currentData()),
            base.findData(target.currentData()),
        )
        if min(a, b) >= 0:
            target.setCurrentIndex(a)
            base.setCurrentIndex(b)

    swapbtn = QPushButton(_t("比較元と先を入れ替え"))
    swapbtn.clicked.connect(swap)
    form.insertRow(3, swapbtn)

    busy = False

    def safe(fn):
        nonlocal busy
        if busy:
            return
        busy = True
        try:
            fn()
        except minlod.LimitError as e:
            QMessageBox.warning(
                d, bi("検出限界の設定を確認", "Check minLoD"), str(e)
            )
        except repeat.TimeInputError as e:
            QMessageBox.warning(
                d,
                bi(
                    "反復比較 ｜ 時刻の確認",
                    "Repeat comparison | Check times",
                ),
                str(e),
            )
        except Exception as e:
            support.warn(d, e)
        finally:
            busy = False

    from . import plan_demo
    from qgis.core import QgsProject

    hint = QLabel()
    hint.setObjectName("comparisonHint")
    hint.setWordWrap(True)
    form.insertRow(4, hint)
    add = QPushButton(
        bi(
            "計画デモの補正済み測点を追加（2日分）",
            "Add corrected points for both demo days",
        )
    )
    add.setObjectName("addPlanPair")
    form.insertRow(5, add)
    add.hide()
    windows = Windows()
    windows.hide()
    form.insertRow(6, windows)
    demo_present = None

    def repeat_sections(*_):
        previous = windows.line.currentText()
        windows.line.clear()
        if stagebox.currentIndex() == 3 and line.currentData():
            try:
                names = sorted(
                    (uid for uid, _ in lines.confirmed(f.selected(line))),
                    key=natural,
                )
            except (ValueError, RuntimeError, KeyError):
                return  # The full validation message is provided by read().
            windows.line.addItems(names)
            windows.line.setCurrentIndex(
                max(0, windows.line.findText(previous))
            )

    def date_first(box):
        # Keep dates distinguishable when a long datum would hide the day.
        for i in range(1, box.count()):
            layer = QgsProject.instance().mapLayer(box.itemData(i))
            if L.role(layer) != "point":
                continue
            date = str(layer.customProperty("bathyassist/date", "") or "")
            full = box.itemText(i)
            if date and not full.startswith(date):
                box.setItemText(i, date + "  " + full)
            box.setItemData(i, full, Qt.ItemDataRole.ToolTipRole)
        box.setToolTip(box.currentText())

    date_first(base)
    date_first(target)

    def refill(box, kind, preferred):
        choices = f.combo(kind)
        box.clear()
        for i in range(choices.count()):
            box.addItem(choices.itemText(i), choices.itemData(i))
        box.setCurrentIndex(max(0, box.findData(preferred)))
        date_first(box)

    def comparison_hint(*_):
        nonlocal demo_present
        base.setToolTip(base.currentText())
        target.setToolTip(target.currentText())
        if stagebox.currentIndex() == 3:
            hint.setText(
                bi(
                    "同じ日の補正済み測点を選び、記録時刻で先の区間 A と後の区間 B を指定します。"
                    "両端を含みます。往復の方向は軌跡で確認してください。",
                    "Choose a corrected day. Enter local times for A then "
                    "B, inclusive. "
                    "Check travel directions on the track.",
                )
            )
            hint.show()
            add.hide()
            return
        comparing = stagebox.currentIndex() > 0
        show = False
        message = ""
        swapbtn.setEnabled(
            comparing
            and bool(base.currentData())
            and bool(target.currentData())
        )
        if comparing:
            if demo_present is None:
                demo_present = plan_demo.demo_available()
            demo_ids = {
                v.id()
                for v in QgsProject.instance().mapLayers().values()
                if L.role(v) == "point"
                and v.customProperty("bathyassist/datum", "")
                == plan_demo.DEMO_DATUM
            }
            show = demo_present and len(demo_ids) < 2
            if show:
                message = bi(
                    "生測深点は比較できません。人工デモ用に仮想水面100 mで補正した2日分を"
                    "別に作成できます。生測深点と確定測線は変更しません。",
                    "Comparison needs corrected data. Add two demo surveys "
                    "with a synthetic water elevation of "
                    "100 m. Raw layers and fixed lines stay unchanged.",
                )
            elif base.count() < 3:
                message = bi(
                    "比較には補正済み測点が2回分必要です。02で水位補正するか、"
                    "01で補正済みの結果を登録してください。生測深点は単日の測線直接専用です。",
                    "Comparison needs two corrected surveys. Correct water "
                    "levels in 02 or register results in 01. Raw points are "
                    "for direct single-day profiles only.",
                )
            elif demo_ids and (
                demo_present
                or base.currentData() in demo_ids
                or target.currentData() in demo_ids
            ):
                message = bi(
                    "人工デモは両日とも SYNTH-100 を選び、方式を「測線直接」に。"
                    "水面は100 mで一定です。同じ地形でも測深位置により差が出ます。",
                    "For the demo select SYNTH-100 on both dates and direct "
                    "profiles. The bed is unchanged and water is fixed at "
                    "100 m. Sampling position can create apparent change.",
                )
            else:
                message = bi(
                    "比較元・比較先は補正済み測点のみ。生測深点は単日の測線直接専用です。",
                    "Both dates require corrected points. Raw points "
                    "are for direct single-day profiles only.",
                )
            if (
                base.currentData()
                and base.currentData() == target.currentData()
            ):
                message = bi(
                    "同じ測点レイヤです。異なる2回を選んでください。",
                    "Same layer. Select two different surveys.",
                )
        add.setVisible(show)
        hint.setText(message)
        hint.setVisible(bool(message))

    def switch_stage(i):
        sharing.stage(i)
        split_mode = i == 3
        base.setEnabled(i in (1, 2))
        base.setVisible(not split_mode)
        form.labelForField(base).setVisible(not split_mode)
        form.labelForField(target).setText(
            bi("補正済み測点", "Corrected points")
            if split_mode
            else _t("比較先・単日対象")
        )
        swapbtn.setVisible(not split_mode)
        windows.setVisible(split_mode)
        if split_mode:
            method.setCurrentIndex(2)
        method.setEnabled(not split_mode)
        repeat_sections()
        previous = target.currentData()
        refill(target, "point" if i else "point raw", previous)
        comparison_hint()

    def add_demo():
        folder = QFileDialog.getExistingDirectory(
            d,
            bi(
                "人工デモの保存先（新規フォルダを作成）",
                "Destination for a new demo folder",
            ),
        )
        if not folder:
            return
        early, late = plan_demo.add_pair(folder)
        refill(base, "point", early.id())
        refill(target, "point", late.id())
        method.setCurrentIndex(2)
        comparison_hint()

    add.clicked.connect(lambda *_: safe(add_demo))
    base.currentIndexChanged.connect(comparison_hint)
    target.currentIndexChanged.connect(comparison_hint)
    stagebox.currentIndexChanged.connect(switch_stage)
    line.currentIndexChanged.connect(repeat_sections)
    base.setEnabled(False)
    comparison_hint()

    for w in [
        stagebox,
        target,
        base,
        line,
        outer,
        hole,
        method,
        origin,
        track,
        use_plan,
        point_report,
        windows.line,
        *windows.fields,
        *params.values(),
    ]:
        signal = (
            w.currentIndexChanged
            if isinstance(w, QComboBox)
            else w.toggled
            if isinstance(w, QCheckBox)
            else w.textChanged
        )
        signal.connect(clear_results)
    calc.clicked.connect(lambda *_: safe(read))
    for group, label, fn in [
        (view, _t("表示を更新（再計算なし）"), lambda: draw(False)),
    ]:
        button = QPushButton(label)
        button.clicked.connect(lambda _, cb=fn: safe(cb))
        group.addRow(button)
    saves = []
    for label, scope in [
        (_t("現在の測線を保存"), "current"),
        (_t("選択測線を保存"), "selected"),
        (_t("全測線を保存"), "all"),
    ]:
        btn = QPushButton(label)
        btn.clicked.connect(lambda _, k=scope: safe(lambda: draw(k)))
        view.addRow(btn)
        saves.append((btn, label))

    def redraw(*args):
        if (
            cache
            and index.currentIndex() >= 0
            and tabs.currentIndex() in (1, review_tab, lod_tab)
        ):
            safe(lambda: draw(False))

    for check in flags.values():
        check.toggled.connect(redraw)

    def save_review(scope):
        if not (
            flags["show_target"].isChecked()
            or flags["show_comparison"].isChecked()
        ):
            raise ValueError(
                bi(
                    "「表示・保存」で表示する日を選んでください。",
                    "Enable a survey in the Display tab.",
                )
            )
        try:
            draw(scope)
        finally:
            if cache:
                draw(False)

    def alerts_changed():
        if cache:
            pr = cache[0]
            pr.context["imbalance_limits_pct"] = review.threshold.values()
            i = index.currentIndex()
            data = ag.result(pr, i)
            if data is not None:
                review.sample(pr, i, data)

    def changed_lod():
        if cache and tabs.currentIndex() == lod_tab:
            panel.clear()
            status.clear()
            raster.clear()
            pic.clear()
            refresh_lod.start(230)

    refresh_lod.timeout.connect(
        lambda: redraw() if tabs.currentIndex() == lod_tab else None
    )
    panel.controls.changed.connect(changed_lod)
    panel.current.clicked.connect(
        lambda *_: safe(lambda: save_review("current"))
    )
    panel.all.clicked.connect(lambda *_: safe(lambda: save_review("all")))
    panel.line.currentIndexChanged.connect(index.setCurrentIndex)
    index.currentIndexChanged.connect(panel.line.setCurrentIndex)
    review.threshold.changed.connect(alerts_changed)
    review.current.clicked.connect(
        lambda *_: safe(lambda: save_review("current"))
    )
    review.all.clicked.connect(lambda *_: safe(lambda: save_review("all")))
    review.line.currentIndexChanged.connect(index.setCurrentIndex)
    index.currentIndexChanged.connect(review.line.setCurrentIndex)
    index.currentIndexChanged.connect(redraw)
    height.currentIndexChanged.connect(redraw)
    for w in [scale, bends, *fields.values()]:
        w.editingFinished.connect(redraw)
    tabs.currentChanged.connect(redraw)
    bounds = d.screen().availableGeometry()
    d.resize(
        min(1120, int(0.95 * bounds.width())),
        min(790, int(0.91 * bounds.height())),
    )
    d.exec()
