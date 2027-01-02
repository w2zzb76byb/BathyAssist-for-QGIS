# 05　計画条件で比較 / Compare survey plans

### 0.20.0　検出限界

「05」で確定比較か反復比較を計算し、右端の「検出限界」タブを開きます。「04」の河床面は積算閾値を使います。初期設定はオフです。手動または標準不確かさから計算した閾値を使い、適用前後の堆積と侵食を5段階で確認できます。[計算・出力・人工例](MINLOD.md)を参照してください。

反復は「開始」「終了」に 090113 または 09:01:13 と入力できます。開始と終了の両方を含みます。A の終了より後に B を開始してください。

### 0.20.0　Minimum level of detection

Open minLoD after a confirmed comparison or a repeat in 05. For bed surfaces use the integration threshold in 04. Choose a manual limit in metres or propagate standard uncertainties. Compare five thresholds on fixed support. See [method and exports](MINLOD.md). Repeat windows accept 090113 or 09:01:13 and include both ends.

### 0.20.0　再現性・差分

確定比較の計算後に「再現性・差分」を開きます。同日1レイヤからの往復は「反復比較（1レイヤ・2時間帯）」を使います。r と R²、標高差、横離隔、出力ファイルの読み方は[操作例・計算式](COMPARISON.md)をご覧ください。

計画画面の灰は検出測線、橙破線は統合測線（調整前）、青緑は計画測線（調整後）です。断面の計算ボタンは入力欄のスクロール領域の下に固定しました。

### 0.20.0　Repeat / differences

Calculate a confirmed comparison or choose two non-overlapping time windows on one corrected day. Open Repeat / differences for length-weighted elevation statistics and direct sounding offsets. See the [comparison guide](COMPARISON.md) for definitions, output units and limitations.

### 0.20.0　確定保存と日別の確認

1. 「05 → 計画測線の人工デモ」を開き、計画条件を選んで「比較を更新」。長さの「自動・共通範囲」は調査ごとの候補を各測線の軸に投影し、その重なりの両端を使います。「自動・最短共通長」は最短の重なりにそろえて各範囲の中央に配置します。両方とも調整率は100%固定です。調整しない・指定・自動の中央値方式も選べます。赤破線は共通範囲外です。実際の支持範囲は計算後に判定します。
2. 抽出半幅を自動にしたら「全測線共通」か「測線別」を選び、上下限（初期値0.1〜5 m）を確認します。混合後も上下限を適用します。測線別は対象の組内で最大値を採ります。
3. 「背景・測点・寸法」で測点と調査日を選択。「日別の採用見込み」の行を選ぶと対象線が強調されます。色分けは選択線が対象で、未選択なら全線の和集合です。青は帯内、橙は端外候補、灰は帯外。端外余裕は解析の最大欠測幅と合わせてください。偏在率は左右数の差の絶対値を軸上も含む見込み数で割ります。片側のみ・候補なし・端外余裕を含む帯の重なりを確認します。
4. 見込みは測点レイヤ別の位置集計で、拡大しても同じです。日付不明はレイヤ名を確認。同日複数レイヤの重複、欠測標高・外周・軌跡・孤立点などは調整しません。範囲内が1レイヤ20万点または点数×測線数が1200万を超えた場合、集計を保留します。実際の採否は計算結果と採否CSVで確認してください。
5. 「PNG保存」で現在の範囲を画像化できます。表示する背景の利用条件と出典を確認し「PNG 背景出典」に記入してください。地図の再配布や調査位置の公開には注意してください。
6. 「地図で確認へ」→候補を採用→「選択線を確認し別名確定保存」。保存中は再実行を止めます。現在のプロジェクトに同じ名称・向き付き端点・計画半幅の確定測線一式があれば再保存前に確認します。非表示も対象です。外したレイヤやディスク全体は検索しません。完了画面で本数・名前・長さ・半幅・保存先を確認し「横断面解析へ」。測線直接で計画半幅を確認します。手動値はチェックを外すと復元されます。個別幅は analysis.json の context.band_half_by_id と各断面の profiles[].metadata.settings.band_half_m を参照し、値が混在する場合の全体設定は null です。

### 0.20.0　Saving sections and checking sampling

Select Common span to intersect the source projections on each final axis, or Shortest common to centre the shortest such length within each span. Both operate at 100%. Red dashes mark extensions beyond the intersection. Check observed support after calculation. Automatic width can use a separate maximum per group. Lower and upper limits (0.1 to 5 m by default) also apply after blending.

