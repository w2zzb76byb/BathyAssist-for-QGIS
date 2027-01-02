"""Verify dev6 column mapping and mixed-format input in both QGIS locales."""

import csv
from pathlib import Path
from unittest.mock import Mock, patch
from zipfile import ZipFile

from qgis.core import QgsApplication
from qgis.PyQt.QtWidgets import (
    QComboBox, QDialog, QFileDialog, QMessageBox, QPushButton, QRadioButton,
)

from test_dirs import test_dir
from bathyassist_qgis import import_tools as io, mapping_ui as ui
from bathyassist_qgis import water_merge as wm, workflow as w


def reject(fn):
    try:
        fn()
    except ValueError:
        return
    raise AssertionError("Malformed input was accepted")


def convert(src, cfg):
    ext = ".csv" if cfg["type"] == "csv" else ".xlsx"
    path = src.with_name(src.name + ".normalized" + ext)
    io.normalize(src, path, cfg, zone, lambda: False)
    return path


def choose(source, raw, action):
    def enter(d):
        action(d)
        d.findChild(QPushButton, "confirmMapping").click()
        return d.result()

    with (
        patch.object(QDialog, "exec", enter),
        patch.object(
            QMessageBox, "question",
            return_value=QMessageBox.StandardButton.Yes,
        ),
        patch.object(ui.support, "warn") as warn,
    ):
        answer = ui.choose_mapping(None, source, raw, zone)
        assert not warn.called, warn.call_args
        assert answer["zone"] == zone
        return answer


def cm(d):
    size = d.findChildren(QComboBox)[1]
    assert size.currentIndex() == -1
    size.setCurrentIndex(size.findData(0.01))


def sounding_xlsx(source, dest):
    template = (
        '<worksheet xmlns="' + io.c.NS["s"] + '"><sheetData>'
        '<row r="1"><c r="A1" t="inlineStr"><is><t>lat</t></is></c>'
        '<c r="B1" t="inlineStr"><is><t>lon</t></is></c>'
        '<c r="C1" t="inlineStr"><is><t>depth</t></is></c>'
        '<c r="D1" t="inlineStr"><is><t>time</t></is></c></row>'
        '<row r="2"><c r="A2"><v>39</v></c><c r="B2"><v>140</v></c>'
        '<c r="C2"><v>3000</v></c><c r="D2"><v>46357.375</v></c></row>'
        '<row r="3"><c r="A3"><v>39</v></c><c r="B3"><v>140.01</v></c>'
        '<c r="C3"><v>3030</v></c><c r="D3"><v>46357.37847222222</v></c>'
        '</row></sheetData></worksheet>'
    )
    with ZipFile(source) as src, ZipFile(dest, "w") as out:
        for part in src.namelist():
            if part == "xl/worksheets/sheet1.xml":
                out.writestr(part, template)
            else:
                out.writestr(part, src.read(part))


def excel(d):
    fmt = d.findChild(QComboBox, "soundingTimeFormat")
    fmt.setCurrentIndex(fmt.findData("datetime"))
    next(r for r in d.findChildren(QRadioButton) if r.text() == "mm").click()


