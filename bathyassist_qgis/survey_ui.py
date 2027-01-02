"""Select sounding files in the correction and batch forms."""

from dataclasses import dataclass
from pathlib import Path

from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDialog, QDialogButtonBox,
    QFileDialog, QHBoxLayout, QHeaderView, QLabel, QPushButton,
    QTableWidget, QTableWidgetItem, QVBoxLayout,
)

from .input_files import extensions, file_filter
from .i18n import bi


@dataclass(frozen=True)
class Selection:
    paths: tuple
    individual: bool

    def label(self):
        return (
            bi("測深ファイル {0}件を個別保存", "{0} separate surveys")
            if self.individual
            else bi("測深ファイル {0}件を1調査に統合", "{0} files as one survey")
        ).format(len(self.paths))

    def groups(self):
        if self.individual:
            return [(p,) for p in self.paths]
        return [self.paths]


def summary(audit):
    return bi(
        "測深ファイルの統合｜{source_count}件から1調査。"
        "ファイル間の同一重複を{duplicate_rows}行除外。"
        "軌跡は{segment_count}区間。",
        "Merged survey｜{source_count} files. Removed {duplicate_rows} "
        "matching rows across files. Track segments {segment_count}.",
    ).format(**audit)


def shared(count, water):
    if water:
        return bi(
            "個別保存｜測深ファイル {0}件を別々の調査として保存します。"
            "全件で同じ水位観測所・基準水面・時差・補正条件を使います。",
            "Separate surveys｜Save {0} surveys separately with one gauge, "
            "a shared reference surface, UTC offset and correction settings.",
        ).format(count)
    return bi(
        "個別保存｜測深ファイル {0}件に共通の時差で時刻整形のみ実行します。",
        "Separate surveys｜Format times for {0} surveys using the same "
        "UTC offset. No water correction.",
    ).format(count)


class Editor(QDialog):
    """Edit a private draft. 0 or 1 file restores single mode."""

    def __init__(self, parent, initial=(), individual=True,
                 allow_both=True, occupied=False):
        super().__init__(parent)
        self.setWindowTitle(bi("測深ファイルの選択", "Select sounding files"))
        self.setObjectName("surveyEditor")
        self.resize(690, 455)
        self.paths = []
        self.occupied = occupied
        layout = QVBoxLayout(self)
        self.mode = QComboBox()
        self.mode.setObjectName("surveyMode")
        if allow_both:
            self.mode.addItem(
                bi("個別保存（基準水面は共通）",
                   "Individual surveys (shared reference)"),
                "individual",
            )
        self.mode.addItem(bi("1回の測量として統合", "Merge as one survey"),
                          "merge")
        if not individual or not allow_both:
            self.mode.setCurrentIndex(self.mode.findData("merge"))
        self.mode.setEnabled(allow_both)
        layout.addWidget(self.mode)
        self.note = QLabel()
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        bar = QHBoxLayout()
        layout.addLayout(bar)
        for label, action in [
            (bi("ファイルを追加…", "Add files…"), self.browse),
            (bi("選択行を削除", "Remove selected"), self.remove),
            (bi("すべて外す", "Clear all"), self.clear),
        ]:
            button = QPushButton(label)
            button.setAutoDefault(False)
            button.clicked.connect(action)
            bar.addWidget(button)
        self.grid = QTableWidget(0, 2)
        self.grid.setHorizontalHeaderLabels(
            [bi("測深ファイル", "Sounding file"), bi("フォルダ", "Folder")]
        )
        self.grid.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )
        self.grid.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.grid.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.grid.setAlternatingRowColors(True)
        layout.addWidget(self.grid)
        self.info = QLabel()
        self.info.setWordWrap(True)
        layout.addWidget(self.info)
        self.confirmed = QCheckBox(bi(
            "同じ調査・機器・時差・補正条件で記録した測深ファイルと確認した",
            "I checked the survey, instrument, UTC offset and settings match.",
        ))
        layout.addWidget(self.confirmed)
        self.error = QLabel()
        self.error.setWordWrap(True)
        self.error.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.error)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(
            bi("取消", "Cancel")
        )
        buttons.accepted.connect(self.apply)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.mode.currentIndexChanged.connect(self.reset)
        for name in initial:
            self.add(name)
        self.reset()

    @property
    def individual(self):
        return self.mode.currentData() == "individual"

    def reset(self, *_):
        self.confirmed.setChecked(False)
        self.confirmed.setVisible(not self.individual)
        self.confirmed.setEnabled(len(self.paths) >= 2)
        self.error.clear()
        self.note.setText(
            bi(
                "1ファイルを1調査として処理します。全件で同じ観測所と時差を使います。"
                "比較先の欄を空にしてから実行してください。",
                "One survey per file. Use the same gauge and UTC offset. "
                "Leave the second input slot empty.",
            )
            if self.individual else bi(
                "同じ調査の分割ファイルを時刻順にまとめます。ファイル間で同時刻の"
                "記録が一致すれば重複を除き、異なれば停止します。",
                "Combine parts of one survey by time. Matching records at "
                "the same time across files are counted once. Conflicts "
                "stop the merge.",
            )
        )
        self.info.setText(bi(
            "選択 {0} 件。1件なら通常の入力に戻り、0件なら解除します。",
            "{0} selected. One file restores single input. Zero clears it.",
        ).format(len(self.paths)))

    def add(self, name):
        path = Path(name)
        if path in self.paths:
            return
        i = len(self.paths)
        self.paths.append(path)
        self.grid.insertRow(i)
        self.grid.setItem(i, 0, QTableWidgetItem(path.name))
        self.grid.setItem(i, 1, QTableWidgetItem(str(path.parent)))
        self.reset()

    def browse(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, self.windowTitle(), "", file_filter(True)
        )
        for path in paths:
            self.add(path)

    def remove(self):
        rows = {i.row() for i in self.grid.selectedIndexes()}
        for i in sorted(rows, reverse=True):
            self.paths.pop(i)
            self.grid.removeRow(i)
        self.reset()

    def clear(self):
        self.paths.clear()
        self.grid.setRowCount(0)
        self.reset()

    def apply(self):
        if len(self.paths) > 1 and self.individual and self.occupied:
            self.error.setText(bi(
                "比較先が選択されています。個別保存は比較先を空にしてから選んでください。",
                "The second input is in use. Clear it before choosing "
                "individual surveys.",
            ))
            return
        for path in self.paths:
            if (path.suffix.lower() not in extensions(True)
                    or not path.is_file()):
                self.error.setText(bi(
                    "ファイルを選び直してください　", "Check this file  "
                ) + path.name)
                return
        if (len(self.paths) > 1 and not self.individual
                and not self.confirmed.isChecked()):
            self.error.setText(bi(
                "同じ調査のファイルか確認し、チェックしてください。",
                "Confirm that the files belong to the same survey.",
            ))
            return
        self.accept()


