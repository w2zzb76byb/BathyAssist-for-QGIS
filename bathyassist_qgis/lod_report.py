"""Output figures for a uniform minLoD, always alongside the original
changes."""

import numpy as np
from matplotlib.figure import Figure
from matplotlib.collections import LineCollection
from matplotlib.colors import ListedColormap
from matplotlib.patches import Rectangle

from . import minlod
from .agreement_report import times, INK, TEAL, OCHRE, GREY
from .engine.plots import local_style
from .i18n import bi

BLUE = "#285ab0"


def frame(title, subtitle, spec, rows, surface=False):
    fig = Figure(figsize=(11.7, 8.25), facecolor="white")
    fig.text(0.06, 0.936, title, fontsize=17, color=INK, weight="bold")
    fig.text(
        0.94,
        0.941,
        "BathyAssist    /    minLoD",
        ha="right",
        fontsize=11,
        color=TEAL,
    )
    fig.text(
        0.06,
        0.89,
        subtitle.replace("$", "＄")[:110],
        fontsize=10,
        color=GREY,
    )
    t = spec["threshold_m"] * 1000
    text = bi("手動指定", "Manual")
    if spec["mode"] == "propagated":
        text = (
            f"uA {spec['u_a_m'] * 1000:.5g} mm"
            f"     uB {spec['u_b_m'] * 1000:.5g} mm"
            f"     ρ {spec['rho']:.4g}     k {spec['k']:.5g}"
            f"     uΔ {spec['u_delta_m'] * 1000:.5g} mm"
        )
    if spec.get("water_link"):
        text += bi("    水位連携・上限", "    Input bound")
        if any(spec["water_link"]["water_only"]):
            text += bi("（水位のみあり）", " (water only*)")
    fig.text(
        0.06, 0.835, f"±{t:.6g} mm", fontsize=16, color=TEAL, weight="bold"
    )
    fig.text(0.31, 0.839, text, fontsize=11, color=GREY)
    key, unit, sub, small = (
        ("m3", "m³", "m2", "m²") if surface else ("m2", "m²", "m", "m")
    )
    fig.text(
        0.06,
        0.352,
        bi("閾値と積算結果", "Threshold sensitivity"),
        color=INK,
        weight="bold",
        fontsize=12,
    )
    fig.text(
        0.94,
        0.352,
        bi("共通範囲", "Shared support")
        + f"   {rows[0]['common_' + sub]:.6g} {small}",
        color=INK,
        fontsize=11,
        ha="right",
    )
    columns = [0.064, 0.289, 0.443, 0.598, 0.755, 0.936]

    def row(y, entries, bold=False, head=False):
        for j, (x, s) in enumerate(zip(columns, entries)):
            fig.text(
                x,
                y,
                s,
                fontsize=10 if head else 11,
                ha="right" if j else "left",
                weight="bold" if bold else "normal",
                color=GREY if head else TEAL if bold else INK,
            )

    row(
        0.307,
        [
            bi("倍率", "Factor"),
            bi("閾値", "Threshold") + " (mm)",
            bi("堆積", "Deposit") + " (" + unit + ")",
            bi("侵食", "Erosion") + " (" + unit + ")",
            bi("差引", "Net") + " (" + unit + ")",
            bi("閾値内", "Within") + " (" + small + ")",
        ],
        head=True,
    )
    for i, r in enumerate(rows):
        y = 0.268 - i * 0.037
        if i == 2:
            fig.add_artist(
                Rectangle(
                    (0.055, y - 0.009),
                    0.89,
                    0.036,
                    transform=fig.transFigure,
                    facecolor="#ddf4f1",
                    zorder=0,
                )
            )
        label = [
            bi("適用前", "Unfiltered"),
            "× 0.5",
            bi("設定値", "Selected"),
            "× 1.5",
            "× 2",
        ][i]
        values = [r[n + "_" + key] for n in ("deposit", "erosion", "net")]
        row(
            y,
            [label, f"{r['threshold_m'] * 1000:.6g}"]
            + [
                "—" if v is None else format(v, "+.6g" if j == 2 else ".6g")
                for j, v in enumerate(values)
            ]
            + [f"{r['within_' + sub]:.6g}"],
            i == 2,
        )
    fig.text(
        0.06,
        0.064,
        bi(
            "共通範囲で |B − A| が閾値を超えた場所の差を全量積算。閾値内は判定保留。欠測部を除外します。",
            "Full changes where |B − A| exceeds the limit on shared "
            "support. Unresolved changes remain within the limit. Gaps "
            "excluded.",
        ),
        fontsize=10,
        color=GREY,
    )
    fig.text(
        0.06,
        0.032,
        bi(
            "この設定は統計的有意性や積算値の精度を保証しません。差引は適用前の値と併せて確認してください。",
            "No test of significance or precision of the budget. Check the "
            "unfiltered net as well.",
        ),
        fontsize=9,
        color=OCHRE,
    )
    return fig


