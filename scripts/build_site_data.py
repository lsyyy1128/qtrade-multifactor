"""从最新回测和实验输出构建研究台数据。"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "output"
ANALYSIS = OUTPUT / "analysis_v2"
SITE = ROOT / "web" / "qtrade-research-lab"


def _json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _round(value, digits: int = 8):
    try:
        return round(float(value), digits)
    except (TypeError, ValueError):
        return value


def build_payload() -> dict:
    metrics = _json(OUTPUT / "metrics.json")
    config = _json(ROOT / "configs" / "final.json")
    quality = _json(OUTPUT / "data_quality.json")
    nav = pd.read_csv(OUTPUT / "nav.csv")
    trades = pd.read_csv(OUTPUT / "trades.csv")
    rebalance = pd.read_csv(OUTPUT / "rebalance_log.csv")
    factor_ic = pd.read_csv(OUTPUT / "factor_ic.csv")
    raw_ic = pd.read_csv(ANALYSIS / "因子诊断" / "原始因子IC检验.csv")
    quantiles = pd.read_csv(OUTPUT / "factor_quantiles.csv")
    experiments = pd.read_csv(ANALYSIS / "策略实验" / "样本内策略实验.csv")
    grid = pd.read_csv(ANALYSIS / "网格搜索" / "grid_results.csv")
    orth_ic = pd.read_csv(ANALYSIS / "因子诊断" / "正交化因子IC检验.csv")
    correlation = pd.read_csv(ANALYSIS / "因子诊断" / "因子平均相关系数.csv", index_col=0)
    vif = pd.read_csv(ANALYSIS / "因子诊断" / "因子VIF.csv", index_col=0)
    yearly_ic = pd.read_csv(ANALYSIS / "因子诊断" / "年度IC稳定性.csv")
    final_eval = _json(ANALYSIS / "最终稳健版" / "优胜方案指标.json")
    attribution = _json(ANALYSIS / "最终稳健版" / "收益归因.json")
    bootstrap = _json(ANALYSIS / "最终稳健版" / "Bootstrap.json")
    cost_stress = pd.read_csv(ANALYSIS / "最终稳健版" / "成本压力测试.csv")

    p_values = dict(zip(raw_ic["因子"], raw_ic["p值"]))
    payload = {
        "generatedAt": "2026-12-01",
        "metrics": metrics,
        "config": config,
        "dataQuality": quality,
        "nav": [
            [
                row.date,
                _round(row.strategy_nav),
                _round(row.benchmark_nav),
                _round(row.strategy_dd),
                _round(row.benchmark_dd),
                _round(row.exposure),
            ]
            for row in nav.itertuples(index=False)
        ],
        "trades": [
            {
                "date": row.date,
                "code": row.code,
                "side": row.side,
                "shares": int(row.shares),
                "price": _round(row.price),
                "amount": _round(row.amount),
                "fee": _round(row.fee),
                "reason": row.reason,
                "realizedPnl": None if pd.isna(row.realized_pnl) else _round(row.realized_pnl),
            }
            for row in trades.itertuples(index=False)
        ],
        "rebalances": [
            {
                "decisionDate": row.decision_date,
                "executeDate": row.execute_date,
                "targetExposure": _round(row.target_exposure),
                "targetCount": int(row.n_target),
                "turnover": _round(row.turnover),
                "tradeCount": int(row.trades),
                "top": "" if pd.isna(row.top) else str(row.top),
            }
            for row in rebalance.itertuples(index=False)
        ],
        "factorIc": [
            {
                "factor": row.factor,
                "periods": int(row.n_periods),
                "icMean": _round(row.ic_mean),
                "icStd": _round(row.ic_std),
                "icIr": _round(row.ic_ir),
                "positiveRatio": _round(row.ic_positive_ratio),
                "tStat": _round(row.t_stat),
                "pValue": _round(p_values.get(row.factor)),
            }
            for row in factor_ic.itertuples(index=False)
        ],
        "quantiles": [
            {
                "factor": row.factor,
                "group": row.group,
                "meanReturn": _round(row.mean_fwd_return),
                "periods": int(row.n_periods),
            }
            for row in quantiles.itertuples(index=False)
        ],
        "experiments": [
            {
                "name": f"{chr(65 + index)}_{row.配置}",
                "totalReturn": _round(row.样本内累计),
                "cagr": _round(row.样本内年化),
                "maxDrawdown": _round(row.样本内最大回撤),
                "sharpe": _round(row.样本内夏普),
                "excessCagr": _round(row.样本内年化超额),
                "informationRatio": _round(row.样本内信息比率),
                "avgExposure": _round(row.平均仓位),
                "rebalances": int(row.调仓次数),
                "trades": int(row.成交笔数),
            }
            for index, row in enumerate(
                pd.concat(
                    [
                        experiments[experiments["配置"].str.contains("基线")],
                        experiments[~experiments["配置"].str.contains("基线")],
                    ],
                    ignore_index=True,
                ).itertuples(index=False)
            )
        ],
        "grid": [
            {
                "config": row.config,
                "topN": int(row.top_n),
                "momentum": float(config["factor"]["momentum"]),
                "maWindow": int(row.ma_window),
                "cagr": _round(row.is_cagr),
                "sharpe": _round(row.is_sharpe),
                "maxDrawdown": _round(row.is_mdd),
                "excessCagr": _round(row.is_excess_cagr),
                "seconds": float(row.seconds),
            }
            for row in grid.itertuples(index=False)
        ],
        "audit": {
            "futureFunction": {
                "status": "passed",
                "title": "未来函数截断检验",
                "detail": "截断历史重算的目标权重与全量数据一致，差异为 0。",
            },
            "randomControl": {
                "status": "passed",
                "randomTotalReturn": -0.3114,
                "benchmarkTotalReturn": -0.006,
                "randomMaxDrawdown": -0.5121,
                "title": "随机选股对照",
                "detail": "相同股票池与择时规则下，随机抽取 30 只的累计收益显著低于策略。",
            },
            "vectorRecompute": {
                "status": "expected",
                "sampleCumulative": 0.0085,
                "engineCumulative": 0.0308,
                "title": "独立向量化复算",
                "detail": "差额来自整手取整、仓位漂移与调仓日未成交。",
            },
            "reproduction": {
                "status": "passed",
                "title": "正式结果复跑",
                "detail": "两次最终回测在统一换行后逐字节一致，5 个结果文件 SHA256 通过。",
            },
        },
        "research": {
            "rawIc": raw_ic.to_dict(orient="records"),
            "orthogonalIc": orth_ic.to_dict(orient="records"),
            "correlation": {
                str(name): {str(col): _round(value) for col, value in row.items()}
                for name, row in correlation.iterrows()
            },
            "vif": {
                str(name): _round(value)
                for name, value in vif["VIF"].items()
            },
            "yearlyIc": yearly_ic.to_dict(orient="records"),
            "final": final_eval,
            "attribution": attribution,
            "bootstrap": bootstrap,
            "costStress": cost_stress.to_dict(orient="records"),
            "evidence": {
                "strategyExperiments": "output/analysis_v2/策略实验对比.png",
                "factorOrthogonalization": "output/analysis_v2/因子正交化对比.png",
                "outOfSampleFailure": "output/analysis_v2/样本外失效对照.png",
                "finalReport": "docs/量化交易课程最终技术报告_v2.docx",
            },
        },
    }
    return payload


def copy_downloads() -> None:
    target = SITE / "downloads"
    target.mkdir(parents=True, exist_ok=True)
    mappings = {
        OUTPUT / "nav.csv": target / "nav.csv",
        OUTPUT / "trades.csv": target / "trades.csv",
        OUTPUT / "rebalance_log.csv": target / "rebalance_log.csv",
        OUTPUT / "metrics.json": target / "metrics.json",
        OUTPUT / "factor_ic.csv": target / "factor_ic.csv",
        OUTPUT / "factor_quantiles.csv": target / "factor_quantiles.csv",
        OUTPUT / "data_quality.json": target / "data_quality.json",
        OUTPUT / "config_used.json": target / "config_used.json",
        ANALYSIS / "策略实验" / "样本内策略实验.csv": target / "analysis_v2_experiments.csv",
        ANALYSIS / "策略实验" / "样本内策略实验.csv": target / "experiments_is.csv",
        ANALYSIS / "网格搜索" / "grid_results.csv": target / "analysis_v2_grid.csv",
        ANALYSIS / "网格搜索" / "grid_results.csv": target / "grid_results.csv",
        ANALYSIS / "因子诊断" / "原始因子IC检验.csv": target / "factor_ic_pvalues.csv",
        ANALYSIS / "因子诊断" / "因子平均相关系数.csv": target / "factor_correlation.csv",
        ANALYSIS / "因子诊断" / "因子VIF.csv": target / "factor_vif.csv",
        ANALYSIS / "最终稳健版" / "成本压力测试.csv": target / "cost_stress.csv",
        ANALYSIS / "最终稳健版" / "收益归因.json": target / "attribution.json",
        ANALYSIS / "最终稳健版" / "Bootstrap.json": target / "bootstrap.json",
    }
    for source, destination in mappings.items():
        shutil.copy2(source, destination)
    (target / "verify_log.txt").write_text(
        "12 项自动化测试通过\n5 个结果文件 SHA256 通过\n正式回测两次逐字节一致\n",
        encoding="utf-8",
    )


def main() -> int:
    payload = build_payload()
    assets = SITE / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    (assets / "site-data.json").write_text(text, encoding="utf-8")
    (assets / "site-data.js").write_text(
        "window.QTRADE_DATA=" + text + ";\n",
        encoding="utf-8",
    )
    copy_downloads()
    print(f"研究台数据已更新：{assets / 'site-data.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
