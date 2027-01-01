"""Join explicitly selected parts of a single sonar survey.

Use the production parser on every part. Order and compare by original epoch
milliseconds. Apply clock corrections only in the correction engine. Preserve
multiplicity at coarse clock resolution, including repeated pings in one file.
"""
import csv
from collections import defaultdict, deque
from dataclasses import dataclass
from hashlib import sha256
from itertools import groupby
import json
from operator import itemgetter
from pathlib import Path

from .engine import core, correction19 as c
from .i18n import bi, tr as _t

_HEADER = (
    "latitude", "longitude", "depth_raw_m", "temperature_c", "time_unix_ms",
)
_FIELDS = (
    "source_row", "survey_source_id", "source_csv_row", "segment_id",
    "duplicate", "coordinate_status",
)


@dataclass(frozen=True)
class Group:
    paths: tuple


@dataclass(frozen=True)
class Merged:
    path: Path
    audit: dict
    mapping: list


def _check(cancel):
    if cancel():
        raise ValueError(_t("中断"))


def _inputs(group, cancel):
    if len(group.paths) < 2:
        raise ValueError(bi(
            "統合する生CSVを2件以上選んでください。",
            "Select at least two raw CSV files for merging.",
        ))
    files = []
    seen = set()
    for path in group.paths:
        _check(cancel)
        p = Path(path)
        digest = core.sha_file(p)
        if digest in seen:
            raise ValueError(_t("同一データです。"))
        seen.add(digest)
        files.append((p.name, digest, p))
    return files


def _digest(files):
    manifest = dict(
        policy="sonar-merge-1", sources=[f[:2] for f in sorted(files)]
    )
    return sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest()


def digest(group, cancel=lambda: False):
    """Identify the input set independently of its selection order."""
    return _digest(_inputs(group, cancel))


def _read(files, tz, offset, sound, cancel):
    sources = []
    records = []
    for sid, (name, original, path) in enumerate(sorted(files), 1):
        _check(cancel)
        parsed = c._read_raw_csv(path, offset, tz, sound)[1]
        if core.sha_file(path) != original:
            raise ValueError(_t("入力変更を検出"))
        lo = hi = parsed[0][6]
        for i, (n, y, x, depth, temp, t, aligned, _) in enumerate(parsed):
            if not i % 4096:
                _check(cancel)
            reason = parsed.reasons.get(n, "ok")
            records.append((t, sid, n, (y, x, depth, temp, reason)))
            lo, hi = min(lo, aligned), max(hi, aligned)
        sources.append(dict(
            id=sid, name=name, sha256=original, rows=len(parsed),
            accepted=0, duplicates=0, bounds=[lo, hi],
            local=[c.iso_local(lo, tz), c.iso_local(hi, tz)],
        ))
        del parsed
    # Stable ties preserve the recorded order in a single source.
    records.sort(key=itemgetter(0))
    return sources, records


def _conflict(first, other, sources, tz, offset):
    def where(row):
        return f"{sources[row[1]-1]['name']} (#{row[1]}) [{row[2]}]"

    raise ValueError(bi(
        "同時刻の測深記録が一致しないか座標を照合できません。"
        "位置・水深・水温・件数を確認してください。",
        "Conflicting or unverifiable observations at the same time. "
        "Check coordinates, depth, temperature and row counts.",
    ) + " " + c.iso_local(first[0] + offset, tz)
        + " " + where(first) + " / " + where(other))


def _resolve(records, sources, tz, offset, cancel):
    """Resolve equal timestamps across files only as equal multisets.

    A copied group at one timestamp maps to the same canonical records, in
    any order. Missing rows in either group would make correspondence
    uncertain. Stop instead of silently deleting or averaging soundings.
    """
    current = 0
    for _, same_time in groupby(records, key=itemgetter(0)):
        if not current % 4096:
            _check(cancel)
        group = list(same_time)
        first = group[0]
        if first[1] == group[-1][1]:
            for rec in group:
                yield rec, None
        else:
            canonical = []
            for sid, part in groupby(group, key=itemgetter(1)):
                if sid == first[1]:
                    for rec in part:
                        canonical.append(rec)
                        yield rec, None
                    continue
                copies = defaultdict(deque)
                for original in canonical:
                    copies[original[3]].append(original)
                for rec in part:
                    key = rec[3]
                    # Invalid GPS tokens were scrubbed by the parser.
                    # Matching two scrubbed tokens cannot prove equality.
                    if key[-1] in ("invalid", "range") or not copies[key]:
                        _conflict(first, rec, sources, tz, offset)
                    original = copies[key].popleft()
                    if not copies[key]:
                        del copies[key]
                    yield rec, original
                if copies:
                    _conflict(next(iter(copies.values()))[0], rec,
                              sources, tz, offset)
        current += len(group)


def _plan(records, sources, tz, offset, cancel):
    rows = []
    mapping = []
    segments = []
    previous = None
    last_time = None
    references = {}
    for rec, original in _resolve(records, sources, tz, offset, cancel):
        t, sid, n, key = rec
        reason = key[-1]
        source = sources[sid - 1]
        if t != last_time:
            references.clear()
            last_time = t
        if original is None:
            # Include the header in the canonical CSV's record numbering.
            row = len(rows) + 2
            if previous != (sid, n - 1) or reason != "ok":
                segments.append(dict(
                    segment_id=len(segments) + 1, source_row=row,
                    survey_source_id=sid, source_csv_row=n, length=0,
                ))
            segment = segments[-1]["segment_id"]
            segments[-1]["length"] += 1
            previous = (sid, n) if reason == "ok" else None
            references[n] = row, segment
            source["accepted"] += 1
            rows.append((*key[:4], t))
        else:
            row, segment = references[original[2]]
            source["duplicates"] += 1
        mapping.append(dict(
            source_row=row, survey_source_id=sid, source_csv_row=n,
            segment_id=segment, duplicate=int(original is not None),
            coordinate_status=reason,
        ))
    return rows, mapping, segments


def prepare(group, destination, zone="+09:00", clock=0, sound=False,
            cancel=lambda: False):
    """Stage one new raw CSV. Caller owns its temporary directory."""
    files = _inputs(group, cancel)
    tz, label, _ = c.parse_timezone(zone)
    offset = round(clock * 1000)
    sources, records = _read(files, tz, offset, sound, cancel)
    rows, mapping, segments = _plan(records, sources, tz, offset, cancel)
    del records
    _check(cancel)
    bounds = [rows[0][-1] + offset, rows[-1][-1] + offset]
    path = Path(destination)
    with path.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(_HEADER)
        for i in range(0, len(rows), 4096):
            _check(cancel)
            writer.writerows(rows[i:i + 4096])
    _check(cancel)
    for _, original, p in files:
        if core.sha_file(p) != original:
            raise ValueError(_t("入力変更を検出"))
    audit = dict(
        policy="sonar-merge-1", zone=label, clock_offset_ms=offset,
        input_sha256=_digest(files), sha256=core.sha_file(path),
        source_hashes=[item[1] for item in files], sources=sources,
        source_count=len(files), rows=len(rows), input_rows=len(mapping),
        duplicate_rows=len(mapping) - len(rows), bounds=bounds,
        local=[c.iso_local(t, tz) for t in bounds],
        segment_count=len(segments), segments=segments,
    )
    return Merged(path, audit, mapping)


def save_mapping(path, merged):
    """Write the full provenance table, including dropped copies."""
    with Path(path).open("x", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=_FIELDS)
        writer.writeheader()
        writer.writerows(merged.mapping)
