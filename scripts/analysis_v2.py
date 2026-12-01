"""独立高分组研究：因子诊断、正交化、方向仓位与压力测试。

所有结果写入 output/analysis_v2，不修改现有最终配置和正式回测输出。
"""

from __future__ import annotations

import json
import math
import sys
from copy import deepcopy
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from qtrade.analytics.factor_test import build_all_panels
from qtrade.analytics.metrics import period_metrics, summary
from qtrade.config import Config
from qtrade.data.loader import Market, load_market
from qtrade.engine.backtest import BacktestEngine
from qtrade.factors.library import preprocess
from qtrade.strategy.multifactor import MultiFactorStrategy


OUT = ROOT / "output" / "analysis_v2"
ANALYSIS_FACTORS = ["low_turnover", "low_vol", "reversal_20"]


def _set(cfg: Config, path: str, value) -> None:
    section, field = path.split("__", 1)
    setattr(getattr(cfg, section), field, value)


def _variant(base: Config, name: str, changes: dict) -> Config:
    cfg = Config.from_dict(deepcopy(base.to_dict()))
    cfg.name = name
    for path, value in changes.items():
        _set(cfg, path, value)
    return cfg


def _ic_series(
    market: Market,
    cfg: Config,
    panel: pd.DataFrame,
    start: str,
    end: str,
    step: int = 20,
) -> pd.Series:
    strategy = MultiFactorStrategy(market, cfg)
    forward = market.close.shift(-step) / market.close - 1.0
    rows = []
    for i in range(0, len(market.dates) - step, step):
        date = market.dates[i]
        if not (pd.Timestamp(start) <= date <= pd.Timestamp(end)):
            continue
        eligible = strategy.eligible_at(i)
        x = panel.iloc[i].where(eligible).dropna()
        y = forward.iloc[i].where(eligible).dropna()
        common = x.index.intersection(y.index)
        if len(common) < 30:
            continue
        rows.append((date, float(x[common].corr(y[common], method="spearman"))))
    return pd.Series(dict(rows), dtype=float)


def _ic_summary(series: pd.Series) -> dict:
    values = series.dropna()
    n = len(values)
    mean = float(values.mean())
    std = float(values.std(ddof=1))
    t_stat = mean / std * math.sqrt(n) if std > 0 else np.nan
    p_value = float(2 * stats.t.sf(abs(t_stat), df=n - 1)) if n > 1 else np.nan
    return {
        "期数": n,
        "IC均值": mean,
        "IC标准差": std,
        "IC_IR": mean / std if std > 0 else np.nan,
        "IC为正比例": float((values > 0).mean()),
        "t值": t_stat,
        "p值": p_value,
    }


def _orthogonal_panel(
    market: Market,
    cfg: Config,
    panels: dict[str, pd.DataFrame],
    names: list[str],
) -> dict[str, pd.DataFrame]:
    strategy = MultiFactorStrategy(market, cfg)
    output = {
        name: pd.DataFrame(index=market.dates, columns=market.codes, dtype=float)
        for name in names
    }
    for i, date in enumerate(market.dates):
        eligible = strategy.eligible_at(i)
        raw = {name: preprocess(panels[name].iloc[i], cfg.factor.winsorize) for name in names}
        valid = eligible.copy()
        for values in raw.values():
            valid &= values.notna()
        common = valid[valid].index
        if len(common) < 20:
            continue
        basis: list[pd.Series] = []
        for name in names:
            current = raw[name].reindex(common)
            if basis:
                design = pd.concat(basis, axis=1).to_numpy(dtype=float)
                target = current.to_numpy(dtype=float)
                beta, *_ = np.linalg.lstsq(design, target, rcond=None)
                residual = pd.Series(target - design @ beta, index=common)
                current = preprocess(residual, cfg.factor.winsorize)
                if current.isna().any():
                    current = residual
            basis.append(current)
            output[name].loc[date, current.index] = current.to_numpy()
    return output


