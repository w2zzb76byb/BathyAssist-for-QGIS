"""Real QGIS widgets, grid providers and layouts, with an \
offscreen interface."""

from test_dirs import test_dir

import os
import shutil
from pathlib import Path
from unittest.mock import Mock, patch
import numpy as np
from qgis.PyQt import sip
from qgis.PyQt.QtWidgets import (
    QDialog,
    QMainWindow,
    QPushButton,
    QLineEdit,
    QComboBox,
    QCheckBox,
    QLabel,
    QMessageBox,
    QWidget,
)
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QImage, QColor
from qgis.core import (
    QgsApplication,
    QgsProject,
    QgsLayoutItemMap,
    QgsLayoutItemLabel,
)
from qgis.gui import QgsMessageBar, QgsLayoutView, QgsMapCanvas
from osgeo import gdal, ogr
from bathyassist_qgis import (
    classFactory,
    workflow as w,
    forms,
    domain,
    layers as L,
    datum,
    display_grid as dg,
    support_classes as sc,
    boundary_audit as ba,
)
from bathyassist_qgis.engine import surface as sf

app = QgsApplication([], False)
app.initQgis()
project = QgsProject.instance()
data = [
    Path(w.__file__).parent / "demo" / ("area_" + k + ".csv")
    for k in ("before", "after")
]


def fail(fn):
    try:
        fn()
    except ValueError:
        return
    raise AssertionError("operation must stop")


def click(d, part):
    next(b for b in d.findChildren(QPushButton) if part in b.text()).click()


def choose(box, layer):
    i = box.findData(layer.id())
    assert i > 0
    box.setCurrentIndex(i)


def test_datum(root, pts, p):
    hashes = [w.sha(L.source(x)[0]) for x in pts]
    changed = []
    for point in pts:
        item = L.source(point)
        fail(lambda: datum.revise(root, item, "D", "", "", "", True))
        fail(
            lambda: datum.revise(
                root, item, "", "", "", "", True, confirmed=False
            )
        )
        target, m = datum.revise(
            root, item, "D", "", "", "", True, confirmed=False
        )
        assert (
            not m["evidence"]
            and m["datum_revision"]["confirmed_utc"] is None
        )
        assert (
            m["datum_revision"]["state"] == "name_only"
            and m["datum"] == "D"
        )
        assert not domain_ready(m)
        changed.extend(L.attach(target, m))
    items = [L.source(x) for x in changed]
    assert not datum.check(items, "area", "preview", True)[1]
    assert (
        len(
            [
                e
                for e in datum.check(items, "area", "confirmed", True)[1]
                if "根拠" in e
            ]
        )
        == 2
    )
    assert (
        hashes
        == [w.sha(L.source(x)[0]) for x in changed]
        == [w.sha(L.source(x)[0]) for x in pts]
    )

    def fill(d):
        choose(d.findChild(QComboBox), pts[0])
        fields = d.findChildren(QLineEdit)
        fields[0].setText("TRIAL")
        check = d.findChild(QCheckBox)
        check.setChecked(True)
        click(d, "新版")
        assert not p.show.called
        check.setChecked(False)
        click(d, "新版")
        return 1

    with (
        patch.object(QDialog, "exec", fill),
        patch.object(p, "show") as show,
        patch.object(QMessageBox, "warning") as warning,
        patch(
            "qgis.PyQt.QtWidgets.QFileDialog.getExistingDirectory",
            return_value=str(root),
        ),
    ):
        datum.dialog(p)
        assert show.call_count == warning.call_count == 1
        _, m = show.call_args.args[0]
        assert (
            m["datum"] == "TRIAL"
            and not m["evidence"]
            and m["surveys"][0]["sha256"] == hashes[0]
        )
    print("unverified/verified gate and immutable source hashes OK")


def domain_ready(m):
    return m["evidence"] and m["datum"]


