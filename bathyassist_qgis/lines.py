from .i18n import tr as _t
import json
import uuid
from datetime import datetime, timezone
from . import overlay
from qgis.core import (
    QgsVectorLayer,
    QgsProject,
    QgsFeature,
    QgsGeometry,
    QgsPointXY,
    QgsVectorFileWriter,
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    Qgis,
)
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtCore import Qt
from .engine import core, surface
from .engine import policy


def wgs(g, layer):
    if not layer or not layer.crs().isValid() or g.isEmpty():
        raise ValueError(_t("有効な地物とCRSを確認してください。"))
    geom = QgsGeometry(g)
    geom.transform(
        QgsCoordinateTransform(
            layer.crs(),
            QgsCoordinateReferenceSystem("EPSG:4326"),
            QgsProject.instance(),
        )
    )
    return geom


def region(layer):
    if not layer or layer.geometryType() != Qgis.GeometryType.Polygon:
        raise ValueError(_t("ポリゴンレイヤを指定してください。"))
    if layer.selectedFeatureCount() != 1:
        raise ValueError(
            _t(
                "現在の選択は{0}件です。地図で対象ポリゴンを1件だけ選択し、"
                "再試行してください。"
            ).format(layer.selectedFeatureCount())
        )
    from .layers import checked

    checked(layer)
    g = wgs(layer.selectedFeatures()[0].geometry(), layer)
    if not g.isGeosValid():
        raise ValueError(_t("ポリゴンが不正です。"))
    parts = g.asMultiPolygon() if g.isMultipart() else [g.asPolygon()]
    if len(parts) != 1:
        raise ValueError(_t("単一の外周を選択してください。"))
    return [[[p.y(), p.x()] for p in ring[:-1]] for ring in parts[0]]


def candidate_layer():
    map_layer = QgsVectorLayer(
        "LineString?crs=EPSG:4326&field=uid:string(64)&"
        "field=source:string(80)&field=details:string(1000000)&"
        "field=confirmed:string(48)",
        _t("BathyAssist 候補（未確認）"),
        "memory",
    )
    map_layer.renderer().symbol().setColor(QColor("#f78115"))
    map_layer.renderer().symbol().setWidth(0.85)
    map_layer.renderer().symbol().symbolLayer(0).setPenStyle(
        Qt.PenStyle.DashLine
    )
    map_layer.setCustomProperty("bathyassist/state", "candidate")
    return map_layer


@policy.scoped
def detect(path, radius=0, date=None):
    from .engine.correction19 import parse_timezone
    zone = date.get("zone", "+09:00") if isinstance(date, dict) else "+09:00"
    s = core.load_survey(path, tz=parse_timezone(zone)[0])
    s.allow_zero = policy.zero.get()
    origin = core.default_origin(s)
    if isinstance(date, dict):
        s.time_row = date
        s.date = date["date"]
    elif date:
        s.date = date
    sections, report = core.detect_sections(
        s, origin, core.Settings(cluster_radius_m=radius)
    )
    return s, origin, sections, report


