"""Local transect constraints. Only reference axes change, never soundings."""

from dataclasses import dataclass, asdict
import math

import numpy as np

from . import merge
from .i18n import bi


@dataclass(frozen=True)
class Rule:
    mode: str = "off"
    target: float = 0.0
    percent: float = 100.0

    def validate(self, *, length=False):
        if (
            self.mode
            not in (
                ("off", "auto", "manual", "common", "shortest")
                if length
                else ("off", "auto", "manual")
            )
            or (self.mode in ("common", "shortest") and self.percent != 100)
            or not 0 <= self.percent <= 100
            or not math.isfinite(self.target)
            or (self.mode == "manual" and not 0.01 <= self.target <= 100000)
        ):
            raise ValueError(
                bi(
                    "条件・指定値（0.01～100000 m）・調整率を確認してください。",
                    "Check rule, target (0.01 to 100000 m) and strength.",
                )
            )

    @property
    def active(self):
        return self.mode != "off" and self.percent > 0

    def mix(self, initial, target):
        if not self.active:
            return initial
        if self.percent == 100:
            return target
        return initial + (target - initial) * (self.percent / 100)


@dataclass(frozen=True)
class Plan:
    spacing: Rule = Rule()
    length: Rule = Rule()
    band: Rule = Rule()
    base_half_m: float = 3.0
    auto_cap_m: float = 5.0
    max_shift_m: float = 2.0
    gap_tolerance_m: float | None = None

    auto_floor_m: float = 0.1
    per_section: bool = False

    def validate(self, parallel):
        self.spacing.validate()
        self.length.validate(length=True)
        self.band.validate()
        if (
            not 0.01 <= self.auto_floor_m <= self.auto_cap_m
            or type(self.per_section) is not bool
        ):
            raise ValueError(
                bi(
                    "自動半幅の下限と上限を確認してください。",
                    "Check automatic half-width bounds.",
                )
            )
        if self.spacing.active and not parallel:
            raise ValueError(
                bi(
                    "間隔を指定するには平行制約を選択してください。",
                    "Enable parallel axes to constrain spacing.",
                )
            )
        tol = self.gap_tolerance_m
        if tol is not None and (
            not 0 <= tol <= 100000 or not self.spacing.active
        ):
            raise ValueError(
                bi(
                    "間隔の条件と許容差を確認してください。",
                    "Check the active spacing rule and tolerance.",
                )
            )
        if not (
            0.01 <= self.base_half_m <= 100000
            and 0.1 <= self.auto_cap_m <= 100000
            and 0 <= self.max_shift_m <= 100000
        ):
            raise ValueError(
                bi(
                    "半幅・上限・移動上限を確認してください。",
                    "Check half-width, cap and shift limit.",
                )
            )


def _independent(rows, end, method, limits):
    out = []
    for key in sorted({r["group"] for r in rows}):
        subset = [r for r in rows if r["group"] == key]
        if len(subset) > 1:
            base = merge.combine(subset, end, method, limits)
        else:
            base = dict(
                inputs=subset,
                weights=[1.0],
                ab=subset[0]["ab"],
                rmse_m=None,
            )
        ab = np.array(base["ab"], float)
        u = ab[1] - ab[0]
        u /= np.linalg.norm(u)
        n = np.array([-u[1], u[0]])
        out.append(
            dict(
                group=key,
                inputs=base["inputs"],
                weights=base["weights"],
                before=base,
                axis=u.tolist(),
                ab=base["ab"],
                offset_m=float(ab.mean(axis=0) @ n),
                angle_correction_deg=0.0,
                limits=list(limits),
                method=method,
                end=end,
                rmse_m=base["rmse_m"],
            )
        )
    return out


