"""Horizontal stage, connected area and volume on a local EN centre grid.

Cells activate at the first requested stage strictly above the lowest
possible maximum bed elevation on a four-neighbour path from the seed.
A newly connected depression contributes its entire depth, not just
depth above the sill. No filling of missing elevations or partial cells.
"""
from array import array
from decimal import Decimal, localcontext
import math

import numpy as np
from scipy.ndimage import binary_erosion

from ..i18n import bi


MAX_LEVELS = 2001


def _invalid():
    return ValueError(bi(
        "水位・刻み・格子幅・変動幅の数値と単位（m）を確認してください。",
        "Check levels, step, cell size and vertical offset in metres.",
    ))


def _number(v):
    if isinstance(v, (bool, np.bool_)):
        raise _invalid()
    try:
        result = float(v)
    except (TypeError, OverflowError, ValueError) as exc:
        raise _invalid() from exc
    if not math.isfinite(result):
        raise _invalid()
    return result


def levels(low, high, step, target):
    """Include both bounds and the requested stage, including off-step H."""
    lo, hi, dx, at = map(_number, (low, high, step, target))
    if lo >= hi or dx <= 0:
        raise ValueError(bi(
            "下限水位 < 上限水位、刻み > 0 としてください。",
            "Use a lower level below the upper level and a positive step.",
        ))
    too_many = bi(
        "水位は指定水位を含め最大2001点です。刻みを広げてください。",
        "Up to 2001 levels including the target. Increase the step.",
    )
    # Decimal generation avoids moving an equality across a flat bed.
    with localcontext() as context:
        context.prec = 40
        a, b, inc = map(lambda n: Decimal(str(n)), (lo, hi, dx))
        if a + (MAX_LEVELS - 1) * inc < b:
            raise ValueError(too_many)
        values = []
        for i in range(MAX_LEVELS):
            d = a + i * inc
            if d >= b:
                break
            value = float(d)
            if value >= hi or (values and value <= values[-1]):
                raise _invalid()
            values.append(value)
    values.append(hi)
    if at not in values:
        if len(values) == MAX_LEVELS:
            raise ValueError(too_many)
        values.append(at)
        values.sort()
    return values


def _check(cancel):
    if cancel():
        raise ValueError(bi("中断しました。", "Cancelled."))


def _activate(z, support, seed, stages, cancel):
    """Return first wet stage index per cell, with len(stages) for dry.

    Process in order of the lowest accessible stage. A neighbour's own bed
    rank is independent of the incoming edge, so the first discovery gives
    its optimal activation rank. Padding blocks wraparound at grid edges.
    """
    n = len(stages)
    ranks = np.searchsorted(stages, z, side="right").astype(np.uint16)
    ranks[~support] = n
    source = np.pad(ranks, 1, constant_values=n)
    stride = source.shape[1]
    first = np.full(source.shape, n, dtype=np.uint16)
    bed = memoryview(source.ravel())
    wet = memoryview(first.ravel())
    pos = (seed[0] + 1) * stride + seed[1] + 1
    queues = [array("I") for _ in range(n)]
    if bed[pos] < n:
        wet[pos] = bed[pos]
        queues[wet[pos]].append(pos)
    count = 0
    for k, queue in enumerate(queues):
        # Same-stage neighbours appended here are visited by this loop.
        for p in queue:
            if count % 8192 == 0:
                _check(cancel)
            count += 1
            for j in (p - 1, p + 1, p - stride, p + stride):
                if wet[j] == n and bed[j] < n:
                    i = k if bed[j] <= k else bed[j]
                    wet[j] = i
                    queues[i].append(j)
    _check(cancel)
    return first[1:-1, 1:-1]


def _curve(z, support, seed, area, requested, target, u, cancel):
    # Uniform bed rise by u is equivalent to lowering H by u.
    nominal = np.asarray(requested)
    if u:
        def shift(amount):
            delta = Decimal(str(amount))
            return [float(Decimal(str(x)) + delta) for x in requested]

        lo, hi = shift(-u), shift(u)
    else:
        lo = hi = nominal
    stages = np.unique(np.concatenate((nominal, lo, hi)))
    if not np.isfinite(stages).all():
        raise _invalid()
    a, b, c = (np.searchsorted(stages, x) for x in (lo, nominal, hi))
    first = _activate(z, support, seed, stages, cancel)
    # Existing wet cells gain dH. New cells contribute H minus actual z.
    use = first < len(stages)
    indices = first[use]
    counts = np.bincount(indices, minlength=len(stages)).cumsum()
    gains = np.bincount(
        indices, weights=stages[indices] - z[use], minlength=len(stages)
    )
    gains[1:] += counts[:-1] * np.diff(stages)
    volumes = np.cumsum(gains * area)
    areas = counts * area
    i = requested.index(target)
    wet = first <= b[i]
    border = support & ~binary_erosion(support)
    valid_z = z[support]
    disconnected = support & (z < target) & ~wet
    return dict(
        area_m2=areas[b].tolist(), volume_m3=volumes[b].tolist(),
        area_min_m2=areas[a].tolist(), area_max_m2=areas[c].tolist(),
        volume_min_m3=volumes[a].tolist(), volume_max_m3=volumes[c].tolist(),
        target_m2=float(areas[b[i]]), target_m3=float(volumes[b[i]]),
        target_min_m3=float(volumes[a[i]]), target_max_m3=float(volumes[c[i]]),
        touch_boundary=bool(np.any(border & (first <= b[-1]))),
        touch_target=bool(np.any(border & wet)),
        touch_upper_scenario=bool(np.any(border & use)),
        disconnected_m2=int(disconnected.sum()) * area,
        z_min_m=float(valid_z.min()), z_max_m=float(valid_z.max()),
        seed_z_m=float(z[seed]),
    ), wet


