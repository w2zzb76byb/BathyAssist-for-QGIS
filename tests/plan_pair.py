"""Two-day direct profile round trip using the plan demo in an existing
project."""

from test_dirs import test_dir
import csv
import json
from pathlib import Path
from unittest.mock import Mock, patch

import numpy as np
from qgis.core import QgsApplication, QgsProject
from qgis.PyQt.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
)
from bathyassist_qgis import classFactory, i18n


def exercise(root, win):
    from bathyassist_qgis import (
        editor,
        forms,
        layers,
        lines,
        outputs,
        plan_demo,
        plan_ui,
        workflow,
    )

    project = QgsProject.instance()
    iface = Mock()
    iface.mainWindow.return_value = win
    plugin = classFactory(iface)
    plugin.initGui()
    assert not plan_demo.demo_available()

    def plan(d):
        for key, (mode, _, _) in d.rules.items():
            mode.setCurrentIndex(int(key == "spacing"))
        d.update_plan()
        d.resize(1060, 760)
        d.show()
        QgsApplication.processEvents()
        assert all(
            abs(r["gap_after_m"] - 25.102328) < 1e-5 for r in d.proposal[1:]
        )
        toggle = d.findChild(QCheckBox, "showSpacing")
        assert toggle.isChecked()
        before = d.sketch.grab().toImage()
        toggle.click()
        assert d.sketch.grab().toImage() != before
        toggle.click()
        assert d.proposal and d.next_btn.isEnabled()
        d.hide()
        return 1

    with (
        patch.object(
            QFileDialog, "getExistingDirectory", return_value=str(root)
        ),
        patch.object(plan_ui.PlanDialog, "exec", plan),
        patch.object(
            QMessageBox, "exec", return_value=QMessageBox.StandardButton.Yes
        ),
    ):
        plugin.run("plan_demo")
    (proposed,) = [
        v
        for v in editor.candidates()
        if v.customProperty("bathyassist/kind") != "original"
    ]
    proposed.selectAll()
    fixed = lines.freeze(proposed, root)
    key = fixed.id()
    coords = dict(lines.confirmed(fixed))
    assert set(coords) == {"S01", "S02", "S03"}
    project_file = str(root / "plan.qgz")
    assert project.write(project_file)
    project.clear()
    assert project.read(project_file)
    assert plan_demo.demo_available()
    raw = [
        v for v in project.mapLayers().values() if layers.role(v) == "raw"
    ]
    assert len(raw) == 2
    with patch.object(plan_demo, "DEMO_SHA", ("x", "y")):
        assert not plan_demo.demo_available()
        try:
            plan_demo.add_pair(root)
        except ValueError:
            pass
        else:
            raise AssertionError("Refuse modified fixtures")
    assert not list(root.glob("plan_pair_*"))

    def click(d):
        def combo(name):
            return d.findChild(QComboBox, name)

        def press(text):
            next(
                b
                for b in d.findChildren(QPushButton)
                if b.text() == i18n.tr(text)
            ).click()
            assert not warn.called, warn.call_args

        stage, target, base = map(combo, ["stage", "target", "base"])
        add = d.findChild(QPushButton, "addPlanPair")
        hint = d.findChild(QLabel, "comparisonHint")
        assert add.isHidden() and not base.isEnabled()
        combo("lines").setCurrentIndex(combo("lines").findData(key))
        target.setCurrentIndex(target.findData(raw[1].id()))
        assert target.currentData()
        stage.setCurrentIndex(1)
        assert (
            target.count() == base.count() == 1 and not target.currentData()
        )
        assert not hint.isHidden() and not add.isHidden()
        with patch.object(
            QFileDialog, "getExistingDirectory", return_value=""
        ):
            add.click()
        assert not list(root.glob("plan_pair_*"))
        stage.setCurrentIndex(2)
        add.click()
        assert not warn.called, warn.call_args
        assert add.isHidden() and combo("profileMethod").currentIndex() == 2
        assert base.count() == target.count() == 3
        ids = [base.currentData(), target.currentData()]
        assert all(ids) and ids[0] != ids[1]
        assert "SYNTH-100" in hint.text()
        for k, box in enumerate((base, target)):
            _, m, j = layers.binding(forms.selected(box))
            assert box.currentText().startswith(f"2000-01-0{k + 1}")
            assert j == k and m["raw_hashes"] == list(plan_demo.DEMO_SHA)
            assert m["surveys"][j]["date"] == f"2000-01-0{k + 1}"
            assert m["surveys"][j]["usable"] == 222
            assert m["water"]["rows"] == 290 and not m["water"]["gaps"]
            assert m["datum"] == "SYNTH-100"
        stage.setCurrentIndex(0)
        assert target.count() == 5 and not base.isEnabled()
        stage.setCurrentIndex(1)
        assert (
            target.count() == 3
            and [base.currentData(), target.currentData()] == ids
        )
        stage.setCurrentIndex(2)
        assert combo("lines").currentData() == key
        d.findChild(QCheckBox, "pointAudit").setChecked(True)
        press("計算")
        combo("sectionIndex").setCurrentIndex(1)
        assert any(
            i18n.bi("全点が片側", "All points on one side") in x.text()
            for x in d.findChildren(QLabel)
        )
        press("全測線を保存")
        return 1

    with (
        patch.object(QDialog, "exec", click),
        patch.object(QMessageBox, "warning") as warn,
        patch.object(outputs, "saved"),
        patch.object(
            QFileDialog, "getExistingDirectory", return_value=str(root)
        ),
    ):
        plugin.run("sections")
    (file,) = root.glob("sections_*/analysis.json")
    doc = json.loads(file.read_text(encoding="utf8"))
    assert doc["context"]["stage"] == "confirmed"
    assert doc["context"]["datum"] == "SYNTH-100"
    assert doc["settings"]["band_half_m"] == 3
    assert len(doc["sections"]) == 3
    assert len(list(file.parent.glob("*.png"))) == 3
    assert len(list(file.parent.glob("*.pdf"))) == 3
    expected = [0.11472501, -0.09101037, -0.08042364]
    for s, value in zip(doc["sections"], expected):
        change = s["change"]
        assert abs(change["net_area_m2"] - value) < 1e-6
        assert abs(change["coverage_fraction"] - 1) < 1e-6
        assert len(s["profiles"]) == 2
        for j, prof in enumerate(s["profiles"], 1):
            csv_file = file.with_name(s["file"] + f"_{j}_sampling.csv")
            with csv_file.open(encoding="utf-8-sig") as fp:
                rows = list(csv.DictReader(fp))
            signed = np.array(
                [
                    float(r["left_offset_m"])
                    for r in rows
                    if r["status"].startswith("used")
                ]
            )
            q = prof["metadata"]["sampling"]
            assert len(rows) == 222 and len(signed) == q["n_used"] == 74
            assert np.sum(signed > 1e-6) == q["left_count"]
            assert np.sum(signed < -1e-6) == q["right_count"]
            assert (
                q["left_count"] + q["right_count"] + q["on_axis_count"]
                == 74
            )
            assert abs(signed.mean() - q["mean_left_m"]) < 1e-8
            assert (
                abs(np.sqrt(np.mean(signed**2)) - q["lateral_rms_m"]) < 1e-8
            )
    assert project.write(project_file)
    project.clear()
    assert project.read(project_file)
    assert dict(lines.confirmed(project.mapLayer(key))) == coords
    pair = [
        v for v in project.mapLayers().values() if layers.role(v) == "point"
    ]
    assert len(pair) == 2
    for layer in pair:
        path, (_, m, j) = layers.source(layer)
        assert workflow.sha(path) == m["surveys"][j]["sha256"]
    plugin.unload()
    project.clear()
    print(
        "Demo pair: filter, cancel, water, confirmed "
        "profiles, 1332 audit rows and reopen OK"
    )


if __name__ == "__main__":
    with test_dir() as tmp:
        app = QgsApplication([], False, tmp)
        app.initQgis()
        win = QMainWindow()
        root = Path(tmp) / "再開 test"
        root.mkdir()
        exercise(root, win)
        win.close()
        app.exitQgis()
