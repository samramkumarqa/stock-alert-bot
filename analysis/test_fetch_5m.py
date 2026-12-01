"""Offline tests for the 5-minute feature mapping."""
import datetime as dt
import math

import pandas as pd

from fetch_5m import IST, day_features

DAY = dt.date(2026, 10, 15)


def bars(closes: dict[str, float], opens: dict[str, float] | None = None) -> pd.DataFrame:
    idx = pd.DatetimeIndex([dt.datetime.combine(DAY, dt.time(*map(int, k.split(":"))), IST) for k in closes])
    o = [(opens or {}).get(k, v) for k, v in closes.items()]
    return pd.DataFrame({"Open": o, "High": list(closes.values()), "Low": list(closes.values()),
                         "Close": list(closes.values())}, index=idx)


def test_maps_5_minute_bars_to_the_study_columns():
    b = bars({"09:15": 101, "09:20": 102, "09:25": 103, "09:30": 104, "09:35": 105, "09:40": 106, "09:45": 107,
              "14:10": 110}, opens={"09:15": 100})
    f = day_features("X", DAY, b)
    assert f["p_open"] == 100          # opening price = open of the 09:15 bar
    assert f["p_t930"] == 103          # close of 09:25 bar (ends 09:30)
    assert f["p_t945"] == 106          # close of 09:40 bar (ends 09:45)
    assert f["p5_0950"] == 107         # close of 09:45 bar
    assert f["p5_1415"] == 110         # close of 14:10 bar
    assert math.isnan(f["p5_1500"])    # last bar ended 14:15, > 10 min stale at 15:00


def test_missing_opening_bar_gives_no_open_price():
    f = day_features("X", DAY, bars({"09:20": 50, "09:25": 51}))
    assert math.isnan(f["p_open"])
