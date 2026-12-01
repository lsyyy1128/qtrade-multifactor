"""因子库与横截面预处理。

每个因子的取值只用“当日及以前”的数据（rolling / shift 全部向后看），
因此在第 t 日调仓时读取第 t 行不会引入未来信息。
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from ..config import FactorCfg
from ..data.loader import Market


# --------------------------------------------------------------------------- #
# 单因子：输入是面板，输出同形状的因子值面板
# --------------------------------------------------------------------------- #
def momentum(close: pd.DataFrame, window: int) -> pd.DataFrame:
    """区间收益率动量：(P_t / P_{t-window}) - 1。"""
    return close / close.shift(window) - 1.0


def volatility(close: pd.DataFrame, window: int) -> pd.DataFrame:
    """日收益率标准差（年化），低波动因子取负号后在合成时使用。"""
    ret = close.pct_change(fill_method=None)
    return ret.rolling(window, min_periods=max(20, window // 2)).std() * np.sqrt(252)


def reversal(close: pd.DataFrame, window: int = 5) -> pd.DataFrame:
    """短期反转因子：取过去 window 日收益的负值（跌得多的后续更可能反弹）。"""
    return -(close / close.shift(window) - 1.0)


def low_turnover(turn: pd.DataFrame, window: int = 20) -> pd.DataFrame:
    """低换手因子：过去 window 日平均换手率取负（换手越低得分越高）。"""
    return -turn.rolling(window, min_periods=max(5, window // 2)).mean()


def earnings_yield(pe_ttm: pd.DataFrame) -> pd.DataFrame:
    """盈利收益率 EP = 1 / PE_TTM；PE<=0（亏损）视为无效。"""
    pe = pe_ttm.where(pe_ttm > 0)
    return 1.0 / pe


def book_to_price(pb_mrq: pd.DataFrame) -> pd.DataFrame:
    """账面市值比 BP = 1 / PB；PB<=0 视为无效。"""
    pb = pb_mrq.where(pb_mrq > 0)
    return 1.0 / pb


# --------------------------------------------------------------------------- #
# 横截面预处理
# --------------------------------------------------------------------------- #
def winsorize_cs(row: pd.Series, q: float = 0.01) -> pd.Series:
    """按分位数缩尾，抑制极端值对 z-score 的拉扯。"""
    s = row.dropna()
    if len(s) < 20:
        return row
    lo, hi = s.quantile(q), s.quantile(1 - q)
    return row.clip(lower=lo, upper=hi)


def zscore_cs(row: pd.Series) -> pd.Series:
    """横截面标准化。"""
    s = row.dropna()
    if len(s) < 20:
        return row * np.nan
    mu, sd = s.mean(), s.std(ddof=0)
    if not sd or np.isnan(sd):
        return row * np.nan
    return (row - mu) / sd


def preprocess(row: pd.Series, winsor: float = 0.01) -> pd.Series:
    return zscore_cs(winsorize_cs(row, winsor))


# --------------------------------------------------------------------------- #
# 因子面板（一次性算好，回测循环里按行取用）
# --------------------------------------------------------------------------- #
def build_factor_panels(market: Market, cfg: FactorCfg) -> dict[str, pd.DataFrame]:
    close = market.close
    return {
        "mom_short": momentum(close, cfg.mom_short),
        "mom_long": momentum(close, cfg.mom_long),
        "low_vol": -volatility(close, cfg.vol_window),      # 负号：波动越低得分越高
        "value": earnings_yield(market.pe_ttm),
        "bp": book_to_price(market.pb_mrq),
        "reversal": reversal(close, cfg.reversal_window),
        "turnover": low_turnover(market.turn, cfg.turnover_window),
    }


def composite_score(
    panels: dict[str, pd.DataFrame],
    i: int,
    cfg: FactorCfg,
    eligible: pd.Series,
) -> pd.Series:
    """在第 i 个交易日构造综合因子得分（越大越好）。

    合成方式：各因子先横截面标准化，再按配置权重线性加权。
    权重为 0 的因子不参与计算，避免用 fillna(0) 稀释得分。
    """
    components: list[tuple[str, float, pd.Series]] = []
    if cfg.momentum != 0:
        mom = 0.5 * preprocess(panels["mom_short"].iloc[i], cfg.winsorize) + \
              0.5 * preprocess(panels["mom_long"].iloc[i], cfg.winsorize)
        components.append(("momentum", cfg.momentum, mom))
    if cfg.low_vol != 0:
        components.append((
            "low_vol",
            cfg.low_vol,
            preprocess(panels["low_vol"].iloc[i], cfg.winsorize),
        ))
    if cfg.value != 0:
        components.append((
            "value",
            cfg.value,
            preprocess(panels["value"].iloc[i], cfg.winsorize),
        ))
    if cfg.reversal != 0:
        components.append((
            "reversal",
            cfg.reversal,
            preprocess(panels["reversal"].iloc[i], cfg.winsorize),
        ))
    if cfg.turnover != 0:
        components.append((
            "turnover",
            cfg.turnover,
            preprocess(panels["turnover"].iloc[i], cfg.winsorize),
        ))

    # 只要求“实际启用”的因子齐全，避免权重为 0 的因子仍影响股票池。
    valid = eligible.copy()
    for _, _, values in components:
        valid &= values.notna()

    if not components:
        return pd.Series(0.0, index=eligible.index).where(valid)

    if not cfg.orthogonalize:
        score = sum(weight * values.fillna(0.0) for _, weight, values in components)
        return score.where(valid)

    # 按固定顺序做横截面残差化，消除后续因子可由前序因子解释的部分。
    score = pd.Series(0.0, index=eligible.index)
    basis: list[pd.Series] = []
    for _, weight, values in components:
        current = values.where(valid).dropna()
        if basis:
            design = pd.concat(basis, axis=1).reindex(current.index)
            x = design.to_numpy(dtype=float)
            y = current.to_numpy(dtype=float)
            beta, *_ = np.linalg.lstsq(x, y, rcond=None)
            residual = pd.Series(y - x @ beta, index=current.index)
            current = preprocess(residual, cfg.winsorize)
            if current.isna().any():
                current = residual
        basis.append(current)
        score = score.add(weight * current, fill_value=0.0)
    return score.where(valid)
