"""Plan numerical invariants and a two-day QGIS round trip."""

from test_dirs import test_dir

import csv
import json
from itertools import product
from pathlib import Path
from unittest.mock import Mock, patch

import numpy as np
from qgis.core import QgsApplication, QgsProject, QgsVectorLayer
from qgis.PyQt.QtWidgets import (
    QMainWindow,
    QDialog,
    QComboBox,
    QPushButton,
    QCheckBox,
    QMessageBox,
    QLineEdit,
    QFileDialog,
)

from bathyassist_qgis import classFactory, i18n, merge
from bathyassist_qgis.plan import (
    Plan,
    Rule,
    fit,
    verified_half,
    width_from_details,
)


def reject(call):
    try:
        call()
    except ValueError:
        return
    raise AssertionError("Expected refusal")


def records():
    return [
        dict(
            id=str(i) + str(day),
            group="CAB"[i],
            date=str(day),
            ab=[[0.0, pos + day / 10], [12.0 + 2 * i, pos + day / 10]],
            p95_cross_m=0.25,
        )
        for i, pos in enumerate((0.0, 9.0, 21.0))
        for day in (0, 1)
    ]


def numeric():
    data = records()
    old = {r["group"]: r for r in merge.parallel(data)}
    same = fit(data, Plan())
    assert [r["group"] for r in same] == list("CAB")
    for r in same:
        assert old[r["group"]]["ab"] == r["ab"]
    assert data == records()
    config = Plan(*[Rule("manual", x) for x in (10, 19, 2)])
    exact = fit(data, config)
    assert exact == fit(data[::-1], config)
    assert all(r["length_m"] == 19 and r["half_m"] == 2 for r in exact)

    def mid(rs):
        return np.mean([r["ab"] for r in rs], axis=1)

    np.testing.assert_allclose(mid(exact).mean(0), mid(same).mean(0))
    np.testing.assert_allclose(np.diff(mid(exact)[:, 1]), 10.0)
    with_tol = Plan(spacing=Rule("manual", 10.0, 25.0), gap_tolerance_m=0.5)
    np.testing.assert_allclose(
        np.diff(mid(fit(data, with_tol))[:, 1]), [9.5, 10.5]
    )
    auto = fit(data, Plan(*[Rule("auto")] * 3))
    np.testing.assert_allclose(np.diff(mid(auto)[:, 1]), 10.5)
    assert all(r["length_m"] == 14 for r in auto)
    no_band = fit(data, Plan(band=Rule("manual", 10.0, 0)))
    assert all(x["half_m"] is None for x in no_band)
    for gap, length, width in product((0, 25, 50, 75, 100), repeat=3):
        cfg = Plan(
            Rule("manual", 10.0, gap),
            Rule("manual", 19.0, length),
            Rule("manual", 2.0, width),
        )
        result = fit(data, cfg)
        g = gap / 100
        np.testing.assert_allclose(
            np.diff(mid(result)[:, 1]), [9 + g, 12 - 2 * g]
        )
        for j, r in enumerate(result):
            assert r["half_m"] == (3 - width / 100 if width else None)
            np.testing.assert_allclose(
                np.linalg.norm(np.subtract(*r["ab"])),
                (12 + 2 * j) * (1 - length / 100) + 19 * length / 100,
            )
    flip = [dict(r, ab=r["ab"][::-1]) for r in data]
    np.testing.assert_allclose(mid(fit(flip, config)), mid(exact))
    rot = np.array([[0.0, -1.0], [1.0, 0.0]])
    turn = [dict(r, ab=(np.array(r["ab"]) @ rot).tolist()) for r in data]
    np.testing.assert_allclose(
        mid(fit(turn, config))[::-1], mid(exact) @ rot
    )
    for bad in [
        Plan(spacing=Rule("manual", 100)),
        Plan(length=Rule("manual", -1)),
        Plan(band=Rule("bad", 1)),
        Plan(auto_cap_m=float("nan")),
        Plan(max_shift_m=-1),
        Plan(spacing=Rule("manual", float("inf"))),
    ]:
        reject(lambda: fit(data, bad))
    reject(lambda: fit(data, config, parallel=False))
    reject(lambda: fit(data + data, config))
    reject(lambda: fit(data, config, limits=(0.01, 10.0, 0.5)))
    reject(
        lambda: fit(
            [dict(r, p95_cross_m=None) for r in data],
            Plan(band=Rule("auto")),
        )
    )
    reject(lambda: width_from_details([{"plan": exact[0]}, {}]))
    single = fit(data[:1], Plan(length=Rule("manual", 10)), parallel=False)
    assert len(single) == 1 and single[0]["length_m"] == 10
    print("Plan: 125 combinations, tolerances, orientation and refusals OK")


