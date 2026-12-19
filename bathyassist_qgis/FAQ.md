# FAQ / よくある質問・既知の問題

> **0.11.0 · Experimental** — Separate plugin ID. Use a fresh QGIS profile, a new project and an empty output folder. Keep the original project, source observations and previous installer. Re-import data for this release. Existing layers, settings and saved runs are not automatically migrated.
>
> **独立した実験版** — 新しいQGISプロファイル・プロジェクト・空の出力先を使ってください。旧プロジェクト、観測原本、旧インストーラーは保管し、原本から再登録します。旧レイヤや設定、解析結果の自動移行には対応していません。


- **No layout? 図が出ない** — Run Synthetic demo, check the results and open 06. 解析後に変動レイヤを06で選択。保存先は書込可能な新しいフォルダにする。
- **No volume? 比較できない** — Check common support and vertical reference. Do not fill unsupported cells. 高さ基準・共通支持を確認。不一致の単日面は元の補正済み点2枚を04で指定。欠測をゼロにしない。
- **Missing lines? 測線数が違う** — Dense transfers may merge three candidates into one. 密な移動軌跡で候補が融合する。位置と方向を編集してから確定。
- **Demo totals? 人工例** — Common 678.25 m². Deposition 25.823, erosion 31.569, net −5.746 m³. Earlier Windows results differ by 0.001 m³ on two displayed totals. TIN sensitivity is a hypothesis. 旧Windowsとの差は未解決。人工デモ診断で格子と環境を比較。
- **Compatibility? 対応環境** — Linux QGIS 3.40.6 Desktop previously stopped before initialization. Windows 4.2.3 and macOS need interactive testing. 宣言範囲全体の動作は未確認。
- **RX01** Check dependencies in QGIS Python. QGIS付属環境で必要なライブラリを確認。Windowsでは対応するQGIS配布元のパッケージを使い、システムPythonやQtと混在させない。
- **RX02** Check permissions, locks and space. 書込権限、使用中のファイル、空き容量を確認。
- **RX03** Check inputs, CRS, masks and datum. 入力形式・基準・範囲・編集状態を確認。
- **RX99** Retry the artificial demo in a fresh profile. 出力を使う前に新規プロファイルで人工例を再確認。
- **Reporting** Share only the BathyAssist RX line after review. Never attach raw files, project files, screenshots, full logs, paths or coordinates. 公開Issueには人工例の再現手順と確認したRX行だけを記載。診断JSON、端末内詳細、地図や実測結果の添付禁止。

## 0.11.0

- **XLSX import stopped / 水位表で停止した場合**　Check the first worksheet and the [XML limits](README_EN.md#reading-water-workbooks). Work with a trusted copy. [上限と対応形式](README_JA.md#水位excelの読み込み)を確認し、信頼できる元データから必要な行だけを新しいブックに保存してください。補正の前後をカバーする観測行を残してください。

## 0.8-alpha

- **Language / 言語**　Restart QGIS after changing its interface language. Japanese selects Japanese. All other languages use English. 言語はQGISの表示言語に従います。既存のレイヤ名や測線名は保持します。
- **Outlines / 外周**　A selected boundary is hollow. Full cells can cross an edge. See the audit for counted overlap. 選択中の外周内も透明です。境界セルの積算面積は「数値保存完了」で確認してください。
- **Datum / 高さ基準**　A name like TEST does not supply evidence. Review the original observations in 02. 基準名登録済みでも、資料の確認が済むまでは暫定比較です。

## 0.7-alpha

- **格子が外周からはみ出す**　表示・保存は正方形で、中心が採用されるとセル全体を集計します。「数値保存完了」の内訳で確認してください。小さい格子でも未支持部分は残り得ます。See boundary_audit for the portion of counted cells beyond the polygon.
- **面積が678.25から720 m²になった**　人工デモの最大辺3 m・半径1.5 m・固定原点と、手動の10 m・5 m・自動原点では支持条件が違います。Verify the interpolation and origin before comparing totals.
- **確認済みが必要か**　基準名だけで未確認版を保存できます。実際に資料と照合してから確認済みとして再登録してください。A name alone cannot establish vertical equivalence.
- **図が隠れた**　QGISのレイアウトマネージャーで日付と閾値を確認して選択してください。PNGとPDFは同時に保存されます。The layout designer is never pinned above other applications.

## 制約 / Limits

- 同じ候補IDであっても位置を確認してください。選択が難しい場合は一覧を使用。密な移動軌跡は別の測線を融合させることがあります。Dense transfers can merge lines.
- 河岸の自動推定、Excel断面出力、個別パス選択、等間隔固定は未対応。研究断面の計算・保存は同期処理です。新しい表示設定は従来の断面図には適用されません。Research sections run synchronously. The legacy chart workflow is separate.
- 未登録のCRSや原点不明の比較は避け、手元のプロジェクトを複製して検証してください。Windows 4.2.3 validation is pending.

- **両日OFF / Both dates off**　どちらかの日を表示すると保存を再開できます。Show either date to resume export.
- **支持なし / No support**　単日で欠測と測線位置を確認。支持条件を緩めて穴を埋めないでください。Inspect each date before changing settings.
