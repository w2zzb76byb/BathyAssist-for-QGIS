# 検出限界を使って河床の差を確認する

BathyAssist for QGIS 0.22.0-dev4　試験版

## 補正測点の不確かさと連携

02・07で独立した水位計の自動重み付けを選びます。04・05で再利用する場合は、補正済み全行CSVが必要です。記録のない旧版のデータや保存面のみの場合は、既存の手動設定を使ってください。

- 各水位計の標準不確かさを uᵢ とし、同時刻に利用できる機器間で 1/uᵢ² を正規化した重み αᵢ を使います。統合水位は ΣαᵢHᵢ、標準不確かさは √Σ(αᵢuᵢ)² です。同じ表で重複した行は1回、独立した機器で偶然一致した値は機器ごとに数えます。水位の変動自体を機器誤差として扱いません。
- 自動推定では全台同時の標高差の標本分散を使います。誤差が定常で機器間で無相関と仮定し、各組の分散を2台の分散の和とみなして最小二乗で解きます。共通30時刻は処理開始の下限です。時刻ずれ、波や場所の違い、自己相関、共通の偏り、校正のずれがあると、推定値や重みが妥当でないことがあります。推定した重み自体の不確かさは含みません。
- 5時刻以上の組では平均差の偏りと、中央値から離れた差を点検します。診断は目安です。偏りを含む記録は基準を調べ、必要なら原本側で対応します。water_merge.json で使用した観測値と診断を確認してください。
- 測点ごとに水位成分を補間係数倍し、異なる機器・時刻の寄与を二乗和の平方根で合成します。直前値の場合はその観測を使います。欠測区間や観測範囲外には付けません。河床標高は水面標高から補正後の水深を引くため、基準水面を二重に加えません。water_u_m と bed_water_u_m に水位成分、water_terms に元観測の識別子と寄与を記録します。測深 u があれば depth_u_m に保存し、bed_u_m に水位と測深の合成値を記録します。
- 各調査で有効測点の水位 u と測深 u の最大値をそれぞれ採り、独立な追加 u と二乗和で合成します。反復比較では各時間窓を使います。測深 u が空欄なら追加 u にその分を含めます。水位のみの試算では明示的に 0 を入れます。同じ成分を重ねて入力しないでください。
- 同一原本の同時刻を再利用したときは、両調査の全対象測点に共通する寄与から共分散の下限 C を求めます。閾値 T = k √(uA² + uB² − 2C) を断面または面の全体に適用します。一部の点だけで共有する観測や、別保存で内容のハッシュが変わった表では相殺が過小になる場合があります。全成分が相殺され T が 0 なら停止します。
- water_link に集計根拠を記録します。係数 k の初期値は 1.96 です。仮定した入力成分に基づく一律の上限で、各セルの精度、95%の検出保証、体積の信頼区間を表しません。空間補間、水平位置、系統誤差等は別途評価してください。

## Linked detection limit and diagnostics

Use automatic gauge weights in 02 or 07. Reuse the full corrected CSVs in 04 or 05. Older results without contributions and saved surfaces alone require a different threshold mode.

For n independent devices with stationary, unbiased errors, let s²ᵢⱼ be the sample variance of paired elevation differences at times shared by all devices. The least-squares estimate is vᵢ = (Σⱼ≠ᵢ s²ᵢⱼ − Σₐ<ᵦ s²ₐᵦ / (n−1)) / (n−2). Require n ≥ 3 and at least 30 common times. This is a minimum sample guard, not a precision guarantee. Reject nonpositive or unstable estimates. Timing errors, autocorrelation, shared drift and different local water surfaces can invalidate the model. Uncertainty in estimated weights is excluded.

For each pair with at least five matches, flag a mean difference exceeding three times the larger of the observed and expected standard deviation of differences divided by √count. Flag deviations from the median exceeding three times the larger of 1.4826 MAD and the expected standard deviation. For shorter pairs with known uncertainties, flag absolute differences beyond three expected standard deviations. A numerical floor applies. These are review flags only.

