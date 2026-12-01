"""绘制 analysis_v2 的策略实验和因子诊断图。"""

from __future__ import annotations

import sys
from pathlib import Path

import matplotlib
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

OUT = ROOT / "output" / "analysis_v2"


def plot_strategy_experiments() -> None:
    data = pd.read_csv(OUT / "策略实验" / "样本内策略实验.csv").head(10).iloc[::-1]
    fig, ax = plt.subplots(figsize=(10.5, 5.8))
    colors = ["#2F6B5D" if "基线" in name else "#355C7D" for name in data["配置"]]
    ax.barh(data["配置"], data["样本内夏普"], color=colors, height=0.62)
    ax.axvline(0, color="#7A8790", linewidth=0.8)
    ax.set_xlabel("样本内夏普比率")
    ax.set_title("策略实验：样本内夏普前 10 名", fontsize=13, fontweight="bold")
    ax.grid(axis="x", alpha=0.2)
    fig.tight_layout()
    fig.savefig(OUT / "策略实验对比.png", dpi=180, bbox_inches="tight")
    plt.close(fig)


def plot_factor_ic() -> None:
    raw = pd.read_csv(OUT / "因子诊断" / "原始因子IC检验.csv")
    orth = pd.read_csv(OUT / "因子诊断" / "正交化因子IC检验.csv")
    merged = raw[["因子", "IC_IR"]].rename(columns={"IC_IR": "原始"}).merge(
        orth[["因子", "IC_IR"]].rename(columns={"IC_IR": "正交化"}),
        on="因子",
    )
    fig, ax = plt.subplots(figsize=(8.6, 4.6))
    x = range(len(merged))
    width = 0.36
    ax.bar([i - width / 2 for i in x], merged["原始"], width, label="原始", color="#315B7D")
    ax.bar([i + width / 2 for i in x], merged["正交化"], width, label="正交化", color="#B26B45")
    ax.set_xticks(list(x), merged["因子"])
    ax.axhline(0, color="#7A8790", linewidth=0.8)
    ax.set_ylabel("IC_IR")
    ax.set_title("因子正交化前后稳定性对比", fontsize=13, fontweight="bold")
    ax.legend(frameon=False)
    ax.grid(axis="y", alpha=0.2)
    fig.tight_layout()
    fig.savefig(OUT / "因子正交化对比.png", dpi=180, bbox_inches="tight")
    plt.close(fig)


def plot_finalist_oos() -> None:
    data = pd.DataFrame(
        {
            "方案": ["正式稳健版", "正交反转", "正交反转+波动目标"],
            "样本内年化": [0.03370, 0.06274, 0.03363],
            "样本外年化": [0.01270, -0.02103, -0.00097],
        }
    )
    fig, ax = plt.subplots(figsize=(8.6, 4.5))
    x = range(len(data))
    width = 0.36
    ax.bar([i - width / 2 for i in x], data["样本内年化"] * 100, width,
           label="样本内", color="#315B7D")
    ax.bar([i + width / 2 for i in x], data["样本外年化"] * 100, width,
           label="样本外", color="#B26B45")
    ax.set_xticks(list(x), data["方案"])
    ax.axhline(0, color="#7A8790", linewidth=0.8)
    ax.set_ylabel("年化收益率（%）")
    ax.set_title("实验方案样本外失效对照", fontsize=13, fontweight="bold")
    ax.legend(frameon=False)
    ax.grid(axis="y", alpha=0.2)
    fig.tight_layout()
    fig.savefig(OUT / "样本外失效对照.png", dpi=180, bbox_inches="tight")
    plt.close(fig)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    plot_strategy_experiments()
    plot_factor_ic()
    plot_finalist_oos()
    print("研究图表已生成")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
