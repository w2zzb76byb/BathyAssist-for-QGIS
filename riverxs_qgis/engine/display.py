"""Display-only options. No numerical calculation depends on these settings."""

from ..i18n import tr as _t
from dataclasses import dataclass
import math
import numpy as np
from matplotlib.ticker import FixedLocator, MaxNLocator
from matplotlib.text import Text


@dataclass
class DisplaySettings:
    height_mode: str = _t("河床標高")
    exaggeration: float | None = (
        1.0  # vertical pixels/metre divided by horizontal pixels/metre
    )
    shared_axes: bool = True
    x_range: list | None = None
    y_range: list | None = None
    x_tick: float | None = None
    y_tick: float | None = None
    show_water: bool = True
    show_points: bool = True
    show_iqr: bool = True
    width_in: float = 10.0
    height_in: float = 6.0

    show_target: bool = True
    dpi: int = 200
    show_comparison: bool = True
    show_change_fill: bool = True
    show_calc: bool = True
    show_simple: bool = True

    def validate(self):
        if self.height_mode not in HEIGHT_MODES:
            raise ValueError(_t("縦軸設定が不正です。"))
        if self.exaggeration is not None and (
            not math.isfinite(self.exaggeration)
            or not 0.1 <= self.exaggeration <= 100
        ):
            raise ValueError(
                _t("鉛直誇張は0.1～100倍（または自動）にしてください。")
            )
        for key in ("x_range", "y_range"):
            r = getattr(self, key)
            if r is not None and (
                len(r) != 2
                or not all(math.isfinite(v) for v in r)
                or not 1e-8 <= r[1] - r[0] <= 1e6
            ):
                raise ValueError(
                    _t(
                        "軸範囲は有限の最小値・最大値（最小 < 最大）を指定してください。"
                    )
                )
        for key in ("x_tick", "y_tick"):
            t = getattr(self, key)
            if t is not None and (not math.isfinite(t) or t <= 0):
                raise ValueError(_t("目盛間隔は正の有限値にしてください。"))
            r = getattr(self, key[0] + "_range")
            if t is not None and r is not None and (r[1] - r[0]) / t > 200:
                raise ValueError(_t("目盛は200区間以内にしてください。"))
        if not (
            math.isfinite(self.width_in)
            and math.isfinite(self.height_in)
            and 6 <= self.width_in <= 24
            and 4 <= self.height_in <= 16
        ):
            raise ValueError(
                _t("保存画像サイズ：幅6～24 inch、高さ4～16 inch。")
            )
        for k in (
            "shared_axes",
            "show_water",
            "show_points",
            "show_iqr",
            "show_comparison",
            "show_change_fill",
            "show_calc",
            "show_simple",
        ):
            if not isinstance(getattr(self, k), bool):
                raise ValueError(_t("表示チェック設定が不正です。"))
        return self

    @property
    def scale_text(self):
        return (
            _t("鉛直誇張：自動（可変）")
            if self.exaggeration is None
            else _t("鉛直誇張：{0} 倍（横1：縦{1}）").format(
                format(self.exaggeration, "g"),
                format(self.exaggeration, "g"),
            )
        )


def water_value(p):
    if p.kind in ("relative", "corrected_relative"):
        return 0.0
    # Only an explicit reference is shown, not a fabricated water level.
    r = p.metadata.get("reference_m")
    return float(r) if r is not None and np.isfinite(r) else None


def finite_extent(values):
    a = np.asarray(values, dtype=float)
    a = a[np.isfinite(a)]
    return (float(a.min()), float(a.max())) if a.size else None


def union_extent(*ranges):
    r = [v for v in ranges if v is not None]
    return (min(v[0] for v in r), max(v[1] for v in r)) if r else None


def padded(r):
    if r is None:
        return (-1.0, 0.0)
    a, b = r
    pad = max((b - a) * 0.05, 0.025)
    return a - pad, b + pad


