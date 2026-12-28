"""Mapping previews and lifecycle in the QGIS test host, no user data."""

from test_dirs import test_dir

import zipfile
from pathlib import Path
from unittest.mock import Mock, patch
from qgis.core import QgsApplication
from qgis.PyQt.QtWidgets import (
    QComboBox,
    QDialog,
    QFileDialog,
    QMainWindow,
    QPushButton,
    QSpinBox,
    QTableWidget,
)
from bathyassist_qgis import (
    classFactory,
    import_tools as io,
    mapping_ui,
    i18n,
)

app = QgsApplication([], False)
app.initQgis()
app.setTranslation("ja")
i18n.LANGUAGE = "ja"
win = QMainWindow()
iface = Mock()
iface.mainWindow.return_value = win
iface.activeLayer.return_value = None
plugin = classFactory(iface)
plugin.initGui()


def preview(path, check):
    with (
        patch.object(
            QFileDialog, "getOpenFileName", return_value=(str(path), "")
        ),
        patch.object(QDialog, "exec", check),
    ):
        mapping_ui.dialog(plugin)
    assert plugin.job is None


def csv_preview(d):
    assert d.findChild(QSpinBox).value() == 4
    assert [c.currentData() for c in d.findChildren(QComboBox)[2:]] == list(
        range(5)
    )
    d.reject()


def xlsx_preview(d):
    sheet, scale, *fields = d.findChildren(QComboBox)
    go = next(
        b for b in d.findChildren(QPushButton) if "確認して登録" in b.text()
    )
    assert not go.isEnabled() and sheet.count() == 2
    sheet.setCurrentIndex(1)
    assert go.isEnabled() and scale.currentIndex() == -1
    assert [c.currentData() for c in fields] == [0, 1, 2, None]
    scale.setCurrentIndex(2)
    assert scale.currentData() == 0.001
    sheet.setCurrentIndex(0)
    assert not go.isEnabled() and not d.findChild(QTableWidget).rowCount()
    d.reject()


with test_dir() as tmp:
    root = Path(tmp)
    p = root / "sample.csv"
    p.write_text(
        "\n"
        " , , , ,\n"
        "latitude,longtitude,depth,temperature,time\n"
        ",,2,18,1796083200123\n"
    )
    preview(p, csv_preview)
    a, b = root / "one.xlsx", root / "two.xlsx"
    io.write_water(a, [[46357, 0.25, 1200], [46357, 0.5, 1300]])
    with zipfile.ZipFile(a) as src, zipfile.ZipFile(b, "w") as output:
        for part in src.namelist():
            data = src.read(part)
            if part == "xl/workbook.xml":
                data = data.replace(
                    b"<sheets>",
                    b'<sheets><sheet name="Blank" sheetId="2" r:id="rId3"/>',
                )
            if part == "xl/_rels/workbook.xml.rels":
                data = data.replace(
                    b"</Relationships>",
                    b'<Relationship Id="rId3" '
                    b'Type="http://schemas.openxmlformats.org/'
                    b'officeDocument/2006/relationships/worksheet" '
                    b'Target="worksheets/sheet2.xml"/></Relationships>',
                )
            if part == "xl/worksheets/sheet1.xml":
                output.writestr(
                    "xl/worksheets/sheet2.xml",
                    data.split(b"<sheetData>")[0]
                    + b"<sheetData/></worksheet>",
                )
                data = data.replace(b"Level (m)", "水位（ｍｍ）".encode())
            if part == "[Content_Types].xml":
                data = data.replace(
                    b"</Types>",
                    b'<Override PartName="/xl/worksheets/sheet2.xml" '
                    b'ContentType="application/'
                    b"vnd.openxmlformats-officedocument."
                    b'spreadsheetml.worksheet+xml"/></Types>',
                )
            output.writestr(part, data)
    preview(b, xlsx_preview)
print(
    "Blank leading rows, exact header, "
    "sheet switch, metric units and cancel OK"
)
with test_dir() as tmp:
    from bathyassist_qgis import depth_ui, forms, workflow as w
    from qgis.PyQt.QtWidgets import QLabel

    src = Path(tmp) / "area.csv"
    src.write_text(
        "39,140,1,1796083200000\n"
        "39,140.001,2,1796083201000\n"
        "39.001,140,3,1796083202000\n"
    )
    info = w.describe(src, True)
    for locale, word in [("ja", "未補正"), ("en", "raw")]:
        i18n.LANGUAGE = locale
        assert word in forms._import_summary(info, "area")
        assert "03" in forms._import_summary(info, "unknown")
        assert "03" not in forms._import_summary(info, "line")

        def check_map(d):
            labels = " ".join(
                widget.text() for widget in d.findChildren(QLabel)
            )
            assert ("生水深" if locale == "ja" else "raw") in labels
            assert (
                "等水深線図" if locale == "ja" else "raw"
            ) in d.windowTitle()
            d.reject()

        with patch.object(QDialog, "exec", check_map):
            depth_ui.dialog(plugin)
        assert plugin.job is None
print("Raw/corrected hints, empty selection and line workflow in ja/en OK")
actions = len(plugin.actions)
assert actions > 0
plugin.initGui()
assert len(plugin.actions) == actions
plugin.unload()
plugin.unload()
assert not plugin.actions and not plugin.alive
plugin.initGui()
assert len(plugin.actions) == actions
plugin.unload()
assert (
    iface.addToolBarIcon.call_count
    == iface.removeToolBarIcon.call_count
    == 2
)
assert (
    iface.addPluginToMenu.call_count
    == iface.removePluginMenu.call_count
    == 2 * actions
)
print("Repeated init/unload and re-enable, menu and toolbar counts OK")
app.exitQgis()
