# BathyAssist for QGIS

[![DOI for all versions · 10.5281/zenodo.25487360](https://zenodo.org/badge/DOI/10.5281/zenodo.25487360.svg)](https://doi.org/10.5281/zenodo.25487360)

**0.15.3**　01で生測深点を登録 → 03で生測深点を選択 → 地点を確認して作図。水位記録は不要。未補正の図には観測中の水位変動が含まれます。補正水深が必要な場合は02を先に実行します。

Raw area survey → 03 for an uncorrected depth map. Choose a site when prompted. Changing water levels affect raw depths. Use 02 first for corrected maps.

> **0.15.3 · Experimental** — Same plugin ID as BathyAssist 0.11.0. Use a fresh QGIS profile, a new project and an empty output folder. Keep the original project, source observations and previous installer. Re-import data for this release. Existing layers, settings and saved runs are not automatically migrated.
>
> **0.11.0 と同じIDの実験版** — 新しいQGISプロファイル・プロジェクト・空の出力先を使ってください。旧プロジェクト、観測原本、旧インストーラーは保管し、原本から再登録します。旧レイヤや設定、解析結果の自動移行には対応していません。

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
2. 06の4分割図で「背景地図付きも保存」をオンにしてレイヤ、不透明度、出典を指定します。派生図では先に「派生4分割図も作成」をオンにします。地図の利用・転載条件を確認してください。既存のオンラインレイヤは描画時に通信することがあります。
3. 通常版の保存後、同じフォルダに末尾が _basemap のPNGとPDFを作ります。背景版は4面とも中心を保ち、表示範囲の幅と高さを通常の1.2倍にします。背景は位置の参考です。解析範囲と計算値は変わりません。保存通知で開く図を選べます。書き出し後に出典と描画範囲、欠けの有無を確認してください。

## Which map in 03?

- Choose depth for distance down from the water surface. Raw soundings use the observed water surface. Corrected soundings use the reference surface.
- Choose bed elevation for the height of the bed. Use one corrected area survey with water surface elevations. A reference surface at 10 m and corrected depth of 2 m give a bed elevation of 8 m. Add contours in 06 by selecting bed elevation and enabling contours.
- For changes, supply two corrected surveys directly in 04. Check the vertical datum and common support.

## Optional basemap in 06

Add a georeferenced raster to QGIS. Select “Also save with basemap” on the four-panel form, then choose the raster, opacity and credit. For derived maps, enable four panels first. Check reuse terms. Existing online layers may make requests when rendered. The default is off.

Standard files are saved first. Additional PNG and PDF copies ending in _basemap use the same centre across all four panels, with the width and height of the view enlarged by 20% for context. Results and analysis extent stay unchanged. Choose a version from the notification. Check the credit and coverage in the exported files.


**0.15.3 · Experimental**

Author: Ryuna Abe  
Development assistance: ChatGPT (OpenAI)

**GPL-3.0-or-later** · [Source](https://github.com/w2zzb76byb/BathyAssist-for-QGIS) · [Issues](https://github.com/w2zzb76byb/BathyAssist-for-QGIS/issues)

### Citation / 引用

Ryuna Abe ([ORCID](https://orcid.org/0009-0009-9637-5096)). *BathyAssist for QGIS*, version 0.15.3 [software]. Zenodo. [10.5281/zenodo.25563373](https://doi.org/10.5281/zenodo.25563373) · [Citation metadata](CITATION.cff).

The badge links to [all versions](https://doi.org/10.5281/zenodo.25487360). Please cite the version used in your analysis. Record the input data, vertical datum, interpolation settings and analysis domain separately.

冒頭のバッジは全版共通のDOIです。論文には解析で使用した版のDOIを記載してください。使用データ、標高の基準、補間条件、集計範囲も別途記録してください。

BathyAssist compares repeated sonar surveys in QGIS. Import soundings, match water-level observations, inspect supported bed surfaces, estimate deposition and erosion and export repeatable cross-sections. The four-panel map shows both dates, their difference and interpolation support.

BathyAssist は、測深データと水位記録の対応付け、河床面の生成、2時期の河床変動量の集計、固定測線での横断面比較をQGIS上で行う研究用プラグインです。4分割図には両日の河床面、標高差、補間の支持区分を並べます。

[English guide](bathyassist_qgis/README_EN.md) · [日本語の操作ガイド](bathyassist_qgis/README_JA.md) · [FAQ](bathyassist_qgis/FAQ.md) · [Changes](CHANGELOG.md) · [Dependencies](bathyassist_qgis/THIRD_PARTY.md) · [Licence](LICENSE)

## Single-survey depth maps / 等水深線図

For a single raw area survey use 01 then 03. For corrected maps import the water workbook as well and run 02 before 03. Both routes support an optional A4 PDF/PNG. Missing positions stay out of spatial analysis. A water level alone is sufficient for a relative depth map. See the guides for input limits and checks.

未補正は01から03へ進みます。水位記録を使う場合は02で補正してから03で作図します。水位だけの観測でも基準水位に対する水深図を作成できます。岸と未測域は外周・除外域で確認してください。

In 05, corrected profile heights marked for review or lacking quality clearance can change compared with older builds. See [CHANGELOG](CHANGELOG.md) for the affected cases. 補正済み横断面の要確認行の扱いを修正しました。再計算の要否は更新履歴で確認してください。

## Try the example / 人工デモ

1. In QGIS, choose **Plugins → Manage and Install Plugins → Install from ZIP**. Select the installer **BathyAssist_for_QGIS_v0.15.3.zip**. Keep earlier projects and run folders intact. Restart QGIS.
2. Choose **BathyAssist → Synthetic demo** and a writable folder. Inspect the raster and the shared area. The bundled example contains simulated observations.
3. Choose **06 Create outputs → Four-panel map, PNG and PDF**. Select the change layer. Check the legend and both saved figures.

QGISの「ZIPからインストール」でプラグイン本体を指定します。再起動後、「人工デモ」→「06 成果物の作成」→「4分割図・PNG・PDF」で操作を確認できます。表示言語はQGISが日本語のとき日本語、それ以外は英語です。

The QGIS application language selects the interface and new figures. BathyAssist displays Japanese when QGIS uses Japanese and English otherwise. Restart QGIS after changing language. This build targets QGIS 3.40–3.x and 4.x with Python 3.10 or later, NumPy, SciPy, Matplotlib, GDAL/OGR and PROJ. Contours need ContourPy. Check availability in the QGIS Python environment. Some platform combinations remain untested.

## XLSX safety / 水位表の読み込み

Use the 0.15.3 installer for water workbooks. BathyAssist reads the first or explicitly selected internal worksheet with QGIS Qt and rejects DTDs, external worksheet targets and oversized XML. The guides give the limits. Versions through 0.8-alpha use an older XML reader. Avoid opening untrusted workbooks with older releases.

水位表の読み込みには0.15.3を使ってください。QGIS付属のQtでブック内の先頭シートまたは列割当で選択したシートを読みます。外部シート参照、DTDや上限を超えるXMLがある場合は停止します。旧版で入手元の不明な水位表を開かないでください。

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

### Survey times in 0.15.3
Same-day surveys automatically show local time ranges in layer names and figures. For other dates and single surveys, use the survey time menu to enable each separately. Confirm settings to refresh recognised automatic names. Re-export existing figures. Same-day comparisons require complete, strictly ordered time ranges. Sample filenames use ASCII.

### 地点ごとに作図する

01の列選択では先頭25行に続くデータも含め最大4096行から、0・欠測・-9999を除く数値の整数部の最頻値を表示します。列の割り当ては原本でも確認してください。
複数地点の拡大では通常は表示だけ変わります。「この地点のみ有効」を選び保存先を指定すると、座標のある対象地点の測点を別版として保存します。全地点版は非表示になり、解析候補から外れます。座標欠測行は全地点版に保持します。01で地点版の拡大を開き「全地点を復元」を選ぶと全地点版に戻ります。地点版のファイルと作成済み成果は残ります。
03の外周は「地図で描く」で指定できます。先に保存先を確認してください。

### Working with sites

Column hints show common integer parts from up to 4096 rows, skipping zero, missing values and -9999. Verify assignments. Zoom alone retains all sites. In 01 choose a single-site copy and destination to use only located rows at that site. The hidden original retains all rows. Reopen zoom to restore all sites. Saved files remain. In 03 set a destination before drawing the boundary.

### 0.15.3 の操作

- 01「列を選んで取り込む」で、Excelの日付と時刻が同じ列にある場合は「日付列」を空欄にし「時刻または日時」にその列を指定します。日付列と同じ列を指定しても構いません。シート、開始・終了行、先頭と末尾の日時、単位を確認してください。時刻だけの場合は開始日が必要です。1904日付システムは対象外です。
- 列見出しに EL.m や水面標高がある場合、ELとして使う設定を提案します。実際の水面標高ならチェックし、水面標高の別列は「—」にします。ELはミリ秒単位、相対水位は秒単位です。日時一体型の相対水位では秒境界から1ミリ秒以内のずれを丸め、より大きい端数は停止します。高さ基準の根拠は別途確認します。
- 03のA4出力で「背景地図付きも保存」をオンにし、プロジェクトの背景ラスターを選び、不透明度と出典を指定します。先に通常版を保存し、print/depth_basemap.pdf と同名PNGを追加します。オンライン地図は選択したレイヤの提供先にQGISから通信する場合があります。利用・転載条件と必要な出典表記を確認し、タイルの空白・欠落がないか目視してください。背景は測量位置を補正しません。
- 面比較ではメッセージバーに工程、進捗、経過時間を表示します。割合は工程ごとの目安で、残り時間の予測ではありません。格子保存後の索引作成中は中断の反映が遅れる場合があります。
- 05の暫定比較では両日を表示して「堆積・侵食（参考表示）」を選択できます。色面は共通の連続支持区間の高低差です。高さ基準の差も色に反映されるため、堆積・侵食の確定や断面積算定には使えません。

### Working with 0.15.3

- In 01 choose one timestamp column and leave Date empty or select the same column. Check bounds, date, units and time zone. Times alone still require a start date. EL.m headings suggest using the level as elevation. Verify this before importing. EL keeps milliseconds. Combined timestamps for relative levels must be within 1 ms of a whole second. The 1904 date system remains unsupported.
- In 03 enable A4 and the optional basemap. Select an existing raster, opacity and credit. Ordinary files are saved first, followed by print/depth_basemap.pdf and the corresponding PNG. Online layers can request tiles from their provider. Check reuse permissions, credits and missing tiles.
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
