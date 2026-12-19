"""Only accepts the bundled artificial hashes. Never export user paths."""

from .i18n import tr as _t
import csv
import sys
import platform
import math
from pathlib import Path
from . import workflow as w


def compare(area):
    area = Path(area)
    meta = w.read(area / "metadata.json")
    demo = Path(__file__).parent / "demo"
    hashes = [w.sha(demo / f"area_{x}.csv") for x in ("before", "after")]
    if (
        [i["sha256"] for i in meta["inputs"]] != hashes
        or meta["origin"] != [10, -150]
        or meta["outer"]
        or meta["holes"]
        or meta["settings"]
        != w.read(demo / "demo_conditions.json")["area_options"]
    ):
        raise ValueError(_t("標準人工デモ以外は診断できません。"))

    def grid(p):
        with p.open(encoding="utf-8-sig") as f:
            return list(csv.DictReader(f))

    old = grid(demo / "reference_grid.csv")
    new = grid(next(area.glob("*grid.csv")))
    if len(old) != len(new) or meta["shape"] != [42, 82]:
        raise ValueError(_t("格子数・形状が異なります。"))
    report = {
        "input_sha256": hashes,
        "shape": meta["shape"],
        "settings": meta["settings"],
        "origin": meta["origin"],
        "order_xy": 0,
        "support": 0,
        "mask": 0,
        "cell_ids": [],
        "max_m": 0,
    }
    for a, b in zip(old, new):
        report["order_xy"] += int(
            any(a[k] != b[k] for k in ("id", "east_m", "north_m"))
        )
        report["support"] += int(a["support"] != b["support"])
        change = False
        for k in ("before_m", "after_m", "delta_m"):
            if bool(a[k]) != bool(b[k]):
                report["mask"] += 1
            elif a[k]:
                diff = abs(float(a[k]) - float(b[k]))
                if not math.isfinite(diff):
                    raise ValueError(_t("非有限値"))
                report["max_m"] = max(report["max_m"], diff)
                if diff > 1e-9:
                    change = True
        if change:
            report["cell_ids"].append(int(b["id"]))
    baseline = grid(demo / "expected_summary.csv")[0]
    values = grid(next(area.glob("*summary.csv")))[-1]
    report["values"] = {
        k: float(values[k])
        for k in ["deposit_m3", "erosion_m3", "net_m3", "common_m2"]
    }
    report["difference"] = {
        k: v - float(baseline[k]) for k, v in report["values"].items()
    }
    report["plugin"] = meta["plugin_version"]
    return report


def record(folder):
    import scipy
    from osgeo import gdal, osr
    from qgis.core import Qgis

    out = compare(folder / "area")
    out.update(
        os=platform.system(),
        python=sys.version.split()[0],
        qgis=Qgis.QGIS_VERSION,
        numpy=w.np.__version__,
        scipy=scipy.__version__,
        gdal=gdal.VersionInfo("RELEASE_NAME"),
        proj=[osr.GetPROJVersionMajor(), osr.GetPROJVersionMinor()],
        engine={
            p.name: w.sha(p)
            for p in (Path(__file__).parent / "engine").glob("*.py")
        },
    )
    target = folder / "demo_diagnostic.json"
    with target.open("x", encoding="utf8") as f:
        w.json.dump(out, f, ensure_ascii=False, indent=2)
