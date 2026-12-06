#!/usr/bin/env python3
"""Step strategy (delivery, no intraday):
  buy -> sell when price reaches buy + STEP -> wait until price falls STEP below its highest point since the sale
  -> buy again -> repeat.  No stop-loss.
Daily bars: a sell fills at the target (or at the open if the day opens above it); a re-buy fills at
peak - STEP (or at the open if it opens below). Peak = highest price reached since the sale (incl. the sale day's high), up to the previous day.
STEP is either fixed rupees (step_rs) or a percentage of the reference price (step_pct).

Costs (delivery, Zerodha-style): brokerage 0, STT 0.1% on buy and sell, stamp 0.015% on buy,
exchange+SEBI ~0.004% each side + 18% GST on that, DP charge ₹15.93 per sale.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import pandas as pd

DP = 15.93


def buy_cost(v):
    return v * (0.001 + 0.00015 + 0.00004 * 1.18)


def sell_cost(v):
    return v * (0.001 + 0.00004 * 1.18) + DP


@dataclass
class Result:
    trades: list = field(default_factory=list)      # completed cycles
    equity: list = field(default_factory=list)      # (date, value)
    holding: bool = True
    open_buy: float = math.nan
    open_since: object = None


def run(df: pd.DataFrame, capital: float, step_rs: float | None = None, step_pct: float | None = None,
        costs: bool = True) -> Result:
    """df: one stock's daily rows sorted by date with Open/High/Low/Close. Starts by buying at the first Close."""
    def step(ref):
        return step_rs if step_rs is not None else ref * step_pct

    r = Result()
    rows = df.itertuples(index=False)
    first = next(rows)
    cash = capital
    buy = first.Close
    buf = 1.0012 if costs else 1.0      # keep a little cash for charges
    qty = math.floor(cash / (buy * buf))
    if qty == 0:
        raise ValueError("capital too small for one share")
    cash -= qty * buy + (buy_cost(qty * buy) if costs else 0)
    r.open_buy, r.open_since, holding, peak = buy, first.date, True, math.nan
    r.equity.append((first.date, cash + qty * first.Close))
    for d in rows:
        if holding:
            target = buy + step(buy)
            if d.High >= target:
                px = max(target, d.Open)
                proceeds = qty * px
                cash += proceeds - (sell_cost(proceeds) if costs else 0)
                r.trades.append({"buy_date": r.open_since, "buy": buy, "sell_date": d.date, "sell": px, "qty": qty})
                holding, peak, qty = False, max(px, d.High), 0   # highest price reached, incl. the rest of the sale day
                peak_ready = False           # start tracking from the next day
        else:
            if peak_ready:
                trigger = peak - step(peak)
                if d.Low <= trigger:
                    px = min(trigger, d.Open)
                    qty = math.floor(cash / (px * buf))
                    if qty > 0:
                        cash -= qty * px + (buy_cost(qty * px) if costs else 0)
                        buy, holding = px, True
                        r.open_buy, r.open_since = px, d.date
            peak = max(peak, d.High)
            peak_ready = True
        r.equity.append((d.date, cash + qty * d.Close))
    r.holding = holding
    return r


def summarize(df: pd.DataFrame, r: Result, capital: float) -> dict:
    eq = pd.Series([v for _, v in r.equity], index=pd.to_datetime([d for d, _ in r.equity]))
    years = max((eq.index[-1] - eq.index[0]).days / 365.25, 1e-9)
    bh_qty = math.floor(capital / (df.Close.iloc[0] * 1.0012))
    bh_cash = capital - bh_qty * df.Close.iloc[0] - buy_cost(bh_qty * df.Close.iloc[0])
    bh = bh_cash + bh_qty * df.Close.iloc[-1] - sell_cost(bh_qty * df.Close.iloc[-1])
    end = eq.iloc[-1] - (sell_cost(eq.iloc[-1]) if r.holding else 0)       # value if sold today
    t = pd.DataFrame(r.trades)
    days_held = 0
    if len(t):
        days_held = (pd.to_datetime(t.sell_date) - pd.to_datetime(t.buy_date)).dt.days
    # time in market
    in_mkt = sum((pd.to_datetime(x["sell_date"]) - pd.to_datetime(x["buy_date"])).days for x in r.trades)
    if r.holding:
        in_mkt += (eq.index[-1] - pd.to_datetime(r.open_since)).days
    peak_eq = eq.cummax()
    return {
        "start": eq.index[0].date(), "years": round(years, 1), "cycles": len(t),
        "end value ₹": round(end), "profit %": round(100 * (end / capital - 1), 1),
        "per year %": round(100 * ((end / capital) ** (1 / years) - 1), 1),
        "buy&hold ₹": round(bh), "buy&hold %": round(100 * (bh / capital - 1), 1),
        "in market %": round(100 * in_mkt / max((eq.index[-1] - eq.index[0]).days, 1)),
        "longest wait for +step (days)": int(days_held.max()) if len(t) else None,
        "worst fall from high %": round(100 * (eq / peak_eq - 1).min(), 1),
        "now": (f"holding, bought {r.open_buy:.2f} on {r.open_since}" if r.holding else "in cash, waiting to re-buy"),
    }
