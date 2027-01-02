"""Recompute both Windows v0.20.0 exports against the actual v0.22.0-dev4 ZIP.

QGIS Python: replay_windows.py WINDOWS_DIR V0200_RECOVERY_DIR OUT
Use the original two synthetic exports. Default comparison is strict.
For a cross-platform replay, run with --baseline OLD_INSTALLER first,
then use --cross-platform BASELINE_OUT with a new output directory.
This adds a byte-for-byte same-platform regression test for every CSV.
"""

from pathlib import Path
import argparse
import csv
import io
import json
import math
import hashlib
import sys
import tempfile
import zipfile
from preflight import inspect_zip

source = Path(__file__).resolve().parent
pack = source / "BathyAssist_for_QGIS_v0.22.0-dev4.zip"
windows, recovery, out = [Path(v).resolve() for v in sys.argv[1:4]]
options = argparse.ArgumentParser()
mode = options.add_mutually_exclusive_group()
mode.add_argument("--baseline", type=Path)
mode.add_argument("--cross-platform", type=Path)
args = options.parse_args(sys.argv[4:])
out.mkdir(exist_ok=True, parents=True)
tmp = tempfile.TemporaryDirectory()
test = Path(tmp.name)
if args.baseline:
    # Only run the known, archived v0.20.0 reference.
    raw = args.baseline.read_bytes()
    if hashlib.sha256(raw).hexdigest() != (
        "5502189e717765d6402b0b05cdf2c24ee3ade0922fcbe325f08967615f1df82f"
    ):
        raise ValueError("Unexpected reference installer")
    with zipfile.ZipFile(io.BytesIO(raw)) as old:
        old.extractall(test)
else:
    inspect_zip(pack, test, source / "bathyassist_qgis")
sys.path.insert(0, str(test))


def load_release():
    from bathyassist_qgis import i18n

    i18n.LANGUAGE = "ja"
    from bathyassist_qgis import profiles, minlod, repeat, agreement

    if not args.baseline:
        from bathyassist_qgis import section_share
    else:
        section_share = None
    from bathyassist_qgis.engine import core, display
    from qgis.core import Qgis

    assert Path(profiles.__file__).is_relative_to(test)
    return (
        profiles,
        minlod,
        repeat,
        agreement,
        section_share,
        core,
        display,
        Qgis,
    )


pr, minlod, repeat, agreement, section_share, core, display, Qgis = (
    load_release()
)
results = []


def verify(name, left, right, details):
    try:
        a, b = float(left), float(right)
    except (TypeError, ValueError):
        assert left == right, (name, str(left)[:100], str(right)[:100])
        details["non_numeric"] += 1
    else:
        assert math.isfinite(a) and math.isfinite(b)
        if args.cross_platform:
            assert abs(a - b) < 1e-7, (name, left, right)
        else:
            assert math.isclose(a, b, rel_tol=1e-11, abs_tol=1e-10), (
                name,
                left,
                right,
            )
        if abs(a - b) > details["max_abs_error"]:
            details["largest_field"] = name
        details["numeric"] += 1
        details["max_abs_error"] = max(details["max_abs_error"], abs(a - b))


def readcsv(raw):
    return list(csv.reader(io.StringIO(raw.decode("utf-8-sig"))))


