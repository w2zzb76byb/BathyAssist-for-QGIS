# 検出限界を使って河床の差を確認する

BathyAssist for QGIS 0.20.0　試験版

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
