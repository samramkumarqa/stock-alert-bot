#!/usr/bin/env python3
"""Fetch ~2 years of NSE hourly bars (Yahoo keeps 1h for ~730 days) and write per stock-day features.

NSE hourly bars start at 09:15, 10:15, 11:15, 12:15, 13:15, 14:15, 15:15.

  p_open        open of the 09:15 bar (the day's opening price)
  h1_high/low   high and low of the first hour (09:15-10:15)
  p_1015        price at 10:15 = close of the 09:15 bar
  lo_1115..lo_1415   low of the bar that ENDS at that time (for stop-loss checks)
  op_1115..op_1415   open of that bar (fill price if it opened below the stop)
  p_1115..p_1415     close of that bar; p_1415 = price at 2:15 PM

Usage: python analysis/fetch_1h.py --universe analysis/indices/ind_nifty500list.csv --out analysis/out1h
"""
from __future__ import annotations

import argparse
import datetime as dt
import math
import sys
import time
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

IST = ZoneInfo("Asia/Kolkata")
STARTS = ["09:15", "10:15", "11:15", "12:15", "13:15"]          # bars we need, by start time
ENDS = {"10:15": "1115", "11:15": "1215", "12:15": "1315", "13:15": "1415"}   # start -> label of its end
BATCH = 50


def day_features(sym: str, day: dt.date, bars: pd.DataFrame) -> dict | None:
    """bars: index tz-aware IST bar start; columns Open/High/Low/Close. None if the 09:15 bar is missing."""
    bars = bars.dropna(subset=["Close"])
    by_start = {ts.strftime("%H:%M"): row for ts, row in bars.iterrows()}
    first = by_start.get("09:15")
    if first is None or not first["Open"] > 0:
        return None
    f = {"date": day.isoformat(), "symbol": sym, "p_open": float(first["Open"]),
         "h1_high": float(first["High"]), "h1_low": float(first["Low"]), "p_1015": float(first["Close"])}
    for start, end in ENDS.items():
        b = by_start.get(start)
        f["op_" + end] = float(b["Open"]) if b is not None else math.nan
        f["lo_" + end] = float(b["Low"]) if b is not None else math.nan
        f["p_" + end] = float(b["Close"]) if b is not None else math.nan
    return f


def load_universe(path: Path) -> list[str]:
    d = pd.read_csv(path, encoding="utf-8-sig")
    d.columns = [c.strip() for c in d.columns]
    if "Series" in d:
        d = d[d["Series"].str.strip() == "EQ"]
    return [s.strip() for s in d["Symbol"].astype(str) if not s.strip().upper().startswith("DUMMY")]


def main(argv=None) -> int:
    import yfinance as yf

    p = argparse.ArgumentParser()
    p.add_argument("--universe", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--period", default="729d")
    a = p.parse_args(argv)

    symbols = load_universe(a.universe)
    rows, skipped, start_times = [], 0, {}
    for i in range(0, len(symbols), BATCH):
        chunk = [s + ".NS" for s in symbols[i:i + BATCH]]
        df = yf.download(chunk, period=a.period, interval="1h", group_by="ticker", auto_adjust=False,
                         prepost=False, progress=False, threads=True, multi_level_index=True)
        got = 0
        for t in chunk:
            try:
                sub = df[t][["Open", "High", "Low", "Close"]].dropna(subset=["Close"])
            except KeyError:
                continue
            if sub.empty:
                continue
            got += 1
            sub.index = sub.index.tz_convert(IST)
            for ts in sub.index[:50]:
                start_times[ts.strftime("%H:%M")] = start_times.get(ts.strftime("%H:%M"), 0) + 1
            for day, bars in sub.groupby(sub.index.date):
                f = day_features(t[:-3], day, bars)
                if f is None:
                    skipped += 1
                else:
                    rows.append(f)
        print(f"batch {i}: {got}/{len(chunk)} symbols", file=sys.stderr)
        time.sleep(2)
    print("bar start times seen (sample):", dict(sorted(start_times.items())), file=sys.stderr)
    feats = pd.DataFrame(rows)
    a.out.mkdir(parents=True, exist_ok=True)
    feats.to_csv(a.out / "features_1h.csv.gz", index=False, compression="gzip")
    print(f"{len(feats)} rows, {feats['date'].nunique()} days {feats['date'].min()} → {feats['date'].max()}; "
          f"skipped {skipped} stock-days without a 09:15 bar", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