def test_zip(f):
    with zipfile.ZipFile(f) as z:
        assert z.testzip() is None
        originals = {path.split("/", 1)[1]: path for path in z.namelist()}
        prior = json.loads(z.read(originals["analysis.json"]))
        assert prior["version"] == "0.20.0"
        conditions = prior["context"]
        paths = [
            recovery / "BathyAssist_DEMO" / q["csv"]
            for q in conditions["survey_times"]
        ]
        for v in paths:
            if not v.resolve().is_relative_to(recovery):
                raise ValueError("Survey path outside Recovery")
        assert [core.sha_file(v) for v in paths] == conditions[
            "inputs_sha256"
        ]
        sections = [core.Section(**x["section"]) for x in prior["sections"]]
        cfg = core.Settings(**prior["settings"])
        project = pr.calculate(
            paths,
            conditions["dates"],
            conditions["datum"],
            prior["origin"],
            sections,
            cfg,
            "line",
            prior["outer"],
            prior["holes"],
            widths=conditions["band_half_by_id"],
        )
        project.context.update(conditions)
        if f.stem == "58065eb73c":
            spec = minlod.setting(a=0.003, b=0.004, k=1.96, rho=0)
        else:
            spec = minlod.setting(0.005)
        assert spec == prior["minlod"]["settings"]
        project.context["minlod"] = spec
        project.display = display.DisplaySettings(**prior["display"])
        if args.baseline:
            ref = out / f.stem
            ref.mkdir()
            previous = pr.export(project, ref)
            assert (
                json.loads((previous / "analysis.json").read_bytes())[
                    "version"
                ]
                == "0.20.0"
            )
            assert len(list(previous.rglob("*.csv"))) == 38
            return
        receipt = {}
        dest = pr.export(project, out, receipt=receipt)
        assert set(originals) == set(receipt["names"])
        current = json.loads((dest / "analysis.json").read_bytes())
        assert current["version"] == "0.22.0-dev4"
        details = dict(
            case=spec["mode"],
            sha256=hashlib.sha256(pack.read_bytes()).hexdigest(),
            qgis=Qgis.QGIS_VERSION,
            files=0,
            rows=0,
            numeric=0,
            non_numeric=0,
            max_abs_error=0,
        )
        if args.cross_platform:
            (baseline,) = (args.cross_platform / f.stem).glob(
                "*/analysis.json"
            )
            assert json.loads(baseline.read_bytes())["version"] == "0.20.0"
            details["same_platform_identical_csv"] = 0
            details["cross_platform_bound"] = 1e-7
        for filename, path in originals.items():
            if filename.endswith(".csv"):
                if args.cross_platform:
                    assert (baseline.parent / filename).read_bytes() == (
                        dest / filename
                    ).read_bytes(), filename
                    details["same_platform_identical_csv"] += 1
                before, after = (
                    readcsv(z.read(path)),
                    readcsv((dest / filename).read_bytes()),
                )
                assert (
                    len(before) == len(after) and before[0] == after[0]
                ), filename
                details["files"] += 1
                details["rows"] += len(before) - 1
                for i, (a, b) in enumerate(zip(before[1:], after[1:]), 1):
                    assert len(a) == len(b)
                    for j, (x, y) in enumerate(zip(a, b)):
                        verify((filename, i, before[0][j]), x, y, details)
        assert details["files"] == 38
        for old, new in zip(
            prior["sections"], current["sections"], strict=True
        ):
            assert old["agreement"].keys() == new["agreement"].keys()
            for k, v in old["agreement"].items():
                verify(k, v, new["agreement"][k], details)
            for k in [
                "net_area_m2",
                "deposition_area_m2",
                "erosion_area_m2",
                "covered_length_m",
            ]:
                verify(k, old["change"][k], new["change"][k], details)
        s = current["sections"][1]
        details.update(
            s02_unfiltered=s["change"]["net_area_m2"],
            s02_selected=s["minlod"][2]["net_m2"],
            s02_common=s["agreement"]["common_m"],
            s02_rmse_mm=1000 * s["agreement"]["rmse_m"],
        )
        data = receipt["data"]
        (dest / "other.csv").write_text("private")
        (dest / "private.pdf").write_bytes(b"private")
        full = section_share.export_zip(
            out / (f.stem + "_full.zip"),
            data,
            mode="full",
            root=dest,
            names=receipt["names"],
        )
        with zipfile.ZipFile(full) as b:
            assert b.testzip() is None and set(b.namelist()) == set(
                originals
            ) | {"README.txt"}
            assert all(
                b.read(n) == (dest / n).read_bytes() for n in originals
            )
        summary = section_share.export_zip(
            out / (f.stem + "_summary.zip"), data
        )
        with zipfile.ZipFile(summary) as b:
            assert b.testzip() is None
            assert set(b.namelist()) == {
                "settings.json",
                "summary.csv",
                "README.txt",
            }
            for info in b.infolist():
                assert (
                    not info.extra
                    and not info.comment
                    and info.date_time == (1980, 1, 1, 0, 0, 0)
                )
                assert not any(
                    v.encode() in b.read(info)
                    for v in [
                        "S01",
                        "S02",
                        "S03",
                        "SYNTH-100",
                        "2000-01",
                        "b1bfac2565",
                        "-150.",
                        "9.999998139148",
                        "candidate_uuid",
                        "survey_times",
                        "basis",
                        "Plan demo only",
                    ]
                )
            reduced = readcsv(b.read("summary.csv"))
            table = readcsv(
                (dest / "comparison/minlod/sensitivity.csv").read_bytes()
            )
            assert len(reduced) == len(table) == 16
            for index, (x, y) in enumerate(zip(reduced[1:], table[1:])):
                assert int(x[0]) == index // 5 + 1
                for j, field in enumerate(reduced[0][1:], 1):
                    assert float(x[j]) == float(y[table[0].index(field)])
        root = paths[0].parents[1]
        manifest = json.loads((root / "manifest.json").read_bytes())
        datasets, prepared = repeat.split(
            (paths[0], (root, manifest, 0)),
            ["090000", "09:00:36", "09:0037", "0901:13"],
        )
        assert [len(item.data) for item in prepared] == [37, 37]
        assert not set(prepared[0].rows) & set(prepared[1].rows)
        for sec in sections[:2]:
            pair = pr.calculate(
                [paths[0]] * 2,
                ["A", "B"],
                conditions["datum"],
                prior["origin"],
                [sec],
                cfg,
                "line",
                prepared=prepared,
                widths={sec.id: conditions["band_half_by_id"][sec.id]},
            )
            if sec.id == "S01":
                stats = agreement.result(pair, 0)["summary"]
                assert round(stats["common_m"], 3) == 14.949
                assert round(stats["rmse_m"] * 1000, 2) == 5.73
                details.update(
                    repeat_common_m=stats["common_m"],
                    repeat_rmse_mm=stats["rmse_m"] * 1000,
                )
            else:
                assert [
                    r[0].metadata["sampling"]["n_used"]
                    for r in pair.results
                ] == [0, 0]
                assert pair.changes[0]["status"] == "blocked"
        print(details, flush=True)
        results.append(details)
        (out / "replay.json").write_text(json.dumps(results, indent=2))


for filename in ["75f77058a6.zip", "58065eb73c.zip"]:
    test_zip(windows / filename)
if not args.baseline:
    assert len(results) == 2
tmp.cleanup()
