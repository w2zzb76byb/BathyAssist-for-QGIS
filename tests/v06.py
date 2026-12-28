from test_dirs import test_dir
import json
from pathlib import Path
from testflow import layer_tools, opts, paths, pr, w
from bathyassist_qgis import profiles as p, domain, overlay, lines
from bathyassist_qgis.engine import core
import os
import numpy as np
import csv
import shutil
from unittest.mock import patch

spec = json.loads((Path(__file__).parent / "synthetic06.json").read_text())
dates = ["2000-01-01", "2000-01-02"]


def load(path):
    with path.open(encoding="utf-8-sig") as fp:
        return list(csv.DictReader(fp))


def fails(fn):
    try:
        fn()
    except ValueError:
        return
    raise AssertionError("did not reject")


with test_dir() as folder:
    tmp = Path(folder)
    output = Path(os.getenv("RX_ART", tmp))
    sec = core.Section(**spec["section"])
    cfg = core.Settings(**spec["settings"])
    args = (paths, dates, opts["datum"], spec["origin"], [sec], cfg, "area")
    model = p.calculate(*args, spec["outer"], spec["holes"])
    ch = model.changes[0]
    print(
        "6 fixture",
        sec.length,
        ch["covered_length_m"],
        ch["deposition_area_m2"],
        ch["erosion_area_m2"],
        ch["net_area_m2"],
    )
    np.testing.assert_allclose(
        [
            ch[k]
            for k in (
                "covered_length_m",
                "deposition_area_m2",
                "erosion_area_m2",
                "net_area_m2",
            )
        ],
        [
            17.934929878242155,
            1.3799961436133243,
            1.4324401385372567,
            -0.05244399492393237,
        ],
        atol=1e-8,
        rtol=0,
    )
    model.display.exaggeration = 5
    model.display.show_simple = False
    model.display.show_water = False
    cfg.bends = -1
    full = p.export(model, tmp)
    cfg.bends = 10
    short = p.export(model, tmp, [0])
    arrays = []
    for day in (1, 2):
        for key, n in [("calc", 394), ("bins", 36), ("display", 12)]:
            name = f"XS001_{day}_{key}.csv"
            print(day, key, len(load(full / name)), len(load(short / name)))
            assert len(load(short / name)) == n
            if key != "display":
                assert (short / name).read_bytes() == (
                    full / name
                ).read_bytes()
            else:
                assert len(load(full / name)) == 394
        arrays.append(
            np.asarray(
                [
                    [float(row[k]) for k in ["s_m", "z_m"]]
                    for row in load(short / f"XS001_{day}_calc.csv")
                ]
            )
        )
    assert (
        w.read(short / "analysis.json")["sections"][0]["change"]
        == w.read(full / "analysis.json")["sections"][0]["change"]
    )
    x = np.union1d(*[a[:, 0] for a in arrays])
    y, z = [np.interp(x, *a.T) for a in arrays]
    diff = z - y
    dep = ero = 0
    for a, b, dx in zip(diff, diff[1:], np.diff(x)):
        if a * b < 0:
            dep += dx * max(a, b) ** 2 / (2 * abs(b - a))
            ero += dx * min(a, b) ** 2 / (2 * abs(b - a))
        else:
            dep += dx * max(0, a + b) / 2
            ero -= dx * min(0, a + b) / 2
    print("independent integral", dep, ero, dep - ero)
    assert (
        abs(dep - ch["deposition_area_m2"]) < 1e-8
        and abs(ero - ch["erosion_area_m2"]) < 1e-8
    )
    with patch.object(core, "sediment_change", side_effect=AssertionError):
        pre = p.calculate(
            paths,
            dates,
            "",
            *args[3:],
            stage="preview",
            approve=lambda _: False,
        )
        dest = p.reference(pre, tmp, [0])
        assert sorted(i.suffix for i in dest.iterdir()) == [
            ".json",
            ".pdf",
            ".png",
        ]
        for a, b in [
            (True, True),
            (True, False),
            (False, True),
            (False, False),
        ]:
            model.display.show_comparison = a
            model.display.show_target = b
            if not (a or b):
                fails(lambda: p.figure(model, 0))
                continue
            fig = p.figure(model, 0)
            labels = " ".join(fig.axes[0].get_legend_handles_labels()[1])
            assert (dates[0] in labels) == a and (dates[1] in labels) == b
            assert ("堆積" in labels) == (a and b)
    if output != tmp:
        for f, k in [
            (short, "fixture_10"),
            (full, "fixture_all"),
            (dest, "PREVIEW"),
        ]:
            shutil.copytree(f, output / k, dirs_exist_ok=True)
    assert sorted(["S10", "S01", "S03", "S02"], key=p.natural) == [
        "S01",
        "S02",
        "S03",
        "S10",
    ]
    for val in ["", "abc", "nan", "-inf", "inf", "0", "-1", "1e15", "5.5"]:
        fails(lambda: p.number("近傍", val, 3, 64, True))
    fails(lambda: p.calculate(*args, approve=lambda _: False))
    auto = p.calculate(*args, approve=lambda spans: bool(spans))
    assert (
        auto.changes[0]["status"] == "computed"
        and auto.context["region"]["accepted"]
    )
    print("toggles / natural sort / preview isolated / auto sections OK")
    root, m = w.run(tmp, "area", paths, **opts, evidence="synthetic")
    codes, review = domain.inspect(root, m)
    fails(lambda: domain.adopt(root, dict(review, cells=0)))
    new, b = domain.adopt(root, review)
    assert b["area"]["status"] != m["area"]["status"] and w.manifest(
        root / "manifest.json"
    ) == json.loads(json.dumps(m))
    assert b["files"][b["cache"]] == m["files"][m["cache"]]
    np.testing.assert_array_equal(
        np.load(new / "area/common_mask.npy"), codes == 3
    )
    print(
        "auto mask",
        review["cells"],
        review["area_m2"],
        review["components"],
        review["holes"],
    )
    layer = lines.display(
        lines.detect(Path("demo/line_survey_synthetic.csv"))
    )
    layer.selectAll()
    fixed = lines.freeze(layer, tmp)
    ls = layer_tools.attach(new, b)
    tree = pr.layerTreeRoot()
    assert tree.layerOrder()[0] == fixed
    pairs = [(layer, f) for f in layer.getFeatures()]
    overlay.retire(pairs[:1], [layer])
    assert tree.findLayer(layer.id()).isVisible()
    overlay.retire(pairs, [layer])
    assert not tree.findLayer(layer.id()).isVisible()
    print("foreground, mixed and complete retirement OK")
    pr.clear()
