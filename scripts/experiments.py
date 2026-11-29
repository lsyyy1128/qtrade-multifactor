"""策略与参数的对照实验（只在样本内评估）。

用途：回答“为什么这么设定参数”“换一种写法会怎样”，属于策略设计过程的证据，
所有实验都只输出样本内（2018-01 ~ 2022-12）指标，样本外留到最终版本才看一次。
"""

from __future__ import annotations

import sys
from copy import deepcopy
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from qtrade.config import Config                      # noqa: E402
from qtrade.cli import run_once                        # noqa: E402


def variant(base: Config, name: str, **overrides) -> Config:
    cfg = Config.from_dict(deepcopy(base.to_dict()))
    cfg.name = name
    for path, value in overrides.items():
        section, _, field = path.partition("__")
        if field:
            setattr(getattr(cfg, section), field, value)
        else:
            setattr(cfg, section, value)
    return cfg


EXPERIMENTS: list[tuple[str, dict]] = [
    ("A_最终版本", {}),
    ("B_关闭择时", {"timing__enabled": False}),
    ("C_开启12%止损", {"strategy__stop_loss": -0.12}),
    ("D_40日调仓", {"strategy__rebalance_days": 40}),
    ("E_只留低换手", {"factor__low_vol": 0.0, "factor__turnover": 1.0}),
    ("F_只留低波动", {"factor__turnover": 0.0, "factor__low_vol": 1.0}),
    ("G_加入反转因子", {"factor__reversal": 0.25, "factor__turnover": 0.375, "factor__low_vol": 0.375}),
    ("H_持仓10只", {"strategy__top_n": 10}),
    ("I_持仓20只", {"strategy__top_n": 20}),
    ("J_持仓50只", {"strategy__top_n": 50}),
    ("K_股票池600", {"universe__pool_size": 600}),
    ("L_零成本", {"cost__commission": 0.0, "cost__stamp_duty": 0.0,
                  "cost__transfer_fee": 0.0, "cost__slippage": 0.0}),
]


def main() -> int:
    base = Config.load(ROOT / "configs" / "final.json")
    rows = []
    for name, ov in EXPERIMENTS:
        cfg = variant(base, name, **ov)
        try:
            res, stats = run_once(cfg)
        except Exception as exc:                 # noqa: BLE001
            print(f"{name} 失败: {exc}")
            continue
        i, o = stats["in_sample"], stats["out_sample"]
        rows.append({
            "实验": name,
            "IS累计": i["strategy"]["total_return"],
            "IS年化": i["strategy"]["cagr"],
            "IS回撤": i["strategy"]["max_drawdown"],
            "IS夏普": i["strategy"]["sharpe"],
            "IS超额年化": i["excess_cagr"],
            "平均仓位": float(res.exposure.mean()),
            "调仓次数": int(len(res.rebalance_log)),
            "成交笔数": stats["trades"].get("n_trades", 0),
        })
        r = rows[-1]
        print(f"{name:<12} IS年化 {r['IS年化']:>7.2%}  夏普 {r['IS夏普']:>5.2f}  "
              f"回撤 {r['IS回撤']:>7.2%}  平均仓位 {r['平均仓位']:>5.1%}")

    df = pd.DataFrame(rows)
    out = ROOT / "output" / "experiments_is.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out, index=False, encoding="utf-8-sig")
    print(f"\n已写入 {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
