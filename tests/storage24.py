"""Check stage curves against analytic basins and independent flood fills."""
import json
import math

import numpy as np
from scipy.ndimage import binary_propagation

from bathyassist_qgis.engine import storage as st


def rejected(action):
    try:
        action()
    except ValueError:
        return
    raise AssertionError("Expected invalid storage request")


def flat():
    shape = (3, 4)
    mask = np.ones(shape, dtype=bool)
    a, b = np.full(shape, -2.), np.full(shape, -1.)
    result, wet = st.calculate(
        [a, b], mask, .5, low=-2, high=0, step=1, target=-.5,
        uncertainty=.1,
    )
    json.dumps(result, allow_nan=False)
    assert result["levels_m"] == [-2, -1, -.5, 0]
    old, new = result["series"]
    assert old["area_m2"] == [0, 3, 3, 3]
    assert old["volume_m3"] == [0, 3, 4.5, 6]
    assert new["volume_m3"] == [0, 0, 1.5, 3]
    assert old["active_m3"] == 6 and new["active_m3"] == 3
    assert old["touch_boundary"] and all(w.all() for w in wet)
    assert math.isclose(old["target_min_m3"], 4.2)
    assert math.isclose(old["target_max_m3"], 4.8)
    loss = result["comparison"]
    assert loss["target_loss_m3"] == loss["active_loss_m3"] == 3
    assert loss["loss_pct"][:2] == [None, 100]
    assert math.isclose(loss["target_loss_pct"], 100 * 2 / 3)
    assert math.isclose(loss["target_loss_min_m3"], 2.4)
    assert math.isclose(loss["target_loss_max_m3"], 3.6)
    reverse, _ = st.calculate(
        [b, a], mask, .5, low=-1, high=0, step=1, target=1,
    )
    assert reverse["comparison"]["target_loss_m3"] == -3
    assert reverse["series"][0]["active_m3"] == 3
    print("Uniform beds, effective storage, shared loss and vertical shifts")


def sill():
    bed = np.array([
        [8, 8, 8, 8, 8],
        [8, 0, 2, 1, 8],
        [8, 8, 8, 8, 0],
    ])
    mask = np.ones_like(bed, dtype=bool)
    report, wet = st.calculate(
        [bed], mask, 1, low=0, high=3, step=1, target=2, uncertainty=.1,
    )
    assert report["seed_rc"] == [1, 1]
    assert report["comparison"] is None and wet[0].sum() == 1
    row, = report["series"]
    assert row["volume_m3"] == [0, 1, 2, 6]
    assert row["area_m2"] == [0, 1, 1, 3]
    assert row["disconnected_m2"] == 2
    assert not row["touch_boundary"]
    assert math.isclose(row["target_max_m3"], 3.3)
    # Explicit seed in another pocket. Not diagonally connected.
    report, wet = st.calculate(
        [bed], mask, 1, low=0, high=3, step=1, target=3, seed=(2, 4),
    )
    assert wet[0].sum() == 1 and wet[0][2, 4]
    assert report["series"][0]["touch_boundary"]
    # A hole and a missing elevation both block the path on both beds.
    mask[1, 2] = False
    later = bed.astype(float)
    later[2, 4] = np.nan
    report, wet = st.calculate(
        [bed, later], mask, 1, low=1, high=3, step=2, target=3,
    )
    assert report["individual_support_m2"] == [14, 13]
    assert report["missing_m2"] == 1 and report["support_m2"] == 13
    assert wet[0].sum() == wet[1].sum() == 1
    assert report["series"][0]["touch_target"]
    print("Sill equality, isolated depression, diagonal, hole and NaN")


def reference():
    rng = np.random.default_rng(42)
    for _ in range(20):
        shape = (13, 19)
        z = rng.integers(-8, 12, shape).astype(float) / 4
        domain = rng.random(shape) > .1
        z[rng.random(shape) < .1] = np.nan
        info, wet = st.calculate(
            [z], domain, .5, low=-2, high=3, step=.25,
            target=.75, uncertainty=.125,
        )
        row, = info["series"]
        assert np.all(np.diff(row["volume_m3"]) >= 0)
        assert np.all(np.diff(row["area_m2"]) >= 0)
        seed = np.zeros(shape, dtype=bool)
        seed[tuple(info["seed_rc"])] = True
        for i, stage in enumerate(info["levels_m"]):
            for shift, label in ((0, ""), (-.125, "_min"), (.125, "_max")):
                height = stage + shift
                below = domain & (z < height)
                live = binary_propagation(seed & below, mask=below)
                area = live.sum() / 4
                volume = (height - z[live]).sum() / 4
                assert row["area" + label + "_m2"][i] == area
                assert row["volume" + label + "_m3"][i] == volume
                if height == .75:
                    assert np.array_equal(wet[0], live)
    print("Random terrains agree with independent 4-connected propagation")


def limits():
    assert st.levels(.1, .6, .2, .3) == [.1, .3, .5, .6]
    assert len(st.levels(0, 2, .001, 1)) == 2001
    for bad in ((1, 0, 1, 1), (0, 1, 0, .5), (0, 1, .1, np.nan),
                (0, 2, .001, 3), (0, 1, 1e-100, 0), (0, np.inf, 1, 0)):
        rejected(lambda: st.levels(*bad))
    z = np.arange(9.).reshape((3, 3))
    z[1, 1] = np.nan
    options = dict(beds=[z], mask=np.isfinite(z), h=1, low=0, high=3,
                   target=2, step=.1)
    for changes in [
        dict(h=0), dict(uncertainty=-1), dict(seed=(1, 1)), dict(beds=[]),
        dict(seed=(-1, 0)), dict(seed=(.5, 2)), dict(cancel=lambda: True),
        dict(mask=np.zeros_like(z, dtype=bool)), dict(beds=[z, z.ravel()]),
        dict(beds=[np.full_like(z, np.nan)]), dict(h=np.nan),
    ]:
        rejected(lambda: st.calculate(**dict(options, **changes)))
    print("Bounds, exact decimal levels, invalid requests and cancellation")


if __name__ == "__main__":
    flat()
    sill()
    reference()
    limits()
    print("PASS storage24")
