"""Exercise registered CRS conversions with the actual QGIS/PROJ runtime."""
import json
from unittest.mock import patch

import numpy as np
from qgis.core import (
    QgsApplication, QgsCoordinateReferenceSystem, QgsCoordinateTransform,
    QgsCoordinateTransformContext,
)

from bathyassist_qgis import i18n, xyz_crs
from bathyassist_qgis.xyz_crs import resolve, transform


def reject(func, *args, **kwargs):
    try:
        func(*args, **kwargs)
    except ValueError as exc:
        message = str(exc)
        assert message
        assert message.isascii() == (i18n.LANGUAGE == "en") or "±" in message
        return
    raise AssertionError(f"Invalid input accepted by {func.__name__}")


def known_points():
    wgs = resolve("epsg:4326")
    assert isinstance(wgs, QgsCoordinateReferenceSystem)
    assert resolve(" 4326 ") == wgs
    assert resolve(4326) == wgs
    assert resolve(wgs) == wgs
    assert resolve("ESRI:102100").isValid()
    # Independent WGS84 Web Mercator equations.
    lon = np.array([-179., -73., 0., 100., 155.])
    lat = np.array([-70., 40.7, 0., 12., 75.])
    x, y, meta = transform(lon, lat, wgs, 3857)
    expected_x = 6378137.0 * np.radians(lon)
    expected_y = 6378137.0 * np.arcsinh(np.tan(np.radians(lat)))
    np.testing.assert_allclose(x, expected_x, rtol=0, atol=1e-7)
    np.testing.assert_allclose(y, expected_y, rtol=0, atol=1e-7)
    assert meta["target_unit"] == "meters"
    assert meta["source_unit"] == "degrees"
    assert not meta["fallback"] and not meta["project_operation"]
    assert meta["source_crs"] == "EPSG:4326"
    assert meta["target_crs"] == "EPSG:3857"
    json.dumps(meta, allow_nan=False)
    # No changes or shared buffers on the identity path.
    xx, yy, _ = transform(lon, lat, wgs)
    np.testing.assert_array_equal(xx, lon)
    np.testing.assert_array_equal(yy, lat)
    assert not np.shares_memory(lon, xx)
    assert not np.shares_memory(lat, yy)
    print("WGS84 identity, native units and Web Mercator equations")


def regions():
    # QGIS always accepts x=east, y=north here, including JGD2011 X.
    lon, lat, info = transform([0, 1000, 0], [0, 0, 1000], 6678)
    np.testing.assert_allclose([lon[0], lat[0]], [140 + 50 / 60, 40],
                               rtol=0, atol=1e-8)
    assert lon[1] > lon[0] and lat[2] > lat[0]
    assert abs(lon[2] - lon[0]) < 1e-6 and abs(lat[1] - lat[0]) < 1e-6
    assert info["operation"] and info["source_unit"] == "meters"
    assert info["operation_accuracy_m"] == 0 or info["warnings"]
    # WGS84 UTM 56S false northing at the equator.
    e, n, _ = transform([153], [0], "EPSG:4326", "EPSG:32756")
    np.testing.assert_allclose([e[0], n[0]], [500000, 10000000],
                               rtol=0, atol=1e-6)
    for code, x, y in [
        (6678, 140.0, 39.0),
        (32756, 151.2, -33.86),
        (32654, 140.0, 39.0),
        (2263, -73.9857, 40.7484),
    ]:
        lon = np.linspace(x, x + .01, 4099)
        lat = np.linspace(y, y - .01, 4099)
        e, n, forward = transform(lon, lat, 4326, code)
        l, p, inverse = transform(e, n, code)
        if code == 2263:
            assert forward["target_unit"] == "feet us survey"
            assert inverse["source_unit"] == "feet us survey"
            # Values in US survey feet, not metres or angular degrees.
            assert abs(e[0] - 988212) < 50 and abs(n[0] - 211939) < 50
            assert inverse["operation_accuracy_m"] == 0 or inverse["warnings"]
        np.testing.assert_allclose(l, lon, rtol=0, atol=1e-7)
        np.testing.assert_allclose(p, lat, rtol=0, atol=1e-7)
    _, _, meta = transform([0], [0], 4326, 32654)
    assert any("EPSG:32654" in w for w in meta["warnings"])
    print("JGD2011, NAD83 US survey feet and both UTM hemispheres")


