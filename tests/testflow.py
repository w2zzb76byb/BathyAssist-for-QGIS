from pathlib import Path
from qgis.core import QgsApplication, QgsProject
import tempfile


def start_session():
    """Load plugin modules after QGIS and the providers are ready."""
    app = QgsApplication([], False)
    app.initQgis()
    from bathyassist_qgis import workflow as w, layers as layer_tools
    from bathyassist_qgis.engine import surface as sf

    return app, w, layer_tools, sf


app, w, layer_tools, sf = start_session()
pr = QgsProject.instance()
opts = dict(
    opt=sf.Options(h=0.5, edge=3, radius=1.5),
    origin=[10.0, -150.0],
    datum="SYNTHETIC_DATUM",
)
paths = [Path("demo") / ("area_" + k + ".csv") for k in ("before", "after")]
raw = sorted(Path("samples").glob("*.csv"))
water = Path("samples/water_level.xlsx")


def test(root):
    out, m = w.run(root, "demo", paths, **opts)
    ls = layer_tools.attach(out, m)
    print("layers", len(ls))
    for layer in ls:
        print(layer_tools.role(layer), layer_tools.binding(layer)[2])
    print(layer_tools.figures(ls[-1], dpi=160))
    d, c = w.run(root, "correct", raw, water=water)
    points = layer_tools.attach(d, c)
    print([layer_tools.source(i)[0].name for i in points])
    pr.clear()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        test(Path(tmp))
