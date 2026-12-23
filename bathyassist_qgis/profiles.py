"""Fixed-section analysis using the desktop engine and its plotting code."""

from .i18n import tr as _t, bi
import re
import datetime
import json
import csv
import math
import tempfile
import uuid
from pathlib import Path
from dataclasses import asdict
from types import SimpleNamespace
import numpy as np
from .engine import core, tracks, policy, display, plots


def natural(s):
    return [
        int(v) if v.isdigit() else v.casefold() for v in re.split(r"(\d+)", s)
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
    return [[float(x[i]), float(x[j])] for i, j in runs if x[j] - x[i] > 1e-8]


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
):
    from .engine.correction19 import parse_timezone
    cfg.validate()
    if (
        any(sec.length / cfg.bin_m > 100000 for sec in sections)
        or sum(
            sec.length / min(cfg.output_step_m, cfg.bin_m) for sec in sections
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
            s = core.load_survey(path, mode, tz=parse_timezone(zone)[0])
            s.allow_zero = allow
            s.datum = datum
            s.date = date
            s.name = date
            surveys.append(s)
            analysis = (
                tracks.analyze_tracks(s, sections, origin, cfg, outer, holes)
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
                        cfg,
                        [],
                        outer,
                        holes,
                        track_context=ctx,
                    )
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
                utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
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
        display=display.DisplaySettings(show_change_fill=stage == "confirmed"),
        context=dict(
            region=region,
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
                0.306,
                (
                    bi(
                        "暫定比較 ／ 基準差による見かけの変動を含む可能性あり ／ 積算不可",
                        "Preview. Datum offsets may mimic change. No areas.",
                    )
                    if cfg.show_change_fill and b and cfg.show_comparison
                    else _t("暫定比較 ／ 高さ基準未確認 ／ 正式な断面積算定不可")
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
    key = f"XS{i+1:03}"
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
                fig.savefig(out / (name + "." + ext), dpi=project.display.dpi)
            fig.clear()
        data = dict(
            stage="preview",
            reason=_t("高さ基準未確認・積算禁止"),
            runs=project.context.get("runs"),
            dates=project.context.get("dates"),
            sections=records,
            display=asdict(project.display),
            bends=project.settings.bends,
            utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        )
        (out / "preview_manifest.json").write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding="utf8"
        )
        out.rename(dest)
    return dest


def export(project, folder, ids=None):
    if project.context.get("stage") == "preview":
        raise ValueError(_t("暫定比較は画面表示専用です。"))
    dest = Path(folder) / (
        "sections_" + _t("断面図") + "_" + uuid.uuid4().hex[:10]
    )
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        out = Path(tmp) / "result"
        out.mkdir()
        audit = dict(
            version="0.15.3",
            context=project.context,
            origin=project.origin,
            outer=project.outer,
            holes=project.holes,
            settings=asdict(project.settings),
            display=asdict(project.display),
            sections=[],
        )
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
                segs, info = core.simplify_profile(p, project.settings.bends)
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
                    with (out / f"{name}_{j+1}_{suffix}.csv").open(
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
                    zip(p.s, p.z, [*p.valid_edges, None]),
                )
                table(
                    "display",
                    ["segment", "s_m", "z_m"],
                    ((k, x, y) for k, seg in enumerate(segs) for x, y in seg),
                )
                bins = p.metadata.get("bins", [])
                if bins:
                    table("bins", list(bins[0]), (r.values() for r in bins))
            ch = project.changes[i]
            if ch and ch.get("status") == "computed":
                with (out / (name + "_change.csv")).open(
                    "w", encoding="utf-8-sig", newline=""
                ) as fp:
                    writer = csv.writer(fp)
                    writer.writerow(
                        ["s_m", "after_minus_before_m", "common_to_next"]
                    )
                    writer.writerows(
                        clean(
                            list(
                                zip(
                                    ch["s_m"],
                                    ch["delta_z_m"],
                                    [*ch["valid_intervals"], None],
                                )
                            )
                        )
                    )
            fig = figure(project, i)
            for ext in ("png", "pdf"):
                fig.savefig(out / (name + "." + ext), dpi=project.display.dpi)
            fig.clear()
        (out / "analysis.json").write_text(
            json.dumps(
                clean(audit), ensure_ascii=False, indent=2, allow_nan=False
            ),
            encoding="utf8",
        )
        out.rename(dest)
    return dest


def dialog(plugin):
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

    def tab(name):
        from qgis.PyQt.QtWidgets import QScrollArea

        w = QWidget()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(w)
        scroll.setMinimumWidth(390)
        tabs.addTab(scroll, name)
        return QFormLayout(w)

    form = tab(_t("入力・解析"))
    view = tab(_t("表示・保存"))
    stagebox = QComboBox()
    stagebox.addItems(
        [_t("単日"), _t("暫定比較（参考図のみ）"), _t("確定比較")]
    )
    form.addRow(_t("解析区分"), stagebox)
    stagebox.setObjectName("stage")
    target = f.combo("point raw")
    base = f.combo("point")
    line = f.combo("line")
    outer = f.combo("polygon")
    hole = f.combo("polygon")
    base.setObjectName("base")
    base.setEnabled(False)
    stagebox.currentIndexChanged.connect(lambda i: base.setEnabled(i > 0))
    line.setObjectName("lines")
    outer.setObjectName("outer")
    target.setObjectName("target")
    method = QComboBox()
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
    track = QCheckBox(_t("直接方式で軌跡選別"))
    form.addRow(track)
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
        "comparison target change_fill points iqr calc simple water shared"
        .split(),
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
    multi.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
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
    raster = []

    def fit():
        if not raster:
            return
        src = raster[0]
        ratio = pic.devicePixelRatioF()
        size = scroll.viewport().size()
        scale = (
            min(
                (size.width() - 5) / src.width(),
                (size.height() - 5) / src.height(),
            )
            if not zoom.currentIndex()
            else [1, 1, 1.5, 2][zoom.currentIndex()] / ratio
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
    status = QLabel()
    status.setWordWrap(True)
    side.addWidget(status)
    cache = []
    ab_cache = []
    rings_cache = []
    hashes = []

    def read():
        from .datum import check

        cache.clear()
        raster.clear()
        pic.clear()
        status.clear()
        stage = ["single", "preview", "confirmed"][stagebox.currentIndex()]
        if not target.currentData():
            raise ValueError(_t("比較先・単日対象を選択してください。"))
        if stage != "single" and not base.currentData():
            raise ValueError(_t("比較元を指定してください。"))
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
                        dict(m, datum="", method="line", surveys=[m["info"]]),
                        0,
                    ),
                )
            ]
        else:
            datasets = [
                L.source(f.selected(b))
                for b in ((base, target) if stage != "single" else (target,))
            ]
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
        ab_cache[:] = [ab]
        hashes[:] = [(p, core.sha_file(p)) for p in paths]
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
        )
        pr.context.update(
            survey_times=[m["surveys"][j] for _, (_, m, j) in datasets],
            inputs_sha256=[h for _, h in hashes],
            info=info,
            evidence=[m.get("evidence", "") for _, (_, m, j) in datasets],
            zone=zone,
            dates=dates,
            datum=datum,
            confirmed=[
                json.loads(r["details"] or "{}") for r in layer.getFeatures()
            ],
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
            index.setCurrentIndex(max(0, index.findText(previous)))
            index.setProperty("source", line.currentData())
        finally:
            index.blockSignals(False)
        flags["show_change_fill"].setText(
            bi("堆積・侵食（参考表示）", "Deposition/erosion (preview)")
            if stage == "preview" else _t("堆積・侵食")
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

    def draw(save):
        if not cache:
            raise ValueError(_t("入力変更後は再計算してください。"))
        raster.clear()
        pic.clear()
        status.clear()
        pr = cache[0]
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
        if more["dpi"] ** 2 * more["width_in"] * more["height_in"] > 24000000:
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
            status.setText(_t("表示する日を選んでください。保存できません。"))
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
                    format(a["deposition_area_m2"], ".4f"),
                    format(a["erosion_area_m2"], ".4f"),
                    format(a["covered_length_m"], ".2f"),
                    format(a["coverage_fraction"], ".1%"),
                    format(a["net_area_m2"], ".4f"),
                )
                if a
                else _t("単日")
            )
        )
        fig = figure(pr, i)
        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=205)
        fig.clear()
        pix = QPixmap()
        pix.loadFromData(buf.getvalue())
        raster[:] = [pix]
        fit()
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
                raise ValueError(_t("外周・除外変更後は再計算してください。"))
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
            if lines.confirmed(f.selected(line)) != ab_cache[0]:
                raise ValueError(_t("測線変更後は再計算してください。"))
            for p, h in hashes:
                if core.sha_file(p) != h:
                    raise ValueError(_t("入力変更後は再計算してください。"))
            path = QFileDialog.getExistingDirectory(d, _t("断面の保存先"))
            if path:
                from . import outputs
                from .workflow import validate

                validate(path)
                preview = pr.context["stage"] == "preview"
                dest = (reference if preview else export)(pr, path, ids)
                figures = [
                    (
                        bi("測線", "Line") + f" {sec.id}   (XS{j+1:03})",
                        _figure_stem(pr, j, sec),
                    )
                    for j, sec in subset(pr, ids)
                ]
                outputs.saved(
                    d,
                    bi("暫定比較の参考図を保存しました", "Preview plots saved")
                    if preview else bi("断面図を保存しました", "Sections saved"),
                    dest, figures,
                    warning=_t("高さ基準未確認・積算禁止") if preview else "",
                )

    def swap():
        a, b = target.findData(base.currentData()), base.findData(
            target.currentData()
        )
        if min(a, b) >= 0:
            target.setCurrentIndex(a)
            base.setCurrentIndex(b)

    swapbtn = QPushButton(_t("比較元と先を入れ替え"))
    swapbtn.clicked.connect(swap)
    form.insertRow(3, swapbtn)

    def safe(fn):
        try:
            fn()
        except Exception as e:
            support.warn(d, e)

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
        *params.values(),
    ]:
        signal = (
            w.currentIndexChanged
            if isinstance(w, QComboBox)
            else w.toggled if isinstance(w, QCheckBox) else w.textChanged
        )
        signal.connect(
            lambda *_: (
                cache.clear(),
                raster.clear(),
                pic.clear(),
                status.clear(),
            )
        )
    for group, label, fn in [
        (form, _t("計算"), read),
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
        if cache and index.currentIndex() >= 0 and tabs.currentIndex() == 1:
            safe(lambda: draw(False))

    for check in flags.values():
        check.toggled.connect(redraw)
    index.currentIndexChanged.connect(redraw)
    height.currentIndexChanged.connect(redraw)
    for w in [scale, bends, *fields.values()]:
        w.editingFinished.connect(redraw)
    tabs.currentChanged.connect(redraw)
    bounds = d.screen().availableGeometry()
    d.resize(
        min(1120, int(0.95 * bounds.width())),
        min(740, int(0.91 * bounds.height())),
    )
    d.exec()