def _comparison(series, i):
    if len(series) == 1:
        return None
    a, b = series
    loss = [x - y for x, y in zip(a["volume_m3"], b["volume_m3"])]
    pct = [100 * (v / x) if x > 0 else None
           for v, x in zip(loss, a["volume_m3"])]
    if not all(math.isfinite(v) for v in pct if v is not None):
        raise _invalid()
    return dict(
        loss_m3=loss, loss_pct=pct, target_loss_m3=loss[i],
        target_loss_pct=pct[i], active_loss_m3=a["active_m3"] - b["active_m3"],
        target_loss_min_m3=a["target_min_m3"] - b["target_max_m3"],
        target_loss_max_m3=a["target_max_m3"] - b["target_min_m3"],
    )


def _seed(seed, support, z):
    if seed is None:
        index = np.argmin(np.where(support, z, np.inf))
        return tuple(map(int, np.unravel_index(index, support.shape)))
    if (not isinstance(seed, (tuple, list)) or len(seed) != 2
            or any(isinstance(p, bool) or not isinstance(p, (int, np.integer))
                   or not 0 <= p < n for p, n in zip(seed, support.shape))
            or not support[tuple(seed)]):
        raise ValueError(bi(
            "湛水の起点を共通する有効セル内に指定してください。",
            "Choose a seed cell inside the shared valid area.",
        ))
    return tuple(map(int, seed))


def calculate(beds, mask, h, *, low, high, step, target, seed=None,
              uncertainty=0.0, cancel=lambda: False):
    """Return JSON-safe results and one target inundation mask per surface."""
    _check(cancel)
    low, high, step, target, h, u = map(
        _number, (low, high, step, target, h, uncertainty)
    )
    requested = levels(low, high, step, target)
    domain = np.asarray(mask)
    if (domain.ndim != 2 or domain.dtype != np.bool_
            or not 1 <= domain.size <= 1000000 or len(beds) not in (1, 2)):
        raise ValueError(bi(
            "同じ格子の領域と底面標高を1件または2件指定してください。",
            "Supply a domain and one or two bed surfaces on the same grid.",
        ))
    area = h * h
    if h <= 0 or area == 0 or u < 0 or not math.isfinite(area * domain.size):
        raise _invalid()
    surfaces = [np.asarray(z, dtype=float) for z in beds]
    support = domain.copy()
    coverage = []
    for z in surfaces:
        if z.shape != domain.shape or np.isinf(z).any():
            raise ValueError(bi(
                "格子の形状・標高値を確認してください。",
                "Check grid shape and bed elevations.",
            ))
        valid = np.isfinite(z)
        support &= valid
        coverage.append(int((valid & domain).sum()) * area)
    count = int(support.sum())
    if not count:
        raise ValueError(bi(
            "領域内に共通の有効な格子がありません。範囲を確認してください。",
            "No shared valid cells inside the domain. Check coverage.",
        ))
    cell = _seed(seed, support, surfaces[0])
    start, stop = requested.index(low), requested.index(high)
    series, inundated = [], []
    for z in surfaces:
        _check(cancel)
        try:
            with np.errstate(over="raise", invalid="raise"):
                row, wet = _curve(
                    z, support, cell, area, requested, target, u, cancel
                )
        except FloatingPointError as exc:
            raise _invalid() from exc
        volume = row["volume_m3"]
        row["active_m3"] = volume[stop] - volume[start]
        series.append(row)
        inundated.append(wet)
    total = int(domain.sum())
    _check(cancel)
    return dict(
        levels_m=requested, low_m=low, high_m=high, step_m=step,
        target_m=target, uncertainty_m=u, seed_rc=list(cell),
        seed_mode="lowest_A" if seed is None else "specified",
        support_m2=count * area, domain_m2=total * area,
        missing_m2=(total - count) * area, individual_support_m2=coverage,
        cell_m=h, adjacency=4, series=series,
        comparison=_comparison(series, requested.index(target)),
    ), inundated
