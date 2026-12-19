from .i18n import tr as _t
from .support import warn
from pathlib import Path
from qgis.PyQt.QtWidgets import QMessageBox, QFileDialog
from qgis.PyQt.QtGui import QIcon, QAction
from . import overlay
from qgis.core import QgsProject, QgsApplication, QgsTask, QgsVectorLayer


class Plugin:
    def __init__(self, iface):
        self.iface = iface
        self.actions = []
        self.job = None
        self.drawing = None
        self.alive = False
        self.hidden = set()
        self.originals = {}
        self.points = []
        self.last = {}
        self.zoom = True

    def initGui(self):
        self.alive = True
        from qgis.PyQt.QtWidgets import QMenu

        items = [
            (
                _t("01 データの取り込み"),
                [
                    (_t("生測深点を追加"), "raw"),
                    (_t("水位観測表を追加"), "water"),
                    (_t("補正済み全件CSV"), "import_points"),
                    (_t("既存の点を割当・取込"), "external"),
                    (_t("解析フォルダを再登録"), "reload"),
                    (_t("調査・処理概要"), "info"),
                ],
            ),
            (
                _t("02 水位補正"),
                [
                    (_t("生CSVと水位Excelを確認・補正"), "correct"),
                    (_t("高さ基準を後登録"), "datum"),
                    (_t("補正結果を確認"), "info"),
                ],
            ),
            (_t("03 河床地形の生成"), [(_t("単日河床面"), "single")]),
            (
                _t("04 面的河床変動解析"),
                [
                    (_t("解析ポリゴンを描く"), "polygon"),
                    (_t("測点・保存面から比較／閾値変更"), "area"),
                ],
            ),
            (
                _t("05 横断面解析"),
                [
                    (_t("測線の選択・統合・編集"), "editor"),
                    (_t("研究断面・単日と比較"), "sections"),
                    (_t("測線候補を検出"), "detect"),
                    (_t("手動測線を追加"), "manual"),
                    (_t("選択候補を反転"), "reverse"),
                    (_t("初期候補を再表示"), "restore"),
                    (_t("未確定候補を保存"), "draft"),
                    (_t("保存候補を再開"), "resume"),
                    (_t("既存直線を候補に複製"), "import"),
                    (_t("選択候補を確定・別名保存"), "freeze"),
                    (_t("確定測線を改名・別名保存"), "rename"),
                    (_t("確定線から断面標本を計算"), "profile"),
                ],
            ),
            (
                _t("06 成果物の作成"),
                [
                    (_t("レイヤ表示・復元"), "switches"),
                    (_t("表示のみ変更（格子・測点・ラスタ）"), "style"),
                    (_t("旧結果比較（端末内のみ）"), "compare"),
                    (_t("入力点の表示を復元"), "unhide"),
                    (_t("地形ラスタ・等値線・飛び地・配色"), "spatial"),
                    (_t("4分割図・PNG・PDF"), "four"),
                    (_t("横断面図"), "chart"),
                ],
            ),
            (_t("07 一括解析"), [(_t("生CSV → 補正 → 面的解析"), "batch")]),
            (_t("調査時刻の表示"), "times"),
            (_t("人工デモ"), "demo"),
            (_t("人工デモの差を診断"), "diagnose"),
            (_t("処理を中断"), "cancel"),
            (_t("BathyAssist について"), "about"),
        ]
        self.menu = QMenu("BathyAssist", self.iface.mainWindow())
        for label, children in items:
            if isinstance(children, list):
                group = self.menu.addMenu(label)
                action = group.menuAction()
                for title, key in children:
                    group.addAction(title).triggered.connect(
                        lambda checked=False, m=key: self.guard(m)
                    )
            else:
                action = self.menu.addAction(label)
                action.triggered.connect(
                    lambda checked=False, m=children: self.guard(m)
                )
            self.iface.addPluginToMenu("BathyAssist", action)
            self.actions.append(action)
        self.button = QAction(
            QIcon(str(Path(__file__).with_name("icon.svg"))),
            "BathyAssist",
            self.iface.mainWindow(),
        )
        from qgis.PyQt.QtGui import QCursor

        self.button.triggered.connect(
            lambda checked=False: self.menu.popup(QCursor.pos())
        )
        self.iface.addToolBarIcon(self.button)
        QgsProject.instance().cleared.connect(self.reset)

    @property
    def directory(self):
        return QgsProject.instance().readEntry("BathyAssist", "/workRoot", "")[0]

    @directory.setter
    def directory(self, value):
        QgsProject.instance().writeEntry("BathyAssist", "/workRoot", str(value))

    def clear_notice(self):
        item = getattr(self, "notice", None)
        if item is not None:
            self.notice = None
            try:
                self.iface.messageBar().popWidget(item)
            except RuntimeError:
                pass

    def reset(self):
        self.clear_notice()
        if getattr(self, "drawing", None):
            self.drawing.stop(False)

        if self.job:
            self.job.cancel()
        self.hidden.clear()
        self.originals.clear()
        self.points = []
        self.last = {}
        self.job = None

    def unload(self):
        if getattr(self, "editor", None):
            self.editor.close()
        self.alive = False
        self.reset()
        QgsProject.instance().cleared.disconnect(self.reset)
        self.iface.removeToolBarIcon(self.button)
        self.button.deleteLater()
        for action in self.actions:
            self.iface.removePluginMenu("BathyAssist", action)
        self.actions.clear()
        self.menu.deleteLater()

    def guard(self, mode, handoff=()):
        try:
            self.run(mode, handoff)
        except Exception as e:
            warn(self.iface.mainWindow(), e)

    def run(self, mode, handoff=()):
        if mode == "times":
            from .survey_time import settings

            return settings(self.iface.mainWindow())
        if mode == "datum":
            from .datum import dialog

            return dialog(self)
        if mode in ("editor", "sections", "style") and (
            self.drawing or self.job
        ):
            raise ValueError(
                _t("描画または処理を終えてから開始してください。")
            )
        if mode == "switches":
            from .display_grid import layer_switches

            return layer_switches(self)
        if mode == "style":
            from .display_grid import dialog as style_dialog

            return style_dialog(self)
        if mode == "editor":
            from .editor import Editor

            if not getattr(self, "editor", None):
                self.editor = Editor(self)
            self.editor.refresh()
            self.editor.show()
            self.editor.raise_()
            return
        if mode == "sections":
            from .profiles import dialog

            return dialog(self)
        if mode == "about":
            from qgis.core import Qgis
            from qgis.PyQt.QtCore import QT_VERSION_STR, PYQT_VERSION_STR

            QMessageBox.about(
                self.iface.mainWindow(),
                "BathyAssist for QGIS",
                _t(
                    "BathyAssist for QGIS  0.11.0\nAuthor: Ryuna Abe\n"
                    "Development assistance: ChatGPT (OpenAI)\n"
                    "Experimental |"
                    " 研究用・個別対応の保証なし\nQGIS {0}  ｜  Qt {1}  ｜ "
                    " PyQt {2}\nCore 0.2.9-beta  /  測深補正"
                    " 3.1.16・3.1.19\n研究用試作版。"
                    "基準・支持範囲と除外点を確認してください。"
                ).format(Qgis.QGIS_VERSION, QT_VERSION_STR, PYQT_VERSION_STR),
            )
            return
        if mode == "cancel":
            if getattr(self, "drawing", None):
                self.drawing.stop()
            if self.job:
                self.job.cancel()
            return
        if getattr(self, "drawing", None):
            raise ValueError(
                _t("描画をEnterで確定するか Esc で取り消してください。")
            )
        if self.job:
            raise ValueError(_t("解析実行中です。"))
        try:
            from . import analysis, lines, workflow, forms
        except ImportError:
            raise
        win = self.iface.mainWindow()
        layer = self.iface.activeLayer()
        if mode in (
            "diagnose",
            "raw",
            "water",
            "reload",
            "detect",
            "info",
            "four",
            "chart",
            "external",
        ):
            return forms.simple(self, mode)
        if mode == "compare":
            from .compare_local import compare
            from json import dumps

            left = QFileDialog.getExistingDirectory(
                win, _t("旧結果 ｜ metadata.json と grid.csv のフォルダ")
            )
            if not left:
                return
            right = QFileDialog.getExistingDirectory(
                win, _t("今回結果 ｜ area フォルダ")
            )
            if right:
                forms.ask(
                    win,
                    _t("端末内専用 ｜ 今回 − 旧。条件相違時は参考値"),
                    dumps(compare(left, right), indent=2),
                )
            return
        if mode == "unhide":
            for lid in self.hidden:
                node = QgsProject.instance().layerTreeRoot().findLayer(lid)
                if node:
                    node.setItemVisibilityChecked(True)
            self.hidden.clear()
            return
        if mode == "spatial":
            from .spatial_ui import dialog

            return dialog(self)
        if mode == "demo":
            target = QFileDialog.getExistingDirectory(
                win, _t("人工デモの保存先（実際の調査結果ではありません）")
            )
            if not target:
                return
            directory = Path(__file__).parent / "demo"
            paths = [
                directory / "area_before.csv",
                directory / "area_after.csv",
            ]
            options = analysis.sf.Options(h=0.5, edge=3, radius=1.5)
            self.start(
                lambda task: workflow.run(
                    target,
                    "demo",
                    paths,
                    opt=options,
                    origin=[10.0, -150.0],
                    datum="SYNTHETIC_DATUM",
                    cancel=task.isCanceled,
                ),
                self.show,
            )
            return
        if mode in ("polygon", "manual"):
            if mode == "manual":
                new = lines.candidate_layer()
                from qgis.core import Qgis

                cfg = new.editFormConfig()
                cfg.setSuppress(Qgis.AttributeFormSuppression.On)
                new.setEditFormConfig(cfg)
                new.featureAdded.connect(lambda fid: new.selectByIds([fid]))
            else:
                new = QgsVectorLayer(
                    "Polygon?crs=EPSG:4326",
                    _t("BathyAssist 外周（描画後に1件選択）"),
                    "memory",
                )
            if mode == "polygon":
                new.setCustomProperty("bathyassist/kind", "outer")
                overlay.style_boundary(new)
            overlay.add(new)
            self.iface.setActiveLayer(new)
            new.startEditing()
            self.iface.actionAddFeature().trigger()
            if mode == "polygon":

                def ended():
                    if (
                        not new.featureCount()
                        and QgsProject.instance().mapLayer(new.id())
                    ):
                        new.rollBack()
                        QgsProject.instance().removeMapLayer(new.id())

                tool = self.iface.mapCanvas().mapTool()
                if tool:

                    def release():
                        tool.deactivated.disconnect(release)
                        try:
                            ended()
                        except RuntimeError:
                            pass

                    tool.deactivated.connect(release)
            return
        if mode == "import":
            return self.iface.setActiveLayer(lines.import_candidates(layer))
        if mode == "reverse":
            return lines.reverse(layer)
        if mode == "rename":
            copy = lines.rename_copy(layer)
            names = lines.naming(win, copy)
            if names:
                folder = QFileDialog.getExistingDirectory(
                    win, _t("改名した確定線の保存先（元の測線は保持）")
                )
                if folder:
                    self.iface.setActiveLayer(
                        lines.freeze(copy, Path(folder), names)
                    )
            return
        if mode == "freeze":
            names = lines.naming(win, layer)
            if names:
                folder = QFileDialog.getExistingDirectory(
                    win, _t("確定線の保存先")
                )
                if folder:
                    pairs = [(layer, f) for f in layer.selectedFeatures()]
                    self.iface.setActiveLayer(
                        lines.freeze(layer, Path(folder), names)
                    )
                    overlay.retire(pairs, [layer])
                    self.clear_notice()
            return
        if mode == "draft":
            folder = QFileDialog.getExistingDirectory(win, _t("候補の保存先"))
            if folder:
                QMessageBox.information(
                    win,
                    _t("未確定で保存"),
                    str(lines.save_draft(layer, Path(folder))),
                )
            return
        if mode == "resume":
            p = QFileDialog.getOpenFileName(
                win, _t("候補を開く"), "", _t("候補 (candidates_*.json)")
            )[0]
            if p:
                self.iface.setActiveLayer(lines.load_draft(Path(p)))
            return
        if mode == "restore":
            if (
                layer
                and layer.id() not in self.originals
                and layer.customProperty("bathyassist/initial", "")
            ):
                return self.iface.setActiveLayer(
                    lines.load_draft(
                        initial=layer.customProperty("bathyassist/initial")
                    )
                )
            if not layer or layer.id() not in self.originals:
                raise ValueError(_t("検出時の候補レイヤを選択してください。"))
            return self.add_lines(self.originals[layer.id()])
        return forms.process(
            self, "import" if mode == "import_points" else mode, handoff
        )

    def start(self, work, done):
        def finish(error, result=None):
            if self.job is not job:
                return
            self.job = None
            if not self.alive or not job or job.isCanceled():
                return
            try:
                if error:
                    raise error
                done(result)
            except Exception as exc:
                warn(self.iface.mainWindow(), exc)

        job = self.job = QgsTask.fromFunction(
            "BathyAssist", work, on_finished=finish
        )
        QgsApplication.taskManager().addTask(self.job)

    def add_lines(self, bundle):
        from .lines import display

        layer = display(bundle)
        self.originals[layer.id()] = bundle
        if getattr(self, "editor", None):
            self.editor.include(layer)
            self.editor.refresh()
        self.iface.setActiveLayer(layer)
        self.iface.zoomToActiveLayer()
        report = bundle[3]
        self.clear_notice()
        bar = self.iface.messageBar()
        item = bar.createMessage(
            layer.name() + _t(" ｜ 未確認の候補"),
            _t(
                "半径 {0} m・半径80/100/120%で {1} 本。検出 {2} 本。"
                "軌跡は行順で時刻順未保証。"
                "移動軌跡・近接線の誤検出を確認し、"
                "頂点ツール等で修正してください。"
            ).format(
                format(report["radius_m"], ".2f"),
                report["counts_at_80_100_120_percent"],
                layer.featureCount(),
            ),
        )

        from qgis.core import Qgis

        bar.pushWidget(item, Qgis.MessageLevel.Warning, 12)
        self.notice = item

    def show(self, result):
        from .forms import show

        show(self, result)
