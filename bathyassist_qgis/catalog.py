"""User-facing Japanese text and English equivalents. Keep numbered fields."""

EN = {
    "時刻不明": "Time unknown",
    "調査時刻の表示": "Survey time display",
    "同日比較では常に時刻を表示します。": "Same-day comparisons always show times.",
    "異日・単日もレイヤ名に時刻を表示": "Always show times in layer names",
    "異日・単日も図に時刻を表示": "Always show times on figures",
    "図には次の作成時に反映します。": "Applies to newly generated figures.",
    "比較順を確認し、逆順なら入れ替えてください。同日は欠測のない重ならない時間帯が必要です。": (
        "Check order and swap if reversed. Same-day surveys need complete, "
        "non-overlapping times."
    ),
    "比較順を確認｜逆順、時刻不明または時間帯の重複があります。": (
        "Check survey order, missing times or overlapping intervals."
    ),

    "水位ExcelのXMLが不正です。DTD・外部参照を含まないXLSXで保存し直してください。": (
        "Invalid water workbook. Save a new XLSX without a DTD or external"
        " worksheet references."
    ),
    "水位Excelのサイズまたは構造が上限を超えています。必要な観測行だけに絞ってください。": (
        "The water workbook exceeds the size or structure limit. Keep only"
        " the required observations."
    ),
    "水位Excelを読むにはQGISのQtまたはdefusedxmlが必要です。": (
        "Reading a water workbook requires Qt in QGIS or defusedxml."
    ),
    "補正設定・時差・観測ファイルを確認してください。": (
        "Check the correction settings, time zone and observation files."
    ),
    "中断": "Cancelled",
    "格子の保存に失敗": "Cannot save grid",
    "格子の確定に失敗": "Cannot commit grid",
    "格子再読込に失敗": "Cannot reopen grid",
    "CSV見出しが重複しています。": "Duplicate CSV headers.",
    "有効なWGS84補正座標がありません。": (
        "No valid corrected WGS84 coordinates."
    ),
    "表示用UTMの適用範囲外または日付変更線付近です。": (
        "Outside the UTM display range or near the date line."
    ),
    "原点は緯度,経度です。": "Enter the origin as latitude,longitude.",
    "入力座標と原点が大きく離れています。": (
        "The input coordinates are too far from the origin."
    ),
    "保存面の領域は変更できません。": "Saved surfaces have a fixed domain.",
    "感度分析は元の測点を指定してください。保存面の比較では再補間しません。": (
        "Use the original points for sensitivity analysis. Saved surfaces"
        " are compared without reinterpolation."
    ),
    "断面解析には元の測点を指定してください。": (
        "Use original points for cross-sections."
    ),
    "単日・暫定": "Single date (provisional)",
    "GIS格子を保存": "Saving GIS grid",
    "支持セルがありません。条件を確認してください。": (
        "No supported cells. Check the settings."
    ),
    "格子境界を診断": "Checking grid boundaries",
    "格子と支持区分が一致しません。": "Grid and support classes disagree.",
    "測線長・間隔が不正です。": "Invalid section length or spacing.",
    "保存先・空き容量を確認してください。": (
        "Check output folder and free space."
    ),
    "同一入力です。": "Identical inputs.",
    "一括解析には水位・水面標高の記録が必要です。": (
        "Batch analysis requires water levels and surface elevations."
    ),
    "保存面の境界方式が未対応、または記録と不一致です。": (
        "Unsupported or inconsistent saved boundary rule."
    ),
    "境界診断に使用できない形状です。外周と除外ポリゴンを確認してください。": (
        "Check the boundary and exclusion polygons before auditing."
    ),
    "境界の交差計算に失敗しました。外周・除外域を確認してください。": (
        "Boundary intersection failed. Check boundary and exclusions."
    ),
    "除外域が外周に収まりません。": (
        "An exclusion extends beyond the boundary."
    ),
    "除外域の結合に失敗しました。": "Cannot merge exclusions.",
    "境界診断の面積が不整合です。": "Inconsistent boundary audit areas.",
    "境界診断と支持面積が不整合です。外周を確認してください。": (
        "Audit and support areas disagree. Check the boundary."
    ),
    "境界方式｜局所EN・中心で採否、1セル全体を集計（面積按分なし）": (
        "Boundary rule｜Local EN, cell centre test, full cell area counted"
    ),
    "境界線上｜": "On the boundary｜",
    "方向を統一（外周線を含め、除外線は除く）": (
        "Standard orientation, outer edge included and exclusion edges"
        " omitted"
    ),
    "従来判定。線上の測点やセル中心は描いた向きで採否が変わる場合があります。": (
        "Legacy rule. Ring direction can affect points and centres exactly"
        " on an edge."
    ),
    "集計範囲のはみ出し｜{0} セル\u3000外周外 {1} m²\u3000除外域内 {2} m²": (
        "Counted overlap｜{0} cells, {1} m² outside, {2} m² in exclusions"
    ),
    "外周内（除外域を除く）｜面積 {0} m²\u3000集計外 {1} m²（未支持を含む）": (
        "Net polygon｜{0} m², uncounted {1} m² including unsupported areas"
    ),
    "はみ出し分の内訳｜堆積 {0}\u3000侵食 {1} m³（集計に含む・中心値で推定）": (
        "Included overlap｜Deposition {0}, erosion {1} m³ estimated at"
        " centres"
    ),
    "先に作業ルートを指定してください。": "Select a working folder first.",
    "穴付き外周はQGIS標準編集をご利用ください。": (
        "Use QGIS editing tools for polygons with holes."
    ),
    "地図で描く": "Draw on map",
    "頂点編集（別名）": "Edit vertices as copy",
    "解除": "Clear",
    "地図CRSが不明です。": "Unknown map CRS.",
    "BathyAssist：右で追加・選択、左ドラッグで移動": (
        "BathyAssist • Right-click to add/select, left-drag to pan"
    ),
    "標準：左で追加・選択、右で確定、中ドラッグで移動": (
        "Standard • Left-click to add/select, right-click to finish,"
        " middle-drag to pan"
    ),
    "描画": "Draw",
    "頂点選択 → 移動先": "Select vertex, then destination",
    "頂点削除": "Delete vertex",
    "最近辺に挿入": "Insert on nearest edge",
    "Enter 確定\u3000Esc 取消\u3000Ctrl+Z 戻す\u3000Ctrl+Y やり直す": (
        "Enter finish   Esc cancel   Ctrl+Z undo   Ctrl+Y redo"
    ),
    "戻す": "Undo",
    "やり直す": "Redo",
    "全消去": "Clear all",
    "取消": "Cancel",
    "確定": "Confirm",
    "頂点 {0}\u3000": "Vertices {0}  ",
    "移動先を指定": "Choose destination",
    "確定可能": "Ready",
    "自己交差・重複・面積を確認": "Check crossings, duplicates and area",
    "頂点不足": "Too few vertices",
    " ／ 外形概算 {0} m²（支持面積とは別）": (
        " / Approx. outline {0} m² (independent of support)"
    ),
    " ／ 面積未評価": " / Area unavailable",
    "地図CRS変更。取消後に再開してください。": (
        "Map CRS changed. Cancel and start again."
    ),
    "3頂点以上が必要です。": "At least three vertices are required.",
    "自己交差・面積を確認し修正してください。": (
        "Correct any self-intersections or zero area."
    ),
    "除外": "Exclusion",
    "対象ファイルが1つある数値フォルダを指定してください。": (
        "Choose a results folder with one matching file."
    ),
    "格子位置・順序・面積が異なります。共通原点で再作成してください。": (
        "Grid location, order or area differs. Rebuild with the same"
        " origin."
    ),
    "非有限値": "Non-finite value",
    "格子が空です。": "Empty grid.",
    "比較元と比較先を選択してください。": "Select both surveys.",
    "対象日": "Survey date",
    "比較元": "Baseline",
    "比較先": "Target",
    "基準未登録": "No datum",
    "根拠あり": "Evidence recorded",
    "根拠未確認": "Unverified",
    "{0}　{1}　{2}　{3}　{4}　参照 {5} m　補正 {6} / 標高欠測 {7} / 利用可 {8}": (
        "{0}  {1}  {2}  {3}  {4}  Ref. {5} m  Corrected {6} / missing"
        " elevation {7} / usable {8}"
    ),
    "：測量方式が違います。面または測線を選び直してください。": (
        " — Survey type mismatch. Check area or transect mode."
    ),
    "：調査日不明または複数日です。01で1日分ずつ登録してください。": (
        " — Missing or multiple dates. Register each date in 01."
    ),
    "：利用可能な補正済み河床標高がありません。02をやり直してください。": (
        " — No usable corrected bed elevations. Repeat 02."
    ),
    "：参照水面の欠落または混在。02の設定を確認してください。": (
        " — Missing or mixed reference levels. Check 02."
    ),
    "：高さ基準未登録。02「高さ基準を後登録」か暫定比較を選択してください。": (
        " — No datum. Register it in 02 or choose a provisional comparison."
    ),
    "：根拠未確認。02で資料を登録するか暫定比較を選択してください。": (
        " — Evidence unverified. Record evidence in 02 or choose"
        " provisional comparison."
    ),
    "比較元が比較先より前になるよう入れ替えてください。同日は単日で確認します。": (
        "Swap the surveys so the baseline comes first. Use single date for"
        " same-day data."
    ),
    "高さ基準不一致。根拠付き基準変換が必要です。単日で確認してください。": (
        "Different datums. A documented transformation is required. View"
        " dates separately."
    ),
    "参照水面が異なります。共通参照で補正し直してください。": (
        "Different reference levels. Reprocess using a common reference."
    ),
    "時差": "UTC offset",
    "GPS原点": "GPS origin",
    "領域判定": "Domain rule",
    "が不一致。共通条件で再処理してください。": (
        " mismatch. Reprocess with common settings."
    ),
    "面比較には外周が必要です。外周を1件選択してください。": (
        "Select one boundary polygon for area comparison."
    ),
    "既存値の基準を資料で確認し、確認済みにチェックしてください。水位・時差・基準の変換には02での再計算が必要です。": (
        "Verify the existing datum against a source and tick the box."
        " Changes to water level, time zone or datum require recalculation"
        " in 02."
    ),
    "鉛直基準名を入力してください。": "Enter a vertical datum name.",
    "基準名・観測所または基準点・出典・確認者を指定してください。": (
        "Enter the datum, station or benchmark, source and verifier."
    ),
    "河床標高または参照が不明です。補正をやり直してください。": (
        "Unknown bed elevation or reference. Repeat correction."
    ),
    "高さ基準を後登録 ｜ 元データ保持": (
        "Register datum later • Keep original data"
    ),
    "補正済み点": "Corrected points",
    "鉛直基準名（m）": "Vertical datum (m)",
    "観測所・基準点": "Station or benchmark",
    "確認資料と該当箇所": "Source and location",
    "確認者": "Verified by",
    "既存の標高値がこの基準の m 値であることを資料で確認済み": (
        "I checked that existing elevations are in metres relative to this"
        " datum"
    ),
    "未確認なら基準名だけで保存できます。確認済みは全項目必須。\n時差・水位・基準変換は02で再計算。確認者情報は端末内専用。": (
        "A name alone is saved as unverified. Verification requires all"
        " fields.\nUse 02 for conversions. Verifier details are for local"
        " use only."
    ),
    "確認済みとして登録（根拠・確認者が必要）": (
        "Register as verified (source and verifier required)"
    ),
    "未確認として登録（比較は暫定）": (
        "Register as unverified (provisional comparison)"
    ),
    "未登録": "Not set",
    "{0} ｜ {1} ｜ 元基準 {2}\u3000{3}\u3000参照 {4} m": (
        "{0} • {1} • Original datum {2}  {3}  Reference {4} m"
    ),
    "確認済みにするには観測所・基準点、確認資料、確認者が必要です。未確認の場合はチェックを外してください。": (
        "Verification requires a station or benchmark, source and verifier."
        " Otherwise clear the checkbox."
    ),
    "作業ルートを選択": "Select working folder",
    "新版として登録（数値変更なし）": (
        "Register new version (keep numeric values)"
    ),
    "4分割図のPNGとPDFを保存しました": "Four-panel PNG and PDF saved",
    "保存先を開く": "Open output folder",
    "保存済みです。レイアウトマネージャーから開いてください。": (
        "Saved. Open from Layout Manager."
    ),
    "標準人工デモ以外は診断できません。": (
        "Only the standard synthetic demo can be diagnosed."
    ),
    "格子数・形状が異なります。": "Grid size or shape differs.",
    "格子線を重ねる": "Show grid lines",
    "同じ解析の補正点を表示": "Show corrected points from this run",
    "連続色（OFFで段階色）": "Continuous colours (off for classes)",
    "階級数": "Classes",
    "連続量の配色を反転": "Reverse continuous palette",
    "不透明度 %": "Opacity %",
    "格子線色": "Grid colour",
    "格子線幅 mm": "Grid width (mm)",
    "河床高 下限 m（空欄は自動）": "Min. bed elevation (m, blank for auto)",
    "河床高 上限 m": "Max. bed elevation (m)",
    "変動 ± m（空欄は自動）": "Change ± m (blank for auto)",
    "格子線色は #455566 のように入力してください。": (
        "Use a colour such as #455566."
    ),
    "河床高の下限・上限を両方指定してください。": (
        "Set both bed elevation limits."
    ),
    "変動範囲は正の有限値です。": (
        "Change range must be positive and finite."
    ),
    "格子セットを01から再登録してください。": (
        "Register the grid set again in 01."
    ),
    "表示 ｜ ": "Display • ",
    "表示ラスタを開けません。": "Cannot open display raster.",
    "表示原点が一致しません。": "Display origins differ.",
    "格子線": "Grid lines",
    "保存格子の表示 ｜ 値・積算は変更しません": (
        "Saved grid display • Values and totals unchanged"
    ),
    "解析": "Analysis",
    "ラスタ表示を適用": "Apply raster display",
    "旧ベクタ9階級に戻す（上の設定は不使用）": (
        "Restore nine vector classes (ignore settings above)"
    ),
    "レイヤ表示 ｜ チェック変更分だけ適用": (
        "Layer visibility • Apply changed boxes only"
    ),
    "河床面": "Bed surface",
    "標高差": "Elevation change",
    "表示ラスタ": "Display raster",
    "生測点": "Raw points",
    "補正済み": "Corrected",
    "軌跡": "Track",
    "候補点": "Candidate points",
    "元候補": "Original candidates",
    "外周・除外": "Boundary and exclusions",
    "確定測線": "Confirmed transects",
    "支持区分": "Support class",
    "変更を適用": "Apply changes",
    "この画面で変更した表示を復元": "Restore visibility changed here",
    "外周未指定の2日比較を選択してください。": (
        "Select a two-date comparison without a boundary."
    ),
    "解析IDが異なります。": "Different run IDs.",
    "両日共通の支持セルなし。測量日・範囲と単日支持図を確認してください。": (
        "No cells supported on both dates. Check survey dates, extent and"
        " daily support maps."
    ),
    "支持マスクが変わりました。再確認してください。": (
        "The support mask changed. Review it again."
    ),
    "日時順・共通参照・高さ基準名と根拠を確認してください。暫定版を保持します。": (
        "Check date order, shared reference, datum and evidence. Keeping"
        " the provisional result."
    ),
    "成果パスを確認してください。": "Check the output path.",
    "コピー中に成果が変更されました。": "Results changed while copying.",
    "観測支持域採用・高さ根拠あり（全河道ではありません）": (
        "Observed support, datum verified (partial channel)"
    ),
    "保存先衝突": "Output conflict",
    "自動領域 ｜ ": "Automatic domain • ",
    "北 ↑": "North ↑",
    "共通 {0} セル　{1} m²　4近傍 {2} 成分　穴 {3} 個\n全成分を保持。河岸・全河道の推定ではありません。": (
        "Shared {0} cells, {1} m², {2} four-connected components, {3}"
        " holes\nAll retained. Banks and full channel extent are not"
        " inferred."
    ),
    "中心で判定し全セル面積を集計。除外域に重なる分 {0} m² を含みます。": (
        "Whole cells counted by centre. Includes {0} m² inside exclusions."
    ),
    "観測支持に基づく解析領域として採用し、別版を保存": (
        "Use observed support as domain and save a new version"
    ),
    "基準名・根拠が未確認です。後登録後に再解析してください。": (
        "Datum or evidence unverified. Register and rerun."
    ),
    "暫定のまま表示": "Keep provisional",
    "2端点の直線を指定してください。": (
        "Use a straight line with two endpoints."
    ),
    "05 ｜ 基準測線の準備": "05 • Prepare reference transects",
    "地図で複数選択": "Select on map",
    "自動検出": "Detect",
    "地図選択 → 一覧": "Map to list",
    "一覧 → 地図": "List to map",
    "作業レイヤを絞る": "Filter layers",
    "全候補に戻す": "All candidates",
    "グループ": "Group",
    "調査日": "Survey date",
    "候補レイヤ": "Candidate layer",
    "長さ m": "Length (m)",
    "方位 °": "Bearing °",
    "元ID": "Source ID",
    "出典": "Source",
    "Ctrlで複数選択。同じ横断位置か地図で確認。GPSの系統誤差は残ります。": (
        "Ctrl for multiple selection. Check locations on the map."
        " Systematic GPS error remains."
    ),
    "調査日等重み": "Equal by date",
    "候補等重み": "Equal by candidate",
    "法線位置中央値（方向は候補等重み）": (
        "Median normal offset, equal weighting for direction"
    ),
    "共通投影区間": "Shared projected span",
    "端点中央値": "Median endpoints",
    "全投影区間（延長注意）": "Full projected span (may extend)",
    "最大法線差 m": "Max. normal offset (m)",
    "最大角度差 °": "Max. angle °",
    "最小共通 / 全投影幅 %": "Min. shared / total span %",
    "平行制約 ｜ 異なる横断位置を別々に維持（解除は戻す）": (
        "Parallel constraint • Keep locations separate (Undo to remove)"
    ),
    "固定方位 °（北から時計回り・空欄は推定）": (
        "Bearing ° clockwise from north (blank for auto)"
    ),
    "新規・統合後のID（空欄は自動）": "New or merged ID (blank for auto)",
    "複数レイヤ一括検出": "Detect across layers",
    "選択候補に上のIDを仮割当": "Assign ID to selected candidates",
    "診断して統合": "Check and merge",
    "地図で新規作成": "Draw on map",
    "端点編集": "Edit endpoints",
    "東 m, 北 m, 中心回転 °（反時計回り）": (
        "East (m), north (m), rotate CCW (°)"
    ),
    "移動・回転": "Move / rotate",
    "反転": "Reverse",
    "選択線を確認し別名確定保存": "Review and save confirmed copy",
    "閉じる": "Close",
    "選択レイヤだけで作業": "Work with selected layers",
    "作業レイヤを選択してください。": "Select working layers.",
    "編集中です。": "Editing in progress.",
    "左選択・中ドラッグ移動": "Left-click to select, middle-drag to pan",
    "右選択・左ドラッグ移動": "Right-click to select, left-drag to pan",
    "\u3000Enter 決定 / Esc 取消": "  Enter accept / Esc cancel",
    "全候補": "All candidates",
    "作業対象限定": "Filtered",
    "\u3000{0} レイヤ ｜ 異なる調査案件を混ぜないでください": (
        "  {0} layers • Keep survey projects separate"
    ),
    "不明": "Unknown",
    "一覧を更新してください。": "Refresh the list.",
    "編集対象を1本選んでください。": "Select one line to edit.",
    "手動・統合候補（未確定）": "Manual / merged candidates (unconfirmed)",
    "編集できません。": "Cannot edit.",
    "端点を確認してください。": "Check endpoints.",
    "BathyAssist 測線": "BathyAssist transects",
    "編集に失敗しました。": "Edit failed.",
    "測線測量だけを複数選択 ｜ 面測量は対象外": (
        "Select transect surveys only • Exclude area surveys"
    ),
    "測線測量であることを確認して検出": (
        "Confirm transect survey and detect"
    ),
    " は面測量です。選択から外してください。": (
        " is an area survey. Deselect it."
    ),
    "処理中または未選択です。": "Busy or no selection.",
    "同一入力が重複しています。": "Duplicate input.",
    "統合後のID欄に横断位置を指定してください。": (
        "Enter the section location in the merged ID field."
    ),
    "提案線（取消で破棄）": "Proposed line (discard on cancel)",
    "プレビュー作成に失敗しました。": "Cannot create preview.",
    "診断と地図プレビュー ｜ 赤紫が提案線": (
        "Review and preview • Proposed line in magenta"
    ),
    "\nGPS精度や点群支持を保証しません。未確定候補として採用しますか？": (
        "\nGPS accuracy and point support are not guaranteed. Accept as a"
        " candidate?"
    ),
    "2本以上を選択してください。": "Select at least two lines.",
    "制約前の候補を選択してください。": (
        "Select candidates without parallel constraints."
    ),
    "編集済み統合線です。元候補から平行化してください。": (
        "Edited merged line. Apply constraints to the original candidates."
    ),
    "統合": "Merge",
    "未評価": "Not assessed",
    "位置別 ｜ 方向修正・中心移動・RMSE 前→後\n": (
        "By location • Angle adjustment, centre shift, RMSE before →"
        " after\n"
    ),
    "平行制約 候補（未確定）": "Parallel candidates (unconfirmed)",
    "平行制約": "Parallel constraint",
    "制約線を追加できません。": "Cannot add constrained line.",
    "進行中の描画を終了してください。": "Finish drawing first.",
    "測線": "Transect",
    "確定する候補を選択してください。": "Select candidates to confirm.",
    "候補コピー失敗": "Cannot copy candidate",
    "確定線の保存先": "Confirmed line destination",
    "指定なし": "None",
    "保存面": "Saved surface",
    "測点": "Points",
    "基準名は詳細で確認": "Check datum details",
    "基準名未登録": "No datum name",
    "基準名登録済・根拠未確認": "Named, unverified",
    "基準確認済": "Datum verified",
    "記録を確認してください": "Check record",
    " 基準要確認": " Check datum",
    "{0}  ｜ {1}件・選択{2}  [{3}]": (
        "{0}  • {1} features, {2} selected  [{3}]"
    ),
    "選択レイヤが削除されました。": "Selected layer removed.",
    "項目": "Item",
    "内容・単位": "Value and units",
    "確認": "Review",
    "内容・単位・測量方式・比較順を確認して実行": (
        "Confirm values, units, survey type and order, then run"
    ),
    "修正に戻る": "Back to edit",
    "調査日｜{0}  {1}": "Survey date｜{0}  {1}",
    "GPS有効｜{0}/{1} ({2})\u3000無効 {3} 件": (
        "Valid GPS｜{0}/{1} ({2}), {3} invalid"
    ),
    "異なるXY｜{0} 点\u3000重複 {1} 行": (
        "Distinct XY｜{0} points, {1} duplicate rows"
    ),
    "時刻不明｜{0} 件": "Unknown time｜{0} rows",
    "品質条件通過｜{0}/{1} 行（外周・孤立判定前）": (
        "Passed QC｜{0}/{1} rows before boundary and isolation tests"
    ),
    "主区分｜": "Primary classes｜",
    "注意｜水位の長い空白内 {0} 行": (
        "Warning｜{0} rows in long water-level gaps"
    ),
    "水深補正・河床高｜未計算": (
        "Corrected depth and bed elevation｜Not calculated"
    ),
    "注意｜水位範囲外 {0} 件": "Warning｜{0} outside water record",
    "水位範囲外等｜{0} 件\u3000要確認 {1} 件（重複あり）": (
        "Outside record, etc.｜{0}, review {1} (may overlap)"
    ),
    "未取得": "Unavailable",
    "参照水面｜{0} m": "Reference level｜{0} m",
    "補正水深あり｜{0}/{1} ({2})\u3000河床高欠測 {3} 件": (
        "Corrected depths｜{0}/{1} ({2}), {3} missing elevations"
    ),
    "線形補間": "Linear interpolation",
    "直前観測値": "Previous reading",
    "時刻のみ": "Time only",
    "登録データ": "Registered data",
    "調査日｜{0}\u3000測量方式｜{1}\u3000水位｜{2}": (
        "Survey date｜{0}   Method • {1}   Water level • {2}"
    ),
    "処理時間｜{0} 秒\u3000高さ基準｜{1}\u3000{2}": (
        "Elapsed time｜{0} s   Datum • {1}   {2}"
    ),
    "確定断面比較には02で基準名と根拠を登録してください。": (
        "Register a datum and evidence in 02 before confirmed comparison."
    ),
    "確定断面比較には02で確認根拠を登録してください。": (
        "Record evidence in 02 before confirmed comparison."
    ),
    "未確認": "Unverified",
    "許可": "Allowed",
    "欠測": "Missing",
    "時差｜{0}\u3000根拠 {1}\u3000(0,0) {2}": (
        "Time zone｜{0}   Evidence {1}   (0,0) {2}"
    ),
    "元": "Baseline",
    "先": "Target",
    "共通": "Common",
    "の支持領域｜{0} 成分（4近傍・削除なし）": (
        " support｜{0} components (4-connected, all retained)"
    ),
    "\u3000参照水面 {0} m": "  Reference level {0} m",
    "比較不能（共通支持なし）": "Cannot compare (no shared support)",
    "共通支持 {0} m²\u3000堆積 {1}\u3000侵食 {2}\u3000差引 {3} m³": (
        "Shared {0} m²   Deposition {1}   Erosion {2}   Net {3} m³"
    ),
    "注意\u3000除外・無効行または絶対標高の欠測があります。": (
        "Warning • Excluded or invalid rows, or missing absolute"
        " elevations."
    ),
    "生測深点を追加": "Add raw soundings",
    "水位観測表を追加": "Add water-level records",
    "取り込む前に、どの項目も選び直せます。": (
        "You can change any selection before importing."
    ),
    "保存先": "Output folder",
    "原本を選択": "Select source",
    "選択…": "Browse…",
    "生測深 CSV": "Raw soundings CSV",
    "水位表 XLSX": "Water levels XLSX",
    "現地時差": "Local UTC offset",
    "面測量": "Area survey",
    "測線測量": "Transect survey",
    "測量方式": "Survey type",
    "実座標として許可": "Allow as real coordinates",
    "緯度・経度が両方0": "Zero latitude and longitude",
    "登録後に生測点範囲にズーム": "Zoom to raw points after import",
    "原本ファイルを選び直してください。": "Select the source file again.",
    "保存先と現地時差を指定してください。": (
        "Set the output folder and UTC offset."
    ),
    "キャンセル": "Cancel",
    "取り込む": "Import",
    "人工デモの area フォルダを選択（旧版も可）": (
        "Select the synthetic demo area folder (older versions accepted)"
    ),
    "人工デモの旧版基準との差 ｜ cell_ids は 1e-9 m 超": (
        "Difference from demo baseline • cell_ids exceed 1e-9 m"
    ),
    "取込完了": "Import complete",
    "{0}\u3000{1}件\u3000標高あり {2}\u3000間隔（秒）{3}": (
        "{0}   {1} records   Elevation present {2}   Interval (s) {3}"
    ),
    "過去の成果を再登録": "Reopen saved results",
    "BathyAssist ｜ 保存済みレイヤ": "BathyAssist • Saved layers",
    "対象レイヤ": "Input layer",
    "または測線CSV（JST）": "Or transect CSV (JST)",
    "直接CSVの (0°,0°) を有効とする": "Allow (0°,0°) in direct CSV",
    "ファイル選択": "Choose file",
    "測線データ": "Transect data",
    "解像度 dpi": "Resolution (dpi)",
    "WGS84の (0°,0°) を許可": "Allow WGS84 (0°,0°)",
    "点のジオメトリを WGS84 に変換。全地物・m・UNIXミリ秒。空欄の品質は有効扱いしません。": (
        "All points converted to WGS84. Use metres and Unix milliseconds."
        " Blank quality flags fail QC."
    ),
    "次へ": "Next",
    "入力は1つだけ指定してください。": "Provide a single input.",
    "面測量として登録されたデータです。測線測量の点を選択してください。": (
        "Registered as area survey. Select transect points."
    ),
    "面測量は対象外です。": "Area surveys are ineligible.",
    "測線測量の確認": "Confirm transect survey",
    "WGS84・単一調査の測線データですか？ 面測量には使用しません。全行を使用します。": (
        "One WGS84 transect survey? All rows will be used. Exclude area"
        " surveys."
    ),
    "対象レイヤを選択してください。": "Select an input layer.",
    "取込先": "Import folder",
    "割当と品質を確認": "Review mapping and quality",
    "\n時差 +09:00、m、品質列は旧版規約（有効1、要確認0、範囲内in_range）": (
        "\nUTC+09:00, metres, legacy flags (valid 1, review 0, coverage"
        " in_range)"
    ),
    "調査・処理概要": "Survey and processing summary",
    "作図完了": "Figures ready",
    "数値保存済み。地図登録失敗。01で再登録できます。\n{0}\n{1}": (
        "Results saved. Map registration failed. Reopen in 01.\n{0}\n{1}"
    ),
    "数値は保存済み。06で表示を再設定できます。{0}": (
        "Results saved. Reset the display in 06. {0}"
    ),
    "BathyAssist ｜ 数値保存完了": "BathyAssist • Results saved",
    "登録 {0} レイヤ\u3000{1}\n\n": "Registered {0} layers   {1}\n\n",
    "04 河床変動解析へ": "04 Analyse bed change",
    "03 河床標高図を作成": "03 Map bed elevation",
    "06 4分割図を作成": "06 Create four-panel map",
    "06 横断面図を作成": "06 Create cross-sections",
    "閉じて地図を確認": "Close and view map",
    "生CSV 5列 ｜ WGS84・m・℃・UNIXミリ秒": (
        "Five-column CSV • WGS84, m, °C, Unix milliseconds"
    ),
    "全件使用（選択は無視）｜ WGS84・m ｜ 先 − 元、正が堆積": (
        "All rows (selection ignored) • WGS84, m • Target − baseline,"
        " positive for deposition"
    ),
    "数値保存完了画面から引継ぎ ｜ 日付と比較順を確認してください。": (
        "From saved results • Check dates and order."
    ),
    "比較元 / 単日": "Baseline / single date",
    "（任意）": " (optional)",
    "または生CSV": "Or raw CSV",
    "または全件CSV": "Or full CSV",
    "比較元 ⇄ 比較先": "Baseline ⇄ Target",
    "水位観測表": "Water-level records",
    "または水位Excel": "Or water-level Excel file",
    "水位補正": "Water-level correction",
    "Excel空欄の場合は時刻整形のみ。補正済み点は作成しません。": (
        "Leave Excel blank for timestamp formatting only. No corrected"
        " points will be created."
    ),
    "現地時差（取得日・Excel）": "UTC offset (dates and Excel)",
    "(0°, 0°) を実座標として許可（直接入力のみ。登録済みは設定を継承）": (
        "Allow (0°, 0°) for direct inputs. Registered inputs retain their"
        " setting."
    ),
    "共通の高さ基準名": "Shared vertical datum",
    "確認根拠（空欄は暫定）": "Evidence (blank for provisional)",
    "詳細設定": "Advanced",
    "確定測線（全線）": "Confirmed transects (all)",
    "外周（空欄は自動支持）": "Boundary (blank for auto support)",
    "除外（1件選択）": "Exclusion (select one)",
    "外周": "Boundary",
    "外周内だけで孤立を再判定（新方式・既定は全点で判定）": (
        "Recheck isolated points inside the boundary only (default uses all"
        " points)"
    ),
    "補間": "Interpolation",
    "格子幅 m": "Cell size (m)",
    "積算閾値 m": "Volume threshold (m)",
    "原点緯度 °（空欄は自動）": "Origin latitude ° (blank for auto)",
    "原点経度 °": "Origin longitude °",
    "最大辺 m": "Max. edge (m)",
    "近傍半径 m": "Search radius (m)",
    "IDW指数": "IDW power",
    "最大近傍数 k": "Max. neighbours k",
    "孤立距離 m": "Isolation distance (m)",
    "格子シフト m": "Grid shift (m)",
    "孤立距離0でOFF。未支持域に標高を外挿しません。": (
        "Zero disables isolation. Elevation is never extrapolated beyond"
        " support."
    ),
    "境界判定を統一（向き・微小な座標誤差を考慮）": (
        "Standardise boundary tests (orientation and rounding)"
    ),
    "面解析のみ。反時計回りにそろえて外周線を含め、除外線は除きます。交差の接触許容差は 5 nm。既定は従来の入力順です。": (
        "Area analysis only. Rings run counterclockwise. Include outer"
        " edges and omit exclusion edges. Contact tolerance 5 nm. Default"
        " keeps input order."
    ),
    "感度分析": "Sensitivity analysis",
    "時計加算 秒": "Clock offset (s)",
    "喫水加算 m": "Draft offset (m)",
    "音速補正": "Sound speed correction",
    "塩分 PSU": "Salinity (PSU)",
    "基準音速 m/s": "Reference speed (m/s)",
    "結果にズーム": "Zoom to results",
    "成功後に使用した入力点を隠す（06で復元）": (
        "Hide input points on success (restore in 06)"
    ),
    "表示設定 ｜ ラスタ（格子値を保持）": (
        "Raster display • Preserves grid values"
    ),
    "入力概要を確認 → 実行": "Review inputs → Run",
    " の範囲を確認してください。有限値を入力し、幅・半径・辺・指数は正、近傍数は3～64の整数です。": (
        " is out of range. Use finite values, positive widths, radii, edges"
        " and powers, and 3–64 neighbours."
    ),
    "保存先を指定してください。": "Select the output folder.",
    "時差を指定してください。": "Enter the UTC offset.",
    "河床面には面測量が必要です。": (
        "A bed surface requires an area survey."
    ),
    "測線測量として登録されたデータです。": (
        "Registered as a transect survey."
    ),
    "入力レイヤまたはCSVを選択してください。": (
        "Select an input layer or CSV."
    ),
    "CSVが見つかりません。": "CSV not found.",
    "登録された測量方式と指定が異なります。": (
        "The chosen survey type differs from the registered type."
    ),
    "登録された時差が異なります。": "Registered UTC offsets differ.",
    "高さ基準名が一致しません。": "Vertical datum names differ.",
    "GPS原点設定が異なります。別々に処理してください。": (
        "Different GPS origin policies. Process separately."
    ),
    "確認根拠が異なります。": "Verification sources differ.",
    "基準名のみの測点です。根拠欄を空にして暫定比較するか、02で確認済みとして登録してください。": (
        "Datum name only. Clear evidence for provisional comparison or"
        " verify in 02."
    ),
    "基準名が必要です。": "A datum name is required.",
    "\u3000時差 {0}\u3000高さ基準 {1}\u3000単位 m": (
        "  UTC offset {0}   Datum {1}   Units m"
    ),
    "GPS (0°,0°)｜{0}\u3000確認根拠 {1}": "GPS (0°,0°)｜{0}   Evidence {1}",
    "塩分0～45、基準音速は正値です。": (
        "Use salinity 0–45 and positive reference speed."
    ),
    "水位表の登録時差と入力時差が異なります。": (
        "The water record has a different UTC offset."
    ),
    "あり": "Yes",
    "なし": "No",
    "{0}\u3000{1}\u3000{2}件\u3000標高{3}\n{4}\u3000間隔 {5} ～ {6} 秒（長い空白に注意）": (
        "{0}   {1}   {2} rows   Elevation {3}\n{4}   Interval {5}–{6} s"
        " (check long gaps)"
    ),
    "時刻整形のみ。水位補正なし": (
        "Format timestamps only, no water correction"
    ),
    "一括解析には水面標高が必要です。": (
        "Batch analysis requires water surface elevations."
    ),
    "代表間隔｜{0} 分\u3000中央値の1.5倍超 {1} 区間": (
        "Typical interval｜{0} min, {1} intervals exceed 1.5× median"
    ),
    "注意｜長い間隔でも従来の補正方式を適用します。観測表を確認してください。": (
        "Warning｜Standard correction also spans long gaps. Check"
        " water-level records."
    ),
    "同一データです。": "Identical data.",
    "元\u3000": "Baseline  ",
    "先\u3000": "Target  ",
    "補正前のため補正水深・河床高の件数は未集計。有効はGPSと正水深。": (
        "Before correction. Counts require valid GPS and positive depth."
        " Corrected depths and elevations pending."
    ),
    "参照水面が不明または不一致です。": (
        "Missing or inconsistent reference level."
    ),
    "保存面2枚を選び、領域の指定を解除してください。": (
        "Select two saved surfaces and clear the domain selection."
    ),
    "指定外周": "User boundary",
    "自動支持": "Automatic support",
    "保存面から継承｜原点 {0}\u3000{1}\u3000除外 {2} 件\u3000格子シフト {3} m": (
        "Saved settings｜Origin {0}   {1}   Exclusions {2}   Shift {3} m"
    ),
    "今回の積算閾値｜{0} m（保存時は元 {1} m、先 {2} m）\u3000再補間なし、感度分析なし": (
        "Current threshold｜{0} m (saved baseline {1} m, target {2} m). No"
        " reinterpolation or sensitivity analysis."
    ),
    "領域内再判定には外周が必要です。": (
        "The inside-only test requires a boundary."
    ),
    "k は整数です。": "k must be an integer.",
    "領域内判定": "Inside domain",
    "従来判定": "Legacy",
    "自動・除外あり": "Automatic with exclusions",
    "自動": "Automatic",
    "補間｜{0}　格子 {1} m　積算閾値 {2} m　孤立 {3} m　{4}\n範囲｜{5}　辺 {6} m　半径 {7} m": (
        "Interpolation｜{0}   Cell {1} m   Threshold {2} m   Isolation {3}"
        " m   {4}\nExtent｜{5}   Edge {6} m   Radius {7} m"
    ),
    "\n差分は先 − 元。領域・基準・根拠の不足時は暫定。": (
        "\nTarget minus baseline. Provisional if domain, datum or evidence"
        " is missing."
    ),
    "IDW｜指数 {0}\u3000最大近傍数 {1}": (
        "IDW｜Power {0}   Max. neighbours {1}"
    ),
    "比較元から自動": "From baseline",
    "今回の設定｜原点 {0}\u3000格子シフト {1} m\u3000感度分析 {2}": (
        "Run settings｜Origin {0}   Shift {1} m   Sensitivity analysis {2}"
    ),
    "境界方式｜局所EN・中心で採否、セル全体を積算。外周外・除外域に一部重なる場合があります。": (
        "Boundary rule｜Local EN cell centres. Full cells can overlap"
        " exclusions or extend past the boundary."
    ),
    "反時計回りに統一。外周線を含め、除外線は除く。接触許容差 5 nm。": (
        "Counterclockwise. Include outer edges and omit exclusion edges."
        " Contact tolerance 5 nm."
    ),
    "日付を確認｜比較元が比較先より前ではありません。差分は先 − 元です。必要なら修正に戻り交換してください。": (
        "Check dates｜Baseline is not earlier. Change is target minus"
        " baseline. Go back to swap if needed."
    ),
    "連続色": "Continuous",
    "階級": " classes",
    "表示": "Show",
    "非表示": "Hide",
    "表示専用｜{0}\u3000不透明度 {1}%\u3000格子線 {2}\u3000ズーム {3}": (
        "Display only｜{0}   Opacity {1}%   Grid {2}   Zoom {3}"
    ),
    "注意\u3000取得時刻の欠測あり。日付は時刻のある行のみで判定。": (
        "Warning • Survey dates use only rows with valid times."
    ),
    "全件概要 ｜ WGS84・選択にかかわらず全測点": (
        "Input summary • WGS84, all points regardless of selection"
    ),
    "方式未確認": "Survey type unknown",
    "無効なレイヤです。01で元の成果を再登録してください。": (
        "Invalid layer. Register original results again in 01."
    ),
    " は編集中です。編集内容を確認し、保存または取消して編集を終了してください。": (
        " is being edited. Review, save or discard edits and stop editing."
    ),
    " のフィルタを解除してください。": (
        " has an active filter. Clear it first."
    ),
    " の座標参照系を元資料で確認してください。": (
        " needs CRS verification against the source."
    ),
    "manifest.json が見つかりません。01から再登録してください。": (
        "Missing manifest.json. Register again in 01."
    ),
    "成果IDまたはCRSが異なります。": "Run ID or CRS mismatch.",
    "レイヤの保存元が異なります。": "Layer source mismatch.",
    "元レイヤと異なります。": "Different original layer.",
    "補正済み点または河床面を指定してください。": (
        "Select corrected points or a bed surface."
    ),
    " 補正済み測点 ": " corrected points ",
    "点レイヤの登録失敗": "Cannot register point layer",
    "水深無効": "Invalid depth",
    "水位対象外": "Outside water record",
    "要確認": "Review",
    "通常": "Normal",
    "01 から解析フォルダを再登録してください。": (
        "Reopen the analysis folder in 01."
    ),
    "異なる解析結果が混在しています。": "Mixed analysis results.",
    "05 の断面解析結果を指定してください。": (
        "Select cross-section results from 05."
    ),
    "保存先名が重複しました。再実行してください。": (
        "Duplicate output name. Try again."
    ),
    "除外領域は穴なし1件を選択してください。": (
        "Select one exclusion without holes."
    ),
    "除外ポリゴン内の穴には未対応です。": (
        "Holes in exclusion polygons are unsupported."
    ),
    "外周と除外領域の交差・重複を確認してください。": (
        "Check intersections and overlaps between boundary and exclusions."
    ),
    "点レイヤと品質・標高・参照・行IDの割当が必要です。": (
        "Choose points and map quality, elevation, reference and row ID"
        " fields."
    ),
    "単一の有効点が必要です。": "A valid single point is required.",
    "緯度経度を確認してください。": "Check latitude and longitude.",
    "取込レイヤのリンク・編集・フィルタを確認してください。": (
        "Check imported layer links, edits and filters."
    ),
    "元データとの対応が切れています。": "Source link broken.",
    "測点CRSが変更されました。": "The point CRS has changed.",
    " 生測深点": " raw soundings",
    " 水位観測": " water levels",
    "GISレイヤを読み込めません。保存先 ": (
        "Cannot load GIS layer. Output folder "
    ),
    "有効な地物とCRSを確認してください。": (
        "Check feature validity and CRS."
    ),
    "ポリゴンレイヤを指定してください。": "Select a polygon layer.",
    "現在の選択は{0}件です。地図で対象ポリゴンを1件だけ選択し、再試行してください。": (
        "{0} selected. Select one polygon on the map and retry."
    ),
    "ポリゴンが不正です。": "Invalid polygon.",
    "単一の外周を選択してください。": "Select a single boundary.",
    "BathyAssist 候補（未確認）": "BathyAssist candidates (unconfirmed)",
    "記録順の軌跡（移動を含む）": "Recorded track (includes transit)",
    "測線の登録失敗。属性長と座標を確認してください。": (
        "Cannot register line. Check attribute lengths and coordinates."
    ),
    "編集中の候補線を選択してください。": (
        "Select a candidate in edit mode."
    ),
    "A/B反転": "Swap A/B",
    "反転できません。": "Cannot reverse.",
    "保存済みの確定線を選択してください。": (
        "Select a saved, confirmed line."
    ),
    "未確定または端点が不正です。": (
        "Unconfirmed line or invalid endpoints."
    ),
    "無効なIDです。": "Invalid ID.",
    "測線IDの重複・空レイヤを確認してください。": (
        "Check for duplicate IDs or an empty layer."
    ),
    "確定測線レイヤを選択してください。": (
        "Select a confirmed transect layer."
    ),
    "測線を複製できません。": "Cannot copy transect.",
    "候補レイヤを選択してください。": "Select a candidate layer.",
    "測線の名称と確定": "Name and confirm transects",
    "位置・向きと移動軌跡の混入を確認し、測線名を入力してください。": (
        "Check position, direction and transit segments, then enter names."
    ),
    "候補・地物番号": "Candidate / feature ID",
    "測線名": "Transect name",
    "手動": "Manual",
    "上から XS001、XS002… に振り直す": "Renumber from XS001, XS002…",
    "名称を決めて保存先へ": "Accept names and select folder",
    "{0}行目の名称は1～64文字。先頭の = + - @ は使用できません。": (
        "Row {0} needs 1–64 characters. Avoid = + - @ at the start."
    ),
    "{0}行目の名称が重複しています。": "Duplicate name on row {0}.",
    "確定する候補を明示的に選択してください。": (
        "Select the candidates to confirm."
    ),
    "選択が変更されました。": "Selection changed.",
    "各測線は異なる2端点で指定してください。": (
        "Each line needs two distinct endpoints."
    ),
    "測線IDの先頭記号を変更してください。": (
        "Change the first character of the transect ID."
    ),
    "測線ID重複": "Duplicate transect ID",
    "確定線が極端に短いか不正です。": (
        "Confirmed line is too short or invalid."
    ),
    "確定線を登録できません。": "Cannot register confirmed line.",
    "測線がありません。": "No transects.",
    "BathyAssist 確定測線": "BathyAssist confirmed transects",
    "確定測線 ｜ ": "Confirmed transects • ",
    "直線レイヤを選択してください。": "Select a straight line layer.",
    "単一の直線が必要です。": "A single straight line is required.",
    "直線は2端点で指定してください。": (
        "Define the line with two endpoints."
    ),
    "未確定候補を選択してください。": "Select unconfirmed candidates.",
    "2端点で保存してください。": "Save with two endpoints.",
    "候補なし": "No candidates",
    "候補ファイルが不正です。": "Invalid candidate file.",
    "候補座標が不正です。": "Invalid candidate coordinates.",
    "候補の追加に失敗": "Cannot add candidate",
    "異なる元候補を2本以上選択してください。統合済みの線は再統合できません。": (
        "Select at least two distinct originals. Merged lines cannot be"
        " merged again."
    ),
    "測線グループが異なります。": "Different transect groups.",
    "調査日不明。日を確認するか候補等重みを選択してください。": (
        "Unknown date. Check dates or weight candidates equally."
    ),
    "距離・角度・重複率を確認してください。": (
        "Check distance, angle and overlap."
    ),
    "端点が不正です。": "Invalid endpoints.",
    "極短測線です。": "Transect too short.",
    "統合保留。次の条件と許容値を確認してください。\n": (
        "Merge on hold. Check conditions and tolerances.\n"
    ),
    "適合": "Pass",
    "保留": "Hold",
    "中心法線差 m": "Normal offset at centre (m)",
    "重複率": "Overlap ratio",
    "2横断位置以上を指定し、重複出典を外してください。": (
        "Use at least two locations and remove duplicate sources."
    ),
    "端点または長さが不正です。": "Invalid endpoints or length.",
    "軸の方向が不定です。対象グループを確認してください。": (
        "Ambiguous axis direction. Check groups."
    ),
    "計画方位は0°以上360°未満です。": (
        "Use a bearing from 0° up to but excluding 360°."
    ),
    " 制約後の支持または方向が不適切です。\n": (
        " has insufficient support or inconsistent direction after"
        " constraint.\n"
    ),
    "別グループがほぼ同位置（1 cm未満）です。対応を確認してください。": (
        "Different groups are less than 1 cm apart. Check matching."
    ),
    "01 データの取り込み": "01 Import data",
    "補正済み全件CSV": "Full corrected CSV",
    "既存の点を割当・取込": "Map and import existing points",
    "解析フォルダを再登録": "Reopen analysis folder",
    "02 水位補正": "02 Water-level correction",
    "生CSVと水位Excelを確認・補正": (
        "Review and correct soundings with water levels"
    ),
    "高さ基準を後登録": "Register vertical datum later",
    "補正結果を確認": "Review correction",
    "03 水深図・河床標高図の作成": "03 Depth and bed elevation maps",
    "河床標高図の作成（1回分の調査）": "Bed elevation map (one survey)",
    "04 面的河床変動解析": "04 Analyse bed change",
    "解析ポリゴンを描く": "Draw analysis boundary",
    "測点・保存面から比較／閾値変更": (
        "Compare points or saved surfaces / change threshold"
    ),
    "05 横断面解析": "05 Cross-sections",
    "測線の選択・統合・編集": "Select, merge and edit transects",
    "研究断面・単日と比較": "Research profiles • Single date or comparison",
    "測線候補を検出": "Detect transect candidates",
    "手動測線を追加": "Draw transects manually",
    "選択候補を反転": "Reverse selected candidates",
    "初期候補を再表示": "Restore initial candidates",
    "未確定候補を保存": "Save unconfirmed candidates",
    "保存候補を再開": "Resume saved candidates",
    "既存直線を候補に複製": "Copy straight lines as candidates",
    "選択候補を確定・別名保存": "Confirm selected candidates and save as",
    "確定測線を改名・別名保存": "Rename confirmed transects and save as",
    "確定線から断面標本を計算": "Sample confirmed transects",
    "06 成果物の作成": "06 Create outputs",
    "レイヤ表示・復元": "Layer visibility and restore",
    "表示のみ変更（格子・測点・ラスタ）": (
        "Display settings (grid, points and raster)"
    ),
    "旧結果比較（端末内のみ）": "Compare legacy results (local only)",
    "入力点の表示を復元": "Restore input points",
    "地形ラスタ・等値線・飛び地・配色": (
        "Raster, contours, components and colours"
    ),
    "4分割図・PNG・PDF": "Four-panel map, PNG and PDF",
    "横断面図": "Cross-section figure",
    "07 一括解析": "07 Batch analysis",
    "生CSV → 補正 → 面的解析": "Raw CSV → Correction → Area analysis",
    "人工デモ": "Synthetic demo",
    "人工デモの差を診断": "Diagnose demo differences",
    "処理を中断": "Cancel processing",
    "BathyAssist について": "About BathyAssist",
    "描画または処理を終えてから開始してください。": (
        "Finish drawing or processing first."
    ),
    "BathyAssist for QGIS  0.22.0-dev4\nAuthor: Ryuna Abe\nDevelopment "
    "assistance: ChatGPT (OpenAI)\nExperimental | 研究用・個別対応の保証なし\nQGIS {0}  ｜"
    "  Qt {1}  ｜  PyQt {2}\nCore 0.2.9-beta  /  測深補正 3.1.16・3.1.19\n"
    "研究用試作版。基準・支持範囲と除外点を確認してください。": (
        "BathyAssist for QGIS  0.22.0-dev4\nAuthor: Ryuna Abe\nDevelopment"
        " assistance: ChatGPT (OpenAI)\nExperimental • Research use."
        " Individual support is not guaranteed.\nQGIS {0}  •  Qt {1}  • "
        " PyQt {2}\nCore 0.2.9-beta  /  Depth correction 3.1.16 and"
        " 3.1.19\nResearch prototype. Verify datum, support and excluded"
        " points."
    ),
    "描画をEnterで確定するか Esc で取り消してください。": (
        "Press Enter to finish drawing or Esc to cancel."
    ),
    "解析実行中です。": "Analysis in progress.",
    "旧結果 ｜ metadata.json と grid.csv のフォルダ": (
        "Legacy folder with metadata.json and grid.csv"
    ),
    "今回結果 ｜ area フォルダ": "Current area folder",
    "端末内専用 ｜ 今回 − 旧。条件相違時は参考値": (
        "Local only • Current minus previous. Indicative when settings"
        " differ."
    ),
    "人工デモの保存先（実際の調査結果ではありません）": (
        "Synthetic demo output (simulated data)"
    ),
    "BathyAssist 外周（描画後に1件選択）": (
        "BathyAssist boundary (select one after drawing)"
    ),
    "改名した確定線の保存先（元の測線は保持）": (
        "Save renamed transects (keep originals)"
    ),
    "候補の保存先": "Save candidates to",
    "未確定で保存": "Save unconfirmed",
    "候補を開く": "Open candidates",
    "候補 (candidates_*.json)": "Candidates (candidates_*.json)",
    "検出時の候補レイヤを選択してください。": (
        "Select the original detection layer."
    ),
    " ｜ 未確認の候補": " • Unconfirmed candidates",
    "半径 {0} m・半径80/100/120%で {1} 本。検出 {2} 本。軌跡は行順で時刻順未保証。移動軌跡・近接線の誤検出を確認し、"
    "頂点ツール等で修正してください。": (
        "Radius {0} m, counts at 80/100/120% {1}. Detected {2}. Tracks"
        " follow file order, which may differ from time order. Check for"
        " transit segments and nearby lines. Edit vertices as needed."
    ),
    "GeoPackageを開けません。": "Cannot open GeoPackage.",
    "派生": "Derived",
    "派生 ": "Derived ",
    "河床変動 ": "Bed change ",
    "比較元  ": "Baseline  ",
    "比較先  ": "Target  ",
    "河床変動\u3000比較先 − 比較元": "Bed change • Target − baseline",
    "補間の支持区分": "Interpolation support",
    "河床変動  /  ": "Bed change  /  ",
    "青＝堆積\u3000赤＝侵食": "Blue deposition, red erosion",
    "赤＝堆積\u3000青＝侵食": "Red deposition, blue erosion",
    "河床標高 m　{0}　{1}　格子 {2} m　積算閾値 ±{3} m　色は閾値適用前　{4}": (
        "Bed elevation (m)   {0}   {1}   Cell {2} m   Threshold ±{3} m  "
        " Colours before threshold   {4}"
    ),
    "\u3000範囲外は端色\u3000": " • Range clipped • Opacity ",
    "共通支持なし": "No shared support",
    "堆積": "Deposition",
    "侵食": "Erosion",
    "差引": "Net",
    "    共通支持 {0} m²": "    Shared area {0} m²",
    "北が上 ｜ ": "North up • ",
    " ｜ 局所EN・セル中心判定、採用セルは全体を積算 ｜ 白抜きは未支持・領域外": (
        " • Local EN, full cells by centre • White outside or unsupported"
    ),
    " ｜ 外周外・除外域を含む分 {0} m²": " • Overlap {0} m²",
    " ｜ 境界方向統一": " • Standard edges",
    " ｜ 従来判定": " • Legacy edges",
    "図の書出に失敗しました。": "Figure export failed.",
    "レイアウト名が重複しています。": "Duplicate layout name.",
    "{0}\u3000河床標高 (m)  ｜  {1}\u3000{2}": (
        "{0}   Bed elevation (m)  •  {1}   {2}"
    ),
    "比較先（破線）": "Target (dashed)",
    "比較元（実線）": "Baseline (solid)",
    "A から B への距離 (m)　｜　縦横別縮尺　｜　空白は未支持　｜　各標本位置で面を評価": (
        "Distance A to B (m) • Independent scales • Gaps lack support •"
        " Surface sampled at each position"
    ),
    "支持された標本がありません": "No supported samples",
    "横断図の保存に失敗しました。": "Cannot save cross-section.",
    "{0} は {1}～{2} の": "{0} must be in [{1}, {2}] as a ",
    "整数": "whole number",
    "有限値": "finite number",
    "で入力してください。": ".",
    "共通の支持辺がありません。単日で支持を確認してください。": (
        "No shared supported edges. Check single-date support."
    ),
    "ビン幅・間隔が狭すぎます。測線を分割するか間隔を広げてください。": (
        "Bins or spacing too small. Split the line or increase spacing."
    ),
    "測線長または標本数を確認してください。": (
        "Check transect length or sample count."
    ),
    "暫定比較には同じ単位の補正済み河床標高が必要です。": (
        "Provisional comparison requires corrected bed elevations in"
        " matching units."
    ),
    "軌跡判定により比較保留。単日で支持を確認してください。": (
        "Track checks prevent comparison. Check individual dates."
    ),
    "共通支持なし。単日で確認してください。": (
        "No shared support. Check each date."
    ),
    "暫定比較・基準未確定\u3000断面積は算定不可": (
        "Provisional • Datum unverified, area unavailable"
    ),
    "共通支持のない測線があります。対象セットと単日図を確認してください。": (
        "Some transects lack shared support. Check selection and"
        " single-date plots."
    ),
    "領域未採用。手動外周または暫定比較を選択できます。": (
        "Domain not accepted. Use a boundary or provisional comparison."
    ),
    "河道領域未指定": "Channel domain unspecified",
    "比較元または比較先を表示してください。": (
        "Show the baseline, target or both."
    ),
    " 比較表示を解除して単日図を確認してください。": (
        " Hide comparison and check each date."
    ),
    "基準水面が異なります。河床標高表示を選択してください。": (
        "Different reference levels. Choose bed elevation."
    ),
    "直接測線": "Direct transect",
    "面測量 ": "Area survey ",
    "暫定比較 ／ 高さ基準未確認 ／ 正式な断面積算定不可": (
        "Provisional / Datum unverified / No formal area calculation"
    ),
    "【暫定】": "[Provisional] ",
    "単日断面": "Single-date profile",
    "比較元のみ": "Baseline only",
    "比較先のみ": "Target only",
    "保存対象の測線を選択してください。": "Select transects to save.",
    "暫定比較のみです。": "Provisional comparison only.",
    "PREVIEW_{0}_暫定比較_高さ基準未確認_正式な断面積算定不可": (
        "PREVIEW_{0}_provisional_unverified_datum_no_formal_area"
    ),
    "高さ基準未確認・積算禁止": "Datum unverified. Do not integrate.",
    "暫定比較は画面表示専用です。": (
        "Provisional comparison is for display only."
    ),
    "研究断面 ｜ 計算と表示": "Research profiles • Calculate and display",
    "入力・解析": "Inputs and analysis",
    "表示・保存": "Display and save",
    "単日": "Single date",
    "暫定比較（参考図のみ）": "Provisional comparison (figures only)",
    "確定比較": "Confirmed comparison",
    "解析区分": "Analysis mode",
    "面測量 TIN": "Area TIN",
    "面測量 IDW": "Area IDW",
    "測線直接": "Direct transect",
    "空欄は対象日の自動原点": "Blank for automatic origin on target date",
    "比較元（早い日）": "Baseline (earlier)",
    "比較先・単日対象": "Target / single date",
    "除外（選択1件）": "Exclusion (select one)",
    "方式": "Method",
    "原点 緯度,経度": "Origin lat,lon",
    "間隔 m": "Spacing (m)",
    "ビン幅 m": "Bin width (m)",
    "帯半幅 m": "Half-width (m)",
    "最大欠測幅 m": "Max. gap (m)",
    "半径 m": "Radius (m)",
    "近傍数": "Neighbours",
    "直接方式で軌跡選別": "Filter tracks for direct transects",
    "縦軸": "Vertical axis",
    "折れ点（−1 全点）": "Vertices (−1 all)",
    "鉛直倍率": "Vertical exaggeration",
    "比較元を表示": "Show baseline",
    "比較先を表示": "Show target",
    "堆積・侵食": "Deposition / erosion",
    "近傍実測点": "Nearby observations",
    "IQR（中央50%・精度ではありません）": "IQR (middle 50%, not accuracy)",
    "計算断面": "computed profile",
    "表示折れ線": "Display polyline",
    "基準水面": "Reference level",
    "共通軸": "Shared axes",
    "入力を選択し「計算」を押してください。": (
        "Select inputs and click Calculate."
    ),
    "画面に合わせる": "Fit to window",
    "拡大": "Zoom",
    "選択保存用 Ctrl": "Select to save (Ctrl)",
    "軸・画質": "Axes and quality",
    "横軸 最小,最大": "X min,max",
    "縦軸 最小,最大": "Y min,max",
    "横目盛 m": "X tick (m)",
    "縦目盛 m": "Y tick (m)",
    "幅 inch": "Width (in)",
    "高さ inch": "Height (in)",
    "保存 dpi": "Export dpi",
    "軸の空欄は自動。倍率欄は「自動」も可。": (
        "Blank axes are automatic. Use Automatic for exaggeration."
    ),
    "比較先・単日対象を選択してください。": (
        "Select a target or single date."
    ),
    "比較元を指定してください。": "Select a baseline.",
    "生測点は測線直接・単日表示専用です。比較には補正済み測点を指定してください。": (
        "Raw points are for direct, single-date display only. Compare"
        " corrected points."
    ),
    "面測量の生測点です。02で補正してください。": (
        "Raw area points. Correct in 02."
    ),
    "対象日の測点を指定してください。": (
        "Select points for the survey date."
    ),
    "暫定表示の条件": "Provisional display conditions",
    "\n同じ鉛直基準の可能性を資料で確認しましたか？ 異なる基準は重ねられません。正式積算なし。参考図だけ保存できます。": (
        "\nDo records suggest a shared vertical datum? Different datums"
        " cannot be overlaid. Only reference figures can be saved. No"
        " formal areas."
    ),
    "05で保存した確定測線を選択してください。": (
        "Select confirmed transects saved in 05."
    ),
    "原点の緯度経度を確認してください。": (
        "Check origin latitude and longitude."
    ),
    "共通の連続支持区間（始点から m）／ 河岸を表しません。": (
        "Continuous shared support in metres from start. Does not indicate"
        " banks."
    ),
    "自動支持を解析領域として採用しますか？": (
        "Use automatic support as the analysis domain?"
    ),
    "を保存": "Save ",
    "の参考図を保存": "Save preview for ",
    "入力変更後は再計算してください。": "Inputs changed. Recalculate.",
    "折れ点数": "Vertex count",
    "軸範囲": "Axis range",
    "目盛間隔": "Tick interval",
    "画像は2400万画素以内。dpiか寸法を下げてください。": (
        "Limit images to 24 megapixels. Reduce dpi or size."
    ),
    "表示する日を選んでください。保存できません。": (
        "Select a date to display before saving."
    ),
    "堆積 {0}\u3000侵食 {1} m²\u3000共通 {2} m（{3}）\u3000差引 {4} m²": (
        "Deposition {0}   Erosion {1} m²   Shared {2} m ({3})   Net {4} m²"
    ),
    "\u3000積算欄は両日比較の結果を保持中": (
        "  Totals retain the two-date comparison"
    ),
    "\u3000支持区間なし。測線位置・帯半幅・採用点を確認してください。": (
        "  No supported interval. Check line, half-width and accepted"
        " points."
    ),
    "外周・除外変更後は再計算してください。": (
        "Boundary or exclusions changed. Recalculate."
    ),
    "測線変更後は再計算してください。": "Transect changed. Recalculate.",
    "断面の保存先": "Cross-section output folder",
    "保存完了": "Saved",
    "比較元と先を入れ替え": "Swap baseline and target",
    "計算": "Calculate",
    "表示を更新（再計算なし）": "Refresh display (no recalculation)",
    "現在の測線を保存": "Save current transect",
    "選択測線を保存": "Save selected transects",
    "全測線を保存": "Save all transects",
    "保存面どうし、または測点どうしを選んでください。": (
        "Select two saved surfaces or two point sets."
    ),
    "高さ基準名": "Vertical datum",
    "2面の{0}が異なります。": "Different {0} between surfaces.",
    "高さ基準名が未登録です。02で登録後、測点から共通格子を作成してください。": (
        "Register a datum in 02, then build a common grid from points."
    ),
    "格子数": "Grid size",
    "原点": "Origin",
    "除外域": "Exclusions",
    "参照水面": "Reference level",
    "計算版": "Engine version",
    "原点設定": "Origin policy",
    "孤立判定": "Isolation test",
    "2面の{0}が異なります。測点から共通格子を作成してください。": (
        "Different {0} between surfaces. Rebuild a shared grid from points."
    ),
    "2面の格子位置が異なります。測点から共通格子を作成してください。": (
        "Different grid positions. Rebuild a shared grid from points."
    ),
    "保存面の境界線上の判定方式が異なります。": (
        "Saved boundary rules differ."
    ),
    "2面の格子・補間条件が異なります。測点から共通格子を作成してください。": (
        "Different grids or interpolation settings. Rebuild a shared grid"
        " from points."
    ),
    "もう一方に保存面を指定してください。測点との混在はできません。": (
        "Choose another saved surface. Point sets cannot be mixed with"
        " surfaces."
    ),
    "保存面2枚を選ぶと、格子・領域を引き継いで積算閾値だけを変更できます。": (
        "Select two surfaces to keep their grid and domain and change only"
        " the threshold."
    ),
    "確認根拠が異なります。登録した資料を確認してください。": (
        "Evidence differs. Review the registered sources."
    ),
    "保存面から継承 ｜ {0}　格子 {1} m　{2}　除外 {3} 件\n保存時の閾値　元 {4} m ／ 先 {5} m。"
    "今回の積算には下の閾値を使用。": (
        "Inherited • {0}   Cell {1} m   {2}   Exclusions {3}\nSaved"
        " thresholds {4} m and {5} m. This run uses the value below."
    ),
    "保存面の記録を確認できません。01から再登録してください。": (
        "Cannot verify saved records. Reopen in 01."
    ),
    "保存面の記録が変わりました。条件を再確認してください。": (
        "Saved record changed. Check settings."
    ),
    "外周外": "Outside boundary",
    "孤立": "Isolated",
    "補間候補": "Interpolation candidate",
    "局所直交CRSを定義できません。": "Cannot define a local Cartesian CRS.",
    "GeoTIFF 位置誤差 {0} m。出力停止": (
        "GeoTIFF position error {0} m. Export stopped."
    ),
    "GeoTIFF作成失敗": "Cannot create GeoTIFF",
    "GeoTIFF書込失敗": "Cannot write GeoTIFF",
    "GeoTIFF再読込で位置または値が不一致": (
        "GeoTIFF position or value mismatch on readback"
    ),
    "間隔は正の有限値です。": "Interval must be positive and finite.",
    "等値線を作る支持範囲がありません。": (
        "No supported extent for contours."
    ),
    "等値線の間隔・基準を調整してください（最大1000段）。": (
        "Adjust contour interval or base (max. 1000 levels)."
    ),
    "等値線クリップ失敗": "Cannot clip contours",
    "等値線の保存失敗": "Cannot save contours",
    "等値線の確定失敗": "Cannot commit contours",
    "解析メタデータが不整合です。": "Inconsistent analysis metadata.",
    "格子位置不整合": "Inconsistent grid positions",
    "成分IDが範囲外です。": "Component ID out of range.",
    "参照水面が必要です。": "A reference level is required.",
    "CRS原点が一致しません": "CRS origin mismatch",
    "河床高 A": "Bed elevation A",
    "河床高 B": "Bed elevation B",
    "変動 先−元": "Change, target − baseline",
    "相対高": "Relative elevation",
    "水深": "Depth",
    "支持": "Support",
    "成分 A": "Components A",
    "成分 B": "Components B",
    "共通成分": "Shared components",
    "ラスタCRSを確認できません。": "Cannot verify raster CRS.",
    "QGISのCRS原点不一致。登録停止": (
        "QGIS CRS origin mismatch. Registration stopped."
    ),
    "等高線": "Elevation contours",
    "相対高等値線": "Relative contours",
    "等深線": "Depth contours",
    "等値線読込失敗": "Cannot load contours",
    "補助線 {0} m": "Intermediate {0} m",
    "主曲線 {0} m": "Index {0} m",
    "XY診断 ": "XY check ",
    "診断点読込失敗": "Cannot load diagnostic points",
    "06 ｜ 保存格子からGIS成果を作成": "06 • GIS outputs from saved grid",
    "河床標高のレイヤ（比較時は対象日を指定）": (
        "Bed surface (select date for comparison)"
    ),
    "除外する単日／共通成分ID（カンマ）": (
        "Omit daily / shared component IDs (comma list)"
    ),
    "指定河床面の選択セルから除外IDを取得": (
        "Read IDs from selected cells on the bed surface"
    ),
    "4近傍 {0}成分。IDと面積 m²（先頭10件） ": (
        "{0} four-connected components. First 10 IDs and areas (m²) "
    ),
    "リンクを確認してください。": "Check links.",
    "除外は派生結果のみ。空欄で元の全成分を復元。元の図表は変更しません。": (
        "Exclusions apply only to derived results. Clear to restore all"
        " components. Original figures are retained."
    ),
    "河床標高 m": "Bed elevation (m)",
    "相対高 m（河床−参照水面）": "Relative (bed − reference, m)",
    "水深 m（参照水面−河床）": "Depth (reference − bed, m)",
    "表示・等値線": "Display and contours",
    "等値線を作成": "Create contours",
    "基準 m": "Base (m)",
    "等値線ラベル": "Label contours",
    "線幅 mm": "Width (mm)",
    "線色": "Line colour",
    "連続色（OFFで階級色）": "Continuous (off for classes)",
    "色の段階数": "Colour classes",
    "色下限 m（空欄は自動）": "Colour min. (m, blank for auto)",
    "色上限 m（差分は0対称）": "Colour max. (m, symmetric for change)",
    "派生4分割図の格子線": "Grid on derived four-panel map",
    "診断点を表示（重複XYは1点）": "Show diagnostics (one per unique XY)",
    "派生4分割図も作成（2日比較のみ）": (
        "Also build derived four-panel map (two dates only)"
    ),
    "GeoTIFFを作成・登録": "Create and load GeoTIFF",
    "河床面を指定してください。": "Select a bed surface.",
    "派生結果のみ変更": "Derived results only",
    "選択した成分 {0} を対象外にして再集計しますか？": (
        "Omit components {0} and recalculate totals?"
    ),
    "上下限を確認してください。": "Check lower and upper limits.",
    "色と線幅を確認してください。": "Check colour and line width.",
    "派生結果｜{0}\n最大位置差｜{1} m\n除外｜{2} m²": (
        "Derived result｜{0}\nMax. position error｜{1} m\nExcluded｜{2} m²"
    ),
    "共通 m²": "Shared m²",
    "堆積 m³": "Deposition m³",
    "侵食 m³": "Erosion m³",
    "差引 m³": "Net m³",
    "GIS登録完了": "GIS layers added",
    "表示桁数が過大です。等値線間隔・基準値を確認してください。": (
        "Too many decimal places. Check contour interval and base."
    ),
    "対象河床面で除外する成分の格子を選択してから開いてください。": (
        "Select grid cells in the components to omit on the bed surface"
        " first."
    ),
    "セルIDと格子座標が一致しません。": (
        "Cell IDs and coordinates disagree."
    ),
    "選択範囲に対象の支持セルがありません。": (
        "Selection contains no supported cells for this operation."
    ),
    "派生格子の整合性を確認できません。": (
        "Cannot verify derived grid consistency."
    ),
    "QGIS付属環境の NumPy、SciPy、Matplotlib、GDAL/OGR、PROJ を確認してください。": (
        "Check NumPy, SciPy, Matplotlib, GDAL/OGR and PROJ in QGIS Python."
    ),
    "保存先の空き容量、アクセス権とファイルの使用状況を確認してください。": (
        "Check disk space, permissions and open files."
    ),
    "入力条件、レイヤと基準を確認してください。": (
        "Check inputs, layers and datum."
    ),
    "出力を確認し、人工デモで再現するか確認してください。": (
        "Check outputs and try to reproduce with the synthetic demo."
    ),
    "\n以下は端末内専用・共有不可\n": (
        "\nLocal details below. Do not share.\n"
    ),
    "領域外": "Outside",
    "両日なし": "Neither",
    "元のみ": "Baseline only",
    "先のみ": "Target only",
    "未支持": "Unsupported",
    "単日支持": "Supported",
    "支持区分は単日または2日比較のみです。": (
        "Support classes require one or two dates."
    ),
    "支持区分コードが不正です。": "Invalid support code.",
    "解析記録が変更されています。元の成果一式を確認してください。": (
        "Analysis record changed. Check all original outputs."
    ),
    "全件CSVの列・品質フラグを確認してください。": (
        "Check full CSV columns and quality flags."
    ),
    "測点がありません。": "No points.",
    "GPS無効": "Invalid GPS",
    "属性列を保存できません。": "Cannot save attribute field.",
    "測点の保存失敗": "Cannot save points",
    "測点確定失敗": "Cannot commit points",
    "測点の再読込失敗": "Cannot reopen points",
    "解析成果の内部です。上位の作業ルートを指定してください。": (
        "Choose a working folder above the analysis outputs."
    ),
    "成果の変更またはリンク切れ。元のフォルダ一式を復元し、01で再登録してください。": (
        "Results changed or link broken. Restore the original folder and"
        " reopen in 01."
    ),
    "保存面は2枚必要です。": "Select two saved surfaces.",
    "保存面の境界線上の判定方式が異なるか未対応です。": (
        "Different or unsupported boundary rules."
    ),
    "河床面の基準・原点・領域・補間条件が不一致です。補正済み点から共通格子を生成してください。": (
        "Surface datum, origin, domain or interpolation differs. Build a"
        " shared grid from corrected points."
    ),
    "保存格子の形状・値が不正です。": "Invalid saved grid shape or values.",
    "格子範囲・位置が異なります。04で元の補正済み点を選択してください。": (
        "Grid extent or position differs. Use original corrected points"
        " in 04."
    ),
    "支持範囲の不整合": "Inconsistent support",
    "確認後に入力が変わりました。再確認してください。": (
        "Inputs changed after review. Check again."
    ),
    "水位Excelが必要です。": "An Excel water record is required.",
    "全件スナップショット": "Snapshot of all rows",
    "CSVが処理中に変更されました。": "CSV changed during processing.",
    "入力変更を検出": "Inputs changed",
    "保存先の衝突": "Output path conflict",
    "取込中の変更": "Data changed during import",
    "観測表の保存失敗": "Cannot save water observations",
    "保存先重複": "Duplicate destination",
    "{0} は正の有限値にしてください。": "{0} must be positive and finite.",
    "出力間隔の下限は 0.01 m です。出力間隔は測定精度ではありません。": (
        "Minimum output spacing is 0.01 m. Spacing does not represent"
        " accuracy."
    ),
    "孤立点しきい値は0以上の有限値にしてください。": (
        "Use a finite, non-negative isolation threshold."
    ),
    "面補間方式、IDWべき指数 (0 < p <= 10) または近傍点数 (3～64) が不正です。": (
        "Invalid interpolation method, IDW power (0 < p ≤ 10) or neighbour"
        " count (3–64)."
    ),
    "代表値は中央値または平均値を指定してください。": "Choose median or mean.",
    "軌跡選別設定が不正です。": "Invalid track settings.",
    "軌跡選別の点数・方向条件が不正です。": (
        "Invalid track point count or direction criteria."
    ),
    "検出条件または折れ点数が不正です。": (
        "Invalid detection criteria or vertex count."
    ),
    "測線の両端が同じ位置です。": "Coincident transect endpoints.",
    "出力点が多すぎます。間隔を広げてください。": (
        "Too many output points. Increase spacing."
    ),
    "CSVが空です。": "Empty CSV.",
    "追記CSVではなく調査別 depth_corrected_all.csv または qgis_depth_points.csv "
    "を選択してください。": (
        "Use depth_corrected_all.csv or qgis_depth_points.csv for one"
        " survey. Avoid appended data."
    ),
    "緯度・経度と、水深または河床標高の列が必要です。列名の例は説明書を参照してください。": (
        "Provide latitude, longitude and depth or bed elevation. See the"
        " guide for field names."
    ),
    "ヘッダーなしCSVは緯度・経度・水深・水温・UNIXミリ秒の5列が必要です。": (
        "Headerless CSV needs latitude, longitude, depth, temperature and"
        " Unix milliseconds."
    ),
    "時刻列を確定できません。ヘッダー付きの標準CSVへ変換してください。": (
        "Cannot identify timestamps. Use a CSV with headers."
    ),
    "CSVにデータ行がありません。": "CSV contains no records.",
    "基準標高が不正です。": "Invalid reference elevation.",
    "基準水位が不正です。": "Invalid reference level.",
    "source_row が不正です。": "Invalid source_row.",
    "source_row が重複しています。調査別CSVを選択してください。": (
        "Duplicate source_row. Use one survey per CSV."
    ),
    "補正済みCSV内に異なる基準水位が混在しています。調査別CSVを指定してください。": (
        "Mixed reference levels. Use one survey per CSV."
    ),
    "統合CSVではなく調査別の depth_corrected_all.csv または qgis_depth_points.csv "
    "を指定してください。": (
        "Select depth_corrected_all.csv or qgis_depth_points.csv for one"
        " survey."
    ),
    "座標を持つ測点がありません。": "No georeferenced points.",
    "基準点から10kmを超える測点があります。座標・対象区間を確認してください。": (
        "Points exceed 10 km from origin. Check coordinates and extent."
    ),
    "面データでは基準測線を読込むか、平面図で測線を指定してください。": (
        "Load reference transects or draw them on the map for area inputs."
    ),
    "検出に必要な異なる座標が不足しています。": (
        "Too few distinct coordinates for detection."
    ),
    "測線を確定できません。検出半径を調整するか、測線の両端を指定してください。": (
        "Cannot infer transect. Adjust radius or specify endpoints."
    ),
    "水位CSVにデータ行がありません。": "No water-level CSV records.",
    "水位CSVには共通の datum（高さ基準名）が必要です。": (
        "Water-level CSV requires a common vertical datum."
    ),
    "水位は有限の数値にしてください。": "Use finite water levels.",
    "日代表水位を使う場合は constant_for_survey=true を明示してください。": (
        "Set constant_for_survey=true to use a daily level."
    ),
    "水位CSVには timestamp または date が必要です。": (
        "Water-level CSV requires timestamp or date."
    ),
    "同じ日時に異なる水位・基準があります。": (
        "Conflicting water levels or datums at one time."
    ),
    "測深補正済み河床標高を使用。水位・音速補正は再適用しません。高さ基準名を確認してください。": (
        "Using corrected bed elevations without repeating water or sound"
        " speed correction. Check datum."
    ),
    "補正済み水深の符号を反転。基準水面からの相対高さ。堆砂比較は不可。": (
        "Negated corrected depth relative to reference water level. No"
        " sediment comparison."
    ),
    "入力済み河床標高を使用。datum未登録の場合は堆砂比較不可。": (
        "Using input bed elevation. Sediment comparison requires a datum."
    ),
    "定水位には高さ基準名が必要です。": (
        "A constant level requires a vertical datum."
    ),
    "測定中の水位を一定と仮定。": (
        "Assuming constant water level during survey."
    ),
    "日代表水位が重複しています。": "Duplicate daily level.",
    "登録された日代表水位を使用。測定中一定の仮定。": (
        "Using registered daily level, assumed constant during survey."
    ),
    "対象期間の水位に異なる高さ基準が混在しています。": (
        "Mixed vertical datums in water-level record."
    ),
    "水位を時間内挿。未被覆時刻・長い欠測区間は標高欠測。": (
        "Water levels interpolated in time. Elevation omitted beyond"
        " coverage and in long gaps."
    ),
    "水位未登録：各測定時の水面を0とした相対高さ。堆砂量は計算しません。": (
        "No water record. Heights relative to each water surface. Sediment"
        " change unavailable."
    ),
    "元時刻なし：時刻水位補正は不可。日代表水位は明示指定で使用可能。": (
        "Missing source time. Only an explicit daily level can be used."
    ),
    "領域には3点以上が必要です。": (
        "A domain requires at least three points."
    ),
    "領域の面積が0です。": "Zero domain area.",
    "領域線が自己交差しています。": "Self-intersecting boundary.",
    "孤立点しきい値 {0} m により {1} 行を除外（原本保持）。": (
        "Isolation threshold {0} m excluded {1} rows. Originals retained."
    ),
    "{0}: 使用できる座標・高さがありません。": (
        "{0} has no usable coordinates and heights."
    ),
    "時刻が使用できないため、空間情報のみで処理しています。": (
        "Time unavailable. Using spatial information only."
    ),
    "軌跡候補選別：共通測線の帯内に残る実測点のみ。座標移動・水深による選別なし。": (
        "Track filter uses observations within the shared band. Coordinates"
        " and depths retained."
    ),
    "時刻順を確認できないため、記録順による暫定軌跡候補。堆砂比較不可。": (
        "Unverified time order. Provisional tracks use file order. No"
        " sediment comparison."
    ),
    "複数軌跡候補の代表値差が {0} m 超の区間 {1} 件：接続・堆砂比較を保留。": (
        "Track estimates differ by over {0} m in {1} intervals. Connection"
        " and change withheld."
    ),
    "候補間高さ差が暫定しきい値を超えています。": (
        "Candidate elevations differ beyond provisional tolerance."
    ),
    "時刻列による記録順の確認ができません。": "Cannot verify time order.",
    "固定基準測線が未確認です。": "Unconfirmed reference transect.",
    "実測値のIQRが {0} m 超の区間 {1} 件：位置ずれ・勾配・測定誤差の混在に注意。": (
        "IQR exceeds {0} m in {1} intervals. Check offsets, slope and"
        " sensor error."
    ),
    "基準測線の支持区間が80%未満。欠測は補完しません。": (
        "Under 80% transect support. Gaps left open."
    ),
    "測線の帯内に測点がありません。": "No points in transect band.",
    "岸端は未確認。観測された範囲のみを表示。": (
        "Banks unverified. Only observed extent shown."
    ),
    "mode は line または area です。": "Mode must be line or area.",
    "面補間には3点以上の異なる位置が必要です。": (
        "Surface interpolation requires at least three distinct positions."
    ),
    "測点がほぼ一直線のため面補間できません。測線モードを使用してください。": (
        "Points are nearly collinear. Use transect mode."
    ),
    "河道領域未指定：面補間は暫定。堆砂比較には領域指定が必要。": (
        "Channel domain unspecified. Surface provisional. Define a domain"
        " to compare sediment."
    ),
    "IDWはTIN支持域内の距離加重推定。断面積は出力刻みに依存する近似。従来QGISの設定と一致する保証はありません。": (
        "IDW uses distance weighting inside TIN support. Area depends on"
        " output spacing. Legacy QGIS settings may differ."
    ),
    "出力点が多すぎます。": "Too many output points.",
    "共通の基準測線ではありません。": "Different reference transects.",
    "軌跡診断により比較を保留：": "Track checks prevent comparison • ",
    "水位未登録のため堆砂量を計算できません。": (
        "Sediment change requires registered water levels."
    ),
    "高さ基準名が未登録または不一致です。": (
        "Missing or mismatched vertical datum."
    ),
    "面補間の河道領域を指定してください。": (
        "Define the channel domain for surface interpolation."
    ),
    "比較可能な共通区間がありません。": "No comparable shared interval.",
    "体積には各断面の河道沿い距離（river_station_m）が必要です。": (
        "Volume requires river_station_m for each section."
    ),
    "河道沿い距離が重複しています。": "Duplicate river station.",
    "両端断面の指定全区間に共通データが必要です。欠測部分は外挿しません。": (
        "Both bounding profiles need continuous shared support. Gaps are"
        " not extrapolated."
    ),
    "断面間で高さ基準が異なります。": "Different datums between profiles.",
    "同日・同測線の手測り断面が未登録です。": (
        "No manual section for this date and transect."
    ),
    "水位補正または高さ基準の一致が必要です。": (
        "Correct water levels or match datums."
    ),
    "手測り点に対応する有効区間がありません。": (
        "No valid interval for the manual points."
    ),
    "タイムゾーンの形式が不正です（指定値: {0}）。コロンなしの場合は +0900 のように4桁で指定してください。": (
        "Invalid time zone {0}. Use four digits such as +0900 without a"
        " colon."
    ),
    "タイムゾーンの形式が不正です（指定値: {0}）。JST、UTC、または +09:00 / -05:00 / UTC+08:00 "
    "の形式で指定してください。": (
        "Invalid time zone {0}. Use JST, UTC, +09:00, -05:00 or UTC+08:00."
    ),
    "タイムゾーンのオフセット範囲外です（-12:00 ～ +14:00）: {0}": (
        "Offset outside −12:00 to +14:00 ({0})."
    ),
    "水温は有限値かつ -2.0 ～ 45.0 ℃である必要があります。": (
        "Use finite water temperatures from −2 to 45 °C."
    ),
    "塩分は有限値かつ 0 ～ 45 PSUである必要があります。": (
        "Use finite salinity from 0 to 45 PSU."
    ),
    "水深は有限の0以上である必要があります。": (
        "Depth must be finite and non-negative."
    ),
    "水位データ {0} 行: {1}が欠損しています。補間せず停止しました。": (
        "Water row {0} is missing {1}. Stopped without interpolation."
    ),
    "水位データ {0} 行: {1}は有限の数値セルで入力してください（値={2}）。企業形式Excelの表の前後にある集計行・注記数値は、"
    "測定表から分けてください。": (
        "Water row {0} needs a finite number in {1} (found {2}). Keep"
        " totals and numeric notes separate from observations."
    ),
    "空のISO日付セルです": "Empty ISO date cell",
    "{0}の単独時刻にUTCオフセットが付いています。日付跨ぎを安全に扱うため、日付と結合した日時文字列を入力するか、"
    "タイムゾーンなしの時刻を使用してください。": (
        "Time {0} has a UTC offset without a date. Provide date and time"
        " together or omit the offset to avoid ambiguous day changes."
    ),
    "日時形式を認識できません": "Unknown date/time format",
    "水位データがありません。C列=日時、D列=水位（EL.m）を確認してください。": (
        "No observations. Check timestamp C and water elevation D (m)."
    ),
    "水位データがありません。C列に日時、D列に水位（EL.m）の数値が入力されているか確認してください。": (
        "No observations. Check dates in C and numeric elevations in D (m)."
    ),
    "水位データ {0} 行: 日時C列が欠損・不正です（値={1}）。": (
        "Water row {0} has missing or invalid timestamp C ({1})."
    ),
    "水位データ {0} 行: 日時があるのに水位（標高D列）が欠損・非数値です（値={1}）。": (
        "Water row {0} has a timestamp but no numeric elevation D ({1})."
    ),
    "水位データ {0} 行: C列の日時が不正または範囲外です（値={1}）。": (
        "Water row {0} has invalid or out-of-range date/time C ({1})."
    ),
    "水位データ {0} 行: 日時が扱える範囲を超えています。": (
        "Water row {0} has an out-of-range timestamp."
    ),
    "水位データの時刻は少なくとも2点必要で、重複は使用できません": (
        "At least two unique water times are required. Remove duplicates."
    ),
    "このExcelは1904日付システムです。1900日付システムのテンプレートに日時を転記してください。": (
        "Transfer timestamps from the 1904 workbook to a 1900 date system"
        " template."
    ),
    "水位Excelにシートがありません。": "Water workbook has no sheets.",
    "水位Excelの先頭シートを読み取れません。": (
        "Cannot read first water sheet."
    ),
    "水位Excel: cellXfsの書式番号が不正です（スタイル {0}）。": (
        "Invalid cellXfs format number in style {0}."
    ),
    "水位Excel {0}: 数式の計算済み値がありません。Excelで再計算して保存してください。": (
        "Water cell {0} has an uncached formula. Recalculate and save in"
        " Excel."
    ),
    "水位Excel {0}: スタイル番号が不正です（値={1}）。": (
        "Invalid style for water cell {0} ({1})."
    ),
    "水位Excel {0}: 共有文字列の参照値が空です。": (
        "Missing shared string reference in cell {0}."
    ),
    "共有文字列インデックスが範囲外です": (
        "Shared string index out of range"
    ),
    "水位Excel {0}: 共有文字列インデックスが不正です。": (
        "Invalid shared string index in cell {0}."
    ),
    "水位Excel {0}: ISO日付セルの解析に失敗しました（値={1}）。詳細: {2}": (
        "Cannot parse ISO date in {0} ({1}). Details • {2}"
    ),
    "標準形式の水位データを検出できません。有効な観測行がありません。A=日付、B=時刻、C=水位の列配置を確認してください。": (
        "No valid standard water records. Check A date, B time and C water"
        " level."
    ),
    "水位データ {0} 行: 日付A列があるのに時刻B列または水位C列が欠損・非数値です。(B={1}, C={2})": (
        "Water row {0} has a date but invalid time B or water level C"
        " (B={1}, C={2})."
    ),
    "水位データ {0} 行: 日付省略行の時刻B列があるのに水位C列が欠損しています。(B={1}, C={2})": (
        "Water row {0} has time but no date or level (B={1}, C={2})."
    ),
    "水位データ {0} 行: 日付省略行に数値水位があるのに時刻B列が欠損しています。(B={1}, C={2})": (
        "Water row {0} has level but no date or time (B={1}, C={2})."
    ),
    "水位データ {0} 行: 日付省略行の時刻B列・水位C列が欠損しています。(B={1}, C={2})": (
        "Water row {0} lacks date, time and level (B={1}, C={2})."
    ),
    "日付A列": "date A",
    "水位データ {0} 行: A列の日付が1970年以前、または不正です。Excel日付シリアル（25569以上）を確認してください。": (
        "Invalid or pre-1970 date A in row {0}. Use Excel serial values of"
        " 25569 or higher."
    ),
    "水位データ {0} 行: 観測データ範囲内に空行があります。欠損を補間せず停止しました。": (
        "Blank water row {0} within observations. Stopped without"
        " interpolation."
    ),
    "水位データ {0} 行: 観測データ範囲内に不完全な行があります。": (
        "Incomplete water observation on row {0}."
    ),
    "水位データ {0} 行: 日付A列が欠損しています。先頭の観測日に日付を入力してください。": (
        "Date missing in column A on row {0}. Enter the first observation"
        " date."
    ),
    "時刻B列": "time B",
    "水位データ {0} 行: 時刻B列には00:00以上24:00未満のExcelの時刻を入力してください。": (
        "Enter an Excel time from 00:00 to before 24:00 in B on row {0}."
    ),
    "水位データ {0} 行: 日付A列が空欄のまま時刻B列が前行より逆転しています（12時間以上空く場合や判定できない日付跨ぎは、"
    "A列に日付を明示してください）。": (
        "Time goes backwards on row {0} without date A. Enter dates for"
        " ambiguous day changes or gaps of at least 12 hours."
    ),
    "水位C列": "water level C",
    "標高D列": "elevation D",
    "水位データ {0} 行: 日付または時刻が扱える範囲を超えています。": (
        "Date or time out of range on row {0}."
    ),
    "標高D列が一部だけ欠損しています（Excel行: {0}）。標高を補完するか、標高列を全観測で空欄にしてください。自動推定せず停止しました。": (
        "Partial elevations in D (rows {0}). Complete the column or leave"
        " it entirely blank. Values cannot be inferred."
    ),
    "水位データ {0} 行: 水位基準点の標高が最初の有効行と不一致 (先頭={1}m, この行={2}m)。"
    "列ずれ・単位・転記を確認してください。丸め済み帳票を許容するため差の許容値は0.01mです。": (
        "Row {0} has a different gauge datum elevation (first {1} m, here"
        " {2} m). Check columns, units and transcription. Rounding"
        " tolerance is 0.01 m."
    ),
    "水位時刻は少なくとも2点必要で、重複は使用できません": (
        "Provide at least two water times without duplicates."
    ),
    "出力パスにシンボリックリンクが含まれています。安全のため停止しました: {0}": (
        "Output path contains a symbolic link ({0})."
    ),
    "出力フォルダが通常のディレクトリではありません: {0}": (
        "Output is not a regular directory ({0})."
    ),
    "出力ファイルがシンボリックリンクです。安全のため停止しました: {0}": (
        "Output file is a symbolic link ({0})."
    ),
    "出力先に通常ファイル以外が存在します: {0}": (
        "Non-regular file in output ({0})."
    ),
    "出力先が入力ファイルと重なっています: {0}": (
        "Output overlaps input ({0})."
    ),
    "前回の一時出力領域が残っています。バックアップの確認・復旧後に再実行してください: {0}": (
        "Previous temporary output exists. Check and recover backups before"
        " retrying ({0})."
    ),
    "書き込み中に出力先が変化しました: {0}": (
        "Output changed during writing ({0})."
    ),
    "出力復旧が完了しませんでした。バックアップを保存: {0}\n": (
        "Incomplete recovery. Backup saved at {0}\n"
    ),
    "{0} {1} 行: 5列必要です（ヘッダーなし）": (
        "{0} row {1} requires five columns without headers."
    ),
    "{0} {1} 行: 先頭4列は数値、5列目はUNIXミリ秒の整数が必要です。": (
        "{0} row {1} needs four numeric columns and integer Unix"
        " milliseconds in column five."
    ),
    "{0} {1} 行: 非有限値があります": (
        "{0} row {1} contains non-finite values."
    ),
    "{0} {1} 行: 水温が音速補正の有効範囲（-2.0 ～ 45.0 ℃）外です（temp_c={2}）。センサー値を確認するか、"
    "水温による音速補正をオフにしてください。": (
        "{0} row {1} temperature {2} °C is outside −2 to 45 °C. Check"
        " readings or turn off temperature correction."
    ),
    "{0} {1} 行: UNIXミリ秒または時刻補正が扱える日時の範囲を超えています。": (
        "{0} row {1} timestamp or correction exceeds the supported date"
        " range."
    ),
    "{0}: 測深CSVにデータ行がありません。": "No sounding records in {0}.",
    "{0} {1} 行: 計算結果が数値の範囲を超えています。水位・水深・設定値を確認してください。": (
        "{0} row {1} numeric overflow. Check level, depth and settings."
    ),
    "{0}: 時刻・水深・座標が揃った測点がありません": (
        "{0} has no complete time, depth and coordinates."
    ),
    "同一座標の集約結果が数値の範囲を超えています。水位・水深・設定値を確認してください。": (
        "Overflow aggregating repeated coordinates. Check levels, depths"
        " and settings."
    ),
    "設定値は有限の数値が必要です": "Use finite numeric settings.",
    "ソナー基準音速は正の数値で指定してください（通常 1400〜1600 m/s）。": (
        "Use a positive reference sound speed (typically 1400–1600 m/s)."
    ),
    "塩分濃度は 0.0 〜 45.0 PSU の範囲で指定してください。": "Use salinity 0–45 PSU.",
    "比較グリッド幅は 0 以上の数値で指定してください。": (
        "Grid width must be non-negative."
    ),
    "--water を省略した時刻変換モードでは --depth-offset は適用できません。水位Excelを指定してください。": (
        "--depth-offset requires --water. Specify a water workbook."
    ),
    "--water を省略した時刻変換モードでは --reference は使用できません。": (
        "--reference requires --water."
    ),
    "--water を省略した時刻変換モードでは --compare-grid-m は使用できません。": (
        "--compare-grid-m requires --water."
    ),
    "水位Excelを読み取れません。有効な.xlsx形式か確認し、Excelで保存し直してください。": (
        "Cannot read water workbook. Check .xlsx format and resave in"
        " Excel."
    ),
    "時刻補正が扱える範囲を超えています": "Time correction out of range",
    "同じ測深CSVファイルが重複して指定されています。": "Duplicate sounding CSV.",
    "出力先が入力ファイルと重なっています。別の出力フォルダを指定してください。": (
        "Output overlaps input. Choose another folder."
    ),
    "基準水位は有限の数値が必要です": "Use a finite reference water level.",
    "複数CSVの個別出力先が入力ファイルと重なっています。出力先を変更してください：\n": (
        "Individual CSV outputs overlap inputs. Choose another"
        " destination.\n"
    ),
    "河床標高": "Bed elevation",
    "縦軸設定が不正です。": "Invalid vertical axis.",
    "鉛直誇張は0.1～100倍（または自動）にしてください。": (
        "Use vertical exaggeration 0.1–100 or Automatic."
    ),
    "軸範囲は有限の最小値・最大値（最小 < 最大）を指定してください。": (
        "Enter finite axis limits with minimum below maximum."
    ),
    "目盛間隔は正の有限値にしてください。": (
        "Tick spacing must be positive and finite."
    ),
    "目盛は200区間以内にしてください。": "Use at most 200 intervals.",
    "保存画像サイズ：幅6～24 inch、高さ4～16 inch。": (
        "Image width 6–24 in, height 4–16 in."
    ),
    "表示チェック設定が不正です。": "Invalid display options.",
    "鉛直誇張：自動（可変）": "Vertical exaggeration automatic (variable)",
    "鉛直誇張：{0} 倍（横1：縦{1}）": (
        "Vertical exaggeration {0}× (H 1 to V {1})"
    ),
    "横": "X",
    "縦": "Y",
    "目盛は自動（範囲外または過密）": (
        "Auto ticks (outside range or too dense)"
    ),
    "指定範囲外の描画データあり（数値は保持）": (
        "Plot clipped (values retained)"
    ),
    "鉛直誇張：自動（現在 {0} 倍）": (
        "Vertical exaggeration automatic (now {0}×)"
    ),
    "基準水面からの相対高さ": "Height from reference level",
    "水深（下向き正）": "Depth (positive down)",
    "河床標高 (m)": "Bed elevation (m)",
    "・参照面未設定": " • No reference",
    "測定時水面": "Observed water surface",
    "からの水深 (m)": " • depth (m)",
    "からの高さ (m)": " • height (m)",
    "比較保留：共通の参照水面を確認できません。": (
        "Comparison on hold. No common reference surface."
    ),
    " 近傍実測値（投影）": " nearby points (projected)",
    "比較先 ": "Target ",
    "河床断面（全節点）": "bed profile (all nodes)",
    "計算用断面": "computed profile",
    "表示用折れ線 ": "polyline ",
    "堆積（河床上昇）": "Deposition (rise)",
    "侵食（河床低下）": "Erosion (fall)",
    "比較元 ": "Baseline ",
    " 全節点": " all nodes",
    " 計算": " calculated",
    " 折れ線": " polyline",
    "手測り断面": "Manual profile",
    "{0}\u3000{1} → {2}\u3000比較断面": "{0}   {1} → {2}   Comparison",
    "{0}\u3000{1}\u3000単日断面": "{0}   {1}   Single-date profile",
    "河床標高 (m) ": "Bed elevation (m) ",
    "基準水面からの相対高さ (m)": "Height from reference level (m)",
    "各測定時の水面からの相対高さ (m)": (
        "Height from observed water surface (m)"
    ),
    "高さ基準名未確認": "Datum unverified",
    "相対高さ0（各測定時の水面）": "Zero at observed surface",
    "基準測線の始点からの距離 (m)": "Distance from transect start (m)",
    " ／ 共通軸（同じ高さ種別・基準名）": (
        " / Shared axes (same height mode and datum)"
    ),
    " ／ 個別軸": " / Separate axes",
    " ／ 範囲手動": " / Manual limits",
    "左岸側": "Left bank",
    "右岸側": "Right bank",
    "下流を見て左岸 → 右岸": "Left to right bank looking downstream",
    "A端 → B端（流下方向は未指定）": "A → B (flow direction unspecified)",
    "{0} ／ 端点は指定区間の端。河岸とは限りません。": (
        "{0} / Endpoints mark the selected interval and may differ from"
        " banks."
    ),
    "全節点": "All nodes",
    "{0} 折れ点数：指定 {1} ／ 実際 {2}\u3000表示の最大ずれ {3} cm": (
        "{0} vertices requested {1}, shown {2}, max. display error {3} cm"
    ),
    "出力間隔 {0} cm。測定精度の保証ではありません。堆砂計算は簡略化前の断面を使用。": (
        "Spacing {0} cm does not guarantee accuracy. Change uses the"
        " unsimplified profile."
    ),
    "{0} 折れ点数：実際 {1}\u3000表示の最大ずれ {2} cm": (
        "{0} vertices shown {1}, max. display error {2} cm"
    ),
    "四分位区間：測線の片側幅 {0} m・区間 {1} m。座標別中央値2地点以上の分布（測量精度・信頼区間を表さない）。": (
        "IQR within ±{0} m and {1} m bins, ≥2 location medians. Shows"
        " spread, not survey accuracy or confidence limits."
    ),
    "色面は両日共通の連続支持区間での全節点の高低差（閾値なし）。": (
        "Shading shows unthresholded differences at all nodes over"
        " continuous shared support."
    ),
    "選択日の河床線は非表示。": "Selected date profile hidden.",
    "欠測区間は接続していません。折れ点数は各連続区間内の合計です。": (
        "Gaps left open. Counts sum vertices over continuous intervals."
    ),
    "軌跡選別：支持区間 {0} m（{1}%）／候補間差警告 {2} 件／IQR警告 {3} 件": (
        "Track filter • Supported {0} m ({1}%), track warnings {2}, IQR"
        " warnings {3}"
    ),
    "固定断面を描ける連続区間なし（採用 {0} 行／支持長 0 m）": (
        "No continuous profile ({0} accepted rows, 0 m support)"
    ),
    "堆砂比較保留：詳細は品質と処理情報を確認してください。": (
        "Comparison withheld. Check quality and processing details."
    ),
    "観測支持区間を採用。河岸・全河道を示しません。": (
        "Observed support only. Does not delimit banks or the full channel."
    ),
    "河道領域が未指定のため、面補間の結果は暫定です。": (
        "Surface provisional without a channel domain."
    ),
    "CSV基準水面 {0} m": "CSV reference {0} m",
    "格子・補間条件が不正です。": "Invalid grid or interpolation settings.",
    "面測量の入力と登録ハッシュを確認してください。": (
        "Check area inputs and registered hashes."
    ),
    "補正済み河床標高・品質フラグ付きのCSVが必要です。": (
        "Use a CSV with corrected bed elevations and quality flags."
    ),
    "単一の有限な参照水面と3座標以上が必要です。": (
        "One finite reference level and three distinct positions are"
        " required."
    ),
    "領域内の有効座標が3点未満です。": (
        "Fewer than three valid positions inside domain."
    ),
    "格子数が範囲外です（上限100万）。": (
        "Grid size out of range (up to one million cells)."
    ),
    "入力検証": "Validating input",
    "河床色範囲の上下限を確認してください。": "Check bed colour limits.",
    "差分色範囲は正の有限値です。": (
        "Change colour extent must be positive and finite."
    ),
    "基準水面からの水深 m": "Depth from reference (m)",
    "共通基準水面からの高さ m": "Height from shared reference (m)",
    "同じ入力を二重に指定しています。": "Same input supplied twice.",
    "有効な入力番号を2件指定してください。": "Select two valid inputs.",
    "参照水面が一致しないため比較保留です。": (
        "Reference levels differ. Comparison withheld."
    ),
    "確認根拠あり": "Evidence recorded",
    "暫定プレビュー（領域または高さ基準未確認）": (
        "Provisional (domain or datum unverified)"
    ),
    "新規出力フォルダを指定してください。": "Select a new output folder.",
    "格子再利用": "Reusing grid",
    "面補間": "Surface interpolation",
    "中断しました。": "Cancelled.",
    "集計・感度分析 {0}/{1}": "Totals and sensitivity {0}/{1}",
    "格子・集計出力": "Writing grids and totals",
    "閾値内": "Within threshold",
    "対象外／欠測": "Outside / missing",
    "基準測線IDが重複しています。": "Duplicate reference transect ID.",
    "四分割図": "bed_change",
    "横断図": "profiles",
    "断面図": "cross_sections",
    "暫定図": "provisional",
    "軌跡診断には基準測線が必要です。": (
        "Track diagnostics require a reference transect."
    ),
}
