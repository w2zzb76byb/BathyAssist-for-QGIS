"""File contracts and transactions. Worker code has no project or GUI
objects."""

from .i18n import tr as _t, bi
import csv
import datetime as dt
import json
import math
import shutil
import tempfile
import uuid
from pathlib import Path
from time import perf_counter
from dataclasses import replace
import numpy as np
from osgeo import ogr, osr
from .engine import policy
from . import xyz_import as xyz
from . import analysis as a, water_merge as wm, survey_merge as sm
from .engine import core, surface as sf, correction19 as c

VERSION = "0.22.0-dev6"
REQUIRED = (
    "latitude longitude gps_valid depth_valid water_coverage"
    " review_depth_flag reference_el_m bed_el_m_provisional source_row"
    .split()
)
sha = core.sha_file


def read(p):
    return json.loads(p.read_text(encoding="utf-8-sig"))


def manifest(path):
    p = Path(path)
    m = read(p)
    stamp = p.with_name("manifest.sha256")
    if m.get("schema_version", 2) >= 3 or stamp.exists():
        if (
            not stamp.is_file()
            or stamp.is_symlink()
            or stamp.read_text("ascii").strip() != sha(p)
        ):
            raise ValueError(
                _t(
                    "解析記録が変更されています。元の成果一式を確認してください。"
                )
            )
    return m


def stamp(t, tz):
    return (
        (
            dt.datetime(1970, 1, 1, tzinfo=dt.timezone.utc)
            + dt.timedelta(milliseconds=int(t))
        )
        .astimezone(tz)
        .isoformat(timespec="milliseconds")
    )


def dates(times, tz):
    if not times:
        return dict(date="unknown-date", local=[], utc=[])
    t = min(times), max(times)
    local = [stamp(i, tz) for i in t]
    return dict(
        date="~".join(dict.fromkeys(i[:10] for i in local)),
        local=local,
        utc=[stamp(i, dt.timezone.utc) for i in t],
    )


def water_info(path, zone):
    tz, _, col = c.parse_timezone(zone)
    if isinstance(path, wm.WaterSet):
        path = wm.load(path, zone)
    if isinstance(path, wm.Merged):
        t = [r["time_unix_ms"] for r in path.observations]
        steps = np.diff(t) / 1000
        return dict(
            **path.audit, **dates(t, tz), bounds=[t[0], t[-1]],
            typical=float(np.median(steps)),
            intervals_s=sorted(set(steps.tolist())),
        )
    w = c.read_water_xlsx(Path(path), tz=tz, time_col=col)
    t = [r["time_unix_ms"] for r in w]
    intervals = np.diff(t) / 1000
    typical = float(np.median(intervals))
    gaps = [[a, b] for a, b in zip(t, t[1:]) if b - a > typical * 1500]
    return dict(
        typical=typical,
        gaps=gaps,
        **dates(t, tz),
        rows=len(t),
        bounds=[t[0], t[-1]],
        elevation=w[0]["water_level_el_m"] is not None,
        intervals_s=sorted(set((b - a) / 1000 for a, b in zip(t, t[1:]))),
        sha256=sha(path),
    )


def describe_group(paths, zone, clock=0, water=None, sound=False,
                   collector=None):
    """Run the actual merge for preview, without retaining data on cancel."""
    with tempfile.TemporaryDirectory() as tmp:
        group = sm.prepare(
            sm.Group(tuple(paths)), Path(tmp) / "survey.csv", zone,
            clock, sound,
        )
        info = describe(group.path, True, zone, clock, water, sound, collector)
        for key in ("source_count", "duplicate_rows", "segment_count",
                    "source_hashes"):
            info[key] = group.audit[key]
        return info


