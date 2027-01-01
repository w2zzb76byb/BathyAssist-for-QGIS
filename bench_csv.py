"""Local read-only benchmark. Supply a private raw CSV, previous ZIP and
new ZIP.
Write only aggregate elapsed time, CPU, allocated peak and counts.
"""

import sys
import json
import time
import gc
import statistics
import tracemalloc
import hashlib
import tempfile
import zipfile
from pathlib import Path
import numpy as np


def test(path, previous, candidate):
    results = {}
    checks = []
    for key, archive in [("0.20.0", previous), ("0.22.0-dev2", candidate)]:
        with tempfile.TemporaryDirectory() as td:
            with zipfile.ZipFile(archive) as z:
                assert z.testzip() is None
                assert all(
                    x.startswith("bathyassist_qgis/")
                    and ".." not in x
                    and "\\" not in x
                    for x in z.namelist()
                )
                z.extractall(td)
            sys.path.insert(0, td)
            from bathyassist_qgis.engine import core

            assert Path(core.__file__).is_relative_to(Path(td))

            def load():
                return core.load_survey(path, "line")

            a = load()
            checks.append(
                (a.data.copy(), a.rows.copy(), a.quality, a.date, a.sha256)
            )
            cpu, elapsed = [], []
            for _ in range(7):
                gc.collect()
                start = time.perf_counter()
                t = time.process_time()
                y = load()
                cpu.append(time.process_time() - t)
                elapsed.append(time.perf_counter() - start)
                np.testing.assert_array_equal(y.data, a.data)
                del y
            gc.collect()
            tracemalloc.start()
            y = load()
            peak = tracemalloc.get_traced_memory()[1]
            tracemalloc.stop()
            results[key] = dict(
                rows=len(y.rows),
                seconds=elapsed,
                cpu=cpu,
                median_s=statistics.median(elapsed),
                median_cpu_s=statistics.median(cpu),
                python_peak_MiB=peak / (1024**2),
                installer_sha256=hashlib.sha256(
                    archive.read_bytes()
                ).hexdigest(),
            )
            print(
                key,
                len(y.rows),
                statistics.median(elapsed),
                peak,
                flush=True,
            )
            del a, y
            sys.path.remove(td)
            for mod in list(sys.modules):
                if mod == "bathyassist_qgis" or mod.startswith(
                    "bathyassist_qgis."
                ):
                    del sys.modules[mod]
    for j in [0, 1]:
        np.testing.assert_array_equal(checks[0][j], checks[1][j])
    assert checks[0][2:] == checks[1][2:]
    results["inputs_and_arrays_identical"] = True
    return results


if __name__ == "__main__":
    results = test(*(Path(f).resolve() for f in sys.argv[1:4]))
    Path(sys.argv[4]).write_text(json.dumps(results, indent=2))
