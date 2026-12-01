# A 股多因子选股 + 趋势择时量化交易系统（qtrade）

[![tests](https://github.com/lsyyy1128/qtrade-multifactor/actions/workflows/tests.yml/badge.svg)](https://github.com/lsyyy1128/qtrade-multifactor/actions/workflows/tests.yml)

> 量化交易课程分组项目 · 数据接入、策略设计、回测引擎、结果分析与展示
> 全程 Python + pandas 手写实现，**未套用 backtrader / zipline 等现成回测框架**，策略与回测逻辑逐行可解释。

## 团队分工

本仓库按完整小组项目组织，四名成员共同完成数据、策略、回测、分析、报告与汇报：

| 成员 | 主要职责 | 主要交付 |
|---|---|---|
| 成员一 | 策略设计、信号生成、回测引擎、系统集成 | `qtrade/strategy/`、`qtrade/engine/`、`qtrade/cli.py` |
| 成员二 | 数据接入、数据质量、指标与结果输出 | `scripts/download_data.py`、`qtrade/data/`、`qtrade/analytics/` |
| 成员三 | 技术报告、结果复核、图表与结论整理 | 技术报告、结果核对、图表说明 |
| 成员四 | PPT、现场演示、答辩组织 | 汇报材料、演示脚本、答辩分工 |

所有成员均需理解策略规则、回测口径和主要结果，并能解释 AI 辅助使用范围。

## 1. 这个系统做什么

在全 A 股中，每期按流动性筛出可投资池，用「低换手 + 低波动」两个因子打分选出 30 只股票等权持有，
叠加一层沪深 300 趋势择时控制总仓位，月度调仓，逐笔计入佣金、印花税、过户费与滑点，
最后输出净值序列、交易记录、四项核心指标与对比图。

**回测结果（2018-01-01 ~ 2026-11-28，基准沪深 300）**

| 指标 | 策略 | 基准 |
|---|---:|---:|
| 累计收益率 | **+23.76%** | -0.60% |
| 年化收益率 | **+2.52%** | -0.07% |
| 最大回撤 | **-15.70%** | -45.60% |
| 夏普比率 | **0.10** | -0.01 |

一句话结论：**这是一个"少亏型"策略**——下跌年份（2018/2021/2022/2023/2026）全部跑赢基准近 10-29pct，
上涨年份（2019/2020/2024/2025）因择时降仓明显跑输；样本内年化超额 +4.62pct，样本外收敛到 +0.09pct，
但回撤始终只有基准的四成。详见 `output/report.md` 与 `docs/策略章节初稿.md`。

一句话：**在“什么时候该重仓”和“重仓时该买什么”两个问题上分别做量化决策，并与沪深 300 做同口径对比。**

## 结果预览

![策略与基准归一化净值](output/nav_compare.png)

结果文件同时保留在 `output/`。其中 `nav.csv`、`trades.csv`、`metrics.json`、`config_used.json` 与 `configs/final.json` 的 SHA256 已登记在 `data/manifests/output_sha256.sha256`，可用 `python scripts/verify_artifacts.py` 复核。

## 2. 快速开始

仓库公开，直接 clone：**https://github.com/lsyyy1128/qtrade-multifactor**

原始行情约 1 GB，不纳入 Git。首次运行需要先从公开接口下载，并完成价格尺度校准；数据准备完成后，可用一条命令重新运行完整回测。

```bash
# 0) 拿到代码
git clone https://github.com/lsyyy1128/qtrade-multifactor.git
cd qtrade-multifactor

# 1) 环境：Python >= 3.10
pip install -r requirements.txt

# 2) 抓数据（约 5-8 分钟，抓完冻结在 data/raw，之后回测不再联网）
python scripts/download_data.py

# 3) 把后复权价格尺度校准到真实价位，不改变收益率
python scripts/rescale_prices.py

# 4) 跑最终版本回测（约 1-2 分钟，输出到 output/）
python run_backtest.py --config configs/final.json
```

`download_data.py` 抓取的是东方财富公开接口数据。公开接口可能随数据更新而调整复权尺度，因此重新下载后应重新生成并核对 `output/`；本仓库保留的结果文件对应提交时的数据快照。

2026-12-01 已使用原始 `market.pkl` 在本地完整复跑最终版本，复跑净值、交易、指标和配置在统一换行符后与原结果逐字节一致。证据见 `data/manifests/reproduction_check.json`。

输出文件：

| 文件 | 内容 |
|---|---|
| `output/nav.csv` | 每日净值（策略 / 基准 / 回撤 / 仓位），回测唯一结果口径 |
| `output/trades.csv` | 逐笔交易（日期、代码、方向、股数、价格、金额、费用、原因、已实现盈亏） |
| `output/rebalance_log.csv` | 每次调仓的决策快照（目标仓位、目标只数、预估换手、前五大持仓） |
| `output/metrics.json` | 全样本 / 样本内 / 样本外 / 分年度的全部指标（机器可读） |
| `output/nav_compare.png` | 归一化净值对比图（含样本内/外分段、择时买卖点） |
| `output/drawdown.png` `annual_returns.png` `excess_return.png` | 回撤、分年度收益、超额净值 |
| `output/report.md` | 自动生成的结果报告（指标表 + 图表 + 设置 + 局限） |
| `output/data_quality.json` | 数据质量统计（规模 / 覆盖率 / 逐年覆盖 / 异常 / 缺陷），数据说明报告的证据 |

其他命令：

```bash
python run_backtest.py --grid                 # 只做样本内参数网格寻优，最优配置写入 output/grid_best.json
python -m pytest -q                           # 回测契约测试，不依赖完整行情数据
python scripts/verify_artifacts.py            # 校验已提交结果文件的 SHA256
python scripts/experiments.py                 # 策略/参数对照实验（只输出样本内指标）
python scripts/factor_report.py               # 因子 Rank IC / 分组收益检验
python scripts/verify_engine.py               # 引擎自检（未来函数截断检验 + 随机对照 + 向量化复算）
python scripts/data_quality.py                # 数据质量统计（《数据说明与数据质量报告》的数字来源）
python scripts/md_to_docx.py                  # 把 docs/*.md 转成 Word（给成员 3 并报告用）
```

`tests/` 覆盖费用、指标归一化、T+1 成交、涨停不可买、网格样本内约束和 CLI 默认配置。测试不依赖完整行情数据，可在本地直接执行。GitHub Actions 每次提交都会运行同一套测试和结果校验。

## 3. 系统架构（四层分离）

```
┌──────────────────────────────┐
│ 展示层 analytics             │  指标计算 / 绘图 / 报告生成        成员 2
├──────────────────────────────┤
│ 回测层 engine                │  撮合、成本、持仓、净值核算        成员 1
├──────────────────────────────┤
│ 策略层 strategy + factors    │  因子库、因子合成、选股、择时      成员 1
├──────────────────────────────┤
│ 数据层 data                  │  抓取、清洗、面板对齐              成员 2
└──────────────────────────────┘
```

| 模块 | 文件 | 职责 |
|---|---|---|
| 配置 | `qtrade/config.py` | 所有回测设定集中为 dataclass，可 dump/load JSON，保证复现 |
| 数据层 | `qtrade/data/loader.py` | 读 CSV → 日期×代码矩阵；停牌日保持 NaN，不做前向填充 |
| 因子层 | `qtrade/factors/library.py` | 动量、波动、短期反转、低换手；横截面缩尾 + 标准化 |
| 策略层 | `qtrade/strategy/multifactor.py` | 动态股票池、因子合成、目标权重、择时、止损 |
| 回测层 | `qtrade/engine/backtest.py` | 逐日推进：T 收盘决策 → T+1 开盘成交 → 收盘估值 |
| 成本模型 | `qtrade/engine/broker.py` | 佣金（最低 5 元）、印花税、过户费、滑点、100 股整手 |
| 指标 | `qtrade/analytics/metrics.py` | 累计收益、年化、最大回撤、夏普、信息比率 |
| 绘图 | `qtrade/analytics/plots.py` | 净值对比、回撤、分年度、超额净值 |
| 报告 | `qtrade/analytics/report.py` | Markdown 结果报告自动生成 |

## 4. 策略规则卡（一页说清买卖）

| 项目 | 设定 |
|---|---|
| 股票池 | 全 A 股中，过去 60 日平均成交额排名前 300，且上市满 250 个交易日、当日非停牌、日均成交额 ≥ 3000 万 |
| 调仓频率 | 每 20 个交易日（约一个月）一次，信号在 T 日收盘生成，T+1 日开盘成交 |
| 持仓数量 | 30 只，等权，单票权重上限 8% |
| 因子 | 低换手（20 日均换手率取负，权重 0.5）、低波动（60 日波动率取负，权重 0.5） |
| 因子筛选 | 样本内 Rank IC / IC_IR 检验后入池，IC_IR > 0.4 才保留（见 `output/factor_ic.csv`） |
| 因子处理 | 横截面 1% 缩尾 → 标准化 → 加权求和 → 取综合得分前 30 |
| 择时 | 沪深 300 收盘价 > MA60 且 MA60 向上 → 满仓；否则空仓（现金） |
| 止损 | 关闭（实测 -12% 止损把样本内年化从 3.50% 压到 1.56%，回撤几乎不变，见 `docs/策略章节初稿.md` 1.5） |
| 交易成本 | 佣金 0.025%（最低 5 元）、印花税 0.05%（卖出）、过户费 0.001%、滑点 0.1%（单边） |
| 不可成交 | 停牌（当日无 K 线）、涨停（+9.5% 以上）不买入，跌停（-9.5% 以下）不卖出 |
| 样本划分 | 样本内 2018-01-01 ~ 2022-12-31（用于定参数）；样本外 2023-01-01 ~ 2026-11-28（只跑一次） |
| 闲置资金 | 空仓资金按年化 2% 计息 |

完整版见 `docs/策略规则卡.md`。

## 5. 防未来函数的三条硬约束

1. **时间顺序**：信号只用 T 日及以前的数据，成交价用 T+1 日开盘价（引擎 `_execute_open` 显式实现）。
2. **数据口径**：停牌日价格为 NaN，绝不前向填充；因子全部用 `rolling` / `shift` 向后看，无中心化窗口。
3. **参数纪律**：所有参数只在样本内确定，样本外区间在最终版本之前不做任何调参（`scripts/verify_engine.py` 会做一次随机打乱的对照检验）。

## 6. 数据来源与口径

| 项 | 说明 |
|---|---|
| 来源 | 东方财富公开行情接口（免费，无需 token），抓取脚本见 `scripts/download_data.py` |
| 频率 | 日频 |
| 复权 | 后复权（fqt=2）：保证送转/分红后价格连续、不出现负价，收益可直接复算 |
| 股票数 | 约 5000 只（已剔除 ST、退市、北交所） |
| 时间范围 | 2015-01-05 ~ 2026-11-27（2015-2017 用于因子预热，回测从 2018 开始） |
| 基准 | 沪深 300 价格指数（sh.000300）；另附中证 500 供讨论 |

数据缓存与复现：

- 原始 CSV 写入 `data/raw/`，面板缓存写入 `data/processed/market.pkl`，两者均不入库。
- 回测优先读取 `market.pkl`；若该缓存存在，可不重新联网即可重复运行同一份冻结数据。
- 重新抓取数据后必须执行 `scripts/rescale_prices.py`，再运行最终回测。
- 数据源、抓取区间、复权方式与质量统计详见 `docs/数据说明与数据质量报告.md`。

## 7. 参考与边界（借鉴了什么、没抄什么）

设计上参考了以下开源项目的**架构思路**，代码全部自行实现：

| 参考对象 | 借鉴的点 | 本项目做法 |
|---|---|---|
| backtrader / zipline | “数据 → 策略 → 撮合 → 分析”四段式分层、事件驱动的逐日推进 | 用 dataclass + 显式逐日循环重写，无框架依赖 |
| Microsoft Qlib | 因子表达式与横截面标准化的处理范式 | 自行实现缩尾/标准化/合成，未使用 Qlib 代码 |
| quantstats | 指标口径（累计/年化/回撤/夏普）与净值报告组织方式 | 用 pandas 自行实现指标函数 |
| Vibe-Trading / TradingAgents | “因子工厂 + 多智能体”的分层思想 | 仅借鉴“因子与引擎解耦、可插拔”的思想，未使用其代码 |

> 本项目未复制任何仓库的源码；所有模块由小组成员编写，AI 辅助部分已在技术报告“AI 辅助说明”一节列明。

## 8. 已知局限

1. **ST 与停牌状态**：免费接口不含逐日 ST 标记与停牌原因，本版用“清单剔除当前 ST + 当日无 K 线视为不可交易”近似。
2. **基准口径**：基准为沪深 300 价格指数（不含分红），而个股为后复权（含分红），因此超额收益中含约 2%/年的分红差；
   报告的“结论”部分同时给出与等权组合的对照，用于剥离这一口径差。
3. **涨跌停撮合**：用当日涨跌幅 ±9.5% 近似判断能否成交，未处理一字板排队。
4. **参数**：由样本内网格搜索确定，存在过拟合风险；样本外仅验证一次，区间约 3 年，统计显著性有限。
5. **公开接口复现**：行情数据不随仓库提交。相同代码、配置和冻结数据可重复运行；重新抓取公开数据后，复权尺度变化可能造成小幅结果差异。

## 9. 目录结构

```
quant-multifactor/
├─ run_backtest.py            # 一条命令入口
├─ requirements.txt
├─ configs/                   # final.json（最终版本）/ best.json（寻优结果）/ base.json（早期基线）
├─ scripts/                   # 数据抓取、因子检验、对照实验、引擎自检
├─ qtrade/
│  ├─ config.py
│  ├─ data/loader.py
│  ├─ factors/library.py
│  ├─ strategy/multifactor.py
│  ├─ engine/{backtest.py,broker.py}
│  ├─ analytics/{metrics.py,plots.py,report.py,factor_test.py}
│  └─ cli.py
├─ data/                      # raw（抓取产物）/ processed（面板缓存，均不入库）
├─ output/                    # 回测产物（保留入库，作为结果证据）
└─ docs/                      # 数据说明与数据质量报告、策略规则卡、回测配置说明、策略章节初稿、工作计划、总交付报告（各含 .md 与 .docx）
```
