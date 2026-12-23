from qgis.core import QgsVectorLayer
from testflow import layer_tools, pr
from bathyassist_qgis import forms

for i, name in enumerate(("TEST_DATUM", "SYNTHETIC_DATUM")):
    layer = QgsVectorLayer("Point?crs=EPSG:4326", "2000-01-01", "memory")
    layer_tools.tag(
        layer,
        dict(run_id=str(i), surveys=[dict(date="2000-01-01")], datum=name),
        "point",
        0,
    )
    pr.addMapLayer(layer)
box = forms.combo("point")
assert box.currentData() is None and box.count() == 3
assert {box.itemText(i).split("【")[1].split("】")[0] for i in (1, 2)} == {
    "TEST_DATUM",
    "SYNTHETIC_DATUM",
}
pr.removeAllMapLayers()
print("same-day datum labels OK")
