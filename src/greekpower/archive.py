"""Parquet archive, one file per day and dataset, committed to the repository.

    data/<dataset>/<YYYY>/<MM>/<YYYY-MM-DD>.parquet

Sources such as HEnEx only list recent days, so the archive is what keeps
history. In the cloud setup a scheduled workflow commits new files.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd

DATA_ROOT = Path("data")

# dataset -> columns to sort by, so rewritten files produce small git diffs
DATASETS = {
    "dam_results": ["side", "classification", "asset", "mtu_start"],
    "weather_history": ["location", "time"],
    "weather_forecast": ["location", "time"],
}


def path_for(dataset: str, day: date, root: Path = DATA_ROOT) -> Path:
    return root / dataset / f"{day:%Y}" / f"{day:%m}" / f"{day:%Y-%m-%d}.parquet"


def exists(dataset: str, day: date, root: Path = DATA_ROOT) -> bool:
    return path_for(dataset, day, root).exists()


def read_day(dataset: str, day: date, root: Path = DATA_ROOT) -> pd.DataFrame | None:
    path = path_for(dataset, day, root)
    return pd.read_parquet(path) if path.exists() else None


def write_day(dataset: str, day: date, df: pd.DataFrame, root: Path = DATA_ROOT) -> Path:
    path = path_for(dataset, day, root)
    path.parent.mkdir(parents=True, exist_ok=True)
    df.sort_values(DATASETS[dataset]).to_parquet(path, index=False, compression="zstd")
    return path


def read_all(dataset: str, root: Path = DATA_ROOT) -> pd.DataFrame:
    files = sorted((root / dataset).glob("*/*/*.parquet"))
    if not files:
        return pd.DataFrame()
    return pd.concat((pd.read_parquet(f) for f in files), ignore_index=True)
