"""数据质量统计：把《数据说明与数据质量报告》里的每个数字重算一遍。

职责归属：成员 2（数据接入）。报告中的全部统计数字由本脚本生成，
脚本不依赖任何人工录入，输出 `output/data_quality.json` 作为可追溯证据。

统计内容
--------
1. 规模：股票数、交易日数、日期跨度、单元格总数
2. 覆盖率：全样本 / 回测期非空率，逐年覆盖
3. 字段覆盖：open/amount/turn/peTTM/pbMRQ/tradestatus/isST 各自非空率
4. 异常：close <= 0、|pctChg| > 100、pctChg 极值
5. 状态：tradestatus 取值、isST 取值（用于暴露"无逐日 ST 标记"缺陷）
6. 分布：每只股票有效交易日数的分位数

用法：
    python scripts/data_quality.py
    python scripts/data_quality.py --out output/data_quality.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from qtrade.data.loader import load_market          # noqa: E402

BT_START, BT_END = "2018-01-01", "2026-11-28"


def _cov(arr: np.ndarray) -> float:
    """非空率。"""
    return float(np.count_nonzero(~np.isnan(arr)) / arr.size)


def collect(data_dir: Path) -> dict:
    market = load_market(data_dir, benchmarks=["sh.000300", "sh.000905"])

    close = market.close.values
    n_days, n_codes = close.shape
    valid = ~np.isnan(close)
    dates = market.dates
    bt_mask = (dates >= BT_START) & (dates <= BT_END)

    ts = market.tradestatus.values
    st = market.is_st.values
    pc = market.pct_chg.values
    abs_pc = np.abs(pc[~np.isnan(pc)])

    per_code = valid.sum(axis=0)

    by_year = []
    years = np.array(dates.year)
    for y in sorted(set(years.tolist())):
        mk = years == y
        sub = valid[mk]
        by_year.append({
            "year": int(y),
            "trading_days": int(mk.sum()),
            "avg_covered": round(float(sub.sum(axis=1).mean()), 1),
            "cover_ratio": round(float(sub.mean()), 4),
        })

    info = {
        "scale": {
            "n_codes": int(n_codes),
            "n_days": int(n_days),
            "n_cells": int(n_days * n_codes),
            "date_start": str(dates[0].date()),
            "date_end": str(dates[-1].date()),
            "backtest_days": int(bt_mask.sum()),
        },
        "coverage": {
            "overall": round(float(valid.mean()), 4),
            "backtest": round(float(valid[bt_mask].mean()), 4),
            "no_kline_cells": int((~valid).sum()),
        },
        "field_coverage": {
            "open": round(_cov(market.open.values), 4),
            "amount": round(_cov(market.amount.values), 4),
            "turn": round(_cov(market.turn.values), 4),
            "pct_chg": round(_cov(pc), 4),
            "pe_ttm": round(_cov(market.pe_ttm.values), 4),
            "pb_mrq": round(_cov(market.pb_mrq.values), 4),
            "tradestatus": round(_cov(ts), 4),
            "is_st": round(_cov(st), 4),
        },
        "status_flags": {
            "tradestatus_values": [float(v) for v in pd.Series(ts.ravel()).dropna().unique()],
            "tradestatus_zero_cells": int(np.nansum(ts == 0)),
            "is_st_values": [float(v) for v in pd.Series(st.ravel()).dropna().unique()],
            "is_st_nonzero_cells": int(np.nansum(st)),
        },
        "anomalies": {
            "close_nonpositive_cells": int((close[~np.isnan(close)] <= 0).sum()),
            "pct_chg_max": round(float(np.nanmax(pc)), 2),
            "pct_chg_min": round(float(np.nanmin(pc)), 2),
            "pct_chg_abs_gt100": int((abs_pc > 100).sum()),
        },
        "per_code_valid_days": {
            "min": int(per_code.min()),
            "p25": float(np.percentile(per_code, 25)),
            "median": float(np.median(per_code)),
            "p75": float(np.percentile(per_code, 75)),
            "max": int(per_code.max()),
            "lt_250": int((per_code < 250).sum()),
        },
        "by_year": by_year,
        "benchmark": {
            "columns": list(market.benchmark.columns),
            "rows_valid": int(market.benchmark.notna().all(axis=1).sum()),
        },
    }
    return info


def main() -> int:
    ap = argparse.ArgumentParser(description="数据质量统计")
    ap.add_argument("--data-dir", default=str(ROOT / "data" / "raw"))
    ap.add_argument("--out", default=str(ROOT / "output" / "data_quality.json"))
    args = ap.parse_args()

    info = collect(Path(args.data_dir))
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")

    s, c, f, a = info["scale"], info["coverage"], info["field_coverage"], info["anomalies"]
    print(f"股票数      : {s['n_codes']:,}")
    print(f"交易日      : {s['n_days']:,}  ({s['date_start']} ~ {s['date_end']})")
    print(f"回测期交易日: {s['backtest_days']:,}")
    print(f"非空率      : 全样本 {c['overall']:.2%} / 回测期 {c['backtest']:.2%}")
    print(f"估值覆盖    : peTTM {f['pe_ttm']:.2%}  pbMRQ {f['pb_mrq']:.2%}")
    print(f"isST 非零   : {info['status_flags']['is_st_nonzero_cells']} 个（应为 0，即无逐日 ST 标记）")
    print(f"非正收盘价  : {a['close_nonpositive_cells']} 个")
    print(f"涨跌幅极值  : {a['pct_chg_max']:+.2f}% / {a['pct_chg_min']:+.2f}%，|pct|>100% 共 {a['pct_chg_abs_gt100']} 个")
    print(f"\n已写出：{out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
