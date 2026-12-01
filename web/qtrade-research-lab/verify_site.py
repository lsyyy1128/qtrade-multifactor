"""研究台冻结数据与本地计算引擎的快速校验。"""

from __future__ import annotations

import json
import math
from pathlib import Path

from server import load_data, run_scenario, validate_config


ROOT = Path(__file__).resolve().parent


def close(actual: float, expected: float, tolerance: float = 1e-7) -> bool:
    return abs(actual - expected) <= tolerance


def main() -> None:
    data = load_data()
    assert Path(ROOT / "index.html").is_file()
    assert Path(ROOT / "assets" / "app.js").is_file()
    assert Path(ROOT / "assets" / "styles.css").is_file()
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    for forbidden in ("礼物", "吉普赛", "gift", "gypsy"):
        assert forbidden.lower() not in html.lower()
    assert len(data["nav"]) == 2160
    assert len(data["trades"]) == 1657
    assert len(data["rebalances"]) == 108
    assert len(data["experiments"]) == 11

    config = validate_config(
        {
            "startDate": "2018-01-02",
            "endDate": "2026-11-27",
            "initialCapital": 1_000_000,
            "slippageBps": 10,
            "commissionBps": 2.5,
            "cashRate": 2,
            "exposureScale": 1,
            "showBenchmark": True,
        }
    )
    result = run_scenario(config)
    frozen = data["metrics"]["full"]
    assert result["metrics"]["days"] == 2160
    assert close(result["metrics"]["totalReturn"], frozen["strategy"]["total_return"], 1e-8)
    assert close(result["metrics"]["cagr"], frozen["strategy"]["cagr"], 1e-8)
    assert close(
        result["metrics"]["maxDrawdown"], frozen["strategy"]["max_drawdown"], 1e-8
    )
    assert close(result["metrics"]["sharpe"], frozen["strategy"]["sharpe"], 1e-8)
    assert close(result["extraCost"], 0.0, 1e-8)

    stressed = validate_config(
        {
            "startDate": "2023-01-03",
            "endDate": "2026-11-27",
            "initialCapital": 500_000,
            "slippageBps": 20,
            "commissionBps": 3,
            "cashRate": 1.5,
            "exposureScale": 0.8,
            "showBenchmark": True,
        }
    )
    stressed_result = run_scenario(stressed)
    assert stressed_result["metrics"]["days"] == 945
    assert len(stressed_result["trades"]) > 0
    assert math.isfinite(stressed_result["metrics"]["sharpe"])
    assert stressed_result["extraCost"] >= 0

    try:
        validate_config({**config, "slippageBps": 101})
    except ValueError:
        pass
    else:
        raise AssertionError("Invalid slippage must be rejected")

    evidence_files = [
        "nav.csv",
        "trades.csv",
        "metrics.json",
        "factor_ic.csv",
        "verify_log.txt",
    ]
    for filename in evidence_files:
        assert (ROOT / "downloads" / filename).is_file()

    print(
        json.dumps(
            {
                "status": "ok",
                "navRows": len(data["nav"]),
                "trades": len(data["trades"]),
                "baselineMatch": True,
                "stressedScenario": {
                    "days": stressed_result["metrics"]["days"],
                    "totalReturn": stressed_result["metrics"]["totalReturn"],
                    "maxDrawdown": stressed_result["metrics"]["maxDrawdown"],
                    "extraCost": stressed_result["extraCost"],
                },
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
