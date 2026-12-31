from collections import Counter
from datetime import date, timedelta
from decimal import Decimal

from app.data import hotel_data as data

ALL_ROOMS = [room for hotel in data.HOTELS for room in hotel["rooms"]]
HOTEL_IDS = ["goa", "udaipur", "munnar", "mumbai"]


def seasons_on(night: date) -> list[str]:
    day = night.strftime("%m-%d")
    found = []
    for season in data.SEASONS:
        start, end = season["start"], season["end"]
        if start <= end:
            inside = start <= day <= end
        else:  # the season runs over New Year
            inside = day >= start or day <= end
        if inside:
            found.append(season["id"])
    return found


def test_there_are_four_hotels_with_three_or_four_rooms_each():
    assert [hotel["id"] for hotel in data.HOTELS] == HOTEL_IDS
    for hotel in data.HOTELS:
        room_ids = [room["id"] for room in hotel["rooms"]]
        assert len(room_ids) in (3, 4)
        assert len(set(room_ids)) == len(room_ids)


def test_room_prices_use_both_gst_rates():
    prices = [room["base_price"] for room in ALL_ROOMS]

    assert all(isinstance(price, int) and price > 1000 for price in prices)
    assert any(price <= data.GST_THRESHOLD for price in prices)
    assert any(price > data.GST_THRESHOLD for price in prices)


def test_every_room_can_hold_guests_and_exists():
    assert all(room["max_guests"] >= 1 and room["total_rooms"] >= 1 for room in ALL_ROOMS)


def test_seasons_never_overlap_and_cover_the_agreed_nights():
    # 2028 is a leap year, so 29 February is checked too
    nights = [date(2028, 1, 1) + timedelta(days=n) for n in range(366)]
    found = {night: seasons_on(night) for night in nights}

    assert all(len(ids) <= 1 for ids in found.values())
    assert Counter(ids[0] for ids in found.values() if ids) == {"peak": 17, "monsoon": 93}


def test_season_edges():
    assert seasons_on(date(2027, 12, 19)) == []
    assert seasons_on(date(2027, 12, 20)) == ["peak"]
    assert seasons_on(date(2028, 1, 5)) == ["peak"]
    assert seasons_on(date(2028, 1, 6)) == []
    assert seasons_on(date(2028, 6, 15)) == ["monsoon"]
    assert seasons_on(date(2028, 9, 15)) == ["monsoon"]
    assert seasons_on(date(2028, 9, 16)) == []


def test_faq_season_answer_matches_the_real_multipliers():
    multipliers = {season["id"]: season["multiplier"] for season in data.SEASONS}
    assert multipliers == {"peak": Decimal("1.25"), "monsoon": Decimal("0.85")}

    answer = next(f["answer"] for f in data.FAQS if "change with the dates" in f["question"])
    assert "25%" in answer and "15%" in answer


def test_price_example_adds_up():
    discounts = {plan["name"]: plan["discount_percent"] for plan in data.RATE_PLANS}
    for row in data.PRICE_EXAMPLE["plans"]:
        price = Decimal(data.PRICE_EXAMPLE["base_price"]) * (100 - discounts[row["plan"]]) / 100
        percent = (
            data.GST_PERCENT_UP_TO_THRESHOLD
            if price <= data.GST_THRESHOLD
            else data.GST_PERCENT_ABOVE_THRESHOLD
        )
        gst = price * percent / 100
        assert (row["price"], row["gst_percent"], row["gst"], row["total"]) == (
            price,
            percent,
            gst,
            price + gst,
        )


def test_faqs_are_unique_and_the_right_number():
    questions = [faq["question"] for faq in data.FAQS]
    assert 15 <= len(questions) <= 25
    assert len(set(questions)) == len(questions)


def test_guides_and_packages_point_to_real_hotels():
    assert [guide["hotel"] for guide in data.GUIDE] == HOTEL_IDS
    assert all(package["hotel"] in HOTEL_IDS for package in data.PACKAGES)
