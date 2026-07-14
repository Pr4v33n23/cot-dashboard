# tests/ingest/test_williams.py
"""Williams composite bias engine tests — synthetic frames with known extremes."""
import numpy as np
import pandas as pd
import pytest

from ingest import williams


def _frame(n=900, market_type="physical", seed=7):
    """Synthetic daily frame with all columns the engine consumes."""
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2020-01-01", periods=n)
    close = 100 + np.cumsum(rng.normal(0, 0.5, n))
    df = pd.DataFrame({
        "date": dates, "close": close,
        "high": close + 1, "low": close - 1,
        "open_interest": np.full(n, 100_000.0),
        "net_commercials": np.zeros(n),
        "mm_long": np.full(n, 30_000.0), "mm_short": np.full(n, 30_000.0),
        "nr_long": np.full(n, 10_000.0), "nr_short": np.full(n, 10_000.0),
        "lf_long": np.full(n, 30_000.0), "lf_short": np.full(n, 30_000.0),
        "am_long": np.full(n, 30_000.0), "am_short": np.full(n, 30_000.0),
        "cot_index_comm": np.full(n, 50.0),
        "sma_fast": close, "sma_slow": close,
        "regime_label": "ranging",
        "regime_proba": [[0.7, 0.1, 0.1, 0.1]] * n,
        "comm_spec_divergence": 0, "am_lf_divergence": 0,
        "market_type": market_type,
    })
    return df


class TestF1Commercial:
    def test_extreme_commercial_buying_is_bullish(self):
        df = _frame()
        # ramp commercials from deep short to record long
        df["net_commercials"] = np.linspace(-50_000, 50_000, len(df))
        df["cot_index_comm"] = np.linspace(0, 100, len(df))
        f1 = williams.factor_commercial(df)
        assert f1.iloc[-1] > 0.8

    def test_extreme_commercial_selling_is_bearish(self):
        df = _frame()
        df["net_commercials"] = np.linspace(50_000, -50_000, len(df))
        df["cot_index_comm"] = np.linspace(100, 0, len(df))
        f1 = williams.factor_commercial(df)
        assert f1.iloc[-1] < -0.8

    def test_bounded(self):
        df = _frame()
        df["net_commercials"] = np.random.default_rng(0).normal(0, 20_000, len(df))
        f1 = williams.factor_commercial(df)
        assert f1.dropna().between(-1, 1).all()


class TestF2SmartDumb:
    def test_commercials_max_specs_min_is_bullish(self):
        df = _frame()
        df["net_commercials"] = np.linspace(-50_000, 50_000, len(df))
        df["mm_long"] = np.linspace(60_000, 10_000, len(df))   # specs dumping
        df["nr_long"] = np.linspace(20_000, 2_000, len(df))
        f2 = williams.factor_smart_dumb(df)
        assert f2.iloc[-1] > 0.5

    def test_financial_uses_lf_as_dumb_side(self):
        df = _frame(market_type="financial")
        df["net_commercials"] = np.linspace(-50_000, 50_000, len(df))  # dealer net
        df["lf_long"] = np.linspace(60_000, 10_000, len(df))
        f2 = williams.factor_smart_dumb(df)
        assert f2.iloc[-1] > 0.3


class TestF3OIQuality:
    def test_oi_rising_commercials_accumulating_is_bullish(self):
        df = _frame()
        df["open_interest"] = np.linspace(100_000, 160_000, len(df))
        df["net_commercials"] = np.linspace(0, 40_000, len(df))
        f3 = williams.factor_oi_quality(df)
        assert f3.iloc[-1] > 0.2

    def test_oi_rising_spec_chase_is_bearish_for_crowd_direction(self):
        df = _frame()
        df["open_interest"] = np.linspace(100_000, 160_000, len(df))
        # specs pile in long much faster than commercials move
        df["mm_long"] = np.linspace(30_000, 90_000, len(df))
        df["net_commercials"] = np.linspace(0, -2_000, len(df))
        f3 = williams.factor_oi_quality(df)
        assert f3.iloc[-1] < 0

    def test_oi_collapse_pulls_toward_zero(self):
        df = _frame()
        oi = np.full(len(df), 150_000.0)
        oi[-40:] = np.linspace(150_000, 80_000, 40)  # sharp liquidation
        df["open_interest"] = oi
        df["net_commercials"] = np.linspace(0, 40_000, len(df))
        f3 = williams.factor_oi_quality(df)
        assert abs(f3.iloc[-1]) < 0.3
