"""Map and print representations of immutable cell arrays."""

from .i18n import tr as _t
import json
import math
from pathlib import Path
from qgis.core import (
    QgsProject,
    QgsRasterLayer,
    QgsFillSymbol,
    QgsRuleBasedRenderer,
    QgsCoordinateTransform,
    QgsCoordinateReferenceSystem,
    QgsPointXY,
)
from qgis.PyQt.QtWidgets import (
    QCheckBox,
    QSpinBox,
    QDoubleSpinBox,
    QLineEdit,
    QDialog,
    QFormLayout,
    QPushButton,
)
from qgis.PyQt.QtGui import QColor
from . import (
    layers as L,
    spatial,
    spatial_ui as ui,
    workflow as w,
    presentation as view,
    support,
)

KEYS = ("bed_0", "bed_1", "delta", "support")
DEFAULT = dict(
    grid=False,
    points=False,
    continuous=True,
    reverse=False,
    classes=9,
    opacity=100,
    width=0.09,
    color="#455566",
    low="",
    high="",
    limit="",
)


def settings(map_layer):
    return dict(
        DEFAULT,
        **json.loads(map_layer.customProperty("bathyassist/style05", "{}")),
    )


class Fields:
    def __init__(self, form, *, single=False):
        self.inputs = {}
        for k, label in [
            ("grid", _t("格子線を重ねる")),
            ("points", _t("同じ解析の補正点を表示")),
            ("continuous", _t("連続色（OFFで段階色）")),
            ("classes", _t("階級数")),
            ("reverse", _t("連続量の配色を反転")),
            ("opacity", _t("不透明度 %")),
            ("color", _t("格子線色")),
            ("width", _t("格子線幅 mm")),
            ("low", _t("河床高 下限 m（空欄は自動）")),
            ("high", _t("河床高 上限 m")),
            ("limit", _t("変動 ± m（空欄は自動）")),
        ]:
            val = DEFAULT[k]
            if isinstance(val, bool):
                b = QCheckBox()
            elif isinstance(val, int):
                b = QSpinBox()
                b.setRange(2 if k == "classes" else 0, 100)
            elif isinstance(val, float):
                b = QDoubleSpinBox()
                b.setRange(0.01, 5)
            else:
                b = QLineEdit()
            self.inputs[k] = b
            if not single or k != "limit":
                form.addRow(label, b)
        self.inputs["continuous"].toggled.connect(
            self.inputs["classes"].setDisabled
        )
        self.load(DEFAULT)

    def load(self, style):
        for k, b in self.inputs.items():
            v = style[k]
            if isinstance(b, QCheckBox):
                b.setChecked(v)
            elif isinstance(b, QLineEdit):
                b.setText(v)
            else:
                b.setValue(v)

    def get(self):
        s = {
            k: (
                b.isChecked()
                if isinstance(b, QCheckBox)
                else (
                    b.text().strip()
                    if isinstance(b, QLineEdit)
                    else b.value()
                )
            )
            for k, b in self.inputs.items()
        }
        if not QColor(s["color"]).isValid():
            raise ValueError(
                _t("格子線色は #455566 のように入力してください。")
            )
        if s["low"] or s["high"]:
            if (
                not s["low"]
                or not s["high"]
                or not -math.inf
                < float(s["low"])
                < float(s["high"])
                < math.inf
            ):
                raise ValueError(
                    _t("河床高の下限・上限を両方指定してください。")
                )
        if s["limit"] and not 0 < float(s["limit"]) < math.inf:
            raise ValueError(_t("変動範囲は正の有限値です。"))
        return s


def cache(root, m):
    # Only reuse a locally generated, complete, unmasked display set.
    sha = m["files"][m["cache"]]
    w.resolve(root, m, m["cache"])
    keys = KEYS if len(m["surveys"]) == 2 else ("bed_0",)
    for d in root.glob("gis_*"):
        try:
            if d.is_symlink() or not (d / "display05.json").is_file():
                continue
            stamp = w.read(d / "display05.json")
            if (
                stamp["source"] == sha
                and stamp["run"] == m["run_id"]
                and all(
                    not (d / (k + ".tif")).is_symlink()
                    and w.sha(d / (k + ".tif")) == stamp[k]
                    for k in keys
                )
            ):
                return d
        except (ValueError, KeyError, OSError):
            continue
    d, _ = spatial.export(root, m)
    w.a.save(
        d / "display05.json",
        dict(
            source=sha,
            run=m["run_id"],
            **{k: w.sha(d / (k + ".tif")) for k in keys},
        ),
    )
    return d


