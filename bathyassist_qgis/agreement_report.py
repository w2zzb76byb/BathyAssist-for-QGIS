"""Research charts and machine-readable two-curve diagnostics."""

import csv
from pathlib import Path

import numpy as np
from matplotlib.figure import Figure
from matplotlib.ticker import MaxNLocator, ScalarFormatter

from . import agreement as ag
from .engine.plots import local_style
from .i18n import bi

INK = "#123755"
TEAL = "#007b78"
OCHRE = "#b14e22"
GREY = "#50677a"


def times(project, i):
    stamps = project.context.get("survey_times")
    if stamps:
        from .survey_time import labels

        return labels(stamps, force=True)
    return [row[i].date for row in project.results]


def describe(project, i, data):
    m = data["summary"]
    limits = project.context.get("imbalance_limits_pct", ag.DEFAULT_LIMITS)
    row = dict(
        section=project.sections[i].id,
        comparison=ag.classification(project),
        datum=project.results[0][i].datum,
        a_time=times(project, i)[0],
        b_time=times(project, i)[1],
        **m,
        review_pct=limits[0],
        high_pct=limits[1],
    )
    for k, profiles in zip(("a", "b"), project.results):
        for name, v in ag.sampling_info(profiles[i], limits).items():
            row[k + "_" + name] = v
    return row


def _line(ax, x, y, valid, color):
    # Add separators only where coverage breaks. Keep both endpoints.
    ids = np.flatnonzero(np.diff(np.r_[False, valid, False])).reshape(-1, 2)
    index = np.flatnonzero(np.r_[valid, False] | np.r_[False, valid])
    positions = np.searchsorted(index, ids[1:, 0])
    ax.plot(
        np.insert(x[index], positions, np.nan),
        np.insert(y[index], positions, np.nan),
        color=color,
        linewidth=1.45,
    )
    ax.set_xlim(0, x[-1])
    ax.axhline(0, color=GREY, lw=0.8, linestyle="--", zorder=0)


