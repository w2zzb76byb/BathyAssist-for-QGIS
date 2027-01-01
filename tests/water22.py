"""Exercise the packaged correction workflow in both QGIS locales."""
import csv
from datetime import datetime
import itertools
from pathlib import Path
from unittest.mock import Mock, patch
from zipfile import ZipFile

from test_dirs import test_dir
from testflow import app, raw, sf, w
from qgis.PyQt.QtWidgets import (
    QDialog, QFileDialog, QLineEdit, QMainWindow, QMessageBox, QPushButton,
)
from bathyassist_qgis import forms, water_merge as wm, water_ui
from bathyassist_qgis.i18n import bi, tr
from bathyassist_qgis.import_tools import write_water

BASE = 1796083200000
DAY = (datetime(2026, 12, 1) - w.c.EXCEL_EPOCH).days
ZONE = "+09:00"
DATUM = "Gauge A"


def book(root, name, steps, el=False, shift=0, zero=10, relative=False):
    path = root / (name + ".xlsx")
    records = []
    for t in steps:
        level = 1 + t / 10000 + shift
        row = [DAY, (32400 + t) / 86400]
        if el:
            row.append(level + zero)
        else:
            row.append(level)
            if not relative:
                row.append(level + zero)
        records.append(row)
    write_water(path, records, el)
    return path


def pack(*paths, maximum=300):
    return wm.WaterSet(tuple((str(p), DATUM) for p in paths), maximum)


def rejected(fn, cls=ValueError):
    try:
        fn()
    except cls as exc:
        return exc
    raise AssertionError("invalid input accepted")


