"""Public fixtures only. End-to-end QA for nonstandard \
data and corrected depths."""

from test_dirs import test_dir

from pathlib import Path
from testflow import layer_tools, opts, paths, pr, raw, sf, w, water
import csv
import zipfile
import datetime as dt
import numpy as np
from unittest.mock import patch
from types import SimpleNamespace as NS
from bathyassist_qgis import depth_map as dm, depth_ui, import_tools as io
from bathyassist_qgis.engine import (
    core,
    policy,
    correction16,
    correction19,
    tracks,
)
from osgeo import gdal, ogr
from matplotlib import rcParams


def reject(fn):
    try:
        fn()
    except ValueError:
        return
    raise AssertionError(fn)


def table(p):
    with p.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


with test_dir() as td:
    parent = Path(td)
    src = parent / "observations.csv"
    start = 1796083200000
    coords = [
        ",",
        ",140",
        "39,",
        " NA , NULL ",
        "NaN,140",
        "90.1,140",
        "inf,140",
        "abc,140",
        "0,0",
        "0,140",
        "39,0",
        "39,140",
    ]
    src.write_text(
        "".join(
            f"{v},2,15,{start + i * 1000}\n" for i, v in enumerate(coords)
        )
    )
    for version in (0, 1, 2):
        dest, m = w.run(
            parent,
            "correct",
            [src],
            water=water,
            correction={"version": version},
        )
        s = m["surveys"][0]
        assert (s["gps"], s["success"], s["total"]) == (3, 12, 12), s
        assert s["coordinate_issues"] == dict(
            partial=3, missing=2, invalid=2, range=1, zero_pair=1
        )
        rows = table(dest / s["csv"])
        assert (
            rows[1]["latitude"] == "" and float(rows[1]["longitude"]) == 140
        )
        assert all(
            r["gps_valid"] == "0" and r["same_xy_count"] == "0"
            for r in rows[:9]
        )
        layer = layer_tools.attach(dest, m)[0]
        assert sum(f.hasGeometry() for f in layer.getFeatures()) == 3
        pr.clear()
    with policy.scope(True):
        assert w.describe(src, True)["gps"] == 4
    assert w.describe(src, True)["gps"] == 3
    src.write_text(f",,1.5,{start}\n0,0,1.5,{start + 1000}\n")
    for version in (0, 1, 2):
        dest, m = w.run(
            parent,
            "correct",
            [src],
            water=water,
            correction={"version": version},
        )
        s = m["surveys"][0]
        assert (
            s["gps"] == 0
            and s["success"] == 2
            and not layer_tools.attach(dest, m)
        )
        assert all(r["temperature_c"] == "" for r in table(dest / s["csv"]))
    reject(lambda: w.describe(src, True, sound=True))
    src.write_text(
        "longitude,latitude,timestamp,depth_m\n140,39,1796083200,3.5"
    )
    for engine in (correction16, correction19):
        assert engine._read_raw_csv(src, 0, dt.timezone.utc)[1][0][:6] == (
            2,
            39.0,
            140.0,
            3.5,
            None,
            start,
        )
    src.write_text(f"39,140,2,{start},12\n")
    assert w.describe(src, True, sound=True)["gps"] == 1
    src.write_text("39,140,2,12,1.78694E+12\n" * 110)
    reject(lambda: w.describe(src, True))
    src.write_text(f"39,140,2,12,{start}\n39,140,3,13")
    reject(lambda: w.describe(src, True))
    src.write_text(f"39,140,2,-9999,{start}\n")
    reject(lambda: w.describe(src, True, sound=True))
    z = parent / "scan.zip"
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("bathymetry.csv", f"140,3.5,39,{start}\n")
        f.writestr("sonar.csv", "ignore")
    spec = dict(type="csv", columns=[2, 0, 1, None, 3], start=1, unit="ms")
    dest, m = w.ingest(
        parent, z, "raw", "+09:00", mapping=spec, expected=w.sha(z)
    )
    assert m["info"]["gps"] == 1 and w.sha(dest / m["original"]) == w.sha(z)
    reject(
        lambda: w.ingest(
            parent, z, "raw", "+09:00", mapping=spec, expected="invalid"
        )
    )
    print(
        "CSV blanks, zero policy, 4/5 columns, "
        "timestamp guards, time-only records, ZIP OK"
    )

    # Synthetic stage in cm, sheet title holds date. Only numeric OOXML is
    # written.
    wb = parent / "level.xlsx"
    dummy = parent / "fixture.xlsx"
    io.write_water(dummy, [[0.375, 501], [0.5, 502]])
    with zipfile.ZipFile(dummy) as zi, zipfile.ZipFile(wb, "w") as zo:
        for part in zi.namelist():
            zo.writestr(
                part,
                zi.read(part).replace(b'name="Water"', b'name="20261201"'),
            )
    sheets, rows = io.sheet_data(wb, 0, "+09:00")
    first, cols, date = io.suggest(rows, sheets[0])
    assert (first, date) == (2, "2026-12-01")
    cfg = dict(
        type="water",
        sheet=0,
        start=first,
        end=3,
        columns=cols,
        date=date,
        rollover=False,
        factor=0.01,
    )
    dest, m = w.ingest(
        parent, wb, "water", "+09:00", mapping=cfg, expected=w.sha(wb)
    )
    assert m["info"]["rows"] == 2 and not m["info"]["elevation"]
    assert (
        abs(
            w.c.read_water_xlsx(dest / m["source"])[0]["upstream_level_m"]
            - 5.01
        )
        < 1e-9
    )
    reject(lambda: io.water_values({2: rows[2], 3: rows[2]}, cfg))
    reject(lambda: io.water_values({2: rows[2]}, cfg))
    assert (
        io.water_values(
            {2: {0: 0.9, 1: 502}, 3: {0: 0.1, 1: 503}},
            dict(cfg, rollover=True),
        )[1][0]
        == (dt.date(2026, 12, 2) - dt.date(1899, 12, 30)).days
    )
    assert io.day(20261203.0) == dt.date(2026, 12, 3)
    assert io.day("2026/1/3") == dt.date(2026, 1, 3)
    assert io.clock("9:35") == 34500
    assert core.parse_time("2026-12-01T00:00:00", dt.timezone.utc) == start
    assert (
        core.parse_time("2026-12-01T09:00:00+09:00", dt.timezone.utc)
        == start
    )
    print("Date, timezone, unit, water chronology and missing rows OK")

    root, manifest = w.run(parent, "correct", [raw[0]], water=water)
    p = root / manifest["surveys"][0]["csv"]
    digest = w.sha(p)
    review = dict(rows=[1, 2, 3], reason="synthetic")
    d, m = w.run(parent, "import", [p], qc_review=review, expected=[digest])
    assert m["review"]["excluded"] == 3 and m["surveys"][0]["total"] == 118
    assert (
        w.sha(d / "before_review.csv") == digest
        and len(table(d / "excluded.csv")) == 3
    )
    assert w.sha(p) == digest and len(table(p)) == 121
    reject(
        lambda: w.run(
            parent, "import", [p], qc_review=dict(review, rows=[9999])
        )
    )
    reject(
        lambda: w.run(
            parent, "import", [p], qc_review=dict(review, reason=" ")
        )
    )

    # Relative water only, disjoint from the raw depth. No false elevation.
    flat = parent / "stage.csv"
    rows = table(p)
    for row in rows:
        row.update(
            reference_el_m="",
            bed_el_m_provisional="",
            reference_level_m="2",
            depth_raw_m="77",
        )
    with flat.open("w", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=list(rows[0]))
        wr.writeheader()
        wr.writerows(rows)
    result = dm.create(
        parent, flat, w.sha(flat), "test", h=0.25, step=0.1, labels=True
    )
    folder, meta = result
    assert (
        meta["limits"][1] < 10
        and meta["lines"] > 0
        and meta["reference_field"] == "reference_level_m"
    )
    assert (
        gdal.Open(str(folder / "depth_m.tif")).GetGeoTransform()[1] == 0.25
    )
    layers = depth_ui.register(result)
    assert layers[0][0].labelsEnabled() and layers[-1][0].isValid()
    from bathyassist_qgis import depth_print

    depth_print.export(folder, meta, layers, dpi=96)
    assert (folder / "print/depth.pdf").stat().st_size > 1000
    assert (folder / "print/depth.png").stat().st_size > 1000
    reject(lambda: depth_print.export(folder, meta, layers, dpi=96))
    pr.clear()
    reject(lambda: dm.create(parent, flat, "different", "test"))
    reject(lambda: dm.create(parent, flat, w.sha(flat), "test", h=0.0001))
    reject(
        lambda: dm.create(
            parent, flat, w.sha(flat), "test", cancel=lambda: True
        )
    )
    print(
        "Review, rollback, projected depth GeoTIFF and contour registration OK"
    )

    # Project a known plane near the synthetic origin. Excise an interior
    # square.
    origin = [10.0, -150.0]

    def projected(v):
        return sf.geographic(np.array(v, dtype=float), origin).tolist()

    plane = parent / "plane.csv"
    pts = [(a, b) for a in range(-5, 6) for b in range(-5, 6)]
    with plane.open("w", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=list(rows[0]))
        wr.writeheader()
        for j, ((a, b), (y, x)) in enumerate(zip(pts, projected(pts)), 1):
            wr.writerow(
                dict(
                    rows[0],
                    source_row=j,
                    latitude=y,
                    longitude=x,
                    depth_ref_m=3 + 0.1 * a + 0.2 * b,
                    water_coverage="in_range",
                    review_depth_flag=0,
                    gps_valid=1,
                    depth_valid=1,
                )
            )
    region = [
        projected([(-5.1, -5.1), (5.1, -5.1), (5.1, 5.1), (-5.1, 5.1)]),
        projected([(-1.1, -1.1), (-1.1, 1.1), (1.1, 1.1), (1.1, -1.1)]),
    ]
    folder, meta = dm.create(
        parent,
        plane,
        w.sha(plane),
        "plane",
        h=0.1,
        edge=2.0,
        radius=1.5,
        step=0.1,
        origin=origin,
        region=region,
        inside_only=True,
    )
    grid = gdal.Open(str(folder / "depth_m.tif"))
    Z = grid.ReadAsArray()
    gt = grid.GetGeoTransform()
    row_indices, col_indices = np.indices(Z.shape)
    X, Y = (
        gt[0] + gt[1] * (col_indices + 0.5),
        gt[3] + gt[5] * (row_indices + 0.5),
    )
    in_hole = (abs(X) < 1.1) & (abs(Y) < 1.1)
    assert np.isfinite(Z).sum() > 5000 and np.isnan(Z[in_hole]).all()
    err = np.nanmax(abs(Z - (3.0 + 0.1 * X + 0.2 * Y)))
    assert err < 1e-7, err
    db = ogr.Open(str(folder / "isobaths.gpkg"))
    assert db.GetLayer(0).GetFeatureCount() == meta["lines"] > 0
    hole = ogr.CreateGeometryFromWkt(
        "POLYGON ((-1 -1,1 -1,1 1,-1 1,-1 -1))"
    )
    for line in db.GetLayer(0):
        geom = line.GetGeometryRef()
        assert not geom.Intersects(hole)
        for a, b in geom.GetPoints():
            assert (
                abs(line.GetField("value_m") - (3.0 + 0.1 * a + 0.2 * b))
                < 1e-7
            )
    print(
        "Plane / hole / contours verified",
        err,
        meta["valid_cells"],
        meta["lines"],
    )
    geom = line = db = grid = None

    reject(lambda: sf.run(NS(surveys=[]), [0, 1], parent / "error"))
    reject(lambda: sf.run(NS(surveys=[]), [], parent / "error"))
    project = NS(
        surveys=[core.load_survey(v, "area") for v in paths],
        origin=opts["origin"],
        outer=[],
        holes=[],
    )
    cache = {}
    truegrid = sf.grid

    def limited(data, opt, *args):
        if opt.h == 0.1:
            raise sf.GridLimit("test")
        return truegrid(data, opt, *args)

    with patch.object(sf, "grid", side_effect=limited):
        md, _, _ = sf.run(
            project, [0, 1], parent / "first", opt=opts["opt"], cache=cache
        )
    assert md["skipped_sensitivity"] and "tables" in cache
    with patch.object(sf, "grid", side_effect=AssertionError("cache miss")):
        again, _, _ = sf.run(
            project, [0, 1], parent / "second", opt=opts["opt"], cache=cache
        )
    assert again["selected_summary"] == md["selected_summary"]
    assert tracks._stem("../a") != tracks._stem(
        "..:a"
    ) and "/" not in tracks._stem("../a")
    old = rcParams["font.size"]
    rcParams["font.size"] = 13
    sec = core.Section("../A", [0, 0], [3, 0])
    a = dict(
        method="test",
        time_verified=True,
        daily=[],
        passes=[],
        section_ids=[sec.id],
        rows=np.array([1]),
        xy=np.array([[0, 0]]),
        assignment=np.array([0]),
        status=np.array(["ok"]),
        accepted=np.array([True]),
        pass_ids=["a"],
        s=np.array([[1]]),
        off=np.array([[0]]),
        indices=np.array([0]),
    )
    project.track_analysis = lambda index: a
    project.track_sensitivity = lambda index, section: [
        {"band_half_m": 1, "coverage_m": 2}
    ]
    project.settings = core.Settings()
    project.sections = [sec]
    project.water = None
    with patch.object(tracks, "pass_series", return_value=[]):
        location = tracks.export_tracks(project, 0, parent)
    assert len(list(location.glob("*_track.png"))) == 1
    assert rcParams["font.size"] == 13
    rcParams["font.size"] = old
    print(
        "Index guards, optional scenario "
        "skip, cache, diagnostics and font scope OK"
    )
pr.clear()
