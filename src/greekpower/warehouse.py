"""Load data into ClickHouse."""

from __future__ import annotations

import os

import clickhouse_connect
import pandas as pd
from clickhouse_connect.driver.client import Client


def client() -> Client:
    """Create a ClickHouse client from ``CLICKHOUSE_*`` environment variables."""
    return clickhouse_connect.get_client(
        host=os.getenv("CLICKHOUSE_HOST", "localhost"),
        port=int(os.getenv("CLICKHOUSE_PORT", "8123")),
        username=os.getenv("CLICKHOUSE_USER", "greekpower"),
        password=os.getenv("CLICKHOUSE_PASSWORD", "greekpower"),
        database=os.getenv("CLICKHOUSE_DB", "power"),
    )


# archive dataset -> ClickHouse table
TABLES = {
    "dam_results": "dam_results",
    "weather_history": "weather_history",
    "weather_forecast": "weather_forecast",
    "entsoe_prices": "entsoe_prices",
    "entsoe_load": "entsoe_load",
    "entsoe_generation": "entsoe_generation",
    "entsoe_res_forecast": "entsoe_res_forecast",
}


def load(dataset: str, df: pd.DataFrame, ch: Client | None = None) -> int:
    """Insert rows of an archive dataset. Re-loading is safe: tables deduplicate."""
    if df.empty:
        return 0
    ch = ch or client()
    ch.insert_df(TABLES[dataset], df)
    return len(df)
