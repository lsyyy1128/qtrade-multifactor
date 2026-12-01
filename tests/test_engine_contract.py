from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from qtrade.config import Config
from qtrade.data.loader import Market
from qtrade.engine.backtest import BacktestEngine
from qtrade.strategy.multifactor import Signal


def _market(limit_up_on_execution: bool = False) -> Market:
    dates = pd.bdate_range("2020-01-01", periods=140)
    codes = ["sh.600000", "sh.600001"]
    price_path = 10.0 + np.arange(len(dates), dtype=float) * 0.01
    base = pd.DataFrame(
        {
            code: price_path + i * 10.0
            for i, code in enumerate(codes)
        },
        index=dates,
    )
    close = base + 0.02
    open_px = base.copy()
    pct = pd.DataFrame(0.0, index=dates, columns=codes)
    if limit_up_on_execution:
        pct.loc[dates[71], codes[0]] = 10.0

    zeros = pd.DataFrame(0.0, index=dates, columns=codes)
    return Market(
        dates=dates,
        codes=codes,
        open=open_px,
        close=close,
        pct_chg=pct,
        amount=pd.DataFrame(1e9, index=dates, columns=codes),
        turn=pd.DataFrame(1.0, index=dates, columns=codes),
        tradestatus=pd.DataFrame(1.0, index=dates, columns=codes),
        is_st=zeros.copy(),
        pe_ttm=pd.DataFrame(10.0, index=dates, columns=codes),
        pb_mrq=pd.DataFrame(1.0, index=dates, columns=codes),
        benchmark=pd.DataFrame(
            {"sh.000300": 3000.0 + pd.Series(range(len(dates)), index=dates)},
            index=dates,
        ),
    )


class _DeterministicStrategy:
    def __init__(self, market: Market):
        self.market = market
        self.bench = market.benchmark["sh.000300"]
        self.holdings: list[str] = []

    def set_holdings(self, codes: list[str]) -> None:
        self.holdings = list(codes)

    def stop_hits(self, i: int, cost_basis: dict[str, float]) -> list[str]:
        return []

    def target_weights(self, i: int) -> Signal:
        weights = pd.Series(0.0, index=self.market.codes)
        weights.iloc[0] = 0.5
        return Signal(
            date=self.market.dates[i],
            weights=weights,
            exposure=0.5,
            scores=weights.copy(),
        )


def _config(market: Market) -> Config:
    cfg = Config()
    cfg.backtest.start_date = market.dates[70].strftime("%Y-%m-%d")
    cfg.backtest.end_date = market.dates[-1].strftime("%Y-%m-%d")
    cfg.backtest.in_sample = (
        cfg.backtest.start_date,
        cfg.backtest.end_date,
    )
    cfg.backtest.out_sample = (
        market.dates[100].strftime("%Y-%m-%d"),
        cfg.backtest.end_date,
    )
    cfg.strategy.rebalance_days = 1000
    return cfg


def test_signal_executes_next_day_and_nav_starts_at_one() -> None:
    market = _market()
    cfg = _config(market)

    result = BacktestEngine(market, _DeterministicStrategy(market), cfg).run()

    assert result.nav.iloc[0] == pytest.approx(1.0)
    assert result.bench_nav.iloc[0] == pytest.approx(1.0)
    assert not result.trades.empty
    assert result.trades.iloc[0]["date"] == market.dates[71]


def test_limit_up_blocks_buy_on_execution_day() -> None:
    market = _market(limit_up_on_execution=True)
    cfg = _config(market)

    result = BacktestEngine(market, _DeterministicStrategy(market), cfg).run()

    assert result.trades.empty
