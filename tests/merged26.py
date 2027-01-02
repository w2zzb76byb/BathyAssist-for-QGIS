"""Reusable multi-file inputs, read-only layer persistence and protection."""
from dataclasses import replace
from pathlib import Path
import shutil

from combined22 import files
from test_dirs import test_dir
from testflow import app, layer_tools as layers, pr, raw, w
from water22 import DATUM, ZONE, data, pack, rejected, wm
from weights22 import series
from bathyassist_qgis import merged_layers, depth_map
from bathyassist_qgis.engine import core


def inputs():
    return sorted(
        (v for v in pr.mapLayers().values()
         if v.customProperty("bathyassist/merged", "")),
        key=lambda v: int(v.customProperty("bathyassist/index")),
    )


def check_links():
    gauge, a, b = inputs()
    assert [layers.role(v) for v in [gauge, a, b]] == ["water", "raw", "raw"]
    assert not gauge.isSpatial()
    assert gauge.customProperty("bathyassist/datum") == DATUM
    assert gauge.featureCount() == 7
    assert list(gauge.getFeatures())[1]["water_level_el_m"] == 11.115
    assert all(v.readOnly() for v in [gauge, a, b])
    paths = []
    for key, v in enumerate([a, b]):
        assert v.featureCount() == 121
        assert v.crs().authid() == "EPSG:4326"
        assert not pr.layerTreeRoot().findLayer(v.id()).itemVisibilityChecked()
        for name in ("track_segment_id", "survey_source_id"):
            assert {row[name] for row in v.getFeatures()} == {1, 2, 3}
        assert not v.subsetString()
        group, m = layers.original(v, parts=True)
        assert [w.sha(p) for p in group] == m["surveys"][key][
            "survey_merge"
        ]["source_hashes"]
        paths.extend(group)
        joined, meta = layers.original(v)
        assert w.sha(joined) == meta["info"]["sha256"]
        survey = core.load_survey(joined)
        assert set(survey.track_segments) == {1, 2, 3}
        assert survey.data[0, 2] > 0
        assert survey.data[0, 4] == 1796083200000 + key * 1200000
        _, grid = depth_map.prepare(
            joined, meta["info"]["sha256"],
            w.sf.Options(h=1, edge=5, radius=2),
            None, None, raw=True,
        )
        assert grid["counts"]["valid"] == 121
    water, m = layers.original(gauge)
    assert water.weights == (1, 3)
    assert wm.digest(water, ZONE) == m["water"]["sha256"]
    return paths, water


def both(root):
    incoming = root / "raw-data"
    incoming.mkdir()
    chunks, books = files(incoming)
    spec = replace(pack(*books), weights=(1, 3), tolerance_m=.02)

    def run(parts, water):
        return w.run(
            root, "batch", parts, water=water, zone=ZONE, datum=DATUM,
            survey_groups=(3, 3), opt=w.sf.Options(h=1, edge=5, radius=2),
        )

    out, m = run(chunks[0] + chunks[1], spec)
    assert str(incoming) not in (out / "manifest.json").read_text("utf8")
    assert all(x["view"] in m["files"] for x in m["merged_inputs"])
    shutil.rmtree(incoming)
    result = layers.attach(out, m)
    assert all(layers.role(v) not in ("water", "raw") for v in result)
    check_links()
    project = root / "saved.qgz"
    assert pr.write(str(project))
    pr.clear()
    app.processEvents()
    assert pr.read(str(project))
    paths, water = check_links()
    new = run(paths, water)
    assert data(new) == data((out, m))
    assert new[1]["water"] == m["water"]
    gauge, a, _ = inputs()
    prop = "bathyassist/index"
    index = a.customProperty(prop)
    a.setCustomProperty(prop, 2)
    rejected(lambda: layers.original(a))
    a.setCustomProperty(prop, index)
    assert a.setSubsetString("source_row > 10")
    rejected(lambda: layers.original(a))
    assert a.setSubsetString("")
    for v, source in ((a, paths[0]), (gauge, Path(water.sources[0][0]))):
        backup = source.read_bytes()
        source.write_bytes(b"altered")
        rejected(lambda: layers.original(v))
        source.write_bytes(backup)
    pr.clear()
    app.processEvents()
    # Run-folder reload also works after moving the entire analysis.
    moved = root / "moved"
    out.rename(moved)
    layers.attach(moved, w.manifest(moved / "manifest.json"))
    check_links()
    pr.clear()
    app.processEvents()
    # A missing component must not leave partially attached tables.
    (moved / m["merged_inputs"][-1]["sources"][-1]).unlink()
    rejected(lambda: layers.attach(moved, m))
    assert not pr.mapLayers()
    assert not pr.layerTreeRoot().findGroups()
    print("Multi-survey replay, project restore, manifest reload and tamper")


def variants(root):
    # Distinct sensors with a shared basename, and a long gap.
    paths = []
    for i in range(2):
        folder = root / f"meter{i}"
        folder.mkdir()
        paths.append(series(folder, "sensor", [
            (t, 11. + .001 * i + t / 10000) for t in (0, 300, 600)
        ], True))
    spec = replace(pack(*paths, maximum=250), mode="instrument",
                   independent=True, tolerance_m=.02,
                   uncertainties_m=(.001, .002))
    out, m = w.run(root, "correct", raw[:1], datum=DATUM, water=spec)
    layers.attach(out, m)
    gauge, = inputs()
    assert gauge.customProperty("bathyassist/waterMode") == "instrument"
    assert 0 < list(gauge.getFeatures())[0]["water_u_m"] < .001
    restored, _ = layers.original(gauge)
    assert w.water_info(restored, ZONE) == m["water"]
    assert restored.uncertainties_m == (.001, .002)
    assert restored.independent and restored.max_seconds == 250
    assert len(m["water"]["gaps"]) == 2
    pr.clear()
    parts, books = files(root)
    out, m = w.run(root, "correct", parts[0], survey_groups=(3,))
    assert not layers.attach(out, m)
    joined, = inputs()
    assert layers.role(joined) == "raw"
    assert pr.layerTreeRoot().findLayer(joined.id()).itemVisibilityChecked()
    pr.clear()
    out, m = w.run(root, "correct", raw[:1], water=books[0])
    assert "merged_inputs" not in m
    assert len(layers.attach(out, m)) == 1 and not inputs()
    pr.clear()
    assert not merged_layers.attach(out, m, [], [])
    print("Known uncertainties, duplicate filenames, gaps and single files")


if __name__ == "__main__":
    with test_dir() as folder:
        both(Path(folder).resolve())
        variants(Path(folder).resolve())
        print("PASS merged input layers")
