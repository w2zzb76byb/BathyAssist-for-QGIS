"""Summarise paired trials. Resample whole replicate IDs, never grid points."""

from pathlib import Path
from collections import defaultdict
import sys
import csv

import numpy as np

root = Path(sys.argv[1])
with (root / "trials.csv").open(encoding="utf-8-sig") as f:
    rows = list(csv.DictReader(f))
lookup = defaultdict(dict)
for r in rows:
    if r["case"] == "flat_change" and r.get("paired_R2"):
        lookup[(r["rep"], r["sigma_m"], r["missing_pct"])][r["arm"]] = r
ids = sorted(set(t[0] for t in lookup), key=int)
index = np.random.default_rng(1717).integers(
    len(ids), size=(5000, len(ids))
)
out = []
for arm in next(iter(lookup.values())):
    for k in (
        "axis_rmse_m",
        "rmse_mm",
        "R2",
        "abs_net_error_m2",
        "delta_mae_mm",
    ):
        key = "paired_" + k
        cols = [
            [
                float(a[arm][key]) - float(a["parallel"][key])
                for t, a in lookup.items()
                if t[0] == seed
            ]
            for seed in ids
        ]
        sums = np.array([sum(d) for d in cols])
        counts = np.array([len(d) for d in cols])
        change = sums[index].sum(axis=1) / counts[index].sum(axis=1)
        low, high = np.quantile(change, [0.025, 0.975])
        out.append(
            dict(
                arm=arm,
                ref="parallel",
                metric=k,
                pairs=sum(counts),
                replicates=len(ids),
                mean_diff=sum(sums) / sum(counts),
                lo=low,
                hi=high,
            )
        )
with (root / "paired.csv").open("w", encoding="utf-8-sig", newline="") as f:
    writer = csv.DictWriter(f, list(out[0]))
    writer.writeheader()
    writer.writerows(out)
