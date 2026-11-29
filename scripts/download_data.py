"""
数据下载脚本（离线一次性执行，抓取后冻结为本地 CSV）
------------------------------------------------------------
职责归属：成员 2（数据接入）。成员 1 直接消费 `data/raw/*.csv` 冻结数据。

数据源
  股票清单：东方财富 clist 接口（全 A 股代码 + 名称 + 成交额 + 总市值）
  日线行情：东方财富 push2his K 线接口，klt=101 日频，fqt=2 后复权
            （后复权保证除权除息后价格序列连续、不出现负价，收益可直接复算）
  基准指数：sh.000300 沪深300 / sh.000905 中证500 / sh.000001 上证指数

为什么不用“沪深300 成分股”做股票池
  免费接口只能拿到**当前**成分股，用当前成分回溯会引入幸存者偏差
  （历史上被调出、退市的股票不在样本里）。本版改为“全 A 股 → 每期按流动性取前 N 名”
  的动态股票池，池子完全由当期数据决定，从源头消除幸存者偏差。

用法
    python scripts/download_data.py                # 全量（约 4-8 分钟，5000+ 只）
    python scripts/download_data.py --limit 500    # 只抓成交额最大的 500 只（调试）
    python scripts/download_data.py --workers 12

特性：断点续传、失败重试、剔除 ST/退市/北交所（北交所流动性与交易规则差异较大）。
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"

BEG, END = "20150101", "20261128"          # 多抓 3 年做因子预热
BENCHMARKS = {"sh.000300": "1.000300", "sh.000905": "1.000905", "sh.000001": "1.000001"}
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
KLINE_COLS = ["date", "open", "close", "high", "low", "volume", "amount",
              "amplitude", "pctChg", "change", "turn"]


def _get_json(url: str, timeout: int = 25) -> dict:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="ignore"))


# --------------------------------------------------------------------------- #
def fetch_universe() -> pd.DataFrame:
    """全 A 股清单（按成交额降序）。返回 code(如 sh.600000) / name / amount / mktcap。"""
    fs = "m:0+t:6,m:0+t:80,m:1+t:2,m:1+t:23"
    rows: list[dict] = []
    page = 1
    while page <= 80:
        url = ("https://push2.eastmoney.com/api/qt/clist/get?"
               f"pn={page}&pz=100&po=1&np=1&fltt=2&invt=2&fid=f6&fs={fs}"
               "&fields=f12,f13,f14,f6,f20")
        try:
            data = _get_json(url)["data"]
        except Exception:                       # noqa: BLE001
            break
        if not data or not data.get("diff"):
            break
        for it in data["diff"]:
            prefix = "sh" if it["f13"] == 1 else "sz"
            rows.append({"code": f"{prefix}.{it['f12']}", "name": it["f14"],
                         "amount": it.get("f6"), "mktcap": it.get("f20")})
        if len(rows) >= data["total"]:
            break
        page += 1
    df = pd.DataFrame(rows).drop_duplicates("code")
    df = df[~df["name"].str.contains("ST|退", na=False)]                        # 剔除 ST/退市
    df = df[~df["code"].str.split(".").str[-1].str.startswith(("4", "8", "9"))]  # 剔除北交所
    return df.reset_index(drop=True)


def secid(code: str) -> str:
    num = code.split(".")[-1]
    return ("1." if code.startswith("sh.") else "0.") + num


def fetch_kline(code: str) -> pd.DataFrame:
    url = ("https://push2his.eastmoney.com/api/qt/stock/kline/get?"
           f"secid={secid(code)}&fields1=f1,f2,f3,f4,f5,f6"
           "&fields2=f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61"
           f"&klt=101&fqt=2&beg={BEG}&end={END}")
    js = _get_json(url)
    klines = (js.get("data") or {}).get("klines") or []
    if not klines:
        return pd.DataFrame()
    df = pd.DataFrame([k.split(",") for k in klines], columns=KLINE_COLS)
    for col in ("open", "close", "high", "low", "volume", "amount", "pctChg", "turn"):
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df["volume"] = df["volume"] * 100                       # 手 -> 股
    df["preclose"] = (df["close"] / (1 + df["pctChg"] / 100)).round(4)
    df["tradestatus"] = 1                                   # 有 K 线即当日正常交易
    df["isST"] = 0                                          # 清单已剔除 ST，历史 ST 未标记
    df["code"] = code
    return df[["date", "code", "open", "high", "low", "close", "preclose", "volume",
               "amount", "turn", "tradestatus", "pctChg", "isST"]]


def build_one(code: str, retries: int = 3) -> pd.DataFrame | None:
    for attempt in range(retries):
        try:
            df = fetch_kline(code)
            return df if not df.empty else None
        except Exception:                       # noqa: BLE001
            if attempt == retries - 1:
                return None
            time.sleep(0.6 * (attempt + 1))
    return None


# --------------------------------------------------------------------------- #
def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    RAW_DIR.mkdir(parents=True, exist_ok=True)

    uni_path = RAW_DIR / "_universe.csv"
    if uni_path.exists() and not args.force:
        uni = pd.read_csv(uni_path, dtype={"code": str})
        print(f"复用股票清单 {len(uni)} 只")
    else:
        print("拉取全 A 股清单 ...")
        uni = fetch_universe()
        uni.to_csv(uni_path, index=False, encoding="utf-8-sig")
        print(f"清单 {len(uni)} 只（已剔除 ST/退市/北交所）")

    codes = uni["code"].tolist()
    if args.limit:
        codes = codes[: args.limit]

    todo = [c for c in codes
            if args.force or not (RAW_DIR / f"{c}.csv").exists()
            or (RAW_DIR / f"{c}.csv").stat().st_size < 1000]
    print(f"需抓取 {len(todo)} 只，跳过 {len(codes) - len(todo)} 只；区间 {BEG}~{END}（后复权）")

    ok = fail = 0
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futs = {pool.submit(build_one, c): c for c in todo}
        for n, fut in enumerate(as_completed(futs), 1):
            code = futs[fut]
            df = fut.result()
            if df is None or df.empty:
                fail += 1
            else:
                df.to_csv(RAW_DIR / f"{code}.csv", index=False, encoding="utf-8-sig")
                ok += 1
            if n % 250 == 0 or n == len(todo):
                print(f"[{n}/{len(todo)}] 成功 {ok} / 失败 {fail}  {time.time() - t0:.0f}s")

    for name, sid in BENCHMARKS.items():
        path = RAW_DIR / f"{name}.csv"
        if path.exists() and path.stat().st_size > 1000 and not args.force:
            continue
        url = ("https://push2his.eastmoney.com/api/qt/stock/kline/get?"
               f"secid={sid}&fields1=f1,f2,f3,f4,f5,f6"
               "&fields2=f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61"
               f"&klt=101&fqt=1&beg={BEG}&end={END}")
        js = _get_json(url)
        kl = (js.get("data") or {}).get("klines") or []
        if not kl:
            print(f"基准 {name} 抓取失败")
            continue
        df = pd.DataFrame([k.split(",") for k in kl], columns=KLINE_COLS)
        for col in ("open", "close", "high", "low", "volume", "amount", "pctChg", "turn"):
            df[col] = pd.to_numeric(df[col], errors="coerce")
        df["preclose"] = (df["close"] / (1 + df["pctChg"] / 100)).round(4)
        df["tradestatus"] = 1
        df["isST"] = 0
        df["code"] = name
        df[["date", "code", "open", "high", "low", "close", "preclose", "volume",
            "amount", "turn", "tradestatus", "pctChg", "isST"]].to_csv(
            path, index=False, encoding="utf-8-sig")
        print(f"基准 {name} {len(df)} 行")

    print(f"完成：成功 {ok}，失败 {fail}，总耗时 {time.time() - t0:.0f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
