import json
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))
import analyze  # noqa: E402


def candle(end, bid, ask, price, vol):
    return {"end_period_ts": end, "volume_fp": str(vol),
            "yes_bid": {"close_dollars": bid}, "yes_ask": {"close_dollars": ask},
            "price": {"close_dollars": price}}


def test_fee_peaks_at_half():
    assert abs(analyze.fee(0.5) - 0.0175) < 1e-12
    assert analyze.fee(0.9) < analyze.fee(0.5)


def test_bars_carry_forward_and_filters(tmp_path):
    d = tmp_path / "KXTEST"
    d.mkdir()
    close = 1_000_000 + 4 * 3600
    iso = datetime.fromtimestamp(close, timezone.utc).isoformat()
    m = {"ticker": "T1", "close_time": iso, "result": "yes"}
    c = [
        candle(1_000_000, "0.40", "0.42", "0.42", 10),      # traded
        candle(1_003_600, "0.45", "0.47", None, 0),         # no trade, last carried 0.42 (outside quote)
        candle(1_007_200, "0.00", "1.00", None, 0),         # no two-sided book
        candle(close, "0.50", "0.52", "0.51", 5),           # at close, dropped
    ]
    p = d / "T1.json"
    p.write_text(json.dumps({"market": m, "candlesticks": c}))
    rows = list(analyze.bars(str(p)))
    assert len(rows) == 3
    usable = [r for r in rows if r["usable"]]
    assert len(usable) == 2
    assert usable[1]["last"] == 0.42 and usable[1]["bid"] == 0.45
    met = analyze.metrics(usable)
    assert met["pct_last_outside_quote"] == 50.0
    assert met["mean_yes_gap_vs_last_c"] == round((0 + 5) / 2, 2)


def test_buckets():
    assert analyze.hours_bucket(3) == "0-6h"
    assert analyze.hours_bucket(100) == "72h+"
    assert analyze.price_bucket(0.5) == "35-65c"
    assert analyze.price_bucket(0.99) == "85-100c"
