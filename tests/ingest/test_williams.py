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


class TestF4Seasonality:
    def test_prior_years_only_no_lookahead(self):
        # Two identical years of a strongly seasonal price; year-1 rows must
        # have NaN/0 seasonal factor (no prior years), year-2 rows non-null.
        df = _frame(n=520)
        t = np.arange(520)
        df["close"] = 100 + 10 * np.sin(2 * np.pi * t / 260)
        f4 = williams.factor_seasonality(df)
        first_year = f4.iloc[:260]
        assert (first_year.fillna(0) == 0).all()
        assert f4.iloc[300:500].abs().max() > 0


class TestF5TrendRegime:
    def test_uptrend_positive(self):
        df = _frame()
        df["close"] = np.linspace(100, 200, len(df))
        df["sma_fast"] = df["close"] * 0.99
        df["sma_slow"] = df["close"] * 0.97
        f5 = williams.factor_trend_regime(df)
        assert f5.iloc[-1] > 0.5

    def test_downtrend_negative(self):
        df = _frame()
        df["close"] = np.linspace(200, 100, len(df))
        df["sma_fast"] = df["close"] * 1.01
        df["sma_slow"] = df["close"] * 1.03
        f5 = williams.factor_trend_regime(df)
        assert f5.iloc[-1] < -0.5


class TestF6MomentumDivergence:
    def test_fast_commercial_buildup_positive(self):
        df = _frame()
        ci = np.full(len(df), 50.0)
        ci[-30:] = np.linspace(50, 95, 30)
        df["cot_index_comm"] = ci
        nc = np.zeros(len(df))
        nc[-30:] = np.linspace(0, 30_000, 30)
        df["net_commercials"] = nc
        df["comm_spec_divergence"] = 4
        f6 = williams.factor_momentum_divergence(df)
        assert f6.iloc[-1] > 0.3


class TestComposite:
    def test_score_bounded_and_labeled(self):
        df = _frame()
        out = williams.annotate_williams(df)
        assert "wb_score" in out and "wb_label" in out and "wb_confidence" in out
        s = out["wb_score"].dropna()
        assert s.between(-100, 100).all()
        assert williams.score_label(75) == "strong bullish bias"
        assert williams.score_label(-30) == "bearish bias"
        assert williams.score_label(0) == "neutral"

    def test_all_bullish_factors_give_high_score(self):
        df = _frame()
        df["net_commercials"] = np.linspace(-50_000, 50_000, len(df))
        df["cot_index_comm"] = np.linspace(0, 100, len(df))
        df["mm_long"] = np.linspace(60_000, 10_000, len(df))
        df["open_interest"] = np.linspace(100_000, 160_000, len(df))
        df["close"] = np.linspace(100, 200, len(df))
        df["sma_fast"] = df["close"] * 0.99
        df["sma_slow"] = df["close"] * 0.97
        out = williams.annotate_williams(df)
        assert out["wb_score"].iloc[-1] > 40

    def test_confidence_degrades_on_short_history(self):
        out = williams.annotate_williams(_frame(n=300))
        assert out["wb_confidence"].iloc[-1] <= 0.7

    def test_ranging_regime_amplifies_cot_factors(self):
        df_r = _frame()
        df_t = _frame()
        for d in (df_r, df_t):
            d["net_commercials"] = np.linspace(-50_000, 50_000, len(d))
            d["cot_index_comm"] = np.linspace(0, 100, len(d))
        df_r["regime_label"] = "ranging"
        df_t["regime_label"] = "trending"
        df_t["regime_proba"] = [[0.9, 0.05, 0.03, 0.02]] * len(df_t)
        # trending regime fighting a bullish COT score (downtrend)
        df_t["close"] = np.linspace(200, 100, len(df_t))
        df_t["sma_fast"] = df_t["close"] * 1.01
        df_t["sma_slow"] = df_t["close"] * 1.03
        s_r = williams.annotate_williams(df_r)["wb_score"].iloc[-1]
        s_t = williams.annotate_williams(df_t)["wb_score"].iloc[-1]
        assert s_r > s_t


class TestBundleIntegration:
    def test_apply_events_to_summary(self):
        from ingest import events
        ann = {"GC": williams.annotate_williams(_frame(seed=3))}
        cal = events.build_calendar()
        summary = williams.bias_summary(ann)
        out = williams.apply_event_context(summary, cal)
        assert "next_event" in out.columns
        row = out.iloc[0]
        assert row["wb_confidence"] <= summary.iloc[0]["wb_confidence"]


class TestBiasSummary:
    def test_one_row_per_symbol(self):
        ann = {"AA": williams.annotate_williams(_frame(seed=1)),
               "BB": williams.annotate_williams(_frame(seed=2))}
        summary = williams.bias_summary(ann)
        assert set(summary["symbol"]) == {"AA", "BB"}
        assert {"wb_score", "wb_label", "wb_confidence"} <= set(summary.columns)


class TestAlertsWbScore:
    def test_wb_score_alert_fires(self, monkeypatch, tmp_path):
        from ingest import alerts
        monkeypatch.setattr(alerts, "ALERT_FILE", tmp_path / "alerts.json")
        df = williams.annotate_williams(_frame(seed=3))
        alerts.create_alert("GC", "wb_score", "above", -101)
        triggered = alerts.check_alerts({"GC": df}, {})
        assert triggered and triggered[0]["field"] == "wb_score"
