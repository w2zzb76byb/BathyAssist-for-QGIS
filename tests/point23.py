"""Point-level water terms, interpolation support and bed propagation."""
from dataclasses import replace
import json
import math
from pathlib import Path

from bathyassist_qgis.engine import correction19 as engine
from bathyassist_qgis.engine.core import load_survey, sha_file
from water22 import BASE, ZONE, book, pack, read, rejected, test_dir, wm


def sounding(root, name, times):
    path = root / f"{name}.csv"
    path.write_text("".join(
        f"39,140,{0 if t == 100 else 2},15,{BASE + t * 1000 - 500}\n"
        for t in times
    ), encoding="utf8")
    return path


def correct(folder, paths, water, depth=None, method="linear", extra=()):
    args = [
        "--raw", *map(str, paths), "--water-method", method,
        "--out", str(folder), "--clock-offset-seconds", "0.5", *extra,
    ]
    return json.loads(engine.main(args, merged=water, depth_u_m=depth))


def check(root):
    a = book(root, "A", [0, 300, 900])
    b = book(root, "B", [300, 900], shift=.005)
    spec = replace(
        pack(a, b), mode="instrument", uncertainties_m=(.005, .01),
        independent=True, tolerance_m=.01,
    )
    merged = wm.load(spec, ZONE)
    times = [-1, 0, 100, 150, 300, 600, 900, 901]
    raw = sounding(root, "raw", times)
    ha, hb = sha_file(a), sha_file(b)
    u = math.hypot(.004, .002)
    for method in ("linear", "previous"):
        folder = root / method
        report = correct(folder, [raw], merged, .003, method)
        rows = read(folder / "depth_corrected_all.csv")
        assert len(rows) == len(times)
        assert load_survey(folder / "depth_corrected_all.csv").data.shape[
            0
        ] == len(times)
        obs = read(folder / "water_level_observations.csv")
        assert len(obs) == 3 and obs[0]["water_components"]
        assert math.isclose(float(obs[1]["water_u_m"]), u, rel_tol=1e-13)
        assert rows[0]["water_coverage"] == "outside_range"
        assert rows[5]["water_coverage"] == "gap"
        assert rows[7]["water_coverage"] == "outside_range"
        for i in (0, 5, 7):
            assert all(not rows[i][k] for k in (
                "water_terms", "water_u_m", "bed_water_u_m",
                "depth_u_m", "bed_u_m",
            ))
        assert rows[2]["water_u_m"] and not rows[2]["bed_water_u_m"]
        assert not rows[2]["bed_u_m"] and not rows[2]["depth_u_m"]
        for i, stamp in [(1, BASE), (4, BASE + 300000), (6, BASE + 900000)]:
            row = rows[i]
            terms = json.loads(row["water_terms"])
            assert set(terms) == {
                f"{h}@{stamp}" for h in ([ha] if i == 1 else [ha, hb])
            }
            assert math.isclose(float(row["water_u_m"]), .005 if i == 1 else u)
        mid = rows[3]
        terms = json.loads(mid["water_terms"])
        if method == "linear":
            expected = math.hypot(.005 / 2, u / 2)
            assert len(terms) == 3
            assert math.isclose(terms[f"{ha}@{BASE}"], .0025)
            assert math.isclose(terms[f"{ha}@{BASE + 300000}"], .002)
            assert math.isclose(terms[f"{hb}@{BASE + 300000}"], .001)
        else:
            expected = .005
            assert terms == {f"{ha}@{BASE}": .005}
        assert math.isclose(float(mid["water_u_m"]), expected, rel_tol=1e-13)
        assert float(mid["depth_u_m"]) == .003
        assert mid["water_u_m"] == mid["bed_water_u_m"]
        assert math.isclose(
            float(mid["bed_u_m"]), math.hypot(expected, .003), rel_tol=1e-13
        )
        info = report["point_uncertainty"]
        assert info["depth_u_m"] == .003 and info["method"] == method
        assert info["ranges"]["water_u_m"]["count"] == 5
        assert info["ranges"]["bed_u_m"]["count"] == 4
        points = read(folder / "qgis_depth_points.csv")
        assert points[1] == mid and len(points) == 4
    other = sounding(root, "raw2", [0, 150, 300])
    multi = root / "multiple"
    report = correct(multi, [raw, other], merged, 0)
    points = read(multi / "combined_qgis_depth_points.csv")
    assert len(points) == 7
    assert all(p["water_u_m"] == p["bed_u_m"] for p in points)
    assert points[1]["water_terms"] == points[5]["water_terms"]
    assert report["point_uncertainty"]["depth_u_m"] == 0
    assert "point_uncertainty" in report["files"][0]
    omitted = root / "omitted"
    correct(omitted, [other], merged, extra=("--sound-speed-correction",))
    first = read(omitted / "depth_corrected_all.csv")[0]
    assert first["bed_water_u_m"] and not first["bed_u_m"]
    rel = replace(spec, sources=pack(
        book(root, "C", [0, 300, 900], relative=True),
        book(root, "D", [300, 900], shift=.005, relative=True)
    ).sources)
    target = root / "relative"
    correct(target, [other], wm.load(rel, ZONE), .004)
    for row in read(target / "depth_corrected_all.csv"):
        assert row["water_u_m"] and row["water_terms"]
        assert not row["bed_u_m"] and not row["bed_water_u_m"]
    bad = root / "bad"
    for depth in (True, -1, float("nan"), float("inf")):
        rejected(lambda: correct(bad, [other], merged, depth))
    rejected(lambda: correct(bad, [other], None, .003))
    corrupt = replace(merged, observations=[
        dict(r, water_u_m=.5) for r in merged.observations
    ])
    rejected(lambda: correct(bad, [other], corrupt))
    assert not bad.exists()
    print("propagation, shared readings, gaps, blank EL and validation PASS")


if __name__ == "__main__":
    with test_dir() as tmp:
        check(Path(tmp))
