# 05　再現性・差分 / Repeat and difference analysis

## 確定測線で2回の測量を比較する

「05 横断面解析 → 研究断面・単日と比較」を開きます。両方の観測で河床標高、鉛直基準の名称・根拠、参照水位、時差、測線の位置と向きを確認します。元の測点座標は変更しません。

- **2つの補正済みレイヤがある**　「確定比較」で比較元 A と比較先 B を古い順に選び、共通の確定測線と方式を指定します。同じ日でも、時刻が欠けず時間帯が重ならない2測量なら比較できます。日が違う場合は「時期間の断面差」と表示します。
- **往復を1レイヤに収録した**　「反復比較（1レイヤ・2時間帯）」で、補正済みの1日分、確定測線レイヤ、対象測線1本を指定します。時差を反映した現地時刻を 6桁の数字（090113）またはコロン付き（09:01:13）で入力してください。全角にも対応し、小数秒は3桁までです。A開始 ＜ A終了 ＜ B開始 ＜ B終了 の順です。各端を含みます。時刻の欠測・逆転、日付またぎ、調査時間の範囲外、異なる時刻または有効点が各区間で2件未満の場合は計算を止めます。方式は「測線直接」です。進行方向や転回位置は軌跡で確認し、転回を避けて区間を指定します。方位の自動判別はしません。
- **生測点・基準未確認**　生測点は単日・測線直接で確認します。暫定比較では統計を生成しません。計算に使った補正済みの元ファイルを保持してください。

「入力・解析」の下端で「計算」を押し、断面図を確認して「再現性・差分」を開きます。測線の切替は「表示・保存」と連動します。図は拡大できます。断面図の縦軸、鉛直倍率、表示折れ点数は比較統計に影響しません。共通の支持区間がない場合や軌跡診断で比較を保留した場合は理由を表示し、その測線の統計は作成しません。

計算後の「検出限界」タブと閾値の影響は [MINLOD.md](MINLOD.md) で確認できます。

## 人工河川で試す

計画測線の人工デモで、間隔を自動、長さを自動・中央値、半幅を自動・全測線共通、調整率をすべて100%にします。S01〜S03 を確定し、仮想水面100 mの SYNTH-100 を2日分追加します。測線直接、計画半幅 ±1.3064 m、ビン幅0.5 m、最大欠測幅3 m、出力間隔0.05 m、軌跡選別オフで試します。

1. 2000-01-01 と 2000-01-02 の「確定比較」で S02 を確認します。共通支持率100%、r 約0.999972、RMSE 約5.95 mm、Bias 約−5.36 mm。初日は右74点で、全点が片側にあります。
2. 2000-01-01 の「反復比較」で S01 を選び、A は 09:00:00 から 09:00:36、B は 09:00:37 から 09:01:13。各37点、共通長約14.949 m、RMSE 約5.73 mm。地形が一定の人工例でも測点位置や集約による差が出ます。実測の許容差にこの値を流用しないでください。

## 指標の定義

基準測線の始点からの距離 s ごとに2断面の河床標高を A(s), B(s) とし、差を d = B − A とします。元の測深点を近い順に1対1で対応させる処理は行いません。堆積・侵食の積算と同じ共通有効区間だけを使います。両折れ線の節点で分割して区間ごとに線形とし、距離で積分します。未支持区間はまたぎません。共通長を L とし、E[f] は ∫f ds / L です。

|表示・列|定義|
|---|---|
|共通支持率|L ÷ 確定測線長。比較条件で分母が変わる場合は L も比べます。|
|Pearson r|長さ重み付き共分散 ÷ 両標準偏差の積。線形の関連を示します。|
|R²（切片あり）|B を A で説明する切片あり最小二乗回帰の決定係数 r²。片方でも一定なら r と R² は未定義です。|
|r2_identity_a（ファイルのみ）|1 − E[d²] / Var(A)。A を基準に1対1の一致を評価する別の指標です。負になることもあります。A が一定なら未定義です。A を独立した真値とみなす指定はありません。|
|Bias|E[d]。正は B の標高が高い方向。差引面積を L で割った値です。|
|MAE|E[abs(d)]。符号が変わる位置で積分を分割します。|
|RMSE|√E[d²]。大きな差に強く反応します。|
|最大絶対差|共通有効区間の節点と両端における abs(d) の最大値です。|
|回帰残差|B − (切片 + 傾き × A)。A が一定の場合は回帰を省略します。差 d とは意味が異なります。|

