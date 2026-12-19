"""Survey metadata checks. No datum conversion is performed here."""

from . import survey_time as st
from .i18n import tr as _t
from datetime import date
from . import workflow as w


def check(items, mode, stage, outer):
    errors = []
    info = []
    if len(items) != (1 if stage == "single" else 2):
        raise ValueError(_t("比較元と比較先を選択してください。"))
    records = [m["surveys"][j] for _, (_, m, j) in items]
    names = []
    dates = []
    refs = []
    for i, (_, (_, m, j)) in enumerate(items):
        s = m["surveys"][j]
        title = (
            _t("対象日")
            if stage == "single"
            else (_t("比較元"), _t("比較先"))[i]
        )
        name = m.get("datum", "").strip()
        names.append(name)
        proof = m.get("evidence", "").strip()
        d = s.get("date")
        ref = s.get("refs", [])
        refs.append(ref)
        info.append(
            _t(
                "{0}\u3000{1}\u3000{2}\u3000{3}\u3000{4}\u3000参照 {5}"
                " m\u3000補正 {6} / 標高欠測 {7} / 利用可 {8}"
            ).format(
                title,
                st.labels(records, "layer")[i],
                m["zone"],
                name or _t("基準未登録"),
                _t("根拠あり") if proof else _t("根拠未確認"),
                ref,
                s.get("success", 0),
                s.get("missing_bed", 0),
                s.get("usable", 0),
            )
        )
        if m["method"] not in (mode, "unknown"):
            errors.append(
                title
                + _t(
                    "：測量方式が違います。面または測線を選び直してください。"
                )
            )
        if stage == "single":
            continue
        try:
            dates.append(date.fromisoformat(d))
        except (ValueError, TypeError):
            errors.append(
                title
                + _t(
                    "：調査日不明または複数日です。01で1日分ずつ登録してください。"
                )
            )
        if s.get("role") != "corrected_sounding" or not s.get("usable"):
            errors.append(
                title
                + _t(
                    "：利用可能な補正済み河床標高がありません。02をやり直してください。"
                )
            )
        if len(ref) != 1:
            errors.append(
                title
                + _t(
                    "：参照水面の欠落または混在。02の設定を確認してください。"
                )
            )
        if stage == "confirmed":
            if not name:
                errors.append(
                    title
                    + _t(
                        "：高さ基準未登録。02「高さ基準を後登録」か暫定比較を選択してください。"
                    )
                )
            elif not proof:
                errors.append(
                    title
                    + _t(
                        "：根拠未確認。02で資料を登録するか暫定比較を選択してください。"
                    )
                )
    if stage != "single":
        a, b = [m for _, (_, m, _) in items]
        if len(dates) == 2 and not st.ordered(*records):
            errors.append(
                _t(
                    "比較順を確認し、逆順なら入れ替えてください。同日は欠測のない重ならない時間帯が必要です。"
                )
            )
        if all(names) and names[0] != names[1]:
            errors.append(
                _t(
                    "高さ基準不一致。根拠付き基準変換が必要です。単日で確認してください。"
                )
            )
        if refs[0] != refs[1]:
            errors.append(
                _t("参照水面が異なります。共通参照で補正し直してください。")
            )
        for k, label in [
            ("zone", _t("時差")),
            ("allow_zero", _t("GPS原点")),
            ("inside_only", _t("領域判定")),
        ]:
            if a.get(k, False) != b.get(k, False):
                errors.append(
                    label + _t("が不一致。共通条件で再処理してください。")
                )
        if not outer and mode == "area":
            errors.append(
                _t("面比較には外周が必要です。外周を1件選択してください。")
            )
    return info, errors