def spacing_fit(offsets, cfg):
    """Sort by physical position. Preserve the group centroid, not the IDs."""
    pos = np.asarray(offsets, float)
    order = np.argsort(pos)
    out = pos.copy()
    target = None
    if cfg.spacing.active:
        if len(pos) < 2 or np.any(np.diff(pos[order]) < 0.01):
            raise ValueError(
                bi(
                    "異なる位置を2つ以上選択してください。",
                    "Select at least two distinct positions.",
                )
            )
        rank = np.arange(len(order)) - (len(order) - 1) / 2
        target = (
            float(rank @ (pos[order] - pos.mean()) / (rank @ rank))
            if cfg.spacing.mode == "auto"
            else cfg.spacing.target
        )
        gaps = cfg.spacing.mix(
            np.diff(pos[order]), np.full(len(rank) - 1, target)
        )
        tol = cfg.gap_tolerance_m
        if tol is not None:
            gaps = np.clip(gaps, target - tol, target + tol)
        x = np.r_[0.0, np.cumsum(gaps)]
        out[order] = pos.mean() + (x - x.mean())
        largest = float(np.max(np.abs(out - pos)))
        if largest > cfg.max_shift_m + 1e-8:
            raise ValueError(
                bi(
                    "間隔変更による最大移動 {:.3f} m が上限 {:.3f} m を超えます。"
                    "測線の抜け・対応・間隔を確認してください。",
                    "Spacing shifts a line by {:.3f} m, above {:.3f} m. "
                    "Check for missing positions, matching and spacing.",
                ).format(largest, cfg.max_shift_m)
            )
    return order, out, target


