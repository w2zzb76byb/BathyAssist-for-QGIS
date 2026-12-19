# BathyAssist for QGIS

> **0.11.0 · Experimental** — Separate plugin ID. Use a fresh QGIS profile, a new project and an empty output folder. Keep the original project, source observations and previous installer. Re-import data for this release. Existing layers, settings and saved runs are not automatically migrated.
>
> **独立した実験版** — 新しいQGISプロファイル・プロジェクト・空の出力先を使ってください。旧プロジェクト、観測原本、旧インストーラーは保管し、原本から再登録します。旧レイヤや設定、解析結果の自動移行には対応していません。


**0.11.0 · Experimental**  
Author: Ryuna Abe  
Development assistance: ChatGPT (OpenAI)

**GPL-3.0-or-later** · [Source](https://github.com/w2zzb76byb/BathyAssist-for-QGIS) · [Issues](https://github.com/w2zzb76byb/BathyAssist-for-QGIS/issues)

BathyAssist compares repeated sonar surveys in QGIS. Import soundings, match water-level observations, inspect supported bed surfaces, estimate deposition and erosion and export repeatable cross-sections. The four-panel map shows both dates, their difference and interpolation support.

BathyAssist は、測深データと水位記録の対応付け、河床面の生成、2時期の河床変動量の集計、固定測線での横断面比較をQGIS上で行う研究用プラグインです。4分割図には両日の河床面、標高差、補間の支持区分を並べます。

[English guide](bathyassist_qgis/README_EN.md) · [日本語の操作ガイド](bathyassist_qgis/README_JA.md) · [FAQ](bathyassist_qgis/FAQ.md) · [Changes](CHANGELOG.md) · [Dependencies](bathyassist_qgis/THIRD_PARTY.md) · [Licence](LICENSE)

## Try the example / 人工デモ

1. In QGIS, choose **Plugins → Manage and Install Plugins → Install from ZIP**. Select the installer **BathyAssist_for_QGIS_v0.11.0.zip**. Keep earlier projects and run folders intact. Restart QGIS.
2. Choose **BathyAssist → Synthetic demo** and a writable folder. Inspect the raster and the shared area. The bundled example contains simulated observations.
3. Choose **06 Create outputs → Four-panel map, PNG and PDF**. Select the change layer. Check the legend and both saved figures.

QGISの「ZIPからインストール」でプラグイン本体を指定します。再起動後、「人工デモ」→「06 成果物の作成」→「4分割図・PNG・PDF」で操作を確認できます。表示言語はQGISが日本語のとき日本語、それ以外は英語です。

The QGIS application language selects the interface and new figures. BathyAssist displays Japanese when QGIS uses Japanese and English otherwise. Restart QGIS after changing language. This build targets QGIS 3.40–3.x and 4.x with Python 3.10 or later, NumPy, SciPy, Matplotlib, GDAL/OGR and PROJ. Contours need ContourPy. Check availability in the QGIS Python environment. Some platform combinations remain untested.

## XLSX safety / 水位表の読み込み

Use the 0.11.0 installer for water workbooks. BathyAssist reads the first internal worksheet with QGIS Qt and rejects DTDs, external worksheet targets and oversized XML. The guides give the limits. Versions through 0.8-alpha use an older XML reader. Avoid opening untrusted workbooks with older releases.

水位表の読み込みには0.11.0を使ってください。QGIS付属のQtでブック内の先頭シートを読みます。外部シート参照、DTDや上限を超えるXMLがある場合は停止します。旧版で入手元の不明な水位表を開かないでください。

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

## Privacy and maintenance / 公開時の注意

Use only synthetic data in issue reports. Include the version, reproducible steps and the reviewed RX diagnostic line. Keep maps, coordinates, survey data, local file paths, identifiers and full logs private. No individual support, maintenance schedule or endorsement by OpenAI is promised.

不具合報告は人工データの再現手順と環境情報を中心にしてください。実測データ・位置・画面写真・パス・詳細ログ・確認者情報は公開しないでください。個別対応や保守期間の保証はありません。

### Survey times in 0.11.0
Same-day surveys automatically show local time ranges in layer names and figures. For other dates and single surveys, use the survey time menu to enable each separately. Confirm settings to refresh recognised automatic names. Re-export existing figures. Same-day comparisons require complete, strictly ordered time ranges. Sample filenames use ASCII.