Choose sounding layers and a survey date. Daily estimates use positions per layer, even outside the view. Set the margin to the analysis max gap. Blue points are inside, orange points are beyond the ends and grey points are outside. The selected row limits colouring to one line. With no selection the union is shown. Imbalance is the absolute difference in side counts divided by all candidates including on-axis points. Review one-sided samples, empty bands and overlap including margins. Elevation, boundary, isolation and track filters can change actual membership. Layers are counted separately. Above 200,000 points or 12 million point-line pairs per layer in the query, estimates are withheld. Verify actual sampling CSVs.

Check usage rights and enter the background credit before PNG export. The save dialog identifies matching confirmed layers in the current project by names, oriented endpoints and widths, including hidden layers. It does not search disk. Check the receipt and open the folder or Profiles. Direct mode shows the saved widths. Turn off planned widths to restore manual input. For mixed widths read context.band_half_by_id or profiles[].metadata.settings.band_half_m in analysis.json. The global band_half_m is null.

### 0.20.0　地図を見ながら計画条件を比較

「05 横断面解析 → 計画測線の人工デモ」または元候補から「計画条件で比較」を開きます。「背景・測点・寸法」で「背景地図」（初期設定はオフ）にチェックを入れ、登録済みのレイヤを選びます。ほかに候補があれば「＋ 背景を追加（任意）」が現れます。QGISのレイヤパネルで上にあるものほど手前です。1枚なら「全体の透明度」で調整します（0%は元の濃さ、100%は非表示）。複数枚なら下の画像が透けるように、初期設定では一番下を不透明度100%、その上の各層を70%にします。個別に変えた値はダイアログを閉じるまでレイヤごとに保持します。PNG保存時は選んだ背景全ての出典を合わせて160字以内で入力します。オンライン地図では配信元に表示範囲が伝わります。提供元の利用条件・出典表示を確認してください。デモ座標は架空で、実際の川とは対応しません。

測点レイヤは複数選べます。今版で検出した候補と同じ原本の測点レイヤがあれば自動選択します。旧版・再読込時は空の一時レイヤを避け、測点レイヤを選び直してください。表示中の点は採否判定前で、計算対象を指定する機能ではありません。測線間隔は平行な計画測線の軸の垂直距離、測線長は計画測線の端点間距離です。値の単位は m。計画測線（調整後）をオフにすると寸法と抽出帯も消えます。混雑時は下表で数値を確認します。表の行を選ぶと対応する測線が赤紫になります。地図上でホイール拡大縮小、左ドラッグ移動、全体表示が使えます。

表示の変更は出力・元レイヤを変更しません。計画条件を変更したら「比較を更新」してください。PNGの保存は任意です。地図の選択は次回には引き継ぎません。

### 0.20.0　Interactive plan preview

Open **05 → Survey plan demo** or select original candidates and open **Compare plans**. In the second tab, enable **Background** (off by default) and choose a project layer. If another layer is available, **+ Add background (optional)** appears. The top entry in the QGIS Layers panel draws in front. The transparency slider affects the entire stack (0% original, 100% hidden). With multiple layers the bottom starts at 100% opacity and upper layers at 70% so the lower image shows through. Each manual opacity setting stays with its layer until you close the dialog. Credit all backgrounds in the PNG credit field (160 characters total). Choose sounding layers separately. Online maps can disclose the viewed area to providers. Check usage and attribution terms. The artificial survey does not depict a real site.

New detections can select matching candidate points by survey hash. Recheck point layers after reopening or upgrading. Overlay points are unfiltered, not the profile sample. Dimensions in metres show perpendicular spacing between parallel proposals and endpoint length. Turning off Plan hides dimensions and bands. Use the table when labels cannot fit. Select a row to highlight the corresponding line in magenta. Scroll to zoom, drag to pan and use Fit all to reset. Display controls affect the preview only and reset on reopening. Recalculate after editing planning constraints.

## 使い方

