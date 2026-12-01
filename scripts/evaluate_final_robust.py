"""评估最终稳健版，生成压力测试、Bootstrap 和收益归因证据。"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from qtrade.config import Config
from qtrade.data.loader import load_market
from scripts.analysis_v2 import evaluate_finalist


def main() -> int:
    cfg = Config.load(ROOT / "configs" / "final.json")
    market = load_market(ROOT / cfg.data_dir, benchmarks=[cfg.timing.benchmark])
    market = market.slice("2014-01-01", cfg.backtest.end_date)
    evaluate_finalist(cfg, market, out_name="最终稳健版")
    print("最终稳健版评估已写入 output/analysis_v2/最终稳健版")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
