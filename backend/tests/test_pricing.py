from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest

from app.pricing import (
    INDIA,
    cancellation_fee,
    check_in_moment,
    price_night,
    price_stay,
    stay_nights,
)

ORDINARY_NIGHT = date(2027, 2, 10)


def test_check_out_day_is_not_a_night():
    assert stay_nights(date(2027, 1, 10), date(2027, 1, 12)) == [
        date(2027, 1, 10),
        date(2027, 1, 11),
    ]


def test_gst_changes_just_above_7500():
    at_limit = price_night(7500, ORDINARY_NIGHT, "flexible")
    above = price_night(7501, ORDINARY_NIGHT, "flexible")

    assert (at_limit.gst_percent, at_limit.tax) == (5, Decimal("375.00"))
    assert (above.gst_percent, above.tax) == (18, Decimal("1350.18"))


@pytest.mark.parametrize(
    ("plan", "price", "gst_percent", "tax", "total"),
    [("flexible", "8000", 18, "1440", "9440"), ("saver", "6800", 5, "340", "7140")],
)
def test_an_8000_rupee_room(plan, price, gst_percent, tax, total):
    night = price_night(8000, ORDINARY_NIGHT, plan)

    assert night.gst_percent == gst_percent
    assert (night.price, night.tax, night.total) == (Decimal(price), Decimal(tax), Decimal(total))


def test_stay_across_a_season_change_prices_each_night():
    # 19 December is ordinary, 20 December is peak: 7,200 becomes 9,000
    stay = price_stay(7200, date(2027, 12, 19), date(2027, 12, 21), "flexible")

    assert [(n.price, n.gst_percent) for n in stay.nights] == [
        (Decimal("7200.00"), 5),
        (Decimal("9000.00"), 18),
    ]
    assert stay.subtotal == Decimal("16200.00")
    assert stay.tax == Decimal("1980.00")
    assert stay.total == Decimal("18180.00")


def test_monsoon_price_can_move_a_room_to_the_lower_gst_rate():
    night = price_night(8500, date(2027, 7, 1), "flexible")

    assert (night.price, night.gst_percent) == (Decimal("7225.00"), 5)


def test_money_is_rounded_to_paise_each_night():
    # 4,801 x 0.85 x 0.85 = 3,468.7225
    night = price_night(4801, date(2027, 7, 1), "saver")

    assert (night.price, night.tax) == (Decimal("3468.72"), Decimal("173.44"))


CHECK_IN = date(2027, 3, 10)
FEE_CASES = [
    ("flexible", timedelta(hours=48), "0"),
    ("flexible", timedelta(hours=48) - timedelta(seconds=1), "1050"),
    ("saver", timedelta(days=7), "1500"),
    ("saver", timedelta(days=7) - timedelta(seconds=1), "3000"),
]


@pytest.mark.parametrize(("plan", "before", "fee"), FEE_CASES)
def test_cancellation_fee_edges(plan, before, fee):
    now = check_in_moment(CHECK_IN) - before
    result = cancellation_fee(plan, CHECK_IN, Decimal("1050"), Decimal("3000"), now)

    assert result == Decimal(fee)


def test_check_in_is_2_pm_in_india():
    assert check_in_moment(CHECK_IN) == datetime(2027, 3, 10, 14, 0, tzinfo=INDIA)
