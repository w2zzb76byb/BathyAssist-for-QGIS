"""Optional, user-initiated access to the figures in one completed export."""

from pathlib import Path

from qgis.PyQt.QtCore import Qt, QUrl
from qgis.PyQt.QtGui import QDesktopServices
from qgis.PyQt.QtWidgets import (
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QStyle,
    QVBoxLayout,
)

from .i18n import bi, tr as _t


_HEADERS = {".pdf": b"%PDF-", ".png": b"\x89PNG\r\n\x1a\n"}


def _open(folder, name=None):
    """Only hand a local result or its containing directory to the OS."""
    try:
        folder = Path(folder).absolute()
        if not folder.is_dir() or any(
            p.is_symlink() for p in (folder, *folder.parents)
        ):
            return False
        target = folder
        if name is not None:
            if any(c in name for c in ("/", "\\", ":")):
                return False
            target = folder / name
            header = _HEADERS.get(target.suffix)
            if (
                not header
                or target.is_symlink()
                or not target.is_file()
                or target.resolve(strict=True).parent != folder.resolve()
            ):
                return False
            with target.open("rb") as stream:
                if stream.read(len(header)) != header:
                    return False
        url = QUrl.fromLocalFile(str(target))
        return (
            url.isLocalFile()
            and not url.host()
            and QDesktopServices.openUrl(url)
        )
    except (OSError, RuntimeError, ValueError):
        return False


def buttons(parent, folder, stem, error, png_only=False):
    """Share the same explicit actions with the layout notification bar."""

    def activate(ext):
        name = stem() + ext if ext else None
        if _open(folder, name):
            return
        if ext:
            error(
                bi(
                    "開けませんでした。保存先でファイルと既定のアプリを確認してください。",
                    "Could not open the file. Check the folder and default "
                    "app.",
                )
            )
        else:
            error(
                bi(
                    "保存先を開けませんでした。フォルダの場所をご確認ください。",
                    "Could not open the folder. Check its location.",
                )
            )

    actions = []
    if not png_only:
        actions.append((bi("PDFを開く", "Open PDF"), ".pdf"))
    actions.extend(
        [
            (bi("画像を開く（PNG）", "Open image (PNG)"), ".png"),
            (_t("保存先を開く"), ""),
        ]
    )
    for text, suffix in actions:
        button = QPushButton(text, parent)
        button.setAutoDefault(False)
        button.clicked.connect(
            lambda checked=False, ext=suffix: activate(ext)
        )
        yield button


def saved(
    parent,
    title,
    folder,
    items,
    *,
    summary="",
    warning="",
    png_only=False,
    comparison=False,
):
    """Replace a path-only message. Items are (caption, generated stem)."""
    dialog = QDialog(parent)
    dialog.setObjectName("bathyassist_outputs")
    dialog.setWindowTitle("BathyAssist  |  " + _t("保存完了"))
    layout = QVBoxLayout(dialog)
    layout.setSpacing(10)

    def label(text):
        widget = QLabel(dialog)
        widget.setTextFormat(Qt.TextFormat.PlainText)
        widget.setText(text)
        widget.setWordWrap(True)
        widget.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        return widget

    heading = label(title)
    font = heading.font()
    font.setBold(True)
    heading.setFont(font)
    layout.addWidget(heading)
    if warning:
        row = QHBoxLayout()
        icon = QLabel(dialog)
        icon.setPixmap(
            dialog.style()
            .standardIcon(QStyle.StandardPixmap.SP_MessageBoxWarning)
            .pixmap(24, 24)
        )
        row.addWidget(icon)
        row.addWidget(label(warning), 1)
        layout.addLayout(row)
    if summary:
        layout.addWidget(label(summary))

    if not items:
        raise ValueError("Missing saved figure")
    if len(items) > 1:
        row = QHBoxLayout()
        caption = bi("開く図（{0}件）", "Figure ({0})").format(len(items))
        row.addWidget(label(caption))
        choice = QComboBox(dialog)
        choice.setAccessibleName(caption)
        choice.setMinimumContentsLength(20)
        choice.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        for text, key in items:
            choice.addItem(text, key)
            choice.setItemData(
                choice.count() - 1, key, Qt.ItemDataRole.ToolTipRole
            )
        row.addWidget(choice, 1)
        layout.addLayout(row)
        stem = choice.currentData
    else:
        layout.addWidget(label(items[0][0]))

        def stem():
            return items[0][1]

    path = QLineEdit(str(Path(folder).absolute()), dialog)
    path.setAccessibleName(bi("保存先", "Output folder"))
    path.setReadOnly(True)
    path.setToolTip(path.text())
    location = QHBoxLayout()
    location.addWidget(label(path.accessibleName()))
    location.addWidget(path, 1)
    layout.addLayout(location)

    problem = label("")
    problem.hide()
    layout.addWidget(problem)

    def show_error(message):
        problem.setText(message)
        problem.show()

    row = QHBoxLayout()
    for button in buttons(dialog, folder, stem, show_error, png_only):
        row.addWidget(button)
    if comparison:

        def open_comparison():
            if not _open(Path(folder) / "comparison"):
                show_error(
                    bi(
                        "保存先の comparison フォルダを確認してください。",
                        "Check the comparison folder.",
                    )
                )

        stats = QPushButton(
            bi("比較統計のフォルダを開く", "Open comparison folder"), dialog
        )
        stats.setObjectName("openComparison")
        stats.setAutoDefault(False)
        stats.clicked.connect(open_comparison)
        row.addWidget(stats)
    row.addStretch()
    close = QPushButton(_t("閉じる"), dialog)
    close.clicked.connect(dialog.accept)
    close.setDefault(True)
    close.setFocus()
    row.addWidget(close)
    layout.addLayout(row)
    dialog.setMinimumWidth(465)
    try:
        dialog.exec()
    finally:
        dialog.deleteLater()
