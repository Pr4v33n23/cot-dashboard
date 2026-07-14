# tests/ingest/test_validation.py
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "research"))
import validate_williams as vw  # noqa: E402


def test_compute_ic_perfect_monotonic():
    f = pd.Series(np.arange(100, dtype=float))
    fwd = pd.Series(np.arange(100, dtype=float) * 2)
    assert vw.compute_ic(f, fwd) > 0.99


def test_compute_ic_handles_nans():
    f = pd.Series([1.0, np.nan, 3.0, 4.0, np.nan] * 10)
    fwd = pd.Series(np.arange(50, dtype=float))
    ic = vw.compute_ic(f, fwd)
    assert -1 <= ic <= 1


def test_suggest_weights_normalized_and_nonneg():
    ev = pd.DataFrame({
        "factor": ["f1_commercial", "f2_smart_dumb", "f3_oi_quality",
                   "f4_seasonality", "f5_trend_regime", "f6_momentum_divergence"],
        "horizon_weeks": [8] * 6, "market": ["ALL"] * 6, "split": ["train"] * 6,
        "ic": [0.10, 0.05, -0.02, 0.03, 0.08, 0.0],
        "hit_rate": [0.55] * 6, "n": [1000] * 6,
    })
    w = vw.suggest_weights(ev)
    assert abs(sum(w.values()) - 1.0) < 1e-6
    assert w["f3_oi_quality"] == 0.0
    assert w["f1_commercial"] > w["f2_smart_dumb"]