def _group_raw(paths, hashes, sizes, stage, opts, cancel):
    """Build one time series per user-confirmed survey, never across slots."""
    sources, records, prepared = {}, {}, []
    start = 0
    for slot, count in enumerate(sizes):
        end = start + count
        group = paths[start:end]
        if count == 1:
            prepared.append(group[0])
        else:
            prefix = f"merged_{slot+1:02d}"
            item = sm.prepare(
                sm.Group(tuple(group)), stage / (prefix + ".csv"),
                opts["zone"], opts.get("clock", 0), opts.get("sound", False),
                cancel,
            )
            audit = item.audit
            if audit["source_hashes"] != hashes[start:end]:
                raise ValueError(_t("入力変更を検出"))
            audit.update(
                mapping=prefix + "_rows.csv", raw=prefix + ".csv",
                input_slot=slot + 1,
            )
            sm.save_mapping(stage / audit["mapping"], item)
            sources[item.path.resolve()] = {
                r["source_row"]: r for r in item.mapping if not r["duplicate"]
            }
            if len(sources[item.path.resolve()]) != audit["rows"]:
                raise ValueError(_t("入力変更を検出"))
            records[slot] = audit
            prepared.append(item.path)
        start = end
    if len({sha(p) for p in prepared}) != len(prepared):
        raise ValueError(_t("同一データです。"))
    return prepared, sources, records


def describe(
    path, raw=False, zone="+09:00", clock=0, water=None, sound=False,
    collector=None,
):
    return _describe(path, raw, zone, clock, water, sound, collector)[0]


def _describe(path, raw, zone, clock=0, water=None, sound=False,
              collector=None):
    """Return the public summary and, for ingest only, the same raw records."""
    tz = c.parse_timezone(zone)[0]
    items = None
    if raw:
        items = c._read_raw_csv(Path(path), round(clock * 1000), tz, sound)[
            1
        ]
        rows = (
            dict(
                latitude=y,
                longitude=x,
                time_aligned_unix_ms=t,
                time_unix_ms=o,
                gps_valid=int(c._is_valid_xy(y, x)),
                depth_valid=int(z > 0),
            )
            for _, y, x, z, _, o, t, _ in items
        )
    else:
        with Path(path).open(encoding="utf-8-sig", newline="") as f:
            r = csv.DictReader(f)
            names = r.fieldnames or []
            if len(set(names)) != len(names) or not set(REQUIRED) <= set(
                names
            ):
                raise ValueError(
                    _t("全件CSVの列・品質フラグを確認してください。")
                )
            rows = list(r)
    total = len(items) if raw else len(rows)
    if not total:
        raise ValueError(_t("測点がありません。"))
    external = None if raw else xyz.inspect_rows(rows)
    times = []
    original = []
    xy = []
    refs = set()
    outside = review = success = usable = missing = 0
    categories = {}
    for r in rows:
        if r.get("time_aligned_unix_ms") not in (None, ""):
            times.append(int(r["time_aligned_unix_ms"]))
        if r.get("time_unix_ms") not in (None, ""):
            original.append(int(r["time_unix_ms"]))
        try:
            y, x = float(r["latitude"]), float(r["longitude"])
            gps = str(r["gps_valid"]) == "1" and c._is_valid_xy(y, x)
        except (TypeError, ValueError):
            gps = False
        if gps:
            xy.append((y, x))
        key = (
            "GPS無効"
            if not gps
            else (
                "水深無効"
                if str(r["depth_valid"]) != "1"
                else (
                    "水位対象外"
                    if not raw and not external
                    and r["water_coverage"] != "in_range"
                    else (
                        "要確認"
                        if not raw and r["review_depth_flag"] != "0"
                        else "通常"
                    )
                )
            )
        )
        categories[key] = categories.get(key, 0) + 1
        valid = str(r["depth_valid"]) == "1"
        if raw:
            if (
                water
                and not water["bounds"][0]
                <= times[-1]
                <= water["bounds"][1]
            ):
                outside += 1
            usable += int(gps and valid)
            if collector and gps and valid:
                collector.sample(times[-1])
        else:
            inside = bool(external) or r["water_coverage"] == "in_range"
            outside += int(not inside)
            review += int(r["review_depth_flag"] != "0")

            def num(k):
                try:
                    return math.isfinite(float(r.get(k)))
                except (ValueError, TypeError):
                    return False

            if num("reference_el_m"):
                refs.add(float(r["reference_el_m"]))
            success += int(num("depth_ref_m") and inside and valid)
            if not num("bed_el_m_provisional"):
                missing += 1
            usable += int(
                gps
                and valid
                and inside
                and r["review_depth_flag"] == "0"
                and num("bed_el_m_provisional")
                and (bool(external) or num("reference_el_m"))
            )
    affected = 0
    if raw and water and water.get("gaps"):
        arr = np.sort(times)
        affected = sum(
            int(arr.searchsorted(b) - arr.searchsorted(a, "right"))
            for a, b in water["gaps"]
        )
    from collections import Counter
    reasons = (Counter(items.reasons.values()) if raw else
               Counter(r["coordinate_status"] for r in rows
                       if r.get("coordinate_status") not in (None, "", "ok")))
    period = dates(times, tz)
    if external and external["date"]:
        period["date"] = external["date"]
    return dict(
        **({"xyz": external} if external else {}),
        coordinate_issues=dict(reasons),
        categories=categories,
        gap_rows=affected,
        raw=raw,
        **period,
        original=dates(original, tz),
        zone=zone,
        total=total,
        gps=len(xy),
        duplicates=len(xy) - len(set(xy)),
        extent_lat_lon=(
            [list(map(min, zip(*xy))), list(map(max, zip(*xy)))]
            if xy
            else []
        ),
        outside=outside,
        review=review,
        success=success,
        usable=usable,
        missing_bed=missing,
        refs=sorted(refs),
        missing_time=total - len(times),
        sha256=sha(path),
    ), items


