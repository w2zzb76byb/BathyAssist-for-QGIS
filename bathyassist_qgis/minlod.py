"""Uniform vertical detection limit on existing common support.

A threshold filters changes. It does not estimate a confidence interval on a
budget or correct a datum. No point, section, cell or survey is relocated.
"""

import csv
import math
from pathlib import Path


from .i18n import bi


LEVELS = (0.0, 0.5, 1.0, 1.5, 2.0)


class LimitError(ValueError):
    """Local, user-correctable validation failure without file details."""


def number(value, name):
    try:
        v = float(value)
        if math.isfinite(v):
            return v
    except (ValueError, TypeError, OverflowError):
        pass
    raise LimitError(
        name
        + bi(" に数値を入力してください。", " requires a finite number.")
    )


def setting(manual=None, *, a=None, b=None, rho=0.0, k=1.96, basis=""):
    """Build a JSON-safe, self-describing setting. Zero manual means off."""
    if manual is not None:
        t = number(manual, "minLoD")
        if t < 0:
            raise LimitError(
                bi(
                    "閾値は0以上の値を指定してください。",
                    "Threshold must be nonnegative.",
                )
            )
        if not t:
            return None
        fields = dict(mode="manual")
    else:
        a, b = number(a, "uA"), number(b, "uB")
        rho, k = number(rho, "ρ"), number(k, "k")
        if a < 0 or b < 0 or k <= 0 or not -1 <= rho <= 1:
            raise LimitError(
                bi(
                    "uA・uB は0以上、k は正、ρ は −1〜1 で指定してください。",
                    "Use uA and uB ≥ 0, k > 0 and −1 ≤ ρ ≤ 1.",
                )
            )
        # Stable for similar uncertainties and nearly perfectly correlated
        # errors.
        u = math.hypot(
            a - b, math.sqrt(2 * (1 - rho)) * math.sqrt(a) * math.sqrt(b)
        )
        t = k * u
        fields = dict(
            mode="propagated", u_a_m=a, u_b_m=b, rho=rho, k=k, u_delta_m=u
        )
    if t <= 0 or not math.isfinite(t * 2000):
        raise LimitError(
            bi(
                "差の検出限界が正の有限値になるように設定してください。",
                "The resulting threshold must be positive and finite.",
            )
        )
    return dict(
        **fields,
        threshold_m=t,
        basis=str(basis).strip(),
        rule="retain full signed B - A where |B - A| > threshold",
        support="shared only",
        scope="uniform vertical limit, no budget confidence interval",
    )


def levels(t):
    return [(ratio, ratio * t) for ratio in LEVELS]


def pieces(change, t):
    """Split supported linear differences exactly where they meet ±t."""
    x, z = change["s_m"], change["delta_z_m"]
    for i, ok in enumerate(change["valid_intervals"]):
        if not ok:
            continue
        a, b, p, q = map(float, (x[i], x[i + 1], z[i], z[i + 1]))
        if not (a < b and all(map(math.isfinite, (a, b, p, q)))):
            raise ValueError("Invalid supported profile interval")
        left, lo = a, p
        for level in (-t, t) if q > p else (t, -t):
            if min(p, q) < level < max(p, q):
                right = a + (b - a) * ((level - p) / (q - p))
                if right > left:
                    yield (
                        left,
                        right,
                        lo,
                        level,
                        (
                            1
                            if max(lo, level) > t
                            else -1
                            if min(lo, level) < -t
                            else 0
                        ),
                    )
                left, lo = right, level
        if b > left:
            yield (
                left,
                b,
                lo,
                q,
                (1 if max(lo, q) > t else -1 if min(lo, q) < -t else 0),
            )


def section(change, spec):
    if not spec or not change or change.get("status") != "computed":
        return None
    rows = []
    for factor, t in levels(spec["threshold_m"]):
        lengths = [0.0, 0.0, 0.0]
        volumes = [0.0, 0.0, 0.0]
        for x0, x1, v0, v1, code in pieces(change, t):
            lengths[code] += x1 - x0
            if code:
                volumes[code] += abs((x1 - x0) * 0.5 * (v0 + v1))
        rows.append(
            dict(
                factor=factor,
                threshold_m=t,
                common_m=sum(lengths),
                deposit_m=lengths[1],
                erosion_m=lengths[-1],
                within_m=lengths[0],
                deposit_m2=volumes[1],
                erosion_m2=volumes[-1],
                net_m2=volumes[1] - volumes[-1],
            )
        )
    return rows


def table(path, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def write_fragments(path, change, spec):
    t = spec["threshold_m"]
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        w = csv.writer(stream)
        w.writerow(
            (
                "from_m",
                "to_m",
                "delta_start_m",
                "delta_end_m",
                "threshold_m",
                "class_interior",
                "retained_signed_m2",
                "lower_start_m",
                "upper_start_m",
                "lower_end_m",
                "upper_end_m",
            )
        )
        for x, y, a, b, code in pieces(change, t):
            w.writerow(
                [
                    x,
                    y,
                    a,
                    b,
                    t,
                    code,
                    (y - x) * (a + b) * 0.5 if code else 0.0,
                    a - t,
                    a + t,
                    b - t,
                    b + t,
                ]
            )


def surface(folder, delta, h, spec, cancel):
    """Report the base grid at five limits, without changing its support."""
    from .engine.surface import integrate

    rows = []
    for factor, t in levels(spec["threshold_m"]):
        if cancel():
            raise ValueError(bi("中断しました。", "Cancelled."))
        rows.append(
            dict(factor=factor, threshold_m=t, **integrate(delta, h, t))
        )
    dest = Path(folder) / "minlod"
    dest.mkdir()
    table(dest / "sensitivity.csv", rows)
    return dict(
        settings=spec,
        scenarios=rows,
        codes={
            "1": "deposition",
            "-1": "erosion",
            "0": "within",
            "null": "unsupported",
        },
    )
