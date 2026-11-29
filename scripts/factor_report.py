"""因子有效性报告：Rank IC、IC_IR、分组收益，并输出图表（成员 1 的“策略设计”证据）。

    python scripts/factor_report.py

只统计样本内区间（2018-01 ~ 2022-12），确保“用哪段数据选因子”与“用哪段数据评策略”一致。
"""

from __future__ import annotations

import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from qtrade.config import Config                                    # noqa: E402
from qtrade.data.loader import load_market                          # noqa: E402
from qtrade.analytics.factor_test import ic_table, quantile_returns  # noqa: E402

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["figure.dpi"] = 130


def main() -> int:
    cfg = Config.load(ROOT / "configs" / "final.json")
    print("加载行情 ...")
    market = load_market(ROOT / cfg.data_dir, benchmarks=[cfg.timing.benchmark])

    print(f"计算 Rank IC（样本内 {cfg.backtest.in_sample[0]} ~ {cfg.backtest.in_sample[1]}）...")
    ic = ic_table(market, cfg)
    out_dir = ROOT / "output"
    out_dir.mkdir(parents=True, exist_ok=True)
    ic.to_csv(out_dir / "factor_ic.csv", index=False, encoding="utf-8-sig")
    print(ic.to_string(index=False))

    # 只保留经济含义清晰的因子名，便于出图
    keep = ic[~ic["factor"].isin(["reversal", "turnover", "value", "earnings_yield", "bp"])]
    fig, ax = plt.subplots(figsize=(8.6, 4.0))
    colors = ["#C0392B" if v > 0 else "#1E8449" for v in keep["ic_mean"]]
    ax.barh(keep["factor"], keep["ic_mean"], color=colors)
    ax.axvline(0, color="#7F8C8D", lw=0.8)
    # 左右各留出标签空间，避免数值标注压到 Y 轴刻度文字上
    ax.set_xlim(keep["ic_mean"].min() - 0.05, keep["ic_mean"].max() + 0.05)
    ax.set_xlabel("Rank IC 均值（20 日持有期）")
    ax.set_title("因子有效性：样本内 Rank IC", fontsize=12, fontweight="bold")
    for y, (v, t) in enumerate(zip(keep["ic_mean"], keep["t_stat"])):
        ax.text(v + (0.002 if v > 0 else -0.002), y, f"{v:.3f} (t={t:.1f})",
                va="center", ha="left" if v > 0 else "right", fontsize=8)
    ax.grid(axis="x", alpha=0.25, ls=":")
    fig.tight_layout()
    fig.savefig(out_dir / "factor_ic.png", bbox_inches="tight")
    plt.close(fig)

    # 分组收益：两个入池因子的单调性检验
    from qtrade.analytics.factor_test import build_all_panels
    panels = build_all_panels(market, cfg)
    rows = []
    for name in ("low_turnover", "low_vol"):
        q = quantile_returns(market, cfg, panels[name], name)
        rows.append(q)
        print(f"\n{name} 分组平均 20 日收益：")
        print(q[["group", "mean_fwd_return"]].assign(
            mean_fwd_return=lambda d: (d["mean_fwd_return"] * 100).round(2)).to_string(index=False))
    pd.concat(rows).to_csv(out_dir / "factor_quantiles.csv", index=False, encoding="utf-8-sig")
    print(f"\n已输出 {out_dir/'factor_ic.csv'} / {out_dir/'factor_ic.png'} / {out_dir/'factor_quantiles.csv'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
