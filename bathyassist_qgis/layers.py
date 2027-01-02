"""QGIS main-thread adapters for immutable datasets."""

from . import survey_time as st
from .i18n import tr as _t
import csv
import tempfile
from pathlib import Path
from qgis.core import (
    Qgis,
    QgsProject,
    QgsVectorLayer,
    QgsCoordinateTransform,
    QgsCoordinateReferenceSystem,
    QgsGeometry,
    QgsPointXY,
    QgsMarkerSymbol,
    QgsRuleBasedRenderer,
    NULL,
)
from . import workflow as w, presentation as view, lines


def method_name(m):
    return {"line": _t("測線測量"), "area": _t("面測量")}.get(
        m.get("method"), _t("方式未確認")
    )


def datum_status(m):
    if not (m.get("datum") or "").strip():
        return _t("基準名未登録")
    if (
        not (m.get("evidence") or "").strip()
        or (m.get("datum_revision") or {}).get("state") == "name_only"
    ):
        return _t("基準名登録済・根拠未確認")
    return _t("基準確認済")


def tag(layer, m, role, index):
    for k, v in dict(role=role, run=m["run_id"], index=index).items():
        layer.setCustomProperty("bathyassist/" + k, v)
    if role in ("point", "bed", "raw"):
        date = (
            m["info"]["date"]
            if role == "raw"
            else m["surveys"][index]["date"]
        )
        layer.setCustomProperty("bathyassist/date", date)
        if role != "raw":
            layer.setCustomProperty(
                "bathyassist/datum", m.get("datum") or _t("未登録")
            )
            layer.setCustomProperty(
                "bathyassist/reference", datum_status(m)
            )
    layer.setReadOnly(True)


def role(layer):
    return layer.customProperty("bathyassist/role", "") if layer else ""


def checked(layer):
    if not isinstance(layer, QgsVectorLayer) or not layer.isValid():
        raise ValueError(
            _t("無効なレイヤです。01で元の成果を再登録してください。")
        )
    if layer.isEditable():
        raise ValueError(
            layer.name()
            + _t(
                " は編集中です。編集内容を確認し、"
                "保存または取消して編集を終了してください。"
            )
        )
    if layer.subsetString():
        raise ValueError(
            layer.name() + _t(" のフィルタを解除してください。")
        )
    if not layer.crs().isValid():
        raise ValueError(
            layer.name() + _t(" の座標参照系を元資料で確認してください。")
        )


def binding(layer, preview=False):
    checked(layer)
    p = Path(layer.source().split("|")[0])
    root = p.parent.parent
    if not (root / "manifest.json").is_file():
        raise ValueError(
            _t("manifest.json が見つかりません。01から再登録してください。")
        )
    m = w.manifest(root / "manifest.json")
    i = int(layer.customProperty("bathyassist/index"))
    if role(layer) in ("point", "bed") and not 0 <= i < len(m["surveys"]):
        raise ValueError(_t("有効な入力番号を2件指定してください。"))
    if (
        layer.crs().authid() != "EPSG:4326"
        or layer.customProperty("bathyassist/run") != m["run_id"]
    ):
        raise ValueError(_t("成果IDまたはCRSが異なります。"))
    rel = m["surveys"][i]["points"] if role(layer) == "point" else m["grid"]
    if preview:
        if (root / rel).resolve() != p.resolve():
            raise ValueError(_t("レイヤの保存元が異なります。"))
        return root, m, i
    if w.resolve(root, m, rel).resolve() != p.resolve():
        raise ValueError(_t("元レイヤと異なります。"))
    return root, m, i


def source(layer):
    root, m, i = binding(layer)
    if role(layer) not in ("point", "bed"):
        raise ValueError(_t("補正済み点または河床面を指定してください。"))
    return w.resolve(root, m, m["surveys"][i]["csv"]), (root, m, i)


