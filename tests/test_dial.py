"""ダイヤル・損益分岐・逆算。

`test_kdp_jp.py` が「1点の計算が実入金と合うか」を見るのに対して、
こちらは**価格を動かしたときに何が起きるか**を固定する。
"""
import pytest

from pricedial.channels.kdp import (
    jp_available_rate, jp_breakeven, jp_dial, jp_reconcile,
)


class TestAvailableRate:
    def test_select_within_band_gets_70(self):
        assert jp_available_rate(1250, select_enrolled=True) == 0.70

    @pytest.mark.parametrize("price", [1651, 1700, 2000, 249])
    def test_outside_band_falls_to_35(self, price):
        assert jp_available_rate(price, select_enrolled=True) == 0.35

    def test_1500_is_inside_the_band(self):
        """上限は 2026-08-30 時点で ¥1,650。¥1,500 は 70% 側にある。

        以前は上限 ¥1,250 で、¥1,500 は 35% に落ちると誤って扱っていた。
        """
        assert jp_available_rate(1500, select_enrolled=True) == 0.70

    def test_without_select_always_35(self):
        """Zenn 併売は Select に入れないので、価格帯の中でも 35% 固定。"""
        assert jp_available_rate(1250, select_enrolled=False) == 0.35


class TestDial:
    def test_the_cliff_between_1650_and_1700(self):
        """**¥50 の値上げで手取りが半分近く落ちる。** これを見せるのが dial の主目的。"""
        rows = {r["price_jpy"]: r for r in jp_dial([1650, 1700], file_size_mb=7.71)}
        assert rows[1650]["rate"] == 0.70
        assert rows[1700]["rate"] == 0.35
        assert rows[1700]["takehome_jpy"] < rows[1650]["takehome_jpy"] * 0.6
        assert "warning" in rows[1700]

    def test_no_warning_when_takehome_rises(self):
        rows = jp_dial([1300, 1500], file_size_mb=7.71)
        assert all("warning" not in r for r in rows)

    def test_rows_are_sorted_by_price(self):
        rows = jp_dial([1500, 500, 1000])
        assert [r["price_jpy"] for r in rows] == [500, 1000, 1500]


class TestBreakeven:
    def test_atse_at_cpc_50(self):
        """ai-text-slop-escape (¥1,250 / Select / 7.71MB) を CPC ¥50 で回した場合。"""
        r = jp_breakeven(1250, cpc_jpy=50, file_size_mb=7.71)
        assert r["breakeven_cvr_pct"] == pytest.approx(6.35, abs=0.05)

    def test_cheaper_book_needs_higher_cvr(self):
        low = jp_breakeven(500, cpc_jpy=50)["breakeven_cvr_pct"]
        high = jp_breakeven(1250, cpc_jpy=50, file_size_mb=7.71)["breakeven_cvr_pct"]
        assert low > high

    def test_kenp_caveat_is_always_returned(self):
        """KENP を分母に入れ忘れると効いている広告を止める。注意書きを落とさない。"""
        assert "KENP" in jp_breakeven(1250, cpc_jpy=50)["note"]


class TestReconcile:
    @pytest.mark.parametrize("total,orders,price", [
        (7960, 20, 1250),   # ナレッジグラフ活用大全
        (5724, 12, 1500),   # ハーネス・エンジニアリング
        (954, 6, 500),      # MCP実践セキュリティ
        (764, 2, 1200),     # 音声AIの300ms
    ])
    def test_recovers_price_from_real_kdp_reports(self, total, orders, price):
        """実レポートの (合計, 冊数) から定価を当てる。"""
        r = jp_reconcile(total, orders)
        assert any(m["price_jpy"] == price and m["rate"] == 0.35 for m in r["matches"])

    def test_zero_orders_is_an_error_not_a_zero(self):
        """0冊を 0円/冊 として通すと、売れていない本の粗利が 0 で台帳に載る。"""
        with pytest.raises(ValueError):
            jp_reconcile(0, 0)

    def test_no_match_says_what_to_suspect(self):
        r = jp_reconcile(1234, 1)
        assert r["matches"] == []
        assert "KENP" in r["verdict"]