def read(path):
    with path.open(encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def run(root, books, version=1, surveys=raw, mode="correct", **kw):
    params = dict(
        water=books, zone=ZONE, datum=DATUM, correction=dict(version=version)
    )
    if mode == "batch":
        params.update(opt=sf.Options(h=1, edge=5, radius=2))
    return w.run(root, mode, surveys, **params, **kw)


def data(result):
    folder, record = result
    return [(folder / r["csv"]).read_bytes() for r in record["surveys"]]


def streams(root):
    a = book(root, "上流", [0, 300, 600])
    b = book(root, "B", [600, 900, 1200], el=True)
    c = book(root, "C", [1200, 1500, 1800])
    return a, b, c


def cases(root, parts):
    a, b, c = parts
    whole = book(root, "whole", range(0, 1801, 300))
    old = w.water_info(whole, ZONE)
    assert old["rows"] == 7 and "sources" not in old
    assert run(root, None, surveys=raw[:1])[1]["water"] is None
    rejected(lambda: run(root, None, mode="batch"))
    spec = pack(a, b, c)
    info = w.water_info(spec, ZONE)
    assert info["rows"] == 7 and info["duplicate_rows"] == 2
    assert info["bounds"] == [BASE, BASE + 1800000]
    assert sum(item["accepted"] for item in info["sources"]) == 7
    for order in itertools.permutations(parts):
        assert w.water_info(pack(*order), ZONE) == info
    rejected(lambda: wm.load(spec, ZONE, lambda: True))
    for maximum in [0, -1, float("nan"), float("inf")]:
        rejected(lambda: w.water_info(pack(a, b, maximum=maximum), ZONE))
    for name in ["", "unknown", "不明", "Other"]:
        bad = wm.WaterSet(((str(a), DATUM), (str(c), name)), 300)
        rejected(lambda: w.water_info(bad, ZONE), wm.Conflict)
    rejected(lambda: w.run(root, "correct", raw, water=spec, datum="B"))
    rejected(lambda: run(root, spec, version=0))
    bad = book(root, "shift", [600, 900], shift=0.00001)
    swapped = book(root, "zero", [1500, 1800], zero=9)
    local = book(root, "local", [600, 900], relative=True)
    right = book(root, "local2", [0, 300], relative=True)
    relative = pack(right, local)
    rel_dir, rel_log = run(root, relative, surveys=raw[:1])
    assert not rel_log["water"]["elevation"]
    rel_rows = read(rel_dir / rel_log["surveys"][0]["csv"])
    assert all(r["depth_ref_m"] for r in rel_rows)
    assert not any(r["bed_el_m_provisional"] for r in rel_rows)
    before = set(root.iterdir())
    for other in [bad, swapped, local]:
        err = rejected(lambda: run(root, pack(a, other)), wm.Conflict)
        assert err.audit["status"] == "rejected"
        assert err.audit["conflict"] and err.audit["sources"]
        if other == bad:
            assert len(err.audit["conflicting_rows"]) == 2
    assert set(root.iterdir()) == before
    odd = book(root, "odd", [0, 300, 300, 600])
    rejected(lambda: w.water_info(odd, ZONE))
    assert w.water_info(pack(odd, b), ZONE)["duplicate_rows"] == 2
    one = book(root, "one", [0])
    mid = book(root, "mid", [300])
    end = book(root, "end", [600])
    assert w.water_info(pack(end, mid, one), ZONE)["rows"] == 3
    books = [book(root, f"n{i}", [300 * i]) for i in range(100)]
    many = pack(*reversed(books))
    spread = w.water_info(many, ZONE)
    assert spread["rows"] == 100 and not spread["gaps"]
    assert spread["duplicate_rows"] == 0
    big = book(root, "whole100", [300 * i for i in range(100)])
    run_many = run(root, many)
    assert data(run_many) == data(run(root, big))
    small = run(root, whole)
    for i in range(2):
        left, right = [
            read(d / m["surveys"][i]["csv"]) for d, m in [run_many, small]
        ]
        for n, (u, v) in enumerate(zip(left, right, strict=True)):
            if u != v:
                # The old end time is now an interior observation.
                assert (i, n) == (1, 120)
                assert {k for k in u if u[k] != v[k]} == {
                    "lower_water_time_jst", "upper_water_time_jst",
                }
    print("verified 100 water files")
    rejected(lambda: w.water_info(pack(one, one), ZONE))
    # Textual UTC, numeric local date/time and subsecond readings.
    ms = book(root, "ms", [0.125, 0.25])
    text = book(root, "text", [0.125, 0.25], el=True)
    with ZipFile(text) as z:
        contents = {n: z.read(n) for n in z.namelist()}
    import re
    k = "xl/worksheets/sheet1.xml"
    for i, stamp in enumerate(
        ["2026-12-01T00:00:00.125Z", "2026/12/01 09:00:00.250"], 2
    ):
        contents[k] = re.sub(
            fr'<c r="C{i}" [^>]+><v>[^<]+</v></c>'.encode(),
            (f'<c r="C{i}" t="inlineStr"><is><t>{stamp}</t></is></c>'
             ).encode(), contents[k],
        )
    with ZipFile(text, "w") as z:
        for n, payload in contents.items():
            z.writestr(n, payload)
    assert w.water_info(pack(ms, text), ZONE)["bounds"] == [
        BASE + 125, BASE + 250
    ]
    assert w.water_info(pack(ms, text), ZONE)["duplicate_rows"] == 2
    # 2 survey files, one continuous workbook vs three, both methods.
    for method in (1, 2):
        merged = run(root, spec, method)
        assert data(merged) == data(run(root, whole, method))
        folder, record = merged
        assert record["water"] == w.read(folder / "water_merge.json")
        assert record == w.manifest(folder / "manifest.json")
        tables = list(folder.rglob("water_level_observations.csv"))
        assert tables and all(len(read(t)) == 7 for t in tables)
        assert read(tables[0])[0]["water_source_id"]
        print("equivalent", method, len(data(merged)))
    batch = run(root, spec, mode="batch")
    assert data(batch) == data(run(root, whole, mode="batch"))
    assert (batch[0] / batch[1]["grid"]).exists()
    expected = [w.sha(p) for p in raw] + [info["sha256"]]
    run(root, pack(c, b, a), expected=expected)
    rejected(lambda: run(root, pack(*parts, maximum=100), expected=expected))
    a.write_bytes(a.read_bytes() + b" ")
    rejected(lambda: run(root, spec, expected=expected))


def gaps(root):
    a = book(root, "left", [-300, 0])
    b = book(root, "right", [600, 900])
    spec = pack(a, b)
    info = w.water_info(spec, ZONE)
    assert info["gaps"] == [[BASE, BASE + 600000]]
    assert w.describe(raw[0], True, water=info)["gap_rows"] == 119
    for method in (1, 2):
        folder, m = run(root, spec, method, raw[:1])
        series = read(folder / m["surveys"][0]["csv"])
        assert len(series) == 121
        assert series[0]["water_coverage"] == "in_range"
        assert series[-1]["water_coverage"] == "in_range"
        assert all(
            r["water_coverage"] == "gap" and not r["depth_ref_m"]
            and not r["bed_el_m_provisional"] for r in series[1:-1]
        )
        log = w.read(next(folder.rglob("processing_summary.json")))
        assert log["water_gap_rows"] == 119
        assert log["outside_water_range"] == 0
        print("excluded", method, log["water_gap_rows"])
    # Survey start lies in a gap. Pick the first supported reading.
    short = book(root, "early", [-600, -300])
    covered = book(root, "later", [300, 600])
    f, m = run(root, pack(short, covered), surveys=raw[:1])
    series = read(f / m["surveys"][0]["csv"])
    assert series[0]["water_coverage"] == "gap"
    assert abs(float(series[60]["reference_el_m"]) - 11.03) < 1e-9
    rejected(lambda: run(root, pack(short, b), surveys=raw[1:]))
    far = book(root, "far", [900, 1200])
    rejected(lambda: run(root, pack(short, far), surveys=raw[:1]))
    f, m = run(root, pack(a, b, maximum=600), surveys=raw[:1])
    assert m["surveys"][0]["success"] == 121


def gui(root, parts):
    dialog = water_ui.Editor(None, None, DATUM, "")
    dialog.add(str(parts[0]), DATUM)
    dialog.add(str(parts[1]))
    dialog.seconds.setText("300")
    dialog.apply()
    assert dialog.error.text()
    dialog.fill()
    dialog.apply()
    assert dialog.error.text()
    dialog.confirmed.setChecked(True)
    dialog.grid.item(1, 1).setText("B")
    assert not dialog.confirmed.isChecked()
    dialog.grid.selectRow(1)
    dialog.remove()
    assert len(dialog.paths) == 1
    dialog.close()
    plugin = Mock()
    win = QMainWindow()
    plugin.iface.mainWindow.return_value = win
    plugin.directory = str(root)
    plugin.zoom = False
    calls = []

    def enter(d):
        if isinstance(d, water_ui.Editor):
            d.browse()
            d.grid.item(0, 1).setText(DATUM)
            d.fill()
            d.seconds.setText("300")
            d.confirmed.setChecked(True)
            d.apply()
            calls.append(d.result_set)
            return d.result()
        first = d.findChildren(QLineEdit)[0]
        first.setText(str(raw[0].resolve()))
        button = d.findChild(QPushButton, "waterMultiple")
        assert button.text() == bi("複数…", "Multiple…")
        button.click()
        entry = d.findChild(QLineEdit, "waterFile")
        assert entry.isReadOnly()
        assert d.findChild(QLineEdit, "waterDatum").text() == DATUM
        next(
            btn for btn in d.findChildren(QPushButton)
            if btn.text() == tr("入力概要を確認 → 実行")
        ).click()
        entry.setText(str(parts[2]))
        assert not entry.isReadOnly()
        assert not d.findChild(QLineEdit, "waterDatum").text()
        return 1

    with (
        patch.object(QDialog, "exec", enter),
        patch.object(QFileDialog, "getOpenFileNames",
                     return_value=([str(p) for p in parts], "")),
        patch.object(forms, "ask", return_value=False) as ask,
        patch.object(QMessageBox, "warning") as warning,
    ):
        forms.process(plugin, "correct")
        assert not warning.called, warning.call_args
        assert calls == [pack(*parts)]
        assert ask.called and DATUM in ask.call_args.args[2]
        assert "#3" in ask.call_args.args[2]
        plugin.start.assert_not_called()
        ask.return_value = True
        forms.process(plugin, "correct")
        assert not warning.called, warning.call_args
        plugin.start.assert_called_once()
        task = Mock()
        task.isCanceled.return_value = False
        directory, receipt = plugin.start.call_args.args[0](task)
        assert receipt["water"]["rows"] == 7
        assert (directory / "water_merge.json").is_file()
    win.close()
    app.processEvents()


if __name__ == "__main__":
    with test_dir() as directory:
        home = Path(directory) / "水位 照合"
        home.mkdir()
        files = streams(home)
        gui(home, files)
        cases(home, files)
        gaps(home)
        print("PASS multi-water and legacy checks")
