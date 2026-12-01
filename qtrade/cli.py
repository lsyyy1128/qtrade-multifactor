"""命令行入口：一条命令完成「读数据 → 生成信号 → 回测 → 出指标 → 出图 → 出报告」。

    python run_backtest.py --config configs/final.json
    python run_backtest.py --config configs/final.json --grid  # 样本内参数寻优
"""

from __future__ import annotations

import argparse
import itertools
import json
import time
from pathlib import Path

import pandas as pd

from .config import Config
from .data.loader import load_market
from .engine.backtest import BacktestEngine, BacktestResult
from .strategy.multifactor import MultiFactorStrategy
from .analytics import plots
from .analytics.metrics import period_metrics, summary, yearly_returns
from .analytics.report import build_report

ROOT = Path(__file__).resolve().parents[1]


# --------------------------------------------------------------------------- #
def run_once(
    cfg: Config,
    rebuild: bool = False,
    full_stats: bool = True,
) -> tuple[BacktestResult, dict]:
    benches = sorted({cfg.timing.benchmark, *cfg.benchmarks})
    market = load_market(ROOT / cfg.data_dir, benchmarks=benches, cache=not rebuild)
    market = market.slice("2014-01-01", cfg.backtest.end_date)
    strategy = MultiFactorStrategy(market, cfg)
    result = BacktestEngine(market, strategy, cfg).run()
    if full_stats:
        stats = compute_stats(result, cfg)
    else:
        stats = {
            "config_name": cfg.name,
            "benchmark": result.benchmark_name,
            "in_sample": compute_in_sample_stats(result, cfg),
        }
    return result, stats


def compute_in_sample_stats(result: BacktestResult, cfg: Config) -> dict:
    """网格寻优专用：只计算样本内指标，不读取样本外区间。"""
    b = cfg.backtest
    return period_metrics(
        result.nav,
        result.bench_nav,
        *b.in_sample,
        b.rf_annual,
        b.trading_days,
    )


def compute_stats(result: BacktestResult, cfg: Config) -> dict:
    b = cfg.backtest
    rf, td = b.rf_annual, b.trading_days
    nav, bench = result.nav, result.bench_nav

    stats = {
        "config_name": cfg.name,
        "benchmark": result.benchmark_name,
        "full": {
            "strategy": summary(nav, rf, td, "strategy"),
            "benchmark": summary(bench, rf, td, "benchmark"),
        },
        "in_sample": period_metrics(nav, bench, *b.in_sample, rf, td),
        "out_sample": period_metrics(nav, bench, *b.out_sample, rf, td),
        "yearly": yearly_returns(nav, bench).to_dict(orient="records"),
        "trades": trade_stats(result.trades, cfg, result.rebalance_log),
        "settings": {
            "initial_capital": b.initial_capital,
            "start": b.start_date, "end": b.end_date,
            "in_sample": list(b.in_sample), "out_sample": list(b.out_sample),
            "top_n": cfg.strategy.top_n,
            "rebalance_days": cfg.strategy.rebalance_days,
            "stop_loss": cfg.strategy.stop_loss,
            "cost": cfg.cost.__dict__,
            "factors": cfg.factor.__dict__,
            "timing": cfg.timing.__dict__,
            "universe": cfg.universe.__dict__,
        },
    }
    fs, bs = stats["full"]["strategy"], stats["full"]["benchmark"]
    stats["full"]["excess_total"] = fs["total_return"] - bs["total_return"]
    stats["full"]["excess_cagr"] = fs["cagr"] - bs["cagr"]
    return stats