def test_inputs(root, ls, p):
    pts = ls[:2]
    beds = ls[2:4]
    from bathyassist_qgis.saved_form import settings_for_pair
    import copy

    original = [L.binding(x) for x in beds]
    for key in (
        "origin",
        "outer",
        "shape",
        "grid_first_center",
        "reference_m",
        "gis_crs",
        "edge_policy",
        "boundary_contact_m",
        "inside_only",
    ):
        altered = copy.deepcopy(original)
        for r, m, i in altered:
            m["area"].setdefault("grid_first_center", [0.0, 0.0])
        altered[1][1]["area"][key] = "different"
        fail(lambda: settings_for_pair(altered))
    altered = copy.deepcopy(original)
    altered[1][1]["area"]["settings"]["h"] = 0.25
    fail(lambda: settings_for_pair(altered))
    p.points = [x.id() for x in pts[::-1]]

    def boxes(d):
        return [d.findChild(QComboBox, "source" + str(i)) for i in range(2)]

    def entry(d):
        a, b = boxes(d)
        assert a.currentData() is None and b.currentData() is None
        ids = [a.itemData(i) for i in range(1, a.count())]
        dt = [
            project.mapLayer(i).customProperty("bathyassist/date")
            for i in ids
        ]
        assert dt == sorted(dt)
        h = d.findChild(QLineEdit, "option_h")
        eps = d.findChild(QLineEdit, "threshold")
        sens = d.findChild(QCheckBox, "option_sensitivity")
        sens.setChecked(True)
        h.setText("0.75")
        choose(a, pts[0])
        choose(b, pts[1])
        click(d, "⇄")
        assert (
            a.currentData() == pts[1].id()
            and b.currentData() == pts[0].id()
        )
        choose(a, beds[0])
        go = next(
            b for b in d.findChildren(QPushButton) if "入力概要" in b.text()
        )
        assert not go.isEnabled()
        choose(b, beds[1])
        assert go.isEnabled(), d.findChild(QLabel, "inherited").text()
        locked = [
            u
            for u in d.findChildren(QWidget)
            if u.objectName().startswith("option_")
        ]
        assert len(locked) >= 18 and all(not u.isEnabled() for u in locked)
        assert h.text() == "0.5" and not sens.isChecked()
        assert eps.isEnabled()
        assert all(
            not b.isEnabled()
            for b in d.findChildren(QPushButton)
            if b.text() in ("解除", "地図で描く", "頂点編集（別名）")
        )
        assert (
            d.findChild(QLineEdit, "option_datum").text()
            == "SYNTHETIC_DATUM"
        )
        eps.setText("0.1")
        click(d, "⇄")
        assert (
            b.currentData() == beds[0].id()
            and a.currentData() == beds[1].id()
        )
        click(d, "⇄")
        go.click()
        assert (
            a.currentData() == beds[0].id()
            and b.currentData() == beds[1].id()
        )
        choose(a, pts[0])
        choose(b, pts[1])
        assert h.text() == "0.75" and h.isEnabled() and sens.isChecked()
        choose(a, beds[0])
        choose(b, beds[1])
        go.click()
        return 1

    with (
        patch.object(QDialog, "exec", entry),
        patch.object(forms, "ask", side_effect=[False, True]) as confirm,
        patch.object(p, "start") as start,
        patch.object(QMessageBox, "warning") as warning,
    ):
        p.run("area")
        assert not warning.called, warning.call_args
        assert confirm.call_count == 2 and start.call_count == 1
        summary = confirm.call_args.args[2]
        assert all(
            key in summary
            for key in (
                "表示専用",
                "保存面から継承",
                "0.5 m",
                "閾値",
                "再補間なし",
            )
        )
        task = Mock(isCanceled=lambda: False, progress=lambda: 0)
        with patch.object(
            sf, "grid", side_effect=AssertionError("unexpected grid")
        ):
            result = start.call_args.args[0](task)
        assert result[1]["area"]["settings"]["epsilon"] == 0.1
        assert result[1]["area"]["selected_summary"]["common_m2"] == 720

    def forward(d):
        if "数値保存完了" in d.windowTitle():
            click(d, "04 河床変動")
            return 1
        assert all(b.currentData() for b in boxes(d))
        assert [L.binding(forms.selected(b))[2] for b in boxes(d)] == [0, 1]
        assert any("引継ぎ" in i.text() for i in d.findChildren(QLabel))
        return 0

    with patch.object(QDialog, "exec", forward):
        forms.show(p, w.run(root, "import", data))

    def invalid(d):
        a, b = boxes(d)
        choose(a, beds[0])
        choose(b, other[1])
        assert not next(
            b for b in d.findChildren(QPushButton) if "入力概要" in b.text()
        ).isEnabled()
        assert "異な" in d.findChild(QLabel, "inherited").text()
        choose(b, beds[1])
        assert next(
            b for b in d.findChildren(QPushButton) if "入力概要" in b.text()
        ).isEnabled()
        return 0

    visited = []

    def profile_default(d):
        visited.append(d.windowTitle())
        assert d.findChild(QComboBox, "base").currentData() is None
        assert d.findChild(QComboBox, "target").currentData() is None
        return 0

    with patch.object(QDialog, "exec", profile_default):
        p.run("sections")
        assert len(visited) == 1
    other = L.attach(
        *w.run(
            root,
            "area",
            data,
            datum="SYNTHETIC_DATUM",
            evidence="synthetic",
            opt=sf.Options(h=1.0),
        )
    )
    with patch.object(QDialog, "exec", invalid):
        p.run("area")
    print(
        "normal startup, explicit handoff, swap, "
        "back, lock/restore and no interpolation OK"
    )
    return result


