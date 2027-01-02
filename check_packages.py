"""QGIS Python. Supply the directory of trusted v0.22.0-dev6 \
installer and v0.7 examples."""

import os


# Keep the QGIS application alive until Qt has released its widgets.
if __name__ == "__main__":
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from pathlib import Path
    from tempfile import TemporaryDirectory
    from zipfile import ZipFile
    from unittest.mock import Mock, patch
    import sys
    from qgis.core import QgsApplication, QgsProject
    from qgis.PyQt.QtWidgets import (
        QFileDialog,
        QMainWindow,
        QDialog,
        QTableWidget,
        QMessageBox,
    )
    from qgis.PyQt import sip
    from qgis.gui import QgsMapCanvas

    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name in [
            "BathyAssist_for_QGIS_v0.22.0-dev6.zip",
            "RiverXS_QGIS_v0.7-alpha_examples.zip",
        ]:
            p = Path(sys.argv[1]) / name
            with ZipFile(p) as z:
                z.extractall(root)
        sys.path.insert(0, str(root))
        app = QgsApplication([], False)
        app.initQgis()
        english = "--english" in sys.argv
        app.setTranslation("en_US" if english else "ja")
        from bathyassist_qgis import classFactory, workflow as w, layers

        assert Path(w.__file__).resolve().parent.parent == root
        p = classFactory(Mock())
        p.iface.mainWindow.return_value = QMainWindow()
        p.iface.mapCanvas.return_value = QgsMapCanvas()
        p.initGui()
        for k in ["B03", "B06"]:
            folder = root / "ready" / k
            manifest = folder / "manifest.json"
            m = w.manifest(manifest)
            read = []

            def answer(d):
                assert (
                    "Results saved" if english else "数値保存完了"
                ) in d.windowTitle()
                t = d.findChild(QTableWidget)
                data = "\n".join(
                    t.item(row, col).text()
                    for row in range(t.rowCount())
                    for col in range(2)
                )
                if english:
                    assert (
                        "Counted overlap" in data and "Net polygon" in data
                    )
                    import re

                    assert not re.search("[ぁ-んァ-ヶ一-龠]", data), data
                else:
                    assert (
                        "集計範囲のはみ出し" in data
                        and "外周内（除外域を除く）" in data
                    )
                assert ("0.7808 m²" if k == "B03" else "0.8 m²") in data
                read.append(k)
                return 0

            with (
                patch.object(
                    QFileDialog,
                    "getOpenFileName",
                    return_value=(str(manifest), "json"),
                ),
                patch.object(QDialog, "exec", answer),
                patch.object(QMessageBox, "warning") as warning,
            ):
                p.run("reload")
                assert not warning.called and read == [k]
            assert len(QgsProject.instance().mapLayers()) == 8
            f, layout = layers.figures(
                QgsProject.instance().mapLayer(p.last["change"]), dpi=160
            )
            from qgis.core import QgsLayoutItemLabel

            assert any(
                ("Erosion +0.000" if english else "侵食 +0.000") in u.text()
                for u in layout.items()
                if isinstance(u, QgsLayoutItemLabel)
            )
            assert next(f.glob("*.pdf")).read_bytes().startswith(b"%PDF")
            assert next(f.glob("*.png")).stat().st_size > 3000
            for rel in m["files"]:
                w.resolve(folder, m, rel)
            print(
                k,
                "01 restored, UI audit, 8 layers "
                "and 06 layout, source hashes intact",
            )
            QgsProject.instance().clear()
        p.unload()
        sip.delete(p.iface.mapCanvas())
        app.exitQgis()
