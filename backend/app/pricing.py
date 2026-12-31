"""Room prices, GST and cancellation fees."""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from zoneinfo import ZoneInfo

from app.data import hotel_data as data

INDIA = ZoneInfo("Asia/Kolkata")
DISCOUNT_PERCENT = {plan["id"]: plan["discount_percent"] for plan in data.RATE_PLANS}


def now_in_india() -> datetime:
    return datetime.now(INDIA)


def round_money(amount: Decimal) -> Decimal:
    return amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class NightPrice:
    night: date
    price: Decimal
    gst_percent: int
    tax: Decimal

    @property
    def total(self) -> Decimal:
        return self.price + self.tax


@dataclass(frozen=True)
class StayPrice:
    nights: list[NightPrice]

    @property
    def subtotal(self) -> Decimal:
        return sum((n.price for n in self.nights), Decimal("0.00"))

    @property
    def tax(self) -> Decimal:
        return sum((n.tax for n in self.nights), Decimal("0.00"))

    @property
    def total(self) -> Decimal:
        return self.subtotal + self.tax


def stay_nights(check_in: date, check_out: date) -> list[date]:
    """Every night from check-in up to, but not including, check-out."""
    return [check_in + timedelta(days=n) for n in range((check_out - check_in).days)]


def season_multiplier(night: date) -> Decimal:
    day = night.strftime("%m-%d")
    for season in data.SEASONS:
        start, end = season["start"], season["end"]
        if start <= end:
            in_season = start <= day <= end
        else:  # the season runs over New Year
            in_season = day >= start or day <= end
        if in_season:
            return season["multiplier"]
    return data.REGULAR_MULTIPLIER


def price_night(base_price: int, night: date, rate_plan: str) -> NightPrice:
    price = base_price * season_multiplier(night)
    price = price * (100 - DISCOUNT_PERCENT[rate_plan]) / 100

    # The GST rate depends on the price after the season and the discount
    if price <= data.GST_THRESHOLD:
        gst_percent = data.GST_PERCENT_UP_TO_THRESHOLD
    else:
        gst_percent = data.GST_PERCENT_ABOVE_THRESHOLD

    tax = price * gst_percent / 100
    return NightPrice(night, round_money(price), gst_percent, round_money(tax))


def price_stay(base_price: int, check_in: date, check_out: date, rate_plan: str) -> StayPrice:
    """Prices each night separately, so one stay can mix seasons and GST rates."""
    return StayPrice([price_night(base_price, n, rate_plan) for n in stay_nights(check_in, check_out)])


def check_in_moment(check_in: date) -> datetime:
    return datetime.combine(check_in, time.fromisoformat(data.CHECK_IN_TIME), INDIA)


def cancellation_fee(
    rate_plan: str, check_in: date, first_night: Decimal, total: Decimal, now: datetime
) -> Decimal:
    """The fee for cancelling now. `first_night` and `total` include GST."""
    time_left = check_in_moment(check_in) - now

    if rate_plan == "flexible":
        if time_left >= timedelta(hours=data.FLEXIBLE_FREE_CANCEL_HOURS):
            return Decimal("0.00")
        return first_night

    if time_left >= timedelta(days=data.SAVER_HALF_FEE_DAYS):
        percent = data.SAVER_EARLY_FEE_PERCENT
    else:
        percent = data.SAVER_LATE_FEE_PERCENT
    return round_money(total * percent / 100)
