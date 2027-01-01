"""Run tool 07 and reopen its corrected CSVs in 04 through the GUI."""
import math
from pathlib import Path
from unittest.mock import Mock, patch

from qgis.PyQt.QtWidgets import (
    QComboBox, QDialog, QFileDialog, QLineEdit, QMainWindow, QMessageBox,
    QPushButton,
)

from test_dirs import test_dir
from testflow import app, raw, w
from water22 import DATUM, book, read
from bathyassist_qgis import forms, support, water_ui
from bathyassist_qgis.i18n import tr


def configure(d):
    d.browse()
    d.grid.item(0, 1).setText(DATUM)
    d.fill()
    d.seconds.setText("300")
    d.weighted.setChecked(True)
    d.mode.setCurrentIndex(d.mode.findData("instrument"))
    d.tolerance.setText("0.02")
    d.grid.item(0, 3).setText("0.005")
    d.grid.item(1, 3).setText("0.010")
    d.independent.setChecked(True)
    d.confirmed.setChecked(True)
    d.apply()
    return d.result()


def run(home, mode, sources, gauges=()):
    win = QMainWindow()
    plugin = Mock()
    plugin.iface.mainWindow.return_value = win
    plugin.zoom = False
    plugin.directory = str(home)

    def enter(d):
        if isinstance(d, water_ui.Editor):
            return configure(d)
        if mode == "batch":
            for i, f in enumerate(sources):
                d.findChild(QLineEdit, f"surveyFile{i}").setText(str(f))
            depth = d.findChild(QLineEdit, "depthUncertainty")
            assert not depth.isEnabled()
            d.findChild(QPushButton, "waterMultiple").click()
            assert depth.isEnabled()
            depth.setText("0.02")
        else:
            choices = [b for b in d.findChildren(QPushButton)
                       if b.text() == tr("選択…")]
            for b in choices[:2]:
                b.click()
            d.findChild(QLineEdit, "option_datum").setText(DATUM)
        lod = d.findChild(QComboBox, "lodMode")
        assert lod.currentData() == "manual"
        lod.setCurrentIndex(lod.findData("linked"))
        assert lod.currentData() == "linked"
        next(
            b for b in d.findChildren(QPushButton)
            if b.text() == tr("入力概要を確認 → 実行")
        ).click()
        return 1

    with (
        patch.object(QDialog, "exec", enter),
        patch.object(QFileDialog, "getOpenFileNames",
                     return_value=(list(map(str, gauges)), "")),
        patch.object(QFileDialog, "getOpenFileName",
                     side_effect=[(str(p), "") for p in sources]),
        patch.object(forms, "ask", return_value=True) as confirm,
        patch.object(support, "warn") as errors,
        patch.object(QMessageBox, "warning") as warning,
    ):
        forms.process(plugin, mode)
        assert not errors.called, errors.call_args
        assert not warning.called, warning.call_args
        assert confirm.called and "minLoD" in confirm.call_args.args[2]
        plugin.start.assert_called_once()
        task = Mock()
        task.isCanceled.return_value = False
        folder, m = plugin.start.call_args.args[0](task)
    win.close()
    app.processEvents()
    record = m["area"]["minlod"]
    saved = w.manifest(folder / "manifest.json")
    assert saved["area"]["minlod"] == record
    spec = record["settings"]
    link = spec["water_link"]
    assert link["depth_max_m"] == [.02, .02]
    assert link["valid_points"] == [121, 121]
    assert link["shared_floor_terms"] == 0
    # Inverse variance gives 0.8 and 0.2. Exact observations are the
    # largest propagated water contributions on these disjoint surveys.
    u = math.hypot(.8 * .005, .2 * .010)
    assert all(math.isclose(x, u) for x in link["water_max_m"])
    t = 1.96 * math.hypot(u, .02, u, .02)
    assert math.isclose(t, spec["threshold_m"], rel_tol=1e-13)
    assert m["area"]["settings"]["epsilon"] == spec["threshold_m"]
    reports = folder / "area" / "minlod"
    assert (reports / "surface.pdf").read_bytes()[:4] == b"%PDF"
    assert (reports / "surface.png").stat().st_size > 10000
    rows = read(reports / "sensitivity.csv")
    assert len(rows) == 5 and math.isclose(float(rows[2]["threshold_m"]), t)
    print(mode, t, "PASS")
    return folder, m


if __name__ == "__main__":
    with test_dir() as tmp:
        home = Path(tmp).resolve()
        books = [book(home, name, range(0, 1801, 300), shift=shift)
                 for name, shift in (("A", 0), ("B", .005))]
        folder, batch = run(home, "batch", raw, books)
        assert batch["water"]["weighting"] == "instrument"
        paths = [folder / s["csv"] for s in batch["surveys"]]
        _, area = run(home, "area", paths)
        assert area["area"]["minlod"] == batch["area"]["minlod"]