def exercise(root, window, project):
    from bathyassist_qgis import (
        editor,
        lines,
        profiles,
        layers,
        plan_ui,
        outputs,
    )

    iface = Mock()
    iface.mainWindow.return_value = window
    plugin = classFactory(iface)
    plugin.initGui()
    seen = []

    def check_ui(d):
        d.show()
        QgsApplication.processEvents()
        assert d.proposal and len(d.proposal) == 3
        assert d.proposal[1]["gap_after_m"] == 25
        assert (
            d.proposal[1]["length_m"] == 16 and d.proposal[1]["half_m"] == 2
        )
        assert d.table.rowCount() == 3
        assert d.grab().width() > 0
        d.limit.setValue(0.5)
        d.update_plan()
        assert not d.proposal and not d.next_btn.isEnabled()
        d.limit.setValue(2.0)
        seen.append(True)
        d.rules["spacing"][1].setValue(35)
        assert not d.next_btn.isEnabled()
        d.update_plan()
        assert not d.proposal and not d.next_btn.isEnabled()
        for mode, _, _ in d.rules.values():
            mode.setCurrentIndex(1)
        d.update_plan()
        assert 1.29 < d.proposal[0]["half_m"] < 1.32
        for mode, _, _ in d.rules.values():
            mode.setCurrentIndex(2)
        d.rules["spacing"][1].setValue(25)
        d.update_plan()
        assert d.next_btn.isEnabled()
        d.hide()
        return 1

    with (
        patch.object(
            QFileDialog, "getExistingDirectory", return_value=str(root)
        ),
        patch.object(plan_ui.PlanDialog, "exec", check_ui),
        patch.object(
            QMessageBox, "exec", return_value=QMessageBox.StandardButton.No
        ),
    ):
        plugin.run("plan_demo")
    assert seen and len(editor.candidates()) == 2
    ed = plugin.editor
    assert len(list(ed.selected())) == 6
    with (
        patch.object(plan_ui.PlanDialog, "exec", check_ui),
        patch.object(
            QMessageBox, "exec", return_value=QMessageBox.StandardButton.Yes
        ),
    ):
        ed.compare_plan(True)
    (layer,) = [
        v
        for v in editor.candidates()
        if v.featureCount() == 3
        and v.customProperty("bathyassist/kind") != "original"
    ]
    assert layer.selectedFeatureCount() == 3
    layer.undoStack().undo()
    assert layer.featureCount() == 0
    layer.undoStack().redo()
    layer.selectAll()

    def choose_names(box):
        from qgis.PyQt.QtWidgets import QDialogButtonBox

        box.show()
        QgsApplication.processEvents()
        if box.objectName() == "sectionReceipt":
            return 0
        box.findChild(QDialogButtonBox).accepted.emit()
        return 1

    with (
        patch.object(QDialog, "exec", choose_names),
        patch.object(
            QFileDialog, "getExistingDirectory", return_value=str(root)
        ),
    ):
        ed.freeze()
    (saved,) = [
        v
        for v in project.mapLayers().values()
        if v.customProperty("bathyassist/kind") == "fixed"
    ]
    path = saved.source()
    project.removeMapLayer(saved.id())
    fixed = QgsVectorLayer(path, "fixed", "ogr")
    assert fixed.isValid()
    project.addMapLayer(fixed)
    ab = lines.confirmed(fixed)
    details = [
        (str(f["uid"]), json.loads(f["details"]))
        for f in fixed.getFeatures()
    ]
    assert sorted(k for k, _ in ab) == ["S01", "S02", "S03"]
    assert verified_half(details, ab) == 2
    reject(
        lambda: verified_half(
            details, [(k, [[10.0, -150.0]] * 2) for k, _ in ab]
        )
    )
    assert all(np.isclose(d["confirmed_length_m"], 16) for _, d in details)
    raw = sorted(
        [
            v
            for v in project.mapLayers().values()
            if layers.role(v) == "raw"
        ],
        key=lambda v: v.name(),
    )
    assert len(raw) == 2

    def click(d):
        def choose(key, v):
            box = d.findChild(QComboBox, key)
            idx = box.findData(v.id())
            assert idx >= 0
            box.setCurrentIndex(idx)

        def press(title):
            next(
                b for b in d.findChildren(QPushButton) if b.text() == title
            ).click()
            assert not warn.called, warn.call_args

        choose("target", raw[0])
        choose("lines", fixed)
        d.findChild(QComboBox, "profileMethod").setCurrentIndex(2)
        check = d.findChild(QCheckBox, "usePlanWidth")
        manual = d.findChild(QLineEdit, "band_half_m")
        assert (
            not check.isHidden()
            and check.isChecked()
            and not manual.isEnabled()
        )
        check.setChecked(False)
        assert manual.isEnabled()
        check.setChecked(True)
        d.findChild(QCheckBox, "pointAudit").setChecked(True)
        press(i18n.tr("計算"))
        press(i18n.tr("全測線を保存"))
        return 1

    with (
        patch.object(QDialog, "exec", click),
        patch.object(QMessageBox, "warning") as warn,
        patch.object(outputs, "saved"),
        patch.object(
            QFileDialog, "getExistingDirectory", return_value=str(root)
        ),
    ):
        profiles.dialog(plugin)
    (file,) = root.glob("sections_*/analysis.json")
    report = json.loads(file.read_text(encoding="utf8"))
    assert report["context"]["planned_width"]
    assert report["settings"]["band_half_m"] == 2
    assert report["version"] == "0.22.0-dev1"
    for sec in report["sections"]:
        m = sec["profiles"][0]["metadata"]
        csv_path = file.with_name(sec["file"] + "_1_sampling.csv")
        with csv_path.open(encoding="utf-8-sig") as f:
            records = list(csv.DictReader(f))
        assert len(records) == 222 and m["sampling"]["n_used"] == 74
        used = [r for r in records if r["status"].startswith("used")]
        assert [int(r["input_row"]) for r in used] == m["used_rows"]
        assert all(abs(float(r["left_offset_m"])) <= 2 for r in used)
        key = sec["section"]["id"]
        expected = {"S01": 15.0002, "S02": 16.0, "S03": 16.0}
        assert abs(m["sampling"]["supported_m"] - expected[key]) < 0.01
        assert 0.8 < m["sampling"]["fraction"] <= 1.0000001
        print(sec["file"], m["sampling"])
    prj = root / "test.qgz"
    assert project.write(str(prj))
    project.clear()
    assert project.read(str(prj))
    (restored,) = project.mapLayersByName("fixed")
    assert lines.confirmed(restored) == ab
    plugin.unload()
    project.clear()


numeric()
if __name__ == "__main__":
    with test_dir() as tmp:
        app = QgsApplication([], False, tmp)
        app.initQgis()
        win = QMainWindow()
        work = Path(tmp) / "計画試験"
        work.mkdir()
        exercise(work, win, QgsProject.instance())
        win.close()
        print(
            "Synthetic demo, preview, undo, "
            "GPKG, profile, point audit, reopen OK"
        )
        app.exitQgis()