def test_coordinates(folder, m, layers):
    codes, review = domain.inspect(folder, m)
    assert review["cells"] == 2880
    rs, _, _ = dg.apply(folder, m, layers, dg.DEFAULT)
    palette = {k: hex for k, hex, _ in sc.CLASSES}
    labels = {k: title for k, _, title in sc.CLASSES}
    assert [palette[k] for k in range(-1, 4)] == [
        "#ffffff",
        "#939ca8",
        "#f3bd49",
        "#ac78d2",
        "#248b71",
    ]
    raster = gdal.Open(rs[-1].source())
    gt = raster.GetGeoTransform()
    values = raster.ReadAsArray()
    rgb = sc.north_up(codes)
    vector = ogr.Open(str(folder / m["grid"]))
    grid = vector.GetLayer()
    with np.load(folder / m["cache"]) as cache:
        z, mask = cache["z"], cache["mask"]
        assert np.array_equal(values[::-1], codes)
        for f in grid:
            i = f["id"]
            r, c = divmod(i, codes.shape[1])
            z0, z1 = z[:, i]
            expect = (
                int(np.isfinite(z0)) + 2 * int(np.isfinite(z1))
                if mask[i]
                else -1
            )
            assert (
                expect == codes[r, c] == f["support"] == values[-1 - r, c]
            )
            assert abs(gt[0] + (c + 0.5) * gt[1] - f["east_m"]) < 1e-9
            assert (
                abs(gt[3] + (len(values) - r - 0.5) * gt[5] - f["north_m"])
                < 1e-9
            )
            assert (
                QColor(*map(int, rgb[-1 - r, c])).name() == palette[expect]
            )
    shader = rs[-1].renderer().shader().rasterShaderFunction()
    assert [
        (int(k.value), k.color.name(), k.label)
        for k in shader.colorRampItemList()
    ] == list(sc.CLASSES)
    assert codes[20, 2] == 1 and codes[20, -3] == 2 and codes[20, 40] == 3
    assert set(labels) == {-1, 0, 1, 2, 3}
    print(
        "all support codes, RGB samples, "
        "raster affine and GPKG centres verified"
    )
    return rs


def test_windows(p, change, root):
    records = []

    class LayoutView(QgsLayoutView):
        def zoomFull(self):
            self.fits += 1
            super().zoomFull()

    class Window(QMainWindow):
        def raise_(self):
            self.raised += 1
            super().raise_()

        def activateWindow(self):
            self.activated += 1
            super().activateWindow()

    def new_window(layout):
        win = Window()
        win.resize(980, 640)
        win.raised = win.activated = 0
        view = LayoutView(win)
        view.fits = 0
        win.setCentralWidget(view)
        view.setCurrentLayout(layout)
        bar = QgsMessageBar(win)
        win.setMenuWidget(bar)
        records.append((win, view, bar, layout))
        return Mock(
            window=lambda: win, view=lambda: view, messageBar=lambda: bar
        )

    p.iface.openLayoutDesigner.side_effect = new_window
    p.last["change"] = change.id()
    names = []

    def accept(d):
        assert d.findChild(QComboBox).currentData() == change.id()
        d.findChildren(QComboBox)[1].setCurrentText("160")
        return 1

    with (
        patch.object(QDialog, "exec", accept),
        patch.object(QMessageBox, "information") as modal,
    ):
        for i in range(5):
            forms.simple(p, "four")
            assert len(records) == i
            for _ in range(5):
                app.processEvents()
            assert not modal.called and len(records) == i + 1
            win, view, bar, layout = records[-1]
            assert win.activated == win.raised == 1 and view.fits >= 1
            assert (
                not win.windowFlags() & Qt.WindowType.WindowStaysOnTopHint
            )
            assert win.isVisible() and bar.currentItem() is not None
            with patch(
                "bathyassist_qgis.outputs.QDesktopServices.openUrl",
                return_value=True,
            ) as launch:
                for key in ["PDFを開く", "画像を開く", "保存先を開く"]:
                    click(bar.currentItem(), key)
                pdf, png, out = [
                    Path(c.args[0].toLocalFile())
                    for c in launch.call_args_list
                ]
                assert pdf == out / (out.name + ".pdf") and pdf.is_file()
                assert png == out / (out.name + ".png") and png.is_file()
            assert (
                len(
                    [
                        x
                        for x in layout.items()
                        if isinstance(x, QgsLayoutItemMap)
                    ]
                )
                == 4
            )
            labels = " ".join(
                x.text()
                for x in layout.items()
                if isinstance(x, QgsLayoutItemLabel)
            )
            assert (
                "720.000" in labels
                and "±0.1 m" in labels
                and "28.315" in labels
            )
            names.append(layout.name())
            win.close()
            app.processEvents()
    assert (
        len(set(names)) == 5 and not p.iface.messageBar().pushWarning.called
    )
    outputs = sorted(root.glob("*_four*"))
    assert len(outputs) == 5
    for d in outputs:
        assert next(d.glob("*.pdf")).read_bytes().startswith(b"%PDF")
        image = QImage(str(next(d.glob("*.png"))))
        assert not image.isNull()

        def pixel(x, y):
            return image.pixelColor(
                round(image.width() * x / 297),
                round(image.height() * y / 210),
            ).name()

        assert (
            pixel(162, 143) == "#f3bd49"
            and pixel(277, 143) == "#ac78d2"
            and pixel(216, 143) == "#248b71"
        ), [pixel(x, 143) for x in (162, 277, 216)]
    if os.getenv("RX_ART"):
        for ext in ("pdf", "png"):
            shutil.copy(
                next(outputs[0].glob("*." + ext)),
                Path(os.environ["RX_ART"]) / ("threshold_0.1." + ext),
            )
    print(
        "5 layouts, unique destinations, widget activation "
        "requests, fit, palette pixels and report labels OK"
    )
    for win, view, bar, layout in records:
        sip.delete(win)
    p.iface.openLayoutDesigner.side_effect = None


