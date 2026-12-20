"""Command line entry point.

Fetch into the Parquet archive (``data/``):
    greekpower henex              HEnEx day-ahead results (local only: blocks cloud runners)
    greekpower weather-history    observed hourly weather
    greekpower weather-forecast   today's weather forecast, saved as issued
    greekpower entsoe             ENTSO-E prices, load, generation (needs ENTSOE_API_TOKEN)

Warehouse:
    greekpower load               load the whole archive into ClickHouse
    greekpower ingest             load HEnEx straight into ClickHouse
"""

from __future__ import annotations

import argparse
from datetime import date, timedelta

import pandas as pd

from greekpower import archive, checks, entsoe, henex, weather


def _today() -> date:
    return pd.Timestamp.now(tz="UTC").date()


def _days(start: date, end: date):
    d = start
    while d <= end:
        yield d
        d += timedelta(days=1)


# --- HEnEx -----------------------------------------------------------------


def _select(pubs: list[henex.Publication], days: int | None, day: date | None):
    if day is not None:
        pubs = [p for p in pubs if p.delivery_day == day]
        if not pubs:
            raise SystemExit(
                f"No DAM results for {day} on the HEnEx page "
                "(it only lists the most recent days)."
            )
    elif days is not None:
        pubs = pubs[-days:]
    return pubs


def _summary(pub: henex.Publication, df) -> str:
    price = df.drop_duplicates("mtu_start")["mcp_eur_mwh"]
    return (
        f"{pub.delivery_day} v{pub.version}: {len(df)} rows, "
        f"price avg {price.mean():.2f} min {price.min():.2f} max {price.max():.2f} EUR/MWh"
    )


def cmd_henex(args) -> None:
    """Fetch days that are new or have a newer version than the archive."""
    pubs = _select(henex.list_publications("Results"), args.days, args.date)
    if not pubs:
        raise SystemExit("HEnEx page lists no DAM results; has the page changed?")
    changed = 0
    for pub in pubs:
        stored = archive.read_day("dam_results", pub.delivery_day)
        if stored is not None and int(stored["version"].max()) >= pub.version:
            continue
        df = henex.parse_results(henex.download(pub), source_file=pub.name)
        checks.check_day(df)
        path = archive.write_day("dam_results", pub.delivery_day, df)
        print("archived", path, "-", _summary(pub, df))
        changed += 1
    print(f"henex: {changed} day(s) added or updated, latest listed {pubs[-1].delivery_day}")


def cmd_ingest(args) -> None:
    from greekpower import warehouse

    for pub in _select(henex.list_publications("Results"), args.days, args.date):
        df = henex.parse_results(henex.download(pub), source_file=pub.name)
        checks.check_day(df)
        if args.dry_run:
            print("[dry-run]", _summary(pub, df))
        else:
            warehouse.load("dam_results", df)
            print("loaded", _summary(pub, df))


# --- Weather ---------------------------------------------------------------


def cmd_weather_history(args) -> None:
    """Recent days are provisional at the source, so they are re-fetched each run."""
    end = args.end or _today() - timedelta(days=1)
    start = args.start or end - timedelta(days=6)
    df = weather.history(start, end)
    for day, part in df.groupby(df["time"].dt.date):
        archive.write_day("weather_history", day, part)
    print(f"weather-history: wrote {df['time'].dt.date.nunique()} day(s) for {start}..{end}")


def cmd_weather_forecast(args) -> None:
    df = weather.forecast(days=args.days)
    issued = df["issued_on"].iloc[0]
    path = archive.write_day("weather_forecast", issued, df)
    print(f"weather-forecast: issued {issued}, {df['time'].min()}..{df['time'].max()} -> {path}")


# --- ENTSO-E ---------------------------------------------------------------

ENTSOE_QUERIES = {
    "entsoe_prices": (entsoe.prices, list(entsoe.ZONES)),
    "entsoe_load": (entsoe.load, ["GR"]),
    "entsoe_generation": (entsoe.generation, ["GR"]),
    "entsoe_res_forecast": (entsoe.res_forecast, ["GR"]),
}


def cmd_entsoe(args) -> None:
    """Default window: last 7 days through tomorrow (day-ahead prices)."""
    start = args.start or _today() - timedelta(days=7)
    end = (args.end or _today() + timedelta(days=1)) + timedelta(days=1)  # exclusive
    for dataset, (fetch, zones) in ENTSOE_QUERIES.items():
        df = pd.concat([fetch(z, start, end) for z in zones], ignore_index=True)
        if df.empty:
            print(f"{dataset}: no data")
            continue
        changed = sum(
            archive.upsert_day(dataset, day, part.reset_index(drop=True))
            for day, part in df.groupby(df["time"].dt.date)
        )
        print(f"{dataset}: {len(df)} rows, {changed} day file(s) changed, up to {df['time'].max()}")


# --- Warehouse -------------------------------------------------------------


def cmd_load(args) -> None:
    from greekpower import warehouse

    for dataset in args.datasets:
        df = archive.read_all(dataset)
        print(f"{dataset}: loaded {warehouse.load(dataset, df)} rows")


def main() -> None:
    parser = argparse.ArgumentParser(prog="greekpower")
    sub = parser.add_subparsers(dest="command", required=True)
    iso = date.fromisoformat

    def add_selection(p):
        which = p.add_mutually_exclusive_group()
        which.add_argument("--days", type=int, help="Only the latest N delivery days")
        which.add_argument("--date", type=iso, help="One delivery day (YYYY-MM-DD)")

    def add_range(p):
        p.add_argument("--start", type=iso, help="First day (YYYY-MM-DD)")
        p.add_argument("--end", type=iso, help="Last day (YYYY-MM-DD), default yesterday")

    p = sub.add_parser("henex", help="Archive HEnEx day-ahead results")
    add_selection(p)
    p.set_defaults(func=cmd_henex)

    p = sub.add_parser("weather-history", help="Archive observed weather (default: last 7 days)")
    add_range(p)
    p.set_defaults(func=cmd_weather_history)

    p = sub.add_parser("weather-forecast", help="Archive today's weather forecast")
    p.add_argument("--days", type=int, default=3)
    p.set_defaults(func=cmd_weather_forecast)

    p = sub.add_parser("entsoe", help="Archive ENTSO-E data (default: last 7 days to tomorrow)")
    add_range(p)
    p.set_defaults(func=cmd_entsoe)

    p = sub.add_parser("ingest", help="Load HEnEx results straight into ClickHouse")
    add_selection(p)
    p.add_argument("--dry-run", action="store_true", help="Download and parse, do not load")
    p.set_defaults(func=cmd_ingest)

    p = sub.add_parser("load", help="Load the Parquet archive into ClickHouse")
    p.add_argument("datasets", nargs="*", default=list(archive.DATASETS))
    p.set_defaults(func=cmd_load)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
