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

# Weights from research/validate_williams.py: pooled train-period (2010-2019)
# Spearman ICs vs forward 8-week returns, floored at 0 and normalized.
# Holdout (2020+) is graded untouched — see evidence.parquet and the Research
# page. f5 (trend/regime) had no positive train IC, so it carries zero weight
# in the score; it still drives the context gate below.
WEIGHTS: dict[str, float] = {
    "f1_commercial": 0.133,
    "f2_smart_dumb": 0.316,
    "f3_oi_quality": 0.300,
    "f4_seasonality": 0.161,
    "f5_trend_regime": 0.0,
    "f6_momentum_divergence": 0.091,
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
    # z is NaN when OI never varies (sigma 0) — that is zero signal, not missing
    magnitude = np.tanh(z.abs() / 2.0).fillna(0.0)
    raw = pd.Series(
        driver_sign * magnitude * np.sign(oi_chg).where(oi_chg != 0, 0),
        index=df.index,
    )

    # liquidation flag: OI contraction beyond 1σ of its own 3y history
    contraction = oi_chg < 0
    sharp = oi_chg.abs() > oi_sigma
    raw = raw.where(~(contraction & sharp), raw * 0.25)
    return raw.clip(-1, 1)


def factor_seasonality(df: pd.DataFrame) -> pd.Series:
    """F4 — same-ISO-week forward-4w return bias from PRIOR years only."""
    fwd = df["close"].shift(-20) / df["close"] - 1.0
    t = pd.DataFrame({
        "iso_week": df["date"].dt.isocalendar().week.astype(int),
        "year": df["date"].dt.year.astype(int),
        "fwd": fwd,
    })
    # per (week, year) mean forward return
    wk_yr = t.groupby(["iso_week", "year"])["fwd"].mean().reset_index()
    wk_yr = wk_yr.sort_values(["iso_week", "year"])
    g = wk_yr.groupby("iso_week")["fwd"]
    # expanding stats over PRIOR years (shifted so current year excluded)
    wk_yr["mean_prior"] = g.transform(lambda s: s.expanding().mean().shift(1))
    wk_yr["std_prior"] = g.transform(lambda s: s.expanding().std(ddof=0).shift(1))
    wk_yr["hit_prior"] = g.transform(lambda s: (s > 0).expanding().mean().shift(1))
    wk_yr["n_prior"] = g.transform(lambda s: s.expanding().count().shift(1))
    merged = t.merge(
        wk_yr[["iso_week", "year", "mean_prior", "std_prior", "hit_prior", "n_prior"]],
        on=["iso_week", "year"], how="left",
    )
    m, sd, hit = merged["mean_prior"], merged["std_prior"], merged["hit_prior"]
    with np.errstate(invalid="ignore", divide="ignore"):
        strength = np.minimum(1.0, m.abs() / sd.replace(0, np.nan))
    # single prior year has sd 0 → full strength, damped below by sample size
    strength = strength.where(sd.notna() & (sd > 0), m.notna().astype(float))
    sample_scale = np.minimum(1.0, merged["n_prior"].fillna(0) / 3.0)
    consistency = 2.0 * hit - 1.0
    out = np.sign(m) * strength * consistency * sample_scale
    return pd.Series(out.values, index=df.index).fillna(0.0).clip(-1, 1)


def factor_trend_regime(df: pd.DataFrame) -> pd.Series:
    """F5 — price structure vs SMAs plus HMM regime tilt."""
    price_pos = np.sign(df["close"] - df["sma_slow"]).fillna(0)
    ma_cross = np.sign(df["sma_fast"] - df["sma_slow"]).fillna(0)
    structure = 0.5 * price_pos + 0.5 * ma_cross          # -1..1
    label = (df["regime_label"] if "regime_label" in df.columns
             else pd.Series("", index=df.index))
    tilt = label.map({"accumulation": 0.25, "distribution": -0.25}).fillna(0.0)
    return (0.75 * structure + tilt).clip(-1, 1)


def factor_momentum_divergence(df: pd.DataFrame) -> pd.Series:
    """F6 — COT-index 4w ROC + divergence streak signed by commercial flow."""
    roc = (df["cot_index_comm"].diff(20) / 50.0).clip(-1, 1).fillna(0)
    div_col = "am_lf_divergence" if _is_financial(df) else "comm_spec_divergence"
    streak = pd.to_numeric(
        df[div_col] if div_col in df.columns else pd.Series(0, index=df.index),
        errors="coerce",
    ).fillna(0)
    comm_dir = np.sign(df["net_commercials"].diff(20)).fillna(0)
    div_component = (streak / 8.0).clip(0, 1) * comm_dir
    return ((roc + div_component) / 2.0).clip(-1, 1)


_FACTOR_FUNCS = {
    "f1_commercial": factor_commercial,
    "f2_smart_dumb": factor_smart_dumb,
    "f3_oi_quality": factor_oi_quality,
    "f4_seasonality": factor_seasonality,
    "f5_trend_regime": factor_trend_regime,
    "f6_momentum_divergence": factor_momentum_divergence,
}

_GATE_AMPLIFY = 1.25   # COT factors in accumulation/ranging regimes
_GATE_DAMPEN = 0.75    # COT factors fighting a high-confidence trend


def score_label(score: float) -> str:
    if score >= 60:
        return "strong bullish bias"
    if score >= 25:
        return "bullish bias"
    if score <= -60:
        return "strong bearish bias"
    if score <= -25:
        return "bearish bias"
    return "neutral"


def _regime_confidence(row) -> float:
    proba = row.get("regime_proba")
    if isinstance(proba, (list, np.ndarray)) and len(proba):
        return float(max(proba))
    return 0.5


def annotate_williams(df: pd.DataFrame) -> pd.DataFrame:
    """Add wb_f1..wb_f6, wb_score, wb_confidence, wb_label. Per-symbol frames only."""
    out = df.copy()
    for i, (_name, fn) in enumerate(_FACTOR_FUNCS.items(), start=1):
        out[f"wb_f{i}"] = fn(out).astype(float)

    label = (out["regime_label"] if "regime_label" in out.columns
             else pd.Series("", index=out.index))
    reg_conf = (out.apply(_regime_confidence, axis=1)
                if "regime_proba" in out.columns
                else pd.Series(0.5, index=out.index))

    # context gate on the COT factors (F1, F2)
    amplify = label.isin(["accumulation", "ranging"])
    trend_sign = np.sign(out["wb_f5"])
    cot_sign = np.sign(out["wb_f1"] + out["wb_f2"])
    fighting = (label == "trending") & (reg_conf > 0.6) & (trend_sign * cot_sign < 0)
    gate = (pd.Series(1.0, index=out.index)
            .where(~amplify, _GATE_AMPLIFY)
            .where(~fighting, _GATE_DAMPEN))

    w = WEIGHTS
    num = (gate * (w["f1_commercial"] * out["wb_f1"] + w["f2_smart_dumb"] * out["wb_f2"])
           + w["f3_oi_quality"] * out["wb_f3"]
           + w["f4_seasonality"] * out["wb_f4"]
           + w["f5_trend_regime"] * out["wb_f5"]
           + w["f6_momentum_divergence"] * out["wb_f6"])
    denom = (gate * (w["f1_commercial"] + w["f2_smart_dumb"])
             + w["f3_oi_quality"] + w["f4_seasonality"]
             + w["f5_trend_regime"] + w["f6_momentum_divergence"])
    out["wb_score"] = (100.0 * num / denom).clip(-100, 100)
    out["wb_label"] = out["wb_score"].map(
        lambda s: score_label(s) if pd.notna(s) else "neutral")

    # confidence — event-proximity penalty is applied later in apply_event_context
    conf = pd.Series(1.0, index=out.index)
    conf = conf.where(reg_conf >= 0.5, conf - 0.2)
    if len(out) < W3Y:
        conf -= 0.3
    nan_factors = out[[f"wb_f{i}" for i in range(1, 7)]].isna().sum(axis=1)
    conf -= 0.1 * nan_factors
    out["wb_confidence"] = conf.clip(0, 1)
    return out


def bias_summary(annotated: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """One latest-bar row per symbol, sorted by |score| descending."""
    rows = []
    for sym, g in annotated.items():
        if g.empty or "wb_score" not in g.columns:
            continue
        last = g.iloc[-1]
        if pd.isna(last["wb_score"]):
            continue
        rows.append({
            "symbol": sym, "date": last["date"],
            "wb_score": float(last["wb_score"]),
            "wb_label": str(last["wb_label"]),
            "wb_confidence": float(last["wb_confidence"]),
            **{f"wb_f{i}": (float(last[f"wb_f{i}"]) if pd.notna(last[f"wb_f{i}"]) else 0.0)
               for i in range(1, 7)},
            "regime_label": str(last.get("regime_label", "unknown")),
        })
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    order = df["wb_score"].abs().sort_values(ascending=False).index
    return df.reindex(order).reset_index(drop=True)


def apply_event_context(summary: pd.DataFrame, calendar: pd.DataFrame) -> pd.DataFrame:
    """Attach next_event + apply the event-proximity confidence penalty."""
    from ingest import events  # noqa: PLC0415 — local import avoids cycle at module load

    if summary.empty:
        return summary
    out = summary.copy()
    nxt, conf = [], []
    for _, row in out.iterrows():
        asof = pd.Timestamp(row["date"])
        ev = events.next_event_for(calendar, row["symbol"], asof)
        nxt.append(ev)
        penalty = events.event_proximity_penalty(calendar, row["symbol"], asof)
        conf.append(max(0.0, float(row["wb_confidence"]) - penalty))
    out["next_event"] = nxt
    out["wb_confidence"] = conf
    return out
