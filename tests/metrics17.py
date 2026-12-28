"""Analytic checks independent of the demonstration output."""

from benchmark17 import skill, trial, ARMS
import numpy as np


x = np.linspace(-1.0, 1.0, 21)
s = skill(x, x)
assert s["R2"] == 1 and np.isclose(s["r"], 1) and s["rmse_mm"] == 0
s = skill(x, x + 0.5)
assert np.isclose(s["r"], 1.0) and s["R2"] < 0.5
for key in ("rmse_mm", "mae_mm", "bias_mm"):
    assert np.isclose(s[key], 500)
s = skill(x, -x)
assert np.isclose(s["R2"], -3.0) and np.isclose(s["r"], -1.0)
s = skill(np.ones(4), np.ones(4))
assert np.isnan(s["R2"]) and np.isnan(s["r"])
obs = trial(("flat_change", 0.2, 0.2, 0))
rise = trial(("rise", 0.2, 0.2, 0))
assert len(obs) == len(ARMS) == 10
for a, b in zip(obs, rise):
    assert a["status"] == b["status"] == "ok"
    assert a["arm"] == b["arm"]
    for name in [
        "delta_mae_mm",
        "delta_bias_mm",
        "paired_R2",
        "abs_net_error_m2",
        "axis_rmse_m",
    ]:
        assert np.isclose(a[name], b[name]), name
    assert b["net_m2"] > a["net_m2"]
print("r, 1:1 R2, RMSE, MAE, bias, constants, 50 mm positive control OK")
