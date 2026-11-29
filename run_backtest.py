#!/usr/bin/env python
"""一条命令跑完整回测。

    python run_backtest.py                          # 用 configs/base.json
    python run_backtest.py --grid                   # 先样本内寻优再回测
    python run_backtest.py --config configs/best.json --out output/final
"""

import sys

from qtrade.cli import main

if __name__ == "__main__":
    sys.exit(main())
