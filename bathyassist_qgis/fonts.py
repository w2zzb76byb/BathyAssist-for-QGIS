"""Choose an installed face without inheriting the host UI font."""

from qgis.PyQt.QtGui import QFont, QFontDatabase


def label_font(size):
    try:
        installed = set(QFontDatabase.families())
    except TypeError:  # Qt 5 uses an instance method.
        installed = set(QFontDatabase().families())
    for name in (
        "Yu Gothic",
        "Meiryo",
        "Noto Sans CJK JP",
        "Hiragino Sans",
        "MS Gothic",
        "DejaVu Sans",
        "Arial",
    ):
        if name in installed:
            break
    face = QFont(name)
    face.setPointSizeF(float(size))
    return face