def attach(root, m):
    project = QgsProject.instance()
    created = []
    groups = []
    try:
        for i, s in enumerate(m["surveys"]):
            if not s.get("points"):
                continue
            p = w.resolve(root, m, s["points"])
            map_layer = QgsVectorLayer(
                str(p),
                s["date"]
                + " "
                + method_name(m)
                + " "
                + datum_status(m)
                + _t(" 補正済み測点 ")
                + s["survey_id"][:5],
                "ogr",
            )
            if (
                not map_layer.isValid()
                or map_layer.featureCount() != s["total"]
            ):
                raise ValueError(_t("点レイヤの登録失敗"))
            tag(map_layer, m, "point", i)
            base = QgsRuleBasedRenderer.Rule(None)
            levels = [
                (
                    _t("水深無効"),
                    '"depth_valid" IS NULL OR "depth_valid" <> 1',
                    "#b94122",
                ),
                (
                    _t("水位対象外"),
                    ' "depth_valid" = 1 AND coalesce("water_coverage",\'\''
                    ") <> 'in_range' ",
                    "#8161ad",
                ),
                (
                    _t("要確認"),
                    ' "depth_valid" = 1 AND "water_coverage" = '
                    "'in_range' AND coalesce(\"review_depth_flag\",1) <> 0 ",
                    "#e49214",
                ),
                (
                    _t("通常"),
                    ' "depth_valid" = 1 AND "water_coverage" = '
                    "'in_range' AND \"review_depth_flag\" = 0 ",
                    "#067f9b",
                ),
            ]
            if s.get("xyz"):
                levels = [(_t("通常"), '"gps_valid" = 1', "#067f9b")]
            for title, expr, color in levels:
                if "categories" in s:
                    n = sum(
                        n
                        for key, n in s["categories"].items()
                        if _t(key) == title
                    )
                    if not n:
                        continue
                    title += f" ({n})"
                symbol = QgsMarkerSymbol.createSimple(
                    {"color": color, "size": "1.65", "outline_style": "no"}
                )
                rule = QgsRuleBasedRenderer.Rule(symbol)
                rule.setLabel(title)
                rule.setFilterExpression(expr)
                base.appendChild(rule)
            map_layer.setRenderer(QgsRuleBasedRenderer(base))
            group = project.layerTreeRoot().insertGroup(
                0,
                "BathyAssist / "
                + s["date"]
                + " "
                + method_name(m)
                + " "
                + s["survey_id"][:5],
            )
            st.remember(
                map_layer,
                m["surveys"],
                map_layer.name()[len(s["date"]):],
                i,
            )
            st.remember(
                group,
                m["surveys"],
                group.name()[len("BathyAssist / " + s["date"]):],
                i,
                "BathyAssist / ",
            )
            groups.append(group)
            project.addMapLayer(map_layer, False)
            created.append(map_layer)
            group.addLayer(map_layer)
        if "area" in m:
            layers, _ = view.render(
                root,
                m["area"],
                path=w.resolve(root, m, m["grid"]),
                register_only=True,
            )
            created.extend(layers)
            for j, map_layer in enumerate(layers):
                tag(map_layer, m, ["bed", "bed", "change", "support"][j], j)
                suffix = (
                    " "
                    + (method_name(m) if j < 2 else map_layer.name())
                    + " "
                    + m["run_id"][:5]
                )
                if len(layers) == 1:
                    suffix = " " + _t("河床標高 (m)") + suffix
                elif j < 2:
                    suffix = (
                        " "
                        + (_t("比較元") if j == 0 else _t("比較先"))
                        + suffix
                    )
                st.remember(
                    map_layer, m["surveys"], suffix, j if j < 2 else -1
                )
            group = (
                project.layerTreeRoot().findLayer(layers[0].id()).parent()
            )
            groups.append(group)
            if m["area"].get("minlod"):
                from .i18n import bi
                from qgis.core import QgsFillSymbol

                limit = m["area"]["minlod"]["settings"]["threshold_m"]
                extra = QgsVectorLayer(
                    str(w.resolve(root, m, m["grid"])),
                    f"minLoD  ±{limit * 1000:.6g} mm   " + m["run_id"][:5],
                    "ogr",
                )
                if (
                    not extra.isValid()
                    or extra.fields().indexOf("lod_class") < 0
                ):
                    raise ValueError(
                        bi(
                            "検出限界の格子を確認してください。",
                            "Missing minLoD fields.",
                        )
                    )
                root_rule = QgsRuleBasedRenderer.Rule(None)
                for value, label, color in (
                    (1, bi("堆積", "Deposit"), "#b14e22"),
                    (-1, bi("侵食", "Erosion"), "#285ab0"),
                    (0, bi("閾値内", "Within limit"), "#c1d1d7"),
                ):
                    symbol = QgsFillSymbol.createSimple(
                        {"color": color, "outline_style": "no"}
                    )
                    rule = QgsRuleBasedRenderer.Rule(symbol)
                    rule.setFilterExpression(f'"lod_class" = {value}')
                    rule.setLabel(label)
                    root_rule.appendChild(rule)
                extra.setRenderer(QgsRuleBasedRenderer(root_rule))
                extra.setReadOnly(True)
                tag(extra, m, "minlod", -1)
                project.addMapLayer(extra, False)
                created.append(extra)
                group.insertLayer(0, extra).setItemVisibilityChecked(False)
            storage = m["area"].get("storage", {})
            if "features" in storage:
                from .i18n import bi
                from qgis.core import QgsFillSymbol

                path = w.resolve(root, m, "area/storage/inundation.gpkg")
                name = bi("湛水範囲", "Inundation")
                extra = QgsVectorLayer(
                    str(path) + "|layername=inundation",
                    f"{name}  H = {storage['target_m']:g} m  "
                    + m["run_id"][:5], "ogr",
                )
                if (not extra.isValid()
                        or extra.featureCount() != storage["features"]):
                    raise ValueError(bi(
                        "湛水範囲を読み込めません。",
                        "Cannot load inundation polygons.",
                    ))
                symbols = QgsRuleBasedRenderer.Rule(None)
                for side, color in zip("AB", ("#097eaa", "#e3782a")):
                    if side == "B" and len(m["surveys"]) == 1:
                        break
                    symbol = QgsFillSymbol.createSimple({
                        "color": color, "outline_color": color,
                        "outline_width": "0.6",
                        "outline_style": "solid" if side == "A" else "dash",
                    })
                    symbol.setOpacity(0.48)
                    rule = QgsRuleBasedRenderer.Rule(symbol)
                    rule.setFilterExpression(f"\"survey\" = '{side}'")
                    rule.setLabel(f"{side}   {name}")
                    symbols.appendChild(rule)
                extra.setRenderer(QgsRuleBasedRenderer(symbols))
                tag(extra, m, "inundation", -1)
                project.addMapLayer(extra, False)
                created.append(extra)
                group.insertLayer(0, extra).setItemVisibilityChecked(False)
            st.remember(
                group,
                m["surveys"],
                " " + m["run_id"][:5],
                prefix="BathyAssist / ",
            )
        results = created[:]
        if m.get("merged_inputs"):
            from . import merged_layers

            merged_layers.attach(root, m, created, groups)
        st.refresh()
        from .overlay import front

        front()
        # Preserve the numerical output list used by maps and handoffs.
        return results
    except Exception:
        project.removeMapLayers([v.id() for v in created])
        for g in groups:
            project.layerTreeRoot().removeChildNode(g)
        raise


