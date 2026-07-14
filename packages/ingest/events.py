# packages/ingest/events.py
"""Forward-looking macro-event calendar — COT_LENS_v2.

Unifies the static event dates already curated in news.py into one calendar
consumed by /calendar, the Command Center strip, and the bias confidence
penalty. Deterministic: proximity only, never outcome prediction.

Extension point: add CPI/NFP (BLS schedule) as another (dates, name,
category, impact, markets) block in _BLOCKS when curated dates are added.
"""
from __future__ import annotations

import pandas as pd

from ingest.news import (
    FOMC_DATES_2024_2026,
    FOMC_MARKETS,
    OPEC_DATES_2024_2026,
    OPEC_MARKETS,
    WASDE_DATES_2024_2026,
    WASDE_MARKETS,
)
from ingest.universe import UNIVERSE

HIGH_IMPACT_PENALTY = 0.3
PROXIMITY_DAYS = 3

_FINANCIALS = [c.symbol for c in UNIVERSE if c.market_type == "financial"]
_ENERGY = [c.symbol for c in UNIVERSE if c.sector == "energy"]

_BLOCKS = [
    (FOMC_DATES_2024_2026, "FOMC meeting / statement", "fomc", "high",
     sorted(set(FOMC_MARKETS) | set(_FINANCIALS))),
    (OPEC_DATES_2024_2026, "OPEC+ ministerial meeting", "opec", "high",
     list(OPEC_MARKETS)),
    (WASDE_DATES_2024_2026, "USDA WASDE report", "wasde", "high",
     list(WASDE_MARKETS)),
]


def _eia_wednesdays() -> list[str]:
    span = pd.date_range("2024-01-03", "2026-12-30", freq="W-WED")
    return [d.strftime("%Y-%m-%d") for d in span]


def build_calendar() -> pd.DataFrame:
    """Full event calendar: date, name, category, impact, markets."""
    rows = []
    for dates, name, category, impact, markets in _BLOCKS:
        for d in dates:
            rows.append({"date": pd.Timestamp(d), "name": name,
                         "category": category, "impact": impact,
                         "markets": list(markets)})
    for d in _eia_wednesdays():
        rows.append({"date": pd.Timestamp(d), "name": "EIA Weekly Petroleum Status",
                     "category": "eia", "impact": "medium",
                     "markets": list(_ENERGY)})
    return pd.DataFrame(rows).sort_values("date").reset_index(drop=True)


def next_event_for(calendar: pd.DataFrame, symbol: str,
                   asof: pd.Timestamp) -> dict | None:
    """Nearest upcoming event affecting `symbol` at `asof`, or None."""
    upcoming = calendar[(calendar["date"] >= asof)
                        & calendar["markets"].apply(lambda m: symbol in m)]
    if upcoming.empty:
        return None
    row = upcoming.iloc[0]
    return {
        "date": row["date"],
        "name": str(row["name"]),
        "category": str(row["category"]),
        "impact": str(row["impact"]),
        "days_until": int((row["date"] - asof.normalize()).days),
    }


def event_proximity_penalty(calendar: pd.DataFrame, symbol: str,
                            asof: pd.Timestamp,
                            within_days: int = PROXIMITY_DAYS) -> float:
    """Confidence penalty when a high-impact event is imminent for `symbol`."""
    nxt = next_event_for(calendar, symbol, asof)
    if nxt and nxt["impact"] == "high" and nxt["days_until"] <= within_days:
        return HIGH_IMPACT_PENALTY
    return 0.0
