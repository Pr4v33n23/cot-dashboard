# COT_LENS_v2 — Williams Quant Rework Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a deterministic Williams Bias Score engine (6 signed factors, −100..+100), a validation study that sets its weights, a unified macro-event calendar, four new API endpoints, and a 6-page frontend redesign per `docs/superpowers/specs/2026-07-14-williams-quant-rework-design.md`.

**Architecture:** New `packages/ingest/williams.py` annotates the existing per-symbol daily DataFrames (post-`zones`/`regime`) with factor columns + composite score. `packages/ingest/events.py` unifies the static calendars already in `news.py`. `apps/api` exposes `/bias`, `/bias/{symbol}`, `/calendar`, `/evidence`. The SvelteKit app consolidates 11 routes into 6 around the score.

**Tech Stack:** Python 3.12, pandas/numpy/scipy, FastAPI + Pydantic, pytest; SvelteKit (Svelte 5 runes), TypeScript.

## Global Constraints

- Bias score ∈ [−100, +100]; labels: ≥+60 "strong bullish bias", +25..+60 "bullish bias", −25..+25 "neutral", −60..−25 "bearish bias", ≤−60 "strong bearish bias". **Never** the words "buy"/"sell"/"signal" in UI copy or API fields.
- No look-ahead: factors use only columns already release-offset-merged by `normalize.join_cot_to_prices` (+3 days). Seasonality uses **prior years only** for any row's seasonal stats.
- No LLM output in the scoring path. Confidence is displayed, never multiplied into the score.
- Free data sources only. No new pip dependencies except `scipy` (already a transitive dep of hmmlearn; add explicitly to pyproject).
- Data frames are **daily bars** with COT forward-filled. Window constants are in trading days: 26 weeks ≈ 130 bars (`W26`), 3 years ≈ 756 bars (`W3Y`). The existing `cot_index_comm` (156-row window) is kept as-is for continuity.
- Column vocabulary — physical (DisAgg): `net_commercials, pm_long, pm_short, sd_long, sd_short, mm_long, mm_short, nr_long, nr_short, open_interest`. Financial (TFF): `net_commercials` (= dealer net), `am_long, am_short, lf_long, lf_short, nr_long, nr_short, open_interest`. Regime columns: `regime_label` (str), `regime_proba` (list[float]), `regime_weeks` (int).
- Python tests run from repo root: `.venv/bin/python -m pytest tests/... -v` with `packages` on `sys.path` (see `tests/conftest.py`). Frontend checks: `cd apps/web && npm run check && npm run build`.
- Commit after every task; message prefix `feat:`/`test:`/`refactor:` as appropriate, ending with the Claude co-author trailer.

---

### Task 1: Factor helpers + F1–F3 (`williams.py` part 1)

**Files:**
- Create: `packages/ingest/williams.py`
- Test: `tests/ingest/test_williams.py`

**Interfaces:**
- Produces: `pct_r(s, window) -> pd.Series` (0..100), `rank01(s, window) -> pd.Series` (0..1), `factor_commercial(df) -> pd.Series`, `factor_smart_dumb(df) -> pd.Series`, `factor_oi_quality(df) -> pd.Series` — all −1..+1 floats indexed like `df`.
- Consumes: annotated per-symbol frames from `apps/api/src/data.py::build_bundle` (columns per Global Constraints).

- [ ] **Step 1: Write failing tests**

```python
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
```

- [ ] **Step 2: Run to verify failure**

Run: `.venv/bin/python -m pytest tests/ingest/test_williams.py -v`
Expected: FAIL — `ModuleNotFoundError` / `AttributeError` (williams module absent).

- [ ] **Step 3: Implement**

```python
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

# Provisional a-priori weights. Task 5 (validation study) replaces these with
# train-period IC-derived values and cites the evidence inline.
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
    """F3 — signed by who drives the 4-week OI change (Williams' OI rules)."""
    oi = df["open_interest"].ffill()
    oi_chg = oi.pct_change(20).replace([np.inf, -np.inf], np.nan)
    comm_chg = df["net_commercials"].diff(20)
    spec_chg = _spec_net(df).diff(20)

    comm_driven = comm_chg.abs() >= spec_chg.abs()
    # commercials driving: their direction is the bias.
    # specs driving a rising OI: crowding — bias is contra the crowd.
    driver_sign = np.where(comm_driven, np.sign(comm_chg), -np.sign(spec_chg))
    magnitude = np.tanh(oi_chg.abs() * 10.0)
    raw = pd.Series(driver_sign * magnitude * np.sign(oi_chg).where(oi_chg != 0, 0),
                    index=df.index)

    # liquidation flag: OI contraction beyond 1σ of its own 3y history
    contraction = oi_chg < 0
    sharp = oi_chg.abs() > oi_chg.rolling(W3Y, min_periods=W3Y // 2).std(ddof=0)
    raw = raw.where(~(contraction & sharp), raw * 0.25)
    return raw.clip(-1, 1)
```

(Note: `np.sign(oi_chg)` term makes OI *falling* flip the driver reading — a spec-driven falling OI is short-covering context, commercial-driven falling OI is hedge-lifting; both read as the driver exiting, hence sign flip. Keep the docstring short; this comment lives in the plan, not the code.)

- [ ] **Step 4: Run tests**

Run: `.venv/bin/python -m pytest tests/ingest/test_williams.py -v`
Expected: all `TestF1*`, `TestF2*`, `TestF3*` PASS. If `test_oi_rising_spec_chase` fails on sign, verify `spec_chg.abs() > comm_chg.abs()` holds in the fixture (spec ramp is 60k vs comm 2k — it does).

- [ ] **Step 5: Commit** — `feat: williams engine F1-F3 (commercial, smart/dumb, OI quality)`

---

### Task 2: F4–F6, composite, confidence, labels (`williams.py` part 2)

**Files:**
- Modify: `packages/ingest/williams.py`
- Test: `tests/ingest/test_williams.py` (append)

**Interfaces:**
- Produces:
  - `factor_seasonality(df) -> pd.Series`, `factor_trend_regime(df) -> pd.Series`, `factor_momentum_divergence(df) -> pd.Series`
  - `annotate_williams(df) -> pd.DataFrame` — adds columns `wb_f1..wb_f6` (floats −1..+1), `wb_score` (float −100..+100), `wb_confidence` (float 0..1, **without** event penalty — that lands in Task 4), `wb_label` (str)
  - `score_label(score: float) -> str`
  - `bias_summary(annotated: dict[str, pd.DataFrame]) -> pd.DataFrame` — one latest-bar row per symbol: `symbol, date, wb_score, wb_label, wb_confidence, wb_f1..wb_f6, regime_label`
- Consumes: Task 1 factors.

- [ ] **Step 1: Write failing tests (append to test_williams.py)**