def display(bundle):
    s, origin, sections, report = bundle
    points = QgsVectorLayer(
        "Point?crs=EPSG:4326&field=row:integer", _t("測点"), "memory"
    )
    points.setCustomProperty("bathyassist/points_sha", s.sha256)
    track = QgsVectorLayer(
        "LineString?crs=EPSG:4326",
        _t("記録順の軌跡（移動を含む）"),
        "memory",
    )
    pts = []
    run = []
    segments = []
    for i, ok in enumerate(core.coordinate_mask(s)):
        boundary = (s.track_segments is not None and i > 0
                    and s.track_segments[i] != s.track_segments[i - 1])
        if not ok or boundary:
            if len(run) > 1:
                segments.append(run)
            run = []
            if not ok:
                continue
        p = QgsPointXY(s.data[i, 1], s.data[i, 0])
        run.append(p)
        f = QgsFeature(points.fields())
        f.setAttributes([int(s.rows[i])])
        f.setGeometry(QgsGeometry.fromPointXY(p))
        pts.append(f)
    if len(run) > 1:
        segments.append(run)
    points.dataProvider().addFeatures(pts)
    for segment in segments:
        f = QgsFeature()
        f.setGeometry(QgsGeometry.fromPolylineXY(segment))
        track.dataProvider().addFeature(f)
    map_layer = candidate_layer()
    for section in sections:
        ab = surface.geographic(
            core.np.array([section.a, section.b]), origin
        )
        info = dict(
            section.diagnostics,
            candidate_uuid=uuid.uuid4().hex,
            origin_lat_lon=origin,
            original_a_en=section.a,
            original_b_en=section.b,
            original_length_m=section.length,
            date=s.date,
            engine="0.2.9-beta",
        )
        f = QgsFeature(map_layer.fields())
        f.setAttributes([
            section.id,
            s.sha256,
            json.dumps(
                info, ensure_ascii=False, default=lambda x: x.item()
            ),
            "",
        ])
        f.setGeometry(
            QgsGeometry.fromPolylineXY(
                [QgsPointXY(lon, lat) for lat, lon in ab]
            )
        )
        if not map_layer.dataProvider().addFeature(f):
            raise ValueError(
                _t("測線の登録失敗。属性長と座標を確認してください。")
            )
    import hashlib

    decorate(
        map_layer,
        QColor.fromHsv(
            int(hashlib.sha256(str(s.date).encode()).hexdigest()[:6], 16)
            % 360,
            215,
            183,
        ),
    )
    for item, kind in [
        (points, "candidate_points"),
        (track, "track"),
        (map_layer, "original"),
    ]:
        item.setCustomProperty("bathyassist/kind", kind)
    initial = [
        dict(
            uid=f["uid"],
            source=f["source"],
            details=f["details"],
            xy=[[p.x(), p.y()] for p in f.geometry().asPolyline()],
        )
        for f in map_layer.getFeatures()
    ]
    map_layer.setCustomProperty(
        "bathyassist/initial", json.dumps(initial, ensure_ascii=False)
    )
    from . import survey_time as st

    for item in (track, points, map_layer):
        suffix = " " + item.name() + " " + s.sha256[:5]
        item.setName(str(s.date) + suffix)
        if hasattr(s, "time_row"):
            st.remember(item, [s.time_row], suffix)
    points.renderer().symbol().setSize(1.3)
    track.renderer().symbol().setColor(QColor("#359aaf"))
    for layer in (track, points, map_layer):
        layer.updateExtents()
        overlay.add(layer)
    st.refresh()
    map_layer.startEditing()
    return map_layer


def reverse(layer):
    if (
        not layer
        or layer.customProperty("bathyassist/state") != "candidate"
        or not layer.isEditable()
        or not layer.selectedFeatureCount()
    ):
        raise ValueError(_t("編集中の候補線を選択してください。"))
    layer.beginEditCommand(_t("A/B反転"))
    try:
        for f in layer.selectedFeatures():
            if not layer.changeGeometry(
                f.id(),
                QgsGeometry.fromPolylineXY(f.geometry().asPolyline()[::-1]),
            ):
                raise ValueError(_t("反転できません。"))
        layer.endEditCommand()
    except Exception:
        layer.destroyEditCommand()
        raise


def confirmed(layer):
    if (
        not layer
        or layer.geometryType() != Qgis.GeometryType.Line
        or layer.isEditable()
    ):
        raise ValueError(_t("保存済みの確定線を選択してください。"))
    from .layers import checked

    checked(layer)
    result = []
    for f in layer.getFeatures():
        pts = wgs(f.geometry(), layer).asPolyline()
        if len(pts) != 2 or not f["confirmed"] or not f["uid"]:
            raise ValueError(_t("未確定または端点が不正です。"))
        if str(f["uid"]).lstrip().startswith(("=", "+", "-", "@")):
            raise ValueError(_t("無効なIDです。"))
        result.append((str(f["uid"]), [[p.y(), p.x()] for p in pts]))
    if not result or len(set(i for i, _ in result)) != len(result):
        raise ValueError(_t("測線IDの重複・空レイヤを確認してください。"))
    return result


