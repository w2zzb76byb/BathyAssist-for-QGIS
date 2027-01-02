# BathyAssist for QGIS

## 0.22.0-dev6 · Experimental

- 測深と水位の異なる形式をまとめて読み込み、統合水位表と生測深点をレイヤとして再利用できます。03・05・06 の背景は QGIS レイヤパネルの順で重なります。
- Map mixed CSV, TSV, TXT and XLSX inputs in 01, 02 and 07. Save reusable, verified merged layers. In 03, 05 and 06 select one or more backgrounds with individual opacity in project panel order.

## 0.22.0-dev5 · Experimental

- 01・03・04 に補正済み XYZ 表の列割当と水平座標変換を追加しました。標高、正・負の水深、Z 単位、基準水面を指定できます。水位補正なしで面解析・貯水容量計算を行えます。鉛直基準は変換しません。
- Select columns and horizontal CRS for corrected XYZ files in 01, 03 and 04. Export coordinates in a chosen CRS. Run bed and storage analysis with elevations or signed depths and a water level. No vertical datum transformation.

## 0.22.0-dev4 · Experimental

- 03の河床標高図、04の面比較、07の一括解析で貯水容量を選べます。指定水位の湛水面積・容量・範囲、H–V / H–A 曲線、有効容量を出力します。
- 2時期は共通の有効格子で比較します。容量損失・減少率と、鉛直変動幅・格子・補間条件の影響を確認できます。範囲端や支持不足を明示します。
- Optional connected storage curves and target inundation polygons in 03, 04 and 07. Compare active storage and losses over shared supported terrain. Inspect sensitivity to vertical offsets, interpolation and grid settings.

## 0.22.0-dev3 · Experimental

- 自動重み付けを追加。各水位計の標準不確かさを指定するか、独立した3台以上の同時観測からランダム誤差を推定します。等重み、偏り・外れ値候補の診断も追加しました。
- 補正測点に水位成分と任意の測深 u を記録。04・05・07で共通水位を考慮した一律の検出限界に連携できます。適用は任意、従来の完全一致と手動設定を維持します。
- Weight independent gauges by supplied or estimated uncertainty. Screen for offsets and unusual differences. Preserve individual contributions through time alignment and provide an optional uniform input bound for surface and section detection limits.

## 0.22.0-dev2 · Experimental

- 02で測深CSVを個別保存、または1調査に統合。07は比較元と比較先で個別に統合。重複の採否と原本行を記録し、軌跡をファイル境界で分割。
- 水位統合は完全一致が初期値。任意の加重平均は同時刻の全値が許容差に収まる場合だけ行い、入力値・相対重み・採用結果を記録。
- Save individual CSV surveys or merge parts of one survey in 02 and either side of 07. Keep source rows and track breaks. Optionally average simultaneous water readings with positive weights and a user-defined tolerance. Strict matching remains the default.

## 0.22.0-dev1 · Experimental

- 02と一括解析に同一観測所の水位Excel複数選択を追加。時刻順に統合し、同値重複をまとめます。基準・水位の競合は停止します。指定した最大間隔を超える区間の内部は補正しません。統合時の採否を記録します。
- Added optional multi-workbook input in correction and batch analysis. Merge matching observations at one gauge, reject conflicts, exclude gaps above a user limit and record provenance. Single-file behaviour is retained.
- 連絡先を更新しました。Contact updated. Local test build, no version DOI.

## 0.21.0 · Experimental

- 「BathyAssist について」に使い方、GitHub Issues、環境情報のコピーを追加。
- Added guide and issue links and a local environment copy button to About.

- 「05」で通常の保存後に全成果物または集計のみのZIPと日英の解析ガイドを作成。反復比較でコロンが1個の時刻を受け付け、測線と時間帯の不一致を案内。測線ラベルのフォントを環境から選択。
- Add opt-in local section ZIPs, a reduced summary and an optional AI reading guide. Accept partial clock separators, distinguish missing samples from disjoint support, select installed label fonts and reduce temporary arrays during CSV loading and repeat analysis.
- Upgrades from 0.15.3 include survey planning, support diagnostics, repeat comparisons, statistics and optional detection limits. Keep backups and re-import originals in a new project. Reduced ZIPs work both with and without a detection limit.
- 0.15.3からの更新には計画測線、支持診断、反復比較、差分統計、検出限界を含みます。検出限界がオフでも集計版を保存できます。旧版と原本を保管し、新規プロジェクトで再登録してください。

## 0.20.0 · Experimental

- 横断面と河床面の最小検出限界、差の範囲、適用前後の積算、5段階の感度分析を追加。閾値は仮定で、実際の河床変動を保証しません。
- 反復の開始と終了を明示。左揃えに統一し、数字6桁とコロン付きの時刻に対応。重複時の案内と横断面図を改善。
- Optional minLoD and threshold sensitivity on common support. New section charts, surface classes, time entry and layout improvements. See MINLOD.md.

