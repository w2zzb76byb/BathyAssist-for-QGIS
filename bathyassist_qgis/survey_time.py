"""Survey chronology and presentation. Never use labels as dataset keys."""

import json
from datetime import date, datetime

from .i18n import tr as _t


def _display_period(row):
    """Validate both local endpoints against the stored survey date span."""
    try:
        start, end = map(datetime.fromisoformat, row["local"])
        expected = start.date().isoformat()
        if start.date() != end.date():
            expected += "~" + end.date().isoformat()
        if (
            row.get("missing_time", 0)
            or start.tzinfo is None
            or start.utcoffset() != end.utcoffset()
            or expected != row["date"]
            or start > end
        ):
            return None
        return start, end
    except (KeyError, ValueError, TypeError, OverflowError):
        return None


def window(row):
    """Keep comparison eligibility restricted to single-day surveys."""
    period = _display_period(row)
    if period and period[0].date() == period[1].date():
        return period
    return None


def ordered(a, b):
    try:
        first, last = (date.fromisoformat(row["date"]) for row in (a, b))
    except (KeyError, ValueError, TypeError):
        return False
    if first != last:
        return first < last
    left, right = window(a), window(b)
    return bool(
        left
        and right
        and left[1].utcoffset() == right[0].utcoffset()
        and left[1] < right[0]
    )


def enabled(kind):
    from qgis.core import QgsSettings

    return QgsSettings().value("BathyAssist/times/" + kind, False, type=bool)


def labels(rows, kind="figure", force=False):
    show = (
        force or len({r["date"] for r in rows}) < len(rows) or enabled(kind)
    )
    if not show:
        return [r["date"] for r in rows]
    periods = [_display_period(r) for r in rows]
    fmt = "%H:%M"
    for period in periods:
        if period and any(t.second or t.microsecond for t in period):
            fmt = "%H:%M:%S"
    result = []
    subsecond = any(t.microsecond for pair in periods if pair for t in pair)
    for row, period in zip(rows, periods):
        if period:
            stamps = [t.strftime(fmt) for t in period]
            if subsecond:
                stamps = [
                    t.time().isoformat(timespec="milliseconds")
                    for t in period
                ]
            if period[0].date() != period[1].date():
                result.append(" – ".join(
                    t.date().isoformat() + " " + stamp
                    for t, stamp in zip(period, stamps)
                ))
                continue
            span = "–".join(dict.fromkeys(stamps))
        else:
            span = _t("時刻不明")
        result.append(row["date"] + " " + span)
    return result


def remember(node, rows, suffix, index=-1, prefix=""):
    fields = ("date", "local", "missing_time")
    data = [{k: row[k] for k in fields if k in row} for row in rows]
    node.setCustomProperty(
        "bathyassist/timeLabel", json.dumps([data, suffix, index, prefix])
    )
    node.setCustomProperty("bathyassist/autoName", node.name())


def refresh():
    from qgis.core import QgsProject

    project = QgsProject.instance()
    layers = project.mapLayers()
    groups = project.layerTreeRoot().findGroups()
    records = []
    sessions = {}
    for node in list(layers.values()) + list(groups):
        raw = node.customProperty("bathyassist/timeLabel", "")
        if not raw:
            continue
        try:
            rows, suffix, index, prefix = json.loads(raw)
            if (
                not isinstance(rows, list)
                or not rows
                or not isinstance(index, int)
            ):
                continue
            if not all(
                isinstance(r, dict) and isinstance(r.get("date"), str)
                for r in rows
            ):
                continue
            if (
                not isinstance(prefix, str)
                or not isinstance(suffix, str)
                or not -1 <= index < len(rows)
            ):
                continue
            for row in rows:
                sessions.setdefault(row["date"], set()).add(
                    str(row.get("local"))
                )
            records.append((node, rows, suffix, index, prefix))
        except (TypeError, ValueError):
            continue
    for node, rows, suffix, index, prefix in records:
        if node.name() != node.customProperty("bathyassist/autoName", ""):
            continue
        names = labels(
            rows, "layer", any(len(sessions[r["date"]]) > 1 for r in rows)
        )
        title = (
            prefix
            + (names[index] if index >= 0 else " → ".join(names))
            + suffix
        )
        if title != node.name():
            node.setName(title)
            node.setCustomProperty("bathyassist/autoName", title)
    for layer in layers.values():
        source = layers.get(
            str(layer.customProperty("bathyassist/view05", ""))
        )
        if source and layer.name() == layer.customProperty(
            "bathyassist/autoName", ""
        ):
            name = _t("表示 ｜ ") + source.name()
            if layer.name() != name:
                layer.setName(name)
                layer.setCustomProperty("bathyassist/autoName", name)


