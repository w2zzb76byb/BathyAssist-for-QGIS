from ..i18n import tr as _t, LANGUAGE, bi
from .display import calibrate, HEIGHT_MODES
import numpy as np
from matplotlib.figure import Figure
from matplotlib import font_manager, rcParams, rc_context
from threading import RLock
from functools import wraps
from .core import connected_runs, simplify_profile
from .display import (
    apply_axes,
    fixed_limits,
    water_value,
    clipping_note,
    scale_label,
)

_plot_lock = RLock()


def configure_fonts():
    available = {f.name for f in font_manager.fontManager.ttflist}
    for family in [
        "Yu Gothic",
        "Meiryo",
        "Noto Sans CJK JP",
        "IPAexGothic",
        "MS Gothic",
        "Hiragino Sans",
        "Hiragino Kaku Gothic ProN",
        "Osaka",
        "DejaVu Sans",
    ]:
        if family in available:
            rcParams["font.family"] = family
            break
    rcParams.update(
        {
            "axes.unicode_minus": False,
            "font.size": 10,
            "pdf.fonttype": 42,
            "axes.spines.top": False,
            "axes.spines.right": False,
        }
    )


def local_style(fn):
    @wraps(fn)
    def draw(*args, **kwargs):
        with _plot_lock, rc_context():
            configure_fonts()
            return fn(*args, **kwargs)

    return draw


