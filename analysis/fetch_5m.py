#!/usr/bin/env python3
"""Fetch ~60 days of NSE 5-minute bars (Yahoo keeps 5m for 60 days, 1m only for 30) and write
per stock-day features in the same columns the 1-minute study uses:

  p_open   open of the 09:15 bar (the day's opening price)
  p_t930   price at 09:30 = close of the 09:25 bar
  p_t945   price at 09:45 = close of the 09:40 bar
  p5_HHMM  price at HH:MM = close of the bar that ended at HH:MM (09:50 .. 15:20)

Usage: python analysis/fetch_5m.py --universe analysis/indices/ind_nifty500list.csv --out analysis/out5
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
BAR = pd.Timedelta(minutes=5)
STALE = pd.Timedelta(minutes=10)
BATCH = 100


def price_at(bars: pd.DataFrame, t: pd.Timestamp) -> float:
    """Close of the latest 5-min bar that ended by t (and not more than 10 min before t)."""
    ends = bars.index + BAR
    done = bars[ends <= t]
    if done.empty or done.index[-1] + BAR < t - STALE:
        return math.nan
    return float(done["Close"].iloc[-1])


def day_features(sym: str, day: dt.date, bars: pd.DataFrame) -> dict:
    bars = bars.dropna(subset=["Close"])
    bars = bars[bars["Close"] > 0]
    at = lambda h, m: pd.Timestamp(dt.datetime.combine(day, dt.time(h, m), IST))  # noqa: E731
    f = {"date": day.isoformat(), "symbol": sym}
    first = bars[bars.index == at(9, 15)]
    f["p_open"] = float(first["Open"].iloc[0]) if not first.empty and first["Open"].iloc[0] > 0 else math.nan
    f["p_t930"] = price_at(bars, at(9, 30))
    f["p_t945"] = price_at(bars, at(9, 45))
    t = at(9, 45)
    while t < at(15, 20):
        t += BAR
        f["p5_" + t.strftime("%H%M")] = price_at(bars, t)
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
    p.add_argument("--days-back", type=int, default=58)
    a = p.parse_args(argv)

    symbols = load_universe(a.universe)
    now = dt.datetime.now(IST)
    start = (now - dt.timedelta(days=a.days_back)).replace(hour=9, minute=0, second=0, microsecond=0)
    rows = []
    for i in range(0, len(symbols), BATCH):
        chunk = [s + ".NS" for s in symbols[i:i + BATCH]]
        df = yf.download(chunk, start=start, end=now, interval="5m", group_by="ticker", auto_adjust=False,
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
            for day, bars in sub.groupby(sub.index.date):
                rows.append(day_features(t[:-3], day, bars))
        print(f"batch {i}: {got}/{len(chunk)} symbols", file=sys.stderr)
        time.sleep(2)
    feats = pd.DataFrame(rows)
    a.out.mkdir(parents=True, exist_ok=True)
    feats.to_csv(a.out / "features_5m.csv", index=False)
    print(f"{len(feats)} rows, {feats['date'].nunique()} days {feats['date'].min()} → {feats['date'].max()}",
          file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
