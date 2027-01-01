"""Run the original suite in separate processes against the extracted ZIP.
Use a fresh output folder. Example: python qa_run.py ../logs4 3
"""

from pathlib import Path
import os
import sys
import json
import shutil
import subprocess
import zipfile
import hashlib
import time
import tempfile
from concurrent.futures import ThreadPoolExecutor
from preflight import inspect_zip
from qa_cases import CASES

repo = Path(__file__).resolve().parent
base = Path(sys.argv[1]).resolve()
base.mkdir(parents=True, exist_ok=True)
name = "bathyassist_qgis"
archive = repo / "BathyAssist_for_QGIS_v0.22.0-dev3.zip"
digest = hashlib.sha256(archive.read_bytes()).hexdigest()
cases = CASES
if len(sys.argv) > 3:
    if not set(sys.argv[3:]).issubset(cases):
        raise ValueError("Unknown test case")
    cases = sys.argv[3:]


def sha(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()


def run(key):
    start = time.perf_counter()
    log = base / (key + ".txt")
    outcome = "ERROR"
    try:
        with tempfile.TemporaryDirectory(prefix="ba21_") as tmp:
            d = Path(tmp)
            shutil.copytree(repo / "tests", d, dirs_exist_ok=True)
            with zipfile.ZipFile(archive) as z:
                assert json.loads((repo / "manifest.json").read_text()) == {
                    n: hashlib.sha256(z.read(n)).hexdigest()
                    for n in z.namelist()
                }
                assert all(
                    (repo / n).read_bytes() == z.read(n)
                    for n in z.namelist()
                )
                z.extractall(d)
            shutil.copytree(d / name / "demo", d / "demo")
            (d / "example_qgis4/area").mkdir(parents=True)
            (d / "grid.csv").rename(d / "example_qgis4/area/grid.csv")
            for x in list(d.glob("samples/*.json")) + list(
                d.glob("cases/*/*.json")
            ):
                with zipfile.ZipFile(x.with_suffix(".xlsx"), "w") as z:
                    for n, v in json.loads(
                        x.read_text(encoding="utf-8")
                    ).items():
                        z.writestr(n, v)

            def sources():
                return {
                    f: sha(f)
                    for k in ("samples", "cases", "demo", name)
                    for f in (d / k).rglob("*")
                    if f.is_file()
                }

            old = sources()
            args = [key.removesuffix("_en") + ".py", str(archive)]
            if key == "units21":
                args = ["-m", "unittest", "-v", "test_021"]
            elif key not in ("install_test", "english", "privacy"):
                args = [
                    "test_session.py",
                    "en" if key.endswith("_en") else "ja",
                ] + args
            env = dict(
                os.environ,
                BA_PARENT_WORK=str(d),
                PYTHONDONTWRITEBYTECODE="1",
                PYTHONNOUSERSITE="1",
                QT_QPA_PLATFORM="offscreen",
                PYTHONUTF8="1",
                QGIS_CUSTOM_CONFIG_PATH=str(d / "prof"),
                OPENBLAS_NUM_THREADS="1",
                OMP_NUM_THREADS="1",
            )
            with log.open("wb") as h:
                proc = subprocess.run(
                    [sys.executable, "-B", "-u", *args],
                    cwd=d,
                    stdout=h,
                    stderr=subprocess.STDOUT,
                    env=env,
                    timeout=750,
                )
            assert proc.returncode == 0, "exit " + str(proc.returncode)
            assert old == sources(), "input hashes changed"
        outcome = "PASS"
    except Exception as e:
        with log.open("a", encoding="utf8") as h:
            print(repr(e), file=h)
    result = dict(
        case=key,
        status=outcome,
        seconds=round(time.perf_counter() - start, 2),
        sha256=digest,
    )
    print(key, outcome, result["seconds"], flush=True)
    (base / (key + ".json")).write_text(json.dumps(result))
    return result


if __name__ == "__main__":
    if sys.platform == "win32":
        os.environ.setdefault(
            "QT_QPA_FONTDIR", str(Path(os.environ["WINDIR"]) / "Fonts")
        )
    with tempfile.TemporaryDirectory() as t:
        inspect_zip(archive, Path(t), repo / name)
    with ThreadPoolExecutor(int(sys.argv[2])) as pool:
        rows = list(pool.map(run, cases))
    assert all(r["status"] == "PASS" for r in rows)
