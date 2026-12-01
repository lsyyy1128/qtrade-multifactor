from __future__ import annotations

import pytest

from qtrade.config import CostCfg
from qtrade.engine.broker import Broker


def test_broker_fees_and_slippage() -> None:
    broker = Broker(CostCfg())

    assert broker.lot(199) == 100
    assert broker.lot(99) == 0
    assert broker.buy_price(10.0) == pytest.approx(10.01)
    assert broker.sell_price(10.0) == pytest.approx(9.99)

    amount = 100_000.0
    assert broker.buy_fee(amount) == pytest.approx(26.0)
    assert broker.sell_fee(amount) == pytest.approx(76.0)


def test_minimum_commission_is_applied() -> None:
    broker = Broker(CostCfg())
    amount = 10_000.0

    assert broker.buy_fee(amount) == pytest.approx(5.1)
    assert broker.sell_fee(amount) == pytest.approx(10.1)