@local_style
def section_figure(project, p, other=None):
    cfg = project.display
    fig = Figure(figsize=(cfg.width_in, cfg.height_in))
    ax = fig.add_subplot()
    fig.subplots_adjust(left=0.098, right=0.966, top=0.66, bottom=0.336)
    if not cfg.show_comparison:
        other = None
    mismatch = (
        other is not None
        and cfg.height_mode != HEIGHT_MODES[0]
        and (
            p.metadata.get("reference_m") is None
            or p.metadata.get("reference_m")
            != other.metadata.get("reference_m")
        )
    )
    if mismatch:
        other = None
        fig.text(
            0.1, 0.02, _t("比較保留：共通の参照水面を確認できません。")
        )
    fig.comparison_date = other.date if other else None
    current_text = getattr(p, "time_caption", p.date)
    before_text = (
        getattr(other, "time_caption", other.date) if other else ""
    )
    detailed = len(current_text) > 10 or len(before_text) > 10
    if cfg.show_points and np.isfinite(p.raw_z).any():
        ax.scatter(
            p.raw_s,
            p.raw_z,
            s=9,
            color="#9caeb8",
            alpha=0.45,
            label=current_text + _t(" 近傍実測値（投影）"),
        )
    bins = [
        r
        for r in p.metadata.get("bins", [])
        if r["n_unique"] >= 2 and 0 <= r["s_m"] <= p.section.length
    ]
    bins = [r for r in bins if r["q75_m"] > r["q25_m"]]
    if bins and cfg.show_iqr:
        lower = np.array([r["q25_m"] for r in bins])
        upper = np.array([r["q75_m"] for r in bins])
        ax.errorbar(
            [r["s_m"] for r in bins],
            lower,
            yerr=[np.zeros(len(bins)), upper - lower],
            fmt="none",
            ecolor="#b97b15",
            capsize=2,
            zorder=4,
            label=current_text + " Q1–Q3",
        )
    runs = list(connected_runs(p))
    simp, info = simplify_profile(p, project.settings.bends)
    merged = (
        cfg.show_simple
        and cfg.show_calc
        and len(simp) == len(runs)
        and all(
            np.array_equal(seg, np.c_[p.s[r], p.z[r]])
            for seg, r in zip(simp, runs)
        )
    )
    if cfg.show_calc:
        for j, r in enumerate(runs):
            label = (
                (_t("比較先 ") if other else "")
                + (_t("河床断面（全節点）") if merged else _t("計算用断面"))
                + " "
                + current_text
            )
            ax.plot(
                p.s[r],
                p.z[r],
                color="#173f69",
                marker="." if len(r) == 1 else None,
                label=label if j == 0 else None,
            )
    if cfg.show_simple and not merged:
        for j, seg in enumerate(simp):
            ax.plot(
                seg[:, 0],
                seg[:, 1],
                "-o",
                color="#218784",
                lw=1.2,
                ms=3,
                label=(
                    (_t("比較先 ") if other else "")
                    + _t("表示用折れ線 ")
                    + current_text
                    if j == 0
                    else None
                ),
            )
    if other:
        for r in connected_runs(other) if cfg.show_change_fill else ():
            for u in connected_runs(p):
                lo = max(other.s[r[0]], p.s[u[0]])
                hi = min(other.s[r[-1]], p.s[u[-1]])
                if hi <= lo:
                    continue
                x = np.union1d(other.s[r], p.s[u])
                x = x[(x >= lo) & (x <= hi)]
                a = np.interp(x, other.s[r], other.z[r])
                b = np.interp(x, p.s[u], p.z[u])
                for mask, color in ((b > a, "red"), (b < a, "blue")):
                    if mask.any():
                        ax.fill_between(
                            x,
                            a,
                            b,
                            where=mask,
                            interpolate=True,
                            color=color,
                            alpha=0.25,
                            label=(
                                _t("堆積（河床上昇）")
                                if color == "red"
                                else _t("侵食（河床低下）")
                            ),
                        )
        if cfg.show_points and np.isfinite(other.raw_z).any():
            ax.scatter(
                other.raw_s,
                other.raw_z,
                s=8,
                color="#b76c42",
                alpha=0.38,
                label=before_text + _t(" 近傍実測値（投影）"),
            )
        prior = [
            r
            for r in other.metadata.get("bins", [])
            if r["n_unique"] >= 2
            and 0 <= r["s_m"] <= other.section.length
            and r["q75_m"] > r["q25_m"]
        ]
        if cfg.show_iqr and prior:
            ax.vlines(
                [r["s_m"] for r in prior],
                [r["q25_m"] for r in prior],
                [r["q75_m"] for r in prior],
                color="#855d91",
                lw=1.2,
                label=before_text + " Q1–Q3",
            )
        rr = list(connected_runs(other))
        ss, _ = simplify_profile(other, project.settings.bends)
        same = (
            cfg.show_simple
            and cfg.show_calc
            and len(ss) == len(rr)
            and all(
                np.array_equal(seg, np.c_[other.s[r], other.z[r]])
                for seg, r in zip(ss, rr)
            )
        )
        if cfg.show_calc:
            for j, r in enumerate(rr):
                ax.plot(
                    other.s[r],
                    other.z[r],
                    "--",
                    color="#a25626",
                    label=(
                        _t("比較元 ")
                        + before_text
                        + (_t(" 全節点") if same else _t(" 計算"))
                        if not j
                        else None
                    ),
                )
        if cfg.show_simple and not same:
            for j, seg in enumerate(ss):
                ax.plot(
                    seg[:, 0],
                    seg[:, 1],
                    "--o",
                    ms=3,
                    color="#914a82",
                    label=(
                        _t("比較元 ") + before_text + _t(" 折れ線")
                        if not j
                        else None
                    ),
                )
    manual = [
        r
        for r in project.manual
        if r["section_id"] == p.section.id
        and r["date"] == p.date
        and r["datum"] == p.datum
        and p.kind == "bed"
    ]
    if manual:
        ax.scatter(
            [r["s_m"] for r in manual],
            [r["bed_elevation_m"] for r in manual],
            marker="x",
            s=40,
            color="#a52d40",
            label=_t("手測り断面"),
        )
    short = (
        p.section.id if len(p.section.id) <= 22 else p.section.id[:18] + "…"
    )
    title = (
        _t("{0}\u3000{1} → {2}\u3000比較断面").format(
            short, "A  " + before_text, "B  " + current_text
        )
        if other
        else _t("{0}\u3000{1}\u3000単日断面").format(short, current_text)
    )
    fig.text(
        0.10,
        0.94,
        title,
        fontsize=11 if detailed else 16,
        fontweight="bold",
        color="#173f69",
    )
    label = (
        _t("河床標高 (m) ") + p.datum
        if p.kind == "bed"
        else (
            _t("基準水面からの相対高さ (m)")
            if p.kind == "corrected_relative"
            else _t("各測定時の水面からの相対高さ (m)")
        )
    )
    from .display import height_axis

    axis_title = height_axis(
        p.kind, p.metadata.get("reference_m"), cfg.height_mode
    )[2]
    fig.text(
        0.10,
        0.88,
        axis_title
        + ("　" if LANGUAGE == "ja" else "  ")
        + (
            (p.datum[:19] + "…" if len(p.datum or "") > 20 else p.datum)
            or _t("高さ基準名未確認")
        ),
        fontsize=11,
    )
    if cfg.show_water and water_value(p) is not None:
        ax.axhline(
            water_value(p),
            color="#488fb0",
            ls="--",
            lw=0.9,
            label=(
                _t("基準水面")
                if p.kind != "relative"
                else _t("相対高さ0（各測定時の水面）")
            ),
        )
    ax.set_ylabel(label)
    ax.set_xlabel(_t("基準測線の始点からの距離 (m)"))
    ax.grid(alpha=0.18)
    xl, yl = fixed_limits(project, p, other)
    notes = apply_axes(ax, cfg, xl, yl)
    clip = clipping_note(ax, xl, yl)
    if ax.get_legend_handles_labels()[0]:
        handles, labels = ax.get_legend_handles_labels()

        def compact(txt):
            if other and before_text != current_text:
                # Keep dates in the title, shorten timestamps in the legend.
                return txt.replace(before_text, "A").replace(
                    current_text, "B"
                )
            return (
                txt.replace(current_text, "").strip() if not other else txt
            )

        entries = dict(zip((compact(x) for x in labels), handles))
        fig.legend(
            entries.values(),
            entries.keys(),
            loc="upper left",
            bbox_to_anchor=(0.09, 0.816),
            fontsize=8.65 if cfg.width_in >= 10 else 7.4,
            columnspacing=1.4,
            labelspacing=0.32,
            handlelength=2.1,
            ncol=3,
            frameon=False,
        )
    scale_label(
        fig,
        ax,
        cfg,
        0.10,
        0.835,
        (
            _t(" ／ 共通軸（同じ高さ種別・基準名）")
            if cfg.shared_axes
            else _t(" ／ 個別軸")
        )
        + (_t(" ／ 範囲手動") if cfg.x_range or cfg.y_range else ""),
    )
    if xl[1] > p.section.length + 1e-6:
        ax.axvline(p.section.length, color="#a6adb2", ls=":", lw=0.9)
    if project.downstream:
        ax.annotate(
            _t("左岸側"),
            xy=(0, 0),
            xycoords=("data", "axes fraction"),
            xytext=(0, -26),
            textcoords="offset points",
            ha="left",
            fontsize=8,
        )
        ax.annotate(
            _t("右岸側"),
            xy=(p.section.length, 0),
            xycoords=("data", "axes fraction"),
            xytext=(0, -26),
            textcoords="offset points",
            ha="right",
            fontsize=8,
        )
    angle_label = (
        _t("下流を見て左岸 → 右岸")
        if project.downstream
        else bi(
            "始点 → 終点（流下方向は未指定）",
            "Start to end (downstream direction unspecified)",
        )
    )
    lines = [
        _t("{0} ／ 端点は指定区間の端。河岸とは限りません。").format(
            angle_label
        ),
        _t(
            "{0} 折れ点数：指定 {1} ／ 実際 {2}\u3000表示の最大ずれ {3} cm"
        ).format(
            current_text,
            (
                project.settings.bends
                if project.settings.bends >= 0
                else _t("全節点")
            ),
            info["actual_bends"],
            format(info["max_vertical_error_m"] * 100, ".1f"),
        ),
        _t(
            "出力間隔 {0} cm。測定精度の保証ではありません。"
            "堆砂計算は簡略化前の断面を使用。"
        ).format(format(project.settings.output_step_m * 100, "g")),
    ]
    if other:
        _, other_info = simplify_profile(other, project.settings.bends)
        lines.append(
            _t("{0} 折れ点数：実際 {1}\u3000表示の最大ずれ {2} cm").format(
                before_text,
                other_info["actual_bends"],
                format(other_info["max_vertical_error_m"] * 100, ".1f"),
            )
        )
    if cfg.show_iqr and (bins or (other and prior)):
        lines.append(
            _t(
                "四分位区間：測線の片側幅 {0} m・区間 {1} m。"
                "座標別中央値2地点以上の分布（測量精度・信頼区間を表さない）。"
            ).format(
                format(
                    p.metadata.get("settings", {}).get(
                        "band_half_m", project.settings.band_half_m
                    ),
                    "g",
                ),
                format(project.settings.bin_m, "g"),
            )
        )
    if other and cfg.show_change_fill:
        lines.append(
            _t(
                "色面は両日共通の連続支持区間での全節点の高低差（閾値なし）。"
            )
        )
    if not cfg.show_calc and not cfg.show_simple:
        lines.append(_t("選択日の河床線は非表示。"))
    if len(simp) > 1:
        lines.append(
            _t(
                "欠測区間は接続していません。折れ点数は各連続区間内の合計です。"
            )
        )
    if p.metadata.get("track"):
        tr = p.metadata["track"]
        lines.append(
            _t(
                "軌跡選別：支持区間 {0} m（{1}%）／候補間差警告 {2}"
                " 件／IQR警告 {3} 件"
            ).format(
                format(tr["coverage_m"], ".2f"),
                format(tr["coverage_fraction"] * 100, ".1f"),
                len(tr["pass_conflicts"]),
                len(tr["high_iqr_bins"]),
            )
        )
        if tr["coverage_m"] == 0:
            ax.text(
                0.5,
                0.55,
                _t(
                    "固定断面を描ける連続区間なし（採用 {0} 行／支持長 0 m）"
                ).format(len(p.raw_rows)),
                transform=ax.transAxes,
                ha="center",
                va="center",
                fontsize=10,
                bbox=dict(facecolor="white", alpha=0.9, edgecolor="none"),
            )
        if tr["comparison_blocked"]:
            lines.append(
                _t("堆砂比較保留：詳細は品質と処理情報を確認してください。")
            )
    if p.metadata.get("support_region_id"):
        lines.append(_t("観測支持区間を採用。河岸・全河道を示しません。"))
    elif p.metadata.get("mode") == "area" and not project.outer:
        lines.append(_t("河道領域が未指定のため、面補間の結果は暫定です。"))
    if clip or notes:
        lines.append(
            (" ／ " if LANGUAGE == "ja" else " / ").join(
                ([clip] if clip else []) + notes
            )
        )
    for i, line in enumerate(lines):
        step = min(0.0265, 0.169 / max(1, len(lines) - 1))
        fig.text(
            0.10,
            0.211 - i * step,
            line,
            fontsize=min(9.15, step * cfg.height_in * 56),
            color="#374f62",
        )
    calibrate(ax, p.kind, p.metadata.get("reference_m"), cfg)
    if p.metadata.get("reference_m") is not None:
        fig.text(
            0.78,
            0.88,
            _t("CSV基準水面 {0} m").format(
                format(p.metadata["reference_m"], "g")
            ),
            fontsize=8,
        )
    return fig


