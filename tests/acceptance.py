"""Run from kit root with QGIS Python. All files are artificial."""

import tempfile
from pathlib import Path
from qgis.core import Qgis, QgsProject
from testflow import app, layer_tools, opts, paths, pr, raw, sf, w, water
import numpy as np
from unittest.mock import patch
from bathyassist_qgis import lines
from bathyassist_qgis.engine import correction19 as c


def reject(func):
    try:
        func()
    except (ValueError, FileNotFoundError):
        return
    raise AssertionError("should stop")


def grid(r):
    return next((r / "area").glob("*_grid.csv")).read_bytes()


def silent(d):
    assert (
        not list(d.rglob("*.png"))
        and not list(d.rglob("*.pdf"))
        and not pr.layoutManager().layouts()
    )


def main(root):
    print(Qgis.QGIS_VERSION, "artificial tests")
    info = w.water_info(water, "+09:00")
    assert info["elevation"]
    for version in (1, 2):
        r, m = w.run(
            root,
            "correct",
            raw[::-1],
            water=water,
            correction={"version": version},
        )
        points = layer_tools.attach(r, m)
        assert len(points) == 2 and m["water_method"] == (
            "linear" if version == 1 else "previous"
        )
        assert [
            w.read(p.parent / "processing_summary.json")["raw_sha256"]
            for p in sorted(
                (r / "correction").rglob("depth_corrected_all.csv")
            )
        ] == [w.sha(p) for p in raw]
        assert [s["total"] for s in m["surveys"]] == [
            x.featureCount() for x in points
        ]
        ps = [layer_tools.source(x)[0] for x in points]
        assert [w.sha(p) for p in ps] == [
            w.sha(p)
            for p in sorted(
                (r / "correction").rglob("depth_corrected_all.csv")
            )[::-1]
        ]
        assert all(x.crs().authid() == "EPSG:4326" for x in points)
        assert all(s["usable"] > 0 for s in m["surveys"])
        points[0].setName("same")
        points[1].setName("same")
        points[1].selectAll()
        separate, sm = w.run(root, "area", ps, opt=sf.Options())
        batch, bm = w.run(
            root,
            "batch",
            raw[::-1],
            water=water,
            correction=dict(version=version),
            opt=sf.Options(),
        )
        assert grid(separate) == grid(batch)
        silent(r)
        silent(batch)
        print(
            "corrected to layer, reverse batch parity",
            version,
            m["tag"],
            len(grid(batch)),
        )
        points[0].setSubsetString('"source_row"<5')
        reject(lambda: layer_tools.source(points[0]))
        points[0].setSubsetString("")
        points[0].setReadOnly(False)
        points[0].startEditing()
        reject(lambda: layer_tools.source(points[0]))
        points[0].rollBack()
        ps[0].write_text("changed")
        reject(lambda: layer_tools.source(points[0]))
        pr.clear()
    td, tm = w.run(root, "correct", raw[:1])
    assert not layer_tools.attach(td, tm) and tm["water_method"] == "time-only"
    print("time-only, filters, stale and edited input rejected")
    assert (
        w.dates([53999999, 54000000], c.parse_timezone("+09:00")[0])["date"]
        == "1970-01-01~1970-01-02"
    )
    assert w.dates([], None)["date"] == "unknown-date"
    assert (
        w.dates([54000000], c.parse_timezone("UTC")[0])["date"] == "1970-01-01"
    )
    tmp = root / "clock.csv"
    tmp.write_text("12,140,3,20,946738799000\n")
    assert (
        w.describe(tmp, True, clock=1)["date"] != w.describe(tmp, True)["date"]
    )
    print("UTC, JST midnight, unknown, clock OK")
    out, m = w.run(root, "demo", paths, **opts)
    ls = layer_tools.attach(out, m)
    silent(out)
    assert len(ls) == 6
    assert grid(out) == Path("example_qgis4/area/grid.csv").read_bytes()
    files = [layer_tools.source(p)[0] for p in ls[:2]]
    for method in ("TIN", "IDW"):
        cfg = dict(opts, opt=w.replace(opts["opt"], method=method))
        x, xx = w.run(root, "area", files, **cfg)
        orig, _ = w.a.execute(root, "area", paths, **cfg)
        assert grid(x) == (orig / "area/grid.csv").read_bytes()
        print("layer vs CSV identical", method)
    refs = [layer_tools.source(p)[1] for p in ls[2:4]]
    for eps in [0, 0.05, 0.1]:
        cfg = dict(opts, opt=w.replace(opts["opt"], epsilon=eps))
        with patch.object(
            sf, "grid", side_effect=AssertionError("unexpected interpolation")
        ):
            cached, meta = w.run(root, "area", files, beds=refs, **cfg)
        other, _ = w.run(root, "area", files, **cfg)
        assert grid(cached) == grid(other)
    print("no interpolation, threshold 0/.05/.1 OK")
    singles = [w.run(root, "single", [p], **opts) for p in paths]
    beds = [(d, mm, 0) for d, mm in singles]
    for d, mm in singles:
        silent(d)
    try:
        result, _ = w.run(root, "area", files, beds=beds, **opts)
    except ValueError as e:
        print("single mismatched grid stopped", e)
    else:
        assert grid(result) == grid(out)
    fixed = sf.geographic(
        np.array([[0.0, 0.0], [40.0, 0.0], [40.0, 20.0], [0.0, 20.0]]),
        opts["origin"],
    ).tolist()
    singles = [
        w.run(root, "single", [p], region=[fixed], **opts) for p in paths
    ]
    beds = [(d, mm, 0) for d, mm in singles]
    single, _ = w.run(root, "area", files, beds=beds, **opts)
    ref, _ = w.run(root, "area", paths, region=[fixed], **opts)
    assert grid(single) == grid(ref)
    for mod in (
        dict(datum="OTHER"),
        dict(origin=[10.00001, -150]),
        dict(opt=sf.Options()),
    ):
        reject(
            lambda: w.run(root, "area", files, beds=beds, **dict(opts, **mod))
        )
    print("single fixed domain parity; different datum/origin/options stopped")
    assert pr.write(str(root / "case.qgz"))
    pr.clear()
    assert pr.read(str(root / "case.qgz"))
    p = next(
        x for x in pr.mapLayers().values() if layer_tools.role(x) == "change"
    )
    before = grid(out)
    with patch.object(
        sf, "grid", side_effect=AssertionError("unexpected interpolation")
    ):
        for dpi in (160, 300):
            folder, layout = layer_tools.figures(p, dpi=dpi)
            assert (
                next(folder.glob("*.png")).stat().st_size > 10000
                and next(folder.glob("*.pdf")).stat().st_size > 1000
            )
    assert grid(out) == before
    print("project reopened; 160/300 dpi no grid changes")
    pr.clear()
    survey = Path("demo/line_survey_synthetic.csv")
    r, m = w.run(
        root,
        "correct",
        [survey],
        water=water,
        correction={"clock": (1796083200000 - 946684800000) / 1000},
        method="line",
    )
    point = layer_tools.attach(r, m)[0]
    bundle = lines.detect(layer_tools.source(point)[0])
    assert len(bundle[2]) == 3
    layer = lines.display(bundle)
    layer.selectAll()
    frozen = lines.freeze(layer, root)
    profiles = lines.confirmed(frozen)
    draft = lines.save_draft(layer, root)
    original = lines.load_draft(draft)
    restored = lines.load_draft(
        initial=original.customProperty("bathyassist/initial")
    )
    assert restored.featureCount() == original.featureCount() == 3
    reject(lambda: lines.confirmed(original))
    print("draft restore 3 unconfirmed candidates")
    d, md = w.run(root, "profile", paths, profiles=profiles, **opts)
    res = layer_tools.attach(d, md)
    silent(d)
    folder, _ = layer_tools.figures(res[2], "chart")
    assert len(list(folder.glob("*.png"))) == 3
    assert grid(d) == before
    print("line layer to 3 candidates, freeze, profiles, deferred figures OK")
    pr.clear()
    for args in [dict(cancel=lambda: True), dict(expected=["invalid"])]:
        reject(lambda: w.run(root, "area", paths, **args, **opts))
    print("cancel, input hash mismatch OK")


with tempfile.TemporaryDirectory() as d:
    root = Path(d) / "日本語 test"
    root.mkdir()
    main(root)

QgsProject.instance().clear()
app.exitQgis()
