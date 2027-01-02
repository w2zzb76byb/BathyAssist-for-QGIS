"""End-to-end storage QA on registered demo soundings and saved surfaces."""
import csv
from dataclasses import replace
import math
from pathlib import Path
from unittest.mock import patch

import numpy as np
from osgeo import ogr
from scipy.ndimage import binary_propagation

from testflow import opts, paths, sf, test_dir, w
from bathyassist_qgis import minlod, storage_analysis


SPEC = dict(low=96, high=99, step=.2, target=98.35, uncertainty=.01,
            variants=True, extent=True, charts=True)


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def check(folder, m):
    directory = folder / "area" / "storage"
    record = w.manifest(folder / "manifest.json")
    summary = record["area"]["storage"]
    assert summary == w.read(directory.parent / "metadata.json")["storage"]
    for path in directory.iterdir():
        w.resolve(folder, m, path.relative_to(folder).as_posix())
    info = w.read(directory / "storage.json")
    curve = rows(directory / "curves.csv")
    assert summary["levels_count"] == len(curve) == 17
    assert [float(x["level_m"]) for x in curve] == info["levels_m"]
    assert info["datum"] == opts["datum"]
    assert info["source_sha256"] == [s["sha256"] for s in m["surveys"]]
    assert info["provisional"] and summary["provisional"]
    assert info["series"][0]["observed_water_range_m"] is None
    assert info["series"][0]["above_observed"] is None
    assert info["seed_rc"] == summary["seed_rc"]
    with np.load(folder / m["cache"], allow_pickle=False) as data:
        shape = info["grid_shape"]
        domain = data["mask"].reshape(shape)
        beds = data["z"].reshape((-1, *shape))
    valid = domain & np.isfinite(beds).all(axis=0)
    cell = opts["opt"].h ** 2
    assert info["support_m2"] == valid.sum() * cell
    seed = np.zeros(shape, dtype=bool)
    seed[tuple(info["seed_rc"])] = True
    for k, z in enumerate(beds):
        pre = "AB"[k] + "_"
        s = info["series"][k]
        for i, stage in enumerate(info["levels_m"]):
            below = valid & (z < stage)
            wet = binary_propagation(seed & below, mask=below)
            volume = math.fsum(stage - z[wet]) * cell
            assert math.isclose(volume, s["volume_m3"][i], abs_tol=1e-10)
            assert float(curve[i][pre + "volume_m3"]) == s["volume_m3"][i]
            assert float(curve[i][pre + "area_m2"]) == wet.sum() * cell
        assert s["active_m3"] == s["volume_m3"][-1] - s["volume_m3"][0]
        assert s["target_m3"] == summary["series"][k]["target_m3"]
    if len(beds) == 2:
        assert not curve[0]["loss_pct"]
        assert info["support_m2"] == m["area"]["selected_summary"]["common_m2"]
        a, b = info["series"]
        assert info["comparison"]["target_loss_m3"] == (
            a["target_m3"] - b["target_m3"]
        )
        flux, = rows(directory / "target_change.csv")
        assert math.isclose(
            float(flux["both_wet_bed_rise_m3"])
            + float(flux["only_A_water_m3"])
            - float(flux["only_B_water_m3"]),
            info["comparison"]["target_loss_m3"], abs_tol=1e-9,
        )
        for row in curve:
            assert float(row["loss_m3"]) == (
                float(row["A_volume_m3"]) - float(row["B_volume_m3"])
            )
    return info


def products(folder, info):
    directory = folder / "area" / "storage"
    assert (directory / "curves.pdf").read_bytes()[:4] == b"%PDF"
    assert (directory / "curves.png").read_bytes()[:4] == b"\x89PNG"
    scenarios = rows(directory / "sensitivity.csv")
    assert [s["case"] for s in scenarios] == [
        "base", "interpolation", "double_cell", "half_shift",
    ]
    assert float(scenarios[0]["A_target_m3"]) == info["series"][0]["target_m3"]
    assert any(r["status"] == "computed" for r in scenarios[1:])
    ds = ogr.Open(str(directory / "inundation.gpkg"))
    layer = ds.GetLayerByName("inundation")
    assert layer.GetFeatureCount() == info["features"] == len(info["series"])
    for feature in layer:
        item = info["series"]["AB".index(feature["survey"])]
        assert feature["level_m"] == info["target_m"]
        assert feature["volume_m3"] == item["target_m3"]
        assert feature["area_m2"] == item["target_m2"]
        assert feature.GetGeometryRef().IsValid()


def trial(root):
    folder, m = w.run(root, "single", paths[:1], **opts, storage_spec=SPEC)
    info = check(folder, m)
    products(folder, info)
    assert not info["explicit_boundary"] and info["comparison"] is None
    print("Single, stage interpolation sensitivity, plots and inundation")
    outer = [[1, 1], [36, 1], [36, 19], [1, 19]]
    hole = [[11, 8], [14, 8], [14, 12], [11, 12]]
    region = [sf.geographic(np.array(ring), opts["origin"]).tolist()
              for ring in (outer, hole)]
    folder, m = w.run(
        root, "area", paths, **opts, region=region, evidence="synthetic",
        storage_spec=SPEC,
    )
    info = check(folder, m)
    products(folder, info)
    assert info["explicit_boundary"] and info["exclusions"] == 1
    assert info["evidence_provided"] and not info["reused"]
    print("Common storage with an outer boundary and excluded island")
    limited = minlod.setting(manual=.1)
    spec = dict(SPEC, variants=False, extent=False, charts=False,
                seed_ll=info["seed_cell_lat_lon"])
    saved = dict(
        opts, beds=[(folder, m, i) for i in range(2)],
        opt=replace(opts["opt"], epsilon=limited["threshold_m"]),
    )
    with patch.object(sf, "grid", side_effect=AssertionError("Regridded")):
        run, result = w.run(
            root, "area", paths, **saved, storage_spec=spec, lod_spec=limited,
        )
    output = check(run, result)
    assert output["reused"] and output["seed_mode"] == "specified"
    assert output["series"] == info["series"]
    assert output["comparison"] == info["comparison"]
    assert result["area"]["minlod"]["settings"] == limited
    assert {p.name for p in (run / "area/storage").iterdir()} == {
        "curves.csv", "storage.json", "summary.csv", "target_change.csv",
    }
    print("Unchanged storage after surface reuse and minLoD filtering")
    existing = set(root.iterdir())

    def reject(kwargs):
        try:
            w.run(root, "area", paths, **kwargs)
        except ValueError:
            assert set(root.iterdir()) == existing
            return
        raise AssertionError("Expected rejection without partial output")

    reject(dict(saved, storage_spec=SPEC))
    reject(dict(opts, storage_spec=spec, datum=""))
    reject(dict(opts, storage_spec=dict(spec, seed_ll=[0, 0])))
    with patch.object(storage_analysis, "_run",
                      wraps=storage_analysis._run) as calc:
        reject(dict(opts, storage_spec=SPEC, cancel=lambda: calc.called))
        assert calc.called
    print("Invalid datum, seed, saved-grid variants and cancellation")


if __name__ == "__main__":
    with test_dir() as temp:
        trial(Path(temp))
    print("PASS reservoir24")
