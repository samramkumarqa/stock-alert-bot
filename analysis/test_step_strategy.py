"""Offline tests for the step strategy with hand-made prices (no costs)."""
import datetime as dt

import pandas as pd
import pytest

from step_strategy import run


def days(rows):
    """rows: (open, high, low, close)"""
    d0 = dt.date(2025, 1, 1)
    return pd.DataFrame([{"date": d0 + dt.timedelta(days=i), "Open": o, "High": h, "Low": l, "Close": c}
                         for i, (o, h, l, c) in enumerate(rows)])


def test_full_cycle_sell_at_plus_20_then_rebuy_20_below_peak():
    df = days([
        (100, 100, 100, 100),   # buy 100 (first close)
        (105, 121, 104, 118),   # high 121 >= 120 -> sell at 120
        (118, 130, 117, 128),   # peak tracked from here: 130
        (128, 129, 112, 113),   # low 112 <= 130-20=110? no
        (113, 114, 109, 110),   # low 109 <= 110 -> buy at 110
        (111, 131, 110, 130),   # high 131 >= 130 -> sell at 130
    ])
    r = run(df, capital=1000, step_rs=20, costs=False)
    assert [(t["buy"], t["sell"]) for t in r.trades] == [(100, 120), (110, 130)]
    assert not r.holding
    # 10 shares: +200, then 1200/110 -> 10 shares (floor with 0.12% buffer) +200
    assert r.equity[-1][1] == pytest.approx(1400, abs=1)


def test_gap_fills_at_open():
    df = days([(100, 100, 100, 100), (125, 126, 124, 125)])   # opens above target 120
    r = run(df, capital=1000, step_rs=20, costs=False)
    assert r.trades[0]["sell"] == 125


def test_no_stop_loss_stays_holding_while_price_falls():
    df = days([(100, 100, 100, 100), (90, 91, 80, 82), (80, 81, 60, 61)])
    r = run(df, capital=1000, step_rs=20, costs=False)
    assert r.holding and r.trades == []
    assert r.equity[-1][1] == pytest.approx(610, abs=1)


def test_percentage_step():
    df = days([(100, 100, 100, 100), (100, 112.5, 100, 112)])   # +12.35% target = 112.35
    r = run(df, capital=1000, step_pct=0.1235, costs=False)
    assert r.trades[0]["sell"] == pytest.approx(112.35)


def test_rebuy_level_follows_highest_price_after_sale():
    df = days([
        (100, 100, 100, 100),   # buy 100
        (110, 125, 109, 124),   # sell at 120; same day high 125 -> peak 125
        (124, 140, 123, 138),   # peak 140 -> re-buy level 120
        (138, 139, 121, 122),   # low 121 > 120: no buy
        (122, 123, 119, 120),   # low 119 <= 120 -> buy at 120
    ])
    r = run(df, capital=1000, step_rs=20, costs=False)
    assert r.holding and r.open_buy == 120
