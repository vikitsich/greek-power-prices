"""Parquet archive of DAM results, one file per delivery day.

HEnEx only lists the most recent days, so the archive is what keeps history.
In the cloud setup it is committed to the repository by a scheduled workflow.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd

DEFAULT_ROOT = Path("data/dam_results")


def path_for(day: date, root: Path = DEFAULT_ROOT) -> Path:
    return root / f"{day:%Y}" / f"{day:%m}" / f"{day:%Y-%m-%d}.parquet"


def stored_version(day: date, root: Path = DEFAULT_ROOT) -> int | None:
    path = path_for(day, root)
    if not path.exists():
        return None
    return int(pd.read_parquet(path, columns=["version"])["version"].max())


def write_day(df: pd.DataFrame, root: Path = DEFAULT_ROOT) -> Path:
    day = df["delivery_day"].iloc[0]
    path = path_for(day, root)
    path.parent.mkdir(parents=True, exist_ok=True)
    df.sort_values(["side", "classification", "asset", "mtu_start"]).to_parquet(
        path, index=False, compression="zstd"
    )
    return path


def read_all(root: Path = DEFAULT_ROOT) -> pd.DataFrame:
    files = sorted(root.glob("*/*/*.parquet"))
    if not files:
        return pd.DataFrame()
    return pd.concat((pd.read_parquet(f) for f in files), ignore_index=True)