def common_extent(project, kind, datum):
    (
        "Same display limits across fixed sections/dates of the same "
        "height kind and datum.\n    Include all valid coordinate/height "
        "rows, not just the selected cross-section.\n    Same axes are NOT "
        "proof of a common vertical datum or valid comparison.\n    "
    )
    from .core import vertical_values, coordinate_mask

    r = None
    for s in project.surveys:
        try:
            z, k, d, _ = vertical_values(s, project.water, project.settings)
        except ValueError:
            continue
        if (k, d) != (kind, datum):
            continue
        r = union_extent(r, finite_extent(z[coordinate_mask(s)]))
        if project.display.show_water:
            w = (
                0.0
                if k in ("relative", "corrected_relative")
                else s.quality.get("reference_m")
            )
            if w is not None and np.isfinite(w):
                r = union_extent(r, (w, w))
    if kind == "bed":
        r = union_extent(
            r,
            finite_extent([
                v["bed_elevation_m"]
                for v in project.manual
                if v["datum"] == datum
            ]),
        )
    return r


def fixed_limits(project, p, other=None):
    cfg = project.display
    ps = [p] + ([other] if other is not None else [])
    r = None
    for q in ps:
        r = union_extent(
            r,
            finite_extent(q.z),
            finite_extent(q.raw_z) if cfg.show_points else None,
        )
        if cfg.show_iqr:
            r = union_extent(
                r,
                finite_extent([
                    v[k]
                    for v in q.metadata.get("bins", [])
                    if v["n_unique"] >= 2
                    for k in ("q25_m", "q75_m")
                ]),
            )
        w = water_value(q) if cfg.show_water else None
        if w is not None:
            r = union_extent(r, (w, w))
    if p.kind == "bed":
        r = union_extent(
            r,
            finite_extent([
                v["bed_elevation_m"]
                for v in project.manual
                if v["datum"] == p.datum
                and v["section_id"] == p.section.id
                and v["date"] == p.date
            ]),
        )
    if cfg.shared_axes:
        r = union_extent(r, common_extent(project, p.kind, p.datum))
    length = max(
        [p.section.length]
        + ([s.length for s in project.sections] if cfg.shared_axes else [])
    )
    return tuple(cfg.x_range or (0.0, length)), tuple(
        cfg.y_range or padded(r)
    )


def track_limits(project, section, kind, datum, xauto, yauto):
    cfg = project.display
    if cfg.shared_axes:
        from .core import coordinate_mask, to_xy, vertical_values

        r = (0.0, section.length)
        u = section.direction
        v = np.array([-u[1], u[0]])
        for survey in project.surveys:
            if survey.mode != "line":
                continue
            try:
                z, k, d, _ = vertical_values(
                    survey, project.water, project.settings
                )
                if (k, d) != (kind, datum):
                    continue
                mask = coordinate_mask(survey) & np.isfinite(z)
                xy = to_xy(survey.data[mask, :2], project.origin)
                s = (xy - section.a) @ u
                o = (xy - section.a) @ v
                w = project.settings.track_search_m
                r = union_extent(
                    r,
                    finite_extent(
                        s[
                            (abs(o) <= w)
                            & (s >= -w)
                            & (s <= section.length + w)
                        ]
                    ),
                )
            except ValueError:
                continue
        xauto = padded(r)
        yauto = padded(common_extent(project, kind, datum))
    return tuple(cfg.x_range or xauto), tuple(cfg.y_range or yauto)


def tick_values(bounds, step):
    if step is None:
        return None
    lo, hi = bounds
    if (
        (hi - lo) / step > 200
        or not math.isfinite(lo / step)
        or not math.isfinite(hi / step)
        or abs(lo / step) > 1e14
        or abs(hi / step) > 1e14
    ):
        return None
    first = math.ceil(lo / step - 1e-9)
    last = math.floor(hi / step + 1e-9)
    return [i * step for i in range(first, last + 1)]


def apply_axes(ax, cfg, xlim, ylim):
    ax.set_xlim(*xlim)
    ax.set_ylim(*ylim)
    ax.set_aspect(
        "auto" if cfg.exaggeration is None else cfg.exaggeration,
        adjustable="box",
        anchor="C",
    )
    ax.apply_aspect()
    notes = []
    for axis, bounds, step, name in (
        (ax.xaxis, xlim, cfg.x_tick, _t("横")),
        (ax.yaxis, ylim, cfg.y_tick, _t("縦")),
    ):
        ticks = tick_values(bounds, step)
        axis.set_major_locator(
            FixedLocator(ticks)
            if ticks is not None and len(ticks)
            else MaxNLocator(nbins="auto", min_n_ticks=2)
        )
        if step is not None and not ticks:
            notes.append(name + _t("目盛は自動（範囲外または過密）"))
    return notes


