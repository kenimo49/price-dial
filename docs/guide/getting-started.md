# はじめに

price-dial は**表示価格から手取りを逆算する**ツール。いま扱えるのは Amazon.co.jp の
KDP ロイヤリティだけで、Stripe と GitHub Sponsors は未実装。

## 入れる

```bash
git clone https://github.com/kenimo49/price-dial
cd price-dial
pip install -e .
```

MCP から使うなら `pip install -e ".[mcp]"`、テストを回すなら `".[dev]"`。

## 最初の1回

```python
from pricedial.channels.kdp import jp_royalty

r = jp_royalty(1250, rate=0.70, file_size_mb=7.71)
print(r.explain())
```

```
⚠️ KDP JP ロイヤリティ (¥1,250 / 70%): 787.74 JPY
  消費税 (10/110 × 税込価格): −113.64
  ロイヤリティ 70%: ×0.7
  配信コスト: −7.71
  ! あと 2.29MB 増やすと配信コストが ¥0 になる (いまは −¥8)。日本では重いほうが手取りが多い
```

`1,250 × 0.7 = 875` と暗算した額より **¥87 少ない**。KDP は消費税を引いた
税抜価格に率を掛けるため。詳しくは [knowledge/kdp-royalty-jp.md](../knowledge/kdp-royalty-jp.md)。

## 先頭のマークの意味

| | 意味 | してよいこと |
|---|---|---|
| `✅ MEASURED` | 実測。レポートの数字を割って出した値 | 損益分岐・広告上限の判断に使える |
| `⚠️ PARTIAL` | 計算式は公式で裏が取れているが実観測が無い | 見積もりに使う。判断に使うなら但し書きを添える |
| `🔴 ASSUMED` | 仮値 | **この数字で金を動かさない** |

**演算のたびに弱いほうへ落ちる。上がることはない。**
設計の理由は [knowledge/evidence-propagation.md](../knowledge/evidence-propagation.md)。

上の例が `⚠️` なのは、70% ロイヤリティの**入金実績がまだ1件も無い**から。
35% の本は実入金と一致を確認済みなので `✅` が付く。

```python
jp_royalty(1500, rate=0.35, evidence=Evidence.MEASURED).royalty.explain()
# ✅ KDP JP ロイヤリティ (¥1,500 / 35%): 477.27 JPY
```

## 次に読む

- [kdp-jp.md](kdp-jp.md) — 値付け・広告判定・実測の作り方
- [mcp.md](mcp.md) — Claude から直接引く
