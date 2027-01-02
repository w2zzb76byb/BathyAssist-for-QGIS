"""Enable storage through the real 03, 04 and 07 controls in both locales."""
import csv
from pathlib import Path
from unittest.mock import Mock, patch

from qgis.PyQt.QtWidgets import (
    QCheckBox, QDialog, QFileDialog, QLineEdit, QMainWindow, QMessageBox,
    QPushButton, QGroupBox,
)

from test_dirs import test_dir
from testflow import app, raw, layer_tools, pr
from bridge23 import configure
from water22 import DATUM, book
from bathyassist_qgis import forms, support, water_ui
from bathyassist_qgis.i18n import tr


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
            d.findChild(QPushButton, "waterMultiple").click()
        else:
            choices = [b for b in d.findChildren(QPushButton)
                       if b.text() == tr("選択…")]
            for b in choices[:len(sources)]:
                b.click()
            field = "option_datum" if mode == "area" else "waterDatum"
            d.findChild(QLineEdit, field).setText(DATUM)
        panel = d.findChild(QGroupBox, "storagePanel")
        toggle = d.findChild(QCheckBox, "storageEnable")
        assert panel.isHidden() and not toggle.isChecked()
        toggle.setChecked(True)
        assert not panel.isHidden()
        for k, text in [
            ("Low", "6.8"), ("High", "9.4"), ("Step", "0.2"),
            ("Target", "9.05"), ("Offset", "0.02"),
        ]:
            d.findChild(QLineEdit, "storage" + k).setText(text)
        assert d.findChild(QCheckBox, "storageExtent").isChecked()
        assert d.findChild(QCheckBox, "storageCharts").isChecked()
        d.show()
        app.processEvents()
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
        assert confirm.called and "H–V" in confirm.call_args.args[2]
        plugin.start.assert_called_once()
        task = Mock()
        task.isCanceled.return_value = False
        folder, m = plugin.start.call_args.args[0](task)
    win.close()
    app.processEvents()
    info = m["area"]["storage"]
    assert info["levels_count"] == 15 and info["target_m"] == 9.05
    assert "curves.csv" in forms.report(m)
    assert info["charts"] and info["features"] == len(sources)
    ls = layer_tools.attach(folder, m)
    extent, = (la for la in ls if layer_tools.role(la) == "inundation")
    assert extent.featureCount() == len(sources)
    assert not pr.layerTreeRoot().findLayer(extent.id()).isVisible()
    assert extent.crs().authid() == "EPSG:4326"
    assert sorted(f["survey"] for f in extent.getFeatures()) == (
        ["A", "B"] if len(sources) == 2 else ["A"]
    )
    for f in extent.getFeatures():
        row = info["series"]["AB".index(f["survey"])]
        assert f["area_m2"] == row["target_m2"]
        assert abs(f["volume_m3"] - row["target_m3"]) < 1e-8
    pr.clear()
    with (folder / "area/storage/curves.csv").open(
        encoding="utf-8-sig"
    ) as stream:
        rows = list(csv.DictReader(stream))
    print(mode, "PASS", info["support_m2"])
    return [folder / s["csv"] for s in m["surveys"]], rows


if __name__ == "__main__":
    with test_dir() as tmp:
        home = Path(tmp).resolve()
        books = [book(home, name, range(0, 1801, 300), shift=shift)
                 for name, shift in (("A", 0), ("B", .005))]
        paths, batch = run(home, "batch", raw, books)
        _, area = run(home, "area", paths)
        assert batch == area
        _, one = run(home, "single", paths[:1])
        assert "B_area_m2" not in one[0]
