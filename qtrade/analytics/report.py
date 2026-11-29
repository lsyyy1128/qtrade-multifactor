"""自动生成 Markdown 结果报告（成员 2 出结果 → 成员 3 扩写成技术报告）。"""

from __future__ import annotations

from pathlib import Path


def _pct(x, digits: int = 2) -> str:
    if x is None:
        return "—"
    return f"{x * 100:.{digits}f}%"


def _num(x, digits: int = 2) -> str:
    if x is None:
        return "—"
    return f"{x:.{digits}f}"


def _metric_table(block: dict) -> str:
    s, b = block["strategy"], block["benchmark"]
    rows = [
        ("累计收益率", _pct(s["total_return"]), _pct(b["total_return"]),
         _pct(block["excess_total"])),
        ("年化收益率", _pct(s["cagr"]), _pct(b["cagr"]), _pct(block["excess_cagr"])),
        ("最大回撤", _pct(s["max_drawdown"]), _pct(b["max_drawdown"]),
         _pct(s["max_drawdown"] - b["max_drawdown"])),
        ("夏普比率", _num(s["sharpe"]), _num(b["sharpe"]),
         _num((s["sharpe"] or 0) - (b["sharpe"] or 0))),
        ("年化波动率", _pct(s["annual_vol"]), _pct(b["annual_vol"]), "—"),
    ]
    if "information_ratio" in block:
        rows.append(("信息比率", _num(block.get("information_ratio")), "—", "—"))
    head = "| 指标 | 策略 | 基准 | 超额 |\n|---|---:|---:|---:|\n"
    body = "\n".join(f"| {a} | {b_} | {c} | {d} |" for a, b_, c, d in rows)
    return head + body


def build_report(stats: dict, figures: dict, out_dir: str | Path) -> Path:
    out_dir = Path(out_dir)
    st = stats["settings"]
    tr = stats["trades"]
    full, ins, oos = stats["full"], stats["in_sample"], stats["out_sample"]

    yearly_rows = "\n".join(
        f"| {r['year']} | {_pct(r['strategy'])} | {_pct(r['benchmark'])} | {_pct(r['excess'])} |"
        for r in stats["yearly"]
    )

    fig_lines = "\n".join(
        f"![{k}]({Path(v).name})" for k, v in figures.items()
    )

    md = f"""# 回测结果报告（自动生成）

> 配置：`{stats['config_name']}`　基准：`{stats['benchmark']}`（沪深 300，价格指数）
> 区间：{st['start']} ~ {st['end']}　样本内 {st['in_sample'][0]} ~ {st['in_sample'][1]}　
> 样本外 {st['out_sample'][0]} ~ {st['out_sample'][1]}

## 一、必报四项指标

### 1. 全样本

{_metric_table(full)}

### 2. 样本内（参数确定所用区间）

{_metric_table(ins)}

### 3. 样本外（参数冻结后首跑，仅看一次）

{_metric_table(oos)}

## 二、分年度收益

| 年份 | 策略 | 沪深300 | 超额 |
|---|---:|---:|---:|
{yearly_rows}

## 三、交易与成本

| 项目 | 数值 |
|---|---:|
| 调仓次数 | {tr.get('n_rebalances', '—')} |
| 成交笔数（买 / 卖） | {tr.get('n_buy', 0)} / {tr.get('n_sell', 0)} |
| 止损触发次数 | {tr.get('n_stop_loss', 0)} |
| 累计费用（元） | {tr.get('total_fee', 0):,.0f} |
| 费用占初始资金 | {_pct(tr.get('fee_pct_of_capital'))} |
| 累计成交额 / 初始资金 | {tr.get('turnover_multiple', '—')} 倍 |
| 单次调仓平均换手 | {_pct(tr.get('avg_turnover_per_rebalance'))} |
| 卖出胜率 | {_pct(tr.get('win_rate'))} |
| 平均盈利 / 平均亏损（元） | {tr.get('avg_win', '—')} / {tr.get('avg_loss', '—')} |

## 四、图表

{fig_lines}

## 五、回测设置（复现所需）

| 项 | 取值 |
|---|---|
| 股票池 | 沪深 300 成分股（当前成分，见“局限”） |
| 调仓频率 | 每 {st['rebalance_days']} 个交易日 |
| 持仓只数 | {st['top_n']} |
| 个股止损 | {_pct(st['stop_loss']) if st['stop_loss'] is not None else '关闭'} |
| 因子权重 | 动量 {st['factors']['momentum']} / 低波 {st['factors']['low_vol']} / 价值 {st['factors']['value']} |
| 择时 | 沪深300 收盘价 vs MA{st['timing']['ma_window']}，向下时空仓 |
| 初始资金 | {st['initial_capital']:,.0f} 元 |
| 佣金 / 印花税 / 过户费 | {st['cost']['commission']:.5f} / {st['cost']['stamp_duty']:.5f} / {st['cost']['transfer_fee']:.5f} |
| 滑点 | {st['cost']['slippage']:.4f}（单边） |
| 无风险利率 | 年化 2%（用于夏普） |

## 六、已知局限（答辩必说）

1. **幸存者偏差**：股票池取的是“当前”沪深 300 成分股，历史上被调出或退市的股票未纳入，
   策略表现偏乐观；改进方向是接入历史成分股快照。
2. **停牌与 ST 的近似处理**：免费接口未提供逐日停牌状态与 ST 标记，本版以“当日无 K 线即视为不可交易”近似，
   ST 未单独剔除。
3. **基准为价格指数**：沪深 300 采用价格指数而非全收益指数，未计入分红，基准略被低估。
4. **因子集中于量价与估值**：未纳入财务质量、分析师预期等数据。
5. **参数与样本**：参数由样本内网格搜索确定，样本外仅用于检验；样本外区间较短（约 3 年），
   统计显著性有限。
"""
    path = out_dir / "report.md"
    path.write_text(md, encoding="utf-8")
    return path