def revise(
    folder,
    item,
    name,
    station,
    source,
    reviewer,
    metadata_only,
    *,
    confirmed=True,
):
    if not metadata_only:
        raise ValueError(
            _t(
                "既存値の基準を資料で確認し、"
                "確認済みにチェックしてください。"
                "水位・時差・基準の変換には02での再計算が必要です。"
            )
        )
    fields = [v.strip() for v in (name, station, source, reviewer)]
    if not fields[0]:
        raise ValueError(_t("鉛直基準名を入力してください。"))
    if confirmed and not all(fields):
        raise ValueError(
            _t("基準名・観測所または基準点・出典・確認者を指定してください。")
        )
    path, (root, m, j) = item
    s = m["surveys"][j]
    if not s["usable"] or len(s["refs"]) != 1:
        raise ValueError(
            _t("河床標高または参照が不明です。補正をやり直してください。")
        )
    evidence = " ／ ".join(fields[1:]) if confirmed else ""
    record = dict(
        parent=m["run_id"],
        parent_manifest_sha256=w.sha(root / "manifest.json"),
        previous=m.get("datum"),
        previous_evidence=m.get("evidence"),
        station=fields[1],
        document=fields[2],
        reviewer=fields[3],
        unit="m",
        metadata_only=True,
        confirmed=confirmed,
        state="confirmed" if confirmed else "name_only",
    )
    return w.run(
        folder,
        "import",
        [path],
        datum=fields[0],
        evidence=evidence,
        method=m["method"],
        zone=m["zone"],
        allow_zero=m.get("allow_zero", False),
        inside_only=m.get("inside_only", False),
        parents=[s["dataset_id"]],
        expected=[s["sha256"]],
        revision05=record,
    )


def dialog(plugin):
    from qgis.PyQt.QtWidgets import (
        QDialog,
        QFormLayout,
        QLineEdit,
        QCheckBox,
        QLabel,
        QPushButton,
        QFileDialog,
    )
    from . import layers, forms, support

    d = QDialog(plugin.iface.mainWindow())
    d.setWindowTitle(_t("高さ基準を後登録 ｜ 元データ保持"))
    layout = QFormLayout(d)
    box = forms.combo("point")
    layout.addRow(_t("補正済み点"), box)
    note = QLabel()
    layout.addRow(note)
    edits = []
    for label in [
        _t("鉛直基準名（m）"),
        _t("観測所・基準点"),
        _t("確認資料と該当箇所"),
        _t("確認者"),
    ]:
        edits.append(QLineEdit())
        layout.addRow(label, edits[-1])
    agree = QCheckBox(
        _t("既存の標高値がこの基準の m 値であることを資料で確認済み")
    )
    layout.addRow(agree)
    layout.addRow(
        QLabel(
            _t(
                "未確認なら基準名だけで保存できます。確認済みは全項目必須。"
                "\n時差・水位・基準変換は02で再計算。"
                "確認者情報は端末内専用。"
            )
        )
    )
    mode = QLabel()
    layout.addRow(mode)

    def status():
        mode.setText(
            _t("確認済みとして登録（根拠・確認者が必要）")
            if agree.isChecked()
            else _t("未確認として登録（比較は暫定）")
        )

    agree.toggled.connect(status)
    status()

    def load():
        agree.setChecked(False)
        note.clear()
        for e in edits:
            e.clear()
        if box.currentData():
            try:
                _, (_, m, j) = layers.source(forms.selected(box))
                note.setText(
                    _t(
                        "{0} ｜ {1} ｜ 元基準 {2}\u3000{3}\u3000参照 {4} m"
                    ).format(
                        m["surveys"][j]["date"],
                        m["run_id"],
                        m["datum"] or _t("未登録"),
                        layers.datum_status(m),
                        m["surveys"][j]["refs"],
                    )
                )
                edits[0].setText(m.get("datum", ""))
            except Exception as exc:
                support.warn(d, exc)

    def save():
        try:
            item = layers.source(forms.selected(box))
            if not edits[0].text().strip():
                raise ValueError(_t("鉛直基準名を入力してください。"))
            if agree.isChecked() and not all(e.text().strip() for e in edits):
                raise ValueError(
                    _t(
                        "確認済みにするには観測所・基準点、確認資料、"
                        "確認者が必要です。"
                        "未確認の場合はチェックを外してください。"
                    )
                )
            folder = QFileDialog.getExistingDirectory(
                d, _t("作業ルートを選択")
            )
            if folder:
                from pathlib import Path

                result = revise(
                    Path(folder),
                    item,
                    *(e.text() for e in edits),
                    True,
                    confirmed=agree.isChecked(),
                )
                d.accept()
                plugin.show(result)
        except Exception as exc:
            support.warn(d, exc)

    box.currentIndexChanged.connect(load)
    b = QPushButton(_t("新版として登録（数値変更なし）"))
    layout.addRow(b)
    b.clicked.connect(save)
    d.exec()
