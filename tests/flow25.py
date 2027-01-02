"""Drive 01, 03, 04 with mapped coordinates and no observation timestamps."""
import csv
from pathlib import Path
from unittest.mock import Mock, patch
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from qgis.PyQt.QtWidgets import (
    QCheckBox, QDialog, QFileDialog, QLineEdit, QMainWindow, QMessageBox,
    QPushButton,
)

from test_dirs import test_dir
from testflow import app, w, layer_tools, pr
from bathyassist_qgis import forms, support, xyz_import as xyz
from bathyassist_qgis.xyz_ui import Editor
from bathyassist_qgis.i18n import tr
from xyzui25 import choose, crs, preview


def samples(root):
    files = []
    for i in (0, 1):
        file = root / f"現地 {i}.csv"
        with file.open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["ID", "X", "Y", "Z"])
            for a in range(9):
                for b in range(10):
                    writer.writerow([a * 10 + b, a - 4, b - 4, 20 + 2 * i])
        files.append(file)
    return files


def run(home, mode, sources, swap=False):
    win = QMainWindow()
    plugin = Mock()
    plugin.iface.mainWindow.return_value = win
    plugin.zoom = False
    plugin.directory = str(home)

    def enter(d):
        if isinstance(d, Editor):
            d.survey.click()
            crs(d.source, "EPSG:6678")
            d.export.click()
            crs(d.target, "EPSG:32654")
            choose(d.unit, "cm")
            d.datum.setText("LOCAL")
            d.date.setText(f"2026-12-0{sources.index(d.path)+1}")
            preview(d)
            d.apply()
            return d.result()
        for i in range(len(sources)):
            d.findChild(QPushButton, f"xyzButton{i}").click()
        if swap:
            next(b for b in d.findChildren(QPushButton)
                 if b.text() == tr("比較元 ⇄ 比較先")).click()
        if mode != "import":
            d.findChild(QCheckBox, "storageEnable").setChecked(True)
            for k, text in [("Low", "0.1"), ("High", "0.8"),
                            ("Step", "0.2"), ("Target", "0.45")]:
                d.findChild(QLineEdit, "storage" + k).setText(text)
        next(b for b in d.findChildren(QPushButton)
             if b.text() == tr("入力概要を確認 → 実行")).click()
        return 1

    with (
        patch.object(QDialog, "exec", enter),
        patch.object(QFileDialog, "getOpenFileName",
                     side_effect=[(str(p), "") for p in sources]),
        patch.object(forms, "ask", return_value=True) as confirm,
        patch.object(support, "warn") as errors,
        patch.object(QMessageBox, "warning") as warning,
    ):
        forms.process(plugin, mode)
        assert not errors.called, errors.call_args
        assert not warning.called, warning.call_args
        assert confirm.called and "EPSG:6678" in confirm.call_args.args[2]
        plugin.start.assert_called_once()
        task = Mock()
        task.isCanceled.return_value = False
        with ThreadPoolExecutor(1) as pool:
            output, m = pool.submit(plugin.start.call_args.args[0],
                                    task).result()
    win.close()
    app.processEvents()
    assert m["method"] == "area" and m["datum"] == "LOCAL"
    assert "converted.csv" in forms.report(m)
    assert "water_method" not in m
    for j, s in enumerate(m["surveys"]):
        index = 1 - j if swap else j
        assert s["date"] == f"2026-12-0{index+1}"
        assert not s["refs"] and not s["local"] and s["usable"] == 90
        assert s["xyz_import"]["source_sha256"] == w.sha(sources[index])
        assert s["xyz_import"]["analysis"]["source_crs"] == "EPSG:6678"
        assert s["xyz_import"]["export"]["target_crs"] == "EPSG:32654"
        converted = w.resolve(output, m, f"xyz_{j+1}/converted.csv")
        with converted.open(encoding="utf-8-sig") as f:
            rows = list(csv.DictReader(f))
        assert rows[0]["source_row"] == "2"
        assert rows[1]["source_x_east"] == "-3.0"
        assert rows[1]["source_y_north"] == "-4.0"
        assert abs(float(rows[1]["bed_el_m"]) - (.2 + index * .02)) < 1e-9
        assert w.describe(w.resolve(output, m, s["csv"]))["date"] == s["date"]
    layers = layer_tools.attach(output, m)
    points = [x for x in layers if layer_tools.role(x) == "point"]
    assert len(points) == len(sources)
    for layer in points:
        feature = next(f for f in layer.getFeatures() if f["source_row"] == 47)
        pt = feature.geometry().asPoint()
        assert pt.x() > 140 + 50/60 and abs(pt.y() - 40) < 1e-7
    if mode != "import":
        a = m["area"]
        assert a["reference_m"] is None
        s = a["storage"]
        assert s["target_m"] == .45
        for key, data in zip("AB", s["series"]):
            v = .22 if ((key == "A") == swap) else .2
            np.testing.assert_allclose(data["target_m3"],
                                       data["target_m2"] * (.45 - v))
    pr.clear()
    print(mode, "PASS converted points, bed and storage", swap)


def fails(f):
    try:
        f()
    except ValueError:
        return
    raise AssertionError("Unexpected acceptance")


def direct(root, files):
    mapping = dict(source_crs="EPSG:6678", columns=[2, 1, 3],
                   datum="LOCAL", kind="depth", unit="cm", reference_m=2.)
    a, b = mapping, dict(mapping, reference_m=2.2)
    opt = w.sf.Options(h=.5)
    out, m = w.run(root, "area", files, datum="LOCAL", opt=opt,
                   xyz_mappings=[a, b])
    assert m["area"]["reference_m"] is None
    paths = [w.resolve(out, m, s["csv"]) for s in m["surveys"]]
    links = [(out, m, i) for i in (0, 1)]
    _, saved = w.run(root, "area", paths, datum="LOCAL", opt=opt,
                     origin=m["area"]["origin"], beds=links)
    assert saved["area"]["reused"]
    assert saved["area"]["range"] == m["area"]["range"]
    fails(lambda: w.run(root, "single", paths[:1], datum="other", opt=opt))
    initial = set(root.iterdir())

    def invalid(*ms, **kw):
        fails(lambda: w.run(root, "import", files[:len(ms)], datum="LOCAL",
                            xyz_mappings=list(ms), **kw))
        assert set(root.iterdir()) == initial

    invalid(a, dict(b, datum="UNRELATED"))
    invalid(dict(a, kind="negative_depth"))
    invalid(dict(a, reference_m=None))
    invalid(dict(a, source_crs="EPSG:4979"))
    invalid(dict(a, unit="inch"))
    invalid(dict(a, date="2026-02-29"))
    invalid(a, expected=["wrong"])
    invalid(a, xyz_expected=[{}])
    invalid(a, cancel=lambda: True)
    for unit, factor in (("ft", .3048), ("us-ft", 1200/3937),
                         ("mm", .001), ("m", 1)):
        single = dict(a, unit=unit, kind="elevation", reference_m=None)
        s = xyz.preview(files[0], single, "+00:00", None, w.sha(files[0]))
        assert s["xyz_import"]["bed_range_m"] == [20*factor, 20*factor]
    print("Datum, depth, provenance, cancellation and reuse PASS")


if __name__ == "__main__":
    with test_dir() as tmp:
        root = Path(tmp)
        files = samples(root)
        before = [w.sha(p) for p in files]
        run(root, "import", files[:1])
        run(root, "single", files[:1])
        run(root, "area", files)
        run(root, "area", files, True)
        direct(root, files)
        assert before == [w.sha(p) for p in files]
