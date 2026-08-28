# MCP と FastMCP

price-dial を Claude から直接叩けるようにしている仕組みの解説。

## MCP とは

Model Context Protocol。**LLM に道具を渡すための規格**で、サーバー側が
「どんな道具があるか」を宣言し、クライアント (Claude Code など) がそれを
呼び出す。stdio か HTTP で通信する。

price-dial は stdio で動く。プロセスとして起動され、標準入出力で JSON-RPC を
やりとりする。

```bash
claude mcp add price-dial -- python3 -m pricedial.mcp_server
```

## FastMCP

MCP 公式 Python SDK に入っているデコレータ式のサーバー実装。
関数に `@mcp.tool()` を付けるだけで道具になる。

```python
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("price-dial")

@mcp.tool()
def kdp_jp_takehome(list_price_jpy: int, select_enrolled: bool = True) -> str:
    """Amazon.co.jp で1冊売れたときの手取りと、その内訳。..."""
    ...

if __name__ == "__main__":
    mcp.run()
```

**型ヒントから引数スキーマが、docstring から説明が自動生成される。**
別途スキーマを書く必要がない代わりに、この2つが仕様のすべてになる。

## docstring が唯一の仕様書になる

ここが普通の関数と決定的に違うところ。**Claude はコードを読まず、docstring だけを
読んで呼び出しを組み立てる。**

だから price-dial の tool は、引数の説明より先に「何を守るか」を書いてある。

```python
@mcp.tool()
def kdp_jp_reconcile(royalty_total_jpy: float, net_orders: int) -> str:
    """**実測を作る道具。** KDPレポートの合計額と冊数から定価と率を逆算する。
    ...
    **渡す前に絞り込む条件が2つある。守らないと出た数字が意味を持たない。**

    1. KENP = 0 の本だけ — KU の読了収益が混ざると価格由来でない額が乗る
    2. 単一マーケットプレイスの本だけ — 国が混ざると通貨も税率も混ざる
    """
```

この2条件を docstring から落とすと、**呼び出し側が黙って間違える。**
KENP 込みの数字を渡しても例外は出ず、それらしい per_unit が返ってくるだけなので、
気づく手段がない。

同じ理由で `kdp_jp_breakeven` には「返す CVR は KENP を分母に入れていない」と
書いてある。書いていなければ、その CVR がそのまま広告停止の判断に使われる。

## 返り値は文字列

FastMCP の tool は文字列を返す。price-dial は JSON にして返している。

```python
def _ok(v) -> str:
    return json.dumps(v, ensure_ascii=False, indent=1)
```

`ensure_ascii=False` を付けないと日本語が `\uXXXX` になって、Claude 側でも
デバッグ時にも読めない。

## 例外を投げずに返す

```python
try:
    ...
except Exception as e:
    return _ok({"error": str(e)})
```

例外をそのまま投げるとプロトコルレベルのエラーになり、Claude が理由を掴めない。
**エラーも返り値として渡すほうが、次の呼び出しを直せる。**

ただし握りつぶすわけではない。`jp_reconcile` の `net_orders <= 0` は
`ValueError` を投げるようにしてあり、それが `error` として返る。
0冊を 0円/冊 として通すと、売れていない本の粗利が ¥0 で台帳に載るため。

## 依存

```toml
[project.optional-dependencies]
mcp = ["mcp>=1.2"]
```

MCP を使わないなら要らないので optional にしてある。
`pricedial.channels.kdp` は MCP に依存していない。
