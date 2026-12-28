from test_dirs import test_dir
from testflow import raw, water
from unittest.mock import patch, Mock
from qgis.PyQt.QtWidgets import (
    QDialog,
    QFileDialog,
    QPushButton,
    QComboBox,
    QLineEdit,
    QCheckBox,
)
from qgis.PyQt.QtCore import QTimer, Qt
from qgis.PyQt.QtTest import QTest
from bathyassist_qgis import forms

original = QDialog.exec
with test_dir() as root:
    for mode in ("raw", "water"):
        for action in ("close", "escape", "cancel", "submit"):
            plugin = Mock(directory="")
            plugin.iface.mainWindow.return_value = None
            errors = []

            def run(d):
                def act():
                    try:
                        edits = d.findChildren(QLineEdit)
                        src, dst, tz = edits
                        buttons = d.findChildren(QPushButton)

                        def click(name):
                            next(
                                b for b in buttons if b.text() == name
                            ).click()

                        click("取り込む")
                        assert d.isVisible()
                        tz.setText("UTC")
                        source = str(raw[-1] if mode == "raw" else water)
                        with patch.object(
                            QFileDialog,
                            "getOpenFileName",
                            side_effect=[
                                ("wrong.csv", ""),
                                ("", ""),
                                (source, ""),
                            ],
                        ):
                            for expected in (
                                "wrong.csv",
                                "wrong.csv",
                                source,
                            ):
                                buttons[0].click()
                                assert src.text() == expected
                        with patch.object(
                            QFileDialog,
                            "getExistingDirectory",
                            side_effect=[root, ""],
                        ):
                            buttons[1].click()
                            buttons[1].click()
                        assert dst.text() == root and tz.text() == "UTC"
                        if mode == "raw":
                            method, zero = d.findChildren(QComboBox)
                            method.setCurrentIndex(2)
                            method.setCurrentIndex(1)
                            zero.setCurrentIndex(1)
                            d.findChild(QCheckBox).setChecked(False)
                        if action == "close":
                            d.close()
                        elif action == "escape":
                            QTest.keyClick(d, Qt.Key.Key_Escape)
                        elif action == "cancel":
                            click("キャンセル")
                        else:
                            click("取り込む")
                    except BaseException as exc:
                        errors.append(exc)
                        d.reject()

                QTimer.singleShot(0, act)
                return original(d)

            with patch.object(QDialog, "exec", run):
                forms.simple(plugin, mode)
            if errors:
                raise errors[0]
            if action != "submit":
                plugin.start.assert_not_called()
                assert plugin.directory == ""
            else:
                plugin.start.assert_called_once()
                task = Mock()
                task.isCanceled.return_value = False
                result = plugin.start.call_args.args[0](task)
                assert result[1]["role"] == mode
                if mode == "raw":
                    assert (
                        result[1]["method"] == "area"
                        and result[1]["allow_zero"]
                    )
            print(mode, action, "OK")
