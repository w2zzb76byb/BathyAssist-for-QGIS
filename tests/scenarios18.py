"""Generate synthetic reference exports via the real QGIS plugin widgets.

From Source using QGIS Python:
    python tests/scenarios18.py NEW_FOLDER
Requires an empty project. This standalone runner owns its QGIS process.
"""

from test_dirs import test_dir
import csv
import json
from pathlib import Path
import sys
from unittest.mock import Mock, patch

from test_dirs import prepare_source

with prepare_source(__file__):
    from qgis.core import QgsApplication, QgsProject, QgsRasterLayer
    from qgis.PyQt.QtGui import QImage
    from qgis.PyQt.QtWidgets import (
        QScrollArea,
        QTabWidget,
        QLabel,
        QPlainTextEdit,
    )
    from bathyassist_qgis.agreement_ui import Review, Windows
    from qgis.PyQt.QtWidgets import (
        QDialog,
        QMainWindow,
        QCheckBox,
        QComboBox,
        QLineEdit,
        QDialogButtonBox,
        QFileDialog,
        QMessageBox,
        QPushButton,
    )
    from bathyassist_qgis import (
        classFactory,
        lines,
        outputs,
        i18n,
        plan,
        plan_ui,
        plan_png,
        confirmation,
    )
    from preview17 import wait, background

# length index, per-ID widths, explicit width, floor and cap
CASES = {
    "median": (1, False, None, 0.1, 5.0),
    "common": (3, False, None, 0.1, 5.0),
    "shortest": (4, False, None, 0.1, 5.0),
    "individual": (1, True, None, 0.1, 5.0),
    "cap080": (1, False, None, 0.1, 0.8),
    "floor150": (1, False, None, 1.5, 5.0),
    "fixed300": (1, False, 3.0, 0.1, 5.0),
    "joint": (3, True, None, 0.1, 5.0),
}


