"""Synthetic contract checks. Run from the local installer in run_tests.py."""

from test_dirs import test_dir

import csv
from pathlib import Path
from unittest.mock import patch
from osgeo import ogr
from bathyassist_qgis import workflow as w, import_tools as io
from bathyassist_qgis.engine import observations as obs


def reject(fn):
    try:
        fn()
    except ValueError:
        return
    raise AssertionError("expected rejection")


def input_quality(root):
    header = "latitude,longtitude,depth,temperature,time"
    reject(lambda: obs.infer((header + ",longitude").split(",")))
    reject(lambda: obs.infer((header + ",gps_valid").split(",")))
    coords = [
        ",",
        ",140",
        "39,",
        "inf,140",
        "no,",
        "91,140",
        "0,0",
        "39,140",
    ]
    source = root / "device.csv"
    source.write_text(
        header
        + "\n"
        + "".join(
            f"{xy},1.5,20,{1796083200000 + n}\n"
            for n, xy in enumerate(coords)
        ),
        encoding="utf8",
    )
    expected = dict(missing=1, partial=2, invalid=2, range=1, zero_pair=1)
    spec = dict(type="csv", start=2, columns=list(range(5)), unit="auto")
    original = w.sha(source)
    folder, meta = w.ingest(
        root, source, "raw", "+09:00", mapping=spec, expected=original
    )
    assert meta["info"]["coordinate_issues"] == expected, meta["info"][
        "coordinate_issues"
    ]
    first, cols = obs.infer(header.split(","))
    assert first == 2 and cols == list(range(5))
    assert w.describe(source, True)["coordinate_issues"] == expected
    assert w.sha(source) == w.sha(folder / meta["original"]) == original
    assert meta["conversion"]["invalid_coordinate_rows"] == {
        "5": "invalid",
        "6": "invalid",
        "7": "range",
    }
    db = ogr.Open(str(folder / meta["view"]))
    rows = [
        (r.GetField("source_row"), r.GetGeometryRef() is not None)
        for r in db.GetLayer()
    ]
    assert rows == [(i, i == 9) for i in range(2, 10)]
    db = None
    assert meta["info"]["gps"] == 1 and meta["info"]["total"] == 8
    _, other = w.ingest(
        root,
        source,
        "raw",
        "+09:00",
        mapping=spec,
        expected=original,
        allow_zero=True,
    )
    assert (
        other["info"]["gps"] == 2
        and "zero_pair" not in other["info"]["coordinate_issues"]
    )
    print("Vendor heading, raw/mapped quality parity and geometry OK")


with test_dir() as tmp:
    input_quality(Path(tmp))


def units_and_times(root):
    fields = [0, 1, 2, None, 3]
    spec = dict(type="csv", columns=fields, start=1, unit="ms")
    source = root / "time.csv"
    source.write_text("39,140,2,1796083200000\n39,140,3,1796083201\n")
    before = set(root.iterdir())
    reject(
        lambda: w.ingest(
            root,
            source,
            "raw",
            "-03:30",
            mapping=spec,
            expected=w.sha(source),
        )
    )
    assert set(root.iterdir()) == before
    reject(
        lambda: obs.canonical(
            ["39", "140", "2", "1796083200"], fields, "ms"
        )
    )
    for value, unit in [
        ("1796083200.123", "s"),
        ("1796083200123", "ms"),
        ("1796083200.123", "auto"),
    ]:
        raw, parsed, _ = obs.canonical(
            ["39", "140", "2", value], fields, unit
        )
        assert obs.epoch(raw[-1]) == parsed[-1] == 1796083200123
    assert io.clock(86399 / 86400) == 86399 and io.clock("0:00") == 0
    reject(lambda: io.clock(1 - 1e-12))
    for cell in ("水位（cm）", "水位［ｍｍ］", "cm", "EL [MM]", "㎝", "㎜"):
        assert io._small_height_unit([[cell]])
    assert not io._small_height_unit(
        [["comment", "上流水位(m)", "EL.m", "Summary"]]
    )
    print("Time unit round-trip, midnight edge, cm/mm warning OK")


with test_dir() as tmp:
    units_and_times(Path(tmp))