```python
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
        ci = np.full(len(df), 50.0); ci[-30:] = np.linspace(50, 95, 30)
        df["cot_index_comm"] = ci
        nc = np.zeros(len(df)); nc[-30:] = np.linspace(0, 30_000, 30)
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
        df_r = _frame(); df_t = _frame()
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

class TestBiasSummary:
    def test_one_row_per_symbol(self):
        ann = {"AA": williams.annotate_williams(_frame(seed=1)),
               "BB": williams.annotate_williams(_frame(seed=2))}
        summary = williams.bias_summary(ann)
        assert set(summary["symbol"]) == {"AA", "BB"}
        assert {"wb_score", "wb_label", "wb_confidence"} <= set(summary.columns)
```

- [ ] **Step 2: Run to verify failure** — `pytest tests/ingest/test_williams.py -v` → new classes FAIL (AttributeError).

- [ ] **Step 3: Implement (append to williams.py)**

```python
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
    merged = t.merge(wk_yr[["iso_week", "year", "mean_prior", "std_prior", "hit_prior"]],
                     on=["iso_week", "year"], how="left")
    m, sd, hit = merged["mean_prior"], merged["std_prior"], merged["hit_prior"]
    with np.errstate(invalid="ignore", divide="ignore"):
        strength = np.minimum(1.0, m.abs() / sd.replace(0, np.nan))
    consistency = 2.0 * hit - 1.0
    out = np.sign(m) * strength * consistency
    return pd.Series(out, index=df.index).fillna(0.0).clip(-1, 1)


def factor_trend_regime(df: pd.DataFrame) -> pd.Series:
    """F5 — price structure vs SMAs plus HMM regime tilt."""
    price_pos = np.sign(df["close"] - df["sma_slow"]).fillna(0)
    ma_cross = np.sign(df["sma_fast"] - df["sma_slow"]).fillna(0)
    structure = 0.5 * price_pos + 0.5 * ma_cross          # -1..1
    label = df["regime_label"] if "regime_label" in df.columns else pd.Series("", index=df.index)
    tilt = label.map({"accumulation": 0.25, "distribution": -0.25}).fillna(0.0)
    return (0.75 * structure + tilt).clip(-1, 1)


def factor_momentum_divergence(df: pd.DataFrame) -> pd.Series:
    """F6 — COT-index 4w ROC + divergence streak signed by commercial flow."""
    roc = (df["cot_index_comm"].diff(20) / 50.0).clip(-1, 1).fillna(0)
    div_col = "am_lf_divergence" if _is_financial(df) else "comm_spec_divergence"
    streak = pd.to_numeric(df.get(div_col, 0), errors="coerce").fillna(0)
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
    if score >= 60:  return "strong bullish bias"
    if score >= 25:  return "bullish bias"
    if score <= -60: return "strong bearish bias"
    if score <= -25: return "bearish bias"
    return "neutral"


def _regime_confidence(row) -> float:
    proba = row.get("regime_proba")
    if isinstance(proba, (list, np.ndarray)) and len(proba):
        return float(max(proba))
    return 0.5


def annotate_williams(df: pd.DataFrame) -> pd.DataFrame:
    """Add wb_f1..wb_f6, wb_score, wb_confidence, wb_label. Per-symbol frames only."""
    out = df.copy()
    cols = {}
    for i, (name, fn) in enumerate(_FACTOR_FUNCS.items(), start=1):
        cols[f"wb_f{i}"] = fn(out).astype(float)
    for c, s in cols.items():
        out[c] = s

    label = out["regime_label"] if "regime_label" in out.columns else pd.Series("", index=out.index)
    reg_conf = out.apply(_regime_confidence, axis=1) if "regime_proba" in out.columns else pd.Series(0.5, index=out.index)

    # context gate on the COT factors (F1, F2)
    amplify = label.isin(["accumulation", "ranging"])
    trend_sign = np.sign(out["wb_f5"])
    cot_sign = np.sign(out["wb_f1"] + out["wb_f2"])
    fighting = (label == "trending") & (reg_conf > 0.6) & (trend_sign * cot_sign < 0)
    gate = pd.Series(1.0, index=out.index).where(~amplify, _GATE_AMPLIFY).where(~fighting, _GATE_DAMPEN)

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
    out["wb_label"] = out["wb_score"].map(lambda s: score_label(s) if pd.notna(s) else "neutral")

    # confidence (event penalty applied later in the bundle pass, Task 4)
    conf = pd.Series(1.0, index=out.index)
    conf = conf.where(reg_conf >= 0.5, conf - 0.2)
    if len(out) < W3Y:
        conf -= 0.3
    nan_factors = out[[f"wb_f{i}" for i in range(1, 7)]].isna().sum(axis=1)
    conf -= 0.1 * nan_factors
    out["wb_confidence"] = conf.clip(0, 1)
    return out


def bias_summary(annotated: dict[str, pd.DataFrame]) -> pd.DataFrame:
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
    return df.reindex(df["wb_score"].abs().sort_values(ascending=False).index).reset_index(drop=True)
```

- [ ] **Step 4: Run tests** — `pytest tests/ingest/test_williams.py -v` → all PASS.
- [ ] **Step 5: Commit** — `feat: williams engine F4-F6 + composite score, gate, confidence, labels`

---

### Task 3: Unified macro-event calendar (`events.py`)

**Files:**
- Create: `packages/ingest/events.py`
- Test: `tests/ingest/test_events.py`
- Reference (do not modify yet): static date lists in `packages/ingest/news.py` (`FOMC_DATES_2024_2026`, `OPEC_DATES_2024_2026`, `WASDE_DATES_2024_2026`, and their `*_MARKETS` lists)

**Interfaces:**
- Produces:
  - `build_calendar() -> pd.DataFrame` with columns `date` (datetime64), `name` (str), `category` (str: fomc|opec|wasde|eia), `impact` (str: high|medium), `markets` (list[str])
  - `next_event_for(calendar: pd.DataFrame, symbol: str, asof: pd.Timestamp) -> dict | None` → `{date, name, category, impact, days_until}`
  - `event_proximity_penalty(calendar, symbol, asof, within_days=3) -> float` → `0.3` if a high-impact event within `within_days` ahead, else `0.0`
- Consumes: date lists imported from `ingest.news`.

Notes: FOMC markets extend to all financial symbols (rates/FX/indices are rate-sensitive). EIA is generated as every Wednesday over the calendar span, impact `medium`, energy markets. FRED/CPI/NFP static dates are **out of scope** here (extension point documented in the module docstring) — the spec's FRED mention is satisfied by the news feed, not the forward calendar.

- [ ] **Step 1: Write failing tests**

```python
# tests/ingest/test_events.py
import pandas as pd
from ingest import events


def test_calendar_has_all_categories():
    cal = events.build_calendar()
    assert {"fomc", "opec", "wasde", "eia"} <= set(cal["category"].unique())
    assert {"date", "name", "category", "impact", "markets"} <= set(cal.columns)


def test_fomc_tags_financials():
    cal = events.build_calendar()
    fomc = cal[cal["category"] == "fomc"].iloc[0]
    assert "GC" in fomc["markets"] and "ZN" in fomc["markets"] and "ES" in fomc["markets"]


def test_next_event_and_penalty():
    cal = events.build_calendar()
    some_fomc = cal[cal["category"] == "fomc"]["date"].iloc[0]
    asof = some_fomc - pd.Timedelta(days=2)
    nxt = events.next_event_for(cal, "GC", asof)
    assert nxt is not None and nxt["days_until"] == 2
    assert events.event_proximity_penalty(cal, "GC", asof) == 0.3
    assert events.event_proximity_penalty(cal, "GC", some_fomc - pd.Timedelta(days=30)) == 0.0


def test_unknown_symbol_no_event():
    cal = events.build_calendar()
    assert events.next_event_for(cal, "XX", pd.Timestamp("2025-01-01")) is None
```

