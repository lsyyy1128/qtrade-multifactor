"""数据接入层：把 data/raw 下逐只股票的 CSV 对齐成“日期 × 代码”的矩阵。

设计要点
--------
1. 只用本地冻结数据（抓取脚本 scripts/download_data.py 产物），保证回测可复现；
2. 统一成交易日历（以基准指数交易日为准）；
3. 停牌日价格返回 NaN，不做前向填充——是否可交易由引擎按 tradestatus / NaN 判断，
   避免用未来的价格填补历史缺口（未来函数）。
"""

from __future__ import annotations

import pickle
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

NUM_COLS = ["open", "high", "low", "close", "preclose", "volume", "amount",
            "turn", "pctChg", "peTTM", "pbMRQ", "psTTM"]
FLAG_COLS = ["tradestatus", "isST"]


@dataclass
class Market:
    """对齐后的行情面板。"""

    dates: pd.DatetimeIndex                 # 统一交易日历
    codes: list[str]                        # 股票代码
    open: pd.DataFrame                      # 开盘价（前复权）
    close: pd.DataFrame                     # 收盘价（前复权）
    pct_chg: pd.DataFrame                   # 当日涨跌幅（%）
    amount: pd.DataFrame                    # 成交额（元）
    turn: pd.DataFrame                      # 换手率（%）
    tradestatus: pd.DataFrame               # 1=正常交易，0=停牌
    is_st: pd.DataFrame                     # 1=ST
    pe_ttm: pd.DataFrame
    pb_mrq: pd.DataFrame
    benchmark: pd.DataFrame                 # 基准收盘价（列名为代码）

    def slice(self, start: str, end: str) -> "Market":
        mask = (self.dates >= pd.Timestamp(start)) & (self.dates <= pd.Timestamp(end))
        idx = self.dates[mask]
        sub = {
            "dates": idx, "codes": self.codes,
            "open": self.open.loc[idx], "close": self.close.loc[idx],
            "pct_chg": self.pct_chg.loc[idx], "amount": self.amount.loc[idx],
            "tradestatus": self.tradestatus.loc[idx], "is_st": self.is_st.loc[idx],
            "pe_ttm": self.pe_ttm.loc[idx], "pb_mrq": self.pb_mrq.loc[idx],
            "turn": self.turn.loc[idx],
            "benchmark": self.benchmark.loc[idx],
        }
        return Market(**sub)


def _read_one(path: Path) -> pd.DataFrame | None:
    try:
        df = pd.read_csv(path, dtype={"code": str})
    except Exception:                       # noqa: BLE001
        return None
    if df.empty or "date" not in df.columns:
        return None
    df["date"] = pd.to_datetime(df["date"])
    for col in NUM_COLS:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    for col in FLAG_COLS:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0).astype(int)
    if "tradestatus" not in df.columns:
        df["tradestatus"] = 1
    if "isST" not in df.columns:
        df["isST"] = 0
    return df.drop_duplicates("date").set_index("date").sort_index()


def load_market(data_dir: str | Path, benchmarks: list[str] | None = None,
                cache: bool = True) -> Market:
    """读取全部原始 CSV，构建对齐面板（带 pickle 缓存，删缓存即重建）。"""
    data_dir = Path(data_dir)
    benchmarks = benchmarks or ["sh.000300"]
    cache_path = data_dir.parent / "processed" / "market.pkl"
    if cache and cache_path.exists():
        try:
            with cache_path.open("rb") as fh:
                obj = pickle.load(fh)
            if isinstance(obj, Market) and set(benchmarks).issubset(obj.benchmark.columns):
                return obj
        except Exception:                   # noqa: BLE001
            pass

    files = [p for p in sorted(data_dir.glob("*.csv")) if not p.name.startswith("_")]
    stock_files = [p for p in files if not any(p.stem == b for b in benchmarks)]

    panels: dict[str, dict[str, pd.Series]] = {}
    codes: list[str] = []
    for path in stock_files:
        df = _read_one(path)
        if df is None or len(df) < 60:
            continue
        code = path.stem
        codes.append(code)
        for col in NUM_COLS + FLAG_COLS:
            if col in df.columns:
                panels.setdefault(col, {})[code] = df[col]

    bench_close = {}
    for code in benchmarks:
        path = data_dir / f"{code}.csv"
        if not path.exists():
            continue
        df = _read_one(path)
        if df is None:
            continue
        bench_close[code] = df["close"]

    if not bench_close:
        raise RuntimeError(f"{data_dir} 下没有找到基准指数数据，请先运行 scripts/download_data.py")

    bench = pd.DataFrame(bench_close).sort_index()
    dates = pd.DatetimeIndex(bench.index)

    def _align(col: str) -> pd.DataFrame:
        m = panels.get(col, {})
        if not m:
            return pd.DataFrame(index=dates, columns=codes, dtype=float)
        df = pd.DataFrame(m).reindex(dates)
        df = df[[c for c in codes if c in df.columns]].reindex(columns=codes)
        return df.astype("float32")

    market = Market(
        dates=dates,
        codes=codes,
        open=_align("open"),
        close=_align("close"),
        pct_chg=_align("pctChg"),
        amount=_align("amount"),
        turn=_align("turn"),
        tradestatus=_align("tradestatus").fillna(0),
        is_st=_align("isST").fillna(0),
        pe_ttm=_align("peTTM"),
        pb_mrq=_align("pbMRQ"),
        benchmark=bench,
    )

    if cache:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        with cache_path.open("wb") as fh:
            pickle.dump(market, fh, protocol=4)
    return market


def masked(market: Market, mask: pd.DataFrame, fill: float = np.nan) -> pd.DataFrame:
    """按布尔掩码屏蔽某些单元格（用于把不可交易的价格置为 NaN）。"""
    return market.close.where(mask, fill)
