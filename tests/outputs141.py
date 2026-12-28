"""Exercise saved-figure actions with a stub for the desktop application."""

from test_dirs import test_dir

from pathlib import Path
from unittest.mock import Mock, patch

from testflow import app, layer_tools, opts, paths, pr, w
from bathyassist_qgis import (
    depth_map,
    depth_print,
    depth_ui,
    forms,
    i18n,
    lines,
    outputs,
)
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtTest import QTest
from qgis.PyQt.QtWidgets import (
    QComboBox,
    QDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
)


def click(d, key):
    next(b for b in d.findChildren(QPushButton) if key in b.text()).click()


def targets(launch):
    urls = [call.args[0] for call in launch.call_args_list]
    assert all(url.isLocalFile() and not url.host() for url in urls)
    return [Path(url.toLocalFile()) for url in urls]


def test_local(win, root, launch):
    (root / "a.pdf").write_bytes(b"%PDF-1.4\n")
    (root / "bad.png").write_bytes(b"invalid")
    for name in (
        "bad.png",
        "none.png",
        "../a.pdf",
        "a.exe",
        "https://example.invalid",
        "x:a.pdf",
        "a.pdf/../a.pdf",
    ):
        assert not outputs._open(root, name)
    link = root / "linked.pdf"
    try:
        link.symlink_to(root / "a.pdf")
    except OSError:
        # Windows may not allow symlinks under this account.
        assert not link.exists()
    else:
        assert not outputs._open(root, link.name)
    launch.assert_not_called()

    def test_keys(d):
        d.show()
        app.processEvents()
        assert d.focusWidget().text() == i18n.tr("閉じる")
        QTest.keyClick(d, key)
        assert not d.isVisible()
        return d.result()

    for key in (Qt.Key.Key_Return, Qt.Key.Key_Escape):
        with patch.object(QDialog, "exec", test_keys):
            outputs.saved(win, "Test", root, [("One", "a")])
        launch.assert_not_called()

    (root / "comparison").mkdir()

    def stats(d):
        d.findChild(QPushButton, "openComparison").click()
        d.accept()
        return d.result()

    with patch.object(QDialog, "exec", stats):
        outputs.saved(win, "Test", root, [("One", "a")], comparison=True)
        assert targets(launch) == [root / "comparison"]
    launch.reset_mock()

    def fail(d):
        d.show()
        click(d, "Open PDF")
        assert d.isVisible()
        assert any(
            "Could not open" in obj.text() and obj.isVisible()
            for obj in d.findChildren(QLabel)
        )
        click(d, "Close")
        return d.result()

    with (
        patch.object(i18n, "LANGUAGE", "en"),
        patch.object(QDialog, "exec", fail),
    ):
        launch.return_value = False
        outputs.saved(win, "Test", root, [("One", "a")])
        assert targets(launch) == [root / "a.pdf"]
    launch.return_value = True
    launch.reset_mock()
    print("Default close, Esc, local paths, links and open failure OK")


def test_prints(win, root, launch):
    result = depth_map.create(
        root, paths[0], w.sha(paths[0]), "2000-01-01", h=0.4
    )
    folder, meta = result
    added = depth_ui.register(result)
    base = folder / "print"

    def inspect(d):
        launch.assert_not_called()
        assert not d.findChild(QComboBox)
        text = " ".join(w.text() for w in d.findChildren(QLabel))
        assert (
            "通常版" in text and "背景版" in text and "secret" not in text
        )
        click(d, "PDFを開く")
        click(d, "画像を開く")
        click(d, "保存先を開く")
        assert targets(launch) == [
            base / "depth.pdf",
            base / "depth.png",
            base,
        ]
        return 1

    with patch.object(QDialog, "exec", inspect):
        depth_ui._print_result(
            win, "Test", folder, meta, added, ("secret", 65, "test"), "63"
        )
    launch.reset_mock()
    with (
        patch.object(depth_print, "export", side_effect=OSError("test")),
        patch.object(QDialog, "exec") as modal,
        patch.object(QMessageBox, "warning") as warning,
    ):
        depth_ui._print_result(win, "Test", folder, meta, added, None, "63")
        modal.assert_not_called()
        warning.assert_called_once()
        launch.assert_not_called()
    pr.clear()
    print("Basemap failure retains standard outputs, print failure OK")


def test_charts(win, root, launch):
    layer = lines.display(
        lines.detect(Path("demo/line_survey_synthetic.csv"))
    )
    layer.selectAll()
    selected = lines.confirmed(lines.freeze(layer, root))
    folder, data = w.run(root, "profile", paths, profiles=selected, **opts)
    layers = layer_tools.attach(folder, data)
    plugin = Mock()
    plugin.iface.mainWindow.return_value = win
    plugin.last = {"change": layers[2].id()}
    plugin.points = []

    def check(d):
        if d.objectName() != "bathyassist_outputs":
            return 1
        launch.assert_not_called()
        combo = d.findChild(QComboBox)
        assert combo.count() == 3
        assert not any(
            "PDF" in b.text() for b in d.findChildren(QPushButton)
        )
        combo.setCurrentIndex(2)
        assert selected[2][0] in combo.currentText()
        click(d, "画像を開く")
        (png,) = targets(launch)
        assert png.is_file() and png.name.endswith("_003.png")
        assert png.parent.parent == folder
        return 1

    with patch.object(QDialog, "exec", check):
        forms.simple(plugin, "chart")
    launch.assert_called_once()
    pr.clear()
    print("Deferred section chart, selected PNG only OK")


with (
    test_dir() as td,
    patch.object(
        outputs.QDesktopServices, "openUrl", return_value=True
    ) as op,
):
    root = Path(td) / "A # 日本語 %"
    root.mkdir()
    window = QMainWindow()
    test_local(window, root, op)
    test_prints(window, root, op)
    test_charts(window, root, op)
    window.close()
