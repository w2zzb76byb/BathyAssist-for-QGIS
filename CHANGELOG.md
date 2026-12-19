# BathyAssist for QGIS

## 0.11.0 · Experimental

- New name and separate package identifier. Settings, project properties and output names use the BathyAssist namespace. No automatic migration. Numerical methods unchanged.
- 表示名・パッケージ・設定・プロジェクト属性・出力名を変更。旧設定の自動移行なし。計算方法は従来通り。

## 0.10-alpha · 2026-12-19

- 同日調査の時刻順と図・レイヤの時刻表示に対応。テスト用CSV名を英数字に統一。
- Check non-overlapping same-day intervals, show survey times and use ASCII sample names.

## 0.9-alpha · 2026-12-19

- 水位表の読み込みを共通化。QGIS付属のQtでXMLを処理し、DTD、外部シート参照、重複した読込部品や上限を超える入力を拒否します。水位補正の計算式とKST・JSTの列を維持しています。
- 保存面の再利用時に1枚目の格子と2枚目の形状・座標・マスクを照合します。手動測線の属性フォームには現行のQGIS列挙型を使います。
- 変数名、明示的なインポート、Python 3.10向けの引用符と書式を整理しました。
- Both water-level engines use a bounded XLSX reader. It rejects DTDs, external worksheet targets, duplicate input parts and oversized input.
- Grid reuse checks compare dimensions, coordinates and masks. The manual transect tool uses the current QGIS form suppression API. This update also clarifies time zone and label handling and fixes Python 3.10 syntax.

## 0.8-alpha · 2026-12-18

- QGISの表示言語と連動。日本語以外は英語。入力、警告、凡例、断面図、印刷レイアウトに適用。
- 外周・除外は輪郭表示。面積と体積の計算には従来のセル中心方式を維持。境界集計で絶対値が 1e-9 未満の微小な残差は表示上のみ0に整理。
- 日付付きの図面名と保存フォルダを改善。新しいCSVの説明欄を翻訳。数値列、支持コード、データの照合方式は維持。
- QGIS now selects Japanese or English for dialogs, messages, layers and maps. Selected boundaries stay hollow. New human-readable exports use localised names. The centre-based numerical method is unchanged.

## 0.7.1–0.7.3-alpha

- 取込時の選び直しとキャンセル、格子線の範囲、基準の3段階表示、測線の命名と別名保存を改善。
- Editable import, grid masks, three datum states and named transect copies.

## 0.7-alpha ・ 2026-12-18

- 04の比較元・先と05研究断面の初期入力を未選択に変更。完了画面からの明示的な引継ぎ、日付順、入力の種類と識別子を表示。
- 02に基準名だけの後登録を追加。元ファイルの値と確定比較の根拠要件を維持。
- 保存面の条件を読取り専用にし、原点・座標・マスク・補間・基準などを照合。保存面では再補間と感度分析を停止。
- 支持区分のコード・色・北向きを統一。プレビューで領域外と両日未支持を分離。
- 4分割図の完了通知をレイアウト側へ移動。全体表示と前面化を初回に要求し、繰返し出力に連番を使用。
- 外周外と除外域内の集計分を解析記録とCSVに追加。面積と体積の既定方式を維持。新規面計算では境界の向きと微小接触判定の統一を任意選択可能。
- Linuxでの人工例、自動試験、旧版の再登録を追加。Windowsの前後関係と実操作は受入試験に残る。

## Earlier releases

0.6-alpha — Explicit support adoption for common cells and section spans, foreground overlays, scoped candidates, reference-only preview export, plot controls and synthetic regression.

0.5-alpha — Raster-first maps, batch candidate detection, opt-in parallel axes, evidence-based datum registration, provisional vs quantitative profiles.

0.4-alpha — Map gestures, candidate integration, fixed research sections, display controls and derived layouts. Local evaluation only.

0.3-alpha — Spatial diagnostics, origin policy, interactive boundaries, raster and contour export. Local evaluation only.

0.2.1-alpha — Ryuna Abe. Local experimental candidate. Bilingual support policy, separate AI credit, privacy-limited error codes and release checks. Numerical engine unchanged.

0.2-alpha — Ryuna Abe. Layer-based survey workflow, immutable snapshots, separate layout export, 3.1.19 linear/previous, dated outputs, compatible surface reuse and synthetic diagnostics.

0.1.1-alpha — Ryuna Abe. QGIS 3.40–4.x. Scoped enums, QAction, dialog, layout text and export API compatibility. Added About dialog. Numerical engine unchanged.

0.1-alpha — Initial local experiment. Shared numerical source snapshots, two-date and single-date analysis, water correction, native four-map layout, candidate editing, confirmed lines and surface profiles. Contact pending in metadata.txt.
