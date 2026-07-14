# COT Dashboard — `COT_LENS_v2`

Quantitative Commitment-of-Traders intelligence dashboard built on the Larry Williams framework. Every market gets a deterministic **Williams Bias Score** (−100..+100) from six signed factors — commercial positioning (WILLCO + COT Index), smart/dumb-money spread, open-interest quality, seasonality, trend/regime, and positioning momentum — plus a confidence modifier aware of macro-event proximity. Factor weights come from a train/holdout validation study (see below). No auto-signals, no P&L claims: the score is positioning context with a factor-level audit trail.

Design docs: [docs/superpowers/specs/2026-07-14-williams-quant-rework-design.md](docs/superpowers/specs/2026-07-14-williams-quant-rework-design.md) (v2 spec), [PLAN.md](PLAN.md) (v1 lens design), [research/findings.md](research/findings.md) (why mechanized COT signals were abandoned).

## Status

**COT_LENS_v2 — Williams quantitative rework.** Six pages: Command Center (ranked bias table + event calendar), Market Deep-Dive (factor waterfall + bias history), Scanner, Macro & Regime, Research (validation evidence), Alerts. Chat analyst is a slide-over panel on every page.

Factor weights were fit on 2010–2019 pooled ICs and graded untouched on the 2020+ holdout (`research/validate_williams.py` → `evidence.parquet`, rendered on the Research page). The trend/regime factor earned zero weight in-sample and is used only as a context gate — reported honestly, per the Phase 0 lesson.

## Phase 1 quickstart

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

The Phase 0 notebook still runs ([research/notebooks/phase0_strategy_validation.ipynb](research/notebooks/phase0_strategy_validation.ipynb)) and is kept as a historical record of the gate failure.

### What's being built in Phase 1

1. **Zone engine** (`packages/ingest/zones.py`) — five "attention lenses" (extreme positioning, price divergence, sector outlier, momentum shift, hedger/speculator imbalance). No buy/sell signals; the engine surfaces *where to look*.
2. **News correlator** (`packages/ingest/news.py` + `news_taxonomy.py`) — pulls yfinance ticker news + USDA WASDE + EIA + FOMC/OPEC calendars + FRED releases. Keyword-tagged to markets via a deterministic taxonomy. No NLP, no sentiment classification.
3. **Data spine** — Parquet on R2, FastAPI origin with `/today`, `/market/:sym`, `/heatmap`, `/divergence/:week`, `/news/:sym`.

### Data-source notes

- **CFTC**: disaggregated futures-only archive (free, public). Schema changed in 2015 — we key off the stable `As_of_Date_In_Form_YYMMDD` column.
- **Prices**: Yahoo Finance via `yfinance`. Stooq added per-symbol captcha + apikey requirement in 2025; yfinance keeps the §0.3 capital stop ($0 spend) intact.
- **News**: yfinance ticker news + USDA / EIA / FOMC / OPEC / FRED — all free.
- **Universe**: 23 physicals (grains, energy, metals, softs, meats). Financials (TFF report) are deferred per §11 Q3.

## Layout

```
packages/ingest/        # Reusable Python modules (will outlive Phase 0)
research/notebooks/     # Phase 0 validation notebook
research/data/cache/    # Local re-downloadable cache (gitignored)
PLAN.md                 # Master design document — single source of truth
```

## Phase 0 stop-losses

Per PLAN.md §0.3:
- **Time stop:** if Phase 0 backtest is not working by 2026-06-15 → pause build.
- **Process stop:** any C-grade trading session during this window → freeze build for 7 days.
- **Capital stop:** $0 spent on vendors/hosting until first signal validates.
