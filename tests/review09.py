"""Run against the extracted installer in an isolated QGIS session."""

from test_dirs import test_dir

from dataclasses import asdict
from io import BytesIO
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from warnings import catch_warnings, simplefilter
from zipfile import ZipFile, ZIP_DEFLATED

import numpy as np
from qgis.core import (
    Qgis,
    QgsApplication,
    QgsFeature,
    QgsGeometry,
    QgsProject,
)
from qgis.PyQt.QtWidgets import QMainWindow

from bathyassist_qgis import classFactory, workflow
from bathyassist_qgis.engine import (
    correction16,
    correction19,
    safe_xlsx,
    surface,
)


def reject(call, text=None):
    try:
        call()
    except ValueError as exc:
        if text:
            assert text in str(exc), str(exc)
    else:
        raise AssertionError("Unexpected acceptance")


def package(parts, duplicate=None):
    stream = BytesIO()
    with ZipFile(stream, "w", compression=ZIP_DEFLATED) as archive:
        for name, data in parts.items():
            archive.writestr(name, data)
        if duplicate:
            with catch_warnings():
                simplefilter("ignore", UserWarning)
                archive.writestr(duplicate, parts[duplicate])
    stream.seek(0)
    return stream


def water_checks(engine):
    parts = json.loads(
        Path("samples/water_level.json").read_text(encoding="utf8")
    )
    for encoding in ("utf-8", "utf-16"):
        doc = '<a xmlns="urn:test"><b>水&amp;位</b></a>'
        root = safe_xlsx._parse(doc.encode(encoding))
        assert root.find("s:b", {"s": "urn:test"}).text == "水&位"
        dtd = "<!DOCTYPE a><a/>".encode(encoding)
        reject(lambda: safe_xlsx._parse(dtd), "XML")
    read = engine.read_water_xlsx
    expected = read(package(parts))
    assert len(expected) == 8
    rels = "xl/_rels/workbook.xml.rels"
    sheet = "/xl/worksheets/sheet1.xml"
    assert sheet in parts[rels]
    relative = parts[rels].replace(sheet, "worksheets/sheet1.xml")
    assert read(package({**parts, rels: relative})) == expected
    for part in (
        "xl/workbook.xml",
        rels,
        "xl/sharedStrings.xml",
        "xl/styles.xml",
        sheet[1:],
    ):
        xml = parts[part]
        # A harmless DTD alone must be enough for rejection.
        start = xml.find("?>") + 2 if "<?xml" in xml else 0
        dtd = xml[:start] + "<!DOCTYPE example>" + xml[start:]
        reject(lambda: read(package({**parts, part: dtd})), "XML")
        reject(lambda: read(package({**parts, part: "<broken>"})), "XML")
        reject(lambda: read(package(parts, duplicate=part)), "XML")
    for uri in (
        "../sheet.xml",
        "/xl/worksheets/../sheet1.xml",
        "//other/sheet.xml",
        "https://example.invalid/tab.xml",
    ):
        changed = parts[rels].replace(sheet, uri)
        reject(lambda: read(package({**parts, rels: changed})), "XML")
    external = parts[rels].replace(
        'Target="' + sheet, 'TargetMode="External" Target="' + sheet
    )
    reject(lambda: read(package({**parts, rels: external})), "XML")
    for name, limit in (
        ("PART_LIMIT", 16),
        ("TOTAL_LIMIT", 512),
        ("MAX_PARTS", 2),
        ("NODE_LIMIT", 1),
        ("DEPTH_LIMIT", 1),
    ):
        with patch.object(safe_xlsx, name, limit):
            reject(lambda: read(package(parts)), "上限")
    for zone, field in (
        ("JST", "time_jst"),
        ("KST", "time_kst"),
        ("UTC+09:00 (KST)", "time_kst"),
    ):
        tz, label, col = engine.parse_timezone(zone)
        assert label == "UTC+09:00" and col == field
        assert [
            r["time_unix_ms"] for r in read(package(parts), tz, col)
        ] == [r["time_unix_ms"] for r in expected]
    paths = [Path(d, "same", "a.csv") for d in ("one", "two")]
    with patch("os.path.commonpath", side_effect=ValueError):
        labels = engine.build_display_source_names(paths)
    assert len(set(labels.values())) == 2
    assert all(s.endswith("]") for s in labels.values())
    print(engine.VERSION, "XLSX parts, limits, KST/JST and labels OK")


def grid_checks(root):
    opt = surface.Options()
    surveys = [
        SimpleNamespace(datum="test", sha256=k, mode="area")
        for k in ("A", "B")
    ]
    project = SimpleNamespace(
        surveys=surveys, origin=[10.0, -150.0], outer=[], holes=[]
    )
    xy = np.array([[0.0, 0.0], [1.0, 0.0], [0.0, 1.0], [1.0, 1.0]])
    mask = np.ones(4, dtype=bool)

    def bed(index, coords=xy, valid=mask, shape=(2, 2)):
        name = str(index) + ".npz"
        heights = np.full((1, 4), float(index))
        heights[0, ~valid] = np.nan
        np.savez(root / name, z=heights, xy=coords, mask=valid)
        area = dict(
            datum="test",
            reference_m=5.0,
            origin=project.origin,
            outer=[],
            holes=[],
            gis_crs="EPSG:4326",
            shape=shape,
            engine_version=surface.__version__,
            settings=asdict(opt),
            inputs=[dict(sha256=surveys[index].sha256, used_unique=4)],
        )
        return (
            root,
            dict(
                area=area,
                cache=name,
                files={name: workflow.sha(root / name)},
            ),
            0,
        )

    first = bed(0)

    def use(other):
        return workflow.reuse([first, other], None, opt, project, 5.0)

    np.testing.assert_equal(use(bed(1))["delta"], np.ones(4))
    for changes in (
        dict(shape=(1, 4)),
        dict(coords=xy + 0.01),
        dict(valid=np.array([True, False, True, True])),
    ):
        reject(lambda: use(bed(1, **changes)), "格子範囲・位置")
    print("Reuse preserved, different dimensions/positions/masks stopped")


def manual_check():
    iface = Mock()
    win = QMainWindow()
    iface.mainWindow.return_value = win
    plugin = classFactory(iface)
    plugin.run("manual")
    layer = iface.setActiveLayer.call_args.args[0]
    assert layer.isEditable()
    cfg = layer.editFormConfig()
    assert cfg.suppress() == Qgis.AttributeFormSuppression.On
    iface.actionAddFeature().trigger.assert_called_once()
    feature = QgsFeature(layer.fields())
    feature.setGeometry(QgsGeometry.fromWkt("LINESTRING(0 0,1 1)"))
    assert layer.addFeature(feature)
    assert layer.selectedFeatureCount() == 1
    layer.rollBack()
    QgsProject.instance().clear()
    win.close()
    print("Manual line editing and selection OK", Qgis.QGIS_VERSION)


if __name__ == "__main__":
    app = QgsApplication([], False)
    app.initQgis()
    try:
        for engine in (correction16, correction19):
            water_checks(engine)
        with test_dir() as tmp:
            grid_checks(Path(tmp))
        manual_check()
    finally:
        app.exitQgis()
