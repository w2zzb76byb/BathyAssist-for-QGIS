from test_dirs import test_dir
from pathlib import Path
from qgis.core import QgsProject
from testflow import app, layer_tools, pr, raw, w, water
from unittest.mock import Mock, patch
import bathyassist_qgis
from qgis.PyQt.QtWidgets import (
    QMainWindow,
    QDialog,
    QComboBox,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QCheckBox,
)
import time


def chain(root):
    iface = Mock()
    iface.mainWindow.return_value = QMainWindow()
    plugin = bathyassist_qgis.classFactory(iface)
    plugin.initGui()
    plugin.zoom = False
    plugin.directory = str(root)
    assert [a.text()[:2] for a in plugin.actions[:7]] == [
        "%02d" % i for i in range(1, 8)
    ]
    imported = [
        layer_tools.input_layer(*w.ingest(root, p, "raw", "+09:00"))
        for p in raw
    ]
    imported.append(
        layer_tools.input_layer(*w.ingest(root, water, "water", "+09:00"))
    )

    def enter(d):
        if "0.22.0-dev2" not in d.windowTitle():
            return 1
        combos = d.findChildren(QComboBox)
        if not plugin.points:
            for box, layer in zip(combos, imported):
                ix = box.findData(layer.id())
                assert ix > 0
                box.setCurrentIndex(ix)
            assert [
                combos[3].itemText(i) for i in range(combos[3].count())
            ] == ["線形補間", "直前観測値"]
            fields = d.findChildren(QLineEdit)
            assert not fields[-1].isEnabled()
            sound = next(
                b
                for b in d.findChildren(QCheckBox)
                if b.text() == "音速補正"
            )
            sound.setChecked(True)
            assert fields[-1].isEnabled()
            sound.setChecked(False)
        else:
            assert [b.currentData() for b in combos[:2]] == [None, None]
            for b, lid in zip(combos, plugin.points):
                b.setCurrentIndex(b.findData(lid))
            assert [b.currentData() for b in combos[:2]] == plugin.points
        next(
            b for b in d.findChildren(QPushButton) if "入力概要" in b.text()
        ).click()
        return 1

    with (
        patch.object(QDialog, "exec", enter),
        patch.object(QMessageBox, "warning") as war,
    ):
        for key in ["correct", "area"]:
            plugin.run(key)
            start = time.time()
            while plugin.job and time.time() - start < 90:
                app.processEvents()
                time.sleep(0.01)
            assert plugin.job is None and not war.called, war.call_args
            assert len(plugin.points) == 2
            print(
                key, len(pr.mapLayers()), len(pr.layoutManager().layouts())
            )
    assert len(pr.mapLayers()) == 13 and not pr.layoutManager().layouts()
    hidden = set(plugin.hidden)
    assert set(plugin.points).issubset(hidden)
    assert not any(
        pr.layerTreeRoot().findLayer(i).itemVisibilityChecked()
        for i in hidden
    )
    plugin.run("unhide")
    assert not plugin.hidden and all(
        pr.layerTreeRoot().findLayer(i).itemVisibilityChecked()
        for i in hidden
    )
    print("hidden input points restored OK")
    ex = pr.mapLayer(plugin.points[0])
    mapping = {
        k: k
        for k in w.REQUIRED[2:]
        + ["depth_ref_m", "time_aligned_unix_ms", "temperature_c"]
    }
    snap = layer_tools.snapshot(ex, root / "x.csv", mapping)
    assert w.describe(snap)["usable"] == 121
    print("menu/sound/default/mapped layer passed")
    plugin.unload()
    pr.clear()


with test_dir() as d:
    chain(Path(d))

QgsProject.instance().clear()
app.exitQgis()
