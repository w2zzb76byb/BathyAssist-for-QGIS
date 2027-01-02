"""Horizontal XY conversions for imported points, using the QGIS PROJ stack.

X and Y are in QGIS visualization order, with the CRS's native units. Assign
the two input columns before this step. No height ever enters the transform.
"""

import hashlib
import math
import re

import numpy as np
from qgis.core import (
    Qgis, QgsCoordinateReferenceSystem as CRS, QgsCoordinateTransform,
    QgsCoordinateTransformContext, QgsCsException, QgsProjUtils, QgsUnitTypes,
)

from .i18n import bi


def resolve(value):
    """Resolve a registered horizontal CRS without processing file names."""
    if isinstance(value, CRS):
        crs = CRS(value)
    else:
        key = str(value).strip()
        if re.fullmatch(r"[0-9]+", key):
            key = "EPSG:" + key
        if not re.fullmatch(r"[A-Za-z][\w.-]{0,30}:[\w.-]{1,64}", key):
            raise ValueError(bi(
                "水平座標系を EPSG:6678 などの識別子で指定してください。",
                "Specify the horizontal CRS by identifier, e.g. EPSG:6678.",
            ))
        crs = CRS.fromOgcWmsCrs(key.upper())
    if (not crs.isValid() or not crs.authid()
            or crs.type() not in (
                Qgis.CrsType.Geographic2d, Qgis.CrsType.Projected,
                Qgis.CrsType.DerivedProjected,
            ) or crs.hasVerticalAxis() or crs.celestialBodyName() != "Earth"
            or crs.mapUnits() == Qgis.DistanceUnit.Unknown
            or crs.isGeographic() != (
                crs.mapUnits() == Qgis.DistanceUnit.Degrees)):
        raise ValueError(bi(
            "地球上の2次元水平座標系を選択してください。地理座標は度を使います。",
            "Select a registered 2D Earth CRS. Geographic units must be "
            "degrees. Exclude vertical, compound and geocentric systems.",
        ))
    return crs


def _check(cancel):
    if cancel is not None and cancel():
        raise ValueError(bi("中断しました。", "Cancelled."))


def _points(x, y, crs):
    if (not np.all(np.isfinite(x)) or not np.all(np.isfinite(y))
            or (crs.isGeographic()
                and (x.min() < -180 or x.max() > 180
                     or y.min() < -90 or y.max() > 90))):
        raise ValueError(bi(
            "水平座標が範囲外です。列の順序・単位・座標系を確認してください。"
            "経度は±180°以内、緯度は±90°以内です。",
            "Invalid horizontal coordinates. Check column order, units "
            "and CRS. Longitude must be within ±180°, latitude ±90°.",
        ))


def _operation(src, dst, context):
    ctx = (QgsCoordinateTransformContext() if context is None
           else QgsCoordinateTransformContext(context))
    tx = QgsCoordinateTransform(src, dst, ctx)
    tx.setBallparkTransformsAreAppropriate(False)
    tx.setAllowFallbackTransforms(False)
    tx.disableFallbackOperationHandler(True)
    actual = tx.instantiatedCoordinateOperationDetails()
    requested = ctx.calculateCoordinateOperation(src, dst)
    # QGIS may have silently substituted another pipeline at construction
    # time, before the first point. Check both the pipeline and later calls.
    if (not tx.isValid() or tx.allowFallbackTransforms()
            or not actual.isAvailable or not actual.proj
            or "ballpark" in actual.name.casefold()
            or (requested and requested.split() != actual.proj.split())):
        raise ValueError(bi(
            "指定どおりの水平変換を利用できません。座標系・変換方法・必要な"
            "グリッドを確認してください。概略変換は使えません。",
            "No verified horizontal operation. Check the CRS, coordinate "
            "operation and required grids. Ballpark transforms are disabled.",
        ))
    return tx, actual, bool(requested), ctx.mustReverseCoordinateOperation(
        src, dst)


def _extent_warning(lon, lat, bounds, name, warnings):
    if bounds.isNull() or bounds.height() <= 0:
        return
    west, east = bounds.xMinimum(), bounds.xMaximum()
    south, north = bounds.yMinimum(), bounds.yMaximum()
    # Some EPSG areas straddle the antimeridian (west > east).
    if west > east:
        outside = (lon < west) & (lon > east)
    else:
        outside = (lon < west) | (lon > east)
    count = int(np.count_nonzero(outside | (lat < south) | (lat > north)))
    if count:
        warnings.append(bi(
            "{} の適用範囲の外接枠外に {} 点。系番号・単位・列の順序を確認してください。",
            "{} points outside area-of-use bounds = {}. Verify the zone, "
            "units and column order.",
        ).format(name, count))


