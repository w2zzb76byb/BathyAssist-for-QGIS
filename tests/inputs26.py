"""02 and 07 end-to-end, followed by reuse in a fresh correction dialog."""
from pathlib import Path
from unittest.mock import Mock, patch

from qgis.PyQt.QtWidgets import (
    QComboBox, QDialog, QLineEdit, QMainWindow, QMessageBox, QPushButton,
)
from combined22 import files, exercise
from test_dirs import test_dir
from testflow import app, pr, w, layer_tools
from water22 import read
from bathyassist_qgis import forms, mapping_ui, input_files
from bathyassist_qgis.i18n import tr

original = mapping_ui.choose_mapping


def choose(parent, path, raw, zone):
    def enter(d):
        if not raw:
            size = d.findChildren(QComboBox)[1]
            size.setCurrentIndex(size.findData(0.01))
        d.findChild(QPushButton, "confirmMapping").click()
        return d.result()

    with (
        patch.object(QDialog, "exec", enter),
        patch.object(QMessageBox, "question",
                     return_value=QMessageBox.StandardButton.Yes),
        patch.object(mapping_ui.support, "warn") as warn,
    ):
        spec = original(parent, path, raw, zone)
        assert not warn.called, warn.call_args
        assert spec is not None
        return spec


def replay(root, run, m):
    layer_tools.attach(run, m)
    selected = {
        layer_tools.role(v): v for v in pr.mapLayers().values()
        if v.customProperty("bathyassist/merged", "")
    }
    plugin, win = Mock(), QMainWindow()
    plugin.directory = str(root)
    plugin.zoom = False
    plugin.iface.mainWindow.return_value = win

    def enter(d):
        for key, name in (("raw", "source0"), ("water", "waterLayer")):
            box = d.findChild(QComboBox, name)
            box.setCurrentIndex(box.findData(selected[key].id()))
            assert box.currentIndex() > 0
        assert d.findChild(QLineEdit, "waterDatum").text() == "Gauge A"
        next(
            b for b in d.findChildren(QPushButton)
            if b.text() == tr("入力概要を確認 → 実行")
        ).click()
        return 1

    with (
        patch.object(QDialog, "exec", enter),
        patch.object(forms, "ask", return_value=True) as confirm,
        patch.object(QMessageBox, "warning") as warning,
    ):
        forms.process(plugin, "correct")
        assert not warning.called, warning.call_args
        assert confirm.called
        plugin.start.assert_called_once()
        task = Mock()
        task.isCanceled.return_value = False
        out, restored = plugin.start.call_args.args[0](task)
    assert restored["water"]["sha256"] == m["water"]["sha256"]
    assert read(out / restored["surveys"][0]["csv"]) == read(
        run / m["surveys"][0]["csv"]
    )
    pr.clear()
    win.close()
    app.processEvents()


with test_dir() as tmp:
    home = Path(tmp).resolve()
    parts, books = files(home)
    src = Path(parts[0][1])
    tab = src.with_suffix(".tsv")
    tab.write_text(
        "lat\tlon\tdepth\ttemperature\ttime\n"
        + src.read_text().replace(",", "\t"), encoding="utf8",
    )
    parts[0][1] = str(tab)
    gauge = home / "B.csv"
    gauge.write_text(
        "date,time,level(cm),elevation(cm)\n"
        "2026-12-01,09:05,112,1112\n"
        + "".join(f"2026-12-01,09:{k},120,1120\n"
                  for k in range(10, 31, 5)), encoding="utf8",
    )
    books[1] = str(gauge)
    with patch.object(mapping_ui, "choose_mapping", side_effect=choose):
        exercise(home, parts, books, "correct")
        run, = home.glob("BathyAssist_*")
        m = w.manifest(run / "manifest.json")
        assert [r["role"] for r in m["input_conversions"]] == ["raw", "water"]
        exercise(home, parts, books, "batch")
        cache = input_files.Conversions()
        copy = cache.convert(None, tab, True, "+09:00")
        tab.unlink()
        try:
            cache.verify()
        except ValueError:
            pass
        else:
            raise AssertionError("Removed input was accepted")
        finally:
            cache.close()
        assert not copy.exists()
    gauge.unlink()
    replay(home, run, m)
    with patch.object(mapping_ui, "choose_mapping", return_value=None):
        try:
            input_files.mapping(None, src, True, "+09:00", force=True)
        except input_files.Cancelled:
            pass
        else:
            raise AssertionError("A cancellation fell back to native")
    print("Mixed files, weighted water, linked layers and cancellation PASS")
