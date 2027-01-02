"""Explicitly mapped XYZ point tables. All vertical values use one datum."""
import csv
import math
from datetime import date
from pathlib import Path
import tempfile

import numpy as np

from .engine import core, policy
from .i18n import bi, tr as _t

SCALE = {"m": 1., "cm": .01, "mm": .001, "ft": .3048, "us-ft": 1200 / 3937}
MARK = "xyz_bed_v1"


def _identity(datum, when):
    if (not isinstance(datum, str) or not datum or len(datum) > 150
            or datum.strip() != datum or not datum.isprintable()
            or datum[0] in "=+-@"):
        raise ValueError(bi(
            "高さ基準名を確認してください。先頭の記号や改行は使えません。",
            "Enter a vertical datum without formula prefixes or line breaks.",
        ))
    try:
        if when != "" and date.fromisoformat(when).isoformat() != when:
            raise ValueError
    except (TypeError, ValueError) as exc:
        raise ValueError(bi(
            "調査日は YYYY-MM-DD で指定します。",
            "Enter a survey date in YYYY-MM-DD format.",
        )) from exc


def _convert(m, values, numbers, context, cancel=None):
    from .xyz_crs import transform

    _identity(m["datum"], m.get("date", ""))
    unit, kind, ref = m["unit"], m["kind"], m.get("reference_m")
    if (unit not in SCALE or kind not in ("elevation", "depth",
                                          "negative_depth")
            or (ref is None and kind != "elevation")
            or (ref is not None and (type(ref) not in (int, float)
                                     or not math.isfinite(ref)))):
        raise ValueError(bi(
            "Z の種類・単位と水深の基準水面標高（m）を確認してください。",
            "Check Z type and units. Depth requires a water elevation in m.",
        ))
    x, y, raw = values.T
    with np.errstate(over="ignore", invalid="ignore"):
        bed = raw * SCALE[unit]
        bad = ~np.isfinite(bed)
        if kind != "elevation":
            depth = bed if kind == "depth" else -bed
            bed = ref - depth
            bad |= (depth < 0) | ~np.isfinite(bed)
    if bad.any():
        row = numbers[np.flatnonzero(bad)[0]]
        raise ValueError(bi(
            f"XYZ {row} 行目の Z の符号・単位・範囲を確認してください。",
            f"Check Z sign, unit and range at XYZ row {row}.",
        ))
    lon, lat, op = transform(x, y, m["source_crs"], context=context,
                             cancel=cancel)
    out = None
    if m.get("target_crs"):
        out = transform(x, y, m["source_crs"], m["target_crs"], context,
                        cancel)
    return lon, lat, bed, op, out


def sample(mapping, row):
    """Preview one point in the GUI thread using the active project."""
    from qgis.core import QgsProject

    try:
        values = np.array([[float(row[i]) for i in mapping["columns"]]])
    except (TypeError, ValueError, IndexError) as exc:
        raise ValueError(bi(
            "選択した3列の先頭行を数値で指定してください。",
            "Select three numeric values in the first data row.",
        )) from exc
    x, y, bed, op, out = _convert(
        mapping, values, [1], QgsProject.instance().transformContext()
    )
    lines = [
        f'{op["source_crs"]} ({op["source_unit"]}) → EPSG:4326',
        bi("経度・緯度", "Longitude, latitude")
        + f"  {x[0]:.9f}°, {y[0]:.9f}°",
        bi("底面標高", "Bed elevation") + f'  {bed[0]:.9g} m'
        + f'  ({mapping["datum"]})',
    ]
    warnings = list(op["warnings"])
    if out:
        e, n, step = out
        lines.append(f'{step["target_crs"]}  X {e[0]:.12g}  Y {n[0]:.12g}'
                     f' ({step["target_unit"]})')
        warnings.extend(step["warnings"])
    return "\n".join(lines + list(dict.fromkeys(warnings)))


