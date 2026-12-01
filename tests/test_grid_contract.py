from __future__ import annotations

from qtrade import cli
from qtrade.config import Config


def test_grid_without_momentum_does_not_search_hidden_parameter(monkeypatch) -> None:
    base = Config()
    base.factor.momentum = 0.0

    def fake_run_once(cfg, rebuild=False, full_stats=True):
        assert full_stats is False
        stats = {
            "in_sample": {
                "strategy": {
                    "cagr": 0.05,
                    "sharpe": 0.5,
                    "max_drawdown": -0.1,
                },
                "excess_cagr": 0.02,
            }
        }
        return object(), stats

    monkeypatch.setattr(cli, "run_once", fake_run_once)
    _, result = cli.grid_search(base)

    assert "mom_long" not in result.columns
    assert set(result["top_n"]) == {15, 20, 30}
    assert set(result["ma_window"]) == {60, 120}
