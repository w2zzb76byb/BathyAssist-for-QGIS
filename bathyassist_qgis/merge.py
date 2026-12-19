"""Undirected axes in a single local EN frame. No point relocation."""

from .i18n import tr as _t
from collections import Counter
import numpy as np


def combine(records, end=0, method=0, limits=(2.0, 12.0, 0.5)):
    rows = sorted(records, key=lambda r: r["id"])
    n = len(rows)
    if (
        n < 2
        or len({r["id"] for r in rows}) != n
        or any(r.get("derived") for r in rows)
    ):
        raise ValueError(
            _t(
                "異なる元候補を2本以上選択してください。統合済みの線は再統合できません。"
            )
        )
    if len({r["group"] for r in rows}) != 1:
        raise ValueError(_t("測線グループが異なります。"))
    dates = Counter(r["date"] for r in rows)
    if not method and any(
        not d or d in (_t("不明"), "unknown", "unknown-date") or "~" in d
        for d in dates
    ):
        raise ValueError(
            _t("調査日不明。日を確認するか候補等重みを選択してください。")
        )
    if not (
        np.isfinite(limits).all()
        and limits[0] >= 0
        and 0 <= limits[1] < 90
        and 0 <= limits[2] <= 1
    ):
        raise ValueError(_t("距離・角度・重複率を確認してください。"))
    w = np.array([
        1 / n if method else 1 / (len(dates) * dates[r["date"]])
        for r in rows
    ])
    ab = np.asarray([r["ab"] for r in rows], float)
    if ab.shape != (n, 2, 2) or not np.isfinite(ab).all():
        raise ValueError(_t("端点が不正です。"))
    u = ab[:, 1] - ab[:, 0]
    length = np.linalg.norm(u, axis=1)
    if min(length) < 0.001:
        raise ValueError(_t("極短測線です。"))
    u /= length[:, None]
    angles = np.degrees(np.arccos(np.clip(abs(u @ u.T), 0, 1)))
    axis = np.linalg.eigh((u.T * w) @ u)[1][:, -1]
    if axis[np.argmax(abs(axis))] < 0:
        axis = -axis
    normal = np.array([-axis[1], axis[0]])
    spans = np.sort(ab @ axis, axis=1)
    a, b = spans.T
    common = [max(a), min(b)]
    union = [min(a), max(b)]
    overlap = (common[1] - common[0]) / (union[1] - union[0])
    pos = ab.mean(axis=1) @ normal
    if (
        np.ptp(pos) > limits[0]
        or angles.max() > limits[1] + 1e-7
        or overlap < limits[2]
        or common[1] - common[0] < 0.001
    ):
        raise ValueError(
            _t("統合保留。次の条件と許容値を確認してください。\n")
            + diagnosis(np.ptp(pos), angles.max(), overlap, limits)
        )
    offset = np.median(pos) if method == 2 else w @ pos
    result = (
        np.outer([common, np.median(spans, axis=0), union][end], axis)
        + offset * normal
    )
    residual = pos - offset
    return dict(
        inputs=rows,
        weights=w.tolist(),
        method=["date", "equal", "median_position"][method],
        days=len(dates),
        end_method=["common", "median", "union"][end],
        limits=list(limits),
        common=common,
        union=union,
        overlap=overlap,
        spans=spans.tolist(),
        lengths=length.tolist(),
        residual_m=residual.tolist(),
        angle_deg=np.degrees(
            np.arccos(np.clip(abs(u @ axis), 0, 1))
        ).tolist(),
        angle_max_deg=angles.max(),
        center_distance_m=np.linalg.norm(
            ab.mean(axis=1) - result.mean(axis=0), axis=1
        ).tolist(),
        rmse_m=np.sqrt(w @ (residual**2)),
        normal_range_m=np.ptp(pos),
        ab=result.tolist(),
    )


def diagnosis(distance, angle, overlap, limits):
    return "\n".join(
        f"{name}　{value:.5g} {sign}"
        f" {threshold:g}　{_t('適合') if ok else _t('保留')}"
        for name, value, sign, threshold, ok in [
            (
                _t("中心法線差 m"),
                distance,
                "≤",
                limits[0],
                distance <= limits[0],
            ),
            (
                _t("最大角度差 °"),
                angle,
                "≤",
                limits[1],
                angle <= limits[1] + 1e-7,
            ),
            (
                _t("重複率"),
                overlap,
                "≥",
                limits[2],
                overlap >= limits[2] and overlap > 0,
            ),
        ]
    )


