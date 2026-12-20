from datetime import date, datetime

import pandas as pd

from greekpower import archive, entsoe

PRICES_A03 = b"""<?xml version="1.0" encoding="utf-8"?>
<Publication_MarketDocument xmlns="urn:iec62325.351:tc57wg16:451-3:publicationdocument:7:3">
  <TimeSeries>
    <in_Domain.mRID codingScheme="A01">10YGR-HTSO-----Y</in_Domain.mRID>
    <out_Domain.mRID codingScheme="A01">10YGR-HTSO-----Y</out_Domain.mRID>
    <curveType>A03</curveType>
    <Period>
      <timeInterval><start>2026-12-17T23:00Z</start><end>2026-12-18T00:00Z</end></timeInterval>
      <resolution>PT15M</resolution>
      <Point><position>1</position><price.amount>100.5</price.amount></Point>
      <Point><position>3</position><price.amount>90</price.amount></Point>
    </Period>
  </TimeSeries>
</Publication_MarketDocument>"""

GENERATION = b"""<?xml version="1.0" encoding="utf-8"?>
<GL_MarketDocument xmlns="urn:iec62325.351:tc57wg16:451-6:generationloaddocument:3:0">
  <TimeSeries>
    <outBiddingZone_Domain.mRID codingScheme="A01">10YGR-HTSO-----Y</outBiddingZone_Domain.mRID>
    <curveType>A01</curveType>
    <MktPSRType><psrType>B25</psrType></MktPSRType>
    <Period>
      <timeInterval><start>2026-12-17T23:00Z</start><end>2026-12-18T01:00Z</end></timeInterval>
      <resolution>PT60M</resolution>
      <Point><position>1</position><quantity>40</quantity></Point>
    </Period>
  </TimeSeries>
</GL_MarketDocument>"""


def test_a03_curve_fills_omitted_positions():
    df = entsoe.parse(PRICES_A03, "price.amount")
    assert df["time"].tolist() == list(pd.date_range("2026-12-17 23:00", periods=4, freq="15min"))
    # Position 2 repeats position 1; position 4 repeats position 3.
    assert df["value"].tolist() == [100.5, 100.5, 90.0, 90.0]
    assert (df["resolution_min"] == 15).all()


def test_a01_curve_keeps_gaps_and_reads_attributes():
    df = entsoe.parse(GENERATION, "quantity")
    assert len(df) == 1  # position 2 is missing, not repeated
    row = df.iloc[0]
    assert row["time"] == datetime(2026, 12, 17, 23)
    assert row["psr_type"] == "B25"
    assert row["out_domain"] == "10YGR-HTSO-----Y"


def test_upsert_day_merges_parts_of_a_day(tmp_path):
    day = date(2026, 12, 18)

    def rows(hours, price):
        return pd.DataFrame(
            {
                "time": pd.to_datetime([f"2026-12-18 {h:02d}:00" for h in hours]),
                "zone": "GR",
                "resolution_min": 15,
                "price_eur_mwh": price,
            }
        )

    assert archive.upsert_day("entsoe_prices", day, rows([0, 1], 10.0), tmp_path)
    assert archive.upsert_day("entsoe_prices", day, rows([1, 2], 20.0), tmp_path)
    stored = archive.read_day("entsoe_prices", day, tmp_path)
    assert stored["price_eur_mwh"].tolist() == [10.0, 20.0, 20.0]
    # Writing the same rows again changes nothing.
    assert not archive.upsert_day("entsoe_prices", day, rows([1, 2], 20.0), tmp_path)


def test_errors_never_contain_the_token(monkeypatch):
    import pytest

    class Resp:
        status_code = 404
        content = b"not found"

    monkeypatch.setenv("ENTSOE_API_TOKEN", "secret-token-123")
    monkeypatch.setattr(entsoe.requests, "get", lambda *a, **k: Resp())
    with pytest.raises(entsoe.EntsoeError) as info:
        entsoe._request({"documentType": "A44"}, retries=0)
    assert "secret-token-123" not in str(info.value)
    assert "documentType=A44" in str(info.value)
