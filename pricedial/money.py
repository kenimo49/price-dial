"""金額と、その金額をどれだけ信用してよいか。

price-dial の全計算はこの型を通る。**根拠の質は計算結果に付いて回る** —
実測値と仮値を混ぜたら、出てくる答えは仮値になる。これを型で強制するのが
このモジュールの唯一の仕事。

きっかけは 2026-08-28 の事故。Kindle 本の粗利が ¥875 と台帳に入っていて、
「✅ 実測」の札まで付いていたが、実際は `定価 × ロイヤリティ率` の暗算だった。
消費税も配信コストも引いていない。損益分岐が11%ずれたまま広告の可否を
判定しかけた。数字が間違っていたことより、**間違った数字が「実測」に
見えていたこと**のほうが問題だった。
"""
from __future__ import annotations

import enum
import math
from dataclasses import dataclass, field, replace


class Evidence(enum.IntEnum):
    """根拠の質。**値の小さいほうが弱い。**

    弱いほうが伝播で勝つので、IntEnum の順序がそのまま合成規則になる。
    """

    ASSUMED = 0
    """仮値。観測がない。この数字で金を動かさない。"""

    PARTIAL = 1
    """計算式は裏が取れているが、実観測がまだ無い。または一部だけ観測済み。"""

    MEASURED = 2
    """実測。レポートの数字を割って出した値だけがここに入る。

    定価に率を掛けた値は、どれだけ自明に見えても計算値であって観測値ではない。
    """

    @property
    def mark(self) -> str:
        return {Evidence.MEASURED: "✅", Evidence.PARTIAL: "⚠️", Evidence.ASSUMED: "🔴"}[self]


@dataclass(frozen=True)
class Amount:
    """金額 + 通貨 + 根拠の質 + そこに至った内訳。"""

    value: float
    currency: str = "JPY"
    evidence: Evidence = Evidence.ASSUMED
    label: str = ""
    steps: tuple[str, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        if not self.currency:
            raise ValueError("通貨は省略できない。国が変われば税も手数料も変わる")

    # -- 合成 ---------------------------------------------------------------
    #
    # 演算のたびに evidence は「弱いほう」に落ちる。上がることは無い。
    # 実測 ¥477 から仮の継続月数を掛けたら、出てくる LTV は仮値。

    def _combine(self, other: "Amount", op: str, value: float) -> "Amount":
        if self.currency != other.currency:
            raise ValueError(
                f"通貨が違う金額を {op} した ({self.currency} と {other.currency})。"
                "為替レートを明示して変換してから演算する"
            )
        return Amount(
            value=value,
            currency=self.currency,
            evidence=min(self.evidence, other.evidence),
            steps=self.steps + other.steps,
        )

    def __add__(self, other: "Amount") -> "Amount":
        return self._combine(other, "+", self.value + other.value)

    def __sub__(self, other: "Amount") -> "Amount":
        return self._combine(other, "-", self.value - other.value)

    def scaled(self, factor: float, *, note: str, evidence: Evidence | None = None) -> "Amount":
        """率を掛ける。note は「なぜこの率か」— 省略できない。

        evidence を渡すと、その率自体の根拠の質として合成する。省略時は据え置き
        (公式に明記された率など、金額と同じ確度で扱えるものだけ省略してよい)。
        """
        ev = self.evidence if evidence is None else min(self.evidence, evidence)
        return replace(
            self,
            value=self.value * factor,
            evidence=ev,
            steps=self.steps + (f"{note}: ×{factor}",),
        )

    def less(self, other: "Amount", *, note: str) -> "Amount":
        """控除する。内訳に残す。"""
        out = self - other
        return replace(out, steps=self.steps + (f"{note}: −{other.value:,.2f}",))

    def as_int(self) -> int:
        """円の実務は整数。**切り捨てではなく四捨五入。**

        KDP の実入金で確認済み: ¥1,250 の 35% は 397.73 だが入金は ¥398、
        ¥1,200 は 381.82 で ¥382。int() で切ると両方1円ずれる。
        (境界ちょうど .5 の実測はまだ無いので、half-up と決め打ちしている)
        """
        return math.floor(self.value + 0.5)

    def explain(self) -> str:
        head = f"{self.evidence.mark} {self.label or '金額'}: {self.value:,.2f} {self.currency}"
        if not self.steps:
            return head
        return head + "\n" + "\n".join(f"  {s}" for s in self.steps)
