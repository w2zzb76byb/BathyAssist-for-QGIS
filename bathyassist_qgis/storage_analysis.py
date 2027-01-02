"""Storage outputs within the normal atomic area analysis transaction."""

import csv
from dataclasses import replace
import json
import math

import numpy as np

from .engine import core, storage, surface as sf
from .i18n import bi


def check(spec, datum, reused=False):
    if not datum or not datum.strip():
        raise ValueError(bi(
            "貯水容量には水位と地形に共通の高さ基準名を入力してください。",
            "Enter the vertical datum shared by water and bed elevations.",
        ))
    if reused and spec.get("variants"):
        raise ValueError(bi(
            "保存面では再補間できません。格子・補間の比較を外すか、"
            "元の補正測点を選んでください。",
            "Saved surfaces cannot be regridded. Disable the grid comparison "
            "or select corrected soundings.",
        ))
    ll = spec.get("seed_ll")
    if ll is not None and not (
        len(ll) == 2 and -90 <= ll[0] <= 90 and -180 <= ll[1] <= 180
    ):
        raise ValueError(bi(
            "湛水起点にはWGS84の緯度・経度を指定してください。",
            "Specify WGS84 latitude and longitude for the inundation seed.",
        ))
    u = spec.get("uncertainty", 0.0)
    if not math.isfinite(u) or u < 0:
        raise ValueError(bi(
            "鉛直変動幅には0以上の値を指定してください。",
            "Use a nonnegative vertical offset.",
        ))
    return storage.levels(
        spec["low"], spec["high"], spec["step"], spec["target"]
    )


def _seed(point, xy, shape, h):
    if point is None:
        return None
    col, row = (math.floor((x - y) / h + 0.5)
                for x, y in zip(point, xy[0]))
    if not 0 <= row < shape[0] or not 0 <= col < shape[1]:
        raise ValueError(bi(
            "湛水起点が格子範囲外です。水域内の点を選んでください。",
            "Inundation seed outside the grid. Choose a point in the basin.",
        ))
    return row, col


def _run(product, opt, spec, point, cancel):
    xy, shape, beds, mask, _ = product
    return storage.calculate(
        [z.reshape(shape) for z in beds], mask.reshape(shape), opt.h,
        low=spec["low"], high=spec["high"], step=spec["step"],
        target=spec["target"], uncertainty=spec.get("uncertainty", 0.0),
        seed=_seed(point, xy, shape, opt.h), cancel=cancel,
    )


def _water(survey, cancel):
    """Observed water elevations only. Reference EL is not a shoreline."""
    low, high = math.inf, -math.inf
    with open(survey.path, encoding="utf-8-sig", newline="") as f:
        rows = csv.DictReader(f)
        if "water_level_el_m" not in rows.fieldnames:
            return None
        for i, row in enumerate(rows):
            if not i % 4096 and cancel():
                raise ValueError(bi("中断", "Cancelled"))
            if (row["water_coverage"] != "in_range"
                    or row["gps_valid"] != "1" or row["depth_valid"] != "1"
                    or row["review_depth_flag"] != "0"):
                continue
            try:
                value = float(row["water_level_el_m"])
            except (TypeError, ValueError):
                continue
            if math.isfinite(value):
                low = min(low, value)
                high = max(high, value)
    return [low, high] if low <= high else None


def _compact(info):
    result = {k: v for k, v in info.items()
              if k not in ("series", "comparison", "levels_m")}
    result["levels_count"] = len(info["levels_m"])
    result["series"] = [
        {k: v for k, v in s.items() if not isinstance(v, list)}
        for s in info["series"]
    ]
    if info["comparison"]:
        result["comparison"] = {
            k: v for k, v in info["comparison"].items()
            if not isinstance(v, list)
        }
    return result


def _table(info):
    rows = []
    for i, level in enumerate(info["levels_m"]):
        row = dict(level_m=level)
        for name, series in zip("AB", info["series"]):
            for key in ("area_m2", "volume_m3", "area_min_m2", "area_max_m2",
                        "volume_min_m3", "volume_max_m3"):
                row[name + "_" + key] = series[key][i]
        if info["comparison"]:
            for key in ("loss_m3", "loss_pct"):
                row[key] = info["comparison"][key][i]
        rows.append(row)
    return rows


def _changes(meta, product, wet, h):
    """Decompose loss into common submerged bed change and footprint change."""
    za, zb = [z.reshape(wet[0].shape) for z in product[2]]
    a, b = wet
    both = a & b
    old, new = a & ~b, b & ~a
    cell = meta["settings"]["h"] ** 2
    bed = meta["selected_summary"]
    return dict(
        both_wet_m2=int(both.sum()) * cell,
        both_wet_bed_rise_m3=float(np.sum(zb[both] - za[both])) * cell,
        only_A_wet_m2=int(old.sum()) * cell,
        only_A_water_m3=float(np.sum(h - za[old])) * cell,
        only_B_wet_m2=int(new.sum()) * cell,
        only_B_water_m3=float(np.sum(h - zb[new])) * cell,
        area_analysis_threshold_m=bed["epsilon_m"],
        area_analysis_net_bed_change_m3=bed["net_m3"],
        area_analysis_common_m2=bed["common_m2"],
    )