def clipping_note(ax, xlim, ylim):
    # Data limits include all visible artists, including points and IQR.
    x0, y0, x1, y1 = ax.dataLim.extents
    if not all(np.isfinite([x0, y0, x1, y1])):
        return ""
    eps = 1e-7
    return (
        _t("指定範囲外の描画データあり（数値は保持）")
        if (
            x0 < xlim[0] - eps
            or x1 > xlim[1] + eps
            or y0 < ylim[0] - eps
            or y1 > ylim[1] + eps
        )
        else ""
    )


class ScaleLabel(Text):
    (
        "Resolve automatic exaggeration at draw time, including resize and "
        "saving."
    )

    def __init__(self, ax, cfg, x, y, suffix="", **kwargs):
        super().__init__(
            x=x,
            y=y,
            text=cfg.scale_text + suffix,
            transform=ax.figure.transFigure,
            **kwargs,
        )
        self.axis_ref = ax
        self.config_ref = cfg
        self.suffix = suffix

    def draw(self, renderer):
        cfg = self.config_ref
        if cfg.exaggeration is None:
            ax = self.axis_ref
            r = (
                (ax.bbox.height / abs(np.diff(ax.get_ylim())[0]))
                / (ax.bbox.width / abs(np.diff(ax.get_xlim())[0]))
                if ax.bbox.width and ax.bbox.height
                else float("nan")
            )
            text = (
                _t("鉛直誇張：自動（現在 {0} 倍）").format(format(r, ".2f"))
                if np.isfinite(r)
                else cfg.scale_text
            )
        else:
            text = cfg.scale_text
        self.set_text(text + self.suffix)
        super().draw(renderer)


def scale_label(fig, ax, cfg, x, y, suffix=""):
    label = ScaleLabel(ax, cfg, x, y, suffix, fontsize=9, color="#173f69")
    fig.add_artist(label)
    return label


HEIGHT_MODES = (
    _t("河床標高"),
    _t("基準水面からの相対高さ"),
    _t("水深（下向き正）"),
)


def height_axis(kind, ref, mode):
    """Displayed value = sign * (native height - origin)."""
    if kind == "bed" and (
        mode == HEIGHT_MODES[0] or ref is None or not np.isfinite(ref)
    ):
        return (
            1,
            0.0,
            _t("河床標高 (m)")
            + (_t("・参照面未設定") if mode != HEIGHT_MODES[0] else ""),
        )
    base = float(ref) if kind == "bed" else 0.0
    basis = _t("測定時水面") if kind == "relative" else _t("基準水面")
    return (
        (-1, base, basis + _t("からの水深 (m)"))
        if mode == HEIGHT_MODES[2]
        else (1, base, basis + _t("からの高さ (m)"))
    )


def calibrate(ax, kind, ref, cfg):
    # Keep all artists in their original frame. Place and format ticks in
    # display units.
    from matplotlib.ticker import MaxNLocator, FixedLocator, FuncFormatter

    sign, base, label = height_axis(kind, ref, cfg.height_mode)
    ax.set_ylabel(label)
    if cfg.y_range:
        low, high = sorted(base + sign * np.asarray(cfg.y_range))
    else:
        low, high = sorted(ax.get_ylim())
        if (
            cfg.show_water
            and cfg.height_mode != HEIGHT_MODES[0]
            and (kind != "bed" or ref is not None)
        ):
            low = min(low, base)
            high = max(high, base)
    ax.set_ylim(low, high)
    bounds = sorted(sign * (np.array([low, high]) - base))
    manual = tick_values(bounds, cfg.y_tick)
    ticks = np.asarray(
        manual if manual else MaxNLocator(nbins=5).tick_values(*bounds)
    )
    ax.yaxis.set_major_locator(FixedLocator(sorted(base + sign * ticks)))
    ax.yaxis.set_major_formatter(
        FuncFormatter(lambda y, _: f"{sign*(y-base)+0.:.6g}")
    )
    ax.fmt_ydata = lambda y: f"{sign*(y-base):.4f}"
    return label
