"""Bind XYZ file choices to the existing corrected and area inputs."""
from pathlib import Path

from qgis.core import QgsCoordinateTransformContext, QgsProject
from qgis.PyQt.QtWidgets import QFileDialog, QPushButton

from .engine.core import sha_file
from .i18n import bi, tr
from . import xyz_import as xyz


class Inputs:
    def __init__(self, dialog, datum, survey):
        self.dialog = dialog
        self.datum = datum
        self.survey = survey
        self.choices = [None, None]
        self.items = []
        self.buttons = []

    def bind(self, i, item, row):
        button = QPushButton("XYZ…")
        button.setObjectName(f"xyzButton{i}")
        button.setToolTip(bi(
            "補正済みXYZの列・水平座標系・高さ基準を指定",
            "Select a corrected XYZ table, horizontal CRS and vertical datum",
        ))
        row.addWidget(button)
        self.items.append(item)
        self.buttons.append(button)
        item.textChanged.connect(lambda: self.clear(i))
        button.clicked.connect(lambda: self.edit(i))

    def clear(self, i):
        self.choices[i] = None
        self.buttons[i].setText("XYZ…")
        self.items[i].setReadOnly(False)

    def restore(self, i, entry):
        if not entry:
            self.clear(i)
            return
        path, m, digest = entry
        item = self.items[i]
        item.setText(str(path))
        item.setReadOnly(True)
        self.choices[i] = entry
        self.buttons[i].setText("XYZ ✓")
        item.setToolTip(f'{path}\n{m["source_crs"]}  {m["datum"]}')

    def edit(self, i):
        from .xyz_ui import Editor
        from .support import warn

        path = QFileDialog.getOpenFileName(
            self.dialog, bi("補正済み XYZ", "Corrected XYZ"),
            self.items[i].text(), "XYZ (*.csv *.tsv *.txt *.xyz *.xlsx)",
        )[0]
        if not path:
            return
        path = Path(path)
        try:
            digest = sha_file(path)
            dlg = Editor(self.dialog, path, self.datum().text())
            try:
                if not dlg.exec() or not dlg.mapping:
                    return
                m = dlg.mapping
            finally:
                dlg.deleteLater()
            if sha_file(path) != digest:
                raise ValueError(tr("入力変更を検出"))
            self.restore(i, (path, m, digest))
            if not self.datum().text().strip():
                self.datum().setText(m["datum"])
            if self.survey().currentIndex() == 2:
                self.survey().setCurrentIndex(0)
        except Exception as exc:
            warn(self.dialog, exc)

    def settings(self, paths, kw):
        if not any(self.choices):
            return
        mappings = []
        for i, path in enumerate(paths):
            choice = self.choices[i]
            if choice:
                if choice[0] != path:
                    raise ValueError(tr("入力変更を検出"))
                if choice[1]["datum"] != kw["datum"]:
                    raise ValueError(tr("高さ基準名が一致しません。"))
            mappings.append(choice[1] if choice else None)
        if kw["method"] != "area":
            raise ValueError(tr("河床面には面測量が必要です。"))
        kw["xyz_mappings"] = mappings
        kw["xyz_context"] = QgsCoordinateTransformContext(
            QgsProject.instance().transformContext()
        )

    def describe(self, i, path, kw):
        _, mapping, digest = self.choices[i]
        return xyz.preview(path, mapping, kw["zone"], kw["xyz_context"],
                           digest)