class Inputs:
    """Keep multi-file drafts separate from ordinary file and layer inputs."""

    def __init__(self, parent, mode):
        self.parent = parent
        self.mode = mode
        self.rows = []
        self.groups = []
        self.reverse = None

    def bind(self, box, edit, choose, layout):
        i = len(self.rows)
        many = QPushButton(bi("複数…", "Multiple…"))
        many.setObjectName("surveyMultiple" + str(i))
        edit.setObjectName("surveyFile" + str(i))
        layout.addWidget(many)
        self.rows.append((box, edit, choose, many))
        self.groups.append(None)
        many.clicked.connect(lambda: self.select(i))
        edit.textChanged.connect(lambda: self.reset(i))

    @property
    def individual(self):
        return bool(self.groups[0] and self.groups[0].individual)

    def refresh(self):
        if self.reverse is None:
            return
        # Individual processing in 02 occupies both comparison slots.
        enabled = not self.individual
        self.reverse.setEnabled(enabled)
        for widget in self.rows[1]:
            widget.setEnabled(enabled)

    def reset(self, i):
        self.groups[i] = None
        self.rows[i][1].setReadOnly(False)
        self.refresh()

    def select(self, i):
        box, edit = self.rows[i][:2]
        current = self.groups[i]
        initial = current.paths if current else (
            (edit.text(),) if edit.text() else ()
        )
        second, field = self.rows[1][:2]
        dialog = Editor(
            self.parent, initial,
            current.individual if current else True,
            self.mode == "correct" and i == 0,
            bool(second.currentIndex() or field.text()),
        )
        try:
            if not dialog.exec():
                return
            paths = tuple(dialog.paths)
            if len(paths) < 2:
                edit.setText(str(paths[0]) if paths else "")
                return
            group = Selection(paths, dialog.individual)
            box.setCurrentIndex(0)
            edit.setText(group.label())
            edit.setReadOnly(True)
            self.groups[i] = group
            self.refresh()
        finally:
            dialog.deleteLater()

    def swap(self):
        if self.individual:
            return
        entries = [
            (box.currentIndex(), edit.text(), self.groups[i])
            for i, (box, edit, *_) in enumerate(self.rows)
        ]
        for i, (idx, text, group) in enumerate(reversed(entries)):
            box, edit = self.rows[i][:2]
            box.setCurrentIndex(idx)
            edit.setText(text)
            self.groups[i] = group
            edit.setReadOnly(bool(group))
        self.refresh()
