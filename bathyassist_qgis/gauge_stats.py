"""Estimate independent gauge noise and screen simultaneous readings.

An N-cornered hat estimates *random*, stationary errors from the variances
of synchronous differences. Means (including constant offsets) cancel in
the variance estimate but are retained in diagnostics. Assumptions and
method: https://tf.nist.gov/general/pdf/794.pdf
"""
import itertools
import math
import statistics

from .i18n import bi, tr as _t


MIN_COMMON = 30
AUTO = ("instrument", "estimate")


def _moments(values):
    n = len(values)
    mean = math.fsum(values) / n
    if n < 2:
        return mean, None
    variance = math.fsum((v - mean) ** 2 for v in values) / (n - 1)
    if not math.isfinite(variance):
        raise OverflowError
    return mean, variance


def _estimate(series, common, diag, cancel):
    """Solve all pair equations s²(i-j) = v_i + v_j by least squares."""
    if len(common) < MIN_COMMON:
        raise ValueError(bi(
            "自動推定には独立した全水位計で同時刻の観測が30時刻以上必要です。",
            "Estimation needs at least 30 times shared by all gauges.",
        ))
    if cancel():
        raise ValueError(_t("中断"))
    pairs = []
    summed = {i: [] for i in series}
    for i, j in itertools.combinations(series, 2):
        if cancel():
            raise ValueError(_t("中断"))
        a, b = series[i], series[j]
        _, v = _moments([a[t] - b[t] for t in common])
        pairs.append(dict(i=i, j=j, variance_m2=v))
        summed[i].append(v)
        summed[j].append(v)
    n = len(series)
    total = math.fsum(p["variance_m2"] for p in pairs) / (n - 1)
    estimates = [
        (math.fsum(values) - total) / (n - 2)
        for values in summed.values()
    ]
    diag.update(
        estimator="n_cornered_hat_ols", minimum_common=MIN_COMMON,
        common_pair_variances=pairs, estimated_variances_m2=estimates,
    )
    # Do not promote zero or roundoff-sized residuals to perfect sensors.
    scale = max(abs(s[t]) for s in series.values() for t in common)
    floor = max(total * 1e-12, (scale * 1e-14) ** 2)
    for pair in pairs:
        # A duplicated trace can have positive fitted variance when four
        # or more gauges are used. Test the actual calibration support.
        if pair["variance_m2"] <= floor:
            raise ValueError(bi(
                "共通時刻で差がほぼ一定です。独立性を確認してください。",
                "Nearly constant differences on calibration times. "
                "Check gauge independence.",
            ) + f" #{pair['i']}, #{pair['j']}")
    if any(v <= floor or not math.isfinite(v) for v in estimates):
        raise ValueError(bi(
            "推定分散が非正または数値的に不安定です。独立性・同期・観測数を確認し、"
            "必要なら既知の標準不確かさを使ってください。",
            "Nonpositive or unstable variance. Check independence, timing "
            "and sample size, or supply known standard uncertainties.",
        ))
    return [math.sqrt(v) for v in estimates]


def _pair(i, j, a, b, reports):
    times = sorted(a.keys() & b.keys())
    n = len(times)
    if not n:
        return
    values = [a[t] - b[t] for t in times]
    mean, variance = _moments(values)
    sd = math.sqrt(variance) if variance is not None else None
    expected = math.hypot(
        reports[i].get("u_m", 0.0), reports[j].get("u_m", 0.0)
    )
    if not math.isfinite(3 * expected):
        raise OverflowError
    # Heuristic flags only. Neither infer significance nor change readings.
    floor = max(max(abs(a[t]), abs(b[t])) for t in times) * 1e-14
    offset = n >= 5 and (
        abs(mean) > max(floor, 3 * max(sd, expected) / math.sqrt(n))
    )
    if n >= 5:
        centre = statistics.median(values)
        mad = statistics.median(abs(x - centre) for x in values)
        threshold = max(floor, 3 * max(mad * 1.4826, expected))
    else:
        centre = 0.0
        threshold = max(floor, 3 * expected) if expected else None
    count = 0
    examples = []
    if threshold is not None:
        for time, diff in zip(times, values):
            if abs(diff - centre) > threshold:
                count += 1
                if len(examples) < 5:
                    examples.append(dict(time_unix_ms=time, diff_m=diff))
    return dict(
        i=i, j=j, count=n, mean_diff_m=mean, sd_diff_m=sd, offset=offset,
        pair_u_m=expected or None, anomaly_count=count,
        anomaly_center_m=centre, anomaly_threshold_m=threshold,
        examples=examples,
    )


def calibrate(series, reports, audit, field, cancel):
    """Series and reports share the deterministic, 1-based source IDs."""
    common = set(next(iter(series.values())))
    for values in series.values():
        common.intersection_update(values)
    pairs = []
    diag = dict(
        common_count=len(common), field=field, pairs=pairs,
        offset_count=0, anomaly_count=0, automatic_bias_correction=False,
    )
    audit["diagnostics"] = diag
    mode = audit["weighting"]
    if mode in AUTO:
        for i, j in itertools.combinations(series, 2):
            if cancel():
                raise ValueError(_t("中断"))
            if (reports[i]["sha256"] == reports[j]["sha256"]
                    or (len(series[i]) > 1 and series[i] == series[j])):
                raise ValueError(bi(
                    "同じ水位記録は独立した水位計として扱えません。",
                    "Duplicate water series cannot be independent gauges.",
                ) + f" #{i}, #{j}")
        if mode == "estimate":
            u = _estimate(series, sorted(common), diag, cancel)
        else:
            u = [s["u_m"] for s in reports.values()]
        # Scale by a common constant to avoid overflowing reciprocal squares.
        scale = min(u)
        for source, value in zip(reports.values(), u):
            weight = (scale / value) ** 2
            if not weight:
                raise OverflowError
            source.update(u_m=value, weight=weight)
        audit.update(
            independent=True, weight_rule="(min_u / u_i)^2",
            uncertainty_model="independent_random_errors",
        )
    for i, j in itertools.combinations(series, 2):
        if cancel():
            raise ValueError(_t("中断"))
        pair = _pair(i, j, series[i], series[j], reports)
        if pair:
            if (mode == "instrument" and pair["count"] >= MIN_COMMON
                    and pair["mean_diff_m"] == 0 and pair["sd_diff_m"] == 0):
                raise ValueError(bi(
                    "30時刻以上の重なりがすべて同値です。水位計の独立性を確認してください。",
                    "Identical readings over at least 30 shared times. "
                    "Check gauge independence.",
                ) + f" #{i}, #{j}")
            pairs.append(pair)
            diag["offset_count"] += int(pair["offset"])
            diag["anomaly_count"] += pair["anomaly_count"]
