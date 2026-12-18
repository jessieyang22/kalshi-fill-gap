# kalshi-fill-gap

How far a last-price backtest on Kalshi is from what a taker order really pays, measured on 725 settled markets from Kalshi's public API.

## Why this exists

[Asterline](https://asterlinetrading.com) (YC W27, New York) builds autonomous AI research agents that look for and validate trading edges on prediction markets ([YC page](https://www.ycombinator.com/companies/asterline)). Any agent that proposes an edge needs a backtest that charges the right entry price. On Kalshi the easy choice is the last traded price, because it is the one number every candle has. This repo measures how much that choice understates cost, so an edge can be checked against a realistic hurdle before it trades live.

This is not a test of Asterline's system. It measures the market data any Kalshi backtester has to model.

## What it does

1. `src/fetch.py` pulls settled markets from five Kalshi series through the public, no-login API (`api.elections.kalshi.com/trade-api/v2`), then pulls hourly candlesticks for each one, up to 21 days before close. Raw JSON stays in `data/raw/` and is gitignored, so this repo does not redistribute Kalshi data.
2. `src/analyze.py` goes bar by bar. At the end of each hour before close it compares three entry prices for one YES contract.
   - last, the last traded price carried forward through hours with no trades, which is what a last-price backtest uses
   - mid, the average of best bid and best ask
   - ask, the best YES ask, which is what a market order pays

   Buying NO is the mirror image (a taker pays 1 minus the bid, the backtest pays 1 minus last). It adds Kalshi's general taker fee, 0.07 x P x (1 - P) per contract, from the [Kalshi fee schedule](https://kalshi.com/docs/kalshi-fee-schedule.pdf). Bars with no two-sided book, and every bar at or after close, are dropped.
3. It writes `results/summary.json` and breakdowns by series, hours to close, price level, and whether the hour had any trades.

Series used are NFL games (KXNFLGAME), NBA games (KXNBAGAME), college football games (KXNCAAFGAME), NHL games (KXNHLGAME), and the NYC daily high temperature (KXHIGHNY), the 150 most recent settled markets with volume in each.

## Results

<!-- results -->
Sample is 725 markets that closed between 2026-11-09 and 2026-12-18, and 100924 hourly bars with a two-sided book (91.2% of all bars before close).

- A taker entry costs 2.7 cents per contract more than a last-price backtest assumes, averaged over buying YES and buying NO. That is half the quoted spread plus the fee. The mean quoted spread is 2.58 cents (median 1.0) and the mean taker fee is 1.41 cents.
- The gap is lopsided by side. Buying YES at the ask costs only 0.17 cents more than last on average, because most prints happen at the ask. Buying NO costs 2.41 cents more, because the backtest gives it the far side of the spread for free.
- Mid is not a safe fix for the YES side. The ask sits 1.29 cents above mid on average, so a mid-price backtest understates a YES entry more than a last-price one does.
- The last price sat outside the live bid and ask in 14.7% of bars. In hours with no trade (28.2% of bars) it was outside the quote 32.8% of the time, against 7.6% in hours that traded. A backtest filling at those prices fills at a level nobody was quoting.
- Costs fall as the event gets closer. With 72h+ to close the mean spread is 3.46 cents and the last price is stale (outside the quote) in 19.9% of bars. Inside 0-6h the spread is 1.09 cents and stale bars drop to 2.1%.
- By series, the mean taker cost per contract is 3.02 cents for NBA, 2.95 for college football, 2.82 for NHL, 2.47 for NFL, and 1.54 for NYC high temperature.
- For a YES buyer the hurdle (ask minus last, plus fee) is 3 cents or more in 7.5% of bars, rising to 15.5% in hours with no trade.
<!-- /results -->

Full tables are in `results/by_series.csv`, `results/by_hours_to_close.csv`, `results/by_price.csv`, and `results/by_activity.csv`.

## What this means for a backtest

- Charge the ask (or 1 minus bid for NO) plus the fee, not last or mid.
- Treat any signal that fires in an hour with no trades with suspicion. A third of those bars have a last price nobody would trade at.
- Require a candidate edge to clear roughly 3 cents a contract one way on these markets before calling it real. Far from close, the bar is higher.

## How to run

```
python3.12 -m venv .venv && .venv/bin/pip install pytest
.venv/bin/python src/fetch.py --per-series 150   # about 4 minutes, public API, no key
.venv/bin/python src/analyze.py
.venv/bin/python -m pytest -q
```

`tests/test_readme_numbers.py` fails if any number in the Results section above is missing from the files the code wrote.

## Limits

- Hourly candles only show the top of book at the end of each hour. Size at the touch is not in the candle, so large orders that walk the book cost more than this.
- The fee uses Kalshi's general 0.07 coefficient without per-order rounding. Some series carry their own schedule, and rounding up to the cent makes small orders a bit more expensive.
- Resting limit orders pay no taker fee and can earn the spread instead. This measures taker entries only.
- The sample is five series and about six weeks of closes. Sports dominate the bar count.
- Holding to settlement is assumed, so there is no exit cost. Kalshi charges no fee at settlement.
