import re
from pathlib import Path
from unittest.mock import Mock, patch
from qgis.core import QgsApplication
from qgis.PyQt.QtWidgets import QMainWindow


# Keep the QGIS application alive until Qt has released its widgets.
if __name__ == "__main__":
    app = QgsApplication([], False)
    app.initQgis()
    from bathyassist_qgis import classFactory, support, about, i18n

    checked = []
    metadata = Path(about.__file__).with_name("metadata.txt")
    lines = metadata.read_text(encoding="utf-8").splitlines()
    contact = "ryuna.abe.dev@gmail.com"
    assert "email=" + contact in lines
    assert "tracker=" + about.ISSUES in lines
    assert "homepage=" + about.GUIDE in lines

    def inspect_dialog(d):
        assert "Development assistance: ChatGPT (OpenAI)" in d.details.text()
        assert contact in d.details.text()
        assert contact not in about.environment()
        assert d.ok.isDefault()
        assert d.guide.text() == i18n.bi("使い方", "User guide")
        board = Mock()
        board.text.return_value = about.environment()
        with patch.object(about.QApplication, "clipboard", return_value=board):
            browser.assert_not_called()
            board.setText.assert_not_called()
            d.copy.click()
            board.setText.assert_called_once_with(about.environment())
            fields = board.setText.call_args.args[0].splitlines()
            assert len(fields) == 6
            assert fields[0] == "BathyAssist 0.22.0-dev6"
            assert fields[4] in (
                "OS Linux", "OS Windows", "OS macOS", "OS Other"
            )
            names = [(1, "QGIS"), (2, "Qt"), (3, "PyQt"), (5, "Python")]
            for i, name in names:
                assert re.fullmatch(name + r" [0-9.]+", fields[i])
            browser.assert_not_called()
            browser.return_value = True
            d.guide.click()
            d.issues.click()
            urls = [c.args[0].toString() for c in browser.call_args_list]
            assert urls == [about.GUIDE, about.ISSUES]
            browser.return_value = False
            d.issues.click()
            assert about.ISSUES in d.status.text()
            board.text.return_value = ""
            d.copy.click()
            assert about.environment() in d.status.text()
            d.ok.click()
            assert d.result() == 1
            checked.append(i18n.LANGUAGE)
        return 1

    iface = Mock()
    iface.mainWindow.return_value = QMainWindow()
    p = classFactory(iface)
    secret = "private-name/123.456"
    with (
        patch.object(support, "QgsMessageLog") as log,
        patch.object(support.QMessageBox, "warning"),
        patch.object(about.QDesktopServices, "openUrl") as browser,
        patch.object(about.AboutDialog, "exec", inspect_dialog),
    ):
        for lang in ("ja", "en"):
            browser.reset_mock()
            with patch.object(i18n, "LANGUAGE", lang):
                p.guard("about")
        assert checked == ["ja", "en"]
        with patch.dict(
            "sys.modules",
            {"numpy": None, "bathyassist_qgis.analysis": None},
        ):
            p.guard("demo")
        assert log.logMessage.call_args.args[0].startswith("RX01")
        for cls, code in [
            (ImportError, "RX01"),
            (PermissionError, "RX02"),
            (ValueError, "RX03"),
            (RuntimeError, "RX99"),
        ]:
            support.warn(None, cls(secret))
            line = log.logMessage.call_args.args[0]
            assert line.startswith(code) and secret not in line
    print("About, missing import, four sanitized error codes OK")
    app.exitQgis()