計算上ほぼ一定とみなす標準偏差の上限は 32 × 浮動小数点の機械イプシロン × max(1, 最初の有効標高の絶対値) です。未定義は画面で「—」、JSON で null、CSV では空欄です。全ての点に同じ高さのずれがあっても r は1になり得るため、Bias や RMSE と一緒に読みます。ここで扱うのは断面間の差です。装置の精度を調べるには、解析に使っていない基準測量との照合が別途必要です。時期間の比較には実際の河床変動も含まれます。

## 測線直接の位置診断

- 採用点全体で、始点から終点を向いて左を正、横離隔の絶対値が 0.000001 m 以下を軸上とします。端点外の補助点を含みます。RMS は横離隔の二乗平均平方根、P95 は絶対値の95パーセンタイル（線形補間）です。
- 偏在率は左右の点数差の絶対値を軸上も含めた採用数で割ります。初期値は75%以上で「偏在注意」、90%以上で「偏在大」、100%で「全点が片側」です。仮の目安で、採否・形状・統計値は変わりません。計画段階では位置のみの見込み、計算後は実際の採用点から評価します。設定はプラグインを再起動すると初期値に戻ります。
- 図04は共通区間を始点基準のビン境界と欠測部で切り、両方の採用点がある部分に限って比較します。左端を含み右端を除き、連続区間の終点だけを直前に含めます。2測量の離隔二乗平均を等重みで平均して平方根をとり、その区間の標高差 MAE と対応させます。各部分を1組とする等重みの参考相関です。3組未満、またはどちらかの標準偏差が 10⁻¹² m 以下なら相関を表示しません。測点の位置関係から因果関係は断定できません。

## 保存

「表示・保存」の保存ボタン、または「再現性・差分」の保存ボタンを使います。従来の断面図と表に加え、比較可能な測線について次のファイルを出力します。完了画面から「比較統計のフォルダを開く」を選べます。

- analysis.json の sections[].agreement に断面ごとの値、context に入力時刻・計画半幅・偏在率しきい値が入ります。時間帯を選んだ場合は windows に指定時刻、survey_times に区間内の記録時刻、入力ハッシュには共通の元ファイルが記録されます。
- comparison/metrics.csv は測線別の一覧です。長さ・標高差の単位は m、割合は0〜1、注意の設定値は % です。図の差は mm 表示です。
- comparison/*_pairs.csv は共通有効区間の節点です。common_to_next が False なら次と接続しません。節点の単純平均では画面の値を再現できません。
- comparison/*_offset_bins.csv は測線直接の図04の元データです。comparison 内の PDF と PNG に4図をまとめます。図01・04で点が4,000個を超える場合は表示を間引き、計算とCSVには全件を使います。
- 元行の採否は「測点別の採否・離隔CSVも保存」で出力できます。時間帯指定時は当該時間帯内の行を元行番号で示します。地図や時刻・位置情報の共有範囲に注意してください。

## English quick guide

In 05, use a confirmed comparison of two corrected surveys on the same documented datum. Choose direct sections for offsets. For one corrected day select Repeat, one fixed line and two non-overlapping local windows in chronological order. Use 090113 or 09:01:13. Include endpoints and omit turns. Check direction on the track. Run Calculate, then open Repeat / differences. A is earlier and B is later. Raw single-day profiles and provisional previews do not produce comparison statistics.

Statistics integrate piecewise-linear bed elevations on finite shared lengths only. Pearson r measures association. OLS R² equals r² with a fitted intercept. Both are undefined for constant input. The additional file field r2_identity_a uses 1 − MSE(B − A)/Var(A) and may be negative. Bias is mean B − A. MAE, RMSE and maximum absolute difference use the same support. The second graph shows B − A, the third shows residuals from the fitted regression. These statistics describe two estimates and cannot validate absolute accuracy. The bed may also have changed.

Direct profiles report RMS offset, P95 of absolute offsets and absolute left-right count difference divided by all used points including on-axis points and end brackets. Alerts at 75% and 90% are adjustable prompts only. Plot 04 gives each jointly sampled bin fragment equal weight, compares equal-survey RMS offset with local MAE and omits r for fewer than three pairs or negligible spread. The exported comparison folder holds metrics.csv, supported knots with adjacency flags, direct offset bins and PDF/PNG charts. Files use metres and fractions, while charts use millimetres for differences.
