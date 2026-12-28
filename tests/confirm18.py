"""Repeat save from the editor, menu, and a reopened project."""

from test_dirs import test_dir
from pathlib import Path
from unittest.mock import Mock, patch

from qgis.core import QgsApplication, QgsProject
from qgis.PyQt.QtWidgets import (
    QDialog,
    QFileDialog,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QPlainTextEdit,
    QTableWidget,
)

from bathyassist_qgis import (
    classFactory,
    confirmation,
    lines,
    plan_ui,
    outputs,
)


def run(root, win):
    project = QgsProject.instance()
    iface = Mock()
    iface.mainWindow.return_value = win
    plugin = classFactory(iface)
    plugin.initGui()
    with (
        patch.object(
            QFileDialog, "getExistingDirectory", return_value=str(root)
        ),
        patch.object(plan_ui.PlanDialog, "exec", return_value=1),
        patch.object(
            QMessageBox, "exec", return_value=QMessageBox.StandardButton.Yes
        ),
    ):
        plugin.run("plan_demo")
    ed = plugin.editor
    (layer,) = [x for x in ed.active() if x.selectedFeatureCount()]
    iface.activeLayer.return_value = layer

    def reselect():
        layer.selectAll()
        ed.refresh()

    def names(parent, source):
        assert plugin.saving_sections and not ed.save_button.isEnabled()
        assert all(not a.isEnabled() for a in plugin.section_actions)
        ed.save_button.click()
        ed.freeze()
        plugin.run("freeze")
        return {f.id(): str(f["uid"]) for f in source.selectedFeatures()}

    assert (
        confirmation.matching(
            confirmation.signature(
                layer,
                layer.selectedFeatures(),
                {f.id(): str(f["uid"]) for f in layer.selectedFeatures()},
            )
        )
        is None
    )
    messages = []

    def receipt(d):
        assert d.objectName() == "sectionReceipt"
        body = d.findChild(QPlainTextEdit).toPlainText()
        assert body.endswith(".gpkg") and Path(body).is_file()
        table = d.findChild(QTableWidget, "confirmedSummary")
        assert table.rowCount() == 3
        assert [table.item(i, 0).text() for i in range(3)] == [
            "S01",
            "S02",
            "S03",
        ]
        assert all("2.0000" in table.item(i, 2).text() for i in range(3))
        messages.append(body)
        with patch.object(outputs, "_open", return_value=True) as opened:
            d.findChild(QPushButton, "openFolder").click()
            opened.assert_called_once_with(root)
        return 0

    with (
        patch.object(
            QFileDialog, "getExistingDirectory", return_value=str(root)
        ),
        patch.object(lines, "naming", side_effect=names),
        patch.object(QDialog, "exec", receipt),
    ):
        with patch.object(lines, "freeze", side_effect=OSError):
            try:
                ed.freeze()
            except OSError:
                pass
            else:
                raise AssertionError("Simulated failure missed")
        assert ed.save_button.isEnabled() and not plugin.saving_sections
        assert not messages
        ed.freeze()
        assert len(messages) == 1
        assert len(list(root.glob("sections_*.gpkg"))) == 1
        fixed = iface.setActiveLayer.call_args.args[0]
        assert len(lines.confirmed(fixed)) == 3
        reselect()
        with patch.object(
            QMessageBox, "exec", return_value=QMessageBox.StandardButton.No
        ) as ask:
            ed.freeze()
            ask.assert_called_once()
            assert iface.setActiveLayer.call_args.args[0] == fixed
        assert len(list(root.glob("sections_*.gpkg"))) == 1
        with patch.object(
            QMessageBox, "exec", return_value=QMessageBox.StandardButton.Yes
        ):
            plugin.run("freeze")
        assert (
            len(messages) == 2
            and len(list(root.glob("sections_*.gpkg"))) == 2
        )
        assert not plugin.saving_sections and ed.save_button.isEnabled()
        assert all(a.isEnabled() for a in plugin.section_actions)
    plugin.unload()
    project.clear()
    print(
        "Save failure, retry, re-entry, duplicate "
        "refusal, explicit copy and receipts OK"
    )


if __name__ == "__main__":
    with test_dir() as tmp:
        app = QgsApplication([], False, tmp)
        app.initQgis()
        win = QMainWindow()
        root = Path(tmp) / "確認 test"
        root.mkdir()
        run(root, win)
        win.close()
        app.exitQgis()
