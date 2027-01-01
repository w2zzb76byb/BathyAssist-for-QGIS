"""Optional weighting, source attribution and exact-time decision rules."""
from dataclasses import replace
from itertools import permutations
from pathlib import Path

from water22 import (
    BASE, DATUM, DAY, ZONE, app, book, data, pack, raw, read, rejected,
    run, test_dir, w, water_ui, wm, write_water,
)


def series(root, name, values, el_only=False):
    dest = root / (name + ".xlsx")
    write_water(dest, [
        [DAY, (32400 + t) / 86400, *vals] for t, *vals in values
    ], el_only)
    return dest


def check_numeric(root):
    left = series(root, "A", [
        (0, 1, 11), (300, 1.1, 11.1), (300, 1.1, 11.1),
    ])
    right = series(root, "B", [
        (300, 1.12, 11.12), (600, 1.2, 11.2)
    ])
    strict = pack(left, right)
    rejected(lambda: wm.load(strict, ZONE), wm.Conflict)
    spec = replace(strict, weights=(1, 3), tolerance_m=0.02)
    result = wm.load(spec, ZONE)
    records = result.observations
    assert [x["time_unix_ms"] for x in records] == [
        BASE, BASE + 300000, BASE + 600000
    ]
    assert [x["water_level_el_m"] for x in records] == [11, 11.115, 11.2]
    assert records[1]["upstream_level_m"] == 1.115
    report = result.audit
    assert report["sha256"] == wm.digest(spec, ZONE)
    assert report["weighted_count"] == report["duplicate_rows"] == 1
    group, = report["weighted_observations"]
    assert [x["used"] for x in group["inputs"]] == [True, False, True]
    assert [x["source_excel_row"] for x in group["inputs"]] == [3, 4, 2]
    assert [x["weight"] for x in group["inputs"]] == [1, 1, 3]
    assert group["water_merge_id"] == records[1]["water_merge_id"] == 1
    assert group["water_level_el_m"] == 11.115
    assert "11.115" in water_ui.summary(report)
    assert all(s["accepted"] + s["duplicates"] == s["rows"]
               for s in report["sources"])
    expected = series(root, "reference", [
        (0, 1, 11), (300, 1.115, 11.115), (600, 1.2, 11.2),
    ])
    for method in (1, 2):
        merged = run(root, spec, method, raw[:1])
        assert data(merged) == data(run(root, expected, method, raw[:1]))
        directory, receipt = merged
        saved = w.read(directory / "water_merge.json")
        assert saved == receipt["water"] == w.water_info(spec, ZONE)
        csv = read(next(directory.rglob("water_level_observations.csv")))
        assert csv[0]["water_source_id"] and not csv[0]["water_merge_id"]
        assert csv[1]["water_merge_id"] == "1"
        assert not csv[1]["source_excel_row"] and not csv[1]["water_source_id"]
    for bad in [
        replace(spec, weights=(1, 2)), replace(spec, tolerance_m=0.03), strict,
    ]:
        assert wm.digest(spec, ZONE) != wm.digest(bad, ZONE)
        hashes = [w.sha(raw[0]), wm.digest(spec, ZONE)]
        rejected(lambda: run(root, bad, surveys=raw[:1], expected=hashes))
    # A copied row is not an additional vote. Keep its highest weight.
    copy = series(root, "C", [(300, 1.1, 11.1)])
    reports = []
    for ordering in permutations([(left, 1), (right, 3), (copy, 9)]):
        paths, weights = zip(*ordering)
        item = replace(pack(*paths), weights=weights, tolerance_m=0.02)
        resolved = wm.load(item, ZONE)
        assert resolved.observations[1]["water_level_el_m"] == 11.105
        assert resolved.audit["duplicate_rows"] == 2
        reports.append(resolved.audit)
    assert all(r == reports[0] for r in reports)
    # Extreme weights must not produce infinities when summed.
    large = wm.load(replace(spec, weights=(1e308, 1e308)), ZONE)
    assert large.observations[1]["water_level_el_m"] == 11.11
    # A tolerance is a range over the entire group, not pairwise agreement.
    high = series(root, "high", [(300, 1.13, 11.13)])
    bad = replace(pack(left, right, high), weights=(1, 9, 1), tolerance_m=.02)
    err = rejected(lambda: wm.load(bad, ZONE), wm.Conflict)
    assert err.audit["status"] == "rejected"
    assert [r[3] for r in err.audit["conflicting_rows"]] == [11.1, 11.13]
    triple = replace(bad, weights=(1, 3, 6), tolerance_m=0.03)
    assert wm.load(triple, ZONE).observations[1]["water_level_el_m"] == 11.124
    # Check both fields even if the observed absolute heights agree.
    mismatch = series(root, "mismatch", [(300, 1.105, 11.1)])
    bad = replace(pack(left, mismatch), weights=(1, 1), tolerance_m=.003)
    rejected(lambda: wm.load(bad, ZONE), wm.Conflict)
    # A matching elevation-only copy cannot cast a vote for a gauge reading.
    same = series(root, "same", [(300, 11.1)], True)
    rel = replace(pack(left, mismatch, same), weights=(1, 3, 100),
                  tolerance_m=0.005)
    item = wm.load(rel, ZONE)
    assert item.observations[1]["upstream_level_m"] == 1.10375
    assert "1.10375" in water_ui.summary(item.audit)
    # Never average within a workbook.
    own = series(root, "own", [(300, 1.1, 11.1), (300, 1.101, 11.101)])
    bad = replace(pack(left, own), weights=(1, 1), tolerance_m=.03)
    rejected(lambda: wm.load(bad, ZONE), wm.Conflict)
    # The tolerance never bypasses the gauge-zero guard.
    shifted = series(root, "shifted", [(300, 1.1, 11.12)])
    bad = replace(pack(left, shifted), weights=(1, 1), tolerance_m=1)
    rejected(lambda: wm.load(bad, ZONE), wm.Conflict)
    return spec


