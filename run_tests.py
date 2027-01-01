"""Run from repository root with QGIS Python against a locally built ZIP."""

from pathlib import Path
import json
import shutil
import os
import subprocess
import sys
import tempfile
import zipfile
import hashlib
from qa_cases import CASES

archive = Path("BathyAssist_for_QGIS_v0.22.0-dev2.zip").resolve()
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["PYTHONNOUSERSITE"] = "1"
with tempfile.TemporaryDirectory() as tmp:
    d = Path(tmp)
    shutil.copytree("tests", d, dirs_exist_ok=True)
    with zipfile.ZipFile(archive) as z:
        approved = json.loads(
            Path("manifest.json").read_text(encoding="utf8")
        )
        if (
            sorted(z.namelist()) != sorted(approved)
            or z.testzip() is not None
        ):
            raise ValueError("Archive/manifest mismatch")
        for n in z.namelist():
            if hashlib.sha256(z.read(n)).hexdigest() != approved[n]:
                raise ValueError("Unreviewed content: " + n)
            if (
                not n.startswith("bathyassist_qgis/")
                or ".." in n
                or Path(n).read_bytes() != z.read(n)
            ):
                raise ValueError(n)
        z.extractall(d)
    shutil.copytree(d / "bathyassist_qgis/demo", d / "demo")
    (d / "example_qgis4/area").mkdir(parents=True)
    (d / "grid.csv").rename(d / "example_qgis4/area/grid.csv")
    for f in list(d.glob("samples/*.json")) + list(
        d.glob("cases/*/*.json")
    ):
        with zipfile.ZipFile(f.with_suffix(".xlsx"), "w") as z:
            for n, v in json.loads(f.read_text(encoding="utf8")).items():
                z.writestr(n, v)

    def sources():
        return {
            p: hashlib.sha256(p.read_bytes()).hexdigest()
            for k in ["samples", "cases", "demo"]
            for p in (d / k).rglob("*")
            if p.is_file()
        }

    old = sources()
    os.environ["BA_PARENT_WORK"] = str(d)
    for key in CASES:
        print(key, flush=True)
        script = key.removesuffix("_en") + ".py"
        harness = (
            []
            if key in ("install_test", "english", "privacy")
            else ["test_session.py", "en" if key.endswith("_en") else "ja"]
        )
        args = [*harness, script, str(archive)]
        if key == "units21":
            args = ["-m", "unittest", "-v", "test_021"]
        subprocess.run(
            [sys.executable, "-B", *args],
            cwd=d,
            check=True,
            timeout=240,
        )
        if sources() != old:
            raise ValueError("input change")
    print("All scripts passed, input hashes preserved")
