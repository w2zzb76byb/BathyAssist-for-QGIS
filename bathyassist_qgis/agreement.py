"""Two supported profile curves. No inference of true bed or independent
sample size."""

import math
import numpy as np

from .i18n import bi

DEFAULT_LIMITS = (75, 90)  # Display prompts only, not survey tolerances.


def level(ratio, limits):
    low, high = limits
    if not (0 < low < high < 100):
        raise ValueError(
            bi(
                "偏在率の設定を確認してください。",
                "Check imbalance limits.",
            )
        )
    if ratio is None:
        return "empty"
    if ratio >= 1:
        return "one_side"
    if ratio >= high / 100:
        return "high"
    return "review" if ratio >= low / 100 else "none"


def label(code):
    return dict(
        one_side=bi("全点が片側", "All points on one side"),
        high=bi("偏在大", "High imbalance"),
        review=bi("偏在注意", "Check imbalance"),
        empty=bi("採用なし", "None used"),
        none="",
    )[code]


def measure(x, a, b, mask):
    """Exact integrals on each valid linear edge. Work around local means."""
    x, a, b = (np.asarray(t, float) for t in (x, a, b))
    mask = np.asarray(mask, bool)
    if (
        x.ndim != 1
        or x.size < 2
        or a.shape != x.shape
        or b.shape != x.shape
        or mask.shape != x[:-1].shape
        or not np.any(mask)
        or not np.isfinite(x).all()
        or not (np.diff(x) > 0).all()
    ):
        raise ValueError(
            bi("共通区間を確認してください。", "Invalid common intervals.")
        )
    h = np.diff(x)[mask]
    length = float(h.sum())
    w = h / length

    def moments(z):
        lo, hi = z[:-1][mask], z[1:][mask]
        if not (np.isfinite(lo).all() and np.isfinite(hi).all()):
            raise ValueError(
                bi(
                    "支持区間内に欠測があります。",
                    "Missing supported height.",
                )
            )
        center = lo[0]
        mid = ((lo - center) + (hi - center)) * 0.5
        width = hi - lo
        avg = np.dot(w, mid)
        mid -= avg
        var = np.dot(w, mid**2 + width**2 / 12.0)
        # Bound roundoff in nearly constant elevations (including
        # interpolation).
        tol = 32 * np.finfo(float).eps * max(1.0, abs(center))
        return (
            float(center + avg),
            mid,
            width,
            float(var) if var > tol**2 else 0.0,
        )

    ma, ca, da, va = moments(a)
    mb, cb, db, vb = moments(b)
    cov = float(np.dot(w, ca * cb + da * db / 12.0))
    slope = cov / va if va else None
    r = (
        float(np.clip(cov / math.sqrt(va * vb), -1.0, 1.0))
        if va and vb
        else None
    )
    delta = b - a
    u, v = delta[:-1][mask], delta[1:][mask]
    mse = float(np.dot(w, ((u + v) * 0.5) ** 2 + (u - v) ** 2 / 12.0))
    # Split the absolute integral analytically at a zero crossing.
    magnitude = np.abs(u) + np.abs(v)
    avg_abs = magnitude * 0.5
    cross = u * v < 0
    avg_abs[cross] -= np.abs(u[cross] * v[cross]) / magnitude[cross]
    return dict(
        common_m=length,
        support_fraction=length / (x[-1] - x[0]),
        segments=int(h.size),
        runs=int(np.count_nonzero(mask & ~np.r_[False, mask[:-1]])),
        mean_a_m=ma,
        mean_b_m=mb,
        pearson_r=r,
        r2_ols=None if r is None else r * r,
        r2_identity_a=None if not va else 1.0 - mse / va,
        slope=slope,
        intercept_m=None if slope is None else mb - slope * ma,
        bias_m=float(np.dot(w, (u + v) * 0.5)),
        rmse_m=math.sqrt(mse),
        mae_m=float(np.dot(w, avg_abs)),
        max_abs_m=float(max(np.max(abs(u)), np.max(abs(v)))),
    )


