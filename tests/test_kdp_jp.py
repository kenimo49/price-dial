"""KDP JP の計算を、実際の入金額に対して固定する。

ここに並んでいるのは想定値ではなく、**KDPレポートから割り出した実額**。
`royalty ÷ net_orders` で1冊あたりが戻る (KDP は価格を返さないが、割れば出る)。
KENP が混ざると KU の読了収益で汚れるので `KENP=0` かつ `Amazon.co.jp 単独`
の本だけを使っている。

観測窓は4つ (2026-04-21..07-18 / 07-01..07-31 / 08-01..08-14 / 08-01..08-23)。
**4窓すべてで同じ1冊あたり額が出た**ので、単発の偶然ではない。

このテストが落ちたら、KDP がルールを変えたか、こちらの式が壊れたかのどちらか。
どちらにせよ台帳の粗利を引き直すまで先に進まない。
"""
import pytest

from pricedial.channels.kdp import jp_royalty
from pricedial.money import Evidence

# (税込定価, 実測1冊あたり, 本のタイトル)
MEASURED_35 = [
    (1500, 477, "ハーネス・エンジニアリング"),
    (1500, 477, "LLMを「嘘つき」から「専門家」に変える技術"),
    (1250, 398, "ナレッジグラフ活用大全"),
    (1200, 382, "音声AIの300ms"),
    (500, 159, "MCP実践セキュリティ"),
]


@pytest.mark.parametrize("price,expected,title", MEASURED_35)
def test_35_percent_matches_kdp_reports(price, expected, title):
    """35% の実測5点。1円のズレも許さない。"""
    got = jp_royalty(price, rate=0.35).royalty.as_int()
    assert got == expected, f"{title}: ¥{price} → 計算 ¥{got} / 実測 ¥{expected}"


def test_35_percent_deducts_no_delivery_cost():
    """35% では配信コストが引かれない (公式明記)。

    実測が小数まで一致したのはこれが理由。ファイルサイズを渡しても変わらない。
    """
    a = jp_royalty(1500, rate=0.35).royalty.value
    b = jp_royalty(1500, rate=0.35, file_size_mb=7.71).royalty.value
    assert a == b == pytest.approx(477.27, abs=0.01)


def test_naive_multiplication_is_the_bug_we_are_guarding_against():
    """`定価 × 率` は必ず過大になる。2026-08-28 の ¥875 事故の再発防止."""
    naive = 1250 * 0.70
    real = jp_royalty(1250, rate=0.70, file_size_mb=7.71).royalty.value
    assert naive == 875.0
    assert real < naive
    assert round(naive - real) == 87  # 消費税 ¥114 が主因、配信 ¥8 が上乗せ


def test_70_percent_with_known_file_size():
    """ai-text-slop-escape (¥1,250 / 7.71MB / Select)。

    **ここだけ ¥1 の幅が残っている。** 70% の入金実績がまだ1件も無いので、
    KDP が配信コストを先に丸めるのか (795.45 − 8 = 787) 最後にまとめて
    丸めるのか (795.45 − 7.71 = 787.74 → 788) を決められない。

    実測が出るまで幅のまま持つ。片方に決め打ちすると、それが「実測」の顔で
    台帳に載る — 2026-08-28 の ¥875 と同じ壊れ方をする。
    marketing-ops の台帳は保守側の ¥787 を採っている。
    """
    r = jp_royalty(1250, rate=0.70, file_size_mb=7.71)
    assert r.royalty.value == pytest.approx(787.74, abs=0.01)
    assert r.royalty.as_int() in (787, 788)
    assert r.delivery.value == pytest.approx(7.71)
    # 実測が無い以上、この数字は MEASURED を名乗れない
    assert r.royalty.evidence is not Evidence.MEASURED


def test_jp_delivery_is_free_above_10mb():
    """日本では 10MB 以上だと配信コストが引かれない = 重いほうが手取りが多い。"""
    light = jp_royalty(1250, rate=0.70, file_size_mb=9.9).royalty.value
    heavy = jp_royalty(1250, rate=0.70, file_size_mb=10.1).royalty.value
    assert heavy > light
    assert heavy == pytest.approx(795.45, abs=0.01)


def test_unknown_file_size_returns_ceiling_and_drops_evidence():
    """サイズ不明なら配信コストを引けない。上限値を返すが、根拠は落とす。"""
    r = jp_royalty(1250, rate=0.70, evidence=Evidence.MEASURED)
    assert r.royalty.value == pytest.approx(795.45, abs=0.01)
    assert r.royalty.evidence is Evidence.PARTIAL
    assert any("上限" in n for n in r.notes)


def test_70_percent_outside_price_band_is_flagged():
    """¥1,250 を超えると 70% を選べない。黙って計算せず警告する。"""
    r = jp_royalty(2000, rate=0.70, file_size_mb=5)
    assert any("70% の価格帯" in n for n in r.notes)


def test_evidence_never_upgrades():
    """仮値から実測は生まれない。"""
    r = jp_royalty(1500, rate=0.35, evidence=Evidence.ASSUMED)
    assert r.royalty.evidence is Evidence.ASSUMED
