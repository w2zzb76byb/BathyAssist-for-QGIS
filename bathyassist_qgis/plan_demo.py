"""Synthetic data enter through the ordinary raw import and detector."""

from pathlib import Path
import uuid

from qgis.PyQt.QtWidgets import QFileDialog
from . import layers, lines, workflow
from .i18n import bi


def open_demo(plugin):
    folder = QFileDialog.getExistingDirectory(
        plugin.iface.mainWindow(),
        bi(
            "計画測線デモの保存先（人工データ2日分）",
            "Destination for two synthetic line surveys",
        ),
    )
    if not folder:
        return
    parent = workflow.validate(folder) / (
        "plan_demo_" + uuid.uuid4().hex[:10]
    )
    parent.mkdir()
    sources = []
    for day in (1, 2):
        path = Path(__file__).parent / "demo" / f"plan_day{day}.csv"
        root, meta = workflow.ingest(
            parent, path, "raw", "+09:00", method="line"
        )
        bundle = lines.detect(root / meta["source"], date=meta["info"])
        if [a.id for a in bundle[2]] != ["S01", "S02", "S03"]:
            raise ValueError(
                bi(
                    "デモの検出本数を確認してください。",
                    "Unexpected number of demo transects.",
                )
            )
        sources.append((root, meta, bundle))

    created = []
    for root, meta, bundle in sources:
        layers.input_layer(root, meta)
        layer = lines.display(bundle)
        plugin.originals[layer.id()] = bundle
        created.append(layer)
        layer.selectAll()
    plugin.iface.setActiveLayer(created[-1])
    plugin.iface.zoomToActiveLayer()
    plugin.run("editor")
    ed = plugin.editor
    ed.scope = {layer.id() for layer in created}
    ed.dest = None
    ed.parallel.setChecked(True)
    ed.bearing.clear()
    ed.end.setCurrentIndex(0)
    ed.weight.setCurrentIndex(0)
    for w, value in zip(ed.limits, [2.0, 12.0, 50.0]):
        w.setValue(value)
    ed.refresh()
    ed.compare_plan(demo=True)


# Only these two bundled files have the defined, synthetic vertical reference.
# Never promote a user-selected raw layer, even if dates or names match.
def reference_checksums():
    path = Path(__file__).parent / "demo" / "SHA256SUMS.txt"
    rows = [line.split() for line in path.read_text("ascii").splitlines()]
    if [name for _, name in rows] != ["plan_day1.csv", "plan_day2.csv"]:
        raise ValueError("Invalid demo checksum inventory")
    return tuple(digest for digest, _ in rows)


DEMO_SHA = reference_checksums()
DEMO_DATUM = "SYNTH-100"


def demo_available():
    """Offer the shortcut only in a project with both original demo surveys."""
    from qgis.core import QgsProject

    found = set()
    for layer in QgsProject.instance().mapLayers().values():
        if (
            layers.role(layer) != "raw"
            or not layer.isValid()
            or layer.customProperty("bathyassist/date", "")
            not in ("2000-01-01", "2000-01-02")
            or layer.featureCount() != 222
        ):
            continue
        try:
            path, meta = layers.original(layer)
            if meta.get("method") == "line":
                found.add(workflow.sha(path))
        except (ValueError, OSError, KeyError, TypeError, IndexError):
            continue
    return found.issuperset(DEMO_SHA)


def add_pair(parent):
    """Produce a new, isolated run using the normal water correction chain."""
    import datetime as dt
    from .import_tools import write_water

    sources = [
        Path(__file__).parent / "demo" / f"plan_day{i}.csv" for i in (1, 2)
    ]
    if (
        tuple(map(workflow.sha, sources)) != DEMO_SHA
        or not demo_available()
    ):
        raise ValueError(
            bi(
                "人工デモの原本2日分を確認してください。",
                "Check both original plan demo surveys.",
            )
        )
    folder = workflow.validate(parent) / (
        "plan_pair_" + uuid.uuid4().hex[:10]
    )
    folder.mkdir()
    water = folder / "SYNTHETIC_WATER.xlsx"
    start = dt.date(2000, 1, 1)
    epoch = dt.date(1899, 12, 30)
    # 09:00 on day 1 through 09:05 on day 2, local time, at 5 minute steps.
    values = []
    for minutes in range(540, 1440 + 546, 5):
        day, minute = divmod(minutes, 1440)
        values.append(((start - epoch).days + day, minute / 1440, 100.0))
    write_water(water, values, elevation_only=True)
    root, meta = workflow.run(
        folder,
        "correct",
        sources,
        water=water,
        zone="+09:00",
        correction={"version": 1},
        method="line",
        datum=DEMO_DATUM,
        evidence="Plan demo only. Synthetic water elevation 100 m on both "
        "days. Unchanged bed. Not a field datum.",
        expected=[*DEMO_SHA, workflow.sha(water)],
    )
    if [(s["date"], s["usable"], s["refs"]) for s in meta["surveys"]] != [
        ("2000-01-01", 222, [100.0]),
        ("2000-01-02", 222, [100.0]),
    ]:
        raise ValueError(
            bi(
                "人工デモの水位補正結果を確認してください。",
                "Check the demo water correction.",
            )
        )
    return layers.attach(root, meta)
