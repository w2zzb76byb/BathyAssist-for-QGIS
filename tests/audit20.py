"""Recompute areas with a truncated antiderivative. Optional old CSV
comparison.

From Source: python tests/audit20.py RUNS OUTPUT_FOLDER [EXTRACTED_V019_MEDIAN]
"""

from pathlib import Path
import csv
import json
import math
import sys


def save(dest, filename, rows):
    with (dest / filename).open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0])
        w.writeheader()
        w.writerows(rows)


def integrate(p, q, t):
    """Unit width. Integrate v*I(v>t) along a ramp p -> q."""
    lo, hi = sorted((p, q))
    if hi <= t:
        return 0.0, 0.0
    if lo > t:
        return 0.5 * (lo + hi), 1.0
    weight = (hi - t) / (hi - lo)
    return 0.5 * (hi + t) * weight, weight


def check(data, case):
    for s in data["sections"]:
        c = s["change"]
        x = c["s_m"]
        z = c["delta_z_m"]
        for row in s["minlod"]:
            dep, ero, length, retained = 0.0, 0.0, 0.0, 0.0
            t = row["threshold_m"]
            for i, ok in enumerate(c["valid_intervals"]):
                if ok:
                    dx, p, q = x[i + 1] - x[i], z[i], z[i + 1]
                    d, f = integrate(p, q, t)
                    e, g = integrate(-p, -q, t)
                    dep += d * dx
                    ero += e * dx
                    length += dx
                    retained += (f + g) * dx
            for k, v in [
                ("common_m", length),
                ("within_m", length - retained),
                ("deposit_m2", dep),
                ("erosion_m2", ero),
                ("net_m2", dep - ero),
            ]:
                assert abs(row[k] - v) < 1e-10, (k, v, row)
            if not t:
                assert abs(c["net_area_m2"] - row["net_m2"]) < 1e-10
            yield dict(
                case=case, section=s["section"]["id"], **row, result="PASS"
            )


def previous(src, ref):
    for p in sorted(src.rglob("*.csv")):
        key = p.relative_to(src)
        q = ref / key
        with (
            p.open(encoding="utf-8-sig") as a,
            q.open(encoding="utf-8-sig") as b,
        ):
            left, right = csv.reader(a), csv.reader(b)
            fields = next(left)
            assert fields == next(right)
            n = count = 0
            max_diff, field = 0.0, ""
            for x, y in zip(left, right, strict=True):
                n += 1
                for name, v, w in zip(fields, x, y, strict=True):
                    if v != w:
                        count += 1
                        diff = abs(float(v) - float(w))
                        assert math.isfinite(diff) and diff < 1e-7, (
                            key,
                            name,
                            v,
                            w,
                        )
                        if diff > max_diff:
                            max_diff, field = diff, name
            yield dict(
                csv=key.as_posix(),
                rows=n,
                unequal_tokens=count,
                max_abs_diff=max_diff,
                column=field,
                result="PASS",
            )


if __name__ == "__main__":
    results, dest = map(Path, sys.argv[1:3])
    rows = []
    for case in ["median", "joint"]:
        (ref,) = (results / case).glob("sections_*/analysis.json")
        rows.extend(check(json.loads(ref.read_bytes()), case))
    assert len(rows) == 30
    save(dest, "minlod_check.csv", rows)
    print("Checked", len(rows), "area results at five thresholds")
    if len(sys.argv) > 3:
        (old,) = Path(sys.argv[3]).rglob("analysis.json")
        (ref,) = (results / "median").glob("sections_*/analysis.json")
        values = list(previous(old.parent, ref.parent))
        assert len(values) == 34
        save(dest, "windows019.csv", values)
        print(
            len(values),
            sum(r["rows"] for r in values),
            max(r["max_abs_diff"] for r in values),
        )