def point_file(csvfile, path, cancel):
    from .engine.observations import coordinates

    crs = osr.SpatialReference()
    crs.ImportFromEPSG(4326)
    crs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    with csvfile.open(encoding="utf-8-sig", newline="") as src:
        rows = csv.DictReader(src)
        names = rows.fieldnames
        if not names:
            raise ValueError(_t("測点がありません。"))
        types = []
        for k in names:
            typ = (
                ogr.OFTInteger64
                if k in (
                    "source_row",
                    "survey_source_id",
                    "source_csv_row",
                    "track_segment_id",
                    "gps_valid",
                    "depth_valid",
                    "review_depth_flag",
                    "same_xy_count",
                )
                or k.endswith("unix_ms")
                else (
                    ogr.OFTReal
                    if k.endswith(("_m", "_c", "_mps", "_seconds"))
                    or k in ("latitude", "longitude")
                    else ogr.OFTString
                )
            )
            types.append(typ)
        n = 0
        with a._gpkg_writer(
            path, "soundings", crs, ogr.wkbPoint, zip(names, types)
        ) as layer:
            for n, r in enumerate(rows, 1):
                if n % 1000 == 1 and cancel():
                    raise ValueError(_t("中断"))
                f = ogr.Feature(layer.GetLayerDefn())
                y, x, issue = coordinates(r["latitude"], r["longitude"])
                r["latitude"], r["longitude"] = y, x
                if issue != "ok" and r["gps_valid"] == "1":
                    r["gps_valid"] = "0"
                for j, (k, t) in enumerate(zip(names, types)):
                    v = r[k]
                    if v in (None, ""):
                        continue
                    if t == ogr.OFTInteger64:
                        v = int(v)
                    if t == ogr.OFTReal:
                        v = float(v)
                        if not math.isfinite(v):
                            continue
                    f.SetField(j, v)
                if r["gps_valid"] == "1":
                    g = ogr.Geometry(ogr.wkbPoint)
                    g.AddPoint_2D(x, y)
                    f.SetGeometry(g)
                if layer.CreateFeature(f):
                    raise IOError(_t("測点の保存失敗"))
            if not n:
                raise ValueError(_t("測点がありません。"))
    if a._saved_count(path) != n:
        raise IOError(_t("測点の再読込失敗"))


