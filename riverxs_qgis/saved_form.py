"""Manage inherited fields while two immutable surfaces are selected."""

from .i18n import tr as _t
from qgis.PyQt.QtCore import QSignalBlocker
from qgis.PyQt.QtWidgets import QLineEdit, QComboBox
from qgis.core import QgsProject
from . import layers as L, workflow as w


def settings_for_pair(beds):
    if len(beds) != 2:
        raise ValueError(
            _t("保存面どうし、または測点どうしを選んでください。")
        )
    a, b = [m["area"] for _, m, _ in beds]
    left, right = [m for _, m, _ in beds]
    for key, title in [("zone", _t("時差")), ("datum", _t("高さ基準名"))]:
        if left.get(key) != right.get(key):
            raise ValueError(_t("2面の{0}が異なります。").format(title))
    if not left.get("datum", "").strip():
        raise ValueError(
            _t(
                "高さ基準名が未登録です。02で登録後、測点から共通格子を作成してください。"
            )
        )
    for key, title in [
        ("shape", _t("格子数")),
        ("origin", _t("原点")),
        ("outer", _t("外周")),
        ("holes", _t("除外域")),
        ("reference_m", _t("参照水面")),
        ("gis_crs", "CRS"),
        ("engine_version", _t("計算版")),
        ("allow_zero", _t("原点設定")),
        ("inside_only", _t("孤立判定")),
    ]:
        if a.get(key, False) != b.get(key, False):
            raise ValueError(
                _t(
                    "2面の{0}が異なります。測点から共通格子を作成してください。"
                ).format(title)
            )
    if (
        a.get("grid_first_center")
        and b.get("grid_first_center")
        and a["grid_first_center"] != b["grid_first_center"]
    ):
        raise ValueError(
            _t(
                "2面の格子位置が異なります。測点から共通格子を作成してください。"
            )
        )
    from .boundary_audit import saved_policy

    if saved_policy(a) != saved_policy(b):
        raise ValueError(_t("保存面の境界線上の判定方式が異なります。"))
    opts = [w.sf.Options(**item["settings"]) for item in (a, b)]
    for opt in opts:
        opt.validate()
    if w.replace(opts[0], epsilon=0) != w.replace(opts[1], epsilon=0):
        raise ValueError(
            _t(
                "2面の格子・補間条件が異なります。測点から共通格子を作成してください。"
            )
        )
    return opts


def _read(widget):
    if isinstance(widget, QLineEdit):
        return widget.text()
    if isinstance(widget, QComboBox):
        return widget.currentIndex()
    return widget.isChecked()


def _write(widget, value):
    with QSignalBlocker(widget):
        if isinstance(widget, QLineEdit):
            widget.setText(str(value))
        elif isinstance(widget, QComboBox):
            widget.setCurrentIndex(value)
        else:
            widget.setChecked(value)


class PairControls:
    def __init__(self, boxes, fields, boundary_buttons, hint, go):
        self.boxes = boxes
        self.fields = fields
        self.buttons = boundary_buttons
        self.hint = hint
        self.go = go
        self.saved = None
        self.links = None
        for box in boxes:
            box.currentIndexChanged.connect(self.refresh)
        self.refresh()

    def _restore(self):
        if self.saved is not None:
            for widget, (value, enabled) in self.saved.items():
                _write(widget, value)
                widget.setEnabled(enabled)
            for b in self.buttons:
                b.setEnabled(True)
            self.saved = None
        self.links = None

    def refresh(self, *_):
        self._restore()
        layers = [
            (
                QgsProject.instance().mapLayer(b.currentData())
                if b.currentData()
                else None
            )
            for b in self.boxes
        ]
        n = sum(L.role(layer) == "bed" for layer in layers)
        self.go.setEnabled(n != 1)
        if n != 2:
            self.hint.setText(
                _t(
                    "もう一方に保存面を指定してください。測点との混在はできません。"
                )
                if n
                else _t(
                    "保存面2枚を選ぶと、格子・領域を引き継いで積算閾値だけを変更できます。"
                )
            )
            return
        try:
            # Display only. Re-open and hash the actual layers and files on
            # submit.
            pair = [L.binding(layer, preview=True) for layer in layers]
            opts = settings_for_pair(pair)
            _, m, _ = pair[0]
            a, o = m["area"], opts[0]
            proof = [v.get("evidence", "") for _, v, _ in pair]
            if all(proof) and proof[0] != proof[1]:
                raise ValueError(
                    _t(
                        "確認根拠が異なります。登録した資料を確認してください。"
                    )
                )
            self.links = [
                w.sha(root / "manifest.json") for root, _, _ in pair
            ]
            values = dict(
                zone=m["zone"],
                survey=0,
                datum=m["datum"],
                evidence=proof[0] if all(proof) else "",
                zero=a.get("allow_zero", False),
                local=a.get("inside_only", False),
                normalize=a.get("edge_policy") == "ccw",
                region=0,
                exclude=0,
                interp=["TIN", "IDW"].index(o.method),
                h=o.h,
                lat=a["origin"][0],
                lon=a["origin"][1],
                edge=o.edge,
                radius=o.radius,
                power=o.power,
                k=o.k,
                isolate=o.isolate,
                shift=o.shift,
                sensitivity=False,
                hide=False,
            )
            self.saved = {
                widget: (_read(widget), widget.isEnabled())
                for widget in self.fields.values()
            }
            for key, widget in self.fields.items():
                _write(widget, values[key])
                widget.setEnabled(False)
            for b in self.buttons:
                b.setEnabled(False)
            extent = _t("指定外周") if a["outer"] else _t("自動支持")
            self.hint.setText(
                _t(
                    "保存面から継承 ｜ {0}\u3000格子 {1}"
                    " m\u3000{2}\u3000除外 {3} 件\n保存時の閾値\u3000元 {4}"
                    " m ／ 先 {5} m。今回の積算には下の閾値を使用。"
                ).format(
                    o.method,
                    format(o.h, "g"),
                    extent,
                    len(a["holes"]),
                    format(opts[0].epsilon, "g"),
                    format(opts[1].epsilon, "g"),
                )
            )
        except Exception as exc:
            self._restore()
            self.go.setEnabled(False)
            self.hint.setText(
                str(exc)
                if isinstance(exc, ValueError)
                else _t(
                    "保存面の記録を確認できません。01から再登録してください。"
                )
            )

    def validate(self, pair):
        if self.links != [
            w.sha(root / "manifest.json") for root, _, _ in pair
        ]:
            self.refresh()
            raise ValueError(
                _t("保存面の記録が変わりました。条件を再確認してください。")
            )
        return settings_for_pair(pair)