def profile_flags(root):
    import numpy as np
    from bathyassist_qgis.engine import core, surface
    from bathyassist_qgis import depth_map as dm

    names = (
        "source_row latitude longitude gps_valid depth_valid "
        "water_coverage review_depth_flag reference_el_m "
        "bed_el_m_provisional depth_ref_m depth_raw_m time_aligned_unix_ms"
    ).split()
    p = root / "flags.csv"
    for relative in (False, True):
        with p.open("w", encoding="utf8", newline="") as f:
            wr = csv.DictWriter(f, fieldnames=names + ["reference_level_m"])
            wr.writeheader()
            for i, (a, b) in enumerate(
                [(0, 0), (0, 1), (1, 0), (1, 1), (2, 0), (1, 2)]
            ):
                wr.writerow(
                    dict(
                        source_row=i + 1,
                        latitude=10 + a / 1e5,
                        longitude=-150 + b / 1e5,
                        gps_valid=1,
                        depth_valid=1 if i != 4 else "",
                        water_coverage="in_range",
                        review_depth_flag=(
                            1 if i == 3 else "" if i == 5 else 0
                        ),
                        reference_el_m="" if relative else 100,
                        reference_level_m=3 if relative else "",
                        bed_el_m_provisional="" if relative else 98 - i,
                        depth_ref_m=2 + i,
                        depth_raw_m=2 + i,
                        time_aligned_unix_ms=1796083200000 + i,
                    )
                )
        before = w.sha(p)
        survey = core.load_survey(p, "line")
        z, kind, *_ = core.vertical_values(survey, [], core.Settings())
        assert kind == ("corrected_relative" if relative else "bed")
        assert np.isfinite(z).tolist() == [True] * 3 + [False] * 3, z
        assert z[:3].tolist() == (
            [-2, -3, -4] if relative else [98, 97, 96]
        )
        assert core.coordinate_mask(
            survey
        ).all() and survey.rows.tolist() == [
            1,
            2,
            3,
            4,
            5,
            6,
        ]
        _, meta = dm.prepare(p, before, surface.Options(h=0.1, isolate=0))
        assert meta["counts"]["valid"] == 3 and meta["counts"]["flags"] == 3
        if not relative:
            assert (
                surface.read_area(core.load_survey(p, "area"), [10, -150])[
                    3
                ]["valid"]
                == 3
            )
        assert w.sha(p) == before
    print(
        "Quality flags: absolute/relative "
        "profiles, map and area agree, source rows intact"
    )


with test_dir() as tmp:
    profile_flags(Path(tmp))


def transaction_failures(root):
    from bathyassist_qgis import analysis

    p = root / "observations.csv"
    p.write_text("39,140,2,1796083200000\n")
    q = root / "levels.xlsx"
    io.write_water(q, [[46357, 0.25, 1], [46357, 0.5, 2]])
    before = {x: w.sha(x) for x in root.iterdir()}
    old_rollback = ogr.Layer.RollbackTransaction
    for name, path, role in [
        ("CreateField", q, "water"),
        ("StartTransaction", p, "raw"),
        ("CommitTransaction", p, "raw"),
        ("CreateFeature", q, "water"),
    ]:
        with (
            patch.object(ogr.Layer, name, return_value=1),
            patch.object(
                ogr.Layer,
                "RollbackTransaction",
                autospec=True,
                side_effect=old_rollback,
            ) as rb,
        ):
            try:
                w.ingest(root, path, role, "+00:00")
            except OSError:
                pass
            else:
                raise AssertionError(name)
            assert rb.call_count == int(
                name in ("CommitTransaction", "CreateFeature")
            )
        assert {x: w.sha(x) for x in root.iterdir()} == before
    with patch.object(
        ogr.Layer,
        "RollbackTransaction",
        autospec=True,
        side_effect=old_rollback,
    ) as rb:
        reject(
            lambda: w.ingest(
                root, q, "water", "+00:00", cancel=lambda: True
            )
        )
        assert rb.call_count == 1
    with patch.object(analysis, "_saved_count", return_value=0):
        try:
            w.ingest(root, q, "water", "+00:00")
        except OSError:
            pass
        else:
            raise AssertionError("truncated output")
    assert {x: w.sha(x) for x in root.iterdir()} == before
    print(
        "GPKG field, begin, commit, insert, "
        "readback and cancellation failures rolled back"
    )


with test_dir() as tmp:
    transaction_failures(Path(tmp))


def snapshot_consistency(root):
    src = root / "single.csv"
    src.write_text("39,140,1,1796083200000\n")
    before = set(root.iterdir())
    parse = w.c._read_raw_csv

    def edit_during_read(*args, **kwargs):
        records = parse(*args, **kwargs)
        src.write_text(",,2,1796083200000\n")
        return records

    with patch.object(w.c, "_read_raw_csv", side_effect=edit_during_read):
        reject(lambda: w.ingest(root, src, "raw", "+09:00"))
    assert set(root.iterdir()) == before
    with patch.object(w.c, "_read_raw_csv", wraps=parse) as observed:
        folder, m = w.ingest(root, src, "raw", "+09:00")
        assert observed.call_count == 1
    assert (
        w.sha(folder / m["source"]) == w.sha(src) and m["info"]["gps"] == 0
    )
    assert w.describe(folder / m["source"], True) == m["info"]
    print("Change during import stopped; clean import parses once")


with test_dir() as tmp:
    snapshot_consistency(Path(tmp))