def factor_diagnostics(market: Market, cfg: Config) -> None:
    diag_dir = OUT / "因子诊断"
    diag_dir.mkdir(parents=True, exist_ok=True)
    panels = build_all_panels(market, cfg)
    start, end = cfg.backtest.in_sample

    ic_rows = []
    ic_series_rows = []
    for name in ANALYSIS_FACTORS:
        series = _ic_series(market, cfg, panels[name], start, end)
        summary_row = {"因子": name, **_ic_summary(series)}
        ic_rows.append(summary_row)
        for date, value in series.items():
            ic_series_rows.append({"日期": date, "因子": name, "IC": value})

    raw_ic = pd.DataFrame(ic_rows)
    raw_ic.to_csv(diag_dir / "原始因子IC检验.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(ic_series_rows).to_csv(
        diag_dir / "逐期IC序列.csv",
        index=False,
        encoding="utf-8-sig",
    )

    orthogonal = _orthogonal_panel(market, cfg, panels, ANALYSIS_FACTORS)
    pd.to_pickle(orthogonal, diag_dir / "正交化因子面板.pkl")
    orth_rows = []
    for name in ANALYSIS_FACTORS:
        series = _ic_series(market, cfg, orthogonal[name], start, end)
        orth_rows.append({"因子": name, **_ic_summary(series)})
    pd.DataFrame(orth_rows).to_csv(
        diag_dir / "正交化因子IC检验.csv",
        index=False,
        encoding="utf-8-sig",
    )

    strategy = MultiFactorStrategy(market, cfg)
    matrices = []
    for i in range(0, len(market.dates) - 20, 20):
        date = market.dates[i]
        if not (pd.Timestamp(start) <= date <= pd.Timestamp(end)):
            continue
        eligible = strategy.eligible_at(i)
        frame = pd.concat(
            {
                name: preprocess(panels[name].iloc[i], cfg.factor.winsorize)
                for name in ANALYSIS_FACTORS
            },
            axis=1,
        ).where(eligible).dropna()
        if len(frame) < 50:
            continue
        matrices.append(frame.corr(method="spearman"))
    if matrices:
        mean_corr = sum(matrices) / len(matrices)
        mean_corr.to_csv(diag_dir / "因子平均相关系数.csv", encoding="utf-8-sig")
        inverse = np.linalg.pinv(mean_corr.to_numpy())
        vif = pd.Series(np.diag(inverse), index=mean_corr.columns)
        vif.rename("VIF").to_csv(diag_dir / "因子VIF.csv", encoding="utf-8-sig")

    yearly_rows = []
    for name in ANALYSIS_FACTORS:
        series = pd.Series(
            {
                row["日期"]: row["IC"]
                for row in ic_series_rows
                if row["因子"] == name
            },
            dtype=float,
        )
        for year, values in series.groupby(series.index.year):
            yearly_rows.append({"因子": name, "年份": int(year), **_ic_summary(values)})
    pd.DataFrame(yearly_rows).to_csv(
        diag_dir / "年度IC稳定性.csv",
        index=False,
        encoding="utf-8-sig",
    )


def evaluate(cfg: Config, market: Market) -> tuple[dict, BacktestEngine, object]:
    strategy = MultiFactorStrategy(market, cfg)
    engine = BacktestEngine(market, strategy, cfg)
    result = engine.run()
    block = period_metrics(
        result.nav,
        result.bench_nav,
        *cfg.backtest.in_sample,
        cfg.backtest.rf_annual,
        cfg.backtest.trading_days,
    )
    row = {
        "配置": cfg.name,
        "样本内累计": block["strategy"]["total_return"],
        "样本内年化": block["strategy"]["cagr"],
        "样本内最大回撤": block["strategy"]["max_drawdown"],
        "样本内夏普": block["strategy"]["sharpe"],
        "样本内年化超额": block["excess_cagr"],
        "样本内信息比率": block.get("information_ratio", np.nan),
        "平均仓位": float(result.exposure.mean()),
        "调仓次数": int(len(result.rebalance_log)),
        "成交笔数": int(len(result.trades)),
    }
    return row, engine, result


