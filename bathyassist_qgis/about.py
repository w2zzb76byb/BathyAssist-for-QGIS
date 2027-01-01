"""Local About dialog. Only explicit button clicks open the two fixed URLs."""

import sys
from pathlib import Path
from qgis.core import Qgis
from qgis.PyQt.QtCore import Qt, QUrl, PYQT_VERSION_STR, qVersion
from qgis.PyQt.QtGui import QDesktopServices, QIcon
from qgis.PyQt.QtWidgets import (
    QApplication,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
)
from .i18n import bi

REPO = "https://github.com/w2zzb76byb/BathyAssist-for-QGIS"
GUIDE = REPO + "#readme"
ISSUES = REPO + "/issues"


def environment():
    """Limit the clipboard to software versions and the OS family."""
    os_name = {"win32": "Windows", "darwin": "macOS", "linux": "Linux"}.get(
        sys.platform, "Other"
    )
    v = Qgis.QGIS_VERSION_INT
    py = ".".join(map(str, sys.version_info[:3]))
    return (
        "BathyAssist 0.22.0-dev3\n"
        f"QGIS {v // 10000}.{v // 100 % 100}.{v % 100}\n"
        f"Qt {qVersion()}\nPyQt {PYQT_VERSION_STR}\n"
        f"OS {os_name}\nPython {py}"
    )


class AboutDialog(QDialog):
    def __init__(self, parent, credits):
        super().__init__(parent)
        self.setWindowTitle("BathyAssist for QGIS")
        icon = QIcon(str(Path(__file__).with_name("icon.svg")))
        self.setWindowIcon(icon)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 14)
        layout.setSpacing(12)
        intro = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(icon.pixmap(48, 48))
        intro.addWidget(logo, 0, Qt.AlignmentFlag.AlignTop)
        intro.setSpacing(14)
        self.details = QLabel()
        self.details.setTextFormat(Qt.TextFormat.PlainText)
        self.details.setText(
            "BathyAssist for QGIS  0.22.0-dev3   ·   Experimental\n"
            + credits
            + "\nryuna.abe.dev@gmail.com"
            + "\n"
            + f"QGIS {Qgis.QGIS_VERSION}   |   Qt {qVersion()}"
            + f"   |   PyQt {PYQT_VERSION_STR}\n"
            + bi(
                "Core 0.2.9-beta   /   測深補正 3.1.16・3.1.19",
                "Core 0.2.9-beta   /   Depth correction 3.1.16 and 3.1.19",
            )
        )
        intro.addWidget(self.details, 1)
        layout.addLayout(intro)
        note = QLabel(
            bi(
                "研究用試作版です。基準・支持範囲・除外点を確認してください。\n"
                "GitHub Issues は公開されます。実測データ・位置情報・個人情報は"
                "載せないでください。個別対応や修正時期は保証できません。",
                "Check the datum, shared support and exclusions.\n"
                "GitHub Issues are public. Omit field data, locations and "
                "personal information. Replies and fix dates are not "
                "guaranteed.",
            )
        )
        note.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred
        )
        note.setWordWrap(True)
        layout.addWidget(note)
        self.status = QLabel()
        self.status.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred
        )
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        self.hint()
        layout.addWidget(self.status)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.guide = QPushButton(bi("使い方", "User guide"))
        self.issues = QPushButton(
            bi("不具合報告・改善要望", "Report an issue")
        )
        self.copy = QPushButton(bi("環境情報をコピー", "Copy environment"))
        for button in (self.guide, self.issues, self.copy):
            button.setAutoDefault(False)
            button.setMinimumWidth(button.sizeHint().width() + 12)
            row.addWidget(button)
        self.guide.setToolTip(GUIDE)
        self.issues.setToolTip(ISSUES)
        self.copy.setToolTip(environment())
        self.guide.clicked.connect(lambda: self.browse(GUIDE))
        self.issues.clicked.connect(lambda: self.browse(ISSUES))
        self.copy.clicked.connect(self.copy_info)
        row.addStretch()
        self.ok = QPushButton("OK")
        self.ok.setDefault(True)
        self.ok.clicked.connect(self.accept)
        row.addWidget(self.ok)
        self.ok.setFocus()
        width = max(self.sizeHint().width(), 490)
        self.resize(width, layout.totalHeightForWidth(width))

    def hint(self):
        self.status.setText(
            bi(
                "環境情報にはOS名と各ソフトのバージョンだけを含みます。",
                "Copies only the OS family and software versions.",
            )
        )

    def browse(self, url):
        if QDesktopServices.openUrl(QUrl(url)):
            self.hint()
        else:
            self.status.setText(
                bi(
                    "ブラウザで次のURLを開いてください。",
                    "Open this address in your browser.",
                )
                + "\n"
                + url
            )
            self.adjustSize()

    def copy_info(self):
        text = environment()
        board = QApplication.clipboard()
        board.setText(text)
        if board.text() == text:
            self.status.setText(
                bi(
                    "環境情報をコピーしました。GitHubへの送信はありません。",
                    "Environment copied. Nothing was sent to GitHub.",
                )
            )
        else:
            self.status.setText(
                bi(
                    "コピーできませんでした。次の情報を選択してください。",
                    "Copy failed. Select the details below.",
                )
                + "\n"
                + text
            )
            self.adjustSize()
