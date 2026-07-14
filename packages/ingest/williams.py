# packages/ingest/williams.py
"""Williams composite bias engine — COT_LENS_v2.

Six signed factors, each in [-1, +1], combined with fixed weights into a
Williams Bias Score in [-100, +100]. Deterministic: no LLM output enters
the score. Spec: docs/superpowers/specs/2026-07-14-williams-quant-rework-design.md

Factor sign convention: positive = bullish bias, negative = bearish bias.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

W26 = 130   # ~26 weeks of trading days
W3Y = 756   # ~3 years of trading days

# Provisional a-priori weights. The validation study
# (research/validate_williams.py) replaces these with train-period
# IC-derived values; see evidence.parquet.
WEIGHTS: dict[str, float] = {
    "f1_commercial": 0.25,
    "f2_smart_dumb": 0.20,
    "f3_oi_quality": 0.15,
    "f4_seasonality": 0.15,
    "f5_trend_regime": 0.15,
    "f6_momentum_divergence": 0.10,
}

FACTOR_NAMES = tuple(WEIGHTS)


def _is_financial(df: pd.DataFrame) -> bool:
    return ("market_type" in df.columns
            and str(df["market_type"].iloc[0]) == "financial")


def _spec_net(df: pd.DataFrame) -> pd.Series:
    """Large-speculator net: managed money (physical) / leveraged funds (TFF)."""
    if _is_financial(df):
        return df["lf_long"].fillna(0) - df["lf_short"].fillna(0)
    return df["mm_long"].fillna(0) - df["mm_short"].fillna(0)


def _nr_net(df: pd.DataFrame) -> pd.Series:
    return df["nr_long"].fillna(0) - df["nr_short"].fillna(0)


def pct_r(s: pd.Series, window: int) -> pd.Series:
    """Williams %R-style stochastic of a series, 0..100."""
    lo = s.rolling(window, min_periods=window // 2).min()
    hi = s.rolling(window, min_periods=window // 2).max()
    return 100.0 * (s - lo) / (hi - lo).replace(0, np.nan)


def rank01(s: pd.Series, window: int = W3Y) -> pd.Series:
    """Rolling percentile rank, 0..1."""
    return s.rolling(window, min_periods=window // 2).rank(pct=True)


def factor_commercial(df: pd.DataFrame) -> pd.Series:
    """F1 — WILLCO (26w %R of net/OI) blended with the existing 3y COT Index."""
    oi = df["open_interest"].replace(0, np.nan).ffill()
    willco = pct_r(df["net_commercials"] / oi, W26)
    blend = (willco.fillna(50) + df["cot_index_comm"].fillna(50)) / 2.0
    return ((blend - 50.0) / 50.0).clip(-1, 1)


def factor_smart_dumb(df: pd.DataFrame) -> pd.Series:
    """F2 — commercial percentile minus mean(spec, nonreportable) percentile."""
    smart = rank01(df["net_commercials"])
    dumb = (rank01(_spec_net(df)) + rank01(_nr_net(df))) / 2.0
    return (smart - dumb).clip(-1, 1)


def factor_oi_quality(df: pd.DataFrame) -> pd.Series:
    """F3 — signed by who drives the 4-week OI change (Williams' OI rules).

    Commercials driving: their direction is the bias. Specs driving a rising
    OI: crowding — bias is contra the crowd. OI falling flips the driver
    reading (the driver is exiting, not building).
    """
    oi = df["open_interest"].ffill()
    oi_chg = oi.pct_change(20).replace([np.inf, -np.inf], np.nan)
    comm_chg = df["net_commercials"].diff(20)
    spec_chg = _spec_net(df).diff(20)

    comm_driven = comm_chg.abs() >= spec_chg.abs()
    driver_sign = np.where(comm_driven, np.sign(comm_chg), -np.sign(spec_chg))
    # magnitude: z-score of the OI change vs its own 3y history — adapts to
    # each market's normal OI turnover instead of a fixed percent threshold
    oi_sigma = oi_chg.rolling(W3Y, min_periods=W3Y // 2).std(ddof=0)
    z = (oi_chg / oi_sigma.replace(0, np.nan)).replace([np.inf, -np.inf], np.nan)
    magnitude = np.tanh(z.abs() / 2.0)
    raw = pd.Series(
        driver_sign * magnitude * np.sign(oi_chg).where(oi_chg != 0, 0),
        index=df.index,
    )

    # liquidation flag: OI contraction beyond 1σ of its own 3y history
    contraction = oi_chg < 0
    sharp = oi_chg.abs() > oi_sigma
    raw = raw.where(~(contraction & sharp), raw * 0.25)
    return raw.clip(-1, 1)
