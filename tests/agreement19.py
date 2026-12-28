"""Independent analytical cases. No survey data in these fixtures."""

import math
from types import SimpleNamespace
import numpy as np
from bathyassist_qgis import agreement as ag


def same(a, b):
    assert math.isclose(a, b, rel_tol=1.0e-11, abs_tol=1.0e-12), (a, b)


# Sampling extra stations on the same line cannot make one end count more.
for x in ([0.0, 1.0], [0.0, 0.001, 0.03, 0.07, 0.4, 1.0]):
    x = np.array(x)
    m = ag.measure(x, x, 1 - x, np.ones(x.size - 1, bool))
    for key, value in dict(
        pearson_r=-1,
        r2_ols=1,
        r2_identity_a=-3,
        slope=-1,
        intercept_m=1,
        bias_m=0,
        rmse_m=1 / math.sqrt(3),
        mae_m=0.5,
        max_abs_m=1,
    ).items():
        same(m[key], value)
    m = ag.measure(x, 99 + x, 99.1 + x, np.ones(x.size - 1, bool))
    same(m["pearson_r"], 1.0)
    same(m["r2_identity_a"], 0.88)
    same(m["bias_m"], 0.1)
    same(m["rmse_m"], 0.1)
m = ag.measure(
    [0, 1, 2, 3, 6],
    [0, 0, np.nan, 0, 0],
    [1, 1, np.nan, -2, -2],
    [True, False, False, True],
)
assert m["pearson_r"] is m["slope"] is m["r2_ols"] is None
assert m["r2_identity_a"] is None
assert m["runs"] == 2 and m["common_m"] == 4
same(m["bias_m"], -1.25)
same(m["mae_m"], 1.75)
same(m["rmse_m"], math.sqrt(13 / 4))
same(m["support_fraction"], 2 / 3)
m = ag.measure([0, 1], [0, 1], [2, 2], [True])
assert m["pearson_r"] is m["r2_ols"] is None and m["slope"] == 0
for x, b, ok in [
    ([0, 1], [0, 2], [False]),
    ([0, 0], [0, 1], [True]),
    ([0, 1], [1, np.nan], [True]),
]:
    try:
        ag.measure(x, [0, 1], b, ok)
        raise AssertionError("Invalid input was accepted")
    except ValueError:
        pass
a = SimpleNamespace(
    raw_s=np.array([-0.2, 0.1, 0.3, 0.45, 0.7, 0.9, 1.2]),
    left_offset_m=np.array([10.0, 0.2, -0.4, 3.0, 0.4, 0.3, 2.0]),
)
b = SimpleNamespace(
    raw_s=np.array([0.1, 0.7]), left_offset_m=np.array([0.5, -0.5])
)
pairs = ag.local_pairs(
    a,
    b,
    np.array([0.0, 0.3, 0.7, 0.9, 1.0]),
    np.array([-0.15, 0.15, 0.7, 0.9, 1.0]),
    np.array([True, False, True, False]),
    2.0,
)
assert pairs["a_n"].tolist() == [2, 2] and pairs["b_n"].tolist() == [1, 1]
same(pairs["mae_m"][0], 0.075)
same(pairs["mae_m"][1], 0.8)
same(pairs["offset_rms_m"][0], math.sqrt((0.10 + 0.25) * 0.5))
assert [ag.level(v, (75, 90)) for v in [None, 0.74, 0.75, 0.9, 1]] == [
    "empty",
    "none",
    "review",
    "high",
    "one_side",
]
assert ag.result(SimpleNamespace(context={"stage": "preview"}), 0) is None
assert ag.evaluate(None, None, {"status": "blocked"}, 0.5) is None
print("Analytical difference and coverage checks passed")
