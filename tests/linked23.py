"""Analytic uncertainty bounds, 05, repeat windows and reduced export."""
from dataclasses import replace
import json
import math
from pathlib import Path
from types import SimpleNamespace

from water22 import DATUM, book, pack, rejected, test_dir, w, raw
from weights22 import series
from bathyassist_qgis import (
    bed_limit as bl, lod_ui, minlod, profiles, repeat, section_share,
)
from bathyassist_qgis.engine import core


def budget(values, depth=None):
    obj = bl.Budget()
    for vector in values:
        u = math.hypot(*vector)
        obj.add({
            "water_terms": json.dumps({
                "a" * 64 + f"@{i}": v
                for i, v in enumerate(vector) if v
            }),
            "water_u_m": u, "bed_water_u_m": u, "depth_u_m": depth,
            "bed_u_m": None if depth is None else math.hypot(u, depth),
        })
    return obj


def theory():
    a = budget([[.004, .002]])
    rejected(lambda: bl.linked([a, a]), minlod.LimitError)
    rejected(lambda: bl.linked([a, a], 0, 0), minlod.LimitError)
    rejected(lambda: bl.linked([a, a], -1, 2), minlod.LimitError)
    s = bl.linked([a, a], .003, .004)
    assert math.isclose(s["u_delta_m"], .005, rel_tol=1e-12)
    assert s["water_link"]["shared_floor_terms"] == 2
    x = [[.002, .003], [.004, .001]]
    y = [[.001, .002], [.003, .003]]
    s = bl.linked([budget(x, .002), budget(y, .001)])
    assert all(s["u_delta_m"] >= math.hypot(
        u[0] - v[0], u[1] - v[1], .002, .001
    ) for u in x for v in y)
    assert math.isclose(s["water_link"]["covariance_floor_m2"], .000004)
    print("Common terms, different weights, bounded covariance")


def trial(root):
    gauges = [
        series(root, f"sensor{n}", [
            (30 * i, 11 + i / 1000 + (u if i & (1 << n) else -u))
            for i in range(64)
        ], True) for n, u in enumerate((.001, .002, .004))
    ]
    spec = replace(pack(*gauges), mode="estimate", independent=True,
                   tolerance_m=.02)
    directory, m = w.run(
        root, "correct", raw, water=spec, datum=DATUM,
        correction={"depth_u_m": .002},
    )
    files = [directory / s["csv"] for s in m["surveys"]]
    expected = .004 * math.sqrt(64 / (63 * 21))
    for b in bl.pair(files):
        assert math.isclose(b.water, expected)
        assert b.count == 121
    pr = profiles.calculate(
        files, [r["date"] for r in m["surveys"]], DATUM, [39, 140],
        [core.Section("X1", [1, 10], [16, 10])],
        core.Settings(area_max_edge_m=5, area_radius_m=3),
        "area", [[-1, -1], [19, -1], [19, 24], [-1, 24]],
    )
    pr.context["survey_times"] = m["surveys"]
    assert pr.changes[0]["status"] == "computed"
    ctrl = lod_ui.Controls()
    ctrl.set_project(pr)
    ctrl.mode.setCurrentIndex(ctrl.mode.findData("linked"))
    setting = ctrl.value()
    assert math.isclose(setting["threshold_m"],
                        1.96 * math.sqrt(2 * (.002 ** 2 + expected ** 2)))
    ctrl.extra_a.setText(".003")
    assert ctrl.value()["threshold_m"] > setting["threshold_m"]
    ctrl.extra_a.clear()
    pr.context["minlod"] = ctrl.value()
    bl.verify(files, setting, lambda: False)
    wrong = dict(setting, threshold_m=.001)
    rejected(lambda: bl.verify(files, wrong, lambda: False), minlod.LimitError)
    target = profiles.export(pr, root)
    info = json.loads((target / "analysis.json").read_text("utf8"))
    assert info["minlod"]["settings"] == setting
    assert len(info["sections"][0]["minlod"]) == 5
    assert (target / "comparison/minlod/sensitivity.csv").is_file()
    summary = section_share._settings(info)
    assert summary["linked_input_bound"]
    assert "water_terms" not in json.dumps(summary)
    print("Estimated instrument u, 05 profiles and 5 factors",
          setting["threshold_m"])


def windows(root):
    files = [book(root, name, range(0, 1801, 300), shift=shift)
             for name, shift in (("A", 0), ("B", .005))]
    spec = replace(pack(*files), mode="instrument", independent=True,
                   uncertainties_m=(.005, .010), tolerance_m=.02)
    directory, m = w.run(
        root, "correct", raw[:1], water=spec, datum=DATUM,
        correction={"depth_u_m": .003, "version": 2},
    )
    p = directory / m["surveys"][0]["csv"]
    _, slices = repeat.split((p, (directory, m, 0)), [
        "090000", "090100", "090200", "090300",
    ])
    ctrl = lod_ui.Controls()
    ctrl.set_project(SimpleNamespace(surveys=slices))
    ctrl.mode.setCurrentIndex(ctrl.mode.findData("linked"))
    setting = ctrl.value()
    assert setting["water_link"]["valid_points"] == [13, 13]
    assert setting["water_link"]["shared_floor_terms"] == 2
    assert math.isclose(setting["u_delta_m"], math.sqrt(2) * .003)
    ctrl.set_project(None)
    rejected(ctrl.value, minlod.LimitError)
    print("05 same-day repeat windows: shared gauge uncertainty cancels")


if __name__ == "__main__":
    theory()
    with test_dir() as tmp:
        trial(Path(tmp))
        windows(Path(tmp))