1. 既存版と同じプラグインIDです。別のQGISプロファイル、空のプロジェクト、新しい出力先で試してください。「05 横断面解析 → 計画測線の人工デモ」で出力先を選ぶと、人工測深2日分から6本の元候補を検出し、3位置の計画と比較します。デモの計画値は現地の推奨値ではありません。
2. 実測では「05 → 測線の選択・統合・編集」で各日の候補を確認します。日が違っても同じ横断位置は同じID、異なる位置は別IDを割り当てます。IDが同じでも同一位置とは限りません。間隔制約を使うなら、連続するグループを途中で抜かずに選択します。分岐、扇形、欠番では間隔をオフにします。
3. 方向、重み、端点、距離・角度・共通率を選び「計画条件で比較」を開きます。通常は間隔と測線長が「調整しない」、抽出半幅が「断面で指定」です。従来の「診断して統合」も使えます。間隔・長さ・半幅を独立に指定して「比較を更新」。統合測線と計画測線を重ねて表示します。大きな移動・延長はグループの対応、観測支持、現場の計画を再確認します。
4. 「地図で確認へ」で確認して採用すると、未確定候補が追加されます。選択した3本だけを「選択線を確認し別名確定保存」でGeoPackageに保存します。条件は属性 details 内の plan に記録します。再試行時は元候補を選び直します。
5. 「05 → 研究断面・単日と比較」で「単日」、生測深点、確定測線、「測線直接」を選択。保存半幅の適用を確認し「測点別の採否・離隔CSVも保存（単日・確定）」をオンにして計算・全測線を保存します。帯半幅を手動変更するには「確定線に保存した計画半幅を使う」を解除してください。測線別指定のない半幅混在時や端点編集後は適用を停止します。生測点は単日用です。面測量TIN・IDWにはこの半幅を適用しません。

## 計算と解釈

- 元候補の検出、同一位置の統合、平行制約は従来と同じです。組内・平行化後の判定が不合格なら先に保留します。追加条件の調整率 w は 0～100% で、各量に対し調整前の値＋w/100 ×（目標値−調整前の値）を用います。半幅の「断面で指定」と0%では半幅を保存せず断面側の値を使います。
- 間隔は平行な軸の法線座標を昇順に並べ、隣同士の差を使います。自動は順位を説明変数、座標を目的変数とした切片付き最小二乗直線の傾きです。許容差を有効にすると混合後に目標±許容差まで各間隔を制限します。法線座標の平均を固定して並べ直し、平行化直後に対する各軸の横移動が上限を超えれば全体を保留します。上限は回転や延長を含みません。
- 測線長の自動値は調整前の測線長の中央値です。法線移動後の中点を固定して両端を等量調整します。「共通範囲外」は元候補を軸に投影した共通区間を外れる計画測線の長さです。水際や測点の支持長とは別に確認してください。
- 半幅は軸の片側分で、±2 mなら幅4 m。自動は各候補の横離隔P95に、その候補両端から計画測線の軸への最大垂直距離を加え、全候補または測線別の候補で最大をとります。混合後も設定した上下限を適用します。基準半幅は設定欄で指定します。未編集の検出候補が必要です。これは経験的な目安で、95%の採用や測位精度は保証しません。
- 中点RMSは元候補の中点から計画測線の軸への重み付き横離隔です。抽出帯が重なると、測点を複数断面で使うことがあります。点の移動や水深の変更は行いません。共通の測位偏りや全体の回転は独立した基準点で確認します。

## 確認ファイル

analysis.json の sections → profiles → metadata → sampling に支持長・支持率・採用行数・除外行数（無効座標を含む）・端点外行数・横離隔RMSが入ります。支持長は有効な線分長の和、支持率は支持長÷計画長です。*_sampling.csv の input_row は読み込み時の行番号、station_m は始点からの投影距離、left_offset_m は左側が正。used は線内採用、used_bracket は端点外の補間候補、excluded はその他の不採用、invalid_xy は座標無効です。端点外の点は最大欠測幅まで取り込めます。外挿しません。行番号と位置情報が結び付くため実測出力の共有範囲に注意してください。

## English guide

Use a separate QGIS profile and empty project. Start **05 → Survey plan demo** for two synthetic days. For field data, select original candidates, verify a shared group ID for each repeated position, and select consecutive positions without omissions. Open **Compare plans**, choose Off, Auto or Manual per rule, recalculate and inspect the map. Accept drafts and save the selected lines as a separate confirmed layer. To test sampling, choose the first raw day in single-day direct line mode, select the confirmed layer, use its saved half-width, enable the point audit and save all profiles.

The existing merge checks run first. Each active rule interpolates from baseline to target at the chosen percentage. Spacing needs parallel axes. Auto fits normal coordinate against consecutive physical rank by least squares. Optional tolerance clips blended gaps around the target. The mean offset is preserved. Excess lateral shift after the parallel step stops the plan. Manual and median lengths change symmetrically about the shifted midpoint. Auto uses the median baseline length. Check any length outside the shared projected span separately from observed support.

