from test_dirs import test_dir
import json
from pathlib import Path
from qgis.core import QgsFeature, QgsGeometry, QgsPointXY
from testflow import layer_tools, opts, paths, w
from bathyassist_qgis import forms, lines, profiles, datum, classFactory
from qgis.PyQt.QtWidgets import (
    QDialog,
    QLineEdit,
    QDialogButtonBox,
    QTableWidget,
)
from qgis.PyQt.QtCore import QTimer
from unittest.mock import Mock, patch
from types import SimpleNamespace

assert [
    layer_tools.datum_status(m)
    for m in ({}, {"datum": "TEST"}, {"datum": "TEST", "evidence": "x"})
] == ["基準名未登録", "基準名登録済・根拠未確認", "基準確認済"]
with test_dir() as tmp:
    root = Path(tmp)
    r, m = w.run(root, "demo", paths, **opts)
    pts = [
        v
        for v in layer_tools.attach(r, m)
        if layer_tools.role(v) == "point"
    ]
    assert any(
        "根拠" in e
        for e in datum.check(
            [layer_tools.source(x) for x in pts], "area", "confirmed", True
        )[1]
    )
    inputs = [(forms.combo("point"), QLineEdit()) for _ in pts]
    edit = QLineEdit()
    forms.bind_common(inputs, edit)
    a, b = [pair[0] for pair in inputs]
    a.setCurrentIndex(1)
    assert not edit.text()
    b.setCurrentIndex(2)
    assert edit.text() == "SYNTHETIC_DATUM"
    b.setCurrentIndex(0)
    assert not edit.text()
    edit.setText("manual")
    b.setCurrentIndex(2)
    assert edit.text() == "manual"
    edit.clear()
    with patch.object(
        layer_tools,
        "binding",
        side_effect=lambda x, preview: (root, dict(datum=x.id()), 0),
    ):
        a.setCurrentIndex(0)
        a.setCurrentIndex(1)
        assert not edit.text()
    iface = Mock()
    iface.mainWindow.return_value = None
    plugin = classFactory(iface)
    plugin.run("manual")
    layer = iface.setActiveLayer.call_args.args[0]
    for y in [10, 10.001]:
        f = QgsFeature(layer.fields())
        f.setGeometry(
            QgsGeometry.fromPolylineXY(
                [QgsPointXY(-150, y), QgsPointXY(-149.999, y)]
            )
        )
        assert layer.addFeature(f)
        assert layer.selectedFeatureCount() == 1
    layer.selectAll()
    original = QDialog.exec

    def run(d):
        table = d.findChild(QTableWidget)
        a, b = [table.cellWidget(i, 1) for i in range(2)]
        assert [a.text(), b.text()] == ["XS001", "XS002"]
        ok = d.findChild(QDialogButtonBox).button(
            QDialogButtonBox.StandardButton.Ok
        )
        for wrong in ("XS002", "", "=unsafe"):
            a.setText(wrong)
            ok.click()
            assert not d.result()
        a.setText("橋梁直下")
        QTimer.singleShot(0, ok.click)
        return original(d)

    with patch.object(QDialog, "exec", run):
        names = lines.naming(None, layer)
    saved = lines.freeze(layer, root, names)
    assert {x for x, _ in lines.confirmed(saved)} == {"橋梁直下", "XS002"}

    def records(x):
        return [json.loads(f["details"]) for f in x.getFeatures()]

    old = records(saved)
    copy = lines.rename_copy(saved)
    other = lines.freeze(
        copy,
        root,
        {f.id(): "新" + f["uid"] for f in copy.selectedFeatures()},
    )
    assert {r["section_uuid"] for r in records(other)} == {
        r["section_uuid"] for r in old
    }
    assert records(saved) == old
    assert (
        profiles.file_key(
            SimpleNamespace(context=dict(confirmed=old)),
            0,
            SimpleNamespace(id="橋梁直下"),
        )
        == "XS001_橋梁直下"
    )
    print(
        "status, matching, mismatch, reset, "
        "override, safety, auto-select, naming, copy, UUID OK"
    )