def convert(path, mapping, directory, digest, context=None, cancel=None):
    """Write canonical bed elevations and optional target CRS, never times."""
    from .xyz_table import read

    d = Path(directory)
    values, numbers, table = read(
        path, mapping["columns"], mapping.get("sheet", ""),
        mapping.get("delimiter", "auto"), mapping.get("header", True), cancel,
    )
    lon, lat, bed, op, out = _convert(
        mapping, values, numbers, context, cancel,
    )
    if not policy.zero.get() and np.any((lon == 0) & (lat == 0)):
        raise ValueError(bi(
            "変換後に (0°,0°) があります。実座標なら許可を選択してください。",
            "Enable the zero-pair option only if (0°,0°) is intentional.",
        ))
    when, ref = mapping.get("date", ""), mapping.get("reference_m")
    datum = mapping["datum"]
    d.mkdir()
    canonical = d / "bed.csv"
    with canonical.open("x", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow([
            "source_row", "latitude", "longitude", "gps_valid", "depth_valid",
            "water_coverage", "review_depth_flag", "reference_el_m",
            "bed_el_m_provisional", "xyz_datum", "xyz_date",
        ])
        for i, number in enumerate(numbers):
            if i % 2048 == 0 and cancel and cancel():
                raise ValueError(_t("中断"))
            writer.writerow([
                number, float(lat[i]), float(lon[i]), 1, 1, MARK, 0, ref,
                float(bed[i]), datum, when,
            ])
    audit = dict(
        schema="bathyassist-xyz-1", source_sha256=digest, table=table,
        datum=datum, date=when, kind=mapping["kind"], z_unit=mapping["unit"],
        z_to_m=SCALE[mapping["unit"]], reference_m=ref,
        bed_range_m=[float(bed.min()), float(bed.max())],
        analysis=op, vertical_transform=False, water_correction=False,
        normalized_sha256=core.sha_file(canonical),
    )
    if out:
        east, north, export = out
        target = d / "converted.csv"
        with target.open("x", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f)
            writer.writerow([
                "source_row", "source_x_east", "source_y_north", "source_z",
                "source_crs", "source_xy_unit", "source_z_unit",
                "source_z_kind", "reference_m", "target_x", "target_y",
                "target_crs", "target_xy_unit", "bed_el_m", "vertical_datum",
            ])
            for i, number in enumerate(numbers):
                if i % 2048 == 0 and cancel and cancel():
                    raise ValueError(_t("中断"))
                writer.writerow([
                    number, *map(float, values[i]), op["source_crs"],
                    op["source_unit"], mapping["unit"], mapping["kind"], ref,
                    float(east[i]), float(north[i]),
                    export["target_crs"], export["target_unit"],
                    float(bed[i]), datum,
                ])
        audit.update(export=export, converted_sha256=core.sha_file(target))
    if core.sha_file(path) != digest:
        raise ValueError(_t("入力変更を検出"))
    return canonical, audit


def inspect_rows(rows):
    """Recognise only the explicit elevation-only schema on re-import."""
    first = rows[0]
    if "xyz_datum" not in first and first.get("water_coverage") != MARK:
        return None
    datum, when = first.get("xyz_datum"), first.get("xyz_date")
    _identity(datum, when)
    ref = first.get("reference_el_m")
    for r in rows:
        if (r.get("water_coverage") != MARK or r.get("xyz_datum") != datum
                or r.get("time_aligned_unix_ms") or r.get("time_unix_ms")
                or r.get("water_level_el_m") or ref is None
                or r.get("xyz_date") != when or "depth_ref_m" in r
                or r.get("reference_el_m") != ref
                or ref != "" and not math.isfinite(float(ref))):
            raise ValueError(bi(
                "XYZの高さ基準・調査日・参照水面の混在を確認してください。",
                "Inconsistent XYZ datum, date or reference water level.",
            ))
    return dict(datum=datum, date=when)


def verify_datum(info, datum, method):
    if info.get("xyz"):
        if not datum or info["xyz"]["datum"] != datum:
            raise ValueError(_t("高さ基準名が一致しません。"))
        if method != "area":
            raise ValueError(_t("河床面には面測量が必要です。"))


def check_pair(stats):
    if any(s.get("xyz") for s in stats):
        if any(not s["usable"] or (not s.get("xyz") and len(s["refs"]) != 1)
               for s in stats):
            raise ValueError(_t("参照水面が不明または不一致です。"))
    elif (any(len(s["refs"]) != 1 for s in stats)
          or stats[0]["refs"] != stats[-1]["refs"]):
        raise ValueError(_t("参照水面が不明または不一致です。"))


def preview(path, mapping, zone, context, expected):
    from .workflow import describe

    if core.sha_file(path) != expected:
        raise ValueError(_t("入力変更を検出"))
    with tempfile.TemporaryDirectory() as tmp:
        csv_path, audit = convert(path, mapping, Path(tmp) / "xyz", expected,
                                  context)
        stat = describe(csv_path, False, zone)
        stat["xyz_import"] = audit
        stat["source_hashes"] = [expected]
        return stat


def prepare(paths, mappings, stage, hashes, context, expected, cancel):
    from .analysis import save

    files = list(paths)
    audits = {}
    for i, m in enumerate(mappings):
        if not m:
            continue
        folder = stage / f"xyz_{i+1}"
        files[i], audit = convert(
            paths[i], m, folder, hashes[i], context, cancel,
        )
        if expected and expected[i] != audit:
            raise ValueError(_t("入力変更を検出"))
        audit["folder"] = folder.name
        save(folder / "conversion.json", audit)
        audits[i] = audit
    return files, audits


def summary(s):
    datum = s["xyz"]["datum"]
    lines = [
        bi("補正済みXYZ ・ 面測量", "Corrected XYZ · area survey"),
        f'{s["date"]}    {datum}    {s["usable"]}/{s["total"]}',
        bi("重複位置", "Duplicate XY") + f'  {s["duplicates"]}',
    ]
    if s.get("extent_lat_lon"):
        for coord in s["extent_lat_lon"]:
            lines.append(bi("経度・緯度", "Lon, lat")
                         + f"  {coord[1]:.9f}°, {coord[0]:.9f}°")
    a = s.get("xyz_import")
    if a:
        op = a["analysis"]
        table = a["table"]
        lines.append(
            f'{op["source_crs"]} ({op["source_unit"]}) → EPSG:4326'
            + "   " + table["sheet"]
        )
        lines.append(bi("東・経度 / 北・緯度 / Z   ", "East / North / Z   ")
                     + " / ".join(table["labels"]))
        label = {
            "depth": bi("水深（下向き正）", "Depth (+ down)"),
            "negative_depth": bi("水深（下向き負）", "Depth (− down)"),
            "elevation": bi("底面標高", "Bed elevation"),
        }[a["kind"]]
        lines.append(f'{label} ({a["z_unit"]}) → '
                     + " – ".join(f"{z:g}" for z in a["bed_range_m"]) + " m")
        warnings = list(op["warnings"])
        if "export" in a:
            step = a["export"]
            lines.append(f'CSV → {step["target_crs"]} ({step["target_unit"]})')
            warnings.extend(step["warnings"])
        lines.extend(dict.fromkeys(warnings))
        if a.get("folder"):
            lines.append(a["folder"] + "/conversion.json")
            if "export" in a:
                lines.append(a["folder"] + "/converted.csv")
    if s["refs"]:
        lines.append(_t("参照水面｜{0} m").format(s["refs"][0]))
    lines.append(bi(
        "水位補正・鉛直基準の変換なし。観測時刻は生成しません。",
        "No water correction, vertical datum shift or inferred timestamps.",
    ))
    return "\n".join(lines)


def distinct(hashes, audits):
    """Two dates may be on separate sheets in a single workbook."""
    if len(set(hashes)) == len(hashes):
        return
    if len(audits) == len(hashes):
        keys = [(h, audits[i]["table"]["sheet"]) for i, h in enumerate(hashes)]
        if len(set(keys)) == len(keys):
            return
    raise ValueError(_t("同一データです。"))
