"""Drive the 02/07 raw selections and weighted gauges through the dialog."""
import json
from pathlib import Path
from unittest.mock import Mock, patch

from qgis.PyQt.QtWidgets import (
    QDialog, QFileDialog, QLineEdit, QMainWindow, QMessageBox, QPushButton,
)
from testflow import app, layer_tools, raw, pr, w
from test_dirs import test_dir
from weights22 import series
from water22 import read
from bathyassist_qgis import forms, survey_ui, water_ui
from bathyassist_qgis.i18n import tr
from bathyassist_qgis.engine import core


def files(root):
    parts = []
    for k, original in enumerate(raw):
        rows = original.read_bytes().splitlines(keepends=True)
        part = []
        for i in [0, 40, 80]:
            p = root / f"測深_{k}_{i}.csv"
            p.write_bytes(b"".join(rows[i:i + 41]))
            part.append(str(p))
        parts.append(part[::-1])
    a = series(root, "A", [(0, 1, 11), (300, 1.1, 11.1)])
    b = series(root, "B", [
        (300, 1.12, 11.12), (600, 1.2, 11.2), (900, 1.2, 11.2),
        (1200, 1.2, 11.2), (1500, 1.2, 11.2), (1800, 1.2, 11.2),
    ])
    return parts, [str(a), str(b)]


def exercise(root, parts, books, mode, individual=False):
    plugin = Mock()
    win = QMainWindow()
    plugin.iface.mainWindow.return_value = win
    plugin.directory = str(root)
    plugin.zoom = False
    inputs = parts[:2 if mode == "batch" else 1]
    answers = [(items, "") for items in inputs + [books]]

    def enter(d):
        if isinstance(d, survey_ui.Editor):
            d.browse()
            k = d.mode.findData("individual" if individual else "merge")
            assert k >= 0
            d.mode.setCurrentIndex(k)
            d.confirmed.setChecked(True)
            d.apply()
            assert d.result() == 1
            return d.result()
        if isinstance(d, water_ui.Editor):
            d.browse()
            d.grid.item(0, 1).setText("Gauge A")
            d.fill()
            d.seconds.setText("300")
            d.weighted.setChecked(True)
            d.tolerance.setText("0.02")
            d.grid.item(1, 2).setText("3")
            d.confirmed.setChecked(True)
            d.apply()
            assert d.result_set.weights == (1, 3)
            return d.result()
        for i in range(len(inputs)):
            d.findChild(QPushButton, f"surveyMultiple{i}").click()
            assert d.findChild(QLineEdit, f"surveyFile{i}").isReadOnly()
        if individual:
            assert not d.findChild(QPushButton, "surveyMultiple1").isEnabled()
        d.findChild(QPushButton, "waterMultiple").click()
        next(
            b for b in d.findChildren(QPushButton)
            if b.text() == tr("入力概要を確認 → 実行")
        ).click()
        return 1

    with (
        patch.object(QDialog, "exec", enter),
        patch.object(QFileDialog, "getOpenFileNames", side_effect=answers),
        patch.object(forms, "ask", return_value=True) as confirm,
        patch.object(QMessageBox, "warning") as warning,
    ):
        forms.process(plugin, mode)
        assert not warning.called, warning.call_args
        assert confirm.called
        plugin.start.assert_called_once()
        task = Mock()
        task.isCanceled.return_value = False
        folder, m = plugin.start.call_args.args[0](task)
    stored = w.manifest(folder / "manifest.json")
    assert json.loads(json.dumps(m, default=lambda v: v.item())) == stored
    assert m["water"]["weighted_count"] == 1
    records = m["surveys"]
    assert len(records) == (3 if individual else len(inputs))
    if mode == "batch":
        assert w.resolve(folder, m, m["grid"]).is_file()
    for survey in records:
        path = w.resolve(folder, m, survey["csv"])
        table = read(path)
        if individual:
            assert len(table) == 41 and "survey_merge" not in survey
        else:
            assert len(table) == 121
            survey_data = core.load_survey(path)
            assert set(survey_data.track_segments) == {1, 2, 3}
            audit = survey["survey_merge"]
            detail = read(w.resolve(folder, m, audit["mapping"]))
            assert len(detail) == 123 and audit["duplicate_rows"] == 2
            assert [int(x["track_segment_id"]) for x in table] == (
                [1] * 41 + [2] * 40 + [3] * 40
            )
        for row in table:
            if row["time_unix_ms"] == "1796083500000":
                assert float(row["water_level_el_m"]) == 11.115
    if not individual:
        assert float(read(folder / records[0]["csv"])[60][
            "water_level_el_m"
        ]) == 11.115
    if mode == "correct":
        layers = layer_tools.attach(folder, m)
        assert len(layers) == len(records)
        for layer in layers:
            assert layer_tools.source(layer)[0].is_file()
        pr.removeAllMapLayers()
    win.close()
    app.processEvents()
    print(mode, individual, len(records), "PASS")


if __name__ == "__main__":
    with test_dir() as tmp:
        home = Path(tmp).resolve()
        parts, books = files(home)
        exercise(home, parts, books, "correct", True)
        exercise(home, parts, books, "correct")
        exercise(home, parts, books, "batch")
