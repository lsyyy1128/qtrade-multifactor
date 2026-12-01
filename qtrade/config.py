"""配置对象：把回测的全部“设定”集中到一个 dataclass 里，便于复现与写报告。"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any


@dataclass
class UniverseCfg:
    """股票池与可交易性过滤。"""

    pool: str = "liquidity_top"          # 动态股票池：每期按流动性取前 pool_size 名
    pool_size: int = 300                 # 股票池规模（按成交额排名）
    liquidity_window: int = 60           # 计算流动性排名的窗口（交易日）
    min_history_days: int = 250          # 至少 250 个交易日历史（约一年）才允许入选
    min_avg_amount: float = 3e7          # 20 日日均成交额下限（元），剔除流动性差的票
    exclude_st: bool = True              # 剔除 ST / *ST
    max_weight: float = 0.08             # 单票权重上限（等权时用于分散约束）


@dataclass
class FactorCfg:
    """因子权重与参数。"""

    momentum: float = 0.40               # 动量因子权重
    low_vol: float = 0.30                # 低波动因子权重
    value: float = 0.30                  # 价值因子权重（EP = 1/PE_TTM）
    reversal: float = 0.0                # 短期反转因子权重
    mom_short: int = 20                  # 短期动量窗口（交易日）
    mom_long: int = 60                   # 长期动量窗口
    vol_window: int = 60                 # 波动率窗口
    reversal_window: int = 5             # 反转因子窗口
    turnover: float = 0.0                # 低换手因子权重（换手率越低得分越高）
    turnover_window: int = 20            # 换手率均值窗口
    winsorize: float = 0.01              # 横截面去极值分位（双侧各 1%）
    orthogonalize: bool = False           # 是否对已启用因子做顺序正交化


@dataclass
class TimingCfg:
    """指数趋势择时（仓位开关）。"""

    enabled: bool = True
    benchmark: str = "sh.000300"         # 用沪深300 做择时判断
    ma_window: int = 60                  # 均线窗口
    require_ma_up: bool = True           # 同时要求均线本身向上（趋势确认）
    ma_slope_lag: int = 5                # 均线斜率的比较滞后
    exposure_on: float = 1.0             # 趋势向上时的股票仓位
    exposure_off: float = 0.0            # 趋势向下时的股票仓位（空仓避险）
    mode: str = "binary"                 # binary=二值开关；continuous=连续方向仓位
    neutral_exposure: float = 0.25       # 连续模式的中性仓位
    trend_tilt: float = 0.75             # 连续模式的趋势倾斜强度
    min_exposure: float = 0.0
    max_exposure: float = 1.0
    vol_target: float | None = None       # 可选年化波动率目标
    vol_window: int = 20                 # 组合方向波动率估计窗口


@dataclass
class StrategyCfg:
    top_n: int = 20                      # 持仓只数
    rebalance_days: int = 20             # 调仓间隔（交易日），20 ≈ 一个自然月
    stop_loss: float | None = -0.12      # 个股止损线（相对成本价），None 表示关闭
    hold_buffer: float = 1.0             # 持仓缓冲带倍数：已持仓且排名 < top_n*buffer 则不换出


@dataclass
class CostCfg:
    """交易成本设定，全部按成交金额比例计。"""

    commission: float = 0.00025          # 佣金（双边）
    min_commission: float = 5.0          # 单笔最低佣金（元）
    stamp_duty: float = 0.0005           # 印花税（仅卖出）
    transfer_fee: float = 0.00001        # 过户费（双边）
    slippage: float = 0.0010             # 滑点（买入抬价 / 卖出压价各 10bp）
    lot_size: int = 100                  # 一手 = 100 股


@dataclass
class BacktestCfg:
    initial_capital: float = 1_000_000.0
    start_date: str = "2018-01-01"
    end_date: str = "2026-11-28"
    in_sample: tuple[str, str] = ("2018-01-01", "2022-12-31")
    out_sample: tuple[str, str] = ("2023-01-01", "2026-11-28")
    rf_annual: float = 0.02              # 夏普比率的无风险利率（年化）
    cash_rate: float = 0.02              # 闲置资金年化收益率（货币基金/逆回购），按 252 日计息
    trading_days: int = 252


@dataclass
class Config:
    name: str = "multifactor-hs300"
    universe: UniverseCfg = field(default_factory=UniverseCfg)
    factor: FactorCfg = field(default_factory=FactorCfg)
    timing: TimingCfg = field(default_factory=TimingCfg)
    strategy: StrategyCfg = field(default_factory=StrategyCfg)
    cost: CostCfg = field(default_factory=CostCfg)
    backtest: BacktestCfg = field(default_factory=BacktestCfg)
    benchmarks: list[str] = field(default_factory=lambda: ["sh.000300"])
    data_dir: str = "data/raw"
    output_dir: str = "output"

    # ---------------- 序列化 ----------------
    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def dump(self, path: str | Path) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(
            json.dumps(self.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8"
        )

    @classmethod
    def load(cls, path: str | Path) -> "Config":
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls.from_dict(raw)

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "Config":
        cfg = cls(
            name=raw.get("name", cls.name),
            benchmarks=raw.get("benchmarks", ["sh.000300"]),
            data_dir=raw.get("data_dir", "data/raw"),
            output_dir=raw.get("output_dir", "output"),
        )
        for key, klass in (
            ("universe", UniverseCfg), ("factor", FactorCfg), ("timing", TimingCfg),
            ("strategy", StrategyCfg), ("cost", CostCfg), ("backtest", BacktestCfg),
        ):
            section = raw.get(key) or {}
            base = klass()
            for k, v in section.items():
                if hasattr(base, k):
                    if k in ("in_sample", "out_sample"):
                        v = tuple(v)
                    setattr(base, k, v)
            setattr(cfg, key, base)
        return cfg
