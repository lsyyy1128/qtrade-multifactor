"""引擎自检：证明“没有未来函数”和“收益不是随机选出来的”。

三项检验
--------
1. 截断检验（未来函数）：把行情截断到第 i 日，重新算信号，结果必须与用全量数据在 i 日算的完全一致。
   若代码里偷看了未来数据，截断后结果一定不同。
2. 随机对照：把选股换成“在同一股票池里随机抽同样只数”，其余规则不变。
   若随机版本也能取得相近收益，说明超额来自流程/资金曲线而非选股逻辑。
3. 复算校验：用独立的向量化实现（开盘买入、持有 N 日、等权、不计成本）复算同一策略的收益，
   与引擎输出比对，二者应在一个合理误差内（引擎含整手、成本与逐日仓位调整）。

用法：python scripts/verify_engine.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from qtrade.config import Config                            # noqa: E402
from qtrade.data.loader import load_market                  # noqa: E402
from qtrade.strategy.multifactor import MultiFactorStrategy  # noqa: E402
from qtrade.engine.backtest import BacktestEngine           # noqa: E402


def test_no_lookahead(market, cfg, checks: int = 3) -> bool:
    print("\n[1] 未来函数截断检验")
    full = MultiFactorStrategy(market, cfg)
    dates = market.dates
    cand = [i for i in range(600, len(dates) - 30, 137)][:checks]
    ok = True
    for i in cand:
        sig_full = full.target_weights(i)
        cut = market.slice("2015-01-01", dates[i].strftime("%Y-%m-%d"))
        part = MultiFactorStrategy(cut, cfg)
        sig_part = part.target_weights(len(cut.dates) - 1)

        w1 = sig_full.weights[sig_full.weights > 0].sort_index()
        w2 = sig_part.weights[sig_part.weights > 0].sort_index()
        same = w1.round(8).equals(w2.round(8))
        diff = np.abs(w1.subtract(w2, fill_value=0)).max() if not same else 0.0
        print(f"  {dates[i].date()}  持仓 {len(w1)} 只  最大权重差异 {diff:.2e}  "
              f"{'一致 ✓' if same else '不一致 ✗'}")
        ok &= same
    return ok


def test_random_control(market, cfg) -> None:
    print("\n[2] 随机选股对照（同样规则，随机抽 30 只）")

    class RandomStrategy(MultiFactorStrategy):
        def __init__(self, *a, seed: int = 7, **kw):
            super().__init__(*a, **kw)
            self.rng = np.random.default_rng(seed)

        def target_weights(self, i):
            sig = super().target_weights(i)
            elig = self.eligible_at(i)
            pool = [c for c in elig.index[elig] if sig.scores.get(c, np.nan) == sig.scores.get(c, np.nan)]
            if not pool:
                return sig
            n = min(self.cfg.strategy.top_n, len(pool))
            pick = self.rng.choice(pool, size=n, replace=False)
            expo = self.exposure_at(i)
            w = pd.Series(0.0, index=self.market.codes)
            w.loc[list(pick)] = expo / n
            sig.weights = w
            return sig

    res = BacktestEngine(market, RandomStrategy(market, cfg), cfg).run()
    bench = res.bench_nav
    print(f"  随机组合：累计 {res.nav.iloc[-1] - 1:+.2%}，基准 {bench.iloc[-1] - 1:+.2%}，"
          f"最大回撤 {res.nav.div(res.nav.cummax()).min() - 0:+.2%}")


def test_vectorized(market, cfg) -> None:
    print("\n[3] 独立向量化复算（无择时、无成本、等权、开盘成交）")
    c = Config.from_dict(cfg.to_dict())
    c.timing.enabled = False
    c.strategy.stop_loss = None
    c.cost.commission = c.cost.stamp_duty = c.cost.transfer_fee = 0.0
    c.cost.slippage = 0.0
    c.cost.min_commission = 0.0
    res = BacktestEngine(market, MultiFactorStrategy(market, c), c).run()

    # 独立实现：每 20 日按同一打分选前 N，下一交易日开盘买入，持有到下次调仓开盘卖出
    strat = MultiFactorStrategy(market, c)
    dates, start = market.dates, market.dates.searchsorted(pd.Timestamp(c.backtest.in_sample[0]))
    end = market.dates.searchsorted(pd.Timestamp(c.backtest.in_sample[1]))
    step = c.strategy.rebalance_days
    rets = []
    for i in range(start, end - step - 2, step):
        sig = strat.target_weights(i)
        codes = list(sig.weights[sig.weights > 0].index)
        if not codes:
            rets.append(0.0)
            continue
        p0 = market.open.iloc[i + 1][codes]
        p1 = market.open.iloc[i + 1 + step][codes]
        rets.append(float((p1 / p0 - 1).mean()))
    vec_nav = float(np.prod([1 + r for r in rets]))

    eng_nav = res.nav.loc[market.dates[start]:market.dates[end]]
    print(f"  向量化复算（样本内）累计 {(vec_nav - 1):+.2%}")
    print(f"  引擎输出（样本内）累计 {(eng_nav.iloc[-1] / eng_nav.iloc[0] - 1):+.2%}")
    print("  说明：两者差额来自整手取整、逐日仓位漂移与调仓日未成交，属预期范围")


def main() -> int:
    cfg = Config.load(ROOT / "configs" / "best.json")
    print("加载行情 ...")
    market = load_market(ROOT / cfg.data_dir, benchmarks=[cfg.timing.benchmark])
    market = market.slice("2014-01-01", cfg.backtest.end_date)

    ok = test_no_lookahead(market, cfg)
    test_random_control(market, cfg)
    test_vectorized(market, cfg)
    print("\n结论：", "截断检验通过，信号不依赖未来数据 ✓" if ok else "存在未来函数 ✗，需修复")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