def settings(parent):
    from qgis.core import QgsSettings
    from qgis.PyQt.QtWidgets import (
        QCheckBox,
        QDialog,
        QVBoxLayout,
        QLabel,
        QPushButton,
    )

    dialog = QDialog(parent)
    dialog.setWindowTitle(_t("調査時刻の表示"))
    box = QVBoxLayout(dialog)
    box.addWidget(QLabel(_t("同日比較では常に時刻を表示します。")))
    fields = {}
    for key, title in [
        ("layer", _t("異日・単日もレイヤ名に時刻を表示")),
        ("figure", _t("異日・単日も図に時刻を表示")),
    ]:
        fields[key] = QCheckBox(title)
        fields[key].setChecked(enabled(key))
        box.addWidget(fields[key])
    box.addWidget(QLabel(_t("図には次の作成時に反映します。")))
    button = QPushButton("OK")
    button.clicked.connect(dialog.accept)
    box.addWidget(button)
    if dialog.exec():
        for key, control in fields.items():
            QgsSettings().setValue(
                "BathyAssist/times/" + key, control.isChecked()
            )
        register_previous()
        refresh()


def register_previous():
    """Recognise previous automatic names on settings save."""
    from qgis.core import QgsProject
    from . import layers as adapter

    project = QgsProject.instance()
    tree = project.layerTreeRoot()
    for node in project.mapLayers().values():
        role = adapter.role(node)
        if node.customProperty("bathyassist/timeLabel", ""):
            continue
        try:
            if role in ("raw", "water"):
                _, meta = adapter.original(node)
                rows = [meta["info"]]
                index = 0
            elif role in ("point", "bed", "change", "support"):
                root, meta, index = adapter.binding(node, preview=True)
                rows = meta["surveys"]
                if role in ("change", "support"):
                    index = -1
            else:
                continue
            key = meta["run_id"][:5]
            start = meta["tag"] if index < 0 else rows[index]["date"]
            if role == "point":
                key = rows[index]["survey_id"][:5]
            title = node.name()
            if not title.startswith(start + " ") or not title.endswith(
                " " + key
            ):
                continue
            suffix = title.removeprefix(start)
            if role == "bed" and len(rows) == 1:
                suffix = " " + _t("河床標高 (m)") + " " + key
            elif role == "bed":
                suffix = (
                    " "
                    + (_t("比較元") if not index else _t("比較先"))
                    + " "
                    + key
                )
            remember(node, rows, suffix, index)
            if role in ("raw", "water"):
                continue
            entry = tree.findLayer(node.id())
            group = entry.parent() if entry else None
            if group is None or group == tree:
                continue
            if role == "point":
                prefix = "BathyAssist / " + start
                old = group.name()
                if old.startswith(prefix + " ") and old.endswith(" " + key):
                    remember(
                        group,
                        rows,
                        old.removeprefix(prefix),
                        index,
                        "BathyAssist / ",
                    )
            elif group.name() == root.name:
                remember(group, rows, " " + key, prefix="BathyAssist / ")
        except (
            OSError,
            ValueError,
            KeyError,
            TypeError,
            IndexError,
            RuntimeError,
        ):
            # Unavailable or modified runs must keep their own names.
            continue