def rename_copy(layer):
    if not layer or layer.customProperty("bathyassist/kind") != "fixed":
        raise ValueError(_t("確定測線レイヤを選択してください。"))
    confirmed(layer)
    copy = candidate_layer()
    for src in layer.getFeatures():
        f = QgsFeature(copy.fields())
        f.setGeometry(wgs(src.geometry(), layer))
        for key in ("uid", "source", "details"):
            f[key] = src[key]
        if not copy.dataProvider().addFeature(f):
            raise ValueError(_t("測線を複製できません。"))
    copy.selectAll()
    return copy


def naming(parent, layer):
    from qgis.PyQt.QtWidgets import (
        QDialog,
        QVBoxLayout,
        QTableWidget,
        QTableWidgetItem,
        QDialogButtonBox,
        QLabel,
        QLineEdit,
        QPushButton,
    )
    import re

    if not layer or layer.customProperty("bathyassist/state") != "candidate":
        raise ValueError(_t("候補レイヤを選択してください。"))
    rows = sorted(
        layer.selectedFeatures(), key=lambda f: (f.id() < 0, abs(f.id()))
    )
    if not rows:
        raise ValueError(_t("確定する候補を選択してください。"))
    d = QDialog(parent)
    d.setWindowTitle(_t("測線の名称と確定"))
    layout = QVBoxLayout(d)
    layout.addWidget(
        QLabel(
            _t(
                "位置・向きと移動軌跡の混入を確認し、測線名を入力してください。"
            )
        )
    )
    table = QTableWidget(len(rows), 2, d)
    table.setHorizontalHeaderLabels([_t("候補・地物番号"), _t("測線名")])
    table.horizontalHeader().setStretchLastSection(True)
    table.setColumnWidth(0, 240)
    layout.addWidget(table)
    fields = []
    used = set()
    for fixed in QgsProject.instance().mapLayers().values():
        if (
            isinstance(fixed, QgsVectorLayer)
            and fixed.customProperty("bathyassist/kind") == "fixed"
            and fixed.isValid()
            and "uid" in fixed.fields().names()
        ):
            used.update(
                str(f["uid"]).casefold() for f in fixed.getFeatures()
            )
    labels = [str(f["uid"] or "").strip() for f in rows]
    used.update(x.casefold() for x in labels)
    n = 1
    for i, (f, name) in enumerate(zip(rows, labels)):
        item = QTableWidgetItem(f"{f.id()} ｜ {name or _t('手動')}")
        item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
        table.setItem(i, 0, item)
        if not name or re.fullmatch("[a-fA-F0-9]{32}", name):
            while f"xs{n:03}" in used:
                n += 1
            name = f"XS{n:03}"
            used.add(name.casefold())
        edit = QLineEdit(name)
        fields.append(edit)
        table.setCellWidget(i, 1, edit)
    number = QPushButton(_t("上から XS001、XS002… に振り直す"))
    number.clicked.connect(
        lambda: [
            edit.setText(f"XS{i:03}") for i, edit in enumerate(fields, 1)
        ]
    )
    layout.addWidget(number)
    error = QLabel()
    layout.addWidget(error)
    b = QDialogButtonBox(
        QDialogButtonBox.StandardButton.Ok
        | QDialogButtonBox.StandardButton.Cancel
    )
    b.button(QDialogButtonBox.StandardButton.Ok).setText(
        _t("名称を決めて保存先へ")
    )
    layout.addWidget(b)
    names = {}

    def accept():
        import unicodedata

        seen = set()
        for i, (f, edit) in enumerate(zip(rows, fields)):
            name = unicodedata.normalize("NFKC", edit.text().strip())
            if (
                not name
                or len(name) > 64
                or name.startswith(("=", "+", "-", "@"))
                or any(ord(c) < 32 for c in name)
            ):
                error.setText(
                    _t(
                        "{0}行目の名称は1～64文字。先頭の = + - @ は使用できません。"
                    ).format(i + 1)
                )
            elif name.casefold() in seen:
                error.setText(
                    _t("{0}行目の名称が重複しています。").format(i + 1)
                )
            else:
                seen.add(name.casefold())
                names[f.id()] = name
                continue
            table.setCurrentCell(i, 1)
            edit.setFocus()
            return
        d.accept()

    b.accepted.connect(accept)
    b.rejected.connect(d.reject)
    d.resize(565, 280)
    return names if d.exec() else None