## 0.19.0 · Experimental

- 確定比較・同日反復比較に、共通区間の長さで重み付けした相関・標高差と横離隔の診断、図とCSV出力を追加。独立した精度検証には別途基準点が必要。
- 計算ボタンを固定し、不要な入力欄を非表示に変更。統合測線と計画測線の表示を明確化。偏在率の注意表示を調整可能に。
- Added length-weighted differences, a repeat-window workflow, sampling alerts and comparison charts. Clarified plan labels and pinned Calculate. See COMPARISON.md.

## 0.18.0 · Experimental

- 確定保存の連打を防ぎ、重複確認と完了通知、保存先・横断面解析へのボタンを追加。解析方法に応じ入力欄と適用半幅を表示。
- 共通投影範囲、最短共通長、測線別の自動半幅と上下限を追加。日別の採用見込み・偏在・帯の重なりを表示。共通投影外を破線で示し、背景出典付きのPNGを保存可能に。
- Added save receipts and duplicate checks, method-specific profile inputs, common length rules, bounded widths per section, daily position diagnostics and plan PNG export. See PLAN.md for sampling and support limits.

## 0.17.0 · Experimental

- 「計画条件で比較」に背景レイヤと透明度、測点重ね合わせ、間隔・測線長の寸法、ズーム・移動・全体表示、比較表と連動する強調表示を追加。
- 表示操作は原データと計画の数値を変更しません。背景は初期状態でオフ。計算方法は0.16.1から変更していません。
- Interactive plan view with opt-in project background, transparency, selectable sounding overlays, dimensions, navigation and linked table selection. Calculations unchanged.

## 0.16.1 · Experimental

- 05「研究断面・単日と比較」で比較の両日から生測深点を除外し、水位補正と再登録の案内を追加。
- 計画測線の人工デモでは、同一水面の補正済み測点を2日分追加できます。確定済みの測線を再利用できます。
- 平行計画線の垂直間隔をプレビューに表示。直接断面の採用点の左右別件数と横離隔RMSを表示し、片側だけの場合に注意を出します。
- Both comparison dates require corrected layers. Add a synthetic pair through the water correction workflow, inspect normal spacing and review signed sampling offsets.

## 0.16.0 · Experimental

- 05「計画条件で比較」に間隔・長さ・抽出半幅の個別設定、強さ、隣接間隔の許容差、移動上限、地図プレビューを追加。従来の統合方式と採否条件を保持。
- 人工データ2日分の比較デモ、確定線からの半幅読込、直接断面の採否・離隔出力を追加。測点座標は変更しません。
- Compare optional survey plans with the previous fit. Freeze a plan in a GeoPackage. Inspect sampling membership and offsets in direct profiles. Existing comparison, gap and datum checks still apply.

## 0.15.3 · Experimental

- 4分割図の右下に「縮尺（4図共通）」と表示します。比較元の地図に連動する縮尺バーは、通常版と背景地図付き版それぞれの表示範囲に合わせて目盛を選びます。
- 処理中に別の取り込み等を開始すると、再操作の案内が出ます。次の処理は予約されません。処理の中断や実際の入力エラーの通知は引き続き利用できます。
- 補正、TIN・IDW、支持判定、堆積・侵食量、水温の扱いは0.15.2と同じです。

The shared scale bar now has a caption and a dedicated space below the right panel. Standard and basemap layouts each use their own baseline extent. Requests blocked by an active task show an informational notice. Try the action again after completion. No changes to calculations or temperature handling since 0.15.2.

## 0.15.2 · Experimental

4分割図の通常版・背景地図付き版に共通のメートル縮尺バーを追加しました。

Add a common editable metric scale bar to standard and basemap four-panel layouts.

## 0.15.1 · Experimental

複数日の水位観測などで、有効な開始・終了日時を「時刻不明」と表示する問題を修正しました。06の背景地図付き4分割図では右下の「領域外」を透明にしました。「両日なし」は灰色のままです。通常版、補正・積算の計算、比較条件は変わりません。

Layer labels now show both endpoints of valid multi-day records. In four-panel copies with a basemap, the support panel shows the map outside the analysis domain. Unsupported cells inside it stay grey. Standard maps, water-level correction, volumes and comparison rules are unchanged.

## 0.15.0 · Experimental

03の水深と河床標高の違いを明記し、調査1回分の作図では2時期比較の案内を省きました。06の通常・派生4分割図は、指定した背景レイヤと出典を含む別のPDF・PNGも保存できます。解析値と通常版の地図範囲は従来と同じです。

