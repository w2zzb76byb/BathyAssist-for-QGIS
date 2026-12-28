from test_dirs import test_dir
import csv
from pathlib import Path
from unittest.mock import patch
import numpy as np
from qgis.core import (
    QgsApplication,
    QgsCoordinateReferenceSystem,
    QgsFeature,
    QgsGeometry,
    QgsProject,
    QgsVectorLayer,
)
from bathyassist_qgis import analysis as a, lines
from bathyassist_qgis.engine import core, surface as sf, correction19

app = QgsApplication([], False)
app.initQgis()


def reject(fn):
    try:
        fn()
    except ValueError:
        return
    raise AssertionError("rejection expected")


origin = [10, -150]
p = Path("demo/area_before.csv")
s = core.load_survey(p, "area")
reject(lambda: core.detect_sections(s, origin, core.Settings()))
for count in (1, 2, 4):
    pts = [
        [x, 12 * k + 0.05 * k * x] for k in range(count) for x in range(40)
    ]

    def make(pts):
        ll = sf.geographic(np.asarray(pts), origin)
        return core.Survey(
            "",
            "test",
            "2000-01-01",
            "x",
            np.c_[
                ll,
                np.ones((len(ll), 2)),
                np.arange(len(ll)) * 1000,
                np.ones(len(ll)),
            ],
            np.arange(len(ll)),
            dict(time_usable=True, time_reversals=0),
        )

    b = make(pts + pts[::-1])
    ss, _ = core.detect_sections(b, origin, core.Settings())
    print("Q28", count, len(ss))
    assert len(ss) == count
rng = np.random.default_rng(4)
pts = np.array(
    [[x, y] for y in (0, 0.6) for x in np.arange(0, 20, 0.25)]
    + [[20, y] for y in np.arange(0, 6, 0.2)]
    + [[x, 6] for x in np.arange(20, 0, -0.25)]
)
b = make(pts + rng.normal(0, 0.02, pts.shape))
b.data[4, :2] = np.nan
b.data[6] = b.data[5]
b.data[10, 4] = 0
b.quality["time_reversals"] = 1
try:
    print(
        "Q29 three lines with dense transfer, detected",
        len(core.detect_sections(b, origin, core.Settings())[0]),
    )
except ValueError:
    print("Q29 rejected")
b.data[:, :2] = np.nan
reject(lambda: core.default_origin(b))
reject(
    lambda: sf.grid([sf.read_area(s, origin)], sf.Options(h=0.001), [], [])
)
print("Q09/30 GPS, area mode and grid cap OK")
poly = QgsVectorLayer("Polygon?crs=EPSG:4326", "test", "memory")
g = QgsGeometry.fromWkt(
    "Polygon ((1 1,1 4,4 4,4 1,1 1),(2 2,3 2,3 3,2 3,2 2))"
)
f = QgsFeature()
f.setGeometry(g)
poly.dataProvider().addFeature(f)
poly.selectAll()
assert len(lines.region(poly)) == 2
poly.setCrs(QgsCoordinateReferenceSystem())
reject(lambda: lines.region(poly))
print("Q15 polygon with hole, invalid CRS OK")
for t, z in [(-1, None), (0, 1), (5, 1), (10, 3), (20, 0), (21, None)]:
    assert (
        correction19.interpolate(t, [0, 10, 20], [1, 3, 0], "previous")[0]
        == z
    )
print("previous method OK")
with test_dir() as tmp:
    dest = Path(tmp)
    with patch.object(
        a.shutil, "disk_usage", return_value=a.SimpleNamespace(free=0)
    ):
        reject(lambda: a.execute(dest, "area", [p], opt=sf.Options()))
    assert not list(dest.iterdir())
    m = dest / "flags.csv"
    with p.open(encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    n = len(rows)
    dup = dict(rows[0], source_row="90001", bed_el_m_provisional="99")
    rows.append(dup)
    for j, (key, value) in enumerate(
        [
            ("gps_valid", "0"),
            ("depth_valid", "0"),
            ("water_coverage", "outside_range"),
            ("review_depth_flag", "1"),
            ("bed_el_m_provisional", "NaN"),
        ],
        1,
    ):
        rows[j][key] = value

    def write():
        with m.open("w") as stream:
            w = csv.DictWriter(stream, fieldnames=rows[0].keys())
            w.writeheader()
            w.writerows(rows)

    write()
    _, stats, _, counts = sf.read_area(core.load_survey(m, "area"), origin)
    assert stats[0, 3] == 98 and counts["valid"] == n - 4
    print("Q08", counts, "median", stats[0, 3])
    for r in rows:
        r["reference_el_m"] = "101"
    write()
    reject(lambda: a.execute(dest, "area", [p, m], opt=sf.Options()))
    print("Q09/22 reference mismatch, disk full OK")
    for eps in (0, 0.05, 0.1):
        r, meta = a.execute(
            dest,
            "area",
            [p, p.with_name("area_after.csv")],
            opt=sf.Options(epsilon=eps, h=0.5),
            origin=origin,
        )
        with (r / "area/grid.csv").open(encoding="utf-8-sig") as f:
            data = [x["delta_m"] for x in csv.DictReader(f)]
        if eps == 0:
            baseline = data
        else:
            assert data == baseline
    print("Q21 same raw delta for 3 thresholds")

QgsProject.instance().clear()
app.exitQgis()