def figures(layer, kind="four", dpi=300):
    """Keep the original (folder, layout) interface for existing callers."""
    return figure_files(layer, kind, dpi)[:2]


def figure_files(layer, kind="four", dpi=300):
    """Return saved chart labels in rendering order, never from a scan."""
    labels = []
    root, m, _ = binding(layer)
    meta = dict(m["area"], survey_times=m["surveys"])
    w.validate(root, derived=True)
    w.resolve(root, m, "area/metadata.json")
    # Run directories already isolate identities. Use short readable
    # subfolders.
    caption = _t("四分割図") if kind == "four" else _t("横断図")
    stem = m["tag"] + "_" + kind + "_" + caption
    name = stem
    serial = 1
    while (root / name).exists() or (root / name).is_symlink():
        serial += 1
        name = f"{stem}_{serial:02d}"
    layout = None
    with tempfile.TemporaryDirectory(dir=root) as temp:
        out = Path(temp) / name
        out.mkdir()
        if kind == "four":
            candidates = [
                map_layer
                for map_layer in QgsProject.instance().mapLayers().values()
                if role(map_layer) in ("bed", "change", "support")
                and map_layer.customProperty("bathyassist/run")
                == m["run_id"]
            ]
            by_index = {
                int(
                    map_layer.customProperty("bathyassist/index")
                ): map_layer
                for map_layer in candidates
            }
            if set(by_index) != {0, 1, 2, 3}:
                raise ValueError(
                    _t("01 から解析フォルダを再登録してください。")
                )
            layers = [by_index[i] for i in range(4)]
            if any(binding(map_layer)[0] != root for map_layer in layers):
                raise ValueError(_t("異なる解析結果が混在しています。"))
            if layers[0].customProperty("bathyassist/style05"):
                from . import display_grid as dg

                rasters, display, stacks = dg.apply(
                    root, m, layers, dg.settings(layers[0])
                )
                _, layout = view.render(
                    root,
                    dict(display, survey_times=m["surveys"]),
                    existing=rasters,
                    output=out,
                    dpi=dpi,
                    stacks=stacks,
                )
            else:
                originals = [
                    (map_layer.renderer().clone(), map_layer.opacity())
                    for map_layer in layers
                ]
                try:
                    # Lock original numerical colour ranges in the layout,
                    # preserve custom map styles.
                    for j, map_layer in enumerate(layers):
                        limit = meta["limit"] or 0
                        tmp_layer = view.styled(
                            root / m["grid"],
                            ["before_m", "after_m", "delta_m", "support"][
                                j
                            ],
                            "temp",
                            meta["range"] if j < 2 else [-limit, limit],
                            [view.BED, view.BED, view.CHANGE, view.SUPPORT][
                                j
                            ],
                        )
                        renderer = tmp_layer.renderer().clone()
                        map_layer.setRenderer(renderer)
                        from .spatial_ui import visibility

                        visibility(
                            [map_layer],
                            map_layer.customProperty(
                                "bathyassist/grid", False
                            ),
                            False,
                        )
                    _, layout = view.render(
                        root,
                        meta,
                        path=root / m["grid"],
                        existing=layers,
                        output=out,
                        dpi=dpi,
                    )
                finally:
                    for map_layer, (r, alpha) in zip(layers, originals):
                        map_layer.setRenderer(r)
                        map_layer.setOpacity(alpha)
        else:
            if "sections" not in m:
                raise ValueError(
                    _t("05 の断面解析結果を指定してください。")
                )
            labels = view.profile_charts(
                out, meta, w.resolve(root, m, m["sections"])
            )
        for f in list(out.iterdir()):
            # Keep the run tag and provide a readable, localised name
            # outside the run.
            base = (
                name
                if kind == "four"
                else name + "_" + f.stem.removeprefix("profile_")
            )
            f.rename(out / (base + f.suffix))
        if (root / name).exists() or (root / name).is_symlink():
            raise ValueError(
                _t("保存先名が重複しました。再実行してください。")
            )
        out.rename(root / name)
    return (
        root / name,
        layout,
        [
            (f"{i:03}   {uid}", f"{name}_{i:03}")
            for i, uid in enumerate(labels, 1)
        ],
    )


