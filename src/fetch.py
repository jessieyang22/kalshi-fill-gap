"""Pull settled Kalshi markets and their hourly candlesticks from the public API.

No login or API key is needed. Raw JSON goes to data/raw/ (gitignored, so the
repo does not redistribute Kalshi data). Rerun this to rebuild the sample.

    python src/fetch.py --per-series 150
"""
import argparse
import json
import os
import time
import urllib.parse
import urllib.request
from datetime import datetime

BASE = "https://api.elections.kalshi.com/trade-api/v2"
UA = {"User-Agent": "kalshi-fill-gap research script"}
SERIES = ["KXNFLGAME", "KXNBAGAME", "KXNCAAFGAME", "KXNHLGAME", "KXHIGHNY"]
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "raw")


def get(path, params, tries=4):
    url = f"{BASE}{path}?{urllib.parse.urlencode(params)}"
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except Exception:
            if i == tries - 1:
                raise
            time.sleep(2 * (i + 1))


def ts(iso):
    return int(datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp())


def settled_markets(series, n):
    out, cursor = [], None
    while len(out) < n:
        params = {"series_ticker": series, "status": "settled", "limit": 200}
        if cursor:
            params["cursor"] = cursor
        d = get("/markets", params)
        for m in d.get("markets", []):
            if float(m.get("volume_fp") or 0) > 0 and m.get("result") in ("yes", "no"):
                out.append(m)
        cursor = d.get("cursor")
        if not cursor or not d.get("markets"):
            break
        time.sleep(0.2)
    return out[:n]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-series", type=int, default=150)
    a = ap.parse_args()
    for s in SERIES:
        os.makedirs(os.path.join(RAW, s), exist_ok=True)
        mkts = settled_markets(s, a.per_series)
        print(s, len(mkts), "markets")
        for m in mkts:
            f = os.path.join(RAW, s, m["ticker"] + ".json")
            if os.path.exists(f):
                continue
            start, end = ts(m["open_time"]), ts(m["close_time"])
            # hourly candles, capped at the last 21 days before close
            start = max(start, end - 21 * 86400)
            c = get(f"/series/{s}/markets/{m['ticker']}/candlesticks",
                    {"start_ts": start, "end_ts": end, "period_interval": 60})
            with open(f, "w") as fh:
                json.dump({"market": m, "candlesticks": c.get("candlesticks", [])}, fh)
            time.sleep(0.12)


if __name__ == "__main__":
    main()