def _scenario(name, opt, info=None, reason=""):
    row = dict(case=name, method=opt.method, cell_m=opt.h,
               shift_m=opt.shift, status="skipped", support_m2=None)
    for side in "AB":
        for field in ("target_m2", "target_m3", "active_m3"):
            row[side + "_" + field] = None
    row["loss_m3"] = None
    row["reason"] = reason
    if info:
        row.update(status="computed", support_m2=info["support_m2"])
        for side, series in zip("AB", info["series"]):
            for key in ("target_m2", "target_m3", "active_m3"):
                row[side + "_" + key] = series[key]
        if info["comparison"]:
            row["loss_m3"] = info["comparison"]["target_loss_m3"]
    return row


def _variants(opt, info, spec, project, point, cancel):
    """Re-use the geographic seed, never silently switch to another pool."""
    rows = [_scenario("base", opt, info)]
    data = [sf.read_area(s, project.origin) for s in project.surveys]
    method = "IDW" if opt.method == "TIN" else "TIN"
    for name, other in (
        ("interpolation", replace(opt, method=method)),
        ("double_cell", replace(opt, h=2 * opt.h)),
        ("half_shift", replace(opt, shift=opt.shift + opt.h / 2)),
    ):
        if cancel():
            raise ValueError(bi("中断", "Cancelled"))
        try:
            grid = sf.grid(data, other, project.outer, project.holes, cancel)
            comparison, _ = _run(grid, other, spec, point, cancel)
            rows.append(_scenario(name, other, comparison))
            del grid
        except ValueError as exc:
            if cancel():
                raise
            rows.append(_scenario(name, other, reason=str(exc)))
    return rows


def write(folder, meta, product, project, opt, spec, evidence, cancel):
    """Calculate only over the actual bed product, before display or minLoD."""
    check(spec, meta["datum"], meta["reused"])
    folder.mkdir()
    xy, shape, _, _, _ = product
    seed = spec.get("seed_ll")
    if seed is not None and (
        abs(seed[0] - project.origin[0]) > 1
        or abs(seed[1] - project.origin[1]) > 90
    ):
        raise ValueError(bi(
            "湛水起点と原点が離れすぎています。",
            "Inundation seed too far from the origin.",
        ))
    point = core.to_xy([seed], project.origin)[0] if seed is not None else None
    info, wet = _run(product, opt, spec, point, cancel)
    r, c = info["seed_rc"]
    centre = xy[r * shape[1] + c]
    ll = sf.geographic(centre.reshape(1, 2), project.origin)[0].tolist()
    info.update(
        schema="bathyassist-storage-1", plugin_version=meta["plugin_version"],
        dates=[s.date for s in project.surveys], datum=meta["datum"],
        evidence_provided=bool(evidence.strip()),
        origin_lat_lon=project.origin, seed_input_lat_lon=seed,
        seed_cell_lat_lon=ll, grid_shape=list(shape),
        source_sha256=[s.sha256 for s in project.surveys],
        method=opt.method, settings=meta["settings"],
        explicit_boundary=bool(project.outer), exclusions=len(project.holes),
        edge_policy=meta["edge_policy"], reused=meta["reused"],
        provisional=not (project.outer and evidence.strip()),
        rule="Horizontal H in bed datum. Shared finite cells, local EN "
             "centres, full h². Four-neighbour seed paths through z < H. "
             "V = sum((H-z) h²), A = count h². Active = V(high)-V(low). "
             "Loss = V(A)-V(B), percent only if V(A)>0. No minLoD filter.",
        interpretation="Supported terrain only. Disconnected hollows, "
                       "holes and unknown ground excluded. Instantaneous "
                       "equilibrium, no hydraulic routing or retention. "
                       "Uniform vertical shifts are sensitivity scenarios, "
                       "not confidence limits. Grid scenarios may differ "
                       "in support. See ../metadata.json for domain.",
    )
    for survey, series in zip(project.surveys, info["series"]):
        levels = _water(survey, cancel)
        series["observed_water_range_m"] = levels
        series["above_observed"] = (
            info["levels_m"][-1] > levels[1] if levels else None
        )
        series["dry_seed_warning"] = bool(
            series["target_m2"] == 0 and series["disconnected_m2"] > 0
        )
        if (series["touch_upper_scenario"] or series["dry_seed_warning"]
                or series["above_observed"] is not False):
            info["provisional"] = True
    if info["comparison"]:
        changes = _changes(meta, product, wet, info["target_m"])
        info["target_change"] = changes
        sf.table(folder / "target_change.csv", [changes])
    sf.table(folder / "summary.csv", [
        dict(survey=side, target_m=info["target_m"],
             low_m=info["low_m"], high_m=info["high_m"],
             provisional=info["provisional"],
             **{k: v for k, v in s.items() if not isinstance(v, list)})
        for side, s in zip("AB", info["series"])
    ])
    if spec.get("variants"):
        scenarios = _variants(
            opt, info, spec, project,
            centre if point is None else point, cancel,
        )
        info["scenarios"] = scenarios
        sf.table(folder / "sensitivity.csv", scenarios)
    if cancel():
        raise ValueError(bi("中断", "Cancelled"))
    if spec.get("extent", True):
        from . import storage_extent

        info["features"] = storage_extent.save(
            folder, xy, project.origin, opt.h, wet, info, cancel
        )
    if spec.get("charts", True):
        from . import storage_report

        storage_report.save(folder, info)
        info["charts"] = True
    sf.table(folder / "curves.csv", _table(info))
    (folder / "storage.json").write_text(
        json.dumps(info, indent=2, ensure_ascii=False, allow_nan=False),
        encoding="utf8",
    )
    return _compact(info)