def profile(meta, s):
    lo, hi = map(float, (s["low"], s["high"]) if s["low"] else meta["range"])
    if lo == hi:
        lo -= 0.001
        hi += 0.001
    lim = float(s["limit"] or meta.get("limit") or 0.01)
    return dict(meta, range=[lo, hi], limit=lim, style05=s)


def apply(root, m, layers, s, dest=None, activate=False):
    pr = QgsProject.instance()
    tree = pr.layerTreeRoot()
    meta = profile(m["area"], s)
    derived = dest is not None
    dest = dest or cache(root, m)
    groupid = dest.name
    vectors = [
        map_layer
        for map_layer in layers
        if L.role(map_layer) in ("bed", "change", "support")
    ]
    vectors.sort(
        key=lambda map_layer: int(
            map_layer.customProperty("bathyassist/index")
        )
    )
    if len(vectors) not in (1, 4):
        raise ValueError(_t("格子セットを01から再登録してください。"))
    prepared = []
    for v, k in zip(vectors, KEYS):
        path = dest / (k + ".tif")
        r = next(
            (
                map_layer
                for map_layer in pr.mapLayers().values()
                if isinstance(map_layer, QgsRasterLayer)
                and (
                    derived
                    or map_layer.customProperty("bathyassist/view05") == v.id()
                )
                and Path(map_layer.source()) == path
                and map_layer.isValid()
            ),
            None,
        )
        if r is None:
            r = QgsRasterLayer(str(path), _t("表示 ｜ ") + v.name())
            r.setCustomProperty("bathyassist/autoName", r.name())
        if not r.isValid() or not r.crs().isValid():
            raise ValueError(_t("表示ラスタを開けません。"))
        pt = QgsCoordinateTransform(
            r.crs(), QgsCoordinateReferenceSystem("EPSG:4326"), pr
        ).transform(QgsPointXY(0, 0))
        if (
            max(
                abs(pt.y() - meta["origin"][0]),
                abs(pt.x() - meta["origin"][1]),
            )
            > 1e-8
        ):
            raise ValueError(_t("表示原点が一致しません。"))
        r.setCustomProperty("bathyassist/view05", v.id())
        r.setCustomProperty("bathyassist/derived_id", groupid)
        limits = (
            [-meta["limit"], meta["limit"]] if k == "delta" else meta["range"]
        )
        ui.paint(
            r,
            *limits,
            9 if s["continuous"] else s["classes"],
            s["continuous"],
            s["opacity"],
            k,
            s["reverse"],
        )
        prepared.append((v, r))
    for v, r in prepared:
        node = tree.findLayer(v.id())
        rn = tree.findLayer(r.id())
        on = (
            node.itemVisibilityChecked()
            if rn is None or not v.customProperty("bathyassist/style05")
            else rn.itemVisibilityChecked()
        )
        if rn is None:
            group = node.parent()
            idx = group.children().index(node)
            pr.addMapLayer(r, False)
            rn = group.insertLayer(idx + 1, r)
        sym = QgsFillSymbol.createSimple(
            {
                "style": "no",
                "outline_style": "solid",
                "outline_width": str(s["width"]),
                "outline_color": s["color"],
            }
        )
        sym.symbolLayer(0).setStrokeColor(QColor(s["color"]))
        # Keep the complete GPKG for analysis. Only render valid cells of
        # this panel.
        renderer = QgsRuleBasedRenderer(sym)
        predicates = (
            '"support" IN (1,3)',
            '"support" IN (2,3)',
            '"support" = 3',
            '"support" >= 0',
        )
        rule = renderer.rootRule().children()[0]
        rule.setFilterExpression(
            predicates[int(v.customProperty("bathyassist/index"))]
        )
        rule.setLabel(_t("格子線"))
        v.setRenderer(renderer)
        v.setOpacity(s["opacity"] / 100)
        v.setCustomProperty("bathyassist/style05", json.dumps(s))
        v.triggerRepaint()
        rn.setItemVisibilityChecked(on)
        node.setItemVisibilityChecked(on and s["grid"])
    ui.visibility(
        [map_layer for map_layer in layers if L.role(map_layer) == "point"],
        False,
        s["points"],
    )
    from .overlay import front

    front()
    return (
        [r for v, r in prepared],
        meta,
        [[v, r] if s["grid"] else [r] for v, r in prepared],
    )


