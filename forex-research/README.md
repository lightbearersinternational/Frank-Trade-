# Frank Forex Scalper V1 — Research module

This folder is deliberately separate from the Deriv synthetic-indices bot. It is a **historical research tool only**. It has no broker API, no MT5 order function, and cannot place trades.

## First supported research pass

- EUR/USD and GBP/USD separately.
- Gold (XAU/USD) must be calibrated separately with its own pip-size, spread, commission and pip-value assumptions.
- M1 broker-exported OHLC input, resampled to M5/H1/H4.
- H4/H1 trend alignment.
- Standard pivot levels calculated from the **previous completed H1 candle**.
- M5 pivot reversal and breakout-retest setups.
- London opening: 08:00–10:00 Europe/London.
- London/New York overlap: dynamically calculated from both centres' 08:00–17:00 local active sessions. IANA time zones handle daylight-saving changes.
- Maximum holding time: 45 minutes by default.
- Conservative stop-first handling when stop and target occur inside the same M5 candle.
- Cost estimates for spread, two-sided slippage and round-turn commission.
- Reports include sample size, wins/losses, win rate, net pips, expectancy, profit factor, drawdown, holding time and losing streak.

## Data format

Export **M1 candles** from the intended broker/MT5 terminal as CSV with these columns:

`timestamp,open,high,low,close`

Timestamps must be UTC or include an explicit timezone offset. By default, timestamps are interpreted as each M1 candle's **opening time** (common in MT5 exports); the resampler moves aggregated bars to their correct closing times to avoid look-ahead. If your source timestamps candle closes instead, run with `--timestamp-mode close`. An optional `spread` column is interpreted in **price units**, not pips.

Do not combine broker feeds or silently mix bid/ask candles. Record the broker, symbol specification, account currency, spread type and export period alongside each test.

## Run

```bash
python -m pip install -r requirements.txt
python research.py EURUSD_M1.csv --symbol EURUSD --timestamp-mode open --pip-size 0.0001 --spread-pips 0.8 --slippage-pips 0.1 --commission-per-lot 7 --output eurusd_report.json
python research.py GBPUSD_M1.csv --symbol GBPUSD --pip-size 0.0001 --spread-pips 1.0 --slippage-pips 0.2 --commission-per-lot 7 --output gbpusd_report.json
```

Gold requires its broker-specific contract specification and costs; do not reuse the FX defaults blindly.

## Validation protocol

1. Check data completeness, timezone, duplicates, candle gaps and symbol specifications.
2. Split chronologically into development, validation and untouched out-of-sample periods.
3. Compare reversal vs breakout-retest and London-open vs overlap independently.
4. Stress costs upward and repeat across more than one broker feed if possible.
5. Only after the historical engine passes should a separate MT5 demo EA/observer be built.
6. No real-money execution is part of this project.\n\n## Cloud data run\n\nThe `.github/workflows/forex-historical-research.yml` workflow downloads matched Dukascopy BID and ASK M1 candles for EUR/USD and GBP/USD, derives observed opening spread, runs the backtests, and uploads JSON reports as a GitHub Actions artifact. It is a manual workflow and must be enabled on the repository's default branch before it can be launched from the Actions tab.

## Important limitations of this initial engine

This is a transparent baseline, not a proven profitable strategy. Its first market-structure filter is a simple completed-bar trend/range proxy, not a discretionary trader's full swing-structure reading. The exit logic uses the nearest eligible hourly pivot target with a structural stop and a 45-minute time limit. Results must be independently checked before any parameter tuning or deployment.
