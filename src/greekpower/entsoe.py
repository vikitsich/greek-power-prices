"""Client for the ENTSO-E Transparency Platform REST API.

Docs: https://transparency.entsoe.eu/content/static_content/Static%20content/web%20api/Guide.html
The API needs a free token, read from the ``ENTSOE_API_TOKEN`` environment
variable. Responses are XML documents made of TimeSeries > Period > Point.

Two details matter when parsing:
* Periods state their own resolution (PT15M, PT30M, PT60M) and UTC start.
* Curve type A03 ("variable sized blocks") omits a point when its value
  equals the previous one, so missing positions are forward-filled.
"""

from __future__ import annotations

import os
import time
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone

import pandas as pd
import requests

API_URL = "https://web-api.tp.entsoe.eu/api"
TIMEOUT = 120
USER_AGENT = "greek-power-prices/0.1 (open-source data project)"

ZONES = {
    "GR": "10YGR-HTSO-----Y",
    "BG": "10YCA-BULGARIA-R",
    "IT_SUD": "10Y1001A1001A788",  # Italy South, linked to Greece by the HVDC cable
}

FUELS = {
    "B01": "biomass", "B02": "lignite", "B03": "coal_gas", "B04": "gas",
    "B05": "hard_coal", "B06": "oil", "B07": "oil_shale", "B08": "peat",
    "B09": "geothermal", "B10": "hydro_pumped_storage", "B11": "hydro_run_of_river",
    "B12": "hydro_reservoir", "B13": "marine", "B14": "nuclear",
    "B15": "other_renewable", "B16": "solar", "B17": "waste",
    "B18": "wind_offshore", "B19": "wind_onshore", "B20": "other", "B25": "storage",
}

_RESOLUTIONS = {"PT15M": 15, "PT30M": 30, "PT60M": 60}
_COLUMNS = ["time", "resolution_min", "value", "psr_type", "in_domain", "out_domain"]


class EntsoeError(RuntimeError):
    pass


def _token() -> str:
    token = os.getenv("ENTSOE_API_TOKEN")
    if not token:
        raise EntsoeError("Set ENTSOE_API_TOKEN (see .env.example).")
    return token


def _fmt(d: date) -> str:
    return f"{d:%Y%m%d}0000"  # API wants yyyyMMddHHmm in UTC


def _describe(params: dict) -> str:
    """The query without the token, safe to print in logs."""
    return ", ".join(f"{k}={v}" for k, v in params.items() if k != "securityToken")


def _request(params: dict, retries: int = 4) -> bytes | None:
    """GET one document. Returns None when the API has no data for the query.

    Errors never include the URL, because it carries the token.
    """
    query = {"securityToken": _token(), **params}
    for attempt in range(retries + 1):
        try:
            resp = requests.get(API_URL, params=query, timeout=TIMEOUT, headers={"User-Agent": USER_AGENT})
        except requests.RequestException as exc:
            status, error = None, type(exc).__name__
        else:
            status, error = resp.status_code, None
        # 599 is a gateway timeout the platform sends under load.
        if (error or status in (429, 500, 502, 503, 504, 599)) and attempt < retries:
            time.sleep(10 * 2**attempt)
            continue
        if error:
            raise EntsoeError(f"ENTSO-E request failed ({error}) for {_describe(params)}") from None
        if b"Acknowledgement_MarketDocument" in resp.content[:500]:
            reason = ET.fromstring(resp.content).findtext(".//{*}Reason/{*}text", "")
            if "No matching data" in reason:
                return None
            raise EntsoeError(f"ENTSO-E refused the request ({reason}) for {_describe(params)}")
        if status != 200:
            raise EntsoeError(f"ENTSO-E answered HTTP {status} for {_describe(params)}")
        return resp.content
    raise EntsoeError(f"ENTSO-E kept failing after retries for {_describe(params)}")


def _ts_parse(dt: str) -> datetime:
    return datetime.strptime(dt, "%Y-%m-%dT%H:%MZ").replace(tzinfo=timezone.utc)