- [ ] **Step 2: Verify failure** — `pytest tests/ingest/test_events.py -v` → FAIL (module absent).

- [ ] **Step 3: Implement**

```python
# packages/ingest/events.py
"""Forward-looking macro-event calendar — COT_LENS_v2.

Unifies the static event dates already curated in news.py into one calendar
consumed by /calendar, the Command Center strip, and the bias confidence
penalty. Deterministic: proximity only, never outcome prediction.

Extension point: add CPI/NFP (BLS schedule) as another (dates, markets,
category, impact) block in _BLOCKS when curated dates are added.
"""
from __future__ import annotations

import pandas as pd

from ingest.news import (
    FOMC_DATES_2024_2026, FOMC_MARKETS,
    OPEC_DATES_2024_2026, OPEC_MARKETS,
    WASDE_DATES_2024_2026, WASDE_MARKETS,
)
from ingest.universe import UNIVERSE

HIGH_IMPACT_PENALTY = 0.3
PROXIMITY_DAYS = 3

_FINANCIALS = [c.symbol for c in UNIVERSE if c.market_type == "financial"]
_ENERGY = [c.symbol for c in UNIVERSE if c.sector == "energy"]

_BLOCKS = [
    (FOMC_DATES_2024_2026, "FOMC meeting / statement", "fomc", "high",
     sorted(set(FOMC_MARKETS) | set(_FINANCIALS))),
    (OPEC_DATES_2024_2026, "OPEC+ ministerial meeting", "opec", "high", OPEC_MARKETS),
    (WASDE_DATES_2024_2026, "USDA WASDE report", "wasde", "high", WASDE_MARKETS),
]


def _eia_wednesdays() -> list[str]:
    span = pd.date_range("2024-01-03", "2026-12-30", freq="W-WED")
    return [d.strftime("%Y-%m-%d") for d in span]


def build_calendar() -> pd.DataFrame:
    rows = []
    for dates, name, category, impact, markets in _BLOCKS:
        for d in dates:
            rows.append({"date": pd.Timestamp(d), "name": name,
                         "category": category, "impact": impact,
                         "markets": list(markets)})
    for d in _eia_wednesdays():
        rows.append({"date": pd.Timestamp(d), "name": "EIA Weekly Petroleum Status",
                     "category": "eia", "impact": "medium", "markets": list(_ENERGY)})
    cal = pd.DataFrame(rows).sort_values("date").reset_index(drop=True)
    return cal


def next_event_for(calendar: pd.DataFrame, symbol: str, asof: pd.Timestamp) -> dict | None:
    upcoming = calendar[(calendar["date"] >= asof)
                        & calendar["markets"].apply(lambda m: symbol in m)]
    if upcoming.empty:
        return None
    row = upcoming.iloc[0]
    return {
        "date": row["date"], "name": str(row["name"]),
        "category": str(row["category"]), "impact": str(row["impact"]),
        "days_until": int((row["date"] - asof.normalize()).days),
    }


def event_proximity_penalty(calendar: pd.DataFrame, symbol: str,
                            asof: pd.Timestamp, within_days: int = PROXIMITY_DAYS) -> float:
    nxt = next_event_for(calendar, symbol, asof)
    if nxt and nxt["impact"] == "high" and nxt["days_until"] <= within_days:
        return HIGH_IMPACT_PENALTY
    return 0.0
```

If `news.py`'s list names differ from the imports above, check `grep -n "DATES_2024_2026\|_MARKETS" packages/ingest/news.py` and match exactly; do not rename anything in `news.py`.

- [ ] **Step 4: Run tests** — `pytest tests/ingest/test_events.py -v` → PASS.
- [ ] **Step 5: Commit** — `feat: unified macro-event calendar (events.py)`

---

### Task 4: Bundle integration — williams pass + event-aware confidence

**Files:**
- Modify: `apps/api/src/data.py`
- Test: `tests/ingest/test_williams.py` (append integration-style test)

**Interfaces:**
- Produces: `Bundle` gains fields `bias_df: pd.DataFrame` (from `williams.bias_summary`, with extra columns `next_event` (dict|None) and event-penalized `wb_confidence`) and `calendar: pd.DataFrame` (from `events.build_calendar()`). Every `annotated[sym]` frame now carries `wb_*` columns.
- Consumes: `williams.annotate_williams`, `williams.bias_summary`, `events.build_calendar`, `events.next_event_for`, `events.event_proximity_penalty`.

- [ ] **Step 1: Write failing test (append)**

```python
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
```

- [ ] **Step 2: Verify failure** — AttributeError: `apply_event_context`.

- [ ] **Step 3: Implement**

Append to `williams.py`:

```python
def apply_event_context(summary: pd.DataFrame, calendar: pd.DataFrame) -> pd.DataFrame:
    """Attach next_event + apply the event-proximity confidence penalty."""
    from ingest import events  # local import avoids cycle at module load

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
```