def _no_fallback(tx):
    if tx.fallbackOperationOccurred():
        raise ValueError(bi(
            "水平座標の代替変換を検出したため停止しました。",
            "Stopped because a fallback transform occurred.",
        ))


def _convert(tx, src, east, north, cancel):
    # Outside the valid world a projection can wrap a nonsense easting
    # to a valid longitude. Reject grossly non-invertible projected inputs.
    # This check says nothing about actual positional accuracy.
    scale = (None if src.isGeographic() else QgsUnitTypes.fromUnitToUnitFactor(
        src.mapUnits(), Qgis.DistanceUnit.Meters))
    for i in range(len(east)):
        if i % 2048 == 0:
            _check(cancel)
        x, y = float(east[i]), float(north[i])
        p = tx.transform(x, y)
        _no_fallback(tx)
        if scale is not None:
            q = tx.transform(p, Qgis.TransformDirection.Reverse)
            _no_fallback(tx)
            residual = math.hypot(q.x() - x, q.y() - y) * scale
            if not math.isfinite(residual) or residual > 1:
                raise ValueError(bi(
                    "逆変換できないか、往復差が 1 m を超えました。"
                    "系番号・単位・列の順序を確認してください。",
                    "Projected XY failed a 1 m round-trip check. Verify "
                    "zone, units and column order.",
                ))
        east[i], north[i] = p.x(), p.y()


def transform(x, y, source, target="EPSG:4326", context=None, cancel=None):
    """Return independent 1-D float arrays and JSON-safe operation metadata.

    Pass a snapshot of the project's transform context from the GUI thread
    to use project overrides. The default uses the local QGIS operation.
    """
    _check(cancel)
    src, dst = resolve(source), resolve(target)
    try:
        a, b = np.asarray(x), np.asarray(y)
        if (a.ndim != 1 or b.shape != a.shape or not len(a)
                or a.dtype.kind not in "iuf" or b.dtype.kind not in "iuf"):
            raise ValueError
        east, north = a.astype(float), b.astype(float)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(bi(
            "東西・南北座標に同じ長さの空でない数値列を指定してください。",
            "Supply two nonempty numeric coordinate columns of equal length.",
        )) from exc
    _points(east, north, src)
    warnings = []
    for crs in (src, dst):
        axes = crs.axisOrdering()
        if set(axes) != {Qgis.CrsAxisDirection.East,
                         Qgis.CrsAxisDirection.North}:
            warnings.append(bi(
                "{} は特殊な軸方向です。QGIS の X・Y の向きと符号を確認してください。",
                "{} uses unusual axes. Verify QGIS X/Y directions and signs.",
            ).format(crs.authid()))
    try:
        tx, op, configured, reverse = _operation(src, dst, context)
        if not tx.isShortCircuited():
            _convert(tx, src, east, north, cancel)
    except QgsCsException as exc:
        raise ValueError(bi(
            "水平座標を変換できません。座標系・単位・範囲を確認してください。",
            "Horizontal transform failed. Check CRS, units and extent.",
        )) from exc
    _check(cancel)
    _points(east, north, dst)
    if src.authid() == "EPSG:4326" or dst.authid() == "EPSG:4326":
        lon, lat = (a, b) if src.authid() == "EPSG:4326" else (east, north)
        for crs in (src, dst):
            if crs.authid() != "EPSG:4326":
                _extent_warning(lon, lat, crs.bounds(), crs.authid(), warnings)
        _extent_warning(lon, lat, op.bounds, bi("変換", "Operation"), warnings)
    accuracy = op.accuracy
    if not math.isfinite(accuracy) or accuracy < 0:
        accuracy = None
        warnings.append(bi(
            "水平変換の公称精度は不明です。基準点で照合してください。",
            "Horizontal operation accuracy unknown. Check control points.",
        ))
    elif accuracy > 0:
        warnings.append(bi(
            "水平変換の公称精度は {} m です。測量精度とは別に確認してください。",
            "Reported horizontal operation accuracy is {} m. Verify "
            "survey accuracy separately.",
        ).format(f"{accuracy:g}"))
    return east, north, {
        "source_crs": src.authid(), "target_crs": dst.authid(),
        "source_unit": QgsUnitTypes.encodeUnit(src.mapUnits()),
        "target_unit": QgsUnitTypes.encodeUnit(dst.mapUnits()),
        "operation": op.name, "operation_accuracy_m": accuracy,
        "project_operation": configured, "inverse_operation": reverse,
        "operation_sha256": hashlib.sha256(op.proj.encode()).hexdigest(),
        "proj_version": (f"{QgsProjUtils.projVersionMajor()}."
                         f"{QgsProjUtils.projVersionMinor()}"),
        "fallback": False, "warnings": warnings,
    }
