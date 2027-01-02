"""Verify actual CRS selectors, mapped XYZ confirmation and invalidation."""
from pathlib import Path
from zipfile import ZipFile

from qgis.core import QgsCoordinateReferenceSystem
from qgis.PyQt.QtWidgets import QScrollArea

from test_dirs import test_dir
from testflow import app
from bathyassist_qgis.i18n import bi
from bathyassist_qgis.import_tools import write_water
from bathyassist_qgis.xyz_ui import Editor


def choose(widget, code):
    i = widget.findData(code)
    assert i >= 0
    widget.setCurrentIndex(i)


def crs(widget, code):
    widget.setCrs(QgsCoordinateReferenceSystem(code))


def invalid(d):
    d.check.click()
    assert not d.confirmed.isEnabled(), d.error.text()
    assert not d.ok.isEnabled()
    assert d.mapping is None and d.error.text()


def preview(d):
    assert not d.ok.isEnabled() and not d.confirmed.isChecked()
    d.check.click()
    app.processEvents()
    assert d.confirmed.isEnabled(), d.error.text()
    assert "EPSG:4326" in d.error.text()
    d.apply()
    assert d.mapping is None and not d.result()
    d.confirmed.click()
    assert d.ok.isEnabled()


def projected(home):
    file = home / "平面直角.csv"
    file.write_text(
        "ID,X,Y,Z\nA,-999,100,150\nB,-998,100,140\n",
        encoding="cp932",
    )
    d = Editor(None, file)
    d.resize(615, 500)
    d.show()
    app.processEvents()
    assert d.header.isChecked() and len(d.rows) == 2
    assert not d.source.crs().isValid()
    assert not d.target.isEnabled()
    assert d.check.text() == bi("先頭の測点を変換", "Preview first point")
    invalid(d)
    d.survey.click()
    assert [c.currentData() for c in d.columns] == [2, 1, 3]
    d.datum.setText("T.P.")
    invalid(d)
    crs(d.source, "EPSG:6678")
    choose(d.kind, "depth")
    choose(d.unit, "cm")
    invalid(d)
    d.reference.setText("nan")
    invalid(d)
    d.reference.setText("11")
    choose(d.kind, "negative_depth")
    invalid(d)
    choose(d.kind, "depth")
    d.date.setText("2027-02-29")
    invalid(d)
    d.date.setText("2026-12-02")
    preview(d)
    assert "9.5 m" in d.error.text()
    assert "140.834" in d.error.text() and "39.991" in d.error.text()
    d.gis.click()
    assert not d.confirmed.isChecked()
    assert [c.currentData() for c in d.columns] == [1, 2, 3]
    choose(d.z, 2)
    invalid(d)
    d.survey.click()
    choose(d.z, 3)
    preview(d)
    d.export.click()
    assert d.target.isEnabled()
    invalid(d)
    crs(d.target, "EPSG:3857")
    preview(d)
    assert "EPSG:3857" in d.error.text()
    crs(d.target, "EPSG:4326")
    preview(d)
    assert d.findChild(QScrollArea).verticalScrollBar().maximum() > 0
    assert d.geometry().height() <= 500
    assert d.error.height() >= d.error.heightForWidth(d.error.width())
    d.ok.click()
    assert d.result()
    assert d.mapping == dict(
        columns=[2, 1, 3], sheet="", delimiter="auto", header=True,
        source_crs="EPSG:6678", target_crs="EPSG:4326",
        kind="depth", unit="cm", reference_m=11.0,
        datum="T.P.", date="2026-12-02",
    )


def text(home):
    p = home / "area.xyz"
    p.write_text("140 40 -2.25\n140 40.1 -3.50\n")
    d = Editor(None, str(p), "Test")
    assert not d.header.isChecked() and len(d.rows) == 2
    crs(d.source, "EPSG:4326")
    d.gis.click()
    preview(d)
    assert "-2.25 m" in d.error.text()
    choose(d.delimiter, "comma")
    assert not d.confirmed.isChecked() and not d.ok.isEnabled()
    assert not d.rows and not d.table.rowCount()
    choose(d.delimiter, "whitespace")
    d.gis.click()
    choose(d.unit, "us-ft")
    preview(d)
    d.header.click()
    assert not d.confirmed.isEnabled() and not d.ok.isEnabled()
    d.header.click()
    d.gis.click()
    choose(d.kind, "negative_depth")
    d.reference.setText("0")
    choose(d.unit, "m")
    preview(d)
    d.datum.setText("Changed")
    preview(d)
    d.ok.click()
    assert d.mapping["date"] == "" and not d.mapping["header"]
    assert d.mapping["reference_m"] == 0
    assert d.mapping["target_crs"] == ""


def workbook(home):
    template = home / "template.xlsx"
    table = home / "grid.xlsx"
    write_water(template, [[46000, .5, 1, 2]])
    with ZipFile(template) as reader, ZipFile(table, "w") as writer:
        for n in reader.namelist():
            data = reader.read(n)
            if n == "xl/worksheets/sheet1.xml":
                data = (
                    '<worksheet xmlns="http://schemas.openxmlformats.org/'
                    'spreadsheetml/2006/main"><sheetData><row r="1">'
                    '<c r="A1"><v>140</v></c><c r="B1"><v>40</v></c>'
                    '<c r="C1"><v>4.5</v></c></row></sheetData></worksheet>'
                ).encode()
            writer.writestr(n, data)
    d = Editor(None, table, "Test")
    assert not d.header.isChecked() and d.sheet.currentData() == "Water"
    crs(d.source, "EPSG:4326")
    d.gis.click()
    preview(d)
    d.ok.click()
    assert d.mapping["sheet"] == "Water" and d.mapping["reference_m"] is None


if __name__ == "__main__":
    with test_dir() as directory:
        projected(Path(directory))
        text(Path(directory))
        workbook(Path(directory))
    print("PASS xyzui25")
