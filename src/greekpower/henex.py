"""Fetch and parse Day-Ahead Market (DAM) results published by HEnEx.

HEnEx (Hellenic Energy Exchange) publishes one Excel file per delivery day at
https://www.enexgroup.gr/web/guest/markets-publications-el-day-ahead-market.
The download links carry random UUIDs, so the listing page has to be scraped
to find the file for a given day.

Notes on the data:
* Since 1 October 2025 the DAM clears in 15-minute market time units (MTUs).
* ``DELIVERY_MTU`` is in market time (CET/CEST), not Greek local time.
  We derive UTC timestamps from the delivery day and the MTU index (``SORT``),
  which also works on daylight-saving changeover days (92 or 100 MTUs).
* ``TOTAL_TRADES`` is the average power traded during the MTU, in MW.
"""

from __future__ import annotations

import html
import io
import re
import warnings
from dataclasses import dataclass
from datetime import date, datetime

import pandas as pd
import requests

BASE_URL = "https://www.enexgroup.gr"
DAM_PAGE = f"{BASE_URL}/web/guest/markets-publications-el-day-ahead-market"
MARKET_TZ = "Europe/Brussels"  # SDAC market time (CET/CEST)
USER_AGENT = "greek-power-prices/0.1 (open-source data project)"
TIMEOUT = 60

_LINK_RE = re.compile(
    r'href="(?P<href>/c/document_library/get_file\?uuid=[^"]+)"[^>]*>\s*'
    r"<i[^>]*></i>\s*(?:&nbsp;)?\s*"
    r"(?P<name>(?P<day>\d{8})_EL-DAM_(?P<kind>[A-Za-z]+)_EN_v(?P<ver>\d+))"
)

COLUMNS = [
    "delivery_day",
    "mtu_start",
    "mtu_minutes",
    "bidding_zone",
    "side",
    "classification",
    "asset",
    "mcp_eur_mwh",
    "volume_mw",
    "published_at",
    "version",
    "source_file",
]


@dataclass(frozen=True)
class Publication:
    """One file on the HEnEx DAM publications page."""

    delivery_day: date
    kind: str
    version: int
    name: str
    url: str


def _session(session: requests.Session | None) -> requests.Session:
    if session is not None:
        return session
    s = requests.Session()
    s.headers["User-Agent"] = USER_AGENT
    return s


def parse_listing(page_html: str, kind: str = "Results") -> list[Publication]:
    """Extract publications of one kind from the listing page.

    When a day has several versions, only the latest one is kept.
    Returns publications sorted by delivery day, oldest first.
    """
    latest: dict[date, Publication] = {}
    for m in _LINK_RE.finditer(page_html):
        if m["kind"] != kind:
            continue
        pub = Publication(
            delivery_day=datetime.strptime(m["day"], "%Y%m%d").date(),
            kind=m["kind"],
            version=int(m["ver"]),
            name=m["name"],
            url=BASE_URL + html.unescape(m["href"]),
        )
        current = latest.get(pub.delivery_day)
        if current is None or pub.version > current.version:
            latest[pub.delivery_day] = pub
    return [latest[d] for d in sorted(latest)]


def list_publications(
    kind: str = "Results", session: requests.Session | None = None
) -> list[Publication]:
    """List the publications currently shown on the HEnEx DAM page."""
    resp = _session(session).get(DAM_PAGE, timeout=TIMEOUT)
    resp.raise_for_status()
    return parse_listing(resp.text, kind)


def download(pub: Publication, session: requests.Session | None = None) -> bytes:
    resp = _session(session).get(pub.url, timeout=TIMEOUT)
    resp.raise_for_status()
    return resp.content


def parse_results(content: bytes, source_file: str = "") -> pd.DataFrame:
    """Turn an ``EL-DAM_Results`` workbook into a tidy DataFrame.

    One row per (side, classification, asset, MTU). Timestamps are UTC.
    """
    with warnings.catch_warnings():
        # HEnEx workbooks have no default style; openpyxl warns about it.
        warnings.filterwarnings("ignore", message="Workbook contains no default style")
        raw = pd.read_excel(io.BytesIO(content), sheet_name=0)

    day = pd.to_datetime(raw["DDAY"].astype(str), format="%Y%m%d")
    day_start_utc = day.dt.tz_localize(MARKET_TZ).dt.tz_convert("UTC")
    offset = pd.to_timedelta((raw["SORT"] - 1) * raw["DELIVERY_DURATION"], unit="min")

    df = pd.DataFrame(
        {
            "delivery_day": day.dt.date,
            "mtu_start": (day_start_utc + offset).dt.tz_localize(None),
            "mtu_minutes": raw["DELIVERY_DURATION"].astype("uint8"),
            "bidding_zone": raw["BIDDING_ZONE_DESCR"].astype(str),
            "side": raw["SIDE_DESCR"].astype(str),
            "classification": raw["CLASSIFICATION"].astype(str),
            "asset": raw["ASSET_DESCR"].astype(str),
            "mcp_eur_mwh": raw["MCP"].astype(float),
            "volume_mw": raw["TOTAL_TRADES"].astype(float),
            "published_at": pd.to_datetime(raw["PUB_TIME"]),
            "version": raw["VER"].astype("uint8"),
            "source_file": source_file,
        }
    )
    return df[COLUMNS]