def test_orientation(root):
    from bathyassist_qgis.engine import core
    from boundary_cases import rect, origin

    square = rect(0.0, 0.0, 4.0, 4.0)
    xy = np.array([[x, y] for x in range(5) for y in range(5)], float)
    obs = (xy, np.ones((25, 6)))
    areas = []
    for norm in (False, True):
        for poly in (square, square[::-1]):
            rings, _ = ba.oriented([poly], norm)
            q, shape, z, mask, surfs = sf.grid(
                [obs], sf.Options(h=0.5, edge=1.45), rings[0], []
            )
            areas.append(int(np.isfinite(z[0]).sum()) * 0.25)
    assert areas == [16.0, 4.0, 16.0, 16.0], areas
    outer, hole = ba.oriented([square[::-1], rect(1, 1, 3, 3)[::-1]], True)[
        0
    ]
    assert core.inside_region(
        np.array([[0.0, 2.0], [1.0, 2.0], [0.5, 0.5], [2.0, 2.0]]),
        outer,
        [hole],
    ).tolist() == [True, False, True, False]
    from boundary_cases import run

    sub = root / "B11"
    run(sub, ("B11", [square], xy, 0.5, 0.2))
    inputs = [sub / "day_1.csv", sub / "day_2.csv"]
    ll = sf.geographic(np.array(square), origin).tolist()
    opts = dict(
        datum="D",
        evidence="fixture",
        origin=origin,
        opt=sf.Options(h=0.5, edge=1.45),
    )
    for norm in (False, True):
        for poly in (ll, ll[::-1]):
            folder, meta = w.run(
                root,
                "area",
                inputs,
                **opts,
                region=[poly],
                normalize_edges=norm,
            )
            a = meta["area"]
            assert a["edge_policy"] == ("ccw" if norm else "as_drawn")
            print(
                "B11 WGS84",
                norm,
                poly == ll,
                a["selected_summary"]["common_m2"],
                a["input_ring_directions"],
                a["inputs"][0]["used_unique"],
            )
            assert "侵食 0.000000" in forms.report(meta)
            assert a["boundary_contact_m"] == (5e-9 if norm else 0.0)
            assert sf.policy.contact_m.get() == 0
            if poly == ll and not norm:
                old_result = folder
            if poly == ll and norm:
                from bathyassist_qgis.compare_local import compare

                diff = compare(old_result / "area", folder / "area")
                assert set(diff["different_conditions"]) == {
                    "edge_policy",
                    "contact_m",
                }
            if norm:
                assert a["selected_summary"]["common_m2"] == 16.0
    with sf.policy.boundary_contact(5e-9):

        def cross(height):
            return core._boundary_cross(
                *(
                    np.array(pt)
                    for pt in [
                        (0.0, 0.0),
                        (4.0, 0.0),
                        (1.0, -height),
                        (1.0, 1.0),
                    ]
                )
            )

        assert cross(1e-6) and not cross(1e-9)
        assert not core.segment_in_region(
            [0.5, 2.0], [3.5, 2.0], outer, [hole]
        )
        assert not core.triangle_in_region(
            np.array([[0.0, 0.0], [4.0, 0.0], [2.0, 4.0]]), outer, [hole]
        )
    _, reuse = w.run(
        root,
        "area",
        inputs,
        **opts,
        beds=[(folder, meta, i) for i in (0, 1)],
    )
    assert (
        reuse["area"]["edge_policy"] == "ccw"
        and reuse["area"]["selected_summary"]["common_m2"] == 16.0
    )
    print(
        "B11 reversed square, legacy/CCW m2",
        areas,
        "and saved CCW policy OK",
    )


