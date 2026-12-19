"""File contracts and transactions. Worker code has no project or GUI
objects."""

from .i18n import tr as _t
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
from . import analysis as a
from .engine import core, surface as sf, correction19 as c

VERSION = "0.11.0"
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


def describe(
    path, raw=False, zone="+09:00", clock=0, water=None, sound=False
):
    tz = c.parse_timezone(zone)[0]
    if raw:
        items = c._read_raw_csv(Path(path), round(clock * 1000), tz, sound)[
            1
        ]
        rows = [
            dict(
                latitude=y,
                longitude=x,
                time_aligned_unix_ms=t,
                time_unix_ms=o,
                gps_valid=int(c._is_valid_xy(y, x)),
                depth_valid=int(z > 0),
            )
            for _, y, x, z, _, o, t, _ in items
        ]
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
    if not rows:
        raise ValueError(_t("測点がありません。"))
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
                    if not raw and r["water_coverage"] != "in_range"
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
        else:
            inside = r["water_coverage"] == "in_range"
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
                and num("reference_el_m")
            )
    affected = 0
    if raw and water and water.get("gaps"):
        arr = np.sort(times)
        affected = sum(
            int(arr.searchsorted(b) - arr.searchsorted(a, "right"))
            for a, b in water["gaps"]
        )
    return dict(
        categories=categories,
        gap_rows=affected,
        raw=raw,
        **dates(times, tz),
        original=dates(original, tz),
        zone=zone,
        total=len(rows),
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
        missing_time=len(rows) - len(times),
        sha256=sha(path),
    )


def point_file(csvfile, path, cancel):
    crs = osr.SpatialReference()
    crs.ImportFromEPSG(4326)
    crs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    ds = ogr.GetDriverByName("GPKG").CreateDataSource(str(path))
    layer = ds.CreateLayer("soundings", crs, ogr.wkbPoint)
    with csvfile.open(encoding="utf-8-sig", newline="") as src:
        rows = csv.DictReader(src)
        names = rows.fieldnames
        types = []
        for k in names:
            typ = (
                ogr.OFTInteger64
                if k in (
                    "source_row",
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
            if layer.CreateField(ogr.FieldDefn(k, typ)):
                raise ValueError(_t("属性列を保存できません。"))
            types.append(typ)
        layer.StartTransaction()
        for n, r in enumerate(rows, 1):
            if n % 1000 == 1 and cancel():
                raise ValueError(_t("中断"))
            f = ogr.Feature(layer.GetLayerDefn())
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
            if r["gps_valid"] == "1" and r["latitude"] and r["longitude"]:
                y, x = map(float, (r["latitude"], r["longitude"]))
                if c._is_valid_xy(y, x):
                    g = ogr.Geometry(ogr.wkbPoint)
                    g.AddPoint_2D(x, y)
                    f.SetGeometry(g)
            if layer.CreateFeature(f):
                raise IOError(_t("測点の保存失敗"))
        if layer.CommitTransaction():
            raise IOError(_t("測点確定失敗"))
    f = layer = ds = None
    ds = ogr.Open(str(path))
    if not ds or ds.GetLayer().GetFeatureCount() != n:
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
        (x / "manifest.json").is_file() and x.name.startswith(("BathyAssist_", "RiverXS_"))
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
    **kw,
):
    start = perf_counter()
    root = validate(parent)
    runid = uuid.uuid4().hex[:10]
    paths = list(map(Path, paths))
    hashes = [sha(p) for p in paths]
    if len(set(hashes)) != len(paths):
        raise ValueError(_t("同一データです。"))
    if expected and hashes + ([sha(water)] if water else []) != expected:
        raise ValueError(
            _t("確認後に入力が変わりました。再確認してください。")
        )
    opts = dict(correction or {})
    opts.setdefault("version", 1)
    opts["zone"] = zone
    raw = mode in ("batch", "correct")
    if mode == "batch" and not water:
        raise ValueError(_t("水位Excelが必要です。"))
    revision = kw.pop("revision05", None)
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
        if raw:
            progress(_t("水位補正"))
            m.update(
                correction=opts,
                engine="3.1.19",
                water_method=(
                    ("linear" if opts["version"] == 1 else "previous")
                    if water
                    else "time-only"
                ),
            )
            m["water"] = water_info(water, zone) if water else None
            files = a.correct(paths, water, stage / "correction", **opts)
        else:
            files = paths
        if cancel():
            raise ValueError(_t("中断"))
        full = []
        labels = []
        for i, p in enumerate(files or paths):
            progress(_t("全件スナップショット"))
            item = describe(p, not files, zone, opts.get("clock", 0))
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
                if raw or mode in ("import", "demo"):
                    gp = sub / (tag + "_points.gpkg")
                    point_file(dst, gp, cancel)
                    item["points"] = gp.relative_to(stage).as_posix()
            m["surveys"].append(item)
        tag = "_to_".join(labels)
        m["tag"] = tag
        if mode not in ("correct", "import"):
            kw["dates"] = [s["date"] for s in m["surveys"]]
            area = stage / "area"
            meta = a.compute(
                area,
                full,
                cancel=cancel,
                progress=progress,
                persist=True,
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
        if hashes != [sha(p) for p in paths] or (
            water and m["water"]["sha256"] != sha(water)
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
        if cancel():
            raise ValueError(_t("中断"))
        stage.rename(dest)
    return dest, m


@policy.scoped
def ingest(
    parent, path, role, zone, cancel=lambda: False, method="unknown"
):
    """Stage immutable raw or water originals and a read-only GIS view."""
    root = validate(parent)
    path = Path(path)
    stamp_id = uuid.uuid4().hex[:10]
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        stage = Path(tmp) / "new"
        stage.mkdir()
        raw = role == "raw"
        info = describe(path, True, zone) if raw else water_info(path, zone)
        tag = info["date"].replace("-", "")
        src = stage / (tag + ("_sonar.csv" if raw else "_water.xlsx"))
        shutil.copyfile(path, src)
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
                for row in c._read_raw_csv(src, 0, tz)[1]:
                    wr.writerow([*row, int(c._is_valid_xy(*row[1:3]))])
            point_file(flat, gp, cancel)
            flat.unlink()
        else:
            rows = c.read_water_xlsx(src, tz=tz, time_col=col)
            ds = ogr.GetDriverByName("GPKG").CreateDataSource(str(gp))
            layer = ds.CreateLayer("water", None, ogr.wkbNone)
            fields = [
                ("time_unix_ms", ogr.OFTInteger64),
                (col, ogr.OFTString),
                ("upstream_level_m", ogr.OFTReal),
                ("water_level_el_m", ogr.OFTReal),
            ]
            for k, t in fields:
                layer.CreateField(ogr.FieldDefn(k, t))
            for row in rows:
                f = ogr.Feature(layer.GetLayerDefn())
                for k, t in fields:
                    if row[k] is not None:
                        f.SetField(k, row[k])
                if layer.CreateFeature(f):
                    raise IOError(_t("観測表の保存失敗"))
            f = layer = ds = None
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
            files={src.name: sha(src), gp.name: sha(gp)},
        )
        a.save(stage / "manifest.json", m)
        (stage / "manifest.sha256").write_text(
            sha(stage / "manifest.json"), encoding="ascii"
        )
        dest = root / ("BathyAssist_" + tag + "_" + stamp_id)
        if dest.exists() or dest.is_symlink():
            raise ValueError(_t("保存先重複"))
        if cancel():
            raise ValueError(_t("中断"))
        stage.rename(dest)
    return dest, m
