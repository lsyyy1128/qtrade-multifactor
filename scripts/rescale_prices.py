"""把后复权价格序列按快照端点真实价格重新缩放到真实价位（一次性数据清洗）。

为什么需要这一步
  后复权价格 = 真实价格 × 累计复权因子，长期分红送转的股票会放大到几千上万。
  回测里“一手 = 100 股”的整手约束下，高价复权序列会导致单只股票最小买入金额过大，
  小仓位根本买不进（例如复权价 1 万元的股票，100 股就要 100 万元），
  结果大量资金被迫留作现金，仓位失真。
  用一个常数因子把整条序列缩放到真实价位后，收益率完全不变，但股数与金额恢复真实量级。

口径边界
  端点价格用于校准整手约束，不参与因子或信号计算。严格逐日历史回放应保存每日原始价格和
  复权因子；当前实现用冻结快照端点价格做常数缩放，属于已披露的数据口径近似。

用法：
    python scripts/rescale_prices.py                         # 抓取快照端点价格并缩放
    python scripts/rescale_prices.py --price-file prices.csv # 复用冻结端点价格
    python scripts/rescale_prices.py --dry-run               # 只打印缩放比例
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
UA = {"User-Agent": "Mozilla/5.0"}
COLS = ["open", "high", "low", "close", "preclose"]


def _get(url: str) -> dict:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.loads(r.read().decode("utf-8", errors="ignore"))


def fetch_last_prices() -> pd.DataFrame:
    """全 A 股最新价（f2）。"""
    rows, page = [], 1
    while page <= 80:
        url = ("https://push2.eastmoney.com/api/qt/clist/get?"
               f"pn={page}&pz=100&po=1&np=1&fltt=2&invt=2&fid=f6"
               "&fs=m:0+t:6,m:0+t:80,m:1+t:2,m:1+t:23&fields=f12,f13,f14,f2")
        try:
            data = _get(url)["data"]
        except Exception:                           # noqa: BLE001
            break
        if not data or not data.get("diff"):
            break
        for it in data["diff"]:
            prefix = "sh" if it["f13"] == 1 else "sz"
            rows.append({"code": f"{prefix}.{it['f12']}", "name": it["f14"],
                         "last_price": it.get("f2")})
        if len(rows) >= data["total"]:
            break
        page += 1
    return pd.DataFrame(rows)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--price-file", type=Path, default=None, help="包含 code/last_price 的冻结 CSV")
    args = ap.parse_args()

    if args.price_file is None:
        print("拉取快照端点价格 ...")
        px = fetch_last_prices()
    else:
        print(f"读取冻结端点价格：{args.price_file}")
        px = pd.read_csv(args.price_file, dtype={"code": str})
    px = px[pd.to_numeric(px["last_price"], errors="coerce") > 0]
    px["last_price"] = pd.to_numeric(px["last_price"])
    px.to_csv(RAW / "_last_price.csv", index=False, encoding="utf-8-sig")
    last = dict(zip(px["code"], px["last_price"]))
    print(f"拿到 {len(last)} 只股票的最新价")

    files = [p for p in sorted(RAW.glob("*.csv")) if not p.name.startswith("_")
             and p.stem in last]
    scaled, skipped = 0, 0
    for path in files:
        df = pd.read_csv(path)
        if df.empty or "close" not in df.columns:
            continue
        ref = float(pd.to_numeric(df["close"], errors="coerce").dropna().iloc[-1])
        target = float(last[path.stem])
        if ref <= 0 or target <= 0:
            skipped += 1
            continue
        k = target / ref
        if 0.98 < k < 1.02:                       # 尺度已经接近真实价，跳过
            skipped += 1
            continue
        if args.dry_run:
            print(f"{path.stem}: x{k:.4f}  ({ref:.2f} -> {target:.2f})")
            scaled += 1
            continue
        for col in COLS:
            if col in df.columns:
                df[col] = (pd.to_numeric(df[col], errors="coerce") * k).round(4)
        df.to_csv(path, index=False, encoding="utf-8-sig")
        scaled += 1

    print(f"完成：缩放 {scaled} 只，跳过 {skipped} 只")
    return 0


if __name__ == "__main__":
    sys.exit(main())