@local_style
def chart(project, i, data):
    """Common station mask only. Downsample plotted markers, never metrics."""
    m = data["summary"]
    k, bins, used = data["knots"], data["bins"], data["used"]
    x, a, b = k["station_m"], k["a_m"][used], k["b_m"][used]
    valid = k["common_to_next"][:-1]
    fig = Figure(figsize=(11.7, 8.25), facecolor="white")
    title = (
        str(project.sections[i].id)
        .replace("$", "＄")
        .replace("\n", " ")[:32]
    )
    fig.text(
        0.055,
        0.938,
        title + "   /   " + ag.caption(project),
        fontsize=16,
        fontweight="bold",
        color=INK,
    )
    fig.text(
        0.947,
        0.942,
        "BathyAssist     /     05",
        ha="right",
        fontsize=11,
        color=TEAL,
    )
    fig.text(
        0.055,
        0.899,
        "A   "
        + times(project, i)[0]
        + "      →      B   "
        + times(project, i)[1]
        + "      "
        + str(project.results[0][i].datum).replace("$", "＄")[:20],
        color=GREY,
        fontsize=10,
    )
    cards = [
        (bi("共通支持率", "Shared length"), f"{m['support_fraction']:.1%}"),
        ("Pearson r", ag.fmt(m["pearson_r"], 6)),
        ("R²  (OLS)", ag.fmt(m["r2_ols"], 6)),
        ("RMSE", ag.fmt(m["rmse_m"], 2, 1000) + " mm"),
        ("MAE", ag.fmt(m["mae_m"], 2, 1000) + " mm"),
        ("Bias  (B − A)", f"{m['bias_m'] * 1000:+.2f} mm"),
        (
            bi("最大絶対差", "Max |B − A|"),
            ag.fmt(m["max_abs_m"], 2, 1000) + " mm",
        ),
    ]
    for j, (name, number) in enumerate(cards):
        pos = 0.055 + 0.132 * j
        fig.text(pos, 0.855, name, color=GREY, fontsize=9)
        fig.text(
            pos, 0.825, number, color=INK, fontsize=11, fontweight="bold"
        )
    axes = [
        fig.add_axes([xx, yy, 0.38, 0.22])
        for yy in (0.527, 0.176)
        for xx in (0.09, 0.575)
    ]
    scatter, diff, resid, offset = axes
    for ax in axes:
        ax.grid(color="#dce8ec", lw=0.55)
        ax.set_axisbelow(True)
        ax.tick_params(labelsize=8, colors=GREY)
        for spine in ax.spines.values():
            spine.set_color("#aac2ca")
        for axis in [ax.xaxis, ax.yaxis]:
            axis.set_major_locator(MaxNLocator(5))
            axis.set_major_formatter(ScalarFormatter(useOffset=False))
        ax.xaxis.label.set_color(GREY)
        ax.yaxis.label.set_color(GREY)

    def heading(ax, txt):
        ax.set_title(
            txt,
            fontsize=11,
            loc="left",
            fontweight="bold",
            color=INK,
            pad=9,
        )

    def note(ax, txt):
        ax.text(
            0.5,
            0.5,
            txt,
            ha="center",
            va="center",
            transform=ax.transAxes,
            color=GREY,
            fontsize=10,
        )
        ax.set_axis_off()

    heading(scatter, bi("01   河床標高の対応", "01   Bed elevations"))
    lower, upper = min(a.min(), b.min()), max(a.max(), b.max())
    margin = max(0.001, 0.07 * (upper - lower))
    bounds = [lower - margin, upper + margin]
    scatter.plot(bounds, bounds, color=GREY, ls="--", lw=0.9, label="1:1")
    if m["slope"] is not None:
        grid = np.array([a.min(), a.max()])
        scatter.plot(
            grid,
            m["mean_b_m"] + m["slope"] * (grid - m["mean_a_m"]),
            color=OCHRE,
            lw=1.3,
            label="OLS",
        )
    skip = max(1, (len(a) + 3999) // 4000)
    scatter.scatter(
        a[::skip], b[::skip], s=12, alpha=0.72, color=TEAL, zorder=3
    )
    scatter.set(xlim=bounds, ylim=bounds, xlabel="A  (m)", ylabel="B  (m)")
    scatter.legend(frameon=False, ncol=2, fontsize=8, loc="upper left")
    station = bi("測線始点からの距離 (m)", "Station (m)")
    heading(diff, bi("02   断面差  B − A", "02   Difference  B − A"))
    _line(diff, x, k["delta_m"] * 1000, valid, TEAL)
    diff.set(xlabel=station, ylabel="Δz  (mm)")
    heading(
        resid,
        bi("03   回帰残差  B − 予測値", "03   Residual  B − fitted B"),
    )
    if m["slope"] is None:
        note(
            resid, bi("A が一定のため回帰を省略", "No slope for constant A")
        )
    else:
        _line(resid, x, k["ols_residual_m"] * 1000, valid, OCHRE)
        resid.set(xlabel=station, ylabel=bi("残差 (mm)", "Residual (mm)"))
    heading(offset, bi("04   横離隔と断面差", "04   Offset vs difference"))
    if m["offset_bins"]:
        stride = max(1, (m["offset_bins"] + 3999) // 4000)
        offset.scatter(
            bins["offset_rms_m"][::stride],
            bins["mae_m"][::stride] * 1000,
            color=TEAL,
            alpha=0.76,
            s=19,
        )
        offset.set(
            xlabel=bi(
                "横離隔 RMS (m)・2回を等重み",
                "Offset RMS (m) · equal surveys",
            ),
            ylabel="MAE  (mm)",
        )
        offset.set_ylim(
            bottom=0, top=max(0.001, bins["mae_m"].max() * 1230)
        )
        offset.set_xlim(
            left=0, right=max(0.001, bins["offset_rms_m"].max() * 1.12)
        )
        offset.text(
            0.02,
            0.92,
            f"r = {ag.fmt(m['offset_mae_r'])}     n = {m['offset_bins']}",
            fontsize=9,
            transform=offset.transAxes,
            color=GREY,
        )
    else:
        note(
            offset,
            bi("共通区間内で両方に採用点のあるビンなし", "No paired bins")
            if bins
            else bi("測線直接のみ", "Direct profiles only"),
        )
    info = bi(
        "共通長 {:.3f} m ・ 連続区間 {} か所。01–03 は共通区間の長さで重み付け。04 は両方に測点があるビンごとの参考値。",
        "{:.3f} m shared in {} run(s). 01–03 use shared length. 04 is "
        "descriptive, one pair per sampled bin and run.",
    ).format(m["common_m"], m["runs"])
    if skip > 1 or (m["offset_bins"] or 0) > 4000:
        info += bi(" 点表示は間引き。", " Markers thinned.")
    fig.text(0.055, 0.063, info, color=GREY, fontsize=9)
    fig.text(
        0.055,
        0.032,
        bi(
            "測深位置・時刻・地形の違いを含む断面間の差です。独立した基準測量に対する精度や、横離隔の因果効果は示しません。",
            "Differences include sampling and possible bed change. No "
            "independent accuracy or causal inference.",
        ),
        color=OCHRE,
        fontsize=9,
    )
    return fig


def write_columns(path, columns, keep=None):
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        w = csv.writer(stream)
        w.writerow(columns)
        for i, row in enumerate(zip(*columns.values())):
            if keep is None or keep[i]:
                w.writerow(["" if not np.isfinite(v) else v for v in row])


def export_section(folder, name, project, i, data):
    dest = Path(folder) / "comparison"
    dest.mkdir(exist_ok=True)
    write_columns(dest / (name + "_pairs.csv"), data["knots"], data["used"])
    if data["bins"]:
        write_columns(dest / (name + "_offset_bins.csv"), data["bins"])
    fig = chart(project, i, data)
    try:
        for ext in ("png", "pdf"):
            fig.savefig(
                dest / (name + "." + ext), dpi=min(project.display.dpi, 320)
            )
    finally:
        fig.clear()
    return describe(project, i, data)


def summary(folder, rows):
    if not rows:
        return
    path = Path(folder) / "comparison" / "metrics.csv"
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        w = csv.DictWriter(stream, fieldnames=rows[0])
        w.writeheader()
        for row in rows:
            # User-provided labels must not be interpreted as spreadsheet
            # formulas.
            w.writerow(
                {
                    k: (
                        "'" + v
                        if isinstance(v, str)
                        and v.lstrip().startswith(("=", "-", "+", "@"))
                        else v
                    )
                    for k, v in row.items()
                }
            )
