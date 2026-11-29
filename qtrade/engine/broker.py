"""撮合与成本模型（回测层）。

刻意做成“逐笔按金额比例计费 + 手数取整 + 涨跌停/停牌不可成交”的显式规则，
而不是简单地在净值上乘一个费率——这样交易记录里的每一笔都能解释清楚。
"""

from __future__ import annotations

from dataclasses import dataclass

from ..config import CostCfg


@dataclass
class Fill:
    code: str
    side: str           # buy / sell
    shares: int
    price: float
    amount: float       # 成交金额（不含费用）
    fee: float          # 全部费用
    reason: str


class Broker:
    def __init__(self, cost: CostCfg):
        self.c = cost

    # ---------------- 费用 ----------------
    def buy_fee(self, amount: float) -> float:
        c = self.c
        commission = max(c.min_commission, amount * c.commission)
        return commission + amount * c.transfer_fee

    def sell_fee(self, amount: float) -> float:
        c = self.c
        commission = max(c.min_commission, amount * c.commission)
        return commission + amount * c.transfer_fee + amount * c.stamp_duty

    # ---------------- 成交价（含滑点） ----------------
    def buy_price(self, open_px: float) -> float:
        return open_px * (1.0 + self.c.slippage)

    def sell_price(self, open_px: float) -> float:
        return open_px * (1.0 - self.c.slippage)

    def lot(self, shares: float) -> int:
        return int(max(0, shares) // self.c.lot_size * self.c.lot_size)
