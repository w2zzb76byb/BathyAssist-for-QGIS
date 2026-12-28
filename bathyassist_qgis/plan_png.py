"""Export the current local view without a second map request."""

from qgis.PyQt.QtCore import Qt, QIODevice, QSaveFile, QRect
from qgis.PyQt.QtGui import QPainter, QColor, QImage
from qgis.PyQt.QtWidgets import QFileDialog, QMessageBox
from .i18n import bi


def snapshot(dialog):
    canvas = dialog.sketch
    if (
        not dialog.proposal
        or canvas.job
        or canvas.timer.isActive()
        or canvas.drag
    ):
        raise ValueError(
            bi(
                "比較の更新・描画完了後に保存してください。",
                "Recalculate and wait for rendering.",
            )
        )
    notes = [
        bi(
            "BathyAssist   計画測線（確認用）",
            "BathyAssist   Survey plan preview",
        )
    ]
    if canvas.base_key and canvas.opacity > 0:
        if canvas.image is None:
            raise ValueError(
                bi(
                    "背景を確認するか非表示にしてください。",
                    "Check or hide the background.",
                )
            )
        credit = dialog.credit.text().strip()
        if not credit:
            dialog.tabs.setCurrentIndex(1)
            dialog.credit.setFocus()
            raise ValueError(
                bi(
                    "利用条件を確認し「PNG 背景出典」に入力してください。",
                    "Check image rights and enter a PNG credit.",
                )
            )
        notes.append(bi("背景　", "Map  ") + credit)
    if canvas.sources:
        notes.append(bi("灰  検出測線", "Grey  Detected"))
    if canvas.planned:
        notes.append(bi("青緑  計画測線（調整後）", "Teal  Plan"))
        if canvas.extensions:
            notes.append(bi("赤破線  共通範囲外", "Red dashes  Extended"))
    if canvas.baseline:
        notes.append(
            bi(
                "橙破線  統合測線（調整前）",
                "Orange dashes  Merged (before)",
            )
        )
    if canvas.selected >= 0:
        notes.append(
            bi("選択  ", "Selected  ")
            + str(canvas.items[canvas.selected]["group"])
        )
    if canvas.show_points and canvas.point_keys:
        dates = sorted({dialog.dates[key] for key, _ in canvas.point_keys})
        notes.append(
            bi("測点  ", "Points  ")
            + ", ".join(dates)
            + "   "
            + canvas.info
        )
        if canvas.by_band and canvas.items[0]["half_m"] is not None:
            notes.append(
                bi(
                    "青  帯内   橙  端外候補   灰  帯外（位置のみ）",
                    "Blue  Inside   Orange  Beyond ends   Grey  Outside "
                    "(position only)",
                )
            )
    text = "    ·    ".join(notes)
    pix = canvas.grab()
    ratio = pix.devicePixelRatio()
    width, height = canvas.width(), canvas.height()
    flags = Qt.TextFlag.TextWordWrap | Qt.TextFlag.TextWrapAnywhere
    flags = getattr(flags, "value", flags)
    box = canvas.fontMetrics().boundingRect(
        QRect(0, 0, width - 24, 32000), int(flags), text
    )
    footer = box.height() + 26
    if pix.isNull() or width * (height + footer) * ratio**2 > 32000000:
        raise ValueError(
            bi(
                "画像サイズを小さくしてください。",
                "Reduce the preview size.",
            )
        )
    image = QImage(
        pix.width(),
        pix.height() + int(footer * ratio),
        QImage.Format.Format_RGB32,
    )
    image.setDevicePixelRatio(ratio)
    image.fill(QColor("white"))
    p = QPainter(image)
    try:
        p.drawPixmap(0, 0, pix)
        p.setFont(canvas.font())
        p.setPen(QColor("#16475b"))
        p.drawText(
            QRect(12, height + 10, width - 24, footer - 12),
            int(flags),
            text,
        )
    finally:
        p.end()
    return image


def write_image(image, path):
    out = QSaveFile(str(path))
    if not out.open(QIODevice.OpenModeFlag.WriteOnly):
        raise OSError(out.errorString())
    if not image.save(out, "PNG"):
        out.cancelWriting()
        raise OSError(
            bi("PNGの書き込みに失敗しました。", "PNG write failed.")
        )
    if not out.commit():
        raise OSError(out.errorString())


def save_preview(dialog):
    from pathlib import Path

    image = snapshot(dialog)
    title = bi("計画プレビューを保存", "Save plan preview")
    name = QFileDialog.getSaveFileName(
        dialog, title, "BathyAssist_plan.png", "PNG (*.png)"
    )[0]
    if not name:
        return
    path = Path(name)
    if path.suffix.lower() != ".png":
        path = Path(name + ".png")
        if path.exists() or path.is_symlink():
            raise ValueError(
                bi(
                    "別のファイル名を指定してください。",
                    "Choose another filename.",
                )
            )
    write_image(image, path)
    QMessageBox.information(
        dialog, title, bi("PNGを保存しました。", "PNG saved.")
    )
