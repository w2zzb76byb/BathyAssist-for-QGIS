"""Uniform minLoD from corrected survey rows, not a cell-by-cell model.

For each side keep the largest input water norm, largest depth uncertainty
and component-wise minimum water contributions across usable soundings.
Nonnegative coefficients imply dot(x,y) >= dot(min(A),min(B)) for *every*
pair. This bound preserves shared readings even with different interpolation
weights and does not require a dense covariance matrix or spatial pairing.
"""

import csv
import json
import math
from pathlib import Path
import re

from .i18n import bi
from . import minlod
from .engine import correction19 as c


def _invalid():
    return minlod.LimitError(bi(
        "有効測点の水位不確かさが未記録または不整合です。"
        "02の自動重み付けで補正するか、別の閾値方式を選んでください。",
        "Missing or inconsistent water uncertainties on valid points. "
        "Use automatic weighting in 02 or choose another threshold method.",
    ))


def _unique(pairs):
    obj = dict(pairs)
    if len(pairs) != len(obj):
        raise _invalid()
    return obj


def _nonnegative(value):
    x = float(value)
    if not math.isfinite(x) or x < 0:
        raise _invalid()
    return x


def _check(total, components):
    if not math.isclose(_nonnegative(total), math.hypot(*components),
                        rel_tol=1e-10):
        raise _invalid()


class Budget:
    def __init__(self):
        self.count = 0
        self.common = {}
        self.water = 0.0
        self.depth = None

    def add(self, row):
        try:
            terms = json.loads(row["water_terms"], object_pairs_hook=_unique)
            if not isinstance(terms, dict) or not terms:
                raise _invalid()
            for name, x in terms.items():
                if (not re.fullmatch(r"[a-f0-9]{64}@-?[0-9]{1,20}", name)
                        or type(x) not in (int, float)
                        or not math.isfinite(x) or x <= 0):
                    raise _invalid()
            _check(row["water_u_m"], terms.values())
            _check(row["bed_water_u_m"], terms.values())
            water = float(row["bed_water_u_m"])
            depth = row["depth_u_m"]
            if depth in (None, ""):
                if row["bed_u_m"] not in (None, "") or self.depth is not None:
                    raise _invalid()
            else:
                if self.count and self.depth is None:
                    raise _invalid()
                depth = _nonnegative(depth)
                _check(row["bed_u_m"], (water, depth))
                self.depth = max(self.depth or 0.0, depth)
            self.water = max(self.water, water)
            if not self.count:
                self.common = terms
            elif self.common:
                self.common = {
                    k: min(v, terms[k]) for k, v in self.common.items()
                    if k in terms
                }
            self.count += 1
        except (TypeError, KeyError, ValueError, OverflowError,
                RecursionError) as exc:
            raise _invalid() from exc

    def complete(self):
        if not self.count:
            raise _invalid()
        return self


def read(path, selected=None, cancel=lambda: False):
    """A repeat comparison supplies only the source rows of that window."""
    budget = Budget()
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.DictReader(stream)
        names = rows.fieldnames or []
        if len(names) != len(set(names)) or "water_terms" not in names:
            raise _invalid()
        for i, row in enumerate(rows):
            if i % 2000 == 0 and cancel():
                raise minlod.LimitError(bi("中断", "Cancelled"))
            if selected is not None and int(row["source_row"]) not in selected:
                continue
            if (row["gps_valid"] == "1" and row["depth_valid"] == "1"
                    and row["water_coverage"] == "in_range"
                    and row["bed_el_m_provisional"] not in (None, "")):
                budget.add(row)
    return budget.complete()


def pair(paths, selections=(None, None), cancel=lambda: False):
    if len(paths) != 2 or len(selections) != 2:
        raise _invalid()
    try:
        return tuple(read(p, rows, cancel)
                     for p, rows in zip(paths, selections))
    except minlod.LimitError:
        raise
    except (TypeError, ValueError, KeyError, csv.Error, OSError) as exc:
        raise _invalid() from exc


class Preview:
    """Accumulate from the same model in the raw CSV input summary of 07."""

    def __init__(self, merged, method, depth_u_m):
        from .engine.water_uncertainty import PointUncertainty

        self.model = PointUncertainty(merged, method, depth_u_m)
        self.values = [r["water_level_el_m"] for r in merged.observations]
        self.blocked = merged.blocked
        self.budget = Budget()

    def sample(self, t):
        h, j = c.interpolate(t, self.model.times, self.values,
                             self.model.method, self.blocked)
        if h is not None:
            row = dict(time_aligned_unix_ms=t, bed_el_m_provisional=h)
            self.model.update(row, j)
            self.budget.add(row)


def linked(budgets, extra_a="", extra_b="", k=1.96, basis=""):
    """Return the established propagated spec with a traceable allowance."""
    a, b = budgets
    extras = []
    totals = []
    for name, obj, raw in (("A", a, extra_a), ("B", b, extra_b)):
        obj.complete()
        if raw in ("", None):
            if obj.depth is None:
                raise minlod.LimitError(name + bi(
                    " の測深 u が空欄です。追加 u を入力してください。"
                    "水位だけの試算なら 0 を明示します。",
                    " depth u missing. Enter additional u, or explicitly "
                    "enter 0 for a water-only calculation.",
                ))
            raw = 0.0
        extra = minlod.number(raw, name)
        if extra < 0:
            raise minlod.LimitError(bi(
                "追加 u は0以上を入力してください。",
                "Additional u must be nonnegative.",
            ))
        extras.append(extra)
        totals.append(math.hypot(obj.water, obj.depth or 0.0, extra))
    shared = sorted(a.common.keys() & b.common.keys())
    rho = min(1.0, math.fsum(
        (a.common[key] / totals[0]) * (b.common[key] / totals[1])
        for key in shared
    ))
    if (a.common == b.common and shared
            and math.hypot(*a.common.values()) == a.water == b.water
            and not (a.depth or b.depth or any(extras))):
        raise minlod.LimitError(bi(
            "共通の水位成分が相殺され、差の u が0です。"
            "測深などの独立成分を確認してください。",
            "All water terms cancel. Check independent depth or other u.",
        ))
    result = minlod.setting(a=totals[0], b=totals[1], rho=rho, k=k,
                            basis=basis)
    result["water_link"] = dict(
        method="uniform-input-bound-v1",
        valid_points=[a.count, b.count],
        water_max_m=[a.water, b.water],
        depth_max_m=[a.depth, b.depth],
        extra_m=extras,
        water_only=[not s.depth and not u for s, u in zip(budgets, extras)],
        shared_floor_terms=len(shared),
        covariance_floor_m2=math.fsum(
            a.common[key] * b.common[key] for key in shared
        ),
        assumptions=(
            "Upper bound across input points. Shared workbook and instant "
            "use common nonnegative terms. Other contributions independent. "
            "No spatial model, systematic bias or volume confidence interval."
        ),
    )
    return result


def verify(paths, spec, cancel):
    """Fail closed if the correction differs from the preview."""
    link = spec["water_link"]
    new = linked(pair(paths, cancel=cancel), *link["extra_m"],
                 k=spec["k"], basis=spec["basis"])
    if new != spec:
        raise minlod.LimitError(bi(
            "補正後の不確かさが確認時と異なります。入力を確認してください。",
            "Corrected uncertainties changed after preview. Check inputs.",
        ))
