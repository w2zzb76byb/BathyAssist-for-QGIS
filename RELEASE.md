# BathyAssist for QGIS 0.22.0-dev6

Experimental · GPL-3.0-or-later · plugin ID `bathyassist_qgis`

## Mixed inputs and multi-layer maps

Test both locales in a separate profile. Combine split WGS84 soundings (CSV, XLSX, TSV) with matching water records (XLSX, CSV, TSV). Verify exact duplicate removal, rejection of conflicting readings and the explicit weighting path. Save and reopen the project. Repeat 02 with both merged layers and compare the corrected rows. In 07 reload a merged survey for each slot. Check that a missing component blocks reuse. Preserve the full run directory privately.

In 03 and 06 use overlapping project rasters. Pick the lower layer first, add the upper layer and adjust its opacity. Check the combined attribution, PNG, PDF and absence of backgrounds when disabled. Repeat in the 05 preview and PNG. Check deletion handling, scaling at 150% and layer order. Re-test on QGIS 4 for Windows before distributing a release.

## XYZ and horizontal CRS smoke test

Check 01 registration and optional coordinate export, 03 bed gridding and 04 paired comparison. Confirm the first point with a known control. Exercise Japanese X north, signed depths, optional reference elevations, US survey feet, XLSX sheets, rejected invalid rows and saved surface reuse with distinct water elevations. Verify operation and table metadata. Recheck these paths in Windows Qt 6 before a release.

## Storage smoke test

Use an isolated QGIS profile at normal and 150% scale. Test 03 with one survey, 04 with a pair of corrected CSVs and saved beds, then 07 with matching raw soundings. Verify the default remains off. Check the table at an off-step target against the polygon attributes and independent connected masks. Exercise a dry seed, breached sill, missing cells and an exclusion. Inspect both languages and compare exported figures, optional vertical offsets and grid scenarios. Recheck the shoreline before interpreting a supported estimate as full capacity.

## Linked uncertainty smoke test

In 02 and 07 check strict matching, manual weights, equal weights and automatic weighting. For independent gauges with u of 1, 2 and 4 mm, expect relative weights of 16, 4 and 1. Reject excessive simultaneous spreads before averaging. Test estimated weights with at least 30 exact times across three instruments. Confirm failure on only two instruments, copied logs and invalid variances. Compare linked thresholds in 07, reopened 04 and 05, including repeat windows, missing depth u and shared observations. Check five sensitivity levels. Inspect the Japanese and English dialogs at normal and enlarged display settings.

## Local verification only

Test 02 with three individual surveys and with split files merged into one. Test both sides of 07 independently. Verify strict and weighted water matching, including a rejected conflict and a manual check of the weighted result. See the two guides for the separate single-workbook and multi-workbook policies. Do not submit this development ZIP. Verify Windows and Qt 6 separately before any release. Do not reuse the earlier DOI.

## Inherited changes and upgrade from 0.21.0

RC2 adds links to the user guide and GitHub Issues in About BathyAssist. The copy button writes six environment fields locally. Check the three buttons after restarting QGIS. The plugin version remains 0.21.0.

Keep the original surveys, the previous installer and a copy of the project. Use a separate profile and an empty project for the first test. Re-import originals before comparing research results. No in-place project conversion is performed. The same plugin ID was used by 0.11.0, 0.15.3 and 0.20.0. Only one copy should be active per profile.

In tool 05, select a confirmed or repeat comparison. On the display and export tab, leave Report ZIP off for normal output or choose one of two local options.

- The reduced summary uses sequential numbers, shared length and cross-sectional areas. It omits names, location fields, dates, notes and figures. Values can still identify a survey. Review the files before sharing.
- The full archive includes this export’s figures and detailed records. Treat it as sensitive. The optional bilingual reading guide does not send files to any service. Declining the ZIP leaves the ordinary output in place.

Time entries accept 090113, 09:0113, 0901:13 and 09:01:13, including full-width characters and up to three decimal places for seconds. The two inclusive windows must be ordered and disjoint. New labels select an installed font. Existing project styles are preserved.

