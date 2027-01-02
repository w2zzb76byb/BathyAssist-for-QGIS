"""Local read-only views and replay of verified multi-file inputs.

Save within the pending analysis transaction. Reuse replays the original
parts and settings, never an edited layer or a flattened gauge series.
Only attach and lookup touch the running QGIS project.
"""
import csv
from pathlib import Path
import shutil

from osgeo import ogr

from . import survey_time as st, water_merge as wm, workflow as w
from .i18n import bi, tr as _t


def _check(cancel):
    if cancel():
        raise ValueError(_t("中断"))


def _copies(stage, key, paths, cancel):
    result = []
    for i, path in enumerate(paths, 1):
        _check(cancel)
        # Separate folders: instruments and dates can share a basename.
        dest = stage / "merged_inputs" / key / str(i) / Path(path).name
        dest.parent.mkdir(parents=True)
        shutil.copyfile(path, dest)
        result.append(dest.relative_to(stage).as_posix())
    return result


def _spec(paths, settings, datum):
    return wm.WaterSet(
        tuple((str(p), datum) for p in paths),
        settings["max_seconds"], tuple(settings["weights"]),
        settings["tolerance_m"], settings["mode"],
        tuple(settings["uncertainties_m"]), settings["independent"],
    )


def _water(stage, m, water, cancel):
    audit = m["water"]
    key = "water"
    paths = _copies(stage, key, [p for p, _ in water.sources], cancel)
    settings = dict(
        max_seconds=water.max_seconds, weights=list(water.weights),
        tolerance_m=water.tolerance_m, mode=water.mode,
        uncertainties_m=list(water.uncertainties_m),
        independent=water.independent,
    )
    saved = _spec([stage / p for p in paths], settings, audit["datum"])
    if wm.digest(saved, m["zone"], cancel) != audit["sha256"]:
        raise ValueError(_t("入力変更を検出"))
    # Each survey has the same water series, including values outside
    # the time range of its soundings. Only one view is needed per run.
    path = next((stage / "correction").rglob("water_level_observations.csv"))
    view = "merged_inputs/water.gpkg"
    field_types = {
        "time_unix_ms": ogr.OFTInteger64,
        w.c.parse_timezone(m["zone"])[2]: ogr.OFTString,
        "upstream_level_m": ogr.OFTReal,
        "water_level_el_m": ogr.OFTReal,
        "water_u_m": ogr.OFTReal,
        "water_source_id": ogr.OFTInteger64,
        "source_excel_row": ogr.OFTInteger64,
        "water_merge_id": ogr.OFTInteger64,
    }
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.DictReader(stream)
        fields = [
            (k, t) for k, t in field_types.items() if k in rows.fieldnames
        ]
        with w.a._gpkg_writer(
            stage / view, key, None, ogr.wkbNone, fields
        ) as table:
            for n, row in enumerate(rows):
                if n % 1000 == 0:
                    _check(cancel)
                feature = ogr.Feature(table.GetLayerDefn())
                for name, kind in fields:
                    value = row[name]
                    if value:
                        if kind == ogr.OFTInteger64:
                            value = int(value)
                        elif kind == ogr.OFTReal:
                            value = float(value)
                        feature.SetField(name, value)
                if table.CreateFeature(feature):
                    raise IOError(_t("観測表の保存失敗"))
    if w.a._saved_count(stage / view) != audit["rows"]:
        raise IOError(_t("観測表の保存失敗"))
    return dict(
        role=key, slot=-1, sources=paths, settings=settings, view=view,
        info={k: audit[k] for k in ("date", "local", "rows", "sha256")},
        rows=audit["rows"],
    )


def _raw(stage, m, slot, sources, cancel):
    key = f"raw_{slot + 1:02d}"
    audit = m["surveys"][slot]["survey_merge"]
    paths = _copies(stage, key, sources, cancel)
    if [w.sha(stage / p) for p in paths] != audit["source_hashes"]:
        raise ValueError(_t("入力変更を検出"))
    info, records = w._describe(stage / audit["raw"], True, m["zone"])
    if info["sha256"] != audit["sha256"] or info["total"] != audit["rows"]:
        raise ValueError(_t("入力変更を検出"))

    # Use a raw-depth schema and original times for downstream tools. Keep
    # survey / source rows and segment breaks even without water correction.
    view = f"merged_inputs/{key}.gpkg"
    source = f"merged_inputs/{key}.csv"
    temporary = stage / "merged_inputs" / "points.csv"
    with (
        (stage / audit["mapping"]).open(
            encoding="utf-8-sig", newline=""
        ) as mapping,
        (stage / source).open("x", encoding="utf8", newline="") as raw,
        temporary.open("x", encoding="utf8", newline="") as flat,
    ):
        writer, points = csv.writer(raw), csv.writer(flat)
        fields = "latitude longitude depth_m temperature_c unix_ms".split()
        links = "track_segment_id survey_source_id source_csv_row".split()
        writer.writerow(fields + links)
        points.writerow((
            "source_row latitude longitude depth_raw_m temperature_c "
            "time_unix_ms time_aligned_unix_ms time_local gps_valid "
            "coordinate_status"
        ).split() + links)
        kept = (r for r in csv.DictReader(mapping) if r["duplicate"] == "0")
        for row, link in zip(records, kept, strict=True):
            n, y, x, depth, temp, stamp, _, _ = row
            if n % 1000 == 2:
                _check(cancel)
            if int(link["source_row"]) != n:
                raise ValueError(_t("入力変更を検出"))
            ids = (link["segment_id"], link["survey_source_id"],
                   link["source_csv_row"])
            writer.writerow([y, x, depth, temp, stamp, *ids])
            points.writerow([*row, int(w.c._is_valid_xy(y, x)),
                             link["coordinate_status"], *ids])
    del records
    w.point_file(temporary, stage / view, cancel)
    temporary.unlink()
    info["sha256"] = w.sha(stage / source)
    return dict(
        role="raw", slot=slot, view=view, sources=paths, source=source,
        info=info, rows=info["total"],
    )


