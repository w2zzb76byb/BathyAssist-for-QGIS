"""Conservative, reviewable track segmentation. No relocation or
height-based selection."""

from __future__ import annotations
from ..i18n import tr as _t
import numpy as np
from .core import (
    coordinate_mask,
    to_xy,
    isolation_flags,
    inside_region,
    vertical_values,
    local_stats,
)

# Thresholds are explicit heuristics, not instrument accuracy or surveyed
# boundaries.
METHOD = "reference_seeded_passes_v1"


def split_turns(s, delta):
    (
        "Disjoint consecutive candidate passes; reversal requires a "
        "delta-m excursion."
    )
    if not len(s):
        return []
    start = hi = lo = ext = 0
    direction = 0
    out = []
    for i in range(1, len(s)):
        if direction == 0:
            if s[i] > s[hi]:
                hi = i
            if s[i] < s[lo]:
                lo = i
            if s[i] - s[lo] >= delta:
                direction = 1
                ext = i
            elif s[hi] - s[i] >= delta:
                direction = -1
                ext = i
        elif direction * (s[i] - s[ext]) >= 0:
            ext = i
        elif direction * (s[ext] - s[i]) >= delta:
            out.append(np.arange(start, ext + 1))
            start = ext + 1
            direction = -direction
            ext = i
    if start < len(s):
        out.append(np.arange(start, len(s)))
    return out


def fit_axis(xy, u):
    pts = np.unique(xy, axis=0)
    center = pts.mean(axis=0)
    if len(pts) < 2:
        return None
    _, _, vt = np.linalg.svd(pts - center, full_matrices=False)
    w = vt[0]
    if w @ u < 0:
        w = -w
    t = (pts - center) @ w
    off = (pts - center) @ np.array([-w[1], w[0]])
    return dict(
        a=(center + t.min() * w).tolist(),
        b=(center + t.max() * w).tolist(),
        angle_deg=float(np.degrees(np.arccos(np.clip(w @ u, -1, 1)))),
        rms_fit_m=float(np.sqrt(np.mean(off**2))),
        p95_fit_m=float(np.quantile(abs(off), 0.95)),
    )


def transit_mask(xy, u, cross_m, ratio):
    (
        "Strong cross-axis movement candidate, on a local window of "
        "distinct consecutive fixes."
    )
    if len(xy) < 2:
        return np.zeros(len(xy), bool)
    starts = np.r_[
        0, np.flatnonzero(np.any(np.diff(xy, axis=0) != 0, axis=1)) + 1
    ]
    fixes = xy[starts]
    i = np.arange(len(fixes))
    delta = (
        fixes[np.minimum(i + 3, len(fixes) - 1)]
        - fixes[np.maximum(i - 3, 0)]
    )
    along = abs(delta @ u)
    cross = abs(delta @ np.array([-u[1], u[0]]))
    suspect = (cross >= cross_m) & (cross > ratio * along)
    return np.repeat(suspect, np.diff(np.r_[starts, len(xy)]))


