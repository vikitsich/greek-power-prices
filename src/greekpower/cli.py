"""Command line entry point.

    greekpower archive   download new HEnEx files into the Parquet archive
    greekpower ingest    load HEnEx files straight into ClickHouse
    greekpower load      load the whole Parquet archive into ClickHouse
"""

from __future__ import annotations

import argparse
from datetime import date

from greekpower import archive, checks, henex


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


def cmd_archive(args) -> None:
    """Fetch days that are new or have a newer version than the archive."""
    pubs = _select(henex.list_publications("Results"), args.days, args.date)
    if not pubs:
        raise SystemExit("HEnEx page lists no DAM results; has the page changed?")
    changed = 0
    for pub in pubs:
        stored = archive.stored_version(pub.delivery_day, args.root)
        if stored is not None and stored >= pub.version:
            continue
        df = henex.parse_results(henex.download(pub), source_file=pub.name)
        checks.check_day(df)
        print("archived", archive.write_day(df, args.root), "-", _summary(pub, df))
        changed += 1
    print(f"{changed} day(s) added or updated, latest listed: {pubs[-1].delivery_day}")


def cmd_ingest(args) -> None:
    from greekpower import warehouse

    for pub in _select(henex.list_publications("Results"), args.days, args.date):
        df = henex.parse_results(henex.download(pub), source_file=pub.name)
        checks.check_day(df)
        if args.dry_run:
            print("[dry-run]", _summary(pub, df))
        else:
            warehouse.load_dam_results(df)
            print("loaded", _summary(pub, df))


def cmd_load(args) -> None:
    from greekpower import warehouse

    df = archive.read_all(args.root)
    print(f"loaded {warehouse.load_dam_results(df)} rows from {args.root}")


def main() -> None:
    parser = argparse.ArgumentParser(prog="greekpower")
    sub = parser.add_subparsers(dest="command", required=True)

    def add_selection(p):
        which = p.add_mutually_exclusive_group()
        which.add_argument("--days", type=int, help="Only the latest N delivery days")
        which.add_argument("--date", type=date.fromisoformat, help="One delivery day (YYYY-MM-DD)")

    p = sub.add_parser("archive", help="Save new HEnEx results to the Parquet archive")
    add_selection(p)
    p.add_argument("--root", type=archive.Path, default=archive.DEFAULT_ROOT)
    p.set_defaults(func=cmd_archive)

    p = sub.add_parser("ingest", help="Load HEnEx results straight into ClickHouse")
    add_selection(p)
    p.add_argument("--dry-run", action="store_true", help="Download and parse, do not load")
    p.set_defaults(func=cmd_ingest)

    p = sub.add_parser("load", help="Load the Parquet archive into ClickHouse")
    p.add_argument("--root", type=archive.Path, default=archive.DEFAULT_ROOT)
    p.set_defaults(func=cmd_load)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
