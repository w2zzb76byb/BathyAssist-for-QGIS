"""Run against either release in a separate QGIS Python process."""

from test_dirs import test_dir

import csv
import json
import hashlib
import os
from pathlib import Path
from unittest.mock import patch
import numpy as np
from qgis.core import QgsApplication
from bathyassist_qgis import workflow as w, domain, i18n
from bathyassist_qgis.engine import surface as sf

app = QgsApplication([], False)
app.initQgis()
paths = [
    Path(w.__file__).parent / "demo" / ("area_" + k + ".csv")
    for k in ("before", "after")
]


def run(root):
    results = {}
    source = None
    for key, origin, edge, radius, e in [
        ("demo", [10.0, -150.0], 3, 1.5, 0),
        ("fixed_loose", [10.0, -150.0], 10, 5, 0),
        ("auto_tight", None, 3, 1.5, 0),
        ("manual", None, 10, 5, 0),
        ("reuse", None, 10, 5, 0),
        ("threshold", None, 10, 5, 0.1),
    ]:
        opt = sf.Options(h=0.5, edge=edge, radius=radius, epsilon=e)
        kwargs = dict(
            opt=opt,
            datum="SYNTHETIC_DATUM",
            origin=origin,
            evidence="synthetic",
        )
        reuse = key in ("reuse", "threshold")
        if reuse:
            assert source is not None, (
                "Run the manual case before reusing its grid"
            )
            kwargs.update(
                origin=source[1]["area"]["origin"],
                beds=[(*source, i) for i in range(2)],
            )
        with patch.object(
            sf,
            "grid",
            side_effect=AssertionError("Unexpected re-interpolation")
            if reuse
            else sf.grid,
        ):
            folder, m = w.run(root, "area", paths, **kwargs)
        codes, review = domain.inspect(folder, m)
        a = m["area"]
        if key == "manual":
            source = domain.adopt(folder, review)
            assert source[1]["files"][m["cache"]] == m["files"][m["cache"]]
        t = a["selected_summary"]
        with np.load(folder / m["cache"], allow_pickle=False) as data:
            hsh = {
                k: hashlib.sha256(data[k].tobytes()).hexdigest()
                for k in ("xy", "mask", "z")
            }
            z = data["z"]
            delta = z[1] - z[0]
            assert np.array_equal(np.isfinite(delta), codes.flatten() == 3)
        import math

        dep = math.fsum(float(x) * 0.25 for x in delta if x > e)
        ero = math.fsum(-float(x) * 0.25 for x in delta if x < -e)
        np.testing.assert_allclose(
            [dep, ero, dep - ero],
            [t["deposit_m3"], t["erosion_m3"], t["net_m3"]],
            rtol=0,
            atol=1e-10,
        )
        assert review["area_m2"] == t["common_m2"]
        with next((folder / "area").glob("*_grid.csv")).open(
            encoding="utf-8-sig"
        ) as f:
            rows = list(csv.DictReader(f))
        assert [int(r["support"]) for r in rows] == codes.ravel().tolist()
        missing, dep_name, ero_name, steady = (
            ("対象外／欠測", "堆積", "侵食", "閾値内")
            if i18n.LANGUAGE == "ja"
            else (
                "Outside / missing",
                "Deposition",
                "Erosion",
                "Within threshold",
            )
        )
        assert all(
            r["class"]
            == (
                missing
                if not np.isfinite(d)
                else dep_name
                if d > e
                else ero_name
                if d < -e
                else steady
            )
            for r, d in zip(rows, delta)
        )
        if reuse:
            assert hsh == results["manual"]["checksums"]
        results[key] = dict(
            origin=a["origin"],
            settings=a["settings"],
            shape=a["shape"],
            checksums=hsh,
            holes=review["holes"],
            cells=review["cells"],
            summary=t,
        )
        print(
            key,
            a["origin"],
            a["shape"],
            review["holes"],
            review["cells"],
            t["common_m2"],
            dep,
            ero,
            dep - ero,
            flush=True,
        )
    assert results["manual"]["summary"] == results["reuse"]["summary"]
    return results


if __name__ == "__main__":
    with test_dir() as temp:
        results = run(Path(temp))
        baseline = json.loads(
            Path(__file__)
            .with_name(
                "windows020.json" if os.name == "nt" else "linux06.json"
            )
            .read_text(encoding="utf8")
        )
        for key, row in results.items():
            assert (
                row["cells"] == baseline[key]["cells"]
                and row["holes"] == baseline[key]["holes"]
            )
            assert row["checksums"] == baseline[key]["checksums"], (
                key,
                "different numerical environment or regression",
            )
            for name in ["deposit_m3", "erosion_m3", "net_m3", "common_m2"]:
                assert (
                    abs(
                        row["summary"][name]
                        - baseline[key]["summary"][name]
                    )
                    < 1e-10
                )
        for key in ("manual", "reuse", "threshold"):
            assert (
                results[key]["cells"] == 2880
                and results[key]["summary"]["common_m2"] == 720
            )
        print(
            i18n.LANGUAGE,
            "Platform-specific reference OK. Byte-identical "
            "coordinates, mask and elevations for all six runs.",
        )
        if os.getenv("RX_ART"):
            (
                Path(os.environ["RX_ART"]) / "area_regression.json"
            ).write_text(
                json.dumps(
                    results,
                    indent=2,
                    default=lambda v: v.item(),
                    ensure_ascii=False,
                ),
                encoding="utf8",
            )
    app.exitQgis()
