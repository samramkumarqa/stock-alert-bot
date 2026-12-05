#!/usr/bin/env python3
"""Fetch full daily price history (split-adjusted OHLC, not dividend-adjusted) for Tata Steel and the Nifty 100.

Usage: python analysis/fetch_daily.py --universe analysis/indices/ind_nifty100list.csv --out analysis/daily
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd


def main(argv=None) -> int:
    import yfinance as yf

    p = argparse.ArgumentParser()
    p.add_argument("--universe", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args(argv)

    u = pd.read_csv(a.universe, encoding="utf-8-sig")
    u.columns = [c.strip() for c in u.columns]
    symbols = sorted(set(u["Symbol"].str.strip()) | {"TATASTEEL"})
    tickers = [s + ".NS" for s in symbols]
    df = yf.download(tickers, period="max", interval="1d", group_by="ticker", auto_adjust=False,
                     progress=False, threads=True, multi_level_index=True)
    rows = []
    for t in tickers:
        try:
            d = df[t][["Open", "High", "Low", "Close", "Adj Close", "Volume"]].dropna(subset=["Close"])
        except KeyError:
            print(f"missing {t}", file=sys.stderr)
            continue
        d = d[d["Close"] > 0].copy()
        d["symbol"] = t[:-3]
        d.index.name = "date"
        rows.append(d.reset_index())
    out = pd.concat(rows)
    out["date"] = pd.to_datetime(out["date"]).dt.date
    a.out.mkdir(parents=True, exist_ok=True)
    out.to_csv(a.out / "daily.csv.gz", index=False, compression="gzip")
    ts = out[out.symbol == "TATASTEEL"]
    print(f"{out.symbol.nunique()} symbols, {len(out)} rows; TATASTEEL {ts.date.min()} → {ts.date.max()}, "
          f"last close {ts.Close.iloc[-1]:.2f}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
