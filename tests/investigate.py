"""Synthetic only. Change triangulation sensitivity \
without changing production code."""

import numpy as np
from pathlib import Path
from bathyassist_qgis.engine import core, surface as sf

data = [
    sf.read_area(
        core.load_survey(Path("demo") / ("area_" + k + ".csv"), "area"),
        [10.0, -150.0],
    )
    for k in ("before", "after")
]
opt = sf.Options(h=0.5, edge=3, radius=1.5)


def calc(items):
    q, shape, z, mask, s = sf.grid(items, opt, [], [])
    delta = z[1] - z[0]
    tot = sf.integrate(delta, opt.h, 0)
    tris = [
        set(
            tuple(sorted(map(tuple, t)))
            for t in x.xy[x.tri.simplices].round(5)
        )
        for x in s
    ]
    return (
        delta,
        np.array([tot[k] for k in ("deposit_m3", "erosion_m3", "net_m3")]),
        tris,
    )


base, values, tri = calc(data)
for n in range(4):
    rng = np.random.default_rng(n)
    items = []
    for xy, stats, *rest in data:
        ix = np.arange(len(xy))
        if n == 1:
            ix = ix[::-1]
        elif n == 2:
            rng.shuffle(ix)
        elif n >= 3:
            xy = xy + rng.normal(0, 10 ** (n - 14), xy.shape)
        items.append((xy[ix], stats[ix], *rest))
    d, v, t = calc(items)
    print(
        n,
        "triangles replaced",
        [len(a - b) for a, b in zip(tri, t)],
        "mask changes",
        sum(np.isfinite(base) != np.isfinite(d)),
        "cells >1e-9",
        sum(abs(base - d) > 1e-9),
        "max",
        np.nanmax(abs(base - d)),
        "totals",
        v,
        "display",
        *[f"{x:.3f}" for x in v],
    )
