"""Non-destructive review on corrected snapshots. \
No change to reference or depths."""
import csv
import math
import shutil
from .i18n import bi
from . import workflow as w, layers as L, forms, support


def split(path, stage, request, digest, cancel):
    reason = request["reason"].strip()
    remove = set(request["rows"])
    if not remove or not reason:
        raise ValueError(
            bi("対象と理由が必要です。", "Select records and enter a reason.")
        )
    backup = stage / "before_review.csv"
    shutil.copyfile(path, backup)
    if w.sha(backup) != digest:
        raise ValueError(bi("入力が変更されました。", "Input changed."))
    kept = stage.parent / "retained.csv"
    excluded = stage / "excluded.csv"
    from collections import Counter
    counts = Counter()
    with backup.open(encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source):
            if (
                int(row["source_row"]) not in remove
                and row["gps_valid"] == "1"
            ):
                try:
                    xy = float(row["latitude"]), float(row["longitude"])
                    if w.c._is_valid_xy(*xy):
                        counts[xy] += 1
                except (TypeError, ValueError):
                    continue
    seen = set()
    with backup.open(encoding="utf-8-sig", newline="") as stream, \
            kept.open("w", encoding="utf-8-sig", newline="") as good, \
            excluded.open("w", encoding="utf-8-sig", newline="") as bad:
        reader = csv.reader(stream)
        header = next(reader)
        j = header.index("source_row")
        writers = [csv.writer(good), csv.writer(bad)]
        for writer in writers:
            writer.writerow(header)
        for n, row in enumerate(reader):
            if n % 1000 == 0 and cancel():
                raise ValueError(bi("中断", "Cancelled"))
            k = int(row[j])
            if k in seen:
                raise ValueError(bi("元行IDの重複。", "Duplicate source row."))
            seen.add(k)
            if k not in remove and "same_xy_count" in header:
                count = 0
                if row[header.index("gps_valid")] == "1":
                    try:
                        key = (
                            float(row[header.index("latitude")]),
                            float(row[header.index("longitude")]),
                        )
                        count = counts[key]
                    except ValueError:
                        pass
                row[header.index("same_xy_count")] = str(count)
            writers[k in remove].writerow(row)
    if not remove < seen:
        raise ValueError(
            bi(
                "全件除外または行番号が不正です。",
                "Cannot exclude all rows or unknown IDs.",
            )
        )
    return [kept], dict(reason=reason, excluded=len(remove), before=len(seen),
                        retained=len(seen)-len(remove), original=backup.name,
                        original_sha256=digest, excluded_file=excluded.name,
                        fields="corrected depths unchanged; "
                               "same_xy_count recomputed for retained rows")


