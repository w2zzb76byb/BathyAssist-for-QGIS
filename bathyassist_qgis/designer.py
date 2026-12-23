"""Open the finished layout after closing the calling dialog."""

from .i18n import bi, tr as _t
from . import outputs
from qgis.PyQt.QtCore import QTimer
from qgis.PyQt.QtWidgets import QApplication, QComboBox
from qgis.core import Qgis, QgsProject


def present(plugin, layout, folder, *, stem=None, background=None):
    """Keep the normal export available if a requested copy fails."""
    stem = stem or folder.name
    copied = False
    warning = ""
    if background:
        from .basemap import export, LayoutRegistrationError

        try:
            layout = export(layout, folder, stem, background)
            copied = True
        except LayoutRegistrationError:
            copied = True
            warning = bi(
                "両方の図を保存しました。背景付きレイアウトは未登録です。",
                "Both saved. Could not register the basemap layout.",
            )
        except Exception:
            # A provider error can include URLs, credentials or local paths.
            warning = bi(
                "通常版は保存済みです。背景付きの保存に失敗しました。"
                "背景の範囲・描画と保存先を確認してください。",
                "Standard files saved. Basemap failed. Check coverage, "
                "rendering and destination.",
            )
        if warning:
            plugin.iface.messageBar().pushWarning("BathyAssist", warning)

    def notify(bar):
        if bar is None:
            return
        message = bar.createMessage(
            "BathyAssist", warning or (
                bi("4分割図を2種類保存しました", "Both four-panel maps saved")
                if copied else bi("4分割図を保存しました", "Four-panel map saved")
            )
        )
        if copied:
            choice = QComboBox(message)
            choice.addItem(bi("背景地図付き", "Basemap"), stem + "_basemap")
            choice.addItem(bi("通常版", "Standard"), stem)
            message.layout().addWidget(choice)
        for button in outputs.buttons(
            message, folder, lambda: choice.currentData() if copied else stem,
            lambda text: bar.pushWarning("BathyAssist", text),
        ):
            message.layout().addWidget(button)
        level = Qgis.MessageLevel
        status = level.Warning if warning else level.Success
        bar.pushWidget(message, status, 15)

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
                notify(designer.messageBar() or plugin.iface.messageBar())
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