def freeze(layer, folder, names=None):
    if not layer or layer.customProperty("bathyassist/state") != "candidate":
        raise ValueError(_t("候補レイヤを選択してください。"))
    dest = folder / ("sections_" + uuid.uuid4().hex[:12] + ".gpkg")
    copy = candidate_layer()
    seen = set()
    if not layer.selectedFeatureCount():
        raise ValueError(_t("確定する候補を明示的に選択してください。"))
    selected = layer.selectedFeatures()
    if names is not None and set(names) != {f.id() for f in selected}:
        raise ValueError(_t("選択が変更されました。"))
    for f in selected:
        pts = wgs(f.geometry(), layer).asPolyline()
        if len(pts) != 2 or pts[0] == pts[1]:
            raise ValueError(_t("各測線は異なる2端点で指定してください。"))
        uid = (
            names[f.id()]
            if names is not None
            else str(f["uid"] or uuid.uuid4().hex)
        )
        if (
            len(uid) > 64
            or not uid.strip()
            or uid.lstrip().startswith(("=", "+", "-", "@"))
        ):
            raise ValueError(_t("測線IDの先頭記号を変更してください。"))
        if uid in seen:
            raise ValueError(_t("測線ID重複"))
        if not f["source"]:
            f["source"] = "manual"
        info = json.loads(f["details"] or "{}")
        ll = [[p.y(), p.x()] for p in pts]
        ab = core.to_xy(ll, info.get("origin_lat_lon", ll[0]))
        if names is not None:
            info["display_name"] = uid
            if f["uid"]:
                info.setdefault("original_uid", str(f["uid"]))
        info.setdefault(
            "section_uuid", info.get("candidate_uuid") or uuid.uuid4().hex
        )
        if not 0.001 <= float(core.np.linalg.norm(ab[1] - ab[0])):
            raise ValueError(_t("確定線が極端に短いか不正です。"))
        if "revision" in info:
            info["parent_revision"] = info["revision"]
        info.update(
            revision=uuid.uuid4().hex,
            confirmed_ab_lat_lon=ll,
            confirmed_length_m=float(core.np.linalg.norm(ab[1] - ab[0])),
        )
        f["details"] = json.dumps(info, ensure_ascii=False)
        seen.add(uid)
        f["uid"] = uid
        f["confirmed"] = datetime.now(timezone.utc).isoformat()
        f.setGeometry(QgsGeometry.fromPolylineXY(pts))
        if not copy.dataProvider().addFeature(f):
            raise ValueError(_t("確定線を登録できません。"))
    if not seen:
        raise ValueError(_t("測線がありません。"))
    opts = QgsVectorFileWriter.SaveVectorOptions()
    opts.driverName = "GPKG"
    opts.layerName = "sections"
    opts.actionOnExistingFile = (
        QgsVectorFileWriter.ActionOnExistingFile.CreateOrOverwriteFile
    )
    if dest.exists() or dest.is_symlink():
        raise ValueError(_t("保存先衝突"))
    err = QgsVectorFileWriter.writeAsVectorFormatV3(
        copy, str(dest), QgsProject.instance().transformContext(), opts
    )
    if err[0]:
        raise IOError(str(err))
    saved = QgsVectorLayer(str(dest), _t("BathyAssist 確定測線"), "ogr")
    confirmed(saved)
    saved.setReadOnly(True)
    saved.renderer().symbol().setColor(QColor("#115ea4"))
    saved.renderer().symbol().setWidth(0.9)
    saved.setCustomProperty("bathyassist/kind", "fixed")
    saved.setName(_t("確定測線 ｜ ") + dest.stem)
    decorate(saved, "#115ea4")
    overlay.add(saved)
    return saved


