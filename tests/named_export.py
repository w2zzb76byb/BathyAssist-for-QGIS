import json
import tempfile
from pathlib import Path
from testflow import opts, paths
from bathyassist_qgis import profiles as p
from bathyassist_qgis.engine import core

spec = json.loads(Path("synthetic06.json").read_text())
section = core.Section(**dict(spec["section"], id="橋梁直下"))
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
with tempfile.TemporaryDirectory() as tmp:
    for stage in ["preview", "confirmed"]:
        model = p.calculate(*args, stage=stage)
        model.context.update(confirmed=[dict(display_name=section.id)])
        dest = (
            p.reference(model, tmp, [0])
            if stage == "preview"
            else p.export(model, tmp)
        )
        for ext in (".png", ".pdf"):
            file = next(dest.glob("*XS001_橋梁直下*" + ext))
            assert file.stat().st_size > 1000
        assert bool(list(dest.glob("*.csv"))) == (stage == "confirmed")
        print(stage, "named outputs OK")
