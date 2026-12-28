"""Qt smoke test. QGIS host interface, file choices and \
confirmations are simulated."""

from test_dirs import test_dir

from qgis.core import QgsApplication, QgsProject
from qgis.PyQt.QtWidgets import (
    QCheckBox,
    QDialog,
    QFileDialog,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QWidget,
)
from qgis.PyQt.QtCore import QTimer, Qt, QPoint
from qgis.PyQt.QtTest import QTest
from pathlib import Path
from unittest.mock import Mock, patch
import time


# Keep the QGIS application alive until Qt has released its widgets.
if __name__ == "__main__":
    app = QgsApplication([], False)
    app.initQgis()
    app.setTranslation("ja")
    restore = False
    from bathyassist_qgis import classFactory, workflow as w, layers as L

    pr = QgsProject.instance()
    iface = Mock()
    win = QMainWindow()
    iface.mainWindow.return_value = win
    iface.activeLayer.return_value = None
    iface.setActiveLayer.side_effect = lambda widget: setattr(
        iface.activeLayer, "return_value", widget
    )
    plugin = classFactory(iface)
    plugin.initGui()
    plugin.zoom = False
    orig = QDialog.exec
    errors = []

    def enter(d):
        title = d.windowTitle()
        print(title, flush=True)

        def act():
            def click(s):
                next(
                    b for b in d.findChildren(QPushButton) if s in b.text()
                ).click()

            try:
                if "取り込む" in title:
                    if "disabled.csv" in title:
                        next(
                            v
                            for v in d.findChildren(QCheckBox)
                            if "ズーム" in v.text()
                        ).setChecked(False)
                    click("確認して登録")
                elif "測点を選択" in title:
                    click("時系列を表示")
                elif "測点の確認" in title:
                    if restore:
                        click("除外前を復元")
                        return
                    g = next(
                        i
                        for i in d.findChildren(QWidget)
                        if type(i).__name__ == "Graph"
                    )
                    QTest.mousePress(
                        g, Qt.MouseButton.LeftButton, pos=QPoint(60, 20)
                    )
                    QTest.mouseRelease(
                        g, Qt.MouseButton.LeftButton, pos=QPoint(300, 25)
                    )
                    click("時間帯を除外")
                    click("元に戻す")
                    a, b, reason = d.findChildren(QLineEdit)
                    a.setText("2026-12-01 09:00:00.000")
                    b.setText("2026-12-01 09:00:10.000")
                    reason.setText("test")
                    click("時間帯を除外")
                    assert any(
                        "118" in widget.text()
                        for widget in d.findChildren(QLabel)
                    )
                    click("別版を保存")
                elif "等水深線図の作成" in title:
                    next(
                        v
                        for v in d.findChildren(QCheckBox)
                        if "A4" in v.text()
                    ).setChecked(True)
                    click("条件を確認して作成")
                else:
                    d.reject()
            except BaseException as e:
                import traceback

                traceback.print_exc()
                errors.append(e)
            if d.isVisible():
                d.reject()

        QTimer.singleShot(20, act)
        return orig(d)

    with (
        test_dir() as tmp,
        patch.object(QDialog, "exec", enter),
        patch.object(QFileDialog, "getExistingDirectory", return_value=tmp),
        patch.object(
            QMessageBox,
            "question",
            return_value=QMessageBox.StandardButton.Yes,
        ),
        patch.object(QMessageBox, "information"),
        patch.object(QMessageBox, "warning") as warnings,
    ):

        def run(key):
            plugin.run(key)
            t = time.time()
            while plugin.job and time.time() - t < 60:
                app.processEvents()
                time.sleep(0.01)
            if errors:
                raise errors[0]
            assert not plugin.job and not warnings.called, (
                warnings.call_args
            )

        from bathyassist_qgis import import_tools

        p = Path(tmp) / "level.xlsx"
        import_tools.write_water(
            p, [[46357, 9 / 24, 7.0], [46357, 10 / 24, 7.1]]
        )
        with patch.object(
            QFileDialog, "getOpenFileName", return_value=(str(p), "")
        ):
            run("mapping")
        water, m = L.original(iface.activeLayer())
        assert m["info"]["rows"] == 2
        iface.zoomToActiveLayer.assert_not_called()
        p = Path("samples/survey_1.csv").absolute()
        with patch.object(
            QFileDialog, "getOpenFileName", return_value=(str(p), "")
        ):
            run("mapping")
        source, m = L.original(iface.activeLayer())
        assert m["info"]["gps"] == 121
        iface.zoomToActiveLayer.assert_called_once_with()
        raw_layer = iface.activeLayer()
        run("isobaths")
        import json

        raw_result = json.loads(
            next(
                Path(tmp).glob("BathyAssist_Depth*/depth_map.json")
            ).read_text(encoding="utf-8")
        )
        assert (
            raw_result["field"] == "depth_raw_m"
            and not raw_result["corrected"]
            and raw_result["reference"] is None
        )
        assert (
            raw_result["counts"]["valid"] == 121 and raw_result["lines"] > 0
        )
        assert "未補正" in iface.activeLayer().name()
        iface.setActiveLayer(raw_layer)
        root, m = w.run(tmp, "correct", [source], water=water)
        digest = m["surveys"][0]["sha256"]
        point = L.attach(root, m)[0]
        iface.setActiveLayer(point)
        run("review")
        kept = iface.activeLayer()
        _, (r, meta, j) = L.source(kept)
        assert (
            meta["surveys"][0]["total"] == 118
            and meta["review"]["excluded"] == 3
        )
        run("isobaths")
        assert (
            len(list(Path(tmp).glob("BathyAssist_Depth*/print/depth.pdf")))
            == 2
        )
        iface.setActiveLayer(kept)
        restore = True
        run("review")
        _, (r, meta, j) = L.source(iface.activeLayer())
        assert (
            meta["surveys"][0]["sha256"] == digest
            and meta["surveys"][0]["total"] == 121
        )
        print("Mapping, timed drag, undo, review, A4 output and restore OK")
        # Check the view switch without filtering or mutating the layer.
        iface.zoomToActiveLayer.reset_mock()
        first = (
            "39.0,140.0,2,1796083200000\n39.0001,140.0001,2,1796083201000\n"
        )
        second = (
            "39.03,140.03,2,1796083202000\n"
            "39.0301,140.0301,2,1796083203000\n"
        )
        for file_name, content in [
            ("disabled.csv", first),
            ("missing.csv", ",,1.4,1796083200000\n"),
        ]:
            f = Path(tmp) / file_name
            f.write_text(content)
            with patch.object(
                QFileDialog, "getOpenFileName", return_value=(str(f), "")
            ):
                run("mapping")
        iface.zoomToActiveLayer.assert_not_called()
        f = Path(tmp) / "separate.csv"
        f.write_text(first + second)
        with patch.object(
            QInputDialog,
            "getItem",
            side_effect=lambda *args: (args[3][2], True),
        ):
            with patch.object(
                QFileDialog, "getOpenFileName", return_value=(str(f), "")
            ):
                run("mapping")
        iface.mapCanvas().setExtent.assert_called_once()
        assert iface.activeLayer().featureCount() == 4
        with patch.object(
            QInputDialog,
            "getItem",
            side_effect=lambda *args: (args[3][0], True),
        ):
            run("site_zoom")
        iface.zoomToActiveLayer.assert_called_once_with()
        print("Zoom off, missing GPS, site selection and all points OK")
        plugin.unload()
        pr.clear()
