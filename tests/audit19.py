"""Independent CSV check for the eight synthetic reference runs.
Usage: python tests/audit19.py RUNS OUTPUT_FOLDER
Uses only Python's standard library. No plugin imports.
"""

from pathlib import Path
import sys
import csv
import json
import math
import statistics
from bisect import bisect_right


def read(name):
    with name.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def near(a, b, tol=1.0e-9):
    assert math.isclose(float(a), float(b), rel_tol=tol, abs_tol=tol), (
        a,
        b,
    )


class Curve:
    def __init__(self, f):
        self.rows = read(f)
        self.x = [float(v["s_m"]) for v in self.rows]

    def at(self, s):
        i = bisect_right(self.x, s) - 1
        assert 0 <= i < len(self.x) - 1
        r = self.rows[i]
        assert r["supported_to_next"] == "True"
        f = (s - self.x[i]) / (self.x[i + 1] - self.x[i])
        return (1 - f) * float(r["z_m"]) + f * float(
            self.rows[i + 1]["z_m"]
        )


def abs_integral(lo, hi, u, v):
    if u * v < 0:
        at = lo + (hi - lo) * (-u) / (v - u)
        return ((at - lo) * abs(u) + (hi - at) * abs(v)) / 2.0
    return (hi - lo) * (abs(u) + abs(v)) / 2.0


def verify(root, data):
    report = root / "comparison"
    stats = {r["section"]: r for r in read(report / "metrics.csv")}
    assert len(stats) == len(data["sections"])
    for seg in data["sections"]:
        uid = seg["section"]["id"]
        stem = seg["file"]
        row = stats[uid]
        m = seg["agreement"]
        for k, v in m.items():
            near(row[k], v)
        a, b = (Curve(root / f"{stem}_{j}_calc.csv") for j in (1, 2))
        changes = read(root / (stem + "_change.csv"))
        samples = []
        signed = absolute = maximum = 0.0
        knots = []
        for left, r in zip(changes, changes[1:]):
            if left["common_to_next"] != "True":
                continue
            start, end = float(left["s_m"]), float(r["s_m"])
            first, last = (
                float(left["after_minus_before_m"]),
                float(r["after_minus_before_m"]),
            )
            width = end - start
            half = width / 2.0
            knots.append((start, end, first, last))
            signed += width * (first + last) / 2.0
            absolute += abs_integral(start, end, first, last)
            maximum = max(maximum, abs(first), abs(last))
            # Integrate polynomials up to degree three by two-point Gauss
            # quadrature.
            for u in (-1, 1):
                s = (start + end) / 2.0 + u * half / math.sqrt(3.0)
                samples.append((a.at(s), b.at(s), half))
        length = math.fsum(h for _, _, h in samples)

        def mean(fn):
            return math.fsum(fn(x, y) * h for x, y, h in samples) / length

        xa, xb = mean(lambda x, y: x), mean(lambda x, y: y)
        va, vb = (
            mean(lambda x, y: (x - xa) ** 2),
            mean(lambda x, y: (y - xb) ** 2),
        )
        cov = mean(lambda x, y: (x - xa) * (y - xb))
        fit = cov / va
        corr = cov / math.sqrt(va * vb)
        mse = mean(lambda x, y: (x - y) ** 2)
        near(m["common_m"], length)
        near(
            m["support_fraction"],
            length / seg["change"]["reference_length_m"],
        )
        near(m["bias_m"], xb - xa)
        near(m["bias_m"], signed / length)
        near(m["rmse_m"], math.sqrt(mse))
        near(m["mae_m"], absolute / length)
        near(m["max_abs_m"], maximum)
        near(m["pearson_r"], corr)
        near(m["slope"], fit)
        near(m["intercept_m"], xb - fit * xa)
        near(m["r2_identity_a"], 1.0 - mse / va)
        near(
            m["r2_ols"],
            1.0 - mean(lambda x, y: (y - xb - fit * (x - xa)) ** 2) / vb,
        )
        pairs = read(report / (stem + "_pairs.csv"))
        for r in pairs:
            near(r["delta_m"], float(r["b_m"]) - float(r["a_m"]))
            near(
                r["ols_residual_m"],
                float(r["b_m"]) - xb - fit * (float(r["a_m"]) - xa),
            )
        assert [
            float(r["station_m"])
            for r in pairs
            if r["common_to_next"] == "True"
        ] == [k[0] for k in knots]
        positions = []
        for j, name in enumerate("ab", 1):
            used = [
                (float(r["station_m"]), float(r["left_offset_m"]))
                for r in read(root / f"{stem}_{j}_sampling.csv")
                if r["status"].startswith("used")
            ]
            positions.append(used)
            off = sorted(abs(v) for _, v in used)
            q = statistics.quantiles(off, n=100, method="inclusive")[94]
            near(row[name + "_offset_p95_m"], q)
            near(
                row[name + "_offset_rms_m"],
                math.sqrt(statistics.mean(v * v for v in off)),
            )
            near(
                row[name + "_imbalance"],
                abs(sum((v > 1e-6) - (v < -1e-6) for _, v in used))
                / len(used),
            )
        cells = read(report / (stem + "_offset_bins.csv"))
        near(m["offset_bins"], len(cells))
        dev, gap = [], []
        for c in cells:
            start, end = float(c["start_m"]), float(c["end_m"])
            accum = []
            for ps, key in zip(positions, "ab"):
                pts = [
                    off
                    for s, off in ps
                    if (start <= s < end or s == end == knots[-1][1])
                ]
                near(c[key + "_n"], len(pts))
                near(c[key + "_left_mean_m"], statistics.mean(pts))
                accum.append(statistics.mean(v * v for v in pts))
            dev.append(math.sqrt(statistics.mean(accum)))
            near(dev[-1], c["offset_rms_m"])
            total = 0.0
            for lo, hi, u, v in knots:
                left, r = max(lo, start), min(hi, end)
                if left < r:
                    total += abs_integral(
                        left,
                        r,
                        u + (v - u) * (left - lo) / (hi - lo),
                        u + (v - u) * (r - lo) / (hi - lo),
                    )
            gap.append(total / (end - start))
            near(c["mae_m"], gap[-1])
        near(m["offset_mae_r"], statistics.correlation(dev, gap))
        yield dict(
            section=uid,
            knots=len(pairs),
            intervals=len(knots),
            paired_bins=len(cells),
            r=corr,
            bias_m=xb - xa,
            mae_m=absolute / length,
            rmse_m=math.sqrt(mse),
            result="PASS",
        )


if __name__ == "__main__":
    src, dest = map(Path, sys.argv[1:3])
    rows = []
    for path in sorted(src.glob("*/sections_*/analysis.json")) + sorted(
        src.glob("*/repeat/sections_*/analysis.json")
    ):
        data = json.loads(path.read_bytes())
        case = path.resolve().relative_to(src.resolve()).parts[0]
        if data["context"]["windows"]:
            case += "_repeat"
        for row in verify(path.parent, data):
            rows.append(dict(case=case, **row))
    assert len(rows) == 26
    with (dest / "independent.csv").open(
        "w", encoding="utf-8-sig", newline=""
    ) as f:
        out = csv.DictWriter(f, fieldnames=rows[0])
        out.writeheader()
        out.writerows(rows)
    print(
        len(rows),
        "synthetic comparisons verified via CSV, including both window runs",
    )
