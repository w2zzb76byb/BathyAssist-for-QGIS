"""Verified local water series. No Qt objects or intermediate workbooks."""
from dataclasses import dataclass
from decimal import Decimal, localcontext
from hashlib import sha256
import json
import math
from pathlib import Path
from zipfile import BadZipFile

from .engine import core, correction19 as c
from .i18n import bi, tr as _t


@dataclass(frozen=True)
class WaterSet:
    # One explicit site/datum declaration per workbook, in metres.
    sources: tuple[tuple[str, str], ...]
    max_seconds: float
    # Empty weights select strict matching. A positive tolerance in metres
    # and one positive relative weight per source are both required to opt in.
    weights: tuple[float, ...] = ()
    tolerance_m: float = 0.0


@dataclass(frozen=True)
class Merged:
    paths: tuple
    observations: list
    blocked: frozenset
    audit: dict


class Conflict(ValueError):
    """Only the local interactive preview may show or save this record."""

    def __init__(self, message, audit):
        super().__init__(message)
        self.audit = dict(audit, status="rejected", conflict=message)


def check(spec):
    names = {name.strip() for _, name in spec.sources}
    unknown = {
        "", "?", "-", "unknown", "unknown datum", "none", "n/a",
        "未確認", "不明", "未登録", "未設定", "未指定", "基準不明", "不詳",
    }
    if len(spec.sources) < 2:
        raise ValueError(bi(
            "複数選択は2件以上です。1件は通常の選択を使ってください。",
            "Select at least two workbooks or use the single file input.",
        ))
    if len(names) != 1 or next(iter(names)).casefold() in unknown:
        raise ValueError(bi(
            "各ファイルの高さ基準名を確認してください。別基準や不明は統合できません。",
            "Confirm the same known vertical datum for every workbook.",
        ))
    if (not math.isfinite(spec.max_seconds * 1000)
            or spec.max_seconds < 0.001):
        raise ValueError(bi(
            "許容する最大間隔を0.001秒以上で入力してください。",
            "Enter a finite maximum interval of at least 0.001 seconds.",
        ))
    if spec.weights or spec.tolerance_m != 0:
        if not _positive(spec.tolerance_m):
            raise ValueError(bi(
                "許容する水位差（m）に正の有限値を指定してください。",
                "Enter a positive, finite level tolerance in metres.",
            ))
        if len(spec.weights) != len(spec.sources) or not all(
            _positive(v) for v in spec.weights
        ):
            raise ValueError(bi(
                "各ファイルに正の有限の重みを入力してください。",
                "Enter a positive, finite weight for each workbook.",
            ))
    return spec.sources[0][1].strip()


def _positive(v):
    return type(v) in (float, int) and 0 < v and math.isfinite(v)


def _inputs(spec, cancel):
    items = []
    for i, (path, datum) in enumerate(spec.sources):
        if cancel():
            raise ValueError(_t("中断"))
        p = Path(path)
        weight = float(spec.weights[i]) if spec.weights else None
        items.append((p.name, core.sha_file(p), datum.strip(), weight, p))
    return sorted(items)


def _digest(items, spec, zone):
    record = dict(
        policy="water-merge-1", zone=zone,
        maximum_ms=round(spec.max_seconds * 1000),
        files=[item[:3] for item in items],
    )
    if spec.weights:
        record.update(
            policy="water-merge-weighted-1",
            tolerance_m=float(spec.tolerance_m),
            files=[item[:4] for item in items],
        )
    return sha256(json.dumps(record, sort_keys=True).encode()).hexdigest()


def digest(spec, zone, cancel=lambda: False):
    if isinstance(spec, WaterSet):
        check(spec)
        return _digest(_inputs(spec, cancel), spec, zone)
    return core.sha_file(spec)


_EL = "water_level_el_m"
_REL = "upstream_level_m"


def _reject(audit, by_id, reason, first, second, key):
    pair = (first, second)
    audit["conflicting_rows"] = [
        [r["water_source_id"], r["source_excel_row"], r["time_unix_ms"],
         r[_EL], r[_REL]] for r in pair
    ]
    refs = [
        f"{by_id[r['water_source_id']]['name']} #{r['source_excel_row']}"
        for r in pair
    ]
    raise Conflict(reason + " / ".join(refs) + " " + first[key], audit)


