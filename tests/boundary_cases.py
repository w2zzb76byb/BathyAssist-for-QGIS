"""B01-B10. Full WGS84 input and local EN output checks, \
with independent OGR areas."""

from test_dirs import test_dir

from pathlib import Path
import csv
import json
import os
import math
import numpy as np
from osgeo import ogr, gdal
from qgis.core import QgsApplication, QgsVectorLayer
from bathyassist_qgis import layers as L
from bathyassist_qgis import workflow as w, spatial
from bathyassist_qgis.engine import surface as sf, core

origin = [10.0, -150.0]


def rect(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def polygon(rings):
    g = ogr.Geometry(ogr.wkbPolygon)
    for pts in rings:
        r = ogr.Geometry(ogr.wkbLinearRing)
        for x, y in pts:
            r.AddPoint_2D(float(x), float(y))
        r.CloseRings()
        g.AddGeometry(r)
    assert g.IsValid()
    return g


def samples(x0, y0, x1, y1):
    return [
        (x, y)
        for x in np.linspace(x0, x1, max(2, math.ceil((x1 - x0) / 0.6) + 1))
        for y in np.linspace(y0, y1, max(2, math.ceil((y1 - y0) / 0.6) + 1))
    ]


square = rect(0, 0, 4, 4)
triangle = [(0.04, 0.04), (4.12, 0.04), (0.04, 4.12)]
full = samples(0.03, 0.03, 3.97, 3.97)
tri = [
    (0.06 + i * 0.4, 0.06 + j * 0.4)
    for i in range(11)
    for j in range(11 - i)
]
cases = [
    ("B01", [square], full, 0.5, 0.2),
    (
        "B02",
        [rect(0.17, 0.17, 3.83, 3.83)],
        samples(0.18, 0.18, 3.82, 3.82),
        0.5,
        0.2,
    ),
    ("B03", [triangle], tri, 0.5, 0.2),
    (
        "B04",
        [[(0, 0), (4, 0), (4, 1.36), (1.36, 1.36), (1.36, 4), (0, 4)]],
        full,
        0.5,
        0.2,
    ),
    ("B05", [square, rect(1.12, 1.12, 2.88, 2.88)], full, 0.5, 0.2),
    (
        "B06",
        [rect(0.08, 0, 0.38, 4)],
        samples(0.09, 0.04, 0.37, 3.96),
        0.5,
        0.2,
    ),
    (
        "B07",
        [rect(0, 0, 6, 4)],
        samples(0.02, 0.02, 1.98, 3.98) + samples(4.02, 0.02, 5.98, 3.98),
        0.5,
        0.2,
    ),
    *[("B08_" + str(h), [triangle], tri, h, 0.2) for h in (0.25, 0.5, 1.0)],
    ("B09", [square], full, 0.5, -0.2),
    ("B10", [square], samples(0.04, 0.04, 1.98, 3.96), 0.5, 0.2),
]


def run(root, case):
    key, rings, points, h, dz = case
    root.mkdir()
    pg = polygon(rings)
    theory = pg.GetArea()
    region = [sf.geographic(np.array(r), origin).tolist() for r in rings]
    ll = sf.geographic(np.asarray(points), origin)
    paths = []
    for i in range(2):
        path = root / ("day_" + str(i + 1) + ".csv")
        paths.append(path)
        with path.open("w", encoding="utf-8-sig", newline="") as f:
            wr = csv.writer(f)
            wr.writerow(
                (
                    "source_row latitude longitude depth_raw_m "
                    "temperature_c time_aligned_unix_ms gps_valid "
                    "depth_valid water_coverage review_depth_flag "
                    "reference_el_m bed_el_m_provisional depth_ref_m"
                ).split()
            )
            for j, (y, x) in enumerate(ll):
                wr.writerow(
                    [
                        j + 1,
                        y,
                        x,
                        3 - i * dz,
                        20,
                        946684801000 + i * 86400000 + j,
                        1,
                        1,
                        "in_range",
                        0,
                        100,
                        97 + i * dz,
                        3 - i * dz,
                    ]
                )
    # Exercise the same GeoJSON, selection and EPSG:4326 conversion as the
    # dialog.
    shape = [[[x, y] for y, x in r + [r[0]]] for r in region]
    feature = dict(
        type="Feature",
        properties=dict(case_id=key),
        geometry=dict(type="Polygon", coordinates=shape),
    )
    geo = root / "outer.geojson"
    geo.write_text(
        json.dumps(dict(type="FeatureCollection", features=[feature])),
        encoding="utf8",
    )
    layer = QgsVectorLayer(str(geo), key, "ogr")
    assert layer.isValid() and layer.featureCount() == 1
    layer.selectAll()
    region = L.polygon(layer, None)
    folder, m = w.run(
        root,
        "area",
        paths,
        opt=sf.Options(h=h, edge=1.45, radius=1.2),
        origin=origin,
        region=region,
        datum="SYNTHETIC_DATUM",
        evidence="synthetic",
    )
    a = m["area"]
    result = a["selected_summary"]
    derived, _ = spatial.export(folder, m)
    raster = gdal.Open(str(derived / "support.tif"))
    gt = raster.GetGeoTransform()
    pixels = raster.ReadAsArray()
    vector = ogr.Open(str(folder / m["grid"]))
    grid = vector.GetLayer()
    n = 0
    all_inside = over = miss = inside = 0.0
    for f in grid:
        i = f["id"]
        x, y = f["east_m"], f["north_m"]
        r, c = divmod(i, pixels.shape[1])
        assert pixels[-r - 1, c] == f["support"]
        assert (
            abs(x - (gt[0] + (c + 0.5) * h)) < 1e-8
            and abs(y - (gt[3] - (len(pixels) - r - 0.5) * h)) < 1e-8
        )
        coords = np.array(f.GetGeometryRef().GetGeometryRef(0).GetPoints())[
            :4, :2
        ][:, ::-1]
        expected = rect(x - h / 2, y - h / 2, x + h / 2, y + h / 2)
        assert np.max(np.abs(core.to_xy(coords, origin) - expected)) < 1e-6
        box = polygon([expected])
        geom = pg.Intersection(box)
        ar = geom.GetArea() if geom.GetDimension() == 2 else 0.0
        assert abs(f["cell_m2"] - h * h) < 1e-10
        all_inside += ar
        if f["support"] == 3:
            assert pg.Contains(
                ogr.CreateGeometryFromWkt("POINT (%.12f %.12f)" % (x, y))
            )
            assert abs(f["delta_m"] - dz) < 1e-10
            n += 1
            inside += ar
            over += h * h - ar
        else:
            miss += ar
    # All drawn cells can include non-contributing background. Sum support
    # code 3 only.
    assert (
        abs(all_inside - theory) < 1e-7
        and abs(n * h * h - result["common_m2"]) < 1e-8
    )
    assert abs(result["net_m3"] - n * h * h * dz) < 1e-8
    assert abs(n * h * h - theory - (over - miss)) < 1e-7
    if w.VERSION != "0.6-alpha":
        audit = a["boundary_audit"]
        assert audit["rule"] == "cell_center_full_area"
        assert audit == w.read(derived / "derived.json")["boundary_audit"]
        assert (
            audit
            == w.manifest(folder / "manifest.json")["area"][
                "boundary_audit"
            ]
        )
        np.testing.assert_allclose(
            [
                audit["counted_outside_m2"],
                audit["uncovered_inside_m2"],
                audit["polygon_net_m2"],
                audit["outside_net_m3"],
            ],
            [over, miss, theory, dz * over],
            atol=1e-7,
            rtol=0,
        )
        with next((folder / "area").glob("*_boundary_cells.csv")).open(
            encoding="utf-8-sig"
        ) as f:
            parts = list(csv.DictReader(f))
        assert len(parts) == audit["crossing_cells"]
        assert (
            abs(sum(float(x["outside_net_m3"]) for x in parts) - dz * over)
            < 1e-7
        )
        if os.getenv("RX_ART"):
            out = Path(os.environ["RX_ART"]) / "boundary" / key
            out.mkdir(exist_ok=True, parents=True)
            import shutil

            if key in ("B03", "B06"):
                # Keep only the original immutable results. Skip transient GIS
                # cache.
                target = Path(os.environ["RX_ART"]) / "ready" / key
                for rel in list(m["files"]) + [
                    "manifest.json",
                    "manifest.sha256",
                ]:
                    dst = target / rel
                    dst.parent.mkdir(exist_ok=True, parents=True)
                    shutil.copyfile(folder / rel, dst)
                copy = w.manifest(target / "manifest.json")
                for rel in copy["files"]:
                    w.resolve(target, copy, rel)
            for p in paths:
                shutil.copyfile(p, out / p.name)
            shutil.copyfile(geo, out / geo.name)
            (out / "expected.json").write_text(
                json.dumps(
                    dict(
                        origin=origin,
                        settings=a["settings"],
                        boundary_audit=audit,
                        summary=result,
                    ),
                    indent=2,
                    ensure_ascii=False,
                    default=lambda x: x.item(),
                ),
                encoding="utf8",
            )
            shutil.copyfile(
                next((folder / "area").glob("*_boundary_cells.csv")),
                out / "boundary_cells.csv",
            )
    if key in ("B01", "B09"):
        assert n == 64 and abs(result["net_m3"] - 16 * dz) < 1e-9
    if key in ("B02", "B03", "B06"):
        assert over > 0.01
    if key == "B07":
        assert a["components"][-1]["number"] == 2
    if key == "B10":
        assert miss > 7.9
    grid.ResetReading()
    if key == "B05":
        assert all(
            not ((1.12 < x < 2.88) and (1.12 < y < 2.88))
            for x, y in [
                (f["east_m"], f["north_m"])
                for f in grid
                if f["support"] == 3
            ]
        )
    if key == "B06" and w.VERSION != "0.6-alpha":
        # Source and derived products have distinct accounting after an island
        # removal.
        no_cells, dropped = spatial.export(
            folder, m, exclude=[1], panels=True
        )
        assert (
            dropped["derived"]["common_m2"] == 0
            and dropped["derived"]["net_m3"] is None
        )
        assert dropped["boundary_audit"]["counted_outside_m2"] == 0
        assert (
            abs(dropped["boundary_audit"]["uncovered_inside_m2"] - 1.2)
            < 1e-7
        )
        assert (
            abs(
                w.manifest(folder / "manifest.json")["area"][
                    "boundary_audit"
                ]["counted_outside_m2"]
                - 0.8
            )
            < 1e-7
        )
    row = dict(
        id=key,
        h_m=h,
        delta_m=dz,
        polygon_m2=theory,
        common_cells=n,
        common_m2=n * h * h,
        counted_outside_m2=over,
        uncovered_inside_m2=miss,
        intersection_of_counted_cells_m2=inside,
        full_polygon_m3=theory * dz,
        net_m3=result["net_m3"],
        outside_contribution_m3=dz * over,
    )
    print(key, *(round(t, 6) for t in list(row.values())[1:]), flush=True)
    return row


def main():
    app = QgsApplication([], False)
    app.initQgis()
    with test_dir() as tmp:
        rows = [run(Path(tmp) / c[0], c) for c in cases]
        if os.getenv("RX_ART"):
            with (Path(os.environ["RX_ART"]) / "boundary_results.csv").open(
                "w", newline="", encoding="utf-8-sig"
            ) as f:
                writer = csv.DictWriter(f, list(rows[0]))
                writer.writeheader()
                writer.writerows(rows)
    app.exitQgis()


if __name__ == "__main__":
    main()