def fit(
    rows,
    cfg,
    end=0,
    method=0,
    limits=(2.0, 12.0, 0.5),
    parallel=True,
    bearing=None,
):
    """Keep the old validation and estimation ahead of all new rules."""
    cfg.validate(parallel)
    if (
        not rows
        or len(set(r["id"] for r in rows)) != len(rows)
        or any(
            not str(r["group"]).strip() or r.get("derived") for r in rows
        )
    ):
        raise ValueError(
            bi(
                "重複のない元候補とグループを指定してください。",
                "Use distinct source lines with group IDs.",
            )
        )
    if (
        end not in (0, 1, 2)
        or method not in (0, 1, 2)
        or len(limits) != 3
        or not np.isfinite(limits).all()
        or not (
            0 <= limits[0] and 0 <= limits[1] < 90 and 0 <= limits[2] <= 1
        )
    ):
        raise ValueError(
            bi("統合条件を確認してください。", "Check merge limits.")
        )
    for r in rows:
        ab = np.asarray(r["ab"], float)
        if (
            ab.shape != (2, 2)
            or not np.isfinite(ab).all()
            or np.linalg.norm(ab[1] - ab[0]) < 0.001
        ):
            raise ValueError(bi("端点が不正です。", "Invalid endpoints."))
    if parallel:
        base = merge.parallel(rows, end, method, limits, bearing)
    else:
        base = _independent(rows, end, method, limits)
    positions = np.array([r["offset_m"] for r in base])
    order, offsets, gap = spacing_fit(positions, cfg)
    lengths = np.array(
        [np.linalg.norm(np.subtract(*r["ab"])) for r in base]
    )
    target = (
        (
            float(np.median(lengths))
            if cfg.length.mode == "auto"
            else cfg.length.target
        )
        if cfg.length.active
        else None
    )
    rank = {i: j for j, i in enumerate(order)}
    # Compute the intersection on each final axis. Normal shifts leave its
    # along-axis coordinates unchanged, even for non-centred source tracks.
    spans = []
    for r in base:
        projection = np.sort(
            np.asarray([t["ab"] for t in r["inputs"]])
            @ np.asarray(r["axis"]),
            axis=1,
        )
        spans.append(
            (float(max(projection[:, 0])), float(min(projection[:, 1])))
        )
    shortest = min(b - a for a, b in spans)
    if cfg.length.mode in ("common", "shortest") and shortest < 0.001:
        raise ValueError(
            bi("共通投影区間が短すぎます。", "No usable common span.")
        )
    results = []
    envelopes = []
    for i, r in enumerate(base):
        u = np.array(r["axis"])
        n = np.array([-u[1], u[0]])
        old = np.asarray(r["ab"])
        center = old.mean(axis=0)
        shift = float(offsets[i] - positions[i])
        common = spans[i]
        local_target = target
        if cfg.length.mode in ("common", "shortest"):
            local_target = (
                shortest
                if cfg.length.mode == "shortest"
                else common[1] - common[0]
            )
            center = center + (np.mean(common) - center @ u) * u
        length = float(cfg.length.mix(lengths[i], local_target))
        ab = old + shift * n
        if cfg.length.active:
            ab = center + shift * n + np.outer([-length / 2, length / 2], u)
        sources = np.asarray([row["ab"] for row in r["inputs"]], float)
        residual = sources @ n - offsets[i]
        means = residual.mean(axis=1)
        per_group = []
        for line, dist in zip(r["inputs"], residual):
            p95 = line.get("p95_cross_m")
            if p95 is not None and np.isfinite(p95) and p95 >= 0:
                per_group.append(float(p95 + max(abs(dist))))
        if cfg.band.active and cfg.band.mode == "auto":
            if len(per_group) != len(sources):
                raise ValueError(
                    bi(
                        "自動半幅には未編集の検出候補のP95が必要です。"
                        "元候補を再検出するか手動指定してください。",
                        "Automatic width needs P95 for every unedited "
                        "detection. "
                        "Detect again or specify a width.",
                    )
                )
            envelopes.extend(per_group)
        j = rank[i]
        prev = order[j - 1] if parallel and j else None
        low, high = ab @ u
        common_length = max(0.0, min(common[1], high) - max(common[0], low))
        results.append(
            dict(
                schema=1,
                group=r["group"],
                parallel=bool(parallel),
                limits=list(limits),
                end=end,
                method=method,
                bearing=bearing if parallel else None,
                rules=asdict(cfg),
                axis=u.tolist(),
                inputs=r["inputs"],
                weights=r["weights"],
                independent_ab=r["before"]["ab"],
                baseline_ab=r["ab"],
                ab=ab.tolist(),
                rotation_deg=r["angle_correction_deg"],
                previous=base[prev]["group"] if prev is not None else None,
                gap_before_m=float(positions[i] - positions[prev])
                if prev is not None
                else None,
                gap_after_m=float(offsets[i] - offsets[prev])
                if prev is not None
                else None,
                target_gap_m=gap,
                target_length_m=local_target,
                common_stations_m=[float(x - low) for x in common],
                length_before_m=float(lengths[i]),
                length_m=length,
                spacing_shift_m=shift,
                residual_m=means.tolist(),
                rms_m=float(np.sqrt(np.dot(r["weights"], means**2))),
                max_end_offset_m=float(np.max(abs(residual))),
                outside_common_m=max(0.0, float(length - common_length)),
                envelope_m=max(per_group) if per_group else None,
            )
        )
    common_envelope = max(envelopes) if envelopes else None
    for r in results:
        desired = cfg.band.target if cfg.band.active else None
        clipped = raised = False
        if envelopes:
            envelope = (
                r["envelope_m"] if cfg.per_section else common_envelope
            )
            desired = max(cfg.auto_floor_m, min(cfg.auto_cap_m, envelope))
            clipped, raised = (
                envelope > cfg.auto_cap_m,
                envelope < cfg.auto_floor_m,
            )
        width = (
            cfg.band.mix(cfg.base_half_m, desired)
            if cfg.band.active
            else None
        )
        if envelopes:
            clipped |= width > cfg.auto_cap_m
            raised |= width < cfg.auto_floor_m
            width = max(cfg.auto_floor_m, min(cfg.auto_cap_m, width))
        r.update(
            half_m=width,
            target_half_m=desired,
            auto_clipped=bool(clipped),
            auto_raised=bool(raised),
        )
    return [results[i] for i in order] if parallel else results


