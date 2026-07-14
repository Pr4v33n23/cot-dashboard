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