app = QgsApplication([], False)
app.initQgis()
zone = "+09:00"
with test_dir() as temp:
    root = Path(temp)
    a, b, c, d = (root / n for n in ("A.xlsx", "B.csv", "C.tsv", "D.txt"))
    io.write_water(a, [
        [46357, 9 / 24, 1, 11], [46357, 545 / 1440, 1.03, 11.03]
    ])
    b.write_bytes(
        "日付,時刻,水位(cm),水面標高(cm)\r\n"
        "2026/12/01,09:05,103,1103\r\n"
        "2026/12/01,09:10,106,1106\r\n".encode("cp932")
    )
    c.write_text(
        "dt\televation\n2026-12-01T00:10:00Z\t11.06\n"
        "2026-12-01T00:15:00Z\t11.09\n", encoding="utf-8-sig"
    )
    d.write_text(
        "date time level elevation\n2026-12-01 09:15 1.09 11.09\n"
        "2026-12-01 09:20 1.12 11.12\n", encoding="utf8"
    )
    b_spec = choose(b, False, cm)
    assert b_spec["columns"] == [0, 1, 2, 3]
    c_spec = choose(c, False, lambda d: None)
    assert c_spec["level_is_el"]
    d_spec = choose(d, False, lambda d: None)
    files = [a, convert(b, b_spec), convert(c, c_spec), convert(d, d_spec)]
    copy = root / "copy.xlsx"
    io.normalize(b, copy, b_spec, zone, lambda: False)
    assert files[1].read_bytes() == copy.read_bytes()
    water = wm.WaterSet(tuple((str(p), "Gauge A") for p in files), 300)
    merged = wm.load(water, zone)
    assert merged.audit["duplicate_rows"] == 3
    assert [o["water_level_el_m"] for o in merged.observations] == [
        11, 11.03, 11.06, 11.09, 11.12
    ]
    print("Mixed water Excel, CP932, tabs, spaces, ISO UTC and cm passed")

    xlsx = root / "Soundings.xlsx"
    sounding_xlsx(a, xlsx)
    raw_spec = choose(xlsx, True, excel)
    assert raw_spec["factor"] == 0.001
    raw_file = convert(xlsx, raw_spec)
    results = list(csv.reader(raw_file.read_text().splitlines()))
    assert [r[-1] for r in results if r] == [
        "1796083200000", "1796083500000",
    ]
    assert [float(r[2]) for r in results if r] == [3, 3.03]
    src = root / "Soundings.tsv"
    src.write_text(
        "lat\tlon\tdepth\ttime\n39\t140\t3\t1796083200\n"
        "39\t140.01\t3.03\t1796083500\n", encoding="utf8"
    )
    assert w.describe(convert(src, choose(src, True, lambda d: None)), True)[
        "total"
    ] == 2
    date_file = root / "Japanese.txt"
    date_file.write_text(
        "緯度,経度,水深（mm）,水温(℃),観測日時\n"
        "39,140,3000,16,2026-12-01 09:00:00.005\n"
        "39,140.1,3030,16,2026-12-01 09:05:00.005\n", encoding="cp932"
    )

    def units(d):
        assert not any(b.isChecked() for b in d.findChildren(QRadioButton))
        assert d.findChild(QComboBox, "soundingTimeFormat").currentData() == (
            "datetime"
        )
        excel(d)

    date_spec = choose(date_file, True, units)
    assert date_spec["columns"] == list(range(5))
    assert "1796083200005" in convert(date_file, date_spec).read_text()
    src = root / "Soundings.txt"
    src.write_text(
        "39;140;300;2026-12-01;09:00:00.125\n"
        "39;140.01;303;2026-12-01;09:05:00\n", encoding="utf8"
    )
    split = dict(
        type="csv", start=1, columns=[0, 1, 2, None, 4],
        unit="split", date_column=3, factor=0.01,
    )
    assert "1796083200125" in convert(src, split).read_text()
    reject(lambda: io.sounding(
        ["39", "140", "300", "2026-12-01", "09:00:00"],
        dict(split, date_column=0), io.c.parse_timezone(zone)[0],
    ))
    reject(lambda: io.normalize(
        src, root / "cancel.csv", split, zone, lambda: True
    ))
    bad = root / "broken.csv"
    bad.write_text("2026-12-01,09:00,100,1100\n"
                   "2026-12-01,09:00,100,1100\n", encoding="utf8")
    reject(lambda: convert(bad, dict(b_spec, start=1, end=2)))
    bad.write_text("date,time,level\x00", encoding="utf8")
    reject(lambda: io.csv_source(bad))
    print("XLSX, TXT, TSV, time, units and invalid inputs passed")

    # In 01 any ambiguous suffix can switch to the other role in-place.
    plugin = Mock()
    plugin.iface.mainWindow.return_value = None
    visited = []

    def toggle(dialog):
        visited.append(dialog.windowTitle())
        if len(visited) == 1:
            assert dialog.findChild(QComboBox, "soundingTimeFormat")
            dialog.findChild(QPushButton, "switchInputType").click()
        else:
            assert not dialog.findChild(QComboBox, "soundingTimeFormat")
            dialog.reject()
        return dialog.result()

    with (
        patch.object(QDialog, "exec", toggle),
        patch.object(
            QFileDialog, "getOpenFileName", return_value=(str(b), "")
        ),
    ):
        ui.dialog(plugin)
    assert len(visited) == 2 and not plugin.start.called

    parent, audit = w.run(
        root, "correct", [raw_file], water=water, zone=zone, datum="Gauge A",
        correction=dict(version=1),
    )
    with (parent / audit["surveys"][0]["csv"]).open(encoding="utf-8-sig") as f:
        beds = [
            float(row["bed_el_m_provisional"]) for row in csv.DictReader(f)
        ]
    assert beds == [8.0, 8.0]
    print("01 switch and cancel, mixed-input correction passed")
app.exitQgis()
