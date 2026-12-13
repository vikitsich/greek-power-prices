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


def load_dam_results(df: pd.DataFrame, ch: Client | None = None) -> int:
    """Insert DAM results. Re-loading a day is safe: the table deduplicates."""
    if df.empty:
        return 0
    ch = ch or client()
    ch.insert_df("dam_results", df)
    return len(df)
