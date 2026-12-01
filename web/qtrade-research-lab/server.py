"""Offline web server and recomputation API for QTrade Research Lab.

The site remains usable when index.html is opened directly. When this server is
running, the same scenario engine executes in Python and the browser calls it
through /api/run.
"""

from __future__ import annotations

import argparse
import json
import math
import mimetypes
import statistics
import threading
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse


ROOT = Path(__file__).resolve().parent
DATA_PATH = ROOT / "assets" / "site-data.json"
TRADING_DAYS = 252
BASE_CASH_RATE = 0.02
BASE_MIN_COMMISSION = 5.0
BASE_TRANSFER_FEE = 0.00001
BASE_STAMP_DUTY = 0.0005
BASE_SLIPPAGE = 0.001

_DATA_LOCK = threading.Lock()
_DATA: dict[str, Any] | None = None


def load_data() -> dict[str, Any]:
    global _DATA
    with _DATA_LOCK:
        if _DATA is None:
            _DATA = json.loads(DATA_PATH.read_text(encoding="utf-8"))
        return _DATA


def nav_rows(data: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    for item in data["nav"]:
        rows.append(
            {
                "date": item[0],
                "strategy": float(item[1]),
                "benchmark": float(item[2]),
                "strategyDd": float(item[3]),
                "benchmarkDd": float(item[4]),
                "exposure": float(item[5]),
            }
        )
    return rows


def mean(values: list[float]) -> float:
    return sum(values) / max(1, len(values))


def std(values: list[float]) -> float:
    if len(values) < 2:
        return 0.0
    return statistics.stdev(values)


def drawdown_series(values: list[float]) -> list[float]:
    peak = -math.inf
    output = []
    for value in values:
        peak = max(peak, value)
        output.append(value / peak - 1.0)
    return output


def yearly_returns(rows: list[dict[str, Any]]) -> list[dict[str, float | str]]:
    groups: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        groups.setdefault(row["date"][:4], []).append(row)
    output = []
    for year in sorted(groups):
        group = groups[year]
        strategy = group[-1]["strategy"] / group[0]["strategy"] - 1.0
        benchmark = group[-1]["benchmark"] / group[0]["benchmark"] - 1.0
        output.append(
            {
                "year": year,
                "strategy": strategy,
                "benchmark": benchmark,
                "excess": strategy - benchmark,
            }
        )
    return output


def compute_metrics(rows: list[dict[str, Any]], risk_free_rate: float) -> dict[str, Any]:
    strategy = [row["strategy"] for row in rows]
    benchmark = [row["benchmark"] for row in rows]
    dates = [row["date"] for row in rows]
    strategy_returns = [
        strategy[index] / strategy[index - 1] - 1.0 for index in range(1, len(strategy))
    ]
    benchmark_returns = [
        benchmark[index] / benchmark[index - 1] - 1.0
        for index in range(1, len(benchmark))
    ]
    strategy_dd = drawdown_series(strategy)
    benchmark_dd = drawdown_series(benchmark)
    n = len(strategy)
    total_return = strategy[-1] / strategy[0] - 1.0
    benchmark_total = benchmark[-1] / benchmark[0] - 1.0
    cagr = (strategy[-1] / strategy[0]) ** (TRADING_DAYS / max(1, n - 1)) - 1.0
    benchmark_cagr = (
        (benchmark[-1] / benchmark[0]) ** (TRADING_DAYS / max(1, n - 1)) - 1.0
    )
    strategy_vol = std(strategy_returns) * math.sqrt(TRADING_DAYS)
    benchmark_vol = std(benchmark_returns) * math.sqrt(TRADING_DAYS)
    excess_returns = [
        strategy_returns[index] - benchmark_returns[index]
        for index in range(len(strategy_returns))
    ]
    daily_rf = risk_free_rate / TRADING_DAYS
    sharpe = (
        ((mean(strategy_returns) - daily_rf) / std(strategy_returns))
        * math.sqrt(TRADING_DAYS)
        if std(strategy_returns) > 0
        else math.nan
    )
    benchmark_sharpe = (
        ((mean(benchmark_returns) - daily_rf) / std(benchmark_returns))
        * math.sqrt(TRADING_DAYS)
        if std(benchmark_returns) > 0
        else math.nan
    )
    information_ratio = (
        (mean(excess_returns) / std(excess_returns)) * math.sqrt(TRADING_DAYS)
        if std(excess_returns) > 0
        else math.nan
    )
    trough_index = min(range(n), key=lambda index: strategy_dd[index])
    peak_index = max(range(trough_index + 1), key=lambda index: strategy[index])
    max_drawdown = strategy_dd[trough_index]
    benchmark_trough = min(range(n), key=lambda index: benchmark_dd[index])
    return {
        "totalReturn": total_return,
        "benchmarkTotal": benchmark_total,
        "excessTotal": total_return - benchmark_total,
        "cagr": cagr,
        "benchmarkCagr": benchmark_cagr,
        "excessCagr": cagr - benchmark_cagr,
        "annualVol": strategy_vol,
        "benchmarkVol": benchmark_vol,
        "maxDrawdown": max_drawdown,
        "benchmarkDrawdown": benchmark_dd[benchmark_trough],
        "sharpe": sharpe,
        "benchmarkSharpe": benchmark_sharpe,
        "informationRatio": information_ratio,
        "calmar": cagr / abs(max_drawdown) if max_drawdown < 0 else math.nan,
        "drawdownPeakDate": dates[peak_index],
        "drawdownTroughDate": dates[trough_index],
        "days": n,
        "start": dates[0],
        "end": dates[-1],
        "strategy": strategy,
        "benchmark": benchmark,
        "strategyDd": strategy_dd,
        "benchmarkDd": benchmark_dd,
        "dates": dates,
        "yearly": yearly_returns(rows),
    }


def validate_config(config: dict[str, Any]) -> dict[str, Any]:
    normalized = {
        "startDate": str(config.get("startDate", "")),
        "endDate": str(config.get("endDate", "")),
        "initialCapital": float(config.get("initialCapital", 0)),
        "slippageBps": float(config.get("slippageBps", -1)),
        "commissionBps": float(config.get("commissionBps", -1)),
        "cashRate": float(config.get("cashRate", 999)),
        "exposureScale": float(config.get("exposureScale", 0)),
        "showBenchmark": bool(config.get("showBenchmark", True)),
    }
    if not normalized["startDate"] or not normalized["endDate"]:
        raise ValueError("请选择完整的开始和结束日期。")
    if normalized["startDate"] >= normalized["endDate"]:
        raise ValueError("开始日期必须早于结束日期。")
    if normalized["startDate"] < "2018-01-02" or normalized["endDate"] > "2026-11-27":
        raise ValueError("回测日期必须位于 2018-01-02 至 2026-11-27。")
    if not 10_000 <= normalized["initialCapital"] <= 10_000_000_000:
        raise ValueError("初始资金必须位于 10,000 至 10,000,000,000 元。")
    if not 0 <= normalized["slippageBps"] <= 100:
        raise ValueError("单边滑点必须位于 0—100bp。")
    if not 0 <= normalized["commissionBps"] <= 50:
        raise ValueError("佣金必须位于 0—50bp。")
    if not -5 <= normalized["cashRate"] <= 20:
        raise ValueError("现金收益率必须位于 -5%—20%。")
    if not 0.5 <= normalized["exposureScale"] <= 1.5:
        raise ValueError("仓位缩放必须位于 0.50—1.50 倍。")
    return normalized


def scenario_cost_delta(trade: dict[str, Any], config: dict[str, Any]) -> float:
    if (
        abs(config["initialCapital"] - 1_000_000) < 1e-8
        and abs(config["slippageBps"] - 10) < 1e-8
        and abs(config["commissionBps"] - 2.5) < 1e-8
    ):
        return 0.0
    capital_scale = config["initialCapital"] / 1_000_000
    amount = float(trade["amount"]) * capital_scale
    commission = max(BASE_MIN_COMMISSION, amount * config["commissionBps"] / 10_000)
    transfer = amount * BASE_TRANSFER_FEE
    stamp = amount * BASE_STAMP_DUTY if trade["side"] == "sell" else 0.0
    slippage_delta = amount * (config["slippageBps"] / 10_000 - BASE_SLIPPAGE)
    scenario_fee = commission + transfer + stamp + slippage_delta
    baseline_scaled = float(trade["fee"]) * capital_scale
    return scenario_fee - baseline_scaled


def run_scenario(config: dict[str, Any]) -> dict[str, Any]:
    data = load_data()
    base_rows = [
        row
        for row in nav_rows(data)
        if config["startDate"] <= row["date"] <= config["endDate"]
    ]
    if len(base_rows) < 60:
        raise ValueError("所选区间少于 60 个交易日，无法形成有效的风险指标。")

    start, end = base_rows[0]["date"], base_rows[-1]["date"]
    cost_by_date: dict[str, float] = {}
    selected_trades = [
        trade for trade in data["trades"] if start <= trade["date"] <= end
    ]
    for trade in selected_trades:
        delta = scenario_cost_delta(trade, config)
        cost_by_date[trade["date"]] = cost_by_date.get(trade["date"], 0.0) + delta

    exposure_scale = config["exposureScale"]
    cash_daily = config["cashRate"] / 100 / TRADING_DAYS
    use_baseline_path = (
        abs(exposure_scale - 1.0) < 1e-10 and abs(config["cashRate"] - 2.0) < 1e-10
    )
    nav = 1.0
    previous_exposure = base_rows[0]["exposure"]
    result_rows: list[dict[str, Any]] = []
    cumulative_extra_cost = 0.0

    for index, row in enumerate(base_rows):
        effective_exposure = row["exposure"]
        if index > 0:
            base_return = base_rows[index]["strategy"] / base_rows[index - 1]["strategy"] - 1
            scenario_return = base_return
            if not use_baseline_path:
                base_cash = BASE_CASH_RATE / TRADING_DAYS * (1 - previous_exposure)
                risky_return = (
                    (base_return - base_cash) / previous_exposure
                    if previous_exposure > 1e-8
                    else 0.0
                )
                effective_exposure = min(1.0, max(0.0, previous_exposure * exposure_scale))
                scenario_return = risky_return * effective_exposure + cash_daily * (
                    1 - effective_exposure
                )
            nav *= 1 + scenario_return
        extra_cost = cost_by_date.get(row["date"], 0.0)
        if extra_cost:
            cumulative_extra_cost += extra_cost
            denominator = max(1.0, config["initialCapital"] * nav)
            nav *= max(0.01, 1 - extra_cost / denominator)
        result_rows.append(
            {
                "date": row["date"],
                "strategy": nav,
                "benchmark": row["benchmark"],
                "strategyDd": 0.0,
                "benchmarkDd": 0.0,
                "exposure": row["exposure"] if use_baseline_path else effective_exposure,
            }
        )
        previous_exposure = row["exposure"]

    benchmark_base = base_rows[0]["benchmark"]
    for row in result_rows:
        row["benchmark"] /= benchmark_base
    strategy_dd = drawdown_series([row["strategy"] for row in result_rows])
    benchmark_dd = drawdown_series([row["benchmark"] for row in result_rows])
    for index, row in enumerate(result_rows):
        row["strategyDd"] = strategy_dd[index]
        row["benchmarkDd"] = benchmark_dd[index]

    metrics = compute_metrics(result_rows, config["cashRate"] / 100)
    return {
        "engine": "Python 本地内核",
        "config": config,
        "rows": result_rows,
        "metrics": metrics,
        "trades": selected_trades,
        "extraCost": cumulative_extra_cost,
        "endingCapital": config["initialCapital"] * result_rows[-1]["strategy"],
    }


class ResearchLabHandler(BaseHTTPRequestHandler):
    server_version = "QTradeLab/1.0"

    def log_message(self, fmt: str, *args: Any) -> None:
        print(f"[web] {self.address_string()} {fmt % args}")

    def end_headers(self) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def send_json(self, payload: Any, status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        if path == "/api/health":
            self.send_json(
                {
                    "status": "ok",
                    "engine": "Python standard library",
                    "dataGeneratedAt": load_data()["generatedAt"],
                }
            )
            return
        if path == "/":
            self.serve_file(ROOT / "index.html")
            return
        relative = path.lstrip("/")
        target = (ROOT / relative).resolve()
        try:
            target.relative_to(ROOT)
        except ValueError:
            self.send_error(HTTPStatus.FORBIDDEN)
            return
        if target.is_dir():
            target = target / "index.html"
        self.serve_file(target)

    def do_POST(self) -> None:
        if urlparse(self.path).path != "/api/run":
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > 1_000_000:
                raise ValueError("请求体为空或过大。")
            raw = self.rfile.read(length)
            config = validate_config(json.loads(raw.decode("utf-8")))
            result = run_scenario(config)
            self.send_json(result)
        except (ValueError, TypeError, KeyError, json.JSONDecodeError) as error:
            self.send_json({"error": str(error)}, HTTPStatus.BAD_REQUEST)
        except Exception as error:  # Keep a useful error in the UI instead of dropping connection.
            print(f"[api] {error!r}")
            self.send_json(
                {"error": "计算引擎发生未预期错误，请检查服务器日志。"},
                HTTPStatus.INTERNAL_SERVER_ERROR,
            )

    def serve_file(self, path: Path) -> None:
        if not path.exists() or not path.is_file():
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        try:
            payload = path.read_bytes()
        except OSError:
            self.send_error(HTTPStatus.INTERNAL_SERVER_ERROR)
            return
        mime, _ = mimetypes.guess_type(path.name)
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", (mime or "application/octet-stream") + "; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


def main() -> None:
    parser = argparse.ArgumentParser(description="QTrade Research Lab")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), ResearchLabHandler)
    url = f"http://127.0.0.1:{args.port}/"
    print(f"QTrade Research Lab: {url}")
    print("Press Ctrl+C to stop.")
    if not args.no_browser:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
