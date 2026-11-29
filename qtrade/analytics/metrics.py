"""绩效指标（成员 2 主责，成员 1 复核）：累计收益、年化、最大回撤、夏普。

四个必报指标的公式与口径写在这里，报告中直接引用：
    累计收益率 = NAV_end / NAV_start - 1
    年化收益率 = (1 + 累计收益率) ** (252 / 交易日数) - 1
    最大回撤   = min(NAV / cummax(NAV) - 1)
    夏普比率   = mean(日超额收益) / std(日超额收益) * sqrt(252)，无风险利率年化 2%
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def drawdown(nav: pd.Series) -> pd.Series:
    return nav / nav.cummax() - 1.0


def _ann_factor(n: int, trading_days: int = 252) -> float:
    return trading_days / max(n, 1)


def max_drawdown(nav: pd.Series) -> float:
    if len(nav) < 2:
        return np.nan
    return float(drawdown(nav).min())


def max_dd_window(nav: pd.Series) -> tuple[pd.Timestamp, pd.Timestamp] | tuple[None, None]:
    """返回最大回撤的（峰值日, 谷底日）。"""
    if len(nav) < 2:
        return None, None
    dd = drawdown(nav)
    trough = dd.idxmin()
    peak = nav.loc[:trough].idxmax()
    return peak, trough


def total_return(nav: pd.Series) -> float:
    if len(nav) < 2:
        return np.nan
    return float(nav.iloc[-1] / nav.iloc[0] - 1.0)


def cagr(nav: pd.Series, trading_days: int = 252) -> float:
    if len(nav) < 2:
        return np.nan
    n = len(nav) - 1
    tr = nav.iloc[-1] / nav.iloc[0]
    if tr <= 0:
        return np.nan
    return float(tr ** (trading_days / n) - 1.0)


def annual_vol(nav: pd.Series, trading_days: int = 252) -> float:
    ret = nav.pct_change().dropna()
    if len(ret) < 2:
        return np.nan
    return float(ret.std(ddof=1) * np.sqrt(trading_days))


def sharpe(nav: pd.Series, rf_annual: float = 0.02, trading_days: int = 252) -> float:
    ret = nav.pct_change().dropna()
    if len(ret) < 3 or ret.std(ddof=1) == 0:
        return np.nan
    excess = ret - rf_annual / trading_days
    return float(excess.mean() / excess.std(ddof=1) * np.sqrt(trading_days))


def calmar(nav: pd.Series, trading_days: int = 252) -> float:
    mdd = max_drawdown(nav)
    return float(cagr(nav, trading_days) / abs(mdd)) if mdd and mdd < 0 else np.nan


def summary(nav: pd.Series, rf_annual: float = 0.02, trading_days: int = 252,
            name: str = "strategy") -> dict:
    """一个净值序列的全套指标。"""
    peak, trough = max_dd_window(nav)
    return {
        "name": name,
        "start": nav.index[0].strftime("%Y-%m-%d") if len(nav) else None,
        "end": nav.index[-1].strftime("%Y-%m-%d") if len(nav) else None,
        "trading_days": int(len(nav)),
        "total_return": total_return(nav),
        "cagr": cagr(nav, trading_days),
        "max_drawdown": max_drawdown(nav),
        "max_dd_peak": peak.strftime("%Y-%m-%d") if peak is not None else None,
        "max_dd_trough": trough.strftime("%Y-%m-%d") if trough is not None else None,
        "sharpe": sharpe(nav, rf_annual, trading_days),
        "annual_vol": annual_vol(nav, trading_days),
        "calmar": calmar(nav, trading_days),
    }


def period_metrics(nav: pd.Series, bench: pd.Series, start: str, end: str,
                   rf_annual: float, trading_days: int) -> dict:
    """样本内 / 样本外分段指标（净值各自重新归一到 1.0 起算）。"""
    m = (nav.index >= pd.Timestamp(start)) & (nav.index <= pd.Timestamp(end))
    s = nav[m]
    b = bench.reindex(s.index)
    if len(s) < 2:
        return {}
    s = s / s.iloc[0]
    b = b / b.iloc[0]
    out = {"strategy": summary(s, rf_annual, trading_days, "strategy"),
           "benchmark": summary(b, rf_annual, trading_days, "benchmark")}
    out["excess_total"] = out["strategy"]["total_return"] - out["benchmark"]["total_return"]
    out["excess_cagr"] = out["strategy"]["cagr"] - out["benchmark"]["cagr"]
    # 信息比率：日超额收益 / 跟踪误差
    diff = s.pct_change() - b.pct_change()
    diff = diff.dropna()
    if len(diff) > 3 and diff.std(ddof=1) > 0:
        out["information_ratio"] = float(diff.mean() / diff.std(ddof=1) * np.sqrt(trading_days))
    else:
        out["information_ratio"] = np.nan
    out["win_rate_daily"] = float((diff > 0).mean()) if len(diff) else np.nan
    return out


def yearly_returns(nav: pd.Series, bench: pd.Series) -> pd.DataFrame:
    """分年度收益对比（策略 vs 基准）。"""
    rows = []
    for year, grp in nav.groupby(nav.index.year):
        b = bench.reindex(grp.index)
        rows.append({
            "year": year,
            "strategy": grp.iloc[-1] / grp.iloc[0] - 1.0,
            "benchmark": b.iloc[-1] / b.iloc[0] - 1.0,
        })
    df = pd.DataFrame(rows)
    if not df.empty:
        df["excess"] = df["strategy"] - df["benchmark"]
    return df
