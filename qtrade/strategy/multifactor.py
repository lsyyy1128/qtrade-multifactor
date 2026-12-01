"""策略/信号层：多因子选股 + 指数趋势择时 + 个股止损（成员 1 主责）。

信号时序（严格无未来函数）
--------------------------
    第 t 日收盘后：用 t 日及以前的全部数据算因子、算目标权重
    第 t+1 日开盘：按目标权重下单成交

因此任何一次调仓的决策信息集都不包含成交日当天的价格。
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from ..config import Config
from ..data.loader import Market
from ..factors.library import build_factor_panels, composite_score


@dataclass
class Signal:
    """一次调仓的决策结果。"""

    date: pd.Timestamp
    weights: pd.Series          # 目标权重（已按 exposure 缩放，合计 = exposure）
    exposure: float             # 择时给出的股票仓位
    scores: pd.Series           # 综合因子得分（便于事后解释“为什么买它”）


class MultiFactorStrategy:
    def __init__(self, market: Market, cfg: Config):
        self.market = market
        self.cfg = cfg
        self.panels = build_factor_panels(market, cfg.factor)
        self._eligible_cache: dict[int, pd.Series] = {}
        self._holdings: list[str] = []          # 当前持仓（引擎在每个调仓日前注入）

        # 基准择时序列：均线与均线斜率（均线只用到当日及以前）
        bench_code = cfg.timing.benchmark
        if bench_code in market.benchmark.columns:
            self.bench = market.benchmark[bench_code].copy()
        else:
            self.bench = market.benchmark.iloc[:, 0].copy()
        ma_win = cfg.timing.ma_window
        self.ma = self.bench.rolling(ma_win, min_periods=ma_win).mean()
        self.ma_slope = self.ma - self.ma.shift(cfg.timing.ma_slope_lag)
        gap = self.bench / self.ma - 1.0
        slope = self.ma / self.ma.shift(cfg.timing.ma_slope_lag) - 1.0
        lookback = max(60, ma_win)
        gap_z = (gap - gap.rolling(lookback, min_periods=60).mean()) / \
                gap.rolling(lookback, min_periods=60).std(ddof=0)
        slope_z = (slope - slope.rolling(lookback, min_periods=60).mean()) / \
                  slope.rolling(lookback, min_periods=60).std(ddof=0)
        self.trend_score = 0.5 * np.tanh(gap_z) + 0.5 * np.tanh(slope_z)
        self.realized_vol = self.bench.pct_change(fill_method=None).rolling(
            cfg.timing.vol_window,
            min_periods=max(5, cfg.timing.vol_window // 2),
        ).std() * np.sqrt(252)

    # ------------------------------------------------------------------ #
    # 1. 可交易股票池
    # ------------------------------------------------------------------ #
    def eligible_at(self, i: int) -> pd.Series:
        """第 i 日的可投资域。

        动态股票池：按过去 N 日平均成交额在全市场排名取前 pool_size 名，
        再叠加“价格有效 / 当日非停牌 / 上市满 min_history_days / 日均成交额下限”过滤。
        排名只用当日及以前的数据，因此不引入未来信息，也不存在“用当前成分股回溯”的幸存者偏差。
        """
        if i in self._eligible_cache:
            return self._eligible_cache[i]

        m, c = self.market, self.cfg.universe
        price_ok = m.close.iloc[i].notna() & (m.close.iloc[i] > 0)
        status_ok = m.tradestatus.iloc[i].fillna(0) == 1
        st_ok = (m.is_st.iloc[i].fillna(0) == 0) if c.exclude_st else pd.Series(True, index=m.codes)

        # 历史长度：过去 min_history_days 内有效价格数量
        hist_from = max(0, i - c.min_history_days + 1)
        history = m.close.iloc[hist_from:i + 1].notna().sum() >= c.min_history_days * 0.95

        # 流动性：过去 liquidity_window 日平均成交额
        liq_from = max(0, i - c.liquidity_window + 1)
        avg_amount = m.amount.iloc[liq_from:i + 1].mean()
        liquid = avg_amount >= c.min_avg_amount
        liquid = liquid.fillna(False).astype(bool)

        # 动态股票池：流动性排名前 pool_size
        rank = avg_amount.where(liquid).rank(ascending=False, method="first")
        in_pool = rank <= c.pool_size

        eligible = price_ok & status_ok & st_ok & history & liquid & in_pool
        self._eligible_cache[i] = eligible
        return eligible

    # ------------------------------------------------------------------ #
    # 2. 择时：指数收盘价 vs 均线，且均线向上
    # ------------------------------------------------------------------ #
    def exposure_at(self, i: int) -> float:
        t = self.cfg.timing
        if not t.enabled:
            return t.exposure_on
        if t.mode == "continuous":
            score = self.trend_score.iloc[i]
            if pd.isna(score):
                return t.min_exposure
            exposure = t.neutral_exposure + t.trend_tilt * float(score)
            if t.vol_target is not None:
                realized = self.realized_vol.iloc[i]
                if pd.notna(realized) and realized > 0:
                    exposure *= min(1.0, t.vol_target / float(realized))
            return float(np.clip(exposure, t.min_exposure, t.max_exposure))
        if t.mode != "binary":
            raise ValueError(f"未知择时模式: {t.mode}")
        px, ma = self.bench.iloc[i], self.ma.iloc[i]
        if pd.isna(px) or pd.isna(ma):
            return 0.0
        up = px > ma
        if t.require_ma_up:
            up = up and (self.ma_slope.iloc[i] > 0)
        return t.exposure_on if up else t.exposure_off

    # ------------------------------------------------------------------ #
    # 3. 目标权重
    # ------------------------------------------------------------------ #
    def set_holdings(self, codes: list[str]) -> None:
        """引擎在每次调仓前把当前持仓注入，用于“缓冲带”换手控制。"""
        self._holdings = list(codes)

    def target_weights(self, i: int) -> Signal:
        eligible = self.eligible_at(i)
        scores = composite_score(self.panels, i, self.cfg.factor, eligible)

        top_n = self.cfg.strategy.top_n
        ranked = scores.dropna().sort_values(ascending=False)

        # 缓冲带：已在持仓中且排名仍在 top_n * buffer 之内的股票不卖出，
        # 空出的名额再按排名补足 —— 避免排名边缘的股票来回换手（降低交易成本）。
        buffer = max(1.0, float(getattr(self.cfg.strategy, "hold_buffer", 1.0)))
        keep = [c for c in self._holdings if c in ranked.index[: int(top_n * buffer)]]
        keep = keep[:top_n]
        fill = [c for c in ranked.index if c not in keep][: top_n - len(keep)]
        picked = pd.Series(
            {**{c: ranked[c] for c in keep}, **{c: ranked[c] for c in fill}}
        ).sort_values(ascending=False)
        exposure = self.exposure_at(i)

        weights = pd.Series(0.0, index=self.market.codes)
        if len(picked) and exposure > 0:
            # 等权，再做单票上限约束后按比例回填
            raw = pd.Series(exposure / len(picked), index=picked.index)
            cap = self.cfg.universe.max_weight
            if raw.max() > cap:
                raw = raw.clip(upper=cap)
                raw = raw / raw.sum() * exposure
            weights.loc[raw.index] = raw.values

        return Signal(
            date=self.market.dates[i],
            weights=weights,
            exposure=exposure,
            scores=scores,
        )

    # ------------------------------------------------------------------ #
    # 4. 个股止损（每日检查，返回需要清仓的代码）
    # ------------------------------------------------------------------ #
    def stop_hits(self, i: int, cost_basis: dict[str, float]) -> list[str]:
        sl = self.cfg.strategy.stop_loss
        if sl is None or not cost_basis:
            return []
        close_row = self.market.close.iloc[i]
        hits = []
        for code, cost in cost_basis.items():
            px = close_row.get(code, np.nan)
            if pd.notna(px) and px / cost - 1.0 <= sl:
                hits.append(code)
        return hits