def width_from_details(details):
    """None means keep the user's profile width. Never guess mixed widths."""
    widths = set()
    for info in details:
        half = info.get("plan", {}).get("half_m")
        if half is not None and (
            type(half) not in (int, float) or not 0.01 <= half <= 100000
        ):
            raise ValueError(
                bi("保存した半幅が不正です。", "Invalid stored half-width.")
            )
        widths.add(half)
    if len(widths) > 1:
        raise ValueError(
            bi(
                "計画半幅が混在しています。確定線を分けるか、計画半幅の使用を解除してください。",
                "Mixed half-widths. Separate the layers or turn off "
                "planned width.",
            )
        )
    return next(iter(widths), None)


def verified_widths(details, ab):
    """Do not apply a saved plan automatically after manual line edits."""
    from .engine.core import to_xy

    widths = {uid: width_from_details([info]) for uid, info in details}
    by_id = dict(ab)
    if len(widths) != len(details) or set(widths) != set(by_id):
        raise ValueError(
            bi("計画測線のIDを確認してください。", "Check plan IDs.")
        )
    if not any(widths.values()):
        return {}
    if len(set(widths.values())) > 1 and (
        None in widths.values()
        or not all(
            info["plan"].get("rules", {}).get("per_section") is True
            for _, info in details
        )
    ):
        width_from_details(
            [info for _, info in details]
        )  # refuses ambiguous legacy sets
    for uid, info in details:
        src = np.asarray(info["plan"]["ab"], float)
        current = to_xy(by_id[uid], info["origin_lat_lon"])
        if src.shape != (2, 2) or not any(
            np.allclose(a, src, atol=1e-5, rtol=0)
            for a in (current, current[::-1])
        ):
            raise ValueError(
                bi(
                    "計画後に端点が変わりました。再作成するか、計画半幅を解除してください。",
                    "Edited endpoints. Rebuild the plan or disable planned "
                    "width.",
                )
            )
    return widths


def verified_half(details, ab):
    """Scalar API for callers requiring uniform widths."""
    verified_widths(details, ab)
    return width_from_details([info for _, info in details])


def profile_summary(p, survey):
    length = float(np.diff(p.s)[p.valid_edges].sum())
    off = p.left_offset_m
    sides = p.metadata["offset_summary"]
    return dict(
        imbalance=(
            abs(sides["left_count"] - sides["right_count"]) / len(off)
            if len(off)
            else None
        ),
        lateral_p95_m=float(np.percentile(abs(off), 95))
        if len(off)
        else None,
        supported_m=length,
        fraction=length / p.section.length,
        n_used=len(p.raw_rows),
        n_excluded=len(survey.data) - len(p.raw_rows),
        bracket_rows=int(
            np.sum((p.raw_s < 0) | (p.raw_s > p.section.length))
        ),
        lateral_rms_m=p.metadata["cross_distance_rms_m"],
        **p.metadata["offset_summary"],
    )


def point_audit(survey, profile, origin):
    (
        "One row per observation. Membership is taken from the actual "
        "calculation."
    )
    from .engine.core import coordinate_mask, to_xy

    sec = profile.section
    valid = coordinate_mask(survey)
    points = to_xy(survey.data[valid, :2], origin) - sec.a
    direction = sec.direction
    coord = iter(
        zip(
            points @ direction,
            points @ np.array([-direction[1], direction[0]]),
        )
    )
    chosen = np.isin(survey.rows, profile.raw_rows)
    for row, ok, used in zip(survey.rows, valid, chosen):
        if not ok:
            yield (row, "invalid_xy", None, None)
        else:
            x, off = next(coord)
            state = "excluded"
            if used:
                state = "used" if 0 <= x <= sec.length else "used_bracket"
            yield (row, state, x, off)
