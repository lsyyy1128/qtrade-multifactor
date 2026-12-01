from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from qtrade.config import Config, FactorCfg
from qtrade.factors.library import composite_score
from qtrade.strategy.multifactor import MultiFactorStrategy


def test_continuous_direction_exposure_is_bounded() -> None:
    strategy = MultiFactorStrategy.__new__(MultiFactorStrategy)
    strategy.cfg = Config()
    strategy.cfg.timing.mode = "continuous"
    strategy.cfg.timing.neutral_exposure = 0.25
    strategy.cfg.timing.trend_tilt = 0.8
    strategy.cfg.timing.min_exposure = 0.0
    strategy.cfg.timing.max_exposure = 1.0
    strategy.cfg.timing.vol_target = 0.15
    strategy.trend_score = pd.Series([-1.0, 0.0, 1.0])
    strategy.realized_vol = pd.Series([0.10, 0.20, 0.30])

    exposures = [strategy.exposure_at(i) for i in range(3)]

    assert exposures[0] == 0.0
    assert 0.0 < exposures[1] < 0.25
    assert 0.25 < exposures[2] <= 1.0


def test_orthogonalization_changes_collinear_factor_score() -> None:
    index = [f"sh.{i:06d}" for i in range(40)]
    first = pd.Series(np.linspace(-1.0, 1.0, len(index)), index=index)
    second = first + pd.Series(
        np.linspace(-0.05, 0.05, len(index)),
        index=index,
    )
    panels = {
        "low_vol": pd.DataFrame([first], columns=index),
        "turnover": pd.DataFrame([second], columns=index),
    }
    eligible = pd.Series(True, index=index)
    plain = FactorCfg(
        momentum=0.0,
        low_vol=0.5,
        value=0.0,
        turnover=0.5,
        orthogonalize=False,
    )
    orthogonal = FactorCfg(
        momentum=0.0,
        low_vol=0.5,
        value=0.0,
        turnover=0.5,
        orthogonalize=True,
    )

    plain_score = composite_score(panels, 0, plain, eligible)
    orthogonal_score = composite_score(panels, 0, orthogonal, eligible)

    assert not plain_score.equals(orthogonal_score)
    assert orthogonal_score.notna().sum() == len(index)


def test_unknown_direction_mode_is_rejected() -> None:
    strategy = MultiFactorStrategy.__new__(MultiFactorStrategy)
    strategy.cfg = Config()
    strategy.cfg.timing.mode = "unsupported"

    with pytest.raises(ValueError, match="未知择时模式"):
        strategy.exposure_at(0)