def import_candidates(layer):
    if not layer or layer.geometryType() != Qgis.GeometryType.Line:
        raise ValueError(_t("直線レイヤを選択してください。"))
    result = candidate_layer()
    for feature in layer.getFeatures():
        g = wgs(feature.geometry(), layer)
        if g.isMultipart():
            parts = g.asMultiPolyline()
            if len(parts) != 1:
                raise ValueError(_t("単一の直線が必要です。"))
            g = QgsGeometry.fromPolylineXY(parts[0])
        if len(g.asPolyline()) != 2:
            raise ValueError(_t("直線は2端点で指定してください。"))
        f = QgsFeature(result.fields())
        f.setGeometry(g)
        uid = (
            feature["uid"]
            if "uid" in feature.fields().names()
            else "S" + str(feature.id())
        )
        source = "import"
        details = "{}"
        if (
            all(
                k in feature.fields().names()
                for k in ("source", "details", "confirmed")
            )
            and feature["confirmed"]
        ):
            info = json.loads(feature["details"] or "{}")
            info["parent_confirmed_utc"] = str(feature["confirmed"])
            details = json.dumps(info, ensure_ascii=False)
            source = str(feature["source"])
        f.setAttributes([str(uid), source, details, ""])
        result.dataProvider().addFeature(f)
    result.updateExtents()
    overlay.add(result)
    result.startEditing()
    return result


def save_draft(layer, folder):
    (
        "Save current and original endpoints, without marking any line "
        "confirmed."
    )
    if not layer or layer.customProperty("bathyassist/state") != "candidate":
        raise ValueError(_t("未確定候補を選択してください。"))
    records = []
    for f in layer.getFeatures():
        pts = wgs(f.geometry(), layer).asPolyline()
        if len(pts) != 2:
            raise ValueError(_t("2端点で保存してください。"))
        records.append(
            dict(
                uid=str(f["uid"] or uuid.uuid4().hex[:10]),
                source=str(f["source"] or "manual"),
                details=str(f["details"] or "{}"),
                xy=[[p.x(), p.y()] for p in pts],
            )
        )
    if not records:
        raise ValueError(_t("候補なし"))
    out = folder / ("candidates_" + uuid.uuid4().hex[:10] + ".json")
    with out.open("x", encoding="utf8") as fp:
        json.dump(
            dict(
                crs="EPSG:4326",
                confirmed=False,
                lines=records,
                initial=layer.customProperty("bathyassist/initial", ""),
            ),
            fp,
            ensure_ascii=False,
        )
    return out


def load_draft(path=None, initial=None):
    if path:
        obj = json.loads(path.read_text("utf8"))
        if obj["crs"] != "EPSG:4326" or obj["confirmed"] is not False:
            raise ValueError(_t("候補ファイルが不正です。"))
        records = obj["lines"]
        initial = obj["initial"]
    else:
        records = json.loads(initial)
    result = candidate_layer()
    for row in records:
        xy = row["xy"]
        if len(xy) != 2 or not all(
            -180 <= x <= 180 and -90 <= y <= 90 for x, y in xy
        ):
            raise ValueError(_t("候補座標が不正です。"))
        f = QgsFeature(result.fields())
        f.setAttributes([row["uid"], row["source"], row["details"], ""])
        f.setGeometry(
            QgsGeometry.fromPolylineXY([QgsPointXY(x, y) for x, y in xy])
        )
        if not result.dataProvider().addFeature(f):
            raise ValueError(_t("候補の追加に失敗"))
    result.setCustomProperty("bathyassist/initial", initial)
    result.updateExtents()
    overlay.add(result)
    result.startEditing()
    return result


def decorate(layer, color):
    from qgis.core import (
        QgsPalLayerSettings,
        QgsVectorLayerSimpleLabeling,
        QgsTextFormat,
    )

    layer.renderer().symbol().setColor(QColor(color))
    s = QgsPalLayerSettings()
    s.fieldName = "uid"
    s.placement = Qgis.LabelPlacement.Line
    from .fonts import label_font
    fmt = QgsTextFormat()
    fmt.setFont(label_font(10))
    fmt.setColor(QColor(color))
    fmt.setSize(10)
    buf = fmt.buffer()
    buf.setEnabled(True)
    buf.setSize(0.8)
    fmt.setBuffer(buf)
    s.setFormat(fmt)
    layer.setLabeling(QgsVectorLayerSimpleLabeling(s))
    layer.setLabelsEnabled(True)
    layer.triggerRepaint()
