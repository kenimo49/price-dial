#!/usr/bin/env python3
"""price-dial の MCP サーバー — Claude から手取りを引く。

    claude mcp add price-dial -- python3 -m pricedial.mcp_server

道具の説明文は Claude が読む唯一の仕様書なので、**「何を渡すか」より先に
「何を信じてよいか」を書く**。このツールの出力は evidence を必ず含んでいて、
`ASSUMED` の数字で金を動かさないことが利用側の責任になる。
"""
from __future__ import annotations

import json

from mcp.server.fastmcp import FastMCP

from .channels import kdp
from .money import Evidence

mcp = FastMCP("price-dial")


def _ok(v) -> str:
    return json.dumps(v, ensure_ascii=False, indent=1)


def _fail(e: Exception) -> str:
    return _ok({"error": str(e)})


@mcp.tool()
def kdp_jp_takehome(
    list_price_jpy: int,
    select_enrolled: bool = True,
    file_size_mb: float | None = None,
) -> str:
    """Amazon.co.jp で1冊売れたときの手取りと、その内訳。

    list_price_jpy は **税込**の希望小売価格 (KDP の入力欄に入れる額)。
    ロイヤリティ率は価格帯と Select 登録から自動で決まる (70% は税込
    ¥250-1,250 かつ Select 登録のときだけ)。

    **`定価 × 0.7` で概算しないこと。** KDP は消費税を引いた税抜価格に率を
    掛けるので、暗算は必ず過大になる (¥1,250 なら ¥875 ではなく ¥787)。

    file_size_mb を渡すと配信コストまで引く。省略すると上限値が返り、
    evidence が PARTIAL に落ちる。
    """
    try:
        rate = kdp.jp_available_rate(list_price_jpy, select_enrolled=select_enrolled)
        r = kdp.jp_royalty(list_price_jpy, rate=rate, file_size_mb=file_size_mb)
        return _ok({
            "price_jpy": list_price_jpy,
            "rate": rate,
            "takehome_jpy": r.royalty.as_int(),
            "takehome_pct": round(r.royalty.value / list_price_jpy * 100, 1),
            "tax_jpy": round(r.tax.value, 2),
            "delivery_jpy": round(r.delivery.value, 2),
            "evidence": r.royalty.evidence.name,
            "breakdown": list(r.royalty.steps),
            "notes": list(r.notes),
        })
    except Exception as e:  # noqa: BLE001
        return _fail(e)


@mcp.tool()
def kdp_jp_dial(
    prices_jpy: list[int],
    select_enrolled: bool = True,
    file_size_mb: float | None = None,
) -> str:
    """価格を振って手取りを並べる。**値付けを決める前にこれを見る。**

    Amazon.co.jp には **¥1,250 と ¥1,300 の間に 70%→35% の崖**がある。
    ¥50 値上げすると手取りが半分近く落ちるので、価格を1点だけ計算していると
    崖の向こう側にいることに気づけない。

    候補価格を3-5点渡して、崖をまたいでいないかを確認する用途。
    手取りが前の行より減る行には warning が付く。
    """
    try:
        return _ok(kdp.jp_dial(prices_jpy, select_enrolled=select_enrolled,
                               file_size_mb=file_size_mb))
    except Exception as e:  # noqa: BLE001
        return _fail(e)


@mcp.tool()
def kdp_jp_breakeven(
    list_price_jpy: int,
    cpc_jpy: float,
    select_enrolled: bool = True,
    file_size_mb: float | None = None,
) -> str:
    """広告の損益分岐 CVR。ACOS 100% になる転換率を返す。

    Amazon はリファラ別の売上を返さないので、本の広告は ACOS でしか判定できない。

    **返す CVR は KENP を分母に入れていない。** Select 本は注文0でも KU の読了が
    回るので、実運用では `注文 × 粗利 + KENP × 約¥0.5/page` で割る。注文だけで
    割ると、効いている広告を過小評価して止めることになる。
    """
    try:
        return _ok(kdp.jp_breakeven(list_price_jpy, cpc_jpy=cpc_jpy,
                                    select_enrolled=select_enrolled,
                                    file_size_mb=file_size_mb))
    except Exception as e:  # noqa: BLE001
        return _fail(e)


@mcp.tool()
def kdp_jp_reconcile(royalty_total_jpy: float, net_orders: int) -> str:
    """**実測を作る道具。** KDPレポートの合計額と冊数から定価と率を逆算する。

    KDP は価格を返さないが `royalty ÷ net_orders` で1冊あたりが戻り、それが
    `定価 × (100/110) × 率` のどれと一致するかを照合できる。一致すれば、その
    per_unit は計算値ではなく**観測値**として使える。

    **渡す前に絞り込む条件が2つある。守らないと出た数字が意味を持たない。**

    1. KENP = 0 の本だけ — KU の読了収益が混ざると価格由来でない額が乗る
    2. 単一マーケットプレイスの本だけ — 国が混ざると通貨も税率も混ざる

    一致しなかったときは、定価候補を広げる前に上の2条件を疑う。
    """
    try:
        return _ok(kdp.jp_reconcile(royalty_total_jpy, net_orders))
    except Exception as e:  # noqa: BLE001
        return _fail(e)


@mcp.tool()
def evidence_guide() -> str:
    """出力に付く evidence の意味と、それぞれで何をしてよいか。

    数字を使う前にこれを引く。**evidence は演算のたびに弱いほうへ落ちる。
    上がることはない。**
    """
    return _ok({
        "levels": [
            {"name": Evidence.MEASURED.name, "mark": Evidence.MEASURED.mark,
             "意味": "実測。レポートの数字を割って出した値だけがここに入る",
             "してよいこと": "損益分岐・広告上限・値付けの判断に使える"},
            {"name": Evidence.PARTIAL.name, "mark": Evidence.PARTIAL.mark,
             "意味": "計算式は公式で裏が取れているが、実観測がまだ無い",
             "してよいこと": "見積もりに使ってよい。ただし判断に使うときは"
                             "「実観測ではない」と添える"},
            {"name": Evidence.ASSUMED.name, "mark": Evidence.ASSUMED.mark,
             "意味": "仮値。観測がない",
             "してよいこと": "**この数字で金を動かさない。**"
                             "検討の叩き台までに留める"},
        ],
        "伝播": "演算のたびに弱いほうへ落ちる。実測の粗利に仮の継続月数を"
                "掛けたら、出てくる LTV は仮値になる",
        "実測の定義": "定価に率を掛けた値は、どれだけ自明に見えても計算値であって"
                      "観測値ではない。この区別が消えると、検算されない数字が"
                      "「実測」の顔で台帳に載る",
    })


if __name__ == "__main__":
    mcp.run()