def test_audit():
    with test_dir() as tmp:
        # Small exclusion inside a cell, away from its centre. Both signs and
        # strict threshold.
        q = np.array([[0.5, 0.5], [1.5, 0.5], [0.5, 1.5], [1.5, 1.5]])
        z = [np.zeros(4), np.array([0.1, -0.5, 0.5, np.nan])]
        hole = [(0.05, 0.05), (0.35, 0.05), (0.35, 0.35), (0.05, 0.35)]
        meta = dict(
            outer=[],
            holes=[hole],
            shape=(2, 2),
            settings=dict(h=1.0, epsilon=0.1),
        )
        a = ba.inspect(Path(tmp), meta, q, z, lambda: False)
        assert (
            abs(a["within_exclusions_m2"] - 0.09) < 1e-10
            and a["outside_net_m3"] == 0
        )
        assert a["polygon_net_m2"] is None
        meta["outer"] = [(0, 0), (1.9, 0), (1.9, 1.8), (0, 1.8)]
        b = ba.inspect(Path(tmp), meta, q, z, lambda: False)
        np.testing.assert_allclose(
            [
                b["counted_outside_m2"],
                b["outside_erosion_m3"],
                b["outside_deposit_m3"],
            ],
            [0.39, 0.05, 0.1],
            atol=1e-9,
        )
        fail(lambda: ba.inspect(Path(tmp), meta, q, z, lambda: True))
        c = ba.inspect(Path(tmp), meta, q, z[:1], lambda: False)
        assert c["support"] == "single" and "outside_net_m3" not in c
        print(
            "threshold equality, excluded interior, "
            "cancellation, both signs and single grid OK"
        )


with test_dir() as tmp:
    p = classFactory(Mock())
    p.iface.mainWindow.return_value = QMainWindow()
    p.initGui()
    p.iface.mapCanvas.return_value = QgsMapCanvas()
    p.directory = tmp
    root = Path(tmp)
    test_audit()
    test_orientation(root)
    pts = L.attach(*w.run(root, "import", data))
    test_datum(root, pts, p)
    hole = sf.geographic(
        np.array([[10.0, 5.0], [13.0, 5.0], [13.0, 8.0], [10.0, 8.0]]),
        [10.0, -150.0],
    ).tolist()
    constrained = w.run(
        root,
        "area",
        data,
        region=[[], hole],
        origin=[10.0, -150.0],
        opt=sf.Options(h=0.5, edge=3, radius=1.5),
    )
    codes, _ = domain.inspect(*constrained)
    assert set(np.unique(codes)) == {-1, 0, 1, 2, 3}
    with np.load(constrained[0] / constrained[1]["cache"]) as cache:
        q = cache["xy"]
        expect = (
            (q[:, 0] > 10) & (q[:, 0] < 13) & (q[:, 1] > 5) & (q[:, 1] < 8)
        )
        assert (
            np.array_equal(codes.ravel() == -1, expect)
            and expect.sum() == 36
        )
    raster = sc.north_up(codes)
    for key, color, label in sc.CLASSES:
        assert np.all(
            raster[::-1][codes == key]
            == np.array(list(bytes.fromhex(color[1:])))
        )
    print(
        "all five codes including 36 "
        "exclusion cells verified without vertical flip"
    )
    folder, m = w.run(
        root,
        "area",
        data,
        datum="SYNTHETIC_DATUM",
        evidence="synthetic",
        opt=sf.Options(h=0.5),
    )
    layers = L.attach(folder, m)
    result = test_inputs(root, pts + layers, p)
    dest, final = domain.adopt(result[0], domain.inspect(*result)[1])
    ls = L.attach(dest, final)
    test_coordinates(dest, final, ls)
    test_windows(p, ls[2], dest)
    p.unload()
    sip.delete(p.iface.mapCanvas())
    project.clear()
app.exitQgis()