def validate(root, derived=False):
    root = Path(root)
    if (
        not root.is_dir()
        or any(p.is_symlink() for p in (root, *root.parents))
        or shutil.disk_usage(root).free < 128 * 1024**2
    ):
        raise ValueError(_t("保存先・空き容量を確認してください。"))
    if not derived and any(
        (x / "manifest.json").is_file()
        and x.name.startswith(("BathyAssist_", "RiverXS_"))
        for x in (root, *root.parents)
    ):
        raise ValueError(
            _t("解析成果の内部です。上位の作業ルートを指定してください。")
        )
    return root


def resolve(root, m, rel):
    p = root / rel
    if (
        not p.resolve().is_relative_to(root.resolve())
        or not p.is_file()
        or sha(p) != m["files"].get(rel)
    ):
        raise ValueError(
            _t(
                "成果の変更またはリンク切れ。元のフォルダ一式を復元し、"
                "01で再登録してください。"
            )
        )
    return p


def reuse(beds, meta, opt, project, ref):
    if len(beds) != 2 or len(project.surveys) != 2:
        raise ValueError(_t("保存面は2枚必要です。"))
    arrays = []
    reference_grid = None
    from .boundary_audit import saved_policy

    if len({saved_policy(bed["area"]) for _, bed, _ in beds}) != 1:
        raise ValueError(
            _t("保存面の境界線上の判定方式が異なるか未対応です。")
        )
    for (root, m, index), s in zip(beds, project.surveys):
        b = m["area"]
        if (
            b.get("allow_zero", False) != policy.zero.get()
            or b.get("inside_only", False) != policy.local.get()
            or not b["datum"]
            or b["datum"] != s.datum
            or b["reference_m"] != ref
            or b["origin"] != project.origin
            or b["outer"] != project.outer
            or b["holes"] != project.holes
            or b["gis_crs"] != "EPSG:4326"
            or b["engine_version"] != sf.__version__
            or replace(sf.Options(**b["settings"]), epsilon=0)
            != replace(opt, epsilon=0)
            or b["inputs"][index]["sha256"] != s.sha256
        ):
            raise ValueError(
                _t(
                    "河床面の基準・原点・領域・補間条件が不一致です。"
                    "補正済み点から共通格子を生成してください。"
                )
            )
        with np.load(
            resolve(root, m, m["cache"]), allow_pickle=False
        ) as arr:
            q, mask, z = arr["xy"], arr["mask"], arr["z"][index]
        shape = tuple(b["shape"])
        if (
            len(shape) != 2
            or min(shape) < 1
            or len(q) != math.prod(shape)
            or q.shape != (len(q), 2)
            or z.shape != (len(q),)
            or mask.shape != z.shape
            or mask.dtype != np.bool_
            or not np.isfinite(q).all()
            or np.isinf(z).any()
        ):
            raise ValueError(_t("保存格子の形状・値が不正です。"))
        if reference_grid is None:
            reference_grid = (shape, q, mask)
        else:
            ref_shape, ref_xy, ref_mask = reference_grid
            if (
                shape != ref_shape
                or not np.array_equal(q, ref_xy)
                or not np.array_equal(mask, ref_mask)
            ):
                raise ValueError(
                    _t(
                        "格子範囲・位置が異なります。04で元の補正済み点を選択してください。"
                    )
                )
        if np.any(np.isfinite(z) & ~mask):
            raise ValueError(_t("支持範囲の不整合"))
        arrays.append(z)
    from types import SimpleNamespace

    surfaces = [
        SimpleNamespace(xy=range(b["area"]["inputs"][i]["used_unique"]))
        for _, b, i in beds
    ]
    key = (
        sf.__version__,
        policy.zero.get(),
        policy.local.get(),
        beds[0][1]["area"].get("boundary_contact_m", 0.0),
        tuple((s.sha256, s.datum, s.mode) for s in project.surveys),
        ref,
        json.dumps([project.origin, project.outer, project.holes]),
        replace(opt, epsilon=0),
    )
    return dict(
        key=key,
        product=(q, shape, arrays, mask, surfaces),
        delta=arrays[1] - arrays[0],
        differences={},
    )


