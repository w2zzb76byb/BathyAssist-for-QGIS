"""Independent analytic minLoD examples and round trip via QGIS, Japanese
and English."""

from test_dirs import test_dir
from pathlib import Path
import csv
import math
import os
import numpy as np

from qgis.core import QgsApplication, QgsProject
from qgis.PyQt.QtWidgets import QLineEdit
from bathyassist_qgis import (
    minlod as lod,
    lod_ui,
    repeat,
    agreement_ui,
    layers,
    forms,
    workflow as w,
    display_grid,
)


def reject(fn):
    try:
        fn()
    except (lod.LimitError, repeat.TimeInputError):
        return
    raise AssertionError("Expected rejection")


def checks():
    assert lod.setting(0) is None
    for v in ("nan", "inf", "-0.01", "1e400", ""):
        reject(lambda: lod.setting(v))
    for a, b, k, rho in (
        (1, 1, 1, 1),
        (-1, 1, 2, 0),
        (1, 2, 0, 0),
        (1, 2, 1, 1.1),
    ):
        reject(lambda: lod.setting(a=a, b=b, k=k, rho=rho))
    for rho, t in ((0, 5), (1, 1), (-1, 7)):
        assert math.isclose(
            lod.setting(a=3, b=4, rho=rho, k=1)["threshold_m"], t
        )
    # A sloping segment crosses both thresholds. The gap cannot contribute.
    c = dict(
        status="computed",
        s_m=[0, 4, 6, 8, 9, 10],
        delta_z_m=[-2, 2, 1, 1, -1, -1],
        valid_intervals=[True, False, True, False, True],
    )
    spec = lod.setting(1)
    raw, _, chosen, _, high = lod.section(c, spec)
    assert (
        raw["common_m"] == 7
        and raw["deposit_m2"] == 4
        and raw["erosion_m2"] == 3
    )
    assert chosen["deposit_m2"] == chosen["erosion_m2"] == 1.5
    assert (
        chosen["within_m"] == 5
        and chosen["net_m2"] == 0
        and high["within_m"] == 7
    )
    c.update(delta_z_m=[2, -2, -1, -1, 1, 1])
    assert lod.section(c, spec)[2] == chosen
    assert lod.section(dict(status="preview"), spec) is None
    assert lod.section(None, spec) is None
    assert lod.section(c, None) is None
    with test_dir() as out:
        r = lod.surface(
            Path(out),
            np.array([np.nan, -1, -2, 1, 3]),
            0.5,
            spec,
            lambda: False,
        )
        mid = r["scenarios"][2]
        assert mid["common_m2"] == 1 and mid["within_m2"] == 0.5
        assert mid["deposit_m3"] == 0.75 and mid["erosion_m3"] == 0.5
    with test_dir() as out:
        r = lod.surface(out, np.array([np.nan]), 0.5, spec, lambda: False)
        assert all(d["net_m3"] is None for d in r["scenarios"])
    assert repeat.periods(
        ["090000", "09:00:36", "090037", "０９０１１３"]
    ) == ["09:00:00", "09:00:36", "09:00:37", "09:01:13"]
    assert repeat.clock("０９：０１：１３．００１") == "09:01:13.001"
    for t in (
        "24:00:00",
        "236000",
        "00:50:60",
        "09000",
        "0:00:00",
        "090000.0000",
    ):
        reject(lambda: repeat.clock(t))
    for t in ("090030", "090036.000", "085959"):
        reject(lambda: repeat.periods(["090000", "090036", t, "090113"]))
    wdw = agreement_ui.Windows()
    assert len(set(ed.alignment() for ed in wdw.fields)) == 1
    eps = QLineEdit("0.01")
    controls = lod_ui.Controls(eps)
    controls.mode.setCurrentIndex(1)
    assert eps.isReadOnly() and eps.text() == ""
    controls.a.setText("0.003")
    controls.b.setText("0.004")
    assert math.isclose(float(eps.text()), 0.0098)
    controls.mode.setCurrentIndex(0)
    assert not eps.isReadOnly() and eps.text() == "0.01"


def area(root):
    spec = lod.setting(a=0.03, b=0.04, rho=0, k=1, basis="Synthetic test")
    paths = [
        Path(w.__file__).parent / "demo" / ("area_" + k + ".csv")
        for k in ("before", "after")
    ]
    folder, m = w.run(
        root,
        "area",
        paths,
        opt=w.sf.Options(
            h=0.5, edge=3, radius=1.5, epsilon=spec["threshold_m"]
        ),
        datum="SYNTHETIC_DATUM",
        origin=[10.0, -150.0],
        evidence="synthetic",
        lod_spec=spec,
    )
    out = folder / "area" / "minlod"
    assert (out / "surface.pdf").read_bytes()[:4] == b"%PDF"
    assert (out / "surface.png").stat().st_size > 10000
    assert (
        len(
            list(
                csv.DictReader(
                    (out / "sensitivity.csv").open(encoding="utf-8-sig")
                )
            )
        )
        == 5
    )
    assert "minLoD" in forms.report(m)
    record = m["area"]["minlod"]
    assert record["settings"] == spec
    grid = np.load(folder / m["cache"])["z"]
    d = grid[1] - grid[0]
    for row in record["scenarios"]:
        t = row["threshold_m"]
        assert np.isclose(0.25 * np.sum(d[d > t]), row["deposit_m3"])
        assert np.isclose(-0.25 * np.sum(d[d < -t]), row["erosion_m3"])
        assert np.isclose(0.25 * np.sum(np.abs(d) <= t), row["within_m2"])
    result = record["scenarios"][2]
    assert all(
        m["area"]["selected_summary"][k] == v
        for k, v in result.items()
        if k not in ("threshold_m", "factor")
    )
    created = layers.attach(folder, m)
    display_grid.apply(folder, m, created, display_grid.DEFAULT)
    (layer,) = [v for v in created if layers.role(v) == "minlod"]
    assert (
        not QgsProject.instance()
        .layerTreeRoot()
        .findLayer(layer.id())
        .itemVisibilityChecked()
    )
    assert layer.isValid() and layer.readOnly()
    assert len(layer.renderer().rootRule().children()) == 3
    total = 0
    for f in layer.getFeatures():
        if f["support"] != 3:
            assert all(
                f[key] == layers.NULL
                for key in ("lod_class", "retained_m", "lower_m", "upper_m")
            )
            continue
        v, t = f["delta_m"], spec["threshold_m"]
        assert f["lod_class"] == (1 if v > t else -1 if v < -t else 0)
        assert (
            abs(f["lower_m"] - (v - t)) < 1e-12
            and abs(f["upper_m"] - (v + t)) < 1e-12
        )
        assert f["retained_m"] == (v if abs(v) > t else 0)
        total += f["retained_m"] * f["cell_m2"]
    assert math.isclose(total, result["net_m3"], abs_tol=1e-9)
    if os.getenv("BA_LOD_SAMPLE"):
        import shutil

        shutil.copytree(out, os.environ["BA_LOD_SAMPLE"])
    print("QGIS minLoD", layer.featureCount(), "cells", result)
    QgsProject.instance().clear()


if __name__ == "__main__":
    app = QgsApplication([], False)
    app.initQgis()
    checks()
    with test_dir() as root:
        area(Path(root))
    app.exitQgis()
