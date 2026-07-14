---
title: COT_LENS_v2 — Williams Quantitative Intelligence Rework
status: APPROVED
created: 2026-07-14
approved: 2026-07-14
authority: User-directed rework — quantitative Williams-framework dashboard
sources: Williams "Trade Stocks & Commodities with the Insiders" 2005, Williams "Long-Term Secrets" ch.7/12, Briese 2008 ch.4-7, Upperman 2008 ch.6, research/findings.md
supersedes: extends PLAN.md (COT_LENS_v1); does not reopen PLAN_v1_archived.md signal engine
tags: [design, cot, williams, quant, full-redesign]
---

# COT_LENS_v2 — Williams Quantitative Intelligence Rework

> **Mandate:** Rework the dashboard into a quantitative Commitment-of-Traders
> intelligence product built on Larry Williams' actual framework: commercial
> positioning as a *bias*, qualified by open interest behavior, seasonality,
> trend/regime context, and macro-event awareness. The output is a signed
> composite **Williams Bias Score** per market — decision support with a
> factor-level audit trail, not trade signals.

## Constraints inherited from project history

1. **Phase 0 evidence stands** ([research/findings.md](../../../research/findings.md)):
   mechanized Williams triggers failed the backtest gate (best OOS Sharpe 0.44,
   0/23 markets). This rework therefore produces a **bias score**, never
   entry/exit signals, and never makes P&L claims.
2. **No look-ahead:** all factors use only data available at each CFTC release
   (+3-day release offset, same discipline as Phase 0).
3. **Deterministic scoring path:** no LLM output feeds the score. AI writes
   narrative *about* the score (digest, chat), never *into* it.
4. **Capital stop unchanged:** free data sources only (CFTC, yfinance, USDA,
   EIA, FRED, static calendars).

## 1. Composite bias engine — `packages/ingest/williams.py`

Weekly, per market: six signed factors, each normalized to −1..+1, combined
with fixed weights into a **Williams Bias Score ∈ [−100, +100]**
(−100 max bearish, +100 max bullish), plus a **confidence ∈ [0, 1]** displayed
alongside but never multiplied into the score.

| # | Factor | Source | Computation |
|---|--------|--------|-------------|
| F1 | Commercial positioning | Williams WILLCO; Upperman COT Index | Blend (mean) of: (a) WILLCO = %R-stochastic of `net_commercials / open_interest` over 26 weeks; (b) existing 3-year COT Index (`indicators.cot_index`). Rescaled 0..100 → −1..+1. High commercial buying → positive. |
| F2 | Smart vs dumb money | Williams ch.12 | Signed percentile spread: commercial 3y percentile minus mean(managed-money, nonreportable) 3y percentile. Generalizes existing zone A5 into a continuous signed value. |
| F3 | Open interest quality | Williams' OI rules | Signed from *who drives* OI change (4-week): OI rising + commercials accumulating → positive (absorption); OI rising + spec-driven → negative (crowding); OI contracting sharply (>1σ) → pulls toward 0 and flags "liquidation" in the factor detail. |
| F4 | Seasonality | Williams ch.7 | Historical same-calendar-week mean forward 4-week return (existing seasonality module data), scaled by hit-rate consistency: `sign(mean_ret) × min(1, |mean_ret|/σ) × (2×hit_rate − 1)` clipped to −1..+1. |
| F5 | Trend / regime | "COT bias needs price agreement" | Combination of HMM `regime_label` and price-vs-SMA(10/18) structure, signed by trend direction. Additionally acts as **context gate**: F1/F2 contributions ×1.25 when regime ∈ {accumulation, ranging}, ×0.75 when the score's sign fights a high-confidence trending regime. Multipliers applied pre-summation, documented in the factor payload. |
| F6 | Positioning momentum & divergence | Briese ch.5/7 | COT-index 4-week ROC decile position (existing A4 math, signed) + comm/spec divergence streak (existing `annotate_divergence`), signed by the direction commercials are moving. Mean of the two components. |

**Composite:** `score = 100 × Σ(wᵢ × fᵢ) / Σwᵢ` with fixed weights `wᵢ` set by
the validation study (§2). Weights live as constants in `williams.py` with the
IC evidence cited inline.

**Confidence modifier (0–1, displayed only):** starts at 1.0, degraded by:
high-impact event within 3 days for that market (−0.3), HMM max-probability
< 0.5 (−0.2), < 3y of data history (−0.3), any factor NaN (−0.1 each). Floor 0.

**Financials (TFF):** same engine with role substitution — Dealer net replaces
commercial net, Asset Manager replaces managed money, nonreportable unchanged.
F1's WILLCO uses the dealer net book: `(lf_long − lf_short) / open_interest`.
Seasonality and OI factors unchanged. This replaces the current zero-fill
exclusion of financial markets in `zones.py`.

**Labels:** score ≥ +60 "strong bullish bias", +25..+60 "bullish bias",
−25..+25 "neutral", symmetric on the bearish side. No "buy/sell" wording
anywhere in code or UI.

## 2. Validation study — `research/validate_williams.py`

One-time (re-runnable) study over 2010–2025 weekly data, all markets:

- **Split:** train = 2010–2019, holdout = 2020–2025. Weights are chosen on
  train only; holdout results are reported untouched.