def review_data(path):
    data = []
    located = set()
    seen = set()
    with path.open(encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            k = int(r["source_row"])
            if k in seen:
                raise ValueError(
                    bi(
                        "元行番号が重複しています。",
                        "Ambiguous source row IDs.",
                    )
                )
            seen.add(k)
            if r.get("gps_valid") == "1":
                try:
                    if w.c._is_valid_xy(
                        float(r["latitude"]), float(r["longitude"])
                    ):
                        located.add(k)
                except (TypeError, ValueError):
                    pass
            try:
                t = int(r["time_aligned_unix_ms"])
                z = float(r.get("depth_raw_m") or r["depth_ref_m"])
                if math.isfinite(z):
                    data.append((t, z, k))
            except (TypeError, KeyError, ValueError):
                continue
    return sorted(data), len(seen), located


def dialog(plugin):
    from qgis.PyQt.QtCore import Qt, QPointF, QRectF
    from qgis.PyQt.QtGui import QPainter, QColor, QPen
    from qgis.PyQt.QtWidgets import (
        QDialog, QVBoxLayout, QLabel, QLineEdit, QPushButton, QHBoxLayout,
        QFormLayout, QMessageBox, QFileDialog, QWidget
    )
    win = plugin.iface.mainWindow()
    active = plugin.iface.activeLayer()
    pick = QDialog(win)
    pick.setWindowTitle(bi("補正済み測点を選択", "Choose a corrected survey"))
    form = QFormLayout(pick)
    source = forms.combo(
        "point", active.id() if L.role(active) == "point" else None
    )
    form.addRow(source)
    step = QPushButton(bi("時系列を表示", "Show time series"))
    form.addRow(step)
    step.clicked.connect(pick.accept)
    if not pick.exec():
        return
    layer = forms.selected(source)
    if not layer:
        raise ValueError(bi("補正済み測点を選択してください。", "Select a corrected survey."))
    path, (root, m, i) = L.source(layer)
    info = m["surveys"][i]
    with w.policy.scope(m.get("allow_zero", False)):
        data, total, located = review_data(path)
    if not data:
        raise ValueError(bi("時刻・水深がありません。", "No usable times and depths."))
    tz = w.c.parse_timezone(m["zone"])[0]

    def local(t):
        return w.stamp(t, tz)[:23].replace("T", " ")
    selected = {int(f["source_row"]) for f in layer.selectedFeatures()}
    included = set()
    history = []
    d = QDialog(win)
    d.setWindowTitle(bi("補正済み測点の確認・除外", "Review corrected records"))
    d.resize(820, 520)
    layout = QVBoxLayout(d)
    layout.addWidget(QLabel(layer.name()))
    layout.addWidget(
        QLabel(
            bi(
                "水深 (m)   グラフをドラッグして時間帯を指定。赤は除外予定。原本は残ります。",
                "Depth (m)   Drag over time. "
                "Red marks planned exclusions. Input stays intact.",
            )
        )
    )
    t0, t1 = data[0][0], data[-1][0]
    z0, z1 = min(v for _, v, _ in data), max(v for _, v, _ in data)

    class Graph(QWidget):
        drag = None
        pos = None

        def moment(self, event):
            f = (
                event.position().x()
                if hasattr(event, "position")
                else event.pos().x()
            ) - 54
            return t0+round(max(0, min(1, f/max(1, self.width()-74)))*(t1-t0))

        def mousePressEvent(self, event):
            if event.button() == Qt.MouseButton.LeftButton:
                self.drag = self.pos = self.moment(event)
                self.update()

        def mouseMoveEvent(self, event):
            if self.drag is not None:
                self.pos = self.moment(event)
                self.update()

        def mouseReleaseEvent(self, event):
            if self.drag is not None:
                lo, hi = sorted((self.drag, self.moment(event)))
                left.setText(local(lo))
                right.setText(local(hi))
                self.drag = None
                self.update()

        def paintEvent(self, event):
            p = QPainter(self)
            try:
                h = self.height()-50
                width = self.width()-74
                p.fillRect(self.rect(), QColor("#f3f7fa"))

                def x(t):
                    return 54+width*(t-t0)/max(1, t1-t0)
                if self.drag is not None:
                    a, b = sorted((x(self.drag), x(self.pos)))
                    p.fillRect(QRectF(a, 15, b-a, h), QColor("#c1dcec"))
                for j in range(5):
                    yy = round(15+h*j/4)
                    p.setPen(QColor("#bdcdd6"))
                    p.drawLine(54, yy, 54+width, yy)
                    p.setPen(QColor("#234358"))
                    p.drawText(4, yy+4, f"{z0+(z1-z0)*j/4:.2f}")
                    t = t0+(t1-t0)*j//4
                    p.drawText(
                        min(self.width() - 70, int(x(t)) - 30),
                        self.height() - 8,
                        local(t)[11:19],
                    )
                # Limit draw calls by screen pixel,
                # retaining extrema and outliers.
                groups = [set(), set()]
                for t, z, k in data:
                    groups[k in included].add(
                        (
                            round(x(t)),
                            round(15 + h * (z - z0) / max(0.000001, z1 - z0)),
                        )
                    )
                for group, color in zip(groups, ("#0b6482", "#c23737")):
                    p.setPen(QPen(QColor(color), 2))
                    if group:
                        p.drawPoints([QPointF(a, b) for a, b in group])
            finally:
                p.end()

    graph = Graph()
    graph.setMinimumSize(570, 180)
    layout.addWidget(graph, 1)
    span = QHBoxLayout()
    left, right = QLineEdit(local(t0)), QLineEdit(local(t1))
    span.addWidget(left)
    span.addWidget(right)
    layout.addLayout(span)
    edits = QHBoxLayout()
    layout.addLayout(edits)
    count = QLabel()
    layout.addWidget(count)
    gps_count = QLabel()
    layout.addWidget(gps_count)
    reason = QLineEdit()
    reason.setPlaceholderText(
        bi(
            "除外理由（必須）例　現地の手測りと不一致、急変を確認",
            "Required reason, e.g. abrupt change confirmed by field check",
        )
    )
    layout.addWidget(reason)
    note = QLabel(
        bi(
            "両端を含む、グラフに表示した時間帯の記録が対象です。既存の補正値は維持されます。作図・解析は新しいレイヤで再実行してください。",
            "Includes both endpoints. Keeps existing corrected values. "
            "Regenerate maps and analyses from the new layer.",
        )
    )
    note.setWordWrap(True)
    layout.addWidget(note)
    buttons = QHBoxLayout()
    layout.addLayout(buttons)

    def button(row, label, fn):
        b = QPushButton(label)
        b.setAutoDefault(False)
        row.addWidget(b)

        def call():
            try:
                fn()
            except Exception as e:
                support.warn(d, e)
        b.clicked.connect(call)
        return b

    def refresh():
        count.setText(bi("全件 / 除外予定 / 残り", "Total / excluded / remaining") +
                      f"    {total:,}  /  {len(included):,}"
                      f"  /  {total - len(included):,}    UTC{m['zone']}")
        graph.update()
        n = len(located & included)
        gps_count.setText(
            bi(
                "うち座標有効 / 除外予定 / 残り",
                "Located / excluded / remaining",
            )
            + f"    {len(located):,}  /  {n:,}  /  {len(located) - n:,}"
        )
        undo.setEnabled(bool(history))

    def change(ids, add=True):
        changed = (ids-included if add else ids & included)
        if changed:
            history.append((changed, add))
            if add:
                included.update(changed)
            else:
                included.difference_update(changed)
        refresh()

    def interval(add):
        def parse(s):
            date = w.dt.datetime.fromisoformat(s.text().strip())
            if date.tzinfo is not None:
                raise ValueError(bi("現地時刻を入力してください。", "Enter local time."))
            return round(date.replace(tzinfo=tz).timestamp()*1000)
        a, b = parse(left), parse(right)
        if not a <= b or b < t0 or a > t1:
            raise ValueError(bi("時刻範囲を確認してください。", "Check time range."))
        ids = {k for t, _, k in data if a <= t <= b}
        if not ids:
            raise ValueError(
                bi(
                    "指定時間帯に測点がありません。",
                    "No rows in that interval.",
                )
            )
        change(ids, add)

    def back():
        ids, added = history.pop()
        if added:
            included.difference_update(ids)
        else:
            included.update(ids)
        refresh()

    original_selection = layer.selectedFeatureIds()

    def preview_map():
        ids = [
            f.id()
            for f in layer.getFeatures()
            if int(f["source_row"]) in included
        ]
        layer.selectByIds(ids)
        plugin.iface.mapCanvas().refresh()

    def commit(restore=False):
        p = path
        request = None
        if restore:
            p = w.resolve(root, m, m["review"]["original"])
        else:
            if not reason.text().strip() or not 0 < len(included) < total:
                raise ValueError(
                    bi(
                        "除外理由と対象件数を確認してください。",
                        "Check reason and count.",
                    )
                )
            request = dict(reason=reason.text(), rows=sorted(included))
        label = (
            bi(
                "直前の除外前に戻した別版を作成",
                "Restore previous snapshot as a new version",
            )
            if restore
            else (
                bi("除外して別版を作成", "Save a filtered copy")
                + f"  {total} → {total - len(included)}\n"
                + reason.text()
            )
        )
        if (
            QMessageBox.question(d, d.windowTitle(), label)
            != QMessageBox.StandardButton.Yes
        ):
            return
        target = QFileDialog.getExistingDirectory(
            d, bi("保存先", "Output"), plugin.directory
        )
        if not target:
            return
        plugin.directory = str(w.validate(target))
        digest = w.sha(p)
        if digest != (
            m["review"]["original_sha256"] if restore else info["sha256"]
        ):
            raise ValueError(bi("入力変更を検出", "Input changed."))
        kwargs = dict(
            zone=m["zone"],
            method=m["method"],
            parents=[info["dataset_id"]],
            expected=[digest],
            datum=m.get("datum", ""),
            evidence=m.get("evidence", ""),
            allow_zero=m.get("allow_zero", False),
            qc_review=request,
        )
        plugin.start(
            lambda task: w.run(
                target, "import", [p], cancel=task.isCanceled, **kwargs
            ),
            plugin.show,
        )
        d.accept()

    button(edits, bi("時間帯を除外", "Exclude interval"), lambda: interval(True))
    button(edits, bi("時間帯を戻す", "Restore interval"), lambda: interval(False))
    button(
        edits,
        bi("地図選択を除外", "Exclude selection") + f" ({len(selected)})",
        lambda: change(selected),
    ).setEnabled(bool(selected))
    button(edits, bi("地図で確認", "Show on map"), preview_map)
    undo = button(edits, bi("元に戻す", "Undo"), back)
    from qgis.PyQt.QtGui import QKeySequence
    undo.setShortcut(QKeySequence("Ctrl+Z"))
    button(buttons, bi("別版を保存", "Save copy"), commit)
    if m.get("review"):
        button(buttons, bi("除外前を復元", "Restore previous"), lambda: commit(True))
    button(buttons, bi("取消", "Cancel"), d.reject)
    refresh()
    try:
        d.exec()
    finally:
        try:
            layer.selectByIds(original_selection)
        except RuntimeError:
            pass