def _weighted_group(rows, by_id, audit, key):
    """Resolve one exact time once, without pairwise averaging."""
    def weight(row):
        return by_id[row["water_source_id"]]["weight"]

    # One workbook cannot resolve an internal contradiction by weighting
    # itself. Repeated identical records from it get a single vote.
    first = {}
    for row in rows:
        prev = first.setdefault(row["water_source_id"], row)
        if prev[_EL] != row[_EL] or prev[_REL] != row[_REL]:
            _reject(audit, by_id, bi(
                "同じ表に同時刻の異なる水位があります。",
                "Conflicting levels within a workbook. ",
            ), prev, row, key)

    # Check the full spread of each observed field before any averaging.
    # Decimal avoids rejecting exactly 0.01 m as 0.010000000000000675.
    tolerance = Decimal(str(audit["tolerance_m"]))
    spread = {}
    for field in (_EL, _REL):
        values = [r for r in rows if r[field] is not None]
        if not values:
            continue
        low = min(values, key=lambda r: r[field])
        high = max(values, key=lambda r: r[field])
        with localcontext() as ctx:
            ctx.prec = 48
            diff = Decimal(str(high[field])) - Decimal(str(low[field]))
        if diff > tolerance:
            _reject(audit, by_id, bi(
                "同時刻の最大差 {0} m が許容差 {1} m を超えました。",
                "Spread {0} m exceeds tolerance {1} m. ",
            ).format(diff, tolerance), low, high, key)
        spread[field] = float(diff)

    # If one workbook supplies only elevations, the common measurement
    # is elevation. Never fabricate a relative level or assign an elevation-
    # only weight to a relative reading from another source.
    mixed = _REL in spread and any(r[_REL] is None for r in rows)
    combine = any(spread.values())
    only_el = mixed and spread[_EL] > 0

    selected = {}
    for r in rows:
        # With identical elevations keep the richer measurements and
        # ignore EL-only copies when weighting any relative readings.
        if mixed and not only_el and r[_REL] is None:
            continue
        reading = (r[_EL], None if only_el else r[_REL])
        old = selected.get(reading)
        if old is None or weight(r) > weight(old):
            selected[reading] = r
    kept = list(selected.values())
    winners = {id(r) for r in kept}
    for r in rows:
        report = by_id[r["water_source_id"]]
        if id(r) in winners:
            report["accepted"] += 1
        else:
            report["duplicates"] += 1
            audit["duplicate_rows"] += 1
    if not combine:
        return kept[0]

    # Decimal products also work for very large/small finite weights.
    result = dict(kept[0])
    with localcontext() as ctx:
        ctx.prec = 48
        weights = [Decimal(str(weight(r))) for r in kept]
        total = sum(weights)
        for field in (_EL, _REL):
            if field not in spread or (only_el and field == _REL):
                result[field] = None
            else:
                result[field] = float(sum(
                    Decimal(str(r[field])) * w for r, w in zip(kept, weights)
                ) / total)
    index = len(audit["weighted_observations"]) + 1
    result.update(water_source_id=None, source_excel_row=None,
                  note="", water_merge_id=index)
    audit["weighted_observations"].append(dict(
        water_merge_id=index, time_unix_ms=result["time_unix_ms"],
        local=result[key], spread_m=spread,
        inputs=[dict(
            water_source_id=r["water_source_id"],
            source_excel_row=r["source_excel_row"], weight=weight(r),
            used=id(r) in winners, water_level_el_m=r[_EL],
            upstream_level_m=r[_REL],
        ) for r in rows],
        water_level_el_m=result[_EL], upstream_level_m=result[_REL],
    ))
    audit["weighted_count"] = index
    return result


