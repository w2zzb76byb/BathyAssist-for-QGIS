import json
import tempfile
from pathlib import Path
from qgis.core import (
    QgsCoordinateReferenceSystem,
    QgsExpression,
    QgsExpressionContext,
    QgsFeature,
    QgsField,
    QgsFields,
    QgsRenderContext,
)
from testflow import layer_tools, opts, paths, pr, sf, w
from bathyassist_qgis import merge, lines, profiles as p, editor
from bathyassist_qgis.engine import core
import numpy as np
import os
from bathyassist_qgis import spatial_ui
from qgis.gui import QgsMapCanvas, QgsMapToolPan
from qgis.PyQt.QtWidgets import (
    QComboBox,
    QDialog,
    QMessageBox,
    QPushButton,
    QLabel,
)
from unittest.mock import patch


def row(i, y=0, x=0, day="A"):
    return dict(id=str(i), date=day, group="S", ab=[[x, y], [x + 10, y]])


def deny(r):
    try:
        merge.combine(r)
    except ValueError:
        return
    raise AssertionError(r)


a = row(1, -0.2)
b = row(2, 0.2)
r = merge.combine([a, b])
assert r["ab"] == [[0.0, 0.0], [10.0, 0.0]] and r["rmse_m"] == 0.2
assert r == merge.combine([b, a])
assert merge.combine([a, dict(b, ab=b["ab"][::-1])])["ab"] == r["ab"]
for i, left in enumerate([[2, 10], [1, 11], [0, 12]]):
    assert np.array_equal(
        np.array(merge.combine([row(1), row(2, x=2)], i)["ab"])[:, 0], left
    )
assert merge.combine([a, b, row(3, day="B")])["weights"] == [0.25, 0.25, 0.5]
for case in (
    [],
    [a],
    [a, a],
    [a, row(2, 4)],
    [a, row(2, x=15)],
    [a, dict(b, group="X")],
    [a, dict(b, derived=True)],
    [a, dict(b, ab=[[0, 0], [0, 10]])],
    [a, row(2, np.nan)],
    [a, dict(b, ab=[[0, 0]] * 2)],
):
    deny(case)
z = core.local_stats(
    np.zeros(4),
    np.array([-0.8, -0.6, -0.5, -0.3]),
    np.array([[0, 0], [0, 0], [1, 1], [2, 2]]),
    0.5,
)[0]
np.testing.assert_allclose(
    [z["q25_m"], z["q75_m"], z["iqr_m"]], [-0.6, -0.4, 0.2]
)
np.testing.assert_allclose(
    core.positive_negative_integral(
        np.array([0, 2, 3]), np.array([-1, 1, 7]), np.array([True, False])
    ),
    [0.5, 0.5],
)
print("merge, IQR, integral OK", flush=True)
with tempfile.TemporaryDirectory() as tmp:
    folder = Path(os.getenv("EXAMPLE_DIR", tmp))
    sec = core.Section("S01", [0, 10], [40, 10])
    org = opts["origin"]
    poly = [[-1, -1], [41, -1], [41, 21], [-1, 21]]
    for method in ("IDW", "TIN"):
        model = p.calculate(
            paths,
            ["2000-01-01", "2000-01-02"],
            opts["datum"],
            org,
            [sec],
            core.Settings(
                area_method=method, area_max_edge_m=3, area_radius_m=1.5
            ),
            "area",
            poly,
        )
        assert model.changes[0]["status"] == "computed"
    x = model.results[-1][0]
    orig = x.z.copy()
    print(p.export(model, folder), flush=True)
    model.display.show_iqr = False
    model.display.show_points = False
    model.display.show_comparison = False
    model.settings.bends = 4
    model.display.height_mode = p.display.HEIGHT_MODES[1]
    fig = p.figure(model, 0)
    assert fig.comparison_date is None
    fig.savefig(folder / "single.png")
    np.testing.assert_equal(orig, x.z)
    path = Path("demo/line_survey_synthetic.csv")
    bundle = lines.detect(path)
    layer = lines.display(bundle)
    try:
        lines.freeze(layer, folder)
    except ValueError:
        pass
    else:
        raise AssertionError("silent freeze")
    from unittest.mock import Mock
    from qgis.PyQt.QtWidgets import QMainWindow

    plug = Mock()
    plug.iface.mainWindow.return_value = QMainWindow()
    ed = editor.Editor(plug)
    layer.selectAll()
    ed.refresh()
    assert len(list(ed.selected())) == 3
    ed.write([[10, -150], [10, -149.999]], {})
    ed.shift.setText("1,2,20")
    ed.transform()
    ed.flip()
    sl = ed.one()[0]
    saved = lines.freeze(sl, Path(tmp))
    assert lines.confirmed(saved)
    for filt in [False, True]:
        sec = bundle[2]
        m = p.calculate(
            [path],
            ["2000-01-01"],
            "",
            bundle[1],
            sec,
            core.Settings(track_filter=filt),
            "line",
        )
        assert len(m.results[0]) == 3
        p.figure(m, 0)
    print("direct, editor, GPKG and area profiles OK")
