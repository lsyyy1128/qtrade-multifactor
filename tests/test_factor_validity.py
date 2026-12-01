from __future__ import annotations

import numpy as np
import pandas as pd

from qtrade.config import FactorCfg
from qtrade.factors.library import composite_score


def test_zero_weight_momentum_does_not_remove_eligible_stocks() -> None:
    index = [f"sh.{i:06d}" for i in range(20)]
    low_vol = pd.DataFrame([np.linspace(-1.0, -0.1, len(index))], columns=index)
    turnover = pd.DataFrame([np.linspace(-1.0, -0.1, len(index))], columns=index)
    momentum = pd.DataFrame([[np.nan] * len(index)], columns=index)
    panels = {
        "low_vol": low_vol,
        "turnover": turnover,
        "mom_short": momentum,
        "mom_long": momentum,
    }
    cfg = FactorCfg(momentum=0.0, low_vol=0.5, value=0.0, turnover=0.5)
    eligible = pd.Series(True, index=index)

    score = composite_score(panels, 0, cfg, eligible)

    assert score.notna().sum() == len(index)
