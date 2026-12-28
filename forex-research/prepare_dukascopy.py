#!/usr/bin/env python3
"""Merge Dukascopy bid/ask M1 CSV exports into bid OHLC plus observed spread."""
import argparse
from pathlib import Path
import pandas as pd

def read(path: Path, label: str) -> pd.DataFrame:
    df = pd.read_csv(path)
    cols = {c.lower(): c for c in df.columns}
    if not {"timestamp", "open", "high", "low", "close"}.issubset(cols):
        raise ValueError(f"{path} must contain timestamp,open,high,low,close")
    out = df[[cols["timestamp"], cols["open"], cols["high"], cols["low"], cols["close"]]].copy()
    out.columns = ["timestamp", f"{label}_open", f"{label}_high", f"{label}_low", f"{label}_close"]
    return out

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bid", required=True)
    ap.add_argument("--ask", required=True)
    ap.add_argument("--output", required=True)
    args = ap.parse_args()
    bid = read(Path(args.bid), "bid")
    ask = read(Path(args.ask), "ask")
    merged = bid.merge(ask, on="timestamp", how="inner", validate="one_to_one")
    if merged.empty:
        raise ValueError("Bid/ask files have no matching timestamps.")
    merged["spread"] = pd.to_numeric(merged["ask_open"], errors="coerce") - pd.to_numeric(merged["bid_open"], errors="coerce")
    if merged["spread"].isna().any() or (merged["spread"] < 0).any():
        raise ValueError("Invalid or negative bid/ask spread values.")
    out = pd.DataFrame({
        "timestamp": merged["timestamp"],
        "open": merged["bid_open"],
        "high": merged["bid_high"],
        "low": merged["bid_low"],
        "close": merged["bid_close"],
        "spread": merged["spread"],
    })
    out.to_csv(args.output, index=False)
    print(f"Prepared {len(out):,} matched bid/ask M1 bars: {args.output}")

if __name__ == "__main__":
    main()
