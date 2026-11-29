"""回测引擎：单账户、多标的、日频逐日推进（成员 1 主责）。

时间轴约定（防止未来函数的关键）
-------------------------------
    T 日收盘  →  生成信号（只用 T 日及以前的收盘数据）
    T+1 日开盘→  按信号成交（停牌 / 涨跌停不可成交）
    T+1 日收盘→  按收盘价对持仓重新估值，记录净值

成本：佣金（含最低 5 元）+ 印花税（卖出）+ 过户费 + 滑点，逐笔计入交易记录。
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from ..config import Config
from ..data.loader import Market
from ..strategy.multifactor import MultiFactorStrategy
from .broker import Broker


@dataclass
class BacktestResult:
    nav: pd.Series                      # 策略净值（起点 1.0）
    bench_nav: pd.Series                # 基准净值（起点 1.0）
    trades: pd.DataFrame                # 逐笔交易记录
    exposure: pd.Series                 # 每日实际股票仓位
    positions: pd.Series                # 每日持仓只数
    rebalance_log: pd.DataFrame         # 每次调仓的决策快照
    config: Config
    benchmark_name: str                 # 基准代码
    initial_capital: float


@dataclass
class _Position:
    shares: int = 0
    cost: float = 0.0                   # 每股成本（含买入价，不含费用）


class BacktestEngine:
    def __init__(self, market: Market, strategy: MultiFactorStrategy, cfg: Config):
        self.m = market
        self.s = strategy
        self.cfg = cfg
        self.broker = Broker(cfg.cost)

    # ------------------------------------------------------------------ #
    def run(self) -> BacktestResult:
        m, cfg = self.m, self.cfg
        dates = m.dates

        start_i = int(dates.searchsorted(pd.Timestamp(cfg.backtest.start_date)))
        end_i = int(dates.searchsorted(pd.Timestamp(cfg.backtest.end_date), side="right")) - 1
        # 保证因子窗口有足够历史（不提前用不足窗口的信号）
        warm = max(cfg.factor.mom_long, cfg.factor.vol_window, cfg.timing.ma_window + 10)
        start_i = max(start_i, warm)
        if end_i - start_i < 60:
            raise RuntimeError("回测区间过短，请检查 start_date / end_date 与数据覆盖范围")

        cash = cfg.backtest.initial_capital
        pos: dict[str, _Position] = {}
        last_price: dict[str, float] = {}
        pending_w: pd.Series | None = None
        pending_stops: list[str] = []
        pending_turnover = np.nan
        cur_target_w = pd.Series(0.0, index=m.codes)

        nav_rec, exp_rec, pos_rec = {}, {}, {}
        self._trades = []
        rebal_rows: list[dict] = []
        rebal_index: dict[pd.Timestamp, int] = {}      # 决策日 → 行号，执行后回填成交笔数
        bench_close = self.s.bench
        bench_base = float(bench_close.iloc[start_i])

        for i in range(start_i, end_i + 1):
            date = dates[i]
            open_px = m.open.iloc[i]
            pct = m.pct_chg.iloc[i]
            status = m.tradestatus.iloc[i]

            # ---------- 1) 开盘：执行上一交易日收盘后生成的指令 ----------
            if pending_w is not None or pending_stops:
                cash, pos, executed = self._execute_open(
                    i, open_px, pct, status, cash, pos, last_price,
                    pending_w, pending_stops,
                )
                if pending_w is not None:
                    row_i = rebal_index.get(dates[i - 1])
                    if row_i is not None:
                        rebal_rows[row_i]["trades"] = executed
                    cur_target_w = pending_w
                pending_w, pending_stops = None, []
                pending_turnover = np.nan

            # ---------- 1.5) 闲置资金计息（货币基金/国债逆回购，按日单利） ----------
            if cash > 0:
                cash *= 1.0 + cfg.backtest.cash_rate / cfg.backtest.trading_days

            # ---------- 2) 收盘：估值 ----------
            close_px = m.close.iloc[i]
            for code in pos:
                px = close_px.get(code, np.nan)
                if pd.notna(px) and px > 0:
                    last_price[code] = float(px)
            stock_value = sum(p.shares * last_price.get(c, p.cost) for c, p in pos.items())
            total = cash + stock_value
            nav_rec[date] = total / cfg.backtest.initial_capital
            exp_rec[date] = stock_value / total if total > 0 else 0.0
            pos_rec[date] = sum(1 for p in pos.values() if p.shares > 0)

            # ---------- 3) 收盘后：产生下一交易日的指令 ----------
            if i >= end_i:
                break

            # 3a. 个股止损：触发者次日开盘清仓
            cost_basis = {c: p.cost for c, p in pos.items() if p.shares > 0}
            pending_stops = self.s.stop_hits(i, cost_basis)

            # 3b. 定期调仓（每 rebalance_days 个交易日一次）
            if (i - start_i) % cfg.strategy.rebalance_days == 0:
                self.s.set_holdings([c for c, p in pos.items() if p.shares > 0])
                sig = self.s.target_weights(i)
                pending_w = sig.weights
                # 预估换手：|Δw| 之半
                if cur_target_w.abs().sum() > 0:
                    pending_turnover = float(
                        (sig.weights - cur_target_w).abs().sum() / 2.0
                    )
                else:
                    pending_turnover = float(sig.weights.abs().sum())
                rebal_index[date] = len(rebal_rows)
                rebal_rows.append({
                    "decision_date": date,
                    "execute_date": dates[i + 1],
                    "target_exposure": float(sig.weights.sum()),
                    "n_target": int((sig.weights > 0).sum()),
                    "turnover": pending_turnover,
                    "trades": 0,
                    "top": ", ".join(
                        f"{c}({v:.1%})" for c, v in sig.weights[sig.weights > 0]
                        .sort_values(ascending=False).head(5).items()
                    ),
                })

        idx = pd.DatetimeIndex(sorted(nav_rec))
        nav = pd.Series([nav_rec[d] for d in idx], index=idx)
        # 起点严格归一化为 1.0：首个交易日建仓后按收盘估值会产生极小偏离，
        # 统一除以首日净值，保证策略与基准同一起点（作业硬性要求）。
        if len(nav) and nav.iloc[0] > 0:
            nav = nav / nav.iloc[0]
        bench_nav = (bench_close.reindex(idx) / bench_base).rename("bench")
        trades_df = pd.DataFrame(self._trades)
        rebal_df = pd.DataFrame(rebal_rows)
        if not trades_df.empty:
            trades_df["date"] = pd.to_datetime(trades_df["date"])

        return BacktestResult(
            nav=nav,
            bench_nav=bench_nav,
            trades=trades_df,
            exposure=pd.Series([exp_rec[d] for d in idx], index=idx),
            positions=pd.Series([pos_rec[d] for d in idx], index=idx),
            rebalance_log=rebal_df,
            config=cfg,
            benchmark_name=cfg.timing.benchmark if cfg.timing.enabled else cfg.benchmarks[0],
            initial_capital=cfg.backtest.initial_capital,
        )

    # ------------------------------------------------------------------ #
    def _execute_open(self, i, open_px, pct, status, cash, pos, last_price,
                      target_w: pd.Series | None, stops: list[str]):
        """在开盘价上完成一次调仓 / 止损。返回 (cash, pos, 成交笔数)。"""
        b = self.broker
        lot = b.c.lot_size
        date = self.m.dates[i]

        def tradable(code: str) -> bool:
            px = open_px.get(code, np.nan)
            st = status.get(code, 0)
            return bool(pd.notna(px) and px > 0 and st == 1)

        def can_buy(code: str) -> bool:
            p = pct.get(code, np.nan)
            return tradable(code) and not (pd.notna(p) and p >= 9.5)   # 涨停无法买入

        def can_sell(code: str) -> bool:
            p = pct.get(code, np.nan)
            return tradable(code) and not (pd.notna(p) and p <= -9.5)  # 跌停无法卖出

        # 以开盘价估算账户总权益，作为目标市值的基数
        equity = cash + sum(
            p.shares * (open_px.get(c, np.nan) if pd.notna(open_px.get(c, np.nan))
                        else last_price.get(c, p.cost))
            for c, p in pos.items()
        )

        # 目标股数（不可成交的标的也记录目标，避免把它们误判成“该卖出”）
        targets: dict[str, int] = {}
        if target_w is not None:
            for code, w in target_w.items():
                if w <= 0:
                    continue
                px = open_px.get(code, np.nan)
                if pd.isna(px) or px <= 0:
                    px = last_price.get(code, np.nan)
                if pd.isna(px) or px <= 0:
                    continue
                targets[code] = b.lot(w * equity / px)

        force_exit = set(stops or [])
        n_filled = 0

        # ---------- 卖出（先卖后买，保证资金可用） ----------
        for code in list(pos.keys()):
            p = pos[code]
            if p.shares <= 0:
                continue
            tgt = 0 if code in force_exit else targets.get(code, 0)
            if p.shares <= tgt:
                continue
            if not can_sell(code):
                continue
            qty = p.shares - tgt
            px = b.sell_price(float(open_px[code]))
            amount = qty * px
            fee = b.sell_fee(amount)
            cash += amount - fee
            realized = (px - p.cost) * qty - fee
            p.shares -= qty
            if p.shares <= 0:
                del pos[code]
            n_filled += 1
            self._log_trade(date, code, "sell", qty, px, amount, fee,
                            "stop_loss" if code in force_exit else "rebalance", realized)

        # ---------- 买入（按目标权重从大到小） ----------
        order = sorted(targets.items(), key=lambda kv: -kv[1])
        for code, tgt in order:
            if code in force_exit or not can_buy(code):
                continue
            cur = pos[code].shares if code in pos else 0
            delta = tgt - cur
            if delta < lot:
                continue
            px = b.buy_price(float(open_px[code]))
            # 现金约束：最多能买多少手
            affordable = b.lot(cash / (px * (1.0 + b.c.commission + b.c.transfer_fee)))
            delta = min(delta, affordable)
            if delta < lot:
                continue
            amount = delta * px
            fee = b.buy_fee(amount)
            if amount + fee > cash:                     # 兜底，逐手缩减
                while delta >= lot and amount + fee > cash:
                    delta -= lot
                    amount = delta * px
                    fee = b.buy_fee(amount)
                if delta < lot:
                    continue
            cash -= amount + fee
            if code in pos:
                p = pos[code]
                p.cost = (p.cost * p.shares + px * delta) / (p.shares + delta)
                p.shares += delta
            else:
                pos[code] = _Position(shares=delta, cost=px)
            n_filled += 1
            self._log_trade(date, code, "buy", delta, px, amount, fee, "rebalance", np.nan)

        return cash, pos, n_filled

    # ------------------------------------------------------------------ #
    def _log_trade(self, date, code, side, qty, px, amount, fee, reason, realized):
        self._trades.append({
            "date": date, "code": code, "side": side, "shares": int(qty),
            "price": round(float(px), 4), "amount": round(float(amount), 2),
            "fee": round(float(fee), 2), "reason": reason,
            "realized_pnl": None if pd.isna(realized) else round(float(realized), 2),
        })

    # 用实例级列表承接逐笔记录（在 run() 开头重置）
    _trades: list = []