Modify `apps/api/src/data.py`:
1. Import block: add `williams` and `events` to the `from ingest import ...` line.
2. `Bundle` dataclass: add `bias_df: pd.DataFrame = field(default_factory=pd.DataFrame)` and `calendar: pd.DataFrame = field(default_factory=pd.DataFrame)`.
3. In `build_bundle`, inside the per-symbol loop after `g = annotate_divergence(g)` **do not** add anything (regime columns don't exist yet); instead after `annotated = regime_mod.annotate_all_regimes(annotated, CACHE_DIR)` add:

```python
    annotated = {sym: williams.annotate_williams(g) for sym, g in annotated.items()}
    calendar = events.build_calendar()
    bias_df = williams.apply_event_context(williams.bias_summary(annotated), calendar)
    if not bias_df.empty:
        bias_df.drop(columns=["next_event"]).to_parquet(CACHE_DIR / "bias.parquet", index=False)
```

4. Pass `bias_df=bias_df, calendar=calendar` into the `Bundle(...)` constructor.

- [ ] **Step 4: Run all ingest tests** — `pytest tests/ingest -v` → PASS (existing suites must stay green).
- [ ] **Step 5: Commit** — `feat: bundle computes williams bias + event context`

---

### Task 5: Validation study + evidence-derived weights

**Files:**
- Create: `research/validate_williams.py`
- Test: `tests/ingest/test_validation.py` (pure-function tests only; full run needs cache)

**Interfaces:**
- Produces: `research/data/cache/evidence.parquet` with columns `factor` (f1..f6|composite), `horizon_weeks` (4|8|13), `market` (symbol or "ALL"), `split` (train|holdout), `ic` (float), `hit_rate` (float), `n` (int); plus `suggested_weights` printed to stdout as JSON. Pure helpers importable: `compute_ic(factor: pd.Series, fwd: pd.Series) -> float`, `evidence_table(annotated: dict[str, pd.DataFrame]) -> pd.DataFrame`, `suggest_weights(evidence: pd.DataFrame) -> dict[str, float]`.
- Consumes: annotated frames with `wb_f1..wb_f6`, `wb_score` from Task 4's bundle.

Method (from spec §2): train = rows with `date.dt.year <= 2019`, holdout = `>= 2020`. IC = Spearman correlation of factor value vs forward 20/40/65-bar return. Weights = `max(0, pooled train IC at 8w horizon)` per factor, normalized to sum 1, rounded to 3 dp; if all ICs ≤ 0, keep the a-priori WEIGHTS and report that.

- [ ] **Step 1: Write failing tests**

```python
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
```

- [ ] **Step 2: Verify failure** — import error.

- [ ] **Step 3: Implement**

```python
# research/validate_williams.py
"""Williams factor validation study — sets the fixed WEIGHTS in williams.py.

Train (<=2019) picks the weights; holdout (>=2020) grades them untouched.
Writes research/data/cache/evidence.parquet consumed by GET /evidence.

Run: .venv/bin/python research/validate_williams.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "packages"))
sys.path.insert(0, str(REPO / "apps" / "api" / "src"))

HORIZONS = {4: 20, 8: 40, 13: 65}   # weeks -> trading days
TRAIN_END_YEAR = 2019
FACTORS = ["f1_commercial", "f2_smart_dumb", "f3_oi_quality",
           "f4_seasonality", "f5_trend_regime", "f6_momentum_divergence"]
_COLS = {f: f"wb_f{i}" for i, f in enumerate(FACTORS, start=1)}
_COLS["composite"] = "wb_score"


def compute_ic(factor: pd.Series, fwd: pd.Series) -> float:
    mask = factor.notna() & fwd.notna()
    if mask.sum() < 30:
        return float("nan")
    ic, _ = spearmanr(factor[mask], fwd[mask])
    return float(ic)


def evidence_table(annotated: dict[str, pd.DataFrame]) -> pd.DataFrame:
    rows = []
    pooled: dict[tuple, list[pd.DataFrame]] = {}
    for sym, df in annotated.items():
        if "wb_score" not in df.columns or df.empty:
            continue
        d = df.copy()
        for wk, bars in HORIZONS.items():
            d[f"fwd_{wk}"] = d["close"].shift(-bars) / d["close"] - 1.0
        d["split"] = np.where(d["date"].dt.year <= TRAIN_END_YEAR, "train", "holdout")
        for split, g in d.groupby("split"):
            for name, col in _COLS.items():
                for wk in HORIZONS:
                    f, fwd = g[col], g[f"fwd_{wk}"]
                    mask = f.notna() & fwd.notna()
                    rows.append({
                        "factor": name, "horizon_weeks": wk, "market": sym,
                        "split": split, "ic": compute_ic(f, fwd),
                        "hit_rate": float(((np.sign(f[mask]) == np.sign(fwd[mask])) & (f[mask] != 0)).mean())
                                    if mask.sum() >= 30 else float("nan"),
                        "n": int(mask.sum()),
                    })
            pooled.setdefault((split,), []).append(
                g[[*_COLS.values()] + [f"fwd_{wk}" for wk in HORIZONS]])
    # pooled "ALL" rows
    for (split,), frames in pooled.items():
        allg = pd.concat(frames, ignore_index=True)
        for name, col in _COLS.items():
            for wk in HORIZONS:
                f, fwd = allg[col], allg[f"fwd_{wk}"]
                mask = f.notna() & fwd.notna()
                rows.append({
                    "factor": name, "horizon_weeks": wk, "market": "ALL",
                    "split": split, "ic": compute_ic(f, fwd),
                    "hit_rate": float(((np.sign(f[mask]) == np.sign(fwd[mask])) & (f[mask] != 0)).mean())
                                if mask.sum() >= 30 else float("nan"),
                    "n": int(mask.sum()),
                })
    return pd.DataFrame(rows)


def suggest_weights(evidence: pd.DataFrame) -> dict[str, float]:
    sel = evidence[(evidence["market"] == "ALL") & (evidence["split"] == "train")
                   & (evidence["horizon_weeks"] == 8) & (evidence["factor"] != "composite")]
    raw = {r["factor"]: max(0.0, float(r["ic"]) if pd.notna(r["ic"]) else 0.0)
           for _, r in sel.iterrows()}
    total = sum(raw.values())
    if total <= 0:
        return {}
    return {k: round(v / total, 3) for k, v in raw.items()}


def main() -> None:
    from data import build_bundle  # apps/api/src on path
    bundle = build_bundle()
    ev = evidence_table(bundle.annotated)
    out = REPO / "research" / "data" / "cache" / "evidence.parquet"
    out.parent.mkdir(parents=True, exist_ok=True)
    ev.to_parquet(out, index=False)
    weights = suggest_weights(ev)
    print(f"evidence rows: {len(ev)} -> {out}")
    print("suggested weights (train IC, 8w, pooled):")
    print(json.dumps(weights or {"note": "all train ICs <= 0; keep a-priori weights"}, indent=2))


if __name__ == "__main__":
    main()
```

Also add `"scipy>=1.11"` to `[project.dependencies]` in `pyproject.toml` (it is already installed transitively via hmmlearn; this makes it explicit).

- [ ] **Step 4: Run unit tests** — `pytest tests/ingest/test_validation.py -v` → PASS.

- [ ] **Step 5: Run the study** — `.venv/bin/python research/validate_williams.py` (needs the data cache; takes minutes). Expected: prints row count + suggested weights JSON.

- [ ] **Step 6: Apply weights** — Edit `WEIGHTS` in `packages/ingest/williams.py` to the printed values (keep a-priori if the script says all ICs ≤ 0), and update the comment above it to cite: `# Weights from research/validate_williams.py train-period (<=2019) pooled 8w ICs; holdout untouched. See evidence.parquet.` Re-run `pytest tests/ingest/test_williams.py -v`; if `test_all_bullish_factors_give_high_score` fails because a weight went to 0, relax that test's threshold to `> 25` (the test asserts direction, not magnitude).

- [ ] **Step 7: Commit** — `feat: williams validation study + evidence-derived weights` (include `evidence.parquet` only if repo policy tracks cache artifacts — it does not; cache dir is gitignored, so commit code + weight changes only).

---

### Task 6: API — schemas + /bias, /bias/{symbol}, /calendar, /evidence

**Files:**
- Modify: `apps/api/src/schemas.py`, `apps/api/src/main.py`
- Test: `tests/ingest/test_api_bias.py`

**Interfaces:**
- Produces (Pydantic, in `schemas.py`):

```python
class FactorOut(BaseModel):
    value: float
    weight: float

class EventOut(BaseModel):
    date: date
    name: str
    category: str
    impact: str
    days_until: int | None = None
    markets: list[str] = []

class BiasRow(BaseModel):
    symbol: str
    name: str
    sector: str
    market_type: str
    date: date
    score: float
    label: str
    confidence: float
    factors: dict[str, FactorOut]     # keys f1_commercial..f6_momentum_divergence
    regime: str | None = None
    next_event: EventOut | None = None

class BiasHistoryPoint(BaseModel):
    date: date
    score: float

class BiasDetail(BiasRow):
    history: list[BiasHistoryPoint]

class EvidenceRow(BaseModel):
    factor: str
    horizon_weeks: int
    market: str
    split: str
    ic: float | None = None
    hit_rate: float | None = None
    n: int

class EvidenceResponse(BaseModel):
    rows: list[EvidenceRow]
    weights: dict[str, float]
    generated_at: str | None = None
```

- Endpoints (in `main.py`, following the existing `_bundle()` / `HTTPException` pattern):
  - `GET /bias -> list[BiasRow]` — from `b.bias_df`, joined to `UNIVERSE` for name/sector/market_type; factors dict built from `wb_f1..wb_f6` + `williams.WEIGHTS`.
  - `GET /bias/{symbol} -> BiasDetail` — row from `b.bias_df` + weekly-decimated history: `df[["date","wb_score"]].dropna().iloc[::5]`.
  - `GET /calendar?from&to&symbol -> list[EventOut]` — filter `b.calendar`; default from=today, to=today+60d.
  - `GET /evidence -> EvidenceResponse` — read `research/data/cache/evidence.parquet` (404 with detail "validation study has not been run" if absent), weights from `williams.WEIGHTS`.

- [ ] **Step 1: Write failing tests**

```python
# tests/ingest/test_api_bias.py
"""API surface tests with a stubbed bundle (no network / cache needed)."""
import sys
from pathlib import Path
import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "apps" / "api" / "src"))


@pytest.fixture()
def client(monkeypatch):
    import main as api_main
    from data import Bundle
    from ingest import williams, events
    from tests.ingest.test_williams import _frame

    ann = {"GC": williams.annotate_williams(_frame(seed=3))}
    cal = events.build_calendar()
    bias = williams.apply_event_context(williams.bias_summary(ann), cal)
    bundle = Bundle(annotated=ann, bias_df=bias, calendar=cal,
                    loaded_at=pd.Timestamp.utcnow())
    monkeypatch.setattr(api_main, "_bundle", lambda: bundle)
    return TestClient(api_main.app)


def test_bias_list(client):
    r = client.get("/bias")
    assert r.status_code == 200
    row = r.json()[0]
    assert row["symbol"] == "GC"
    assert -100 <= row["score"] <= 100
    assert set(row["factors"]) == {
        "f1_commercial", "f2_smart_dumb", "f3_oi_quality",
        "f4_seasonality", "f5_trend_regime", "f6_momentum_divergence"}
    assert "buy" not in row["label"] and "sell" not in row["label"]


def test_bias_detail_has_history(client):
    r = client.get("/bias/GC")
    assert r.status_code == 200
    assert len(r.json()["history"]) > 10


def test_bias_unknown_404(client):
    assert client.get("/bias/XX").status_code == 404


def test_calendar(client):
    r = client.get("/calendar?symbol=GC")
    assert r.status_code == 200
```

Note: `_frame` import from the test module requires `tests` to be a package — it already is (`tests/__init__.py`, `tests/ingest/__init__.py` exist). If the GC test-frame's dates (2020–2023) fall outside the calendar span for `next_event`, that's fine — `next_event` is optional.

- [ ] **Step 2: Verify failure** — 404/validation errors (routes absent).
- [ ] **Step 3: Implement** schemas + endpoints. Endpoint sketch for `/bias` (follow existing code style in `main.py`):

```python
@app.get("/bias", response_model=list[BiasRow])
def bias_endpoint() -> list[BiasRow]:
    b = _bundle()
    if b.bias_df.empty:
        return []
    out: list[BiasRow] = []
    for _, row in b.bias_df.iterrows():
        contract = _contract(row["symbol"])
        ev = row.get("next_event")
        out.append(BiasRow(
            symbol=row["symbol"], name=contract.name, sector=contract.sector,
            market_type=contract.market_type,
            date=pd.Timestamp(row["date"]).date(),
            score=round(float(row["wb_score"]), 1),
            label=str(row["wb_label"]),
            confidence=round(float(row["wb_confidence"]), 2),
            factors={name: FactorOut(value=round(float(row[f"wb_f{i}"]), 3),
                                     weight=williams.WEIGHTS[name])
                     for i, name in enumerate(williams.FACTOR_NAMES, start=1)},
            regime=str(row.get("regime_label")) or None,
            next_event=EventOut(date=pd.Timestamp(ev["date"]).date(), name=ev["name"],
                                category=ev["category"], impact=ev["impact"],
                                days_until=ev["days_until"]) if isinstance(ev, dict) else None,
        ))
    return out
```

`/bias/{symbol}`: find row in `b.bias_df` by symbol (404 if missing), reuse the same row→BiasRow construction, add `history=[BiasHistoryPoint(date=d.date(), score=round(float(s),1)) for d, s in df[["date","wb_score"]].dropna().iloc[::5].itertuples(index=False)]`. `/calendar`: parse `from_`/`to` query params (`Query(alias="from")`), filter `b.calendar` by date span and optional symbol membership, return EventOut list with `markets` populated and `days_until=None`. `/evidence`: read parquet, `EvidenceResponse(rows=..., weights=williams.WEIGHTS, generated_at=file mtime isoformat)`; replace NaN ic/hit_rate with `None` via `df.replace({np.nan: None})`. Import `williams` in `main.py` alongside existing ingest imports.

- [ ] **Step 4: Run** — `pytest tests/ingest/test_api_bias.py tests/ingest -v` → PASS.
- [ ] **Step 5: Commit** — `feat: /bias, /bias/{symbol}, /calendar, /evidence endpoints`

---

### Task 7: Frontend API types + client methods

**Files:**
- Modify: `apps/web/src/lib/api/types.ts`, `apps/web/src/lib/api/client.ts`

**Interfaces:**
- Produces TS types `FactorOut, EventOut, BiasRow, BiasHistoryPoint, BiasDetail, EvidenceRow, EvidenceResponse` mirroring Task 6 exactly (snake_case fields as the API emits them: `market_type`, `next_event`, `days_until`, `horizon_weeks`, `hit_rate`, `generated_at`), and client methods:

```typescript
bias: () => get<BiasRow[]>('/bias'),
biasDetail: (symbol: string) => get<BiasDetail>(`/bias/${symbol}`),
calendar: (opts?: { from?: string; to?: string; symbol?: string }) => { /* qs build like market() */ },
evidence: () => get<EvidenceResponse>('/evidence'),
```

- [ ] **Step 1:** Add the types to `types.ts` (follow the file's existing interface style):

```typescript
export interface FactorOut { value: number; weight: number; }
export interface EventOut {
	date: string; name: string; category: string; impact: string;
	days_until?: number | null; markets?: string[];
}
export interface BiasRow {
	symbol: string; name: string; sector: string; market_type: string;
	date: string; score: number; label: string; confidence: number;
	factors: Record<string, FactorOut>;
	regime?: string | null; next_event?: EventOut | null;
}
export interface BiasHistoryPoint { date: string; score: number; }
export interface BiasDetail extends BiasRow { history: BiasHistoryPoint[]; }
export interface EvidenceRow {
	factor: string; horizon_weeks: number; market: string; split: string;
	ic?: number | null; hit_rate?: number | null; n: number;
}
export interface EvidenceResponse {
	rows: EvidenceRow[]; weights: Record<string, number>; generated_at?: string | null;
}
```

- [ ] **Step 2:** Add the four methods to the `api` object in `client.ts` (calendar builds `URLSearchParams` exactly like the existing `market()` method).
- [ ] **Step 3:** `cd apps/web && npm run check` → 0 errors.
- [ ] **Step 4: Commit** — `feat: web client bias/calendar/evidence types + methods`

---

### Task 8: Bias components — BiasGauge, FactorStrip, FactorWaterfall

**Files:**
- Create: `apps/web/src/lib/components/bias/BiasGauge.svelte`, `apps/web/src/lib/components/bias/FactorStrip.svelte`, `apps/web/src/lib/components/bias/FactorWaterfall.svelte`

**Interfaces:**
- `BiasGauge` props: `{ score: number; label: string; confidence: number; size?: 'sm' | 'lg' }` — horizontal diverging bar (−100..+100) with center tick, score numeral, label text, confidence as opacity-coded dot row.
- `FactorStrip` props: `{ factors: Record<string, FactorOut> }` — six mini-cells in fixed factor order, each colored by sign/magnitude with tooltip `title` = factor name + value.
- `FactorWaterfall` props: `{ factors: Record<string, FactorOut>; score: number }` — horizontal bars: each factor's weighted contribution (`value × weight`, normalized so they sum to score/100), labeled, plus total row.
- Shared: factor display names + diverging color helper exported from `apps/web/src/lib/components/bias/factors.ts`.

- [ ] **Step 1:** Create `factors.ts`:

```typescript
export const FACTOR_ORDER = [
	'f1_commercial', 'f2_smart_dumb', 'f3_oi_quality',
	'f4_seasonality', 'f5_trend_regime', 'f6_momentum_divergence',
] as const;

export const FACTOR_LABELS: Record<string, string> = {
	f1_commercial: 'Commercials',
	f2_smart_dumb: 'Smart/Dumb $',
	f3_oi_quality: 'OI Quality',
	f4_seasonality: 'Seasonality',
	f5_trend_regime: 'Trend/Regime',
	f6_momentum_divergence: 'Momentum',
};

/** Diverging bearish↔bullish ramp. -1..+1 → css color. */
export function biasColor(v: number): string {
	if (v > 0.05) return `color-mix(in oklab, var(--long) ${Math.min(100, Math.round(Math.abs(v) * 100))}%, var(--ink-faint))`;
	if (v < -0.05) return `color-mix(in oklab, var(--short) ${Math.min(100, Math.round(Math.abs(v) * 100))}%, var(--ink-faint))`;
	return 'var(--ink-faint)';
}
```

- [ ] **Step 2:** Create the three components. `BiasGauge.svelte`:

```svelte
<script lang="ts">
	let { score, label, confidence, size = 'sm' }: {
		score: number; label: string; confidence: number; size?: 'sm' | 'lg';
	} = $props();
	const pct = $derived(Math.abs(score) / 2); // 0..50 (% of half-track)
	const positive = $derived(score >= 0);
</script>

<div class="gauge {size}" title="confidence {Math.round(confidence * 100)}%">
	<div class="track">
		<div class="fill" class:positive style="width:{pct}%; {positive ? 'left:50%' : `right:50%`}"></div>
		<div class="center"></div>
	</div>
	<div class="meta">
		<span class="score" class:positive>{score > 0 ? '+' : ''}{score.toFixed(0)}</span>
		<span class="label">{label}</span>
		<span class="conf" style="opacity:{0.35 + 0.65 * confidence}">●</span>
	</div>
</div>

<style>
	.gauge { display: flex; flex-direction: column; gap: 2px; min-width: 120px; }
	.track { position: relative; height: 6px; border-radius: 3px; background: var(--surface-2, #222); overflow: hidden; }
	.fill { position: absolute; top: 0; bottom: 0; background: var(--short); }
	.fill.positive { background: var(--long); }
	.center { position: absolute; left: 50%; top: -1px; bottom: -1px; width: 1px; background: var(--ink-faint); }
	.meta { display: flex; gap: 6px; align-items: baseline; font-size: 12px; }
	.score { font-weight: 700; color: var(--short); font-variant-numeric: tabular-nums; }
	.score.positive { color: var(--long); }
	.label { color: var(--ink-faint); }
	.conf { font-size: 8px; color: var(--pending); }
	.gauge.lg .track { height: 10px; }
	.gauge.lg .meta { font-size: 15px; }
</style>
```

`FactorStrip.svelte`:

```svelte
<script lang="ts">
	import type { FactorOut } from '$lib/api/types';
	import { FACTOR_ORDER, FACTOR_LABELS, biasColor } from './factors';
	let { factors }: { factors: Record<string, FactorOut> } = $props();
</script>

<div class="strip">
	{#each FACTOR_ORDER as key}
		{@const f = factors[key]}
		<div class="cell" style="background:{f ? biasColor(f.value) : 'var(--surface-2)'}"
			title="{FACTOR_LABELS[key]}: {f ? f.value.toFixed(2) : '—'} (w {f ? f.weight : 0})"></div>
	{/each}
</div>

<style>
	.strip { display: inline-flex; gap: 2px; }
	.cell { width: 14px; height: 14px; border-radius: 3px; }
</style>
```

`FactorWaterfall.svelte`:

```svelte
<script lang="ts">
	import type { FactorOut } from '$lib/api/types';
	import { FACTOR_ORDER, FACTOR_LABELS, biasColor } from './factors';
	let { factors, score }: { factors: Record<string, FactorOut>; score: number } = $props();
	const rows = $derived(FACTOR_ORDER.map((key) => {
		const f = factors[key];
		const contribution = f ? f.value * f.weight * 100 : 0;
		return { key, label: FACTOR_LABELS[key], value: f?.value ?? 0, contribution };
	}));
	const maxAbs = $derived(Math.max(10, ...rows.map((r) => Math.abs(r.contribution))));
</script>

<div class="waterfall">
	{#each rows as r}
		<div class="row">
			<span class="name">{r.label}</span>
			<div class="barzone">
				<div class="bar" style="width:{(Math.abs(r.contribution) / maxAbs) * 50}%;
					background:{biasColor(r.value)};
					{r.contribution >= 0 ? 'left:50%' : 'right:50%'}"></div>
				<div class="center"></div>
			</div>
			<span class="val">{r.contribution >= 0 ? '+' : ''}{r.contribution.toFixed(1)}</span>
		</div>
	{/each}
	<div class="row total">
		<span class="name">Bias Score</span>
		<div class="barzone"></div>
		<span class="val">{score > 0 ? '+' : ''}{score.toFixed(0)}</span>
	</div>
</div>

<style>
	.waterfall { display: flex; flex-direction: column; gap: 6px; }
	.row { display: grid; grid-template-columns: 110px 1fr 48px; gap: 8px; align-items: center; font-size: 12px; }
	.name { color: var(--ink-faint); }
	.barzone { position: relative; height: 10px; background: var(--surface-2, #222); border-radius: 3px; }
	.bar { position: absolute; top: 0; bottom: 0; border-radius: 2px; }
	.center { position: absolute; left: 50%; top: 0; bottom: 0; width: 1px; background: var(--ink-faint); }
	.val { text-align: right; font-variant-numeric: tabular-nums; }
	.total { border-top: 1px solid var(--surface-2, #333); padding-top: 6px; font-weight: 700; }
</style>
```

Adjust CSS var names to the actual token set in `apps/web/src/lib/design/tokens.css` (check for `--surface-2` / `--ink-faint` equivalents before using; substitute the project's real tokens).

- [ ] **Step 3:** `npm run check` → 0 errors.
- [ ] **Step 4: Commit** — `feat: bias components (gauge, factor strip, waterfall)`

---

### Task 9: Command Center — rework `/` home page

**Files:**
- Modify: `apps/web/src/routes/+page.svelte` (full rewrite of the page body; keep any shared helpers)
- Reference: existing home page for loading/error state patterns; `apps/web/src/routes/heatmap/+page.svelte` before deletion (sector grouping idiom)

**Interfaces:**
- Consumes: `api.bias()`, `api.calendar()` (next 14 days), Task 8 components.

Page structure (single data load, `onMount`):
1. **Calendar strip** (top): horizontally scrolling chips for the next 14 days of events — date, name, impact color (`high` → `var(--pending)` border), affected-market count. From `api.calendar({ from: today, to: +14d })`.
2. **Bias table** grouped by sector (`sector` field on BiasRow). Each row: symbol + name (link `/market/{symbol}`), `BiasGauge` (sm), `FactorStrip`, regime badge (text chip), confidence %, next-event chip (`{name} in {days_until}d` when present). Default sort: |score| desc within sector, sectors ordered by max |score|. Header toggle: sort by score / confidence / symbol. Filter buttons: All / Physicals / Financials (`market_type`).
3. Keep the page `<svelte:head><title>Command Center · COT_LENS</title></svelte:head>`, eyebrow "williams framework", title "Command Center", subtitle "Markets ranked by Williams Bias Score — commercials, OI, seasonality, trend, macro".
4. Loading skeleton + error retry button, copied from the current extremes page idiom.
5. PDF-export action button: keep whatever export affordance the current home page has, now exporting the bias table (if the existing export util takes a DOM node, point it at the table container; otherwise leave the existing export wiring untouched wherever it lives).

- [ ] **Step 1:** Implement page per above.
- [ ] **Step 2:** `npm run check && npm run build` → clean.
- [ ] **Step 3:** Manual smoke: `npm run dev` with API running; `/` shows ranked gauges. (If no local API/cache, verify via mocked `api` in a quick vitest — but prefer live smoke since data cache exists in `research/data/cache`.)
- [ ] **Step 4: Commit** — `feat: Command Center home — ranked bias table + calendar strip`

---

### Task 10: Scanner page (merges extremes + divergence)

**Files:**
- Create: `apps/web/src/routes/scanner/+page.svelte`
- Delete (after content absorbed): `apps/web/src/routes/extremes/`, `apps/web/src/routes/divergence/`

**Interfaces:**
- Consumes: `api.bias()`, `api.extremes()`, `api.divergence(week)` (existing endpoints stay).

Page: filter-chip row — `Extreme positioning` (|f1| ≥ 0.8), `Divergence` (f6 divergence context via existing `api.divergence(currentISOWeek)` rows), `OI anomaly` (|f3| ≥ 0.5), `Seasonal window` (|f4| ≥ 0.5), `High confidence` (≥ 0.8) — multi-select, AND semantics, applied client-side over the `api.bias()` rows. Table columns: symbol, name, BiasGauge, the four factor values as numeric cells (colored via `biasColor`), regime, link to deep-dive. Reuse the extremes page's table/skeleton CSS wholesale (copy it into the new page before deleting the old route).

- [ ] **Step 1:** Build `/scanner` (copy extremes page as the skeleton, replace data + columns).
- [ ] **Step 2:** Delete `routes/extremes/` and `routes/divergence/` directories.
- [ ] **Step 3:** `npm run check && npm run build` — fix any dangling imports (`grep -rn "extremes\|/divergence" apps/web/src` must show no route links except the API client method).
- [ ] **Step 4: Commit** — `feat: scanner page replaces extremes + divergence routes`

---

### Task 11: Macro & Regime page (merges intelligence + correlation)

**Files:**
- Create: `apps/web/src/routes/macro/+page.svelte`
- Delete (after moving content): `apps/web/src/routes/intelligence/`, `apps/web/src/routes/correlation/`
- Create: `apps/web/src/lib/components/bias/RegimeMap.svelte`

**Interfaces:**
- Consumes: `api.bias()` (regime per market), `api.calendar()`, `api.digest()`, `api.correlation(window)`.
- `RegimeMap` props: `{ rows: BiasRow[] }` — CSS-grid of market tiles grouped by sector, tile color by regime label (`accumulation` → long-tinted, `distribution` → short-tinted, `trending` → `var(--pending)` tint, `ranging`/unknown → neutral surface), tile shows symbol + small score numeral, click navigates to `/market/{symbol}`.

Page layout, four stacked sections: (1) `RegimeMap`; (2) **Economic calendar** — full table of `api.calendar({to: +60d})` rows: date, event, impact chip, affected symbols as links; (3) **Correlation matrix** — move the matrix component/markup wholesale from the current `correlation/+page.svelte` (including its window selector); (4) **AI weekly digest** — move the digest rendering (macro narrative, sector signals, watch markets) from `intelligence/+page.svelte`, dropping that page's market-selector section (superseded by Command Center).

- [ ] **Step 1:** Create `RegimeMap.svelte` + `/macro` page, moving correlation + digest markup/styles in.
- [ ] **Step 2:** Delete `routes/intelligence/` and `routes/correlation/`.
- [ ] **Step 3:** `npm run check && npm run build`; `grep -rn "'/intelligence'\|'/correlation'" apps/web/src` → no hits.
- [ ] **Step 4: Commit** — `feat: macro & regime page replaces intelligence + correlation routes`

---

### Task 12: Research page (evidence + compare)

**Files:**
- Create: `apps/web/src/routes/research/+page.svelte`
- Delete (after moving): `apps/web/src/routes/compare/`

**Interfaces:**
- Consumes: `api.evidence()`, existing compare-page data calls (moved as-is).

Page sections:
1. **Methodology header** — static copy: what the bias score is, the six factors, train/holdout split, and the explicit disclaimer: "Bias scores are positioning context, not trade signals. Factor weights are set on 2010–2019 data and evaluated out-of-sample on 2020–2025."
2. **Factor evidence table** — from `api.evidence()`: rows where `market === 'ALL'`, pivoted: one row per factor, columns = IC train / IC holdout at each horizon (4/8/13w) + hit rates + current weight. Color ICs with `biasColor(ic * 5)`. If the endpoint 404s, render an empty-state card: "Validation study not yet run — `python research/validate_williams.py`".
3. **Per-market reliability** — select a factor, show per-market holdout IC bar list (sorted), so users see where each factor works.
4. **Compare tool** — move the multi-chart comparison UI wholesale from `compare/+page.svelte` into a collapsible section at the bottom (keep its component imports intact).

- [ ] **Step 1:** Build `/research`; move compare content; delete `routes/compare/`.
- [ ] **Step 2:** `npm run check && npm run build`; `grep -rn "'/compare'" apps/web/src` → no hits.
- [ ] **Step 3: Commit** — `feat: research page — factor evidence + compare tool`

---

### Task 13: Market Deep-Dive additions

**Files:**
- Modify: `apps/web/src/routes/market/[symbol]/+page.svelte`

**Interfaces:**
- Consumes: `api.biasDetail(symbol)`, Task 8 `FactorWaterfall`, `BiasGauge`.

Changes to the existing deep-dive (keep chart, position panes, news rail, analogues, seasonality — all existing content stays):
1. **Header**: add `BiasGauge` (lg) next to the market title, from `api.biasDetail(symbol)`.
2. **New "Williams Factors" card** in the right/side panel area (wherever synthesis/regime cards currently render): `FactorWaterfall` + next-event chip + confidence note ("confidence reduced: FOMC in 2d" when `next_event.days_until <= 3` and impact high).
3. **Bias history pane**: a compact line chart of `history` (date, score) rendered with the project's existing chart primitive if it accepts arbitrary series; otherwise an inline SVG polyline (viewBox 0 0 600 80, y = 40 - score * 0.4, x scaled across points, horizontal zero-line, colored `var(--long)`/`var(--short)` by final score sign). Place it under the existing position panes.
4. All fetches wrapped in the page's existing try/catch loading pattern; bias card degrades to skeleton if `biasDetail` fails (page must still work without it).

- [ ] **Step 1:** Implement; `npm run check && npm run build`.
- [ ] **Step 2:** Manual smoke on `/market/GC`.
- [ ] **Step 3: Commit** — `feat: deep-dive factor waterfall + bias history`

---

### Task 14: Chat slide-over, nav rework, route retirement, final verification

**Files:**
- Create: `apps/web/src/lib/components/bias/ChatPanel.svelte`
- Modify: `apps/web/src/routes/+layout.svelte` (nav + panel mount), `apps/web/src/routes/heatmap/` and `apps/web/src/routes/chat/` (delete), `apps/api/src/chat.py` + `packages/ingest/context_builder.py` (factor vector in chat context)

**Interfaces:**
- `ChatPanel` props: none; open/close via exported writable in `apps/web/src/lib/state/` following the existing state-module idiom (`$state`-based module, see `universe.svelte.ts` pattern). Content: move the chat UI (message list, input, quick-starts) wholesale from `routes/chat/+page.svelte` into the panel; panel is a right-side `position:fixed` slide-over (width 420px, `fly` transition, backdrop click closes), toggled by a sidebar button.

Steps:

- [ ] **Step 1:** Update `context_builder.py`: in the per-market context dict, add `"williams_bias": {"score": round(float(last.get("wb_score", 0) or 0), 1), "label": str(last.get("wb_label", "")), "factors": {f"f{i}": round(float(last.get(f"wb_f{i}", 0) or 0), 2) for i in range(1, 7)}}` guarded by column presence. Extend `tests/ingest/test_context_builder.py` with one assertion that the key appears when `wb_score` exists. Run that test file.
- [ ] **Step 2:** Create `ChatPanel.svelte` + chat-open state module; move chat page content in; mount `<ChatPanel />` in `+layout.svelte`.
- [ ] **Step 3:** Rework the `routes` array in `+layout.svelte` to the 6-page IA:

```typescript
const routes = [
	{ href: '/', label: 'Command Center', short: 'CC' },
	{ href: '/market', label: 'Markets', short: 'MK' },   // only if a markets index exists; otherwise omit — market pages reached from tables
	{ href: '/scanner', label: 'Scanner', short: 'SC' },
	{ href: '/macro', label: 'Macro & Regime', short: 'MR' },
	{ href: '/research', label: 'Research', short: 'RS' },
	{ href: '/alerts', label: 'Alerts', short: '🔔' }
];
```

(Check whether `/market` without a symbol currently renders; if not, drop that entry — the sidebar's existing per-symbol MarketList already covers navigation.) Add a "Chat" button beneath the route list that opens the panel instead of navigating.

- [ ] **Step 4:** Delete `routes/heatmap/` and `routes/chat/`. `grep -rn "'/heatmap'\|'/chat'\|'/extremes'\|'/divergence'\|'/compare'\|'/correlation'\|'/intelligence'" apps/web/src` → zero route-link hits.
- [ ] **Step 5:** Alerts page: add `wb_score` as a selectable alert metric if the alert rule builder is metric-driven (check `apps/web/src/routes/alerts/+page.svelte` + `packages/ingest/alerts.py`; the backend `alerts.py` evaluates rules against annotated frames — add `"wb_score"` to its allowed metric names and one test case in the alerts test file if one exists, else in `tests/ingest/test_williams.py`).
- [ ] **Step 6:** Full verification:
  - `.venv/bin/python -m pytest tests -v` → all green.
  - `cd apps/web && npm run check && npm run build` → clean.
  - Live smoke: API up, walk all six pages + a market page + chat panel.
- [ ] **Step 7:** Update `README.md`: status section now describes COT_LENS_v2 (bias engine, 6 pages, validation study pointer to the spec).
- [ ] **Step 8: Commit** — `feat: chat slide-over + 6-page nav; retire legacy routes (COT_LENS_v2)`

---

## Self-Review Notes

- Spec §1 factors → Tasks 1–2; §1 TFF substitution → `_spec_net`/`_is_financial` handle it and Task 1 tests cover financial frames; §2 validation → Task 5; §3 events → Task 3 (CPI/NFP documented as extension point — deliberate, noted in task); §4 pipeline/API → Tasks 4, 6; §5 pages → Tasks 9–14; §6 testing → embedded per task.
- Seasonality F4 no-look-ahead is tested explicitly (first year must be zero).
- `wb_confidence` event penalty lives in `apply_event_context` (summary-level), matching spec "confidence displayed, not multiplied"; per-bar history confidence intentionally excludes event penalty.
- Type names consistent across tasks: `BiasRow/BiasDetail/FactorOut/EventOut/EvidenceRow/EvidenceResponse` (Py + TS), `wb_f1..wb_f6/wb_score/wb_confidence/wb_label` columns, `FACTOR_NAMES`/`WEIGHTS` ordering shared via `enumerate(..., start=1)`.