03 explains depth and bed elevation and hides comparison controls for a single survey. 06 can save an additional four-panel PDF and PNG with a credited project raster for both standard and derived results. Calculations and the original map extent are unchanged.

## 0.14.1 · Experimental

03・05・06で作図後に、既存の完了画面やレイアウト通知から今回保存したPDF・PNGを任意で開けます。自動起動はありません。複数図の選択、背景図失敗時の通常版、暫定図の注意表示に対応しました。計算や出力の種類は従来どおりです。

Open a saved PDF or PNG from the existing completion window or layout notification in 03, 05 and 06. Select one of several figures, retain the standard map if a basemap export fails and keep the preview warning. No automatic file launch. Calculations and export formats are unchanged.

## 0.14.0 · Experimental

日時一体型の列指定・EL、面比較の高速化と工程表示、暫定断面の参考色分け、利用者指定の背景図を追加。
Combined water timestamps and EL, faster grid processing and progress, optional preview shading and a separate basemap print.

## 0.13.0 · Experimental

CSV列の整数部ヒント、03から外周作図、地点別のコピーと復元。
Column hints, boundary drawing in 03 and reversible single-site copies.

## 0.12.4 · Experimental

- Reflow long Python expressions, interface strings and XML fragments. Keep calculations, temperature handling, stored formats and QGIS entry points unchanged. Make test imports and fixture prerequisites explicit.
- 長い式、画面文言、XMLのソース上の改行を整理しました。水温の扱い、計算式、保存形式、QGISの呼出し方法は従来どおりです。テスト用コードでは読み込む名前と試験の前提条件を明記しました。

## 0.12.3 · Experimental

- Imported observations keep source coordinate diagnostics. Accept the known device longitude spelling. Reject ambiguous time conversions, warn about cm/mm and handle blank first sheets. Parse each raw survey once and check the source again before committing.
- Corrected profiles now mask heights marked for review or missing required clearance in present quality columns. Previously computed profiles may change when such rows contributed. Check affected profiles using the same lines and settings. No changes to correction formulas, TIN, IDW, grid thresholds or stored input files.
- Check GeoPackage writes, roll back interrupted transactions and verify saved counts. Clarify optional correction and prevent duplicate GUI activation.
- 生測深の経度見出し、欠測理由、時刻・単位、空シート、取込中の変更検知、保存エラー処理、未補正作図の案内と重複起動を修正。
- 補正済み横断面では要確認または品質フラグ列の判定値が欠けた行を高さに使いません。該当行を含む断面は同一測線・同一条件で再確認してください。補正式、TIN、IDW、変動量閾値は変更していません。

## 0.12.2 · Experimental

- 03で生測深点から未補正の水深図を作成。地点選択は作図に反映されます。
- Create explicitly uncorrected maps directly from raw area soundings.

## 0.12.1 · Experimental

- 01「生測点にズーム（地点選択）」で表示範囲を再選択。東西または南北に約500 mを超える空白帯がある場合に候補を表示。解析範囲は変わりません。
- Choose the view again under 01 for separate locations. Gaps above about 500 m along either axis prompt a choice. Analysis uses the full survey.

- 列割当からの測深登録にも生測点範囲へのズームを追加。水位のみ・有効座標なしの場合は移動しません。
- Restore optional zoom on mapped soundings with valid positions.

## 0.12.0 · Experimental

- 01で測深CSV・ZIPと水位XLSXの列割当を追加。空欄、片側欠測、範囲外の座標は有効な時刻・水深と切り分けます。4列測深、UNIX秒、時差、時刻の著しい丸めを扱います。
- 02で補正後の時刻・選択点による除外と別版復元、03で補正水深TIN・等水深線とA4図を追加。未測域、鉛直基準と格子解像度を利用者が確認してください。
- 旧補正方式を別々に維持。座標が全滅した調査では有効な水深・水位範囲内の時刻を基準選定の候補にできます。音速補正指定時に有効な水温がある位置欠測行も処理し、水温が不足した場合は停止します。入力時差の反映や欠測処理で時刻と集計が変わる場合があります。
- 感度分析の格子超過時は該当する追加条件を記録して省略。主条件の上限は維持。測量番号の検査、キャッシュ、測線出力、フォント設定とメモリ不足の通知を改善。
- Column mapping, missing-coordinate handling, local times, filtered snapshots and single-survey depth maps with optional printed figures. Positionless observations can affect time-series results and acoustic correction. The two correction algorithms remain distinct. Surface sensitivity skips and records oversized optional grids. Main grid limits and the user-defined change threshold remain in place.
- Linux QGIS 3.40.6 offscreen testing only. Windows, macOS and QGIS 4 require interactive verification. Same plugin ID as 0.11.0.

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
