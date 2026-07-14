# tests/ingest/test_api_bias.py
"""API surface tests for the bias endpoints with a stubbed bundle."""
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from ingest import events, williams
from tests.ingest.test_williams import _frame


@pytest.fixture()
def client(monkeypatch):
    from src import main as api_main
    from src.data import Bundle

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