def save(stage, m, water, originals, sizes, cancel):
    entries = []
    if isinstance(water, wm.WaterSet):
        entries.append(_water(stage, m, water, cancel))
    start = 0
    for slot, count in enumerate(sizes):
        if count > 1:
            entries.append(_raw(
                stage, m, slot, originals[start:start + count], cancel
            ))
        start += count
    if entries:
        m["merged_inputs"] = entries


def _verified(root, m, entry):
    files = tuple(w.resolve(root, m, rel) for rel in entry["sources"])
    if entry["role"] == "water":
        w.resolve(root, m, "water_merge.json")
        spec = _spec(files, entry["settings"], m["water"]["datum"])
        if wm.digest(spec, m["zone"]) != m["water"]["sha256"]:
            raise ValueError(_t("入力変更を検出"))
        return spec
    audit = m["surveys"][entry["slot"]]["survey_merge"]
    for rel in ("survey_merge.json", audit["raw"], audit["mapping"],
                entry["source"]):
        w.resolve(root, m, rel)
    if [m["files"][p] for p in entry["sources"]] != audit["source_hashes"]:
        raise ValueError(_t("入力変更を検出"))
    return files


def attach(root, m, created, groups):
    from qgis.core import QgsProject, QgsVectorLayer
    from . import layers

    if not m.get("merged_inputs"):
        return
    project = QgsProject.instance()
    short = m["run_id"][:5]
    label = bi("統合した入力", "Merged inputs")
    group = project.layerTreeRoot().insertGroup(
        0, f"BathyAssist / {label}  {short}"
    )
    groups.append(group)
    for i, entry in enumerate(m["merged_inputs"]):
        role = entry["role"]
        raw = role == "raw"
        _verified(root, m, entry)
        gp = w.resolve(root, m, entry["view"])
        info = entry["info"]
        if raw:
            title = bi("統合生測深点", "Merged raw soundings")
            title += f' {entry["slot"] + 1}'
            units = bi("点", " points")
        else:
            title = bi("統合水位表", "Merged water levels")
            units = bi("時刻", " times")
        prefix = f'{title} ({entry["rows"]:,}{units})  '
        suffix = "  " + short
        # Open the provider as read-only too, so filtering a view cannot
        # switch the GeoPackage journal mode and invalidate its checksum.
        options = QgsVectorLayer.LayerOptions()
        options.forceReadOnly = True
        # Older QGIS versions forget forceReadOnly after project reload.
        # Persist the read-only option on these immutable snapshots.
        uri = str(gp)
        driver = ogr.GetDriverByName("GPKG")
        if "NOLOCK" in (driver.GetMetadataItem("DMD_OPENOPTIONLIST") or ""):
            uri += "|option:NOLOCK=YES"
        layer = QgsVectorLayer(
            uri, prefix + info["date"] + suffix, "ogr", options
        )
        if not layer.isValid() or layer.featureCount() != entry["rows"]:
            raise ValueError(_t("元データとの対応が切れています。"))
        layers.tag(layer, dict(m, info=info), role, i)
        layer.setCustomProperty("bathyassist/merged", role)
        if not raw:
            layer.setCustomProperty("bathyassist/datum", m["water"]["datum"])
            layer.setCustomProperty(
                "bathyassist/waterMode", entry["settings"]["mode"]
            )
        st.remember(layer, [info], suffix, 0, prefix)
        project.addMapLayer(layer, False)
        created.append(layer)
        node = group.addLayer(layer)
        if raw and m["surveys"][entry["slot"]].get("points"):
            node.setItemVisibilityChecked(False)


def _binding(layer):
    from qgis.core import QgsVectorLayer
    from . import layers

    if (
        not isinstance(layer, QgsVectorLayer)
        or not layer.isValid() or layer.isEditable()
        or layer.subsetString() or layer.providerType() != "ogr"
    ):
        raise ValueError(_t("取込レイヤのリンク・編集・フィルタを確認してください。"))
    path = Path(layer.source().split("|")[0])
    root = path.parent.parent
    m = w.manifest(root / "manifest.json")
    role = layers.role(layer)
    index = int(layer.customProperty("bathyassist/index", -1))
    entries = m.get("merged_inputs", [])
    if (
        not 0 <= index < len(entries)
        or role not in ("water", "raw")
        or role != entries[index]["role"]
        or role != layer.customProperty("bathyassist/merged")
        or layer.customProperty("bathyassist/run") != m["run_id"]
        or w.resolve(root, m, entries[index]["view"]) != path
        or layer.featureCount() != entries[index]["rows"]
    ):
        raise ValueError(_t("元データとの対応が切れています。"))
    if role == "raw" and layer.crs().authid() != "EPSG:4326":
        raise ValueError(_t("測点CRSが変更されました。"))
    entry = entries[index]
    return root, dict(m, info=entry["info"], role=role), entry


def original(layer):
    """Recover the inputs in selection order for a fresh 02 / 07 run."""
    root, m, entry = _binding(layer)
    return _verified(root, m, entry), m


def raw_source(layer):
    """Raw-only tools use the canonical joined survey with track breaks."""
    root, m, entry = _binding(layer)
    if entry["role"] != "raw":
        raise ValueError(_t("元データとの対応が切れています。"))
    _verified(root, m, entry)
    return root / entry["source"], m