def analyze_tracks(
    survey, sections, origin, settings, outer=None, holes=None
):
    (
        "Candidate daily tracks seeded by fixed sections, assigned "
        "exclusively.\n\n    Return all coordinate rows with classification "
        "and per-pass geometry. Chronology\n    is checked, but file order "
        "is only provisional if timestamps cannot verify it.\n    No "
        "missing GPS positions are invented. No depths used to decide a "
        "pass.\n    "
    )
    mask = coordinate_mask(survey)
    idx = np.flatnonzero(mask)
    xy = to_xy(survey.data[idx, :2], origin)
    rows = survey.rows[idx]
    times = survey.data[idx, 4]
    n = len(idx)
    ids = [sec.id for sec in sections]
    if len(set(ids)) != len(ids):
        raise ValueError(_t("基準測線IDが重複しています。"))
    if not ids:
        raise ValueError(_t("軌跡診断には基準測線が必要です。"))
    usable = bool(
        survey.quality.get("time_usable")
        and not survey.quality.get("time_reversals")
        and np.isfinite(times).all()
        and np.all(np.diff(times) >= 0)
    )
    _, isolated = isolation_flags(xy, settings.isolated_threshold_m)
    region = inside_region(xy, outer or [], holes or [])
    D = []
    S = []
    section_offsets = []
    for sec in sections:
        u = sec.direction
        v = np.array([-u[1], u[0]])
        s = (xy - sec.a) @ u
        o = (xy - sec.a) @ v
        d = np.hypot(o, s - np.clip(s, 0, sec.length))
        d[
            (abs(o) > settings.track_search_m)
            | (s < -settings.track_search_m)
            | (s > sec.length + settings.track_search_m)
        ] = np.inf
        D.append(d)
        S.append(s)
        section_offsets.append(o)
    D = np.array(D).T
    S = np.array(S).T
    section_offsets = np.array(section_offsets).T
    assignment = np.argmin(D, axis=1)
    best = D[np.arange(n), assignment]
    ambiguous = np.zeros(n, bool)
    if len(ids) > 1:
        second = np.partition(D, 1, axis=1)[:, 1]
        finite = np.isfinite(best) & np.isfinite(second)
        ambiguous[finite] = (
            second[finite] - best[finite] < settings.track_ambiguity_m
        )
    status = np.full(n, "outside_search", dtype=object)
    status[np.isfinite(best)] = "unclassified"
    status[ambiguous] = "ambiguous"
    status[~region] = "outside_region"
    status[isolated] = "isolated"
    assignment[(~np.isfinite(best)) | ambiguous | ~region | isolated] = -1
    pass_ids = np.full(n, "", dtype=object)
    accepted = np.zeros(n, bool)
    passes = []
    cuts = (assignment[1:] != assignment[:-1]) | (
        np.linalg.norm(np.diff(xy, axis=0), axis=1) > settings.track_jump_m
    )
    if survey.track_segments is not None:
        cuts |= np.diff(survey.track_segments[idx]) != 0
    if usable:
        cuts |= np.diff(times) > settings.track_gap_s * 1000
    # Break sustained motion largely perpendicular to the cross section.
    # This identifies
    # possible inter-section transfers, not verified navigational events.
    for run in np.split(np.arange(n), np.flatnonzero(cuts) + 1):
        if not len(run):
            continue
        k = assignment[run[0]]
        if k < 0:
            continue
        transit = transit_mask(
            xy[run],
            sections[k].direction,
            settings.track_transit_cross_m,
            settings.track_transit_ratio,
        )
        status[run[transit]] = "transit_candidate"
        assignment[run[transit]] = -1
    cuts |= assignment[1:] != assignment[:-1]
    for run in np.split(np.arange(n), np.flatnonzero(cuts) + 1):
        if not len(run):
            continue
        k = assignment[run[0]]
        if k < 0:
            continue
        sec = sections[k]
        for sub in split_turns(S[run, k], settings.track_turn_m):
            r = run[sub]
            a = S[r, k]
            b = section_offsets[r, k]
            pts = np.unique(xy[r], axis=0)
            span = float(np.ptp(a))
            net = float(a[-1] - a[0])
            travel = float(np.sum(abs(np.diff(a))))
            ratio = abs(net) / travel if travel > 0 else 0.0
            cross_span = float(np.ptp(b))
            axis = fit_axis(xy[r], sec.direction)
            reasons = []
            if len(pts) < settings.track_min_unique:
                reasons.append("few_unique")
            if span < settings.track_min_span_m:
                reasons.append("short_span")
            if ratio < settings.track_min_progress:
                reasons.append("low_directional_progress")
            if (
                axis is None
                or axis["angle_deg"] > settings.track_max_angle_deg
            ):
                reasons.append("oblique_or_transit")
            if cross_span > span:
                reasons.append("cross_track_dominant")
            ok = not reasons
            pid = (
                f"{sec.id}-P"
                f'{sum(p["section_id"] == sec.id for p in passes) + 1:03d}'
            )
            pass_ids[r] = pid
            accepted[r] = ok
            status[r] = "pass_candidate" if ok else "rejected_fragment"
            passes.append(
                dict(
                    id=pid,
                    section_id=sec.id,
                    direction=(
                        "A_to_B"
                        if net > 0
                        else "B_to_A" if net < 0 else "undetermined"
                    ),
                    accepted=ok,
                    reasons=reasons,
                    start_row=int(rows[r[0]]),
                    end_row=int(rows[r[-1]]),
                    n_rows=len(r),
                    n_unique=len(pts),
                    span_m=span,
                    net_m=net,
                    progress_ratio=ratio,
                    cross_span_m=cross_span,
                    median_offset_m=float(
                        np.median(
                            (pts - sec.a)
                            @ np.array(
                                [-sec.direction[1], sec.direction[0]]
                            )
                        )
                    ),
                    p95_abs_offset_m=float(
                        np.quantile(
                            abs(
                                (pts - sec.a)
                                @ np.array(
                                    [-sec.direction[1], sec.direction[0]]
                                )
                            ),
                            0.95,
                        )
                    ),
                    s_min_m=float(a.min()),
                    s_max_m=float(a.max()),
                    axis=axis,
                    start_time_ms=float(times[r[0]]) if usable else None,
                    end_time_ms=float(times[r[-1]]) if usable else None,
                )
            )
    daily = []
    for k, sec in enumerate(sections):
        pick = (assignment == k) & accepted
        pts = np.unique(xy[pick], axis=0)
        daily.append(
            dict(
                section_id=sec.id,
                accepted_rows=int(pick.sum()),
                accepted_passes=sum(
                    p["accepted"] and p["section_id"] == sec.id
                    for p in passes
                ),
                directions=sorted({
                    p["direction"]
                    for p in passes
                    if p["accepted"] and p["section_id"] == sec.id
                }),
                daily_axis=(
                    fit_axis(pts, sec.direction) if len(pts) > 1 else None
                ),
                median_offset_m=(
                    float(
                        np.median(
                            (pts - sec.a)
                            @ np.array(
                                [-sec.direction[1], sec.direction[0]]
                            )
                        )
                    )
                    if len(pts)
                    else None
                ),
                p95_abs_offset_m=(
                    float(
                        np.quantile(
                            abs(
                                (pts - sec.a)
                                @ np.array(
                                    [-sec.direction[1], sec.direction[0]]
                                )
                            ),
                            0.95,
                        )
                    )
                    if len(pts)
                    else None
                ),
            )
        )
    return dict(
        method=METHOD,
        time_verified=usable,
        section_ids=ids,
        passes=passes,
        daily=daily,
        rows=rows,
        indices=idx,
        xy=xy,
        assignment=assignment,
        status=status,
        accepted=accepted,
        pass_ids=pass_ids,
        s=S,
        off=section_offsets,
    )


