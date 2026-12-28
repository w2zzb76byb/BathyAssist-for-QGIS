from test_dirs import test_dir
import numpy as np
from pathlib import Path
from qgis.core import (
    NULL,
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsFeature,
    QgsGeometry,
    QgsPointXY,
    QgsVectorLayer,
)
from testflow import app, layer_tools, pr, w


def check(tmp):
    for key in ["04", "06"]:
        folder = Path("cases") / key
        d, m = w.run(
            tmp,
            "correct",
            list(folder.glob("*.csv")),
            water=next(folder.glob("*.xlsx")),
        )
        s = m["surveys"][0]
        layer = layer_tools.attach(d, m)[0]
        assert layer.featureCount() == s["total"]
        missing = [f for f in layer.getFeatures() if not f.hasGeometry()]
        assert len(missing) == s["total"] - s["gps"]
        if key == "04":
            assert "~" in s["date"] and not s["refs"] and s["usable"] == 0
            assert all(
                f["bed_el_m_provisional"] == NULL
                for f in layer.getFeatures()
            )
        else:
            assert s["outside"] == 2 and len(missing) == 1
        print(
            key,
            s["date"],
            "GPS missing",
            len(missing),
            "outside",
            s["outside"],
            "usable",
            s["usable"],
        )
        pr.clear()
    for key in ["07", "08"]:
        folder = Path("cases") / key
        for version in [1, 2]:
            try:
                w.run(
                    tmp,
                    "correct",
                    list(folder.glob("*.csv")),
                    water=next(folder.glob("*.xlsx")),
                    correction=dict(sound=True, version=version),
                )
            except ValueError:
                print(key, version, "rejected")
            else:
                raise AssertionError()
    poly = QgsVectorLayer("Polygon?crs=EPSG:4326", "outer", "memory")
    hole = QgsVectorLayer("Polygon?crs=EPSG:4326", "hole", "memory")
    for layer, s in [
        (poly, "0 0,4 0,4 4,0 4,0 0"),
        (hole, "1 1,2 1,2 2,1 2,1 1"),
    ]:
        f = QgsFeature()
        f.setGeometry(QgsGeometry.fromWkt(f"Polygon (({s}))"))
        layer.dataProvider().addFeature(f)
        layer.selectAll()
    assert len(layer_tools.polygon(poly, hole)) == 2
    print("outside / exclusion selection OK")
    pt = QgsVectorLayer(
        "Point?crs=EPSG:3857"
        + "".join("&field=" + k + ":string" for k in w.REQUIRED[2:]),
        "ext",
        "memory",
    )
    tr = QgsCoordinateTransform(
        QgsCoordinateReferenceSystem("EPSG:4326"), pt.crs(), pr
    )
    f = QgsFeature(pt.fields())
    f.setGeometry(
        QgsGeometry.fromPointXY(tr.transform(QgsPointXY(140, 39)))
    )
    f.setAttributes(["1", "1", "in_range", "0", "100", "98", "1"])
    pt.dataProvider().addFeature(f)
    p = layer_tools.snapshot(
        pt, tmp / "external.csv", {k: k for k in w.REQUIRED[2:]}
    )
    assert np.allclose(
        w.describe(p)["extent_lat_lon"][0], [39, 140], atol=1e-9, rtol=0
    )
    print("EPSG:3857 -> WGS84 OK")


with test_dir() as d:
    check(Path(d))
pr.clear()
app.exitQgis()
