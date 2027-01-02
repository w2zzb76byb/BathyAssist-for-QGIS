"""Horizontal stage versus connected storage and inundated area."""

import math
import unicodedata

from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle
import numpy as np

from .agreement_report import INK, TEAL, OCHRE, GREY
from .engine.plots import local_style
from .i18n import bi
from .lod_report import save as _save


_STYLES = [(TEAL, "-", "o"), (OCHRE, (0, (4, 2)), "D")]


def _name(value, limit):
    # Datum names may contain math delimiters, line breaks and long strings.
    s = "".join(" " if unicodedata.category(c).startswith("C") else c
                for c in str(value)).replace("$", "＄")
    s = " ".join(s.split())
    return s[:limit - 1] + "…" if len(s) > limit else s or "—"


def _num(value):
    if value is None:
        return "—"
    if 1e5 <= abs(value) < 1e9:
        return f"{value:,.0f}"
    return f"{value:,.6g}"


def _height_labels(values):
    # Retain distinctions at small increments, including negative datums.
    for digits in range(5, 18):
        labels = [format(v, f".{digits}g") for v in values]
        if len(set(values)) == len(set(labels)):
            return labels


def _text(fig, x, y, value, size=10, color=GREY, bold=False, align="left"):
    fig.text(x, y, value, ha=align, va="center", color=color,
             fontsize=size, weight="bold" if bold else "normal")


def _line(fig, x0, x1, y, color, style="-", width=1.8):
    fig.add_artist(Line2D(
        [x0, x1], [y, y], transform=fig.transFigure, lw=width,
        color=color, linestyle=style,
    ))


def _header(fig, info):
    _text(fig, .05, .945, bi("貯水容量と水面積", "Storage and surface area"),
          19, INK, True)
    if info["provisional"]:
        _text(fig, .65, .943, bi("暫定", "Provisional"), 11, OCHRE,
              True, "right")
    _text(fig, .95, .943, "BathyAssist    /    H–V   ·   H–A", 12, TEAL,
          True, "right")
    _text(fig, .05, .889, bi("高さ基準   ", "Datum   ")
          + _name(info["datum"], 18))
    _text(fig, .36, .889,
          f"{info['method']}    {_num(info['cell_m'])} m "
          + bi("格子", "grid"))
    shared = len(info["series"]) == 2
    support = (bi("共通支持", "Shared support") if shared
               else bi("支持範囲", "Support"))
    _text(fig, .95, .889,
          f"{support}   {_num(info['support_m2'])} m²      "
          + bi("未支持", "Unsupported")
          + f"   {_num(info['missing_m2'])} m²", align="right")
    _line(fig, .05, .95, .855, TEAL, width=1.35)
    _text(fig, .05, .816, bi("水面標高", "Water elevation")
          + "  H  (m)", 11, INK, True)
    for i, date in enumerate(info["dates"][:len(info["series"])]):
        x = .267 + .217 * i
        color, style, _ = _STYLES[i]
        _line(fig, x, x + .03, .816, color, style, 2.4)
        _text(fig, x + .04, .816, "AB"[i] + "   " + _name(date, 16),
              10, color, True)
    _line(fig, .716, .747, .816, INK, ":", 1.4)
    _text(fig, .756, .816, bi("指定水位", "Target")
          + f"   {info['target_m']:.10g} m", 10, INK, True)


def _charts(fig, info):
    series = info["series"]
    levels = np.array(info["levels_m"], float)
    # Normalise to avoid plotting offsets or near-constant axis expansion.
    base, top = levels[0], levels[-1]
    y = (levels - base) / (top - base)
    refs = np.linspace(base, top, 6)
    y_labels = _height_labels(refs)
    wide = max(map(len, y_labels)) > 10
    left = .158 if wide else .126
    target = (info["target_m"] - base) / (top - base)
    titles = (
        bi("貯水容量", "Storage") + "   V  (m³)",
        bi("水面積", "Surface area") + "   A  (m²)",
    )
    for j, key in enumerate(("volume_m3", "area_m2")):
        x0, x1 = [(left, .498), (.598, .946)][j]
        ax = fig.add_axes([x0, .441, x1 - x0, .325])
        ax.set_facecolor("#f6fafb")
        ax.set_axisbelow(True)
        for side in ("bottom", "left"):
            ax.spines[side].set_color("#92aeb8")
        ax.grid(color="#cedee5", lw=.6)
        ax.tick_params(colors=GREY, labelsize=9, length=0, pad=6)
        ax.set_xlabel(titles[j], color=INK, fontsize=11, labelpad=7,
                      fontweight="bold")
        ax.set_yticks(np.linspace(0, 1, len(refs)))
        ax.set_yticklabels([] if j and wide else y_labels,
                           fontsize=8 if wide else 9)
        ax.set_ylim(-.035, 1.035)
        low, high = (key.replace("_", f"_{k}_") for k in ("min", "max"))
        peak = max(s.get(high, s[key])[-1] for s in series)
        ticks = [0.]
        if peak:
            # Four or five readable intervals without rescaling the data.
            scale = 10.0 ** math.floor(math.log10(peak))
            if 1e-290 < scale < 1e290:
                step = next(k for k in (.2, .25, .3, .4, .5, .6, .75,
                                        1, 1.25, 1.5, 2, 2.5)
                            if 5 * k >= peak / scale)
                ticks.extend(i * step * scale for i in range(1, 6)
                             if i * step <= 1.001 * (peak / scale))
            else:
                ticks.append(peak)
        ax.set_xticks(np.asarray(ticks) / (peak or 1))
        ax.set_xticklabels([
            _num(x) if 1 <= peak < 1e7 else f"{x:.4g}" for x in ticks
        ], fontsize=8.5)
        ax.set_xlim(-.017, 1.025)
        ax.axhline(target, ls=":", lw=1.4, color=INK)
        for i, s in enumerate(series):
            color, style, marker = _STYLES[i]
            xs = np.asarray(s[key]) / (peak or 1)
            if info["uncertainty_m"] and low in s and high in s:
                ax.fill_betweenx(
                    y, np.asarray(s[low]) / (peak or 1),
                    np.asarray(s[high]) / (peak or 1),
                    color=color, alpha=.13, linewidth=0,
                )
            ax.plot(xs, y, color=color, ls=style, lw=2.25 if not i else 1.9)
            sel = s[("target_m3", "target_m2")[j]] / (peak or 1)
            ax.plot(sel, target, marker=marker, ms=8 if not i else 5,
                    mfc=color, mec="white", mew=1.1, clip_on=False, zorder=4)


