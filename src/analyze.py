"""Measure the gap between a last-price backtest fill and a real taker fill on Kalshi.

For every hourly bar before a market closes, compare three entry prices for
buying one YES contract at the end of the bar:
  last  = the last traded price (what most backtests assume)
  mid   = (best bid + best ask) / 2
  ask   = the best YES ask (what a market order actually pays)
plus Kalshi's general taker fee, ceil-free form 0.07 * P * (1 - P) per contract.
The NO side is the mirror (pay 1 - bid instead of 1 - last).

Writes results/summary.json and results/by_*.csv.
"""
import csv
import glob
import json
import os
import statistics as st
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "raw")
OUT = os.path.join(ROOT, "results")
FEE_COEF = 0.07


def fee(p):
    return FEE_COEF * p * (1 - p)


def f(x):
    return None if x is None else float(x)


def ts(iso):
    return int(datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp())


def hours_bucket(h):
    if h <= 6:
        return "0-6h"
    if h <= 24:
        return "6-24h"
    if h <= 72:
        return "24-72h"
    return "72h+"


def price_bucket(p):
    for lo, hi in [(0, .15), (.15, .35), (.35, .65), (.65, .85), (.85, 1.01)]:
        if lo <= p < hi:
            return f"{int(lo*100):02d}-{min(int(hi*100), 100):02d}c"


def bars(path):
    """Yield one dict per usable bar. Also yields None for bars with no two-sided book."""
    d = json.load(open(path))
    m = d["market"]
    close = ts(m["close_time"])
    series = os.path.basename(os.path.dirname(path))
    carried = None  # last trade price carried forward, as a last-price backtest would
    for c in d["candlesticks"]:
        end = c["end_period_ts"]
        if end >= close:
            continue  # book empties at close, drop
        bid = f(c.get("yes_bid", {}).get("close_dollars"))
        ask = f(c.get("yes_ask", {}).get("close_dollars"))
        traded = f((c.get("price") or {}).get("close_dollars"))
        if traded is not None:
            carried = traded
        last = carried
        vol = float(c.get("volume_fp") or 0)
        two_sided = bid is not None and ask is not None and 0 < bid < ask < 1
        if not two_sided or last is None or not (0 < last < 1):
            yield {"series": series, "usable": False}
            continue
        yield {
            "series": series, "usable": True, "ticker": m["ticker"],
            "bid": bid, "ask": ask, "last": last, "vol": vol,
            "hours": (close - end) / 3600,
        }


def metrics(rows):
    n = len(rows)
    spread = [100 * (r["ask"] - r["bid"]) for r in rows]
    yes_gap = [100 * (r["ask"] - r["last"]) for r in rows]          # pay ask, backtest paid last
    no_gap = [100 * (r["last"] - r["bid"]) for r in rows]           # pay 1-bid, backtest paid 1-last
    mid_gap = [100 * (r["ask"] - (r["ask"] + r["bid"]) / 2) for r in rows]
    fee_yes = [100 * fee(r["ask"]) for r in rows]
    hurdle_yes = [g + fe for g, fe in zip(yes_gap, fee_yes)]
    outside = sum(1 for r in rows if r["last"] < r["bid"] or r["last"] > r["ask"])
    # one-way cost of a taker entry, averaged over buying YES and buying NO
    both = [(y + nn) / 2 + 100 * fee(r["ask"]) / 2 + 100 * fee(1 - r["bid"]) / 2
            for y, nn, r in zip(yes_gap, no_gap, rows)]
    return {
        "bars": n,
        "markets": len({r["ticker"] for r in rows}),
        "median_spread_c": round(st.median(spread), 2),
        "mean_spread_c": round(st.mean(spread), 2),
        "mean_yes_gap_vs_last_c": round(st.mean(yes_gap), 2),
        "mean_no_gap_vs_last_c": round(st.mean(no_gap), 2),
        "mean_yes_gap_vs_mid_c": round(st.mean(mid_gap), 2),
        "mean_fee_c": round(st.mean(fee_yes), 2),
        "mean_yes_hurdle_c": round(st.mean(hurdle_yes), 2),
        "mean_taker_cost_both_sides_c": round(st.mean(both), 2),
        "pct_last_outside_quote": round(100 * outside / n, 1),
        "pct_hurdle_ge_3c": round(100 * sum(h >= 3 for h in hurdle_yes) / n, 1),
    }


def write_group(rows, key, name, order=None):
    groups = {}
    for r in rows:
        groups.setdefault(key(r), []).append(r)
    keys = order or sorted(groups)
    out = []
    for k in keys:
        if k in groups:
            out.append({"group": k, **metrics(groups[k])})
    with open(os.path.join(OUT, f"by_{name}.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(out[0].keys()))
        w.writeheader()
        w.writerows(out)
    return out


def main():
    os.makedirs(OUT, exist_ok=True)
    allbars = []
    for p in sorted(glob.glob(os.path.join(RAW, "*", "*.json"))):
        allbars.extend(bars(p))
    rows = [b for b in allbars if b["usable"]]
    summary = metrics(rows)
    summary["bars_before_close_total"] = len(allbars)
    summary["pct_bars_with_two_sided_book"] = round(100 * len(rows) / len(allbars), 1)
    traded = [r for r in rows if r["vol"] > 0]
    idle = [r for r in rows if r["vol"] == 0]
    summary["pct_bars_no_trade"] = round(100 * len(idle) / len(rows), 1)
    summary["idle_pct_last_outside_quote"] = metrics(idle)["pct_last_outside_quote"]
    summary["traded_pct_last_outside_quote"] = metrics(traded)["pct_last_outside_quote"]
    summary["fee_coef"] = FEE_COEF
    closes = sorted(json.load(open(p))["market"]["close_time"][:10]
                    for p in glob.glob(os.path.join(RAW, "*", "*.json")))
    summary["first_close"], summary["last_close"] = closes[0], closes[-1]
    summary["series"] = sorted({r["series"] for r in rows})
    with open(os.path.join(OUT, "summary.json"), "w") as fh:
        json.dump(summary, fh, indent=2)
    write_group(rows, lambda r: r["series"], "series")
    write_group(rows, lambda r: hours_bucket(r["hours"]), "hours_to_close",
                ["0-6h", "6-24h", "24-72h", "72h+"])
    write_group(rows, lambda r: price_bucket(r["last"]), "price")
    write_group(rows, lambda r: "traded" if r["vol"] > 0 else "no_trade", "activity")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
