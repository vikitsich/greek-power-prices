import io
from datetime import date, datetime

import pandas as pd

from greekpower import henex

LISTING = """
<a href="/c/document_library/get_file?uuid=aaa&amp;groupId=1" target="_self">
    <i class="icon-download"></i>
        &nbsp; 20261209_EL-DAM_Results_EN_v01
</a>
<a href="/c/document_library/get_file?uuid=bbb&amp;groupId=1" target="_self">
    <i class="icon-download"></i>
        &nbsp; 20261209_EL-DAM_Results_EN_v02
</a>
<a href="/c/document_library/get_file?uuid=ccc&amp;groupId=1" target="_self">
    <i class="icon-download"></i>
        &nbsp; 20261209_EL-DAM_ResultsSummary_EN_v01
</a>
<a href="/c/document_library/get_file?uuid=ddd&amp;groupId=1" target="_self">
    <i class="icon-download"></i>
        &nbsp; 20261208_EL-DAM_Results_EN_v01
</a>
"""


def test_parse_listing_keeps_latest_version_of_requested_kind():
    pubs = henex.parse_listing(LISTING, "Results")
    assert [(p.delivery_day, p.version) for p in pubs] == [
        (date(2026, 12, 8), 1),
        (date(2026, 12, 9), 2),
    ]
    assert pubs[1].url == henex.BASE_URL + "/c/document_library/get_file?uuid=bbb&groupId=1"


def _workbook(dday: str, n_mtus: int) -> bytes:
    rows = [
        {
            "TARGET": "DAM",
            "BIDDING_ZONE_DESCR": "Mainland Greece",
            "SIDE_DESCR": "Sell",
            "DDAY": int(dday),
            "ASSET_DESCR": "SUPPLY",
            "CLASSIFICATION": "RES",
            "DELIVERY_MTU": "",  # not used by the parser
            "DELIVERY_DURATION": 15,
            "SORT": i + 1,
            "MCP": 100.0 + i,
            "TOTAL_TRADES": 1000.0,
            "PUB_TIME": "2026-10-24 14:15:14",
            "VER": 1,
        }
        for i in range(n_mtus)
    ]
    buf = io.BytesIO()
    pd.DataFrame(rows).to_excel(buf, index=False, sheet_name="EL-DAM_Results")
    return buf.getvalue()


def test_parse_results_converts_market_time_to_utc():
    df = henex.parse_results(_workbook("20261209", 96), source_file="x")
    assert len(df) == 96
    # 00:00 CET on 9 Dec is 23:00 UTC on 8 Dec.
    assert df["mtu_start"].iloc[0] == datetime(2026, 12, 8, 23, 0)
    assert df["mtu_start"].iloc[-1] == datetime(2026, 12, 9, 22, 45)
    assert list(df.columns) == henex.COLUMNS


def test_parse_results_handles_dst_fall_back_day():
    # 25 Oct 2026 has 25 hours in CET/CEST: 100 quarter-hours.
    df = henex.parse_results(_workbook("20261025", 100))
    assert df["mtu_start"].is_unique
    assert df["mtu_start"].iloc[0] == datetime(2026, 10, 24, 22, 0)
    assert df["mtu_start"].iloc[-1] == datetime(2026, 10, 25, 22, 45)