def polygon(layer, exclude):
    if not layer:
        if exclude:
            checked(exclude)
            rings = lines.region(exclude)
            if len(rings) != 1:
                raise ValueError(
                    _t("除外領域は穴なし1件を選択してください。")
                )
            return [[], rings[0]]
        return None
    checked(layer)
    rings = lines.region(layer)
    if exclude:
        checked(exclude)
        other = lines.region(exclude)
        if len(other) != 1:
            raise ValueError(_t("除外ポリゴン内の穴には未対応です。"))
        rings += other
    g = QgsGeometry.fromPolygonXY(
        [[QgsPointXY(x, y) for y, x in r + [r[0]]] for r in rings]
    )
    if not g.isGeosValid():
        raise ValueError(
            _t("外周と除外領域の交差・重複を確認してください。")
        )
    return rings


def snapshot(layer, path, mapping):
    checked(layer)
    if layer.geometryType() != Qgis.GeometryType.Point or not all(
        mapping.get(k) for k in w.REQUIRED[2:]
    ):
        raise ValueError(
            _t("点レイヤと品質・標高・参照・行IDの割当が必要です。")
        )
    tr = QgsCoordinateTransform(
        layer.crs(),
        QgsCoordinateReferenceSystem("EPSG:4326"),
        QgsProject.instance(),
    )
    with path.open("x", encoding="utf-8-sig", newline="") as f:
        cols = ["latitude", "longitude", *mapping]
        writer = csv.DictWriter(f, fieldnames=cols)
        writer.writeheader()
        for feat in layer.getFeatures():
            row = {
                k: "" if feat[v] == NULL else str(feat[v])
                for k, v in mapping.items()
            }
            if row["gps_valid"] == "1":
                geom = feat.geometry()
                if geom.isEmpty() or geom.isMultipart():
                    raise ValueError(_t("単一の有効点が必要です。"))
                pt = tr.transform(geom.asPoint())
                if not w.c._is_valid_xy(pt.y(), pt.x()):
                    raise ValueError(_t("緯度経度を確認してください。"))
                row.update(latitude=pt.y(), longitude=pt.x())
            writer.writerow(row)
    return path