def fixed_context(analysis, section_id):
    k = analysis["section_ids"].index(section_id)
    pick = (analysis["assignment"] == k) & analysis["accepted"]
    return dict(
        method=analysis["method"],
        time_verified=analysis["time_verified"],
        rows=analysis["rows"][pick],
        pass_ids=analysis["pass_ids"][pick],
        daily=analysis["daily"][k],
        passes=[
            p for p in analysis["passes"] if p["section_id"] == section_id
        ],
    )


def pass_series(project, index, section, analysis):
    (
        "Independent pass plots; x is projection onto reference, not "
        "relocated points."
    )
    survey = project.surveys[index]
    k = analysis["section_ids"].index(section.id)
    z, kind, datum, _ = vertical_values(
        survey, project.water, project.settings
    )
    z = z[analysis["indices"]]
    for p in analysis["passes"]:
        if p["section_id"] != section.id or not p["accepted"]:
            continue
        pick = (analysis["pass_ids"] == p["id"]) & np.isfinite(z)
        s = analysis["s"][pick, k]
        height = z[pick]
        xy = analysis["xy"][pick]
        # local_stats clips negatives to zero; shift temporarily to preserve
        # signed stationing.
        shift = max(0.0, -float(s.min())) if len(s) else 0.0
        stats = local_stats(
            s + shift,
            height,
            xy,
            project.settings.bin_m,
            project.settings.representative,
        )
        for rec in stats:
            rec["s_m"] -= shift
        yield p, s, height, analysis["rows"][pick], stats, kind, datum


def supported_intervals(xs, groups, max_gap):
    """Union of intervals each supported by a single candidate pass."""
    intervals = []
    for group in np.unique(groups):
        s = np.unique(xs[groups == group])
        cuts = np.flatnonzero(np.diff(s) > max_gap) + 1
        for run in np.split(s, cuts):
            if len(run) > 1:
                intervals.append((float(run[0]), float(run[-1])))
    return intervals