def local_pairs(a, b, x, delta, valid, step):
    (
        "Intersect station bins with contiguous common runs, never across "
        "holes."
    )
    cuts = np.flatnonzero(np.diff(np.r_[False, valid, False])).reshape(
        -1, 2
    )
    starts, ends = x[cuts[:, 0]], x[cuts[:, 1]]
    count = int(np.ceil(x[-1] / step))
    if not 1 <= count <= 100001:
        raise ValueError(
            bi("ビン幅を確認してください。", "Check bin width.")
        )
    grid = np.arange(1, count) * step
    grid = grid[grid < x[-1]]
    edges = np.union1d(x, grid)
    left, right = edges[:-1], edges[1:]
    ix = np.searchsorted(x, left, side="right") - 1
    keep = valid[ix]
    left, right = left[keep], right[keep]
    lo, hi = np.interp(left, x, delta), np.interp(right, x, delta)
    mag = np.abs(lo) + np.abs(hi)
    mae = mag * 0.5
    cross = lo * hi < 0
    mae[cross] -= np.abs(lo[cross] * hi[cross]) / mag[cross]
    # Use the bin to the right at a grid boundary, except at a run's end.
    runs = np.searchsorted(starts, left, side="right") - 1
    cells = np.searchsorted(grid, left, side="right")
    key = runs * count + cells
    ids, index = np.unique(key, return_index=True)
    stop = np.r_[index[1:], len(left)] - 1
    length = right[stop] - left[index]
    error = np.add.reduceat((right - left) * mae, index) / length
    keep = length > 1e-8
    blocks = dict(start_m=left[index], end_m=right[stop], mae_m=error)
    for k, p in zip(("a", "b"), (a, b)):
        s, off = p.raw_s, p.left_offset_m
        run = np.searchsorted(starts, s, side="right") - 1
        within = (run >= 0) & (s <= ends[run])
        r, z = run[within], s[within]
        pos = np.where(z == ends[r], np.nextafter(z, -np.inf), z)
        keys = r * count + np.searchsorted(grid, pos, side="right")
        j = np.searchsorted(ids, keys)
        ok = (j < len(ids)) & (ids[np.minimum(j, len(ids) - 1)] == keys)
        size = np.bincount(j[ok], minlength=len(ids))
        keep &= size > 0
        blocks[k + "_n"] = size
        weights = off[within][ok]
        for suffix, values in (
            ("_left_mean_m", weights),
            ("_mse", weights**2),
        ):
            total = np.bincount(j[ok], weights=values, minlength=len(ids))
            blocks[k + suffix] = total / np.maximum(1, size)
    blocks["offset_rms_m"] = np.sqrt(
        (blocks.pop("a_mse") + blocks.pop("b_mse")) * 0.5
    )
    blocks["mean_offset_gap_m"] = abs(
        blocks["a_left_mean_m"] - blocks["b_left_mean_m"]
    )
    return {k: v[keep] for k, v in blocks.items()}


def evaluate(a, b, change, step):
    (
        "Reuse the same mask as sediment_change, independent of chart "
        "settings."
    )
    if not change or change["status"] != "computed":
        return None
    x = np.asarray(change["s_m"], float)
    valid = np.asarray(change["valid_intervals"], bool)
    av, bv = a.evaluate(x), b.evaluate(x)
    metrics = measure(x, av, bv, valid)
    delta = bv - av
    metrics.update(offset_bins=None, offset_mae_r=None)
    bins = {}
    if a.metadata["mode"] == b.metadata["mode"] == "line":
        bins = local_pairs(a, b, x, delta, valid, step)
        u, v = bins["offset_rms_m"], bins["mae_m"]
        metrics["offset_bins"] = len(u)
        if len(u) >= 3 and min(np.std(u), np.std(v)) > 1e-12:
            metrics["offset_mae_r"] = float(np.corrcoef(u, v)[0, 1])
    used = np.r_[False, valid] | np.r_[valid, False]
    residual = np.full_like(delta, np.nan)
    if metrics["slope"] is not None:
        residual[used] = (bv[used] - metrics["mean_b_m"]) - metrics[
            "slope"
        ] * (av[used] - metrics["mean_a_m"])
    knots = dict(
        station_m=x,
        a_m=av,
        b_m=bv,
        delta_m=delta,
        ols_residual_m=residual,
        common_to_next=np.r_[valid, False],
    )
    return dict(summary=metrics, knots=knots, bins=bins, used=used)


def fmt(value, digits=3, factor=1):
    return "—" if value is None else f"{value * factor:.{digits}f}"


def result(project, i):
    if project.context["stage"] != "confirmed" or len(project.results) != 2:
        return None
    return evaluate(
        project.results[0][i],
        project.results[1][i],
        project.changes[i],
        project.settings.bin_m,
    )


def classification(project):
    if project.context.get("windows"):
        return "two_windows"
    dates = [row[0].date for row in project.results]
    return "same_day" if dates[0] == dates[1] else "between_dates"


def caption(project):
    return dict(
        two_windows=bi("反復比較・同日2区間", "Repeat · two windows"),
        same_day=bi("反復比較・同日2測量", "Repeat · same day"),
        between_dates=bi("時期間の断面差", "Between dates"),
    )[classification(project)]


def sampling_info(p, limits):
    q = p.metadata.get("sampling")
    if not q:
        return {}
    ratio = q["imbalance"]
    return dict(
        n=q["n_used"],
        left=q["left_count"],
        axis=q["on_axis_count"],
        right=q["right_count"],
        bracket=q["bracket_rows"],
        offset_rms_m=q["lateral_rms_m"],
        offset_p95_m=q["lateral_p95_m"],
        imbalance=ratio,
        review=level(ratio, limits),
    )
