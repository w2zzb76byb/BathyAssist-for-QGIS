"""Explicit local archives for a completed section export."""

from uuid import uuid4
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QGroupBox,
    QLabel,
    QMessageBox,
    QProgressDialog,
    QVBoxLayout,
)
from .i18n import bi
from .section_share import export_zip


class ShareOptions(QGroupBox):
    def __init__(self):
        super().__init__(bi("成果物ZIP", "Report ZIP"))
        self.setObjectName("sectionArchive")
        layout = QVBoxLayout(self)
        self.mode = QComboBox()
        self.mode.setObjectName("archiveMode")
        self.mode.addItem(bi("作成しない", "Off"), "off")
        self.mode.addItem(
            bi(
                "集計のみ（位置・日時を除く）",
                "Summary without locations or dates",
            ),
            "summary",
        )
        self.mode.addItem(
            bi(
                "全成果物（位置・日時を含み得ます）",
                "Full reports (may include locations and dates)",
            ),
            "full",
        )
        self.help = QCheckBox(
            bi("AI解析用の説明を同梱", "Include AI analysis guide")
        )
        self.help.setObjectName("archiveHelp")
        self.help.setChecked(True)
        self.note = QLabel()
        self.note.setWordWrap(True)
        self.mode.currentIndexChanged.connect(self.sync)
        for item in (self.mode, self.help, self.note):
            layout.addWidget(item)
        self.stage(0)

    def stage(self, stage):
        self.mode.setCurrentIndex(0)
        self.mode.model().item(1).setEnabled(stage in (2, 3))
        self.mode.setEnabled(stage != 1)
        self.sync()

    def sync(self, *_):
        mode = self.mode.currentData()
        self.help.setEnabled(mode != "off")
        if mode == "off":
            self.note.setText(
                bi(
                    "通常保存後にZIPを追加できます。外部送信は行いません。",
                    "Optionally add a local ZIP after saving. No uploads.",
                )
            )
        elif mode == "summary":
            self.note.setText(
                bi(
                    "確定・反復比較用。数値から対象を推定できる場合があります。",
                    "Confirmed and repeat comparisons. Values may identify "
                    "a survey.",
                )
            )
        else:
            self.note.setText(
                bi(
                    "図、測線名、位置、日時、パス、自由記載を含む場合があります。",
                    "May include plots, names, coordinates, times, paths "
                    "and notes.",
                )
            )

    def finish(self, parent, dest, receipt):
        mode = self.mode.currentData()
        if not self.mode.isEnabled() or mode == "off":
            return ""
        data = receipt["data"]
        if mode == "summary":
            if data["context"]["stage"] != "confirmed" or not all(
                (s.get("change") or {}).get("status") == "computed"
                for s in data["sections"]
            ):
                QMessageBox.warning(
                    parent,
                    self.title(),
                    bi(
                        "通常保存済みです。集計版は共通支持のある比較測線だけを選んで再保存してください。",
                        "Reports saved. For a summary, select only compared "
                        "sections with shared support and save again.",
                    ),
                )
                return ""
            names = ["summary.csv", "settings.json"]
        else:
            names = list(receipt["names"])
        include = self.help.isChecked()
        if include:
            names.append("README.txt")
        target = dest / f"BathyAssist_{mode}_{uuid4().hex[:10]}.zip"
        box = QMessageBox(parent)
        box.setWindowTitle(self.title())
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setText(self.mode.currentText() + "\n" + self.note.text())
        box.setInformativeText(
            str(target)
            + "\n"
            + bi(
                "{} ファイル。詳細で一覧を確認できます。ZIPを作成しますか？",
                "{} files. See details for the list. Create the ZIP?",
            ).format(len(names))
        )
        box.setDetailedText("\n".join(names))
        buttons = QMessageBox.StandardButton
        box.setStandardButtons(buttons.Yes | buttons.No)
        box.setDefaultButton(buttons.No)
        if box.exec() != buttons.Yes:
            return bi(
                "\nZIP作成を取りやめました。", "\nZIP creation declined."
            )
        progress = QProgressDialog(
            bi("ZIPを作成中", "Writing ZIP"),
            bi("中止", "Cancel"),
            0,
            0,
            parent,
        )
        progress.setWindowModality(Qt.WindowModality.WindowModal)
        progress.setMinimumDuration(300)

        def cancel():
            QApplication.processEvents()
            return progress.wasCanceled()

        try:
            export_zip(
                target,
                data,
                mode=mode,
                root=dest,
                names=receipt["names"],
                include_help=include,
                cancelled=cancel,
            )
        except InterruptedError:
            return bi(
                "\nZIP作成を中止しました。", "\nZIP creation cancelled."
            )
        except Exception:
            QMessageBox.warning(
                parent,
                self.title(),
                bi(
                    "通常の成果物は保存済みです。ZIP作成に失敗しました。空き容量、権限、比較条件を確認してください。",
                    "Reports saved. ZIP failed. Check space, permissions "
                    "and comparison settings.",
                ),
            )
            return bi("\nZIPは未作成です。", "\nNo ZIP created.")
        finally:
            progress.close()
        return "\nZIP   " + target.name
