"""Independent gauge weighting, estimation, bias and spike diagnostics."""
from dataclasses import replace
from itertools import permutations
import json
import math
from pathlib import Path
import shutil

from water22 import BASE, ZONE, pack, rejected, test_dir, wm
from weights22 import series


def verify(rows, audit):
    assert audit["water_u_range_m"] == [
        f(row["water_u_m"] for row in rows) for f in (min, max)
    ]
    for row in rows:
        parts = json.loads(row["water_components"])
        assert all(len(h) == 64 and u > 0 for h, u in parts.items())
        assert math.isclose(row["water_u_m"], math.hypot(*parts.values()))
    json.dumps(audit, allow_nan=False)


def known(root):
    paths = [
        series(root, "A", [(0, 1.2), (300, 1.2), (300, 1.2), (600, 1.3)]),
        series(root, "B", [(300, 1.21), (600, 1.3)]),
        series(root, "C", [(300, 1.23)]),
    ]
    plain = pack(*paths)
    spec = replace(plain, mode="instrument", independent=True,
                   uncertainties_m=(.005, .01, .02), tolerance_m=.03)
    reports = []
    for idx in permutations(range(3)):
        cfg = replace(
            spec, sources=tuple(spec.sources[i] for i in idx),
            uncertainties_m=tuple(spec.uncertainties_m[i] for i in idx),
        )
        result = wm.load(cfg, ZONE)
        verify(result.observations, result.audit)
        reports.append(result.audit)
        assert result.audit["sha256"] == wm.digest(spec, ZONE)
    assert all(a == reports[0] for a in reports)
    first, second, third = result.observations
    assert first["water_u_m"] == .005
    assert math.isclose(second["upstream_level_m"], 1.2 + .07 / 21)
    assert math.isclose(second["water_u_m"], .02 / math.sqrt(21))
    assert third["upstream_level_m"] == 1.3
    assert math.isclose(third["water_u_m"], .01 / math.sqrt(5))
    assert len(json.loads(third["water_components"])) == 2
    assert result.audit["duplicate_rows"] == 1
    src = result.audit["sources"]
    assert [s["weight"] for s in src] == [1, .25, .0625]
    assert [s["accepted"] for s in src] == [3, 2, 1]
    eq = replace(plain, mode="equal", tolerance_m=.03)
    data = wm.load(eq, ZONE)
    assert data.audit["duplicate_rows"] == 2
    assert math.isclose(data.observations[1]["upstream_level_m"], 3.64 / 3)
    assert not any("water_u_m" in row for row in data.observations)
    for other in (plain, eq, replace(spec, tolerance_m=.04),
                  replace(spec, uncertainties_m=(.01, .005, .02)),
                  replace(plain, weights=(1, 1, 1), tolerance_m=.03)):
        assert wm.digest(spec, ZONE) != wm.digest(other, ZONE)
    for invalid in (0, -1, None, True, float("inf"), float("nan")):
        rejected(lambda: wm.check(replace(
            spec, uncertainties_m=(.01, invalid, .03)
        )))
    for bad in (replace(spec, independent=False),
                replace(spec, tolerance_m=.029),
                replace(spec, weights=(1, 2, 3)),
                replace(spec, uncertainties_m=(.01,)),
                replace(eq, mode="unexpected"),
                replace(eq, uncertainties_m=(1, 2, 3)),
                replace(spec, uncertainties_m=(1e-250, 1e100, .02))):
        rejected(lambda: wm.load(bad, ZONE), wm.Conflict)
    clone = root / "duplicate.xlsx"
    shutil.copyfile(paths[0], clone)
    copy = replace(spec, sources=pack(*paths[:2], clone).sources)
    rejected(lambda: wm.load(copy, ZONE), wm.Conflict)
    # Same readings after internal repeated rows are removed.
    clone.unlink()
    series(root, "duplicate", [(0, 1.2), (300, 1.2), (600, 1.3)])
    rejected(lambda: wm.load(copy, ZONE), wm.Conflict)
    print("typed standard uncertainties, duplicates, audit and equal mode")


