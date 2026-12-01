"""Offline tests for the hourly feature mapping."""
import datetime as dt
import math

import pandas as pd

from fetch_1h import IST, day_features

DAY = dt.date(2025, 6, 10)


def bars(spec: dict[str, tuple[float, float, float, float]]) -> pd.DataFrame:
    """spec: {"09:15": (open, high, low, close)}"""
    idx = pd.DatetimeIndex([dt.datetime.combine(DAY, dt.time(*map(int, k.split(":"))), IST) for k in spec])
    return pd.DataFrame(list(spec.values()), index=idx, columns=["Open", "High", "Low", "Close"])


def test_maps_hourly_bars_to_features():
    f = day_features("X", DAY, bars({
        "09:15": (100, 103, 99, 102), "10:15": (102, 104, 101, 103), "11:15": (103, 103, 98, 99),
        "12:15": (99, 100, 97, 98), "13:15": (98, 99, 96, 97), "14:15": (97, 98, 95, 96)}))
    assert (f["p_open"], f["p_1015"], f["h1_high"], f["h1_low"]) == (100, 102, 103, 99)
    assert (f["op_1115"], f["lo_1115"], f["p_1115"]) == (102, 101, 103)   # 10:15 bar ends 11:15
    assert f["p_1415"] == 97                                               # 13:15 bar closes at 14:15
    assert f["lo_1315"] == 97


def test_day_without_opening_bar_is_skipped():
    assert day_features("X", DAY, bars({"10:15": (1, 1, 1, 1)})) is None


def test_missing_later_bar_is_nan():
    f = day_features("X", DAY, bars({"09:15": (100, 101, 99, 100)}))
    assert math.isnan(f["p_1415"])
