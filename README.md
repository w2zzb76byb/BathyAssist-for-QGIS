# BathyAssist for QGIS

**Experimental 0.22.0-dev6**　Development build for testing. No DOI assigned. 動作確認用の開発版です。

Contact　ryuna.abe.dev@gmail.com

**dev6**　測深・水位で CSV、TSV、TXT、XLSX の混在に対応しました。02・07 で統合した読み取り専用の水位表と生測深点はレイヤパネルから確認でき、次回の入力にも使えます。03・05・06 の背景地図は、1枚選ぶと追加欄が現れ、QGIS のレイヤパネルの順で重なります。[使い方と保存時の注意](bathyassist_qgis/README_JA.md)

**dev6**　Mix sounding and gauge files, reuse merged inputs and stack project backgrounds in panel order with per-layer opacity. Review copied files before sharing a run directory. [Guide](bathyassist_qgis/README_EN.md)

**dev5**　01・03・04 の「XYZ…」から補正済みの CSV・TSV・XYZ・TXT・Excel を読み込みます。水平座標系、列の順序、底面標高または符号付き水深、Z 単位を指定できます。変換先を選んで座標 CSV を保存できます。鉛直基準は変換しません。

**dev5**　Map corrected XYZ columns and horizontal CRSs in 01, 03 and 04. Export points in an optional target CRS or use them directly for bed and storage analysis. [操作ガイド](bathyassist_qgis/README_JA.md) · [User guide](bathyassist_qgis/README_EN.md)

02では複数の測深CSVを個別保存または1調査に統合できます。07は比較元・比較先ごとに統合できます。水位の加重平均は任意で、初期設定は完全一致です。

**dev4**　03の河床標高図・04の面比較・07の一括解析で「貯水容量と H–V・H–A 曲線を計算」を選べます。上下限と指定水位を入力すると、起点とつながる範囲の容量、水面積、有効容量、2時期の容量差を保存します。初期設定はオフです。

**dev4**　Select storage in 03, 04 or 07 to compute connected storage, water area and usable volume between two levels. Compare two surveys on common support. [計算手順と適用範囲](bathyassist_qgis/README_JA.md) · [Instructions and limitations](bathyassist_qgis/README_EN.md)

**dev3**　02・07では、独立した水位計の標準不確かさから重みを自動計算します。3台以上の全機器で30時刻以上が一致するときは同時観測からの推定も選べます。04・05・07では測点の記録を使って一律の検出限界を設定できます。同じ機器の分割ファイルには完全一致を使います。

**dev3**　Weight independent gauges by standard uncertainty or estimate random errors from at least 30 simultaneous observations across three or more instruments. Link corrected observations to a uniform detection limit in 04, 05 and 07. Keep strict matching for parts of a single log. [計算と適用範囲 / Model and limitations](bathyassist_qgis/MINLOD.md)

[測深CSVの統合と水位の重み付け](bathyassist_qgis/README_JA.md) · [Sounding CSVs and optional water-level weights](bathyassist_qgis/README_EN.md)

「BathyAssist について」から「使い方」と「不具合報告・改善要望」を開けます。「環境情報をコピー」はOS名とソフトの版だけをコピーします。投稿は自動で行いません。公開されるGitHub Issuesには実測データ、位置、個人情報を載せないでください。

Open About BathyAssist for the user guide and GitHub Issues. Copy environment copies only the OS family and software versions. Nothing is submitted automatically. Keep field data, locations and personal information out of public issues.

