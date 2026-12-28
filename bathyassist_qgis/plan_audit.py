"""Preview geometry only. Never use screen pixels or the viewport to
count rows."""

import numpy as np
from qgis.core import (
    QgsFeatureRequest,
    QgsRectangle,
    QgsProject,
    QgsCsException,
)

from .engine.core import direct_window
from .i18n import bi

MAX_POINTS = 200000
MAX_PAIRS = 12000000


def classify(row, xy, gap):
    """0 outside, 1 bracket candidate, 2 inside finite band. Start to end."""
    a = np.asarray(row["ab"][0])
    u = np.asarray(row["axis"])
    delta = xy - a
    s = delta @ u
    off = delta @ [-u[1], u[0]]
    length = row["length_m"]
    use = direct_window(s, off, length, row["half_m"], gap)
    interior = use & (s >= 0.0) & (s <= length)
    return use.astype(np.uint8) + interior, off


def estimate(row, xy, gap):
    kind, off = classify(row, xy, gap)
    active = off[kind > 0]
    left = int(np.count_nonzero(active > 1e-6))
    right = int(np.count_nonzero(active < -1e-6))
    used = len(active)
    return dict(
        possible=used,
        bracket=int(np.count_nonzero(kind == 1)),
        left=left,
        right=right,
        axis=used - left - right,
        imbalance=abs(left - right) / used if used else None,
        one_side=bool(used and max(left, right) == used),
    )


def overlapping_bands(rows, gap=0.0):
    (
        "Separating-axis test for oriented rectangles, including touching "
        "edges."
    )
    boxes = []
    conflicts = set()
    for i, r in enumerate(rows):
        if r["half_m"] is None:
            continue
        u = np.asarray(r["axis"])
        axes = np.array([u, [-u[1], u[0]]])
        half = np.array([r["length_m"] / 2 + gap, r["half_m"]])
        center = np.mean(r["ab"], axis=0)
        extent = half @ abs(axes)
        for j, c, ax, h, e in boxes:
            if np.any(abs(center - c) > extent + e + 1e-8):
                continue
            tests = np.vstack([axes, ax])
            if np.all(
                abs(tests @ (center - c))
                <= abs(tests @ axes.T) @ half + abs(tests @ ax.T) @ h + 1e-8
            ):
                conflicts.update((i, j))
        boxes.append((i, center, axes, half, extent))
    return conflicts


def layer_estimates(layer, crs, rows, gap):
    (
        "Read the union bounding box once, independent of zoom and "
        "rendering limits."
    )
    corners = np.asarray([r["ab"] for r in rows]).reshape(-1, 2)
    pad = max(r["half_m"] for r in rows) + gap + 0.01
    rect = QgsRectangle(
        *(corners.min(axis=0) - pad), *(corners.max(axis=0) + pad)
    )
    limit = min(MAX_POINTS, MAX_PAIRS // len(rows))
    overflow = bi("件数上限・集計保留", "Count limit, no estimate")
    try:
        req = QgsFeatureRequest()
        req.setDestinationCrs(crs, QgsProject.instance().transformContext())
        req.setFilterRect(rect)
        req.setNoAttributes()
        req.setLimit(limit + 1)
        coords = []
        for index, feature in enumerate(layer.getFeatures(req)):
            if index >= limit:
                return None, overflow
            for v in feature.geometry().vertices():
                if rect.contains(v.x(), v.y()):
                    coords.append((v.x(), v.y()))
                if len(coords) > limit:
                    return None, overflow
        xy = np.asarray(coords, dtype=float).reshape(-1, 2)
        return [estimate(r, xy, gap) for r in rows], ""
    except (RuntimeError, ValueError, QgsCsException, TypeError):
        return None, bi("座標読込不可", "Point read failed")
