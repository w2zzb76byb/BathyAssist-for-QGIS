"""Run with QGIS Python, from the folder containing demo \
and bathyassist_qgis."""

from test_dirs import test_dir

import os
import sys
import json
import csv
import time
import platform
from pathlib import Path
from unittest.mock import Mock, patch


# Keep the QGIS application alive until Qt has released its widgets.
if __name__ == "__main__":
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from qgis.core import (
        Qgis,
        QgsApplication,
        QgsCoordinateReferenceSystem,
        QgsCoordinateTransform,
        QgsFeature,
        QgsLayoutItemMap,
        QgsProject,
    )
    from qgis.PyQt.QtCore import QT_VERSION_STR
    from qgis.PyQt.QtWidgets import (
        QMainWindow,
        QDialog,
        QMessageBox,
        QLineEdit,
    )
    from osgeo import ogr, gdal, osr
    import numpy as np
    import scipy

    app = QgsApplication([], False)
    app.initQgis()
    print(
        Qgis.QGIS_VERSION,
        platform.system(),
        sys.version.split()[0],
        QT_VERSION_STR,
        gdal.VersionInfo(),
        osr.GetPROJVersionMajor(),
        osr.GetPROJVersionMinor(),
        np.__version__,
        scipy.__version__,
    )
    import bathyassist_qgis as plugin
    from bathyassist_qgis import lines, analysis as a, presentation
    from bathyassist_qgis.engine import core, surface as sf
    from bathyassist_qgis.engine.correction16 import interpolate

    demo = Path("demo").absolute()
    paths = [demo / ("area_" + s + ".csv") for s in ("before", "after")]
    opt = sf.Options(
        **json.loads((demo / "demo_conditions.json").read_text())[
            "area_options"
        ]
    )
    origin = [10.0, -150.0]

    def check():
        with test_dir() as temp:
            dest = Path(temp)
            project = QgsProject.instance()
            window = QMainWindow()
            iface = Mock()
            iface.mainWindow.return_value = window
            for i in range(2):
                p = plugin.classFactory(iface)
                p.initGui()
                with patch.object(QDialog, "exec", return_value=0):
                    for mode in ("area", "correct", "single", "batch"):
                        p.run(mode)
                p.unload()
            print("Q01 classFactory/menu/dialog init/unload x2 OK")
            p = plugin.classFactory(iface)
            p.initGui()
            from bathyassist_qgis.about import AboutDialog

            def check_about(dialog):
                assert "Ryuna Abe" in dialog.details.text()
                return 0

            with patch.object(AboutDialog, "exec", check_about):
                p.run("about")
            from qgis.PyQt.QtWidgets import QPushButton

            def accept(dialog):
                if "0.22.0-dev3" in dialog.windowTitle():
                    inputs = dialog.findChildren(QLineEdit)
                    for widget, v in zip(inputs, [*paths, dest]):
                        widget.setText(str(v))
                    next(
                        b
                        for b in dialog.findChildren(QPushButton)
                        if "入力概要" in b.text()
                    ).click()
                return 1

            with (
                patch.object(QDialog, "exec", accept),
                patch.object(QMessageBox, "information"),
                patch.object(QMessageBox, "warning") as warnings,
            ):
                p.run("area")
                start = time.time()
                while p.job and time.time() - start < 60:
                    app.processEvents()
                    time.sleep(0.01)
                assert not p.job and not warnings.called, warnings.call_args
                assert (
                    not iface.openLayoutDesigner.called
                    and len(project.mapLayers()) == 8
                )
                p.run("four")
                app.processEvents()
                app.processEvents()
                assert iface.openLayoutDesigner.call_count == 1
                with patch(
                    "bathyassist_qgis.plugin.QFileDialog.getExistingDirectory",
                    return_value=str(dest),
                ):
                    before_layers = set(project.mapLayers())
                    p.run("demo")
                    start = time.time()
                    while p.job and time.time() - start < 60:
                        app.processEvents()
                        time.sleep(0.01)
                    assert (
                        not p.job
                        and not warnings.called
                        and iface.openLayoutDesigner.call_count == 1
                    ), warnings.call_args
                    assert (
                        len(set(project.mapLayers()) - before_layers) == 10
                    )
                    print("demo: ten layers before deferred figures")
                    p.run("four")
                    app.processEvents()
                    app.processEvents()
                    assert iface.openLayoutDesigner.call_count == 2
            print("Q24 Qt dialog + task + layout callback OK")
            p.unload()
            project.clear()
            folder, meta = a.execute(
                dest,
                "area",
                paths,
                opt=opt,
                origin=origin,
                datum="SYNTHETIC_DATUM",
            )
            expected = next(
                csv.DictReader(
                    (demo / "expected_summary.csv").open(
                        encoding="utf-8-sig"
                    )
                )
            )
            if sys.platform == "win32":
                expected = json.loads(Path("windows020.json").read_bytes())[
                    "demo"
                ]["summary"]
            for k in ("common_m2", "deposit_m3", "erosion_m3", "net_m3"):
                d = abs(meta["selected_summary"][k] - float(expected[k]))
                print(k, meta["selected_summary"][k], "difference", d)
                assert d < 1e-9
            layers, layout = presentation.render(folder, meta)
            maps = [
                m for m in layout.items() if isinstance(m, QgsLayoutItemMap)
            ]
            assert (
                len(maps) == 4
                and len(set(round(m.scale(), 7) for m in maps)) == 1
            )
            print("Q14 scales", [m.scale() for m in maps])
            ds = ogr.Open(str(folder / "area/grid.gpkg"))
            layer = ds.GetLayer()
            assert layer.GetSpatialRef().GetAuthorityCode(None) == "4326"
            grid = list(
                csv.DictReader(
                    (folder / "area/grid.csv").open(encoding="utf-8-sig")
                )
            )
            assert len(grid) == layer.GetFeatureCount()
            errors = []
            for f in layer:
                r = grid[f["id"]]
                assert int(r["support"]) == f["support"]
                for key in ["before_m", "after_m", "delta_m"]:
                    assert f[key] == (float(r[key]) if r[key] else None)
                ring = f.GetGeometryRef().GetGeometryRef(0)
                ll = np.array(ring.GetPoints())[:4, :2][:, ::-1]
                xy = core.to_xy(ll, origin)
                target = (
                    np.array([float(r["east_m"]), float(r["north_m"])])
                    + np.array([[-1, -1], [1, -1], [1, 1], [-1, 1]]) * 0.25
                )
                errors.append(np.linalg.norm(xy - target, axis=1).max())
            print(
                "Q10-13", len(grid), "cells max corner error m", max(errors)
            )
            assert max(errors) < 0.005
            ds = layer = None
            xy = np.array(
                [(x, y) for x in range(11) for y in range(11)], float
            )
            for delta in (0.2, -0.2, 0):
                data = [(xy, np.full((len(xy), 6), v)) for v in (0, delta)]
                q, shape, z, *_ = sf.grid(data, sf.Options(), [], [])
                assert (
                    abs(
                        sf.integrate(z[1] - z[0], 0.25, 0)["net_m3"]
                        - 100 * delta
                    )
                    < 1e-9
                )
            v = sf.integrate(np.array([-0.05, 0.05, 0.2, -0.1]), 1, 0.05)
            assert v["deposit_m3"] == 0.2 and v["erosion_m3"] == 0.1
            assert sf.integrate(np.array([np.nan]), 1, 0)["net_m3"] is None
            print("Q04-06 +/-20, zero, mixed and threshold OK")
            for i in (-1, 0, 150000, 300000, 300001):
                assert interpolate(i, [0, 300000], [10, 12])[0] == {
                    0: 10,
                    150000: 11,
                    300000: 12,
                }.get(i)
            print("Q16 endpoints/mid/outside OK")
            b = lines.detect(demo / "line_survey_synthetic.csv")
            layer = lines.display(b)
            assert layer.featureCount() == 3
            for sec, y in zip(b[2], [17, 10, 3]):
                ends = core.to_xy(
                    sf.geographic(np.array([sec.a, sec.b]), b[1]), origin
                )
                ends = ends[np.argsort(ends[:, 0])]
                print(
                    sec.id,
                    "max endpoint error",
                    np.linalg.norm(ends - [[2, y], [38, y]], axis=1).max(),
                    "angle deg",
                    np.degrees(np.arctan2(*(ends[1] - ends[0])[::-1])),
                )
            for epsg in (3857, 32606):
                crs = QgsCoordinateReferenceSystem("EPSG:" + str(epsg))
                project.setCrs(crs)
                trans = QgsCoordinateTransform(layer.crs(), crs, project)
                points = list(
                    next(
                        layer
                        for layer in project.mapLayers().values()
                        if " 測点 " in layer.name()
                    ).getFeatures()
                )
                coords = [
                    trans.transform(f.geometry().asPoint()) for f in points
                ]
                error = max(
                    min(trans.transform(v).distance(t) for t in coords)
                    for f in layer.getFeatures()
                    for v in f.geometry().asPolyline()
                )
                print("Q32 endpoint to point", epsg, error, "map units")
                assert error < 0.005
            f = QgsFeature(next(layer.getFeatures()))
            f["uid"] = "extra"
            assert layer.addFeature(f) and layer.featureCount() == 4
            layer.undoStack().undo()
            imported = lines.import_candidates(layer)
            assert imported.featureCount() == 3
            project.removeMapLayer(imported.id())
            layer.selectAll()
            lines.reverse(layer)
            stack = layer.undoStack()
            stack.undo()
            stack.redo()
            f = next(layer.getFeatures())
            g = f.geometry()
            g.translate(0.000001, 0)
            layer.changeGeometry(f.id(), g)
            stack.undo()
            layer.moveVertex(
                g.asPolyline()[0].x(), g.asPolyline()[0].y(), f.id(), 0
            )
            stack.undo()
            layer.deleteFeature(f.id())
            assert layer.featureCount() == 2
            stack.undo()
            layer.selectAll()
            layer.selectAll()
            frozen = lines.freeze(layer, dest)
            expected = lines.confirmed(frozen)
            assert len(expected) == 3
            path = frozen.source()
            frozen_id = frozen.id()
            project.removeMapLayer(layer.id())
            for obj in list(project.mapLayers().values()):
                if obj.providerType() == "memory":
                    project.removeMapLayer(obj.id())
            assert project.write(str(dest / "verify.qgz"))
            project.clear()
            assert project.read(str(dest / "verify.qgz"))
            assert len(project.layoutManager().layouts()) == 1
            reopened = project.mapLayer(frozen_id)
            assert reopened is not None and reopened.isValid()
            assert Path(reopened.source().split("|")[0]).samefile(
                path.split("|")[0]
            )
            assert lines.confirmed(reopened) == expected
            assert all(v.isValid() for v in project.mapLayers().values())
            prof, m = a.execute(
                dest,
                "profile",
                paths,
                opt=opt,
                origin=origin,
                profiles=expected,
            )
            presentation.profile_charts(prof / "area", m)
            assert len(list((prof / "area").glob("profile_*.png"))) == 3
            assert (prof / "area/sections.csv").stat().st_size > 2000
            assert (prof / "area/grid.csv").read_bytes() == (
                folder / "area/grid.csv"
            ).read_bytes()
            print(
                "Q31-34 line edit, GPKG, project "
                "reopen, profiles and area invariance OK"
            )
            project.clear()
            for bad in (
                dict(paths=paths, cancel=lambda: True),
                dict(paths=paths[:1] * 2),
                dict(paths=paths, origin=[0, 0]),
            ):
                before = set(dest.iterdir())
                try:
                    a.execute(dest, "area", opt=opt, **bad)
                except ValueError:
                    pass
                else:
                    raise AssertionError()
                assert before == set(dest.iterdir())
            print("Q09/22 duplicate, extent, cancellation OK")

    check()

    QgsProject.instance().clear()
    app.exitQgis()
