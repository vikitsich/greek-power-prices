"""Command line entry point: ``greekpower ingest``."""

from __future__ import annotations

import argparse
from datetime import date

from greekpower import henex, warehouse


def ingest(days: int | None, day: date | None, dry_run: bool) -> None:
    pubs = henex.list_publications("Results")
    if day is not None:
        pubs = [p for p in pubs if p.delivery_day == day]
        if not pubs:
            raise SystemExit(
                f"No DAM results for {day} on the HEnEx page "
                "(it only lists the most recent days)."
            )
    elif days is not None:
        pubs = pubs[-days:]

    for pub in pubs:
        df = henex.parse_results(henex.download(pub), source_file=pub.name)
        price = df.drop_duplicates("mtu_start")["mcp_eur_mwh"]
        summary = (
            f"{pub.delivery_day} v{pub.version}: {len(df)} rows, "
            f"price avg {price.mean():.2f} min {price.min():.2f} max {price.max():.2f} EUR/MWh"
        )
        if dry_run:
            print("[dry-run]", summary)
        else:
            warehouse.load_dam_results(df)
            print("loaded", summary)


def main() -> None:
    parser = argparse.ArgumentParser(prog="greekpower")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("ingest", help="Load HEnEx day-ahead results into ClickHouse")
    which = p.add_mutually_exclusive_group()
    which.add_argument("--days", type=int, help="Only the latest N delivery days")
    which.add_argument("--date", type=date.fromisoformat, help="One delivery day (YYYY-MM-DD)")
    p.add_argument("--dry-run", action="store_true", help="Download and parse, do not load")

    args = parser.parse_args()
    if args.command == "ingest":
        ingest(args.days, args.date, args.dry_run)


if __name__ == "__main__":
    main()
