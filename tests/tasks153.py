"""Exercise the message bar with live QGIS tasks and no external data."""

from threading import Event
from time import monotonic, sleep
from unittest.mock import Mock, patch

from qgis.core import Qgis
from qgis.gui import QgsMessageBar
from qgis.PyQt.QtWidgets import QMainWindow, QMessageBox

from testflow import app
from bathyassist_qgis import classFactory, i18n, support


def wait_for(predicate):
    end = monotonic() + 10
    while not predicate() and monotonic() < end:
        app.processEvents()
        sleep(0.01)
    assert predicate()


def exercise(plugin, bar, cancel):
    ready, release = Event(), Event()
    done = Mock()

    def work(task):
        ready.set()
        if not release.wait(12):
            raise RuntimeError("Test timed out")
        return 42

    work.stage = ["Import"]
    plugin.start(work, done)
    try:
        wait_for(ready.is_set)
        job = plugin.job
        stage = plugin.running_item
        assert job and stage
        for lang, text in (("ja", "完了後"), ("en", "Try again")):
            with patch.object(i18n, "LANGUAGE", lang):
                for mode in ("mapping", "raw", "water", "editor", "four"):
                    plugin.guard(mode)
                    item = bar.currentItem()
                    assert text in item.text() and "RX03" not in item.text()
                    assert item.level() == Qgis.MessageLevel.Info
                    assert plugin.job is job and not job.isCanceled()
                    assert plugin.running_item is stage
                bar.popWidget(item)
                app.processEvents()
                assert bar.currentItem() is stage
        plugin.start(work, done)
        assert plugin.job is job
        if cancel:
            plugin.guard("cancel")
            assert job.isCanceled()
    finally:
        release.set()
        wait_for(lambda: plugin.job is None)
    if cancel:
        done.assert_not_called()
    else:
        done.assert_called_once_with(42)
    assert plugin.running_item is None and plugin._busy_item is None
    assert bar.currentItem() is None


window = QMainWindow()
bar = QgsMessageBar(window)
iface = Mock()
iface.mainWindow.return_value = window
iface.messageBar.return_value = bar
plugin = classFactory(iface)
plugin.initGui()
try:
    with (
        patch.object(support, "QgsMessageLog") as log,
        patch.object(QMessageBox, "warning") as warn,
        patch.object(QMessageBox, "information") as info,
    ):
        exercise(plugin, bar, cancel=False)
        exercise(plugin, bar, cancel=True)
        info.assert_not_called()
        plugin.job = Mock()
        with patch.object(iface, "messageBar", return_value=None):
            plugin.guard("water")
        info.assert_called_once()
        plugin.guard("import_points")
        plugin.reset()
        assert bar.currentItem() is None
        warn.assert_not_called()
        log.logMessage.assert_not_called()
        with patch.object(plugin, "run", side_effect=ValueError("invalid")):
            plugin.guard("water")
        assert warn.call_args.args[2].startswith("RX03")
        assert log.logMessage.call_args.args[0].startswith("RX03")
        plugin.job = Mock()
        plugin.guard("four")
finally:
    plugin.unload()
    window.close()
assert bar.currentItem() is None
print("Busy notice, retry, cancel, fallback, real errors and unload OK")