Use uᵢ = √vᵢ or supplied standard uncertainties. At each time normalize inverse variances over available devices. Combine readings using these weights and propagate each contribution αᵢuᵢ through temporal interpolation. Treat different instruments and times as independent. Previous-value alignment reuses the selected observation. The reference level cancels from the bed elevation equation. Full data retain water_terms keyed by workbook digest and UTC millisecond. Protect this provenance when sharing.

For each survey or repeat window combine the maximum water u, maximum depth u and independent additional u in quadrature. For each original reading use the minimum nonnegative contribution across all valid inputs on each side, taking absent terms as zero. The sum of products of these two minima gives a covariance floor C for any pair. Apply T = k √(uA² + uB² − 2C) uniformly. Partial reuse or resaving a workbook with different bytes can underestimate cancellation. A fully cancelled zero threshold is rejected. Inspect water_link for the input bounds. Spatial interpolation, horizontal uncertainty and systematic effects are outside this input model. The default k of 1.96 does not establish 95% coverage or a volume confidence interval.

[Variance separation for multiple instruments (NIST)](https://tf.nist.gov/general/pdf/794.pdf)

## 05　横断面

1. 「研究断面・単日と比較」で「確定比較」または「反復比較」を計算します。単日と暫定比較では使えません。
2. 「再現性・差分」で測点の偏りと共通長を確認します。新しい「検出限界」タブで測線を選びます。
3. 「閾値を指定」で m 単位の値を入力するか、「標準不確かさから計算」で各回の値と係数を指定します。入力を終えると表と図を更新します。閾値は現在の計算の全測線に共通です。入力を変更して断面を計算し直すと適用はオフに戻ります。
4. 「この測線を保存」または「全測線を保存」を押します。閾値を設定中は「表示・保存」「再現性・差分」からの保存にも検出限界の表と図を添えます。共通長のない測線は対象外です。既存の断面図、比較統計、採用点と未処理の差は残ります。

人工河川の中央値・共通半幅の例で S02 を開き、0.005 m と入力します。比較元 A は1月1日、比較先 B は1月2日です。共通長16.982 mのうち、8.751 mで差の絶対値が5 mmを超えます。差引は適用前 −0.091010 m²、適用後 −0.065868 m²です。元の地形が同じ人工例にも、測深した位置の違いで差が生じます。5 mm は操作例です。実測の許容差は個別に検討してください。

## 04　河床面

2回分の補正済み面測量または互換性のある保存面を使います。積算閾値 m は0でオフ、正の値で手動指定です。「標準不確かさから計算」では積算閾値を計算値に固定します。手動に戻すと元の値に戻ります。入力概要で数値と根拠を確認し、実行します。

- 解析後、元の変動図と同じグループに minLoD レイヤを追加します。初期表示はオフです。オンにして橙の堆積、青の侵食、灰色の閾値内を確認してください。共通支持外は透明です。
- 5段階の感度分析は、同じ格子・同じ支持域を使い、閾値だけを変えます。別の補間条件や格子幅も変える既存の感度分析とは別に出力されます。
- 参照面、鉛直基準、調査時刻と領域の確認を続けてください。暫定面での値は暫定のままです。閾値の指定では基準の一致や外周を確定できません。

## 計算と読み方

差 d は河床標高 B − A です。正は堆積、負は侵食に対応します。設定する片幅 T の単位は m で、画面の比較表と図では mm を使います。帯は d − T から d ＋ T までです。

- 手動指定では、鉛直差の閾値 T を設定します。帯はその設定幅を示します。
- 不確かさを使う場合は、各回の河床標高に対する標準不確かさ uA, uB を m 単位で入力します。誤差相関 ρ は同一位置での2回の標高誤差の相関を想定します。初期値0は無相関という仮定です。包含係数 k の初期値は1.96です。分布や自由度等の根拠なしに95%の被覆を主張できません。
- 差の標準不確かさは uΔ = √(uA² + uB² − 2ρuA uB)、閾値は T = k uΔ です。例えば uA = 0.003 m、uB = 0.004 m、ρ = 0、k = 1.96 なら T = 0.0098 m です。
- uA と uB は0以上、k は正、ρ は −1 から1、計算結果 T は正の有限値が必要です。誤差相関には断面形状の相関係数 r を流用しません。反復の RMSE から両回の不確かさを自動設定しません。根拠欄は任意で、入力した内容が記録に残ります。
- 感度表は T の0倍、0.5倍、1倍、1.5倍、2倍です。0倍が元の積算、1倍が設定値です。共通範囲で d > T の堆積と d < −T の侵食をそれぞれ正の大きさで全量積算します。差引は堆積 − 侵食です。|d| ≤ T は判定保留で、実際の変動がゼロという意味を持ちません。比較には丸める前の値を使います。
- 横断面は共通の連続区間内の線形差を ±T との交点で分け、台形積分します。河床面は両方が有効なセルで標高差にセル面積を掛けます。欠測は集計から除きます。共通範囲がなければ積算量は欠測です。
- 水位補正の偏りや位置ずれ、空間的な誤差の相関は自動補正されません。閾値の選択で差引が変わるため、適用前の値と対象範囲も併記してください。断面積・体積の信頼区間、統計的有意性、独立基準に対する絶対精度は求めません。

## 出力

|場所|内容|
|---|---|
|comparison/minlod/|測線別 PDF・PNG、全出力測線の sensitivity.csv、区間ごとの *_intervals.csv|
|analysis.json|context.minlod に設定、sections[].minlod に5条件の断面結果。対象外の測線に結果は付きません|
|area/minlod/|surface.pdf と surface.png、5条件の sensitivity.csv|
|area/metadata.json と manifest.json の area|設定と面の集計値を minlod に記録|
|area 内の格子 GeoPackage|元の delta_m と support を維持。lod_class、retained_m、lower_m、upper_m を追加|

単位は距離と標高差が m、断面の積算が m²、面の積算が m³ です。class_interior と lod_class の 1 は堆積、−1 は侵食、0 は閾値内。区間分類は区間内部で判定します。共通支持外の格子では追加4列が NULL になります。retained_m は閾値内だけ0、lower_m と upper_m は d ± T の端です。surface 図は確認用で、正確な位置と小さな領域は格子レイヤで確認します。

## English quick guide

In 05 calculate a confirmed comparison or a same-day repeat, then open minLoD. Select a manual threshold in metres or propagate the standard uncertainties of bed elevation. T = k sqrt(uA² + uB² − 2ρuAuB). The default ρ of zero assumes uncorrelated measurement errors. Do not substitute Pearson r between profiles. The default k of 1.96 alone does not guarantee 95% coverage. Each fresh calculation starts with the section limit off. In 04 enter a positive threshold or choose propagation. Zero manual threshold turns it off.

Keep the full change for |B − A| > T on shared support. A positive change indicates deposition. A negative change indicates erosion. Equality remains unresolved. Section integrals split at both thresholds, omit gaps and use m². Surface volumes use m³. Five scenarios use 0, 0.5, 1, 1.5 and 2 times T. Retain the unfiltered net. The band is Δ ± T. No budget confidence interval, significance test, registration correction or absolute validation is implied.

Charts and tables are in comparison/minlod for sections or area/minlod for surfaces. Inspect the optional minLoD layer in the QGIS layer tree. It starts hidden. The original values remain available. Codes are +1 for deposition, −1 for erosion, 0 within the limit and NULL off shared support.

## 方法を検討するための資料

- [NIST　不確かさの伝播](https://www.itl.nist.gov/div898/handbook/mpc/section5/mpc57.htm)
- [Geomorphic Change Detection　DoD の閾値処理](https://gcd.riverscapes.net/Tutorials/ChangeDetection/DoD-thresholding/)
- [USGS　地形変化の誤差伝播と閾値が積算に与える影響](https://www.usgs.gov/publications/uncertainty-quantitative-analyses-topographic-change-error-propagation-and-role)
