from __future__ import annotations

import pandas as pd
import pytest

from qtrade.analytics.metrics import (
    max_drawdown,
    period_metrics,
    total_return,
)


def test_core_performance_metrics() -> None:
    nav = pd.Series(
        [1.0, 1.1, 0.99, 1.05],
        index=pd.date_range("2024-01-01", periods=4, freq="D"),
    )

    assert total_return(nav) == pytest.approx(0.05)
    assert max_drawdown(nav) == pytest.approx(0.99 / 1.1 - 1.0)


def test_period_metrics_renormalize_both_series() -> None:
    index = pd.date_range("2024-01-01", periods=4, freq="D")
    nav = pd.Series([0.8, 0.9, 1.0, 0.95], index=index)
    bench = pd.Series([1.6, 1.7, 1.8, 1.5], index=index)

    result = period_metrics(
        nav,
        bench,
        "2024-01-01",
        "2024-01-04",
        rf_annual=0.02,
        trading_days=252,
    )

    assert result["strategy"]["start"] == "2024-01-01"
    assert result["benchmark"]["start"] == "2024-01-01"
    assert result["strategy"]["total_return"] == pytest.approx(0.95 / 0.8 - 1.0)
    assert result["benchmark"]["total_return"] == pytest.approx(1.5 / 1.6 - 1.0)