Auto half-width uses the largest candidate P95 cross distance plus that candidate's maximum endpoint offset from the new axis, clamped to the automatic limits before and after blending. This heuristic requires unedited detections. A saved half-width applies to direct profiles only and can be overridden. Undeclared mixed widths or moved lines require a new plan or manual width. Off and zero strength leave the width to the profile settings.

See details.plan in the layer, sampling in each profile's metadata in analysis.json and optional *_sampling.csv. The audit identifies input rows, along-axis station and signed left offset. Rows outside the endpoints may bracket interpolation within the maximum gap. Supported length is the sum of valid intervals. Lines may reuse observations. All geometry is for reference. Check independent controls for common bias. Keep field data and diagnostic outputs private.


### 計画測線の人工デモで2日間を比較する

05で測線を確定し、元の人工デモの生測深点を両日ともプロジェクトに残します。「研究断面・単日と比較」で「確定比較」を選び、「計画デモの補正済み測点を追加（2日分）」を押します。作業フォルダを選ぶと新しい plan_pair_… フォルダができます。既に2日分を登録しているときは SYNTH-100 の1月1日、1月2日を日付順に指定します。方式は「測線直接」。確定測線を指定し、計算して全測線を保存します。生測深点は単日の測線直接に使えます。

元デモと同じ仮想地形に水面100 mを設定しています。この仮定は同梱の人工デモ専用です。実測では水位と鉛直基準を資料で確認し、02で補正してください。両日で異なる測深位置や集約の影響で差が生じるため、支持率100%でも地形変化とは断定できません。

「測線間隔」は平行な計画測線間の垂直距離を示します。間隔が狭く文字が入らない場合は下表で確認します。表示切替は数値に影響しません。
直接断面では始点から終点を見て左を正とし、端点外の補助点を含む採用点で集計します。横離隔の絶対値が0.000001 m以下なら軸上に分類します。全点が左または全点が右なら「全点が片側」と表示します。位置精度の判定や棄却基準には使いません。

### Compare both synthetic transect surveys

Keep the two original plan demo raw layers and the confirmed lines. In 05 open the profile dialog, choose confirmed comparison and click **Add corrected points for both demo days**. Choose a working folder. A new plan_pair_… folder holds the synthetic workbook and results. If already registered, select SYNTH-100 on January 1 and 2 in that order. Select direct line mode and the saved lines, calculate and save all. Raw soundings remain available for single-day direct profiles.

Both demo days sample the same bed with an assumed water elevation of 100 m. This reference applies only to these fixtures. Sampling positions and aggregation can produce apparent changes even with full support. Use verified water observations and a common vertical datum for field surveys.

Normal spacing dimensions appear where parallel axes have enough room for a label. The table remains available at all scales. The signed left offset is positive to the left from start to end. Sampling counts include accepted bracketing points. The on-axis tolerance is 1e-6 m. The one-sided warning requires all used points on one side. Neither the counts nor the warning alters the profile.

The sampling record includes left_count, right_count, on_axis_count, on_axis_tol_m, mean_left_m and all_one_side. Signed means use the original offsets without rounding. The demo workbook covers 2000-01-01 09:00 through 2000-01-02 09:05 UTC+9 at five-minute intervals. The reference datum SYNTH-100 is synthetic.

### Preview limits / プレビューの制限

- 背景はプロジェクト登録済みの有効なラスタ、ベクタ、ベクタタイル。縮尺やサービスの制限で空白になる場合があります。重ねる測点は OGR またはメモリの点レイヤです。表示はレイヤごとに現在の表示範囲内の最大25,000点。省略表示時は拡大します。元の観測を間引いて計算することはありません。
- 検出時の原本ハッシュは測点候補の初期選択に使います。編集後の一致は保証しません。測点の表示位置は現在のレイヤ形状、解析の位置は入力記録に従います。
- プレビューの地図座標系はWGS84の楕円体正射図法。計算の局所東北座標との対応を検査します。変換できない場合は模式図のみ。選択は一時的です。PNG保存時には表示中の地図が画像に含まれます。
- The project background can be a raster, vector or vector tile. Scale limits and providers may return a blank map. For marker overlays choose OGR or memory point layers. Zoom in if more than 25,000 points per layer are visible. The display limit never applies to analysis. Hash matching identifies a source, not subsequent edits. Layer geometry is shown as is.
- The display uses ellipsoidal WGS84 orthographic projection checked against local EN. On CRS failure only the sketch remains. Background, view extent and layer options are temporary.
