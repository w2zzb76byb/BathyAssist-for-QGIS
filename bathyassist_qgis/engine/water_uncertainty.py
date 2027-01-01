"""Propagate independent gauge readings onto the observed bed elevations.

The bed equation uses the instantaneous elevation directly. In particular,
the common reference water level is not another independent observation.
"""

import csv
import json
import math
import re

from ..i18n import bi


def _invalid():
    return ValueError(bi(
        "水位の標準不確かさと成分の記録を確認してください。",
        "Check the recorded water uncertainties and their components.",
    ))


def _terms(row):
    """Preserve reading identity when two soundings share an observation."""
    try:
        components = json.loads(row["water_components"])
        u = row["water_u_m"]
        stamp = row["time_unix_ms"]
        if not (
            type(stamp) is int and type(u) in (int, float)
            and math.isfinite(u) and u > 0
            and isinstance(components, dict) and components
            and all(
                re.fullmatch("[a-f0-9]{64}", source)
                and type(value) in (int, float)
                and math.isfinite(value) and value > 0
                for source, value in components.items()
            )
            and math.isclose(u, math.hypot(*components.values()),
                             rel_tol=1e-12)
        ):
            raise _invalid()
    except (TypeError, ValueError, OverflowError, KeyError) as exc:
        raise _invalid() from exc
    return {f"{source}@{stamp}": value for source, value in components.items()}


def _scaled(terms, factor):
    for name, value in terms.items():
        contribution = value * factor
        if contribution <= 0:
            raise _invalid()
        yield name, contribution


def _reading(times, readings, t, j, method):
    # Interpolate() returns the last interval for the final observation,
    # even in previous-observation mode. Never use a blocked neighbour.
    if t == times[j + 1]:
        return readings[j + 1]
    if t == times[j] or method == "previous":
        return readings[j]
    span = times[j + 1] - times[j]
    a = (times[j + 1] - t) / span
    b = (t - times[j]) / span
    terms = dict(_scaled(readings[j], a))
    terms.update(_scaled(readings[j + 1], b))
    return terms


class PointUncertainty:
    def __init__(self, merged, method, depth_u_m):
        if not merged or merged.audit.get("weighting") not in (
            "instrument", "estimate"
        ):
            raise ValueError(bi(
                "測深の標準不確かさを使うには水位の自動重み付けを選択してください。",
                "Select automatic water weighting to use depth uncertainty.",
            ))
        if depth_u_m is not None and not (
            type(depth_u_m) in (float, int)
            and math.isfinite(depth_u_m) and depth_u_m >= 0
        ):
            raise ValueError(bi(
                "測深の標準不確かさは0以上の有限値を指定してください。",
                "Enter a nonnegative finite standard depth uncertainty.",
            ))
        self.depth = depth_u_m
        self.method = method
        self.readings = [_terms(row) for row in merged.observations]
        self.times = [r["time_unix_ms"] for r in merged.observations]
        self.model = dict(
            version="independent-observations-1",
            weighting=merged.audit["weighting"],
            method=method,
            depth_u_m=depth_u_m,
            units="m",
            water_terms="workbook SHA256@UTC milliseconds -> contribution",
            assumptions=(
                "Independent gauges and observation times. A repeated term "
                "is the same reading. Independent depth uncertainty applies "
                "after sound-speed and offset corrections. No extra allowance "
                "for datum, interpolation model, timing or spatial mismatch."
            ),
            bed_model="water elevation minus adjusted depth",
            bed_u_m="hypot(bed_water_u_m, depth_u_m) if both supplied",
        )

    def update(self, row, j):
        u = encoded = bed_water = depth = bed = None
        if j is not None:
            terms = _reading(
                self.times, self.readings, row["time_aligned_unix_ms"],
                j, self.method,
            )
            u = math.hypot(*terms.values())
            encoded = json.dumps(
                terms, sort_keys=True, allow_nan=False, separators=(",", ":")
            )
            if len(encoded) > csv.field_size_limit():
                raise ValueError(bi(
                    "水位の不確かさの成分がCSVの1欄に収まりません。",
                    "Water contributions exceed the CSV field length limit.",
                ))
            if row["bed_el_m_provisional"] is not None:
                bed_water = u
                depth = self.depth
                if depth is not None:
                    bed = math.hypot(u, depth)
        row.update(
            water_u_m=u, water_terms=encoded, bed_water_u_m=bed_water,
            depth_u_m=depth, bed_u_m=bed,
        )

    def summary(self, rows):
        ranges = {}
        for field in ("water_u_m", "bed_water_u_m", "bed_u_m"):
            values = [r[field] for r in rows if r[field] is not None]
            ranges[field] = dict(
                count=len(values), minimum=min(values, default=None),
                maximum=max(values, default=None),
            )
        return dict(self.model, ranges=ranges)