def estimated(root):
    # Orthogonal sign sequences, with a shared rising stage and bias.
    # Duplicating the first row must not alter any sample variance.
    paths = []
    amplitudes = [.001, .002, .004, .008]
    for j, amp in enumerate(amplitudes):
        rows = []
        for i in range(32):
            value = 10 + .03 * i + (amp if i & (1 << j) else -amp)
            rows.append((15 * i, value + (.01 if j == 0 else 0)))
        paths.append(series(root, f"level{j}", rows + rows[:1], True))
    for n in (3, 4):
        spec = replace(pack(*paths[:n]), mode="estimate",
                       independent=True, tolerance_m=.02)
        result = wm.load(spec, ZONE)
        verify(result.observations, result.audit)
        diag = result.audit["diagnostics"]
        assert diag["common_count"] == 32
        assert diag["offset_count"] == n - 1
        assert result.audit["duplicate_rows"] == n
        assert diag["anomaly_count"] == 0
        for j, source in enumerate(result.audit["sources"]):
            expected = amplitudes[j] * math.sqrt(32 / 31)
            assert math.isclose(source["u_m"], expected)
            assert math.isclose(source["weight"], .25 ** j)
        assert not any(r["upstream_level_m"] for r in result.observations)
        assert wm.load(replace(
            spec, sources=spec.sources[::-1]
        ), ZONE).audit == result.audit
    err = rejected(lambda: wm.load(
        replace(spec, tolerance_m=.01), ZONE
    ), wm.Conflict)
    assert "conflicting_rows" in err.audit
    for size in (2, 29):
        short = series(root, f"short{size}", [(i * 15, 10 + i * .03)
                                              for i in range(size)], True)
        items = paths[:2] if size == 2 else paths[:2] + [short]
        bad = replace(spec, sources=pack(*items).sources)
        rejected(lambda: wm.load(bad, ZONE), wm.Conflict)
    # Perfectly dependent gauges give nonpositive corner estimates.
    same = [
        series(root, f"copy{j}", [(i * 15, 10 + i * .03 + j * .002)
                                  for i in range(32)], True)
        for j in range(3)
    ]
    bad = replace(spec, sources=pack(*same).sources)
    rejected(lambda: wm.load(bad, ZONE), wm.Conflict)
    # An extra, unmatched timestamp must not hide a copied calibration
    # series. In a four-corner fit even clones can have positive estimates.
    for shifted in (False, True):
        copies = []
        for j, bit in enumerate([0, 0, 1, 2]):
            offset = .001 if shifted and j == 1 else 0
            rows = [(i, 11 + .001 * i + offset +
                     (.005 if i & (1 << bit) else -.005)) for i in range(32)]
            if j == 1:
                rows.append((32, 11.045))
            copies.append(series(root, f"c{shifted}{j}", rows, True))
        bad = replace(spec, sources=pack(*copies).sources)
        rejected(lambda: wm.load(bad, ZONE), wm.Conflict)
        known = replace(bad, mode="instrument", uncertainties_m=(.001,) * 4)
        if shifted:
            assert wm.load(known, ZONE).audit["diagnostics"]["offset_count"]
        else:
            rejected(lambda: wm.load(known, ZONE), wm.Conflict)
    print("3/4-cornered hat, moving level, duplicates, variance checks")


def warnings(root):
    a = series(root, "biasA", [(i, 10.0) for i in range(50)], True)
    b = series(root, "biasB", [(i, 10.02 if i == 7 else 10.005)
                               for i in range(50)], True)
    spec = replace(pack(a, b), mode="instrument", independent=True,
                   uncertainties_m=(.001, .001), tolerance_m=.02)
    result = wm.load(spec, ZONE)
    diag = result.audit["diagnostics"]
    assert diag["offset_count"] == diag["anomaly_count"] == 1
    example, = diag["pairs"][0]["examples"]
    assert example["time_unix_ms"] == BASE + 7000
    assert math.isclose(example["diff_m"], -.02)
    assert result.observations[7]["water_level_el_m"] == 10.01
    assert result.observations[8]["water_level_el_m"] == 10.0025
    print("bias and spike flags preserve original readings")


if __name__ == "__main__":
    with test_dir() as tmp:
        directory = Path(tmp)
        known(directory)
        estimated(directory)
        warnings(directory)
        print("PASS auto23")