**0.22.0-dev6 · Experimental**　[Archive DOI / 旧版 0.21.0 のDOI](https://doi.org/10.5281/zenodo.25707278) ·　[日本語の操作ガイド](bathyassist_qgis/README_JA.md) · [English user guide](bathyassist_qgis/README_EN.md) · [Changelog](CHANGELOG.md) · [Release checks / 更新と検証](RELEASE.md)

横断面の集計版ZIPは、位置・日時・測線名を除いた比較表と条件を作ります。通常保存を維持し、ZIP作成は初期状態でオフです。反復比較では片方のコロンだけを入力しても時刻を認識します。

Export full section reports or a reduced comparison summary, with an optional bilingual guide. Existing folders remain available. Use a separate project and retain original observations during upgrades. ZIP generation is opt-in. No report is uploaded automatically.

### 検出限界

「05」で確定比較か反復比較を計算し、右端の「検出限界」タブを開きます。「04」の河床面は積算閾値を使います。初期設定はオフです。手動または標準不確かさから計算した閾値を使い、適用前後の堆積と侵食を5段階で確認できます。[計算・出力・人工例](bathyassist_qgis/MINLOD.md)を参照してください。

反復は「開始」「終了」に 090113 または 09:01:13 と入力できます。開始と終了の両方を含みます。A の終了より後に B を開始してください。

### Minimum level of detection

Open minLoD after a confirmed comparison or a repeat in 05. For bed surfaces use the integration threshold in 04. Choose a manual limit in metres or propagate standard uncertainties. Compare five thresholds on fixed support. See [method and exports](bathyassist_qgis/MINLOD.md). Repeat windows accept 090113 or 09:01:13 and include both ends.

### 再現性・差分

確定比較の計算後に「再現性・差分」を開きます。同日1レイヤからの往復は「反復比較（1レイヤ・2時間帯）」を使います。r と R²、標高差、横離隔、出力ファイルの読み方は[操作例・計算式](bathyassist_qgis/COMPARISON.md)をご覧ください。

計画画面の灰は検出測線、橙破線は統合測線（調整前）、青緑は計画測線（調整後）です。断面の計算ボタンは入力欄のスクロール領域の下に固定しました。

### Repeat / differences

Calculate a confirmed comparison or choose two non-overlapping time windows on one corrected day. Open Repeat / differences for length-weighted elevation statistics and direct sounding offsets. See the [comparison guide](bathyassist_qgis/COMPARISON.md) for definitions, output units and limitations.

### 確定保存と日別の確認

1. 「05 → 計画測線の人工デモ」を開き、計画条件を選んで「比較を更新」。長さの「自動・共通範囲」は調査ごとの候補を各測線の軸に投影し、その重なりの両端を使います。「自動・最短共通長」は最短の重なりにそろえて各範囲の中央に配置します。両方とも調整率は100%固定です。調整しない・指定・自動の中央値方式も選べます。赤破線は共通範囲外です。実際の支持範囲は計算後に判定します。
2. 抽出半幅を自動にしたら「全測線共通」か「測線別」を選び、上下限（初期値0.1〜5 m）を確認します。混合後も上下限を適用します。測線別は対象の組内で最大値を採ります。
3. 「背景・測点・寸法」で測点と調査日を選択。「日別の採用見込み」の行を選ぶと対象線が強調されます。色分けは選択線が対象で、未選択なら全線の和集合です。青は帯内、橙は端外候補、灰は帯外。端外余裕は解析の最大欠測幅と合わせてください。偏在率は左右数の差の絶対値を軸上も含む見込み数で割ります。片側のみ・候補なし・端外余裕を含む帯の重なりを確認します。
4. 見込みは測点レイヤ別の位置集計で、拡大しても同じです。日付不明はレイヤ名を確認。同日複数レイヤの重複、欠測標高・外周・軌跡・孤立点などは調整しません。範囲内が1レイヤ20万点または点数×測線数が1200万を超えた場合、集計を保留します。実際の採否は計算結果と採否CSVで確認してください。
5. 「PNG保存」で現在の範囲を画像化できます。表示する背景の利用条件と出典を確認し「PNG 背景出典」に記入してください。地図の再配布や調査位置の公開には注意してください。
6. 「地図で確認へ」→候補を採用→「選択線を確認し別名確定保存」。保存中は再実行を止めます。現在のプロジェクトに同じ名称・向き付き端点・計画半幅の確定測線一式があれば再保存前に確認します。非表示も対象です。外したレイヤやディスク全体は検索しません。完了画面で本数・名前・長さ・半幅・保存先を確認し「横断面解析へ」。測線直接で計画半幅を確認します。手動値はチェックを外すと復元されます。個別幅は analysis.json の context.band_half_by_id と各断面の profiles[].metadata.settings.band_half_m を参照し、値が混在する場合の全体設定は null です。

### Saving sections and checking sampling

Select Common span to intersect the source projections on each final axis, or Shortest common to centre the shortest such length within each span. Both operate at 100%. Red dashes mark extensions beyond the intersection. Check observed support after calculation. Automatic width can use a separate maximum per group. Lower and upper limits (0.1 to 5 m by default) also apply after blending.

Choose sounding layers and a survey date. Daily estimates use positions per layer, even outside the view. Set the margin to the analysis max gap. Blue points are inside, orange points are beyond the ends and grey points are outside. The selected row limits colouring to one line. With no selection the union is shown. Imbalance is the absolute difference in side counts divided by all candidates including on-axis points. Review one-sided samples, empty bands and overlap including margins. Elevation, boundary, isolation and track filters can change actual membership. Layers are counted separately. Above 200,000 points or 12 million point-line pairs per layer in the query, estimates are withheld. Verify actual sampling CSVs.

Check usage rights and enter the background credit before PNG export. The save dialog identifies matching confirmed layers in the current project by names, oriented endpoints and widths, including hidden layers. It does not search disk. Check the receipt and open the folder or Profiles. Direct mode shows the saved widths. Turn off planned widths to restore manual input. For mixed widths read context.band_half_by_id or profiles[].metadata.settings.band_half_m in analysis.json. The global band_half_m is null.

### 地図を見ながら計画条件を比較

「05 横断面解析 → 計画測線の人工デモ」または元候補から「計画条件で比較」を開きます。「背景・測点・寸法」で「背景地図」（初期設定はオフ）にチェックを入れ、登録済みのレイヤを選びます。ほかに候補があれば「＋ 背景を追加（任意）」が現れます。QGISのレイヤパネルで上にあるものほど手前です。1枚なら「全体の透明度」で調整します（0%は元の濃さ、100%は非表示）。複数枚なら下の画像が透けるように、初期設定では一番下を不透明度100%、その上の各層を70%にします。個別に変えた値はダイアログを閉じるまでレイヤごとに保持します。PNG保存時は選んだ背景全ての出典を合わせて160字以内で入力します。オンライン地図では配信元に表示範囲が伝わります。提供元の利用条件・出典表示を確認してください。デモ座標は架空で、実際の川とは対応しません。

測点レイヤは複数選べます。今版で検出した候補と同じ原本の測点レイヤがあれば自動選択します。旧版・再読込時は空の一時レイヤを避け、測点レイヤを選び直してください。表示中の点は採否判定前で、計算対象を指定する機能ではありません。測線間隔は平行な計画測線の軸の垂直距離、測線長は計画測線の端点間距離です。値の単位は m。計画測線（調整後）をオフにすると寸法と抽出帯も消えます。混雑時は下表で数値を確認します。表の行を選ぶと対応する測線が赤紫になります。地図上でホイール拡大縮小、左ドラッグ移動、全体表示が使えます。

表示の変更は出力・元レイヤを変更しません。計画条件を変更したら「比較を更新」してください。PNGの保存は任意です。地図の選択は次回には引き継ぎません。

### Interactive plan preview

Open **05 → Survey plan demo** or select original candidates and open **Compare plans**. In the second tab, enable **Background** (off by default) and choose a project layer. If another layer is available, **+ Add background (optional)** appears. The top entry in the QGIS Layers panel draws in front. The transparency slider affects the entire stack (0% original, 100% hidden). With multiple layers the bottom starts at 100% opacity and upper layers at 70% so the lower image shows through. Each manual opacity setting stays with its layer until you close the dialog. Credit all backgrounds in the PNG credit field (160 characters total). Choose sounding layers separately. Online maps can disclose the viewed area to providers. Check usage and attribution terms. The artificial survey does not depict a real site.

New detections can select matching candidate points by survey hash. Recheck point layers after reopening or upgrading. Overlay points are unfiltered, not the profile sample. Dimensions in metres show perpendicular spacing between parallel proposals and endpoint length. Turning off Plan hides dimensions and bands. Use the table when labels cannot fit. Select a row to highlight the corresponding line in magenta. Scroll to zoom, drag to pan and use Fit all to reset. Display controls affect the preview only and reset on reopening. Recalculate after editing planning constraints.

### 計画測線の人工デモで2日間を比較する

05で測線を確定し、元の人工デモの生測深点を両日ともプロジェクトに残します。「研究断面・単日と比較」で「確定比較」を選び、「計画デモの補正済み測点を追加（2日分）」を押します。作業フォルダを選ぶと新しい plan_pair_… フォルダができます。既に2日分を登録しているときは SYNTH-100 の1月1日、1月2日を日付順に指定します。方式は「測線直接」。確定測線を指定し、計算して全測線を保存します。生測深点は単日の測線直接に使えます。

元デモと同じ仮想地形に水面100 mを設定しています。この仮定は同梱の人工デモ専用です。実測では水位と鉛直基準を資料で確認し、02で補正してください。両日で異なる測深位置や集約の影響で差が生じるため、支持率100%でも地形変化とは断定できません。

### Compare both synthetic transect surveys

Keep the two original plan demo raw layers and the confirmed lines. In 05 open the profile dialog, choose confirmed comparison and click **Add corrected points for both demo days**. Choose a working folder. A new plan_pair_… folder holds the synthetic workbook and results. If already registered, select SYNTH-100 on January 1 and 2 in that order. Select direct line mode and the saved lines, calculate and save all. Raw soundings remain available for single-day direct profiles.

Both demo days sample the same bed with an assumed water elevation of 100 m. This reference applies only to these fixtures. Sampling positions and aggregation can produce apparent changes even with full support. Use verified water observations and a common vertical datum for field surveys.


**05 横断面解析 → 計画測線の人工デモ** で、間隔・測線長・抽出半幅の変更を統合測線（調整前）と比較できます。[計算条件と出力 / Methods and outputs](bathyassist_qgis/PLAN.md)

Choose **05 → Survey plan demo** to compare spacing, length and sampling half-width against the existing transect workflow.

[![DOI for all versions · 10.5281/zenodo.25487360](https://zenodo.org/badge/DOI/10.5281/zenodo.25487360.svg)](https://doi.org/10.5281/zenodo.25487360)

**0.22.0-dev6**　01で生測深点を登録 → 03で生測深点を選択 → 地点を確認して作図。水位記録は不要。未補正の図には観測中の水位変動が含まれます。補正水深が必要な場合は02を先に実行します。

Raw area survey → 03 for an uncorrected depth map. Choose a site when prompted. Changing water levels affect raw depths. Use 02 first for corrected maps.

> **0.22.0-dev6 · Experimental**　[Archive DOI / 旧版 0.21.0 のDOI](https://doi.org/10.5281/zenodo.25707278) · — Same plugin ID as BathyAssist 0.15.3 and 0.11.0. Use a fresh QGIS profile, a new project and an empty output folder. Keep the original project, source observations and previous installer. Re-import data for this release. Existing layers, settings and saved runs are not automatically migrated.
>
> **0.15.3、0.11.0 と同じIDの実験版** — 新しいQGISプロファイル・プロジェクト・空の出力先を使ってください。旧プロジェクト、観測原本、旧インストーラーは保管し、原本から再登録します。旧レイヤや設定、解析結果の自動移行には対応していません。

## 03でどちらを選ぶか

- 水面からの深さを見るときは「等水深線図の作成」を選びます。01の生測深点なら観測時の水面、02の補正済み測点なら基準水面から下向きに測った深さです。
- 川底の高さを見るときは「河床標高図の作成（1回分の調査）」を選びます。旧称は「単日河床面」です。水面標高のある面測量の補正結果を1回分使います。基準水面が標高10 m、補正水深が2 mなら川底は標高8 mです。等高線は06で「河床標高 m」と「等値線を作成」を選びます。
- 2回の調査の堆積・侵食を見るときは04に補正済み測点を2組指定できます。両方の高さの基準と補間の支持範囲を確認してください。

### 複数日の時刻と4分割図の見方

- 「調査時刻の表示」で「異日・単日もレイヤ名に時刻を表示」をオンにして「OK」を押すと、複数日の水位記録も開始・終了の両方に日付が付きます。表示は観測期間の両端で、途中の欠測の有無は別途確認してください。自分で変更した名前は保ちます。比較用の測深データは従来どおり1日分ずつ登録します。
- 背景地図付きの4分割図では、右下の「補間の支持区分」で外周の外と除外域が透明になります。灰色は解析範囲内で両日とも補間できない場所です。通常版では引き続き領域外は白です。保存済みの図を更新するには06から新しく作図します。

### Multi-day times and the support panel

- In Survey time display, enable Always show times in layer names and select OK. Both endpoints of multi-day records include the date. Check for gaps separately. Custom names are preserved. Continue registering one day per sounding survey for comparisons.
- In four-panel basemap copies, the lower-right panel shows the map outside the perimeter and inside exclusions. Grey means neither survey supports the cell within the domain. Standard copies retain white outside. Generate a new map in 06 to update previously exported figures.

### 4図の縮尺と処理中の操作

- 06から新しく作った4分割図では、右下の「縮尺（4図共通）」を同じページの4面に使えます。背景地図付き版は表示範囲が広いため、そのページのバーを読み取ってください。バーは左上の比較元に連動します。レイアウトを手で編集したら、各面の縮尺が同じか確認してください。
- 処理中に別の取り込みを選ぶと案内が出ます。最初の処理が完了してから再度選んでください。待ち行列には入りません。中断するには「処理を中断」を選びます。

### Reading the scale and starting another task

- In new four-panel layouts from 06, the bottom-right scale applies to all four maps on that page. The basemap copy has a wider view and its own scale. The bar follows the top-left baseline map. Recheck all four scales after manually editing a layout.
- If a task is running, wait for it to finish and retry the action. Blocked requests are not queued. The cancel command remains available.

## 06で背景地図付きの4分割図も保存する

1. 利用できる背景画像を位置情報付きラスターとしてQGISに登録します。初期設定では背景を出力しません。
2. 06の4分割図で「背景地図付きも保存」をオンにします。派生図では先に「派生4分割図も作成」をオンにします。1枚選ぶと、ほかに候補があれば次の選択欄が現れます。QGISのレイヤパネルで上にあるものが手前です。例えば航空写真を下にして不透明度100%、その上に標高のGeoTIFFを置いて50%にします。初期値は各70%です。選択を変えると出典欄が空になるので、最後に全ての出典を合わせて110字以内で入力してください。地図の利用・転載条件を確認してください。既存のオンラインレイヤは描画時に通信することがあります。
3. 通常版の保存後、同じフォルダに末尾が _basemap のPNGとPDFを作ります。背景版は4面とも中心を保ち、表示範囲の幅と高さを通常の1.2倍にします。背景は位置の参考です。解析範囲と計算値は変わりません。保存通知で開く図を選べます。書き出し後に出典と描画範囲、欠けの有無を確認してください。

## Which map in 03?

- Choose depth for distance down from the water surface. Raw soundings use the observed water surface. Corrected soundings use the reference surface.
- Choose bed elevation for the height of the bed. Use one corrected area survey with water surface elevations. A reference surface at 10 m and corrected depth of 2 m give a bed elevation of 8 m. Add contours in 06 by selecting bed elevation and enabling contours.
- For changes, supply two corrected surveys directly in 04. Check the vertical datum and common support.

## Optional basemap in 06

Add georeferenced rasters to QGIS. Select “Also save with basemap” on the four-panel form. For derived maps, enable four panels first. Choose a raster. Another row appears if more are available. Layers higher in the QGIS Layers panel draw in front. For example, place an elevation GeoTIFF at 50% opacity above an aerial photo at 100%. Each raster starts at 70%. Changing the selection clears the credit field. Enter the combined credit last (110 characters total). Check reuse terms. Existing online layers may make requests when rendered. The default is off.

Standard files are saved first. Additional PNG and PDF copies ending in _basemap use the same centre across all four panels, with the width and height of the view enlarged by 20% for context. Results and analysis extent stay unchanged. Choose a version from the notification. Check the credit and coverage in the exported files.


**0.22.0-dev6 · Experimental**　[Archive DOI / 旧版 0.21.0 のDOI](https://doi.org/10.5281/zenodo.25707278) ·

Author: Ryuna Abe  
Development assistance: ChatGPT (OpenAI)

**GPL-3.0-or-later** · [Source](https://github.com/w2zzb76byb/BathyAssist-for-QGIS) · [Issues](https://github.com/w2zzb76byb/BathyAssist-for-QGIS/issues)

### Citation example for 0.21.0 / 旧版の引用例

Ryuna Abe ([ORCID](https://orcid.org/0009-0009-9637-5096)). *BathyAssist for QGIS*, version 0.21.0 [software]. Experimental. [https://doi.org/10.5281/zenodo.25707278](https://doi.org/10.5281/zenodo.25707278).

The badge links to [all versions](https://doi.org/10.5281/zenodo.25487360). Please cite the version used in your analysis. Record the input data, vertical datum, interpolation settings and analysis domain separately.

バッジは全版共通のDOIです。論文には解析で使用した版のDOIを記載してください。使用データ、標高の基準、補間条件、集計範囲も別途記録してください。

BathyAssist compares repeated sonar surveys in QGIS. Import soundings, match water-level observations, inspect supported bed surfaces, estimate deposition and erosion and export repeatable cross-sections. The four-panel map shows both dates, their difference and interpolation support.

BathyAssist は、測深データと水位記録の対応付け、河床面の生成、2時期の河床変動量の集計、固定測線での横断面比較をQGIS上で行う研究用プラグインです。4分割図には両日の河床面、標高差、補間の支持区分を並べます。

[English guide](bathyassist_qgis/README_EN.md) · [日本語の操作ガイド](bathyassist_qgis/README_JA.md) · [FAQ](bathyassist_qgis/FAQ.md) · [Changes](CHANGELOG.md) · [Dependencies](bathyassist_qgis/THIRD_PARTY.md) · [Licence](LICENSE)

## Single-survey depth maps / 等水深線図

For a single raw area survey use 01 then 03. For corrected maps import the water workbook as well and run 02 before 03. Both routes support an optional A4 PDF/PNG. Missing positions stay out of spatial analysis. A water level alone is sufficient for a relative depth map. See the guides for input limits and checks.

未補正は01から03へ進みます。水位記録を使う場合は02で補正してから03で作図します。水位だけの観測でも基準水位に対する水深図を作成できます。岸と未測域は外周・除外域で確認してください。

In 05, corrected profile heights marked for review or lacking quality clearance can change compared with older builds. See [CHANGELOG](CHANGELOG.md) for the affected cases. 補正済み横断面の要確認行の扱いを修正しました。再計算の要否は更新履歴で確認してください。

## Try the example / 人工デモ

1. In QGIS, choose **Plugins → Manage and Install Plugins → Install from ZIP**. Select the installer **BathyAssist_for_QGIS_v0.22.0-dev6.zip**. Keep earlier projects and run folders intact. Restart QGIS.
2. Choose **BathyAssist → Synthetic demo** and a writable folder. Inspect the raster and the shared area. The bundled example contains simulated observations.
3. Choose **06 Create outputs → Four-panel map, PNG and PDF**. Select the change layer. Check the legend and both saved figures.

QGISの「ZIPからインストール」でプラグイン本体を指定します。再起動後、「人工デモ」→「06 成果物の作成」→「4分割図・PNG・PDF」で操作を確認できます。表示言語はQGISが日本語のとき日本語、それ以外は英語です。

The QGIS application language selects the interface and new figures. BathyAssist displays Japanese when QGIS uses Japanese and English otherwise. Restart QGIS after changing language. This build targets QGIS 3.40–3.x and 4.x with Python 3.10 or later, NumPy, SciPy, Matplotlib, GDAL/OGR and PROJ. Contours need ContourPy. Check availability in the QGIS Python environment. Some platform combinations remain untested.

## XLSX safety / 水位表の読み込み

Use the 0.22.0-dev6 installer for water workbooks. BathyAssist reads the first or explicitly selected internal worksheet with QGIS Qt and rejects DTDs, external worksheet targets and oversized XML. The guides give the limits. Versions through 0.8-alpha use an older XML reader. Avoid opening untrusted workbooks with older releases.

水位表の読み込みには0.22.0-dev6を使ってください。QGIS付属のQtでブック内の先頭シートまたは列割当で選択したシートを読みます。外部シート参照、DTDや上限を超えるXMLがある場合は停止します。旧版で入手元の不明な水位表を開かないでください。

## Interpretation / 読み方

Change is target minus baseline. A positive value indicates deposition. Each retained cell contributes its full area according to its centre. Check boundary overlap, gaps and vertical references before reporting. A datum name alone does not verify the reference. The user must confirm source evidence. The software does not certify accuracy.

差は比較先から比較元を引き、正を堆積とします。採用セルの面積は全体を集計します。外周・除外域に重なる部分は境界診断で確認してください。鉛直基準は資料に基づいて照合し、未確認の結果は参考に留めてください。

## Reproduce the build

From the source root, use the Python environment supplied with QGIS.

~~~sh
python build.py --release
python run_tests.py
~~~

The installer is built from the reviewed file list in manifest.json. The test runner verifies the archive against those files and runs the suite in a disposable directory. Numeric regression fixtures were created on Linux. Review cross-platform differences before drawing conclusions. The optional check_packages.py accepts a directory containing the current installer and the original v0.7-alpha example ZIP. The built-in demo needs no separate download.

## Development checks / 開発時の確認

Aim for zero Flake8 findings on each revision. In a separate development environment, run the commands below from the source root. The first checks the plugin. The second includes build scripts and tests. Repeat the first in a clean directory containing the extracted installer. Record the Flake8 version and counts. Explain any remaining issue and preserve behavior and test coverage. Flake8 is optional for development and is not loaded by the plugin.

改修ごとに、配布本体と開発用コードの両方で Flake8 の指摘0件を目標にします。開発環境でソースのルートから下記を実行し、配布ZIPを単独で展開した場所でも本体を確認します。指摘を隠す設定を追加せず、計算結果・互換性・試験内容を守ります。残る指摘は件数と理由を記録します。QGISでの利用に Flake8 の導入は不要です。

~~~sh
python -m flake8 --version
python -m flake8 --isolated --count --statistics bathyassist_qgis
python -m flake8 --isolated --count --statistics .
~~~

## Privacy and maintenance / 公開時の注意

Use only synthetic data in issue reports. Include the version, reproducible steps and the reviewed RX diagnostic line. Keep maps, coordinates, survey data, local file paths, identifiers and full logs private. No individual support, maintenance schedule or endorsement by OpenAI is promised.

不具合報告は人工データの再現手順と環境情報を中心にしてください。実測データ・位置・画面写真・パス・詳細ログ・確認者情報は公開しないでください。個別対応や保守期間の保証はありません。

### Survey times in 0.22.0-dev6
Same-day surveys automatically show local time ranges in layer names and figures. For other dates and single surveys, use the survey time menu to enable each separately. Confirm settings to refresh recognised automatic names. Re-export existing figures. Same-day comparisons require complete, strictly ordered time ranges. Sample filenames use ASCII.

### 地点ごとに作図する

01の列選択では先頭25行に続くデータも含め最大4096行から、0・欠測・-9999を除く数値の整数部の最頻値を表示します。列の割り当ては原本でも確認してください。
複数地点の拡大では通常は表示だけ変わります。「この地点のみ有効」を選び保存先を指定すると、座標のある対象地点の測点を別版として保存します。全地点版は非表示になり、解析候補から外れます。座標欠測行は全地点版に保持します。01で地点版の拡大を開き「全地点を復元」を選ぶと全地点版に戻ります。地点版のファイルと作成済み成果は残ります。
03の外周は「地図で描く」で指定できます。先に保存先を確認してください。

### Working with sites

Column hints show common integer parts from up to 4096 rows, skipping zero, missing values and -9999. Verify assignments. Zoom alone retains all sites. In 01 choose a single-site copy and destination to use only located rows at that site. The hidden original retains all rows. Reopen zoom to restore all sites. Saved files remain. In 03 set a destination before drawing the boundary.

### 0.22.0-dev6 の操作

- 01「列を選んで取り込む」で、Excelの日付と時刻が同じ列にある場合は「日付列」を空欄にし「時刻または日時」にその列を指定します。日付列と同じ列を指定しても構いません。シート、開始・終了行、先頭と末尾の日時、単位を確認してください。時刻だけの場合は開始日が必要です。1904日付システムは対象外です。
- 列見出しに EL.m や水面標高がある場合、ELとして使う設定を提案します。実際の水面標高ならチェックし、水面標高の別列は「—」にします。ELはミリ秒単位、相対水位は秒単位です。日時一体型の相対水位では秒境界から1ミリ秒以内のずれを丸め、より大きい端数は停止します。高さ基準の根拠は別途確認します。
- 03のA4出力で「背景地図付きも保存」をオンにし、背景ラスターを選びます。06と同じく、追加欄から複数枚を選べます。QGISのレイヤパネルの順で上ほど手前になります。各レイヤの不透明度を調整し、最後に全ての出典を合わせて110字以内で入力します。先に通常版を保存し、print/depth_basemap.pdf と同名PNGを追加します。オンライン地図は選択したレイヤの提供先にQGISから通信する場合があります。利用・転載条件と必要な出典表記を確認し、タイルの空白・欠落がないか目視してください。背景は測量位置を補正しません。
- 面比較ではメッセージバーに工程、進捗、経過時間を表示します。割合は工程ごとの目安で、残り時間の予測ではありません。格子保存後の索引作成中は中断の反映が遅れる場合があります。
- 05の暫定比較では両日を表示して「堆積・侵食（参考表示）」を選択できます。色面は共通の連続支持区間の高低差です。高さ基準の差も色に反映されるため、堆積・侵食の確定や断面積算定には使えません。

### Working with 0.22.0-dev6

- In 01 choose one timestamp column and leave Date empty or select the same column. Check bounds, date, units and time zone. Times alone still require a start date. EL.m headings suggest using the level as elevation. Verify this before importing. EL keeps milliseconds. Combined timestamps for relative levels must be within 1 ms of a whole second. The 1904 date system remains unsupported.
- In 03 enable A4 and the optional basemap. Select one or more project rasters as in 06. The top layer in the QGIS Layers panel draws in front. Set opacity for each, then enter the combined credit (110 characters total). Ordinary files are saved first, followed by print/depth_basemap.pdf and the corresponding PNG. Online layers can request tiles from their provider. Check reuse permissions, credits and missing tiles.
- Area calculations show stage, approximate progress and elapsed time. Indexing may delay cancellation.
- In 05 turn on preview shading with both dates visible. Datum offsets may mimic changes. Preview figures remain for review only, without area totals.

### 保存した図をその場で開く

- 03でA4出力を選ぶと、作図後に「PDFを開く」「画像を開く（PNG）」「保存先を開く」が使えます。背景地図付きも作った場合は「開く図」で切り替えます。背景版だけ作成に失敗したときは、表示された注意を確認して通常版を開けます。
- 05では保存した測線を選べます。暫定比較の参考図は高さ基準が未確認で、正式な積算には使えません。06の横断面図はPNGのみです。06の4分割図ではレイアウト上部の保存通知から開けます。
- ファイルはボタンを押したときに既定のアプリで開きます。開かずに続けるときは「閉じる」または Esc を使います。4分割図の通知はそのままでも消えます。ファイルが開けない場合は保存先の表示を確認し、ファイルの有無とアプリの関連付けを確認してください。

### Open a saved figure

- For A4 exports in 03, use **Open PDF**, **Open image (PNG)** or **Open output folder**. Select the standard or basemap copy when both are available. If only the basemap export fails, the standard copy remains available with a warning.
- In 05 choose a saved section. Preview figures retain their datum warning and cannot be used for formal quantities. In 06 the section images are PNG only. Use the existing notification at the top of the layout to open a four-panel export.
- A button opens one file in its default application. Close or press Esc to continue without opening anything. The layout notification also disappears on its own. If opening fails, check the displayed folder, file and default application.

### 0.17.0 人工地形での比較試験 / Paired synthetic benchmark

From the source root with QGIS Python, run `python tests/benchmark17.py new_results --reps 30 --workers 3`. Use a new directory. The experiment includes failed attempts and a complete-case comparison. Do not use synthetic error magnitudes as field accuracy or select a default threshold from this experiment.