@local_style
def track_figure(project, index, section, analysis, sensitivity):
    """Accepted vs rejected samples in projected station/offset space."""
    from ..i18n import bi

    fig = Figure(figsize=(9, 5), constrained_layout=True)
    upper, lower = fig.subplots(2, 1)
    k = analysis["section_ids"].index(section.id)
    selected = analysis["assignment"] == k
    for ok, color, label in [
        (False, "#b76244", bi("除外", "Rejected")),
        (True, "#146783", bi("採用", "Accepted")),
    ]:
        pick = selected & (analysis["accepted"] == ok)
        upper.scatter(
            analysis["s"][pick, k],
            analysis["off"][pick, k],
            color=color,
            label=label,
            s=6,
        )
    upper.set_title(str(section.id), parse_math=False)
    upper.legend()
    upper.set_xlabel(bi("測線距離 (m)", "Station (m)"))
    upper.set_ylabel(bi("横ずれ (m)", "Offset (m)"))
    lower.plot(
        [r["band_half_m"] for r in sensitivity],
        [r["coverage_m"] for r in sensitivity],
        "o-",
        color="#146783",
    )
    lower.set_xlabel(bi("抽出半幅 (m)", "Band half width (m)"))
    lower.set_ylabel(bi("被覆長 (m)", "Coverage (m)"))
    return fig