def parse(xml: bytes, value_tag: str) -> pd.DataFrame:
    """Flatten a market document into rows of (time, resolution_min, value, attributes).

    ``value_tag`` is ``price.amount`` for prices and ``quantity`` for volumes.
    Attributes kept per series: psr_type, in_domain, out_domain.
    """
    root = ET.fromstring(xml)
    rows = []
    for ts in root.findall(".//{*}TimeSeries"):
        attrs = {
            "psr_type": ts.findtext(".//{*}MktPSRType/{*}psrType"),
            "in_domain": ts.findtext("{*}inBiddingZone_Domain.mRID") or ts.findtext("{*}in_Domain.mRID"),
            "out_domain": ts.findtext("{*}outBiddingZone_Domain.mRID") or ts.findtext("{*}out_Domain.mRID"),
        }
        curve = ts.findtext("{*}curveType", "A01")
        for period in ts.findall("{*}Period"):
            start = _ts_parse(period.findtext("{*}timeInterval/{*}start"))
            end = _ts_parse(period.findtext("{*}timeInterval/{*}end"))
            minutes = _RESOLUTIONS[period.findtext("{*}resolution")]
            n = int((end - start).total_seconds() // 60 // minutes)
            values: dict[int, float] = {
                int(p.findtext("{*}position")): float(p.findtext(f"{{*}}{value_tag}"))
                for p in period.findall("{*}Point")
            }
            last = None
            for pos in range(1, n + 1):
                if pos in values:
                    last = values[pos]
                elif curve != "A03":
                    continue  # A01: a missing point really is missing
                if last is None:
                    continue
                rows.append(
                    {
                        "time": (start + timedelta(minutes=minutes * (pos - 1))).replace(tzinfo=None),
                        "resolution_min": minutes,
                        "value": last,
                        **attrs,
                    }
                )
    df = pd.DataFrame(rows, columns=_COLUMNS)
    df["time"] = pd.to_datetime(df["time"])
    return df


def _chunks(start: date, end: date, days: int = 30):
    """Split [start, end) into windows the API accepts comfortably."""
    s = start
    while s < end:
        e = min(s + timedelta(days=days), end)
        yield s, e
        s = e


def _fetch(params: dict, value_tag: str, start: date, end: date) -> pd.DataFrame:
    frames = []
    for s, e in _chunks(start, end):
        xml = _request({**params, "periodStart": _fmt(s), "periodEnd": _fmt(e)})
        if xml is not None:
            frames.append(parse(xml, value_tag))
    if not frames:
        return parse(b"<empty/>", value_tag)
    return pd.concat(frames, ignore_index=True).drop_duplicates()


def prices(zone: str, start: date, end: date) -> pd.DataFrame:
    """Day-ahead prices, EUR/MWh, for UTC days [start, end)."""
    code = ZONES[zone]
    df = _fetch({"documentType": "A44", "in_Domain": code, "out_Domain": code}, "price.amount", start, end)
    df = df.assign(zone=zone).rename(columns={"value": "price_eur_mwh"})
    return df[["time", "zone", "resolution_min", "price_eur_mwh"]]


def load(zone: str, start: date, end: date) -> pd.DataFrame:
    """Actual total load and the day-ahead load forecast, MW."""
    code = ZONES[zone]
    frames = []
    for kind, process in (("actual", "A16"), ("day_ahead_forecast", "A01")):
        df = _fetch(
            {"documentType": "A65", "processType": process, "outBiddingZone_Domain": code},
            "quantity", start, end,
        )
        frames.append(df.assign(kind=kind))
    df = pd.concat(frames, ignore_index=True).assign(zone=zone).rename(columns={"value": "mw"})
    return df[["time", "zone", "kind", "resolution_min", "mw"]]


def generation(zone: str, start: date, end: date) -> pd.DataFrame:
    """Actual generation per production type, MW.

    Storage and pumped hydro also report consumption, as series whose
    *out* domain is the zone; those rows get ``direction = 'consumption'``.
    """
    code = ZONES[zone]
    df = _fetch({"documentType": "A75", "processType": "A16", "in_Domain": code}, "quantity", start, end)
    df["direction"] = (df["out_domain"] == code).map({True: "consumption", False: "generation"})
    df = df.assign(zone=zone, fuel=df["psr_type"].map(FUELS)).rename(columns={"value": "mw"})
    return df[["time", "zone", "psr_type", "fuel", "direction", "resolution_min", "mw"]]


def res_forecast(zone: str, start: date, end: date) -> pd.DataFrame:
    """Day-ahead forecast of solar and wind generation, MW."""
    code = ZONES[zone]
    df = _fetch({"documentType": "A69", "processType": "A01", "in_Domain": code}, "quantity", start, end)
    df = df.assign(zone=zone, fuel=df["psr_type"].map(FUELS)).rename(columns={"value": "mw"})
    return df[["time", "zone", "psr_type", "fuel", "resolution_min", "mw"]]