def restore(root, m, ls):
    tree = QgsProject.instance().layerTreeRoot()
    for map_layer in ls:
        if L.role(map_layer) not in ("bed", "support", "change"):
            continue
        j = int(map_layer.customProperty("bathyassist/index"))
        meta = m["area"]
        lim = meta.get("limit") or 0.01
        tmp = view.styled(
            root / m["grid"],
            ["before_m", "after_m", "delta_m", "support"][j],
            "tmp",
            meta["range"] if j < 2 else [-lim, lim],
            [view.BED, view.BED, view.CHANGE, view.SUPPORT][j],
        )
        map_layer.setRenderer(tmp.renderer().clone())
        map_layer.setOpacity(1)
        for r in QgsProject.instance().mapLayers().values():
            if r.customProperty("bathyassist/view05") == map_layer.id():
                node = tree.findLayer(r.id())
                tree.findLayer(map_layer.id()).setItemVisibilityChecked(
                    node.itemVisibilityChecked()
                )
                node.setItemVisibilityChecked(False)
        map_layer.removeCustomProperty("bathyassist/style05")
        map_layer.triggerRepaint()


def dialog(plugin):
    from .forms import combo, selected

    d = QDialog(plugin.iface.mainWindow())
    d.setWindowTitle(_t("保存格子の表示 ｜ 値・積算は変更しません"))
    form = QFormLayout(d)
    box = combo("bed change support", plugin.last.get("bed"))
    form.addRow(_t("解析"), box)
    fields = Fields(form)

    def load():
        if selected(box):
            fields.load(settings(selected(box)))

    box.currentIndexChanged.connect(load)
    load()

    def update(vector):
        try:
            layer = selected(box)
            root, m, _ = L.binding(layer)
            ls = [
                map_layer
                for map_layer in QgsProject.instance().mapLayers().values()
                if map_layer.customProperty("bathyassist/run") == m["run_id"]
                and L.role(map_layer) in ("bed", "support", "change", "point")
            ]
            if vector:
                restore(root, m, ls)
            else:
                apply(root, m, ls, fields.get())
        except Exception as e:
            support.warn(d, e)

    for title, mode in [
        (_t("ラスタ表示を適用"), False),
        (_t("旧ベクタ9階級に戻す（上の設定は不使用）"), True),
    ]:
        btn = QPushButton(title)
        btn.clicked.connect(lambda _, v=mode: update(v))
        form.addRow(btn)
    d.exec()


def layer_switches(plugin):
    from qgis.PyQt.QtWidgets import QListWidget, QListWidgetItem
    from qgis.PyQt.QtCore import Qt

    d = QDialog(plugin.iface.mainWindow())
    d.setWindowTitle(_t("レイヤ表示 ｜ チェック変更分だけ適用"))
    form = QFormLayout(d)
    box = QListWidget()
    form.addRow(box)
    roles = {
        "bed": _t("河床面"),
        "change": _t("標高差"),
        "raster": _t("表示ラスタ"),
        "raw": _t("生測点"),
        "point": _t("補正済み"),
        "track": _t("軌跡"),
        "candidate_points": _t("候補点"),
        "original": _t("元候補"),
        "outer": _t("外周・除外"),
        "fixed": _t("確定測線"),
        "support": _t("支持区分"),
    }
    project = QgsProject.instance()
    tree = project.layerTreeRoot()
    for layer in project.mapLayers().values():
        role = layer.customProperty("bathyassist/kind") or L.role(layer)
        if (
            not role
            and layer.customProperty("bathyassist/state") == "candidate"
        ):
            role = "original"
        if layer.customProperty("bathyassist/view05"):
            role = "raster"
        if (
            layer.customProperty("bathyassist/view05")
            and Path(layer.source()).stem == "support"
        ):
            role = "support"
        if role not in roles:
            continue
        node = tree.findLayer(layer.id())
        if not node:
            continue
        item = QListWidgetItem(
            roles[role] + " ｜ " + layer.name() + " " + layer.id()[-5:], box
        )
        item.lid = layer.id()
        item.initial = node.itemVisibilityChecked()
        item.setCheckState(
            Qt.CheckState.Checked if item.initial else Qt.CheckState.Unchecked
        )

    def change(reset):
        for i in range(box.count()):
            item = box.item(i)
            n = tree.findLayer(item.lid)
            if not n:
                continue
            value = item.checkState() == Qt.CheckState.Checked
            k = "bathyassist/previous05"
            if reset:
                old = n.customProperty(k, "")
                if old not in ("on", "off"):
                    continue
                value = old == "on"
                n.removeCustomProperty(k)
                item.setCheckState(
                    Qt.CheckState.Checked
                    if value
                    else Qt.CheckState.Unchecked
                )
            elif item.initial == value:
                continue
            elif not n.customProperty(k, ""):
                n.setCustomProperty(k, "on" if item.initial else "off")
            n.setItemVisibilityChecked(value)
            item.initial = value

    for text, reset in [
        (_t("変更を適用"), False),
        (_t("この画面で変更した表示を復元"), True),
    ]:
        btn = QPushButton(text)
        btn.clicked.connect(lambda _, r=reset: change(r))
        form.addRow(btn)
    d.resize(580, 440)
    d.exec()
