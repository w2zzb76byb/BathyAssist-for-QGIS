from unittest.mock import Mock, patch
from qgis.core import QgsApplication
from qgis.PyQt.QtWidgets import QMainWindow


# Keep the QGIS application alive until Qt has released its widgets.
if __name__ == "__main__":
    app = QgsApplication([], False)
    app.initQgis()
    from bathyassist_qgis import classFactory, support

    iface = Mock()
    iface.mainWindow.return_value = QMainWindow()
    p = classFactory(iface)
    secret = "private-name/123.456"
    with (
        patch.object(support, "QgsMessageLog") as log,
        patch.object(support.QMessageBox, "warning"),
        patch.object(support.QMessageBox, "about") as about,
    ):
        p.guard("about")
        assert (
            "Development assistance: ChatGPT (OpenAI)"
            in about.call_args.args[2]
        )
        with patch.dict(
            "sys.modules", {"numpy": None, "bathyassist_qgis.analysis": None}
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