See the [English guide](bathyassist_qgis/README_EN.md), [Japanese guide](bathyassist_qgis/README_JA.md), [comparison methods](bathyassist_qgis/COMPARISON.md) and [detection limits](bathyassist_qgis/MINLOD.md). Common-support agreement is not an independent test of absolute accuracy. A threshold is an assumption. Keep unfiltered totals alongside thresholded results.

## Reproduce the checks

Build from the repository root. Keep all output directories outside the source tree. The installer contains only the plugin directory. The manifest is the reviewed file list. Check any intended source change before updating its digest. Use Python 3.10 or later with assertions enabled.

~~~sh
python build.py --release
python inspect_release.py ../security
python -m flake8 --isolated --disable-noqa --count .
~~~

The local release check used Python 3.12, Bandit 1.9.4, flake8 7.5.0 and detect-secrets 1.5.0. Use an isolated development environment for the scanners. The plugin never installs these tools. The release check requires all three to report zero findings on the unpacked installer. Flake8 is also checked on the repository, including tests.

In the QGIS Python environment run the following from the same root. The number 3 sets the worker count. Use 1 for a low-memory system. The scripts use separate processes and private working directories. Never execute a plugin archive from an untrusted source.

~~~sh
python -B qa_run.py ../qa-0220-dev1 3
python -B tests/scenarios18.py ../synthetic
python -B tests/summarize18.py ../synthetic ../tables
python -B tests/audit19.py ../synthetic ../tables
python -B tests/audit20.py ../synthetic ../tables
~~~

For an additional check in a clean QGIS profile, open the two-day synthetic survey. Use direct projection, the median section length and common automatic width. At S02 expect about 16.982 m of shared support and RMSE of 5.95 mm. Use the first date and S01 for 09:00:00–09:00:36 and 09:00:37–09:01:13. Expect 37 observations per window, about 14.949 m shared and RMSE of 5.73 mm. Check the summary ZIP with minLoD off and at 5 mm. Keep a copy of any prior profile for rollback.

## Historical evidence for 0.21.0 only

The candidate prepared on 2026-12-28 (RC2) contains 87 files. Fifty automated cases passed on Linux QGIS 3.40.6 with Qt 5. Five of these were also run at 150% scale. The earlier candidate used the same calculation code. In that earlier run the 76 CSV tables from two synthetic comparison runs were byte-identical to 0.20.0 on the same Linux system. This comparison covers 5,346 data rows. Manual checks on Windows with QGIS 4.2.3 covered the About dialog, synthetic repeat and threshold comparisons, report exports, depth mapping and four-panel maps. Windows QGIS 3.44 was tested on an earlier build. These checks do not establish survey accuracy or repository approval.

Installer SHA-256

`d1314c9e7b381c8cc2e5c3ad6dd339b811f6a956cef41a2d0068a1f4b1c8797a`

When reviewing a rebuild, check the per-file digests as well. Different compressors can produce different archive bytes. Publish the matching source with a version tag before submitting an update to the [existing plugin](https://plugins.qgis.org/plugins/bathyassist_qgis/). Consult [publication requirements](https://plugins.qgis.org/docs/publish), [approval](https://plugins.qgis.org/docs/approval) and [scanner documentation](https://plugins.qgis.org/docs/security-scanning/tools). Keep field data, full exports, private logs and development kits out of the repository. The Zenodo version DOI is 10.5281/zenodo.25707278. It resolves after publication.

## 旧版 0.21.0 の確認記録

RC2では「BathyAssist について」に「使い方」「不具合報告・改善要望」「環境情報をコピー」を追加しました。公開候補版の対象は横断面の成果物ZIP、時刻入力、入力条件の案内、測線ラベル、CSVの読み込み処理です。0.15.3 から更新する場合は計画測線、反復比較、差分統計、検出限界も含まれます。旧プロジェクトを複製し、最初は別プロファイルで確認してください。旧プロジェクト内の保存済みフォント指定は書き換えません。

配布物はビルドしたプラグインZIPだけです。開発用の検査ツールは利用者のQGISに不要です。公開前には別の端末で操作と保存を確認してください。実測データ、位置情報、作業パスを含む内容は公開しないでください。
