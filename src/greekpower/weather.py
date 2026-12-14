"""Hourly weather for Greece from Open-Meteo (https://open-meteo.com, CC BY 4.0).

A handful of points stand for what moves the power market:
* temperature in the big cities drives demand (heating and cooling),
* solar radiation where most photovoltaics are built,
* wind at hub height (100 m) where most wind farms are.

Two kinds of data are kept apart on purpose:
* ``history``: reanalysis/observed weather, for analysis and model training;
* ``forecast``: what was forecast on a given day, saved as issued. A next-day
  price model must only see forecasts that existed before the market closed.
"""

from __future__ import annotations

from datetime import date

import pandas as pd
import requests

ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
TIMEOUT = 60
USER_AGENT = "greek-power-prices/0.1 (open-source data project)"

VARIABLES = ["temperature_2m", "shortwave_radiation", "cloud_cover", "wind_speed_100m"]

# name: (latitude, longitude, role)
LOCATIONS = {
    "athens": (37.98, 23.73, "demand"),
    "thessaloniki": (40.64, 22.94, "demand"),
    "larissa": (39.64, 22.42, "solar"),
    "kozani": (40.30, 21.79, "solar"),
    "lamia": (38.90, 22.43, "solar"),
    "tripoli": (37.51, 22.37, "solar"),
    "karystos": (38.02, 24.42, "wind"),
    "alexandroupoli": (40.85, 25.87, "wind"),
    "kalavryta": (38.03, 22.11, "wind"),
}

COLUMNS = ["time", "location", "role", *VARIABLES]


def _get(url: str, params: dict) -> list[dict]:
    names = list(LOCATIONS)
    params = {
        "latitude": ",".join(str(LOCATIONS[n][0]) for n in names),
        "longitude": ",".join(str(LOCATIONS[n][1]) for n in names),
        "hourly": ",".join(VARIABLES),
        "timezone": "UTC",
        **params,
    }
    resp = requests.get(url, params=params, timeout=TIMEOUT, headers={"User-Agent": USER_AGENT})
    resp.raise_for_status()
    data = resp.json()
    return data if isinstance(data, list) else [data]


def _tidy(payload: list[dict]) -> pd.DataFrame:
    frames = []
    for name, item in zip(LOCATIONS, payload, strict=True):
        df = pd.DataFrame(item["hourly"])
        df["time"] = pd.to_datetime(df["time"])
        df["location"] = name
        df["role"] = LOCATIONS[name][2]
        frames.append(df)
    return pd.concat(frames, ignore_index=True)[COLUMNS]


def history(start: date, end: date) -> pd.DataFrame:
    """Hourly weather for [start, end] (UTC days) from the historical archive."""
    return _tidy(_get(ARCHIVE_URL, {"start_date": start.isoformat(), "end_date": end.isoformat()}))


def forecast(days: int = 3) -> pd.DataFrame:
    """The current forecast for the next ``days`` days, with the issue date attached."""
    df = _tidy(_get(FORECAST_URL, {"forecast_days": days}))
    df.insert(0, "issued_on", pd.Timestamp.now(tz="UTC").date())
    return df
