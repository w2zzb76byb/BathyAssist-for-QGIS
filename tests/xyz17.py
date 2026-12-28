"""Exercise an offline XYZ provider in Web Mercator. No remote tiles."""

from test_dirs import test_dir
import math
from qgis.PyQt.QtGui import QImage, QColor
from pathlib import Path
from qgis.core import QgsApplication, QgsProject, QgsRasterLayer
from preview17 import wait
from bathyassist_qgis.plan_map import Sketch
from bathyassist_qgis.plan import Plan, fit
from bathyassist_qgis import i18n

i18n.LANGUAGE = "ja"


def test(app, folder):
    im = QImage(256, 256, QImage.Format.Format_RGB32)
    ink = QColor(13, 51, 123)
    im.fill(ink)
    z = 18
    lon = -150.0
    lat = 10.0
    x = int((lon + 180) / 360 * 2**z)
    y = int(
        (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * 2**z
    )
    for i in range(x - 3, x + 4):
        d = folder / str(z) / str(i)
        d.mkdir(parents=True, exist_ok=True)
        for j in range(y - 3, y + 4):
            assert im.save(str(d / f"{j}.png"))
    url = folder.as_uri() + "/{z}/{x}/{y}.png"
    r = QgsRasterLayer(
        f"type=xyz&zmin=18&zmax=18&url={url}", "Offline XYZ", "wms"
    )
    assert r.isValid()
    pr = QgsProject.instance()
    pr.addMapLayer(r)
    m = Sketch([lat, lon])
    m.resize(550, 480)
    m.show()
    m.base_key = r.id()
    m.set_rows(
        fit(
            [
                dict(
                    id=str(i),
                    group=str(i),
                    date="2020",
                    ab=[[-10, t], [10, t]],
                )
                for i, t in enumerate([-25.0, 0.0, 25.0])
            ],
            Plan(),
        )
    )
    wait(lambda: m.image is not None)
    assert not m.map_info
    print(
        "raster xyz center",
        m.image.pixelColor(275, 240).name(),
        "desired",
        ink.name(),
    )
    assert m.image.pixelColor(275, 240).name() == ink.name()
    m.close()
    pr.clear()


with test_dir() as tmp:
    app = QgsApplication([], False, tmp)
    app.initQgis()
    test(app, Path(tmp))
    app.exitQgis()
