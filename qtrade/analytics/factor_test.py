"""因子有效性检验：Rank IC / IC_IR / 分组收益（成员 1 用于“策略设计”的证据）。

口径：
    每 20 个交易日一次截面，用当日因子值与该截面未来 20 日收益做 Spearman 相关（Rank IC）；
    IC_IR = IC 均值 / IC 标准差；t 值 ≈ IC 均值 / (IC 标准差 / sqrt(N))。
只统计样本内区间，避免用样本外结果反过来挑因子。
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from ..config import Config
from ..data.loader import Market
from ..factors.library import reversal


def build_all_panels(market: Market, cfg: Config) -> dict[str, pd.DataFrame]:
    """包含候选因子的完整面板（与策略实际使用的子集分开，便于对照）。"""
    from ..factors.library import build_factor_panels, momentum, volatility

    close = market.close
    panels = build_factor_panels(market, cfg.factor)
    panels["reversal_5"] = reversal(close, 5)
    panels["reversal_20"] = reversal(close, 20)
    panels["momentum_120"] = momentum(close, 120)
    panels["vol_60"] = volatility(close, 60)
    # "low_turnover" 与 "turnover"（负向）是同一个因子的两种写法，只保留可读性更好的名字，
    # 否则 IC 表里会出现两行完全相同的记录、出图时同一位置叠两根柱。
    panels["low_turnover"] = panels.pop("turnover")   # 原名 turnover 实为"低换手"，仅改名
    panels.pop("reversal", None)          # 与 reversal_20 重复
    return panels


def ic_table(market: Market, cfg: Config, step: int = 20,
             start: str | None = None, end: str | None = None) -> pd.DataFrame:
    from ..strategy.multifactor import MultiFactorStrategy

    start = start or cfg.backtest.in_sample[0]
    end = end or cfg.backtest.in_sample[1]
    strat = MultiFactorStrategy(market, cfg)
    panels = build_all_panels(market, cfg)

    fwd = market.close.shift(-step) / market.close - 1.0      # 未来 20 日收益（仅用于检验）
    dates = market.dates
    idx = [i for i in range(0, len(dates) - step, step)
           if pd.Timestamp(start) <= dates[i] <= pd.Timestamp(end)]

    records = {k: [] for k in panels}
    for i in idx:
        elig = strat.eligible_at(i)
        y = fwd.iloc[i].where(elig).dropna()
        if len(y) < 30:
            continue
        for name, pan in panels.items():
            x = pan.iloc[i].where(elig).dropna()
            common = x.index.intersection(y.index)
            if len(common) < 30:
                continue
            records[name].append(x[common].corr(y[common], method="spearman"))

    rows = []
    for name, ics in records.items():
        s = pd.Series(ics).dropna()
        if len(s) < 8:
            continue
        rows.append({
            "factor": name,
            "n_periods": len(s),
            "ic_mean": float(s.mean()),
            "ic_std": float(s.std(ddof=1)),
            "ic_ir": float(s.mean() / s.std(ddof=1)) if s.std(ddof=1) > 0 else np.nan,
            "ic_positive_ratio": float((s > 0).mean()),
            "t_stat": float(s.mean() / s.std(ddof=1) * np.sqrt(len(s)))
            if s.std(ddof=1) > 0 else np.nan,
        })
    return pd.DataFrame(rows).sort_values("ic_mean", ascending=False)


def quantile_returns(market: Market, cfg: Config, factor_panel: pd.DataFrame,
                     name: str, n_group: int = 5, step: int = 20,
                     start: str | None = None, end: str | None = None) -> pd.DataFrame:
    """按因子值分 5 组，统计各组未来 step 日的平均收益（检验单调性）。"""
    from ..strategy.multifactor import MultiFactorStrategy

    start = start or cfg.backtest.in_sample[0]
    end = end or cfg.backtest.in_sample[1]
    strat = MultiFactorStrategy(market, cfg)
    fwd = market.close.shift(-step) / market.close - 1.0
    dates = market.dates
    idx = [i for i in range(0, len(dates) - step, step)
           if pd.Timestamp(start) <= dates[i] <= pd.Timestamp(end)]

    buckets: dict[int, list[float]] = {g: [] for g in range(1, n_group + 1)}
    for i in idx:
        elig = strat.eligible_at(i)
        x = factor_panel.iloc[i].where(elig).dropna()
        y = fwd.iloc[i].where(elig).dropna()
        common = x.index.intersection(y.index)
        if len(common) < n_group * 8:
            continue
        ranks = x[common].rank(pct=True)
        for g in range(1, n_group + 1):
            lo, hi = (g - 1) / n_group, g / n_group
            members = ranks[(ranks > lo) & (ranks <= hi)].index
            if len(members):
                buckets[g].append(float(y[members].mean()))
    return pd.DataFrame({
        "group": [f"Q{g}" for g in buckets],
        "mean_fwd_return": [float(np.mean(v)) if v else np.nan for v in buckets.values()],
        "n_periods": [len(v) for v in buckets.values()],
        "factor": name,
    })