def _table(fig, info):
    bounds = _height_labels([info["low_m"], info["high_m"]])
    delta = info["uncertainty_m"]
    fig.add_artist(Rectangle(
        (.045, .278), .91, .048, transform=fig.transFigure,
        facecolor="#def2f0", zorder=0,
    ))
    headers = [
        bi("調査", "Survey"), "V  (m³)", "A  (m²)",
        bi("有効容量", "Active") + "  (m³)",
        bi("非連結", "Isolated") + "  (m²)",
    ]
    cols = [.057, .235, .372, .528, .673]
    if delta:
        headers.append(f"V  (±{delta:.5g} m)   (m³)")
        cols.append(.942)
    else:
        cols = [.057, .288, .482, .71, .942]
    for i, (x, value) in enumerate(zip(cols, headers)):
        _text(fig, x, .302, value, 10, INK, True, "right" if i else "left")
    for i, s in enumerate(info["series"]):
        color = _STYLES[i][0]
        y = .246 - .046 * i
        _text(fig, .057, y, "AB"[i], 11, color, True)
        data = [s["target_m3"], s["target_m2"], s["active_m3"],
                s["disconnected_m2"]]
        entries = list(map(_num, data))
        if delta:
            entries.append(_num(s["target_min_m3"]) + " – "
                           + _num(s["target_max_m3"]))
        for x, value in zip(cols[1:], entries):
            _text(fig, x, y, value, 10, color, True, "right")
    comparison = info["comparison"]
    y = .152 if comparison else .193
    _line(fig, .05, .95, y + .025, "#bbd3d8", width=.85)
    _text(fig, .05, y, bi("有効容量の水位範囲", "Active range")
          + "    " + " – ".join(bounds) + " m", 10, INK)
    if not comparison:
        survey = info["series"][0]
        z = _height_labels([survey["z_min_m"], survey["z_max_m"]])
        _text(fig, .95, y, bi("支持範囲の底面標高", "Bed elevation range")
              + "    " + " – ".join(z) + " m", 10, INK, align="right")
    if comparison:
        pct = comparison["target_loss_pct"]
        loss = _num(comparison["target_loss_m3"]) + " m³"
        if pct is not None:
            loss += f"  ({_num(pct)}%)"
        _text(fig, .95, y, bi("指定水位の容量損失", "Loss at target")
              + "   A − B     " + loss, 10, INK, True, "right")


def _notes(fig, info):
    _text(fig, .05, .1, bi(
        "水面より低く、起点と上下左右でつながるセルを積算。"
        "曲線は計算点を結んでおり、接続水位で値が急変する場合があります。",
        "Full cells below H connected to the seed by edges. Lines join "
        "samples. Storage may jump as basins connect.",
    ), 9)
    caution = bi(
        "支持範囲内の推定値です。未測域を含む全貯水量は別途確認してください。",
        "Estimates are restricted to supported cells. Verify unsurveyed "
        "areas separately.",
    )
    if any(s["touch_boundary"] for s in info["series"]):
        caution += bi("  最高計算水位で支持範囲の端に達しています。",
                      "  Water meets the edge at the highest level.")
    _text(fig, .05, .061, caution, 9, OCHRE)
    if info["uncertainty_m"]:
        _text(fig, .05, .028, bi(
            "曲線の帯とVの幅は地形を一律に上下した感度試算で、信頼区間を表しません。",
            "Shading and volume ranges show sensitivity to a uniform bed "
            "shift. They are not confidence intervals.",
        ), 8.5)


@local_style
def save(folder, info):
    """Render the two curves with the same local style as minLoD."""
    fig = Figure(figsize=(11.7, 8.25), facecolor="white")
    _header(fig, info)
    _charts(fig, info)
    _table(fig, info)
    _notes(fig, info)
    _save(fig, folder, "curves", 180)
