# MCP から使う

Claude Code / Claude Desktop から price-dial を直接叩けるようにする。
価格の相談中に「その値段だと手取りいくら？」をその場で引ける。

## 登録

**`-s user` を付ける。** 値付けの判断は price-dial のリポジトリの中でするとは限らない
(売上データを持っているのは別のリポジトリ側なので、むしろ外から呼ぶほうが多い)。
スコープを省略すると現在のプロジェクトにだけ登録され、他所から見えない。

```bash
pip install -e ".[mcp]"          # editable で入れると外からも import できる
claude mcp add -s user price-dial -- python3 -m pricedial.mcp_server
```

`pip install` を飛ばすと `python3 -m pricedial.mcp_server` がリポジトリの外で
`ModuleNotFoundError` になる。エディタから見ると動いているのに、別ディレクトリの
セッションだけ繋がらない、という形で出る。

確認は**別のディレクトリから**やる。同じ場所で試しても、スコープの問題は出ない。

```bash
cd ~   # わざと別の場所へ
claude mcp list | grep price-dial
# price-dial: python3 -m pricedial.mcp_server - ✔ Connected
```

## 道具

| tool | 何をするか |
|---|---|
| `kdp_jp_takehome` | 1冊売れたときの手取りと内訳 |
| `kdp_jp_dial` | 価格を振って手取りを並べる。**崖を見つける** |
| `kdp_jp_breakeven` | 広告の損益分岐 CVR |
| `kdp_jp_reconcile` | レポートの合計額と冊数から定価と率を逆算する |
| `evidence_guide` | 出力に付く evidence の意味 |

### kdp_jp_takehome

```
list_price_jpy   税込の希望小売価格 (KDP の入力欄に入れる額)
select_enrolled  KDP Select 登録の有無 (既定 true)
file_size_mb     省略すると上限値が返り evidence が PARTIAL に落ちる
```

ロイヤリティ率は価格帯と Select 登録から自動で決まる。手で渡さない。

### kdp_jp_dial

候補価格を3-5点渡す。`¥1,650` をまたぐ組み合わせを入れておくと崖が見える。

```
prices_jpy: [1250, 1500, 1650, 1700]
```

手取りが前の行より減る行に `warning` が付く。

### kdp_jp_reconcile

```
royalty_total_jpy  KDPレポートのロイヤリティ合計
net_orders         同じ期間の実質注文数
```

**KENP=0 かつ単一マーケットプレイスの本だけ**を渡す。混ざると意味を持たない。

## 出力の読み方

全 tool の返り値に `evidence` が入っている。

| | してよいこと |
|---|---|
| `MEASURED` | 損益分岐・広告上限・値付けの判断に使える |
| `PARTIAL` | 見積もりに使う。判断に使うなら「実観測ではない」と添える |
| `ASSUMED` | **この数字で金を動かさない** |

判断の前に `evidence_guide` を引くと、それぞれの定義が返る。

## 設計上の注意

**道具の説明文が Claude の読む唯一の仕様書になる。** だから各 tool の docstring は
引数の説明より先に「何を守るか」を書いてある。`kdp_jp_reconcile` の絞り込み条件や
`kdp_jp_breakeven` の KENP の注意は、説明文から落とすと**呼び出し側が黙って
間違える**種類の情報。

技術的な背景は [knowledge/mcp-fastmcp.md](../knowledge/mcp-fastmcp.md)。
