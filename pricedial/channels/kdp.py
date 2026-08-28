"""Amazon KDP のロイヤリティ。いまは Amazon.co.jp のみ。

**KDP はロイヤリティ率を税込価格ではなく税抜価格に掛ける。** これが日本の
KDP 計算で最も踏まれる罠で、`定価 × 0.7` は必ず過大になる。

出典 (2026-08-28 時点):
https://kdp.amazon.co.jp/ja_JP/help/topic/G200634500

  消費税   「付加価値税率/(1 + 付加価値税率) x 付加価値税等込み希望小売価格」
  配信      「Amazon.co.jp: ¥1/MB」
  最低配信  「電子書籍の最低配信コストは、ファイル サイズに関係なく、
             日本円での販売については ¥1」
  10MB      「日本での販売では、10 MB 以上の書籍に関しては配信コストが
             差し引かれません」
  35%時     「該当しません。ロイヤリティの計算時に、配信コストは控除されません」

最後の2つは直感に反する。**日本では 10MB を超えると配信コストが ¥0 になる**ので、
ファイルを軽くすると手取りが減る帯がある (7.71MB=−¥8 / 10.1MB=−¥0)。
"""
from __future__ import annotations

from dataclasses import dataclass

from ..money import Amount, Evidence

JP_TAX_RATE = 0.10
JP_DELIVERY_PER_MB = 1.0
JP_DELIVERY_MINIMUM = 1.0
JP_DELIVERY_FREE_ABOVE_MB = 10.0

# 70% を選べる税込価格帯 (Amazon.co.jp)。外れると自動的に 35%。
JP_70_MIN, JP_70_MAX = 250, 1250


@dataclass(frozen=True)
class KdpResult:
    royalty: Amount
    rate: float
    tax: Amount
    delivery: Amount
    notes: tuple[str, ...]

    def explain(self) -> str:
        return self.royalty.explain() + "".join(f"\n  ! {n}" for n in self.notes)


def jp_royalty(
    list_price_jpy: int,
    *,
    rate: float,
    file_size_mb: float | None = None,
    evidence: Evidence = Evidence.PARTIAL,
) -> KdpResult:
    """Amazon.co.jp の1冊あたりロイヤリティ。

    list_price_jpy は **税込**の希望小売価格 (KDP の入力欄に入れる額)。
    rate は 0.70 か 0.35。70% で file_size_mb を省略すると、配信コストを
    引けないので上限値が返る — その場合は evidence を下げて返す。
    """
    if rate not in (0.70, 0.35):
        raise ValueError(f"KDP のロイヤリティ率は 0.70 か 0.35 のどちらか (来た値: {rate})")

    notes: list[str] = []
    price = Amount(list_price_jpy, "JPY", evidence, f"希望小売価格 ¥{list_price_jpy:,} (税込)")

    if rate == 0.70 and not (JP_70_MIN <= list_price_jpy <= JP_70_MAX):
        notes.append(
            f"税込 ¥{list_price_jpy:,} は 70% の価格帯 (¥{JP_70_MIN}-¥{JP_70_MAX}) の外。"
            "実際には 35% になる"
        )

    tax_amount = list_price_jpy * JP_TAX_RATE / (1 + JP_TAX_RATE)
    tax = Amount(tax_amount, "JPY", price.evidence, "消費税")
    net = price.less(tax, note=f"消費税 (10/110 × 税込価格)")

    if rate == 0.35:
        # 35% では配信コストを引かない (公式明記)。
        delivery = Amount(0.0, "JPY", Evidence.MEASURED, "配信コスト (35%では非控除)")
        royalty = net.scaled(rate, note="ロイヤリティ 35%")
    else:
        delivery, dnote = _jp_delivery(file_size_mb, price.evidence)
        if dnote:
            notes.append(dnote)
        royalty = net.scaled(rate, note="ロイヤリティ 70%").less(
            delivery, note=f"配信コスト"
        )
        if file_size_mb is None:
            royalty = Amount(
                royalty.value, royalty.currency,
                min(royalty.evidence, Evidence.PARTIAL),
                royalty.label, royalty.steps,
            )

    royalty = Amount(
        royalty.value, "JPY", royalty.evidence,
        f"KDP JP ロイヤリティ (¥{list_price_jpy:,} / {int(rate * 100)}%)",
        royalty.steps,
    )
    return KdpResult(royalty=royalty, rate=rate, tax=tax, delivery=delivery, notes=tuple(notes))


def _jp_delivery(file_size_mb: float | None, evidence: Evidence) -> tuple[Amount, str]:
    if file_size_mb is None:
        return (
            # 不明でも幅は ¥0-¥10 に閉じている (¥1/MB・10MB超で無料)。
            # 当てずっぽうではないので ASSUMED まで落とさない。
            Amount(0.0, "JPY", Evidence.PARTIAL, "配信コスト (サイズ不明)"),
            "ファイルサイズが不明なので配信コストを引いていない。返り値は上限 "
            "(実際の差は最大 ¥10)",
        )
    if file_size_mb >= JP_DELIVERY_FREE_ABOVE_MB:
        return (
            Amount(0.0, "JPY", Evidence.MEASURED, "配信コスト (10MB以上は非控除)"),
            f"{file_size_mb}MB は 10MB 以上なので配信コストが引かれない",
        )
    cost = max(file_size_mb * JP_DELIVERY_PER_MB, JP_DELIVERY_MINIMUM)
    gap = JP_DELIVERY_FREE_ABOVE_MB - file_size_mb
    note = ""
    if gap <= 3.0:
        note = (
            f"あと {gap:.2f}MB 増やすと配信コストが ¥0 になる "
            f"(いまは −¥{cost:,.0f})。日本では重いほうが手取りが多い"
        )
    return Amount(cost, "JPY", evidence, f"配信コスト ({file_size_mb}MB × ¥1/MB)"), note