def trade_stats(trades: pd.DataFrame, cfg: Config, rebalance_log: pd.DataFrame | None = None) -> dict:
    if trades.empty:
        return {"n_trades": 0}
    sells = trades[trades["side"] == "sell"]
    wins = sells[sells["realized_pnl"] > 0]
    total_fee = float(trades["fee"].sum())
    turnover = float(trades["amount"].sum()) / cfg.backtest.initial_capital
    avg_rebal_turnover = None
    if rebalance_log is not None and "turnover" in rebalance_log:
        vals = pd.to_numeric(rebalance_log["turnover"], errors="coerce").dropna()
        avg_rebal_turnover = round(float(vals.mean()), 4) if len(vals) else None
    return {
        "n_trades": int(len(trades)),
        "n_buy": int((trades["side"] == "buy").sum()),
        "n_sell": int(len(sells)),
        "n_stop_loss": int((trades["reason"] == "stop_loss").sum()),
        "total_fee": round(total_fee, 2),
        "fee_pct_of_capital": round(total_fee / cfg.backtest.initial_capital, 4),
        "turnover_multiple": round(turnover, 2),
        "win_rate": round(float((sells["realized_pnl"] > 0).mean()), 4) if len(sells) else None,
        "avg_win": round(float(wins["realized_pnl"].mean()), 2) if len(wins) else None,
        "avg_loss": round(float(sells[sells["realized_pnl"] <= 0]["realized_pnl"].mean()), 2)
        if (sells["realized_pnl"] <= 0).any() else None,
        "avg_turnover_per_rebalance": avg_rebal_turnover,
        "n_rebalances": int(len(rebalance_log)) if rebalance_log is not None else None,
    }


# --------------------------------------------------------------------------- #
def save_outputs(result: BacktestResult, stats: dict, cfg: Config, out_dir: Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)

    nav_df = pd.DataFrame({
        "date": result.nav.index,
        "strategy_nav": result.nav.values,
        "benchmark_nav": result.bench_nav.reindex(result.nav.index).values,
    })
    nav_df["strategy_dd"] = nav_df["strategy_nav"] / nav_df["strategy_nav"].cummax() - 1
    nav_df["benchmark_dd"] = nav_df["benchmark_nav"] / nav_df["benchmark_nav"].cummax() - 1
    nav_df["exposure"] = result.exposure.values
    nav_df.to_csv(out_dir / "nav.csv", index=False, encoding="utf-8-sig")

    result.trades.to_csv(out_dir / "trades.csv", index=False, encoding="utf-8-sig")
    result.rebalance_log.to_csv(out_dir / "rebalance_log.csv", index=False, encoding="utf-8-sig")

    (out_dir / "metrics.json").write_text(
        json.dumps(stats, ensure_ascii=False, indent=2, default=str), encoding="utf-8")

    figures = plots.plot_all(result, cfg, out_dir)
    cfg.dump(out_dir / "config_used.json")

    report_path = build_report(stats, figures, out_dir)
    return {"nav": out_dir / "nav.csv", "metrics": out_dir / "metrics.json",
            "figures": figures, "report": report_path}