def trial(root, win, arm, screenshots=False):
    root.mkdir()
    project = QgsProject.instance()
    iface = Mock()
    iface.mainWindow.return_value = win
    plugin = classFactory(iface)
    plugin.initGui()
    expected = {}
    widths = {}
    saved_id = []
    image = root / "確認.png"
    length_mode, individual, manual, floor, cap = CASES[arm]
    if screenshots:
        path = root / "river.tif"
        background(path)
        raster = QgsRasterLayer(str(path), "DemoRiver_3857")
        assert raster.isValid()
        project.addMapLayer(raster)

    def show(d):
        d.resize(1230, 900)
        d.show()
        QgsApplication.processEvents()
        for mode, _, _ in d.rules.values():
            mode.setCurrentIndex(1)
        length, _, weight = d.rules["length"]
        weight.setValue(50)
        length.setCurrentIndex(4)
        assert weight.value() == 100 and not weight.isEnabled()
        length.setCurrentIndex(1)
        assert weight.value() == 50 and weight.isEnabled()
        weight.setValue(100)
        length.setCurrentIndex(length_mode)
        d.scope.setCurrentIndex(int(individual))
        d.floor.setValue(5.5)
        d.update_plan()
        assert not d.proposal and not d.save_image.isEnabled()
        d.floor.setValue(floor)
        d.cap.setValue(cap)
        if manual:
            d.rules["band"][0].setCurrentIndex(2)
            d.rules["band"][1].setValue(manual)
        d.update_plan()
        assert d.proposal and d.daily.rowCount() == 6
        original_plan = d.proposal
        d.threshold.low.setValue(50)
        assert d.proposal is original_plan and d.next_btn.isEnabled()
        d.threshold.low.setValue(75)
        assert d.threshold.values() == (75, 90)
        for row in d.proposal:
            widths[row["group"]] = row["half_m"]
            if length_mode in (3, 4):
                assert row["outside_common_m"] < 1e-6
        if individual:
            assert len(set(widths.values())) > 1
        d.results.setCurrentIndex(1)
        d.tabs.setCurrentIndex(1)
        d.color_mode.click()
        ids = []
        for i in range(6):
            uid = d.daily.item(i, 0).text()
            day = d.daily.item(i, 1).text()[:10]
            val = [int(d.daily.item(i, j).text()) for j in range(2, 7)]
            expected[uid, day] = val
            if uid == "S02" and day == "2000-01-01":
                assert val[2] == val[3] == 0 and val[-1] > 0
                assert d.daily.item(i, 8).text()
                ids.append(i)
        assert len(ids) == 1
        with patch("bathyassist_qgis.plan_audit.MAX_POINTS", 1):
            d.audit()
            assert (
                d.daily.item(0, 2).text() == "—"
                and d.daily.item(0, 8).text()
            )
        d.day.setCurrentIndex(1)
        assert d.daily.rowCount() == 3 and len(d.sketch.point_keys) == 1
        d.day.setCurrentIndex(0)
        assert d.daily.rowCount() == 6
        d.daily.selectRow(ids[0])
        assert d.sketch.selected == 1
        if screenshots:
            d.credit.setText("old")
            d.show_base.click()
            d.background.setCurrentIndex(d.background.findData(raster.id()))
            wait(lambda: d.sketch.image is not None)
            try:
                plan_png.snapshot(d)
            except ValueError:
                pass
            else:
                raise AssertionError("Require credit")
            d.credit.setText("BathyAssist / DemoRiver (synthetic)")
        wait(lambda: not d.sketch.timer.isActive() and d.sketch.job is None)
        assert sum(len(x) for _, x in d.sketch.points) == 444
        if screenshots:
            assert d.grab().save(str(root / "diagnosis.png"))
            d.tabs.setCurrentIndex(0)
            d.results.setCurrentIndex(0)
            assert d.grab().save(str(root / "settings.png"))
        with (
            patch.object(
                QFileDialog,
                "getSaveFileName",
                return_value=(str(image), "PNG"),
            ),
            patch.object(QMessageBox, "information") as ok,
        ):
            d.save_image.click()
            ok.assert_called_once()
        assert not QImage(str(image)).isNull()
        d.sketch.scale *= 4
        d.sketch.schedule()
        wait(lambda: not d.sketch.timer.isActive() and d.sketch.job is None)
        assert sum(len(x) for _, x in d.sketch.points) < 444
        assert d.daily.rowCount() == 6
        d.hide()
        return 1

    def dialogs(d):
        if d.objectName() == "sectionReceipt":
            if screenshots:
                d.show()
                body = d.findChild(QPlainTextEdit)
                body.setPlainText("… / " + Path(body.toPlainText()).name)
                QgsApplication.processEvents()
                assert d.grab().save(str(root / "receipt.png"))
            d.findChild(QPushButton, "openProfiles").click()
            return d.result()
        box = d.findChild(QDialogButtonBox)
        if box:
            box.accepted.emit()
            return d.result()

        def combo(name):
            return d.findChild(QComboBox, name)

        def field(name):
            return d.findChild(QLineEdit, name)

        def press(label):
            next(
                w
                for w in d.findChildren(QPushButton)
                if w.text() == i18n.tr(label)
            ).click()
            assert not warn.called, warn.call_args

        key = iface.setActiveLayer.call_args.args[0].id()
        saved_id.append(key)
        assert combo("lines").currentData() == key
        mode = combo("profileMethod")
        assert mode.currentIndex() == 2
        assert not field("area_max_edge_m").isEnabled()
        assert not field("idw_neighbors").isEnabled()
        assert field("max_gap_m").isEnabled()
        toggle = d.findChild(QCheckBox, "usePlanWidth")
        w = field("band_half_m")
        assert not w.isEnabled() and toggle.isChecked()
        original = w.text()
        if not individual:
            assert original == f"{widths['S01']:.4f}"
        toggle.click()
        assert w.isEnabled() and float(w.text()) == 3.0
        w.setText("2.75")
        toggle.click()
        assert w.text() == original
        mode.setCurrentIndex(1)
        assert w.text() == "2.75" and field("idw_power").isEnabled()
        assert not field("max_gap_m").isEnabled()
        field("idw_power").setText("x")
        mode.setCurrentIndex(0)
        assert (
            field("area_max_edge_m").isEnabled()
            and not field("idw_power").isEnabled()
        )
        mode.setCurrentIndex(2)
        assert w.text() == original
        combo("stage").setCurrentIndex(2)
        d.findChild(QPushButton, "addPlanPair").click()
        d.findChild(QCheckBox, "pointAudit").setChecked(True)
        tabs = d.findChild(QTabWidget)
        review = d.findChild(Review)
        scroller = d.findChild(QScrollArea, "inputScroll")
        calc = d.findChild(QPushButton, "calculate")
        d.resize(930, 495)
        d.show()
        QgsApplication.processEvents()
        assert not scroller.isAncestorOf(calc)
        assert calc.isVisible() and not tabs.isTabEnabled(3)
        assert calc.visibleRegion().boundingRect().height() == calc.height()
        assert (
            field("idw_power").isHidden()
            and not field("max_gap_m").isHidden()
        )
        if individual:
            note = d.findChild(QLabel, "effectivePlanWidth").text()
            assert note.index("S01") < note.index("S02") < note.index("S03")
        d.resize(1250, 945)
        QgsApplication.processEvents()
        if screenshots:
            assert d.grab().save(str(root / "profiles.png"))
        press("計算")
        assert tabs.isTabEnabled(3)
        if arm in ("joint", "median"):
            tabs.setCurrentIndex(3)
            review.line.setCurrentIndex(1)
            assert combo("sectionIndex").currentText() == "S02"
            assert review.fields["rmse_m"].text().endswith(" mm")
            review.threshold.low.setValue(62)
            assert review.current.isEnabled()
            review.threshold.low.setValue(75)
            assert not warn.called, warn.call_args
            QgsApplication.processEvents()
            if screenshots:
                assert d.grab().save(str(root / "review.png"))
            from bathyassist_qgis.lod_ui import Panel

            panel = d.findChild(Panel)
            assert (
                tabs.isTabEnabled(4) and panel.line.currentText() == "S02"
            )
            panel.controls.mode.setCurrentIndex(1)
            panel.controls.fixed.setText("0.005")
            tabs.setCurrentIndex(4)
            QgsApplication.processEvents()
            assert (
                panel.current.isEnabled() and panel.rows[2][0].text() == "5"
            ), warn.call_args
            if screenshots:
                assert d.grab().save(str(root / "minlod.png"))
            from bathyassist_qgis.share_ui import ShareOptions

            share = d.findChild(ShareOptions)
            assert (
                share.mode.currentData() == "off" and share.help.isChecked()
            )
            share.mode.setCurrentIndex(1)
            if screenshots:
                tabs.setCurrentIndex(1)
                d.resize(1500, 980)
                QgsApplication.processEvents()
                assert d.grab().save(str(root / "zip.png"))
                tabs.setCurrentIndex(4)
            panel.all.click()
            share.mode.setCurrentIndex(0)
        else:
            press("全測線を保存")
        assert not warn.called, warn.call_args
        if arm in ("joint", "median"):
            tabs.setCurrentIndex(0)
            original_layer = combo("base").currentData()
            combo("stage").setCurrentIndex(3)
            assert (
                not tabs.isTabEnabled(3) and not review.current.isEnabled()
            )
            windows = d.findChild(Windows)
            target = combo("target")
            target.setCurrentIndex(target.findData(original_layer))
            assert windows.line.currentText() == "S01"
            assert not mode.isEnabled() and mode.currentIndex() == 2
            for edit, t in zip(
                windows.fields, ["090000", "09:00:36", "09:00:36", "090113"]
            ):
                edit.setText(t)
            calc.click()
            assert warn.called and not tabs.isTabEnabled(3)
            warn.reset_mock()
            assert (
                not tabs.isTabEnabled(4) and not panel.current.isEnabled()
            )
            windows.fields[2].setText("09:0037")
            windows.fields[3].setText("0901:13")
            QgsApplication.processEvents()
            if screenshots:
                assert d.grab().save(str(root / "windows.png"))
            press("計算")
            assert (
                tabs.isTabEnabled(3) and combo("sectionIndex").count() == 1
            )
            tabs.setCurrentIndex(3)
            assert review.current.isEnabled() and not warn.called, (
                warn.call_args
            )
            folder = root / "repeat"
            folder.mkdir()
            assert share.mode.currentData() == "off"
            share.mode.setCurrentIndex(1)
            with patch.object(
                QFileDialog,
                "getExistingDirectory",
                return_value=str(folder),
            ):
                review.current.click()
            share.mode.setCurrentIndex(0)
            assert not warn.called, warn.call_args
            (path,) = folder.glob("sections_*/analysis.json")
            repeat = json.loads(path.read_bytes())
            assert repeat["comparison"]["type"] == "two_windows"
            assert not repeat.get("minlod")
            from zipfile import ZipFile

            (archive,) = path.parent.glob("BathyAssist_summary_*.zip")
            with ZipFile(archive) as bundle:
                assert bundle.testzip() is None
                opts = json.loads(bundle.read("settings.json"))
                assert opts["comparison"] == "two_windows"
                assert opts["mode"] == "off"
                text = bundle.read("summary.csv").decode("utf-8")
                header, row = csv.reader(text.splitlines())
                values = dict(zip(header, row, strict=True))
                assert values["section_no"] == "1"
                assert not values["threshold_m"]
                net = repeat["sections"][0]["change"]["net_area_m2"]
                assert float(values["net_m2"]) == net
            assert [
                x["total"] for x in repeat["context"]["survey_times"]
            ] == [37, 37]
            a, b = repeat["sections"][0]["profiles"]
            assert len(a["source_rows"]) == len(b["source_rows"]) == 37
            assert not set(a["source_rows"]) & set(b["source_rows"])
            assert len(repeat["sections"]) == 1
            assert (path.parent / "comparison" / "metrics.csv").is_file()
            tabs.setCurrentIndex(0)
            windows.line.setCurrentText("S02")
            calc.click()
            assert warn.called, (
                "No check for a section outside both windows"
            )
            msg = str(warn.call_args)
            assert "S02" in msg and "A 0 / B 0" in msg, msg
            assert not review.current.isEnabled()
            warn.reset_mock()
            windows.line.setCurrentText("S01")
            windows.fields[3].setText("10:00:00")
            assert not tabs.isTabEnabled(3)
            calc.click()
            assert warn.called
            warn.reset_mock()
            combo("stage").setCurrentIndex(0)
            assert mode.isEnabled() and windows.isHidden()
        d.hide()
        return 1

    with (
        patch.object(
            QFileDialog, "getExistingDirectory", return_value=str(root)
        ),
        patch.object(plan_ui.PlanDialog, "exec", show),
        patch.object(
            QMessageBox, "exec", return_value=QMessageBox.StandardButton.Yes
        ),
        patch.object(QMessageBox, "warning") as warn,
        patch.object(outputs, "saved"),
    ):
        plugin.run("plan_demo")
        with patch.object(QDialog, "exec", dialogs):
            plugin.editor.freeze()
        assert not warn.called, warn.call_args
    assert len(saved_id) == 1
    (file,) = root.glob("sections_*/analysis.json")
    audit = json.loads(file.read_bytes())
    assert audit["context"]["band_half_by_id"] == widths
    assert (audit["settings"]["band_half_m"] is None) == individual
    assert len(audit["sections"]) == 3
    if arm in ("median", "joint"):
        import zipfile

        (summary,) = file.parent.glob("BathyAssist_summary_*.zip")
        with zipfile.ZipFile(summary) as z:
            assert z.testzip() is None
            assert len(z.read("summary.csv").splitlines()) == 16
            assert "README.txt" in z.namelist()
        check = file.parent / audit["minlod"]["table"]
        assert (
            check.is_file()
            and len(check.read_text(encoding="utf-8-sig").splitlines())
            == 16
        )
        assert len(list(check.parent.glob("*.pdf"))) == 3
        assert all(
            s["minlod"][2]["threshold_m"] == 0.005
            for s in audit["sections"]
        )
    for s in audit["sections"]:
        uid = s["section"]["id"]
        for j, p in enumerate(s["profiles"], 1):
            m = p["metadata"]
            assert widths[uid] == m["settings"]["band_half_m"]
            a = m["sampling"]
            values = [
                a[x]
                for x in (
                    "n_used",
                    "bracket_rows",
                    "left_count",
                    "on_axis_count",
                    "right_count",
                )
            ]
            assert expected[uid, p["date"]] == values, (
                uid,
                p["date"],
                expected,
                values,
            )
            with file.with_name(s["file"] + f"_{j}_sampling.csv").open(
                encoding="utf-8-sig"
            ) as f:
                points = list(csv.DictReader(f))
            assert len(points) == 222
            assert (
                sum(r["status"].startswith("used") for r in points)
                == values[0]
            )
        print(
            arm,
            uid,
            round(widths[uid], 5),
            s["change"]["status"],
            s["change"].get("coverage_fraction"),
            flush=True,
        )

    qgz = str(root / "project.qgz")
    assert project.write(qgz)
    project.clear()
    assert project.read(qgz)
    fixed = project.mapLayer(saved_id[0])
    ab = lines.confirmed(fixed)
    details = [
        (str(f["uid"]), json.loads(f["details"]))
        for f in fixed.getFeatures()
    ]
    assert plan.verified_widths(details, ab) == widths
    assert confirmation.matching(
        confirmation.signature(fixed, fixed.getFeatures())
    )
    plugin.unload()
    project.clear()
    return file


if __name__ == "__main__":
    with test_dir() as tmp:
        app = QgsApplication([], False, tmp)
        app.initQgis()
        win = QMainWindow()
        if len(sys.argv) > 1 and not sys.argv[1].lower().endswith(".zip"):
            dest = Path(sys.argv[1]).resolve()
            dest.mkdir()
            cases = CASES
        else:
            dest = Path(tmp)
            cases = ["joint"]
        for arm in cases:
            trial(dest / arm, win, arm, screenshots=True)
        win.close()
        app.exitQgis()
