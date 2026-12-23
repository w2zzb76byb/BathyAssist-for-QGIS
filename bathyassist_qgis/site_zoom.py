"""Zoom or create an independent single-site survey."""

import csv
import shutil
import tempfile
from pathlib import Path
from qgis.core import QgsProject
from qgis.PyQt.QtWidgets import QFileDialog
import math
from qgis.core import QgsRectangle, QgsFeatureRequest
from qgis.PyQt.QtWidgets import QInputDialog
from .i18n import bi


def groups(layer):
    extent = layer.extent()
    if max(extent.width(), extent.height()) * 112000 < 500:
        return []
    req = QgsFeatureRequest()
    req.setSubsetOfAttributes(["time_local"], layer.fields())
    points = []
    for f in layer.getFeatures(req):
        geom = f.geometry()
        if geom.isEmpty():
            continue
        p = geom.asPoint()
        points.append((p.x(), p.y(), str(f["time_local"])))
    if len(points) < 2:
        return []
    scale = 111320 * math.cos(math.radians(extent.center().y()))
    # Split only across empty longitude or latitude strips wider than 500 m.
    parts = [points]
    for axis, factor in enumerate((scale, 111320)):
        out = []
        for part in parts:
            part.sort(key=lambda p: p[axis])
            start = 0
            for i in range(1, len(part)):
                if (part[i][axis] - part[i - 1][axis]) * factor > 500:
                    out.append(part[start:i])
                    start = i
            out.append(part[start:])
        parts = out
    if len(parts) < 2:
        return []
    result = []
    for part in parts:
        x, y, t = zip(*part)
        result.append(
            (
                min(t),
                max(t),
                len(t),
                QgsRectangle(min(x), min(y), max(x), max(y)),
            )
        )
    return sorted(result, key=lambda r: r[0])


PARENT = "bathyassist/siteParent"
CHILD = "bathyassist/siteChild"


def _select(path, m, site, folder, cancel):
    from . import workflow as w

    parent = w.validate(folder)
    box, count = site
    zone = m["zone"]
    allow = m.get("allow_zero", False)
    digest = m["info"]["sha256"]
    error = bi(
        "元の測点と地点が一致しません。", "Site and source do not match."
    )
    with tempfile.TemporaryDirectory(dir=parent) as tmp:
        snapshot = Path(tmp) / "all.csv"
        shutil.copyfile(path, snapshot)
        if w.sha(snapshot) != digest:
            raise ValueError(error)
        with w.policy.scope(allow):
            rows = w.c._read_raw_csv(snapshot, 0, w.c.parse_timezone(zone)[0])[
                1
            ]
            west, south, east, north = box
            keep = {
                n
                for n, y, x, *_ in rows
                if w.c._is_valid_xy(y, x)
                and west <= x <= east
                and south <= y <= north
            }
        if cancel() or not keep or len(keep) != count:
            raise ValueError(error)
        selected = Path(tmp) / "site.csv"
        with (
            snapshot.open(encoding="utf-8-sig", newline="") as src,
            selected.open("w", encoding="utf8", newline="") as dst,
        ):
            writer = csv.writer(dst)
            for n, line in enumerate(csv.reader(src), 1):
                if n % 1024 == 0 and cancel():
                    raise ValueError(bi("中断", "Cancelled"))
                # Keep the original CSV row numbers, including header rows.
                writer.writerow(line if n in keep or n < rows[0][0] else [])
        root, meta = w.ingest(
            tmp,
            selected,
            "raw",
            zone,
            cancel,
            method=m["method"],
            allow_zero=allow,
            inside_only=m.get("inside_only", False),
        )
        info = meta["info"]
        if info["total"] != count or info["gps"] != count:
            raise ValueError(error)
        meta["site_subset"] = dict(
            parent_run=m["run_id"],
            parent_sha256=digest,
            bounds=box,
            total=m["info"]["total"],
            gps=m["info"]["gps"],
        )
        manifest = root / "manifest.json"
        w.a.save(manifest, meta)
        (root / "manifest.sha256").write_text(w.sha(manifest), "ascii")
        dest = parent / root.name
        if (
            dest.exists()
            or dest.is_symlink()
            or cancel()
            or w.sha(path) != digest
        ):
            raise ValueError(error)
        root.rename(dest)
        return dest, meta


def _node(layer):
    return QgsProject.instance().layerTreeRoot().findLayer(layer.id())


def _linked(layer, key):
    return QgsProject.instance().mapLayer(layer.customProperty(key, ""))


def paused(layer):
    child = _linked(layer, CHILD)
    return bool(child and child.customProperty(PARENT, "") == layer.id())