- **Metric:** Spearman IC of each factor (and the composite) vs forward
  4/8/13-week returns, per market and pooled; plus decile forward-return
  spreads and directional hit rates.
- **Weight rule:** `wᵢ = max(0, pooled train IC at 8w)` normalized, then
  sign-sanity-checked against the literature; a factor with no train edge gets
  weight ≈ 0 and the Research page states that plainly.
- **Output:** `research/data/cache/evidence.parquet` (per-factor, per-market,
  per-horizon IC + hit rate + decile spreads, train and holdout separately),
  consumed by `GET /evidence` and the Research page.
- Companion notebook `research/notebooks/williams_validation.ipynb` for the
  narrative version (charts, methodology writeup).

## 3. Macro events — `packages/ingest/events.py`

Unify existing FOMC/OPEC/WASDE/EIA/FRED calendar logic from `news.py` into a
forward-looking calendar module:

- `Event {date, name, category, impact: high|medium|low, markets: [sym]}`
- Static per-market impact mapping (FOMC → GC/SI/ZN/6E/ES…; WASDE → grains,
  meats; EIA → energy; OPEC → energy; CPI/NFP → metals + financials).
- Feeds: Command Center calendar strip, per-market "event sensitivity" flag,
  and the confidence modifier in §1.
- Deterministic: the calendar never predicts outcomes, only proximity.

## 4. Pipeline & API

Bundle build (existing lifespan/`_bundle()` path) gains a williams pass after
zones/regime annotation: per-symbol factor columns + composite score history,
plus a `bias.parquet` summary written next to `synthesis.parquet`.

New FastAPI endpoints (existing ones unchanged; `/today` reordered by |score|):

- `GET /bias` → `[{symbol, score, label, confidence, factors: {f1..f6: {value, weight, detail}}, regime, next_event}]`
- `GET /bias/{symbol}` → factor breakdown + weekly score history (for the
  deep-dive bias pane)
- `GET /calendar?from&to&symbol` → unified event list
- `GET /evidence` → validation study payload for the Research page

Chat context builder gains the factor vector so the analyst can explain scores.

## 5. Frontend redesign — 11 pages → 6 (SvelteKit)

| Page | Route | Content | Absorbs |
|------|-------|---------|---------|
| Command Center | `/` | Ranked bias table: score gauge, 6-cell factor strip, regime badge, confidence, next-event chip; sector grouping; calendar strip | today, heatmap |
| Market Deep-Dive | `/market/[symbol]` | Existing chart + position panes; new factor waterfall, bias-score history pane, seasonality overlay, analogues, news rail | market, seasonality |
| Scanner | `/scanner` | Filterable: extreme WILLCO, divergence streaks, OI anomalies, seasonal windows opening | extremes, divergence |
| Macro & Regime | `/macro` | Regime map (all markets), economic calendar, correlation matrix, AI weekly digest | intelligence, correlation |
| Research | `/research` | Factor ICs, score-decile forward returns, per-market reliability, compare tool, methodology | compare (+ new evidence) |
| Alerts | `/alerts` | Existing CRUD + new bias-score conditions ("CL bias crosses +60") | alerts |

- **Chat** becomes a slide-over panel available on every page; `/chat` route
  deleted.
- **PDF export** survives as an action on Command Center and Deep-Dive.
- **Deleted routes:** `heatmap`, `divergence`, `extremes`, `compare`,
  `correlation`, `intelligence`, `chat` (contents merged per table above).
- New components: `BiasGauge`, `FactorStrip`, `FactorWaterfall`, `RegimeMap`,
  `EventCalendar`, `EvidencePanel`, `ChatPanel` (slide-over).
- Design language unchanged (PLAN §4 tokens); score coloring uses a diverging
  bearish↔neutral↔bullish ramp distinct from the attention purple.

## 6. Testing

- Pytest per factor in `tests/ingest/test_williams.py`: synthetic frames with
  known extremes must produce known signs and magnitudes; gate-multiplier
  cases; TFF role substitution; NaN/short-history confidence degradation.
- `tests/ingest/test_events.py`: calendar parsing, impact mapping, proximity
  flags.
- Validation script smoke test on cached data (skipped if cache absent, same
  pattern as existing ingest tests).
- API schema tests for the four new endpoints.
- Frontend: `npm run check` + build must pass; routes render with mock data.

## 7. Explicitly out of scope

- Trade signals, entries/exits, position sizing, P&L claims.
- Real-time/intraday data; cadence stays weekly (CFTC) + daily (news).
- Adaptive/learned weights (rolling IC, ML) — rejected for overfitting risk.
- Paid data vendors.
- Phone-width responsive (tablet+ only, unchanged).

## 8. Success criteria

1. `GET /bias` returns a signed score + 6-factor breakdown for every market
   (physicals **and** financials) with no look-ahead.
2. Validation study runs end-to-end and its holdout results render on the
   Research page — including any null results, reported honestly.
3. The 6-page IA is live; deleted routes 404 or redirect; all existing tests
   plus the new suites pass.
4. A trader can answer in 90 seconds: *"Which markets have the strongest
   commercial-backed bias right now, what's driving it factor-by-factor, and
   what macro event could invalidate it this week?"*
