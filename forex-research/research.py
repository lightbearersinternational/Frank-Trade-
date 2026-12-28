#!/usr/bin/env python3
"""Frank Forex Scalper V1 — historical research only.

Input: broker-exported M1 OHLC CSV with a UTC timestamp column.
No broker connection, order placement, or synthetic price generation.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

LONDON = ZoneInfo("Europe/London")
NEW_YORK = ZoneInfo("America/New_York")


def load_m1(path: str) -> pd.DataFrame:
    df = pd.read_csv(path)
    cols = {c.lower(): c for c in df.columns}
    required = ["timestamp", "open", "high", "low", "close"]
    missing = [c for c in required if c not in cols]
    if missing:
        raise ValueError(f"CSV is missing required columns: {missing}")
    out = pd.DataFrame({
        "open": pd.to_numeric(df[cols["open"]], errors="coerce"),
        "high": pd.to_numeric(df[cols["high"]], errors="coerce"),
        "low": pd.to_numeric(df[cols["low"]], errors="coerce"),
        "close": pd.to_numeric(df[cols["close"]], errors="coerce"),
    })
    raw_time = df[cols["timestamp"]]
    numeric_time = pd.to_numeric(raw_time, errors="coerce")
    if numeric_time.notna().all():
        # Dukascopy CSV timestamps are Unix epoch milliseconds.
        unit = "ms" if numeric_time.abs().median() > 10**11 else "s"
        out.index = pd.to_datetime(numeric_time, unit=unit, utc=True, errors="coerce")
    else:
        out.index = pd.to_datetime(raw_time, utc=True, errors="coerce")
    if "spread" in cols:
        out["spread"] = pd.to_numeric(df[cols["spread"]], errors="coerce")
    out = out[~out.index.isna()].dropna(subset=["open", "high", "low", "close"])
    out = out[~out.index.duplicated(keep="last")].sort_index()
    if out.empty:
        raise ValueError("No valid OHLC rows found.")
    if (out["high"] < out[["open", "close", "low"]].max(axis=1)).any():
        raise ValueError("Invalid OHLC: a high is below another candle price.")
    if (out["low"] > out[["open", "close", "high"]].min(axis=1)).any():
        raise ValueError("Invalid OHLC: a low is above another candle price.")
    return out


def resample_ohlc(df: pd.DataFrame, rule: str, timestamp_mode: str) -> pd.DataFrame:
    agg = {"open": "first", "high": "max", "low": "min", "close": "last"}
    if "spread" in df.columns:
        agg["spread"] = "mean"
    if timestamp_mode == "open":
        # MT5-style timestamps mark each M1 candle's opening time.
        out = df.resample(rule, label="left", closed="left").agg(agg)
        out.index = out.index + pd.Timedelta(rule)
    else:
        # Some vendors timestamp candles by their closing time.
        out = df.resample(rule, label="right", closed="right").agg(agg)
    return out.dropna(subset=["open", "high", "low", "close"])


def atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    prev = df["close"].shift(1)
    tr = pd.concat([
        df["high"] - df["low"],
        (df["high"] - prev).abs(),
        (df["low"] - prev).abs(),
    ], axis=1).max(axis=1)
    return tr.rolling(period, min_periods=period).mean()


def trend_features(df: pd.DataFrame, prefix: str) -> pd.DataFrame:
    x = pd.DataFrame(index=df.index)
    e50 = df["close"].ewm(span=50, adjust=False).mean()
    e200 = df["close"].ewm(span=200, adjust=False).mean()
    x[f"{prefix}_bias"] = np.select(
        [(e50 > e200) & (df["close"] > e50), (e50 < e200) & (df["close"] < e50)],
        [1, -1], default=0
    )
    # Simple confirmed structure proxy: close relative to the prior 20-bar range.
    prior_high = df["high"].rolling(20, min_periods=20).max().shift(1)
    prior_low = df["low"].rolling(20, min_periods=20).min().shift(1)
    x[f"{prefix}_structure"] = np.select(
        [df["close"] > prior_high, df["close"] < prior_low], [1, -1], default=0
    )
    return x  # merge_asof only exposes the latest fully completed HTF candle


def session_name(ts: pd.Timestamp) -> str | None:
    dt = ts.to_pydatetime()
    london = dt.astimezone(LONDON)
    ny = dt.astimezone(NEW_YORK)
    london_min = london.hour * 60 + london.minute
    ny_min = ny.hour * 60 + ny.minute
    london_open = 8 * 60 <= london_min < 10 * 60
    london_active = 8 * 60 <= london_min < 17 * 60
    ny_active = 8 * 60 <= ny_min < 17 * 60
    if london_open:
        return "london_open"
    if london_active and ny_active:
        return "london_ny_overlap"
    return None


def build_features(m1: pd.DataFrame, timestamp_mode: str) -> pd.DataFrame:
    m5 = resample_ohlc(m1, "5min", timestamp_mode)
    h1 = resample_ohlc(m1, "1h", timestamp_mode)
    h4 = resample_ohlc(m1, "4h", timestamp_mode)

    f = m5.copy()
    f["atr"] = atr(m5)
    f["atr_baseline"] = f["atr"].rolling(50, min_periods=30).median()
    f["volatility_ok"] = (f["atr"] >= f["atr_baseline"] * 0.8) & (f["atr"] <= f["atr_baseline"] * 2.5)

    # H1 pivots from the previous fully completed H1 candle.
    prev = h1[["high", "low", "close"]].shift(1)
    p = (prev["high"] + prev["low"] + prev["close"]) / 3
    levels = pd.DataFrame(index=h1.index)
    levels["P"] = p
    levels["R1"] = 2 * p - prev["low"]
    levels["S1"] = 2 * p - prev["high"]
    levels["R2"] = p + (prev["high"] - prev["low"])
    levels["S2"] = p - (prev["high"] - prev["low"])
    levels["R3"] = prev["high"] + 2 * (p - prev["low"])
    levels["S3"] = prev["low"] - 2 * (prev["high"] - p)
    f = pd.merge_asof(f.sort_index(), levels.sort_index(), left_index=True, right_index=True, direction="backward")

    for tf, bars in [("h1", h1), ("h4", h4)]:
        tf_features = trend_features(bars, tf)
        f = pd.merge_asof(f.sort_index(), tf_features.sort_index(), left_index=True, right_index=True, direction="backward")

    f["session"] = [session_name(t) for t in f.index]
    f["body"] = (f["close"] - f["open"]).abs()
    f["lower_wick"] = np.minimum(f["open"], f["close"]) - f["low"]
    f["upper_wick"] = f["high"] - np.maximum(f["open"], f["close"])
    f["prior_close"] = f["close"].shift(1)
    f["prior_open"] = f["open"].shift(1)
    return f


def next_pivot_target(row: pd.Series, direction: int, entry: float) -> tuple[str, float] | None:
    vals = [(name, float(row[name])) for name in ["P", "R1", "R2", "R3", "S1", "S2", "S3"] if pd.notna(row[name])]
    candidates = [(n, p) for n, p in vals if (p > entry if direction == 1 else p < entry)]
    if not candidates:
        return None
    return min(candidates, key=lambda z: abs(z[1] - entry))


def identify_signal(row: pd.Series, prev: pd.Series, tolerance: float) -> tuple[int, str, str] | None:
    # A setup must agree with both higher-timeframe directional filters.
    h1 = int(row.get("h1_bias", 0))
    h4 = int(row.get("h4_bias", 0))
    if h1 == 0 or h4 == 0 or h1 != h4:
        return None
    direction = h1
    levels = ["P", "R1", "R2", "R3", "S1", "S2", "S3"]

    # Reversal at an hourly pivot in the direction of the established HTF trend.
    for name in levels:
        level = row.get(name)
        if pd.isna(level):
            continue
        if direction == 1 and row["low"] <= level + tolerance and row["close"] > level and row["close"] > row["open"]:
            if row["lower_wick"] >= max(row["body"] * 0.7, tolerance * 0.15):
                return direction, "reversal", name
        if direction == -1 and row["high"] >= level - tolerance and row["close"] < level and row["close"] < row["open"]:
            if row["upper_wick"] >= max(row["body"] * 0.7, tolerance * 0.15):
                return direction, "reversal", name

    # Breakout then retest: prior completed M5 bar breaks; current bar retests and holds.
    for name in levels:
        level = row.get(name)
        if pd.isna(level):
            continue
        if direction == 1:
            broke = prev["close"] > level and prev["open"] <= level
            retest = row["low"] <= level + tolerance and row["close"] > level and row["close"] > row["open"]
            if broke and retest:
                return direction, "breakout_retest", name
        else:
            broke = prev["close"] < level and prev["open"] >= level
            retest = row["high"] >= level - tolerance and row["close"] < level and row["close"] < row["open"]
            if broke and retest:
                return direction, "breakout_retest", name
    return None


def backtest(features: pd.DataFrame, args: argparse.Namespace, start_after: pd.Timestamp | None = None) -> list[dict]:
    trades: list[dict] = []
    i = 205
    while i < len(features) - 2:
        row = features.iloc[i]
        if start_after is not None and features.index[i] < start_after:
            i += 1
            continue
        prev = features.iloc[i - 1]
        if row["session"] is None or pd.isna(row["atr"]) or not bool(row["volatility_ok"]):
            i += 1
            continue
        signal = identify_signal(row, prev, float(row["atr"]) * args.retest_atr)
        if not signal:
            i += 1
            continue
        direction, setup, level_name = signal
        entry_bar = features.iloc[i + 1]
        entry_time = features.index[i + 1]
        entry = float(entry_bar["open"])
        target_info = next_pivot_target(row, direction, entry)
        if not target_info:
            i += 1
            continue
        target_name, target = target_info
        stop = (min(float(row["low"]), float(row[level_name])) - float(row["atr"]) * args.stop_buffer_atr
                if direction == 1 else
                max(float(row["high"]), float(row[level_name])) + float(row["atr"]) * args.stop_buffer_atr)
        risk = abs(entry - stop)
        reward = abs(target - entry)
        if risk <= 0 or reward < risk * args.min_reward_risk:
            i += 1
            continue

        exit_price, exit_time, outcome = None, None, "time_exit"
        max_bars = min(args.max_holding_bars, len(features) - (i + 1))
        for j in range(i + 1, i + 1 + max_bars):
            bar = features.iloc[j]
            stop_hit = bar["low"] <= stop if direction == 1 else bar["high"] >= stop
            target_hit = bar["high"] >= target if direction == 1 else bar["low"] <= target
            # Conservative rule: if both occur within one M5 candle, count the stop first.
            if stop_hit:
                exit_price, exit_time, outcome = stop, features.index[j], "loss"
                break
            if target_hit:
                exit_price, exit_time, outcome = target, features.index[j], "win"
                break
        if exit_price is None:
            j = i + max_bars
            exit_price, exit_time = float(features.iloc[j]["close"]), features.index[j]

        gross_pips = direction * (exit_price - entry) / args.pip_size
        if "spread" in features.columns and pd.notna(entry_bar.get("spread")):
            spread_pips = float(entry_bar["spread"]) / args.pip_size
        else:
            spread_pips = args.spread_pips
        commission_pips = args.commission_per_lot / args.pip_value_per_lot
        costs_pips = spread_pips + 2 * args.slippage_pips + commission_pips
        net_pips = gross_pips - costs_pips
        trades.append({
            "entry_time_utc": entry_time.isoformat(),
            "entry_time_lagos": entry_time.tz_convert("Africa/Lagos").isoformat(),
            "exit_time_utc": exit_time.isoformat(),
            "setup": setup,
            "session": row["session"],
            "direction": "BUY" if direction == 1 else "SELL",
            "pivot_level": level_name,
            "profit_target": target_name,
            "entry": entry,
            "stop": stop,
            "target": target,
            "exit": exit_price,
            "gross_pips": gross_pips,
            "estimated_cost_pips": costs_pips,
            "net_pips": net_pips,
            "holding_minutes": (exit_time - entry_time).total_seconds() / 60,
            "outcome": "win" if net_pips > 0 else "loss",
        })
        i = max(i + 1, j + 1)
    return trades


def summarize(trades: list[dict]) -> dict:
    if not trades:
        return {"trades": 0, "message": "No qualifying trades in this dataset; this is not evidence of profitability or failure."}
    df = pd.DataFrame(trades)
    wins = df[df.net_pips > 0]
    losses = df[df.net_pips <= 0]
    equity = df["net_pips"].cumsum()
    peak = equity.cummax()
    drawdown = equity - peak
    gross_profit = wins.net_pips.sum()
    gross_loss = abs(losses.net_pips.sum())
    streak = max_streak = 0
    for is_loss in (df.net_pips <= 0):
        streak = streak + 1 if is_loss else 0
        max_streak = max(max_streak, streak)
    return {
        "trades": int(len(df)),
        "wins": int(len(wins)),
        "losses": int(len(losses)),
        "win_rate_pct": round(len(wins) / len(df) * 100, 2),
        "net_pips": round(df.net_pips.sum(), 2),
        "expectancy_pips_per_trade": round(df.net_pips.mean(), 3),
        "profit_factor": round(gross_profit / gross_loss, 3) if gross_loss else None,
        "max_drawdown_pips": round(abs(drawdown.min()), 2),
        "average_holding_minutes": round(df.holding_minutes.mean(), 1),
        "maximum_losing_streak": int(max_streak),
    }


def grouped_reports(trades: list[dict]) -> dict:
    if not trades:
        return {}
    df = pd.DataFrame(trades)
    out = {}
    for key, group in df.groupby(["session", "setup"], dropna=False):
        out[f"{key[0]} | {key[1]}"] = summarize(group.to_dict("records"))
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("csv", help="Broker-exported M1 OHLC CSV; timestamps must be UTC or include an offset.")
    ap.add_argument("--symbol", default="EURUSD")
    ap.add_argument("--timestamp-mode", choices=["open", "close"], default="open",
                    help="Whether CSV timestamps mark each M1 candle's opening or closing time; MT5 exports commonly use open time.")
    ap.add_argument("--pip-size", type=float, default=0.0001, help="EUR/USD and GBP/USD commonly use 0.0001; configure Gold separately.")
    ap.add_argument("--spread-pips", type=float, default=1.0)
    ap.add_argument("--slippage-pips", type=float, default=0.2, help="Per side.")
    ap.add_argument("--commission-per-lot", type=float, default=7.0, help="Round-turn USD commission per standard lot.")
    ap.add_argument("--pip-value-per-lot", type=float, default=10.0, help="USD value of one pip per standard lot; configure for instrument/account currency.")
    ap.add_argument("--retest-atr", type=float, default=0.15)
    ap.add_argument("--stop-buffer-atr", type=float, default=0.10)
    ap.add_argument("--min-reward-risk", type=float, default=0.8)
    ap.add_argument("--max-holding-bars", type=int, default=9, help="9 M5 bars = 45 minutes.")
    ap.add_argument("--output", default="report.json")
    args = ap.parse_args()

    m1 = load_m1(args.csv)
    features = build_features(m1, args.timestamp_mode)
    split_index = int(len(features) * 0.70)
    development_features = features.iloc[:split_index]
    development_trades = backtest(development_features, args)
    oos_trades = backtest(features, args, start_after=features.index[split_index]) if split_index < len(features) else []
    trades = development_trades + oos_trades
    report = {
        "system": "Frank Forex Scalper V1",
        "mode": "historical_research_only_no_orders",
        "symbol": args.symbol,
        "source_file": str(Path(args.csv).name),
        "data_rows_m1": int(len(m1)),
        "data_start_utc": m1.index.min().isoformat(),
        "data_end_utc": m1.index.max().isoformat(),
        "timezone_note": "Session calculations use Europe/London and America/New_York IANA zones; displayed Lagos timestamps use Africa/Lagos.",
        "timestamp_mode": args.timestamp_mode,
        "pivot_method": "Standard pivots calculated from the previous completed H1 candle; target levels frozen from the signal candle.",
        "sessions": ["London opening 08:00-10:00 London local", "dynamic London/New York active-session overlap"],
        "filters": "H1/H4 EMA trend alignment, confirmed completed-candle features, ATR volatility band, pivot reaction, M5 signal.",
        "cost_assumptions": {
            "spread_pips": args.spread_pips,
            "slippage_pips_per_side": args.slippage_pips,
            "commission_round_turn_usd_per_lot": args.commission_per_lot,
            "pip_value_usd_per_lot": args.pip_value_per_lot,
        },
        "chronological_split": "First 70% development sample; final 30% untouched out-of-sample sample. This script does not optimize parameters.",
        "overall": summarize(trades),
        "development_sample": summarize(development_trades),
        "development_by_session_and_setup": grouped_reports(development_trades),
        "out_of_sample": summarize(oos_trades),
        "out_of_sample_by_session_and_setup": grouped_reports(oos_trades),
        "validation_status": "INSUFFICIENT_OOS_SAMPLE" if len(oos_trades) < 100 else "REQUIRES_MANUAL_REVIEW",
        "trades": trades,
        "limitations": [
            "Historical research only; no broker connection or orders.",
            "Costs are estimates unless a spread column is present in the source CSV.",
            "Intrabar stop/target ambiguity is resolved conservatively as stop-first.",
            "No profitability claim; validate out-of-sample and then on a broker demo feed.",
            "H1 pivot levels use the previous completed H1 candle, not daily pivots.",
        ],
    }
    Path(args.output).write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "trades"}, indent=2))
    print(f"\nFull trade ledger written to {args.output}")


if __name__ == "__main__":
    main()