@policy.scoped
def run(
    parent,
    mode,
    paths,
    water=None,
    correction=None,
    zone="+09:00",
    method="area",
    parents=(),
    expected=None,
    cancel=lambda: False,
    progress=lambda s: None,
    survey_groups=None,
    xyz_mappings=None,
    xyz_context=None,
    xyz_expected=None,
    conversions=None,
    **kw,
):
    start = perf_counter()
    root = validate(parent)
    runid = uuid.uuid4().hex[:10]
    if conversions:
        conversions.verify()
    paths = list(map(Path, paths))
    hashes = [sha(p) for p in paths]
    if xyz_mappings is not None:
        counts = {"single": (1,), "area": (2,), "import": (1, 2)}
        if (len(paths) not in counts.get(mode, ()) or water or correction
                or method != "area" or kw.get("beds") or kw.get("qc_review")
                or len(xyz_mappings) != len(paths)
                or not any(xyz_mappings)):
            raise ValueError(_t("河床面には面測量が必要です。"))
        for m in xyz_mappings:
            if m and m.get("datum") != kw.get("datum"):
                raise ValueError(_t("高さ基準名が一致しません。"))
    if len(set(hashes)) != len(paths) and not xyz_mappings:
        raise ValueError(_t("同一データです。"))
    multi = isinstance(water, wm.WaterSet)
    if multi:
        if mode not in ("correct", "batch"):
            raise ValueError(_t("入力変更を検出"))
        if wm.check(water) != kw.get("datum", "").strip():
            raise ValueError(_t("高さ基準名が一致しません。"))
    confirmed = hashes + ([wm.digest(water, zone, cancel)] if water else [])
    if expected and confirmed != expected:
        raise ValueError(
            _t("確認後に入力が変わりました。再確認してください。")
        )
    opts = dict(correction or {})
    opts.setdefault("version", 1)
    opts["zone"] = zone
    raw = mode in ("batch", "correct")
    originals = paths
    sizes = (tuple(survey_groups) if survey_groups is not None
             else (1,) * len(paths))
    if (not sizes or any(type(n) is not int or n < 1 for n in sizes)
            or sum(sizes) != len(paths)
            or (survey_groups is not None and not raw)
            or (mode == "batch" and len(sizes) != 2)
            or (max(sizes) > 1 and opts["version"] not in (1, 2))):
        raise ValueError(bi(
            "測深CSVの組分けを確認してください。07には2調査が必要です。",
            "Check CSV grouping. Tool 07 requires two surveys.",
        ))
    merges = {}
    if mode == "batch" and not water:
        raise ValueError(_t("水位Excelが必要です。"))
    revision = kw.pop("revision05", None)
    review = kw.pop("qc_review", None)
    m = dict(
        allow_zero=policy.zero.get(),
        inside_only=policy.local.get(),
        schema_version=3,
        plugin_version=VERSION,
        run_id=runid,
        mode=mode,
        method=method,
        parents=list(parents),
        zone=zone,
        created_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
        raw_hashes=hashes,
        surveys=[],
        datum=kw.get("datum", ""),
        evidence=kw.get("evidence", ""),
        crs="EPSG:4326",
    )
    if revision:
        m["datum_revision"] = dict(
            revision,
            registered_utc=m["created_utc"],
            confirmed_utc=(
                m["created_utc"]
                if revision.get("confirmed", True)
                else None
            ),
        )
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        stage = Path(tmp) / "result"
        stage.mkdir()
        audits = {}
        if xyz_mappings:
            progress(sf.Step(bi("XYZ 座標変換", "XYZ conversion"), 1))
            files, audits = xyz.prepare(
                paths, xyz_mappings, stage, hashes, xyz_context, xyz_expected,
                cancel,
            )
            xyz.distinct(hashes, audits)
        elif raw:
            progress(sf.Step(_t("水位補正"), 1))
            m.update(
                correction=opts,
                engine="3.1.19" if opts["version"] else "3.1.16",
                water_method=(
                    ("previous" if opts["version"] == 2 else "linear")
                    if water
                    else "time-only"
                ),
            )
            series = wm.load(water, zone, cancel) if multi else water
            m["water"] = water_info(series, zone) if series else None
            if series and m["water"]["sha256"] != confirmed[-1]:
                raise ValueError(_t("入力変更を検出"))
            if multi:
                a.save(stage / "water_merge.json", m["water"])
            if max(sizes) > 1:
                paths, source_rows, merges = _group_raw(
                    originals, hashes, sizes, stage, opts, cancel,
                )
                m["survey_groups"] = list(sizes)
            if len(paths) > 2:
                m["individual_surveys"] = len(paths)
            files = a.correct(
                paths, series, stage / "correction", **opts,
                survey_sources=source_rows if merges else None,
            )
            if merges:
                # The correction engine numbers surveys chronologically.
                # Preserve both that ID and the user's input order.
                report = stage / "correction" / "processing_summary.json"
                summary = json.loads(report.read_text(encoding="utf8"))
                indices = {
                    row["raw_sha256"]: j
                    for j, row in enumerate(summary.get("files", [summary]), 1)
                }
                for slot, audit in merges.items():
                    audit["survey_index"] = indices[sha(paths[slot])]
                a.save(stage / "survey_merge.json", list(merges.values()))
        else:
            files = paths
        if cancel():
            raise ValueError(_t("中断"))
        if review is not None:
            if mode != "import" or len(paths) != 1:
                raise ValueError(_t("入力変更を検出"))
            from .review import split

            files, m["review"] = split(
                paths[0], stage, review, hashes[0], cancel
            )
        full = []
        labels = []
        for i, p in enumerate(files or paths):
            progress(sf.Step(_t("全件スナップショット"), 5+6*i/len(files or paths)))
            item = describe(p, not files, zone, opts.get("clock", 0))
            xyz.verify_datum(item, m["datum"], method)
            if i in audits:
                item["xyz_import"] = audits[i]
            tag = item["date"].replace("-", "")
            labels.append(tag)
            sid = uuid.uuid4().hex[:10]
            sub = stage / (tag + "_" + sid)
            sub.mkdir()
            item.update(
                survey_id=sid,
                dataset_id=sid,
                role="corrected_sounding" if files else "time_only",
            )
            if files:
                dst = sub / (tag + "_depth_corrected_all.csv")
                shutil.copyfile(p, dst)
                if sha(dst) != item["sha256"]:
                    raise ValueError(_t("CSVが処理中に変更されました。"))
                full.append(dst)
                item["csv"] = dst.relative_to(stage).as_posix()
                if item["gps"] and (
                    raw or mode in ("import", "demo") or i in audits
                ):
                    gp = sub / (tag + "_points.gpkg")
                    point_file(dst, gp, cancel)
                    item["points"] = gp.relative_to(stage).as_posix()
            if i in merges:
                item["survey_merge"] = merges[i]
            m["surveys"].append(item)
        if (any(s.get("xyz") for s in m["surveys"])
                and len(paths) not in {
                    "single": (1,), "area": (2,), "import": (1, 2),
                }.get(mode, ())):
            raise ValueError(_t("河床面には面測量が必要です。"))
        tag = ("_to_".join(labels) if len(labels) <= 2
               else f"{min(labels)}_{max(labels)}_{len(labels)}surveys")
        m["tag"] = tag
        if mode not in ("correct", "import"):
            if any(s.get("xyz") for s in m["surveys"]):
                xyz.check_pair(m["surveys"])
            kw["dates"] = [s["date"] for s in m["surveys"]]
            area = stage / "area"
            meta = a.compute(
                area,
                full,
                cancel=cancel,
                progress=progress,
                persist=True,
                zone=zone,
                **kw,
            )
            m["area"] = meta
            m["cache"] = "area/surface.npz"
            for f in list(area.iterdir()):
                if f.suffix in (".gpkg", ".csv"):
                    new = f.with_name(tag + "_" + f.name)
                    f.rename(new)
                    if f.suffix == ".gpkg":
                        m["grid"] = "area/" + new.name
                    if f.name == "sections.csv":
                        m["sections"] = "area/" + new.name
        progress(sf.Step(bi("保存内容の確認", "Verifying output"), 98))
        if hashes != [sha(p) for p in originals] or (
            water and confirmed[-1] != wm.digest(water, zone, cancel)
        ):
            raise ValueError(_t("入力変更を検出"))
        dest = root / f"BathyAssist_{tag}_{runid}"
        if raw:

            def relocate(value):
                if isinstance(value, list):
                    return [relocate(v) for v in value]
                if isinstance(value, dict):
                    return {k: relocate(v) for k, v in value.items()}
                if isinstance(value, str):
                    return value.replace(
                        str(stage.resolve()), str(dest.resolve())
                    )
                return value

            for f in stage.rglob("processing_summary.json"):
                a.save(f, relocate(read(f)))
        if multi or merges:
            from . import merged_layers

            merged_layers.save(stage, m, water, originals, sizes, cancel)
        if conversions:
            conversions.verify()
            m["input_conversions"] = conversions.records
        if mode == "demo":
            from .diagnostics import record

            record(stage)
        m["files"] = {
            f.relative_to(stage).as_posix(): sha(f)
            for f in stage.rglob("*")
            if f.is_file()
        }
        m["seconds"] = perf_counter() - start
        a.save(stage / "manifest.json", m)
        (stage / "manifest.sha256").write_text(
            sha(stage / "manifest.json"), encoding="ascii"
        )
        if cancel():
            raise ValueError(_t("中断"))
        if dest.exists() or dest.is_symlink():
            raise ValueError(_t("保存先の衝突"))
        stage.rename(dest)
    return dest, m


