from test_dirs import test_dir
import json
from pathlib import Path
from qgis.core import (
    QgsFeature,
    QgsGeometry,
    QgsMapRendererSequentialJob,
    QgsMapSettings,
    QgsRenderContext,
    QgsPointXY,
    QgsRasterLayer,
    QgsVectorLayer,
)
from testflow import layer_tools, opts, paths, pr, sf, w
import numpy as np
import os
import shutil
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtCore import QSize
from qgis.PyQt.QtWidgets import QMessageBox, QMainWindow
from unittest.mock import Mock, patch
from bathyassist_qgis import (
    display_grid as dg,
    spatial,
    spatial_ui as ui,
    merge,
    editor,
    lines,
    datum,
    profiles,
)
from bathyassist_qgis.engine import core
from osgeo import gdal
from qgis.PyQt.QtWidgets import (
    QDialog,
    QComboBox,
    QPushButton,
    QListWidget,
    QFileDialog,
)
import csv
from dataclasses import replace


def draw(ls, width, dpi, bg):
    settings = QgsMapSettings()
    r = ls[-1]
    settings.setDestinationCrs(r.crs())
    settings.setLayers(ls)
    settings.setOutputSize(QSize(width, width // 2))
    settings.setOutputDpi(dpi)
    settings.setExtent(r.extent())
    settings.setBackgroundColor(QColor(bg))
    job = QgsMapRendererSequentialJob(settings)
    job.start()
    job.waitForFinished()
    assert not job.errors()
    return job.renderedImage()


def expect(fn, hint):
    try:
        fn()
    except ValueError as e:
        assert hint in str(e), str(e)
    else:
        raise AssertionError(hint)


def row(g, i, y, angle=0, x=0):
    t = np.radians(angle)
    d = np.array([np.cos(t), np.sin(t)]) * 10
    return dict(
        group=g,
        id=g + str(i),
        date=str(i),
        ab=([x, y] + np.array([-d, d])).tolist(),
    )


rows = [
    row("A", 1, 0, 3),
    row("A", 2, 0.2, 3),
    row("B", 1, 10, -3),
    row("C", 1, 20),
]
rows[-1]["ab"].reverse()
out = merge.parallel(rows)
for r, y in zip(out, [0.1, 10, 20]):
    np.testing.assert_allclose(r["axis"], [1, 0], atol=1e-12)
    np.testing.assert_allclose(np.array(r["ab"])[:, 1], y)
    assert r["group_weight"] == 1 / 3
assert out == merge.parallel(rows[::-1])
for k, r in [
    ("中心法線差", row("A", 2, 4)),
    ("角度差", row("A", 2, 0, 18)),
    ("重複率", row("A", 2, 0, x=18)),
]:
    expect(lambda: merge.combine([rows[0], r]), k)
expect(
    lambda: merge.parallel([row("A", 1, 0), row("B", 1, 10, 90)]), "不定"
)
expect(lambda: merge.parallel([row("A", 1, 0), row("B", 1, 0)]), "同位置")
expect(lambda: merge.parallel(rows + rows), "重複")
expect(lambda: merge.parallel(rows + [row("A", 4, 5)]), "保留")
print(
    "parallel: 3 groups; 2:1:1; axis E; y 0.1/10/20; guards OK", flush=True
)
with test_dir() as tmp:
    tmp = Path(tmp)
    output = Path(os.getenv("RX_ART", tmp))
    org = opts["origin"]
    crs = spatial.crs(org)
    for k, arr in [
        ("flat", np.full((32, 64), 0.4)),
        ("ramp", np.tile(np.linspace(0, 1, 64), (32, 1))),
    ]:
        path = tmp / (k + ".tif")
        spatial.raster(path, arr, (-32.0, 1.0, 0.0, 16.0, 0.0, -1.0), crs)
        r = QgsRasterLayer(str(path), k)
        for n, continuous in [(9, True), (9, False), (5, False)]:
            ui.paint(r, 0, 1, n, continuous, 100, "bed_0")
            for width, dpi, bg in [
                (512, 96, "black"),
                (1024, 300, "white"),
            ]:
                img = draw([r], width, dpi, bg)
                colors = {
                    img.pixel(x, y)
                    for x in range(2, width - 2)
                    for y in range(2, width // 2 - 2)
                }
                if k == "flat":
                    assert len(colors) == 1 and QColor(
                        next(iter(colors))
                    ) != QColor(bg)
                else:
                    assert len(colors) == (64 if continuous else n), len(
                        colors
                    )
                    if width == 512:
                        img.save(str(output / f"ramp_{len(colors)}.png"))
        if k == "ramp":
            ui.paint(r, 0, 1, 5, False, 100, "bed_0", True)
            assert draw([r], 1024, 300, "white").pixel(12, 50) == img.pixel(
                1000, 50
            )
    print(
        "Rendered constant 1 / ramp 64,9,5 distinct "
        "colors at 96 and 300 DPI; reversed endpoints OK",
        flush=True,
    )
    r = None
    del img
    root, m = w.run(tmp, "demo", paths, **opts)
    ls = layer_tools.attach(root, m)
    count = len(pr.mapLayers())
    hashes = {f: w.sha(root / f) for f in m["files"]}
    orig = None
    for on in [False, True, False]:
        rs, meta, stacks = dg.apply(root, m, ls, dict(dg.DEFAULT, grid=on))
        assert len(pr.mapLayers()) == count + 4
        img = draw(stacks[0], 640, 120, "white")
        if on:
            assert orig is not None
            assert img != orig

            for stack, allowed in zip(
                stacks, ({1, 3}, {2, 3}, {3}, {0, 1, 2, 3})
            ):
                vec = stack[0]
                ctx = QgsRenderContext.fromMapSettings(QgsMapSettings())
                renderer = vec.renderer().clone()
                renderer.startRender(ctx, vec.fields())
                try:
                    f = next(vec.getFeatures())
                    for code in [-1, 0, 1, 2, 3]:
                        f["support"] = code
                        ctx.expressionContext().setFeature(f)
                        assert renderer.willRenderFeature(f, ctx) == (
                            code in allowed
                        ), (allowed, code)
                finally:
                    renderer.stopRender(ctx)
            print("4 panels x 5 support codes OK")
        elif orig is not None:
            assert img == orig
        else:
            orig = img
    assert len(list(root.glob("gis_*"))) == 1
    with np.load(root / m["cache"]) as a:
        z = a["z"]
        mask = a["mask"]
        for raster, values in zip(
            rs,
            [
                *z,
                z[1] - z[0],
                np.where(
                    mask, np.isfinite(z[0]) * 1 + np.isfinite(z[1]) * 2, -1
                ),
            ],
        ):
            np.testing.assert_equal(
                gdal.Open(raster.source()).ReadAsArray()[::-1].ravel(),
                values,
            )
    dest, layout = layer_tools.figures(ls[-2], dpi=160)
    assert layout and list(dest.glob("*.pdf"))
    for ext in ["pdf", "png"]:
        shutil.copy(next(dest.glob("*." + ext)), output / ("four." + ext))
    assert hashes == {f: w.sha(root / f) for f in m["files"]}
    print(
        "map ON/OFF pixels, raster arrays, immutable run, 4-panel layout OK",
        flush=True,
    )
    pts = [
        layer_tools.source(v) for v in ls if layer_tools.role(v) == "point"
    ]
    assert any(
        "根拠" in err
        for err in datum.check(pts, "area", "confirmed", True)[1]
    )
    changed = []
    for item in pts:
        expect(
            lambda: datum.revise(tmp, item, "D", "G", "doc", "test", False),
            "再計算",
        )
        fresh, m2 = datum.revise(tmp, item, "D", "G", "doc", "test", True)
        revised = layer_tools.source(layer_tools.attach(fresh, m2)[0])
        assert (
            w.sha(revised[0]) == w.sha(item[0])
            and m2["run_id"] != m["run_id"]
        )
        changed.append(revised)
    assert not datum.check(changed, "area", "confirmed", True)[1]
    assert any(
        "入れ替え" in err
        for err in datum.check(changed[::-1], "area", "confirmed", True)[1]
    )
    a = changed[0][1][1]
    a["datum"] = ""
    assert any(
        "未登録" in e
        for e in datum.check(changed, "area", "confirmed", True)[1]
    )
    assert not datum.check(changed, "area", "preview", True)[1]
    a["datum"] = "E"
    assert any(
        "不一致" in e
        for e in datum.check(changed, "area", "preview", True)[1]
    )
    a["datum"] = "D"
    a["surveys"][0]["refs"] = [99.0]
    assert any(
        "参照" in e
        for e in datum.check(changed, "area", "confirmed", True)[1]
    )
    ss = [
        core.Section("S0" + str(i), [0, y], [40, y])
        for i, y in enumerate([3, 10, 17], 1)
    ]
    args = (
        org,
        ss,
        core.Settings(area_max_edge_m=3, area_radius_m=1.5),
        "area",
        [[-1, -1], [41, -1], [41, 21], [-1, 21]],
    )
    dates = ["2000-01-01", "2000-01-02"]
    with patch.object(core, "sediment_change", side_effect=AssertionError):
        preview = profiles.calculate(
            paths, dates, "", *args, stage="preview"
        )
        fig = profiles.figure(preview, 0)
        assert any("暫定比較" in t.get_text() for t in fig.texts)
        expect(lambda: profiles.export(preview, tmp), "画面")
        fig.savefig(output / "preview_test.png")
    project = profiles.calculate(paths, dates, "D", *args)
    assert all(c["status"] == "computed" for c in project.changes)
    result = profiles.export(project, tmp)
    if output != tmp:
        shutil.copytree(result, output / "profiles", dirs_exist_ok=True)
    assert len(list(result.glob("*.png"))) == 3
    print(
        "metadata revision, preview without "
        "integration, 3 exported sections OK",
        flush=True,
    )
    pr.clear()
    plug = Mock()
    plug.iface.mainWindow.return_value = QMainWindow()
    ed = editor.Editor(plug)
    for row_ in rows:
        ed.uid.setText(row_["group"])
        ed.write(
            sf.geographic(np.array(row_["ab"]), org).tolist(),
            dict(date=row_["date"]),
        )
    layer = ed.one()[0]
    layer.selectAll()
    ed.refresh()
    ed.parallel.setChecked(True)
    with patch.object(
        QMessageBox, "exec", return_value=QMessageBox.StandardButton.No
    ):
        ed.combine()
    assert len(editor.candidates()) == 1
    with patch.object(
        QMessageBox, "exec", return_value=QMessageBox.StandardButton.Yes
    ):
        ed.combine()
    parallel = next(v for v in editor.candidates() if v != layer)
    assert parallel.featureCount() == 3
    parallel.undoStack().undo()
    assert parallel.featureCount() == 0
    parallel.undoStack().redo()
    parallel.selectAll()
    saved = lines.freeze(parallel, tmp)
    assert len(lines.confirmed(saved)) == 3
    assert all(
        "parallel" in json.loads(f["details"]) for f in saved.getFeatures()
    )
    print("parallel dialog cancel/accept/undo/redo/freeze 3 OK")
    pr.clear()

with test_dir() as tmp:
    tmp = Path(tmp)
    origin = opts["origin"]
    plug.job = None
    groups = []
    for n in [0, 1]:
        f = tmp / f"B{n}.csv"
        with (
            open("demo/line_survey_synthetic.csv") as src,
            f.open("w", newline="") as out,
        ):
            writer = csv.writer(out)
            for lat, lon, z, t, ts in csv.reader(src):
                writer.writerow(
                    [
                        float(lat) + n * 0.0000036,
                        lon,
                        z,
                        t,
                        int(ts) + 86400000 * n,
                    ]
                )
        groups.append(
            layer_tools.input_layer(
                *w.ingest(tmp, f, "raw", "+09:00", method="line")
            )
        )
    ed = editor.Editor(plug)
    created = []
    plug.start = lambda work, done: done(
        work(Mock(isCanceled=lambda: False))
    )
    plug.add_lines = lambda bundle: created.append(lines.display(bundle))

    def choose(d):
        d.findChild(QListWidget).selectAll()
        return 1

    with patch.object(QDialog, "exec", choose):
        ed.batch()
    assert [v.featureCount() for v in created] == [3, 3]
    for v in created:
        v.selectAll()
    ed.refresh()
    ed.parallel.setChecked(True)
    with patch.object(
        QMessageBox, "exec", return_value=QMessageBox.StandardButton.Yes
    ):
        ed.combine()
    layer = next(v for v in editor.candidates() if v not in created)
    saved = lines.freeze(layer, tmp)
    poly = QgsVectorLayer("Polygon?crs=EPSG:4326", "outer", "memory")
    f = QgsFeature()
    f.setGeometry(
        QgsGeometry.fromPolygonXY(
            [
                [
                    QgsPointXY(x, y)
                    for y, x in sf.geographic(
                        np.array(
                            [
                                [-2, -2],
                                [42, -2],
                                [42, 22],
                                [-2, 22],
                                [-2, -2],
                            ]
                        ),
                        origin,
                    )
                ]
            ]
        )
    )
    poly.dataProvider().addFeature(f)
    poly.updateExtents()
    pr.addMapLayer(poly)
    poly.selectAll()
    imported = []
    for path in paths:
        root, m = w.run(
            tmp, "import", [path], datum="D", evidence="synthetic material"
        )
        imported += layer_tools.attach(root, m)

    saved_plots = []

    def click(d):
        if d.objectName() == "bathyassist_outputs":
            from bathyassist_qgis import outputs

            chooser = d.findChild(QComboBox)
            with patch.object(
                outputs.QDesktopServices, "openUrl"
            ) as launch:
                launch.return_value = True
                if chooser:
                    chooser.setCurrentIndex(chooser.count() - 1)
                next(
                    b
                    for b in d.findChildren(QPushButton)
                    if b.text() == "PDFを開く"
                ).click()
                launch.assert_called_once()
                path = Path(launch.call_args.args[0].toLocalFile())
                assert path.is_file() and path.suffix == ".pdf"
                saved_plots.append(path.stem)
            return 1

        def setbox(name, layer):
            b = d.findChild(QComboBox, name)
            b.setCurrentIndex(b.findData(layer.id()))

        d.findChild(QComboBox, "stage").setCurrentIndex(2)
        setbox("base", imported[0])
        setbox("target", imported[1])
        setbox("lines", saved)
        setbox("outer", poly)
        from qgis.PyQt.QtWidgets import QLineEdit, QCheckBox

        def press(text):
            next(
                b for b in d.findChildren(QPushButton) if b.text() == text
            ).click()

        step = d.findChild(QLineEdit, "output_step_m")
        for bad in ["", "abc", "-1", "NaN", "inf", "0", "1e20"]:
            step.setText(bad)
            press("計算")
            assert warn.called and "間隔" in warn.call_args.args[2]
            warn.reset_mock()
        step.setText("0.05")
        d.findChild(QLineEdit, "bin_m").setText("0.5")
        press("計算")
        assert not warn.called, warn.call_args
        ix = d.findChild(QComboBox, "sectionIndex")
        assert ix.currentIndex() == 0
        ix.setCurrentIndex(1)
        press("計算")
        assert ix.currentIndex() == 1
        items = d.findChild(QListWidget)
        items.item(0).setSelected(True)
        items.item(2).setSelected(True)
        with patch.object(core, "make_profile", side_effect=AssertionError):
            source = d.findChild(QCheckBox, "comparison")
            target = d.findChild(QCheckBox, "target")
            target.setChecked(False)
            source.setChecked(False)
            assert not next(
                b
                for b in d.findChildren(QPushButton)
                if b.text() == "全測線を保存"
            ).isEnabled()
            source.setChecked(True)
            press("現在の測線を保存")
            target.setChecked(True)
            press("選択測線を保存")
            assert not warn.called, warn.call_args
        for e in list(tmp.glob("sections_*")):
            if not e.is_dir():
                continue
            record = json.loads((e / "analysis.json").read_text())
            ids = [v["file"] for v in record["sections"]]
            assert ids in [["XS002"], ["XS001", "XS003"]]
            assert len(list(e.glob("*.png"))) == len(ids)
            e.rename(tmp / ("subset_" + e.name))
        assert len(list(tmp.glob("subset_sections_*"))) == 2
        print(
            "GUI recover -> selection preserved -> "
            "source and subset saved without interpolation"
        )
        for text in ["計算", "全測線を保存"]:
            next(
                b for b in d.findChildren(QPushButton) if b.text() == text
            ).click()
            assert not warn.called, warn.call_args
        return 1

    with (
        patch.object(QDialog, "exec", click),
        patch.object(
            QFileDialog, "getExistingDirectory", return_value=str(tmp)
        ),
        patch.object(QMessageBox, "information"),
        patch.object(QMessageBox, "warning") as warn,
    ):
        profiles.dialog(plug)
    assert saved_plots == ["XS002", "XS003", "XS003"]
    record = json.loads(
        next(tmp.glob("sections_*/analysis.json")).read_text()
    )
    assert len(record["sections"]) == 3 and all(
        s["change"]["status"] == "computed" for s in record["sections"]
    )
    print(
        "batch registered raw layers -> parallel -> "
        "freeze -> confirmed 3-section GUI export OK"
    )
    pr.clear()
a = project.results[0][0]
b = replace(a, z=a.z + 0.1)
test = core.sediment_change(a, b)
np.testing.assert_allclose(
    test["deposition_area_m2"], 0.1 * test["covered_length_m"]
)
empty = replace(b, valid_edges=np.zeros_like(b.valid_edges))
print(
    "legacy support tolerance (m)",
    core.sediment_change(a, empty).get("covered_length_m"),
)
assert (
    test["erosion_area_m2"] == 0
    and profiles.checked_change(a, empty)["status"] == "blocked"
)
np.testing.assert_equal(profiles.checked_change(a, b), test)
print("known +0.1 m and no common edges OK")
