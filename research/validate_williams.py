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
    """Spearman information coefficient; NaN when < 30 paired observations."""
    mask = factor.notna() & fwd.notna()
    if mask.sum() < 30:
        return float("nan")
    ic, _ = spearmanr(factor[mask], fwd[mask])
    return float(ic)


def _hit_rate(factor: pd.Series, fwd: pd.Series) -> float:
    mask = factor.notna() & fwd.notna()
    if mask.sum() < 30:
        return float("nan")
    f, r = factor[mask], fwd[mask]
    active = f != 0
    if active.sum() == 0:
        return float("nan")
    return float((np.sign(f[active]) == np.sign(r[active])).mean())


def evidence_table(annotated: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Per-factor, per-market, per-horizon IC + hit rate, split train/holdout."""
    rows = []
    pooled: dict[str, list[pd.DataFrame]] = {}
    for sym, df in annotated.items():
        if df.empty or "wb_score" not in df.columns:
            continue
        d = df.copy()
        for wk, bars in HORIZONS.items():
            d[f"fwd_{wk}"] = d["close"].shift(-bars) / d["close"] - 1.0
        d["split"] = np.where(d["date"].dt.year <= TRAIN_END_YEAR, "train", "holdout")
        for split, g in d.groupby("split"):
            for name, col in _COLS.items():
                for wk in HORIZONS:
                    f, fwd = g[col], g[f"fwd_{wk}"]
                    rows.append({
                        "factor": name, "horizon_weeks": wk, "market": sym,
                        "split": split, "ic": compute_ic(f, fwd),
                        "hit_rate": _hit_rate(f, fwd),
                        "n": int((f.notna() & fwd.notna()).sum()),
                    })
            pooled.setdefault(split, []).append(
                g[[*_COLS.values()] + [f"fwd_{wk}" for wk in HORIZONS]])
    for split, frames in pooled.items():
        allg = pd.concat(frames, ignore_index=True)
        for name, col in _COLS.items():
            for wk in HORIZONS:
                f, fwd = allg[col], allg[f"fwd_{wk}"]
                rows.append({
                    "factor": name, "horizon_weeks": wk, "market": "ALL",
                    "split": split, "ic": compute_ic(f, fwd),
                    "hit_rate": _hit_rate(f, fwd),
                    "n": int((f.notna() & fwd.notna()).sum()),
                })
    return pd.DataFrame(rows)


def suggest_weights(evidence: pd.DataFrame) -> dict[str, float]:
    """Weights from pooled train ICs at the 8-week horizon; {} if no edge."""
    sel = evidence[(evidence["market"] == "ALL") & (evidence["split"] == "train")
                   & (evidence["horizon_weeks"] == 8)
                   & (evidence["factor"] != "composite")]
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
    print(json.dumps(weights or {"note": "all train ICs <= 0; keep a-priori weights"},
                     indent=2))


if __name__ == "__main__":
    main()
