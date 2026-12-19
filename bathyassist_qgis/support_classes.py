"""Stable values used in GeoPackage, raster, preview and layout, in
code order."""

from .i18n import tr as _t
import numpy as np

CLASSES = (
    (-1, "#ffffff", _t("領域外")),
    (0, "#939ca8", _t("両日なし")),
    (1, "#f3bd49", _t("元のみ")),
    (2, "#ac78d2", _t("先のみ")),
    (3, "#248b71", _t("共通")),
)


def entries(single=False):
    if single:
        return (
            CLASSES[0],
            (0, CLASSES[1][1], _t("未支持")),
            (1, CLASSES[4][1], _t("単日支持")),
        )
    return CLASSES


def classify(mask, z):
    if len(z) not in (1, 2):
        raise ValueError(_t("支持区分は単日または2日比較のみです。"))
    values = sum((1 << j) * np.isfinite(a) for j, a in enumerate(z))
    return np.where(mask, values, -1)


def north_up(codes):
    """South-first EN grid to a north-first RGB image, no interpolation."""
    if not np.isin(codes, [code for code, _, _ in CLASSES]).all():
        raise ValueError(_t("支持区分コードが不正です。"))
    rgb = np.array(
        [list(bytes.fromhex(hex_color[1:])) for _, hex_color, _ in CLASSES],
        dtype=np.uint8,
    )
    return np.ascontiguousarray(rgb[codes[::-1].astype(np.int16) + 1])
