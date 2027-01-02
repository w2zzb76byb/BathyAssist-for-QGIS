from .i18n import tr as _t
from .support import warn
from .i18n import bi
from pathlib import Path
from qgis.PyQt.QtWidgets import QMessageBox, QFileDialog
from qgis.PyQt.QtGui import QIcon, QAction
from . import overlay
from qgis.core import QgsProject, QgsApplication, QgsTask, QgsVectorLayer


class Plugin:
    def __init__(self, iface):
        self.iface = iface
        self.actions = []
        self.section_actions = []
        self.saving_sections = False
        self.job = None
        self.running_item = None
        self._busy_item = None
        self.drawing = None
        self.alive = False
        self.hidden = set()
        self.originals = {}
        self.points = []
        self.last = {}
        self.zoom = True

    def initGui(self):
        if self.alive:
            return
        self.alive = True
        from qgis.PyQt.QtWidgets import QMenu

        items = [
            (
                _t("01 データの取り込み"),
                [
                    (
                        bi(
                            "列を選んで取り込む（測深・水位）",
                            "Import with column mapping",
                        ),
                        "mapping",
                    ),
                    (_t("生測深点を追加"), "raw"),
                    (
                        bi(
                            "生測点にズーム（地点選択）",
                            "Zoom to raw survey locations",
                        ),
                        "site_zoom",
                    ),
                    (_t("水位観測表を追加"), "water"),
                    (_t("補正済み全件CSV") + " / XYZ", "import_points"),
                    (_t("既存の点を割当・取込"), "external"),
                    (_t("解析フォルダを再登録"), "reload"),
                    (_t("調査・処理概要"), "info"),
                ],
            ),
            (
                _t("02 水位補正"),
                [
                    (bi("測深・水位を確認して補正",
                        "Review and correct soundings"), "correct"),
                    (_t("高さ基準を後登録"), "datum"),
                    (
                        bi(
                            "測点の確認・除外・復元",
                            "Review, exclude or restore points",
                        ),
                        "review",
                    ),
                    (_t("補正結果を確認"), "info"),
                ],
            ),
            (
                _t("03 水深図・河床標高図の作成"),
                [
                    (
                        bi(
                            "等水深線図の作成（水面からの深さ）",
                            "Map raw or corrected depths",
                        ),
                        "isobaths",
                    ),
                    (_t("河床標高図の作成（1回分の調査）"), "single"),
                ],
            ),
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
                    (
                        bi("計画測線の人工デモ", "Survey plan demo"),
                        "plan_demo",
                    ),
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
            (_t("07 一括解析"), [
                (bi("測深 → 補正 → 面的解析",
                    "Soundings → correction → area analysis"), "batch"),
            ]),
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
                    child = group.addAction(title)
                    if key in ("rename", "freeze"):
                        self.section_actions.append(child)
                    child.triggered.connect(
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
        return QgsProject.instance().readEntry(
            "BathyAssist", "/workRoot", ""
        )[0]

    @directory.setter
    def directory(self, value):
        QgsProject.instance().writeEntry(
            "BathyAssist", "/workRoot", str(value)
        )

    def clear_notice(self):
        item = getattr(self, "notice", None)
        if item is not None:
            self.notice = None
            try:
                self.iface.messageBar().popWidget(item)
            except RuntimeError:
                pass

    def _clear_busy(self):
        item, self._busy_item = self._busy_item, None
        if item is not None:
            try:
                self.iface.messageBar().popWidget(item)
            except (AttributeError, RuntimeError):
                # The user or the message bar timer can dismiss it first.
                pass

    def _notify_busy(self):
        """Leave the current task running. Do not queue another action."""
        from qgis.core import Qgis

        message = bi(
            "BathyAssistで処理中です。完了後にもう一度操作してください。",
            "A task is running. Try again when it finishes.",
        )
        self._clear_busy()
        try:
            bar = self.iface.messageBar()
            item = bar.createMessage("BathyAssist", message)
            bar.pushWidget(item, Qgis.MessageLevel.Info, 4)
            self._busy_item = item
        except (AttributeError, TypeError, RuntimeError):
            QMessageBox.information(
                self.iface.mainWindow(), "BathyAssist", message
            )

    def clear_progress(self):
        self._clear_busy()
        item = self.running_item
        self.running_item = None
        if item is not None:
            try:
                self.iface.messageBar().popWidget(item)
            except RuntimeError:
                # A dismissed message may already have been deleted by Qt.
                pass

    def show_progress(self, job, state):
        """Only the GUI timer touches the message bar, never the worker."""
        from time import monotonic
        from qgis.gui import QgsMessageBar
        from qgis.PyQt.QtCore import QTimer

        if not hasattr(self.iface, "messageBar"):
            return
        bar = self.iface.messageBar()
        if not isinstance(bar, QgsMessageBar):
            return
        started = monotonic()
        item = bar.createMessage("BathyAssist", state[0])
        timer = QTimer(item)

        def update():
            if self.job is not job or self.running_item is not item:
                timer.stop()
                return
            minutes, seconds = divmod(int(monotonic() - started), 60)
            stage = (
                bi("中断中", "Cancelling") if job.isCanceled() else state[0]
            )
            item.setText(
                f"{stage}   {job.progress():.0f}%   {minutes:02}:{seconds:02}"
            )

        timer.timeout.connect(update)
        self.running_item = item
        bar.pushWidget(item)
        timer.start(400)

    def reset(self):
        self.clear_progress()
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
        if not self.alive:
            return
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
        self.section_actions.clear()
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
        if (
            mode in ("editor", "sections", "style", "plan_demo")
            and self.job
        ):
            return self._notify_busy()
        if (
            mode in ("editor", "sections", "style", "plan_demo")
            and self.drawing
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
        if mode == "plan_demo":
            from .plan_demo import open_demo

            return open_demo(self)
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

            return dialog(self, handoff[0]) if handoff else dialog(self)
        if mode == "about":
            from .about import AboutDialog

            box = AboutDialog(
                self.iface.mainWindow(),
                "Author: Ryuna Abe\nDevelopment assistance: ChatGPT (OpenAI)",
            )
            try:
                box.exec()
            finally:
                box.deleteLater()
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
            return self._notify_busy()
        from . import analysis, lines, workflow, forms

        win = self.iface.mainWindow()
        if mode == "site_zoom":
            from . import layers as binding, site_zoom

            active = self.iface.activeLayer()
            if binding.role(active) != "raw":
                raise ValueError(
                    bi(
                        "生測深点レイヤを選んでください。",
                        "Select a raw sounding layer.",
                    )
                )
            if not binding.original(active)[1]["info"].get("gps"):
                raise ValueError(
                    bi(
                        "座標が有効な測点がありません。",
                        "No valid locations.",
                    )
                )
            return site_zoom.zoom(self, active)
        if mode == "mapping":
            from .mapping_ui import dialog

            return dialog(self)
        if mode == "review":
            from .review import dialog

            return dialog(self)
        if mode == "isobaths":
            from .depth_ui import dialog

            return dialog(self)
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
        if mode in ("rename", "freeze"):
            from .confirmation import confirm

            if self.saving_sections:
                return
            if mode == "rename":
                return confirm(
                    self, win, lines.rename_copy(layer), [], [], rename=True
                )
            pairs = (
                [(layer, f) for f in layer.selectedFeatures()]
                if layer
                else []
            )
            return confirm(self, win, layer, pairs, [layer])
        if mode == "draft":
            folder = QFileDialog.getExistingDirectory(
                win, _t("候補の保存先")
            )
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
                raise ValueError(
                    _t("検出時の候補レイヤを選択してください。")
                )
            return self.add_lines(self.originals[layer.id()])
        return forms.process(
            self, "import" if mode == "import_points" else mode, handoff
        )

    def start(self, work, done):
        # A second dialog may have opened before the first task started.
        if self.job is not None:
            return self._notify_busy()

        def finish(error, result=None):
            if self.job is not job:
                return
            self.job = None
            self.clear_progress()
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
        if isinstance(getattr(work, "stage", None), list):
            try:
                self.show_progress(job, work.stage)
            except (AttributeError, TypeError, RuntimeError):
                # Keep native task progress when no GUI bar is available.
                self.clear_progress()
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
