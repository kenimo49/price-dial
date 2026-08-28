# KDP (Amazon.co.jp) の使い方

## 値段を決める前にダイヤルを回す

**Amazon.co.jp には ¥1,250 と ¥1,300 の間に崖がある。** 70% を選べるのは税込
¥250-1,250 かつ KDP Select 登録のときだけで、¥1 でも超えると 35% に落ちる。

```python
from pricedial.channels.kdp import jp_dial

for row in jp_dial([1000, 1250, 1300, 1500], file_size_mb=7.71):
    print(row)
```

```
{'price_jpy': 1000, 'rate': 0.7, 'takehome_jpy': 629, 'takehome_pct': 62.9, ...}
{'price_jpy': 1250, 'rate': 0.7, 'takehome_jpy': 788, 'takehome_pct': 63.0, ...}
{'price_jpy': 1300, 'rate': 0.35, 'takehome_jpy': 414, 'takehome_pct': 31.8,
 'warning': '値上げなのに手取りが ¥374 減る'}
{'price_jpy': 1500, 'rate': 0.35, 'takehome_jpy': 477, 'takehome_pct': 31.8, ...}
```

**¥50 値上げすると手取りが ¥374 減る。** ¥1,500 まで上げてようやく ¥477 で、
¥1,250 のときの ¥788 には届かない。価格を1点だけ計算していると気づけない。

手取りが前の行より減る行には `warning` が付く。

### Zenn 併売は 35% 固定

Select は独占条項があるので、Zenn で同じ原稿を出している本は登録できない。
`select_enrolled=False` を渡すと価格帯の中でも 35% で計算する。

```python
jp_dial([1250], select_enrolled=False)   # → rate 0.35 / takehome 398
```

## 広告を出してよいか

Amazon はリファラ別の売上を返さないので、本の広告は ACOS でしか判定できない。

```python
from pricedial.channels.kdp import jp_breakeven

jp_breakeven(1250, cpc_jpy=50, file_size_mb=7.71)
# {'takehome_jpy': 788, 'breakeven_cvr_pct': 6.35, ...}
```

CPC ¥50 なら **CVR 6.35% が損益分岐**。これを割ると赤字。

> **KENP を分母に入れ忘れない。** Select 本は注文0でも KU の読了だけ回ることがある。
> 実運用の ACOS は `広告費 ÷ (注文 × 粗利 + KENP × 約¥0.5/page)` で、注文だけで
> 割ると効いている広告を過小評価して止めることになる。

`jp_breakeven` は KENP を扱わない。返る CVR は注文だけで見た保守側の線。

## 実測を作る

**KDP のレポートは価格を返さない。** が、`royalty ÷ net_orders` で1冊あたりが戻る。

```python
from pricedial.channels.kdp import jp_reconcile

jp_reconcile(7960, 20)
# {'per_unit_jpy': 398.0,
#  'matches': [{'price_jpy': 1250, 'rate': 0.35, 'computed_jpy': 398}],
#  'verdict': 'この per_unit は実測値として使える (evidence=MEASURED)'}
```

合計 ¥7,960 / 20冊 → 1冊 ¥398 で、これは `1250 × (100/110) × 0.35` と一致する。
**一致した時点で、この ¥398 は計算値から観測値に変わる。**

### 渡す前に絞り込む条件が2つある

守らないと出た数字が意味を持たない。

1. **KENP = 0 の本だけ** — KU の読了収益が混ざると、価格由来でない額が乗る
2. **単一マーケットプレイスの本だけ** — 国が混ざると通貨も税率も混ざる

一致しなかったときは、定価の候補を広げる前にこの2つを疑う。

## ファイルサイズ

70% では配信コストが引かれる (Amazon.co.jp は ¥1/MB)。**ただし 10MB 以上は
引かれない。** 7.71MB なら −¥8、10.1MB なら −¥0 になる。

```python
jp_royalty(1250, rate=0.70, file_size_mb=9.9).royalty.as_int()    # 786
jp_royalty(1250, rate=0.70, file_size_mb=10.1).royalty.as_int()   # 795
```

10MB に近い本は、**画像を足して重くしたほうが手取りが増える**帯にいる。
あと 3MB 以内なら警告が出る。

`file_size_mb` を省略すると配信コストを引けないので上限値が返り、evidence が
`PARTIAL` に落ちる。

35% では配信コストが引かれないので、サイズを渡しても結果は変わらない。