def load(spec, zone, cancel=lambda: False):
    """Reject contradictions by default. Weight only by explicit request."""
    tz, _, key = c.parse_timezone(zone)
    sources = []
    audit = dict(
        status="accepted", zone=zone, sources=sources,
        duplicate_rows=0, conflict=None, datum_origin="user",
        declarations=[[Path(p).name, d] for p, d in spec.sources],
    )
    try:
        datum = check(spec)
    except ValueError as exc:
        raise Conflict(str(exc), audit) from exc
    items = _inputs(spec, cancel)
    limit = round(spec.max_seconds * 1000)
    audit.update(
        datum=datum, max_interval_ms=limit,
        sha256=_digest(items, spec, zone),
        declarations=[[item[0], item[2]] for item in items],
    )
    overlaps = {}
    if spec.weights:
        audit.update(
            weighting="relative", tolerance_m=float(spec.tolerance_m),
            weighted_count=0, weighted_observations=[],
        )
    unique = {}
    by_id = {}
    has_el = None
    lo = hi = None
    for number, (name, original, _, weight, path) in enumerate(items, 1):
        if cancel():
            raise ValueError(_t("中断"))
        report = dict(
            id=number, name=name, sha256=original, datum=datum,
            accepted=0, duplicates=0,
        )
        sources.append(report)
        by_id[number] = report
        if spec.weights:
            report["weight"] = weight
        try:
            rows = c.read_water_xlsx(path, tz, key, merging=True)
        except (ValueError, BadZipFile, KeyError) as exc:
            raise Conflict(f"{name} — {exc}", audit) from exc
        if original != core.sha_file(path):
            raise Conflict(_t("入力変更を検出"), audit)
        report.update(
            rows=len(rows), local=[rows[0][key], rows[-1][key]],
            bounds=[rows[0]["time_unix_ms"], rows[-1]["time_unix_ms"]],
        )
        elevation = rows[0]["water_level_el_m"] is not None
        if has_el is not None and elevation != has_el:
            raise Conflict(bi(
                "標高ありと相対水位のみの表は混在できません。",
                "Cannot mix elevations and relative-only levels.",
            ) + " " + name, audit)
        has_el = elevation
        for row in rows:
            stamp = row["time_unix_ms"]
            rel = row["upstream_level_m"]
            el = row["water_level_el_m"]
            row["water_source_id"] = number
            where = f"{name} #{row['source_excel_row']} {row[key]}"
            old = unique.get(stamp)
            if spec.weights and old:
                if stamp not in overlaps:
                    overlaps[stamp] = [old]
                    by_id[old["water_source_id"]]["accepted"] -= 1
                overlaps[stamp].append(row)
            elif old:
                other = old["upstream_level_m"]
                if (el != old["water_level_el_m"]
                        or (rel is not None and other is not None
                            and rel != other)):
                    _reject(audit, by_id, bi(
                        "同時刻の水位が異なります。", "Conflicting levels. "
                    ), old, row, key)
                # Keep the richest row so a third relative value cannot
                # hide behind an earlier elevation-only observation.
                if other is None and rel is not None:
                    previous = by_id[old["water_source_id"]]
                    previous["accepted"] -= 1
                    previous["duplicates"] += 1
                    unique[stamp] = row
                    report["accepted"] += 1
                else:
                    report["duplicates"] += 1
                audit["duplicate_rows"] += 1
            else:
                unique[stamp] = row
                report["accepted"] += 1
            if el is not None and rel is not None:
                zero = el - rel
                lo = zero if lo is None else min(lo, zero)
                hi = zero if hi is None else max(hi, zero)
                if not math.isfinite(zero) or hi - lo > 0.01 + 1e-12:
                    raise Conflict(bi(
                        "標高と相対水位の差が表間で揃いません。基準点を確認してください。",
                        "Inconsistent elevation minus gauge level. "
                        "Check the gauge zero. ",
                    ) + where, audit)
    if spec.weights:
        for stamp in sorted(overlaps):
            if cancel():
                raise ValueError(_t("中断"))
            unique[stamp] = _weighted_group(
                overlaps.pop(stamp), by_id, audit, key
            )
        # The CSV field list comes from its first row. Weighted rows have
        # multiple parents, so use their audit reference instead of naming one.
        for row in unique.values():
            row.setdefault("water_merge_id", None)
    times = sorted(unique)
    if len(times) < 2:
        raise Conflict(bi(
            "異なる水位観測時刻が2点以上必要です。",
            "At least two distinct observation times are required.",
        ), audit)
    blocked = frozenset(
        i for i, (a, b) in enumerate(zip(times, times[1:]))
        if b - a > limit
    )
    audit.update(
        rows=len(times), elevation=has_el, gauge_zero_range_m=[lo, hi],
        gaps=[[times[i], times[i+1]] for i in sorted(blocked)],
        gap_preview=[
            [unique[times[i]][key], unique[times[i+1]][key]]
            for i in sorted(blocked)[:3]
        ],
    )
    return Merged(
        tuple(item[4] for item in items),
        [unique[t] for t in times], blocked, audit,
    )