@policy.scoped
def ingest(
    parent,
    path,
    role,
    zone,
    cancel=lambda: False,
    method="unknown",
    mapping=None,
    expected=None,
):
    """Stage immutable raw or water originals and a read-only GIS view."""
    root = validate(parent)
    path = Path(path)
    if role not in ("raw", "water"):
        raise ValueError(_t("入力変更を検出"))
    source_path = path
    source_hash = expected if mapping is not None else sha(path)
    if not source_hash or (expected is not None and expected != source_hash):
        raise ValueError(_t("入力変更を検出"))
    stamp_id = uuid.uuid4().hex[:10]
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        stage = Path(tmp) / "new"
        stage.mkdir()
        raw = role == "raw"
        audit = {}
        if mapping is not None:
            from .import_tools import normalize
            if (mapping["type"] == "csv") != raw:
                raise ValueError(_t("入力変更を検出"))
            original = stage / ("original" + path.suffix.lower())
            from .input_files import extensions

            if path.suffix.lower() not in extensions(raw):
                raise ValueError(_t("入力変更を検出"))
            shutil.copyfile(path, original)
            if (
                not expected
                or sha(original) != expected
                or sha(path) != expected
            ):
                raise ValueError(_t("入力変更を検出"))
            path = Path(tmp) / ("normalized.csv" if raw else "normalized.xlsx")
            audit = dict(
                mapping=mapping,
                original=original.name,
                original_sha256=expected,
                conversion=normalize(original, path, mapping, zone, cancel),
            )
            if cancel():
                raise ValueError(_t("中断"))
        else:
            # Snapshot before parsing so metadata and
            # geometry see identical bytes.
            path = Path(tmp) / ("snapshot.csv" if raw else "snapshot.xlsx")
            shutil.copyfile(source_path, path)
            if sha(path) != source_hash:
                raise ValueError(_t("取込中の変更"))
        if raw:
            info, items = _describe(path, True, zone)
        else:
            info = water_info(path, zone)
        if raw and mapping is not None:
            # Invalid numbers are blanked in the normalized CSV. Report the
            # original reasons without ever writing those strings as numbers.
            issues = audit["conversion"].pop("coordinate_issues")
            if sum(issues.values()) != info["total"] - info["gps"]:
                raise ValueError(_t("入力変更を検出"))
            info["coordinate_issues"] = issues
        tag = info["date"].replace("-", "")
        src = stage / (tag + ("_sonar.csv" if raw else "_water.xlsx"))
        path.rename(src)
        if sha(src) != info["sha256"]:
            raise ValueError(_t("取込中の変更"))
        gp = stage / (tag + "_" + role + ".gpkg")
        tz, _, col = c.parse_timezone(zone)
        if raw:
            flat = stage / "raw.csv"
            with flat.open("w", encoding="utf-8-sig", newline="") as f:
                wr = csv.writer(f)
                wr.writerow(
                    "source_row latitude longitude depth_raw_m"
                    " temperature_c time_unix_ms time_aligned_unix_ms"
                    " time_local gps_valid".split()
                )
                for i, row in enumerate(items):
                    if i % 1024 == 0 and cancel():
                        raise ValueError(_t("中断"))
                    wr.writerow([*row, int(c._is_valid_xy(*row[1:3]))])
            del items
            point_file(flat, gp, cancel)
            flat.unlink()
        else:
            rows = c.read_water_xlsx(src, tz=tz, time_col=col)
            fields = [
                ("time_unix_ms", ogr.OFTInteger64),
                (col, ogr.OFTString),
                ("upstream_level_m", ogr.OFTReal),
                ("water_level_el_m", ogr.OFTReal),
            ]
            with a._gpkg_writer(
                gp, "water", None, ogr.wkbNone, fields
            ) as layer:
                for i, row in enumerate(rows):
                    if i % 1000 == 0 and cancel():
                        raise ValueError(_t("中断"))
                    f = ogr.Feature(layer.GetLayerDefn())
                    for k, t in fields:
                        if row[k] is not None:
                            f.SetField(k, row[k])
                    if layer.CreateFeature(f):
                        raise IOError(_t("観測表の保存失敗"))
            if a._saved_count(gp) != len(rows):
                raise IOError(_t("観測表の保存失敗"))
        m = dict(
            role=role,
            method=method,
            zone=zone,
            tag=tag,
            run_id=stamp_id,
            allow_zero=policy.zero.get(),
            inside_only=policy.local.get(),
            schema_version=3,
            plugin_version=VERSION,
            source=src.name,
            view=gp.name,
            info=info,
            files={x.name: sha(x) for x in stage.iterdir() if x.is_file()},
            **audit,
        )
        a.save(stage / "manifest.json", m)
        (stage / "manifest.sha256").write_text(
            sha(stage / "manifest.json"), encoding="ascii"
        )
        dest = root / ("BathyAssist_" + tag + "_" + stamp_id)
        if sha(source_path) != source_hash:
            raise ValueError(_t("取込中の変更"))
        if dest.exists() or dest.is_symlink():
            raise ValueError(_t("保存先重複"))
        if cancel():
            raise ValueError(_t("中断"))
        stage.rename(dest)
    return dest, m
