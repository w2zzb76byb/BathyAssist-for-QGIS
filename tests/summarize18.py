"""Summarise the artificial eight-case run. No QGIS installation needed.

python tests/summarize18.py NEW_FOLDER TABLE_FOLDER [reference_v018.zip]
Use an optional reference from a trusted source only.
"""

from pathlib import Path
import csv
import io
import json
import math
import sys
import zipfile

ARMS = (
    "median",
    "common",
    "shortest",
    "individual",
    "cap080",
    "floor150",
    "fixed300",
    "joint",
)


def write(dest, name, rows):
    with (dest / name).open(
        "w", newline="", encoding="utf-8-sig"
    ) as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


def compare(output, archive, dest):
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        names = {Path(n).name: n for n in z.namelist()}
        paths = sorted(output.glob("*.csv"))
        assert sum(n.endswith(".csv") for n in names) == len(paths) == 27
        rows = []
        for f in paths:
            before = csv.reader(
                io.StringIO(z.read(names[f.name]).decode("utf-8-sig"))
            )
            after = csv.reader(
                io.StringIO(f.read_text(encoding="utf-8-sig"))
            )
            columns = next(before)
            assert columns == next(after)
            n = big = changes = 0
            field = ""
            for old, new in zip(before, after, strict=True):
                n += 1
                for a, b, title in zip(old, new, columns, strict=True):
                    if a != b:
                        diff = abs(float(a) - float(b))
                        assert diff < 1e-7, (f.name, n, title, diff)
                        if diff > big:
                            big = diff
                            field = title
                        changes += 1
            rows.append(
                dict(
                    csv=f.name,
                    rows=n,
                    max_abs_diff=big,
                    column=field,
                    numeric_text_differences=changes,
                )
            )
        old = json.loads(z.read(names["analysis.json"]))
        new = json.loads((output / "analysis.json").read_bytes())
        assert old["version"] == "0.18.0" and new["version"] == "0.22.0-dev5"
        for a, b in zip(old["sections"], new["sections"], strict=True):
            for field in (
                "reference_length_m",
                "net_area_m2",
                "coverage_fraction",
            ):
                assert abs(a["change"][field] - b["change"][field]) < 1e-7
        assert (
            sum(r["rows"] for r in rows if "sampling" in r["csv"]) == 1332
        )
        print(
            "CSV",
            len(rows),
            "rows",
            sum(r["rows"] for r in rows),
            "max",
            max(r["max_abs_diff"] for r in rows),
            "fields with different text",
            sum(r["numeric_text_differences"] for r in rows),
        )
        write(dest, "crosscheck.csv", rows)


def summarize(root, dest, ref=None):
    rows = []
    counts = []
    for case in ARMS:
        (path,) = (root / case).glob("sections_*/analysis.json")
        data = json.loads(path.read_bytes())
        assert data["version"] == "0.22.0-dev5"
        ctx = data["context"]
        assert (
            ctx["stage"] == "confirmed"
            and ctx["mode"] == "line"
            and ctx["datum"] == "SYNTH-100"
        )
        assert ctx["dates"] == ["2000-01-01", "2000-01-02"]
        assert ctx["planned_width"] and ctx["plan_audit"]
        if ref and case == "median":
            compare(path.parent, ref, dest)
        for s in data["sections"]:
            c = s["change"]
            uid = c["section_id"]
            width = ctx["band_half_by_id"][uid]
            assert c["status"] == "computed"
            n = m = square = area = 0.0
            for i, valid in enumerate(c["valid_intervals"]):
                if not valid:
                    continue
                a, b = c["delta_z_m"][i:i+2]
                h = c["s_m"][i + 1] - c["s_m"][i]
                assert h > 0
                n += 1
                m += h
                area += h * (a + b) / 2
                square += h * (a * a + a * b + b * b) / 3
            assert m > 0 and abs(m - c["covered_length_m"]) < 1e-8
            assert abs(area - c["net_area_m2"]) < 1e-8
            assert (
                abs(m / c["reference_length_m"] - c["coverage_fraction"])
                < 1e-9
            )
            num = []
            for p in s["profiles"]:
                a = p["metadata"]["sampling"]
                assert p["metadata"]["settings"]["band_half_m"] == width
                assert a["n_used"] + a["n_excluded"] == 222
                assert (
                    a["left_count"] + a["on_axis_count"] + a["right_count"]
                    == a["n_used"]
                )
                num.append(a["n_used"])
                counts.append(
                    dict(
                        case=case,
                        section=uid,
                        survey=p["date"],
                        half_m=width,
                        imbalance_pct=100
                        * abs(a["left_count"] - a["right_count"])
                        / a["n_used"],
                        **a,
                    )
                )
            rows.append(
                dict(
                    case=case,
                    section=uid,
                    length_m=c["reference_length_m"],
                    half_m=width,
                    day1=num[0],
                    day2=num[1],
                    common_m=m,
                    coverage_pct=c["coverage_fraction"] * 100,
                    deposition_m2=c["deposition_area_m2"],
                    erosion_m2=c["erosion_area_m2"],
                    net_m2=area,
                    delta_rmse_mm=math.sqrt(square / m) * 1000,
                )
            )
            metrics = s["agreement"]
            assert abs(metrics["rmse_m"] - math.sqrt(square / m)) < 1e-10
            assert (
                abs(
                    metrics["mae_m"]
                    - (c["erosion_area_m2"] + c["deposition_area_m2"]) / m
                )
                < 1e-10
            )
            assert abs(metrics["bias_m"] - area / m) < 1e-10
            rows[-1].update(metrics)
    assert len(counts) == 48 and len(rows) == 24
    for r in rows:
        (base,) = [
            x
            for x in rows
            if x["case"] == "median" and x["section"] == r["section"]
        ]
        if r["case"] in ("common", "shortest"):
            assert r["half_m"] == base["half_m"]
        if r["case"] in ("individual", "cap080", "floor150", "fixed300"):
            assert r["length_m"] == base["length_m"]
    write(dest, "scenarios.csv", rows)
    write(dest, "sampling.csv", counts)
    print(
        "Confirmed",
        len(rows),
        "sections and",
        len(counts),
        "daily summaries",
    )


if __name__ == "__main__":
    dest = Path(sys.argv[2])
    dest.mkdir(parents=True, exist_ok=False)
    summarize(
        Path(sys.argv[1]), dest, sys.argv[3] if len(sys.argv) > 3 else None
    )