# --------------------------------------------------------------------------- #
def grid_search(base: Config) -> tuple[Config, pd.DataFrame]:
    """样本内网格寻优：只看 IS 表现，样本外一律留到最终版本才看一次。"""
    grid = {
        "top_n": [15, 20, 30],
        "ma_window": [60, 120],
    }
    search_momentum = base.factor.momentum != 0
    if search_momentum:
        grid["mom_long"] = [60, 120]

    rows = []
    for values in itertools.product(*grid.values()):
        params = dict(zip(grid, values))
        top_n = int(params["top_n"])
        ma_window = int(params["ma_window"])
        cfg = Config.from_dict(base.to_dict())
        mom_suffix = f"_mom{params['mom_long']}" if search_momentum else ""
        cfg.name = f"grid_top{top_n}{mom_suffix}_ma{ma_window}"
        cfg.strategy.top_n = top_n
        cfg.timing.ma_window = ma_window
        if search_momentum:
            cfg.factor.mom_long = int(params["mom_long"])
        t0 = time.time()
        try:
            _, stats = run_once(cfg, full_stats=False)
        except Exception as exc:                     # noqa: BLE001
            print(f"  {cfg.name} 失败: {exc}")
            continue
        is_m = stats["in_sample"]["strategy"]
        # 寻优只看样本内，样本外结果不参与选参（纪律：样本外只在最终版本看一次）
        row = {
            "config": cfg.name, "top_n": top_n,
            "ma_window": cfg.timing.ma_window,
            "is_cagr": is_m["cagr"], "is_sharpe": is_m["sharpe"],
            "is_mdd": is_m["max_drawdown"], "is_excess_cagr": stats["in_sample"]["excess_cagr"],
            "seconds": round(time.time() - t0, 1),
        }
        if search_momentum:
            row["mom_long"] = int(params["mom_long"])
        rows.append(row)
        print(f"  {cfg.name}: IS Sharpe={is_m['sharpe']:.2f} CAGR={is_m['cagr']:.2%} "
              f"({rows[-1]['seconds']}s)")

    df = pd.DataFrame(rows).sort_values("is_sharpe", ascending=False)
    if df.empty:
        raise RuntimeError("网格搜索全部失败")
    best_name = df.iloc[0]["config"]
    print(f"\n样本内最优：{best_name}")
    print(df.head(6).to_string(index=False))

    best = Config.from_dict(base.to_dict())
    row = df.iloc[0]
    best.strategy.top_n = int(row["top_n"])
    if search_momentum:
        best.factor.mom_long = int(row["mom_long"])
    best.timing.ma_window = int(row["ma_window"])
    best.name = str(best_name)
    return best, df


# --------------------------------------------------------------------------- #
def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="多因子选股 + 趋势择时 回测系统")
    ap.add_argument("--config", default="configs/final.json")
    ap.add_argument("--out", default=None, help="输出目录（默认取配置里的 output_dir）")
    ap.add_argument("--rebuild-data", action="store_true", help="忽略数据缓存重建面板")
    ap.add_argument("--grid", action="store_true", help="先在样本内做参数网格寻优")
    return ap


def main(argv: list[str] | None = None) -> int:
    ap = build_parser()
    args = ap.parse_args(argv)

    cfg = Config.load(ROOT / args.config)
    out_dir = ROOT / (args.out or cfg.output_dir)

    if args.grid:
        print("=== 样本内参数寻优 ===")
        best, df = grid_search(cfg)
        out_dir.mkdir(parents=True, exist_ok=True)
        df.to_csv(out_dir / "grid_results.csv", index=False, encoding="utf-8-sig")
        best.dump(out_dir / "grid_best.json")
        print(f"最优参数已写入 {out_dir / 'grid_best.json'}，最终回测使用该配置\n")
        cfg = best

    print(f"=== 回测 {cfg.name} | {cfg.backtest.start_date} ~ {cfg.backtest.end_date} ===")
    t0 = time.time()
    result, stats = run_once(cfg, rebuild=args.rebuild_data)
    paths = save_outputs(result, stats, cfg, out_dir)

    f, i, o = stats["full"], stats["in_sample"], stats["out_sample"]
    print(f"耗时 {time.time() - t0:.1f}s")
    print(f"{'':<8}{'累计':>10}{'年化':>10}{'最大回撤':>10}{'夏普':>8}")
    for label, m in (("全样本", f), ("样本内", i), ("样本外", o)):
        for key, nm in (("strategy", "策略"), ("benchmark", "基准")):
            s = m[key]
            print(f"{label + nm:<8}{s['total_return']:>10.2%}{s['cagr']:>10.2%}"
                  f"{s['max_drawdown']:>10.2%}{s['sharpe']:>8.2f}")
        print(f"{label + '超额':<8}{m['excess_total']:>10.2%}{m['excess_cagr']:>10.2%}")
    print(f"\n输出：{paths['nav']}\n     {paths['metrics']}\n     {paths['report']}")
    for k, v in paths["figures"].items():
        print(f"     {v}")
    return 0