def check_formats(root):
    alt = series(root, "elevation", [(0, 11.02), (600, 11.22)], True)
    other = series(root, "relativeAndEL", [(0, 1, 11), (600, 1.2, 11.2)])
    mixed = replace(pack(alt, other), weights=(1, 3), tolerance_m=.02)
    directory, m = run(root, mixed, surveys=raw[:1])
    assert m["water"]["weighted_count"] == 2
    assert m["water"]["gaps"] == [[BASE, BASE + 600000]]
    assert m["surveys"][0]["success"] == 2
    assert water_ui.summary(m["water"])
    obs = read(next(directory.rglob("water_level_observations.csv")))
    assert [r["water_level_el_m"] for r in obs] == ["11.005", "11.205"]
    assert not any(r["upstream_level_m"] for r in obs)
    left = book(root, "relative", [0, 300], relative=True)
    right = series(root, "relative2", [(300, 1.04), (600, 1.06)])
    spec = replace(pack(left, right), weights=(1, 1), tolerance_m=.01)
    directory, m = run(root, spec, surveys=raw[:1])
    assert m["water"]["weighted_count"] == 1
    obs = read(next(directory.rglob("water_level_observations.csv")))
    assert obs[1]["upstream_level_m"] == "1.035"
    assert not obs[1]["water_level_el_m"]
    adjacent = book(root, "differentTime", [300.001, 600], relative=True)
    separate = replace(spec, sources=pack(left, adjacent).sources)
    info = w.water_info(separate, ZONE)
    assert info["weighted_count"] == 0 and info["rows"] == 4
    bad = replace(spec, sources=pack(left, alt).sources)
    rejected(lambda: wm.load(bad, ZONE), wm.Conflict)


def check_editor(spec):
    for value in (-1, 0, float("inf"), float("nan")):
        rejected(lambda: wm.check(replace(spec, tolerance_m=value)))
        rejected(lambda: wm.check(replace(spec, weights=(value, 1))))
    for group in ((), (1,), (1, 2, 3)):
        rejected(lambda: wm.check(replace(spec, weights=group)))
    dates = (spec.sources[0], (spec.sources[1][0], "other"))
    rejected(lambda: wm.check(replace(spec, sources=dates)))
    d = water_ui.Editor(None, None, DATUM, "")
    assert not d.weighted.isChecked() and d.grid.isColumnHidden(2)
    for path, name in spec.sources:
        d.add(path, name)
    d.seconds.setText("300")
    d.confirmed.setChecked(True)
    d.weighted.setChecked(True)
    assert not d.confirmed.isChecked() and not d.grid.isColumnHidden(2)
    d.apply()
    assert d.error.text()
    d.tolerance.setText("0.02")
    d.confirmed.setChecked(True)
    d.grid.item(1, 2).setText("3")
    assert not d.confirmed.isChecked()
    d.confirmed.setChecked(True)
    d.apply()
    assert d.result_set == spec
    d.close()
    d = water_ui.Editor(None, spec, DATUM, "")
    assert d.weighted.isChecked() and d.tolerance.text() == "0.02"
    assert float(d.grid.item(1, 2).text()) == 3
    d.weighted.setChecked(False)
    d.confirmed.setChecked(True)
    d.apply()
    assert d.result_set == wm.WaterSet(spec.sources, 300)
    assert water_ui.label(spec) != water_ui.label(d.result_set)
    d.close()
    app.processEvents()


if __name__ == "__main__":
    with test_dir() as directory:
        home = Path(directory) / "加重平均"
        home.mkdir()
        example = check_numeric(home)
        check_formats(home)
        check_editor(example)
        print("PASS relative weights and strict fallback")
