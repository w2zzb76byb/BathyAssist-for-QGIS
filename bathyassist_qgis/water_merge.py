"""Verified local water series. No Qt objects or intermediate workbooks."""
from dataclasses import dataclass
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
    return spec.sources[0][1].strip()


def _inputs(spec, cancel):
    items = []
    for path, datum in spec.sources:
        if cancel():
            raise ValueError(_t("中断"))
        p = Path(path)
        items.append((p.name, core.sha_file(p), datum.strip(), p))
    return sorted(items)


def _digest(items, spec, zone):
    record = dict(
        policy="water-merge-1", zone=zone,
        maximum_ms=round(spec.max_seconds * 1000),
        files=[item[:3] for item in items],
    )
    return sha256(json.dumps(record, sort_keys=True).encode()).hexdigest()


def digest(spec, zone, cancel=lambda: False):
    if isinstance(spec, WaterSet):
        check(spec)
        return _digest(_inputs(spec, cancel), spec, zone)
    return core.sha_file(spec)


def load(spec, zone, cancel=lambda: False):
    """Stop at the first conflict. Never select by dialog order or average."""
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
        declarations=[[name, d] for name, _, d, _ in items],
    )
    unique = {}
    by_id = {}
    has_el = None
    lo = hi = None
    for number, (name, original, _, path) in enumerate(items, start=1):
        if cancel():
            raise ValueError(_t("中断"))
        report = dict(
            id=number, name=name, sha256=original, datum=datum,
            accepted=0, duplicates=0,
        )
        sources.append(report)
        by_id[number] = report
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
            if old:
                other = old["upstream_level_m"]
                if (el != old["water_level_el_m"]
                        or (rel is not None and other is not None
                            and rel != other)):
                    previous = by_id[old["water_source_id"]]
                    audit["conflicting_rows"] = [
                        [r["water_source_id"], r["source_excel_row"],
                         stamp, r["water_level_el_m"], r["upstream_level_m"]]
                        for r in (old, row)
                    ]
                    raise Conflict(
                        bi("同時刻の水位が異なります。", "Conflicting levels. ")
                        + f"{previous['name']} #{old['source_excel_row']}"
                        + " / " + where, audit,
                    )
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
        tuple(item[3] for item in items),
        [unique[t] for t in times], blocked, audit,
    )