def parallel(rows, end=0, method=0, limits=(2, 12, 0.5), bearing=None):
    """Equal group weights. Keep separate perpendicular offsets."""
    groups = sorted(set(r["group"] for r in rows))
    if len(groups) < 2 or len(set(r["id"] for r in rows)) != len(rows):
        raise ValueError(
            _t("2横断位置以上を指定し、重複出典を外してください。")
        )
    matrix = np.zeros((2, 2))
    data = []
    for g in groups:
        subset = sorted(
            (r for r in rows if r["group"] == g), key=lambda r: r["id"]
        )
        ab = np.array([r["ab"] for r in subset], float)
        dirs = ab[:, 1] - ab[:, 0]
        length = np.linalg.norm(dirs, axis=1)
        if not np.isfinite(ab).all() or np.min(length) < 0.001:
            raise ValueError(_t("端点または長さが不正です。"))
        dirs /= length[:, None]
        if len(subset) > 1:
            old = combine(subset, end, method, limits)
        else:
            old = dict(
                inputs=subset,
                weights=[1.0],
                ab=subset[0]["ab"],
                rmse_m=None,
            )
        weights = np.asarray(old["weights"])
        matrix += (dirs.T * weights) @ dirs / len(groups)
        data.append((g, ab, dirs, old, weights))
    eig, vec = np.linalg.eigh(matrix)
    u = vec[:, -1]
    if bearing is None:
        if eig[1] - eig[0] < 0.05:
            raise ValueError(
                _t("軸の方向が不定です。対象グループを確認してください。")
            )
        if u[np.argmax(abs(u))] < 0:
            u = -u
    else:
        if not 0 <= bearing < 360:
            raise ValueError(_t("計画方位は0°以上360°未満です。"))
        u = np.array(
            [np.sin(np.radians(bearing)), np.cos(np.radians(bearing))]
        )
    n = np.array([-u[1], u[0]])
    result = []
    for g, ab, dirs, old, w in data:
        spans = np.sort(ab @ u, axis=1)
        a, b = spans.T
        common = [max(a), min(b)]
        union = [min(a), max(b)]
        width = common[1] - common[0]
        overlap = width / max(1e-15, union[1] - union[0])
        position = ab.mean(axis=1) @ n
        angles = np.degrees(np.arccos(np.clip(abs(dirs @ u), 0, 1)))
        if (
            width < 0.001
            or overlap < limits[2]
            or max(angles) > limits[1] + 1e-7
            or np.ptp(position) > limits[0]
        ):
            raise ValueError(
                g
                + _t(" 制約後の支持または方向が不適切です。\n")
                + diagnosis(np.ptp(position), max(angles), overlap, limits)
            )
        c = float(np.median(position) if method == 2 else w @ position)
        after = (
            np.outer([common, np.median(spans, axis=0), union][end], u)
            + c * n
        )
        before = np.array(old["ab"])
        axis = before[1] - before[0]
        axis = axis / np.linalg.norm(axis)
        result.append(
            dict(
                group=g,
                inputs=old["inputs"],
                weights=w.tolist(),
                group_weight=1 / len(groups),
                before=old,
                axis=u.tolist(),
                before_axis=axis.tolist(),
                bearing=bearing,
                eigenvalues=eig.tolist(),
                offset_m=c,
                angle_correction_deg=float(
                    np.degrees(np.arccos(np.clip(abs(axis @ u), 0, 1)))
                ),
                reversed=bool(axis @ u < 0),
                shift_m=float(
                    np.linalg.norm(before.mean(axis=0) - after.mean(axis=0))
                ),
                angle_deg=angles.tolist(),
                common=common,
                spans=spans.tolist(),
                overlap=overlap,
                residual_m=(position - c).tolist(),
                rmse_m=(
                    float(np.sqrt(w @ ((position - c) ** 2)))
                    if len(ab) > 1
                    else None
                ),
                ab=after.tolist(),
                limits=list(limits),
                end=end,
                method=method,
            )
        )
    for r in result:
        r["spacing_m"] = {}
        for t in result:
            if t is r:
                continue
            diff = abs(r["offset_m"] - t["offset_m"])
            if diff < 0.01:
                raise ValueError(
                    _t(
                        "別グループがほぼ同位置（1 cm未満）です。対応を確認してください。"
                    )
                )
            before = np.mean(r["before"]["ab"], axis=0) - np.mean(
                t["before"]["ab"], axis=0
            )
            r["spacing_m"][t["group"]] = [abs(before @ n), diff]
    return result
