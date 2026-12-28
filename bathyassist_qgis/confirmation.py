"""Shared, re-entry safe confirmation for the editor and both 05 menu
actions."""

import json
from pathlib import Path

from qgis.core import QgsProject, QgsVectorLayer
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtWidgets import (
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QTableWidget,
    QTableWidgetItem,
    QAbstractItemView,
)

from . import lines, outputs, overlay
from .i18n import bi, tr as _t


def signature(layer, features, names=None):
    # Compare the result (names, oriented WGS84 endpoints and width), not
    # transient UUIDs, selection order, feature IDs or layer visibility.
    rows = []
    for f in features:
        if names is None and not f["confirmed"]:
            raise ValueError("Unconfirmed candidate")
        name = names[f.id()] if names is not None else str(f["uid"])
        xy = lines.wgs(f.geometry(), layer).asPolyline()
        points = tuple((round(p.x(), 10), round(p.y(), 10)) for p in xy)
        half = (
            json.loads(f["details"] or "{}").get("plan", {}).get("half_m")
        )
        rows.append(
            (name, points, None if half is None else round(float(half), 8))
        )
    return sorted(rows, key=lambda r: r[0])


def matching(key):
    for layer in QgsProject.instance().mapLayers().values():
        if (
            not isinstance(layer, QgsVectorLayer)
            or not layer.isValid()
            or layer.isEditable()
            or layer.customProperty("bathyassist/state") == "candidate"
            or layer.featureCount() != len(key)
            or not {"uid", "confirmed", "details"}.issubset(
                layer.fields().names()
            )
            or layer.providerType() not in ("ogr", "memory")
        ):
            continue
        try:
            if key == signature(layer, layer.getFeatures()):
                return layer
        except (
            ValueError,
            KeyError,
            RuntimeError,
            TypeError,
            AttributeError,
        ):
            continue
    return None


def receipt(parent, saved):
    dlg = QDialog(parent)
    dlg.setObjectName("sectionReceipt")
    dlg.setWindowTitle(
        bi("05 ｜ 確定測線の保存完了", "05 | Sections saved")
    )
    layout = QVBoxLayout(dlg)
    path = Path(saved.source().split("|", 1)[0])
    summary = []
    for f in saved.getFeatures():
        info = json.loads(f["details"])
        half = info.get("plan", {}).get("half_m")
        width = (
            f"±{half:.4f} m"
            if type(half) in (int, float)
            else bi("解析時に指定", "Set in Profiles")
        )
        summary.append(
            (str(f["uid"]), f"{info['confirmed_length_m']:.3f} m", width)
        )
    title = QLabel(
        bi(
            "確定測線を {} 本保存しました。", "Saved {} confirmed sections."
        ).format(len(summary))
    )
    font = title.font()
    font.setBold(True)
    title.setFont(font)
    layout.addWidget(title)
    table = QTableWidget(len(summary), 3)
    table.setObjectName("confirmedSummary")
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.setHorizontalHeaderLabels(
        [
            bi("測線名", "ID"),
            bi("長さ", "Length"),
            bi("計画半幅", "Plan half-width"),
        ]
    )
    table.verticalHeader().hide()
    for i, row in enumerate(sorted(summary)):
        for j, value in enumerate(row):
            table.setItem(i, j, QTableWidgetItem(value))
    table.resizeColumnsToContents()
    table.setColumnWidth(0, min(250, max(130, table.columnWidth(0))))
    table.setColumnWidth(1, max(128, table.columnWidth(1) + 16))
    table.horizontalHeader().setStretchLastSection(True)
    layout.addWidget(table, 1)
    layout.addWidget(QLabel(bi("保存先", "Saved file")))
    body = QPlainTextEdit()
    body.setReadOnly(True)
    body.setPlainText(str(path))
    body.setFixedHeight(body.fontMetrics().lineSpacing() * 3 + 14)
    layout.addWidget(body)
    label = QLabel()
    label.setWordWrap(True)
    layout.addWidget(label)
    row = QHBoxLayout()
    layout.addLayout(row)

    def open_folder():
        if not outputs._open(path.parent):
            label.setText(
                bi(
                    "上記の保存先を確認してください。",
                    "Check the path above.",
                )
            )

    for key, caption, fn in [
        ("openFolder", _t("保存先を開く"), open_folder),
        ("openProfiles", bi("横断面解析へ", "Open profiles"), dlg.accept),
        ("closeReceipt", _t("閉じる"), dlg.reject),
    ]:
        btn = QPushButton(caption)
        btn.setObjectName(key)
        btn.setAutoDefault(False)
        btn.clicked.connect(fn)
        row.addWidget(btn)
    dlg.resize(560, 375)
    try:
        return bool(dlg.exec())
    finally:
        dlg.deleteLater()


def confirm(plugin, parent, layer, pairs, candidates, *, rename=False):
    if plugin.saving_sections:
        return
    plugin.saving_sections = True
    editor = getattr(plugin, "editor", None)
    controls = list(plugin.section_actions)
    if editor is not None:
        controls.append(editor.save_button)
    previous = [w.isEnabled() for w in controls]
    try:
        for w in controls:
            w.setEnabled(False)
        names = lines.naming(parent, layer)
        if not names:
            return
        key = signature(layer, layer.selectedFeatures(), names)
        existing = matching(key)
        if existing is not None:
            box = QMessageBox(parent)
            box.setTextFormat(Qt.TextFormat.PlainText)
            box.setWindowTitle(bi("重複の確認", "Duplicate sections"))
            box.setText(
                bi(
                    "同じ名称・端点・計画半幅の測線が既にあります。\n{}\n別ファイルにもう一組保存しますか？",
                    "Matching names, endpoints and half-widths already "
                    "exist.\n{}\nSave another copy?",
                ).format(existing.name())
            )
            box.setStandardButtons(
                QMessageBox.StandardButton.Yes
                | QMessageBox.StandardButton.No
            )
            box.setDefaultButton(QMessageBox.StandardButton.No)
            if box.exec() != QMessageBox.StandardButton.Yes:
                plugin.iface.setActiveLayer(existing)
                return
        title = (
            _t("改名した確定線の保存先（元の測線は保持）")
            if rename
            else _t("確定線の保存先")
        )
        folder = QFileDialog.getExistingDirectory(parent, title)
        if not folder:
            return
        if signature(layer, layer.selectedFeatures(), names) != key:
            raise ValueError(_t("選択が変更されました。"))
        saved = lines.freeze(layer, Path(folder), names)
        plugin.iface.setActiveLayer(saved)
        if not rename:
            overlay.retire(pairs, candidates)
            plugin.clear_notice()
        if editor is not None:
            editor.refresh()
        if receipt(parent, saved):
            if editor is not None:
                editor.hide()
            plugin.guard("sections", (saved.id(),))
    finally:
        plugin.saving_sections = False
        for w, enabled in zip(controls, previous):
            w.setEnabled(enabled)