def _restore(plugin, layer):
    from . import layers

    child = _linked(layer, CHILD) if paused(layer) else layer
    parent = _linked(child, PARENT)
    if not parent:
        raise ValueError(
            bi(
                "01で全地点の元の解析フォルダを再登録してください。",
                "Reload the original all-sites folder under 01.",
            )
        )
    record = layers.original(child)[1]["site_subset"]
    source = layers.original(parent)[1]
    if (
        parent.customProperty(CHILD, "") != child.id()
        or source["run_id"] != record["parent_run"]
        or source["info"]["sha256"] != record["parent_sha256"]
        or not _node(parent)
        or not _node(child)
    ):
        raise ValueError(
            bi("地点のリンクを確認してください。", "Check site links.")
        )
    options = [
        bi("このまま拡大", "Zoom only"),
        bi(
            "全地点を復元（地点版の表示を閉じる・ファイルは保持）",
            "Restore all sites and close site layer, keeping files",
        ),
    ]
    name, ok = QInputDialog.getItem(
        plugin.iface.mainWindow(),
        "BathyAssist",
        bi("使用中 / 全地点の座標数", "Active / all positions")
        + f"   {child.featureCount():,} / {record['gps']:,}",
        options,
        0,
        False,
    )
    if not ok:
        return
    if name == options[1]:
        parent.removeCustomProperty(CHILD)
        _node(parent).setItemVisibilityChecked(True)
        plugin.iface.setActiveLayer(parent)
        QgsProject.instance().removeMapLayer(child.id())
    else:
        plugin.iface.setActiveLayer(child)
    plugin.iface.zoomToActiveLayer()


def _activate(plugin, layer, site):
    from . import layers

    path, m = layers.original(layer)
    identity = layer.id()
    folder = QFileDialog.getExistingDirectory(
        plugin.iface.mainWindow(),
        bi("選択地点の別版を保存", "Save separate site copy"),
        plugin.directory or str(path.parent.parent),
    )
    if not folder:
        return
    box = site[3]
    bounds = [box.xMinimum(), box.yMinimum(), box.xMaximum(), box.yMaximum()]
    selection = (bounds, site[2])

    def done(result):
        original = QgsProject.instance().mapLayer(identity)
        if not original or not _node(original) or paused(original):
            return
        if layers.original(original)[1]["run_id"] != m["run_id"]:
            return
        child = layers.input_layer(*result)
        child.setCustomProperty(PARENT, identity)
        original.setCustomProperty(CHILD, child.id())
        _node(original).setItemVisibilityChecked(False)
        plugin.iface.setActiveLayer(child)
        plugin.iface.zoomToActiveLayer()

    plugin.start(
        lambda task: _select(path, m, selection, folder, task.isCanceled),
        done,
    )


def zoom(plugin, layer):
    iface = plugin.iface
    if paused(layer) or layer.customProperty(PARENT, ""):
        return _restore(plugin, layer)
    sites = groups(layer)
    if sites:
        names = [bi("全測点", "All locations")]
        for i, (a, b, n, box) in enumerate(sites, 1):
            end = b[11:19] if a[:10] == b[:10] else b[:19]
            names.append(
                bi("拡大のみ ", "Zoom only ")
                + f"{i}   {a[:19]} – {end}    ({n:,})"
            )
        total = sum(r[2] for r in sites)
        names.extend(
            bi("この地点のみ有効 ", "Use only site ")
            + f"{i}   {a[:19]}   "
            + bi("有効 / 無効 ", "On / off ")
            + f"{n:,} / {total - n:,}"
            for i, (a, _, n, _) in enumerate(sites, 1)
        )
        name, ok = QInputDialog.getItem(
            iface.mainWindow(),
            bi("測点範囲にズーム", "Zoom to soundings"),
            bi(
                "拡大のみ、または地点限定。限定時は位置のある選択地点だけを別保存。"
                "元レイヤを隠し、01の同じ操作で復元できます。",
                "Zoom only or save selected positions separately. "
                "Restore the hidden original here under 01.",
            ),
            names,
            0,
            False,
        )
        if not ok:
            return
        if names.index(name) > len(sites):
            return _activate(
                plugin, layer, sites[names.index(name) - len(sites) - 1]
            )
        if name != names[0]:
            rect = sites[names.index(name) - 1][3]
            rect.grow(max(0.00003, max(rect.width(), rect.height()) * 0.06))
            canvas = iface.mapCanvas()
            canvas.setExtent(
                canvas.mapSettings().layerExtentToOutputExtent(layer, rect)
            )
            canvas.refresh()
            return
    iface.zoomToActiveLayer()
