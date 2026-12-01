"""评估预先设定的风险约束备选，不进行样本外参数搜索。"""

from __future__ import annotations

import sys
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from qtrade.config import Config
from qtrade.data.loader import load_market
from scripts.analysis_v2 import evaluate_finalist


def main() -> int:
    base = Config.load(ROOT / "configs" / "final.json")
    cfg = Config.from_dict(deepcopy(base.to_dict()))
    cfg.name = "风险约束备选_正交双低反转连续波动目标15"
    cfg.factor.orthogonalize = True
    cfg.factor.low_vol = 0.40
    cfg.factor.turnover = 0.40
    cfg.factor.reversal = 0.20
    cfg.factor.reversal_window = 20
    cfg.timing.mode = "continuous"
    cfg.timing.neutral_exposure = 0.20
    cfg.timing.trend_tilt = 0.80
    cfg.timing.vol_target = 0.15
    market = load_market(ROOT / base.data_dir, benchmarks=[base.timing.benchmark])
    market = market.slice("2014-01-01", base.backtest.end_date)
    evaluate_finalist(cfg, market, out_name="风险约束备选")
    cfg.dump(ROOT / "output" / "analysis_v2" / "风险约束备选" / "配置.json")
    print("风险约束备选已写入 output/analysis_v2/风险约束备选")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
