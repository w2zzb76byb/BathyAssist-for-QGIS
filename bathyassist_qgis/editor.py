"""Modeless selection across independent candidate layers."""

from .i18n import tr as _t, bi
import json
import uuid
import numpy as np
from qgis.PyQt.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QComboBox,
    QLabel,
    QLineEdit,
    QMessageBox,
    QAbstractItemView,
)
from . import overlay
from qgis.core import (
    QgsProject,
    QgsGeometry,
    QgsPointXY,
    QgsFeature,
    QgsCoordinateTransform,
    QgsCoordinateReferenceSystem,
)
from . import lines, merge, support
from .boundary_tool import Capture
from .engine import core, surface
from qgis.gui import QgsMapTool
from qgis.PyQt.QtCore import Qt, QSettings


def candidates():
    return [
        map_layer
        for map_layer in QgsProject.instance().mapLayers().values()
        if map_layer.customProperty("bathyassist/state") == "candidate"
    ]


def endpoints(map_layer, f):
    pts = lines.wgs(f.geometry(), map_layer).asPolyline()
    if len(pts) != 2:
        raise ValueError(_t("2端点の直線を指定してください。"))
    return [[p.y(), p.x()] for p in pts]


class Editor(QDialog):
    def __init__(self, plugin):
        super().__init__(plugin.iface.mainWindow())
        self.p = plugin
        self.dest = None
        self.setWindowTitle(_t("05 ｜ 基準測線の準備"))
        from qgis.PyQt.QtWidgets import QWidget

        root = QVBoxLayout(self)
        self.body = QWidget()
        root.addWidget(self.body)
        self.pickbar = QWidget()
        root.addWidget(self.pickbar)
        self.pickbar.hide()
        row = QHBoxLayout(self.pickbar)
        self.tip = QLabel()
        row.addWidget(self.tip)
        for title, ok in [(_t("確定"), True), (_t("取消"), False)]:
            btn = QPushButton(title)
            btn.clicked.connect(
                lambda _, x=ok: self.p.drawing.stop(accept=x)
            )
            row.addWidget(btn)
        box = QVBoxLayout(self.body)

        def bar(*buttons):
            layout = QHBoxLayout()
            box.addLayout(layout)
            for text, fn in buttons:
                b = QPushButton(text)
                b.clicked.connect(lambda _, cb=fn: self.safe(cb))
                if fn == self.freeze:
                    self.save_button = b
                    b.setObjectName("saveSections")
                    b.setAutoDefault(False)
                layout.addWidget(b)

        bar(
            (_t("地図で複数選択"), self.pick),
            (_t("自動検出"), lambda: plugin.guard("detect")),
            (_t("地図選択 → 一覧"), self.refresh),
            (_t("一覧 → 地図"), self.sync),
        )
        self.scope = None
        bar(
            (_t("作業レイヤを絞る"), self.choose_scope),
            (_t("全候補に戻す"), self.unfilter),
        )
        self.scope_label = QLabel()
        box.addWidget(self.scope_label)
        self.tree = t = QTreeWidget()
        t.setHeaderLabels(
            [
                _t("グループ"),
                _t("調査日"),
                _t("候補レイヤ"),
                _t("長さ m"),
                _t("方位 °"),
                _t("元ID"),
                _t("出典"),
            ]
        )
        t.setSelectionMode(
            QAbstractItemView.SelectionMode.ExtendedSelection
        )
        box.addWidget(t)
        box.addWidget(
            QLabel(
                _t(
                    "Ctrlで複数選択。同じ横断位置か地図で確認。GPSの系統誤差は残ります。"
                )
            )
        )
        self.weight = QComboBox()
        self.weight.addItems(
            [
                _t("調査日等重み"),
                _t("候補等重み"),
                _t("法線位置中央値（方向は候補等重み）"),
            ]
        )
        self.end = QComboBox()
        self.end.addItems(
            [
                _t("共通投影区間"),
                _t("端点中央値"),
                _t("全投影区間（延長注意）"),
            ]
        )
        box.addWidget(self.weight)
        box.addWidget(self.end)

        def field(label, value):
            row = QHBoxLayout()
            box.addLayout(row)
            row.addWidget(QLabel(label))
            edit = QLineEdit(value)
            row.addWidget(edit)
            return edit

        from qgis.PyQt.QtWidgets import QDoubleSpinBox, QCheckBox

        self.groups = {}
        self.limits = []
        for title, value, high in [
            (_t("最大法線差 m"), 2.0, 10000.0),
            (_t("最大角度差 °"), 12.0, 89.99),
            (_t("最小共通 / 全投影幅 %"), 50.0, 100.0),
        ]:
            row = QHBoxLayout()
            box.addLayout(row)
            row.addWidget(QLabel(title))
            spin = QDoubleSpinBox()
            spin.setRange(0, high)
            spin.setValue(value)
            row.addWidget(spin)
            self.limits.append(spin)
        self.parallel = QCheckBox(
            _t("平行制約 ｜ 異なる横断位置を別々に維持（解除は戻す）")
        )
        box.addWidget(self.parallel)
        self.bearing = field(
            _t("固定方位 °（北から時計回り・空欄は推定）"), ""
        )
        self.bearing.setEnabled(False)
        self.parallel.toggled.connect(self.bearing.setEnabled)
        self.uid = field(_t("新規・統合後のID（空欄は自動）"), "")
        bar(
            (_t("複数レイヤ一括検出"), self.batch),
            (_t("選択候補に上のIDを仮割当"), self.assign),
        )
        bar(
            (_t("診断して統合"), self.combine),
            (bi("計画条件で比較", "Compare plans"), self.compare_plan),
            (_t("地図で新規作成"), lambda: self.capture(False)),
            (_t("端点編集"), lambda: self.capture(True)),
        )
        self.shift = field(
            _t("東 m, 北 m, 中心回転 °（反時計回り）"), "0,0,0"
        )
        bar(
            (_t("移動・回転"), self.transform),
            (_t("反転"), self.flip),
            (_t("戻す"), lambda: self.history(False)),
            (_t("やり直す"), lambda: self.history(True)),
        )
        bar(
            (_t("選択線を確認し別名確定保存"), self.freeze),
            (_t("閉じる"), self.close),
        )
        self.resize(810, 690)

    def active(self):
        return [
            map_layer
            for map_layer in candidates()
            if self.scope is None or map_layer.id() in self.scope
        ]

    def unfilter(self):
        self.scope = None
        self.refresh()

    def choose_scope(self):
        from qgis.PyQt.QtWidgets import QListWidget

        dlg = QDialog(self)
        layout = QVBoxLayout(dlg)
        box = QListWidget()
        box.setSelectionMode(
            QAbstractItemView.SelectionMode.ExtendedSelection
        )
        layout.addWidget(box)
        ls = candidates()
        for map_layer in ls:
            box.addItem(map_layer.name() + " ｜ " + map_layer.id()[-6:])
            box.item(box.count() - 1).setSelected(
                map_layer in self.active()
            )
        ok = QPushButton(_t("選択レイヤだけで作業"))
        layout.addWidget(ok)
        ok.clicked.connect(dlg.accept)
        if not dlg.exec():
            return
        ids = {ls[box.row(i)].id() for i in box.selectedItems()}
        if not ids:
            raise ValueError(_t("作業レイヤを選択してください。"))
        self.scope = ids
        self.dest = None
        self.refresh()

    def include(self, map_layer):
        if self.scope is not None:
            self.scope.add(map_layer.id())

    def pick(self):
        if self.p.drawing:
            raise ValueError(_t("編集中です。"))
        self.sync()
        tool = Pick(self)
        self.p.drawing = tool
        self.tip.setText(
            (
                _t("左選択・中ドラッグ移動")
                if tool.standard
                else _t("右選択・左ドラッグ移動")
            )
            + _t("\u3000Enter 決定 / Esc 取消")
        )
        self.body.setEnabled(False)
        self.pickbar.show()
        tool.canvas().setMapTool(tool)
        tool.canvas().setFocus()

    def reject(self):
        if isinstance(self.p.drawing, Pick):
            self.p.drawing.stop()
        else:
            self.p.clear_notice()
            super().reject()

    def safe(self, fn):
        try:
            fn()
        except Exception as e:
            support.warn(self, e)

    def refresh(self):
        self.tree.clear()
        self.scope_label.setText(
            (_t("全候補") if self.scope is None else _t("作業対象限定"))
            + _t(
                "\u3000{0} レイヤ ｜ 異なる調査案件を混ぜないでください"
            ).format(len(self.active()))
        )
        for map_layer in self.active():
            for f in map_layer.getFeatures():
                if not f.hasGeometry():
                    continue
                info = json.loads(f["details"] or "{}")
                ends = endpoints(map_layer, f)
                a, b = core.to_xy(ends, ends[0])
                item = QTreeWidgetItem(
                    self.tree,
                    [
                        str(f["uid"]),
                        str(info.get("date", _t("不明"))),
                        map_layer.name(),
                        f"{np.linalg.norm(b - a):.2f}",
                        f"{np.degrees(np.arctan2(*(b - a))) % 360:.2f}",
                        str(f["uid"]),
                        str(f["source"])[:8],
                    ],
                )
                item.ref = map_layer.id(), f.id()
                item.setText(0, self.groups.get(item.ref, str(f["uid"])))
                item.setSelected(f.id() in map_layer.selectedFeatureIds())
        self.tree.resizeColumnToContents(2)

    def selected(self):
        for i in self.tree.selectedItems():
            lid, fid = i.ref
            map_layer = QgsProject.instance().mapLayer(lid)
            if not map_layer or not map_layer.getFeature(fid).isValid():
                raise ValueError(_t("一覧を更新してください。"))
            yield map_layer, map_layer.getFeature(fid)

    def sync(self):
        rows = list(self.selected())
        for map_layer in self.active():
            map_layer.selectByIds(
                [
                    f.id()
                    for layer, f in rows
                    if layer.id() == map_layer.id()
                ]
            )
        if rows:
            self.p.iface.setActiveLayer(rows[0][0])

    def one(self):
        rows = list(self.selected())
        if len(rows) != 1:
            raise ValueError(_t("編集対象を1本選んでください。"))
        return rows[0]

    def write(self, ab, info, pair=None):
        if (
            pair
            and pair[0].customProperty("bathyassist/kind") == "original"
        ):
            info = dict(
                info,
                parent_candidate=info.get("candidate_uuid"),
                candidate_uuid=uuid.uuid4().hex,
                group=pair[1]["uid"],
                original_source=str(pair[1]["source"]),
                original_uid=str(pair[1]["uid"]),
            )
            info.setdefault("edits", []).append(
                dict(before=endpoints(*pair), after=ab)
            )
            pair = None
        if pair:
            map_layer, f = pair
        else:
            map_layer = (
                QgsProject.instance().mapLayer(self.dest)
                if self.dest
                else None
            )
            if not map_layer:
                map_layer = lines.candidate_layer()
                map_layer.setName(_t("手動・統合候補（未確定）"))
                lines.decorate(map_layer, "#228746")
                overlay.add(map_layer)
                self.include(map_layer)
                self.dest = map_layer.id()
            f = QgsFeature(map_layer.fields())
            f["uid"] = (
                self.uid.text().strip()
                or info.get("group")
                or uuid.uuid4().hex[:6]
            )
            f["source"] = uuid.uuid4().hex
        if not map_layer.isEditable() and not map_layer.startEditing():
            raise ValueError(_t("編集できません。"))
        if (
            not np.isfinite(ab).all()
            or np.linalg.norm(np.diff(core.to_xy(ab, ab[0]), axis=0))
            < 0.001
        ):
            raise ValueError(_t("端点を確認してください。"))
        info.setdefault("candidate_uuid", uuid.uuid4().hex)
        if pair:
            info.setdefault("edits", []).append(
                dict(before=endpoints(map_layer, f), after=ab)
            )
        f["details"] = json.dumps(info, ensure_ascii=False)
        f.setGeometry(
            QgsGeometry.fromPolylineXY([QgsPointXY(x, y) for y, x in ab])
        )
        map_layer.beginEditCommand(_t("BathyAssist 測線"))
        try:
            if not (
                map_layer.updateFeature(f)
                if pair
                else map_layer.addFeature(f)
            ):
                raise ValueError(_t("編集に失敗しました。"))
            map_layer.endEditCommand()
        except Exception:
            map_layer.destroyEditCommand()
            raise
        for layer in candidates():
            layer.removeSelection()
        map_layer.selectByIds([f.id()])
        self.p.iface.setActiveLayer(map_layer)
        map_layer.updateExtents()
        map_layer.triggerRepaint()
        self.refresh()

    def batch(self):
        from . import layers as L
        from qgis.PyQt.QtWidgets import QListWidget

        dlg = QDialog(self)
        dlg.setWindowTitle(_t("測線測量だけを複数選択 ｜ 面測量は対象外"))
        layout = QVBoxLayout(dlg)
        box = QListWidget()
        layout.addWidget(box)
        box.setSelectionMode(
            QAbstractItemView.SelectionMode.ExtendedSelection
        )
        ls = [
            map_layer
            for map_layer in QgsProject.instance().mapLayers().values()
            if L.role(map_layer) in ("point", "raw")
        ]
        for map_layer in ls:
            box.addItem(map_layer.name() + "  " + map_layer.id()[-5:])
        b = QPushButton(_t("測線測量であることを確認して検出"))
        layout.addWidget(b)
        b.clicked.connect(dlg.accept)
        if not dlg.exec():
            return
        items = []
        for item in box.selectedItems():
            map_layer = ls[box.row(item)]
            if L.role(map_layer) == "raw":
                path, m = L.original(map_layer)
                date = m["info"]
            else:
                path, (_, m, i) = L.source(map_layer)
                date = m["surveys"][i]
            if m.get("method") == "area":
                raise ValueError(
                    map_layer.name()
                    + _t(" は面測量です。選択から外してください。")
                )
            items.append((path, date, m.get("allow_zero", False)))
        if self.p.job:
            return self.p._notify_busy()
        if not items:
            raise ValueError(_t("対象レイヤを選択してください。"))

        def worker(task):
            out = []
            for i, (path, date, allow) in enumerate(items):
                if task.isCanceled():
                    return []
                out.append(lines.detect(path, date=date, allow_zero=allow))
                task.setProgress(100 * (i + 1) / len(items))
            if len({b[0].sha256 for b in out}) != len(out):
                raise ValueError(_t("同一入力が重複しています。"))
            return out

        self.p.start(
            worker, lambda results: [self.p.add_lines(b) for b in results]
        )

    def assign(self):
        name = self.uid.text().strip()
        if not name or len(name) > 64 or name[0] in "=+-@":
            raise ValueError(
                _t("統合後のID欄に横断位置を指定してください。")
            )
        for map_layer, f in self.selected():
            self.groups[map_layer.id(), f.id()] = name
        self.sync()
        self.refresh()

    def preview(self, items, text, planned=False):
        temp = lines.candidate_layer()
        temp.setName(
            bi(
                "計画測線（取消で破棄）",
                "Planned section (discard on cancel)",
            )
            if planned
            else _t("提案線（取消で破棄）")
        )
        lines.decorate(temp, "#e50067")
        for uid, ab in items:
            f = QgsFeature(temp.fields())
            f["uid"] = uid
            f.setGeometry(
                QgsGeometry.fromPolylineXY(
                    [QgsPointXY(x, y) for y, x in ab]
                )
            )
            if not temp.dataProvider().addFeature(f):
                raise ValueError(_t("プレビュー作成に失敗しました。"))
        temp.updateExtents()
        pr = QgsProject.instance()
        overlay.add(temp)
        lid = temp.id()
        try:
            msg = QMessageBox(self)
            msg.setWindowTitle(
                bi(
                    "診断と地図プレビュー ｜ 赤紫が計画測線",
                    "Preview | Planned lines in magenta",
                )
                if planned
                else _t("診断と地図プレビュー ｜ 赤紫が提案線")
            )
            msg.setTextFormat(Qt.TextFormat.PlainText)
            msg.setText(
                text
                + _t(
                    "\nGPS精度や点群支持を保証しません。未確定候補として採用しますか？"
                )
            )
            msg.setDetailedText(
                json.dumps(self.diagnostics, ensure_ascii=False, indent=2)
            )
            msg.setStandardButtons(
                QMessageBox.StandardButton.Yes
                | QMessageBox.StandardButton.No
            )
            msg.setDefaultButton(QMessageBox.StandardButton.No)
            return msg.exec() == QMessageBox.StandardButton.Yes
        finally:
            if pr.mapLayer(lid):
                pr.removeMapLayer(lid)

    def inputs(self, planned=False):
        rows = list(self.selected())
        if not rows and planned:
            raise ValueError(
                bi(
                    "元候補を選択してください。",
                    "Select source candidates.",
                )
            )
        if not planned and len(rows) < 2:
            raise ValueError(_t("2本以上を選択してください。"))
        origin = np.mean(
            sorted(
                p for map_layer, f in rows for p in endpoints(map_layer, f)
            ),
            axis=0,
        ).tolist()
        records = []
        for map_layer, f in rows:
            info = json.loads(f["details"] or "{}")
            group = self.groups.get((map_layer.id(), f.id()), str(f["uid"]))
            if "parallel" in info or "plan" in info:
                raise ValueError(_t("制約前の候補を選択してください。"))
            if (planned or self.parallel.isChecked()) and "merge" in info:
                if info.get("edits") or not np.allclose(
                    core.to_xy(
                        endpoints(map_layer, f), info["origin_lat_lon"]
                    ),
                    info["merge"]["ab"],
                    rtol=0,
                    atol=1e-5,
                ):
                    raise ValueError(
                        _t(
                            "編集済み統合線です。元候補から平行化してください。"
                        )
                    )
                for row in info["merge"]["inputs"]:
                    ll = surface.geographic(
                        np.asarray(row["ab"]), info["origin_lat_lon"]
                    )
                    records.append(
                        dict(
                            row,
                            group=group,
                            ab=core.to_xy(ll, origin).tolist(),
                        )
                    )
            else:
                spread = {}
                if (
                    "p95_cross_m" in info
                    and not info.get("edits")
                    and "original_a_en" in info
                    and "original_b_en" in info
                    and "origin_lat_lon" in info
                ):
                    current = core.to_xy(
                        endpoints(map_layer, f), info["origin_lat_lon"]
                    )
                    original = [
                        info["original_a_en"],
                        info["original_b_en"],
                    ]
                    if any(
                        np.allclose(line, original, rtol=0, atol=1e-5)
                        for line in (current, current[::-1])
                    ):
                        spread["p95_cross_m"] = info["p95_cross_m"]
                records.append(
                    dict(
                        **spread,
                        candidate_uuid=info.get("candidate_uuid"),
                        id=str(info.get("original_source", f["source"]))
                        + "/"
                        + str(info.get("original_uid", f["uid"])),
                        group=group,
                        date=info.get("date", _t("不明")),
                        derived="merge" in info,
                        ab=core.to_xy(
                            endpoints(map_layer, f), origin
                        ).tolist(),
                    )
                )
        args = (
            records,
            self.end.currentIndex(),
            self.weight.currentIndex(),
            (
                self.limits[0].value(),
                self.limits[1].value(),
                self.limits[2].value() / 100,
            ),
        )

        return origin, args

    def compare_plan(self, demo=False):
        from .plan_ui import PlanDialog

        origin, args = self.inputs(True)
        bearing = (
            float(self.bearing.text())
            if self.bearing.isEnabled() and self.bearing.text().strip()
            else None
        )
        dlg = PlanDialog(
            self, args[0], args[1:], bearing, demo, origin=origin
        )
        try:
            if not dlg.exec() or not dlg.proposal:
                return
            results = self.diagnostics = dlg.proposal
        finally:
            dlg.deleteLater()

        def geo(r):
            ab = np.asarray(r["ab"])
            if np.max(np.linalg.norm(ab, axis=1)) > 10000:
                raise ValueError(
                    bi(
                        "計画線の端点が原点から10 kmを超えます。",
                        "A planned endpoint exceeds 10 km from origin.",
                    )
                )
            return surface.geographic(ab, origin).tolist()

        items = [(r["group"], geo(r)) for r in results]
        text = bi(
            "計画候補　測線長 / 間隔変更による移動 / 抽出半幅",
            "Plan  Length / spacing shift / half-width",
        )
        text += "\n" + "\n".join(
            f"{r['group']}   {r['length_m']:.3f} m / "
            f"{abs(r['spacing_shift_m']):.3f} m / "
            + ("—" if r["half_m"] is None else f"±{r['half_m']:.4f} m")
            for r in results[:10]
        )
        if len(results) > 10:
            text += "\n…"
        if self.preview(items, text, planned=True):
            self.add_set(results, geo, origin, planned=True)

    def combine(self):
        origin, args = self.inputs()
        records = args[0]

        def geo(r):
            return surface.geographic(np.asarray(r["ab"]), origin).tolist()

        if not self.parallel.isChecked():
            r = self.diagnostics = merge.combine(*args)
            name = self.uid.text().strip() or records[0]["group"]
            text = (
                merge.diagnosis(
                    r["normal_range_m"],
                    r["angle_max_deg"],
                    r["overlap"],
                    args[-1],
                )
                + f"\nRMSE {r['rmse_m']:.3f} m"
            )
            if self.preview([(name, geo(r))], text):
                self.write(
                    geo(r),
                    dict(
                        origin_lat_lon=origin,
                        merge=r,
                        group=name,
                        date=_t("統合"),
                    ),
                )
            return
        results = self.diagnostics = merge.parallel(
            *args,
            bearing=(
                float(self.bearing.text())
                if self.bearing.text().strip()
                else None
            ),
        )

        def fmt(v):
            return _t("未評価") if v is None else f"{v:.3f}"

        text = _t("位置別 ｜ 方向修正・中心移動・RMSE 前→後\n") + "\n".join(
            f"{r['group']}　{r['angle_correction_deg']:.2f}°　{r['shift_m']:.3f}"
            f" m　{fmt(r['before']['rmse_m'])} → {fmt(r['rmse_m'])} m"
            for r in results
        )
        if not self.preview([(r["group"], geo(r)) for r in results], text):
            return
        self.add_set(results, geo, origin)

    def add_set(self, results, geo, origin, planned=False):
        layer = lines.candidate_layer()
        caption = (
            bi("計画測線", "Survey plan") if planned else _t("平行制約")
        )
        layer.setName(
            bi("計画測線 候補（未確定）", "Plan (draft)")
            if planned
            else _t("平行制約 候補（未確定）")
        )
        lines.decorate(layer, "#893cba")
        layer.startEditing()
        layer.beginEditCommand(caption)
        try:
            for r in results:
                f = QgsFeature(layer.fields())
                f["uid"] = r["group"]
                f["source"] = uuid.uuid4().hex
                f["details"] = json.dumps(
                    dict(
                        date=caption,
                        origin_lat_lon=origin,
                        candidate_uuid=uuid.uuid4().hex,
                        **({"plan": r} if planned else {"parallel": r}),
                    ),
                    ensure_ascii=False,
                )
                if len(f["details"]) > 1000000:
                    raise ValueError(
                        bi("候補が多すぎます。", "Too many sources.")
                    )
                f.setGeometry(
                    QgsGeometry.fromPolylineXY(
                        [QgsPointXY(x, y) for y, x in geo(r)]
                    )
                )
                if not layer.addFeature(f):
                    raise ValueError(_t("制約線を追加できません。"))
            layer.endEditCommand()
        except Exception:
            layer.destroyEditCommand()
            raise
        for map_layer in candidates():
            map_layer.removeSelection()
        layer.updateExtents()
        overlay.add(layer)
        self.include(layer)
        self.p.iface.setActiveLayer(layer)
        layer.selectAll()
        self.refresh()

    def capture(self, edit):
        pair = self.one() if edit else None

        def save(pts, crs):
            tx = QgsCoordinateTransform(
                crs,
                QgsCoordinateReferenceSystem("EPSG:4326"),
                QgsProject.instance(),
            )
            self.write(
                [[p.y(), p.x()] for p in map(tx.transform, pts)],
                json.loads(pair[1]["details"] or "{}") if pair else {},
                pair,
            )

        if self.p.drawing:
            raise ValueError(_t("進行中の描画を終了してください。"))
        tool = Capture(
            self.p,
            self,
            None,
            None,
            _t("測線"),
            [endpoints(*pair)] if pair else [],
            save,
        )
        self.p.drawing = tool
        self.hide()
        tool.canvas().setMapTool(tool)
        tool.show_panel()

    def transform(self):
        map_layer, f = self.one()
        a, b, t = map(float, self.shift.text().split(","))
        t = np.radians(t)
        ends = endpoints(map_layer, f)
        origin = np.mean(ends, axis=0).tolist()
        xy = core.to_xy(ends, origin)
        xy = xy @ np.array(
            [[np.cos(t), np.sin(t)], [-np.sin(t), np.cos(t)]]
        ) + [a, b]
        self.write(
            surface.geographic(xy, origin).tolist(),
            json.loads(f["details"] or "{}"),
            (map_layer, f),
        )

    def flip(self):
        map_layer, f = self.one()
        self.write(
            endpoints(map_layer, f)[::-1],
            json.loads(f["details"] or "{}"),
            (map_layer, f),
        )

    def history(self, redo):
        map_layer = self.p.iface.activeLayer()
        if map_layer in candidates() and map_layer.isEditable():
            stack = map_layer.undoStack()
            stack.redo() if redo else stack.undo()
            self.refresh()

    def freeze(self):
        from .confirmation import confirm

        if self.p.saving_sections:
            return
        self.sync()
        pairs = list(self.selected())
        if not pairs:
            raise ValueError(_t("確定する候補を選択してください。"))
        copy = lines.candidate_layer()
        for map_layer, f in pairs:
            f["uid"] = self.groups.get((map_layer.id(), f.id()), f["uid"])
            if not copy.dataProvider().addFeature(f):
                raise ValueError(_t("候補コピー失敗"))
        copy.selectAll()
        confirm(self.p, self, copy, pairs, self.active())