def strategy_experiments(base: Config, market: Market) -> Config:
    exp_dir = OUT / "策略实验"
    exp_dir.mkdir(parents=True, exist_ok=True)
    variants = {
        "基线_双低_二值": {},
        "正交_双低_二值": {"factor__orthogonalize": True},
        "正交_双低反转20_二值": {
            "factor__orthogonalize": True,
            "factor__low_vol": 0.40,
            "factor__turnover": 0.40,
            "factor__reversal": 0.20,
            "factor__reversal_window": 20,
        },
        "正交_双低反转20_二值_持仓50": {
            "factor__orthogonalize": True,
            "factor__low_vol": 0.40,
            "factor__turnover": 0.40,
            "factor__reversal": 0.20,
            "factor__reversal_window": 20,
            "strategy__top_n": 50,
        },
        "正交_双低反转20_二值_调仓40": {
            "factor__orthogonalize": True,
            "factor__low_vol": 0.40,
            "factor__turnover": 0.40,
            "factor__reversal": 0.20,
            "factor__reversal_window": 20,
            "strategy__rebalance_days": 40,
        },
        "正交_双低反转20_二值_持仓20": {
            "factor__orthogonalize": True,
            "factor__low_vol": 0.40,
            "factor__turnover": 0.40,
            "factor__reversal": 0.20,
            "factor__reversal_window": 20,
            "strategy__top_n": 20,
        },
        "正交_双低反转20_连续": {
            "factor__orthogonalize": True,
            "factor__low_vol": 0.40,
            "factor__turnover": 0.40,
            "factor__reversal": 0.20,
            "factor__reversal_window": 20,
            "timing__mode": "continuous",
            "timing__neutral_exposure": 0.20,
            "timing__trend_tilt": 0.80,
        },
        "正交_双低反转20_连续_波动目标15": {
            "factor__orthogonalize": True,
            "factor__low_vol": 0.40,
            "factor__turnover": 0.40,
            "factor__reversal": 0.20,
            "factor__reversal_window": 20,
            "timing__mode": "continuous",
            "timing__neutral_exposure": 0.20,
            "timing__trend_tilt": 0.80,
            "timing__vol_target": 0.15,
        },
        "正交_双低反转20_连续_波动目标18": {
            "factor__orthogonalize": True,
            "factor__low_vol": 0.40,
            "factor__turnover": 0.40,
            "factor__reversal": 0.20,
            "factor__reversal_window": 20,
            "timing__mode": "continuous",
            "timing__neutral_exposure": 0.20,
            "timing__trend_tilt": 0.80,
            "timing__vol_target": 0.18,
        },
        "基线_双低_连续_波动目标15": {
            "timing__mode": "continuous",
            "timing__neutral_exposure": 0.20,
            "timing__trend_tilt": 0.80,
            "timing__vol_target": 0.15,
        },
        "正交_双低_连续_波动目标15": {
            "factor__orthogonalize": True,
            "timing__mode": "continuous",
            "timing__neutral_exposure": 0.20,
            "timing__trend_tilt": 0.80,
            "timing__vol_target": 0.15,
        },
    }
    rows = []
    configs = {}
    for name, changes in variants.items():
        cfg = _variant(base, name, changes)
        row, _, _ = evaluate(cfg, market)
        rows.append(row)
        configs[name] = cfg
        print(
            f"{name}: 年化 {row['样本内年化']:.2%} "
            f"夏普 {row['样本内夏普']:.2f} "
            f"回撤 {row['样本内最大回撤']:.2%}"
        )
    table = pd.DataFrame(rows).sort_values("样本内夏普", ascending=False)
    table.to_csv(exp_dir / "样本内策略实验.csv", index=False, encoding="utf-8-sig")

    eligible = table[table["样本内最大回撤"] > -0.20]
    winner_name = str((eligible if len(eligible) else table).iloc[0]["配置"])
    winner = configs[winner_name]
    winner.name = f"实验优胜_{winner_name}"
    winner.dump(exp_dir / "样本内优胜配置.json")
    (exp_dir / "选择规则.json").write_text(
        json.dumps(
            {
                "规则": "样本内最大回撤优于 -20% 时按夏普比率最高选择；样本外不参与选择",
                "优胜配置": winner_name,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    return winner


def evaluate_finalist(cfg: Config, market: Market, out_name: str = "优胜方案") -> None:
    out = OUT / out_name
    out.mkdir(parents=True, exist_ok=True)
    strategy = MultiFactorStrategy(market, cfg)
    result = BacktestEngine(market, strategy, cfg).run()
    full = summary(result.nav, cfg.backtest.rf_annual, cfg.backtest.trading_days)
    bench = summary(result.bench_nav, cfg.backtest.rf_annual, cfg.backtest.trading_days)
    ins = period_metrics(result.nav, result.bench_nav, *cfg.backtest.in_sample,
                         cfg.backtest.rf_annual, cfg.backtest.trading_days)
    oos = period_metrics(result.nav, result.bench_nav, *cfg.backtest.out_sample,
                         cfg.backtest.rf_annual, cfg.backtest.trading_days)
    payload = {
        "配置": cfg.name,
        "全样本策略": full,
        "全样本基准": bench,
        "样本内": ins,
        "样本外": oos,
    }
    (out / "优胜方案指标.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )

    stress_rows = []
    for multiplier in [1, 2, 3, 5]:
        variant = Config.from_dict(deepcopy(cfg.to_dict()))
        variant.name = f"{cfg.name}_成本{multiplier}倍"
        for field in ["commission", "stamp_duty", "transfer_fee", "slippage", "min_commission"]:
            setattr(variant.cost, field, getattr(variant.cost, field) * multiplier)
        row, _, _ = evaluate(variant, market)
        row["成本倍数"] = multiplier
        stress_rows.append(row)
    pd.DataFrame(stress_rows).to_csv(
        out / "成本压力测试.csv",
        index=False,
        encoding="utf-8-sig",
    )

    returns = result.nav.pct_change().dropna()
    bench_returns = result.bench_nav.pct_change().reindex(returns.index).dropna()
    aligned = pd.concat([returns, bench_returns], axis=1, join="inner")
    aligned.columns = ["策略", "基准"]
    x = np.column_stack([np.ones(len(aligned)), aligned["基准"].to_numpy()])
    y = aligned["策略"].to_numpy()
    beta_hat, *_ = np.linalg.lstsq(x, y, rcond=None)
    residual = y - x @ beta_hat
    sigma2 = float(residual @ residual / max(len(y) - 2, 1))
    cov = sigma2 * np.linalg.inv(x.T @ x)
    se = np.sqrt(np.diag(cov))
    t_alpha = beta_hat[0] / se[0] if se[0] > 0 else np.nan
    p_alpha = float(2 * stats.t.sf(abs(t_alpha), df=max(len(y) - 2, 1)))
    (out / "收益归因.json").write_text(
        json.dumps(
            {
                "年化Alpha": float(beta_hat[0] * 252),
                "Beta": float(beta_hat[1]),
                "Alpha_t值": float(t_alpha),
                "Alpha_p值": p_alpha,
                "日数": int(len(aligned)),
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    rng = np.random.default_rng(42)
    daily = returns.to_numpy()
    samples = []
    for _ in range(2000):
        draw = rng.choice(daily, size=len(daily), replace=True)
        samples.append(float(np.mean(draw) * 252))
    (out / "Bootstrap.json").write_text(
        json.dumps(
            {
                "年化收益95%区间": [
                    float(np.quantile(samples, 0.025)),
                    float(np.quantile(samples, 0.975)),
                ],
                "抽样次数": len(samples),
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    base = Config.load(ROOT / "configs" / "final.json")
    market = load_market(ROOT / base.data_dir, benchmarks=[base.timing.benchmark])
    market = market.slice("2014-01-01", base.backtest.end_date)
    factor_diagnostics(market, base)
    winner = strategy_experiments(base, market)
    evaluate_finalist(winner, market)
    print(f"研究结果已写入：{OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
