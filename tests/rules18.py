"""Asymmetric projections, width provenance, inclusion boundaries and
overlaps."""

import numpy as np

from bathyassist_qgis import plan_audit as audit
from bathyassist_qgis.plan import Plan, Rule, fit, verified_widths
from bathyassist_qgis.engine.core import to_xy


def reject(fn):
    try:
        fn()
    except ValueError:
        return
    raise AssertionError("Expected refusal")


rows = [
    dict(
        id=str(i),
        group="AABB"[i],
        date=str(i % 2),
        ab=[[a, y], [b, y]],
        p95_cross_m=0.25 if y == 0 else 2.0,
    )
    for i, (a, b, y) in enumerate(
        [(0, 12, 0), (3, 13, 0), (1, 17, 10), (2, 17, 10)]
    )
]
for parallel in (True, False):
    for mode, bounds in (
        ("common", [[3, 12], [2, 17]]),
        ("shortest", [[3, 12], [5, 14]]),
    ):
        cfg = Plan(
            length=Rule(mode),
            band=Rule("auto"),
            per_section=True,
            auto_floor_m=0.5,
            auto_cap_m=1.5,
        )
        values = sorted(
            fit(rows, cfg, end=2, parallel=parallel),
            key=lambda r: r["group"],
        )
        for r, span in zip(values, bounds):
            np.testing.assert_allclose(
                sorted(np.array(r["ab"])[:, 0]), span, atol=1e-8
            )
            assert r["outside_common_m"] < 1e-8
        assert [r["half_m"] for r in values] == [0.5, 1.5]
        assert values[0]["auto_raised"] and values[1]["auto_clipped"]
for arg in (
    dict(length=Rule("common", percent=99)),
    dict(band=Rule("shortest")),
    dict(auto_floor_m=2, auto_cap_m=1),
    dict(spacing=Rule("common")),
):
    reject(lambda: fit(rows, Plan(**arg)))

a = dict(
    axis=[1.0, 0.0], ab=[[0.0, 0.0], [10.0, 0.0]], length_m=10.0, half_m=1.0
)
pts = np.array(
    [
        [-3.0, 1.0],
        [0.0, 0.0],
        [10.0, -1.0],
        [13.0, 0.000001],
        [13.00001, 0.0],
        [1.0, -1.00001],
        [-3.00001, 0.0],
        [8.0, 0.3],
    ]
)
assert audit.classify(a, pts, 3)[0].tolist() == [1, 2, 2, 1, 0, 0, 0, 2]
assert audit.estimate(a, pts, 3) == dict(
    possible=5,
    bracket=2,
    left=2,
    axis=2,
    right=1,
    one_side=False,
    imbalance=0.2,
)
assert audit.estimate(a, pts[:0], 3)["imbalance"] is None
assert audit.estimate(a, pts[2:3], 3)["one_side"]
assert not audit.overlapping_bands([a, dict(a, half_m=None)])
assert audit.overlapping_bands(
    [a, dict(a, ab=[[0.0, 2.0], [10.0, 2.0]])]
) == {0, 1}
b = dict(a, ab=[[12.0, -5.0], [12.0, 5.0]], axis=[0, 1])
assert not audit.overlapping_bands([a, b])
assert audit.overlapping_bands([a, b], gap=1) == {0, 1}

origin = [10.0, -150.0]
ab = [
    ("A", [[10.0, -150.0], [10.0, -149.9999]]),
    ("B", [[10.0, -150.0], [10.0001, -150.0]]),
]
details = [
    (
        uid,
        dict(
            origin_lat_lon=origin,
            plan=dict(
                ab=to_xy(ll, origin).tolist(), half_m=1.0 + j, rules={}
            ),
        ),
    )
    for j, (uid, ll) in enumerate(ab)
]
reject(lambda: verified_widths(details, ab))
for _, info in details:
    info["plan"]["rules"]["per_section"] = True
assert verified_widths(details, ab) == {"A": 1.0, "B": 2.0}
ab[0][1][0][0] += 0.00001
reject(lambda: verified_widths(details, ab))
print("Projection, bounds, overlap, membership and edited endpoints OK")
