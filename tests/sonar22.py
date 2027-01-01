"""End-to-end checks for safely joining parts of one sonar survey."""
import csv
from itertools import permutations
import json
from pathlib import Path
from unittest.mock import patch

from test_dirs import test_dir
from testflow import raw, w
from bathyassist_qgis import analysis, survey_merge as sm
from bathyassist_qgis.import_tools import write_water


def save(folder, name, lines):
    path = folder / (name + ".csv")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8-sig")
    return path


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def rejected(fn, error=ValueError):
    try:
        fn()
    except error as exc:
        return str(exc)
    raise AssertionError("unexpected success")


def correction(home):
    source = raw[0]
    lines = source.read_text(encoding="utf-8-sig").splitlines()
    assert len(lines) == 121
    a = save(home, "a", lines[:41])
    b = save(home, "b", ["lat,lon,depth,temp,time"] + lines[40:81])
    # Reorder the columns and switch the last file to Unix seconds.
    data = ["日時,経度,緯度,水温,水深,メモ"]
    for entry in lines[80:]:
        y, x, z, t, ms = entry.split(",")
        data.append(",".join([str(int(ms) // 1000), x, y, t, z, "非公開"]))
    c = save(home, "c", data)
    before = [w.sha(p) for p in [a, b, c]]
    spec = sm.Group((a, b, c))
    merged = sm.prepare(spec, home / "canonical.csv", clock=0.125)
    assert merged.audit["source_hashes"] == before
    assert merged.audit["source_count"] == 3
    assert merged.audit["rows"] == 121
    assert merged.audit["duplicate_rows"] == 2
    assert merged.audit["input_rows"] == 123
    assert merged.audit["segment_count"] == 3
    assert merged.audit["input_sha256"] == sm.digest(spec)
    assert merged.audit["sha256"] == w.sha(merged.path)
    assert merged.audit["bounds"] == [1796083200125, 1796083800125]
    assert [s["length"] for s in merged.audit["segments"]] == [41, 40, 40]
    assert [s["source_row"] for s in merged.audit["segments"]] == [2, 43, 83]
    assert str(home) not in json.dumps(merged.audit, ensure_ascii=False)
    assert "非公開" not in merged.path.read_text(encoding="utf-8")
    table = home / "mapping.csv"
    sm.save_mapping(table, merged)
    saved = read(table)
    assert len(saved) == 123
    assert [x["source_row"] for x in saved if x["duplicate"] == "1"] == [
        "42", "82",
    ]
    assert saved[-1]["source_row"] == "122"
    assert saved[-1]["source_csv_row"] == "42"
    assert saved[-1]["survey_source_id"] == "3"
    for n, files in enumerate(permutations(spec.paths)):
        other = sm.prepare(sm.Group(files), home / f"merged{n}.csv")
        assert other.audit["sha256"] == merged.audit["sha256"]
        assert other.audit["input_sha256"] == merged.audit["input_sha256"]
        assert other.mapping == merged.mapping
    water = home / "w.xlsx"
    date = (w.dt.datetime(2026, 12, 1) - w.c.EXCEL_EPOCH).days
    write_water(water, [
        [date, (32400 + t) / 86400, 1 + t / 10000, 11 + t / 10000]
        for t in [0, 300, 600, 900]
    ], False)
    for version in (1, 2):
        def run(name, path):
            result, = analysis.correct(
                [path], water, home / (name + str(version)),
                version=version, clock=0.125, sound=True,
            )
            return read(result)

        control = run("control", source)
        split = run("split", merged.path)
        assert len(control) == len(split) == 121
        for old, new in zip(control, split):
            assert int(old.pop("source_row")) + 1 == int(new.pop("source_row"))
            assert old == new
    assert before == [w.sha(p) for p in [a, b, c]]
    print("3-source correction: 121 rows, 6 permutations, 2 methods")


def boundaries(home):
    header = "lat,lon,depth,temp,time"
    first = "39,140,2,20,1796083200000"
    same = "39,140,3,20,1796083200000"
    next_row = "39,140,4,20,1796083200001"
    last = "39,140,4,20,1796083200002"
    out = home / "bad.csv"
    a = save(home, "first", [first])
    for i, change in enumerate([
        same, first.replace("39,", "40,"), first.replace("20,", "21,"),
        first.replace("20,", ","),
    ]):
        b = save(home, f"other{i}", [header, change])
        err = rejected(lambda: sm.prepare(sm.Group((a, b)), out))
        assert a.name in err and b.name in err and not out.exists()
    b = save(home, "second", [header, next_row, same, first, first])
    # Within-file pings on a coarse clock retain multiplicity and order.
    rejected(lambda: sm.prepare(sm.Group((a, b)), out))
    c = save(home, "third", [header, first, same, first, last])
    d = save(home, "fourth", [first, first, same])
    good = sm.prepare(sm.Group((c, b, d)), home / "same.csv")
    assert good.audit["rows"] == 5
    assert good.audit["duplicate_rows"] == 6
    assert [int(row["time_unix_ms"]) % 10 for row in read(good.path)] == [
        0, 0, 0, 1, 2,
    ]
    for source in (1, 2, 3):
        ids = [
            r["source_row"] for r in good.mapping
            if r["survey_source_id"] == source
        ]
        assert len(set(ids)) == len(ids)
    normal = save(home, "normal", [header, last])
    specs = [
        sm.Group((a,)), sm.Group((a, a)),
        sm.Group((a, save(home, "copy", [first]))),
        sm.Group((a, save(home, "invalid", [header, "x"]))),
        sm.Group((a, save(home, "mixed", [first, "39,140,3,20,1796083201"]))),
    ]
    for spec in specs:
        rejected(lambda: sm.prepare(spec, out))
        assert not out.exists()
    group = sm.Group((a, normal))
    rejected(lambda: sm.prepare(group, out, cancel=lambda: True))
    assert not out.exists()
    old = a.read_bytes()
    rejected(lambda: sm.prepare(group, a), FileExistsError)
    assert a.read_bytes() == old
    original = sm.c._read_raw_csv

    def modified(*args):
        result = original(*args)
        args[0].write_text(last, encoding="utf-8")
        return result

    with patch.object(sm.c, "_read_raw_csv", modified):
        rejected(lambda: sm.prepare(group, out))
    assert not out.exists()
    print("same-time pings, conflicts, cancellation, overwrite, file changes")


def quality(home):
    bad_gps = "=ABC,140,3,1796083200001"
    a = save(home, "gps", [
        "39,140,3,1796083200000", bad_gps, "39,140,3,1796083200002",
    ])
    b = save(home, "missing", [",,3,1796083200003"])
    result = sm.prepare(sm.Group((a, b)), home / "validate.csv")
    assert [row["coordinate_status"] for row in result.mapping] == [
        "ok", "invalid", "ok", "missing",
    ]
    assert result.audit["segment_count"] == 4
    assert "=ABC" not in result.path.read_text(encoding="utf-8")
    assert w.describe(result.path, raw=True)["usable"] == 2
    out_dir, _ = w.run(home, "correct", [a, b], survey_groups=(2,))
    info = out_dir / "correction" / "processing_summary.json"
    issues = json.loads(info.read_text("utf8"))["coordinate_issues"]
    assert issues == {"invalid": 1, "missing": 1}, issues
    extra = save(home, "extra", [bad_gps])
    out = home / "gps-conflict.csv"
    rejected(lambda: sm.prepare(sm.Group((a, extra)), out))
    rejected(lambda: sm.prepare(sm.Group((a, b)), out, sound=True))
    assert not out.exists()
    print("coordinate flags, hidden unsafe tokens, missing temperature")


def integrated(home):
    # Exercise accepted source IDs, weighted levels and both tool 07 slots.
    from water22 import book, pack, run

    books = pack(
        book(home, "gauge1", [0, 300, 600]),
        book(home, "gauge2", [600, 900, 1200], shift=0.001),
        book(home, "gauge3", [1200, 1500, 1800]),
    )
    weighted = w.wm.WaterSet(books.sources, 300, (1, 2, 3), 0.005)
    parts = []
    for n, f in enumerate(raw):
        rows = f.read_text(encoding="utf-8-sig").splitlines()
        chunks = [rows[:41], rows[40:81], rows[80:]]
        parts.extend(save(home, f"d{n}_{i}", chunk)
                     for i, chunk in enumerate(chunks))
    for mode, targets, sizes in [
        ("correct", parts[:3], [3]),
        ("batch", parts, [3, 3]),
        ("batch", parts[3:] + parts[:3], [3, 3]),
        ("batch", parts[:3] + raw[1:], [3, 1]),
        ("batch", raw[:1] + parts[3:], [1, 3]),
        ("correct", parts, [1] * 6),
    ]:
        path, meta = run(
            home, weighted, surveys=targets, mode=mode, survey_groups=sizes,
        )
        assert len(meta["surveys"]) == len(sizes)
        if mode == "batch":
            assert (path / meta["grid"]).exists()
        if max(sizes) == 1:
            assert not (path / "survey_merge.json").exists()
        if len(sizes) > 1:
            combined = read(path / "correction" /
                            "combined_qgis_depth_points.csv")
            assert {int(r["survey_index"]) for r in combined} == set(
                range(1, len(sizes) + 1)
            )
            index = {r["source_file"]: int(r["survey_index"])
                     for r in combined}
            if max(sizes) > 1:
                stored = json.loads((path / "survey_merge.json").read_text())
                for group in stored:
                    assert group["survey_index"] == index[group["raw"]]
                    slot = group["input_slot"] - 1
                    assert meta["surveys"][slot]["survey_merge"] == group
                    assert any(
                        r["source_file"] == group["raw"]
                        and r["survey_source_id"] for r in combined
                    )
        for size, survey in zip(sizes, meta["surveys"]):
            rows = read(path / survey["csv"])
            if size == 3:
                assert len(rows) == 121
                expected = ["1"] * 41 + ["2"] * 40 + ["3"] * 40
                assert [r["track_segment_id"] for r in rows] == expected
                assert [r["survey_source_id"] for r in rows] == expected
                mapping = read(path / survey["survey_merge"]["mapping"])
                assert len(mapping) == 123
            else:
                assert "survey_source_id" not in rows[0]
    print("02 and 07: 3+3, 3+1, 1+3, six separate; weighted water")


if __name__ == "__main__":
    with test_dir() as directory:
        home = Path(directory) / "分割測深 C"
        home.mkdir()
        correction(home)
        boundaries(home)
        quality(home)
        integrated(home)
        print("PASS sonar merge")
