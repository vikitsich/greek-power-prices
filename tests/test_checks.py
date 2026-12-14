from datetime import date

import pandas as pd
import pytest

from greekpower import checks


def _day(n_mtus: int = 96, price: float = 100.0) -> pd.DataFrame:
    starts = pd.date_range("2026-12-08 23:00", periods=n_mtus, freq="15min")
    return pd.DataFrame(
        {
            "delivery_day": date(2026, 12, 9),
            "mtu_start": starts,
            "mtu_minutes": 15,
            "mcp_eur_mwh": price,
            "volume_mw": 1000.0,
        }
    )


def test_expected_mtus_handles_dst():
    assert checks.expected_mtus(date(2026, 12, 9)) == 96
    assert checks.expected_mtus(date(2026, 3, 29)) == 92
    assert checks.expected_mtus(date(2026, 10, 25)) == 100


def test_good_day_passes():
    checks.check_day(_day())


def test_missing_mtus_fail():
    with pytest.raises(checks.DataQualityError, match="95 MTUs"):
        checks.check_day(_day(95))


def test_absurd_price_fails():
    with pytest.raises(checks.DataQualityError, match="prices outside"):
        checks.check_day(_day(price=99999))