def original(layer, *, parts=False):
    if layer and layer.customProperty("bathyassist/merged", ""):
        from . import merged_layers

        if role(layer) == "raw" and not parts:
            return merged_layers.raw_source(layer)
        return merged_layers.original(layer)
    if (
        not isinstance(layer, QgsVectorLayer)
        or not layer.isValid()
        or layer.isEditable()
        or layer.subsetString()
    ):
        raise ValueError(
            _t("取込レイヤのリンク・編集・フィルタを確認してください。")
        )
    p = Path(layer.source().split("|")[0])
    root = p.parent
    m = w.manifest(root / "manifest.json")
    if (
        role(layer) != m["role"]
        or layer.customProperty("bathyassist/run") != m["run_id"]
        or w.resolve(root, m, m["view"]) != p
    ):
        raise ValueError(_t("元データとの対応が切れています。"))
    if role(layer) == "raw" and layer.crs().authid() != "EPSG:4326":
        raise ValueError(_t("測点CRSが変更されました。"))
    return w.resolve(root, m, m["source"]), m


def input_layer(root, m):
    gp = w.resolve(root, m, m["view"])
    raw = m["role"] == "raw"
    map_layer = QgsVectorLayer(
        str(gp),
        m["info"]["date"]
        + (
            " " + method_name(m) + _t(" 生測深点")
            if raw
            else _t(" 水位観測")
        )
        + " "
        + m["run_id"][:5],
        "ogr",
    )
    if not map_layer.isValid():
        raise ValueError(
            _t("GISレイヤを読み込めません。保存先 ") + str(root)
        )
    if raw and m.get("site_subset"):
        from .i18n import bi

        map_layer.setName(
            map_layer.name() + bi(" 【地点限定】", " [Single site]")
        )
    tag(map_layer, m, m["role"], 0)
    st.remember(
        map_layer, [m["info"]], map_layer.name()[len(m["info"]["date"]):]
    )
    QgsProject.instance().addMapLayer(map_layer)
    st.refresh()
    return map_layer