def all_utm_zones():
    # Integrate meridional curvature on the WGS84 ellipsoid independently
    # of PROJ. On the central meridian UTM northing follows that arc.
    nodes, weights = np.polynomial.legendre.leggauss(16)
    f = 1 / 298.257223563
    e2 = f * (2 - f)
    peak_m = peak_deg = 0.
    for base, sign, limit, offset in [(32600, 1, 83.9, 0),
                                      (32700, -1, 79.9, 10000000)]:
        lat = sign * np.array([0, 18, 39, 56.4, limit])
        half = np.radians(lat) / 2
        phi = half[:, None] * (nodes + 1)
        radius = 6378137 * (1 - e2) / (1 - e2 * np.sin(phi)**2)**1.5
        central_n = offset + .9996 * half * (radius @ weights)
        y = np.repeat(lat, 5)
        for zone in range(1, 61):
            central = zone * 6 - 183
            x = central + np.tile([0., -1.5, 1.5, -2.95, 2.95], 5)
            east, north, _ = transform(x, y, 4326, base + zone)
            peak_m = max(peak_m, max(abs(east[::5] - 500000)),
                         max(abs(north[::5] - central_n)))
            lon, lat2, _ = transform(east, north, base + zone)
            peak_deg = max(peak_deg, max(abs(lon - x)), max(abs(lat2 - y)))
    assert peak_m < 1e-5 and peak_deg < 1e-9, (peak_m, peak_deg)
    print(f"120 WGS84 UTM CRSs, 600 central checks, 3000 round trips. "
          f"Max central component error {peak_m:.4g} m, "
          f"max round-trip component error {peak_deg:.4g} deg")


def operations():
    ctx = QgsCoordinateTransformContext()
    src, dst = resolve(6678), resolve(4326)
    op = QgsCoordinateTransform(src, dst, ctx)
    spec = op.instantiatedCoordinateOperationDetails().proj
    assert ctx.addCoordinateOperation(src, dst, spec)
    lon, lat, m = transform([0], [0], src, dst, ctx)
    assert m["project_operation"] and not m["inverse_operation"]
    _, _, m = transform(lon, lat, dst, src, ctx)
    assert m["project_operation"] and m["inverse_operation"]
    assert ctx.calculateCoordinateOperation(src, dst) == spec
    ctx.clear()
    assert ctx.addCoordinateOperation(
        src, dst, "+proj=hgridshift +grids=missing_xyz25_grid.gsb", True)
    reject(transform, [0], [0], src, dst, ctx)
    with patch.object(xyz_crs, "QgsCoordinateTransform") as factory:
        mock = factory.return_value
        mock.allowFallbackTransforms.return_value = False
        mock.instantiatedCoordinateOperationDetails.return_value.name = (
            "Ballpark geographic offset")
        reject(transform, [0], [0], src, dst)
        mock.transform.assert_not_called()
    print("Explicit operations, reverse context, missing grid and ballpark")


def invalid():
    for code in (None, "", "EPSG:0", "EPSG:4326+5773", 4978, 4979,
                 5703, 7405, 4807, "WGS84", "+proj=utm +zone=54"):
        reject(resolve, code)
    for x, y in [([], []), (1, 2), ([], [0]), ([[2]], [[1]]),
                 ([np.inf], [1]), ([1], [np.nan]), ([-181], [3]),
                 ([37], [140]), ([1j], [1]), ([False], [0])]:
        reject(transform, x, y, 4326)
    reject(transform, [0, 1e50], [0, 0], 3857)
    reject(transform, [0], [0], 4326, 4979)
    reject(transform, [0], [0], 4326, cancel=lambda: True)
    calls = iter([False, False, True])
    x = np.arange(5000.)
    saved = x.copy()
    reject(transform, x, x, 6678, cancel=lambda: next(calls))
    np.testing.assert_array_equal(x, saved)
    print("Unsupported CRSs, invalid coordinates, axis order and cancel")


if __name__ == "__main__":
    app = QgsApplication([], False)
    app.initQgis()
    try:
        known_points()
        regions()
        all_utm_zones()
        operations()
        invalid()
        print("PASS crs25")
    finally:
        app.exitQgis()
