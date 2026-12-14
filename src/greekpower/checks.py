"""Data quality checks for one delivery day of DAM results."""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd

from greekpower.henex import MARKET_TZ

# Sanity bounds based on the harmonised SDAC price limits, EUR/MWh.
# The upper limit can be raised by the market operators; update it if so.
PRICE_MIN = -500.0
PRICE_MAX = 4000.0


class DataQualityError(ValueError):
    pass


def expected_mtus(day, mtu_minutes: int = 15) -> int:
    """Number of MTUs in a market-time day (92 or 100 on DST changeover days)."""
    tz = ZoneInfo(MARKET_TZ)
    start = datetime(day.year, day.month, day.day, tzinfo=tz)
    end = datetime.combine(day + timedelta(days=1), datetime.min.time(), tzinfo=tz)
    # Subtracting datetimes that share a tzinfo ignores DST; compare in UTC.
    utc = ZoneInfo("UTC")
    seconds = (end.astimezone(utc) - start.astimezone(utc)).total_seconds()
    return int(seconds // 60 // mtu_minutes)


def check_day(df: pd.DataFrame) -> None:
    """Raise DataQualityError if the day looks wrong."""
    problems: list[str] = []

    days = df["delivery_day"].unique()
    if len(days) != 1:
        raise DataQualityError(f"expected one delivery day, got {list(days)}")
    day = days[0]

    minutes = int(df["mtu_minutes"].iloc[0])
    n = df["mtu_start"].nunique()
    if n != expected_mtus(day, minutes):
        problems.append(f"{n} MTUs, expected {expected_mtus(day, minutes)}")

    per_mtu = df.groupby("mtu_start")["mcp_eur_mwh"].nunique()
    if (per_mtu > 1).any():
        problems.append("more than one clearing price in some MTUs")

    prices = df["mcp_eur_mwh"]
    if prices.isna().any():
        problems.append("missing prices")
    if ((prices < PRICE_MIN) | (prices > PRICE_MAX)).any():
        problems.append(f"prices outside [{PRICE_MIN}, {PRICE_MAX}]")

    if df["volume_mw"].lt(0).any():
        problems.append("negative volumes")

    if problems:
        raise DataQualityError(f"{day}: " + "; ".join(problems))