for step, dec in [(0.1, 1), (0.025, 3)]:
    exp = QgsExpression(spatial_ui.label_expression(step, 0))
    assert not exp.hasParserError()
    feat = QgsFeature()
    fields = QgsFields()
    from qgis.PyQt.QtCore import QVariant

    fields.append(QgsField("value_m", QVariant.Double))
    feat.setFields(fields, True)
    for v in [-1e-14, step, step * 3]:
        feat.setAttributes([v])
        ctx = QgsExpressionContext()
        ctx.setFeature(feat)
        val = exp.evaluate(ctx)
        assert val == format(0 if abs(v) < 1e-10 else v, f".{dec}f"), val
with tempfile.TemporaryDirectory() as tmp:
    root, m = w.run(Path(tmp), "demo", paths, **opts)
    layers = layer_tools.attach(root, m)
    for on in (True, False):
        spatial_ui.visibility(layers, on, on)
        for layer in layers:
            if layer_tools.role(layer) == "bed":
                from qgis.PyQt.QtCore import Qt

                assert (
                    layer.renderer()
                    .symbols(QgsRenderContext())[0]
                    .symbolLayer(0)
                    .strokeStyle()
                    != Qt.PenStyle.NoPen
                ) == on
    pr.clear()
print("label and grid display OK")
with tempfile.TemporaryDirectory() as tmp:
    root, m = w.run(Path(tmp), "demo", paths, **opts)
    layers = layer_tools.attach(root, m)
    bed = next(v for v in layers if layer_tools.role(v) == "bed")
    bed.selectByIds(
        [next(f.id() for f in bed.getFeatures() if f["support"] == 3)]
    )
    ids = spatial_ui.component_ids(bed)
    assert len(ids) == 1
    dest, r = spatial_ui.spatial.export(root, m, exclude=ids, panels=True)
    spatial_ui.derived_layout(root, m, dest, r, True)
    assert (dest / "four.png").is_file() and (dest / "four.pdf").is_file()
    assert np.isclose(
        r["original"]["common_m2"] - r["derived"]["common_m2"], r["removed_m2"]
    )
    print("component selection and derived panels OK", ids, r["removed_m2"])
    pr.clear()
with tempfile.TemporaryDirectory() as tmp:
    plug.drawing = None
    canvas = QgsMapCanvas()
    canvas.setDestinationCrs(QgsCoordinateReferenceSystem("EPSG:4326"))
    plug.iface.mapCanvas.return_value = canvas
    pan = QgsMapToolPan(canvas)
    canvas.setMapTool(pan)
    line = lines.display(bundle)
    canvas.setLayers([line])
    canvas.setExtent(line.extent())
    ed = editor.Editor(plug)
    ed.refresh()
    ed.pick()
    plug.drawing.pick(next(line.getFeatures()).geometry().asPolyline()[0])
    assert line.selectedFeatureCount() == 1
    plug.drawing.stop()
    assert line.selectedFeatureCount() == 0 and canvas.mapTool() == pan
    line.selectAll()
    frozen = lines.freeze(line, Path(tmp))
    root, m = w.run(Path(tmp), "demo", paths, **opts)
    points = [
        v
        for v in layer_tools.attach(root, m)
        if layer_tools.role(v) == "point"
    ]

    def interact(d):
        for b in d.findChildren(QComboBox):
            if b.findData(frozen.id()) > 0:
                b.setCurrentIndex(b.findData(frozen.id()))
            if b.objectName() == "target":
                b.setCurrentIndex(b.findData(points[0].id()))
                interact.used = True
        next(
            b for b in d.findChildren(QPushButton) if b.text() == "計算"
        ).click()
        assert any(
            label.pixmap() is not None and not label.pixmap().isNull()
            for label in d.findChildren(QLabel)
        ), warning.call_args
        return 0

    with (
        patch.object(QDialog, "exec", interact),
        patch.object(QMessageBox, "warning") as warning,
    ):
        p.dialog(plug)
    print("map pick, cancel, layer to profile dialog preview OK")
    canvas.setLayers([])
    pr.clear()
with tempfile.TemporaryDirectory() as tmp:
    ed = editor.Editor(plug)
    ed.uid.setText("S01")
    for day, y in [("A", -0.2), ("B", 0.2)]:
        ed.write(
            sf.geographic(np.array([[0, y], [10, y]]), org).tolist(),
            dict(date=day),
        )
    candidates = ed.one()[0]
    candidates.selectAll()
    ed.refresh()
    plug.iface.activeLayer.return_value = candidates
    with patch.object(
        QMessageBox, "exec", return_value=QMessageBox.StandardButton.Yes
    ):
        ed.combine()
    assert candidates.featureCount() == 3
    ed.history(False)
    assert candidates.featureCount() == 2
    ed.history(True)
    assert candidates.featureCount() == 3
    merged = next(
        f
        for f in candidates.getFeatures()
        if "merge" in json.loads(f["details"])
    )
    candidates.selectByIds([merged.id()])
    saved = lines.freeze(candidates, Path(tmp))
    info = json.loads(next(saved.getFeatures())["details"])
    assert (
        abs(info["merge"]["rmse_m"] - 0.2) < 1e-6
        and info["revision"]
        and info["section_uuid"]
    )
    print("multi-date merge, undo/redo, provenance OK")
    pr.clear()