def interval_mask(a, b, intervals):
    out = np.zeros(len(a), bool)
    for lo, hi in intervals:
        out |= (a >= lo - 1e-9) & (b <= hi + 1e-9)
    return out


def _stem(value):
    import hashlib
    import re
    value = str(value)
    plain = re.sub(r"[^A-Za-z0-9_-]+", "_", value)[:50]
    return (
        "id_" + plain + "_" + hashlib.sha256(value.encode()).hexdigest()[:12]
    )


def export_tracks(project, index, folder):
    (
        "Legacy API. "
        "Stage a complete report without loading a plotting backend."
    )
    from pathlib import Path
    from tempfile import TemporaryDirectory
    from ..i18n import bi
    folder = Path(folder)
    dest = folder / "track_diagnostics"
    if dest.exists() or dest.is_symlink():
        raise ValueError(
            bi(
                "測線診断の保存先が既に存在します。",
                "Track diagnostics already exist.",
            )
        )
    with TemporaryDirectory(dir=folder) as stage:
        tmp = Path(stage) / "track_diagnostics"
        tmp.mkdir()
        _write_tracks(project, index, tmp)
        tmp.rename(dest)
    return dest


def _write_tracks(project, index, folder):
    import csv
    import json
    from .plots import track_figure

    def write_json(path, doc):
        path.write_text(
            json.dumps(
                doc, ensure_ascii=False, indent=2, default=lambda v: v.tolist()
            ),
            encoding="utf8",
        )

    def write_csv(path, fields, rows):
        with path.open("x", encoding="utf-8-sig", newline="") as f:
            out = csv.writer(f)
            out.writerow(fields)
            out.writerows(rows)

    a = project.track_analysis(index)
    write_json(
        folder / "track_report.json",
        dict(
            method=a["method"],
            time_verified=a["time_verified"],
            daily=a["daily"],
            passes=a["passes"],
            settings=vars(project.settings),
            status_counts={
                str(s): int((a["status"] == s).sum())
                for s in np.unique(a["status"])
            },
        ),
    )
    write_csv(
        folder / "point_classification.csv",
        [
            "source_row",
            "east_m",
            "north_m",
            "section_id",
            "pass_id",
            "status",
            "s_projected_m",
            "offset_m",
        ],
        (
            [
                int(r),
                *pt,
                a["section_ids"][k] if k >= 0 else "",
                pid,
                st,
                a["s"][j, k] if k >= 0 else None,
                a["off"][j, k] if k >= 0 else None,
            ]
            for j, (r, pt, k, pid, st) in enumerate(
                zip(
                    a["rows"],
                    a["xy"],
                    a["assignment"],
                    a["pass_ids"],
                    a["status"],
                )
            )
        ),
    )
    for sec in project.sections:
        sensitivity = project.track_sensitivity(index, sec)
        fields = [
            "band_half_m",
            "used_rows",
            "coverage_m",
            "coverage_fraction",
            "max_iqr_m",
            "pass_conflicts",
        ]
        write_csv(
            folder / f"{_stem(sec.id)}_sensitivity.csv",
            fields,
            ([r.get(f) for f in fields] for r in sensitivity),
        )
        for p, s, z, rows, stats, kind, datum in pass_series(
            project, index, sec, a
        ):
            write_csv(
                folder / f"{_stem(p['id'])}_observations.csv",
                [
                    "source_row",
                    "s_projected_m",
                    "height_m",
                    "height_kind",
                    "datum",
                ],
                ([r, x, y, kind, datum] for r, x, y in zip(rows, s, z)),
            )
            fields = [
                "s_m",
                "z_m",
                "n_rows",
                "n_unique",
                "iqr_m",
                "std_m",
                "q25_m",
                "q75_m",
            ]
            write_csv(
                folder / f"{_stem(p['id'])}_bins.csv",
                fields,
                ([r.get(f) for f in fields] for r in stats),
            )
        fig = track_figure(project, index, sec, a, sensitivity)
        fig.savefig(folder / f"{_stem(sec.id)}_track.png", dpi=130)
        fig.clear()