class Pick(QgsMapTool):
    """Toggle nearest visible candidate, no geometry edits."""

    def __init__(self, editor):
        self.editor = editor
        canvas = editor.p.iface.mapCanvas()
        super().__init__(canvas)
        self.old = canvas.mapTool()
        self.original = {
            map_layer.id(): map_layer.selectedFeatureIds()
            for map_layer in candidates()
        }
        self.standard = bool(
            int(QSettings().value("bathyassist/mapStyle", 0))
        )
        self.down = None
        self.pan = False

    def stop(self, resume=True, accept=False):
        ed = self.editor
        if ed.p.drawing is not self:
            return
        ed.p.drawing = None
        if not accept:
            for map_layer in candidates():
                if map_layer.id() in self.original:
                    map_layer.selectByIds(self.original[map_layer.id()])
        if self.canvas().mapTool() == self:
            if self.old:
                self.canvas().setMapTool(self.old)
            else:
                self.canvas().unsetMapTool(self)
        ed.pickbar.hide()
        ed.body.setEnabled(True)
        if resume:
            ed.safe(ed.refresh)

    def deactivate(self):
        super().deactivate()
        self.stop()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape:
            self.stop()
        if e.key() in (Qt.Key.Key_Enter, Qt.Key.Key_Return):
            self.stop(accept=True)

    def canvasPressEvent(self, e):
        self.down = e.pos()
        self.pan = e.button() == (
            Qt.MouseButton.MiddleButton
            if self.standard
            else Qt.MouseButton.LeftButton
        )

    def canvasMoveEvent(self, e):
        if self.pan:
            self.canvas().panAction(e)

    def canvasReleaseEvent(self, e):
        if self.pan:
            self.pan = False
            self.canvas().panActionEnd(e.pos())
            return
        if (
            self.down is not None
            and (self.down - e.pos()).manhattanLength() > 4
        ):
            return
        if self.standard and e.button() == Qt.MouseButton.RightButton:
            self.stop(accept=True)
            return
        if e.button() != (
            Qt.MouseButton.LeftButton
            if self.standard
            else Qt.MouseButton.RightButton
        ):
            return
        self.editor.safe(lambda: self.pick(e.mapPoint()))

    def pick(self, pt):
        c = self.canvas()
        pr = QgsProject.instance()
        hits = []
        for map_layer in candidates():
            if (
                map_layer not in c.layers()
                or map_layer not in self.editor.active()
            ):
                continue
            tr = QgsCoordinateTransform(
                map_layer.crs(), c.mapSettings().destinationCrs(), pr
            )
            for f in map_layer.getFeatures():
                geom = f.geometry()
                if geom.isEmpty():
                    continue
                geom.transform(tr)
                dist = (
                    geom.distance(QgsGeometry.fromPointXY(pt))
                    / c.mapUnitsPerPixel()
                )
                if 0 <= dist <= 10:
                    hits.append((dist, map_layer.id(), f.id()))
        if not hits:
            return
        _, lid, fid = min(hits)
        map_layer = pr.mapLayer(lid)
        if fid in map_layer.selectedFeatureIds():
            map_layer.deselect(fid)
        else:
            map_layer.select(fid)
        self.editor.refresh()
