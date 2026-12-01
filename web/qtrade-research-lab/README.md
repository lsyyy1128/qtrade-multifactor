# 多因子选股与趋势择时量化研究台

A 股多因子策略研究台。网站围绕真实回测输出组织策略逻辑、因子证据、参数实验、样本内外检验与数据追溯，并提供可重新计算的区间、资本、成本与仓位情景。

在线地址：`https://lsyyy1128.github.io/qtrade-multifactor/`

## 运行

最简单的离线方式：

1. 双击 `index.html`。
2. 页面使用内置的浏览器计算引擎，不需要联网。

推荐方式：

```powershell
python server.py
```

或双击 `start.bat` / 在 PowerShell 中运行：

```powershell
.\start.ps1
```

浏览器打开 `http://127.0.0.1:8765/`。服务只监听本机地址，不会上传数据。

可先运行内置检查：

```powershell
python verify_site.py
```

## 数据与计算

- 市场数据：东方财富公开行情，A 股日频，后复权。
- 冻结区间：2018-01-02 至 2026-11-27。
- 策略基线：低换手 0.5 + 低波动 0.5，动态流动性前 300 股，选前 30 只等权，沪深 300 MA60 趋势择时。
- 回测内核：`qtrade` Python 项目，逐日推进、T 日收盘决策、T+1 日开盘成交。
- 网站实验台：基于冻结的 2,160 日净值、1,657 笔成交与费用记录，重新计算所选日期区间、初始资本、最低佣金、佣金、滑点、现金收益率、仓位缩放和回撤指标。
- 增强研究：展示 11 组策略实验、正交化前后 IC、VIF、年度稳定性、成本压力、CAPM 归因和 Bootstrap。
- 因子权重与调仓周期的独立实验由冻结的 `experiments_is.csv` 与 `grid_results.csv` 展示；完整重跑因子排序可使用上游仓库的 Python CLI。

网站不会在运行时访问行情接口，因此断网、更换设备或隔日演示均可运行。

## 目录

```text
qtrade-research-lab/
├─ index.html
├─ server.py
├─ start.bat
├─ start.ps1
├─ assets/
│  ├─ styles.css
│  ├─ app.js
│  ├─ site-data.js
│  └─ site-data.json
└─ downloads/
   ├─ nav.csv
   ├─ trades.csv
   ├─ rebalance_log.csv
   ├─ metrics.json
   ├─ factor_ic.csv
   ├─ factor_quantiles.csv
   ├─ experiments_is.csv
   ├─ grid_results.csv
   ├─ data_quality.json
   ├─ config_used.json
   └─ verify_log.txt
```

## API

运行 `server.py` 后：

- `GET /api/health`
- `POST /api/run`

请求示例：

```json
{
  "startDate": "2023-01-03",
  "endDate": "2026-11-27",
  "initialCapital": 1000000,
  "slippageBps": 10,
  "commissionBps": 2.5,
  "cashRate": 2,
  "exposureScale": 1,
  "showBenchmark": true
}
```

服务端只使用 Python 标准库，不需要额外安装依赖。浏览器无法调用服务端时会自动切换到本地计算引擎。

## 上游项目

完整策略、回测、数据抓取和验证代码：

`https://github.com/lsyyy1128/qtrade-multifactor`

无法访问 GitHub 网页时，可使用完整仓库 ZIP：

`https://codeload.github.com/lsyyy1128/qtrade-multifactor/zip/refs/heads/main`
