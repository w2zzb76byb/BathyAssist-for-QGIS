"""Only fixed fields may enter the shareable QGIS diagnostic record."""

from .i18n import tr as _t
import platform
import sys
from qgis.core import Qgis, QgsMessageLog
from qgis.PyQt.QtCore import QT_VERSION_STR
from qgis.PyQt.QtWidgets import QMessageBox


def record(error):
    if isinstance(error, ImportError):
        code = "RX01"
    elif isinstance(error, MemoryError):
        code = "RX04"
    elif isinstance(error, OSError):
        code = "RX02"
    elif isinstance(error, ValueError):
        code = "RX03"
    else:
        code = "RX99"
    system = platform.system()
    if system not in ("Linux", "Windows", "Darwin"):
        system = "Other"
    return (
        f"{code} BathyAssist 0.22.0-dev2 OS={system}"
        f" QGIS={Qgis.QGIS_VERSION_INT}"
        f" Qt={QT_VERSION_STR}"
        f" Python={sys.version_info.major}.{sys.version_info.minor}"
    )


def warn(parent, error):
    line = record(error)
    QgsMessageLog.logMessage(line, "BathyAssist", Qgis.MessageLevel.Warning)
    from .i18n import bi
    hints = {
        "RX04": bi(
            "メモリ不足。対象範囲を狭めるか、格子間隔を広げてください。",
            "Out of memory. Reduce the extent or increase cell spacing.",
        ),
        "RX01": _t(
            "QGIS付属環境の NumPy、SciPy、Matplotlib、GDAL/OGR、PROJ"
            " を確認してください。"
        ),
        "RX02": _t(
            "保存先の空き容量、アクセス権とファイルの使用状況を確認してください。"
        ),
        "RX03": _t("入力条件、レイヤと基準を確認してください。"),
        "RX99": _t("出力を確認し、人工デモで再現するか確認してください。"),
    }
    # Details may identify a local file. Keep them out of the diagnostic
    # record.
    detail = str(error) if isinstance(error, ValueError) else ""
    QMessageBox.warning(
        parent,
        "BathyAssist",
        line
        + "\n"
        + hints[line[:4]]
        + (_t("\n以下は端末内専用・共有不可\n") + detail if detail else ""),
    )
