"""QGIS locale fallback, bilingual outputs, selected \
polygon rendering and legacy input."""

import sys
from test_dirs import test_dir

import tempfile
import re
import ast
import json
import os
import shutil
from pathlib import Path
from unittest.mock import Mock, patch
from qgis.core import (
    QgsApplication,
    QgsProject,
    QgsVectorLayer,
    QgsFeature,
    QgsGeometry,
    QgsRectangle,
    QgsMapSettings,
    QgsMapRendererSequentialJob,
    QgsLayoutItemLabel,
)
from qgis.PyQt.QtCore import QSize
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtWidgets import (
    QDialog,
    QMainWindow,
    QAbstractButton,
    QComboBox,
    QLabel,
    QTabWidget,
    QLineEdit,
    QGroupBox,
)
from qgis.gui import QgsMapCanvas


# Keep the QGIS application alive until Qt has released its widgets.
if __name__ == "__main__":
    profile = tempfile.TemporaryDirectory()
    app = QgsApplication([], False, profile.name)
    app.initQgis()
    app.setTranslation("fr")
    from bathyassist_qgis import i18n, classFactory

    assert all(
        i18n.language(c) == "ja"
        for c in ("ja_JP", "ja", "ja-JP", "JA_jp.UTF-8")
    )
    assert all(
        i18n.language(c) == "en"
        for c in ("en_US", "de", "fr_CA", "und", "zh_CN", "C", "")
    )
    with patch.object(i18n, "LANGUAGE", "ja"):
        assert i18n.tr("比較元") == "比較元"
    assert i18n.LANGUAGE == "en"
    for code, expected in [
        ("ja", "ja"),
        ("ja_JP", "ja"),
        ("en_US", "en"),
        ("de", "en"),
    ]:
        app.setTranslation(code)
        assert i18n.language(i18n.qgis_locale()) == expected
    app.setTranslation("")
    with patch("qgis.core.QgsSettings") as settings:
        settings.return_value.value.side_effect = lambda key, *a, **k: {
            "locale/overrideFlag": True,
            "locale/userLocale": "ja_JP",
        }[key]
        assert i18n.language(i18n.qgis_locale()) == "ja"
        app.setTranslation("en_US")
        assert i18n.language(i18n.qgis_locale()) == "en"

    from bathyassist_qgis import (
        forms,
        layers as layer_tools,
        workflow as w,
        display_grid as dg,
        overlay,
        profiles as p,
        datum,
        editor,
        spatial_ui,
        boundary_audit,
    )
    from bathyassist_qgis.engine import core, surface as sf
    from bathyassist_qgis.catalog import EN
    from matplotlib.text import Text
    from matplotlib.backends.backend_agg import FigureCanvasAgg

    pr = QgsProject.instance()

    def english(s):
        assert not re.search("[ぁ-んァ-ヶ一-龠]", s), s

    for jp, en in EN.items():
        english(en)
        assert sorted(re.findall(r"\{\d+\}", jp)) == sorted(
            re.findall(r"\{\d+\}", en)
        )
    for f in Path(layer_tools.__file__).parent.rglob("*.py"):
        for n in ast.walk(ast.parse(f.read_text(encoding="utf8"))):
            if (
                isinstance(n, ast.Call)
                and getattr(n.func, "id", "") == "_t"
                and isinstance(n.args[0], ast.Constant)
            ):
                assert n.args[0].value in EN, (f, n.args[0].value)
    win = QMainWindow()
    iface = Mock()
    iface.mainWindow.return_value = win
    iface.mapCanvas.return_value = QgsMapCanvas(win)
    plugin = classFactory(iface)
    plugin.initGui()
    titles = []
    for action in plugin.actions:
        titles.append(action.text())
        if action.menu():
            titles.extend(a.text() for a in action.menu().actions())
    assert "Synthetic demo" in titles and "01 Import data" in titles
    english(" ".join(titles))

    def check_dialog(d):
        text = [d.windowTitle()]
        for t in (
            QAbstractButton,
            QLabel,
            QLineEdit,
            QGroupBox,
            QComboBox,
            QTabWidget,
        ):
            for b in d.findChildren(t):
                if t == QGroupBox:
                    text.append(b.title())
                elif t == QComboBox:
                    text.extend(b.itemText(i) for i in range(b.count()))
                elif t == QTabWidget:
                    text.extend(b.tabText(i) for i in range(b.count()))
                elif t == QLineEdit:
                    text.append(b.placeholderText())
                else:
                    text.append(b.text())
        english("\n".join(text))
        seen.append(d.windowTitle())
        return 0

    seen = []
    with patch.object(QDialog, "exec", check_dialog):
        for kind in ("water", "raw"):
            assert forms.import_settings(win, kind, "") is None
        for kind in ("correct", "single", "area", "batch"):
            forms.process(plugin, kind)
        datum.dialog(plugin)
        p.dialog(plugin)
        dg.dialog(plugin)
        spatial_ui.dialog(plugin)
        check_dialog(editor.Editor(plugin))
    assert len(seen) >= 11, seen
    print("English menu and dialogs", len(titles), len(seen), flush=True)

    def render(layer):
        settings = QgsMapSettings()
        settings.setDestinationCrs(layer.crs())
        settings.setLayers([layer])
        settings.setSelectionColor(QColor("yellow"))
        settings.setBackgroundColor(QColor("#094137"))
        settings.setExtent(QgsRectangle(0, 0, 100, 100))
        settings.setOutputSize(QSize(256, 256))
        job = QgsMapRendererSequentialJob(settings)
        job.start()
        job.waitForFinished()
        assert not job.errors()
        return job.renderedImage()

    layer = QgsVectorLayer("Polygon?crs=EPSG:3857", "Boundary", "memory")
    f = QgsFeature()
    f.setGeometry(QgsGeometry.fromRect(QgsRectangle(10, 10, 90, 90)))
    layer.dataProvider().addFeature(f)
    layer.updateExtents()
    layer.setOpacity(0.38)
    layer.selectAll()
    overlay.upgrade_boundary(layer)
    assert (
        layer.renderer().symbol().symbolLayer(0).layerType() == "SimpleFill"
    )
    assert render(layer).pixelColor(128, 128).name() != "#094137"
    layer.setCustomProperty("bathyassist/kind", "outer")
    before = next(layer.getFeatures()).geometry().asWkt()
    overlay.upgrade_boundary(layer)
    assert layer.selectedFeatureCount() == 1
    for hole in (False, True):
        if hole:
            overlay.style_boundary(layer, True)
        for select in [True, False]:
            layer.selectAll() if select else layer.removeSelection()
            img = render(layer)
            assert all(
                img.pixelColor(x, y).name() == "#094137"
                for x in range(30, 225, 3)
                for y in range(30, 225, 3)
            )
            assert any(
                img.pixelColor(x, y).name() != "#094137"
                for x in range(23, 29)
                for y in range(33, 223)
            )
    assert next(layer.getFeatures()).geometry().asWkt() == before
    assert (
        boundary_audit._shown(9.30e-12) == 0
        and boundary_audit._shown(0.015) == 0.015
    )
    print(
        "Selected/unselected boundary and "
        "exclusion interiors, geometry and external style OK",
        flush=True,
    )

    with test_dir() as tmp:
        tmp = Path(tmp)
        paths = [
            Path(w.__file__).parent / "demo" / ("area_" + k + ".csv")
            for k in ("before", "after")
        ]
        opts = dict(
            opt=sf.Options(h=0.5, edge=3, radius=1.5),
            origin=[10.0, -150.0],
            datum="SYNTHETIC_DATUM",
        )
        root, m = w.run(tmp, "demo", paths, **opts)
        summary = m["area"]["selected_summary"]
        golden = json.loads(
            Path(
                "windows020.json"
                if sys.platform == "win32"
                else "linux06.json"
            ).read_text(encoding="utf8")
        )["demo"]["summary"]
        for key in ("deposit_m3", "erosion_m3", "net_m3", "common_m2"):
            assert abs(summary[key] - golden[key]) < 1e-10, (
                key,
                summary[key],
                golden[key],
            )
        english(forms.report(m))
        english(
            next((root / "area").glob("*_grid.csv")).read_text(
                encoding="utf8"
            )
        )
        assert (
            i18n.stored_status("暫定プレビュー（領域または高さ基準未確認）")
            == "Provisional (domain or datum unverified)"
        )
        assert i18n.tr("橋梁直下") == "橋梁直下"
        layers = layer_tools.attach(root, m)
        for v in layers:
            english(v.name())
        assert (
            layer_tools.datum_status({"datum": "河床標高"})
            == "Named, unverified"
        )
        assert (
            layer_tools.datum_status({"datum": "TEST", "evidence": "x"})
            == "Datum verified"
        )
        points = [v for v in layers if layer_tools.role(v) == "point"]
        assert len(points) == 2
        assert any(
            r.label().startswith("Normal")
            for r in points[0].renderer().rootRule().children()
        )
        assert datum.check(
            [layer_tools.source(v) for v in points],
            "area",
            "confirmed",
            True,
        )[1]
        dg.apply(root, m, layers, dict(dg.DEFAULT, grid=True))
        dest, layout = layer_tools.figures(layers[-2], dpi=145)
        assert (
            "bed_change" in dest.name
            and next(dest.glob("*.png")).stem == dest.name
        )
        texts = [
            i.text()
            for i in layout.items()
            if isinstance(i, QgsLayoutItemLabel)
        ]
        english(" ".join(texts))
        assert any("Target − baseline" in x for x in texts) and any(
            "Deposition" in x for x in texts
        )
        assert next(dest.glob("*.pdf")).stat().st_size > 1000
        spec = json.loads(Path("synthetic06.json").read_text())
        section = core.Section(**dict(spec["section"], id="XS001"))
        args = (
            paths,
            ["2000-01-01", "2000-01-02"],
            opts["datum"],
            spec["origin"],
            [section],
            core.Settings(**spec["settings"]),
            "area",
            spec["outer"],
            spec["holes"],
        )
        for stage in ["preview", "confirmed"]:
            model = p.calculate(*args, stage=stage)
            fig = p.figure(model, 0)
            english(" ".join(t.get_text() for t in fig.findobj(Text)))
            canvas = FigureCanvasAgg(fig)
            canvas.draw()
            assert ("Provisional" in fig.texts[0].get_text()) == (
                stage == "preview"
            )
            if os.getenv("RX_EN_ART"):
                arts = Path(os.environ["RX_EN_ART"])
                fig.savefig(arts / (stage + ".png"), dpi=130)
                shutil.copyfile(next(dest.glob("*.png")), arts / "four.png")
                shutil.copyfile(next(dest.glob("*.pdf")), arts / "four.pdf")
            for setting, expected in (
                ("show_target", "Baseline only"),
                ("show_comparison", "Target only"),
            ):
                setattr(model.display, setting, False)
                assert expected in p.figure(model, 0).texts[0].get_text()
                setattr(model.display, setting, True)
            saved = (
                p.reference(model, tmp, [0])
                if stage == "preview"
                else p.export(model, tmp)
            )
            for suffix in [".png", ".pdf"]:
                file = next(saved.glob("*" + suffix))
                english(file.name)
                assert file.stat().st_size > 1000
            assert bool(list(saved.glob("*.csv"))) == (stage == "confirmed")
        print(
            "English reports, layers, layout, PDF, "
            "reference safeguards, profiles and demo totals OK",
            flush=True,
        )
        pr.clear()
    plugin.unload()
