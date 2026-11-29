"""绘图（成员 2 主责）：归一化净值对比、回撤、分年度收益、超额收益。

图中必须体现的三件事：
  1) 策略与基准都从 1.0 起算；
  2) 标注关键买卖点（择时开/关仓的时点、最大回撤区间）；
  3) 样本内 / 样本外分段说明。
"""

from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from .metrics import drawdown, yearly_returns

# 中文字体（Windows 自带）
plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["figure.dpi"] = 130

C_STRAT, C_BENCH = "#C0392B", "#34495E"      # 红=策略（A 股涨色习惯），深灰=基准
C_FILL = "#F2F4F7"


def _switch_points(rebalance_log, up: bool = True) -> list[pd.Timestamp]:
    """择时目标仓位 0 → 有仓（买点）/ 有仓 → 0（卖点）的日期（取调仓决策日）。"""
    if rebalance_log is None or rebalance_log.empty or "target_exposure" not in rebalance_log:
        return []
    log = rebalance_log.dropna(subset=["target_exposure"]).copy()
    state = pd.to_numeric(log["target_exposure"], errors="coerce").fillna(0) > 0.05
    prev = state.shift(1).fillna(False)
    hits = (state & ~prev) if up else (~state & prev)
    dates = pd.to_datetime(log.loc[hits, "decision_date"]).tolist()
    # 合并相邻 5 个交易日内的重复信号，避免来回抖动把图刷满
    out: list[pd.Timestamp] = []
    for d in dates:
        if not out or (d - out[-1]).days > 10:
            out.append(d)
    return out


def plot_nav(result, cfg, out_dir: str | Path) -> Path:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    nav, bench = result.nav, result.bench_nav
    fig, ax = plt.subplots(figsize=(11, 5.6))

    ax.plot(nav.index, nav.values, color=C_STRAT, lw=1.8, label="策略净值（多因子+择时）")
    ax.plot(bench.index, bench.values, color=C_BENCH, lw=1.4, ls="--", label="基准：沪深300")
    ax.axhline(1.0, color="#95A5A6", lw=0.8)

    # 样本内 / 样本外分界
    is_end = pd.Timestamp(cfg.backtest.in_sample[1])
    ax.axvspan(nav.index[0], min(is_end, nav.index[-1]), color="#EAF2FA", alpha=0.55, zorder=0)
    ax.axvspan(max(is_end, nav.index[0]), nav.index[-1], color="#FDF3E7", alpha=0.55, zorder=0)
    ax.text(nav.index[len(nav) // 6], nav.max() * 1.02, "样本内 (IS)", fontsize=9, color="#2C6E9B")
    ax.text(is_end + (nav.index[-1] - is_end) / 6, nav.max() * 1.02, "样本外 (OOS)",
            fontsize=9, color="#B9770E")

    # 关键买卖点：择时开/关仓
    buys = _switch_points(result.rebalance_log, up=True)
    sells = _switch_points(result.rebalance_log, up=False)
    if buys:
        ax.scatter(buys, nav.reindex(buys), marker="^", s=42, color="#C0392B",
                   edgecolor="white", zorder=5, label=f"择时买入信号（{len(buys)} 次）")
    if sells:
        ax.scatter(sells, nav.reindex(sells), marker="v", s=42, color="#1E8449",
                   edgecolor="white", zorder=5, label=f"择时卖出信号（{len(sells)} 次）")

    ax.set_title("策略与基准归一化净值对比（起点 = 1.0）", fontsize=13, fontweight="bold")
    ax.set_ylabel("净值")
    ax.legend(loc="upper left", fontsize=8.5, frameon=False)
    ax.grid(alpha=0.25, ls=":")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
    fig.autofmt_xdate()
    fig.tight_layout()
    path = out_dir / "nav_compare.png"
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path


def plot_drawdown(result, out_dir: str | Path) -> Path:
    out_dir = Path(out_dir)
    fig, ax = plt.subplots(figsize=(11, 3.4))
    dd_s = drawdown(result.nav) * 100
    dd_b = drawdown(result.bench_nav) * 100
    ax.fill_between(dd_s.index, dd_s.values, 0, color=C_STRAT, alpha=0.35, label="策略回撤")
    ax.plot(dd_b.index, dd_b.values, color=C_BENCH, lw=1.0, ls="--", label="基准回撤")
    ax.set_title("回撤对比（%）", fontsize=12, fontweight="bold")
    ax.set_ylabel("%")
    ax.legend(loc="lower left", fontsize=8.5, frameon=False)
    ax.grid(alpha=0.25, ls=":")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
    fig.autofmt_xdate()
    fig.tight_layout()
    path = out_dir / "drawdown.png"
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path


def plot_annual(result, out_dir: str | Path, trading_days: int = 252) -> Path:
    out_dir = Path(out_dir)
    df = yearly_returns(result.nav, result.bench_nav)
    fig, ax = plt.subplots(figsize=(9.6, 3.8))
    x = np.arange(len(df))
    w = 0.36
    ax.bar(x - w / 2, df["strategy"] * 100, w, color=C_STRAT, label="策略")
    ax.bar(x + w / 2, df["benchmark"] * 100, w, color=C_BENCH, label="沪深300")
    ax.axhline(0, color="#7F8C8D", lw=0.8)
    ax.set_xticks(x)
    ax.set_xticklabels([str(y) for y in df["year"]], fontsize=9)
    ax.set_ylabel("年度收益率（%）")
    ax.set_title("分年度收益对比", fontsize=12, fontweight="bold")
    ax.legend(frameon=False, fontsize=9)
    ax.grid(axis="y", alpha=0.25, ls=":")
    fig.tight_layout()
    path = out_dir / "annual_returns.png"
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path


def plot_excess(result, out_dir: str | Path) -> Path:
    out_dir = Path(out_dir)
    excess = (result.nav / result.nav.iloc[0]) / (result.bench_nav / result.bench_nav.iloc[0])
    fig, ax = plt.subplots(figsize=(11, 3.2))
    ax.plot(excess.index, excess.values, color="#8E44AD", lw=1.5)
    ax.axhline(1.0, color="#95A5A6", lw=0.8)
    ax.set_title("相对基准的超额净值（>1 表示跑赢）", fontsize=12, fontweight="bold")
    ax.grid(alpha=0.25, ls=":")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
    fig.autofmt_xdate()
    fig.tight_layout()
    path = out_dir / "excess_return.png"
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path


def plot_all(result, cfg, out_dir: str | Path) -> dict[str, Path]:
    return {
        "nav": plot_nav(result, cfg, out_dir),
        "drawdown": plot_drawdown(result, out_dir),
        "annual": plot_annual(result, out_dir),
        "excess": plot_excess(result, out_dir),
    }
