"""Adopt a measured support intersection as a separate immutable result."""

from . import survey_time as st
from .i18n import tr as _t
import csv
import datetime
import hashlib
import uuid
import shutil
import tempfile
import numpy as np
from scipy.ndimage import label, binary_fill_holes
from . import workflow as w, support_classes


def inspect(root, m):
    a = m["area"]
    if a["outer"] or len(m["surveys"]) != 2:
        raise ValueError(_t("外周未指定の2日比較を選択してください。"))
    if w.manifest(root / "manifest.json")["run_id"] != m["run_id"]:
        raise ValueError(_t("解析IDが異なります。"))
    with np.load(w.resolve(root, m, m["cache"]), allow_pickle=False) as data:
        shape = tuple(a["shape"])
        z = data["z"].reshape(2, *shape)
        domain = data["mask"].reshape(shape).astype(bool)
    codes = support_classes.classify(domain, z)
    mask = codes == 3
    if not mask.any():
        raise ValueError(
            _t(
                "両日共通の支持セルなし。測量日・範囲と単日支持図を確認してください。"
            )
        )
    holes = binary_fill_holes(mask, structure=np.ones((3, 3))) & ~mask
    counts = np.bincount(label(mask)[0].ravel())[1:]
    return codes, dict(
        mode="support_intersection",
        accepted=False,
        outer=None,
        excluded_rings_en=a["holes"],
        connectivity=4,
        components=len(counts),
        holes=label(holes, np.ones((3, 3)))[1],
        cells=int(mask.sum()),
        area_m2=float(mask.sum() * a["settings"]["h"] ** 2),
        mask_sha256=hashlib.sha256(mask.tobytes()).hexdigest(),
        cache_sha256=m["files"][m["cache"]],
        mask_expression="mask & finite(z[0]) & finite(z[1])",
        order="south_to_north",
    )


def adopt(root, review):
    m = w.manifest(root / "manifest.json")
    codes, actual = inspect(root, m)
    if actual != review:
        raise ValueError(_t("支持マスクが変わりました。再確認してください。"))
    a = m["area"]
    before, after = m["surveys"]
    if not (
        m["method"] == "area"
        and m["datum"].strip()
        and m["evidence"].strip()
        and (
            before["refs"] == after["refs"] == [a["reference_m"]]
            or (
                a["reference_m"] is None
                and any(s.get("xyz") for s in (before, after))
                and all(
                    s["xyz"]["datum"] == m["datum"] if s.get("xyz")
                    else len(s["refs"]) == 1 for s in (before, after)
                )
            )
        )
        and st.ordered(before, after)
    ):
        raise ValueError(
            _t(
                "日時順・共通参照・高さ基準名と根拠を確認してください。"
                "暫定版を保持します。"
            )
        )
    parent = w.validate(root.parent)
    rid = uuid.uuid4().hex[:10]
    dest = parent / f"BathyAssist_{m['tag']}_{rid}"
    with tempfile.TemporaryDirectory(dir=parent) as tmp:
        stage = w.Path(tmp) / "result"
        stage.mkdir()
        for rel, digest in m["files"].items():
            src = w.resolve(root, m, rel)
            if (
                src.is_symlink()
                or stage not in (stage / rel).resolve().parents
            ):
                raise ValueError(_t("成果パスを確認してください。"))
            dst = stage / rel
            dst.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(src, dst)
            if w.sha(dst) != digest:
                raise ValueError(_t("コピー中に成果が変更されました。"))
        now = datetime.datetime.now(datetime.timezone.utc).isoformat()
        a["region_review"] = dict(
            actual,
            accepted=True,
            utc=now,
            id=rid,
            parent=m["run_id"],
            parent_hash=w.sha(root / "manifest.json"),
        )
        status = _t("観測支持域採用・高さ根拠あり（全河道ではありません）")
        a["status"] = a["selected_summary"]["status"] = status
        m.update(run_id=rid, parents=[m["run_id"]], created_utc=now)
        f = stage / "area" / (m["tag"] + "_summary.csv")
        with f.open(encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.DictReader(stream))
        with f.open("w", encoding="utf-8-sig", newline="") as stream:
            out = csv.DictWriter(stream, fieldnames=list(rows[0]))
            out.writeheader()
            for row in rows:
                out.writerow(dict(row, status=status))
        np.save(
            stage / "area" / "common_mask.npy",
            codes == 3,
            allow_pickle=False,
        )
        w.a.save(stage / "area" / "metadata.json", a)
        m["files"] = {
            p.relative_to(stage).as_posix(): w.sha(p)
            for p in stage.rglob("*")
            if p.is_file()
        }
        w.a.save(stage / "manifest.json", m)
        (stage / "manifest.sha256").write_text(
            w.sha(stage / "manifest.json"), encoding="ascii"
        )
        if dest.exists() or dest.is_symlink():
            raise ValueError(_t("保存先衝突"))
        stage.rename(dest)
    return dest, m