@local_style
def section(project, i, spec, rows):
    change = project.changes[i]
    name = (
        str(project.sections[i].id)
        .replace("$", "＄")
        .replace("\n", " ")[:26]
    )
    a, b = times(project, i)
    fig = frame(
        name + bi("   /   断面差と検出限界", "   /   Section change"),
        "A    " + a + "       →       B    " + b,
        spec,
        rows,
    )
    ax = fig.add_axes([0.10, 0.487, 0.83, 0.251])
    x = np.asarray(change["s_m"], float)
    z = np.asarray(change["delta_z_m"], float) * 1000
    valid = np.asarray(change["valid_intervals"], bool)
    limit = spec["threshold_m"] * 1000
    for left, right in np.flatnonzero(
        np.diff(np.r_[False, valid, False])
    ).reshape(-1, 2):
        s = slice(left, right + 1)
        ax.fill_between(x[s], z[s] - limit, z[s] + limit, color="#d6efef")
    palette = [GREY, OCHRE, BLUE]
    segments, colors = [], []
    for start, end, p, q, code in minlod.pieces(
        change, spec["threshold_m"]
    ):
        segments.append(((start, p * 1000), (end, q * 1000)))
        colors.append(palette[code])
    ax.add_collection(
        LineCollection(segments, colors=colors, linewidths=2.15)
    )
    ax.axhline(0, ls="--", color=INK, lw=0.9)
    ax.set_xlim(0, x[-1])
    ax.tick_params(colors=GREY, labelsize=9)
    ax.grid(color="#c6d9e0", alpha=0.55, lw=0.6)
    ax.set_axisbelow(True)
    ax.set_ylabel("B − A  (mm)", color=INK)
    ax.set_xlabel(bi("始点からの距離 (m)", "Station (m)"), color=INK)
    for pos, color, caption in [
        (0.06, TEAL, bi("帯　断面差 ± 検出限界", "Band   Δ ± limit")),
        (0.44, OCHRE, bi("━  堆積", "━  Deposit")),
        (0.625, BLUE, bi("━  侵食", "━  Erosion")),
        (0.8, GREY, bi("━  閾値内", "━  Within")),
    ]:
        fig.text(
            pos, 0.776, caption, fontsize=11, color=color, weight="bold"
        )
    return fig


@local_style
def surface(folder, delta, shape, h, record, dates):
    spec, rows = record["settings"], record["scenarios"]
    title = bi("河床面の差と検出限界", "Bed surface change")
    subtitle = (
        "B − A    "
        + ("   →   ".join(map(str, dates)) if dates else "")
        + f"      /      {h:g} m grid"
    )
    fig = frame(title, subtitle, spec, rows, True)
    ax = fig.add_axes([0.06, 0.426, 0.52, 0.35])
    t = spec["threshold_m"]
    image = np.where(
        np.isfinite(delta), (delta > t).astype(float) - (delta < -t), np.nan
    )
    ny, nx = shape
    ax.imshow(
        image.reshape(shape),
        origin="lower",
        interpolation="nearest",
        extent=[0, nx * h, 0, ny * h],
        vmin=-1.5,
        vmax=1.5,
        cmap=ListedColormap([BLUE, "#c1d1d7", OCHRE]),
    )
    ax.tick_params(labelsize=8, colors=GREY)
    ax.set_title(
        bi(
            "格子南西端からの距離 (m)　上が北",
            "Metres from SW grid corner   /   North up",
        ),
        fontsize=10,
        color=INK,
    )
    for j, (key, color, label) in enumerate(
        [
            ("deposit", OCHRE, bi("堆積", "Deposit")),
            ("erosion", BLUE, bi("侵食", "Erosion")),
            ("within", GREY, bi("閾値内", "Within")),
        ]
    ):
        y = 0.726 - 0.086 * j
        fig.text(0.63, y, label, color=color, fontsize=12, weight="bold")
        fig.text(
            0.935,
            y,
            f"{rows[2][key + '_m2']:.6g} m²",
            ha="right",
            color=color,
            fontsize=12,
        )
    fig.text(
        0.63,
        0.464,
        bi("白　共通範囲外", "White   No shared support"),
        color=GREY,
    )
    save(fig, folder / "minlod", "surface", 180)


def save(fig, folder, stem, dpi):
    from matplotlib import rc_context
    from .engine.plots import _plot_lock

    try:
        # Preserve CJK outlines even when the selected TTC contains CFF glyphs.
        with _plot_lock, rc_context({"pdf.fonttype": 3}):
            for ext in ("png", "pdf"):
                fig.savefig(folder / (stem + "." + ext), dpi=dpi)
    finally:
        fig.clear()
