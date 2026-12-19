"""Open the finished layout after closing the calling dialog."""

from .i18n import tr as _t
from qgis.PyQt.QtCore import QTimer, QUrl
from qgis.PyQt.QtGui import QDesktopServices
from qgis.PyQt.QtWidgets import QApplication, QPushButton
from qgis.core import Qgis, QgsProject


def present(plugin, layout, folder):
    (
        "One initial fit. Preserve later zoom changes and the user's other "
        "windows."
    )

    def open_designer():
        if not plugin.alive:
            return
        try:
            if (
                layout
                not in QgsProject.instance().layoutManager().layouts()
            ):
                return
            designer = plugin.iface.openLayoutDesigner(layout)
            if designer is None:
                raise RuntimeError("layout designer unavailable")
            win = designer.window()
            if win.isMinimized():
                win.showNormal()
            else:
                win.show()
            # Use the designer's own notification area. No modal box on QGIS.
            try:
                bar = designer.messageBar()
                if bar is not None:
                    message = bar.createMessage(
                        "BathyAssist", _t("4分割図のPNGとPDFを保存しました")
                    )
                    button = QPushButton(_t("保存先を開く"), message)
                    button.clicked.connect(
                        lambda: QDesktopServices.openUrl(
                            QUrl.fromLocalFile(str(folder))
                        )
                    )
                    message.layout().addWidget(button)
                    bar.pushWidget(message, Qgis.MessageLevel.Success, 10)
            except (AttributeError, RuntimeError, TypeError):
                # An optional status bar must never prevent page fit and focus.
                pass

            def fit():
                if not plugin.alive:
                    return
                try:
                    if not win.isVisible() or win.isMinimized():
                        return
                    view = designer.view()
                    view.zoomFull()
                    if QApplication.activeModalWidget() is None:
                        win.raise_()
                        win.activateWindow()
                        view.setFocus()
                except (RuntimeError, AttributeError, TypeError):
                    # The user may have closed the layout since show().
                    return

            QTimer.singleShot(0, fit)
        except (RuntimeError, AttributeError, TypeError):
            # The PNG, PDF and the project layout have already been created.
            if plugin.alive:
                plugin.iface.messageBar().pushWarning(
                    "BathyAssist",
                    _t(
                        "保存済みです。レイアウトマネージャーから開いてください。"
                    ),
                )

    QTimer.singleShot(0, open_designer)