def review(win, result):
    from qgis.PyQt.QtWidgets import (
        QDialog,
        QVBoxLayout,
        QLabel,
        QPushButton,
    )
    from qgis.PyQt.QtGui import QImage, QPixmap
    from qgis.PyQt.QtCore import Qt

    root, m = result
    if not m.get("area") or m["area"]["outer"] or len(m["surveys"]) != 2:
        return result
    codes, record = inspect(root, m)
    d = QDialog(win)
    d.setWindowTitle(_t("自動領域 ｜ ") + m["tag"])
    layout = QVBoxLayout(d)
    from qgis.PyQt.QtWidgets import QHBoxLayout

    legend = QHBoxLayout()
    legend.addWidget(QLabel(_t("北 ↑")))
    for code, color, title in support_classes.CLASSES:
        swatch = QLabel()
        swatch.setFixedSize(16, 16)
        swatch.setStyleSheet(
            f"background-color:{color};border:1px solid #777;"
        )
        legend.addWidget(swatch)
        legend.addWidget(QLabel(title))
    layout.addLayout(legend)
    pixels = support_classes.north_up(codes)
    h, b = codes.shape
    image = QImage(
        pixels.tobytes(), b, h, 3 * b, QImage.Format.Format_RGB888
    ).copy()
    pic = QLabel()
    pic.setPixmap(
        QPixmap.fromImage(image).scaled(
            650, 380, Qt.AspectRatioMode.KeepAspectRatio
        )
    )
    layout.addWidget(pic)
    layout.addWidget(
        QLabel(
            _t(
                "共通 {0} セル\u3000{1} m²\u30004近傍 {2} 成分\u3000穴 {3}"
                " 個\n全成分を保持。河岸・全河道の推定ではありません。"
            ).format(
                record["cells"],
                format(record["area_m2"], ".4f"),
                record["components"],
                record["holes"],
            )
        )
    )
    if "crossing_cells" in m["area"].get("boundary_audit", {}):
        layout.addWidget(
            QLabel(
                _t(
                    "中心で判定し全セル面積を集計。除外域に重なる分 {0} m²"
                    " を含みます。"
                ).format(
                    format(
                        m["area"]["boundary_audit"]["within_exclusions_m2"],
                        ".6g",
                    )
                )
            )
        )
    if m["datum"] and m["evidence"]:
        ok = QPushButton(
            _t("観測支持に基づく解析領域として採用し、別版を保存")
        )
        ok.clicked.connect(d.accept)
        ok.setAutoDefault(False)
        layout.addWidget(ok)
    else:
        layout.addWidget(
            QLabel(
                _t("基準名・根拠が未確認です。後登録後に再解析してください。")
            )
        )
    no = QPushButton(_t("暫定のまま表示"))
    no.clicked.connect(d.reject)
    no.setDefault(True)
    layout.addWidget(no)
    accepted = d.exec()
    return (
        adopt(root, record)
        if accepted and m["datum"] and m["evidence"]
        else result
    )
